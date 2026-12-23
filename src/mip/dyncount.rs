//! 診断 `ENOMOTO_MIP_DYNCOUNT=1` (既定は切、analysis/dynparam_20261223 の段 2 (a)): 決め打ちの上限・閾値に当たって判断が変わった回数を数え、
//! `solve_mip` の終わりに 1 行 (`DYNCOUNT {...}`) 出す。道筋・手間の時計は変えない (数えるのは全スレッドで共有の原子変数の足し算だけ)。
//! 主の木だけ数える (サブ MIP の中は数えない)。

use std::sync::atomic::{AtomicU64, Ordering::Relaxed};

/// 数える物の名前 (出力の鍵。並びは [`C`] の添字)
const NAMES: [&str; 28] = [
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
    // 候補 U (木の中の LP の速さ、analysis/dynparam_20261223/lpspeed.md)。ノードの LP (主の木・深さ 1 以上) の、そのスレッドのノードの LP の
    // 平均の反復 (`avg_node_iters`) の帯 (`NODELP_HEAVY` 100 の半分・2 倍の境で分ける) / 重いの印 (`nbg_heavy`) が立った LP の数 /
    // ノードの LP の回数が `NODELP_BG_MIN` 16 の半分〜2 倍 (8〜31) で平均が 100 以上の LP の数 (BG_MIN を変えると印の立つ時期が変わる所)
    "nl_avg_lt50", "nl_avg_50_100", "nl_avg_100_200", "nl_avg_ge200", "nl_heavy_on", "nl_bgmin_win",
    // 同じ基底の手元の LU を次の LP に渡すか (`MIP_LU_MAX_UPD` 64、全ての `TwoStageLp` の LP で数える。主の木だけでない):
    // 渡した / 更新が上限以上で渡さなかった / 渡したうち更新が 32〜63 (半分なら渡さない) / 渡さなかったうち更新が 64〜127 (2 倍なら渡す)
    "lu_warm", "lu_upd_cap", "lu_upd_32_63", "lu_upd_64_127",
    // 再分解の契機 (`ENOMOTO_LU_REFAC_BAL` の釣り合いで決めた回数。`SYNTH_CLOCK_FACTOR` は釣り合いが既定 `k` の間は使われない)
    "refac_bal",
];

static C: [AtomicU64; 28] = [const { AtomicU64::new(0) }; 28];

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
pub(crate) const NL_AVG_LT50: usize = 17;
pub(crate) const NL_HEAVY_ON: usize = 21;
pub(crate) const NL_BGMIN_WIN: usize = 22;
pub(crate) const LU_WARM: usize = 23;
pub(crate) const LU_UPD_CAP: usize = 24;
pub(crate) const LU_UPD_32_63: usize = 25;
pub(crate) const LU_UPD_64_127: usize = 26;
pub(crate) const REFAC_BAL: usize = 27;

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

/// `solve_mip` の終わりの 1 行 (切なら None)。出した後は 0 に戻す (同じプロセスで次の求解を数え直す)
pub(crate) fn line() -> Option<String> {
    if !on() {
        return None;
    }
    let body: Vec<String> = NAMES.iter().zip(C.iter()).map(|(n, c)| format!("\"{n}\":{}", c.swap(0, Relaxed))).collect();
    Some(format!("DYNCOUNT {{{}}}", body.join(",")))
}
