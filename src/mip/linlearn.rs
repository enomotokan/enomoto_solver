//! `ENOMOTO_MIP_LINLEARN` (2026-12-08 から既定で `1cdrg`、`0`・`off` で切。もとは試作、docs/backlog.md の末尾「線形の制約で学ぶ衝突解析に c-MIR を援用する」の段 1、
//! analysis/linlearn_20261207): LCG の探索役が葉の LP から受け取った証明の行 (Farkas か双対証明。行の足し合わせなので大域的に正しい) を
//! c-MIR の丸めで強め、学んだ線形の制約として持ち、伝播に使う。
//!
//! - 値: `1` (または `o` を含まない値) で葉の証明の行から学ぶ。`o` を含めば、目的の行 `c x <= U` が破れた衝突からも同じく学ぶ。`0` で前の形。
//! - 強め方 ([`strengthen`]):
//!   1. 整数列は、今の点 (今の境界での最小活動量の点) に近い方の大域の境界で補い (`y = x - l` か `y = u - x`、`y >= 0`)、
//!      連続列も近い方の境界で補って、係数が正なら外し (緩め)、負なら連続の余り `S >= 0` にまとめる。
//!   2. 2 の冪 `σ` を掛けて整数の列の係数を切り下げ (y >= 0 なので正しい)、右辺は丸め誤差の見積もりを足して切り上げる。
//!      `σ` は整数の列の係数の最大が 2^26 (倍精度の仮数の半分) 前後になる 2 の冪 (掛けても誤差が出ない)。
//!   3. 整数の形の MIR (Exact の `applyMIR` と同じ形): 割る数 `δ` と `B = q δ + r` (`0 < r < δ`) で、
//!      係数 `⌊C/δ⌋ (δ - r) + max(0, (C mod δ) - r)`、右辺 `q (δ - r)`、`S` の係数はそのまま (1)。整数だけで計算する (i128)。
//!   4. `δ` の候補は整数の列の係数の絶対値 (違うもの全部)。今の点で破れたまま、破れの幅 (係数の最大で割る) が最も大きいものを採る。
//!      どの `δ` でも破れなければ作らない (呼び出し側は前と同じ節の道に戻る)。値の閾値は置かない。
//!   5. 補いを戻して元の列の行 `Σ a x <= b` にする。整数の列の係数は整数。連続列がなければ係数の最大公約数で割って右辺を切り下げる。
//! - 溜め ([`LinPool`]): 上限は LCG の節の溜めと同じ本数。埋まったら節の溜めの `reduce_rank` と同じ順位
//!   ((使われた数 + 1) / LBD) の悪い半分を捨てる。
//! - 段 2 (値に `c` を含む、[`analyze_in`]): LCG の衝突を、節の解析と並べて線形の制約のままでも解析する (RoundingSat・Exact の
//!   cutting planes 型。理由の行を弱めて倍率を掛けて足し、足した後は c-MIR で丸める。余裕が負でなくなれば節に戻す)。1 回の衝突で
//!   節と線形の制約の両方を作り、線形の制約を溜めに入れるかは成果 (使われた数 / 手間) で決める ([`LinPool::offer`])。
//!   観察用に `a` (成果によらず入れる)、`n` (足した後の c-MIR をしない) を足せる。
//! - 段 3 (値に `c` と `d` を含む): 段 2 の理由の行の丸めを RoundingSat の割り算の丸めにする ([`div_round`])。理由の行のうち、偽でない
//!   (その時点で大域の境界のまま) 項で消す列の係数で割り切れないものを弱めて外し、消す列の係数で割って切り上げてから足す。
//!   足した後の c-MIR はしない (`d` は `n` を含む)。足した後は飽和 (係数を右辺の不足分で頭打ち) をかける。`e` も含めば、足した後の
//!   C も、破れている項の係数の最小で割り算の丸めをかける (破れたままのときだけ採る)。
//! - 段 4 (値に `r` も含む): 学んだ行が個数の形 (0-1 の列だけ、係数が同じ、≥ の形の k が 2 以上) なら、同じ衝突の節と二重に持たず、
//!   どちらか一方を溜めに入れる。選びは成果 (個数の形の行の、矛盾と締めの数 / その行に使った手間) と節の成果 (節の溜めの矛盾と締めの数 /
//!   節の手間) の比べ (しきい値なし)。節は溜めに入れなくても、後戻りの段と課す文字を決めるのに使う。
//! - 段 5 (値に `g` も含む): 線形の成果が節の成果に及ばない間は線形の解析を間引く。節の解析の時間に成果の比を掛けた分だけを
//!   線形の解析に回す (使った時間は引く)。断られ続ければ間隔が伸び、行が使われれば戻る (しきい値なし)。
//! - 診断 `ENOMOTO_MIP_LINLEARN_CHECK` (デバッグ解 `ENOMOTO_MIP_DEBUG_SOL` があるとき): 学んだ行を、元の証明の行を満たすデバッグ解が
//!   破らないか確かめ、破れば表示して数える。

use super::conflict_pool::Lit;
use super::domain::{cut_reason_id, ConflictSrc, ConflictStart, Domain, FEASTOL, OBJ_REASON};
use super::problem::MipProblem;
use std::sync::atomic::{AtomicU64, Ordering};

/// 切り替えの値。既定は `1cdrg` (2026-12-08、親の依頼・利用者の承認。analysis/linlearn_20261207 の 22 節)。`0`・`off` で前の形 (切)
fn mode() -> Option<&'static str> {
    env_def!("ENOMOTO_MIP_LINLEARN", "1cdrg")
}

/// 切り替えが立っているか
pub(crate) fn on() -> bool {
    mode().is_some()
}

/// 目的の行の衝突からも学ぶか (`o`)
pub(crate) fn obj_on() -> bool {
    on() && mode().is_some_and(|v| v.contains('o'))
}

fn check_on() -> bool {
    env_str!("ENOMOTO_MIP_LINLEARN_CHECK").is_some()
}

/// 診断用のデバッグ解 (縮約後の空間。`mod.rs` の `ENOMOTO_MIP_DEBUG_SOL` を読む所で置く)。LCG はほかのスレッドで回るので、
/// スレッドごとの `DEBUG_SOL` ではなくここに写す
static CHECK_SOL: std::sync::Mutex<Option<Vec<f64>>> = std::sync::Mutex::new(None);
/// 診断の数え: [確かめた行, デバッグ解が元の行を満たし学んだ行を破った数]
static CHECK_STATS: [AtomicU64; 2] = [AtomicU64::new(0), AtomicU64::new(0)];

/// 試作 `ENOMOTO_MIP_RCROW` の検算 (`ENOMOTO_MIP_LINLEARN_CHECK` と同じ形): 外から足す行 `Σ coefs x ≤ rhs` を、目的値 (定数項なし) が
/// 打ち切り値 `u` 以下のデバッグ解が破らないか確かめる。破れば表示して数える。呼び手 ([`super::solver`] の `rc_row_build`) は、
/// 元の行 (c x ≥ d x + Σ y b) をデバッグ解が満たすときだけ、u = デバッグ解の目的値で呼ぶ (それより緩い打ち切り値でも破らない)
pub(crate) fn check_ext(p: &MipProblem, coefs: &[(usize, f64)], rhs: f64, u: f64) {
    if !check_on() {
        return;
    }
    let g = CHECK_SOL.lock().unwrap();
    let Some(x) = g.as_ref() else { return };
    if x.len() != p.n {
        return;
    }
    let z = p.objective(x) - p.offset;
    if z > u {
        return;
    }
    let a: f64 = coefs.iter().map(|&(j, c)| c * x[j]).sum();
    CHECK_STATS[0].fetch_add(1, Ordering::Relaxed);
    if a > rhs + 1e-6 * (1.0 + rhs.abs()) {
        CHECK_STATS[1].fetch_add(1, Ordering::Relaxed);
        eprintln!("LINLEARN_CHECK: reduced-cost row cuts off the debug solution (objective {z:.10e} <= limit {u:.10e}): {a:.10e} > {rhs:.10e}, len {}", coefs.len());
    }
}

/// 検算に使うデバッグ解の写し (なければ `None`)
pub(crate) fn check_sol() -> Option<Vec<f64>> {
    if !check_on() {
        return None;
    }
    CHECK_SOL.lock().unwrap().clone()
}

/// 検算の数え [確かめた行, 破った数]
pub(crate) fn check_stats() -> (u64, u64) {
    (CHECK_STATS[0].load(Ordering::Relaxed), CHECK_STATS[1].load(Ordering::Relaxed))
}

/// 診断用のデバッグ解を置く
pub(crate) fn set_check_sol(x: &[f64]) {
    if (on() || super::rcrow::on()) && check_on() {
        *CHECK_SOL.lock().unwrap() = Some(x.to_vec());
    }
}

/// 診断: 行・列を並べ直した問題 (`ENOMOTO_MIP_REORDER`) の列の対応 (新しい列 q は元の列 `cp[q]`)
static DEBUG_PERM: std::sync::Mutex<Option<Vec<usize>>> = std::sync::Mutex::new(None);

pub(crate) fn set_debug_perm(cp: Option<Vec<usize>>) {
    if env_str!("ENOMOTO_MIP_DEBUG_SOL").is_some() {
        *DEBUG_PERM.lock().unwrap() = cp;
    }
}

/// デバッグ解 (元の列の並び) を、解いている問題の列の並びにする
pub(crate) fn debug_perm(x: Vec<f64>) -> Vec<f64> {
    match DEBUG_PERM.lock().unwrap().as_ref().filter(|cp| cp.len() == x.len()) {
        Some(cp) => cp.iter().map(|&j| x[j]).collect(),
        None => x,
    }
}

/// 診断用のデバッグ解を `ENOMOTO_MIP_DEBUG_SOL` のファイルから読んで置く (前処理なしの求解の始めに呼ぶ。列の数が `p` と同じときだけ)
pub(crate) fn set_check_sol_file(p: &MipProblem) {
    if !((on() || super::rcrow::on()) && check_on()) {
        return;
    }
    let Some(f) = env_str!("ENOMOTO_MIP_DEBUG_SOL") else { return };
    let Ok(t) = std::fs::read_to_string(f) else { return };
    let x: Vec<f64> = debug_perm(t.lines().filter_map(|l| l.trim().parse().ok()).collect());
    if x.len() == p.n {
        eprintln!("LINLEARN_CHECK: debug solution set (n {}, objective {}, feasible {})", p.n, p.objective(&x), p.is_feasible(&x, 1e-6));
        *CHECK_SOL.lock().unwrap() = Some(x);
    } else {
        *CHECK_SOL.lock().unwrap() = None;
    }
}

/// 倍精度の和の丸め誤差の上限 (項の絶対値の和 × (項の数 + 1) × 機械イプシロン)
fn sum_err(abs_sum: f64, k: usize) -> f64 {
    abs_sum * (k as f64 + 2.0) * f64::EPSILON
}

/// i128 を、値以上の倍精度に直す
fn up_f64(v: i128) -> f64 {
    let f = v as f64;
    if (f as i128) < v {
        f.next_up()
    } else {
        f
    }
}

/// 整数の列の補い
#[derive(Clone, Copy)]
enum Side {
    /// `y = x - l`
    Lo(i128),
    /// `y = u - x`
    Up(i128),
}

thread_local! {
    /// LCG の探索の期限 ([`DeadlineScope`] で置く)。c-MIR ([`mir`]) と線形の解析 ([`LinPool::analyze`]) は、1 回が行の長さの 2 乗の手間になりうる
    /// (roi5alpha10n8 の目的の行の c-MIR が 1 回で 10 秒を越え、求解の期限をまたいだ。analysis/deadline_20261213)。期限を過ぎたら
    /// 強めずに (学ばずに) 戻る。期限の前の道筋は変わらない
    static LIN_DL: std::cell::Cell<Option<std::time::Instant>> = const { std::cell::Cell::new(None) };
    /// LCG の探索の止めの合図 (`Params::stop` の番地、0 はなし。[`DeadlineScope`] で置き、置いた範囲の中でだけ読む)。期限と同じ間隔で見る。
    /// PRECHAIN のスレッドの LCG は止めの合図で終わるが、解析の中では見ていなかったので、0.3.9 で本体が `Chain::stop_join` で待ち続けた
    /// (fuzz_enum の 10035 を並べ替えた種 160 の 4T。analysis/hang10035)
    static LIN_STOP: std::cell::Cell<usize> = const { std::cell::Cell::new(0) };
}

/// [`LIN_DL`]・[`LIN_STOP`] を置き、抜けるときに前の値に戻す
pub(crate) struct DeadlineScope(Option<std::time::Instant>, usize);

impl DeadlineScope {
    pub(crate) fn new(dl: Option<std::time::Instant>, stop: Option<&std::sync::atomic::AtomicBool>) -> Self {
        let sp = stop.map_or(0, |f| f as *const std::sync::atomic::AtomicBool as usize);
        DeadlineScope(LIN_DL.with(|c| c.replace(dl)), LIN_STOP.with(|c| c.replace(sp)))
    }
}

impl Drop for DeadlineScope {
    fn drop(&mut self) {
        LIN_DL.with(|c| c.set(self.0));
        LIN_STOP.with(|c| c.set(self.1));
    }
}

/// 期限を手間で間引いて見る: 足した手間が `DL_CHUNK` を越えるたびに時刻を 1 回読む (時刻の読みは手間 400 万に 1 回まで)
const DL_CHUNK: u64 = 1 << 22;

/// `ENOMOTO_MIP_LINMIR_TICK` (既定は入、`0`・`off` で前の形。analysis/deadline_20261213 の 5 節、HEAD5 の依頼): c-MIR ([`mir`]) の δ のループと
/// 線形の解析 ([`LinPool::analyze`] の `run2`) の遡りの手間 ([`DlCheck::past`] に渡す数: δ 1 つにつき整数の列の数、1 歩につき今の行の非零の数) を、
/// LCG の数の `lin` ([`crate::ticks::lcg_count`] の 12、索引と理由の行の長さと同じ種類・同じ重み) に足す。LCG の間 ([`crate::ticks::lcg_extra`]) は
/// 手間の時計 ([`crate::ticks::total`]) に入り、LCG の腕の切れ (手間の予算) がこの仕事でも減る (数えないと roi5alpha10n8 で切れ 4.58e9 が 126 秒回った)
pub(crate) fn linmir_tick() -> bool {
    env_def!("ENOMOTO_MIP_LINMIR_TICK", "1").is_some()
}

/// 期限を見る数え ([`LIN_DL`] も [`LIN_STOP`] もなければ何も見ない)。[`linmir_tick`] なら手間も数える
struct DlCheck {
    dl: Option<std::time::Instant>,
    stop: usize,
    tick: bool,
    work: u64,
    next: u64,
}

impl DlCheck {
    fn new() -> Self {
        DlCheck { dl: LIN_DL.with(|c| c.get()), stop: LIN_STOP.with(|c| c.get()), tick: linmir_tick(), work: 0, next: DL_CHUNK }
    }

    /// 手間 `w` を足し、期限を過ぎたか止めの合図が立っていれば true
    fn past(&mut self, w: u64) -> bool {
        if self.tick {
            crate::ticks::lcg_count(12, w);
        }
        if self.dl.is_none() && self.stop == 0 {
            return false;
        }
        self.work = self.work.saturating_add(w.max(1));
        if self.work < self.next {
            return false;
        }
        self.next = self.work.saturating_add(DL_CHUNK);
        // SAFETY: `stop` は [`DeadlineScope`] が置いた `Params::stop` の番地で、その範囲 (探索の呼び出しの中) でだけ読む
        let stopped = self.stop != 0 && unsafe { &*(self.stop as *const std::sync::atomic::AtomicBool) }.load(std::sync::atomic::Ordering::Relaxed);
        stopped || self.dl.is_some_and(|dl| std::time::Instant::now() >= dl)
    }
}

/// 行 `Σ coefs x <= rhs` (大域的に正しい) を c-MIR で強める。`lo`・`up` は今の境界 (破れを測る点を決める)。
/// 返すのは (学んだ行の係数, 右辺, 破れの幅 (係数の最大で割ったもの))。今の境界で破れたままの `δ` がなければ None
pub(crate) fn strengthen(p: &MipProblem, coefs: &[(usize, f64)], rhs: f64, lo: &[f64], up: &[f64]) -> Option<(Vec<(usize, f64)>, f64, f64)> {
    mir(p, coefs, rhs, &|j| (p.col_lo[j], p.col_up[j]), &|j| (lo[j], up[j]), None)
}

/// [`strengthen`] の本体。`gb` は列の大域の境界 (補いに使う。正しい境界なら何でもよい)、`cur` は今の境界 (破れを測る点を決める)。
/// `fixed` が `Some(col)` なら (段 2 の理由の行の丸め)、`δ` を列 `col` の (σ を掛けて切り下げた) 係数の絶対値に決め、破れは求めない
/// (列 `col` は係数の向きの側の境界で補う: 係数が正なら下の補い)
pub(crate) fn mir(
    p: &MipProblem,
    coefs: &[(usize, f64)],
    rhs: f64,
    gb: &dyn Fn(usize) -> (f64, f64),
    cur: &dyn Fn(usize) -> (f64, f64),
    fixed: Option<usize>,
) -> Option<(Vec<(usize, f64)>, f64, f64)> {
    if !rhs.is_finite() {
        return None;
    }
    // 整数の列の係数の最大から σ (2 の冪) を決める
    let amax = coefs.iter().filter(|&&(j, _)| p.is_int[j]).fold(0.0f64, |m, &(_, a)| m.max(a.abs()));
    if !(amax > 0.0 && amax.is_finite()) {
        return None;
    }
    let e = 26 - (amax.log2().ceil() as i32);
    if !(-900..=900).contains(&e) {
        return None;
    }
    let sigma = 2.0f64.powi(e);
    // 整数の列: (列, 補い, 切り下げた係数 C, 今の点 y*)
    let mut ints: Vec<(usize, Side, i128, i128)> = Vec::new();
    // 連続の余り S の項: (列, 補った変数の係数 h (< 0)、下の補いか, 境界)、と今の点での S* (= Σ |h| z*)
    let mut conts: Vec<(usize, f64, bool, f64)> = Vec::new();
    let mut s_star = 0.0f64;
    // 右辺 σ b - Σ (補いで移す定数) とその誤差
    let mut bsum = sigma * rhs;
    let mut babs = bsum.abs();
    let mut nterm = 1usize;
    for &(j, a) in coefs {
        if a == 0.0 {
            continue;
        }
        let (gl, gu) = gb(j);
        let (cl, cu) = cur(j);
        let xs = if a > 0.0 { cl } else { cu };
        if !xs.is_finite() {
            return None;
        }
        let sa = sigma * a;
        if p.is_int[j] {
            let (gl, gu) = (gl.ceil(), gu.floor());
            let use_lo = if fixed == Some(j) { a > 0.0 } else if gl.is_finite() && gu.is_finite() { xs - gl <= gu - xs } else { gl.is_finite() };
            let (bnd, c) = if use_lo { (gl, sa) } else { (gu, -sa) };
            if !bnd.is_finite() || bnd.abs() > 1e15 {
                return None;
            }
            let t = sa * bnd;
            bsum -= t;
            babs += t.abs();
            nterm += 1;
            let cf = c.floor();
            let ys = if use_lo { xs - gl } else { gu - xs };
            if !(cf.abs() < 1e30 && (0.0..1e15).contains(&ys)) {
                return None;
            }
            let side = if use_lo { Side::Lo(gl as i128) } else { Side::Up(gu as i128) };
            if cf != 0.0 {
                ints.push((j, side, cf as i128, ys.round() as i128));
            }
        } else {
            // 近い方の境界 (同じなら係数が正になる方 = 外せる方)
            let dl = xs - gl;
            let du = gu - xs;
            let use_lo = if gl.is_finite() && gu.is_finite() { if dl == du { a > 0.0 } else { dl < du } } else { gl.is_finite() };
            let bnd = if use_lo { gl } else { gu };
            if !bnd.is_finite() {
                return None;
            }
            let t = sa * bnd;
            bsum -= t;
            babs += t.abs();
            nterm += 1;
            // 補った変数 z の係数 h
            let h = if use_lo { sa } else { -sa };
            if h < 0.0 {
                let zs = if use_lo { xs - gl } else { gu - xs };
                s_star += -h * zs;
                conts.push((j, h, use_lo, bnd));
            }
        }
    }
    if ints.is_empty() || !bsum.is_finite() {
        return None;
    }
    let bmax = bsum + sum_err(babs, nterm);
    if bmax.abs() > 1e30 {
        return None;
    }
    let b = bmax.ceil() as i128;
    // 今の点 (S* は丸めの分だけ大きめに見る: 破れを小さめに見て安全側)
    let s_hi = s_star + sum_err(s_star, conts.len());
    let fdiv = |x: i128, d: i128| -> i128 { x.div_euclid(d) };
    // δ の候補
    let mut deltas: Vec<i128> = ints.iter().map(|t| t.2.abs()).filter(|&v| v > 0).collect();
    deltas.sort_unstable();
    deltas.dedup();
    let hmax = conts.iter().fold(0.0f64, |m, t| m.max(-t.1));
    let mut best: Option<(f64, i128)> = None;
    if let Some(col) = fixed {
        // 理由の行の丸め: δ は列 `col` の係数 (破れは求めない)
        let c = ints.iter().find(|t| t.0 == col)?.2;
        if c <= 0 {
            return None;
        }
        best = Some((0.0, c));
        deltas.clear();
    }
    let mut chk = DlCheck::new();
    for &dl in &deltas {
        // 1 つの δ の手間は整数の列の数
        if chk.past(ints.len() as u64) {
            return None;
        }
        let q = fdiv(b, dl);
        let r = b - q * dl;
        if r == 0 {
            continue;
        }
        let w = dl - r;
        let mut lhs: i128 = 0;
        let mut mmax: i128 = 0;
        for &(_, _, c, ys) in &ints {
            let m = fdiv(c, dl) * w + (c.rem_euclid(dl) - r).max(0);
            lhs += m * ys;
            mmax = mmax.max(m.abs());
        }
        let v_int = lhs - q * w;
        let v = v_int as f64 - s_hi;
        if !(v > 0.0) {
            continue;
        }
        let norm = (mmax as f64).max(hmax);
        if !(norm > 0.0) {
            continue;
        }
        let vn = v / norm;
        if best.is_none_or(|(bv, _)| vn > bv) {
            best = Some((vn, dl));
        }
    }
    let (vn, dl) = best?;
    // 選んだ δ で作り、補いを戻す (`fixed` で割り切れるとき (r = 0) は w = δ で、行は切り下げたまま)
    let q = fdiv(b, dl);
    let r = b - q * dl;
    let w = dl - r;
    let mut rr: i128 = q * w;
    let mut out: Vec<(usize, f64)> = Vec::new();
    let mut im: Vec<(usize, i128)> = Vec::new();
    for &(j, side, c, _) in &ints {
        let m = fdiv(c, dl) * w + (c.rem_euclid(dl) - r).max(0);
        if m == 0 {
            continue;
        }
        match side {
            Side::Lo(l) => {
                // m (x - l)
                im.push((j, m));
                rr += m * l;
            }
            Side::Up(u) => {
                // m (u - x)
                im.push((j, -m));
                rr -= m * u;
            }
        }
    }
    if im.iter().any(|&(_, m)| m.abs() > (1i128 << 53)) {
        return None;
    }
    let rhs_out = if conts.is_empty() {
        // 整数だけ: 最大公約数で割って右辺を切り下げる
        let g = im.iter().fold(0i128, |g, &(_, m)| gcd(g, m.abs()));
        let g = g.max(1);
        let rq = rr.div_euclid(g);
        for &(j, m) in &im {
            out.push((j, (m / g) as f64));
        }
        if rq.abs() > (1i128 << 100) {
            return None;
        }
        up_f64(rq)
    } else {
        for &(j, m) in &im {
            out.push((j, m as f64));
        }
        // 連続の項 h z を戻す: 下の補い z = x - l なら h x、右辺 + h l。上の補い z = u - x なら -h x、右辺 - h u
        let mut cs = 0.0f64;
        let mut cabs = 0.0f64;
        for &(j, h, use_lo, bnd) in &conts {
            let t = if use_lo { h * bnd } else { -h * bnd };
            cs += t;
            cabs += t.abs();
            out.push((j, if use_lo { h } else { -h }));
        }
        let rf = up_f64(rr) + cs;
        let err = sum_err(rf.abs() + cabs, conts.len() + 1);
        (rf + err).next_up()
    };
    if !rhs_out.is_finite() {
        return None;
    }
    Some((out, rhs_out, vn))
}

fn gcd(a: i128, b: i128) -> i128 {
    let (mut a, mut b) = (a, b);
    while b != 0 {
        let t = a % b;
        a = b;
        b = t;
    }
    a
}

/// 学んだ線形の行
struct Row {
    /// 理由の表 ([`super::lcg`]) と共有する (入れた後は変えない)
    coefs: std::sync::Arc<[(usize, f64)]>,
    rhs: f64,
    lbd: u32,
    uses: u32,
    age: u64,
    used_ever: bool,
    /// 個数の形か (段 4 の成果の数えを分ける)
    card: bool,
    /// 試作 `ENOMOTO_MIP_RCROW` ([`super::rcrow`]): 外から足した行の右辺の式 (σ, base, 右辺を切り下げてよいか)。右辺は σ U − base
    ext: Option<(f64, f64, bool)>,
    /// 打ち切り値 (目的の上界) に頼って学んだかもしれない行 (入れたときの [`LinPool::dep_mode`]。外の行も立てる)。
    /// 試作 `ENOMOTO_MIP_LINPRE` ([`super::linpre`]) は、立っていない行だけを前処理に返す
    dep: bool,
    /// 診断 [`super::leafrow`]: 葉の LP の証明から学んだ行
    leaf: bool,
    /// 試作 `ENOMOTO_MIP_LEAFROW` ([`LinPool::add_leaf`]): この行を調べた手間 (読んだ項の数) と、出した矛盾・締めの数、捨てた印
    work: u64,
    gain: u64,
    dead: bool,
}

/// 学んだ線形の行の溜め (LCG の探索役が持つ)
pub(crate) struct LinPool {
    rows: Vec<Row>,
    /// 列 → その列を含む行 (番号 × 2 + 係数が負なら 1)
    cols: super::listmap::ListMap,
    /// `cols` の並びの番号ごとの、同じ順の係数 (行の活動量を差分で直すため。[`super::lcg`] の `RowSeen`)
    cols_a: Vec<Vec<f64>>,
    cap: usize,
    keys: crate::fixhash::HashSet<u64>,
    clock: u64,
    /// 次の伝播で全部の行を調べる (整理で番号が変わったとき)
    pub all: bool,
    /// 次の伝播で調べる新しい行
    pub fresh: Vec<u32>,
    /// 数え: [葉の証明 (と目的の行) を試した, 学んだ, δ がなく節の道に戻った, 学んだ行を解析の始点にした,
    ///        学んだ行の矛盾 (伝播で), 学んだ行の締め (境界の数), 一度でも使われた行, 捨てた行, 重なりで捨てた, 試したうち目的の行から,
    ///        伝播で調べた行の延べ数, 調べたうち何もしなかった (締めなし・無限の項が 2 つ以上),
    ///        そのうち無限の項が 2 つ以上]
    pub st: [u64; 13],
    /// 段 2 の数え ([`s2`] の番号)
    pub s2: [u64; s2::N],
    /// 時間 (マイクロ秒): [線形の解析, 線形の行の伝播, 節の溜めの伝播, 節の解析] (段 2 の成果の比べに使う)
    pub us: [u64; 4],
    /// 段 4: 個数の形の行の [伝播で調べた数, そのうち何かした数, 矛盾と締めの境界の数]
    pub cs: [u64; 3],
    ws: Work,
    /// 試作 `ENOMOTO_MIP_RCROW`: 外から足した行の数え [足した, 重なりで捨てた, 矛盾, 締め (境界の数), 締め直し, 生きている]
    pub ext_st: [u64; 6],
    /// 外から足した行が溜めにある (伝播を回す)
    pub has_ext: bool,
    /// 段 5 (`g`): 線形の解析に使ってよい時間の残り (マイクロ秒、負なら飛ばす)
    credit: f64,
    /// 試作 `u`: 門に来た衝突の数 (探索の項の N)
    gate_n: u64,
    /// これから入れる行を打ち切り値に頼るものとして印を付ける (前処理の LCG が、打ち切り値で探す間と、溜めの節が打ち切り値に頼る間に立てる)。
    /// 印のない行は、元の行と列の境界・整数性だけから導いた行 (実行可能性だけの推論)
    pub(crate) dep_mode: bool,
    /// 診断 [`super::leafrow`]: これから学ぶ行は葉の LP の証明からのもの、その行の [溜めに入れた, 矛盾, 締め (境界の数)]
    pub(crate) leaf_mode: bool,
    pub(crate) leaf_st: [u64; 3],
    /// 試作 `ENOMOTO_MIP_LEAFROW`: 係数の指紋 → 行の番号
    leaf_keys: crate::fixhash::HashMap<u64, u32>,
}

/// 葉の行の指紋 (係数だけ。右辺は締まった方を残すので見ない。目的の行と Farkas の行は分ける)
fn leaf_key(c: &[(usize, f64)], obj: bool) -> u64 {
    use std::hash::{Hash, Hasher};
    let mut hs = std::collections::hash_map::DefaultHasher::new();
    obj.hash(&mut hs);
    for &(j, a) in c {
        (j, a.to_bits()).hash(&mut hs);
    }
    hs.finish()
}

impl Default for LinPool {
    fn default() -> Self {
        LinPool { rows: Vec::new(), cols: Default::default(), cols_a: Vec::new(), cap: 0, keys: Default::default(), clock: 0, all: false, fresh: Vec::new(), st: [0; 13], s2: [0; s2::N], us: [0; 4], cs: [0; 3], ws: Work::default(), ext_st: [0; 6], has_ext: false, credit: 0.0, gate_n: 0, dep_mode: false, leaf_mode: false, leaf_st: [0; 3], leaf_keys: Default::default() }
    }
}

impl Drop for LinPool {
    fn drop(&mut self) {
        if lc_diag() {
            LC_SUM.with(|m| {
                let m = m.borrow();
                eprintln!(
                    "LINCLOCK: {:?} {}",
                    std::thread::current().id(),
                    m.iter().enumerate().map(|(s, (ns, c))| format!("{s}:{ns}:{}:{}", c[0], c[1])).collect::<Vec<_>>().join(" ")
                );
            });
        }
        if self.ext_st[0] > 0 {
            let e = &self.ext_st;
            let live = self.rows.iter().filter(|w| w.ext.is_some()).count();
            let (ck, bad) = check_stats();
            diag_log!("LINLEARN_EXT: added {} dup {} conflicts {} tightened {} retargets {} live {live} checked {ck} bad {bad}", e[0], e[1], e[2], e[3], e[4]);
        }
        // 既定で入った後は、数えの行は環境変数を明示したとき (と LINLEARN_CHECK のとき) だけ出す (既定の実行の標準エラーを汚さない)
        if (env_str!("ENOMOTO_MIP_LINLEARN").is_some() || check_on()) && (self.st[0] > 0 || self.s2[s2::CALLS] > 0) {
            let s = &self.st;
            eprintln!(
                "LINLEARN: tried {} (obj {}) learned {} fallback {} start {} conflicts {} tightened {} used_rows {} removed {} dup {} live {} checks {} idle {} (skip {})",
                s[0], s[9], s[1], s[2], s[3], s[4], s[5], s[6], s[7], s[8], self.rows.len(), s[10], s[11], s[12]
            );
            if self.s2[s2::CALLS] > 0 {
                let t = &self.s2;
                eprintln!(
                    "LINLEARN2: calls {} out {} no_start {} plain {} rounded {} cmir {} fail_slack {} uip {} assert {} noassert {} len {} root {} kept {} nostep {} drop {} out_len {} clause_len {} shorter {} added {} declined {} clause_like {} card {} card_k {} general {} div {} sat {} cdiv {} replaced {} card_decl {} card_chk {} card_did {} card_prod {} skip {} us_lin {} us_linprop {} us_clprop {} us_clanal {}",
                    t[s2::CALLS], t[s2::OUT], t[s2::NO_START], t[s2::PLAIN], t[s2::ROUNDED], t[s2::CMIR], t[s2::FAIL_SLACK], t[s2::STOP_UIP], t[s2::STOP_ASSERT],
                    t[s2::STOP_NOASSERT], t[s2::STOP_LEN], t[s2::STOP_ROOT], t[s2::KEPT], t[s2::NO_STEP], t[s2::DROP], t[s2::OUT_LEN], t[s2::CLAUSE_LEN], t[s2::SHORTER],
                    t[s2::ADDED], t[s2::DECLINED], t[s2::CLAUSE_LIKE], t[s2::CARD], t[s2::CARD_K], t[s2::GENERAL], t[s2::DIV], t[s2::SAT], t[s2::CDIV], t[s2::REPLACED], t[s2::CARD_DECL], self.cs[0], self.cs[1], self.cs[2], t[s2::SKIP], self.us[0], self.us[1], self.us[2], self.us[3]
                );
            }
            if check_on() {
                eprintln!("LINLEARN_CHECK: checked {} bad {}", CHECK_STATS[0].load(Ordering::Relaxed), CHECK_STATS[1].load(Ordering::Relaxed));
            }
        }
    }
}

impl LinPool {
    pub(crate) fn new(n: usize, cap: usize) -> Self {
        let mut q = LinPool::default();
        q.cols = super::listmap::ListMap::new(n);
        q.cap = cap;
        q
    }

    pub(crate) fn len(&self) -> usize {
        self.rows.len()
    }

    /// 試作 `ENOMOTO_MIP_RCROW`: 溜めにある外の行の数
    pub(crate) fn ext_live(&self) -> usize {
        self.rows.iter().filter(|w| w.ext.is_some()).count()
    }

    /// 番号 `r` の行 (係数, 右辺)
    pub(crate) fn row(&self, r: u32) -> (&[(usize, f64)], f64) {
        let w = &self.rows[r as usize];
        (&w.coefs, w.rhs)
    }

    /// 行 `r` の係数の共有の参照 (理由の表が写さずに持つ)
    pub(crate) fn row_shared(&self, r: u32) -> std::sync::Arc<[(usize, f64)]> {
        self.rows[r as usize].coefs.clone()
    }

    /// 列 `j` を含む行 (番号 × 2 + 係数が負なら 1)
    pub(crate) fn rows_of(&self, j: usize) -> &[u32] {
        self.cols.get(j)
    }

    /// [`Self::rows_of`] と、同じ順の係数
    pub(crate) fn terms_of(&self, j: usize) -> (&[u32], &[f64]) {
        self.cols.slot(j).map_or((&[], &[]), |s| (self.cols.list(s), &self.cols_a[s]))
    }

    fn push_col(&mut self, j: usize, e: u32, a: f64) {
        self.cols.push(j, e);
        let s = self.cols.slot(j).unwrap();
        if s == self.cols_a.len() {
            self.cols_a.push(Vec::new());
        }
        self.cols_a[s].push(a);
    }

    /// 行 `r` が締め (`tightened` 本) か矛盾に使われた
    pub(crate) fn note_use(&mut self, r: u32, conflict: bool, tightened: usize) {
        let w = &mut self.rows[r as usize];
        if w.card {
            self.cs[2] += conflict as u64 + tightened as u64;
        }
        if w.ext.is_some() {
            if conflict {
                self.ext_st[2] += 1;
            }
            self.ext_st[3] += tightened as u64;
        }
        if w.leaf {
            self.leaf_st[1] += conflict as u64;
            self.leaf_st[2] += tightened as u64;
        }
        w.uses = w.uses.saturating_add(1);
        if !w.used_ever {
            w.used_ever = true;
            self.st[6] += 1;
        }
        if conflict {
            self.st[4] += 1;
        }
        self.st[5] += tightened as u64;
    }

    /// 行 `r` を伝播で調べた (`did`: 締めたか矛盾)。段 4 の個数の形の手間の割り当てに使う
    pub(crate) fn note_check(&mut self, r: u32, did: bool) {
        if self.rows[r as usize].card {
            self.cs[0] += 1;
            self.cs[1] += did as u64;
        }
    }

    /// 証明の行 `(c, rhs)` (今の定義域 `d` で破れている) から学ぶ。学べたら溜めに入れ、解析の始点にする行を返す
    /// (学んだ行が今の定義域の矛盾の判定 (`Domain::tighten_le_row` と同じ) でも破れていればそれ、そうでなければ元の行)
    pub(crate) fn learn(&mut self, p: &MipProblem, d: &Domain, c: Vec<(usize, f64)>, rhs: f64) -> (Vec<(usize, f64)>, f64) {
        self.st[0] += 1;
        let Some((lc, lr, _)) = strengthen(p, &c, rhs, &d.lo, &d.up) else {
            self.st[2] += 1;
            return (c, rhs);
        };
        if check_on() {
            self.check(p, &c, rhs, &lc, lr);
        }
        // LBD: 学んだ行の、今の点を決める境界の文字の段の種類の数
        let lits: Vec<Lit> = lc.iter().filter(|&&(j, _)| p.is_int[j]).map(|&(j, a)| if a > 0.0 { (j, false, d.lo[j]) } else { (j, true, d.up[j]) }).collect();
        let mut lv: Vec<u32> = d.lit_pos_levels(&lits).into_iter().map(|(_, l)| l).filter(|&l| l > 0).collect();
        lv.sort_unstable();
        lv.dedup();
        let lbd = lv.len().max(1) as u32;
        let minact: f64 = lc.iter().map(|&(j, a)| if a > 0.0 { a * d.lo[j] } else { a * d.up[j] }).sum();
        let violated = minact > lr + 1e-6 * (1.0 + lr.abs());
        if env_str!("ENOMOTO_MIP_LINLEARN_DEBUG").is_some() && self.st[1] < 5 {
            let m0: f64 = c.iter().map(|&(j, a)| if a > 0.0 { a * d.lo[j] } else { a * d.up[j] }).sum();
            eprintln!("LINLEARN_DEBUG: src len {} minact {m0} rhs {rhs} | learned len {} minact {minact} rhs {lr}", c.len(), lc.len());
            eprintln!("LINLEARN_DEBUG:   src {:?}", &c[..c.len().min(12)]);
            eprintln!("LINLEARN_DEBUG:   lrn {:?}", &lc[..lc.len().min(12)]);
            eprintln!("LINLEARN_DEBUG:   bounds {:?}", lc.iter().take(12).map(|&(j, _)| (d.lo[j], d.up[j], p.col_lo[j], p.col_up[j])).collect::<Vec<_>>());
        }
        self.add(p, lc.clone(), lr, lbd);
        if violated {
            self.st[3] += 1;
            (lc, lr)
        } else {
            (c, rhs)
        }
    }

    /// 目的の行 `c x <= u` の矛盾から学ぶ (`o`。[`Self::learn`] と同じ)
    pub(crate) fn learn_obj(&mut self, p: &MipProblem, d: &Domain, c: Vec<(usize, f64)>, u: f64) -> (Vec<(usize, f64)>, f64) {
        self.st[9] += 1;
        self.learn(p, d, c, u)
    }

    /// 学んだ行は、元の行と列の大域の境界と整数性から導いたものなので、その範囲の点で元の行を満たせば学んだ行も満たすはず。
    /// デバッグ解がその範囲にない (列の空間が違うなど) ときは確かめない
    fn check(&self, p: &MipProblem, c: &[(usize, f64)], rhs: f64, lc: &[(usize, f64)], lr: f64) {
        let g = CHECK_SOL.lock().unwrap();
        let Some(x) = g.as_ref() else { return };
        if x.len() != p.n {
            return;
        }
        let inside = |j: usize| x[j] >= p.col_lo[j] - 1e-9 && x[j] <= p.col_up[j] + 1e-9 && (!p.is_int[j] || (x[j] - x[j].round()).abs() <= 1e-9);
        if !c.iter().chain(lc.iter()).all(|&(j, _)| inside(j)) {
            return;
        }
        let act = |row: &[(usize, f64)]| -> f64 { row.iter().map(|&(j, a)| a * x[j]).sum() };
        let (a0, a1) = (act(c), act(lc));
        CHECK_STATS[0].fetch_add(1, Ordering::Relaxed);
        if a0 <= rhs + 1e-6 * (1.0 + rhs.abs()) && a1 > lr + 1e-6 * (1.0 + lr.abs()) {
            CHECK_STATS[1].fetch_add(1, Ordering::Relaxed);
            eprintln!("LINLEARN_CHECK: learned row cuts off the debug solution: source {a0:.10e} <= {rhs:.10e}, learned {a1:.10e} > {lr:.10e}, len {} -> {}", c.len(), lc.len());
        }
    }

    /// 試作 `ENOMOTO_MIP_RCROW` ([`super::rcrow`]): 外から行 `Σ coefs x ≤ σ u − base` を足す (`u` は今の打ち切り値)。重なりの判定・溜めの
    /// 上限と捨て方は学んだ行と同じ。足せたら `true`
    pub(crate) fn add_ext(&mut self, p: &MipProblem, coefs: Vec<(usize, f64)>, scale: f64, base: f64, int_rhs: bool, u: f64, lbd: u32) -> bool {
        let rhs = super::rcrow::rhs_at(scale, base, int_rhs, u);
        if !rhs.is_finite() {
            return false;
        }
        let before = self.st[1];
        self.add_with(p, coefs, rhs, lbd, Some((scale, base, int_rhs)));
        if self.st[1] > before {
            // 外の行は学んだ数 (st[1]) に入れない
            self.st[1] -= 1;
            self.ext_st[0] += 1;
            self.has_ext = true;
            true
        } else {
            self.ext_st[1] += 1;
            false
        }
    }

    /// 試作 `ENOMOTO_MIP_RCROW`: 外から足した行の右辺を打ち切り値 `u` で締め直す (締まった行は次の伝播で調べる)。締まった行の数を返す
    pub(crate) fn retarget(&mut self, _p: &MipProblem, u: f64) -> usize {
        let mut k = 0usize;
        for (r, w) in self.rows.iter_mut().enumerate() {
            let Some((scale, base, int_rhs)) = w.ext else { continue };
            let rhs = super::rcrow::rhs_at(scale, base, int_rhs, u);
            if rhs < w.rhs {
                w.rhs = rhs;
                k += 1;
                if !self.all {
                    self.fresh.push(r as u32);
                }
            }
        }
        if k > 0 {
            self.ext_st[4] += 1;
        }
        k
    }

    /// 打ち切り値に頼らない行 (印のない行。外の行を除く) を、(係数, 右辺, 一度でも使われたか) で返す (試作 `ENOMOTO_MIP_LINPRE`)
    pub(crate) fn feas_rows(&self) -> Vec<(Vec<(usize, f64)>, f64, bool)> {
        self.rows.iter().filter(|w| !w.dep && w.ext.is_none()).map(|w| (w.coefs.to_vec(), w.rhs, w.used_ever)).collect()
    }

    /// 試作 `ENOMOTO_MIP_LEAFROW`: 葉の LP の証明の行を、元の形のまま安全に丸めて ([`super::rcrow::build`] と同じ) 足す。
    /// 目的の証明 (`limit` あり) は右辺を `σ U − base` で持ち ([`Self::retarget`] で締め直す)、Farkas は右辺が決まった行。
    /// 係数が同じ行は 1 本にして右辺の締まった方を残す。捨てた行がもう 1 度証明されたら戻す (その葉の LP は、行があれば要らなかった)。
    /// `tol` は証明の行の数値誤差の見積もり、`u` は今の打ち切り値。返すのは [新しい, 重なり, 戻した, 作れない] のどれか
    pub(crate) fn add_leaf(&mut self, p: &MipProblem, d: &Domain, c: &[(usize, f64)], k: super::leafrow::Kind, u: f64) -> usize {
        // 目的: Σ c x ≤ U − (limit − rhs)、Farkas: Σ c x ≤ 0 − (−rhs)
        let konst = k.limit.unwrap_or(0.0) - k.rhs;
        let tol = tunable!("ENOMOTO_T_MIP_PROOF_NUM_TOL", 1e-9, f64);
        let err = if tol > 0.0 { k.tol / tol } else { 0.0 } + k.rhs.abs() + k.limit.unwrap_or(0.0).abs();
        let Some(r) = super::rcrow::build_sparse(p, c.iter().copied(), konst, err) else { return 3 };
        let at = if k.limit.is_some() { u } else { 0.0 };
        let rhs = super::rcrow::rhs_at(r.scale, r.base, r.int_rhs, at);
        if !rhs.is_finite() {
            return 3;
        }
        // 検算: 今解いている問題で実行可能なデバッグ解 (部分問題では範囲の外のことがある) が、目的の行なら打ち切り値より良いとき、行を破らないこと
        if let Some(x) = check_sol().filter(|x| x.len() == p.n && p.is_feasible(x, 1e-9)) {
            let z = p.objective(&x) - p.offset;
            if k.limit.is_none() || z < u - 1e-6 * (1.0 + u.abs()) {
                let a: f64 = r.coefs.iter().map(|&(j, c)| c * x[j]).sum();
                CHECK_STATS[0].fetch_add(1, Ordering::Relaxed);
                if a > rhs + 1e-6 * (1.0 + rhs.abs()) {
                    CHECK_STATS[1].fetch_add(1, Ordering::Relaxed);
                    eprintln!("LINLEARN_CHECK: leaf row cuts off the debug solution (objective {z:.10e}, limit {u:.10e}, proof {k:?}): {a:.10e} > {rhs:.10e}, len {}", r.coefs.len());
                }
            }
        }
        let key = leaf_key(&r.coefs, k.limit.is_some());
        if let Some(&i) = self.leaf_keys.get(&key) {
            let w = &mut self.rows[i as usize];
            let back = std::mem::take(&mut w.dead);
            // もう 1 度証明された = この行の情報がこの葉で要った
            w.gain += u64::from(back);
            if back || rhs < w.rhs {
                if rhs < w.rhs {
                    w.rhs = rhs;
                    w.ext = w.ext.map(|_| (r.scale, r.base, r.int_rhs));
                }
                self.fresh.push(i);
            }
            return if back { 2 } else { 1 };
        }
        let lits: Vec<Lit> = r.coefs.iter().filter(|&&(j, _)| p.is_int[j]).map(|&(j, a)| if a > 0.0 { (j, false, d.lo[j]) } else { (j, true, d.up[j]) }).collect();
        let mut lv: Vec<u32> = d.lit_pos_levels(&lits).into_iter().map(|(_, l)| l).filter(|&l| l > 0).collect();
        lv.sort_unstable();
        lv.dedup();
        let n0 = self.rows.len();
        self.add_with(p, r.coefs, rhs, lv.len().max(1) as u32, k.limit.map(|_| (r.scale, r.base, r.int_rhs)));
        if self.rows.len() == n0 && !self.all {
            return 1;
        }
        self.leaf_keys.insert(key, self.rows.len() as u32 - 1);
        self.has_ext |= k.limit.is_some();
        0
    }

    /// 葉の行 `r` を調べた: 手間 `work`、出した矛盾・締め `gain`。今の行の効き (成果 + 1) / (手間 + 1) が、ほかの知識の効き `other` より悪ければ捨てる
    pub(crate) fn leaf_note(&mut self, r: u32, work: u64, gain: u64, other: f64) -> bool {
        let w = &mut self.rows[r as usize];
        w.work += work;
        w.gain += gain;
        w.dead = gain == 0 && (w.gain as f64 + 1.0) / (w.work as f64 + 1.0) < other;
        w.dead
    }

    pub(crate) fn leaf_dead(&self, r: u32) -> bool {
        self.rows[r as usize].dead
    }

    /// 生きている葉の行の [本数, 手間の和, 成果の和]
    pub(crate) fn leaf_sum(&self) -> [u64; 3] {
        self.rows.iter().filter(|w| !w.dead).fold([0; 3], |a, w| [a[0] + 1, a[1] + w.work, a[2] + w.gain])
    }

    /// 捨てた印の行が生きた行より多ければ詰める (手間は積んだ行の数で償却)。詰めたら真 (行の番号が変わる)
    pub(crate) fn leaf_compact(&mut self, n: usize) -> bool {
        let live = self.rows.iter().filter(|w| !w.dead).count();
        if self.rows.len() - live <= live {
            return false;
        }
        let v: Vec<bool> = self.rows.iter().map(|w| !w.dead).collect();
        self.keep_rows(n, &v, false);
        true
    }

    fn add(&mut self, p: &MipProblem, coefs: Vec<(usize, f64)>, rhs: f64, lbd: u32) {
        self.add_with(p, coefs, rhs, lbd, None)
    }

    fn add_with(&mut self, p: &MipProblem, coefs: Vec<(usize, f64)>, rhs: f64, lbd: u32, ext: Option<(f64, f64, bool)>) {
        use std::hash::{Hash, Hasher};
        let mut hs = std::collections::hash_map::DefaultHasher::new();
        for &(j, a) in &coefs {
            (j, a.to_bits()).hash(&mut hs);
        }
        // 外の行は右辺が締め直しで変わるので、右辺の代わりに式の (σ, base) で重なりを見る
        match ext {
            Some((sc, base, _)) => (sc.to_bits(), base.to_bits()).hash(&mut hs),
            None => rhs.to_bits().hash(&mut hs),
        }
        if !self.keys.insert(hs.finish()) {
            self.st[8] += 1;
            return;
        }
        self.cols.grow(p.n);
        if self.cap > 0 && self.rows.len() >= self.cap {
            self.reduce(p.n);
        }
        self.clock += 1;
        let r = self.rows.len() as u32;
        crate::noconst::see_pool(1, self.rows.len() + 1);
        for &(j, a) in &coefs {
            self.push_col(j, r << 1 | u32::from(a < 0.0), a);
        }
        let card = ext.is_none() && card_k(p, &coefs, rhs).is_some();
        let dep = self.dep_mode || ext.is_some();
        self.rows.push(Row { coefs: coefs.into(), rhs, lbd, uses: 0, age: self.clock, used_ever: false, card, ext, dep, leaf: self.leaf_mode, work: 0, gain: 0, dead: false });
        self.leaf_st[0] += self.leaf_mode as u64;
        self.st[1] += 1;
        if !self.all {
            self.fresh.push(r);
        }
    }

    /// 節の溜めの `reduce_rank` と同じ順位 ((使われた数 + 1) / LBD) の悪い半分を捨て (同じ順位は古い方から)、残りの数を 0 に戻す
    fn reduce(&mut self, n: usize) {
        let rank = |w: &Row| -> f64 { (f64::from(w.uses) + 1.0) / f64::from(w.lbd.max(1)) };
        let mut idx: Vec<usize> = (0..self.rows.len()).collect();
        idx.sort_by(|&a, &b| rank(&self.rows[a]).total_cmp(&rank(&self.rows[b])).then(self.rows[a].age.cmp(&self.rows[b].age)));
        let k = idx.len() / 2;
        let mut keep = vec![true; self.rows.len()];
        for &i in &idx[..k] {
            keep[i] = false;
        }
        self.keep_rows(n, &keep, true);
    }

    /// `keep` の行だけを残して番号を詰める (`reset` なら使われた数を 0 に戻す)
    fn keep_rows(&mut self, n: usize, keep: &[bool], reset: bool) {
        let old = std::mem::take(&mut self.rows);
        self.keys.clear();
        for (i, mut w) in old.into_iter().enumerate() {
            if !keep[i] {
                self.st[7] += 1;
                continue;
            }
            use std::hash::{Hash, Hasher};
            let mut hs = std::collections::hash_map::DefaultHasher::new();
            for &(j, a) in w.coefs.iter() {
                (j, a.to_bits()).hash(&mut hs);
            }
            match w.ext {
                Some((sc, base, _)) => (sc.to_bits(), base.to_bits()).hash(&mut hs),
                None => w.rhs.to_bits().hash(&mut hs),
            }
            self.keys.insert(hs.finish());
            if reset {
                w.uses = 0;
            }
            self.rows.push(w);
        }
        self.cols = super::listmap::ListMap::new(n);
        self.cols_a.clear();
        if !self.leaf_keys.is_empty() {
            self.leaf_keys = self.rows.iter().enumerate().map(|(r, w)| (leaf_key(&w.coefs, w.ext.is_some()), r as u32)).collect();
        }
        for r in 0..self.rows.len() {
            let c = self.rows[r].coefs.clone();
            for &(j, a) in c.iter() {
                self.push_col(j, (r as u32) << 1 | u32::from(a < 0.0), a);
            }
        }
        self.all = true;
        self.fresh.clear();
        self.has_ext = self.rows.iter().any(|w| w.ext.is_some());
    }

    /// 段 2: 衝突を線形の制約のまま解析する ([`analyze_in`])。学べたら (係数, 右辺, LBD)。`obj` は目的の行と打ち切り
    /// (使った時間は [`LinClock`] で数える。`ENOMOTO_MIP_DET1T` の `w` (試作) なら手間で、なければ壁時計のマイクロ秒で)
    /// (診断でデバッグ解が打ち切りより良いときだけ確かめる)
    pub(crate) fn analyze(
        &mut self,
        p: &MipProblem,
        d: &Domain,
        start: &ConflictStart,
        look: &dyn Fn(i32) -> Option<(Vec<(usize, f64)>, f64)>,
        max_len: usize,
        obj: (&[(usize, f64)], f64),
    ) -> Option<(Vec<(usize, f64)>, f64, u32)> {
        let t0 = LinClock::start(clock_kind::LIN_ANAL);
        self.s2[s2::CALLS] += 1;
        let mut ws = std::mem::take(&mut self.ws);
        let r = analyze_in(&mut ws, &mut self.s2, p, d, start, look, max_len, obj);
        self.ws = ws;
        let us = t0.us();
        self.us[0] += us;
        self.gate_spent(us);
        r
    }

    /// 門と offer の比べ: 線形の成果の率 / 節の成果の率 (1 以上なら線形の側が節以上)。
    /// 率は (成果の数 + 1) / (手間 + 1)。試作 `u` (`ENOMOTO_MIP_LINLEARN` の値に `u`) では、どちらの率にも数の揺れの分の探索の項を足す
    /// (UCB: 成果の数 k の率を (k + 1 + √(2 (k + 1) ln N)) / (手間 + 1) と見る。N は門に来た衝突の数)。
    /// 成果の数が少ない側ほど上乗せの割合が大きいので、行が入らず成果が 0 のまま絞りきるのを防ぐ。項は数だけから決まり、閾値は置かない
    fn lin_vs_clause(&self, clause_prod: u64) -> f64 {
        let prod_l = self.st[10].saturating_sub(self.st[11]) as f64;
        let us_l = (self.us[0] + self.us[1]) as f64;
        let us_c = (self.us[2] + self.us[3]) as f64;
        let (kl, kc) = (prod_l + 1.0, clause_prod as f64 + 1.0);
        let (kl, kc) = if ucb_on() {
            let l2 = 2.0 * ((self.gate_n + 1) as f64).ln();
            (kl + (kl * l2).sqrt(), kc + (kc * l2).sqrt())
        } else {
            (kl, kc)
        };
        (kl / (us_l + 1.0)) / (kc / (us_c + 1.0))
    }

    /// 段 5 (`g`): この衝突で線形の解析をするか。節の解析に使った時間 `clause_us` に、線形の成果 / 節の成果 (offer と同じ量) を掛けた分を
    /// 線形の解析に使ってよい時間として貯め、残りが負でなければ解析する (使った時間は [`LinPool::gate_spent`] で引く)。
    /// 線形の成果が節以上なら毎回解析する。断られ続けて線形の成果が下がると解析の間隔が伸び、行が使われて成果が上がると戻る (閾値は置かない)
    pub(crate) fn gate(&mut self, clause_us: u64, clause_prod: u64) -> bool {
        if !gate_on() {
            return true;
        }
        self.gate_n += 1;
        let ratio = self.lin_vs_clause(clause_prod);
        if ratio >= 1.0 {
            self.credit = self.credit.max(0.0);
            return true;
        }
        self.credit += clause_us as f64 * ratio;
        if self.credit >= 0.0 {
            true
        } else {
            self.s2[s2::SKIP] += 1;
            false
        }
    }

    /// 段 5: 線形の解析に使った時間を [`LinPool::gate`] の残りから引く
    fn gate_spent(&mut self, us: u64) {
        if gate_on() {
            self.credit -= us as f64;
        }
    }

    /// 段 2: 1 回の衝突で作った線形の制約を溜めに入れるかを成果で決めて、入れる。成果は「使われた数 / 手間」:
    /// 線形の行は伝播で何かした (締めたか矛盾) 調べの数 / (線形の解析と伝播の時間)、節は節の溜めの矛盾と締めの数 / (節の解析と伝播の時間)。
    /// 線形の側が節の側以上なら入れる (どちらも数えがなければ入れる)。節は後戻りの段を決めるので、いつも溜めに入れる
    ///
    /// 段 4 (`r`): 個数の形なら、個数の形の行の成果 (矛盾と締めの境界の数 / 線形の手間のうち個数の形の行を調べた割合の分) と、
    /// 節の成果 (節の溜めの矛盾と締めの数 / 節の手間) を比べ、個数の形が節以上なら個数の形だけを入れて [`Offer::Replace`] を返す
    /// (呼び出し側は節を溜めに入れない)。そうでなければ個数の形は入れない (節だけ)。
    pub(crate) fn offer(&mut self, p: &MipProblem, coefs: Vec<(usize, f64)>, rhs: f64, lbd: u32, clause_len: usize, clause_prod: u64) -> Offer {
        self.s2[s2::OUT_LEN] += coefs.len() as u64;
        self.s2[s2::CLAUSE_LEN] += clause_len as u64;
        if coefs.len() < clause_len {
            self.s2[s2::SHORTER] += 1;
        }
        let us_l = (self.us[0] + self.us[1]) as f64;
        let us_c = (self.us[2] + self.us[3]) as f64;
        if replace_on() && card_k(p, &coefs, rhs).is_some() {
            let share = (self.cs[0] as f64 + 1.0) / (self.st[10] as f64 + 1.0);
            let take = (self.cs[2] as f64 + 1.0) / (us_l * share + 1.0) >= (clause_prod as f64 + 1.0) / (us_c + 1.0);
            if take {
                self.add(p, coefs, rhs, lbd);
                self.s2[s2::REPLACED] += 1;
                return Offer::Replace;
            }
            self.s2[s2::CARD_DECL] += 1;
            return Offer::No;
        }
        // 観察用 `a` を含む値: 成果によらず入れる
        let take = always_add() || self.lin_vs_clause(clause_prod) >= 1.0;
        if take {
            let before = self.st[1];
            self.add(p, coefs, rhs, lbd);
            if self.st[1] > before {
                self.s2[s2::ADDED] += 1;
            }
            Offer::Both
        } else {
            self.s2[s2::DECLINED] += 1;
            Offer::No
        }
    }
}

/// [`LinPool::offer`] の結果
#[derive(Clone, Copy, PartialEq, Eq)]
pub(crate) enum Offer {
    /// 線形の行は入れない (節だけ)
    No,
    /// 線形の行も入れた (節も入れる)
    Both,
    /// 個数の形を節の代わりに入れた (節は溜めに入れない)
    Replace,
}

/// 段 4 (値に `r` を含む): 個数の形を節の代わりに入れる (成果で選ぶ)
fn replace_on() -> bool {
    div_on() && mode().is_some_and(|v| v.contains('r'))
}

/// 個数の形なら ≥ の形 `Σ 補った文字 >= k` の k (2 以上): 0-1 の列だけで、係数の絶対値が全部同じ
fn card_k(p: &MipProblem, coefs: &[(usize, f64)], rhs: f64) -> Option<f64> {
    if coefs.len() < 2 || !coefs.iter().all(|&(j, _)| binary(p, j)) {
        return None;
    }
    let m = coefs.iter().fold(0.0f64, |m, &(_, a)| m.max(a.abs()));
    if !(m > 0.0) || !coefs.iter().all(|&(_, a)| a.abs() == m) {
        return None;
    }
    let nneg = coefs.iter().filter(|&&(_, a)| a < 0.0).count() as f64;
    let deg = ((rhs + nneg * m) / m + 1e-9).floor();
    let k = coefs.len() as f64 - deg;
    (k >= 2.0).then_some(k)
}

/// 段 2 (値に `c` を含む): LCG の衝突解析を線形の制約のまま行う (cutting planes 型、RoundingSat・Exact の形)
pub(crate) fn conf_on() -> bool {
    on() && mode().is_some_and(|v| v.contains('c'))
}

/// 段 2 の数えの番号 ([`LinPool::s2`])
pub(crate) mod s2 {
    /// 解析を試した
    pub const CALLS: usize = 0;
    /// 始めの制約が線形にできない (一般の整数の文字の節・列の矛盾) か、破れていない
    pub const NO_START: usize = 1;
    /// そのまま足して進んだ段
    pub const PLAIN: usize = 2;
    /// 理由の行を MIR で丸めて足して進んだ段
    pub const ROUNDED: usize = 3;
    /// 足すと余裕が負でなくなり、節に戻した
    pub const FAIL_SLACK: usize = 4;
    /// 段の変更が 1 つになって止めた (1-UIP)
    pub const STOP_UIP: usize = 5;
    /// 締めを起こす形になって止めた (変更は 2 つ以上)
    pub const STOP_ASSERT: usize = 6;
    /// 遡れる変更がなくなり、締めを起こす形にならないので節に戻した
    pub const STOP_NOASSERT: usize = 7;
    /// 長さが節の上限を超えて節に戻した
    pub const STOP_LEN: usize = 8;
    /// 大域の境界 (と決定の前の変更) だけで破れて止めた
    pub const STOP_ROOT: usize = 9;
    /// 遡れない理由 (一般の整数の節・含意・木の表など) の変更を残した
    pub const KEPT: usize = 10;
    /// 足した後に c-MIR で丸めた
    pub const CMIR: usize = 11;
    /// 学べた (締めを起こす形、今の境界で破れている)
    pub const OUT: usize = 12;
    /// 学べたものの長さの和と、同じ衝突の節の長さの和
    pub const OUT_LEN: usize = 13;
    pub const CLAUSE_LEN: usize = 14;
    /// 節より短かった
    pub const SHORTER: usize = 15;
    /// 成果で溜めに入れた・入れなかった
    pub const ADDED: usize = 16;
    pub const DECLINED: usize = 17;
    /// 1 段も進まなかった (始めの制約のまま)
    pub const NO_STEP: usize = 18;
    /// 長さ・破れの確かめで最後に捨てた
    pub const DROP: usize = 19;
    /// 学べたもののうち 0-1 の列だけで、係数の絶対値が同じで節と同じ強さ (k 個の文字のうち k − 1 個まで) のもの、
    /// 同じ係数で節より強い (個数の制約) もの、係数が違うもの (残りは 0-1 以外の列を含む)
    pub const CLAUSE_LIKE: usize = 20;
    pub const CARD: usize = 21;
    pub const GENERAL: usize = 22;
    /// 段 3: 理由の行を割り算で丸めて足した段、飽和で係数を下げた段、C を割り算で丸めた段、個数の形の次数 (≥ の形の k) の和
    pub const DIV: usize = 23;
    pub const SAT: usize = 24;
    pub const CDIV: usize = 25;
    pub const CARD_K: usize = 26;
    /// 段 4: 個数の形を節の代わりに入れた・個数の形より節を選んだ
    pub const REPLACED: usize = 27;
    pub const CARD_DECL: usize = 28;
    /// 段 5: 成果が足りず線形の解析を飛ばした衝突
    pub const SKIP: usize = 29;
    pub const N: usize = 30;
}

/// 観察用 (値に `a` を含む): 段 2 の線形の制約を成果によらず溜めに入れる
fn always_add() -> bool {
    mode().is_some_and(|v| v.contains('a'))
}

/// 観察用 (値に `n` を含む): 段 2 で足した後の c-MIR の丸めをしない (理由の行の丸めは、余裕が負でなくなるときだけ)
fn no_cmir() -> bool {
    mode().is_some_and(|v| v.contains('n') || v.contains('d'))
}

/// 段 3 (値に `d` を含む): 理由の行を割り算の丸めで足し、足した後は飽和をかける
fn div_on() -> bool {
    mode().is_some_and(|v| v.contains('d'))
}

/// 段 5 (値に `g` を含む): 成果が節に及ばない間は線形の解析を間引く ([`LinPool::gate`])
/// LINLEARN の門 ([`LinPool::gate`]) と溜めの判定 ([`LinPool::offer`]) に使う手間 (`us[0..3]`) の時計。
/// `ENOMOTO_MIP_DET1T` の `w` (試作。既定に戻すかは確かめの後で決める) なら、線形と節の両方を同じ物差しの決定的な数 (触った項・文字の数。LCG の数 [`crate::ticks::lcg_count`] の
/// 重みを掛けない生の数) で数え、1 スレッドで同じ種なら判定が時刻によらず決まる:
/// - 線形の解析 `us[0]`: `lin` (索引と理由の行の項)、線形の行の伝播 `us[1]`: `tight` (行で締めるときの項)、
/// - 節の伝播 `us[2]`: `rewatch`・`scan` (見張りの付け直しと節の中の走査)、節の解析 `us[3]`: `anal`・`expl` (索引と説明の項)。
/// (前の形は手間の時計 [`crate::ticks::work_clock`] で、節の解析の数 `anal`・`expl` の重みが当てはめで 0 になっており、節の側がほぼ 0 に
/// 数えられて門の比がほぼ 0 になり、線形の解析がほとんど止まっていた: misc07 の 4T で 1514 回 → 1 回。README 26 節)。
/// `w` がなければ前の形 (壁時計のマイクロ秒)
pub(crate) struct LinClock {
    kinds: &'static [usize],
    c0: [u64; 2],
    t0: std::time::Instant,
    work: bool,
}

/// [`LinClock`] の数の種類 ([`crate::ticks::LX_NAMES`] の番号)
pub(crate) mod clock_kind {
    /// 線形の解析 (`lin`)
    pub const LIN_ANAL: &[usize] = &[12];
    /// 線形の行の伝播 (`tight`)
    pub const LIN_PROP: &[usize] = &[7];
    /// 節の伝播 (`rewatch`・`scan`)
    pub const CL_PROP: &[usize] = &[3, 4];
    /// 節の解析 (`anal`・`expl`)
    pub const CL_ANAL: &[usize] = &[0, 1];
}

/// [`LinClock`] の数の 1 単位あたりの重さ (マイクロ秒、[`crate::ticks::LX_NAMES`] の番号ごと)。`ENOMOTO_T_LINCLOCK_W_<名前>` で変えられる。
/// 区間ごと (線形の解析・線形の伝播・節の伝播・節の解析) の壁時計のマイクロ秒に、その区間の数を非負の最小二乗で当てはめた値
/// (analysis/det1t_20261208 の 7 版目、`fitlc.py`)。重さが区間で違う (節の解析の 1 単位は線形の伝播の 1 単位よりずっと重い) ので、
/// 生の数のまま比べると門の比が壁時計のときから 3〜5 倍ずれた
fn lc_weights() -> &'static [f64; crate::ticks::LX_N] {
    static W: std::sync::OnceLock<[f64; crate::ticks::LX_N]> = std::sync::OnceLock::new();
    W.get_or_init(|| {
        // `fitlc.py` (`lc_t1.jsonl` + `lc_t4.jsonl`: P58 の 1T・4T・種 1・30 秒、DET1T=onilk の壁時計の回、区間ごとに 44〜59 問) で当てはめ、
        // 区間ごとに「予測 / 壁時計」の中央値を 1 にそろえた値。番号は [`crate::ticks::LX_NAMES`] (0 anal、1 expl、3 rewatch、4 scan、7 tight、12 lin)。
        // ほかの番号は使わない。当てはめた後の「線形/節」の比は、壁時計に対して幾何平均 0.84 (生の数では 2.14)
        let mut w = [1.0; crate::ticks::LX_N];
        for (k, x) in [(0, 0.006833), (1, 0.03895), (3, 0.0), (4, 0.01903), (7, 0.006282), (12, 0.01228)] {
            w[k] = x;
        }
        for (k, n) in crate::ticks::LX_NAMES.iter().enumerate() {
            if let Ok(v) = std::env::var(format!("ENOMOTO_T_LINCLOCK_W_{}", n.to_uppercase())) {
                if let Ok(x) = v.parse::<f64>() {
                    w[k] = x;
                }
            }
        }
        w
    })
}

/// 診断 `ENOMOTO_MIP_LINCLOCK_DIAG` (振る舞いは変えない): 区間ごとに、壁時計のナノ秒と種類ごとの数を溜める (当てはめ用)。
/// [`LinPool`] を捨てるときに、このスレッドの通算を `LINCLOCK:` の行で出す
fn lc_diag() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_LINCLOCK_DIAG").is_some_and(|v| v != "0"))
}

thread_local! {
    static LC_SUM: std::cell::RefCell<[(u128, [u64; 2]); 4]> = const { std::cell::RefCell::new([(0, [0; 2]); 4]) };
}

fn lc_sec(kinds: &'static [usize]) -> usize {
    use clock_kind::*;
    if std::ptr::eq(kinds, LIN_ANAL) {
        0
    } else if std::ptr::eq(kinds, LIN_PROP) {
        1
    } else if std::ptr::eq(kinds, CL_PROP) {
        2
    } else {
        3
    }
}

impl LinClock {
    pub(crate) fn start(kinds: &'static [usize]) -> Self {
        let mut c0 = [0u64; 2];
        for (i, &k) in kinds.iter().take(2).enumerate() {
            c0[i] = crate::ticks::lcg_raw_always(&[k]);
        }
        LinClock { kinds, c0, t0: std::time::Instant::now(), work: super::solver::det1t_lin_work() }
    }

    /// 始めからの手間 (`w` なら、触った項・文字の数に 1 単位あたりの重さ [`lc_weights`] を掛けたマイクロ秒相当。なければ壁時計のマイクロ秒)
    pub(crate) fn us(&self) -> u64 {
        let mut d = [0u64; 2];
        for (i, &k) in self.kinds.iter().take(2).enumerate() {
            d[i] = crate::ticks::lcg_raw_always(&[k]).wrapping_sub(self.c0[i]);
        }
        if lc_diag() {
            let ns = self.t0.elapsed().as_nanos();
            let s = lc_sec(self.kinds);
            LC_SUM.with(|m| {
                let mut m = m.borrow_mut();
                m[s].0 += ns;
                m[s].1[0] += d[0];
                m[s].1[1] += d[1];
            });
        }
        if self.work {
            let w = lc_weights();
            self.kinds.iter().take(2).enumerate().map(|(i, &k)| w[k] * d[i] as f64).sum::<f64>() as u64
        } else {
            self.t0.elapsed().as_micros() as u64
        }
    }
}

fn gate_on() -> bool {
    mode().is_some_and(|v| v.contains('g'))
}

/// 試作 (値に `u` を含む。既定は切): 門と offer の成果の比べに、成果の数から決まる探索の項を足す ([`LinPool::lin_vs_clause`])
fn ucb_on() -> bool {
    mode().is_some_and(|v| v.contains('u'))
}

/// 段 3 (値に `e` を含む): 足した後の C も割り算の丸めで強める
fn cdiv_on() -> bool {
    div_on() && mode().is_some_and(|v| v.contains('e'))
}

const NONE: usize = usize::MAX;

/// [`Work::kept`] の鍵: 2 列 + 上限か
fn kept_key(j: usize, upper: bool) -> u64 {
    2 * j as u64 + u64::from(upper)
}

/// 段 2 の作業領域 (解析ごとに使い回す)
#[derive(Default)]
pub(crate) struct Work {
    /// 記録の変更を (列, 上限か) ごとに位置の順に並べたもの: 鍵 `2 * 列 + 上限か` の位置は `at[off[鍵]..off[鍵 + 1]]`。
    /// 前は列ごとの鎖 (最新から前へたどる) で、`pos` の前の変更を引くたびに鎖を `pos` まで歩いていた。境界が 1 ずつ動く
    /// 整数の輪で記録が 40 万件になると、解析の 1 歩ごとに鎖を長く歩き直し (歩数 × 非零 × 鎖の長さ)、前処理の LCG が
    /// 時間の上限でも返らなかった (fuzz_enum の seed 10035、4T。analysis/hang10035)。二分探索なら 1 回 O(log)、引く位置は前と同じ
    off: Vec<usize>,
    at: Vec<usize>,
    glo: Vec<f64>,
    gup: Vec<f64>,
    v: Vec<f64>,
    on: Vec<bool>,
    nz: Vec<usize>,
    /// 消さずに残した変更 (決定・遡れない理由): (列, 上限か) → 位置。位置を遡っても、この境界は残る
    /// 鍵は [`kept_key`]。引くだけで回さない
    kept: crate::fixhash::U64Map<usize>,
    dec: Vec<usize>,
}

impl Work {
    fn latest_before(&self, j: usize, upper: bool, before: usize) -> Option<usize> {
        let key = 2 * j + upper as usize;
        let s = &self.at[self.off[key]..self.off[key + 1]];
        let i = s.partition_point(|&k| k < before);
        (i > 0).then(|| s[i - 1])
    }

    fn change_at(&self, j: usize, upper: bool, pos: usize) -> Option<usize> {
        match self.kept.get(&kept_key(j, upper)) {
            Some(&k) => Some(k),
            None => self.latest_before(j, upper, pos),
        }
    }

    /// 位置 `pos` より前の変更 (と残した変更) を入れた下限 (大域の境界で締める)
    fn lo_at(&self, d: &Domain, j: usize, pos: usize) -> f64 {
        match self.change_at(j, false, pos) {
            Some(k) => d.trail_entry(k).2.max(self.glo[j]),
            None => self.glo[j],
        }
    }

    fn up_at(&self, d: &Domain, j: usize, pos: usize) -> f64 {
        match self.change_at(j, true, pos) {
            Some(k) => d.trail_entry(k).2.min(self.gup[j]),
            None => self.gup[j],
        }
    }

    /// 係数 `a` の列 `j` の最小活動量を大域の境界より上げている (位置 `pos` の時点の) 変更 (位置, 残した変更か)
    fn rel_change(&self, d: &Domain, j: usize, a: f64, pos: usize) -> Option<(usize, bool)> {
        let upper = a < 0.0;
        let kept = self.kept.get(&kept_key(j, upper)).copied();
        let k = kept.or_else(|| self.latest_before(j, upper, pos))?;
        let v = d.trail_entry(k).2;
        let tighter = if upper { v < self.gup[j] } else { v > self.glo[j] };
        tighter.then_some((k, kept.is_some()))
    }

    /// `Σ terms x <= b` の、位置 `pos` の時点の境界での余裕 `b - 最小活動量` (無限なら +inf)
    fn slack(&self, d: &Domain, terms: impl Iterator<Item = (usize, f64)>, b: f64, pos: usize) -> f64 {
        let mut act = 0.0;
        for (j, a) in terms {
            if a == 0.0 {
                continue;
            }
            let v = if a > 0.0 { self.lo_at(d, j, pos) } else { self.up_at(d, j, pos) };
            if !v.is_finite() {
                return f64::INFINITY;
            }
            act += a * v;
        }
        b - act
    }

    fn acc_slack(&self, d: &Domain, b: f64, pos: usize) -> f64 {
        self.slack(d, self.nz.iter().map(|&j| (j, self.v[j])), b, pos)
    }

    fn add(&mut self, j: usize, a: f64) {
        if !self.on[j] {
            self.on[j] = true;
            self.nz.push(j);
        }
        self.v[j] += a;
    }

    fn compact(&mut self) {
        let (v, on) = (&self.v, &mut self.on);
        self.nz.retain(|&j| {
            if v[j] == 0.0 {
                on[j] = false;
                false
            } else {
                true
            }
        });
    }

    fn clear_acc(&mut self) {
        for &j in &self.nz {
            self.v[j] = 0.0;
            self.on[j] = false;
        }
        self.nz.clear();
    }

    /// 列 `j` の大きさの上限 (係数の丸め誤差を値の誤差に直す)
    fn mag(&self, j: usize) -> f64 {
        self.glo[j].abs().max(self.gup[j].abs())
    }

    /// 締めを起こす形か: 段 (位置 `lstart` から) を外した境界で、その段の変更のある列のどれかの境界を締める
    /// (または段を外しても破れている)
    fn asserting(&self, d: &Domain, b: f64, lstart: usize, rel: &[(usize, bool)]) -> bool {
        let sl = self.acc_slack(d, b, lstart);
        if !sl.is_finite() {
            return false;
        }
        let tol = 1e-6 * (1.0 + b.abs());
        if sl < -tol {
            return true;
        }
        rel.iter().filter(|&&(k, _)| k >= lstart).any(|&(k, _)| {
            let j = d.trail_entry(k).0;
            let w = self.up_at(d, j, lstart) - self.lo_at(d, j, lstart);
            !w.is_finite() || self.v[j].abs() * w > sl + tol
        })
    }
}

impl Work {
    /// 割り算の丸め (RoundingSat): 大域的に正しい `Σ terms x <= e` を、大域の境界で補った `y >= 0` の形
    /// `Σ |a_j| y_j >= K - e` (`K` は大域の境界での最大活動量、`y_j = u_j - x_j` (a > 0) か `x_j - l_j` (a < 0)) に直し、
    /// 位置 `k` の時点で偽でない (最小活動量側の境界が大域のまま) 項のうち `c` で割り切れないもの (`keep` の列のほか) を弱めて外してから、
    /// `c` で割って係数と右辺を切り上げる。残る列は整数で大域の境界が有限の整数のときだけ (y が非負の整数なので切り上げが正しい)。
    /// 返すのは元の列の形 `Σ a' x <= e'`。何も残らない・右辺が 0 以下 (自明) なら None
    fn div_round(&self, p: &MipProblem, d: &Domain, terms: &[(usize, f64)], e: f64, c: f64, k: usize, keep: Option<usize>) -> Option<(Vec<(usize, f64)>, f64)> {
        if !(c > 0.0 && c.is_finite()) {
            return None;
        }
        let eps = f64::EPSILON;
        // 割った値が整数に近いかの幅 (割り算の丸め誤差の上限)
        let near = |q: f64| 4.0 * eps * q.abs().max(1.0);
        let mut e = e;
        let mut eabs = e.abs();
        let mut kept: Vec<(usize, f64)> = Vec::with_capacity(terms.len());
        for &(j, a) in terms {
            if a == 0.0 {
                continue;
            }
            let g = if a > 0.0 { self.glo[j] } else { self.gup[j] };
            let cur = if a > 0.0 { self.lo_at(d, j, k) } else { self.up_at(d, j, k) };
            let q = a.abs() / c;
            let divisible = (q - q.round()).abs() <= near(q);
            if Some(j) != keep && !divisible && g.is_finite() && cur == g {
                e -= a * g;
                eabs += (a * g).abs();
                continue;
            }
            let (l, u) = (self.glo[j], self.gup[j]);
            if !p.is_int[j] || !l.is_finite() || !u.is_finite() || l.fract() != 0.0 || u.fract() != 0.0 {
                return None;
            }
            kept.push((j, a));
        }
        if kept.is_empty() {
            return None;
        }
        // K と、y の形の右辺 dd = K - e (誤差の上限を引いて弱める)
        let mut kk = 0.0;
        let mut kabs = 0.0;
        for &(j, a) in &kept {
            let v = a * if a > 0.0 { self.gup[j] } else { self.glo[j] };
            kk += v;
            kabs += v.abs();
        }
        let n = terms.len() + kept.len();
        let dd = kk - e - sum_err(kabs + eabs, n);
        // 係数を c で割って切り上げる。整数に近いものは丸めて、下げた分 × y の幅を右辺から引く
        let mut corr = 0.0;
        let mut out: Vec<(usize, f64)> = Vec::with_capacity(kept.len());
        for &(j, a) in &kept {
            let q = a.abs() / c;
            let r = q.round();
            let kq = if (q - r).abs() <= near(q) { r } else { q.ceil() };
            if kq < q {
                corr += (q - kq + near(q)) * (self.gup[j] - self.glo[j]);
            }
            if kq > 0.0 {
                out.push((j, a.signum() * kq));
            }
        }
        let dq = dd / c;
        let dq = dq - corr - near(dq) - div_tol();
        let rk = dq.ceil();
        if !(rk > 0.0) || !rk.is_finite() || out.is_empty() {
            return None;
        }
        // 元の列の形に戻す: Σ a' x <= K' - rk (整数の和。誤差の上限を足して弱める)
        let mut k2 = 0.0;
        let mut k2abs = 0.0;
        for &(j, a) in &out {
            let v = a * if a > 0.0 { self.gup[j] } else { self.glo[j] };
            k2 += v;
            k2abs += v.abs();
        }
        let e2 = k2 - rk + sum_err(k2abs + rk, out.len());
        Some((out, e2))
    }

    /// 飽和: 溜めの行 `Σ v x <= b` を `Σ |a_j| y_j >= dd` (dd = K − b) と見て、整数の列の係数 `|a_j| > dd` を `dd` に下げる
    /// (`y_j >= 1` なら単独で足り、`y_j = 0` なら変わらない)。大域の境界が有限でない項があれば何もしない。下げた列の数と新しい右辺
    fn saturate(&mut self, p: &MipProblem, b: f64) -> (usize, f64) {
        let mut kk = 0.0;
        let mut kabs = b.abs();
        for &j in &self.nz {
            let a = self.v[j];
            if a == 0.0 {
                continue;
            }
            let g = if a > 0.0 { self.gup[j] } else { self.glo[j] };
            if !g.is_finite() {
                return (0, b);
            }
            kk += a * g;
            kabs += (a * g).abs();
        }
        // 右辺の不足分 (大きめに見積もる = 下げ方を控えめにする)
        let dd = kk - b + sum_err(kabs, self.nz.len());
        if !(dd > 0.0) {
            return (0, b);
        }
        let mut cnt = 0;
        let mut nb = b;
        for i in 0..self.nz.len() {
            let j = self.nz[i];
            let a = self.v[j];
            if !p.is_int[j] || a.abs() <= dd {
                continue;
            }
            let g = if a > 0.0 { self.gup[j] } else { self.glo[j] };
            let na = a.signum() * dd;
            // K が (a − na) g だけ減り、b = K − dd も同じだけ減る
            nb -= (a - na) * g;
            kabs += ((a - na) * g).abs();
            self.v[j] = na;
            cnt += 1;
        }
        if cnt > 0 {
            nb += sum_err(kabs, self.nz.len());
        }
        (cnt, nb)
    }
}

/// 線形の解析の割り算の丸め ([`Work::div_round`]) が、右辺を切り上げる前に引く余裕 (`ENOMOTO_T_LINLEARN_DIV_TOL`、2026-12-27 から既定で
/// [`FEASTOL`]、0 で以前の形)。整数の丸めはどこでもこの余裕を置く (伝播の `propose_upper` など) のに、ここだけ計算の丸め 1e-15 しか見ておらず、
/// 前処理を通って 4e-13 ずれた右辺で 1.00000000000023 を 2 に切り上げ、正しい解を切る行を学んで、解のある問題を実行不能としていた
/// (lp_fuzz_wide の種 9035919、analysis/widecoef_20261224 の 45 節)。
/// 0 でなければ、使う行の誤差 ([`Domain::row_err`]、伝播が緩めているのと同じ量) も右辺に足す
fn div_tol() -> f64 {
    tunable!("ENOMOTO_T_LINLEARN_DIV_TOL", FEASTOL, f64)
}

/// 学習に使う行 `i` の右辺に足す誤差 ([`div_tol`])
fn used_row_err(d: &Domain, i: usize) -> f64 {
    if div_tol() > 0.0 { d.row_err(i) } else { 0.0 }
}

fn binary(p: &MipProblem, j: usize) -> bool {
    p.is_int[j] && p.col_lo[j] >= 0.0 && p.col_up[j] <= 1.0
}

/// 変更 (列 `col`、上限か `upper`、理由 `reason`) の理由の行 `Σ r x <= e` (変更を起こす向き)。遡れなければ None。
/// 節 (同時には成り立たない文字の組、係数 +1 は下限の文字、−1 は上限の文字) は、0-1 の列だけなら Σ (文字) <= 文字の数 − 1 の線形の形にする
fn reason_row(p: &MipProblem, d: &Domain, look: &dyn Fn(i32) -> Option<(Vec<(usize, f64)>, f64)>, col: usize, upper: bool, reason: i32) -> Option<(Vec<(usize, f64)>, f64)> {
    let (rv, e) = if reason >= 0 {
        let r = reason as usize;
        let row = p.rows.get(r)?;
        // `ENOMOTO_MIP_DET1T` の `k` (既定) (LCGBANK の LCG の間だけ): 引いた理由の行の長さ
        crate::ticks::lcg_count(12, row.len() as u64);
        let rp = row.iter().find(|&&(j, _)| j == col)?.1;
        let sign = if upper == (rp > 0.0) { 1.0 } else { -1.0 };
        let e = if sign > 0.0 { p.row_up[r] } else { -p.row_lo[r] } + used_row_err(d, r);
        (row.iter().map(|&(j, a)| (j, sign * a)).collect::<Vec<_>>(), e)
    } else if let Some((c, rhs)) = d.cyc_reason_row(reason) {
        crate::ticks::lcg_count(12, c.len() as u64);
        (c.clone(), *rhs)
    } else if reason == OBJ_REASON || cut_reason_id(reason).is_some() {
        let (c, rhs) = look(reason)?;
        if rhs.is_nan() {
            if !c.iter().all(|&(j, _)| binary(p, j)) {
                return None;
            }
            let nl = c.iter().filter(|&&(_, a)| a > 0.0).count() as f64;
            (c, nl - 1.0)
        } else {
            (c, rhs)
        }
    } else {
        return None;
    };
    if !e.is_finite() {
        return None;
    }
    let a = rv.iter().find(|&&(j, _)| j == col)?.1;
    ((a > 0.0) == upper).then_some((rv, e))
}

/// 段 2 の解析 (RoundingSat・Exact の cutting planes 型の衝突解析を、境界の変更の記録の上で行う):
/// 1. 衝突の制約 `C: Σ c x <= b` (今の境界で余裕が負) から始める。節の矛盾は 0-1 の列なら線形の形にする。
/// 2. `C` の最小活動量を大域の境界より上げている変更のうち、最も深い段で最も新しいもの (列 `x_p`) を、その理由の行 `R` で消す:
///    `R` を弱め (その時点で大域の境界のままの列を、その境界で外す)、`λ = -c_p / r_p > 0` を掛けて足す。余裕が負のままなら採る。
///    負でなくなれば、弱めた `R` を `δ = |r_p|` の MIR で丸めて (列 `p` の係数が 1 の段に近づく) 足し直す。それでも負でなければ節に戻す。
/// 3. 足した後は、c-MIR ([`mir`]、段 1 と同じ δ の選び方) で丸める (破れたままの δ があれば)。
/// 4. 最も深い段の変更が 1 つ、またはその段を外した境界で締めを起こす形になったら止める。遡れない理由の変更は残す。
/// 使う境界は大域の境界 (根の境界と大域の締め) と問題の行・学んだ節・表の行・目的の行 (打ち切り) だけなので、学んだ制約は
/// 打ち切りより良い解について正しい (節と同じ)。足し算の丸め誤差は右辺に足す (列の大きさの上限 × 係数 × 機械イプシロン)
#[allow(clippy::too_many_arguments)]
fn analyze_in(
    ws: &mut Work,
    s2: &mut [u64; s2::N],
    p: &MipProblem,
    d: &Domain,
    start: &ConflictStart,
    look: &dyn Fn(i32) -> Option<(Vec<(usize, f64)>, f64)>,
    max_len: usize,
    obj: (&[(usize, f64)], f64),
) -> Option<(Vec<(usize, f64)>, f64, u32)> {
    let n = p.n;
    let end = d.stack_len();
    // `ENOMOTO_MIP_DET1T` の `k` (既定) (LCGBANK の LCG の間だけ): 下の索引の確保と走査、後片付け (列 × 2 + 記録の長さ × 2)
    crate::ticks::lcg_count(12, (2 * n + 2 * end) as u64);
    if ws.v.len() < n {
        ws.v.resize(n, 0.0);
        ws.on.resize(n, false);
    }
    ws.dec.clear();
    ws.kept.clear();
    // 鍵ごとの数を数えて累積し (off)、位置の順に詰める (at)。詰める間は off[鍵] を次に書く所に使い、後で 1 つずらして戻す
    ws.off.clear();
    ws.off.resize(2 * n + 1, 0);
    for k in 0..end {
        let (j, upper, _, reason) = d.trail_entry(k);
        if j >= n {
            continue;
        }
        if reason == -1 {
            ws.dec.push(k);
        }
        ws.off[2 * j + upper as usize + 1] += 1;
    }
    for key in 0..2 * n {
        ws.off[key + 1] += ws.off[key];
    }
    ws.at.clear();
    ws.at.resize(ws.off[2 * n], NONE);
    for k in 0..end {
        let (j, upper, _, _) = d.trail_entry(k);
        if j < n {
            let key = 2 * j + upper as usize;
            ws.at[ws.off[key]] = k;
            ws.off[key] += 1;
        }
    }
    for key in (1..=2 * n).rev() {
        ws.off[key] = ws.off[key - 1];
    }
    ws.off[0] = 0;
    d.root_bounds_into(&mut ws.glo, &mut ws.gup);
    for j in 0..n {
        ws.glo[j] = ws.glo[j].max(d.global_lo[j]);
        ws.gup[j] = ws.gup[j].min(d.global_up[j]);
    }
    let res = run2(ws, s2, p, d, start, look, max_len, end, obj);
    ws.clear_acc();
    res
}

#[allow(clippy::too_many_arguments)]
fn run2(
    ws: &mut Work,
    s2: &mut [u64; s2::N],
    p: &MipProblem,
    d: &Domain,
    start: &ConflictStart,
    look: &dyn Fn(i32) -> Option<(Vec<(usize, f64)>, f64)>,
    max_len: usize,
    end: usize,
    obj: (&[(usize, f64)], f64),
) -> Option<(Vec<(usize, f64)>, f64, u32)> {
    let tol = |b: f64| 1e-6 * (1.0 + b.abs());
    let eps = f64::EPSILON;
    let mut b = match *start {
        ConflictStart::Src(ConflictSrc::Row(i, true)) => {
            for &(j, a) in &p.rows[i] {
                ws.add(j, a);
            }
            p.row_up[i] + used_row_err(d, i)
        }
        ConflictStart::Src(ConflictSrc::Row(i, false)) => {
            for &(j, a) in &p.rows[i] {
                ws.add(j, -a);
            }
            -p.row_lo[i] + used_row_err(d, i)
        }
        ConflictStart::Src(ConflictSrc::Col(_)) => f64::NAN,
        ConflictStart::Src(ConflictSrc::Cyc(i)) => d.cyc_row(i).map_or(f64::NAN, |(c, r)| {
            c.iter().for_each(|&(j, a)| ws.add(j, a));
            *r
        }),
        ConflictStart::Proof(c, r) => {
            for &(j, a) in c {
                ws.add(j, a);
            }
            r
        }
        ConflictStart::Lits(lits) => {
            let mut nl = 0.0;
            let mut ok = true;
            for &(j, up, v) in lits {
                if !binary(p, j) || (up && v >= 1.0) || (!up && v <= 0.0) {
                    ok = false;
                    break;
                }
                if up {
                    ws.add(j, -1.0);
                } else {
                    ws.add(j, 1.0);
                    nl += 1.0;
                }
            }
            if ok { nl - 1.0 } else { f64::NAN }
        }
    };
    ws.compact();
    if !b.is_finite() || ws.nz.is_empty() || !(ws.acc_slack(d, b, end) < -tol(b)) {
        s2[s2::NO_START] += 1;
        return None;
    }
    let mut pos = end;
    let mut steps = 0usize;
    let mut rel: Vec<(usize, bool)> = Vec::new();
    let mut saved: Vec<(usize, f64)> = Vec::new();
    let mut chk = DlCheck::new();
    loop {
        // 1 歩の手間は今の行の非零の数 (遡る変更の走査。c-MIR の分は [`mir`] の中で見る)
        if chk.past(ws.nz.len() as u64) {
            return None;
        }
        rel.clear();
        for &j in &ws.nz {
            let a = ws.v[j];
            if a != 0.0 {
                if let Some(k) = ws.rel_change(d, j, a, pos) {
                    rel.push(k);
                }
            }
        }
        let Some(&(kmax, _)) = rel.iter().max() else {
            s2[s2::STOP_ROOT] += 1;
            break;
        };
        let lev = ws.dec.partition_point(|&x| x <= kmax);
        if lev == 0 {
            s2[s2::STOP_ROOT] += 1;
            break;
        }
        let lstart = ws.dec[lev - 1];
        let cnt = rel.iter().filter(|&&(k, _)| k >= lstart).count();
        if cnt <= 1 {
            s2[s2::STOP_UIP] += 1;
            break;
        }
        if ws.asserting(d, b, lstart, &rel) {
            s2[s2::STOP_ASSERT] += 1;
            break;
        }
        let Some(&(kstar, _)) = rel.iter().filter(|&&(k, kept)| !kept && k >= lstart).max() else {
            s2[s2::STOP_NOASSERT] += 1;
            return None;
        };
        if ws.nz.len() > max_len {
            s2[s2::STOP_LEN] += 1;
            return None;
        }
        let (col, upper, _, reason) = d.trail_entry(kstar);
        let Some((rv, e0)) = reason_row(p, d, look, col, upper, reason) else {
            ws.kept.insert(kept_key(col, upper), kstar);
            s2[s2::KEPT] += 1;
            continue;
        };
        // 弱める: 位置 kstar の時点で大域の境界のままの列 (列 col のほか) を、その境界で外す (最小活動量は変わらない)
        let mut e = e0;
        let mut eabs = e0.abs();
        let mut rw: Vec<(usize, f64)> = Vec::with_capacity(rv.len());
        for &(j, a) in &rv {
            if a == 0.0 {
                continue;
            }
            if j != col {
                let g = if a > 0.0 { ws.glo[j] } else { ws.gup[j] };
                let c = if a > 0.0 { ws.lo_at(d, j, kstar) } else { ws.up_at(d, j, kstar) };
                if g.is_finite() && c == g {
                    e -= a * g;
                    eabs += (a * g).abs();
                    continue;
                }
            }
            rw.push((j, a));
        }
        e += sum_err(eabs, rv.len());
        let cp = ws.v[col];
        let mut ok = false;
        let dv = div_on();
        // 段 3 では 0: 割り算の丸め、1: そのまま。段 2 では 1: そのまま、2: MIR の丸め
        for attempt in if dv { 0..2 } else { 1..3 } {
            let (r2, e2) = if attempt == 0 {
                let ac = rv.iter().find(|&&(j, _)| j == col).map(|&(_, a)| a.abs()).unwrap_or(0.0);
                let e0e = e0 + sum_err(e0.abs(), rv.len());
                match ws.div_round(p, d, &rv, e0e, ac, kstar, Some(col)) {
                    Some(x) => x,
                    None => continue,
                }
            } else if attempt == 1 {
                (rw.clone(), e)
            } else {
                if !p.is_int[col] {
                    break;
                }
                let wsr = &*ws;
                let gb = |j: usize| (wsr.glo[j], wsr.gup[j]);
                let cur = |j: usize| (wsr.lo_at(d, j, kstar), wsr.up_at(d, j, kstar));
                match mir(p, &rw, e, &gb, &cur, Some(col)) {
                    Some((c, r, _)) => (c, r),
                    None => break,
                }
            };
            let Some(rho) = r2.iter().find(|&&(j, _)| j == col).map(|&(_, a)| a) else { continue };
            let lambda = -cp / rho;
            if !(lambda > 0.0 && lambda.is_finite()) {
                continue;
            }
            saved.clear();
            let mut err = 0.0f64;
            let mut fin = true;
            for &(j, a) in &r2 {
                saved.push((j, if ws.on[j] { ws.v[j] } else { 0.0 }));
                let old = if ws.on[j] { ws.v[j] } else { 0.0 };
                let t = lambda * a;
                ws.add(j, t);
                let m = ws.mag(j);
                if !m.is_finite() {
                    fin = false;
                }
                err += 2.0 * eps * (old.abs() + t.abs()) * m;
            }
            // 列 col の係数は 0 にする (残りの丸めの分も誤差に入れる)
            let resid = ws.v[col];
            err += resid.abs() * ws.mag(col);
            ws.v[col] = 0.0;
            let nb = b + lambda * e2;
            let nb = nb + err + 2.0 * eps * (b.abs() + (lambda * e2).abs());
            let s = if fin && nb.is_finite() { ws.acc_slack(d, nb, kstar) } else { f64::INFINITY };
            if s < -tol(nb) {
                b = nb;
                ok = true;
                s2[[s2::DIV, s2::PLAIN, s2::ROUNDED][attempt]] += 1;
                break;
            }
            // 戻す
            for &(j, old) in saved.iter().rev() {
                ws.v[j] = old;
            }
            ws.v[col] = cp;
        }
        if !ok {
            s2[s2::FAIL_SLACK] += 1;
            return None;
        }
        steps += 1;
        pos = kstar;
        ws.compact();
        if dv {
            let (ns, nb) = ws.saturate(p, b);
            if ns > 0 {
                b = nb;
                s2[s2::SAT] += 1;
            }
            if cdiv_on() {
                // 位置 pos で最小活動量を上げている項の係数の最小で割る
                let g = ws.nz.iter().filter(|&&j| ws.v[j] != 0.0 && ws.rel_change(d, j, ws.v[j], pos).is_some()).map(|&j| ws.v[j].abs()).fold(f64::INFINITY, f64::min);
                if g.is_finite() && g > 1.0 {
                    let coefs: Vec<(usize, f64)> = ws.nz.iter().map(|&j| (j, ws.v[j])).collect();
                    if let Some((c2, b2)) = ws.div_round(p, d, &coefs, b, g, pos, None) {
                        if ws.slack(d, c2.iter().copied(), b2, pos) < -tol(b2) {
                            ws.clear_acc();
                            for &(j, a) in &c2 {
                                ws.add(j, a);
                            }
                            ws.compact();
                            b = b2;
                            s2[s2::CDIV] += 1;
                        }
                    }
                }
            }
        }
        // c-MIR で丸める (位置 pos の時点の境界で破れたままの δ があれば)。観察用 `n` を含む値では丸めない
        if no_cmir() {
            continue;
        }
        let coefs: Vec<(usize, f64)> = ws.nz.iter().map(|&j| (j, ws.v[j])).collect();
        let rounded = {
            let wsr = &*ws;
            let gb = |j: usize| (wsr.glo[j], wsr.gup[j]);
            let cur = |j: usize| (wsr.lo_at(d, j, pos), wsr.up_at(d, j, pos));
            mir(p, &coefs, b, &gb, &cur, None)
        };
        if let Some((c2, b2, _)) = rounded {
            if ws.slack(d, c2.iter().copied(), b2, pos) < -tol(b2) {
                ws.clear_acc();
                for &(j, a) in &c2 {
                    ws.add(j, a);
                }
                ws.compact();
                b = b2;
                s2[s2::CMIR] += 1;
            }
        }
    }
    if steps == 0 {
        s2[s2::NO_STEP] += 1;
        return None;
    }
    // 大域で固定の列を右辺に移す
    let mut coefs: Vec<(usize, f64)> = Vec::with_capacity(ws.nz.len());
    let mut rhs = b;
    let mut rabs = b.abs();
    for &j in &ws.nz {
        let a = ws.v[j];
        if a == 0.0 {
            continue;
        }
        if ws.glo[j] == ws.gup[j] && ws.glo[j].is_finite() {
            rhs -= a * ws.glo[j];
            rabs += (a * ws.glo[j]).abs();
        } else {
            coefs.push((j, a));
        }
    }
    let rhs = rhs + sum_err(rabs, ws.nz.len());
    if coefs.is_empty() || coefs.len() > max_len || !rhs.is_finite() || !(ws.slack(d, coefs.iter().copied(), rhs, end) < -tol(rhs)) {
        s2[s2::DROP] += 1;
        return None;
    }
    // LBD: 最小活動量を上げている変更の段の種類の数
    let mut lv: Vec<usize> = coefs.iter().filter_map(|&(j, a)| ws.rel_change(d, j, a, end)).map(|(k, _)| ws.dec.partition_point(|&x| x <= k)).filter(|&l| l > 0).collect();
    lv.sort_unstable();
    lv.dedup();
    let lbd = lv.len().max(1) as u32;
    s2[s2::OUT] += 1;
    if coefs.iter().all(|&(j, _)| binary(p, j)) {
        let m = coefs.iter().fold(0.0f64, |m, &(_, a)| m.max(a.abs()));
        if coefs.iter().all(|&(_, a)| a.abs() == m) {
            // 文字 (係数が正なら x、負なら 1 − x) の和 <= (rhs + 負の係数の数 m) / m
            let nneg = coefs.iter().filter(|&&(_, a)| a < 0.0).count() as f64;
            let deg = ((rhs + nneg * m) / m + 1e-9).floor();
            if deg >= coefs.len() as f64 - 1.0 {
                s2[s2::CLAUSE_LIKE] += 1;
            } else {
                s2[s2::CARD] += 1;
                // ≥ の形 (Σ 補った文字 >= k) の k = 長さ − deg
                s2[s2::CARD_K] += (coefs.len() as f64 - deg).max(0.0) as u64;
            }
        } else {
            s2[s2::GENERAL] += 1;
        }
    }
    if check_on() {
        check2(ws, p, &coefs, rhs, obj);
    }
    Some((coefs, rhs, lbd))
}

/// 段 2 の診断: デバッグ解が打ち切りより良く、学んだ行の列が大域の境界の中 (整数性も) なら、学んだ行を破らないはず
fn check2(ws: &Work, p: &MipProblem, coefs: &[(usize, f64)], rhs: f64, obj: (&[(usize, f64)], f64)) {
    let g = CHECK_SOL.lock().unwrap();
    let Some(x) = g.as_ref() else { return };
    if x.len() != p.n {
        return;
    }
    let ov: f64 = obj.0.iter().map(|&(j, c)| c * x[j]).sum();
    if !(ov <= obj.1 - 1e-6 * (1.0 + obj.1.abs())) {
        return;
    }
    let inside = |j: usize| x[j] >= ws.glo[j] - 1e-9 && x[j] <= ws.gup[j] + 1e-9 && (!p.is_int[j] || (x[j] - x[j].round()).abs() <= 1e-9);
    if !(0..p.n).all(inside) {
        return;
    }
    let act: f64 = coefs.iter().map(|&(j, a)| a * x[j]).sum();
    CHECK_STATS[0].fetch_add(1, Ordering::Relaxed);
    if act > rhs + 1e-6 * (1.0 + rhs.abs()) {
        CHECK_STATS[1].fetch_add(1, Ordering::Relaxed);
        eprintln!("LINLEARN_CHECK: conflict-learned row cuts off the debug solution: {act:.10e} > {rhs:.10e}, len {}", coefs.len());
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn prob(n: usize, is_int: Vec<bool>, lo: Vec<f64>, up: Vec<f64>) -> MipProblem {
        MipProblem::from_rows(lo, up, vec![0.0; n], 0.0, 1.0, is_int, Vec::new(), Vec::new(), Vec::new())
    }

    /// 0-1 列の行 `-0.6 x0 - 0.6 x1 - 0.6 x2 <= -1` (= x0 + x1 + x2 >= 5/3) を全部 0 の点で強めると、x0 + x1 + x2 >= 2 になる
    #[test]
    fn mir_rounds_up_cardinality() {
        let p = prob(3, vec![true; 3], vec![0.0; 3], vec![1.0; 3]);
        let c = vec![(0, -0.6), (1, -0.6), (2, -0.6)];
        let (lc, lr, v) = strengthen(&p, &c, -1.0, &[0.0; 3], &[0.0; 3]).expect("strengthened");
        assert!(v > 0.0);
        // -x0 - x1 - x2 <= -2
        assert_eq!(lc.len(), 3);
        for &(_, a) in &lc {
            assert_eq!(a, -1.0);
        }
        assert_eq!(lr, -2.0);
    }

    /// 学んだ行が 0-1 の全部の点で、元の行を満たす点を切らないことを確かめる (小さな乱数の行)
    #[test]
    fn mir_valid_on_all_binary_points() {
        let mut s: u64 = 12345;
        let mut rnd = || {
            s = s.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            ((s >> 33) as f64) / ((1u64 << 31) as f64)
        };
        for _ in 0..300 {
            let n = 5;
            let p = prob(n, vec![true; n], vec![0.0; n], vec![1.0; n]);
            let c: Vec<(usize, f64)> = (0..n).map(|j| (j, (rnd() - 0.5) * 4.0)).collect();
            let rhs = (rnd() - 0.7) * 3.0;
            // 今の点: ランダムな 0-1 の点 (固定)
            let pt: Vec<f64> = (0..n).map(|_| if rnd() < 0.5 { 0.0 } else { 1.0 }).collect();
            let Some((lc, lr, _)) = strengthen(&p, &c, rhs, &pt, &pt) else { continue };
            for mask in 0..(1u32 << n) {
                let x: Vec<f64> = (0..n).map(|j| f64::from((mask >> j) & 1)).collect();
                let a0: f64 = c.iter().map(|&(j, a)| a * x[j]).sum();
                let a1: f64 = lc.iter().map(|&(j, a)| a * x[j]).sum();
                if a0 <= rhs {
                    assert!(a1 <= lr + 1e-9, "cut off a feasible point: {c:?} <= {rhs} -> {lc:?} <= {lr}, x {x:?}");
                }
            }
            // 今の点で破れている
            let a1: f64 = lc.iter().map(|&(j, a)| a * pt[j]).sum();
            assert!(a1 > lr);
        }
    }

    /// 連続列を含む行 (整数 2 本と連続 1 本、整数の格子と連続の格子点で確かめる)
    #[test]
    fn mir_valid_mixed() {
        let mut s: u64 = 999;
        let mut rnd = || {
            s = s.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            ((s >> 33) as f64) / ((1u64 << 31) as f64)
        };
        for _ in 0..300 {
            let p = prob(3, vec![true, true, false], vec![0.0, -2.0, 0.0], vec![3.0, 2.0, 5.0]);
            let c = vec![(0, (rnd() - 0.5) * 6.0), (1, (rnd() - 0.5) * 6.0), (2, (rnd() - 0.5) * 2.0)];
            let rhs = (rnd() - 0.5) * 6.0;
            let x0 = (rnd() * 4.0).floor().min(3.0);
            let x1 = (rnd() * 5.0).floor() - 2.0;
            let x2 = rnd() * 5.0;
            let lo = [x0, x1, x2];
            let up = [x0, x1, x2];
            let Some((lc, lr, _)) = strengthen(&p, &c, rhs, &lo, &up) else { continue };
            for a in 0..=3 {
                for b in -2..=2 {
                    for k in 0..=50 {
                        let x = [f64::from(a), f64::from(b), f64::from(k) * 0.1];
                        let a0: f64 = c.iter().map(|&(j, v)| v * x[j]).sum();
                        let a1: f64 = lc.iter().map(|&(j, v)| v * x[j]).sum();
                        if a0 <= rhs {
                            assert!(a1 <= lr + 1e-9, "cut off: {c:?} <= {rhs} -> {lc:?} <= {lr}, x {x:?}");
                        }
                    }
                }
            }
        }
    }
}
