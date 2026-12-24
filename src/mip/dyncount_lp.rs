//! 診断 `ENOMOTO_MIP_DYNCOUNT=1` の LP の領域の数え (analysis/dynparam_20261223/sweep_lp.md)。単体法・LU・根の LP の決め打ちの値について、
//! 「判定した回」と「値を半分・2 倍にしたら判断が変わる回」を数え、[`super::dyncount::line`] の同じ行の、共通の表の後ろに出す。道筋・手間の時計は変えない。
//! 主の木だけでなく、サブ MIP・強分枝の子・裏のカットの LP も全部数える (値が効く場所がそれら全部なので)。
//! 双対の主ループの中は、求解ごとの局所の配列 [`LpCnt`] に足し、求解の終わり (`Drop`) に全体の原子変数へまとめて足す。

use super::dyncount::Table;
use std::time::Instant;

const N: usize = 197;

/// この領域の数えの表 ([`super::dyncount::line`] が共通の表の後ろに並べる)
pub(crate) static T: Table<N> = Table::new([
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
    "seq_entry", "seq_lt25k", "seq_25k_50k", "seq_50k_100k", "seq_ge100k", "seq_cap", "seq_half", "ipm_calls", "seq_simplex_us", "ipm_us",
    "scl_judge", "scl_5k_10k", "scl_10k_20k", "scl_ge20k", "scl_on",
    "ftmax_half", "ftmax_fire",
    "nl_iter_judge", "nl_iter_half", "nl_iter_fire",
    "sbcl_judge", "sbcl_lo_half", "sbcl_lo_2x", "sbcl_hi_half", "sbcl_hi_2x",
    "avg0_calls",
    "lag_lps", "lag_iters", "lag_eval",
    "btran_us", "ftran_us", "tau_us", "full_nnz_in", "full_nnz_lu", "reu_nnz_lu",
    "pr_lps", "pr_iters", "pr_true", "pr_inf", "pr_inf_true", "pr_cross", "pr_iter_ns", "p8_n", "p8_ns", "p8_late", "p8_late_ns", "p8_first", "ps_first", "ps_early", "ps_early_true", "ps_fb", "ps_ns", "ps_hit0", "ps_hitlate", "ps_late", "ps_late_ns", "ps_miss", "ps_first_ns", "pe_n_true", "pe_ok_true", "pe_n_pert", "pe_ok_pert", "pe_low_pert", "pe_high_pert",
    "sk_iter_ns", "sk_fast_n", "sk_fast_ns", "sk_full_n", "sk_full_ns", "sk_btran_ns", "sk_hit_n", "sk_hit_ns", "sk_noz_n", "sk_noz_ns", "sk_prov_n", "sk_prov_ns", "sk_prov_btran_ns", "sk_z_ns", "sk_bad",
]);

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
/// G5SEQ: 基底のない求解の入口 / 大きさ (`G5SEQ_SIZE` 50000) の帯 / 反復の上限に届いた (`G5SEQ_C`) / 上限の半分〜上限の反復で終わった (半分なら内点法へ) / (大きい入口に限らない全部の) 内点法 + クロスオーバーの呼び出し / 大きい入口の求解の微秒 / 内点法 + クロスオーバーの微秒
pub(crate) const SEQ: usize = 118;
/// 根・冷えた LP の尺度 (`*_SCALE_MIN_M` 10000): 判断 / 行の数の帯 / 尺度つきで解いた
pub(crate) const SCL: usize = 128;
/// FT 更新の回数が上限 (`FT_MAX_UPDATES*`) の半分を超えた / 上限を超えた分解
pub(crate) const FTMAX: usize = 133;
/// ノードの LP の反復の上限 (`10 × avg_node_iters`、最低 20000): 求解 / 反復が上限の半分以上 (半分なら止まる) / 上限に届いた
pub(crate) const NLIT: usize = 135;
/// 強分枝の反復の上限の `clamp(10, 500)`: 判定 / 下限が半分・2 倍なら変わる / 上限が半分・2 倍なら変わる
pub(crate) const SBCL: usize = 138;
/// ノードの LP がまだ無く、平均の反復に仮の値 1000 を返した回
pub(crate) const AVG0: usize = 143;
/// 双対の主ループの行の BTRAN / 入る列の FTRAN (`tau` を融合したときはその分も含む) / 融合しなかった `tau` の FTRAN の微秒 (局所では ns)
pub(crate) const SOLVEUS: usize = 147;
/// 通常の分解に入れた基底の非零の和 / その `L` + `U` の非零の和 / 軸の順を再利用した分解の `L` + `U` の非零の和
pub(crate) const LUNNZ: usize = 150;

/// 打ち切りの遅れ (`ENOMOTO_MIP_DYNCOUNT=lag` のときだけ): 検査の無い反復で下界が打ち切り値を越えた LP / 越えてから
/// 止まるまで (ほかの理由の終わりも含む) に回した反復 / このために下界を計った回
pub(crate) const LAG: usize = 144;

/// 検査の無い反復でも下界を計って遅れを数えるか ([`LAG`])。反復ごとに BTRAN と被約費用を足すので遅いが、道筋と手間の時計は変えない
pub(crate) fn lag_on() -> bool {
    env_str!("ENOMOTO_MIP_DYNCOUNT") == Some("lag")
}

/// 打ち切りの検査を予測で行う形の数え ([`CutPred`]、`ENOMOTO_MIP_DYNCOUNT=pred` のときだけ) の最初の番号
const PR: usize = 153;

/// 毎反復下界を計り、予測の形 (直近の正しい下界 + それ以後の双対の目的値の伸びが打ち切り値を越えた反復でだけ検査する) を影で走らせるか
pub(crate) fn pred_on() -> bool {
    env_str!("ENOMOTO_MIP_DYNCOUNT") == Some("pred")
}

/// 予測の形の影 (求解 1 回。道筋は変えない。analysis/cutpred_20261223)。どちらの形も検査 1 回の手間はその反復で計った下界の秒、
/// 遅れは本当に越えた反復から検査で分かるまでの反復とその秒で数える。実際の求解は固定の間隔で止まるので、影の遅れはそこまでで切れる
pub(crate) struct CutPred {
    /// 推定した下界 (まだ正しい下界がなければ None)
    est: Option<f64>,
    /// 影の検査がまだ 1 回もないか
    fresh: bool,
    /// 下界が -∞ だったときの、次の検査までに払う反復の秒の残り (その検査の秒と釣り合うまで待つ)
    wait: Option<f64>,
    /// 本当に越えてからの (反復, 秒)
    crossed: Option<(u64, f64)>,
    /// 影の検査で越えたと分かったか
    seen: bool,
    t: Option<Instant>,
    c: [u64; 29],
}

impl CutPred {
    pub(crate) fn new() -> Self {
        CutPred { est: None, fresh: true, wait: None, crossed: None, seen: false, t: None, c: [0; 29] }
    }

    /// 伸びを足す (確定したピボットだけ)
    pub(crate) fn gain(&mut self, g: f64) {
        if let Some(e) = &mut self.est {
            *e += g;
        }
    }

    /// 反復の頭 (計る前): 前の反復の秒を締める
    pub(crate) fn iter_end(&mut self) {
        let Some(t) = self.t.take() else { return };
        let ns = t.elapsed().as_nanos() as f64;
        self.c[6] += ns as u64;
        if let Some((k, s)) = &mut self.crossed {
            *k += 1;
            *s += ns;
        }
        if let Some(w) = &mut self.wait {
            *w -= ns;
        }
    }

    /// 反復の計り終わり
    pub(crate) fn iter_begin(&mut self) {
        self.t = Some(Instant::now());
    }

    /// 段階 B・打ち切り値ありの反復で、計った下界 `b` (`ns` かかった) を渡す。`due8`: 今の固定の間隔で検査する反復か、`truec`: 費用が真のままか
    pub(crate) fn check(&mut self, b: f64, ns: f64, cutoff: f64, due8: bool, truec: bool) {
        let c = &mut self.c;
        c[0] |= 1;
        c[1] += 1;
        c[2] += truec as u64;
        if b == f64::NEG_INFINITY {
            c[3] += 1;
            c[4] += truec as u64;
        }
        let hit = b > cutoff;
        if hit && self.crossed.is_none() {
            self.crossed = Some((0, 0.0));
            c[5] += 1;
        }
        if due8 {
            c[7] += 1;
            c[8] += ns as u64;
            c[11] += self.fresh as u64;
            if let (true, Some((k, s))) = (hit, self.crossed) {
                c[9] += k;
                c[10] += s as u64;
            }
        }
        if self.seen {
            return;
        }
        // 予測の外れ: 検査しない反復も含めて、推定と本当の下界を比べる (許容は LP の実行可能性と同じ 1e-7 の相対)
        if let (Some(e), true) = (self.est, b.is_finite()) {
            let tol = 1e-7 * b.abs().max(1.0);
            let k = if truec { 23 } else { 25 };
            c[k] += 1;
            c[k + 1] += ((e - b).abs() <= tol) as u64;
            if !truec {
                c[27] += (e < b - tol) as u64;
                c[28] += (e > b + tol) as u64;
            }
        }
        let by_est = self.est.is_some_and(|e| e > cutoff);
        let by_wait = self.wait.is_some_and(|w| w <= 0.0);
        if !(self.fresh || by_est || by_wait) {
            return;
        }
        c[16] += ns as u64;
        if self.fresh {
            c[12] += 1;
            c[22] += ns as u64;
        } else if by_wait {
            c[15] += 1;
        } else if !hit {
            c[13] += 1;
            c[14] += truec as u64;
        }
        self.fresh = false;
        if hit {
            self.seen = true;
            let (k, s) = self.crossed.unwrap_or((0, 0.0));
            c[if k == 0 { 17 } else { 18 }] += 1;
            c[19] += k;
            c[20] += s as u64;
        }
        (self.est, self.wait) = if b.is_finite() { (Some(b), None) } else { (None, Some(ns)) };
    }
}

impl Drop for CutPred {
    fn drop(&mut self) {
        self.iter_end();
        if let (false, Some((k, s))) = (self.seen, self.crossed) {
            // 越えたことに気づかないまま求解が終わった
            self.c[21] += 1;
            self.c[19] += k;
            self.c[20] += s as u64;
        }
        for (k, &v) in self.c.iter().enumerate() {
            if v != 0 {
                T.add_always(PR + k, v);
            }
        }
    }
}

/// 「必ず落ちる」と証明できる検査の数え ([`CutSkip`]、`ENOMOTO_MIP_DYNCOUNT=skip` のときだけ) の最初の番号
const SK: usize = 182;

/// 打ち切り値の検査のうち、今の基底解の真の目的値 (弱双対で正しい下界の上限) が打ち切り値以下で、計る前に落ちると分かるものを数えるか
pub(crate) fn skip_on() -> bool {
    env_str!("ENOMOTO_MIP_DYNCOUNT") == Some("skip")
}

/// 求解 1 回の、証明で省ける検査の数え (道筋・手間の時計は変えない。analysis/cutpred_20261223 の 7 節)。番号: 0 反復の ns (検査と数えの分を除く、
/// 段階 B・打ち切り値ありだけ) / 1・2 近道で終わった検査の回・ns / 3・4 正しい下界まで計った回・ns / 5 うち BTRAN の ns / 6・7 うち越えた回・ns /
/// 8・9 うち目的値を作れない (M の傾きがある) 回・ns / 10・11・12 うち証明できる回・ns・BTRAN の ns / 13 正しい下界まで計った回で目的値を作る ns /
/// 14 証明できるのに越えた回 (丸め。0 のはず)
pub(crate) struct CutSkip {
    c: [std::cell::Cell<u64>; 15],
    t: std::cell::Cell<Option<Instant>>,
}

impl CutSkip {
    pub(crate) fn new() -> Self {
        CutSkip { c: Default::default(), t: Default::default() }
    }

    fn add(&self, k: usize, v: u64) {
        self.c[k].set(self.c[k].get() + v);
    }

    pub(crate) fn iter_begin(&self, on: bool) {
        self.t.set(on.then(Instant::now));
    }

    pub(crate) fn iter_end(&self) {
        if let Some(t) = self.t.take() {
            self.add(0, t.elapsed().as_nanos() as u64);
        }
    }

    /// 検査 1 回。`fast`: 近道だけで終わったか、`btran`: BTRAN の ns、`z`: 今の基底解の真の目的値とそれを作る ns
    pub(crate) fn check(&self, b: f64, cutoff: f64, ns: u64, fast: bool, btran: u64, z: (Option<f64>, u64)) {
        if fast {
            self.add(1, 1);
            self.add(2, ns);
            return;
        }
        self.add(3, 1);
        self.add(4, ns);
        self.add(5, btran);
        self.add(13, z.1);
        if b > cutoff {
            self.add(6, 1);
            self.add(7, ns);
        }
        match z.0 {
            None => {
                self.add(8, 1);
                self.add(9, ns);
            }
            Some(z) if z <= cutoff => {
                self.add(10, 1);
                self.add(11, ns);
                self.add(12, btran);
                self.add(14, (b > cutoff) as u64);
            }
            Some(_) => {}
        }
    }
}

impl Drop for CutSkip {
    fn drop(&mut self) {
        self.iter_end();
        for (k, v) in self.c.iter().enumerate() {
            if v.get() != 0 {
                T.add_always(SK + k, v.get());
            }
        }
    }
}

/// 数えるか ([`super::dyncount::on`])
#[inline]
pub(crate) fn on() -> bool {
    super::dyncount::any_on()
}

/// `k` 番に `v` を足す (切なら何もしない)
#[inline]
pub(crate) fn add(k: usize, v: u64) {
    if on() {
        T.add_always(k, v);
    }
}

/// 「`v` が `gate` より大きいか」の判定 1 回: `k` に回、`k + 1` に閾値が半分なら変わる回、`k + 2` に 2 倍なら変わる回
#[inline]
pub(crate) fn gate(k: usize, v: f64, gate: f64) {
    if on() {
        T.add_always(k, 1);
        if v > 0.5 * gate && v <= gate {
            T.add_always(k + 1, 1);
        } else if v > gate && v <= 2.0 * gate {
            T.add_always(k + 2, 1);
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
        T.add_always(k, t.elapsed().as_micros() as u64);
    }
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
const NS: [usize; 5] = [XB + 2, DD + 2, SOLVEUS, SOLVEUS + 1, SOLVEUS + 2];

impl Drop for LpCnt {
    fn drop(&mut self) {
        if let Some(c) = &self.c {
            for (k, &v) in c.iter().enumerate() {
                if v != 0 {
                    T.add_always(k, if NS.contains(&k) { (v + 500) / 1000 } else { v });
                }
            }
            if let Some(t) = self.t0 {
                T.add_always(self.us, t.elapsed().as_micros() as u64);
            }
        }
    }
}
