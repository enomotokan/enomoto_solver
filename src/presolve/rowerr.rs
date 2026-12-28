//! 代入で桁落ちした行の誤差の表 (MIP の前処理だけ、`ENOMOTO_T_ROWERR=0` で切)。作業ブランチの同名のモジュールのうち、2 項の等式の代入
//! ([`super::doubleton`]) で登録し、固定列の畳み込み ([`super::foldfixed`]) で引き継ぎ、伝播 ([`super::propagate`]・
//! `crate::mip::domain`) と係数の締めで読む部分だけの移植。手伝いのスレッドには表を写さない (そこで新しく作る `Domain` は従来どおり)。
//!
//! 代入 (`row -= factor * pivot`) で係数や右辺が 4e13 から 1e5 に縮んでも、丸めの誤差は元の量に比例したまま残る。伝播はこの行の
//! 今の大きさから誤差を見積もるので締めすぎ、整数列の境界を 1 つ誤って丸める (analysis/highsfix_20261211/fuzz_smallcoef.py の種 3749:
//! 誤差 0.037 の行から作った下限が 3 から 4 になり、最適解を切った)。
//!
//! そこで、代入の結果の行のうち、元の量から見た誤差が今の大きさから見た見積もりを越えるものだけを、係数の並びの指紋で表に入れる
//! (行は前処理の途中で並べ替え・詰め替えられるので、番号でなく中身で引く。向きの反転は同じとみなす)。桁落ちのない問題では表は空で、
//! 読む側は何もしない (結果は 1 ビットも変わらない)。
use crate::params::presolve::PROPAGATE_EPS;
use std::cell::{Cell, RefCell};
use std::collections::HashMap;

thread_local! {
    static TAB: RefCell<HashMap<u64, f64>> = RefCell::new(HashMap::new());
    /// 境界の項を右辺へ移して 1 列だけになった整数列の行の、引き算の丸め ([`note_moved_single`]・[`single`])
    static SINGLE: RefCell<HashMap<u64, f64>> = RefCell::new(HashMap::new());
    /// 表が空でないか
    static ANY: Cell<bool> = const { Cell::new(false) };
    /// 入れ子の求解の深さ ([`Scope`])
    static DEPTH: Cell<usize> = const { Cell::new(0) };
}

/// 登録するか (MIP の前処理の中だけ。LP の前処理では何もしない)
#[inline]
pub(crate) fn on() -> bool {
    tunable!("ENOMOTO_T_ROWERR", 1usize, usize) != 0 && super::INT_MASK.with(|m| m.borrow().is_some())
}

/// 表を空にする
fn reset() {
    SINGLE.with(|t| t.borrow_mut().clear());
    if ANY.with(|a| a.replace(false)) {
        TAB.with(|t| t.borrow_mut().clear());
    }
}

/// MIP の求解の範囲。このスレッドで一番外のものの始めと終わりに表を空にする (後で解く別の問題に前の問題の行を残さない)
pub(crate) struct Scope;

impl Scope {
    pub(crate) fn enter() -> Self {
        if DEPTH.with(|d| d.replace(d.get() + 1)) == 0 {
            reset();
        }
        Scope
    }
}

impl Drop for Scope {
    fn drop(&mut self) {
        if DEPTH.with(|d| d.replace(d.get() - 1)) == 1 {
            reset();
        }
    }
}

/// 係数の並びの指紋 (項の順・全体の符号に依らない)
fn key(row: &[(usize, f64)]) -> u64 {
    let nz = row.iter().filter(|t| t.1 != 0.0);
    let neg = nz.clone().min_by_key(|t| t.0).is_some_and(|t| t.1 < 0.0);
    nz.fold(0u64, |h, &(j, v)| {
        let mut x = (j as u64).wrapping_mul(0x9E37_79B9_7F4A_7C15) ^ (if neg { -v } else { v }).to_bits();
        x = (x ^ (x >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        x = (x ^ (x >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        h.wrapping_add(x ^ (x >> 31))
    })
}

/// 引く価値があるか (表が空なら偽。読む側はこれが偽なら従来どおり)
#[inline]
pub(crate) fn any() -> bool {
    ANY.with(|a| a.get())
}

/// 行の誤差 (表になければ 0)
#[inline]
pub(crate) fn get(row: &[(usize, f64)]) -> f64 {
    if !any() {
        return 0.0;
    }
    TAB.with(|t| t.borrow().get(&key(row)).copied().unwrap_or(0.0))
}

/// 行の誤差を表に入れる。境界の候補への効き `err / min|a_j|` が [`PROPAGATE_EPS`] 以下の行は入れない (ふつうの問題の 1e-13 ほどの桁落ちは
/// ここで落ちる)。ただし元の行から引き継いだ誤差がある (`known`) 1 列だけの行は、小さくても捨てない。
/// 1 列だけの行は、ふつうの境界の行と見分けがつかないので入れず、呼び手が不等式の右辺に足すべき誤差を返す (ほかは 0)
#[must_use]
fn put(row: &[(usize, f64)], err: f64, known: bool) -> f64 {
    let small = row.iter().filter(|t| t.1 != 0.0).fold(f64::INFINITY, |m, t| m.min(t.1.abs()));
    if row.is_empty() || !(err > PROPAGATE_EPS * small || known && err > 0.0 && row.len() == 1) {
        return 0.0;
    }
    if row.len() == 1 {
        return err;
    }
    TAB.with(|t| {
        let mut t = t.borrow_mut();
        let e = t.entry(key(row)).or_insert(0.0);
        *e = e.max(err);
    });
    ANY.with(|a| a.set(true));
    0.0
}

/// 行の丸めの尺度 `|rhs| + Σ|a_j| max(|l_j|, |u_j|)` (無限の境界の項は除く)
fn scale(row: &[(usize, f64)], rhs: f64, lb: &[f64], ub: &[f64]) -> f64 {
    row.iter().fold(rhs.abs(), |s, &(j, v)| {
        let t = v.abs() * lb[j].abs().max(ub[j].abs());
        if t.is_finite() { s + t } else { s }
    })
}

/// 1 行 `old` を何本ものピボット行の代入でまとめて `new` に書き換えたときの、誤差の登録。`old`・`new` の全体を読む量はピボット行に
/// よらないので 1 回だけ計る (長い行に代入が何百本も入ると、毎回計ると行の長さ × 代入の数になる)
pub(crate) struct Rewrite<'a> {
    new: &'a [(usize, f64)],
    lb: &'a [f64],
    ub: &'a [f64],
    scale_old: f64,
    scale_new: f64,
    err_old: f64,
}

impl<'a> Rewrite<'a> {
    pub(crate) fn new(old: &'a [(usize, f64)], old_rhs: f64, new: &'a [(usize, f64)], new_rhs: f64, lb: &'a [f64], ub: &'a [f64]) -> Self {
        Rewrite { new, lb, ub, scale_old: scale(old, old_rhs, lb, ub), scale_new: scale(new, new_rhs, lb, ub), err_old: get(old) }
    }

    /// 代入 `new = old - factor * pivot` (右辺も)。元の行・ピボット行の誤差は引き継ぐ。返り値は [`put`] と同じ
    pub(crate) fn note(&self, pivot: &[(usize, f64)], pivot_rhs: f64, factor: f64) -> f64 {
        let from = self.err_old + factor.abs() * get(pivot);
        let err = from + f64::EPSILON * (self.scale_old + factor.abs() * scale(pivot, pivot_rhs, self.lb, self.ub));
        // 今の大きさから見た見積もり (伝播の `relax_rounding` の 4 ε) で足りる行は入れない
        if err > 4.0 * f64::EPSILON * self.scale_new { put(self.new, err, from > 0.0) } else { 0.0 }
    }
}

/// 2 項の等式行 `pivot` (右辺 `rhs`) で列を消したとき、その列の境界の項 (`係数 × 境界` = `side`) を右辺に移した不等式 `new` の誤差:
/// 等式行の誤差と、その引き算の丸め。返り値は [`put`] と同じ。等式行に誤差がなければ何もしない
pub(crate) fn bound_row(pivot: &[(usize, f64)], rhs: f64, side: f64, new: &[(usize, f64)]) -> f64 {
    let from = if on() { get(pivot) } else { 0.0 };
    if from == 0.0 {
        return 0.0;
    }
    put(new, from + f64::EPSILON * (rhs.abs() + side.abs()), true)
}

/// [`bound_row`] の不等式が、続く代入 (残す列も同じパスで消える) で `new` に書き換わったときの、引き算 (`rhs - side`) の丸めの分。引き算の直後の行では
/// 境界の候補への効きが小さくても、代入で係数が縮むと広がる: 2.4e8 どうしの引き算の丸め 3e-8 が、係数 9 の行では無害でも、代入で係数が 7.6e-6 になった行では
/// 整数列の下限を 0 から 5.8e-4 に上げ、それが 1 に丸まって最適解を切った (lp_fuzz_wide の種 9022950、analysis/widecoef_20261224 の 46 節)。
/// 効くかは書き換えた後の係数で決める ([`put`]。返り値も同じ)。`ENOMOTO_T_ROWERR_BOUNDROW` のビット 2。ビット 4 は [`without_col`] の同じ丸め
/// (2026-12-27 から既定 7、1 で以前の動き)
pub(crate) fn chained_bound_row(rhs: f64, side: f64, new: &[(usize, f64)]) -> f64 {
    if tunable!("ENOMOTO_T_ROWERR_BOUNDROW", 7usize, usize) & 2 == 0 || !on() {
        return 0.0;
    }
    put(new, f64::EPSILON * (rhs.abs() + side.abs()), false)
}

/// 列の境界の項を右辺へ移して (`rhs - side`) 1 列だけになった不等式 `new` の、引き算の丸めを覚える ([`single`]。右辺は動かさない)。整数列の境界の行を
/// 外側の整数にすると行を 1e-6 より大きく破るかを見る所 (`propagate::int_inward`) は、右辺の今の大きさしか知らず、3.4e10 どうしの引き算の残り 3.8e-6 を
/// 本物の破れとみて、整数列の下限を 0 から 1 にしていた (lp_fuzz_wide の種 9068276、analysis/widecoef_20261224 の 48 節)。効きうるのは丸めが
/// 許容 1e-6 に近い行だけなので、それより小さい丸めは覚えない (ふつうの問題では何もしない)。`ENOMOTO_T_ROWERR_SINGLE=0` で以前の動き
pub(crate) fn note_moved_single(rhs: f64, side: f64, new: &[(usize, f64)]) {
    let op = f64::EPSILON * (rhs.abs() + side.abs());
    if op > 1e-7 && new.len() == 1 && on() && super::is_int_col(new[0].0) {
        let k = key(new);
        SINGLE.with(|t| {
            let mut t = t.borrow_mut();
            let e = t.entry(k).or_insert(0.0);
            *e = e.max(op);
        });
    }
}

/// 1 列だけの行 `coeff x_j` について覚えた丸め ([`note_moved_single`]。なければ 0)
pub(crate) fn single(j: usize, coeff: f64) -> f64 {
    if SINGLE.with(|t| t.borrow().is_empty()) || tunable!("ENOMOTO_T_ROWERR_SINGLE", 1usize, usize) == 0 {
        return 0.0;
    }
    SINGLE.with(|t| t.borrow().get(&key(&[(j, coeff)])).copied().unwrap_or(0.0))
}

/// 前処理の途中の行 `row` の辺から論理的な結論 (衝突の組・含意・支配) を引く所が、辺をこれだけ緩めて読む誤差 (表が空なら 0)。結論は木へそのまま渡り、
/// 後で行を緩めても (`mip::relax_rowerr_rows`) 取り消せない: 右辺 1.6e10 から 6 に縮んだ行の誤差 1.9e-6 を許容 1e-9 で読み、
/// `11 x + 3 (1 - z) <= 14` の右辺を 13.999998 とみて「x と 1 - z は同時に 1 にならない」とし、最適解を切っていた (scripts/lp_fuzz_wide.py の
/// MIP の種 901383、analysis/widecoef_20261224 の 40 節)。`ENOMOTO_T_ROWERR_LOGIC=0` で以前の動き (書き換えでの引き継ぎ [`rewritten`] も)
pub(crate) fn logic(row: &[(usize, f64)]) -> f64 {
    if any() && tunable!("ENOMOTO_T_ROWERR_LOGIC", 1usize, usize) != 0 { get(row) } else { 0.0 }
}

/// 誤差が `err` ([`logic`]) の行を `new` に書き換えたとき、誤差を引き継ぐ。返り値は [`put`] と同じ (1 列だけなら呼び手が辺を緩める)
pub(crate) fn rewritten(new: &[(usize, f64)], err: f64) -> f64 {
    tag(new, err)
}

/// 行 `old` から列を外した行 `new` へ誤差を引き継ぐ ([`super::colsingleton`]・[`super::slackcol`] は外した項の境界 `side` を右辺 `rhs` に移すので、その引き算の
/// 丸めも足す。[`super::parallelcols`] は併合した列の項を外すだけ)。`old` に誤差がなければ、引き算の丸めだけを見る。返り値は [`put`] と同じ
pub(crate) fn without_col(old: &[(usize, f64)], new: &[(usize, f64)], rhs: f64, side: f64) -> f64 {
    let err = logic(old);
    note_moved_single(rhs, side, new);
    let op = f64::EPSILON * (rhs.abs() + side.abs());
    if err > 0.0 {
        return rewritten(new, err + op);
    }
    // 誤差のない行でも、項の境界を移す引き算の丸めが残りの係数に対して効く大きさなら付ける (lp_fuzz_wide の種 9048112、analysis/widecoef_20261224 の 46 節)
    if op > 0.0 && on() && tunable!("ENOMOTO_T_ROWERR_BOUNDROW", 7usize, usize) & 4 != 0 { put(new, op, false) } else { 0.0 }
}

/// 誤差が `err` と分かっている行 `new` を表に入れる (MIP 側の疎化 `mip::sparsify_rows_highs`)。返り値は [`put`] と同じ
pub(crate) fn tag(new: &[(usize, f64)], err: f64) -> f64 {
    if err > 0.0 { put(new, err, true) } else { 0.0 }
}

/// 誤差のある行 `old` を `new` に書き換えた (固定列を外した) とき、誤差を引き継ぐ。返り値は [`put`] と同じ
pub(crate) fn carry(old: &[(usize, f64)], new: &[(usize, f64)]) -> f64 {
    let e = get(old);
    if e > 0.0 { put(new, e, true) } else { 0.0 }
}
