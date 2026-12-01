//! 試作 `ENOMOTO_MIP_COMPSPLIT` (既定では使わない、analysis/components_20261201): 前処理の後の問題を、自由な列 (下限 < 上限) を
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
//! - 結果の合成: 1 つでも実行不能なら全体も実行不能。非有界は LP の成分分解 (`crate::simplex::combine_component_statuses`) と同じ
//!   考え方で、他の成分がすべて実行可能なら非有界、そうでなければ実行不能か非有界。全部が最適なら最適。それ以外 (時間切れなど) は
//!   下界を成分の下界の和、暫定解を全成分の暫定解がそろったときだけ合わせたものにする。
use super::problem::MipProblem;
use super::solver::{MipParams, MipResult, MipStatus};

thread_local! {
    /// 成分の求解の中か (中では分け直さない)
    static IN_CHILD: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// 試作 `ENOMOTO_MIP_COMPSPLIT` を使うか
pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_COMPSPLIT").is_some_and(|v| v != "0" && v != "off")
}

/// 成分の求解の中か
pub(crate) fn in_child() -> bool {
    IN_CHILD.with(|f| f.get())
}

/// 成分の求解の間だけ [`IN_CHILD`] を立てる
struct ChildScope(bool);

impl ChildScope {
    fn enter() -> Self {
        ChildScope(IN_CHILD.with(|f| f.replace(true)))
    }
}

impl Drop for ChildScope {
    fn drop(&mut self) {
        IN_CHILD.with(|f| f.set(self.0));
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
}

/// 成分 `cols` (列の番号の昇順) を取り出した問題。`fixed_act[i]` は行 `i` の固定された列の寄与
fn extract(p: &MipProblem, cols: &[usize], rows: &[usize], loc: &[usize], fixed_act: &[f64]) -> MipProblem {
    let pick = |v: &Vec<f64>| cols.iter().map(|&j| v[j]).collect::<Vec<f64>>();
    let sub_rows: Vec<Vec<(usize, f64)>> = rows
        .iter()
        .map(|&i| {
            let mut r: Vec<(usize, f64)> = p.rows[i].iter().filter(|&&(j, _)| p.col_lo[j] < p.col_up[j]).map(|&(j, a)| (loc[j], a)).collect();
            r.sort_unstable_by_key(|e| e.0);
            r
        })
        .collect();
    let mut q = MipProblem::from_rows(
        pick(&p.col_lo),
        pick(&p.col_up),
        pick(&p.cost),
        0.0,
        p.sense_sign,
        cols.iter().map(|&j| p.is_int[j]).collect(),
        sub_rows,
        rows.iter().map(|&i| p.row_lo[i] - fixed_act[i]).collect(),
        rows.iter().map(|&i| p.row_up[i] - fixed_act[i]).collect(),
    );
    // 両方の文字の列がこの成分にある含意だけを引き継ぐ (文字 `2j` は `x_j = 1`、`2j + 1` は `x_j = 0`)
    let inside = |j: usize| j < p.n && loc[j] != usize::MAX && cols.binary_search(&j).is_ok();
    let lit = |l: u32| -> u32 { 2 * loc[(l / 2) as usize] as u32 + (l % 2) };
    q.conflict_edges = p.conflict_edges.iter().filter(|&&(a, b)| inside((a / 2) as usize) && inside((b / 2) as usize)).map(|&(a, b)| (lit(a), lit(b))).collect();
    q.implied_bounds = p
        .implied_bounds
        .iter()
        .filter(|&&(j, _, k, _, _)| inside(j as usize) && inside(k as usize))
        .map(|&(j, v, k, u, b)| (loc[j as usize] as u32, v, loc[k as usize] as u32, u, b))
        .collect();
    q
}

/// 同型の成分: 成分 `c` について、代表 `r` (自分なら `None`) と、代表の列 `t` の写る先の `c` の中の番号 `map[t]`。
/// 問題全体の対称性の生成元が成分 A の列を成分 B の列へ写せば、A 全体が B 全体へ写る (自己同型は行でつながった成分を保つ)。
/// 生成元とその逆をたどって、各成分の代表からの写像を作る。写像の先で境界・整数性・費用が一致しないものは使わない。
fn iso_classes(p: &MipProblem, comps: &[Comp], comp_of: &[usize], verbose: bool) -> Vec<Option<(usize, Vec<usize>)>> {
    let k = comps.len();
    let mut out: Vec<Option<(usize, Vec<usize>)>> = vec![None; k];
    let (sym, _) = super::symmetry::detect(p, tunable!("ENOMOTO_T_MIP_SYM_TIME", 0.3, f64), usize::MAX, u64::MAX);
    let Some(sym) = sym else { return out };
    // 生成元とその逆
    let mut perms: Vec<Vec<usize>> = Vec::with_capacity(2 * sym.generators.len());
    for g in &sym.generators {
        let mut inv = vec![0usize; g.len()];
        for (j, &gj) in g.iter().enumerate() {
            inv[gj] = j;
        }
        perms.push(g.clone());
        perms.push(inv);
    }
    let mut seen = vec![false; k];
    let mut n_copies = 0usize;
    for r in 0..k {
        if seen[r] {
            continue;
        }
        seen[r] = true;
        // 代表の列 t の写る先 (元の問題の列の番号)
        let mut stack: Vec<(usize, Vec<usize>)> = vec![(r, comps[r].cols.clone())];
        while let Some((_, img)) = stack.pop() {
            for h in &perms {
                let b = comp_of[h[img[0]]];
                if b == usize::MAX || seen[b] {
                    continue;
                }
                let img_b: Vec<usize> = img.iter().map(|&j| h[j]).collect();
                if img_b.iter().any(|&j| comp_of[j] != b) {
                    continue;
                }
                seen[b] = true;
                // 写像の先の成分の中の番号
                let map: Vec<usize> = img_b.iter().map(|&j| comps[b].cols.binary_search(&j).expect("column in the component")).collect();
                let (sr, sb) = (&comps[r].sub, &comps[b].sub);
                let same = sr.n == sb.n
                    && sr.m == sb.m
                    && (0..sr.n).all(|t| sr.cost[t] == sb.cost[map[t]] && sr.col_lo[t] == sb.col_lo[map[t]] && sr.col_up[t] == sb.col_up[map[t]] && sr.is_int[t] == sb.is_int[map[t]])
                    && same_rows(sr, sb, &map);
                if same {
                    out[b] = Some((r, map));
                    n_copies += 1;
                }
                stack.push((b, img_b));
            }
        }
    }
    if verbose {
        eprintln!("MIP: COMPSPLIT: {} generators, {} of {} components are copies of another component", sym.generators.len(), n_copies, k);
    }
    out
}

/// `a` の列 `t` を `b` の列 `map[t]` に写すと、`a` の行の集まりが `b` の行の集まりに一致するか (行の中身のハッシュの多重集合で比べる)
fn same_rows(a: &MipProblem, b: &MipProblem, map: &[usize]) -> bool {
    let mut cnt: std::collections::HashMap<u64, i64> = std::collections::HashMap::new();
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
    if !on() || in_child() || params.submip || params.restarts > 0 {
        return None;
    }
    let t0 = std::time::Instant::now();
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
    let comps: Vec<Comp> = groups.into_iter().zip(&comp_rows).map(|(cols, rows)| Comp { sub: extract(p, &cols, rows, &loc, &fixed_act), cols }).collect();
    let k = comps.len();
    let iso = iso_classes(p, &comps, &comp_of, params.verbose);
    // 定数: 元の定数 + 固定された列の費用
    let constant = p.offset + (0..p.n).filter(|&j| !free(j)).map(|j| p.cost[j] * p.col_lo[j]).sum::<f64>();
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
    if env_str!("ENOMOTO_MIP_COMPSPLIT").is_some_and(|v| v.contains('d')) {
        eprintln!("COMPSPLIT: {} components, {} copies, {} to solve", k, k - order.len(), order.len());
    }
    let mut res: Vec<Option<MipResult>> = vec![None; k];
    let mut queue: std::collections::VecDeque<usize> = order.iter().copied().collect();
    // 写した解が実行可能でなかった成分は、代表の後で自分で解く
    while let Some(c) = queue.pop_front() {
        let left = (params.time_limit - t0.elapsed().as_secs_f64()).max(0.0);
        let w_rest: usize = queue.iter().map(|&d| size(d)).sum::<usize>() + size(c);
        let budget = left * size(c) as f64 / w_rest.max(1) as f64;
        let child = MipParams { time_limit: budget, tl_base: budget, restarts: 0, cutoff: f64::INFINITY, ..params };
        let tc = std::time::Instant::now();
        let r = {
            let _g = ChildScope::enter();
            super::solve_problem(&comps[c].sub, child, true)
        };
        {
            user_log!(
                "Component {c} ({} columns, {} rows): {:?} objective {:?} bound {:e} nodes {} in {:.2}s (budget {:.2}s)",
                comps[c].sub.n,
                comps[c].sub.m,
                r.status,
                r.objective,
                r.best_bound,
                r.nodes,
                tc.elapsed().as_secs_f64(),
                budget
            );
        }
        let stop = r.status == MipStatus::Infeasible;
        // この成分を代表とする写しに解を写す
        for d in 0..k {
            if let Some((rep, map)) = &iso[d] {
                if *rep != c || res[d].is_some() {
                    continue;
                }
                let mut rd = r.clone();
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
                        queue.push_back(d);
                        continue;
                    }
                }
                rd.nodes = 0;
                rd.lp_iterations = 0;
                res[d] = Some(rd);
            }
        }
        res[c] = Some(r);
        if stop {
            break;
        }
    }
    Some(combine(p, &comps, res, constant, t0))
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
                if p.is_feasible(&x, 1e-6) {
                    let z = p.objective(&x);
                    out.best_bound = out.best_bound.min(z);
                    out.objective = Some(z);
                    out.x = Some(x);
                } else {
                    eprintln!("MIP: COMPSPLIT: the combined solution is infeasible in the presolved problem (dropped)");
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
