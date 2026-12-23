//! 診断 `ENOMOTO_MIP_DYNCOUNT=1` ([`super::dyncount`]) の領域「分枝・ノード選び・潜り」「伝播・LCG・節の共有」の分 (analysis/dynparam_20261223/sweep_branch.md)。
//! 値ごとに [判定した回, 値が半分なら判断が変わる回, 値が 2 倍なら判断が変わる回] を数え、`DYNCOUNT {...}` の行に `b_<名前>_j`・`_h`・`_d` で足す。
//! 「変わる」は、その時の状態で値だけを変えた 1 次の見積もり (変えた後の道筋の違いは見ない)。道筋・手間の時計は変えない。サブ MIP の中は数えない。
//!
//! 分枝の点数の重みは閾値でないので、選びの終わりに候補の点数を付け直し、選ぶ列が変わった回を数える ([`Solver::dcb_select`])。

use super::dyncount::on;
use super::lp_api::MipLp;
use super::solver::Solver;
use std::sync::atomic::{AtomicU64, Ordering::Relaxed};

/// 数える値。並びは [`NAMES`] の添字
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
#[repr(u8)]
#[rustfmt::skip]
pub(crate) enum K {
    // 分枝の点数 (選ぶ列が変わった回)。前の 10 個は [`super::pseudocost::Pseudocost::dcb`] で値を変える
    MinRel, Avg1, PsFloor, SFloor, InfW, CutW, DynW, RampW, WProd, Bump,
    // 点数の外で重みを決める値 (衝突の重み w・退化の重みを付け直す)
    RampMid, RampS, RampWin, RampEma, DegMid, DegSlope,
    // 子の向き
    MinRelDir, Avg1Dir,
    // 強分枝の入り切り・解き直し、HiGHS 式の衝突の点数の入り切り
    SbDeg, SbRatio, SbBdchg, RampHcs,
    // ノード選び・潜り
    BbEvery, EstW, PlungeNodes, PlungeDepth, PlungeQuot, SiblingQuot,
    // 根の被約費用の行 (`RCSTRONG` の `k`)
    RcsFrac, RcsMax,
    // 伝播
    FixPasses, FixmoreRounds, GobjPasses,
    // 衝突解析・証明
    ConfSet, RecMin, ConfMaxLen, ConfRowLen, ProofDens, LitBudget,
    // LCG
    Luby, Vsids, PoolCap,
    // 4 スレッドだけ
    TreeStart, TreeHold, TreeSync, TreePcSync, TreeLocalCap, TreeBalEvery, TreeBalQ, TreeDonate, TreeLearned, TreeProofUses,
}

const N: usize = K::TreeProofUses as usize + 1;

#[rustfmt::skip]
const NAMES: [&str; N] = [
    "minrel", "avg1", "psfloor", "sfloor", "infw", "cutw", "dynw", "rampw", "wprod", "bump",
    "rampmid", "ramps", "rampwin", "rampema", "degmid", "degslope",
    "minrel_dir", "avg1_dir",
    "sbdeg", "sbratio", "sbbdchg", "ramphcs",
    "bbevery", "estw", "plunge_nodes", "plunge_depth", "plunge_quot", "sibling_quot",
    "rcsfrac", "rcsmax",
    "fixpasses", "fixmore", "gobj",
    "confset", "recmin", "confmaxlen", "confrowlen", "proofdens", "litbudget",
    "luby", "vsids", "poolcap",
    "t_start", "t_hold", "t_sync", "t_pcsync", "t_localcap", "t_balevery", "t_balq", "t_donate", "t_learned", "t_proofuses",
];

static C: [[AtomicU64; 3]; N] = [const { [const { AtomicU64::new(0) }; 3] }; N];
/// 数えの確かめ: [付け直した選び (強分枝なし), そのうち付け直した 1 位が本当に選んだ列と違う, 同じ (強分枝あり), 違う]
/// 5 つ目からは強分枝ありの違いの内訳: [測った時の点数・選びの始めの擬似費用の点数で並べ直せば選んだ列が 1 位, それでも 1 位は測っていない候補, そのほか]
static CHECK: [AtomicU64; 7] = [const { AtomicU64::new(0) }; 7];

/// `k` の判定を 1 回足す (半分・2 倍で判断が変わるか)。呼ぶ側で [`on`] と主の木かを見る
#[inline]
pub(crate) fn rec(k: K, half: bool, dbl: bool) {
    let c = &C[k as usize];
    c[0].fetch_add(1, Relaxed);
    c[1].fetch_add(half as u64, Relaxed);
    c[2].fetch_add(dbl as u64, Relaxed);
}

/// 3 つの数を直に足す
#[inline]
pub(crate) fn add3(k: K, v: [u64; 3]) {
    for (c, x) in C[k as usize].iter().zip(v) {
        c.fetch_add(x, Relaxed);
    }
}

/// [`rec`] の、切とサブ MIP のスレッドでは何もしない形
#[inline]
pub(crate) fn rec_main(k: K, half: bool, dbl: bool) {
    if main_on() {
        rec(k, half, dbl);
    }
}

/// 数えるか (入で、サブ MIP のスレッドでない)
#[inline]
pub(crate) fn main_on() -> bool {
    on() && !super::solver::in_submip_thread()
}

/// 受け口 ([`super::dyncount::line`]) から呼ばれる、この領域の数え ([`C`]・[`CHECK`])。1 値に 3 つの数を持つので [`super::dyncount::Table`] と同じ口だけ合わせる
pub(crate) struct Counts;

pub(crate) static T: Counts = Counts;

impl Counts {
    /// 出力の項を足し、0 に戻す
    pub(crate) fn take(&self, out: &mut Vec<String>) {
        for (n, c) in NAMES.iter().zip(C.iter()) {
            for (s, x) in ["j", "h", "d"].iter().zip(c.iter()) {
                out.push(format!("\"b_{n}_{s}\":{}", x.swap(0, Relaxed)));
            }
        }
        for (n, c) in ["b_chk_nosb", "b_chk_nosb_diff", "b_chk_sb", "b_chk_sb_diff", "b_chk_sb_time", "b_chk_sb_unmeas", "b_chk_sb_other"].iter().zip(CHECK.iter()) {
            out.push(format!("\"{n}\":{}", c.swap(0, Relaxed)));
        }
    }
}

/// 衝突の点数の影 (`bump_conflict_scaled` の 1.02 の増しが 1.01・1.04 のとき、[`super::pseudocost`])
#[derive(Clone)]
pub(crate) struct ConfShadow {
    pub(crate) g: f64,
    pub(crate) inc: f64,
    pub(crate) total: f64,
    pub(crate) c: [Vec<f64>; 2],
}

impl ConfShadow {
    pub(crate) fn pair(n: usize) -> Box<[ConfShadow; 2]> {
        Box::new([1.01, 1.04].map(|g| ConfShadow { g, inc: 1.0, total: 0.0, c: [vec![0.0; n], vec![0.0; n]] }))
    }

    /// 1 回の解析の分を足す (`f` は 1 列あたりの倍率)
    pub(crate) fn bump(&mut self, it: impl Iterator<Item = (usize, bool)>, f: f64) {
        self.inc *= self.g;
        let inc = self.inc * f;
        for (j, upper) in it {
            self.c[(!upper) as usize][j] += inc;
            self.total += inc;
        }
        if self.inc > 1e100 {
            self.c.iter_mut().flatten().for_each(|v| *v *= 1e-100);
            self.inc *= 1e-100;
            self.total *= 1e-100;
        }
    }
}

/// 衝突の重みの窓の影 (`CW_DYN_WINDOW` 200 が 100・400 のとき、移動平均の新しい値の割合 0.5 が 0.25・1 のとき)
#[derive(Clone)]
pub(crate) struct RampShadow {
    /// (窓, 前の区切りのノード, 前の区切りの衝突の数, ならした r̄ (まだなければ負))
    win: [(u64, u64, u64, f64); 2],
    /// 移動平均の割合を変えた r̄
    ema: [f64; 2],
    /// 数える選びの番号 (候補の多い問題では間引く)
    sel: u64,
}

impl Default for RampShadow {
    fn default() -> Self {
        RampShadow { win: [(100, 0, 0, -1.0), (400, 0, 0, -1.0)], ema: [-1.0; 2], sel: 0 }
    }
}

impl RampShadow {
    /// ノードの始めに呼ぶ (`made` は作った衝突の通算)
    pub(crate) fn tick(&mut self, nodes: u64, made: u64) {
        for w in self.win.iter_mut() {
            if nodes >= w.1 + w.0 {
                let r = made.saturating_sub(w.2) as f64 / (nodes - w.1) as f64;
                w.3 = if w.3 < 0.0 { r } else { 0.5 * w.3 + 0.5 * r };
                (w.1, w.2) = (nodes, made);
            }
        }
    }

    /// 既定の窓の区切りで呼ぶ (`r` はその窓の 衝突/ノード)
    pub(crate) fn window(&mut self, r: f64) {
        for (e, a) in self.ema.iter_mut().zip([0.25, 1.0]) {
            *e = if *e < 0.0 { r } else { (1.0 - a) * *e + a * r };
        }
    }
}

/// 最小活動量から、行 `row` (≤ `rhs`) が矛盾を示すか・整数列の境界をどこまで締めるか (読むだけ、[`K::RcsFrac`] の比べ用)
pub(crate) fn row_effect(row: &[(usize, f64)], rhs: f64, is_int: &[bool], lo: &[f64], up: &[f64]) -> (bool, Vec<(usize, i64)>) {
    let mut act = 0.0;
    for &(j, a) in row {
        let v = a * if a > 0.0 { lo[j] } else { up[j] };
        if !v.is_finite() {
            return (false, Vec::new());
        }
        act += v;
    }
    let tol = 1e-6 * (1.0 + rhs.abs());
    if act > rhs + tol {
        return (true, Vec::new());
    }
    let mut out = Vec::new();
    for &(j, a) in row {
        if !is_int[j] || lo[j] >= up[j] || a == 0.0 {
            continue;
        }
        let slack = (rhs + tol - act) / a.abs();
        if slack < up[j] - lo[j] - 1e-6 {
            let k = (slack + 1e-6).floor() as i64;
            if (k as f64) < up[j] - lo[j] - 0.5 {
                out.push((j, k));
            }
        }
    }
    (false, out)
}

impl<'a, L: MipLp> Solver<'a, L> {
    /// 選びの終わりに、値を半分・2 倍にしたら選ぶ列が変わるかを数える。`ev` は強分枝で測った候補の (列, 両側の伸び, 測った時の点数)、`actual` は選んだ列。
    /// 測った候補は測った伸びで、ほかは擬似費用で点数を付け直し、最も高い列を取る (同じ値なら既定の並びの前のもの)。
    /// 強分枝をした回では、測った候補の集まりは既定のまま (測る順・数の違いは見ない)
    pub(super) fn dcb_select(&mut self, cands: &[(usize, f64, f64)], ev: &[(usize, [f64; 2], f64)], actual: Option<usize>) {
        let Some(actual) = actual else { return };
        let sh = self.dcb_ramp.get_or_insert_with(Default::default);
        sh.sel += 1;
        if sh.sel % (1 + cands.len() as u64 / 100) != 0 {
            return;
        }
        let sh = sh.clone();
        let fr: Vec<f64> = cands.iter().map(|c| self.bfr(c.0, c.1)).collect();
        let pick = |pc: &super::pseudocost::Pseudocost| -> usize {
            let mut b = (usize::MAX, f64::MIN);
            for (k, c) in cands.iter().enumerate() {
                let s = match ev.iter().find(|e| e.0 == c.0) {
                    Some(e) => pc.hybrid_score_with_gains(c.0, e.1[0], e.1[1]),
                    None => pc.hybrid_score(c.0, fr[k]),
                };
                if s > b.1 {
                    b = (c.0, s);
                }
            }
            b.0
        };
        let base = pick(&self.pc);
        let q = if ev.is_empty() { 0 } else { 2 };
        CHECK[q].fetch_add(1, Relaxed);
        CHECK[q + 1].fetch_add((base != actual) as u64, Relaxed);
        if q == 2 && base != actual {
            let mut b = (usize::MAX, f64::MIN, false);
            for c in cands {
                let e = ev.iter().find(|e| e.0 == c.0);
                let s = e.map_or(c.2, |e| e.2);
                if s > b.1 {
                    b = (c.0, s, e.is_some());
                }
            }
            CHECK[if b.0 == actual { 4 } else if !b.2 { 5 } else { 6 }].fetch_add(1, Relaxed);
        }
        if cands.len() < 2 {
            for k in 0..=K::DegSlope as usize {
                C[k][0].fetch_add(1, Relaxed);
            }
            return;
        }
        let ramp = self.pc.cw_dyn > 0.0;
        for k in [K::MinRel, K::Avg1, K::PsFloor, K::SFloor, K::InfW, K::CutW, K::DynW, K::RampW, K::WProd, K::Bump] {
            let mut d = [false; 2];
            if ramp || !matches!(k, K::RampW | K::Bump) {
                for (x, m) in d.iter_mut().zip([0.5, 2.0]) {
                    self.pc.dcb = (k as u8, m);
                    *x = pick(&self.pc) != base;
                }
                self.pc.dcb = (u8::MAX, 1.0);
            }
            rec(k, d[0], d[1]);
        }
        // 衝突の重み w σ((r̄ − 0.69) / 0.1)
        if let Some(w) = super::solver::cw_ramp() {
            let sig = |r: f64, mid: f64, s: f64| if r < 0.0 { 0.0 } else { w / (1.0 + (-(r - mid) / s).exp()) };
            let r = self.cw_ramp_ema;
            let alt = [
                (K::RampMid, [sig(r, 0.345, 0.1), sig(r, 1.38, 0.1)]),
                (K::RampS, [sig(r, 0.69, 0.05), sig(r, 0.69, 0.2)]),
                (K::RampWin, sh.win.map(|x| sig(x.3, 0.69, 0.1))),
                (K::RampEma, sh.ema.map(|x| sig(x, 0.69, 0.1))),
            ];
            let save = self.pc.cw_dyn;
            for (k, v) in alt {
                let d = v.map(|x| {
                    self.pc.cw_dyn = x;
                    x != save && pick(&self.pc) != base
                });
                rec(k, d[0], d[1]);
            }
            self.pc.cw_dyn = save;
        }
        // 退化の重み 1 / (1 + 10^(−10 (r − 0.8)))
        if self.degen_hist.1 > 0 && self.pc.degen_lin {
            let r = self.degen_hist.0 / self.degen_hist.1 as f64;
            let save = self.pc.degen_w;
            for (k, v) in [(K::DegMid, [(0.4, 10.0), (1.6, 10.0)]), (K::DegSlope, [(0.8, 5.0), (0.8, 20.0)])] {
                let d = v.map(|(mid, s): (f64, f64)| {
                    self.pc.degen_w = 1.0 / (1.0 + 10f64.powf(-s * (r - mid)));
                    pick(&self.pc) != base
                });
                rec(k, d[0], d[1]);
            }
            self.pc.degen_w = save;
        }
    }
}
