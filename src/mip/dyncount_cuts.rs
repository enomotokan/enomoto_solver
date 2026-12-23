//! 診断 `ENOMOTO_MIP_DYNCOUNT=1` のカットの部 (analysis/dynparam_20261223/sweep_cuts.md): カットの決め打ちの値ごとに、「判定した回」と
//! 「値を半分・2 倍にしたら判断が変わる回」を数え、`solve_mip` の終わりに `DYNCUTS {...}` の 1 行を出す。
//!
//! 数え方は 2 つ。
//! - 印 ([`mark`]・[`tally`]): 値を使う所で、上限・閾値が半分・2 倍なら判断が変わりうるかをその場の数から決める。
//! - 影 ([`with`]): 分離の前に写した状態から、値だけを半分・2 倍にして同じ点の分離・選びを回し直し、候補・採ったカットの集合が本物と
//!   違うかを見る ([`super::separation`] の `dcc_*`)。印で変わりえない側は回さない。終わったら分離の状態・乱数・手間の時計を戻すので
//!   道筋は変わらない (壁時計は延びるので、影の時間に上限を置く)。1 スレッドの主の根・主の木だけ。

use std::cell::Cell;
use std::sync::atomic::{AtomicU64, Ordering::Relaxed};

/// 値の数
pub(crate) const NK: usize = 44;

pub(crate) const NAMES: [&str; NK] = [
    // 影で見る値 (分離)
    "GEN_TOP3_N", "CLIQUE_MAX", "PATH_STARTS", "PATH_AGG_MAX_LEN", "PATH_AGG_MAX_ROW_LEN", "NODE_FC_PATH_STARTS", "MCF_MAX_AGGS", "MCF_CLUSTERS", "MCF_MAX_CUTS",
    "NODE_TAB_ROWS", "ZH_MIN_VIOL", "MUSHAGG_COLS", "MUSHAGG_ROWS", "MUSHAGG_PAIRS", "CMIR_NDELTA", "CMIR_NDIV", "CMIRDELTA_NK", "CMIRDELTA_N", "CMIRDELTA_QMAX",
    "W_OBJPAR", "W_INTSUP",
    // 影で見る値 (選びだけ)
    "ROOT_CUT_HIGHS_MAX_CUTS", "CUTSEL_HIGHS_MAXPAR", "CUTSEL_FC_MIN_REL", "CUTSEL_FC_MAXPAR",
    // 影で見る値 (MPSEP・ノードの長さ)
    "MPSEP_P0", "MPSEP_NV", "MPSEP_EXTRA", "MPSEP_MAXPAR", "NODE_CUT_MAXLEN_MIN", "NODE_CUT_MAXLEN_DIV",
    // その場の数だけで決まる値
    "MPSEP_STALL_EPS", "MPSEP_GATE_K", "MPSEP_GATE_R", "CLIQUE_EXTEND_MIN_FRAC", "CLIQUE_EXTEND_MAX", "STALL_NFRAC", "LP_FAILS", "NODE_CUT_ADAPT_DENSITY",
    "TREE_SEP_DENSITY_COLS", "POOL_ROUNDS", "D2B_AGE", "VBLIFT_PAIRS",
    // 裏のカット (4 スレッドだけ)
    "BG_CUTS_STALL",
];

pub(crate) const TOP3_N: usize = 0;
pub(crate) const CLIQUE_MAX: usize = 1;
pub(crate) const PATH_STARTS: usize = 2;
pub(crate) const PATH_LEN: usize = 3;
pub(crate) const PATH_ROW_LEN: usize = 4;
pub(crate) const NODE_FC_STARTS: usize = 5;
pub(crate) const MCF_AGGS: usize = 6;
pub(crate) const MCF_CLUSTERS: usize = 7;
pub(crate) const MCF_CUTS: usize = 8;
pub(crate) const NODE_TAB_ROWS: usize = 9;
pub(crate) const ZH_VIOL: usize = 10;
pub(crate) const MUSH_COLS: usize = 11;
pub(crate) const MUSH_ROWS: usize = 12;
pub(crate) const MUSH_PAIRS: usize = 13;
pub(crate) const CMIR_NDELTA: usize = 14;
pub(crate) const CMIR_NDIV: usize = 15;
pub(crate) const CD_NK: usize = 16;
pub(crate) const CD_N: usize = 17;
pub(crate) const CD_QMAX: usize = 18;
pub(crate) const W_OBJPAR: usize = 19;
pub(crate) const W_INTSUP: usize = 20;
/// 分離の影で回す値の数 (0 からここまで)
pub(crate) const NSEP: usize = 21;
pub(crate) const HMAX_CUTS: usize = 21;
pub(crate) const HMAXPAR: usize = 22;
pub(crate) const FC_MIN_REL: usize = 23;
pub(crate) const FC_MAXPAR: usize = 24;
pub(crate) const MP_P0: usize = 25;
pub(crate) const MP_NV: usize = 26;
pub(crate) const MP_EXTRA: usize = 27;
pub(crate) const MP_MAXPAR: usize = 28;
pub(crate) const MAXLEN_MIN: usize = 29;
pub(crate) const MAXLEN_DIV: usize = 30;
pub(crate) const MP_STALL_EPS: usize = 31;
pub(crate) const MP_GATE_K: usize = 32;
pub(crate) const MP_GATE_R: usize = 33;
pub(crate) const CLQEXT_FRAC: usize = 34;
pub(crate) const CLQEXT_MAX: usize = 35;
pub(crate) const STALL_NFRAC: usize = 36;
pub(crate) const LP_FAILS: usize = 37;
pub(crate) const NCA_DENSITY: usize = 38;
pub(crate) const TS_DENSITY_COLS: usize = 39;
pub(crate) const POOL_ROUNDS: usize = 40;
pub(crate) const D2B_AGE: usize = 41;
pub(crate) const VBLIFT_PAIRS: usize = 42;
pub(crate) const BG_STALL: usize = 43;

/// 印: [判定した回, 半分なら変わりうる回, 2 倍なら変わりうる回]。根 (0) と木 (1) を分ける
static M: [[[AtomicU64; 3]; NK]; 2] = [const { [const { [const { AtomicU64::new(0) }; 3] }; NK] }; 2];
/// 影: 半分 (0)・2 倍 (1) ごとの [回した回, 候補の集合が違った回, 採ったカットの集合が違った回, 採ったカットの違いの割合の和 × 1e6,
/// 影の分離の手間 ÷ 本物の手間の和 × 1e3]。違いの割合 = 対称差 ÷ 和集合
static S: [[[[AtomicU64; 5]; 2]; NK]; 2] = [const { [const { [const { [const { AtomicU64::new(0) }; 5] }; 2] }; NK] }; 2];
/// 全体: 根・木ごとの [分離のラウンド, 影を回したラウンド, 時間の上限で影を飛ばした数, 値を変えない影が本物と同じだった回, 違った回, 影の時間 ns]
static G: [[AtomicU64; 6]; 2] = [const { [const { AtomicU64::new(0) }; 6] }; 2];

thread_local! {
    /// 上書きする値の番号と倍率 (番号が [`NK`] なら上書きしない)
    static OV: Cell<(usize, f64)> = const { Cell::new((NK, 1.0)) };
    static SHADOW: Cell<bool> = const { Cell::new(false) };
    /// 本物の分離 1 回の印 (ビット 0: 判定した、1: 半分で変わりうる、2: 2 倍で変わりうる)。`REC` が真の間だけ付ける
    static REC: Cell<bool> = const { Cell::new(false) };
    static MARKS: Cell<[u8; NK]> = const { Cell::new([0; NK]) };
}

/// 倍率を掛けられる値。整数は切り捨て (下限 1)
pub(crate) trait Scale: Copy {
    fn scale(self, m: f64) -> Self;
}
impl Scale for usize {
    fn scale(self, m: f64) -> Self {
        ((self as f64 * m) as usize).max(1)
    }
}
impl Scale for i64 {
    fn scale(self, m: f64) -> Self {
        ((self as f64 * m) as i64).max(1)
    }
}
impl Scale for f64 {
    fn scale(self, m: f64) -> Self {
        self * m
    }
}

/// 値 `k` を使う所で包む: 影がこの値を回している間だけ倍率を掛ける
#[inline]
pub(crate) fn val<T: Scale>(k: usize, v: T) -> T {
    let (o, m) = OV.with(|c| c.get());
    if o == k { v.scale(m) } else { v }
}

/// 影を回している間か (間は [`super::dyncount::on`] を偽にして、既存の数えを止める)
#[inline]
pub(crate) fn in_shadow() -> bool {
    SHADOW.with(|c| c.get())
}

/// 値 `k` を `m` 倍にして `f` を回す (`k` が [`NK`] なら何も変えない)。間は影とみなす
pub(crate) fn with<R>(k: usize, m: f64, f: impl FnOnce() -> R) -> R {
    let (o, s) = (OV.with(|c| c.replace((k, m))), SHADOW.with(|c| c.replace(true)));
    let r = f();
    OV.with(|c| c.set(o));
    SHADOW.with(|c| c.set(s));
    r
}

/// 本物の分離の印を取り始める
pub(crate) fn rec_begin() {
    MARKS.with(|c| c.set([0; NK]));
    REC.with(|c| c.set(true));
}

/// 印を取り終える
pub(crate) fn rec_end() -> [u8; NK] {
    REC.with(|c| c.set(false));
    MARKS.with(|c| c.get())
}

/// 分離の中で値 `k` を使った (`half`・`dbl`: 半分・2 倍なら変わりうる)
#[inline]
pub(crate) fn mark(k: usize, half: bool, dbl: bool) {
    if REC.with(|c| c.get()) && !in_shadow() {
        MARKS.with(|c| {
            let mut a = c.get();
            a[k] |= 1 | (half as u8) << 1 | (dbl as u8) << 2;
            c.set(a);
        });
    }
}

/// 印を取っているか (印のためだけの計算をするか)
#[inline]
pub(crate) fn recording() -> bool {
    REC.with(|c| c.get()) && !in_shadow()
}

/// 1 ラウンド分の印を足す
pub(crate) fn add_marks(node: bool, a: &[u8; NK]) {
    for (k, &b) in a.iter().enumerate() {
        for (i, t) in M[node as usize][k].iter().enumerate() {
            t.fetch_add((b >> i & 1) as u64, Relaxed);
        }
    }
}

/// 分離の外の判定を直に数える (主の求解だけ。サブ MIP のスレッド・影の間は数えない)
#[inline]
pub(crate) fn tally(k: usize, node: bool, half: bool, dbl: bool) {
    if super::dyncount::on() && !super::solver::in_submip_thread() {
        let t = &M[node as usize][k];
        t[0].fetch_add(1, Relaxed);
        t[1].fetch_add(half as u64, Relaxed);
        t[2].fetch_add(dbl as u64, Relaxed);
    }
}

/// [`tally`] の、裏のカットのスレッドの判定の版 (主の根の数えに入れる)
pub(crate) fn tally_bg(k: usize, half: bool, dbl: bool) {
    if super::dyncount::on() {
        let t = &M[0][k];
        t[0].fetch_add(1, Relaxed);
        t[1].fetch_add(half as u64, Relaxed);
        t[2].fetch_add(dbl as u64, Relaxed);
    }
}

/// 影 1 回の結果を足す。`base`・`alt` は採ったカットの指紋
pub(crate) fn shadow_result(node: bool, k: usize, side: usize, cand_diff: bool, base: &[u64], alt: &[u64], work: f64) {
    let (a, b): (std::collections::HashSet<u64>, std::collections::HashSet<u64>) = (base.iter().copied().collect(), alt.iter().copied().collect());
    let inter = a.intersection(&b).count();
    let uni = a.len() + b.len() - inter;
    let t = &S[node as usize][k][side];
    t[0].fetch_add(1, Relaxed);
    t[1].fetch_add(cand_diff as u64, Relaxed);
    if uni > inter {
        t[2].fetch_add(1, Relaxed);
        t[3].fetch_add(((uni - inter) as f64 / uni as f64 * 1e6) as u64, Relaxed);
    }
    t[4].fetch_add((work.clamp(0.0, 1e6) * 1e3) as u64, Relaxed);
}

pub(crate) const G_ROUND: usize = 0;
pub(crate) const G_SHADOW: usize = 1;
pub(crate) const G_SKIP: usize = 2;
pub(crate) const G_SAME: usize = 3;
pub(crate) const G_DIFF: usize = 4;
pub(crate) const G_NS: usize = 5;

pub(crate) fn g_add(node: bool, i: usize, v: u64) -> u64 {
    G[node as usize][i].fetch_add(v, Relaxed)
}

/// 影の時間が上限 (`ENOMOTO_T_MIP_DYNCUTS_SECS`、根は既定 30 秒、木はその半分) を越えたか
pub(crate) fn over_budget(node: bool) -> bool {
    let s = tunable!("ENOMOTO_T_MIP_DYNCUTS_SECS", 30.0, f64) * if node { 0.5 } else { 1.0 };
    G[node as usize][G_NS].load(Relaxed) as f64 > s * 1e9
}

/// `solve_mip` の終わりの 1 行 (切なら None)。出した後は 0 に戻す
pub(crate) fn line() -> Option<String> {
    if !super::dyncount::on() {
        return None;
    }
    let list = |v: Vec<u64>| format!("[{}]", v.iter().map(|x| x.to_string()).collect::<Vec<_>>().join(","));
    let mut out: Vec<String> = Vec::new();
    for (w, name) in ["root", "node"].iter().enumerate() {
        let g = list(G[w].iter().map(|c| c.swap(0, Relaxed)).collect());
        let mut ks: Vec<String> = Vec::new();
        for k in 0..NK {
            let m: Vec<u64> = M[w][k].iter().map(|c| c.swap(0, Relaxed)).collect();
            let s: Vec<Vec<u64>> = S[w][k].iter().map(|t| t.iter().map(|c| c.swap(0, Relaxed)).collect()).collect();
            if m[0] > 0 || s.iter().any(|t| t[0] > 0) {
                ks.push(format!("\"{}\":{{\"m\":{},\"h\":{},\"d\":{}}}", NAMES[k], list(m), list(s[0].clone()), list(s[1].clone())));
            }
        }
        out.push(format!("\"{name}\":{{\"g\":{g},\"k\":{{{}}}}}", ks.join(",")));
    }
    Some(format!("DYNCUTS {{{}}}", out.join(",")))
}

/// `DYNCOUNT {...}` の 1 行に並べる表 (領域の受け口)。この領域は影の結果を別の行 (`DYNCUTS`、[`line`]) に出すので空
pub(crate) static T: super::dyncount::Table<0> = super::dyncount::Table::new([]);

/// 確かめ用 `ENOMOTO_MIP_DYNCUTS_TK=1`: 場所の名前と手間の種類ごとの生の数を `DYNTK` の行で出す (数えなし・ありの両方で出し、影の手間の漏れを探す)
pub(crate) fn tk(at: &str) {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    if *V.get_or_init(|| env_str!("ENOMOTO_MIP_DYNCUTS_TK").is_some_and(|v| v != "0")) {
        eprintln!("DYNTK {at} {:?} {:?} {:?} {}", crate::ticks::raw_parts(), crate::ticks::lcg_raw(), crate::ticks::lcg_raw_all(), crate::ticks::total());
    }
}
