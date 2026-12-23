//! 診断 `ENOMOTO_MIP_DYNCOUNT=1` の LP の領域の数え (analysis/dynparam_20261223/sweep_lp.md)。単体法・LU・根の LP の決め打ちの値について、
//! 「判定した回」と「値を半分・2 倍にしたら判断が変わる回」を数え、[`super::dyncount::line`] の同じ行に足して出す。道筋・手間の時計は変えない。
//! 主の木だけでなく、サブ MIP・強分枝の子・裏のカットの LP も全部数える (値が効く場所がそれら全部なので)。
//! 双対の主ループの中は、求解ごとの局所の配列 [`LpCnt`] に足し、求解の終わり (`Drop`) に全体の原子変数へまとめて足す。

use std::sync::atomic::{AtomicU64, Ordering::Relaxed};
use std::time::Instant;

const N: usize = 133;

const NAMES: [&str; N] = [
    "lp_solves", "lp_iters", "lp_us",
    "m_lt150", "m_150_300", "m_300_600", "m_600_5k", "m_5k_10k", "m_10k_20k", "m_ge20k",
    "n_lt50k", "n_50k_100k", "n_100k_200k", "n_ge200k",
    "stall_half", "stall_fire",
    "gi_half", "gi_on", "gi_2x", "gi_chg", "gi_rank_half",
    "plat_half", "plat_fire",
    "plrel_half", "plrel_2x",
    "degen_5", "degen_10", "degen_20", "degen_cols",
    "disc_1", "disc_25", "disc_50",
    "h2_judge", "h2_half", "h2_2x", "h2_on",
    "xb_check", "xb_fire", "xb_us", "xb_large_m",
    "dd_check", "dd_fire", "dd_us",
    "cut_eval", "cut_stop", "cut_us",
    "heap_judge", "heap_2x", "heap_half", "heap_scan",
    "plist_judge", "plist_half", "plist_2x",
    "pdense_judge", "pdense_half", "pdense_2x", "pdense_on",
    "xbl_judge", "xbl_half", "xbl_2x",
    "uhc_judge", "uhc_half", "uhc_2x",
    "uht_judge", "uht_half", "uht_2x",
    "topk_use", "topk_k64", "topk_k128", "topk_k256", "topk_min_half", "topk_min_2x",
    "fastp_elig", "fastp_probe", "fastp_flip",
    "pert_calls",
    "prim_calls", "prim_iters", "prim_stall_half", "prim_stall_fire", "prim_fresh", "prim_fill", "prim_frozen_half", "prim_noimp_half", "prim_rise", "prim_giveup",
    "piv_steps", "piv_ge32", "piv_half_chg", "piv_limit",
    "reu_try", "reu_ok", "reu_ok_gt1125", "reu_fill", "reu_skip", "lu_full",
    "reu_us", "full_us",
    "rt_dense", "rt_border", "rt_switch", "rt_sw_half", "rt_sw_2x",
    "drhs_judge", "drhs_half", "drhs_2x",
    "uab_run", "uab_half", "uab_abort",
    "bth_judge", "bth_half", "bth_2x",
    "bls_judge", "bls_half", "bls_2x",
    "rsp_judge", "rsp_half", "rsp_2x",
    "seq_entry", "seq_lt25k", "seq_25k_50k", "seq_50k_100k", "seq_ge100k", "seq_cap", "seq_half", "seq_ipm_ok", "seq_simplex_us", "seq_ipm_us",
    "scl_judge", "scl_5k_10k", "scl_10k_20k", "scl_ge20k", "scl_on",
];

static C: [AtomicU64; N] = [const { AtomicU64::new(0) }; N];

/// 双対の主ループ (段階 A/B の二段解法 1 回) の呼び出し / 反復 / 主ループの微秒
pub(crate) const SOLVE: usize = 0;
/// 行の数の帯ごとの反復 (`SPARSE_PATH_MIN_M` 300・`*_LARGE_M` / `*_AUTO_MIN_M` / `PARTIAL_TAU_MIN_M` / `FLIP_TRACK_MIN_M` 10000 の半分・2 倍の境)
pub(crate) const MB: usize = 3;
/// 列の数の帯ごとの反復 (`PREFETCH_MIN_COLS` 100000 の半分・2 倍の境)
pub(crate) const NB: usize = 10;
/// 停滞の数えが `STALL_LIMIT` の半分を超えた / 上限を超えて Bland 規則に入った
pub(crate) const STALL: usize = 14;
/// 最大改善の行選び: 閾値の半分〜閾値の反復 (半分なら使う) / 使った反復 / うち閾値の 2 倍以下 (2 倍なら使わない) / DSE の選びと違った / 選んだ行が候補の後ろ半分 (`TOP_K` が半分なら選べない)
pub(crate) const GI: usize = 16;
/// 実行不能のプラトーの数えが上限の半分を超えた / 上限を超えた
pub(crate) const PLAT: usize = 21;
/// `PLATEAU_OBJ_REL` が半分・2 倍なら進展の判定が変わる反復 (数えが上限の半分を超えている間だけ)
pub(crate) const PLREL: usize = 23;
/// 厳密な退化の連続 (費用シフトで 0 に戻さない数え) が 5 / 10 / 20 に届いた回 / シフトで費用を変えた列の数
pub(crate) const DEGEN: usize = 25;
/// 軸の破棄の回 / 連続が 25 / 50 に届いた回 (`DISCARD_CYCLE_LIMIT`)
pub(crate) const DISC: usize = 29;
/// 前向きの Harris を数値のトラブルの数で決める反復 / 半分 (3) なら入る / 2 倍 (10) なら入らない / 入った
pub(crate) const H2: usize = 32;
/// `x_B` のずれの検査の回 / ずれで再分解した回 / 検査の微秒 / うち m >= 10000 の回
pub(crate) const XB: usize = 36;
/// `d` のずれの検査 (`RESIDUAL_CHECK_MULTIPLIER`) の回 / 再分解した回 / 微秒
pub(crate) const DD: usize = 40;
/// 打ち切り値の検査 (`EXT_CUTOFF_EVERY`) の回 / 止めた回 / 微秒
pub(crate) const CUTOFF: usize = 43;
/// 行選びのヒープと走査の選び (`CHUZR_HEAP_ADAPTIVE_RATIO`): 判定 / 2 倍・半分なら変わる (判定の式の向きで並びが逆) / 走査にした
pub(crate) const HEAP: usize = 46;
/// `PRICE_LIST_DENSITY`
pub(crate) const PLIST: usize = 50;
/// `PRICE_DENSE_RESULT_RATIO` (最後は密結果にした反復)
pub(crate) const PDENSE: usize = 53;
/// `XB_LIST_DENSITY`
pub(crate) const XBL: usize = 57;
/// 入る列の `FTRAN_U_HYPER_DENSITY`
pub(crate) const UHC: usize = 60;
/// `tau` の `FTRAN_U_HYPER_TAU_DENSITY`
pub(crate) const UHT: usize = 63;
/// `CHUZC1_TOPK`: 使った回 / 止まった位置が 64 以上 / 128 以上 (次の組へ) / 256 以上。`_MIN_CANDS`: 候補が 512〜1023 (半分なら使う) / 1024〜2047 (2 倍なら使わない)
pub(crate) const TOPK: usize = 66;
/// `CHUZC1_FAST_PROBE`: 対象の反復 / 測り直した回 / 測って切り替わった回
pub(crate) const FASTP: usize = 72;
/// 費用の摂動を入れた求解 (`COST_PERTURB_*`・`PERTURB_FACTOR`)
pub(crate) const PERT: usize = 75;
/// 主単体法の引き継ぎ: 呼び出し / 反復 / 停滞が上限の半分・上限を超えた / 作り直し / fill の上限 / `FROZEN_ITERS`・`NO_IMPROVE_ITERS` の半分を超えた作り直し / 目的値が上がった作り直し / 打ち切り
pub(crate) const PRIM: usize = 76;
/// 軸の探し (`PIVOT_SEARCH_LIMIT` 64): 回 / 32 列以上見た / 32 列で止めたら軸が変わる / 64 で止めた
pub(crate) const PIV: usize = 86;
/// 軸の順の再利用 (`REBUILD_FILL_LIMIT` 1.25・`REUSE_*`): 試した / 採った / うち fill 1.125 倍超 (上限の余りが半分なら断る) / fill で断った / 後退で見送った / 通常の分解
pub(crate) const REU: usize = 90;
/// 再利用の試しの微秒 / 通常の分解の微秒
pub(crate) const REUUS: usize = 96;
/// 分解の経路: 稠密の入力 / 縁付き / 途中の稠密への切り替え (`DENSE_SWITCH_AUTO_*`) / 行の数か 1 行あたりの非零の下限が半分なら切り替える / 2 倍なら切り替えない
pub(crate) const ROUTE: usize = 98;
/// `EXPECTED_DENSE_FRACTION` (入る列の FTRAN の密の判定)
pub(crate) const DRHS: usize = 103;
/// `U_HYPER_ABORT_FRACTION`: 超疎の U 段の回 / 一覧が上限の半分を超えた (打ち切りを含む) / 打ち切った
pub(crate) const UAB: usize = 106;
/// `BTRAN_HYPER_FRACTION` (超疎の BTRAN を試すかの密度)
pub(crate) const BTH: usize = 109;
/// `BTRAN_L_SCATTER_FRACTION`
pub(crate) const BLS: usize = 112;
/// `R_SPARSE_MIN_ETAS`
pub(crate) const RSP: usize = 115;
/// G5SEQ: 基底のない求解の入口 / 大きさ (`G5SEQ_SIZE` 50000) の帯 / 反復の上限で止まり内点法へ (`G5SEQ_C`) / 上限の半分〜上限で終わった (半分なら内点法へ) / 内点法で頂点が得られた / 二段解法の微秒 / 内点法とクロスオーバーの微秒
pub(crate) const SEQ: usize = 118;
/// 根・冷えた LP の尺度 (`*_SCALE_MIN_M` 10000): 判断 / 行の数の帯 / 尺度つきで解いた
pub(crate) const SCL: usize = 128;

/// 数えるか ([`super::dyncount::on`])
#[inline]
pub(crate) fn on() -> bool {
    super::dyncount::on()
}

/// `k` 番に `v` を足す (切なら何もしない)
#[inline]
pub(crate) fn add(k: usize, v: u64) {
    if on() {
        C[k].fetch_add(v, Relaxed);
    }
}

/// 「`v` が `gate` より大きいか」の判定 1 回: `k` に回、`k + 1` に閾値が半分なら変わる回、`k + 2` に 2 倍なら変わる回
#[inline]
pub(crate) fn gate(k: usize, v: f64, gate: f64) {
    if on() {
        C[k].fetch_add(1, Relaxed);
        if v > 0.5 * gate && v <= gate {
            C[k + 1].fetch_add(1, Relaxed);
        } else if v > gate && v <= 2.0 * gate {
            C[k + 2].fetch_add(1, Relaxed);
        }
    }
}

/// 時刻 (切なら None)
#[inline]
pub(crate) fn now() -> Option<Instant> {
    on().then(Instant::now)
}

/// [`now`] からの微秒を足す
#[inline]
pub(crate) fn add_us(k: usize, t0: Option<Instant>) {
    if let (true, Some(t)) = (on(), t0) {
        C[k].fetch_add(t.elapsed().as_micros() as u64, Relaxed);
    }
}

/// `line` に足す中身 (先頭のカンマつき)。出した後は 0 に戻す
pub(crate) fn body() -> String {
    NAMES.iter().zip(C.iter()).map(|(n, c)| format!(",\"{n}\":{}", c.swap(0, Relaxed))).collect()
}

/// 求解 1 回の局所の数え (切なら `None` で、足す所は分岐 1 つ)
pub(crate) struct LpCnt {
    c: Option<Box<[u64; N]>>,
    t0: Option<Instant>,
    us: usize,
}

impl LpCnt {
    /// `calls` に 1 回、`us` に作ってから落とすまでの微秒を足す
    pub(crate) fn new(calls: usize, us: Option<usize>) -> Self {
        let mut s = LpCnt { c: on().then(|| Box::new([0u64; N])), t0: us.and_then(|_| now()), us: us.unwrap_or(0) };
        s.add(calls, 1);
        s
    }

    #[inline(always)]
    pub(crate) fn on(&self) -> bool {
        self.c.is_some()
    }

    #[inline(always)]
    pub(crate) fn add(&mut self, k: usize, v: u64) {
        if let Some(c) = &mut self.c {
            c[k] += v;
        }
    }

    #[inline(always)]
    pub(crate) fn add_if(&mut self, k: usize, b: bool) {
        if let Some(c) = &mut self.c {
            c[k] += b as u64;
        }
    }

    /// [`gate`] と同じ (局所)
    #[inline(always)]
    pub(crate) fn gate(&mut self, k: usize, v: f64, gate: f64) {
        if let Some(c) = &mut self.c {
            c[k] += 1;
            c[k + 1] += (v > 0.5 * gate && v <= gate) as u64;
            c[k + 2] += (v > gate && v <= 2.0 * gate) as u64;
        }
    }

    #[inline(always)]
    pub(crate) fn now(&self) -> Option<Instant> {
        self.c.is_some().then(Instant::now)
    }

    /// ナノ秒を足す (鍵は `_us` だが、出すときに 1000 で割る代わりに、足す時に丸めの誤差を避けて局所では ns で持つ)
    #[inline(always)]
    pub(crate) fn add_ns(&mut self, k: usize, t0: Option<Instant>) {
        if let (Some(c), Some(t)) = (&mut self.c, t0) {
            c[k] += t.elapsed().as_nanos() as u64;
        }
    }
}

/// 局所では ns で持ち、まとめるときに us に直す鍵
const NS: [usize; 2] = [XB + 2, DD + 2];

impl Drop for LpCnt {
    fn drop(&mut self) {
        if let Some(c) = &self.c {
            for (k, &v) in c.iter().enumerate() {
                if v != 0 {
                    C[k].fetch_add(if NS.contains(&k) { (v + 500) / 1000 } else { v }, Relaxed);
                }
            }
            if let Some(t) = self.t0 {
                C[self.us].fetch_add(t.elapsed().as_micros() as u64, Relaxed);
            }
        }
    }
}
