//! 有界変数つき改訂単体法の共通基盤。
//!
//! `solver::solve_lp` の既定エンジン (MIP の各分枝限定ノードでも使用) で、
//! 実際の求解は傾き・切片二段解法 [`slope_intercept_dual::solve_slope_intercept_dual`] が行う。
//! 前処理後の問題が独立な連結成分に分かれる場合は成分ごとに解く
//! ([`solve_std_form_decomposed`])。このモジュールが持つのは次の共通部品:
//! 標準形 [`StdForm`] の構築と前処理との接続、基底状態 [`Tableau`]、
//! 傾き・切片二段解法の仕上げ段階から引き継がれる主単体法 [`run_phase2_incremental`]、
//! 双対最急辺 (DSE) の重み [`DseState`] など。傾き・切片二段解法が解を出せなかった場合は
//! [`Status::NotSolved`] を返す。
//!
//! ## 変数の上下限
//!
//! 構造変数の上下限は片側/両側とも無限でもよい。前処理で消せなかった無限の上下限は
//! そのまま `slope_intercept_dual` に渡され、そこで記号的 (M の係数) に扱われる。
//! [`Tableau`] と主単体法は、`slope_intercept_dual` が真の上下限内に収めた基底しか受け取らない。
//! スラック列 (各行に 1 本) は `<=`/`>=` 行では `[0, inf)` の片側無限なので、
//! 比率テスト/EXPAND は無限上限を扱う必要がある。
//!
//! ## 基底の表現
//!
//! Markowitz ピボットの疎 LU (`sparse_lu::LuFactors`) と Forrest-Tomlin 更新
//! (`sparse_lu::FtLu`、Huangfu & Hall ERGO-13-001 の定式化) で保持し、
//! 次のいずれかで再分解する:
//!
//!   1. [`FT_CHECK_INTERVAL`] 反復ごとに、真の基底残差 `‖A_B x_B - rhs‖` が
//!      [`FT_RESIDUAL_TOL`] を超えたとき
//!   2. 更新後のピボットが [`FT_MIN_PIVOT`] 未満のとき (`FtLu::try_update` 内で即時判定)
//!   3. (1) と同じ周期で、eta ファイルの fill (`FtLu::fill_count`) が
//!      [`FT_BUMP_LIMIT_FACTOR`] `* m` を超えたとき
//!   4. 更新回数が [`FT_MAX_UPDATES`] を超えたとき (無条件)
//!
//! ## 標準形
//!
//! 各制約行に専用のスラック列を付け、`M z = rhs`, `lo <= z <= hi`, `z = [x; s]` とする:
//!
//!   - `A x = b`  →  `A x + s = b`,  `s` は `[0, 0]` に固定
//!   - `G x <= h` →  `G x + s = h`,  `s` は `[0, inf)`
//!   - `G x >= h` は呼び出し側で `-G x <= -h` に正規化済みなので `<=` と同じ扱い
//!
//! これにより制約の向きによらず、各行のスラックを初期基底 (`B = I`) にできる。
//!
//! ## 主単体法: 2 段階法 + EXPAND 巡回回避 + 最急辺
//!
//! 第 1 段階は基底変数の上下限違反量の和を、毎反復作り直す合成目的関数
//! (`x_Bi` が下限未満なら `-1`、上限超過なら `+1`、実行可能なら `0`) で最小化し、
//! 違反している変数は「実行可能側へ戻る方向の上下限」だけでブロックされる
//! 修正比率テストを使う。第 2 段階は通常の有界変数主単体法。両段階とも
//! EXPAND 比率テスト (Gill, Murray, Saunders & Wright 1989) と主最急辺の
//! 入る変数選択 (Forrest & Goldfarb 1992) を共有する
//! ([`ExpandState`], [`SteepestEdgeState`])。
//!
//! ## 双対法
//!
//! 本体は `slope_intercept_dual` (DSE 価格付け・BFRT・被約費用の差分更新)。
//! 上の主単体法はその仕上げ段階の引き継ぎ先としてだけ使われる。
//!
//! ## 並列化の方針
//!
//! 前処理 (`crate::presolve`) は rayon で並列化する。単体法の反復内ループ
//! (chuzr、chuzc1 の候補走査、被約費用/DSE/最急辺の重み更新) は、rayon の
//! 呼び出しオーバーヘッドが本体の計算を上回るため逐次実行にしている。
//! 大幅に大きな問題を対象にする場合は再計測してから並列化すること。

use std::borrow::Cow;
use crate::presolve::{self, scaling};
use crate::sparse::{CscMat, CsrMat, csr_row_iter, sparse_axpy_dense, sparse_dot_dense};
use crate::types::{ConstraintRow, Objective, RowSense, Sense, Status, VariableData};
use crate::params::simplex::{COST_PERTURB_BASE, COST_PERTURB_BOXED_FRACTION, COST_PERTURB_ZERO_COST_SCALE, COST_PERTURB_FEW_BOXED_COST_CAP, COST_PERTURB_LARGE_COST, EXPAND_DELTA_0, EXPAND_DELTA_F, EXPAND_K, EXPAND_TAU, FT_MAX_UPDATES, FT_MIN_PIVOT, FT_RESIDUAL_TOL, MAX_ITERS_CEILING, MAX_ITERS_FLOOR, MAX_ITERS_SCALE, PARALLEL_COMPONENT_MIN_VARS, PRESOLVE_ROUNDS, PRIMAL_HARRIS_TOL, PRIMAL_STALL_LIMIT_MIN, PRIMAL_STALL_LIMIT_PER_ROW, PROPAGATION_PASSES, RACE_MIN_ROWS, RAYON_SIZE_THRESHOLD, XO_SERIAL_NNZ, XO_SPLIT_MIN_VARS, ROWSINGLETON_COLSINGLETON_INNER_ROUNDS, RUIZ_ITERS, STALL_PROGRESS_EPS, STEEPEST_EDGE_FLOOR, TOL, UPDATE_VERIFY_TOL};

/// 厳密な DSE の重み ([`DseState::from_basis`]) の行ごとの BTRAN を、期限で打ち切るかを返す関数 (32 行ごとに呼ぶ)。期限は単体法の打ち切り条件
/// ([`slope_intercept_dual::ext_control`] の時刻の上限) とスレッドの期限・取り消し ([`crate::cancel::is_cancelled`])。
/// 打ち切ったら残りの行は単位重み (続く反復の確認が同じ期限で求解を止める)。見なかった版では、行 5.5 万の
/// cryptanalysiskb128n5obj16 の 1 スレッドで、ダイビングの LP の作り直しの後の重みの計算が期限の後も数秒回り、時間の上限を
/// 0.5〜8.8 秒越えていた (analysis/hang_20261117/README.md)。期限を過ぎたときだけ道筋が変わる。
/// `ENOMOTO_DSE_NO_DEADLINE` で見ない (直す前と同じ、切り分け用)
fn dse_past_deadline_fn() -> impl Fn() -> bool {
    let on = env_str!("ENOMOTO_DSE_NO_DEADLINE").is_none();
    let dl = slope_intercept_dual::ext_control().and_then(|c| c.deadline);
    move || on && (dl.is_some_and(|d| std::time::Instant::now() >= d) || crate::cancel::is_cancelled())
}

/// Markowitz ピボットの疎 LU と Forrest-Tomlin 更新。このファイル内では
/// 厳密な DSE 重みの 1 行分 `||B^-T e_i||^2` を超疎の単位 BTRAN で求める ([`DseState::from_basis_sparse`]・
/// [`DseState::from_basis_stoppable`]・[`DseState::fill_missing`] が使う。`ENOMOTO_DSE_EXACT_SPARSE=0` なら呼ばない)。
/// 返り値は (ノルムの 2 乗, 結果の非零の数, 超疎の経路で終わったか)。
/// 呼ぶ側は前後で [`sparse_lu::FtLu::synth_tick`] を保存・復元する ([`DseTickGuard`])。
fn dse_exact_row_sparse(lu: &sparse_lu::FtLu, i: usize, out: &mut [f64], et: &mut [f64], work: &mut sparse_lu::UnitBtranWork) -> (f64, usize, bool) {
    // 行ごとに結果の密度が大きく違う (単位ベクトルの行による) ので、前の行の密度で超疎経路を止めない
    // (`ENOMOTO_T_DSE_EXACT_KEEP_DENSITY=1` で反復の中と同じく移動平均で判断する)
    if tunable!("ENOMOTO_T_DSE_EXACT_KEEP_DENSITY", 0u8, u8) == 0 {
        work.set_density(0.0);
    }
    lu.solve_transpose_unit_work_sparse(i, out, et, work, None);
    match work.nonzero_rows() {
        Some(rows) => (rows.iter().map(|&k| out[k] * out[k]).sum(), rows.len(), true),
        None => (out.iter().map(|&v| v * v).sum(), out.iter().filter(|&&v| v != 0.0).count(), false),
    }
}

/// 超疎の厳密な DSE 重みの計算の作業を LU の決定的演算量カウンタに残さない (手放すときに計算の前の値へ戻す。
/// `ENOMOTO_T_DSE_EXACT_TICKS=1` で残す)。密な従来の経路 (`ENOMOTO_DSE_EXACT_SPARSE=0`) では使わない (従来どおり数える)。
/// あわせて、決定的な手間の時計 ([`crate::ticks`]) には超疎の経路の長さ m の固定の分を数えない (`ENOMOTO_DSE_UNIT_TICK` の `d`、[`sparse_lu::UnitTickGuard`])。
struct DseTickGuard<'a>(&'a sparse_lu::FtLu, u64, #[allow(dead_code)] sparse_lu::UnitTickGuard);

impl<'a> DseTickGuard<'a> {
    fn new(lu: &'a sparse_lu::FtLu) -> Self {
        DseTickGuard(lu, lu.synth_tick(), sparse_lu::UnitTickGuard::new('d'))
    }
}

impl Drop for DseTickGuard<'_> {
    fn drop(&mut self) {
        if tunable!("ENOMOTO_T_DSE_EXACT_TICKS", 0u8, u8) == 0 {
            self.0.restore_synth_tick(self.1);
        }
    }
}

/// 診断: [`DseState::from_basis`] の [回数, 合計マイクロ秒, 行の数の合計, 疎な版と密な版の相対差の最大 (1e-9 単位、検査のときだけ),
/// 超疎の版の BTRAN の結果の非零の数の合計, 超疎の経路で終わった BTRAN の数, `fill_missing` の回数, 埋めた行の数]
pub(crate) static DSE_EXACT_STATS: [std::sync::atomic::AtomicU64; 8] = [const { std::sync::atomic::AtomicU64::new(0) }; 8];

thread_local! {
    /// 試作 `ENOMOTO_MIP_DSE_COST` ([`slope_intercept_dual::dse_cost_skip`]): このスレッドで直近に厳密な DSE 重みを作ったときの
    /// 1 行あたりの手間 ([`crate::ticks`] の単位。超疎の版 [`DseState::from_basis_sparse`] で測る)
    pub(crate) static DSE_INIT_TICKS_PER_ROW: std::cell::Cell<Option<f64>> = const { std::cell::Cell::new(None) };
}

/// `ENOMOTO_DSE_EXACT_SPARSE` (既定で使う、`=0` で従来の密な掃引): [`DseState::from_basis`] を超疎の単位 BTRAN で行う
/// (analysis/nodelp2_20261107.md。値は密な版と同じで、1 回の計算は 1.2〜2.8 倍速い)。
fn dse_exact_sparse() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_DSE_EXACT_SPARSE").map_or(true, |v| v != "0"))
}

/// ローカル変数名 `lu` (FtLu インスタンス) との衝突を避けるため `sparse_lu` の別名で参照する。
pub(crate) mod lu;
/// FTRAN/BTRAN の結果や eta 要素を 0 とみなす絶対値の閾値 (他モジュール向けの再公開)。
pub(crate) use lu::tiny_drop;
/// `lu` モジュールの別名 (ローカル変数 `lu` との衝突回避)。
use self::lu as sparse_lu;

/// `ENOMOTO_T_PRICE_DROP` (既定 `3` = 使う、`0` で前の形。2026-12-24 に既定化。analysis/lpstall_20261223): 行方向の PRICE は `|rho_i| <= TOL` の行を係数の大きさを
/// 見ずに飛ばすので、係数が 1e6 台の行では `alpha_j` に `TOL * 1e6 = 1e-3` の誤差が入り、FTRAN の値との照合に落ち続けることがある。
/// 飛ばした行が原因の照合落ちで進まなくなった求解 ([`DropWatch`]) だけ、その残りは、飛ばす量の上界 `|rho_i| max_j |a_ij|` が `TOL` を超える行を
/// 飛ばさない (係数が 1 以下の行は前と同じ)。
struct PriceDrop {
    /// 見張りが発動した後か ([`PriceDrop::turn_on`])。偽なら前と同じく全部飛ばす
    on: bool,
    /// 行ごとの係数の絶対値の最大 (使うときに求める。負 = まだ)。1 回の求解の間だけの値で、`std` はその間変わらないので、カットの追加や
    /// 行の移動・スケールの掛け直しをまたいで古い値が残ることはない (`ENOMOTO_DEBUG_PRICE_DROP_CHECK` で毎回求め直して照合する)。
    row_max: Vec<f64>,
    /// 診断: 印がなければ飛ばしていた行を残した回 ([`PRICE_DROP_DIAG`] へ `Drop` で足す)。
    kept: u64,
}

/// 診断 (道筋は変えない): [軸の照合に落ちて捨てた回 (双対の本体), 同じく仕上げ, 双対の本体の求解のうち 1 回以上捨てたもの, `PriceDrop` で残した行の延べ数,
/// 行の最大係数の照合の回]。`ENOMOTO_MIP_LOG` の `PRICEDROP:` の行に出す。
pub(crate) static PRICE_DROP_DIAG: [std::sync::atomic::AtomicU64; 5] = [const { std::sync::atomic::AtomicU64::new(0) }; 5];

fn price_drop_note(k: usize, v: u64) {
    PRICE_DROP_DIAG[k].fetch_add(v, std::sync::atomic::Ordering::Relaxed);
}

/// `ENOMOTO_T_PRICE_DROP` の見張りの数え (`PRICEDROP fired:` の行): [発動した求解 (双対の本体), 同じく仕上げ, 飛ばした行が原因と確かめた照合落ち (本体), 同じく仕上げ]。
pub(crate) static DROP_WATCH_DIAG: [std::sync::atomic::AtomicU64; 4] = [const { std::sync::atomic::AtomicU64::new(0) }; 4];

/// `ENOMOTO_T_PRICE_DROP=3` の見張り (analysis/lpstall_20261223 の 10 節): 飛ばした行が原因の照合落ちで進まなくなった求解だけ、残りで [`PriceDrop`] を使う。
/// 回数の決め打ちはせず、手間 ([`crate::ticks`]、決定的) で決める: 基底から計算し直した目的値の最良も実行不能の行の数の最小も更新しないまま、
/// 最後の更新から、原因を確かめた ([`price_drop_caused`]) 照合落ちで捨てた手間 (PRICE・FTRAN・分解し直し・再同期) が、受け入れた反復の手間を上回り、
/// かつ最後の更新からの手間が、求解の始めから最後の更新までの手間も上回ったら使い始める (進んだ分より長く足踏みするまでは待つ)。
/// 発動しない求解の道筋は切と同じ。
struct DropWatch {
    /// 見張っているか (`=3` で、まだ発動していない)。偽なら時計も読まない
    on: bool,
    polish: bool,
    /// 求解の始めの手間
    start: f64,
    /// この反復の始めの手間
    iter0: f64,
    /// 最後に進んだ所の [手間の時計, その後に捨てた手間, そのうち飛ばした行が原因の分] (`None` = まだ捨てていない)
    win: Option<[f64; 3]>,
    /// 目的値の最良 (`M` の傾き, 定数項)
    best_obj: (f64, f64),
    /// 実行不能の行の数の最小
    best_inf: usize,
}

impl DropWatch {
    fn new(polish: bool) -> Self {
        let on = tunable!("ENOMOTO_T_PRICE_DROP", 3.0, f64) == 3.0;
        DropWatch { on, polish, start: if on { crate::ticks::total_quiet() } else { 0.0 }, iter0: 0.0, win: None, best_obj: (0.0, 0.0), best_inf: usize::MAX }
    }

    /// 反復の始め。
    #[inline]
    fn iter(&mut self) {
        if self.on {
            self.iter0 = crate::ticks::total_quiet();
        }
    }

    /// 軸を捨てて再同期した後に呼ぶ。`obj` は今の基底解の目的値 (`M` の傾き, 定数項)、`inf` は実行不能の行の数、`caused` は飛ばした行が原因か。
    /// 真なら使い始める。
    fn discard(&mut self, obj: (f64, f64), inf: usize, caused: bool) -> bool {
        let now = crate::ticks::total_quiet();
        let cost = now - self.iter0;
        if caused {
            DROP_WATCH_DIAG[2 + self.polish as usize].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
        }
        let better = |a: f64, b: f64| a > b + TOL * b.abs().max(1.0);
        let up = self.win.is_none() || better(obj.0, self.best_obj.0) || (!better(self.best_obj.0, obj.0) && better(obj.1, self.best_obj.1));
        if up {
            self.best_obj = obj;
        }
        if up || inf < self.best_inf {
            self.best_inf = self.best_inf.min(inf);
            self.win = Some([now, 0.0, 0.0]);
            return false;
        }
        let Some([t0, bad, bad_caused]) = &mut self.win else { return false };
        *bad += cost;
        if !caused {
            return false;
        }
        *bad_caused += cost;
        if *bad_caused > now - *t0 - *bad && now - *t0 > *t0 - self.start {
            DROP_WATCH_DIAG[self.polish as usize].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
            self.on = false;
            return true;
        }
        false
    }
}

/// 照合落ちの原因が、PRICE で飛ばした行 (`|rho_i| <= TOL`) か: 入る列の軸の値を飛ばさずに計算し直すと、FTRAN の値との照合に通るか
/// (列の非零の数だけの手間)。
fn price_drop_caused(std: &StdForm, lu: &sparse_lu::FtLu, q: usize, rho: &[f64], ftran: f64) -> bool {
    let exact: f64 = std.cols.col(q).iter().map(|&(i, v)| v * rho[i]).sum();
    !basis_kernel::pivot_grossly_inconsistent(exact, ftran) && !basis_kernel::pivot_values_disagree(lu, exact, ftran)
}

impl Drop for PriceDrop {
    fn drop(&mut self) {
        if self.kept > 0 {
            price_drop_note(3, self.kept);
        }
    }
}

impl PriceDrop {
    /// 始めは切 (何も確保しない)。
    fn new() -> Self {
        PriceDrop { on: false, row_max: Vec::new(), kept: 0 }
    }

    /// この `m` 行の求解の残りで使う。
    fn turn_on(&mut self, m: usize) {
        self.on = true;
        self.row_max = vec![-1.0; m];
    }

    /// `|rho_i| <= TOL` の行 `i` を、それでも PRICE に入れるか。
    #[inline]
    fn keep(&mut self, std: &StdForm, i: usize, rv: f64) -> bool {
        if !self.on || rv == 0.0 {
            return false;
        }
        let row_max = || std.rows.row(i).iter().map(|e| e.1.abs()).fold(0.0, f64::max);
        if self.row_max[i] < 0.0 {
            self.row_max[i] = row_max();
        } else if env_str!("ENOMOTO_DEBUG_PRICE_DROP_CHECK").is_some() {
            assert!(self.row_max[i] == row_max(), "PriceDrop: 行 {i} の最大係数が古い ({} と {})", self.row_max[i], row_max());
            price_drop_note(4, 1);
        }
        let keep = rv.abs() * self.row_max[i] > TOL;
        self.kept += keep as u64;
        keep
    }
}

/// 基底の求解の心臓部 (FTRAN・BTRAN・FT 更新・再分解の判定)。主単体法と双対単体法で共有する。
mod basis_kernel;
/// 傾き・切片二段解法 (実際の LP 求解本体)。
pub(crate) mod slope_intercept_dual;
/// 内点法 + クロスオーバー (Liu & Lu 2024) による求解 (`RootSolver::IpmCrossover`)。
mod crossover;
/// 試作 `ENOMOTO_XO_INTFIRST` の整数列の印を置く ([`crossover::set_xo_int_hint`])
pub(crate) use crossover::set_xo_int_hint;
/// 傾き・切片双対二段解法と内点法 + クロスオーバーの同時実行 (`RootSolver::Auto`)。
pub(crate) mod race;
mod sifting;
mod dualize;
pub(crate) mod lpcheck;
/// 主単体法 (試作 `ENOMOTO_LP_PRIMAL`・`ENOMOTO_MIP_PRIMAL_DEL`)
pub(crate) mod primal;
/// 分枝限定法から二段解法を使うためのラッパー (前処理なしの標準形を保持し、warm start で解く)。
pub(crate) mod mip_lp;
pub(crate) mod prunechk;
/// 試作 `ENOMOTO_LP_FOLD`・`ENOMOTO_MIP_FOLD`: 色の細分化による次元削減 (DRCR・R-DRCR)。
pub(crate) mod lp_fold;
/// 診断用 (`ENOMOTO_MIP_NB_DIAG`): `set_basis` の置き場所と `nb_hint` の食い違いを数える。
pub(crate) mod nb_diag;
#[cfg(test)]
mod lp_bug_debug;
/// 根のカットのループで書き出した LP を解き直す診断テスト (`ENOMOTO_MIP_DEBUG_DUMP_CUT_LP`)。
#[cfg(test)]
mod cut_lp_debug;

/// 単体法の各メインループの反復上限を問題サイズから決める。
///
/// `MAX_ITERS_SCALE * (m + n_total)` を [`MAX_ITERS_FLOOR`]..[`MAX_ITERS_CEILING`] に収めた値。
/// 有限停止の保証は Bland 規則 (`bland_mode`) が担い、これは 1 回の求解の実時間を
/// 抑えるための上限にすぎないので、必要反復数に対して十分な余裕を持たせてある。
fn max_iters_for(m: usize, n_total: usize) -> usize {
    (MAX_ITERS_SCALE * (m + n_total)).clamp(MAX_ITERS_FLOOR, MAX_ITERS_CEILING)
}

/// ピボット要素の整合性検査 (HiGHS `HEkkDualRow::updateVerify` 相当)。
///
/// `alpha_row` は PRICE で得た行方向の値 (`a_p[q]`)、`alpha_col` は FTRAN で得た
/// 列方向の値 (`alpha_buf[p]`) で、同じピボットの 2 通りの計算値でなければならない。
/// 両者の相対差が [`UPDATE_VERIFY_TOL`] 以下なら `true` (このピボットで続行)、
/// そうでなければ `false` (コミット前に再分解すべき)。ピボットの選び方には影響せず、
/// 再分解のタイミングだけを変える。`slope_intercept_dual` からも呼ばれる。
#[inline]
pub(super) fn pivot_values_agree(alpha_row: f64, alpha_col: f64) -> bool {
    let scale = alpha_row.abs().max(alpha_col.abs()).max(tunable!("ENOMOTO_T_FT_MIN_PIVOT", FT_MIN_PIVOT, f64));
    let rel = (alpha_row - alpha_col).abs() / scale;
    rel <= UPDATE_VERIFY_TOL
}

/// EXPAND 巡回回避の作業許容誤差とリセット周期の状態。
/// 1 回の `solve_lp` 中、第 1 段階と第 2 段階をまたいで引き継がれる。
struct ExpandState {
    /// 現在の作業実行可能性許容誤差 `delta` (毎反復 `EXPAND_TAU` ずつ増える)。
    delta: f64,
    /// 直近のリセットからの反復数 (`EXPAND_K` に達したらリセット)。
    iters_since_reset: usize,
}

impl ExpandState {
    /// `delta = EXPAND_DELTA_0` から始まる新しい状態を作る。
    fn new() -> Self {
        ExpandState { delta: EXPAND_DELTA_0, iters_since_reset: 0 }
    }
}

/// 主単体法の停滞検出と Bland 規則 (1977) への切り替え状態。
///
/// 目的関数への寄与 (`theta * dj`) が [`STALL_PROGRESS_EPS`] 未満のピボットが
/// `stall_limit` 回を超えて連続したら `bland_mode` を立て、以後その求解の終わりまで
/// Bland 規則 (最小添字) で入る/出る変数を選ぶ。第 1/第 2 段階をまたいで引き継ぐ。
struct PrimalStallState {
    /// 進展のないピボットの連続回数。
    stall_count: usize,
    /// Bland 規則モードに入ったか (一度立つと戻らない)。
    bland_mode: bool,
}

impl PrimalStallState {
    /// カウンタ 0・Bland モード無効の初期状態を作る。
    fn new() -> Self {
        PrimalStallState { stall_count: 0, bland_mode: false }
    }
}

/// 主単体法の最急辺 (steepest edge) 重み (Forrest & Goldfarb 1992)。
///
/// 非基底列 `j` について `gamma[j] = ||B^-1 A_j||^2`。入る変数は Dantzig の
/// `max |d_j|` ではなく `max d_j^2 / gamma_j` で選ぶ。更新式は
/// `B_new^-1 = E^-1 B^-1` への Sherman-Morrison から導出したもので、
/// テスト `steepest_edge_weights_match_brute_force_recompute` で検証している。
struct SteepestEdgeState {
    /// 列ごとの重み `gamma[j]` (長さ `n_total`、基底列の値は未使用)。
    gamma: Vec<f64>,
}

impl SteepestEdgeState {
    /// 初期基底 (符号付き単位行列) に対する重みを作る。構造列は `gamma[j] = ||A_j||^2`、
    /// 初期に基底であるスラック列は仮の値 1 (非基底になる時に `run_phase` 側で設定される)。
    fn new(std: &StdForm) -> Self {
        let mut gamma = vec![1.0; std.n_total];
        let n_orig = std.n_total - std.n_rows;
        for j in 0..n_orig {
            let norm_sq: f64 = std.cols.col(j).iter().map(|&(_, v)| v * v).sum();
            gamma[j] = norm_sq.max(tunable!("ENOMOTO_T_STEEPEST_EDGE_FLOOR", STEEPEST_EDGE_FLOOR, f64));
        }
        SteepestEdgeState { gamma }
    }

}

/// 非基底変数がどの値に置かれているか。
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum NbStatus {
    /// 下限に置かれている。
    Lower,
    /// 上限に置かれている。
    Upper,
    /// 値 0 に置かれた自由列 (論文の状態 `Z`, 3.1 節)。`lb == -inf` かつ `ub == +inf` の
    /// 列に限り、`slope_intercept_dual` だけが作る (費用 0 の自由列のクラッシュ、cleanup の場合 (A))。
    /// 被約費用がちょうど 0 のとき双対実行可能で、どちら向きにも入れ、フリップはしない。
    /// 主単体法のループ も引き継ぎで受け取りうるので、すべての match で扱う。
    Zero,
}

/// LP 求解の結果 (状態と、最適なら元の変数空間での解)。
pub struct SimplexResult {
    /// 求解状態。
    pub status: Status,
    /// 解ベクトル (`Optimal` のときのみ `Some`)。
    pub x: Option<Vec<f64>>,
}

/// 単体法が扱う標準形 `[A x + s = b]`, `lb <= z <= ub` (モジュール文書参照)。
///
/// 列 `0..n_total - n_rows` が構造変数、残り `n_rows` 列が各行のスラック。
/// 求解中は変更されない (変わるのは [`Tableau`] の基底状態と `x` だけ) ので、
/// 行形式 `rows` と列形式 `cols` がずれることはない。
#[derive(Clone)]
struct StdForm {
    /// 全列数 (構造変数 + スラック)。
    n_total: usize,
    /// 行数 (= スラック列数)。
    n_rows: usize,
    /// 最小化形の目的関数係数 (長さ `n_total`、スラックは 0)。
    c: Vec<f64>,
    /// 制約行列の行形式 (各行は列番号昇順)。求解中に変わらないので、写し (同時実行・尺度つきの写しなど) とは中身を共有する。
    rows: std::sync::Arc<CsrMat>,
    /// `rows` の転置 (列形式)。`cols.col(j)` は列 `j` の `(行, 値)`。
    cols: std::sync::Arc<CscMat>,
    /// 右辺 `b`。
    b: Vec<f64>,
    /// 各列の下限。
    lb: Vec<f64>,
    /// 各列の上限。
    ub: Vec<f64>,
    /// 行ごとの、右辺 `b` の誤差の見積もり (空なら 0)。境界が 1e9 級の列を平行移動すると `b` は桁落ちして小さくなるが、誤差は足し引きした
    /// 元の量 (`|平行移動の前の右辺| + Σ|係数 × 平行移動量|`) に比例したまま残る。LP の前処理の後の形では元の量 × [`PRIMAL_FEAS_TOL`]
    /// (前処理の代入の誤差を含む)、MIP の LP ([`mip_lp`]) では丸めの分だけ。実行不能の証明 ([`slope_intercept_dual`] の
    /// `infeasibility_certified`) はこの分の余裕を求める (analysis/widecoef_20261224)
    b_tol: Vec<f64>,
    /// 費用の揺らし ([`perturb_costs`]) を引く列の番号 ([`ColTags`])。空なら今の番号 (既定)
    tags: ColTags,
    /// 目的値から落とした定数 ([`ObjOffset`]、既定は「なし」)。目的値の相対差の分母だけに使う
    off: ObjOffset,
}

/// 前処理の代入・列の固定・平行移動で標準形の目的値 `c·x` から落ちた定数。元の目的値 = `c·x + 定数` (最小化の向き)。
///
/// 頂点を最適と採る判定などは差を目的値で割って測るが、落ちた定数が大きいと `c·x` は元の目的値よりずっと大きく、粗い差を通す
/// (scripts/lp_fuzz_wide.py の LP の種 25574: `c·x` = -1.45e8、元は 1.28e4 で、1.09 の差を相対 7.5e-9 と見て 0.49 悪い点を最適と返した。
/// analysis/gapden_20261231)
#[derive(Clone, Default)]
struct ObjOffset {
    /// 定数を持つか (偽なら分母は `|c·x|` のまま)
    on: bool,
    /// 列ごとの分 (平行移動の `c_j × 移動量`、構造列の順)。空なら 0
    cols: Vec<f64>,
    /// 列に割り振れない残り (代入・固定)
    rest: f64,
    /// 成分に分けた標準形か (残りがどの成分のものか分からない)
    split: bool,
}

impl ObjOffset {
    /// 落ちた定数の和
    fn total(&self) -> f64 {
        self.cols.iter().sum::<f64>() + self.rest
    }
}

impl StdForm {
    /// 目的値 `obj = c·x` の相対差の分母に使う大きさ: `|c·x|` と元の目的値の大きさの小さい方。大きい方に替えることはない
    /// (前から通らない差が通るようにはならない)。成分に分けた形では、残りの定数を足した値と足さない値の小さい方も見る
    fn obj_size(&self, obj: f64) -> f64 {
        if !self.off.on {
            return obj.abs();
        }
        let shifted = obj + self.off.cols.iter().sum::<f64>();
        let size = obj.abs().min((shifted + self.off.rest).abs());
        if self.off.split { size.min(shifted.abs()) } else { size }
    }
}

/// 固定列を前もって落とした LP (`ENOMOTO_MIP_FINALDROP`) の、今の列 -> 落とす前の列の番号と、落とす前の列の数。費用の揺らしは列の番号の
/// ハッシュなので、1 列でも落とすと後ろの列の揺らしが全部変わり、根の LP から道筋が分かれる (mc11 は 3040 列中 6 列で分かれた)。
/// 落とす前の番号で引けば同じ揺らしになる
pub(crate) type ColTags = Option<std::sync::Arc<(Vec<u32>, usize)>>;

impl StdForm {
    /// 列 `j` (構造列かスラック) の揺らし
    fn col_random(&self, j: usize) -> f64 {
        perturb_random(match self.tags.as_deref() {
            Some((t, n0)) if t.len() + self.n_rows == self.n_total => t.get(j).map_or_else(|| j - t.len() + n0, |&k| k as usize),
            _ => j,
        })
    }
}

/// 行リスト `rows` から [`StdForm`] 用の行形式/列形式の行列対を作る。
///
/// 前提: 各行は列番号の厳密な昇順 (`debug_assert` で確認)。列形式からの走査が
/// 行形式と同じ要素順を再現し、LU のピボット順や残差の加算順がビット単位で
/// 一致することがこれに依存している。
fn freeze_std_matrices(rows: &[Vec<(usize, f64)>], n_total: usize) -> (std::sync::Arc<CsrMat>, std::sync::Arc<CscMat>) {
    debug_assert!(
        rows.iter().all(|r| r.windows(2).all(|w| w[0].0 < w[1].0)),
        "StdForm rows must be strictly column-ascending"
    );
    (CsrMat::from_rows(rows, n_total).into(), CscMat::from_rows(rows, n_total).into())
}

/// モデルの変数/目的/制約から前処理なしで直接 [`StdForm`] を作る (テスト用)。
/// 各行に係数 +1 (`>=` 行は -1) のスラックを 1 本付ける。
fn build_std_form(variables: &[VariableData], objective: &Objective, constraints: &[ConstraintRow]) -> StdForm {
    let n = variables.len();
    let n_rows = constraints.len();
    let n_total = n + n_rows;

    let mut c = vec![0.0; n_total];
    let sign = match objective.sense { // 最大化は符号反転して最小化にする
        Sense::Minimize => 1.0,
        Sense::Maximize => -1.0,
    };
    for (&j, &v) in objective.expr.coeffs.iter() {
        c[j] = sign * v;
    }

    let mut lb = vec![0.0; n_total];
    let mut ub = vec![0.0; n_total];
    for (j, v) in variables.iter().enumerate() {
        lb[j] = v.lb;
        ub[j] = v.ub;
    }

    let mut rows = Vec::with_capacity(n_rows);
    let mut b = Vec::with_capacity(n_rows);
    for (i, row) in constraints.iter().enumerate() {
        let slack = n + i;
        let mut r: Vec<(usize, f64)> = row.expr.coeffs.iter().map(|(&j, &v)| (j, v)).collect();
        let rhs = row.rhs - row.expr.constant;
        match row.sense {
            RowSense::Eq => {
                lb[slack] = 0.0;
                ub[slack] = 0.0;
                r.push((slack, 1.0));
                b.push(rhs);
            }
            RowSense::Le => {
                lb[slack] = 0.0;
                ub[slack] = f64::INFINITY;
                r.push((slack, 1.0));
                b.push(rhs);
            }
            RowSense::Ge => {
                lb[slack] = 0.0;
                ub[slack] = f64::INFINITY;
                r.push((slack, -1.0));
                b.push(rhs);
            }
        }
        rows.push(r);
    }

    let (rows, cols) = freeze_std_matrices(&rows, n_total);
    StdForm { n_total, n_rows, c, rows, cols, b, lb, ub, b_tol: Vec::new(), tags: None, off: ObjOffset::default() }
}

/// [`build_std_form_presolved`] の戻り値: 前処理・圧縮済みの [`StdForm`] と、
/// 求解結果を元の `variables.len()` 次元の `x` に戻すための情報。
///
/// 固定変数 (代入消去されたものも含む) は `std` から完全に除かれている。
/// 圧縮後の構造列 `nj` の元の値は `sign[nj] * (x_kept[nj] + shift[nj])` で復元する
/// (まだスケーリング空間)。`orig_of_kept.len() + fixed_values.len() == variables.len()`。
struct PresolvedForm {
    /// 前処理・圧縮済みの標準形。
    std: StdForm,
    /// Ruiz スケーリングの係数 (解の逆スケーリングに使う)。
    scaling: scaling::Scaling,
    /// 消去系の前処理ステップの時系列ログ (1 本のまま [`unscale_result`] が逆順に適用する)。
    postsolve_log: Vec<presolve::PostsolveStep>,
    /// 圧縮後の構造列 `nj` に対応する元の変数番号。
    orig_of_kept: Vec<usize>,
    /// 列 `nj` の符号。下側のみ無限で反転 (`x = ub - y`) した列は `-1.0`、それ以外は `1.0`。
    /// 行係数・費用にも同じ符号が掛けてある。
    sign: Vec<f64>,
    /// `std` から除いた変数の `(元の番号, 値)`。代入消去された変数の値は仮の 0 で、後で上書きされる。
    fixed_values: Vec<(usize, f64)>,
    /// 列 `nj` の座標の平行移動量 (有限の上下限を 0 に寄せた量、自由列は 0)。
    shift: Vec<f64>,
}

/// 列の平行移動・固定列の畳み込みで右辺へ移す量を、丸めの誤差ごと足し上げる (誤差のない積と和。`hi + lo` が真の値)
struct MovedRhs {
    hi: f64,
    lo: f64,
}

impl MovedRhs {
    fn new(rhs: f64) -> Self {
        MovedRhs { hi: rhs, lo: 0.0 }
    }

    /// `a * s` を引く
    #[inline]
    fn sub(&mut self, a: f64, s: f64) {
        let p = -(a * s);
        let ep = (-a).mul_add(s, -p);
        let t = self.hi + p;
        let z = t - self.hi;
        self.lo += (self.hi - (t - z)) + (p - z) + ep;
        self.hi = t;
    }

    /// ふつうに引いた右辺 `plain` の丸めが行の主の許容 [`ROW_INFEAS_TOL`](crate::params::slope_intercept_dual::ROW_INFEAS_TOL) を越えるなら、
    /// 正しい値に替える (越えない行は変えない)。大きさ 5e8 の列の下限を 0 に寄せると、右辺が 2.9e8 から -0.011 に縮んで 3e-8 の丸めが残り、
    /// 双対 1.2e7 の行だったので最適値が 0.64 ずれていた (lp_fuzz_wide の LP の種 130687、analysis/fixederr_20270101)。
    /// `ENOMOTO_T_SHIFT_EXACT=0` で以前の動き
    fn settle(&self, plain: f64) -> f64 {
        let v = self.hi + self.lo;
        if !(v.is_finite() && (v - plain).abs() > crate::params::slope_intercept_dual::ROW_INFEAS_TOL) || tunable!("ENOMOTO_T_SHIFT_EXACT", 1usize, usize) == 0 {
            return plain;
        }
        // 診断用: どの行の右辺を替えたか
        if env_str!("ENOMOTO_DEBUG_SHIFT_EXACT").is_some() {
            eprintln!("SHIFT_EXACT: right-hand side {plain:e} -> {v:e} (off by {:.2e})", v - plain);
        }
        v
    }
}

/// 共通前処理 (`presolve::run_extended`: Ruiz スケーリング、冗長行除去、制約伝播、
/// 各種消去) を実行し、その出力から [`PresolvedForm`] を作る。
///
/// `A` の行は `Eq` 行、`G` の多変数行は `Le` 行になり、いずれも行ごとに 1 本のスラックを持つ。
/// `G` の単一変数行は `lb`/`ub` として取り込まれる。続けて、生き残った構造列の座標を
/// 平行移動 (と必要なら反転) して有限の上下限を 0 に揃え、固定列を除いて列番号を詰める。
/// 代入は全てスケーリング後の座標で記録される。
///
/// `allow_unbounded_verdict` が真なら、前処理が改善方向の半直線を見つけた時点で
/// `InfeasibleOrUnbounded` を返してよい。前処理だけで実行不能が証明されれば
/// `Err(Status::Infeasible)` を返す。
fn build_std_form_presolved(
    variables: &[VariableData],
    objective: &Objective,
    constraints: &[ConstraintRow],
    allow_unbounded_verdict: bool,
) -> Result<PresolvedForm, Status> {
    let n = variables.len();
    let sign = match objective.sense { // 最大化は符号反転して最小化にする
        Sense::Minimize => 1.0,
        Sense::Maximize => -1.0,
    };
    let mut c0 = vec![0.0; n]; // 元の変数空間での最小化形費用
    for (&j, &v) in objective.expr.coeffs.iter() {
        c0[j] = sign * v;
    }

    let (a, b, g, h) = presolve::build_a_g(variables, constraints);

    let pre = presolve::run_extended_cow(
        n,
        (Cow::Owned(a), b.into(), Cow::Owned(g), h.into()),
        &c0,
        tunable!("ENOMOTO_T_RUIZ_ITERS", RUIZ_ITERS, usize),
        tunable!("ENOMOTO_T_PROPAGATION_PASSES", PROPAGATION_PASSES, usize),
        tunable!("ENOMOTO_T_PRESOLVE_ROUNDS", PRESOLVE_ROUNDS, usize),
        tunable!("ENOMOTO_T_INNER_ROUNDS", ROWSINGLETON_COLSINGLETON_INNER_ROUNDS, usize),
        allow_unbounded_verdict,
    );
    if env_str!("ENOMOTO_DEBUG_PRESOLVE_INFEAS").is_some() {
        eprintln!("DEBUG_PRESOLVE: infeasible={} unbounded={}", pre.infeasible, pre.unbounded);
    }
    if pre.infeasible {
        presolve::note_infeasible_verdict();
        return Err(Status::Infeasible);
    }
    if pre.unbounded {
        // 前処理 (freevar) が改善方向の半直線を見つけた: 有限最適解はないが、
        // 残りが実行可能かは未確定なので InfeasibleOrUnbounded。
        return Err(Status::InfeasibleOrUnbounded);
    }

    // 伝播で分離済みの箱型上下限と多変数不等式行をそのまま使う。
    let (mut lb, mut ub, g_rows, g_rhs) = (pre.lb, pre.ub, pre.real_rows, pre.real_rhs);
    // 代入消去された変数は上下限が無限のまま残っているので、求解に渡す前に
    // 任意の有限点 0 に固定する (値は後で `Substitution::value` で復元される)。
    for step in &pre.postsolve_log {
        if let presolve::PostsolveStep::Sub(sub) = step {
            lb[sub.var] = 0.0;
            ub[sub.var] = 0.0;
        }
    }

    // 座標の平行移動: 固定されていない構造列を、有限な方の上下限が 0 になるよう
    // `x_j = x'_j + shift[j]` と移す (両側有限なら下限へ、片側有限ならその側へ、
    // 自由列は移動なし)。上限だけ有限で下側が無限の列は先に `x_j = ub[j] - y_j` と
    // 反転して `[0, +inf)` 型にそろえ、係数の符号反転は `reflect_sign` に記録する。
    // 行の右辺は下の行構築ループで、解は [`unscale_result`] で対応して補正する。
    let mut reflect_sign = vec![1.0; n]; // 反転した列は -1.0
    let mut shift = vec![0.0; n]; // 各列の平行移動量
    for j in 0..n {
        if lb[j] == ub[j] {
            continue;
        }
        if lb[j] == f64::NEG_INFINITY && ub[j].is_finite() {
            let u = ub[j];
            reflect_sign[j] = -1.0;
            lb[j] = -u;
            ub[j] = f64::INFINITY;
        }
        let s = if lb[j].is_finite() {
            lb[j]
        } else if ub[j].is_finite() {
            ub[j]
        } else {
            0.0
        };
        shift[j] = s;
        lb[j] -= s;
        ub[j] -= s;
    }

    // まだ無限の上下限を持つ構造列はそのまま残し、`slope_intercept_dual` が記号的に扱う。
    if env_str!("ENOMOTO_DEBUG_UNBOUNDED_VARS").is_some() {
        let count = (0..n).filter(|&j| lb[j] == f64::NEG_INFINITY || ub[j] == f64::INFINITY).count();
        if count > 0 {
            eprintln!("PRESOLVE: {count} structural column(s) still have a genuine infinite bound");
        }
    }

    // 列の圧縮: `lb[j] < ub[j]` の構造列だけに連番の列番号を振り、固定列は
    // 求解の列空間から外す (その寄与は下で各行の右辺に畳み込む)。両側無限の
    // 自由列も通常の列と同じく 1 列として残す (`slope_intercept_dual` が両側を記号的に扱う)。
    let mut new_index: Vec<Option<usize>> = vec![None; n]; // 元の列 j → 圧縮後の列番号 (固定列は None)
    let mut orig_of_kept: Vec<usize> = Vec::new();
    let mut sign: Vec<f64> = Vec::new();
    let mut slot_lb: Vec<f64> = Vec::new(); // 圧縮後の各列の下限
    let mut slot_ub: Vec<f64> = Vec::new(); // 圧縮後の各列の上限
    for j in 0..n {
        if lb[j] == ub[j] {
            continue;
        }
        let nj = orig_of_kept.len();
        orig_of_kept.push(j);
        sign.push(reflect_sign[j]);
        slot_lb.push(lb[j]);
        slot_ub.push(ub[j]);
        new_index[j] = Some(nj);
    }
    let n_kept = orig_of_kept.len(); // 残った構造列の数
    let fixed_values: Vec<(usize, f64)> = (0..n).filter(|&j| new_index[j].is_none()).map(|j| (j, lb[j])).collect();

    let n_eq = pre.a.nrows(); // 等式行の数
    let n_le = g_rows.len(); // `<=` 行の数
    let n_rows = n_eq + n_le;
    let n_total = n_kept + n_rows;

    let mut c = vec![0.0; n_total];
    for (nj, &j) in orig_of_kept.iter().enumerate() {
        c[nj] = sign[nj] * pre.c[j];
    }

    let mut new_lb = vec![0.0; n_total];
    let mut new_ub = vec![0.0; n_total];
    new_lb[..n_kept].copy_from_slice(&slot_lb);
    new_ub[..n_kept].copy_from_slice(&slot_ub);

    let mut b_out = Vec::with_capacity(n_rows);
    let mut b_tol = Vec::with_capacity(n_rows);
    // 行は 1 本の平坦な CSR バッファに直接書き込む (行 `k` = `entries[offsets[k]..offsets[k + 1]]`)。
    // 固定列の寄与は右辺へ、平行移動量は `rhs -= a * sign * shift` で右辺へ畳み込む。
    let nnz_bound = pre.a.as_ref().compute_nnz() + g_rows.iter().map(|r| r.len()).sum::<usize>() + n_rows;
    let mut offsets: Vec<usize> = Vec::with_capacity(n_rows + 1);
    offsets.push(0);
    let mut entries: Vec<(usize, f64)> = Vec::with_capacity(nnz_bound);

    for i in 0..n_eq {
        let slack = n_kept + i;
        let mut rhs_i = pre.b[i];
        let mut mag_i = rhs_i.abs();
        let mut moved = MovedRhs::new(rhs_i);
        for (j, v) in csr_row_iter(&pre.a, i) {
            match new_index[j] {
                Some(nj) => {
                    entries.push((nj, v * sign[nj]));
                    rhs_i -= v * sign[nj] * shift[j];
                    moved.sub(v * sign[nj], shift[j]);
                    mag_i += (v * shift[j]).abs();
                }
                None => {
                    rhs_i -= v * lb[j];
                    moved.sub(v, lb[j]);
                    mag_i += (v * lb[j]).abs();
                }
            }
        }
        new_lb[slack] = 0.0;
        new_ub[slack] = 0.0;
        entries.push((slack, 1.0));
        offsets.push(entries.len());
        b_out.push(moved.settle(rhs_i));
        b_tol.push(crate::params::simplex::PRIMAL_FEAS_TOL * mag_i);
    }
    for (k, row) in g_rows.into_iter().enumerate() {
        let slack = n_kept + n_eq + k;
        let mut rhs_k = g_rhs[k];
        let mut mag_k = rhs_k.abs();
        let mut moved = MovedRhs::new(rhs_k);
        for (j, v) in row {
            match new_index[j] {
                Some(nj) => {
                    entries.push((nj, v * sign[nj]));
                    rhs_k -= v * sign[nj] * shift[j];
                    moved.sub(v * sign[nj], shift[j]);
                    mag_k += (v * shift[j]).abs();
                }
                None => {
                    rhs_k -= v * lb[j];
                    moved.sub(v, lb[j]);
                    mag_k += (v * lb[j]).abs();
                }
            }
        }
        new_lb[slack] = 0.0;
        new_ub[slack] = f64::INFINITY;
        entries.push((slack, 1.0));
        offsets.push(entries.len());
        b_out.push(moved.settle(rhs_k));
        b_tol.push(crate::params::simplex::PRIMAL_FEAS_TOL * mag_k);
    }

    debug_assert!(
        offsets.windows(2).all(|w| entries[w[0]..w[1]].windows(2).all(|e| e[0].0 < e[1].0)),
        "StdForm rows must be strictly column-ascending"
    );
    drop((pre.a, pre.b, pre.c, new_index, reflect_sign, slot_lb, slot_ub, lb, ub));
    let rows = CsrMat::from_flat(n_total, offsets, entries);
    let cols = rows.to_csc();
    let shift_of_kept: Vec<f64> = orig_of_kept.iter().map(|&j| shift[j]).collect();
    Ok(PresolvedForm {
        std: StdForm { n_total, n_rows, c, rows: rows.into(), cols: cols.into(), b: b_out, lb: new_lb, ub: new_ub, b_tol, tags: None, off: ObjOffset::default() },
        scaling: pre.scaling,
        postsolve_log: pre.postsolve_log,
        orig_of_kept,
        sign,
        fixed_values,
        shift: shift_of_kept,
    })
}

/// 診断 `ENOMOTO_DEBUG_STD_DUMP`: 標準形を JSON で書く (列ごとに元の番号・符号・平行移動・費用・境界、行ごとに項と右辺。無限は null)
fn dump_std_form(file: &str, std: &StdForm, orig: &[usize], sign: &[f64], shift: &[f64]) {
    let f = |v: f64| if v.is_finite() { format!("{v:e}") } else { "null".to_string() };
    let list = |v: &[f64]| v.iter().map(|&t| f(t)).collect::<Vec<_>>().join(",");
    let rows: Vec<String> = (0..std.n_rows).map(|i| format!("[{}]", std.rows.row(i).iter().map(|(j, v)| format!("[{j},{v:e}]")).collect::<Vec<_>>().join(","))).collect();
    let t = format!(
        "{{\"orig\":{orig:?},\"sign\":[{}],\"shift\":[{}],\"c\":[{}],\"lb\":[{}],\"ub\":[{}],\"b\":[{}],\"rows\":[{}]}}\n",
        list(sign), list(shift), list(&std.c), list(&std.lb), list(&std.ub), list(&std.b), rows.join(",")
    );
    if let Err(e) = std::fs::write(file, t) {
        eprintln!("ENOMOTO_DEBUG_STD_DUMP: {file}: {e}");
    }
}

/// 圧縮・スケーリング空間の求解結果を元の変数空間に戻す。
///
/// 手順: (1) 圧縮列を `sign * (x_kept + shift)` で元の番号に展開し、固定値を置く。
/// (2) `postsolve_log` を逆順に 1 回走査して代入消去/平行列統合を元に戻す
/// (代入はスケーリング空間で記録されているので、逆スケーリングより前に行う)。
/// (3) `scaling::unscale_x` で逆スケーリングする。`Optimal` 以外は `x` なしでそのまま返す。
/// `sc` はスケーリング係数、`n` は元の変数の数 (`variables.len()`)。
fn unscale_result(
    result: SimplexResult,
    sc: &scaling::Scaling,
    postsolve_log: &[presolve::PostsolveStep],
    orig_of_kept: &[usize],
    sign: &[f64],
    fixed_values: &[(usize, f64)],
    shift: &[f64],
    n: usize,
) -> SimplexResult {
    match result.status {
        Status::Optimal => {
            let x_kept = result.x.unwrap(); // 圧縮・平行移動後の座標での解
            // 圧縮列を元の番号に展開し、固定値も先に置いておく (代入式が固定変数を参照しうるため)。
            let mut x = vec![0.0; n];
            for (nj, &j) in orig_of_kept.iter().enumerate() {
                x[j] = sign[nj] * (x_kept[nj] + shift[nj]);
            }
            for &(j, v) in fixed_values {
                x[j] = v;
            }
            // 共通の時系列ログを逆順に 1 回だけ適用する (種類別に分けると順序依存が壊れる)。
            for step in postsolve_log.iter().rev() {
                step.apply(&mut x)
            }
            let x = scaling::unscale_x(sc, &x);
            SimplexResult { status: Status::Optimal, x: Some(x) }
        }
        other => SimplexResult { status: other, x: None },
    }
}

/// 単体法の基底状態: どの列が基底か、非基底列がどの上下限にあるか、全列の現在値。
struct Tableau<'a> {
    /// 対象の標準形。
    std: &'a StdForm,
    /// `basis[i]` = 基底の第 `i` 位置 (B の第 i 列) にある変数。
    basis: Vec<usize>,
    /// `basis` の逆写像: 変数 `var` が基底なら `Some(位置)`、非基底なら `None`。
    basis_pos: Vec<Option<usize>>,
    /// 非基底列の状態 (基底列は `None`)。
    nb_status: Vec<Option<NbStatus>>,
    /// 全列 (構造 + スラック) の現在値。
    x: Vec<f64>,
}

impl<'a> Tableau<'a> {
    /// スラック基底 (`B = I`)、構造変数はすべて下限に置いた初期状態を作る (テスト用)。
    #[cfg(test)]
    fn new(std: &'a StdForm) -> Self {
        let n_total = std.n_total;
        let n_rows = std.n_rows;
        let mut nb_status = vec![None; n_total];
        let mut x = vec![0.0; n_total];

        // 構造変数は下限で非基底 (有限の上下限を仮定)。
        for j in 0..(n_total - n_rows) {
            x[j] = std.lb[j];
            nb_status[j] = Some(NbStatus::Lower);
        }
        // スラックが基底 (各行 1 本、B = I)。
        let basis: Vec<usize> = (0..n_rows).map(|i| (n_total - n_rows) + i).collect();
        let mut basis_pos = vec![None; n_total];
        for (col, &var) in basis.iter().enumerate() {
            basis_pos[var] = Some(col);
        }

        Tableau { std, basis, basis_pos, nb_status, x }
    }

    /// 構造変数 (スラック以外) の列数。
    fn n_structural(&self) -> usize {
        self.std.n_total - self.std.n_rows
    }

    /// 制約行列の列 `j` を密ベクトルで返す (テスト用)。
    #[cfg(test)]
    fn column(&self, j: usize) -> Vec<f64> {
        let m = self.std.n_rows;
        let mut col = vec![0.0; m];
        self.column_into(j, &mut col);
        col
    }

    /// 列 `j` を呼び出し側のバッファ `out` (長さ `n_rows`) に密形式で書き込む。
    #[cfg(test)]
    fn column_into(&self, j: usize, out: &mut [f64]) {
        for v in out.iter_mut() {
            *v = 0.0;
        }
        for &(i, v) in self.std.cols.col(j) {
            out[i] = v;
        }
    }

    /// 列 `j` の疎な `(行, 値)` 列をそのまま返す (内積だけ必要な走査用)。
    fn column_sparse(&self, j: usize) -> &[(usize, f64)] {
        self.std.cols.col(j)
    }

    /// 非基底の値から `B x_B = b - N x_N` を解いて基底変数の値を作り直す。
    /// 残差検査に使えるよう、計算した右辺 `b - N x_N` を返す。
    fn recompute_basics(&mut self, lu: &sparse_lu::FtLu) -> Vec<f64> {
        let rhs = self.compute_rhs();
        self.resync_basics(lu, &rhs);
        rhs
    }

    /// 現在の非基底値から右辺 `b - N x_N` を計算する (`x_B` は変更しない)。
    /// 値が 0 の非基底列は読み飛ばす (平行移動で 0 にある列が多い)。
    fn compute_rhs(&self) -> Vec<f64> {
        let mut rhs = self.std.b.clone();
        for j in 0..self.std.n_total {
            if self.nb_status[j].is_none() {
                continue;
            }
            let xj = self.x[j];
            if xj == 0.0 {
                continue;
            }
            for &(i, v) in self.std.cols.col(j) {
                rhs[i] -= v * xj;
            }
        }
        rhs
    }

    /// 計算済みの右辺 `rhs` で `B x_B = rhs` を `lu` で解き、`x_B` を上書きする。
    fn resync_basics(&mut self, lu: &sparse_lu::FtLu, rhs: &[f64]) {
        let sol = lu.solve(rhs);
        for i in 0..self.std.n_rows {
            self.x[self.basis[i]] = sol[i];
        }
    }

    /// 真の基底行列 (LU ではなく元の列) による残差 `‖A_B x_B - rhs‖`。
    /// 再分解トリガ (1) の数値ドリフト検査に使う。
    fn basis_residual_norm(&self, rhs: &[f64]) -> f64 {
        let m = self.std.n_rows;
        // `A_B x_B` を基底列ごとに加算する。
        let mut val = vec![0.0; m];
        for j in 0..self.std.n_total {
            if self.nb_status[j].is_some() {
                continue;
            }
            sparse_axpy_dense(self.x[j], self.std.cols.col(j), &mut val);
        }
        let mut resid_sq = 0.0;
        for i in 0..m {
            let r = val[i] - rhs[i];
            resid_sq += r * r;
        }
        resid_sq.sqrt()
    }

    /// EXPAND のリセット (Gill et al. 1989 §4.3): 状態が指す上下限から `EXPAND_DELTA_F` 以内にある
    /// 非基底変数をちょうどその値に戻す。基底変数の値は呼び出し側の次の
    /// `recompute_basics` で更新される。
    fn expand_reset_nonbasics(&mut self) {
        for j in 0..self.std.n_total {
            match self.nb_status[j] {
                Some(NbStatus::Lower) => {
                    if (self.x[j] - self.std.lb[j]).abs() < EXPAND_DELTA_F {
                        self.x[j] = self.std.lb[j];
                    }
                }
                Some(NbStatus::Upper) => {
                    if (self.x[j] - self.std.ub[j]).abs() < EXPAND_DELTA_F {
                        self.x[j] = self.std.ub[j];
                    }
                }
                Some(NbStatus::Zero) => {
                    if self.x[j].abs() < EXPAND_DELTA_F {
                        self.x[j] = 0.0;
                    }
                }
                None => {}
            }
        }
    }

}

/// [`perturb_costs`] の基準の大きさ `COST_PERTURB_BASE * (減衰・頭打ち後の最大費用)`。
/// 双対単体法の費用シフト (作業 #8、`slope_intercept_dual`) も同じ大きさを使う。
fn cost_perturb_base(std: &StdForm) -> f64 {
    let n = std.n_total;
    let mut max_abs_cost = std.c.iter().fold(0.0f64, |acc, &c| acc.max(c.abs()));
    if max_abs_cost > COST_PERTURB_LARGE_COST {
        max_abs_cost = max_abs_cost.sqrt().sqrt();
    }
    let boxed = (0..n).filter(|&j| (std.ub[j] - std.lb[j]).is_finite()).count(); // 箱型 (両側有限) 列の数
    if (boxed as f64) < COST_PERTURB_BOXED_FRACTION * (n.max(1) as f64) {
        max_abs_cost = max_abs_cost.min(COST_PERTURB_FEW_BOXED_COST_CAP);
    }
    // 費用が全部 0(実行可能性判定問題)だと基準が 0 になり摂動が消え、被約費用がすべて 0 のまま
    // 比率テストが全候補同点になって退化ピボットを重ねる(klein2: 1740 反復、99.9% 退化)。
    // その場合は単位費用と同じ大きさの基準を使う(klein2 は 214 反復)。
    if max_abs_cost == 0.0 {
        max_abs_cost = COST_PERTURB_ZERO_COST_SCALE;
    }
    COST_PERTURB_BASE * max_abs_cost
}

thread_local! {
    /// `ENOMOTO_T_DUAL_TOL_NOISE` (既定 16) ([`slope_intercept_dual`] の仕上げ): 主単体法への引き継ぎ ([`run_phase2_incremental`]) の入る列の許容の下限。
    /// 引き継ぎの間だけ、仕上げが基底の列の被約費用の残差 (丸めの雑音) から決めた値を置く (ほかのときは 0 = `TOL` のまま)
    pub(crate) static PRIMAL_PRICE_TOL_NOISE: std::cell::Cell<f64> = const { std::cell::Cell::new(0.0) };
}

/// 列番号 `j` の splitmix64 風ハッシュから作る [0, 1) の擬似乱数 (費用摂動・費用シフトの列ごとの揺らぎ)。
fn perturb_random(j: usize) -> f64 {
    let mut h = (j as u64).wrapping_add(0x9E37_79B9_7F4A_7C15);
    h = (h ^ (h >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
    h = (h ^ (h >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
    h ^= h >> 31;
    (h >> 40) as f64 / (1u64 << 24) as f64
}

thread_local! {
    /// 作業 #8 対処 5: 真なら [`perturb_costs`] は試験用の縮小 (`ENOMOTO_T_PERTURB_*FACTOR`) を無視して既定の大きさで
    /// 摂動する (双対単体法が壊れた基底から解き直すとき)。
    static FULL_COST_PERTURBATION: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

thread_local! {
    /// 試作 `ENOMOTO_MIP_ROOTLP_PERTURB` (既定では使わない): MIP の根の LP を解く間だけ費用の摂動に掛ける係数 (既定 1)。
    /// [`crate::simplex::mip_lp`] が根の LP の求解の前後で入れ替え、写しを解く別スレッドにも渡す
    static ROOT_PERTURB_MULT: std::cell::Cell<f64> = const { std::cell::Cell::new(1.0) };
}

/// [`ROOT_PERTURB_MULT`] を `v` にして前の値を返す
pub(crate) fn set_root_perturb_mult(v: f64) -> f64 {
    ROOT_PERTURB_MULT.with(|c| c.replace(v))
}

/// [`ROOT_PERTURB_MULT`] の今の値
pub(crate) fn root_perturb_mult() -> f64 {
    ROOT_PERTURB_MULT.with(|c| c.get())
}

/// [`FULL_COST_PERTURBATION`] の今の値。
pub(crate) fn full_cost_perturbation() -> bool {
    FULL_COST_PERTURBATION.with(|f| f.get())
}

/// [`FULL_COST_PERTURBATION`] を設定する。
pub(crate) fn set_full_cost_perturbation(on: bool) {
    FULL_COST_PERTURBATION.with(|f| f.set(on));
}

/// 双対法の退化対策としての費用摂動 (HiGHS `HEkk::initialiseCost` と同じ方式)。
///
/// 摂動の大きさは最大費用の絶対値に比例 (大きすぎれば 4 乗根で減衰、箱型列が
/// ごく少なければ上限を設ける)。各列の摂動は `(1 + r) * (|c_j| + 1) * base`
/// (`r` は列番号のハッシュによる [0, 1) の擬似乱数) で、双対実行可能側を変えない向きに加える:
/// 固定列・自由列はそのまま、片側有限列は欠けている上下限から遠ざかる向き、
/// 箱型列は元の費用の符号の向き。摂動後の費用ベクトルを返す。
fn perturb_costs(std: &StdForm) -> Vec<f64> {
    crate::mip::dyncount_lp::add(crate::mip::dyncount_lp::PERT, 1);
    let n = std.n_total;
    let base = cost_perturb_base(std); // 摂動の基準の大きさ
    // 試験用の縮小係数 (下のループ参照)。解き直しでは使わない。
    let (factor, zero_cost_factor) = if FULL_COST_PERTURBATION.with(|f| f.get()) {
        (1.0, 1.0)
    } else {
        (tunable!("ENOMOTO_T_PERTURB_FACTOR", 1.0, f64), tunable!("ENOMOTO_T_PERTURB_ZERO_COST_FACTOR", 1.0, f64))
    };
    // 試作 `ENOMOTO_MIP_ROOTLP_PERTURB` ([`ROOT_PERTURB_MULT`]、根の LP の間だけ。既定 1)
    let factor = factor * root_perturb_mult();

    let mut pc = std.c.clone(); // 摂動後の費用
    for j in 0..n {
        let lo = std.lb[j];
        let hi = std.ub[j];
        let free = !lo.is_finite() && !hi.is_finite();
        let fixed = lo == hi;
        if free || fixed {
            continue;
        }

        let r = std.col_random(j);
        let mut xpert = (1.0 + r) * (pc[j].abs() + 1.0) * base; // この列の摂動量
        // 作業 #8 対処 1: 列ごとの摂動は基準の大きさを割らない (摂動を縮める変更をするときもこの下限を守る。
        // 費用 0 の列の摂動を 0 にした案 E で pilot87 が誤って infeasible を返した)。
        debug_assert!(xpert >= base, "cost perturbation of column {j} fell below the floor");
        // 試験用 (作業 #8、既定は係数 1 = 無効): 摂動の大きさを変えて、摂動が小さい・無いときの正しさを試す
        // (`scripts/singular_stress.py` の z0/p0 などの設定)。`ENOMOTO_T_PERTURB_FACTOR`: 全列の摂動を係数倍
        // (0 で摂動なし)。`ENOMOTO_T_PERTURB_ZERO_COST_FACTOR`: 費用 0 の列だけ係数倍。
        xpert *= factor;
        if pc[j] == 0.0 {
            xpert *= zero_cost_factor;
        }
        if !hi.is_finite() {
            pc[j] += xpert;
        } else if !lo.is_finite() {
            pc[j] -= xpert;
        } else {
            pc[j] += if pc[j] >= 0.0 { xpert } else { -xpert };
        }
    }
    pc
}

/// 現在の基底を再分解する。特異なら panic (テスト用)。
#[cfg(test)]
fn refactorize(std: &StdForm, t: &Tableau, prev: Option<&sparse_lu::FtLu>) -> sparse_lu::FtLu {
    try_refactorize(std, t, prev).expect("simplex basis matrix must be nonsingular")
}

/// 現在の基底を LU 分解し直す。数値的に特異なら `None` を返す (呼び出し側はその
/// 経路を諦めて `NotSolved` 等で終える)。`prev` は置き換える前の分解で、あれば
/// そのピボット順を再利用する (検査に通らなければ自動で通常の Markowitz 探索に戻る)。
fn try_refactorize(std: &StdForm, t: &Tableau, prev: Option<&sparse_lu::FtLu>) -> Option<sparse_lu::FtLu> {
    basis_kernel::factorize_basis(std, &t.basis_pos, prev)
}

/// [`try_refactorize`] の、数値的に特異な基底を救済する版 (`ENOMOTO_T_PRIMAL_BASIS_REPAIR`、既定 1。分解が成功する
/// ときは同じ)。一次従属な基底の列を空いた行のスラックに差し替え ([`basis_kernel::factorize_basis_repair`])、外れた列は
/// 今の値に近い方の境界に置く。呼び出し側は `x_B` を作り直すこと。主実行不能になりうるが、双対単体法の仕上げの引き継ぎは
/// 戻った後に `x_B` を確かめて双対単体法で直す。従来は `None` で、仕上げごと結果なしになっていた (irish-electricity:
/// 仕上げの主単体法の再分解が特異 → 二段解法を一から 190 秒)。
fn try_refactorize_repair(std: &StdForm, t: &mut Tableau, prev: Option<&sparse_lu::FtLu>, repairs: &mut usize) -> Option<sparse_lu::FtLu> {
    if let Some(lu) = try_refactorize(std, t, prev) {
        return Some(lu);
    }
    if tunable!("ENOMOTO_T_PRIMAL_BASIS_REPAIR", 1u8, u8) == 0 {
        return None;
    }
    let (lu, replaced) = basis_kernel::factorize_basis_repair(std, &mut t.basis, &mut t.basis_pos, None)?;
    *repairs += 1;
    for &(pos, old) in &replaced {
        let (l, u, v) = (std.lb[old], std.ub[old], t.x[old]);
        let (st, val) = if l.is_finite() && (!u.is_finite() || v - l <= u - v) {
            (NbStatus::Lower, l)
        } else if u.is_finite() {
            (NbStatus::Upper, u)
        } else {
            (NbStatus::Zero, 0.0)
        };
        t.nb_status[old] = Some(st);
        t.x[old] = val;
        t.nb_status[t.basis[pos]] = None;
    }
    if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
        eprintln!("DEBUG_EXT: primal refactorization singular; replaced {} basis columns by slacks", replaced.len());
    }
    Some(lu)
}

/// 差分更新版の第 2 段階主単体法 (`slope_intercept_dual` の仕上げ → 主単体法引き継ぎ専用)。
///
/// 毎反復すべてを作り直す前の形 (`run_phase`、2026-12-24 に部分価格付けごと消した。analysis/removeA_20261224) と違い、`x_B` と被約費用 `d` を差分更新する:
///
/// - `x_B` は比率テストのステップで動かし、リフレッシュ時点でだけ作り直す。
/// - `d` はピボット行から更新する: `rho = B^-T e_r`, `alpha_r = rho^T A` (rho の非零行に
///   沿った行方向 PRICE) として `d_j -= (d_q / alpha_rq) alpha_rj`、出る列は `-d_q / alpha_rq`。
/// - 最急辺重みは `alpha_r` と `w^T A` (`w = B^-T alpha`) を同じ行方向走査で集めて更新する。
///   既定 (`ENOMOTO_HANDOFF_INC_DEVEX=1`) は主 Devex (参照重み、BTRAN は rho の 1 回だけ)。
///
/// リフレッシュ (`recompute_basics` と残差/fill 検査による再分解、`c_B` の BTRAN による `d` の
/// 作り直し) は、最初の反復、EXPAND リセット時、再分解後、そして「入る候補なし」(Optimal)
/// または「ブロック行なし」(Unbounded) を確定する前に行う (差分値は提案のみ、確定は新しい値で)。
/// 戻り値は終わりの状態 (最適・非有界)。基底が特異で続けられなければ `None`。
/// `dse`: 双対単体法から引き継いだ DSE 重み (あれば)。ピボットごとに更新し (`tau = B^-1 rho` の FTRAN 1 回)、
/// 次の双対単体法の warm start に渡せるようにする (HiGHS の主単体法も双対の重みを保つ)。特異な基底の修復をしたら
/// 基底と合わなくなるので未知 (`NaN`) にする。
fn run_phase2_incremental(std: &StdForm, t: &mut Tableau, lu: &mut sparse_lu::FtLu, stall: &mut PrimalStallState, mut dse: Option<&mut DseState>) -> Option<Status> {
    let _tk = crate::mip::tkscan::span2("primal");
    // DSE 重みの更新用の `tau` (重みがあるときだけ使う)
    let mut dse_tau: Vec<f64> = Vec::new();
    use std::sync::atomic::Ordering::Relaxed;
    let m = std.n_rows;
    let n = std.n_total;
    // 診断 `ENOMOTO_MIP_DYNCOUNT` ([`crate::mip::dyncount_lp`])
    use crate::mip::dyncount_lp as dcl;
    let mut lc = dcl::LpCnt::new(dcl::PRIM, None);
    let stall_limit = (PRIMAL_STALL_LIMIT_PER_ROW * m).max(PRIMAL_STALL_LIMIT_MIN);
    let floor = tunable!("ENOMOTO_T_STEEPEST_EDGE_FLOOR", STEEPEST_EDGE_FLOOR, f64);
    let min_pivot = tunable!("ENOMOTO_T_FT_MIN_PIVOT", FT_MIN_PIVOT, f64);
    let harris = tunable!("ENOMOTO_T_PRIMAL_HARRIS_TOL", PRIMAL_HARRIS_TOL, f64);
    // 試作 `ENOMOTO_T_PRIMAL_PRICE_TOL` (調べ用、既定は `TOL` で前と同じ。analysis/shiftreg_20261223): 入る列を選ぶ被約費用の許容。
    // `ENOMOTO_T_DUAL_TOL_NOISE` (既定 16) のとき、呼び出し側 ([`slope_intercept_dual`] の仕上げ) が測った雑音からの許容 ([`PRIMAL_PRICE_TOL_NOISE`]) と大きい方
    let price_tol = tunable!("ENOMOTO_T_PRIMAL_PRICE_TOL", TOL, f64).max(PRIMAL_PRICE_TOL_NOISE.with(|c| c.get()));
    // FTRAN・BTRAN・FT 更新・再分解トリガ (双対単体法と共有する部品)。
    let mut kernel = basis_kernel::BasisKernel::new(m, FT_MAX_UPDATES);
    let use_devex = tunable!("ENOMOTO_HANDOFF_INC_DEVEX", 1u8, u8) != 0;
    // cont1 策3 の比率テストを旧版に戻す (A/B 用)。
    let ratio_old = tunable!("ENOMOTO_HANDOFF_RATIO_OLD", 0u8, u8) != 0;
    let mut expand = ExpandState::new();
    let shift_infeas = tunable!("ENOMOTO_T_PRIMAL_SHIFT_INFEAS", 1u8, u8) != 0;

    let mut gamma: Vec<f64> = if use_devex { vec![1.0; n] } else { SteepestEdgeState::new(std).gamma }; // 最急辺 (または Devex) 重み
    let mut cost_b = vec![0.0; m]; // c_B
    let mut y = vec![0.0; m]; // y = B^-T c_B
    let mut scratch = vec![0.0; m];
    let mut d = vec![0.0; n]; // 差分更新する被約費用
    let mut alpha = vec![0.0; m]; // B^-1 A_q
    let mut rho = vec![0.0; m]; // B^-T e_r
    let mut w = vec![0.0; m]; // B^-T alpha (最急辺のみ)
    let mut pivot_row = vec![0.0; n]; // alpha_r = rho^T A の列成分
    let mut w_row = vec![0.0; n]; // w^T A の列成分
    let mut touched = vec![false; n]; // pivot_row/w_row に書き込んだ列の印
    let mut touched_cols: Vec<usize> = Vec::new(); // 書き込んだ列の一覧 (後でゼロに戻す)

    /// 比率テストでブロックしうる行の候補 (主単体法のループ と同じ)。
    struct Candidate {
        /// 基底内の行位置。
        row: usize,
        /// 正確な上下限に達するステップ長。
        exact: f64,
        /// `expand.delta` だけ緩めた上下限に達するステップ長。
        relaxed: f64,
        /// ピボット要素の絶対値。
        pivot_abs: f64,
        /// 上限側でブロックするか。
        hits_upper: bool,
    }
    let mut candidates: Vec<Candidate> = Vec::with_capacity(m);
    // 入る列の FTRAN・ピボット行の BTRAN の結果の非ゼロ行 (昇順、`kernel` から)。
    let mut alpha_rows: Vec<usize> = Vec::with_capacity(m);
    let mut rho_rows: Vec<usize> = Vec::with_capacity(m);

    let mut need_fresh = true; // 次の反復の頭で x_B と d を作り直すか
    let max_iters = max_iters_for(m, n);
    // 破綻の検出 (`ENOMOTO_T_PRIMAL_BLOWUP_GUARD`、既定 1。0 で従来どおり): 特異な基底の修復 ([`try_refactorize_repair`]) を
    // 繰り返すうちに基底の変数の値が発散し、目的値が 1e17〜1e20 に跳んだまま動かずに反復の上限まで回ることがある
    // (4 スレッドの fome13 で数十回に 1 回、1000 反復に約 12 秒で 900 秒の打ち切り。内点法の終わりの点が並列の足し算の
    // 順序で変わり、まれにその基底に当たる)。リフレッシュのたびに、(a) 目的値が有限でない・基底の変数の絶対値の最大が
    // 最初のリフレッシュの値と有限な上下限の絶対値の最大 (1 以上) の `ENOMOTO_T_PRIMAL_BLOWUP_RATIO` (1e6) 倍を超えた、(b) 修復が
    // `ENOMOTO_T_PRIMAL_REPAIR_LIMIT` (8) 回を超えた、(c) 修復の後に目的値が `ENOMOTO_T_PRIMAL_FROZEN_ITERS` (5000) 反復
    // 動かない、(d) 目的値がそれまでの最良の値から相対 1e-4 を超えて上がったことが `ENOMOTO_T_PRIMAL_RISE_LIMIT` (3) 回
    // あった、(e) 最良の目的値が `ENOMOTO_T_PRIMAL_NO_IMPROVE_ITERS` (20000) 反復改善しない、のどれかで打ち切り、
    // 呼び出し側に同じ基底からの安全モードでの解き直しを頼む
    // ([`slope_intercept_dual::mark_restart_bailout`])。
    let guard = tunable!("ENOMOTO_T_PRIMAL_BLOWUP_GUARD", 1u8, u8) != 0;
    let blowup_ratio = tunable!("ENOMOTO_T_PRIMAL_BLOWUP_RATIO", 1e6f64, f64);
    let repair_limit = tunable!("ENOMOTO_T_PRIMAL_REPAIR_LIMIT", 8usize, usize);
    let frozen_iters = tunable!("ENOMOTO_T_PRIMAL_FROZEN_ITERS", 5000usize, usize);
    let mut repairs = 0usize;
    let mut x_scale: Option<f64> = None; // 最初のリフレッシュの max|x_B| と有限な上下限の絶対値の最大
    let mut frozen: (f64, usize) = (f64::NAN, 0); // (直近の目的値, その値になった反復)
    let rise_limit = tunable!("ENOMOTO_T_PRIMAL_RISE_LIMIT", 3usize, usize);
    let no_improve_iters = tunable!("ENOMOTO_T_PRIMAL_NO_IMPROVE_ITERS", 20000usize, usize);
    let mut best: (f64, usize) = (f64::INFINITY, 0); // (これまでの最良の目的値, それを更新した反復)
    let mut rises = 0usize; // 目的値が最良の値から相対 1e-4 を超えて上がった回数
    // 計測用 (`ENOMOTO_DEBUG_PROGRESS=1`): 1000 反復ごとに経過時間・目的値・双対実行不能の列数を出す。
    let progress = env_str!("ENOMOTO_DEBUG_PROGRESS").is_some();
    let progress_t0 = std::time::Instant::now();
    // 止める行が 1 本もなく非有界と結論しそうになったら、`min_pivot` を入る列の大きさに合わせて比率テストをやり直す。係数 2e9 の行のスラックを
    // 入れると基底の列は 5e-10 しか動かず、絶対の下限では止める行が見えなくて、全部の列に有限の上下限のある問題を非有界と返していた
    // (scripts/mip_fuzz_wideint.py の種 1007439・3010883。`ENOMOTO_T_PRIMAL_RAY_FINE=0` で従来)
    let mut fine_ratio = tunable!("ENOMOTO_T_PRIMAL_RAY_FINE", 1u8, u8) == 0;
    let mut min_pivot_now: Option<f64> = None;
    for _iter in 0..max_iters {
        // 分枝限定法の LP の時刻・反復の上限 (`ExtControl`)。打ち切りは `None` (理由は `ext_stop` に記録される)
        if slope_intercept_dual::ext_primal_stop(_iter) {
            return None;
        }
        if _iter & 63 == 0 && crate::cancel::is_cancelled() {
            slope_intercept_dual::note_cancelled();
            return None; // 同時実行の相手が先に結論を出した
        }
        if progress && _iter % 1000 == 0 {
            let obj: f64 = (0..n).map(|j| std.c[j] * t.x[j]).sum();
            let ndi = (0..n)
                .filter(|&j| match t.nb_status[j] {
                    Some(NbStatus::Lower) => d[j] < -TOL && std.lb[j] < std.ub[j],
                    Some(NbStatus::Upper) => d[j] > TOL && std.lb[j] < std.ub[j],
                    Some(NbStatus::Zero) => d[j].abs() > TOL,
                    None => false,
                })
                .count();
            eprintln!("PROGRESS primal iter={_iter} t={:.1}s obj={obj:.10e} dual_infeas={ndi} bland={}", progress_t0.elapsed().as_secs_f64(), stall.bland_mode);
        }
        prof_phases::RUN_PHASE_ITERS.fetch_add(1, Relaxed);
        lc.add(dcl::PRIM + 1, 1);
        let fresh_now = need_fresh; // この反復の x_B/d が作り直したばかりの値か
        if need_fresh {
            need_fresh = false;
            let rhs = t.recompute_basics(lu);
            lc.add(dcl::PRIM + 4, 1);
            lc.add_if(dcl::PRIM + 5, kernel.fill_too_big(lu));
            if kernel.fill_too_big(lu) || t.basis_residual_norm(&rhs) > FT_RESIDUAL_TOL {
                *lu = try_refactorize_repair(std, t, Some(&*lu), &mut repairs)?;
            if repairs > 0 {
                if let Some(d) = dse.as_deref_mut() {
                    d.w.iter_mut().for_each(|v| *v = f64::NAN);
                }
            }
                t.recompute_basics(lu);
            }
            if guard {
                let obj: f64 = (0..n).map(|j| std.c[j] * t.x[j]).sum();
                let xmax = t.basis.iter().map(|&b| t.x[b].abs()).fold(0.0f64, f64::max);
                let x0 = *x_scale.get_or_insert_with(|| {
                    let bmax = (0..n).flat_map(|j| [std.lb[j], std.ub[j]]).filter(|v| v.is_finite()).fold(0.0f64, |a, v| a.max(v.abs()));
                    xmax.max(bmax).max(1.0)
                });
                let blown = !obj.is_finite() || !(xmax <= blowup_ratio * x0);
                if (obj - frozen.0).abs() > 1e-12 * (1.0 + obj.abs()) || frozen.0.is_nan() {
                    frozen = (obj, _iter);
                }
                let stuck = repairs > 0 && _iter - frozen.1 >= frozen_iters;
                // 第 2 段階の主単体法では目的値は増えない。大きく上がったなら主実行可能性が崩れて基底の組を巡回している
                // (fome13: 1.19e7 から 2.89e7 に上がり、2.89e7 と 6.84e7 を 19 万反復往復した)。
                if best.0.is_infinite() || obj < best.0 - 1e-12 * (1.0 + best.0.abs()) {
                    best = (obj, _iter);
                } else if obj > best.0 + 1e-4 * best.0.abs().max(1.0) && !primal::in_primal() {
                    rises += 1;
                    lc.add(dcl::PRIM + 8, 1);
                }
                let no_improve = _iter - best.1 >= no_improve_iters;
                lc.add_if(dcl::PRIM + 6, repairs > 0 && 2 * (_iter - frozen.1) >= frozen_iters);
                lc.add_if(dcl::PRIM + 7, 2 * (_iter - best.1) >= no_improve_iters);
                lc.add_if(dcl::PRIM + 9, blown || repairs > repair_limit || stuck || rises >= rise_limit || no_improve);
                if blown || repairs > repair_limit || stuck || rises >= rise_limit || no_improve {
                    if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
                        eprintln!("DEBUG_EXT: primal cleanup broke down at iter={_iter} (obj {obj:.3e}, best {:.3e} at iter {}, rises {rises}, max|x_B| {xmax:.3e} vs scale {x0:.3e}, repairs {repairs}, obj unchanged for {} iters) -> restart",
                            best.0, best.1, _iter - frozen.1);
                    }
                    slope_intercept_dual::mark_restart_bailout();
                    return None;
                }
            }
            for i in 0..m {
                cost_b[i] = std.c[t.basis[i]];
            }
            lu.solve_transpose_into(&cost_b, &mut scratch, &mut y);
            for j in 0..n {
                d[j] = if t.nb_status[j].is_some() { std.c[j] - sparse_dot_dense(t.column_sparse(j), &y) } else { 0.0 };
            }
        }

        expand.delta += EXPAND_TAU;
        expand.iters_since_reset += 1;
        if expand.iters_since_reset >= EXPAND_K {
            expand.iters_since_reset = 0;
            expand.delta = EXPAND_DELTA_0;
            t.expand_reset_nonbasics();
            need_fresh = true;
            continue;
        }

        // 差分更新した `d` で価格付けする (適格条件は `run_phase` の `price_one` と同じ)。
        let mut best: Option<(usize, f64, f64, f64)> = None;
        for j in 0..n {
            let Some(st) = t.nb_status[j] else { continue };
            if std.lb[j] == std.ub[j] {
                continue;
            }
            let dj = d[j];
            let (eligible, dir) = match st {
                NbStatus::Lower => (dj < -price_tol, 1.0),
                NbStatus::Upper => (dj > price_tol, -1.0),
                NbStatus::Zero => (true, if dj < 0.0 { 1.0 } else { -1.0 }),
            };
            if !(eligible && dj.abs() > price_tol) {
                continue;
            }
            if stall.bland_mode {
                if best.is_none() {
                    best = Some((j, 0.0, dir, dj));
                }
                continue;
            }
            let score = dj * dj / gamma[j].max(floor);
            if best.map_or(true, |b| score > b.1) {
                best = Some((j, score, dir, dj));
            }
        }
        let Some((enter, _, best_dir, dj_enter)) = best else {
            if fresh_now {
                return Some(Status::Optimal);
            }
            need_fresh = true;
            continue;
        };

        kernel.ftran_col(lu, t.column_sparse(enter), &mut alpha);
        // 結果の非ゼロ行 (昇順。大きな問題では FTRAN の記録から、長さ `m` の走査をしない)。
        kernel.ftran_rows_into(&alpha, &mut alpha_rows);

        // 比率テスト: EXPAND 2 パス (Gill et al. 1989)。
        //
        // cont1 策3: 旧版 (`ENOMOTO_HANDOFF_RATIO_OLD=1`) は `run_phase` の第 2 段階と同じく
        // パス 2 の窓を `exact <= alpha1 + PRIMAL_HARRIS_TOL` (ステップ長の絶対値) にしていたので、
        // 窓の中の他の行の行き過ぎが `harris * |alpha_i|` になり、`B^-1` が密で `|alpha|` が 100 級の
        // cont1 では 1e-5〜1e-3 の上下限違反を作って非基底化していた。EXPAND の緩め幅 `delta` が
        // すでに変数空間の許容幅なので、パス 2 は `exact <= alpha1` (追加の窓なし) にする
        // (他の行の行き過ぎは `delta` に収まる)。出る変数自身の行き過ぎは下の「出る変数を境界へ」で扱う。
        // 報告の案にあった「すでに外れた基底変数は戻る向きだけブロックする」(`run_phase` の第 1 段階の
        // 規則) も試したが、cont1 の引き継ぎが 2,213 → 4,123 反復に増えた (違反を深める向きで
        // ブロックしないので外れた変数がさらに外れ、最後の双対ループの仕事も増える) ので採らない。
        let self_width = std.ub[enter] - std.lb[enter];
        let init_alpha1 = if self_width.is_finite() { self_width } else { f64::INFINITY };
        candidates.clear();
        // `ENOMOTO_T_PRIMAL_REL_PIVOT=r` (既定 1e-5、0 で使わない): `|alpha_i| < r max|alpha|` の行は、ほかに出る行の候補が
        // あればピボットに取らない (irish-electricity の仕上げの引き継ぎで、絶対の下限 1e-7 だけでは小さなピボットを取って
        // 基底が特異になり、目的値が 5e25 に発散した)。ただしステップ幅 (パス 1) は全ての行で決める。以前は小さな行を
        // 候補から外していたので、その基底変数がステップを止めずに上下限を大きく外れ、主実行可能性が崩れて発散した
        // (pilot87 の 1 列を整数にした MIP の根: 目的値が 301.8 から 2e19 へ、7 万反復以上止まらない)。
        let rel_piv = tunable!("ENOMOTO_T_PRIMAL_REL_PIVOT", 1e-5f64, f64);
        let piv_floor = if rel_piv > 0.0 { rel_piv * alpha_rows.iter().map(|&i| alpha[i].abs()).fold(0.0, f64::max) } else { 0.0 };
        let min_pivot = min_pivot_now.map_or(min_pivot, |k| min_pivot.min(k * alpha_rows.iter().map(|&i| alpha[i].abs()).fold(0.0, f64::max)));
        for &i in &alpha_rows {
            let rate = -best_dir * alpha[i];
            if rate.abs() <= min_pivot {
                continue;
            }
            let var = t.basis[i];
            let val = t.x[var];
            let (bound, is_upper) = if rate < 0.0 { (std.lb[var], false) } else { (std.ub[var], true) };
            if !bound.is_finite() {
                continue;
            }
            let mut exact = (bound - val) / rate;
            let relaxed_bound = if is_upper { bound + expand.delta } else { bound - expand.delta };
            let mut relaxed = (relaxed_bound - val) / rate;
            // すでに上下限の外にある基底変数 (EXPAND の緩め幅を超えて外れたもの: 差分更新・リセット後の x_B の誤差) は、
            // 今の値を境界とみなす (`ENOMOTO_T_PRIMAL_SHIFT_INFEAS`、既定 1)。そのままでは relaxed < 0 で
            // alpha1 が負になり、パス 2 がその行を小さなピボットでも選んで最小ステップ `EXPAND_TAU / |pivot|` で大きく進み、
            // 他の基底変数を大きく外して基底も特異に近くなる (irish-electricity の仕上げの引き継ぎで |pivot| 1e-6、
            // max|alpha| 357、目的値が 2.5e6 から 3e34 へ発散した)。
            if shift_infeas && exact < 0.0 {
                exact = 0.0;
                relaxed = expand.delta / rate.abs();
            }
            candidates.push(Candidate { row: i, exact, relaxed, pivot_abs: alpha[i].abs(), hits_upper: is_upper });
        }
        let alpha1 = candidates.iter().map(|c| c.relaxed).fold(init_alpha1, f64::min);
        let window = if ratio_old { harris } else { 0.0 };
        // パス 2 の候補。相対の下限以上のピボットがあればその中から、なければ小さなピボットも含めて選ぶ
        let big_admitted = candidates.iter().any(|c| c.exact <= alpha1 + window && c.pivot_abs > piv_floor);
        let admitted = candidates.iter().filter(|c| c.exact <= alpha1 + window && (!big_admitted || c.pivot_abs > piv_floor));
        let leaving = if stall.bland_mode { admitted.min_by_key(|c| t.basis[c.row]) } else { admitted.max_by(|a, b| a.pivot_abs.total_cmp(&b.pivot_abs)) };
        let (leaving_row, leaving_hits_upper, alpha2, best_pivot_mag) = match leaving {
            Some(c) if c.pivot_abs > 0.0 => (Some(c.row), c.hits_upper, c.exact, c.pivot_abs),
            _ => (None, false, 0.0, 0.0),
        };
        let theta = match leaving_row {
            None => {
                if !alpha1.is_finite() {
                    if fresh_now && !fine_ratio {
                        fine_ratio = true;
                        min_pivot_now = Some(1e-9);
                        need_fresh = true;
                        continue;
                    }
                    if fresh_now {
                        return Some(Status::Unbounded);
                    }
                    need_fresh = true;
                    continue;
                }
                alpha1
            }
            Some(_) => alpha2.max(EXPAND_TAU / best_pivot_mag),
        };

        if (theta * dj_enter).abs() < STALL_PROGRESS_EPS {
            stall.stall_count += 1;
            lc.add_if(dcl::PRIM + 2, stall.stall_count == stall_limit / 2 + 1);
            lc.add_if(dcl::PRIM + 3, stall.stall_count == stall_limit + 1);
            if stall.stall_count > stall_limit {
                stall.bland_mode = true;
            }
        } else {
            stall.stall_count = 0;
        }

        if env_str!("ENOMOTO_DEBUG_PRIMAL_TRACE").is_some() {
            let amax = alpha_rows.iter().map(|&i| alpha[i].abs()).fold(0.0, f64::max);
            let worst = alpha_rows
                .iter()
                .map(|&i| {
                    let v = t.basis[i];
                    let xv = t.x[v] - best_dir * alpha[i] * theta;
                    (std.lb[v] - xv).max(xv - std.ub[v])
                })
                .fold(0.0, f64::max);
            let obj: f64 = (0..n).map(|j| std.c[j] * t.x[j]).sum();
            eprintln!(
                "PTRACE it={_iter} enter={enter} d={dj_enter:.3e} theta={theta:.3e} alpha1={alpha1:.3e} leave={leaving_row:?} piv={best_pivot_mag:.3e} amax={amax:.3e} nnz={} viol_after={worst:.3e} obj={obj:.10e} fresh={fresh_now} delta={:.2e}",
                alpha_rows.len(),
                expand.delta
            );
        }
        for &i in &alpha_rows {
            let var = t.basis[i];
            t.x[var] -= best_dir * alpha[i] * theta;
        }
        t.x[enter] += best_dir * theta;

        let Some(r) = leaving_row else {
            let new_status = if best_dir > 0.0 { NbStatus::Upper } else { NbStatus::Lower };
            t.nb_status[enter] = Some(new_status);
            t.x[enter] = if best_dir > 0.0 { std.ub[enter] } else { std.lb[enter] };
            continue;
        };

        // 入れ替え前の基底でピボット行 (と最急辺なら `w^T A`) を行方向に集める。
        kernel.btran_row(lu, r, &mut rho);
        if use_devex {
            kernel.btran_rows_into(&rho, &mut rho_rows);
        } else {
            // 最急辺の `w = B^-T alpha` は密なので全行を見る。
            lu.solve_transpose_into(&alpha, &mut scratch, &mut w);
            rho_rows.clear();
            rho_rows.extend(0..m);
        }
        // 双対単体法の DSE 重みの更新 (入れ替え前の基底。`rho = B^-T e_r`、`alpha = B^-1 A_q`、`tau = B^-1 rho`)
        if let Some(dse) = dse.as_deref_mut() {
            if dse_tau.len() != m {
                dse_tau.resize(m, 0.0);
            }
            lu.solve_into(&rho, &mut scratch, &mut dse_tau);
            dse.update_after_pivot(r, &alpha, &dse_tau, &rho);
        }
        for &i in &rho_rows {
            let rv = rho[i];
            let wv = if use_devex { 0.0 } else { w[i] };
            if rv.abs() <= TOL && wv.abs() <= TOL {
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
                pivot_row[j] += rv * v;
                w_row[j] += wv * v;
            }
        }

        let pivot = alpha[r];
        let theta_d = d[enter] / pivot; // 双対ステップ d_q / alpha_rq
        let gamma_q = gamma[enter];

        let leaving_var = t.basis[r];
        t.nb_status[leaving_var] = Some(if leaving_hits_upper { NbStatus::Upper } else { NbStatus::Lower });
        t.basis_pos[leaving_var] = None;
        t.basis[r] = enter;
        t.basis_pos[enter] = Some(r);
        t.nb_status[enter] = None;
        // cont1 策3: 出る変数が EXPAND の許容幅 `delta` を超えて上下限を外れたまま非基底になる
        // (すでに外れていた基底変数が出る場合や、最小ステップ `EXPAND_TAU / |pivot|` がピボットの
        // 小さい行で大きくなる場合) なら、境界に置き直して次の反復の頭で `x_B` を作り直す
        // (HiGHS の主単体法と同じく出る変数は境界に置く。`delta` 以内の外れは従来どおり
        // `expand_reset_nonbasics` に任せるので、通常の反復は変わらない)。旧版はこの値のまま
        // 非基底に残し、`expand_reset_nonbasics` も 1e-6 を超える外れは戻さないので、外れが残り続けた。
        if !ratio_old {
            let bound = if leaving_hits_upper { std.ub[leaving_var] } else { std.lb[leaving_var] };
            if (t.x[leaving_var] - bound).abs() > expand.delta {
                t.x[leaving_var] = bound;
                need_fresh = true;
            }
        }

        for &j in &touched_cols {
            if t.nb_status[j].is_some() {
                let beta = pivot_row[j] / pivot;
                if j != leaving_var {
                    d[j] -= theta_d * pivot_row[j];
                    if use_devex {
                        gamma[j] = gamma[j].max(beta * beta * gamma_q);
                    }
                }
                if !use_devex {
                    gamma[j] = (gamma[j] + beta * beta * (1.0 + gamma_q) - 2.0 * beta * w_row[j]).max(floor);
                }
            }
            pivot_row[j] = 0.0;
            w_row[j] = 0.0;
            touched[j] = false;
        }
        touched_cols.clear();
        d[leaving_var] = -theta_d;
        d[enter] = 0.0;
        if use_devex {
            gamma[leaving_var] = (gamma_q / (pivot * pivot)).max(1.0);
        }

        // FT 更新 (FTRAN/BTRAN の途中値を使う) と再分解トリガ (3)(4)(5)。残差検査 (1) はリフレッシュ時点でのみ行う。
        if kernel.update_and_check(lu, r).is_due() {
            *lu = try_refactorize_repair(std, t, Some(&*lu), &mut repairs)?;
            if repairs > 0 {
                if let Some(d) = dse.as_deref_mut() {
                    d.w.iter_mut().for_each(|v| *v = f64::NAN);
                }
            }
            need_fresh = true;
        }
    }

    Some(Status::Optimal) // 反復上限に到達 (最善努力)
}

/// `std` の構造変数を連結成分に分ける (同じ行に構造変数として現れる 2 変数を連結とみなす)。
///
/// スラック列は各行固有なので連結の判定には使わない。前処理は変数間の結合を
/// 増やさないので、前処理後の `std` で 1 回調べれば十分。
/// 成分が 1 つしかない場合、または構造変数を 1 つも含まない行 (実行不能の証拠として
/// 残された行の可能性がある) がある場合は `None`。
/// 成分と一緒に `has_row[j]` (変数 `j` が少なくとも 1 行に現れるか) も返し、
/// [`solve_std_form_decomposed`] が分割の価値を安く判定するのに使う。
fn connected_components_of_std_form(std: &StdForm) -> Option<(Vec<Vec<usize>>, Vec<bool>)> {
    let n_orig = std.n_total - std.n_rows;
    let mut dsu = crate::graph::Dsu::new(n_orig); // union-find ([`crate::graph::Dsu`])
    let mut has_row = vec![false; n_orig];

    for i in 0..std.n_rows {
        let mut first: Option<usize> = None; // この行で最初に見た構造変数
        for &(j, _) in std.rows.row(i) {
            if j >= n_orig {
                continue; // この行のスラック列
            }
            has_row[j] = true;
            match first {
                None => first = Some(j),
                Some(f) => dsu.union(f, j),
            }
        }
        // 構造変数を含まない行 (スラックのみ) は、doubleton が残した実行不能の
        // 証拠行かもしれないので、分割せず従来の一括求解に任せる。
        if first.is_none() {
            return None;
        }
    }

    let groups = dsu.groups(|_| true);
    if groups.len() <= 1 {
        return None;
    }
    Some((groups, has_row))
}

/// [`connected_components_of_std_form`] の各成分ごとに独立した [`StdForm`] を作る
/// (全成分をまとめて `O(nnz)` の 1 パスで構築)。
///
/// 各行はその構造変数が属する成分に割り当てる (1 行が 2 成分にまたがることはない)。
/// 変数は成分内の順に `0..component.len()` へ付け直し、各行には元のスラックの
/// 上下限を持つ新しいローカルなスラック列を付ける。
fn split_std_form(std: &StdForm, components: &[Vec<usize>]) -> Vec<StdForm> {
    let n_orig = std.n_total - std.n_rows;
    let mut comp_id = vec![usize::MAX; n_orig]; // 変数 → 成分番号
    let mut local_idx = vec![usize::MAX; n_orig]; // 変数 → 成分内の番号
    for (cid, comp) in components.iter().enumerate() {
        for (local_j, &orig_j) in comp.iter().enumerate() {
            comp_id[orig_j] = cid;
            local_idx[orig_j] = local_j;
        }
    }

    // 成分ごとに蓄積する行・右辺・上下限・費用。
    let mut rows_acc: Vec<Vec<Vec<(usize, f64)>>> = vec![Vec::new(); components.len()];
    let mut b_acc: Vec<Vec<f64>> = vec![Vec::new(); components.len()];
    let mut mag_acc: Vec<Vec<f64>> = vec![Vec::new(); components.len()];
    let mut lb_acc: Vec<Vec<f64>> = components.iter().map(|c| c.iter().map(|&j| std.lb[j]).collect()).collect();
    let mut ub_acc: Vec<Vec<f64>> = components.iter().map(|c| c.iter().map(|&j| std.ub[j]).collect()).collect();
    let mut c_acc: Vec<Vec<f64>> = components.iter().map(|c| c.iter().map(|&j| std.c[j]).collect()).collect();

    for i in 0..std.n_rows {
        let cid = std
            .rows
            .row(i)
            .iter()
            .find_map(|&(j, _)| if j < n_orig { Some(comp_id[j]) } else { None })
            .expect("row with no structural members must have made connected_components_of_std_form bail out already");
        let local_n = components[cid].len();
        let slack_col = local_n + rows_acc[cid].len(); // この行の成分内でのスラック列番号
        let mut row: Vec<(usize, f64)> = Vec::with_capacity(std.rows.row(i).len());
        let (mut slack_lb, mut slack_ub) = (0.0, 0.0);
        for &(j, v) in std.rows.row(i) {
            if j < n_orig {
                debug_assert_eq!(comp_id[j], cid, "row split across two components");
                row.push((local_idx[j], v));
            } else {
                row.push((slack_col, v));
                slack_lb = std.lb[j];
                slack_ub = std.ub[j];
            }
        }
        rows_acc[cid].push(row);
        b_acc[cid].push(std.b[i]);
        if let Some(&g) = std.b_tol.get(i) {
            mag_acc[cid].push(g);
        }
        lb_acc[cid].push(slack_lb);
        ub_acc[cid].push(slack_ub);
        c_acc[cid].push(0.0);
    }

    let mut result = Vec::with_capacity(components.len());
    for cid in 0..components.len() {
        let local_n = components[cid].len();
        let rows = std::mem::take(&mut rows_acc[cid]);
        let n_rows = rows.len();
        let n_total = local_n + n_rows;
        let (rows, cols) = freeze_std_matrices(&rows, n_total);
        result.push(StdForm {
            n_total,
            n_rows,
            c: std::mem::take(&mut c_acc[cid]),
            rows,
            cols,
            b: std::mem::take(&mut b_acc[cid]),
            lb: std::mem::take(&mut lb_acc[cid]),
            ub: std::mem::take(&mut ub_acc[cid]),
            b_tol: std::mem::take(&mut mag_acc[cid]),
            tags: None,
            off: ObjOffset {
                on: std.off.on,
                cols: components[cid].iter().filter_map(|&j| std.off.cols.get(j).copied()).collect(),
                rest: std.off.rest,
                split: true,
            },
        });
    }
    result
}

/// 前処理済みの `StdForm` を [`slope_intercept_dual::solve_slope_intercept_dual`] で解く。
///
/// [`connected_components_of_std_form`] が「実質的な」成分 (2 変数以上、または行に
/// 現れる 1 変数) を 2 つ以上見つけたときだけ成分ごとに分けて解き、元の変数番号で
/// 1 つの [`SimplexResult`] に組み立てる (状態の合成は [`combine_component_statuses`])。
/// どれかの成分が [`PARALLEL_COMPONENT_MIN_VARS`] 以上なら rayon で並列に解く。
/// 行を持たない孤立変数だけを切り出しても利益がない (かえって遅く、ピボット経路も
/// 変わる) ので、その場合は分割せず一括で解く。傾き・切片二段解法が `None` を返したら
/// [`Status::NotSolved`] とする。
fn solve_std_form_decomposed(std: &StdForm, opts: &crate::types::LpOptions) -> SimplexResult {
    // 1 つの標準形を傾き・切片二段解法で解く (諦めたら NotSolved)。
    let solve_one = |s: &StdForm| {
        dualize::solve(s, opts)
            .or_else(|| sifting::solve(s, opts))
            .or_else(|| slope_intercept_dual::solve_slope_intercept_dual(s, opts))
            .unwrap_or(SimplexResult { status: Status::NotSolved, x: None })
    };

    let Some((components, has_row)) = connected_components_of_std_form(std) else {
        return solve_one(std);
    };
    // 実質的な成分の数 (2 変数以上か、行に現れる 1 変数)。
    let real_components = components.iter().filter(|c| c.len() > 1 || has_row[c[0]]).count();
    if real_components <= 1 {
        return solve_one(std);
    }

    solve_split(std, &components, solve_one)
}

/// 独立な成分 `items` を `f` で並列に解き、結果を同じ順で返す (`sizes` は成分の大きさの目安。大きい順に配る)。
///
/// rayon の仕事として配ると、成分の中の並列処理 (内点法の分解など) の待ち時間に同じスレッドが別の成分の求解を丸ごと
/// 入れ子で実行しうる (仕事の盗み)。そのとき求解単位のスレッドローカルの状態 (warm start の LU・解き直しの印など) が
/// 書き換えられる危険がある。
/// 既定は rayon の `par_iter` (打ち切りのトークン `crate::cancel` を各成分に引き継ぐ)。試験用 `ENOMOTO_T_SPLIT_DEDICATED=1`
/// では今のプールのスレッド数 `T` のうち `k = min(T, 成分の数)` 本の専用のスレッドを立て、それぞれに `T / k` 本の
/// 専用の rayon のプールを持たせて、成分を 1 つずつ取り出して解く (成分の中の並列はそのプールの中だけで行うので、
/// 別の成分の求解が入れ子で入り込まない)。fome13 の止まる不具合の真の原因は METIS の同時呼び出しで (`kkt::metis_ordering`)、
/// それを直した後の比較 (4 スレッド・Mittelmann 10 問) では専用の方式は幾何平均 1.002 倍、cygnet (4 成分) で 1.19 倍遅い
/// (先に終わった成分のスレッドが残りの成分を手伝えない) ので既定にしない。入れ子でのスレッドローカルの書き換えには、
/// warm start の LU の検算 (`slope_intercept_dual::warm_lu_matches`) と解き直しの印の保護で備える。
fn par_components<T: Sync, R: Send>(items: &[T], sizes: &[usize], f: impl Fn(&T) -> R + Sync) -> Vec<R> {
    let token = crate::cancel::current();
    let deadline = crate::cancel::deadline();
    // `ENOMOTO_MIP_SUBMIP_HALT`: 止める合図も各成分のスレッドに引き継ぐ (既定では何もしない)
    let ih = crate::cancel::inherit();
    if tunable!("ENOMOTO_T_SPLIT_DEDICATED", 0u8, u8) == 0 {
        use rayon::prelude::*;
        return items.par_iter().map(|it| crate::cancel::with_deadline(deadline, || crate::cancel::with_token(token.clone(), || ih.clone().run(|| f(it))))).collect();
    }
    par_components_dedicated(items, sizes, rayon::current_num_threads().max(1), f)
}

/// [`par_components`] の専用のスレッドの形 (`ENOMOTO_T_SPLIT_DEDICATED=1`): `total` 本のうち `k = min(total, 成分の数)` 本の専用のスレッドを立て、
/// それぞれに `total / k` 本の専用の rayon のプールを持たせて、成分を大きい順に 1 つずつ取り出して解く (結果は `items` と同じ順)。
/// 成分の中の並列はそのプールの中だけで行うので、別の成分の求解が入れ子で入り込まない (スレッドローカルの状態を持つ MIP の成分の求解
/// (`crate::mip::compsplit`) もこれで並べる)。打ち切りのトークン・期限・止める合図は各スレッドに引き継ぐ。
pub(crate) fn par_components_dedicated<T: Sync, R: Send>(items: &[T], sizes: &[usize], total: usize, f: impl Fn(&T) -> R + Sync) -> Vec<R> {
    let token = crate::cancel::current();
    let deadline = crate::cancel::deadline();
    let ih = crate::cancel::inherit();
    let total = total.max(1);
    let k = total.min(items.len());
    if k <= 1 {
        return items.iter().map(&f).collect();
    }
    // 大きい成分から配る (最後に大きな成分が 1 つだけ残って他のスレッドが遊ぶのを減らす)。
    let mut order: Vec<usize> = (0..items.len()).collect();
    order.sort_by_key(|&i| std::cmp::Reverse(sizes.get(i).copied().unwrap_or(0)));
    let next = std::sync::atomic::AtomicUsize::new(0);
    let slots: Vec<std::sync::Mutex<Option<R>>> = (0..items.len()).map(|_| std::sync::Mutex::new(None)).collect();
    std::thread::scope(|sc| {
        for w in 0..k {
            // スレッド数を k 本に分ける (余りは先頭のスレッドに 1 本ずつ)。
            let p = total / k + usize::from(w < total % k);
            let (token, next, slots, order, f, ih) = (token.clone(), &next, &slots, &order, &f, &ih);
            std::thread::Builder::new()
                .name(format!("enomoto-c{w}"))
                .spawn_scoped(sc, move || {
                    let run = || loop {
                        let t = next.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                        let Some(&i) = order.get(t) else { break };
                        let r = crate::cancel::with_deadline(deadline, || crate::cancel::with_token(token.clone(), || ih.clone().run(|| f(&items[i]))));
                        *slots[i].lock().unwrap() = Some(r);
                    };
                    match rayon::ThreadPoolBuilder::new().num_threads(p).thread_name(move |j| format!("enomoto-c{w}-{j}")).build() {
                        Ok(pool) => pool.install(run),
                        Err(_) => run(),
                    }
                })
                .expect("failed to spawn a component thread");
        }
    });
    slots.into_iter().map(|m| m.into_inner().unwrap().expect("every component is solved")).collect()
}

/// 前処理後の標準形を解く入口。独立な成分への分割はここで 1 回だけ行い ([`presolved_groups`])、組ごとに解き方を
/// 割り振る ([`solve_block`]): auto で行数が `ENOMOTO_T_RACE_MIN_ROWS` 以上の組は傾き・切片双対二段解法と内点法 +
/// クロスオーバーの同時実行、それ以外は選ばれた 1 つのエンジン。各エンジンの中では分割し直さない。
///
/// 同時実行する組が 2 つ以上なら、二段解法と内点法の 2 つの側が組の一覧を手分けして解き、組ごとに先着を採る
/// ([`race::solve_race_groups`]。組ごとに全スレッドのプールを作って並べると CPU 数を超える)。同時実行しない組は、
/// どれかが [`PARALLEL_COMPONENT_MIN_VARS`] 以上なら rayon で並列に解く。
fn solve_presolved(std: StdForm, opts: &crate::types::LpOptions) -> SimplexResult {
    let Some(groups) = presolved_groups(&std, opts) else {
        return solve_block(std, opts);
    };
    let n_orig = std.n_total - std.n_rows;
    let subs = split_std_form(&std, &groups);
    drop(std);
    if opts.auto_alt {
        // `ENOMOTO_LP_ALT1T`: 1 スレッドなので組を順に解く
        let results = subs.into_iter().map(|s| solve_block(s, opts)).collect();
        return assemble_split(n_orig, &groups, results);
    }
    let races: Vec<bool> = subs.iter().map(|s| block_races(s, opts)).collect();
    let mut results: Vec<Option<SimplexResult>> = (0..subs.len()).map(|_| None).collect();
    // 同時実行しない組 (並列に解く)。
    let plain: Vec<(usize, &StdForm)> = subs.iter().enumerate().filter(|&(k, _)| !races[k]).collect();
    // 試験用 `ENOMOTO_T_SPLIT_SEQ=1`: 成分を並列に解かない (成分の中の並列はそのまま。成分どうしの干渉の切り分け用)。
    let use_parallel = plain.iter().any(|&(k, _)| groups[k].len() >= PARALLEL_COMPONENT_MIN_VARS) && tunable!("ENOMOTO_T_SPLIT_SEQ", 0u8, u8) == 0;
    let plain_results: Vec<(usize, SimplexResult)> = if use_parallel {
        let sizes: Vec<usize> = plain.iter().map(|&(_, s)| s.cols.nnz()).collect();
        par_components(&plain, &sizes, |&(k, s)| (k, solve_one_engine(s, opts)))
    } else {
        plain.iter().map(|&(k, s)| (k, solve_one_engine(s, opts))).collect()
    };
    for (k, r) in plain_results {
        results[k] = Some(r);
    }
    // 同時実行する組: 1 組なら普通の同時実行、2 組以上なら 2 つの側が組の一覧を手分けして解く ([`race::solve_race_groups`])。
    let race_idx: Vec<usize> = (0..subs.len()).filter(|&k| races[k]).collect();
    if race_idx.len() == 1 {
        let k = race_idx[0];
        let s = subs.into_iter().nth(k).expect("racing group exists");
        results[k] = Some(solve_block(s, opts));
    } else if race_idx.len() > 1 {
        let mut subs: Vec<Option<StdForm>> = subs.into_iter().map(Some).collect();
        let racing: Vec<std::sync::Arc<StdForm>> = race_idx.iter().map(|&k| std::sync::Arc::new(subs[k].take().expect("racing group exists"))).collect();
        for (k, r) in race_idx.iter().zip(race::solve_race_groups(racing, *opts)) {
            results[*k] = Some(r);
        }
    }
    let results: Vec<SimplexResult> = results.into_iter().map(|r| r.expect("every group is solved")).collect();
    assemble_split(n_orig, &groups, results)
}

/// 前処理後の標準形を分ける組。分けないなら `None`。二段解法 (auto を含む) は実質的な成分 (2 変数以上か、行に現れる
/// 1 変数) が 2 つ以上なら成分ごと ([`solve_std_form_decomposed`] と同じ)、内点法 + クロスオーバーは
/// [`ipm_crossover_split_groups`] の組 (大きな成分は 1 つずつ、小さな成分はまとめる)。
fn presolved_groups(std: &StdForm, opts: &crate::types::LpOptions) -> Option<Vec<Vec<usize>>> {
    if opts.ipm_crossover && !opts.auto_race {
        if tunable!("ENOMOTO_T_IPM_STAGED", 0u8, u8) != 0 {
            return None;
        }
        return ipm_crossover_split_groups(std);
    }
    let (components, has_row) = connected_components_of_std_form(std)?;
    let real_components = components.iter().filter(|c| c.len() > 1 || has_row[c[0]]).count();
    (real_components > 1).then_some(components)
}

/// 組 `std` を同時実行で解くか (auto でスレッドが 2 本以上、かつ行数が `ENOMOTO_T_RACE_MIN_ROWS` (既定 0) 以上)。
fn block_races(std: &StdForm, opts: &crate::types::LpOptions) -> bool {
    opts.auto_race && std.n_rows >= tunable!("ENOMOTO_T_RACE_MIN_ROWS", RACE_MIN_ROWS, usize)
}

/// 1 つの組 (分けない問題全体を含む) を、[`block_races`] なら同時実行で、そうでなければ選ばれたエンジンで解く。
fn solve_block(std: StdForm, opts: &crate::types::LpOptions) -> SimplexResult {
    if opts.auto_alt {
        // `ENOMOTO_LP_ALT1T`: 1 スレッドで二段解法と内点法 + クロスオーバーを交互に進める
        return race::solve_alternate(std::sync::Arc::new(std), *opts);
    }
    if block_races(&std, opts) {
        // 大きな組: 傾き・切片双対二段解法と内点法 + クロスオーバーを同時に解き、先に結論を出した側を採る。
        race::solve_race(std::sync::Arc::new(std), *opts)
    } else {
        solve_one_engine(&std, opts)
    }
}

/// 変数の組 `groups` (互いに行を共有しない) ごとに `std` を分けて `solve_one` で解き、元の変数番号で
/// 1 つの [`SimplexResult`] に組み立てる。どれかの組が [`PARALLEL_COMPONENT_MIN_VARS`] 以上なら rayon で並列に解く。
fn solve_split(std: &StdForm, groups: &[Vec<usize>], solve_one: impl Fn(&StdForm) -> SimplexResult + Sync) -> SimplexResult {
    let sub_std_forms = split_std_form(std, groups);
    let use_parallel = groups.iter().any(|c| c.len() >= PARALLEL_COMPONENT_MIN_VARS) && tunable!("ENOMOTO_T_SPLIT_SEQ", 0u8, u8) == 0; // rayon で並列に解くか (試験用 `ENOMOTO_T_SPLIT_SEQ=1` で並列にしない)
    let results: Vec<SimplexResult> = if use_parallel {
        // 試験用 `ENOMOTO_T_SPLIT_INNER_SEQ=1`: 大きな組の数がスレッド数以上なら、外側の並列でスレッドが埋まるので、
        // 組の中の分解 (内点法の正規方程式) は並列にしない (入れ子の並列の分割・同期の手間と、待ち合わせ中に別の組の
        // 仕事を盗んで組の進み方がばらつくのを避ける)。
        let n_big = groups.iter().filter(|c| c.len() >= PARALLEL_COMPONENT_MIN_VARS).count();
        let inner_seq = tunable!("ENOMOTO_T_SPLIT_INNER_SEQ", 0u8, u8) != 0 && n_big >= rayon::current_num_threads();
        let sizes: Vec<usize> = sub_std_forms.iter().map(|s| s.cols.nnz()).collect();
        par_components(&sub_std_forms, &sizes, |s| crate::interior_point::kkt::with_inner_seq(inner_seq, || solve_one(s)))
    } else {
        sub_std_forms.iter().map(&solve_one).collect()
    };
    assemble_split(std.n_total - std.n_rows, groups, results)
}

/// 組ごとの結果 `results` (`groups` と同じ順) を、元の変数番号 (`n_orig` 個) の 1 つの [`SimplexResult`] にまとめる。
fn assemble_split(n_orig: usize, groups: &[Vec<usize>], results: Vec<SimplexResult>) -> SimplexResult {
    let status = combine_component_statuses(results.iter().map(|r| &r.status));
    if status != Status::Optimal {
        return SimplexResult { status, x: None };
    }
    let mut x = vec![0.0; n_orig];
    for (result, component) in results.iter().zip(groups.iter()) {
        let sub_x = result.x.as_ref().expect("Optimal result must carry x");
        for (local_j, &orig_j) in component.iter().enumerate() {
            x[orig_j] = sub_x[local_j];
        }
    }
    SimplexResult { status: Status::Optimal, x: Some(x) }
}

/// 内点法 + クロスオーバーで解くときの組 (fome13 = dfl001 の 8 個の直和など): 変数が `ENOMOTO_T_XO_SPLIT_MIN_VARS`
/// (既定 [`XO_SPLIT_MIN_VARS`]) 以上の成分は 1 つずつ、それより小さい成分はまとめて 1 つ (小さな内点法を数多く解く
/// 手間を避ける)。分けられる組が 2 つ未満なら `None`。
fn ipm_crossover_split_groups(std: &StdForm) -> Option<Vec<Vec<usize>>> {
    let min_vars = tunable!("ENOMOTO_T_XO_SPLIT_MIN_VARS", XO_SPLIT_MIN_VARS, usize);
    if min_vars == 0 {
        return None;
    }
    let (components, _) = connected_components_of_std_form(std)?;
    let mut groups: Vec<Vec<usize>> = Vec::new();
    let mut rest: Vec<usize> = Vec::new();
    for c in components {
        if c.len() >= min_vars {
            groups.push(c);
        } else {
            rest.extend(c);
        }
    }
    if groups.is_empty() || (groups.len() == 1 && rest.is_empty()) {
        return None;
    }
    if !rest.is_empty() {
        rest.sort_unstable();
        groups.push(rest);
    }
    crate::phase_timing::record("xo_split_groups", groups.len() as f64);
    Some(groups)
}

/// 独立な成分それぞれの状態から問題全体の状態を決める。
///
/// 1 つでも `Infeasible` なら全体も `Infeasible`。そうでなく有限最適解のない成分
/// (`InfeasibleOrUnbounded`/`Unbounded`) があれば全体も有限最適解なし。ただし全体を
/// `Unbounded` とするには他の成分が実行可能である必要があるので、`NotSolved` と
/// `Unbounded` が混在すれば `InfeasibleOrUnbounded`。全成分が `Optimal` なら `Optimal`。
fn combine_component_statuses<'a>(statuses: impl Iterator<Item = &'a Status>) -> Status {
    let (mut infeasible, mut infeasible_or_unbounded, mut unbounded, mut not_solved) = (false, false, false, false);
    for s in statuses {
        match s {
            Status::Infeasible => infeasible = true,
            Status::InfeasibleOrUnbounded => infeasible_or_unbounded = true,
            Status::Unbounded => unbounded = true,
            Status::NotSolved | Status::TimeLimit | Status::NodeLimit | Status::MemoryLimit => not_solved = true,
            Status::Optimal => {}
        }
    }
    if infeasible {
        Status::Infeasible
    } else if infeasible_or_unbounded || (unbounded && not_solved) {
        Status::InfeasibleOrUnbounded
    } else if unbounded {
        Status::Unbounded
    } else if not_solved {
        Status::NotSolved
    } else {
        Status::Optimal
    }
}

/// 双対最急辺 (DSE) 重み (Forrest & Goldfarb 1992、式は Huangfu & Hall
/// arXiv:1503.01889 §2.2.1/2.2.3)。
///
/// 基底の行 `i` について `w[i] = ||e_i^T B^-1||^2`。`chuzr` (出る行の選択) は
/// 主実行不能な行のうち `delta_i^2 / w[i]` が最大の行を選ぶ。
struct DseState {
    /// 行ごとの DSE 重み (長さ m)。
    w: Vec<f64>,
    /// 重み更新を rayon で並列化するか (構築時に `m > RAYON_SIZE_THRESHOLD` で決める)。
    use_parallel: bool,
    /// 未知 (`NaN`) の重みを、要る行だけ後で埋めるか ([`Self::need`])。`Some` なら `w` に `NaN` が残りうる
    lazy: Option<Box<LazyDse>>,
}

/// [`DseState::need`] の作業領域 (長さ m の作業ベクトルは最初に要るときに作る)。
struct LazyDse {
    work: Option<(sparse_lu::UnitBtranWork, Vec<f64>, Vec<f64>)>,
    /// 検査 `ENOMOTO_MIP_DSE_LAZY=check`: 出発の基底で全部の行を作り、同じ更新をしてきた重み
    shadow: Option<DseState>,
}

/// 検査 `ENOMOTO_MIP_DSE_LAZY=check` の数え: [後で埋めた重みを照合した行, 相対差が 1e-6 を超えた行, 相対差の最大 (1e-12 単位)]
pub(crate) static DSE_LAZY_CHECK: [std::sync::atomic::AtomicU64; 3] = [const { std::sync::atomic::AtomicU64::new(0) }; 3];

/// `ENOMOTO_MIP_DSE_LAZY` の数え ([`DseState::need`]、`ENOMOTO_MIP_LOG` で印字): [後回しにした求解, その始めに未知だった行 (前の求解から未知のまま引き継いだ行も重ねて数える), 後で埋めた行]
pub(crate) static DSE_LAZY_STATS: [std::sync::atomic::AtomicU64; 3] = [const { std::sync::atomic::AtomicU64::new(0) }; 3];

/// `ENOMOTO_MIP_DSE_LAZY` (2026-12-29 から `t` が既定、`=0` で切。利用者の承認、HEAD5 経由。analysis/dselazy_20261225・noinc5_20261227 の 4 節):
/// 出発の基底の厳密な DSE 重みを全部の行で作らず、行が実行不能になって離基の候補に入ったときに、そのときの基底で作る。
/// `t`・`tcheck` (照合つき) は双子の LP の後に本体で仕上げる求解 ([`DseLazyScope`]) の中だけ、`1`・`check` は全部の求解。
fn dse_lazy_mode() -> u8 {
    static V: std::sync::OnceLock<u8> = std::sync::OnceLock::new();
    *V.get_or_init(|| match env_def!("ENOMOTO_MIP_DSE_LAZY", "t") {
        None => 0,
        _ if !dse_exact_sparse() => 0,
        Some("t" | "tcheck") => 1,
        Some(_) => 2,
    })
}

thread_local! {
    static DSE_LAZY_SCOPE: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// 今の求解で重みを後回しにするか ([`dse_lazy_mode`])。
fn dse_lazy_on() -> bool {
    match dse_lazy_mode() {
        0 => false,
        1 => DSE_LAZY_SCOPE.with(|c| c.get()),
        _ => true,
    }
}

/// 置いてから落とすまで、このスレッドの求解を「双子の後の仕上げ」とみなす ([`dse_lazy_mode`] の `t`)。
/// 外に出た後に残った未知の重みは、次の求解の始めに `DseState::fill_missing` が全部埋める。
struct DseLazyScope(bool);

impl DseLazyScope {
    fn new() -> Self {
        DseLazyScope(DSE_LAZY_SCOPE.with(|c| c.replace(true)))
    }
}

impl Drop for DseLazyScope {
    fn drop(&mut self) {
        DSE_LAZY_SCOPE.with(|c| c.set(self.0));
    }
}

impl DseState {
    /// 初期基底 (符号付き単位行列) に対する重み `w[i] = 1` で作る。
    fn new(m: usize) -> Self {
        DseState { w: vec![1.0; m], use_parallel: m > RAYON_SIZE_THRESHOLD, lazy: None }
    }

    /// 与えた重みで作る (前回の求解の最後の重みを引き継ぐとき)。
    fn from_weights(w: Vec<f64>) -> Self {
        let m = w.len();
        DseState { w, use_parallel: m > RAYON_SIZE_THRESHOLD, lazy: None }
    }

    /// 全部の行の重みを未知にして始める (`ENOMOTO_MIP_DSE_LAZY`)。離基行の候補にする前に [`Self::need`] を呼ぶこと。
    fn unknown(m: usize, lu: &sparse_lu::FtLu) -> Self {
        let mut s = Self::from_weights(vec![f64::NAN; m]);
        s.defer(lu);
        s
    }

    /// 未知 (`NaN`) の行を [`Self::fill_missing`] で全部埋める代わりに、[`Self::need`] で要る行だけ埋めることにする。
    fn defer(&mut self, lu: &sparse_lu::FtLu) {
        let shadow = matches!(env_str!("ENOMOTO_MIP_DSE_LAZY"), Some("check" | "tcheck")).then(|| {
            let mut t = Self::from_weights(self.w.clone());
            t.fill_missing(lu);
            t
        });
        use std::sync::atomic::Ordering::Relaxed;
        DSE_LAZY_STATS[0].fetch_add(1, Relaxed);
        DSE_LAZY_STATS[1].fetch_add(self.w.iter().filter(|v| v.is_nan()).count() as u64, Relaxed);
        self.lazy = Some(Box::new(LazyDse { work: None, shadow }));
    }

    /// `rows` のうち重みが未知の行を、今の基底の厳密な値 `||B^-T e_i||^2` で埋める。`lu` は今の基底の分解 (FT 更新があってもよい)。
    ///
    /// DSE の更新式は厳密な重みを厳密な重みに移すので、出発の基底で全部の行を作って更新してきた値と、数学的には同じ値になる
    /// (違うのは丸めと、下限 `STEEPEST_EDGE_FLOOR` をかける時点だけ)。離基行の選択が読むのは実行不能な行の重みだけなので、
    /// 候補に入らない行の重みは最後まで作らなくてよい。期限を過ぎたら、残りの行は [`Self::from_basis_sparse`] と同じく 1 にする。
    fn need(&mut self, lu: &sparse_lu::FtLu, rows: &[usize]) {
        let Some(lz) = self.lazy.as_mut() else { return };
        if rows.iter().all(|&i| !self.w[i].is_nan()) {
            return;
        }
        let m = self.w.len();
        let _tick = DseTickGuard::new(lu);
        let floor = tunable!("ENOMOTO_T_STEEPEST_EDGE_FLOOR", STEEPEST_EDGE_FLOOR, f64);
        let past = dse_past_deadline_fn();
        let (work, out, et) = lz.work.get_or_insert_with(|| (sparse_lu::UnitBtranWork::new(m), vec![0.0; m], vec![0.0; m]));
        let (mut filled, mut stop) = (0u64, false);
        for &i in rows {
            if !self.w[i].is_nan() {
                continue;
            }
            stop = stop || (filled & 31 == 0 && past());
            self.w[i] = if stop { 1.0 } else { dse_exact_row_sparse(lu, i, out, et, work).0.max(floor) };
            filled += 1;
            if let Some(sh) = lz.shadow.as_ref().filter(|_| !stop) {
                use std::sync::atomic::Ordering::Relaxed;
                let d = (self.w[i] - sh.w[i]).abs() / self.w[i].max(sh.w[i]);
                DSE_LAZY_CHECK[0].fetch_add(1, Relaxed);
                DSE_LAZY_CHECK[1].fetch_add((d > 1e-6) as u64, Relaxed);
                DSE_LAZY_CHECK[2].fetch_max((d * 1e12) as u64, Relaxed);
            }
        }
        DSE_LAZY_STATS[2].fetch_add(filled, std::sync::atomic::Ordering::Relaxed);
    }

    /// 行 `i` の重みが未知か。
    #[inline]
    fn is_unknown(&self, i: usize) -> bool {
        self.lazy.is_some() && self.w[i].is_nan()
    }

    /// 基底の行 `i` の現在の重み。
    #[inline]
    fn weight(&self, i: usize) -> f64 {
        self.w[i]
    }

    /// 任意の (分解済みの) 基底に対する正確な重みを計算する。行 `i` ごとに BTRAN
    /// (`B^T z = e_i`) を 1 回行い `w[i] = ||z||^2` とする (計 m 回)。`lu` は重みを
    /// 求めたい基底の分解でなければならない (`slope_intercept_dual` は再分解の直後に呼ぶ)。
    fn from_basis(m: usize, lu: &sparse_lu::FtLu) -> Self {
        let _tk = crate::mip::tkscan::span2("dse");
        // `ENOMOTO_DSE_EXACT_SPARSE` (analysis/nodelp2_20261107.md、既定で使う。`=0` で下の従来の経路): 行ごとの BTRAN を反復の中と同じ超疎の
        // 単位 BTRAN ([`sparse_lu::FtLu::solve_transpose_unit_work`]) で行い、ノルムは非零の位置だけで足す (HiGHS の
        // `HEkk::computeDualSteepestEdgeWeight` と同じ形)。既定の経路は行ごとに密な掃引と長さ m の走査をするので m 回で O(m^2) 以上かかる
        let t0 = std::time::Instant::now();
        let r = Self::from_basis_inner(m, lu);
        DSE_EXACT_STATS[0].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
        DSE_EXACT_STATS[1].fetch_add(t0.elapsed().as_micros() as u64, std::sync::atomic::Ordering::Relaxed);
        DSE_EXACT_STATS[2].fetch_add(m as u64, std::sync::atomic::Ordering::Relaxed);
        r
    }

    fn from_basis_inner(m: usize, lu: &sparse_lu::FtLu) -> Self {
        if dse_exact_sparse() {
            let s = Self::from_basis_sparse(m, lu);
            // 検査 `ENOMOTO_DSE_EXACT_SPARSE=check`: 密な版と比べ、相対差の最大を記録する (1e-9 単位の整数)
            if env_str!("ENOMOTO_DSE_EXACT_SPARSE") == Some("check") && lu.update_count() == 0 {
                let mut scratch = vec![0.0; m];
                let mut z = vec![0.0; m];
                let floor = tunable!("ENOMOTO_T_STEEPEST_EDGE_FLOOR", STEEPEST_EDGE_FLOOR, f64);
                let mut worst = 0.0f64;
                for i in 0..m {
                    lu.solve_transpose_unit_into(i, &mut scratch, &mut z);
                    let d = z.iter().map(|&v| v * v).sum::<f64>().max(floor);
                    worst = worst.max((d - s.w[i]).abs() / d.abs().max(1e-300));
                }
                DSE_EXACT_STATS[3].fetch_max((worst * 1e9).min(u64::MAX as f64 / 2.0) as u64, std::sync::atomic::Ordering::Relaxed);
            }
            return s;
        }
        let mut w = vec![1.0; m];
        let mut scratch = vec![0.0; m];
        let mut z = vec![0.0; m];
        // 疎な単位ベクトル BTRAN は更新なしの分解でのみ正確なので、更新済みなら
        // 通常の密な BTRAN を使う。
        let past = dse_past_deadline_fn();
        if lu.update_count() == 0 {
            for i in 0..m {
                if i & 31 == 0 && past() {
                    break;
                }
                lu.solve_transpose_unit_into(i, &mut scratch, &mut z);
                let norm_sq: f64 = z.iter().map(|&v| v * v).sum();
                w[i] = norm_sq.max(tunable!("ENOMOTO_T_STEEPEST_EDGE_FLOOR", STEEPEST_EDGE_FLOOR, f64));
            }
        } else {
            for i in 0..m {
                if i & 31 == 0 && past() {
                    break;
                }
                lu.solve_transpose_unit(i, &mut scratch, &mut z);
                let norm_sq: f64 = z.iter().map(|&v| v * v).sum();
                w[i] = norm_sq.max(tunable!("ENOMOTO_T_STEEPEST_EDGE_FLOOR", STEEPEST_EDGE_FLOOR, f64));
            }
        }
        DseState { w, use_parallel: m > RAYON_SIZE_THRESHOLD, lazy: None }
    }

    /// [`Self::from_basis`] の超疎の版 (`ENOMOTO_DSE_EXACT_SPARSE`)。FT 更新のある分解でも使える。
    fn from_basis_sparse(m: usize, lu: &sparse_lu::FtLu) -> Self {
        let _tick = DseTickGuard::new(lu);
        let tk0 = lu.synth_tick();
        let floor = tunable!("ENOMOTO_T_STEEPEST_EDGE_FLOOR", STEEPEST_EDGE_FLOOR, f64);
        let mut w = vec![1.0; m];
        let mut out = vec![0.0; m];
        let mut et = vec![0.0; m];
        let mut work = sparse_lu::UnitBtranWork::new(m);
        let (mut nnz, mut hyper) = (0u64, 0u64);
        let past = dse_past_deadline_fn();
        for i in 0..m {
            // 期限を過ぎたら残りの行は単位重みのまま返す ([`dse_past_deadline_fn`])
            if i & 31 == 0 && past() {
                break;
            }
            let (norm_sq, nz, hy) = dse_exact_row_sparse(lu, i, &mut out, &mut et, &mut work);
            nnz += nz as u64;
            hyper += hy as u64;
            w[i] = norm_sq.max(floor);
        }
        DSE_EXACT_STATS[4].fetch_add(nnz, std::sync::atomic::Ordering::Relaxed);
        DSE_EXACT_STATS[5].fetch_add(hyper, std::sync::atomic::Ordering::Relaxed);
        // 試作 `ENOMOTO_MIP_DSE_COST`: 1 行あたりの手間 (LU の決定的な数え × その重み) を残す (次の作り直しの見積り)
        if m > 0 {
            let d = lu.synth_tick().saturating_sub(tk0) as f64 * crate::ticks::weight(crate::ticks::LU);
            DSE_INIT_TICKS_PER_ROW.with(|c| c.set(Some(d / m as f64)));
        }
        DseState { w, use_parallel: m > RAYON_SIZE_THRESHOLD, lazy: None }
    }

    /// [`Self::from_basis`] と同じだが、`stop` が真を返したら途中でやめて `None` を返す (32 行ごとに見る)。
    /// 試作 `ENOMOTO_MIP_BG_CUTS_DSE=rw` (裏のカットの写しの根の LP): 行の多い問題 (uccase12・neos-4763324-toguru) では
    /// 行ごとの BTRAN だけで数十秒かかり、止めの合図・期限を見ないので時間の上限を大きく超えていた (analysis/bg_lp_work_20261102.md)
    fn from_basis_stoppable(m: usize, lu: &sparse_lu::FtLu, stop: &dyn Fn() -> bool) -> Option<Self> {
        let mut w = vec![1.0; m];
        let mut scratch = vec![0.0; m];
        let mut z = vec![0.0; m];
        let floor = tunable!("ENOMOTO_T_STEEPEST_EDGE_FLOOR", STEEPEST_EDGE_FLOOR, f64);
        let fresh = lu.update_count() == 0;
        if dse_exact_sparse() {
            let _tick = DseTickGuard::new(lu);
            let mut out = vec![0.0; m];
            let mut et = vec![0.0; m];
            let mut work = sparse_lu::UnitBtranWork::new(m);
            for i in 0..m {
                if i & 31 == 0 && stop() {
                    return None;
                }
                w[i] = dse_exact_row_sparse(lu, i, &mut out, &mut et, &mut work).0.max(floor);
            }
            return Some(DseState { w, use_parallel: m > RAYON_SIZE_THRESHOLD, lazy: None });
        }
        for i in 0..m {
            if i & 31 == 0 && stop() {
                return None;
            }
            if fresh {
                lu.solve_transpose_unit_into(i, &mut scratch, &mut z);
            } else {
                lu.solve_transpose_unit(i, &mut scratch, &mut z);
            }
            let norm_sq: f64 = z.iter().map(|&v| v * v).sum();
            w[i] = norm_sq.max(floor);
        }
        Some(DseState { w, use_parallel: m > RAYON_SIZE_THRESHOLD, lazy: None })
    }

    /// 重みが `NaN` (未知) の行だけ、[`Self::from_basis`] と同じ BTRAN でその基底の厳密な値にする。MIP で行 (カット) を
    /// 加えた直後の warm start 用: 古い行の引き継いだ重みはそのまま正しく (`B^-1` の行が変わらない)、新しい行の重みだけ
    /// 分からない。埋めた行数を返す。
    fn fill_missing(&mut self, lu: &sparse_lu::FtLu) -> usize {
        let m = self.w.len();
        let mut scratch = vec![0.0; m];
        let mut z = vec![0.0; m];
        let floor = tunable!("ENOMOTO_T_STEEPEST_EDGE_FLOOR", STEEPEST_EDGE_FLOOR, f64);
        let mut filled = 0;
        if dse_exact_sparse() {
            let _tick = DseTickGuard::new(lu);
            let mut out = vec![0.0; m];
            let mut et = vec![0.0; m];
            let mut work = sparse_lu::UnitBtranWork::new(m);
            for i in 0..m {
                if self.w[i].is_nan() {
                    self.w[i] = dse_exact_row_sparse(lu, i, &mut out, &mut et, &mut work).0.max(floor);
                    filled += 1;
                }
            }
            DSE_EXACT_STATS[6].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
            DSE_EXACT_STATS[7].fetch_add(filled as u64, std::sync::atomic::Ordering::Relaxed);
            return filled;
        }
        for i in 0..m {
            if !self.w[i].is_nan() {
                continue;
            }
            if lu.update_count() == 0 {
                lu.solve_transpose_unit_into(i, &mut scratch, &mut z);
            } else {
                lu.solve_transpose_unit(i, &mut scratch, &mut z);
            }
            let norm_sq: f64 = z.iter().map(|&v| v * v).sum();
            self.w[i] = norm_sq.max(floor);
            filled += 1;
        }
        filled
    }

    /// ピボット後の DSE 重み更新。
    ///
    /// - `p`: ピボット行 (変数が出た基底位置)
    /// - `alpha`: 入る列の FTRAN `B^-1 a_q` (ピボット前の基底)
    /// - `tau`: `B^-1 (B^-T e_p)` (DSE 用の追加 FTRAN)
    /// - `rho_p`: `B^-T e_p` (同じ反復の PRICE 用 BTRAN、ピボット前)
    ///
    /// ピボット行の旧重み `wp_old` は、保持している `self.w[p]` ではなく `||rho_p||^2` から
    /// 計算し直す (保持値のドリフトが全行に伝播するのを防ぐ)。
    fn update_after_pivot(&mut self, p: usize, alpha: &[f64], tau: &[f64], rho_p: &[f64]) {
        let pivot = alpha[p];
        // 作業 #10 (J): 下限は関数の入口で 1 回だけ読む (ループ内の `tunable!` は `OnceLock` の atomic 読み出しで、
        // 毎要素の分岐とベクトル化の妨げになっていた)。値は同じ。
        let floor = tunable!("ENOMOTO_T_STEEPEST_EDGE_FLOOR", STEEPEST_EDGE_FLOOR, f64);
        crate::ticks::lp_touch(crate::ticks::LT_ROW, self.w.len());
        let wp_old = rho_p.iter().map(|v| v * v).sum::<f64>().max(floor);
        // 未知の行は未知のまま残す (`NaN.max(floor)` は `floor` になるので、下の式に通さない)
        if let Some(lz) = self.lazy.as_mut() {
            if let Some(sh) = lz.shadow.as_mut() {
                sh.update_after_pivot(p, alpha, tau, rho_p);
            }
            for i in 0..self.w.len() {
                if !self.w[i].is_nan() {
                    let ratio = alpha[i] / pivot;
                    self.w[i] = (self.w[i] - 2.0 * ratio * tau[i] + ratio * ratio * wp_old).max(floor);
                }
            }
            self.w[p] = (wp_old / (pivot * pivot)).max(floor);
            return;
        }
        let update_one = |i: usize, w_i: &mut f64| {
            if i == p {
                return;
            }
            let ratio = alpha[i] / pivot;
            *w_i = (*w_i - 2.0 * ratio * tau[i] + ratio * ratio * wp_old).max(floor);
        };
        if self.use_parallel {
            use rayon::prelude::*;
            self.w.par_iter_mut().enumerate().for_each(|(i, w_i)| update_one(i, w_i));
        } else {
            // 行 p も含めて分岐なしで全行を更新する (w[p] は直後に上書きするので
            // 結果は同じで、SIMD 化しやすい)。
            let m = self.w.len();
            for ((w_i, &a_i), &t_i) in self.w.iter_mut().zip(&alpha[..m]).zip(&tau[..m]) {
                let ratio = a_i / pivot;
                *w_i = (*w_i - 2.0 * ratio * t_i + ratio * ratio * wp_old).max(floor);
            }
        }
        self.w[p] = (wp_old / (pivot * pivot)).max(floor);
    }

    /// [`Self::update_after_pivot`] を `rows` (alpha の非零行を含む任意順の行集合) に
    /// 限定したもの。`alpha[i] == 0` の行は更新しても値が変わらないので結果は同一で、
    /// 手間が `O(m)` から `O(nnz(alpha))` に減る。`wp_old` は呼び出し側で計算した
    /// `Σ rho_p[i]^2` (昇順・零を飛ばした和) を渡す。
    fn update_after_pivot_rows(&mut self, p: usize, alpha: &[f64], tau: &[f64], wp_old: f64, rows: &[u32]) {
        let floor = tunable!("ENOMOTO_T_STEEPEST_EDGE_FLOOR", STEEPEST_EDGE_FLOOR, f64);
        let pivot = alpha[p];
        let wp_old = wp_old.max(floor);
        let lazy = self.lazy.is_some();
        if let Some(sh) = self.lazy.as_mut().and_then(|l| l.shadow.as_mut()) {
            sh.update_after_pivot_rows(p, alpha, tau, wp_old, rows);
        }
        crate::ticks::lp_touch(crate::ticks::LT_ROW, rows.len());
        for &i in rows {
            let i = i as usize;
            // 未知の行は未知のまま残す
            if lazy && self.w[i].is_nan() {
                continue;
            }
            let ratio = alpha[i] / pivot;
            self.w[i] = (self.w[i] - 2.0 * ratio * tau[i] + ratio * ratio * wp_old).max(floor);
        }
        self.w[p] = (wp_old / (pivot * pivot)).max(floor);
    }
}

/// 現在主実行不能な基底行の集合 (超疎な `chuzr` 用)。毎反復全行を走査する代わりに
/// ピボットごとに差分更新する。
///
/// 実行可能な行は `chuzr` のスコアがちょうど 0 で選ばれ得ないので、候補はこの集合だけで十分。
/// 行の実行可能性が変わるのは `x_B` の値か基底変数が変わるときだけで、それらは既存の
/// O(m) ループ内で行ごとに `set` を呼んで追跡する (HiGHS の `HEkkDualRHS::workIndex` 相当)。
/// `slope_intercept_dual` からも使われる。
pub(super) struct InfeasibleRows {
    /// 現在実行不能な行番号 (順不同)。
    pub(super) rows: Vec<usize>,
    /// `pos[i] == k` ⇔ `rows[k] == i`、集合外なら [`INFEASIBLE_ROWS_NONE`] (O(1) の所属判定と削除用)。
    /// `Option<usize>` (16 バイト) ではなく `u32` にして、`x_B` 更新で全行を走査する問題
    /// (ex10: 1 反復 5 万行) のメモリ量を減らす。
    pos: Vec<u32>,
}

/// [`InfeasibleRows::pos`] の「集合外」の印。
const INFEASIBLE_ROWS_NONE: u32 = u32::MAX;

impl InfeasibleRows {
    /// m 行分の空の集合を作る。
    pub(super) fn new(m: usize) -> Self {
        assert!(m < INFEASIBLE_ROWS_NONE as usize, "InfeasibleRows: too many rows for u32 positions");
        InfeasibleRows { rows: Vec::new(), pos: vec![INFEASIBLE_ROWS_NONE; m] }
    }

    /// 行 `i` の所属を `infeasible` に設定する (既にその状態なら何もしない)。O(1)。
    pub(super) fn set(&mut self, i: usize, infeasible: bool) {
        let p = self.pos[i];
        if infeasible {
            if p == INFEASIBLE_ROWS_NONE {
                self.pos[i] = self.rows.len() as u32;
                self.rows.push(i);
            }
        } else if p != INFEASIBLE_ROWS_NONE {
            let idx = p as usize;
            let last = self.rows.len() - 1;
            self.rows.swap(idx, last);
            self.rows.pop();
            if idx < self.rows.len() {
                self.pos[self.rows[idx]] = idx as u32;
            }
            self.pos[i] = INFEASIBLE_ROWS_NONE;
        }
    }

    /// 行 `i` が集合に含まれるか。
    #[inline]
    pub(super) fn contains(&self, i: usize) -> bool {
        self.pos[i] != INFEASIBLE_ROWS_NONE
    }

    /// 区間 `r` の行の所属の印 ([`Self::is_member`] で読む)。
    #[inline]
    pub(super) fn positions(&self, r: std::ops::Range<usize>) -> &[u32] {
        &self.pos[r]
    }

    /// [`Self::positions`] の値が「集合の中」か。
    #[inline(always)]
    pub(super) fn is_member(p: u32) -> bool {
        p != INFEASIBLE_ROWS_NONE
    }

    /// 述語 `pred(i)` (行 i が実行不能か) で集合を O(m) で作り直す。多数の行の `x_B` を
    /// 一度に変える操作 (`resync_basics` や初期化) の直後に使う。
    pub(super) fn rebuild(&mut self, m: usize, mut pred: impl FnMut(usize) -> bool) {
        self.rows.clear();
        for i in 0..m {
            if pred(i) {
                self.pos[i] = self.rows.len() as u32;
                self.rows.push(i);
            } else {
                self.pos[i] = INFEASIBLE_ROWS_NONE;
            }
        }
    }
}

/// `slope_intercept_dual` の診断出力が読むプロセス全体のカウンタ。
mod prof_phases {
    use std::sync::atomic::AtomicUsize;
    /// 主単体法ループ ([`super::run_phase2_incremental`] 等) の累計反復数 (プロセス全体)。
    /// `ENOMOTO_DEBUG_EXT_ITERS` の診断が前後差で読む。
    pub(crate) static RUN_PHASE_ITERS: AtomicUsize = AtomicUsize::new(0);
}

/// 既定の [`crate::types::LpOptions`] で LP を解く (テスト用)。
#[cfg(test)]
pub fn solve_lp_dual(variables: &[VariableData], objective: &Objective, constraints: &[ConstraintRow]) -> SimplexResult {
    solve_lp_dual_with(variables, objective, constraints, crate::types::LpOptions::default())
}

/// モデルの LP を前処理 → 傾き・切片二段解法 → 後処理で解く (オプション指定版)。
///
/// 既定では状態は `Optimal`/`Infeasible`/`InfeasibleOrUnbounded` のいずれか
/// (論文の系 7.3 (i))。他の経路で得た `Unbounded` も
/// `opts.distinguish_infeasible_unbounded` が偽なら `InfeasibleOrUnbounded` にまとめる。
/// 傾き・切片二段解法が解を出せなければ [`Status::NotSolved`]。
pub fn solve_lp_dual_with(variables: &[VariableData], objective: &Objective, constraints: &[ConstraintRow], opts: crate::types::LpOptions) -> SimplexResult {
    let result = lpcheck::solve(variables, objective, constraints, opts);
    if result.status == Status::Unbounded && !opts.distinguish_infeasible_unbounded {
        return SimplexResult { status: Status::InfeasibleOrUnbounded, x: None };
    }
    result
}

/// [`solve_lp_dual_with`] の本体: `Unbounded` をまとめる前の状態をそのまま返す。
thread_local! {
    /// 試作 `ENOMOTO_MIP_POLISH_PRESOLVE=d` (src/mip/mod.rs `polish_presolved`、analysis/overrun240_20261127 の 10 節): 次の 1 回の
    /// [`solve_lp_dual_full_status`] で、前処理の後の LP が比べる大きさ (行, 列, 非零) より小さくなければ、解かずに `NotSolved` で返す。
    /// 1 回で外す (中で呼ばれる求解には効かない)
    pub(crate) static PRESOLVE_GATE: std::cell::Cell<Option<(usize, usize, usize)>> = const { std::cell::Cell::new(None) };
    /// `PRESOLVE_GATE` の結果: (前処理の後の行, 列, 非零, 前処理の秒, 縮んだか)
    pub(crate) static PRESOLVE_GATE_OUT: std::cell::Cell<Option<(usize, usize, usize, f64, bool)>> = const { std::cell::Cell::new(None) };
    /// `POLISH_PRESOLVE=r` (src/mip/mod.rs `polish_race`): `PRESOLVE_GATE` の判定を別のスレッドへ知らせる (1 = 縮んだ、2 = 縮まない)
    pub(crate) static PRESOLVE_GATE_SIGNAL: std::cell::RefCell<Option<std::sync::Arc<std::sync::atomic::AtomicU8>>> = const { std::cell::RefCell::new(None) };
}

/// 元の座標の点 `x` の目的値を最小化の向きで (最大化は符号を反転)
fn min_objective(objective: &Objective, x: &[f64]) -> f64 {
    let v = objective.expr.constant + objective.expr.coeffs.iter().map(|(&j, &c)| c * x[j]).sum::<f64>();
    match objective.sense {
        Sense::Minimize => v,
        Sense::Maximize => -v,
    }
}

thread_local! {
    /// 次の 1 回の [`solve_lp_dual_full_status`] で主の許容を締める倍率 (2 の冪、1 で締めない。[`lpcheck::solve`] が置く)
    static TIGHTEN: std::cell::Cell<f64> = const { std::cell::Cell::new(1.0) };
}

fn solve_lp_dual_full_status(variables: &[VariableData], objective: &Objective, constraints: &[ConstraintRow], opts: crate::types::LpOptions) -> SimplexResult {
    crate::phase_timing::start();
    let t0 = std::time::Instant::now();
    let PresolvedForm { std, scaling: sc, postsolve_log, orig_of_kept, sign, fixed_values, shift } = match build_std_form_presolved(variables, objective, constraints, !opts.distinguish_infeasible_unbounded) {
        Ok(pf) => pf,
        Err(status) => {
            crate::phase_timing::mark(if status == Status::Infeasible { "presolve_infeasible" } else { "presolve_no_finite_optimum" });
            user_log!("Presolve: {} ({:.2}s)", if status == Status::Infeasible { "the problem is infeasible" } else { "the problem has no finite optimum" }, t0.elapsed().as_secs_f64());
            return SimplexResult { status, x: None };
        }
    };
    crate::phase_timing::mark("presolve_end");
    if let Some((m0, n0, z0)) = PRESOLVE_GATE.with(|g| g.take()) {
        // 構造変数の列 (スラックの列を除く) の数と非零
        let n1 = std.n_total - std.n_rows;
        let z1: usize = (0..n1).map(|j| std.cols.col(j).len()).sum();
        let shrunk = std.n_rows + n1 + z1 < m0 + n0 + z0;
        PRESOLVE_GATE_OUT.with(|o| o.set(Some((std.n_rows, n1, z1, t0.elapsed().as_secs_f64(), shrunk))));
        if let Some(sig) = PRESOLVE_GATE_SIGNAL.with(|g| g.borrow_mut().take()) {
            sig.store(if shrunk { 1 } else { 2 }, std::sync::atomic::Ordering::Release);
        }
        if !shrunk {
            return SimplexResult { status: Status::NotSolved, x: None };
        }
    }
    user_log!(
        "Presolve: {} rows, {} columns -> {} rows, {} columns ({:.2}s)",
        constraints.len(),
        variables.len(),
        std.n_rows,
        std.n_total - std.n_rows,
        t0.elapsed().as_secs_f64()
    );
    if opts.auto_race {
        user_log!(
            "Solving with the slope-intercept dual two-phase method (1 thread) and the interior-point method + crossover ({} threads) in parallel",
            opts.threads.max(2) - 1
        );
    } else if opts.auto_alt {
        user_log!("Solving with the slope-intercept dual two-phase method, alternating with the interior-point method + crossover if it takes long");
    } else if opts.ipm_crossover {
        user_log!("Solving with the interior-point method + crossover");
    } else {
        user_log!("Solving with the slope-intercept dual two-phase method");
    }
    if env_str!("ENOMOTO_DEBUG_PRESOLVE_SIZE").is_some() {
        // n_vars_out は求解に渡る構造列数 (固定変数は除外済み)。
        eprintln!(
            "PRESOLVE_SIZE n_vars_in={} n_rows_in={} n_vars_out={} n_rows_out={}",
            variables.len(),
            constraints.len(),
            std.n_total - std.n_rows,
            std.n_rows
        );
    }
    if env_str!("ENOMOTO_PRESOLVE_ONLY").is_some() {
        // 前処理後の大きさだけを測る (ベンチマークの対象選び用、`ENOMOTO_DEBUG_PRESOLVE_SIZE` と併用)。
        return SimplexResult { status: Status::NotSolved, x: None };
    }
    if env_str!("ENOMOTO_DEBUG_EXT_COMPONENTS").is_some() {
        match connected_components_of_std_form(&std) {
            Some((components, _has_row)) => {
                let mut sizes: Vec<usize> = components.iter().map(|c| c.len()).collect();
                sizes.sort_unstable_by(|a, b| b.cmp(a));
                eprintln!("DEBUG_EXT_COMPONENTS: n_components={} sizes={:?}", components.len(), sizes);
            }
            None => eprintln!("DEBUG_EXT_COMPONENTS: single component (no split found)"),
        }
    }
    // 試験用 (`ENOMOTO_T_POST_SCALE`): 前処理 (行・列の削除) の後でもう一度行・列をそろえる
    // (1: Ruiz、2: Ruiz + Pock–Chambolle、3: Pock–Chambolle)。双対二段解法と内点法 + クロスオーバーの両方に効く。
    let (std, post_dc) = match post_scale(&std, tunable!("ENOMOTO_T_POST_SCALE", 0u8, u8)) {
        Some((s2, dc)) => (s2, Some(dc)),
        None => (std, None),
    };
    if opts.ipm_crossover {
        XO_FELL.lock().unwrap_or_else(|e| e.into_inner()).clear();
    }
    let mut std = std;
    // `ENOMOTO_LP_GAP_ORIG` (既定 1): 目的値の相対差の分母に、落とした定数を足した元の目的値も見る ([`ObjOffset`])。0 で以前の動き
    if env_def!("ENOMOTO_LP_GAP_ORIG", "1").is_some_and(|v| v == "1") {
        // 標準形の原点を元の座標に戻した点の目的値が、落とした定数 (代入は一次式なので、どの点で測っても同じ)
        let n1 = std.n_total - std.n_rows;
        let zero = SimplexResult { status: Status::Optimal, x: Some(vec![0.0; n1]) };
        let at0 = unscale_result(zero, &sc, &postsolve_log, &orig_of_kept, &sign, &fixed_values, &shift, variables.len());
        let total = min_objective(objective, at0.x.as_deref().unwrap_or(&[]));
        let cols: Vec<f64> = (0..n1).map(|j| std.c[j] * shift[j] / post_dc.as_ref().map_or(1.0, |d| d[j])).collect();
        if total.is_finite() {
            std.off = ObjOffset { on: true, rest: total - cols.iter().sum::<f64>(), cols, split: false };
        }
    }
    // 出口の確かめに落ちた後の締めた解き直し ([`lpcheck::solve`]): 右辺と境界を 2 の冪 `k` 倍にして解き、点を戻す。丸めは入らず、
    // 主の許容 (絶対値) が元の座標で `1/k` になる
    let k = TIGHTEN.with(|t| t.replace(1.0));
    lpcheck::SOLVED_SIZE.with(|s| s.set(std.b.iter().chain(&std.lb).chain(&std.ub).map(|v| v.abs()).filter(|v| v.is_finite()).fold(0.0, f64::max)));
    if k != 1.0 {
        std.off.cols.iter_mut().for_each(|v| *v *= k);
        std.off.rest *= k;
        for v in std.b.iter_mut().chain(std.lb.iter_mut()).chain(std.ub.iter_mut()).chain(std.b_tol.iter_mut()) {
            *v *= k;
        }
    }
    // 診断 `ENOMOTO_DEBUG_STD_DUMP=ファイル` (振る舞いは変えない。analysis/fixederr_20270101): 解く標準形を書き出す (厳密計算との突き合わせ用)
    if let Some(f) = env_str!("ENOMOTO_DEBUG_STD_DUMP") {
        dump_std_form(f, &std, &orig_of_kept, &sign, &shift);
    }
    // 診断 `ENOMOTO_DEBUG_LPCHECK`: 落とした定数から出した目的値を、戻した点の目的値と比べる
    let dbg = (std.off.on && env_str!("ENOMOTO_DEBUG_LPCHECK").is_some()).then(|| (std.c.clone(), std.off.total(), std.n_total - std.n_rows));
    let mut result = solve_presolved(std, &opts);
    let predicted = dbg.and_then(|(c, off, n1)| result.x.as_ref().map(|x| ((0..n1).map(|j| c[j] * x[j]).sum::<f64>(), off)));
    if k != 1.0 {
        result.x.iter_mut().flatten().for_each(|v| *v /= k);
    }
    if opts.ipm_crossover {
        let mut fell = std::mem::take(&mut *XO_FELL.lock().unwrap_or_else(|e| e.into_inner()));
        fell.sort_unstable();
        for g in fell.chunk_by(|a, b| a == b) {
            log_xo_fallback(g[0], g.len());
        }
    }
    crate::phase_timing::mark("simplex_end");
    if env_str!("ENOMOTO_DEBUG_EXT_ITERS").is_some() {
        eprintln!("DEBUG_EXT: solve_std_form_decomposed returned {:?}", result.status);
    }
    let mut result = result;
    if let (Some(dc), Some(x)) = (&post_dc, result.x.as_mut()) {
        for (v, d) in x.iter_mut().zip(dc) {
            *v *= d;
        }
    }
    let result = unscale_result(result, &sc, &postsolve_log, &orig_of_kept, &sign, &fixed_values, &shift, variables.len());
    if let (Some((cx, off)), Some(x)) = (predicted, result.x.as_ref()) {
        eprintln!("OBJ_OFFSET: c·x {:.12e} + offset {:.12e} = {:.12e}, objective of the returned point {:.12e}", cx / k, off / k, (cx + off) / k, min_objective(objective, x));
    }
    result
}

/// 前処理後の標準形の行・列をそろえ直す (`mode` 1: Ruiz、2: Ruiz + Pock–Chambolle、3: Pock–Chambolle、0: しない)。
/// 縮尺は構造列だけで求め、スラック列は `1 / r_i` 倍して単位列のまま保つ (境界は `r_i` 倍)。
/// 戻り値はそろえた標準形と構造列の縮尺 `dc` (`x = dc ∘ x'`)。
fn post_scale(std: &StdForm, mode: u8) -> Option<(StdForm, Vec<f64>)> {
    if mode == 0 {
        return None;
    }
    let m = std.n_rows;
    let n = std.n_total;
    let ns = n - m;
    let mut rows: Vec<Vec<(usize, f64)>> = (0..m).map(|i| std.rows.row(i).iter().copied().filter(|&(j, _)| j < ns).collect()).collect();
    let mut dr = vec![1.0f64; m];
    let mut dc = vec![1.0f64; ns];
    let mut apply = |rows: &mut Vec<Vec<(usize, f64)>>, rs: &[f64], cs: &[f64], dr: &mut [f64], dc: &mut [f64]| {
        for (i, r) in rows.iter_mut().enumerate() {
            for e in r.iter_mut() {
                e.1 *= rs[i] * cs[e.0];
            }
            dr[i] *= rs[i];
        }
        for j in 0..ns {
            dc[j] *= cs[j];
        }
    };
    let inv_sqrt = |v: f64| if v > 0.0 && v.is_finite() { 1.0 / v.sqrt() } else { 1.0 };
    if mode == 1 || mode == 2 {
        for _ in 0..tunable!("ENOMOTO_T_POST_SCALE_RUIZ_ITERS", 10usize, usize) {
            let mut rmax = vec![0.0f64; m];
            let mut cmax = vec![0.0f64; ns];
            for (i, r) in rows.iter().enumerate() {
                for &(j, v) in r {
                    rmax[i] = rmax[i].max(v.abs());
                    cmax[j] = cmax[j].max(v.abs());
                }
            }
            let rs: Vec<f64> = rmax.iter().map(|&v| inv_sqrt(v)).collect();
            let cs: Vec<f64> = cmax.iter().map(|&v| inv_sqrt(v)).collect();
            apply(&mut rows, &rs, &cs, &mut dr, &mut dc);
        }
    }
    if mode == 2 || mode == 3 {
        let mut rsum = vec![0.0f64; m];
        let mut csum = vec![0.0f64; ns];
        for (i, r) in rows.iter().enumerate() {
            for &(j, v) in r {
                rsum[i] += v.abs();
                csum[j] += v.abs();
            }
        }
        let rs: Vec<f64> = rsum.iter().map(|&v| inv_sqrt(v)).collect();
        let cs: Vec<f64> = csum.iter().map(|&v| inv_sqrt(v)).collect();
        apply(&mut rows, &rs, &cs, &mut dr, &mut dc);
    }
    for (i, r) in rows.iter_mut().enumerate() {
        r.push((ns + i, 1.0));
    }
    let (rows_m, cols_m) = freeze_std_matrices(&rows, n);
    let mut c = std.c.clone();
    let mut lb = std.lb.clone();
    let mut ub = std.ub.clone();
    for j in 0..ns {
        c[j] *= dc[j];
        lb[j] /= dc[j];
        ub[j] /= dc[j];
    }
    for i in 0..m {
        // スラック: 元の行 i の `a x + s = b` を r_i 倍すると `a' x' + r_i s = r_i b`、`s' = r_i s`。
        lb[ns + i] *= dr[i];
        ub[ns + i] *= dr[i];
    }
    let b = (0..m).map(|i| std.b[i] * dr[i]).collect();
    Some((StdForm { n_total: n, n_rows: m, c, rows: rows_m, cols: cols_m, b, lb, ub, b_tol: std.b_tol.iter().zip(&dr).map(|(g, r)| g * r).collect(), tags: std.tags.clone(), off: std.off.clone() }, dc))
}

/// 前処理後の標準形を、`opts` で選ばれた 1 つのエンジンで解く (同時実行しない場合)。
fn solve_one_engine(std: &StdForm, opts: &crate::types::LpOptions) -> SimplexResult {
    if opts.ipm_crossover && tunable!("ENOMOTO_T_IPM_STAGED", 0u8, u8) != 0 {
        return solve_staged_ipm(std, opts);
    }
    if opts.ipm_crossover {
        // 小さな問題 (非零の数が `ENOMOTO_T_XO_SERIAL_NNZ` 未満) は 1 スレッドのプールで解く: 内点法は 1 反復に何十回も
        // 並列ループを呼び、小さな問題では眠ったスレッドを起こす待ちが計算より長い (blend: 1 反復 1.6 ミリ秒、
        // 計測ごとに 4〜34 ミリ秒とばらつく)。
        let serial_nnz = tunable!("ENOMOTO_T_XO_SERIAL_NNZ", XO_SERIAL_NNZ, usize);
        if std.cols.nnz() < serial_nnz && rayon::current_num_threads() > 1 {
            static POOL: std::sync::OnceLock<Option<rayon::ThreadPool>> = std::sync::OnceLock::new();
            if let Some(pool) = POOL.get_or_init(|| rayon::ThreadPoolBuilder::new().num_threads(1).build().ok()) {
                let tr = lu::tiny_root();
                let id = crate::solve_id::own();
                return pool.install(|| {
                    let _tr = lu::TinyRoot::put(tr);
                    crate::solve_id::with(id, || solve_ipm_crossover_engine(std, opts))
                });
            }
        }
        solve_ipm_crossover_engine(std, opts)
    } else {
        solve_simplex_block(std, opts)
    }
}

/// 1 つの組を傾き・切片二段解法で解く (双対化・篩い分け・本体の順に試す。分割は呼び出し側 ([`solve_presolved`]) で
/// 済んでいるので、ここでは分けない)。諦めたら `NotSolved`。
pub(super) fn solve_simplex_block(std: &StdForm, opts: &crate::types::LpOptions) -> SimplexResult {
    // 試作 `ENOMOTO_LP_PRIMAL` (analysis/primal_20261129): 主単体法で解く。結論を確かめられなければ下の双対単体法で解く
    if primal::primal_on() {
        if let Some(r) = primal::solve(std) {
            return r;
        }
        if env_str!("ENOMOTO_DEBUG_PRIMAL").is_some() {
            eprintln!("PRIMAL: fallback to the dual simplex");
        }
    }
    crate::ticks::debug_line("simplex_start");
    let r = dualize::solve(std, opts)
        .or_else(|| sifting::solve(std, opts))
        .or_else(|| slope_intercept_dual::solve_slope_intercept_dual(std, opts))
        .unwrap_or(SimplexResult { status: Status::NotSolved, x: None });
    crate::ticks::debug_line("simplex_end");
    r
}

/// ログの書き先のないスレッドで、内点法 + クロスオーバーの明示から二段解法に移った理由 (求解ごと)
static XO_FELL: crate::solve_id::Slots<Vec<&'static str>> = crate::solve_id::Slots::new(Vec::new);

/// `lp_solver="ipm_crossover"` の明示で、二段解法に移った理由をログに 1 行出す (`k` は同じ理由の成分の数)
fn log_xo_fallback(why: &str, k: usize) {
    let part = if k > 1 { format!(" ({k} independent blocks)") } else { String::new() };
    user_log!("Interior-point method + crossover: {why}{part}; solved with the slope-intercept dual two-phase method instead");
}

/// 内点法 + クロスオーバー ([`solve_one_engine`] の本体)。
fn solve_ipm_crossover_engine(std: &StdForm, opts: &crate::types::LpOptions) -> SimplexResult {
    crate::phase_timing::mark("xo_engine_start");
    // 試作 `ENOMOTO_XO_PUSH_RACE` (既定オフ): 2 スレッド以上で、ほかの同時実行の中でなければ、押し出しの間に二段解法を一から同時に解く
    if crossover::push_race_on() && crate::cancel::bound().is_none() && crate::cancel::current().is_none() && rayon::current_num_threads() > 1 {
        return solve_ipm_crossover_push_race(std, opts);
    }
    {
        // 内点法 + クロスオーバー。内点法が収束しない・基底が作れないときは傾き・切片二段解法で解き直す
        // (独立な成分への分割は呼び出し側 ([`solve_presolved`]) で済んでいる)。
        // 試作 `ENOMOTO_XO_PUSH_TRIAL` ([`crossover::push_trial_on`]): 押し出しの途中で二段解法を試すためのオプションを置く
        let prev = crossover::push_trial_on().then(|| crossover::PUSH_TRIAL_OPTS.with(|p| p.replace(Some((*opts, crate::ticks::ipm_diag())))));
        // 明示の指定: 押し出しを上限なしで続ける ([`crossover::explicit_full_on`])
        let prev_explicit = crossover::XO_EXPLICIT.with(|e| e.replace(true));
        crossover::XO_WHY.with(|w| w.set(None));
        let r = crossover::solve_ipm_crossover(std);
        crossover::XO_EXPLICIT.with(|e| e.set(prev_explicit));
        if let Some(prev) = prev {
            crossover::PUSH_TRIAL_OPTS.with(|p| p.set(prev));
        }
        r.unwrap_or_else(|| {
            crate::phase_timing::mark("crossover_fallback");
            if !crate::cancel::is_cancelled() {
                let why = crossover::XO_WHY.with(|w| w.get()).unwrap_or("no conclusion");
                if crate::log::enabled() {
                    log_xo_fallback(why, 1);
                } else {
                    // 小さい問題のプール・成分の並列のスレッドにはログの書き先がない: 求解の終わりに呼び出し側のスレッドで出す
                    XO_FELL.lock().unwrap_or_else(|e| e.into_inner()).push(why);
                }
            }
            solve_simplex_block(std, opts)
        })
    }
}

/// 内点法の手間を [`crate::ticks::ipm_diag_add`] に数えるか (試作 `ENOMOTO_XO_PUSH_TRIAL` のときだけ)
pub(crate) fn push_trial_counts() -> bool {
    crossover::push_trial_on()
}

/// 試作 `ENOMOTO_XO_PUSH_RACE` (既定オフ、analysis/ipmprof_20261204 の 8 節): 内点法 + クロスオーバーを解き、クロスオーバーが押し出しを
/// 始めた時点 ([`crossover::PushSignal`]) から、別のスレッドで二段解法を一から同時に解く。先に結論を出した側を採り、負けた側は止める。
///
/// 押し出しを続けるか諦めるかを、内点法の秒の倍数 (`ENOMOTO_T_XO_MEGIDDO_TIME_FACTOR`) ではなく、実際に走らせた二段解法との
/// 手間の比べで決める形 (押し出しと修復には時間の上限をかけない)。MIP の根の同時実行 (共有の下界がある) と同じ扱いになる。
/// 押し出しの間、内点法のプールのほかのスレッドは空いているので、そのうち 1 本を二段解法に使う。
/// 押し出しの前にクロスオーバーが終われば (諦めたときを含む)、二段解法は走らせない (諦めたなら今までどおり一から解く)。
fn solve_ipm_crossover_push_race(std: &StdForm, opts: &crate::types::LpOptions) -> SimplexResult {
    use std::sync::atomic::{AtomicBool, Ordering};
    use std::sync::Arc;
    let sig = Arc::new(crossover::PushSignal::new());
    let tok_xo = Arc::new(AtomicBool::new(false));
    let tok_sx = Arc::new(AtomicBool::new(false));
    let dl = crate::cancel::deadline();
    std::thread::scope(|sc| {
        let (sig2, tok_sx2, tok_xo2) = (sig.clone(), tok_sx.clone(), tok_xo.clone());
        let h = sc.spawn(move || {
            if sig2.wait() != 1 {
                return None;
            }
            crate::phase_timing::mark("xo_push_race_simplex_start");
            let r = crate::cancel::with_deadline(dl, || crate::cancel::with_token(Some(tok_sx2), || solve_simplex_block(std, opts)));
            if r.status != Status::NotSolved {
                tok_xo2.store(true, Ordering::Relaxed);
            }
            Some(r)
        });
        let prev = crossover::PUSH_SIGNAL.with(|p| p.replace(Some(sig.clone())));
        let xo = crate::cancel::with_token(Some(tok_xo.clone()), || crossover::solve_ipm_crossover(std));
        crossover::PUSH_SIGNAL.with(|p| *p.borrow_mut() = prev);
        // 二段解法が先に結論を出していれば (止める合図が立っていれば)、クロスオーバーの結果は使わない
        let xo_won = xo.is_some() && !tok_xo.load(Ordering::Relaxed);
        if xo_won {
            tok_sx.store(true, Ordering::Relaxed);
        }
        sig.set(2);
        let sx = h.join().unwrap_or(None);
        if xo_won {
            crate::phase_timing::mark("xo_push_race_xo_won");
            return xo.unwrap();
        }
        match sx {
            Some(r) if r.status != Status::NotSolved => {
                crate::phase_timing::mark("xo_push_race_simplex_won");
                r
            }
            // 二段解法も結論を出せなかった (期限): クロスオーバーの結果があればそれ、なければ二段解法の結果 (結論なし)
            Some(r) => xo.unwrap_or(r),
            None => {
                crate::phase_timing::mark("crossover_fallback");
                solve_simplex_block(std, opts)
            }
        }
    })
}

/// 段階 A を傾き・切片二段解法 (双対単体法) で解き、段階 B に当たる部分を内点法で解く (試験用
/// `ENOMOTO_T_IPM_STAGED=1`)。段階 A の結果で、内点法が結論すべきことは 2 択に絞られる:
///
/// - `z^1 = 0` (双対実行可能): 内点法 + クロスオーバーで元の問題を解く。段階 A の双対を近接中心にし
///   (`ENOMOTO_T_IPM_STAGED_CENTER=0` で使わない)、内点法は「最適」か「双対の発散 (実行不能)」だけを結論する。
/// - `z^1 < 0` (有限最適なし): 費用 0 の実行可能性問題を内点法で解き、実行可能なら非有界 (段階 A の傾き
///   `x^1` が半直線)、双対が発散すれば実行不能。
///
/// 内点法が結論できなければ二段解法で一から解き直す。
fn solve_staged_ipm(std: &StdForm, opts: &crate::types::LpOptions) -> SimplexResult {
    let fallback = || {
        crate::phase_timing::mark("crossover_fallback");
        solve_std_form_decomposed(std, opts)
    };
    match slope_intercept_dual::solve_stage_a(std, opts) {
        Some(slope_intercept_dual::StageA::Done(r)) if r.status != Status::NotSolved => r,
        Some(slope_intercept_dual::StageA::DualFeasible { y }) => {
            crate::phase_timing::mark("staged_stage_a_dual_feasible");
            let center = tunable!("ENOMOTO_T_IPM_STAGED_CENTER", 1u8, u8) != 0;
            let xo = crossover::XoOptions { dual_center: center.then_some(&y[..]), dual_feasible_known: true, ..Default::default() };
            crossover::solve_ipm_crossover_with(std, &xo).unwrap_or_else(fallback)
        }
        Some(slope_intercept_dual::StageA::NoFiniteOptimum { .. }) => {
            crate::phase_timing::mark("staged_stage_a_no_finite");
            match crossover::ipm_feasibility(std) {
                Some(true) => SimplexResult { status: Status::Unbounded, x: None },
                Some(false) => SimplexResult { status: Status::Infeasible, x: None },
                None => fallback(),
            }
        }
        _ => fallback(),
    }
}

/// 単体法モジュールのテスト。
#[cfg(test)]
mod tests {
    use super::*;
    use crate::types::{LinearExpr, VarType};
    use std::collections::BTreeMap;

    /// rayon と逐次ループの速度比較 (正しさのテストではない診断用、`#[ignore]`)。
    /// `cargo test --release rayon_threshold_microbench -- --ignored --nocapture` で実行する。
    #[test]
    #[ignore]
    fn rayon_threshold_microbench() {
        use rayon::prelude::*;
        use std::time::Instant;

        /// chuzr 風の 1 要素分の仕事 (違反量の二乗 / 重み)。
        fn work(i: usize, data: &[f64]) -> Option<(usize, f64)> {
            let v = data[i];
            let delta = if v < 0.3 { 0.3 - v } else { 0.0 };
            if delta <= 1e-9 {
                return None;
            }
            let score = delta * delta / (data[(i + 1) % data.len()]).max(1e-9);
            Some((i, score))
        }

        for &n in &[300usize, 1_000, 5_000, 10_000, 50_000, 200_000] {
            let data: Vec<f64> = (0..n).map(|i| ((i * 2654435761u64 as usize) % 1000) as f64 / 1000.0).collect();
            /// 計測の繰り返し回数。
            const REPS: usize = 200;

            let t0 = Instant::now();
            for _ in 0..REPS {
                let _best = (0..n).into_iter().filter_map(|i| work(i, &data)).max_by(|a, b| a.1.total_cmp(&b.1));
            }
            let seq = t0.elapsed() / REPS as u32;

            let t1 = Instant::now();
            for _ in 0..REPS {
                let _best = (0..n).into_par_iter().filter_map(|i| work(i, &data)).max_by(|a, b| a.1.total_cmp(&b.1));
            }
            let par = t1.elapsed() / REPS as u32;

            println!("n={n:>7} sequential={seq:>10?} rayon={par:>10?} rayon/sequential={:.2}x", par.as_secs_f64() / seq.as_secs_f64());
        }
    }

    /// `DseState::update_after_pivot` と同じ要素ごとの更新での rayon/逐次の速度比較 (診断用、`#[ignore]`)。
    #[test]
    #[ignore]
    fn dse_update_rayon_threshold_microbench() {
        use rayon::prelude::*;
        use std::time::Instant;

        for &m in &[300usize, 1_000, 5_000, 10_000, 50_000, 200_000] {
            let alpha: Vec<f64> = (0..m).map(|i| ((i * 2654435761u64 as usize) % 1000) as f64 / 1000.0 + 0.1).collect();
            let tau: Vec<f64> = (0..m).map(|i| ((i * 40503u64 as usize) % 1000) as f64 / 1000.0).collect();
            let w: Vec<f64> = vec![1.0; m];
            let p = m / 2;
            let pivot = alpha[p];
            let wp_old = w[p];
            let update_one = |i: usize, w_i: &mut f64| {
                if i == p {
                    return;
                }
                let ratio = alpha[i] / pivot;
                *w_i = (*w_i - 2.0 * ratio * tau[i] + ratio * ratio * wp_old).max(tunable!("ENOMOTO_T_STEEPEST_EDGE_FLOOR", STEEPEST_EDGE_FLOOR, f64));
            };
            /// 計測の繰り返し回数。
            const REPS: usize = 200;

            let t0 = Instant::now();
            for _ in 0..REPS {
                let mut seq_w = w.clone();
                for (i, w_i) in seq_w.iter_mut().enumerate() {
                    update_one(i, w_i);
                }
                std::hint::black_box(&seq_w);
            }
            let seq = t0.elapsed() / REPS as u32;

            let t1 = Instant::now();
            for _ in 0..REPS {
                let mut par_w = w.clone();
                par_w.par_iter_mut().enumerate().for_each(|(i, w_i)| update_one(i, w_i));
                std::hint::black_box(&par_w);
            }
            let par = t1.elapsed() / REPS as u32;

            println!("m={m:>7} sequential={seq:>10?} rayon={par:>10?} rayon/sequential={:.2}x", par.as_secs_f64() / seq.as_secs_f64());
        }
    }

    /// 連続変数 `[lb, ub]` を作る。
    fn var(lb: f64, ub: f64) -> VariableData {
        VariableData { vtype: VarType::Continuous, lb, ub }
    }

    /// 係数リストから定数項 0 の線形式を作る。
    fn expr(terms: &[(usize, f64)]) -> LinearExpr {
        LinearExpr { coeffs: terms.iter().cloned().collect(), constant: 0.0 }
    }

    /// 制約行 `terms (sense) rhs` を作る。
    fn row(terms: &[(usize, f64)], sense: RowSense, rhs: f64) -> ConstraintRow {
        ConstraintRow { expr: expr(terms), sense, rhs }
    }

    /// 絶対誤差 1e-6 以内で等しいか。
    fn approx(a: f64, b: f64) -> bool {
        (a - b).abs() < 1e-6
    }

    /// 内点法 (IP-PMM) で直接解く (このモジュールと独立な照合用)。
    fn solve_via_ipm(variables: &[VariableData], objective: &Objective, constraints: &[ConstraintRow]) -> crate::types::SolveResult {
        crate::solver::solve_lp(variables, objective, constraints, crate::types::RootSolver::Interior, crate::types::LpOptions::default())
    }

    /// max x + 2y s.t. x+y<=10, x,y∈[0,10] → 最適 (0,10)。
    #[test]
    fn lp1_maximize_with_le_bounds() {
        let vars = vec![var(0.0, 10.0), var(0.0, 10.0)];
        let obj = Objective { expr: expr(&[(0, 1.0), (1, 2.0)]), sense: Sense::Maximize };
        let cons = vec![row(&[(0, 1.0), (1, 1.0)], RowSense::Le, 10.0)];
        let res = solve_lp_dual(&vars, &obj, &cons);
        assert_eq!(res.status, Status::Optimal);
        let x = res.x.unwrap();
        assert!(approx(x[0], 0.0), "x={x:?}");
        assert!(approx(x[1], 10.0), "x={x:?}");
    }

    /// min a+b s.t. a+2b>=6, a-b==0, a,b∈[0,1000] → 最適 (2,2) (上限は効かない)。
    #[test]
    fn lp2_minimize_with_ge_and_eq() {
        let vars = vec![var(0.0, 1000.0), var(0.0, 1000.0)];
        let obj = Objective { expr: expr(&[(0, 1.0), (1, 1.0)]), sense: Sense::Minimize };
        let cons = vec![
            row(&[(0, 1.0), (1, 2.0)], RowSense::Ge, 6.0),
            row(&[(0, 1.0), (1, -1.0)], RowSense::Eq, 0.0),
        ];
        let res = solve_lp_dual(&vars, &obj, &cons);
        assert_eq!(res.status, Status::Optimal);
        let x = res.x.unwrap();
        assert!(approx(x[0], 2.0), "x={x:?}");
        assert!(approx(x[1], 2.0), "x={x:?}");
    }

    /// min z s.t. z>=-5, z<=100, z∈[-1e6,1e6] → 最適 -5 (変数自身の上下限は効かない)。
    #[test]
    fn lp3_wide_bounds_dont_bind() {
        let vars = vec![var(-1.0e6, 1.0e6)];
        let obj = Objective { expr: expr(&[(0, 1.0)]), sense: Sense::Minimize };
        let cons = vec![
            row(&[(0, 1.0)], RowSense::Ge, -5.0),
            row(&[(0, 1.0)], RowSense::Le, 100.0),
        ];
        let res = solve_lp_dual(&vars, &obj, &cons);
        assert_eq!(res.status, Status::Optimal);
        assert!(approx(res.x.unwrap()[0], -5.0));
    }

    /// w∈[0,5], w>=10 → 実行不能。
    #[test]
    fn infeasible_detected() {
        let vars = vec![var(0.0, 5.0)];
        let obj = Objective { expr: expr(&[(0, 1.0)]), sense: Sense::Minimize };
        let cons = vec![row(&[(0, 1.0)], RowSense::Ge, 10.0)];
        let res = solve_lp_dual(&vars, &obj, &cons);
        assert_eq!(res.status, Status::Infeasible);
    }

    /// min Σ(i+1)x_i s.t. Σx_i == 5, x_i∈[0,1] (1 行)。BFRT が 1 反復で x0..x3 をフリップし
    /// x4 を入れて貪欲解 (x0..x4 = 1) に到達することを確認する。BFRT なしでは x0 が
    /// 上限 1 を超えて 5 まで動いてしまう (正しさのための機構であることの確認)。
    #[test]
    fn dual_bfrt_flips_multiple_variables_in_one_iteration() {
        let n = 10;
        let vars: Vec<VariableData> = (0..n).map(|_| var(0.0, 1.0)).collect();
        let obj = Objective { expr: expr(&(0..n).map(|i| (i, (i + 1) as f64)).collect::<Vec<_>>()), sense: Sense::Minimize };
        let cons = vec![row(&(0..n).map(|i| (i, 1.0)).collect::<Vec<_>>(), RowSense::Eq, 5.0)];

        let expected_x = [1.0, 1.0, 1.0, 1.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0];
        let check = |x: Vec<f64>| {
            let objective: f64 = obj.expr.coeffs.iter().map(|(&j, &c)| c * x[j]).sum();
            assert!(approx(objective, 15.0), "objective={objective}, x={x:?}");
            for j in 0..n {
                assert!(approx(x[j], expected_x[j]), "x[{j}]={}, x={x:?}", x[j]);
            }
        };

        let dual = solve_lp_dual(&vars, &obj, &cons);
        assert_eq!(dual.status, Status::Optimal);
        check(dual.x.unwrap());

        let ipm = solve_via_ipm(&vars, &obj, &cons);
        assert_eq!(ipm.status, Status::Optimal);
        check(ipm.x.unwrap());
    }

    /// 平行な不等式行 x+y<=10 と 2x+2y<=30 のうち、きつい方が残ること
    /// (`redundancy::reduce_inequalities`) を確認する。正解は x=10, y=0。
    #[test]
    fn parallel_inequality_rows_keep_the_tighter_one() {
        let vars = vec![var(0.0, 20.0), var(0.0, 20.0)];
        let obj = Objective { expr: expr(&[(0, 2.0), (1, 1.0)]), sense: Sense::Maximize };
        let cons = vec![
            row(&[(0, 1.0), (1, 1.0)], RowSense::Le, 10.0),
            row(&[(0, 2.0), (1, 2.0)], RowSense::Le, 30.0),
        ];
        let res = solve_lp_dual(&vars, &obj, &cons);
        assert_eq!(res.status, Status::Optimal);
        let x = res.x.unwrap();
        assert!(approx(x[0], 10.0), "x={x:?}");
        assert!(approx(x[1], 0.0), "x={x:?}");
    }

    /// min z + x s.t. z+x<=10, z∈[2,8], x∈[0,10]。z は下向きロックがなく dualfix で下限 2 に
    /// 固定されうる。誤った固定なら目的値が狂う。正解は z=2, x=0。
    #[test]
    fn dualfix_fixes_a_dominated_variable() {
        let vars = vec![var(2.0, 8.0), var(0.0, 10.0)];
        let obj = Objective { expr: expr(&[(0, 1.0), (1, 1.0)]), sense: Sense::Minimize };
        let cons = vec![row(&[(0, 1.0), (1, 1.0)], RowSense::Le, 10.0)];
        let res = solve_lp_dual(&vars, &obj, &cons);
        assert_eq!(res.status, Status::Optimal);
        let x = res.x.unwrap();
        assert!(approx(x[0], 2.0), "x={x:?}");
        assert!(approx(x[1], 0.0), "x={x:?}");
    }

    /// 列シングルトン x0 (x0 - x1 - x2 == 0 にだけ現れる) の代入と費用の畳み込みを確認する。
    /// min -3x0 + x1 + 2x2, x1+x2<=10 → 正解 x0=10, x1=10, x2=0, 目的値 -20。IPM とも照合。
    #[test]
    fn colsingleton_substitutes_singleton_equality_and_folds_cost() {
        let vars = vec![var(0.0, 20.0), var(0.0, 10.0), var(0.0, 10.0)];
        let obj = Objective { expr: expr(&[(0, -3.0), (1, 1.0), (2, 2.0)]), sense: Sense::Minimize };
        let cons = vec![
            row(&[(0, 1.0), (1, -1.0), (2, -1.0)], RowSense::Eq, 0.0),
            row(&[(1, 1.0), (2, 1.0)], RowSense::Le, 10.0),
        ];
        let check = |x: Vec<f64>| {
            assert!(approx(x[0], 10.0), "x={x:?}");
            assert!(approx(x[1], 10.0), "x={x:?}");
            assert!(approx(x[2], 0.0), "x={x:?}");
            let objective: f64 = obj.expr.coeffs.iter().map(|(&j, &c)| c * x[j]).sum();
            assert!(approx(objective, -20.0), "objective={objective}, x={x:?}");
        };

        let dual = solve_lp_dual(&vars, &obj, &cons);
        assert_eq!(dual.status, Status::Optimal);
        check(dual.x.unwrap());

        let ipm = solve_via_ipm(&vars, &obj, &cons);
        assert_eq!(ipm.status, Status::Optimal);
        check(ipm.x.unwrap());
    }

    /// 自由変数 x0 が 2 本の等式行 (x0+x1==5, x0-x2==1) を通じて `presolve::freevar` で
    /// 消去される経路を、求解全体で確認する。正解 x0=5, x1=0, x2=4。
    #[test]
    fn freevar_eliminated_through_multiple_equality_rows_end_to_end() {
        let vars = vec![var(f64::NEG_INFINITY, f64::INFINITY), var(0.0, 10.0), var(0.0, 10.0)];
        let obj = Objective { expr: expr(&[(1, 2.0), (2, 1.0)]), sense: Sense::Minimize };
        let cons = vec![
            row(&[(0, 1.0), (1, 1.0)], RowSense::Eq, 5.0),
            row(&[(0, 1.0), (2, -1.0)], RowSense::Eq, 1.0),
        ];
        let check = |x: Vec<f64>| {
            assert!(approx(x[0], 5.0), "x={x:?}");
            assert!(approx(x[1], 0.0), "x={x:?}");
            assert!(approx(x[2], 4.0), "x={x:?}");
        };

        let dual = solve_lp_dual(&vars, &obj, &cons);
        assert_eq!(dual.status, Status::Optimal);
        check(dual.x.unwrap());
    }

    /// どの行にも現れない自由変数 x0 に非零費用 → 非有界 (既定は InfeasibleOrUnbounded、
    /// 区別モードでは Unbounded)。
    #[test]
    fn freevar_leftover_unconstrained_with_nonzero_cost_is_unbounded() {
        let vars = vec![var(f64::NEG_INFINITY, f64::INFINITY), var(0.0, 10.0)];
        let obj = Objective { expr: expr(&[(0, 1.0)]), sense: Sense::Minimize };
        let cons = vec![row(&[(1, 1.0)], RowSense::Le, 5.0)];

        assert_eq!(solve_lp_dual(&vars, &obj, &cons).status, Status::InfeasibleOrUnbounded);
        let distinguish = crate::types::LpOptions { distinguish_infeasible_unbounded: true, ..Default::default() };
        assert_eq!(solve_lp_dual_with(&vars, &obj, &cons, distinguish).status, Status::Unbounded);
    }

    /// 改善半直線 (自由変数 x0) があっても残りが実行不能 (y1-y2>=1, y2-y3>=1, y3-y1>=1) なら、
    /// 区別モードでは Unbounded でなく Infeasible と報告すること。
    #[test]
    fn improving_ray_over_an_infeasible_rest_is_infeasible_when_distinguishing() {
        let vars = vec![var(f64::NEG_INFINITY, f64::INFINITY), var(0.0, f64::INFINITY), var(0.0, f64::INFINITY), var(0.0, f64::INFINITY)];
        let obj = Objective { expr: expr(&[(0, 1.0)]), sense: Sense::Minimize };
        let cons = vec![
            row(&[(1, 1.0), (2, -1.0)], RowSense::Ge, 1.0),
            row(&[(2, 1.0), (3, -1.0)], RowSense::Ge, 1.0),
            row(&[(3, 1.0), (1, -1.0)], RowSense::Ge, 1.0),
        ];

        assert_eq!(solve_lp_dual(&vars, &obj, &cons).status, Status::InfeasibleOrUnbounded);
        let distinguish = crate::types::LpOptions { distinguish_infeasible_unbounded: true, ..Default::default() };
        assert_eq!(solve_lp_dual_with(&vars, &obj, &cons, distinguish).status, Status::Infeasible);
    }

    /// どの行にも現れない費用 0 の自由変数は 0 に固定され、他の変数の最適 (x1=3) は変わらない。
    #[test]
    fn freevar_leftover_unconstrained_with_zero_cost_fixes_to_zero() {
        let vars = vec![var(f64::NEG_INFINITY, f64::INFINITY), var(0.0, 10.0)];
        let obj = Objective { expr: expr(&[(1, 1.0)]), sense: Sense::Minimize };
        let cons = vec![row(&[(1, 1.0)], RowSense::Ge, 3.0)];

        let dual = solve_lp_dual(&vars, &obj, &cons);
        assert_eq!(dual.status, Status::Optimal);
        let x = dual.x.unwrap();
        assert!(approx(x[0], 0.0), "x={x:?}");
        assert!(approx(x[1], 3.0), "x={x:?}");
    }

    /// 不等式行の対でのみ x0+x1=5, x0-x1=1 に拘束される両側無限の自由変数 2 つ
    /// (前処理で消せない残余ケース) を、分割せずに `slope_intercept_dual` が解けることを確認する。正解 (3,2)。
    #[test]
    fn freevar_residual_both_sides_infinite_only_in_inequality_rows_end_to_end() {
        let vars = vec![var(f64::NEG_INFINITY, f64::INFINITY), var(f64::NEG_INFINITY, f64::INFINITY)];
        let obj = Objective { expr: expr(&[(0, 1.0), (1, 1.0)]), sense: Sense::Minimize };
        let cons = vec![
            row(&[(0, 1.0), (1, 1.0)], RowSense::Le, 5.0),
            row(&[(0, 1.0), (1, 1.0)], RowSense::Ge, 5.0),
            row(&[(0, 1.0), (1, -1.0)], RowSense::Le, 1.0),
            row(&[(0, 1.0), (1, -1.0)], RowSense::Ge, 1.0),
        ];
        let dual = solve_lp_dual(&vars, &obj, &cons);
        assert_eq!(dual.status, Status::Optimal);
        let x = dual.x.unwrap();
        assert!(approx(x[0], 3.0), "x={x:?}");
        assert!(approx(x[1], 2.0), "x={x:?}");
    }

    /// 自由変数 x0 が不等式行 2 本にだけ現れる場合 (前処理で片側の暗黙上下限が付く)。
    /// max x0 s.t. x0+x1<=8, x0-x1<=3 → 正解 x0=5.5, x1=2.5。
    #[test]
    fn freevar_residual_only_in_inequality_rows_with_nonzero_objective_end_to_end() {
        let vars = vec![var(f64::NEG_INFINITY, f64::INFINITY), var(0.0, 10.0)];
        let obj = Objective { expr: expr(&[(0, -1.0)]), sense: Sense::Minimize };
        let cons = vec![
            row(&[(0, 1.0), (1, 1.0)], RowSense::Le, 8.0),
            row(&[(0, 1.0), (1, -1.0)], RowSense::Le, 3.0),
        ];
        let dual = solve_lp_dual(&vars, &obj, &cons);
        assert_eq!(dual.status, Status::Optimal);
        let x = dual.x.unwrap();
        assert!(approx(x[0], 5.5), "x={x:?}");
        assert!(approx(x[1], 2.5), "x={x:?}");
    }

    /// 互いにだけ結合した 2 つの自由変数 (最適解は直線 x0 - x1 = -3)。`slope_intercept_dual` の
    /// cleanup が一方を `NbStatus::Zero` に置き、正しい目的値で終わることを確認する。
    #[test]
    fn mutually_coupled_free_variables_reach_a_correct_answer() {
        let vars = vec![var(f64::NEG_INFINITY, f64::INFINITY), var(f64::NEG_INFINITY, f64::INFINITY)];
        let obj = Objective { expr: expr(&[(0, 1.0), (1, -1.0)]), sense: Sense::Minimize };
        let cons = vec![row(&[(0, 1.0), (1, -1.0)], RowSense::Le, 3.0), row(&[(0, -1.0), (1, 1.0)], RowSense::Le, 3.0)];
        let dual = solve_lp_dual(&vars, &obj, &cons);
        assert_eq!(dual.status, Status::Optimal);
        let x = dual.x.unwrap();
        assert!(x[0].is_finite() && x[1].is_finite(), "x={x:?}");
        assert!(approx(x[0] - x[1], -3.0), "x={x:?}");
    }

    /// 不等式行 1 本 (x0+x1<=8) にだけ現れる自由変数 x0 は `presolve::freevar` が完全に消去し、
    /// 構造列として残らないこと。min -x0 → 正解 x0=8, x1=0。
    #[test]
    fn freevar_in_exactly_one_inequality_row_eliminated_by_presolve_end_to_end() {
        let vars = vec![var(f64::NEG_INFINITY, f64::INFINITY), var(0.0, 10.0)];
        let obj = Objective { expr: expr(&[(0, -1.0)]), sense: Sense::Minimize };
        let cons = vec![row(&[(0, 1.0), (1, 1.0)], RowSense::Le, 8.0)];

        let pf = build_std_form_presolved(&vars, &obj, &cons, true).unwrap();
        assert!(!has_unbounded_structural(&pf), "x0 should be fully eliminated by presolve, never reaching a structural column at all");

        let check = |x: Vec<f64>| {
            assert!(approx(x[0], 8.0), "x={x:?}");
            assert!(approx(x[1], 0.0), "x={x:?}");
        };
        let dual = solve_lp_dual(&vars, &obj, &cons);
        assert_eq!(dual.status, Status::Optimal);
        check(dual.x.unwrap());
    }

    /// 等式行 x0 == x1 で消去された自由変数 x0 の代入が、x0 を含む不等式行 x0+x2<=5 にも
    /// 畳み込まれることの回帰テスト。正解 x0=5, x1=5, x2=0 (目的値 -10)。
    #[test]
    fn freevar_eliminated_via_equality_row_folds_into_a_shared_inequality_row_end_to_end() {
        let vars = vec![var(f64::NEG_INFINITY, f64::INFINITY), var(0.0, 10.0), var(0.0, 10.0)];
        let obj = Objective { expr: expr(&[(1, -2.0), (2, -1.0)]), sense: Sense::Minimize };
        let cons = vec![row(&[(0, 1.0), (1, -1.0)], RowSense::Eq, 0.0), row(&[(0, 1.0), (2, 1.0)], RowSense::Le, 5.0)];
        let check = |x: Vec<f64>| {
            assert!(approx(x[0], 5.0), "x={x:?}");
            assert!(approx(x[1], 5.0), "x={x:?}");
            assert!(approx(x[2], 0.0), "x={x:?}");
        };
        let dual = solve_lp_dual(&vars, &obj, &cons);
        assert_eq!(dual.status, Status::Optimal);
        check(dual.x.unwrap());
    }

    /// 両側無限の自由列・片側無限列・有界列・等式行が混在するときの列番号の圧縮
    /// (`new_lb`/`new_ub`/スラック番号) を確認する。正解 (3, 2, 4, 0)。
    #[test]
    fn freevar_residual_mixed_with_ordinary_and_bounded_columns_end_to_end() {
        let vars = vec![
            var(f64::NEG_INFINITY, f64::INFINITY),
            var(f64::NEG_INFINITY, f64::INFINITY),
            var(0.0, f64::INFINITY),
            var(0.0, 10.0),
        ];
        let obj = Objective { expr: expr(&[(0, 1.0), (1, 1.0), (2, 1.0)]), sense: Sense::Minimize };
        let cons = vec![
            row(&[(0, 1.0), (1, 1.0)], RowSense::Le, 5.0),
            row(&[(0, 1.0), (1, 1.0)], RowSense::Ge, 5.0),
            row(&[(0, 1.0), (1, -1.0)], RowSense::Le, 1.0),
            row(&[(0, 1.0), (1, -1.0)], RowSense::Ge, 1.0),
            row(&[(2, 1.0), (3, -1.0)], RowSense::Eq, 4.0),
        ];
        let check = |x: Vec<f64>| {
            assert!(approx(x[0], 3.0), "x={x:?}");
            assert!(approx(x[1], 2.0), "x={x:?}");
            assert!(approx(x[2], 4.0), "x={x:?}");
            assert!(approx(x[3], 0.0), "x={x:?}");
        };
        let dual = solve_lp_dual(&vars, &obj, &cons);
        assert_eq!(dual.status, Status::Optimal);
        check(dual.x.unwrap());
    }

    /// 行に現れない x0∈[0,+inf) の費用が無限側を向く → 非有界 (前処理 → 標準形 → 傾き・切片二段解法の全経路)。
    #[test]
    fn solve_lp_dual_end_to_end_unbounded_structural_column() {
        let vars = vec![var(0.0, f64::INFINITY), var(0.0, 10.0)];
        let obj = Objective { expr: expr(&[(0, -1.0)]), sense: Sense::Minimize };
        let cons = vec![row(&[(1, 1.0)], RowSense::Le, 5.0)];
        assert_eq!(solve_lp_dual(&vars, &obj, &cons).status, Status::InfeasibleOrUnbounded);
        let distinguish = crate::types::LpOptions { distinguish_infeasible_unbounded: true, ..Default::default() };
        assert_eq!(solve_lp_dual_with(&vars, &obj, &cons, distinguish).status, Status::Unbounded);
    }

    /// x0∈(-inf,10] を反転 (`x0 = 10 - y0`) して解く経路を確認する。正解 x0=10。
    #[test]
    fn lb_unbounded_below_reaches_finite_optimum() {
        let vars = vec![var(f64::NEG_INFINITY, 10.0), var(0.0, 10.0)];
        let obj = Objective { expr: expr(&[(0, -1.0)]), sense: Sense::Minimize };
        let cons = vec![row(&[(0, 1.0), (1, 1.0)], RowSense::Le, 15.0)];
        let res = solve_lp_dual(&vars, &obj, &cons);
        assert_eq!(res.status, Status::Optimal);
        let x = res.x.unwrap();
        assert!(approx(x[0], 10.0), "x={x:?}");
        let objective: f64 = obj.expr.coeffs.iter().map(|(&j, &c)| c * x[j]).sum();
        assert!(approx(objective, -10.0), "objective={objective}, x={x:?}");
    }

    /// x0∈[0,+inf) が 2 本の 3 変数等式行 (x0<=8 と x0<=6 相当) で抑えられる → 正解 x0=6。
    #[test]
    fn solve_lp_dual_end_to_end_finite_optimum_with_unbounded_structural_column() {
        let vars = vec![var(0.0, f64::INFINITY), var(0.0, 10.0), var(0.0, 10.0), var(0.0, 10.0), var(0.0, 10.0)];
        let obj = Objective { expr: expr(&[(0, -1.0)]), sense: Sense::Minimize };
        let cons = vec![row(&[(0, 1.0), (1, 1.0), (2, 1.0)], RowSense::Eq, 8.0), row(&[(0, 1.0), (3, 1.0), (4, 1.0)], RowSense::Eq, 6.0)];
        let res = solve_lp_dual(&vars, &obj, &cons);
        assert_eq!(res.status, Status::Optimal);
        let x = res.x.unwrap();
        assert!(approx(x[0], 6.0), "x={x:?}");
        let objective: f64 = obj.expr.coeffs.iter().map(|(&j, &c)| c * x[j]).sum();
        assert!(approx(objective, -6.0), "objective={objective}, x={x:?}");
    }

    /// `pf.std` に無限の上下限を持つ構造列が残っているか。
    fn has_unbounded_structural(pf: &PresolvedForm) -> bool {
        let n_orig = pf.std.n_total - pf.std.n_rows;
        (0..n_orig).any(|j| pf.std.lb[j] == f64::NEG_INFINITY || pf.std.ub[j] == f64::INFINITY)
    }

    /// 前処理後も残る片側無限の上下限が、標準形で無限のまま残ること (有界問題では無限列なし)。
    #[test]
    fn surviving_one_sided_bounds_stay_infinite_in_std_form() {
        let vars = vec![var(0.0, 10.0), var(0.0, 10.0)];
        let obj = Objective { expr: expr(&[(0, 1.0), (1, 1.0)]), sense: Sense::Minimize };
        let cons = vec![row(&[(0, 1.0), (1, 1.0)], RowSense::Le, 10.0)];
        let pf = build_std_form_presolved(&vars, &obj, &cons, true).unwrap();
        assert!(!has_unbounded_structural(&pf));

        // 行に現れず費用が無限側を向く片側無限の変数は前処理を生き残り、ub は無限のまま。
        let vars = vec![var(0.0, f64::INFINITY), var(0.0, 10.0)];
        let obj = Objective { expr: expr(&[(0, -1.0)]), sense: Sense::Minimize };
        let cons = vec![row(&[(1, 1.0)], RowSense::Le, 5.0)];
        let pf = build_std_form_presolved(&vars, &obj, &cons, true).unwrap();
        assert!(has_unbounded_structural(&pf));
        assert_eq!(pf.std.ub[0], f64::INFINITY, "a surviving infinite bound must be left in place");
    }

    /// doubleton 等式 4x0 + 2x1 == 12 で係数の大きい x0 を消去し、x0 を含む別の行も書き換えること。
    /// 正解 x0=3, x1=0, x2=0 (目的値 -9)。IPM とも照合。
    #[test]
    fn doubleton_eliminates_larger_coefficient_variable_and_rewrites_other_row() {
        let vars = vec![var(0.0, 20.0), var(0.0, 10.0), var(0.0, 10.0)];
        let obj = Objective { expr: expr(&[(0, -3.0), (1, 1.0), (2, 2.0)]), sense: Sense::Minimize };
        let cons = vec![
            row(&[(0, 4.0), (1, 2.0)], RowSense::Eq, 12.0),
            row(&[(0, 1.0), (2, 1.0)], RowSense::Le, 8.0),
            row(&[(1, 1.0), (2, 1.0)], RowSense::Le, 10.0),
        ];
        let check = |x: Vec<f64>| {
            assert!(approx(x[0], 3.0), "x={x:?}");
            assert!(approx(x[1], 0.0), "x={x:?}");
            assert!(approx(x[2], 0.0), "x={x:?}");
            let objective: f64 = obj.expr.coeffs.iter().map(|(&j, &c)| c * x[j]).sum();
            assert!(approx(objective, -9.0), "objective={objective}, x={x:?}");
        };

        let dual = solve_lp_dual(&vars, &obj, &cons);
        assert_eq!(dual.status, Status::Optimal);
        check(dual.x.unwrap());

        let ipm = solve_via_ipm(&vars, &obj, &cons);
        assert_eq!(ipm.status, Status::Optimal);
        check(ipm.x.unwrap());
    }

    /// 同じパスで連鎖する 2 つの doubleton 消去 (x0 は x1 で、x1 は x2 で表される) の
    /// 復元順序を確認する。正解 x0=3, x1=0, x2=10 (目的値 -3)。IPM の後処理でも照合。
    #[test]
    fn doubleton_chain_within_one_pass_recovers_correctly() {
        let vars = vec![var(0.0, 20.0), var(0.0, 20.0), var(0.0, 20.0)];
        let obj = Objective { expr: expr(&[(0, -1.0)]), sense: Sense::Minimize };
        let cons = vec![
            row(&[(0, 4.0), (1, 2.0)], RowSense::Eq, 12.0),
            row(&[(1, 5.0), (2, 1.0)], RowSense::Eq, 10.0),
        ];
        let check = |x: Vec<f64>| {
            assert!(approx(x[0], 3.0), "x={x:?}");
            assert!(approx(x[1], 0.0), "x={x:?}");
            assert!(approx(x[2], 10.0), "x={x:?}");
            let objective: f64 = obj.expr.coeffs.iter().map(|(&j, &c)| c * x[j]).sum();
            assert!(approx(objective, -3.0), "objective={objective}, x={x:?}");
        };

        let dual = solve_lp_dual(&vars, &obj, &cons);
        assert_eq!(dual.status, Status::Optimal);
        check(dual.x.unwrap());

        // 連鎖した doubleton 代入を IPM 側の後処理 (`unscale_with_substitutions`) でも確認する。
        let ipm = solve_via_ipm(&vars, &obj, &cons);
        assert_eq!(ipm.status, Status::Optimal);
        check(ipm.x.unwrap());
    }

    /// 重複/定数倍の等式行が前処理 (`redundancy::reduce_equalities`) で落とされること。正解 (2,2)。
    #[test]
    fn duplicate_equality_rows_via_shared_presolve() {
        let vars = vec![var(0.0, 10.0), var(0.0, 10.0)];
        let obj = Objective { expr: expr(&[(0, 1.0), (1, 1.0)]), sense: Sense::Minimize };
        let cons = vec![
            row(&[(0, 1.0), (1, 1.0)], RowSense::Eq, 4.0),
            row(&[(0, 2.0), (1, 2.0)], RowSense::Eq, 8.0), // 上の行の定数倍
            row(&[(0, 1.0), (1, 1.0)], RowSense::Eq, 4.0), // 完全な重複
            row(&[(0, 1.0), (1, -1.0)], RowSense::Eq, 0.0),
        ];
        let res = solve_lp_dual(&vars, &obj, &cons);
        assert_eq!(res.status, Status::Optimal);
        let x = res.x.unwrap();
        assert!(approx(x[0], 2.0), "x={x:?}");
        assert!(approx(x[1], 2.0), "x={x:?}");
    }

    /// 独立な 2 ブロック (変数 0,1 と 2,3,4) を連結成分分解で別々に解いて組み立てること。
    /// 正解 x = (0,4,10,5,0), 目的値 -36。
    #[test]
    fn disconnected_model_solves_via_connected_component_split() {
        let vars = vec![var(0.0, 10.0), var(0.0, 10.0), var(0.0, 10.0), var(0.0, 10.0), var(0.0, 10.0)];
        let obj = Objective {
            expr: expr(&[(0, 2.0), (1, 1.0), (2, -3.0), (3, -2.0), (4, -1.0)]),
            sense: Sense::Minimize,
        };
        let cons = vec![
            row(&[(0, 1.0), (1, 1.0)], RowSense::Ge, 4.0),
            row(&[(2, 1.0), (3, 1.0), (4, 1.0)], RowSense::Le, 15.0),
        ];
        let res = solve_lp_dual(&vars, &obj, &cons);
        assert_eq!(res.status, Status::Optimal);
        let x = res.x.unwrap();
        assert!(approx(x[0], 0.0), "x={x:?}");
        assert!(approx(x[1], 4.0), "x={x:?}");
        assert!(approx(x[2], 10.0), "x={x:?}");
        assert!(approx(x[3], 5.0), "x={x:?}");
        assert!(approx(x[4], 0.0), "x={x:?}");
        let obj_val = 2.0 * x[0] + x[1] - 3.0 * x[2] - 2.0 * x[3] - x[4];
        assert!(approx(obj_val, -36.0), "obj={obj_val}");
    }

    /// 一方の成分が実行不能なら、他方が実行可能でも全体は Infeasible と報告すること。
    #[test]
    fn disconnected_model_reports_infeasible_when_either_component_is() {
        let vars = vec![var(0.0, 1.0), var(0.0, 10.0)];
        let obj = Objective { expr: expr(&[(0, 1.0), (1, 1.0)]), sense: Sense::Minimize };
        let cons = vec![row(&[(0, 1.0)], RowSense::Ge, 5.0), row(&[(1, 1.0)], RowSense::Le, 10.0)];
        assert_eq!(solve_lp_dual(&vars, &obj, &cons).status, Status::Infeasible);
    }

    /// 250 個の独立な 1 変数ブロック (各 x_i <= (i%7)+1) を解き、各最適値を確認する。
    #[test]
    fn many_independent_singleton_components_exercise_the_parallel_split_path() {
        /// ブロック (変数) の数。
        const N: usize = 250;
        let vars: Vec<VariableData> = (0..N).map(|_| var(0.0, 20.0)).collect();
        let obj = Objective { expr: expr(&(0..N).map(|i| (i, -1.0)).collect::<Vec<_>>()), sense: Sense::Minimize };
        let cons: Vec<ConstraintRow> = (0..N).map(|i| row(&[(i, 1.0)], RowSense::Le, ((i % 7) + 1) as f64)).collect();
        let res = solve_lp_dual(&vars, &obj, &cons);
        assert_eq!(res.status, Status::Optimal);
        let x = res.x.unwrap();
        for i in 0..N {
            let expected = ((i % 7) + 1) as f64;
            assert!(approx(x[i], expected), "x[{i}]={} expected={expected}", x[i]);
        }
    }

    /// 前処理を通さず直接作る、各 `k` 変数の独立な 2 ブロックの標準形。ブロック `b` は
    /// `min -Σ (j+1) x_j  s.t. Σ x_j <= caps[b], x∈[0,1]` (単位重みの連続ナップサック)。
    fn two_block_knapsack_std_form(k: usize, caps: [f64; 2]) -> StdForm {
        let n_orig = 2 * k;
        let n_total = n_orig + 2;
        let mut rows: Vec<Vec<(usize, f64)>> = Vec::new();
        for b in 0..2 {
            let mut row: Vec<(usize, f64)> = (0..k).map(|j| (b * k + j, 1.0)).collect();
            row.push((n_orig + b, 1.0));
            rows.push(row);
        }
        let (rows, cols) = freeze_std_matrices(&rows, n_total);
        let mut c: Vec<f64> = (0..n_orig).map(|j| -((j % k) as f64 + 1.0)).collect();
        c.extend([0.0, 0.0]);
        let lb = vec![0.0; n_total];
        let mut ub = vec![1.0; n_orig];
        ub.extend([f64::INFINITY, f64::INFINITY]);
        StdForm { n_total, n_rows: 2, c, rows, cols, b: caps.to_vec(), lb, ub, b_tol: Vec::new(), tags: None, off: ObjOffset::default() }
    }

    /// 各 250 変数の 2 ブロック (`PARALLEL_COMPONENT_MIN_VARS` 以上) を rayon 並列の傾き・切片二段解法で解くこと。
    #[test]
    fn large_independent_components_are_solved_by_parallel_slope_intercept_calls() {
        /// 1 ブロックあたりの変数数。
        const K: usize = 250;
        assert!(K >= PARALLEL_COMPONENT_MIN_VARS);
        let std = two_block_knapsack_std_form(K, [100.5, 30.25]);
        let (components, has_row) = connected_components_of_std_form(&std).expect("two blocks");
        assert_eq!(components.iter().filter(|c| c.len() > 1 || has_row[c[0]]).count(), 2);

        let res = solve_std_form_decomposed(&std, &crate::types::LpOptions::default());
        assert_eq!(res.status, Status::Optimal);
        let x = res.x.unwrap();
        assert_eq!(x.len(), 2 * K);
        for (b, cap) in [(0usize, 100.5f64), (1, 30.25)] {
            let whole = cap.floor() as usize;
            for j in 0..K {
                // ブロック内で添字が大きいほど費用 (の絶対値) が大きい。
                let rank = K - 1 - j;
                let expected = if rank < whole { 1.0 } else if rank == whole { cap - whole as f64 } else { 0.0 };
                assert!(approx(x[b * K + j], expected), "block {b} x[{j}]={} expected={expected}", x[b * K + j]);
            }
        }
    }

    /// [`combine_component_statuses`] の状態合成規則を確認する。
    #[test]
    fn component_statuses_combine_soundly() {
        use Status::*;
        let combine = |v: &[Status]| combine_component_statuses(v.iter());
        assert_eq!(combine(&[Optimal, Optimal]), Optimal);
        assert_eq!(combine(&[Optimal, Infeasible]), Infeasible);
        assert_eq!(combine(&[Unbounded, Infeasible]), Infeasible);
        assert_eq!(combine(&[NotSolved, Infeasible]), Infeasible);
        assert_eq!(combine(&[Optimal, Unbounded]), Unbounded);
        // 未解決の成分があると Unbounded とは言えないが、有限最適解なしは言える。
        assert_eq!(combine(&[Unbounded, NotSolved]), InfeasibleOrUnbounded);
        assert_eq!(combine(&[InfeasibleOrUnbounded, NotSolved]), InfeasibleOrUnbounded);
        assert_eq!(combine(&[InfeasibleOrUnbounded, Unbounded]), InfeasibleOrUnbounded);
        assert_eq!(combine(&[Optimal, NotSolved]), NotSolved);
    }

    /// 矛盾する等式行 (x+y==4 と x+y==5) は前処理ではなくソルバが実行不能と検出すること。
    #[test]
    fn contradictory_equality_rows_detected_infeasible() {
        let vars = vec![var(0.0, 10.0), var(0.0, 10.0)];
        let obj = Objective { expr: expr(&[(0, 1.0), (1, 1.0)]), sense: Sense::Minimize };
        let cons = vec![
            row(&[(0, 1.0), (1, 1.0)], RowSense::Eq, 4.0),
            row(&[(0, 1.0), (1, 1.0)], RowSense::Eq, 5.0),
        ];
        assert_eq!(solve_lp_dual(&vars, &obj, &cons).status, Status::Infeasible);
    }

    /// 同じ列の 1 列だけの等式が前処理の同じ回に 2 本でき、値が食い違う問題 (x = 3 から y = 2.5 と y = 2)。0.3.7 は x = 3、y = 2 を
    /// 「最適」と返していた (`presolve::rowsingleton`、analysis/intprobe_20261227)
    #[test]
    fn two_singleton_rows_with_different_values_are_infeasible() {
        let vars = vec![var(0.0, 20.0), var(0.0, 8.0)];
        let obj = Objective { expr: expr(&[(0, 3.0), (1, 4.0)]), sense: Sense::Minimize };
        let cons = vec![
            row(&[(0, -1.0), (1, 2.0)], RowSense::Eq, 2.0),
            row(&[(0, 2.0), (1, -1.0)], RowSense::Eq, 4.0),
            row(&[(0, -1.0)], RowSense::Eq, -3.0),
        ];
        assert_eq!(solve_lp_dual(&vars, &obj, &cons).status, Status::Infeasible);
    }

    /// 代入で打ち消した係数の丸めの残り (1e-16 ほど) を係数として残し、それで割って自由列を 1e16 ほどに固定すると、非有界の LP に「最適」と答える
    /// (scripts/mip_fuzz_eqtri.py --kind free の種 1012393。`ENOMOTO_T_DOUBLETON_RESIDUE`)
    #[test]
    fn a_cancelled_coefficient_does_not_fix_a_free_column() {
        let inf = f64::INFINITY;
        let vars = vec![var(-inf, inf), var(0.0, inf), var(-inf, inf), var(0.0, inf)];
        let obj = Objective { expr: expr(&[(0, 14.0), (1, -7.0), (3, 6.0)]), sense: Sense::Minimize };
        let cons = vec![
            row(&[(0, 1.0), (1, 1.0)], RowSense::Eq, 7.0),
            row(&[(1, 2.0), (0, 2.0)], RowSense::Eq, 14.0),
            row(&[(2, -1.0), (1, -3.0), (0, -3.0)], RowSense::Ge, -23.0),
            row(&[(0, -1.0)], RowSense::Ge, -4.0),
            row(&[(3, 2.0), (2, -1.0)], RowSense::Eq, -2.0),
        ];
        let st = solve_lp_dual(&vars, &obj, &cons).status;
        assert!(matches!(st, Status::Unbounded | Status::InfeasibleOrUnbounded), "{st:?}");
    }

    /// 単一変数行 w>=10 が変数自身の上限 5 と矛盾する場合、伝播の整合性検査で実行不能とされること。
    #[test]
    fn single_variable_ge_row_conflicting_with_own_bound_is_infeasible() {
        let vars = vec![var(0.0, 5.0)];
        let obj = Objective { expr: expr(&[(0, 1.0)]), sense: Sense::Minimize };
        let cons = vec![row(&[(0, 1.0)], RowSense::Ge, 10.0)];
        assert_eq!(solve_lp_dual(&vars, &obj, &cons).status, Status::Infeasible);
    }

    /// 0/1 ナップサックの LP 緩和 (最適値 240、整数最適 220 より良い)。
    #[test]
    fn knapsack_lp_relaxation() {
        let vars = vec![var(0.0, 1.0), var(0.0, 1.0), var(0.0, 1.0)];
        let obj = Objective { expr: expr(&[(0, 60.0), (1, 100.0), (2, 120.0)]), sense: Sense::Maximize };
        let cons = vec![row(&[(0, 10.0), (1, 20.0), (2, 30.0)], RowSense::Le, 50.0)];
        let res = solve_lp_dual(&vars, &obj, &cons);
        assert_eq!(res.status, Status::Optimal);
        let x = res.x.unwrap();
        let obj_val = 60.0 * x[0] + 100.0 * x[1] + 120.0 * x[2];
        // LP 緩和の最適値は 240 (x2=x3=1, x1=0)。
        assert!(approx(obj_val, 240.0), "obj={obj_val} x={x:?}");
    }

    /// 60 変数の連鎖制約 LP (FT_CHECK_INTERVAL を超える基底変更で周期検査を通る) の目的値を
    /// 独立な IPM ソルバと照合する。
    #[test]
    fn larger_lp_matches_independent_ipm_solver_and_exercises_ft_triggers() {
        let n = 60;
        let vars: Vec<VariableData> = (0..n).map(|_| var(0.0, 8.0)).collect();
        let obj_terms: Vec<(usize, f64)> = (0..n).map(|i| (i, 1.0 + (i % 4) as f64)).collect();
        let obj = Objective { expr: expr(&obj_terms), sense: Sense::Maximize };

        let mut cons: Vec<ConstraintRow> = Vec::new();
        for i in 0..(n - 1) {
            cons.push(row(&[(i, 1.0), (i + 1, 1.0)], RowSense::Le, 10.0));
        }
        cons.push(row(&(0..n).map(|i| (i, 1.0)).collect::<Vec<_>>(), RowSense::Le, 220.0));
        // スラック基底からは実行不能になる行 (第 1 段階の仕事を発生させる)。
        cons.push(row(&(0..n).map(|i| (i, 1.0)).collect::<Vec<_>>(), RowSense::Ge, 40.0));

        let res = solve_lp_dual(&vars, &obj, &cons);
        assert_eq!(res.status, Status::Optimal);
        let x = res.x.unwrap();
        let obj_val: f64 = obj_terms.iter().map(|&(j, c)| c * x[j]).sum();

        let ipm_res = solve_via_ipm(&vars, &obj, &cons);
        assert_eq!(ipm_res.status, Status::Optimal);
        let ipm_obj = ipm_res.objective.unwrap();

        assert!((obj_val - ipm_obj).abs() < 1e-4, "simplex_obj={obj_val} ipm_obj={ipm_obj} x={x:?}");
    }

    /// lp1 と同じ LP。双対クラッシュが x=y=10 (主実行不能・双対実行可能) から始まる本物の双対ピボット。
    #[test]
    fn dual_lp1_matches_primal() {
        let vars = vec![var(0.0, 10.0), var(0.0, 10.0)];
        let obj = Objective { expr: expr(&[(0, 1.0), (1, 2.0)]), sense: Sense::Maximize };
        let cons = vec![row(&[(0, 1.0), (1, 1.0)], RowSense::Le, 10.0)];
        let res = solve_lp_dual(&vars, &obj, &cons);
        assert_eq!(res.status, Status::Optimal);
        let x = res.x.unwrap();
        assert!(approx(x[0], 0.0), "x={x:?}");
        assert!(approx(x[1], 10.0), "x={x:?}");
    }

    /// lp2 と同じ LP を双対法で解く。
    #[test]
    fn dual_lp2_matches_primal() {
        let vars = vec![var(0.0, 1000.0), var(0.0, 1000.0)];
        let obj = Objective { expr: expr(&[(0, 1.0), (1, 1.0)]), sense: Sense::Minimize };
        let cons = vec![
            row(&[(0, 1.0), (1, 2.0)], RowSense::Ge, 6.0),
            row(&[(0, 1.0), (1, -1.0)], RowSense::Eq, 0.0),
        ];
        let res = solve_lp_dual(&vars, &obj, &cons);
        assert_eq!(res.status, Status::Optimal);
        let x = res.x.unwrap();
        assert!(approx(x[0], 2.0), "x={x:?}");
        assert!(approx(x[1], 2.0), "x={x:?}");
    }

    /// ナップサック LP 緩和を双対法で解く (最適値 240)。
    #[test]
    fn dual_knapsack_lp_relaxation() {
        let vars = vec![var(0.0, 1.0), var(0.0, 1.0), var(0.0, 1.0)];
        let obj = Objective { expr: expr(&[(0, 60.0), (1, 100.0), (2, 120.0)]), sense: Sense::Maximize };
        let cons = vec![row(&[(0, 10.0), (1, 20.0), (2, 30.0)], RowSense::Le, 50.0)];
        let res = solve_lp_dual(&vars, &obj, &cons);
        assert_eq!(res.status, Status::Optimal);
        let x = res.x.unwrap();
        let obj_val = 60.0 * x[0] + 100.0 * x[1] + 120.0 * x[2];
        assert!(approx(obj_val, 240.0), "obj={obj_val} x={x:?}");
    }

    /// `larger_lp_matches_independent_ipm_solver_and_exercises_ft_triggers` と同じ LP を双対法で解き IPM と照合する。
    #[test]
    fn dual_larger_lp_matches_independent_ipm_solver() {
        let n = 60;
        let vars: Vec<VariableData> = (0..n).map(|_| var(0.0, 8.0)).collect();
        let obj_terms: Vec<(usize, f64)> = (0..n).map(|i| (i, 1.0 + (i % 4) as f64)).collect();
        let obj = Objective { expr: expr(&obj_terms), sense: Sense::Maximize };

        let mut cons: Vec<ConstraintRow> = Vec::new();
        for i in 0..(n - 1) {
            cons.push(row(&[(i, 1.0), (i + 1, 1.0)], RowSense::Le, 10.0));
        }
        cons.push(row(&(0..n).map(|i| (i, 1.0)).collect::<Vec<_>>(), RowSense::Le, 220.0));
        cons.push(row(&(0..n).map(|i| (i, 1.0)).collect::<Vec<_>>(), RowSense::Ge, 40.0));

        let res = solve_lp_dual(&vars, &obj, &cons);
        assert_eq!(res.status, Status::Optimal);
        let x = res.x.unwrap();
        let obj_val: f64 = obj_terms.iter().map(|&(j, c)| c * x[j]).sum();

        let ipm_res = solve_via_ipm(&vars, &obj, &cons);
        assert_eq!(ipm_res.status, Status::Optimal);
        let ipm_obj = ipm_res.objective.unwrap();

        assert!((obj_val - ipm_obj).abs() < 1e-4, "dual_obj={obj_val} ipm_obj={ipm_obj} x={x:?}");
    }

    /// 内点法 + クロスオーバー (`LpOptions::ipm_crossover`) が単体法と同じ最適値を返し、内点法が
    /// 収束してクロスオーバーの全段 (`cleanup_end`) まで進むこと (単体法への解き直しでないこと)。
    #[test]
    fn ipm_crossover_matches_simplex() {
        let n = 60;
        let vars: Vec<VariableData> = (0..n).map(|_| var(0.0, 8.0)).collect();
        let obj_terms: Vec<(usize, f64)> = (0..n).map(|i| (i, 1.0 + (i % 4) as f64)).collect();
        let obj = Objective { expr: expr(&obj_terms), sense: Sense::Maximize };
        let mut cons: Vec<ConstraintRow> = Vec::new();
        for i in 0..(n - 1) {
            cons.push(row(&[(i, 1.0), (i + 1, 1.0)], RowSense::Le, 10.0));
        }
        cons.push(row(&(0..n).map(|i| (i, 1.0)).collect::<Vec<_>>(), RowSense::Le, 220.0));
        cons.push(row(&(0..n).map(|i| (i, 1.0)).collect::<Vec<_>>(), RowSense::Ge, 40.0));
        let res = solve_lp_dual(&vars, &obj, &cons);
        let x = res.x.unwrap();
        let ref_obj: f64 = obj_terms.iter().map(|&(j, c)| c * x[j]).sum();

        // クロスオーバーが (単体法への解き直しなしで) 結果を出すこと。
        let pf = build_std_form_presolved(&vars, &obj, &cons, true).ok().unwrap();
        assert!(crossover::solve_ipm_crossover(&pf.std).is_some_and(|r| r.status == Status::Optimal));
        let opts = crate::types::LpOptions { ipm_crossover: true, ..Default::default() };
        let res = solve_lp_dual_with(&vars, &obj, &cons, opts);
        assert_eq!(res.status, Status::Optimal);
        let x = res.x.unwrap();
        let xo_obj: f64 = obj_terms.iter().map(|&(j, c)| c * x[j]).sum();
        assert!((ref_obj - xo_obj).abs() < 1e-7 * ref_obj.abs().max(1.0), "simplex={ref_obj} crossover={xo_obj}");
        for (i, c) in cons.iter().enumerate() {
            let lhs: f64 = c.expr.coeffs.iter().map(|(&j, &a)| a * x[j]).sum();
            let ok = match c.sense {
                RowSense::Le => lhs <= c.rhs + 1e-7,
                RowSense::Ge => lhs >= c.rhs - 1e-7,
                RowSense::Eq => (lhs - c.rhs).abs() <= 1e-7,
            };
            assert!(ok, "row {i} violated: lhs={lhs} rhs={}", c.rhs);
        }
    }

    /// 最適面が 1 点でない (主の最適解が一意でない) LP: 内点法は最適面の内部 (解析的中心) に収束するので、
    /// クロスオーバーの主の押し出しが頂点まで動かす必要がある。結果は頂点 (各変数が 0 か上限) になる。
    #[test]
    fn ipm_crossover_reaches_vertex_on_degenerate_optimal_face() {
        // max x0 + x1 + x2 + x3  s.t. x0 + x1 + x2 + x3 <= 2, 0 <= x <= 1 (最適値 2 の面は 4 次元の内部を持つ)
        let n = 4;
        let vars: Vec<VariableData> = (0..n).map(|_| var(0.0, 1.0)).collect();
        let terms: Vec<(usize, f64)> = (0..n).map(|i| (i, 1.0)).collect();
        let obj = Objective { expr: expr(&terms), sense: Sense::Maximize };
        let cons = vec![row(&terms, RowSense::Le, 2.0), row(&[(0, 1.0), (1, -1.0)], RowSense::Le, 0.5)];
        let opts = crate::types::LpOptions { ipm_crossover: true, ..Default::default() };
        let res = solve_lp_dual_with(&vars, &obj, &cons, opts);
        assert_eq!(res.status, Status::Optimal);
        let x = res.x.unwrap();
        assert!((x.iter().sum::<f64>() - 2.0).abs() < 1e-8, "x={x:?}");
        // 頂点: 4 変数・2 行なので、境界にない変数は高々 2 個。
        let interior = x.iter().filter(|&&v| v > 1e-8 && v < 1.0 - 1e-8).count();
        assert!(interior <= 2, "not a vertex: x={x:?}");
    }

    /// 同時実行 (`race::solve_race`) が単体法と同じ最適値を返すこと。実行不能な問題では、内点法 + クロスオーバー
    /// 側は結論を出さず (`None`)、二段解法側の `Infeasible` が採られること。
    #[test]
    fn staged_ipm_gives_the_same_verdicts_as_simplex() {
        let opts = crate::types::LpOptions { distinguish_infeasible_unbounded: true, ipm_crossover: true, ..Default::default() };
        let n = 60;
        let vars: Vec<VariableData> = (0..n).map(|_| var(0.0, 8.0)).collect();
        let obj_terms: Vec<(usize, f64)> = (0..n).map(|i| (i, 1.0 + (i % 4) as f64)).collect();
        let obj = Objective { expr: expr(&obj_terms), sense: Sense::Maximize };
        let mut cons: Vec<ConstraintRow> = Vec::new();
        for i in 0..(n - 1) {
            cons.push(row(&[(i, 1.0), (i + 1, 1.0)], RowSense::Le, 10.0));
        }
        cons.push(row(&(0..n).map(|i| (i, 1.0)).collect::<Vec<_>>(), RowSense::Ge, 40.0));
        let x = solve_lp_dual(&vars, &obj, &cons).x.unwrap();
        let ref_obj: f64 = obj_terms.iter().map(|&(j, c)| c * x[j]).sum();
        let pf = build_std_form_presolved(&vars, &obj, &cons, false).ok().unwrap();
        let res = solve_staged_ipm(&pf.std, &opts);
        assert_eq!(res.status, Status::Optimal);
        let res = unscale_result(res, &pf.scaling, &pf.postsolve_log, &pf.orig_of_kept, &pf.sign, &pf.fixed_values, &pf.shift, n);
        let x = res.x.unwrap();
        let got: f64 = obj_terms.iter().map(|&(j, c)| c * x[j]).sum();
        assert!((got - ref_obj).abs() < 1e-7 * ref_obj.abs().max(1.0), "staged={got} simplex={ref_obj}");

        // 実行不能: 隣接 2 変数の和 <= 10 なのに全体の和 >= 400。
        let mut bad = cons.clone();
        bad.push(row(&(0..n).map(|i| (i, 1.0)).collect::<Vec<_>>(), RowSense::Ge, 400.0));
        if let Ok(pf) = build_std_form_presolved(&vars, &obj, &bad, false) {
            assert_eq!(solve_staged_ipm(&pf.std, &opts).status, Status::Infeasible);
        }

        // 非有界: 上限の無い変数を最大化 (隣接の和の制約を外し、x_k - x_{k+1} <= 1 の鎖にする)。
        let uvars: Vec<VariableData> = (0..n).map(|_| var(0.0, f64::INFINITY)).collect();
        let mut ucons: Vec<ConstraintRow> = Vec::new();
        for i in 0..(n - 1) {
            ucons.push(row(&[(i, 1.0), (i + 1, -1.0)], RowSense::Le, 1.0));
        }
        if let Ok(pf) = build_std_form_presolved(&uvars, &obj, &ucons, false) {
            assert_eq!(solve_staged_ipm(&pf.std, &opts).status, Status::Unbounded);
        }
        // 実行不能かつ非有界の可能性がある形: 非有界な目的と矛盾する制約。
        let mut ubad = ucons.clone();
        ubad.push(row(&[(0, 1.0)], RowSense::Le, -1.0));
        ubad.push(row(&[(1, 1.0), (2, 1.0)], RowSense::Ge, 3.0));
        if let Ok(pf) = build_std_form_presolved(&uvars, &obj, &ubad, false) {
            assert_eq!(solve_staged_ipm(&pf.std, &opts).status, Status::Infeasible);
        }
    }

    #[test]
    fn race_matches_simplex_and_keeps_infeasibility_verdict() {
        let n = 60;
        let vars: Vec<VariableData> = (0..n).map(|_| var(0.0, 8.0)).collect();
        let obj_terms: Vec<(usize, f64)> = (0..n).map(|i| (i, 1.0 + (i % 4) as f64)).collect();
        let obj = Objective { expr: expr(&obj_terms), sense: Sense::Maximize };
        let mut cons: Vec<ConstraintRow> = Vec::new();
        for i in 0..(n - 1) {
            cons.push(row(&[(i, 1.0), (i + 1, 1.0)], RowSense::Le, 10.0));
        }
        cons.push(row(&(0..n).map(|i| (i, 1.0)).collect::<Vec<_>>(), RowSense::Ge, 40.0));
        let x = solve_lp_dual(&vars, &obj, &cons).x.unwrap();
        let ref_obj: f64 = obj_terms.iter().map(|&(j, c)| c * x[j]).sum();
        let pf = build_std_form_presolved(&vars, &obj, &cons, false).ok().unwrap();
        let res = race::solve_race(std::sync::Arc::new(pf.std), Default::default());
        assert_eq!(res.status, Status::Optimal);
        let res = unscale_result(res, &pf.scaling, &pf.postsolve_log, &pf.orig_of_kept, &pf.sign, &pf.fixed_values, &pf.shift, n);
        let x = res.x.unwrap();
        let got: f64 = obj_terms.iter().map(|&(j, c)| c * x[j]).sum();
        assert!((got - ref_obj).abs() < 1e-7 * ref_obj.abs().max(1.0), "race={got} simplex={ref_obj}");

        // 実行不能: 隣接 2 変数の和 <= 10 なのに全体の和 >= 400。
        let mut bad = cons.clone();
        bad.push(row(&(0..n).map(|i| (i, 1.0)).collect::<Vec<_>>(), RowSense::Ge, 400.0));
        if let Ok(pf) = build_std_form_presolved(&vars, &obj, &bad, false) {
            let res = race::solve_race(std::sync::Arc::new(pf.std), Default::default());
            assert_eq!(res.status, Status::Infeasible);
        }
    }
}

/// 試作 `ENOMOTO_MIP_BG_CUTS_DSE=g` ([`mip_lp::TwoStageLp::recompute_dse_exact`]): 基底 (LU) の厳密な DSE 重み
/// (基底位置順)。`stop` が真を返したら途中でやめて `None` (32 行ごとに見る)。
pub(crate) fn exact_dse_weights_stoppable(m: usize, lu: &sparse_lu::FtLu, stop: &dyn Fn() -> bool) -> Option<Vec<f64>> {
    DseState::from_basis_stoppable(m, lu, stop).map(|s| s.w)
}
