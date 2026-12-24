//! 診断 `ENOMOTO_MIP_DYNCOUNT=1` (既定は切、analysis/dynparam_20261223 の段 2 (a)): 決め打ちの上限・閾値に当たって判断が変わった回数を数え、
//! `solve_mip` の終わりに 1 行 (`DYNCOUNT {...}`) 出す。道筋・手間の時計は変えない (数えるのは全スレッドで共有の原子変数の足し算だけ)。
//! 主の木だけ数える (サブ MIP の中は数えない)。

use std::sync::atomic::{AtomicU64, Ordering::Relaxed};

/// 数える物の数
const N: usize = 86;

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
    // 候補 U (木の中の LP の速さ、analysis/dynparam_20261223/lpspeed.md)。ノードの LP (主の木・深さ 1 以上) の、そのスレッドのノードの LP の
    // 平均の反復 (`avg_node_iters`) の帯 (`NODELP_HEAVY` 100 の半分・2 倍の境で分ける) / 重いの印 (`nbg_heavy`) が立った LP の数 /
    // ノードの LP の回数が `NODELP_BG_MIN` 16 の半分〜2 倍 (8〜31) で平均が 100 以上の LP の数 (BG_MIN を変えると印の立つ時期が変わる所)
    "nl_avg_lt50", "nl_avg_50_100", "nl_avg_100_200", "nl_avg_ge200", "nl_heavy_on", "nl_bgmin_win",
    // 同じ基底の手元の LU を次の LP に渡すか (`MIP_LU_MAX_UPD` 64、全ての `TwoStageLp` の LP で数える。主の木だけでない):
    // 渡した / 更新が上限以上で渡さなかった / 渡したうち更新が 32〜63 (半分なら渡さない) / 渡さなかったうち更新が 64〜127 (2 倍なら渡す)
    "lu_warm", "lu_upd_cap", "lu_upd_32_63", "lu_upd_64_127",
    // 再分解の契機 (`ENOMOTO_LU_REFAC_BAL` の釣り合いで決めた回数。`SYNTH_CLOCK_FACTOR` は釣り合いが既定 `k` の間は使われない)
    "refac_bal",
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
    // 既定の予算 (0.125 × ノードの反復 + 25000) なら始めから予算切れだったのに強分枝をしたノード (予算を増やした腕で > 0) の、
    // 数 / 選んだ列が 1 位と違った数 / ln の和 × 1e6 / 節約の割合 (sbquot.md 4 節の模型) の和 × 1e6 / 切れた子 / 反復
    "sbq_x_node", "sbq_x_chg", "sbq_x_ln_e6", "sbq_x_frac_e6", "sbq_x_cut", "sbq_x_iter",
    // 強分枝をしたノード全部の節約の割合の和 × 1e6 / 切れた子
    "sbq_frac_e6", "sbq_cut",
    // 木のノードの分離のラウンド (`ENOMOTO_T_MIP_NODE_MAX_CUTS`、候補 Y): 候補が 1 本以上あったラウンド / 候補の数が上限を超えた / 採った本数が上限の半分を超えた
    // (半分の値なら判断が変わる) / 採った本数が上限に届いた / 上限がなければもっと採った (2 倍以上の値なら判断が変わる) / 採った本数の和 / 上限なしで採る本数の和
    "nodecut_round", "nodecut_cand_over", "nodecut_over_half", "nodecut_at_max", "nodecut_bound", "nodecut_sum", "nodecut_sum_nolim",
    // HiGHS 流のカット管理でのノードの分離 (`ENOMOTO_T_MIP_HCM_NODE_MAX_CUTS`): 選んだラウンド / 採った本数が上限に届いた
    "hcmcut_round", "hcmcut_at_max",
    // MIP の前処理 (`presolve_mip_depth`、サブ MIP でないもの、かけ直しを含む) の呼び出し / 消した行・自由な列・非零の和 / 入口から要約までの微秒の和
    // (queue.md の前処理の止めを外した腕の比べ用、FVQq)
    "pre_mip_calls", "pre_rows_del", "pre_cols_del", "pre_nnz_del", "pre_us",
    // 含意の表 (`conflict_edges`、プロービングの組) の伝播で境界を変えた数 / 矛盾になった数 (試作 T、analysis/dynparam_20261223/edgecap.md。
    // 定義域の [`super::domain::Domain::impl_hits`] と同じ所。サブ MIP の中 (`SUBMIP_DEPTH` > 0) は数えない)
    "edge_fix", "edge_conf",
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
pub(crate) const NL_AVG_LT50: usize = 36;
pub(crate) const NL_HEAVY_ON: usize = 40;
pub(crate) const NL_BGMIN_WIN: usize = 41;
pub(crate) const LU_WARM: usize = 42;
pub(crate) const LU_UPD_CAP: usize = 43;
pub(crate) const LU_UPD_32_63: usize = 44;
pub(crate) const LU_UPD_64_127: usize = 45;
pub(crate) const REFAC_BAL: usize = 46;
pub(crate) const SBQ_SEL: usize = 47;
pub(crate) const SBQ_DEGEN: usize = 48;
pub(crate) const SBQ_START: usize = 49;
pub(crate) const SBQ_MID: usize = 50;
pub(crate) const SBQ_HALF: usize = 51;
pub(crate) const SBQ_DBL: usize = 52;
pub(crate) const SBQ_NODE: usize = 53;
pub(crate) const SBQ_CHG: usize = 54;
pub(crate) const SBQ_TOP: usize = 55;
pub(crate) const SBQ_LN: usize = 56;
pub(crate) const SBQ_ITER: usize = 57;
pub(crate) const SBQ_NODEITER: usize = 58;
pub(crate) const SBQ_HALF_THR: usize = 59;
pub(crate) const SBQ_DBL_THR: usize = 60;
pub(crate) const SBQ_THR: usize = 61;
pub(crate) const SBQ_X_NODE: usize = 62;
pub(crate) const SBQ_X_CHG: usize = 63;
pub(crate) const SBQ_X_LN: usize = 64;
pub(crate) const SBQ_X_FRAC: usize = 65;
pub(crate) const SBQ_X_CUT: usize = 66;
pub(crate) const SBQ_X_ITER: usize = 67;
pub(crate) const SBQ_FRAC: usize = 68;
pub(crate) const SBQ_CUT: usize = 69;
pub(crate) const NODECUT_ROUND: usize = 70;
pub(crate) const NODECUT_CAND_OVER: usize = 71;
pub(crate) const NODECUT_OVER_HALF: usize = 72;
pub(crate) const NODECUT_AT_MAX: usize = 73;
pub(crate) const NODECUT_BOUND: usize = 74;
pub(crate) const NODECUT_SUM: usize = 75;
pub(crate) const NODECUT_SUM_NOLIM: usize = 76;
pub(crate) const HCMCUT_ROUND: usize = 77;
pub(crate) const HCMCUT_AT_MAX: usize = 78;
pub(crate) const PRE_MIP_CALLS: usize = 79;
pub(crate) const PRE_ROWS_DEL: usize = 80;
pub(crate) const PRE_COLS_DEL: usize = 81;
pub(crate) const PRE_NNZ_DEL: usize = 82;
pub(crate) const PRE_US: usize = 83;
pub(crate) const EDGE_FIX: usize = 84;
pub(crate) const EDGE_CONF: usize = 85;

/// 数えるか (`ENOMOTO_MIP_DYNCOUNT` が空・`0` 以外)。カットの値の影 ([`super::dyncount_cuts`]) を回している間は数えない
/// `lp`・`pred` は LP の領域だけを数える値なので、ここでは切 (ほかの領域の影の計算が重く、LP の秒の比べに使えないため。[`any_on`])
pub(crate) fn on() -> bool {
    any_on() && !matches!(env_str!("ENOMOTO_MIP_DYNCOUNT"), Some("lp" | "pred"))
}

/// [`on`] か、LP の領域だけを数えるか (`ENOMOTO_MIP_DYNCOUNT=lp`)
pub(crate) fn any_on() -> bool {
    env_str!("ENOMOTO_MIP_DYNCOUNT").is_some_and(|v| !v.is_empty() && v != "0") && !super::dyncount_cuts::in_shadow()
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

/// [`inc`] と同じだが、サブ MIP のスレッド ([`super::solver::in_submip_thread`]) では数えない (定義域・前処理のように、主の木かを知らない場所から呼ぶ)
#[inline]
pub(crate) fn add_main(k: usize, v: u64) {
    if on() && !super::solver::in_submip_thread() {
        C[k].fetch_add(v, Relaxed);
    }
}

/// [`add_main`] の 1 を足す形
#[inline]
pub(crate) fn inc_main(k: usize) {
    if on() && !super::solver::in_submip_thread() {
        C[k].fetch_add(1, Relaxed);
    }
}

/// `solve_mip` の終わりの 1 行 (切なら None)。出した後は 0 に戻す (同じプロセスで次の求解を数え直す)
pub(crate) fn line() -> Option<String> {
    if !any_on() {
        return None;
    }
    let mut body: Vec<String> = NAMES.iter().zip(C.iter()).map(|(n, c)| format!("\"{n}\":{}", c.swap(0, Relaxed))).collect();
    // 領域ごとの表 (dyncount_*.rs、2026-12-23 の一括のふるい。衝突を避けるため、各領域は自分のファイルの表だけに足す)
    super::dyncount_cuts::T.take(&mut body);
    super::dyncount_lp::T.take(&mut body);
    super::dyncount_branch::T.take(&mut body);
    Some(format!("DYNCOUNT {{{}}}", body.join(",")))
}

/// 領域ごとの数えの表 (`dyncount_cuts.rs` などに `static T: Table<K>` を 1 つ置く)。名前は出力の鍵で、
/// 終わりの 1 行 ([`line`]) にこのファイルの表の後ろへ並ぶ。数えは [`on`] のときだけ (切なら何もしない)
pub(crate) struct Table<const K: usize> {
    names: [&'static str; K],
    c: [AtomicU64; K],
}

impl<const K: usize> Table<K> {
    pub(crate) const fn new(names: [&'static str; K]) -> Self {
        Self { names, c: [const { AtomicU64::new(0) }; K] }
    }

    /// `k` 番に `v` を足す
    #[inline]
    pub(crate) fn add(&self, k: usize, v: u64) {
        if on() {
            self.c[k].fetch_add(v, Relaxed);
        }
    }

    /// [`Self::add`] と同じだが、数えるかを見ない (呼ぶ側が [`any_on`] を確かめる)
    #[inline]
    pub(crate) fn add_always(&self, k: usize, v: u64) {
        self.c[k].fetch_add(v, Relaxed);
    }

    /// `k` 番を 1 つ足す
    #[inline]
    pub(crate) fn inc(&self, k: usize) {
        self.add(k, 1);
    }

    /// [`Self::add`] と同じだが、サブ MIP のスレッドでは数えない
    #[inline]
    pub(crate) fn add_main(&self, k: usize, v: u64) {
        if on() && !super::solver::in_submip_thread() {
            self.c[k].fetch_add(v, Relaxed);
        }
    }

    /// [`Self::add_main`] の 1 を足す形
    #[inline]
    pub(crate) fn inc_main(&self, k: usize) {
        self.add_main(k, 1);
    }

    /// 出力の項を足し、0 に戻す
    fn take(&self, out: &mut Vec<String>) {
        out.extend(self.names.iter().zip(self.c.iter()).map(|(n, c)| format!("\"{n}\":{}", c.swap(0, Relaxed))));
    }
}

/// 根の tableau の行の数の上限 (`ENOMOTO_T_MIP_TAB_ROWS_BASE`・`_FRAC`) の数え (候補 Z、analysis/dynparam_20261223/tabrows.md)。
/// 主の木の根の分離 1 回ごとに `TABROWS {...}`、足したカットのラウンドごとに `TABADD {...}`、次の LP で張り付いた数に `TABTIGHT {...}` を出す。
/// 行は点の順の位置で上限を [`TAB_SEG`] 等分した区切りに分ける。区切りごとの数えは逐次の道 (1 スレッド) だけ (並列の道では行の数だけ)
pub(crate) struct TabRows {
    pass: usize,
    /// 上限で切る前の行の数・上限
    avail: usize,
    limit: usize,
    /// カットの非零の予算 (`ENOMOTO_MIP_TAB_NNZ_CBC`) で止まったか
    pub(crate) budget_stop: bool,
    pos: usize,
    t0: f64,
    /// 区切りごとの [使った行・集約行の非零・作った候補・手間]
    seg: [[f64; 4]; TAB_SEG],
}

/// 区切りの数
pub(crate) const TAB_SEG: usize = 8;

thread_local! {
    /// 前のラウンドで足したカットの (番号, 区切り + 1、tableau でなければ 0) 
    static TAB_LAST: std::cell::RefCell<Vec<(u64, u8)>> = const { std::cell::RefCell::new(Vec::new()) };
}

impl TabRows {
    pub(crate) fn new(pass: usize, avail: usize, limit: usize) -> Self {
        TabRows { pass, avail, limit, budget_stop: false, pos: 0, t0: 0.0, seg: [[0.0; 4]; TAB_SEG] }
    }

    /// 並べた順で `pos` 番の行を始める
    pub(crate) fn row_start(&mut self, pos: usize) {
        self.pos = pos;
        self.t0 = crate::ticks::work_clock();
    }

    /// 行を終える。候補に付ける印 (区切り + 1) を返す
    pub(crate) fn row_end(&mut self, nnz: usize, made: usize) -> u8 {
        let k = (TAB_SEG * self.pos / self.limit.max(1)).min(TAB_SEG - 1);
        let s = &mut self.seg[k];
        s[0] += 1.0;
        s[1] += nnz as f64;
        s[2] += made as f64;
        s[3] += crate::ticks::work_clock() - self.t0;
        k as u8 + 1
    }

    pub(crate) fn emit(&self, used: usize) {
        let col = |c: usize| self.seg.iter().map(|s| format!("{:.0}", s[c])).collect::<Vec<_>>().join(",");
        eprintln!(
            "TABROWS {{\"pass\":{},\"avail\":{},\"limit\":{},\"used\":{used},\"budget\":{},\"rows\":[{}],\"nnz\":[{}],\"made\":[{}],\"work\":[{}],\"clock\":{:.0}}}",
            self.pass, self.avail, self.limit, self.budget_stop as u8, col(0), col(1), col(2), col(3), crate::ticks::work_clock()
        );
    }
}

/// 区切りの印ごとの数 (先頭は tableau でないもの)
fn tab_hist(it: impl Iterator<Item = u8>) -> String {
    let mut h = [0usize; TAB_SEG + 1];
    for k in it {
        h[(k as usize).min(TAB_SEG)] += 1;
    }
    h.iter().map(|n| n.to_string()).collect::<Vec<_>>().join(",")
}

/// ラウンド `round` で足す行の印 (番号は `id0` から順)
pub(crate) fn tab_added(round: usize, id0: u64, marks: &[u8]) {
    eprintln!("TABADD {{\"round\":{round},\"n\":[{}]}}", tab_hist(marks.iter().copied()));
    TAB_LAST.with(|l| *l.borrow_mut() = marks.iter().enumerate().map(|(k, &m)| (id0 + k as u64, m)).collect());
}

/// 次の LP の後: 前のラウンドで足した行のうち張り付いている数
pub(crate) fn tab_tight(obj: f64, tight_of: impl Fn(u64) -> Option<bool>) {
    if !on() {
        return;
    }
    TAB_LAST.with(|l| {
        let l = std::mem::take(&mut *l.borrow_mut());
        if !l.is_empty() {
            eprintln!("TABTIGHT {{\"obj\":{obj:.10e},\"n\":[{}]}}", tab_hist(l.iter().filter(|e| tight_of(e.0) == Some(true)).map(|e| e.1)));
        }
    });
}
