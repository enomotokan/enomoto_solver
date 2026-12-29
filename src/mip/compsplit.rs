//! 成分分解 `ENOMOTO_MIP_COMPSPLIT` (2026-12-01 に既定化 (値 `1`)、`=0` で切る。analysis/components_20261201): 前処理の後の問題を、自由な列 (下限 < 上限) を
//! 行でつないだ連結成分に分け、成分ごとに別の MIP として解いて解を合わせる (SCIP の presol_components に当たる)。
//!
//! - 分ける位置: 前処理の最後 (構造の検出・従属な等式を消した後、対称性の検出の前)。対称性の検出・対称性を崩す行は、成分ごとの
//!   求解の中で、その成分だけについて行う (成分をまたぐ対称性の行は入れない)。
//! - 同じ形の成分 (同型) は、問題全体の対称性の検出 ([`super::symmetry::detect`]) で見つけた生成元が成分を成分へ写すことから見つけ、
//!   代表の 1 つだけを解いて解を写す (写した解が写した先の成分で実行可能かを確かめ、だめならその成分も解く)。
//! - 解く順は小さい成分から (SCIP の presol_components と同じく、小さい成分を先に片づける)。大きさは非零の数 (同点は先頭の列の番号)。
//! - 時間の配分: 残り時間を、まだ解いていない成分の非零の数の比で分ける (先に早く終わった成分の残りは後の成分に回る)。
//!   新しい閾値は置かない。成分は 1 つずつ順に解き、各成分の求解には全部のスレッドを渡す (割り振り・時間の配分・乱数の種は
//!   スレッド数によらない)。
//! - 段 (2026-12-01 の手直し): 値に `r` があれば、まず全成分の根だけを解き (ノードの上限 0。根を終えて一時停止したら次の成分へ。時間は大きさの比、
//!   値に `w` があれば残りの全部)、全成分の下界をそろえてから、残りの時間を最適でない成分の木に (一時停止した続きから) 配る。全部の段の後、時間切れになった成分を残りの時間で前の暫定解から解き直す。値に `p` があれば案 1' (成分を 1 スレッドずつ並べ、
//!   予算を手間で配る。比べ用で、結果はスレッド数によらない形にならなかった。analysis/components_20261201 の「手直し」の節)。
//! - 結果の合成: 1 つでも実行不能なら全体も実行不能。非有界は LP の成分分解 (`crate::simplex::combine_component_statuses`) と同じ
//!   考え方で、他の成分がすべて実行可能なら非有界、そうでなければ実行不能か非有界。全部が最適なら最適。それ以外 (時間切れなど) は
//!   下界を成分の下界の和、暫定解を全成分の暫定解がそろったときだけ合わせたものにする。
use super::problem::MipProblem;
use super::solver::{MipParams, MipResult, MipStatus};

thread_local! {
    /// 成分の求解の中か (中では分け直さない)
    static IN_CHILD: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// 成分の求解に入ったときのサブ MIP の入れ子の深さ (`ENOMOTO_MIP_SUBCOMP=2` が見る、[`child_blocks_subcomp2`])
    static CHILD_DEPTH: std::cell::Cell<u32> = const { std::cell::Cell::new(u32::MAX) };
    /// 成分分解をした外側の求解の期限 ([`try_solve`] の始めの時刻 + 残りの時間)。成分の求解の中では、期限を厳密に守る部品
    /// (`ENOMOTO_MIP_DLSTRICT`) はこちらを見る ([`dl_override`])
    static HARD_DL: std::cell::Cell<Option<std::time::Instant>> = const { std::cell::Cell::new(None) };
    /// 根だけの段の成分の求解の一時停止の合図 (`super::install_resume_hook` が成分の求解 (サブ MIP でない段) のときだけ取り出す。
    /// RENS の `RESUME_LINK` とは別にして、成分の前処理・根のヒューリスティクスのサブ MIP が取らないようにする)
    pub(crate) static COMP_LINK: std::cell::RefCell<Option<super::solver::ResumeChild>> = const { std::cell::RefCell::new(None) };
    /// 試作 `ENOMOTO_MIP_COMPSPLIT_REBASIS`: 成分の求解が根の LP の最適基底を置く所 (受け取る側がいるときだけ [`keep_root`] が置く)
    static KEEP_OUT: std::cell::RefCell<Option<RootKeep>> = const { std::cell::RefCell::new(None) };
    /// 試作 `ENOMOTO_MIP_COMPSPLIT_REBASIS`: 今の成分の求解の [`KEEP_OUT`] を受け取る側がいるか
    static KEEP_WANT: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// 試作 `ENOMOTO_MIP_COMPSPLIT_REBASIS`: 同じ成分を全体の尺度で解き直すときに渡す、1 回目の根の LP の控え ([`take_root`] が取り出す)
    static KEEP_IN: std::cell::RefCell<Option<RootKeep>> = const { std::cell::RefCell::new(None) };
}

/// 試作 `ENOMOTO_MIP_COMPSPLIT_REBASIS` (既定では使わない、analysis/slowsolved_20261229/rebasis): 全体の尺度で成分を 1 回だけ解き直すとき、
/// 1 回目の根の LP の最適基底を使う。前処理は決まった動きなので、同じ成分の前処理の後の行はふつう同じになる (行の指紋で確かめ、違えば使わない)。
/// 値の文字 `r`: 根の LP をその基底から解く。`s`: 開始解を受け取るときの整数を固定した LP もその基底から解く (基底なしだと時間の上限で
/// 止まって漏れの見積りが取れず、1 回目で研磨した解をもう一度研磨していた)。`s` だけでも根の LP は同じ基底から解く (`rs` と同じ)
pub(super) fn rebasis(c: char) -> bool {
    env_str!("ENOMOTO_MIP_COMPSPLIT_REBASIS").is_some_and(|v| v.contains(c))
}

/// [`rebasis`] の控え: 1 回目の根の LP の最適基底と、予算の物差しに使う根の LP の反復・手間・秒
pub(super) struct RootKeep {
    /// 行の指紋 ([`super::rows_fingerprint`]) と列の数
    pub(super) fp: u64,
    pub(super) n: usize,
    pub(super) basis: super::lp::Basis,
    pub(super) dse: Option<Vec<(u32, f32)>>,
    pub(super) iters: u64,
    pub(super) ticks: f64,
    pub(super) secs: f64,
}

/// 根の LP を最適に解いた直後に、受け取る側がいれば控えを置く
pub(super) fn keep_root(f: impl FnOnce() -> RootKeep) {
    if in_child() && KEEP_WANT.with(|w| w.replace(false)) {
        KEEP_OUT.with(|s| *s.borrow_mut() = Some(f()));
    }
}

/// 1 回目の根の LP の控えを取り出す (1 回だけ)。行か列の数が違えば捨てる
pub(super) fn take_root(p: &MipProblem) -> Option<RootKeep> {
    if !in_child() {
        return None;
    }
    let k = KEEP_IN.with(|s| s.borrow_mut().take())?;
    (k.n == p.n && k.basis.row.len() == p.m && k.fp == super::rows_fingerprint(&p.rows)).then_some(k)
}

/// [`solve_child`] を、根の LP の控えを受け取る形で解く (`want` が偽なら控えは取らない)
fn solve_child_keep(comp: &Comp, off: f64, child: MipParams, ticks: Option<f64>, start: Option<Vec<f64>>, want: bool) -> (MipResult, f64, Option<RootKeep>) {
    KEEP_WANT.with(|w| w.set(want));
    let (r, used) = solve_child(comp, off, child, ticks, start);
    KEEP_WANT.with(|w| w.set(false));
    (r, used, KEEP_OUT.with(|s| s.borrow_mut().take()))
}

/// `ENOMOTO_MIP_COMPSPLIT` の値 (既定 `1`、2026-12-01 に既定化。`0` か `off` で切る (`None`))。値の文字 `d`・`r`・`w`・`p`・`x` は選べる形で残す。
/// `f` (2026-12-04 に既定 `1f` に入れた、candp2_20261203): 成分を解き始める前に成分ごとに FJ2 を 1 回回して全体の暫定解を先に組む ([`try_solve`])
fn val() -> Option<&'static str> {
    env_def!("ENOMOTO_MIP_COMPSPLIT", "1f")
}

/// 成分分解を使うか (既定で使う。`ENOMOTO_MIP_COMPSPLIT=0` で前の形に戻す)
pub(crate) fn on() -> bool {
    val().is_some() && !super::sumcut::lossless()
}

/// 成分の求解の中か
pub(crate) fn in_child() -> bool {
    IN_CHILD.with(|f| f.get())
}

/// `ENOMOTO_MIP_DLSTRICT` (期限を過ぎたら用意をせずに打ち切る部品) が見る期限: 成分の求解の中なら、成分分解をした外側の求解の期限
/// ([`HARD_DL`])。成分の時間 (大きさの比の持ち分) は配分の目安で、時間制限そのものではない: 持ち分で厳密に打ち切ると、持ち分が前処理の時間より
/// 短い小さな成分が根の LP の前で解なしのまま終わり、全体の解がなくなる (lectsched-5-obj・academictimetablesmall の 4T、
/// analysis/cpsat_20261202 の 6 節)。外側の期限は厳密に守る。成分の中でなければ `soft` (呼び出し側の期限) のまま
pub(crate) fn dl_override(soft: Option<std::time::Instant>) -> Option<std::time::Instant> {
    if in_child() {
        if let Some(h) = HARD_DL.with(|d| d.get()) {
            return Some(h);
        }
    }
    soft
}

/// [`HARD_DL`] を置き、落とすときに前の値に戻す
struct HardScope(Option<std::time::Instant>);

impl HardScope {
    fn enter(h: Option<std::time::Instant>) -> Self {
        HardScope(HARD_DL.with(|d| d.replace(h)))
    }
}

impl Drop for HardScope {
    fn drop(&mut self) {
        HARD_DL.with(|d| d.set(self.0));
    }
}

/// `ENOMOTO_MIP_SUBCOMP=2` で分けないか: 成分の求解の中で、成分の求解そのもの (サブ MIP の入れ子の深さが成分の求解に入ったときと同じ) か、
/// サブ MIP の中で分けた成分の子 (入ったときの深さが 1 以上) の中なら分けない。分けてよいのは、外側 (深さ 0) で分けた成分の中の
/// サブ MIP だけ (成分 → サブ MIP → 成分 → サブ MIP … と重ねず 1 段に限る)
fn child_blocks_subcomp2() -> bool {
    in_child() && {
        let d0 = CHILD_DEPTH.with(|d| d.get());
        d0 != 0 || d0 == super::heuristics::SUBMIP_DEPTH.with(|d| d.get())
    }
}

/// 成分の求解の間だけ [`IN_CHILD`] を立てる (入ったときのサブ MIP の入れ子の深さ [`CHILD_DEPTH`] も覚える)
struct ChildScope(bool, u32);

impl ChildScope {
    fn enter() -> Self {
        let depth = super::heuristics::SUBMIP_DEPTH.with(|d| d.get());
        ChildScope(IN_CHILD.with(|f| f.replace(true)), CHILD_DEPTH.with(|d| d.replace(depth)))
    }
}

impl Drop for ChildScope {
    fn drop(&mut self) {
        IN_CHILD.with(|f| f.set(self.0));
        CHILD_DEPTH.with(|d| d.set(self.1));
    }
}

/// `free(j)` の列を、同じ行に現れることでつないだ連結成分 (成分は [`crate::graph::Dsu::groups`] の順、成分の中は列の番号の昇順)。
/// 診断 `ENOMOTO_MIP_DEBUG_COMPONENTS` (`super::report_outer_components`) と共用。
pub(crate) fn free_components(p: &MipProblem, free: impl Fn(usize) -> bool) -> Vec<Vec<usize>> {
    let mut dsu = crate::graph::Dsu::new(p.n);
    for row in &p.rows {
        let mut first: Option<usize> = None;
        for &(j, _) in row {
            if !free(j) {
                continue;
            }
            match first {
                None => first = Some(j),
                Some(f) => dsu.union(f, j),
            }
        }
    }
    dsu.groups(free)
}

/// 1 つの成分: 元の問題の列・行と、それだけを取り出した問題 (固定された列の寄与は行の両辺に移し、目的の定数は 0)
struct Comp {
    cols: Vec<usize>,
    sub: MipProblem,
    /// 桁落ちした行の誤差の表 (成分の列の番号に付け替えたもの。[`crate::presolve::rowerr::renumbered`])
    err: ErrTab,
}

type ErrTab = Option<crate::fixhash::HashMap<u64, f64>>;

/// 成分 `cols` (列の番号の昇順) を取り出した問題。`fixed_act[i]` は行 `i` の固定された列の寄与
fn extract(p: &MipProblem, cols: &[usize], rows: &[usize], loc: &[usize], fixed_act: &[f64]) -> (MipProblem, ErrTab) {
    let pick = |v: &Vec<f64>| cols.iter().map(|&j| v[j]).collect::<Vec<f64>>();
    let sub_rows: Vec<Vec<(usize, f64)>> = rows
        .iter()
        .map(|&i| {
            let mut r: Vec<(usize, f64)> = p.rows[i].iter().filter(|&&(j, _)| p.col_lo[j] < p.col_up[j]).map(|&(j, a)| (loc[j], a)).collect();
            r.sort_unstable_by_key(|e| e.0);
            r
        })
        .collect();
    let (mut row_lo, mut row_up): (Vec<f64>, Vec<f64>) = rows.iter().map(|&i| (p.row_lo[i] - fixed_act[i], p.row_up[i] - fixed_act[i])).unzip();
    // 指紋は列の番号を含むので、付け替えないと成分の中では誤差の表が引けず、桁落ちした行を本物とみる
    let err = if crate::presolve::rowerr::any() {
        let errs: Vec<f64> = rows.iter().map(|&i| crate::presolve::rowerr::logic(&p.rows[i])).collect();
        crate::presolve::rowerr::renumbered(&sub_rows, &errs, &mut row_lo, &mut row_up, &pick(&p.col_lo), &pick(&p.col_up))
    } else {
        None
    };
    let mut q = MipProblem::from_rows(
        pick(&p.col_lo),
        pick(&p.col_up),
        pick(&p.cost),
        0.0,
        p.sense_sign,
        cols.iter().map(|&j| p.is_int[j]).collect(),
        sub_rows,
        row_lo,
        row_up,
    );
    // 両方の文字の列がこの成分にある含意だけを引き継ぐ (文字 `2j` は `x_j = 1`、`2j + 1` は `x_j = 0`)
    let inside = |j: usize| j < p.n && loc[j] != usize::MAX && cols.binary_search(&j).is_ok();
    let lit = |l: u32| -> u32 { 2 * loc[(l / 2) as usize] as u32 + (l % 2) };
    // 確かめ用: 値に `x` があれば、外側の前処理の衝突・含意の上下限を成分に引き継がない (analysis/components_20261201 の課題 3)
    if val().is_some_and(|v| v.contains('x')) {
        return (q, err);
    }
    q.conflict_edges = p.conflict_edges.iter().filter(|&&(a, b)| inside((a / 2) as usize) && inside((b / 2) as usize)).map(|&(a, b)| (lit(a), lit(b))).collect();
    q.implied_bounds = p
        .implied_bounds
        .iter()
        .filter(|&&(j, _, k, _, _)| inside(j as usize) && inside(k as usize))
        .map(|&(j, v, k, u, b)| (loc[j as usize] as u32, v, loc[k as usize] as u32, u, b))
        .collect();
    (q, err)
}

/// 成分の形のハッシュ (列の並びによらない): 列・行・非零の数、列の (費用, 境界, 整数性) の多重集合、行の (境界, 係数の多重集合) の多重集合。
/// 同型な成分は同じ値になる (逆は確かめる)
fn shape_hash(q: &MipProblem) -> u64 {
    use super::symmetry::mix;
    let mut cols: Vec<u64> = (0..q.n).map(|t| mix(mix(q.cost[t].to_bits(), q.col_lo[t].to_bits()), mix(q.col_up[t].to_bits(), q.is_int[t] as u64))).collect();
    cols.sort_unstable();
    let mut rows: Vec<u64> = (0..q.m)
        .map(|i| {
            let mut v: Vec<u64> = q.rows[i].iter().map(|&(_, a)| a.to_bits()).collect();
            v.sort_unstable();
            v.iter().fold(mix(q.row_lo[i].to_bits(), q.row_up[i].to_bits()), |h, &x| mix(h, x))
        })
        .collect();
    rows.sort_unstable();
    let h = mix(mix(q.n as u64, q.m as u64), q.nnz as u64);
    let h = cols.iter().fold(h, |h, &x| mix(h, x));
    rows.iter().fold(h, |h, &x| mix(h, x))
}

/// `a` の列 `t` を `b` の列 `map[t]` に写すと同じ問題か (境界・整数性・費用・行)
fn same_under(a: &MipProblem, b: &MipProblem, map: &[usize]) -> bool {
    a.n == b.n
        && a.m == b.m
        && (0..a.n).all(|t| a.cost[t] == b.cost[map[t]] && a.col_lo[t] == b.col_lo[map[t]] && a.col_up[t] == b.col_up[map[t]] && a.is_int[t] == b.is_int[map[t]])
        && same_rows(a, b, map)
}

/// 同型の成分: 成分 `c` について、代表 `r` (自分なら `None`) と、代表の列 `t` の写る先の `c` の中の番号 `map[t]`。
/// 1. 成分の形のハッシュ ([`shape_hash`]) で組にする (違う組の成分は同型でない)。
/// 2. 組の中で、列の番号の順のまま写して同じ問題になるものを写しにする (同じ作り方で並べた成分。検出なしで確かめられる)。
/// 3. 残りは、組の成分だけを並べた問題で対称性の検出 ([`super::symmetry::detect`]、時間の上限は既定の `ENOMOTO_T_MIP_SYM_TIME`) をし、
///    生成元 (と逆) が成分を成分へ写すことから写像を作る (自己同型は行でつながった成分を保つので、1 列の写る先で成分全体の写る先が決まる)。
///    問題全体で検出すると、大きな成分に検出の時間を取られて小さな成分の同型が見つからない (supportcase12: 169 列の成分 317 個が写しにならなかった)。
/// どの写しも、写した先で境界・整数性・費用・行 (行の中身のハッシュの多重集合) が一致するものだけを使う。
fn iso_classes(_p: &MipProblem, comps: &[Comp], _comp_of: &[usize], verbose: bool) -> Vec<Option<(usize, Vec<usize>)>> {
    let k = comps.len();
    let mut out: Vec<Option<(usize, Vec<usize>)>> = vec![None; k];
    let mut groups: std::collections::BTreeMap<u64, Vec<usize>> = std::collections::BTreeMap::new();
    for (c, comp) in comps.iter().enumerate() {
        groups.entry(shape_hash(&comp.sub)).or_default().push(c);
    }
    let (mut n_ident, mut n_sym, mut n_gens) = (0usize, 0usize, 0usize);
    for g in groups.values().filter(|g| g.len() >= 2) {
        // 2. 番号の順のまま写す
        let mut reps: Vec<usize> = Vec::new();
        for &b in g {
            let id: Vec<usize> = (0..comps[b].sub.n).collect();
            match reps.iter().find(|&&r| same_under(&comps[r].sub, &comps[b].sub, &id)) {
                Some(&r) => {
                    out[b] = Some((r, id));
                    n_ident += 1;
                }
                None => reps.push(b),
            }
        }
        if reps.len() < 2 {
            continue;
        }
        // 3. 残りの代表どうしを、組の成分だけを並べた問題で検出する
        let mut off = Vec::with_capacity(reps.len());
        let (mut lo, mut up, mut cost, mut is_int) = (Vec::new(), Vec::new(), Vec::new(), Vec::new());
        let (mut rows, mut rlo, mut rup) = (Vec::new(), Vec::new(), Vec::new());
        for &c in &reps {
            let q = &comps[c].sub;
            let o = lo.len();
            off.push(o);
            lo.extend_from_slice(&q.col_lo);
            up.extend_from_slice(&q.col_up);
            cost.extend_from_slice(&q.cost);
            is_int.extend_from_slice(&q.is_int);
            for i in 0..q.m {
                rows.push(q.rows[i].iter().map(|&(t, a)| (t + o, a)).collect::<Vec<_>>());
                rlo.push(q.row_lo[i]);
                rup.push(q.row_up[i]);
            }
        }
        let u = MipProblem::from_rows(lo, up, cost, 0.0, 1.0, is_int, rows, rlo, rup);
        let t_dc = std::time::Instant::now();
        // `ENOMOTO_MIP_PRESOLVE_WORK` (既定) なら、問題全体の検出 (`add_symmetry_rows`) と同じ手間の上限で止め、秒は番人だけにする
        // (秒だけだと、台の速さで見つかる生成元が変わる。analysis/wallclock_20261225)
        let (mut tc, mut caps) = (tunable!("ENOMOTO_T_MIP_SYM_TIME", 0.3, f64), (u64::MAX, u64::MAX));
        if super::presolve_work() {
            tc *= super::presolve_work_safe();
            caps = (tunable!("ENOMOTO_T_MIP_PRESOLVE_WORK_SYM", 2.5e7, f64) as u64, tunable!("ENOMOTO_T_MIP_PRESOLVE_WORK_SYM_LOG", 1.3e8, f64) as u64);
        }
        let (sym, _) = super::symmetry::detect2(&u, tc, usize::MAX, caps.0, caps.1);
        crate::mip::dyncount_pre::cap(crate::mip::dyncount_pre::K::COMP_SYM_TIME, t_dc.elapsed().as_secs_f64(), tc);
        let Some(sym) = sym else { continue };
        n_gens += sym.generators.len();
        // 並べた問題の列 → (代表の中の番号 q, 成分の中の番号)
        let member = |j: usize| -> (usize, usize) {
            let q = off.partition_point(|&o| o <= j) - 1;
            (q, j - off[q])
        };
        let mut perms: Vec<Vec<usize>> = Vec::with_capacity(2 * sym.generators.len());
        for gen in &sym.generators {
            let mut inv = vec![0usize; gen.len()];
            for (j, &gj) in gen.iter().enumerate() {
                inv[gj] = j;
            }
            perms.push(gen.clone());
            perms.push(inv);
        }
        let mut seen = vec![false; reps.len()];
        for r in 0..reps.len() {
            if seen[r] || out[reps[r]].is_some() {
                continue;
            }
            seen[r] = true;
            let n_r = comps[reps[r]].sub.n;
            let mut stack: Vec<Vec<usize>> = vec![(off[r]..off[r] + n_r).collect()];
            while let Some(img) = stack.pop() {
                for h in &perms {
                    let (b, _) = member(h[img[0]]);
                    if seen[b] {
                        continue;
                    }
                    let img_b: Vec<usize> = img.iter().map(|&j| h[j]).collect();
                    if img_b.iter().any(|&j| member(j).0 != b) {
                        continue;
                    }
                    seen[b] = true;
                    let map: Vec<usize> = img_b.iter().map(|&j| member(j).1).collect();
                    if same_under(&comps[reps[r]].sub, &comps[reps[b]].sub, &map) {
                        // 代表 b を写しにすると、b を代表にしていた (2. の) 写しも r へ付け替える
                        for d in 0..k {
                            if let Some((rr, m2)) = &out[d] {
                                if *rr == reps[b] {
                                    let m3: Vec<usize> = map.iter().map(|&t| m2[t]).collect();
                                    out[d] = Some((reps[r], m3));
                                }
                            }
                        }
                        out[reps[b]] = Some((reps[r], map));
                        n_sym += 1;
                    }
                    stack.push(img_b);
                }
            }
        }
    }
    if verbose {
        eprintln!(
            "MIP: COMPSPLIT: {} shape groups of 2 or more, copies {} by the column order and {} by symmetry ({} generators) of {} components",
            groups.values().filter(|g| g.len() >= 2).count(),
            n_ident,
            n_sym,
            n_gens,
            k
        );
    }
    out
}

/// `a` の列 `t` を `b` の列 `map[t]` に写すと、`a` の行の集まりが `b` の行の集まりに一致するか (行の中身のハッシュの多重集合で比べる)
fn same_rows(a: &MipProblem, b: &MipProblem, map: &[usize]) -> bool {
    let mut cnt: crate::fixhash::HashMap<u64, i64> = crate::fixhash::HashMap::default();
    for i in 0..a.m {
        let mut e: Vec<(usize, f64)> = a.rows[i].iter().map(|&(t, v)| (map[t], v)).collect();
        *cnt.entry(super::symmetry::row_hash(a.row_lo[i], a.row_up[i], &mut e)).or_default() += 1;
    }
    for i in 0..b.m {
        let mut e = b.rows[i].clone();
        *cnt.entry(super::symmetry::row_hash(b.row_lo[i], b.row_up[i], &mut e)).or_default() -= 1;
    }
    cnt.values().all(|&c| c == 0)
}

/// 前処理の後の問題 `p` を連結成分に分けて解く。分けない (成分が 1 つ、成分に入らない行が破れているなど) なら `None`。
/// 返す結果は `p` の空間 (列の数 `p.n`、目的値・下界は `p` の最小化形で定数込み)。
pub(crate) fn try_solve(p: &MipProblem, params: MipParams) -> Option<MipResult> {
    // 手間の時計で切るサブ MIP の秒の番人 (`MipParams::wall_end`) は成分にそのまま渡さない (成分ごとの持ち分に付け直す。手間の期限は呼び手が
    // 置いたものがそのまま効く)
    let wall_end0 = params.wall_end;
    let params = MipParams { wall_end: None, ..params };
    // `ENOMOTO_MIP_SUBCOMP` (2026-12-20 に利用者の判断で既定化、`=0`・`off` で切る。analysis/slow_coll_20261219/hsfast.md の 10・11 節):
    // サブ MIP でも成分に分けて解く (neos-555424 の根の RENS のサブ問題は固定で 7 成分に分かれ、外側の求解なら成分ごとに 7.6 秒で最適、
    // サブ MIP では 500 ノードで解なし)。既定化の根拠 (hsfast.md 10.2・10.4): neos-3118745-obra が 3 種とも解ける (既定は 600 秒で 261)、
    // neos-555343 は 600 秒で 1792800 → 1520300 (Gw2y、uccase8.md)。P58 (600 秒・種 1) は 1T で解けた数 49 / 49・秒の sgm 比 1.001、
    // 4T で 54 / 52・0.993。fuzz 1T・4T 誤答 0。段 `2` (成分の中のサブ MIP も分ける) は既定に含めない
    let sub_ok = params.submip && env_def!("ENOMOTO_MIP_SUBCOMP", "1").is_some();
    // `ENOMOTO_MIP_SUBCOMP=2` (試作): 外側の問題そのものが成分に分かれて解かれているとき (uccase8 など) も、その成分の中の
    // サブ MIP を分ける (`1` は成分の求解の中のサブ MIP では分けない)。止めるのは成分の求解そのもの (入れ子の深さが同じ) だけ
    let sub_in_child = sub_ok && env_str!("ENOMOTO_MIP_SUBCOMP").is_some_and(|v| v == "2");
    // 試作 `ENOMOTO_MIP_SUBOUTER` (hsfast.md の 12 節): 外側の形で解く根のサブ MIP も、`2` と同じ規則で成分の中でも分ける
    let blocked_by_child = if sub_in_child || params.sub_outer { child_blocks_subcomp2() } else { in_child() };
    if !on() || blocked_by_child || (params.submip && !sub_ok) || params.restarts > 0 {
        return None;
    }
    let t0 = std::time::Instant::now();
    // 外側の期限 (成分の求解の中の `ENOMOTO_MIP_DLSTRICT` が見る、[`dl_override`])。呼び出し側の期限があれば早い方
    let tk_start = crate::ticks::total();
    let hard = params.time_limit.is_finite().then(|| t0 + std::time::Duration::from_secs_f64(params.time_limit.max(0.0)));
    let hard = if super::solver::rr2_det() { wall_end0.or(hard) } else { hard };
    let hard = match (hard, crate::cancel::deadline()) {
        (Some(a), Some(b)) => Some(a.min(b)),
        (a, b) => a.or(b),
    };
    // 期限を過ぎていれば分けない (成分を探す走査だけで、square47 の前処理の後の問題 (非零 847 万) で 0.1 秒かかり、時間の上限を
    // 越えていた。analysis/hybrid_20261202 31 節)。呼び出し側がそのまま時間切れを返す
    if hard.is_some_and(|d| std::time::Instant::now() >= d) {
        return None;
    }
    let free = |j: usize| p.col_lo[j] < p.col_up[j];
    // 固定された列の行への寄与。自由な列を含まない行が破れていれば分けない (いつもの求解に実行不能を判定させる)
    let mut fixed_act = vec![0.0f64; p.m];
    let mut row_has_free = vec![false; p.m];
    for (i, row) in p.rows.iter().enumerate() {
        for &(j, a) in row {
            if free(j) {
                row_has_free[i] = true;
            } else {
                fixed_act[i] += a * p.col_lo[j];
            }
        }
        if !row_has_free[i] {
            let tol = 1e-6 * (1.0 + fixed_act[i].abs());
            if fixed_act[i] < p.row_lo[i] - tol || fixed_act[i] > p.row_up[i] + tol {
                return None;
            }
        }
    }
    let groups = free_components(p, free);
    if groups.len() < 2 {
        return None;
    }
    let mut comp_of = vec![usize::MAX; p.n];
    let mut loc = vec![usize::MAX; p.n];
    for (c, g) in groups.iter().enumerate() {
        for (t, &j) in g.iter().enumerate() {
            comp_of[j] = c;
            loc[j] = t;
        }
    }
    let mut comp_rows: Vec<Vec<usize>> = vec![Vec::new(); groups.len()];
    for (i, row) in p.rows.iter().enumerate() {
        if let Some(&(j, _)) = row.iter().find(|&&(j, _)| free(j)) {
            comp_rows[comp_of[j]].push(i);
        }
    }
    let comps: Vec<Comp> = groups.into_iter().zip(&comp_rows).map(|(cols, rows)| {
        let (sub, err) = extract(p, &cols, rows, &loc, &fixed_act);
        Comp { sub, err, cols }
    }).collect();
    let k = comps.len();
    let iso = iso_classes(p, &comps, &comp_of, params.verbose);
    // 定数: 元の定数 + 固定された列の費用
    let constant = p.offset + (0..p.n).filter(|&j| !free(j)).map(|j| p.cost[j] * p.col_lo[j]).sum::<f64>();
    // 全体の暫定解の記録 ([`super::record_incumbent`]・`ENOMOTO_MIP_TRACE_INC`): 成分の暫定解の値を全体の値にまとめるための表 (求解には使わない)
    // サブ MIP の中で分けるとき (`SUBCOMP`・`SUBOUTER`) は外側の成分の表を退避し、終わりに戻す (hsfast.md の 12 節)
    let sub_split = params.submip || params.sub_outer;
    let outer_trace = if sub_split { super::trace_inc_comp_take() } else { None };
    super::trace_inc_comp(constant, Some((0..k).map(|c| iso[c].as_ref().map_or(c, |(r, _)| *r)).collect()));
    let cur = super::trace_inc_cur;
    // 解く順: 代表の成分を小さい順 (非零の数、同点は先頭の列の番号)
    let size = |c: usize| comps[c].sub.nnz + comps[c].sub.n;
    let mut order: Vec<usize> = (0..k).filter(|&c| iso[c].is_none()).collect();
    order.sort_by_key(|&c| (size(c), comps[c].cols[0]));
    {
        let mut sizes: Vec<usize> = (0..k).map(|c| comps[c].sub.n).collect();
        sizes.sort_unstable_by(|a, b| b.cmp(a));
        user_log!(
            "Components: {} components ({} to solve), columns {:?}{}, constant {:e} ({:.3}s)",
            k,
            order.len(),
            &sizes[..sizes.len().min(10)],
            if sizes.len() > 10 { " ..." } else { "" },
            constant,
            t0.elapsed().as_secs_f64()
        );
    }
    // 値に `d` があれば分けたことを標準エラーに 1 行出す (fuzz で分けた問題を数える用)
    if val().is_some_and(|v| v.contains('d')) {
        eprintln!("COMPSPLIT: {} components, {} copies, {} to solve", k, k - order.len(), order.len());
    }
    // 値に `p` があれば案 1' (成分を 1 スレッドずつ並べて解く。時間の代わりに手間 [`crate::ticks`] で配る)
    let par = val().is_some_and(|v| v.contains('p'));
    let wall_left = |t0: std::time::Instant| (params.time_limit - t0.elapsed().as_secs_f64()).max(0.0);
    // 1 スレッドの手間の時計 ([`super::solver::rr2_det`]) では、成分の持ち分を手間の残りから配り、壁時計は持ち分の 10 倍 (1 秒以上、全体の期限まで) の
    // 番人にする。壁時計の残りで配ると、小さい成分の持ち分がミリ秒になり、最後まで解けるかが走るたびに変わった (irish-electricity の根の repair の
    // 補助 MIP。analysis/wallclock_20261225)。外側の求解の最後の成分だけは、今まで通り壁時計の期限まで解く (手間で切ると制限時間より早く止まる)
    let det = super::solver::rr2_det() && !par;
    let wall_rem = || hard.map_or(f64::INFINITY, |d| d.saturating_duration_since(std::time::Instant::now()).as_secs_f64());
    let left_now = || {
        if !det {
            return wall_left(t0);
        }
        let own = params.time_limit - (crate::ticks::total() - tk_start) * 1e-9;
        let own = if params.submip { own } else { super::solver::det1t_left().unwrap_or(own) };
        own.min(crate::ticks::left() * 1e-9).max(0.0)
    };
    let has_time = || if det { wall_rem() > 0.0 && (!params.submip || left_now() > 0.0) } else { wall_left(t0) > 0.0 };
    // 持ち分 `share` 秒の成分に渡す (時間の上限、秒の番人、手間の期限)。`last` = 残りを全部使ってよい成分
    let give = |share: f64, last: bool| -> (f64, Option<std::time::Instant>, Option<f64>) {
        if !det {
            (share, None, None)
        } else if last && !params.submip {
            (wall_rem(), None, None)
        } else {
            (share, Some(std::time::Instant::now() + crate::cancel::secs(wall_rem().min((10.0 * share).clamp(1.0, 1e6)))), Some(share * 1e9))
        }
    };
    // 案 1' の手間の予算: 残りの壁時計の秒 × 1e9 (手間の重みは合計がおよそ CPU のナノ秒になるように決めてある)。スレッド数を掛けない
    // (スレッド数によらず各成分の手間の予算が同じになり、1 スレッドの成分の求解は手間で止まるので、結果がスレッド数によらない。
    // スレッドが多ければ早く終わる)
    let mut ticks_left = wall_left(t0) * 1e9;
    let mut res: Vec<Option<MipResult>> = vec![None; k];
    // 行のない成分 (どの列も 1 列だけの成分になる) は費用の符号と境界で最適値が決まるので、解探しも求解もせずに直接置く ([`rowless_optimum`])。
    // 求解に回すと、持ち分の時間が 0.01 秒に満たず、前処理の後の FJ まで進むか (手間 830 万) が実時間で決まって、後の成分の手間の時計が
    // 走りごとにずれた (uccase9・uccase12 の 1T、analysis/rootlp_20261224 の 18 節)
    let mut exact = vec![false; k];
    for &c in &order {
        if let Some(x) = rowless_optimum(&comps[c].sub) {
            let z = comps[c].sub.objective(&x);
            let r = MipResult { status: MipStatus::Optimal, x: Some(x), objective: Some(z), best_bound: z, nodes: 0, lp_iterations: 0 };
            cur(c);
            record_comp(&r, 0.0, params.submip);
            res[c] = Some(r);
            exact[c] = true;
        }
    }
    let n_exact = exact.iter().filter(|&&e| e).count();
    if n_exact > 0 {
        user_log!("Components: {n_exact} components without rows solved directly from the costs and the bounds");
        if params.verbose {
            eprintln!("MIP: COMPSPLIT: {n_exact} of {} components to solve have no rows, solved directly", order.len());
        }
    }
    // 値に `f` があれば (2026-12-04 から既定 `1f`)、成分を解き始める前に、解く成分 (代表) ごとに FJ2 を 1 回 (自然な単位: FJ2 が自分で止まるまで、外側の期限まで) 回し、
    // 見つけた実行可能な点をその成分の暫定解 (成分の求解の開始解) にする。全成分にそろえば、その時点で全体の暫定解が組み上がる
    // (時間切れで解いていない成分が残っても、全体の解を返せる)。これがないと、各成分の FJ は成分の求解の始めに解を出すのに、全体の暫定解は
    // 最後の成分を解き始めるまでできない (cygnet の 1T 60 秒で 54.7 秒、analysis/hybrid_20261202 40 節)。新しい閾値なし。並べて解く `p` でも同じ
    if val().is_some_and(|v| v.contains('f')) {
        let tf = std::time::Instant::now();
        let mut got = 0usize;
        for &c in order.iter().filter(|&&c| !exact[c]) {
            let left = if det { wall_rem() } else { wall_left(t0) };
            if !has_time() {
                break;
            }
            let sub = &comps[c].sub;
            let seed = params.seed ^ 0xC0_5711_F1F0_0001 ^ (c as u64).wrapping_mul(0x9E37_79B9_7F4A_7C15);
            let Some(x) = super::fj::fj2_search(sub, &sub.col_lo, &sub.col_up, left, seed, None).filter(|x| sub.is_feasible(x, 1e-6)) else { continue };
            let z = sub.objective(&x);
            cur(c);
            if !params.submip {
                super::record_incumbent(z);
            }
            res[c] = Some(MipResult { status: MipStatus::TimeLimit, x: Some(x), objective: Some(z), best_bound: f64::NEG_INFINITY, nodes: 0, lp_iterations: 0 });
            got += 1;
        }
        if params.verbose {
            eprintln!("MIP: COMPSPLIT f: FJ2 found solutions for {got} of {} components to solve ({:.2}s)", order.len() - n_exact, tf.elapsed().as_secs_f64());
        }
    }
    // `ENOMOTO_T_MIP_COMPSPLIT_START` (既定 1、`0` で切る): 分ける前の問題の開始解 (`START_SOL`。前処理の中で見つけた解など) があれば、成分ごとに切り出して、
    // FJ2 の解がないか開始解の方が良い成分の暫定解 (成分の求解の開始解) にする。これがないと、開始解は分けた後のどの成分の求解にも渡らず、
    // 解を見つけられない成分が残ると全体の解なしで終わった (icir97_tension の列の並べ替え 2 の 1T 種 1: 前処理の中の 6720 が元の問題で
    // 実行可能だったのに、FJ2 は 2 成分のうち 1 つにしか解を出せず、大きい成分 (1056 列) が 60 秒解なしで時間切れ。analysis/midfuzz_20261225/wide_9000000_JJTM.md)
    if tunable!("ENOMOTO_T_MIP_COMPSPLIT_START", 1usize, usize) != 0 {
        if let Some(x) = super::solver::START_SOL.with(|s| s.borrow().clone()).filter(|x| x.len() == p.n) {
            let mut got = 0usize;
            for &c in order.iter().filter(|&&c| !exact[c]) {
                let sub = &comps[c].sub;
                let xs: Vec<f64> = comps[c].cols.iter().map(|&j| x[j]).collect();
                if !sub.is_feasible(&xs, 1e-6) {
                    continue;
                }
                let z = sub.objective(&xs);
                if res[c].as_ref().and_then(|r| r.objective).is_some_and(|z0| z0 <= z) {
                    continue;
                }
                cur(c);
                if !params.submip {
                    super::record_incumbent(z);
                }
                res[c] = Some(MipResult { status: MipStatus::TimeLimit, x: Some(xs), objective: Some(z), best_bound: f64::NEG_INFINITY, nodes: 0, lp_iterations: 0 });
                got += 1;
            }
            if params.verbose {
                eprintln!("MIP: COMPSPLIT START: the start solution gave the start of {got} of {} components to solve", order.len() - n_exact);
            }
        }
    }
    // 値に `r` があれば、先に全成分の根だけを解く (ノードの上限 0 = 根の処理を終えたら止める)。全成分の下界をそろえてから、残りの時間を
    // 最適でない成分の木に配る (短い時間の上限で、どれかの成分が根を終えられずに下界が -inf になるのを避ける)
    let root_first = val().is_some_and(|v| v.contains('r'));
    // 段: 0 = 根だけ (`r` のとき)、1 = 全部 (根だけの段の後は、最適・実行不能でない成分)、2 = 1 で時間切れになった成分を前の暫定解から解き直す
    // 許容の尺度 ([`Scale`]): 成分ごとの目的の定数
    let scale = Scale { constant, rep: (0..k).map(|c| iso[c].as_ref().map_or(c, |(r, _)| *r)).collect(), tight: !root_first && env_def!("ENOMOTO_MIP_COMPSCALE", "1").is_some() };
    let mut off = vec![0.0f64; k];
    let phases: &[u8] = if root_first { &[0, 1, 2] } else { &[1, 2] };
    let _hard = HardScope::enter(hard);
    let mut todo: Vec<usize> = order.iter().copied().filter(|&c| !exact[c]).collect();
    let mut infeasible = false;
    // 下界のない成分の LP 緩和 ([`relaxed_bound`]) の 1 つ当たりの手間の上限: ここまで (成分に分けて最初の解を探す段) に掛けた手間。1 つでも
    // 終わらなければ全体の下界 (和) は -inf のままなので、後の成分ではもう試さない (無駄になるのは 1 回分まで)
    let lp_budget = crate::ticks::total() - tk_start;
    let mut lp_try = true;
    // 根だけの段の結果のまま (木を探していない) 成分
    let mut root_only = vec![false; k];
    // 根だけの段で一時停止している成分の求解 (落とすと止めの合図を出してスレッドの終わりを待つ)
    let mut paused: Vec<Option<super::solver::PausedSubmip>> = (0..k).map(|_| None).collect();
    // 試作 `ENOMOTO_MIP_COMPSPLIT_REBASIS`: 全体の尺度で解き直すかもしれない成分 (値の見当なしで解くもの) の根の LP の控え
    let keep_on = scale.tight && (rebasis('r') || rebasis('s'));
    let keeps: Vec<std::sync::Mutex<Option<RootKeep>>> = (0..k).map(|_| std::sync::Mutex::new(None)).collect();
    for (round, &phase) in phases.iter().enumerate() {
        if todo.is_empty() || infeasible {
            break;
        }
        let node_limit = if phase == 0 { 0 } else { params.node_limit };
        let starts: Vec<Option<Vec<f64>>> = todo.iter().map(|&c| res[c].as_ref().and_then(|r| r.x.clone())).collect();
        let tr = std::time::Instant::now();
        let out: Vec<(usize, MipResult, f64, f64)> = if par {
            // 成分を並べて同時に解くときは、各スレッドの成分 ([`super::trace_inc_thread_cur`]) で受け取る
            cur(usize::MAX);
            let wsum: usize = todo.iter().map(|&c| size(c)).sum::<usize>().max(1);
            let wall = wall_left(t0);
            for &c in &todo {
                off[c] = scale.offset(c, &res);
                super::trace_inc_comp_off(c, off[c]);
            }
            let off = &off;
            let items: Vec<(usize, f64, Option<Vec<f64>>)> = todo.iter().zip(starts).map(|(&c, st)| (c, ticks_left * size(c) as f64 / wsum as f64, st)).collect();
            let sizes: Vec<usize> = todo.iter().map(|&c| size(c)).collect();
            crate::simplex::par_components_dedicated(&items, &sizes, params.threads, |(c, b, st)| {
                let _h = HardScope::enter(hard);
                // 時間の上限は、この成分を解き始める時点の外側の残り (壁時計の安全網。止まる点は手間の予算 `b` で決まる)。段の始めの残り `wall` を
                // そのまま渡すと、後から始まる成分 (スレッドより成分が多いとき) が外側の上限を越えた (cygnet の 4T・60 秒で 81 秒、
                // analysis/hybrid_20261202 41 節)。時間の割合で決まる量の基準 (`tl_base`) は段の始めの残りのまま (スレッド数によらない)
                let child = MipParams { time_limit: wall_left(t0), tl_base: wall, threads: 1, restarts: 0, cutoff: f64::INFINITY, node_limit, chain_id: super::origchk::child_id(params.chain_id), ..params };
                // 1 スレッドの成分の求解の LP の設定 ([`super::solve_mip`] が 1 スレッドで置くものと同じ)
                let prev = LpTls { race: 1, seq: crate::simplex::mip_lp::g5seq_on() }.install();
                // 全体の暫定解の記録で、このスレッドの値がどの成分のものかを分かるようにする
                super::trace_inc_thread_cur(*c);
                let (r, used, kp) = solve_child_keep(&comps[*c], off[*c], child, Some(*b), st.clone(), keep_on && off[*c] == 0.0);
                if kp.is_some() {
                    *keeps[*c].lock().unwrap_or_else(|e| e.into_inner()) = kp;
                }
                record_comp(&r, off[*c], params.submip);
                super::trace_inc_thread_cur(usize::MAX);
                prev.install();
                (*c, r, used, *b)
            })
        } else {
            let mut v = Vec::with_capacity(todo.len());
            for (q, (&c, st)) in todo.iter().zip(starts).enumerate() {
                let w_rest: usize = todo[q..].iter().map(|&d| size(d)).sum::<usize>().max(1);
                // 根だけの段は残りの時間の全部を渡す (根を終えたら一時停止して次の成分へ。小さい順なので大きい成分ほど後になる)。
                // 大きさの比で分けると、根の LP の重い成分が根を終えられずに時間切れになり、下界が -inf になる (cygnet の 1T 60 秒)
                // 根の中の時間の割合で決まる量 (カットのラウンド・ヒューリスティクスの取り分。`MipParams::frac_tl`) は大きさの比の分 `share` を基準にし、
                // 期限だけを残りの全部にする (期限まで全部を基準にすると、根の処理がその分だけ伸び、後の成分に時間が残らない)
                let share = left_now() * size(c) as f64 / w_rest as f64;
                // 1 スレッドの手間の時計 (`ENOMOTO_MIP_DET1T` の `k`) では、時間の割合で決まる量の基準 (`tl_base`) を手間で数えた残りから決める。
                // 壁時計の残りだと、前の成分・前処理の壁時計の秒で根のカットのループの上限などが走りごとに変わった (mzzv42z 1T でノード数 0 / 12)。
                // 期限も手間の持ち分で決める ([`give`])
                let share_base = super::solver::det1t_left().map_or(share, |l| l * size(c) as f64 / w_rest as f64);
                // 値に `w` があれば根だけの段に残りの全部を渡す (親の (ii)。根の重い成分が先に時間を使い切り、後の成分に何も残らないことがある:
                // cygnet の 1T 60 秒では 6 成分のうち 2 つしか根に入れず、暫定解もそろわなかった。analysis/components_20261201)
                let whole = val().is_some_and(|v| v.contains('w'));
                let budget = if phase == 0 && whole { left_now() } else { share };
                let (budget, wall_end, tk) = give(budget, w_rest == size(c));
                let child = MipParams { time_limit: budget, wall_end, tl_base: if whole || super::solver::det1t_left().is_some() { share_base } else { budget }, restarts: 0, cutoff: f64::INFINITY, node_limit, chain_id: super::origchk::child_id(params.chain_id), ..params };
                // 根だけの段は一時停止できる形で解き (根の処理を終えて木に入るところで止まって待つ)、次の段はその続きから解く
                // (根の LP・カット・暫定解を持ったまま。解き直すと根の処理を繰り返す)
                cur(c);
                let (r, used) = if phase == 0 {
                    let (h, link) = spawn_resumable(&comps[c], child, st);
                    match link.wait() {
                        Some(r) => {
                            paused[c] = Some(super::solver::PausedSubmip {
                                handle: Some(h),
                                link,
                                ctl: None,
                                node_limit: 0,
                                nodes: r.nodes,
                                iters: r.lp_iterations,
                                objective: r.objective,
                                nfree: 0,
                                nint: 0,
                                at: std::time::Instant::now(),
                                parallel: false,
                            });
                            (r, 0.0)
                        }
                        None => (h.join().unwrap_or_else(|e| std::panic::resume_unwind(e)), 0.0),
                    }
                } else if let Some(ps) = paused[c].take() {
                    let cmd = super::solver::ResumeCmd { node_limit: params.node_limit, secs: budget, cutoff: f64::INFINITY, iters: 0, tag: None };
                    // 再開の結果のノード数・反復は根からの通算なので、根だけの段の分を引く (合わせるときに足し直す)
                    let (n0, i0) = res[c].as_ref().map_or((0, 0), |r| (r.nodes, r.lp_iterations));
                    match ps.resume(cmd) {
                        Some(r) => (MipResult { nodes: r.nodes.saturating_sub(n0), lp_iterations: r.lp_iterations.saturating_sub(i0), ..r }, 0.0),
                        None => (res[c].clone().expect("the paused component has a result"), 0.0),
                    }
                } else {
                    // 先に解いた成分の値 (`v`、この段でまだ `res` に入れていない) も使う
                    let known = |d: usize| v.iter().rev().find(|t: &&(usize, MipResult, f64, f64)| t.0 == d).map(|t| &t.1).or(res[d].as_ref());
                    off[c] = scale.offset_by(c, known);
                    super::trace_inc_comp_off(c, off[c]);
                    let (r, used, kp) = solve_child_keep(&comps[c], off[c], child, tk, st, keep_on && off[c] == 0.0);
                    if kp.is_some() {
                        *keeps[c].lock().unwrap_or_else(|e| e.into_inner()) = kp;
                    }
                    (r, used)
                };
                record_comp(&r, off[c], params.submip);
                // 根の LP を終えられずに時間切れになった成分の下界を、次の成分が残りの時間を使い切る前に LP 緩和で補う ([`relaxed_bound`])
                let r = if r.best_bound == f64::NEG_INFINITY && matches!(r.status, MipStatus::TimeLimit | MipStatus::NodeLimit) && paused[c].is_none() && lp_try && has_time() {
                    let (lb, tk) = relaxed_bound(&comps[c], lp_budget, hard);
                    lp_try = lb > f64::NEG_INFINITY;
                    if params.verbose {
                        eprintln!("MIP: COMPSPLIT: component {c} stopped without a bound; bound of its LP relaxation {lb:.10e} (work {tk:.3e})");
                    }
                    MipResult { best_bound: r.objective.map_or(lb, |z| lb.min(z)), ..r }
                } else {
                    r
                };
                let stop = r.status == MipStatus::Infeasible;
                v.push((c, r, used, budget));
                if stop {
                    break;
                }
            }
            v
        };
        for (c, r, used, budget) in out {
            ticks_left = (ticks_left - used).max(0.0);
            user_log!(
                "Component {c} ({} columns, {} rows, round {}): {:?} objective {:?} bound {:e} nodes {} (budget {:.3e}{})",
                comps[c].sub.n,
                comps[c].sub.m,
                round + 1,
                r.status,
                r.objective,
                r.best_bound,
                r.nodes,
                budget,
                if par { " ticks" } else { " s" }
            );
            infeasible |= r.status == MipStatus::Infeasible;
            root_only[c] = phase == 0;
            res[c] = Some(merge(res[c].take(), r));
        }
        if params.verbose {
            eprintln!("MIP: COMPSPLIT: round {} done in {:.2}s", round + 1, tr.elapsed().as_secs_f64());
        }
        // 次の段: 根だけの段の後は最適・実行不能・非有界でない成分の全部、全部の段の後は時間切れの成分 (新しい閾値はない: 残りの時間を
        // その成分の大きさの比で分ける)
        todo = order
            .iter()
            .copied()
            .filter(|&c| {
                res[c].as_ref().is_some_and(|r| {
                    if phase == 0 {
                        matches!(r.status, MipStatus::NodeLimit | MipStatus::TimeLimit | MipStatus::NotSolved)
                    } else {
                        r.status == MipStatus::TimeLimit
                    }
                })
            })
            .collect();
        if !has_time() || (par && ticks_left <= 0.0) {
            break;
        }
    }
    // 根だけの段で止めたまま時間が尽きた成分は、ノードの上限ではなく時間切れとして扱う
    for c in 0..k {
        if root_only[c] {
            if let Some(r) = res[c].as_mut().filter(|r| r.status == MipStatus::NodeLimit) {
                r.status = MipStatus::TimeLimit;
            }
        }
    }
    // 値の見当がつかずに自分の大きさの許容で解いた成分を、全成分の値がそろってから確かめる: 全体の目的値の大きさが成分のものより小さければ、
    // 許容が緩すぎる。見つけた解から、全体の尺度で 1 回だけ解き直す
    if !infeasible && scale.tight {
        for &c in &order {
            let o = scale.offset(c, &res);
            if exact[c] || off[c] != 0.0 || o == 0.0 || res[c].as_ref().is_none_or(|r| r.status != MipStatus::Optimal) {
                continue;
            }
            let old = res[c].take().expect("checked above");
            let (left, wall_end, tk) = give(left_now(), true);
            off[c] = o;
            super::trace_inc_comp_off(c, o);
            cur(c);
            let z = old.objective.expect("offset needs the value");
            user_log!("Component {c}: solving again with the tolerances of the whole objective ({:e} instead of {:e})", z + o, z);
            let child = MipParams { time_limit: left, wall_end, tl_base: left, restarts: 0, cutoff: f64::INFINITY, ..params };
            // 時間が残っていなければ、最適とは言わず、緩い許容で閉じた分だけ下げた下界を返す
            let lb = z - (params.rel_gap * z.abs()).max(params.abs_gap).max(1e-9 * z.abs().max(1.0));
            let old = MipResult { status: MipStatus::TimeLimit, best_bound: old.best_bound.min(lb), ..old };
            res[c] = Some(if has_time() {
                KEEP_IN.with(|s| *s.borrow_mut() = keeps[c].lock().unwrap_or_else(|e| e.into_inner()).take());
                let (r, _) = solve_child(&comps[c], o, child, tk, old.x.clone());
                KEEP_IN.with(|s| *s.borrow_mut() = None);
                record_comp(&r, o, params.submip);
                merge(Some(old), r)
            } else {
                old
            });
        }
    }
    // 利用者のギャップは全体の値についての約束。成分ごとに同じ相対ギャップを使うと、値が打ち消し合う問題で残りの差の合計が全体の許容を越える
    // (指定 0.1 で 0.108)。越えていれば、差の大きい成分から、全体の許容 (絶対値) からほかの成分の差を引いた分を許容にして解き直す
    // (解き直しで全体の値が下がると許容も縮むので、収まるまで繰り返す。ギャップ 0 で解いた成分 (`done`) は繰り返さない)
    if !infeasible && !params.submip && params.gap_given() {
        let mult = |c: usize| 1.0 + (0..k).filter(|&d| iso[d].as_ref().is_some_and(|(r, _)| *r == c)).count() as f64;
        let mut done = vec![false; k];
        while order.iter().all(|&c| res[c].as_ref().is_some_and(|r| r.status == MipStatus::Optimal && r.objective.is_some())) {
            let gap = |c: usize| {
                let r = res[c].as_ref().expect("checked above");
                mult(c) * (r.objective.unwrap_or(0.0) - r.best_bound).max(0.0)
            };
            let z = constant + order.iter().map(|&c| mult(c) * res[c].as_ref().and_then(|r| r.objective).unwrap_or(0.0)).sum::<f64>();
            let scale = z.abs().max(1.0);
            let tol = params.abs_gap.max(params.rel_gap * scale);
            let total: f64 = order.iter().map(|&c| gap(c)).sum();
            if total <= tol + 1e-9 * scale {
                break;
            }
            let Some(c) = order.iter().copied().filter(|&c| !done[c] && gap(c) > 0.0).max_by(|&a, &b| gap(a).total_cmp(&gap(b))) else { break };
            let allow = ((tol - (total - gap(c))) / mult(c)).max(1e-9);
            done[c] = allow <= 1e-9;
            let before = gap(c);
            user_log!("Component {c}: the gaps of the components add up to {total:e} (allowed {tol:e}); solving again with the absolute gap {allow:e}");
            let old = res[c].take().expect("checked above");
            let old = MipResult { status: MipStatus::TimeLimit, ..old };
            res[c] = Some(if has_time() {
                cur(c);
                let (left, wall_end, tk) = give(left_now(), true);
                let child = MipParams { time_limit: left, wall_end, tl_base: left, restarts: 0, cutoff: f64::INFINITY, rel_gap: 0.0, abs_gap: allow, ..params };
                let (r, _) = solve_child(&comps[c], off[c], child, tk, old.x.clone());
                record_comp(&r, off[c], params.submip);
                merge(Some(old), r)
            } else {
                old
            });
            // 解き直しても差が半分にもならない成分は、LP の許容の差が残っている (許容を狭めても縮まない)。繰り返すと終わらない
            // (fuzz_switch の種 76554・91822・96752: 差 7e-7 のまま回り続けた。analysis/widecoef_20261224 の 75 節)
            let after = res[c].as_ref().map_or(0.0, |r| mult(c) * (r.objective.unwrap_or(0.0) - r.best_bound).max(0.0));
            done[c] |= after > 0.5 * before;
        }
    }
    // 写しに代表の解を写す。写した解が写した先で実行可能でなければ、その成分を残りの時間で解く
    if !infeasible {
        for d in 0..k {
            let Some((rep, map)) = &iso[d] else { continue };
            let Some(r) = res[*rep].clone() else { continue };
            let mut rd = r.clone();
            rd.nodes = 0;
            rd.lp_iterations = 0;
            if let Some(x) = &r.x {
                let mut y = vec![0.0; comps[d].sub.n];
                for (t, &v) in x.iter().enumerate() {
                    y[map[t]] = v;
                }
                if comps[d].sub.is_feasible(&y, 1e-6) {
                    rd.objective = Some(comps[d].sub.objective(&y));
                    rd.x = Some(y);
                } else {
                    if params.verbose {
                        eprintln!("MIP: COMPSPLIT: the copied solution is infeasible in component {d}; solving it separately");
                    }
                    let (left, wall_end, tk) = give(left_now(), true);
                    let child = MipParams { time_limit: left, wall_end, tl_base: left, restarts: 0, cutoff: f64::INFINITY, chain_id: super::origchk::child_id(params.chain_id), ..params };
                    cur(d);
                    rd = solve_child(&comps[d], 0.0, child, tk, None).0;
                }
            }
            res[d] = Some(rd);
        }
    }
    // 根の LP・根の下界の記録を全体の値にまとめる (記録だけ。結果のない成分は -inf で、まとめた値が有限でなければ置かない)
    if sub_split {
        super::trace_inc_comp_restore(outer_trace);
    } else {
        super::comp_root_finish(&res.iter().map(|r| r.as_ref().map_or(f64::NEG_INFINITY, |r| r.best_bound)).collect::<Vec<_>>());
        super::trace_inc_comp(0.0, None);
    }
    Some(combine(p, &comps, res, constant, t0))
}

/// 成分の求解の許容の尺度。求解の中の許容 (相対ギャップ、刈りの 1e-9 など) は、解く問題の目的値の大きさに比例する。成分だけの目的値で測ると、
/// 定数やほかの成分と打ち消し合う問題で緩すぎる: scripts/lp_fuzz_wide.py の MIP の種 5155 (WIDE_EQ=all) は定数 −4.6e10 が前処理で出て、
/// 目的値 4.6e10 の成分が差 43 を「閉じた」とみなし、最適値 194.1 の問題で 235.9 を最適と返していた (analysis/wrongans_20261224)。
/// 定数とほかの成分の今の値の和を目的の定数として渡すと、成分の求解の目的値は全体の目的値になる。渡すのは許容が厳しくなるとき
/// (全体の値の大きさが成分の値の大きさより小さいとき) だけなので、打ち消し合いのない問題では何も変わらない。
/// `ENOMOTO_MIP_COMPSCALE=0` で前の形
struct Scale {
    constant: f64,
    /// 成分ごとに値を取る成分 (自分、写しなら代表)
    rep: Vec<usize>,
    tight: bool,
}

impl Scale {
    /// 成分 `c` に渡す目的の定数 (渡さないなら 0)。`known(d)` は成分 `d` の今までの結果
    fn offset_by<'a>(&self, c: usize, known: impl Fn(usize) -> Option<&'a MipResult>) -> f64 {
        if !self.tight {
            return 0.0;
        }
        let val = |d: usize| known(self.rep[d]).and_then(|r| r.objective);
        let Some(z) = val(c) else { return 0.0 };
        let mut o = self.constant;
        for d in (0..self.rep.len()).filter(|&d| d != c) {
            let Some(v) = val(d) else { return 0.0 };
            o += v;
        }
        if o.is_finite() && (z + o).abs().max(1.0) < z.abs() { o } else { 0.0 }
    }

    fn offset(&self, c: usize, res: &[Option<MipResult>]) -> f64 {
        self.offset_by(c, |d| res[d].as_ref())
    }
}

/// 成分の求解の結果の値を、その成分の値として全体の暫定解の記録 ([`super::record_incumbent`]) に入れる (今の成分は呼び出し側が置いたもの)。
/// 前処理だけで閉じた成分などは成分の求解の中で暫定解を記録しないことがあり、そのままでは全成分がそろわず、全体の値が段の終わりまで
/// 記録されなかった (supportcase12 の 318 成分、analysis/hybrid_20261202 40 節)
fn record_comp(r: &MipResult, off: f64, submip: bool) {
    if let (Some(z), false) = (r.objective, submip) {
        super::record_incumbent(z + off);
    }
}

/// 行のない成分の最適解: 列ごとに、費用が正なら下限、負なら上限、0 なら境界の中で 0 に最も近い値。整数列の境界は丸め済み
/// ([`MipProblem::col_lo`]) なので値も整数になる。行があるか、選ぶ境界が無限 (非有界) なら `None` (いつもの求解に任せる)
fn rowless_optimum(sub: &MipProblem) -> Option<Vec<f64>> {
    if sub.m > 0 {
        return None;
    }
    let x: Vec<f64> = (0..sub.n)
        .map(|j| {
            let (lo, up, c) = (sub.col_lo[j], sub.col_up[j], sub.cost[j]);
            if c > 0.0 {
                lo
            } else if c < 0.0 {
                up
            } else {
                0.0f64.max(lo).min(up)
            }
        })
        .collect();
    // 境界が食い違う・整数でないときも、いつもの求解に任せる
    sub.is_feasible(&x, 0.0).then_some(x)
}

/// 成分を 1 つ解く (中では分け直さない)。`ticks` があればその手間を期限にする ([`crate::ticks::with_budget`])。`start` は最初の暫定解
/// (成分の空間。[`super::RESTART_SOL`] で渡す)。`off` が 0 でなければ目的の定数として足した問題を解き、結果からは引いて返す ([`Scale`])。
/// 返す 2 つ目の値は使った手間
fn solve_child(comp: &Comp, off: f64, child: MipParams, ticks: Option<f64>, start: Option<Vec<f64>>) -> (MipResult, f64) {
    let _g = ChildScope::enter();
    let _rowerr = crate::presolve::rowerr::Carried::enter(comp.err.clone());
    let sub = &comp.sub;
    if let Some(x) = start {
        super::RESTART_SOL.with(|s| *s.borrow_mut() = Some(x));
    }
    let t0 = crate::ticks::total();
    let shifted = (off != 0.0).then(|| {
        let mut q = sub.clone();
        q.offset += off;
        q
    });
    let sub = shifted.as_ref().unwrap_or(sub);
    let mut r = match ticks {
        Some(b) => crate::ticks::with_budget(b, || super::solve_problem(sub, child, true)),
        None => super::solve_problem(sub, child, true),
    };
    if off != 0.0 {
        r.objective = r.objective.map(|z| z - off);
        r.best_bound -= off;
    }
    (r, crate::ticks::total() - t0)
}

/// 成分の LP 緩和の値 (成分の下界) を、手間 `budget` と期限 `hard` の中で求める。終わらなければ -inf。返す 2 つ目の値は使った手間。
/// 時間は成分の大きさの比で分けるので、とても小さい成分の持ち分は前処理にも足りず、根の LP の前に時間切れになる。後の大きい成分が残りを
/// 使い切ると解き直しもなく、全体の下界 (成分の和) が -inf になっていた (snp-02-004-104 の 1T・600 秒: 13.9 万列の成分の横の 3 列の成分の
/// 持ち分は 200 秒の走で 2.3 ミリ秒。analysis/snpbound_20261229)。行は、成分の求解と同じだけ (桁落ちの誤差の分) 緩める
fn relaxed_bound(comp: &Comp, budget: f64, hard: Option<std::time::Instant>) -> (f64, f64) {
    let _rowerr = crate::presolve::rowerr::Carried::enter(comp.err.clone());
    let relaxed = super::rowerr_relaxed(&comp.sub);
    let q = relaxed.as_ref().unwrap_or(&comp.sub);
    let t0 = crate::ticks::total();
    let lb = crate::ticks::with_budget(budget, || {
        let mut lp = crate::simplex::mip_lp::TwoStageLp::new(&q.col_lo, &q.col_up, &q.cost, &q.rows, &q.row_lo, &q.row_up);
        let st = lp.solve(&super::lp::SolveLimits { deadline: hard, ..Default::default() });
        if st == super::lp::LpStatus::Optimal { lp.objective() + q.offset } else { f64::NEG_INFINITY }
    });
    (if lb.is_nan() { f64::NEG_INFINITY } else { lb }, crate::ticks::total() - t0)
}

/// 試作 `ENOMOTO_MIP_SUMCUT` ([`super::sumcut`]) の子を、このスレッドで 1 スレッドの求解の設定にして解く (成分の子と同じく、一番外の求解だけの部品は使わない)
pub(super) fn solve_side(p: &MipProblem, params: MipParams, stop: std::sync::Arc<std::sync::atomic::AtomicBool>) -> MipResult {
    let _g = ChildScope::enter();
    LpTls { race: 1, seq: crate::simplex::mip_lp::g5seq_on() }.install();
    crate::cancel::with_token(Some(stop), || super::solve_problem(p, params, true))
}

/// 基底のない LP の求解のスレッドローカルの設定 (同時実行の本数、1 スレッドの二段解法 → 内点法の順)
#[derive(Clone, Copy)]
struct LpTls {
    race: usize,
    seq: bool,
}

impl LpTls {
    fn current() -> Self {
        let race = crate::simplex::mip_lp::cold_race_threads();
        let seq = crate::simplex::mip_lp::set_seq_ipm(false);
        crate::simplex::mip_lp::set_seq_ipm(seq);
        LpTls { race, seq }
    }

    /// このスレッドに置き、前の値を返す
    fn install(self) -> Self {
        LpTls { race: crate::simplex::mip_lp::set_cold_race_threads(self.race), seq: crate::simplex::mip_lp::set_seq_ipm(self.seq) }
    }
}

/// 成分を一時停止できる形で別のスレッドで解き始める (根だけの段、[`super::solver::spawn_resumable_submip`] と同じ受け渡し)。
/// ノードの上限で一時停止すると、呼び出し側の [`super::solver::ResumeParent::wait`] にその時点の結果 (成分の空間) が届く。
/// 打ち切りのトークン・期限・止める合図と、今のスレッド数の rayon のプールを引き継ぐ (利用者向けのログはこのスレッドからは出ない)
fn spawn_resumable(comp: &Comp, child: MipParams, start: Option<Vec<f64>>) -> (std::thread::JoinHandle<MipResult>, super::solver::ResumeParent) {
    let (sub, err) = (comp.sub.clone(), comp.err.clone());
    let token = crate::cancel::current();
    let deadline = crate::cancel::deadline();
    let ih = crate::cancel::inherit();
    let threads = rayon::current_num_threads().max(1);
    // 基底のない LP の同時実行の本数と、1 スレッドの二段解法 → 内点法の順 (G5SEQ) はスレッドローカル ([`super::solve_mip`] が置く) なので引き継ぐ。
    // 引き継がないと別のスレッドの成分の根の LP が二段解法だけになり、cygnet の成分は根の LP が終わらなかった
    let lp_tls = LpTls::current();
    let hard = HARD_DL.with(|d| d.get());
    let (link, parent) = super::solver::resume_link();
    let h = std::thread::Builder::new()
        .name("enomoto-comp".into())
        .stack_size(super::SOLVE_STACK)
        .spawn(crate::mip::domain::own(move || {
            crate::solvestack::enter(super::SOLVE_STACK);
            let run = move || {
                crate::cancel::with_deadline(deadline, || {
                    crate::cancel::with_token(token, || {
                        ih.run(|| {
                            let _g = ChildScope::enter();
                            let _h = HardScope::enter(hard);
                            let _rowerr = crate::presolve::rowerr::Carried::enter(err);
                            lp_tls.install();
                            if let Some(x) = start {
                                super::RESTART_SOL.with(|s| *s.borrow_mut() = Some(x));
                            }
                            COMP_LINK.with(|s| *s.borrow_mut() = Some(link));
                            let r = super::solve_problem(&sub, child, true);
                            // 取り出されなかった合図を落とし、呼び出し側の待ちを終わらせる
                            COMP_LINK.with(|s| *s.borrow_mut() = None);
                            r
                        })
                    })
                })
            };
            match rayon::ThreadPoolBuilder::new().num_threads(threads).stack_size(super::SOLVE_STACK).start_handler(|_| crate::solvestack::enter(super::SOLVE_STACK)).thread_name(|j| format!("enomoto-comp-{j}")).build() {
                Ok(pool) => pool.install(super::domain::own(run)),
                Err(_) => run(),
            }
        }))
        .expect("failed to spawn a component thread");
    (h, parent)
}

/// 同じ成分を 2 回解いた結果を合わせる (下界は大きい方、暫定解は良い方。2 回目が最適・実行不能ならそれ)。
fn merge(old: Option<MipResult>, new: MipResult) -> MipResult {
    let Some(old) = old else { return new };
    if matches!(new.status, MipStatus::Optimal | MipStatus::Infeasible | MipStatus::Unbounded | MipStatus::InfeasibleOrUnbounded) {
        return MipResult { nodes: old.nodes + new.nodes, lp_iterations: old.lp_iterations + new.lp_iterations, ..new };
    }
    let take_new = match (old.objective, new.objective) {
        (_, None) => false,
        (None, Some(_)) => true,
        (Some(a), Some(b)) => b < a,
    };
    let (x, objective) = if take_new { (new.x, new.objective) } else { (old.x, old.objective) };
    MipResult { status: new.status, x, objective, best_bound: old.best_bound.max(new.best_bound), nodes: old.nodes + new.nodes, lp_iterations: old.lp_iterations + new.lp_iterations }
}

/// 成分ごとの結果から全体の結果を作る (解いていない成分は `None`)。
fn combine(p: &MipProblem, comps: &[Comp], res: Vec<Option<MipResult>>, constant: f64, t0: std::time::Instant) -> MipResult {
    let nodes = res.iter().flatten().map(|r| r.nodes).sum();
    let lp_iterations = res.iter().flatten().map(|r| r.lp_iterations).sum();
    let st = |s: MipStatus| res.iter().flatten().any(|r| r.status == s);
    let all_x = res.iter().all(|r| r.as_ref().is_some_and(|r| r.x.is_some()));
    let status = if st(MipStatus::Infeasible) {
        MipStatus::Infeasible
    } else if st(MipStatus::InfeasibleOrUnbounded) {
        MipStatus::InfeasibleOrUnbounded
    } else if st(MipStatus::Unbounded) {
        if all_x {
            MipStatus::Unbounded
        } else {
            MipStatus::InfeasibleOrUnbounded
        }
    } else if res.iter().all(|r| r.as_ref().is_some_and(|r| r.status == MipStatus::Optimal)) {
        MipStatus::Optimal
    } else if st(MipStatus::TimeLimit) || res.iter().any(|r| r.is_none()) {
        MipStatus::TimeLimit
    } else if st(MipStatus::NodeLimit) {
        MipStatus::NodeLimit
    } else {
        MipStatus::NotSolved
    };
    let mut out = MipResult { status, x: None, objective: None, best_bound: f64::NEG_INFINITY, nodes, lp_iterations };
    match status {
        MipStatus::Infeasible => {
            out.best_bound = f64::INFINITY;
        }
        MipStatus::Unbounded | MipStatus::InfeasibleOrUnbounded => {}
        _ => {
            out.best_bound = constant + res.iter().map(|r| r.as_ref().map_or(f64::NEG_INFINITY, |r| r.best_bound)).sum::<f64>();
            if all_x {
                let mut x: Vec<f64> = p.col_lo.clone();
                for (c, r) in res.iter().enumerate() {
                    let xc = r.as_ref().and_then(|r| r.x.as_ref()).expect("all components have a solution");
                    for (t, &j) in comps[c].cols.iter().enumerate() {
                        x[j] = xc[t];
                    }
                }
                // 成分の求解は桁落ちした行を誤差の分だけ緩めて解くので (`super::rowerr_sides`)、合わせた解も同じだけ緩めた行で確かめる。緩める前の行で
                // 確かめて正しい最適解を捨て、「結論なし」にしていた (lp_fuzz_wide の種 9034706、analysis/widecoef_20261224 の 49 節)。
                // 元の問題での確かめは、この後の後処理でする
                if p.is_feasible(&x, 1e-6) || super::rowerr_relaxed(p).is_some_and(|q| q.is_feasible(&x, 1e-6)) {
                    let z = p.objective(&x);
                    out.best_bound = out.best_bound.min(z);
                    out.objective = Some(z);
                    out.x = Some(x);
                } else {
                    diag_log!("MIP: COMPSPLIT: the combined solution is infeasible in the presolved problem (dropped)");
                    if out.status == MipStatus::Optimal {
                        out.status = MipStatus::NotSolved;
                    }
                }
            } else if out.status == MipStatus::Optimal {
                out.status = MipStatus::NotSolved;
            }
        }
    }
    {
        user_log!("Components: combined {:?} objective {:?} bound {:e} nodes {} ({:.2}s)", out.status, out.objective, out.best_bound, out.nodes, t0.elapsed().as_secs_f64());
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    fn rowless(col: &[(f64, f64, f64, bool)]) -> MipProblem {
        let v = |f: fn(&(f64, f64, f64, bool)) -> f64| col.iter().map(f).collect::<Vec<f64>>();
        MipProblem::from_rows(v(|c| c.0), v(|c| c.1), v(|c| c.2), 0.0, 1.0, col.iter().map(|c| c.3).collect(), Vec::new(), Vec::new(), Vec::new())
    }

    #[test]
    fn rowless_component_is_solved_from_costs_and_bounds() {
        let inf = f64::INFINITY;
        // (下限, 上限, 費用, 整数か)
        let p = rowless(&[(-2.0, 5.0, 3.0, true), (-2.5, 5.5, -1.0, false), (1.0, 4.0, 0.0, true), (-inf, inf, 0.0, false), (-inf, -3.0, 0.0, true), (0.0, inf, 1.0, false)]);
        let x = rowless_optimum(&p).expect("bounded");
        assert_eq!(x, vec![-2.0, 5.5, 1.0, 0.0, -3.0, 0.0]);
        assert_eq!(p.objective(&x), -11.5);
        // 非有界は任せる
        assert!(rowless_optimum(&rowless(&[(0.0, inf, -1.0, false)])).is_none());
        assert!(rowless_optimum(&rowless(&[(-inf, 0.0, 1.0, true)])).is_none());
        // 整数列の境界は `from_rows` が丸める
        assert_eq!(rowless_optimum(&rowless(&[(0.5, 3.0, 1.0, true)])), Some(vec![1.0]));
    }
    /// 前処理の途中で時間切れになった小さい成分の下界は、LP 緩和で補う (snp-02-004-104 の 1T の形: 流れの保存の行 1 本と、費用が 10000・-9999.4 の無限の列)
    #[test]
    fn component_without_a_bound_gets_its_lp_relaxation() {
        let inf = f64::INFINITY;
        let comp = |up: f64, off: f64| Comp {
            sub: MipProblem::from_rows(vec![0.0; 3], vec![inf, inf, up], vec![10000.0, -9999.4, 0.5], off, 1.0, vec![false, false, true], vec![vec![(0, 1.0), (1, -1.0), (2, 1.0)]], vec![0.25], vec![inf]),
            err: Default::default(),
            cols: vec![0, 1, 2],
        };
        // x1 <= x0 + x2 - 0.25。x2 = 1・x1 = 0.75 が最小で、LP の値と整数の最適が一致する
        let c = comp(1.0, 3.0);
        let (lb, used) = relaxed_bound(&c, 1e9, None);
        assert!((lb - (3.0 + 0.5 - 0.75 * 9999.4)).abs() <= 1e-6, "{lb}");
        assert!(used > 0.0);
        let point = [0.0, 0.75, 1.0];
        assert!(c.sub.is_feasible(&point, 1e-9) && lb <= c.sub.objective(&point) + 1e-6);
        // 手間も時間もなければ、下界はないまま
        assert_eq!(relaxed_bound(&c, 0.0, Some(std::time::Instant::now())).0, f64::NEG_INFINITY);
        // 非有界な成分も -inf のまま
        assert_eq!(relaxed_bound(&comp(inf, 0.0), 1e9, None).0, f64::NEG_INFINITY);
    }
    /// 行のある成分 1〜2 個 (0〜3 の整数列 3 本、総当たり) に、行のない列 (同じ列の写し・費用 0 を含む) と打ち消し合う定数を混ぜ、総当たりの値と比べる
    /// (scripts/mip_fuzz_components.py の問題では行のない成分が前処理の後に残らず、この道を通らない)
    #[test]
    fn components_without_rows_match_enumeration() {
        let mut s = 20261225u64;
        let mut rnd = |n: u64| {
            s = s.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (s >> 33) % n
        };
        let mut solved = 0;
        for case in 0..120 {
            let (mut lo, mut up, mut cost, mut int) = (Vec::new(), Vec::new(), Vec::new(), Vec::new());
            let (mut rows, mut rlo, mut rup) = (Vec::new(), Vec::new(), Vec::new());
            let (mut best, mut feas) = (0.0f64, true);
            for _ in 0..1 + rnd(2) {
                let b = lo.len();
                let a: Vec<f64> = (0..3).map(|_| 1.0 + rnd(5) as f64).collect();
                let c: Vec<f64> = (0..3).map(|_| rnd(13) as f64 - 6.0).collect();
                let (l, u) = (rnd(12) as f64, 8.0 + rnd(12) as f64);
                let mut z = f64::INFINITY;
                for t in 0..64usize {
                    let x = [(t & 3) as f64, (t >> 2 & 3) as f64, (t >> 4) as f64];
                    let act: f64 = (0..3).map(|k| a[k] * x[k]).sum();
                    if act >= l && act <= u {
                        z = z.min((0..3).map(|k| c[k] * x[k]).sum());
                    }
                }
                feas &= z.is_finite();
                best += z;
                for k in 0..3 {
                    lo.push(0.0);
                    up.push(3.0);
                    cost.push(c[k]);
                    int.push(true);
                }
                rows.push((0..3).map(|k| (b + k, a[k])).collect::<Vec<_>>());
                rlo.push(l);
                rup.push(u);
            }
            for _ in 0..1 + rnd(4) {
                let l = rnd(9) as f64 - 4.0;
                let (u, c, i) = (l + 1.0 + rnd(5) as f64, rnd(5) as f64 - 2.0, rnd(2) == 0);
                for _ in 0..1 + rnd(2) {
                    lo.push(l);
                    up.push(u);
                    cost.push(c);
                    int.push(i);
                    best += (c * l).min(c * u);
                }
            }
            if !feas {
                continue;
            }
            // 3 回に 1 回は、定数で全体の値を 1 にする (許容の尺度 [`Scale`] の道)
            let off = if rnd(3) == 0 { 1.0 - best } else { 0.0 };
            let p = MipProblem::from_rows(lo, up, cost, off, 1.0, int, rows, rlo, rup);
            for threads in [1, 4] {
                let r = try_solve(&p, MipParams { threads, time_limit: 60.0, ..MipParams::default() }).expect("two or more components");
                assert_eq!(r.status, MipStatus::Optimal, "case {case}");
                let x = r.x.expect("solution");
                assert!(p.is_feasible(&x, 1e-6), "case {case}");
                let z = r.objective.expect("value");
                assert!((z - best - off).abs() <= 1e-6 && (p.objective(&x) - z).abs() <= 1e-6 && r.best_bound <= z + 1e-9, "case {case}: {z} / {}", best + off);
                assert!(r.best_bound >= z - 1e-6, "case {case}: bound {}", r.best_bound);
            }
            solved += 1;
        }
        assert!(solved >= 60, "{solved}");
    }
}
