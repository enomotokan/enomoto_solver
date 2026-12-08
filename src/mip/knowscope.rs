//! 知識の有効の範囲の印と、その数え (analysis/knowstore_20261208 の段 0・段 0b)。
//!
//! 印 (`u`): 学んだ節・行・辺・カットが成り立つ範囲。`u` は書いた時点の刈りの上限 (目的の値、定数項を含む最小化の向き、
//! [`super::solver::Solver::prune_limit`] と同じ物差し)。
//! - `u` が無限なら Global (打ち切り値がまだなく、打ち切り値に頼りようがない)。
//! - 有限なら Below(u): 目的値が `u` より良い解でだけ成り立つ。導く途中で打ち切り値に頼ったかは調べず、安全側でこう置く (段 0 の約束:
//!   付け忘れは Below(今の上限))。
//! - Param: 右辺を読むたびに今の打ち切り値から計算し直す行 (双対の証明の `obj`)。どの読み手にも正しい。
//! - Sym・Local は今の数えでは出ない (LCG の中の `spool`・汚れた節は外に出ないので)。
//!
//! 読み手の決まり: 自分の刈りの上限 `l` が `u` 以下 (`l <= u`) なら使ってよい。`l > u` (読み手の方が緩い) の読みを「緩い読み」として数える。
//! 段 0 は数えるだけで、解き方は変えない。段 0b の確かめ ([`keep`]) だけが知識を落とす。
//!
//! 診断 `ENOMOTO_MIP_KNOWSCOPE=1` (既定は切): 外側の求解の終わりに、溜め場所ごとの本数 (印ごと)・読んだ数・緩い読み・確かめで落とした数を
//! `KNOWSCOPE: {...}` として標準エラーへ出す。数えは切のときもしない (原子の足し算もしない)。
//! 段 0b の確かめ `ENOMOTO_MIP_KNOWGUARD` (既定で使う、`=0`・`off` で前の形 (確かめない))。
use std::sync::atomic::{AtomicU64, Ordering};

/// 溜め場所 (数えの行)
#[derive(Clone, Copy)]
pub(crate) enum Store {
    /// 木の衝突の溜め `lit_conflicts` に自分で入れた節 (取り込みは除く)
    TreeLits = 0,
    /// 長さ 1 の節から締めた大域の境界
    LitBound,
    /// `learned2` (長さ 2 の 0-1 の節)
    Learned2,
    /// 根の目的のプロービングが `impl_adj` に入れた含意の辺
    ObjProbeImpl,
    /// 双対の証明・衝突の行の溜め `dual_proofs` (自分で入れたもの)
    DualProof,
    /// カットの溜め `cut_pool` (自分で入れたもの、伝播だけの行は除く)
    CutPool,
    /// 共有の記録から取り込んだ節
    RingLits,
    /// 共有の記録から取り込んだ証明・衝突の行
    RingProof,
    /// 共有の記録から取り込んだカット
    RingCut,
    /// LCG の専用スレッドから木へ渡した節
    LcgOut,
    /// LCG の専用スレッドの「閉じた」印
    LcgClosed,
    /// 再スタートで持ち越す節 (`RESTART_LITS`)
    RestartLits,
    /// 再スタートで持ち越すカット (`RESTART_CUTS`・問題の行にしたカット)
    RestartCuts,
    /// 再スタートで持ち越す長さ 2 の節 (`learned2` → `conflict_edges`・等式の行・SCCEQ)
    RestartEdges,
    /// 前処理のプロービングの衝突の組 (`conflict_edges`)
    ProbeEdges,
    /// 条件つきの下界の溜めから取り出した節・固定 (試作 `ENOMOTO_MIP_REGPROBE` の `l`、[`super::condlb`])
    CondLb,
    /// GAP1 の LP プロービングの子の証明の行から作った節 (試作 `ENOMOTO_MIP_REGPROBE` の `u`)
    Gap1Lits,
}
const NS: usize = 17;
const NAMES: [&str; NS] = [
    "tree_lits", "lit_bound", "learned2", "objprobe_impl", "dual_proof", "cut_pool", "ring_lits", "ring_proof", "ring_cut", "lcg_out", "lcg_closed", "restart_lits", "restart_cuts",
    "restart_edges", "probe_edges", "cond_lb", "gap1_lits",
];

/// 印の種類 (数えの列)
const GLOBAL: usize = 0;
const BELOW: usize = 1;
const PARAM: usize = 2;

/// [溜め場所][Global, Below, Param] の本数、読んだ数、緩い読み、確かめで落とした数
static ADD: [[AtomicU64; 3]; NS] = [const { [const { AtomicU64::new(0) }; 3] }; NS];
static READ: [AtomicU64; NS] = [const { AtomicU64::new(0) }; NS];
static LOOSE: [AtomicU64; NS] = [const { AtomicU64::new(0) }; NS];
static DROP: [AtomicU64; NS] = [const { AtomicU64::new(0) }; NS];
/// 再スタートの数と、そのうち刈りの上限が自分の暫定解と利用者の打ち切り値だけで決まる値より締まっていた数
static RESTARTS: [AtomicU64; 2] = [const { AtomicU64::new(0) }; 2];
/// 再スタートの前処理の支配の固定 (Dom-1 の前提): [DOMCOL (同一の列を含む) の本数, そのうち対称性の表の列, 双対の固定の本数, そのうち対称性の表の列,
/// 固定が当たった動的な orbitope の行のうち、行の一部の列だけに (または値がそろわずに) 当たった数, 行の全部の列に同じ値で当たった数,
/// 同点の固定 (費用 0 の列の双対の固定・DOMCOL) のうち対称性の表の列, 同点の固定だけで数えた「行の一部だけ」の orbitope の行]
/// [8], [9]: [`domsym_filter`] が除いた DOMCOL・双対の固定の数
static DOMSYM: [AtomicU64; 10] = [const { AtomicU64::new(0) }; 10];

/// 診断 `ENOMOTO_MIP_KNOWSCOPE`
pub(crate) fn on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_KNOWSCOPE").is_some_and(|v| !matches!(v, "" | "0" | "off")))
}

/// Dom-1 の備え `ENOMOTO_MIP_DOMSYM` (既定で使う、`=0`・`off` で前の形。README 8 節、利用者の承認): 再スタートの前処理で、同点の支配の固定
/// (費用 0 の列の双対の固定・DOMCOL (同一の列を含む)) を、動的な orbitope の列に当てない
pub(crate) fn domsym_guard_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_def!("ENOMOTO_MIP_DOMSYM", "1").is_some())
}

/// [`domsym_guard_on`] の備え: 再スタートの前処理なら、`fixes` のうち `tie(j)` (同点の支配) で動的な orbitope の列に当たる固定を除く。除いた数を数える
pub(crate) fn domsym_filter(kind: usize, fixes: &mut Vec<(usize, f64)>, tie: impl Fn(usize) -> bool) {
    if fixes.is_empty() || !super::restart_presolve_now() || !domsym_guard_on() {
        return;
    }
    let n = fixes.iter().map(|&(j, _)| j + 1).max().unwrap_or(0);
    let orb = super::orbitope_cols(n);
    if !orb.iter().any(|&b| b) {
        return;
    }
    let before = fixes.len();
    fixes.retain(|&(j, _)| !(orb[j] && (tie(j) || test('d'))));
    if on() {
        DOMSYM[8 + kind].fetch_add((before - fixes.len()) as u64, Ordering::Relaxed);
    }
}

/// 診断 `ENOMOTO_MIP_KNOWSCOPE` の値に `v` があるか (再スタートで落とすカットの印の元を出す)
pub(crate) fn verbose() -> bool {
    on() && env_str!("ENOMOTO_MIP_KNOWSCOPE").is_some_and(|v| v.contains('v'))
}

/// 段 0b の確かめ `ENOMOTO_MIP_KNOWGUARD` (既定で使う)
pub(crate) fn guard_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_def!("ENOMOTO_MIP_KNOWGUARD", "1").is_some())
}

/// 試しの切り替え `ENOMOTO_MIP_KNOWTEST` (既定は切、fuzz 用。解き方を壊して、段 0b の確かめが誤答を防ぐかを見る):
/// - `r`: 木が LCG の専用スレッドの解を受け取らない (LCG の打ち切り値が木より締まった状態を作る)。
/// - `d`: Dom-1 の備え ([`domsym_filter`]) で、全部の支配の固定を同点として扱う (備えが働く道を fuzz で通すため)。
/// - `l`: 再スタートの後の求解に、打ち切り値として引き継ぐものだけで決まる上限 (段 0b の基準) を渡す (共有の最良値などで締まった上限を渡さない)。
pub(crate) fn test(c: char) -> bool {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| env_str!("ENOMOTO_MIP_KNOWTEST").unwrap_or("").to_string()).contains(c)
}

/// 書き手が `n` 本を入れた。`u` は書いた時点の刈りの上限 (無限なら Global)
#[inline]
pub(crate) fn add(s: Store, u: f64, n: u64) {
    if on() && n > 0 {
        ADD[s as usize][if u.is_finite() { BELOW } else { GLOBAL }].fetch_add(n, Ordering::Relaxed);
    }
}

/// 右辺を読むたびに今の打ち切り値から計算し直す行を `n` 本入れた
#[inline]
pub(crate) fn add_param(s: Store, n: u64) {
    if on() && n > 0 {
        ADD[s as usize][PARAM].fetch_add(n, Ordering::Relaxed);
    }
}

/// 印 `u` の知識 `n` 本を、刈りの上限 `l` の読み手が読んだ。読み手の方が緩い (`l > u`) なら緩い読みとして数え、真を返す
#[inline]
pub(crate) fn read(s: Store, u: f64, l: f64, n: u64) -> bool {
    let loose = l > u;
    if on() && n > 0 {
        READ[s as usize].fetch_add(n, Ordering::Relaxed);
        if loose {
            LOOSE[s as usize].fetch_add(n, Ordering::Relaxed);
        }
    }
    loose
}

/// 段 0b の確かめ: 印 `u` の知識を、刈りの上限 `l` の読み手に渡してよいか (`l <= u`、または確かめを切っている)。落とすときは数える
#[inline]
pub(crate) fn keep(s: Store, u: f64, l: f64) -> bool {
    if !guard_on() || l <= u {
        return true;
    }
    if on() {
        DROP[s as usize].fetch_add(1, Ordering::Relaxed);
    }
    false
}

/// 再スタートを 1 回数える (`tighter`: 刈りの上限が、引き継ぐもの (自分の暫定解・利用者の打ち切り値) だけで決まる値より締まっていた)
pub(crate) fn note_restart(tighter: bool) {
    if on() {
        RESTARTS[0].fetch_add(1, Ordering::Relaxed);
        RESTARTS[1].fetch_add(u64::from(tighter), Ordering::Relaxed);
    }
}

/// 再スタートの前処理で、支配の固定 (`kind` 0: DOMCOL、1: 双対の固定) が列 `cols` に当たった。対称性の表 (動的な orbitope・
/// `SYM_LEX_GENS`・`SYM_SST_CHAIN`・orbital fixing の生成元) の列に当たった数も数える (1.4 節の Dom-1 の前提が起きるか)
///
/// `tie(j)`: 列 `j` の固定が同点の支配 (動かしても目的値が変わらない向きの固定。全部の最適解を残す縮約ではなく、代表を選ぶ縮約) か。
/// 費用が 0 でない列の双対の固定と、費用が厳密に安い列による DOMCOL は、どの最適解も満たす (満たさない解は目的値を厳密に良くできる) ので同点ではない
pub(crate) fn dom_fix(kind: usize, n: usize, fixes: &[(usize, f64)], tie: impl Fn(usize) -> bool) {
    if !on() || !super::restart_presolve_now() || fixes.is_empty() {
        return;
    }
    let mask = super::sym_table_cols(n);
    let on_sym = |j: usize| mask.get(j).copied().unwrap_or(false);
    let hit = fixes.iter().filter(|&&(j, _)| on_sym(j)).count() as u64;
    let hit_tie = fixes.iter().filter(|&&(j, _)| on_sym(j) && tie(j)).count() as u64;
    DOMSYM[2 * kind].fetch_add(fixes.len() as u64, Ordering::Relaxed);
    DOMSYM[2 * kind + 1].fetch_add(hit, Ordering::Relaxed);
    DOMSYM[6].fetch_add(hit_tie, Ordering::Relaxed);
    let (partial, full) = super::orbitope_row_hits(fixes);
    DOMSYM[4].fetch_add(partial, Ordering::Relaxed);
    DOMSYM[5].fetch_add(full, Ordering::Relaxed);
    let ties: Vec<(usize, f64)> = fixes.iter().copied().filter(|&(j, _)| tie(j)).collect();
    DOMSYM[7].fetch_add(super::orbitope_row_hits(&ties).0, Ordering::Relaxed);
}

/// 外側の求解の終わり: 数えを 1 行に出して 0 に戻す
pub(crate) fn report() {
    if !on() {
        return;
    }
    let mut parts: Vec<String> = Vec::new();
    for (i, name) in NAMES.iter().enumerate() {
        let a: Vec<u64> = ADD[i].iter().map(|v| v.swap(0, Ordering::Relaxed)).collect();
        let (r, lo, d) = (READ[i].swap(0, Ordering::Relaxed), LOOSE[i].swap(0, Ordering::Relaxed), DROP[i].swap(0, Ordering::Relaxed));
        if a.iter().any(|&v| v > 0) || r > 0 || d > 0 {
            parts.push(format!("\"{name}\": {{\"global\": {}, \"below\": {}, \"param\": {}, \"read\": {r}, \"loose\": {lo}, \"drop\": {d}}}", a[0], a[1], a[2]));
        }
    }
    let rs = [RESTARTS[0].swap(0, Ordering::Relaxed), RESTARTS[1].swap(0, Ordering::Relaxed)];
    parts.push(format!("\"restarts\": [{}, {}]", rs[0], rs[1]));
    let ds: Vec<u64> = DOMSYM.iter().map(|v| v.swap(0, Ordering::Relaxed)).collect();
    if ds.iter().any(|&v| v > 0) {
        parts.push(format!(
            "\"dom_restart\": {{\"domcol\": {}, \"domcol_sym\": {}, \"dualfix\": {}, \"dualfix_sym\": {}, \"orb_rows_partial\": {}, \"orb_rows_full\": {}, \"tie_sym\": {}, \"orb_rows_partial_tie\": {}, \"guard_domcol\": {}, \"guard_dualfix\": {}}}",
            ds[0], ds[1], ds[2], ds[3], ds[4], ds[5], ds[6], ds[7], ds[8], ds[9]
        ));
    }
    eprintln!("KNOWSCOPE: {{{}}}", parts.join(", "));
}
