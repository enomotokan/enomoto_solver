//! `ENOMOTO_MIP_FACLNS` (試作、既定では使わない。`1` で入る。analysis/structheur_20261218 の優先順 4、記録は analysis/structheur_20261218/faclns/):
//! 施設配置の開閉の手 (add / drop / swap) を、ALNS-CP の近傍 11 番 `facility` として足す。
//!
//! - 入るか: 型の判定の部品 [`super::structype`] の施設配置の割合 (`shares.facility`) が 0 なら回さない。
//! - 施設と縛る列の組 (閾値なし、行の形だけで決める):
//!   - classify.py と同じ変数上限の行: 列が 2 本の不等式の行で、片方が 0-1 列 (y)、もう片方が 0-1 でない列 (x)。
//!   - IBAGG の型の行 ([`super::ibagg`]): 0-1 列がちょうど 1 本 (y)、一般整数なし、残りが同じ向きの連続列の行で、y が逆向き。
//!   - どちらかで 2 本以上の x を縛る y を施設とする。割合 = 縛られる x の数 ÷ 動ける列の数。割合 0 (施設なし) なら近傍を作らない。
//! - 1 回の近傍: 暫定解の施設の開閉に 1 手を加える。
//!   - add (閉じた施設を 1 つ開く)、drop (開いた施設を 1 つ閉じる)、swap (1 つ閉じて 1 つ開く) から、できる手を乱数で選ぶ。
//!   - どの施設を選ぶか: LP 解の値が暫定解と食い違う施設 (drop なら LP で開ききらない、add なら LP で少しでも開く) を先にし、その中は乱数。
//!     食い違う施設がなければ全体から乱数。
//!   - 手を加えた施設は新しい値に固定する。
//!   - ほかの動ける整数列 (ほかの施設も含む) は、手を加えた施設が縛る列から行をたどって幅優先で外す。外す数は ⌈d × ほかの動ける整数列の数⌉ で、
//!     縛る整数列の数より少なくはしない。残りは暫定解の値に固定する。連続列は元の境界のまま (y を決めた後の x は LP で直る)。
//!     (初めの形は、ほかの施設を全部固定していた。momentum1 は施設が 972 本で施設でない整数列が 237 本しかなく、近傍が小さすぎてサブ MIP が
//!     すぐに解き終わり、d が上がっても広がらなかった)
//!   - 難しさ d・UCB・手間の勘定は ALNS-CP のほかの近傍と同じ ([`super::alns_cp`])。

use super::problem::MipProblem;

/// 使うか (`1` などで入る。印なし・`0`・`off` は切)
pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_FACLNS").is_some_and(|v| v != "0" && v != "off")
}

/// 施設の組
pub(crate) struct Fac {
    /// 施設の列 (0-1)
    pub ys: Vec<usize>,
    /// 施設ごとに縛る列 (ys と同じ並び)
    pub xs: Vec<Vec<usize>>,
    /// 縛られる列の数 ÷ 動ける列の数
    pub share: f64,
    /// 施設の列だけの行 (施設の数の上限・下限・等式。p-median の Σ y = p など)
    pub card: Vec<usize>,
}

/// 施設を見つける (前処理の後の問題から 1 度だけ)
pub(crate) fn detect(p: &MipProblem) -> Fac {
    let n = p.n;
    let movable = |j: usize| p.col_lo[j] < p.col_up[j];
    let is_bin = |j: usize| p.is_int[j] && p.col_lo[j] >= 0.0 && p.col_up[j] <= 1.0 && movable(j);
    let mut part: Vec<Vec<usize>> = vec![Vec::new(); n];
    for i in 0..p.m {
        let row: Vec<(usize, f64)> = p.rows[i].iter().copied().filter(|&(j, a)| a != 0.0 && movable(j)).collect();
        let eq = p.row_lo[i] == p.row_up[i];
        if row.len() == 2 && !eq {
            // 変数上限の行 (classify.py の "variable bound")
            let ((j1, _), (j2, _)) = (row[0], row[1]);
            if is_bin(j1) != is_bin(j2) {
                let (y, x) = if is_bin(j1) { (j1, j2) } else { (j2, j1) };
                part[y].push(x);
            }
            continue;
        }
        if row.len() < 3 {
            continue;
        }
        // IBAGG の型: 0-1 がちょうど 1 本、一般整数なし、残りの連続列が同じ向きで y が逆向き (行のどちらかの向きで)
        let bins: Vec<(usize, f64)> = row.iter().copied().filter(|&(j, _)| is_bin(j)).collect();
        if bins.len() != 1 || row.iter().any(|&(j, _)| p.is_int[j] && !is_bin(j)) {
            continue;
        }
        let (y, cy) = bins[0];
        let rest: Vec<(usize, f64)> = row.iter().copied().filter(|&(j, _)| j != y).collect();
        let pos = rest.iter().all(|&(_, a)| a > 0.0);
        let neg = rest.iter().all(|&(_, a)| a < 0.0);
        // 上限の向き Σ a x + c y ≤ r で a > 0、c < 0。下限の向きは符号を反転して同じ
        let ok = (p.row_up[i].is_finite() && ((pos && cy < 0.0) || (neg && cy > 0.0)))
            || (p.row_lo[i].is_finite() && ((neg && cy < 0.0) || (pos && cy > 0.0)));
        if ok {
            part[y].extend(rest.iter().map(|&(j, _)| j));
        }
    }
    let mut ys = Vec::new();
    let mut xs = Vec::new();
    let mut bound = vec![false; n];
    for (y, mut v) in part.into_iter().enumerate() {
        v.sort_unstable();
        v.dedup();
        if v.len() >= 2 {
            for &x in &v {
                bound[x] = true;
            }
            ys.push(y);
            xs.push(v);
        }
    }
    let nmov = (0..n).filter(|&j| movable(j)).count().max(1);
    let share = bound.iter().filter(|&&b| b).count() as f64 / nmov as f64;
    let mut is_fac = vec![false; n];
    for &y in &ys {
        is_fac[y] = true;
    }
    let card: Vec<usize> = (0..p.m)
        .filter(|&i| {
            let mut it = p.rows[i].iter().filter(|&&(j, a)| a != 0.0 && movable(j)).peekable();
            it.peek().is_some() && it.all(|&(j, _)| is_fac[j])
        })
        .collect();
    Fac { ys, xs, share, card }
}

/// 手の数え (add, drop, swap) と、作れなかった回 (施設なし)。`ENOMOTO_MIP_LOG` の終わりに出す
pub(crate) static MOVES: [std::sync::atomic::AtomicU64; 3] =
    [std::sync::atomic::AtomicU64::new(0), std::sync::atomic::AtomicU64::new(0), std::sync::atomic::AtomicU64::new(0)];

impl<'a, L: super::lp_api::MipLp> super::solver::Solver<'a, L> {
    /// 施設の組 (最初に呼んだときに作って控える)
    fn faclns_get(&mut self) -> std::rc::Rc<Fac> {
        if let Some(f) = &self.faclns {
            return f.clone();
        }
        let f = std::rc::Rc::new(detect(self.p));
        if self.params.verbose {
            eprintln!("MIP: FACLNS: {} facilities, bound share {:.4}", f.ys.len(), f.share);
        }
        self.faclns = Some(f.clone());
        f
    }

    /// 近傍 11 番 `facility` を難しさ `d` で作る。施設がない・動ける施設がないなら None (この求解では選ばない)
    pub(super) fn faclns_build(&mut self, d: f64, free: &[usize], x: &[f64], inc: &[f64]) -> Option<super::alns_cp::Nbhd> {
        // 型の割合 (GZRx の部品 [`super::structype`]、変数上限の行だけで数える) が 0 なら回さない。施設と縛る列の組は [`detect`] で作る
        // (IBAGG の型の行も施設に数えるが、入るかどうかは型の部品の割合で決める)
        if self.faclns.is_none() && super::structype::analyze(self.p).shares.facility <= 0.0 {
            self.faclns = Some(std::rc::Rc::new(Fac { ys: Vec::new(), xs: Vec::new(), share: 0.0, card: Vec::new() }));
        }
        let fac = self.faclns_get();
        if fac.share <= 0.0 || fac.ys.is_empty() {
            return None;
        }
        let p = self.p;
        let (glo, gup) = (&self.dom.global_lo, &self.dom.global_up);
        let idx: Vec<usize> = (0..fac.ys.len()).filter(|&t| glo[fac.ys[t]] < gup[fac.ys[t]]).collect();
        if idx.is_empty() {
            return None;
        }
        let has_x = x.len() == p.n;
        let (open, closed): (Vec<usize>, Vec<usize>) = idx.iter().partition(|&&t| inc[fac.ys[t]] > 0.5);
        // 施設の列だけの行 (施設の数の行) を、1 本だけ開く・閉じる手が破らないか。map10・momentum1・neos-848589 は
        // どれも施設の数の行があり (全部を開くと実行不能、openall.py)、破る add・drop はサブ MIP がすぐ実行不能で終わるだけになる
        let fpos: std::collections::HashMap<usize, usize> = fac.ys.iter().enumerate().map(|(t, &y)| (y, t)).collect();
        let mut delta_ok = vec![[true; 2]; fac.ys.len()];
        for &i in &fac.card {
            let act: f64 = p.rows[i].iter().map(|&(j, a)| a * inc[j]).sum();
            let tol = 1e-6 * (1.0 + act.abs());
            for &(j, a) in &p.rows[i] {
                if let Some(&t) = fpos.get(&j) {
                    // 開く (+a) と閉じる (−a)
                    for (s, sg) in [(0usize, 1.0f64), (1, -1.0)] {
                        let v = act + sg * a;
                        if v > p.row_up[i] + tol || v < p.row_lo[i] - tol {
                            delta_ok[t][s] = false;
                        }
                    }
                }
            }
        }
        let closed_ok: Vec<usize> = closed.iter().copied().filter(|&t| delta_ok[t][0]).collect();
        let open_ok: Vec<usize> = open.iter().copied().filter(|&t| delta_ok[t][1]).collect();
        // できる手: 0 add (施設の数の行を破らずに開けるものがある)、1 drop (同じく閉じられるもの)、2 swap (開いたのと閉じたのが両方ある)
        let mut ops = Vec::new();
        if !closed_ok.is_empty() {
            ops.push(0);
        }
        if !open_ok.is_empty() {
            ops.push(1);
        }
        if !open.is_empty() && !closed.is_empty() {
            ops.push(2);
        }
        // どれもできない (開いたのだけ・閉じたのだけで、施設の数の行が 1 本の手を許さない) ときは、破る手をそのまま試す
        // (サブ MIP が実行不能で終わり、d が上がって外す列が増える)
        if ops.is_empty() {
            ops.push(if open.is_empty() { 0 } else { 1 });
        }
        let op = ops[((self.rand() * ops.len() as f64) as usize).min(ops.len() - 1)];
        // 施設を 1 つ選ぶ: LP 解が暫定解と食い違うもの (開いた施設なら LP で 1 未満、閉じた施設なら LP で 0 より上) を先に、その中は乱数
        let choose = |s: &mut Self, set: &[usize]| -> usize {
            let dis: Vec<usize> = if has_x {
                set.iter().copied().filter(|&t| (x[fac.ys[t]] - inc[fac.ys[t]]).abs() > 1e-6).collect()
            } else {
                Vec::new()
            };
            let pool = if dis.is_empty() { set } else { &dis[..] };
            pool[((s.rand() * pool.len() as f64) as usize).min(pool.len() - 1)]
        };
        let mut flips: Vec<usize> = Vec::new();
        if op != 1 {
            flips.push(choose(self, if op == 0 && !closed_ok.is_empty() { &closed_ok } else { &closed }));
        }
        if op != 0 {
            flips.push(choose(self, if op == 1 && !open_ok.is_empty() { &open_ok } else { &open }));
        }
        MOVES[op].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
        // 手を加えた施設のほかの動ける整数列 (ほかの施設も含む) を、手を加えた施設が縛る列から行をたどって幅優先で外す
        let mut is_y = vec![false; p.n];
        for &t in &flips {
            is_y[fac.ys[t]] = true;
        }
        let mut is_free = vec![false; p.n];
        for &j in free {
            is_free[j] = true;
        }
        let nonfac = free.iter().filter(|&&j| !is_y[j]).count();
        let mut seen_c = vec![false; p.n];
        let mut seen_r = vec![false; p.m];
        let mut level: Vec<usize> = Vec::new();
        for &t in &flips {
            for &j in &fac.xs[t] {
                if !seen_c[j] {
                    seen_c[j] = true;
                    level.push(j);
                }
            }
        }
        let bound_ints = level.iter().filter(|&&j| is_free[j] && !is_y[j]).count();
        let target = ((d * nonfac as f64).ceil() as usize).max(bound_ints).min(nonfac);
        let mut relax: Vec<usize> = Vec::new();
        self.alns_cp_shuffle(&mut level);
        while !level.is_empty() && relax.len() < target {
            let mut next: Vec<usize> = Vec::new();
            for &j in &level {
                if is_free[j] && !is_y[j] && relax.len() < target {
                    relax.push(j);
                }
                for &(r, _) in &p.cols[j] {
                    if seen_r[r] {
                        continue;
                    }
                    seen_r[r] = true;
                    for &(c, _) in &p.rows[r] {
                        if !seen_c[c] {
                            seen_c[c] = true;
                            next.push(c);
                        }
                    }
                }
            }
            self.alns_cp_shuffle(&mut next);
            level = next;
        }
        // 行でつながらない分は乱数で足す
        if relax.len() < target {
            let mut rest: Vec<usize> = free.iter().copied().filter(|&j| !is_y[j] && !seen_c[j]).collect();
            self.alns_cp_shuffle(&mut rest);
            rest.truncate(target - relax.len());
            relax.extend(rest);
        }
        let (mut lo, mut up) = self.alns_cp_fix_rest(free, &relax, inc);
        for &t in &flips {
            let y = fac.ys[t];
            let v = if inc[y] > 0.5 { 0.0 } else { 1.0 };
            lo[y] = v;
            up[y] = v;
        }
        if self.params.verbose {
            eprintln!(
                "MIP:   FACLNS {} {:?} relax {}/{} (bound ints {bound_ints}, facilities {})",
                ["add", "drop", "swap"][op],
                flips.iter().map(|&t| fac.ys[t]).collect::<Vec<_>>(),
                relax.len(),
                nonfac,
                fac.ys.len()
            );
        }
        let mut sub = p.clone();
        sub.col_lo = lo;
        sub.col_up = up;
        Some(super::alns_cp::Nbhd::Problem { sub, size: relax.len() + flips.len() })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 施設 2 つ (y2, y3)、客の量 x0, x1 (連続)。x0 ≤ 5 y2、x1 ≤ 5 y2 (変数上限の行) と x0 + x1 ≤ 10 y3 (集約した行)。
    #[test]
    fn finds_both_kinds() {
        let inf = f64::INFINITY;
        let p = MipProblem::from_rows(vec![0.0; 4], vec![inf, inf, 1.0, 1.0], vec![1.0, 1.0, 3.0, 4.0], 0.0, 1.0, vec![false, false, true, true],
            vec![vec![(0, 1.0), (2, -5.0)], vec![(1, 1.0), (2, -5.0)], vec![(0, 1.0), (1, 1.0), (3, -10.0)]], vec![-inf; 3], vec![0.0; 3]);
        let f = detect(&p);
        assert_eq!(f.ys, vec![2, 3]);
        assert_eq!(f.xs, vec![vec![0, 1], vec![0, 1]]);
        assert!((f.share - 0.5).abs() < 1e-12);
        assert!(f.card.is_empty());
    }

    /// 0-1 列だけの行 (詰め) は施設にしない
    #[test]
    fn not_packing() {
        let p = MipProblem::from_rows(vec![0.0; 3], vec![1.0; 3], vec![0.0; 3], 0.0, 1.0, vec![true; 3],
            vec![vec![(0, 1.0), (1, 1.0), (2, 1.0)]], vec![f64::NEG_INFINITY], vec![1.0]);
        assert!(detect(&p).ys.is_empty());
    }
}
