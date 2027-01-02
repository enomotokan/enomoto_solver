//! 前処理 (presolve) パイプライン。単体法 (`simplex.rs`) と内点法
//! (`interior_point.rs`) が共通の入口 [`run_extended`] から同じ処理を使う。
//!
//! 問題は `A x = b`, `G x <= h` の形で扱う (変数の有限な上下限は G の
//! 単一変数行として含める。[`build_a_g`] 参照)。処理の流れ:
//!
//!   1. [`scaling::compute`] + [`scaling::apply`]: 修正 Ruiz 均衡化 (元データで 1 回)。
//!   2. [`redundancy`]: 重複・一次従属な等式行、重複・支配される不等式行の削除。
//!      不等式側 ([`redundancy::reduce_inequalities`]) は安価なので各外側ラウンドの
//!      末尾でも再実行する (代入により新たな重複行が生じうるため)。
//!   3. 外側ラウンドループ (最大 `rounds` 回): [`propagate::propagate`] (活動度に基づく
//!      上下限の強化) → 等式行の伝播 → [`dualfix`] → [`dualpropagate`] →
//!      [`foldfixed`] → 内側ループ ([`rowsingleton`] ↔ [`colsingleton`]、最初の内側パス
//!      のみ [`doubleton`]) → [`aggregator`] → [`parallelcols`] → 不等式行の重複削除。
//!      行数・上下限が変化しなくなった (不動点) 時点で打ち切る。一部の高コストな手法
//!      (`doubleton`/`dualpropagate`/`parallelcols`) は空振りが続くとそのラウンド以降停止する。
//!   4. 最終の [`propagate::propagate`] と自由変数消去 ([`freevar`])。
//!
//! 消去した変数は [`ExtendedPresolveResult::postsolve_log`] に時系列で記録され、
//! 呼び出し側が逆順に適用して元の変数値を復元する。
//!
//! 結果は上下限を分離した形 (`lb`/`ub`/`real_rows`/`real_rhs`、単体法用) と、
//! 上下限を G に戻した形 ([`ExtendedPresolveResult::g_h`]、内点法用) の両方で取り出せる。

pub mod aggregator;
pub mod colsingleton;
pub mod doubleton;
pub mod dominatedcol;
pub mod dualfix;
pub mod dualfreeineq;
pub mod dualtightineq;
pub mod dualpropagate;
pub mod foldfixed;
pub mod forcingcol;
pub mod fmelim;
pub mod slackcol;
pub mod freevar;
pub mod ineqsingleton;
pub(crate) mod introw;
pub mod lazyg;
pub mod ordkey;
pub mod parallelcols;
pub mod parallelrows;
pub mod propagate;
pub mod redundancy;
pub mod rowdominance;
pub(crate) mod rowerr;
pub mod rowsingleton;
pub mod scaling;
pub mod smallcoeff;
pub mod sparsify;
pub mod stuffing;

use std::borrow::Cow;
use crate::sparse::{FaerCsr, CsrRowBuilder, csr_from_rows, csr_row_vec, csr_rows};
use crate::types::{ConstraintRow, RowSense, VariableData};
use scaling::Scaling;
use crate::params::presolve::{
    DOUBLETON_STRIKES, DUALPROPAGATE_STRIKES, EQPROP_FIXPOINT, OPPOSITE_PAIR_EQUALITY, PRESOLVE_FIXPOINT, PROPAGATION_FIXPOINT, PRESOLVE_WORK_BUDGET, EQPROP_SKIP_IDLE, FIXPOINT_RELTOL, INEQ_SINGLETON_LARGE, LARGE_PRESOLVE_MIN_ROWS, PARALLELCOLS_STRIKES, PRESOLVE_SPLIT_G, REDEQ_MODE,
    ROUND_STRUCT_STOP, ROUND_STRUCT_STOP_FIXPOINT,
};

/// 前処理の実行不能判定に使う許容誤差: `base * (1 + |scale|)` (相対形、既定) または `base` (従来の絶対形)。
///
/// `scale` は判定に関わる量の大きさ (固定値、行の活動度の項の絶対値の和、境界の絶対値など)。
/// 丸め誤差はその大きさに比例するため (`params::presolve::PRESOLVE_REL_TOL` 参照)。
/// `ENOMOTO_T_PRESOLVE_REL_TOL=0` で従来の絶対判定に戻る。`scale` が有限でなければ `base`。
#[inline]
/// 整数最適化の前処理で、整数列を示す印 (スレッドローカル)。設定中は、列を代入で消す縮約が整数列を
/// 消さず、境界の伝播で得た整数列の境界を丸める (計画書 §7)。
thread_local! {
    static INT_MASK: std::cell::RefCell<Option<std::rc::Rc<Vec<bool>>>> = const { std::cell::RefCell::new(None) };
}

/// 現在の整数列の印 (整数最適化の前処理中でなければ `None`)。
pub(crate) fn int_mask() -> Option<std::rc::Rc<Vec<bool>>> {
    INT_MASK.with(|m| m.borrow().clone())
}

/// 列 `j` が整数列か (整数最適化の前処理中でなければ常に偽)。ループ内では [`int_mask`] を先に取り出して使うこと。
pub(crate) fn is_int_col(j: usize) -> bool {
    INT_MASK.with(|m| m.borrow().as_ref().is_some_and(|v| v.get(j).copied().unwrap_or(false)))
}

/// 整数列の境界を丸める。矛盾 (下限 > 上限) が生じたら真。
fn round_int_bounds(lb: &mut [f64], ub: &mut [f64]) -> bool {
    let Some(mask) = int_mask() else { return false };
    let mut bad = false;
    for j in 0..lb.len().min(mask.len()) {
        if mask[j] {
            if lb[j].is_finite() {
                lb[j] = crate::mip::problem::int_lo(lb[j]);
            }
            if ub[j].is_finite() {
                ub[j] = crate::mip::problem::int_up(ub[j]);
            }
            if lb[j] > ub[j] {
                bad = true;
            }
        }
    }
    bad
}

thread_local! {
    /// 試作 `ENOMOTO_MIP_FMELIM` ([`fmelim`]) を回してよいか。外側の最初の解き (再スタート・部分問題・成分でない) の最初の前処理の
    /// 呼び出しの間だけ `true` (呼び出し側 `mip::solve_problem_inner` が立てて下ろす。analysis/fmelim_20261211 の 6 節)
    static FMELIM_ALLOWED: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// この解きの最初の前処理で [`fmelim`] が列を 1 本以上消したか ([`fmelim_fired`]。外側の最初の解きの前処理を始めるときに下ろす)
    static FMELIM_FIRED: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// [`FMELIM_ALLOWED`] を立てる・下ろす。立てるとき (外側の最初の解きの最初の前処理) は [`FMELIM_FIRED`] も下ろす。
pub(crate) fn set_fmelim_allowed(on: bool) {
    FMELIM_ALLOWED.with(|c| c.set(on));
    if on {
        FMELIM_FIRED.with(|c| c.set(false));
    }
}

/// この解きで [`fmelim`] が列を消したか (段 3: 消したときだけ、プロービングの後のかけ直しを行の減りの見込みで止める
/// `mip::represolve_after_probe` の `PRR_PRECHECK` を使う。analysis/fmelim_20261211 の 7 節)。
pub(crate) fn fmelim_fired() -> bool {
    FMELIM_FIRED.with(|c| c.get())
}

/// 整数最適化用の前処理: 整数列の印 `is_int` を付けて [`run_extended`] を実行する。スケーリングはしない
/// (整数列の列スケールは 1 でなければならないため)。双対の議論に基づく縮約 (dualpropagate、
/// ineqsingleton、forcingcol) は整数最適化では正しくないので行わない (forcingcol は主問題の議論なので
/// `ENOMOTO_MIP_FORCING_COL` で使える。ineqsingleton は `ENOMOTO_MIP_FJ_P3` の FJ の問題と `ENOMOTO_MIP_INEQ_SINGLETON_ALL` で使える)。
#[allow(clippy::too_many_arguments)]
pub fn run_extended_mip(n: usize, a: &FaerCsr, b: &[f64], g: &FaerCsr, h: &[f64], c: &[f64], is_int: &[bool], prop_passes: usize, rounds: usize, inner_rounds: usize) -> ExtendedPresolveResult {
    INT_MASK.with(|m| *m.borrow_mut() = Some(std::rc::Rc::new(is_int.to_vec())));
    // 試作 `ENOMOTO_MIP_ORDINV` ([`ordkey`]): 列の並びに依らない列の鍵を作る
    if ordkey::ordinv_any() {
        ordkey::set_from_ag(n, a, b, g, h, c, is_int);
    }
    let r = run_extended(n, a, b, g, h, c, 0, prop_passes, rounds, inner_rounds, false);
    INT_MASK.with(|m| *m.borrow_mut() = None);
    ordkey::clear();
    r
}

/// テスト用: 整数列の印を立てる (返す番人を捨てると下ろす)
#[cfg(test)]
pub(crate) fn set_int_mask_for_test(is_int: Vec<bool>) -> impl Drop {
    struct Reset;
    impl Drop for Reset {
        fn drop(&mut self) {
            INT_MASK.with(|m| *m.borrow_mut() = None);
        }
    }
    INT_MASK.with(|m| *m.borrow_mut() = Some(std::rc::Rc::new(is_int)));
    Reset
}

/// `ENOMOTO_PRESOLVE_SLACK_COL_RANGE` (2026-11-12 から既定、`=0` で以前の形): 費用 0 のスラック列の消去 ([`slackcol`]) で、
/// 範囲制約の区間が空 (`L > U`) の行の組からは列を消さない
pub(crate) fn slack_col_range_on() -> bool {
    env_def!("ENOMOTO_PRESOLVE_SLACK_COL_RANGE", "1").is_some()
}

thread_local! {
    /// 実行不能の結論が前処理のもの (単体法の証明によるものでない) か。LP の出口の確かめ (`simplex::lpcheck`) が読む
    static INFEASIBLE_VERDICT: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// 前処理が実行不能と結論した時に呼ぶ ([`INFEASIBLE_VERDICT`])
pub(crate) fn note_infeasible_verdict() {
    INFEASIBLE_VERDICT.with(|m| m.set(true));
}

/// [`INFEASIBLE_VERDICT`] を読んで偽に戻す
pub(crate) fn take_infeasible_verdict() -> bool {
    INFEASIBLE_VERDICT.with(|m| m.replace(false))
}

/// 診断用: `ENOMOTO_DBG_SKIP` (カンマ区切り) に名前があればその縮約を飛ばす。
/// (原因の切り分け用。既定では何も飛ばさない)
fn dbg_skip(name: &str) -> bool {
    match env_str!("ENOMOTO_DBG_SKIP") {
        Some(v) => v.split(',').any(|t| t == name),
        None => false,
    }
}

/// 解を失う縮小を切る求解か (試作 `ENOMOTO_MIP_SUMCUT` の子、[`crate::mip::sumcut`])
fn lossless() -> bool {
    crate::mip::sumcut::lossless()
}

pub(crate) fn infeas_tol(base: f64, scale: f64) -> f64 {
    let tol = if tunable!("ENOMOTO_T_PRESOLVE_REL_TOL", crate::params::presolve::PRESOLVE_REL_TOL, usize) != 0 && scale.is_finite() {
        base * (1.0 + scale.abs())
    } else {
        base
    };
    if SUBMIP_FEAS_TOL.with(|f| f.get()) {
        tol.max(crate::mip::domain::FEASTOL)
    } else {
        tol
    }
}

thread_local! {
    /// [`SubmipFeasTolScope`] の中 (サブ MIP の前処理) か
    static SUBMIP_FEAS_TOL: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// `ENOMOTO_MIP_SUBMIP_FEASTOL` (既定、`=0` で以前の動き): サブ MIP の求解の間は、前処理の実行不能の判定 ([`infeas_tol`]) を
/// MIP の実行可能性の許容誤差 ([`crate::mip::domain::FEASTOL`] = 1e-6) より厳しくしない。許容誤差の内の破れは実行不能とせず、
/// 強制行・境界の交差の固定として扱う (サブ MIP の解は元の問題で確かめてから使う)。
/// momentum1 では外側の前処理 (プロービングの後の代入) が `-x + 2 y + 0.027 z <= -2e-9` のような許容誤差の大きさの右辺を作り、
/// 連続列の下限が 2e-9 になる。根の被約費用・locks などのサブ MIP が y を 0、x を下限に固定すると、行 `x <= 5.98 y` の破れ 2e-9 を
/// 相対 1e-9 の判定が実行不能とし、根の大近傍探索のサブ MIP が 4 種とも 0.02 秒で解なしになっていた
/// (SCIP はこのサブ MIP で 115670 を出す。analysis/primalgap_20261121/)
pub(crate) struct SubmipFeasTolScope(bool);

impl SubmipFeasTolScope {
    pub(crate) fn enter() -> Self {
        SubmipFeasTolScope(SUBMIP_FEAS_TOL.with(|f| f.replace(true)))
    }
}

impl Drop for SubmipFeasTolScope {
    fn drop(&mut self) {
        SUBMIP_FEAS_TOL.with(|f| f.set(self.0));
    }
}

pub(crate) fn submip_feastol_on() -> bool {
    env_def!("ENOMOTO_MIP_SUBMIP_FEASTOL", "1").is_some()
}

/// モデルの変数・制約から `(A, b, G, h)` を組み立てる。
///
/// 等式行は A/b へ、`<=` 行はそのまま、`>=` 行は符号反転して G/h へ入れる。
/// 変数の有限な上下限は G の単一変数行 (`ub`: `(j, 1.0)`, `h=ub` /
/// `lb`: `(j, -1.0)`, `h=-lb`) として追加し、無限の上下限は行を作らない。
/// `interior_point::qp::build` と `simplex.rs` の前処理入口が共用する。
pub fn build_a_g(variables: &[VariableData], constraints: &[ConstraintRow]) -> (FaerCsr, Vec<f64>, FaerCsr, Vec<f64>) {
    // 高速版 (CsrRowBuilder へ直接書き込む) を試し、行が拒否されたら行リスト版で作り直す。
    // どちらも同じ行列をビット単位で生成する。
    if let Some(r) = build_a_g_direct(variables, constraints) {
        return r;
    }
    build_a_g_rows(variables, constraints)
}

/// [`build_a_g`] の高速版: 2 つの [`CsrRowBuilder`] に使い回しの行バッファで
/// 直接書き込む。範囲外の列などで行が拒否されたら `None`。
fn build_a_g_direct(variables: &[VariableData], constraints: &[ConstraintRow]) -> Option<(FaerCsr, Vec<f64>, FaerCsr, Vec<f64>)> {
    let n = variables.len();
    let (mut nnz_a, mut nnz_g, mut rows_a) = (0usize, 0usize, 0usize);
    for row in constraints {
        if matches!(row.sense, RowSense::Eq) {
            nnz_a += row.expr.coeffs.len();
            rows_a += 1;
        } else {
            nnz_g += row.expr.coeffs.len();
        }
    }
    // 上下限行の総数 (有限な ub と lb の個数)。
    let n_bounds = variables.iter().map(|v| v.ub.is_finite() as usize + v.lb.is_finite() as usize).sum::<usize>();
    let rows_g = constraints.len() - rows_a + n_bounds;
    let mut a = CsrRowBuilder::with_capacity(n, rows_a, nnz_a);
    let mut g = CsrRowBuilder::with_capacity(n, rows_g, nnz_g + n_bounds);
    let mut b: Vec<f64> = Vec::with_capacity(rows_a);
    let mut h: Vec<f64> = Vec::with_capacity(rows_g);
    let mut buf: Vec<(usize, f64)> = Vec::new();
    for row in constraints {
        let rhs = row.rhs - row.expr.constant;
        buf.clear();
        match row.sense {
            RowSense::Eq => {
                buf.extend(row.expr.coeffs.iter().map(|(&j, &v)| (j, v)));
                if !a.push_row(&buf) {
                    return None;
                }
                b.push(rhs);
            }
            RowSense::Le => {
                buf.extend(row.expr.coeffs.iter().map(|(&j, &v)| (j, v)));
                if !g.push_row(&buf) {
                    return None;
                }
                h.push(rhs);
            }
            RowSense::Ge => {
                buf.extend(row.expr.coeffs.iter().map(|(&j, &v)| (j, -v)));
                if !g.push_row(&buf) {
                    return None;
                }
                h.push(-rhs);
            }
        }
    }
    for (j, v) in variables.iter().enumerate() {
        if v.ub.is_finite() {
            g.push_singleton(j, 1.0);
            h.push(v.ub);
        }
        if v.lb.is_finite() {
            g.push_singleton(j, -1.0);
            h.push(-v.lb);
        }
    }
    Some((a.finish(), b, g.finish(), h))
}

/// 整数最適化の前処理 (`mip::presolve_mip_depth`) 用: 行 `rows` (列番号の昇順) と行の範囲 `[row_lo, row_up]`、列の境界
/// `lb`/`ub` から、[`build_a_g`] に「`lo == up` なら等式、そうでなければ有限な `lo` の `>=` 行、有限な `up` の `<=` 行の順の
/// 制約 (定数項 0)」を渡したときと同じ `(A, b, G, h)` を作る (`LinearExpr` の BTreeMap への詰め直しと範囲制約の行の複製を
/// 省く)。各行の列番号が狭義の昇順なら BTreeMap の走査順と同じ項の並びになり、右辺も `rhs - 0.0` と同じ計算をするので、
/// 結果はビット単位で同じ。昇順でない行があるか、[`build_a_g_direct`] と同じく行が拒否されたら `None`
/// (呼び出し側が従来の経路で作る)。
pub fn build_a_g_from_ranged_rows(lb: &[f64], ub: &[f64], rows: &[Vec<(usize, f64)>], row_lo: &[f64], row_up: &[f64]) -> Option<(FaerCsr, Vec<f64>, FaerCsr, Vec<f64>)> {
    let n = lb.len();
    let (mut nnz_a, mut nnz_g, mut rows_a, mut rows_gc) = (0usize, 0usize, 0usize, 0usize);
    for (i, r) in rows.iter().enumerate() {
        if !r.windows(2).all(|w| w[0].0 < w[1].0) {
            return None;
        }
        let (lo, up) = (row_lo[i], row_up[i]);
        if lo == up {
            nnz_a += r.len();
            rows_a += 1;
        } else {
            let k = lo.is_finite() as usize + up.is_finite() as usize;
            nnz_g += k * r.len();
            rows_gc += k;
        }
    }
    let n_bounds = (0..n).map(|j| ub[j].is_finite() as usize + lb[j].is_finite() as usize).sum::<usize>();
    let rows_g = rows_gc + n_bounds;
    let mut a = CsrRowBuilder::with_capacity(n, rows_a, nnz_a);
    let mut g = CsrRowBuilder::with_capacity(n, rows_g, nnz_g + n_bounds);
    let mut b: Vec<f64> = Vec::with_capacity(rows_a);
    let mut h: Vec<f64> = Vec::with_capacity(rows_g);
    let mut buf: Vec<(usize, f64)> = Vec::new();
    for (i, r) in rows.iter().enumerate() {
        let (lo, up) = (row_lo[i], row_up[i]);
        if lo == up {
            if !a.push_row(r) {
                return None;
            }
            b.push(lo - 0.0);
        } else {
            if lo.is_finite() {
                buf.clear();
                buf.extend(r.iter().map(|&(j, v)| (j, -v)));
                if !g.push_row(&buf) {
                    return None;
                }
                h.push(-(lo - 0.0));
            }
            if up.is_finite() {
                if !g.push_row(r) {
                    return None;
                }
                h.push(up - 0.0);
            }
        }
    }
    for j in 0..n {
        if ub[j].is_finite() {
            g.push_singleton(j, 1.0);
            h.push(ub[j]);
        }
        if lb[j].is_finite() {
            g.push_singleton(j, -1.0);
            h.push(-lb[j]);
        }
    }
    Some((a.finish(), b, g.finish(), h))
}

/// [`build_a_g`] の行リスト版 (`csr_from_rows` で構築する従来の実装)。
fn build_a_g_rows(variables: &[VariableData], constraints: &[ConstraintRow]) -> (FaerCsr, Vec<f64>, FaerCsr, Vec<f64>) {
    let n = variables.len();

    let mut a_rows: Vec<Vec<(usize, f64)>> = Vec::new();
    let mut b: Vec<f64> = Vec::new();
    let mut g_rows: Vec<Vec<(usize, f64)>> = Vec::new();
    let mut h: Vec<f64> = Vec::new();

    for row in constraints {
        let terms: Vec<(usize, f64)> = row.expr.coeffs.iter().map(|(&j, &v)| (j, v)).collect();
        let rhs = row.rhs - row.expr.constant;
        match row.sense {
            RowSense::Eq => {
                a_rows.push(terms);
                b.push(rhs);
            }
            RowSense::Le => {
                g_rows.push(terms);
                h.push(rhs);
            }
            RowSense::Ge => {
                g_rows.push(terms.into_iter().map(|(j, v)| (j, -v)).collect());
                h.push(-rhs);
            }
        }
    }

    for (j, v) in variables.iter().enumerate() {
        if v.ub.is_finite() {
            g_rows.push(vec![(j, 1.0)]);
            h.push(v.ub);
        }
        if v.lb.is_finite() {
            g_rows.push(vec![(j, -1.0)]);
            h.push(-v.lb);
        }
    }

    let a = csr_from_rows(&a_rows, n);
    let g = csr_from_rows(&g_rows, n);
    (a, b, g, h)
}

/// [`run_extended`] の結果: スケール・縮小後の問題データと復元用情報。
///
/// 全データはスケール後の空間にある。呼び出し側は解を得たら
/// [`postsolve_log`](Self::postsolve_log) を**逆順**に適用して消去変数を復元し、
/// その後 [`scaling::unscale_x`] でスケールを戻す。
///
/// 消去された変数の上下限は `[0, 0]` に固定済み。上下限を G の行として
/// 含めた形が欲しい場合は [`g_h`](Self::g_h) を使う。
pub struct ExtendedPresolveResult {
    /// 適用したスケーリング係数 (解の逆スケールに使う)。
    pub scaling: Scaling,
    /// 縮小後の等式行列 A。
    pub a: FaerCsr,
    /// 縮小後の等式右辺 b。
    pub b: Vec<f64>,
    /// 各変数の下限 (消去変数は 0)。
    pub lb: Vec<f64>,
    /// 各変数の上限 (消去変数は 0)。
    pub ub: Vec<f64>,
    /// G の多変数行 (`<=` 行、上下限行を除く)。
    pub real_rows: Vec<Vec<(usize, f64)>>,
    /// `real_rows` の右辺。
    pub real_rhs: Vec<f64>,
    /// 縮小後の目的係数 c。
    pub c: Vec<f64>,
    /// 前処理で実行不能が証明されたら `true` (他のフィールドは信頼できない)。
    pub infeasible: bool,
    /// [`freevar::eliminate_free_variables`] が非有界な自由変数を見つけたら `true`
    /// (他のフィールドは信頼できない)。`infeasible` とは排他。
    pub unbounded: bool,
    /// 全手法の消去ステップを実行順に記録したログ (通常の代入と平行列の併合)。
    /// 復元時はこのログを**逆順に 1 回**走査する。種類別に分けて別々に戻すと、
    /// 併合前に記録された代入が併合後の値を読んでしまい誤った解になる。
    pub postsolve_log: Vec<PostsolveStep>,
}

impl ExtendedPresolveResult {
    /// 上下限を単一変数行として G に戻した `(G, h)` を必要時に構築して返す
    /// (内点法用。単体法は分離形式を直接読む)。
    pub fn g_h(&self) -> (FaerCsr, Vec<f64>) {
        propagate::rebuild_g_ref(self.lb.len(), &self.real_rows, &self.real_rhs, &self.lb, &self.ub)
    }
}

/// [`ExtendedPresolveResult::postsolve_log`] の 1 ステップ。
/// 2 種類の消去を 1 本の時系列に並べ、逆順 1 パスで戻せるようにする。
#[derive(Clone)]
pub enum PostsolveStep {
    /// 線形代入 (他変数の値から消去変数を計算する。[`colsingleton::Substitution::value`])。
    Sub(colsingleton::Substitution),
    /// 平行列の併合 (残した列 `kept` の値を読み書きして 2 列に分配する。
    /// [`parallelcols::Substitution::apply`])。
    ParallelCol(parallelcols::Substitution),
    /// 強制列の消去 (取り除いた行を満たす範囲の端に置く。[`forcingcol::ForcingCol::apply`])。
    Forcing(forcingcol::ForcingCol),
    /// 費用 0 のスラック列の消去 (元の行を満たす区間の中に置く。[`slackcol::SlackCol::apply`])。
    Slack(slackcol::SlackCol),
}

/// 平行列の併合で残した列 (番号は同じで、値の意味が和に変わる)
pub(crate) fn merged_kept(log: &[PostsolveStep]) -> Vec<usize> {
    log.iter().filter_map(|s| if let PostsolveStep::ParallelCol(c) = s { Some(c.kept) } else { None }).collect()
}

impl PostsolveStep {
    /// この段で値の決まり方が変わる列 (消去した列と、平行列の併合で残した列。残した列は 2 列の和の意味になる)
    pub fn cols(&self) -> Vec<usize> {
        match self {
            PostsolveStep::Sub(sub) => vec![sub.var],
            PostsolveStep::ParallelCol(sub) => vec![sub.var, sub.kept],
            PostsolveStep::Forcing(fc) => vec![fc.var],
            PostsolveStep::Slack(sc) => vec![sc.var],
        }
    }

    /// 目的の定数を 1 点の差で測るための後処理。代入の値を境界へ丸めない ([`colsingleton::Substitution::value_clamped`] の丸めは右辺に比例する許容で働き、
    /// 測る点は実行可能とは限らないので、丸めるとアフィンでなくなる: 右辺 6.2e9 の代入で定数が 6.64 ずれ、最適解を目的の上限で切った。
    /// lp_fuzz_wide の種 9065234、analysis/widecoef_20261224 の 48 節)。`ENOMOTO_T_OFFSET_AFFINE=0` で以前の動き (2026-12-27 から既定 1)
    pub(crate) fn apply_affine(&self, x: &mut [f64]) {
        match self {
            PostsolveStep::Sub(sub) if tunable!("ENOMOTO_T_OFFSET_AFFINE", 1usize, usize) != 0 => x[sub.var] = sub.value(x),
            _ => self.apply(x),
        }
    }

    /// 後処理を 1 段適用する (ログを逆順に適用する呼び出し側が使う)。
    pub fn apply(&self, x: &mut [f64]) {
        match self {
            PostsolveStep::Sub(sub) => x[sub.var] = sub.value_clamped(x),
            PostsolveStep::ParallelCol(sub) => sub.apply(x),
            PostsolveStep::Forcing(fc) => fc.apply(x),
            PostsolveStep::Slack(sc) => sc.apply(x),
        }
    }
}

/// 実行不能と判定したときの [`ExtendedPresolveResult`] を作る (`_n` は未使用)。
/// 診断 `ENOMOTO_DEBUG_PRESOLVE_INFEAS`: 判定した箇所 (呼び出し元の行) を stderr に出す。
#[track_caller]
fn extended_infeasible(sc: Scaling, a: FaerCsr, b: Vec<f64>, c: Vec<f64>, _n: usize) -> ExtendedPresolveResult {
    if env_str!("ENOMOTO_DEBUG_PRESOLVE_INFEAS").is_some() {
        eprintln!("PRESOLVE_INFEAS: at {}", std::panic::Location::caller());
    }
    ExtendedPresolveResult {
        scaling: sc,
        a,
        b,
        lb: Vec::new(),
        ub: Vec::new(),
        real_rows: Vec::new(),
        real_rhs: Vec::new(),
        c,
        infeasible: true,
        unbounded: false,
        postsolve_log: Vec::new(),
    }
}

/// 非有界と判定したときの [`ExtendedPresolveResult`] を作る (`_n` は未使用)。
fn extended_unbounded(sc: Scaling, a: FaerCsr, b: Vec<f64>, c: Vec<f64>, _n: usize) -> ExtendedPresolveResult {
    ExtendedPresolveResult {
        scaling: sc,
        a,
        b,
        lb: Vec::new(),
        ub: Vec::new(),
        real_rows: Vec::new(),
        real_rhs: Vec::new(),
        c,
        infeasible: false,
        unbounded: true,
        postsolve_log: Vec::new(),
    }
}

/// 前処理パイプライン全体を実行する (単体法・内点法の共通入口)。
///
/// 引数:
/// - `n`: 変数数。`a`/`b`: 等式制約、`g`/`h`: 不等式制約 (上下限行を含む)、`c`: 目的係数。
/// - `ruiz_iters`: Ruiz 均衡化の反復回数。
/// - `prop_passes`: 1 回の上下限伝播で行う伝播パスの上限。
/// - `rounds`: 外側ラウンドの上限 (不動点に達すれば早期終了)。
/// - `inner_rounds`: 各ラウンド内の rowsingleton ↔ colsingleton 反復の上限。
/// - `allow_unbounded_verdict`: `freevar` による「非有界」判定を結果として返してよいか
///   (偽なら非有界を検出しても freevar の段を飛ばし、判定をソルバーに委ねる)。
///
/// 外側ラウンドは「行数と全上下限が前ラウンドから変化しない」まで繰り返す
/// (HiGHS の `HPresolve::run` と同じ形)。`doubleton` は 1 ラウンドでも空振りすると
/// 以降停止する (ラッチ)。
pub fn run_extended(
    n: usize,
    a: &FaerCsr,
    b: &[f64],
    g: &FaerCsr,
    h: &[f64],
    c: &[f64],
    ruiz_iters: usize,
    prop_passes: usize,
    rounds: usize,
    inner_rounds: usize,
    allow_unbounded_verdict: bool,
) -> ExtendedPresolveResult {
    run_extended_cow(n, (Cow::Borrowed(a), b.into(), Cow::Borrowed(g), h.into()), c, ruiz_iters, prop_passes, rounds, inner_rounds, allow_unbounded_verdict)
}

/// [`run_extended`] の問題 `(A, b, G, h)`。渡しきり (`Owned`) なら、尺度をそろえた写しを作ったところで捨てる
/// (大きな LP では元の行列の分だけ前処理の頂が下がる。analysis/memlp_20270101)
pub type ProblemCow<'a> = (Cow<'a, FaerCsr>, Cow<'a, [f64]>, Cow<'a, FaerCsr>, Cow<'a, [f64]>);

/// [`run_extended`] の、問題を渡しきりにもできる形
pub fn run_extended_cow(
    n: usize,
    (a0, b0, g0, h0): ProblemCow<'_>,
    c: &[f64],
    ruiz_iters: usize,
    prop_passes: usize,
    rounds: usize,
    inner_rounds: usize,
    allow_unbounded_verdict: bool,
) -> ExtendedPresolveResult {
    // `ENOMOTO_PROF_PRESOLVE` が設定されていれば各段の所要時間を stderr に出す。
    let profile = env_str!("ENOMOTO_PROF_PRESOLVE").is_some();
    // `$body` を評価し、プロファイル有効時はその所要時間を `$label` 付きで表示する。
    macro_rules! timed_step {
        ($label:expr, $body:expr) => {{
            if profile {
                let __t0 = std::time::Instant::now();
                let __r = $body;
                eprintln!("  PROF_PRESOLVE {:20} {:8.3}ms", $label, __t0.elapsed().as_secs_f64() * 1e3);
                __r
            } else {
                $body
            }
        }};
    }
    // 整数最適化の前処理 (`run_extended_mip`) の途中で外側の求解の時間の上限 (壁時計、[`crate::mip::overrun::past_limit`]) を過ぎたら、
    // 重い段の前でやめて戻る。呼び手 (`presolve_mip_depth`) は `unbounded` を「変化なし」として扱い、縮約する前の問題をそのまま使う
    // (上限の後では、縮約し終えても使わない)。上限の内側では必ず偽なので、道筋は変わらない。1 回りに数秒かかる問題
    // (uc720-7-4-4-8) では、回りごとの見張りだけでは 2〜3 秒越えていた (analysis/memtree_20261224)
    let mip = INT_MASK.with(|m| m.borrow().is_some());
    macro_rules! bail_past_limit {
        ($sc:expr, $a:expr, $b:expr, $c:expr) => {
            if mip && crate::mip::overrun::past_limit() {
                return extended_unbounded($sc, $a, $b, $c, n);
            }
        };
    }
    // 前処理全体の開始時刻 (プロファイル表示用)。
    let wall_t0 = std::time::Instant::now();

    let mut sc = timed_step!("scaling::compute", scaling::compute(n, &a0, &g0, c, ruiz_iters));
    let (mut a, mut g, mut b, mut h, mut c) = timed_step!("scaling::apply", scaling::apply(&sc, &a0, &g0, &b0, &h0, c));
    // 元の問題と行の尺度はこの先使わない (解を戻すのに要るのは列の尺度だけ)
    drop((a0, b0, g0, h0));
    (sc.e_a, sc.e_g) = (Vec::new(), Vec::new());

    // 等式の冗長行削除をどこで行うか (`ENOMOTO_REDEQ_MODE`):
    //   0 = ここで完全版 (重複 + 階数判定) を実行。
    //   1 = (既定) ここでは重複行の削除のみ、階数判定は行わない。
    //   2 = ここでは重複のみ、ラウンドループ後の縮小した A で階数判定を 1 回行う。
    let redeq_mode = tunable!("ENOMOTO_REDEQ_MODE", REDEQ_MODE, usize);
    let (na, nb) = if redeq_mode == 0 {
        timed_step!("reduce_equalities", redundancy::reduce_equalities(&a, &b, n))
    } else {
        timed_step!("reduce_equalities(dedupe)", redundancy::dedupe_equalities(&a, &b, n))
    };
    a = na;
    b = nb;
    if profile && env_str!("ENOMOTO_PROF_REDUNDANCY").is_some() {
        use std::sync::atomic::Ordering::Relaxed;
        let total = redundancy::PROF_TOTAL_STEPS.load(Relaxed);
        let trivial = redundancy::PROF_TRIVIAL_STEPS.load(Relaxed);
        eprintln!(
            "  PROF_REDUNDANCY sparse_steps={total} trivial_steps={trivial} ({:.1}%)",
            100.0 * trivial as f64 / total.max(1) as f64
        );
    }
    bail_past_limit!(sc, a, b, c);
    let (ng, nh) = timed_step!("reduce_inequalities", redundancy::reduce_inequalities(&g, &h, n));
    g = ng;
    h = nh;

    // 注: parallelrows / rowdominance / dominatedcol / stuffing / sparsify / smallcoeff は
    // 実装済みだが接続していない (経緯は改良履歴メモを参照)。

    bail_past_limit!(sc, a, b, c);
    // ラウンド開始前の上下限を凍結して保持する (`dualpropagate::propagate_dual_bounds` は伝播で
    // 狭める前の元の上下限を必要とする)。同じ抽出結果を最初のラウンドの伝播にも使う。
    let (first_lb, first_ub, first_rows, first_rhs) = propagate::extract_bounds(n, &g, &h);
    // `G` は分離形式 (下の `carry`) で渡すので、行列の形は次に組み直すまで要らない
    (g, h) = (csr_from_rows(&[], n), Vec::new());
    let (orig_lb, orig_ub) = (first_lb.clone(), first_ub.clone());
    // 大きな問題向けの設定 (`LARGE_PRESOLVE_MIN_ROWS` 参照): 外側ラウンドの延長と `ineqsingleton` の既定有効化。
    let large = {
        let min_rows = tunable!("ENOMOTO_T_LARGE_PRESOLVE_MIN_ROWS", crate::noconst_pre::or(crate::noconst_pre::Np::LRow0, 0, crate::noconst_pre::or(crate::noconst_pre::Np::LRow1, 1, LARGE_PRESOLVE_MIN_ROWS)), usize);
        crate::mip::dyncount_pre::gate(crate::mip::dyncount_pre::K::LARGE_PRESOLVE_ROWS, (b.len() + first_rows.len()) as f64, min_rows as f64);
        min_rows != 0 && b.len() + first_rows.len() >= min_rows
    };
    // 不動点まで回すか (`PRESOLVE_FIXPOINT`)。有効なら外側ラウンドの数に固定の上限を置かず、不動点か作業量の予算
    // (`PRESOLVE_WORK_BUDGET` × 問題の大きさ) の消費で打ち切る。無効なら従来の `rounds` ラウンド (+ 大きな問題の延長)。
    let fixpoint_mode = tunable!("ENOMOTO_T_PRESOLVE_FIXPOINT", PRESOLVE_FIXPOINT, usize) != 0;
    // 1 回の上下限伝播も有意な変化がなくなるまで回すか (`PROPAGATION_FIXPOINT`、既定は無効で `prop_passes` パスごとに
    // 他の段と交互に回す)。
    let prop_fixpoint = fixpoint_mode && tunable!("ENOMOTO_T_PROPAGATION_FIXPOINT", PROPAGATION_FIXPOINT, usize) != 0;
    // 試作 `ENOMOTO_MIP_ORDINV` の `e` ([`ordkey::ordinv`]): 整数最適化の前処理では上下限の伝播も不動点 (作業量の予算まで) 回す
    // (行の順に回す伝播をパス数で打ち切ると、行の並びで締まる境界が変わる: physiciansched6-2 は最初の伝播で固定の数が 84442 対 85486)
    let prop_fixpoint = prop_fixpoint || (fixpoint_mode && int_mask().is_some() && ordkey::ordinv('e'));
    // 作業量の予算 (読んだ非零の延べ数)。問題の大きさ (等式行と多変数の不等式行の非零数 + 列数 + 行数) に比例させる。
    let work_budget = if fixpoint_mode {
        let size = a.compute_nnz() + first_rows.iter().map(|r| r.len()).sum::<usize>() + n + b.len() + first_rows.len();
        (tunable!("ENOMOTO_T_PRESOLVE_WORK_BUDGET", PRESOLVE_WORK_BUDGET, f64) * size as f64) as usize
    } else {
        usize::MAX
    };
    if fixpoint_mode {
        crate::mip::dyncount::inc_main(crate::mip::dyncount::PRE_CALLS_FIX);
    }
    // これまでに使った作業量 (伝播で読んだ非零 + 各ラウンドの他の段の分として、ラウンド終了時の非零数 + 列数)。
    let mut work_used = 0usize;
    // 上下限伝播 (不等式・等式) のパスの打ち切り条件。既定は変化がある限り `prop_passes` パスまで。
    // `prop_fixpoint` なら最初の `prop_passes` パスは同じく変化がある限り続け、その先は有意な変化
    // (`FIXPOINT_RELTOL`、外側ループの不動点判定と同じ基準) がある限り、作業量の予算の残りまで続ける。
    let pass_limit = |prop_passes: usize, work_used: usize| -> propagate::PassLimit {
        if prop_fixpoint {
            propagate::PassLimit {
                min_passes: prop_passes,
                max_passes: usize::MAX,
                sig_reltol: tunable!("ENOMOTO_T_FIXPOINT_RELTOL", FIXPOINT_RELTOL, f64),
                max_work: work_budget.saturating_sub(work_used),
            }
        } else {
            propagate::PassLimit::fixed(prop_passes)
        }
    };
    // 外側ラウンド数の上限 (不動点モードでは作業量の予算だけで打ち切る)。
    let max_rounds = if fixpoint_mode { usize::MAX } else { rounds.max(1) };
    let ineq_singleton_on = match env_str!("ENOMOTO_INEQ_SINGLETON") {
        Some(v) => v != "0",
        None => large && tunable!("ENOMOTO_T_INEQ_SINGLETON_LARGE", INEQ_SINGLETON_LARGE, usize) != 0,
    };
    // `ENOMOTO_MIP_INEQ_SINGLETON_ALL` (試作、既定では使わない): 整数最適化の前処理で、不等式行の列シングルトン (`ineqsingleton`) を
    // 問題の大きさ (`LARGE_PRESOLVE_MIN_ROWS` 以上) によらず使う (FJ の問題の前処理と同じ扱い: 整数列は固定だけ、
    // 連続列は固定と等式化)。CBC の前処理 (CoinPresolve の `slack_singleton_action`・`implied_free` が不等式行の列シングルトンを
    // 大きさによらず扱う) にならう。`ENOMOTO_INEQ_SINGLETON=0` を付けたときは使わない
    let mip_ineq_all = int_mask().is_some() && env_str!("ENOMOTO_MIP_INEQ_SINGLETON_ALL").is_some() && env_str!("ENOMOTO_INEQ_SINGLETON") != Some("0");
    let ineq_singleton_on = (ineq_singleton_on || mip_ineq_all) && !lossless();

    // 全消去ステップの時系列ログ。
    let mut postsolve_log: Vec<PostsolveStep> = Vec::new();

    // doubleton を続けて実行するか (空振りが `DOUBLETON_STRIKES` 回続くと以降停止する片道ラッチ)。
    let mut doubleton_active = true;
    // doubleton の連続空振り回数。
    let mut doubleton_empty_streak = 0usize;

    // dualpropagate 用の同様のラッチ (含意等式も固定列も見つからない回が続くと停止)。
    let mut dualpropagate_active = true;
    // dualpropagate の連続空振り回数。
    let mut dualpropagate_empty_streak = 0usize;

    // parallelcols 用のラッチ。最初のラウンドは空振りでも後のラウンドで効く問題があるため、
    // 既定では 2 回連続の空振りで停止する (`PARALLELCOLS_STRIKES`)。
    let mut parallelcols_active = true;
    // parallelcols の連続空振り回数。
    let mut parallelcols_empty_streak = 0usize;

    // 不動点判定用: 前ラウンド終了時の (A の行数, G の行数, lb, ub)。
    // 変化がなければ以降のラウンドも何も見つけないので打ち切る。
    let mut prev_signature: Option<(usize, usize, Vec<f64>, Vec<f64>)> = None;
    // `ROUND_STRUCT_STOP` 用: 前ラウンドの (A の行数, G の多変数行数, 固定列数, ログ長)。
    let mut prev_struct: Option<(usize, usize, usize, usize)> = None;
    // 等式行伝播が何も見つけなくなったか (`EQPROP_SKIP_IDLE` 有効時のみ使用)。
    let mut eqprop_idle = false;
    // 等式行伝播が変えなかった行の控え (回りをまたぐ)
    let mut eq_mem = propagate::EqMemory::default();
    // G を上下限と多変数行に分離したまま保持するか。G が
    // `rebuild_g_ref(cur_real_rows, cur_real_rhs, lb, ub)` と正確に一致する場合は CSR を作らず
    // `g_split` を立て、G の読み手は分離形式 (`GView::Split` など) を使う。
    // ラウンド間では分離形式を `carry` で受け渡す。
    let split_enabled = tunable!("ENOMOTO_T_PRESOLVE_SPLIT_G", PRESOLVE_SPLIT_G, usize) != 0;
    // 次ラウンドの伝播に渡す分離形式 G (多変数行, 右辺, lb, ub)。最初はループ前の抽出結果。
    let mut carry: Option<(Vec<Vec<(usize, f64)>>, Vec<f64>, Vec<f64>, Vec<f64>)> = Some((first_rows, first_rhs, first_lb, first_ub));
    // `ENOMOTO_DEBUG_PRESOLVE_ROUNDS`: 外側ラウンドごとの縮約と伝播のパス数、打ち切り理由を stderr に出す。
    let debug_rounds = env_str!("ENOMOTO_DEBUG_PRESOLVE_ROUNDS").is_some();
    // 外側ループを抜けた理由 (表示用)。
    let mut stop_reason = "cap";
    // 実行した外側ラウンド数 (表示用)。
    let mut rounds_done = 0usize;
    // 試作 `ENOMOTO_MIP_FACTOR` の比べ先 ([`crate::mip::premarg`]): 回りごとの (手間, 外した非零) を記録する (回りの前後の非零の差、
    // 手間は回りの作業量 `work_used` の差を前処理の単位 ([`crate::ticks::PRE`]) の重みで)
    let pm_on = crate::mip::premarg::is_on();
    // 最初の回りは前の非零を回りの中と同じ表し方 (G の分離形式) で数えられないので記録せず、2 回り目からその前の回りの終わりと比べる
    let mut pm_prev: Option<(usize, usize)> = None;
    // 外側ラウンドループ。
    for round_idx in 0..max_rounds {
        if work_used >= work_budget {
            crate::mip::dyncount::inc_main(crate::mip::dyncount::PRE_WORK_CAP);
            stop_reason = "budget";
            break;
        }
        // 整数最適化の前処理 (`run_extended_mip`) では、2 回り目から回りの始めで前処理の期限・止めの合図を見る ([`crate::mip::presolve_stop`])。
        // 回りの境で止めるので、手間の予算で止めたときと同じく、そこまでの縮約は整ったまま使える。手間の予算だけでは、非零 2733 万の
        // square47 で 1 回りが長く、期限の後も回っていた (analysis/hybrid_20261202 35 節)
        if round_idx > 0 && INT_MASK.with(|m| m.borrow().is_some()) && crate::mip::presolve_stop() {
            stop_reason = "deadline";
            break;
        }
        // LP の前処理 (純 LP・整数を固定した研磨の LP) も、2 回り目からこのスレッドの期限・止めの合図を見る。前は見ていなかったので、
        // 期限の後も回り続けた (analysis/snpover_20261226 の 9 節)
        if round_idx > 0 && (crate::cancel::deadline_passed() || crate::cancel::halted()) {
            stop_reason = "deadline";
            break;
        }
        rounds_done = round_idx + 1;
        let prop = timed_step!(
            "propagate",
            match carry.take() {
                Some((rows, rhs, clb, cub)) => propagate::propagate_split(n, clb, cub, rows, rhs, pass_limit(prop_passes, work_used)),
                None => propagate::propagate_without_g_rebuild(n, &g, &h, pass_limit(prop_passes, work_used)),
            }
        );
        if prop.infeasible {
            return extended_infeasible(sc, a, b, c, n);
        }
        work_used = work_used.saturating_add(prop.work);
        // 表示用: この回の伝播のパス数と、変化のないパスで止まったか。
        let (dbg_prop_passes, dbg_prop_converged) = (prop.passes_used, prop.converged);
        // 表示用: 等式行伝播が変化のないパスで止まったか (実行しなければ `None`)。
        let mut dbg_eq_converged: Option<bool> = None;
        let mut lb = prop.lb;
        let mut ub = prop.ub;
        if round_int_bounds(&mut lb, &mut ub) {
            return extended_infeasible(sc, a, b, c, n);
        }
        debug_presolve_dump(round_idx, "prop", &lb, &ub);
        debug_presolve_witness(round_idx, "prop", &sc.d, &a, &b, propagate::GView::Split { rows: &prop.real_rows, rhs: &prop.real_rhs, lb: &lb, ub: &ub }, &lb, &ub, &postsolve_log);
        // 現在の G の多変数行とその右辺。代入による行の書き換えを反映して随時更新する。
        let mut cur_real_rows = prop.real_rows;
        let mut cur_real_rhs = prop.real_rhs;
        // `true` の間、G は分離形式 `(cur_real_rows, cur_real_rhs, lb, ub)` でのみ保持され、
        // 変数 `g`/`h` は古い。
        let mut g_split = false;
        // 代入の消去の直後の `G` ([`lazyg`])。`Some` の間、`G` は `cur_real_rows`/`cur_real_rhs` とこの 1 列の行の一覧で表され
        // (`g_split` は偽、`g`/`h` は古い)、`lazy_bounds` はそれを読んだ境界 (`extract_bounds` の値)
        let mut lazy: Option<lazyg::LazyG> = None;
        let mut lazy_bounds: (Vec<f64>, Vec<f64>) = (Vec::new(), Vec::new());
        // `G := rebuild_g_ref(cur_real_rows, cur_real_rhs, lb, ub)` を設定する。
        // 分離形式で正確に表せる場合は CSR を作らず `g_split = true` にする。
        macro_rules! set_g_from_split {
            ($label:expr) => {
                lazy = None;
                if split_enabled && propagate::split_is_canonical(n, &cur_real_rows, &lb, &ub) {
                    g_split = true;
                    if g.nrows() > 0 {
                        (g, h) = (csr_from_rows(&[], n), Vec::new());
                    }
                } else {
                    let (ng, nh) = timed_step!($label, propagate::rebuild_g_ref(n, &cur_real_rows, &cur_real_rhs, &lb, &ub));
                    g = ng;
                    h = nh;
                    g_split = false;
                }
            };
        }
        // 現在の G を読むためのビュー (分離形式か行列形式か)。
        macro_rules! g_view {
            () => {
                if g_split {
                    propagate::GView::Split { rows: &cur_real_rows, rhs: &cur_real_rhs, lb: &lb, ub: &ub }
                } else if lazy.is_some() {
                    propagate::GView::Split { rows: &cur_real_rows, rhs: &cur_real_rhs, lb: &lazy_bounds.0, ub: &lazy_bounds.1 }
                } else {
                    propagate::GView::Mat { g: &g, h: &h }
                }
            };
        }
        // 現在の G の行数 (行列にしたときの数)
        macro_rules! g_nrows {
            () => {
                match &lazy {
                    Some(z) => cur_real_rows.len() + z.singles(),
                    None => g_view!().nrows(),
                }
            };
        }

        // 等式行による上下限伝播 (`propagate::propagate_equalities`)。ラウンドの数に上限はない (前は最初の 2 ラウンドだけ。
        // analysis/noconst_20261224/next.md)。`EQPROP_SKIP_IDLE` が有効なら、何も見つからなかった時点で以降のラウンドを省略する (結果が変わりうる)。
        if !eqprop_idle && !dbg_skip("eqprop") {
            // 等式行伝播は不動点モードでも従来どおり `prop_passes` パスまで (`EQPROP_FIXPOINT` 参照)。
            let eq_limit = if tunable!("ENOMOTO_T_EQPROP_FIXPOINT", EQPROP_FIXPOINT, usize) != 0 { pass_limit(prop_passes, work_used) } else { propagate::PassLimit::fixed(prop_passes) };
            // 試作 `ENOMOTO_MIP_ORDINV` の `e` ([`ordkey::ordinv`]): 整数最適化の前処理では等式行の伝播を不動点 (作業量の予算まで) 回す。
            // 行の順に回す伝播をパス数で打ち切ると、行の並びで締まる境界が変わる (binkar10_1)
            let eq_limit = if int_mask().is_some() && ordkey::ordinv('e') {
                propagate::PassLimit { min_passes: prop_passes, max_passes: usize::MAX, sig_reltol: tunable!("ENOMOTO_T_FIXPOINT_RELTOL", FIXPOINT_RELTOL, f64), max_work: work_budget.saturating_sub(work_used) }
            } else {
                eq_limit
            };
            // 前の回りの控えで、変わっていない行を飛ばす (`EQPROP_SKIP_IDLE` は強制行の数を見るので、そのときは使わない)
            let use_mem = max_rounds > 1 && tunable!("ENOMOTO_T_EQPROP_SKIP_IDLE", EQPROP_SKIP_IDLE, usize) == 0;
            let eq = timed_step!("eqprop", propagate::propagate_equalities_mem(&a, &b, &mut lb, &mut ub, eq_limit, use_mem.then_some(&mut eq_mem)));
            if eq.infeasible || round_int_bounds(&mut lb, &mut ub) {
                return extended_infeasible(sc, a, b, c, n);
            }
            work_used = work_used.saturating_add(eq.work);
            dbg_eq_converged = Some(eq.converged);
            if tunable!("ENOMOTO_T_EQPROP_SKIP_IDLE", EQPROP_SKIP_IDLE, usize) != 0 && eq.forcing_rows == 0 && eq.fixed_cols == 0 && eq.tightened == 0 {
                eqprop_idle = true;
            }
        }

        debug_presolve_dump(round_idx, "eqprop", &lb, &ub);
        debug_presolve_witness(round_idx, "eqprop", &sc.d, &a, &b, propagate::GView::Split { rows: &cur_real_rows, rhs: &cur_real_rhs, lb: &lb, ub: &ub }, &lb, &ub, &postsolve_log);
        // 符号を反転しただけで右辺が釣り合う不等式行の組 (等式を 2 本の `<=` で表したもの) を等式 1 本にして A へ移す
        // (不動点モードのみ、`OPPOSITE_PAIR_EQUALITY`)。
        if fixpoint_mode && tunable!("ENOMOTO_T_OPPOSITE_PAIR_EQUALITY", OPPOSITE_PAIR_EQUALITY, usize) != 0 && !dbg_skip("oppositepairs") {
            let pairs = timed_step!("oppositepairs", redundancy::find_opposite_equality_pairs(&cur_real_rows, &cur_real_rhs, crate::params::presolve::PROPAGATE_EPS));
            if debug_rounds && !pairs.is_empty() {
                eprintln!("PRESOLVE_OPPOSITE_PAIRS round={} pairs={}", round_idx, pairs.len());
            }
            if !pairs.is_empty() {
                let mut a_rows: Vec<Vec<(usize, f64)>> = csr_rows(&a);
                // G から取り除く多変数行の印 (等式にした行とその相方)。
                let mut drop = vec![false; cur_real_rows.len()];
                for &(p, q) in &pairs {
                    a_rows.push(cur_real_rows[p].clone());
                    b.push(cur_real_rhs[p]);
                    drop[p] = true;
                    drop[q] = true;
                }
                a = csr_from_rows(&a_rows, n);
                let mut kept_rows = Vec::with_capacity(cur_real_rows.len());
                let mut kept_rhs = Vec::with_capacity(cur_real_rhs.len());
                for (i, (row, rhs)) in cur_real_rows.into_iter().zip(cur_real_rhs.into_iter()).enumerate() {
                    if !drop[i] {
                        kept_rows.push(row);
                        kept_rhs.push(rhs);
                    }
                }
                cur_real_rows = kept_rows;
                cur_real_rhs = kept_rhs;
            }
        }

        debug_presolve_dump(round_idx, "opp", &lb, &ub);
        debug_presolve_witness(round_idx, "opp", &sc.d, &a, &b, propagate::GView::Split { rows: &cur_real_rows, rhs: &cur_real_rhs, lb: &lb, ub: &ub }, &lb, &ub, &postsolve_log);
        // 双対による固定: 目的係数の向きを妨げる行がない変数を上下限に固定する。
        let mut fixes = if dbg_skip("dualfix") || lossless() { Vec::new() } else { timed_step!("dualfix", dualfix::fix_by_lock_count(n, &a, &cur_real_rows, &c, &lb, &ub)) };
        // 診断 `ENOMOTO_DEBUG_DUALFIX`: 固定した列と値・費用
        if env_str!("ENOMOTO_DEBUG_DUALFIX").is_some() && !fixes.is_empty() {
            eprintln!("DUALFIX: round {round_idx} int_mask {} fixes {:?}", int_mask().is_some(), fixes.iter().map(|&(j, v)| (j, v, c[j])).collect::<Vec<_>>());
        }
        crate::mip::knowscope::dom_fix(1, n, &fixes, |j| c[j] == 0.0);
        // Dom-1 の備え (`ENOMOTO_MIP_DOMSYM`、既定で使う): MIP の再スタートの前処理では、費用 0 の列の双対の固定 (目的値を変えずに代表を選ぶ固定) を
        // 動的な orbitope の列に当てない (analysis/knowstore_20261208 の 8 節)。費用が 0 でない列の固定は、どの最適解も満たすので当ててよい
        crate::mip::knowscope::domsym_filter(1, &mut fixes, |j| c[j] == 0.0);
        crate::mip::symkeep::note_dom(1, n, &fixes, |j| c[j] == 0.0);
        crate::mip::symkeep::filter_dom(n, &mut fixes);
        for &(j, value) in &fixes {
            lb[j] = value;
            ub[j] = value;
        }

        debug_presolve_dump(round_idx, "dualfix", &lb, &ub);
        debug_presolve_witness(round_idx, "dualfix", &sc.d, &a, &b, propagate::GView::Split { rows: &cur_real_rows, rhs: &cur_real_rhs, lb: &lb, ub: &ub }, &lb, &ub, &postsolve_log);
        // 強制列 (`forcingcol`): 費用 0 で、現れるすべての不等式行を緩める向きに無限に動ける列を、
        // その行ごと取り除く (値は後処理で決める)。消去した列は `[0, 0]` に固定する。
        // `ENOMOTO_MIP_FORCING_COL` (試作、既定では使わない): 整数最適化の前処理でも使う。強制列は主問題の議論 (費用 0 の列を
        // 行が緩む向きに動かせば、他の列の値によらず行を満たせる) なので整数最適化でも正しい。整数列を消したときは
        // 後処理で値を整数に丸める ([`forcingcol::ForcingCol::apply`])。CBC の前処理 (CoinPresolve の `do_tighten_action`、
        // CoinPresolveTighten.cpp。整数列にも使い、後処理で丸める) にならう。LP の既定 (`ENOMOTO_T_FORCING_COL=0`) とは別に切り替える
        let forcing_on = if int_mask().is_none() {
            tunable!("ENOMOTO_T_FORCING_COL", crate::params::presolve::FORCING_COL, usize) != 0
        } else {
            env_str!("ENOMOTO_MIP_FORCING_COL").is_some()
        };
        if forcing_on && !dbg_skip("forcingcol") {
            let forced = timed_step!("forcingcol", forcingcol::eliminate_forcing_columns(n, &a, &mut cur_real_rows, &mut cur_real_rhs, &c, &lb, &ub));
            if env_str!("ENOMOTO_DEBUG_FORCING_COL").is_some() && !forced.is_empty() {
                eprintln!("DEBUG_FORCING_COL: round={round_idx} columns={} rows={}", forced.len(), forced.iter().map(|f| f.rows.len()).sum::<usize>());
            }
            for f in forced {
                lb[f.var] = 0.0;
                ub[f.var] = 0.0;
                postsolve_log.push(PostsolveStep::Forcing(f));
            }
        }

        debug_presolve_dump(round_idx, "forcing", &lb, &ub);
        // 費用 0 のスラック列 (`slackcol`、既定 2026-10-29、`ENOMOTO_PRESOLVE_NO_SLACK_COL` で止める): 1 行 (範囲制約なら反転した 2 行) にだけ現れる
        // 費用 0・有界の連続列を消し、行をその項の値域だけ緩める。消去した列は `[0, 0]` に固定する。
        if env_str!("ENOMOTO_PRESOLVE_NO_SLACK_COL").is_none() && !dbg_skip("slackcol") {
            let mut in_eq = vec![false; n];
            for i in 0..a.nrows() {
                for (j, v) in crate::sparse::csr_row_iter(&a, i) {
                    if v != 0.0 {
                        in_eq[j] = true;
                    }
                }
            }
            let slack = timed_step!("slackcol", slackcol::eliminate_slack_columns(n, &in_eq, &mut cur_real_rows, &mut cur_real_rhs, &c, &lb, &ub, &|j| is_int_col(j)));
            if env_str!("ENOMOTO_DEBUG_SLACK_COL").is_some() && !slack.is_empty() {
                eprintln!("DEBUG_SLACK_COL: round={round_idx} columns={}", slack.len());
            }
            for s in slack {
                lb[s.var] = 0.0;
                ub[s.var] = 0.0;
                postsolve_log.push(PostsolveStep::Slack(s));
            }
        }

        debug_presolve_dump(round_idx, "slack", &lb, &ub);
        debug_presolve_witness(round_idx, "slack", &sc.d, &a, &b, propagate::GView::Split { rows: &cur_real_rows, rhs: &cur_real_rhs, lb: &lb, ub: &ub }, &lb, &ub, &postsolve_log);
        // 試作 `ENOMOTO_MIP_FMELIM` (既定では使わない、analysis/fmelim_20261211): 外側の最初の解きの最初の前処理の呼び出し
        // (再スタートの前処理では回さない、[`set_fmelim_allowed`]) の、費用 0 の連続列を
        // Fourier-Motzkin 消去で消す (HiGHS 1.16.0 の前処理の規則、[`fmelim`])。消した列は `[0, 0]` に固定し、後処理はスラック列と同じ形
        // `ENOMOTO_MIP_FMELIM=all` なら以前の形 (どの前処理の呼び出しでも回す。段 1 の計測の形)
        // 試作 (analysis/renswhy_20261228 の 9 節): 値に `r` があれば、1 回り目だけでなく毎回り回す (ほかの段の消去の後で、費用 0 の連続列が
        // 候補になる回りがある。map のサブ MIP では 1 回り目の候補は 15 列だけ)。値に `a` があれば、`all` と同じくどの前処理の呼び出しでも回す
        let fm_env = env_str!("ENOMOTO_MIP_FMELIM");
        let fm_every_round = fm_env.as_deref().is_some_and(|v| v != "all" && v.contains('r'));
        let fm_any_call = fm_env.as_deref().is_some_and(|v| v == "all" || v.contains('a'));
        let fm_ok = fm_any_call || (fm_env.is_some() && FMELIM_ALLOWED.with(|c| c.get()));
        if (round_idx == 0 || fm_every_round) && int_mask().is_some() && fm_ok && !dbg_skip("fmelim") {
            let mut in_eq = vec![false; n];
            for i in 0..a.nrows() {
                for (j, v) in crate::sparse::csr_row_iter(&a, i) {
                    if v != 0.0 {
                        in_eq[j] = true;
                    }
                }
            }
            let (recs, st) = timed_step!("fmelim", fmelim::eliminate(n, &in_eq, &mut cur_real_rows, &mut cur_real_rhs, &c, &lb, &ub, &|j| is_int_col(j)));
            if env_str!("ENOMOTO_DEBUG_FMELIM").is_some() {
                eprintln!(
                    "FMELIM: columns {} rows removed {} added {} nonzeros {} -> {}",
                    st.cols, st.rows_removed, st.rows_added, st.nnz_before, st.nnz_after
                );
            }
            if st.cols > 0 {
                FMELIM_FIRED.with(|c| c.set(true));
            }
            for s in recs {
                lb[s.var] = 0.0;
                ub[s.var] = 0.0;
                postsolve_log.push(PostsolveStep::Slack(s));
            }
        }
        // 双対実行可能性の伝播による 2 つの縮小 (`dualpropagate`):
        // 全最適解で等号成立する不等式行を等式系へ昇格し、被約費用の符号が確定する列を固定する。
        if dualpropagate_active && int_mask().is_none() && tunable!("ENOMOTO_T_DUALPROPAGATE", crate::params::presolve::DUALPROPAGATE, usize) != 0 && !dbg_skip("dualpropagate") {
            let dual_red = timed_step!("dualpropagate", dualpropagate::propagate_dual_bounds(n, &a, &cur_real_rows, &c, &lb, &ub, &orig_lb, &orig_ub, prop_passes));
            if dual_red.implied_equalities.is_empty() && dual_red.fixed_columns.is_empty() {
                dualpropagate_empty_streak += 1;
                if dualpropagate_empty_streak >= tunable!("ENOMOTO_T_DUALPROPAGATE_STRIKES", DUALPROPAGATE_STRIKES, usize) {
                    dualpropagate_active = false;
                }
            } else {
                dualpropagate_empty_streak = 0;
                if env_str!("ENOMOTO_DEBUG_DUALPROPAGATE").is_some() {
                    eprintln!("DEBUG_DUALPROPAGATE: implied_equalities={} fixed_columns={}", dual_red.implied_equalities.len(), dual_red.fixed_columns.len());
                }
                for &(j, value) in &dual_red.fixed_columns {
                    lb[j] = value;
                    ub[j] = value;
                }
                if !dual_red.implied_equalities.is_empty() {
                    // 含意等式となった G の多変数行を A へ移し、G から取り除く。
                    let implied = dual_red.implied_equalities;
                    let mut a_rows: Vec<Vec<(usize, f64)>> = csr_rows(&a);
                    let mut new_b = b.clone();
                    // A へ昇格した G の多変数行の印。
                    let mut promoted = vec![false; cur_real_rows.len()];
                    for &gi in &implied {
                        promoted[gi] = true;
                        a_rows.push(cur_real_rows[gi].clone());
                        new_b.push(cur_real_rhs[gi]);
                    }
                    a = csr_from_rows(&a_rows, n);
                    b = new_b;
                    let mut kept_rows = Vec::with_capacity(cur_real_rows.len() - implied.len());
                    let mut kept_rhs = Vec::with_capacity(cur_real_rhs.len() - implied.len());
                    for (i, (row, rhs)) in cur_real_rows.into_iter().zip(cur_real_rhs.into_iter()).enumerate() {
                        if !promoted[i] {
                            kept_rows.push(row);
                            kept_rhs.push(rhs);
                        }
                    }
                    cur_real_rows = kept_rows;
                    cur_real_rhs = kept_rhs;
                }
            }
        }

        // `ENOMOTO_MIP_DUALPROP`: 整数最適化の前処理で、連続列から作る双対の箱による固定 ([`dualpropagate::mip_dual_fixings`])
        if let Some(mask) = int_mask().filter(|_| env_str!("ENOMOTO_MIP_DUALPROP").is_some() && !dbg_skip("mipdualprop")) {
            let fx = timed_step!("mipdualprop", dualpropagate::mip_dual_fixings(n, &a, &cur_real_rows, &cur_real_rhs, &b, &c, &lb, &ub, &mask, prop_passes));
            if env_str!("ENOMOTO_DEBUG_DUALPROPAGATE").is_some() {
                eprintln!("DEBUG_MIP_DUALPROP: round={round_idx} fixed_columns={} (integer {})", fx.len(), fx.iter().filter(|&&(j, _)| mask[j]).count());
            }
            for &(j, value) in &fx {
                lb[j] = value;
                ub[j] = value;
            }
        }

        debug_presolve_dump(round_idx, "dualprop", &lb, &ub);
        debug_presolve_witness(round_idx, "dualprop", &sc.d, &a, &b, propagate::GView::Split { rows: &cur_real_rows, rhs: &cur_real_rhs, lb: &lb, ub: &ub }, &lb, &ub, &postsolve_log);
        // 不等式行の列シングルトン (`ineqsingleton`、大きな問題か `ENOMOTO_INEQ_SINGLETON` 設定時):
        // 列を上下限に固定するか、その行を等式に変えて後段の colsingleton に消去させる。
        // 整数最適化の前処理では使わない (FJ の問題の前処理 `ENOMOTO_MIP_FJ_P3` と `ENOMOTO_MIP_INEQ_SINGLETON_ALL` で使う。整数列は固定だけ、連続列は等式化も。
        // physiciansched6-2 では目的の費用が `y >= Σ 罰則の列` の形の連続列 (この行だけに出る) にあり、これを消さないと
        // 罰則の列が費用のない鎖のまま残って Feasibility Jump が解を見つけられない)
        let mip_mask = int_mask();
        if ineq_singleton_on && (mip_mask.is_none() || crate::fj_p3_force() || mip_ineq_all) {
            let isr = timed_step!("ineqsingleton", ineqsingleton::resolve_inequality_singletons_int(n, &a, &cur_real_rows, &cur_real_rhs, &c, &lb, &ub, mip_mask.as_deref().map(|v| v.as_slice())));
            if env_str!("ENOMOTO_DEBUG_INEQ_SINGLETON").is_some() {
                eprintln!("DEBUG_INEQ_SINGLETON: fixes={} implied_equalities={}", isr.fixes.len(), isr.implied_equalities.len());
            }
            for &(j, value) in &isr.fixes {
                lb[j] = value;
                ub[j] = value;
            }
            if !isr.implied_equalities.is_empty() {
                let mut a_rows: Vec<Vec<(usize, f64)>> = csr_rows(&a);
                // G から取り除く多変数行の印 (等式化した行と、対になる行)。
                let mut drop = vec![false; cur_real_rows.len()];
                for &(gi, other) in &isr.implied_equalities {
                    a_rows.push(cur_real_rows[gi].clone());
                    b.push(cur_real_rhs[gi]);
                    drop[gi] = true;
                    if let Some(o) = other {
                        drop[o] = true;
                    }
                }
                a = csr_from_rows(&a_rows, n);
                let mut kept_rows = Vec::with_capacity(cur_real_rows.len());
                let mut kept_rhs = Vec::with_capacity(cur_real_rhs.len());
                for (i, (row, rhs)) in cur_real_rows.into_iter().zip(cur_real_rhs.into_iter()).enumerate() {
                    if !drop[i] {
                        kept_rows.push(row);
                        kept_rhs.push(rhs);
                    }
                }
                cur_real_rows = kept_rows;
                cur_real_rhs = kept_rhs;
            }
        }

        debug_presolve_dump(round_idx, "ineqsing", &lb, &ub);
        debug_presolve_witness(round_idx, "ineqsing", &sc.d, &a, &b, propagate::GView::Split { rows: &cur_real_rows, rhs: &cur_real_rhs, lb: &lb, ub: &ub }, &lb, &ub, &postsolve_log);
        // 固定済みの列 (lb == ub) を A と G の多変数行から取り除き、右辺へ移す (`foldfixed`)。
        // 行の項数を減らすことで rowsingleton/doubleton/aggregator の候補が見えるようにする。
        // 何も変わらない場合 (空行なし・零要素なし・固定列なし) は省略する (結果は同一)。
        let is_fixed = |j: usize| lb[j] == ub[j];
        // A に対して foldfixed が何もしないか。
        let a_noop = crate::sparse::csr_is_canonical(&a) && {
            let ar = a.as_ref();
            (0..ar.nrows()).all(|i| !ar.col_indices_of_row_raw(i).is_empty()) && ar.col_indices().iter().all(|&j| !is_fixed(j))
        };
        // A の行ごとの右辺の丸め誤差の尺度 (畳み込んだ直後の最初の行シングルトンだけが使う。[`rowsingleton::fix_singleton_equalities`])
        let mut a_fold_scale: Option<Vec<f64>> = None;
        if !a_noop {
            let a_rows: Vec<Vec<(usize, f64)>> = csr_rows(&a);
            let fold_a = timed_step!("foldfixed(A)", foldfixed::fold_fixed_columns(&a_rows, &b, &lb, &ub, RowSense::Eq));
            if fold_a.infeasible {
                return extended_infeasible(sc, a, b, c, n);
            }
            a = csr_from_rows(&fold_a.rows, n);
            b = fold_a.rhs;
            a_fold_scale = Some(fold_a.scale);
        }

        // G の多変数行に対して foldfixed が何もしないか。
        let g_noop = cur_real_rows.iter().all(|r| !r.is_empty() && r.iter().all(|&(j, v)| v != 0.0 && !is_fixed(j)));
        if !g_noop {
            let fold_g = timed_step!("foldfixed(G)", foldfixed::fold_fixed_columns(&cur_real_rows, &cur_real_rhs, &lb, &ub, RowSense::Le));
            if fold_g.infeasible {
                return extended_infeasible(sc, a, b, c, n);
            }
            cur_real_rows = fold_g.rows;
            cur_real_rhs = fold_g.rhs;
        }

        // 内側ループ: rowsingleton → (最初のパスのみ doubleton) → colsingleton を最大
        // `inner_rounds` 回繰り返す。一方の消去が他方の新しい候補を生むため。
        // (A の行数, G の行数) が変わらなくなったら終了する。
        // 前回の内側パス終了時の (A の行数, G の行数)。
        let mut inner_prev_signature: Option<(usize, usize)> = None;
        for inner_idx in 0..inner_rounds.max(1) {
            bail_past_limit!(sc, a, b, c);
            // 行シングルトン: 1 変数だけの等式行からその変数を固定する。
            let rs_scale = if inner_idx == 0 { a_fold_scale.as_deref() } else { None };
            let rs = timed_step!("rowsingleton", rowsingleton::fix_singleton_equalities(n, &a, &b, &lb, &ub, rs_scale));
            if rs.infeasible {
                return extended_infeasible(sc, a, b, c, n);
            }
            for &(j, value) in &rs.fixes {
                lb[j] = value;
                ub[j] = value;
            }
            for &(j, lo, up) in &rs.bounds {
                lb[j] = lo;
                ub[j] = up;
            }
            if round_int_bounds(&mut lb, &mut ub) {
                return extended_infeasible(sc, a, b, c, n);
            }
            a = rs.a;
            b = rs.b;
            debug_presolve_dump(round_idx, &format!("rs{inner_idx}"), &lb, &ub);
            debug_presolve_witness(round_idx, &format!("rs{inner_idx}"), &sc.d, &a, &b, propagate::GView::Split { rows: &cur_real_rows, rhs: &cur_real_rhs, lb: &lb, ub: &ub }, &lb, &ub, &postsolve_log);

            set_g_from_split!("rebuild_g(inner)");
            // `(g, h)` がまだ `rebuild_g_ref(cur_real_rows, cur_real_rhs, lb, ub)` そのものか
            // (下の `extract_bounds(inner)` を省略できるかの判定に使う)。
            let mut g_is_rebuilt = true;

            if inner_idx == 0 && doubleton_active && !dbg_skip("doubleton") {
                // doubleton 等式の代入消去。`None` は何も変化なし。
                // `G` が分離形式なら、消去の後も行列に組まずに [`lazyg`] で持つ (扱えない行があれば行列に組む)
                let dbl = timed_step!("doubleton", {
                    if g_split {
                        doubleton::eliminate_doubleton_equalities_split(n, &a, &b, &cur_real_rows, &cur_real_rhs, &lb, &ub, &c).map(|mut p| {
                            let mut z = lazyg::LazyG::from_bounds(&lb, &ub);
                            z.drop_vars(p.substitutions.iter().map(|s| s.var), &p.eliminated);
                            if lazyg::LazyG::can_append(n, &p.extra_rows) && z.absorb_rows(n, &mut p.g_rows, &mut p.g_rhs) {
                                z.append(n, std::mem::take(&mut p.extra_rows), std::mem::take(&mut p.extra_h), &mut p.g_rows, &mut p.g_rhs);
                                lazy_bounds = z.bounds();
                                lazy = Some(z);
                                cur_real_rows = std::mem::take(&mut p.g_rows);
                                cur_real_rhs = std::mem::take(&mut p.g_rhs);
                                // `G` は `lazy` が持つので、`g`/`h` は古いまま
                                doubleton::DoubletonResult { a: p.a, b: p.b, g: std::mem::replace(&mut g, csr_from_rows(&[], n)), h: std::mem::take(&mut h), c: p.c, substitutions: p.substitutions, unchanged: false }
                            } else {
                                p.assemble(n, &lb, &ub)
                            }
                        })
                    } else {
                        doubleton::eliminate_doubleton_equalities_view(n, &a, &b, g_view!(), &c)
                    }
                });
                crate::mip::dyncount::inc_main(crate::mip::dyncount::PRE_DBL_RUNS);
                if dbl.as_ref().is_none_or(|d| d.substitutions.is_empty()) {
                    doubleton_empty_streak += 1;
                    if doubleton_empty_streak >= tunable!("ENOMOTO_T_DOUBLETON_STRIKES", crate::noconst_pre::or(crate::noconst_pre::Np::DStk, usize::MAX, DOUBLETON_STRIKES), usize) {
                        crate::mip::dyncount::inc_main(crate::mip::dyncount::PRE_DBL_LATCH);
                        doubleton_active = false;
                    }
                } else {
                    doubleton_empty_streak = 0;
                }
                if let Some(dbl) = dbl {
                    g_is_rebuilt = false;
                    g_split = false;
                    a = dbl.a;
                    b = dbl.b;
                    g = dbl.g;
                    h = dbl.h;
                    c = dbl.c;
                    // 消去した変数の上下限を直ちに `[0, 0]` に固定する (次の内側パスの
                    // G 再構築で元の上下限が箱制約行として復活しないように)。
                    for sub in &dbl.substitutions {
                        lb[sub.var] = 0.0;
                        ub[sub.var] = 0.0;
                    }
                    postsolve_log.extend(dbl.substitutions.into_iter().map(PostsolveStep::Sub));
                }
                debug_presolve_dump(round_idx, "dbl", &lb, &ub);
        debug_presolve_witness(round_idx, "dbl", &sc.d, &a, &b, g_view!(), &lb, &ub, &postsolve_log);
            }

            // 列シングルトン等式の代入消去。
            let cs = timed_step!("colsingleton", colsingleton::eliminate_singleton_equalities_view(n, &a, &b, g_view!(), &c));
            // colsingleton が何も消去しなかったか。
            let cs_unchanged = cs.substitutions.is_empty();
            a = cs.a;
            b = cs.b;
            c = cs.c;
            if !cs.substitutions.is_empty() {
                // 消去した変数の (もう無意味な) 箱制約行を G から除いてから `cs.extra_g_rows` を
                // 追加する。残すと消去変数が独立した自由度を持つ「幽霊列」として後段に見えてしまう。
                // このパスで消去された変数の印。
                let mut eliminated_this_pass = vec![false; n];
                for s in &cs.substitutions {
                    eliminated_this_pass[s.var] = true;
                }
                // G が分離形式か [`lazyg`] の形で、足す行もその形で持てるなら、行列に組まない (上下限は下の固定より前の値)。
                let z = if g_split { Some(lazyg::LazyG::from_bounds(&lb, &ub)) } else { lazy.take() };
                let kept = match z {
                    Some(mut z) if lazyg::LazyG::can_append(n, &cs.extra_g_rows) => {
                        z.drop_vars(cs.substitutions.iter().map(|s| s.var), &eliminated_this_pass);
                        z.append(n, cs.extra_g_rows, cs.extra_h, &mut cur_real_rows, &mut cur_real_rhs);
                        lazy_bounds = z.bounds();
                        lazy = Some(z);
                        g_split = false;
                        None
                    }
                    Some(z) => {
                        (g, h) = z.materialize(n, &cur_real_rows, &cur_real_rhs);
                        Some((cs.extra_g_rows, cs.extra_h))
                    }
                    None => Some((cs.extra_g_rows, cs.extra_h)),
                };
                if let Some((extra_g_rows, extra_h)) = kept {
                    // 新しい G = 現在の G から消去変数の単一要素行を除いたもの + `extra_g_rows`。
                    // CsrRowBuilder に直接組み立てる。行が拒否された場合
                    // (列の重複) は行リストを明示的に作って構築し直す。
                    let (ng, nh) = {
                        // 新しい G の行数の上限 (容量確保用)。
                        let n_rows = g.nrows() + extra_g_rows.len();
                        let mut builder = crate::sparse::CsrRowBuilder::with_capacity(n, n_rows, 0);
                        let mut h_vec: Vec<f64> = Vec::with_capacity(n_rows);
                        // 全行がビルダーに受け付けられたか。
                        let mut ok = true;
                        let gr = g.as_ref();
                        let mut buf: Vec<(usize, f64)> = Vec::new();
                        for i in 0..gr.nrows() {
                            let cols = gr.col_indices_of_row_raw(i);
                            if cols.len() == 1 && eliminated_this_pass[cols[0]] {
                                continue;
                            }
                            buf.clear();
                            buf.extend(cols.iter().copied().zip(gr.values_of_row(i).iter().copied()));
                            ok = ok && builder.push_row(&buf);
                            h_vec.push(h[i]);
                        }
                        for row in &extra_g_rows {
                            ok = ok && builder.push_row(row);
                        }
                        h_vec.extend_from_slice(&extra_h);
                        if ok {
                            (builder.finish(), h_vec)
                        } else {
                            let (g0, h0) = (&g, &h);
                            let gr = g0.as_ref();
                            let mut g_rows: Vec<Vec<(usize, f64)>> = Vec::new();
                            let mut h_vec: Vec<f64> = Vec::new();
                            for i in 0..gr.nrows() {
                                let row: Vec<(usize, f64)> = csr_row_vec(g0, i);
                                if row.len() == 1 && eliminated_this_pass[row[0].0] {
                                    continue;
                                }
                                g_rows.push(row);
                                h_vec.push(h0[i]);
                            }
                            g_rows.extend(extra_g_rows.iter().cloned());
                            h_vec.extend_from_slice(&extra_h);
                            (csr_from_rows(&g_rows, n), h_vec)
                        }
                    };
                    g = ng;
                    h = nh;
                    g_split = false;
                }
                // doubleton と同じ理由で、消去変数の上下限を直ちに `[0, 0]` に固定する。
                for (j, &e) in eliminated_this_pass.iter().enumerate() {
                    if e {
                        lb[j] = 0.0;
                        ub[j] = 0.0;
                    }
                }
            }
            postsolve_log.extend(cs.substitutions.into_iter().map(PostsolveStep::Sub));

            // 内側ループの不動点判定。
            let inner_signature = (a.nrows(), g_nrows!());
            if inner_prev_signature == Some(inner_signature) {
                break;
            }
            inner_prev_signature = Some(inner_signature);

            // 更新した G を再び上下限と多変数行に分解し、次の内側パスに渡す
            // (代入で 1 変数に縮んだ行は上下限として取り込み、より厳しい方を採る)。
            // G が今回の再構築結果のままで多変数行も正準形なら、往復しても同一なので省略する。
            // 分解しても現在の値がそのまま返るだけか。
            let round_trip = g_split || g_is_rebuilt && cs_unchanged && cur_real_rows.iter().all(|r| r.len() != 1 && r.iter().all(|&(_, v)| v != 0.0) && r.windows(2).all(|w| w[0].0 < w[1].0));
            if lazy.is_some() {
                // 多変数の行はもう `cur_real_rows` にあり、境界は `lazy_bounds`
                for j in 0..n {
                    lb[j] = lb[j].max(lazy_bounds.0[j]);
                    ub[j] = ub[j].min(lazy_bounds.1[j]);
                }
                let _ = propagate::fix_crossed_bounds(&mut lb, &mut ub);
            } else if !round_trip {
                let (refreshed_lb, refreshed_ub, refreshed_real_rows, refreshed_real_rhs) = timed_step!("extract_bounds(inner)", propagate::extract_bounds(n, &g, &h));
                for j in 0..n {
                    lb[j] = lb[j].max(refreshed_lb[j]);
                    ub[j] = ub[j].min(refreshed_ub[j]);
                }
                // 許容誤差以内の交差は固定し、越えるものは後の矛盾の判定 (`bounds_inconsistent`) に任せる
                let _ = propagate::fix_crossed_bounds(&mut lb, &mut ub);
                cur_real_rows = refreshed_real_rows;
                cur_real_rhs = refreshed_real_rhs;
            }
        }

        debug_presolve_dump(round_idx, "inner", &lb, &ub);
        // 試作 `ENOMOTO_AGG_DUALFREE_INEQ` (既定では使わない): 双対で陰に自由な不等式行を等式に上げ、
        // 直後の集約がその行で陰に自由な列を代入できるようにする (HiGHS の集約の不等式の行の規則。[`dualfreeineq`])。
        if env_str!("ENOMOTO_AGG_DUALFREE_INEQ").is_some() && env_str!("ENOMOTO_DISABLE_AGGREGATOR").is_none() && !dbg_skip("dualfreeineq") {
            let mask = int_mask();
            let a_rows: Vec<Vec<(usize, f64)>> = csr_rows(&a);
            let up = timed_step!("dualfreeineq", dualfreeineq::find_dual_free_inequalities(n, &a_rows, &cur_real_rows, &cur_real_rhs, &c, &lb, &ub, mask.as_deref().map(|v| v.as_slice())));
            if env_str!("ENOMOTO_DEBUG_AGGREGATOR").is_some() {
                eprintln!("DEBUG_DUALFREE_INEQ: round={round_idx} promoted={}", up.len());
            }
            if !up.is_empty() {
                let mut a_rows = a_rows;
                let mut promoted = vec![false; cur_real_rows.len()];
                for &gi in &up {
                    promoted[gi] = true;
                    a_rows.push(cur_real_rows[gi].clone());
                    b.push(cur_real_rhs[gi]);
                }
                a = csr_from_rows(&a_rows, n);
                let mut i = 0;
                cur_real_rows.retain(|_| { i += 1; !promoted[i - 1] });
                let mut i = 0;
                cur_real_rhs.retain(|_| { i += 1; !promoted[i - 1] });
                set_g_from_split!("rebuild_g(dfi)");
            }
        }
        // 試作 `ENOMOTO_MIP_DUAL_TIGHT_INEQ` (既定では使わない): 双対の議論で不等式行を等式に上げる (整数列でも使える形、
        // [`dualtightineq`])。直後の集約がその等式で列を代入できる (neos859080 の `b_a + b_b ≤ 1` 40 本、analysis/hang_20261117/README.md)
        if env_str!("ENOMOTO_MIP_DUAL_TIGHT_INEQ").is_some_and(|v| v != "0") && env_str!("ENOMOTO_DISABLE_AGGREGATOR").is_none() && !dbg_skip("dualtightineq") {
            let mask = int_mask();
            let a_rows: Vec<Vec<(usize, f64)>> = csr_rows(&a);
            let up = timed_step!("dualtightineq", dualtightineq::find_dual_tight_inequalities(n, &a_rows, &cur_real_rows, &cur_real_rhs, &c, &lb, &ub, mask.as_deref().map(|v| v.as_slice())));
            if env_str!("ENOMOTO_DEBUG_AGGREGATOR").is_some() || env_str!("ENOMOTO_MIP_LOG").is_some() {
                eprintln!("PRESOLVE: dual tight inequalities: round={round_idx} promoted={}", up.len());
            }
            if !up.is_empty() {
                let mut a_rows = a_rows;
                let mut promoted = vec![false; cur_real_rows.len()];
                for &gi in &up {
                    promoted[gi] = true;
                    a_rows.push(cur_real_rows[gi].clone());
                    b.push(cur_real_rhs[gi]);
                }
                a = csr_from_rows(&a_rows, n);
                let mut i = 0;
                cur_real_rows.retain(|_| { i += 1; !promoted[i - 1] });
                let mut i = 0;
                cur_real_rhs.retain(|_| { i += 1; !promoted[i - 1] });
                set_g_from_split!("rebuild_g(dti)");
                // 上げた等式の多くは 2 項 (0-1 列の対) なので、止まっていた doubleton を次のラウンドでもう一度動かす
                doubleton_active = true;
                doubleton_empty_streak = 0;
            }
        }
        // 試作 `ENOMOTO_MIP_SPARSIFY` (既定では使わない): 等式の倍を足して行の非零を打ち消す ([`sparsify`]、台が含まれる等式だけ・
        // フィルインなしの保守的な形)。SCIP の前処理の sparsify を外すと neos859080 が当方で解けなくなる (analysis/hang_20261117/README.md)
        if env_str!("ENOMOTO_MIP_SPARSIFY").is_some_and(|v| v != "0") && !dbg_skip("sparsify") {
            let (gg, hh) = if g_split {
                propagate::rebuild_g_ref(n, &cur_real_rows, &cur_real_rhs, &lb, &ub)
            } else if let Some(z) = &lazy {
                z.materialize(n, &cur_real_rows, &cur_real_rhs)
            } else {
                (g.clone(), h.clone())
            };
            let sp = timed_step!("sparsify", sparsify::sparsify(n, &a, &b, &gg, &hh));
            if env_str!("ENOMOTO_DEBUG_AGGREGATOR").is_some() || env_str!("ENOMOTO_MIP_LOG").is_some() {
                eprintln!("PRESOLVE: sparsify: round={round_idx} rows changed={}", sp.n_rows_changed);
            }
            if sp.n_rows_changed > 0 {
                a = sp.a;
                b = sp.b;
                let (slb, sub, srows, srhs) = propagate::extract_bounds(n, &sp.g, &sp.h);
                for j in 0..n {
                    lb[j] = lb[j].max(slb[j]);
                    ub[j] = ub[j].min(sub[j]);
                }
                let _ = propagate::fix_crossed_bounds(&mut lb, &mut ub);
                cur_real_rows = srows;
                cur_real_rhs = srhs;
                set_g_from_split!("rebuild_g(sparsify)");
            }
        }
        bail_past_limit!(sc, a, b, c);
        // Aggregator (HiGHS の `HPresolve::aggregator`): 等式行から implied-free と
        // 分かる列を代入消去する (境界保存行は不要)。HiGHS と同様、高速な
        // singleton/doubleton ループの後に置く。
        // 実装の切り替え: `ENOMOTO_DISABLE_AGGREGATOR` で無効、`ENOMOTO_XROW_AGGREGATOR` で
        // 行横断版、`ENOMOTO_ROWLOCAL_AGGREGATOR` で旧行局所版、既定は v2。
        let agg = if env_str!("ENOMOTO_DISABLE_AGGREGATOR").is_some() {
            None
        } else if env_str!("ENOMOTO_XROW_AGGREGATOR").is_some() {
            Some(timed_step!("aggregator", aggregator::eliminate_implied_free_columns_xrow(n, &a, &b, &c, &lb, &ub, &cur_real_rows, &cur_real_rhs)))
        } else if env_str!("ENOMOTO_ROWLOCAL_AGGREGATOR").is_some() {
            // `None` = 何も消去されなかった (問題は不変)。
            timed_step!("aggregator", aggregator::eliminate_implied_free_columns_if_any(n, &a, &b, &c, &lb, &ub, &cur_real_rows, &cur_real_rhs))
        } else {
            // 既定の v2 実装。`None` = 候補なし (問題をコピーせずに判定)。
            // 作業 #10 (D): ピボット比は均衡化前の係数で判定する (`ENOMOTO_T_AGG_PIVOT_UNSCALED=0` で旧版)。
            let col_scale: &[f64] = if tunable!("ENOMOTO_T_AGG_PIVOT_UNSCALED", 1u8, u8) != 0 { &sc.d } else { &[] };
            timed_step!("aggregator", {
                aggregator::eliminate_implied_free_columns_v2(n, &a, &b, &c, &lb, &ub, &cur_real_rows, &cur_real_rhs, aggregator::AggOptions::from_env(), col_scale).map(|mut r| {
                    // 変わった行だけを置き換える
                    let mut real_rows = std::mem::take(&mut cur_real_rows);
                    r.apply_real_rows(&mut real_rows);
                    aggregator::AggregatorResult { a: r.a, b: r.b, c: r.c, substitutions: r.substitutions, real_rows, real_rhs: r.real_rhs }
                })
            })
        };
        if let Some(agg) = agg {
            if env_str!("ENOMOTO_DEBUG_AGGREGATOR").is_some() {
                eprintln!("DEBUG_AGGREGATOR: eliminated={}", agg.substitutions.len());
            }
            if !agg.substitutions.is_empty() {
                a = agg.a;
                b = agg.b;
                c = agg.c;
                for sub in &agg.substitutions {
                    lb[sub.var] = 0.0;
                    ub[sub.var] = 0.0;
                }
                postsolve_log.extend(agg.substitutions.into_iter().map(PostsolveStep::Sub));
                cur_real_rows = agg.real_rows;
                cur_real_rhs = agg.real_rhs;
                // 後段の重複削除と次ラウンドの伝播が今回の変更を見るよう G を再設定する。
                set_g_from_split!("rebuild_g(agg)");
            }
        }

        debug_presolve_dump(round_idx, "aggr", &lb, &ub);
        debug_presolve_witness(round_idx, "aggr", &sc.d, &a, &b, propagate::GView::Split { rows: &cur_real_rows, rhs: &cur_real_rhs, lb: &lb, ub: &ub }, &lb, &ub, &postsolve_log);
        bail_past_limit!(sc, a, b, c);
        // 平行列の併合 (`parallelcols`)。aggregator の直後に置く (HiGHS と同様)。
        // `PARALLELCOLS_STRIKES` 回連続で空振りすると以降停止する。
        // `ENOMOTO_DISABLE_PARALLELCOLS` で無効化。
        let pc = if parallelcols_active && env_str!("ENOMOTO_DISABLE_PARALLELCOLS").is_none() && !lossless() {
            // 内側の `None` = 実行したが併合なし (問題のコピーは作らない)。
            Some(timed_step!("parallelcols", parallelcols::merge_parallel_columns_if_any(n, &a, &cur_real_rows, &c, &lb, &ub)))
        } else {
            None
        };
        if let Some(pc) = pc {
            crate::mip::dyncount::inc_main(crate::mip::dyncount::PRE_PAR_RUNS);
            if env_str!("ENOMOTO_DEBUG_PARALLELCOLS").is_some() {
                eprintln!("DEBUG_PARALLELCOLS: eliminated={}", pc.as_ref().map_or(0, |pc| pc.substitutions.len()));
            }
            if let Some(pc) = pc {
                parallelcols_empty_streak = 0;
                a = pc.a;
                c = pc.c;
                lb = pc.lb;
                ub = pc.ub;
                for (i, row) in pc.changed_real_rows {
                    cur_real_rows[i] = row;
                }
                postsolve_log.extend(pc.substitutions.into_iter().map(PostsolveStep::ParallelCol));
                // aggregator と同じ理由で G を再設定する。
                set_g_from_split!("rebuild_g(pc)");
            } else {
                parallelcols_empty_streak += 1;
                if parallelcols_empty_streak >= tunable!("ENOMOTO_T_PARALLELCOLS_STRIKES", crate::noconst_pre::or(crate::noconst_pre::Np::PStk, usize::MAX, PARALLELCOLS_STRIKES), usize) {
                    crate::mip::dyncount::inc_main(crate::mip::dyncount::PRE_PAR_LATCH);
                    parallelcols_active = false;
                }
            }
        }

        debug_presolve_dump(round_idx, "parcols", &lb, &ub);
        // 不等式行の重複削除 (ハッシュによる O(nnz) の安価な処理) を毎ラウンド再実行する。
        // 代入で行が書き換わり、元は異なる 2 行が重複になることがあるため。
        if g_split || lazy.is_some() {
            if let Some(z) = lazy.as_mut() {
                z.reduce();
            }
            if let Some(keep) = timed_step!("reduce_inequalities(round)", redundancy::reduce_inequality_rows(&cur_real_rows, &cur_real_rhs)) {
                // `keep[i]` が真の行だけを残す。
                let mut k = keep.iter();
                cur_real_rows.retain(|_| *k.next().unwrap());
                let mut k = keep.iter();
                cur_real_rhs.retain(|_| *k.next().unwrap());
            }
        } else {
            let (rg, rh) = timed_step!("reduce_inequalities(round)", redundancy::reduce_inequalities(&g, &h, n));
            g = rg;
            h = rh;
        }

        // 構造 (A の行数, G の多変数行数, 固定列数, ログ長) が前ラウンドと同じなら、上下限の値の変化を無視して
        // 打ち切る (不動点モードでは既定で有効 `ROUND_STRUCT_STOP_FIXPOINT`、従来モードでは `ROUND_STRUCT_STOP`)。
        let struct_stop_default = if fixpoint_mode { ROUND_STRUCT_STOP_FIXPOINT } else { ROUND_STRUCT_STOP };
        let struct_stop = if tunable!("ENOMOTO_T_ROUND_STRUCT_STOP", struct_stop_default, usize) != 0 {
            let g_multi = if g_split || lazy.is_some() {
                cur_real_rows.len()
            } else {
                let gr = g.as_ref();
                (0..gr.nrows()).filter(|&i| gr.col_indices_of_row_raw(i).len() > 1).count()
            };
            let fixed = (0..n).filter(|&j| lb[j] == ub[j]).count();
            let st = (a.nrows(), g_multi, fixed, postsolve_log.len());
            let stop = prev_struct == Some(st);
            prev_struct = Some(st);
            stop
        } else {
            false
        };

        // 外側ループの不動点判定用の状態。分離形式なら次ラウンドへ `carry` で渡す。
        debug_presolve_dump(round_idx, "redund", &lb, &ub);
        debug_presolve_witness(round_idx, "redund", &sc.d, &a, &b, g_view!(), &lb, &ub, &postsolve_log);
        // このラウンドの伝播以外の段の作業量 (各段はほぼ非零数に比例する)。
        let g_nnz = match &lazy {
            Some(z) => cur_real_rows.iter().map(|r| r.len()).sum::<usize>() + z.singles(),
            None if g_split => cur_real_rows.iter().map(|r| r.len()).sum::<usize>(),
            None => g.compute_nnz(),
        };
        let round_nnz = a.compute_nnz() + g_nnz + n;
        work_used = work_used.saturating_add(round_nnz);
        if pm_on {
            if let Some((nz0, w0)) = pm_prev {
                let w = crate::ticks::weight(crate::ticks::PRE);
                crate::mip::premarg::record("reduce_round", (work_used - w0) as f64 * w, nz0 as f64 - round_nnz as f64);
            }
            pm_prev = Some((round_nnz, work_used));
        }
        if debug_rounds {
            let g_multi = if g_split || lazy.is_some() {
                cur_real_rows.len()
            } else {
                let gr = g.as_ref();
                (0..gr.nrows()).filter(|&i| gr.col_indices_of_row_raw(i).len() > 1).count()
            };
            let fixed = (0..n).filter(|&j| lb[j] == ub[j]).count();
            eprintln!(
                "PRESOLVE_ROUND {} a_rows={} g_multi={} fixed={} log={} prop_passes={} prop_conv={} eq_conv={:?} work={} budget={} t={:.1}ms",
                round_idx,
                a.nrows(),
                g_multi,
                fixed,
                postsolve_log.len(),
                dbg_prop_passes,
                dbg_prop_converged,
                dbg_eq_converged,
                work_used,
                work_budget,
                wall_t0.elapsed().as_secs_f64() * 1e3
            );
        }
        let g_rows = g_nrows!();
        let signature = if let Some(z) = &lazy {
            let (zlb, zub) = z.bounds();
            carry = Some((cur_real_rows, cur_real_rhs, zlb, zub));
            (a.nrows(), g_rows, lb, ub)
        } else {
            let signature = (a.nrows(), g_rows, lb.clone(), ub.clone());
            if g_split {
                carry = Some((cur_real_rows, cur_real_rhs, lb, ub));
            }
            signature
        };
        if struct_stop {
            stop_reason = "struct_stop";
            break;
        }
        // 相対 `FIXPOINT_RELTOL` 未満の上下限変化は進展とみなさない (巡回的な行構造で
        // 伝播が上下限を等比級数的に削り続けてもラウンドを使い切らないため。強化した
        // 上下限自体は保持する)。`ENOMOTO_FIXPOINT_EXACT` で厳密比較に戻す。
        let same = |p: &(usize, usize, Vec<f64>, Vec<f64>)| {
            if env_str!("ENOMOTO_FIXPOINT_EXACT").is_some() {
                return *p == signature;
            }
            let close = |x: &[f64], y: &[f64]| x.iter().zip(y).all(|(&u, &v)| u == v || (u - v).abs() <= tunable!("ENOMOTO_T_FIXPOINT_RELTOL", FIXPOINT_RELTOL, f64) * (1.0 + u.abs().max(v.abs())));
            p.0 == signature.0 && p.1 == signature.1 && close(&p.2, &signature.2) && close(&p.3, &signature.3)
        };
        // 診断 `ENOMOTO_MIP_DYNCOUNT`: 不動点の相対の許容 `FIXPOINT_RELTOL` が半分・2 倍・0 なら「進展なし」の判定が変わるか
        if let Some(p) = prev_signature.as_ref().filter(|_| crate::mip::dyncount_pre::on()) {
            let rt = tunable!("ENOMOTO_T_FIXPOINT_RELTOL", FIXPOINT_RELTOL, f64);
            let close = |x: &[f64], y: &[f64], r: f64| x.iter().zip(y).all(|(&u, &v)| u == v || (u - v).abs() <= r * (1.0 + u.abs().max(v.abs())));
            let at = |r: f64| p.0 == signature.0 && p.1 == signature.1 && close(&p.2, &signature.2, r) && close(&p.3, &signature.3, r);
            let b = at(rt);
            crate::mip::dyncount_pre::rec(crate::mip::dyncount_pre::K::FIXPOINT_RELTOL, b, at(0.5 * rt) != b, at(2.0 * rt) != b, at(0.0) != b);
            // 許容をほかの場所と同じ 1e-9 にした形
            crate::mip::dyncount_pre::rec(crate::mip::dyncount_pre::K::FIXPOINT_1E9, b, at(1e-9) != b, at(1e-6) != b, false);
        }
        if prev_signature.as_ref().is_some_and(same) {
            stop_reason = "fixpoint";
            break;
        }
        prev_signature = Some(signature);
    }

    if redeq_mode == 2 && a.nrows() > 0 {
        // 遅延した階数判定 (`REDEQ_MODE == 2`): 縮小済みの A に対して一次従属行を削除する。
        let (na, nb) = timed_step!("reduce_equalities(post)", redundancy::reduce_equalities(&a, &b, n));
        a = na;
        b = nb;
    }

    // 手間の単位 ([`crate::ticks`]): 前処理のラウンドの手間
    crate::ticks::add(crate::ticks::PRE, work_used as u64);
    bail_past_limit!(sc, a, b, c);
    // 最終の上下限伝播。
    let prop = timed_step!(
        "final propagate",
        match carry.take() {
            Some((rows, rhs, clb, cub)) => propagate::propagate_split(n, clb, cub, rows, rhs, pass_limit(prop_passes, work_used)),
            None => propagate::propagate_without_g_rebuild(n, &g, &h, pass_limit(prop_passes, work_used)),
        }
    );
    if profile {
        eprintln!("PROF_PRESOLVE total {:.3}ms", wall_t0.elapsed().as_secs_f64() * 1e3);
    }
    if debug_rounds {
        eprintln!(
            "PRESOLVE_ROUNDS_END rounds={} reason={} final_prop_passes={} final_prop_conv={} t={:.1}ms",
            rounds_done,
            stop_reason,
            prop.passes_used,
            prop.converged,
            wall_t0.elapsed().as_secs_f64() * 1e3
        );
    }
    if prop.infeasible {
        return ExtendedPresolveResult {
            scaling: sc,
            a,
            b,
            lb: prop.lb,
            ub: prop.ub,
            real_rows: prop.real_rows,
            real_rhs: prop.real_rhs,
            c,
            infeasible: true,
            unbounded: false,
            postsolve_log,
        };
    }

    // 消去した変数の上下限を `[0, 0]` に固定する (値は後処理で代入式から復元する)。
    // これをしないと G/h を読む呼び出し側や freevar に、自由度を持つ幽霊列として見える。
    let mut lb = prop.lb;
    let mut ub = prop.ub;
    for step in &postsolve_log {
        if let PostsolveStep::Sub(sub) = step {
            lb[sub.var] = 0.0;
            ub[sub.var] = 0.0;
        }
    }

    // 一般の自由変数消去 (`freevar`)。出現回数に制限なし。
    // 上の固定の後に実行すること (消去済み列を新しい自由変数と誤認しないため)。
    // freevar を実行しない場合の、入力をそのまま返す結果。
    let unchanged = |a, b, c, mut real_rows: Vec<Vec<(usize, f64)>>, real_rhs| {
        // 行は最後まで持つので、書き換えの間に残った余白を返す
        real_rows.iter_mut().for_each(Vec::shrink_to_fit);
        freevar::FreeVarResult { a, b, c, substitutions: Vec::new(), fixed: Vec::new(), unbounded: false, real_rows, real_rhs }
    };
    let free = if env_str!("ENOMOTO_DISABLE_FREEVAR").is_some() || !freevar::any_free(n, &lb, &ub) {
        // 行列も行も写さずに移す (大きな問題では行だけで 0.1〜0.3 GB)
        unchanged(a, b, c, prop.real_rows, prop.real_rhs)
    } else {
        let free = timed_step!("freevar", freevar::eliminate_free_variables(n, &a, &b, &c, &lb, &ub, &prop.real_rows, &prop.real_rhs));
        // freevar の「非有界」は改善方向の存在しか示さず、実行可能性は確認していない。
        // 実行不能と非有界を区別する必要がある呼び出し側では判定を採用せず、この段を飛ばす。
        if free.unbounded && !allow_unbounded_verdict { unchanged(a, b, c, prop.real_rows, prop.real_rhs) } else { free }
    };
    if env_str!("ENOMOTO_DEBUG_FREEVAR").is_some() {
        eprintln!("DEBUG_FREEVAR: eliminated={} fixed={} unbounded={}", free.substitutions.len(), free.fixed.len(), free.unbounded);
    }
    if free.unbounded {
        return extended_unbounded(sc, free.a, free.b, free.c, n);
    }
    a = free.a;
    b = free.b;
    c = free.c;
    for &(j, v) in &free.fixed {
        lb[j] = v;
        ub[j] = v;
    }
    postsolve_log.extend(free.substitutions.into_iter().map(PostsolveStep::Sub));
    // freevar が新たに消去した列も `[0, 0]` に固定する。
    for step in &postsolve_log {
        if let PostsolveStep::Sub(sub) = step {
            lb[sub.var] = 0.0;
            ub[sub.var] = 0.0;
        }
    }

    // 結果の境界に交差を残さない (許容誤差以内なら固定、越えれば実行不能)
    if propagate::fix_crossed_bounds(&mut lb, &mut ub) {
        return extended_infeasible(sc, a, b, c, n);
    }

    // `ENOMOTO_PRESOLVE_LOOSE_IMPLIED` (試作、既定では使わない。LP のみ): 前処理が締めた列の境界のうち、残った行と
    // ほかの列の境界から導ける (冗長な) ものを元の境界に戻して単体法に渡す ([`loosen_implied_bounds`])
    if int_mask().is_none() && env_str!("ENOMOTO_PRESOLVE_LOOSE_IMPLIED").is_some() {
        let (k, tried) = loosen_implied_bounds(&mut lb, &mut ub, &orig_lb, &orig_ub, &a, &b, &free.real_rows, &free.real_rhs, env_str!("ENOMOTO_PRESOLVE_LOOSE_IMPLIED") == Some("clp"));
        if env_str!("ENOMOTO_DEBUG_LOOSE_IMPLIED").is_some() {
            eprintln!("DEBUG_LOOSE_IMPLIED: loosened {k} of {tried} tightened bounds");
        }
    }

    debug_presolve_dump(usize::MAX, "final", &lb, &ub);
    if env_str!("ENOMOTO_DEBUG_PRESOLVE_HASH").is_some() {
        let (g, h) = propagate::rebuild_g_ref(n, &free.real_rows, &free.real_rhs, &lb, &ub);
        // 等式行の非零数・多変数の不等式行の本数と非零数 (前処理後の問題の形の比較用)。
        let nnz_eq = a.compute_nnz();
        let (n_multi, nnz_multi) = free.real_rows.iter().filter(|r| r.len() > 1).fold((0usize, 0usize), |(k, z), r| (k + 1, z + r.len()));
        eprintln!("PRESOLVE_HASH {:016x} m_eq={} m_le={} post={} nnz_eq={nnz_eq} multi_le={n_multi} nnz_multi_le={nnz_multi}", presolve_output_hash(&a, &b, &g, &h, &c, &lb, &ub), a.nrows(), g.nrows(), postsolve_log.len());
    }

    ExtendedPresolveResult {
        scaling: sc,
        a,
        b,
        lb,
        ub,
        real_rows: free.real_rows,
        real_rhs: free.real_rhs,
        c,
        infeasible: false,
        unbounded: false,
        postsolve_log,
    }
}

/// `ENOMOTO_PRESOLVE_LOOSE_IMPLIED` (試作、LP のみ): 前処理で元の境界 (`orig_lb`/`orig_ub`、伝播の前) より締まった列の境界の
/// うち、残った行 (等式 `a x = b` と多変数の不等式 `rows x <= rhs`) とほかの列の今の境界から導けるものを緩める。
/// `(緩めた本数, 調べた本数)` を返す。
///
/// CLP の `ClpSimplex::tightenPrimalBounds` (ClpSimplex.cpp 5568-5630) は含意境界で締めた後、元の境界が無限で締めた値も
/// 大きい (1e10 超) ものは無限に戻し、ほかも 0.1 だけ (元の境界を越えない範囲で) 緩めて単体法に渡す。含意境界をそのまま
/// 箱制約にすると、退化と幅の狭い箱で単体法が進みにくい (improvement_history の「(D) 含意境界と元の箱制約を分ける」)。
///
/// 正しさ: 前処理は締めた境界を使って行を消し (冗長行・強制行)、消去した列の境界を残った列に移す (doubleton など) ので、
/// 締めた境界をそのまま元に戻すと実行可能領域が広がりうる。ここでは各境界を、今の行と今の境界 (それまでに緩めたものを含む)
/// から導けるとき (許容誤差 `1e-9 (1 + |境界|)` 以内) だけ緩める。導ける境界は冗長なので、外しても実行可能領域は変わらない
/// (1 本ずつ順に、緩めた後の境界で判定するので、互いを根拠にする 2 本を両方外すことはない)。固定された列 (`lb == ub`) は
/// 触らない。緩める先は、既定では元の境界 (元が無限なら無限)。`clp` なら CLP の形 (元が無限で締めた値の絶対値が 1e10 を
/// 超えるなら無限、それ以外は 0.1 だけ元の境界の方へ)。手間は非零数の 20 倍 + 列数までで打ち切る (残りは締めたまま)。
#[allow(clippy::too_many_arguments)]
fn loosen_implied_bounds(lb: &mut [f64], ub: &mut [f64], orig_lb: &[f64], orig_ub: &[f64], a: &FaerCsr, b: &[f64], rows: &[Vec<(usize, f64)>], rhs: &[f64], clp: bool) -> (usize, usize) {
    let n = lb.len();
    let m_a = a.nrows();
    // 行の番号: 0..m_a は等式、m_a.. は不等式
    let a_rows: Vec<Vec<(usize, f64)>> = (0..m_a).map(|i| crate::sparse::csr_row_iter(a, i).filter(|&(_, v)| v != 0.0).collect()).collect();
    let mut col_rows: Vec<Vec<(u32, f64)>> = vec![Vec::new(); n];
    for (i, r) in a_rows.iter().chain(rows.iter()).enumerate() {
        for &(j, v) in r {
            if v != 0.0 {
                col_rows[j].push((i as u32, v));
            }
        }
    }
    let nnz: usize = col_rows.iter().map(|c| c.len()).sum();
    let budget = 20 * nnz + n;
    let mut work = 0usize;
    let (mut loosened, mut tried) = (0usize, 0usize);
    // 行 `i` の列 `j` 以外の項の (最小, 最大) 活動 (無限の項があればその側は無限)
    let others = |i: usize, j: usize, lb: &[f64], ub: &[f64], work: &mut usize| -> (f64, f64) {
        let r = if i < m_a { &a_rows[i] } else { &rows[i - m_a] };
        *work += r.len();
        let (mut lo, mut hi) = (0.0f64, 0.0f64);
        for &(k, v) in r {
            if k == j {
                continue;
            }
            let (p, q) = if v > 0.0 { (v * lb[k], v * ub[k]) } else { (v * ub[k], v * lb[k]) };
            lo += p;
            hi += q;
        }
        (if lo.is_nan() { f64::NEG_INFINITY } else { lo }, if hi.is_nan() { f64::INFINITY } else { hi })
    };
    for j in 0..n {
        if work > budget {
            break;
        }
        if !(lb[j] < ub[j]) {
            continue;
        }
        for upper in [false, true] {
            let cur = if upper { ub[j] } else { lb[j] };
            let orig = if upper { orig_ub[j] } else { orig_lb[j] };
            if !(if upper { cur < orig } else { cur > orig }) || !cur.is_finite() {
                continue;
            }
            tried += 1;
            let tol = 1e-9 * (1.0 + cur.abs());
            let mut implied = false;
            for &(i, v) in &col_rows[j] {
                let i = i as usize;
                let (lo, hi) = others(i, j, lb, ub, &mut work);
                // 等式なら両側、不等式 (`<=`) なら片側: v x_j <= rhs - lo、(等式なら) v x_j >= rhs - hi
                let r = if i < m_a { b[i] } else { rhs[i - m_a] };
                let from_le = (r - lo) / v; // v > 0 なら上限、v < 0 なら下限
                let from_ge = if i < m_a { (r - hi) / v } else { f64::NAN }; // v > 0 なら下限、v < 0 なら上限
                let derived = if upper == (v > 0.0) { from_le } else { from_ge };
                if derived.is_finite() && (if upper { derived <= cur + tol } else { derived >= cur - tol }) {
                    implied = true;
                    break;
                }
            }
            if !implied {
                continue;
            }
            let v = if !clp {
                orig
            } else if !orig.is_finite() && cur.abs() > 1e10 {
                orig
            } else if upper {
                (cur + 0.1).min(orig)
            } else {
                (cur - 0.1).max(orig)
            };
            if upper {
                ub[j] = v;
            } else {
                lb[j] = v;
            }
            loosened += 1;
        }
    }
    (loosened, tried)
}

/// 縮小後の問題のビットパターンに対する FNV-1a ハッシュ (`ENOMOTO_DEBUG_PRESOLVE_HASH`)。
/// 2 つのビルドで同じ値が出れば、ソルバーへの入力はビット単位で同一。
fn presolve_output_hash(a: &FaerCsr, b: &[f64], g: &FaerCsr, h: &[f64], c: &[f64], lb: &[f64], ub: &[f64]) -> u64 {
    let mut hash: u64 = 0xcbf2_9ce4_8422_2325;
    // 64 ビット値をリトルエンディアンの 8 バイトとしてハッシュに取り込む。
    let mut eat = |x: u64| {
        for byte in x.to_le_bytes() {
            hash ^= byte as u64;
            hash = hash.wrapping_mul(0x0000_0100_0000_01b3);
        }
    };
    for m in [a, g] {
        let r = m.as_ref();
        eat(r.nrows() as u64);
        eat(r.ncols() as u64);
        for i in 0..r.nrows() {
            let cols = r.col_indices_of_row_raw(i);
            eat(cols.len() as u64);
            for (&j, &v) in cols.iter().zip(r.values_of_row(i)) {
                eat(j as u64);
                eat(v.to_bits());
            }
        }
    }
    for v in [b, h, c, lb, ub] {
        eat(v.len() as u64);
        for &x in v {
            eat(x.to_bits());
        }
    }
    hash
}

#[cfg(test)]
mod tests {
    use super::*;

    /// [`PostsolveStep::cols`] が、後処理の 1 段が値を書く列をすべて含む (再スタートの持ち越しの写し `carry::rebase` は、これに出ない列の値が
    /// 尺度 d の掛け算だけで戻ると仮定する)。どの段も、`cols` に出ない列の値を変えない
    #[test]
    fn postsolve_step_cols_cover_written_columns() {
        let steps = vec![
            PostsolveStep::Sub(colsingleton::Substitution::new(1, vec![(0, 2.0), (3, -1.0)], 5.0, 4.0)),
            PostsolveStep::ParallelCol(parallelcols::Substitution { var: 2, kept: 4, s: 3.0, var_lb: 0.0, var_ub: 2.0, kept_lb: -1.0 }),
            PostsolveStep::Forcing(forcingcol::ForcingCol { var: 5, lb: 0.0, ub: f64::INFINITY, rows: vec![(vec![(0, 1.0), (3, 1.0)], 4.0, -1.0)], int: false }),
            PostsolveStep::Slack(slackcol::SlackCol { var: 6, lb: 0.0, ub: 3.0, rows: vec![(vec![(0, 1.0)], 2.0, 1.0)] }),
        ];
        for st in &steps {
            let x0 = vec![0.5, 1.5, 0.25, 2.0, 3.0, 0.75, 1.25];
            let mut x = x0.clone();
            st.apply(&mut x);
            let c = st.cols();
            for j in 0..x.len() {
                if !c.contains(&j) {
                    assert_eq!(x[j], x0[j], "列 {j} は cols に出ないのに値が変わった");
                }
            }
        }
    }

    /// 整数最適化の前処理の入口 ([`run_extended_mip`]) が、余裕の残る行を強制行とみなして実行可能な問題を実行不能と
    /// しない (h80x6320d の再スタート 2 の問題と同じ形、`analysis/presolve_infeasible_20261101.md`)。
    /// 列: x0, x1 (連続、[0, 384])、y (整数、0 に固定)、z0, z1 (整数、[0, 1])。
    /// 行: `x0 + x1 - 384 y <= 2e-9` (カットの右辺を少し緩めた行)、`-0.1 x0 + z0 <= 0`、`-0.1 x1 + z1 <= 0`、`z0 + z1 + x0 + x1 >= 0`。
    /// 最適解は x = z = 0 (目的 0)。
    #[test]
    fn mip_presolve_keeps_feasible_problem_with_slack_rows() {
        let n = 5;
        let lb = vec![0.0, 0.0, 0.0, 0.0, 0.0];
        let ub = vec![384.0, 384.0, 0.0, 1.0, 1.0];
        let rows = vec![
            vec![(0, 1.0), (1, 1.0), (2, -384.0)],
            vec![(0, -0.1), (3, 1.0)],
            vec![(1, -0.1), (4, 1.0)],
            vec![(0, 1.0), (1, 1.0), (3, 1.0), (4, 1.0)],
        ];
        let row_lo = vec![f64::NEG_INFINITY, f64::NEG_INFINITY, f64::NEG_INFINITY, 0.0];
        let row_up = vec![2e-9, 0.0, 0.0, f64::INFINITY];
        let (a, b, g, h) = build_a_g_from_ranged_rows(&lb, &ub, &rows, &row_lo, &row_up).unwrap();
        let c = vec![2.8, 2.8, 70.0, -1.0, -1.0];
        let is_int = vec![false, false, true, true, true];
        let pre = run_extended_mip(n, &a, &b, &g, &h, &c, &is_int, 10, 5, 5);
        assert!(!pre.infeasible);
        assert!(!pre.unbounded);
        // 解 x = z = 0 は前処理後の境界の中にある (消去した列は後処理で決まるので見ない)
        let mut elim = vec![false; n];
        for st in &pre.postsolve_log {
            match st {
                PostsolveStep::Sub(s) => elim[s.var] = true,
                PostsolveStep::Forcing(f) => elim[f.var] = true,
                PostsolveStep::Slack(s) => elim[s.var] = true,
                PostsolveStep::ParallelCol(_) => {}
            }
        }
        for j in 0..n {
            if !elim[j] {
                assert!(pre.lb[j] <= 0.0 && 0.0 <= pre.ub[j], "col {j}: [{}, {}]", pre.lb[j], pre.ub[j]);
            }
        }
    }
}

/// 診断 `ENOMOTO_DEBUG_PRESOLVE_WITNESS` の値。`@ファイル` ならファイルの中身 (環境変数 1 つは 128 KB までで、列の多い問題の点が渡せない)
fn witness_text() -> Option<&'static str> {
    static T: std::sync::OnceLock<Option<String>> = std::sync::OnceLock::new();
    let w = env_str!("ENOMOTO_DEBUG_PRESOLVE_WITNESS")?;
    T.get_or_init(|| match w.strip_prefix('@') {
        Some(f) => std::fs::read_to_string(f).ok().map(|s| s.trim().to_string()),
        None => Some(w.to_string()),
    })
    .as_deref()
}

/// 診断 `ENOMOTO_DEBUG_PRESOLVE_WITNESS=x_0,x_1,…` (元の座標の実行可能点。振る舞いは変えない、analysis/widecoef_20261224): 前処理の各段の後の
/// 行と境界を、その点がどれだけ破るかを stderr に出す (偽の実行不能がどの段で生まれるかを決める)。消去した列は行に出ないので、点の残りの列だけで測れる
/// (平行列の併合の後は列の意味が変わるので当てにならない)
#[allow(clippy::too_many_arguments)]
fn debug_presolve_witness(round: usize, label: &str, d: &[f64], a: &FaerCsr, b: &[f64], g: propagate::GView, lb: &[f64], ub: &[f64], log: &[PostsolveStep]) {
    let Some(w) = witness_text() else { return };
    let x: Vec<f64> = w.split(',').zip(d).map(|(v, d)| v.parse::<f64>().unwrap_or(0.0) / d).collect();
    if x.len() != lb.len() {
        return;
    }
    let mut gone = vec![false; x.len()];
    for s in log {
        match s {
            PostsolveStep::Sub(s) => gone[s.var] = true,
            PostsolveStep::Slack(s) => gone[s.var] = true,
            PostsolveStep::Forcing(s) => gone[s.var] = true,
            PostsolveStep::ParallelCol(_) => return,
        }
    }
    let (mut row, mut bnd) = ((0.0f64, String::new()), (0.0f64, String::new()));
    let mut see = |kind: &str, r: &[(usize, f64)], rhs: f64, eq: bool| {
        let act: f64 = r.iter().map(|&(j, v)| v * x[j]).sum();
        let viol = if eq { (act - rhs).abs() } else { act - rhs };
        // `ENOMOTO_DEBUG_PRESOLVE_WITNESS_ALL`: 1e-9 を越えて破れる行を全部、誤差の表 ([`rowerr`]) の値と並べて出す
        if viol > 1e-9 && env_str!("ENOMOTO_DEBUG_PRESOLVE_WITNESS_ALL").is_some() {
            let err = rowerr::get(r.iter().copied());
            eprintln!("WITROW {round} {label}: {kind} viol {viol:.2e} table {err:.2e} {r:?} rhs {rhs:e}");
        }
        if viol > row.0 && r.len() > 1 {
            row = (viol, format!("{kind} {:?} rhs {rhs:e} act {act:e}", r));
        }
    };
    for i in 0..a.nrows() {
        see("eq", &csr_row_vec(a, i), b[i], true);
    }
    match g {
        propagate::GView::Split { rows, rhs, .. } => rows.iter().zip(rhs).for_each(|(r, &h)| see("le", r, h, false)),
        propagate::GView::Mat { g, h } => (0..g.nrows()).for_each(|i| see("le", &csr_row_vec(g, i), h[i], false)),
    }
    for j in (0..x.len()).filter(|&j| !gone[j]) {
        let v = (lb[j] - x[j]).max(x[j] - ub[j]);
        if v > bnd.0 {
            bnd = (v, format!("x{j} = {:e} not in [{:e}, {:e}]", x[j], lb[j], ub[j]));
        }
    }
    eprintln!("WITNESS {round} {label}: row {:.2e} bound {:.2e} | {} | {}", row.0, bnd.0, row.1, bnd.1);
}

/// 診断 `ENOMOTO_DEBUG_PRESOLVE_WITNESS` の点 (長さが `n` のときだけ。前処理の LCG の衝突解析の確かめ `Domain::dbg_sol` に渡す)
pub(crate) fn debug_witness_point(n: usize) -> Option<Vec<f64>> {
    let x: Vec<f64> = witness_text()?.split(',').map(|v| v.parse::<f64>().unwrap_or(0.0)).collect();
    (x.len() == n).then_some(x)
}

/// 診断 `ENOMOTO_DEBUG_PRESOLVE_WITNESS` の MIP の側 (尺度なしの問題): 今の行に出てくる列の境界と、行の破れの最大を出す
pub(crate) fn debug_mip_witness(label: &str, p: &crate::mip::problem::MipProblem) {
    let Some(w) = witness_text() else { return };
    let x: Vec<f64> = w.split(',').map(|v| v.parse::<f64>().unwrap_or(0.0)).collect();
    if x.len() != p.n {
        return;
    }
    let (mut row, mut bnd) = ((0.0f64, String::new()), (0.0f64, String::new()));
    for (i, r) in p.rows.iter().enumerate() {
        let act: f64 = r.iter().map(|&(j, v)| v * x[j]).sum();
        let v = (p.row_lo[i] - act).max(act - p.row_up[i]);
        if v > row.0 {
            row = (v, format!("{r:?} in [{:e}, {:e}] act {act:e}", p.row_lo[i], p.row_up[i]));
        }
        for &(j, _) in r {
            let v = (p.col_lo[j] - x[j]).max(x[j] - p.col_up[j]);
            if v > bnd.0 {
                bnd = (v, format!("x{j} = {:e} not in [{:e}, {:e}] int {}", x[j], p.col_lo[j], p.col_up[j], p.is_int[j]));
            }
        }
    }
    eprintln!("WITNESS mip {label}: row {:.2e} bound {:.2e} | {} | {}", row.0, bnd.0, row.1, bnd.1);
}

/// 診断 `ENOMOTO_DEBUG_PRESOLVE_DUMP=ファイル` (振る舞いは変えない。analysis/robust2_20261114.md): 前処理の外側ラウンドの各段の後の
/// 列の境界を 1 行ずつファイルに足す (並べ替えた問題どうしで、どの段から結果が分かれるかを突き合わせる)
pub(crate) fn debug_presolve_dump(round: usize, label: &str, lb: &[f64], ub: &[f64]) {
    let Some(path) = env_str!("ENOMOTO_DEBUG_PRESOLVE_DUMP") else { return };
    use std::io::Write;
    let Ok(mut f) = std::fs::OpenOptions::new().create(true).append(true).open(path) else { return };
    let mut line = format!("{round}\t{label}\t");
    for j in 0..lb.len() {
        line.push_str(&format!("{:e},{:e};", lb[j], ub[j]));
    }
    let _ = writeln!(f, "{line}");
}
