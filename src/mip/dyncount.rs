//! 診断 `ENOMOTO_MIP_DYNCOUNT=1` (既定は切、analysis/dynparam_20261223 の段 2 (a)): 決め打ちの上限・閾値に当たって判断が変わった回数を数え、
//! `solve_mip` の終わりに 1 行 (`DYNCOUNT {...}`) 出す。道筋・手間の時計は変えない (数えるのは全スレッドで共有の原子変数の足し算だけ)。
//! 主の木だけ数える (サブ MIP の中は数えない)。

use std::sync::atomic::{AtomicU64, Ordering::Relaxed};

/// 数える物の数
const N: usize = 26;

/// 数える物の名前 (出力の鍵。並びは [`C`] の添字)
const NAMES: [&str; N] = [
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
    // 木のノードの分離のラウンド (`ENOMOTO_T_MIP_NODE_MAX_CUTS`、候補 Y): 候補が 1 本以上あったラウンド / 候補の数が上限を超えた / 採った本数が上限の半分を超えた
    // (半分の値なら判断が変わる) / 採った本数が上限に届いた / 上限がなければもっと採った (2 倍以上の値なら判断が変わる) / 採った本数の和 / 上限なしで採る本数の和
    "nodecut_round", "nodecut_cand_over", "nodecut_over_half", "nodecut_at_max", "nodecut_bound", "nodecut_sum", "nodecut_sum_nolim",
    // HiGHS 流のカット管理でのノードの分離 (`ENOMOTO_T_MIP_HCM_NODE_MAX_CUTS`): 選んだラウンド / 採った本数が上限に届いた
    "hcmcut_round", "hcmcut_at_max",
];

static C: [AtomicU64; N] = [const { AtomicU64::new(0) }; N];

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
pub(crate) const NODECUT_ROUND: usize = 17;
pub(crate) const NODECUT_CAND_OVER: usize = 18;
pub(crate) const NODECUT_OVER_HALF: usize = 19;
pub(crate) const NODECUT_AT_MAX: usize = 20;
pub(crate) const NODECUT_BOUND: usize = 21;
pub(crate) const NODECUT_SUM: usize = 22;
pub(crate) const NODECUT_SUM_NOLIM: usize = 23;
pub(crate) const HCMCUT_ROUND: usize = 24;
pub(crate) const HCMCUT_AT_MAX: usize = 25;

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

/// `k` 番に `v` を足す (切なら何もしない)
#[inline]
pub(crate) fn add(k: usize, v: u64) {
    if on() {
        C[k].fetch_add(v, Relaxed);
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
