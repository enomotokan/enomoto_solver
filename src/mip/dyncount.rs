//! 診断 `ENOMOTO_MIP_DYNCOUNT=1` (既定は切、analysis/dynparam_20261223 の段 2 (a)): 決め打ちの上限・閾値に当たって判断が変わった回数を数え、
//! `solve_mip` の終わりに 1 行 (`DYNCOUNT {...}`) 出す。道筋・手間の時計は変えない (数えるのは全スレッドで共有の原子変数の足し算だけ)。
//! 主の木だけ数える (サブ MIP の中は数えない)。

use std::sync::atomic::{AtomicU64, Ordering::Relaxed};

/// 数える物の名前 (出力の鍵。並びは [`C`] の添字)
const NAMES: [&str; 36] = [
    // 木の中の分離 (`ENOMOTO_T_MIP_TREE_SEP_RATE`): 効いた割合が閾値以上で分離 / 閾値未満で試しの分離 / 閾値未満で分離しない / 時間の予算で止めた
    "tsep_pass", "tsep_probe", "tsep_skip", "tsep_budget_stop",
    // 強分枝の止まり方 (1 ノードの強分枝の候補の繰り返しを止めた理由): 信頼できる候補に来た / `SB_MAXCAND` / `SB_LOOKAHEAD` / 予算 (`SB_QUOT`) / その他 (時間・強分枝なし)
    "sb_stop_reliable", "sb_stop_maxcand", "sb_stop_lookahead", "sb_stop_budget", "sb_stop_other",
    // 強分枝の子の LP (逐次): 解いた数 / 反復の上限 (`SB_ITERMULT`・10〜500) で止まった数
    "sb_child", "sb_child_iterlim",
    // HiGHS 式の衝突解析: 手間の割合 (`CONFLICT_TIME_FRAC`) で休んだ / 解析した
    "conf_rest", "conf_run",
    // ノードの LP: 解いた数 / 手間の上限 (平均の 50 倍・最低 0.5e9) で止まった数
    "nodelp", "nodelp_cap",
    // 根のカットのラウンド: ラウンドの数 / 候補 (強制のものを含む) が本数の上限 (`ROOT_MAX_CUTS` など) を超えたラウンドの数
    "rootcut_round", "rootcut_over_max",
    // queue.md の候補の当たり方 (2026-12-23、FVQq。どれも「判定した回」と「上限・閾値に当たった回」の組。サブ MIP のスレッドは数えない):
    // 連続列の締めで `S3PROP_CONT_FRAC` (幅の 0.3) 未満として捨てた / 締めになる提案の数 (有限の幅のもの)
    "s3prop_cont_judged", "s3prop_cont_rejected",
    // 定義域の伝播 1 回の非零の上限 (`DOMAIN_PROP_WORK_MULT` × (行 + 列) + 100000): 伝播の呼び出し / 上限で打ち切った
    "prop_calls", "prop_workcap",
    // 待ち行列から取り出したノードでプールからカットを戻す回 (`POOL_CUTS_PER_NODE` 10 本) / 戻した本数が上限に届いた回
    "poolnode_rounds", "poolnode_cap",
    // 衝突解析: 解析の回 / 手間の上限 (`CONFLICT_WORK` 200000 項) に当たった解析 / 段の上限 (`CONFLICT_LEVELS` 5) で止めた解析
    "conf_analyses", "conf_work_cap", "conf_levels_stop",
    // 双対証明の溜め: 足した回 / 本数の上限 (`PROOF_POOL` 2000・`_IMPORTED` 500・`_PER_COL` 4 × 列) で古いものを捨てた回
    "proof_adds", "proof_cap_evict",
    // 前処理 (MIP の前処理の中の線形の前処理、presolve.rs): doubleton を回した回 / 空振りの上限 (`DOUBLETON_STRIKES` 1) で止めた回、
    // 平行な列も同じ (`PARALLELCOLS_STRIKES` 2)、等式の伝播を回したラウンド / ラウンドの上限 (`EQPROP_ROUNDS` 2) で回さなかったラウンド、
    // 不動点の形の前処理の呼び出し / 手間の予算 (`PRESOLVE_WORK_BUDGET`) で止めた呼び出し
    "pre_dbl_runs", "pre_dbl_latch", "pre_par_runs", "pre_par_latch", "pre_eqprop_rounds", "pre_eqprop_cap", "pre_calls_fix", "pre_work_cap",
];

static C: [AtomicU64; 36] = [const { AtomicU64::new(0) }; 36];

pub(crate) const TSEP_PASS: usize = 0;
pub(crate) const TSEP_PROBE: usize = 1;
pub(crate) const TSEP_SKIP: usize = 2;
pub(crate) const TSEP_BUDGET_STOP: usize = 3;
pub(crate) const SB_STOP_RELIABLE: usize = 4;
pub(crate) const SB_STOP_MAXCAND: usize = 5;
pub(crate) const SB_STOP_LOOKAHEAD: usize = 6;
pub(crate) const SB_STOP_BUDGET: usize = 7;
pub(crate) const SB_STOP_OTHER: usize = 8;
pub(crate) const SB_CHILD: usize = 9;
pub(crate) const SB_CHILD_ITERLIM: usize = 10;
pub(crate) const CONF_REST: usize = 11;
pub(crate) const CONF_RUN: usize = 12;
pub(crate) const NODELP: usize = 13;
pub(crate) const NODELP_CAP: usize = 14;
pub(crate) const ROOTCUT_ROUND: usize = 15;
pub(crate) const ROOTCUT_OVER_MAX: usize = 16;
pub(crate) const S3PROP_CONT_JUDGED: usize = 17;
pub(crate) const S3PROP_CONT_REJECTED: usize = 18;
pub(crate) const PROP_CALLS: usize = 19;
pub(crate) const PROP_WORKCAP: usize = 20;
pub(crate) const POOLNODE_ROUNDS: usize = 21;
pub(crate) const POOLNODE_CAP: usize = 22;
pub(crate) const CONF_ANALYSES: usize = 23;
pub(crate) const CONF_WORK_CAP: usize = 24;
pub(crate) const CONF_LEVELS_STOP: usize = 25;
pub(crate) const PROOF_ADDS: usize = 26;
pub(crate) const PROOF_CAP_EVICT: usize = 27;
pub(crate) const PRE_DBL_RUNS: usize = 28;
pub(crate) const PRE_DBL_LATCH: usize = 29;
pub(crate) const PRE_PAR_RUNS: usize = 30;
pub(crate) const PRE_PAR_LATCH: usize = 31;
pub(crate) const PRE_EQPROP_ROUNDS: usize = 32;
pub(crate) const PRE_EQPROP_CAP: usize = 33;
pub(crate) const PRE_CALLS_FIX: usize = 34;
pub(crate) const PRE_WORK_CAP: usize = 35;

/// 数えるか (`ENOMOTO_MIP_DYNCOUNT` が空・`0` 以外)
pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_DYNCOUNT").is_some_and(|v| !v.is_empty() && v != "0")
}

/// `k` 番を 1 つ足す (切なら何もしない)
#[inline]
pub(crate) fn inc(k: usize) {
    if on() {
        C[k].fetch_add(1, Relaxed);
    }
}

/// [`inc`] と同じだが、サブ MIP のスレッド ([`super::solver::in_submip_thread`]) では数えない (定義域・前処理のように、主の木かを知らない場所から呼ぶ)
#[inline]
pub(crate) fn inc_main(k: usize) {
    if on() && !super::solver::in_submip_thread() {
        C[k].fetch_add(1, Relaxed);
    }
}

/// `solve_mip` の終わりの 1 行 (切なら None)。出した後は 0 に戻す (同じプロセスで次の求解を数え直す)
pub(crate) fn line() -> Option<String> {
    if !on() {
        return None;
    }
    let body: Vec<String> = NAMES.iter().zip(C.iter()).map(|(n, c)| format!("\"{n}\":{}", c.swap(0, Relaxed))).collect();
    Some(format!("DYNCOUNT {{{}}}", body.join(",")))
}
