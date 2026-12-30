//! `ENOMOTO_MIP_FINALDROP` (既定で入、`0` で切。analysis/finaldrop_20261226): 前処理の終わりに、固定された列 (下限 = 上限) を
//! 取り除いて列の番号を詰めた問題を解き、解を元の番号へ戻す。
//!
//! 前処理は列の番号を保つので、固定・代入で消えた列が LP・列の表・定義域に残ったまま木へ入る (250 問中 45 問で 5 割以上、memtree 5.23 節)。
//! サブ MIP ([`super::subcompact`]) と再スタート ([`super::restart_drop_fixed`]) は同じことをもうしている。残っていたのは最初の求解と、
//! 再スタートの後の前処理で新しく固定された分。
//!
//! - 場所は [`super::solve_problem`] の [`super::solver::solve`] の直前 1 か所。前処理・対称性・含意・クリークの表が全部できた後で、
//!   詰める本体は再スタートの [`super::drop_fixed`] (対称性の表・含意・擬似費用・再スタートの持ち越しの写しを含む) を使う。
//! - ここで足すのは、最初の求解だけが前処理から受け取るもの: 前処理の LP の基底、開始解、前処理の最後の構造 ([`super::problem::PreStruct`])、
//!   前処理の LCG の探索役と節、前処理の間から走る FJ のスレッド、行の対称性の表、合同式の表。
//! - 何割以上なら詰めるという線は置かない。固定された列が 1 本でもあれば詰める。
//! - 目的の定数へ移した分の丸めは、誤差のない変換で量って ([`offset_err`])、下界は下へ・打ち切り値は上へその分だけずらす。
//! - 木は詰めた番号の空間で完結する。解・途中の区切りの結果・暫定解の元の問題での確かめは [`super::DropFixed`] の写しで元の番号へ戻してから、
//!   今までの後処理へ渡す。
use super::problem::MipProblem;
use super::solver::{self, MipParams, MipResult};
use super::*;
use std::sync::Arc;

pub(crate) fn on() -> bool {
    !env_str!("ENOMOTO_MIP_FINALDROP").is_some_and(|v| v == "0" || v == "off")
}

/// 詰めた列の対応 (`keep`: 新しい列 -> 元の列、`map`: 元の列 -> 新しい列か `usize::MAX`、`base`: 落とした列の値)
pub(crate) struct Cols<'a> {
    pub keep: &'a [usize],
    pub map: &'a [usize],
    pub base: &'a [f64],
}

impl Cols<'_> {
    pub(crate) fn sel<T: Clone>(&self, v: &[T]) -> Vec<T> {
        self.keep.iter().map(|&j| v[j].clone()).collect()
    }

    /// 行の項を詰めた番号へ写す。返す 2 つ目は落とした列の寄与 (右辺から引く量)
    pub(crate) fn row(&self, r: &[(usize, f64)]) -> (Vec<(usize, f64)>, f64) {
        let mut c = 0.0;
        let q = r
            .iter()
            .filter_map(|&(j, a)| {
                if self.map[j] == usize::MAX {
                    c += a * self.base[j];
                    None
                } else {
                    Some((self.map[j], a))
                }
            })
            .collect();
        (q, c)
    }

    /// 列の置換を残す列に制限する。残す列と落とす列を入れ替えるもの・落とす列を値の違う列に写すもの (詰めた問題の行とカットは落とした値を
    /// 前提にするので、像が正しいとは言えない)・何も動かさなくなるものは `None`
    pub(crate) fn perm(&self, g: &[usize]) -> Option<Vec<usize>> {
        let dropped = |j: usize| self.map[j] == usize::MAX;
        if g.len() != self.map.len() || g.iter().enumerate().any(|(j, &k)| dropped(j) != dropped(k) || (dropped(j) && self.base[j] != self.base[k])) {
            return None;
        }
        let v: Vec<usize> = self.keep.iter().map(|&j| self.map[g[j]]).collect();
        v.iter().enumerate().any(|(j, &k)| j != k).then_some(v)
    }
}

/// [`super::drop_fixed`] が目的の定数へ足した和の丸めの上界 (誤差のない積・和の変換で、1 回ごとの丸めの大きさを足したもの)
fn offset_err(p: &MipProblem, c: &Cols) -> f64 {
    let (mut s, mut e) = (p.offset, 0.0f64);
    let mut add = |v: f64| {
        if v != 0.0 {
            e = (e + v.abs()).next_up();
        }
    };
    for j in (0..p.n).filter(|&j| c.map[j] == usize::MAX) {
        let v = p.cost[j] * c.base[j];
        add(p.cost[j].mul_add(c.base[j], -v));
        let t = s + v;
        let b = t - s;
        add((s - (t - b)) + (v - b));
        s = t;
    }
    e
}

/// 前処理の最後の構造を詰めた番号へ写す
fn map_pre(p: &MipProblem, c: &Cols) -> Option<Arc<problem::PreStruct>> {
    let s = p.pre.as_ref()?;
    let side = |v: &[(Vec<(usize, f64)>, f64)]| -> Vec<(Vec<(usize, f64)>, f64)> {
        v.iter()
            .map(|(r, b)| {
                let (q, k) = c.row(r);
                (q, b - k)
            })
            .collect()
    };
    let vb = s.vb.as_ref().map(|v| Arc::new(v.renumber(c)));
    // 補った節点の行は両辺の値を自分で持つので、右辺へ移した量があれば使えない (網はその場で探す形に戻る)
    let moved = || p.rows.iter().any(|r| r.iter().any(|&(j, _)| c.map[j] == usize::MAX && c.base[j] != 0.0));
    let mcf = s.mcf.as_ref().filter(|m| m.nets.iter().all(|g| g.nvirt() == 0) || !moved()).map(|m| {
        // 消した等式は番号で引くので、文字がなくなっても抜かない
        Arc::new(mcf::McfPre { nets: m.nets.iter().map(|g| g.select_cols(c.keep)).collect(), aux: Arc::new(side(&m.aux)), base_m: m.base_m })
    });
    let clique = s.clique.as_ref().map(|g| Arc::new(g.renumber(c)));
    let dep_rows = s.dep_rows.as_ref().map(|d| Arc::new(side(d)));
    Some(Arc::new(problem::PreStruct { vb, mcf, clique, dep_rows, vbx: Default::default() }))
}

/// 前処理の LP の基底など、根の LP へ渡すものを写す。行の状態は、今まで使えた (行の指紋が合う) ときだけ、詰めた行の指紋に替えて使えるようにする
fn map_root_basis(p: &MipProblem, q: &MipProblem, c: &Cols) {
    let n = p.n;
    let rows_x = |v: &mut (Vec<(Vec<(usize, f64)>, lp::VarStatus)>, Vec<f64>)| {
        if v.1.len() != n {
            return false;
        }
        for (r, _) in v.0.iter_mut() {
            *r = c.row(r).0;
        }
        v.1 = c.sel(&v.1);
        true
    };
    let k = solver::ROOT_BASIS.with(|s| {
        let mut s = s.borrow_mut();
        let ok = s.as_ref().is_none_or(|b| b.col.len() == n);
        if !ok {
            *s = None;
        }
        s.as_mut().map(|b| {
            b.col = c.sel(&b.col);
            b.row.len()
        })
    });
    solver::ROOT_BASIS_ROWS.with(|s| {
        let mut s = s.borrow_mut();
        if let (Some(f), Some(k)) = (*s, k) {
            *s = (k <= p.m && k <= q.m && rows_fingerprint(&p.rows[..k]) == f).then(|| rows_fingerprint(&q.rows[..k]));
        }
    });
    // 変数の番号は列 `j`、行 `i` の論理変数が `n + i`
    solver::ROOT_DSE.with(|s| {
        if let Some(w) = s.borrow_mut().as_mut() {
            w.retain_mut(|(v, _)| {
                let j = *v as usize;
                let k = if j >= n { Some(j - n + q.n) } else { Some(c.map[j]).filter(|&k| k != usize::MAX) };
                k.map(|k| *v = k as u32).is_some()
            });
        }
    });
    solver::ROOT_BASIS_SAVED.with(|s| {
        let mut s = s.borrow_mut();
        if !s.as_mut().is_none_or(rows_x) {
            *s = None;
        }
    });
    solver::PROBE_BASIS_INFO.with(|s| {
        let mut s = s.borrow_mut();
        let ok = s.as_mut().is_none_or(|i| {
            if i.basis.col.len() != n || !i.rows_x.as_mut().is_none_or(rows_x) {
                return false;
            }
            i.basis.col = c.sel(&i.basis.col);
            i.row_hashes = (0..p.m.min(q.m))
                .filter(|&r| i.row_hashes.contains(&solver::row_hash(&p.rows[r], p.row_lo[r], p.row_up[r])))
                .map(|r| solver::row_hash(&q.rows[r], q.row_lo[r], q.row_up[r]))
                .collect();
            true
        });
        if !ok {
            *s = None;
        }
    });
}

/// 詰めた問題と、求解の後に戻すもの
pub(crate) struct Final {
    df: DropFixed,
    /// 詰めた列の尺度
    d: Vec<f64>,
    /// 目的の定数の丸めの上界 ([`offset_err`])
    err: f64,
    debug_sol: Option<Vec<f64>>,
}

/// 前処理の後の問題 `p` (列の尺度 `d`) から固定された列を落とす。落とす列がない・落とせない (含意と矛盾する) なら `None` で、何も変えない
pub(crate) fn prepare(p: &MipProblem, params: &MipParams, d: &[f64]) -> Option<Final> {
    if !on() || params.submip || params.sub_outer || objub::keeps_columns() || (0..p.n).all(|j| p.col_lo[j] < p.col_up[j]) || (0..p.n).all(|j| p.col_lo[j] == p.col_up[j]) {
        return None;
    }
    // 固定が壊れている問題は、今の道に判定させる
    if (0..p.n).any(|j| p.col_lo[j] > p.col_up[j] || (p.col_lo[j] == p.col_up[j] && (!p.col_lo[j].is_finite() || (p.is_int[j] && p.col_lo[j].fract() != 0.0)))) {
        return None;
    }
    let t0 = std::time::Instant::now();
    let orig = SYM_ORIG.with(|t| t.borrow().clone());
    // 根のカットの像の生成元は、再スタートの写し ([`dropmap`]) では捨てる (最初の求解でしか使わない) ので、ここで写す
    let cut_gens = SYM_CUT_GENS.with(|t| t.borrow().clone());
    let mut df = drop_fixed(p, params.verbose, true)?;
    // 一番外の最初の求解の対称性の表と [`SYM_ORIG`] は、求解の後に読む所がなく、外の求解の終わりに消える。詰める前のものを求解の間
    // 抱えない (生成元 1 本が列の数の長さで、neos-827175 では 1 組 31 MB)。求解の後は空にする ([`Final::run`])
    let clear = super::outer_first(params);
    if clear {
        df.saved_orig = Some(None);
        df.saved_tables = Some(dropmap::Tables::none());
    }
    let keep = df.keep().to_vec();
    let mut map = vec![usize::MAX; p.n];
    keep.iter().enumerate().for_each(|(k, &j)| map[j] = k);
    let base = df.base.clone();
    let c = Cols { keep: &keep, map: &map, base: &base };
    if let Some(g) = cut_gens.filter(|g| g.iter().all(|g| g.len() == p.n)) {
        SYM_CUT_GENS.with(|t| *t.borrow_mut() = Some(std::rc::Rc::new(g.iter().filter_map(|g| c.perm(g)).collect())));
    }
    if let Some(o) = orig.as_ref().filter(|o| o.n == p.n) {
        SYM_ORIG.with(|t| {
            if let Some(a) = t.borrow_mut().as_mut() {
                subcompact::map_implications(o, Arc::make_mut(a), |j| Some(map[j]).filter(|&k| k != usize::MAX).map(|k| k as u32));
            }
        });
    }
    df.q.pre = map_pre(p, &c);
    // LP の費用の揺らしは落とす前の番号で引く (前にも落としていれば、いちばん初めの番号まで戻す)
    df.q.col_tags = Some(Arc::new(match p.col_tags.as_deref().filter(|t| t.0.len() == p.n) {
        Some((t, n0)) => (c.sel(t), *n0),
        None => (keep.iter().map(|&j| j as u32).collect(), p.n),
    }));
    df.q.lost_int = p.lost_int + p.nint.saturating_sub(df.q.nint);
    let q = &df.q;
    let debug_sol = solver::DEBUG_SOL.with(|s| s.borrow().clone());
    for s in [&solver::START_SOL, &solver::REF_SOL, &solver::DEBUG_SOL, &solver::FJ_HINT] {
        s.with(|s| {
            let mut s = s.borrow_mut();
            *s = s.take().filter(|x| x.len() == p.n).map(|x| c.sel(&x));
        });
    }
    if let Some(x) = solver::DEBUG_SOL.with(|s| s.borrow().clone()) {
        linlearn::set_check_sol(&x);
    }
    map_root_basis(p, q, &c);
    PREMARG_DOM.with(|s| {
        let mut s = s.borrow_mut();
        *s = s.take().filter(|d| d.0 == p.n).map(|(_, a, b, l, u)| (q.n, c.sel(&a), c.sel(&b), c.sel(&l), c.sel(&u)));
    });
    liftspp::POOL.with(|s| {
        if let Some(v) = s.borrow_mut().as_mut() {
            for (r, b) in v.iter_mut() {
                let (m, k) = c.row(r);
                *r = m;
                *b -= k;
            }
        }
    });
    if scceq::on() {
        scceq::map_cols(p.n, &keep);
    }
    // 試作 TPRE の受け取り口は元の番号の解を出すので閉じる
    tpre::clear_pending();
    let orig_q = SYM_ORIG.with(|t| t.borrow().clone());
    let mut done = vec![(p, q)];
    done.extend(orig.as_deref().zip(orig_q.as_deref()));
    rowsym::renumber(q, &c, &done);
    drop((orig, orig_q));
    prelcg::renumber(p, q, &c, params.verbose);
    prechain::set_columns(p.n, &keep);
    let err = offset_err(p, &c);
    let d = if d.len() == p.n { c.sel(d) } else { Vec::new() };
    if params.verbose || env_str!("ENOMOTO_MIP_FINALDROP_LOG").is_some() {
        eprintln!(
            "MIP: FINALDROP: restart {} columns {} -> {} ({} fixed columns kept), rows {}, nonzeros {} -> {}, objective constant error <= {err:e} ({:.4}s)",
            params.restarts,
            p.n,
            q.n,
            (0..q.n).filter(|&j| q.col_lo[j] == q.col_up[j]).count(),
            q.m,
            p.nnz,
            q.nnz,
            t0.elapsed().as_secs_f64()
        );
    }
    Some(Final { df, d, err, debug_sol })
}

impl Final {
    pub(crate) fn q(&self) -> &MipProblem {
        &self.df.q
    }

    pub(crate) fn d(&self) -> &[f64] {
        &self.d
    }

    /// 詰めた問題を解き、結果を `p` (詰める前の問題) の番号へ戻す
    pub(crate) fn run(mut self, p: &mut MipProblem, params: MipParams) -> MipResult {
        let err = self.err;
        // 途中の区切りで結果を渡す手続き ([`super::install_resume_hook`]、成分の求解) は元の番号の解を待つ
        solver::RESUME_HOOK.with(|s| {
            let mut s = s.borrow_mut();
            if let Some(mut h) = s.take() {
                let (keep, base) = (self.df.keep().to_vec(), self.df.base.clone());
                *s = Some(Box::new(move |mut r: MipResult| {
                    r.best_bound -= err;
                    r.x = r.x.take().filter(|y| y.len() == keep.len()).map(|y| {
                        let mut x = base.clone();
                        keep.iter().zip(&y).for_each(|(&j, &v)| x[j] = v);
                        x
                    });
                    h(r)
                }));
            }
        });
        // 詰める前の行・列・含意の表は、求解の後は診断しか読まない (目的値と境界は残す)
        if env_str!("ENOMOTO_MIP_FINALDROP_LOG").is_none() && env_str!("ENOMOTO_MIP_DEBUG_POSTSOLVE").is_none() {
            p.rows = Vec::new().into();
            p.cols = Vec::new().into();
            // 含意・衝突の辺・クリークなどの表も、詰めた問題が自分の写しを持つ (30n20b8 は含意が 57 万本)
            p.conflict_edges = Vec::new();
            p.implied_bounds = Vec::new();
            p.pre = None;
        }
        let mut r = {
            let _oc = origchk::push_expand(params.chain_id, &self.df.base, self.df.keep());
            let _rowerr = crate::presolve::rowerr::Carried::enter(self.df.rowerr.take());
            solver::solve(&self.df.q, MipParams { cutoff: params.cutoff + err, lost_cols: params.lost_cols + (p.n - self.df.q.n), lost_nnz: params.lost_nnz + p.nnz.saturating_sub(self.df.q.nnz), ..params })
        };
        r.best_bound -= err;
        let y = env_str!("ENOMOTO_MIP_FINALDROP_LOG").and_then(|_| r.x.clone());
        let r = self.df.expand(r);
        solver::DEBUG_SOL.with(|s| *s.borrow_mut() = self.debug_sol.take());
        // 診断 `ENOMOTO_MIP_FINALDROP_LOG`: 戻した解が詰める前の問題で実行可能で、目的値が合うかの照合 (違反は `BAD`)
        if env_str!("ENOMOTO_MIP_FINALDROP_LOG").is_some() {
            let ok = r.x.as_ref().is_none_or(|x| x.len() == p.n && p.is_feasible(x, 1.0001e-6) && r.objective.is_none_or(|z| (p.objective(x) - z).abs() <= 1e-6 * z.abs().max(1.0)));
            // 破れの大きさ (境界・整数・行の最大) を、詰めた問題の解と戻した解で並べる。詰めた問題の側も同じだけ破れていれば写しの誤りではない (`BADQ`)
            let z_ret = r.objective;
            let vio = |p: &MipProblem, x: &[f64]| {
                let b = |v: f64, l: f64, u: f64| (l - v).max(v - u).max(0.0);
                let c = (0..p.n).map(|j| b(x[j], p.col_lo[j], p.col_up[j]).max(if p.is_int[j] { (x[j] - x[j].round()).abs() } else { 0.0 })).fold(0.0, f64::max);
                let r = (0..p.m).map(|i| b(p.rows[i].iter().map(|&(j, a)| a * x[j]).sum(), p.row_lo[i], p.row_up[i])).fold(0.0, f64::max);
                // 目的値の差と、目的値の項の絶対値の和 (打ち消しが大きいと、差は丸めの幅まで開く)
                let (z, a) = (0..p.n).fold((p.offset, p.offset.abs()), |(z, a), j| (z + p.cost[j] * x[j], a + (p.cost[j] * x[j]).abs()));
                (c, r, z_ret.map_or(0.0, |v| v - z), a)
            };
            let (vp, vq) = (r.x.as_ref().map(|x| vio(p, x)), y.as_ref().map(|y| vio(&self.df.q, y)));
            let zq_bad = |y: &Vec<f64>| z_ret.is_some_and(|z| (self.df.q.objective(y) - z).abs() > 1e-6 * z.abs().max(1.0));
            let bad = if !ok && y.as_ref().is_some_and(|y| !self.df.q.is_feasible(y, 1.0001e-6) || zq_bad(y)) { "BADQ" } else { "BAD" };
            eprintln!("FINALDROP_CHECK: {} status {:?} objective {:?} bound {}, violation (columns, rows, objective difference, sum of absolute objective terms) {vp:?}, before the expansion {vq:?}", if ok { "ok" } else { bad }, r.status, r.objective, r.best_bound);
        }
        r
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rows_and_permutations_are_mapped() {
        // 列 0・3 を落とす (値 2・0)
        let (keep, map, base) = (vec![1, 2, 4], vec![usize::MAX, 0, 1, usize::MAX, 2], vec![2.0, 0.0, 0.0, 0.0, 0.0]);
        let c = Cols { keep: &keep, map: &map, base: &base };
        assert_eq!(c.row(&[(0, 3.0), (2, 1.0), (3, 5.0), (4, -1.0)]), (vec![(1, 1.0), (2, -1.0)], 6.0));
        assert_eq!(c.perm(&[0, 2, 1, 3, 4]), Some(vec![1, 0, 2]));
        assert_eq!(c.perm(&[3, 2, 1, 0, 4]), None); // 落とす列の値が違う
        assert_eq!(c.perm(&[1, 0, 2, 3, 4]), None); // 残す列と落とす列の入れ替え
        let c = Cols { keep: &keep, map: &map, base: &[0.0; 5] };
        assert_eq!(c.perm(&[3, 2, 1, 0, 4]), Some(vec![1, 0, 2]));
        assert_eq!(c.perm(&[3, 1, 2, 0, 4]), None); // 落とす列だけが動く
    }

    #[test]
    fn offset_error_covers_the_rounding() {
        let inf = f64::INFINITY;
        let mk = |cost: Vec<f64>, off: f64| MipProblem::from_rows(vec![3.0, 7.0, 0.0], vec![3.0, 7.0, 1.0], cost, off, 1.0, vec![false; 3], vec![vec![(2, 1.0)]], vec![-inf], vec![1.0]);
        let (keep, map, base) = (vec![2], vec![usize::MAX, usize::MAX, 0], vec![3.0, 7.0, 0.0]);
        let c = Cols { keep: &keep, map: &map, base: &base };
        assert_eq!(offset_err(&mk(vec![5.0, -2.0, 1.0], 11.0), &c), 0.0);
        let e = offset_err(&mk(vec![0.1, 1e10 + 0.3, 1.0], 0.7), &c);
        assert!(e > 0.0 && e < 1e-4, "{e}");
    }
}
