//! BFRT 付き傾き・切片二段解法。`solve_lp_dual` の唯一の LP エンジンで、presolve 後の `StdForm`
//! (構造列に真の無限境界が残っていてもいなくても)を解く。`simplex::solve_std_form_decomposed`
//! から独立な連結成分ごとに 1 回呼ばれる。`None` を返した場合(「到達しないはず」の破綻)は
//! `Status::NotSolved` として報告され、代わりに使う別ソルバーは無い。
//!
//! 以下で「論文」と書くのは『双対単体法のみによる線形最適化問題の完全な判別：傾き問題と切片問題からなる
//! 2段階法』(`paper.tex`)で、節・式・命題などの番号はその現行版に合わせてある。
//!
//! ## 記号的な `M` (M→∞)
//!
//! 無限の境界 `±inf` を数値の `±M` で切り詰める代わりに、`M` に依存する量をすべてアフィン関数
//! `base + slope * M`([`Affine1`])として持ち、比較は `(slope, base)` の辞書式比較
//! (`Affine1::cmp_lex`)で行う。十分大きい `M` での比較の符号は傾き項で決まり、傾きが等しいとき
//! だけ定数項で決まるので、任意に大きな数値の `M` を使った古典法と同じ判断を、数値的な脆さ無しに
//! 再現できる。`M` の役割は 2 つ: (1) 片側が真の無限でも非基底の構造列を何らかの境界に置けるように
//! する(全スラック初期基底をコストの符号だけで双対実行可能にし、phase 1 を不要にする — [`crash`])、
//! (2) そのような列も BFRT(境界フリップ比率テスト)でフリップできるようにする。
//!
//! どの列を `M` 追跡するかは [`delta_of`] が決める(現在は片側非有界・自由な構造列をすべて
//! フラグする。論文 5.2 節の有界化と同じく、非有界な側はすべて `M` で置き換える)。
//!
//! ## 3 段階アルゴリズム(論文 Algorithm 1)
//!
//! - **段階 A**(傾き問題、論文の式 (7)): `x_B` の `M` 係数 `x^1` だけを、境界の `M` 係数
//!   `l^1, u^1` に対して最適化する([`Phase::A`]、[`ColCache::slope_problem`])。
//!   最適値 `z^1 < 0` なら実行不能か非有界(論文の系 7.3 (i))。
//! - **段階 B**(切片問題、論文の式 (8)): `x^1` を固定し、残った境界 `l^B, u^B` に対する通常の
//!   実数値の双対単体法で定数項 `x^0` を求める([`Phase::B`]、[`ColCache::intercept_problem`])。
//! - **cleanup**([`finish`]): 人工的な `M` 側に残る非基底列を主比率テストで有限側へ移し
//!   (論文の補題 6.6)、[`polish_with_true_bounds`] が真の境界・真のコストで最終確認して解を取り出す。
//!
//! ## 主ループの構成
//!
//! 各反復は chuzr(DSE 重み付きの離基行選択。スコアは [`Score2`] で `M` の次数を考慮)→ BTRAN
//! (`rho = B^-T e_r`)→ 行方向 PRICE(`a_p = rho^T A`)→ chuzc1(比率テストの候補作成)→
//! BFRT(累積フリップ容量が行の逸脱を覆うまで候補をフリップし、Harris 型パス 2 で最終ピボットを
//! 選ぶ)→ FTRAN(`alpha = B^-1 A_q`、DSE の `tau` と融合)→ `x_B(M)`・DSE 重み・被約費用 `d` の
//! 増分更新 → Forrest-Tomlin 更新(再分解トリガ付き)、の順。主実行不能行の集合は
//! [`InfeasibleRows`] で増分維持する(超疎 chuzr)。巡回防止は停滞カウンタによる Bland 規則への
//! 切り替え(`bland_mode`)で行う(論文 6.5 節の費用摂動による辞書式規則ではない)。
//!
//! ## 前提条件(前段で保証される)
//!
//! - 構造列は真に自由(`lb == -inf` かつ `ub == +inf`)でもよい。[`delta_of`]/[`hat_lower`]/
//!   [`hat_upper`] が両側を独立に追跡する。論文の状態 `Z`(3.1 節。`NbStatus::Zero`、値 0 の非基底)は
//!   コスト 0 の自由列の初期配置([`crash`])と cleanup の場合 (A) でだけ使い、`Zero` 列は
//!   chuzc1 で常に適格(比 0)で、BFRT なしに直接ピボットされる(フリップされず、離基で
//!   作られることも無い)。旧 cleanup(`ENOMOTO_LEGACY_CLEANUP=1`)は別の自由基底変数を
//!   追い出す必要があるとき `None` で抜ける。
//! - 片側非有界の構造列は有限側がちょうど 0 になるようシフト済み(`build_std_form_presolved`)
//!   なので、`hat_u_j(M) - hat_l_j(M) = w_j + s_j*M` は `s_j*M` になる(`w_j == 0`)。
//! - スラック列(`<=`/`>=` 行の `[0, inf)`)は `M` フラグしない。真の無限側には決して置かない
//!   ([`hat_upper`] 参照)。

use super::{sparse_lu, InfeasibleRows, NbStatus, SimplexResult, StdForm, Status};
use super::basis_kernel::{ft_max_updates, FtranFuse, RefactorDue, SparsePaths, };
use crate::sparse::sparse_axpy_dense;
use std::cmp::Reverse;
use std::collections::BinaryHeap;
use crate::mip::dyncount_lp as dcl;
use crate::params::simplex::{FT_CHECK_INTERVAL, FT_MIN_PIVOT, FT_RESIDUAL_TOL, HARRIS_RATIO_TOL, MAX_ITERS_FLOOR, PRIMAL_FEAS_TOL, RESIDUAL_CHECK_MULTIPLIER, STALL_PROGRESS_EPS, STEEPEST_EDGE_FLOOR, TOL};
use crate::params::slope_intercept_dual::{CHUZC1_TOPK, CHUZC1_TOPK_MIN_CANDS, FLIP_TRACK_MIN_M, CHUZC1_FAST_PROBE, PREFETCH_DIST, PREFETCH_MIN_COLS, D_DRIFT_TOL, FT_BUMP_LU_RATIO, PLATEAU_OBJ_REL, PARTIAL_TAU_MIN_M, PIVOT_ESCALATION_STEP, SLOPE_TOL, STUCK_ROW_MIN_PIVOT, XB_CHECK_CADENCE, XB_CHECK_CADENCE_LARGE, XB_CHECK_CADENCE_LARGE_DIV, XB_CHECK_CADENCE_LARGE_M, X_B_SLOPE_NOISE, Z_SLOPE_TOL};
use crate::params::slope_intercept_dual::{
    PAR_FTRAN_MIN_DENSITY, PAR_XB_MIN_M, PAR_XB_MIN_ROWS, PAR_XB_THREADS, ROW_ERR_CAP, ROW_ERR_MULT, ROW_ERR_POOL_FRAC, ROW_INFEAS_TOL, CHUZR_HEAP_MIN_M, COMPACT_ROWS_BLOCK,
    GREATEST_IMPROVEMENT_STALL_DIVISOR, GREATEST_IMPROVEMENT_STALL_MIN, GREATEST_IMPROVEMENT_TOP_K, HANDOFF_MAX_ROUNDS, INFEASIBLE_PLATEAU_BUDGET_DIVISOR, INFEASIBLE_PLATEAU_STALL_MULT,
    LEX_REL_TOL, PRICE_COLUMN_DENSITY, SCORE2_STALL_HALFLIFE, STALL_LIMIT_MIN, STALL_LIMIT_PER_ROW, STUCK_ROW_BOOST_FACTOR, STUCK_ROW_BOOST_THRESHOLD, 
};
use crate::params::slope_intercept_dual::{DEGEN_DJ_TOL, DEGEN_SHIFT_RUN, XB_CONSISTENCY_TOL, INFEAS_GUARD_SQRT_W, NOISE_C, NOISE_MIN_SQRT_W, PIVOT_ESCALATE_BELOW_DEFAULT, PIVOT_ESCALATE_FEW_UPDATES, ROLLBACK_MAX, UNCERTIFIED_MAX};

thread_local! {
    /// 診断 `ENOMOTO_SIMPLEX_PIVLOG`: 試した軸の |alpha_r| の桁 (log10 の切り捨て、-12..=2 に丸める) ごとの数 [0..15]、
    /// FT 更新の数が 0..10 / 10..20 / 20.. のときの |alpha_r| < 1e-7 の数 [15..18]、破棄した軸の数 [18]、試した軸の数 [19]
    static PIVLOG: std::cell::RefCell<[u64; 20]> = const { std::cell::RefCell::new([0; 20]) };
}

fn pivlog_record(a: f64, upd: usize) {
    PIVLOG.with(|p| {
        let mut p = p.borrow_mut();
        let k = if a > 0.0 { (a.log10().floor() as i64).clamp(-12, 2) + 12 } else { 0 };
        p[k as usize] += 1;
        if a < 1e-7 {
            p[15 + if upd < 10 { 0 } else if upd < 20 { 1 } else { 2 }] += 1;
        }
        p[19] += 1;
    });
}

fn pivlog_tiny_skip(k: usize) {
    PIVTINY.with(|c| c.set(c.get() + k as u64));
}

thread_local! {
    /// このスレッドの求解で、`ENOMOTO_SIMPLEX_HARRIS2` が無いときに代わりに使う値 (前向きの Harris)。試作 `ENOMOTO_MIP_NODELP_PERTURB` の `h` が
    /// ノードの LP を解くあいだだけ置く ([`Harris2Scope`]。根のカットのループで置く試作 `ENOMOTO_MIP_CUT_HARRIS2` は 2026-11-18 に削除)
    pub(crate) static HARRIS2_SCOPE: std::cell::Cell<Option<&'static str>> = const { std::cell::Cell::new(None) };
}

thread_local! {
    /// 試作 `ENOMOTO_MIP_NODELP_PERTURB` (analysis/node_lp_20261106.md): 木のノードの LP を解くあいだだけ、warm start の近道でも費用を
    /// 摂動する (削除した試作 `ENOMOTO_NODE_PERTURB` と同じ処理)。0 = 使わない (既定)、1 = 費用の絶対値の種類が少ないときだけ ([`node_perturb_criterion`])、
    /// 2 = 判定なしで摂動する
    pub(crate) static NODE_PERTURB_SCOPE: std::cell::Cell<u8> = const { std::cell::Cell::new(0) };
}

/// [`HARRIS2_SCOPE`] を置き、手放すときに元へ戻す
pub(crate) struct Harris2Scope(Option<&'static str>);

impl Harris2Scope {
    pub(crate) fn new(mode: Option<&'static str>) -> Self {
        Harris2Scope(HARRIS2_SCOPE.with(|c| c.replace(mode)))
    }
}

impl Drop for Harris2Scope {
    fn drop(&mut self) {
        HARRIS2_SCOPE.with(|c| c.set(self.0));
    }
}

thread_local! {
    /// 診断 `ENOMOTO_SIMPLEX_PIVLOG`: 試作 `ENOMOTO_SIMPLEX_TINY_SKIP` で外した候補の数
    static PIVTINY: std::cell::Cell<u64> = const { std::cell::Cell::new(0) };
}

/// 診断 `ENOMOTO_SIMPLEX_PIVLOG`: `ENOMOTO_SIMPLEX_TINY_SKIP` で外した候補の数を取り出して 0 に戻す。
pub(crate) fn pivtiny_take() -> u64 {
    PIVTINY.with(|c| c.replace(0))
}

fn pivlog_widened() {
    PIVWIDE.with(|c| c.set(c.get() + 1));
}

thread_local! {
    /// 診断 `ENOMOTO_SIMPLEX_PIVLOG`: 試作 `ENOMOTO_SIMPLEX_HARRIS_WIDE` で窓を広げて軸を変えた回数
    static PIVWIDE: std::cell::Cell<u64> = const { std::cell::Cell::new(0) };
}

/// 診断 `ENOMOTO_SIMPLEX_PIVLOG`: 窓を広げて軸を変えた回数を取り出して 0 に戻す。
pub(crate) fn pivwide_take() -> u64 {
    PIVWIDE.with(|c| c.replace(0))
}

fn pivlog_discard() {
    PIVLOG.with(|p| p.borrow_mut()[18] += 1);
}

/// 診断 `ENOMOTO_SIMPLEX_PIVLOG` の数を取り出して 0 に戻す。
pub(crate) fn pivlog_take() -> [u64; 20] {
    PIVLOG.with(|p| std::mem::take(&mut *p.borrow_mut()))
}

/// 診断 `ENOMOTO_DIAG_FTRANKIND=K` (analysis/rootlp5_20261229 の 6 節): `K` 反復ごとに、融合した FTRAN の 3 本 (入る列・DSE の `tau`・
/// 境界の反転) を、写した因子で 1 本ずつ解き直して計る。本体の因子・値・時計には触らないので道筋は変わらない。
/// `ENOMOTO_DEBUG_LU_TINYCNT` を併用すると `U` 段で触った要素数も出る
mod ftran_kind {
    use super::sparse_lu::{tiny_cnt_ftran, FtLu, GpScratch};
    use std::time::Instant;
    /// [回数, 右辺の非零, 結果の非零, うち 1e-14 超, 超疎の ns, 全走査の ns, U の起点, うち屑, U の要素, うち屑の分]
    #[derive(Default)]
    struct Acc {
        kind: [[f64; 10]; 3],
        shape: [f64; 4],
        fused_ns: f64,
        n: f64,
    }
    thread_local!(static ACC: std::cell::RefCell<Acc> = std::cell::RefCell::new(Acc::default()));

    pub(super) fn every() -> usize {
        static V: std::sync::OnceLock<usize> = std::sync::OnceLock::new();
        *V.get_or_init(|| env_str!("ENOMOTO_DIAG_FTRANKIND").and_then(|v| v.parse().ok()).unwrap_or(0))
    }

    #[cold]
    #[inline(never)]
    pub(super) fn sample(lu: &FtLu, m: usize, col: &[(usize, f64)], rho: &[f64], flip: Option<&[f64]>, fused_ns: usize) {
        let lu = lu.clone();
        let sp = |v: &[f64]| -> Vec<(usize, f64)> { v.iter().enumerate().filter(|x| *x.1 != 0.0).map(|(i, &x)| (i, x)).collect() };
        let rhs = [Some(col.to_vec()), Some(sp(rho)), flip.map(sp)];
        let (mut scratch, mut out, mut gp) = (vec![0.0; m], vec![0.0; m], GpScratch::new(m));
        ACC.with(|a| {
            let mut a = a.borrow_mut();
            a.n += 1.0;
            a.fused_ns += fused_ns as f64;
            for (s, v) in a.shape.iter_mut().zip(lu.diag_shape()) {
                *s += v as f64;
            }
            for (k, b) in rhs.iter().enumerate() {
                let Some(b) = b else { continue };
                let mut ns = [0.0; 2];
                let mut cnt = [0u64; 4];
                for (h, t) in ns.iter_mut().enumerate() {
                    gp.u_hyper = h == 0;
                    // 1 回目はキャッシュを温めるだけ
                    for rep in 0..2 {
                        let c0 = tiny_cnt_ftran();
                        let t0 = Instant::now();
                        lu.solve_sparse_into_hyper(b, &mut scratch, &mut gp, &mut out);
                        *t = t0.elapsed().as_nanos() as f64;
                        if h == 0 && rep == 0 {
                            let c1 = tiny_cnt_ftran();
                            for i in 0..4 {
                                cnt[i] = c1[i] - c0[i];
                            }
                        }
                    }
                }
                let nz = out.iter().filter(|v| **v != 0.0).count();
                let big = out.iter().filter(|v| v.abs() > 1e-14).count();
                let add = [1.0, b.len() as f64, nz as f64, big as f64, ns[0], ns[1], cnt[0] as f64, cnt[1] as f64, cnt[2] as f64, cnt[3] as f64];
                for (x, y) in a.kind[k].iter_mut().zip(add) {
                    *x += y;
                }
            }
        });
    }

    pub(super) fn report(m: usize) {
        let a = ACC.with(|a| std::mem::take(&mut *a.borrow_mut()));
        if a.n == 0.0 {
            return;
        }
        let s = a.shape.map(|v| v / a.n);
        eprintln!("FTRANKIND m {m} samples {} fused_us {:.1} nnz_L {:.0} nnz_U {:.0} nnz_R {:.0} n_R {:.1}", a.n, a.fused_ns / a.n / 1e3, s[0], s[1], s[2], s[3]);
        for (name, k) in ["aq", "dse", "bfrt"].iter().zip(&a.kind) {
            if k[0] > 0.0 {
                let p = |i: usize| k[i] / k[0];
                eprintln!("FTRANKIND {name} n {} rhs {:.1} nnz {:.1} big {:.1} hyper_us {:.1} full_us {:.1} u_src {:.0} u_src_tiny {:.0} u_el {:.0} u_el_tiny {:.0}", k[0], p(1), p(2), p(3), p(4) / 1e3, p(5) / 1e3, p(6), p(7), p(8), p(9));
            }
        }
    }
}

/// `ENOMOTO_PROF_PHASES_EXT` 診断用のフェーズ別計時カウンタ(`simplex::prof_phases` の拡張版)。
/// [`solve_slope_intercept_dual`] の主ループの時間がどこで使われるかを測る。値はすべてナノ秒または
/// 回数の累計で、`reset` で 0 に戻し `report` で標準エラーに出力する。制御フローには使わない。
mod prof_phases {
    use std::sync::atomic::AtomicUsize;
    /// ピボット行 BTRAN(`rho_p`)の累計時間。
    pub(super) static BTRAN: AtomicUsize = AtomicUsize::new(0);
    /// 結果密度の判定だけで密経路に回した FTRAN の数(入力は疎で、入力判定だけなら
    /// Gilbert-Peierls 経路に行ったもの)。0 なら密度判定は一度も効いていない。
    pub(super) static DENSITY_GATE_FTRANS: AtomicUsize = AtomicUsize::new(0);
    /// 入る列の FTRAN の、最後に更新した時点の結果密度の移動平均(`m` に対する千分率)。
    pub(super) static DENSITY_COL_AQ_PPT: AtomicUsize = AtomicUsize::new(0);
    /// BFRT 結合フリップの FTRAN の結果密度の移動平均(千分率)。
    pub(super) static DENSITY_BFRT_PPT: AtomicUsize = AtomicUsize::new(0);
    /// PRICE の累計時間。
    pub(super) static PRICE: AtomicUsize = AtomicUsize::new(0);
    /// chuzr(離基行選択)の累計時間。
    pub(super) static CHUZR: AtomicUsize = AtomicUsize::new(0);
    /// chuzc1(候補作成)の累計時間。
    pub(super) static CHUZC1: AtomicUsize = AtomicUsize::new(0);
    /// BFRT(歩進・パス 2・フリップ)の累計時間。
    pub(super) static BFRT: AtomicUsize = AtomicUsize::new(0);
    /// 入る列の FTRAN の累計時間。
    pub(super) static FTRAN: AtomicUsize = AtomicUsize::new(0);
    /// `x_B(M)` 更新の累計時間。
    pub(super) static XB_UPDATE: AtomicUsize = AtomicUsize::new(0);
    /// DSE 重み更新の累計時間。
    pub(super) static DSE_UPDATE: AtomicUsize = AtomicUsize::new(0);
    /// 双対値 `d` の更新の累計時間。
    pub(super) static DUAL_UPDATE: AtomicUsize = AtomicUsize::new(0);
    /// Forrest-Tomlin 更新の累計時間。
    pub(super) static FT_UPDATE: AtomicUsize = AtomicUsize::new(0);
    /// 再分解(と再同期)の累計時間。
    pub(super) static REFACTOR: AtomicUsize = AtomicUsize::new(0);
    /// 再分解の回数。
    pub(super) static REFACTOR_COUNT: AtomicUsize = AtomicUsize::new(0);
    /// 原因別の再分解回数: updateVerify によるピボット破棄。
    pub(super) static REFACTOR_CAUSE_VERIFY: AtomicUsize = AtomicUsize::new(0);
    /// 原因別: `FtLu::try_update` が確定済みピボットを拒否(対角が `FT_MIN_PIVOT` 未満)。
    pub(super) static REFACTOR_CAUSE_TRY_UPDATE: AtomicUsize = AtomicUsize::new(0);
    /// 原因別: eta ファイルのフィルが上限(`FT_BUMP_LIMIT_FACTOR * m`)超過。
    pub(super) static REFACTOR_CAUSE_BUMP: AtomicUsize = AtomicUsize::new(0);
    /// 原因別: `x_B(M)` の残差ドリフト(`XB_DRIFT_TOL`)。
    pub(super) static REFACTOR_CAUSE_DRIFT: AtomicUsize = AtomicUsize::new(0);
    /// 原因別: `d` のドリフト(`D_DRIFT_TOL`)。
    pub(super) static REFACTOR_CAUSE_D_DRIFT: AtomicUsize = AtomicUsize::new(0);
    /// 原因別: `pivot_grossly_inconsistent`(PRICE と FTRAN のピボット要素の桁違いの不一致)。
    pub(super) static REFACTOR_CAUSE_ILLCOND: AtomicUsize = AtomicUsize::new(0);
    /// 原因別: トリガ (4)、FT 更新回数の上限(`ft_max_updates`)。通常は常に 0 のはず。
    pub(super) static REFACTOR_CAUSE_MAX_UPDATES: AtomicUsize = AtomicUsize::new(0);
    /// 原因別: 更新済みの分解から `Infeasible` を結論しないためのやり直し。
    pub(super) static REFACTOR_CAUSE_INFEAS_CHECK: AtomicUsize = AtomicUsize::new(0);
    /// 原因別: トリガ (5)、分解と求解の手間の釣り合い。
    pub(super) static REFACTOR_CAUSE_CLOCK: AtomicUsize = AtomicUsize::new(0);
    /// 求解中の `lu.update_count()` の最大値(`fetch_max`)。`FT_MAX_UPDATES_FACTOR` の較正用。
    pub(super) static MAX_UPDATE_STREAK: AtomicUsize = AtomicUsize::new(0);
    /// 主ループの反復数。
    pub(super) static ITERS: AtomicUsize = AtomicUsize::new(0);
    /// 実ピボット前にフリップした候補数(`best_idx`)の累計(平均 BFRT バッチサイズ用)。
    pub(super) static BFRT_FLIPS: AtomicUsize = AtomicUsize::new(0);
    /// 各反復の chuzr 開始時の実行不能行プールの大きさの累計。
    pub(super) static INFEASIBLE_POOL: AtomicUsize = AtomicUsize::new(0);
    /// 入る列 `q` がピボット前に自分の `M` 側にあった回数(M フラグ列が `M` 側を離れる唯一の経路)。
    pub(super) static M_EXIT: AtomicUsize = AtomicUsize::new(0);
    /// Harris パス 2 の窓に、選ばれなかった `M` 側の候補があった回数。
    pub(super) static HARRIS_WINDOW_M_MISS: AtomicUsize = AtomicUsize::new(0);
    /// BFRT フリップで列が `M` 側へ移った回数。
    pub(super) static M_ENTER_VIA_FLIP: AtomicUsize = AtomicUsize::new(0);
    /// 入る列の被約費用がほぼ 0 だった(退化)ピボットの数。
    pub(super) static DEGENERATE_PIVOTS: AtomicUsize = AtomicUsize::new(0);
    /// Harris パス 2 の窓の大きさの累計(`ITERS` で割って平均)。
    pub(super) static HARRIS_WINDOW_SIZE_SUM: AtomicUsize = AtomicUsize::new(0);
    /// 実行不能行プールが前反復より大きくなった回数。
    pub(super) static POOL_GREW: AtomicUsize = AtomicUsize::new(0);
    /// 実行不能行プールが前反復より小さくなった回数。
    pub(super) static POOL_SHRANK: AtomicUsize = AtomicUsize::new(0);
    /// 実行不能行プールの大きさが前反復と同じだった回数。
    pub(super) static POOL_SAME: AtomicUsize = AtomicUsize::new(0);
    /// 診断 (analysis/rootlp_iter_20261211 の 13 節): `x_B` の更新での入る列の結果 a_q の非零の数の和・フリップの結果の非零の数の和・
    /// 非零行の一覧を使った回数・遅延ヒープで CHUZR を決めた回数
    pub(super) static XB_ALPHA_NNZ: AtomicUsize = AtomicUsize::new(0);
    pub(super) static XB_FLIP_NNZ: AtomicUsize = AtomicUsize::new(0);
    pub(super) static XB_LIST_USED: AtomicUsize = AtomicUsize::new(0);
    pub(super) static CHUZR_HEAP_USED: AtomicUsize = AtomicUsize::new(0);
    /// 選ばれた行について、維持している DSE 重みと真の値 `‖rho‖^2` を比較した回数。
    pub(super) static DSE_CHECKED: AtomicUsize = AtomicUsize::new(0);
    /// DSE 重みの相対誤差が 1% 未満だった回数。
    pub(super) static DSE_ERR_LT_1PCT: AtomicUsize = AtomicUsize::new(0);
    /// 相対誤差が 1% 以上 10% 未満だった回数。
    pub(super) static DSE_ERR_LT_10PCT: AtomicUsize = AtomicUsize::new(0);
    /// 相対誤差が 10% 以上 100% 未満だった回数。
    pub(super) static DSE_ERR_LT_100PCT: AtomicUsize = AtomicUsize::new(0);
    /// 相対誤差が 100% 以上だった回数。
    pub(super) static DSE_ERR_GE_100PCT: AtomicUsize = AtomicUsize::new(0);
    /// (`ENOMOTO_PROF_PHASES_EXT_WORK=1` のみ)`rho_p` の非ゼロ数の累計。
    pub(super) static STAT_RHO_NNZ: AtomicUsize = AtomicUsize::new(0);
    /// (WORK)PRICE の内側ループで訪れた要素数の累計。
    pub(super) static STAT_PRICE_ENTRIES: AtomicUsize = AtomicUsize::new(0);
    /// (WORK)PRICE が触れた列数の累計。
    pub(super) static STAT_TOUCHED: AtomicUsize = AtomicUsize::new(0);
    /// (WORK)PRICE が触れた列のうち非基底列の数の累計。
    pub(super) static STAT_TOUCHED_NONBASIC: AtomicUsize = AtomicUsize::new(0);
    /// (WORK)chuzc1 の候補数の累計。
    pub(super) static STAT_CANDS: AtomicUsize = AtomicUsize::new(0);
    /// (WORK)`alpha_q` の非ゼロ数の累計。
    pub(super) static STAT_ALPHA_NNZ: AtomicUsize = AtomicUsize::new(0);
    /// (WORK)DSE の `tau` の非ゼロ数の累計。
    pub(super) static STAT_TAU_NNZ: AtomicUsize = AtomicUsize::new(0);
    /// 融合しない場合の DSE `tau` FTRAN の累計時間(`DSE_UPDATE` の一部)。
    pub(super) static DSE_FTRAN: AtomicUsize = AtomicUsize::new(0);
    /// chuzc1 のヒープ構築の累計時間。
    pub(super) static CHUZC1_HEAP: AtomicUsize = AtomicUsize::new(0);
    /// 行数 `m`(作業量の出力用)。
    pub(super) static STAT_M: AtomicUsize = AtomicUsize::new(0);
    /// (WORK)PRICE で訪れた要素のうち非基底列のものの累計。
    pub(super) static STAT_PRICE_ENTRIES_NB: AtomicUsize = AtomicUsize::new(0);
    /// 全カウンタを 0 に戻す(求解の開始時に呼ぶ)。
    pub(super) fn reset() {
        use std::sync::atomic::Ordering::Relaxed;
        for c in [&XB_ALPHA_NNZ, &XB_FLIP_NNZ, &XB_LIST_USED, &CHUZR_HEAP_USED] {
            c.store(0, Relaxed);
        }
        for c in [
            &BTRAN,
            &PRICE,
            &CHUZR,
            &CHUZC1,
            &BFRT,
            &FTRAN,
            &XB_UPDATE,
            &DSE_UPDATE,
            &DUAL_UPDATE,
            &FT_UPDATE,
            &REFACTOR,
            &REFACTOR_COUNT,
            &REFACTOR_CAUSE_VERIFY,
            &REFACTOR_CAUSE_TRY_UPDATE,
            &REFACTOR_CAUSE_BUMP,
            &REFACTOR_CAUSE_DRIFT,
            &REFACTOR_CAUSE_D_DRIFT,
            &REFACTOR_CAUSE_ILLCOND,
            &REFACTOR_CAUSE_MAX_UPDATES,
            &REFACTOR_CAUSE_INFEAS_CHECK,
            &REFACTOR_CAUSE_CLOCK,
            &MAX_UPDATE_STREAK,
            &ITERS,
            &BFRT_FLIPS,
            &INFEASIBLE_POOL,
            &M_EXIT,
            &HARRIS_WINDOW_M_MISS,
            &M_ENTER_VIA_FLIP,
            &DEGENERATE_PIVOTS,
            &HARRIS_WINDOW_SIZE_SUM,
            &POOL_GREW,
            &POOL_SHRANK,
            &POOL_SAME,
            &DSE_CHECKED,
            &DSE_ERR_LT_1PCT,
            &DSE_ERR_LT_10PCT,
            &DSE_ERR_LT_100PCT,
            &DSE_ERR_GE_100PCT,
            &STAT_RHO_NNZ,
            &STAT_PRICE_ENTRIES,
            &STAT_TOUCHED,
            &STAT_TOUCHED_NONBASIC,
            &STAT_CANDS,
            &STAT_ALPHA_NNZ,
            &STAT_TAU_NNZ,
            &DSE_FTRAN,
            &CHUZC1_HEAP,
            &STAT_M,
            &STAT_PRICE_ENTRIES_NB,
            &DENSITY_GATE_FTRANS,
            &DENSITY_COL_AQ_PPT,
            &DENSITY_BFRT_PPT,
        ] {
            c.store(0, Relaxed);
        }
    }

    /// `simplex::solve_lp_dual` の `PROF_PHASES` と同じ形式の報告を標準エラーに出力する
    /// (行単位で比較できる)。`wall_ns` は求解全体の経過時間(ナノ秒)。
    pub(super) fn report(wall_ns: usize) {
        use std::sync::atomic::Ordering::Relaxed;
        let iters = ITERS.load(Relaxed).max(1);
        let phases: [(&str, usize); 10] = [
            ("btran(rho_p)", BTRAN.load(Relaxed)),
            ("price", PRICE.load(Relaxed)),
            ("chuzr", CHUZR.load(Relaxed)),
            ("chuzc1", CHUZC1.load(Relaxed)),
            ("bfrt", BFRT.load(Relaxed)),
            ("ftran", FTRAN.load(Relaxed)),
            ("xb_update", XB_UPDATE.load(Relaxed)),
            ("dse_update", DSE_UPDATE.load(Relaxed)),
            ("dual_update", DUAL_UPDATE.load(Relaxed)),
            ("ft_update", FT_UPDATE.load(Relaxed)),
        ];
        let accounted: usize = phases.iter().map(|&(_, ns)| ns).sum::<usize>() + REFACTOR.load(Relaxed);
        eprintln!(
            "PROF_PHASES_EXT wall={:.3}ms iters={iters} ({:.1}us/iter) accounted={:.1}% of wall refactor_count={} (verify={} try_update={} bump={} drift={} d_drift={} illcond={} max_updates={} infeas_check={} clock={}) max_update_streak={}",
            wall_ns as f64 / 1e6,
            wall_ns as f64 / 1e3 / iters as f64,
            100.0 * accounted as f64 / wall_ns.max(1) as f64,
            REFACTOR_COUNT.load(Relaxed),
            REFACTOR_CAUSE_VERIFY.load(Relaxed),
            REFACTOR_CAUSE_TRY_UPDATE.load(Relaxed),
            REFACTOR_CAUSE_BUMP.load(Relaxed),
            REFACTOR_CAUSE_DRIFT.load(Relaxed),
            REFACTOR_CAUSE_D_DRIFT.load(Relaxed),
            REFACTOR_CAUSE_ILLCOND.load(Relaxed),
            REFACTOR_CAUSE_MAX_UPDATES.load(Relaxed),
            REFACTOR_CAUSE_INFEAS_CHECK.load(Relaxed),
            REFACTOR_CAUSE_CLOCK.load(Relaxed),
            MAX_UPDATE_STREAK.load(Relaxed)
        );
        eprintln!(
            "  dse_ftran(unfused)={:.1}us/iter chuzc1_heap={:.1}us/iter",
            DSE_FTRAN.load(Relaxed) as f64 / 1e3 / iters as f64,
            CHUZC1_HEAP.load(Relaxed) as f64 / 1e3 / iters as f64
        );
        if STAT_M.load(Relaxed) != 0 && STAT_RHO_NNZ.load(Relaxed) != 0 {
            eprintln!(
                "  work/iter (m={}): rho_nnz={:.1} price_entries={:.1} (nonbasic {:.1}) touched={:.1} touched_nonbasic={:.1} cands={:.1} alpha_nnz={:.1} tau_nnz={:.1}",
                STAT_M.load(Relaxed),
                STAT_RHO_NNZ.load(Relaxed) as f64 / iters as f64,
                STAT_PRICE_ENTRIES.load(Relaxed) as f64 / iters as f64,
                STAT_PRICE_ENTRIES_NB.load(Relaxed) as f64 / iters as f64,
                STAT_TOUCHED.load(Relaxed) as f64 / iters as f64,
                STAT_TOUCHED_NONBASIC.load(Relaxed) as f64 / iters as f64,
                STAT_CANDS.load(Relaxed) as f64 / iters as f64,
                STAT_ALPHA_NNZ.load(Relaxed) as f64 / iters as f64,
                STAT_TAU_NNZ.load(Relaxed) as f64 / iters as f64
            );
        }
        eprintln!(
            "  avg_bfrt_flips/iter={:.3} avg_infeasible_pool/iter={:.1}",
            BFRT_FLIPS.load(Relaxed) as f64 / iters as f64,
            INFEASIBLE_POOL.load(Relaxed) as f64 / iters as f64
        );
        eprintln!(
            "  xb_alpha_nnz/iter={:.1} xb_flip_nnz/iter={:.1} xb_list_used={:.1}% chuzr_heap_used={:.1}%",
            XB_ALPHA_NNZ.load(Relaxed) as f64 / iters as f64,
            XB_FLIP_NNZ.load(Relaxed) as f64 / iters as f64,
            100.0 * XB_LIST_USED.load(Relaxed) as f64 / iters as f64,
            100.0 * CHUZR_HEAP_USED.load(Relaxed) as f64 / iters as f64
        );
        {
            // ピボット順の再利用(`sparse_lu::factorize_reusing`): 試行回数・採用回数・試行時間・
            // 記録されたピボット行が数値的に空で選び直した段の数など。
            use crate::simplex::sparse_lu;
            let attempts = sparse_lu::PROF_REBUILD_ATTEMPTS.load(Relaxed);
            let accepted = sparse_lu::PROF_REBUILD_ACCEPTED.load(Relaxed);
            eprintln!(
                "  pivot_order_reuse: attempts={attempts} accepted={accepted} ({:.1}%) attempt_time={:.3}ms row_repicks={} fail(singular={} fill={}) backoff_skips={} nnz_reuse_avg={:.0} nnz_full_avg={:.0}",
                100.0 * accepted as f64 / attempts.max(1) as f64,
                sparse_lu::PROF_REBUILD_NS.load(Relaxed) as f64 / 1e6,
                sparse_lu::PROF_REBUILD_ROW_REPICKS.load(Relaxed),
                sparse_lu::PROF_REBUILD_FAIL_SINGULAR.load(Relaxed),
                sparse_lu::PROF_REBUILD_FAIL_FILL.load(Relaxed),
                sparse_lu::PROF_REBUILD_BACKOFF_SKIPS.load(Relaxed),
                sparse_lu::PROF_REBUILD_ACCEPTED_NNZ.load(Relaxed) as f64 / accepted.max(1) as f64,
                sparse_lu::PROF_FULL_NNZ.load(Relaxed) as f64
                    / sparse_lu::PROF_FULL_COUNT.load(Relaxed).max(1) as f64,
            );
            eprintln!(
                "  lu_dense_switch: count={} rows={}",
                sparse_lu::PROF_DENSE_SWITCH.load(Relaxed),
                sparse_lu::PROF_DENSE_SWITCH_ROWS.load(Relaxed),
            );
        }
        eprintln!(
            "  density_gate_ftrans={} final_expected_density col_aq={:.3} bfrt={:.3}",
            DENSITY_GATE_FTRANS.load(Relaxed),
            DENSITY_COL_AQ_PPT.load(Relaxed) as f64 / 1000.0,
            DENSITY_BFRT_PPT.load(Relaxed) as f64 / 1000.0
        );
        {
            use super::super::sparse_lu as lu;
            eprintln!(
                "  btran_l scatter={} gather={}",
                lu::PROF_BTRAN_L_SCATTER.load(Relaxed),
                lu::PROF_BTRAN_L_GATHER.load(Relaxed),
            );
            let bp: Vec<usize> = lu::PROF_BTRAN_PATH.iter().map(|a| a.load(Relaxed)).collect();
            let nb = (bp[0] + bp[1] + bp[2] + bp[3] + bp[4]).max(1) as f64;
            eprintln!(
                "  btran_path no_hyper={} u_abort={} dense_reta={} hyper_ok={} l_abort={} calls={} avg_density={:.5} avg_result={:.5}",
                bp[0], bp[1], bp[2], bp[3], bp[4], nb, bp[5] as f64 / 1e6 / nb, bp[6] as f64 / 1e6 / nb
            );
            // Markowitz ピボット探索のカウンタ(`ENOMOTO_PROF_TRIANGULAR` で `lu.rs` の走査タイマーが有効)。
            let steps = lu::PROF_TOTAL_STEPS.load(Relaxed);
            eprintln!(
                "  pivot_search steps={steps} search_limit_hits={} ({:.1}%) candidates={} (avg {:.2}/step) scan={:.3}ms",
                lu::PROF_SEARCH_LIMIT_STEPS.load(Relaxed),
                100.0 * lu::PROF_SEARCH_LIMIT_STEPS.load(Relaxed) as f64 / steps.max(1) as f64,
                lu::PROF_SEARCH_CANDIDATES.load(Relaxed),
                lu::PROF_SEARCH_CANDIDATES.load(Relaxed) as f64 / steps.max(1) as f64,
                lu::PROF_BUCKET_SCAN_NS.load(Relaxed) as f64 / 1e6,
            );
            // `docs/lu_comparison_enomoto_vs_highs.md` §2.4: 増分 `colFixMax` で省けたはずの作業量と、この求解のピボット閾値が初期値から
            // 変わったか(段階的引き上げの有無)。
            eprintln!(
                "  col_max_abs rescan_entries={} pivot_threshold={} (escalations={})",
                lu::PROF_COLMAX_RESCAN_ENTRIES.load(Relaxed),
                lu::pivot_threshold(),
                lu::PROF_PIVOT_ESCALATIONS.load(Relaxed),
            );
        }
        eprintln!(
            "  m_exit(q_was_m)={} harris_window_m_miss={} m_enter_via_flip={}",
            M_EXIT.load(Relaxed),
            HARRIS_WINDOW_M_MISS.load(Relaxed),
            M_ENTER_VIA_FLIP.load(Relaxed)
        );
        eprintln!(
            "  degenerate_pivots={} ({:.1}% of iters) avg_harris_window_size={:.3}",
            DEGENERATE_PIVOTS.load(Relaxed),
            100.0 * DEGENERATE_PIVOTS.load(Relaxed) as f64 / iters as f64,
            HARRIS_WINDOW_SIZE_SUM.load(Relaxed) as f64 / iters as f64
        );
        eprintln!(
            "  pool_grew={} ({:.1}%) pool_shrank={} ({:.1}%) pool_same={} ({:.1}%)",
            POOL_GREW.load(Relaxed),
            100.0 * POOL_GREW.load(Relaxed) as f64 / iters as f64,
            POOL_SHRANK.load(Relaxed),
            100.0 * POOL_SHRANK.load(Relaxed) as f64 / iters as f64,
            POOL_SAME.load(Relaxed),
            100.0 * POOL_SAME.load(Relaxed) as f64 / iters as f64
        );
        let dse_checked = DSE_CHECKED.load(Relaxed).max(1);
        eprintln!(
            "  dse_rel_err: checked={} <1%={:.1}% <10%={:.1}% <100%={:.1}% >=100%={:.1}%",
            DSE_CHECKED.load(Relaxed),
            100.0 * DSE_ERR_LT_1PCT.load(Relaxed) as f64 / dse_checked as f64,
            100.0 * DSE_ERR_LT_10PCT.load(Relaxed) as f64 / dse_checked as f64,
            100.0 * DSE_ERR_LT_100PCT.load(Relaxed) as f64 / dse_checked as f64,
            100.0 * DSE_ERR_GE_100PCT.load(Relaxed) as f64 / dse_checked as f64
        );
        for (name, ns) in phases {
            eprintln!(
                "  {name:20} {:8.3}ms  {:5.1}% of wall  {:.3}us/iter",
                ns as f64 / 1e6,
                100.0 * ns as f64 / wall_ns.max(1) as f64,
                ns as f64 / 1e3 / iters as f64
            );
        }
        eprintln!(
            "  {:20} {:8.3}ms  {:5.1}% of wall  {:.3}us/iter",
            "refactor",
            REFACTOR.load(Relaxed) as f64 / 1e6,
            100.0 * REFACTOR.load(Relaxed) as f64 / wall_ns.max(1) as f64,
            REFACTOR.load(Relaxed) as f64 / 1e3 / iters as f64
        );
    }
}

/// `$enabled` が真なら `$body` の実行時間(ナノ秒)を計測して `$counter` に加算し、`$body` の値を
/// 返す(`simplex.rs` の `timed!` と同じもの。モジュール境界をまたいで共有していない)。
/// `$enabled` は反復ごとに一度読んだ `bool`。
macro_rules! timed {
    ($enabled:expr, $counter:expr, $body:expr) => {{
        if $enabled {
            let __t0 = std::time::Instant::now();
            let __r = $body;
            $counter.fetch_add(__t0.elapsed().as_nanos() as usize, std::sync::atomic::Ordering::Relaxed);
            __r
        } else {
            $body
        }
    }};
}

/// テスト専用の計測: cleanup 補題で実際に行った基底交換(`finish` の「塞ぐ行あり」分岐)の
/// 回数を数え、単体テストがその経路を通ったことを確かめられるようにする。
///
/// テストは並列実行されるので(プロセス全体のカウンタだと他のテストの値が混ざる)、
/// スレッドごとのカウンタを `AtomicUsize` と同じ `load`/`fetch_add` の形で提供する。
#[cfg(test)]
pub(crate) struct ThreadLocalCounter;
#[cfg(test)]
thread_local! {
    /// このスレッドでの cleanup ピボット数。
    static CLEANUP_PIVOTS_TL: std::cell::Cell<usize> = const { std::cell::Cell::new(0) };
}
#[cfg(test)]
impl ThreadLocalCounter {
    /// 現在の値を返す(`Ordering` は無視)。
    pub(crate) fn load(&self, _: std::sync::atomic::Ordering) -> usize {
        CLEANUP_PIVOTS_TL.with(|c| c.get())
    }
    /// `v` を加算し、加算前の値を返す(`Ordering` は無視)。
    pub(crate) fn fetch_add(&self, v: usize, _: std::sync::atomic::Ordering) -> usize {
        CLEANUP_PIVOTS_TL.with(|c| {
            let old = c.get();
            c.set(old + v);
            old
        })
    }
}
/// テスト専用: cleanup 補題の基底交換回数(スレッドごと)。
#[cfg(test)]
pub(crate) static CLEANUP_PIVOTS: ThreadLocalCounter = ThreadLocalCounter;

/// テスト専用の計測: BFRT の歩進が実ピボットの前にフリップした候補数の累計(全求解・全反復)。
/// 結合フリップによる `x_B(M)` の増分更新が実際に仕事をしたことを単体テストで確かめるために使う。
#[cfg(test)]
pub(crate) static COMBINED_FLIP_COUNT: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);

/// `x_B(M)` の傾き成分 `v` が [`X_B_SLOPE_NOISE`] 未満なら 0 に丸める(LU/更新の雑音を消す)。
#[inline]
fn snap_slope(v: f64) -> f64 {
    if v.abs() < tunable!("ENOMOTO_T_X_B_SLOPE_NOISE", X_B_SLOPE_NOISE, f64) {
        0.0
    } else {
        v
    }
}

/// スライスの全要素に [`snap_slope`] を適用する。
#[inline]
fn snap_slopes(v: &mut [f64]) {
    for x in v.iter_mut() {
        *x = snap_slope(*x);
    }
}

/// `base + slope * M`(`M -> +∞` の概念上の値で、数値を代入することは無い)。比較はすべて
/// `(slope, base)` の辞書式で行う(モジュール先頭の説明参照)。
#[derive(Clone, Copy, Debug)]
struct Affine1 {
    /// `M` に依存しない定数項。
    base: f64,
    /// `M` の係数。
    slope: f64,
}

impl Affine1 {
    /// 0(定数項・係数とも 0)。
    const ZERO: Affine1 = Affine1 { base: 0.0, slope: 0.0 };

    /// `base + slope * M` を作る。
    #[inline]
    fn new(base: f64, slope: f64) -> Self {
        Affine1 { base, slope }
    }

    /// 論文の `≻`(6.1 節): `(slope, base)` を辞書式に比較する。十分大きい任意の `M` について
    /// `self.value(M) > other.value(M)` のときちょうど `Greater` を返す。
    ///
    /// 両成分とも完全一致ではなく相対許容誤差 [`LEX_REL_TOL`] で比較する(尺度は
    /// `max(|a|, |b|, 1)`): 数学的に等しい 2 つの値(例: 行の逸脱と BFRT の累積フリップ容量)は
    /// LU 求解と容量の和という別経路で計算され、数 ULP ずれるため。
    #[inline]
    fn cmp_lex(&self, other: &Affine1) -> std::cmp::Ordering {
        let slope_scale = self.slope.abs().max(other.slope.abs()).max(1.0);
        let slope_diff = self.slope - other.slope;
        if slope_diff.abs() > LEX_REL_TOL * slope_scale {
            return if slope_diff > 0.0 { std::cmp::Ordering::Greater } else { std::cmp::Ordering::Less };
        }
        let base_scale = self.base.abs().max(other.base.abs()).max(1.0);
        let base_diff = self.base - other.base;
        if base_diff.abs() > LEX_REL_TOL * base_scale {
            if base_diff > 0.0 { std::cmp::Ordering::Greater } else { std::cmp::Ordering::Less }
        } else {
            std::cmp::Ordering::Equal
        }
    }

    /// `self.cmp_lex(&Affine1::ZERO) == Ordering::Greater` と正確に同じ判定を、`other == 0` の場合に
    /// 許容誤差の計算を畳み込んで行う(主実行可能性の再判定ごとに 2 回呼ばれるホットパス)。
    /// 0 との比較では傾きの判定は `LEX_REL_TOL < |s| < inf` に帰着し(`|s| = inf` と NaN は偽)、
    /// 定数項も同様で、`Greater` には決め手となった成分が正であることも必要。
    #[inline]
    fn gt_zero(&self) -> bool {
        let sa = self.slope.abs();
        if sa > LEX_REL_TOL && sa < f64::INFINITY {
            return self.slope > 0.0;
        }
        self.base > LEX_REL_TOL && self.base < f64::INFINITY
    }

    /// 成分ごとの和。
    #[inline]
    fn add(self, other: Affine1) -> Affine1 {
        Affine1::new(self.base + other.base, self.slope + other.slope)
    }

    /// 成分ごとの差。
    #[inline]
    fn sub(self, other: Affine1) -> Affine1 {
        Affine1::new(self.base - other.base, self.slope - other.slope)
    }

    /// スカラー倍(`k` 倍)。
    #[inline]
    fn scale(self, k: f64) -> Affine1 {
        Affine1::new(self.base * k, self.slope * k)
    }
}

/// BFRT の累積フリップ容量 `cum` が行の逸脱 `w_r` に追いついた(覆った)か、つまり歩進をここで
/// 止めるべきかを返す。[`Affine1::cmp_lex`] と同じ辞書式比較だが、定数項の許容誤差を
/// この行の基底値の大きさ `x_b_base_r` で尺度付けする(`PRIMAL_FEAS_TOL * max(|w_r.base|,
/// |x_b_base_r|, 1)`)。FT のドリフト検査は再分解間に `x_B` の誤差を `XB_DRIFT_TOL_MAX` まで
/// 許すので、値の大きい行では固定の絶対許容誤差だと通常の丸めが解消不能な不足に見えるため。
#[inline]
fn bfrt_reached(w_r: Affine1, cum: Affine1, x_b_base_r: f64) -> bool {
    let slope_scale = w_r.slope.abs().max(cum.slope.abs()).max(1.0);
    let slope_diff = w_r.slope - cum.slope;
    if slope_diff.abs() > LEX_REL_TOL * slope_scale {
        return slope_diff <= 0.0;
    }
    let base_diff = w_r.base - cum.base;
    // `ENOMOTO_SIMPLEX_BFRT_ABS` (既定、[`bfrt_abs_on`]): 許容を相対でなく絶対の主の実行可能の許容にする (HiGHS と同じ)
    let scale = if bfrt_abs_on() { 1.0 } else { w_r.base.abs().max(x_b_base_r.abs()).max(1.0) };
    base_diff <= tunable!("ENOMOTO_T_PRIMAL_FEAS_TOL", PRIMAL_FEAS_TOL, f64) * scale
}

/// `ENOMOTO_SIMPLEX_BFRT_ABS` (既定で使う、2026-12-12 から。`0`・`off` で前の相対の許容。analysis/rootlp_iter_20261211 の 14・16 節): BFRT のフリップを続けるかの判定
/// ([`bfrt_reached`]) の許容を、`PRIMAL_FEAS_TOL` × max(|w_r|, |x_r|, 1) (相対) から `PRIMAL_FEAS_TOL` (絶対) にする。HiGHS
/// (`HEkkDualRow::chooseFinal`) はフリップの変化の和が |δ| に届くまで (初めの値 1e-12、実質ちょうど) フリップを続ける。ns1760995 では
/// 行 `-x8 + x132 <= 0` (x132 は上限 93917.44337、x8 の上限 93917.44328) で、x8 をフリップした残り 9.4e-5 を相対の許容 (1e-7 × 9.4e4 = 9.4e-3) で
/// 「届いた」とみなし、費用のある x132 でなく x8 を主の歩み 9.4e4 で入れていた (HiGHS は x8 をフリップして x132 を入れ、双対の目的値が大きく進む)
pub(crate) fn bfrt_abs_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_def!("ENOMOTO_SIMPLEX_BFRT_ABS", "1").is_some())
}

/// steepest-edge/Devex のスコア `Δ_i(M)^2 / w_i`(論文 5.4 節 Step 2(b) の行の重み付き選択を 6.1 節 (b') の辞書式比較に拡張したもの)の比較用表現。候補行では
/// `Δ_i ≻ 0` で、正の範囲では 2 乗は単調増加なので `Δ_i/sqrt(w_i)` で順位付けしてよく、
/// これは `M` のアフィン関数(`w_i` は `M` に依存しない)。よってスコアは
/// `(slope/sqrt(w), base/sqrt(w))` の組を [`Affine1`] と同じ辞書式順で比べる。
///
/// `M` を含まない行(`slope == 0`: delta = 0 以降のほぼ全行)は平方根を取らずに古典的な
/// `base^2/w` をキーとして持つ(`squared`)。組の形は `M` 倍の行が比較に関わるときだけ使う。
#[derive(Clone, Copy, Debug)]
struct Score2 {
    /// `slope/sqrt(w)`(`squared` のときは正確に `0.0`)。
    slope: f64,
    /// `squared` なら `base^2/w`、そうでなければ `base/sqrt(w)`。
    key: f64,
    /// `key` が `base^2/w`(傾き 0 の行)か。
    squared: bool,
}

impl Score2 {
    /// 逸脱 `dev` と DSE 重み `w`(`STEEPEST_EDGE_FLOOR` で下限を取る)からスコアを作る。
    #[inline]
    fn new(dev: Affine1, w: f64) -> Self {
        let w = w.max(tunable!("ENOMOTO_T_STEEPEST_EDGE_FLOOR", STEEPEST_EDGE_FLOOR, f64));
        if dev.slope == 0.0 {
            return Score2 { slope: 0.0, key: dev.base * dev.base / w, squared: true };
        }
        let s = 1.0 / w.sqrt();
        Score2 { slope: dev.slope * s, key: dev.base * s, squared: false }
    }

    /// `base/sqrt(w)`(傾き 0 の逸脱では `base > 0`)。
    #[inline]
    fn linear_key(&self) -> f64 {
        if self.squared {
            self.key.sqrt()
        } else {
            self.key
        }
    }

    /// [`Affine1::cmp_lex`] と同じ順序と相対許容誤差で比較する(数学的に同点のスコアは無関係な
    /// FTRAN/BTRAN の連鎖から来るので数 ULP 以上は一致しない)。`c2_tol` はこの比較だけ先頭
    /// (傾き)項の相対許容誤差を上書きし、第 2 項は常に [`LEX_REL_TOL`] を使う。
    /// 実験的(`ENOMOTO_SCORE2_ADAPTIVE_MAX_TOL`): 主ループは未解決の M フラグ列数から `c2_tol` を
    /// 反復ごとに決める。既定(`1e-9`)では通常の固定許容誤差の比較。
    #[inline]
    fn cmp_lex(&self, other: &Score2, c2_tol: f64) -> std::cmp::Ordering {
        /// `a` と `b` を尺度 `max(|a|, |b|, 1)` の相対許容誤差 `tol` で比較する。
        #[inline(always)]
        fn cmp_tol(a: f64, b: f64, tol: f64) -> std::cmp::Ordering {
            let scale = a.abs().max(b.abs()).max(1.0);
            let diff = a - b;
            if diff.abs() > tol * scale {
                if diff > 0.0 { std::cmp::Ordering::Greater } else { std::cmp::Ordering::Less }
            } else {
                std::cmp::Ordering::Equal
            }
        }
        if self.squared && other.squared {
            return cmp_tol(self.key, other.key, LEX_REL_TOL);
        }
        match cmp_tol(self.slope, other.slope, c2_tol) {
            std::cmp::Ordering::Equal => {}
            ord => return ord,
        }
        if self.squared == other.squared {
            cmp_tol(self.key, other.key, LEX_REL_TOL)
        } else {
            cmp_tol(self.linear_key(), other.linear_key(), LEX_REL_TOL)
        }
    }
}

/// 構造列 `j` のどちら側を `M` で追跡するか(論文の補題 6.1 を、自由列では両側追跡に一般化)。
/// スラック列では常に `None`(呼び出し側が強制する)。現在は S 制限なし: 片側非有界の列は
/// コストの符号にかかわらずすべてフラグする。
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum MSide {
    /// `M` 追跡しない(両境界とも有限、またはスラック列)。
    None,
    /// `lb[j] == -inf` のみ: `Lower` に置くと `x_j = -M`。
    Lower,
    /// `ub[j] == +inf` のみ: `Upper` に置くと `x_j = +M`。
    Upper,
    /// 自由列(`lb[j] == -inf` かつ `ub[j] == +inf`): 両側を追跡する。
    Both,
}

impl MSide {
    /// 下側(`Lower`)を `M` 追跡するか。
    #[inline]
    fn has_lower(self) -> bool {
        matches!(self, MSide::Lower | MSide::Both)
    }

    /// 上側(`Upper`)を `M` 追跡するか。
    #[inline]
    fn has_upper(self) -> bool {
        matches!(self, MSide::Upper | MSide::Both)
    }

    /// どちらかの側を `M` 追跡するか。
    #[inline]
    fn is_flagged(self) -> bool {
        !matches!(self, MSide::None)
    }
}

/// 構造列 `j` の `M` 追跡側([`MSide`])を境界の無限性から決める。スラック列には呼ばない。
fn delta_of(std: &StdForm, j: usize) -> MSide {
    match (std.lb[j] == f64::NEG_INFINITY, std.ub[j] == f64::INFINITY) {
        (true, true) => MSide::Both,
        (true, false) => MSide::Lower,
        (false, true) => MSide::Upper,
        (false, false) => MSide::None,
    }
}

/// 非基底列 `j` を `Lower` に置いたときの値。構造列(`j < n_orig`)で `lb[j] == -inf` なら
/// `-M`(`Affine1::new(0.0, -1.0)`、`ub[j]` も無限の自由列でも同様)、そうでなければ有限の
/// 境界値。`None` はスラック(`j >= n_orig`)の `lb` が無限の場合だけ(実際には起きない)。
fn hat_lower(std: &StdForm, n_orig: usize, j: usize) -> Option<Affine1> {
    if std.lb[j] == f64::NEG_INFINITY {
        if j < n_orig {
            Some(Affine1::new(0.0, -1.0))
        } else {
            None
        }
    } else {
        Some(Affine1::new(std.lb[j], 0.0))
    }
}

/// 非基底列 `j` を `Upper` に置いたときの値([`hat_lower`] と対称)。構造列で `ub[j] == +inf` なら
/// `+M`。`None` は真の(`M` でない)無限、つまり `<=`/`>=` 行のスラックの上側だけで、その側には
/// 非基底列を置かず、フリップもしない(古典的な有界双対単体法と同じ)。
fn hat_upper(std: &StdForm, n_orig: usize, j: usize) -> Option<Affine1> {
    if std.ub[j] == f64::INFINITY {
        if j < n_orig {
            Some(Affine1::new(0.0, 1.0))
        } else {
            None
        }
    } else {
        Some(Affine1::new(std.ub[j], 0.0))
    }
}

/// 非基底状態 `status` にある列 `j` の値(`Lower`/`Upper` は [`ColCache`] の値、`Zero` は 0)。
/// その側が真の無限(スラックのみ)なら `None`。不変条件上起きないはずだが、起きた場合は
/// パニックではなく `?` で [`solve_slope_intercept_dual`] の `None`(`NotSolved`)まで伝播させる
/// (PyO3 境界でのプロセス中断を避けるため)。
#[inline]
fn nb_value_affine(cache: &ColCache, status: NbStatus, j: usize) -> Option<Affine1> {
    let r = match status {
        NbStatus::Lower => cache.lower(j),
        NbStatus::Upper => cache.upper(j),
        NbStatus::Zero => Some(Affine1::ZERO),
    };
    if r.is_none() && env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
        eprintln!("DEBUG_EXT_BAILOUT: nb_value_affine None at j={j} status={status:?}");
    }
    r
}

/// [`super::basis_kernel::factorize_basis`] で `B` を分解し直す。特異基底なら、この求解の残りを
/// 安全モードで解き直すための印 `SINGULAR_BAILOUT` を立てて `None` を返す。
fn refactorize(
    std: &StdForm,
    basis_pos: &[Option<usize>],
    prev: Option<&sparse_lu::FtLu>,
) -> Option<sparse_lu::FtLu> {
    if refac_deadline_stop() {
        return None;
    }
    let r = super::basis_kernel::factorize_basis(std, basis_pos, prev);
    if r.is_none() {
        SINGULAR_BAILOUT.with(|f| f.set(true));
        if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
            eprintln!("DEBUG_EXT_BAILOUT: refactorize returned None (singular basis)");
        }
    }
    r
}

/// `ENOMOTO_MIP_REFAC_DEADLINE` (既定 1、`0`・`off` で使わない。analysis/nodewarm_20261129 の 7 節): [`ExtControl`] の時刻の上限を過ぎたか、
/// 止めの合図が立っていれば、再分解をせずに `None` を返し、打ち切りの理由を `TimeLimit` にする
/// (手間の期限 `crate::ticks::over` は見ない: 木のノードの LP の手間の上限など決定的な上限で道筋が変わる。check_default の mik-250-20-75-4)
/// (特異の印は立てない)。ns1644855 の根の LP は終わり近くで反復ごとに再分解が特異になり、巻き戻し ([`rollback_core`]、
/// 再分解を最大 4 回) と閾値を上げた再分解を繰り返して 1 反復に数秒かかり、32 反復ごとの [`ext_check`] が 10 秒ほど届かず、
/// 期限の後の巻き戻しで 18 秒を使って期限を 20〜26 秒過ぎていた。期限の前の道筋は変えない。
fn refac_deadline_stop() -> bool {
    static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    if !*ON.get_or_init(|| env_def!("ENOMOTO_MIP_REFAC_DEADLINE", "1").is_some_and(|v| v != "0" && v != "off")) {
        return false;
    }
    let Some(c) = EXT_CTRL.with(|x| x.get()) else { return false };
    let past = c.deadline.is_some_and(|d| std::time::Instant::now() >= d) || crate::cancel::halted();
    if past {
        EXT_STOP.with(|x| x.set(ExtStop::TimeLimit));
        if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
            eprintln!("DEBUG_EXT: refactorize skipped after the deadline (ENOMOTO_MIP_REFAC_DEADLINE)");
        }
    }
    past
}

thread_local! {
    /// [`request_duals`] で有効にしたとき、このスレッドの直近の最適な求解の双対 `y = B^-T c_B` (行ごと)。
    static LAST_DUALS: std::cell::RefCell<Option<(Vec<f64>, Vec<Option<usize>>)>> = const { std::cell::RefCell::new(None) };
    /// 最適で返すときに双対を記録するか (篩い分け法 [`super::sifting`] だけが使う)。
    static WANT_DUALS: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// このスレッドの以後の求解で、最適で返すときに双対 `y` を記録するかを設定する (記録済みの値は捨てる)。
pub(super) fn request_duals(on: bool) {
    WANT_DUALS.with(|w| w.set(on));
    LAST_DUALS.with(|d| *d.borrow_mut() = None);
}

/// このスレッドで双対の記録が要求されているか ([`request_duals`])。
pub(super) fn duals_requested() -> bool {
    WANT_DUALS.with(|w| w.get())
}

/// 記録済みの双対の基底 (`basis_pos`) の複製 (記録は残す)。
pub(super) fn last_duals_basis() -> Option<Vec<Option<usize>>> {
    LAST_DUALS.with(|d| d.borrow().as_ref().map(|(_, bp)| bp.clone()))
}

/// 双対の記録を外から置き換える (試作 `ENOMOTO_XO_MIP_SCALE`: 尺度をそろえた写しで記録した双対を元の尺度に戻して置き直す)。
pub(super) fn put_duals(y: Vec<f64>, basis_pos: Vec<Option<usize>>) {
    LAST_DUALS.with(|d| *d.borrow_mut() = Some((y, basis_pos)));
}

/// [`request_duals`] で記録した直近の双対と、その基底 (`basis_pos`、列ごとの基底位置) を取り出す。
pub(super) fn take_duals() -> Option<(Vec<f64>, Vec<Option<usize>>)> {
    LAST_DUALS.with(|d| d.borrow_mut().take())
}

/// 最適で返す直前に呼ぶ: 双対の記録が要求されていれば、基底 `basis_pos` を分解し直して
/// 真の費用 `std.c` での `y = B^-T c_B` を記録する (要求が無ければ何もしない)。
fn record_duals(std: &StdForm, basis_pos: &[Option<usize>]) {
    record_duals_with(std, basis_pos, None)
}

/// [`record_duals`] の、基底の LU が手元にある場合の版 (分解し直さない)。分枝限定法の LP 用に
/// 求められていれば LU も [`take_last_lu`] で取り出せるよう保存する。
fn record_duals_with(std: &StdForm, basis_pos: &[Option<usize>], lu_in: Option<&sparse_lu::FtLu>) {
    xprof("polish");
    struct Done;
    impl Drop for Done {
        fn drop(&mut self) {
            xprof("duals");
        }
    }
    let _done = Done;
    if let Some(lu) = lu_in {
        if WANT_LU.with(|w| w.get()) {
            LAST_LU.with(|l| *l.borrow_mut() = Some(Box::new(lu.clone())));
        }
    }
    if !WANT_DUALS.with(|w| w.get()) {
        return;
    }
    let m = std.n_rows;
    let mut y = vec![0.0; m];
    if m > 0 {
        let owned;
        let lu = match lu_in {
            Some(l) => l,
            None => {
                let Some(l) = refactorize(std, basis_pos, None) else {
                    return;
                };
                owned = l;
                &owned
            }
        };
        let mut c_b = vec![0.0; m];
        for j in 0..std.n_total {
            if let Some(p) = basis_pos[j] {
                c_b[p] = std.c[j];
            }
        }
        let mut scratch = vec![0.0; m];
        lu.solve_transpose_into(&c_b, &mut scratch, &mut y);
    }
    LAST_DUALS.with(|d| *d.borrow_mut() = Some((y, basis_pos.to_vec())));
}

thread_local! {
    /// [`unit_btran_sparse_into`] の作業領域 (次数, 作業, 出力, `e_tilde`)
    static UNIT_BTRAN_WORK: std::cell::RefCell<Option<(usize, sparse_lu::UnitBtranWork, Vec<f64>, Vec<f64>)>> = const { std::cell::RefCell::new(None) };
}

/// `rho = B^-T e_r` を反復の核と同じ超疎の単位 BTRAN で求め、密な `rho` (入口で全 0) に書く (値は密な
/// `solve_transpose_unit` とビット一致)。仕上げ (cleanup) のピボットの DSE 重みの更新に使う。LU の決定的演算量カウンタには
/// 残さない。`ENOMOTO_SIMPLEX_CLEANUP_DENSE_BTRAN=1` で従来の密な BTRAN (`scratch` を使う)
fn unit_btran_sparse_into(lu: &sparse_lu::FtLu, r: usize, rho: &mut [f64], scratch: &mut [f64]) {
    let m = rho.len();
    if env_str!("ENOMOTO_SIMPLEX_CLEANUP_DENSE_BTRAN").is_some_and(|v| v != "0") {
        lu.solve_transpose_unit(r, scratch, rho);
        return;
    }
    let tick0 = lu.synth_tick();
    UNIT_BTRAN_WORK.with(|c| {
        let mut c = c.borrow_mut();
        if c.as_ref().is_none_or(|w| w.0 != m) {
            *c = Some((m, sparse_lu::UnitBtranWork::new(m), vec![0.0; m], vec![0.0; m]));
        }
        let (_, work, out, et) = c.as_mut().unwrap();
        work.set_density(0.0);
        lu.solve_transpose_unit_work_sparse(r, out, et, work, None);
        match work.nonzero_rows() {
            Some(rows) => {
                for &i in rows {
                    rho[i] = out[i];
                }
            }
            None => rho.copy_from_slice(out),
        }
    });
    lu.restore_synth_tick(tick0);
}

/// [`record_duals_with`] の、手元の LU を手放す場合の版: LU は複製せずに移し (`LAST_LU`)、双対 `y` (この基底の真の費用の双対) が
/// 計算済みなら BTRAN をし直さない。値は [`record_duals_with`] と同じ。`ENOMOTO_SIMPLEX_RECORD_DUALS_COPY=1` で従来の経路
fn record_duals_owned(std: &StdForm, basis_pos: &[Option<usize>], lu: sparse_lu::FtLu, y: Option<Vec<f64>>) {
    if env_str!("ENOMOTO_SIMPLEX_RECORD_DUALS_COPY").is_some_and(|v| v != "0") {
        record_duals_with(std, basis_pos, Some(&lu));
        return;
    }
    xprof("polish");
    let want_duals = WANT_DUALS.with(|w| w.get());
    let m = std.n_rows;
    let y = if !want_duals {
        None
    } else {
        Some(match y {
            Some(y) if y.len() == m => y,
            _ => {
                let mut c_b = vec![0.0; m];
                for j in 0..std.n_total {
                    if let Some(p) = basis_pos[j] {
                        c_b[p] = std.c[j];
                    }
                }
                let mut y = vec![0.0; m];
                if m > 0 {
                    let mut scratch = vec![0.0; m];
                    lu.solve_transpose_into(&c_b, &mut scratch, &mut y);
                }
                y
            }
        })
    };
    if WANT_LU.with(|w| w.get()) {
        LAST_LU.with(|l| *l.borrow_mut() = Some(Box::new(lu)));
    }
    if let Some(y) = y {
        LAST_DUALS.with(|d| *d.borrow_mut() = Some((y, basis_pos.to_vec())));
    }
    xprof("duals");
}

thread_local! {
    /// このスレッドの直近の求解で [`refactorize`] が特異基底を報告したか
    /// ([`solve_slope_intercept_dual`] が安全モードでの解き直しを判断するのに使う)。
    static SINGULAR_BAILOUT: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// 作業 #8 対処 5: このスレッドの直近の求解が、壊れた基底 (Farkas の証明の立たない実行不能の結論、対処 6 の `x_B` の不整合) か
    /// 反復上限で `None` を返したか (摂動を掛け直して解き直す)。
    static RESTART_BAILOUT: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// 直近の [`infeasibility_certified`] で、違反はあるが丸めの余裕の内だったか
    static CERT_IN_NOISE: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// [`RowNoise`] の印
    static ROW_NOISE: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// 真なら段階 A の終わり (段階 B に移る直前) で求解を打ち切り、結果を [`STAGE_A_OUT`] に置く
    /// ([`solve_stage_a`])。
    static STOP_AFTER_STAGE_A: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// [`STOP_AFTER_STAGE_A`] で打ち切ったときの段階 A の結果。
    static STAGE_A_OUT: std::cell::RefCell<Option<StageA>> = const { std::cell::RefCell::new(None) };
}

/// 外部 (分枝限定法の LP、`super::mip_lp`) から与える打ち切り条件。設定中のスレッドの求解だけに効く。
#[derive(Clone, Copy)]
pub(crate) struct ExtControl {
    /// 主ループと仕上げの反復の上限。
    pub iteration_limit: usize,
    /// 段階 B で、今の基底の双対から得た下界 (真の費用) がこれを超えたら打ち切る。
    pub cutoff: f64,
    /// 時刻の上限。
    pub deadline: Option<std::time::Instant>,
}

/// [`ExtControl`] による打ち切りの理由。
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub(crate) enum ExtStop {
    None,
    IterationLimit,
    ObjectiveBound,
    TimeLimit,
    /// 止める合図 ([`crate::cancel::is_cancelled`]: 同時実行の相手が先に結論を出した・スレッドの期限など)。LP の数値の破綻ではない
    Cancelled,
}

thread_local! {
    static EXT_CTRL: std::cell::Cell<Option<ExtControl>> = const { std::cell::Cell::new(None) };
    static EXT_STOP: std::cell::Cell<ExtStop> = const { std::cell::Cell::new(ExtStop::None) };
    /// このスレッドで数えた反復の累計 (主ループと仕上げ)。
    static EXT_ITERS: std::cell::Cell<u64> = const { std::cell::Cell::new(0) };
    /// そのうち仕上げ (`polish_with_true_bounds`) の反復。
    static EXT_POLISH_ITERS: std::cell::Cell<u64> = const { std::cell::Cell::new(0) };
}

/// 診断 (道筋は変えない、analysis/nodesep_20261222 5.21、HEAD5 の依頼): 双対単体法の反復と、仕上げの範囲の確かめ (A2、`ENOMOTO_T_DUAL_RANGE_CHECK`) の数え。
/// [全反復, 仕上げに入った回, 仕上げの反復, 反転した回 (仕上げ 1 回につき 1 回まで数える), 反転した列, 反転の後の仕上げの反復, 反転の後に反復の上限・打ち切りで終わった回]
pub(crate) static RANGECHK_DIAG: [std::sync::atomic::AtomicU64; 7] = [const { std::sync::atomic::AtomicU64::new(0) }; 7];
/// 診断 [`RANGECHK_DIAG`] の続き: 範囲の確かめで反転しなかった列の |d| × 幅の合計 ÷ (`TOL` · max(1, |目的|)) の
/// [確かめた回, 0 より大きい回, 1 を越えた回, 最大の倍率 (f64 のビット)]。数えるのは `ENOMOTO_MIP_LOG` のときだけ (目的値を計算するので)
pub(crate) static RANGECHK_MISSED: [std::sync::atomic::AtomicU64; 4] = [const { std::sync::atomic::AtomicU64::new(0) }; 4];

fn rangechk_diag_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_LOG").is_some())
}

fn rangechk_note_missed(ratio: f64) {
    use std::sync::atomic::Ordering::Relaxed;
    RANGECHK_MISSED[0].fetch_add(1, Relaxed);
    if ratio > 0.0 {
        RANGECHK_MISSED[1].fetch_add(1, Relaxed);
    }
    if ratio > 1.0 {
        RANGECHK_MISSED[2].fetch_add(1, Relaxed);
    }
    // 正の f64 はビットの並びと大小が同じ
    RANGECHK_MISSED[3].fetch_max(ratio.max(0.0).to_bits(), Relaxed);
}

fn rcd_add(k: usize, v: u64) {
    RANGECHK_DIAG[k].fetch_add(v, std::sync::atomic::Ordering::Relaxed);
}

/// [`RANGECHK_DIAG`] を 1 行で出す (`ENOMOTO_MIP_LOG`、外側の求解の終わり)
pub(crate) fn rangechk_summary() {
    let v: Vec<u64> = RANGECHK_DIAG.iter().map(|a| a.load(std::sync::atomic::Ordering::Relaxed)).collect();
    eprintln!(
        "RANGECHK: dual simplex iterations {} (polish calls {}, polish iterations {}); range-check flips: polish calls with flips {}, columns flipped {}, polish iterations after a flip {}, of those calls ended by a limit {}; FAST_FINISH: wrong-sign reduced costs sent to the cleanup {}",
        v[0], v[1], v[2], v[3], v[4], v[5], v[6],
        FAST_FINISH_BAD.load(std::sync::atomic::Ordering::Relaxed)
    );
    let z: Vec<u64> = RANGECHK_SLACK.iter().map(|a| a.load(std::sync::atomic::Ordering::Relaxed)).collect();
    eprintln!(
        "RANGECHK slack: node LPs with a subtracted bound {}, nodes not pruned because of the subtraction {}, max subtracted over TOL*max(1,|obj|) {:.3e}, =6 reverted after a flip {}",
        z[0], z[1], f64::from_bits(z[2]), RANGECHK_SLACK6.load(std::sync::atomic::Ordering::Relaxed)
    );
    let w: Vec<u64> = RANGECHK_MISSED.iter().map(|a| a.load(std::sync::atomic::Ordering::Relaxed)).collect();
    eprintln!(
        "RANGECHK missed: checks {}, with a missed gain > 0 {}, sum over TOL*max(1,|obj|) > 1 {}, max ratio {:.3e}",
        w[0], w[1], w[2], f64::from_bits(w[3])
    );
    let p: Vec<u64> = super::PRICE_DROP_DIAG.iter().map(|a| a.load(std::sync::atomic::Ordering::Relaxed)).collect();
    eprintln!("PRICEDROP: pivot check failures {} (polish {}), dual solves with a failure {}, small rho rows kept {}, row max checks {}", p[0], p[1], p[2], p[3], p[4]);
    let f: Vec<u64> = super::DROP_WATCH_DIAG.iter().map(|a| a.load(std::sync::atomic::Ordering::Relaxed)).collect();
    eprintln!("PRICEDROP fired: main {} polish {}; failures caused by dropped rows {} (polish {})", f[0], f[1], f[2], f[3]);
    let b = super::mip_lp::back::stats();
    eprintln!("BASIS_BACK fired: singular warm bases {} (kept basis 0: {}, 1: {}, slack basis {})", b[0], b[1], b[2], b[3]);
    if super::dse_lazy_mode() > 0 {
        let rd = |a: &[std::sync::atomic::AtomicU64; 3]| a.each_ref().map(|v| v.load(std::sync::atomic::Ordering::Relaxed));
        let (l, c) = (rd(&super::DSE_LAZY_STATS), rd(&super::DSE_LAZY_CHECK));
        eprintln!("DSE_LAZY: solves {} rows deferred {} filled {}; checked {} rows, off by more than 1e-6: {}, max rel diff {:.1e}", l[0], l[1], l[2], c[0], c[1], c[2] as f64 * 1e-12);
    }
}

thread_local! {
    /// `ENOMOTO_T_DUAL_RANGE_CHECK=4` (試作、案 a): 仕上げの範囲の確かめで反転しなかった列の利得 |d| × 幅の合計 (このスレッド、
    /// 呼ぶ側が [`take_range_slack`] で読んで 0 に戻す)。下界から引けば、反転して解き直した場合の最適値を下回らない
    static RANGE_SLACK: std::cell::Cell<f64> = const { std::cell::Cell::new(0.0) };
    /// `=4` で下界から引く形を使う間 (分枝限定法のノードの LP)
    static RANGE_SLACK_ACTIVE: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// `=6`: この双対単体法の求解を始めた時の手間の時計 ([`crate::ticks::total`])。仕上げで反転するまでの手間を測るのに使う
    static DUAL_T0: std::cell::Cell<f64> = const { std::cell::Cell::new(0.0) };
}

/// `=4`: ノードの LP の間だけ立てる
pub(crate) fn set_range_slack_active(on: bool) {
    RANGE_SLACK_ACTIVE.with(|c| c.set(on));
}

/// [`RANGE_SLACK`] を読んで 0 に戻す
pub(crate) fn take_range_slack() -> f64 {
    RANGE_SLACK.with(|c| c.replace(0.0))
}

/// `ENOMOTO_T_DUAL_RANGE_CHECK=4` か
pub(crate) fn range_slack_mode() -> bool {
    matches!(tunable!("ENOMOTO_T_DUAL_RANGE_CHECK", 1usize, usize), 4 | 5 | 6)
}

/// 診断 (`RANGECHK slack` の行、`=5`): [引いた LP の数, 引いたせいで刈れなくなったノードの数 (引く前なら刈りの値以上), 目安に対する倍率の最大 (f64 のビット)]
pub(crate) static RANGECHK_SLACK: [std::sync::atomic::AtomicU64; 3] = [const { std::sync::atomic::AtomicU64::new(0) }; 3];
/// 診断 (`=6`): 反転の後の仕上げが枠を越えて、反転の前に戻した回数
pub(crate) static RANGECHK_SLACK6: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);

fn rangechk_note_slack(ratio: f64) {
    use std::sync::atomic::Ordering::Relaxed;
    RANGECHK_SLACK[0].fetch_add(1, Relaxed);
    RANGECHK_SLACK[2].fetch_max(ratio.max(0.0).to_bits(), Relaxed);
}

/// `=4`・`=5`: 引いたせいでノードが刈れなくなった (分枝限定法が呼ぶ)
pub(crate) fn rangechk_note_unpruned() {
    RANGECHK_SLACK[1].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
}

/// 打ち切り条件を設定する (`None` で解除)。打ち切りの理由を消す。
pub(crate) fn set_ext_control(c: Option<ExtControl>) {
    EXT_CTRL.with(|x| x.set(c));
    EXT_STOP.with(|x| x.set(ExtStop::None));
}

/// 今の打ち切り条件。
pub(crate) fn ext_control() -> Option<ExtControl> {
    EXT_CTRL.with(|x| x.get())
}

/// 求解を止める合図で結論なしに戻るときに呼ぶ ([`ExtStop::Cancelled`])。
pub(crate) fn note_cancelled() {
    EXT_STOP.with(|x| x.set(ExtStop::Cancelled));
}

/// 直近の求解が [`ExtControl`] で打ち切られた理由。
pub(crate) fn ext_stop() -> ExtStop {
    EXT_STOP.with(|x| x.get())
}

/// このスレッドの反復の累計。
pub(crate) fn ext_iterations() -> u64 {
    EXT_ITERS.with(|x| x.get())
}

/// このスレッドの仕上げの反復の累計。
pub(crate) fn ext_polish_iterations() -> u64 {
    EXT_POLISH_ITERS.with(|x| x.get())
}

/// 主ループ・仕上げの 1 反復ごとに呼ぶ。打ち切るべきなら真 (理由を記録する)。
#[inline]
/// 今の打ち切り値 (`ExtControl::cutoff`、なければ +inf)。
fn ext_cutoff() -> f64 {
    EXT_CTRL.with(|x| x.get()).map_or(f64::INFINITY, |c| c.cutoff)
}

/// 試作 `ENOMOTO_MIP_CUT_LP_CAP_ROBUST` の `p` (根のカットの LP、[`set_ext_progress`]): 反復が `from` に達した後は、`window` 反復ごとに
/// 段階 B の双対の目的値 (下界、`ExtControl::cutoff` と同じ標準形の費用) を見て、直近の窓の伸びがこの求解の出発の値 `start` からの
/// 伸びの `frac` 倍未満なら反復の上限と同じに打ち切る (`ExtControl::iteration_limit` は安全網の上限)。
#[derive(Clone, Copy, Debug)]
pub(crate) struct ExtProgress {
    pub from: usize,
    pub window: usize,
    pub frac: f64,
    pub start: f64,
}

thread_local! {
    /// [`ExtProgress`] と、直近の見た時点の下界 (`None` はまだ見ていない)。
    static EXT_PROG: std::cell::Cell<Option<(ExtProgress, Option<f64>)>> = const { std::cell::Cell::new(None) };
    /// 直近の求解で [`ExtProgress`] が打ち切ったか (表示用)。
    static EXT_PROG_STOPPED: std::cell::Cell<Option<(usize, f64, f64)>> = const { std::cell::Cell::new(None) };
}

/// 数え `ENOMOTO_MIP_DYNCOUNT` (analysis/dynparam_20261223/sweep_cuts.md): 根のカットの LP の下界を、反復 `from` から `step` おきに記録したもの
/// (値が `-inf` は段階 A か下界の求まらない基底)。打ち切りの窓・割合を変えたら止まる所が変わるかを後で計算するため
pub(crate) struct ProgSer {
    pub from: usize,
    pub step: usize,
    pub start: f64,
    pub pts: Vec<(usize, f64)>,
}

thread_local! {
    /// 試作 `ENOMOTO_MIP_CUTPROG_NOLB`: 進みの判定で、直前の回の下界が求まらなかったか
    static EXT_PROG_NOLB: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    static PROG_SER_ON: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    static PROG_SER: std::cell::RefCell<Option<ProgSer>> = const { std::cell::RefCell::new(None) };
}

/// 次の求解から [`ProgSer`] を記録する
pub(crate) fn prog_ser_begin(from: usize, step: usize) {
    PROG_SER_ON.with(|x| x.set(true));
    PROG_SER.with(|x| *x.borrow_mut() = Some(ProgSer { from, step: step.max(1), start: f64::NAN, pts: Vec::new() }));
}

/// 記録をやめて取り出す
pub(crate) fn prog_ser_take() -> Option<ProgSer> {
    PROG_SER_ON.with(|x| x.set(false));
    PROG_SER.with(|x| x.borrow_mut().take())
}

/// [`ExtProgress`] を設定する (`None` で解除)。打ち切りの記録を消す。
pub(crate) fn set_ext_progress(p: Option<ExtProgress>) {
    EXT_PROG.with(|x| x.set(p.map(|p| (p, None))));
    EXT_PROG_NOLB.with(|x| x.set(false));
    EXT_PROG_STOPPED.with(|x| x.set(None));
}

/// [`ExtProgress`] を解除する (打ち切りの記録は残す)。
pub(crate) fn clear_ext_progress() {
    EXT_PROG.with(|x| x.set(None));
}

/// 直近の求解で [`ExtProgress`] が打ち切ったなら (反復, 窓の伸び, 出発からの伸び)。
pub(crate) fn ext_progress_stopped() -> Option<(usize, f64, f64)> {
    EXT_PROG_STOPPED.with(|x| x.get())
}

/// `ENOMOTO_MIP_POLISH_KEEP=w` (既定) (研磨の LP、[`set_ext_race`]、analysis/unowned_20261225 の 7 節): 温めた求解を続けるか、止めて冷たく解き直すかを
/// 手間 ([`crate::ticks::lp_work`]、決定的) で決める。使った手間が冷たく解く手間 `cold` に着いたら、反復の上限と同じに止める (余分は `cold` まで)
#[derive(Clone, Debug)]
pub(crate) struct ExtRace {
    pub cold: f64,
    w0: f64,
    /// 止めたときに使っていた手間
    pub stopped: Option<f64>,
}

impl ExtRace {
    pub fn new(cold: f64) -> Self {
        ExtRace { cold, w0: crate::ticks::lp_work(), stopped: None }
    }
    /// 一度止めたら、求解の中で解き直しが始まってもすぐ止める
    fn stop(&mut self) -> bool {
        if self.stopped.is_none() {
            let w = crate::ticks::lp_work() - self.w0;
            self.stopped = (w >= self.cold).then_some(w);
        }
        self.stopped.is_some()
    }
}

thread_local! {
    static EXT_RACE_ON: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    static EXT_RACE: std::cell::RefCell<Option<ExtRace>> = const { std::cell::RefCell::new(None) };
}

/// [`ExtRace`] を設定する (`None` で解除)。前の値を返す。解除するまで、このスレッドの求解の全部に効く
pub(crate) fn set_ext_race(r: Option<ExtRace>) -> Option<ExtRace> {
    EXT_RACE_ON.with(|x| x.set(r.is_some()));
    EXT_RACE.with(|x| std::mem::replace(&mut *x.borrow_mut(), r))
}

/// 試作 `ENOMOTO_MIP_NODECUT_LIVE`・診断 `ENOMOTO_MIP_NODECUT_STAT` (analysis/nodecutoff_20261106.md): 求解の途中で打ち切り値を
/// 読み直す口。`f` は分枝限定法の刈り込みの上限 (`prune_limit` と同じ刻み・ギャップの扱い、`SolveLimits::cutoff` と同じ空間) を
/// その時点の共有の最良値で計算し直して返す。`shift` を引いて標準形の費用の空間にする。`every` 反復ごとに読む。
/// `apply` なら `ExtControl::cutoff` を下げる (試作)。偽なら読んだ値は記録 ([`NcRec`]) だけに使う (診断)
pub(crate) struct ExtLive {
    pub f: std::rc::Rc<dyn Fn() -> f64>,
    pub shift: f64,
    pub every: usize,
    pub apply: bool,
}

/// [`ExtLive`] を付けた求解 1 回の記録。
#[derive(Clone, Copy, Debug)]
pub(crate) struct NcRec {
    /// 初めて段階 B で呼ばれた反復 (`None` は段階 B に入らなかった)。
    pub first_b: Option<usize>,
    /// 読み直した打ち切り値が出発の値より初めて下がった反復。
    pub lower_at: Option<usize>,
    /// 読み直した打ち切り値のうち最小 (標準形の空間)。
    pub shadow: f64,
    /// 段階 B の下界が読み直した打ち切り値 `shadow` を初めて越えた反復 (`apply` でないときの見積もり)。
    pub shadow_hit: Option<usize>,
    /// 段階 B で下界を出発の打ち切り値と比べた回数 (読み直しの有無によらない)。
    pub checks: u32,
    /// 最後に比べた反復と下界。
    pub last_check: Option<(usize, f64)>,
    /// 比べた回のうち下界が -inf (求まらない) だった回数。
    pub inf_checks: u32,
    /// 下界が -inf のとき、その列を飛ばした値が出発の打ち切り値を初めて越えた反復 (見積もり)。
    pub relaxed_hit: Option<usize>,
}

impl Default for NcRec {
    fn default() -> Self {
        NcRec { first_b: None, lower_at: None, shadow: f64::INFINITY, shadow_hit: None, checks: 0, last_check: None, inf_checks: 0, relaxed_hit: None }
    }
}

thread_local! {
    static EXT_LIVE_ON: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    static EXT_LIVE: std::cell::RefCell<Option<ExtLive>> = const { std::cell::RefCell::new(None) };
    static EXT_NC: std::cell::Cell<NcRec> = std::cell::Cell::new(NcRec::default());
}

/// [`ExtLive`] を設定する (`None` で解除)。記録 [`NcRec`] を消す。
pub(crate) fn set_ext_live(l: Option<ExtLive>) {
    EXT_LIVE_ON.with(|x| x.set(l.is_some()));
    EXT_LIVE.with(|x| *x.borrow_mut() = l);
    EXT_NC.with(|x| x.set(NcRec::default()));
}

/// 直近の求解の [`NcRec`]。
pub(crate) fn ext_nc_rec() -> NcRec {
    EXT_NC.with(|x| x.get())
}

thread_local! {
    /// `ENOMOTO_MIP_DL_SLOW`: 直前の 32 反復の区切りの時刻と、その 32 反復が遅かったか
    static DL_BLOCK: std::cell::Cell<Option<std::time::Instant>> = const { std::cell::Cell::new(None) };
    static DL_SLOW: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

fn dl_slow_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_def!("ENOMOTO_MIP_DL_SLOW", "1").is_some())
}

/// 試作 `ENOMOTO_MIP_CUTOFF_SKIP` (既定は切、analysis/cutpred_20261223 の 7 節): 打ち切り値の検査の手間を手間の時計・再分解の時計に数えない (どの値でも)。
/// `1` ならさらに、今の基底解の真の目的値 (弱双対で正しい下界の上限) が打ち切り値以下の検査を、必ず落ちるので計らずに済ませる。`clock` は時計だけ
/// (`1` と道筋が同じになるはずの比べる相手)。戻り値は (時計に数えないか, 省くか)
fn cutoff_skip() -> (bool, bool) {
    static V: std::sync::OnceLock<(bool, bool)> = std::sync::OnceLock::new();
    *V.get_or_init(|| match env_str!("ENOMOTO_MIP_CUTOFF_SKIP") {
        None | Some("0") => (false, false),
        Some(v) => (true, v != "clock"),
    })
}

/// 非基底列の真の目的値の和 `Σ c_j x_j` (打ち切り値の検査で、必ず落ちるかを列の全走査なしに見分ける。analysis/waste2_20261226 の 3 節)
#[derive(Clone, Copy)]
enum NbObj {
    /// まだ作っていない (か、差で直せない変更があった)
    Unknown,
    /// `mass` は足した項の絶対値の和 (丸めの余裕用)
    Known { sum: f64, mass: f64 },
    /// 費用のある列が M の傾きを持つ境界にある (この求解では使わない)
    Unusable,
}

impl NbObj {
    /// 全部の列から作る
    fn build(std: &StdForm, cache: &ColCache, n_orig: usize, nb_status: &[Option<NbStatus>]) -> NbObj {
        let (mut sum, mut mass) = (0.0f64, 0.0f64);
        for j in 0..n_orig {
            let c = std.c[j];
            let (true, Some(st)) = (c != 0.0, nb_status[j]) else { continue };
            match nb_value_affine(cache, st, j) {
                Some(a) if a.slope == 0.0 => {
                    sum += c * a.base;
                    mass += (c * a.base).abs();
                }
                _ => return NbObj::Unusable,
            }
        }
        NbObj::Known { sum, mass }
    }

    /// 列 `j` の置き場所が `from` から `to` に変わった (`None` は基底)
    #[inline]
    fn moved(this: &std::cell::Cell<NbObj>, std: &StdForm, cache: &ColCache, n_orig: usize, j: usize, from: Option<NbStatus>, to: Option<NbStatus>) {
        let NbObj::Known { mut sum, mut mass } = this.get() else { return };
        if j >= n_orig || std.c[j] == 0.0 {
            return;
        }
        for (st, sg) in [(from, -1.0), (to, 1.0)] {
            let Some(st) = st else { continue };
            match nb_value_affine(cache, st, j) {
                Some(a) if a.slope == 0.0 => {
                    sum += sg * std.c[j] * a.base;
                    mass += (std.c[j] * a.base).abs();
                }
                _ => return this.set(NbObj::Unusable),
            }
        }
        this.set(NbObj::Known { sum, mass });
    }
}

/// `ENOMOTO_MIP_LBSCAN_SKIP` (既定で使う。`0`・`off` で検査のたびに全列から作る): 打ち切り値の検査を下界の列の走査なしで落とすための目的値を、
/// 前の検査からの差だけで直す ([`NbObj`]。analysis/waste2_20261226・analysis/lbskip_20261226)
fn lb_scan_skip() -> bool {
    env_def!("ENOMOTO_MIP_LBSCAN_SKIP", "1").is_some()
}

fn ext_check(iter_idx: usize, stage_b: bool, bound: impl FnOnce() -> f64) -> bool {
    EXT_ITERS.with(|x| x.set(x.get() + 1));
    rcd_add(0, 1);
    let Some(mut c) = EXT_CTRL.with(|x| x.get()) else { return false };
    // `ENOMOTO_MIP_NODECUT_LIVE`・`ENOMOTO_MIP_NODECUT_STAT` ([`ExtLive`]): 既定では `EXT_LIVE_ON` が偽で何もしない
    let mut nc: Option<NcRec> = None;
    if EXT_LIVE_ON.with(|x| x.get()) {
        let mut r = EXT_NC.with(|x| x.get());
        if stage_b && r.first_b.is_none() {
            r.first_b = Some(iter_idx);
        }
        let got = EXT_LIVE.with(|x| x.borrow().as_ref().filter(|l| iter_idx % l.every.max(1) == 0).map(|l| ((l.f)() - l.shift, l.apply)));
        if let Some((v, apply)) = got {
            if v < r.shadow {
                r.shadow = v;
            }
            if v < c.cutoff {
                if r.lower_at.is_none() {
                    r.lower_at = Some(iter_idx);
                }
                if apply {
                    c.cutoff = v;
                    EXT_CTRL.with(|x| x.set(Some(c)));
                }
            }
        }
        nc = Some(r);
    }
    if iter_idx >= c.iteration_limit {
        EXT_STOP.with(|x| x.set(ExtStop::IterationLimit));
        return true;
    }
    let mut bound = Some(bound);
    // `ENOMOTO_MIP_POLISH_KEEP=w` ([`ExtRace`]、既定): 研磨の外では偽で何もしない
    if EXT_RACE_ON.with(|x| x.get()) && EXT_RACE.with(|x| x.borrow_mut().as_mut().is_some_and(|r| r.stop())) {
        EXT_STOP.with(|x| x.set(ExtStop::IterationLimit));
        return true;
    }
    let mut bval: Option<f64> = None;
    // 数え `ENOMOTO_MIP_DYNCOUNT` ([`ProgSer`]): 打ち切りの窓より細かい間隔で下界を記録する (判定には使わない)
    let mut pre: Option<f64> = None;
    if PROG_SER_ON.with(|x| x.get()) {
        PROG_SER.with(|x| {
            if let Some(s) = x.borrow_mut().as_mut().filter(|s| iter_idx >= s.from && (iter_idx - s.from) % s.step == 0 && s.pts.len() < 2000) {
                let b = (bound.take().unwrap())();
                pre = Some(b);
                s.start = EXT_PROG.with(|x| x.get()).map_or(f64::NAN, |p| p.0.start);
                s.pts.push((iter_idx, if stage_b { b } else { f64::NEG_INFINITY }));
            }
        });
    }
    if let Some((pr, last)) = EXT_PROG.with(|x| x.get()) {
        if iter_idx >= pr.from && (iter_idx - pr.from) % pr.window.max(1) == 0 {
            // 段階 B でなければ双対の目的値が下界にならないので、そこで打ち切る (今までの反復の上限と同じ)。
            // `ENOMOTO_MIP_CUTLP_STAGEA` (2026-12-13 に既定に入れた、0・off で前の形。analysis/worse_dual2_20261212 の 16・17 節): 段階 A では進みを測れないので打ち切らず、
            // 安全網の上限 (`ExtControl::iteration_limit`) まで続ける (leo1 は根のカットの 4 回目の LP が 1000 反復で段階 A のまま打ち切られ、
            // カットを外して根のカットのループが 1.1 秒で終わっていた。HiGHS は 625 ラウンド回して根で 3.886e8 → 3.960e8)。
            // 既定に入れた根拠: P58 + lcgproof の 60 秒の時間比 1T 1.000・4T 1.013 / 0.985 (種 1 / 2) で中立、判定の穴の直し、leo1 の根の下界 3.8958e8 → 3.8992e8
            if !stage_b && env_def!("ENOMOTO_MIP_CUTLP_STAGEA", "1").is_none() {
                EXT_STOP.with(|x| x.set(ExtStop::IterationLimit));
                EXT_PROG_STOPPED.with(|x| x.set(Some((iter_idx, f64::NAN, f64::NAN))));
                return true;
            }
            let b = pre.unwrap_or_else(|| (bound.take().unwrap())());
            bval = Some(b);
            // 診断 (`ENOMOTO_MIP_DIAG_CUTPROG=1`、既定は切): 進みの判定が見た値
            if env_str!("ENOMOTO_MIP_DIAG_CUTPROG").is_some_and(|v| v == "1") {
                eprintln!("CUTPROG: iter {iter_idx} stage_b {stage_b} bound {b:.12e} last {:.12e} start {:.12e} window {} frac {}", last.unwrap_or(f64::NAN), pr.start, pr.window, pr.frac);
            }
            // 下界が求まらない (双対実行可能でない基底などで -inf) ときは、この回は見送る (前の値も残す)
            // 試作 `ENOMOTO_MIP_CUTPROG_NOLB=1` (既定は切、analysis/boundlose_20261229/README.md の 11 節): 段階 B なのに 2 回続けて求まらなければ
            // 伸びなしとみなして打ち切る (伸びを測るにも値が 2 つ要るので、同じ 2 回)。見送り続けると、特異に近い基底で足踏みする LP が
            // 時間の安全網まで回る (lotsize の根のカットの LP: 上限 4257 に対し 29634 反復、手間で 55 秒)。段階 A の見送りは変えない
            if !b.is_finite() {
                bval = None;
                if stage_b && env_str!("ENOMOTO_MIP_CUTPROG_NOLB").is_some_and(|v| v == "1") && EXT_PROG_NOLB.with(|x| x.replace(true)) {
                    EXT_STOP.with(|x| x.set(ExtStop::IterationLimit));
                    EXT_PROG_STOPPED.with(|x| x.set(Some((iter_idx, f64::NAN, f64::NAN))));
                    return true;
                }
            } else if let Some(l) = last {
                let gain = b - l;
                let total = b - pr.start;
                if !(gain >= pr.frac * total.max(0.0)) || gain <= 1e-12 * b.abs().max(1.0) {
                    EXT_STOP.with(|x| x.set(ExtStop::IterationLimit));
                    EXT_PROG_STOPPED.with(|x| x.set(Some((iter_idx, gain, total))));
                    return true;
                }
            }
            if b.is_finite() {
                EXT_PROG_NOLB.with(|x| x.set(false));
                EXT_PROG.with(|x| x.set(Some((pr, Some(b)))));
            }
        }
    }
    // `ENOMOTO_MIP_DL_SLOW` (既定オン、2026-11-30、`0` か `off` で前の形): 期限は 32 反復ごとに見るが、直前の 32 反復に 32 ms 以上かかった
    // (1 反復 1 ms 以上の) LP では毎反復見る。neos-3402454-bohle (288 万行) の強分枝の子の LP は 1 反復約 0.18 秒で、32 反復ごとでは期限を
    // 最大約 6 秒越え、4 スレッドの求解が 600 秒の上限で 607〜609 秒かかった (analysis/hang_20261129 の 8 節)。期限の前の道筋は変わらない
    let slow_now = if iter_idx & 31 == 0 {
        let now = std::time::Instant::now();
        let slow = dl_slow_on() && DL_BLOCK.with(|b| b.replace(Some(now))).is_some_and(|t0| iter_idx > 0 && now.duration_since(t0).as_secs_f64() >= 0.032);
        DL_SLOW.with(|x| x.set(slow));
        false
    } else {
        DL_SLOW.with(|x| x.get())
    };
    if slow_now {
        if let Some(d) = c.deadline {
            if std::time::Instant::now() >= d {
                EXT_STOP.with(|x| x.set(ExtStop::TimeLimit));
                return true;
            }
        }
    }
    if iter_idx & 31 == 0 {
        if let Some(d) = c.deadline {
            if std::time::Instant::now() >= d {
                EXT_STOP.with(|x| x.set(ExtStop::TimeLimit));
                return true;
            }
        }
        // 木の探索の従のスレッドで主が止める合図を出した (`ENOMOTO_MIP_WORKER_HALT`): 期限に達したのと同じに止める。
        // 手間の期限 ([`crate::ticks::over`]、既定ではない) も同じに扱う
        if crate::cancel::halted() || crate::ticks::over() {
            EXT_STOP.with(|x| x.set(ExtStop::TimeLimit));
            return true;
        }
    }
    // 試作 `ENOMOTO_T_EXT_CUTOFF_EVERY` (既定 8、INCRAUDIT 2026-12-11、analysis/hotspot_20261211/README.md 6 節の 6): 目的の上限 (カットオフ) で
    // 打ち切るかを何反復おきに見るか。近道が使えない基底では、見るたびに BTRAN と全部の列の被約費用で下界を計り直す
    // ([`lower_bound_from_basis`]、neos-911970 で 3.5%)。間隔を広げると打ち切る反復が遅れうる (道筋が変わる)
    let due = iter_idx % tunable!("ENOMOTO_T_EXT_CUTOFF_EVERY", 8usize, usize).max(1) == 0 || bval.is_some();
    let main = stage_b && c.cutoff.is_finite() && due;
    // 診断: 読み直した値 (下げていない) を下界が越えた最初の反復を見積もる
    let shadow = stage_b && due && nc.is_some_and(|r| r.shadow < c.cutoff && r.shadow_hit.is_none());
    if main || shadow {
        let lc_t0 = if main { dcl::now() } else { None };
        let b = match (bval.or(pre), bound.take()) {
            (Some(b), _) => b,
            (None, Some(f)) => f(),
            (None, None) => f64::NEG_INFINITY,
        };
        if let Some(mut r) = nc {
            if main {
                r.checks += 1;
                r.last_check = Some((iter_idx, b));
                if b == f64::NEG_INFINITY {
                    r.inf_checks += 1;
                    if r.relaxed_hit.is_none() && LB_RELAXED.with(|x| x.take()).is_some_and(|(v, _)| v > c.cutoff) {
                        r.relaxed_hit = Some(iter_idx);
                    }
                }
            }
            if shadow && b > r.shadow {
                r.shadow_hit = Some(iter_idx);
            }
            EXT_NC.with(|x| x.set(r));
        }
        if main && dcl::on() {
            dcl::add_us(dcl::CUTOFF + 2, lc_t0);
            dcl::add(dcl::CUTOFF, 1);
            dcl::add(dcl::CUTOFF + 1, (b > c.cutoff) as u64);
        }
        if main && b > c.cutoff {
            EXT_STOP.with(|x| x.set(ExtStop::ObjectiveBound));
            return true;
        }
    } else if let Some(r) = nc {
        EXT_NC.with(|x| x.set(r));
    }
    false
}

thread_local! {
    /// 切片問題の境界の記録を求められているか ([`request_intercept`])。
    static WANT_INTERCEPT: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// 段階 A が `z^1 < 0` で終わったときの切片問題 (論文の式 (8)) の境界 (列ごとの下限・上限の定数項。捨てた側は `None`)。
    static LAST_INTERCEPT: std::cell::RefCell<Option<(Vec<Option<f64>>, Vec<Option<f64>>)>> = const { std::cell::RefCell::new(None) };
}

/// 段階 A が `z^1 < 0` (有限の最適値がない) で終わったときの切片問題の境界を記録させる (`on`) か、やめる。記録を消す。
/// 分枝限定法が、緩和問題が非有界のとき、切片問題を整数に制限した問題で実行不能と非有界を区別するのに使う。
pub(crate) fn request_intercept(on: bool) {
    WANT_INTERCEPT.with(|w| w.set(on));
    LAST_INTERCEPT.with(|d| *d.borrow_mut() = None);
}

/// [`request_intercept`] で記録した切片問題の境界を取り出す。
pub(crate) fn take_intercept() -> Option<(Vec<Option<f64>>, Vec<Option<f64>>)> {
    LAST_INTERCEPT.with(|d| d.borrow_mut().take())
}

/// 主単体法のループ (仕上げの引き継ぎ、`super::run_phase2_incremental` など) の 1 反復ごとに呼ぶ: [`ExtControl`] の時刻・反復の
/// 上限を過ぎたら真 (理由を記録する)。打ち切り条件がなければ (LP の求解) 偽。
pub(super) fn ext_primal_stop(iter_idx: usize) -> bool {
    ext_check(iter_idx, false, || f64::NEG_INFINITY)
}

thread_local! {
    /// 再最適化の近道を使うか ([`set_fast_reopt`])。
    static FAST_REOPT: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// 次からの warm start の求解で、費用を摂動せずに局面 B だけを回し、cleanup と polish を省く近道を使うか
/// (分枝限定法の LP が設定する)。
pub(crate) fn set_fast_reopt(on: bool) {
    FAST_REOPT.with(|f| f.set(on));
}

/// [`fast_finish`] が双対の符号の誤りで通常の終わりの処理に回した回数 (全スレッドの累計)
pub(crate) static FAST_FINISH_BAD: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);

thread_local! {
    /// 診断 `ENOMOTO_DEBUG_FAST_FINISH`: 双対の確かめに落ちた基底の目的値 (直した後の値と比べる)
    static FAST_FINISH_OBJ: std::cell::Cell<Option<f64>> = const { std::cell::Cell::new(None) };
}

/// [`fast_finish`] の双対の確かめ: 乗数 `y` から計算し直した被約費用の符号が違い、それによる目的値の誤差の上限 ([`noise_accept_gap`]) が
/// 相対 1e-6 (最適と言うときのギャップの許容と同じ) を越えるか。越えた基底の目的値は下界にならない。
///
/// 主ループが更新してきた被約費用は使わない。PRICE は `|rho_i| <= TOL` の行を飛ばすので、係数 5e6 の行と歩み 3e4 で被約費用が 40 ずれたまま
/// 主ループが終わることがある (lp_fuzz_wide の MIP の種 12943: カットの LP が 51.8 高い)。照合に落ちて捨てた軸の列は比のテストで飛ばされるので、
/// その後の歩みで符号が逆転することもある (種 14195: 2.56 高い)。誤った下界は、被約費用の固定や刈りで正しい解を落としていた。`finish` は主単体法で直す
fn fast_finish_dual_bad(std: &StdForm, basis_pos: &[Option<usize>], nb_status: &[Option<NbStatus>], x: &[f64], y: &[f64]) -> bool {
    let round_k = 64.0 * f64::EPSILON;
    let mut dj = vec![0.0; std.n_total];
    let mut worst = 0.0f64;
    for j in 0..std.n_total {
        let (None, Some(st)) = (basis_pos[j], nb_status[j]) else { continue };
        if std.lb[j] == std.ub[j] {
            continue;
        }
        let v = std.c[j] - std.cols.col(j).iter().map(|&(i, v)| v * y[i]).sum::<f64>();
        dj[j] = v;
        let bad = match st {
            NbStatus::Lower => -v,
            NbStatus::Upper => v,
            NbStatus::Zero => v.abs(),
        };
        if bad > TOL && bad > round_k * (std.c[j].abs() + std.cols.col(j).iter().map(|&(i, v)| (v * y[i]).abs()).sum::<f64>()) {
            worst = worst.max(bad);
        }
    }
    if worst == 0.0 {
        return false;
    }
    let obj: f64 = (0..std.n_total).map(|j| std.c[j] * x[j]).sum();
    let (gap, _) = noise_accept_gap(std, x, y, &dj);
    let bad = if gap.is_finite() { gap > 1e-6 * std.obj_size(obj).max(1.0) } else { worst > 1e-6 };
    if bad {
        FAST_FINISH_OBJ.with(|c| c.set(Some(obj)));
    }
    if env_str!("ENOMOTO_DEBUG_FAST_FINISH").is_some() {
        eprintln!("FAST_FINISH: wrong-sign reduced cost {worst:.3e}, objective gap bound {gap:.3e} (objective {obj:.6e}) -> {}", if bad { "cleanup" } else { "accepted" });
    }
    bad
}

/// 再最適化の近道の終わり: 主ループが真の費用 (摂動・ずらしなし) で最適になった基底から、そのまま解を作る。
/// `M` 側に置かれた列があるか、基底解が真の境界から外れているか、被約費用の符号が違えば `Err` (通常の `finish` に任せる)。
fn fast_finish(std: &StdForm, basis: &[usize], basis_pos: &[Option<usize>], nb_status: &[Option<NbStatus>], cache: &ColCache, n_orig: usize, lu: sparse_lu::FtLu, d: &[f64]) -> Result<SimplexResult, sparse_lu::FtLu> {
    xprof("main");
    let Some((x_b_base, x_b_slope)) = solve_x_b(std, &lu, nb_status, cache) else { return Err(lu) };
    crate::ticks::lp_touch(crate::ticks::LT_SETUP, std.n_total + std.n_rows);
    if x_b_slope.iter().any(|&v| v != 0.0) {
        return Err(lu);
    }
    let mut x = vec![0.0; std.n_total];
    for j in 0..std.n_total {
        match (basis_pos[j], nb_status[j]) {
            (Some(r), _) => {
                let v = x_b_base[r];
                let (lo, hi) = (std.lb[j], std.ub[j]);
                let tol = 1e-7 * (1.0 + v.abs());
                if v < lo - tol || v > hi + tol {
                    return Err(lu);
                }
                x[j] = v;
            }
            (None, Some(st)) => match nb_value_affine(cache, st, j) {
                Some(a) if a.slope == 0.0 => x[j] = a.base,
                _ => return Err(lu),
            },
            (None, None) => return Err(lu),
        }
    }
    xprof("finish");
    // 双対 (record_duals_with と同じ) を記録し、LU は複製せずに次の warm start 用に渡す
    if WANT_DUALS.with(|w| w.get()) {
        let m = std.n_rows;
        let mut y = vec![0.0; m];
        if m > 0 {
            let c_b: Vec<f64> = basis.iter().map(|&j| std.c[j]).collect();
            let mut scratch = vec![0.0; m];
            lu.solve_transpose_into(&c_b, &mut scratch, &mut y);
        }
        if tunable!("ENOMOTO_T_FAST_FINISH_DUAL", 1usize, usize) != 0 && fast_finish_dual_bad(std, basis_pos, nb_status, &x, &y) {
            FAST_FINISH_BAD.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
            return Err(lu);
        }
        LAST_DUALS.with(|d| *d.borrow_mut() = Some((y, basis_pos.to_vec())));
    }
    if WANT_LU.with(|w| w.get()) {
        LAST_LU.with(|l| *l.borrow_mut() = Some(Box::new(lu)));
        // 被約費用を次の warm start に渡すのは `ENOMOTO_MIP_WARM_D` のときだけ (`mip_lp` の `solve_inner0`)。使わない写しは作らない
        if env_str!("ENOMOTO_MIP_WARM_D").is_some() {
            LAST_D.with(|l| {
                let mut l = l.borrow_mut();
                let v = l.get_or_insert_with(Vec::new);
                v.clear();
                v.extend_from_slice(d);
            });
        }
    }
    xprof("duals");
    x.truncate(n_orig);
    Ok(SimplexResult { status: Status::Optimal, x: Some(x) })
}

/// 試作 `ENOMOTO_MIP_DSE_INIT` (analysis/nodelp2_20261107.md、既定では使わない) の文字 `c` を含むか。
/// `u`: warm start で重みが渡らなかった求解も厳密な重みから始める。`r`: 木のノードの LP で、渡した基底が特異なら特異な列だけを
/// スラックに替えて warm start する ([`SingRepairScope`]。既定は全スラック基底から解き直す)。`m`: 保存した重みを戻すとき ([`super::mip_lp::TwoStageLp::set_dse_vars`])、
/// 重みのない基底変数を 1 でなく未知 (`NaN`) にして、求解の始めに厳密な値で埋める ([`super::DseState`] の `fill_missing`)。
pub(crate) fn dse_init_has(c: char) -> bool {
    static V: std::sync::OnceLock<Option<String>> = std::sync::OnceLock::new();
    V.get_or_init(|| env_def!("ENOMOTO_MIP_DSE_INIT", "umr").filter(|v| *v != "0").map(|v| v.to_string())).as_deref().is_some_and(|v| v.contains(c))
}

/// 試作 `ENOMOTO_MIP_DSE_COST` (analysis/divedse_20261121/、既定では使わない) が有効か。
pub(crate) fn dse_cost_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_DSE_COST").is_some_and(|v| v != "0"))
}

thread_local! {
    /// [`dse_cost_skip`] の材料: この求解の見込みの手間 (呼び手が [`set_dse_cost_hint`] で置く。[`crate::ticks`] の単位)
    static DSE_COST_HINT: std::cell::Cell<Option<f64>> = const { std::cell::Cell::new(None) };
}

/// [`DSE_COST_STATS`]: [作らなかった回数, 作った回数, 見込みがなく作った回数]
pub(crate) static DSE_COST_STATS: [std::sync::atomic::AtomicU64; 3] = [const { std::sync::atomic::AtomicU64::new(0) }; 3];

/// 試作 `ENOMOTO_MIP_DSE_COST`: 次の求解の見込みの手間 (前の求解の反復の数 × 1 反復の手間) を置く (`None` で消す)
pub(crate) fn set_dse_cost_hint(v: Option<f64>) {
    DSE_COST_HINT.with(|c| c.set(v));
}

/// 試作 `ENOMOTO_MIP_DSE_COST` (analysis/divedse_20261121/): warm start で重みが渡らず、厳密な DSE 重みを作り直す枝
/// (`ENOMOTO_MIP_DSE_INIT` の `u`) で、作り直しの手間 (直近に測った 1 行あたりの手間 × 行の数 `m`) が、この求解の見込みの手間
/// (呼び手の [`set_dse_cost_hint`]) を超えるなら作り直さない (真を返す)。作り直しで減らせる反復の手間は、求解の手間全体を超えない
/// ので、それより高い作り直しは見合わない。見込みか 1 行の手間がまだないときは作り直す (今までどおり、測る)。閾値は置かない
pub(crate) fn dse_cost_skip(m: usize) -> bool {
    if !dse_cost_on() {
        return false;
    }
    use std::sync::atomic::Ordering::Relaxed;
    let (Some(budget), Some(per_row)) = (DSE_COST_HINT.with(|c| c.get()), super::DSE_INIT_TICKS_PER_ROW.with(|c| c.get())) else {
        DSE_COST_STATS[2].fetch_add(1, Relaxed);
        return false;
    };
    let skip = per_row * m as f64 > budget;
    DSE_COST_LAST.with(|c| c.set((if skip { 1 } else { 2 }, per_row * m as f64, budget)));
    if skip {
        DSE_COST_STATS[0].fetch_add(1, Relaxed);
        true
    } else {
        DSE_COST_STATS[1].fetch_add(1, Relaxed);
        false
    }
}

thread_local! {
    /// 診断 `ENOMOTO_MIP_DSE_COST_LOG`: 直前の [`dse_cost_skip`] の判断 (1 省いた・2 作った、0 は判断なし)・作り直しの見積り・見込みの手間
    static DSE_COST_LAST: std::cell::Cell<(u8, f64, f64)> = const { std::cell::Cell::new((0, 0.0, 0.0)) };
}

/// 診断 `ENOMOTO_MIP_DSE_COST_LOG=1` (解き方は変えない): 求解ごとに判断と反復の数を出すか。
pub(crate) fn dse_cost_log_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_DSE_COST_LOG").is_some_and(|v| v != "0"))
}

/// 直前の [`dse_cost_skip`] の判断を取り出して消す。
pub(crate) fn take_dse_cost_last() -> (u8, f64, f64) {
    DSE_COST_LAST.with(|c| c.replace((0, 0.0, 0.0)))
}

/// 診断 `ENOMOTO_MIP_NODELP_DIAG` (analysis/node_lp_20261106.md、解き方は変えない) が有効か。
/// 診断 `ENOMOTO_DEBUG_EXT_ITERLOG` (analysis/lpwarm_20261118、解き方は変えない) が有効か。
fn iterlog_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_DEBUG_EXT_ITERLOG").is_some())
}

thread_local! {
    /// 試作 `ENOMOTO_SIMPLEX_BFRT_GROUP` をこのスレッドで一時的に使う印 (0 = 環境変数に従う、1 = `gz` を使う、2 = 使わない)。
    /// 木のノードの LP だけで使う試作 `ENOMOTO_MIP_NODELP_BFRT_GROUP` が [`BfrtGroupScope`] で置く
    pub(crate) static BFRT_GROUP_SCOPE: std::cell::Cell<u8> = const { std::cell::Cell::new(0) };
}

/// 試作 `ENOMOTO_SIMPLEX_BFRT_GROUP=<文字>` (既定では使わない、analysis/lpwarm_20261118) の文字 `c` が有効か。
/// `g`: BFRT を Harris の組ごとに進め、最後の組で |alpha| 最大を入れる。`z`: `Zero` (自由) の非基底列を入れるとき、最小添字でなく |alpha| 最大を選ぶ。
/// `1` は `gz` と同じ。[`BFRT_GROUP_SCOPE`] が 1 なら `gz`、2 なら使わない
/// 試作 `ENOMOTO_SIMPLEX_HARRIS_D` (既定では使わない、`=1` で使う。analysis/rootlp_iter_20261211 の 11 節): 双対単体法の比のテストの Harris の窓を、
/// HiGHS (`HEkkDualRow::chooseFinal`) と同じく被約費用の空間の許容で取る: 組 = まだ見ていない候補のうち比が `min (比 + Td / |alpha|)` 以下のもの、
/// `Td` = `HARRIS_RATIO_TOL` (1e-7、HiGHS の双対の実行可能の許容と同じ)。組ごとに BFRT を進め、最後の組の |alpha| 最大を入れる
/// (`ENOMOTO_SIMPLEX_BFRT_GROUP=g` の作りに、`Td` と下のピボットの守りを足したもの。費用の摂動は残す)。今までの窓は比の空間で一定の幅 1e-7 なので、
/// |alpha| の大きい候補では費用の摂動 (5e-7 × 最大の費用) の差が窓に埋もれ、摂動なしと同じ退化した道に入っていた (ns1760995・square47)。
/// 全部の双対単体法 (木のノードの LP を含む) に効く
pub(crate) fn harris_d_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_SIMPLEX_HARRIS_D").is_some_and(|v| v != "0" && v != "off"))
}

/// [`harris_d_on`] の `s` (`ENOMOTO_SIMPLEX_HARRIS_D=s`、analysis/rootlp_iter_20261211 の 12 節): 組の中で飛ばした候補の被約費用の符号の誤りを、
/// HiGHS と同じく双対の許容 `Td` までは許し、費用をずらさない (越えたときだけ今までどおりずらす)。今までは誤りが 0 を少しでも越えると
/// 費用をずらして 0 に戻していたので、ずらしが積もって仕上げの主単体法が長くなっていた (neos-827175)。HiGHS は許容の中の双対の実行不能を残し、
/// 作り直しのときに許容を越えたものだけを直す (`HEkkDual::correctDual`)
pub(crate) fn harris_d_tolerant() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| harris_d_on() && env_str!("ENOMOTO_SIMPLEX_HARRIS_D").is_some_and(|v| v.contains('s')))
}

thread_local! {
    /// [`harris_d_on`] のピボットの守りで組の選びを使わなかった回数 (診断)
    pub(crate) static HARRIS_D_GUARD: std::cell::Cell<u64> = const { std::cell::Cell::new(0) };
}

fn bfrt_group_mode(c: char) -> bool {
    static V: std::sync::OnceLock<Option<String>> = std::sync::OnceLock::new();
    match BFRT_GROUP_SCOPE.with(|s| s.get()) {
        1 => return true,
        2 => return false,
        _ => {}
    }
    V.get_or_init(|| env_str!("ENOMOTO_SIMPLEX_BFRT_GROUP").filter(|v| *v != "0").map(|v| if v == "1" { "gz".to_string() } else { v.to_string() }))
        .as_deref()
        .is_some_and(|v| v.contains(c))
}

pub(crate) fn nodelp_diag() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_NODELP_DIAG").is_some_and(|v| v != "0"))
}

thread_local! {
    /// 診断 `ENOMOTO_MIP_NODELP_DIAG`: 直近の求解の [warm start したか, 出発の主実行不能の行の数, warm start で費用をずらした列の数
    /// (出発の基底の双対実行不能), 再分解の回数, DSE 重み (0 単位・1 引き継ぎ・2 厳密), 段階 A から始めたか, 段階 A の反復, 費用の摂動 (1)]
    pub(crate) static NODELP_REC: std::cell::Cell<[u32; 8]> = const { std::cell::Cell::new([0; 8]) };
}

thread_local! {
    /// 診断 `ENOMOTO_MIP_NODELP_DIAG` (analysis/nodelp2_20261107.md): 呼び出し側が置く元の行の数 (これより後ろの行をカットの行と数える。0 なら数えない)
    pub(crate) static NODELP_M0: std::cell::Cell<usize> = const { std::cell::Cell::new(0) };
    /// 診断: 出発の主実行不能の基底変数の内訳 [構造列, 元の行の論理変数, カットの行の論理変数]
    pub(crate) static NODELP_INF3: std::cell::Cell<[u32; 3]> = const { std::cell::Cell::new([0; 3]) };
}

fn nodelp_set(i: usize, v: u32) {
    NODELP_REC.with(|c| {
        let mut a = c.get();
        a[i] = v;
        c.set(a);
    });
}

thread_local! {
    /// 直近に [`lower_bound_from_basis`] で使った双対 (目的値による打ち切りで止めたときの双対証明用)。
    static BOUND_DUALS: std::cell::RefCell<Vec<f64>> = const { std::cell::RefCell::new(Vec::new()) };
}

/// 目的値による打ち切り (`ExtStop::ObjectiveBound`) で止めたときの双対 (標準形の行、真の費用)。
pub(crate) fn take_bound_duals() -> Vec<f64> {
    BOUND_DUALS.with(|b| std::mem::take(&mut *b.borrow_mut()))
}

thread_local! {
    /// 診断用の区間計時 (`xprof`)。有効なら (前回の印の時刻, 区間名ごとの累計 ns)。
    static XPROF: std::cell::RefCell<Option<(std::time::Instant, Vec<(&'static str, u128)>)>> = const { std::cell::RefCell::new(None) };
}

/// どれかのスレッドで区間計時を有効にしたことがあるか (偽なら `xprof`/`xcount` はスレッド局所変数に触れずに戻る)。
static XPROF_ANY: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);

/// 診断用: 区間計時を有効/無効にする (有効にすると累計を消す)。
pub(crate) fn xprof_enable(on: bool) {
    if on {
        XPROF_ANY.store(true, std::sync::atomic::Ordering::Relaxed);
    }
    // 有効にするとき、すでに有効なら貯めた値を残す (このスレッドで新しい LP を作るたび (サブ MIP・再スタート) に 0 に戻していた。
    // analysis/proofprop_20261123)
    XPROF.with(|x| {
        let mut x = x.borrow_mut();
        if !on {
            *x = None;
        } else if x.is_none() {
            *x = Some((std::time::Instant::now(), Vec::new()));
        }
    });
}

thread_local! {
    /// 試作 `ENOMOTO_MIP_LPPROBE_FIX` の `d` (analysis/lpprobe_20261126): 前処理の LP プロービングの子の LP の間 (このスレッドで
    /// [`lpprobe_dse_scope`] で立てた間) だけ、厳密な DSE 重みを (行列, 行の数, 基底) ごとに覚えて使い回す
    static LPP_DSE_ON: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    static LPP_DSE: std::cell::RefCell<Option<(std::sync::Weak<super::CscMat>, usize, Vec<usize>, Vec<f64>, bool, [u64; crate::ticks::NK])>> = const { std::cell::RefCell::new(None) };
    /// 診断: [使い回した回数, 作った回数, 検査で値が違った回数]
    static LPP_DSE_STATS: std::cell::Cell<[u64; 3]> = const { std::cell::Cell::new([0; 3]) };
}

/// 厳密な DSE 重み ([`super::DseState::from_basis`]) を作る。`ENOMOTO_MIP_LPPROBE_FIX` の `d` の間 ([`lpprobe_dse_scope`]) は、
/// 同じ行列 (`cols` の実体・行の数) の同じ基底を一から分解した直後 (`lu_fresh`、前の分解を使わない [`refactorize`]) なら、前に作った重みを
/// そのまま返す。一から分解した LU は基底だけで決まるので、重みは作り直した値とビット単位で同じ (前処理の LP プロービングの子の LP は
/// どれも同じ基底から始まり、LU の更新が 64 回を超えているので毎回一から分解し、m 回の BTRAN で重みを作り直していた。
/// cvs16r128-89 では子の LP 1 本に約 0.12 秒)。期限で途中まで作った重み (残りは単位重み) は覚えない。
/// 検査 `ENOMOTO_MIP_LPPROBE_DIAG=dsecheck`: 使い回すときも作り直して値を比べ、違えば数える (返すのは作り直した値)
fn lpp_dse_exact(std: &StdForm, basis: &[usize], m: usize, lu: &sparse_lu::FtLu, lu_fresh: bool) -> super::DseState {
    let _ = lu_fresh;
    if !LPP_DSE_ON.with(|c| c.get()) || lu.update_count() != 0 {
        return super::DseState::from_basis(m, lu);
    }
    // 行列の同一性は列の行列 (`cols`) の `Weak` で見る (持っている間は番地が使い回されない)。前は `std` の番地で見ていたので、前の行列を捨てた後に別の行列が同じ番地に置かれて
    // 行の数と基底も同じとき、前の行列の重みを使う作りだった (analysis/memtree_20261224 の 5.12 節)
    let same = |e: &std::sync::Weak<super::CscMat>| std::ptr::eq(e.as_ptr(), std::sync::Arc::as_ptr(&std.cols));
    let hit = LPP_DSE.with(|c| c.borrow().as_ref().filter(|e| same(&e.0) && e.1 == m && e.2 == basis).map(|e| (e.3.clone(), e.4, e.5)));
    let check = env_str!("ENOMOTO_MIP_LPPROBE_DIAG") == Some("dsecheck");
    let bump = |k: usize| {
        LPP_DSE_STATS.with(|c| {
            let mut v = c.get();
            v[k] += 1;
            c.set(v);
        })
    };
    if let Some((w, par, tk)) = hit {
        bump(0);
        // 決定的な手間の時計 ([`crate::ticks`]) は作り直したときと同じだけ進める (4 スレッドでは手間の時計で道筋が決まる所がある。
        // 足さないと noswot の 4 スレッドで道筋が変わった)
        if !check {
            crate::ticks::add_raw(&tk);
        }
        if check {
            let fresh = super::DseState::from_basis(m, lu);
            if fresh.w.iter().zip(&w).any(|(a, b)| a.to_bits() != b.to_bits()) {
                bump(2);
            }
            return fresh;
        }
        return super::DseState { w, use_parallel: par, lazy: None };
    }
    let past = super::dse_past_deadline_fn();
    let tk0 = crate::ticks::raw();
    let r = super::DseState::from_basis(m, lu);
    let tk1 = crate::ticks::raw();
    let tk: [u64; crate::ticks::NK] = std::array::from_fn(|k| tk1[k].wrapping_sub(tk0[k]));
    bump(1);
    if !past() {
        LPP_DSE.with(|c| *c.borrow_mut() = Some((std::sync::Arc::downgrade(&std.cols), m, basis.to_vec(), r.w.clone(), r.use_parallel, tk)));
    }
    r
}

/// 診断用: 前回の印からここまでの時間を区間 `label` に足す。
pub(crate) fn xprof(label: &'static str) {
    if !XPROF_ANY.load(std::sync::atomic::Ordering::Relaxed) {
        return;
    }
    XPROF.with(|x| {
        if let Some((t, acc)) = x.borrow_mut().as_mut() {
            let now = std::time::Instant::now();
            let ns = now.duration_since(*t).as_nanos();
            *t = now;
            match acc.iter_mut().find(|(l, _)| *l == label) {
                Some(e) => e.1 += ns,
                None => acc.push((label, ns)),
            }
            crate::mip::nodeprof::kind_add(label, ns);
        }
    });
}

/// 診断用: 回数を数える (表示では 1 回 = 1 ms)。
pub(crate) fn xcount(label: &'static str) {
    if !XPROF_ANY.load(std::sync::atomic::Ordering::Relaxed) {
        return;
    }
    XPROF.with(|x| {
        if let Some((_, acc)) = x.borrow_mut().as_mut() {
            match acc.iter_mut().find(|(l, _)| *l == label) {
                Some(e) => e.1 += 1_000_000,
                None => acc.push((label, 1_000_000)),
            }
        }
    });
}

/// 診断用: 累計を取り出す。
/// 診断用 (analysis/proofprop_20261123): 木を分け合う従のスレッドの区間計時を終わりに足し合わせる置き場
static XPROF_WORKERS: std::sync::Mutex<Vec<(&'static str, u128)>> = std::sync::Mutex::new(Vec::new());

/// 診断用: このスレッドの区間計時を従のスレッドの置き場に足す (従のスレッドの終わりに呼ぶ)
pub(crate) fn xprof_flush_workers() {
    if !XPROF_ANY.load(std::sync::atomic::Ordering::Relaxed) {
        return;
    }
    let mine = xprof_take();
    if let Ok(mut g) = XPROF_WORKERS.lock() {
        for (l, ns) in mine {
            match g.iter_mut().find(|(k, _)| *k == l) {
                Some(e) => e.1 += ns,
                None => g.push((l, ns)),
            }
        }
    }
}

/// 診断用: 従のスレッドの置き場を取り出して空にする
pub(crate) fn xprof_workers_take() -> Vec<(&'static str, u128)> {
    XPROF_WORKERS.lock().map(|mut g| std::mem::take(&mut *g)).unwrap_or_default()
}

pub(crate) fn xprof_take() -> Vec<(&'static str, u128)> {
    XPROF.with(|x| x.borrow().as_ref().map(|(_, a)| a.clone()).unwrap_or_default())
}

thread_local! {
    /// 次の warm start で使う、その基底の LU (分解を省く。分枝限定法の LP が直前の求解の LU を渡す)。
    static WARM_LU: std::cell::RefCell<Option<Box<sparse_lu::FtLu>>> = const { std::cell::RefCell::new(None) };
    /// 最適で返るときの基底の LU を保存するか。
    static WANT_LU: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// 保存した LU。
    static LAST_LU: std::cell::RefCell<Option<Box<sparse_lu::FtLu>>> = const { std::cell::RefCell::new(None) };
    /// 段階 B が実行不能で終わったときの離基行の `B^-T e_r` (標準形の行、実行不能の証明用)。
    static LAST_RAY: std::cell::RefCell<Option<Vec<f64>>> = const { std::cell::RefCell::new(None) };
    /// 次の warm start で使う、その基底の被約費用 (真の費用、長さ `n_total`。前回の近道の求解の最終値)。
    static WARM_D: std::cell::RefCell<Option<Vec<f64>>> = const { std::cell::RefCell::new(None) };
    /// 近道で最適になったときの被約費用 (LU と同時に保存する)。
    static LAST_D: std::cell::RefCell<Option<Vec<f64>>> = const { std::cell::RefCell::new(None) };
    /// 次の [`solve_slope_intercept_dual_from_basis`] で使う DSE 重み (基底位置順、前回の求解の最後の重みを引き継ぐ)。
    static WARM_DSE: std::cell::RefCell<Option<Vec<f64>>> = const { std::cell::RefCell::new(None) };
    /// 直近の求解の最後の DSE 重み (`request_lu` のとき)。
    static LAST_DSE: std::cell::RefCell<Option<Vec<f64>>> = const { std::cell::RefCell::new(None) };
    /// [`WARM_DSE`] の重みの「育ち具合」: 重みを初期化 (単位・厳密) してからの反復の数。厳密な値で初期化した重みは
    /// `u64::MAX` (育ちきった扱い)。呼び出し側が [`WARM_DSE`] と一緒に渡す (渡さなければ 0)。
    static WARM_DSE_AGE: std::cell::Cell<u64> = const { std::cell::Cell::new(0) };
    /// 直近の求解の最後の DSE 重み ([`LAST_DSE`]・[`LAST_STOP_STATE`] の重み) の育ち具合 ([`WARM_DSE_AGE`] と同じ数え方)。
    /// 試作 `ENOMOTO_MIP_BG_CUTS_DSE=g` (裏のカットの写しの根の LP の後に厳密な重みを計算し直すか) が見る
    static LAST_DSE_AGE: std::cell::Cell<u64> = const { std::cell::Cell::new(0) };
}

/// 次の warm start に渡す DSE 重み ([`set_warm_dse`]) の育ち具合 ([`WARM_DSE_AGE`])。
pub(crate) fn set_warm_dse_age(a: u64) {
    WARM_DSE_AGE.with(|c| c.set(a));
}

/// 直近の求解の最後の DSE 重みの育ち具合 ([`LAST_DSE_AGE`])。
pub(crate) fn last_dse_age() -> u64 {
    LAST_DSE_AGE.with(|c| c.get())
}

/// 次の warm start に使う被約費用を渡す ([`set_warm_lu`] と同じ基底のもの)。
pub(crate) fn set_warm_d(d: Option<Vec<f64>>) {
    WARM_D.with(|w| *w.borrow_mut() = d);
}

/// 段階 B が実行不能で終わったときの双対射線 (標準形の行) を取り出す。
pub(crate) fn take_last_ray() -> Option<Vec<f64>> {
    LAST_RAY.with(|l| l.borrow_mut().take())
}

/// 近道で最適になったときに保存した被約費用を取り出す。
/// 次の求解の最初の DSE 重みを渡す (基底位置順。長さが行数と違えば使わない)。
/// 引き継いだ DSE 重みを使うか (`ENOMOTO_WARM_DSE` とは別に、呼び出し側が場面を限って有効にする。例: MIP の根のカットのループ)。
/// スレッドごとの値 (MIP のポートフォリオ並列ではスレッドごとに設定が違う)。スレッド局所の領域を増やさないよう、
/// 以下の印はまとめて 1 バイトに持つ ([`TlFlag`])。
pub(crate) static WARM_DSE_ON: TlFlag = TlFlag(1);

thread_local! {
    /// [`TlFlag`] の印 (ビットごと) と、MIP のポートフォリオの設定 (上位ビット、[`mip_profile`])。
    static TL_FLAGS: std::cell::Cell<u8> = const { std::cell::Cell::new(0) };
}

/// スレッドごとの真偽の印 (`AtomicBool` と同じ呼び方で使う。順序の引数は使わない)。
pub(crate) struct TlFlag(u8);

impl TlFlag {
    pub(crate) fn load(&self, _o: std::sync::atomic::Ordering) -> bool {
        TL_FLAGS.with(|c| c.get() & self.0 != 0)
    }
    pub(crate) fn store(&self, v: bool, _o: std::sync::atomic::Ordering) {
        TL_FLAGS.with(|c| c.set(if v { c.get() | self.0 } else { c.get() & !self.0 }));
    }
    pub(crate) fn swap(&self, v: bool, o: std::sync::atomic::Ordering) -> bool {
        let old = self.load(o);
        self.store(v, o);
        old
    }
}

/// このスレッドの MIP のポートフォリオの設定 (0 = 既定、1 = 以前の形: DSE 重みを引き継がず、最適面の頂点も使わない)。
pub(crate) fn mip_profile() -> u8 {
    TL_FLAGS.with(|c| c.get() >> 4)
}

pub(crate) fn set_mip_profile(v: u8) {
    TL_FLAGS.with(|c| c.set((c.get() & 0x0f) | (v << 4)));
}

/// このスレッドの [`TL_FLAGS`] 全体 (別のスレッドで求解を続けるときに持ち込み・持ち帰る)。
pub(crate) fn tl_flags() -> u8 {
    TL_FLAGS.with(|c| c.get())
}

/// [`tl_flags`] で取った値をこのスレッドに設定する。
pub(crate) fn set_tl_flags(v: u8) {
    TL_FLAGS.with(|c| c.set(v));
}
/// 次の 1 回の warm start の求解だけ、DSE 重みをその基底の厳密な値から始める (呼び出し側が場面を限って立てる。
/// 例: MIP で待ち行列から取り出したノードの基底を復元した直後。求解の始めに下ろす)。
/// 次の 1 回の warm start の求解だけ、渡された DSE 重み (同じ基底のもの) を使う (MIP で待ち行列のノードの基底と
/// 一緒に保存した重みを戻した直後に立てる。求解の始めに下ろす)。
pub(crate) static WARM_DSE_ONCE: TlFlag = TlFlag(2);
pub(crate) static DSE_EXACT_ONCE: TlFlag = TlFlag(4);

thread_local! {
    /// 試作 `ENOMOTO_MIP_BG_CUTS_DSE=rw` (既定では使わない): [`DSE_EXACT_ONCE`] の厳密な重みの計算 (行ごとの BTRAN) の途中で見る
    /// 止めの合図 (裏のカットの写しのスレッドで、主の止めの合図を見る)。あるときだけ、期限と合わせて見る
    pub(crate) static DSE_EXACT_STOP: std::cell::RefCell<Option<Box<dyn Fn() -> bool>>> = const { std::cell::RefCell::new(None) };
    /// [`DSE_EXACT_STOP`] で計算をやめたときに表示する
    pub(crate) static DSE_EXACT_STOP_LOG: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// 試作 `ENOMOTO_MIP_BG_CUTS_DSE=q` (既定では使わない): 次の 1 回の warm start の求解だけ、始めの DSE 重み (引き継いだもの・
    /// 単位重み) を基底の行から `k` 行の標本で厳密な値と比べ、ずれ (`|ln(厳密 / 今)|` の中央値) が `dev` を超えたときだけ
    /// 全部の行の厳密な重みを計算する (`(k, dev, 統計)`。統計は 0 = 全体の `|ln|` の中央値、1 = 全体のばらつき、
    /// 2 = 主実行不能な行のばらつき、3 = 全体の 4 倍を超えてずれた行の割合、4 = 主実行不能な行の同じ割合 ([`DseSampleStat`])。最後は確かめる反復 (0 = 求解の始め、`n` = `n` 反復を超えて続いたとき)。求解の始めに下ろす。期限・取り消し・[`DSE_EXACT_STOP`] を 32 行ごとに見る)
    pub(crate) static DSE_SAMPLE_ONCE: std::cell::Cell<Option<(usize, f64, u8, usize)>> = const { std::cell::Cell::new(None) };
    /// [`DSE_SAMPLE_ONCE`] の確かめを遅らせるとき (`after > 0`): `(k, dev, 統計, 求解の始めの EXT_ITERS の値, after)`。1 回の LP の求解が
    /// この関数を何度か呼ぶ (atlanta-ip: 2814 反復の LP で確かめが抜けた) ので、呼び出しをまたいで持つ。呼び出し側が求解の後に下ろす
    pub(crate) static DSE_SAMPLE_LATE: std::cell::Cell<Option<(usize, f64, u8, u64, usize)>> = const { std::cell::Cell::new(None) };
    /// [`DSE_SAMPLE_ONCE`] の結果 (呼び出し側が表示に取り出す)
    pub(crate) static DSE_SAMPLE_RESULT: std::cell::Cell<Option<DseSampleResult>> = const { std::cell::Cell::new(None) };
}

/// [`DSE_SAMPLE_ONCE`] の標本の 1 組の統計 (`r = ln(厳密 / 今)`)。
#[derive(Clone, Copy, Debug, Default)]
pub(crate) struct DseSampleStat {
    /// 標本の行の数 (BTRAN の回数)
    pub n: usize,
    /// `|r|` の中央値 (重みの大きさのずれ)
    pub med_abs: f64,
    /// `r` の平均 (比の幾何平均の対数)
    pub mean: f64,
    /// `|r|` の最大
    pub max_abs: f64,
    /// `|r - median(r)|` の中央値 (尺度によらないばらつき。重み全体の定数倍は価格付けを変えないので、効くのはこちら)
    pub spread: f64,
    /// `|r| > ln 4` (4 倍を超えてずれた) 行の割合。ずれは少数の行に桁違いに出ることが多く (neos-960392 の 500 反復目:
    /// 中央値 0.17・最大 24)、中央値の統計では拾えない。4 倍は `ENOMOTO_DSE_WEIGHT_CHECK` (`ENOMOTO_T_DSE_ERR_RATIO`) と同じ目安
    pub frac: f64,
}

/// [`DSE_SAMPLE_ONCE`] の標本の確かめの結果。
#[derive(Clone, Copy, Debug)]
pub(crate) struct DseSampleResult {
    /// 基底の行の数
    pub m: usize,
    /// 主実行不能な行の数
    pub n_inf: usize,
    /// 基底の行全体からの標本
    pub all: DseSampleStat,
    /// 主実行不能な行 (価格付けで競う行) からの標本
    pub inf: DseSampleStat,
    /// 判定に使った統計の値
    pub value: f64,
    /// 確かめた時点の反復 (0 = 求解の始め)
    pub iter: usize,
    /// 標本の計算の時間 (秒)
    pub sample_secs: f64,
    /// 全部の行の厳密な重みを計算したか (0 しない、1 した、2 期限・止めの合図でやめた)
    pub full: u8,
    /// 全部の行の計算の時間 (秒)
    pub full_secs: f64,
}

/// [`DSE_SAMPLE_ONCE`] の確かめの本体: 全体と主実行不能な行 (`inf`) から `k` 行ずつ標本を取り、`stat` の統計が `dev` を超えたら
/// 全部の行の厳密な重みを計算して `dse` を置き換える (32 行ごとに期限・取り消し・[`DSE_EXACT_STOP`] を見て、当たったらやめて今の重みのまま)
#[allow(clippy::too_many_arguments)]
fn dse_sample_check(lu: &sparse_lu::FtLu, dse: &mut super::DseState, inf: &[usize], k: usize, dev: f64, stat: u8, iter: usize) -> DseSampleResult {
    let m = dse.w.len();
    // 標本は全部の行から取るので、後回しにした重み (`ENOMOTO_MIP_DSE_LAZY`) を先に埋める
    if dse.lazy.is_some() {
        dse.fill_missing(lu);
    }
    let t0 = std::time::Instant::now();
    let all_rows: Vec<usize> = (0..m).collect();
    let all = dse_sample_deviation(lu, &dse.w, &all_rows, k, 0x9e37_79b9_7f4a_7c15);
    // 主実行不能な行 (集合の並びは順不同なので並べてから選ぶ)
    let mut inf_rows = inf.to_vec();
    inf_rows.sort_unstable();
    let infs = dse_sample_deviation(lu, &dse.w, &inf_rows, k, 0x5851_f42d_4c95_7f2d);
    let (value, kk) = match stat {
        1 => (all.spread, all.n),
        2 => (infs.spread, infs.n),
        3 => (all.frac, all.n),
        4 => (infs.frac, infs.n),
        _ => (all.med_abs, all.n),
    };
    let sample_secs = t0.elapsed().as_secs_f64();
    let (mut full, mut full_secs) = (0u8, 0.0);
    if kk > 0 && value > dev {
        let t1 = std::time::Instant::now();
        let dl = ext_control().and_then(|c| c.deadline);
        let stop = || dl.is_some_and(|d| std::time::Instant::now() >= d) || crate::cancel::is_cancelled() || DSE_EXACT_STOP.with(|h| h.borrow().as_ref().is_some_and(|f| f()));
        match super::DseState::from_basis_stoppable(m, lu, &stop) {
            Some(s) => {
                *dse = s;
                full = 1;
            }
            None => full = 2,
        }
        full_secs = t1.elapsed().as_secs_f64();
    }
    DseSampleResult { m, n_inf: inf.len(), all, inf: infs, value, iter, sample_secs, full, full_secs }
}

/// [`DSE_SAMPLE_ONCE`] の標本の確かめ: `cand` (行の候補) から `k` 行を決まった種の乱数で選び、厳密な重み (BTRAN の 2 乗ノルム) と
/// `cur` の重みの比のずれを測る
fn dse_sample_deviation(lu: &sparse_lu::FtLu, cur: &[f64], cand: &[usize], k: usize, seed: u64) -> DseSampleStat {
    let m = cur.len();
    let c = cand.len();
    if c == 0 || k == 0 {
        return DseSampleStat::default();
    }
    let floor = tunable!("ENOMOTO_T_STEEPEST_EDGE_FLOOR", STEEPEST_EDGE_FLOOR, f64);
    // 決まった種の乱数 (splitmix64) で k 行を重複なしに選ぶ (k >= 候補の数なら全部)
    let rows: Vec<usize> = if k >= c {
        cand.to_vec()
    } else {
        let mut st: u64 = seed ^ (c as u64);
        let mut next = || {
            st = st.wrapping_add(0x9e37_79b9_7f4a_7c15);
            let mut z = st;
            z = (z ^ (z >> 30)).wrapping_mul(0xbf58_476d_1ce4_e5b9);
            z = (z ^ (z >> 27)).wrapping_mul(0x94d0_49bb_1331_11eb);
            z ^ (z >> 31)
        };
        let mut seen = crate::fixhash::HashSet::with_capacity_and_hasher(2 * k, Default::default());
        let mut v = Vec::with_capacity(k);
        while v.len() < k {
            let i = cand[(next() % c as u64) as usize];
            if seen.insert(i) {
                v.push(i);
            }
        }
        v
    };
    let mut scratch = vec![0.0; m];
    let mut z = vec![0.0; m];
    let fresh = lu.update_count() == 0;
    let mut logs = Vec::with_capacity(rows.len());
    for &i in &rows {
        if !cur[i].is_finite() || cur[i] <= 0.0 {
            continue;
        }
        if fresh {
            lu.solve_transpose_unit_into(i, &mut scratch, &mut z);
        } else {
            lu.solve_transpose_unit(i, &mut scratch, &mut z);
        }
        let ex: f64 = z.iter().map(|&v| v * v).sum::<f64>().max(floor);
        logs.push((ex / cur[i].max(floor)).ln());
    }
    if logs.is_empty() {
        return DseSampleStat::default();
    }
    let median = |v: &mut Vec<f64>| {
        v.sort_by(|x, y| x.partial_cmp(y).unwrap_or(std::cmp::Ordering::Equal));
        let n = v.len();
        if n % 2 == 1 { v[n / 2] } else { 0.5 * (v[n / 2 - 1] + v[n / 2]) }
    };
    let n = logs.len();
    let mean = logs.iter().sum::<f64>() / n as f64;
    let mut a: Vec<f64> = logs.iter().map(|v| v.abs()).collect();
    let med_abs = median(&mut a);
    let max_abs = a[n - 1];
    let mut l = logs.clone();
    let mid = median(&mut l);
    let mut d: Vec<f64> = logs.iter().map(|v| (v - mid).abs()).collect();
    let spread = median(&mut d);
    let frac = logs.iter().filter(|v| v.abs() > 4f64.ln()).count() as f64 / n as f64;
    DseSampleStat { n, med_abs, mean, max_abs, spread, frac }
}

pub(crate) fn set_warm_dse(w: Option<Vec<f64>>) {
    WARM_DSE.with(|x| *x.borrow_mut() = w);
}

/// 直近の求解の最後の DSE 重みを取り出す。
pub(crate) fn take_last_dse() -> Option<Vec<f64>> {
    LAST_DSE.with(|l| l.borrow_mut().take())
}

pub(crate) fn take_last_d() -> Option<Vec<f64>> {
    LAST_D.with(|l| l.borrow_mut().take())
}

/// 残っていた LU `lu` が基底 `basis` (位置 `k` の列 `basis[k]`) のものかを検算する: 基底の列の和を右辺にして解き、
/// 解がすべて 1 (相対 1e-6 以内) か。warm start の LU はスレッドローカル ([`WARM_LU`]) で、次元しか見ていなかった。
/// 成分を並列に解くと、ある成分の保存から取り出しまでの間に同じスレッドが別の成分の求解を丸ごと実行 (rayon の仕事の
/// 盗み) し、同じ次元の別の問題の LU を取り違えていた (fome13 は同じ形の 8 成分。4 スレッドで数十回に 1 回、仕上げの
/// 単体法が特異な分解・発散・循環で止まった)。分枝限定法の並行の LP も同じ経路を通る。
fn warm_lu_matches(std: &StdForm, basis: &[usize], lu: &sparse_lu::FtLu) -> bool {
    let m = std.n_rows;
    if lu.dim() != m || basis.len() != m {
        return false;
    }
    let mut rhs = vec![0.0f64; m];
    for &j in basis {
        if j >= std.n_total {
            return false;
        }
        for &(i, v) in std.cols.col(j) {
            rhs[i] += v;
        }
    }
    let mut x = vec![0.0f64; m];
    let mut scratch = vec![0.0f64; m];
    lu.solve_into(&rhs, &mut scratch, &mut x);
    x.iter().all(|&v| (v - 1.0).abs() <= 1e-6)
}

/// 次の warm start に使う LU を渡す (基底と同じ並びのもの)。
pub(crate) fn set_warm_lu(lu: Option<sparse_lu::FtLu>) {
    WARM_LU.with(|w| *w.borrow_mut() = lu.map(Box::new));
    WARM_LU_CHECKED.with(|c| c.set(false));
}

thread_local! {
    /// 外部の打ち切り (時間・反復の上限) で止まったときの状態を残すか ([`request_stop_state`])。
    static WANT_STOP_STATE: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// 外部の打ち切りで止まったときの (基底, DSE 重み (基底位置順), 非基底列の置き場所 (列ごと: -1 下限、+1 上限、0 自由の 0))。
    static LAST_STOP_STATE: std::cell::RefCell<Option<(Vec<usize>, Vec<f64>, Vec<i8>)>> = const { std::cell::RefCell::new(None) };
}

/// 外部の打ち切り (時間・反復の上限) で主ループを抜けるとき、そのときの基底・DSE 重み・非基底列の置き場所を残すかを設定する
/// (残したものは捨てる)。MIP の LP ラッパーが、打ち切られた求解の続きをその基底から始めるために使う
/// (`ENOMOTO_MIP_LP_RESUME`、analysis/lp_hang_20261021.md)。
pub(crate) fn request_stop_state(on: bool) {
    WANT_STOP_STATE.with(|w| w.set(on));
    LAST_STOP_STATE.with(|l| *l.borrow_mut() = None);
}

thread_local! {
    /// 外部の打ち切り (時間・反復の上限) で止まったとき、そのときの基底の双対を [`take_bound_duals`] に残すか ([`request_stop_duals`])
    static WANT_STOP_DUALS: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// `ENOMOTO_MIP_ROOTLP_SAFEBD` (既定で使う): 外部の打ち切り (時間・反復の上限) で主ループを抜けるとき、そのときの基底の
/// 双対 `y = B^-T c_B` (真の費用、標準形の行) を [`take_bound_duals`] に残すかを設定する。MIP の LP ラッパーが、終わらなかった根の LP
/// から正しい下界 (ラグランジュの下界) を作るために使う (analysis/rootlp_iter_20261211 の 6.2 節)
pub(crate) fn request_stop_duals(on: bool) {
    WANT_STOP_DUALS.with(|w| w.set(on));
}

/// [`crate::simplex::mip_lp::RootBd`] を標準形の座標に直したもの
#[derive(Clone, Copy)]
pub(crate) struct RootBdStd {
    pub cut: f64,
    pub t0: std::time::Instant,
    pub id: u64,
    /// 前に見てからの LP の手間が、見る手間の何倍たまったら見るか
    pub every: u64,
}

thread_local! {
    /// `ENOMOTO_MIP_ROOTLP_BDSTOP` ([`crate::simplex::mip_lp::RootBd`]): このスレッドの今の求解の (打ち切り値, その標準形の番地)。同じスレッドが内側で解く別の標準形 (クロスオーバーの修復の費用をずらした写し・尺度つきの写し) には、この打ち切り値を
    /// 当ててはいけないので番地で見分ける。求解が終わったら外す ([`rootbd_enter`]。番地は別の LP に使い回される)
    static ROOTBD_HERE: std::cell::Cell<Option<(RootBdStd, usize)>> = const { std::cell::Cell::new(None) };
    /// このスレッドの直前の求解が [`ROOTBD_HERE`] で止まったか
    static ROOTBD_STOPPED: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// [`ROOTBD_HERE`] を置く・外す。[`ROOTBD_STOPPED`] の値を返して下ろす
pub(crate) fn rootbd_enter(v: Option<RootBdStd>, std: &StdForm) -> bool {
    ROOTBD_HERE.with(|c| c.set(v.map(|b| (b, std as *const StdForm as usize))));
    ROOTBD_STOPPED.with(|c| c.replace(false))
}

/// 外部の打ち切りで止まったときの状態を取り出す ([`request_stop_state`])。
pub(crate) fn take_stop_state() -> Option<(Vec<usize>, Vec<f64>, Vec<i8>)> {
    LAST_STOP_STATE.with(|l| l.borrow_mut().take())
}

/// 最適で返るときに基底の LU を保存するかを設定する (保存済みのものは捨てる)。
pub(crate) fn request_lu(on: bool) {
    WANT_LU.with(|w| w.set(on));
    LAST_LU.with(|l| *l.borrow_mut() = None);
    LAST_D.with(|l| *l.borrow_mut() = None);
}

/// 保存した LU を取り出す。
pub(crate) fn take_last_lu() -> Option<sparse_lu::FtLu> {
    LAST_LU.with(|l| l.borrow_mut().take()).map(|b| *b)
}

thread_local! {
    /// 次の warm start で、非基底列を置く側の希望 (列ごとに -1: 下限、+1: 上限、0: 指定なし)。
    static WARM_NB: std::cell::RefCell<Option<Vec<i8>>> = const { std::cell::RefCell::new(None) };
}

/// 次の warm start で非基底列を置く側の希望を渡す (前回の解での位置。分枝限定法の LP が使う)。
/// 被約費用の符号が希望と合わなくても、ずれが小さければ (費用摂動の大きさ程度) 費用をずらして希望の側に置く。
pub(crate) fn set_warm_nb(nb: Option<Vec<i8>>) {
    WARM_NB.with(|w| *w.borrow_mut() = nb);
}

thread_local! {
    /// 渡した基底が特異なら全スラック基底から始めずに返す求解か ([`arm_warm_sing`])、そうして返したか、出発の基底を一から分解できたか
    static WARM_SING_ARMED: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    static WARM_SING_HIT: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    static WARM_FACTORED: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// 次の [`solve_slope_intercept_dual_from_basis`] で、渡した基底が特異なら全スラック基底から始めずに `None` を返させる
/// (返したかは [`take_warm_sing`]。`mip_lp::back` の基底の控えが使う)
pub(super) fn arm_warm_sing(on: bool) {
    WARM_SING_ARMED.with(|c| c.set(on));
    if on {
        WARM_SING_HIT.with(|c| c.set(false));
        WARM_FACTORED.with(|c| c.set(false));
    }
}

pub(super) fn take_warm_sing() -> bool {
    WARM_SING_HIT.with(|c| c.replace(false))
}

/// 直前の求解が、渡された基底を一から分解して始めたか
pub(super) fn take_warm_factored() -> bool {
    WARM_FACTORED.with(|c| c.replace(false))
}

thread_local! {
    /// `ENOMOTO_MIP_SB_FRESH_LU` ([`super::mip_lp::sb_fresh_on`]): 次の warm start で渡された基底を一から分解したら、分解したての LU・分解の手間・
    /// 基底の列の中身の鍵を控える ([`take_fresh_out`] で取り出す)
    static FRESH_CAPTURE: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    static FRESH_OUT: std::cell::RefCell<Option<FreshLu>> = const { std::cell::RefCell::new(None) };
    /// 次の warm start で、一から分解する代わりに使う分解したての LU (鍵が合うときだけ)
    static FRESH_IN: std::cell::RefCell<Option<FreshLu>> = const { std::cell::RefCell::new(None) };
    /// 数え (診断): (控えた回数, 使い回した回数)
    static FRESH_STATS: std::cell::Cell<(u64, u64)> = const { std::cell::Cell::new((0, 0)) };
}

/// `ENOMOTO_MIP_SB_FRESH_LU` の数え (このスレッドの、控えた回数と使い回した回数)
pub(crate) fn fresh_stats() -> (u64, u64) {
    FRESH_STATS.with(|c| c.get())
}

/// 分解したての LU ([`FRESH_OUT`]・[`FRESH_IN`]): (基底の列, LU, 分解で増えた手間 ([`crate::ticks::raw`] の差), 基底の列の中身の鍵)
pub(crate) type FreshLu = (Vec<usize>, std::sync::Arc<sparse_lu::FtLu>, [u64; crate::ticks::NK], u64);

pub(crate) fn set_fresh_capture(on: bool) {
    FRESH_CAPTURE.with(|c| c.set(on));
}

pub(crate) fn take_fresh_out() -> Option<FreshLu> {
    FRESH_OUT.with(|f| f.borrow_mut().take())
}

pub(crate) fn set_fresh_in(f: Option<FreshLu>) {
    FRESH_IN.with(|x| *x.borrow_mut() = f);
}

/// 基底の列 `wb` の中身 (行の数・列の番号・各列の非零の行と値のビット) の鍵。同じ鍵なら同じ基底の行列とみなす (手間は数えない)
fn fresh_key(std: &StdForm, wb: &[usize]) -> u64 {
    use std::hash::{Hash, Hasher};
    let mut h = std::collections::hash_map::DefaultHasher::new();
    (std.n_rows, std.n_total).hash(&mut h);
    for &j in wb {
        j.hash(&mut h);
        if j < std.n_total {
            for &(i, v) in std.cols.col(j) {
                (i, v.to_bits()).hash(&mut h);
            }
        }
    }
    h.finish()
}

thread_local! {
    /// 次の [`solve_slope_intercept_dual`] の 1 回だけ、全スラック基底の代わりに使う基底 (列番号、長さ `m`)。
    static WARM_BASIS: std::cell::RefCell<Option<Vec<usize>>> = const { std::cell::RefCell::new(None) };
}

/// 基底 `basis` (列番号、長さ `m`) から傾き・切片二段解法の主ループを始める (クロスオーバーの仕上げ用)。
///
/// 全スラック基底の crash と同じ考えで、非基底列は被約費用 `d = c - A^T B^{-T} c_B` (摂動済みの費用) の
/// 符号が好む側に置く (無限の側は記号的な `M`)。こうすると開始時の基底は (`M` 切り詰め問題で) 双対実行可能に
/// なり、主ループの段階 A・B と仕上げがそのまま使える (DSE・BFRT・超疎の経路を含む)。`M` で置けない列
/// (スラック列の無限の上限) で `d` の符号が逆なら、その列の費用を `d` の分だけずらして 0 にする (最後の
/// polish が真の費用で直す)。基底が特異なら全スラック基底から始める。DSE の重みは単位で始める。
pub(super) fn solve_slope_intercept_dual_from_basis(std: &StdForm, opts: &crate::types::LpOptions, basis: Vec<usize>) -> Option<SimplexResult> {
    WARM_BASIS.with(|w| *w.borrow_mut() = Some(basis));
    let r = solve_slope_intercept_dual(std, opts);
    WARM_BASIS.with(|w| *w.borrow_mut() = None);
    r
}

/// 試作 `ENOMOTO_SIMPLEX_WARM_SING_REPAIR=1` (既定オフ): warm start で渡した基底の LU が特異なら、特異の原因の基底列だけを
/// スラックに差し替えて残りの基底で warm start する ([`warm_start_basis`])。オフなら今まで通り全スラック基底から解く。
/// 試作 `ENOMOTO_MIP_PROBE_BASIS_GUARD` の `h`・`H` (analysis/probe_basis_20261106.md「改良 (11-08)」): MIP の根の LP の求解の間だけ立て、
/// [`warm_sing_repair`] を有効にする (特異な基底列だけをスラックに替えて warm start する)。全スレッドに効く
pub(crate) static SING_REPAIR_GLOBAL: crate::solve_id::PerSolve<bool> = crate::solve_id::PerSolve::new();

pub(crate) fn warm_sing_repair() -> bool {
    if let Some(v) = SING_REPAIR_OVERRIDE.with(|o| o.get()) {
        return v;
    }
    if SING_REPAIR_GLOBAL.get().unwrap_or(false) {
        return true;
    }
    env_str!("ENOMOTO_SIMPLEX_WARM_SING_REPAIR").is_some_and(|v| v != "0")
}

/// `ENOMOTO_SIMPLEX_WARM_SING_REPAIR=2`: 差し替えた基底で非基底列を置いたとき費用のずらしが 1 列でも要るなら、差し替えを諦めて
/// 今まで通り全スラック基底から解く (差し替えた基底が双対実行可能なときだけ使う)。
fn warm_sing_repair_strict() -> bool {
    env_str!("ENOMOTO_SIMPLEX_WARM_SING_REPAIR") == Some("2")
}

/// `ENOMOTO_SIMPLEX_WARM_SING_REPAIR=3`: 差し替える列が `ENOMOTO_T_WARM_SING_REPAIR_MAX` (既定 100) 列を超えるなら、差し替えを諦めて
/// 今まで通り全スラック基底から解く (一次従属な列が多い基底は全体が今の問題に合っておらず、差し替えても全スラック基底より遠い。
/// 前処理の LP の基底からの根で数百〜数千列。木のノード・再スタートの根は数十列以下。analysis/singular_fix_a_20261102.md)。
fn warm_sing_repair_max() -> Option<usize> {
    (env_str!("ENOMOTO_SIMPLEX_WARM_SING_REPAIR") == Some("3")).then(|| tunable!("ENOMOTO_T_WARM_SING_REPAIR_MAX", 100usize, usize))
}

thread_local! {
    /// 診断 `ENOMOTO_SIMPLEX_WARM_SING_AB` の間だけ、[`warm_sing_repair`] の答えを上書きする。
    static SING_REPAIR_OVERRIDE: std::cell::Cell<Option<bool>> = const { std::cell::Cell::new(None) };
    /// 直近の warm start の (費用をずらした列の数, 主実行不能な基底変数の数) (診断 `ENOMOTO_SIMPLEX_WARM_SING_AB` 用)
    static LAST_WARM_INFO: std::cell::Cell<(usize, usize)> = const { std::cell::Cell::new((0, 0)) };
}

/// 試作 `ENOMOTO_MIP_DSE_INIT` の `r` ([`dse_init_has`]): 木のノードの LP を解くあいだだけ、渡した基底が特異なら特異な列だけを
/// スラックに替えて warm start する ([`warm_sing_repair`] を真にする。全スラック基底からの解き直しを避ける)。手放すときに前の値へ戻す。
/// 試作 `ENOMOTO_MIP_NODELP_BFRT_GROUP` (analysis/lpwarm_20261118): このスレッドで、生きているあいだ [`BFRT_GROUP_SCOPE`] を 1 (`gz`) にする
pub(crate) struct BfrtGroupScope(u8);

impl BfrtGroupScope {
    pub(crate) fn new() -> Self {
        BfrtGroupScope(BFRT_GROUP_SCOPE.with(|c| c.replace(1)))
    }
}

impl Drop for BfrtGroupScope {
    fn drop(&mut self) {
        BFRT_GROUP_SCOPE.with(|c| c.set(self.0));
    }
}

pub(crate) struct SingRepairScope(Option<bool>);

impl SingRepairScope {
    pub(crate) fn new() -> Self {
        SingRepairScope(SING_REPAIR_OVERRIDE.with(|o| o.replace(Some(true))))
    }
}

impl Drop for SingRepairScope {
    fn drop(&mut self) {
        SING_REPAIR_OVERRIDE.with(|o| o.set(self.0));
    }
}

/// 診断 `ENOMOTO_SIMPLEX_WARM_SING_AB=1` (振る舞いは `ENOMOTO_SIMPLEX_WARM_SING_REPAIR=1` と同じ、時間は余計にかかる):
/// 渡した基底が特異な求解を、全スラック基底から (今の既定) と差し替えた基底からの 2 通りで解き、反復・時間・目的関数値を
/// `SING_AB` の行で stderr に出す。返すのは差し替えた側の結果 (後に解くので、スレッドローカルの出力もそちらのもの)。
/// 特異でなければ何もせず `None`。
fn sing_ab(std: &StdForm, opts: &crate::types::LpOptions) -> Option<Option<SimplexResult>> {
    if !env_str!("ENOMOTO_SIMPLEX_WARM_SING_AB").is_some_and(|v| v != "0") || SING_REPAIR_OVERRIDE.with(|o| o.get()).is_some() {
        return None;
    }
    let wb = WARM_BASIS.with(|w| w.borrow().clone())?;
    let m = std.n_rows;
    if wb.len() != m || m == 0 {
        return None;
    }
    let mut pos: Vec<Option<usize>> = vec![None; std.n_total];
    for (k, &j) in wb.iter().enumerate() {
        if j >= std.n_total || pos[j].is_some() {
            return None;
        }
        pos[j] = Some(k);
    }
    if super::basis_kernel::factorize_basis(std, &pos, None).is_some() {
        return None;
    }
    let (nb, d, dse) = (WARM_NB.with(|w| w.borrow().clone()), WARM_D.with(|w| w.borrow().clone()), WARM_DSE.with(|w| w.borrow().clone()));
    let lu = WARM_LU.with(|w| w.borrow().clone());
    let obj = |r: &Option<SimplexResult>| match r {
        Some(SimplexResult { status: Status::Optimal, x: Some(x) }) => x.iter().zip(&std.c).map(|(a, b)| a * b).sum::<f64>(),
        _ => f64::NAN,
    };
    let st = |r: &Option<SimplexResult>| r.as_ref().map_or("none".to_string(), |r| format!("{:?}", r.status));
    let run = |repair: bool| {
        WARM_BASIS.with(|w| *w.borrow_mut() = Some(wb.clone()));
        WARM_NB.with(|w| *w.borrow_mut() = nb.clone());
        WARM_D.with(|w| *w.borrow_mut() = d.clone());
        WARM_DSE.with(|w| *w.borrow_mut() = dse.clone());
        WARM_LU.with(|w| *w.borrow_mut() = lu.clone());
        WARM_LU_CHECKED.with(|c| c.set(false));
        SING_REPAIR_OVERRIDE.with(|o| o.set(Some(repair)));
        let (it0, t0) = (ext_iterations(), std::time::Instant::now());
        let r = solve_slope_intercept_dual(std, opts);
        SING_REPAIR_OVERRIDE.with(|o| o.set(None));
        (ext_iterations() - it0, t0.elapsed().as_secs_f64(), r)
    };
    let (it_c, t_c, r_c) = run(false);
    let k = super::nb_diag::peek_repaired_reset();
    LAST_WARM_INFO.with(|x| x.set((usize::MAX, usize::MAX)));
    let (it_r, t_r, r_r) = run(true);
    let (shifted, infeas) = LAST_WARM_INFO.with(|x| x.get());
    let k = super::nb_diag::peek_repaired_reset().max(k);
    eprintln!(
        "SING_AB site={}{} m={m} n={} rep={k} shifted={} pinf={} it_crash={it_c} it_rep={it_r} t_crash={t_c:.5} t_rep={t_r:.5} st_crash={} st_rep={} obj_crash={:.9e} obj_rep={:.9e}",
        if super::nb_diag::in_sub() { "sub_" } else { "" },
        super::nb_diag::cur_site_name(),
        std.n_total - m,
        shifted as i64,
        infeas as i64,
        st(&r_c),
        st(&r_r),
        obj(&r_c),
        obj(&r_r)
    );
    super::nb_diag::set_repaired(k);
    WARM_BASIS.with(|w| *w.borrow_mut() = None);
    Some(r_r)
}

/// [`solve_slope_intercept_dual_from_basis`] の開始状態を作る。成功したら真。
fn warm_start_basis(
    std: &StdForm,
    n_orig: usize,
    wb: &[usize],
    active_cost: &mut [f64],
    basis: &mut Vec<usize>,
    basis_pos: &mut Vec<Option<usize>>,
    nb_status: &mut Vec<Option<NbStatus>>,
    d_out: &mut Vec<f64>,
) -> bool {
    let m = std.n_rows;
    let n_total = std.n_total;
    crate::ticks::lp_touch(crate::ticks::LT_SETUP, n_total + m);
    let warm_d = WARM_D.with(|w| w.borrow_mut().take()).filter(|d| d.len() == n_total);
    if wb.len() != m {
        return false;
    }
    let mut pos: Vec<Option<usize>> = vec![None; n_total];
    for (k, &j) in wb.iter().enumerate() {
        if j >= n_total || pos[j].is_some() {
            return false;
        }
        pos[j] = Some(k);
    }
    // 特異の修復で差し替えた基底 (`ENOMOTO_SIMPLEX_WARM_SING_REPAIR`)。差し替えたら以下は `wb` の代わりにこれを使う。
    let repaired_wb: Vec<usize>;
    let mut repaired_wb_used = false;
    let mut wb = wb;
    let lu = match WARM_LU.with(|w| w.borrow_mut().take()) {
        Some(l) if warm_lu_matches(std, wb, &l) => *l,
        _ if warm_sing_repair() => {
            // 試作 (既定オフ): 渡した基底の LU が特異なら丸ごと捨てず、ピボットの取れなかった基底列だけを残りの行の
            // スラックに差し替える (HiGHS の rank deficiency の扱い、[`super::basis_kernel::factorize_basis_repair`])。
            // 外れた列は非基底になり、下の規則 (被約費用の符号の側、希望があればその側) で置かれる。
            // 正則な基底では `refactorize(std, &pos, None)` と同じ分解 (経路も同じ) で、何も変えない。
            let mut b = wb.to_vec();
            match super::basis_kernel::factorize_basis_repair(std, &mut b, &mut pos, None) {
                Some((_, replaced)) if warm_sing_repair_max().is_some_and(|mx| replaced.len() > mx) => {
                    // 差し替えが多すぎる: 今まで通り warm start をやめる
                    SINGULAR_BAILOUT.with(|f| f.set(true));
                    return false;
                }
                Some((l, replaced)) => {
                    if !replaced.is_empty() {
                        super::nb_diag::set_repaired(replaced.len() as u32);
                        if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
                            eprintln!("DEBUG_EXT: warm start basis was singular, replaced {} columns by slacks", replaced.len());
                        }
                        repaired_wb = b;
                        wb = &repaired_wb;
                        repaired_wb_used = true;
                    }
                    l
                }
                None => {
                    // 修復もできない: 今まで通り warm start をやめる (`refactorize` と同じく印を立てる)
                    SINGULAR_BAILOUT.with(|f| f.set(true));
                    return false;
                }
            }
        }
        _ => {
            // `ENOMOTO_MIP_SB_FRESH_LU`: 同じ基底の行列を前に一から分解した LU が渡されていれば、分解の代わりにその写しを使い、
            // 分解の手間を同じだけ数える (`refactorize(std, &pos, None)` は基底と行列だけで決まるので LU は同じ。道筋を変えない)
            let fresh = FRESH_IN.with(|f| f.borrow_mut().take()).filter(|f| f.0.as_slice() == wb && f.3 == fresh_key(std, wb));
            let l = match fresh {
                Some((_, l, tk, _)) => {
                    if refac_deadline_stop() {
                        return false;
                    }
                    crate::ticks::add_raw(&tk);
                    FRESH_STATS.with(|c| c.set((c.get().0, c.get().1 + 1)));
                    sparse_lu::FtLu::clone(&l)
                }
                None => {
                    let cap = FRESH_CAPTURE.with(|c| c.replace(false));
                    let tk0 = cap.then(crate::ticks::raw);
                    let Some(l) = refactorize(std, &pos, None) else {
                        return false;
                    };
                    if let Some(t0) = tk0 {
                        let t1 = crate::ticks::raw();
                        let d: [u64; crate::ticks::NK] = std::array::from_fn(|k| t1[k].wrapping_sub(t0[k]));
                        FRESH_OUT.with(|f| *f.borrow_mut() = Some((wb.to_vec(), std::sync::Arc::new(l.clone()), d, fresh_key(std, wb))));
                        FRESH_STATS.with(|c| c.set((c.get().0 + 1, c.get().1)));
                    }
                    l
                }
            };
            WARM_FACTORED.with(|c| c.set(true));
            l
        }
    };
    xprof("w_lu");
    // 費用が真の費用と同じ (再最適化の近道) で、前回の求解の最終の被約費用が渡されていればそれを使う
    // (同じ基底・同じ費用なので d は同じ。BTRAN と O(nnz) の計算を省く)
    let same_cost = active_cost.iter().zip(&std.c).all(|(a, c)| a == c);
    let warm_d = warm_d.filter(|_| same_cost);
    let mut y = vec![0.0; m];
    let mut scratch = vec![0.0; m];
    if warm_d.is_none() {
        let cb: Vec<f64> = wb.iter().map(|&j| active_cost[j]).collect();
        lu.solve_transpose_into(&cb, &mut scratch, &mut y);
    }
    let mut st = vec![None; n_total];
    d_out.clear();
    d_out.resize(n_total, 0.0);
    let mut shifted = 0usize;
    let hint = WARM_NB.with(|w| w.borrow_mut().take()).filter(|h| h.len() == n_total);
    // 真の費用での双対 (希望の側が真の費用で双対実行可能かの判定用)
    // 費用が真の費用と同じ (再最適化の近道) なら y と同じなので計算し直さない
    let y_true: Vec<f64> = if hint.is_some() && same_cost {
        y.clone()
    } else if hint.is_some() {
        let cb_true: Vec<f64> = wb.iter().map(|&j| std.c[j]).collect();
        let mut yt = vec![0.0; m];
        lu.solve_transpose_into(&cb_true, &mut scratch, &mut yt);
        yt
    } else {
        Vec::new()
    };
    let hint_tol = tunable!("ENOMOTO_T_WARM_NB_TOL", 1e-7, f64);
    // `ENOMOTO_SIMPLEX_WARM_SING_REPAIR=2` で差し替えを諦めるときに戻す費用
    let cost_backup: Option<Vec<f64>> = (repaired_wb_used && warm_sing_repair_strict()).then(|| active_cost.to_vec());
    for j in 0..n_total {
        if pos[j].is_some() {
            continue;
        }
        let d = match &warm_d {
            Some(wd) => wd[j],
            None => {
                let mut d = active_cost[j];
                for &(i, a) in std.cols.col(j) {
                    d -= a * y[i];
                }
                d
            }
        };
        d_out[j] = d;
        let (lo, hi) = (std.lb[j], std.ub[j]);
        let free = lo == f64::NEG_INFINITY && hi == f64::INFINITY;
        // 前回の位置の希望: 有限の境界の側で、被約費用のずれが小さければ費用をずらしてそちらに置く
        // (双対退化した列が反対側に置き直されて主実行不能が大量に生じるのを防ぐ)
        if let Some(h) = &hint {
            // 真の費用での被約費用。希望の側でこれが双対実行可能なら、摂動済み費用での符号のずれは摂動による
            // ものなので、費用をずらして希望の側に置く (双対退化した列で特に多い)
            let dt = if same_cost {
                d
            } else {
                let mut dt = std.c[j];
                for &(i, a) in std.cols.col(j) {
                    dt -= a * y_true[i];
                }
                dt
            };
            let small = hint_tol * (1.0 + std.c[j].abs());
            // 希望が ±2 なら被約費用の符号によらずその側に置く (主実行可能な基底から始めるとき。費用をずらす)。
            if h[j] < 0 && lo.is_finite() && (h[j] == -2 || dt >= -small) {
                if d < -TOL {
                    active_cost[j] -= d;
                    d_out[j] = 0.0;
                    shifted += 1;
                }
                st[j] = Some(NbStatus::Lower);
                continue;
            }
            if h[j] > 0 && hi.is_finite() && (h[j] == 2 || dt <= small) {
                if d > TOL {
                    active_cost[j] -= d;
                    d_out[j] = 0.0;
                    shifted += 1;
                }
                st[j] = Some(NbStatus::Upper);
                continue;
            }
        }
        // 構造列の無限の側は `M` で置ける。スラック列の無限の側には置けない。
        let can_lower = lo.is_finite() || j < n_orig;
        let can_upper = hi.is_finite() || j < n_orig;
        st[j] = Some(if free && j < n_orig && d.abs() <= TOL {
            NbStatus::Zero
        } else if d >= -TOL {
            if can_lower {
                NbStatus::Lower
            } else {
                active_cost[j] -= d;
                d_out[j] = 0.0;
                shifted += 1;
                NbStatus::Upper
            }
        } else if can_upper {
            NbStatus::Upper
        } else {
            active_cost[j] -= d;
            d_out[j] = 0.0;
            shifted += 1;
            NbStatus::Lower
        });
    }
    xprof("w_d");
    if shifted > 0 && repaired_wb_used && warm_sing_repair_strict() {
        // 差し替えた基底は双対実行可能でない: 今まで通り warm start をやめる
        super::nb_diag::set_repaired(0);
        if let Some(c) = cost_backup {
            active_cost.copy_from_slice(&c);
        }
        SINGULAR_BAILOUT.with(|f| f.set(true));
        return false;
    }
    // 診断用 (`ENOMOTO_MIP_NB_DIAG`): `set_basis` に渡された置き場所 (保存した側) と実際に置いた側の食い違いと、そのうち
    // 保存した側を希望に渡せばその側に置かれた数 (上の希望の判定と同じ条件) を数える (振る舞いは変えない)
    if let Some(saved) = super::nb_diag::take_saved().filter(|s| s.len() == n_total && hint.is_some()) {
        let (mut eff, mut fix) = (0u32, 0u32);
        for j in 0..n_total {
            let s = saved[j];
            if s == 0 || pos[j].is_some() {
                continue;
            }
            let placed = match st[j] {
                Some(NbStatus::Lower) => -1,
                Some(NbStatus::Upper) => 1,
                _ => 0,
            };
            if placed == s {
                continue;
            }
            eff += 1;
            let mut dt = std.c[j];
            for &(i, a) in std.cols.col(j) {
                dt -= a * y_true[i];
            }
            let small = hint_tol * (1.0 + std.c[j].abs());
            let (lo, hi) = (std.lb[j], std.ub[j]);
            if (s < 0 && lo.is_finite() && dt >= -small) || (s > 0 && hi.is_finite() && dt <= small) {
                fix += 1;
            }
        }
        super::nb_diag::set_eff(eff, fix);
    }
    if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
        let (mut agree, mut differ, mut unknown) = (0, 0, 0);
        if let Some(h) = &hint {
            for j in 0..n_total {
                match (st[j], h[j]) {
                    (None, _) => {}
                    (_, 0) => unknown += 1,
                    (Some(NbStatus::Lower), -1 | -2) | (Some(NbStatus::Upper), 1 | 2) => agree += 1,
                    _ => differ += 1,
                }
            }
        }
        // 主実行不能な基底変数の数 (非基底列を選んだ側に置いたときの x_B)
        let mut rhs = std.b.clone();
        for j in 0..n_total {
            let v = match st[j] {
                Some(NbStatus::Lower) if std.lb[j].is_finite() => std.lb[j],
                Some(NbStatus::Upper) if std.ub[j].is_finite() => std.ub[j],
                _ => 0.0,
            };
            if v != 0.0 {
                for &(i, a) in std.cols.col(j) {
                    rhs[i] -= a * v;
                }
            }
        }
        let mut xb = vec![0.0; m];
        let mut scratch2 = vec![0.0; m];
        // 数えるための求解の手間は、再分解の時計 (LU の tick) にも手間の単位にも残さない: 残すと再分解の時機が変わり、
        // 診断を付けただけで道筋が変わる (並べ替えた irish-electricity は 87 秒で解けるのに 900 秒で終わらなくなった)
        let snap = crate::ticks::snap();
        lu.clone().solve_into(&rhs, &mut scratch2, &mut xb);
        crate::ticks::restore(&snap);
        let infeas = wb.iter().zip(&xb).filter(|&(&j, &v)| v < std.lb[j] - 1e-7 || v > std.ub[j] + 1e-7).count();
        eprintln!("DEBUG_EXT: warm start from a given basis (cost shifts {shifted}, hint agree {agree} differ {differ} unknown {unknown}, primal infeasible basics {infeas})");
    }
    if env_str!("ENOMOTO_SIMPLEX_WARM_SING_AB").is_some() {
        // 主実行不能な基底変数の数 (非基底列を選んだ側に置いたときの x_B)
        let mut rhs = std.b.clone();
        for j in 0..n_total {
            let v = match st[j] {
                Some(NbStatus::Lower) if std.lb[j].is_finite() => std.lb[j],
                Some(NbStatus::Upper) if std.ub[j].is_finite() => std.ub[j],
                _ => 0.0,
            };
            if v != 0.0 {
                for &(i, a) in std.cols.col(j) {
                    rhs[i] -= a * v;
                }
            }
        }
        let mut xb = vec![0.0; m];
        let snap = crate::ticks::snap();
        lu.clone().solve_into(&rhs, &mut scratch, &mut xb);
        crate::ticks::restore(&snap);
        let infeas = wb.iter().zip(&xb).filter(|&(&j, &v)| v < std.lb[j] - 1e-7 || v > std.ub[j] + 1e-7).count();
        LAST_WARM_INFO.with(|x| x.set((shifted, infeas)));
    }
    *basis = wb.to_vec();
    *basis_pos = pos;
    *nb_status = st;
    // 主ループの最初の分解に使えるよう戻しておく (この LU は `basis` の分解: 検算済み・作り直し・修復のどれか。主ループの準備は
    // 同じ検算をもう一度しない、[`WARM_LU_CHECKED`])
    WARM_LU.with(|w| *w.borrow_mut() = Some(Box::new(lu)));
    WARM_LU_CHECKED.with(|c| c.set(true));
    true
}

thread_local! {
    /// [`warm_start_basis`] が `WARM_LU` に戻した LU は、決めた基底の分解であることが確かめてある (主ループの準備の
    /// `warm_lu_matches` を省く。`ENOMOTO_SIMPLEX_WARM_LU_RECHECK=1` で従来どおりもう一度確かめる)
    static WARM_LU_CHECKED: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// 段階 A (傾き問題) だけを解いた結果 ([`solve_stage_a`])。
pub(super) enum StageA {
    /// 段階 A だけで結論が出た (制約が無い、`z^1 < 0` で区別を求められていない、など)。
    Done(SimplexResult),
    /// `z^1 = 0`: 元の LP は双対実行可能 (傾き問題は「費用を下げる後退方向が無いか」を問う問題で、その
    /// 最適値 0 は Farkas の補題で双対実行可能と同値)。有限最適か実行不能。`y` は段階 A の最終基底の
    /// 双対 `B^{-T} c_B` (真の費用。LP の符号で被約費用は `c - A^T y`)。
    DualFeasible { y: Vec<f64> },
    /// `z^1 < 0`: 有限最適は無い (実行不能か非有界)。`x1` は主の半直線 (`A x^1 = 0`、境界の後退錐の中、
    /// `c^T x^1 = z^1 < 0`)。実行可能なら非有界。
    NoFiniteOptimum { x1: Vec<f64> },
}

/// 傾き・切片二段解法の段階 A だけを解く (段階 B を内点法などで解くため)。打ち切りの印を立てて
/// [`solve_slope_intercept_dual`] を呼び、段階 B に移る直前で止める。`None` は二段解法が諦めた場合。
pub(super) fn solve_stage_a(std: &StdForm, opts: &crate::types::LpOptions) -> Option<StageA> {
    STOP_AFTER_STAGE_A.with(|f| f.set(true));
    STAGE_A_OUT.with(|o| *o.borrow_mut() = None);
    let res = solve_slope_intercept_dual(std, opts);
    STOP_AFTER_STAGE_A.with(|f| f.set(false));
    let out = STAGE_A_OUT.with(|o| o.borrow_mut().take());
    match out {
        Some(st) => Some(st),
        None => res.map(StageA::Done),
    }
}

thread_local! {
    /// 診断 `ENOMOTO_SIMPLEX_LUCLOCK_LOG` (analysis/luclock_20261111.md): [`lower_bound_from_basis`] の (呼んだ回数, 合成クロックの tick)。
    static LUCLOCK_BOUND: std::cell::Cell<(u64, u64)> = const { std::cell::Cell::new((0, 0)) };
}

/// 診断 `ENOMOTO_SIMPLEX_LUCLOCK_LOG=1` (振る舞いは変えない): 双対単体法の主ループを抜けるときに、反復が
/// `ENOMOTO_T_LUCLOCK_LOG_MIN_ITERS` (既定 1000) 以上なら `LUCLOCK {...}` の 1 行 (行・列・反復・秒・分解の数・トリガ別の数・
/// 下界の計算の回数と tick・共有の下界の有無・形) を stderr に出す。
struct LuClockLog {
    t0: std::time::Instant,
    m: usize,
    n: usize,
    iters: std::cell::Cell<usize>,
    shared: bool,
    builds0: u64,
    counts0: [u64; 3],
    bound0: (u64, u64),
}

impl LuClockLog {
    fn new(m: usize, n: usize, shared: bool) -> Option<Self> {
        env_str!("ENOMOTO_SIMPLEX_LUCLOCK_LOG").filter(|v| *v != "0")?;
        Some(LuClockLog {
            t0: std::time::Instant::now(),
            m,
            n,
            iters: std::cell::Cell::new(0),
            shared,
            builds0: sparse_lu::LU_BUILDS.with(|c| c.get()),
            counts0: super::basis_kernel::LUCLOCK_COUNTS.with(|c| [c[0].get(), c[1].get(), c[2].get()]),
            bound0: LUCLOCK_BOUND.with(|c| c.get()),
        })
    }
}

impl Drop for LuClockLog {
    fn drop(&mut self) {
        let it = self.iters.get();
        if it < tunable!("ENOMOTO_T_LUCLOCK_LOG_MIN_ITERS", 1000usize, usize) {
            return;
        }
        let b = sparse_lu::LU_BUILDS.with(|c| c.get()) - self.builds0;
        let c = super::basis_kernel::LUCLOCK_COUNTS.with(|c| [c[0].get(), c[1].get(), c[2].get()]);
        let bd = LUCLOCK_BOUND.with(|c| c.get());
        eprintln!(
            "LUCLOCK {{\"m\": {}, \"n\": {}, \"iters\": {it}, \"secs\": {:.4}, \"builds\": {b}, \"clock\": {}, \"maxupd\": {}, \"fill\": {}, \"bounds\": {}, \"bound_tick\": {}, \"shared\": {}}}",
            self.m,
            self.n,
            self.t0.elapsed().as_secs_f64(),
            c[0] - self.counts0[0],
            c[1] - self.counts0[1],
            c[2] - self.counts0[2],
            bd.0 - self.bound0.0,
            bd.1 - self.bound0.1,
            self.shared,
        );
    }
}

/// 診断 `ENOMOTO_DEBUG_LB_BAD` (analysis/tickscan_20261224 の 3 節、道筋は変えない): 下界を -inf にする列 (境界が無限の側に被約費用が向く列)
/// を、構造の列とスラックに分けて数え、大きい順に 5 本を出す
fn lb_bad_report(std: &StdForm, basis: &[usize], y: &[f64]) {
    let ymax = y.iter().fold(0.0f64, |a, v| a.max(v.abs()));
    let tiny = lb_tiny(ymax);
    let n = std.n_total - std.n_rows;
    let basic: crate::fixhash::HashSet<usize> = basis.iter().copied().collect();
    let mut v: Vec<(f64, usize)> = Vec::new();
    for j in 0..std.n_total {
        let d = std.c[j] - std.cols.col(j).iter().map(|&(i, a)| a * y[i]).sum::<f64>();
        if (d > tiny && !std.lb[j].is_finite()) || (d < -tiny && !std.ub[j].is_finite()) {
            v.push((d, j));
        }
    }
    v.sort_by(|a, b| b.0.abs().total_cmp(&a.0.abs()));
    let ns = v.iter().filter(|x| x.1 < n).count();
    let nb = v.iter().filter(|x| basic.contains(&x.1)).count();
    let top: Vec<String> = v.iter().take(5).map(|&(d, j)| format!("{}{} d={d:.2e} [{}, {}]{}", if j < n { "x" } else { "row " }, if j < n { j } else { j - n }, std.lb[j], std.ub[j], if basic.contains(&j) { " basic" } else { "" })).collect();
    eprintln!("LB_BAD ymax {ymax:.3e} tiny {tiny:.1e}: structural {ns} slack {} (basic {nb}); {}", v.len() - ns, top.join("; "));
}

/// 双対の下界で、境界が無限の向きの被約費用を 0 とみなす大きさ。双対の最大 `ymax` の 1e-9 倍だが、`ENOMOTO_T_LB_TINY_CAP` (既定 1e-6、0 で上限なし) までにする
/// (丸めの大きさ 1e-14 (1 + ymax) は下回らない)。big-M の行の双対は 1e9 を越え、上限がないと 1 を越える本物の被約費用まで捨てて、下界が真の値より大きくなる
/// (fuzz_switch の種 92489: 最適解を含む強分枝の子を「打ち切りに達した」と刈っていた。analysis/widecoef_20261224 の 74 節)
pub(crate) fn lb_tiny(ymax: f64) -> f64 {
    let t = 1e-9 * (1.0 + ymax);
    let cap = tunable!("ENOMOTO_T_LB_TINY_CAP", 1e-6, f64);
    if cap > 0.0 {
        t.min(cap.max(1e-14 * (1.0 + ymax)))
    } else {
        t
    }
}

/// 今の基底の双対 `y = B^{-T} c_B` (真の費用) から、元の問題の最適値の下界
/// `L(y) = b·y + Σ_j min_{l_j <= x_j <= u_j} (c - A^T y)_j x_j` を計算する。どの `y` でも正しい下界で、
/// 無限の境界の向きに有意な被約費用がある列があれば `-inf` (使えない)。
fn lower_bound_from_basis(std: &StdForm, basis: &[usize], lu: &sparse_lu::FtLu) -> f64 {
    xprof("main");
    struct BoundDone;
    impl Drop for BoundDone {
        fn drop(&mut self) {
            xprof("bound");
        }
    }
    let _bd = BoundDone;
    let y = bound_duals(std, basis, lu);
    if env_str!("ENOMOTO_DEBUG_LB_BAD").is_some() {
        lb_bad_report(std, basis, &y);
    }
    lower_bound_at(std, &y)
}

/// 下界の値そのものを、打ち切り値との比べのほかにも使うか (進みの見張り [`ExtProgress`]・差し替えの試作 [`ExtLive`]・数え [`ProgSer`])
fn bound_value_needed() -> bool {
    EXT_PROG.with(|x| x.get()).is_some() || EXT_LIVE_ON.with(|x| x.get()) || PROG_SER_ON.with(|x| x.get()) || dcl::on()
}

/// 今の基底の双対 `y = B^{-T} c_B` (真の費用)。打ち切りで止めたときに双対証明に使えるよう [`BOUND_DUALS`] に残す
fn bound_duals(std: &StdForm, basis: &[usize], lu: &sparse_lu::FtLu) -> Vec<f64> {
    // この計算の分を診断 `ENOMOTO_SIMPLEX_LUCLOCK_LOG` 用に [`LUCLOCK_BOUND`] に数える
    struct TickCount<'a>(&'a sparse_lu::FtLu, u64);
    impl Drop for TickCount<'_> {
        fn drop(&mut self) {
            let t = self.0.synth_tick();
            LUCLOCK_BOUND.with(|c| c.set((c.get().0 + 1, c.get().1 + t.saturating_sub(self.1))));
        }
    }
    let _tick = TickCount(lu, lu.synth_tick());
    let m = std.n_rows;
    let cb: Vec<f64> = basis.iter().map(|&j| std.c[j]).collect();
    let mut y = vec![0.0; m];
    let mut scratch = vec![0.0; m];
    let t0 = dcl::skip_on().then(std::time::Instant::now);
    lu.solve_transpose_into(&cb, &mut scratch, &mut y);
    if let Some(t) = t0 {
        LB_BTRAN_NS.with(|x| x.set(t.elapsed().as_nanos() as u64));
    }
    // 打ち切りで止めたときに双対証明に使えるよう、この双対を残す
    BOUND_DUALS.with(|b| b.borrow_mut().clone_from(&y));
    y
}

/// 双対 `y` での下界 `L(y)` (式は [`lower_bound_from_basis`])
fn lower_bound_at(std: &StdForm, y: &[f64]) -> f64 {
    let ymax = y.iter().fold(0.0f64, |a, v| a.max(v.abs()));
    let tiny = lb_tiny(ymax);
    let mut lb: f64 = std.b.iter().zip(y).map(|(b, y)| b * y).sum();
    // 診断 `ENOMOTO_MIP_NODECUT_STAT` ([`ExtLive`] を付けた求解): 下界が -inf になる列 (境界が無限で被約費用の符号が逆) を
    // 飛ばした値 (正しい下界ではない) を [`LB_RELAXED`] に残す (その列がなければ途中で止まっていた反復の見積もり用)
    let diag = EXT_LIVE_ON.with(|x| x.get());
    let mut bad = 0usize;
    for j in 0..std.n_total {
        let mut d = std.c[j];
        for &(i, a) in std.cols.col(j) {
            d -= a * y[i];
        }
        if d > 0.0 {
            if std.lb[j].is_finite() {
                lb += d * std.lb[j];
            } else if d > tiny {
                if !diag {
                    return f64::NEG_INFINITY;
                }
                bad += 1;
            }
        } else if d < 0.0 {
            if std.ub[j].is_finite() {
                lb += d * std.ub[j];
            } else if -d > tiny {
                if !diag {
                    return f64::NEG_INFINITY;
                }
                bad += 1;
            }
        }
    }
    if diag {
        LB_RELAXED.with(|x| x.set(Some((lb, bad))));
        if bad > 0 {
            return f64::NEG_INFINITY;
        }
    }
    lb
}

thread_local! {
    /// 診断 `ENOMOTO_MIP_DYNCOUNT=skip`: 直近の [`lower_bound_from_basis`] の BTRAN の ns
    static LB_BTRAN_NS: std::cell::Cell<u64> = const { std::cell::Cell::new(0) };
    /// 診断: 直近の [`lower_bound_from_basis`] の、-inf にする列を飛ばした値とその列の数。
    static LB_RELAXED: std::cell::Cell<Option<(f64, usize)>> = const { std::cell::Cell::new(None) };
}

/// 段階 A の終わりで打ち切るよう求められていれば、結果を置いて真を返す。
fn stop_after_stage_a(std: &StdForm, z1: f64, x1: Vec<f64>, basis: &[usize], lu: &sparse_lu::FtLu) -> bool {
    if !STOP_AFTER_STAGE_A.with(|f| f.get()) {
        return false;
    }
    let out = if z1 < -Z_SLOPE_TOL {
        StageA::NoFiniteOptimum { x1 }
    } else {
        let m = std.n_rows;
        let cb: Vec<f64> = basis.iter().map(|&j| std.c[j]).collect();
        let mut y = vec![0.0; m];
        let mut scratch = vec![0.0; m];
        lu.solve_transpose_into(&cb, &mut scratch, &mut y);
        StageA::DualFeasible { y }
    };
    STAGE_A_OUT.with(|o| *o.borrow_mut() = Some(out));
    true
}

/// 作業 #5 M3: 主ループで確定した 1 ピボットの記録(巻き戻し用、[`rollback_pivots`])。
#[derive(Clone, Copy, Debug)]
struct PivotRec {
    /// 基底位置。
    r: usize,
    /// 入った列。
    q: usize,
    /// 出た列。
    leaving: usize,
    /// `q` の入基前の非基底状態。
    old_status_q: NbStatus,
    /// この反復までに記録した BFRT フリップ数(`pivot_flips` の長さ)。
    flips_end: usize,
}

/// 作業 #5 M1': 比率テストの候補 `cands` から、`|alpha_j| <= thr * ‖a_j‖∞` の雑音ピボットを外す
/// (順序は保つ)。`thr = C eps sqrt(w_r)`。残る候補数を返す(`dry` なら数えるだけで書き換えない)。
/// `col_inf_norm` は空なら作る(`‖a_j‖∞`、全列)。主ループのコード量を増やさないよう別関数にしている。
#[inline(never)]
fn filter_noise_pivots(std: &StdForm, col_inf_norm: &mut Vec<f64>, cands: &mut [Cand], thr: f64, dry: bool) -> usize {
    if col_inf_norm.is_empty() {
        col_inf_norm.extend((0..std.n_total).map(|j| std.cols.col(j).iter().fold(0.0f64, |a, &(_, v)| a.max(v.abs()))));
    }
    let mut w = 0usize;
    for idx in 0..cands.len() {
        let c = cands[idx];
        if c.hat_alpha.abs() > thr * col_inf_norm[c.j] {
            if !dry {
                cands[w] = c;
            }
            w += 1;
        }
    }
    w
}

/// polish 用: `active_cost` と分解 `lu` から被約費用 `d` を作り直す(`polish_with_true_bounds` の初期化と同じ計算)。
#[inline(never)]
fn polish_fresh_d(std: &StdForm, lu: &sparse_lu::FtLu, basis: &[usize], active_cost: &[f64], scratch: &mut [f64], d: &mut [f64]) {
    let m = std.n_rows;
    let c_b: Vec<f64> = basis.iter().map(|&bv| active_cost[bv]).collect();
    let mut y = vec![0.0f64; m];
    lu.solve_transpose_into(&c_b, scratch, &mut y);
    for j in 0..std.n_total {
        let mut dj = active_cost[j];
        for &(i, v) in std.cols.col(j) {
            dj -= v * y[i];
        }
        d[j] = dj;
    }
}

/// 作業 #5 M2: 行 `r` の BTRAN `rho = B^-T e_r` を Farkas の証明として、`A x = b`・`bound(j)` の
/// 境界で実行不能であることを確かめる(主ループの `Eligible = ∅`/BFRT 使い切り、polish の実行不能判定の直前)。
/// `g = rho^T A` と `t = rho^T b` について、境界上の `g^T x` の範囲 `[lo, hi]` が `t` を
/// 丸め誤差の見積もり(`100 eps` × 各項の大きさの和 + `1e-9 max(1, |t|)` + 0 とみなして捨てた項)を超えて外れていれば証明済み。基底列(`r` 以外)の `g_j` は
/// 理論上 0 で、`|g_j| <= 1e-9 max(Σ_i |rho_i a_ij|, ‖rho‖∞ ‖a_j‖∞)`(後退安定な LU の残差の水準)なら 0 とみなし、
/// 非基底列は比率テストと同じく `|g_j| <= TOL` を 0 とみなす。
/// LU が不安定(pilot87 を閾値 1e-3 で解くとき)や `x_B` が壊れているときの誤った `Infeasible` を防ぐ。
/// `rho` の要素がどれも 1 より小さい行 (係数の大きい行) では、絶対の `TOL` で証明の行・列が全部落ちて何も言えない。そのときは 0 とみなす線を
/// `rho` の大きさに合わせてもう一度だけ確かめる
#[inline(never)]
fn infeasibility_certified(std: &StdForm, basis_pos: &[Option<usize>], nb_status: &[Option<NbStatus>], rho: &[f64], r: usize, bound: impl Fn(usize) -> (f64, f64)) -> bool {
    if infeasibility_certified_tol(std, basis_pos, nb_status, rho, r, &bound, TOL) {
        return true;
    }
    let rho_max = rho.iter().fold(0.0f64, |a, v| a.max(v.abs()));
    rho_max <= TOL && rho_max > 0.0 && infeasibility_certified_tol(std, basis_pos, nb_status, rho, r, &bound, TOL * rho_max)
}

#[inline(never)]
fn infeasibility_certified_tol(std: &StdForm, basis_pos: &[Option<usize>], nb_status: &[Option<NbStatus>], rho: &[f64], r: usize, bound: &dyn Fn(usize) -> (f64, f64), zero_tol: f64) -> bool {
    let m = std.n_rows;
    let n = std.n_total;
    let mut g = vec![0.0f64; n];
    let mut g_abs = vec![0.0f64; n];
    let mut t = 0.0f64;
    // `Σ_i |rho_i b_i|`(`t` の丸め誤差の尺度)。
    let mut scale = 0.0f64;
    // 右辺の誤差の分 ([`StdForm::b_tol`]。作り手が渡したときだけ)
    let mut rhs_err = 0.0f64;
    for i in 0..m {
        let ri = rho[i];
        // PRICE と同じく `|rho_i| <= TOL` の行は使わない(証明に使う `y` を `rho` から作り直すだけなので、
        // `g` と `t` を同じ `y` から計算する限り証明としての正しさは変わらない)。
        if ri.abs() <= zero_tol {
            continue;
        }
        t += ri * std.b[i];
        scale += (ri * std.b[i]).abs();
        rhs_err += ri.abs() * std.b_tol.get(i).copied().unwrap_or(0.0);
        for &(j, v) in std.rows.row(i) {
            g[j] += ri * v;
            g_abs[j] += (ri * v).abs();
        }
    }
    let rho_max = rho.iter().fold(0.0f64, |a, &v| a.max(v.abs()));
    let debug = env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some();
    // `g^T x` の範囲 `[lo, hi]` と、それぞれの丸め誤差の見積もり(`err_lo`/`err_hi`): 計算した項の大きさの和の
    // `100 eps` 倍(`g_j` 自体の誤差 `eps Σ_i |rho_i a_ij|` を含む)と、0 とみなして捨てた項の有限な大きさ。
    let (mut lo, mut hi) = (0.0f64, 0.0f64);
    let (mut err_lo, mut err_hi) = (scale, scale);
    let mut drop_err = 0.0f64;
    // 診断: 各側に無限の寄与をした列の数 (基底 / 非基底) と先頭の例。
    let (mut inf_lo, mut inf_hi) = ([0usize; 2], [0usize; 2]);
    let mut examples: Vec<(usize, f64, f64, f64, Option<NbStatus>, f64)> = Vec::new();
    for j in 0..n {
        let mut gj = g[j];
        if gj == 0.0 {
            continue;
        }
        let (l, u) = bound(j);
        let dropped = if let Some(p) = basis_pos[j] {
            // 基底列(`r` 以外): 後退安定な LU の残差の水準なら 0 とみなす。
            let a_max = std.cols.col(j).iter().fold(0.0f64, |a, &(_, v)| a.max(v.abs()));
            p != r && gj.abs() <= 1e-9 * g_abs[j].max(rho_max * a_max)
        } else {
            // 非基底列: 比率テスト(`chuzc1_filter`)と同じく `|alpha_j| <= TOL` は 0 とみなす(M1' の雑音判定は
            // `rho` の誤差についての判定で、この `y` による証明の正しさとは関係しないので使わない)。
            gj.abs() <= zero_tol
        };
        if dropped {
            let (ea, eb) = ((gj * l).abs(), (gj * u).abs());
            let e = if ea.is_finite() && eb.is_finite() { ea.max(eb) } else if ea.is_finite() { ea } else if eb.is_finite() { eb } else { 0.0 };
            drop_err += e;
            gj = 0.0;
        }
        if gj == 0.0 {
            continue;
        }
        let (a, b) = if gj > 0.0 { (gj * l, gj * u) } else { (gj * u, gj * l) };
        lo += a;
        hi += b;
        let basic = basis_pos[j].is_some() as usize;
        if a.is_finite() {
            err_lo += g_abs[j] / gj.abs() * a.abs();
        } else {
            inf_lo[basic] += 1;
        }
        if b.is_finite() {
            err_hi += g_abs[j] / gj.abs() * b.abs();
        } else {
            inf_hi[basic] += 1;
        }
        if debug && !a.is_finite() && examples.len() < 4 {
            examples.push((j, gj, l, u, nb_status[j], g_abs[j]));
        }
    }
    // 右辺の誤差の分は、前処理の代入を経た行では丸めの単位よりずっと大きいことがある (widecoef_20261224 の WIDE_EQ=all 種 1668: 元の量に
    // 対し相対 1e-9 強の余裕で偽の実行不能)
    let base_tol = (1e-9 * t.abs().max(1.0)).max(rhs_err) + drop_err;
    let margin_lo = base_tol + 100.0 * f64::EPSILON * err_lo;
    let margin_hi = base_tol + 100.0 * f64::EPSILON * err_hi;
    let ok = t > hi + margin_hi || t < lo - margin_lo;
    CERT_IN_NOISE.with(|c| c.set(!ok && (t > hi || t < lo)));
    if debug {
        eprintln!(
            "DEBUG_EXT: infeasibility certificate r={r} t={t:.6e} range=[{lo:.6e}, {hi:.6e}] margin=({margin_lo:.3e}, {margin_hi:.3e}) inf_lo(nb,basic)={inf_lo:?} inf_hi(nb,basic)={inf_hi:?} lo_examples={examples:?} certified={ok}"
        );
    }
    ok
}

/// 根の LP の最後の手 ([`RowNoise`]) 用: 行 `r` の基底変数の値 `x_B[r] = rho^T b - Σ_N (rho^T a_j) x_j` の丸め誤差の見積もり
/// (足し合わせる項の大きさの和の `100 eps` 倍と、前処理で生じた右辺の誤差 `b_tol` の分。[`infeasibility_certified`] の余裕と同じ数え方で、相対 1e-9 の分は足さない)。
/// 逸脱がこれ以下なら、その行の実行可能・不能はこの基底では決められない。`x(j)` は非基底列の値。
#[inline(never)]
fn row_value_noise(std: &StdForm, basis_pos: &[Option<usize>], rho: &[f64], x: impl Fn(usize) -> f64) -> f64 {
    let mut g_abs = vec![0.0f64; std.n_total];
    let (mut err, mut rhs_err) = (0.0f64, 0.0f64);
    for i in 0..std.n_rows {
        let ri = rho[i];
        if ri == 0.0 {
            continue;
        }
        err += (ri * std.b[i]).abs();
        rhs_err += ri.abs() * std.b_tol.get(i).copied().unwrap_or(0.0);
        for &(j, v) in std.rows.row(i) {
            g_abs[j] += (ri * v).abs();
        }
    }
    for j in 0..std.n_total {
        if g_abs[j] != 0.0 && basis_pos[j].is_none() {
            err += g_abs[j] * x(j).abs();
        }
    }
    100.0 * f64::EPSILON * err + rhs_err
}

/// 生きているあいだ、このスレッドの双対単体法は、選んだ行の逸脱が丸め誤差の見積もり ([`row_value_noise`]、実行不能の証明では
/// その余裕) 以下なら、その行を実行可能とみなす。ほかの方法で解けなかった根の LP の最後の手
/// ([`super::mip_lp::TwoStageLp::solve_noise_rescue`]) だけが使う (analysis/lpperiter_20261225/README.md 5 節)。
pub(crate) struct RowNoise(bool);
impl RowNoise {
    pub(crate) fn on() -> Self {
        RowNoise(ROW_NOISE.with(|c| c.replace(true)))
    }
}
impl Drop for RowNoise {
    fn drop(&mut self) {
        ROW_NOISE.with(|c| c.set(self.0));
    }
}

/// [`infeasibility_certified`] 用: `M`-アフィン境界を実数に写す(傾きが非 0 なら傾きの符号の無限、無ければ `∓inf`)。
fn affine_bound_value(b: Option<Affine1>, missing: f64) -> f64 {
    match b {
        Some(a) if a.slope == 0.0 => a.base,
        Some(a) => a.slope.signum() * f64::INFINITY,
        None => missing,
    }
}

/// 作業 #5 M3: 比率テストの候補から、行 `r` について禁止された列(`bans` の `(r, q)`)を外す(順序は保つ)。
#[inline(never)]
fn filter_banned_pivots(r: usize, bans: &[(usize, usize)], cands: &mut [Cand]) -> usize {
    let mut w = 0usize;
    for idx in 0..cands.len() {
        let c = cands[idx];
        if !bans.contains(&(r, c.j)) {
            cands[w] = c;
            w += 1;
        }
    }
    w
}

/// 作業 #8 対処 3 (費用シフト): 非基底列 (固定列・`Zero` を除く) のうち、被約費用が双対実行可能側に摂動の大きさ
/// `s_j = (1 + r_j)(|c_j| + 1) base` 未満しか離れていない列の費用 `active_cost[j]` と `d[j]` を `s_j` だけ双対実行可能側へ
/// ずらす (`Lower` は `+`、`Upper` は `-`)。厳密な退化ピボットが続いたときだけ呼ぶ。ずらした列数を返す。
#[inline(never)]
fn shift_degenerate_costs(std: &StdForm, nb_status: &[Option<NbStatus>], base: f64, active_cost: &mut [f64], d: &mut [f64]) -> usize {
    let mut n_shifted = 0usize;
    for j in 0..std.n_total {
        let sign = match nb_status[j] {
            Some(NbStatus::Lower) => 1.0,
            Some(NbStatus::Upper) => -1.0,
            Some(NbStatus::Zero) | None => continue,
        };
        if std.lb[j] == std.ub[j] {
            continue;
        }
        let s = (1.0 + std.col_random(j)) * (std.c[j].abs() + 1.0) * base;
        if sign * d[j] < s {
            active_cost[j] += sign * s;
            d[j] += sign * s;
            n_shifted += 1;
        }
    }
    n_shifted
}

/// 作業 #8 対処 6 の主ループ側 (異常時だけ働くので主ループのコード量を増やさないよう別関数): ずれを診断に記録し、
/// 最初の求解 (`!safe_pivot`) で `tol` を超えたら解き直しを要求して真を返す。
#[inline(never)]
#[allow(clippy::too_many_arguments)]
/// 仕上げの主単体法 ([`super::run_phase2_incremental`]) が数値的に破綻して打ち切ったことを記録する
/// ([`solve_slope_intercept_dual`] が同じ基底から安全モードで解き直す)。
/// [`mark_restart_bailout`] の印を読んで消す (主単体法の試作 `ENOMOTO_LP_PRIMAL` が、第 2 段の関数の破綻検出の打ち切りを見分けるのに使う)
pub(crate) fn take_restart_bailout() -> bool {
    RESTART_BAILOUT.with(|f| f.replace(false))
}

pub(crate) fn mark_restart_bailout() {
    RESTART_BAILOUT.with(|f| f.set(true));
}

fn xb_consistency_bailout(rho: &[f64], rows: Option<&[u32]>, rhs: &[f64], x_r: f64, tol: f64, safe_pivot: bool, debug: bool, iter: usize, r: usize, diag: &mut (f64, usize)) -> bool {
    let rel = xb_row_mismatch(rho, rows, rhs, x_r);
    if rel > diag.0 {
        *diag = (rel, iter);
    }
    if tol > 0.0 && rel > tol && !safe_pivot {
        RESTART_BAILOUT.with(|f| f.set(true));
        if debug {
            eprintln!("DEBUG_EXT_BAILOUT: x_B[{r}] inconsistent with rho^T(b - N x_N) (rel {rel:.3e}) at iter={iter} -> restart with re-perturbed costs");
        }
        return true;
    }
    false
}

/// 作業 #8 対処 6: `x_r`(FTRAN による `x_B[r]`)と `rho^T rhs`(`rho = B^-T e_r`、`rhs = b - N x_N`)のずれを、
/// 内積の項の大きさの和 `max(1, Σ |rho_i rhs_i|)` に対する比で返す。`rows` は `rho` の非ゼロ行の一覧 (PRICE の `rho_rows`、
/// `|rho_i| > TOL` の行) で、あればそれだけを走査する (大きな問題で再分解ごとの `O(m)` を避ける)。
#[inline(never)]
fn xb_row_mismatch(rho: &[f64], rows: Option<&[u32]>, rhs: &[f64], x_r: f64) -> f64 {
    let (mut t, mut scale) = (0.0f64, 0.0f64);
    let mut add = |i: usize| {
        let a = rho[i];
        if a != 0.0 {
            t += a * rhs[i];
            scale += (a * rhs[i]).abs();
        }
    };
    match rows {
        Some(rows) => rows.iter().for_each(|&i| add(i as usize)),
        None => (0..rho.len()).for_each(add),
    }
    (x_r - t).abs() / scale.max(1.0)
}

/// 作業 #5 M3: 再分解が特異(`refactorize` が `None`)だったとき、直近の成功した再分解以降に確定したピボット
/// (`log`)と BFRT フリップ(`flips`)を巻き戻して前の基底に戻し、分解し直す(主ループと polish で共有)。
/// (1) 最後の 1 ピボット(と後続のフリップ)だけを戻して試し、(2) まだ特異なら LU のピボット閾値を 1 段上げて
/// 同じ基底で試し(分解が不安定だった場合)、(3) それでもだめなら記録全体を戻す(記録の起点の基底は分解に
/// 成功している)、(4) 最後に前の分解のピボット順を使わずに分解し直す。1 ピボットを戻すたびに `on_undo` を呼ぶ(主ループの PRICE 行列の分割・`row_bounds` の復元用)。
/// `x_B`・`d`・実行不能行の集合は呼び出し側が再同期する(DSE 重みは戻さない)。成功すれば新しい分解と、
/// 以後禁止すべき `(r, q)` の一覧(戻したピボット、新しい順)を返す。記録が無いか戻しても特異なら `None`。
#[inline(never)]
#[allow(clippy::too_many_arguments)]
fn rollback_core(
    std: &StdForm,
    basis: &mut [usize],
    basis_pos: &mut [Option<usize>],
    nb_status: &mut [Option<NbStatus>],
    log: &mut Vec<PivotRec>,
    flips: &mut Vec<usize>,
    prev: &sparse_lu::FtLu,
    on_undo: &mut dyn FnMut(&PivotRec, &mut [Option<NbStatus>]),
) -> Option<(sparse_lu::FtLu, Vec<(usize, usize)>)> {
    let last = *log.last()?;
    let debug = env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some();
    // 戻したピボットの `(r, q)`(新しい順)。
    let mut undone: Vec<(usize, usize)> = Vec::new();
    // フリップを `keep` 個まで戻す(新しい順)。
    let undo_flips = |flips: &mut Vec<usize>, nb_status: &mut [Option<NbStatus>], keep: usize| {
        while flips.len() > keep {
            let j = flips.pop().unwrap();
            nb_status[j] = match nb_status[j] {
                Some(NbStatus::Lower) => Some(NbStatus::Upper),
                Some(NbStatus::Upper) => Some(NbStatus::Lower),
                s => s,
            };
        }
    };
    let mut n_undone = 0usize;
    for stage in 0..4 {
        if stage == 1 {
            // (2) 閾値を上げて同じ基底を分解し直す。上限なら省く。
            if !sparse_lu::escalate_pivot_threshold() {
                continue;
            }
        } else if stage == 3 {
            // (4) 記録の起点の基底を、前の分解のピボット順を使わずに分解し直す(数値的に特異に近い基底では
            // ピボット順で成否が分かれる)。
        } else {
            // (1) 最後の 1 ピボット、(3) 全体を戻す。
            let stop = if stage == 0 { log.len().saturating_sub(1) } else { 0 };
            if stage == 2 && log.is_empty() {
                // (1) で全部戻した(記録が 1 件だった)。(4) へ。
                continue;
            }
            while log.len() > stop {
                let rec = log.pop().unwrap();
                undo_flips(flips, nb_status, rec.flips_end);
                // 基底交換を戻す: `leaving` が位置 `r` に戻り、`q` は元の非基底状態へ。
                debug_assert_eq!(basis[rec.r], rec.q);
                basis[rec.r] = rec.leaving;
                basis_pos[rec.leaving] = Some(rec.r);
                nb_status[rec.leaving] = None;
                basis_pos[rec.q] = None;
                nb_status[rec.q] = Some(rec.old_status_q);
                on_undo(&rec, nb_status);
                undone.push((rec.r, rec.q));
                n_undone += 1;
            }
            if log.is_empty() {
                undo_flips(flips, nb_status, 0);
            }
        }
        let lu = refactorize(std, basis_pos, if stage == 3 { None } else { Some(prev) });
        if debug {
            eprintln!(
                "DEBUG_EXT: rollback stage={stage} undone={n_undone} threshold={:.3e} (last r={} q={}) refactor_ok={}",
                sparse_lu::pivot_threshold(),
                last.r,
                last.q,
                lu.is_some()
            );
        }
        if let Some(lu) = lu {
            // 禁止する `(r, q)`: (1)(2) で済めば最後の 1 ピボット、(3)(4) まで戻したなら戻した全ピボット
            // (最後の 1 つを戻しても特異だったので、原因はそれより前のピボットにある)。
            if stage <= 1 {
                undone.truncate(1);
            }
            return Some((lu, undone));
        }
    }
    None
}

/// 主ループ用の [`rollback_core`]: PRICE 行列の分割(非基底部/基底部)と `row_bounds`、`n_zero_nonbasic` も戻す。
#[inline(never)]
#[allow(clippy::too_many_arguments)]
fn rollback_pivots(
    std: &StdForm,
    cache: &ColCache,
    noise_feasible: &[bool],
    basis: &mut [usize],
    basis_pos: &mut [Option<usize>],
    nb_status: &mut [Option<NbStatus>],
    row_bounds: &mut RowBounds,
    log: &mut Vec<PivotRec>,
    flips: &mut Vec<usize>,
    price_nonbasic_only: bool,
    price_col: &mut [u32],
    price_val: &mut [f64],
    col_entry_of_price: &mut [u32],
    price_pos_of_col_entry: &mut [u32],
    price_nb_end: &mut [usize],
    price_in_nb: &mut [bool],
    col_entry_start: &[usize],
    price_start: &[usize],
    n_zero_nonbasic: &mut usize,
    prev: &sparse_lu::FtLu,
) -> Option<(sparse_lu::FtLu, Vec<(usize, usize)>)> {
    // PRICE 行列の 2 要素を入れ替える(主ループの `swap_entries` と同じ)。
    fn swap_entries(col: &mut [u32], val: &mut [f64], entry_of_price: &mut [u32], price_pos_of_col_entry: &mut [u32], a: usize, b: usize) {
        col.swap(a, b);
        val.swap(a, b);
        entry_of_price.swap(a, b);
        price_pos_of_col_entry[entry_of_price[a] as usize] = a as u32;
        price_pos_of_col_entry[entry_of_price[b] as usize] = b as u32;
    }
    let mut on_undo = |rec: &PivotRec, _nb: &mut [Option<NbStatus>]| {
        if rec.old_status_q == NbStatus::Zero {
            *n_zero_nonbasic += 1;
        }
        row_bounds.assign(rec.r, rec.leaving, cache, noise_feasible);
        if price_nonbasic_only {
            // 確定時と逆順: `leaving` を非基底部から基底部へ、`q` を基底部から非基底部へ。
            price_in_nb[rec.leaving] = false;
            price_in_nb[rec.q] = true;
            if std.lb[rec.leaving] != std.ub[rec.leaving] {
                for (k, &(i, _)) in std.cols.col(rec.leaving).iter().enumerate() {
                    let last_nb = price_nb_end[i] - 1;
                    let pos = price_pos_of_col_entry[col_entry_start[rec.leaving] + k] as usize;
                    debug_assert!(pos >= price_start[i] && pos <= last_nb);
                    swap_entries(price_col, price_val, col_entry_of_price, price_pos_of_col_entry, pos, last_nb);
                    price_nb_end[i] = last_nb;
                }
            }
            for (k, &(i, _)) in std.cols.col(rec.q).iter().enumerate() {
                let first = price_nb_end[i];
                let pos = price_pos_of_col_entry[col_entry_start[rec.q] + k] as usize;
                debug_assert!(pos >= first && pos < price_start[i + 1]);
                swap_entries(price_col, price_val, col_entry_of_price, price_pos_of_col_entry, pos, first);
                price_nb_end[i] = first + 1;
            }
        }
    };
    rollback_core(std, basis, basis_pos, nb_status, log, flips, prev, &mut on_undo)
}

/// `‖A_B x_B - rhs‖`(真の基底行列 `std.cols` の基底列と、解いた `x_b` による残差)。
/// `x_b` は基底位置順(変数順ではない)。FT 更新が受理され続けても LU の解が真の基底行列から
/// ずれていくドリフトを検出するのに使う(`polish_with_true_bounds` の残差トリガ)。
fn residual_norm(std: &StdForm, basis_pos: &[Option<usize>], x_b: &[f64], rhs: &[f64]) -> f64 {
    // `A_B x_B` を基底列ごとに累積する(`nnz(A_B)` の手間、`O(m)` のバッファ 1 本)。
    // `j` の昇順なので各行の加算順(したがって丸め)は行駆動と同一。
    let mut val = vec![0.0; std.n_rows];
    for j in 0..std.n_total {
        if let Some(pos) = basis_pos[j] {
            sparse_axpy_dense(x_b[pos], std.cols.col(j), &mut val);
        }
    }
    let mut resid_sq = 0.0f64;
    for i in 0..std.n_rows {
        let r = val[i] - rhs[i];
        resid_sq += r * r;
    }
    resid_sq.sqrt()
}

/// 策7 の chuzr 遅延最大ヒープの要素 (行 `row` の版 `ver` 時点のスコア)。順序は `Score2::cmp_lex`
/// (許容誤差 `LEX_REL_TOL`)、同点は行番号の小さい方が上。
/// 許容誤差は推移的でないのでヒープの根は近似的な最良だが、`BinaryHeap` は順序の矛盾で panic しない。
#[derive(Clone, Copy)]
struct ChuzrEntry {
    /// スコア。
    score: Score2,
    /// 行。
    row: u32,
    /// 積んだ時点の行の版番号 (`chuzr_ver[row]` と違えば古い)。
    ver: u32,
}

impl PartialEq for ChuzrEntry {
    fn eq(&self, other: &Self) -> bool {
        self.cmp(other) == std::cmp::Ordering::Equal
    }
}

impl Eq for ChuzrEntry {}

impl PartialOrd for ChuzrEntry {
    fn partial_cmp(&self, other: &Self) -> Option<std::cmp::Ordering> {
        Some(self.cmp(other))
    }
}

impl Ord for ChuzrEntry {
    fn cmp(&self, other: &Self) -> std::cmp::Ordering {
        self.score.cmp_lex(&other.score, LEX_REL_TOL).then_with(|| other.row.cmp(&self.row))
    }
}

/// [`residual_norm`] の 2 チャネル版: `x_B(M)` のドリフト検査用に、
/// `(‖A_B x_b_base - rhs_base‖, ‖A_B x_b_slope - rhs_slope‖)` を返す。基底列だけを
/// 1 回走査する(`nnz(A_B)` の手間)。`basis` は基底位置 → 変数番号。
/// `scratch_base`/`scratch_slope` は呼び出し側の長さ `m` の作業領域で、入口で全 0 であること。
/// 残差を集める最後の走査で 0 に戻して返す (入口の `fill` を省く。策9)。[`residual_scale_affine`]・
/// [`residual_norm_slope`] も同じ約束。
fn residual_norm_affine(
    std: &StdForm,
    basis: &[usize],
    x_b_base: &[f64],
    x_b_slope: &[f64],
    rhs_base: &[f64],
    rhs_slope: &[f64],
    scratch_base: &mut [f64],
    scratch_slope: &mut [f64],
) -> (f64, f64) {
    debug_assert!(scratch_base.iter().all(|&v| v == 0.0));
    crate::ticks::lp_touch(crate::ticks::LT_CHK, std.n_rows + basis.iter().map(|&j| std.cols.col(j).len()).sum::<usize>());
    // `rhs_slope` が空なのは `delta = 0` の合図で、そのとき `x_b_slope` も正確に 0 なので、
    // 傾きチャネルの残差は正確に `0.0`。計算せずに直接返す(全経路の値とビット同一)。
    if rhs_slope.is_empty() {
        let mut resid_base_sq = 0.0f64;
        for (pos, &j) in basis.iter().enumerate() {
            let b = x_b_base[pos];
            for &(i, v) in std.cols.col(j) {
                scratch_base[i] += v * b;
            }
        }
        for i in 0..std.n_rows {
            let rb = scratch_base[i] - rhs_base[i];
            scratch_base[i] = 0.0;
            resid_base_sq += rb * rb;
        }
        return (resid_base_sq.sqrt(), 0.0);
    }
    debug_assert!(scratch_slope.iter().all(|&v| v == 0.0));
    for (pos, &j) in basis.iter().enumerate() {
        let (b, s) = (x_b_base[pos], x_b_slope[pos]);
        if s == 0.0 {
            // `compute_rhs_affine` の傾き省略と同じ理由で正確な no-op: `+0.0` から始めた和は
            // `-0.0` にならないので、`v * 0.0 = ±0.0` を足しても何も変わらない。
            for &(i, v) in std.cols.col(j) {
                scratch_base[i] += v * b;
            }
            continue;
        }
        for &(i, v) in std.cols.col(j) {
            scratch_base[i] += v * b;
            scratch_slope[i] += v * s;
        }
    }
    let mut resid_base_sq = 0.0f64;
    let mut resid_slope_sq = 0.0f64;
    for i in 0..std.n_rows {
        let rb = scratch_base[i] - rhs_base[i];
        let rs = scratch_slope[i] - rhs_slope[i];
        scratch_base[i] = 0.0;
        scratch_slope[i] = 0.0;
        resid_base_sq += rb * rb;
        resid_slope_sq += rs * rs;
    }
    (resid_base_sq.sqrt(), resid_slope_sq.sqrt())
}

/// [`residual_norm_affine`] の残差の丸め誤差の尺度 `(‖|A_B||x_b_base| + |rhs_base|‖, 傾きチャネルの同じ量)`。
/// `A_B x_B` を浮動小数点で計算するだけで、残差には `ε × この量` 程度の誤差が乗る。
/// 引数と空の `rhs_slope`(`delta = 0`)の扱いは [`residual_norm_affine`] と同じ。
#[allow(clippy::too_many_arguments)]
fn residual_scale_affine(
    std: &StdForm,
    basis: &[usize],
    x_b_base: &[f64],
    x_b_slope: &[f64],
    rhs_base: &[f64],
    rhs_slope: &[f64],
    scratch_base: &mut [f64],
    scratch_slope: &mut [f64],
) -> (f64, f64) {
    let slope = !rhs_slope.is_empty();
    debug_assert!(scratch_base.iter().all(|&v| v == 0.0) && (!slope || scratch_slope.iter().all(|&v| v == 0.0)));
    for (pos, &j) in basis.iter().enumerate() {
        let (b, s) = (x_b_base[pos].abs(), if slope { x_b_slope[pos].abs() } else { 0.0 });
        for &(i, v) in std.cols.col(j) {
            scratch_base[i] += v.abs() * b;
            if slope {
                scratch_slope[i] += v.abs() * s;
            }
        }
    }
    let mut base_sq = 0.0f64;
    let mut slope_sq = 0.0f64;
    for i in 0..std.n_rows {
        let sb = scratch_base[i] + rhs_base.get(i).map_or(0.0, |r| r.abs());
        scratch_base[i] = 0.0;
        base_sq += sb * sb;
        if slope {
            let ss = scratch_slope[i] + rhs_slope[i].abs();
            scratch_slope[i] = 0.0;
            slope_sq += ss * ss;
        }
    }
    (base_sq.sqrt(), slope_sq.sqrt())
}

/// `B x_B(M) = base + slope*M` の右辺(論文の補題 6.1 の `b - N x_N` を `M` に依存しない部分と
/// `M` の係数に分けたもの)を `(rhs_base, rhs_slope)` で返す。全非基底列を走査する `O(nnz(A))`。
/// 主ループは `x_B(M)` を増分維持するので、これは周期的なドリフト検査/再同期でだけ呼ぶ。
///
/// 返す `rhs_slope` は、人工 `M` 境界にある非基底列が 1 本も無い(`delta = 0`、論文の注意 6.11 の
/// 吸収状態 `x_N^1 = 0`)ときに限り**空**になる(長さ `m` の 0 を確保しない)。これが各利用者
/// ([`resolve_x_b_into`]・[`residual_norm_affine`]・`solve_x_b`)への「`M` 係数はもう無い」
/// という 1 語の合図になる。非基底列の値が得られなければ `None`。
fn compute_rhs_affine(std: &StdForm, cache: &ColCache, nb_status: &[Option<NbStatus>]) -> Option<(Vec<f64>, Vec<f64>)> {
    crate::ticks::lp_touch(crate::ticks::LT_CHK, std.n_total + std.cols.nnz());
    let m = std.n_rows;
    let mut rhs_base = std.b.clone();
    let mut rhs_slope: Vec<f64> = Vec::new();
    for j in 0..std.n_total {
        let Some(status) = nb_status[j] else { continue };
        let val = nb_value_affine(cache, status, j)?;
        if val.base == 0.0 && val.slope == 0.0 {
            continue;
        }
        if val.slope == 0.0 {
            // 有限側の列(大多数): 傾きチャネルへの寄与 `v * 0.0 = ±0.0` の減算は正確な no-op
            // (`+0.0` から始めた差分は丸めで `-0.0` にならない)なので省略してもビット同一。
            for &(i, v) in std.cols.col(j) {
                rhs_base[i] -= v * val.base;
            }
            continue;
        }
        // 傾きの寄与が初めて現れたときだけ傾きチャネルを確保する。
        if rhs_slope.is_empty() {
            rhs_slope = vec![0.0; m];
        }
        for &(i, v) in std.cols.col(j) {
            rhs_base[i] -= v * val.base;
            rhs_slope[i] -= v * val.slope;
        }
    }
    Some((rhs_base, rhs_slope))
}

/// [`compute_rhs_affine`] の出力に対する 2 回の FTRAN(`x_b_base = B^-1 rhs_base`、
/// `x_b_slope = B^-1 rhs_slope`)。論文の注意 6.11(`x_N^1 = 0` 以降は逸脱量が `M` に依存しない)を傾きチャネルに
/// 適用する: `rhs_slope` が空(`delta = 0`)なら `B^-1 rhs_slope` は恒等的に `±0.0` で、
/// `snap_slopes` 後は `fill(0.0)` とビット同一なので、求解を省いて合成クロックの tick だけを
/// 再現する([`sparse_lu::FtLu::add_zero_rhs_solve_ticks`]。CLOCK トリガとピボット経路は不変)。
/// この条件は再同期ごとに `nb_status` から判定し直す(ラッチではない)ので、`M` 境界が
/// 再び現れても求解が自動で再開される。`scratch` は長さ `m` の作業領域。
fn resolve_x_b_into(lu: &sparse_lu::FtLu, rhs_base: &[f64], rhs_slope: &[f64], scratch: &mut [f64], x_b_base: &mut [f64], x_b_slope: &mut [f64]) {
    lu.solve_into(rhs_base, scratch, x_b_base);
    if rhs_slope.is_empty() {
        lu.add_zero_rhs_solve_ticks(false);
        x_b_slope.fill(0.0);
    } else {
        lu.solve_into(rhs_slope, scratch, x_b_slope);
        snap_slopes(x_b_slope);
    }
}

/// 主ループが現在解いている問題(論文 7 節、Algorithm 1)。
/// `A` と `B` は 3 段階アルゴリズムの最初の 2 段階で、3 段階目(cleanup 補題の主押し出し)は
/// [`finish`]。
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum Phase {
    /// 旧来の単一ループ形式: `M`-アフィン量を常に `(slope, base)` の組で比較する
    /// (`ENOMOTO_LEX_EXTENDED=1`、A/B 比較用のみ)。
    Lex,
    /// 段階 A、傾き問題(論文の式 (7)): 境界 `l^1, u^1` だけに対して `x^1` のみを維持する
    /// ([`ColCache::slope_problem`])。切片 `x^0` は段階 B への移行時に一度解くまで計算しない。
    A,
    /// 段階 B、切片問題(論文の式 (8)): `x^1` は固定(論文の命題 7.2 (ii))で、境界
    /// `l^B, u^B`([`ColCache::intercept_problem`])に対する通常の実数値双対単体法。
    B,
}

/// [`compute_rhs_affine`] の傾きチャネルだけ: 段階 A の右辺 `0 - N x_N^1`(論文の式 (7) の右辺は 0)。
/// 空なら恒等的に 0 という同じ約束に従う。
fn compute_rhs_slope_only(std: &StdForm, cache: &ColCache, nb_status: &[Option<NbStatus>]) -> Option<Vec<f64>> {
    let mut rhs_slope: Vec<f64> = Vec::new();
    for j in 0..std.n_total {
        let Some(status) = nb_status[j] else { continue };
        let val = nb_value_affine(cache, status, j)?;
        if val.slope == 0.0 {
            continue;
        }
        if rhs_slope.is_empty() {
            rhs_slope = vec![0.0; std.n_rows];
        }
        for &(i, v) in std.cols.col(j) {
            rhs_slope[i] -= v * val.slope;
        }
    }
    Some(rhs_slope)
}

/// 段階 A 用の [`resolve_x_b_into`]: 傾きチャネルだけを解き、`x_b_base` は段階 A の値である
/// 正確な 0 にする(FTRAN しない)。
fn resolve_x_b_slope_only(lu: &sparse_lu::FtLu, rhs_slope: &[f64], scratch: &mut [f64], x_b_base: &mut [f64], x_b_slope: &mut [f64]) {
    x_b_base.fill(0.0);
    if rhs_slope.is_empty() {
        lu.add_zero_rhs_solve_ticks(false);
        x_b_slope.fill(0.0);
    } else {
        lu.solve_into(rhs_slope, scratch, x_b_slope);
        snap_slopes(x_b_slope);
    }
}

/// 現在の段階について `nb_status` から `x_B(M)` を完全に再同期する: 新しい右辺の組
/// (ドリフト検査の `rhs_inc_*` の基準)を返し、`x_b_base`/`x_b_slope` に解を書く。
/// 段階 A は傾きチャネルだけを解き、基底側は全 0 を返す。段階 B の境界は傾きを持たないので
/// 傾きチャネルは空で返り、[`resolve_x_b_into`] 自身が求解を省く。`scratch` は作業領域。
/// `measure_drift` が真なら、段階 B で上書き前の `x_B` との相対的なずれを測って行の実行不能判定の
/// 許容誤差を広げる ([`set_row_primal_error`])。
#[allow(clippy::too_many_arguments)]
fn resync_x_b(
    std: &StdForm,
    cache: &ColCache,
    nb_status: &[Option<NbStatus>],
    lu: &sparse_lu::FtLu,
    phase: Phase,
    measure_drift: bool,
    scratch: &mut [f64],
    x_b_base: &mut [f64],
    x_b_slope: &mut [f64],
) -> Option<(Vec<f64>, Vec<f64>)> {
    if phase == Phase::A {
        let rhs_slope = compute_rhs_slope_only(std, cache, nb_status)?;
        resolve_x_b_slope_only(lu, &rhs_slope, scratch, x_b_base, x_b_slope);
        Some((vec![0.0; std.n_rows], rhs_slope))
    } else {
        let (rhs_base, rhs_slope) = compute_rhs_affine(std, cache, nb_status)?;
        let measure = measure_drift && row_err_mult() > 0.0;
        if measure {
            XB_PREV.with(|p| {
                let mut p = p.borrow_mut();
                p.clear();
                p.extend_from_slice(x_b_base);
            });
        }
        resolve_x_b_into(lu, &rhs_base, &rhs_slope, scratch, x_b_base, x_b_slope);
        if measure {
            let drift = XB_PREV.with(|p| p.borrow().iter().zip(x_b_base.iter()).map(|(o, n)| (o - n).abs() / n.abs().max(1.0)).fold(0.0f64, f64::max));
            if env_str!("ENOMOTO_DEBUG_ROW_ERR").is_some() {
                eprintln!("DEBUG_ROW_ERR: drift={drift:.3e} tol_before={:.3e}", row_infeas_tol());
            }
            set_row_primal_error(drift);
        }
        Some((rhs_base, rhs_slope))
    }
}

/// [`residual_norm_affine`] の傾きチャネルだけ(段階 A のドリフト検査用。空の `rhs_slope` は恒等的に 0)。
fn residual_norm_slope(std: &StdForm, basis: &[usize], x_b_slope: &[f64], rhs_slope: &[f64], scratch: &mut [f64]) -> f64 {
    if rhs_slope.is_empty() {
        return 0.0;
    }
    debug_assert!(scratch.iter().all(|&v| v == 0.0));
    for (pos, &j) in basis.iter().enumerate() {
        let s = x_b_slope[pos];
        if s == 0.0 {
            continue;
        }
        for &(i, v) in std.cols.col(j) {
            scratch[i] += v * s;
        }
    }
    let mut resid_sq = 0.0f64;
    for i in 0..std.n_rows {
        let r = scratch[i] - rhs_slope[i];
        scratch[i] = 0.0;
        resid_sq += r * r;
    }
    resid_sq.sqrt()
}

/// `x_B(M) = base + slope*M`(論文の補題 6.1)を同じ分解に対する 2 回の独立な FTRAN で求める
/// (記号的な線形代数ではなく、通常の数値求解を 2 回行うだけ)。都度確保する一回限りの版で、
/// `finish` から呼ぶ。
fn solve_x_b(std: &StdForm, lu: &sparse_lu::FtLu, nb_status: &[Option<NbStatus>], cache: &ColCache) -> Option<(Vec<f64>, Vec<f64>)> {
    let (rhs_base, rhs_slope) = compute_rhs_affine(std, cache, nb_status)?;
    // [`resolve_x_b_into`] と同じく、正確に 0 になる傾きの求解を省いて tick だけを再現する
    // (この `lu` は polish に引き継がれ、その CLOCK トリガが合成クロックを読むため)。
    let x_b_slope = if rhs_slope.is_empty() {
        lu.add_zero_rhs_solve_ticks(false);
        vec![0.0; std.n_rows]
    } else {
        lu.solve(&rhs_slope)
    };
    Some((lu.solve(&rhs_base), x_b_slope))
}

/// 基底位置 `i` の変数の境界からの逸脱を `(d_dir, dev)` で返す。下限未満(増やしたい)なら
/// `d_dir == 1`、上限超過(減らしたい)なら `-1`、実行可能なら `None`。chuzr の走査と
/// [`row_infeasible_affine`] が同じ実装を共有するためにまとめてある。
#[inline]
fn row_deviation(cache: &ColCache, basis: &[usize], x_b_base: &[f64], x_b_slope: &[f64], noise_feasible: &[bool], i: usize, tol: f64) -> Option<(i32, Affine1)> {
    let bv = basis[i];
    // Eligible 空の時点で「丸め誤差程度の実行不能」と判定済みの行(`noise_feasible`)は、
    // 以後実行可能として扱う(毎反復選び直して chuzc1 で失敗し続けないため)。
    deviation_core(noise_feasible[bv], cache.lower(bv), cache.upper(bv), x_b_base[i], x_b_slope[i], tol)
}

/// [`row_deviation`] の計算本体。基底変数の `noise_feasible` フラグと境界 `lower`/`upper`、
/// 値 `x_base + x_slope*M` を直接受け取る([`RowBounds::deviation`] と共有するため)。
/// 両側で違反していれば辞書式に大きい方を返す。
#[inline(always)]
fn deviation_core(noise: bool, lower: Option<Affine1>, upper: Option<Affine1>, x_base: f64, x_slope: f64, tol: f64) -> Option<(i32, Affine1)> {
    if noise {
        return None;
    }
    let x_bi = Affine1::new(x_base, x_slope);
    // `lower` が `None` なのは下限が真の(`M` でない)無限のとき(有限の値では決して違反しない)。
    // `upper` も同様。
    let dev_minus = lower.and_then(|hat_l| {
        let v_minus = hat_l.sub(x_bi);
        dev_positive(v_minus, tol).then_some(v_minus)
    });
    let dev_plus = upper.and_then(|hat_u| {
        let v_plus = x_bi.sub(hat_u);
        dev_positive(v_plus, tol).then_some(v_plus)
    });
    match (dev_minus, dev_plus) {
        (Some(vm), Some(vp)) => Some(if vm.cmp_lex(&vp) == std::cmp::Ordering::Greater { (1i32, vm) } else { (-1i32, vp) }),
        (Some(vm), None) => Some((1i32, vm)),
        (None, Some(vp)) => Some((-1i32, vp)),
        (None, None) => None,
    }
}

/// [`row_deviation`] を [`InfeasibleRows`] 用の真偽値にしたもの(行 `i` が実行不能か)。
#[inline]
#[cfg_attr(not(debug_assertions), allow(dead_code))]
fn row_infeasible_affine(cache: &ColCache, basis: &[usize], x_b_base: &[f64], x_b_slope: &[f64], noise_feasible: &[bool], i: usize) -> bool {
    row_deviation(cache, basis, x_b_base, x_b_slope, noise_feasible, i, row_infeas_tol()).is_some()
}

/// [`InfeasibleRows`] に現在含まれる各行について、そのメンバーシップを最後に判定した時点の
/// [`row_deviation`] の結果のキャッシュ(HiGHS の `work_infeasibility` 相当)。`row_deviation` が
/// 読む入力(`x_b_base[i]`、`x_b_slope[i]`、`basis[i]`、`noise_feasible[basis[i]]`)は行 `i` の
/// メンバーシップを判定し直す箇所([`refresh_row`]/[`rebuild_rows`])でしか変わらないので、
/// プール内の行については新たに計算した値とビット単位で一致する。プール外の行の値は古く、読まない。
struct RowDevCache {
    /// 逸脱の方向(`1`: 下限未満、`-1`: 上限超過)。
    dir: Vec<i32>,
    /// 逸脱量(`M` のアフィン関数)。
    dev: Vec<Affine1>,
}

impl RowDevCache {
    /// 長さ `m` のキャッシュを作る(中身は未使用値)。
    fn new(m: usize) -> Self {
        RowDevCache { dir: vec![0; m], dev: vec![Affine1::ZERO; m] }
    }
}

/// 現在の基底変数の境界([`ColCache`])と `noise_feasible` フラグを、変数ではなく基底**行**で
/// 添字付けしたもの(HiGHS の `baseLower`/`baseUpper` 相当)。`x_B` 更新後の実行可能性再判定
/// ([`refresh_row`])は行を昇順に走査するので、`basis[i]` 経由のランダムアクセスを連続アクセスに
/// する。`basis[i]` の書き換えのたびに [`RowBounds::assign`]、基底変数の `noise_feasible` 書き換えの
/// たびに [`RowBounds::mark_noise`] で更新しなければならない。[`RowBounds::deviation`] は
/// [`row_deviation`] とビット単位で一致する(`debug_assertions` で検査)。
struct RowBounds {
    /// 行 `i` の基底変数の下側・上側の境界 ([`ColCache::sides`] の写し)。
    sides: Vec<[PackedAffine; 2]>,
    /// [`deviation_flat`] 用の `(lower, upper)` の `f64` 版: 実の有限境界(傾き 0)ならその値、
    /// 無いか人工 `∓M` 側なら `∓inf`。`noise` の行は `(-inf, +inf)` として格納するので、
    /// 平坦経路は 1 行あたり 16 バイトの組だけを読めばよい(S10)。
    flat: Vec<[f64; 2]>,
    /// 行 `i` の基底変数が `noise_feasible` か。
    noise: Vec<bool>,
    /// 行の実行不能判定の許容誤差 ([`row_infeas_tol`] の値を、変わるとき (作成時と周期的な再同期) にだけ写す。
    /// 拡張モジュールでは `thread_local` の読み出しが関数呼び出しになるので、ホットループでは読まない)。
    tol: f64,
}

/// [`RowBounds::flat`] の 1 行分を作る(`noise` なら `(-inf, +inf)`)。
#[inline]
fn flat_pair(lower: Option<Affine1>, upper: Option<Affine1>, noise: bool) -> [f64; 2] {
    if noise {
        [f64::NEG_INFINITY, f64::INFINITY]
    } else {
        [flat_bound(lower, f64::NEG_INFINITY), flat_bound(upper, f64::INFINITY)]
    }
}

/// 境界 `b` が実の有限境界(傾き 0)ならその値、そうでなければ `missing`(`∓inf`)を返す。
#[inline]
fn flat_bound(b: Option<Affine1>, missing: f64) -> f64 {
    match b {
        Some(a) if a.slope == 0.0 => a.base,
        _ => missing,
    }
}

impl RowBounds {
    /// 現在の基底 `basis` から全行分を作る。
    fn new(cache: &ColCache, basis: &[usize], noise_feasible: &[bool]) -> Self {
        RowBounds {
            sides: basis.iter().map(|&j| cache.sides[j]).collect(),
            flat: basis.iter().map(|&j| flat_pair(cache.lower(j), cache.upper(j), noise_feasible[j])).collect(),
            noise: basis.iter().map(|&j| noise_feasible[j]).collect(),
            tol: row_infeas_tol(),
        }
    }

    /// 行 `i` の基底変数が `j` になった(境界を差し替える)。
    #[inline]
    fn assign(&mut self, i: usize, j: usize, cache: &ColCache, noise_feasible: &[bool]) {
        self.sides[i] = cache.sides[j];
        self.flat[i] = flat_pair(cache.lower(j), cache.upper(j), noise_feasible[j]);
        self.noise[i] = noise_feasible[j];
    }

    /// 行 `i` の現在の基底変数が `noise_feasible` になった。
    #[inline]
    fn mark_noise(&mut self, i: usize) {
        self.noise[i] = true;
        self.flat[i] = [f64::NEG_INFINITY, f64::INFINITY];
    }

    /// 行 `i` の逸脱([`row_deviation`] と同一)。傾きが 0 なら平坦経路 [`deviation_flat`] を使う。
    #[inline]
    fn deviation(&self, x_b_base: &[f64], x_b_slope: &[f64], i: usize) -> Option<(i32, Affine1)> {
        self.deviation_at(x_b_base[i], x_b_slope[i], i)
    }

    /// [`Self::deviation`] の値渡し版 (基底値 `x`、傾き `xs`)。
    #[inline]
    fn deviation_at(&self, x: f64, xs: f64, i: usize) -> Option<(i32, Affine1)> {
        if xs == 0.0 {
            let [lo, hi] = self.flat[i];
            deviation_flat(false, lo, hi, x, xs, self.tol)
        } else {
            let [lo, up] = self.sides[i];
            deviation_core(self.noise[i], lo.get(), up.get(), x, xs, self.tol)
        }
    }
}

/// 行の主実行不能の判定に使う許容誤差 (傾き 0 の逸脱の定数項がこれを超えたら実行不能、`ENOMOTO_T_ROW_INFEAS_TOL`)。
/// [`ROW_INFEAS_TOL`] 参照。
#[inline(always)]
fn row_infeas_tol() -> f64 {
    ROW_TOL_CUR.with(|c| c.get())
}

thread_local! {
    /// [`resync_x_b`] が上書きする前の `x_B` の定数項 (再同期でのずれの測定用)。
    static XB_PREV: std::cell::RefCell<Vec<f64>> = const { std::cell::RefCell::new(Vec::new()) };
    /// 現在の [`row_infeas_tol`]: 基準値 `ENOMOTO_T_ROW_INFEAS_TOL` に、直近の `x_B` 再同期で測った
    /// 増分更新のずれ ([`set_row_primal_error`]) を足したもの。求解ごとに [`reset_row_infeas_tol`] で戻す。
    static ROW_TOL_CUR: std::cell::Cell<f64> = const { std::cell::Cell::new(ROW_INFEAS_TOL) };
}

/// `x_B` のずれを行の実行不能判定の許容誤差に足すときの倍率 (`ENOMOTO_T_ROW_ERR_MULT`、0 で無効)。
fn row_err_mult() -> f64 {
    tunable!("ENOMOTO_T_ROW_ERR_MULT", ROW_ERR_MULT, f64)
}

/// [`row_infeas_tol`] を基準値に戻す (求解の開始時)。
fn reset_row_infeas_tol() {
    ROW_TOL_CUR.with(|c| c.set(tunable!("ENOMOTO_T_ROW_INFEAS_TOL", ROW_INFEAS_TOL, f64)));
}

/// 行の実行不能判定の許容誤差を `基準値 + min(ROW_ERR_CAP, ROW_ERR_MULT * err)` に広げる。`err` は
/// [`resync_x_b`] で測った、増分更新で保った `x_B` と解き直した `x_B` の相対的なずれ
/// `max_i |Δx_i| / max(1, |x_i|)`: `x_B` の値はこの程度しか信用できないので、これより小さい逸脱は
/// 実行不能とみなさない (CLP の `ClpDualRowSteepest::pivotRow` が主残差 `largestPrimalError` を許容誤差に
/// 足すのと同じ考え方)。ns1688926 では右辺が 5e8 程度に膨らみ、ずれ 1e-6〜1e-5 の雑音の逸脱が数千行に
/// 現れては消えて主ループが終わらなかった。数値的に素直な問題ではずれが 1e-12 程度なので変わらない。
fn set_row_primal_error(err: f64) {
    let base = tunable!("ENOMOTO_T_ROW_INFEAS_TOL", ROW_INFEAS_TOL, f64);
    let cap = tunable!("ENOMOTO_T_ROW_ERR_CAP", ROW_ERR_CAP, f64);
    let extra = (row_err_mult() * err).min(cap);
    ROW_TOL_CUR.with(|c| c.set(base + if extra.is_finite() { extra } else { 0.0 }));
}

/// [`resync_x_b`] がずれから求めた候補の許容誤差 ([`row_infeas_tol`]) を、実行不能な行 (傾き 0、基準値で判定) の
/// 過半 (`ROW_ERR_POOL_FRAC` 以上) がその候補以下の逸脱しか持たない (残りの実行不能がほぼ雑音だけ) ときにだけ採る。
/// そうでなければ基準値に戻す: 本物の実行不能が多く残る途中で許容誤差を広げても反復の経路が変わるだけで得がない
/// (square41 は反復が 3 割増えた)。ns1688926 では最後の段階でプールの 97% が雑音水準になる。
fn noise_gated_row_tol(row_bounds: &RowBounds, x_b_base: &[f64], x_b_slope: &[f64], iter_idx: usize) -> f64 {
    let base = tunable!("ENOMOTO_T_ROW_INFEAS_TOL", ROW_INFEAS_TOL, f64);
    let cand = row_infeas_tol();
    if !(cand > base) {
        return base;
    }
    let (mut pool, mut within) = (0usize, 0usize);
    for i in 0..x_b_base.len() {
        if x_b_slope[i] != 0.0 {
            continue;
        }
        let [lo, hi] = row_bounds.flat[i];
        let dv = (lo - x_b_base[i]).max(x_b_base[i] - hi);
        if dv > base && dv < f64::INFINITY {
            pool += 1;
            within += (dv <= cand) as usize;
        }
    }
    let frac = tunable!("ENOMOTO_T_ROW_ERR_POOL_FRAC", ROW_ERR_POOL_FRAC, f64);
    let take = pool > 0 && within as f64 >= frac * pool as f64;
    if env_str!("ENOMOTO_DEBUG_ROW_ERR").is_some() {
        eprintln!("DEBUG_ROW_POOL: iter={iter_idx} cand={cand:.3e} pool={pool} within={within} take={take}");
    }
    if take {
        cand
    } else {
        // polish へ引き継ぐ値も基準値に戻す。
        reset_row_infeas_tol();
        base
    }
}

/// 逸脱 `v` が正 (実行不能) か: [`Affine1::gt_zero`] と同じだが、傾きが 0 のときの定数項の判定に
/// 許容誤差 `tol` ([`RowBounds::tol`]) を使う。
#[inline(always)]
fn dev_positive(v: Affine1, tol: f64) -> bool {
    let sa = v.slope.abs();
    if sa > LEX_REL_TOL && sa < f64::INFINITY {
        return v.slope > 0.0;
    }
    v.base > tol && v.base < f64::INFINITY
}

/// `x_B` の傾きがちょうど 0 の行についての [`deviation_core`](delta=0 以降のほぼ全行・全反復)。
/// 傾き 0 では人工 `∓M` 境界の逸脱は傾き `-1` で決して `≻ 0` にならないので、無い境界
/// (`∓inf`)と同じに扱え、実の境界の逸脱は `M` を含まないので [`Affine1::gt_zero`] は
/// `LEX_REL_TOL < base < inf` に帰着する。[`deviation_core`] とビット単位で同じ結果
/// (同じ `base` 計算・同じ `slope` 式・同じタイブレーク)で、`Affine1`/`Option` の手間だけを省く。
/// `lower`/`upper` は [`RowBounds::flat`] の値、`x`/`xs` は基底値と傾き。
#[inline(always)]
fn deviation_flat(noise: bool, lower: f64, upper: f64, x: f64, xs: f64, tol: f64) -> Option<(i32, Affine1)> {
    if noise {
        return None;
    }
    let vm = lower - x;
    let vp = x - upper;
    let m_ok = vm > tol && vm < f64::INFINITY;
    let p_ok = vp > tol && vp < f64::INFINITY;
    let dev_minus = Affine1::new(vm, 0.0 - xs);
    let dev_plus = Affine1::new(vp, xs - 0.0);
    match (m_ok, p_ok) {
        (true, true) => Some(if dev_minus.cmp_lex(&dev_plus) == std::cmp::Ordering::Greater { (1i32, dev_minus) } else { (-1i32, dev_plus) }),
        (true, false) => Some((1i32, dev_minus)),
        (false, true) => Some((-1i32, dev_plus)),
        (false, false) => None,
    }
}

/// 行 `i` の [`InfeasibleRows`] メンバーシップを判定し直し、逸脱自体も `dev_cache`([`RowDevCache`])に
/// キャッシュする。`row_bounds` は行ごとの境界キャッシュ。
#[inline]
#[allow(clippy::too_many_arguments)]
fn refresh_row(rows: &mut InfeasibleRows, dev_cache: &mut RowDevCache, row_bounds: &RowBounds, x_b_base: &[f64], x_b_slope: &[f64], i: usize) {
    // S10 の高速経路: 傾き 0 の行(ほぼ全行)が実行可能([`deviation_flat`] の 2 判定がともに偽)
    // なら、結果の組を作らずメンバーシップを外すだけ。同じ値に同じ判定なのでビット同一。
    if x_b_slope[i] == 0.0 {
        let [lo, hi] = row_bounds.flat[i];
        let x = x_b_base[i];
        let vm = lo - x;
        let vp = x - hi;
        let tol = row_bounds.tol;
        if !(vm > tol && vm < f64::INFINITY) && !(vp > tol && vp < f64::INFINITY) {
            rows.set(i, false);
            return;
        }
    }
    match row_bounds.deviation(x_b_base, x_b_slope, i) {
        Some((dir, dev)) => {
            dev_cache.dir[i] = dir;
            dev_cache.dev[i] = dev;
            rows.set(i, true);
        }
        None => rows.set(i, false),
    }
}

/// `ENOMOTO_T_XB_FAST` (既定 1、2026-12-29 から。0 で行ごとの形、analysis/rootlp5_20261229 の 7 節): 傾きのステップが 0 の `x_B` 更新を、行ごとの分岐なしで行う。
///
/// 触った行 (`alpha` かフリップ結果が非ゼロ) のうち [`refresh_row`] が何かを書き換えうる行 (許容誤差を超えて外れている・集合に入っている・
/// 傾きが非ゼロ) だけに印を付け、その行にだけ `refresh_row` を行番号の昇順に呼ぶ。残りの行 (実行可能で集合の外) では `refresh_row` は
/// 何も変えないので、`x_B`・逸脱のキャッシュ・集合の並びは逐次版とビット一致。値が変わらない行も判定は省かない
/// (一時的に集合から外した行は、触ったときに戻す決まりのため)。
#[allow(clippy::too_many_arguments)]
fn xb_update_fast(
    list: Option<&[u32]>,
    m: usize,
    alpha: &[f64],
    theta: f64,
    flip: Option<&[f64]>,
    x_b_base: &mut [f64],
    x_b_slope: &[f64],
    rows: &mut InfeasibleRows,
    dev_cache: &mut RowDevCache,
    rb: &RowBounds,
) {
    let tol = rb.tol;
    if let Some(l) = list {
        for &i in l {
            let i = i as usize;
            let a = alpha[i];
            let mut x = x_b_base[i];
            if let Some(f) = flip {
                let ca = f[i];
                x = if ca != 0.0 { x - ca } else { x };
            }
            x = if a != 0.0 { x - a * theta } else { x };
            x_b_base[i] = x;
            let [lo, hi] = rb.flat[i];
            if (lo - x > tol) | (x - hi > tol) | (x_b_slope[i] != 0.0) | rows.contains(i) {
                refresh_row(rows, dev_cache, rb, x_b_base, x_b_slope, i);
            }
        }
        return;
    }
    #[cfg(target_arch = "x86_64")]
    let wide = std::arch::is_x86_feature_detected!("avx2");
    let mut at = 0usize;
    while at < m {
        let n = XB_BLOCK.min(m - at);
        let r = at..at + n;
        let mut mark = [0u8; XB_BLOCK];
        let (a, x, s, b, f) = (&alpha[r.clone()], &mut x_b_base[r.clone()], &x_b_slope[r.clone()], &rb.flat[r.clone()], flip.map(|f| &f[r.clone()]));
        let p = rows.positions(r);
        #[cfg(target_arch = "x86_64")]
        let any = if wide {
            // SAFETY: `wide` は AVX2 が使えるときだけ真
            unsafe { xb_block_avx2(a, theta, f, x, s, b, p, tol, &mut mark) }
        } else {
            xb_block(a, theta, f, x, s, b, p, tol, &mut mark)
        };
        #[cfg(not(target_arch = "x86_64"))]
        let any = xb_block(a, theta, f, x, s, b, p, tol, &mut mark);
        if any {
            for (k, &mk) in mark[..n].iter().enumerate() {
                if mk != 0 {
                    refresh_row(rows, dev_cache, rb, x_b_base, x_b_slope, at + k);
                }
            }
        }
        at += n;
    }
}

/// [`xb_update_fast`] が 1 度に扱う行の数 (配列の置き場の大きさで、結果には効かない)。
const XB_BLOCK: usize = 64;

/// [`xb_update_fast`] の 1 区間: `x_B` を更新し、`refresh_row` が要る行に印を付ける。印があれば真。
#[inline(always)]
#[allow(clippy::too_many_arguments)]
fn xb_block(a: &[f64], theta: f64, f: Option<&[f64]>, x: &mut [f64], s: &[f64], b: &[[f64; 2]], p: &[u32], tol: f64, mark: &mut [u8; XB_BLOCK]) -> bool {
    let n = a.len();
    let (x, s, b, p, mark) = (&mut x[..n], &s[..n], &b[..n], &p[..n], &mut mark[..n]);
    let mut any = 0u8;
    match f {
        Some(f) => {
            let f = &f[..n];
            for k in 0..n {
                let (fk, ak) = (f[k] != 0.0, a[k] != 0.0);
                let v = if fk { x[k] - f[k] } else { x[k] };
                let v = if ak { v - a[k] * theta } else { v };
                x[k] = v;
                let need = (b[k][0] - v > tol) | (v - b[k][1] > tol) | (s[k] != 0.0) | InfeasibleRows::is_member(p[k]);
                mark[k] = ((fk | ak) & need) as u8;
                any |= mark[k];
            }
        }
        None => {
            for k in 0..n {
                let ak = a[k] != 0.0;
                let v = if ak { x[k] - a[k] * theta } else { x[k] };
                x[k] = v;
                let need = (b[k][0] - v > tol) | (v - b[k][1] > tol) | (s[k] != 0.0) | InfeasibleRows::is_member(p[k]);
                mark[k] = (ak & need) as u8;
                any |= mark[k];
            }
        }
    }
    any != 0
}

/// [`xb_block`] の AVX2 版 (同じ式を広いレジスタで計算するだけ。積和演算は使わないので値はビット一致)。
///
/// # Safety
/// AVX2 が使える CPU でだけ呼ぶこと。
#[cfg(target_arch = "x86_64")]
#[target_feature(enable = "avx2")]
#[allow(clippy::too_many_arguments)]
unsafe fn xb_block_avx2(a: &[f64], theta: f64, f: Option<&[f64]>, x: &mut [f64], s: &[f64], b: &[[f64; 2]], p: &[u32], tol: f64, mark: &mut [u8; XB_BLOCK]) -> bool {
    xb_block(a, theta, f, x, s, b, p, tol, mark)
}

#[cfg(test)]
mod xb_fast_tests {
    use super::*;

    /// [`xb_update_fast`] は行ごとに [`refresh_row`] を呼ぶ逐次版と、値・集合の並び・逸脱のキャッシュがビット一致する
    /// (負の 0・無限の境界・傾きつきの行・外れているのに集合から外した行を混ぜる)。
    #[test]
    fn matches_the_row_by_row_update() {
        let mut st = 0x9e3779b97f4a7c15u64;
        let mut rnd = |n: u64| {
            st ^= st << 13;
            st ^= st >> 7;
            st ^= st << 17;
            (st >> 11) % n
        };
        for case in 0..2000 {
            let m = 1 + rnd(200) as usize;
            let vals = [0.0, -0.0, 1.0, -1.0, 0.5, 1e-9, -1e-9, 1e-17, 3.0, -2.5];
            let mut pick = |zeros: u64| if rnd(10) < zeros { vals[rnd(2) as usize] } else { vals[2 + rnd(8) as usize] };
            let alpha: Vec<f64> = (0..m).map(|_| pick(5)).collect();
            let flip: Vec<f64> = (0..m).map(|_| pick(7)).collect();
            let slope: Vec<f64> = (0..m).map(|_| if pick(5) == 3.0 { 1.0 } else { 0.0 }).collect();
            let x0: Vec<f64> = (0..m).map(|_| pick(3)).collect();
            let flat: Vec<[f64; 2]> = (0..m)
                .map(|_| {
                    let (a, b) = (pick(2), pick(2));
                    [if a == 3.0 { f64::NEG_INFINITY } else { a.min(b) }, if b == 3.0 { f64::INFINITY } else { a.max(b) }]
                })
                .collect();
            let bound = |v: f64| v.is_finite().then(|| Affine1::new(v, 0.0));
            let rb = RowBounds { sides: flat.iter().map(|f| [PackedAffine::new(bound(f[0])), PackedAffine::new(bound(f[1]))]).collect(), flat, noise: vec![false; m], tol: 1e-9 };
            let theta = [1.0, -0.5, 1e-9, 0.0, 7.0][case % 5];
            let use_flip = case % 2 == 0;
            let touched: Vec<u32> = (0..m).filter(|&i| alpha[i] != 0.0 || (use_flip && flip[i] != 0.0)).map(|i| i as u32).collect();
            let start = || {
                let (mut rows, mut dev) = (InfeasibleRows::new(m), RowDevCache::new(m));
                rebuild_rows(&mut rows, &mut dev, m, &rb, &x0, &slope);
                for i in (0..m).step_by(7) {
                    rows.set(i, false);
                }
                (rows, dev, x0.clone())
            };
            let (mut r0, mut d0, mut xa) = start();
            for &i in &touched {
                let i = i as usize;
                if use_flip && flip[i] != 0.0 {
                    xa[i] -= flip[i];
                }
                if alpha[i] != 0.0 {
                    xa[i] -= alpha[i] * theta;
                }
                refresh_row(&mut r0, &mut d0, &rb, &xa, &slope, i);
            }
            for list in [None, Some(&touched[..])] {
                let (mut r1, mut d1, mut xb) = start();
                xb_update_fast(list, m, &alpha, theta, use_flip.then_some(&flip[..]), &mut xb, &slope, &mut r1, &mut d1, &rb);
                assert_eq!(xa.iter().map(|v| v.to_bits()).collect::<Vec<_>>(), xb.iter().map(|v| v.to_bits()).collect::<Vec<_>>(), "x_B, case {case}");
                assert_eq!(r0.rows, r1.rows, "rows, case {case}");
                for &i in &r0.rows {
                    assert_eq!((d0.dir[i], d0.dev[i].base.to_bits(), d0.dev[i].slope.to_bits()), (d1.dir[i], d1.dev[i].base.to_bits(), d1.dev[i].slope.to_bits()), "deviation, case {case}");
                }
            }
        }
    }
}

/// 並列の `x_B` 更新 ([`xb_update_par`]) の 1 行の演算の種類。主ループの逐次版の 3 つの経路と同じ演算をする。
#[derive(Clone, Copy)]
enum XbMode {
    /// 傾きの更新なし (`theta_slope == 0`)。`check_a` なら `alpha` が 0 の行を飛ばす (全行走査の経路)。
    Plain { check_a: bool },
    /// 傾きも更新する。
    Slope { check_a: bool },
    /// BFRT のフリップ結果 (`combined_alpha_*`) と入る列のステップを 1 パスで (`slope_nz`: フリップの傾きが非ゼロ)。
    Flip { slope_nz: bool },
}

/// `x_B` 更新とそれに伴う [`refresh_row`] を、行番号の連続した区間に分けて `nthreads` 本で並列に行う。
/// `list` は更新する行 (昇順、`None` なら全行)。各スレッドは自分の区間の `x_B`・逸脱のキャッシュを書き、
/// 実行不能集合の所属が変わる行だけを記録する。所属の変更は最後に行番号の昇順で適用するので、
/// 逐次版 (各行で `refresh_row` を呼ぶ) と値も集合の並びもビット一致。
#[allow(clippy::too_many_arguments)]
fn xb_update_par(
    list: Option<&[u32]>,
    m: usize,
    nthreads: usize,
    mode: XbMode,
    alpha: &[f64],
    theta_base: f64,
    theta_slope: f64,
    cab: &[f64],
    cas: &[f64],
    x_b_base: &mut [f64],
    x_b_slope: &mut [f64],
    rows: &mut InfeasibleRows,
    dev_cache: &mut RowDevCache,
    rb: &RowBounds,
) {
    let n_items = list.map_or(m, |l| l.len());
    let t = nthreads.max(1).min(n_items.max(1));
    // 区間 `k` の項目 `[item_lo[k], item_lo[k+1])` と行番号の境界 `row_lo[k]`。
    let item_lo: Vec<usize> = (0..=t).map(|k| k * n_items / t).collect();
    let row_of = |item: usize| -> usize {
        if item >= n_items {
            m
        } else {
            list.map_or(item, |l| l[item] as usize)
        }
    };
    let mut row_lo: Vec<usize> = (0..t).map(|k| row_of(item_lo[k])).collect();
    row_lo[0] = 0;
    row_lo.push(m);
    // 配列を行の区間ごとに切り分ける。
    let mut xb_parts = Vec::with_capacity(t);
    let mut xs_parts = Vec::with_capacity(t);
    let mut dir_parts = Vec::with_capacity(t);
    let mut dev_parts = Vec::with_capacity(t);
    {
        let (mut xb, mut xs, mut dir, mut dev) = (&mut x_b_base[..m], &mut x_b_slope[..m], &mut dev_cache.dir[..m], &mut dev_cache.dev[..m]);
        for k in 0..t {
            let len = row_lo[k + 1] - row_lo[k];
            let (a, b) = std::mem::take(&mut xb).split_at_mut(len);
            xb_parts.push(a);
            xb = b;
            let (a, b) = std::mem::take(&mut xs).split_at_mut(len);
            xs_parts.push(a);
            xs = b;
            let (a, b) = std::mem::take(&mut dir).split_at_mut(len);
            dir_parts.push(a);
            dir = b;
            let (a, b) = std::mem::take(&mut dev).split_at_mut(len);
            dev_parts.push(a);
            dev = b;
        }
    }
    let rows_ro: &InfeasibleRows = rows;
    let work = |k: usize, xb: &mut [f64], xs: &mut [f64], dir: &mut [i32], dev: &mut [Affine1]| -> Vec<(u32, bool)> {
        let off = row_lo[k];
        let mut changes = Vec::new();
        let mut one = |i: usize| {
            let li = i - off;
            let a = alpha[i];
            let touched = match mode {
                XbMode::Plain { check_a } => {
                    if check_a && a == 0.0 {
                        false
                    } else {
                        xb[li] -= a * theta_base;
                        true
                    }
                }
                XbMode::Slope { check_a } => {
                    if check_a && a == 0.0 {
                        false
                    } else {
                        xb[li] -= a * theta_base;
                        xs[li] = snap_slope(xs[li] - a * theta_slope);
                        true
                    }
                }
                XbMode::Flip { slope_nz } => {
                    let ca = cab[i];
                    let cs = if slope_nz { cas[i] } else { 0.0 };
                    let flip = ca != 0.0 || cs != 0.0;
                    if flip || a != 0.0 {
                        if flip {
                            xb[li] -= ca;
                            if slope_nz {
                                xs[li] = snap_slope(xs[li] - cs);
                            }
                        }
                        if a != 0.0 {
                            xb[li] -= a * theta_base;
                            if theta_slope != 0.0 {
                                xs[li] = snap_slope(xs[li] - a * theta_slope);
                            }
                        }
                        true
                    } else {
                        false
                    }
                }
            };
            if !touched {
                return;
            }
            // [`refresh_row`] と同じ判定。
            let (x, s) = (xb[li], xs[li]);
            let fast_feasible = s == 0.0 && {
                let [lo, hi] = rb.flat[i];
                let vm = lo - x;
                let vp = x - hi;
                let tol = rb.tol;
                !(vm > tol && vm < f64::INFINITY) && !(vp > tol && vp < f64::INFINITY)
            };
            let infeasible = if fast_feasible {
                false
            } else {
                match rb.deviation_at(x, s, i) {
                    Some((d, dv)) => {
                        dir[li] = d;
                        dev[li] = dv;
                        true
                    }
                    None => false,
                }
            };
            if infeasible != rows_ro.contains(i) {
                changes.push((i as u32, infeasible));
            }
        };
        match list {
            Some(l) => {
                for &i in &l[item_lo[k]..item_lo[k + 1]] {
                    one(i as usize);
                }
            }
            None => {
                for i in item_lo[k]..item_lo[k + 1] {
                    one(i);
                }
            }
        }
        changes
    };
    let all_changes: Vec<Vec<(u32, bool)>> = std::thread::scope(|sc| {
        let mut parts: Vec<_> = xb_parts.into_iter().zip(xs_parts).zip(dir_parts).zip(dev_parts).enumerate().collect();
        let first = parts.remove(0);
        let handles: Vec<_> = parts
            .into_iter()
            .map(|(k, (((xb, xs), dir), dev))| {
                let work = &work;
                sc.spawn(move || work(k, xb, xs, dir, dev))
            })
            .collect();
        let (k0, (((xb, xs), dir), dev)) = first;
        let mut out = vec![work(k0, xb, xs, dir, dev)];
        out.extend(handles.into_iter().map(|h| h.join().expect("x_B update worker panicked")));
        out
    });
    for ch in all_changes {
        for (i, f) in ch {
            rows.set(i as usize, f);
        }
    }
}

/// [`refresh_row`] の全行再構築版(`InfeasibleRows::rebuild`)。
#[allow(clippy::too_many_arguments)]
fn rebuild_rows(rows: &mut InfeasibleRows, dev_cache: &mut RowDevCache, m: usize, row_bounds: &RowBounds, x_b_base: &[f64], x_b_slope: &[f64]) {
    rows.rebuild(m, |i| match row_bounds.deviation(x_b_base, x_b_slope, i) {
        Some((dir, dev)) => {
            dev_cache.dir[i] = dir;
            dev_cache.dev[i] = dev;
            true
        }
        None => false,
    });
}

/// [`row_deviation`] の `f64` 版([`polish_with_true_bounds`] 用)。cleanup 後は `M` フラグ付きの
/// 非基底列が無いので、`std.lb`/`std.ub` を直接使う単一チャネルで判定する。
///
/// 基底位置 `i` の変数が下限未満なら `(1, lb - x)`、上限超過なら `(-1, x - ub)`、
/// 実行可能(または `noise_feasible`)なら `None`。許容誤差は行の値で尺度付けした
/// `PRIMAL_FEAS_TOL * max(|x_i|, 1)`。
fn row_deviation_plain(std: &StdForm, basis: &[usize], x_b: &[f64], noise_feasible: &[bool], i: usize, tol_floor: f64) -> Option<(i32, f64)> {
    let bv = basis[i];
    if noise_feasible[bv] {
        return None;
    }
    let xi = x_b[i];
    // 主ループで `x_B` のずれから広げた許容誤差 ([`set_row_primal_error`]) を下回らない。
    let feas_tol = (tunable!("ENOMOTO_T_PRIMAL_FEAS_TOL", PRIMAL_FEAS_TOL, f64) * xi.abs().max(1.0)).max(tol_floor);
    if xi < std.lb[bv] - feas_tol {
        Some((1, std.lb[bv] - xi))
    } else if xi > std.ub[bv] + feas_tol {
        Some((-1, xi - std.ub[bv]))
    } else {
        None
    }
}

/// [`row_deviation_plain`] を [`InfeasibleRows`] 用の真偽値にしたもの(行 `i` が実行不能か)。
fn row_infeasible_plain(std: &StdForm, basis: &[usize], x_b: &[f64], noise_feasible: &[bool], i: usize, tol_floor: f64) -> bool {
    row_deviation_plain(std, basis, x_b, noise_feasible, i, tol_floor).is_some()
}

/// `b - N x_N` の `f64` 版([`compute_rhs_affine`] の単一チャネル版)。
/// [`polish_with_true_bounds`] の初期化と周期的な再同期でだけ呼ぶ。cleanup 後は全非基底列が
/// 有限な境界値にある(`Zero` は値 0 なので寄与しない)。
fn compute_rhs_plain(std: &StdForm, nb_status: &[Option<NbStatus>]) -> Vec<f64> {
    let mut rhs = std.b.clone();
    for j in 0..std.n_total {
        let Some(status) = nb_status[j] else { continue };
        let val = match status {
            NbStatus::Lower => std.lb[j],
            NbStatus::Upper => std.ub[j],
            NbStatus::Zero => continue,
        };
        if val == 0.0 {
            continue;
        }
        for &(i, v) in std.cols.col(j) {
            rhs[i] -= v * val;
        }
    }
    rhs
}

/// 論文の `sigma_j`(3.1 節 (ii)): 非基底状態 `status` の列の向き。`Lower` なら `+1`、`Upper` なら
/// `-1`、自由列の `Zero` なら `d_dir * sigma * alpha_j < 0` となる符号(離基行が必要とする
/// 方向にいつでも適格。`alpha_j != 0` の判定は呼び出し側が行う)。
/// `d_dir` は離基行の方向、`alpha_j` はその列のピボット行要素。
#[inline(always)]
fn nb_sigma(status: NbStatus, d_dir: f64, alpha_j: f64) -> f64 {
    match status {
        NbStatus::Lower => 1.0,
        NbStatus::Upper => -1.0,
        NbStatus::Zero => {
            if d_dir * alpha_j > 0.0 {
                -1.0
            } else {
                1.0
            }
        }
    }
}

/// 列 `j` の幅 `ub[j] - lb[j]`(`f64` 版、[`polish_with_true_bounds`] 用)。
/// 片側無限のスラックでは `f64::INFINITY` になる(呼び出し側が `is_finite()` で判定)。
fn width_plain(std: &StdForm, j: usize) -> f64 {
    std.ub[j] - std.lb[j]
}

/// 被約費用 `d = c - A^T B^{-T} c_B` を現在の分解から新たに計算し直す(`super::fresh_d` の
/// 拡張版。基底列は 0)。開始時と再分解のたびに呼び、増分更新 `d[j] -= theta_d * a_p[j]` が
/// 蓄積する誤差をリセットする。
///
/// 引数: `active_cost` は摂動済みコスト、`cb_buf`/`scratch`/`y_buf` は長さ `m` の作業領域
/// (`y_buf` には `y = B^-T c_B` が残る)、`d` は出力(長さ `n_total`)。
fn fresh_d_into(std: &StdForm, lu: &sparse_lu::FtLu, basis: &[usize], basis_pos: &[Option<usize>], active_cost: &[f64], cb_buf: &mut [f64], scratch: &mut [f64], y_buf: &mut [f64], d: &mut [f64]) {
    crate::ticks::lp_touch(crate::ticks::LT_CHK, std.n_total + std.cols.nnz());
    for i in 0..std.n_rows {
        cb_buf[i] = active_cost[basis[i]];
    }
    lu.solve_transpose_into(cb_buf, scratch, y_buf);
    for j in 0..std.n_total {
        if basis_pos[j].is_some() {
            d[j] = 0.0;
            continue;
        }
        let mut dj = active_cost[j];
        for &(i, v) in std.cols.col(j) {
            dj -= v * y_buf[i];
        }
        d[j] = dj;
    }
}

/// 全基底コストが正確に `+0.0`(全スラック開始時)の場合の [`fresh_d_into`](S14)。BTRAN と
/// `O(nnz(A))` の走査を省く。前提が成り立たなければ何も触らず `false` を返す。
///
/// ビット同一性: `c_B` がすべて `+0.0` なら BTRAN の各段は 0 しか見ないので `scratch`/`y_buf` は
/// すべて `+0.0` になり(ここで直接書く)、[`sparse_lu::FtLu::add_zero_rhs_btran_ticks`] で
/// 同じ合成クロック tick を加える。非基底列の `d[j] = c_j - Σ v·(+0.0)` は `c_j` に一致するが、
/// `c_j = -0.0` のときだけ結果の符号が要素の符号に依存するので、その(まれな)列は
/// [`fresh_d_into`] と同じループで計算する。
fn fresh_d_into_zero_y(std: &StdForm, lu: &sparse_lu::FtLu, basis: &[usize], basis_pos: &[Option<usize>], active_cost: &[f64], cb_buf: &mut [f64], scratch: &mut [f64], y_buf: &mut [f64], d: &mut [f64]) -> bool {
    if !basis.iter().all(|&bv| active_cost[bv].to_bits() == 0) {
        return false;
    }
    cb_buf.iter_mut().for_each(|v| *v = 0.0);
    scratch.iter_mut().for_each(|v| *v = 0.0);
    y_buf.iter_mut().for_each(|v| *v = 0.0);
    lu.add_zero_rhs_btran_ticks();
    // `-0.0` のビットパターン。
    const NEG_ZERO: u64 = 0x8000_0000_0000_0000;
    for j in 0..std.n_total {
        if basis_pos[j].is_some() {
            d[j] = 0.0;
            continue;
        }
        let cj = active_cost[j];
        if cj.to_bits() == NEG_ZERO {
            let mut dj = cj;
            for &(i, v) in std.cols.col(j) {
                dj -= v * y_buf[i];
            }
            d[j] = dj;
        } else {
            d[j] = cj;
        }
    }
    true
}

/// コスト符号による双対実行可能な crash(論文の命題 5.1): 各構造列を、コスト `cost[j]` が非負なら
/// `Lower`、負なら `Upper` に置く(スラック列は基底なので `None`)。[`hat_lower`]/[`hat_upper`]
/// が全構造列で定義されるので、両側の境界が有限である必要は無い。
///
/// `cost` は摂動済みコスト(`super::perturb_costs` の出力)を受け取る(`d` の増分維持と
/// 同じコストを使って整合を保つため)。コスト 0 の自由列(`lb == -inf` かつ `ub == +inf`)は
/// `Zero`(値 0)に置く(論文の式 (4) の第 3 の場合。`Lower`/`Upper` だと `-M`/`+M`
/// になる)。`perturb_costs` は自由列を摂動しないので `cost[j]` は真のコスト。
fn crash(std: &StdForm, cost: &[f64], n_orig: usize) -> Vec<Option<NbStatus>> {
    let mut nb_status = vec![None; std.n_total];
    for j in 0..n_orig {
        let free = std.lb[j] == f64::NEG_INFINITY && std.ub[j] == f64::INFINITY;
        nb_status[j] = Some(if free && cost[j].abs() <= TOL {
            NbStatus::Zero
        } else if cost[j] >= -TOL {
            NbStatus::Lower
        } else {
            NbStatus::Upper
        });
    }
    nb_status
}

/// 実験的な crash の改良(`ENOMOTO_CRASH_ZERO_COST_PLACEMENT`、既定オフ・効果なしと確認済み):
/// 真のコストがちょうど 0 で両境界が有限(箱型)の非基底列は、全スラック基底でどちらの境界に
/// 置いても被約費用が 0 なので、列番号順に一度だけ走査し、触れる行の違反量の和(この時点の
/// 行残差 `b - Σ 非基底列の寄与` に対して)が小さくなる側に置く。
///
/// `Upper` に移した列は `active_cost[j]` の符号も反転し(摂動が逆側に出た場合と同じ)、`d` の
/// 符号の前提(`Upper` なら `d[j] <= 0`)を保つ。引数 `nb_status` と `active_cost` を書き換える。
fn refine_zero_cost_placement(std: &StdForm, active_cost: &mut [f64], nb_status: &mut [Option<NbStatus>], n_orig: usize) {
    let n_rows = std.n_rows;
    // 行残差 `b - Σ 非基底列の寄与`(全スラック基底では `x_B[i] = residual[i]`)。
    let mut residual = std.b.clone();
    // 置き場所を選び直す箱型・コスト 0 の列。
    let mut flexible: Vec<usize> = Vec::new();
    for j in 0..n_orig {
        let lo = std.lb[j];
        let hi = std.ub[j];
        if lo == hi {
            continue; // 固定列: どちらでも寄与は同じなので完全に除外する
        }
        if std.c[j] == 0.0 && lo.is_finite() && hi.is_finite() {
            flexible.push(j);
            continue; // 下の走査で決めるので、まだ残差から引かない
        }
        let x = match nb_status[j] {
            Some(NbStatus::Lower) => lo,
            Some(NbStatus::Upper) => hi,
            Some(NbStatus::Zero) | None => continue,
        };
        if x != 0.0 {
            for &(i, a) in std.cols.col(j) {
                residual[i] -= a * x;
            }
        }
    }
    if flexible.is_empty() {
        return;
    }
    // 診断(`ENOMOTO_DEBUG_EXT_CRASH`)を出力するか。
    let debug = env_str!("ENOMOTO_DEBUG_EXT_CRASH").is_some();
    // 値 `v` の区間 `[lo, hi]` からの違反量。
    let violation = |v: f64, lo: f64, hi: f64| -> f64 {
        if v < lo { lo - v } else if v > hi { v - hi } else { 0.0 }
    };
    // 行残差に対する(スラック境界に照らした)実行不能行の数。
    let infeasible_count = |residual: &[f64]| -> usize {
        (0..n_rows)
            .filter(|&i| violation(residual[i], std.lb[n_orig + i], std.ub[n_orig + i]) > TOL)
            .count()
    };
    // 診断出力用の比較基準: crash のとおり全箱型列を `Lower` に置いたときの実行不能行数。
    let before = if debug {
        let mut baseline = residual.clone();
        for &j in &flexible {
            let lo = std.lb[j];
            if lo != 0.0 {
                for &(i, a) in std.cols.col(j) {
                    baseline[i] -= a * lo;
                }
            }
        }
        Some(infeasible_count(&baseline))
    } else {
        None
    };
    // 箱型列の数と、`Upper` に移した列の数(診断用)。
    let n_flexible = flexible.len();
    let mut flipped = 0usize;
    for j in flexible {
        let lo = std.lb[j];
        let hi = std.ub[j];
        let col = std.cols.col(j);
        let mut viol_lo = 0.0f64;
        let mut viol_hi = 0.0f64;
        for &(i, a) in col {
            let bi_lo = std.lb[n_orig + i];
            let bi_hi = std.ub[n_orig + i];
            viol_lo += violation(residual[i] - a * lo, bi_lo, bi_hi);
            viol_hi += violation(residual[i] - a * hi, bi_lo, bi_hi);
        }
        let (status, x) = if viol_hi < viol_lo { (NbStatus::Upper, hi) } else { (NbStatus::Lower, lo) };
        if matches!(status, NbStatus::Upper) {
            flipped += 1;
            active_cost[j] = -active_cost[j];
        }
        nb_status[j] = Some(status);
        if x != 0.0 {
            for &(i, a) in col {
                residual[i] -= a * x;
            }
        }
    }
    if debug {
        eprintln!(
            "DEBUG_EXT_CRASH: flexible_cols={n_flexible} flipped_to_upper={flipped} infeasible_rows_before={} infeasible_rows_after={}",
            before.unwrap(),
            infeasible_count(&residual)
        );
    }
}

/// 入る列の比率テスト/BFRT 歩進の候補 1 つ。
#[derive(Clone, Copy)]
struct Cand {
    /// 列番号。
    j: usize,
    /// 符号付きピボット行要素 `sigma_j * alpha_j`。
    hat_alpha: f64,
    /// 比 `hat_c_j / |hat_alpha_j|`(双対比率テストの比)。
    ratio: f64,
}

// `(ratio, j)` の昇順(`j` で同値を解消して挿入順に依存しない)。`BinaryHeap<Reverse<Cand>>`
// で chuzc1/BFRT の歩進がこの順を遅延的に取り出せるようにする。
impl PartialEq for Cand {
    fn eq(&self, other: &Self) -> bool {
        self.ratio == other.ratio && self.j == other.j
    }
}
impl Eq for Cand {}
impl PartialOrd for Cand {
    fn partial_cmp(&self, other: &Self) -> Option<std::cmp::Ordering> {
        Some(self.cmp(other))
    }
}
impl Ord for Cand {
    fn cmp(&self, other: &Self) -> std::cmp::Ordering {
        self.ratio.total_cmp(&other.ratio).then_with(|| stable_tie_key(self.j).cmp(&stable_tie_key(other.j)))
    }
}

/// 比の同点を決める列の鍵。既定は列の番号。試作 `ENOMOTO_SIMPLEX_STABLE_TIE=h` では列の番号を混ぜた値 (splitmix64、分解の並びに依らず、
/// 番号の大小にも偏らない): 同点をいつも小さい番号で決めると (Bland の規則に近い)、退化した LP で同じ列の組を回り続ける
/// (neos-827175 の根のカットの LP が 238 → 12018 反復)
#[inline(always)]
fn stable_tie_key(j: usize) -> u64 {
    if !stable_tie_hash() {
        return j as u64;
    }
    let mut z = (j as u64).wrapping_add(0x9E37_79B9_7F4A_7C15);
    z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
    z ^ (z >> 31)
}

fn stable_tie_hash() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_SIMPLEX_STABLE_TIE").is_some_and(|v| v.contains('h')))
}

/// 離基行候補 `row` についての試行 BTRAN + PRICE +(BFRT なしの)比率テスト。基底や非基底状態は
/// 一切変更しない(「最大改善」chuzr エスカレーションの部品)。行 `row` の Eligible 集合での
/// 最小比 `hat_c_j / |hat_alpha_j|` を返し、Eligible が空なら `None`。呼び出し側は
/// `dev_i.scale(ratio)` をその行の(単一ピボットでの)目的関数改善量の推定に使う。
///
/// `lu_scratch`/`rho`/`a_p`/`touched`/`touched_cols` は呼び出し側の再利用バッファで、入口で
/// 0/空であることを前提とし、戻る前に同じ状態へ戻す。`d_dir` は行の逸脱方向、`d` は被約費用。
#[allow(clippy::too_many_arguments)]
fn trial_row_ratio(
    std: &StdForm,
    lu: &sparse_lu::FtLu,
    nb_status: &[Option<NbStatus>],
    d: &[f64],
    d_dir: i32,
    lu_scratch: &mut [f64],
    rho: &mut [f64],
    a_p: &mut [f64],
    touched: &mut [bool],
    touched_cols: &mut Vec<usize>,
    row: usize,
) -> Option<f64> {
    lu.solve_transpose_unit(row, lu_scratch, rho);

    for i in 0..std.n_rows {
        let rv = rho[i];
        if rv.abs() <= TOL {
            continue;
        }
        for &(j, v) in std.rows.row(i) {
            if std.lb[j] == std.ub[j] {
                continue;
            }
            if !touched[j] {
                touched[j] = true;
                touched_cols.push(j);
            }
            a_p[j] += rv * v;
        }
    }

    let mut best_ratio = f64::INFINITY;
    for &j in touched_cols.iter() {
        let Some(status) = nb_status[j] else { continue };
        let alpha_j = a_p[j];
        if alpha_j.abs() <= TOL {
            continue;
        }
        let sigma = nb_sigma(status, d_dir as f64, alpha_j);
        let hat_alpha = sigma * alpha_j;
        if (d_dir as f64) * hat_alpha >= 0.0 {
            continue;
        }
        // `Zero` 列の被約費用は不変条件により 0(論文の注意 3.1)なので比も 0。
        let hat_c = if status == NbStatus::Zero { 0.0 } else { (sigma * d[j]).max(0.0) };
        let ratio = hat_c / hat_alpha.abs();
        if ratio < best_ratio {
            best_ratio = ratio;
        }
    }

    for &j in touched_cols.iter() {
        a_p[j] = AP_EMPTY;
        touched[j] = false;
    }
    touched_cols.clear();

    best_ratio.is_finite().then_some(best_ratio)
}

/// `hat_u_j(M) - hat_l_j(M)`(列 `j` の幅)を `M` のアフィン関数として返す。幅が真の無限
/// (片側のみのスラック)なら `None`: その列はフリップできず、直接ピボットの対象にしかならない。
/// 自由列(両側 `M` 追跡)では `(0 + M) - (0 - M) = 2M`(`s_j = 2`)、片側列では `s_j = 1`。
fn width_affine(lower: Option<Affine1>, upper: Option<Affine1>) -> Option<Affine1> {
    match (lower, upper) {
        (Some(lo), Some(hi)) => Some(hi.sub(lo)),
        _ => None,
    }
}

/// `Option<Affine1>` を 16 バイトに詰めたもの (`None` は傾きを NaN で表す。実際の傾きは有限)。`Option` のままだと 24 バイト
#[derive(Clone, Copy)]
struct PackedAffine(Affine1);

impl PackedAffine {
    #[inline]
    fn new(a: Option<Affine1>) -> Self {
        debug_assert!(a.is_none_or(|a| !a.slope.is_nan()));
        PackedAffine(a.unwrap_or(Affine1 { base: 0.0, slope: f64::NAN }))
    }

    #[inline]
    fn get(self) -> Option<Affine1> {
        (!self.0.slope.is_nan()).then_some(self.0)
    }
}

/// 各列の [`hat_lower`]/[`hat_upper`] のキャッシュ。主ループ開始前に一度だけ
/// 作る。どれも `std.lb`/`std.ub` と `n_orig` だけで決まり `nb_status` に依存しないので、
/// 求解中に無効化する必要が無い(chuzr/chuzc の内側ループでの再計算を避ける)。幅は両側からその場で引く
/// (求解ごと・段階ごとに列の数だけ持つので、列の多い LP を並べて解くときに大きい。analysis/memtree_20261224/README.md)。
struct ColCache {
    sides: Vec<[PackedAffine; 2]>,
}

impl ColCache {
    fn from_sides(it: impl Iterator<Item = (Option<Affine1>, Option<Affine1>)>) -> Self {
        ColCache { sides: it.map(|(lo, up)| [PackedAffine::new(lo), PackedAffine::new(up)]).collect() }
    }

    /// 元問題(`M`-アフィン境界)のキャッシュ(再最適化の求解では [`ColTables`] が作り、持ち越す)。
    fn build(std: &StdForm, n_orig: usize) -> Self {
        Self::from_sides((0..std.n_total).map(|j| (hat_lower(std, n_orig, j), hat_upper(std, n_orig, j))))
    }

    /// 列 `j` の(`Lower` に置いたときの)下側の値。真の無限なら `None`。
    #[inline]
    fn lower(&self, j: usize) -> Option<Affine1> {
        self.sides[j][0].get()
    }

    /// 列 `j` の(`Upper` に置いたときの)上側の値。真の無限なら `None`。
    #[inline]
    fn upper(&self, j: usize) -> Option<Affine1> {
        self.sides[j][1].get()
    }

    /// 列 `j` の幅 `upper - lower`。どちらかが `None` なら `None`。
    #[inline]
    fn width(&self, j: usize) -> Option<Affine1> {
        let [lo, up] = self.sides[j];
        width_affine(lo.get(), up.get())
    }

    /// 照合用 ([`memlp_check`]): 全列の両側と幅のビット
    fn bits(&self) -> Vec<[Option<(u64, u64)>; 3]> {
        let b = |a: Option<Affine1>| a.map(|a| (a.base.to_bits(), a.slope.to_bits()));
        (0..self.sides.len()).map(|j| [b(self.lower(j)), b(self.upper(j)), b(self.width(j))]).collect()
    }

    /// 列ごとの「幅が真の無限か」。
    fn width_inf(&self) -> Vec<bool> {
        self.sides.iter().map(|[lo, up]| lo.get().is_none() || up.get().is_none()).collect()
    }

    /// 段階 A(傾き問題、論文の式 (7))の境界: 各側の `M` 係数だけを残す(`l^1 ∈ {-1, 0}`、
    /// `u^1 ∈ {0, 1}`、有限側は 0)。真の無限(不等式行のスラック)は無いまま。幅はちょうど
    /// 傾きチャネルの BFRT フリップ容量 `s_j` になる。
    fn slope_problem(orig: &ColCache) -> Self {
        let slope_only = |b: PackedAffine| b.get().map(|a| Affine1::new(0.0, a.slope));
        Self::from_sides(orig.sides.iter().map(|&[lo, up]| (slope_only(lo), slope_only(up))))
    }

    /// 段階 B(切片問題、論文の式 (8))の境界を、段階 A の最適な傾きベクトル `x^1`(基底は
    /// `x_b_slope`、非基底は `nb_status` の側の傾き)から作る。`x^1_j` がその側の傾き境界上に
    /// ある(`SLOPE_TOL` 以内)ときだけその側が切片(`l_j`、人工 `-M` なら 0)として残り、
    /// そうでなければ `x_j` は `M` の正の倍数だけ離れているので捨てる(`±inf`)。段階 B の間
    /// `x^1` は変わらない(論文の命題 7.2 (ii))ので境界も固定。`orig` に無い側に非基底状態が
    /// あれば `None`(このモジュールのピボットでは起きない)。
    fn intercept_problem(orig: &ColCache, nb_status: &[Option<NbStatus>], basis: &[usize], x_b_slope: &[f64]) -> Option<Self> {
        let n_total = orig.sides.len();
        // 段階 A の最適な傾きベクトル `x^1`(変数番号で添字付け)。
        let mut x1 = vec![0.0f64; n_total];
        for (j, s) in nb_status.iter().enumerate() {
            x1[j] = match s {
                None | Some(NbStatus::Zero) => 0.0,
                Some(NbStatus::Lower) => orig.lower(j)?.slope,
                Some(NbStatus::Upper) => orig.upper(j)?.slope,
            };
        }
        for (pos, &j) in basis.iter().enumerate() {
            x1[j] = x_b_slope[pos];
        }
        Some(Self::from_sides((0..n_total).map(|j| {
            (
                orig.lower(j).and_then(|lo| (x1[j] <= lo.slope + SLOPE_TOL).then_some(Affine1::new(lo.base, 0.0))),
                orig.upper(j).and_then(|hi| (x1[j] >= hi.slope - SLOPE_TOL).then_some(Affine1::new(hi.base, 0.0))),
            )
        })))
    }
}

/// 試作でない切り替え (analysis/memlp_20261224): 求解をまたいで持つ境界の表 ([`ColTables`]) を使うか。`ENOMOTO_LP_COLTABLES=0` で
/// 求解ごとに作り直す (A/B 用。どちらでも値はビット単位で同じ)
fn col_tables_on() -> bool {
    env_str!("ENOMOTO_LP_COLTABLES").is_none_or(|v| v != "0")
}

/// 照合 `ENOMOTO_LP_MEMLP_CHECK=1` (fuzz 用): 求解をまたいで持つ表を、一から作った表とビット単位で比べ、違えば止める
pub(crate) fn memlp_check() -> bool {
    env_str!("ENOMOTO_LP_MEMLP_CHECK").is_some_and(|v| v != "0")
}

/// [`memlp_check`] で、PRICE の密結果モードの選びを通常の並びでも確かめた反復の数 (2 の冪の回だけ stderr に出す)
static MEMLP_ORDER_CHECKS: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);

/// 列の境界 (`std.lb`・`std.ub`) と構造列の数だけで決まる表。分枝限定法の LP は求解の間に境界が少しの列しか変わらないので、
/// 求解をまたいで持ち、前に作ったときの境界と違う列だけを直す ([`ColTables::take`])。
struct ColTables {
    n_orig: usize,
    /// 表を作ったときの境界
    lb: Vec<f64>,
    ub: Vec<f64>,
    /// 列ごとの [`delta_of`] (スラックは `MSide::None`)
    delta: std::rc::Rc<Vec<MSide>>,
    /// 元問題の境界 ([`hat_lower`]・[`hat_upper`])
    orig: std::rc::Rc<ColCache>,
    /// 段階 A が空 (`x^1 = 0`) のときの切片問題の境界 ([`ColCache::intercept_problem`] で `x^1 = 0` としたもの): 有限の側だけが残る
    zero_b: std::rc::Rc<ColCache>,
    /// [`ColCache::width_inf`] (`zero_b` の)
    zero_b_width_inf: std::rc::Rc<Vec<bool>>,
}

thread_local! {
    /// 前の再最適化の求解で使った表 (1 つだけ)。使っている間も置いておく (`Rc` を写して渡す)
    static COL_TABLES: std::cell::RefCell<Option<Box<ColTables>>> = const { std::cell::RefCell::new(None) };
}

/// 元問題の境界 ([`ColTables::orig`]) の引き方。再最適化の求解では求解をまたいで持つ表を引く。1 回だけの求解では表を持たず
/// (列ごとに 32 B。thk_63 で 395 MB。analysis/memlp_20270101)、1 列ずつはその場で計算し、全列が要る所 (局面の切り替えと仕上げ) だけで作る。
/// どちらも値はビット単位で同じ
enum OrigBounds<'a> {
    Kept(std::rc::Rc<ColCache>),
    OnDemand { std: &'a StdForm, n_orig: usize },
}

impl OrigBounds<'_> {
    #[inline]
    fn lower(&self, j: usize) -> Option<Affine1> {
        match self {
            OrigBounds::Kept(c) => c.lower(j),
            OrigBounds::OnDemand { std, n_orig } => PackedAffine::new(hat_lower(std, *n_orig, j)).get(),
        }
    }

    #[inline]
    fn upper(&self, j: usize) -> Option<Affine1> {
        match self {
            OrigBounds::Kept(c) => c.upper(j),
            OrigBounds::OnDemand { std, n_orig } => PackedAffine::new(hat_upper(std, *n_orig, j)).get(),
        }
    }

    /// 全列の表
    fn table(&self) -> std::rc::Rc<ColCache> {
        match self {
            OrigBounds::Kept(c) => c.clone(),
            OrigBounds::OnDemand { std, n_orig } => ColCache::build(std, *n_orig).into(),
        }
    }
}

impl ColTables {
    /// 列 `j` の表の値: (delta, 元の下・上, 切片の下・上)
    #[inline]
    #[allow(clippy::type_complexity)]
    fn column(std: &StdForm, n_orig: usize, j: usize) -> (MSide, [PackedAffine; 2], [PackedAffine; 2]) {
        let delta = if j < n_orig { delta_of(std, j) } else { MSide::None };
        let (lo, up) = (hat_lower(std, n_orig, j), hat_upper(std, n_orig, j));
        // `x^1_j = 0` のときの [`ColCache::intercept_problem`] と同じ式
        let blo = lo.and_then(|v| (0.0 <= v.slope + SLOPE_TOL).then_some(Affine1::new(v.base, 0.0)));
        let bup = up.and_then(|v| (0.0 >= v.slope - SLOPE_TOL).then_some(Affine1::new(v.base, 0.0)));
        (delta, [lo, up].map(PackedAffine::new), [blo, bup].map(PackedAffine::new))
    }

    /// `keep` が偽なら、求解をまたいで持つときだけ要るもの (境界の控えと `orig`) を空にする
    fn build(std: &StdForm, n_orig: usize, keep: bool) -> Self {
        let n = std.n_total;
        let new_cache = |n: usize| ColCache { sides: Vec::with_capacity(n) };
        let (mut delta, mut orig, mut zb, mut inf) = (Vec::with_capacity(n), new_cache(if keep { n } else { 0 }), new_cache(n), Vec::with_capacity(n));
        for j in 0..n {
            let (d, o, b) = Self::column(std, n_orig, j);
            delta.push(d);
            if keep {
                orig.sides.push(o);
            }
            zb.sides.push(b);
            inf.push(zb.width(j).is_none());
        }
        let held = |v: &[f64]| if keep { v[..n].to_vec() } else { Vec::new() };
        ColTables { n_orig, lb: held(&std.lb), ub: held(&std.ub), delta: delta.into(), orig: orig.into(), zero_b: zb.into(), zero_b_width_inf: inf.into() }
    }

    /// 持っている表を今の境界に合わせる。大きさが違うか、前の求解がまだ表を使っていれば偽 (作り直す)。
    fn refresh(&mut self, std: &StdForm, n_orig: usize) -> bool {
        use std::rc::Rc;
        if self.n_orig != n_orig || self.lb.len() != std.n_total {
            return false;
        }
        let (Some(delta), Some(orig), Some(zb), Some(inf)) =
            (Rc::get_mut(&mut self.delta), Rc::get_mut(&mut self.orig), Rc::get_mut(&mut self.zero_b), Rc::get_mut(&mut self.zero_b_width_inf))
        else {
            return false;
        };
        // 変わる列は少ないので、塊ごとにビットの違いの和を取り (SIMD で比べられる)、違いのある塊だけ列ごとに見る
        const CHUNK: usize = 16;
        let diff = |a: &[f64], b: &[f64]| a.iter().zip(b).fold(0u64, |s, (x, y)| s | (x.to_bits() ^ y.to_bits()));
        let n = std.n_total;
        let (new_lb, new_ub) = (&std.lb[..n], &std.ub[..n]);
        for s in (0..n).step_by(CHUNK) {
            let r = s..(s + CHUNK).min(n);
            if diff(&self.lb[r.clone()], &new_lb[r.clone()]) | diff(&self.ub[r.clone()], &new_ub[r.clone()]) == 0 {
                continue;
            }
            for j in r {
                let (l, u) = (new_lb[j], new_ub[j]);
                if self.lb[j].to_bits() == l.to_bits() && self.ub[j].to_bits() == u.to_bits() {
                    continue;
                }
                (self.lb[j], self.ub[j]) = (l, u);
                let (d, o, b) = Self::column(std, n_orig, j);
                delta[j] = d;
                orig.sides[j] = o;
                zb.sides[j] = b;
                inf[j] = zb.width(j).is_none();
            }
        }
        true
    }

    /// 今の境界の表。`keep` (再最適化の求解) なら求解をまたいで持つ表を直して使う。大きな LP を 1 回だけ解くときは持たない (メモリを残さない)。
    #[allow(clippy::type_complexity)]
    fn take(std: &StdForm, n_orig: usize, keep: bool) -> (std::rc::Rc<Vec<MSide>>, OrigBounds<'_>, std::rc::Rc<ColCache>, std::rc::Rc<Vec<bool>>) {
        let keep = keep && col_tables_on();
        let mut t = COL_TABLES.with(|c| c.borrow_mut().take()).filter(|_| keep);
        if !t.as_mut().is_some_and(|t| t.refresh(std, n_orig)) {
            t = Some(Box::new(Self::build(std, n_orig, keep)));
        } else if memlp_check() {
            let (a, b) = (t.as_ref().unwrap(), Self::build(std, n_orig, true));
            let same_c = |x: &ColCache, y: &ColCache| x.bits() == y.bits();
            assert!(
                *a.delta == *b.delta && same_c(&a.orig, &b.orig) && same_c(&a.zero_b, &b.zero_b) && *a.zero_b_width_inf == *b.zero_b_width_inf,
                "MEMLP CHECK: reused column tables differ from freshly built ones"
            );
        }
        let t = t.unwrap();
        let orig = if keep { OrigBounds::Kept(t.orig.clone()) } else { OrigBounds::OnDemand { std, n_orig } };
        let r = (t.delta.clone(), orig, t.zero_b.clone(), t.zero_b_width_inf.clone());
        if keep {
            COL_TABLES.with(|c| *c.borrow_mut() = Some(t));
        }
        r
    }
}

/// 傾き・切片二段解法の本体(論文 6 節・7 節、Algorithm 1)。数値の `M` を固定せずに、`M` 切り詰め問題で
/// 主実行可能な状態(段階 A: 傾き問題 → 段階 B: 切片問題)に到達し、その後
/// [`finish`] で終了判定・cleanup・真の境界での仕上げを行う。
///
/// 引数: `std` は presolve 後の標準形 LP(連結成分 1 つ分)、`opts` は LP オプション
/// (`distinguish_infeasible_unbounded` が偽なら `z^1 < 0` の時点で
/// `InfeasibleOrUnbounded` を返す)。戻り値 `None` は「到達しないはず」の数値的破綻や
/// 反復上限到達で、呼び出し側が `Status::NotSolved` として報告する。
///
/// 再分解が特異基底で失敗して `None` になったときだけ、`safe_pivot` を有効にして最初から
/// 1 回だけ解き直す(`STUCK_ROW_MIN_PIVOT` 参照)。通常の求解が成功する問題では
/// 経路は変わらず、数値的に破綻した求解だけを救済する。
pub fn solve_slope_intercept_dual(std: &StdForm, opts: &crate::types::LpOptions) -> Option<SimplexResult> {
    if let Some(r) = sing_ab(std, opts) {
        return r;
    }
    // 解き直しの印と費用摂動の設定はスレッドローカル。成分を並列に解くと、外側の求解が印を立ててから読むまでの間に
    // 同じスレッドが別の成分の求解を丸ごと実行 (rayon の仕事の盗み) し、その入口で印が消える。入口の値を出口で戻す。
    let saved = (SINGULAR_BAILOUT.with(|f| f.get()), RESTART_BAILOUT.with(|f| f.get()), super::full_cost_perturbation());
    let res = solve_slope_intercept_dual_retrying(std, opts);
    SINGULAR_BAILOUT.with(|f| f.set(saved.0));
    RESTART_BAILOUT.with(|f| f.set(saved.1));
    super::set_full_cost_perturbation(saved.2);
    res
}

/// [`solve_slope_intercept_dual`] の本体 (破綻したときの解き直しを含む)。
fn solve_slope_intercept_dual_retrying(std: &StdForm, opts: &crate::types::LpOptions) -> Option<SimplexResult> {
    SINGULAR_BAILOUT.with(|f| f.set(false));
    RESTART_BAILOUT.with(|f| f.set(false));
    // 与えられた基底から始める求解 ([`solve_slope_intercept_dual_from_basis`]) は、1 回目が基底を取り出して消すので、
    // 解き直しのために写しを取っておく。
    let warm = WARM_BASIS.with(|w| w.borrow().clone());
    // 試作 `ENOMOTO_SIMPLEX_RETRY_KEEP_HINT=1` (既定では使わない。analysis/rootlp_ipm_fail_20261105.md): 非基底の向きの希望
    // ([`set_warm_nb`]) も 1 回目が取り出して消すので、写しを取っておき、同じ基底からの解き直しにも渡す。momentum1 の根の LP の
    // クロスオーバーの仕上げ: 主単体法が破綻した後の解き直しで向きが捨てられ、主実行不能 2 本の基底から主実行不能 6,190 本になっていた。
    let warm_nb = env_str!("ENOMOTO_SIMPLEX_RETRY_KEEP_HINT").is_some_and(|v| v != "0").then(|| WARM_NB.with(|w| w.borrow().clone())).flatten();
    let res = solve_slope_intercept_dual_with(std, opts, false);
    let singular = SINGULAR_BAILOUT.with(|f| f.get());
    let uncertified = RESTART_BAILOUT.with(|f| f.get());
    if res.is_some() || !(singular || uncertified) {
        return res;
    }
    // `ENOMOTO_SIMPLEX_RETRY_EXTSTOP=1` (analysis/lpstall_20261228/stall.md の 9 節、既定は切): 1 回目が呼び手の打ち切り (反復の上限・目的値・時刻・止めの合図) で終わっていれば、
    // 破綻ではないので解き直さない。途中で特異になって巻き戻しで直った求解は `SINGULAR_BAILOUT` が立ったまま残るので、その後に打ち切られた求解もここに来る
    let stop1 = EXT_CTRL.with(|x| x.get()).map_or(ExtStop::None, |_| EXT_STOP.with(|x| x.get()));
    if stop1 != ExtStop::None || crate::cancel::is_cancelled() {
        let skip = env_def!("ENOMOTO_SIMPLEX_RETRY_EXTSTOP", "0").is_some_and(|v| v != "0");
        if env_str!("ENOMOTO_DIAG_RETRYEXT").is_some() {
            eprintln!("RETRYEXT m {} stop {stop1:?} singular {singular} uncertified {uncertified} {}", std.n_rows, if skip { "skipped" } else { "retried" });
        }
        if skip {
            return res;
        }
    }
    // `ENOMOTO_MIP_OVERRUN3` の `l` (既定、2026-11-22 から。analysis/mittelmann_ready_20261103/overrun.md・analysis/shelved_20261122): 1 回目の後で期限 (`ExtControl` の時刻の上限、
    // スレッドの期限) を過ぎているか止めの合図が立っていれば解き直さない (結論なしで返す。呼び出し側は期限で止まったのと同じに扱う)。
    // sorrell3 の根の LP は期限の後にこの解き直しを始め、最初の LU 分解 (`warm_start_basis`) に数秒かかっていた
    if env_def!("ENOMOTO_MIP_OVERRUN3", "ild").is_some_and(|v| v.contains('l')) {
        let past = EXT_CTRL.with(|x| x.get()).and_then(|c| c.deadline).is_some_and(|d| std::time::Instant::now() >= d)
            || crate::cancel::deadline_passed()
            || crate::cancel::halted();
        if past {
            if EXT_CTRL.with(|x| x.get()).is_some() {
                EXT_STOP.with(|x| x.set(ExtStop::TimeLimit));
            }
            if env_str!("ENOMOTO_MIP_LOG").is_some() {
                eprintln!("MIP: OVERRUN3: dual simplex {} bailout after the deadline; not retrying", if uncertified { "broken-basis/max-iters" } else { "singular-basis" });
            }
            return res;
        }
    }
    if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
        eprintln!("DEBUG_EXT: {} bailout, retrying with safe_pivot and full cost perturbation", if uncertified { "broken-basis/max-iters" } else { "singular-basis" });
    }
    crate::phase_timing::mark("retry");
    // 作業 #8 対処 5: 解き直しでは費用摂動を既定の大きさに戻す (試験用の縮小 `ENOMOTO_T_PERTURB_*FACTOR` を無視する。
    // 既定の設定では摂動は変わらない)。
    super::set_full_cost_perturbation(true);
    // 与えられた基底から始めた求解なら、まず同じ基底から解き直す (`ENOMOTO_T_DUAL_RETRY_WARM`、既定 1。0 で従来どおりスラックの
    // 基底から)。その基底からも破綻したら、スラックの基底から解き直す。従来は 1 回目が基底を消していたので、解き直しは
    // 常にスラックの基底からになり、クロスオーバーの仕上げ (cont11: 主実行不能の行 10,456) がスラックの基底 (79,201 行) から
    // 解き直して 900 秒で終わらなかった。
    if let Some(wb) = warm.filter(|_| tunable!("ENOMOTO_T_DUAL_RETRY_WARM", 1u8, u8) != 0) {
        SINGULAR_BAILOUT.with(|f| f.set(false));
        RESTART_BAILOUT.with(|f| f.set(false));
        WARM_BASIS.with(|w| *w.borrow_mut() = Some(wb));
        if let Some(h) = &warm_nb {
            WARM_NB.with(|w| *w.borrow_mut() = Some(h.clone()));
        }
        let res = solve_slope_intercept_dual_with(std, opts, true);
        WARM_NB.with(|w| *w.borrow_mut() = None);
        WARM_BASIS.with(|w| *w.borrow_mut() = None);
        let failed = SINGULAR_BAILOUT.with(|f| f.get()) || RESTART_BAILOUT.with(|f| f.get());
        if res.is_some() || !failed {
            super::set_full_cost_perturbation(false);
            return res;
        }
        if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
            eprintln!("DEBUG_EXT: retry from the given basis also bailed out, retrying from the slack basis");
        }
    }
    let res = solve_slope_intercept_dual_with(std, opts, true);
    super::set_full_cost_perturbation(false);
    res
}

/// [`solve_slope_intercept_dual`] の本体。`safe_pivot` が真なら、updateVerify で破棄された直後の行を
/// 再試行するとき、より大きなピボット候補があれば極小ピボットを避ける(`STUCK_ROW_MIN_PIVOT` 参照)。
fn solve_slope_intercept_dual_with(std: &StdForm, opts: &crate::types::LpOptions, safe_pivot: bool) -> Option<SimplexResult> {
    // 行数が `SPARSE_PATH_MIN_M` 以上なら新しい疎経路を含む実体 (`BIG = true`)、未満なら元の経路の
    // コードだけの実体を使う (小さな問題のホット経路のコード量・配置を変えないため。
    // `sparse_lu::sparse_path_min_m` 参照)。どちらも結果はビット一致 (`m >= 10,000` でゲートした
    // 経路変更は `BIG` の中にある)。
    if std.n_rows >= sparse_lu::sparse_path_min_m() {
        solve_slope_intercept_dual_impl::<true>(std, opts, safe_pivot)
    } else {
        solve_slope_intercept_dual_impl::<false>(std, opts, safe_pivot)
    }
}

/// 双対単体法の主ループと仕上げの段 ([`polish_with_true_bounds`]) が共有する摂動済み費用。
///
/// `super::perturb_costs` の出力のうち、スラック列 (`n_orig..n_total`) だけを真の (0 の) 費用に
/// 戻す: スラックを摂動すると全スラック基底でも `y = B^-T c_B` が非ゼロになり、`active_cost` の
/// 符号で置く `crash` が双対実行不能から始まってしまう。摂動しなければ開始時 `y = 0` で crash は
/// 構成上双対実行可能。polish も同じ費用を使わないと、主ループが最適と判断した基底が polish の
/// 費用では (スラックの摂動の分だけ) 双対実行不能になりうる。
fn dual_active_costs(std: &StdForm) -> Vec<f64> {
    let n_orig = std.n_total - std.n_rows;
    let mut active_cost = super::perturb_costs(std);
    for j in n_orig..std.n_total {
        active_cost[j] = std.c[j];
    }
    active_cost
}

thread_local! {
    /// [`node_perturb_criterion`] の結果のキャッシュ (行列の識別子 [`set_price_key`]、構造列の数、結果)。
    static NODE_PERTURB_CACHE: std::cell::Cell<Option<(u64, usize, bool)>> = const { std::cell::Cell::new(None) };
}

/// 費用の摂動の判定 (`NODELP_PERTURB` の `p`): 構造列の費用の絶対値の種類の数 (0 を含む) の 4 倍が構造列の数以下か
/// (CLP `ClpSimplexDual::perturb` の「number * 4 > numberColumns なら摂動しない」)。行列の識別子 `key` があれば
/// 同じ識別子の間は結果を使い回す (分枝限定法の LP は行列を作り直すまで費用も同じ)。
fn node_perturb_criterion(std: &StdForm, key: Option<u64>) -> bool {
    let n_orig = std.n_total - std.n_rows;
    if let (Some(k), Some((ck, cn, r))) = (key, NODE_PERTURB_CACHE.with(|c| c.get())) {
        if k == ck && cn == n_orig {
            return r;
        }
    }
    let mut v: Vec<u64> = std.c[..n_orig].iter().map(|c| c.abs().to_bits()).collect();
    v.sort_unstable();
    v.dedup();
    let r = v.len() * 4 <= n_orig;
    if let Some(k) = key {
        NODE_PERTURB_CACHE.with(|c| c.set(Some((k, n_orig, r))));
    }
    r
}

/// PRICE 専用の `A` の行優先コピー (列添字 `u32` の SoA 形式)。
///
/// HiGHS の行方向分割 PRICE 行列と同じく、各行の価格付けする要素 (非基底で固定でない列) を
/// `[start[i], nb_end[i])` に、残り (基底列と固定列) をその後ろに置き、基底交換のたびに境界をまたいで入れ替える。
/// `price_nonbasic_only` でない旧経路では固定列を除いた行全体を置き、`nb_end` は行末 (索引は空)。
/// 索引: `col_entry_start[j]` は列 `j` の `std.cols` 要素順での開始位置、`pos_of_col_entry[col_entry_start[j] + k]`
/// は `std.cols.col(j)[k]` の行列内の位置、`entry_of_price[p]` はその逆写像。
struct PriceMat {
    start: Vec<usize>,
    col: Vec<u32>,
    val: Vec<f64>,
    nb_end: Vec<usize>,
    col_entry_start: Vec<usize>,
    pos_of_col_entry: Vec<u32>,
    entry_of_price: Vec<u32>,
    /// 列 `j` の要素が今 `[start[i], nb_end[i])` の側 (価格付けする側) にあるか。基底交換・巻き戻しで要素を動かすたびに書く。
    /// [`Self::repartition`] が列ごとに行列の中の位置を引かずに、変わった列を順読みで見つけるためのもの
    in_nb: Vec<bool>,
}

impl PriceMat {
    /// 列 `j` を価格付けするか (非基底で固定でない)。
    fn priced(std: &StdForm, nb_status: &[Option<NbStatus>], j: usize) -> bool {
        nb_status[j].is_some() && std.lb[j] != std.ub[j]
    }

    fn build(std: &StdForm, nb_status: &[Option<NbStatus>], nonbasic_only: bool) -> Option<PriceMat> {
        crate::ticks::lp_touch(crate::ticks::LT_SETUP, std.n_total + std.rows.nnz());
        let m = std.n_rows;
        let n_total = std.n_total;
        let mut start: Vec<usize> = Vec::with_capacity(m + 1);
        let mut col: Vec<u32> = Vec::with_capacity(std.rows.nnz());
        let mut val: Vec<f64> = Vec::with_capacity(std.rows.nnz());
        let mut nb_end: Vec<usize> = Vec::with_capacity(m);
        let mut col_entry_start: Vec<usize> = Vec::new();
        let mut entry_of_price: Vec<u32> = Vec::new();
        // 各要素の `std.cols` 要素番号を列ごとのカーソルで求める (行は昇順に訪れるので、行ソート済みの列では
        // カーソルが常に一致位置にある)。
        let mut cursor: Vec<u32> = Vec::new();
        if nonbasic_only {
            col_entry_start.reserve(n_total + 1);
            col_entry_start.push(0);
            for j in 0..n_total {
                col_entry_start.push(col_entry_start[j] + std.cols.col(j).len());
            }
            cursor = vec![0; n_total];
            entry_of_price.reserve(std.rows.nnz());
        }
        start.push(0);
        for i in 0..m {
            if nonbasic_only {
                for want_priced in [true, false] {
                    for &(j, v) in std.rows.row(i) {
                        if Self::priced(std, nb_status, j) != want_priced {
                            continue;
                        }
                        col.push(u32::try_from(j).ok()?);
                        val.push(v);
                        let c = std.cols.col(j);
                        let cur = cursor[j] as usize;
                        let k = if cur < c.len() && c[cur].0 == i { cur } else { c.iter().position(|&(r, _)| r == i)? };
                        cursor[j] = (k + 1) as u32;
                        entry_of_price.push(u32::try_from(col_entry_start[j] + k).ok()?);
                    }
                    if want_priced {
                        nb_end.push(col.len());
                    }
                }
            } else {
                for &(j, v) in std.rows.row(i) {
                    if std.lb[j] == std.ub[j] {
                        continue;
                    }
                    col.push(u32::try_from(j).ok()?);
                    val.push(v);
                }
                nb_end.push(col.len());
            }
            start.push(col.len());
        }
        let mut pos_of_col_entry: Vec<u32> = Vec::new();
        if nonbasic_only {
            pos_of_col_entry = vec![u32::MAX; col_entry_start[n_total]];
            for (p, &e) in entry_of_price.iter().enumerate() {
                pos_of_col_entry[e as usize] = p as u32;
            }
        }
        let in_nb: Vec<bool> = if nonbasic_only { (0..n_total).map(|j| Self::priced(std, nb_status, j)).collect() } else { Vec::new() };
        Some(PriceMat { start, col, val, nb_end, col_entry_start, pos_of_col_entry, entry_of_price, in_nb })
    }

    /// 前回の求解の行列がこの標準形 (同じ行列) に使える形か。
    fn fits(&self, std: &StdForm) -> bool {
        let nnz = std.rows.nnz();
        self.start.len() == std.n_rows + 1
            && self.nb_end.len() == std.n_rows
            && self.col.len() == nnz
            && self.col_entry_start.len() == std.n_total + 1
            && self.col_entry_start[std.n_total] == nnz
            && self.pos_of_col_entry.len() == nnz
            && self.in_nb.len() == std.n_total
    }

    /// 価格付けする列の集合を `nb_status` と今の境界に合わせる (変わった列の要素だけを境界をまたいで入れ替える)。
    fn repartition(&mut self, std: &StdForm, nb_status: &[Option<NbStatus>]) {
        if memlp_check() {
            // 照合: 印が、行列の中の位置から求めた側と同じか (空の列は見ない)
            for j in 0..std.n_total {
                let Some(&(i0, _)) = std.cols.col(j).first() else { continue };
                let cur = (self.pos_of_col_entry[self.col_entry_start[j]] as usize) < self.nb_end[i0];
                assert!(cur == self.in_nb[j], "MEMLP CHECK: PriceMat::in_nb differs at column {j} (position says {cur})");
            }
        }
        for j in 0..std.n_total {
            let want = Self::priced(std, nb_status, j);
            if self.in_nb[j] == want {
                continue;
            }
            self.in_nb[j] = want;
            let c = std.cols.col(j);
            for (k, &(i, _)) in c.iter().enumerate() {
                let pos = self.pos_of_col_entry[self.col_entry_start[j] + k] as usize;
                let to = if want { self.nb_end[i] } else { self.nb_end[i] - 1 };
                self.col.swap(pos, to);
                self.val.swap(pos, to);
                self.entry_of_price.swap(pos, to);
                self.pos_of_col_entry[self.entry_of_price[pos] as usize] = pos as u32;
                self.pos_of_col_entry[self.entry_of_price[to] as usize] = to as u32;
                if want {
                    self.nb_end[i] += 1;
                } else {
                    self.nb_end[i] -= 1;
                }
            }
        }
    }
}

/// 求解の終わりに (どの出口でも) PRICE 行列を次の求解のために残す。
struct PriceGuard {
    key: Option<u64>,
    pm: PriceMat,
}

impl Drop for PriceGuard {
    fn drop(&mut self) {
        if let Some(k) = self.key {
            let pm = std::mem::replace(&mut self.pm, PriceMat { start: Vec::new(), col: Vec::new(), val: Vec::new(), nb_end: Vec::new(), col_entry_start: Vec::new(), pos_of_col_entry: Vec::new(), entry_of_price: Vec::new(), in_nb: Vec::new() });
            PRICE_CACHE.with(|c| *c.borrow_mut() = Some(Box::new((k, pm))));
        }
    }
}

thread_local! {
    /// 次からの求解の行列の識別子 ([`set_price_key`])。
    static PRICE_KEY: std::cell::Cell<Option<u64>> = const { std::cell::Cell::new(None) };
    /// 前回の求解の終わりの PRICE 行列 (識別子つき)。
    static PRICE_CACHE: std::cell::RefCell<Option<Box<(u64, PriceMat)>>> = const { std::cell::RefCell::new(None) };
}

/// 次からの求解の制約行列の識別子を設定する (分枝限定法の LP が行列を作り直すたびに新しい値を渡す)。
/// 同じ識別子の求解の間では PRICE 用の行優先コピーを使い回す。`None` で使い回さない。
pub(crate) fn set_price_key(key: Option<u64>) {
    PRICE_KEY.with(|k| k.set(key));
}

/// [`solve_slope_intercept_dual_with`] の本体。`BIG` は新しい疎経路 (stormG2 報告 §4 の策) を使うか。
fn solve_slope_intercept_dual_impl<const BIG: bool>(std: &StdForm, opts: &crate::types::LpOptions, safe_pivot: bool) -> Option<SimplexResult> {
    let _tk = crate::mip::tkscan::span2("dual");
    crate::ticks::lp_touch(crate::ticks::LT_SETUP, std.n_total + std.n_rows);
    // `ENOMOTO_T_DUAL_RANGE_CHECK=6`・`=8` ([`polish_with_true_bounds`]): 反転するまでの手間を測る起点
    if matches!(tunable!("ENOMOTO_T_DUAL_RANGE_CHECK", 1usize, usize), 6 | 8) {
        DUAL_T0.with(|c| c.set(crate::ticks::total_quiet()));
    }
    let mut drop_watch = super::DropWatch::new(false);
    // 試し分解がピボットを特異として却下したら、この求解の残りは安全モードにする(下の
    // `pivot_makes_singular` 参照)。
    let mut safe_pivot = safe_pivot;
    xprof("outside");
    struct ImplDone;
    impl Drop for ImplDone {
        fn drop(&mut self) {
            xprof("impl_drop");
        }
    }
    let _impl_done = ImplDone;
    // 全列数(構造列+スラック列)、行数、構造列数。スラック列は `n_orig..n_total`。
    let n_total = std.n_total;
    let m = std.n_rows;
    let n_orig = n_total - m;

    // コスト摂動([`dual_active_costs`])。`d` の増分維持と `crash` はこの摂動済みコストに基づく。
    // 再最適化の近道 (`FAST_REOPT`) では摂動しない (下で真の費用に置き換えるので計算も省く)
    let fast_reopt_req = FAST_REOPT.with(|f| f.get()) && WARM_BASIS.with(|w| w.borrow().is_some());
    let mut active_cost = if fast_reopt_req { std.c.clone() } else { dual_active_costs(std) };

    // `delta[j]`: 列 `j` の `M` 追跡側([`delta_of`] 参照。現在は S 制限なしで、片側非有界・
    // 自由な構造列をすべてフラグする)。スラック列は常に `MSide::None`。
    xprof("s_cost");
    // 再最適化の求解では、下の境界の表と一緒に前の求解のものを直して使う ([`ColTables`])。
    let (delta, cache_orig, zero_b, zero_b_width_inf) = ColTables::take(std, n_orig, fast_reopt_req);
    xprof("s_delta");
    // `cache_orig`: 真の `M`-アフィン境界(`hat_l`, `hat_u`)。`finish` の cleanup と `m == 0`
    // の近道で使う。主ループ自体は現在の段階が解く問題の境界 `cache` で動く([`Phase`] 参照)。
    xprof("s_cache");
    // 現在の段階。既定は段階 A から始める(`ENOMOTO_LEX_EXTENDED=1` で旧来の単一ループ `Lex`)。
    let mut phase = if env_str!("ENOMOTO_LEX_EXTENDED").is_some_and(|v| v != "0") { Phase::Lex } else { Phase::A };

    if m == 0 {
        // 制約が無い: 各列を(摂動済み)コストの符号が好む側に置く。その側が真の `M` 側で
        // コストが非ゼロなら非有界。
        let mut x = vec![0.0; n_total];
        let orig = cache_orig.table();
        for j in 0..n_orig {
            let status = if active_cost[j] >= -TOL { NbStatus::Lower } else { NbStatus::Upper };
            let val = nb_value_affine(&orig, status, j)?;
            if val.slope != 0.0 && active_cost[j].abs() > TOL {
                crate::phase_timing::mark("trivial_unbounded");
                return Some(SimplexResult { status: Status::Unbounded, x: None });
            }
            x[j] = val.base;
        }
        record_duals(std, &[]);
        return Some(SimplexResult { status: Status::Optimal, x: Some(x) });
    }

    // 基底(行位置 → 変数番号)。初期は全スラック基底。
    let slack_basis = || -> (Vec<usize>, Vec<Option<usize>>) {
        let mut pos = vec![None; n_total];
        for (k, p) in pos[n_orig..].iter_mut().enumerate() {
            *p = Some(k);
        }
        ((n_orig..n_total).collect(), pos)
    };
    // `basis_pos`: 変数番号 → 基底位置(非基底なら `None`)。近道では下の warm start が決めるので作らない (失敗したら作る)
    let (mut basis, mut basis_pos) = if fast_reopt_req { (Vec::new(), Vec::new()) } else { slack_basis() };
    // 非基底変数の状態(`Lower`/`Upper`/`Zero`、基底変数は `None`)。コスト符号による crash で初期化。
    // 近道では基底と非基底の位置を warm start が決めるので crash を省く (warm start に失敗したら作る)
    let mut nb_status: Vec<Option<NbStatus>> = if fast_reopt_req { Vec::new() } else { crash(std, &active_cost, n_orig) };
    // 与えられた基底からの開始 ([`solve_slope_intercept_dual_from_basis`]、クロスオーバーの仕上げ)。
    // 再最適化の近道 (分枝限定法の warm start): 費用を摂動せず真の費用で局面 B だけを回し、最適になったら
    // cleanup と polish を通さずにその基底の解を返す (費用のずらしが起きなかった場合だけ、`fast_finish`)。
    xprof("s_crash");
    let fast_reopt = fast_reopt_req;
    // warm start が計算した被約費用 (ずらした列は 0)。主ループの最初の `fresh_d_into` を省くのに使う。
    let mut warm_d: Vec<f64> = Vec::new();
    let warm_started = WARM_BASIS.with(|w| w.borrow_mut().take()).is_some_and(|wb| {
        warm_start_basis(std, n_orig, &wb, &mut active_cost, &mut basis, &mut basis_pos, &mut nb_status, &mut warm_d)
    });
    if !warm_started && WARM_SING_ARMED.with(|c| c.get()) && SINGULAR_BAILOUT.with(|f| f.get()) {
        // 渡した基底が特異: 全スラック基底からは始めずに呼び出し側 (`mip_lp` の基底の控え) へ返す
        SINGULAR_BAILOUT.with(|f| f.set(false));
        WARM_SING_HIT.with(|c| c.set(true));
        return None;
    }
    let nl_diag = nodelp_diag();
    if nl_diag {
        NODELP_REC.with(|c| c.set([0; 8]));
        nodelp_set(0, warm_started as u32);
        if warm_started {
            nodelp_set(2, (0..n_total).filter(|&j| active_cost[j] != std.c[j]).count() as u32);
        }
    }
    if fast_reopt && !warm_started {
        // warm start に失敗: 通常の開始 (摂動した費用と crash) に戻す
        active_cost = dual_active_costs(std);
        (basis, basis_pos) = slack_basis();
        nb_status = crash(std, &active_cost, n_orig);
    }
    // 実験的機能(既定オフ、`refine_zero_cost_placement` 参照)。
    if env_str!("ENOMOTO_CRASH_ZERO_COST_PLACEMENT").is_some_and(|v| v != "0") {
        refine_zero_cost_placement(std, &mut active_cost, &mut nb_status, n_orig);
    }
    // 段階 A が空になる場合: crash がどの非基底列も `M` 側に置かなければ(`S = empty`)、
    // 全スラック基底で `x^1 = 0` がすでに傾き問題の最適なので、段階 A を飛ばして元の境界で
    // 段階 B から始める。`cache`: 現在の段階が解く問題の列境界。
    xprof("s_warm");
    // `nb_at_inf`: 真の無限の側 (スラックだけ) に置かれた非基底列があるか
    let mut nb_at_inf = false;
    let mut cache: std::rc::Rc<ColCache> = if phase == Phase::A
        && nb_status.iter().enumerate().all(|(j, s)| {
            let side = match s {
                Some(NbStatus::Lower) => cache_orig.lower(j),
                Some(NbStatus::Upper) => cache_orig.upper(j),
                Some(NbStatus::Zero) | None => return true,
            };
            nb_at_inf |= side.is_none();
            side.map_or(true, |a| a.slope == 0.0)
        })
    {
        phase = Phase::B;
        if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
            eprintln!("DEBUG_EXT: stage A skipped (S empty)");
        }
        crate::phase_timing::mark("stage_a_skipped");
        // 段階 A が空 (`x^1 = 0`、`z^1 = 0`): 全スラック基底の双対 `y = 0` が双対実行可能。
        if STOP_AFTER_STAGE_A.with(|f| f.get()) {
            STAGE_A_OUT.with(|o| *o.borrow_mut() = Some(StageA::DualFeasible { y: vec![0.0; m] }));
            return Some(SimplexResult { status: Status::NotSolved, x: None });
        }
        // `x^1 = 0` の切片問題の境界 (`zero_b`)。非基底列が真の無限の側 (スラックだけ) に置かれていれば、[`ColCache::intercept_problem`] と同じく抜ける
        if nb_at_inf {
            return None;
        }
        if memlp_check() {
            let c = ColCache::intercept_problem(&cache_orig.table(), &nb_status, &basis, &vec![0.0; m])?;
            assert!(
                c.bits() == zero_b.bits(),
                "MEMLP CHECK: intercept bounds for x^1 = 0 differ from intercept_problem"
            );
        }
        zero_b.clone()
    } else {
        match phase {
            Phase::A => ColCache::slope_problem(&cache_orig.table()).into(),
            _ => cache_orig.table(),
        }
    };
    if nl_diag {
        nodelp_set(5, (phase != Phase::B) as u32);
    }
    // `cache.width(j).is_none()`(幅が真の無限)を 1 列 1 バイトで持つ。chuzc1 の停止候補判定用。
    let mut width_inf: std::rc::Rc<Vec<bool>> = if std::rc::Rc::ptr_eq(&cache, &zero_b) { zero_b_width_inf } else { std::rc::Rc::new(cache.width_inf()) };
    drop(zero_b);

    // この求解のピボット閾値の段階的引き上げを既定値から始める(スレッドローカルなので
    // 前の求解が上げた閾値を引き継がないようリセットする)。
    sparse_lu::reset_pivot_threshold();
    // 現基底の LU 分解(Forrest-Tomlin 更新付き)。
    xprof("setup1");
    let lu_checked = WARM_LU_CHECKED.with(|c| c.replace(false)) && env_str!("ENOMOTO_SIMPLEX_WARM_LU_RECHECK").is_none_or(|v| v == "0");
    // `lu_fresh`: この求解の始めに基底を一から分解した (前の分解を使わない) か ([`lpp_dse_exact`] の使い回しの条件)
    let mut lu_fresh = false;
    let mut lu = match WARM_LU.with(|w| w.borrow_mut().take()) {
        Some(l) if warm_started && (lu_checked || warm_lu_matches(std, &basis, &l)) => *l,
        _ => {
            lu_fresh = true;
            refactorize(std, &basis_pos, None)?
        }
    };
    xprof("setup_lu");

    // 被約費用 `d`(Huangfu & Hall §2.2.3 の update-dual で増分維持)。列のコストは `M` に
    // 依存しない(依存するのは境界だけ)ので `d` は通常の `f64` 配列。全スラック基底では
    // `y = 0` なので `d = active_cost` で正しい。
    let mut d = active_cost.clone();
    // `fresh_d_into` 用の作業領域(`c_B` と `y = B^-T c_B`)。
    let mut fresh_d_cb = vec![0.0f64; m];
    let mut fresh_d_y = vec![0.0f64; m];
    // `d` のドリフト検査([`D_DRIFT_TOL`])用に作り直した `d`(比較後に捨てる)。
    let mut fresh_d_buf = vec![0.0f64; n_total];

    // ===== 作業バッファ(ループ前に一度だけ確保し、毎反復再利用する) =====
    // `a_p`: ピボット行 `rho^T A`(列添字)。`touched`/`touched_cols`: `a_p` の非ゼロ列の印と一覧。
    let mut a_p = vec![AP_EMPTY; n_total];
    let mut touched = vec![false; n_total];
    let mut touched_cols: Vec<usize> = Vec::new();
    // `x_B(M) = x_b_base + x_b_slope * M`(基底位置順)。
    let mut x_b_base = vec![0.0f64; m];
    let mut x_b_slope = vec![0.0f64; m];
    // LU 求解(密)用の作業領域。
    let mut lu_scratch = vec![0.0f64; m];
    // [`residual_norm_affine`] のドリフト検査用作業領域。
    let mut resid_scratch_base = vec![0.0f64; m];
    let mut resid_scratch_slope = vec![0.0f64; m];
    // `rho = B^-T e_r`(ピボット行の BTRAN 結果)。
    let mut rho = vec![0.0f64; m];
    // 疎 PRICE(S8)用の `rho` の非ゼロ行一覧(昇順)と、手間の見込みに使う前反復の PRICE 行数。
    let mut rho_rows = vec![0u32; m];
    let mut last_rho_nnz = 0usize;
    // square41 報告の策3: 前反復の PRICE 要素数 (密結果モードの判定用)。
    let mut last_price_entries = 0usize;
    let _tiny_log = super::lu::TinyLog::new(m);
    // 診断 `ENOMOTO_MIP_DYNCOUNT` ([`crate::mip::dyncount_lp`]): この求解の数え (道筋は変えない)
    let mut lc = dcl::LpCnt::new(dcl::SOLVE, Some(dcl::SOLVE + 2));
    let lc_mb = dcl::MB + [150, 300, 600, 5000, 10000, 20000].iter().filter(|&&b| m >= b).count();
    let lc_nb = dcl::NB + [50_000, 100_000, 200_000].iter().filter(|&&b| n_total >= b).count();
    // 列添字でランダムに引く PRICE・chuzc1・`d` 更新のループでソフトウェアプリフェッチを使うか
    // (`BIG` かつ `n_total >= PREFETCH_MIN_COLS`。`a_p`・`d` がキャッシュに収まらない列数の多い問題用。
    // 値は変わらない。`ENOMOTO_T_PREFETCH_MIN_COLS` で閾値を上書き、0 = 無効)。
    let prefetch_on = BIG && {
        let min_cols = tunable!("ENOMOTO_T_PREFETCH_MIN_COLS", crate::noconst::or(crate::noconst::Nc::Pf0, 0, crate::noconst::or(crate::noconst::Nc::Pf1, 1, PREFETCH_MIN_COLS)), usize);
        min_cols > 0 && n_total >= min_cols
    };
    // 先読み距離 (要素数、`ENOMOTO_T_PREFETCH_DIST`)。
    let prefetch_dist = tunable!("ENOMOTO_T_PREFETCH_DIST", PREFETCH_DIST, usize);
    // `alpha_full = B^-1 A_q`(入る列の FTRAN 結果)。
    let mut alpha_full = vec![0.0f64; m];
    // `alpha_full`(とフリップ結果)の非ゼロ行一覧(昇順)。`x_B` の疎更新用。
    let mut xb_rows = vec![0u32; m];
    // DSE の `tau = B^-1 rho`。
    let mut tau = vec![0.0f64; m];
    // この反復の `rho` の BTRAN が記録した非ゼロステップ。融合 `tau` FTRAN の `L` 段を
    // Gilbert-Peierls 経路にするために使う([`sparse_lu::StepCapture`]、密 `L` 段とビット同一)。
    let mut rho_steps = sparse_lu::StepCapture::new(m);
    // 融合 FTRAN の出力(`alpha_full`/`tau`/`a_tilde`)の非ゼロ位置を記録するか([`sparse_lu::FtranTrack`]、kernel が持つ)。
    // 超疎経路では前回の位置だけを消して書くので、長さ `m` の `fill`/`copy` を省ける(ビット同一)。
    // `ENOMOTO_SPARSE_FTRAN_OUT=0` で従来の全体書き出し(A/B 用)。
    let sparse_ftran_out = BIG && env_str!("ENOMOTO_SPARSE_FTRAN_OUT").map_or(true, |v| v != "0");
    // 作業 #10 (B): 部分 `tau` の反復は `tau` の密度の移動平均に入れない (`ENOMOTO_T_PARTIAL_TAU_SKIP_DENSITY=1`、
    // 既定 0 = 旧版。合成クロックの密度区分が変わり irish-electricity (旧前処理) の経路が特異基底に入ったので既定にしない)。
    let partial_tau_skip_density = tunable!("ENOMOTO_T_PARTIAL_TAU_SKIP_DENSITY", 0u8, u8) != 0;
    // 策12: 大きな問題では DSE の `tau` を入る列の結果の非ゼロ行でだけ求める(`PARTIAL_TAU_MIN_M`)。
    let partial_tau = sparse_ftran_out && {
        let min_m = tunable!("ENOMOTO_T_PARTIAL_TAU_MIN_M", crate::noconst::or(crate::noconst::Nc::Tau, 1, PARTIAL_TAU_MIN_M), usize);
        min_m > 0 && m >= min_m
    };
    // DSE の `tau` FTRAN を入る列の FTRAN と融合するか(`ENOMOTO_FUSED_DSE_FTRAN=0` で別々。ビット同一)。
    let fused_dse_ftran = env_str!("ENOMOTO_FUSED_DSE_FTRAN").map_or(true, |v| v != "0");
    // BFRT 結合フリップの(密分岐の)FTRAN を第 3 のベクトルとして同じ走査に融合するか
    // (`ENOMOTO_FUSED_BFRT_FTRAN=0` で別々。ビット同一)。
    let fused_bfrt_ftran = env_str!("ENOMOTO_FUSED_BFRT_FTRAN").map_or(true, |v| v != "0");
    // BFRT 結合フリップの結果を入る列の `x_B` 更新ループ内で反映するか(1 パス・1 行 1 回の
    // `refresh_row`)。`ENOMOTO_MERGE_FLIP_XB=0` で別パス。行ごとの演算は同じで、
    // `InfeasibleRows` のメンバーシップ変更の順序だけが変わりうる。
    let merge_flip_xb = env_str!("ENOMOTO_MERGE_FLIP_XB").map_or(true, |v| v != "0");
    // 比率テストの候補(chuzc1 の出力)。
    let mut candidates: Vec<Cand> = Vec::new();
    // chuzc1 のヒープ用領域(反復をまたいで再利用)。
    let mut heap_buf: Vec<Reverse<Cand>> = Vec::new();
    // chuzc1 の分岐なしフィルタ用の書き込み領域と、非 bland 歩進でヒープから取り出した先頭部分。
    let mut cand_scratch: Vec<Cand> = Vec::new();
    // 照合 `ENOMOTO_LP_MEMLP_CHECK` 用: 密結果モードの反復の、通常の形での触れた列の順 (密結果モードでない反復は空)
    let mut price_chk_order: Vec<usize> = Vec::new();
    let mut sorted_prefix: Vec<Cand> = Vec::new();
    // 策8: chuzc1 の上位候補の選択数 (`BIG` のみ、0 = 全体ヒープ。`ENOMOTO_T_CHUZC1_TOPK`)、
    // 上限付き最大ヒープと並べた結果。
    let chuzc1_topk: usize = if BIG { tunable!("ENOMOTO_T_CHUZC1_TOPK", crate::noconst::or(crate::noconst::Nc::Topk, 0, CHUZC1_TOPK), usize) } else { 0 };
    // 上位候補の選択を使う最小候補数 (`ENOMOTO_T_CHUZC1_TOPK_MIN_CANDS`、これ未満は全体ヒープのほうが安い)。
    let chuzc1_topk_min_cands: usize = tunable!("ENOMOTO_T_CHUZC1_TOPK_MIN_CANDS", CHUZC1_TOPK_MIN_CANDS, usize).max(chuzc1_topk + 1);
    // 策7 (停止候補の刈り込みの省略): 刈り込みで候補がほとんど減らない問題 (s250r10) では刈り込みの走査
    // (`width_inf` のランダムな読み) と候補の写しが無駄だが、片側行のスラックや上限のない列が多い問題
    // (Netlib の多く) では刈り込みで候補が桁違いに減り、省くと遅くなる (scsd8・pilot.we などで 10〜19%)。
    // 上位候補の選択を使う反復の `CHUZC1_FAST_PROBE` 回に 1 回は刈り込みを行って残った割合を測り、半分より多く
    // 残ったら次の測定まで省く。どちらでも結果はビット一致。`ENOMOTO_T_CHUZC1_FAST=0` で常に刈り込む。
    // 列数の多い問題 (`prefetch_on` と同じ `n_total >= PREFETCH_MIN_COLS`) だけ: 小さな問題では `width_inf` が
    // キャッシュに乗っていて刈り込みが安い。
    let chuzc1_fast_allowed = prefetch_on && tunable!("ENOMOTO_T_CHUZC1_FAST", 1u8, u8) != 0;
    let mut chuzc1_fast_on = false;
    let mut chuzc1_fast_probe: usize = 0;
    let mut topk_heap: BinaryHeap<Cand> = BinaryHeap::with_capacity(chuzc1_topk);
    let mut topk_sorted: Vec<Cand> = Vec::with_capacity(chuzc1_topk);

    // 経路を変える・既定オン(`ENOMOTO_PRICE_NONBASIC_ONLY=0` で全非固定列を PRICE):
    // HiGHS の行方向分割 PRICE 行列と同じく、各行の非基底要素を `[start, p_end)` に、
    // 基底要素をその後ろに置き、基底交換のたびに境界をまたいで入れ替えるので、PRICE は
    // 基底列を一切訪れない。離基列の `d` は HiGHS `HEkkDual::updateDual` と同様に直接設定する
    // (無限精度では同値だがビット同一ではない)。`price_nb_end[i]` は行 `i` の分割境界
    // (フラグオフなら単に行末)。
    xprof("s_alloc");
    let mut price_drop = super::PriceDrop::new();
    // 診断: この求解で軸の照合に落ちたことがあるか
    let mut any_discard = false;
    let price_nonbasic_only = env_str!("ENOMOTO_PRICE_NONBASIC_ONLY").map_or(true, |v| v != "0");
    // PRICE 専用の `A` の行優先コピー ([`PriceMat`])。分枝限定法の LP が行列の識別子を渡していれば
    // ([`set_price_key`])、前回の求解の終わりの行列を受け取り、価格付けする列の集合が変わった列だけ入れ替える
    // (毎回の構築の O(nnz) を省く)。
    let price_key = if price_nonbasic_only { PRICE_KEY.with(|k| k.get()) } else { None };
    let cached_pm = price_key.and_then(|key| PRICE_CACHE.with(|c| c.borrow_mut().take()).filter(|b| b.0 == key && b.1.fits(std)).map(|b| b.1));
    let pm = match cached_pm {
        Some(mut pm) => {
            pm.repartition(std, &nb_status);
            pm
        }
        None => PriceMat::build(std, &nb_status, price_nonbasic_only)?,
    };
    let mut price_guard = PriceGuard { key: price_key, pm };
    let PriceGuard {
        pm:
            PriceMat {
                start: ref price_start,
                col: ref mut price_col,
                val: ref mut price_val,
                nb_end: ref mut price_nb_end,
                col_entry_start: ref col_entry_start,
                pos_of_col_entry: ref mut price_pos_of_col_entry,
                entry_of_price: ref mut col_entry_of_price,
                in_nb: ref mut price_in_nb,
            },
        ..
    } = price_guard;
    // S9(`ENOMOTO_PRICE_COLUMN=1`、既定オフ): `rho` が密(`ENOMOTO_PRICE_COLUMN_DENSITY`、
    // 既定 0.1 = HiGHS の切り替え点)なら列方向 PRICE を使う。`price_col_list` は非固定列の一覧。
    let price_by_column = tunable!("ENOMOTO_PRICE_COLUMN", 0u8, u8) != 0;
    let price_column_density = tunable!("ENOMOTO_PRICE_COLUMN_DENSITY", PRICE_COLUMN_DENSITY, f64);
    let price_col_list: Vec<u32> = if price_by_column { (0..std.n_total).filter(|&j| std.lb[j] != std.ub[j]).map(|j| j as u32).collect() } else { Vec::new() };

    xprof("s_price");
    // `solve_sparse_into` 専用の作業領域(前提条件により `lu_scratch` とは共有しない)と
    // Gilbert-Peierls 用の作業領域。
    let mut sparse_scratch = vec![0.0f64; m];
    let mut gp_scratch = sparse_lu::GpScratch::new(m);

    // 呼び出し箇所ごとの FTRAN **結果**密度の移動平均。入力の非ゼロ数と合わせて密/疎ソルブを
    // 切り替える(入力が疎でも `L` のフィルインで結果が密になりうるため)。入る列の FTRAN の分は kernel が持ち
    // (`kernel.density_col()`)、ここは右辺の性質が違う BFRT 結合フリップの FTRAN の分。求解全体の性質なので
    // 再分解をまたいで保持する(HiGHS も `HEkk` で同様)。
    let mut density_bfrt = sparse_lu::FtranDensity::new();
    // C5: 融合 DSE `tau` FTRAN の結果密度(その `U` 段を超疎にするかの判定用)。
    let mut density_tau = sparse_lu::FtranDensity::new();

    // BFRT 結合フリップの累積右辺(`Affine1` の 2 チャネル): この反復でフリップする全候補の
    // 寄与の和(`combined_base`/`combined_slope`)と、その非ゼロ行の印と一覧。
    let mut combined_base = vec![0.0f64; m];
    let mut combined_slope = vec![0.0f64; m];
    let mut combined_touched_flag = vec![false; m];
    let mut combined_touched: Vec<usize> = Vec::new();
    // 疎ソルブ分岐の入力バッファ(毎反復再利用)。
    let mut sparse_base_buf: Vec<(usize, f64)> = Vec::with_capacity(m);
    let mut sparse_slope_buf: Vec<(usize, f64)> = Vec::with_capacity(m);
    // 結合フリップの FTRAN 結果(`B^-1 × 累積右辺`、チャネルごと)。
    let mut combined_alpha_base = vec![0.0f64; m];
    let mut combined_alpha_slope = vec![0.0f64; m];
    // pds-100 報告の策13 の一部 (`BIG` のみ): 合成フリップ列の FTRAN 結果 (`combined_alpha_base`/`_slope`) の
    // 非ゼロ位置の記録。超疎に解けた反復は長さ `m` の `fill` を省き、`x_B` 更新の行一覧もこの記録から作る
    // (`compact_rows` の `O(m)` 走査を省く)。記録の外で全体を書いたら `set_full` で無効化する。
    let mut cab_track = sparse_lu::NzTrack::new();
    let mut cas_track = sparse_lu::NzTrack::new();
    // 記録を使うか (`m >= FLIP_TRACK_MIN_M`、`ENOMOTO_T_FLIP_TRACK_MIN_M`、0 = 無効): 小さな問題では `fill` も
    // `compact_rows` も安く、一覧の和集合の並べ替えのほうが高い。
    let flip_track = BIG && {
        let v = tunable!("ENOMOTO_T_FLIP_TRACK_MIN_M", crate::noconst::or(crate::noconst::Nc::Flip, 1, FLIP_TRACK_MIN_M), usize);
        v > 0 && m >= v
    };
    // 作業 #10 (M): BFRT 結合フリップ列の FTRAN の出力は、`m` によらず (`BIG` なら) 前回書いた位置だけを消す記録版で書く
    // (記録なし版は毎回 `O(m)` の `fill`、ken-11 で全命令の 11.5%)。値・tick は同じ。行一覧の和集合で `x_B` を更新する
    // 経路 (`flip_track`、下の `union_lists`) は従来どおり `m >= FLIP_TRACK_MIN_M` だけ (小さな問題では和集合のソートが高い)。
    // `ENOMOTO_T_FLIP_SOLVE_TRACK=0` で旧版。
    let flip_solve_track = flip_track || (BIG && tunable!("ENOMOTO_T_FLIP_SOLVE_TRACK", 1u8, u8) != 0);
    // 行一覧の和集合を作る作業領域。
    let mut xb_union: Vec<usize> = Vec::new();

    // `x_B(M)` の初期値(論文の補題 6.1 の `b - N x_N` を一度だけ解く)。以後は増分で維持し、
    // 周期的な再同期で同じ計算に合わせ直す。
    xprof("s_pre_xb");
    let (seed_base, seed_slope) = resync_x_b(std, &cache, &nb_status, &lu, phase, false, &mut lu_scratch, &mut x_b_base, &mut x_b_slope)?;
    // 許容誤差を基準値に戻す (前の求解で広げた値を持ち越さない)。
    reset_row_infeas_tol();
    // `b - N x_N(M)` を増分維持するか(BFRT フリップと基底交換が自列の寄与を反映する)。
    // ドリフト検査のたびに `O(nnz(A))` で再計算しないため。完全な再同期のたびに
    // `compute_rhs_affine` の値に合わせ直す。`ENOMOTO_XB_RHS_INCREMENTAL=0` で毎回再計算。
    let rhs_incremental = env_str!("ENOMOTO_XB_RHS_INCREMENTAL").map_or(true, |v| v != "0");
    // 増分維持している右辺 `b - N x_N(M)` の基底・傾き成分(空の傾きは `delta = 0` を表す)。
    let mut rhs_inc_base = seed_base;
    let mut rhs_inc_slope = seed_slope;

    // `noise_feasible[j]`: Eligible が空になった時点で、逸脱がその行の丸め誤差程度
    // (行の RHS の大きさで尺度付け)と判定された基底変数の印。以後の chuzr で除外する。
    // 行位置は変わりうるので変数番号で添字付けする。
    let mut noise_feasible = vec![false; n_total];

    // 作業 #5 (特異基底への耐性) M1/M1'/M2 の重みに応じた雑音判定([`NOISE_C`] 参照)。
    // `noise_c`: 係数 `C`(0 で無効)。`noise_min_w`: 判定を適用する DSE 重みの下限(`NOISE_MIN_SQRT_W^2`)。
    // `noise_row_k2`: M1 の行の判定 `dev^2 <= noise_row_k2 * w_r`(`= (C eps max(‖b‖∞, 1))^2`)。
    // `infeas_guard_w`: M2 の `sqrt(w_r)` の閾値の 2 乗。`noise_dry`: 判定だけ数えて何もしない(計測用)。
    let noise_c: f64 = tunable!("ENOMOTO_T_NOISE_C", NOISE_C, f64);
    let noise_on = noise_c > 0.0;
    let noise_min_w: f64 = {
        let s = tunable!("ENOMOTO_T_NOISE_MIN_SQRT_W", NOISE_MIN_SQRT_W, f64);
        s * s
    };
    let noise_row_k2: f64 = if noise_on {
        let b_scale = std.b.iter().fold(0.0f64, |a, &v| a.max(v.abs())).max(1.0);
        let k = noise_c * f64::EPSILON * b_scale;
        k * k
    } else {
        0.0
    };
    let infeas_guard_w: f64 = {
        let s = tunable!("ENOMOTO_T_INFEAS_GUARD_SQRT_W", INFEAS_GUARD_SQRT_W, f64);
        s * s
    };
    let noise_dry = tunable!("ENOMOTO_T_NOISE_DRY", 0u8, u8) != 0;
    // 作業 #8 対処 2: M2 の Farkas 証明 (`infeas_check!`) を雑音判定 (`noise_on`) と独立に常に行う
    // (`ENOMOTO_T_INFEAS_CERTIFY=0` で作業 #5 の動作 = `noise_on` のときだけ)。
    let infeas_certify = tunable!("ENOMOTO_T_INFEAS_CERTIFY", 1u8, u8) != 0;
    // 作業 #8 対処 5: 証明できない実行不能の結論で (閾値を上げきったら) 解き直すか (`ENOMOTO_T_UNCERTIFIED_RESTART=0` で作業 #5 の動作)。
    let uncertified_restart = tunable!("ENOMOTO_T_UNCERTIFIED_RESTART", 1u8, u8) != 0;
    // 作業 #8 対処 3 (費用シフト、[`DEGEN_SHIFT_RUN`]): 連続した厳密な退化ピボットの数、シフトする連続回数 (0 = 無効)、
    // シフトの基準の大きさ (摂動と同じ `super::cost_perturb_base`)。診断: 退化ピボットの総数・最長の連続・シフトの回数と列数。
    let mut degen_run = 0usize;
    // 数え ([`dcl::DEGEN`]): 費用シフトで 0 に戻さない連続の数
    let mut lc_degen = 0usize;
    let degen_shift_run: usize = tunable!("ENOMOTO_T_DEGEN_SHIFT_RUN", DEGEN_SHIFT_RUN, usize);
    let degen_shift_base = if degen_shift_run > 0 { super::cost_perturb_base(std) } else { 0.0 };
    let degen_dj_tol: f64 = tunable!("ENOMOTO_T_DEGEN_DJ_TOL", DEGEN_DJ_TOL, f64);
    let mut diag_degen = 0usize;
    let mut diag_degen_max_run = 0usize;
    let mut diag_shift_events = 0usize;
    let mut diag_shift_cols = 0usize;
    let xb_consistency_tol: f64 = tunable!("ENOMOTO_T_XB_CONSISTENCY_TOL", XB_CONSISTENCY_TOL, f64);
    let mut diag_xb_mismatch = (0.0f64, 0usize);
    // M1' 用の列の無限大ノルム `‖a_j‖∞`(初めて必要になったときに作る)。
    let mut col_inf_norm: Vec<f64> = Vec::new();
    // 診断(`ENOMOTO_DEBUG_EXT_ITERS`): 選んだ行の DSE 重みの最大、M1 で外した行数、M1' で候補を外した
    // 反復数・候補数・全滅でタブーにした回数、M2 のガード回数、M3 の巻き戻し回数。
    let noise_diag = env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some();
    let mut diag_max_pick_w = 0.0f64;
    let mut diag_noise_rows = 0usize;
    let mut diag_noise_pivot_iters = 0usize;
    let mut diag_noise_pivot_cands = 0usize;
    let mut diag_noise_taboo = 0usize;
    let mut diag_infeas_guard = 0usize;
    let mut diag_rollbacks = 0usize;
    // 作業 #5 M3: 直近の成功した再分解以降に確定したピボットと BFRT フリップの記録([`rollback_pivots`])。
    let pivot_rollback = tunable!("ENOMOTO_T_PIVOT_ROLLBACK", 1u8, u8) != 0;
    // 打ち切り値の検査 (下の `quick_obj`) 用の、非基底列の真の目的値の和。検査で初めて作り、反転と基底の入れ替えの分だけ直す
    let nb_obj = std::cell::Cell::new(NbObj::Unknown);
    let mut pivot_log: Vec<PivotRec> = Vec::new();
    let mut pivot_flips: Vec<usize> = Vec::new();
    // 巻き戻したピボットの禁止: 禁止を持つ行の印と `(r, q)` の一覧。
    let mut rb_ban_row = vec![false; m];
    let mut rb_bans: Vec<(usize, usize)> = Vec::new();

    // 超疎 chuzr(`super::InfeasibleRows`): 主実行不能な基底行の集合を、`x_B` を書き換える
    // 各ループで増分維持する(毎反復の全走査をしない)。
    let mut infeasible_rows = InfeasibleRows::new(m);
    // プール内の各行の逸脱のキャッシュ([`RowDevCache`])。
    let mut row_dev = RowDevCache::new(m);
    xprof("s_xb");
    // 基底行ごとの境界のキャッシュ([`RowBounds`])。
    let mut row_bounds = RowBounds::new(&cache, &basis, &noise_feasible);
    rebuild_rows(&mut infeasible_rows, &mut row_dev, m, &row_bounds, &x_b_base, &x_b_slope);
    if nl_diag {
        nodelp_set(1, infeasible_rows.rows.len() as u32);
        let m0 = NODELP_M0.with(|c| c.get());
        let mut c3 = [0u32; 3];
        if m0 > 0 {
            let n_str = n_total - m;
            for &r in &infeasible_rows.rows {
                let v = basis[r];
                c3[if v < n_str { 0 } else if v - n_str < m0 { 1 } else { 2 }] += 1;
            }
        }
        NODELP_INF3.with(|c| c.set(c3));
    }
    // 試作 `ENOMOTO_MIP_NODELP_PERTURB` の `p`・`P` ([`NODE_PERTURB_SCOPE`]。いつも使う試作 `ENOMOTO_NODE_PERTURB` は 2026-11-18 に削除):
    // 再最適化の近道 (分枝限定法の warm start) でも、主実行不能な行があり、
    // 構造列の費用の絶対値の種類が少なければ (種類の数 x 4 <= 構造列の数) 費用を摂動する。CLP の双対単体法
    // (ClpSimplexDual.cpp 336-365 の startupSolve: CBC の中では主実行不能なときだけ `perturb()`、6650-6662 の判定) にならう。
    // 費用の種類が少ない問題 (0-1 の組合せ問題など) は双対退化が強く、真の費用のままだと退化ピボットが続く。
    // 摂動した費用では `fast_finish` を使わず、通常の `finish` (真の費用に戻す cleanup) を通る。warm start が既にずらした
    // 費用 (`active_cost - std.c`) は保ち、摂動の分を足す。摂動で被約費用の符号が置いた側と合わなくなった非基底列は、
    // warm start と同じく費用をずらして被約費用を 0 にする (主の値は変えない)
    let node_perturbed = fast_reopt
        && warm_started
        && !infeasible_rows.rows.is_empty()
        && {
            let sc = NODE_PERTURB_SCOPE.with(|c| c.get());
            sc == 2 || (sc == 1 && node_perturb_criterion(std, PRICE_KEY.with(|k| k.get())))
        };
    if node_perturbed {
        if nl_diag {
            nodelp_set(7, 1);
        }
        let pert = dual_active_costs(std);
        for j in 0..n_total {
            active_cost[j] += pert[j] - std.c[j];
        }
        // warm start の被約費用は真の費用のものなので使わない
        warm_d.clear();
    }
    // S14: 全スラック開始では基底コストがすべて `+0.0` なので `y = B^-T c_B` も正確に `+0.0` で、
    // `fresh_d_into` は `d = active_cost` を再現する。[`fresh_d_into_zero_y`] はそれを直接書き、
    // BTRAN の合成クロック tick だけを再現する(CLOCK トリガとピボット経路はビット単位で不変)。
    if warm_started && warm_d.len() == n_total && env_str!("ENOMOTO_NO_WARM_D").is_none() {
        // warm start がこの基底・この費用で計算済み (基底列は 0)
        if memlp_check() {
            assert!(basis.iter().all(|&j| warm_d[j].to_bits() == 0), "MEMLP CHECK: warm start の被約費用が基底列で 0 でない");
        }
        d = std::mem::take(&mut warm_d);
    } else if fresh_d_into_zero_y(std, &lu, &basis, &basis_pos, &active_cost, &mut fresh_d_cb, &mut lu_scratch, &mut fresh_d_y, &mut d) {
        if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
            eprintln!("DEBUG_EXT: initial fresh_d skipped (c_B = 0)");
        }
    } else {
        fresh_d_into(std, &lu, &basis, &basis_pos, &active_cost, &mut fresh_d_cb, &mut lu_scratch, &mut fresh_d_y, &mut d);
    }
    if node_perturbed {
        // 摂動で双対実行不能になった非基底列の費用をずらす (warm start と同じ扱い)
        let mut shifted = 0usize;
        for j in 0..n_total {
            let bad = std.lb[j] != std.ub[j] && match nb_status[j] {
                Some(NbStatus::Lower) => d[j] < -TOL,
                Some(NbStatus::Upper) => d[j] > TOL,
                Some(NbStatus::Zero) => d[j].abs() > TOL,
                None => false,
            };
            if bad {
                active_cost[j] -= d[j];
                d[j] = 0.0;
                shifted += 1;
            }
        }
        if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
            eprintln!("DEBUG_EXT: node perturbation: {} infeasible rows, {shifted} columns shifted back", infeasible_rows.rows.len());
        }
    }

    xprof("s_fresh_d");
    // 離基行の重み(論文 5.4 節 Step 2(b) の `γ_i`、注意 7.7): `super::DseState` をそのまま使う(重みは `M` に依存しない
    // 表の行の量。`M` に依存するのはそれを使うスコア `Score2` だけ)。最初のピボットから
    // 厳密 DSE を使う。全スラックの `B0` は符号付き単位行列なので `DseState::new` の単位重みは正確。
    let exact_once = DSE_EXACT_ONCE.swap(false, std::sync::atomic::Ordering::Relaxed);
    let warm_once = WARM_DSE_ONCE.swap(false, std::sync::atomic::Ordering::Relaxed);
    // 重みの育ち具合 ([`LAST_DSE_AGE`]): 初期化のときの値 (下の各枝で決める) に、この求解の反復 (仕上げを含む) を足して残す
    let warm_dse_age = WARM_DSE_AGE.with(|c| c.replace(0));
    let dse_age_it0 = ext_iterations();
    let mut dse_age0: u64 = u64::MAX;
    let mut dse_kind = 0u32;
    let mut dse = match WARM_DSE.with(|w| w.borrow_mut().take()) {
        // 呼び出し側が「この 1 回は厳密な重みから」と求めたとき ([`DSE_EXACT_ONCE`]) は、引き継いだ重みがあってもそれを使う
        _ if warm_started && exact_once && DSE_EXACT_STOP.with(|h| h.borrow().is_some()) => {
            // 試作 `ENOMOTO_MIP_BG_CUTS_DSE=rw`: 行ごとの BTRAN の途中で期限・止めの合図を見る。やめたら単位重み
            // (続く反復の確認 [`ext_check`] が期限で止める)
            let dl = ext_control().and_then(|c| c.deadline);
            let t0 = std::time::Instant::now();
            let stop = || dl.is_some_and(|d| std::time::Instant::now() >= d) || crate::cancel::is_cancelled() || DSE_EXACT_STOP.with(|h| h.borrow().as_ref().is_some_and(|f| f()));
            match super::DseState::from_basis_stoppable(m, &lu, &stop) {
                Some(s) => {
                    dse_kind = 2;
                    s
                }
                None => {
                    dse_age0 = 0;
                    if DSE_EXACT_STOP_LOG.with(|c| c.get()) {
                        eprintln!("MIP: [snapshot] exact DSE weights stopped by the deadline or the stop signal after {:.2}s ({m} rows); unit weights", t0.elapsed().as_secs_f64());
                    }
                    super::DseState::new(m)
                }
            }
        }
        _ if warm_started && exact_once => {
            if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
                eprintln!("DEBUG_EXT: DSE weights: exact for the whole basis (requested once)");
            }
            dse_kind = 2;
            super::DseState::from_basis(m, &lu)
        }
        // 既定では使わない (`ENOMOTO_WARM_DSE` で有効): 反復は少し減るが、退化した LP で着く頂点が変わり、misc07・mik-250 で
        // 木が大きくなった (40 問: 18 -> 17 問)
        Some(w) if warm_started && w.len() == m && (warm_once || env_str!("ENOMOTO_WARM_DSE").is_some() || WARM_DSE_ON.load(std::sync::atomic::Ordering::Relaxed)) => {
            let mut s = super::DseState::from_weights(w);
            dse_age0 = warm_dse_age;
            dse_kind = 1;
            if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
                eprintln!("DEBUG_EXT: DSE weights: inherited ({} rows, {} unknown, age {})", s.w.len(), s.w.iter().filter(|v| v.is_nan()).count(), if warm_dse_age == u64::MAX { "exact".to_string() } else { warm_dse_age.to_string() });
            }
            // 重みが `NaN` の行 (MIP で加えた直後の行、`ENOMOTO_MIP_ROWS_DSE_EXACT`) は、この基底の厳密な値を BTRAN で埋める
            // (`ENOMOTO_MIP_DSE_LAZY` なら、離基行の候補に入ったときに要る行だけ埋める)
            if super::dse_lazy_on() && s.w.iter().any(|v| v.is_nan()) {
                s.defer(&lu);
            } else if s.w.iter().any(|v| v.is_nan()) {
                let t0 = std::time::Instant::now();
                let k = s.fill_missing(&lu);
                if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
                    eprintln!("DEBUG_EXT: exact DSE weights for {k} rows without a weight ({:.3}s)", t0.elapsed().as_secs_f64());
                }
            }
            s
        }
        // `ENOMOTO_DSE_EXACT_INIT`: warm start (構造列を含む基底) では、単位重みではなくその基底の厳密な DSE 重みから
        // 始める (HiGHS の HEkkDual::initialiseInstance と同じ。行ごとに BTRAN 1 回、計 m 回)。単位重みは全スラック基底で
        // しか正確でなく、分枝限定法で待ち行列から取り出したノード (保存した基底を復元、重みの引き継ぎなし) の最初の LP は
        // neos-911970 で 1 回平均 265 反復 (潜りの子ノードは 97 反復) かかっていた。復元後の最初の LP は 1 回平均 125 反復に
        // 減るが、着く頂点が変わって根のカットのループが 23.26 で止まり (既定は 47.26)、40 問では 14 問 30.87 (同時に測った
        // 既定 19 問 27.81): misc07・binkar10_1・neos-860300・mik-250・neos5 が時間切れ、beavma 0.8 -> 8.7 秒 (m 回の BTRAN
        // の分だけ LP 1 回が重くなる)。既定では使わない
        _ if warm_started && (exact_once || env_str!("ENOMOTO_DSE_EXACT_INIT").is_some()) => {
            if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
                eprintln!("DEBUG_EXT: DSE weights: exact for the whole basis");
            }
            dse_kind = 2;
            lpp_dse_exact(std, &basis, m, &lu, lu_fresh)
        }
        // 試作 `ENOMOTO_MIP_DSE_INIT` の `u` ([`dse_init_has`]、既定では使わない): warm start で重みが渡らなかったときも、基底に構造列が
        // あれば厳密な重みから始める (HiGHS の `HEkkDual::solve`: 全スラックでない基底では `computeDualSteepestEdgeWeights`)。
        // 重みの計算は超疎の単位 BTRAN ([`super::DseState::from_basis`]、`ENOMOTO_DSE_EXACT_SPARSE`)
        // 試作 `ENOMOTO_MIP_DSE_COST` ([`dse_cost_skip`]): 作り直しの手間がこの求解の見込みの手間を超えるなら作らない (単位重み)
        // `ENOMOTO_MIP_DSE_LAZY`: 全部の行の重みを作らず、離基行の候補に入った行だけ作る ([`super::DseState::need`])。前処理の LP プロービングの
        // 子の LP は、作った重みを使い回すので除く
        _ if warm_started && dse_init_has('u') && basis.iter().any(|&j| j < n_orig) && super::dse_lazy_on() && !LPP_DSE_ON.with(|c| c.get()) => {
            dse_kind = 2;
            super::DseState::unknown(m, &lu)
        }
        _ if warm_started && dse_init_has('u') && basis.iter().any(|&j| j < n_orig) && !dse_cost_skip(m) => {
            dse_kind = 2;
            lpp_dse_exact(std, &basis, m, &lu, lu_fresh)
        }
        w => {
            if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
                eprintln!("DEBUG_EXT: DSE weights: unit (warm_started={warm_started}, passed={}, warm_dse_on={}, once={warm_once})", w.as_ref().map_or("none".to_string(), |w| w.len().to_string()), WARM_DSE_ON.load(std::sync::atomic::Ordering::Relaxed));
            }
            // 全スラックの基底 (warm start でない) では単位重みが厳密な値。warm start の単位重みは育っていない (0 から数える)
            if warm_started {
                dse_age0 = 0;
            }
            super::DseState::new(m)
        }
    };
    if nl_diag {
        nodelp_set(4, dse_kind);
    }

    // 試作 `ENOMOTO_MIP_BG_CUTS_DSE=q` ([`DSE_SAMPLE_ONCE`]): 重みを標本の行で厳密な値と比べ、ずれが大きいときだけ
    // 全部の行の厳密な重みを計算する (止めの合図・期限でやめたら今の重みのまま)。`after == 0` なら始めに、そうでなければ
    // この求解が `after` 反復を超えて続いたときに (下のループの始め)
    if let Some((k, dev, stat, after)) = DSE_SAMPLE_ONCE.with(|c| c.take()) {
        if warm_started && after == 0 {
            let r = dse_sample_check(&lu, &mut dse, &infeasible_rows.rows, k, dev, stat, 0);
            if r.full == 1 {
                dse_age0 = 0;
            }
            DSE_SAMPLE_RESULT.with(|c| c.set(Some(r)));
        } else if warm_started {
            DSE_SAMPLE_LATE.with(|c| c.set(Some((k, dev, stat, ext_iterations(), after))));
        }
    }
    let mut dse_sample_late = DSE_SAMPLE_LATE.with(|c| c.get());
    let dse_sample_it0 = ext_iterations();

    // `ENOMOTO_DSE_WEIGHT_CHECK` (試作、既定では使わない): 選んだ行の保持している DSE 重みと `‖rho‖^2` (真の値) を比べる
    // (HiGHS `HEkkDual::chooseRow`・`acceptDualSteepestEdgeWeight` と同じ): 真の値で上書きし、保持値が真の値の
    // `ENOMOTO_T_DSE_ACCEPT` (既定 0.25、HiGHS `kAcceptDseWeightThreshold`) 倍未満なら行を選び直す (大きすぎる保持値は
    // 選ばれないので HiGHS は気にしない)。さらに (HiGHS にはない) 直近 `ENOMOTO_T_DSE_ERR_WINDOW` 回の選択のうち
    // `ENOMOTO_T_DSE_ERR_RATIO` 倍を超えてずれた割合が `ENOMOTO_T_DSE_ERR_FRAC` 以上なら、全行の重みを厳密に計算し直す
    // (`ENOMOTO_T_DSE_RECOMPUTE=0` で選び直しだけ)。引き継いだ重みがずれているときの安全網 (analysis/lp_hang_20261021.md)
    let dse_weight_check = env_str!("ENOMOTO_DSE_WEIGHT_CHECK").is_some();
    let dse_accept: f64 = tunable!("ENOMOTO_T_DSE_ACCEPT", 0.25, f64);
    let dse_err_ratio: f64 = tunable!("ENOMOTO_T_DSE_ERR_RATIO", 4.0, f64);
    let dse_err_window: usize = if dse_weight_check { tunable!("ENOMOTO_T_DSE_ERR_WINDOW", 50usize, usize) } else { 0 };
    let dse_err_frac: f64 = tunable!("ENOMOTO_T_DSE_ERR_FRAC", 0.3, f64);
    let dse_recompute_on = dse_weight_check && tunable!("ENOMOTO_T_DSE_RECOMPUTE", 1u8, u8) != 0;
    let mut dse_err_ring = vec![false; dse_err_window];
    let (mut dse_err_idx, mut dse_err_cnt) = (0usize, 0usize);
    let (mut diag_dse_rejects, mut diag_dse_recomputes, mut diag_dse_checked, mut diag_dse_dev) = (0usize, 0usize, 0usize, 0usize);
    let dse_floor: f64 = tunable!("ENOMOTO_T_STEEPEST_EDGE_FLOOR", STEEPEST_EDGE_FLOOR, f64);
    // 停滞(目的関数への寄与がほぼ 0 のピボット)がこの回数を超えたら Bland 規則に切り替える。
    let stall_limit = (STALL_LIMIT_PER_ROW * m).max(STALL_LIMIT_MIN);
    // 連続した停滞ピボットの数。
    let mut stall_count = 0usize;
    // Bland 規則(最小添字優先)による巡回防止モードか(一度入ると段階移行まで抜けない)。
    let mut bland_mode = false;
    // 実験的な「最大改善」chuzr エスカレーション: `stall_count` がこの閾値を超えたら、DSE の
    // 幾何的な代理指標ではなく、DSE 上位 `GREATEST_IMPROVEMENT_TOP_K` 行それぞれについて
    // 試行 BTRAN+PRICE+比率テスト([`trial_row_ratio`])で実際の双対目的関数の改善量を推定し、
    // 最大の行を選ぶ(`ENOMOTO_DISABLE_GREATEST_IMPROVEMENT` で無効)。
    let greatest_improvement_stall_threshold = (stall_limit / GREATEST_IMPROVEMENT_STALL_DIVISOR).max(GREATEST_IMPROVEMENT_STALL_MIN);
    let greatest_improvement_enabled = env_str!("ENOMOTO_DISABLE_GREATEST_IMPROVEMENT").is_none();
    let debug_greatest_improvement = env_str!("ENOMOTO_DEBUG_EXT_GREATEST_IMPROVEMENT").is_some();
    // 候補行 `(行, 方向, 逸脱, DSE スコア)` の作業領域。
    let mut greatest_improvement_cands: Vec<(usize, i32, Affine1, Score2)> = Vec::with_capacity(GREATEST_IMPROVEMENT_TOP_K + 1);
    // 反復上限(`super::max_iters_for`)。
    let max_iters = super::max_iters_for(m, n_total);
    // 実行不能行数プラトー検出(ループ本体の該当箇所参照)の上限反復数。健全だが遅い求解の
    // 通常の揺らぎを避けるため `stall_limit` より大きくするが、反復上限の予算内で発火できる
    // よう実際の反復予算 `max_iters / 4` で頭打ちにする(m + n ≤ 1,000 なら予算は
    // `MAX_ITERS_FLOOR` なので従来と同じ 5,000)。以前は予算によらず `MAX_ITERS_FLOOR / 4`
    // (= 5,000) 固定で、大きな問題 (pds-100, s250r10) では実行不能行数が振動するだけの健全な
    // 求解で誤発火して Bland 規則に落ち、収束しなくなっていた。
    // `ENOMOTO_T_PLATEAU_BUDGET_FLOOR=1` で従来の上限 (A/B 用)。
    let plateau_budget = if tunable!("ENOMOTO_T_PLATEAU_BUDGET_FLOOR", 0usize, usize) != 0 { MAX_ITERS_FLOOR } else { max_iters };
    let infeasible_plateau_limit = (INFEASIBLE_PLATEAU_STALL_MULT * stall_limit).min(plateau_budget / INFEASIBLE_PLATEAU_BUDGET_DIVISOR);
    // 最小の実行不能行数を更新できていない連続反復数。
    let mut infeasible_plateau_count = 0usize;
    // 双対目的関数の進展の尺度 (ループ本体のプラトー検出参照): 求解開始からの `|contribution_base|` の累積、
    // 最後にプラトー計数をリセットしてからの累積、進展とみなす相対量 (`ENOMOTO_T_PLATEAU_OBJ_REL`、0 = 無効)。
    let mut plateau_obj_total = 0.0f64;
    let mut plateau_obj_acc = 0.0f64;
    // 診断 (`ENOMOTO_DEBUG_EXT_TRACE`): 求解開始からの目的関数の増分の累積 (定数項・傾き) と、
    // 入る列の比 `|theta|` が 0 だった (主の歩幅 0) ピボット数。
    let (mut trace_obj_base, mut trace_obj_slope, mut trace_zero_step) = (0.0f64, 0.0f64, 0usize);
    let plateau_obj_rel: f64 = tunable!("ENOMOTO_T_PLATEAU_OBJ_REL", PLATEAU_OBJ_REL, f64);
    // これまでに見た最小の実行不能行数(前反復の値ではない)。
    let mut best_infeasible_len = infeasible_rows.rows.len();
    // `x_B(M)` のずれの検査の方針と状態 (許容誤差の段階的緩和・相対判定・標本検査・新規残差の下限。
    // [`super::basis_kernel::XbDriftGuard`])。残差そのものはこのループが基底・傾きの 2 チャネルで測る。
    let mut xb_guard = super::basis_kernel::XbDriftGuard::from_env();
    // `docs/lu_comparison_enomoto_vs_highs.md` §2.4 のピボット閾値の段階的引き上げ: 数値的原因による再分解
    // ([`PIVOT_ESCALATION_STEP`] 参照)を数え、その回数ごとに LU の閾値を上げる(0 で無効)。
    let pivot_escalation_step: usize = env_str!("ENOMOTO_PIVOT_ESCALATION_STEP")
        .and_then(|s| s.parse::<usize>().ok())
        .unwrap_or(PIVOT_ESCALATION_STEP);
    // 数値的原因による再分解の回数。
    let mut numeric_trouble_count: usize = 0;
    // 作業 #5 M5 ([`PIVOT_ESCALATE_BELOW_DEFAULT`]・[`PIVOT_ESCALATE_FEW_UPDATES`]、HiGHS `reinvertOnNumericalTrouble` 流):
    // 数値的原因の再分解のたびに、閾値が既定 (`STABILITY`) 未満なら (既定 on)、または FT 更新 `N` 回未満の分解で起きたら
    // (既定オフ) 閾値を 1 段上げる。
    let pivot_escalation_few_updates: usize = tunable!("ENOMOTO_T_PIVOT_ESCALATE_FEW_UPDATES", PIVOT_ESCALATE_FEW_UPDATES, usize);
    let pivot_escalate_below_default = tunable!("ENOMOTO_T_PIVOT_ESCALATE_BELOW_DEFAULT", PIVOT_ESCALATE_BELOW_DEFAULT, u8) != 0;
    /// 数値的原因による再分解を 1 回記録し、[`PIVOT_ESCALATION_STEP`] 回ごとに LU の
    /// ピボット閾値を引き上げる。(ループ本体が多くの局所変数を可変借用しているため、
    /// クロージャではなくマクロにしている。)
    macro_rules! note_numeric_trouble {
        () => {{
            numeric_trouble_count += 1;
            if pivot_escalation_step != 0 && numeric_trouble_count % pivot_escalation_step == 0 {
                sparse_lu::escalate_pivot_threshold();
            } else if (pivot_escalate_below_default && sparse_lu::pivot_threshold_below_stability()) || (pivot_escalation_few_updates != 0 && lu.update_count() < pivot_escalation_few_updates) {
                sparse_lu::escalate_pivot_threshold();
            }
        }};
    }
    // `d` のドリフト検査用の、より粗い周期のカウンタ(`RESIDUAL_CHECK_MULTIPLIER` 回の
    // FT チェックごとに 1 回)。固定列を除けば真のドリフトは `D_DRIFT_TOL` よりはるかに小さく、
    // `O(n_total)` の BTRAN 付き `fresh_d_into` を毎回払う価値が無いため。
    let mut since_d_drift_check: usize = 0;
    // `super::pivot_values_agree` を無効化するか(`ENOMOTO_DISABLE_UPDATE_VERIFY`)。ループ外で一度だけ読む。
    let update_verify_disabled = env_str!("ENOMOTO_DISABLE_UPDATE_VERIFY").is_some();
    // `ENOMOTO_DEBUG_D_DRIFT_EXT` の診断出力を行うか(ループ外で一度だけ読む)。
    let debug_d_drift_ext = env_str!("ENOMOTO_DEBUG_D_DRIFT_EXT").is_some();
    // `ENOMOTO_PROF_PHASES_EXT`: 主ループのフェーズ別時間計測([`prof_phases`])を行うか。
    let profile_phases = env_str!("ENOMOTO_PROF_PHASES_EXT").is_some();
    // 診断 `ENOMOTO_SIMPLEX_PIVLOG` (既定では数えない。analysis/rootlp_simplex_fail_20261105.md): 試した軸の |alpha_r| の桁の分布を数える ([`pivlog_take`])
    let pivlog_on = env_str!("ENOMOTO_SIMPLEX_PIVLOG").is_some();
    // 試作 `ENOMOTO_SIMPLEX_GROW_TA` (既定では使わない): FT 更新の数で比の判定の候補の |alpha_j| の下限を上げる (主ループの chuzc1)
    let grow_ta_on = env_str!("ENOMOTO_SIMPLEX_GROW_TA").is_some_and(|v| v != "0");
    let grow_ta_mid = tunable!("ENOMOTO_T_SIMPLEX_GROW_TA_MID", 3e-8, f64);
    let grow_ta_hi = tunable!("ENOMOTO_T_SIMPLEX_GROW_TA_HI", 1e-6, f64);
    // 試作 `ENOMOTO_SIMPLEX_TINY_SKIP` (既定では使わない): |alpha| の小さい候補に Harris の比の緩めを使う (主ループの chuzc1)
    let tiny_skip_on = env_str!("ENOMOTO_SIMPLEX_TINY_SKIP").is_some_and(|v| v != "0");
    // `e`: |alpha_j| の境目を決め打ちの `TINY_ALPHA` でなく、行の逸脱と丸め誤差から決める (主ループの chuzc1 の説明)
    let tiny_skip_e = env_str!("ENOMOTO_SIMPLEX_TINY_SKIP").is_some_and(|v| v.contains('e'));
    let tiny_alpha = tunable!("ENOMOTO_T_SIMPLEX_TINY_ALPHA", 1e-7, f64);
    let tiny_td = tunable!("ENOMOTO_T_SIMPLEX_TINY_TD", 1e-7, f64);
    // 試作 `ENOMOTO_SIMPLEX_HARRIS2` (既定では使わない): 前向きの Harris (パス 2)
    // `r`: 安全モード (`safe_pivot`。数値の破綻で解き直した求解、または特異の検査で切り替わった後) のときだけ使う
    // [`HARRIS2_SCOPE`] (試作 `ENOMOTO_MIP_NODELP_PERTURB` の `h`) があれば同じ値を使う
    let harris2_mode = env_def!("ENOMOTO_SIMPLEX_HARRIS2", "r").filter(|v| *v != "0").or_else(|| HARRIS2_SCOPE.with(|c| c.get()));
    let harris2_safe_only = harris2_mode.is_some_and(|v| v.contains('r'));
    let harris2_any = harris2_mode.is_some();
    // 試作 `ENOMOTO_SIMPLEX_NOISE_RESET` (既定では使わない): 雑音として外した行が増えたら作り直す
    let noise_reset_frac = env_str!("ENOMOTO_SIMPLEX_NOISE_RESET").and_then(|v| v.parse::<f64>().ok()).unwrap_or(0.0);
    let noise_reset_exact = env_str!("ENOMOTO_SIMPLEX_NOISE_RESET_W") == Some("e");
    let noise_reset_max = tunable!("ENOMOTO_T_SIMPLEX_NOISE_RESET_MAX", 5usize, usize);
    let mut noise_since_reset = 0usize;
    let mut noise_resets = 0usize;
    // `t`: 数値のトラブル (照合の不一致・特異の検査・FT 更新の拒否など、`note_numeric_trouble!` の数) が
    // `ENOMOTO_T_SIMPLEX_H2_TROUBLE` (既定 5) 回に達したら (または安全モードなら) 使う
    let harris2_trouble_only = harris2_mode.is_some_and(|v| v.contains('t'));
    let h2_trouble = tunable!("ENOMOTO_T_SIMPLEX_H2_TROUBLE", 5usize, usize);
    let h2_small = tunable!("ENOMOTO_T_SIMPLEX_H2_SMALL", 1e30, f64);
    let h2_td = tunable!("ENOMOTO_T_SIMPLEX_H2_TD", 1e-8, f64);
    let mut harris2_skip: Vec<usize> = Vec::new();
    // 試作 `ENOMOTO_SIMPLEX_BFRT_GROUP` (既定では使わない、analysis/lpwarm_20261118): BFRT を Harris の組ごとに進める (主ループの比のテスト)
    // 試作 `ENOMOTO_SIMPLEX_HARRIS_D` ([`harris_d_on`]): 同じ組の形を、Harris の許容を被約費用の空間の `HARRIS_RATIO_TOL` で取って使う (摂動は残す)
    let harris_d = harris_d_on();
    let harris_d_s = harris_d_tolerant();
    let bfrt_group_on = bfrt_group_mode('g') || harris_d;
    // `ENOMOTO_SIMPLEX_RETRY_ZMAX` (2026-11-27 から既定、`=0`・`off` で使わない。analysis/lpgap_20261126/README.md 8 節): 破綻の後の解き直し (`safe_pivot`) では、
    // `Zero` 列も |alpha| 最大で選ぶ (`z` と同じ)。解き直しは極小の軸を避けるための回なのに、`Zero` 列だけは最小添字で |alpha| = 1e-9 の列を
    // 入れ続け、特異な基底の巻き戻しを繰り返して「50 回続けて捨てた」で終わり、LP 全体が `NotSolved` になっていた (supportcase42 の LP 緩和)
    let zero_pick_alpha = bfrt_group_mode('z') || (safe_pivot && env_def!("ENOMOTO_SIMPLEX_RETRY_ZMAX", "1").is_some_and(|v| v != "0" && v != "off"));
    let bg_td = if harris_d && env_str!("ENOMOTO_T_SIMPLEX_BG_TD").is_none() { HARRIS_RATIO_TOL } else { tunable!("ENOMOTO_T_SIMPLEX_BG_TD", 1e-9, f64) };
    let mut group_buf: Vec<Cand> = Vec::new();
    let mut group_rest: Vec<Cand> = Vec::new();
    let mut diag_h2_shifts = 0usize;
    // 試作 `ENOMOTO_SIMPLEX_HARRIS_WIDE` (既定では使わない): 窓の中の軸が小さいとき Harris の窓を広げる (パス 2)
    let harris_wide_on = env_str!("ENOMOTO_SIMPLEX_HARRIS_WIDE").is_some_and(|v| v != "0");
    let hw_small = tunable!("ENOMOTO_T_SIMPLEX_HW_SMALL", 1e-6, f64);
    let hw_tol = tunable!("ENOMOTO_T_SIMPLEX_HW_TOL", 1e-5, f64);
    if profile_phases {
        prof_phases::reset();
        prof_phases::STAT_M.store(m, std::sync::atomic::Ordering::Relaxed);
    }
    // `ENOMOTO_PROF_PHASES_EXT_WORK=1`(`ENOMOTO_PROF_PHASES_EXT` に追加): 反復あたりの作業量
    // カウンタ(`rho_p`/`alpha`/`tau` の非ゼロ数、PRICE 要素数、触れた列数、候補数)も集める
    // (計測自体が `O(m + PRICE 要素)` かかるので別フラグ)。
    let profile_work = profile_phases && env_str!("ENOMOTO_PROF_PHASES_EXT_WORK").is_some_and(|v| v != "0");
    // `dse_refresh_on_refactor`: 再分解のたびに `DseState::from_basis` で DSE 重みを厳密に
    // 作り直すか(`ENOMOTO_DSE_REFRESH_ON_REFACTOR=1`、既定オフ)。
    let dse_refresh_on_refactor = env_str!("ENOMOTO_DSE_REFRESH_ON_REFACTOR").is_some_and(|v| v != "0");
    // 診断(`ENOMOTO_DEBUG_EXT_DELTA0`): 全 M フラグ列が `M` 側を離れた(delta=0)反復を報告する。
    // 論文の吸収境界の結果(命題 6.10、注意 6.11)により、以後この方法は古典的な有界双対単体法と
    // 一致する。
    let debug_delta0 = env_str!("ENOMOTO_DEBUG_EXT_DELTA0").is_some();
    // 詳細トレース(`ENOMOTO_DEBUG_EXT_TRACE`)を出すか。
    let debug_ext_iters_verbose = env_str!("ENOMOTO_DEBUG_EXT_TRACE").is_some();
    // M フラグ付きで開始時に `M` 側にある構造列の一覧(求解中は不変)。crash が `Zero` に置いた
    // コスト 0 の自由列は値 0 で最初から `M` 側に無く、`Zero` から `M` 側へ戻ることも無い
    // (論文の注意 6.7)ので含めない。
    let m_flagged_cols: Vec<usize> = (0..n_orig).filter(|&j| delta[j].is_flagged() && nb_status[j] != Some(NbStatus::Zero)).collect();
    // 非基底 `Zero` 列の残数: 入基でしか減らないので、0 になれば chuzc1 の `Zero` 判定を省略できる。
    let mut n_zero_nonbasic = nb_status.iter().filter(|s| **s == Some(NbStatus::Zero)).count();
    // delta=0 に初めて到達した反復(診断用)。
    let mut delta0_iter: Option<usize> = None;
    if debug_ext_iters_verbose {
        let one_sided_total = (0..n_orig).filter(|&j| std.lb[j] == f64::NEG_INFINITY || std.ub[j] == f64::INFINITY).count();
        eprintln!("DEBUG_EXT_TRACE: one_sided_unbounded_total={one_sided_total} n_m_flagged(|S|)={} n_zero_start={n_zero_nonbasic}", m_flagged_cols.len());
    }

    // 実験的(`ENOMOTO_SCORE2_ADAPTIVE_MAX_TOL`、未設定なら `1e-9` = 固定許容誤差と同一):
    // M フラグ列が `M` 側を離れるのは入る列 `q` になるときだけ(BFRT フリップでは離れない、
    // 論文の命題 6.10)なので、`resolved_m`/`remaining_m_side` は `q` だけを見ればよい。
    // 未解決の割合から `Score2::cmp_lex` の先頭(傾き)項の許容誤差を決め、多くの M フラグ列が
    // 未解決の間は緩く、delta=0 に近づくにつれ正確な `1e-9` に戻す。さらに M 側の進展が
    // 止まっている間は `stall_shrink`(半減期 `score2_stall_halflife`)で `1e-9` へ引き戻す。
    // `n_m_flagged`: M フラグ列数(0 除算回避のため最小 1)。
    let n_m_flagged = m_flagged_cols.len().max(1);
    // `resolved_m[j]`: 列 `j` がすでに `M` 側を離れた(解決済み)か。`Zero` の列は最初から解決済み。
    let mut resolved_m = vec![false; n_total];
    for j in 0..n_orig {
        if nb_status[j] == Some(NbStatus::Zero) {
            resolved_m[j] = true;
        }
    }
    // まだ `M` 側にある M フラグ列の数(減る一方)。
    let mut remaining_m_side = m_flagged_cols.len();
    // プラトー検出の補助指標: これまでの最小の `remaining_m_side`。`remaining_m_side` は減る一方
    // なので、入れ替わり続ける実行不能行の集合の大きさより確かな進展の指標になる。
    let mut best_remaining_m_side = remaining_m_side;
    // 最後に M フラグ列が解決してからの反復数(`stall_shrink` に使う)。
    let mut iters_since_m_progress: usize = 0;
    // `stall_shrink` の半減期(`ENOMOTO_SCORE2_STALL_HALFLIFE`)。
    let score2_stall_halflife: f64 = env_str!("ENOMOTO_SCORE2_STALL_HALFLIFE")
        .and_then(|s| s.parse::<f64>().ok())
        .unwrap_or(SCORE2_STALL_HALFLIFE);
    // `Score2` の傾き項の許容誤差の最大値(`ENOMOTO_SCORE2_ADAPTIVE_MAX_TOL`、既定 `1e-9` = 無効)。
    let score2_max_tol = env_str!("ENOMOTO_SCORE2_ADAPTIVE_MAX_TOL")
        .and_then(|s| s.parse::<f64>().ok())
        .unwrap_or(LEX_REL_TOL);
    // 計測用の開始時刻。
    let wall_t0 = std::time::Instant::now();

    // 診断(`ENOMOTO_DEBUG_EXT_DUAL_CHECK`): 双対実行可能性違反を一度だけ報告するための状態と、
    // 直前反復のピボット情報(`q`, `r`, `alpha_q`, `dj_q`, `a_p` の写し・フリップ列・候補数)。
    let debug_dual_check = env_str!("ENOMOTO_DEBUG_EXT_DUAL_CHECK").is_some();
    let mut dual_violation_reported = false;
    let mut prev_q: Option<usize> = None;
    let mut prev_r: Option<usize> = None;
    let mut prev_alpha_q: f64 = 0.0;
    let mut prev_dj_q: f64 = 0.0;
    let mut prev_pivot_debug: Option<(Vec<f64>, Vec<usize>, usize)> = None;

    // 実験的・効果なしと確認済み(`ENOMOTO_STUCK_ROW_BOOST_FACTOR`、未設定/1.0 で無効):
    // `pivot_grossly_inconsistent`/updateVerify がピボットを連続で破棄した行 `stuck_row` について、
    // 連続回数が `stuck_row_boost_threshold` を超えたら、chuzr でその行の逸脱の `M` 係数を
    // `stuck_row_boost_factor` 倍してスコア付けする。
    let mut stuck_row: Option<usize> = None;
    let mut stuck_row_streak: usize = 0;
    // `stuck_row_taboo` で一時的にプールから外したことのある行(デバッグ時の整合性検査で、
    // 新規走査にあってプールに無いことを許す)。
    let mut stuck_row_tabooed = vec![false; m];
    let stuck_row_boost_threshold: usize = env_str!("ENOMOTO_STUCK_ROW_BOOST_THRESHOLD")
        .and_then(|s| s.parse::<usize>().ok())
        .unwrap_or(STUCK_ROW_BOOST_THRESHOLD);
    let stuck_row_boost_factor: f64 = env_str!("ENOMOTO_STUCK_ROW_BOOST_FACTOR")
        .and_then(|s| s.parse::<f64>().ok())
        .unwrap_or(STUCK_ROW_BOOST_FACTOR);

    // 破棄された候補の禁止(常時オン): `pivot_grossly_inconsistent`/updateVerify がピボットを
    // 破棄したら、その `q` を行 `discard_row` についてだけ禁止し、同じ行が再び選ばれたとき
    // chuzc1 がその列を候補から外す(同じ入力から同じ失敗候補を再び選ぶのを防ぐ)。
    // 別の行のピボットが破棄されるか、`discard_row` のピボットが確定したら解除する。
    // `discard_banned_cols`: 禁止中の列。
    let ban_discarded_candidates = true;
    let mut discard_row: Option<usize> = None;
    // 確定したピボットを挟まずに続いた破棄の回数と、その最大値 (診断用)。禁止は 1 行分しか覚えないので、2 行以上の間で
    // 破棄が巡ると同じ候補を選び直し続ける (pilotnov のクロスオーバーの仕上げ: 行 573 の 3 列と行 89 の 1 列で 4 反復の周期、
    // 6 万反復)。`ENOMOTO_T_DISCARD_CYCLE_LIMIT` 回 (既定 50、0 で無効) 続いたら巡回とみなして打ち切り、解き直しに任せる
    // ([`solve_slope_intercept_dual`]: 1 回目なら同じ基底から安全モードで、2 回目ならスラックの基底から)。通常の求解での
    // 連続の最大は Netlib 91 問で 1、MIPLIB 40 問 (各 60 秒) の全求解で 6 なので、既定の上限は経路を変えない。
    let mut discards_since_pivot: usize = 0;
    let mut discards_since_pivot_max: usize = 0;
    let discard_cycle_limit = tunable!("ENOMOTO_T_DISCARD_CYCLE_LIMIT", 50usize, usize);
    // 試験用 (`ENOMOTO_T_DISCARD_BAN_MULTI=1`): 破棄した `(行, 列)` を、確定したピボットを挟むまで行ごとに覚えておく
    // (別の行の破棄で禁止を消さない)。
    let discard_ban_multi = tunable!("ENOMOTO_T_DISCARD_BAN_MULTI", 0u8, u8) != 0;
    let mut discard_bans: Vec<(usize, usize)> = Vec::new();
    let mut discard_banned_cols: Vec<usize> = Vec::new();
    // 診断: 前反復の実行不能行プールの大きさ(増減の集計用)。
    let mut prev_pool_len: Option<usize> = None;
    // 離基行の選択 (chuzr) を、プール全行のスコアを持つ遅延最大ヒープで行うか (策7、stormG2 報告 §4: 実行不能行プールが数万〜十数万行になり、
    // 毎反復の全走査が支配的になる)。行の数が `CHUZR_HEAP_MIN_M` 以上ならいつも、それ未満 (`BIG` の中だけ) なら
    // 反復ごとにヒープと全走査の安いほうを選ぶ (作業 #10 (A)、`chuzr_heap_adaptive`、下の主ループ参照)。
    // (ヒープの前の形の候補の短縮リスト (S11、`ENOMOTO_T_CHUZR_SHORTLIST`) は 2026-12-24 に消した。analysis/removeA_20261224)
    let heap_min_m = tunable!("ENOMOTO_T_CHUZR_HEAP_MIN_M", crate::noconst::or(crate::noconst::Nc::Short, 0, CHUZR_HEAP_MIN_M), usize);
    let heap_always = heap_min_m > 0 && m >= heap_min_m;
    let chuzr_heap_adaptive = BIG && !heap_always;
    // 逸脱か DSE 重みが変わった行(`x_B` 更新の一覧と `r`)は版番号 `chuzr_ver` を進めて新しい要素を積み、古い要素は
    // 取り出し時に捨てる (`ChuzrEntry`)。完全な再同期(再分解など)や一覧のない反復の後は作り直す。
    let chuzr_heap_mode = BIG && (heap_always || chuzr_heap_adaptive) && merge_flip_xb && score2_max_tol == LEX_REL_TOL && stuck_row_boost_factor == 1.0;
    let mut chuzr_heap: BinaryHeap<ChuzrEntry> = BinaryHeap::new();
    let mut chuzr_ver: Vec<u32> = vec![0; if chuzr_heap_mode { m } else { 0 }];
    // 前反復の終わりにヒープがプールを正しく表していたか。
    let mut chuzr_heap_valid = false;
    // square41 / ex10 報告の策7: 前反復の `x_B` 更新が一覧なし (全行走査 = `alpha` が密) だったら、この反復は
    // 遅延ヒープを作り直さずプール全体の走査で選ぶ。ex10 (`alpha` の 80% が非ゼロ) では毎反復ヒープが
    // 無効になり、プール 2 万行の `BinaryHeap::from` を毎反復払っていた (走査は同じ `O(プール)` でも
    // 比較 1 回/行で済む)。選ぶ行は `cmp_lex` の許容誤差の非推移性のぶんヒープと違いうる (経路が変わる)。
    // 次に一覧のある反復が来たらヒープを作り直す。`ENOMOTO_T_CHUZR_DENSE_SCAN=0` で無効。
    let chuzr_dense_scan = chuzr_heap_mode && tunable!("ENOMOTO_T_CHUZR_DENSE_SCAN", 1u8, u8) != 0;
    let mut chuzr_scan_next = false;
    // 作業 #10 (A): 適応モード (`chuzr_heap_adaptive`) で反復ごとにヒープを使うかの判定に使う、
    // 前反復の `x_B` 更新の一覧の長さ (ヒープに積む要素数の見積り)。ヒープの 1 反復の手間は
    // 「積む要素数 × log2(プール)」、全走査は「プール行数」に比例するので、
    // `プール >= (一覧長 + 1) * log2(プール)` のときだけヒープを使う (比較 1 回あたりの手間は同程度とみる)。
    let mut chuzr_prev_list_len: usize = usize::MAX;
    // `x_B(M)` のドリフト検査(と eta フィル検査)の反復間隔。策9: `m >= XB_CHECK_CADENCE_LARGE_M` の
    // 大きな問題では `max(XB_CHECK_CADENCE_LARGE, m / XB_CHECK_CADENCE_LARGE_DIV)` に伸ばす。
    let xb_check_cadence = {
        let large_m = tunable!("ENOMOTO_T_XB_CHECK_LARGE_M", crate::noconst::or(crate::noconst::Nc::Xb, 0, XB_CHECK_CADENCE_LARGE_M), usize);
        if large_m > 0 && m >= large_m {
            tunable!("ENOMOTO_T_XB_CHECK_CADENCE_LARGE", XB_CHECK_CADENCE_LARGE, usize).max(m / tunable!("ENOMOTO_T_XB_CHECK_CADENCE_LARGE_DIV", XB_CHECK_CADENCE_LARGE_DIV, usize).max(1))
        } else {
            tunable!("ENOMOTO_T_XB_CHECK_INTERVAL", XB_CHECK_CADENCE, usize)
        }
    };
    // ピボット行の BTRAN・FT 更新・再分解トリガ (主単体法・仕上げと共有する部品)。周期検査は `x_B(M)` の
    // ドリフト検査と同じ `xb_check_cadence` ごとで、eta の fill の上限は分解が大きいとき `FT_BUMP_LU_RATIO · nnz(LU)`
    // まで広げる。入る列の FTRAN も DSE の `tau` などと融合して kernel で解く (`ftran_fused`)。演算経路は `BIG` (疎経路) と
    // `sparse_ftran_out` (出力の位置の記録) で選ぶ (超疎 `U` 段のしきい値などは既定)。
    let mut kernel = super::basis_kernel::BasisKernel::new(m, ft_max_updates(m))
        .with_paths(SparsePaths { sparse: BIG, track_out: sparse_ftran_out, ..SparsePaths::for_m(m) })
        .with_periodic_check(xb_check_cadence, tunable!("ENOMOTO_T_FT_BUMP_LU_RATIO", FT_BUMP_LU_RATIO, f64));
    // 主ループ内の再分解。特異なら(作業 #5 M3)直近の成功した再分解以降のピボットを巻き戻して
    // 前の基底を分解し直し([`rollback_pivots`])、戻したピボットの `(r, q)` を以後の比率テストで禁止する
    // (`rb_bans`、`filter_banned_pivots`)。巻き戻せなければ(または `ROLLBACK_MAX` 回を超えたら)従来どおり
    // `None`(`NotSolved`、安全モードで解き直し)。
    macro_rules! refactor_main {
        () => {{
            match refactorize(std, &basis_pos, Some(&lu)) {
                Some(l) => {
                    if nl_diag {
                        NODELP_REC.with(|c| {
                            let mut a = c.get();
                            a[3] += 1;
                            c.set(a);
                        });
                    }
                    pivot_log.clear();
                    pivot_flips.clear();
                    l
                }
                None => {
                    if !pivot_rollback {
                        return None;
                    }
                    let (l, bans) = rollback_pivots(
                        std,
                        &cache,
                        &noise_feasible,
                        &mut basis,
                        &mut basis_pos,
                        &mut nb_status,
                        &mut row_bounds,
                        &mut pivot_log,
                        &mut pivot_flips,
                        price_nonbasic_only,
                        &mut *price_col,
                        &mut *price_val,
                        &mut *col_entry_of_price,
                        &mut *price_pos_of_col_entry,
                        &mut *price_nb_end,
                        &mut *price_in_nb,
                        &col_entry_start,
                        &price_start,
                        &mut n_zero_nonbasic,
                        &lu,
                    )?;
                    nb_obj.set(NbObj::Unknown);
                    diag_rollbacks += 1;
                    let (r0, q0) = bans[0];
                    if noise_diag {
                        eprintln!("DEBUG_EXT: singular refactor -> rolled back pivots (last r={r0} q={q0}, banned {}), rollbacks={diag_rollbacks}", bans.len());
                    }
                    if diag_rollbacks > ROLLBACK_MAX {
                        return None;
                    }
                    pivot_log.clear();
                    pivot_flips.clear();
                    stuck_row = Some(r0);
                    stuck_row_streak = 1;
                    // 戻したピボットの `(r, q)` を以後の比率テストで禁止する(反復をまたいで残す。同じ特異化の繰り返しを防ぐ)。
                    for &(rb, qb) in &bans {
                        rb_ban_row[rb] = true;
                        if !rb_bans.contains(&(rb, qb)) {
                            rb_bans.push((rb, qb));
                        }
                    }
                    chuzr_heap_valid = false;
                    l
                }
            }
        }};
    }
    // 作業 #5 M2: 実行不能を結論する直前のガード。行 `r` の逸脱 `w_r` が雑音水準(M1 の式、重みの下限なし)か
    // `sqrt(w_r)` が [`INFEAS_GUARD_SQRT_W`] を超えるなら、PRICE 行は雑音で結論できない。
    macro_rules! infeas_guard {
        ($r:expr, $w_r:expr) => {{
            let wr = dse.weight($r);
            let w_r: Affine1 = $w_r;
            noise_on && (wr > infeas_guard_w || (w_r.slope == 0.0 && w_r.base * w_r.base <= noise_row_k2 * wr))
        }};
    }
    // 根の LP の最後の手 ([`RowNoise`]) か
    let row_noise = ROW_NOISE.with(|c| c.get());
    // 作業 #5 M2: 実行不能を結論する直前(`update_count == 0`)の検査。(1) `infeas_guard!` が成り立てば行を一時的に
    // 外して続ける。(2) 段階 B では `rho` による Farkas の証明([`infeasibility_certified`])が成り立つときだけ結論する
    // (段階 A は実行不能を証明しない)。成り立たなければ LU の閾値を 1 段上げて再分解・再同期し、上限なら行を外す。
    // 証明できない結論が `UNCERTIFIED_MAX` 回を超えたら `None`(`NotSolved`)。
    macro_rules! infeas_check {
        ($site:expr, $iter:expr, $r:expr, $w_r:expr) => {{
            let r: usize = $r;
            let w_r: Affine1 = $w_r;
            if noise_on || infeas_certify {
                let guard = infeas_guard!(r, w_r);
                let certified = !guard
                    && phase != Phase::A
                    && infeasibility_certified(std, &basis_pos, &nb_status, &rho, r, |j| (affine_bound_value(cache.lower(j), f64::NEG_INFINITY), affine_bound_value(cache.upper(j), f64::INFINITY)));
                if !certified && !guard && phase != Phase::A && row_noise && w_r.slope == 0.0 && CERT_IN_NOISE.with(|c| c.get()) {
                    noise_feasible[basis[r]] = true;
                    row_bounds.mark_noise(r);
                    infeasible_rows.set(r, false);
                    continue;
                }
                if !certified {
                    diag_infeas_guard += 1;
                    if noise_diag {
                        eprintln!("DEBUG_EXT: infeas_guard site={} iter={} r={r} sqrt_w={:.3e} dev=({:.3e},{:.3e}) guard={guard} count={diag_infeas_guard} degenerate_pivots={diag_degen} max_run={diag_degen_max_run} cost_shifts={diag_shift_events}", $site, $iter, dse.weight(r).sqrt(), w_r.base, w_r.slope);
                    }
                    if diag_infeas_guard > UNCERTIFIED_MAX {
                        return None;
                    }
                    if !guard && sparse_lu::escalate_pivot_threshold() {
                        lu = refactor_main!();
                        let (fresh_base, fresh_slope) = resync_x_b(std, &cache, &nb_status, &lu, phase, false, &mut lu_scratch, &mut x_b_base, &mut x_b_slope)?;
                        rhs_inc_base = fresh_base;
                        rhs_inc_slope = fresh_slope;
                        rebuild_rows(&mut infeasible_rows, &mut row_dev, m, &row_bounds, &x_b_base, &x_b_slope);
                        fresh_d_into(std, &lu, &basis, &basis_pos, &active_cost, &mut fresh_d_cb, &mut lu_scratch, &mut fresh_d_y, &mut d);
                        continue;
                    }
                    // 作業 #8 対処 5: 閾値を上げきっても証明が立たない(基底が数値的に壊れている)なら、最初の求解では
                    // 行を外して壊れた基底で続けず、摂動を掛け直して安全モードで最初から解き直す(`solve_slope_intercept_dual`)。
                    if !guard && !safe_pivot && uncertified_restart {
                        RESTART_BAILOUT.with(|f| f.set(true));
                        if noise_diag {
                            eprintln!("DEBUG_EXT_BAILOUT: uncertified infeasibility at iter={} -> restart with re-perturbed costs", $iter);
                        }
                        return None;
                    }
                    infeasible_rows.set(r, false);
                    stuck_row_tabooed[r] = true;
                    continue;
                }
            }
        }};
    }
    xprof("s_rest");
    // ===== 主ループ(1 反復 = chuzr → BTRAN → PRICE → chuzc1/BFRT → FTRAN → 更新) =====
    // 同時実行で内点法に渡す下界 (同じ形の問題を解いているときだけ、段階 B の間に書く)。
    let shared_bound = crate::cancel::bound().filter(|b| b.n_total == n_total && b.n_rows == m);
    let bound_every = tunable!("ENOMOTO_T_RACE_BOUND_EVERY", 100usize, usize).max(1);
    let luclock_log = LuClockLog::new(m, n_total, shared_bound.is_some());
    // 計測用 (`ENOMOTO_DEBUG_PROGRESS=1`): 1000 反復ごとに経過時間と主実行不能の行数を出す (解けない問題の進み具合の比較)。
    let progress = env_str!("ENOMOTO_DEBUG_PROGRESS").is_some();
    let progress_t0 = std::time::Instant::now();
    // 費用が真の費用のままか (`active_cost == std.c`) の記録 (打ち切りの判定で 8 反復ごとに全列を比べない)。主ループの中で
    // 費用をずらす所 (前向きの Harris の戻し・退化の費用のずらし) で `None` に戻し、次に要るときに比べ直す。
    // `ENOMOTO_SIMPLEX_COST_EQ_RECHECK=1` で従来どおり毎回比べる
    let cost_eq_cache_on = env_str!("ENOMOTO_SIMPLEX_COST_EQ_RECHECK").is_none_or(|v| v == "0");
    let cost_eq_cache: std::cell::Cell<Option<bool>> = std::cell::Cell::new(None);
    let cost_is_true = |ac: &[f64]| -> bool {
        if cost_eq_cache_on {
            if let Some(v) = cost_eq_cache.get() {
                return v;
            }
        }
        let v = ac.iter().zip(&std.c).all(|(a, c)| a == c);
        cost_eq_cache.set(Some(v));
        v
    };
    let lc_lag = dcl::lag_on();
    let mut lc_lag_hit = false;
    let lc_skip = dcl::skip_on().then(dcl::CutSkip::new);
    let mut rbd = ROOTBD_HERE.with(|c| c.get()).filter(|r| r.1 == std as *const StdForm as usize).map(|r| r.0);
    // 下界を 1 回見る手間のうち、手間の時計に載らない列の走査の分
    let rbd_scan = if rbd.is_some() { (0..std.n_total).map(|j| std.cols.col(j).len() as u64 + 1).sum::<u64>() } else { 0 };
    let (mut rbd_mark, mut rbd_cost) = (if rbd.is_some() { crate::ticks::snap().lp_work() } else { 0 }, rbd_scan);
    for iter_idx in 0..max_iters {
        // 手間の単位 ([`crate::ticks`]): 1 反復 = 行の数 + 前の反復の BTRAN の非零 + 価格付けで触った数
        drop_watch.iter();
        crate::ticks::add(crate::ticks::LP, (if crate::ticks::sparse_true() { 0 } else { m } + last_rho_nnz + last_price_entries) as u64);
        crate::ticks::shadow(crate::ticks::LP, -(m as f64));
        crate::ticks::add(crate::ticks::LPIT, 1);
        if let Some(l) = &luclock_log {
            l.iters.set(iter_idx + 1);
        }
        if iter_idx & 63 == 0 && crate::cancel::is_cancelled() {
            note_cancelled();
            return None; // 同時実行の相手が先に結論を出した
        }
        if progress && iter_idx % 1000 == 0 {
            eprintln!(
                "PROGRESS main iter={iter_idx} t={:.1}s phase={phase:?} infeasible_rows={} lu_nnz={} fill={} upd={} col_aq={:.4}",
                progress_t0.elapsed().as_secs_f64(),
                infeasible_rows.rows.len(),
                lu.lu_nnz(),
                lu.fill_count(),
                lu.update_count(),
                kernel.density_col().expected()
            );
        }
        // 今の基底解の真の目的値 (M の傾きを持つ非基底列に費用があれば None)。どの基底でも正しい下界 L(y) 以上 (弱双対)
        let cur_obj = || -> Option<f64> {
            let mut z = 0.0;
            for j in 0..n_orig {
                let cj = std.c[j];
                if cj == 0.0 {
                    continue;
                }
                let v = match (basis_pos[j], nb_status[j]) {
                    (Some(r), _) => x_b_base[r],
                    (None, Some(st)) => match nb_value_affine(&cache, st, j) {
                        Some(a) if a.slope == 0.0 => a.base,
                        _ => return None,
                    },
                    (None, None) => return None,
                };
                z += cj * v;
            }
            Some(z)
        };
        // 上と同じ目的値を、前の検査からの差だけで作る (丸めの分だけ違う)。打ち切り値に、丸めの余裕を見ても届かないときだけ返す
        let quick_obj = || -> Option<f64> {
            if !lb_scan_skip() || bound_value_needed() || x_b_slope.iter().any(|&s| s != 0.0) {
                return None;
            }
            if let NbObj::Unknown = nb_obj.get() {
                nb_obj.set(NbObj::build(std, &cache, n_orig, &nb_status));
            }
            let NbObj::Known { sum: mut z, mut mass } = nb_obj.get() else { return None };
            for (&j, &x) in basis.iter().zip(&x_b_base) {
                if j < n_orig {
                    let t = std.c[j] * x;
                    z += t;
                    mass += t.abs();
                }
            }
            let c = ext_cutoff();
            debug_assert!(cur_obj().is_some_and(|e| (e - z).abs() <= 1e-6 * (1.0 + c.abs()) + 1e-12 * mass), "差で直した目的値が作り直しと違う");
            (z <= c - 1e-6 * (1.0 + c.abs()) - 1e-12 * mass).then_some(z)
        };
        let (cut_noclock, cut_skip) = cutoff_skip();
        let ext_bound0 = || {
            // 近道 (真の費用、双対実行可能な基底、M 側の列なし) では今の基底解の目的値が双対目的値 (下界) に
            // 等しいので、まずそれで比べる。超えたときだけ厳密な L(y) を計算し直す (双対証明用の y も残る)。
            // 試作 [`cutoff_skip`]: 近道でなくても目的値は下界以上なので、打ち切り値以下なら検査は必ず落ちる
            let fast = fast_reopt && warm_started && cost_is_true(&active_cost);
            // 必ず落ちると分かれば、近道ではそのまま返し、近道でなければ時計に関わる求解 (BTRAN) だけして列の走査を省く
            // (道筋は同じ。analysis/waste2_20261226 の 3 節)
            let quick = if cut_noclock { None } else { quick_obj() };
            if let Some(z) = quick {
                if fast {
                    return (z, true);
                }
                let _y = bound_duals(std, &basis, &lu);
                debug_assert!(lower_bound_at(std, &_y) <= ext_cutoff(), "省いた検査の下界が打ち切り値を越える (z {z})");
                return (z, false);
            }
            if fast || (cut_skip && x_b_slope.iter().all(|&s| s == 0.0)) {
                if let Some(z) = cur_obj().filter(|&z| z <= ext_cutoff()) {
                    return (z, fast);
                }
            }
            if !cut_noclock {
                // 今の基底解の真の目的値 `z = c·x` は、費用をずらしている間も下界 `L(y)` 以上 (弱双対)。`z` が打ち切り値に届かなければ検査は
                // 必ず落ちるので、下界の値を使う所がほかになければ、全部の列の被約費用の計算を省く。BTRAN は手間の時計と再分解の時計を
                // 進めるので残す (量が値の疎らさで決まり、解かずには同じ分を足せない)。`z` の丸めの分だけ余裕を見る。
                // 近道 (`fast`) で落ちなかった検査は、同じ `z` をもう見ているので飛ばす。`quick_obj` が使えたときも同じ
                // (ここに来るのは `ENOMOTO_MIP_LBSCAN_SKIP=0` か、差で直す目的値が使えないとき)
                if !fast && !matches!(nb_obj.get(), NbObj::Known { .. }) && !bound_value_needed() && x_b_slope.iter().all(|&s| s == 0.0) {
                    let cut = ext_cutoff();
                    if let Some(z) = cur_obj().filter(|&z| z + 1e-9 * (1.0 + z.abs()) <= cut) {
                        let _y = bound_duals(std, &basis, &lu);
                        debug_assert!(lower_bound_at(std, &_y) <= cut, "省いた検査の下界が打ち切り値 {cut} を越える (z {z})");
                        return (z, false);
                    }
                }
                return (lower_bound_from_basis(std, &basis, &lu), false);
            }
            let (tk, st) = (crate::ticks::snap(), lu.synth_tick());
            let b = lower_bound_from_basis(std, &basis, &lu);
            crate::ticks::restore(&tk);
            lu.restore_synth_tick(st);
            (b, false)
        };
        let ext_bound = || {
            // 診断 `ENOMOTO_MIP_DYNCOUNT=skip` ([`dcl::CutSkip`]): 計る前に落ちると証明できる検査を数える
            if let Some(sk) = &lc_skip {
                LB_BTRAN_NS.with(|x| x.set(0));
                let t0 = std::time::Instant::now();
                let (b, fast) = ext_bound0();
                let ns = t0.elapsed().as_nanos() as u64;
                let t1 = std::time::Instant::now();
                let z = if fast { None } else { cur_obj().filter(|_| x_b_slope.iter().all(|&s| s == 0.0)) };
                sk.check(b, ext_cutoff(), ns, fast, LB_BTRAN_NS.with(|x| x.get()), (z, t1.elapsed().as_nanos() as u64));
                return b;
            }
            ext_bound0().0
        };
        if let Some(sk) = &lc_skip {
            sk.iter_end();
        }
        // 診断 `ENOMOTO_MIP_DYNCOUNT=lag` ([`dcl::LAG`]): 検査の無い反復でも下界を計る。手間の時計・LU の時計は元に戻す
        let lag_due = || iter_idx % tunable!("ENOMOTO_T_EXT_CUTOFF_EVERY", 8usize, usize).max(1) == 0;
        if lc_lag && !lc_lag_hit && phase == Phase::B && ext_cutoff().is_finite() && !lag_due() {
            let (tk, st) = (crate::ticks::snap(), lu.synth_tick());
            let b = ext_bound();
            crate::ticks::restore(&tk);
            lu.restore_synth_tick(st);
            lc.add(dcl::LAG + 2, 1);
            if b > ext_cutoff() {
                lc_lag_hit = true;
                lc.add(dcl::LAG, 1);
            }
        }
        // [`ROOTBD_HERE`]: 前に見てからの手間が、見る手間の `every` 倍 (既定 50) たまるごとに下界を見る (手間の時計・LU の時計は元に戻す)
        if let Some(RootBdStd { cut, t0, id, every }) = rbd {
            let w = crate::ticks::snap().lp_work();
            if w.saturating_sub(rbd_mark) >= every * rbd_cost {
                let (tk, st) = (crate::ticks::snap(), lu.synth_tick());
                // 今の基底解の目的値は下界以上 (弱双対): 届いていなければ BTRAN を省く
                if x_b_slope.iter().any(|&s| s != 0.0) || cur_obj().is_none_or(|z| z >= cut) {
                    let b = lower_bound_from_basis(std, &basis, &lu);
                    rbd_cost = (crate::ticks::snap().lp_work() - w + rbd_scan).max(1);
                    // 届いたら、丸めの分を引いた値 (右辺の丸めの幅も) でもう一度見る
                    let hit = b >= cut && BOUND_DUALS.with(|y| {
                        let y = y.borrow();
                        let rhs: f64 = std.b.iter().zip(y.iter()).map(|(b, y)| (b * y).abs()).sum();
                        crate::simplex::mip_lp::lower_bound_safe_at(std, &y) - 4.0 * f64::EPSILON * rhs >= cut
                    });
                    if hit {
                        if crate::diag_on() {
                            eprintln!("ROOTBD hit id={id} t={:.4} iter={iter_idx} phase={phase:?} bound={b:.10e} cut={cut:.10e}", t0.elapsed().as_secs_f64());
                        }
                        // `log` なら届いた時刻を出すだけで止めない
                        if env_str!("ENOMOTO_MIP_ROOTLP_BDSTOP") != Some("log") {
                            // 時間切れと同じ止め方にする: 双対は `BOUND_DUALS` に残っていて、呼ぶ側が `ROOTLP_SAFEBD` と同じ安全側の下界を作る
                            EXT_STOP.with(|x| x.set(ExtStop::TimeLimit));
                            ROOTBD_STOPPED.with(|c| c.set(true));
                            return None;
                        }
                        rbd = None;
                    }
                } else {
                    rbd_cost = n_orig as u64 / 8 + 1;
                }
                crate::ticks::restore(&tk);
                lu.restore_synth_tick(st);
                rbd_mark = w;
            }
        }
        if ext_check(iter_idx, phase == Phase::B, ext_bound) {
            xprof("main_ext");
            if profile_phases {
                prof_phases::report(wall_t0.elapsed().as_nanos() as usize);
                ftran_kind::report(m);
            }
            // 時間・反復の上限で止まるときは、求められていれば今の基底・DSE 重み・非基底列の置き場所を残す (続きを解くため)
            if WANT_STOP_STATE.with(|w| w.get()) && matches!(ext_stop(), ExtStop::TimeLimit | ExtStop::IterationLimit) {
                let hint: Vec<i8> = nb_status.iter().map(|s| match s { Some(NbStatus::Lower) => -1, Some(NbStatus::Upper) => 1, _ => 0 }).collect();
                LAST_STOP_STATE.with(|l| *l.borrow_mut() = Some((basis.clone(), dse.w.clone(), hint)));
                LAST_DSE_AGE.with(|c| c.set(dse_age0.saturating_add(ext_iterations() - dse_age_it0)));
            }
            // `ENOMOTO_MIP_ROOTLP_SAFEBD`: 止めたときの基底の双対を残す (下界の値は呼ぶ側が元の費用・境界で安全側に計算し直す)
            if WANT_STOP_DUALS.with(|w| w.get()) && matches!(ext_stop(), ExtStop::TimeLimit | ExtStop::IterationLimit) {
                let _ = lower_bound_from_basis(std, &basis, &lu);
            }
            return None; // 外部の打ち切り条件 (分枝限定法の LP)
        }
        if let Some(sb) = &shared_bound {
            if phase == Phase::B && iter_idx % bound_every == 0 {
                sb.raise(lower_bound_from_basis(std, &basis, &lu));
            }
        }
        if let Some(sk) = &lc_skip {
            sk.iter_begin(phase == Phase::B && ext_cutoff().is_finite());
        }
        lc.add(dcl::SOLVE + 1, 1);
        lc.add(dcl::LAG + 1, lc_lag_hit as u64);
        lc.add(lc_mb, 1);
        lc.add(lc_nb, 1);
        // 前反復終了時点でヒープがプールを正しく表していたか(この反復では一旦無効にする)。
        let chuzr_heap_was_valid = chuzr_heap_valid;
        chuzr_heap_valid = false;
        // 策7 (ex10): この反復は遅延ヒープではなく全走査で選ぶか。
        let mut chuzr_scan_now = chuzr_scan_next && !chuzr_heap_was_valid;
        chuzr_scan_next = false;
        // 作業 #10 (A): 適応モードでは、プールが小さい (または前反復の一覧が長い) 反復は全走査で選ぶ。
        if BIG && chuzr_heap_adaptive && !chuzr_scan_now {
            let pool = infeasible_rows.rows.len();
            let heap_cost = chuzr_prev_list_len.saturating_add(1) as f64 * (pool.max(2) as f64).log2();
            lc.gate(dcl::HEAP, heap_cost, pool as f64);
            if (pool as f64) < heap_cost {
                lc.add(dcl::HEAP + 3, 1);
                chuzr_scan_now = true;
            }
        }
        // この反復の chuzr を遅延ヒープで行ったか(反復の終わりに変わった行を積めば有効なまま保てる)。
        let mut chuzr_heap_ready = false;
        iters_since_m_progress += 1;
        if debug_ext_iters_verbose && iter_idx % 2000 == 0 {
            eprintln!(
                "DEBUG_EXT_TRACE: iter={iter_idx} infeasible_rows={} stall_count={stall_count} bland_mode={bland_mode} remaining_m_side={remaining_m_side} obj_inc=({trace_obj_base:.10e},{trace_obj_slope:.6e}) degenerate_pivots={diag_degen} zero_steps={trace_zero_step} dev_slope_nz={} dev_max={:.3e} dev_gt[1e-7,1e-5,1e-3]=[{},{},{}]",
                infeasible_rows.rows.len(),
                infeasible_rows.rows.iter().filter(|&&i| row_dev.dev[i].slope != 0.0).count(),
                infeasible_rows.rows.iter().map(|&i| row_dev.dev[i].base).fold(0.0f64, f64::max),
                infeasible_rows.rows.iter().filter(|&&i| row_dev.dev[i].slope == 0.0 && row_dev.dev[i].base > 1e-7).count(),
                infeasible_rows.rows.iter().filter(|&&i| row_dev.dev[i].slope == 0.0 && row_dev.dev[i].base > 1e-5).count(),
                infeasible_rows.rows.iter().filter(|&&i| row_dev.dev[i].slope == 0.0 && row_dev.dev[i].base > 1e-3).count()
            );
        }
        if profile_phases {
            prof_phases::ITERS.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
            let pool_len = infeasible_rows.rows.len();
            prof_phases::INFEASIBLE_POOL.fetch_add(pool_len, std::sync::atomic::Ordering::Relaxed);
            if let Some(prev) = prev_pool_len {
                use std::cmp::Ordering as CmpOrdering;
                match pool_len.cmp(&prev) {
                    CmpOrdering::Greater => prof_phases::POOL_GREW.fetch_add(1, std::sync::atomic::Ordering::Relaxed),
                    CmpOrdering::Less => prof_phases::POOL_SHRANK.fetch_add(1, std::sync::atomic::Ordering::Relaxed),
                    CmpOrdering::Equal => prof_phases::POOL_SAME.fetch_add(1, std::sync::atomic::Ordering::Relaxed),
                };
            }
            prev_pool_len = Some(pool_len);
        }
        // 診断(`ENOMOTO_DEBUG_EXT_DUAL_CHECK`): 最初に現れた大きな双対実行可能性違反を
        // 直前反復のピボット情報とともに一度だけ報告する。
        if debug_dual_check && !dual_violation_reported {
            let mut worst: Option<(usize, f64)> = None;
            for j in 0..std.n_total {
                let Some(status) = nb_status[j] else { continue };
                if std.lb[j] == std.ub[j] {
                    continue;
                }
                let dj = d[j];
                let viol = match status {
                    NbStatus::Lower => -dj,
                    NbStatus::Upper => dj,
                    NbStatus::Zero => dj.abs(),
                };
                if viol > 1.0 && worst.map_or(true, |(_, w)| viol > w) {
                    worst = Some((j, viol));
                }
            }
            if let Some((j, viol)) = worst {
                eprintln!(
                    "DEBUG_EXT_DUAL_CHECK: first dual-feasibility violation (>1.0) at iter={iter_idx} j={j} magnitude={viol} -- caused by PREVIOUS iter's pivot: prev_q={prev_q:?} prev_r={prev_r:?} prev_alpha_q={prev_alpha_q} prev_dj_q={prev_dj_q}"
                );
                if let Some((ap, flips, ncand)) = &prev_pivot_debug {
                    let flipped = flips.contains(&j);
                    eprintln!(
                        "  DBG j={j}: prev a_p[j]={} flipped_prev={flipped} n_flips={} n_cand={ncand} status={:?} d[j]={} delta={:?} lower={:?} upper={:?} is_slack={}",
                        ap[j], flips.len(), nb_status[j], d[j], if j < n_orig { delta[j] } else { MSide::None }, cache.lower(j), cache.upper(j), j >= n_orig
                    );
                    let mut sumabs = 0.0f64;
                    for (i, &v) in ap.iter().enumerate() { if v.abs() > 1e3 { sumabs += 1.0; let _ = i; } }
                    eprintln!("  DBG prev row has {sumabs} entries with |a_p|>1e3");
                }
                dual_violation_reported = true;
            }
        }
        // 試作 `ENOMOTO_MIP_BG_CUTS_DSE=qa` ([`DSE_SAMPLE_ONCE`] の 4 つ目): この求解が決めた反復を超えて続いたときだけ、重みの
        // ずれを標本で確かめる (短い LP は引き継いだ重みのまま、既定と同じ道を通る)
        if let Some((k, dev, stat, it_start, after)) = dse_sample_late {
            let done = (dse_sample_it0 + iter_idx as u64).saturating_sub(it_start) as usize;
            if done >= after {
                dse_sample_late = None;
                DSE_SAMPLE_LATE.with(|c| c.set(None));
                let r = dse_sample_check(&lu, &mut dse, &infeasible_rows.rows, k, dev, stat, done);
                if r.full == 1 {
                    dse_age0 = 0;
                    chuzr_heap_valid = false;
                }
                DSE_SAMPLE_RESULT.with(|c| c.set(Some(r)));
            }
        }
        // (a')(b')(論文 6.1 節): 主実行可能性の確認と離基行の選択。DSE 重み付き(5.4 節 Step 2(b) の一般化、
        // `Score2`)で、`infeasible_rows.rows`(主実行不能な行)だけを走査する。
        // `score2_c2_tol`: `Score2` の先頭(傾き)項の相対許容誤差。M フラグ列が全て未解決のとき
        // `score2_max_tol`、`remaining_m_side == 0`(delta=0)のとき基準値 `LEX_REL_TOL` になるよう
        // 線形補間し、さらに M 側の進展が止まっている間は `stall_shrink` で基準値側へ引き戻す。
        // `.max(LEX_REL_TOL)` で基準より厳しくはしない。既定(`score2_max_tol = LEX_REL_TOL`)では常に基準値。
        let stall_shrink = score2_stall_halflife / (score2_stall_halflife + iters_since_m_progress as f64);
        let score2_c2_tol = (LEX_REL_TOL + (score2_max_tol - LEX_REL_TOL) * (remaining_m_side as f64 / n_m_flagged as f64) * stall_shrink).max(LEX_REL_TOL);
        // 選ばれた離基行 `(行, 方向 d_dir, 逸脱 dev, スコア)`。
        let mut best: Option<(usize, i32, Affine1, Score2)> = None;
        if chuzr_heap_mode && !bland_mode && !chuzr_scan_now {
            timed!(profile_phases, prof_phases::CHUZR, {
                let pool = infeasible_rows.rows.len();
                // 作り直しが要るか(前反復で無効になった、または古い要素がたまりすぎた)。
                let mut rebuild = !chuzr_heap_was_valid || chuzr_heap.len() > 2 * pool + 1024;
                loop {
                    if rebuild {
                        dse.need(&lu, &infeasible_rows.rows);
                        let mut v = std::mem::take(&mut chuzr_heap).into_vec();
                        v.clear();
                        v.extend(infeasible_rows.rows.iter().map(|&i| ChuzrEntry { score: Score2::new(row_dev.dev[i], dse.weight(i)), row: i as u32, ver: chuzr_ver[i] }));
                        chuzr_heap = BinaryHeap::from(v);
                    }
                    // 古い要素(版番号が違う、またはプールを外れた行)を捨てる。
                    while let Some(top) = chuzr_heap.peek() {
                        let i = top.row as usize;
                        if top.ver == chuzr_ver[i] && infeasible_rows.contains(i) {
                            break;
                        }
                        chuzr_heap.pop();
                    }
                    if chuzr_heap.is_empty() && pool > 0 && !rebuild {
                        rebuild = true;
                        continue;
                    }
                    break;
                }
                best = chuzr_heap.peek().map(|top| {
                    let i = top.row as usize;
                    (i, row_dev.dir[i], row_dev.dev[i], top.score)
                });
            });
            chuzr_heap_ready = true;
            if profile_phases {
                prof_phases::CHUZR_HEAP_USED.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
            }
        }
        // ヒープで決めなければプール全体を走査する。
        if !chuzr_heap_ready {
        timed!(profile_phases, prof_phases::CHUZR, {
            dse.need(&lu, &infeasible_rows.rows);
            crate::ticks::lp_touch(crate::ticks::LT_ROW, infeasible_rows.rows.len());
            for &i in &infeasible_rows.rows {
                // 行のメンバーシップを最後に判定した時点でキャッシュした逸脱(`RowDevCache`)。
                let (d_dir, dev) = (row_dev.dir[i], row_dev.dev[i]);
                // `stuck_row` が指す行だけ、順位付け用のスコアで逸脱の `M` 係数を
                // `stuck_row_boost_factor` 倍する(`dev` 自体は真の値のまま)。
                let scored_dev = if stuck_row_streak >= stuck_row_boost_threshold && stuck_row == Some(i) {
                    Affine1::new(dev.base, dev.slope * stuck_row_boost_factor)
                } else {
                    dev
                };
                let score = Score2::new(scored_dev, dse.weight(i));
                let better = match best {
                    None => true,
                    Some((br, _, _, bscore)) => {
                        if bland_mode {
                            i < br
                        } else {
                            match score.cmp_lex(&bscore, score2_c2_tol) {
                                std::cmp::Ordering::Greater => true,
                                std::cmp::Ordering::Less => false,
                                std::cmp::Ordering::Equal => i < br,
                            }
                        }
                    }
                };
                if better {
                    best = Some((i, d_dir, dev, score));
                }
            }
        });
        }
        #[cfg(debug_assertions)]
        {
            // `InfeasibleRows` と `RowDevCache` が全行の新規走査結果と一致することを確認する。
            let mut fresh: Vec<usize> = (0..m).filter(|&i| !stuck_row_tabooed[i] && row_infeasible_affine(&cache, &basis, &x_b_base, &x_b_slope, &noise_feasible, i)).collect();
            let mut maintained: Vec<usize> = infeasible_rows.rows.iter().copied().filter(|&i| !stuck_row_tabooed[i]).collect();
            fresh.sort_unstable();
            maintained.sort_unstable();
            debug_assert_eq!(fresh, maintained, "InfeasibleRows drifted from a fresh scan at iter {iter_idx}");
            for &i in &infeasible_rows.rows {
                let (fd, fv) = row_deviation(&cache, &basis, &x_b_base, &x_b_slope, &noise_feasible, i, row_bounds.tol).expect("pool row must be infeasible");
                let cv = row_dev.dev[i];
                debug_assert!(
                    fd == row_dev.dir[i] && fv.base.to_bits() == cv.base.to_bits() && fv.slope.to_bits() == cv.slope.to_bits(),
                    "RowDevCache drifted from a fresh row_deviation at iter {iter_idx}, row {i}"
                );
            }
        }
        // 以後はスコアを落とした `(行, 方向, 逸脱)` だけを使う。
        let mut best = best.map(|(i, d_dir, dev, _)| (i, d_dir, dev));

        // 「最大改善」chuzr エスカレーション(`GREATEST_IMPROVEMENT_TOP_K` 参照): DSE による選択が
        // しばらく停滞したときだけ、DSE 上位の候補行を試行 PRICE による目的関数改善量の推定で
        // 並べ直す。
        if lc.on() && !bland_mode && infeasible_rows.rows.len() > 1 {
            let t = greatest_improvement_stall_threshold;
            lc.add_if(dcl::GI, stall_count > t / 2 && stall_count <= t);
            lc.add_if(dcl::GI + 1, stall_count > t);
            lc.add_if(dcl::GI + 2, stall_count > t && stall_count <= 2 * t);
        }
        if greatest_improvement_enabled && !bland_mode && stall_count > greatest_improvement_stall_threshold && infeasible_rows.rows.len() > 1 {
            timed!(profile_phases, prof_phases::CHUZR, {
                // スコア降順の上位 `GREATEST_IMPROVEMENT_TOP_K` 件を安定挿入で保つ(同点は先に来た行が前)。
                // `cmp_lex` は許容誤差つきで推移律を満たさないことがあり、`sort_by` に渡すと
                // 標準ライブラリが順序違反を検出して panic する(klein2)。挿入なら panic せず、
                // 比較が整合している入力では安定ソート + truncate と同じ結果になる。
                greatest_improvement_cands.clear();
                for &i in &infeasible_rows.rows {
                    let (d_dir_i, dev_i) = (row_dev.dir[i], row_dev.dev[i]);
                    let score = Score2::new(dev_i, dse.weight(i));
                    let pos = greatest_improvement_cands.iter().position(|t| score.cmp_lex(&t.3, score2_c2_tol) == std::cmp::Ordering::Greater);
                    match pos {
                        Some(p) => {
                            greatest_improvement_cands.insert(p, (i, d_dir_i, dev_i, score));
                            greatest_improvement_cands.truncate(GREATEST_IMPROVEMENT_TOP_K);
                        }
                        None if greatest_improvement_cands.len() < GREATEST_IMPROVEMENT_TOP_K => greatest_improvement_cands.push((i, d_dir_i, dev_i, score)),
                        None => {}
                    }
                }

                let mut best_gain: Option<Affine1> = None;
                let mut best_gi: Option<(usize, i32, Affine1)> = None;
                for &(i, d_dir_i, dev_i, _) in &greatest_improvement_cands {
                    // `rho` を全体で書くので、超疎 BTRAN の出力位置の記録を無効化する。
                    if BIG {
                        kernel.btran_invalidate_out();
                    }
                    let Some(ratio) = trial_row_ratio(std, &lu, &nb_status, &d, d_dir_i, &mut lu_scratch, &mut rho, &mut a_p, &mut touched, &mut touched_cols, i) else {
                        continue;
                    };
                    let gain = dev_i.scale(ratio);
                    let better = match best_gain {
                        None => true,
                        Some(bg) => gain.cmp_lex(&bg) == std::cmp::Ordering::Greater,
                    };
                    if better {
                        best_gain = Some(gain);
                        best_gi = Some((i, d_dir_i, dev_i));
                    }
                }
                if let Some(chosen) = best_gi {
                    if debug_greatest_improvement {
                        eprintln!(
                            "DEBUG_EXT_GREATEST_IMPROVEMENT: iter={iter_idx} stall_count={stall_count} dse_pick={:?} gi_pick={} gain=({},{})",
                            best.map(|(i, ..)| i),
                            chosen.0,
                            best_gain.unwrap().base,
                            best_gain.unwrap().slope
                        );
                    }
                    if lc.on() {
                        lc.add_if(dcl::GI + 3, best.map(|(i, ..)| i) != Some(chosen.0));
                        let rank = greatest_improvement_cands.iter().position(|c| c.0 == chosen.0).unwrap_or(0);
                        lc.add_if(dcl::GI + 4, rank >= GREATEST_IMPROVEMENT_TOP_K / 2);
                    }
                    best = Some(chosen);
                }
            });
        }

        // 主実行不能な行が無い: 段階 A なら段階 B へ移行し、そうでなければ後処理(Algorithm 1)へ進む。
        let Some((r, d_dir, w_r)) = best else {
            if phase == Phase::A {
                // 段階 A → B の移行(論文 Algorithm 1): 傾き問題が最適になったので
                // `x^1`(したがって `z^1` と切片問題の全境界)は以後固定(論文の命題 7.2 (ii))。
                // 段階 B の境界に差し替え、傾きチャネルを 0 に固定し、切片 `x^0` を一度だけ解く。
                // 基底・`d`・DSE 重みはそのまま引き継ぐ(`c` と `B` は両問題で共通)。
                // `z^1 = c^T x^1` は真の(摂動なし)コストで計算する(`finish` の判定と同じ量)。
                let z1: f64 = (0..n_total)
                    .map(|j| {
                        let s = match (basis_pos[j], nb_status[j]) {
                            (Some(pos), _) => x_b_slope[pos],
                            (None, Some(NbStatus::Lower)) => cache.lower(j).map_or(0.0, |a| a.slope),
                            (None, Some(NbStatus::Upper)) => cache.upper(j).map_or(0.0, |a| a.slope),
                            _ => 0.0,
                        };
                        std.c[j] * s
                    })
                    .sum();
                if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
                    eprintln!("DEBUG_EXT: stage_a_iters={iter_idx} z1={z1}");
                }
                if nl_diag {
                    nodelp_set(6, iter_idx as u32);
                }
                crate::phase_timing::mark(if z1 < -Z_SLOPE_TOL { "stage_a_no_finite_optimum" } else { "stage_a_end" });
                // `z^1 < 0`: 実行不能か非有界で、有限最適は無い(論文の系 7.3 (i))。どちらかの
                // 区別を呼び出し側が求めていなければここで `InfeasibleOrUnbounded` を返す。
                // (`z^1 = 0` なら有限最適か実行不能で、どちらにせよ段階 B が必要。)
                if z1 < -Z_SLOPE_TOL && !opts.distinguish_infeasible_unbounded {
                    if profile_phases {
                        prof_phases::report(wall_t0.elapsed().as_nanos() as usize);
                        ftran_kind::report(m);
                    }
                    return Some(SimplexResult { status: Status::InfeasibleOrUnbounded, x: None });
                }
                {
                    // 段階 A だけを求められていれば (`solve_stage_a`)、ここで打ち切る。
                    let x1: Vec<f64> = (0..n_total)
                        .map(|j| match (basis_pos[j], nb_status[j]) {
                            (Some(pos), _) => x_b_slope[pos],
                            (None, Some(NbStatus::Lower)) => cache.lower(j).map_or(0.0, |a| a.slope),
                            (None, Some(NbStatus::Upper)) => cache.upper(j).map_or(0.0, |a| a.slope),
                            _ => 0.0,
                        })
                        .collect();
                    if stop_after_stage_a(std, z1, x1, &basis, &lu) {
                        return Some(SimplexResult { status: Status::NotSolved, x: None });
                    }
                }
                cache = ColCache::intercept_problem(&cache_orig.table(), &nb_status, &basis, &x_b_slope)?.into();
                if z1 < -Z_SLOPE_TOL && WANT_INTERCEPT.with(|w| w.get()) {
                    let bases = |k: usize| cache.sides.iter().map(|s| s[k].get().map(|a| a.base)).collect::<Vec<_>>();
                    LAST_INTERCEPT.with(|d| *d.borrow_mut() = Some((bases(0), bases(1))));
                }
                width_inf = std::rc::Rc::new(cache.width_inf());
                row_bounds = RowBounds::new(&cache, &basis, &noise_feasible);
                phase = Phase::B;
                // 作業 #5 M3: 段階をまたいで巻き戻さない(境界 `cache` が替わるため)。
                nb_obj.set(NbObj::Unknown);
                pivot_log.clear();
                pivot_flips.clear();
                x_b_slope.fill(0.0);
                let (fresh_base, fresh_slope) = resync_x_b(std, &cache, &nb_status, &lu, phase, false, &mut lu_scratch, &mut x_b_base, &mut x_b_slope)?;
                rhs_inc_base = fresh_base;
                rhs_inc_slope = fresh_slope;
                rebuild_rows(&mut infeasible_rows, &mut row_dev, m, &row_bounds, &x_b_base, &x_b_slope);
                // 新しい LP の開始: 巡回防止・停滞の履歴をリセットする。
                stall_count = 0;
                bland_mode = false;
                infeasible_plateau_count = 0;
                best_infeasible_len = infeasible_rows.rows.len();
                continue;
            }
            // M 切り詰め問題で主実行可能(論文 6.1 節 (a') の `V_∞ = ∅`、段階 B の最適): 後処理へ。
            if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
                eprintln!("DEBUG_EXT: main_loop_iters={iter_idx} bland_mode={bland_mode}");
            }
            if env_str!("ENOMOTO_DEBUG_DISCARD_MAX").is_some() {
                eprintln!("DISCARD_MAX {discards_since_pivot_max} iters={iter_idx} m={m}");
            }
            if debug_delta0 {
                match delta0_iter {
                    Some(k) => eprintln!(
                        "DEBUG_EXT_DELTA0: delta=0 first reached at iter={k}, main_loop_iters={iter_idx}, iters_after_delta0={}",
                        iter_idx - k
                    ),
                    None => eprintln!("DEBUG_EXT_DELTA0: delta never reached 0 within the main loop (main_loop_iters={iter_idx})"),
                }
            }
            if profile_phases {
                prof_phases::report(wall_t0.elapsed().as_nanos() as usize);
                ftran_kind::report(m);
            }
            if noise_diag {
                eprintln!("DEBUG_EXT: degenerate_pivots={diag_degen} max_run={diag_degen_max_run} cost_shifts={diag_shift_events} shifted_cols={diag_shift_cols} harris2_shifts={diag_h2_shifts} xb_mismatch={:.3e}@{}", diag_xb_mismatch.0, diag_xb_mismatch.1);
                if dse_weight_check {
                    eprintln!("DEBUG_EXT: dse_weight_check: checked={diag_dse_checked} deviated={diag_dse_dev} rejected={diag_dse_rejects} recomputed={diag_dse_recomputes}");
                }
            }
            if noise_diag && noise_on {
                eprintln!(
                    "DEBUG_EXT: noise max_pick_sqrt_w={:.3e} noise_rows={diag_noise_rows} noise_pivot_iters={diag_noise_pivot_iters} noise_pivot_cands={diag_noise_pivot_cands} noise_taboo={diag_noise_taboo} infeas_guard={diag_infeas_guard} rollbacks={diag_rollbacks}",
                    diag_max_pick_w.sqrt()
                );
            }
            // 最後の DSE 重みは cleanup・polish のピボットの分も更新してから保存する ([`finish`] の `dse`)
            let want_dse = WANT_LU.with(|w| w.get());
            let res = if fast_reopt && warm_started && cost_is_true(&active_cost) {
                match fast_finish(std, &basis, &basis_pos, &nb_status, &cache_orig.table(), n_orig, lu, &d) {
                    Ok(r) => Some(r),
                    Err(l) => {
                        let bad = FAST_FINISH_OBJ.with(|c| c.take());
                        let it0 = ext_polish_iterations();
                        let r = finish(std, &mut basis, &mut basis_pos, &mut nb_status, &delta, &cache_orig.table(), n_orig, l, want_dse.then_some(&mut dse));
                        if let (Some(z), true) = (bad, env_str!("ENOMOTO_DEBUG_FAST_FINISH").is_some()) {
                            let z1 = r.as_ref().and_then(|r| r.x.as_ref()).map(|x| x.iter().zip(&std.c).map(|(x, c)| x * c).sum::<f64>());
                            eprintln!("FAST_FINISH: after the cleanup {:?}: objective {z:.9e} -> {z1:?} ({} polish iterations)", r.as_ref().map(|r| r.status.clone()), ext_polish_iterations() - it0);
                        }
                        r
                    }
                }
            } else {
                finish(std, &mut basis, &mut basis_pos, &mut nb_status, &delta, &cache_orig.table(), n_orig, lu, want_dse.then_some(&mut dse))
            };
            if want_dse {
                LAST_DSE.with(|l| *l.borrow_mut() = Some(dse.w.clone()));
                LAST_DSE_AGE.with(|c| c.set(dse_age0.saturating_add(ext_iterations() - dse_age_it0)));
            }
            return res;
        };
        // 作業 #5 M1: 選んだ行の逸脱が、その行の主値の丸め誤差の水準 `C eps sqrt(w_r) max(‖b‖∞, 1)` 以下なら
        // 雑音として以後実行可能扱いにする(`Eligible = ∅` の `noise_feasible` と同じ処理)。基底が数値的に従属に
        // 近い行(`sqrt(w_r)` 巨大)で逸脱 1e-9 級の雑音を「実行不能」と選び、雑音の PRICE 行にピボットして基底を
        // 特異にするのを防ぐ。`sqrt(w_r) <= NOISE_MIN_SQRT_W` の行には適用しない(通常の問題の経路を変えない)。
        if noise_on {
            let wr = dse.weight(r);
            if noise_diag && wr > diag_max_pick_w {
                diag_max_pick_w = wr;
            }
            if wr > noise_min_w && w_r.slope == 0.0 && w_r.base * w_r.base <= noise_row_k2 * wr {
                diag_noise_rows += 1;
                if !noise_dry {
                    noise_feasible[basis[r]] = true;
                    row_bounds.mark_noise(r);
                    infeasible_rows.set(r, false);
                    // 試作 `ENOMOTO_SIMPLEX_NOISE_RESET=<割合>` (既定では使わない。analysis/rootlp_simplex_fail_20261105.md): 雑音として外した行が
                    // 前回から行の数のこの割合に達したら、分解し直し、雑音の印を消し、x_B・被約費用を作り直し、DSE 重みを作り直す
                    // (`ENOMOTO_SIMPLEX_NOISE_RESET_W`: `u` 単位 (既定)、`e` 厳密 (BTRAN を行の数だけ))。最大 `ENOMOTO_T_SIMPLEX_NOISE_RESET_MAX` (既定 5) 回
                    noise_since_reset += 1;
                    if noise_reset_frac > 0.0 && noise_resets < noise_reset_max && noise_since_reset as f64 >= noise_reset_frac * m as f64 {
                        noise_since_reset = 0;
                        noise_resets += 1;
                        lu = refactor_main!();
                        noise_feasible.fill(false);
                        row_bounds = RowBounds::new(&cache, &basis, &noise_feasible);
                        let (fresh_base, fresh_slope) = resync_x_b(std, &cache, &nb_status, &lu, phase, false, &mut lu_scratch, &mut x_b_base, &mut x_b_slope)?;
                        rhs_inc_base = fresh_base;
                        rhs_inc_slope = fresh_slope;
                        rebuild_rows(&mut infeasible_rows, &mut row_dev, m, &row_bounds, &x_b_base, &x_b_slope);
                        fresh_d_into(std, &lu, &basis, &basis_pos, &active_cost, &mut fresh_d_cb, &mut lu_scratch, &mut fresh_d_y, &mut d);
                        dse = if noise_reset_exact { super::DseState::from_basis(m, &lu) } else { super::DseState::from_weights(vec![1.0; m]) };
                        dse_age0 = u64::MAX;
                        if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
                            eprintln!("DEBUG_EXT: noise reset {noise_resets} at iter={iter_idx}: infeasible rows after refactor = {}", infeasible_rows.rows.len());
                        }
                    }
                    continue;
                }
            }
        }

        // (c): ピボット行の BTRAN `rho = B^-T e_r`(`M` に依存しないので `rho`/`a_p`/`d` は
        // 通常の `f64`)。この反復の FT 更新用に `e_tilde` (U^-T 後・R 逆適用前の中間値) を `kernel` に、
        // 融合 `tau` FTRAN 用に非ゼロステップを `rho_steps` に記録する (大きな問題では超疎版)。
        let lc_t0 = lc.now();
        timed!(profile_phases, prof_phases::BTRAN, kernel.btran_row_steps(&lu, r, &mut rho, &mut rho_steps));
        lc.add_ns(dcl::SOLVEUS, lc_t0);
        // 根の LP の最後の手 ([`RowNoise`]): 逸脱が丸めの見積もり以下の行は、消すために小さい軸を入れず、実行可能とみなす
        if row_noise && w_r.slope == 0.0 {
            let e = row_value_noise(std, &basis_pos, &rho, |j| match nb_status[j] {
                Some(NbStatus::Lower) => cache.lower(j).map_or(0.0, |a| a.base),
                Some(NbStatus::Upper) => cache.upper(j).map_or(0.0, |a| a.base),
                _ => 0.0,
            });
            if noise_diag {
                eprintln!("DEBUG_EXT: ROW_NOISE iter={iter_idx} r={r} dev={:.3e} noise {e:.3e}", w_r.base);
            }
            if w_r.base.abs() <= e {
                noise_feasible[basis[r]] = true;
                row_bounds.mark_noise(r);
                infeasible_rows.set(r, false);
                continue;
            }
        }
        // `ENOMOTO_DSE_WEIGHT_CHECK`: 保持している重みと真の値の比較 (上の説明)
        if dse_weight_check {
            let exact_w = dot(&rho, &rho).max(dse_floor);
            let held = dse.weight(r);
            dse.w[r] = exact_w;
            diag_dse_checked += 1;
            let dev = held < exact_w / dse_err_ratio || held > exact_w * dse_err_ratio;
            diag_dse_dev += dev as usize;
            if dse_err_window > 0 {
                let i = dse_err_idx % dse_err_window;
                dse_err_cnt -= dse_err_ring[i] as usize;
                dse_err_ring[i] = dev;
                dse_err_cnt += dev as usize;
                dse_err_idx += 1;
                if dse_recompute_on && dse_err_idx >= dse_err_window && dse_err_cnt as f64 >= dse_err_frac * dse_err_window as f64 {
                    dse = super::DseState::from_basis(m, &lu);
                    dse_age0 = u64::MAX;
                    diag_dse_recomputes += 1;
                    dse_err_ring.iter_mut().for_each(|v| *v = false);
                    dse_err_cnt = 0;
                    dse_err_idx = 0;
                    chuzr_heap_valid = false;
                    continue;
                }
            }
            if held < dse_accept * exact_w {
                // 保持値が小さすぎた (この行が選ばれやすくなっていた): 真の値に直して選び直す
                diag_dse_rejects += 1;
                chuzr_heap_valid = false;
                continue;
            }
        }
        // 診断: 維持している DSE 重みと `‖rho‖^2`(真の値)の相対誤差を区間別に数える
        // (`O(m)` なので作業量集計 `ENOMOTO_PROF_PHASES_EXT_WORK` のときだけ。策8)。
        if profile_work {
            let exact_w = dot(&rho, &rho);
            let maintained_w = dse.weight(r);
            let rel_err = (maintained_w - exact_w).abs() / exact_w.max(1e-9);
            prof_phases::DSE_CHECKED.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
            let bucket = if rel_err < 0.01 {
                &prof_phases::DSE_ERR_LT_1PCT
            } else if rel_err < 0.10 {
                &prof_phases::DSE_ERR_LT_10PCT
            } else if rel_err < 1.00 {
                &prof_phases::DSE_ERR_LT_100PCT
            } else {
                &prof_phases::DSE_ERR_GE_100PCT
            };
            bucket.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
        }

        // 行方向の疎 PRICE(Huangfu & Hall §2.2.2): `rho` の非ゼロ行だけを走査して
        // `a_p = rho^T A` を作る。`a_p` は `d` の増分更新にも使う。固定列だけを除外する
        // (`price_nonbasic_only` のときは基底列も分割で除外され、離基列の `d` は直接設定する)。
        // S9(`price_by_column`、既定オフ): `rho` が密なら列ごとの内積(gather)で求める。
        // 加算順が変わるので経路は変わりうる。
        // S9 の判定: `rho` の非ゼロ数と、それが `price_column_density * m` を超えるか。
        let rho_count_for_col = if price_by_column { rho.iter().filter(|v| v.abs() > TOL).count() } else { 0 };
        let price_by_col_now = price_by_column && (rho_count_for_col as f64) > price_column_density * m as f64;
        if price_by_col_now {
            timed!(profile_phases, prof_phases::PRICE, {
                for &j in &price_col_list {
                    let j = j as usize;
                    if price_nonbasic_only && nb_status[j].is_none() {
                        continue;
                    }
                    let mut acc = 0.0f64;
                    for &(i, v) in std.cols.col(j) {
                        acc += rho[i] * v;
                    }
                    if acc != 0.0 {
                        a_p[j] = acc;
                        touched[j] = true;
                        touched_cols.push(j);
                    }
                }
            });
        }

        // S8: `rho` の非ゼロ行を昇順に圧縮してそれだけを走査する (全行の走査と同じ行を同じ順に訪れるので `a_p` と `touched_cols` の
        // 順序はビット単位で同一)。前は疎と予測される反復だけ (`PRICE_LIST_DENSITY` 0.1) だったが、いつも圧縮しても命令数は変わらない
        // (analysis/dynparam_20261223/sweep_lp.md §8)。
        // この一覧(正確な非ゼロ)は DSE 更新の `Σ rho_i^2` にも使う。
        // `rho_list_len`: 圧縮した一覧の長さ(列方向の PRICE なら `None`)。
        let mut rho_list_len: Option<usize> = None;
        // square41 報告の策3: 前反復の PRICE 要素数が 列の数 `n_total` を超えたら密結果モード
        // (`rho` が密で、ほぼ全列に触れる)。PRICE の各要素での初到達判定 (`a_p` の読みに依存する分岐) と
        // `touched_cols` への積み込みをやめ、加算後に `a_p` を 1 回順に走査して「触れた」列を列番号の昇順で一覧にする
        // ([`price_dense_collect`]、analysis/memlp_20261224 の 7 節)。`a_p` の値と触れた列の集合は同じで、
        // 一覧の順序は後段 (chuzc1 の候補は `(ratio, j)` の全順序で並べる、`d` 更新は列ごとに独立) に
        // 影響しないのでビット一致。このモードでは `touched` は立てない (消去で `false` を書くのは無害)。
        //
        // 行の少ない LP (`!BIG`) の通常の並びは「触れた順」で、このモードでは列番号の昇順に変わる。並びを見るのは次の 2 つだけなので、
        // それが働きうる反復では使わない (**並びを見る所が増えたらここに足す**):
        // - HARRIS2 のパス 2: |alpha| が同点なら `cand_scratch` で先に来た候補を選ぶ
        // - BFRT_GROUP・HARRIS_D: 組の中のフリップ容量を `cand_scratch` の順に足す (丸めが変わる)
        // ほかは並びによらない: 停止候補・ヒープ・上位の選択は (比, 列番号の鍵) の全順序の最小、`Zero` 列は列番号 (か |alpha| と列番号)、
        // 候補を外す検査・`d` の更新・後始末は列ごとに独立、数は個数だけ。`ENOMOTO_LP_MEMLP_CHECK=1` で両方の並びを照合する
        let price_order_used = bfrt_group_on || (harris2_any && (harris2_trouble_only || !harris2_safe_only || safe_pivot));
        let price_dense_now = (BIG || !price_order_used) && !price_by_col_now && last_price_entries > n_total;
        if (BIG || !price_order_used) && !price_by_col_now {
            lc.gate(dcl::PDENSE, last_price_entries as f64, n_total as f64);
            lc.add_if(dcl::PDENSE + 3, price_dense_now);
        }
        price_chk_order.clear();
        // この反復の PRICE 要素数。
        let mut n_entries = 0usize;
        timed!(profile_phases, prof_phases::PRICE, {
            // この反復で PRICE した(非ゼロの)行数。
            let mut n_priced = 0usize;
            if memlp_check() {
                assert!(price_by_col_now || a_p.iter().all(|v| v.to_bits() == AP_EMPTY.to_bits()), "a_p が空でない (iter {iter_idx})");
            }
            // 1 行分の PRICE。両ループに展開するためクロージャではなくマクロにしている。
            macro_rules! price_row {
                ($i:expr) => {{
                    let i: usize = $i;
                    let rv = rho[i];
                    if !(rv.abs() <= TOL) || price_drop.keep(std, i, rv) {
                        n_priced += 1;
                        let (lo, hi) = (price_start[i], price_nb_end[i]);
                        n_entries += hi - lo;
                        if price_dense_now {
                            // 策3 (密結果モード): 初到達の判定と `touched_cols` への積み込みをせず加算だけ。
                            price_row_dense(&mut a_p, &price_col[lo..hi], &price_val[lo..hi], rv);
                        } else if prefetch_on {
                            price_row_prefetch(&mut a_p, &mut touched, &mut touched_cols, &price_col[lo..hi], &price_val[lo..hi], rv, prefetch_dist);
                        } else {
                            for (&j, &v) in price_col[lo..hi].iter().zip(&price_val[lo..hi]) {
                                let j = j as usize;
                                if !touched[j] {
                                    touched[j] = true;
                                    touched_cols.push(j);
                                }
                                a_p[j] += rv * v;
                            }
                        }
                    }
                }};
            }
            if price_by_col_now {
                n_priced = rho_count_for_col;
            } else if let Some(rows) = if BIG { kernel.btran_nonzero_rows() } else { None } {
                // 策5: 超疎 BTRAN が返した非ゼロ行(昇順)をそのまま使う(`compact_rows` と同じ行・順序)。
                for (dst, &i) in rho_rows.iter_mut().zip(rows) {
                    *dst = i as u32;
                }
                for &i in rows {
                    price_row!(i);
                }
                rho_list_len = Some(rows.len());
            } else {
                let k = compact_rows(m, &mut rho_rows, |i| rho[i].to_bits() << 1);
                for &i in &rho_rows[..k] {
                    price_row!(i as usize);
                }
                rho_list_len = Some(k);
            }
            last_rho_nnz = n_priced;
            if price_dense_now {
                price_dense_collect(&a_p, &mut touched_cols);
                crate::ticks::lp_touch(crate::ticks::LT_RATIO, n_total);
                if !BIG && memlp_check() {
                    // 照合: 通常の形で作り直した `a_p` のビットと触れた列の集合が同じか。触れた順は下の選びの照合で使う
                    let (mut a2, mut t2) = (vec![AP_EMPTY; n_total], vec![false; n_total]);
                    price_chk_order.clear();
                    for i in 0..m {
                        let rv = rho[i];
                        if rv.abs() > TOL || price_drop.keep(std, i, rv) {
                            let (lo, hi) = (price_start[i], price_nb_end[i]);
                            price_row_prefetch(&mut a2, &mut t2, &mut price_chk_order, &price_col[lo..hi], &price_val[lo..hi], rv, 1);
                        }
                    }
                    let mut s = price_chk_order.clone();
                    s.sort_unstable();
                    assert!(s == touched_cols, "密結果モードの触れた列が違う (iter {iter_idx})");
                    assert!(a_p.iter().zip(&a2).all(|(x, y)| x.to_bits() == y.to_bits()), "密結果モードの a_p が違う (iter {iter_idx})");
                }
            }
        });
        last_price_entries = n_entries;
        // 診断(`ENOMOTO_PROF_PHASES_EXT_WORK`): PRICE の作業量を集計する。
        if profile_work {
            use std::sync::atomic::Ordering::Relaxed;
            let mut rho_nnz = 0usize;
            let mut entries = 0usize;
            let mut entries_nb = 0usize;
            for i in 0..m {
                if rho[i].abs() > TOL {
                    rho_nnz += 1;
                    entries += price_start[i + 1] - price_start[i];
                    entries_nb += price_col[price_start[i]..price_start[i + 1]].iter().filter(|&&j| nb_status[j as usize].is_some()).count();
                }
            }
            prof_phases::STAT_RHO_NNZ.fetch_add(rho_nnz, Relaxed);
            prof_phases::STAT_PRICE_ENTRIES.fetch_add(entries, Relaxed);
            prof_phases::STAT_PRICE_ENTRIES_NB.fetch_add(entries_nb, Relaxed);
            prof_phases::STAT_TOUCHED.fetch_add(touched_cols.len(), Relaxed);
            prof_phases::STAT_TOUCHED_NONBASIC.fetch_add(touched_cols.iter().filter(|&&j| nb_status[j].is_some()).count(), Relaxed);
        }

        // 作業 #8 対処 6: 再分解直後 (FT 更新 0 回) の段階 B の行 `r` で、LU の FTRAN による `x_B[r]` と BTRAN の `rho` による
        // `rho^T (b - N x_N)` を照合する。両者が相対 `xb_consistency_tol` を超えてずれるなら基底は数値的に壊れている
        // (pilot87 の誤 infeasible では -7.34 と +2.70)ので、最初の求解では摂動を掛け直して安全モードで解き直す。
        if (xb_consistency_tol > 0.0 || noise_diag) && phase == Phase::B && lu.update_count() == 0
            && xb_consistency_bailout(&rho, rho_list_len.map(|k| &rho_rows[..k]), &rhs_inc_base, x_b_base[r], xb_consistency_tol, safe_pivot, noise_diag, iter_idx, r, &mut diag_xb_mismatch)
        {
            return None;
        }
        // Eligible 内の `Zero` 列(あれば BFRT を行わずこれにピボットする)。
        let mut zero_pick: Option<Cand>;
        // この反復で行 `r` を一時的にプールから外すか(`STUCK_ROW_MIN_PIVOT` 参照)。
        let mut stuck_row_taboo = false;
        // 試作 `ENOMOTO_SIMPLEX_HARRIS2`: フィルタ後の候補の数 (`cand_scratch[..harris2_k]`。破棄した候補の禁止が効く反復は 0)
        let mut harris2_k = 0usize;
        // 策7: 候補列を `candidates` に写さず `cand_scratch[..n]` のまま使う場合の候補数 `n`。
        let mut fast_n: Option<usize> = None;
        timed!(profile_phases, prof_phases::CHUZC1, {
            candidates.clear();
            // この行 `r` について破棄済み候補の禁止が有効か。
            if discard_ban_multi && discard_row != Some(r) && discard_bans.iter().any(|&(br, _)| br == r) {
                discard_row = Some(r);
                discard_banned_cols.clear();
                discard_banned_cols.extend(discard_bans.iter().filter(|&&(br, _)| br == r).map(|&(_, bq)| bq));
            }
            let ban_active = ban_discarded_candidates && discard_row == Some(r);
            // 分岐なしの候補フィルタ: 触れた列をすべて次の枠に書き込み、3 条件(非基底、
            // `|alpha_j| > TOL`(NaN を同様に扱うため `<=` の否定形)、比率テストの符号条件)を
            // 満たすときだけ `k += keep` で残す。残った候補は `touched_cols` の順。
            // `cand_scratch` は伸びるだけ(縮めない)。
            if cand_scratch.len() < touched_cols.len() {
                cand_scratch.resize(touched_cols.len(), Cand { j: 0, hat_alpha: 0.0, ratio: 0.0 });
            }
            crate::ticks::lp_touch(crate::ticks::LT_RATIO, touched_cols.len());
            let d_dir_f = d_dir as f64;
            // 残した候補数。
            let mut k: usize;
            k = if prefetch_on {
                chuzc1_filter::<true>(&touched_cols, &a_p, &nb_status, &d, &mut cand_scratch, d_dir_f, prefetch_dist)
            } else {
                chuzc1_filter::<false>(&touched_cols, &a_p, &nb_status, &d, &mut cand_scratch, d_dir_f, 0)
            };
            // 作業 #5 M1': 行 `r` が数値的に従属に近い(`sqrt(w_r) > NOISE_MIN_SQRT_W`)ときだけ、PRICE 行の雑音水準
            // `C eps sqrt(w_r) ‖a_j‖∞` 以下の候補を外す(逸脱が本物でも、その行の `alpha_j` は丸め誤差のことがある)。
            // 全滅したらこの行を一時的にプールから外す(`stuck_row_taboo` と同じ処理)。
            if noise_on && k > 0 {
                let wr = dse.weight(r);
                if wr > noise_min_w {
                    let k2 = filter_noise_pivots(std, &mut col_inf_norm, &mut cand_scratch[..k], noise_c * f64::EPSILON * wr.sqrt(), noise_dry);
                    if k2 < k {
                        diag_noise_pivot_iters += 1;
                        diag_noise_pivot_cands += k - k2;
                        if !noise_dry {
                            if k2 == 0 {
                                diag_noise_taboo += 1;
                                stuck_row_taboo = true;
                            }
                            k = k2;
                        }
                    }
                }
            }
            // 作業 #5 M3: 巻き戻したピボットの `(r, q)` を外す。全滅したらこの行を一時的にプールから外す。
            if rb_ban_row[r] && k > 0 {
                let k2 = filter_banned_pivots(r, &rb_bans, &mut cand_scratch[..k]);
                if k2 == 0 {
                    stuck_row_taboo = true;
                }
                k = k2;
            }
            // 試作 `ENOMOTO_SIMPLEX_TINY_SKIP=1` (既定では使わない。analysis/rootlp_simplex_fail_20261105.md): Harris の比の緩め
            // (`ratio + Td / |alpha_j|`) を |alpha_j| が `ENOMOTO_T_SIMPLEX_TINY_ALPHA` (既定 1e-7) 未満の候補にだけ使う。緩めた比が、残りの
            // 候補のうち幅が無限の候補 (BFRT がそこで必ず止まる) の比の最小以上なら、その候補を比の判定から外す (歩みの後の被約費用の
            // 符号の誤りは `Td` = `ENOMOTO_T_SIMPLEX_TINY_TD` (既定 1e-7) 以下)。幅が無限の候補が残らないときは外さない (実行不能の判定を誤らないため)
            // `ENOMOTO_SIMPLEX_TINY_SKIP=e`: 境目を「その軸の歩み `逸脱 / |alpha_j|` の丸め誤差 (`eps` 倍) が行の許容誤差を超える」`|alpha_j|` にし、
            // 歩みの後の符号の誤りの許し `Td` をほかの Harris の比の判定と同じ `HARRIS_RATIO_TOL` にする (この試作だけの決め打ちの値はない。
            // 仕上げの双対の許容誤差 `TOL` では狭く、小さい軸を採って時間切れになる LP が残る。analysis/tickscan_20261224 の 7 節)
            if tiny_skip_on && k > 1 {
                let (tiny_alpha, tiny_td) = if tiny_skip_e { (w_r.base.abs() * f64::EPSILON / row_infeas_tol(), HARRIS_RATIO_TOL) } else { (tiny_alpha, tiny_td) };
                let mut stop_ratio = f64::INFINITY;
                for c in &cand_scratch[..k] {
                    if c.hat_alpha.abs() >= tiny_alpha && width_inf[c.j] && c.ratio < stop_ratio {
                        stop_ratio = c.ratio;
                    }
                }
                if stop_ratio.is_finite() {
                    let mut w = 0usize;
                    for idx in 0..k {
                        let c = cand_scratch[idx];
                        let a = c.hat_alpha.abs();
                        if a >= tiny_alpha || c.ratio + tiny_td / a < stop_ratio {
                            cand_scratch[w] = c;
                            w += 1;
                        }
                    }
                    if pivlog_on && w < k {
                        pivlog_tiny_skip(k - w);
                    }
                    k = w;
                }
            }
            // 試作 `ENOMOTO_SIMPLEX_GROW_TA=1` (既定では使わない。analysis/rootlp_simplex_fail_20261105.md): HiGHS の
            // `HEkkDualRow::chooseMakepack` と同じく、LU の FT 更新の数が増えるほど候補の |alpha_j| の下限を上げる
            // (更新 10 回未満 1e-9、20 回未満 3e-8、それ以上 1e-6)。下限を満たす候補が無ければ、ほかに実行不能行があれば
            // この行を一時的に外し、無ければ今までどおりの候補を使う
            if grow_ta_on && k > 0 {
                let upd = lu.update_count();
                let ta = if upd < 10 { TOL } else if upd < 20 { grow_ta_mid } else { grow_ta_hi };
                if ta > TOL {
                    let mut w = 0usize;
                    for idx in 0..k {
                        if cand_scratch[idx].hat_alpha.abs() > ta {
                            cand_scratch[w] = cand_scratch[idx];
                            w += 1;
                        }
                    }
                    if w > 0 {
                        k = w;
                    } else if infeasible_rows.rows.len() > 1 {
                        stuck_row_taboo = true;
                    } else {
                        // 下限を満たす候補が無く、ほかの行も無い: 元の候補を使う (並べ替えたので作り直す)
                        k = chuzc1_filter::<false>(&touched_cols, &a_p, &nb_status, &d, &mut cand_scratch, d_dir_f, 0);
                        if rb_ban_row[r] && k > 0 {
                            k = filter_banned_pivots(r, &rb_bans, &mut cand_scratch[..k]);
                        }
                    }
                }
            }
            // 破棄直後の行の再試行(`STUCK_ROW_MIN_PIVOT` 参照):
            // - 下限を満たす候補が 1 つも無く他に実行不能行があれば、この行を一時的にプールから外して
            //   別の行を選ばせる(HiGHS のタブー行と同じ考え。下の `stuck_row_taboo` 参照)。常に行う。
            // - 安全モード(`safe_pivot`)では、下限を満たす候補があるとき極小ピボットを候補から外す
            //   (順序は保つ)。経路を変える範囲が広いので通常モードでは行わない。
            // 他に行が無ければ何もせず、従来どおり極小ピボットを使う。
            if stuck_row == Some(r) {
                let min_pivot = tunable!("ENOMOTO_T_STUCK_ROW_MIN_PIVOT", STUCK_ROW_MIN_PIVOT, f64);
                let any_large = cand_scratch[..k].iter().any(|c| c.hat_alpha.abs() > min_pivot);
                if any_large && safe_pivot {
                    let mut w = 0usize;
                    for idx in 0..k {
                        if cand_scratch[idx].hat_alpha.abs() > min_pivot {
                            cand_scratch[w] = cand_scratch[idx];
                            w += 1;
                        }
                    }
                    k = w;
                } else if !any_large && infeasible_rows.rows.len() > 1 {
                    stuck_row_taboo = true;
                }
            }
            harris2_k = if ban_active { 0 } else { k };
            let kept = &cand_scratch[..k];
            // 論文 3.1 節 (iii)・注意 3.1・Algorithm 1: Eligible に `Zero` 列があれば BFRT を行わず、そのうち
            // 最小添字の列にピボットする(比 0、被約費用もフリップも変化なし)。下の停止候補による
            // 刈り込みより前に `kept` から選ぶ。
            zero_pick = None;
            if n_zero_nonbasic > 0 {
                for c in kept {
                    // 試作 `ENOMOTO_SIMPLEX_BFRT_GROUP` の `z` (analysis/lpwarm_20261118): 最小添字でなく |alpha| 最大の `Zero` 列を選ぶ
                    // (最小添字では |alpha| = 1e-8 の列を入れて歩みが 1e9 を越え、数値の破綻で解き直しになっていた: supportcase42 の根の LP)
                    let better = match zero_pick {
                        None => true,
                        Some(z) if zero_pick_alpha => c.hat_alpha.abs() > z.hat_alpha.abs() || (c.hat_alpha.abs() == z.hat_alpha.abs() && c.j < z.j),
                        Some(z) => c.j < z.j,
                    };
                    if nb_status[c.j] == Some(NbStatus::Zero) && better && !(ban_active && discard_banned_cols.contains(&c.j)) {
                        zero_pick = Some(*c);
                    }
                }
            }
            // 幅が真の無限(`cache.width(j) == None`、片側行のスラック)の候補のうち `(ratio, j)`
            // 順で最小のもの(停止候補)。BFRT の歩進はそこで無条件に止まるので、それより後ろの
            // 候補は何にも影響しない。それらを捨てても選ばれる `q`・フリップ集合・浮動小数点値は
            // 不変で、ヒープの元になる候補数だけが減る(HiGHS `choosePossible` と同じ考え)。
            // 策7 を検討する反復か (上位候補の選択を使う反復)。
            let fast_eligible = chuzc1_fast_allowed && chuzc1_topk > 0 && !ban_active && !bland_mode && k > chuzc1_topk;
            let lc_fast0 = chuzc1_fast_on;
            if fast_eligible {
                chuzc1_fast_probe += 1;
                lc.add(dcl::FASTP, 1);
            }
            if fast_eligible && chuzc1_fast_on && chuzc1_fast_probe % CHUZC1_FAST_PROBE != 0 {
                // 策7 (`chuzc1_fast`、幅無限の列が少ない問題のみ): 下の策8 (上位候補の選択) を使う場合に、停止候補
                // による刈り込みと `candidates` への写しを省き、`cand_scratch[..k]` をそのまま候補列にする。歩進は
                // `(ratio, j)` 順で最初の幅無限の候補 (= 停止候補) で必ず止まるので結果は同じ。
                fast_n = Some(k);
            } else {
                let mut stopper: Option<Cand> = None;
                for c in kept {
                    // 比だけで先に落とす (`c.ratio > s.ratio` なら順序でも後ろ)
                    if width_inf[c.j] && stopper.map_or(true, |s| !(c.ratio > s.ratio) && *c < s) && !(ban_active && discard_banned_cols.contains(&c.j)) {
                        stopper = Some(*c);
                    }
                }
                match stopper {
                    None if !ban_active => candidates.extend_from_slice(kept),
                    _ => {
                        for c in kept {
                            if stopper.is_some_and(|s| c.ratio > s.ratio || *c > s) || (ban_active && discard_banned_cols.contains(&c.j)) {
                                continue;
                            }
                            candidates.push(*c);
                        }
                    }
                }
                if fast_eligible {
                    // 策7 の測定: 刈り込みで半分より多く残ったら、次の測定まで刈り込みを省く。
                    chuzc1_fast_on = 2 * candidates.len() > k;
                    lc.add_if(dcl::FASTP + 1, lc_fast0);
                    lc.add_if(dcl::FASTP + 2, lc_fast0 != chuzc1_fast_on);
                }
            }
        });
        if stuck_row_taboo {
            // 破棄直後の行 `r` に有効な大きさのピボットが無い: 極小ピボットで基底を特異に近づける
            // 代わりに、`r` を一時的に実行不能行プールから外して次の反復で別の行を選ぶ。`x_B[r]` が
            // 変われば `refresh_row` が、再分解では `rebuild_rows` が `r` を戻す(`stuck_row` は残るので、
            // 戻った `r` を選べば同じ判定をやり直す)。プールが空になっても `finish` 後の
            // `polish_with_true_bounds` が真の境界で主実行可能性を検査し直す。
            for &j in &touched_cols {
                a_p[j] = AP_EMPTY;
                touched[j] = false;
            }
            touched_cols.clear();
            candidates.clear();
            infeasible_rows.set(r, false);
            stuck_row_tabooed[r] = true;
            continue;
        }
        if profile_work {
            prof_phases::STAT_CANDS.fetch_add(candidates.len() + fast_n.unwrap_or(0), std::sync::atomic::Ordering::Relaxed);
        }
        if candidates.is_empty() && fast_n.is_none() {
            for &j in &touched_cols {
                a_p[j] = AP_EMPTY;
                touched[j] = false;
            }
            touched_cols.clear();
            // Eligible が空。`super::solve_lp_dual_on` と同じ noise_feasible の再挑戦: 行 `r` の
            // 逸脱が丸め誤差程度(`bfrt_reached` の尺度付き許容誤差)なら、以後この基底変数を
            // 実行可能とみなして除外する。傾きが非ゼロの逸脱は `M` のオーダーなので対象外。
            if bfrt_reached(w_r, Affine1::ZERO, x_b_base[r]) {
                noise_feasible[basis[r]] = true;
                row_bounds.mark_noise(r);
                infeasible_rows.set(r, false);
                continue;
            }
            // 更新済み(`update_count > 0`)の分解からは実行不能と結論しない: FT 更新の累積誤差だけで
            // 実行可能な行が違反に見えることがあるので、新しい分解で反復をやり直し、そこでも
            // 成り立つときだけ `Infeasible` を報告する。再分解で `update_count() == 0` になるので
            // 必ず停止する。
            if lu.update_count() > 0 {
                if profile_phases {
                    prof_phases::REFACTOR_COUNT.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                    prof_phases::REFACTOR_CAUSE_INFEAS_CHECK.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                }
                timed!(profile_phases, prof_phases::REFACTOR, {
                    lu = refactor_main!();
                    let (fresh_base, fresh_slope) = resync_x_b(std, &cache, &nb_status, &lu, phase, false, &mut lu_scratch, &mut x_b_base, &mut x_b_slope)?;
                    rhs_inc_base = fresh_base;
                    rhs_inc_slope = fresh_slope;
                    rebuild_rows(&mut infeasible_rows, &mut row_dev, m, &row_bounds, &x_b_base, &x_b_slope);
                    fresh_d_into(std, &lu, &basis, &basis_pos, &active_cost, &mut fresh_d_cb, &mut lu_scratch, &mut fresh_d_y, &mut d);
                    if dse_refresh_on_refactor {
                        dse = super::DseState::from_basis(m, &lu);
                        dse_age0 = u64::MAX;
                    }
                });
                continue;
            }
            // 作業 #5 M2: 行が雑音水準か数値的に従属なら結論せず、行を一時的に外して続ける(プールが空になれば
            // `finish` 後の `polish_with_true_bounds` が真の境界で確かめ直す)。
            infeas_check!("eligible_empty", iter_idx, r, w_r);
            // 真の数学的結論(論文 5.4 節 Step 2(c)・命題 7.4 の `Eligible = ∅` による実行不能判定)。
            // 診断(`ENOMOTO_DEBUG_EXT_INFEASIBLE`): 行情報と双対実行可能性違反の数を出力する。
            if env_str!("ENOMOTO_DEBUG_EXT_INFEASIBLE").is_some() {
                eprintln!(
                    "DEBUG_EXT_INFEASIBLE: site=eligible_empty iter={iter_idx} r={r} basis_r={} d_dir={d_dir} w_r=({},{}) noise_feasible_check_failed=true remaining_m_side={remaining_m_side}",
                    basis[r], w_r.base, w_r.slope
                );
                let mut dual_violations = 0usize;
                for j in 0..std.n_total {
                    let Some(status) = nb_status[j] else { continue };
                    let dj = d[j];
                    let bad = match status {
                        NbStatus::Lower => dj < -1e-6,
                        NbStatus::Upper => dj > 1e-6,
                        NbStatus::Zero => dj.abs() > 1e-6,
                    };
                    if bad {
                        dual_violations += 1;
                        if dual_violations <= 5 {
                            eprintln!("  DUAL_FEAS_VIOLATION: j={j} status={status:?} d[j]={dj} delta[j]={:?}", if j < n_orig { delta[j] } else { MSide::None });
                        }
                    }
                }
                eprintln!("  total dual_feasibility_violations={dual_violations} (out of nonbasic columns)");
            }
            if profile_phases {
                prof_phases::report(wall_t0.elapsed().as_nanos() as usize);
                ftran_kind::report(m);
            }
            if phase == Phase::A {
                // 傾き問題は `x^1 = 0` で実行可能(論文 7.1 節)なので段階 A が実行不能を証明することは
                // 無い。ここに来たのは数値的破綻なので `None`(`NotSolved`)で抜ける。
                if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
                    eprintln!("DEBUG_EXT_BAILOUT: stage A found no entering column at iter={iter_idx} r={r} (numerical)");
                }
                return None;
            }
            crate::phase_timing::mark("stage_b_infeasible");
            xprof("main_inf");
            // 実行不能の証明 (Farkas の双対射線、標準形の行): 離基行の BTRAN `rho = B^-T e_r`
            if WANT_DUALS.with(|w| w.get()) {
                LAST_RAY.with(|l| *l.borrow_mut() = Some(rho.to_vec()));
            }
            return Some(SimplexResult { status: Status::Infeasible, x: None });
        }
        // chuzc1 + BFRT パス 1: `bland_mode` では候補全体を並べる必要があるが、通常は歩進が
        // 先頭の 1〜2 候補で止まるので、`(ratio, j)` 昇順の最小ヒープ
        // (`BinaryHeap<Reverse<Cand>>`、構築 `O(k)`)から 1 つずつ取り出す。
        // `candidates.drain(..)` で割り当てを次反復に残す。
        // `n_candidates`: 候補数(診断出力用)。`sorted_prefix`: ヒープから取り出した先頭部分。
        // `k_star`: 累積フリップ容量が `w_r` に達した候補の位置(達しなければ `None`)。
        let n_candidates = candidates.len() + fast_n.unwrap_or(0);
        sorted_prefix.clear();
        let mut k_star: Option<usize> = None;
        let lc_topk_n = fast_n.unwrap_or(candidates.len());
        // BFRT の `M` 付きへの一般化: 累積フリップ容量 `cum` は `Affine1` の累積和で、`w_r` と辞書式に
        // 比較する。幅が真の無限 (`None`) の候補に来たら即座に止まる。`k_star == None` の
        // 診断出力でも読むので分岐の外で宣言する。
        let mut cum = Affine1::ZERO;
        if let Some(zc) = zero_pick {
            candidates.clear();
            sorted_prefix.push(zc);
            k_star = Some(0);
        } else if bland_mode {
            timed!(profile_phases, prof_phases::CHUZC1, {
                // 非 `bland` のヒープ経路と同じ `(ratio, j)` 昇順(`j` だけの順ではない)。
                // BFRT の歩進は比の昇順を前提とし、`j` は同値時の決定的なタイブレーク。
                candidates.sort();
            });
            timed!(profile_phases, prof_phases::BFRT, {
                for (idx, cand) in candidates.iter().enumerate() {
                    let Some(width) = cache.width(cand.j) else {
                        k_star = Some(idx);
                        break;
                    };
                    let new_cum = cum.add(width.scale(cand.hat_alpha.abs()));
                    if bfrt_reached(w_r, new_cum, x_b_base[r]) {
                        k_star = Some(idx);
                        break;
                    }
                    cum = new_cum;
                }
            });
        } else if BIG && chuzc1_topk > 0 && (fast_n.is_some() || candidates.len() >= chuzc1_topk_min_cands) {
            // 策8 (`BIG` のみ): 候補全体をヒープ化する代わりに、1 パスで `(ratio, j)` 順の小さい方から
            // `chuzc1_topk` 個を上限付きの最大ヒープに集めて並べ、先に歩進する。BFRT の歩進は
            // 通常フリップ数 + 1 個 (数個〜十数個) で止まるので、数千候補の heapify を省ける。
            // 歩進が止まらなければ、直前の組の最大より大きい候補から次の組 (個数は 4 倍ずつ) を同じように
            // 選んで続ける。取り出す順序は全体ヒープと同じ `(ratio, j)` 昇順なのでビット一致。
            // 候補列 (策7 なら刈り込み前の `cand_scratch[..n]`)。
            let cand_src: &[Cand] = match fast_n {
                Some(n) => &cand_scratch[..n],
                None => &candidates[..],
            };
            // 候補 1 つ分の歩進 (下の全体ヒープ経路と同じ)。止まったら `true`。
            macro_rules! bfrt_step {
                ($cand:expr) => {{
                    let cand: Cand = $cand;
                    let idx = sorted_prefix.len();
                    sorted_prefix.push(cand);
                    match cache.width(cand.j) {
                        None => {
                            k_star = Some(idx);
                            true
                        }
                        Some(width) => {
                            let new_cum = cum.add(width.scale(cand.hat_alpha.abs()));
                            if bfrt_reached(w_r, new_cum, x_b_base[r]) {
                                k_star = Some(idx);
                                true
                            } else {
                                cum = new_cum;
                                false
                            }
                        }
                    }
                }};
            }
            // この組で選ぶ個数と、前の組の最大 (これより大きい候補だけから選ぶ)。
            let mut group = chuzc1_topk;
            let mut after: Option<Cand> = None;
            loop {
                let heap_t0 = profile_phases.then(std::time::Instant::now);
                timed!(profile_phases, prof_phases::CHUZC1, {
                    topk_heap.clear();
                    for c in cand_src.iter() {
                        if after.is_some_and(|a| *c <= a) {
                            continue;
                        }
                        if topk_heap.len() < group {
                            topk_heap.push(*c);
                        } else if let Some(mut top) = topk_heap.peek_mut() {
                            if *c < *top {
                                *top = *c;
                            }
                        }
                    }
                    topk_sorted.clear();
                    topk_sorted.extend(topk_heap.drain());
                    topk_sorted.sort_unstable();
                });
                if let Some(t0) = heap_t0 {
                    prof_phases::CHUZC1_HEAP.fetch_add(t0.elapsed().as_nanos() as usize, std::sync::atomic::Ordering::Relaxed);
                }
                let mut stopped = false;
                timed!(profile_phases, prof_phases::BFRT, {
                    for i in 0..topk_sorted.len() {
                        if bfrt_step!(topk_sorted[i]) {
                            stopped = true;
                            break;
                        }
                    }
                });
                // 止まった、または候補を使い切った (この組が満杯でない)。
                if stopped || topk_sorted.len() < group {
                    break;
                }
                after = topk_sorted.last().copied();
                group = group.saturating_mul(4);
            }
            candidates.clear();
        } else {
            let heap_t0 = profile_phases.then(std::time::Instant::now);
            let mut heap: BinaryHeap<Reverse<Cand>> = timed!(profile_phases, prof_phases::CHUZC1, {
                heap_buf.clear();
                heap_buf.extend(candidates.drain(..).map(Reverse));
                BinaryHeap::from(std::mem::take(&mut heap_buf))
            });
            if let Some(t0) = heap_t0 {
                prof_phases::CHUZC1_HEAP.fetch_add(t0.elapsed().as_nanos() as usize, std::sync::atomic::Ordering::Relaxed);
            }
            timed!(profile_phases, prof_phases::BFRT, {
                while let Some(Reverse(cand)) = heap.pop() {
                    let idx = sorted_prefix.len();
                    sorted_prefix.push(cand);
                    let Some(width) = cache.width(cand.j) else {
                        k_star = Some(idx);
                        break;
                    };
                    let new_cum = cum.add(width.scale(cand.hat_alpha.abs()));
                    if bfrt_reached(w_r, new_cum, x_b_base[r]) {
                        k_star = Some(idx);
                        break;
                    }
                    cum = new_cum;
                }
            });
            heap_buf = heap.into_vec();
        }
        // chuzc1 が作った並び順の候補列: `bland_mode` なら全体を並べた `candidates`、
        // そうでなければ遅延構築した `sorted_prefix`(`[0, k_star]` のみ。パス 2 と
        // フリップはそこしか参照しない)。
        // 試作 `ENOMOTO_SIMPLEX_HARRIS2=1` (既定では使わない。analysis/rootlp_simplex_fail_20261105.md): HiGHS 流の前向きの Harris。
        // パス 1 の止まった候補 `kc` (= `sorted_prefix[k_star]`) の |alpha| が `ENOMOTO_T_SIMPLEX_H2_SMALL` (既定 1e30 = ほぼいつも。無限大にすると supportcase42 は解けない: |alpha| が 1e30 を超える壊れた軸でも使ってしまう) 未満なら、`kc` 以降の
        // 候補の緩めた比 `ratio + Td / |alpha|` (`Td` = `ENOMOTO_T_SIMPLEX_H2_TD`、既定 1e-8。1e-7・1e-9 では supportcase42 の仕上げが時間切れ) の最小 `theta_max` までの候補から
        // |alpha| 最大の候補を入れる列にする (`kc` の位置に置く。前の候補はこれまでどおりフリップ)。飛ばした候補の被約費用の
        // 符号の誤り (高々 `Td` 程度) は、双対の更新の後で費用をずらして 0 に戻す (`harris2_skip`)
        if lc.on() && BIG && chuzc1_topk > 0 && !bland_mode {
            // 候補を使い切った求解 (`candidates` は上で空にする) では止まった位置だけ数える
            if lc_topk_n >= chuzc1_topk_min_cands || fast_n.is_some() {
                lc.add(dcl::TOPK, 1);
                let ks = k_star.unwrap_or(sorted_prefix.len());
                lc.add_if(dcl::TOPK + 1, ks >= 64);
                lc.add_if(dcl::TOPK + 2, ks >= 128);
                lc.add_if(dcl::TOPK + 3, ks >= 256);
            }
            if fast_n.is_none() {
                lc.add_if(dcl::TOPK + 4, lc_topk_n * 2 >= chuzc1_topk_min_cands && lc_topk_n < chuzc1_topk_min_cands);
                lc.add_if(dcl::TOPK + 5, lc_topk_n >= chuzc1_topk_min_cands && lc_topk_n < 2 * chuzc1_topk_min_cands);
            }
        }
        if !price_chk_order.is_empty() && !bland_mode && harris2_k > 0 {
            // 照合 (密結果モード、行の少ない LP): 残った候補を触れた順に並べ直して選び直しても、`Zero` 列・歩進の取り出し列 (フリップする列と
            // 入る列) が同じか。`stuck_row` などで外した候補は `cand_scratch[..harris2_k]` にないので、集合はそのまま使う
            let mut at = vec![usize::MAX; n_total];
            for (i, c) in cand_scratch[..harris2_k].iter().enumerate() {
                at[c.j] = i;
            }
            let alt: Vec<Cand> = price_chk_order.iter().filter(|&&j| at[j] != usize::MAX).map(|&j| cand_scratch[at[j]]).collect();
            assert_eq!(alt.len(), harris2_k);
            let (mut z, mut stop): (Option<Cand>, Option<Cand>) = (None, None);
            for c in &alt {
                if nb_status[c.j] == Some(NbStatus::Zero) {
                    let better = match z {
                        None => true,
                        Some(b) if zero_pick_alpha => c.hat_alpha.abs() > b.hat_alpha.abs() || (c.hat_alpha.abs() == b.hat_alpha.abs() && c.j < b.j),
                        Some(b) => c.j < b.j,
                    };
                    if better {
                        z = Some(*c);
                    }
                }
                if width_inf[c.j] && stop.map_or(true, |s| *c < s) {
                    stop = Some(*c);
                }
            }
            assert!(z.map(|c| c.j) == zero_pick.map(|c| c.j), "並びで Zero 列の選びが違う (iter {iter_idx})");
            if z.is_none() {
                let mut heap: BinaryHeap<Reverse<Cand>> = alt.iter().filter(|c| stop.map_or(true, |s| **c <= s)).map(|c| Reverse(*c)).collect();
                for c in &sorted_prefix {
                    assert!(heap.pop().is_some_and(|h| h.0.j == c.j), "並びで入る列・フリップする列が違う (iter {iter_idx})");
                }
                assert!(k_star.is_some() || heap.is_empty());
            }
            let seen = MEMLP_ORDER_CHECKS.fetch_add(1, std::sync::atomic::Ordering::Relaxed) + 1;
            if seen.is_power_of_two() {
                eprintln!("MEMLP_ORDER_CHECKS {seen}");
            }
        }
        harris2_skip.clear();
        if lc.on() && harris2_any && harris2_trouble_only && !safe_pivot {
            lc.add(dcl::H2, 1);
            lc.add_if(dcl::H2 + 1, 2 * numeric_trouble_count >= h2_trouble && numeric_trouble_count < h2_trouble);
            lc.add_if(dcl::H2 + 2, numeric_trouble_count >= h2_trouble && numeric_trouble_count < 2 * h2_trouble);
            lc.add_if(dcl::H2 + 3, numeric_trouble_count >= h2_trouble);
        }
        let harris2_on = harris2_any
            && if harris2_trouble_only { safe_pivot || numeric_trouble_count >= h2_trouble } else { !harris2_safe_only || safe_pivot };
        assert!(price_chk_order.is_empty() || !(harris2_on || bfrt_group_on), "並びを見る選びが `price_order_used` に入っていない");
        if harris2_on && zero_pick.is_none() && !bland_mode && harris2_k > 0 {
            if let Some(ks) = k_star {
                let kc = sorted_prefix[ks];
                if kc.hat_alpha.abs() < h2_small {
                    let mut theta_max = f64::INFINITY;
                    for c in &cand_scratch[..harris2_k] {
                        if *c >= kc {
                            theta_max = theta_max.min(c.ratio + h2_td / c.hat_alpha.abs());
                        }
                    }
                    let mut best = kc;
                    for c in &cand_scratch[..harris2_k] {
                        if *c >= kc && c.ratio <= theta_max && c.hat_alpha.abs() > best.hat_alpha.abs() {
                            best = *c;
                        }
                    }
                    if best.j != kc.j {
                        for c in &cand_scratch[..harris2_k] {
                            if *c >= kc && c.j != best.j && c.ratio < best.ratio {
                                harris2_skip.push(c.j);
                            }
                        }
                        sorted_prefix[ks] = best;
                        if pivlog_on {
                            pivlog_widened();
                        }
                    }
                }
            }
        }
        // 試作 `ENOMOTO_SIMPLEX_BFRT_GROUP=1` (既定では使わない、analysis/lpwarm_20261118): HiGHS (`HEkkDualRow::chooseFinal`) と同じく、
        // BFRT を Harris の組ごとに進める。組 = まだ見ていない候補のうち比が `theta_max = min (比 + Td / |alpha|)` 以下のもの
        // (`Td` = `ENOMOTO_T_SIMPLEX_BG_TD`、既定 1e-9。1e-7 では supportcase42 の根の LP が 22692 → 7499 反復に減るが、neos-827175 の根の LP で飛ばした候補の費用のずらしが積もり、仕上げの主単体法が 1.3 万反復になる)。組を丸ごとフリップしても `w_r` に届かなければ組を丸ごとフリップして次の組へ、
        // 届く (または幅が無限の候補を含む) 組を最後の組とし、その中の |alpha| 最大の候補を入れる列にする (最後の組の他の候補はフリップしない)。
        // 今までの歩進は比の同点を列番号で切り、同点の中の候補を列番号順にフリップしてから、その位置で止まった (双対退化の強い LP、
        // supportcase42 では |alpha| の小さい列を入れたり、同点の箱型の列を何十本もフリップして主の値を壊し、出発の主実行不能 1 行から
        // 数百反復かかった)。最後の組で飛ばした候補の被約費用の符号の誤り (高々 `Td` 程度) は `harris2_skip` と同じく費用をずらして戻す
        let mut group_done = false;
        if bfrt_group_on && zero_pick.is_none() && !bland_mode && harris2_k > 0 && k_star.is_some() {
            // 並べ替えずに組を 1 つずつ取り出す (組 1 つに候補全体を 1 回なめる。組の数はフリップの数 + 1 で普通は少ない)。
            // `group_buf` にフリップする組の候補を順に積み、最後の組をその後ろに積む
            group_buf.clear();
            let all = &cand_scratch[..harris2_k];
            // 前の組までの比の上限 (これ以下の比の候補は見た)
            let mut lo = f64::NEG_INFINITY;
            let mut gcum = Affine1::ZERO;
            let mut out_len = 0usize;
            let mut final_pick: Option<(usize, usize)> = None;
            // 組を取り出した数。2 組を越えたら残りの候補を 1 回だけ比の順に並べ、前から順に組を切る (組が多い反復で候補全体を何度もなめない)
            let mut groups = 0usize;
            // 並べた残りの候補 (`group_rest`) の次に見る位置。`None` は並べる前
            let mut rest_pos: Option<usize> = None;
            loop {
                let start = group_buf.len();
                let mut ncum = gcum;
                let mut fin = false;
                let tmax;
                if let Some(pos) = rest_pos {
                    // 並べた残りから: 比の順に、比が組の上限以下のあいだ足す (上限は足した候補の `比 + Td / |alpha|` の最小。
                    // 後ろの候補はそれより大きい比なので上限を下げない)
                    let mut t = f64::INFINITY;
                    let mut e = pos;
                    while e < group_rest.len() && group_rest[e].ratio <= t {
                        let c = group_rest[e];
                        t = t.min(c.ratio + bg_td / c.hat_alpha.abs());
                        group_buf.push(c);
                        match cache.width(c.j) {
                            None => fin = true,
                            Some(w) => ncum = ncum.add(w.scale(c.hat_alpha.abs())),
                        }
                        e += 1;
                    }
                    rest_pos = Some(e);
                    tmax = t;
                } else {
                    let mut t = f64::INFINITY;
                    for c in all {
                        if c.ratio > lo {
                            t = t.min(c.ratio + bg_td / c.hat_alpha.abs());
                        }
                    }
                    if !t.is_finite() {
                        break;
                    }
                    for c in all {
                        if c.ratio > lo && c.ratio <= t {
                            group_buf.push(*c);
                            match cache.width(c.j) {
                                None => fin = true,
                                Some(w) => ncum = ncum.add(w.scale(c.hat_alpha.abs())),
                            }
                        }
                    }
                    tmax = t;
                }
                let end = group_buf.len();
                if end == start {
                    break;
                }
                groups += 1;
                if !fin && !bfrt_reached(w_r, ncum, x_b_base[r]) {
                    // 組の中は比の順に並べる (フリップの順は結果に効かないが、`sorted_prefix` の比の昇順の前提を保つ)
                    group_buf[start..end].sort_unstable();
                    gcum = ncum;
                    out_len = end;
                    lo = tmax;
                    if rest_pos.is_none() && groups >= 2 {
                        group_rest.clear();
                        group_rest.extend(all.iter().filter(|c| c.ratio > lo).copied());
                        group_rest.sort_unstable();
                        rest_pos = Some(0);
                    }
                    continue;
                }
                let mut best = start;
                for idx in start..end {
                    let (a, b) = (group_buf[idx].hat_alpha.abs(), group_buf[best].hat_alpha.abs());
                    if a > b || (a == b && group_buf[idx] < group_buf[best]) {
                        best = idx;
                    }
                }
                // `ENOMOTO_SIMPLEX_HARRIS_D` のピボットの守り: 最後の組の |alpha| 最大が小さい (`ENOMOTO_T_SIMPLEX_HW_SMALL`、既定 1e-6) なら組の選びを使わず、
                // 今までの比の空間の Harris (パス 2) で選ぶ (窓が |alpha| の小さい候補ほど広くなるので、小さい軸だけの組になりうる)
                if harris_d && !bfrt_group_mode('g') && group_buf[best].hat_alpha.abs() < hw_small {
                    HARRIS_D_GUARD.with(|c| c.set(c.get() + 1));
                    break;
                }
                final_pick = Some((best, end));
                break;
            }
            if let Some((best, end)) = final_pick {
                harris2_skip.clear();
                for idx in out_len..end {
                    if idx != best && group_buf[idx].ratio < group_buf[best].ratio {
                        harris2_skip.push(group_buf[idx].j);
                    }
                }
                sorted_prefix.clear();
                sorted_prefix.extend_from_slice(&group_buf[..out_len]);
                sorted_prefix.push(group_buf[best]);
                k_star = Some(out_len);
                cum = gcum;
                group_done = true;
            }
        }
        let sorted: &[Cand] = if bland_mode && zero_pick.is_none() { &candidates[..] } else { &sorted_prefix[..] };
        let Some(k_star) = k_star else {
            for &j in &touched_cols {
                a_p[j] = AP_EMPTY;
                touched[j] = false;
            }
            touched_cols.clear();
            // 上の `Eligible = empty` と同じガード: 更新済みの分解からは実行不能と結論せず、
            // 新しい分解で反復をやり直す。
            if lu.update_count() > 0 {
                if profile_phases {
                    prof_phases::REFACTOR_COUNT.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                    prof_phases::REFACTOR_CAUSE_INFEAS_CHECK.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                }
                timed!(profile_phases, prof_phases::REFACTOR, {
                    lu = refactor_main!();
                    let (fresh_base, fresh_slope) = resync_x_b(std, &cache, &nb_status, &lu, phase, false, &mut lu_scratch, &mut x_b_base, &mut x_b_slope)?;
                    rhs_inc_base = fresh_base;
                    rhs_inc_slope = fresh_slope;
                    rebuild_rows(&mut infeasible_rows, &mut row_dev, m, &row_bounds, &x_b_base, &x_b_slope);
                    fresh_d_into(std, &lu, &basis, &basis_pos, &active_cost, &mut fresh_d_cb, &mut lu_scratch, &mut fresh_d_y, &mut d);
                    if dse_refresh_on_refactor {
                        dse = super::DseState::from_basis(m, &lu);
                        dse_age0 = u64::MAX;
                    }
                });
                continue;
            }
            // 作業 #5 M2(上の `Eligible = ∅` と同じガード)。
            infeas_check!("bfrt_exhausted", iter_idx, r, w_r);
            // 全候補をフリップしてもまだ足りない: 論文 5.4 節 Step 2(c) の実行不能判定の BFRT 版で、真の実行不能。
            if env_str!("ENOMOTO_DEBUG_EXT_INFEASIBLE").is_some() {
                eprintln!(
                    "DEBUG_EXT_INFEASIBLE: site=bfrt_exhausted iter={iter_idx} r={r} basis_r={} d_dir={d_dir} w_r=({},{}) n_candidates={} cum=({},{}) remaining_m_side={remaining_m_side}",
                    basis[r], w_r.base, w_r.slope, n_candidates, cum.base, cum.slope
                );
            }
            if profile_phases {
                prof_phases::report(wall_t0.elapsed().as_nanos() as usize);
                ftran_kind::report(m);
            }
            if phase == Phase::A {
                // 段階 A は実行不能を証明できない(傾き問題は `x^1 = 0` で実行可能、論文 7.1 節)ので数値的破綻として `None`。
                if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
                    eprintln!("DEBUG_EXT_BAILOUT: stage A found no entering column at iter={iter_idx} r={r} (numerical)");
                }
                return None;
            }
            crate::phase_timing::mark("stage_b_infeasible");
            xprof("main_inf");
            // 実行不能の証明 (Farkas の双対射線、標準形の行): 離基行の BTRAN `rho = B^-T e_r`
            if WANT_DUALS.with(|w| w.get()) {
                LAST_RAY.with(|l| *l.borrow_mut() = Some(rho.to_vec()));
            }
            return Some(SimplexResult { status: Status::Infeasible, x: None });
        };

        // Harris 型パス 2(`HARRIS_RATIO_TOL` 参照): `k_star` から後ろ向きにだけ(前向きは不可)、
        // 比が平坦な窓の中で |ピボット| 最大の候補を探してそれでピボットする。それより前の
        // 候補はフリップする(パス 1 が `k_star` までのフリップで `w_r` を超えないことを
        // 示しているので、より短い接頭辞も超えない)。`best_idx`: 実際にピボットする候補の位置。
        if env_str!("ENOMOTO_DEBUG_TIE_CANDS").is_some() && iterlog_on() {
            let v: Vec<String> = sorted.iter().take(k_star + 3).map(|c| format!("{}:{:.17e}:{:.17e}", c.j, c.ratio, c.hat_alpha)).collect();
            eprintln!("TIECANDS it={iter_idx} k_star={k_star} n={n_candidates} w_r={:.17e} {}", w_r.base, v.join(" "));
        }
        let mut best_idx = k_star;
        timed!(profile_phases, prof_phases::BFRT, {
            let min_ratio = sorted[k_star].ratio - tunable!("ENOMOTO_T_HARRIS_RATIO_TOL", HARRIS_RATIO_TOL, f64);
            let mut window_start = k_star;
            while window_start > 0 && sorted[window_start - 1].ratio >= min_ratio {
                window_start -= 1;
            }
            let mut best_abs = sorted[k_star].hat_alpha.abs();
            if stable_tie_on() {
                // 試作 `ENOMOTO_SIMPLEX_STABLE_TIE`: |alpha| も相対 [`LEX_REL_TOL`] で比べ、同点 (丸めだけの違い) は窓の中の並び
                // (`(ratio, j)` の昇順) の先頭を選ぶ (既定は窓の最後 `k_star` から始めて真に大きいものだけ選ぶので、
                // 1 と 1 + 2e-15 のような丸めの差で入る列が変わる)
                best_idx = window_start;
                best_abs = sorted[window_start].hat_alpha.abs();
                for (idx, cand) in sorted.iter().enumerate().take(k_star + 1).skip(window_start + 1) {
                    let abs_a = cand.hat_alpha.abs();
                    if abs_a > best_abs * (1.0 + LEX_REL_TOL) {
                        best_abs = abs_a;
                        best_idx = idx;
                    }
                }
            } else {
            for (idx, cand) in sorted.iter().enumerate().take(k_star + 1).skip(window_start) {
                let abs_a = cand.hat_alpha.abs();
                if abs_a > best_abs {
                    best_abs = abs_a;
                    best_idx = idx;
                }
            }
            }
            // 試作 `ENOMOTO_SIMPLEX_HARRIS_WIDE=1` (既定では使わない。analysis/rootlp_simplex_fail_20261105.md): 窓の中の最大の
            // |alpha| が `ENOMOTO_T_SIMPLEX_HW_SMALL` (既定 1e-6) 未満なら、比が `ENOMOTO_T_SIMPLEX_HW_TOL` (既定 1e-5) 以内の
            // 手前の候補まで窓を広げて |alpha| 最大の候補を選ぶ。手前の候補で止まると双対の歩みが短くなるだけで、
            // どの被約費用も符号を変えない (双対実行可能のまま)
            if harris_wide_on && best_abs < hw_small && window_start > 0 {
                let min2 = sorted[k_star].ratio - hw_tol;
                let mut ws = window_start;
                while ws > 0 && sorted[ws - 1].ratio >= min2 {
                    ws -= 1;
                }
                for (idx, cand) in sorted.iter().enumerate().take(window_start).skip(ws) {
                    let abs_a = cand.hat_alpha.abs();
                    if abs_a > best_abs {
                        best_abs = abs_a;
                        best_idx = idx;
                    }
                }
                if pivlog_on && best_idx < window_start {
                    pivlog_widened();
                }
            }
            // 診断: 窓の大きさと、窓内に(選ばれなかった)M 側候補があったかを数える。
            if profile_phases {
                prof_phases::HARRIS_WINDOW_SIZE_SUM.fetch_add(k_star - window_start + 1, std::sync::atomic::Ordering::Relaxed);
                let window_has_m_elsewhere = sorted[window_start..=k_star].iter().enumerate().any(|(off, cand)| {
                    let idx = window_start + off;
                    if idx == best_idx || !delta[cand.j].is_flagged() {
                        return false;
                    }
                    match nb_status[cand.j] {
                        Some(NbStatus::Lower) => delta[cand.j].has_lower(),
                        Some(NbStatus::Upper) => delta[cand.j].has_upper(),
                        Some(NbStatus::Zero) | None => false,
                    }
                });
                if window_has_m_elsewhere {
                    prof_phases::HARRIS_WINDOW_M_MISS.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                }
            }
        });
        // 試作 `ENOMOTO_SIMPLEX_BFRT_GROUP`: 組ごとの選び方で決めた候補をそのまま入れる (後ろ向きの窓で選び直さない)
        if group_done {
            best_idx = k_star;
        }

        // BFRT 結合フリップ: フリップする全候補の境界変化量(符号付きの `width_affine`)を
        // `Affine1` のチャネルごとに 1 本の疎右辺へ集約し、各チャネル 1 回の FTRAN で解く
        // (密/疎は `should_use_dense_solve` で切り替え)。反転前の `nb_status` を読むので
        // 反転確定ループより前に実行する。`x_b_base`/`x_b_slope` への反映は入る列の FTRAN の後
        // (`combined_pending`)で、既定では入る列の `x_B` 更新ループの中で行う
        // (`merge_flip_xb`)。`theta` は行 `r` のフリップ後の値から計算する。
        if profile_phases {
            prof_phases::BFRT_FLIPS.fetch_add(best_idx, std::sync::atomic::Ordering::Relaxed);
        }
        // `combined_pending`: 結合フリップの FTRAN 結果(`combined_deferred` のときは未求解の
        // 右辺)が `x_B(M)` への反映待ちか。反映は入る列の FTRAN(`x_B(M)` も
        // `InfeasibleRows` も読まない)の直後に行うので、遅らせても経路は変わらない。
        let mut combined_pending = false;
        // 基底チャネルの求解を入る列の融合 FTRAN に相乗りさせるか。
        let mut combined_deferred = false;
        // 傾きチャネルに非ゼロ(M 項を持つフリップ)があったか。
        let mut combined_slope_nonzero = false;
        // 傾きチャネルの FTRAN 結果の非ゼロ数(遅延時に密度記録で使う)。
        let mut combined_slope_nnz = 0usize;
        // 結合フリップ結果の非ゼロ数の上界(両チャネルの和)。`x_B` 更新の一覧/全走査の選択用。
        let mut combined_nnz = 0usize;
        timed!(profile_phases, prof_phases::BFRT, {
            // フリップ列の幅に `M` 項がある(`width.slope != 0`)か。無ければ `combined_slope` は
            // すべて正確な(符号付き)0 なので傾きチャネルの FTRAN を省略し、その合成クロックの
            // tick とゼロ密度サンプルだけを再現する(CLOCK トリガと密/疎切り替え、ひいては
            // ピボット経路はビット単位で不変)。
            let mut slope_nonzero = false;
            for cand in &sorted[..best_idx] {
                let old = nb_status[cand.j].unwrap();
                let width = cache.width(cand.j).unwrap();
                debug_assert_ne!(old, NbStatus::Zero, "a `Zero` column is never flipped");
                let sigma = if old == NbStatus::Lower { 1.0 } else { -1.0 };
                let delta_x = width.scale(sigma);
                if delta_x.slope != 0.0 {
                    slope_nonzero = true;
                    for &(i, v) in std.cols.col(cand.j) {
                        if !combined_touched_flag[i] {
                            combined_touched_flag[i] = true;
                            combined_touched.push(i);
                        }
                        combined_base[i] += v * delta_x.base;
                        combined_slope[i] += v * delta_x.slope;
                    }
                } else if phase != Phase::A {
                    // (段階 A: 傾きを持たないフリップ(箱型列、`s_j = 0`)は段階 A が追跡しない
                    // 切片 `x^0` しか動かさないので、解くべき寄与は無い。)
                    for &(i, v) in std.cols.col(cand.j) {
                        if !combined_touched_flag[i] {
                            combined_touched_flag[i] = true;
                            combined_touched.push(i);
                        }
                        combined_base[i] += v * delta_x.base;
                    }
                }
            }
            if !combined_touched.is_empty() {
                #[cfg(test)]
                COMBINED_FLIP_COUNT.fetch_add(best_idx, std::sync::atomic::Ordering::Relaxed);
                // 両チャネルは同じ右辺パターンを同じ基底で解くので密度履歴を共有する。
                if profile_phases && density_bfrt.predicts_dense() && !lu.should_use_dense_solve(combined_touched.len()) {
                    prof_phases::DENSITY_GATE_FTRANS.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                }
                if phase == Phase::A {
                    // 段階 A: 傾きチャネルのみ(基底チャネルは恒等的に 0 なので解かず、
                    // 入る列の FTRAN にも融合しない)。`combined_alpha_base` は段階 A では
                    // 書かれず 0 のまま。
                    debug_assert!(slope_nonzero);
                    let slope_nnz = if lu.should_use_dense_solve_tracked(combined_touched.len(), &density_bfrt) {
                        lu.solve_into(&combined_slope, &mut lu_scratch, &mut combined_alpha_slope)
                    } else {
                        sparse_slope_buf.clear();
                        sparse_slope_buf.extend(combined_touched.iter().map(|&i| (i, combined_slope[i])));
                        lu.solve_sparse_into(&sparse_slope_buf, &mut sparse_scratch, &mut gp_scratch, &mut combined_alpha_slope)
                    };
                    cas_track.set_full();
                    density_bfrt.record(slope_nnz, m);
                    combined_nnz = slope_nnz;
                } else if lu.should_use_dense_solve_tracked(combined_touched.len(), &density_bfrt) {
                    // 傾きチャネル(まれ)はここで単独に解く。基底チャネルは入る列の融合 FTRAN に
                    // 相乗りする (`combined_deferred`) か、ここで解く。密度サンプルはどちらでも
                    // (基底, 傾き) の順に記録する。
                    let slope_nnz = if slope_nonzero {
                        cas_track.set_full();
                        lu.solve_into(&combined_slope, &mut lu_scratch, &mut combined_alpha_slope)
                    } else {
                        lu.add_zero_rhs_solve_ticks(false);
                        0
                    };
                    // 基底チャネルはこの後の融合 FTRAN かここで全体を書く。
                    cab_track.set_full();
                    if fused_bfrt_ftran && fused_dse_ftran {
                        combined_deferred = true;
                        combined_slope_nnz = slope_nnz;
                    } else {
                        let base_nnz = lu.solve_into(&combined_base, &mut lu_scratch, &mut combined_alpha_base);
                        density_bfrt.record(base_nnz, m);
                        density_bfrt.record(slope_nnz, m);
                        combined_nnz = base_nnz + slope_nnz;
                        if profile_phases {
                            prof_phases::DENSITY_BFRT_PPT.store((density_bfrt.expected() * 1000.0) as usize, std::sync::atomic::Ordering::Relaxed);
                        }
                    }
                } else {
                    sparse_base_buf.clear();
                    sparse_slope_buf.clear();
                    sparse_base_buf.extend(combined_touched.iter().map(|&i| (i, combined_base[i])));
                    // 結果密度が低ければ `U` 段を超疎で解く(入る列の FTRAN と同じ `HYPER_DENSITY`、ビット同一)。
                    // (大きな問題のみ。`solve_sparse_into_hyper`)
                    let u_hyper_gate = sparse_lu::hyper_density();
                    gp_scratch.u_hyper = BIG && density_bfrt.expected() < u_hyper_gate;
                    let base_nnz = if flip_solve_track {
                        lu.solve_sparse_into_hyper_tracked(&sparse_base_buf, &mut sparse_scratch, &mut gp_scratch, &mut combined_alpha_base, &mut cab_track)
                    } else if BIG {
                        cab_track.set_full();
                        lu.solve_sparse_into_hyper(&sparse_base_buf, &mut sparse_scratch, &mut gp_scratch, &mut combined_alpha_base)
                    } else {
                        lu.solve_sparse_into(&sparse_base_buf, &mut sparse_scratch, &mut gp_scratch, &mut combined_alpha_base)
                    };
                    let slope_nnz = if slope_nonzero {
                        sparse_slope_buf.extend(combined_touched.iter().map(|&i| (i, combined_slope[i])));
                        if flip_solve_track {
                            lu.solve_sparse_into_hyper_tracked(&sparse_slope_buf, &mut sparse_scratch, &mut gp_scratch, &mut combined_alpha_slope, &mut cas_track)
                        } else if BIG {
                            cas_track.set_full();
                            lu.solve_sparse_into_hyper(&sparse_slope_buf, &mut sparse_scratch, &mut gp_scratch, &mut combined_alpha_slope)
                        } else {
                            lu.solve_sparse_into(&sparse_slope_buf, &mut sparse_scratch, &mut gp_scratch, &mut combined_alpha_slope)
                        }
                    } else {
                        lu.add_zero_rhs_solve_ticks(true);
                        0
                    };
                    gp_scratch.u_hyper = false;
                    density_bfrt.record(base_nnz, m);
                    density_bfrt.record(slope_nnz, m);
                    combined_nnz = base_nnz + slope_nnz;
                    if profile_phases {
                        prof_phases::DENSITY_BFRT_PPT.store((density_bfrt.expected() * 1000.0) as usize, std::sync::atomic::Ordering::Relaxed);
                    }
                }
                combined_pending = true;
                combined_slope_nonzero = slope_nonzero;
            }

            for cand in &sorted[..best_idx] {
                let old = nb_status[cand.j].unwrap();
                let new = match old {
                    NbStatus::Lower => NbStatus::Upper,
                    NbStatus::Upper => NbStatus::Lower,
                    NbStatus::Zero => unreachable!("a `Zero` column is never flipped"),
                };
                if profile_phases && delta[cand.j].is_flagged() {
                    let lands_on_m = match new {
                        NbStatus::Lower => delta[cand.j].has_lower(),
                        NbStatus::Upper => delta[cand.j].has_upper(),
                        NbStatus::Zero => false,
                    };
                    if lands_on_m {
                        prof_phases::M_ENTER_VIA_FLIP.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                    }
                }
                nb_status[cand.j] = Some(new);
                NbObj::moved(&nb_obj, std, &cache, n_orig, cand.j, Some(old), Some(new));
                pivot_flips.push(cand.j);
            }
        });
        // 入る列 `q`、その被約費用 `dj_q`、PRICE によるピボット要素 `alpha_q`。
        let q = sorted[best_idx].j;
        let dj_q = d[q];
        let alpha_q = a_p[q];
        if profile_phases && dj_q.abs() <= 1e-9 {
            prof_phases::DEGENERATE_PIVOTS.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
        }
        if debug_dual_check {
            prev_q = Some(q);
            prev_r = Some(r);
            prev_alpha_q = alpha_q;
            prev_dj_q = dj_q;
            prev_pivot_debug = Some((a_p.clone(), sorted[..best_idx].iter().map(|c| c.j).collect(), sorted.len()));
        }

        // FTRAN: `alpha_full = B^-1 A_q`(ピボット前の `lu` に対して)。DSE 重み更新、
        // `x_B(M)` の増分更新、下の updateVerify で使う。`alpha_q` と `alpha_full[r]` は
        // 同じピボット要素を別経路(BTRAN+内積 と FTRAN)で求めたもの。
        // 列の非ゼロ数と結果密度履歴で密/疎ソルブを切り替え、FT 更新用に `a_tilde`(L/R 後・U 前の中間値)を
        // kernel に記録する。
        // DSE の `tau = B^-1 rho` が融合 FTRAN で求まったか。
        let mut tau_ready = false;
        // 遅延した結合フリップ基底チャネルの FTRAN 結果の非ゼロ数。
        let mut combined_base_nnz = 0usize;
        // `alpha_full` の非ゼロ数(FTRAN 自身が数えた値)。
        let mut alpha_nnz = m;
        // 融合 FTRAN が `tau` を求めたときの結果非ゼロ数。
        let mut tau_nnz: Option<usize> = None;
        // C5: `tau` の結果密度がこの値未満なら `U` 段を超疎で解く(`HYPER_DENSITY`)。
        let u_hyper_tau_gate = sparse_lu::hyper_density();
        rho_steps.set_u_hyper(density_tau.expected() < u_hyper_tau_gate);
        lc.gate(dcl::UHT, density_tau.expected(), u_hyper_tau_gate);
        lc.gate(dcl::UHC, kernel.density_col().expected(), sparse_lu::hyper_density());
        lc.gate(dcl::DRHS, kernel.density_col().expected(), crate::params::lu::EXPECTED_DENSE_FRACTION);
        // 部分 `tau` は DSE 重み更新が入る列の非ゼロ行だけを読む場合(フリップ結果の併合なし)に限る。
        kernel.ftran_track().partial_tau = partial_tau && !combined_pending;
        let mut kind_t: Option<usize> = None;
        timed!(profile_phases, prof_phases::FTRAN, {
            if profile_phases && kernel.density_col().predicts_dense() && !lu.should_use_dense_solve(std.cols.col(q).len()) {
                prof_phases::DENSITY_GATE_FTRANS.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
            }
            // 入る列と `tau` の結果がどちらも密と見込めるときだけ、密経路で 2〜3 本の FTRAN を並列に解く
            // (`FtLu::solve_into_pair_capture_tracked`)。片方が疎なら融合版のほうが速い (irish-electricity の `alpha` は 25%)。
            let par_ftran_dense = {
                let th = tunable!("ENOMOTO_T_PAR_FTRAN_MIN_DENSITY", PAR_FTRAN_MIN_DENSITY, f64);
                kernel.density_col().expected() >= th && density_tau.expected() >= th
            };
            // DSE の `tau = B^-1 rho_p` (と遅延した BFRT 結合フリップの基底チャネル) を入る列の FTRAN と同じ走査に融合する
            // (単体法系の共通部品 `kernel.ftran_fused`。密/疎の切り替え・超疎 `U` 段・`a_tilde` の記録もそこで行う)。
            let fuse = if combined_deferred {
                FtranFuse::TauFlip(&rho, &combined_base)
            } else if fused_dse_ftran {
                FtranFuse::Tau(&rho)
            } else {
                FtranFuse::None
            };
            let lc_t0 = lc.now();
            let kind_t0 = (ftran_kind::every() > 0 && iter_idx % ftran_kind::every() == 0).then(std::time::Instant::now);
            let (a_nnz, b_nnz, c_nnz) =
                kernel.ftran_fused::<BIG>(&lu, std.cols.col(q), fuse, &mut alpha_full, &mut tau, &mut combined_alpha_base, Some(&mut rho_steps), par_ftran_dense);
            lc.add_ns(dcl::SOLVEUS + 1, lc_t0);
            kind_t = kind_t0.map(|t| t.elapsed().as_nanos() as usize);
            if let Some(c) = c_nnz {
                combined_base_nnz = c;
            }
            if b_nnz.is_some() {
                tau_ready = true;
                tau_nnz = b_nnz;
            }
            alpha_nnz = a_nnz;
            if let Some(n) = tau_nnz {
                // 作業 #10 (B): 部分 `tau` の非ゼロ数は入る列の非ゼロ行の分だけで `tau` の密度ではないので、
                // 密度の移動平均 (超疎 `U` 段の選択と合成クロックが読む) には入れない。
                if !(BIG && partial_tau_skip_density && kernel.ftran_track().tau_is_partial()) {
                    density_tau.record(n, m);
                }
            }
            if profile_phases {
                prof_phases::DENSITY_COL_AQ_PPT.store((kernel.density_col().expected() * 1000.0) as usize, std::sync::atomic::Ordering::Relaxed);
            }
        });
        if let Some(ns) = kind_t {
            ftran_kind::sample(&lu, m, std.cols.col(q), &rho, combined_deferred.then_some(&combined_base[..]), ns);
        }
        if combined_deferred {
            combined_nnz = combined_base_nnz + combined_slope_nnz;
            density_bfrt.record(combined_base_nnz, m);
            density_bfrt.record(combined_slope_nnz, m);
            if profile_phases {
                prof_phases::DENSITY_BFRT_PPT.store((density_bfrt.expected() * 1000.0) as usize, std::sync::atomic::Ordering::Relaxed);
            }
        }
        if combined_pending && !merge_flip_xb {
            combined_pending = false;
            timed!(profile_phases, prof_phases::BFRT, {
                // FTRAN のフィルインで入力パターン外にも非ゼロが出るので `0..m` を走査する。
                if combined_slope_nonzero {
                    for i in 0..m {
                        if combined_alpha_base[i] != 0.0 || combined_alpha_slope[i] != 0.0 {
                            x_b_base[i] -= combined_alpha_base[i];
                            x_b_slope[i] = snap_slope(x_b_slope[i] - combined_alpha_slope[i]);
                            refresh_row(&mut infeasible_rows, &mut row_dev, &row_bounds, &x_b_base, &x_b_slope, i);
                        }
                    }
                    for &i in &combined_touched {
                        rhs_inc_base[i] -= combined_base[i];
                        // 空の `rhs_inc_slope` は `delta = 0` 表現。非ゼロの傾き寄与が来たときだけ実体化する。
                        if rhs_inc_slope.is_empty() && combined_slope[i] != 0.0 {
                            rhs_inc_slope.resize(m, 0.0);
                        }
                        if !rhs_inc_slope.is_empty() {
                            rhs_inc_slope[i] -= combined_slope[i];
                        }
                        combined_base[i] = 0.0;
                        combined_slope[i] = 0.0;
                        combined_touched_flag[i] = false;
                    }
                } else {
                    // 傾きチャネルは省略済み(`slope_nonzero` 参照): その結果はすべて `±0.0` で、
                    // `!= 0.0` 判定にも `snap_slope(x - ±0.0) == x` にも影響しない。
                    for i in 0..m {
                        if combined_alpha_base[i] != 0.0 {
                            x_b_base[i] -= combined_alpha_base[i];
                            refresh_row(&mut infeasible_rows, &mut row_dev, &row_bounds, &x_b_base, &x_b_slope, i);
                        }
                    }
                    for &i in &combined_touched {
                        rhs_inc_base[i] -= combined_base[i];
                        combined_base[i] = 0.0;
                        combined_touched_flag[i] = false;
                    }
                }
                combined_touched.clear();
            });
        }

        // updateVerify(HiGHS `HEkkDualRow::updateVerify` 相当): ピボット要素を PRICE の値
        // (`alpha_q`)と FTRAN の値(`alpha_full[r]`)で照合する。`alpha_full` 由来の変更を
        // 確定する前に置く。失敗したらこのピボットを破棄し、再分解・`x_B(M)`/`InfeasibleRows`/
        // `d` の再同期をして次の反復で chuzr/chuzc をやり直す。この反復ですでに確定した
        // BFRT フリップは戻さない(独立した有効な退化ステップで、再同期がフリップ後の
        // `nb_status` から `x_B(M)` を作り直す)。
        //
        // 厳しい `pivot_values_agree` は `lu.update_count() > 0` のときだけ使う(再分解直後に
        // 拒否しても同じ選択が繰り返されるだけのため)。
        //
        // `pivot_grossly_inconsistent` は `update_count` によらず常に行う、ずっと緩い第 2 の
        // チェック: 2 つの値の桁がまったく合わない(片方が実質 0)ピボットを捕まえる。
        // そのまま `basis[r] = q` を確定すると基底行列が特異になり、以後の再計算はすべて
        // 無意味になるので、確定前のここでしか防げない。尺度は `FT_MIN_PIVOT` で下限を
        // 取らない(取ると小さな値同士の桁違いを見逃す)。`1e-300` は 0/0 の回避だけが目的。
        let pivot_grossly_inconsistent = super::basis_kernel::pivot_grossly_inconsistent(alpha_q, alpha_full[r]);
        // 特異になる基底の事前検査: `|alpha_r|` が `FT_MIN_PIVOT` 未満なら FT 更新はこのピボットを
        // 拒否し、`q` を入れた基底を丸ごと再分解することになる。その基底がほぼ一次従属だと再分解が
        // 特異で失敗し、確定済みの状態を戻せないまま `NotSolved` で抜けるしかない(greenbea_dual:
        // `|alpha_r|` = 3.5e-8、2.5e-9)。そこで確定前に `q` を入れた基底を試しに分解し、特異なら
        // 照合失敗と同じくこのピボットを破棄する(`(r, q)` を禁止して現在の基底で再同期し、選び直す)。
        // 試し分解は `|alpha_r|` が小さいときだけで、正則なら何も変えない(経路は従来どおり)。
        // 特異を一度でも検出したら、この求解の残りは安全モード(`safe_pivot`)にする。
        // 試し分解は [`super::basis_kernel::pivot_makes_singular`] (`|alpha_r|` が `FT_MIN_PIVOT` 未満のときだけ)。
        let pivot_makes_singular = !pivot_grossly_inconsistent && {
            let leaving = basis[r];
            let singular = super::basis_kernel::pivot_makes_singular(&mut basis_pos, leaving, q, r, alpha_full[r], |bp| {
                // 試し分解の失敗は求解の破綻ではないので、解き直しの判断に使うフラグは元に戻す。
                let bailout_before = SINGULAR_BAILOUT.with(|f| f.get());
                let singular = refactorize(std, bp, Some(&lu)).is_none();
                SINGULAR_BAILOUT.with(|f| f.set(bailout_before));
                singular
            });
            if singular && env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
                eprintln!("DEBUG_EXT: singular-pivot probe rejected iter={iter_idx} q={q} r={r} alpha_r={:.3e}", alpha_full[r]);
            }
            // 極小ピボットで基底が特異になりかける問題なので、以後この求解は安全モードで続ける
            // (破棄した行を再試行するとき、より大きな候補があれば極小ピボットを避ける)。
            // 最初からの解き直しより安い(greenbea_dual)。
            safe_pivot |= singular;
            singular
        };
        if pivlog_on {
            pivlog_record(alpha_full[r].abs(), lu.update_count());
        }
        if pivot_grossly_inconsistent || pivot_makes_singular || (!update_verify_disabled && super::basis_kernel::pivot_values_disagree(&lu, alpha_q, alpha_full[r])) {
            if pivlog_on {
                pivlog_discard();
            }
            if env_str!("ENOMOTO_DEBUG_D_DRIFT_EXT").is_some() {
                eprintln!("DEBUG_D_DRIFT: VERIFY_FAIL at iter={iter_idx} q={q} r={r} alpha_q={alpha_q} alpha_full_r={} upd={} gross={pivot_grossly_inconsistent} sing={pivot_makes_singular}", alpha_full[r], lu.update_count());
                // 診断 `ENOMOTO_DEBUG_VERIFY_RESID` (analysis/puriri_cutlp_20261106.md): 照合に落ちた軸で、今の LU (更新込み) と
                // 一から分解し直した LU (順序の使い回しなし) の FTRAN・BTRAN の残差と、2 つの軸の値を比べる
                if env_str!("ENOMOTO_DEBUG_VERIFY_RESID").is_some() {
                    let mut aq = vec![0.0; m];
                    for &(i, v) in std.cols.col(q) {
                        aq[i] = v;
                    }
                    let mut er = vec![0.0; m];
                    er[r] = 1.0;
                    let resid = |x: &[f64]| -> (f64, f64) {
                        let mut bx = aq.clone();
                        for (pos, &xv) in x.iter().enumerate() {
                            if xv != 0.0 {
                                for &(i, v) in std.cols.col(basis[pos]) {
                                    bx[i] -= v * xv;
                                }
                            }
                        }
                        (bx.iter().fold(0.0f64, |a, v| a.max(v.abs())), x.iter().fold(0.0f64, |a, v| a.max(v.abs())))
                    };
                    let resid_t = |y: &[f64]| -> (f64, f64) {
                        let mut e = 0.0f64;
                        for (pos, &var) in basis.iter().enumerate() {
                            let mut d: f64 = std.cols.col(var).iter().map(|&(i, v)| v * y[i]).sum();
                            if pos == r {
                                d -= 1.0;
                            }
                            e = e.max(d.abs());
                        }
                        (e, y.iter().fold(0.0f64, |a, v| a.max(v.abs())))
                    };
                    let mut scr = vec![0.0; m];
                    let mut x1 = vec![0.0; m];
                    lu.solve_into(&aq, &mut scr, &mut x1);
                    let mut y1 = vec![0.0; m];
                    lu.solve_transpose_into(&er, &mut scr, &mut y1);
                    let (rx1, nx1) = resid(&x1);
                    let (ry1, ny1) = resid_t(&y1);
                    let a_row1: f64 = aq.iter().zip(&y1).map(|(a, b)| a * b).sum();
                    let fresh = super::basis_kernel::factorize_basis(std, &basis_pos, None);
                    let (s2, ok2) = if let Some(f) = fresh.as_ref() {
                        let mut x2 = vec![0.0; m];
                        f.solve_into(&aq, &mut scr, &mut x2);
                        let mut y2 = vec![0.0; m];
                        f.solve_transpose_into(&er, &mut scr, &mut y2);
                        let (rx2, nx2) = resid(&x2);
                        let (ry2, ny2) = resid_t(&y2);
                        let a_row2: f64 = aq.iter().zip(&y2).map(|(a, b)| a * b).sum();
                        (format!("fresh: x_r={:.6e} rho.a_q={:.6e} ftran_resid={rx2:.2e} |x|={nx2:.2e} btran_resid={ry2:.2e} |rho|={ny2:.2e} lu_nnz={}", x2[r], a_row2, f.lu_nnz()), true)
                    } else {
                        ("fresh: singular".to_string(), false)
                    };
                    let _ = ok2;
                    eprintln!("VERIFY_RESID iter={iter_idx} upd={} cur: x_r={:.6e} rho.a_q={a_row1:.6e} ftran_resid={rx1:.2e} |x|={nx1:.2e} btran_resid={ry1:.2e} |rho|={ny1:.2e} | {s2}", lu.update_count(), x1[r]);
                }
            }
            discards_since_pivot += 1;
            super::price_drop_note(0, 1);
            let drop_caused = drop_watch.on && !pivot_makes_singular && super::price_drop_caused(std, &lu, q, &rho, alpha_full[r]);
            if !std::mem::replace(&mut any_discard, true) {
                super::price_drop_note(2, 1);
            }
            lc.add(dcl::DISC, 1);
            lc.add_if(dcl::DISC + 1, 2 * discards_since_pivot == discard_cycle_limit);
            lc.add_if(dcl::DISC + 2, discards_since_pivot == discard_cycle_limit);
            discards_since_pivot_max = discards_since_pivot_max.max(discards_since_pivot);
            if discard_cycle_limit > 0 && discards_since_pivot >= discard_cycle_limit {
                RESTART_BAILOUT.with(|f| f.set(true));
                if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
                    eprintln!("DEBUG_EXT_BAILOUT: {discards_since_pivot} discarded pivots in a row without a confirmed pivot at iter={iter_idx} (last r={r} q={q}) -> retry");
                }
                return None;
            }
            if stuck_row == Some(r) {
                stuck_row_streak += 1;
            } else {
                stuck_row = Some(r);
                stuck_row_streak = 1;
            }
            if discard_ban_multi && !discard_bans.contains(&(r, q)) {
                discard_bans.push((r, q));
            }
            if ban_discarded_candidates {
                if discard_row == Some(r) {
                    if !discard_banned_cols.contains(&q) {
                        discard_banned_cols.push(q);
                    }
                } else {
                    discard_row = Some(r);
                    discard_banned_cols.clear();
                    discard_banned_cols.push(q);
                }
            }
            // ここで捕まえた PRICE/FTRAN の不一致は分解の数値的破綻(`docs/lu_comparison_enomoto_vs_highs.md` §2.4)なので記録する。
            note_numeric_trouble!();
            if profile_phases {
                prof_phases::REFACTOR_COUNT.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                if pivot_grossly_inconsistent || pivot_makes_singular {
                    prof_phases::REFACTOR_CAUSE_ILLCOND.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                } else {
                    prof_phases::REFACTOR_CAUSE_VERIFY.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                }
            }
            timed!(profile_phases, prof_phases::REFACTOR, {
                lu = refactor_main!();
                let (fresh_base, fresh_slope) = resync_x_b(std, &cache, &nb_status, &lu, phase, false, &mut lu_scratch, &mut x_b_base, &mut x_b_slope)?;
                rhs_inc_base = fresh_base;
                rhs_inc_slope = fresh_slope;
                rebuild_rows(&mut infeasible_rows, &mut row_dev, m, &row_bounds, &x_b_base, &x_b_slope);
                fresh_d_into(std, &lu, &basis, &basis_pos, &active_cost, &mut fresh_d_cb, &mut lu_scratch, &mut fresh_d_y, &mut d);
                if dse_refresh_on_refactor {
                    dse = super::DseState::from_basis(m, &lu);
                    dse_age0 = u64::MAX;
                }
            });
            if drop_watch.on {
                let mut obj = (0.0, 0.0);
                for (pos, &v) in basis.iter().enumerate() {
                    obj.0 += active_cost[v] * x_b_slope.get(pos).copied().unwrap_or(0.0);
                    obj.1 += active_cost[v] * x_b_base[pos];
                }
                for j in 0..n_total {
                    if let (Some(st), true) = (nb_status[j], active_cost[j] != 0.0) {
                        let v = nb_value_affine(&cache, st, j)?;
                        obj.0 += active_cost[j] * v.slope;
                        obj.1 += active_cost[j] * v.base;
                    }
                }
                if drop_watch.discard(obj, infeasible_rows.rows.len(), drop_caused) {
                    price_drop.turn_on(m);
                }
            }
            for &j in &touched_cols {
                a_p[j] = AP_EMPTY;
                touched[j] = false;
            }
            touched_cols.clear();
            if combined_pending {
                // 未反映のフリップ結果: 上の再同期がフリップ後の `nb_status` から `x_B(M)` を
                // 作り直したので、結合右辺のバッファをリセットするだけでよい。
                for &i in &combined_touched {
                    combined_base[i] = 0.0;
                    combined_slope[i] = 0.0;
                    combined_touched_flag[i] = false;
                }
                combined_touched.clear();
            }
            continue;
        }

        // M フラグ列が `M` 側を離れるのは入る列 `q` になるときだけなので、ピボットが実際に
        // 確定したここで一度だけ解消済みにする(破棄されたピボットでは
        // `iters_since_m_progress` をリセットしない)。`delta[q].is_flagged()` なら
        // `q < n_orig` が保証される(スラックは M フラグを持たない)。自由列 (`MSide::Both`) も
        // 入基すれば同様に解消する。
        if profile_phases && q < n_orig && delta[q].is_flagged() {
            let q_was_m = match nb_status[q] {
                Some(NbStatus::Lower) => delta[q].has_lower(),
                Some(NbStatus::Upper) => delta[q].has_upper(),
                Some(NbStatus::Zero) | None => false,
            };
            if q_was_m {
                prof_phases::M_EXIT.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
            }
        }
        if q < n_orig && delta[q].is_flagged() && !resolved_m[q] {
            resolved_m[q] = true;
            remaining_m_side -= 1;
            iters_since_m_progress = 0;
        }
        discards_since_pivot = 0;
        if discard_ban_multi && !discard_bans.is_empty() {
            discard_bans.clear();
            discard_row = None;
            discard_banned_cols.clear();
        }
        // ここに来たのは行 `r` のピボットが確定したとき(破棄分岐は必ず `continue`)なので、
        // この行について追跡していた連続破棄と禁止リストを解除する。
        if stuck_row == Some(r) {
            stuck_row = None;
            stuck_row_streak = 0;
        }
        if discard_row == Some(r) {
            discard_row = None;
            discard_banned_cols.clear();
        }

        // 入る列による `x_B(M)` の増分更新: `theta` は `q` が現在の非基底値から離基行の
        // 目標境界に到達するまでの移動量で、同じ反復のフリップを反映した後の
        // `x_b_base[r]`/`x_b_slope[r]` から計算する。`nb_status[q]` はピボット確定で消える前に
        // ここで読む。行 `r` 自身の新しい値は構成上 `target` に一致するので、下のループではなく
        // `nb_val_q + theta` を直接代入する。
        let old_status_q = nb_status[q].unwrap();
        if old_status_q == NbStatus::Zero {
            n_zero_nonbasic -= 1;
        }
        let nb_val_q = nb_value_affine(&cache, old_status_q, q)?;
        // 離基変数 `basis[r]` の目標境界(`d_dir` が選んだ側。無限側が選ばれることは無い)。
        let target = if d_dir > 0 { cache.lower(basis[r])? } else { cache.upper(basis[r])? };
        // 未反映のフリップ結果がある (`combined_pending`) 場合は、それを反映した後の行 `r` の値。
        let x_r = if combined_pending {
            let ca = combined_alpha_base[r];
            let cs = if combined_slope_nonzero { combined_alpha_slope[r] } else { 0.0 };
            if ca != 0.0 || cs != 0.0 {
                let xs = if combined_slope_nonzero { snap_slope(x_b_slope[r] - cs) } else { x_b_slope[r] };
                Affine1::new(x_b_base[r] - ca, xs)
            } else {
                Affine1::new(x_b_base[r], x_b_slope[r])
            }
        } else {
            Affine1::new(x_b_base[r], x_b_slope[r])
        };
        // `theta` の基底・傾き成分(`(x_r - target) / alpha_q`)。
        let theta_base = (x_r.base - target.base) / alpha_q;
        let theta_slope = (x_r.slope - target.slope) / alpha_q;
        // 下のループが触る行の一覧(S6): `alpha`(とフリップ結果)が疎なら、分岐なしの圧縮で
        // 非ゼロ行を昇順に列挙し、それだけを走査する。`0..m` 走査と同じ行を同じ順に訪れるので、
        // `x_B` の値も `InfeasibleRows` の変更順(chuzr のタイブレークに効く)もビット単位で同一。
        // `None` なら全行走査。
        if profile_phases {
            use std::sync::atomic::Ordering::Relaxed;
            prof_phases::XB_ALPHA_NNZ.fetch_add(alpha_nnz, Relaxed);
            prof_phases::XB_FLIP_NNZ.fetch_add(if combined_pending { combined_nnz } else { 0 }, Relaxed);
        }
        let xb_list_len: Option<usize> = {
            let est = alpha_nnz + if combined_pending { combined_nnz } else { 0 };
            lc.gate(dcl::XBL, est as f64, sparse_lu::expected_dense_gate() * m as f64);
            if (est as f64) <= sparse_lu::expected_dense_gate() * m as f64 {
                // 策13 の一部: フリップ結果と入る列の結果の非ゼロ位置がすべて記録されていれば、その和集合から
                // 非ゼロ行を昇順に集める (`compact_rows` と同じ行の集合・順序)。
                let union_lists = if flip_track && combined_pending {
                    match (kernel.ftran_track().alpha.indices(), cab_track.indices(), if combined_slope_nonzero { cas_track.indices() } else { Some(&[][..]) }) {
                        (Some(a), Some(b), Some(c)) => Some((a, b, c)),
                        _ => None,
                    }
                } else {
                    None
                };
                Some(if let Some((la, lb, lc)) = union_lists {
                    xb_union.clear();
                    for &i in la.iter().chain(lb).chain(lc) {
                        let nz = alpha_full[i] != 0.0 || combined_alpha_base[i] != 0.0 || (combined_slope_nonzero && combined_alpha_slope[i] != 0.0);
                        if nz {
                            xb_union.push(i);
                        }
                    }
                    xb_union.sort_unstable();
                    xb_union.dedup();
                    for (k, &i) in xb_union.iter().enumerate() {
                        xb_rows[k] = i as u32;
                    }
                    xb_union.len()
                } else if combined_pending && combined_slope_nonzero {
                    compact_rows(m, &mut xb_rows, |i| (alpha_full[i].to_bits() | combined_alpha_base[i].to_bits() | combined_alpha_slope[i].to_bits()) << 1)
                } else if combined_pending {
                    compact_rows(m, &mut xb_rows, |i| (alpha_full[i].to_bits() | combined_alpha_base[i].to_bits()) << 1)
                } else if let Some(idx) = if BIG { kernel.ftran_track().alpha.indices() } else { None } {
                    // 策5: 融合 FTRAN が記録した位置(超疎経路)から非ゼロ行を昇順に集める
                    // (`compact_rows` の `O(m)` 走査の代わり。同じ行の集合・順序)。
                    let mut k = 0usize;
                    for &i in idx {
                        if alpha_full[i] != 0.0 {
                            xb_rows[k] = i as u32;
                            k += 1;
                        }
                    }
                    xb_rows[..k].sort_unstable();
                    k
                } else {
                    compact_rows(m, &mut xb_rows, |i| alpha_full[i].to_bits() << 1)
                })
            } else {
                None
            }
        };
        let xb_fast = tunable!("ENOMOTO_T_XB_FAST", 1u8, u8) != 0;
        // 結果が密なとき、`x_B` 更新を行の区間ごとに並列に行うか (`xb_update_par`、ビット一致)。
        let xb_par_threads = {
            let min_m = tunable!("ENOMOTO_T_PAR_XB_MIN_M", PAR_XB_MIN_M, usize);
            let n_items = xb_list_len.unwrap_or(m);
            let t = rayon::current_num_threads().min(tunable!("ENOMOTO_T_PAR_XB_THREADS", PAR_XB_THREADS, usize));
            if BIG && min_m > 0 && m >= min_m && n_items >= tunable!("ENOMOTO_T_PAR_XB_MIN_ROWS", PAR_XB_MIN_ROWS, usize) && t > 1 {
                t
            } else {
                0
            }
        };
        if profile_phases && xb_list_len.is_some() {
            prof_phases::XB_LIST_USED.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
        }
        timed!(profile_phases, prof_phases::XB_UPDATE, {
            if xb_par_threads > 0 {
                let list = xb_list_len.map(|k| &xb_rows[..k]);
                let mode = if combined_pending {
                    XbMode::Flip { slope_nz: combined_slope_nonzero }
                } else if theta_slope == 0.0 {
                    XbMode::Plain { check_a: list.is_none() }
                } else {
                    XbMode::Slope { check_a: list.is_none() }
                };
                xb_update_par(list, m, xb_par_threads, mode, &alpha_full, theta_base, theta_slope, &combined_alpha_base, &combined_alpha_slope, &mut x_b_base, &mut x_b_slope, &mut infeasible_rows, &mut row_dev, &row_bounds);
                if combined_pending {
                    for &i in &combined_touched {
                        rhs_inc_base[i] -= combined_base[i];
                        if rhs_inc_slope.is_empty() && combined_slope[i] != 0.0 {
                            rhs_inc_slope.resize(m, 0.0);
                        }
                        if !rhs_inc_slope.is_empty() {
                            rhs_inc_slope[i] -= combined_slope[i];
                        }
                        combined_base[i] = 0.0;
                        combined_slope[i] = 0.0;
                        combined_touched_flag[i] = false;
                    }
                    combined_touched.clear();
                }
            } else if xb_fast && theta_slope == 0.0 && !(combined_pending && combined_slope_nonzero) {
                let list = xb_list_len.map(|k| &xb_rows[..k]);
                let flip = if combined_pending { Some(&combined_alpha_base[..m]) } else { None };
                xb_update_fast(list, m, &alpha_full, theta_base, flip, &mut x_b_base, &x_b_slope, &mut infeasible_rows, &mut row_dev, &row_bounds);
                if combined_pending {
                    for &i in &combined_touched {
                        rhs_inc_base[i] -= combined_base[i];
                        if rhs_inc_slope.is_empty() && combined_slope[i] != 0.0 {
                            rhs_inc_slope.resize(m, 0.0);
                        }
                        if !rhs_inc_slope.is_empty() {
                            rhs_inc_slope[i] -= combined_slope[i];
                        }
                        combined_base[i] = 0.0;
                        combined_slope[i] = 0.0;
                        combined_touched_flag[i] = false;
                    }
                    combined_touched.clear();
                }
            } else if combined_pending {
                // フリップ結果と入る列のステップを 1 パスで: 行ごとに、別パスのフリップ反映と
                // 同じ演算の後に入る列の演算を行い、`refresh_row` を 1 回呼ぶ
                // (両ループに展開するためマクロにしている)。
                macro_rules! flip_step_row {
                    ($i:expr) => {{
                        let i: usize = $i;
                        let ca = combined_alpha_base[i];
                        let cs = if combined_slope_nonzero { combined_alpha_slope[i] } else { 0.0 };
                        let flip = ca != 0.0 || cs != 0.0;
                        let a = alpha_full[i];
                        if flip || a != 0.0 {
                            if flip {
                                x_b_base[i] -= ca;
                                if combined_slope_nonzero {
                                    x_b_slope[i] = snap_slope(x_b_slope[i] - cs);
                                }
                            }
                            if a != 0.0 {
                                x_b_base[i] -= a * theta_base;
                                if theta_slope != 0.0 {
                                    x_b_slope[i] = snap_slope(x_b_slope[i] - a * theta_slope);
                                }
                            }
                            refresh_row(&mut infeasible_rows, &mut row_dev, &row_bounds, &x_b_base, &x_b_slope, i);
                        }
                    }};
                }
                match xb_list_len {
                    Some(k) => {
                        for &i in &xb_rows[..k] {
                            flip_step_row!(i as usize);
                        }
                    }
                    None => {
                        for i in 0..m {
                            flip_step_row!(i);
                        }
                    }
                }
                for &i in &combined_touched {
                    rhs_inc_base[i] -= combined_base[i];
                    // 空の `rhs_inc_slope` は `delta = 0` 表現。非ゼロの傾き寄与が来たときだけ実体化する。
                    if rhs_inc_slope.is_empty() && combined_slope[i] != 0.0 {
                        rhs_inc_slope.resize(m, 0.0);
                    }
                    if !rhs_inc_slope.is_empty() {
                        rhs_inc_slope[i] -= combined_slope[i];
                    }
                    combined_base[i] = 0.0;
                    combined_slope[i] = 0.0;
                    combined_touched_flag[i] = false;
                }
                combined_touched.clear();
            } else if theta_slope == 0.0 {
                // `M` を含まないステップ(delta=0 以降は毎反復、それ以前もほとんど): 傾きチャネルの
                // 更新は正確な no-op(`x_b_slope` は `snap_slope` 済みで `-0.0` も
                // `X_B_SLOPE_NOISE` 未満の値も無い)なので省略する。
                if let Some(k) = xb_list_len {
                    for &i in &xb_rows[..k] {
                        let i = i as usize;
                        x_b_base[i] -= alpha_full[i] * theta_base;
                        refresh_row(&mut infeasible_rows, &mut row_dev, &row_bounds, &x_b_base, &x_b_slope, i);
                    }
                } else {
                    for i in 0..m {
                        let a = alpha_full[i];
                        if a != 0.0 {
                            x_b_base[i] -= a * theta_base;
                            refresh_row(&mut infeasible_rows, &mut row_dev, &row_bounds, &x_b_base, &x_b_slope, i);
                        }
                    }
                }
            } else if let Some(k) = xb_list_len {
                for &i in &xb_rows[..k] {
                    let i = i as usize;
                    let a = alpha_full[i];
                    x_b_base[i] -= a * theta_base;
                    x_b_slope[i] = snap_slope(x_b_slope[i] - a * theta_slope);
                    refresh_row(&mut infeasible_rows, &mut row_dev, &row_bounds, &x_b_base, &x_b_slope, i);
                }
            } else {
                for i in 0..m {
                    let a = alpha_full[i];
                    if a != 0.0 {
                        x_b_base[i] -= a * theta_base;
                        x_b_slope[i] = snap_slope(x_b_slope[i] - a * theta_slope);
                        refresh_row(&mut infeasible_rows, &mut row_dev, &row_bounds, &x_b_base, &x_b_slope, i);
                    }
                }
            }
            crate::ticks::lp_touch(crate::ticks::LT_ROW, xb_list_len.unwrap_or(m));
            x_b_base[r] = nb_val_q.base + theta_base;
            x_b_slope[r] = snap_slope(nb_val_q.slope + theta_slope);
        });

        // このピボットの目的関数への寄与 `theta_q(M) * dj_q`(`dj_q` は `M` に依存しない)。
        // 下の停滞判定で使う。
        let contribution_base = theta_base * dj_q;
        // 診断 `ENOMOTO_DEBUG_EXT_ITERLOG` (analysis/lpwarm_20261118、解き方は変えない): 反復ごとに出る行・入る列・ピボット・ステップ・
        // 被約費用・フリップの数・この反復の後の主実行不能の行の数を出す
        if iterlog_on() {
            eprintln!(
                "ITERLOG it={iter_idx} r={r} out={} q={q} {} alpha={alpha_q:.3e} theta={theta_base:.3e} dj={dj_q:.3e} xr={:.3e} flips={} inf={} w_r={:.3e} aq={alpha_nnz}",
                basis[r],
                if q < n_orig { "col" } else { "slack" },
                x_r.base,
                pivot_flips.len(),
                infeasible_rows.rows.len(),
                w_r.base
            );
        }
        if debug_ext_iters_verbose {
            trace_obj_base += contribution_base;
            trace_obj_slope += theta_slope * dj_q;
            trace_zero_step += (theta_base == 0.0 && theta_slope == 0.0) as usize;
        }
        let contribution_slope = theta_slope * dj_q;

        // 部分 `tau` は行一覧での DSE 更新にしか使えない(全行更新になるなら `tau` を全体で求め直す)。
        if BIG && kernel.ftran_track().tau_is_partial() && xb_list_len.is_none() {
            tau_ready = false;
        }
        timed!(profile_phases, prof_phases::DSE_UPDATE, {
            if !tau_ready {
                if BIG {
                    kernel.ftran_track().tau.set_full();
                }
                let lc_t0 = lc.now();
                timed!(profile_phases, prof_phases::DSE_FTRAN, lu.solve_into(&rho, &mut lu_scratch, &mut tau));
                lc.add_ns(dcl::SOLVEUS + 2, lc_t0);
            }
            match xb_list_len {
                // S7: `alpha` の非ゼロ行だけ(`x_B` 更新の一覧。フリップ結果を併合した場合は上位集合)。
                Some(k) => {
                    let wp_old = match rho_list_len {
                        Some(kr) => rho_rows[..kr].iter().map(|&i| rho[i as usize] * rho[i as usize]).sum::<f64>(),
                        None => rho.iter().map(|v| v * v).sum::<f64>(),
                    };
                    dse.update_after_pivot_rows(r, &alpha_full, &tau, wp_old, &xb_rows[..k]);
                }
                None => dse.update_after_pivot(r, &alpha_full, &tau, &rho),
            }
        });
        if profile_work {
            use std::sync::atomic::Ordering::Relaxed;
            prof_phases::STAT_TAU_NNZ.fetch_add(tau.iter().filter(|v| **v != 0.0).count(), Relaxed);
            prof_phases::STAT_ALPHA_NNZ.fetch_add(alpha_full.iter().filter(|v| **v != 0.0).count(), Relaxed);
        }

        // 停滞検出: 目的関数への寄与自体がほぼ 0 のピボットだけを「進展なし」と数える
        // (`(theta_q * dj_q).abs() < STALL_PROGRESS_EPS`)。傾き成分が非ゼロなら確実な進展とみなす。
        // `stall_limit` を超えたら `bland_mode` に入る。
        if contribution_slope == 0.0 && contribution_base.abs() < STALL_PROGRESS_EPS {
            stall_count += 1;
            lc.add_if(dcl::STALL, stall_count == stall_limit / 2 + 1);
            lc.add_if(dcl::STALL + 1, stall_count == stall_limit + 1);
            if stall_count > stall_limit {
                bland_mode = true;
            }
        } else {
            stall_count = 0;
        }

        // 第 2 の巡回防止シグナル: 各ピボットは(わずかでも)進展を報告して `stall_count` を
        // リセットし続けるのに、実行不能行の集合がまったく縮まない長い連続を検出する。
        // 前反復との比較ではなく「これまでの最小の実行不能行数」を更新できたかで判定する
        // (振動するだけの停滞も捕まえるため)。`infeasible_plateau_limit` 反復更新が無ければ
        // `bland_mode` に入る。
        let infeasible_len = infeasible_rows.rows.len();
        let made_infeasible_progress = infeasible_len < best_infeasible_len;
        if made_infeasible_progress {
            best_infeasible_len = infeasible_len;
        }
        // `remaining_m_side` の進展も進展として数える(実行不能行の集合が入れ替わり続けて
        // 最小値を更新できなくても、M 側列の解消が着実に進んでいれば停滞ではない)。
        let made_m_side_progress = remaining_m_side < best_remaining_m_side;
        if made_m_side_progress {
            best_remaining_m_side = remaining_m_side;
        }
        // 策1 の補強 (pds-100 / s250r10 報告の策2、square41 / ex10 報告の策1(b)): 双対目的関数の進展も
        // 進展として数える。最後にリセットしてからの `|contribution_base|` の累積が、求解開始からの累積
        // (目的関数の尺度) の `plateau_obj_rel` 倍を超えたら進展ありとする (傾き成分の寄与は常に進展)。
        // 実行不能行数は最適解の手前まで増減しうるので、目的関数が着実に伸びている健全な求解で
        // Bland 規則に落とさない。寄与が微小なまま行集合も動かない本物の停滞だけを捕まえる。
        plateau_obj_total += contribution_base.abs();
        plateau_obj_acc += contribution_base.abs();
        let made_obj_progress = plateau_obj_rel > 0.0 && (contribution_slope != 0.0 || plateau_obj_acc > plateau_obj_rel * plateau_obj_total.max(1.0));
        if lc.on() && infeasible_plateau_count > infeasible_plateau_limit / 2 && !(made_infeasible_progress || made_m_side_progress) && contribution_slope == 0.0 {
            let t = plateau_obj_rel * plateau_obj_total.max(1.0);
            lc.add_if(dcl::PLREL, plateau_obj_acc > 0.5 * t && plateau_obj_acc <= t);
            lc.add_if(dcl::PLREL + 1, plateau_obj_acc > t && plateau_obj_acc <= 2.0 * t);
        }
        if made_infeasible_progress || made_m_side_progress || made_obj_progress {
            plateau_obj_acc = 0.0;
            infeasible_plateau_count = 0;
        } else {
            infeasible_plateau_count += 1;
            lc.add_if(dcl::PLAT, infeasible_plateau_count == infeasible_plateau_limit / 2 + 1);
            lc.add_if(dcl::PLAT + 1, infeasible_plateau_count == infeasible_plateau_limit + 1);
            if infeasible_plateau_count > infeasible_plateau_limit {
                bland_mode = true;
            }
        }

        // 基底交換: `basis[r]`(`leaving_var`)は `d_dir` が選んだ境界で非基底になり、`q` が入基する。
        let leaving_var = basis[r];
        nb_status[leaving_var] = Some(if d_dir > 0 { NbStatus::Lower } else { NbStatus::Upper });
        basis_pos[leaving_var] = None;
        basis[r] = q;
        basis_pos[q] = Some(r);
        nb_status[q] = None;
        NbObj::moved(&nb_obj, std, &cache, n_orig, leaving_var, None, nb_status[leaving_var]);
        NbObj::moved(&nb_obj, std, &cache, n_orig, q, Some(old_status_q), None);
        row_bounds.assign(r, q, &cache, &noise_feasible);
        pivot_log.push(PivotRec { r, q, leaving: leaving_var, old_status_q, flips_end: pivot_flips.len() });
        // `rhs_inc_*`(`b - N x_N(M)`)の更新: `q` は `N` を離れ(その項を足し戻す)、
        // 離基変数が新しい境界で `N` に加わる。
        {
            let val_l = nb_value_affine(&cache, nb_status[leaving_var].unwrap(), leaving_var)?;
            for (j, val, sign) in [(q, nb_val_q, 1.0f64), (leaving_var, val_l, -1.0f64)] {
                if val.base != 0.0 {
                    let vb = sign * val.base;
                    for &(i, v) in std.cols.col(j) {
                        rhs_inc_base[i] += v * vb;
                    }
                }
                if val.slope != 0.0 {
                    let vs = sign * val.slope;
                    if rhs_inc_slope.is_empty() {
                        rhs_inc_slope.resize(m, 0.0);
                    }
                    for &(i, v) in std.cols.col(j) {
                        rhs_inc_slope[i] += v * vs;
                    }
                }
            }
        }
        if price_nonbasic_only {
            // 行方向 PRICE 行列の分割(非基底部/基底部)を更新する(HiGHS
            // `HighsSparseMatrix::update` と同じ入れ替え方式): `q` は各行の非基底部から基底部へ、
            // 離基列(固定列でなければ)は逆へ。行内の順序は `a_p` の値に影響しない。
            // 位置は `price_pos_of_col_entry` 索引(S12)から引く。
            /// PRICE 行列の 2 要素 `a`, `b` を入れ替え、位置索引 `price_pos_of_col_entry` も追従させる。
            #[inline(always)]
            fn swap_entries(col: &mut [u32], val: &mut [f64], entry_of_price: &mut [u32], price_pos_of_col_entry: &mut [u32], a: usize, b: usize) {
                col.swap(a, b);
                val.swap(a, b);
                entry_of_price.swap(a, b);
                price_pos_of_col_entry[entry_of_price[a] as usize] = a as u32;
                price_pos_of_col_entry[entry_of_price[b] as usize] = b as u32;
            }
            price_in_nb[q] = false;
            price_in_nb[leaving_var] = std.lb[leaving_var] != std.ub[leaving_var];
            for (k, &(i, _)) in std.cols.col(q).iter().enumerate() {
                let last = price_nb_end[i] - 1;
                let pos = price_pos_of_col_entry[col_entry_start[q] + k] as usize;
                debug_assert!(pos >= price_start[i] && pos <= last && price_col[pos] as usize == q, "entering column missing from its row's nonbasic PRICE partition");
                swap_entries(&mut *price_col, &mut *price_val, &mut *col_entry_of_price, &mut *price_pos_of_col_entry, pos, last);
                price_nb_end[i] = last;
            }
            if std.lb[leaving_var] != std.ub[leaving_var] {
                for (k, &(i, _)) in std.cols.col(leaving_var).iter().enumerate() {
                    let first = price_nb_end[i];
                    let pos = price_pos_of_col_entry[col_entry_start[leaving_var] + k] as usize;
                    debug_assert!(pos >= first && pos < price_start[i + 1] && price_col[pos] as usize == leaving_var, "leaving column missing from its row's basic PRICE partition");
                    swap_entries(&mut *price_col, &mut *price_val, &mut *col_entry_of_price, &mut *price_pos_of_col_entry, pos, first);
                    price_nb_end[i] = first + 1;
                }
            }
        }
        if debug_delta0 && delta0_iter.is_none() {
            let all_off_m_side = m_flagged_cols.iter().all(|&j| match nb_status[j] {
                None | Some(NbStatus::Zero) => true,
                Some(NbStatus::Lower) => cache_orig.lower(j).map_or(true, |a| a.slope == 0.0),
                Some(NbStatus::Upper) => cache_orig.upper(j).map_or(true, |a| a.slope == 0.0),
            });
            if all_off_m_side {
                delta0_iter = Some(iter_idx);
                eprintln!(
                    "DEBUG_EXT_DELTA0: at delta=0 (iter={iter_idx}): infeasible_rows={} q_was_m_flagged={} stall_count={stall_count} n_m_flagged={} m_resolved_by_entering={}",
                    infeasible_rows.rows.len(),
                    m_flagged_cols.contains(&q),
                    m_flagged_cols.len(),
                    m_flagged_cols.len() - remaining_m_side
                );
            }
        }
        if debug_delta0 && delta0_iter.is_some() && (iter_idx % 500 == 0) {
            eprintln!(
                "DEBUG_EXT_DELTA0: iter={iter_idx} infeasible_rows={} stall_count={stall_count}",
                infeasible_rows.rows.len()
            );
        }
        // 行 `r` の基底変数が `leaving_var` から `q` に替わったので、新しい変数の境界で
        // 実行可能性を判定し直す(上の `alpha` ループでの判定を上書きする)。
        refresh_row(&mut infeasible_rows, &mut row_dev, &row_bounds, &x_b_base, &x_b_slope, r);
        // 策7: 遅延ヒープに、この反復で逸脱か DSE 重みが変わった行(`x_B` 更新の一覧と `r`)の新しい
        // スコアを積む。一覧が無い(全行走査した)反復は次の反復で作り直す。
        if BIG && chuzr_heap_ready {
            if let Some(k) = xb_list_len {
                // 重みが未知の行が候補に入ったら、次の反復でヒープを作り直す (そこで重みを埋める。ここでは LU がまだ前の基底のもの)
                let mut unknown = false;
                timed!(profile_phases, prof_phases::CHUZR, {
                    for i in xb_rows[..k].iter().map(|&i| i as usize).chain(std::iter::once(r)) {
                        chuzr_ver[i] = chuzr_ver[i].wrapping_add(1);
                        if infeasible_rows.contains(i) {
                            if dse.is_unknown(i) {
                                unknown = true;
                                continue;
                            }
                            chuzr_heap.push(ChuzrEntry { score: Score2::new(row_dev.dev[i], dse.weight(i)), row: i as u32, ver: chuzr_ver[i] });
                        }
                    }
                });
                chuzr_heap_valid = !unknown;
            }
        }
        if chuzr_dense_scan && xb_list_len.is_none() {
            chuzr_scan_next = true;
        }
        if BIG && chuzr_heap_adaptive {
            chuzr_prev_list_len = xb_list_len.unwrap_or(usize::MAX);
        }

        // 双対値の増分更新(Huangfu & Hall §2.2.3): PRICE が触った全列で
        // `d[j] -= theta_d * a_p[j]`。BFRT フリップは `B`/`c_B` を変えないので `d` に影響しない。
        let theta_d = dj_q / alpha_q;
        // 作業 #8 対処 3: 厳密な退化ピボットの連続を数える(シフトは下の `d` 更新の後)。
        // `Zero` (自由列) の入基は比 0 が設計どおり (論文 3.1 節 (iii)) なので退化と数えない。
        let q_was_zero = old_status_q == NbStatus::Zero;
        if dj_q.abs() <= degen_dj_tol && !q_was_zero {
            degen_run += 1;
            lc_degen += 1;
            if degen_shift_run > 0 {
                lc.add_if(dcl::DEGEN, lc_degen == (degen_shift_run / 2).max(1));
                lc.add_if(dcl::DEGEN + 1, lc_degen == degen_shift_run);
                lc.add_if(dcl::DEGEN + 2, lc_degen == 2 * degen_shift_run);
            }
            diag_degen += 1;
            diag_degen_max_run = diag_degen_max_run.max(degen_run);
        } else {
            degen_run = 0;
            lc_degen = 0;
        }
        if debug_d_drift_ext && theta_d.abs() > 1e3 {
            eprintln!(
                "DEBUG_D_DRIFT: LARGE theta_d at iter={iter_idx}: q={q} dj_q={dj_q} alpha_q={alpha_q} theta_d={theta_d} touched_cols={} r={r}",
                touched_cols.len()
            );
        }
        timed!(profile_phases, prof_phases::DUAL_UPDATE, {
            // 更新と `a_p` のクリアを 1 パスで行う。
            crate::ticks::lp_touch(crate::ticks::LT_DUPD, touched_cols.len());
            if BIG {
                if prefetch_on {
                    dual_update_prefetch(&touched_cols, &mut d, &mut a_p, &mut touched, theta_d, prefetch_dist);
                } else {
                    for &j in &touched_cols {
                        d[j] -= theta_d * a_p[j];
                        a_p[j] = AP_EMPTY;
                        touched[j] = false;
                    }
                }
            } else {
                for &j in &touched_cols {
                    d[j] -= theta_d * a_p[j];
                    a_p[j] = AP_EMPTY;
                    touched[j] = false;
                }
            }
            touched_cols.clear();
            if price_nonbasic_only {
                // HiGHS `HEkkDual::updateDual` と同じく、入る列と離基列の `d` を直接設定する
                // (`price_nonbasic_only` 参照)。
                d[q] = 0.0;
                d[leaving_var] = -theta_d;
            }
        });
        // 試作 `ENOMOTO_SIMPLEX_HARRIS2`: 飛ばした候補の被約費用が符号を誤ったら費用をずらして 0 に戻す
        // `ENOMOTO_SIMPLEX_HARRIS_D=s` ([`harris_d_tolerant`]): 組の許容 `bg_td` までの符号の誤りは残す (費用をずらさない)
        let h2_tol = if harris_d_s { bg_td } else { 0.0 };
        for &j in &harris2_skip {
            let bad = match nb_status[j] {
                Some(NbStatus::Lower) => d[j] < -h2_tol,
                Some(NbStatus::Upper) => d[j] > h2_tol,
                _ => false,
            };
            if bad {
                active_cost[j] -= d[j];
                d[j] = 0.0;
                diag_h2_shifts += 1;
                cost_eq_cache.set(None);
            }
        }
        if degen_shift_run > 0 && degen_run >= degen_shift_run {
            degen_run = 0;
            diag_shift_events += 1;
            cost_eq_cache.set(None);
            let shifted = shift_degenerate_costs(std, &nb_status, degen_shift_base, &mut active_cost, &mut d);
            lc.add(dcl::DEGEN + 3, shifted as u64);
            diag_shift_cols += shifted;
        }

        // Forrest-Tomlin 増分更新と再分解トリガ (`kernel.update_and_check`): (2) FT 更新がピボットを拒否、
        // (4) 更新回数上限 (`ft_max_updates`)、(5) 分解と求解の手間の釣り合い、
        // (`xb_check_cadence` ごとの周期検査)。周期検査の時点でフィルが問題なければ、`x_B(M)` の残差ドリフトと
        // `d` のドリフトをここで検査する。どれかが問題を見つけたときだけ再分解する。
        // `x_B(M)` の残差は両チャネル(基底と傾き)を検査する(比較の多くは傾きで決まるため)。
        // FT 更新は同じ反復の BTRAN/FTRAN でキャプチャ済みの `e_tilde`・`a_tilde` (どちらも `kernel`) を使う。
        let due = timed!(
            profile_phases,
            prof_phases::FT_UPDATE,
            kernel.update_and_check(&mut lu, r)
        );
        let mut need_refactor = due.is_due();
        match due {
            // トリガ (2): FT 更新が自らピボットを拒否した(分解が緩すぎる直接の証拠、`docs/lu_comparison_enomoto_vs_highs.md` §2.4)。
            RefactorDue::Rejected => {
                note_numeric_trouble!();
                if profile_phases {
                    prof_phases::REFACTOR_CAUSE_TRY_UPDATE.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                }
            }
            RefactorDue::MaxUpdates if profile_phases => {
                prof_phases::REFACTOR_CAUSE_MAX_UPDATES.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
            }
            RefactorDue::Clock if profile_phases => {
                prof_phases::REFACTOR_CAUSE_CLOCK.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
            }
            _ => {}
        }
        if profile_phases {
            prof_phases::MAX_UPDATE_STREAK.fetch_max(lu.update_count(), std::sync::atomic::Ordering::Relaxed);
        }
        if due == RefactorDue::Periodic {
            // `x_B(M)` の残差ドリフト検査(`XB_CHECK_INTERVAL` ごと。古典法のように
            // `RESIDUAL_CHECK_MULTIPLIER` でさらに間引かない)。`rhs_incremental` なら増分維持した
            // 右辺、そうでなければ新たに計算した右辺と比較する。
            let lc_t0 = lc.now();
            lc.add(dcl::XB, 1);
            lc.add_if(dcl::XB + 3, m >= 10_000);
            let fresh;
            let (check_rhs_base, check_rhs_slope): (&[f64], &[f64]) = if rhs_incremental {
                (&rhs_inc_base, &rhs_inc_slope)
            } else {
                fresh = if phase == Phase::A {
                    (Vec::new(), compute_rhs_slope_only(std, &cache, &nb_status)?)
                } else {
                    compute_rhs_affine(std, &cache, &nb_status)?
                };
                (&fresh.0, &fresh.1)
            };
            // 空の `check_rhs_slope` は `delta = 0` の合図で、そのとき維持中の `x_b_slope` も正確に 0
            // (以後の更新は `theta_slope == 0.0` で省略され、解消ピボットの残りかすは
            // `snap_slope` で消えている)。よって傾きチャネルの残差は正確に 0 で、
            // `residual_norm_affine` はそのチャネルの計算を省いて 0 を返す。
            debug_assert!(
                !check_rhs_slope.is_empty() || x_b_slope.iter().all(|v| *v == 0.0),
                "delta = 0 must leave the maintained slope channel at exact zero (iter {iter_idx})"
            );
            // 段階 A では基底チャネルが両辺とも恒等的に 0 なので傾きの残差だけを測る。許容誤差・標本検査・判定は
            // [`super::basis_kernel::XbDriftGuard`]。
            let updates = lu.update_count();
            let effective_drift_tol = xb_guard.effective_tol(updates);
            let debug_drift = env_str!("ENOMOTO_DEBUG_XB_DRIFT_EXT").is_some().then_some(iter_idx);
            let resid = if phase == Phase::A {
                (0.0, residual_norm_slope(std, &basis, &x_b_slope, check_rhs_slope, &mut resid_scratch_slope))
            } else {
                residual_norm_affine(std, &basis, &x_b_base, &x_b_slope, check_rhs_base, check_rhs_slope, &mut resid_scratch_base, &mut resid_scratch_slope)
            };
            // 丸め誤差の尺度 (相対判定) は絶対判定で発火しそうなときだけ計算する (発火しない限り経路と手間は従来どおり)。
            let scale = || {
                if phase == Phase::A {
                    (0.0, residual_scale_affine(std, &basis, &x_b_slope, &[], check_rhs_slope, &[], &mut resid_scratch_slope, &mut resid_scratch_base).0)
                } else {
                    residual_scale_affine(std, &basis, &x_b_base, &x_b_slope, check_rhs_base, check_rhs_slope, &mut resid_scratch_base, &mut resid_scratch_slope)
                }
            };
            need_refactor = xb_guard.judge(updates, resid, effective_drift_tol, scale, debug_drift);
            if need_refactor {
                note_numeric_trouble!();
                if profile_phases {
                    prof_phases::REFACTOR_CAUSE_DRIFT.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                }
            }
            // `d` 自身の独立なドリフト検査(`D_DRIFT_TOL` 参照): `x_B(M)` 検査が再分解を
            // 決めていない場合だけ、`since_d_drift_check` の粗い周期で行う。固定列
            // (`lb == ub`、PRICE が `d` を更新しない)は残差から除外する。
            lc.add_ns(dcl::XB + 2, lc_t0);
            lc.add_if(dcl::XB + 1, need_refactor);
            if !need_refactor {
                since_d_drift_check += 1;
            }
            // `ENOMOTO_D_DRIFT_REFACTOR_ONLY=1`(S18、既定オフ): この周期検査をやめ、`d` の
            // 再同期を再分解時の `fresh_d_into` だけに任せる。
            if !need_refactor && since_d_drift_check >= RESIDUAL_CHECK_MULTIPLIER && tunable!("ENOMOTO_D_DRIFT_REFACTOR_ONLY", 0u8, u8) == 0 {
                since_d_drift_check = 0;
                let lc_t0 = lc.now();
                lc.add(dcl::DD, 1);
                fresh_d_into(std, &lu, &basis, &basis_pos, &active_cost, &mut fresh_d_cb, &mut lu_scratch, &mut fresh_d_y, &mut fresh_d_buf);
                let mut resid_sq = 0.0f64;
                let mut scale_sq = 0.0f64;
                for j in 0..std.n_total {
                    if std.lb[j] == std.ub[j] {
                        continue;
                    }
                    let diff = d[j] - fresh_d_buf[j];
                    resid_sq += diff * diff;
                    scale_sq += fresh_d_buf[j] * fresh_d_buf[j];
                }
                let resid_d = resid_sq.sqrt();
                let scale_d = scale_sq.sqrt().max(1.0);
                if env_str!("ENOMOTO_DEBUG_D_DRIFT_EXT").is_some() {
                    eprintln!("DEBUG_D_DRIFT: iter={iter_idx} resid_d={resid_d:.3e} scale_d={scale_d:.3e} rel={:.3e}", resid_d / scale_d);
                }
                lc.add_ns(dcl::DD + 2, lc_t0);
                if resid_d > D_DRIFT_TOL * scale_d {
                    need_refactor = true;
                    lc.add(dcl::DD + 1, 1);
                    note_numeric_trouble!();
                    if profile_phases {
                        prof_phases::REFACTOR_CAUSE_D_DRIFT.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                    }
                }
            }
        }
        if need_refactor {
            chuzr_heap_valid = false;
            if profile_phases {
                prof_phases::REFACTOR_COUNT.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
            }
            timed!(profile_phases, prof_phases::REFACTOR, {
                lu = refactor_main!();
                // 完全な再同期: 新しい右辺から `x_B(M)` を解き直し、多数の行の実行可能性が
                // 一度に変わりうるので `InfeasibleRows` も作り直す。増分更新のずれはここ (周期的・ドリフト検査の
                // 再分解) でだけ測る: ピボットの不一致や段階の移行の後の再同期の差は雑音の大きさではない。
                let (fresh_base, fresh_slope) = resync_x_b(std, &cache, &nb_status, &lu, phase, true, &mut lu_scratch, &mut x_b_base, &mut x_b_slope)?;
                row_bounds.tol = noise_gated_row_tol(&row_bounds, &x_b_base, &x_b_slope, iter_idx);
                rhs_inc_base = fresh_base;
                rhs_inc_slope = fresh_slope;
                // 新規残差の下限(`ENOMOTO_XB_DRIFT_FRESH_FLOOR`、既定オフ): 再分解ごとに
                // 新しい分解自体が残す残差を 1 回測る。
                if xb_guard.wants_fresh_residual() {
                    let (fb, fs) = if phase == Phase::A {
                        (0.0, residual_norm_slope(std, &basis, &x_b_slope, &rhs_inc_slope, &mut resid_scratch_slope))
                    } else {
                        residual_norm_affine(std, &basis, &x_b_base, &x_b_slope, &rhs_inc_base, &rhs_inc_slope, &mut resid_scratch_base, &mut resid_scratch_slope)
                    };
                    xb_guard.on_refactor_fresh(fb.max(fs), env_str!("ENOMOTO_DEBUG_XB_DRIFT_EXT").is_some().then_some(iter_idx));
                }
                rebuild_rows(&mut infeasible_rows, &mut row_dev, m, &row_bounds, &x_b_base, &x_b_slope);
                fresh_d_into(std, &lu, &basis, &basis_pos, &active_cost, &mut fresh_d_cb, &mut lu_scratch, &mut fresh_d_y, &mut d);
                if dse_refresh_on_refactor {
                    dse = super::DseState::from_basis(m, &lu);
                    dse_age0 = u64::MAX;
                }
            });
        }

    }

    xprof("main_lim");
    // `max_iters` を使い切って後処理に達しなかった: 誤った `Infeasible` ではなく
    // `None`(`NotSolved`)を返す。作業 #8 対処 5: 最初の求解なら摂動を掛け直して解き直す(退化の巡回など)。
    if uncertified_restart && !safe_pivot {
        RESTART_BAILOUT.with(|f| f.set(true));
    }
    if profile_phases {
        prof_phases::report(wall_t0.elapsed().as_nanos() as usize);
        ftran_kind::report(m);
    }
    if env_str!("ENOMOTO_DEBUG_DISCARD_MAX").is_some() {
        eprintln!("DISCARD_MAX {discards_since_pivot_max} iters={max_iters} m={m} exhausted");
    }
    if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
        eprintln!(
            "DEBUG_EXT_BAILOUT: max_iters={max_iters} exhausted bland_mode={bland_mode} stall_count={stall_count} remaining_m_side={remaining_m_side} n_m_flagged={}",
            m_flagged_cols.len()
        );
    }
    None
}

/// 後処理(論文 Algorithm 1): 終了判定(命題 6.5 (ii): `z^1 < 0` なら非有界)、cleanup 補題
/// (補題 6.6: 人工的な `M` 側に残る非基底列を、真の境界に対する主比率テストで
/// 高々 `K` 回の操作で取り除く。各操作は目的関数値・双対実行可能性・真の境界での
/// 主実行可能性を保つ)、最後に [`polish_with_true_bounds`] による解の取り出し。
///
/// 引数: `basis`/`basis_pos`/`nb_status` は主ループ終了時の基底状態(更新される)、
/// `delta` は各列の `M` 追跡側、`cache` は元問題の `M`-アフィン境界
/// (`ColCache::build`)、`lu` は現基底の LU 分解(再分解せずに受け取る)。
/// `dse`: 主ループの最後の DSE 重み。cleanup・polish のピボットごとに更新し (主ループと同じ式。[`super::DseState::update_after_pivot`])、
/// 呼び出し側が次の warm start に引き継ぐ。以前は主ループの出口で保存した重みをそのまま引き継いでいたので、cleanup・polish の
/// ピボット (1 回の求解に 1〜2 回) の分だけ基底と合わない重みになり、MIP の根のカットのループで求解を重ねるごとに厳密な値から
/// 桁違いにずれていった (analysis/lp_hang_20261021.md)。`ENOMOTO_NO_POLISH_DSE=1` で以前の動作 (更新しない)。
fn finish(std: &StdForm, basis: &mut [usize], basis_pos: &mut [Option<usize>], nb_status: &mut [Option<NbStatus>], delta: &[MSide], cache: &ColCache, n_orig: usize, lu: sparse_lu::FtLu, mut dse: Option<&mut super::DseState>) -> Option<SimplexResult> {
    xprof("main");
    if env_str!("ENOMOTO_NO_POLISH_DSE").is_some() {
        dse = None;
    }
    // `lu` は主ループ最終反復の分解(現基底に対して正確)をそのまま使う。
    // 現基底での `x_B(M)` と目的関数値 `z(M) = z_B + z_N` を求める。
    let (x_b_base, x_b_slope) = solve_x_b(std, &lu, nb_status, cache)?;
    let c_b: Vec<f64> = basis.iter().map(|&bv| std.c[bv]).collect();
    let z_b = Affine1::new(dot(&c_b, &x_b_base), dot(&c_b, &x_b_slope));
    let mut z_n = Affine1::ZERO;
    for j in 0..std.n_total {
        if let Some(status) = nb_status[j] {
            z_n = z_n.add(nb_value_affine(cache, status, j)?.scale(std.c[j]));
        }
    }
    let z = z_b.add(z_n);
    if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
        eprintln!("DEBUG_EXT: z=({},{}) z0_base={}", z.base, z.slope, z_b.base);
    }
    if z.slope < -Z_SLOPE_TOL {
        crate::phase_timing::mark("finish_unbounded");
        return Some(SimplexResult { status: Status::Unbounded, x: None });
    }

    // cleanup 補題(論文の補題 6.6): 自分の人工 `M` 側にある非基底列を、基底変数の真の
    // 有限境界に対する主比率テストで有限側へ動かす。場合 (A): どの行にも塞がれず
    // 有限側に到達(基底は不変でその側に置き直す)、場合 (B): 行 `r` が先に塞ぐ
    // (列が入基し、`basis[r]` が到達した有限境界で離基)。各操作が真の境界での主実行可能性を
    // 保つので、`K` 回で `M` を含まない最適基底解が得られ、polish はほぼ何もしない
    // (数値的安全網と真のコストでの双対チェックとして残す)。
    // `ENOMOTO_LEGACY_CLEANUP=1` で旧来の退化ピボット版 cleanup(A/B 比較用)。
    let mut lu = lu;
    // FT 更新の回数(`FT_CHECK_INTERVAL` 回ごとに再分解)。
    let mut since_check = 0usize;
    let mut lu_scratch = vec![0.0f64; std.n_rows];
    let mut gp_scratch = sparse_lu::GpScratch::new(std.n_rows);
    // cleanup 対象列の `B^-1 A_j`。
    let mut alpha_col = vec![0.0f64; std.n_rows];
    // 入る列の密ベクトル(`try_update` の入力、毎ピボット `col_into_dense` で再充填)。
    let mut dense_j = vec![0.0f64; std.n_rows];
    let debug_ext = env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some();
    // cleanup で実際に行った基底交換の回数。
    let mut cleanup_count = 0usize;
    if env_str!("ENOMOTO_LEGACY_CLEANUP").map_or(true, |v| v == "0") {
        let (mut x_b_base, mut x_b_slope) = (x_b_base, x_b_slope);
        let m = std.n_rows;
        // 列 `j` が人工 `M` 側(`delta` が追跡する側)で非基底か。
        let at_m_side = |j: usize, nb_status: &[Option<NbStatus>]| match nb_status[j] {
            Some(NbStatus::Lower) => delta[j].has_lower(),
            Some(NbStatus::Upper) => delta[j].has_upper(),
            Some(NbStatus::Zero) | None => false,
        };
        // M 側の集合は縮む一方(離基変数は到達した有限境界に置かれる)なので一度だけ集める。
        let pending: Vec<usize> = (0..n_orig).filter(|&j| at_m_side(j, nb_status)).collect();
        // 場合 (A) で置き直した列数(うち `Zero` に置いた自由列の数)。
        let mut parked = 0usize;
        let mut parked_zero = 0usize;
        for &j in &pending {
            let status = nb_status[j]?;
            let v_j = nb_value_affine(cache, status, j)?;
            // `dir`: `x_j` の移動方向(有限側へ。自由列なら 0 へ)、`target`/`target_status`:
            // 移動先の値と非基底状態。移動量を `t` とすると `x_B` は `rate * t`
            // (`rate = -dir * alpha`)だけ変わる。自由列の場合(補題 6.6 (A))は論文の状態 `Z`
            // (値 0、注意 6.7)に置く(`z1 = 0` よりその被約費用は 0 なので双対実行可能)。
            let (dir, target, target_status) = match status {
                NbStatus::Lower => (1.0, if std.ub[j].is_finite() { std.ub[j] } else { 0.0 }, if std.ub[j].is_finite() { NbStatus::Upper } else { NbStatus::Zero }),
                NbStatus::Upper => (-1.0, if std.lb[j].is_finite() { std.lb[j] } else { 0.0 }, if std.lb[j].is_finite() { NbStatus::Lower } else { NbStatus::Zero }),
                NbStatus::Zero => continue,
            };
            // 有限側(または 0)に到達するまでの全移動量(`Affine1`)。
            let full = Affine1::new(target - v_j.base, -v_j.slope).scale(dir);
            lu.solve_sparse_into(std.cols.col(j), &mut lu_scratch, &mut gp_scratch, &mut alpha_col);

            // `Affine1` の移動量に対する Harris 型 2 パス主比率テスト: パス 1 は行ごとの
            // 実行可能性許容誤差だけ緩めた境界で最小移動量を求め、パス 2 はそれ以下で
            // 塞ぐ行のうち |alpha| 最大の行を選ぶ。`blocking(i, relax)` は行 `i` が塞ぐ移動量。
            let blocking = |i: usize, relax: bool| -> Option<Affine1> {
                let a = alpha_col[i];
                if a.abs() <= TOL {
                    return None;
                }
                let rate = -dir * a;
                let bv = basis[i];
                let bound = if rate > 0.0 { std.ub[bv] } else { std.lb[bv] };
                if !bound.is_finite() {
                    return None;
                }
                let tol = if relax { tunable!("ENOMOTO_T_PRIMAL_FEAS_TOL", PRIMAL_FEAS_TOL, f64) * bound.abs().max(1.0) } else { 0.0 };
                let slack = if rate > 0.0 {
                    Affine1::new(bound + tol - x_b_base[i], -x_b_slope[i])
                } else {
                    Affine1::new(x_b_base[i] - (bound - tol), x_b_slope[i])
                };
                Some(slack.scale(1.0 / rate.abs()))
            };
            // パス 1: 緩めた境界での最小の塞ぎ移動量。
            let mut t_max: Option<Affine1> = None;
            for i in 0..m {
                if let Some(t) = blocking(i, true) {
                    if t_max.map_or(true, |b| t.cmp_lex(&b) == std::cmp::Ordering::Less) {
                        t_max = Some(t);
                    }
                }
            }
            // パス 2: 全移動量より先に塞ぐ行があれば、その中で |alpha| 最大の行。
            let row = match t_max {
                Some(tm) if full.cmp_lex(&tm) == std::cmp::Ordering::Greater => {
                    let mut best: Option<(usize, f64)> = None;
                    for i in 0..m {
                        if let Some(t) = blocking(i, false) {
                            if t.cmp_lex(&tm) != std::cmp::Ordering::Greater && best.map_or(true, |(_, ba)| alpha_col[i].abs() > ba) {
                                best = Some((i, alpha_col[i].abs()));
                            }
                        }
                    }
                    best.map(|(i, _)| i)
                }
                _ => None,
            };

            let Some(r) = row else {
                // 場合 (A): 塞がれずに有限側(自由列なら 0)へ到達する。
                for i in 0..m {
                    let a = alpha_col[i];
                    if a != 0.0 {
                        let rate = -dir * a;
                        x_b_base[i] += rate * full.base;
                        x_b_slope[i] = snap_slope(x_b_slope[i] + rate * full.slope);
                    }
                }
                nb_status[j] = Some(target_status);
                parked += 1;
                parked_zero += (target_status == NbStatus::Zero) as usize;
                continue;
            };

            // 場合 (B): 行 `r` が先に塞ぐ — `j` が入基し、`basis[r]` は到達した有限境界で離基する。
            #[cfg(test)]
            CLEANUP_PIVOTS.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
            cleanup_count += 1;
            let t_r = blocking(r, false)?;
            let rate_r = -dir * alpha_col[r];
            for i in 0..m {
                let a = alpha_col[i];
                if a != 0.0 {
                    let rate = -dir * a;
                    x_b_base[i] += rate * t_r.base;
                    x_b_slope[i] = snap_slope(x_b_slope[i] + rate * t_r.slope);
                }
            }
            x_b_base[r] = v_j.base + dir * t_r.base;
            x_b_slope[r] = snap_slope(v_j.slope + dir * t_r.slope);
            let beta_r = basis[r];
            // DSE 重みの更新 (ピボット前の基底で `rho = B^-T e_r`、`tau = B^-1 rho`。`alpha_col` は `B^-1 A_j`)
            if let Some(dse) = dse.as_deref_mut() {
                let (mut rho, mut tau) = (vec![0.0f64; m], vec![0.0f64; m]);
                unit_btran_sparse_into(&lu, r, &mut rho, &mut lu_scratch);
                lu.solve_into(&rho, &mut lu_scratch, &mut tau);
                dse.update_after_pivot(r, &alpha_col, &tau, &rho);
            }
            nb_status[beta_r] = Some(if rate_r > 0.0 { NbStatus::Upper } else { NbStatus::Lower });
            basis_pos[beta_r] = None;
            basis[r] = j;
            basis_pos[j] = Some(r);
            nb_status[j] = None;

            std.cols.col_into_dense(j, &mut dense_j);
            since_check += 1;
            let rejected = !lu.try_update(r, &dense_j, tunable!("ENOMOTO_T_FT_MIN_PIVOT", FT_MIN_PIVOT, f64));
            if rejected || since_check >= FT_CHECK_INTERVAL {
                since_check = 0;
                lu = refactorize(std, basis_pos, Some(&lu))?;
                (x_b_base, x_b_slope) = solve_x_b(std, &lu, nb_status, cache)?;
                snap_slopes(&mut x_b_slope);
            }
        }
        if debug_ext {
            eprintln!("DEBUG_EXT: cleanup_pivots={cleanup_count} cleanup_parked={parked} cleanup_parked_zero={parked_zero}");
        }
        return polish_with_true_bounds(std, basis, basis_pos, nb_status, lu, dse);
    }
    // 旧来の cleanup では重みを更新しない: ピボットがあれば重みを未知にする (次の warm start が厳密な値を計算し直す)
    let legacy_dse_invalidate = |dse: &mut Option<&mut super::DseState>, cleanup_count: usize| {
        if cleanup_count > 0 {
            if let Some(d) = dse.as_deref_mut() {
                d.w.iter_mut().for_each(|v| *v = f64::NAN);
            }
        }
    };
    // 旧来の cleanup(`ENOMOTO_LEGACY_CLEANUP=1`): M 側の非基底列を、`B^-1 A_j` が
    // 非ゼロな最初の行と退化ピボットで入れ替える。
    loop {
        let Some(j) = (0..n_orig).find(|&j| match nb_status[j] {
            Some(NbStatus::Lower) => delta[j].has_lower(),
            Some(NbStatus::Upper) => delta[j].has_upper(),
            Some(NbStatus::Zero) | None => false,
        }) else {
            break;
        };
        // 列 `j` 自身は疎なので超疎 FTRAN(Gilbert-Peierls)で `B^-1 A_j` を求める。
        lu.solve_sparse_into(std.cols.col(j), &mut lu_scratch, &mut gp_scratch, &mut alpha_col);
        let Some(r2) = (0..std.n_rows).find(|&i| alpha_col[i].abs() > TOL) else {
            // `B^{-1}A_j` が恒等的に 0: `j` は入基不要で、値に意味が無いので真の有限側に
            // 直接置く。有限側を持たない自由列がここに来るのは想定外なので `None` で抜ける。
            let Some(side) = (if std.lb[j].is_finite() {
                Some(NbStatus::Lower)
            } else if std.ub[j].is_finite() {
                Some(NbStatus::Upper)
            } else {
                None
            }) else {
                return None;
            };
            nb_status[j] = Some(side);
            continue;
        };
        #[cfg(test)]
        CLEANUP_PIVOTS.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
        cleanup_count += 1;
        let beta_r2 = basis[r2];
        // 追い出す変数は実の(`M` でない)非基底位置を必要とする。自由変数 (`MSide::Both`)
        // を追い出す場合の停止性は示されていないので、`None`(`NotSolved`)で抜ける。
        let Some(true_status) = (if std.lb[beta_r2].is_finite() {
            Some(NbStatus::Lower)
        } else if std.ub[beta_r2].is_finite() {
            Some(NbStatus::Upper)
        } else {
            None
        }) else {
            return None;
        };
        nb_status[beta_r2] = Some(true_status);
        basis_pos[beta_r2] = None;
        basis[r2] = j;
        basis_pos[j] = Some(r2);
        nb_status[j] = None;

        std.cols.col_into_dense(j, &mut dense_j);
        since_check += 1;
        let rejected = !lu.try_update(r2, &dense_j, tunable!("ENOMOTO_T_FT_MIN_PIVOT", FT_MIN_PIVOT, f64));
        if rejected || since_check >= FT_CHECK_INTERVAL {
            since_check = 0;
            lu = refactorize(std, basis_pos, Some(&lu))?;
        }
    }

    // 旧来の cleanup は対象外の行の主実行可能性を保たないので、polish の双対再開が
    // 実際に仕事をする。
    if debug_ext {
        eprintln!("DEBUG_EXT: cleanup_pivots={cleanup_count}");
    }
    legacy_dse_invalidate(&mut dse, cleanup_count);
    polish_with_true_bounds(std, basis, basis_pos, nb_status, lu, dse)
}

/// 後処理の最終段: `M`/`Affine1` を使わず `std.lb`/`std.ub` 上で直接動く
/// 通常の有界双対単体法。主フェーズと同じ増分機構(`InfeasibleRows` による
/// 超疎 chuzr、`x_B` の増分維持、Harris 型 BFRT パス 2、確定前の `updateVerify`)を使う。
///
/// DSE/Devex の重み付けは行わない: cleanup が渡す基底ではすでに目的関数値が真の最適値に
/// 一致しており、双対実行可能性を保つ限りこの段のピボットはすべて退化ピボットになるため、
/// 重みは費用を増やすだけで収束を助けない。巡回防止は `perturb_costs` と Bland 規則への
/// 切り替えのみで行う。
///
/// ここでもなお真の片側無限境界を持つ非基底列(例: `<=` 行のスラック)は古典法と同様に
/// 幅が有限でないため、フリップ候補にならず直接のピボット対象にしかならない。
///
/// 引数 `basis`/`basis_pos`/`nb_status` は cleanup 後の基底状態(この関数で更新される)、
/// `lu` はその基底の LU 分解。戻り値 `None` は数値的破綻(`NotSolved` として報告)。
/// `dse`: 引き継ぐ DSE 重み (あれば)。ピボットごとに更新する ([`finish`] 参照)。巻き戻し・主単体法への引き継ぎの後は
/// 基底と合わなくなるので未知 (`NaN`) にする (次の warm start が厳密な値を計算し直す)。
pub(super) fn polish_with_true_bounds(std: &StdForm, basis: &mut [usize], basis_pos: &mut [Option<usize>], nb_status: &mut [Option<NbStatus>], lu: sparse_lu::FtLu, mut dse: Option<&mut super::DseState>) -> Option<SimplexResult> {
    xprof("finish");
    let n_total = std.n_total;
    let m = std.n_rows;
    // DSE 重みの更新用の `tau = B^-1 rho`
    let mut dse_tau = vec![0.0f64; if dse.is_some() { m } else { 0 }];
    let dse_invalidate = |dse: &mut Option<&mut super::DseState>| {
        if let Some(d) = dse.as_deref_mut() {
            d.w.iter_mut().for_each(|v| *v = f64::NAN);
        }
    };
    // 停滞(目的関数がほぼ進まないピボット)がこの回数を超えたら Bland 規則に切り替える。
    let stall_limit = (STALL_LIMIT_PER_ROW * m).max(STALL_LIMIT_MIN);
    // 行の実行不能判定の許容誤差の下限: 主ループで `x_B` のずれから広げた値 ([`set_row_primal_error`])。
    let tol_floor = row_infeas_tol();
    // 連続した停滞ピボットの数。
    let mut stall_count = 0usize;
    // Bland 規則(最小添字優先)による巡回防止モードか。
    let mut bland_mode = false;
    // 摂動済みコスト。この段の双対値 `d` はこれに基づく。主ループと同じ [`dual_active_costs`]
    // (スラック列は真の費用) を使い、主ループが最適と判断した基底がこの段の費用でも双対実行
    // 可能になるようにする (cont1 分析の策5 前半)。`ENOMOTO_POLISH_PERTURB_SLACK=1` で旧動作
    // (`super::perturb_costs` をそのまま使い、スラック列も摂動する。A/B 用)。
    let active_cost = if tunable!("ENOMOTO_POLISH_PERTURB_SLACK", 0u8, u8) != 0 { super::perturb_costs(std) } else { dual_active_costs(std) };
    // 区間計時 (`ENOMOTO_MIP_XPROF`、analysis/lpiter_20261123): 仕上げの段の費用の用意
    xprof("pol_cost");

    let mut lu = lu;
    let mut drop_watch = super::DropWatch::new(true);
    // 入る列の FTRAN・ピボット行の BTRAN・FT 更新・再分解トリガ (主単体法と共有する部品)。
    let mut price_drop = super::PriceDrop::new();
    let mut kernel = super::basis_kernel::BasisKernel::new(m, ft_max_updates(m));
    // ピボット行の BTRAN・入る列の FTRAN の結果の非ゼロ行 (昇順、`kernel` から)。
    let mut rho_rows: Vec<usize> = Vec::with_capacity(m);
    let mut alpha_rows: Vec<usize> = Vec::with_capacity(m);
    // 前回の残差チェックからの FT チェック回数(`RESIDUAL_CHECK_MULTIPLIER` 回ごとに残差を測る)。
    let mut since_residual_check = 0usize;
    // LU 求解用の作業領域。
    let mut lu_scratch = vec![0.0f64; m];
    // `ENOMOTO_PROF_PHASES_EXT` 診断: この段の再分解回数(うち CLOCK トリガ分)をローカルに数える。
    let profile_phases_polish = env_str!("ENOMOTO_PROF_PHASES_EXT").is_some();
    let mut polish_clock_refactors = 0usize;
    let mut polish_refactors = 0usize;

    // この段は cleanup が残した任意の基底から始まるため、増分更新を始める前に
    // その基底の `c_B` に対する BTRAN を 1 回行って被約費用 `d` を正しく初期化する。
    let mut d = vec![0.0f64; n_total];
    {
        let c_b: Vec<f64> = basis.iter().map(|&bv| active_cost[bv]).collect();
        let mut y = vec![0.0f64; m];
        lu.solve_transpose_into(&c_b, &mut lu_scratch, &mut y);
        for j in 0..n_total {
            let mut dj = active_cost[j];
            for &(i, v) in std.cols.col(j) {
                dj -= v * y[i];
            }
            d[j] = dj;
        }
    }
    // 区間計時: 作業領域の確保と被約費用 `d` の計算し直し
    xprof("pol_d");
    if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
        // 開始時の (この段の費用での) 双対実行不能列数。固定列は除く。
        let n_bad = (0..n_total)
            .filter(|&j| {
                std.lb[j] != std.ub[j]
                    && match nb_status[j] {
                        None => false,
                        Some(NbStatus::Lower) => d[j] < -TOL,
                        Some(NbStatus::Upper) => d[j] > TOL,
                        Some(NbStatus::Zero) => d[j].abs() > TOL,
                    }
            })
            .count();
        eprintln!("DEBUG_EXT: polish_start_dual_infeasible_cols={n_bad}");
    }

    // 作業バッファ(ループ前に一度だけ確保し毎反復再利用)、行方向 PRICE、`d` の増分更新は
    // 主フェーズと同じ手法を単一の `f64` チャネルで使う。
    // `a_p`: ピボット行 `rho^T A`。`touched`/`touched_cols`: `a_p` の非ゼロ列の印と一覧。
    // `x_b`: 基底変数の値(基底位置順)。`rho`: `B^-T e_r`。
    // `alpha_full`: `B^-1 A_q`。`candidates`: 比率テストの候補。
    let mut a_p = vec![0.0f64; n_total];
    let mut touched = vec![false; n_total];
    let mut touched_cols: Vec<usize> = Vec::new();
    let mut x_b = vec![0.0f64; m];
    let mut rho = vec![0.0f64; m];
    let mut alpha_full = vec![0.0f64; m];
    let mut candidates: Vec<Cand> = Vec::new();

    // BFRT 結合フリップの `solve_sparse_into` 専用の作業領域(`lu_scratch` とは共有しない)。
    let mut sparse_scratch = vec![0.0f64; m];
    let mut gp_scratch = sparse_lu::GpScratch::new(m);

    // BFRT 結合フリップの FTRAN 結果密度の移動平均(入る列の分は `kernel` が持つ)。
    // 入力の非ゼロ数と合わせて密/疎ソルブの切り替えに使う。再分解をまたいで保持する。
    let mut density_bfrt = sparse_lu::FtranDensity::new();

    // BFRT 結合フリップ: 反転する全列の境界変化量をまとめた右辺 (`combined`)、その非ゼロ行の
    // 印と一覧、FTRAN 結果 (`combined_alpha`)、疎ソルブ入力用バッファ。
    let mut combined = vec![0.0f64; m];
    let mut combined_touched_flag = vec![false; m];
    let mut combined_touched: Vec<usize> = Vec::new();
    let mut combined_alpha = vec![0.0f64; m];
    let mut sparse_buf: Vec<(usize, f64)> = Vec::with_capacity(m);

    // 丸め誤差の範囲内でしか実行不能でないと判定された基底変数の印(変数番号で添字付け)。
    let mut noise_feasible = vec![false; n_total];
    // `ENOMOTO_DISABLE_UPDATE_VERIFY` で updateVerify を無効化するか。
    let update_verify_disabled = env_str!("ENOMOTO_DISABLE_UPDATE_VERIFY").is_some();

    // `x_B` の初期値を一度だけ解き、以後は増分で維持する。
    lu.solve_into(&compute_rhs_plain(std, nb_status), &mut lu_scratch, &mut x_b);
    // 主実行不能な基底行の集合(超疎 chuzr 用)。
    let mut infeasible_rows = InfeasibleRows::new(m);
    infeasible_rows.rebuild(m, |i| row_infeasible_plain(std, basis, &x_b, &noise_feasible, i, tol_floor));
    // 区間計時: 作業領域の確保と `x_B` の解き直し・主実行不能な行の集合 (この後のループと終わりは `polish` に入る)
    xprof("pol_xb");
    if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
        // 診断: 仕上げの始めの主実行不能 (真の境界、許容 `tol_floor`) の行の数・最大・和
        let (mut mx, mut sum) = (0.0f64, 0.0f64);
        for &i in infeasible_rows.rows.iter() {
            let bv = basis[i];
            let dv = (std.lb[bv] - x_b[i]).max(x_b[i] - std.ub[bv]).max(0.0);
            mx = mx.max(dv);
            sum += dv;
        }
        eprintln!("DEBUG_EXT: polish_start_primal_infeasible_rows={} max={mx:.3e} sum={sum:.3e} tol_floor={tol_floor:.3e}", infeasible_rows.rows.len());
    }

    // S5 (`ENOMOTO_HANDOFF_FLIP=1`、既定オフ): 真のコストで双対実行不能な箱型列を
    // 境界フリップしてからこのループを最大 1 回だけ再開する(再開箇所を参照)。
    // `handoff_flip_mode >= 2` なら反転不能な列があっても反転可能な分だけ反転する。
    let handoff_flip_mode = tunable!("ENOMOTO_HANDOFF_FLIP", 0u8, u8);
    let handoff_flip = handoff_flip_mode != 0;
    // すでに S5 の再開を 1 回行ったか。
    let mut flip_restarted = false;
    // 主単体法への引き継ぎから双対ループへ戻った回数 (cont1 策2)。
    let mut handoff_rounds = 0usize;
    // `ENOMOTO_T_DUAL_RANGE_CHECK` (既定 1、`0` で前の形。analysis/smallcoef_20261211 の 4.1 節の A2。P58 で 1T は中立 (1.001)、
    // 4T の 1 回目の 1.059 は取り直しで 1.004 (同じ版どうしの揺れ 0.976) と揺れだったので既定にした (7 節)): 最適の判定は尺度付けの後の
    // 被約費用 d'_j を絶対の `TOL` と比べるので、費用の小さい列で係数の大きい列 (尺度 d_j が小さい) は元の尺度で向きの誤った被約費用が
    // あっても「最適」になる (fuzz_smallcoef 種 1404: 費用 −1e-6・係数 71240 の列が d'_j ≈ 1e-11 で動かない)。幅の有限な非基底の列で、
    // 被約費用に幅を掛けた目的の改善の上限 |d'_j| (ub'_j − lb'_j) (尺度によらず元の問題と同じ値) が `TOL` を越えるものを反対側の境界へ
    // 反転して、このループ (真の被約費用) を続ける。反転は `HANDOFF_MAX_ROUNDS` 回まで (越えたら前の形のとおり今の点を返す)
    let range_check_mode = tunable!("ENOMOTO_T_DUAL_RANGE_CHECK", 1usize, usize);
    let range_check = range_check_mode != 0;
    // `=2` (試作、analysis/nodesep_20261222 5.21): 反転の利得 |d| × 幅を、絶対の `TOL` でなく、その点の目的値の大きさに対する
    // 丸めの目安 `TOL` · max(1, |目的|) と比べる (smallcoef 4.1 節の案 A2 の元の形「1e-9 (1 + |目的|)」。新しい数はない)。
    // net12 の木では、許容の内の d (2e-10〜1e-9、行の双対の雑音) に幅 2〜6 を掛けた 1e-9〜6e-9 (目的 132 に対して相対 1e-11) で反転し、
    // 主の実行不能行 400〜1500 本を仕上げの Dantzig の規則で直すのに 1 本 2000〜57000 反復かかっていた
    let range_rel = range_check_mode >= 2;
    // `=3` (試作、nodesep 5.21 の続き): `=2` の目安を列ごとでなく合計で守る。利得の大きい列から反転し、反転しなかった列の
    // 利得の合計が `TOL` · max(1, |目的|) 以下になったところで止める (列が多いと、列ごとの比べでは見逃した量の合計が目安の数十倍になる:
    // 先端の net12 fn で最大 49.9 倍)。新しい数はない
    let range_sum = range_check_mode == 3;
    // `=4` (試作、nodesep 5.21 の案 a、HEAD5): 反転せず、向きの誤った列の利得 |d| × 幅の合計 (`=2` の目安で切らない全部) を
    // [`RANGE_SLACK`] に置く。分枝限定法はノードの LP の値からそれを引いた値を下界 (刈り) にだけ使う。最適と判定した点の値・
    // 暫定解の受け入れはそのまま。反転の手間はかからない
    // 下界から引くのは分枝限定法のノードの LP (呼ぶ側が [`set_range_slack_active`] で立てた間) だけ。ほかの LP (根・強分枝・サブ MIP・
    // 解として使う LP) では今の形 (`=1`、絶対の `TOL` で反転) のまま
    let range_slack_only = range_check_mode == 4 && RANGE_SLACK_ACTIVE.with(|c| c.get());
    let range_rel = range_rel && !(range_check_mode == 4 && !range_slack_only);
    // `=5` (試作、nodesep 5.21、HEAD5): `=4` を「その LP で `=1` なら反転していた場合だけ」に絞る。ノードの LP では、`=1` が反転する列
    // (利得 > `TOL`) を反転せずに、その利得の合計だけを下界から引く。反転の要らない LP では `=1` とまったく同じ (引かない・反転しない)。
    // ほかの LP は `=1` のまま
    let range_slack_flips = range_check_mode == 5 && RANGE_SLACK_ACTIVE.with(|c| c.get());
    let range_rel = range_rel && range_check_mode != 5;
    // `=6` (試作、nodesep 5.21、HEAD5): `=1` のとおり反転して仕上げ、反転の後の仕上げがこの LP の反復の上限に当たったら、反転の前の
    // 基底・境界の側に戻し、反転した列の利得の合計を下界から引く (`=5` の形) で終える。上限に当たらない反転 (軽い反転) の道筋は `=1` と同じ。
    // (初めの形は「反転の後の手間 (手間の時計) が、この求解で反転するまでの手間を越えたら戻す」だったが、温め始動のノードの LP は反転までの
    // 手間が小さく、neos-911970 で効いている軽い反転まで戻して遅くなった: 1T 種 2 で 20.4 → 44.4 秒。analysis/nodesep_20261222/rangechk 10 節)
    // 分枝限定法のノードの LP だけ (ほかの LP は `=1` のまま)。反転の前の基底・非基底の側・基底の値を写して持つ (行と列の数に比例)
    let range_try6 = range_check_mode == 6 && RANGE_SLACK_ACTIVE.with(|c| c.get());
    let range_rel = range_rel && range_check_mode != 6;
    // `=7` (試作、analysis/lpstall_20261228/stall.md の 3 節): 確かめは `=1` と同じ (利得 > `TOL` の列)。見つかったら反転せずに、`ENOMOTO_T_DUAL_RANGE_ONESIDED` と
    // 同じく費用を 2 のべき乗倍した主単体法で、今の主実行可能な点から直す。直せなければ `=1` のとおり反転する。
    // `=8` (試作、同 10 節): `=1` のとおり反転し、反転の後の手間がこの求解の反転までの手間を越えたら、反転の前に戻して `=7` の形で直す。
    // 払いすぎは反転までの手間 1 回分までで、越えない反転の道筋は `=1` と同じ。新しい数はない
    let mut range_primal = range_check_mode == 7;
    let range_try8 = range_check_mode == 8;
    // `=8` の試験用: 戻すまでの手間の倍率 (既定 1。0 なら反転の後の最初の反復で必ず戻し、小さい問題でもその道筋を通す)
    let range8_factor = tunable!("ENOMOTO_T_DUAL_RANGE8_FACTOR", 1.0f64, f64);
    let range_rel = range_rel && !range_primal && !range_try8;
    // `=8`: 反転の前の (基底, 基底の位置, 非基底の側, 戻す手間の時刻)
    let mut range8_snap: Option<(Vec<usize>, Vec<Option<usize>>, Vec<Option<NbStatus>>, f64)> = None;
    // `=6`: 反転の前の (基底, 基底の位置, 非基底の側, 反転した列の利得の合計, 反転した時の手間, 戻すまでの手間の枠)
    let mut range6_snap: Option<(Vec<usize>, Vec<Option<usize>>, Vec<Option<NbStatus>>, f64, f64, f64)> = None;
    // `=6`: 反転の前に戻した (以後は打ち切りを見ない)
    let mut range6_back = false;
    let mut range_rounds = 0usize;
    // `ENOMOTO_T_DUAL_RANGE_ONESIDED` (既定 1、`0` で前の形。analysis/widecoef_20261224 の 69 節): 範囲の確かめは幅の有限な列だけを見るので、
    // 不等式の行のスラックの被約費用 (= 行の双対) が許容の内で向きを誤ると見逃していた。smallcoef の種 9319574: 費用 -1e-6 の列が係数 -87646 の
    // 行の基底にいて、行の双対が 1.1e-11。行の活動量の幅は 4e13 あるので目的は 498 も悪いのに「最適」と返し、根の下界が本当の最適より上になって
    // 整数の最適解を刈っていた。`1` は食い違いの上限が 1e-9 max(1, |目的|) を、`2` は 1e-6 max(1, |目的|) を越えたら直す
    let onesided_mode = if range_check { tunable!("ENOMOTO_T_DUAL_RANGE_ONESIDED", 1usize, usize) } else { 0 };
    let mut onesided_rounds = 0usize;
    rcd_add(1, 1);

    // 作業 #5 M2 (主ループの `infeas_check!` と同じ考え): 実行不能を結論する直前に、(1) 更新済みの分解なら
    // 再分解してやり直し、(2) Farkas の証明([`infeasibility_certified`]、真の境界)が成り立たなければ LU の閾値を
    // 1 段上げて再分解し、上げられなければ誤った `Infeasible` の代わりに `None`(`NotSolved`)を返す。
    // (polish は最終段なので、主ループの M1 のように行を雑音として外すことはしない: 本物の違反を残した解を返しうるため。)
    let polish_noise_c: f64 = tunable!("ENOMOTO_T_NOISE_C", NOISE_C, f64);
    let mut polish_uncertified = 0usize;
    let row_noise = ROW_NOISE.with(|c| c.get());
    // 作業 #5 M1/M1'(polish 版): `‖rho‖^2` が `NOISE_MIN_SQRT_W^2` を超える行だけ、逸脱と比率テストの候補に
    // 主ループと同じ雑音判定を掛ける(`‖rho‖` は PRICE の走査で求める)。`polish_col_inf_norm` は `‖a_j‖∞`(遅延構築)。
    let polish_noise_min_w: f64 = {
        let s = tunable!("ENOMOTO_T_NOISE_MIN_SQRT_W", NOISE_MIN_SQRT_W, f64);
        s * s
    };
    let mut polish_col_inf_norm: Vec<f64> = Vec::new();
    // 作業 #5 M3(polish 版): 直近の成功した再分解以降のピボットとフリップの記録([`rollback_core`])と、
    // 巻き戻したピボットの `(r, q)` の禁止(比率テストで行 `r` について列 `q` を外す、`usize::MAX` = なし)。
    let pivot_rollback = tunable!("ENOMOTO_T_PIVOT_ROLLBACK", 1u8, u8) != 0;
    let mut pivot_log: Vec<PivotRec> = Vec::new();
    let mut pivot_flips: Vec<usize> = Vec::new();
    let mut polish_bans: Vec<(usize, usize)> = Vec::new();
    let mut polish_rollbacks = 0usize;
    macro_rules! polish_refactor {
        () => {{
            match refactorize(std, basis_pos, Some(&lu)) {
                Some(l) => {
                    pivot_log.clear();
                    pivot_flips.clear();
                    l
                }
                None => {
                    if !pivot_rollback {
                        return None;
                    }
                    let (l, bans) = rollback_core(std, basis, basis_pos, nb_status, &mut pivot_log, &mut pivot_flips, &lu, &mut |_, _| {})?;
                    polish_rollbacks += 1;
                    dse_invalidate(&mut dse);
                    if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
                        eprintln!("DEBUG_EXT: polish singular refactor -> rolled back pivots (last r={} q={}, banned {}), rollbacks={polish_rollbacks}", bans[0].0, bans[0].1, bans.len());
                    }
                    if polish_rollbacks > ROLLBACK_MAX {
                        return None;
                    }
                    pivot_log.clear();
                    pivot_flips.clear();
                    for b in bans {
                        if !polish_bans.contains(&b) {
                            polish_bans.push(b);
                        }
                    }
                    // 巻き戻したピボットの双対ステップを捨てるため、被約費用を作り直す。
                    polish_fresh_d(std, &l, basis, &active_cost, &mut lu_scratch, &mut d);
                    l
                }
            }
        }};
    }
    macro_rules! polish_infeas_check {
        ($r:expr, $needed:expr) => {{
            let r: usize = $r;
            let needed: f64 = $needed;
            if polish_noise_c > 0.0 || tunable!("ENOMOTO_T_INFEAS_CERTIFY", 1u8, u8) != 0 {
                let debug = env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some();
                if lu.update_count() > 0 {
                    lu = polish_refactor!();
                    lu.solve_into(&compute_rhs_plain(std, nb_status), &mut lu_scratch, &mut x_b);
                    infeasible_rows.rebuild(m, |i| row_infeasible_plain(std, basis, &x_b, &noise_feasible, i, tol_floor));
                    continue;
                }
                let rho_norm = rho.iter().map(|v| v * v).sum::<f64>().sqrt();
                if !infeasibility_certified(std, basis_pos, nb_status, &rho, r, |j| (std.lb[j], std.ub[j])) {
                    if row_noise && CERT_IN_NOISE.with(|c| c.get()) {
                        noise_feasible[basis[r]] = true;
                        infeasible_rows.set(r, false);
                        continue;
                    }
                    polish_uncertified += 1;
                    if debug {
                        eprintln!("DEBUG_EXT: polish infeas_guard: uncertified r={r} needed={needed:.3e} |rho|={rho_norm:.3e} count={polish_uncertified}");
                    }
                    if polish_uncertified > UNCERTIFIED_MAX || !sparse_lu::escalate_pivot_threshold() {
                        RESTART_BAILOUT.with(|f| f.set(true));
                        return None;
                    }
                    lu = polish_refactor!();
                    lu.solve_into(&compute_rhs_plain(std, nb_status), &mut lu_scratch, &mut x_b);
                    infeasible_rows.rebuild(m, |i| row_infeasible_plain(std, basis, &x_b, &noise_feasible, i, tol_floor));
                    continue;
                }
            }
        }};
    }
    let mut fine_row: Option<usize> = None;
    let polish_proglb = env_str!("ENOMOTO_SIMPLEX_POLISH_PROGLB").is_some_and(|v| v != "0");
    let max_iters = super::max_iters_for(m, n_total);
    for iter_idx in 0..max_iters {
        if iter_idx & 63 == 0 && crate::cancel::is_cancelled() {
            note_cancelled();
            return None; // 同時実行の相手が先に結論を出した
        }
        drop_watch.iter();
        EXT_POLISH_ITERS.with(|x| x.set(x.get() + 1));
        rcd_add(2, 1);
        // `=6`: 反転の後の仕上げがこの LP の反復の上限 (分枝限定法が渡す既存の上限、[`ExtControl::iteration_limit`]) に当たったら、
        // 反転の前に戻して引く形で終える (払った手間は戻らないが、上限で止まった LP の全論理変数からの解き直し・Error を避ける)。
        // 戻した後は打ち切りを見ずに、戻した点 (主実行可能・真の費用で許容の内) を最適として返す
        // 試作 `ENOMOTO_SIMPLEX_POLISH_PROGLB=1` (既定は切、analysis/lpstall_20261228/stall.md の 10 節): 進みの見張り ([`ExtProgress`]) に、仕上げの中でも
        // 今の基底の双対から作った下界 (どの基底でも正しい) を渡す。今までは -inf で、見張りの判定が毎回飛んでいた。打ち切り値との比べは今までどおりしない
        let ext_stop_now = !range6_back && ext_check(iter_idx, false, || if polish_proglb { lower_bound_from_basis(std, basis, &lu) } else { f64::NEG_INFINITY });
        if ext_stop_now && range6_snap.is_some() && EXT_STOP.with(|x| x.get()) == ExtStop::IterationLimit {
            EXT_STOP.with(|x| x.set(ExtStop::None));
            range6_back = true;
            let (b0, bp0, nb0, sl, _, _) = range6_snap.take().unwrap();
            basis.copy_from_slice(&b0);
            basis_pos.copy_from_slice(&bp0);
            nb_status.copy_from_slice(&nb0);
            lu = refactorize(std, basis_pos, Some(&lu))?;
            pivot_log.clear();
            pivot_flips.clear();
            dse_invalidate(&mut dse);
            lu.solve_into(&compute_rhs_plain(std, nb_status), &mut lu_scratch, &mut x_b);
            let c_b: Vec<f64> = basis.iter().map(|&bv| std.c[bv]).collect();
            let mut y = vec![0.0f64; m];
            lu.solve_transpose_into(&c_b, &mut lu_scratch, &mut y);
            for j in 0..n_total {
                let mut dj = std.c[j];
                for &(i, v) in std.cols.col(j) {
                    dj -= v * y[i];
                }
                d[j] = dj;
            }
            noise_feasible.fill(false);
            infeasible_rows.rebuild(m, |i| row_infeasible_plain(std, basis, &x_b, &noise_feasible, i, tol_floor));
            range_rounds = HANDOFF_MAX_ROUNDS;
            stall_count = 0;
            RANGE_SLACK.with(|c| c.set(c.get() + sl));
            rangechk_note_slack(0.0);
            RANGECHK_SLACK6.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
            continue;
        }
        // `=8`: 反転の後の手間が反転までの手間を越えた。反転の前の点に戻し、次の最適の判定で主単体法で直す
        if !ext_stop_now && (iter_idx & 63 == 0 || range8_factor == 0.0) && range8_snap.as_ref().is_some_and(|s| crate::ticks::total_quiet() >= s.3) {
            let (b0, bp0, nb0, _) = range8_snap.take().unwrap();
            range_primal = true;
            basis.copy_from_slice(&b0);
            basis_pos.copy_from_slice(&bp0);
            nb_status.copy_from_slice(&nb0);
            lu = refactorize(std, basis_pos, Some(&lu))?;
            pivot_log.clear();
            pivot_flips.clear();
            dse_invalidate(&mut dse);
            lu.solve_into(&compute_rhs_plain(std, nb_status), &mut lu_scratch, &mut x_b);
            polish_fresh_d(std, &lu, basis, &std.c, &mut lu_scratch, &mut d);
            noise_feasible.fill(false);
            infeasible_rows.rebuild(m, |i| row_infeasible_plain(std, basis, &x_b, &noise_feasible, i, tol_floor));
            kernel.reset_periodic();
            stall_count = 0;
            bland_mode = false;
            if env_str!("ENOMOTO_DIAG_RANGE8").is_some() {
                eprintln!("RANGE8: m {m} back to the point before the flips at polish_iter={iter_idx}, infeasible rows {}", infeasible_rows.rows.len());
            }
            continue;
        }
        if range_rounds > 0 {
            rcd_add(5, 1);
        }
        if ext_stop_now {
            if range_rounds > 0 {
                rcd_add(6, 1);
            }
            xprof("main_ext");
            return None; // 外部の打ち切り条件 (分枝限定法の LP)
        }
        // chuzr: 重みなしの最大逸脱 (Dantzig) 規則。`infeasible_rows.rows` のみを走査する。
        // 同値のときは小さい行番号、`bland_mode` では常に最小行番号を選ぶ。
        let mut best: Option<(usize, i32, f64)> = None;
        let mut best_key = f64::NEG_INFINITY;
        for &i in &infeasible_rows.rows {
            let Some((d_dir, mag)) = row_deviation_plain(std, basis, &x_b, &noise_feasible, i, tol_floor) else { continue };
            let key = mag;
            let better = match best {
                None => true,
                Some((br, _, _)) => {
                    if bland_mode {
                        i < br
                    } else if key > best_key {
                        true
                    } else if key < best_key {
                        false
                    } else {
                        i < br
                    }
                }
            };
            if better {
                best = Some((i, d_dir, mag));
                best_key = key;
            }
        }
        #[cfg(debug_assertions)]
        {
            // `InfeasibleRows` が全行の新規走査結果と一致することを確認する。
            let mut fresh: Vec<usize> = (0..m).filter(|&i| row_infeasible_plain(std, basis, &x_b, &noise_feasible, i, tol_floor)).collect();
            let mut maintained: Vec<usize> = infeasible_rows.rows.clone();
            fresh.sort_unstable();
            maintained.sort_unstable();
            debug_assert_eq!(fresh, maintained, "InfeasibleRows drifted from a fresh scan at polish iter {iter_idx}");
        }

        // 主実行不能行が無ければ(摂動コストに対し)最適: 真のコストで双対実行可能性を確かめて返す。
        let Some((r, d_dir, needed)) = best else {
            let mut x = vec![0.0; n_total];
            for j in 0..n_total {
                x[j] = match basis_pos[j] {
                    Some(pos) => x_b[pos],
                    None => match nb_status[j].unwrap() {
                        NbStatus::Lower => std.lb[j],
                        NbStatus::Upper => std.ub[j],
                        NbStatus::Zero => 0.0,
                    },
                };
            }
            if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
                let obj: f64 = (0..n_total).map(|j| std.c[j] * x[j]).sum();
                eprintln!("DEBUG_EXT: polish_iters={iter_idx} bland_mode={bland_mode} obj={obj}");
            }
            // この点は摂動コストに対して最適。コスト摂動が真の双対実行不能性を
            // 隠していないかを、摂動なしのコストで `d` を再計算して確かめる。
            let mut true_d = vec![0.0f64; n_total];
            // 被約費用の丸め誤差の目安 `|c_j| + Σ |a_ij y_i|` (列ごと)
            let mut d_mag = vec![0.0f64; n_total];
            // 真の費用の双対 (下の `record_duals_owned` にも渡す)
            let mut polish_y = vec![0.0f64; m];
            {
                let c_b: Vec<f64> = basis.iter().map(|&bv| std.c[bv]).collect();
                let y = &mut polish_y;
                lu.solve_transpose_into(&c_b, &mut lu_scratch, y);
                for j in 0..n_total {
                    let mut dj = std.c[j];
                    let mut mag = std.c[j].abs();
                    for &(i, v) in std.cols.col(j) {
                        dj -= v * y[i];
                        mag += (v * y[i]).abs();
                    }
                    true_d[j] = dj;
                    d_mag[j] = mag;
                }
            }
            // 固定列 (`lb == ub`) はどのピボットでも動かないので、符号の誤った被約費用が
            // あっても実行可能な対処が無く、双対実行不能とは数えない
            // (`ENOMOTO_POLISH_DUAL_KEEP_FIXED` で数える)。`polish_dual_tol` は既定で `TOL`
            // (`ENOMOTO_POLISH_DUAL_TOL` で上書き可)。
            // 費用が大きい列では、被約費用 `c_j - a_jᵀy` の丸め誤差 (`ε (|c_j| + Σ |a_ij y_i|)` 程度) だけで絶対の `TOL` を
            // 超える。その大きさ (`ENOMOTO_T_POLISH_DUAL_ROUND_K` 倍、既定 64) までは双対実行不能と数えない。leo1 (費用 3e7)
            // の根の LP では d_j = -2.4e-9 (相対 1e-16) の 1 列が主単体法への引き継ぎで消えず、引き継ぎの上限 (3 回) で
            // `NotSolved` になっていた (費用が 7e4 程度より小さい列では従来と同じ `TOL`)
            let polish_dual_tol = tunable!("ENOMOTO_POLISH_DUAL_TOL", TOL, f64);
            let round_k = tunable!("ENOMOTO_T_POLISH_DUAL_ROUND_K", 64.0, f64) * f64::EPSILON;
            // `ENOMOTO_T_DUAL_TOL_NOISE=<倍数 k>` (既定 16、`=0` で前の既定。analysis/shiftreg_20261223): 基底の列の被約費用 (真の値は 0) の残差
            // `r = c_B - B^T y` の最大を丸めの雑音の大きさとし、双対の許容を max(TOL, k max|r|) にする (雑音のない問題では TOL のまま)。
            // 費用の尺度の大きい問題 (shiftreg2-7 の罰則 1e6) で、雑音の列を双対実行不能と数えて主単体法への引き継ぎを繰り返すのを防ぐ。
            // 同じ雑音の許容を、仕上げの双対の許容 (緩めた受け入れと gap の確かめ)・主単体法へ渡すときの入る列の価格の許容・範囲の確かめの反転の
            // 雑音の線の 3 か所で使う (どれを外しても下の得のどれかが消える。README の 11 節)。
            // 既定化 (利用者の承認 2026-12-24): P58 の (秒+10) の比 1T 種 3 0.989・4T 種 1・2 0.994、mzzv42z 0.71、dfl001 は時間切れ → 1.5 秒、
            // shiftreg2-7 は根の LP が解けない → 2 秒
            let noise_k = tunable!("ENOMOTO_T_DUAL_TOL_NOISE", 16.0f64, f64);
            let mut noise_tol = if noise_k > 0.0 {
                let r = basis.iter().fold(0.0f64, |a, &bv| a.max(true_d[bv].abs()));
                noise_k * r
            } else {
                0.0
            };
            // 緩めた許容でだけ最適と受け入れる点 (緩める前の許容では双対実行不能な列がある) は、c·x と真の LP の値の差の上限
            // ([`noise_accept_gap`]: 乗数 y からのラグランジュの下界との差。無限の境界の列は行からの含意の上下限、乗数を (1 - θ) 倍した値も試す)
            // が有限で TOL max(1, |c·x|) 以下のときだけ受け入れる。そうでなければ緩めるのをやめて今までの道 (緩める前の許容) に戻す
            if noise_tol > 0.0 {
                let strict = |j: usize| polish_dual_tol.max(round_k * d_mag[j]);
                let bad_at = |j: usize, tol: f64| -> bool {
                    if tunable!("ENOMOTO_POLISH_DUAL_KEEP_FIXED", 0u8, u8) == 0 && std.lb[j] == std.ub[j] {
                        return false;
                    }
                    match nb_status[j] {
                        None => false,
                        Some(NbStatus::Lower) => true_d[j] < -tol,
                        Some(NbStatus::Upper) => true_d[j] > tol,
                        Some(NbStatus::Zero) => true_d[j].abs() > tol,
                    }
                };
                let loosened_ok = !(0..n_total).any(|j| bad_at(j, strict(j).max(noise_tol)));
                let nb_strict = (0..n_total).filter(|&j| bad_at(j, strict(j))).count() as u64;
                if loosened_ok && nb_strict > 0 {
                    let obj: f64 = (0..n_total).map(|j| std.c[j] * x[j]).sum();
                    let (gap, theta) = noise_accept_gap(std, &x, &polish_y, &true_d);
                    let ok = gap <= TOL * std.obj_size(obj).max(1.0);
                    noise_accept_count(nb_strict, gap, obj, ok);
                    if env_str!("ENOMOTO_DEBUG_DUAL_TOL_NOISE").is_some() {
                        eprintln!("DUAL_TOL_NOISE: gap check: {nb_strict} columns dual infeasible at the strict tol, gap bound {gap:.3e} (objective {obj:.6e}) -> {}", if ok { "accept" } else { "fall back to the strict tol" });
                    }
                    if !ok {
                        noise_tol = 0.0;
                    } else {
                        // 受け入れた: 呼び出し側 (MIP の LP、[`take_polish_gap`]) が下界に c·x でなく c·x − gap を使うよう記録する。
                        // gap は乗数 (1 − θ) y についての値なので、記録する双対 (MIP の被約費用の固定・双対の証明・RCROW などが使う) も
                        // (1 − θ) y にして、c·x − gap と被約費用が同じ乗数のラグランジュの下界の形にそろうようにする
                        // 診断 `ENOMOTO_DEBUG_NOISE_NOGAP` (調べるとき用、正しくない下界になりうる): `g` で gap を記録しない、`t` で双対を縮めない
                        let nogap = env_str!("ENOMOTO_DEBUG_NOISE_NOGAP").unwrap_or_default();
                        if !nogap.contains('g') {
                            POLISH_GAP.with(|c| c.set(c.get().max(gap)));
                        }
                        if theta > 0.0 && !nogap.contains('t') {
                            for v in polish_y.iter_mut() {
                                *v *= 1.0 - theta;
                            }
                        }
                    }
                }
            }
            let noise_tol = noise_tol;
            let dual_tol = |j: usize| polish_dual_tol.max(round_k * d_mag[j]).max(noise_tol);
            let exclude_fixed = tunable!("ENOMOTO_POLISH_DUAL_KEEP_FIXED", 0u8, u8) == 0;
            let is_dual_bad = |j: usize| -> bool {
                if exclude_fixed && std.lb[j] == std.ub[j] {
                    return false;
                }
                match nb_status[j] {
                    None => false,
                    Some(NbStatus::Lower) => true_d[j] < -dual_tol(j),
                    Some(NbStatus::Upper) => true_d[j] > dual_tol(j),
                    Some(NbStatus::Zero) => true_d[j].abs() > dual_tol(j),
                }
            };
            let true_dual_feasible = !(0..n_total).any(is_dual_bad);
            // `ENOMOTO_T_DUAL_TOL_NOISE` で緩めた許容で受け入れるとき: 緩める前の許容で双対実行不能な列の数・最大・それによる目的値の
            // 食い違いの上限 (Σ |d_j| × 幅。ラグランジュの下界 L(y) と c·x の差) を数え、診断に出す
            if noise_k > 0.0 && true_dual_feasible {
                let strict_tol = |j: usize| polish_dual_tol.max(round_k * d_mag[j]);
                let (mut nb, mut mx, mut gap) = (0u64, 0.0f64, 0.0f64);
                let mut ratios: Vec<f64> = Vec::new();
                let rmax = basis.iter().fold(0.0f64, |a, &bv| a.max(true_d[bv].abs()));
                for j in 0..n_total {
                    if exclude_fixed && std.lb[j] == std.ub[j] {
                        continue;
                    }
                    let bad = match nb_status[j] {
                        None => false,
                        Some(NbStatus::Lower) => true_d[j] < -strict_tol(j),
                        Some(NbStatus::Upper) => true_d[j] > strict_tol(j),
                        Some(NbStatus::Zero) => true_d[j].abs() > strict_tol(j),
                    };
                    if bad {
                        nb += 1;
                        mx = mx.max(true_d[j].abs());
                        gap += true_d[j].abs() * (std.ub[j] - std.lb[j]);
                        ratios.push(true_d[j].abs() / rmax.max(1e-300));
                    }
                }
                let _ = nb;
                if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() || env_str!("ENOMOTO_DEBUG_DUAL_TOL_NOISE").is_some() {
                    ratios.sort_by(|a, b| a.partial_cmp(b).unwrap());
                    let q = |f: f64| ratios.get(((ratios.len() as f64 - 1.0) * f).round() as usize).copied().unwrap_or(0.0);
                    eprintln!(
                        "DUAL_TOL_NOISE: basic residual max {rmax:.3e}, loosened tol {noise_tol:.3e}; accepted with {nb} columns dual infeasible at the strict tol (max |d| {mx:.3e}, |d|/max|r| median {:.3} p90 {:.3} max {:.3}), objective gap bound {gap:.3e}",
                        q(0.5),
                        q(0.9),
                        q(1.0)
                    );
                }
            } else if noise_k > 0.0 && env_str!("ENOMOTO_DEBUG_DUAL_TOL_NOISE").is_some() {
                let rmax = basis.iter().fold(0.0f64, |a, &bv| a.max(true_d[bv].abs()));
                let mut ratios: Vec<f64> = (0..n_total).filter(|&j| is_dual_bad(j)).map(|j| true_d[j].abs() / rmax.max(1e-300)).collect();
                ratios.sort_by(|a, b| a.partial_cmp(b).unwrap());
                let q = |f: f64| ratios.get(((ratios.len() as f64 - 1.0) * f).round() as usize).copied().unwrap_or(0.0);
                eprintln!(
                    "DUAL_TOL_NOISE: basic residual max {rmax:.3e}, loosened tol {noise_tol:.3e}; still {} columns dual infeasible (|d|/max|r| min {:.3} p10 {:.3} median {:.3} p90 {:.3} max {:.3})",
                    ratios.len(),
                    q(0.0),
                    q(0.1),
                    q(0.5),
                    q(0.9),
                    q(1.0)
                );
            }
            if !true_dual_feasible && env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
                // 真の費用での双対実行不能の大きさ (絶対値と、丸めの目安 `|c_j| + Σ|a_ij y_i|` に対する比) の分布 (診断)
                let (mut amax, mut rmax) = (0.0f64, 0.0f64);
                let mut cnt = [0usize; 4];
                for j in 0..n_total {
                    if !is_dual_bad(j) {
                        continue;
                    }
                    let v = true_d[j].abs();
                    let r = v / d_mag[j].max(1e-300);
                    amax = amax.max(v);
                    rmax = rmax.max(r);
                    for (k, th) in [1e-12, 1e-10, 1e-8, 1e-6].iter().enumerate() {
                        if r > *th {
                            cnt[k] += 1;
                        }
                    }
                }
                eprintln!("DEBUG_EXT: true-cost dual infeasibility: max abs {amax:.3e}, max rel to |c|+sum|a y| {rmax:.3e}, #rel>1e-12/1e-10/1e-8/1e-6 = {cnt:?}");
            }
            // A2 (`range_check`、上の宣言を参照): 許容 (`dual_tol`) の内でも、幅いっぱいに動かすと目的が `TOL` を越えて良くなる列
            if true_dual_feasible && range_check && range_rounds < HANDOFF_MAX_ROUNDS && !(range_primal && onesided_rounds < HANDOFF_MAX_ROUNDS) {
                // `=2` の目安: 今の点の目的値 (標準形の費用で。尺度をかけても利得と同じ倍率で動く)
                // 診断 `RANGECHK` (`ENOMOTO_MIP_LOG`、道筋は変えない): 反転しなかった列の |d| × 幅の合計 (見逃した量) を、`=2` の目安に対する倍率で数える
                let rc_diag = rangechk_diag_on();
                let obj_abs = if range_rel || rc_diag {
                    let mut obj = 0.0f64;
                    for j in 0..n_total {
                        let xj = match basis_pos[j] {
                            Some(pos) => x_b[pos],
                            None => match nb_status[j] {
                                Some(NbStatus::Lower) => std.lb[j],
                                Some(NbStatus::Upper) => std.ub[j],
                                _ => 0.0,
                            },
                        };
                        if std.c[j] != 0.0 && xj.is_finite() {
                            obj += std.c[j] * xj;
                        }
                    }
                    obj.abs()
                } else {
                    0.0
                };
                let gain_tol = if range_rel { TOL * obj_abs.max(1.0) } else { TOL };
                // 列 `j` の、向きの誤った被約費用で幅いっぱいに動かしたときの目的の改善の上限 (雑音を越えないなら 0)
                let range_gain = |j: usize| -> f64 {
                    let (lo, hi) = (std.lb[j], std.ub[j]);
                    if !(lo.is_finite() && hi.is_finite()) || lo == hi {
                        return 0.0;
                    }
                    // `ENOMOTO_T_DUAL_TOL_NOISE` が入なら、雑音の線も同じ雑音の許容 (`noise_tol`) で下から抑える (雑音の列を反転しない)
                    let noise = (round_k * d_mag[j]).max(noise_tol);
                    match nb_status[j] {
                        Some(NbStatus::Lower) if true_d[j] < -noise => -true_d[j] * (hi - lo),
                        Some(NbStatus::Upper) if true_d[j] > noise => true_d[j] * (hi - lo),
                        _ => 0.0,
                    }
                };
                if range_slack_only {
                    let sl: f64 = (0..n_total).map(|j| range_gain(j)).sum();
                    RANGE_SLACK.with(|c| c.set(c.get() + sl));
                }
                if range_slack_flips {
                    let sl: f64 = (0..n_total).map(|j| range_gain(j)).filter(|&g| g > gain_tol).sum();
                    if sl > 0.0 {
                        RANGE_SLACK.with(|c| c.set(c.get() + sl));
                        rangechk_note_slack(sl / (TOL * obj_abs.max(1.0)));
                    }
                }
                let range_flips: Vec<usize> = if range_slack_only || range_slack_flips {
                    Vec::new()
                } else if range_sum {
                    // 利得の大きい順 (同じなら列の番号の順) に、残りの合計が目安以下になるまで
                    let mut cand: Vec<(f64, usize)> = (0..n_total).map(|j| (range_gain(j), j)).filter(|&(g, _)| g > 0.0).collect();
                    let mut rest: f64 = cand.iter().map(|&(g, _)| g).sum();
                    cand.sort_by(|a, b| b.0.total_cmp(&a.0).then(a.1.cmp(&b.1)));
                    let mut v = Vec::new();
                    for &(g, j) in &cand {
                        if rest <= gain_tol {
                            break;
                        }
                        v.push(j);
                        rest -= g;
                    }
                    v
                } else {
                    (0..n_total).filter(|&j| range_gain(j) > gain_tol).collect()
                };
                if rc_diag {
                    let mut flipped = vec![false; 0];
                    if range_sum {
                        flipped = vec![false; n_total];
                        for &j in &range_flips {
                            flipped[j] = true;
                        }
                    }
                    let missed: f64 = (0..n_total).filter(|&j| if range_sum { !flipped[j] } else { range_gain(j) <= gain_tol }).map(|j| range_gain(j)).sum();
                    rangechk_note_missed(missed / (TOL * obj_abs.max(1.0)));
                }
                if !range_flips.is_empty() {
                    if range_rounds == 0 {
                        rcd_add(3, 1);
                    }
                    if range_try6 && range6_snap.is_none() {
                        let sl: f64 = range_flips.iter().map(|&j| range_gain(j)).sum();
                        let now = crate::ticks::total();
                        let budget = (now - DUAL_T0.with(|c| c.get())).max(0.0);
                        range6_snap = Some((basis.to_vec(), basis_pos.to_vec(), nb_status.to_vec(), sl, now, budget));
                    }
                    if range_try8 && !range_primal {
                        let now = crate::ticks::total_quiet();
                        range8_snap = Some((basis.to_vec(), basis_pos.to_vec(), nb_status.to_vec(), now + range8_factor * (now - DUAL_T0.with(|c| c.get())).max(0.0)));
                    }
                    rcd_add(4, range_flips.len() as u64);
                    if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
                        eprintln!("DEBUG_EXT: polish range-check flips={} round={range_rounds} at polish_iter={iter_idx}", range_flips.len());
                        // 診断 (道筋は変えない): 反転する列の被約費用・幅・丸めの目安・列の非零 (net12 の調べ、nodesep 5.21)
                        for &j in range_flips.iter().take(8) {
                            let col: Vec<String> = std.cols.col(j).iter().take(6).map(|&(i, v)| format!("{i}:{v:.3e}")).collect();
                            eprintln!(
                                "DEBUG_EXT:   flip j={j} (rows {m}, n_total {n_total}) {:?} d={:.3e} lb={:.3e} ub={:.3e} gain={:.3e} mag={:.3e} c={:.3e} nnz={} col=[{}]",
                                nb_status[j], true_d[j], std.lb[j], std.ub[j], true_d[j].abs() * (std.ub[j] - std.lb[j]), d_mag[j], std.c[j], std.cols.col(j).len(), col.join(" ")
                            );
                        }
                    }
                    for &j in &range_flips {
                        nb_status[j] = Some(match nb_status[j] {
                            Some(NbStatus::Lower) => NbStatus::Upper,
                            _ => NbStatus::Lower,
                        });
                    }
                    range_rounds += 1;
                    if env_str!("ENOMOTO_DIAG_RANGE8").is_some() {
                        eprintln!("RANGE8 flip: m {m} cols {} at polish_iter={iter_idx}", range_flips.len());
                    }
                    d.copy_from_slice(&true_d);
                    pivot_log.clear();
                    pivot_flips.clear();
                    lu.solve_into(&compute_rhs_plain(std, nb_status), &mut lu_scratch, &mut x_b);
                    noise_feasible.fill(false);
                    infeasible_rows.rebuild(m, |i| row_infeasible_plain(std, basis, &x_b, &noise_feasible, i, tol_floor));
                    if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
                        let s: f64 = infeasible_rows.rows.iter().filter_map(|&i| row_deviation_plain(std, basis, &x_b, &noise_feasible, i, tol_floor).map(|(_, mag)| mag)).sum();
                        eprintln!("DEBUG_EXT:   after the flips: infeasible rows {} sum {s:.3e}", infeasible_rows.rows.len());
                    }
                    stall_count = 0;
                    continue;
                }
            }
            // `ENOMOTO_T_DUAL_RANGE_ONESIDED` (宣言は `onesided_mode`): 動ける側の境界が無限の列 (不等式の行のスラックなど) は、上の範囲の
            // 確かめの反転ができない。行からの含意の幅で測った目的の食い違いが目安を越えるなら、費用を 2 のべき乗倍して
            // (被約費用が主単体法の許容を越えるようにして) 主単体法で直す
            if true_dual_feasible && (onesided_mode > 0 || range_primal) && onesided_rounds < HANDOFF_MAX_ROUNDS {
                // 向きの誤った被約費用の大きさ (丸めの雑音の内なら 0)
                let wrong = |j: usize| -> f64 {
                    let v = match nb_status[j] {
                        Some(NbStatus::Lower) if std.lb[j] != std.ub[j] => -true_d[j],
                        Some(NbStatus::Upper) if std.lb[j] != std.ub[j] => true_d[j],
                        Some(NbStatus::Zero) => true_d[j].abs(),
                        _ => 0.0,
                    };
                    if v > (round_k * d_mag[j]).max(noise_tol) { v } else { 0.0 }
                };
                // `=7`: 幅の有限な列も、幅いっぱいの利得が `TOL` を越えれば (`=1` が反転する列) 入れる
                let wide = |j: usize| std.lb[j].is_finite() && std.ub[j].is_finite();
                let bad: Vec<(usize, f64)> = (0..n_total)
                    .filter(|&j| !wide(j) || range_primal)
                    .map(|j| (j, wrong(j)))
                    .filter(|&(j, v)| v > 0.0 && (!wide(j) || v * (std.ub[j] - std.lb[j]) > TOL))
                    .collect();
                let ranged = bad.iter().any(|&(j, _)| wide(j));
                if !bad.is_empty() {
                    let mut d1 = vec![0.0f64; n_total];
                    for &(j, _) in &bad {
                        d1[j] = true_d[j];
                    }
                    let obj: f64 = (0..n_total).map(|j| std.c[j] * x[j]).sum();
                    let (gap, _) = noise_accept_gap(std, &x, &vec![0.0; m], &d1);
                    let lim = if onesided_mode == 1 { TOL } else { 1e-6 } * std.obj_size(obj).max(1.0);
                    if ranged || (gap.is_finite() && gap > lim) {
                        onesided_rounds += 1;
                        let big = bad.iter().fold(0.0f64, |a, &(_, v)| a.max(v));
                        // 一番大きい向き違いを 1e-6 〜 2e-6 に写す倍率
                        let k = 2f64.powi((1e-6 / big).log2().ceil().clamp(0.0, 60.0) as i32);
                        let mut scaled = std.clone();
                        scaled.c.iter_mut().for_each(|v| *v *= k);
                        let mut t = super::Tableau { std: &scaled, basis: basis.to_vec(), basis_pos: basis_pos.to_vec(), nb_status: nb_status.to_vec(), x: x.clone() };
                        let mut lu2 = lu.clone();
                        let saved = (EXT_STOP.with(|c| c.get()), RESTART_BAILOUT.with(|c| c.get()));
                        let prev = super::PRIMAL_PRICE_TOL_NOISE.with(|c| c.replace(noise_tol * k));
                        let r = super::run_phase2_incremental(&scaled, &mut t, &mut lu2, &mut super::PrimalStallState::new(), None);
                        super::PRIMAL_PRICE_TOL_NOISE.with(|c| c.set(prev));
                        let fixed = r == Some(Status::Optimal);
                        if range_primal && env_str!("ENOMOTO_DIAG_RANGE8").is_some() {
                            eprintln!("RANGE8 primal: m {m} cols {} ranged {ranged} at polish_iter={iter_idx} -> {r:?}", bad.len());
                        }
                        if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() || env_str!("ENOMOTO_DEBUG_RANGE_ONESIDED").is_some() {
                            eprintln!("RANGE_ONESIDED: {} columns, max |d| {big:.3e}, gap bound {gap:.3e} (objective {obj:.6e}), rows {m}, cost scale {k:e} -> {}", bad.len(), if fixed { "primal simplex" } else { "kept" });
                        }
                        if fixed {
                            pivot_log.clear();
                            pivot_flips.clear();
                            basis.copy_from_slice(&t.basis);
                            basis_pos.copy_from_slice(&t.basis_pos);
                            nb_status.copy_from_slice(&t.nb_status);
                            lu = lu2;
                            // 双対単体法の重みは今の基底のものでなくなる
                            dse_invalidate(&mut dse);
                            lu.solve_into(&compute_rhs_plain(std, nb_status), &mut lu_scratch, &mut x_b);
                            noise_feasible.fill(false);
                            infeasible_rows.rebuild(m, |i| row_infeasible_plain(std, basis, &x_b, &noise_feasible, i, tol_floor));
                            let c_b: Vec<f64> = basis.iter().map(|&bv| std.c[bv]).collect();
                            let mut y = vec![0.0f64; m];
                            lu.solve_transpose_into(&c_b, &mut lu_scratch, &mut y);
                            for j in 0..n_total {
                                d[j] = std.c[j] - std.cols.col(j).iter().map(|&(i, v)| v * y[i]).sum::<f64>();
                            }
                            kernel.reset_periodic();
                            stall_count = 0;
                            continue;
                        }
                        // 直せなかった: 前の形のとおり今の点を返す (基底は変えていない)
                        EXT_STOP.with(|c| c.set(saved.0));
                        RESTART_BAILOUT.with(|c| c.set(saved.1));
                        onesided_rounds = HANDOFF_MAX_ROUNDS;
                        if ranged {
                            continue; // `=7`・`=8`: 反転 (`=1`) で直す
                        }
                    }
                }
            }
            let mut t = super::Tableau { std, basis: basis.to_vec(), basis_pos: basis_pos.to_vec(), nb_status: nb_status.to_vec(), x };
            if true_dual_feasible {
                // 残ったのが固定列(または緩めた許容誤差以下)の不整合だけなら、
                // `x_B` を LU から作り直した値をそのまま返す(主単体法への引き継ぎ相当)。
                // フィルタなしのチェックでも問題が無ければ `x` をそのまま返す。
                let any_bad_unfiltered = (0..n_total).any(|j| match nb_status[j] {
                    None => false,
                    Some(NbStatus::Lower) => true_d[j] < -TOL,
                    Some(NbStatus::Upper) => true_d[j] > TOL,
                    Some(NbStatus::Zero) => true_d[j].abs() > TOL,
                });
                if any_bad_unfiltered {
                    t.recompute_basics(&lu);
                    if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
                        eprintln!("DEBUG_EXT: polish handoff skipped (only fixed-column/sub-tolerance dual infeasibilities)");
                        for j in (0..n_total).filter(|&j| match nb_status[j] {
                            None => false,
                            Some(NbStatus::Lower) => true_d[j] < -TOL,
                            Some(NbStatus::Upper) => true_d[j] > TOL,
                            Some(NbStatus::Zero) => true_d[j].abs() > TOL,
                        }) {
                            eprintln!("DEBUG_EXT:   skipped j={j} (n_total {n_total}, rows {m}) {:?} d={:.3e} lb={:e} ub={:e} mag={:.3e}", nb_status[j], true_d[j], std.lb[j], std.ub[j], d_mag[j]);
                        }
                    }
                    let bp = std::mem::take(&mut t.basis_pos);
                    let x = t.x[0..t.n_structural()].to_vec();
                    record_duals_owned(std, &bp, lu, Some(polish_y));
                    return Some(SimplexResult { status: Status::Optimal, x: Some(x) });
                }
                let bp = std::mem::take(&mut t.basis_pos);
                record_duals_owned(std, &bp, lu, Some(polish_y));
                return Some(SimplexResult { status: Status::Optimal, x: Some(t.x) });
            }
            // S5 (`ENOMOTO_HANDOFF_FLIP=1`、既定オフ): 真のコストでの双対実行不能列が
            // すべて反対側の境界が有限な列なら、それらを反対側へフリップすると基底は真のコストで
            // 双対実行可能になる(代わりに主実行不能になる)。それはこの双対ループが直せるので、
            // 真の被約費用でループを続行する。1 回限りで、2 回目の失敗や反転不能な列
            // (自由列・片側列)がある場合は下の主単体法への引き継ぎへ進む。
            if handoff_flip && !flip_restarted {
                // 反転する列と、反転では直せない列があったか。
                let mut flips: Vec<usize> = Vec::new();
                let mut unflippable = false;
                for j in 0..n_total {
                    if !is_dual_bad(j) {
                        continue;
                    }
                    match nb_status[j] {
                        Some(NbStatus::Lower) if std.ub[j].is_finite() => flips.push(j),
                        Some(NbStatus::Upper) if std.lb[j].is_finite() => flips.push(j),
                        _ => unflippable = true,
                    }
                }
                if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
                    eprintln!("DEBUG_EXT: polish flip candidates={} unflippable={unflippable} at polish_iter={iter_idx}", flips.len());
                }
                if (!unflippable || handoff_flip_mode >= 2) && !flips.is_empty() {
                    for &j in &flips {
                        nb_status[j] = Some(match nb_status[j] {
                            Some(NbStatus::Lower) => NbStatus::Upper,
                            _ => NbStatus::Lower,
                        });
                    }
                    d.copy_from_slice(&true_d);
                    pivot_log.clear();
                    pivot_flips.clear();
                    lu.solve_into(&compute_rhs_plain(std, nb_status), &mut lu_scratch, &mut x_b);
                    noise_feasible.fill(false);
                    infeasible_rows.rebuild(m, |i| row_infeasible_plain(std, basis, &x_b, &noise_feasible, i, tol_floor));
                    stall_count = 0;
                    flip_restarted = true;
                    continue;
                }
            }
            // 摂動が真の双対実行不能性を隠していた: 基底は主実行可能だが真のコストでは
            // 双対実行可能でない。ここからは主単体法の不変条件が必要なので、
            // `super::run_phase2_incremental` の phase 2 をそのまま再利用する(cleanup 後の非基底列は
            // すべて有限側にあるので特別扱いは不要)。`expand`/`se` は新規状態から始める。
            if handoff_rounds >= HANDOFF_MAX_ROUNDS {
                if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
                    eprintln!("DEBUG_EXT: polish handoff limit ({HANDOFF_MAX_ROUNDS}) reached; still dual infeasible -> NotSolved");
                }
                return None;
            }
            let mut stall = super::PrimalStallState::new();
            // 作業 #5 M3: 主単体法が基底を変えるので巻き戻しの記録を捨てる。
            pivot_log.clear();
            pivot_flips.clear();
            if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
                eprintln!("DEBUG_EXT: polish DUAL->PRIMAL cleanup handoff at polish_iter={iter_idx}");
            }
            // ここでの特異基底は `None`(`NotSolved`)として伝播する。
            let handoff_t0 = std::time::Instant::now();
            let handoff_iters0 = super::prof_phases::RUN_PHASE_ITERS.load(std::sync::atomic::Ordering::Relaxed);
            // `x_B`/`d` を差分更新する主単体法のループで解く
            // 主単体法のピボットでも DSE 重みを更新する (以前は主ループの出口の重みをそのまま引き継いでいた)
            let status = {
                // `ENOMOTO_T_DUAL_TOL_NOISE`: 引き継ぎの主単体法の入る列の許容も同じ雑音の許容で下から抑える (引き継ぎの間だけ)
                let prev = super::PRIMAL_PRICE_TOL_NOISE.with(|c| c.replace(noise_tol));
                let r = super::run_phase2_incremental(std, &mut t, &mut lu, &mut stall, dse.as_deref_mut());
                super::PRIMAL_PRICE_TOL_NOISE.with(|c| c.set(prev));
                r
            };
            if profile_phases_polish {
                eprintln!("PROF_HANDOFF run_phase={:.3}ms ok={}", handoff_t0.elapsed().as_secs_f64() * 1e3, status.is_some());
            }
            handoff_count(handoff_t0.elapsed().as_secs_f64(), super::prof_phases::RUN_PHASE_ITERS.load(std::sync::atomic::Ordering::Relaxed).wrapping_sub(handoff_iters0) as u64);
            let status = status?;
            if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
                let n_bad = (0..n_total).filter(|&j| is_dual_bad(j)).count();
                let handoff_iters = super::prof_phases::RUN_PHASE_ITERS.load(std::sync::atomic::Ordering::Relaxed) - handoff_iters0;
                eprintln!("DEBUG_EXT: primal_handoff_us={} dual_infeasible_cols={n_bad} primal_handoff_iters={handoff_iters}", handoff_t0.elapsed().as_micros());
            }
            // cont1 策1・策2: 主単体法は EXPAND で出る変数を上下限から外れた値のまま非基底にし、
            // 比率テストの行き過ぎが `|alpha|` 倍に増幅されると (cont1 では 6.6e-3) その値のまま
            // "optimal" を返していた。最終基底そのものは正しいので、非基底を `nb_status` の境界値に
            // 戻し (`compute_rhs_plain` は非基底を境界値として読む)、新しい LU で `x_B` を作り直して
            // この双対ループの先頭へ戻る。`x_B` が `PRIMAL_FEAS_TOL` (相対) で実行可能なら先頭の
            // 「実行不能行なし」の分岐が真の費用で双対実行可能性を確かめて返し、実行不能なら
            // 基底は真の費用で双対実行可能なので双対単体法 (真の被約費用) で直す。
            // 引き継ぎは `HANDOFF_MAX_ROUNDS` 回までで、それを超えて再び引き継ぎが要るなら
            // 実行不能・非最適な解を optimal と報告しないよう `NotSolved` (`None`) にする。
            // `ENOMOTO_HANDOFF_RAW_RETURN=1` で旧動作 (主単体法の `x` をそのまま返す、A/B 用)。
            if status == Status::Optimal && tunable!("ENOMOTO_HANDOFF_RAW_RETURN", 0u8, u8) == 0 {
                handoff_rounds += 1;
                basis.copy_from_slice(&t.basis);
                basis_pos.copy_from_slice(&t.basis_pos);
                nb_status.copy_from_slice(&t.nb_status);
                // 主単体法の LU (残差検査つきで保守されている) でまず `x_B` を作り直し、実行可能なら
                // そのまま先頭へ (通常はこちら。Netlib の引き継ぎ 13 問はすべて実行可能)。
                let rhs = compute_rhs_plain(std, nb_status);
                lu.solve_into(&rhs, &mut lu_scratch, &mut x_b);
                noise_feasible.fill(false);
                infeasible_rows.rebuild(m, |i| row_infeasible_plain(std, basis, &x_b, &noise_feasible, i, tol_floor));
                if !infeasible_rows.rows.is_empty() {
                    // 双対ループで直す: 新しい LU で `x_B` と真の費用の被約費用 `d` を作り直す。
                    lu = refactorize(std, basis_pos, Some(&lu))?;
                    lu.solve_into(&rhs, &mut lu_scratch, &mut x_b);
                    infeasible_rows.rebuild(m, |i| row_infeasible_plain(std, basis, &x_b, &noise_feasible, i, tol_floor));
                    let c_b: Vec<f64> = basis.iter().map(|&bv| std.c[bv]).collect();
                    let mut y = vec![0.0f64; m];
                    lu.solve_transpose_into(&c_b, &mut lu_scratch, &mut y);
                    for j in 0..n_total {
                        let mut dj = std.c[j];
                        for &(i, v) in std.cols.col(j) {
                            dj -= v * y[i];
                        }
                        d[j] = dj;
                    }
                    kernel.reset_periodic();
                }
                stall_count = 0;
                if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
                    eprintln!("DEBUG_EXT: handoff round {handoff_rounds} snapped; infeasible rows after x_B recompute = {}", infeasible_rows.rows.len());
                }
                continue;
            }
            match status {
                Status::Unbounded => crate::phase_timing::mark("polish_unbounded"),
                Status::Infeasible => crate::phase_timing::mark("stage_b_infeasible"),
                _ => {}
            }
            if status == Status::Optimal {
                record_duals(std, &t.basis_pos);
            }
            return Some(SimplexResult {
                status: status.clone(),
                x: if status == Status::Optimal { Some(t.x[0..t.n_structural()].to_vec()) } else { None },
            });
        };

        // BTRAN: `rho = B^-T e_r`。この反復の FT 更新用に `e_tilde` も `kernel` に記録する。
        kernel.btran_row(&lu, r, &mut rho);
        kernel.btran_rows_into(&rho, &mut rho_rows);
        // 主ループと同じ、根の LP の最後の手 ([`RowNoise`])
        if row_noise {
            let e = row_value_noise(std, basis_pos, &rho, |j| match nb_status[j] {
                Some(NbStatus::Lower) => std.lb[j],
                Some(NbStatus::Upper) => std.ub[j],
                _ => 0.0,
            });
            if needed <= e {
                noise_feasible[basis[r]] = true;
                infeasible_rows.set(r, false);
                continue;
            }
        }

        // 行方向の疎 PRICE: `rho` の非ゼロ行だけを走査して `a_p = rho^T A` を作る
        // (固定列は除外。基底列は除外しない)。`rho_sq` は作業 #5 の雑音判定用の `‖rho‖^2`(`|rho_i| > TOL` の行)。
        // `fine_row`: この行は候補が 1 本もなかったので、係数を 0 とみなす線を rho の大きさに合わせて作り直す (係数 2e9 の行のスラックの係数は
        // 5e-10 で、絶対の `TOL` では落ちる)
        let fine = fine_row == Some(r);
        let zero_tol = if fine { TOL * rho.iter().fold(0.0f64, |a, v| a.max(v.abs())).min(1.0) } else { TOL };
        let mut rho_sq = 0.0f64;
        for &i in &rho_rows {
            let rv = rho[i];
            if rv.abs() <= zero_tol && !price_drop.keep(std, i, rv) {
                continue;
            }
            rho_sq += rv * rv;
            for &(j, v) in std.rows.row(i) {
                if std.lb[j] == std.ub[j] {
                    continue;
                }
                if !touched[j] {
                    touched[j] = true;
                    touched_cols.push(j);
                }
                a_p[j] += rv * v;
            }
        }

        // 作業 #5 M1/M1'(polish 版): 行が数値的に従属に近い(`‖rho‖ > NOISE_MIN_SQRT_W`)ときだけ、逸脱が雑音水準なら
        // 行を雑音として外し、比率テストでは `|alpha_j| <= C eps ‖rho‖ ‖a_j‖∞` の候補を外す(`noise_thr`)。
        let mut noise_thr = if polish_noise_c > 0.0 && rho_sq > polish_noise_min_w { polish_noise_c * f64::EPSILON * rho_sq.sqrt() } else { 0.0 };
        if noise_thr > 0.0 && polish_col_inf_norm.is_empty() {
            polish_col_inf_norm.extend((0..n_total).map(|j| std.cols.col(j).iter().fold(0.0f64, |a, &(_, v)| a.max(v.abs()))));
        }
        // 雑音判定で外した候補があり、残りが空なら判定なしで作り直す(polish は行を外せないので、従来どおり
        // 極小ピボットを使う。特異になれば巻き戻す)。
        loop {
        let mut noise_removed = 0usize;
        // chuzc1: 比率テストの候補(Eligible 集合)を作る。
        candidates.clear();
        // Eligible に含まれる `Zero` 列(最小添字)。
        let mut zero_pick: Option<Cand> = None;
        for &j in &touched_cols {
            let Some(status) = nb_status[j] else { continue };
            let alpha_j = a_p[j];
            if alpha_j.abs() <= zero_tol {
                continue;
            }
            if noise_thr > 0.0 && alpha_j.abs() <= noise_thr * polish_col_inf_norm[j] {
                noise_removed += 1;
                continue;
            }
            if !polish_bans.is_empty() && polish_bans.contains(&(r, j)) {
                continue;
            }
            let sigma = nb_sigma(status, d_dir as f64, alpha_j);
            let hat_alpha = sigma * alpha_j;
            if (d_dir as f64) * hat_alpha >= 0.0 {
                continue;
            }
            if status == NbStatus::Zero {
                // 主フェーズと同じ規則(論文 3.1 節 (iii)・注意 3.1): Eligible 内の `Zero` 列には
                // 比 0 で直接ピボットし、BFRT は行わない。
                let c = Cand { j, hat_alpha, ratio: 0.0 };
                if zero_pick.map_or(true, |z| j < z.j) {
                    zero_pick = Some(c);
                }
                continue;
            }
            let hat_c = (sigma * d[j]).max(0.0);
            candidates.push(Cand { j, hat_alpha, ratio: stable_tie_snap(hat_c / hat_alpha.abs()) });
        }
        if let Some(zc) = zero_pick {
            candidates.clear();
            candidates.push(zc);
        }
        if candidates.is_empty() && noise_removed > 0 {
            noise_thr = 0.0;
            continue;
        }
        break;
        }
        if candidates.is_empty() {
            for &j in &touched_cols {
                a_p[j] = 0.0;
                touched[j] = false;
            }
            touched_cols.clear();
            // Eligible が空: 行 `r` の逸脱がその行の丸め誤差程度(RHS の大きさで尺度付け)なら
            // noise_feasible として以後除外し、そうでなければ真に実行不能と結論する。
            // 右辺は行の単位、`needed` は基底変数の単位なので、係数の大きい行 (2e9 x) では 1 単位の境界破りも右辺の 1e-9 倍に入る。
            // 1e-6 を越える逸脱は、行の値の丸めの見積もり ([`row_value_noise`]) の内のときだけ雑音とみなす
            // (`ENOMOTO_T_POLISH_NOISE_UNIT`、0 で従来。scripts/mip_fuzz_wideint.py の種 2009592: 境界 [6, 6] の列が 5)
            let in_rhs = needed <= tunable!("ENOMOTO_T_PRIMAL_FEAS_TOL", PRIMAL_FEAS_TOL, f64) * std.b[r].abs().max(1.0);
            let noise = in_rhs
                && (needed <= 1e-6 || tunable!("ENOMOTO_T_POLISH_NOISE_UNIT", 1u8, u8) == 0 || {
                    let nb = |j: usize| match nb_status[j] {
                        Some(NbStatus::Lower) => std.lb[j],
                        Some(NbStatus::Upper) => std.ub[j],
                        _ => 0.0,
                    };
                    needed <= row_value_noise(std, basis_pos, &rho, nb)
                });
            if noise {
                noise_feasible[basis[r]] = true;
                infeasible_rows.set(r, false);
                continue;
            }
            if in_rhs && !fine {
                fine_row = Some(r);
                continue;
            }
            polish_infeas_check!(r, needed);
            // `ENOMOTO_MIP_PRUNECHK`: 検算のため、仕上げで出た実行不能にも証明の射線を残す
            if super::prunechk::mode() == 2 && WANT_DUALS.with(|w| w.get()) {
                LAST_RAY.with(|l| *l.borrow_mut() = Some(rho.to_vec()));
            }
            crate::phase_timing::mark("stage_b_infeasible");
            xprof("main_inf");
            return Some(SimplexResult { status: Status::Infeasible, x: None });
        }
        // `bland_mode` かどうかにかかわらず `(ratio, j)` の昇順に並べる(BFRT の歩進は
        // 比の昇順を前提とする。`j` が同値時の決定的なタイブレークになる)。
        candidates.sort_by(|a, b| a.ratio.total_cmp(&b.ratio).then_with(|| a.j.cmp(&b.j)));

        // BFRT パス 1: 累積フリップ容量 `cum` が必要量 `needed` に達する最初の候補
        // `k_star` を求める。`needed`(LU 経由)と `cum`(容量の和)は別経路の丸めを含むので、
        // 絶対 `TOL` ではなく相対許容誤差 `reach_tol` で比較する。
        let reach_tol = TOL.max(LEX_REL_TOL * needed.abs());
        let mut cum = 0.0f64;
        let mut k_star: Option<usize> = None;
        for (idx, cand) in candidates.iter().enumerate() {
            let width = width_plain(std, cand.j);
            if !width.is_finite() {
                k_star = Some(idx);
                break;
            }
            let new_cum = cum + width * cand.hat_alpha.abs();
            if new_cum >= needed - reach_tol {
                k_star = Some(idx);
                break;
            }
            cum = new_cum;
        }
        // 全候補をフリップしても足りない: 実行不能。
        let Some(k_star) = k_star else {
            for &j in &touched_cols {
                a_p[j] = 0.0;
                touched[j] = false;
            }
            touched_cols.clear();
            polish_infeas_check!(r, needed);
            // `ENOMOTO_MIP_PRUNECHK`: 検算のため、仕上げで出た実行不能にも証明の射線を残す
            if super::prunechk::mode() == 2 && WANT_DUALS.with(|w| w.get()) {
                LAST_RAY.with(|l| *l.borrow_mut() = Some(rho.to_vec()));
            }
            crate::phase_timing::mark("stage_b_infeasible");
            xprof("main_inf");
            return Some(SimplexResult { status: Status::Infeasible, x: None });
        };

        // Harris 型パス 2: `k_star` から後ろ向きに、比が平坦な窓の中で |ピボット| が
        // 最大の候補を選んでそれでピボットする。
        let mut best_idx = k_star;
        {
            let min_ratio = candidates[k_star].ratio - tunable!("ENOMOTO_T_HARRIS_RATIO_TOL", HARRIS_RATIO_TOL, f64);
            let mut window_start = k_star;
            while window_start > 0 && candidates[window_start - 1].ratio >= min_ratio {
                window_start -= 1;
            }
            let mut best_abs = candidates[k_star].hat_alpha.abs();
            for (idx, cand) in candidates.iter().enumerate().take(k_star + 1).skip(window_start) {
                let abs_a = cand.hat_alpha.abs();
                if abs_a > best_abs {
                    best_abs = abs_a;
                    best_idx = idx;
                }
            }
        }

        // BFRT 結合フリップ: 反転する全候補の境界変化量を 1 本の疎右辺にまとめて
        // 1 回の FTRAN で `x_B` に反映する。反転前の `nb_status` を読むので、
        // 下の反転確定ループより前に実行する。
        for cand in &candidates[..best_idx] {
            let old = nb_status[cand.j].unwrap();
            let width = width_plain(std, cand.j);
            debug_assert_ne!(old, NbStatus::Zero, "a `Zero` column is never flipped");
            let sigma = if old == NbStatus::Lower { 1.0 } else { -1.0 };
            let delta_x = width * sigma;
            for &(i, v) in std.cols.col(cand.j) {
                if !combined_touched_flag[i] {
                    combined_touched_flag[i] = true;
                    combined_touched.push(i);
                }
                combined[i] += v * delta_x;
            }
        }
        if !combined_touched.is_empty() {
            if lu.should_use_dense_solve_tracked(combined_touched.len(), &density_bfrt) {
                let result_nnz = lu.solve_into(&combined, &mut lu_scratch, &mut combined_alpha);
                density_bfrt.record(result_nnz, m);
            } else {
                sparse_buf.clear();
                sparse_buf.extend(combined_touched.iter().map(|&i| (i, combined[i])));
                let result_nnz = lu.solve_sparse_into(&sparse_buf, &mut sparse_scratch, &mut gp_scratch, &mut combined_alpha);
                density_bfrt.record(result_nnz, m);
            }
            // FTRAN のフィルインで入力パターン外にも非ゼロが出るので `0..m` を走査する。
            for i in 0..m {
                if combined_alpha[i] != 0.0 {
                    x_b[i] -= combined_alpha[i];
                    infeasible_rows.set(i, row_infeasible_plain(std, basis, &x_b, &noise_feasible, i, tol_floor));
                }
            }
            for &i in &combined_touched {
                combined[i] = 0.0;
                combined_touched_flag[i] = false;
            }
            combined_touched.clear();
        }
        // 反転を `nb_status` に確定する。
        for cand in &candidates[..best_idx] {
            let old = nb_status[cand.j].unwrap();
            nb_status[cand.j] = Some(match old {
                NbStatus::Lower => NbStatus::Upper,
                NbStatus::Upper => NbStatus::Lower,
                NbStatus::Zero => unreachable!("a `Zero` column is never flipped"),
            });
            pivot_flips.push(cand.j);
        }

        // 入る列 `q`、その被約費用 `dj_q`、PRICE によるピボット要素 `alpha_q`。
        let q = candidates[best_idx].j;
        let dj_q = d[q];
        let alpha_q = a_p[q];

        // FTRAN: `alpha_full = B^{-1}A_q`(密/疎を切り替え)。FT 更新用に `a_tilde` も `kernel` に記録する。
        kernel.ftran_col(&lu, std.cols.col(q), &mut alpha_full);
        kernel.ftran_rows_into(&alpha_full, &mut alpha_rows);

        // updateVerify: PRICE の値 `alpha_q` と FTRAN の値 `alpha_full[r]` を照合し、
        // 不一致なら再分解・再同期してこの反復をやり直す。
        if !update_verify_disabled && super::basis_kernel::pivot_values_disagree(&lu, alpha_q, alpha_full[r]) {
            super::price_drop_note(1, 1);
            let drop_caused = drop_watch.on && super::price_drop_caused(std, &lu, q, &rho, alpha_full[r]);
            lu = polish_refactor!();
            lu.solve_into(&compute_rhs_plain(std, nb_status), &mut lu_scratch, &mut x_b);
            infeasible_rows.rebuild(m, |i| row_infeasible_plain(std, basis, &x_b, &noise_feasible, i, tol_floor));
            if drop_watch.on {
                let nb = |j: usize| match nb_status[j] {
                    Some(NbStatus::Lower) => std.lb[j],
                    Some(NbStatus::Upper) => std.ub[j],
                    _ => 0.0,
                };
                let obj = basis.iter().zip(&x_b).map(|(&v, x)| active_cost[v] * x).sum::<f64>() + (0..n_total).filter(|&j| active_cost[j] != 0.0).map(|j| active_cost[j] * nb(j)).sum::<f64>();
                if drop_watch.discard((0.0, obj), infeasible_rows.rows.len(), drop_caused) {
                    price_drop.turn_on(m);
                }
            }
            for &j in &touched_cols {
                a_p[j] = 0.0;
                touched[j] = false;
            }
            touched_cols.clear();
            continue;
        }

        // 入る列による `x_B` の増分更新(`theta` は `q` の移動量)。
        let old_status_q = nb_status[q].unwrap();
        let nb_val_q = match old_status_q {
            NbStatus::Lower => std.lb[q],
            NbStatus::Upper => std.ub[q],
            NbStatus::Zero => 0.0,
        };
        let target = if d_dir > 0 { std.lb[basis[r]] } else { std.ub[basis[r]] };
        let theta = (x_b[r] - target) / alpha_q;
        for &i in &alpha_rows {
            let a = alpha_full[i];
            if a != 0.0 {
                x_b[i] -= a * theta;
                infeasible_rows.set(i, row_infeasible_plain(std, basis, &x_b, &noise_feasible, i, tol_floor));
            }
        }
        x_b[r] = nb_val_q + theta;

        // 停滞検出: 目的関数への寄与 `theta * dj_q` がほぼ 0 のピボットを数える。
        let contribution = theta * dj_q;
        if contribution.abs() < STALL_PROGRESS_EPS {
            stall_count += 1;
            if stall_count > stall_limit {
                bland_mode = true;
            }
        } else {
            stall_count = 0;
        }

        // DSE 重みの更新 (ピボット前の基底。`rho = B^-T e_r` と `alpha_full = B^-1 A_q` はこの反復の値、`tau = B^-1 rho` を 1 回解く)
        if let Some(dse) = dse.as_deref_mut() {
            lu.solve_into(&rho, &mut lu_scratch, &mut dse_tau);
            dse.update_after_pivot(r, &alpha_full, &dse_tau, &rho);
        }
        // 基底交換: `basis[r]` が離基して境界に、`q` が入基する。
        fine_row = None;
        let leaving_var = basis[r];
        nb_status[leaving_var] = Some(if d_dir > 0 { NbStatus::Lower } else { NbStatus::Upper });
        basis_pos[leaving_var] = None;
        basis[r] = q;
        basis_pos[q] = Some(r);
        nb_status[q] = None;
        pivot_log.push(PivotRec { r, q, leaving: leaving_var, old_status_q, flips_end: pivot_flips.len() });
        // 行 `r` の基底変数が替わったので、新しい変数で実行可能性を判定し直す。
        infeasible_rows.set(r, row_infeasible_plain(std, basis, &x_b, &noise_feasible, r, tol_floor));

        // 双対値の増分更新: `d[j] -= theta_d * a_p[j]`。
        let theta_d = dj_q / alpha_q;
        for &j in &touched_cols {
            d[j] -= theta_d * a_p[j];
        }
        for &j in &touched_cols {
            a_p[j] = 0.0;
            touched[j] = false;
        }
        touched_cols.clear();

        // Forrest-Tomlin 増分更新と再分解トリガ (2)(4)(5)(3) (`kernel`、主単体法と同じ部品)。
        let due = kernel.update_and_check(&mut lu, r);
        let mut need_refactor = due.is_due();
        if profile_phases_polish && due == super::basis_kernel::RefactorDue::Clock {
            polish_clock_refactors += 1;
        }
        // 周期検査の時点では、`RESIDUAL_CHECK_MULTIPLIER` 回に 1 回、fill で再分解しないときに残差も測る。
        if due.is_periodic() {
            since_residual_check += 1;
            if !need_refactor && since_residual_check >= RESIDUAL_CHECK_MULTIPLIER {
                since_residual_check = 0;
                let fresh_rhs = compute_rhs_plain(std, nb_status);
                need_refactor = residual_norm(std, basis_pos, &x_b, &fresh_rhs) > FT_RESIDUAL_TOL;
            }
        }
        if need_refactor {
            if profile_phases_polish {
                polish_refactors += 1;
            }
            lu = polish_refactor!();
            lu.solve_into(&compute_rhs_plain(std, nb_status), &mut lu_scratch, &mut x_b);
            infeasible_rows.rebuild(m, |i| row_infeasible_plain(std, basis, &x_b, &noise_feasible, i, tol_floor));
        }
    }
    if profile_phases_polish {
        eprintln!("PROF_PHASES_EXT_POLISH refactor_count={polish_refactors} (clock={polish_clock_refactors})");
    }

    None
}

/// `key(i)` が非ゼロである行 `i < m` を昇順に `out` へ書き出し、その個数を返す。
/// `key(i)` は判定対象の値の `x.to_bits() << 1`(複数ベクトルをまとめるときは OR)で、
/// `±0.0` のときだけゼロになるため、`!= 0.0` 走査が訪れる行と完全に一致する。
/// まず [`COMPACT_ROWS_BLOCK`] 行ずつ分岐なしの OR でまとめて判定し、非ゼロを含む
/// ブロックだけを 1 行ずつ分岐なしで詰める(疎なベクトルで分岐予測が効く)。
#[inline(always)]
fn compact_rows(m: usize, out: &mut [u32], key: impl Fn(usize) -> u64) -> usize {
    let mut k = 0usize;
    let mut i0 = 0usize;
    while i0 + COMPACT_ROWS_BLOCK <= m {
        let mut any = 0u64;
        for i in i0..i0 + COMPACT_ROWS_BLOCK {
            any |= key(i);
        }
        if any != 0 {
            for i in i0..i0 + COMPACT_ROWS_BLOCK {
                out[k] = i as u32;
                k += (key(i) != 0) as usize;
            }
        }
        i0 += COMPACT_ROWS_BLOCK;
    }
    for i in i0..m {
        out[k] = i as u32;
        k += (key(i) != 0) as usize;
    }
    k
}

/// 読み出し用のソフトウェアプリフェッチ (x86_64 のみ。他のアーキテクチャでは何もしない)。
/// 値には影響しない。列添字でランダムに引く大きな配列 (`a_p`・`d` など) の読みを先に出すのに使う。
#[inline(always)]
fn prefetch_read<T>(p: *const T) {
    #[cfg(target_arch = "x86_64")]
    // SAFETY: `_mm_prefetch` はアドレスを読まない (無効なアドレスでも例外にならない) ヒント命令。
    unsafe {
        std::arch::x86_64::_mm_prefetch::<{ std::arch::x86_64::_MM_HINT_T0 }>(p as *const i8)
    }
    #[cfg(not(target_arch = "x86_64"))]
    let _ = p;
}


/// 試作 `ENOMOTO_SIMPLEX_STABLE_TIE` (既定では使わない、analysis/luxroot_20261124): 比率テストの同点の決め方を分解の違いに依らなくする。
/// 比を相対 [`LEX_REL_TOL`] の格子に丸めて (仮数の上位 `ceil(-log2 LEX_REL_TOL)` ビットを残す最近接の丸め)、[`HARRIS_RATIO_TOL`] 未満の
/// 比は 0 にそろえて、丸めの誤差だけ違う比を同じ値にし、同点は `(ratio, j)` の順の `j` (列の番号) で決める。延ばした分解と一からの分解では FTRAN・BTRAN の丸めが違い、
/// 数学的に同じ比 (退化した集合分割で多い) の大小が入れ替わって入る列が変わる (nw04 の根のカットの最初の LP の 1 反復目)
pub(crate) fn stable_tie_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_SIMPLEX_STABLE_TIE").is_some_and(|v| v != "0"))
}

/// [`stable_tie_on`] のときだけ `v` を相対 [`LEX_REL_TOL`] の格子に丸める (それ以外は `v` のまま)。
#[inline(always)]
fn stable_tie_snap(v: f64) -> f64 {
    if !stable_tie_on() || !v.is_finite() || v == 0.0 {
        return v;
    }
    // 退化した候補の比 (被約費用が丸めの雑音、nw04 で 1e-12〜1e-11) は分解ごとに違う雑音なので、Harris のパス 2 の窓
    // ([`HARRIS_RATIO_TOL`]、比をこの幅で同じとみなす) より小さい比は 0 にそろえ、同点を列の番号で決める
    if v.abs() < HARRIS_RATIO_TOL {
        return 0.0;
    }
    static DROP: std::sync::OnceLock<u32> = std::sync::OnceLock::new();
    let drop = *DROP.get_or_init(|| 52 - ((-LEX_REL_TOL.log2()).ceil() as u32).min(52));
    if drop == 0 {
        return v;
    }
    let b = v.to_bits();
    f64::from_bits((b + (1u64 << (drop - 1))) & !((1u64 << drop) - 1))
}

/// chuzc1 の候補フィルタ: 触れた列 `tc` から、比率テストの 3 条件 (非基底、`|alpha_j| > TOL`、符号) を満たすものを `tc` の順に
/// `cand_scratch` へ書き、個数を返す。`d` は増分維持している被約費用。`PREFETCH` なら `dist` 個先の列を先読みする。
///
/// 1 段目で残す列の番号だけを分岐なしで集め、2 段目で残った列 (触れた列の半分以下) だけ被約費用を読んで比を割り算する。
#[inline(never)]
fn chuzc1_filter<const PREFETCH: bool>(tc: &[usize], a_p: &[f64], nb_status: &[Option<NbStatus>], d: &[f64], cand_scratch: &mut [Cand], d_dir_f: f64, dist: usize) -> usize {
    let cand = &mut cand_scratch[..tc.len()];
    let mut k = 0usize;
    for (i, &j) in tc.iter().enumerate() {
        if PREFETCH {
            if let Some(&jn) = tc.get(i + dist) {
                prefetch_read(a_p.as_ptr().wrapping_add(jn));
                prefetch_read(nb_status.as_ptr().wrapping_add(jn));
                prefetch_read(d.as_ptr().wrapping_add(jn));
            }
        }
        let alpha_j = a_p[j];
        let t = d_dir_f * alpha_j;
        // 符号の条件 `!(d_dir * hat_alpha >= 0)` (`Zero` 列は `nb_sigma` がいつも満たす向きを選ぶ)。NaN は残す
        let sign = match nb_status[j] {
            Some(NbStatus::Lower) => !(t >= 0.0),
            Some(NbStatus::Upper) => !(-t >= 0.0),
            Some(NbStatus::Zero) => true,
            None => false,
        };
        cand[k].j = j;
        k += (sign & !(alpha_j.abs() <= TOL)) as usize;
    }
    let snap = stable_tie_on();
    for c in &mut cand[..k] {
        let j = c.j;
        let alpha_j = a_p[j];
        // `Zero` 列の `hat_c` は 0 (不変条件により被約費用が 0 なので比も 0)
        let (sigma, c_mask) = match nb_status[j] {
            Some(NbStatus::Upper) => (-1.0, 1.0),
            Some(NbStatus::Zero) => (nb_sigma(NbStatus::Zero, d_dir_f, alpha_j), 0.0),
            _ => (1.0, 1.0),
        };
        c.hat_alpha = sigma * alpha_j;
        let ratio = (sigma * d[j]).max(0.0) * c_mask / c.hat_alpha.abs();
        c.ratio = if snap { stable_tie_snap(ratio) } else { ratio };
    }
    k
}

/// 列数の多い問題用 (`prefetch_on`): 先読み付きの `d` 更新と `a_p`・`touched` の消去
/// (主ループの `BIG` 経路と同じ演算)。
#[inline(never)]
fn dual_update_prefetch(tc: &[usize], d: &mut [f64], a_p: &mut [f64], touched: &mut [bool], theta_d: f64, dist: usize) {
    for idx in 0..tc.len() {
        if let Some(&jn) = tc.get(idx + dist) {
            prefetch_read(d.as_ptr().wrapping_add(jn));
            prefetch_read(a_p.as_ptr().wrapping_add(jn));
        }
        let j = tc[idx];
        d[j] -= theta_d * a_p[j];
        a_p[j] = AP_EMPTY;
        touched[j] = false;
    }
}

/// 列数の多い問題用 (`prefetch_on`): `dist` 要素先の列の `a_p`・`touched` を先読みしながら行う
#[cfg(test)]
mod price_dense_tests {
    use super::*;

    /// 密結果モードの `a_p` のビットと触れた列の集合が、初到達を見る形と同じで、並びが列番号の昇順か (打ち消しの 0 を含む)
    #[test]
    fn dense_result_matches_first_touch() {
        let mut s = 12345u64;
        let mut rnd = |n: u64| {
            s = s.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (s >> 33) % n
        };
        for _ in 0..300 {
            let n = 1 + rnd(40) as usize;
            let rows: Vec<(f64, Vec<u32>, Vec<f64>)> = (0..1 + rnd(12))
                .map(|_| {
                    let cols: Vec<u32> = (0..n as u32).filter(|_| rnd(3) == 0).collect();
                    let vals = cols.iter().map(|_| [1.0, -1.0, 2.0, -0.5, 0.1][rnd(5) as usize]).collect();
                    ([1.0, -1.0, 0.5, 0.3][rnd(4) as usize], cols, vals)
                })
                .collect();
            let (mut a, mut touched, mut list) = (vec![AP_EMPTY; n], vec![false; n], Vec::new());
            let (mut b, mut list_d) = (vec![AP_EMPTY; n], vec![7usize]);
            for (rv, cols, vals) in &rows {
                price_row_prefetch(&mut a, &mut touched, &mut list, cols, vals, *rv, 4);
                price_row_dense(&mut b, cols, vals, *rv);
            }
            price_dense_collect(&b, &mut list_d);
            list.sort_unstable();
            assert_eq!(list, list_d);
            assert!(a.iter().zip(&b).all(|(x, y)| x.to_bits() == y.to_bits()), "{a:?} {b:?}");
        }
    }
}

/// 行方向 PRICE の 1 行分 (主ループの通常経路と同じ演算・同じ `touched_cols` の順)。
#[inline(never)]
fn price_row_prefetch(a_p: &mut [f64], touched: &mut [bool], touched_cols: &mut Vec<usize>, cols: &[u32], vals: &[f64], rv: f64, dist: usize) {
    let n = cols.len();
    for e in 0..n {
        if e + dist < n {
            let jn = cols[e + dist] as usize;
            prefetch_read(a_p.as_ptr().wrapping_add(jn));
            prefetch_read(touched.as_ptr().wrapping_add(jn));
        }
        let j = cols[e] as usize;
        if !touched[j] {
            touched[j] = true;
            touched_cols.push(j);
        }
        a_p[j] += rv * vals[e];
    }
}

/// square41 報告の策3 (PRICE の密結果モード) の 1 行分: 初到達の判定をせず `a_p` に加算だけ行う。
/// `a_p` の空の値は [`AP_EMPTY`]。
#[inline(never)]
fn price_row_dense(a_p: &mut [f64], cols: &[u32], vals: &[f64], rv: f64) {
    debug_assert!(cols.iter().all(|&j| (j as usize) < a_p.len()));
    for (&j, &v) in cols.iter().zip(vals) {
        // SAFETY: `cols` は [`PriceMat`] の列番号で、作るときの `n_total` 未満。`a_p` の長さは `n_total` で、
        // 使い回す行列は [`PriceMat::fits`] で列数が同じことを確かめてある
        unsafe { *a_p.get_unchecked_mut(j as usize) += rv * v };
    }
}

/// 触れていない列の `a_p` の値。求解の間いつもこの値を「空」とし、消すときもこれに戻す。
///
/// `-0.0 + x` は `+0.0 + x` とビットまで同じ (`x != 0`) で、足し込みがちょうど打ち消し合った列は `+0.0` になるので、密結果モードでは
/// `-0.0` のまま残った列だけが触れていない列とわかる。要素ごとの初到達の判定・0 の判定も、反復ごとの初期化も要らない。
const AP_EMPTY: f64 = -0.0;

/// PRICE の密結果モードの終わり: 触れた列を列番号の昇順で `touched_cols` に積む ([`AP_EMPTY`])。
#[inline(never)]
fn price_dense_collect(a_p: &[f64], touched_cols: &mut Vec<usize>) {
    touched_cols.resize(a_p.len(), 0);
    let mut k = 0usize;
    for (j, v) in a_p.iter().enumerate() {
        touched_cols[k] = j;
        k += (v.to_bits() != AP_EMPTY.to_bits()) as usize;
    }
    touched_cols.truncate(k);
}

/// 2 つの同長ベクトルの内積 `Σ a_i b_i`(先頭から順に加算)。
fn dot(a: &[f64], b: &[f64]) -> f64 {
    a.iter().zip(b.iter()).map(|(&x, &y)| x * y).sum()
}

/// 傾き・切片二段解法の単体テスト(手作りの小さな `StdForm` で各経路を検証する)。
#[cfg(test)]
mod tests {
    use super::*;
    use crate::sparse::{CscMat, CsrMat};
    use std::sync::atomic::Ordering::Relaxed;

    /// 各行がスラック項を含んだ疎行リストから `StdForm` を直接組み立てる
    /// (presolve を経由せず、[`solve_slope_intercept_dual`] 単体を検証するため)。
    fn std_form(rows: &[Vec<(usize, f64)>], b: Vec<f64>, c: Vec<f64>, lb: Vec<f64>, ub: Vec<f64>) -> StdForm {
        let n_total = lb.len();
        let n_rows = rows.len();
        assert_eq!(c.len(), n_total);
        assert_eq!(ub.len(), n_total);
        let cols = CscMat::from_rows(rows, n_total);
        StdForm { n_total, n_rows, c, rows: CsrMat::from_rows(rows, n_total).into(), cols: cols.into(), b, lb, ub, b_tol: Vec::new(), tags: None, off: Default::default() }
    }

    /// 絶対誤差 `1e-6` 以内で等しいか(テスト用の近似比較)。
    fn approx(a: f64, b: f64) -> bool {
        (a - b).abs() < 1e-6
    }

    /// 自由列 x0 が等式行 1 本だけで有限最適値に達すること(`hat_lower`/`hat_upper` が
    /// 同じ列で両方 M 追跡される場合)を確認する。
    #[test]
    fn genuinely_free_column_reaches_a_finite_optimum_via_one_equality_row() {
        // x0 は自由、x1 ∈ [0,10]、x0 + x1 + s = 5、s ∈ [0,0]。min -x0(= max x0)。
        // x0 = 5 - x1 ∈ [-5, 5] なので最適は x0 = 5, x1 = 0。
        let std = std_form(&[vec![(0, 1.0), (1, 1.0), (2, 1.0)]], vec![5.0], vec![-1.0, 0.0, 0.0], vec![f64::NEG_INFINITY, 0.0, 0.0], vec![f64::INFINITY, 10.0, 0.0]);
        let res = solve_slope_intercept_dual(&std, &crate::types::LpOptions::default()).expect("should reach a mathematical answer, not the None fallback sentinel");
        assert_eq!(res.status, Status::Optimal);
        let x = res.x.unwrap();
        assert!(approx(x[0], 5.0), "x={x:?}");
        assert!(approx(x[1], 0.0), "x={x:?}");
    }

    /// 不等式行にしか現れない 2 本の自由列(presolve::freevar が消せない残余ケース)で、
    /// cleanup の場合 (A) が片方を状態 `Z`(値 0)に置いて最適解を返すことを確認する。
    #[test]
    fn two_free_columns_tied_only_through_opposing_inequality_rows_park_one_at_zero() {
        // x0 - x1 + s0 = 3(s0 >= 0)、-x0 + x1 + s1 = 3(s1 >= 0)、min x0 - x1。
        // 差 x0 - x1 は -3 に固定されるが個々の値は非有界(最適面は直線)なので、
        // どちらかは実の境界を持たないまま非基底に残る。主ループが片方を解決し、
        // 残った方は cleanup の主比率テストで何にも塞がれず、場合 (A) で
        // 状態 `Z`(値 0、論文の注意 6.7)に置かれる。
        let rows = vec![vec![(0, 1.0), (1, -1.0), (2, 1.0)], vec![(0, -1.0), (1, 1.0), (3, 1.0)]];
        let std = std_form(&rows, vec![3.0, 3.0], vec![1.0, -1.0, 0.0, 0.0], vec![f64::NEG_INFINITY, f64::NEG_INFINITY, 0.0, 0.0], vec![f64::INFINITY, f64::INFINITY, f64::INFINITY, f64::INFINITY]);
        let res = solve_slope_intercept_dual(&std, &crate::types::LpOptions::default()).expect("cleanup case (A) parks the free survivor at Zero instead of bailing");
        assert_eq!(res.status, Status::Optimal);
        let x = res.x.unwrap();
        assert!(approx(x[0] - x[1], -3.0), "x={x:?}");
        assert!(approx(x[0], 0.0) || approx(x[1], 0.0), "one free column is parked at Zero: x={x:?}");
    }

    /// コスト 0 の自由列が crash で `Zero` に置かれ、BFRT なしで最初に入基することを確認する。
    #[test]
    fn zero_cost_free_column_starts_at_zero_and_enters_first() {
        // x0 は自由・コスト 0(論文の式 (4) により crash は -M ではなく `Zero` に置く)、
        // x1 ∈ [0,10] コスト 1、x0 + x1 + s = 5、s ∈ [0,0]。初期の全スラック基底では
        // s = 5 が上限超過。Eligible には x0(Zero、比 0)と x1(比 1)があり、
        // `Zero` 規則(論文 3.1 節 (iii)・注意 3.1)で x0 が BFRT なしに入基して x0 = 5, x1 = 0 で最適。
        // M 側に置かれる列は無いので cleanup は何もしない。
        let std = std_form(&[vec![(0, 1.0), (1, 1.0), (2, 1.0)]], vec![5.0], vec![0.0, 1.0, 0.0], vec![f64::NEG_INFINITY, 0.0, 0.0], vec![f64::INFINITY, 10.0, 0.0]);
        assert_eq!(crash(&std, &super::super::perturb_costs(&std), 2)[0], Some(NbStatus::Zero));
        let before = CLEANUP_PIVOTS.load(Relaxed);
        let res = solve_slope_intercept_dual(&std, &crate::types::LpOptions::default()).expect("should reach a mathematical answer, not the None fallback sentinel");
        assert_eq!(res.status, Status::Optimal);
        let x = res.x.unwrap();
        assert!(approx(x[0], 5.0) && approx(x[1], 0.0), "x={x:?}");
        assert_eq!(CLEANUP_PIVOTS.load(Relaxed), before);
    }

    /// 片側非有界列が最初の反復で直接入基し、cleanup を必要としないことを確認する。
    #[test]
    fn direct_pivot_resolves_unbounded_column_into_the_basis() {
        // x0 ∈ [0, +inf)、x1 ∈ [0,10]、x0 + x1 + s = 5、s ∈ [0,0]。min -x0。
        // 最適は x0=5, x1=0。x0 が最初の反復で直接 `q` に選ばれ、傾きちょうど 0 で
        // 着地するので cleanup は発火しない(`CLEANUP_PIVOTS` 不変)。
        let std = std_form(&[vec![(0, 1.0), (1, 1.0), (2, 1.0)]], vec![5.0], vec![-1.0, 0.0, 0.0], vec![0.0, 0.0, 0.0], vec![f64::INFINITY, 10.0, 0.0]);
        let before = CLEANUP_PIVOTS.load(Relaxed);
        let res = solve_slope_intercept_dual(&std, &crate::types::LpOptions::default()).expect("should reach a mathematical answer, not the None fallback sentinel");
        assert_eq!(res.status, Status::Optimal);
        let x = res.x.unwrap();
        assert!(approx(x[0], 5.0), "x={x:?}");
        assert!(approx(x[1], 0.0), "x={x:?}");
        assert_eq!(CLEANUP_PIVOTS.load(Relaxed), before, "this example shouldn't need any cleanup pivot");
    }

    /// 行が無い (`m == 0`) 問題で、コストが有限側を向く列は有限境界で最適になる。
    #[test]
    fn m_zero_bounded_direction_is_optimal_at_its_finite_bound() {
        // 行なし。x0 ∈ [0, +inf)、コストは有限の下限側を好む(`m == 0` 近道の有界分岐)。
        let std = std_form(&[], vec![], vec![1.0], vec![0.0], vec![f64::INFINITY]);
        let res = solve_slope_intercept_dual(&std, &crate::types::LpOptions::default()).expect("should reach a mathematical answer, not the None fallback sentinel");
        assert_eq!(res.status, Status::Optimal);
        assert!(approx(res.x.unwrap()[0], 0.0));
    }

    /// 行が無い問題で、コストが無限側を向く列は非有界と報告される。
    #[test]
    fn m_zero_unbounded_direction_reports_unbounded() {
        // 行なし。x0 ∈ [0, +inf)、コストは無限側を好む(`m == 0` 近道の非有界分岐)。
        let std = std_form(&[], vec![], vec![-1.0], vec![0.0], vec![f64::INFINITY]);
        let res = solve_slope_intercept_dual(&std, &crate::types::LpOptions::default()).expect("should reach a mathematical answer, not the None fallback sentinel");
        assert_eq!(res.status, Status::Unbounded);
    }

    /// 非有界列の有無にかかわらず、実行不能な行は `Infeasible` と報告される。
    #[test]
    fn infeasible_row_is_reported_regardless_of_an_unbounded_column() {
        // x0 ∈ [0,+inf)、x1 ∈ [0,5]、x0 + x1 + s = -1、s ∈ [0,0]。
        // x0, x1 >= 0 の和が負になることはないので実行不能。
        let std = std_form(&[vec![(0, 1.0), (1, 1.0), (2, 1.0)]], vec![-1.0], vec![0.0, 0.0, 0.0], vec![0.0, 0.0, 0.0], vec![f64::INFINITY, 5.0, 0.0]);
        let res = solve_slope_intercept_dual(&std, &crate::types::LpOptions::default()).expect("should reach a mathematical answer, not the None fallback sentinel");
        assert_eq!(res.status, Status::Infeasible);
    }

    /// どの行にも現れないコスト 0 の片側非有界列が、ピボットなしで有限側に置かれることを確認する。
    #[test]
    fn orphaned_unbounded_column_with_zero_cost_is_cleaned_up_without_a_pivot() {
        // x0 ∈ (-inf, 0](有限側 ub が 0 になるようシフト済み)、どの行にも現れず
        // コスト 0。crash は Lower(人工的な -M 側)に置き、主ループは触れないため、
        // cleanup の「B^{-1}A_j が恒等的に 0」分岐に到達し、実際の基底交換なしに
        // 真の有限側 (ub = 0) に置かれる。x1 ∈ [0,10] の自明な行で m >= 1 を保ち、
        // `m == 0` 近道ではなく主ループ→cleanup の経路を通す。
        let std = std_form(&[vec![(1, 1.0), (2, 1.0)]], vec![3.0], vec![0.0, 0.0, 0.0], vec![f64::NEG_INFINITY, 0.0, 0.0], vec![0.0, 10.0, 0.0]);
        let before = CLEANUP_PIVOTS.load(Relaxed);
        let res = solve_slope_intercept_dual(&std, &crate::types::LpOptions::default()).expect("should reach a mathematical answer, not the None fallback sentinel");
        assert_eq!(res.status, Status::Optimal);
        let x = res.x.unwrap();
        assert!(approx(x[0], 0.0), "x={x:?}");
        assert!(approx(x[1], 3.0), "x={x:?}");
        assert_eq!(CLEANUP_PIVOTS.load(Relaxed), before, "the identically-zero branch never performs an actual pivot swap");
    }

    /// cleanup の主比率テストが塞ぐ行でピボットし(論文の補題 6.6 の場合 (B))、
    /// 主実行可能性を保つことを確認する。
    #[test]
    fn cleanup_ratio_test_pivots_on_the_blocking_row_and_stays_primal_feasible() {
        // 手作りの終了状態(全コスト 0、よって z1 = 0):x0 ∈ [0,+inf) は +M 側で非基底、
        // x1 ∈ [0,+inf)、x2 ∈ [0,10] が基底。
        //   -x0 + x1      + s0 = -3  ->  x1 = M - 3
        //    x0 - x1 + x2 + s1 =  5  ->  x2 = 2
        // x0 を M から 0 へ動かすと x1 が速さ 1 で下がり、M - 3 < M で下限に当たる:
        // 場合 (B) で x0 が行 0 に入基(値 3)、x1 は 0 で離基、x2 は 2 のまま。
        // polish はすでに主実行可能な状態を受け取るはず。
        let rows = vec![vec![(0, -1.0), (1, 1.0), (3, 1.0)], vec![(0, 1.0), (1, -1.0), (2, 1.0), (4, 1.0)]];
        let std = std_form(&rows, vec![-3.0, 5.0], vec![0.0; 5], vec![0.0; 5], vec![f64::INFINITY, f64::INFINITY, 10.0, 0.0, 0.0]);
        let n_orig = 3;
        let mut basis = vec![1usize, 2];
        let mut basis_pos = vec![None, Some(0), Some(1), None, None];
        let mut nb_status = vec![Some(NbStatus::Upper), None, None, Some(NbStatus::Lower), Some(NbStatus::Lower)];
        let delta: Vec<MSide> = (0..5).map(|j| if j < n_orig { delta_of(&std, j) } else { MSide::None }).collect();
        let cache = ColCache::build(&std, n_orig);
        let lu = refactorize(&std, &basis_pos, None).unwrap();
        let before = CLEANUP_PIVOTS.load(Relaxed);
        let res = finish(&std, &mut basis, &mut basis_pos, &mut nb_status, &delta, &cache, n_orig, lu, None).unwrap();
        assert_eq!(res.status, Status::Optimal);
        let x = res.x.unwrap();
        assert!(approx(x[0], 3.0) && approx(x[1], 0.0) && approx(x[2], 2.0), "x={x:?}");
        assert_eq!(CLEANUP_PIVOTS.load(Relaxed), before + 1);
        assert_eq!(basis[0], 0, "x0 must enter at the blocking row");
        assert_eq!(nb_status[1], Some(NbStatus::Lower), "x1 leaves at the bound it reached");
    }

    /// BFRT が有界候補を複数フリップしてから非有界列で実ピボットすること
    /// (結合フリップの増分 `x_B(M)` 更新、`COMBINED_FLIP_COUNT`)を確認する。
    #[test]
    fn bfrt_flips_multiple_bounded_candidates_before_the_real_unbounded_pivot() {
        // x1 ∈ [0,1] コスト 1、x2 ∈ [0,1] コスト 2、x0 ∈ [0,+inf) コスト 100
        // (最後に並ぶよう最も高価にした実際の入基列)。x1 + x2 + x0 + s = 10、s ∈ [0,0]。
        // 全コスト非負なので crash は 3 列とも下限に置く。x1, x2 の幅 (各 1) は行の逸脱 (10)
        // に遠く及ばないので、比の昇順(安い順)に両方が上限へフリップされてから x0 が
        // 実ピボットになる。最適は x1=1, x2=1, x0=8。
        let std = std_form(
            &[vec![(0, 1.0), (1, 1.0), (2, 1.0), (3, 1.0)]],
            vec![10.0],
            vec![100.0, 1.0, 2.0, 0.0],
            vec![0.0, 0.0, 0.0, 0.0],
            vec![f64::INFINITY, 1.0, 1.0, 0.0],
        );
        let flips_before = COMBINED_FLIP_COUNT.load(Relaxed);
        let res = solve_slope_intercept_dual(&std, &crate::types::LpOptions::default()).expect("should reach a mathematical answer, not the None fallback sentinel");
        assert_eq!(res.status, Status::Optimal);
        let x = res.x.unwrap();
        assert!(approx(x[0], 8.0), "x={x:?}");
        assert!(approx(x[1], 1.0), "x={x:?}");
        assert!(approx(x[2], 1.0), "x={x:?}");
        assert!(
            COMBINED_FLIP_COUNT.load(Relaxed) - flips_before >= 2,
            "expected the BFRT walk to flip both x1 and x2 before reaching x0"
        );
    }

    /// 作業 #5 M2: 真の Farkas 行(`x0 + s0 = 5`、`x0 ∈ [0, 1]`、`s0 = 0`)は証明済みになり、
    /// 実行可能な右辺(`0.5`)では証明にならないことを確認する。
    #[test]
    fn infeasibility_certificate_accepts_a_farkas_row_and_rejects_a_feasible_one() {
        for (b, expect) in [(5.0, true), (0.5, false), (-3.0, true)] {
            let std = std_form(&[vec![(0, 1.0), (1, 1.0)]], vec![b], vec![1.0, 0.0], vec![0.0, 0.0], vec![1.0, 0.0]);
            // スラック s0 が位置 0 の基底、x0 は非基底(下限)。`rho = B^-T e_0 = [1]`。
            let basis_pos = vec![None, Some(0)];
            let nb_status = vec![Some(NbStatus::Lower), None];
            let got = infeasibility_certified(&std, &basis_pos, &nb_status, &[1.0], 0, |j| (std.lb[j], std.ub[j]));
            assert_eq!(got, expect, "b={b}");
        }
        // 非基底列の境界が無限なら(`x0 >= 0` のみ)`b = 5` は実行可能で、証明にならない。
        let std = std_form(&[vec![(0, 1.0), (1, 1.0)]], vec![5.0], vec![1.0, 0.0], vec![0.0, 0.0], vec![f64::INFINITY, 0.0]);
        assert!(!infeasibility_certified(&std, &[None, Some(0)], &[Some(NbStatus::Lower), None], &[1.0], 0, |j| (std.lb[j], std.ub[j])));
    }

    /// `ENOMOTO_T_PRICE_DROP=3` の見張り: 飛ばした行が原因で、進まない間が進んだ分より長く続いたときだけ発動する
    #[test]
    fn drop_watch_fires_only_on_caused_failures_without_progress() {
        let mk = || super::super::DropWatch { on: true, polish: false, start: crate::ticks::total_quiet(), iter0: 0.0, win: None, best_obj: (0.0, 0.0), best_inf: usize::MAX };
        // 1 回の反復 = 手間を足して捨てる
        let step = |w: &mut super::super::DropWatch, obj: f64, inf: usize, caused: bool| {
            w.iter();
            crate::ticks::add(crate::ticks::LP, 1000);
            w.discard((0.0, obj), inf, caused)
        };
        // 原因が飛ばした行で、進まない: 進まない間 (2・3 回目) の手間が、それまで (1 回目) の手間を上回った所で発動する
        let mut w = mk();
        assert!(!step(&mut w, 1.0, 5, true));
        assert!(!step(&mut w, 1.0, 5, true));
        assert!(step(&mut w, 1.0, 5, true));
        assert!(!w.on);
        // それまでに 10 回分進んでいれば、その分だけ長く待つ
        let mut w = mk();
        crate::ticks::add(crate::ticks::LP, 10_000);
        assert!((0..12).all(|_| !step(&mut w, 1.0, 5, true)));
        assert!(step(&mut w, 1.0, 5, true));
        // 原因が別なら発動しない
        let mut w = mk();
        assert!((0..50).all(|_| !step(&mut w, 1.0, 5, false)));
        // 目的値か実行不能の行の数が進んでいれば発動しない
        let mut w = mk();
        assert!((0..50).all(|k| !step(&mut w, k as f64, 5, true)));
        let mut w = mk();
        assert!((0..50).all(|k| !step(&mut w, 1.0, 100 - k, true)));
        // 受け入れた反復の手間が上回っている間は発動しない
        let mut w = mk();
        assert!(!step(&mut w, 1.0, 5, true));
        crate::ticks::add(crate::ticks::LP, 5000);
        assert!((0..3).all(|_| !step(&mut w, 1.0, 5, true)));
        assert!((0..5).any(|_| step(&mut w, 1.0, 5, true)));
    }

    /// 使い始めた後は、飛ばすと `alpha` が `TOL` を超えてずれる行 (係数が大きい行) だけを残し、その前は何も残さない
    #[test]
    fn price_drop_keeps_small_rho_only_on_rows_with_large_coefficients() {
        let inf = f64::INFINITY;
        let std = std_form(&[vec![(0, 1.0), (1, 4e5)], vec![(0, 1.0), (1, 0.5)]], vec![1.0, 1.0], vec![1.0, 1.0], vec![0.0; 2], vec![inf; 2]);
        let mut on = super::super::PriceDrop::new();
        assert!(!on.keep(&std, 0, 9e-10));
        on.turn_on(2);
        assert!(on.keep(&std, 0, 9e-10));
        assert!(!on.keep(&std, 0, 1e-15));
        assert!(!on.keep(&std, 1, 9e-10));
        assert!(!on.keep(&std, 0, 0.0));
    }

    /// 作業 #5 M1': 雑音水準 `thr ‖a_j‖∞` 以下の候補だけが外れ、順序が保たれることを確認する。
    #[test]
    fn noise_pivot_filter_drops_only_candidates_below_the_noise_level() {
        let rows = vec![vec![(0, 2.0), (1, 1.0), (2, 1.0), (3, 1.0)]];
        let std = std_form(&rows, vec![1.0], vec![0.0; 4], vec![0.0; 4], vec![1.0; 4]);
        let mut norms = Vec::new();
        let mut cands = vec![Cand { j: 0, hat_alpha: 1e-9, ratio: 0.0 }, Cand { j: 1, hat_alpha: -0.5, ratio: 1.0 }, Cand { j: 2, hat_alpha: 1.5e-3, ratio: 2.0 }];
        // 列 0 は ‖a_0‖∞ = 2 なので閾値 2e-3、列 2 は 1e-3。
        assert_eq!(filter_noise_pivots(&std, &mut norms, &mut cands, 1e-3, true), 2, "dry run only counts");
        assert_eq!(cands[0].j, 0, "dry run must not reorder");
        let k = filter_noise_pivots(&std, &mut norms, &mut cands, 1e-3, false);
        assert_eq!(k, 2);
        assert_eq!((cands[0].j, cands[1].j), (1, 2));
    }

    /// 作業 #5 M3: 記録したピボット 2 回とフリップ 1 回を `rollback_core` が戻せること(最後の 1 回を戻して
    /// 分解が得られればそこで止まる)を確認する。
    #[test]
    fn rollback_undoes_the_last_pivot_and_its_trailing_flips() {
        // 2 行: x0 + x1 + s0 = 1、x0 - x1 + s1 = 0(x ∈ [0, 1]、s ∈ [0, inf))。
        let rows = vec![vec![(0, 1.0), (1, 1.0), (2, 1.0)], vec![(0, 1.0), (1, -1.0), (3, 1.0)]];
        let std = std_form(&rows, vec![1.0, 0.0], vec![0.0; 4], vec![0.0; 4], vec![1.0, 1.0, f64::INFINITY, f64::INFINITY]);
        // 全スラック基底から: x0 が位置 0 に入り s0 が下限へ(記録 1)、x1 が位置 1 に入り s1 が下限へ(記録 2)、
        // その後(未確定の反復で)どの列もフリップしていないが、記録 1 の前に x1 を上限へフリップした扱いにする。
        let mut basis = vec![0usize, 1usize];
        let mut basis_pos = vec![Some(0), Some(1), None, None];
        let mut nb_status = vec![None, None, Some(NbStatus::Lower), Some(NbStatus::Lower)];
        let mut log = vec![
            PivotRec { r: 0, q: 0, leaving: 2, old_status_q: NbStatus::Lower, flips_end: 1 },
            PivotRec { r: 1, q: 1, leaving: 3, old_status_q: NbStatus::Upper, flips_end: 1 },
        ];
        let mut flips = vec![1usize];
        let prev = refactorize(&std, &basis_pos, None).expect("basis {x0, x1} is nonsingular");
        let mut undone = Vec::new();
        let (_lu, bans) = rollback_core(&std, &mut basis, &mut basis_pos, &mut nb_status, &mut log, &mut flips, &prev, &mut |rec, _| undone.push(rec.q)).expect("undoing one pivot gives a factorizable basis");
        assert_eq!(bans, vec![(1, 1)]);
        assert_eq!(undone, vec![1]);
        assert_eq!(basis, vec![0, 3]);
        assert_eq!(basis_pos, vec![Some(0), None, None, Some(1)]);
        assert_eq!(nb_status, vec![None, Some(NbStatus::Upper), Some(NbStatus::Lower), None]);
        assert_eq!(log.len(), 1, "only the last pivot is undone");
        assert_eq!(flips, vec![1], "flips before the undone pivot are kept");
    }

    /// 作業 #8 対処 3: 費用シフトは被約費用が双対実行可能側に摂動の大きさ未満しか離れていない非基底列だけを、
    /// 双対実行可能側へずらす(基底列・固定列・`Zero` 列と、すでに十分離れた列は変えない)。
    #[test]
    fn degenerate_cost_shift_moves_only_near_zero_nonbasic_duals_inward() {
        let rows = vec![vec![(0, 1.0), (1, 1.0), (2, 1.0), (3, 1.0), (4, 1.0), (5, 1.0)]];
        let inf = f64::INFINITY;
        let std = std_form(&rows, vec![1.0], vec![0.0; 6], vec![0.0, 0.0, 0.0, 2.0, -inf, 0.0], vec![1.0, 1.0, 1.0, 2.0, inf, inf]);
        let nb_status = vec![Some(NbStatus::Lower), Some(NbStatus::Upper), Some(NbStatus::Lower), Some(NbStatus::Lower), Some(NbStatus::Zero), None];
        let base = 1e-6;
        let mut cost = vec![0.0; 6];
        let mut d = vec![0.0, 0.0, 1.0, 0.0, 0.0, 0.0];
        let n = shift_degenerate_costs(&std, &nb_status, base, &mut cost, &mut d);
        assert_eq!(n, 2);
        assert!(d[0] >= base && d[0] < 2.0 * base + 1e-18 && cost[0] == d[0], "Lower column shifted up");
        assert!(d[1] <= -base && cost[1] == d[1], "Upper column shifted down");
        assert_eq!(&d[2..], &[1.0, 0.0, 0.0, 0.0], "far, fixed, Zero and basic columns are untouched");
        assert_eq!(&cost[2..], &[0.0; 4]);
    }

    /// 作業 #8 対処 6: `x_B[r]` と `rho^T rhs` のずれは内積の項の大きさ(1 以上)に対する比で測る。
    #[test]
    fn xb_row_mismatch_is_relative_to_the_dot_product_terms() {
        let rho = [2.0, 0.0, -1.0];
        let rhs = [3.0, 100.0, 1.0];
        assert_eq!(xb_row_mismatch(&rho, None, &rhs, 5.0), 0.0);
        assert!((xb_row_mismatch(&rho, None, &rhs, 5.7) - 0.1).abs() < 1e-12);
        assert!((xb_row_mismatch(&rho, Some(&[0, 2]), &rhs, 5.7) - 0.1).abs() < 1e-12);
        assert!((xb_row_mismatch(&[0.0, 0.0, 0.0], None, &rhs, 0.5) - 0.5).abs() < 1e-12);
    }
}


/// 診断 (道筋は変えない): 双対単体法の仕上げから主単体法への引き継ぎの回数・時間 (マイクロ秒)・反復と、試作
/// `ENOMOTO_T_DUAL_TOL_NOISE` で許容を緩めて最適とした回数・そのとき真の許容 `TOL` で双対実行不能だった列の数 (プロセス全体、全スレッドの和)。
/// [`handoff_report`] で 1 行に出す (MIP の終わりのログ、analysis/shiftreg_20261223)
static HANDOFF_STATS: [std::sync::atomic::AtomicU64; 8] = [const { std::sync::atomic::AtomicU64::new(0) }; 8];

fn handoff_count(secs: f64, iters: u64) {
    use std::sync::atomic::Ordering::Relaxed;
    HANDOFF_STATS[0].fetch_add(1, Relaxed);
    HANDOFF_STATS[1].fetch_add((secs * 1e6) as u64, Relaxed);
    HANDOFF_STATS[2].fetch_add(iters, Relaxed);
}

/// `gap`: 緩めた許容で受け入れた点の c·x と、本当の許容で双対実行不能な列の分を引いたラグランジュの下界の差の上限 (Σ |d_j| × 幅)。
/// 有限なら最大 (と相対 gap / max(1, |c·x|) の最大) を、無限 (上限のない列に掛かる) なら回数を数える
fn noise_accept_count(cols: u64, gap: f64, obj: f64, ok: bool) {
    use std::sync::atomic::Ordering::Relaxed;
    if ok {
        HANDOFF_STATS[3].fetch_add(1, Relaxed);
        HANDOFF_STATS[4].fetch_add(cols, Relaxed);
        HANDOFF_STATS[5].fetch_max(gap.max(0.0).to_bits(), Relaxed);
        HANDOFF_STATS[7].fetch_max((gap.max(0.0) / obj.abs().max(1.0)).to_bits(), Relaxed);
    } else if gap.is_finite() {
        HANDOFF_STATS[6].fetch_add(1, Relaxed);
    } else {
        HANDOFF_STATS[2 + 4].fetch_add(1 << 32, Relaxed);
    }
}

/// `ENOMOTO_T_DUAL_TOL_NOISE` (既定 16) の受け入れの確かめ: 主の点 `x` (A x = b の上) と乗数 `y` (被約費用 `d = c - A^T y`) について、
/// c·x と、乗数 (1 - θ) y からのラグランジュの下界 L = b·y' + Σ_j min_{l_j <= x_j <= u_j} d'_j x_j の差の上限
/// Σ_j (d'_j x_j - min d'_j x_j) + Σ_i |y'_i| |(A x - b)_i| (d' = (1 - θ) d + θ c、θ = 0, 1e-12, 1e-10, 1e-8, 1e-6 の最小)。
/// 無限の境界の向きに d' が掛かる列は、行 (A x = b) とほかの列の有限の上下限からの含意の上下限 (相対・絶対 1e-9 で外へ広げる) を使い、
/// それもなければその θ は無限。和には丸めの分 (項の数 + 2) ε Σ|項| を足す。真の LP の値は c·x − (返す値) 以上。
/// 返す値は (差の上限, それを与えた θ)
fn noise_accept_gap(std: &super::StdForm, x: &[f64], y: &[f64], d: &[f64]) -> (f64, f64) {
    let n = std.n_total;
    let m = std.n_rows;
    let eps = f64::EPSILON;
    // A x - b
    let mut res = vec![0.0f64; m];
    for i in 0..m {
        let mut a = -std.b[i];
        for &(j, v) in std.rows.row(i) {
            a += v * x[j];
        }
        res[i] = a;
    }
    // 列ごとの含意の上下限 (要る列だけ作る)
    let mut implied: Vec<Option<(f64, f64)>> = vec![None; n];
    let mut implied_of = |j: usize| -> (f64, f64) {
        *implied[j].get_or_insert_with(|| {
            let widen = |v: f64, up: bool| if up { v + 1e-9 * v.abs() + 1e-9 } else { v - 1e-9 * v.abs() - 1e-9 };
            let (mut lo, mut hi) = (f64::NEG_INFINITY, f64::INFINITY);
            for &(i, a) in std.cols.col(j) {
                if a == 0.0 {
                    continue;
                }
                let (mut omin, mut omax, mut sabs) = (0.0f64, 0.0f64, std.b[i].abs());
                for &(k, v) in std.rows.row(i) {
                    if k == j {
                        continue;
                    }
                    let (p, q) = if v > 0.0 { (v * std.lb[k], v * std.ub[k]) } else { (v * std.ub[k], v * std.lb[k]) };
                    omin += p;
                    omax += q;
                    sabs += p.abs().min(f64::MAX) + q.abs().min(f64::MAX);
                }
                let margin = 1e-9 * sabs + 1e-9;
                // a x_j = b_i - (ほかの列) ∈ [b_i - omax, b_i - omin]
                let (r1, r2) = ((std.b[i] - omax - margin) / a, (std.b[i] - omin + margin) / a);
                let (l1, u1) = if a > 0.0 { (r1, r2) } else { (r2, r1) };
                if l1.is_finite() {
                    lo = lo.max(widen(l1, false));
                }
                if u1.is_finite() {
                    hi = hi.min(widen(u1, true));
                }
            }
            (lo, hi)
        })
    };
    let ymax_res: f64 = (0..m).map(|i| y[i].abs() * res[i].abs()).sum();
    let mut best = (f64::INFINITY, 0.0f64);
    for th in [0.0, 1e-12, 1e-10, 1e-8, 1e-6] {
        let (mut gap, mut mag, mut terms) = (0.0f64, 0.0f64, 0usize);
        let mut finite = true;
        for j in 0..n {
            let dj = (1.0 - th) * d[j] + th * std.c[j];
            if dj == 0.0 {
                continue;
            }
            let (mut l, mut u) = (std.lb[j], std.ub[j]);
            if (dj > 0.0 && !l.is_finite()) || (dj < 0.0 && !u.is_finite()) {
                let (il, iu) = implied_of(j);
                if !l.is_finite() {
                    l = il;
                }
                if !u.is_finite() {
                    u = iu;
                }
            }
            let t = if dj > 0.0 { dj * (x[j] - l) } else { dj * (x[j] - u) };
            if !t.is_finite() {
                finite = false;
                break;
            }
            gap += t.max(0.0);
            mag += t.abs();
            terms += 1;
        }
        if !finite {
            continue;
        }
        let g = gap + (1.0 - th) * ymax_res + (terms as f64 + 2.0) * eps * mag;
        if g < best.0 {
            best = (g, th);
        }
    }
    best
}

/// [`HANDOFF_STATS`] の 1 行
pub(crate) fn handoff_report() -> String {
    use std::sync::atomic::Ordering::Relaxed;
    let v: Vec<u64> = HANDOFF_STATS.iter().map(|a| a.load(Relaxed)).collect();
    format!(
        "HANDOFF: primal handoffs {} ({:.3}s, {} iters); DUAL_TOL_NOISE: loosened acceptances {} (columns dual infeasible at TOL {}; objective gap bound max {:.3e}, relative max {:.3e}); fell back to the strict tol: gap over TOL max(1,|obj|) {}, gap infinite {}",
        v[0],
        v[1] as f64 * 1e-6,
        v[2],
        v[3],
        v[4],
        f64::from_bits(v[5]),
        f64::from_bits(v[7]),
        v[6] & 0xFFFF_FFFF,
        v[6] >> 32
    )
}


thread_local! {
    /// `ENOMOTO_T_DUAL_TOL_NOISE` (既定 16): このスレッドの直近の求解の仕上げが緩めた許容で受け入れたときの差の上限 ([`noise_accept_gap`])
    static POLISH_GAP: std::cell::Cell<f64> = const { std::cell::Cell::new(0.0) };
}

/// [`POLISH_GAP`] を読んで 0 に戻す
pub(crate) fn take_polish_gap() -> f64 {
    POLISH_GAP.with(|c| c.replace(0.0))
}
