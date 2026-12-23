//! 診断 `ENOMOTO_MIP_DYNCOUNT=1` の、前処理・根の段・解探しの値の分 (analysis/dynparam_20261223/sweep_pre.md)。
//! 決め打ちの上限・閾値ごとに [判定した回, 当たった回, 半分の値なら判断が変わる回, 2 倍なら変わる回, 上限を外すと変わる回] を数え、
//! `solve_mip` の終わりに 1 行 (`DYNPRE {...}`) 出す。主の求解とサブ MIP のスレッドは分けて数える (鍵の `m`・`s`)。
//! 数えるのは原子変数の足し算だけで、道筋・手間の時計は変えない。切なら何もしない。

pub(crate) use super::dyncount::on;
use std::sync::atomic::{AtomicU64, Ordering::Relaxed};

macro_rules! keys {
    ($($k:ident),* $(,)?) => {
        /// 数える値 (名前は環境変数の名の要の部分)
        #[allow(non_camel_case_types, clippy::upper_case_acronyms)]
        #[derive(Clone, Copy)]
        pub(crate) enum K { $($k),* }
        const NAMES: &[&str] = &[$(stringify!($k)),*];
    };
}

keys! {
    // 前処理
    CLQ_ROW_LITS, CLQ_ROW_EDGES, CLIQUE_EXTEND_MAX, LIFTSPP_ROWLEN, LIFTSPP_GROW, HNFPRE_WORK, HNFPRE_SECS,
    PROBE_EARLY_CANDS, PROBE_EARLY_FRAC, DOMCOL_PAIRS, DOMCOL_PRED, DOMCOL_REV, PROBE_EQUIV_ROUNDS,
    PROBE_PASSES, PROBE_PASS_FRAC, PROBE_WORK_SUB, PRESOLVE_WORK_PROBE_SUB, PROBE_TIME_SUB, FOLD_MAX_RATIO,
    LARGE_PRESOLVE_ROWS, FIXPOINT_RELTOL, FIXPOINT_RELTOL_PRR, MAX_FILLIN, PARALLEL_KEPT_TRIES, DENSE_DENSITY,
    FORCEQ_MAXLEN, ENUM_ADAPT_ROWS, ENUM_ADAPT_MID, ORBPP_MIN_ROWS, ORBPP_MIN_COLS, REPROBE_ROUNDS, REPROBE_WORK,
    ORBGRP_MAXS, ORBGRP_MEM, G5SEQ_C, FEAS_FJ_EARLY, COMP_SYM_TIME, WC_LOCKFILL,
    // 根の段
    S3GAP, SCIP_HEUR_GAP, RENS_MORE_GAP, RENS_MORE_MULT, OBJP_RR_ROUNDS, OBJP_RR_TIME, OBJP_RR_GAP,
    GAP1_TIME, GAP1_ITERMULT, GAP1_ROUNDS, TREE_RR_BUDGET, FJ_POOR_GAP, ROBUST_FJ, ROBUST_FJ_MIN,
    // 解探し
    SUBMIP_NODES_ROOT, SUBMIP_NODES_TREE, OUTCOME_MIN_NODES, RENS_OLD_FILL, NOINC_RENS_LOW, RINS_FILL_MIN,
    SUBFIX_ITERS, SUBFIX_NBACK, SUBFIX_LOW, SUBFIX_TRIES, SUBFIX_RETRY_MIN, RRC_RATE, RRC_LURK,
    IPM_TIME, IPM_LPGATE, IPM_ALPHAS, SHIFTPROP_BT, RR_TRIES, RR_TRIES_OBJP, LS_TIME, LS_STEPS,
    TWOOPT_CANDS, TWOOPT_PASSES, WC_TWOOPT, WC_ROUND, WC_ROUND_OBJP, WC_FIX, WC_CAPFIX, WC_RRC, WC_SHIFTPROP, WC_VB01,
    OUTCOME_LOST, TREE_RR_COST, FIXPOINT_1E9,
    // 成果の数え ([`raw`]、sweep_pre2.md): [呼び出し, 成功, 手間 (マイクロ秒相当), 値ごとの数, 手間の最大]。_N は暫定解がないとき、_I はあるとき
    RRC_RES, SHIFTPROP_RES, SHIFTPROP_FILL, LOCKS_N, LOCKS_I, CLIQUE_N, CLIQUE_I, VBOUNDS_N, VBOUNDS_I,
    FJ_TOTAL, FJ_SINCE, PRE1T_FJ, LOCALMIP_RESTART, ALNS_CALLS10, ALNS_CALLS100,
}

const N: usize = NAMES.len();
/// [主・サブ MIP][値][判定, 当たり, 半分, 2 倍, 外す]
static C: [[[AtomicU64; 5]; N]; 2] = [const { [const { [const { AtomicU64::new(0) }; 5] }; N] }; 2];

/// 判定 1 回を記録する (切なら何もしない)
#[inline]
pub(crate) fn rec(k: K, hit: bool, half: bool, dbl: bool, ext: bool) {
    if !on() {
        return;
    }
    let sub = super::solver::in_submip_thread() || super::PRESOLVE_IN_SUBMIP.with(|f| f.get());
    let c = &C[sub as usize][k as usize];
    c[0].fetch_add(1, Relaxed);
    for (i, b) in [hit, half, dbl, ext].into_iter().enumerate() {
        if b {
            c[i + 1].fetch_add(1, Relaxed);
        }
    }
}

/// 閾値 `t` の門 (`x >= t` を当たりとする)。外した形は、いつも当たらない側 (門が通さない・止めない) と見る
#[inline]
pub(crate) fn gate(k: K, x: f64, t: f64) {
    if on() {
        let hit = x >= t;
        rec(k, hit, (x >= 0.5 * t) != hit, (x >= 2.0 * t) != hit, hit);
    }
}

/// 使った量 `used` が上限 `cap` で止まる値。止まった回は 2 倍・外す形で変わり、半分以上使った回は半分で変わる
#[inline]
pub(crate) fn cap(k: K, used: f64, cap: f64) {
    if on() {
        let hit = used >= cap;
        rec(k, hit, used >= 0.5 * cap, hit, hit);
    }
}

/// 数の足し込み (判定でないもの、`TREE_RR_COST`): 呼び出し 1 回と `v` の 3 つの数を足し、最後の欄は `m` の最大にする
pub(crate) fn raw(k: K, v: [u64; 3], m: u64) {
    if on() {
        let c = &C[super::solver::in_submip_thread() as usize][k as usize];
        c[0].fetch_add(1, Relaxed);
        for (i, x) in v.into_iter().enumerate() {
            c[i + 1].fetch_add(x, Relaxed);
        }
        c[4].fetch_max(m, Relaxed);
    }
}

/// 解探し 1 回の成果を [`raw`] で数える (`tk` は始めの手間、`extra` は値ごとの数)
pub(crate) fn res(k: K, found: bool, tk: f64, extra: u64) {
    if on() {
        let us = ((crate::ticks::total() as f64 - tk) * 1e-3) as u64;
        raw(k, [found as u64, us, extra], us);
    }
}

/// `solve_mip` の終わりの 1 行 (切なら None)。判定が 0 回の値は出さない。出した後は 0 に戻す
pub(crate) fn line() -> Option<String> {
    if !on() {
        return None;
    }
    let mut body = Vec::new();
    for (side, t) in ["m", "s"].iter().zip(C.iter()) {
        for (n, c) in NAMES.iter().zip(t.iter()) {
            let v: Vec<u64> = c.iter().map(|a| a.swap(0, Relaxed)).collect();
            if v[0] > 0 {
                body.push(format!("\"{side}:{n}\":{v:?}"));
            }
        }
    }
    Some(format!("DYNPRE {{{}}}", body.join(",")))
}
