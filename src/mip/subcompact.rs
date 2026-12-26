//! `ENOMOTO_MIP_SUBCOMPACT` (2026-12-24 から既定、利用者の承認「固定列の除去を既定化」。`=0`・`off` で前の形。analysis/subcompact_20261224):
//! サブ MIP から固定された列 (下限 = 上限) を取り除き、列の番号を詰めた問題を解いて、解を元の番号に戻す。
//!
//! 根拠 (P58・300 秒、(秒+10) の比 入/切): 1T 種 1・2 は 0.979 [0.955, 1.004]、4T 種 1〜5 は 1.005 [0.984, 1.027]。解けた数は 1T 99 → 98
//! (mas74 の種 2 が時間切れ)、4T 261 → 260、目的値の食い違い 0。4T では得は見えない。
//!
//! サブ MIP は親の問題の境界を締めただけのもので、固定した列 (親の前処理で固定されて番号だけ残った列を含む) が行列・LP・列ごとの表に
//! 残ったまま解いていた。前処理も列の番号を保つので消えない。再スタートの側には同じことをする [`super::restart_drop_fixed`] がもうある。
//!
//! - 入り口は [`super::solve_problem`] の始め 1 か所 ([`solve`])。逐次・別スレッド・一時停止できる RENS・入れ子のサブ MIP は全部ここを通る。
//! - 固定した列の値は行の両辺と目的の定数へ移す。文字がなくなった行は、成り立つことを確かめて落とす (成り立たなければ詰めずに、今の道に判定させる)。
//! - 含意 (`conflict_edges`・`implied_bounds`) は、片側が固定で決まったものを残る列の境界にしてから、残る列どうしのものだけを写す。
//! - サブ MIP に列の番号で渡すもの (親の基底・擬似費用・ヒントの点・開始解・一時停止の受け渡し) と、親と分け合うスレッドごとの記憶
//!   (支配の固定の成果 0 の記録・列挙の記憶の鍵) も写す。前処理で桁落ちした行の誤差の表 ([`crate::presolve::rowerr`]) は列の番号を含む指紋で
//!   引くので、詰めた行の指紋で作り直し、固定した列の寄与を右辺へ移した丸めも足す。慎重な解き直しの印・スレッド数は番号を含まないのでそのまま効く。
//!  対称性の表はサブ MIP では使わない ([`super::subb::sub_tables`]) ので写さない。
//! - 打ち切り値・下界・目的値は、固定した列の分を定数項に入れるので、親と同じ物差しのまま。
//! - どの呼び出しで詰めるかの線は置かない: 詰める手間は列と非零を 1 回なめる分で、サブ MIP の前処理が必ずなめる回数より少ない。
//!   固定された列がなければ何もしない。
use super::problem::MipProblem;
use super::solver::{self, MipParams, MipResult};
use std::sync::Arc;

pub(crate) fn on() -> bool {
    !env_str!("ENOMOTO_MIP_SUBCOMPACT").is_some_and(|v| v == "0" || v == "off")
}

/// 詰めた問題の点を元の番号に戻す写し: 詰めた列 `k` は元の列 `keep[k]`、ほかの列は `base` の値
#[derive(Clone)]
pub(crate) struct Expand {
    pub(crate) base: Arc<Vec<f64>>,
    pub(crate) keep: Arc<Vec<usize>>,
}

impl Expand {
    pub(crate) fn point(&self, y: &[f64]) -> Vec<f64> {
        let mut x = (*self.base).clone();
        for (&j, &v) in self.keep.iter().zip(y) {
            x[j] = v;
        }
        x
    }

    /// 元の番号の列ごとの並びから、残す列の分を取る
    fn sel<T: Clone>(&self, v: &[T]) -> Vec<T> {
        self.keep.iter().map(|&j| v[j].clone()).collect()
    }
}

thread_local! {
    /// 詰めたサブ MIP を解いている間の、列挙の記憶の鍵 ([`super::enum_row_key`]) に使う (一番外の列の数, 詰めた列 -> 一番外の列)
    static KEY_MAP: std::cell::RefCell<Option<(usize, Arc<Vec<usize>>)>> = const { std::cell::RefCell::new(None) };
}

/// 列挙の記憶の鍵に使う (列の数, 列の写し)。詰めたサブ MIP の中でなければ `None` (列の数が合わない問題でも `None`)
pub(crate) fn key_map(n: usize) -> Option<(usize, Arc<Vec<usize>>)> {
    KEY_MAP.with(|k| k.borrow().as_ref().filter(|m| m.1.len() == n).cloned())
}

/// 含意のうち、固定された列で片側が決まったものを、残る列の境界にする (変わらなくなるまで。矛盾すれば `None`)。
/// `cont` が偽なら連続列の境界は触らない (含意の境界は許容の分だけずれうる。外側の求解の [`super::dropmap`] はこちら)
pub(crate) fn apply_implications(p: &MipProblem, lo: &mut [f64], up: &mut [f64], cont: bool) -> Option<()> {
    if p.conflict_edges.is_empty() && p.implied_bounds.is_empty() {
        return Some(());
    }
    // 文字 `2j` は x_j = 1、`2j + 1` は x_j = 0
    let state = |l: u32, lo: &[f64], up: &[f64]| {
        let (j, want) = ((l / 2) as usize, if l % 2 == 0 { 1.0 } else { 0.0 });
        (lo[j] == up[j]).then(|| lo[j] == want)
    };
    let set = |j: usize, v: f64, lo: &mut [f64], up: &mut [f64]| {
        if v < lo[j] || v > up[j] {
            return None;
        }
        lo[j] = v;
        up[j] = v;
        Some(())
    };
    loop {
        let mut changed = false;
        for &(a, b) in &p.conflict_edges {
            for (s, t) in [(a, b), (b, a)] {
                if state(s, lo, up) == Some(true) && state(t, lo, up) != Some(false) {
                    set((t / 2) as usize, if t % 2 == 0 { 0.0 } else { 1.0 }, lo, up)?;
                    changed = true;
                }
            }
        }
        for &(j, v, k, upper, b) in &p.implied_bounds {
            let (j, k) = (j as usize, k as usize);
            let v = v as u8 as f64;
            let tol = 1e-6 * b.abs().max(1.0);
            if lo[j] == up[j] {
                if lo[j] != v || !cont && !p.is_int[k] {
                    continue;
                }
                let b = match (p.is_int[k], upper) {
                    (true, true) => (b + 1e-6).floor(),
                    (true, false) => (b - 1e-6).ceil(),
                    _ => b,
                };
                if upper && b < up[k] {
                    if b < lo[k] - tol {
                        return None;
                    }
                    // 許容の内の食い違いは今の境界に合わせる
                    if b.max(lo[k]) < up[k] {
                        up[k] = b.max(lo[k]);
                        changed = true;
                    }
                } else if !upper && b > lo[k] {
                    if b > up[k] + tol {
                        return None;
                    }
                    if b.min(up[k]) > lo[k] {
                        lo[k] = b.min(up[k]);
                        changed = true;
                    }
                }
            } else if (upper && lo[k] > b + tol) || (!upper && up[k] < b - tol) {
                // x_j = v の先が成り立たないので x_j はもう一方の値
                set(j, 1.0 - v, lo, up)?;
                changed = true;
            }
        }
        if !changed {
            return Some(());
        }
    }
}

/// 残る列どうしの含意を詰めた番号で `q` に入れる (`map`: 元の列 -> 新しい列)
pub(crate) fn map_implications(p: &MipProblem, q: &mut MipProblem, map: impl Fn(usize) -> Option<u32>) {
    let lit = |l: u32| map((l / 2) as usize).map(|k| 2 * k + l % 2);
    q.conflict_edges = p.conflict_edges.iter().filter_map(|&(a, b)| Some((lit(a)?, lit(b)?))).collect();
    q.implied_bounds = p.implied_bounds.iter().filter_map(|&(j, v, k, u, b)| Some((map(j as usize)?, v, map(k as usize)?, u, b))).collect();
}

/// 固定された列の分を引いた辺。引き算の丸めの分だけ整数からずれた値は整数に戻す (`mag` は足し引きした量の絶対値の和)
fn shift(b: f64, c: f64, mag: f64) -> f64 {
    if !b.is_finite() || mag == 0.0 {
        return b;
    }
    let r = b - c;
    let k = r.round();
    if (r - k).abs() <= 8.0 * f64::EPSILON * (mag + b.abs()) {
        k + 0.0
    } else {
        r
    }
}

/// 詰めた問題の行の誤差の表 ([`crate::presolve::rowerr::renumbered`])
type RowErrTab = Option<crate::fixhash::HashMap<u64, f64>>;

/// 固定された列を落とした問題・戻し方・行の誤差の表。固定された列がない・全部固定・矛盾がある (今の道に判定させる) なら `None`
pub(crate) fn build(p: &MipProblem) -> Option<(MipProblem, Expand, RowErrTab)> {
    if (0..p.n).all(|j| p.col_lo[j] < p.col_up[j]) {
        return None;
    }
    let (mut lo, mut up) = (p.col_lo.clone(), p.col_up.clone());
    if (0..p.n).any(|j| lo[j] > up[j] || (lo[j] == up[j] && (!lo[j].is_finite() || (p.is_int[j] && (lo[j] - lo[j].round()).abs() > super::problem::INT_ROUND_TOL)))) {
        return None;
    }
    apply_implications(p, &mut lo, &mut up, true)?;
    let mut map = vec![u32::MAX; p.n];
    let mut keep = Vec::new();
    let mut base = vec![0.0; p.n];
    let mut offset = p.offset;
    for j in 0..p.n {
        if lo[j] < up[j] {
            map[j] = keep.len() as u32;
            keep.push(j);
        } else {
            base[j] = if p.is_int[j] { lo[j].round() } else { lo[j] };
            offset += p.cost[j] * base[j];
        }
    }
    if keep.is_empty() {
        return None;
    }
    let (mut rows, mut row_lo, mut row_up) = (Vec::with_capacity(p.m), Vec::with_capacity(p.m), Vec::with_capacity(p.m));
    let mut errs = Vec::with_capacity(p.m);
    for (i, r) in p.rows.iter().enumerate() {
        let (mut c, mut mag) = (0.0, 0.0);
        // 移した量と両辺が全部整数なら、引き算に丸めは入らない (大きさが 2^53 を越えなければ)
        let whole = |v: f64| !v.is_finite() || v.fract() == 0.0;
        let mut exact = whole(p.row_lo[i]) && whole(p.row_up[i]);
        let mut q: Vec<(usize, f64)> = Vec::new();
        for &(j, a) in r {
            if map[j] == u32::MAX {
                c += a * base[j];
                mag += (a * base[j]).abs();
                exact &= whole(a) && whole(base[j]);
            } else {
                q.push((map[j] as usize, a));
            }
        }
        if q.is_empty() {
            let tol = |b: f64| 1e-6 * b.abs().max(1.0);
            if c < p.row_lo[i] - tol(p.row_lo[i]) || c > p.row_up[i] + tol(p.row_up[i]) {
                return None;
            }
            continue;
        }
        let side = |b: f64| if b.is_finite() { b.abs() } else { 0.0 };
        let s = mag + side(p.row_lo[i]).max(side(p.row_up[i]));
        let moved = if mag == 0.0 || exact && s < 9e15 { 0.0 } else { f64::EPSILON * s };
        errs.push(crate::presolve::rowerr::get(r.iter().copied()) + moved);
        rows.push(q);
        row_lo.push(shift(p.row_lo[i], c, mag));
        row_up.push(shift(p.row_up[i], c, mag));
    }
    let e = Expand { base: Arc::new(base), keep: Arc::new(keep) };
    let (lo, up) = (e.sel(&lo), e.sel(&up));
    let tab = crate::presolve::rowerr::renumbered(&rows, &errs, &mut row_lo, &mut row_up, &lo, &up);
    let mut q = MipProblem::from_rows(lo, up, e.sel(&p.cost), offset, p.sense_sign, e.sel(&p.is_int), rows, row_lo, row_up);
    map_implications(p, &mut q, |j| Some(map[j]).filter(|&k| k != u32::MAX));
    Some((q, e, tab))
}

/// 詰めた求解の間だけ替えたスレッドごとの記憶を、戻る (パニックを含む) ときに元の値へ戻す
struct Restore {
    key: Option<(usize, Arc<Vec<usize>>)>,
    dom: Option<super::PremargDom>,
}

impl Drop for Restore {
    fn drop(&mut self) {
        KEY_MAP.with(|k| *k.borrow_mut() = self.key.take());
        super::PREMARG_DOM.with(|c| *c.borrow_mut() = self.dom.take());
    }
}

/// サブ MIP `p` を、固定された列を落として解く (落とせなければ `None` で、呼び出し側が今の道で解く)
pub(crate) fn solve(p: &MipProblem, params: &MipParams, use_presolve: bool) -> Option<MipResult> {
    let t0 = std::time::Instant::now();
    let (q, e, tab) = build(p)?;
    let n = p.n;
    solver::SUBMIP_BASIS.with(|s| {
        if let Some(b) = s.borrow_mut().as_mut().filter(|b| b.len() == n) {
            *b = e.sel(b);
        }
    });
    solver::SUBMIP_PC.with(|s| {
        if let Some(pc) = s.borrow_mut().as_mut().filter(|pc| pc.len() == n) {
            pc.select(&e.keep);
        }
    });
    for s in [&super::SUBMIP_HINT, &super::RESTART_SOL] {
        s.with(|s| {
            if let Some(x) = s.borrow_mut().as_mut().filter(|x| x.len() == n) {
                *x = e.sel(x);
            }
        });
    }
    solver::RESUME_LINK.with(|s| {
        if let Some(l) = s.borrow_mut().as_mut() {
            l.expand.push(e.clone());
        }
    });
    let key = match key_map(n) {
        Some((n0, m)) => (n0, Arc::new(e.sel(&m))),
        None => (n, e.keep.clone()),
    };
    let dom = super::PREMARG_DOM.with(|c| c.borrow_mut().take());
    let dom_q = dom.as_ref().filter(|d| d.0 == n).map(|(_, c, i, l, u)| (q.n, e.sel(c), e.sel(i), e.sel(l), e.sel(u)));
    super::PREMARG_DOM.with(|c| *c.borrow_mut() = dom_q);
    let _restore = Restore { key: KEY_MAP.with(|k| k.replace(Some(key))), dom };
    let tagged = tab.as_ref().map_or(0, |t| t.len());
    let _rowerr = crate::presolve::rowerr::Carried::enter(tab);
    let secs = t0.elapsed().as_secs_f64();
    if env_str!("ENOMOTO_MIP_SUBCOMPACT_LOG").is_some() {
        eprintln!("SUBCOMPACT: columns {} -> {}, rows {} -> {}, nonzeros {} -> {}, {:.3} ms, {tagged} rows with rounding error", p.n, q.n, p.m, q.m, p.nnz, q.nnz, secs * 1e3);
    }
    let mut r = super::solve_problem(&q, MipParams { time_limit: (params.time_limit - secs).max(0.0), ..params.clone() }, use_presolve);
    if let Some(y) = r.x.take() {
        let x = e.point(&y);
        r.objective = Some(p.objective(&x));
        // 診断 `ENOMOTO_MIP_SUBCOMPACT_LOG`: 戻した解が元のサブ MIP で実行可能かの照合 (違反は `BAD`)
        if env_str!("ENOMOTO_MIP_SUBCOMPACT_LOG").is_some() {
            eprintln!("SUBCOMPACT_CHECK: {} objective {:?}", if p.is_feasible(&x, 1.0001e-6) { "ok" } else { "BAD" }, r.objective);
        }
        r.x = Some(x);
    }
    Some(r)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn drops_fixed_columns_and_maps_back() {
        let inf = f64::INFINITY;
        // x0 = 1 (固定)、x3 = 2 (固定)。行 2 は固定した列だけ
        let mut p = MipProblem::from_rows(
            vec![1.0, 0.0, 0.0, 2.0, 0.0],
            vec![1.0, 1.0, 1.0, 2.0, 10.0],
            vec![5.0, -1.0, -2.0, 0.5, 1.0],
            7.0,
            1.0,
            vec![true, true, true, true, false],
            vec![vec![(0, 1.0), (1, 1.0), (2, 1.0)], vec![(2, 3.0), (3, 0.1), (4, -1.0)], vec![(0, 1.0), (3, 1.0)]],
            vec![-inf, -inf, 3.0],
            vec![2.0, 0.2, 3.0],
        );
        p.conflict_edges = vec![(2, 4)];
        p.implied_bounds = vec![(0, true, 4, true, 6.0), (1, true, 4, false, 1.0)];
        let (q, e, tab) = build(&p).unwrap();
        assert!(tab.is_none());
        assert_eq!((q.n, q.m, q.offset), (3, 2, 13.0));
        assert_eq!(*e.keep, vec![1, 2, 4]);
        assert_eq!(q.row_up, vec![1.0, 0.0]);
        assert_eq!(q.col_up[2], 6.0); // x0 = 1 から
        assert_eq!(q.conflict_edges, vec![(0, 2)]);
        assert_eq!(q.implied_bounds, vec![(0, true, 2, false, 1.0)]);
        let y = [0.0, 1.0, 3.0];
        let x = e.point(&y);
        assert_eq!(x, vec![1.0, 0.0, 1.0, 2.0, 3.0]);
        assert!(q.is_feasible(&y, 1e-9) && p.is_feasible(&x, 1e-9));
        assert!((p.objective(&x) - q.objective(&y)).abs() < 1e-12);
    }

    /// 桁落ちした行の誤差は、詰めた後の列の番号でも引ける。右辺へ移した大きい量の丸めも表に入り、整数だけの行は入らない
    #[test]
    fn carries_row_errors_to_new_numbers() {
        use crate::presolve::rowerr;
        let inf = f64::INFINITY;
        let p = MipProblem::from_rows(
            vec![3.0, 0.0, 0.0, 0.0],
            vec![3.0, 1.0, 1.0, 1.0],
            vec![0.0; 4],
            0.0,
            1.0,
            vec![true; 4],
            vec![vec![(0, 0.5), (1, 1.0), (2, 1.0)], vec![(0, 1e7 + 0.1), (2, 1.0), (3, 1.0)], vec![(0, 1e7), (1, 1.0), (3, 1.0)], vec![(0, 1e7 + 0.1), (3, 1.0)]],
            vec![-inf; 4],
            vec![2.5, 3e7 + 1.3, 3e7 + 1.0, 3e7 + 1.3],
        );
        // 行 0 は前処理で桁落ちした行 (誤差 1e-7 ほど)
        let _none = rowerr::Carried::enter(None);
        let mut r = vec![vec![(0, 0.5), (1, 1.0), (2, 1.0)]];
        let t = rowerr::renumbered(&r, &[1e-7], &mut [-inf], &mut [2.5], &p.col_lo, &p.col_up);
        let _outer = rowerr::Carried::enter(t);
        assert_eq!(rowerr::get(r[0].iter().copied()), 1e-7);
        let (q, _, tab) = build(&p).unwrap();
        r = q.rows.to_vec();
        let _inner = rowerr::Carried::enter(tab);
        assert!((rowerr::get(r[0].iter().copied()) - 1e-7).abs() < 1e-12);
        let e = rowerr::get(r[1].iter().copied());
        assert!(e > 1e-9 && e < 1e-7, "{e}");
        assert_eq!(rowerr::get(r[2].iter().copied()), 0.0);
        // 1 列だけの行は表に入れず、辺を緩める
        assert_eq!(rowerr::get(r[3].iter().copied()), 0.0);
        assert!(q.row_up[3] > 1.0 + 1e-9 && q.row_up[3] < 1.0 + 1e-7);
    }

    #[test]
    fn leaves_contradictions_to_the_solver() {
        let mut p = MipProblem::from_rows(vec![1.0, 1.0, 0.0], vec![1.0, 1.0, 1.0], vec![0.0; 3], 0.0, 1.0, vec![true; 3], vec![vec![(0, 1.0), (1, 1.0)]], vec![0.0], vec![1.0]);
        assert!(build(&p).is_none()); // 空の行が破れる
        p.row_up[0] = 2.0;
        assert!(build(&p).is_some());
        p.conflict_edges = vec![(0, 2)];
        assert!(build(&p).is_none()); // 固定どうしの衝突
    }
}
