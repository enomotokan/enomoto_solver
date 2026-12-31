//! `ENOMOTO_T_ROWERR` (2026-12-24 から既定、`=0` で切。analysis/widecoef_20261224 の 7 節): 代入で桁落ちした行の誤差の表 (MIP の前処理だけ)。
//!
//! 係数の範囲が広い問題では、代入 (`row -= factor * pivot`) で係数や右辺が 5e7 から 30 に縮んでも、丸めの誤差は元の量に比例したまま残る。
//! 伝播はこの行の今の大きさから誤差を見積もる ([`super::propagate`] の `relax_rounding`) ので、締めすぎた境界が次の行の係数の比で広がり、
//! 整数列の境界を 1 つ誤って丸める (scripts/lp_fuzz_wide.py の MIP の種 3866: 下限 187 が 188 になる)。
//!
//! そこで、代入の結果の行のうち、元の量から見た誤差が今の大きさから見た見積もりを越えるもの (桁落ちした行) だけを、行の係数の並びの指紋で
//! 表に入れる。行は前処理の途中で何度も並べ替え・詰め替えられるので、番号でなく中身で引く (向きの反転は同じとみなす。中身が書き換わった行は
//! 表から外れるので、書き換える側が [`carry`] で引き継ぐ)。桁落ちのない問題では表は空で、読む側は何もしない (結果は 1 ビットも変わらない)。
use crate::fixhash::HashMap;
use crate::params::presolve::PROPAGATE_EPS;
use std::cell::{Cell, RefCell};

/// 数え: [表に入れた行 (延べ), 緩めた境界の候補, 緩めて締めなくなった候補, 見送った固定・削除・実行不能, 緩めた係数の強化・正規化, `Domain` に渡した行 (延べ),
/// 丸めが整数列に効く行 (延べ、`domain::int_row_err`), 見送った行の疎化 (`mip::sparsify_rows_highs`),
/// 消した古い強分岐の下界 (`ENOMOTO_T_MIP_STALE_SB`), 許容の内に戻ったので取り替えた研磨 (`ENOMOTO_T_POLISH_FEAS`),
/// 求解の印を引き継いでいないスレッドで読んだ回数 (`mip::domain::own` の付け忘れ、0 のはず),
/// 境界への効きは小さいが、引き継いだものなので捨てなかった誤差 (`ENOMOTO_T_ROWERR_KEEP`)]
pub(crate) static STAT: [std::sync::atomic::AtomicU64; 12] = [const { std::sync::atomic::AtomicU64::new(0) }; 12];

thread_local! {
    static TAB: RefCell<HashMap<u64, f64>> = RefCell::new(HashMap::default());
    /// 桁落ちしたが、その行の境界への効きが小さいので表に入れなかった行の誤差 ([`from_err`])
    static SMALL: RefCell<HashMap<u64, f64>> = RefCell::new(HashMap::default());
    /// 1 列だけになった行の誤差 ([`single`])
    static SINGLE: RefCell<HashMap<u64, f64>> = RefCell::new(HashMap::default());
    /// 行から締めた連続列の境界の値と誤差 (列ごとに [下限, 上限]、[`note_bound`]。誤差が負なら [`relax_bounds`] で緩めた後)
    static BOUND: RefCell<Vec<[(f64, f64); 2]>> = const { RefCell::new(Vec::new()) };
    /// 境界の候補を出した直前の行の計算の誤差 ([`set_candidate_err`])
    static CAND: Cell<f64> = const { Cell::new(0.0) };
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

pub(crate) fn count(k: usize) {
    STAT[k].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
}

/// 表を空にする
fn reset() {
    if ANY.with(|a| a.replace(false)) {
        TAB.with(|t| t.borrow_mut().clear());
    }
    SMALL.with(|t| t.borrow_mut().clear());
    SINGLE.with(|t| t.borrow_mut().clear());
    BOUND.with(|t| t.borrow_mut().clear());
}

/// `ENOMOTO_T_ROWERR_FIXED` (既定 1、0 で以前の動き。analysis/fixederr_20270101): 行から締めた連続列の境界の値の誤差を覚え、その値で固定した列を
/// 右辺へ移すときに `|係数| × 誤差` を行の誤差に足すか。移した量の足し算の丸めだけを数えていたので、1.375 の列を等式の行 (大きさ 1.8e4) から
/// 1.3750000000042 に固定し、係数 1.9e6 の行へ移して右辺が 8e-6 きつくなり、整数列の下限 2962 が 2963 になっていた (lp_fuzz_wide の MIP の種 303034)
pub(crate) fn fixed_on() -> bool {
    on() && tunable!("ENOMOTO_T_ROWERR_FIXED", 1usize, usize) != 0
}

/// 伝播が境界の候補を出したときの誤差 (採られれば [`note_bound`] が読む)
#[inline]
pub(crate) fn set_candidate_err(e: f64) {
    CAND.with(|c| c.set(e));
}

/// 直前の候補の誤差に、行から引き継いだ分を足す
#[inline]
pub(crate) fn add_candidate_err(e: f64) {
    CAND.with(|c| c.set(c.get() + e));
}

/// 連続列 `j` の境界 (`upper` なら上限) を、直前の候補の誤差 ([`set_candidate_err`]) つきの値 `v` に締めた
pub(crate) fn note_bound(j: usize, upper: bool, v: f64) {
    note_value(j, upper, v, CAND.with(|c| c.get()));
}

/// 連続列 `j` の境界を誤差 `err` の値 `v` にした。整数列は丸めて厳密になるので覚えない
pub(crate) fn note_value(j: usize, upper: bool, v: f64, err: f64) {
    if super::is_int_col(j) {
        return;
    }
    BOUND.with(|t| {
        let mut t = t.borrow_mut();
        if t.len() <= j {
            t.resize(j + 1, [(f64::NAN, 0.0); 2]);
        }
        t[j][upper as usize] = (v, err);
    });
}

/// 固定した列 `j` の値 `v` の誤差。覚えた境界の値と同じときだけ (元の境界や別の値で固定した列は 0)
pub(crate) fn fixed_err(j: usize, v: f64) -> f64 {
    BOUND.with(|t| t.borrow().get(j).map_or(0.0, |b| b.iter().filter(|e| e.0 == v).fold(0.0f64, |m, e| m.max(e.1.abs()))))
}

/// 行から締めた連続列の境界のうち、値の誤差が行の中で広がるものを、誤差の分だけ緩める (元の境界 `lo0`・`up0` は越えない)。緩めた列の数を返す。
/// 誤差が `PROPAGATE_EPS` 以下の境界は締めたままにするが ([`super::propagate`] の `relax_rounding`)、係数の大きい行が読むと LP の許容を越える:
/// 大きさ 1.8e5 の行から出した上限 3.25 が 3.9e-11 きつく、係数 4e4 の行が 1.6e-6 の破れと見て、LCG が正しい葉を「解なし」と学んだ
/// (lp_fuzz_wide の MIP の種 803812、analysis/fixederr_20270101)。緩めた値の誤差は 2 倍になる。`ENOMOTO_T_ROWERR_BOUND=0` で以前の動き
pub(crate) fn relax_bounds(rows: &[Vec<(usize, f64)>], lo: &mut [f64], up: &mut [f64], lo0: &[f64], up0: &[f64], is_int: &[bool]) -> usize {
    // 前処理の外で呼ばれ、整数列の印 (`INT_MASK`) はもうないので [`on`] は使えない。表は前処理の中でだけ埋まる
    if tunable!("ENOMOTO_T_ROWERR_BOUND", 1usize, usize) == 0 || BOUND.with(|t| t.borrow().is_empty()) {
        return 0;
    }
    let mut cmax = vec![0.0f64; lo.len()];
    for &(j, a) in rows.iter().flatten() {
        cmax[j] = cmax[j].max(a.abs());
    }
    // 列の単位の誤差が、その列を含む行 (行の誤差 `|a_ij| × 誤差`) の連続列を通ってほかの行を破る量の最大の倍率。`mip::rowerr_sides` の `spreads` と
    // 同じ見方で、1 つの行の中だけ見ると、比の大きい別の列を通る広がりを見落とす
    let mut gain = vec![0.0f64; lo.len()];
    for r in rows {
        let free = |j: usize| lo[j] < up[j] && !is_int[j];
        let g = r.iter().filter(|t| t.1 != 0.0 && free(t.0)).fold(0.0f64, |m, t| m.max(cmax[t.0] / t.1.abs()));
        for &(j, a) in r {
            gain[j] = gain[j].max(a.abs() * g);
        }
    }
    let mut k = 0;
    BOUND.with(|t| {
        for (j, b) in t.borrow_mut().iter_mut().enumerate().take(lo.len()) {
            if !(lo[j] < up[j]) {
                continue;
            }
            let mut moved = false;
            for (upper, e) in b.iter_mut().enumerate() {
                let v = if upper == 1 { &mut up[j] } else { &mut lo[j] };
                if e.0 != *v || !(e.1 * gain[j] > crate::params::slope_intercept_dual::ROW_INFEAS_TOL) {
                    continue;
                }
                let w = if upper == 1 { (*v + e.1).min(up0[j].max(*v)) } else { (*v - e.1).max(lo0[j].min(*v)) };
                if w != *v {
                    *v = w;
                    // 緩めた値は同じ誤差では二度緩めない (列がこの値で固定されたときのずれは [`fixed_err`] が 2 倍で見る)
                    *e = (w, -2.0 * e.1);
                    moved = true;
                }
            }
            k += moved as usize;
        }
    });
    k
}

/// 行の項のうち固定した列 (`lb == ub`) の値の誤差から来る右辺の誤差 `Σ|a_j| × 誤差`
fn fixed_terms_err(row: &[(usize, f64)], lb: &[f64], ub: &[f64]) -> f64 {
    if !fixed_on() || BOUND.with(|t| t.borrow().is_empty()) {
        return 0.0;
    }
    row.iter().filter(|t| lb[t.0] == ub[t.0]).map(|&(j, v)| v.abs() * fixed_err(j, lb[j])).sum()
}

/// MIP の求解の範囲。このスレッドで一番外のものの始めと終わりに表を空にする (後で解く別の問題に前の問題の行を残さない。
/// 手伝いのスレッドは [`Carried`] で親の表の写しを使う)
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

/// 今のスレッドの表の写し (空なら `None`)
pub(crate) fn snapshot() -> Option<HashMap<u64, f64>> {
    any().then(|| TAB.with(|t| t.borrow().clone()))
}

/// 手伝いのスレッドで、親の表の写し ([`snapshot`]) を使う範囲。中のサブ MIP の [`Scope`] に消されないよう深さを 1 にし、終わりに元へ戻す
/// (スレッドプールの使い回しや、待ちの間に別の求解の仕事を引き受けた時に混ざらない)
pub(crate) struct Carried(HashMap<u64, f64>, bool, usize, HashMap<u64, f64>, HashMap<u64, f64>);

impl Carried {
    pub(crate) fn enter(tab: Option<HashMap<u64, f64>>) -> Self {
        let any = tab.is_some();
        Carried(TAB.with(|t| t.replace(tab.unwrap_or_default())), ANY.with(|a| a.replace(any)), DEPTH.with(|d| d.replace(1)), SMALL.with(|t| t.take()), SINGLE.with(|t| t.take()))
    }
}

impl Drop for Carried {
    fn drop(&mut self) {
        TAB.with(|t| t.replace(std::mem::take(&mut self.0)));
        ANY.with(|a| a.set(self.1));
        DEPTH.with(|d| d.set(self.2));
        SMALL.with(|t| t.replace(std::mem::take(&mut self.3)));
        SINGLE.with(|t| t.replace(std::mem::take(&mut self.4)));
    }
}

/// 引く価値があるか (表が空なら偽。読む側はこれが偽なら従来どおり)
#[inline]
pub(crate) fn any() -> bool {
    ANY.with(|a| a.get())
}

/// 係数の並びの指紋 (項の順・全体の符号に依らない)
fn key(row: impl Iterator<Item = (usize, f64)> + Clone) -> u64 {
    let neg = row.clone().filter(|t| t.1 != 0.0).min_by_key(|t| t.0).is_some_and(|t| t.1 < 0.0);
    row.filter(|t| t.1 != 0.0).fold(0u64, |h, (j, v)| {
        let mut x = (j as u64).wrapping_mul(0x9E37_79B9_7F4A_7C15) ^ (if neg { -v } else { v }).to_bits();
        x = (x ^ (x >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        x = (x ^ (x >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        h.wrapping_add(x ^ (x >> 31))
    })
}

/// 行の誤差 (表になければ 0)
#[inline]
pub(crate) fn get(row: impl Iterator<Item = (usize, f64)> + Clone) -> f64 {
    if !any() {
        return 0.0;
    }
    let k = key(row);
    TAB.with(|t| t.borrow().get(&k).copied().unwrap_or(0.0))
}

/// 代入・畳み込みで元の行 (ピボット行) の誤差として伝える値。表の値に加えて、小さいので表に入れなかった誤差 (`SMALL`) も読む: その行だけを見る伝播には
/// 効かなくても、ピボットの比が大きい行へ代入すると `比 × 誤差` に広がる。fuzz_frac の種 8804 は、右辺が 2.2e6 から 121.5 に縮んだ行の誤差 1e-9 が
/// 比 7e4 の代入で 7e-5 になり、整数だけが残ったその行を LCG が「解なし」と閉じた (analysis/infeas_20261224 の 14 節)。
/// `ENOMOTO_T_ROWERR_SMALL=0` で以前の動き
fn from_err(row: impl Iterator<Item = (usize, f64)> + Clone) -> f64 {
    if SMALL.with(|t| t.borrow().is_empty()) {
        return get(row);
    }
    let k = key(row);
    let f = |t: &RefCell<HashMap<u64, f64>>| t.borrow().get(&k).copied().unwrap_or(0.0);
    TAB.with(f).max(SMALL.with(f))
}

/// `ENOMOTO_T_ROWERR_AMPL` (既定 1、0 で以前の動き): 小さいので表に入れなかった誤差があり、それを読むか。その行だけでは許容の内でも、
/// 係数の大きいほかの行が同じ連続列を読むと広がる: 右辺 1.6e5 から出た誤差 8e-10 の行 `x >= 0.875 + 4.6e-11` を、`1.9e6 x <= 1650548.01` の行が
/// 8.6e-5 の破れと見て、正しい枝を「解なし」とした (scripts/lp_fuzz_wide.py の MIP の種 3301421、analysis/widecoef_20261224 の 41 節)。
/// 引き継ぎは [`carry_small`]、読むのは `mip::rowerr_sides`
pub(crate) fn small_any() -> bool {
    SMALL.with(|t| !t.borrow().is_empty()) && tunable!("ENOMOTO_T_ROWERR_AMPL", 1usize, usize) != 0
}

/// 小さいので表に入れなかった行の誤差 (なければ 0)
pub(crate) fn small(row: &[(usize, f64)]) -> f64 {
    let k = key(row.iter().copied());
    SMALL.with(|t| t.borrow().get(&k).copied().unwrap_or(0.0))
}

/// 1 列だけになった等式の行 `coeff * x_j = b` の誤差 (なければ 0)。1 列の行は伝播の表に入れず、不等式なら呼び手が右辺を緩めるが、等式の右辺は緩められず、
/// 誤差は捨てていた。[`super::rowsingleton`] がその行の値で列を固定すると、桁落ちした分だけずれた値がほかの行へ移り、正しい解を切る
/// (lp_fuzz_wide の種 9030722 は 4.5 の列を 4.49999986 に、9040121 は 0.375 の列を 0.3749976 以下にした。analysis/widecoef_20261224 の 47 節)。
/// `ENOMOTO_T_ROWERR_SINGLE=0` で以前の動き (2026-12-27 から既定 1)
pub(crate) fn single(j: usize, coeff: f64) -> f64 {
    if SINGLE.with(|t| t.borrow().is_empty()) || tunable!("ENOMOTO_T_ROWERR_SINGLE", 1usize, usize) == 0 {
        return 0.0;
    }
    let k = key([(j, coeff)].into_iter());
    SINGLE.with(|t| t.borrow().get(&k).copied().unwrap_or(0.0))
}

/// 小さい誤差のある行を `new` に書き換えたとき、小さい誤差のまま引き継ぐ (表には入れない)
pub(crate) fn carry_small(new: &[(usize, f64)], err: f64) {
    if err > 0.0 && new.len() > 1 {
        let k = key(new.iter().copied());
        SMALL.with(|t| {
            let mut t = t.borrow_mut();
            let e = t.entry(k).or_insert(0.0);
            *e = e.max(err);
        });
    }
}

/// 行の誤差を表に入れる。境界の候補への効き `err / min|a_j|` が [`PROPAGATE_EPS`] 以下の行は入れない (`relax_rounding` の
/// 「見積もりが `PROPAGATE_EPS` 以下なら何もしない」と同じ決まり。ふつうの問題の 1e-13 ほどの桁落ちはここで落ちる)。
/// ただし、元の行から引き継いだ誤差があるとき (`known`) は小さくても捨てない: 係数の比が 1e5 の次の行がその境界を読むと、6.8e-10 のずれが
/// 1e-4 に広がる (scripts/lp_fuzz_wide.py の MIP の種 11653、analysis/widecoef_20261224 の 31 節)。`ENOMOTO_T_ROWERR_KEEP` のビット:
/// 1 で 1 列だけ残った行、2 で列が 2 つ以上残った行 (0 で以前の動き)
/// 1 列だけの行は、ふつうの境界の行と見分けがつかず、読むたびに緩むので入れず、呼び手が不等式の右辺に足すべき誤差を返す (ほかは 0)
#[must_use]
fn put(row: &[(usize, f64)], err: f64, known: bool) -> f64 {
    let small = row.iter().filter(|t| t.1 != 0.0).fold(f64::INFINITY, |m, t| m.min(t.1.abs()));
    let keep = known && err > 0.0 && tunable!("ENOMOTO_T_ROWERR_KEEP", 1usize, usize) & if row.len() == 1 { 1 } else { 2 } != 0;
    if row.is_empty() || !(keep || err > PROPAGATE_EPS * small) {
        if row.len() > 1 && err > 0.0 && tunable!("ENOMOTO_T_ROWERR_SMALL", 1usize, usize) != 0 {
            let k = key(row.iter().copied());
            SMALL.with(|t| {
                let mut t = t.borrow_mut();
                let e = t.entry(k).or_insert(0.0);
                *e = e.max(err);
            });
        }
        return 0.0;
    }
    count(if err > PROPAGATE_EPS * small { 0 } else { 11 });
    if row.len() == 1 {
        let k = key(row.iter().copied());
        SINGLE.with(|t| {
            let mut t = t.borrow_mut();
            let e = t.entry(k).or_insert(0.0);
            *e = e.max(err);
        });
        return err;
    }
    let k = key(row.iter().copied());
    TAB.with(|t| {
        let mut t = t.borrow_mut();
        let e = t.entry(k).or_insert(0.0);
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

/// 代入 `new = old - factor * pivot` (右辺も) の後に呼ぶ。桁落ちしていれば表に入れる。元の行・ピボット行の誤差は引き継ぐ。
/// 返り値は [`put`] と同じ
#[allow(clippy::too_many_arguments)]
pub(crate) fn note(old: &[(usize, f64)], old_rhs: f64, pivot: &[(usize, f64)], pivot_rhs: f64, factor: f64, new: &[(usize, f64)], new_rhs: f64, lb: &[f64], ub: &[f64]) -> f64 {
    Rewrite::new(old, old_rhs, new, new_rhs, lb, ub).note(pivot, pivot_rhs, factor)
}

/// 1 行を何本ものピボット行でまとめて書き換えたとき ([`super::doubleton`]) の [`note`]。`old`・`new` の全体を読む量 (丸めの尺度・表の値) は
/// ピボット行によらないので 1 回だけ計る (長い行に代入が何百本も入ると、毎回計ると行の長さ × 代入の数になる。neos-5157194-moruya で 40 秒。
/// analysis/prespeed_20261224)
pub(crate) struct Rewrite<'a> {
    old: &'a [(usize, f64)],
    new: &'a [(usize, f64)],
    lb: &'a [f64],
    ub: &'a [f64],
    scale_old: f64,
    scale_new: f64,
    /// `old` の誤差 ([`from_err`]) と、表の値があるか。表に書いたら `None` に戻す
    err_old: Option<(f64, bool)>,
}

impl<'a> Rewrite<'a> {
    pub(crate) fn new(old: &'a [(usize, f64)], old_rhs: f64, new: &'a [(usize, f64)], new_rhs: f64, lb: &'a [f64], ub: &'a [f64]) -> Self {
        Rewrite { old, new, lb, ub, scale_old: scale(old, old_rhs, lb, ub), scale_new: scale(new, new_rhs, lb, ub), err_old: None }
    }

    pub(crate) fn note(&mut self, pivot: &[(usize, f64)], pivot_rhs: f64, factor: f64) -> f64 {
        let old = self.old;
        let (err_old, known_old) = *self.err_old.get_or_insert_with(|| (from_err(old.iter().copied()), get(old.iter().copied()) > 0.0));
        // 照合 `ENOMOTO_LP_MEMLP_CHECK=1`: 使い回した値が、今の表から計り直した値と同じか
        if crate::simplex::slope_intercept_dual::memlp_check() {
            assert_eq!(err_old.to_bits(), from_err(old.iter().copied()).to_bits(), "ROWERR: 使い回した行の誤差が表と違う");
        }
        let from = err_old + factor.abs() * from_err(pivot.iter().copied());
        let op = f64::EPSILON * (self.scale_old + factor.abs() * scale(pivot, pivot_rhs, self.lb, self.ub));
        let err = from + op;
        // 今の大きさから見た見積もり (`relax_rounding` の 4 ε) で足りる行は入れない
        if err > 4.0 * f64::EPSILON * self.scale_new {
            self.err_old = None;
            put(self.new, err, known_old || get(pivot.iter().copied()) > 0.0)
        } else {
            0.0
        }
    }
}

/// 2 項の等式行 `pivot` (右辺 `rhs`) で列を消したとき ([`super::doubleton`])、その列の境界の項 (`係数 × 境界` = `side`) を右辺に移した不等式 `new` の誤差:
/// 等式行の誤差と、その引き算の丸め。返り値は [`put`] と同じ。等式行に誤差がなければ何もしない (丸めだけで緩めると、正しく解けていた
/// fuzz_smallcoef 種 887 が結論なしになった)。引き継がないと、誤差 0.037 の行から作った整数列の下限が 3 から 4 に丸まり、最適解を切った
/// (種 3749、analysis/widecoef_20261224 の 33 節)。1 列だけの列の消去 ([`super::colsingleton`]) では効く種がなく、入れていない。
/// `ENOMOTO_T_ROWERR_BOUNDROW=0` で以前の動き
pub(crate) fn bound_row(pivot: &[(usize, f64)], rhs: f64, side: f64, new: &[(usize, f64)]) -> f64 {
    if tunable!("ENOMOTO_T_ROWERR_BOUNDROW", 7usize, usize) & 1 == 0 || !on() {
        return 0.0;
    }
    let from = get(pivot.iter().copied());
    if from == 0.0 {
        return 0.0;
    }
    let err = from + f64::EPSILON * (rhs.abs() + side.abs());
    put(new, err, true)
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
        let k = key(new.iter().copied());
        SINGLE.with(|t| {
            let mut t = t.borrow_mut();
            let e = t.entry(k).or_insert(0.0);
            *e = e.max(op);
        });
    }
}

/// 前処理の途中の行 `row` の辺から論理的な結論 (衝突の組・含意・支配) を引く所が、辺をこれだけ緩めて読む誤差 (表が空なら 0)。結論は木へそのまま渡り、
/// 後で行を緩めても (`mip::relax_rowerr_rows`) 取り消せない: 右辺 1.6e10 から 6 に縮んだ行の誤差 1.9e-6 を許容 1e-9 で読み、
/// `11 x + 3 (1 - z) <= 14` の右辺を 13.999998 とみて「x と 1 - z は同時に 1 にならない」とし、最適解を切っていた (scripts/lp_fuzz_wide.py の
/// MIP の種 901383、analysis/widecoef_20261224 の 40 節)。`ENOMOTO_T_ROWERR_LOGIC=0` で以前の動き (書き換えでの引き継ぎ [`rewritten`] も)
pub(crate) fn logic(row: &[(usize, f64)]) -> f64 {
    if any() && tunable!("ENOMOTO_T_ROWERR_LOGIC", 1usize, usize) != 0 { get(row.iter().copied()) } else { 0.0 }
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
    if small_any() {
        let e = small(old);
        carry_small(new, if e > 0.0 { e + op } else { 0.0 });
    }
    // 誤差のない行でも、項の境界を移す引き算の丸めが残りの係数に対して効く大きさなら付ける: `-3.1e6 x0 + 0.017 x6 + 0.029 x14 = -9.7e6` から x0 を消すと、
    // x0 の上限の 1 目盛り (4e-16) の 3.1e6 倍で右辺が 1.2e-9 小さくなり、x6 = x14 = 1 の最適解を切った (lp_fuzz_wide の種 9048112、
    // analysis/widecoef_20261224 の 46 節)
    if op > 0.0 && on() && tunable!("ENOMOTO_T_ROWERR_BOUNDROW", 7usize, usize) & 4 != 0 { put(new, op, false) } else { 0.0 }
}

/// 誤差が `err` と分かっている行 `new` を表に入れる (MIP 側の疎化 `mip::sparsify_rows_highs`)。返り値は [`put`] と同じ
pub(crate) fn tag(new: &[(usize, f64)], err: f64) -> f64 {
    if err > 0.0 { put(new, err, true) } else { 0.0 }
}

/// 誤差のある行 `old` を `new` に書き換えたとき、誤差を引き継ぐ。返り値は [`put`] と同じ
pub(crate) fn carry(old: &[(usize, f64)], new: &[(usize, f64)]) -> f64 {
    let known = get(old.iter().copied()) > 0.0;
    put(new, from_err(old.iter().copied()), known)
}

/// 固定列の項を右辺へ移した行 (`old` → `new`、右辺 `new_rhs`) の誤差を引き継ぐ ([`carry`])。`ENOMOTO_T_ROWERR_FOLD` (既定 1、0 で以前の動き。analysis/widecoef_20261224 の 27 節) では、移した量の和 `moved`
/// (元の右辺も含む) から見た丸めも足し、[`note`] と同じく今の大きさから見た見積もりを越えるときに入れる (右辺 5e5 が 2.4 に縮んだ行を係数 9e-8 で割る
/// 代入で、整数列の上限を 1 つ誤って丸めていた。fuzz_smallcoef 種 1045)。返り値は [`put`] と同じ
pub(crate) fn folded(old: &[(usize, f64)], new: &[(usize, f64)], new_rhs: f64, moved: f64, lb: &[f64], ub: &[f64]) -> f64 {
    let values = fixed_terms_err(old, lb, ub);
    if moved == 0.0 && values == 0.0 || tunable!("ENOMOTO_T_ROWERR_FOLD", 1usize, usize) == 0 || !on() {
        return carry(old, new);
    }
    let known = get(old.iter().copied()) > 0.0;
    let err = from_err(old.iter().copied()) + f64::EPSILON * moved + values;
    if err > 4.0 * f64::EPSILON * scale(new, new_rhs, lb, ub) || known { put(new, err, known) } else { 0.0 }
}

/// 列の番号を付け替えた問題 (`mip::subcompact`) の行の表を作る。指紋は列の番号を含むので、元の番号の表のままでは引けない。
/// `errs[i]` は付け替えた後の行 `rows[i]` の誤差 (元の行の誤差と、右辺へ移した量の丸めの和)。[`note`] と同じく、今の大きさから見た見積もりで足りる行・
/// 境界への効きが小さい行は入れない。1 列だけの行は、不等式なら辺を誤差の分だけ緩める ([`carry`] の呼び手と同じ)。1 本も入らなければ `None`
pub(crate) fn renumbered(rows: &[Vec<(usize, f64)>], errs: &[f64], row_lo: &mut [f64], row_up: &mut [f64], lb: &[f64], ub: &[f64]) -> Option<HashMap<u64, f64>> {
    let mut tab: HashMap<u64, f64> = HashMap::default();
    for (i, (r, &err)) in rows.iter().zip(errs).enumerate() {
        if err == 0.0 {
            continue;
        }
        let side = |b: f64| if b.is_finite() { b.abs() } else { 0.0 };
        let small = r.iter().filter(|t| t.1 != 0.0).fold(f64::INFINITY, |m, t| m.min(t.1.abs()));
        if !(err > PROPAGATE_EPS * small) || err <= 4.0 * f64::EPSILON * scale(r, side(row_lo[i]).max(side(row_up[i])), lb, ub) {
            continue;
        }
        if r.len() > 1 {
            count(0);
            let e = tab.entry(key(r.iter().copied())).or_insert(0.0);
            *e = e.max(err);
        } else if row_lo[i] < row_up[i] {
            row_lo[i] -= err;
            row_up[i] += err;
        }
    }
    (!tab.is_empty()).then_some(tab)
}

/// 診断 `ENOMOTO_DEBUG_ROWERR`: 数えを 1 行出す
pub(crate) fn report(tag: &str) {
    if env_str!("ENOMOTO_DEBUG_ROWERR").is_some() {
        let v: Vec<u64> = STAT.iter().map(|a| a.load(std::sync::atomic::Ordering::Relaxed)).collect();
        eprintln!("ROWERR {tag}: tagged {} relaxed {} blocked {} skipped {} coef {} domain {} introw {} sparsify {} stalesb {} cured {} unowned {} kept {}", v[0], v[1], v[2], v[3], v[4], v[5], v[6], v[7], v[8], v[9], v[10], v[11]);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 桁落ちした行だけが表に入り、並べ替え・符号の反転でも引け、桁落ちのない代入は入らない
    #[test]
    fn only_cancelled_rows_are_tagged() {
        reset();
        let (lb, ub) = ([0.0; 3], [10.0; 3]);
        // 桁落ちなし
        let r = note(&[(0, 1.0), (1, 2.0)], 5.0, &[(1, 1.0), (2, 1.0)], 1.0, 2.0, &[(0, 1.0), (2, -2.0)], 3.0, &lb, &ub);
        assert!(r == 0.0 && !any());
        // 右辺 5e7 -> 30
        let new = [(0, 1.0), (2, -2.0)];
        let r = note(&[(0, 1.0), (1, 2.0)], 5e7 + 30.0, &[(1, 1.0), (2, 1.0)], 2.5e7, 2.0, &new, 30.0, &lb, &ub);
        let e = get(new.iter().copied());
        assert!(r == 0.0 && e >= 1e-8 && e < 1e-7, "{e}");
        // 1 列だけ残れば表に入れず、右辺に足す誤差を返す
        assert!(note(&[(0, 1.0), (1, 2.0)], 5e7 + 30.0, &[(1, 1.0)], 2.5e7, 2.0, &[(0, 1.0)], 30.0, &lb, &ub) >= 1e-8);
        assert_eq!(get([(0, 1.0)].into_iter()), 0.0);
        assert_eq!(get([(2, 2.0), (0, -1.0)].into_iter()), e);
        assert_eq!(get([(0, 1.0), (2, -2.5)].into_iter()), 0.0);
        reset();
        assert_eq!(get(new.iter().copied()), 0.0);
    }

    /// 表にある行が 1 列だけになったら、境界への効きが 1e-9 以下の誤差も返す。元の行に誤差がなければ以前どおり捨てる
    #[test]
    fn known_error_survives_in_a_singleton_row() {
        reset();
        let old = [(3, -8.0), (15, 8.0 / 3.0)];
        let _ = put(&old, 5.46e-7, false);
        let (lb, ub) = ([0.0; 16], [1e3; 16]);
        assert!(get(old.iter().copied()) > 0.0);
        TAB.with(|t| t.borrow_mut().values_mut().for_each(|e| *e = 5.46e-9));
        assert!(folded(&old, &old[..1], -4284.0, 4300.0, &lb, &ub) >= 5.46e-9);
        assert_eq!(folded(&[(3, -8.0), (15, 2.0)], &old[..1], -4284.0, 4300.0, &lb, &ub), 0.0);
        reset();
    }

    /// 1 列だけになった行の誤差は、伝播の表でなく別に覚える ([`single`]、向きの反転でも引ける)
    #[test]
    fn singleton_rows_remember_their_error() {
        reset();
        let (lb, ub) = ([0.0; 3], [10.0; 3]);
        let e = note(&[(0, 1.0), (1, 2.0)], 5e7 + 30.0, &[(1, 1.0)], 2.5e7, 2.0, &[(0, 1.0)], 30.0, &lb, &ub);
        assert!(e >= 1e-8 && single(0, 1.0) == e && single(0, -1.0) == e);
        assert!(single(0, 2.0) == 0.0 && single(1, 1.0) == 0.0 && !any());
        reset();
        assert_eq!(single(0, 1.0), 0.0);
    }

    /// 境界への効きが小さい誤差は表に入らず (伝播は読まない)、比の大きい代入でほかの行へ移ると表に入る
    #[test]
    fn small_errors_reach_the_next_row_through_a_steep_pivot() {
        reset();
        let (lb, ub) = ([0.0; 4], [20.0; 4]);
        // [`folded`] が誤差を数えるのは MIP の前処理の中だけ
        crate::presolve::INT_MASK.with(|m| *m.borrow_mut() = Some(std::rc::Rc::new(vec![true, false, true, true])));
        // 右辺 2.2e6 -> 121.5: 誤差 1e-9 は係数 11 の行の境界には効かない
        let piv = [(0, 11.5), (1, 11.0)];
        assert_eq!(folded(&[(0, 11.5), (1, 11.0), (2, 744063.25)], &piv, 121.5, 4.5e6, &lb, &ub), 0.0);
        assert!(!any() && from_err(piv.iter().copied()) > 9e-10);
        // 比 7e4 の代入
        let f = 764594.0 / 11.0;
        let new = [(0, -11.5 * f), (3, 23.5)];
        let _ = note(&[(1, 764594.0), (3, 23.5)], 7.6e6, &piv, 121.5, f, &new, 7.6e6 - 121.5 * f, &lb, &ub);
        assert!(get(new.iter().copied()) > 6e-5);
        crate::presolve::INT_MASK.with(|m| *m.borrow_mut() = None);
        reset();
        assert_eq!(from_err(piv.iter().copied()), 0.0);
    }

    /// 固定列を右辺へ移して桁落ちした行の誤差は、印を入れたときだけ表に入る (既定は前と同じ)
    #[test]
    fn folded_rows_are_not_tagged_by_default() {
        reset();
        let r = folded(&[(0, 1e-7), (1, 5661.0), (2, 1e-6)], &[(0, 1e-7), (2, 1e-6)], 2.37, 1e6, &[0.0; 3], &[1e6; 3]);
        assert!(r == 0.0 && !any());
    }

    /// 1 行を何本ものピボット行で書き換えるとき、[`Rewrite`] の使い回しが、代入ごとに全部計り直した式と、返り値も表も同じになる
    #[test]
    fn rewrite_matches_recomputing_for_every_pivot() {
        let mut s = 0x9e37_79b9_7f4a_7c15u64;
        let mut rnd = move |k: u64| {
            s ^= s << 13;
            s ^= s >> 7;
            s ^= s << 17;
            s % k
        };
        let mut tagged = 0;
        for _ in 0..500 {
            let n = 8;
            let ub: Vec<f64> = (0..n).map(|_| [1.0, 1e7, f64::INFINITY][rnd(3) as usize]).collect();
            let lb = vec![0.0; n];
            let mut row = |a: usize, b: usize| -> Vec<(usize, f64)> { (a..b).filter_map(|j| (rnd(4) > 0).then(|| (j, [1.0, -3.0, 0.1, 1e6][rnd(4) as usize]))).collect() };
            let (old, new) = (row(0, n), row(4, n));
            let pivots: Vec<Vec<(usize, f64)>> = (0..5).map(|_| row(0, n)).collect();
            let (old_rhs, new_rhs) = (1e9 + 30.0, 30.0);
            let run = |reuse: bool| {
                reset();
                // 元の行とピボット行の 1 本に、前からの誤差を持たせる
                let _ = (put(&old, 1e-3, false), put(&pivots[0], 1e-2, false));
                let mut rw = Rewrite::new(&old, old_rhs, &new, new_rhs, &lb, &ub);
                let r: Vec<u64> = pivots.iter().enumerate().map(|(k, p)| {
                    let f = 0.5 + k as f64;
                    let e = if reuse {
                        rw.note(p, 1e8, f)
                    } else {
                        let from = from_err(old.iter().copied()) + f.abs() * from_err(p.iter().copied());
                        let known = get(old.iter().copied()) > 0.0 || get(p.iter().copied()) > 0.0;
                        let err = from + f64::EPSILON * (scale(&old, old_rhs, &lb, &ub) + f.abs() * scale(p, 1e8, &lb, &ub));
                        if err > 4.0 * f64::EPSILON * scale(&new, new_rhs, &lb, &ub) { put(&new, err, known) } else { 0.0 }
                    };
                    e.to_bits()
                }).collect();
                let mut t: Vec<(u64, u64)> = TAB.with(|t| t.borrow().iter().map(|(&k, v)| (k, v.to_bits())).collect());
                t.sort_unstable();
                (r, t)
            };
            let (a, b) = (run(true), run(false));
            assert_eq!(a, b);
            tagged += (a.1.len() > 2) as usize;
        }
        reset();
        assert!(tagged > 50, "表に入った書き換えが {tagged} 回だけ");
    }
}
