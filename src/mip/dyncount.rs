//! 診断 `ENOMOTO_MIP_DYNCOUNT=1` (既定は切、analysis/dynparam_20261223 の段 2 (a)): 決め打ちの上限・閾値に当たって判断が変わった回数を数え、
//! `solve_mip` の終わりに 1 行 (`DYNCOUNT {...}`) 出す。道筋・手間の時計は変えない (数えるのは全スレッドで共有の原子変数の足し算だけ)。
//! 主の木だけ数える (サブ MIP の中は数えない)。

use std::sync::atomic::{AtomicU64, Ordering::Relaxed};

/// 数える物の名前 (出力の鍵。並びは [`C`] の添字)
const NAMES: [&str; 32] = [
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
    // 候補 X (sbquot.md): 強分枝の木の予算 (`SB_QUOT`・切片)。上の `sb_stop_budget` は、ノードの始めに予算が尽きている場合を `sb_stop_other` に、
    // 信頼できる候補の後で予算に当たった場合を `sb_stop_reliable` に入れているので、ノードごとに数え直す。
    // 分枝の選び / 退化で強分枝を省き信頼できない候補があった / 始めから予算切れで信頼できない候補を強分枝しなかった / 途中で予算が切れて同じ
    "sbq_sel", "sbq_degen", "sbq_start", "sbq_mid",
    // 予算 (割合と切片) が半分・2 倍なら、しきい値 (1〜) と予算の判定がこの状態で変わった候補があるノード
    "sbq_half", "sbq_dbl",
    // 強分枝をしたノード / 選んだ列が擬似費用の 1 位と違ったノード / 1 位も評価したノード / そこでの ln(最良の点数 ÷ 1 位の点数) の和 × 1e6
    "sbq_node", "sbq_chg", "sbq_top", "sbq_ln_e6",
    // 選びの中の強分枝の反復 / ノードの LP の反復 / 半分・2 倍の違いのうち、しきい値だけによるノード (予算の判定は同じ) / 選びの始めの信頼度のしきい値の和 × 1e3
    "sbq_iter", "sbq_nodeiter", "sbq_half_thr", "sbq_dbl_thr", "sbq_thr_e3",
];

static C: [AtomicU64; 32] = [const { AtomicU64::new(0) }; 32];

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

pub(crate) const SBQ_SEL: usize = 17;
pub(crate) const SBQ_DEGEN: usize = 18;
pub(crate) const SBQ_START: usize = 19;
pub(crate) const SBQ_MID: usize = 20;
pub(crate) const SBQ_HALF: usize = 21;
pub(crate) const SBQ_DBL: usize = 22;
pub(crate) const SBQ_NODE: usize = 23;
pub(crate) const SBQ_CHG: usize = 24;
pub(crate) const SBQ_TOP: usize = 25;
pub(crate) const SBQ_LN: usize = 26;
pub(crate) const SBQ_ITER: usize = 27;
pub(crate) const SBQ_NODEITER: usize = 28;
pub(crate) const SBQ_HALF_THR: usize = 29;
pub(crate) const SBQ_DBL_THR: usize = 30;
pub(crate) const SBQ_THR: usize = 31;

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
