//! 制約伝播 (constraint propagation) による変数境界の強化。
//!
//! Achterberg, Bixby, Gu, Rothberg, Weninger, *"Presolve Reductions in
//! Mixed Integer Programming"* (ZIB Report 16-44) §3.1-3.2 に基づく。
//! 行 `sum_j a_ij x_j <= b_i` の最小/最大活動度 (activity)
//!
//!   inf{A_i. x} = sum_{a_ij>0} a_ij * lb_j + sum_{a_ij<0} a_ij * ub_j
//!   sup{A_i. x} = sum_{a_ij>0} a_ij * ub_j + sum_{a_ij<0} a_ij * lb_j
//!
//! を使い、
//! - `sup <= b + eps` なら行は冗長 (常に満たされる) なので削除、
//! - `inf > b + eps` なら問題は実行不能、
//! - `inf == b` なら強制行 (forcing row): 全変数を最小活動度側の境界に固定して行を削除、
//! - それ以外は「x_k を除いた最小活動度」から x_k の境界を締める (ZIB Report 16-44 §3.2)。
//!
//! このコードベースでは変数境界は `G x <= h` の単一変数行として畳み込まれて
//! いるため、まず [`extract_bounds`] で `lb`/`ub` と多変数行 (real rows) に
//! 分離し、`passes` 回まで伝播を反復する (Gauss-Seidel 型: 同じパス内で前の
//! 行が締めた境界を後の行が読む。行並列化すると収束挙動が変わるので逐次)。
//! 等式系 `A x = b` 側の伝播は [`propagate_equalities`] が行う。
//!
//! 開発経緯・並列化を見送った理由などは改良履歴メモを参照。

use crate::sparse::{FaerCsr, CsrRowBuilder, csr_from_rows, csr_row_iter, csr_row_vec};
use crate::params::presolve::{EMPTY_ROW_FEAS_TOL, EQPROP_RELTOL, FORCING_SLACK_REL, PROPAGATE_EPS, PROP_CANCEL_GUARD, PROP_RELTOL, PROP_RELTOL_CONT};
use super::infeas_tol;

/// 伝播のパスの打ち切り条件 ([`propagate_split`]・[`propagate_equalities`])。
///
/// 行も上下限も変わらなくなったパスではいつも止まる。そのほかに:
/// - `min_passes` パスまでは、変化があれば (どんなに小さくても) 続ける。
/// - それを超えたパスでは有意な境界の変化 (無限の境界が有限になる・有限の境界が相対 `sig_reltol` を超えて動く)
///   だけを適用し、直前のパスに有意な変化 (行の削除・強制行による固定を含む) があったときだけ続ける。
///   巡回的な行構造では上下限が等比級数的に少しずつ削られ続けて変化が 0 にならないので、有意な変化で
///   区切らないと不動点に達しない。小さな変化まで適用し続けると、上下限が少しずつ一点に寄って交差した
///   ところで固定され、丸め誤差の溜まった値で固定された列だけの等式行が `foldfixed` の許容誤差を超えて
///   偽の実行不能になる (bore3d、伝播 20 パス)。
/// - 作業量 (読んだ行の非零の延べ数) が `max_work` 以上になったパスの後、または `max_passes` パスで打ち切る。
#[derive(Clone, Copy, Debug)]
pub struct PassLimit {
    /// 小さな変化でも続けるパス数。
    pub min_passes: usize,
    /// パス数の上限。
    pub max_passes: usize,
    /// `min_passes` を超えたパスを続けるための、有限の境界の相対変化の閾値
    /// (`|new - old| > sig_reltol * (1 + |old|)`)。
    pub sig_reltol: f64,
    /// 作業量 (読んだ非零の延べ数) の上限。
    pub max_work: usize,
}

impl PassLimit {
    /// 従来の打ち切り: 変化がある限り最大 `passes` パス。
    pub fn fixed(passes: usize) -> Self {
        PassLimit { min_passes: passes, max_passes: passes, sig_reltol: 0.0, max_work: usize::MAX }
    }
}

impl From<usize> for PassLimit {
    fn from(passes: usize) -> Self {
        PassLimit::fixed(passes)
    }
}

/// 有限の境界 `old` から `new` への変化が `sig_reltol` の意味で有意か (無限の境界からの変化は常に有意)。
#[inline]
fn significant_change(old: f64, new: f64, sig_reltol: f64) -> bool {
    !old.is_finite() || (old - new).abs() > sig_reltol * (1.0 + old.abs())
}

/// [`propagate`] の結果 (境界を再度畳み込んだ `g`/`h` を含む完全版)。
///
/// パイプライン本体は [`PropagateSplit`] を使う。こちらはテストと
/// `G` 形式を必要とする呼び出し元向けに残している。
#[allow(dead_code)] // the pipeline uses `PropagateSplit`; kept for tests / G-form callers
pub struct PropagateResult {
    /// 伝播後の不等式行列 `G` (多変数行 + 各有限境界の単一変数行)。
    pub g: FaerCsr,
    /// `g` に対応する右辺 `h`。
    pub h: Vec<f64>,
    /// 伝播後の変数下限 (`g`/`h` の境界行から取り出したものと同一)。
    pub lb: Vec<f64>,
    /// 伝播後の変数上限。
    pub ub: Vec<f64>,
    /// 生き残った多変数行 (境界行は含まない)。`extract_bounds(n, &g, &h)` の
    /// 第 3 戻り値と同じもの。
    pub real_rows: Vec<Vec<(usize, f64)>>,
    /// `real_rows` の右辺。
    pub real_rhs: Vec<f64>,
    /// 実行不能を検出したら `true` (このとき他のフィールドは空)。
    pub infeasible: bool,
}

/// 伝播の 2 パス目からで、前に見てからどの列の境界も動いていない行を飛ばすための印。行の処理は行・右辺・その列の境界だけで決まるので、
/// 境界が前に見始めたときのままの行は、もう一度見ても何も変えない (その行自身が前に境界を変えたなら、その列の時刻が新しいので見直す。
/// `min_passes` を越えたパスは変える条件が狭まるだけ)。analysis/slowsolved_20261229/preround
struct Unmoved {
    /// 境界を変えるたびに進む時刻
    clock: u64,
    /// 列の境界を最後に変えた時刻 (0 = まだ)
    col_at: Vec<u64>,
    /// 行を最後に見始めた時刻 (0 = まだ)。1 パスだけなら空
    row_at: Vec<u64>,
}

impl Unmoved {
    fn new(cols: usize, rows: usize, max_passes: usize) -> Self {
        let on = max_passes > 1;
        Unmoved { clock: 1, col_at: vec![0; if on { cols } else { 0 }], row_at: vec![0; if on { rows } else { 0 }] }
    }

    /// 行 `i` (列は `cols`) を飛ばしてよいか。飛ばさないなら、見始めた時刻を控える
    #[inline]
    fn skip<I: Iterator<Item = usize>>(&mut self, i: usize, cols: impl FnOnce() -> I) -> bool {
        let Some(at) = self.row_at.get_mut(i) else { return false };
        if *at != 0 && cols().all(|j| self.col_at[j] <= *at) {
            return true;
        }
        *at = self.clock;
        false
    }

    /// 行 `i` を、始めに見て何も変えなかった行とみなす (まだどの列も変えていないとき)
    fn mark(&mut self, i: usize) {
        debug_assert_eq!(self.clock, 1);
        self.row_at[i] = 1;
    }

    /// 行 `i` を最後に見始めてから、その列 `cols` の境界が動いていないか
    fn quiet(&self, i: usize, cols: &[usize]) -> bool {
        self.row_at[i] != 0 && cols.iter().all(|&j| self.col_at[j] <= self.row_at[i])
    }

    /// 列 `j` の境界を変えた
    #[inline]
    fn moved(&mut self, j: usize) {
        if let Some(c) = self.col_at.get_mut(j) {
            self.clock += 1;
            *c = self.clock;
        }
    }

    /// 行 `i` を番号 `k` (`<= i`) に詰める
    #[inline]
    fn keep(&mut self, i: usize, k: usize) {
        if let Some(&at) = self.row_at.get(i) {
            self.row_at[k] = at;
        }
    }
}

/// `G x <= h` を、単一変数の境界行 (→ `lb`/`ub`) と多変数行 (→ `rows`/`rhs`)
/// に分離する。
///
/// 境界行は位置ではなく行の形 (`len() == 1`) で判定するので、伝播前後や
/// `build_a_g` 直後のどの `G` にも使える。境界行がない変数は `-inf`/`+inf`。
/// 同じ変数に複数の境界行があれば最もきつい値を採る。
/// 戻り値は `(lb, ub, rows, rhs)`。
pub fn extract_bounds(n: usize, g: &FaerCsr, h: &[f64]) -> (Vec<f64>, Vec<f64>, Vec<Vec<(usize, f64)>>, Vec<f64>) {
    let mut lb = vec![f64::NEG_INFINITY; n];
    let mut ub = vec![f64::INFINITY; n];
    let mut rows: Vec<Vec<(usize, f64)>> = Vec::new();
    let mut rhs: Vec<f64> = Vec::new();

    let ints = crate::presolve::int_mask();
    let gr = g.as_ref();
    for i in 0..gr.nrows() {
        // 境界行は CSR スライスから直接読む (所有コピーが要るのは多変数行だけ)。
        let cols = gr.col_indices_of_row_raw(i);
        if cols.len() == 1 {
            let (j, v) = (cols[0], gr.values_of_row(i)[0]);
            // v * x_j <= h_i を x_j の境界値に直したもの
            let bound = single_bound(ints.as_deref(), j, v, h[i]);
            if v > 0.0 {
                if bound < ub[j] {
                    ub[j] = bound;
                }
            } else if bound > lb[j] {
                lb[j] = bound;
            }
        } else {
            rows.push(csr_row_vec(g, i));
            rhs.push(h[i]);
        }
    }
    (lb, ub, rows, rhs)
}

/// [`extract_bounds`] の `lb`/`ub` だけを返す版 (値は同一、多変数行のコピーを省く)。
pub fn extract_bounds_only(n: usize, g: &FaerCsr, h: &[f64]) -> (Vec<f64>, Vec<f64>) {
    let mut lb = vec![f64::NEG_INFINITY; n];
    let mut ub = vec![f64::INFINITY; n];
    let ints = crate::presolve::int_mask();
    let gr = g.as_ref();
    for i in 0..gr.nrows() {
        let cols = gr.col_indices_of_row_raw(i);
        if cols.len() == 1 {
            let (j, v) = (cols[0], gr.values_of_row(i)[0]);
            let bound = single_bound(ints.as_deref(), j, v, h[i]);
            if v > 0.0 {
                if bound < ub[j] {
                    ub[j] = bound;
                }
            } else if bound > lb[j] {
                lb[j] = bound;
            }
        }
    }
    (lb, ub)
}

/// ある変数で `lb > ub + tol` (境界が互いに矛盾) なら `true` ([`crossing_tol`] 参照)。
///
/// 単一変数制約と箱境界が矛盾する場合などの真の実行不能を検出する。
/// `lb`/`ub` を他で使う前 (特に `dualfix` が片側に固定して矛盾を消して
/// しまう前) に必ず確認すること。
pub fn bounds_inconsistent(n: usize, lb: &[f64], ub: &[f64]) -> bool {
    (0..n).any(|j| lb[j] > ub[j] + PROPAGATE_EPS && lb[j] > ub[j] + crossing_tol(lb[j], ub[j]))
}

/// 交差した境界 (`lb > ub`) を処理する: 許容誤差 ([`crossing_tol`]) 以内なら列を `ub` に固定し (`lb = ub`。伝播の
/// [`propagate`] と同じ)、それを越える交差があれば `true` (実行不能) を返す。伝播の外で境界を締める縮約 (代入で 1 変数に
/// 縮んだ行の取り込みなど) は交差をそろえないので、その後と前処理の結果を返す前に呼ぶ
/// (h80x6320d のサブ MIP で連続列が下限 12.000000000000014、上限 12.0 のまま残り、MIP の `x.clamp(lo, up)` が panic した)。
pub fn fix_crossed_bounds(lb: &mut [f64], ub: &mut [f64]) -> bool {
    let mut bad = false;
    for j in 0..lb.len() {
        if lb[j] > ub[j] {
            if lb[j] > ub[j] + PROPAGATE_EPS && lb[j] > ub[j] + crossing_tol(lb[j], ub[j]) {
                bad = true;
            } else {
                settle_crossing(j, &mut lb[j], &mut ub[j]);
            }
        }
    }
    bad
}

/// 許容誤差の内ですれ違った列 `j` (`l > u`) の始末。すれ違いは両方の端の丸めの誤差で、正しい値は両端の間のどこかにある。連続列を片端に固定すると、
/// その誤差を係数の大きい行が読んで正しい点を切りうるので、両端を入れ替えた狭い区間で残す (`ENOMOTO_T_UNITROW_SWAP` と同じ理屈)。
/// `ENOMOTO_T_CROSS_SWAP`: 1 (既定) で `PROPAGATE_EPS` を越えるすれ違いだけ、2 で丸め数個分を越えるもの全部、0 で以前の形 (上限に固定)。
/// 整数列は以前のまま。analysis/widecoef_20261224 の 52 節
#[cold]
#[inline(never)]
fn settle_crossing(j: usize, l: &mut f64, u: &mut f64) {
    let w = *l - *u;
    let from = match tunable!("ENOMOTO_T_CROSS_SWAP", 1usize, usize) {
        0 => f64::INFINITY,
        1 => PROPAGATE_EPS,
        _ => 4.0 * f64::EPSILON * l.abs().max(u.abs()),
    };
    if env_str!("ENOMOTO_DEBUG_CROSS").is_some() {
        eprintln!("CROSS: x{j} int {} [{:e}, {:e}] width {w:e} swap {}", super::is_int_col(j), *l, *u, w > from);
    }
    if w > from && !super::is_int_col(j) {
        std::mem::swap(l, u);
    } else {
        *l = *u;
    }
}

/// 許容誤差内の交差のうち、従来の絶対 `PROPAGATE_EPS` を超えるもの (相対形のときだけ残る) は 1 点に揃える
/// (`propagate_equalities` と同じ)。`PROPAGATE_EPS` 以内の交差は従来どおり残す (出力を変えないため)。
/// 呼び出し側の主ループのコード生成を乱さないよう別関数にする。
#[inline(never)]
fn snap_tolerated_crossings(lb: &mut [f64], ub: &mut [f64]) {
    for (j, (l, u)) in lb.iter_mut().zip(ub).enumerate() {
        if *l > *u + PROPAGATE_EPS {
            settle_crossing(j, l, u);
        }
    }
}

/// 境界の交差 `lb > ub` を実行不能とみなす閾値。既定は `CROSSING_EPS * (1 + max(|lb|, |ub|))`
/// (有限な方だけ。相対形、作業 #9)、`ENOMOTO_T_PRESOLVE_REL_TOL=0` で絶対 `CROSSING_EPS`。
///
/// `CROSSING_EPS` (`ENOMOTO_T_PRESOLVE_CROSS_EPS`) は 2026-12-12 から 1e-7 (従来は `PROPAGATE_EPS` = 1e-9。HiGHS の実行可能性の
/// 許容と同じ桁)。代入で打ち消し合って微小になった係数 (1/3 − 0.9999999/3 = 3.3e-8 など) で割って導いた境界は、代入の前の丸めの誤差を
/// 1e7 倍ほどに広げ、[`relax_rounding`] (今の行の尺度だけを見る) では緩めきれない。1e-9 を少し越える交差を実行不能とすると、実行可能な
/// 問題を不能と返していた (analysis/proprow_20261212 の fuzz_sparsify 種 966: 交差 7.6e-9・2.6e-9)。この閾値以内の交差は 1 点に揃える。
/// 交差のない問題の道は変わらない (閾値は実行不能の判定にだけ使う)
#[cold]
#[inline(never)]
fn crossing_tol(lb: f64, ub: f64) -> f64 {
    let scale = match (lb.is_finite(), ub.is_finite()) {
        (true, true) => lb.abs().max(ub.abs()),
        (true, false) => lb.abs(),
        (false, true) => ub.abs(),
        (false, false) => 0.0,
    };
    infeas_tol(tunable!("ENOMOTO_T_PRESOLVE_CROSS_EPS", CROSSING_EPS, f64), scale)
}

/// [`crossing_tol`] の既定の係数
const CROSSING_EPS: f64 = 1e-7;

/// 行の活動度が右辺を `violation` (> `PROPAGATE_EPS`) だけ破るとき、それが実行不能判定の許容誤差
/// `infeas_tol(PROPAGATE_EPS, max(Σ|項|, |b|))` (既定は相対形) を超えるか。まれにしか呼ばれないので
/// 呼び出し側の主ループのコード生成を乱さないよう別関数 (cold) にする (インライン化すると fit2d で伝播が 2 割遅くなった)。
#[cold]
#[inline(never)]
///
/// 項のない行 (代入で項が打ち消し合った行) は、固定列の折り込み ([`super::foldfixed`]) と同じく主実行可能性の許容
/// `EMPTY_ROW_FEAS_TOL` (1e-7) より厳しくしない。行の大きさの手がかり (消えた項・折り込んだ定数) を失っており、
/// 右辺に残る丸め (大きい M の行 `x0 + x2 + 2e7 z ≥ h` で −1.3e-9) だけで実行不能と判定していた
/// (乱数問題の seed 9981・378、analysis/wrongans_20261117)。`ENOMOTO_T_EMPTY_ROW_FEAS_TOL=0` で従来の判定。
fn violation_exceeds_tol(violation: f64, b: f64, row_err: f64, row: impl Iterator<Item = (usize, f64)> + Clone, lb: &[f64], ub: &[f64], upper: bool) -> bool {
    let all = row.clone();
    let mut row = row.peekable();
    let tol = if row.peek().is_none() {
        infeas_tol(PROPAGATE_EPS, b.abs()).max(tunable!("ENOMOTO_T_EMPTY_ROW_FEAS_TOL", EMPTY_ROW_FEAS_TOL, f64))
    } else {
        infeas_tol(PROPAGATE_EPS, abs_activity(row, lb, ub, upper).max(b.abs()))
    };
    // 厳密な整数の行の破れは 1 以上 ([`super::introw`])
    violation > tol || (violation > 0.5 && row_err == 0.0 && super::introw::exact(all, b, lb, ub))
}

/// 強制行の判定: 最小活動度 (`upper == false`、上側の強制なら最大活動度 `upper == true`) が右辺に届いているか。`slack` は
/// 右辺までの残りの余裕 (下側なら `b - 最小活動度`、上側なら `最大活動度 - b`) で、呼び出し側は `slack <= PROPAGATE_EPS` を
/// 確かめてから呼ぶ。余裕が丸め誤差の大きさ (`FORCING_SLACK_REL * (1 + max(Σ|項|, |b|))`) 以下のときだけ真
/// (`ENOMOTO_T_FORCING_SLACK_REL=0` で従来どおり常に真)。余裕が残る行を強制行とみなして全項を端に固定すると、
/// 係数の小さい項を δ/|a_j| も動かしてしまい、それが別の行にたまって実行可能な問題を実行不能と判定する ([`FORCING_SLACK_REL`])。
/// 読む境界はすべて有限であること。
#[inline]
fn forcing_reaches(slack: f64, b: f64, row: impl Iterator<Item = (usize, f64)>, lb: &[f64], ub: &[f64], upper: bool) -> bool {
    if slack <= 0.0 {
        return true;
    }
    let rel = tunable!("ENOMOTO_T_FORCING_SLACK_REL", FORCING_SLACK_REL, f64);
    if rel <= 0.0 {
        return true;
    }
    slack <= rel * (1.0 + abs_activity(row, lb, ub, upper).max(b.abs()))
}

/// 強制行で係数 `v` の列を境界に固定してよいか (HIGHSFIX、analysis/highsfix_20261211)。
/// 余裕 `slack` (下側なら `b - 最小活動度`、上側なら `最大活動度 - b`) が残る行では、列は固定先から `slack / |v|` まで動ける。
/// 余裕は計算の丸め誤差 `4 ε scale` (`scale` は行の Σ|項| と |b| の大きい方) までは分からないので、それを足した余裕で動ける量が
/// 境界の伝播の絶対の許容 `PROPAGATE_EPS` 以内のときだけ固定する。係数の小さい列 (|v| が 1e-9 など) は余裕が丸め誤差ほどでも
/// 定義域の幅ほど動けるので、固定するとその列を境界の内側で使う解を捨てる (fuzz_smallcoef の種 28: 係数 -1.1e-9 の列を上限
/// 4.95e-4 に固定し、解の 1.9e-12 を捨てて実行不能と判定。種 287: 係数 -2.35e-9 の列を下限 999999.99967 に固定し、解の 1e6 を捨てた)。
/// 固定しない列は、続く境界の強化で締まる。`ENOMOTO_T_FORCING_MOVE=0` で従来どおり全項を固定する。
///
/// 余裕の内で列が残りの幅 `width` の半分以上動けるなら、行はその列を強制していないので固定しない。幅が 6e-11 に縮んだ列では、上の絶対の線
/// 1e-9 だけだと反対の端に固定でき、別の行の係数の比 3395 / 7.5e-9 で広がって最適点を失う (fuzz_smallcoef の種 9340213、
/// smallcoef_mip_width。`ENOMOTO_T_FORCING_WIDTH=0` で従来)
#[inline]
fn forcing_fixes(slack: f64, v: f64, scale: f64, width: f64) -> bool {
    if tunable!("ENOMOTO_T_FORCING_MOVE", 1usize, usize) == 0 {
        return true;
    }
    if slack > 0.0 && width > 0.0 && slack >= 0.5 * width * v.abs() && tunable!("ENOMOTO_T_FORCING_WIDTH", 1usize, usize) != 0 {
        return false;
    }
    (slack.max(0.0) + 4.0 * f64::EPSILON * scale) / v.abs() <= PROPAGATE_EPS
}

/// 伝播で得た境界の候補 `c` (行 `a_k x_k + Σ = b` から `x_k = (b - Σ) / a_k`) を、その計算の丸め誤差の見積もり
/// `4 ε (|b| + Σ|a_j x_j|) / |a_k|` だけ緩める (上限なら足し、下限なら引く。HIGHSFIX、analysis/highsfix_20261211)。見積もりが
/// `PROPAGATE_EPS` 以下なら (ふつうの行) 何もしない。係数の小さい列の境界は、桁落ちした残りを小さな係数で割るので真の値より締まりすぎ、
/// それが別の小さい係数を通って整数列を動かす (fuzz_smallcoef 種 400: x8 の下限が 1.5e-8 締まりすぎ、x7 > 0 を強いて整数列 x3 が 2 -> 3、
/// 目的が 5 悪化。種 780: 代入で係数が 2e-17 になった列に、propagate_split が下限 186 を出し、研磨の LP が目的 0.19 悪い解を返した)。
/// 等式行の伝播 ([`propagate_equalities`]) と不等式行の伝播 ([`propagate_split`]) の両方で使う。`scale` は行の項の絶対値の和 (要るときだけ求める)。`ENOMOTO_T_PROP_ROUND_RELAX=0` で緩めない。
/// `row_err` は、代入で桁落ちした行の誤差 ([`super::rowerr`]、ふつうは 0)。あれば `row_err / |a_k|` をさらに緩める
#[inline]
fn relax_rounding(c: f64, upper: bool, b: f64, ak: f64, row_err: f64, scale: impl FnOnce() -> f64) -> f64 {
    let c = relax_rounding_now(c, upper, b, ak, scale);
    if row_err == 0.0 {
        return c;
    }
    super::rowerr::count(1);
    let e = row_err / ak.abs();
    super::rowerr::add_candidate_err(e);
    if upper { c + e } else { c - e }
}

/// [`relax_rounding`] の、行の今の大きさから見た分
#[inline]
fn relax_rounding_now(c: f64, upper: bool, b: f64, ak: f64, scale: impl FnOnce() -> f64) -> f64 {
    super::rowerr::set_candidate_err(0.0);
    if !c.is_finite() || tunable!("ENOMOTO_T_PROP_ROUND_RELAX", 1usize, usize) == 0 {
        return c;
    }
    let sc = scale();
    // 境界が無限の項 (伝播では締める列そのもの) は和に入れない
    let sc = if sc.is_finite() { sc } else { 0.0 };
    let err = 4.0 * f64::EPSILON * (b.abs() + sc) / ak.abs();
    super::rowerr::set_candidate_err(err);
    if !(err > PROPAGATE_EPS) {
        return c;
    }
    if upper { c + err } else { c - err }
}

/// 行から出した整数列の境界の候補 `c` (上限なら `upper`) を、内側の整数に丸めるべきなら丸める。整数列の境界は後で許容 1e-6 を足して丸める
/// ([`crate::presolve::round_int_bounds`]) ので、`z <= 0.99999936` は `z <= 1` に戻る。ところが行の方は `z <= 0.99999936` でいつも満たされるとみて
/// 落とすので、係数 1e7 の行では 6.42 の破れを止めるものがなくなり、木が元の問題で実行不能な点を拾っては捨て続けていた
/// (mip_fuzz_bigm の種 11990・12761、analysis/bigmround_20261225)。外側の整数にすると行を解の受け取りの許容 (`max(1e-6, 1e-9 × 行の大きさ)`) より
/// 大きく破るときだけ内側の整数にする (絶対の 1e-6 だけだと、右辺 5e10 が桁落ちした行の丸め 9e-6 で正しい点を切った。lp_fuzz_wide の種 802・2430)。破れが許容の内なら今までどおり外側に丸まる。`ENOMOTO_T_PRESOLVE_INT_INWARD=0` で使わない
#[inline]
fn int_inward(mask: Option<&Vec<bool>>, k: usize, c: f64, upper: bool, b: f64, ak: f64, row_err: f64, exact: impl FnOnce() -> bool, scale: impl FnOnce() -> f64) -> f64 {
    if !mask.is_some_and(|m| m.get(k).copied().unwrap_or(false)) || !c.is_finite() {
        return c;
    }
    let out = if upper { c.ceil() } else { c.floor() };
    let d = (out - c).abs();
    // 内側の整数がすぐ隣 (1e-6 以内) なら、整数列なのでその整数にする。端数のまま残すと、強制行がその端数 (-9e-10) に固定し、係数 1e5 の行を
    // 9e-5 破って実行不能と結論していた (scripts/mip_fuzz_wideint.py の種 1542)。整数列なら差がどれだけ小さくても解は切れない。
    // 丸めほどの差 (相対 1e-12) を残すと、係数 9e5 の行では 1/9e5² = 1.2e-12 の本物の差が残り、9e5 倍の 1.1e-6 の交差で実行不能としていた
    // (bigm_mip_snap2140)。`ENOMOTO_T_PRESOLVE_INT_SNAP=0` で従来、`ENOMOTO_T_PRESOLVE_INT_SNAP_REL` (既定 0) 以下の相対の差は動かさない
    let near = c.round();
    let e = if upper { c - near } else { near - c };
    if e > tunable!("ENOMOTO_T_PRESOLVE_INT_SNAP_REL", 0.0, f64) * (1.0 + c.abs()) && e <= 1e-6 && tunable!("ENOMOTO_T_PRESOLVE_INT_SNAP", 1usize, usize) != 0 {
        return near;
    }
    // 外側の整数まで 1e-6 を越えるなら、後の丸めが内側にする
    if d == 0.0 || d > 1e-6 || d * ak.abs() <= 1e-6 || tunable!("ENOMOTO_T_PRESOLVE_INT_INWARD", 1usize, usize) == 0 {
        return c;
    }
    let sc = scale();
    let sc = if sc.is_finite() { sc } else { 0.0 };
    // 厳密な整数の行 ([`super::introw`]) では外側の整数は行を 1 以上破るので、大きさによらず内側にする
    if d * ak.abs() <= row_err + (1e-9 * (b.abs() + sc + (ak * c).abs())).max(1e-6) && !(row_err == 0.0 && exact()) {
        return c;
    }
    if upper { out - 1.0 } else { out + 1.0 }
}

/// 1 列の行 `v x_j <= h` が表す `x_j` の境界 (`v > 0` なら上限)。整数列は [`int_inward`] で丸める。連続列と、すでに整数の値は動かないので、行の誤差の表を見ない
#[inline]
pub(crate) fn single_bound(mask: Option<&Vec<bool>>, j: usize, v: f64, h: f64) -> f64 {
    let c = h / v;
    // 右辺を行の誤差だけ緩めた 1 列の行 ([`super::rowerr::single`]) の境界は、真の値から誤差の 2 倍まで離れうる
    let e = super::rowerr::single(j, v);
    if e > 0.0 && super::rowerr::fixed_on() {
        super::rowerr::note_value(j, v > 0.0, c, 2.0 * e / v.abs());
    }
    if !mask.is_some_and(|m| m.get(j).copied().unwrap_or(false)) || !c.is_finite() || c as i64 as f64 == c {
        return c;
    }
    int_inward(mask, j, c, v > 0.0, h, v, super::rowerr::single(j, v), || super::introw::single(j, v, h), || 0.0)
}

/// [`abs_activity`] の、読む境界が無限の項と締める列 `skip` の項を飛ばす版 ([`relax_rounding`] の尺度)。
/// `skip` の項は候補の計算に入らない (`finite_sum - a_k bound_k` の桁落ちは [`refine_candidate`] が k を除いた和を直接求めて避ける) ので、
/// 尺度に入れると誤差を過大に見積もる (`dominant_term_bound_avoids_cancellation`: a_k bound_k = -1e12 で下限が 0.9 緩みすぎた)
fn finite_abs_activity(row: impl Iterator<Item = (usize, f64)>, skip: usize, lb: &[f64], ub: &[f64], upper: bool) -> f64 {
    let mut s = 0.0f64;
    for (j, v) in row {
        if j == skip {
            continue;
        }
        let t = if v == 0.0 { 0.0 } else if (v > 0.0) != upper { v * lb[j] } else { v * ub[j] };
        if t.is_finite() {
            s += t.abs();
        }
    }
    s
}

/// 行の最小活動度 (`upper == false`) または最大活動度 (`upper == true`) の各項の絶対値の和 `Σ|a_j x_j|`
/// (読む境界はすべて有限であること)。実行不能判定の相対許容誤差の基準 ([`infeas_tol`])。
#[cold]
#[inline(never)]
fn abs_activity(row: impl Iterator<Item = (usize, f64)>, lb: &[f64], ub: &[f64], upper: bool) -> f64 {
    let mut s = 0.0f64;
    for (j, v) in row {
        if v == 0.0 {
            continue;
        }
        s += (if (v > 0.0) != upper { v * lb[j] } else { v * ub[j] }).abs();
    }
    s
}

/// 行の項 `(j, v)` から列 `k` を除いた最小活動度 (`upper == false`) または最大活動度 (`upper == true`) を
/// 直接足し合わせて求める (`k` 以外の読む境界はすべて有限であること)。
/// `finite_sum - contrib_k` の桁落ち (k の寄与が行を支配するとき) を避けるのに使う ([`PROP_CANCEL_GUARD`] 参照)。
#[cold]
#[inline(never)]
fn activity_excluding(row: impl Iterator<Item = (usize, f64)>, k: usize, lb: &[f64], ub: &[f64], upper: bool) -> f64 {
    let mut s = 0.0f64;
    for (j, v) in row {
        if v == 0.0 || j == k {
            continue;
        }
        s += if (v > 0.0) != upper { v * lb[j] } else { v * ub[j] };
    }
    s
}

/// 行 (項数 `len`) ごとの桁落ち判定の係数 `len * eps / (guard * PROPAGATE_EPS)` (`guard == 0` なら 0 = 判定しない)。
/// [`refine_candidate`] 参照。
#[inline]
fn cancel_coeff(len: usize, guard: f64) -> f64 {
    if guard > 0.0 { len as f64 * f64::EPSILON / (guard * PROPAGATE_EPS) } else { 0.0 }
}

/// 引き算で得た境界の候補 `raw = (rhs - l_s) / aik` の精緻化。`l_s` は通常、引き算 `finite_sum - aik * bound_k` で得た
/// 「列 k を除いた活動度」(従来と同じ式、同じビット)。その桁落ち誤差の見積もり `len * eps * |aik * bound_k|`
/// (finite_sum の部分和は |contrib_k| 級を通るので、以後の加算ごとに ulp(|contrib_k|) 程度の誤差が入る) を `|aik|` で割った
/// 候補の誤差 `len * eps * |bound_k|` が、後段の実行不能判定の許容誤差 `PROPAGATE_EPS * (1 + |候補|)` の `guard` 倍を
/// 超えうるとき (`|bound_k| * coeff > 1 + |raw|`、`coeff` は [`cancel_coeff`]) だけ、`recompute` (k を除いた直接和) で
/// 計算し直す。引き算を使わなかった `l_s` (k 自身の寄与が無限の場合) では `bound_abs = 0` を渡す。
///
/// 呼び出し側は、`raw` が境界を実際に締めるときだけ呼び (締めない候補の誤差は結果に影響しない)、返った値で締める条件を
/// 判定し直す。全候補で判定すると長い行の伝播 (fit2d) が目に見えて遅くなるため。
#[inline]
fn refine_candidate(raw: f64, rhs: f64, aik: f64, bound_abs: f64, coeff: f64, recompute: impl FnOnce() -> f64) -> f64 {
    if bound_abs * coeff > 1.0 + raw.abs() { (rhs - recompute()) / aik } else { raw }
}

/// [`propagate`] の結果から再畳み込みした `g`/`h` を除いたもの。
///
/// プレソルブ・パイプライン内の呼び出し元 (`run_extended`, `dualpropagate`)
/// は分離形だけを読むので、CSR を組み立てない。
pub struct PropagateSplit {
    /// 伝播後の変数下限。
    pub lb: Vec<f64>,
    /// 伝播後の変数上限。
    pub ub: Vec<f64>,
    /// 生き残った多変数行。
    pub real_rows: Vec<Vec<(usize, f64)>>,
    /// `real_rows` の右辺。
    pub real_rhs: Vec<f64>,
    /// 実行不能を検出したら `true` (このとき他のフィールドは空)。
    pub infeasible: bool,
    /// 実行したパス数 (`ENOMOTO_DEBUG_PRESOLVE_ROUNDS` の表示用)。
    pub passes_used: usize,
    /// 行も上下限も変わらないパス、または有意な変化のないパスで止まったか
    /// (`false` = パス数か作業量の上限で打ち切り)。
    pub converged: bool,
    /// 作業量 (読んだ行の非零の延べ数)。
    pub work: usize,
}

impl PropagateSplit {
    /// 実行不能を表す空の結果を作る。
    fn infeasible() -> Self {
        PropagateSplit { lb: Vec::new(), ub: Vec::new(), real_rows: Vec::new(), real_rhs: Vec::new(), infeasible: true, passes_used: 0, converged: true, work: 0 }
    }
}

/// `G x <= h` に制約伝播を最大 `passes` パス適用し、`G`/`h` を再構築して返す。
///
/// `n` は変数数。内部は [`propagate_without_g_rebuild`] + [`rebuild_g_ref`]。
#[allow(dead_code)]
pub fn propagate(n: usize, g: &FaerCsr, h: &[f64], passes: usize) -> PropagateResult {
    // 分離形での伝播結果
    let split = propagate_without_g_rebuild(n, g, h, passes);
    if split.infeasible {
        return PropagateResult {
            g: csr_from_rows(&[], n),
            h: Vec::new(),
            lb: Vec::new(),
            ub: Vec::new(),
            real_rows: Vec::new(),
            real_rhs: Vec::new(),
            infeasible: true,
        };
    }
    let (new_g, new_h) = rebuild_g_ref(n, &split.real_rows, &split.real_rhs, &split.lb, &split.ub);
    PropagateResult { g: new_g, h: new_h, lb: split.lb, ub: split.ub, real_rows: split.real_rows, real_rhs: split.real_rhs, infeasible: false }
}

/// [`propagate`] の `g`/`h` 再構築を省いた版 (`lb`/`ub`/多変数行はビット単位で同一)。
pub fn propagate_without_g_rebuild(n: usize, g: &FaerCsr, h: &[f64], passes: impl Into<PassLimit>) -> PropagateSplit {
    let (lb, ub, rows, rhs) = extract_bounds(n, g, h);
    propagate_split(n, lb, ub, rows, rhs, passes)
}

/// 既に分離済みの `G` (`lb`/`ub` と多変数行 `rows`/`rhs`、[`extract_bounds`]
/// の戻り値と同じ形) に対して制約伝播を行う本体。
///
/// 各パスで各行について: 実行不能判定 → 冗長行削除 → 強制行の固定と削除 →
/// 境界強化 (ZIB Report 16-44 §3.2)。パスの打ち切りは [`PassLimit`] を参照
/// (`usize` を渡すと従来どおり、変化がある限り最大その数のパス)。
/// 最後に境界の自己矛盾を再確認する。
pub fn propagate_split(n: usize, mut lb: Vec<f64>, mut ub: Vec<f64>, mut rows: Vec<Vec<(usize, f64)>>, mut rhs: Vec<f64>, passes: impl Into<PassLimit>) -> PropagateSplit {
    let limit: PassLimit = passes.into();
    // 相対改善閾値 (`ENOMOTO_T_PROP_RELTOL`、0 で無効)。有限境界は改善幅が
    // `reltol * (1 + |bound|)` を超えるときだけ更新する (HiGHS 流、巡回構造での
    // 境界の幾何級数的な削り込みを止める)。
    let reltol = tunable!("ENOMOTO_T_PROP_RELTOL", PROP_RELTOL, f64);
    // 連続列だけの相対改善閾値 (`ENOMOTO_T_PROP_RELTOL_CONT`、0 で無効、analysis/proptol_20261117): 整数最適化の前処理の連続列
    // (整数の印のない列) の有限の境界は、締めの幅が `reltol_cont × (1 + |境界|)` を超えるときだけ締める。連続列が循環でつながった行で、
    // 伝播が回るたびに丸めの誤差のぶん境界を締めすぎ、それがたまって実行不能と判定するのを止める (乱数問題の seed 12422・15631)。
    // 整数列は境界が整数に丸められるので削り続けは起きず、閾値をかけると小さな締めを失って遅くなる (noswot が 2 倍遅い)
    let reltol_cont = tunable!("ENOMOTO_T_PROP_RELTOL_CONT", PROP_RELTOL_CONT, f64);
    let imask = if reltol_cont > 0.0 { crate::presolve::int_mask() } else { None };
    let ints = crate::presolve::int_mask();
    let track = super::rowerr::fixed_on();
    let rt_of = |k: usize| if reltol > 0.0 { reltol } else if reltol_cont > 0.0 && !imask.as_ref().is_some_and(|m| m.get(k).copied().unwrap_or(false)) { reltol_cont } else { 0.0 };
    // 桁落ち回避の閾値 (`ENOMOTO_T_PROP_CANCEL_GUARD`、0 で無効)
    let cancel_guard = tunable!("ENOMOTO_T_PROP_CANCEL_GUARD", PROP_CANCEL_GUARD, f64);

    if bounds_inconsistent(n, &lb, &ub) {
        if env_str!("ENOMOTO_DEBUG_PRESOLVE_INFEAS").is_some() {
            for j in 0..n {
                if lb[j] > ub[j] + PROPAGATE_EPS && lb[j] > ub[j] + crossing_tol(lb[j], ub[j]) {
                    eprintln!("PROP_INFEAS: input column {j} bounds crossed [{:e}, {:e}]", lb[j], ub[j]);
                }
            }
        }
        return PropagateSplit::infeasible();
    }

    let mut infeasible = false;
    let mut passes_used = 0usize;
    let mut converged = false;
    let mut work = 0usize;
    let mut seen = Unmoved::new(n, rows.len(), limit.max_passes);
    for _pass in 0..limit.max_passes {
        if infeasible {
            break;
        }
        passes_used += 1;
        // `min_passes` を超えたパスでは有意な境界の変化だけを適用する (`PassLimit` 参照)。
        let strict = passes_used > limit.min_passes;
        // このパスで行削除または境界更新があったか (なければ以降のパスも同じなので打ち切る)
        let mut changed = false;
        // このパスで有意な境界の変化があったか (`PassLimit` 参照。行の削除は下で別に数える)
        let mut significant = false;
        let n_rows_before = rows.len();
        let mut kept_rows = Vec::with_capacity(rows.len());
        let mut kept_rhs = Vec::with_capacity(rhs.len());
        for (i, (row, b)) in std::mem::take(&mut rows).into_iter().zip(std::mem::take(&mut rhs)).enumerate() {
            work += row.len();
            if seen.skip(i, || row.iter().map(|t| t.0)) {
                seen.keep(i, kept_rows.len());
                kept_rows.push(row);
                kept_rhs.push(b);
                continue;
            }
            // 代入で桁落ちした行の誤差 ([`super::rowerr`]。ふつうは 0)
            let row_err = super::rowerr::get(row.iter().copied());
            // 有限な項だけの最小/最大活動度の和
            let mut finite_sum_inf = 0.0f64;
            let mut finite_sum_sup = 0.0f64;
            // 最小活動度を -inf にする項の個数と、その最初の変数 (個数が 1 のときだけ使う)
            let mut inf_unbounded_count = 0usize;
            let mut inf_unbounded_first = usize::MAX;
            // 最大活動度を +inf にする項の個数
            let mut sup_unbounded_count = 0usize;

            for &(j, v) in &row {
                if v > 0.0 {
                    if lb[j].is_finite() {
                        finite_sum_inf += v * lb[j];
                    } else {
                        {
                            if inf_unbounded_count == 0 {
                                inf_unbounded_first = j;
                            }
                            inf_unbounded_count += 1;
                        }
                    }
                    if ub[j].is_finite() {
                        finite_sum_sup += v * ub[j];
                    } else {
                        sup_unbounded_count += 1;
                    }
                } else {
                    if ub[j].is_finite() {
                        finite_sum_inf += v * ub[j];
                    } else {
                        {
                            if inf_unbounded_count == 0 {
                                inf_unbounded_first = j;
                            }
                            inf_unbounded_count += 1;
                        }
                    }
                    if lb[j].is_finite() {
                        finite_sum_sup += v * lb[j];
                    } else {
                        sup_unbounded_count += 1;
                    }
                }
            }

            // 行の真の最小/最大活動度 (無限の項があれば ±inf)
            let min_activity = if inf_unbounded_count == 0 { finite_sum_inf } else { f64::NEG_INFINITY };
            let max_activity = if sup_unbounded_count == 0 { finite_sum_sup } else { f64::INFINITY };

            // 実行不能判定の許容誤差は既定で `PROPAGATE_EPS * (1 + max(Σ|項|, |b|))` (相対形、作業 #9)。
            // 絶対 `PROPAGATE_EPS` を超えるがこの範囲に収まる違反は、下の強制行として扱う。
            // Σ|項| は絶対の判定を超えたとき (まれ) だけ行を走査し直して求める (主ループの積算に足すと fit2d などの長い行で目に見えて遅い)。
            if min_activity > b + PROPAGATE_EPS + row_err && violation_exceeds_tol(min_activity - b, b, row_err, row.iter().copied(), &lb, &ub, false) {
                if env_str!("ENOMOTO_DEBUG_PRESOLVE_INFEAS").is_some() {
                    eprintln!("PROP_INFEAS: row {:?} <= {b:e}, min activity {min_activity:e}, bounds {:?}", row, row.iter().map(|&(j, _)| (lb[j], ub[j])).collect::<Vec<_>>());
                }
                infeasible = true;
                break;
            }
            if max_activity <= b + PROPAGATE_EPS - row_err {
                // 決して破られない行: 冗長なので削除 (ZIB Report 16-44 §3.1)。
                continue;
            }

            if row_err > 0.0 && (max_activity <= b + PROPAGATE_EPS || finite_sum_inf >= b - PROPAGATE_EPS && inf_unbounded_count == 0) {
                super::rowerr::count(3);
            }

            // 強制行 (HiGHS の rowPresolve と同じ): 最小活動度 (有限) が b に等しければ、
            // 全項を最小活動度を与える側の境界 (正係数は下限、負係数は上限) に固定でき、
            // 行自体は自明に満たされるので削除する。`inf_unbounded_count == 0` により
            // 読む境界はすべて有限。上の判定を通っているので `finite_sum_inf > b + PROPAGATE_EPS` は
            // 許容誤差内の違反 (相対形のときだけ起こる) で、これも強制行とみなす (従来の `|finite_sum_inf - b| <= EPS` と、
            // 絶対形のときは同値)。
            // 余裕 `b - finite_sum_inf` が丸め誤差を越えて残る行は強制行ではないので固定しない ([`forcing_reaches`])。
            if row_err == 0.0 && inf_unbounded_count == 0 && finite_sum_inf >= b - PROPAGATE_EPS && forcing_reaches(b - finite_sum_inf, b, row.iter().copied(), &lb, &ub, false) {
                // 余裕のうちで動ける列は固定しない ([`forcing_fixes`])。1 列でも残せば、下の境界の強化に回す
                let slack = b - finite_sum_inf;
                let scale = abs_activity(row.iter().copied(), &lb, &ub, false).max(b.abs());
                let mut all = true;
                for &(j, v) in &row {
                    if v > 0.0 {
                        if forcing_fixes(slack, v, scale, ub[j] - lb[j]) {
                            if ub[j] != lb[j] {
                                seen.moved(j);
                            }
                            ub[j] = lb[j];
                        } else {
                            all = false;
                        }
                    } else if forcing_fixes(slack, v, scale, ub[j] - lb[j]) {
                        if ub[j] != lb[j] {
                            seen.moved(j);
                        }
                        lb[j] = ub[j];
                    } else {
                        all = false;
                    }
                }
                if all {
                    continue;
                }
            }

            // 境界強化 (ZIB Report 16-44 §3.2): l_s は x_k の寄与を除いた最小活動度。x_k 以外に
            // 無限の寄与がない場合だけ有限になる。
            // 桁落ち判定の係数 (`refine_candidate` 参照)
            let coeff = cancel_coeff(row.len(), cancel_guard);
            for &(k, aik) in &row {
                // (l_s, 引き算に使った |bound_k|)
                let (l_s, bound_abs) = if inf_unbounded_count == 0 {
                    let bound_k = if aik > 0.0 { lb[k] } else { ub[k] };
                    (finite_sum_inf - aik * bound_k, bound_k.abs())
                } else if inf_unbounded_count == 1 && inf_unbounded_first == k {
                    (finite_sum_inf, 0.0)
                } else {
                    continue;
                };
                if !l_s.is_finite() {
                    continue;
                }
                let candidate = (b - l_s) / aik;
                // 候補 c が境界 old を (有意に) 締めるか
                let rt = rt_of(k);
                let tightens_ub = |old: f64, c: f64| c < old - PROPAGATE_EPS && (rt == 0.0 || !old.is_finite() || c < old - rt * (1.0 + old.abs())) && (!strict || significant_change(old, c, limit.sig_reltol));
                let tightens_lb = |old: f64, c: f64| c > old + PROPAGATE_EPS && (rt == 0.0 || !old.is_finite() || c > old + rt * (1.0 + old.abs())) && (!strict || significant_change(old, c, limit.sig_reltol));
                if aik > 0.0 {
                    // 新しい上限候補 (締めるときだけ桁落ちを見て精緻化し、判定し直す)
                    if tightens_ub(ub[k], candidate) {
                        let candidate = refine_candidate(candidate, b, aik, bound_abs, coeff, || activity_excluding(row.iter().copied(), k, &lb, &ub, false));
                        let candidate = relax_rounding(candidate, true, b, aik, row_err, || finite_abs_activity(row.iter().copied(), k, &lb, &ub, false));
                        let candidate = int_inward(ints.as_deref(), k, candidate, true, b, aik, row_err, || super::introw::exact(row.iter().copied(), b, &lb, &ub), || finite_abs_activity(row.iter().copied(), k, &lb, &ub, false));
                        if tightens_ub(ub[k], candidate) {
                            significant |= significant_change(ub[k], candidate, limit.sig_reltol);
                            ub[k] = candidate;
                            if track {
                                super::rowerr::note_bound(k, true, candidate);
                            }
                            seen.moved(k);
                            changed = true;
                        } else if row_err > 0.0 {
                            super::rowerr::count(2);
                        }
                    }
                } else if aik < 0.0 {
                    // 新しい下限候補
                    if tightens_lb(lb[k], candidate) {
                        let candidate = refine_candidate(candidate, b, aik, bound_abs, coeff, || activity_excluding(row.iter().copied(), k, &lb, &ub, false));
                        let candidate = relax_rounding(candidate, false, b, aik, row_err, || finite_abs_activity(row.iter().copied(), k, &lb, &ub, false));
                        let candidate = int_inward(ints.as_deref(), k, candidate, false, b, aik, row_err, || super::introw::exact(row.iter().copied(), b, &lb, &ub), || finite_abs_activity(row.iter().copied(), k, &lb, &ub, false));
                        if tightens_lb(lb[k], candidate) {
                            significant |= significant_change(lb[k], candidate, limit.sig_reltol);
                            lb[k] = candidate;
                            if track {
                                super::rowerr::note_bound(k, false, candidate);
                            }
                            seen.moved(k);
                            changed = true;
                        } else if row_err > 0.0 {
                            super::rowerr::count(2);
                        }
                    }
                }
            }

            seen.keep(i, kept_rows.len());
            kept_rows.push(row);
            kept_rhs.push(b);
        }

        if kept_rows.len() != n_rows_before {
            changed = true;
            significant = true;
        }
        rows = kept_rows;
        rhs = kept_rhs;
        if !changed || (passes_used >= limit.min_passes && !significant) {
            converged = true;
            break;
        }
        if work >= limit.max_work {
            break;
        }
    }

    // 行ごとの判定では検出されなくても、別々の行が lb/ub を互いに逆側へ
    // 押して交差させることがあるので、全パス後にもう一度確認する。
    if !infeasible && bounds_inconsistent(n, &lb, &ub) {
        if env_str!("ENOMOTO_DEBUG_PRESOLVE_INFEAS").is_some() {
            for j in 0..n {
                if lb[j] > ub[j] + PROPAGATE_EPS && lb[j] > ub[j] + crossing_tol(lb[j], ub[j]) {
                    eprintln!("PROP_INFEAS: column {j} bounds crossed [{:e}, {:e}]", lb[j], ub[j]);
                }
            }
        }
        infeasible = true;
    }
    if !infeasible {
        snap_tolerated_crossings(&mut lb, &mut ub);
    }

    if infeasible {
        return PropagateSplit::infeasible();
    }

    PropagateSplit { lb, ub, real_rows: rows, real_rhs: rhs, infeasible: false, passes_used, converged, work }
}

/// 各パスが読む `G x <= h` の表現。CSR 実体か、分離形 `(rows, rhs, lb, ub)` のどちらか。
///
/// 分離形は `rebuild_g_ref(rows, rhs, lb, ub)` と厳密に同じ行列を表し、
/// [`split_is_canonical`] が成り立つとき (= `extract_bounds` で元の分離形が
/// ビット単位で戻るとき) だけ使う。CSR を組まずに済ませるための仕組み。
#[derive(Clone, Copy)]
pub enum GView<'a> {
    /// CSR 実体 `g` と右辺 `h`。
    Mat { g: &'a FaerCsr, h: &'a [f64] },
    /// 分離形: 多変数行 `rows`/`rhs` と境界 `lb`/`ub`。
    Split { rows: &'a [Vec<(usize, f64)>], rhs: &'a [f64], lb: &'a [f64], ub: &'a [f64] },
}

impl GView<'_> {
    /// このビューが表す行列の行数 (分離形では多変数行 + 有限境界の数)。
    pub fn nrows(&self) -> usize {
        match *self {
            GView::Mat { g, .. } => g.nrows(),
            GView::Split { rows, lb, ub, .. } => rows.len() + lb.iter().filter(|v| v.is_finite()).count() + ub.iter().filter(|v| v.is_finite()).count(),
        }
    }

    /// このビューが表す行列に対する `extract_bounds_only` の結果 `(lb, ub)`。
    /// 分離形なら借用、CSR なら新規計算。
    pub fn bounds(&self, n: usize) -> (std::borrow::Cow<'_, [f64]>, std::borrow::Cow<'_, [f64]>) {
        match *self {
            GView::Mat { g, h } => {
                let (lb, ub) = extract_bounds_only(n, g, h);
                (std::borrow::Cow::Owned(lb), std::borrow::Cow::Owned(ub))
            }
            GView::Split { lb, ub, .. } => (std::borrow::Cow::Borrowed(lb), std::borrow::Cow::Borrowed(ub)),
        }
    }
}

/// `rebuild_g_ref(rows, _, lb, ub)` が [`extract_bounds`] を通して厳密に往復するか。
///
/// 条件: 全行が 2 項以上・格納ゼロなし・列番号が範囲内で狭義単調増加
/// (そのまま格納され境界行と誤認されない)、かつ下限は有限か `-inf`、
/// 上限は有限か `+inf` (逆側の無限大や NaN は往復で別の値に化ける)。
pub fn split_is_canonical(n: usize, rows: &[Vec<(usize, f64)>], lb: &[f64], ub: &[f64]) -> bool {
    lb.iter().all(|&v| v.is_finite() || v == f64::NEG_INFINITY)
        && ub.iter().all(|&v| v.is_finite() || v == f64::INFINITY)
        && rows.iter().all(|r| r.len() >= 2 && r.iter().all(|&(j, v)| v != 0.0 && j < n) && r.windows(2).all(|w| w[0].0 < w[1].0))
}

/// 多変数行 + 有限境界ごとの単一変数行から `G x <= h` を再構築する
/// ([`extract_bounds`] の逆)。[`rebuild_g`] の借用版。
///
/// 行を所有・複製せず、境界行ごとの `Vec` も作らずに CSR を直接組む。
/// 結果は [`rebuild_g`] とビット単位で同一。多変数行に重複列があって
/// ビルダーが拒否した場合は [`rebuild_g`] にフォールバックする。
/// 行の並びは `rows`、続いて変数順に (上限行 `x_j <= ub_j`, 下限行 `-x_j <= -lb_j`)。
pub fn rebuild_g_ref(n: usize, rows: &[Vec<(usize, f64)>], rhs: &[f64], lb: &[f64], ub: &[f64]) -> (FaerCsr, Vec<f64>) {
    // 有限境界の個数 = 追加する境界行の数
    let n_bounds = (0..n).filter(|&j| ub[j].is_finite()).count() + (0..n).filter(|&j| lb[j].is_finite()).count();
    let nnz: usize = rows.iter().map(|r| r.len()).sum::<usize>() + n_bounds;
    let mut builder = CsrRowBuilder::with_capacity(n, rows.len() + n_bounds, nnz);
    for row in rows {
        if !builder.push_row(row) {
            return rebuild_g(n, rows.to_vec(), rhs.to_vec(), lb, ub);
        }
    }
    let mut new_rhs = Vec::with_capacity(rhs.len() + n_bounds);
    new_rhs.extend_from_slice(rhs);
    for j in 0..n {
        if ub[j].is_finite() {
            builder.push_singleton(j, 1.0);
            new_rhs.push(ub[j]);
        }
        if lb[j].is_finite() {
            builder.push_singleton(j, -1.0);
            new_rhs.push(-lb[j]);
        }
    }
    (builder.finish(), new_rhs)
}

/// 多変数行 `rows`/`rhs` の末尾に有限境界ごとの単一変数行を追加して
/// `G x <= h` を再構築する ([`extract_bounds`] の逆)。`dualfix` 等も使う。
pub fn rebuild_g(n: usize, mut rows: Vec<Vec<(usize, f64)>>, mut rhs: Vec<f64>, lb: &[f64], ub: &[f64]) -> (FaerCsr, Vec<f64>) {
    for j in 0..n {
        if ub[j].is_finite() {
            rows.push(vec![(j, 1.0)]);
            rhs.push(ub[j]);
        }
        if lb[j].is_finite() {
            rows.push(vec![(j, -1.0)]);
            rhs.push(-lb[j]);
        }
    }
    (csr_from_rows(&rows, n), rhs)
}

/// 不等式伝播 ([`propagate`]) のテスト。
#[cfg(test)]
mod tests {
    use super::*;
    use crate::sparse::csr_from_rows;

    /// 許容誤差の内ですれ違った連続列は、片端に固定せず、両端を入れ替えた区間で残す。1e-9 以内のすれ違いは以前どおり固定し、
    /// 許容誤差を越えるすれ違いは実行不能 (analysis/widecoef_20261224 の 52 節)
    #[test]
    fn tolerated_crossing_keeps_an_interval() {
        let (mut lb, mut ub) = (vec![99218.87990631968, 2.0 + 1e-10, 0.0], vec![99218.87941590624, 2.0, 1.0]);
        assert!(!fix_crossed_bounds(&mut lb, &mut ub));
        assert_eq!((lb[0], ub[0]), (99218.87941590624, 99218.87990631968));
        assert_eq!((lb[1], ub[1]), (2.0, 2.0));
        assert_eq!((lb[2], ub[2]), (0.0, 1.0));
        assert!(fix_crossed_bounds(&mut [1.0], &mut [0.9]));
    }

    /// 最小活動度が右辺に一致する強制行で、全変数が下限に固定され行が削除されることを確認。
    /// 外側の整数にすると大 M の行を大きく破るときだけ、整数列の境界を内側の整数にする
    #[test]
    fn int_inward_only_when_the_row_would_break() {
        let m = vec![true, false];
        let f = |k, c, up, b, a| int_inward(Some(&m), k, c, up, b, a, 0.0, || false, || 1e7);
        assert_eq!(f(0, 0.999999358, true, 9999993.58, 1e7), 0.0);
        assert_eq!(f(0, 1e-6, false, 1.0, -1e6), 1.0);
        // 係数が小さく、破れが許容の内
        assert_eq!(f(0, 0.9999995, true, 0.9999995, 1.0), 0.9999995);
        // 行の大きさの 1e-9 倍の内 (桁落ちした行の丸め)
        assert_eq!(f(0, 1.0 - 2e-9, true, 4410.0, 4410.0), 1.0 - 2e-9);
        // 丸め誤差の内
        assert_eq!(f(0, 1.0 - 1e-15, true, 1e7, 1e7), 1.0 - 1e-15);
        // 連続列・ふつうの端数はそのまま
        assert_eq!(f(1, 0.999999358, true, 9999993.58, 1e7), 0.999999358);
        assert_eq!(f(0, 0.5, true, 5e6, 1e7), 0.5);
        // 内側の整数のすぐ隣 (1e-6 以内) はその整数。連続列は動かさない
        assert_eq!(f(0, -9e-10, false, 0.0, -1.0), 0.0);
        assert_eq!(f(0, 3.0 + 1.1e-7, true, 3.0, 1.0), 3.0);
        assert_eq!(f(0, 6.0 - 1.2e-12, false, -5399999.0, -900000.0), 6.0);
        assert_eq!(f(1, -9e-10, false, 0.0, -1.0), -9e-10);
    }

    #[test]
    fn forcing_row_fixes_every_variable_to_its_minimum_bound() {
        // x0 in [1,3], x1 in [2,4], 行 x0 + x1 <= 3。最小活動度 1+2=3 が右辺と一致。
        let g = csr_from_rows(
            &[
                vec![(0, 1.0)],
                vec![(0, -1.0)],
                vec![(1, 1.0)],
                vec![(1, -1.0)],
                vec![(0, 1.0), (1, 1.0)],
            ],
            2,
        );
        let h = vec![3.0, -1.0, 4.0, -2.0, 3.0];
        let result = propagate(2, &g, &h, 1);
        assert!(!result.infeasible);
        assert!((result.lb[0] - 1.0).abs() < 1e-9, "lb={:?}", result.lb);
        assert!((result.ub[0] - 1.0).abs() < 1e-9, "ub={:?}", result.ub);
        assert!((result.lb[1] - 2.0).abs() < 1e-9, "lb={:?}", result.lb);
        assert!((result.ub[1] - 2.0).abs() < 1e-9, "ub={:?}", result.ub);
        // 強制行自体は多変数行から消える
        assert!(result.real_rows.is_empty(), "real_rows={:?}", result.real_rows);
    }

    /// 余裕の残る行を強制行とみなさない (h80x6320d の再スタート 2 の問題で前処理が実行可能な問題を実行不能とした形)。
    /// x0, x1 in [0, 384]、z0, z1 in [0, 1]、行 `x0 + x1 <= 2e-9`・`-0.1 x0 + z0 <= 0`・`-0.1 x1 + z1 <= 0`。
    /// 1 本目で x の上限が 2e-9 になり、2・3 本目の最小活動度は -2e-10 (右辺 0 まで余裕 2e-10)。従来はこれを強制行として
    /// x を上限 2e-9 に固定し、1 本目の最小活動度 4e-9 > 2e-9 + 1e-9 で実行不能とした。x = z = 0 は実行可能。
    #[test]
    fn row_with_slack_is_not_a_forcing_row() {
        let g = csr_from_rows(
            &[
                vec![(0, 1.0)],
                vec![(0, -1.0)],
                vec![(1, 1.0)],
                vec![(1, -1.0)],
                vec![(2, 1.0)],
                vec![(2, -1.0)],
                vec![(3, 1.0)],
                vec![(3, -1.0)],
                vec![(0, 1.0), (1, 1.0)],
                vec![(0, -0.1), (2, 1.0)],
                vec![(1, -0.1), (3, 1.0)],
            ],
            4,
        );
        let h = vec![384.0, 0.0, 384.0, 0.0, 1.0, 0.0, 1.0, 0.0, 2e-9, 0.0, 0.0];
        let result = propagate(4, &g, &h, 10);
        assert!(!result.infeasible);
        // x の下限は 0 のまま (0 は実行可能な値)
        assert_eq!((result.lb[0], result.lb[1]), (0.0, 0.0), "lb={:?}", result.lb);
        // z の上限は境界の強化で 0.1 * 2e-9 まで締まる
        assert!(result.ub[2] <= 2e-10 * (1.0 + 1e-12) && result.ub[3] <= 2e-10 * (1.0 + 1e-12), "ub={:?}", result.ub);
    }

    /// 係数の符号が混在する強制行で、項ごとに対応する側の境界に固定されることを確認。
    #[test]
    fn forcing_row_with_mixed_signs_uses_the_matching_bound_per_term() {
        // x0 in [2,10], x1 in [0,6], 行 x0 - x1 <= -4。最小活動度 2 - 6 = -4 = b。
        // x0=2 (正係数→下限)、x1=6 (負係数→上限) に固定される。
        let g = csr_from_rows(
            &[
                vec![(0, 1.0)],
                vec![(0, -1.0)],
                vec![(1, 1.0)],
                vec![(1, -1.0)],
                vec![(0, 1.0), (1, -1.0)],
            ],
            2,
        );
        let h = vec![10.0, -2.0, 6.0, 0.0, -4.0];
        let result = propagate(2, &g, &h, 1);
        assert!(!result.infeasible);
        assert!((result.lb[0] - 2.0).abs() < 1e-9, "lb={:?}", result.lb);
        assert!((result.ub[0] - 2.0).abs() < 1e-9, "ub={:?}", result.ub);
        assert!((result.lb[1] - 6.0).abs() < 1e-9, "lb={:?}", result.lb);
        assert!((result.ub[1] - 6.0).abs() < 1e-9, "ub={:?}", result.ub);
        assert!(result.real_rows.is_empty(), "real_rows={:?}", result.real_rows);
    }
}

/// [`propagate_equalities`] の結果と統計。
pub struct EqPropagateResult {
    /// 等式行が満たせないことを検出したら `true`。
    pub infeasible: bool,
    /// 強制行として検出された等式行の数 (同じ行は 1 回だけ数える)。
    pub forcing_rows: usize,
    /// 強制行によって固定された (それまで lb < ub だった) 変数の延べ数。
    pub fixed_cols: usize,
    /// 境界強化で更新された境界の延べ数。
    pub tightened: usize,
    /// 変化のないパス、または有意な変化のないパスで止まったか (`false` = パス数か作業量の上限で打ち切り)。
    pub converged: bool,
    /// 実行したパス数。
    pub passes_used: usize,
    /// 作業量 (読んだ行の非零の延べ数)。
    pub work: usize,
}

/// 等式系 `A x = b` に対する活動度ベースの伝播 ([`propagate`] は不等式系しか見ない)。
///
/// 各等式行を `A_i x <= b_i` と `A_i x >= b_i` の 2 本とみなし、両側の強制行
/// 検出 (全項が一方の境界に張り付くときだけ b に届く) と、有限な側からの境界
/// 強化を行う。書き換えるのは `lb`/`ub` だけで、行自体の縮約は `foldfixed` や
/// rowsingleton/doubleton/colsingleton に任せる。等式にしか現れない無限境界の
/// 列に有限境界を与え、傾き・切片二段解法の M 側処理を減らすのが目的。
/// パスの打ち切りは [`PassLimit`] を参照 (`usize` なら従来どおり最大その数のパス、変化がなければ打ち切り)。
#[allow(dead_code)] // `run_extended` は [`propagate_equalities_mem`] を呼ぶ
pub fn propagate_equalities(a: &FaerCsr, b: &[f64], lb: &mut [f64], ub: &mut [f64], passes: impl Into<PassLimit>) -> EqPropagateResult {
    propagate_equalities_mem(a, b, lb, ub, passes, None)
}

/// 前の回りの等式の伝播が、最後に見て何も変えなかった行の控え ([`propagate_equalities_mem`])。同じ中身の行で、列の境界も行の誤差も
/// 控えたときのままなら、もう一度見ても何も変わらないので飛ばす (analysis/slowsolved_20261229/preround)
#[derive(Default)]
pub struct EqMemory {
    a: Option<FaerCsr>,
    b: Vec<f64>,
    /// 行ごとの誤差 ([`super::rowerr`])
    err: Vec<f64>,
    /// 変えなかった行の中身の指紋 → 行の番号 (同じ指紋なら後の行。使う前に中身を比べる)
    rows: std::collections::HashMap<u64, usize, std::hash::BuildHasherDefault<super::redundancy::IdentityU64Hasher>>,
    /// 終わりの境界
    lb: Vec<f64>,
    ub: Vec<f64>,
}

/// 行の中身 (列・係数・右辺のビット) の指紋
fn row_print(cols: &[usize], vals: &[f64], b: f64) -> u64 {
    let mix = |h: u64, x: u64| (h.rotate_left(5) ^ x).wrapping_mul(0x517c_c1b7_2722_0a95);
    cols.iter().zip(vals).fold(b.to_bits(), |h, (&j, &v)| mix(mix(h, j as u64), v.to_bits()))
}

/// 行 `i` の誤差 (表が空なら 0)
#[inline]
fn eq_row_err(a: &FaerCsr, i: usize) -> f64 {
    if !super::rowerr::any() {
        return 0.0;
    }
    let ar = a.as_ref();
    super::rowerr::get(ar.col_indices_of_row_raw(i).iter().copied().zip(ar.values_of_row(i).iter().copied()))
}

/// 値の並びがビット単位で同じか
fn same_bits(x: &[f64], y: &[f64]) -> bool {
    x.len() == y.len() && x.iter().zip(y).all(|(u, v)| u.to_bits() == v.to_bits())
}

impl EqMemory {
    /// 控えの行と同じで、列の境界も誤差も控えのままの行に、見た印を付ける
    fn recall(&self, a: &FaerCsr, b: &[f64], lb: &[f64], ub: &[f64], seen: &mut Unmoved) {
        let Some(old) = self.a.as_ref().filter(|_| self.lb.len() == lb.len()) else { return };
        let (or, ar) = (old.as_ref(), a.as_ref());
        // 控えの後に境界の動いた列
        let moved: Vec<bool> = (0..lb.len()).map(|j| lb[j].to_bits() != self.lb[j].to_bits() || ub[j].to_bits() != self.ub[j].to_bits()).collect();
        for i in 0..ar.nrows() {
            let (cols, vals) = (ar.col_indices_of_row_raw(i), ar.values_of_row(i));
            if cols.iter().any(|&j| moved[j]) {
                continue;
            }
            let Some(&k) = self.rows.get(&row_print(cols, vals, b[i])) else { continue };
            if or.col_indices_of_row_raw(k) == cols && same_bits(or.values_of_row(k), vals) && b[i].to_bits() == self.b[k].to_bits() && eq_row_err(a, i).to_bits() == self.err[k].to_bits() {
                seen.mark(i);
            }
        }
    }

    /// 終わった伝播の、最後に見てから列の境界の動いていない行を控える
    fn store(&mut self, a: &FaerCsr, b: &[f64], lb: &[f64], ub: &[f64], err: Vec<f64>, seen: &Unmoved) {
        let ar = a.as_ref();
        self.rows.clear();
        for i in 0..ar.nrows() {
            let cols = ar.col_indices_of_row_raw(i);
            if seen.quiet(i, cols) {
                self.rows.insert(row_print(cols, ar.values_of_row(i), b[i]), i);
            }
        }
        self.a = Some(a.clone());
        self.b = b.to_vec();
        self.err = err;
        self.lb = lb.to_vec();
        self.ub = ub.to_vec();
    }
}

/// [`propagate_equalities`] の、前の回りの控え `mem` を使って変わらない行を飛ばす版 (境界・作業量・パス数は同じ。
/// 飛ばした行は `forcing_rows` に数えない)。終わりに控えを今の分に替える
pub fn propagate_equalities_mem(a: &FaerCsr, b: &[f64], lb: &mut [f64], ub: &mut [f64], passes: impl Into<PassLimit>, mem: Option<&mut EqMemory>) -> EqPropagateResult {
    let limit: PassLimit = passes.into();
    let ar = a.as_ref();
    // 相対改善閾値 (`ENOMOTO_T_EQPROP_RELTOL`、0 で無効)。
    let ints = crate::presolve::int_mask();
    let track = super::rowerr::fixed_on();
    let reltol = tunable!("ENOMOTO_T_EQPROP_RELTOL", EQPROP_RELTOL, f64);
    // 桁落ち回避の閾値 (`ENOMOTO_T_PROP_CANCEL_GUARD`、0 で無効)
    let cancel_guard = tunable!("ENOMOTO_T_PROP_CANCEL_GUARD", PROP_CANCEL_GUARD, f64);
    // 境界 old を new に置き換えるべきか: 無限の境界は常に置き換え、有限なら
    // 変化量が PROPAGATE_EPS (と reltol * (1 + |old|)) を超えるときだけ。
    let improves = |old: f64, new: f64| -> bool {
        if !old.is_finite() {
            return true;
        }
        (old - new).abs() > PROPAGATE_EPS && (reltol == 0.0 || (old - new).abs() > reltol * (1.0 + old.abs()))
    };
    let mut res = EqPropagateResult { infeasible: false, forcing_rows: 0, fixed_cols: 0, tightened: 0, converged: false, passes_used: 0, work: 0 };
    // 等式の強制行で動ける列が 1 本でも残るなら、ほかの列も固定しない (`ENOMOTO_T_FORCING_WHOLE`、既定 1、0 で以前の動き)。ほかの列だけを固定すると、
    // 残した列の値は行から 1 点に決まり、残した意味がなくなる: 幅 3.6e-11 の列 (係数 18890) を 0 に固定し、同じ行の係数 1.4e-9 の列を 500 に
    // 決めて、500.00003 を使う最適解を切った (fuzz_smallcoef の種 9316311、analysis/widecoef_20261224 の 68 節)
    let whole = tunable!("ENOMOTO_T_FORCING_WHOLE", 1usize, usize) != 0;
    // 行 i を既に強制行として数えたか (forcing_rows の重複カウント防止)
    let mut forcing_seen = vec![false; ar.nrows()];
    let mut seen = Unmoved::new(ar.ncols(), ar.nrows(), if mem.is_some() { usize::MAX } else { limit.max_passes });
    if let Some(m) = &mem {
        m.recall(a, b, lb, ub, &mut seen);
    }
    for _pass in 0..limit.max_passes {
        res.passes_used += 1;
        // `min_passes` を超えたパスでは有意な境界の変化だけを適用する (`PassLimit` 参照)。
        let strict = res.passes_used > limit.min_passes;
        // このパスでの変更回数
        let mut changed = 0usize;
        // このパスで有意な変化 (`PassLimit` 参照) があったか
        let mut significant = false;
        for i in 0..ar.nrows() {
            if seen.skip(i, || ar.col_indices_of_row_raw(i).iter().copied()) {
                res.work += ar.col_indices_of_row_raw(i).len();
                continue;
            }
            let bi = b[i];
            let row_err = eq_row_err(a, i);
            let row_len = ar.col_indices_of_row_raw(i).len();
            res.work += row_len;
            // 有限な項だけの最小/最大活動度の和
            let mut finite_sum_inf = 0.0f64;
            let mut finite_sum_sup = 0.0f64;
            // 最小/最大活動度を無限にする変数の一覧
            let mut inf_unbounded: Vec<usize> = Vec::new();
            let mut sup_unbounded: Vec<usize> = Vec::new();
            // まだ固定されていない (lb < ub) 変数の数
            let mut live = 0usize;
            for (j, v) in csr_row_iter(a, i) {
                if v == 0.0 {
                    continue;
                }
                if lb[j] < ub[j] {
                    live += 1;
                }
                if v > 0.0 {
                    if lb[j].is_finite() {
                        finite_sum_inf += v * lb[j];
                    } else {
                        inf_unbounded.push(j);
                    }
                    if ub[j].is_finite() {
                        finite_sum_sup += v * ub[j];
                    } else {
                        sup_unbounded.push(j);
                    }
                } else {
                    if ub[j].is_finite() {
                        finite_sum_inf += v * ub[j];
                    } else {
                        inf_unbounded.push(j);
                    }
                    if lb[j].is_finite() {
                        finite_sum_sup += v * lb[j];
                    } else {
                        sup_unbounded.push(j);
                    }
                }
            }
            if live == 0 {
                continue;
            }
            // 行の真の最小/最大活動度
            let min_activity = if inf_unbounded.is_empty() { finite_sum_inf } else { f64::NEG_INFINITY };
            let max_activity = if sup_unbounded.is_empty() { finite_sum_sup } else { f64::INFINITY };
            // 実行不能判定の許容誤差は既定で `PROPAGATE_EPS * (1 + max(Σ|項|, |b|))` (相対形、作業 #9)。
            // 絶対 `PROPAGATE_EPS` を超えるがこの範囲に収まる違反は、下の強制行として扱う。
            // Σ|項| は絶対の判定を超えたとき (まれ) だけ行を走査し直して求める (主ループの積算に足すと fit2d などの長い行で目に見えて遅い)。
            let unit = |d: f64| d > 0.5 && row_err == 0.0 && super::introw::exact(csr_row_iter(a, i), bi, lb, ub);
            if (min_activity > bi + PROPAGATE_EPS + row_err && (min_activity > bi + infeas_tol(PROPAGATE_EPS, abs_activity(csr_row_iter(a, i), lb, ub, false).max(bi.abs())) || unit(min_activity - bi)))
                || (max_activity < bi - PROPAGATE_EPS - row_err && (max_activity < bi - infeas_tol(PROPAGATE_EPS, abs_activity(csr_row_iter(a, i), lb, ub, true).max(bi.abs())) || unit(bi - max_activity)))
            {
                res.infeasible = true;
                return res;
            }
            // 下側の強制: 全項が最小活動度側の境界にあるときだけ b に届く。上の判定を通っているので
            // `finite_sum_inf > bi + PROPAGATE_EPS` は許容誤差内の違反 (相対形のときだけ起こる) で、これも強制とみなす
            // (絶対形のときは従来の `|finite_sum_inf - bi| <= EPS` と同値)。上側も対称。
            // 余裕が丸め誤差を越えて残る行は強制ではない ([`forcing_reaches`])。上側も同じ。
            if row_err == 0.0 && inf_unbounded.is_empty() && finite_sum_inf >= bi - PROPAGATE_EPS && forcing_reaches(bi - finite_sum_inf, bi, csr_row_iter(a, i), lb, ub, false) {
                if !forcing_seen[i] {
                    forcing_seen[i] = true;
                    res.forcing_rows += 1;
                }
                // 余裕のうちで動ける列は固定しない ([`forcing_fixes`])。1 列でも残せば、下の境界の強化に回す
                let slack = bi - finite_sum_inf;
                let scale = abs_activity(csr_row_iter(a, i), lb, ub, false).max(bi.abs());
                let keep = whole && csr_row_iter(a, i).any(|(j, v)| v != 0.0 && lb[j] < ub[j] && !forcing_fixes(slack, v, scale, ub[j] - lb[j]));
                let mut all = !keep;
                for (j, v) in csr_row_iter(a, i) {
                    if v == 0.0 {
                        continue;
                    }
                    if keep || !forcing_fixes(slack, v, scale, ub[j] - lb[j]) {
                        all = false;
                        continue;
                    }
                    if lb[j] < ub[j] {
                        res.fixed_cols += 1;
                        changed += 1;
                        significant = true;
                    }
                    if lb[j] != ub[j] {
                        seen.moved(j);
                    }
                    if v > 0.0 {
                        ub[j] = lb[j];
                    } else {
                        lb[j] = ub[j];
                    }
                }
                if all {
                    continue;
                }
            }
            // 上側の強制: 対称に、全項が最大活動度側の境界。
            if row_err == 0.0 && sup_unbounded.is_empty() && finite_sum_sup <= bi + PROPAGATE_EPS && forcing_reaches(finite_sum_sup - bi, bi, csr_row_iter(a, i), lb, ub, true) {
                if !forcing_seen[i] {
                    forcing_seen[i] = true;
                    res.forcing_rows += 1;
                }
                let slack = finite_sum_sup - bi;
                let scale = abs_activity(csr_row_iter(a, i), lb, ub, true).max(bi.abs());
                let keep = whole && csr_row_iter(a, i).any(|(j, v)| v != 0.0 && lb[j] < ub[j] && !forcing_fixes(slack, v, scale, ub[j] - lb[j]));
                let mut all = !keep;
                for (j, v) in csr_row_iter(a, i) {
                    if v == 0.0 {
                        continue;
                    }
                    if keep || !forcing_fixes(slack, v, scale, ub[j] - lb[j]) {
                        all = false;
                        continue;
                    }
                    if lb[j] < ub[j] {
                        res.fixed_cols += 1;
                        changed += 1;
                        significant = true;
                    }
                    if lb[j] != ub[j] {
                        seen.moved(j);
                    }
                    if v > 0.0 {
                        lb[j] = ub[j];
                    } else {
                        ub[j] = lb[j];
                    }
                }
                if all {
                    continue;
                }
            }
            // 桁落ち判定の係数 (`refine_candidate` 参照)
            let coeff = cancel_coeff(row_len, cancel_guard);
            for (k, aik) in csr_row_iter(a, i) {
                if aik == 0.0 || lb[k] == ub[k] {
                    continue;
                }
                // `A_i x <= b` 側: k を除いた最小活動度 l_s から境界を得る。
                // k の寄与が行を支配するときは、引き算の桁落ちを避けて k を除いた和を直接計算する
                // (`PROP_CANCEL_GUARD` 参照。ken-18 の行 3749 で下限が相対 4e-14 ずれたのと同じ機序)。
                let l_s = if inf_unbounded.is_empty() {
                    let bound_k = if aik > 0.0 { lb[k] } else { ub[k] };
                    Some((finite_sum_inf - aik * bound_k, bound_k.abs()))
                } else if inf_unbounded.len() == 1 && inf_unbounded[0] == k {
                    Some((finite_sum_inf, 0.0))
                } else {
                    None
                };
                // 候補 c が境界 old を (有意に) 締めるか。締めるときだけ桁落ちを見て精緻化し (`refine_candidate`)、判定し直す。
                let tightens_ub = |old: f64, c: f64| c < old - PROPAGATE_EPS && improves(old, c) && (!strict || significant_change(old, c, limit.sig_reltol));
                let tightens_lb = |old: f64, c: f64| c > old + PROPAGATE_EPS && improves(old, c) && (!strict || significant_change(old, c, limit.sig_reltol));
                if let Some((l_s, bound_abs)) = l_s {
                    let candidate = (bi - l_s) / aik;
                    if aik > 0.0 {
                        if tightens_ub(ub[k], candidate) {
                            let candidate = refine_candidate(candidate, bi, aik, bound_abs, coeff, || activity_excluding(csr_row_iter(a, i), k, lb, ub, false));
                            let candidate = relax_rounding(candidate, true, bi, aik, row_err, || finite_abs_activity(csr_row_iter(a, i), k, lb, ub, false));
                            let candidate = int_inward(ints.as_deref(), k, candidate, true, bi, aik, row_err, || super::introw::exact(csr_row_iter(a, i), bi, lb, ub), || finite_abs_activity(csr_row_iter(a, i), k, lb, ub, false));
                            if tightens_ub(ub[k], candidate) {
                                significant |= significant_change(ub[k], candidate, limit.sig_reltol);
                                ub[k] = candidate;
                                if track {
                                    super::rowerr::note_bound(k, true, candidate);
                                }
                                seen.moved(k);
                                changed += 1;
                                res.tightened += 1;
                            } else if row_err > 0.0 {
                                super::rowerr::count(2);
                            }
                        }
                    } else if tightens_lb(lb[k], candidate) {
                        let candidate = refine_candidate(candidate, bi, aik, bound_abs, coeff, || activity_excluding(csr_row_iter(a, i), k, lb, ub, false));
                        let candidate = relax_rounding(candidate, false, bi, aik, row_err, || finite_abs_activity(csr_row_iter(a, i), k, lb, ub, false));
                        let candidate = int_inward(ints.as_deref(), k, candidate, false, bi, aik, row_err, || super::introw::exact(csr_row_iter(a, i), bi, lb, ub), || finite_abs_activity(csr_row_iter(a, i), k, lb, ub, false));
                        if tightens_lb(lb[k], candidate) {
                            significant |= significant_change(lb[k], candidate, limit.sig_reltol);
                            lb[k] = candidate;
                            if track {
                                super::rowerr::note_bound(k, false, candidate);
                            }
                            seen.moved(k);
                            changed += 1;
                            res.tightened += 1;
                        } else if row_err > 0.0 {
                            super::rowerr::count(2);
                        }
                    }
                }
                // `A_i x >= b` 側: k を除いた最大活動度 u_s から境界を得る。
                let u_s = if sup_unbounded.is_empty() {
                    let bound_k = if aik > 0.0 { ub[k] } else { lb[k] };
                    Some((finite_sum_sup - aik * bound_k, bound_k.abs()))
                } else if sup_unbounded.len() == 1 && sup_unbounded[0] == k {
                    Some((finite_sum_sup, 0.0))
                } else {
                    None
                };
                if let Some((u_s, bound_abs)) = u_s {
                    let candidate = (bi - u_s) / aik;
                    if aik > 0.0 {
                        if tightens_lb(lb[k], candidate) {
                            let candidate = refine_candidate(candidate, bi, aik, bound_abs, coeff, || activity_excluding(csr_row_iter(a, i), k, lb, ub, true));
                            let candidate = relax_rounding(candidate, false, bi, aik, row_err, || finite_abs_activity(csr_row_iter(a, i), k, lb, ub, true));
                            let candidate = int_inward(ints.as_deref(), k, candidate, false, bi, aik, row_err, || super::introw::exact(csr_row_iter(a, i), bi, lb, ub), || finite_abs_activity(csr_row_iter(a, i), k, lb, ub, true));
                            if tightens_lb(lb[k], candidate) {
                                significant |= significant_change(lb[k], candidate, limit.sig_reltol);
                                lb[k] = candidate;
                                if track {
                                    super::rowerr::note_bound(k, false, candidate);
                                }
                                seen.moved(k);
                                changed += 1;
                                res.tightened += 1;
                            } else if row_err > 0.0 {
                                super::rowerr::count(2);
                            }
                        }
                    } else if tightens_ub(ub[k], candidate) {
                        let candidate = refine_candidate(candidate, bi, aik, bound_abs, coeff, || activity_excluding(csr_row_iter(a, i), k, lb, ub, true));
                        let candidate = relax_rounding(candidate, true, bi, aik, row_err, || finite_abs_activity(csr_row_iter(a, i), k, lb, ub, true));
                        let candidate = int_inward(ints.as_deref(), k, candidate, true, bi, aik, row_err, || super::introw::exact(csr_row_iter(a, i), bi, lb, ub), || finite_abs_activity(csr_row_iter(a, i), k, lb, ub, true));
                        if tightens_ub(ub[k], candidate) {
                            significant |= significant_change(ub[k], candidate, limit.sig_reltol);
                            ub[k] = candidate;
                            if track {
                                super::rowerr::note_bound(k, true, candidate);
                            }
                            seen.moved(k);
                            changed += 1;
                            res.tightened += 1;
                        } else if row_err > 0.0 {
                            super::rowerr::count(2);
                        }
                    }
                }
                if lb[k] > ub[k] + PROPAGATE_EPS && lb[k] > ub[k] + crossing_tol(lb[k], ub[k]) {
                    res.infeasible = true;
                    return res;
                }
                if lb[k] > ub[k] {
                    // 許容誤差 (`crossing_tol`、既定は相対形) 以内の交差: 1 点に揃える (連続列は `ENOMOTO_T_CROSS_SWAP` なら狭い区間)。
                    settle_crossing(k, &mut lb[k], &mut ub[k]);
                    seen.moved(k);
                }
            }
        }
        if changed == 0 || (res.passes_used >= limit.min_passes && !significant) {
            res.converged = true;
            break;
        }
        if res.work >= limit.max_work {
            break;
        }
    }
    if let Some(m) = mem {
        if res.passes_used <= limit.min_passes {
            // 伝播の間は誤差の表に行が増えないので、終わりに読んでも見たときの値
            let errs = (0..ar.nrows()).map(|i| eq_row_err(a, i)).collect();
            m.store(a, b, lb, ub, errs, &seen);
        } else {
            // 小さな変化を捨てるパスまで回ったので、「変えなかった」は次の回りの普通のパスには当てはまらない
            *m = EqMemory::default();
        }
    }
    res
}

/// 等式伝播 ([`propagate_equalities`]) のテスト。
#[cfg(test)]
mod eqprop_tests {
    use super::*;

    /// 乱数の等式系を、行の削除・変更・追加と境界の変更をはさんで何度も伝播し、控えを使う版が使わない版とビット単位で同じ境界・作業量・パス数になる
    #[test]
    fn memory_does_not_change_the_result() {
        let mut seed = 0x9e37_79b9_7f4a_7c15u64;
        let mut rnd = move |m: usize| {
            seed ^= seed << 13;
            seed ^= seed >> 7;
            seed ^= seed << 17;
            (seed >> 20) as usize % m
        };
        let (mut kept, mut tightened) = (0usize, 0usize);
        for case in 0..1500 {
            let n = 4 + rnd(12);
            let _guard = (case % 2 == 0).then(|| crate::presolve::set_int_mask_for_test((0..n).map(|_| rnd(2) == 0).collect()));
            let mut new_row = || -> (Vec<(usize, f64)>, f64) {
                let mut c: Vec<usize> = (0..2 + rnd(3)).map(|_| rnd(n)).collect();
                c.sort_unstable();
                c.dedup();
                (c.into_iter().map(|j| (j, [1.0, -1.0, 2.0, -3.0, 0.7][rnd(5)])).collect(), rnd(12) as f64)
            };
            let mut rows: Vec<_> = (0..3 + case % 8).map(|_| new_row()).collect();
            let mut lb: Vec<f64> = (0..n).map(|j| if (case + j) % 5 == 0 { f64::NEG_INFINITY } else { 0.0 }).collect();
            let mut ub: Vec<f64> = (0..n).map(|j| if (case + j) % 7 == 0 { f64::INFINITY } else { 9.0 + (j % 4) as f64 }).collect();
            let mut mem = EqMemory::default();
            for round in 0..6 {
                let a = csr_from_rows(&rows.iter().map(|r| r.0.clone()).collect::<Vec<_>>(), n);
                let b: Vec<f64> = rows.iter().map(|r| r.1).collect();
                let limit = if case % 3 == 0 { PassLimit { min_passes: 1, max_passes: 6, sig_reltol: 1e-3, max_work: usize::MAX } } else { PassLimit::fixed(1 + case % 3) };
                let (mut l1, mut u1, mut l2, mut u2) = (lb.clone(), ub.clone(), lb.clone(), ub.clone());
                kept += mem.rows.len();
                let r1 = propagate_equalities(&a, &b, &mut l1, &mut u1, limit);
                let r2 = propagate_equalities_mem(&a, &b, &mut l2, &mut u2, limit, Some(&mut mem));
                assert_eq!((r1.infeasible, r1.fixed_cols, r1.tightened, r1.converged, r1.passes_used), (r2.infeasible, r2.fixed_cols, r2.tightened, r2.converged, r2.passes_used), "case {case} round {round}");
                if r1.infeasible {
                    break;
                }
                assert!(same_bits(&l1, &l2) && same_bits(&u1, &u2) && r1.work == r2.work, "case {case} round {round}");
                tightened += r1.tightened;
                (lb, ub) = (l1, u1);
                let k = (case + round) % rows.len();
                match (case + round) % 4 {
                    0 if rows.len() > 2 => drop(rows.remove(k)),
                    1 => rows[k].1 += 1.0,
                    2 => ub[k % n] = ub[k % n].min(6.0).max(lb[k % n]),
                    _ => {
                        let mut r = rows[k].clone();
                        r.0[0].1 += 1.0;
                        rows.push(r);
                    }
                }
            }
        }
        assert!(kept > 2000 && tightened > 1000, "kept {kept} tightened {tightened}");
    }

    /// 等式の強制行で各項が対応する側の境界に固定され、統計が正しく数えられることを確認。
    #[test]
    fn forcing_row_fixes_every_term_at_its_matching_bound() {
        // x0 in [2,10], x1 in [0,6], 行 x0 - x1 = -4。最小活動度 2 - 6 = -4 = b。
        let a = csr_from_rows(&[vec![(0, 1.0), (1, -1.0)]], 2);
        let b = vec![-4.0];
        let mut lb = vec![2.0, 0.0];
        let mut ub = vec![10.0, 6.0];
        let res = propagate_equalities(&a, &b, &mut lb, &mut ub, 1);
        assert!(!res.infeasible);
        assert_eq!(res.forcing_rows, 1);
        assert_eq!(res.fixed_cols, 2);
        assert!((lb[0] - 2.0).abs() < 1e-9 && (ub[0] - 2.0).abs() < 1e-9, "x0={:?}/{:?}", lb[0], ub[0]);
        assert!((lb[1] - 6.0).abs() < 1e-9 && (ub[1] - 6.0).abs() < 1e-9, "x1={:?}/{:?}", lb[1], ub[1]);
    }

    /// 自由変数が等式行から有限の境界を得ることを確認。
    #[test]
    fn free_column_gets_a_finite_bound_from_an_equality_row() {
        // x0 自由, x1 in [0,5], 行 x0 + x1 = 3 → x0 = 3 - x1 in [-2, 3]。
        let a = csr_from_rows(&[vec![(0, 1.0), (1, 1.0)]], 2);
        let b = vec![3.0];
        let mut lb = vec![f64::NEG_INFINITY, 0.0];
        let mut ub = vec![f64::INFINITY, 5.0];
        let res = propagate_equalities(&a, &b, &mut lb, &mut ub, 2);
        assert!(!res.infeasible);
        assert!(res.tightened >= 2, "tightened={}", res.tightened);
        assert!((lb[0] - (-2.0)).abs() < 1e-9, "lb[0]={}", lb[0]);
        assert!((ub[0] - 3.0).abs() < 1e-9, "ub[0]={}", ub[0]);
    }

    /// 最大活動度が右辺に届かない等式行が実行不能と判定されることを確認。
    #[test]
    fn contradictory_equality_row_is_infeasible() {
        // x0, x1 in [0,1], 行 x0 + x1 = 5: 最大活動度 2 < 5。
        let a = csr_from_rows(&[vec![(0, 1.0), (1, 1.0)]], 2);
        let b = vec![5.0];
        let mut lb = vec![0.0, 0.0];
        let mut ub = vec![1.0, 1.0];
        let res = propagate_equalities(&a, &b, &mut lb, &mut ub, 1);
        assert!(res.infeasible);
    }

    /// 桁落ちの安全網: 行 `a0 x0 + x1 + x2 + x3 = 0` で x0 の寄与 (a0 * ub0 = -1e12) が他の項 (~2) を 1e12 倍支配する。
    /// `finite_sum - contrib` の引き算では x0 の下限が相対 1e-5 級ずれ (相対 1e-7 のクランプでも吸収できず、
    /// 後段の rowsingleton が実行可能な問題を実行不能と誤判定しうる)、k を除いた和を直接計算すると
    /// 後段が計算する値 `-(Σ x_j) / a0` とビット単位で一致する。ken-18 (支配 650 倍、誤差 4e-14) の極端な版。
    #[test]
    fn dominant_term_bound_avoids_cancellation() {
        let a0 = -1e-3;
        let ub0 = 1e15;
        let lows = [0.3, 0.7, 1.1];
        let a = csr_from_rows(&[vec![(0, a0), (1, 1.0), (2, 1.0), (3, 1.0)]], 4);
        let b = vec![0.0];
        let mut lb = vec![0.0, lows[0], lows[1], lows[2]];
        let mut ub = vec![ub0, 10.0, 10.0, 10.0];
        let res = propagate_equalities(&a, &b, &mut lb, &mut ub, 1);
        assert!(!res.infeasible);
        let exact = -(lows[0] + lows[1] + lows[2]) / a0;
        // 旧式 (引き算) の値は相対 1e-7 を超えてずれる (この試験が桁落ちを実際に踏んでいることの確認)
        let finite_sum = a0 * ub0 + lows[0] + lows[1] + lows[2];
        let naive = -(finite_sum - a0 * ub0) / a0;
        assert!((naive - exact).abs() > 1e-7 * exact.abs(), "naive={naive} exact={exact}");
        assert_eq!(lb[0], exact);
    }

    /// 余裕の残る等式行を強制とみなさない ([`forcing_reaches`]): x0 in [0, 2e-9]、x1 in [0, 1]、行 `-0.1 x0 + x1 = 0`。
    /// 最小活動度 -2e-10 は右辺 0 に余裕 2e-10 で届かないので強制ではない (従来は x0 を 2e-9 に固定していた。x = 0 は実行可能)。
    /// 上側も対称 (`0.1 x0 - x1 = 0`)。
    #[test]
    fn equality_row_with_slack_is_not_forcing() {
        for sign in [1.0, -1.0] {
            let a = csr_from_rows(&[vec![(0, -0.1 * sign), (1, sign)]], 2);
            let b = vec![0.0];
            let mut lb = vec![0.0, 0.0];
            let mut ub = vec![2e-9, 1.0];
            let res = propagate_equalities(&a, &b, &mut lb, &mut ub, 5);
            assert!(!res.infeasible);
            assert_eq!(res.forcing_rows, 0);
            assert_eq!(lb[0], 0.0, "sign={sign} lb={lb:?} ub={ub:?}");
            assert!(ub[1] <= 2e-10 * (1.0 + 1e-12), "sign={sign} ub={ub:?}");
        }
    }

    /// 相対形の実行不能判定: スケール後の大きな量 (1e8) で、活動度が右辺を丸め程度 (相対 1e-15) だけ
    /// 超える等式行は実行不能ではなく強制行として扱う。相対 1e-6 超えるものは従来どおり実行不能。
    #[test]
    fn relative_tolerance_in_equality_infeasibility() {
        // x0 in [1e8, 2e8], x1 in [0, 1]: 行 x0 + x1 = 1e8 - 1e-7 (最小活動度が 1e-7 = 相対 1e-15 だけ超える)
        let a = csr_from_rows(&[vec![(0, 1.0), (1, 1.0)]], 2);
        let b = vec![1e8 - 1e-7];
        let mut lb = vec![1e8, 0.0];
        let mut ub = vec![2e8, 1.0];
        let res = propagate_equalities(&a, &b, &mut lb, &mut ub, 1);
        assert!(!res.infeasible);
        // x0 は 1e8 に固定する。x1 (係数 1) は行の丸め誤差 4ε·1e8 ≈ 9e-8 の分だけ動けるので固定せず、境界の強化で
        // [0, 1e-7] 以内に締める ([`forcing_fixes`]、HIGHSFIX。以前は x1 = 0 に固定していた)
        // (x0 の値は 1e8 か、行から締めた 1e8 - 1e-7 の丸め。どちらも相対 1e-15 の差。1e-7 のすれ違いは 1 点に固定せず、両端を入れ替えた
        // 区間で残す: [`settle_crossing`])
        assert!(lb[0] <= ub[0] && (lb[0] - 1e8).abs() <= 1e-7 && (ub[0] - 1e8).abs() <= 1e-7, "lb={lb:?} ub={ub:?}");
        assert!(lb[1] == 0.0 && ub[1] <= 1e-7, "lb={lb:?} ub={ub:?}");
        // 相対 1e-6 のはみ出しは実行不能
        let b = vec![1e8 * (1.0 - 1e-6)];
        let mut lb = vec![1e8, 0.0];
        let mut ub = vec![2e8, 1.0];
        let res = propagate_equalities(&a, &b, &mut lb, &mut ub, 1);
        assert!(res.infeasible);
    }
}
