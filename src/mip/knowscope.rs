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
    /// 条件つきの下界の溜めから取り出した節・固定 (試作 `ENOMOTO_MIP_REGPROBE` の `l`、[`super::condlb`])
    CondLb,
    /// GAP1 の LP プロービングの子の証明の行から作った節 (試作 `ENOMOTO_MIP_REGPROBE` の `u`)
    Gap1Lits,
}
const NS: usize = 16;
const NAMES: [&str; NS] = [
    "tree_lits", "lit_bound", "learned2", "objprobe_impl", "dual_proof", "cut_pool", "ring_lits", "ring_proof", "ring_cut", "lcg_out", "lcg_closed", "restart_lits", "restart_cuts",
    "restart_edges", "cond_lb", "gap1_lits",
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

/// `ENOMOTO_MIP_KNOWROOT` (既定で使う、`0`・`off` で前の形。analysis/knowclose_20270102 の 5.1 節): 1 スレッドの根の LP の合間の LCG
/// (`with_root_lp_lcg`) の節と閉じた印にも、段 0b の確かめ ([`keep`]) を通す
pub(crate) fn root_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_def!("ENOMOTO_MIP_KNOWROOT", "1").is_some())
}

/// 試しの切り替え `ENOMOTO_MIP_KNOWTEST` (既定は切、fuzz 用。解き方を壊して、段 0b の確かめが誤答を防ぐかを見る):
/// - `r`: 木が LCG の専用スレッドの解を受け取らない (LCG の打ち切り値が木より締まった状態を作る)。
/// - `q`: 木が根の LP の合間の LCG (`with_root_lp_lcg`) の解を受け取らない (`r` と同じ形を 1 スレッドで作る)。
/// - `d`: Dom-1 の備え ([`domsym_filter`]) で、全部の支配の固定を同点として扱う (備えが働く道を fuzz で通すため)。
/// - `l`: 再スタートの後の求解に、打ち切り値として引き継ぐものだけで決まる上限 (段 0b の基準) を渡す (共有の最良値などで締まった上限を渡さない)。
pub(crate) fn test(c: char) -> bool {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| env_str!("ENOMOTO_MIP_KNOWTEST").unwrap_or("").to_string()).contains(c)
}

/// `ENOMOTO_MIP_KNOWCLOSE` (試作、既定は切。analysis/knowclose_20270102): LCG の専用スレッドの節と閉じた印を、木が丸めの差で捨てないようにする。
/// `1` は `oglb` の全部。文字で一部だけ選べる (切り分け用):
/// - `o`: 印と木の刈りの上限を、どちらも定数項を除いた値で比べる (足し引きの丸めで `u` が 1 ulp 下がるのを避ける)。
/// - `g`: LCG 自身の解の打ち切り値は、許容ギャップを引かない値にする ([`super::lcgthread::Rule::own`])。木がその解を受け取れば、ギャップを
///   引いた値は木の側から届く。LCG の打ち切り値の最小は木の値そのものになり、印が木の上限を下回らない。
/// - `l`: 目的値の格子の上で同じ範囲を言う上限どうしは同じとみなす ([`same_lattice`])。
/// - `b`: 閉じた印がそれでも木の上限に届かない (木が LCG の解を断った、研磨でギャップより大きく上がった) とき、「`u` より良い解はない」を大域の
///   下界 `u` として受け取る (終わりにはしない)。
/// - `d`: 診断。木が LCG の解・節・閉じた印を読むたびに、両方の打ち切り値と暫定解の値を `KNOWCLOSE ...` の行に出す (動きは変えない)
pub(crate) fn close_has(c: char) -> bool {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| env_str!("ENOMOTO_MIP_KNOWCLOSE").filter(|v| !matches!(*v, "" | "0" | "off")).map_or(String::new(), |v| v.replace('1', "oglb"))).contains(c)
}

/// `ENOMOTO_MIP_KNOWEND` (試作、既定は切。analysis/knowclose_20270102 の 7 節): LCG の専用スレッドの締め方は変えず、閉じた印を受け取る所だけを直す
/// (閉じた印の出ない求解の道筋は変わらない)。`1` は `oltb` の全部。`o`・`l`・`b` は [`close_has`] と同じ意味で、閉じた印だけに使う (節には使わない):
/// - `t`: 印 `u` と暫定解の差が、許容ギャップに「同じ値」とみなす幅を足した内 ([`end_within`]) なら、そこで終える。報告する下界は `u` で抑える
pub(crate) fn end_has(c: char) -> bool {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| env_str!("ENOMOTO_MIP_KNOWEND").filter(|v| !matches!(*v, "" | "0" | "off")).map_or(String::new(), |v| v.replace('1', "oltb"))).contains(c)
}

/// 「`u` より良い解はない」の下で、値 `z` の暫定解を最適と言ってよいか: `z - u <= 許容ギャップ + 1e-9 max(1, |z|)`。
///
/// 真の最適値 `z*` は `u` 以上なので、真なら `z - z* <= 許容ギャップ + 1e-9 max(1, |z|)`。足した幅は、格子のない目的で「厳密に良い」とみなす
/// 幅 ([`super::solver::prune_limit_of`]) と、返す値どうしを同じとみなす幅 (`closed_bound`・`shared_missed`) そのもので、値の計算の誤差
/// (LCG の値と研磨した値の差) より細かい区別をしない所。許容ギャップの取り方は刈りの上限と同じ
pub(crate) fn end_within(u: f64, z: f64, rel_gap: f64, abs_gap: f64) -> bool {
    let a = z.abs().max(1.0);
    u.is_finite() && z.is_finite() && z - u <= (rel_gap * a).max(abs_gap) + 1e-9 * a
}

/// 目的値の取りうる範囲 `base + k s + [m, mm]` (k は整数、[`super::solver::ObjLat`]) のどれも `[u, l)` に掛からないか。
///
/// 掛からなければ「`u` より良い解だけで成り立つ」知識は「`l` より良い解だけで成り立つ」知識でもある: `l` より良い解があれば範囲に乗る値のものが
/// あり、その値は `[u, l)` に入らないので `u` より小さい
pub(crate) fn same_lattice(u: f64, l: f64, s: f64, base: f64, m: f64, mm: f64) -> bool {
    if !(u.is_finite() && l.is_finite() && s > 0.0 && u < l) {
        return false;
    }
    // 右端が u 以上の最初の範囲の左端が、l 以上か
    let k = ((u - base - mm) / s).ceil();
    k.is_finite() && base + k * s + mm >= u && base + (k - 1.0) * s + mm < u && base + k * s + m >= l
}

pub(crate) fn close_diag() -> bool {
    close_has('d')
}

/// 診断の行の数 (有限でなければ `null`)
pub(crate) fn num(v: Option<f64>) -> String {
    v.filter(|v| v.is_finite()).map_or("null".into(), |v| format!("{v:.17e}"))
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

#[cfg(test)]
mod tests {
    use super::{end_within, same_lattice};

    /// istanbul・rd で捨てていた印 (差は丸めだけ) は通し、本当に差の残る印・解のない側は通さない
    #[test]
    fn end_within_cases() {
        for (zl, zt) in [(204.08174920794153, 204.08174924146223), (165395.27529516275, 165395.2752951636)] {
            let u = zl - 1e-4 * zl;
            assert!(u < zt - 1e-4 * zt);
            assert!(end_within(u, zt, 1e-4, 1e-9));
            // 暫定解がギャップの 1/1000 でも余分に離れていれば通さない
            assert!(!end_within(u, zt + 1e-7 * zt, 1e-4, 1e-9));
        }
        assert!(!end_within(f64::NEG_INFINITY, 1.0, 1e-4, 1e-9));
        assert!(!end_within(1.0, f64::INFINITY, 1e-4, 1e-9));
    }

    #[test]
    fn same_lattice_cases() {
        // 刻み 1: 99 のわずかに上の上限どうしは同じ (99 までの解を除いた後の次の値は 100)
        assert!(same_lattice(99.0001, 99.000100001, 1.0, 0.0, 0.0, 0.0));
        assert!(same_lattice(99.0001, 100.0, 1.0, 0.0, 0.0, 0.0));
        // 100 の解が残る
        assert!(!same_lattice(99.0001, 100.0001, 1.0, 0.0, 0.0, 0.0));
        // 格子の点ちょうど: u = 99 の知識は値 99 の解に何も言わない
        assert!(!same_lattice(99.0, 99.0001, 1.0, 0.0, 0.0, 0.0));
        // 幅のある範囲 [k + 0.1, k + 0.3]
        assert!(same_lattice(5.35, 6.05, 1.0, 0.0, 0.1, 0.3));
        assert!(!same_lattice(5.25, 5.35, 1.0, 0.0, 0.1, 0.3));
        assert!(!same_lattice(5.35, 6.2, 1.0, 0.0, 0.1, 0.3));
        // 負の値と定数項
        assert!(same_lattice(-19.99, -19.98, 1.0, 0.0, 0.0, 0.0));
        assert!(!same_lattice(-20.1, -19.98, 1.0, 0.0, 0.0, 0.0));
        assert!(same_lattice(0.26, 0.74, 0.5, 0.25, 0.0, 0.0));
        // 暫定解がない・上限が逆・刻みが丸めより小さい
        assert!(!same_lattice(f64::INFINITY, f64::INFINITY, 1.0, 0.0, 0.0, 0.0));
        assert!(!same_lattice(2.0, 1.0, 1.0, 0.0, 0.0, 0.0));
        assert!(!same_lattice(1e16, 1e16 + 4.0, 1e-3, 0.0, 0.0, 0.0));
    }

    /// 乱数で、定義 (範囲を端から調べる) と一致する
    #[test]
    fn same_lattice_matches_enumeration() {
        let mut r = 7u64;
        let mut next = || {
            r = r.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (r >> 40) as i64
        };
        for _ in 0..20000 {
            // 全部 1/8 の倍数にして丸めをなくす
            let s = (next() % 24 + 1) as f64;
            let w = (next() % s as i64) as f64;
            let (base, m) = ((next() % 50 - 25) as f64, (next() % 9 - 4) as f64);
            let u = (next() % 200 - 100) as f64;
            let l = u + (next() % 30 + 1) as f64;
            let hit = (-300..300).any(|k| {
                let (a, b) = (base + k as f64 * s + m, base + k as f64 * s + m + w);
                b >= u && a < l
            });
            let e = 0.125;
            assert_eq!(same_lattice(u * e, l * e, s * e, base * e, m * e, (m + w) * e), !hit, "u {u} l {l} s {s} w {w} base {base} m {m}");
        }
    }
}
