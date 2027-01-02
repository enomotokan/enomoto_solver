//! 主ヒューリスティクス (実行可能解を探す)。HiGHS の `HighsPrimalHeuristics` と
//! Feasibility Jump (Luteberger & Sartor 2023) を簡略化したもの。
//!
//! - [`Solver::simple_rounding`]: LP 解の小数の整数列を、制約を悪化させない向き (lock のない向き) に丸める。
//! - [`Solver::fix_and_propagate`]: 整数列を目標値に固定しながら伝播し、最後に連続部分を LP で解く。
//! - [`Solver::randomized_rounding`]: LP 解をしきい値を乱数にして丸め、fix_and_propagate に渡す。
//! - [`Solver::feasibility_pump`]: 丸めた点への L1 距離を目的にした LP を繰り返す。
//! - [`Solver::feasibility_jump`]: LP を使わない重み付き局所探索 (根の LP の前に使う)。

use super::domain::FEASTOL;
use super::lp::{LpStatus, SolveLimits};
use super::problem::MipProblem;
use super::solver::Solver;
use super::lp_api::MipLp;
use crate::fixhash::HashSet;
use std::time::{Duration, Instant};

/// 診断 `ENOMOTO_MIP_FP_STATS` (analysis/fpsym_20261119/): Feasibility Pump の回数 (外側の求解ごと、全スレッドの和)。
/// [呼んだ, 解を見つけた, 回した回 (pass), 伝播の丸めが矛盾で止まった回, 手間・時間で止まった回, 全部固定できたが解にならなかった回,
///  終わり方: LP 解が整数, 伝播の丸めで解, 循環, 予算・時間, LP が最適で終わらない, 100 回, 矛盾した列の位置の千分率の和]
pub(crate) static FP_STATS: [std::sync::atomic::AtomicU64; 13] = [const { std::sync::atomic::AtomicU64::new(0) }; 13];

/// 診断 `ENOMOTO_MIP_FP3_STATS` (analysis/fpst3_20261129、振る舞いは変えない): FP の第 3 段の回数 (外側の求解ごと、全スレッドの和)。
/// [主の求解で回した, 主で解を出した, 主のマイクロ秒, サブ MIP の中で回した, サブで解を出した, サブのマイクロ秒]
pub(crate) static FP3_STATS: [std::sync::atomic::AtomicU64; 6] = [const { std::sync::atomic::AtomicU64::new(0) }; 6];

/// `ENOMOTO_MIP_FP_STAGE3` の値 (2026-11-29 に `m` で既定化、`=0`・`off` で `None` = 第 3 段を回さない。analysis/fpst3_20261129)。
/// FP が解を出さずに終わったら第 3 段を回す。`m` を含めば外側の求解だけで回す (サブ MIP の中では回さない)。`1` などはサブ MIP の中でも回す
fn fp_stage3_val() -> Option<&'static str> {
    env_def!("ENOMOTO_MIP_FP_STAGE3", "m")
}

/// `ENOMOTO_MIP_FP_STAGE3_LS` の値 (2026-11-29 に `a` で既定化、`=0`・`off` で `None` = 第 3 段をサブ MIP で解く。analysis/fpst3_20261129・
/// analysis/fpstage3ls_20261125)。`a` = 丸めの点から FJ2・Local-MIP だけ、`b` = 局所探索で解がなければ残りの上限でサブ MIP
fn fp_stage3_ls_val() -> Option<&'static str> {
    env_def!("ENOMOTO_MIP_FP_STAGE3_LS", "a")
}

fn fp_stat(k: usize, v: u64) {
    FP_STATS[k].fetch_add(v, std::sync::atomic::Ordering::Relaxed);
}

thread_local! {
    /// 最後の [`Solver::propagate_rounding_from`] の終わり方 (0 = 全部固定, 1 = 矛盾, 2 = 手間・時間) と、矛盾した列の位置 (千分率)
    static PR_LAST: std::cell::Cell<(u8, u64)> = const { std::cell::Cell::new((0, 0)) };
}

/// 列ごとの lock 数 (下げると違反しうる行の数, 上げると違反しうる行の数)。
pub fn compute_locks(p: &MipProblem) -> Vec<(u32, u32)> {
    let mut locks = vec![(0u32, 0u32); p.n];
    for j in 0..p.n {
        for &(i, a) in &p.cols[j] {
            let (lo, up) = (p.row_lo[i].is_finite(), p.row_up[i].is_finite());
            let down = if a > 0.0 { lo } else { up };
            let upl = if a > 0.0 { up } else { lo };
            locks[j].0 += down as u32;
            locks[j].1 += upl as u32;
        }
    }
    locks
}

/// 診断用 (`ENOMOTO_MIP_SUBMIP_VERBOSE`): サブ MIP の入れ子を区別するログ `SMT ...` を出すか (振る舞いは変えない)。
pub(super) fn submip_trace() -> bool {
    env_str!("ENOMOTO_MIP_SUBMIP_VERBOSE").is_some()
}

/// 診断用: `SMT` のログの時刻 (このプロセスで最初に呼んだときから数えた秒)。
pub(super) fn submip_trace_secs() -> f64 {
    static T0: std::sync::OnceLock<Instant> = std::sync::OnceLock::new();
    T0.get_or_init(Instant::now).elapsed().as_secs_f64()
}

/// 診断用: サブ MIP を解き始める印。番号を振り、このスレッドの道筋 ([`SUBMIP_TAG`]) を `parent/番号` にして、元の道筋を返す。
pub(super) fn submip_trace_begin(parent: &str, kind: &str, caller_node: u64, nfree: usize, n: usize, node_limit: u64, time_limit: f64, parallel: bool) -> (u64, String) {
    static SEQ: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
    let id = SEQ.fetch_add(1, std::sync::atomic::Ordering::Relaxed) + 1;
    let depth = parent.matches('/').count() + 1;
    eprintln!(
        "MIP: SMT begin id={id} parent={parent} depth={depth} kind=[{kind}] caller_node={caller_node} free={nfree}/{n} node_limit={node_limit} time_limit={time_limit:.2} parallel={} T={:.3}",
        parallel as u8,
        submip_trace_secs()
    );
    let prev = SUBMIP_TAG.with(|t| t.replace(format!("{parent}/{id}")));
    (id, prev)
}

/// 試作 `ENOMOTO_MIP_PRIMAL=<文字>` (調べ C、analysis/primal_20261117、既定では使わない): 解の見つけ方。
/// - `r` (C2): 外側の根の暫定解なしの RENS (並列のサブ MIP) が根 (1 ノード以下) で実行不能なら、受け取りの後に主のスレッドで固定率を半分にした
///   ダイブでやり直す ([`super::heur_subfix`] の `p` と同じやり直し)
/// - `i` (C2): 外側の根の RINS で暫定解が悪い (間隙が大きい) なら、一致する列の固定を目標の固定率で止める
/// - `c` (C3): 暫定解がない (か悪い) まま根のカットのループの LP の反復が根の LP の k 倍を超えたら、その時点の LP 解で RENS を 1 回回す
///   ([`super::separation`] の根のカットのループ)
/// - `x` (C4): 外側の根の被約費用のサブ MIP の時間を根の時間の何倍かで切る
/// - `h` (C5): 外側の根の暫定解なしの RENS を HiGHS 1.15.1 の形 (目標の固定率で止めるダイブ、根で実行不能なら目標を半分にしてやり直す、
///   主のスレッドで解き、時間でなく節点の数で止める) にする。`g` を足すと LP で整数値の列を全部固定する形
/// - `s` (C5 と組む): 早い再スタートで並列のサブ MIP を止めるとき、暫定解の間隙が大きければ RENS は止めずに待つ
/// 試作 `ENOMOTO_MIP_SUBMIP_HEUR=<文字の並び>` (既定では使わない、analysis/subheur_20261117): サブ MIP の中の解探しを強める。
/// サブ MIP の根では trivial (全部の列を境界に置く) が質の悪い解をすぐ出すことが多く、そうなると暫定解なし用の手 (入れ子の RENS、
/// Feasibility Pump、ダイビング) がどれも呼ばれない。FJ・Local-MIP はサブ MIP の中では元から回さない。
/// - `t`: サブ MIP の根で trivial を根のヒューリスティクスの最後に回す (先に入れ子の RENS・ポンプ・ダイビングを回す)
/// - `l`: 深さ 1 のサブ MIP の根のヒューリスティクスの最後に、Local-MIP (連鎖の手あり) を仕事量の予算で回す
///   ([`Solver::subheur_local_mip`]。予算は `ENOMOTO_T_MIP_SUBHEUR_LM_WORK` (既定 200) × 非零の数、Local-MIP の 1 手の仕事量で割った手数)
pub(crate) fn subheur(c: char) -> bool {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| env_str!("ENOMOTO_MIP_SUBMIP_HEUR").unwrap_or("").to_string()).contains(c)
}

pub(crate) fn primal(c: char) -> bool {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| env_str!("ENOMOTO_MIP_PRIMAL").unwrap_or("").to_string()).contains(c)
}

thread_local! {
    /// 試作 `ENOMOTO_MIP_PRIMAL` の `x`・`ENOMOTO_T_MIP_SUBFIX_CAP` ([`super::condrev`]): 今出すサブ MIP の時間の上限 (秒)
    pub(super) static PRIMAL_TIME_CAP: std::cell::Cell<Option<f64>> = const { std::cell::Cell::new(None) };
}

thread_local! {
    /// 診断用 (`ENOMOTO_MIP_SUBMIP_VERBOSE` のログ `SMT ...`): このスレッドで解いているサブ MIP の番号の道筋 (`M` は外側の求解、
    /// `M/3/7` は 3 番のサブ MIP の中の 7 番)。並列のサブ MIP のスレッドは出した側の道筋を受け継ぐ
    pub(super) static SUBMIP_TAG: std::cell::RefCell<String> = std::cell::RefCell::new(String::from("M"));
    /// 診断用: サブ MIP の解を暫定解の候補にしている間だけ、そのサブ MIP の番号 (0 = サブ MIP の解でない)
    pub(super) static SUBMIP_CHILD: std::cell::Cell<u64> = const { std::cell::Cell::new(0) };
    /// このスレッドで解いているサブ MIP の入れ子の深さ (元の問題は 0。[`Solver::solve_submip_problem`] で 1 つ増やす)。
    pub(super) static SUBMIP_DEPTH: std::cell::Cell<u32> = const { std::cell::Cell::new(0) };
    /// 試作 `ENOMOTO_MIP_NESTHS` の `n` ([`super::solver::nesths`]): 今解いているサブ MIP の中の入れ子が使ったノードの合計
    /// (自由に残った列の割合を掛けたもの)。ノード上限の比べで親のノードに足す
    pub(super) static NEST_NODES: std::cell::Cell<u64> = const { std::cell::Cell::new(0) };
    /// 試作 `ENOMOTO_MIP_NESTHS` の `r`: 枠を延ばした根の被約費用のサブ MIP の (始めの手間, 延ばす前の期限, 最初の解までの手間)。延ばしていなければ始めは 0
    static NESTHS_EXT: std::cell::Cell<(f64, f64, f64)> = const { std::cell::Cell::new((0.0, 0.0, 0.0)) };
    /// 試作 `ENOMOTO_MIP_NESTHS` の `n` と `e`: 並列のサブ MIP (手間の期限がない) の中で、深さの上限を超える RENS を新しく始めてよい時刻の終わり。
    /// 始まりから、外側の求解がそれまでに使った時間まで。並列のサブ MIP のスレッドのほかでは `None`
    pub(super) static NESTHS_DL: std::cell::Cell<Option<std::time::Instant>> = const { std::cell::Cell::new(None) };
    /// 試作 `ENOMOTO_MIP_RENSWHY` の `x` ([`super::solver::renswhy`]): 外側の根の被約費用・RENS のサブ MIP (深さ 1) に仕込む
    /// (始めの手間, 延ばしてよい期限, まだ延ばしていないか, 仕込んだときの手間の期限, 同じく SOFT の期限)。仕込んでいなければ期限は 0
    pub(super) static RW_EXT: std::cell::Cell<(f64, f64, bool, f64, f64)> = const { std::cell::Cell::new((0.0, 0.0, false, 0.0, 0.0)) };
    /// 同じ `x`: (外側の求解の始めの手間, その求解で解を出さずに終わった延ばしたサブ MIP が使った手間の和)。財布から引く
    static RW_USED: std::cell::Cell<(f64, f64, f64)> = const { std::cell::Cell::new((f64::NAN, 0.0, 0.0)) };
    /// 試作 `ENOMOTO_MIP_SUBOUTER` (hsfast.md の 12.6 節): 外側の形の段の (既定の形が同じサブ問題に使った手間 `E_d`, 段に入る前の手間の期限)。
    /// 外側の形の段が暫定解を良くするたびに、手間の期限を今 + `E_d` まで延ばす ([`subouter_extend`])。段の外では (0, ∞)
    static SUBOUTER_EXT: std::cell::Cell<(f64, f64)> = const { std::cell::Cell::new((0.0, f64::INFINITY)) };
    /// `ENOMOTO_MIP_TREEFAST` の `z`: ZI round の行の活動量の作業用の配列 ([`Solver::zi_round`])
    static ZI_ACT: std::cell::Cell<Vec<f64>> = const { std::cell::Cell::new(Vec::new()) };
    /// このスレッドで解いているサブ MIP では使わない `ENOMOTO_MIP_SUBMIP_HIGHS` の文字の印 ([`super::submip_hs_bit`] の和。
    /// `ENOMOTO_MIP_SUBMIP_HIGHS_TRIM`・`ENOMOTO_MIP_SUBMIP_HIGHS_RESTART`、[`Solver::hs_drop`])
    pub(super) static SUBMIP_HS_DROP: std::cell::Cell<u16> = const { std::cell::Cell::new(0) };
    /// このスレッドで解いているサブ MIP は外側の求解の再スタート後の根で作ったものか (`ENOMOTO_MIP_SUBMIP_RELIABLE_RESTART_ONLY`、
    /// [`Solver::submip_r0_on`])
    pub(super) static SUBMIP_R0: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// `ENOMOTO_MIP_FJ_NOSOL_EXTEND` (試作): 並列の FJ のスレッドで、解がまだ 1 つもなければ時間の予算を過ぎても種を変えた FJ2 を
    /// この秒数 (FJ を始めてから) まで続ける (0 = 使わない)。止める合図 (根のカットのループの終わり) が来ればそこで止まる
    pub(super) static FJ_NOSOL_CAP: std::cell::Cell<f64> = const { std::cell::Cell::new(0.0) };
    /// 主のスレッドが暫定解を持ったら立つ印 (立てば `FJ_NOSOL_CAP` の延長をやめる)
    pub(super) static FJ_HAS_INC: std::cell::RefCell<Option<std::sync::Arc<std::sync::atomic::AtomicBool>>> = const { std::cell::RefCell::new(None) };
    /// 試作 `ENOMOTO_MIP_T1MIX` ([`Solver::t1_fj_lmip_mix`]): [`fj_lmip_mix`] を、最後の改善 (始めからは始め) からこの秒数 (時計は
    /// [`fj_lmip_mix`] と同じ) 良い解が出なければ打ち切る (0 = 使わない。並列の FJ のスレッドでは使わない)
    pub(super) static MIX_STALL: std::cell::Cell<f64> = const { std::cell::Cell::new(0.0) };
    /// 試作 `ENOMOTO_MIP_LSBOOST` の `g` (analysis/survey_20261202 の案 2): 主の暫定解の受け渡し箱 ((版, 解)、主が新しい暫定解を置く) と、
    /// [`fj_lmip_mix`] の問題の空間への写しの列の尺度 (FJ_P3 の問題なら x / d。`None` なら同じ空間)
    pub(super) static FJ_MAIN_INC: std::cell::RefCell<Option<MainIncBox>> = const { std::cell::RefCell::new(None) };
    /// 試作 `ENOMOTO_MIP_GSHARE` の `f` ([`super::solver::gshare`]): 主の大域的な境界の受け渡し箱 ((版, 下限, 上限)、主が根のカットの
    /// ラウンドごとに置き直す)。[`fj_lmip_mix`] の FJ の腕が、1 回ごとに箱の境界と重ねた範囲で探す。主の問題と同じ列の空間で回すときだけ置く
    pub(super) static FJ_GBOX: std::cell::RefCell<Option<GBox>> = const { std::cell::RefCell::new(None) };
}

/// [`FJ_GBOX`] の箱: (版, 大域的な下限, 大域的な上限)
pub(crate) type GBox = std::sync::Arc<std::sync::Mutex<(u64, Vec<f64>, Vec<f64>)>>;

/// 主のスレッドが暫定解を持っているか (`FJ_HAS_INC`)。
/// `ENOMOTO_MIP_MEMBQ_LNSGROW` (試作、analysis/membq_path_20261105.md): [`Solver::alns`] で Local Branching・Proximity Search の時間の上限を伸ばす。
fn lnsgrow_on() -> bool {
    env_str!("ENOMOTO_MIP_MEMBQ_LNSGROW").is_some()
}

/// [`FJ_MAIN_INC`] の中身
pub(super) type MainIncBox = (std::sync::Arc<std::sync::Mutex<(u64, Vec<f64>)>>, Option<std::sync::Arc<Vec<f64>>>);

fn main_has_incumbent() -> bool {
    // 試作 `ENOMOTO_MIP_TICKS` の `j` (時計を手間にしたスレッド): 主の暫定解の有無は時刻で変わるので見ない
    if crate::ticks::vclock() {
        return false;
    }
    FJ_HAS_INC.with(|f| f.borrow().as_ref().is_some_and(|a| a.load(std::sync::atomic::Ordering::Relaxed)))
}

/// [`Solver::rand`] の状態を 1 つ進める (xorshift64*)
#[inline]
pub(super) fn rng_next(mut x: u64) -> u64 {
    x ^= x >> 12;
    x ^= x << 25;
    x ^= x >> 27;
    x
}

/// 状態 `x` の乱数の 53 ビットの整数 ([`rng_value`] の 2^53 倍)
#[inline]
pub(super) fn rng_bits(x: u64) -> u64 {
    x.wrapping_mul(0x2545_F491_4F6C_DD1D) >> 11
}

/// 状態 `x` の乱数の値 (0 以上 1 未満)
#[inline]
pub(super) fn rng_value(x: u64) -> f64 {
    (rng_bits(x) as f64) / ((1u64 << 53) as f64)
}

impl<'a, L: MipLp> Solver<'a, L> {
    pub(super) fn rand(&mut self) -> f64 {
        self.rng = rng_next(self.rng);
        rng_value(self.rng)
    }

    /// 単純丸め。小数の整数列をすべて lock のない向きに丸められれば、その点を試す。
    pub(super) fn simple_rounding(&mut self, x: &[f64]) -> bool {
        self.hs_run("simple_rounding", |s| s.simple_rounding_hs(x))
    }

    fn simple_rounding_hs(&mut self, x: &[f64]) -> bool {
        let mut y = x.to_vec();
        // [`crate::ticks::tickfill`] の `h`: 解の写しと、止まるまでに見た列
        let fill = |j: usize| {
            if crate::ticks::tickfill('h') {
                crate::ticks::add(crate::ticks::LUM, (self.p.n + j) as u64);
            }
        };
        for j in 0..self.p.n {
            if !self.p.is_int[j] {
                continue;
            }
            let v = x[j];
            if (v - v.round()).abs() <= FEASTOL {
                y[j] = v.round();
                continue;
            }
            let (dl, ul) = self.locks[j];
            if dl == 0 {
                y[j] = v.floor();
            } else if ul == 0 {
                y[j] = v.ceil();
            } else {
                fill(j);
                return false;
            }
        }
        fill(self.p.n);
        self.try_incumbent(y)
    }

    /// 整数列を `order` の順に `target` の値 (丸めて定義域に収めたもの) に固定しながら伝播する。
    /// 矛盾したら 1 つ隣の値を試す。全部固定できたら、連続変数があれば LP で解いて試す。
    /// 定義域と LP は呼ぶ前の状態に戻す。
    pub(super) fn fix_and_propagate(&mut self, target: &[f64], order: &[usize]) -> bool {
        self.propagate_rounding(target, order, None)
    }

    /// [`Self::fix_and_propagate`] の本体。`rounded` を渡すと、伝播を使った丸め点 (Feasibility Pump 2.0
    /// の丸め) を書き込む: 固定できた列はその値、矛盾が出た後の列は (そこで伝播を止めて) その時点の
    /// 定義域に収めた `target` の丸め。
    pub(super) fn propagate_rounding(&mut self, target: &[f64], order: &[usize], rounded: Option<&mut Vec<f64>>) -> bool {
        self.propagate_rounding_from(target, order, rounded, None)
    }

    /// [`Self::propagate_rounding`] で、連続部分の LP を基底 `start` (列番号, その基底の点) から始めるもの
    /// (クロスオーバーの頂点の丸めで、その基底を使う。基底は双対実行可能でなくてよい)。
    pub(super) fn propagate_rounding_from(&mut self, target: &[f64], order: &[usize], mut rounded: Option<&mut Vec<f64>>, start: Option<(&[usize], &[f64])>) -> bool {
        let p = self.p;
        let pos = self.dom.stack_len();
        let mut ok = true;
        let mut all: Vec<usize> = order.to_vec();
        // order に含まれない整数列も最後に固定する
        let mut in_order = vec![false; p.n];
        for &j in order {
            in_order[j] = true;
        }
        all.extend((0..p.n).filter(|&j| p.is_int[j] && !in_order[j]));
        PR_LAST.with(|c| c.set((0, 0)));
        let work0 = self.dom.debug_work();
        let wc_np = if self.objp.work_mult > 0 { crate::noconst_pre::Np::WcRo } else { crate::noconst_pre::Np::WcR };
        let work_cap = crate::noconst_pre::or(wc_np, u64::MAX, if self.objp.work_mult > 0 { self.objp.work_mult } else { 20 } * p.rows.iter().map(|r| r.len() as u64).sum::<u64>() + 1_000_000);
        for (cnt, &j) in all.iter().enumerate() {
            if !p.is_int[j] {
                continue;
            }
            // 時間切れ、または伝播の手間 (非零数の 20 倍) を使い切ったら諦める
            if cnt % 64 == 0 && (self.time_up() || self.dom.debug_work() - work0 > work_cap) {
                if ok {
                    PR_LAST.with(|c| c.set((2, 0)));
                }
                ok = false;
                if rounded.is_none() {
                    break;
                }
            }
            let t = target[j];
            let v = t.round().clamp(self.dom.lo[j], self.dom.up[j]);
            if !ok {
                // 矛盾の後: 伝播せずに今の定義域で丸めるだけ
                if let Some(r) = rounded.as_deref_mut() {
                    r[j] = v;
                }
                continue;
            }
            if self.dom.is_fixed(j) {
                if let Some(r) = rounded.as_deref_mut() {
                    r[j] = self.dom.lo[j];
                }
                continue;
            }
            let before = self.dom.stack_len();
            self.dom.tighten_lower(p, j, v);
            self.dom.tighten_upper(p, j, v);
            if self.heur_propagate(before, 'r') {
                if let Some(r) = rounded.as_deref_mut() {
                    r[j] = v;
                }
                continue;
            }
            // 丸めの固定 (決定) で伝播が矛盾したら衝突解析をする (`ENOMOTO_MIP_NO_HEUR_CONFLICTS` で無効。Feasibility Pump・
            // 丸め系のヒューリスティクスの失敗から、全体で成り立つ衝突を学ぶ。ダイビングの `ENOMOTO_MIP_DIVE_CONFLICTS` と同じ。
            // 40 問: 19 問 sgeomean 27.99 -> 19 問 27.83)
            if env_str!("ENOMOTO_MIP_NO_HEUR_CONFLICTS").is_none() {
                self.add_conflict();
            }
            // 隣の値を試す
            self.dom.backtrack_to(p, before);
            let v2 = if t > v { v + 1.0 } else { v - 1.0 };
            if v2 >= self.dom.lo[j] && v2 <= self.dom.up[j] {
                self.dom.tighten_lower(p, j, v2);
                self.dom.tighten_upper(p, j, v2);
                if self.heur_propagate(before, 'r') {
                    if let Some(r) = rounded.as_deref_mut() {
                        r[j] = v2;
                    }
                    continue;
                }
                if env_str!("ENOMOTO_MIP_NO_HEUR_CONFLICTS").is_none() {
                    self.add_conflict();
                }
                self.dom.backtrack_to(p, before);
            }
            ok = false;
            PR_LAST.with(|c| c.set((1, (1000 * cnt / all.len().max(1)) as u64)));
            if env_str!("ENOMOTO_MIP_DEBUG_RR").is_some() && rounded.is_none() {
                let nfixed = (0..p.n).filter(|&k| p.is_int[k] && self.dom.lo[k] == self.dom.up[k]).count();
                eprintln!("RR conflict at column {j} (target {t:.3}), {cnt} of {} integer columns processed, {nfixed} fixed", all.len());
            }
            if let Some(r) = rounded.as_deref_mut() {
                r[j] = v.clamp(self.dom.lo[j], self.dom.up[j]);
            } else {
                break;
            }
        }
        crate::mip::dyncount_pre::cap(if self.objp.work_mult > 0 { crate::mip::dyncount_pre::K::WC_ROUND_OBJP } else { crate::mip::dyncount_pre::K::WC_ROUND }, (self.dom.debug_work() - work0) as f64, work_cap as f64);
        let mut found = false;
        if ok {
            if p.is_int.iter().all(|&b| b) {
                let x: Vec<f64> = self.dom.lo.clone();
                found = self.try_incumbent(x);
            } else {
                let saved = self.lp.save_state();
                for j in 0..p.n {
                    let (l, u) = self.lp.col_bounds(j);
                    if l != self.dom.lo[j] || u != self.dom.up[j] {
                        self.lp.set_col_bounds(j, self.dom.lo[j], self.dom.up[j]);
                    }
                }
                if let Some((b, xb)) = start {
                    self.lp.set_basis_cols(b, Some(xb));
                }
                let it0 = self.lp.total_iterations();
                let lim = (2 * self.avg_node_iters()).max(1000).max(self.rr_lp_iter_min);
                let st = self.lp.solve(&self.limits_k(lim, 2));
                self.heur_iters += self.lp.total_iterations() - it0;
                if st == LpStatus::Optimal {
                    let x = self.lp.col_values();
                    found = self.try_incumbent(x);
                }
                if env_str!("ENOMOTO_MIP_DEBUG_RR").is_some() {
                    eprintln!("RR all integer columns fixed; continuous LP {st:?}, objective {:.4}, accepted {found}", self.lp.objective() + p.offset);
                }
                self.lp.restore_state(&saved);
            }
        }
        self.dom.backtrack_to(p, pos);
        found
    }

    /// Shift-and-Propagate (SCIP の `heur_shiftandpropagate` の簡略版)。LP を使わず、各列を定義域の端の点
    /// (下限、なければ上限、なければ 0) に置いた点から始め、違反している行の整数列のうち、その列の行の違反数を
    /// 最も減らす値 (行を満たすのに要るずらし量から候補を作る) に固定して伝播する、を繰り返す。違反行が
    /// なくなったら残りの整数列を今の値に固定する。行き詰まったら直前の固定の次の候補に戻る (上限あり)。
    /// 全部固定できたら連続部分を LP で解いて試す。定義域と LP は戻す。
    pub(super) fn shift_and_propagate(&mut self) -> bool {
        let tk = crate::ticks::total() as f64;
        let r = self.hs_run("shift_and_propagate", |s| s.shift_and_propagate_hs());
        crate::mip::dyncount_pre::res(crate::mip::dyncount_pre::K::SHIFTPROP_RES, r, tk, 0);
        r
    }

    fn shift_and_propagate_hs(&mut self) -> bool {
        let p = self.p;
        let n = p.n;
        if !p.is_int.iter().any(|&b| b) {
            return false;
        }
        self.sync_lp();
        let pos = self.dom.stack_len();
        // 点は定義域の関数: 下限、なければ上限、なければ 0 (固定された列はその値)
        let val = |lo: f64, up: f64| if lo.is_finite() { lo } else if up.is_finite() { up } else { 0.0 };
        let mut x: Vec<f64> = (0..n).map(|j| val(self.dom.lo[j], self.dom.up[j])).collect();
        let mut act = vec![0.0f64; p.m];
        for (i, r) in p.rows.iter().enumerate() {
            act[i] = r.iter().map(|&(j, a)| a * x[j]).sum();
        }
        let tol = |b: f64| 1e-6 * (1.0 + b.abs());
        let viol = |i: usize, a: f64| (a < p.row_lo[i] - tol(p.row_lo[i])) as u32 + (a > p.row_up[i] + tol(p.row_up[i])) as u32;
        let work0 = self.dom.debug_work();
        let work_cap = crate::noconst_pre::or(crate::noconst_pre::Np::WcSp, u64::MAX, 20 * p.rows.iter().map(|r| r.len() as u64).sum::<u64>() + 1_000_000);
        // 後戻りの数の上限はなく、手間の上限 `work_cap` で止める (`ENOMOTO_T_MIP_SHIFTPROP_BACKTRACKS=20` で前の形。2026-12-24 利用者の承認、
        // analysis/dynparam_20261223/sweep_pre2.md)
        let max_bt = tunable!("ENOMOTO_T_MIP_SHIFTPROP_BACKTRACKS", usize::MAX, usize);
        let _ = self.dom.take_changed();
        // 決定の記録: (列, 残りの候補, 決定前の定義域の記録位置)
        let mut decisions: Vec<(usize, Vec<f64>, usize)> = Vec::new();
        let mut backtracks = 0usize;
        let mut row_ptr = 0usize;
        let mut ok = true;
        let mut steps = 0usize;
        // 次に固定する列と候補 (違反数の少ない順) を選ぶ
        let pick = |s: &Self, x: &[f64], act: &[f64], row_ptr: &mut usize| -> Option<(usize, Vec<f64>)> {
            let cands_of = |j: usize| -> Vec<(u32, f64, f64)> {
                let (lo, up) = (s.dom.lo[j], s.dom.up[j]);
                let mut cands: Vec<f64> = vec![x[j].clamp(lo, up).round()];
                if lo.is_finite() {
                    cands.push(lo);
                }
                if up.is_finite() {
                    cands.push(up);
                }
                for &(i, a) in &p.cols[j] {
                    let need = if act[i] < p.row_lo[i] - tol(p.row_lo[i]) {
                        p.row_lo[i] - act[i]
                    } else if act[i] > p.row_up[i] + tol(p.row_up[i]) {
                        p.row_up[i] - act[i]
                    } else {
                        continue;
                    };
                    let d = need / a;
                    let v = x[j] + if (need > 0.0) == (a > 0.0) { (d - 1e-9).ceil() } else { (d + 1e-9).floor() };
                    if v.is_finite() {
                        cands.push(v.round().clamp(lo, up));
                    }
                }
                cands.sort_by(|a, b| a.total_cmp(b));
                cands.dedup();
                let mut scored: Vec<(u32, f64, f64)> = cands
                    .iter()
                    .map(|&v| {
                        let dv = v - x[j];
                        let nv: u32 = p.cols[j].iter().map(|&(i, a)| viol(i, act[i] + a * dv)).sum();
                        (nv, p.cost[j] * v, v)
                    })
                    .collect();
                scored.sort_by(|a, b| a.0.cmp(&b.0).then(a.1.total_cmp(&b.1)));
                scored
            };
            // 違反している行 (前回の位置から巡回) の未固定の整数列のうち、違反数を最も減らすもの
            for k in 0..p.m {
                let i = (*row_ptr + k) % p.m;
                if viol(i, act[i]) == 0 {
                    continue;
                }
                let mut best: Option<(i64, usize, Vec<(u32, f64, f64)>)> = None;
                for &(j, _) in &p.rows[i] {
                    if !p.is_int[j] || s.dom.is_fixed(j) {
                        continue;
                    }
                    let sc = cands_of(j);
                    let now: u32 = p.cols[j].iter().map(|&(i2, _)| viol(i2, act[i2])).sum();
                    let gain = now as i64 - sc[0].0 as i64;
                    if best.as_ref().is_none_or(|b| gain > b.0) {
                        best = Some((gain, j, sc));
                    }
                }
                if let Some((_, j, sc)) = best {
                    *row_ptr = i;
                    return Some((j, sc.iter().take(4).map(|t| t.2).collect()));
                }
            }
            // 違反行に未固定の整数列がない: 残りの整数列を今の値に
            (0..n).find(|&j| p.is_int[j] && !s.dom.is_fixed(j)).map(|j| (j, cands_of(j).iter().take(4).map(|t| t.2).collect()))
        };
        'outer: loop {
            steps += 1;
            // 期限は 1 手ごとに見る (候補選びが重い問題では 64 手が長い)。ほかの上限は今までどおり 64 手ごと
            if self.deadline.is_some_and(|d| Instant::now() >= d) || (steps % 64 == 0 && (self.time_up() || self.dom.debug_work() - work0 > work_cap)) {
                ok = false;
                break;
            }
            let Some((j, cands)) = pick(self, &x, &act, &mut row_ptr) else { break };
            let mut pending: Option<(usize, Vec<f64>, usize)> = Some((j, cands, self.dom.stack_len()));
            // 候補を順に試す。全部駄目なら前の決定の次の候補へ戻る
            loop {
                let (dj, mut rest, dpos) = pending.take().unwrap();
                let mut fixed = false;
                while !rest.is_empty() {
                    let v = rest.remove(0);
                    self.dom.tighten_lower(p, dj, v);
                    self.dom.tighten_upper(p, dj, v);
                    if self.heur_propagate(dpos, 'r') {
                        fixed = true;
                        break;
                    }
                    self.dom.backtrack_to(p, dpos);
                }
                if fixed {
                    decisions.push((dj, rest, dpos));
                    break;
                }
                // 続けて後戻りする間は外のループの検査に戻らないので、手間の上限と期限をここでも見る
                if backtracks >= max_bt || (backtracks % 64 == 63 && (self.time_up() || self.dom.debug_work() - work0 > work_cap)) {
                    ok = false;
                    break 'outer;
                }
                let Some(d) = decisions.pop() else {
                    ok = false;
                    break 'outer;
                };
                backtracks += 1;
                self.dom.backtrack_to(p, d.2);
                pending = Some(d);
            }
            // 境界の変わった列の点と行の活動量を更新する
            for c in self.dom.take_changed() {
                let nv = val(self.dom.lo[c], self.dom.up[c]);
                if nv != x[c] {
                    let dv = nv - x[c];
                    for &(i, a) in &p.cols[c] {
                        act[i] += a * dv;
                    }
                    x[c] = nv;
                }
            }
        }
        if self.params.verbose && self.nodes <= 1 {
            let nviol = (0..p.m).filter(|&i| viol(i, act[i]) > 0).count();
            eprintln!("MIP:   shift-and-propagate: {} ({} decisions, {backtracks} backtracks, {nviol} rows violated before the LP)", if ok { "all integer columns fixed" } else { "gave up" }, decisions.len());
        }
        crate::mip::dyncount_pre::cap(crate::mip::dyncount_pre::K::SHIFTPROP_BT, backtracks as f64, max_bt as f64);
        crate::mip::dyncount_pre::raw(crate::mip::dyncount_pre::K::SHIFTPROP_FILL, [ok as u64, self.dom.debug_work() - work0, backtracks as u64], backtracks as u64);
        crate::mip::dyncount_pre::cap(crate::mip::dyncount_pre::K::WC_SHIFTPROP, (self.dom.debug_work() - work0) as f64, work_cap as f64);
        let target: Vec<f64> = (0..n).map(|j| if self.dom.is_fixed(j) { self.dom.lo[j] } else { x[j] }).collect();
        self.dom.backtrack_to(p, pos);
        if !ok {
            return false;
        }
        let ints: Vec<usize> = decisions.iter().map(|d| d.0).collect();
        self.fix_and_propagate(&target, &ints)
    }

    /// ランダム丸め: しきい値を乱数にして丸めた点を fix_and_propagate で試す (整数に近い列から固定)。
    pub(super) fn randomized_rounding(&mut self, x: &[f64]) -> bool {
        self.hs_run("randomized_rounding", |s| s.randomized_rounding_hs(x))
    }

    fn randomized_rounding_hs(&mut self, x: &[f64]) -> bool {
        let p = self.p;
        let mut order: Vec<usize> = (0..p.n).filter(|&j| p.is_int[j]).collect();
        order.sort_by(|&a, &b| {
            let fa = (x[a] - x[a].round()).abs();
            let fb = (x[b] - x[b].round()).abs();
            fa.total_cmp(&fb)
        });
        // 呼び手が 1〜3 回を渡していたが、`tunable!` が最初の呼び手の値を覚えていたので、ほとんどの求解では根の目的のプロービングの 2 回が全部に
        // 効いていた。続けて解くと前の問題の値が残って道筋が変わるので、効いていた 2 に固定する (analysis/widecoef_20261224 の 34 節)
        let tries = if crate::noconst_pre::np(crate::noconst_pre::Np::RrOne) { 1 } else { tunable!("ENOMOTO_T_MIP_RR_TRIES", 2usize, usize) };
        let k_dc = if self.objp.work_mult > 0 { crate::mip::dyncount_pre::K::RR_TRIES_OBJP } else { crate::mip::dyncount_pre::K::RR_TRIES };
        for t in 0..tries {
            let t0 = std::time::Instant::now();
            let mut target = x.to_vec();
            for &j in &order {
                let th = if t == 0 { 0.5 } else { 0.1 + 0.8 * self.rand() };
                target[j] = (x[j] + 1.0 - th).floor();
            }
            let found = self.fix_and_propagate(&target, &order);
            if env_str!("ENOMOTO_MIP_DEBUG_RR").is_some() {
                eprintln!("RR try {t}: {:.3}s found {found} prop_work {}", t0.elapsed().as_secs_f64(), self.dom.debug_work());
            }
            if found {
                crate::mip::dyncount_pre::cap(k_dc, t as f64, tries as f64);
                return true;
            }
            if self.time_up() {
                break;
            }
        }
        crate::mip::dyncount_pre::cap(k_dc, tries as f64, tries as f64);
        false
    }

    /// oneopt (SCIP の `heur_oneopt`): 実行可能解 `x` の整数列を 1 つずつ、目的値が良くなる向きに、どの行も
    /// 破らない最大の整数幅だけ動かす。改善の大きい列から順に適用し、何も動かなくなるまで繰り返す。
    /// 連続列は動かさないので、結果も実行可能。動かしたら真。
    pub(super) fn one_opt(&mut self, x: &mut [f64]) -> bool {
        let p = self.p;
        if self.params.submip || !p.is_int.iter().any(|&b| b) {
            return false;
        }
        let cols = &p.cols;
        let mut act: Vec<f64> = p.rows.iter().map(|r| r.iter().map(|&(j, a)| a * x[j]).sum()).collect();
        // 列 j を向き dir (+1/-1) に動かせる最大の整数幅
        let max_shift = |j: usize, dir: f64, x: &[f64], act: &[f64], lo: &[f64], up: &[f64]| -> f64 {
            let mut sh = if dir > 0.0 { up[j] - x[j] } else { x[j] - lo[j] };
            if !sh.is_finite() {
                return 0.0;
            }
            for &(i, a) in &cols[j] {
                let da = a * dir; // 1 単位動かしたときの活動量の変化
                if da > 0.0 {
                    sh = sh.min((p.row_up[i] - act[i] + 1e-9) / da);
                } else if da < 0.0 {
                    sh = sh.min((act[i] - p.row_lo[i] + 1e-9) / -da);
                }
                if sh < 1.0 {
                    return 0.0;
                }
            }
            sh.floor().max(0.0)
        };
        let (lo, up) = (self.dom.global_lo.clone(), self.dom.global_up.clone());
        let mut improved = false;
        for _pass in 0..10 {
            let mut cands: Vec<(usize, f64, f64)> = Vec::new(); // (列, 向き, 改善量)
            for j in 0..p.n {
                if !p.is_int[j] || p.cost[j] == 0.0 {
                    continue;
                }
                let dir = if p.cost[j] > 0.0 { -1.0 } else { 1.0 };
                let sh = max_shift(j, dir, x, &act, &lo, &up);
                if sh >= 1.0 {
                    cands.push((j, dir, p.cost[j].abs() * sh));
                }
            }
            if cands.is_empty() {
                break;
            }
            cands.sort_by(|a, b| b.2.total_cmp(&a.2));
            let mut moved = false;
            for (j, dir, _) in cands {
                let sh = max_shift(j, dir, x, &act, &lo, &up);
                if sh < 1.0 {
                    continue;
                }
                x[j] += dir * sh;
                for &(i, a) in &cols[j] {
                    act[i] += a * dir * sh;
                }
                moved = true;
            }
            if !moved {
                break;
            }
            improved = true;
        }
        improved
    }

    /// 分数ダイビング: LP 解で整数に最も近い分数の列をその側に丸めて固定し、伝播して LP を解き直す、を
    /// 整数解になるまで繰り返す。固定で実行不能になったら 1 回だけ反対側を試す。`budget` は LP 反復の上限。
    /// 定義域と LP は呼ぶ前の状態に戻す。
    pub(super) fn fractional_dive(&mut self, budget: u64) -> bool {
        self.dive(DiveKind::Fractional, budget, f64::INFINITY)
    }

    /// ダイビング (SCIP の `SCIPperformGenericDivingAlgorithm` の簡略版)。`kind` で丸める列と向きを選び、
    /// 固定 → 伝播 → LP の解き直しを整数解になるまで続ける。固定で実行不能 (または目的値が `search_bound` 以上)
    /// になったら反対側を試し、両側とも駄目なら前の決定に戻って反対側に変える (後戻り、最大
    /// `ENOMOTO_T_MIP_DIVE_BACKTRACKS` 回)。`budget` は LP 反復の上限。定義域と LP は戻す。
    pub(super) fn dive(&mut self, kind: DiveKind, budget: u64, search_bound: f64) -> bool {
        let name = match kind {
            DiveKind::Fractional => "dive fractional",
            DiveKind::VectorLength => "dive vectorlength",
            DiveKind::Coefficient => "dive coefficient",
            DiveKind::Pseudocost => "dive pseudocost",
            DiveKind::Guided => "dive guided",
            DiveKind::Farkas => "dive farkas",
            DiveKind::Conflict => "dive conflict",
            _ => "dive other",
        };
        self.hs_run(name, |s| s.dive_hs(kind, budget, search_bound))
    }

    fn dive_hs(&mut self, kind: DiveKind, budget: u64, search_bound: f64) -> bool {
        if kind == DiveKind::ObjPscost {
            return self.obj_pscost_dive(budget);
        }
        let p = self.p;
        let verbose = self.params.verbose && (self.nodes <= 1 || env_str!("ENOMOTO_MIP_DEBUG_DIVE").is_some());
        let cols = &p.cols;
        let saved = self.lp.save_state();
        let pos = self.dom.stack_len();
        let it_start = self.lp.total_iterations();
        // 後戻りは根でだけ (ノードのダイビングは数が多く、後戻りの反復が探索の時間を食う)
        // 暫定解がない間は木の中でも根と同じだけ後戻りする
        let noinc = self.incumbent.is_none() && env_str!("ENOMOTO_MIP_NOINC_HEUR").is_some();
        let max_bt = if self.nodes <= 1 || noinc { tunable!("ENOMOTO_T_MIP_DIVE_BACKTRACKS", 10usize, usize) } else { tunable!("ENOMOTO_T_MIP_NODE_DIVE_BACKTRACKS", 0usize, usize) };
        let ls_root = if kind == DiveKind::LineSearch { self.ls_root_x.clone().filter(|r| r.len() == p.n) } else { None };
        if kind == DiveKind::LineSearch && ls_root.is_none() {
            return false;
        }
        let guide = if kind == DiveKind::Guided { self.incumbent.as_ref().map(|(_, x)| x.clone()) } else { None };
        if kind == DiveKind::Guided && guide.is_none() {
            return false;
        }
        let cmax = p.cost.iter().fold(0.0f64, |m, c| m.max(c.abs()));
        // 衝突制約 (目的値に依存しない行 sum a x <= rhs) による lock: a > 0 なら上げると破れうる
        let clocks: Vec<(u32, u32)> = if kind == DiveKind::Conflict {
            let mut l = vec![(0u32, 0u32); p.n];
            for (c, _, obj) in &self.dual_proofs {
                if *obj {
                    continue;
                }
                for &(j, a) in c {
                    if a > 0.0 {
                        l[j].1 += 1;
                    } else {
                        l[j].0 += 1;
                    }
                }
            }
            l
        } else {
            Vec::new()
        };
        // 決定の記録: (列, 値, 上へ, 決定前の定義域の記録位置, 反対側を試し済みか)
        let mut decisions: Vec<(usize, f64, bool, usize, bool)> = Vec::new();
        let mut backtracks = 0usize;
        let mut found = false;
        let mut steps = 0usize;
        // `ENOMOTO_T_MIP_DIVE_MULTI_DIV` = d (> 0): 分数の列が `ENOMOTO_T_MIP_DIVE_MULTI_MIN` 本以上なら、1 ステップで
        // スコアの上位 (分数の列の数 / d) 本を伝播しながら続けて固定してから LP を解く (SCIP の lpsolvefreq の簡略形。
        // 30n20b8 は 1 列ずつでは深さ 1031 で反復の予算を使い切っていた)。まとめた固定で両側とも駄目なら、まとめた分を
        // 戻して 1 列だけでやり直す
        let multi_div = tunable!("ENOMOTO_T_MIP_DIVE_MULTI_DIV", 0usize, usize);
        let multi_min = tunable!("ENOMOTO_T_MIP_DIVE_MULTI_MIN", 100usize, usize);
        let mut no_multi = false;
        let mut scored: Vec<(f64, usize, f64, bool)> = Vec::new();
        // 近さの指標 ([`Solver::heur_close`]): 最初の LP 解の分数の列の数に対する、途中の最少の割合
        let (mut frac0, mut frac_min) = (0usize, usize::MAX);
        self.heur_close = 0.0;
        'dive: while steps < 4 * p.n + 10 {
            steps += 1;
            if self.time_up() || self.lp.total_iterations() - it_start > budget || self.poll_found_solution() {
                if verbose {
                    eprintln!("MIP:   dive ran out of budget at depth {} ({} iterations, {backtracks} backtracks)", decisions.len(), self.lp.total_iterations() - it_start);
                }
                break;
            }
            let x = self.lp.col_values();
            let frac = self.fractional(&x);
            if steps == 1 {
                frac0 = frac.len();
            }
            frac_min = frac_min.min(frac.len());
            if frac0 > 0 {
                self.heur_close = 1.0 - frac_min as f64 / frac0 as f64;
            }
            if frac.is_empty() {
                found = self.try_lp_solution();
                if verbose {
                    eprintln!("MIP:   dive reached an integral LP at depth {} (accepted {found}, objective {}, {backtracks} backtracks)", decisions.len(), self.lp.objective() + p.offset);
                }
                break;
            }
            // 丸める列と最初に試す向きを選ぶ (スコアの小さいもの)
            let mut pick: Option<(usize, f64, bool, f64)> = None; // (列, 値, 上へ, スコア)
            // 線探索は SCIP の `lpsolvefreq` 0 と同じく、同じ LP 解の候補を点数の順に続けて固定し、変わった境界が列の
            // `lpresolvedomchgquot` (SCIP の既定 0.15) を超えたら LP を解き直す (下の「まとめて固定する分」で止める)
            // 試作 `ENOMOTO_MIP_DIVEBUDGET` ([`super::solver::divebudget_on`]) の木の中のダイビングは、全種類をこの形にする
            let ls_multi = (kind == DiveKind::LineSearch || self.dive_scip) && !no_multi;
            let multi = if ls_multi {
                frac.len()
            } else if multi_div > 0 && !no_multi && frac.len() >= multi_min {
                frac.len() / multi_div
            } else {
                1
            };
            scored.clear();
            for &(j, v) in &frac {
                let f = v - v.floor();
                let (dl, ul) = self.locks[j];
                let binary = self.dom.global_lo[j] == 0.0 && self.dom.global_up[j] == 1.0;
                let (up, score) = match kind {
                    DiveKind::Fractional => {
                        // SCIP の fracdiving: 片側に自明に丸められる列は反対側へ (自明な側は後でいつでも選べる)。
                        // それ以外は近い整数へ。自明に丸められる列・2 値でない列は後回し。
                        let (may_down, may_up) = (dl == 0, ul == 0);
                        let up = if may_down && !may_up {
                            true
                        } else if may_up && !may_down {
                            false
                        } else {
                            f >= 0.5
                        };
                        let dist = if up { 1.0 - f } else { f };
                        (up, dist + if may_down || may_up { 1.0 } else { 0.0 } + if binary { 0.0 } else { 0.5 })
                    }
                    DiveKind::VectorLength => {
                        // SCIP の veclendiving: 目的値の悪くなる向きに丸め、(目的値の悪化) / (列の長さ + 1) の小さい列から
                        // (長い列を 1 にすると多くの行が満たされる。集合被覆・分割向け)
                        let up = p.cost[j] >= 0.0;
                        let dist = if up { 1.0 - f } else { f };
                        let delta = p.cost[j].abs() * dist + 1e-6 * dist;
                        (up, delta / (cols[j].len() as f64 + 1.0))
                    }
                    DiveKind::Coefficient => {
                        // SCIP の coefdiving: lock の少ない向きへ丸め、その lock 数の少ない列から (同数なら近いもの)。
                        // 自明に丸められる列 (lock 0) は後回し
                        let up = if dl != ul { ul < dl } else { f >= 0.5 };
                        let lk = if up { ul } else { dl };
                        let dist = if up { 1.0 - f } else { f };
                        let trivial = if dl == 0 || ul == 0 { 1e6 } else { 0.0 };
                        (up, trivial + lk as f64 + dist + if binary { 0.0 } else { 0.5 })
                    }
                    DiveKind::Pseudocost | DiveKind::ObjPscost => {
                        // SCIP の pscostdiving: 端に近ければその側、そうでなければ擬費用の小さい側へ。
                        // (この側の費用) / (反対側の費用) の小さい、向きのはっきりした列から
                        let (cu, cd) = (self.pc.cost_up(j) * (1.0 - f), self.pc.cost_down(j) * f);
                        let up = if f < 0.3 {
                            false
                        } else if f > 0.7 {
                            true
                        } else {
                            cu < cd
                        };
                        let (this, other) = if up { (cu, cd) } else { (cd, cu) };
                        (up, (this + 1e-6) / (other + 1e-6) + if binary { 0.0 } else { 1.0 })
                    }
                    DiveKind::Guided => {
                        // SCIP の guideddiving: 暫定解の値の側へ、暫定解との差の小さい列から
                        let g = guide.as_ref().unwrap()[j];
                        let up = g >= v;
                        ((up), (g - v).abs() + if binary { 0.0 } else { 0.5 })
                    }
                    DiveKind::Farkas => {
                        // 目的値の良くなる向き (費用 0 なら近い側) へ、費用の絶対値の大きい列から
                        let c = p.cost[j];
                        let up = if c != 0.0 { c < 0.0 } else { f >= 0.5 };
                        let dist = if up { 1.0 - f } else { f };
                        (up, -c.abs() / (1.0 + cmax) + 0.01 * dist + if binary { 0.0 } else { 0.5 })
                    }
                    DiveKind::LineSearch => {
                        // SCIP の linesearchdiving (`divesetGetScoreLinesearchdiving`): 根の LP 解 r から今の値 v への直線を
                        // 延ばした向きへ丸め、整数値に届くまでの距離 / |v - r| の小さい列から。その向きに自明に丸められる列は
                        // 1000 倍で後回し、根と同じ値の列は最後 (SCIP は無限大)
                        let r = ls_root.as_ref().unwrap()[j];
                        let eps = 1e-6;
                        if v < r - eps {
                            let q = (f + 1e-12) / (r - v);
                            (false, if dl == 0 { 1000.0 * q } else { q })
                        } else if v > r + eps {
                            let q = (1.0 - f + 1e-12) / (v - r);
                            (true, if ul == 0 { 1000.0 * q } else { q })
                        } else {
                            (false, 1e300)
                        }
                    }
                    DiveKind::Conflict => {
                        // 衝突制約の lock の少ない向きへ (同数なら通常の lock、それも同数なら近い側)
                        let (cdl, cul) = clocks[j];
                        let up = if cdl != cul { cul < cdl } else if dl != ul { ul < dl } else { f >= 0.5 };
                        let lk = if up { cul } else { cdl };
                        let dist = if up { 1.0 - f } else { f };
                        (up, lk as f64 + dist + if binary { 0.0 } else { 0.5 })
                    }
                };
                if multi > 1 {
                    scored.push((score, j, v, up));
                }
                if pick.is_none_or(|(_, _, _, s)| score < s) {
                    pick = Some((j, v, up, score));
                }
            }
            let (j, v, up_first, _) = pick.unwrap();
            if verbose && env_str!("ENOMOTO_MIP_DEBUG_DIVESTEP").is_some() {
                eprintln!("DIVESTEP {steps} j={j} v={v:.9} up={up_first} nfrac={} it={} obj={:.9e}", frac.len(), self.lp.total_iterations() - it_start, self.lp.objective());
                if steps <= 2 {
                    use std::hash::{Hash, Hasher};
                    let mut h = std::collections::hash_map::DefaultHasher::new();
                    format!("{:?}", self.lp.basis()).hash(&mut h);
                    let hb = h.finish();
                    let mut h = std::collections::hash_map::DefaultHasher::new();
                    for (a, b) in self.dom.lo.iter().zip(&self.dom.up) { a.to_bits().hash(&mut h); b.to_bits().hash(&mut h); }
                    let mut h2 = std::collections::hash_map::DefaultHasher::new();
                    for v in &x { v.to_bits().hash(&mut h2); }
                    eprintln!("DIVESTEP hash basis {hb:x} dom {:x} x {:x} rows {}", h.finish(), h2.finish(), self.lp.num_rows());
                }
            }
            let before = self.dom.stack_len();
            // まとめて固定する分 (最良の列は後で LP を解きながら固定する)
            let mut extras = 0usize;
            if multi > 1 && scored.len() > 1 {
                let k = multi.min(scored.len());
                let ord = |a: &(f64, usize, f64, bool), b: &(f64, usize, f64, bool)| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1));
                scored.select_nth_unstable_by(k - 1, ord);
                scored.truncate(k);
                scored.sort_by(ord);
                let ls_cap = (0.15 * p.n as f64) as usize;
                for &(_, ej, ev, eup) in scored.iter() {
                    if ej == j {
                        continue;
                    }
                    if ls_multi && self.dom.stack_len() - before > ls_cap {
                        break;
                    }
                    let b2 = self.dom.stack_len();
                    if eup {
                        self.dom.tighten_lower(p, ej, ev.ceil());
                    } else {
                        self.dom.tighten_upper(p, ej, ev.floor());
                    }
                    if self.dive_propagate(b2) {
                        extras += 1;
                    } else {
                        if self.dng_on('c') {
                            self.dive_learn_prop();
                        }
                        self.dom.backtrack_to(p, b2);
                    }
                }
            }
            if self.dive_try(j, v, up_first, budget, it_start, search_bound) {
                decisions.push((j, v, up_first, before, false));
                no_multi = false;
                continue;
            }
            if self.dive_try(j, v, !up_first, budget, it_start, search_bound) {
                decisions.push((j, v, !up_first, before, true));
                no_multi = false;
                continue;
            }
            if extras > 0 {
                // まとめた固定を戻して 1 列だけでやり直す
                self.dom.backtrack_to(p, before);
                self.sync_lp();
                no_multi = true;
                continue;
            }
            // 両側とも駄目: 反対側を試していない決定まで戻ってそちらに変える
            loop {
                if backtracks >= max_bt {
                    if verbose {
                        eprintln!("MIP:   dive stopped at depth {} with {} fractional ({backtracks} backtracks)", decisions.len(), frac.len());
                    }
                    break 'dive;
                }
                let Some((dj, dv, dup, dpos, tried)) = decisions.pop() else {
                    if verbose {
                        eprintln!("MIP:   dive exhausted ({backtracks} backtracks)");
                    }
                    break 'dive;
                };
                self.dom.backtrack_to(p, dpos);
                self.sync_lp();
                if tried {
                    continue;
                }
                backtracks += 1;
                if self.dive_try(dj, dv, !dup, budget, it_start, search_bound) {
                    decisions.push((dj, dv, !dup, dpos, true));
                    break;
                }
            }
        }
        self.dom.backtrack_to(p, pos);
        self.sync_lp();
        self.lp.restore_state(&saved);
        found
    }

    /// 試作 `ENOMOTO_MIP_OBJDIVE` (analysis/objdive_20261121): 目的を外したダイビング (SCIP の objpscostdiving の簡略版)。
    /// 境界を締める代わりに LP の目的関数を変えて潜る。LP の目的は w × c / max|c| に押した列の項 (上へなら -s、下へなら +s) を
    /// 足したもので、w は 1 から段ごとに `ENOMOTO_T_MIP_OBJDIVE_DEPTHFAC` (0.5) 倍に減らす (元の目的を段々外す)。押す列と向きは
    /// 擬費用ダイビングと同じ選び方 (端に近ければその側、そうでなければ擬費用の小さい側、向きのはっきりした列から)。
    /// 同じ向きにもう一度選ばれた列は押す強さ s を 2 倍にし (1 から始めて `ENOMOTO_T_MIP_OBJDIVE_PUSHES` (3) 回まで)、
    /// 反対の向きに選ばれた列・押し切った列・押す向きの境界が無限の列 (押すと非有界になりうる) は、その向きの整数に境界を締めて
    /// 伝播し LP を解く (伝播か LP が駄目なら反対側、両側とも駄目なら止める)。LP 解が整数になったら元の目的に戻して解として試す
    /// ([`Self::try_lp_solution`]: 整数を固定して連続の列を元の目的で解き直すのも含む)。目的値の打ち切りは使わない。
    /// `budget` は LP 反復の上限。定義域・LP・目的は戻す。
    pub(super) fn obj_pscost_dive(&mut self, budget: u64) -> bool {
        let p = self.p;
        let n = p.n;
        let verbose = self.params.verbose && (self.nodes <= 1 || env_str!("ENOMOTO_MIP_DEBUG_DIVE").is_some());
        let saved = self.lp.save_state();
        let pos = self.dom.stack_len();
        let it_start = self.lp.total_iterations();
        let cmax = p.cost.iter().fold(0.0f64, |m, c| m.max(c.abs()));
        let scale = if cmax > 0.0 { 1.0 / cmax } else { 0.0 };
        let depthfac = tunable!("ENOMOTO_T_MIP_OBJDIVE_DEPTHFAC", 0.5, f64);
        let max_push = tunable!("ENOMOTO_T_MIP_OBJDIVE_PUSHES", 8u32, u32);
        let mut w = 1.0f64;
        // 列ごとの (押した向き (0 なし・1 上・2 下), 押した回数) と目的の項
        let mut pushed = vec![(0u8, 0u32); n];
        let mut push = vec![0.0f64; n];
        let mut found = false;
        let mut steps = 0usize;
        let (mut npush, mut nfix, mut nflip, mut nback) = (0usize, 0usize, 0usize, 0usize);
        let multi_div = tunable!("ENOMOTO_T_MIP_OBJDIVE_MULTI_DIV", 10usize, usize);
        let mut why = "budget";
        let (mut frac0, mut frac_min) = (0usize, usize::MAX);
        self.heur_close = 0.0;
        let lims = |s: &Self| SolveLimits { iteration_limit: budget.saturating_sub(s.lp.total_iterations() - it_start).max(100), cutoff: f64::INFINITY, deadline: s.deadline };
        loop {
            steps += 1;
            if steps > 4 * n + 10 || self.time_up() || self.lp.total_iterations() - it_start > budget {
                break;
            }
            if self.poll_found_solution() {
                why = "other thread found a solution";
                break;
            }
            let x = self.lp.col_values();
            let frac = self.fractional(&x);
            if steps == 1 {
                frac0 = frac.len();
            }
            frac_min = frac_min.min(frac.len());
            if frac0 > 0 {
                self.heur_close = 1.0 - frac_min as f64 / frac0 as f64;
            }
            if frac.is_empty() {
                self.lp.set_costs(&p.cost);
                found = self.try_lp_solution();
                why = "integral";
                if env_str!("ENOMOTO_MIP_DEBUG_OBJDIVE").is_some() {
                    let z: f64 = (0..n).map(|k| p.cost[k] * x[k]).sum::<f64>() + p.offset;
                    eprintln!("MIP:   objective pseudocost dive: integral point objective {z:.6e} (incumbent {:?})", self.incumbent.as_ref().map(|(z, _)| *z));
                }
                break;
            }
            // 押す列: スコアの小さい方から k = max(1, 分数の列の数 / `ENOMOTO_T_MIP_OBJDIVE_MULTI_DIV` (10)) 本
            let mut cands: Vec<(f64, usize, f64, bool)> = frac
                .iter()
                .map(|&(j, v)| {
                    let f = v - v.floor();
                    let binary = self.dom.global_lo[j] == 0.0 && self.dom.global_up[j] == 1.0;
                    let (cu, cd) = (self.pc.cost_up(j) * (1.0 - f), self.pc.cost_down(j) * f);
                    let up = if f < 0.3 {
                        false
                    } else if f > 0.7 {
                        true
                    } else {
                        cu < cd
                    };
                    let (this, other) = if up { (cu, cd) } else { (cd, cu) };
                    ((this + 1e-6) / (other + 1e-6) + if binary { 0.0 } else { 1.0 }, j, v, up)
                })
                .collect();
            let k = (frac.len() / multi_div.max(1)).max(1).min(cands.len());
            let ord = |a: &(f64, usize, f64, bool), b: &(f64, usize, f64, bool)| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1));
            if k < cands.len() {
                cands.select_nth_unstable_by(k - 1, ord);
                cands.truncate(k);
            }
            cands.sort_by(ord);
            w *= depthfac;
            let step_pos = self.dom.stack_len();
            let mut hard_any = false;
            for &(_, j, v, up) in &cands {
                let dirbit = if up { 1u8 } else { 2u8 };
                let open_inf = if up { self.dom.up[j].is_infinite() } else { self.dom.lo[j].is_infinite() };
                let (pd, pk) = pushed[j];
                // `ENOMOTO_MIP_OBJDIVE` に `f` を含む: 反対の向きに選ばれた列も締める (既定は向きを変えて押し直す)
                if open_inf || (pd != 0 && pd != dirbit && objdive_flag('f')) || pk >= max_push {
                    // 境界を締める (伝播が駄目なら反対側、それも駄目なら締めない)
                    push[j] = 0.0;
                    for dir in [up, !up] {
                        let before = self.dom.stack_len();
                        if dir {
                            self.dom.tighten_lower(p, j, v.ceil());
                        } else {
                            self.dom.tighten_upper(p, j, v.floor());
                        }
                        if self.dive_propagate(before) {
                            hard_any = true;
                            nfix += 1;
                            nflip += (dir != up) as usize;
                            break;
                        }
                        if self.dng_on('c') {
                            self.dive_learn_prop();
                        }
                        self.dom.backtrack_to(p, before);
                    }
                } else {
                    pushed[j] = (dirbit, pk + 1);
                    let s = (1u64 << pk.min(30)) as f64;
                    push[j] = if up { -s } else { s };
                    npush += 1;
                }
            }
            if hard_any {
                self.sync_lp();
            }
            let c: Vec<f64> = (0..n).map(|k| w * scale * p.cost[k] + push[k]).collect();
            self.lp.set_costs(&c);
            let it0 = self.lp.total_iterations();
            let mut st = if hard_any { self.lp.solve(&lims(self)) } else { self.lp.solve_primal(&lims(self)) };
            self.heur_iters += self.lp.total_iterations() - it0;
            if st == LpStatus::Infeasible && hard_any {
                // LP の実行不能から学ぶ (試作 `ENOMOTO_MIP_DIVENOGOOD` の `f`。LP の目的は変えてあるが、実行不能の証明は目的に頼らない)
                self.dive_learn_lp(st);
                // この段の締めを全部戻し、締めた列を 1 本ずつ (スコアの順) 通常のダイビングと同じく両側を試して締める。
                // 最初に LP が最適になった所でこの段を終える。どの列も両側とも駄目なら止める
                self.dom.backtrack_to(p, step_pos);
                self.sync_lp();
                nback += 1;
                let hard: Vec<(usize, f64, bool)> = cands.iter().filter(|&&(_, j, _, _)| push[j] == 0.0).map(|&(_, j, v, up)| (j, v, up)).collect();
                'one: for &(j, v, up) in &hard {
                    for dir in [up, !up] {
                        let before = self.dom.stack_len();
                        if dir {
                            self.dom.tighten_lower(p, j, v.ceil());
                        } else {
                            self.dom.tighten_upper(p, j, v.floor());
                        }
                        if !self.dive_propagate(before) {
                            if self.dng_on('c') {
                                self.dive_learn_prop();
                            }
                            self.dom.backtrack_to(p, before);
                            continue;
                        }
                        self.sync_lp();
                        let it0 = self.lp.total_iterations();
                        st = self.lp.solve(&lims(self));
                        self.heur_iters += self.lp.total_iterations() - it0;
                        if st == LpStatus::Optimal {
                            break 'one;
                        }
                        self.dive_learn_lp(st);
                        self.dom.backtrack_to(p, before);
                        self.sync_lp();
                        if st != LpStatus::Infeasible {
                            break 'one;
                        }
                    }
                }
            }
            if st != LpStatus::Optimal {
                why = match st {
                    LpStatus::IterationLimit | LpStatus::TimeLimit => "budget",
                    LpStatus::Infeasible => "infeasible",
                    _ => "LP failed",
                };
                break;
            }
        }
        if verbose || env_str!("ENOMOTO_MIP_DEBUG_OBJDIVE").is_some() {
            eprintln!(
                "MIP:   objective pseudocost dive: {why} (found {found}, {steps} steps, {npush} pushes, {nfix} fixes ({nflip} flipped, {nback} undone), fractional {frac0} -> {}, {} iterations of {budget}, node {})",
                if frac_min == usize::MAX { 0 } else { frac_min },
                self.lp.total_iterations() - it_start,
                self.nodes
            );
        }
        self.lp.set_costs(&p.cost);
        self.dom.backtrack_to(p, pos);
        self.sync_lp();
        self.lp.restore_state(&saved);
        found
    }

    /// ダイビングの 1 つの決定: 列 `j` を `v` の上 (下) の整数に締め、伝播して LP を解く。LP が最適で目的値が
    /// `search_bound` と打ち切り値より小さければ真。駄目なら定義域を戻して偽。
    fn dive_try(&mut self, j: usize, v: f64, up: bool, budget: u64, it_start: u64, search_bound: f64) -> bool {
        let p = self.p;
        let before = self.dom.stack_len();
        if up {
            self.dom.tighten_lower(p, j, v.ceil());
        } else {
            self.dom.tighten_upper(p, j, v.floor());
        }
        // 伝播 (試作 `ENOMOTO_MIP_DIVENOGOOD` の `p` なら衝突のプールも)。矛盾したら衝突解析 (`c`、従来の `ENOMOTO_MIP_DIVE_CONFLICTS` も)
        let prop_ok = self.dive_propagate(before);
        if !prop_ok {
            self.dive_learn_prop();
        }
        // 求解の時間の上限 (`deadline`) を過ぎていたら LP を解き始めない。片方の向きの LP が期限で打ち切られると、呼び出し側はもう片方の向きを
        // 試し、期限の後に LU 分解から始めていた (cryptanalysiskb128n5obj16 の 1 スレッド、行 5.5 万で 1 回 0.5〜1 秒の超過。
        // analysis/hang_20261117/README.md)。期限を過ぎたときだけ道筋が変わる。`ENOMOTO_MIP_DIVE_NO_DEADLINE` で見ない (切り分け用)
        let past = env_str!("ENOMOTO_MIP_DIVE_NO_DEADLINE").is_none() && self.deadline.is_some_and(|d| Instant::now() >= d);
        if prop_ok && !past {
            self.sync_lp();
            let it0 = self.lp.total_iterations();
            // 試作 `ENOMOTO_MIP_DIVEBUDGET` の木の中のダイビングは、SCIP の `solveLP` と同じく LP 1 回に最低 `MINLPITER`
            let lp_min = if self.dive_scip { super::solver::DIVE_MINLPITER } else { 1000 };
            let lim = budget.saturating_sub(self.lp.total_iterations() - it_start).max(lp_min);
            let st = self.lp.solve(&self.limits_k(lim, 2));
            self.heur_iters += self.lp.total_iterations() - it0;
            if st == LpStatus::Optimal && self.lp.objective() + p.offset < search_bound.min(self.prune_limit()) {
                return true;
            }
            // LP の実行不能から学ぶ (試作 `ENOMOTO_MIP_DIVENOGOOD` の `f`。目的値の打ち切りで止まった LP からは学ばない)
            self.dive_learn_lp(st);
        }
        self.dom.backtrack_to(p, before);
        self.sync_lp();
        false
    }

    /// Feasibility Pump (根で暫定解がないときに使う)。LP は根の最適解の状態から始め、最後に戻す。
    pub(super) fn feasibility_pump(&mut self, root_iters: u64) -> bool {
        self.hs_run("feasibility_pump", |s| s.feasibility_pump_hs(root_iters))
    }

    fn feasibility_pump_hs(&mut self, root_iters: u64) -> bool {
        let p = self.p;
        let n = p.n;
        if !p.is_int.iter().any(|&b| b) {
            return false;
        }
        let saved = self.lp.save_state();
        fp_stat(0, 1);
        // 終わり方 (FP_STATS の 6〜11)。既定は 100 回
        let mut end = 11usize;
        let budget = self.fp_iter_cap.map_or(1000 + 5 * root_iters, |c| c.min(1000 + 5 * root_iters));
        let it_start = self.lp.total_iterations();
        let mut seen: HashSet<Vec<i64>> = HashSet::default();
        let ints: Vec<usize> = (0..n).filter(|&j| p.is_int[j]).collect();
        let mut found = false;
        // Objective Feasibility Pump: 距離関数に元の目的関数を重み alpha で混ぜ、反復ごとに減衰させる。
        let cnorm = p.cost.iter().map(|c| c * c).sum::<f64>().sqrt();
        let mut alpha = if cnorm > 0.0 { 1.0f64 } else { 0.0 };
        // 近さの指標 ([`Solver::heur_close`]): LP 解と丸めた点の距離の、最初の回に対する最小の割合
        let (mut d0, mut dmin) = (0.0f64, f64::INFINITY);
        // 試作 `ENOMOTO_MIP_FP_STAGE3` の点: LP 解にいちばん近かった丸めの点
        let mut best_r: Option<Vec<f64>> = None;
        self.heur_close = 0.0;
        for _pass in 0..crate::noconst_pre::or(crate::noconst_pre::Np::FpIt, usize::MAX, 100) {
            if self.time_up() || self.lp.total_iterations() - it_start > budget || self.poll_found_solution() {
                end = 9;
                break;
            }
            // `ENOMOTO_MIP_TICKFILL` の `h`: 1 回ごとの、点・費用の写しと走査 (LUM)、整数列の丸め・並べ替え・鍵 (HEUR)
            if crate::ticks::tickfill('h') {
                crate::ticks::add(crate::ticks::LUM, 8 * n as u64);
                crate::ticks::add(crate::ticks::HEUR, ints.len() as u64);
            }
            let x = self.lp.col_values();
            if self.fractional(&x).is_empty() {
                // LP 解が整数: 元の費用でなくても実行可能解
                found = self.try_lp_solution();
                end = 6;
                break;
            }
            let mut r = x.clone();
            for &j in &ints {
                let th = 0.4 + 0.2 * self.rand();
                r[j] = (x[j] + 1.0 - th).floor().clamp(self.dom.lo[j], self.dom.up[j]);
            }
            let d: f64 = ints.iter().map(|&j| (x[j] - r[j]).abs()).sum();
            if d0 == 0.0 {
                d0 = d;
            }
            if d <= dmin {
                best_r = Some(r.clone());
            }
            dmin = dmin.min(d);
            if d0 > 0.0 {
                self.heur_close = 1.0 - dmin / d0;
            }
            let mut key: Vec<i64> = ints.iter().map(|&j| r[j] as i64).collect();
            let mut cycles = 0;
            while seen.contains(&key) && cycles < 2 {
                // 循環: ランダムに 10 個を反転
                for _ in 0..10 {
                    let k = (self.rand() * ints.len() as f64) as usize % ints.len();
                    let j = ints[k];
                    let v = if r[j] > x[j] { x[j].floor() } else if r[j] < x[j] { x[j].ceil() } else if r[j] < self.dom.up[j] { self.dom.up[j] } else { self.dom.lo[j] };
                    r[j] = v.clamp(self.dom.lo[j], self.dom.up[j]);
                    key[k] = r[j] as i64;
                }
                cycles += 1;
            }
            if seen.contains(&key) {
                // 試作 `ENOMOTO_MIP_LSBOOST` の `f` (cuOpt の FP): 循環で終わらず、この丸めの点から FJ2・Local-MIP を回す (第 3 段と同じ秒の上限で、
                // Local-MIP のやり直しの判断まで)。解がなければ、整数列を乱数で崩して (Local-MIP のやり直しと同じ 1 割) ポンプを続ける。
                // 回数と予算は今のポンプの上限 (100 回・反復の予算) のまま
                if super::lsboost('f') && !self.time_up() {
                    let (cap, _, _, _) = self.fp_stage3_cap();
                    let (lo, up) = (self.dom.lo.clone(), self.dom.up.clone());
                    if self.fp_stage3_ls(&r, &lo, &up, cap, true) {
                        found = true;
                        end = 7;
                        break;
                    }
                    for (k, &j) in ints.iter().enumerate() {
                        if lo[j].is_finite() && up[j].is_finite() && self.rand() < 0.1 {
                            r[j] = (lo[j] + ((up[j] - lo[j] + 1.0) * self.rand()).floor()).min(up[j]);
                            key[k] = r[j] as i64;
                        }
                    }
                    seen.clear();
                } else {
                    end = 8;
                    break;
                }
            }
            seen.insert(key);
            // 丸めた点の固定と伝播で実行可能解になるか
            // 伝播を使った丸め (Feasibility Pump 2.0): 整数に近い列から固定して伝播し、後の列は締まった
            // 定義域の中で丸める。矛盾したらそこで伝播を止める。得た点を距離の目標にする。
            let mut order = ints.clone();
            order.sort_by(|&a, &b| (x[a] - r[a]).abs().total_cmp(&(x[b] - r[b]).abs()));
            let mut rp = r.clone();
            fp_stat(2, 1);
            let pr = self.propagate_rounding(&r, &order, Some(&mut rp));
            let (how, at) = PR_LAST.with(|c| c.get());
            match how {
                1 => {
                    fp_stat(3, 1);
                    fp_stat(12, at);
                }
                2 => fp_stat(4, 1),
                _ if !pr => fp_stat(5, 1),
                _ => {}
            }
            if pr {
                found = true;
                end = 7;
                break;
            }
            r = rp;
            // 距離の目的
            let mut c = vec![0.0; n];
            for &j in &ints {
                let (dl, ul) = self.locks[j];
                if dl == 0 || ul == 0 {
                    continue;
                }
                let noise = 1e-4 * (self.rand() - 0.5);
                c[j] = if r[j] <= self.dom.lo[j] {
                    1.0
                } else if r[j] >= self.dom.up[j] {
                    -1.0
                } else if x[j] > r[j] {
                    1.0
                } else {
                    -1.0
                } + noise;
            }
            if alpha > 1e-3 {
                // 距離の項の大きさ (||Δ||) に目的関数の大きさを合わせて混ぜる
                let dnorm = c.iter().map(|v| v * v).sum::<f64>().sqrt();
                let w = alpha * dnorm.max(1.0) / cnorm;
                for j in 0..n {
                    c[j] = (1.0 - alpha) * c[j] + w * p.cost[j];
                }
            }
            alpha *= 0.9;
            self.lp.set_costs(&c);
            let it0 = self.lp.total_iterations();
            let lim = budget.saturating_sub(self.lp.total_iterations() - it_start).max(10);
            let st = self.lp.solve_primal(&SolveLimits { iteration_limit: lim, cutoff: f64::INFINITY, deadline: self.deadline });
            self.heur_iters += self.lp.total_iterations() - it0;
            if st != LpStatus::Optimal || self.lp.total_iterations() == it0 {
                if env_str!("ENOMOTO_MIP_FP_STATS").is_some() && self.params.verbose {
                    eprintln!("MIP: FP_STATS: LP stop at pass {_pass}: status {st:?}, {} iterations (limit {lim})", self.lp.total_iterations() - it0);
                }
                end = 10;
                break;
            }
        }
        fp_stat(end, 1);
        if found {
            fp_stat(1, 1);
        }
        self.lp.set_costs(&p.cost);
        self.lp.restore_state(&saved);
        // 試作 `ENOMOTO_MIP_HEUR_ADAPT` の `m` ([`super::solver::heur_adapt_flag`]): 外側の根から出したサブ MIP の中では第 3 段を回さない
        // (サブ MIP には暫定解がなく f_g = 1 で、第 3 段の孫 MIP がサブ MIP の時間を食う。analysis/comboharm_20261124/neos-1582420.md)
        // `ENOMOTO_MIP_FP_STAGE3=m` (analysis/fpst3_20261129 の 5 節): 同じく外側の求解だけで回す (`=1` はサブ MIP の中でも回し、小さな問題で
        // サブ MIP の残りの 0.1 倍の予算がそのまま足されていた: blend2 0.4 → 3〜7 秒)
        // 2026-11-29 に `m` を既定にした ([`fp_stage3_val`])。HEUR_ADAPT の扱い (`m`・f_g) は、`FP_STAGE3` を明示したかで今までどおり分ける
        // 試作 `ENOMOTO_MIP_INFRINS` ([`infrins_on`]): 外側の求解で解なしなら、いちばん近かった丸めの点を根の RINS の相手に残す
        if !found && infrins_on() && !self.params.submip && self.incumbent.is_none() {
            if let Some(r) = best_r.as_ref() {
                self.infeas_ref = Some(r.clone());
                if self.params.verbose {
                    eprintln!("MIP: INFRINS: feasibility pump found no solution; keeping its closest rounding as the RINS reference");
                }
            }
        }
        let st3v = fp_stage3_val();
        let st3_explicit = env_str!("ENOMOTO_MIP_FP_STAGE3").is_some();
        let stage3_sub_off = self.params.submip && ((super::solver::heur_adapt_flag('m') && !st3_explicit) || st3v.is_some_and(|v| v.contains('m')));
        if !found && !self.time_up() && !stage3_sub_off && (st3v.is_some() || super::solver::heur_adapt()) {
            if let Some(r) = best_r {
                let t3 = Instant::now();
                found = self.fp_stage3(&r);
                let k = if self.params.submip { 3 } else { 0 };
                FP3_STATS[k].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                FP3_STATS[k + 1].fetch_add(found as u64, std::sync::atomic::Ordering::Relaxed);
                FP3_STATS[k + 2].fetch_add(t3.elapsed().as_micros() as u64, std::sync::atomic::Ordering::Relaxed);
            }
        }
        found
    }

    /// FP の第 3 段の秒の上限 (と、手間で数えるか、壁時計の残り、HEUR_ADAPT の掛け目)。試作 `ENOMOTO_MIP_LSBOOST` の `f` (循環した点からの FJ2・Local-MIP) も同じ上限を使う
    fn fp_stage3_cap(&self) -> (f64, bool, f64, f64) {
        let remaining = self.secs_left();
        // 試作 `ENOMOTO_MIP_HEUR_ADAPT` ([`super::solver::heur_adapt`]): ノードと時間の上限に f_g を掛ける (`FP_STAGE3` だけなら 1)
        let fa = if super::solver::heur_adapt() && env_str!("ENOMOTO_MIP_FP_STAGE3").is_none() { self.adapt_gap_f() } else { 1.0 };
        // 試作 `ENOMOTO_MIP_SUBMIP_TICKS` の `f` (analysis/workcount_20261125): 残り時間を手間で数える (手間の期限があればその残り、なければ
        // 元の時間の上限 − 手間の経過。`ENOMOTO_MIP_TICKS` の `s`・`u` と同じ)。サブ MIP は手間の期限で止め、時間の上限は 10 倍の安全網。
        // 壁時計の残りで上限を決めると、サブ MIP の中で第 3 段を回したとき、止まる所が回ごとに変わっていた (neos-1582420)
        let tk_f = crate::ticks::submip_ticks('f');
        let remaining = if tk_f {
            if crate::ticks::has_budget() {
                crate::ticks::left() * 1e-9
            } else {
                (self.params.frac_tl() - (crate::ticks::total() - self.ticks0) * 1e-9).max(0.0)
            }
        } else if !self.params.submip && self.snap.is_none() && super::solver::det1t_rootcap() {
            // `ENOMOTO_MIP_DET1T` の `R` ([`super::solver::det1t_rootcap`]): 外側の求解では、残りを始めからの手間で数える。壁時計の残りだと、
            // ns1116954 1T では台の速さで上限が 4.7〜0.1 秒と変わり、解の出る・出ないが分かれた
            super::solver::det1t_left().unwrap_or(remaining)
        } else {
            remaining
        };
        let wall_left = self.secs_left();
        // 10 秒は、時間の上限のない求解で第 3 段を止める唯一の値なので残す (外すと秒が無限になる。analysis/noconst_20261224 §9.1)
        (fa * (0.1 * remaining).min(10.0), tk_f, wall_left, fa)
    }

    /// `ENOMOTO_MIP_FP_STAGE3` (2026-11-29 に `m` で既定化 [`fp_stage3_val`]。もとは試作、analysis/presym_20261123): Feasibility Pump が解を出さずに終わったら、
    /// LP 解にいちばん近かった丸めの点 `r` の周りをサブ MIP で探す (SCIP の heur_feaspump の stage 3)。元の行をそのまま持ち、目的は `r` からの
    /// 0-1 列の距離 (r = 下限の列は x、r = 上限の列は 上限 − x)。暫定解があれば「元の目的値が暫定解より良い」行を足す。ノードは 500 まで
    /// (他のサブ MIP と同じ)、時間は残りの 0.1 倍・10 秒まで (min relaxation と同じ)。得た解は元の問題の解なので暫定解の候補にする。
    /// 当方の FP は、連続列のある問題 (CMS750_4) で「整数列を全部固定すると連続列の LP が実行不能」で 179 回とも解を出さなかった
    fn fp_stage3(&mut self, r: &[f64]) -> bool {
        let p = self.p;
        let n = p.n;
        let (lo, up) = (self.dom.lo.clone(), self.dom.up.clone());
        let (mut cap, tk_f, wall_left, fa) = self.fp_stage3_cap();
        // `ENOMOTO_MIP_FP_STAGE3_LS` (2026-11-29 に `a` で既定化 [`fp_stage3_ls_val`]。analysis/fpstage3ls_20261125): 第 3 段を、`r` を出発点にした FJ2・Local-MIP
        // (前処理の早めの探索 [`super::feas_fj_lmip_early`] の 1 本の形、手間の期限も同じ物差し) で解く。予算は第 3 段のサブ MIP と同じ秒の上限。
        // `a` (や `1`) = FJ2・Local-MIP だけ、`b` = まず FJ2・Local-MIP (Local-MIP が出発点の周りで行き詰まってやり直すまで)、
        // 解がなければ残りの上限でサブ MIP
        // 2026-11-29 に `a` を既定にした ([`fp_stage3_ls_val`]。`=0`・`off` で第 3 段をサブ MIP で解く以前の形)
        let ls = fp_stage3_ls_val();
        if let Some(mode) = ls {
            let t = std::time::Instant::now();
            let tk_ls0 = crate::ticks::total();
            if self.fp_stage3_ls(r, &lo, &up, cap, mode == "b") {
                return true;
            }
            if mode != "b" {
                return false;
            }
            cap -= if tk_f { (crate::ticks::total() - tk_ls0) * 1e-9 } else { t.elapsed().as_secs_f64() };
            if cap <= 0.0 || self.time_up() {
                return false;
            }
        }
        let mut cost = vec![0.0; n];
        let mut offset = 0.0;
        let mut nd = 0usize;
        for j in 0..n {
            if !p.is_int[j] || lo[j] >= up[j] || !(lo[j] == 0.0 && up[j] == 1.0) {
                continue;
            }
            if r[j] <= 0.5 {
                cost[j] = 1.0;
            } else {
                cost[j] = -1.0;
                offset += 1.0;
            }
            nd += 1;
        }
        if nd == 0 {
            return false;
        }
        let mut rows = p.rows.clone();
        let mut row_lo = p.row_lo.clone();
        let mut row_up = p.row_up.clone();
        if let Some((z, _)) = self.incumbent.as_ref() {
            // 目的値 (定数項込み・最小化形) が暫定解より良い: c x + offset <= z - 刻み (刻みは目的の整数性が分かればそれ、なければ相対 1e-6)
            let step = self.p.objective_step().unwrap_or(0.0);
            let delta = if step > 0.0 { step } else { 1e-6 * z.abs().max(1.0) };
            let row: Vec<(usize, f64)> = (0..n).filter(|&j| p.cost[j] != 0.0).map(|j| (j, p.cost[j])).collect();
            if !row.is_empty() {
                rows.push(row);
                row_lo.push(f64::NEG_INFINITY);
                row_up.push(z - p.offset - delta);
            }
        }
        let sub = super::problem::MipProblem::from_rows(lo, up, cost, offset, 1.0, p.is_int.clone(), rows, row_lo, row_up);
        // `SUBMIP_TICKS` の `f`: 時間の上限は手間の上限の 10 倍 (壁時計の残りで頭打ち) の安全網
        let time_limit = if tk_f { (10.0 * cap).min(wall_left) } else { cap };
        let params = super::solver::MipParams { net: tk_f, ..super::solver::MipParams::submip_base(time_limit, ((500.0 * fa).round() as u64).max(1), self.params.seed) };
        let tk_prev = tk_f.then(|| crate::ticks::push_budget(cap.max(0.0) * 1e9));
        let res = super::solve_problem(&sub, params, true);
        if let Some(prev) = tk_prev {
            crate::ticks::pop_budget(prev);
        }
        self.heur_iters += res.lp_iterations;
        let ok = match res.x {
            Some(x) => {
                let keep = self.heur_label;
                self.heur_label = "FP stage 3";
                let ok = self.try_incumbent(x);
                self.heur_label = keep;
                ok
            }
            None => false,
        };
        if self.params.verbose {
            eprintln!("MIP:   FP stage 3: {nd} binary distance terms, status {:?}, nodes {}, objective (distance) {:?}, accepted {ok}", res.status, res.nodes, res.objective);
        }
        ok
    }

    /// 試作 `ENOMOTO_MIP_FP_STAGE3_LS` ([`Self::fp_stage3`]): 今の境界 `lo`/`up` の上で、丸めの点 `r` を出発点に FJ2 と Local-MIP を
    /// 交互に回す ([`super::feas_fj_lmip_early_from`] の 1 本の形。`ENOMOTO_MIP_TICKS` の `f` なら上限 `cap` 秒を手間で数え、時間は 10 倍の
    /// 安全網と求解の期限)。目的は元の目的 (サブ MIP の「r からの距離」は分枝限定を r の周りに留めるための目的で、局所探索は出発点で
    /// もう r の周りにいる。見つけた解はそのまま暫定解の候補なので、元の目的で磨く方が得)。暫定解があれば、サブ MIP と同じく
    /// 「目的値が暫定解より良い」行を足す。`until_restart` なら Local-MIP のやり直しの判断で止める
    fn fp_stage3_ls(&mut self, r: &[f64], lo: &[f64], up: &[f64], cap: f64, until_restart: bool) -> bool {
        let p = self.p;
        let n = p.n;
        // 試作 `ENOMOTO_MIP_FJSTALL` ([`super::fjstall`]): 解がない間、違反が減らなくなっていれば回さない
        let fs = (super::fjstall::on() && !self.params.submip && self.incumbent.is_none()).then(|| super::fjstall::sig(p, lo, up));
        let cap = fs.map_or(cap, |s| super::fjstall::cap(s, cap, self.params.verbose, "feasibility pump stage 3"));
        if cap <= 0.0 || n == 0 {
            return false;
        }
        let mut rows = p.rows.clone();
        let mut row_lo = p.row_lo.clone();
        let mut row_up = p.row_up.clone();
        if let Some((z, _)) = self.incumbent.as_ref() {
            let step = self.p.objective_step().unwrap_or(0.0);
            let delta = if step > 0.0 { step } else { 1e-6 * z.abs().max(1.0) };
            let row: Vec<(usize, f64)> = (0..n).filter(|&j| p.cost[j] != 0.0).map(|j| (j, p.cost[j])).collect();
            if !row.is_empty() {
                rows.push(row);
                row_lo.push(f64::NEG_INFINITY);
                row_up.push(z - p.offset - delta);
            }
        }
        let q = super::problem::MipProblem::from_rows(lo.to_vec(), up.to_vec(), p.cost.clone(), p.offset, 1.0, p.is_int.clone(), rows, row_lo, row_up);
        let salt = 0xF953_0000_0000_0003u64 ^ self.params.seed ^ self.rng;
        self.rand();
        let t = Instant::now();
        let debug = env_str!("ENOMOTO_MIP_FP_STAGE3_LS_DEBUG").is_some();
        let res = super::with_presolve_deadline(self.deadline, || super::feas_fj_lmip_early_from(&q, 1, cap, debug, salt, Some(r), until_restart));
        if let Some(s) = fs.filter(|_| res.is_none()) {
            super::fjstall::note(s, super::fjstall::FEAS_WORK.with(|c| c.get()));
        }
        let ok = match res {
            Some(x) => {
                let keep = self.heur_label;
                self.heur_label = "FP stage 3 LS";
                let ok = self.try_incumbent(x);
                self.heur_label = keep;
                ok
            }
            None => false,
        };
        if self.params.verbose || debug {
            let ncont = (0..n).filter(|&j| !p.is_int[j] && lo[j] < up[j]).count();
            eprintln!(
                "MIP:   FP stage 3 LS: cap {cap:.2}s, {:.2}s (ticks: the early FJ/Local-MIP line above), {ncont} free continuous columns, until restart {until_restart}, accepted {ok}",
                t.elapsed().as_secs_f64()
            );
        }
        ok
    }

    /// Feasibility Jump (重み付きの局所探索、LP 不要)。`effort` は列の評価回数の目安。
    pub(super) fn feasibility_jump(&mut self, effort: u64, time_cap: f64) -> bool {
        let seed = self.rng ^ 0x9E37_79B9_7F4A_7C15;
        self.rand();
        // 試作 `ENOMOTO_MIP_LSUNIFY` の `r` (analysis/lsunify_20261209): FJ と Local-MIP を 1 つの点・1 組の重みで、秒の上限 × 1e9 の手間だけ回す
        let found = if super::lsunify::on_1t() {
            let budget = time_cap.max(0.0) * 1e9;
            match self.orig.clone() {
                Some(o) => super::lsunify::mix_work(&o, &o.col_lo, &o.col_up, seed, budget),
                None => super::lsunify::mix_work(self.p, &self.dom.lo, &self.dom.up, seed, budget),
            }
        } else {
            let orig = self.orig.clone();
            let run = || match orig.as_ref() {
                Some(o) => fj_search(o, &o.col_lo, &o.col_up, effort, time_cap, seed, None),
                None => fj_search(self.p, &self.dom.lo, &self.dom.up, effort, time_cap, seed, None),
            };
            // `ENOMOTO_MIP_DET1T` の `J` ([`super::solver::det1t_fj`]): 上限を手間で数え、壁時計は番人 (上限の 10 倍と求解の期限の早い方) だけにする
            if super::solver::det1t_fj() {
                let net = Instant::now() + crate::cancel::secs(super::solver::net_secs(10.0 * time_cap));
                crate::ticks::with_fj_clock(self.deadline.map_or(net, |d| d.min(net)), run)
            } else {
                run()
            }
        };
        match found {
            Some(x) => {
                // 試作 `ENOMOTO_MIP_FJSYNC_LABEL=1` (既定では使わない。analysis/presym_20261123): 主のスレッドで同期して回した FJ (1 スレッドの道) の解にも、
                // FJ のスレッドの解と同じ名札を付ける。名札がないと「FJ の解だけ」(`inc_only_fj`) にならず、質の悪い FJ の解でも
                // 暫定解なし用のヒューリスティクス (`ENOMOTO_MIP_FJ_POOR_NOINC` など) が働かない (CMS750_4 の 1 スレッドは FJ の 767 から 600 秒動けなかった)
                let label = env_str!("ENOMOTO_MIP_FJSYNC_LABEL").is_some_and(|v| v != "0") || super::solver::heur_adapt();
                if label {
                    self.heur_label = "feasibility jump";
                }
                // 診断 `ENOMOTO_MIP_INCSRC_DIAG` の名札だけ (動きに効く `heur_label` は上のとおり)
                super::solver::INCSRC_TAG.with(|t| t.set("feasibility jump (sync)"));
                let r = self.try_incumbent(x);
                super::solver::INCSRC_TAG.with(|t| t.set(""));
                if label {
                    self.heur_label = "";
                }
                r
            }
            None => false,
        }
    }
}

/// 局所探索 (Local-MIP・ViolationLS 系、Feasibility Jump の発展): 違反している行を重み付きで減らす手を選ぶ。
/// FJ との違い: 行の重みの平滑化 (重みは確率的に増やし、満たされた行の重みは減らす)、逆戻りの禁止 (タブー)、
/// 改善する手がなければランダムな手、何度かの再出発、実行可能解が見つかったら目的値をそれより良くする行を
/// 足して続ける。戻り値は (最良の実行可能解, 違反の合計が最小だった点とその違反)。
/// [`local_search`] の結果 (実行可能解、違反最小の点とその違反量)。
pub(super) type LocalSearchResult = (Option<Vec<f64>>, Option<(Vec<f64>, f64)>);

thread_local! {
    /// [`local_search`] の手間の上限 (試作 `ENOMOTO_MIP_TIMEDEP` の `l`、呼び出し側のスレッドで置く。既定は無制限)
    pub(super) static LS_MAX_WORK: std::cell::Cell<u64> = const { std::cell::Cell::new(u64::MAX) };
    /// 最後の [`local_search`] の (歩数, 手間, 時間で止まったか)。表示用
    pub(super) static LS_LAST: std::cell::Cell<(u64, u64, bool)> = const { std::cell::Cell::new((0, 0, false)) };
}

pub(super) fn local_search(p: &MipProblem, lo: &[f64], up: &[f64], time_cap: f64, max_steps: u64, seed: u64) -> LocalSearchResult {
    let (n, m) = (p.n, p.m);
    let mut rng = seed | 1;
    let mut rand = move || {
        rng ^= rng >> 12;
        rng ^= rng << 25;
        rng ^= rng >> 27;
        ((rng.wrapping_mul(0x2545_F491_4F6C_DD1D) >> 11) as f64) / ((1u64 << 53) as f64)
    };
    // 試作 `ENOMOTO_MIP_TICKS` の `l` ([`super::ticks_on`]): 時間の上限 `time_cap` 秒を同じ量の手間 (ヒューリスティクスの重みで割った work) の
    // 上限にし、時間は 10 倍の安全網にする
    let tk_l = super::ticks_on('l');
    let t_end = Instant::now() + crate::cancel::secs(time_cap * if tk_l { 10.0 } else { 1.0 });
    if n == 0 {
        return (None, None);
    }
    // 目的値の行 (index m): c x <= obj_bound (実行可能解が見つかってから有効)
    let mut obj_bound = f64::INFINITY;
    let row_lo = |i: usize| if i < m { p.row_lo[i] } else { f64::NEG_INFINITY };
    let row_up = |i: usize, ob: f64| if i < m { p.row_up[i] } else { ob };
    let fix_f = super::solver::unify_fix('f');
    let viol = |i: usize, a: f64, ob: f64| -> f64 {
        let (rl, ru) = (row_lo(i), row_up(i, ob));
        if fix_f {
            return viol_narrow(a, rl, ru);
        }
        let tol = FEASTOL * (1.0 + a.abs().min(1e6));
        if a > ru + tol {
            a - ru
        } else if a < rl - tol {
            rl - a
        } else {
            0.0
        }
    };
    // 列ごとの (行, 係数)。目的値の行を含める
    let cols: Vec<Vec<(usize, f64)>> = (0..n)
        .map(|j| {
            let mut c = p.cols[j].clone();
            if p.cost[j] != 0.0 {
                c.push((m, p.cost[j]));
            }
            c
        })
        .collect();
    let start = |rand: &mut dyn FnMut() -> f64| -> Vec<f64> {
        (0..n)
            .map(|j| {
                let (l, u) = (lo[j], up[j]);
                let v = if rand() < 0.5 { 0.0f64.max(l).min(u.max(l)) } else if l.is_finite() && u.is_finite() && p.is_int[j] { (l + ((u - l + 1.0) * rand()).floor()).min(u) } else { 0.0f64.max(l).min(u.max(l)) };
                if v.is_finite() { v } else { 0.0 }
            })
            .collect()
    };
    let mut best_feas: Option<Vec<f64>> = None;
    let mut best_inf: Option<(Vec<f64>, f64)> = None;
    let mut steps_total = 0u64;
    // 試作 `ENOMOTO_MIP_TIMEDEP` の `l`: 触った非零の数 (`work`) で止める。上限は呼び出し側が `max_work` に入れる
    let max_work = LS_MAX_WORK.with(|c| c.get());
    let max_work = if tk_l { max_work.min((time_cap * 1e9 / crate::ticks::weight(crate::ticks::HEUR).max(1e-9)) as u64) } else { max_work };
    let mut work = 0u64;
    let mut by_time = false;
    'restart: for round in 0..1000 {
        let mut x = if round == 0 { (0..n).map(|j| { let v = 0.0f64.max(lo[j]).min(up[j].max(lo[j])); if v.is_finite() { v } else { 0.0 } }).collect() } else { start(&mut rand) };
        if let Some(b) = &best_feas {
            if rand() < 0.5 {
                x = b.clone();
            }
        }
        let mut act: Vec<f64> = (0..m).map(|i| p.rows[i].iter().map(|&(j, a)| a * x[j]).sum()).collect();
        act.push((0..n).map(|j| p.cost[j] * x[j]).sum());
        work += act.len() as u64 + p.rows.iter().map(|r| r.len() as u64).sum::<u64>();
        let mut w = vec![1.0f64; m + 1];
        let mut tabu_until = vec![0u64; n];
        let mut vset: Vec<usize> = Vec::new();
        let mut vpos = vec![usize::MAX; m + 1];
        for i in 0..=m {
            super::idxset::set_member(&mut vset, &mut vpos, i, viol(i, act[i], obj_bound) > 0.0);
        }
        let mut stall = 0u64;
        let mut best_round = f64::INFINITY;
        let mut step = 0u64;
        loop {
            step += 1;
            steps_total += 1;
            if steps_total >= max_steps || work >= max_work {
                break 'restart;
            }
            if step % 128 == 0 && Instant::now() >= t_end {
                by_time = true;
                break 'restart;
            }
            if vset.is_empty() {
                // 実行可能: 記録し、目的値をそれより良くする行を有効にして続ける
                let z = act[m];
                best_feas = Some(x.clone());
                // `ENOMOTO_MIP_LS_OBJ_STEP` (試作): 刻み 1e-6 |z| は目的値の行の許容誤差 FEASTOL (1 + |z|) より小さく、目的値の
                // 行が違反にならず (下で vset が空のまま) 最初の実行可能解で抜けていた (neos-950242 は 2639 歩・0.04 秒で 6 のまま)。
                // 目的関数が整数 (整数列だけに整数の係数) なら刻み 1、そうでなければ許容誤差の 2 倍以上にする
                let step_obj = if ls_obj_step_on() { ls_obj_step(p, z) } else { 1e-6 * z.abs().max(1.0) };
                obj_bound = z - step_obj;
                if viol(m, act[m], obj_bound) > 0.0 && vpos[m] == usize::MAX {
                    vpos[m] = vset.len();
                    vset.push(m);
                }
                if vset.is_empty() {
                    break 'restart;
                }
            }
            // 違反の合計 (目的値の行を除く) で最良の非実行可能点を記録
            let tv: f64 = vset.iter().filter(|&&i| i < m).map(|&i| viol(i, act[i], obj_bound)).sum();
            if tv < best_round - 1e-9 {
                best_round = tv;
                stall = 0;
                if best_inf.as_ref().is_none_or(|(_, v)| tv < *v) && tv > 0.0 {
                    best_inf = Some((x.clone(), tv));
                }
            } else {
                stall += 1;
                if stall > 20_000 {
                    continue 'restart;
                }
            }
            // 違反している行をいくつか標本にとり、その変数の「行を満たす値」への手を評価する
            let mut best: Option<(usize, f64, f64)> = None;
            for _ in 0..3.min(vset.len()) {
                let i = vset[(rand() * vset.len() as f64) as usize % vset.len()];
                let row: &[(usize, f64)] = if i < m { &p.rows[i] } else { &[] };
                work += if i < m { row.len() as u64 } else { n as u64 };
                let obj_row: Vec<(usize, f64)>;
                let row = if i == m {
                    obj_row = (0..n).filter(|&j| p.cost[j] != 0.0).map(|j| (j, p.cost[j])).collect();
                    &obj_row[..]
                } else {
                    row
                };
                for &(j, a) in row {
                    if lo[j] == up[j] || tabu_until[j] > step {
                        continue;
                    }
                    let (rl, ru) = (row_lo(i), row_up(i, obj_bound));
                    let need = if act[i] > ru { ru - act[i] } else { rl - act[i] };
                    let mut v = x[j] + need / a;
                    if p.is_int[j] {
                        v = if (need / a) > 0.0 { (v - 1e-9).ceil() } else { (v + 1e-9).floor() };
                    }
                    let v = v.clamp(lo[j], up[j]);
                    if v == x[j] || !v.is_finite() {
                        continue;
                    }
                    let d = v - x[j];
                    work += cols[j].len() as u64;
                    let mut gain = 0.0;
                    for &(r, b) in &cols[j] {
                        let before = viol(r, act[r], obj_bound);
                        let after = viol(r, act[r] + b * d, obj_bound);
                        gain += w[r] * (before - after);
                    }
                    if best.is_none_or(|(_, _, g)| gain > g) {
                        best = Some((j, v, gain));
                    }
                }
            }
            let mv = match best {
                Some((j, v, g)) if g > 1e-12 => Some((j, v)),
                _ => {
                    // 改善する手がない: 重みを更新し (平滑化: 確率 0.3 で満たされた行の重みを減らす)、ランダムな手
                    work += (m + 1) as u64;
                    if rand() < 0.3 {
                        for r in 0..=m {
                            if vpos[r] == usize::MAX && w[r] > 1.0 {
                                w[r] -= 1.0;
                            }
                        }
                    } else {
                        for &r in &vset {
                            w[r] += 1.0;
                        }
                    }
                    best.map(|(j, v, _)| (j, v)).filter(|_| rand() < 0.5)
                }
            };
            let Some((j, v)) = mv else { continue };
            work += cols[j].len() as u64;
            let d = v - x[j];
            x[j] = v;
            tabu_until[j] = step + 3 + (rand() * 10.0) as u64;
            for &(r, b) in &cols[j] {
                act[r] += b * d;
                super::idxset::set_member(&mut vset, &mut vpos, r, viol(r, act[r], obj_bound) > 0.0);
            }
        }
    }
    LS_LAST.with(|c| c.set((steps_total, work, by_time)));
    crate::ticks::add(crate::ticks::HEUR, work);
    if env_str!("ENOMOTO_MIP_LS_DEBUG").is_some() {
        eprintln!("MIP:   [ls debug] n {n} m {m} steps {steps_total} (max {max_steps}), work {work} (max {max_work}), by time {by_time}, cap {time_cap:.2}s, best {:?}, least violation {:?}", best_feas.as_ref().map(|x| p.objective(x)), best_inf.as_ref().map(|b| b.1));
    }
    (best_feas, best_inf)
}

/// [`local_search`] で実行可能解を見つけた後に目的値の行を付ける刻みを直す (既定で使う。`ENOMOTO_MIP_NO_LS_OBJ_STEP` で
/// 以前の刻み)。以前の刻み 1e-6·max(|z|,1) は行の許容誤差より小さく、行が違反にならないので最初の実行可能解で止まっていた
/// (neos-950242 は 6 で止まり、直すと 4 = 最適値)
pub(super) fn ls_obj_step_on() -> bool {
    env_str!("ENOMOTO_MIP_NO_LS_OBJ_STEP").is_none()
}

/// [`local_search`] の目的値の行の刻み (`ENOMOTO_MIP_LS_OBJ_STEP`): 目的関数が整数 (係数の非零が全て整数列で、値が整数) なら
/// 行の許容誤差 t = FEASTOL (1 + min(|z|, 1e6)) より大きい整数 (floor(t) + 1、|z| < 1e6 なら 1)、そうでなければ
/// max(1e-6 |z|, 4 t)。
fn ls_obj_step(p: &MipProblem, z: f64) -> f64 {
    let tol = FEASTOL * (1.0 + z.abs().min(1e6));
    let integral = (0..p.n).all(|j| p.cost[j] == 0.0 || (p.is_int[j] && (p.cost[j] - p.cost[j].round()).abs() <= 1e-9));
    if integral && p.cost.iter().any(|&c| c != 0.0) {
        tol.floor() + 1.0
    } else {
        (1e-6 * z.abs().max(1.0)).max(4.0 * tol)
    }
}

/// 実行可能性問題 (目的関数が全部 0) で FJ を延ばすか (既定で使う。`ENOMOTO_MIP_NO_FJ_FEAS_EXTEND` で使わない)。
/// `ENOMOTO_MIP_ROOT_GAP_EXIT` と組んで 40 問 + 16 問 (4 スレッド・60 秒、2 組) で ns1116954 が 2 組とも解け、40 問は変わらない。
/// 手元 16 スレッドでも確かめて既定にした
pub(super) fn fj_feas_extend(p: &MipProblem) -> bool {
    env_str!("ENOMOTO_MIP_NO_FJ_FEAS_EXTEND").is_none() && p.cost.iter().all(|&c| c == 0.0)
}

/// Feasibility Jump の探索本体 (Solver の状態に依らないので別スレッドでも動かせる)。`lo`/`up` は列の境界、
/// `seed` は乱数の種、`stop` が立ったら止める。実行可能な点が見つかれば返す。
pub(super) fn fj_search(p: &MipProblem, lo: &[f64], up: &[f64], effort: u64, time_cap: f64, seed: u64, stop: Option<&std::sync::atomic::AtomicBool>) -> Option<Vec<f64>> {
    fj_search_fb(p, lo, up, effort, time_cap, seed, stop, None)
}

/// FJ が解を見つけられないときの代わりの探索 (問題・列の境界を受け取る)。
pub(super) type FjFallback<'a> = &'a dyn Fn(&MipProblem, &[f64], &[f64]) -> Option<Vec<f64>>;

/// [`fj_search`] に、FJ がうまくいかないときの代わりの探索 `fallback` を付けたもの (`ENOMOTO_MIP_FJ_LOCALMIP`、試作)。
/// `fallback` があれば (並列の FJ のスレッドで、実行可能性問題でなければ)、種を変えた FJ2 を
/// `ENOMOTO_T_MIP_FJ_LOCALMIP_FAILS` (2) 回続けて解なしなら、残りを `fallback` (Local-MIP + 連鎖の手) に回す。
/// 1 回でも解があれば、以後は今までどおり (旧来の局所探索と種を変えた FJ2)
#[allow(clippy::too_many_arguments)]
pub(super) fn fj_search_fb(p: &MipProblem, lo: &[f64], up: &[f64], effort: u64, time_cap: f64, seed: u64, stop: Option<&std::sync::atomic::AtomicBool>, fallback: Option<FjFallback>) -> Option<Vec<f64>> {
    // HiGHS と同じ手順の Feasibility Jump ([`super::fj`]) を使う (`ENOMOTO_MIP_NO_FJ2` なら旧来の局所探索だけ)。旧来のものは
    // comp07-2idx・comp21-2idx・net12 などで解を見つけられず、最初の解が 30〜60 秒になっていた (FJ2 は 0.05〜0.2 秒)。
    // 93 問 (4 スレッド・60 秒・2 回): 主ギャップの和 14.91 -> 13.77、最初の解の時刻の幾何平均 3.88 -> 3.07 秒
    // (analysis/mip_primal_weakness_20261016.md)。HiGHS の FJ は改善のない手間の
    // 上限ですぐ止まる (nexp-150-20-8-5 では 0.13 秒で 549 を見つけて止まり、旧 FJ は 3 秒で 256 を見つけていた)。
    // 時間の上限が残っていれば (`ENOMOTO_MIP_FJ2_ONLY` でなければ)、種を変えた FJ2 と旧来の局所探索を続けて回し、
    // 目的値の最良のものを返す
    if env_str!("ENOMOTO_MIP_NO_FJ2").is_none() {
        // 時計: 壁時計、試作 `ENOMOTO_MIP_TICKS` の `j` ([`crate::ticks::vclock`]) なら手間
        let t0 = Instant::now();
        let c0 = crate::ticks::clock_secs(t0);
        let left = |cap: f64| (cap - (crate::ticks::clock_secs(t0) - c0)).max(0.0);
        let stopped = || stop.is_some_and(|f| f.load(std::sync::atomic::Ordering::Relaxed));
        let mut best = super::fj::fj2_search(p, lo, up, time_cap, seed, stop);
        if env_str!("ENOMOTO_MIP_FJ2_ONLY").is_some() {
            return best;
        }
        // `ENOMOTO_MIP_FJ_FEAS_EXTEND`: 目的関数が全部 0 (実行可能性問題) なら、見つかるまで種を変えた FJ2 だけを時間の上限まで
        // 繰り返す (見つかれば最適なのですぐ返す)。ns1116954 は 1 回の FJ2 が違反 1〜2 行で止まり、HiGHS も種 0 以外
        // (1〜5) では 60 秒で解を出せない (FJ の種の運)
        if stop.is_some() && fj_feas_extend(p) {
            let mut k = 1u64;
            while best.is_none() && left(time_cap) > 0.05 && !stopped() {
                best = super::fj::fj2_search(p, lo, up, left(time_cap), seed.wrapping_add(k.wrapping_mul(0x9E37_79B9_7F4A_7C15)), stop);
                k += 1;
            }
            if env_str!("ENOMOTO_MIP_FJ_DEBUG").is_some() {
                eprintln!("MIP:   FJ2 (feasibility problem): {k} tries, found {} ({:.2}s)", best.is_some(), t0.elapsed().as_secs_f64());
            }
            return best;
        }
        // 逐次 (止める印のない呼び出し) では主のスレッドを待たせるので、FJ2 で見つかれば終わり、見つからなければ旧来の
        // 局所探索を残り時間で回すだけにする
        if stop.is_none() {
            return if best.is_some() { best } else { fj_search_old(p, lo, up, effort, left(time_cap), seed, None) };
        }
        if let Some(fb) = fallback {
            let fails = tunable!("ENOMOTO_T_MIP_FJ_LOCALMIP_FAILS", 2u64, u64).max(1);
            let mut k = 1u64;
            while best.is_none() && k < fails && left(time_cap) > 0.05 && !stopped() {
                best = super::fj::fj2_search(p, lo, up, left(time_cap), seed.wrapping_add(k.wrapping_mul(0x9E37_79B9_7F4A_7C15)), stop);
                k += 1;
            }
            if best.is_none() && !stopped() {
                if env_str!("ENOMOTO_MIP_FJ_DEBUG").is_some() {
                    eprintln!("MIP:   FJ2: {k} tries without a solution, switching to Local-MIP ({:.2}s)", t0.elapsed().as_secs_f64());
                }
                return fb(p, lo, up);
            }
        }
        let better = |a: &Option<Vec<f64>>, b: Option<Vec<f64>>| -> Option<Vec<f64>> {
            match (a, b) {
                (Some(x), Some(y)) => Some(if p.objective(&y) < p.objective(x) { y } else { x.clone() }),
                (None, y) => y,
                (x, None) => x.clone(),
            }
        };
        // 旧来の局所探索 (残り時間の半分まで)
        if left(time_cap) > 0.0 && !stopped() {
            let r = fj_search_old(p, lo, up, effort, 0.5 * left(time_cap), seed ^ 0x5851_F42D_4C95_7F2D, stop);
            best = better(&best, r);
        }
        // 種を変えた FJ2 を時間の上限まで (`FJ_NOSOL_CAP` があれば、解がない間はその秒数まで延ばす)
        let ext = FJ_NOSOL_CAP.with(|c| c.get());
        let cap_now = |b: &Option<Vec<f64>>| if b.is_none() && ext > time_cap && !main_has_incumbent() { ext } else { time_cap };
        let mut k = 1u64;
        while left(cap_now(&best)) > 0.05 && !stopped() && k < if ext > 0.0 { 1024 } else { 64 } {
            let r = super::fj::fj2_search(p, lo, up, left(cap_now(&best)), seed.wrapping_add(k.wrapping_mul(0x9E37_79B9_7F4A_7C15)), stop);
            best = better(&best, r);
            k += 1;
        }
        if ext > 0.0 && env_str!("ENOMOTO_MIP_FJ_DEBUG").is_some() {
            eprintln!("MIP:   FJ2 (no-solution extension to {ext:.1}s): {k} seeds, found {} ({:.2}s)", best.is_some(), t0.elapsed().as_secs_f64());
        }
        return best;
    }
    fj_search_old(p, lo, up, effort, time_cap, seed, stop)
}

/// [`fj_search_old`] で列 `j` を動かす先の候補 (列の行がちょうど境界に着く値と、列の境界)。`cand` に入れる
fn fj_old_cands(p: &MipProblem, j: usize, x: &[f64], act: &[f64], lo: &[f64], up: &[f64], cand: &mut Vec<f64>) {
    cand.clear();
    for &(r, a) in &p.cols[j] {
        for b in [p.row_lo[r], p.row_up[r]] {
            if b.is_finite() {
                cand.push(x[j] + (b - act[r]) / a);
            }
        }
        if cand.len() > 64 {
            break;
        }
    }
    if lo[j].is_finite() {
        cand.push(lo[j]);
    }
    if up[j].is_finite() {
        cand.push(up[j]);
    }
}

/// 候補の値を境界の中に入れ、整数列なら両側に丸めた 2 つの値
fn fj_old_vals(p: &MipProblem, j: usize, c: f64, lo: &[f64], up: &[f64]) -> [f64; 2] {
    let v0 = c.max(lo[j]).min(up[j].max(lo[j]));
    if p.is_int[j] { [v0.floor().max(lo[j]), v0.ceil().min(up[j])] } else { [v0, v0] }
}

/// 旧来の Feasibility Jump 風の局所探索 (違反している行を 1 本選び、その行の変数の値を行の重み付きの違反が最小になる
/// 候補に動かす)。実行可能な点が見つかれば返す。
fn fj_search_old(p: &MipProblem, lo: &[f64], up: &[f64], effort: u64, time_cap: f64, seed: u64, stop: Option<&std::sync::atomic::AtomicBool>) -> Option<Vec<f64>> {
    let mut rng = seed | 1;
    let mut rand = move || {
        rng ^= rng >> 12;
        rng ^= rng << 25;
        rng ^= rng >> 27;
        ((rng.wrapping_mul(0x2545_F491_4F6C_DD1D) >> 11) as f64) / ((1u64 << 53) as f64)
    };
    {
        let (n, m) = (p.n, p.m);
        if n == 0 {
            return None;
        }
        let t_end = Instant::now() + crate::cancel::secs(time_cap);
        // 試作 `ENOMOTO_MIP_TICKS` の `j` ([`crate::ticks::vclock`]): 手間で数えて止める (手間の門も見る)
        let vc = crate::ticks::vclock();
        let tk_end = crate::ticks::total() + time_cap.max(0.0) * 1e9;
        // `ENOMOTO_MIP_DET1T` の `J` (1 スレッドの根の FJ): 手間で止めるが、ここの手間はふだん合計に足していないので足さない
        // (足すと、上限に当たらない問題でも後の手間の判定が全部ずれる)
        let fj_end = crate::ticks::fj_clock().map(|t| t + time_cap.max(0.0) * 1e9);
        let t_dbg = Instant::now();
        // 今の値の違反を量るときに触った列の要素 (`work` に入っていない分)
        let mut scan = 0u64;
        // 秒の見積もり (ns、`work` と `scan` の 1 つ。analysis/det1tfj_20261225/fit.py)
        const OLD_NS: [f64; 2] = [3.1, 6.5];
        let mut ns_last = 0.0;
        let mut work_last = 0u64;
        let lo = lo.to_vec();
        let up = up.to_vec();
        // 初期点: 0 に最も近い境界内の値
        let mut x: Vec<f64> = (0..n)
            .map(|j| {
                let v = 0.0f64.max(lo[j]).min(up[j].max(lo[j]));
                if v.is_finite() { v } else { 0.0 }
            })
            .collect();
        let mut act: Vec<f64> = (0..m).map(|i| p.rows[i].iter().map(|&(j, a)| a * x[j]).sum()).collect();
        let mut w = vec![1.0f64; m];
        let fix_f = super::solver::unify_fix('f');
        let viol = |i: usize, a: f64| -> f64 {
            if fix_f {
                return viol_narrow(a, p.row_lo[i], p.row_up[i]);
            }
            let tol = FEASTOL * (1.0 + a.abs().min(1e6));
            if a > p.row_up[i] + tol {
                a - p.row_up[i]
            } else if a < p.row_lo[i] - tol {
                p.row_lo[i] - a
            } else {
                0.0
            }
        };
        // 違反している行の集合 (位置の索引つき)
        let mut vset: Vec<usize> = Vec::new();
        let mut vpos = vec![usize::MAX; m];
        for i in 0..m {
            super::idxset::set_member(&mut vset, &mut vpos, i, viol(i, act[i]) > 0.0);
        }
        let mut last_move = vec![0u64; n];
        let mut work = 0u64;
        let mut step = 0u64;
        let mut cand: Vec<f64> = Vec::new();
        // 今の点で、違反した行に動かせる列があるかを調べ終えたか
        let mut stuck_seen = false;
        while work < effort {
            step += 1;
            if step % 256 == 0 && fj_end.is_some() {
                let ns = OLD_NS[0] * work as f64 + OLD_NS[1] * scan as f64;
                crate::ticks::fj_clock_add(ns - ns_last);
                ns_last = ns;
                if crate::ticks::over() || crate::ticks::fj_clock() >= fj_end {
                    break;
                }
            } else if step % 256 == 0 && vc {
                crate::ticks::add(crate::ticks::HEUR, work - work_last);
                work_last = work;
                if crate::ticks::over() || crate::ticks::total() >= tk_end || stop.is_some_and(|f| f.load(std::sync::atomic::Ordering::Relaxed)) || super::zeroside::stopped() {
                    break;
                }
            } else if step % 256 == 0 && (Instant::now() >= t_end || stop.is_some_and(|f| f.load(std::sync::atomic::Ordering::Relaxed)) || super::zeroside::stopped()) {
                break;
            }
            if vset.is_empty() {
                if env_str!("ENOMOTO_MIP_FJ_DEBUG").is_some() {
                    eprintln!("MIP:   FJ-old: {step} steps, work {work} (max {effort}), scan {scan}, found true, {:.3}s", t_dbg.elapsed().as_secs_f64());
                }
                return Some(x);
            }
            let i = vset[(rand() * vset.len() as f64) as usize % vset.len()];
            let work0 = work;
            // 行 i の各変数について、列の行の重み付き違反を最小にする値を探す
            let mut best: Option<(usize, f64, f64)> = None; // (列, 値, 改善量)
            for &(j, _) in &p.rows[i] {
                if lo[j] == up[j] || step - last_move[j] < 3 && last_move[j] != 0 {
                    continue;
                }
                fj_old_cands(p, j, &x, &act, &lo, &up, &mut cand);
                let cur: f64 = p.cols[j].iter().map(|&(r, _)| w[r] * viol(r, act[r])).sum();
                scan += p.cols[j].len() as u64;
                let nc = cand.len();
                for k in 0..nc {
                    let vals = fj_old_vals(p, j, cand[k], &lo, &up);
                    for (q, &v) in vals.iter().enumerate() {
                        if q == 1 && vals[1] == vals[0] {
                            continue;
                        }
                        if !v.is_finite() || v == x[j] {
                            continue;
                        }
                        let d = v - x[j];
                        let mut new = 0.0;
                        for &(r, a) in &p.cols[j] {
                            new += w[r] * viol(r, act[r] + a * d);
                        }
                        work += p.cols[j].len() as u64;
                        let gain = cur - new - 1e-9 * p.cost[j] * d;
                        if best.is_none_or(|(_, _, g)| gain > g) {
                            best = Some((j, v, gain));
                        }
                    }
                }
            }
            // 試せる値が 1 つもない歩 (行の列がどれも固定か、動かしたばかりか、今の値しか候補にない) も、見た行の長さを手間に数える。数えないと、
            // 違反した行がこの形だけになったとき手間の上限にも手間の時計にも着かず、秒の安全網まで空回りする (15 列 12 行の問題の
            // 1T で 50 秒。analysis/userfuzz_20261228)。違反した行のどれにも動かせる列がなければ、点はもう変わらないので抜ける
            // (候補は点だけで決まり、行の重みによらない。点が変わるまで 1 回だけ調べる)
            if work == work0 {
                work += p.rows[i].len().max(1) as u64;
                if !stuck_seen {
                    stuck_seen = true;
                    let mut seen = 0u64;
                    let movable = vset.iter().any(|&r| {
                        p.rows[r].iter().any(|&(j, _)| {
                            seen += 1;
                            if lo[j] == up[j] {
                                return false;
                            }
                            fj_old_cands(p, j, &x, &act, &lo, &up, &mut cand);
                            seen += cand.len() as u64;
                            cand.iter().any(|&c| fj_old_vals(p, j, c, &lo, &up).iter().any(|&v| v.is_finite() && v != x[j]))
                        })
                    });
                    work += seen;
                    if !movable {
                        break;
                    }
                }
            }
            match best {
                Some((j, v, g)) if g > 1e-12 => {
                    let d = v - x[j];
                    x[j] = v;
                    stuck_seen = false;
                    last_move[j] = step;
                    for &(r, a) in &p.cols[j] {
                        act[r] += a * d;
                        super::idxset::set_member(&mut vset, &mut vpos, r, viol(r, act[r]) > 0.0);
                    }
                }
                _ => {
                    // 局所最適: 違反している行の重みを上げる
                    for &r in &vset {
                        w[r] += 1.0;
                    }
                }
            }
        }
        if env_str!("ENOMOTO_MIP_FJ_DEBUG").is_some() {
            eprintln!("MIP:   FJ-old: {step} steps, work {work} (max {effort}), scan {scan}, found false, {:.3}s", t_dbg.elapsed().as_secs_f64());
        }
        None
    }
}

impl<'a, L: MipLp> Solver<'a, L> {
}

/// ダイビングの種類。
#[derive(Clone, Copy, PartialEq, Debug)]
pub enum DiveKind {
    /// 分数ダイビング (整数に近い列を近い側へ)。
    Fractional,
    /// ベクトル長ダイビング (目的値の悪化が列の長さの割に小さい列を、悪化する側へ)。
    VectorLength,
    /// 係数ダイビング (lock の少ない向きへ、lock の少ない列から)。
    Coefficient,
    /// 擬費用ダイビング (擬費用の小さい向きへ、向きのはっきりした列から)。
    Pseudocost,
    /// 誘導ダイビング (暫定解の値の側へ。暫定解があるときだけ)。
    Guided,
    /// Farkas ダイビング (SCIP の farkasdiving の簡略版: 目的値の良くなる向きへ、費用の絶対値の大きい列から)。
    Farkas,
    /// 衝突ダイビング (SCIP の conflictdiving の簡略版: 衝突制約の lock の少ない向きへ、その lock の少ない列から)。
    Conflict,
    /// 目的を外したダイビング (SCIP の objpscostdiving の簡略版、試作 `ENOMOTO_MIP_OBJDIVE`): 境界の代わりに LP の目的関数を
    /// 変えて潜る ([`Solver::obj_pscost_dive`])。
    ObjPscost,
    /// 線探索ダイビング (SCIP の linesearchdiving、試作 `ENOMOTO_MIP_LSDIVE`): 根の LP 解から今の LP 解への直線を延ばし、
    /// 根の値から離れる向きへ、先に整数値に届く (整数値までの距離 / 根からの移動量 の小さい) 列から丸める。
    LineSearch,
}

/// 試作 `ENOMOTO_MIP_OBJDIVE` の値に文字 `c` を含むか ([`Solver::obj_pscost_dive`] の切り替え)。
fn objdive_flag(c: char) -> bool {
    env_str!("ENOMOTO_MIP_OBJDIVE").is_some_and(|v| v.contains(c))
}

impl DiveKind {
    /// 種類ごとの記録 ([`Solver`] の `dive_k`) の添字。
    pub(super) fn idx(self) -> usize {
        match self {
            DiveKind::Fractional => 0,
            DiveKind::VectorLength => 1,
            DiveKind::Coefficient => 2,
            DiveKind::Pseudocost => 3,
            DiveKind::Guided => 4,
            DiveKind::Farkas => 5,
            DiveKind::Conflict => 6,
            DiveKind::ObjPscost => 7,
            DiveKind::LineSearch => 8,
        }
    }
}

impl<'a, L: MipLp> Solver<'a, L> {
    /// 一部の整数列を固定した (境界を締めた) サブ MIP を、ノード数を制限して解く。
    /// 見つかった解は暫定解の候補にする。`lo`/`up` はサブ MIP の列の境界。
    pub(super) fn solve_submip(&mut self, lo: Vec<f64>, up: Vec<f64>, node_limit: u64) -> bool {
        let mut sub = self.p.clone();
        sub.col_lo = lo;
        sub.col_up = up;
        self.solve_submip_problem(sub, node_limit, None).is_some_and(|r| r.1)
    }

    /// `ENOMOTO_MIP_RENS_MORE_NODES_REAL` で RENS のやり直しを省いたときのログ (診断用、振る舞いは変えない)
    fn log_rens_retry_skip(&self, r: &Option<(super::solver::MipStatus, bool)>) {
        if self.params.verbose && super::solver::rens_more_nodes_real() && matches!(r, Some((super::solver::MipStatus::NodeLimit, _))) && !self.submip_full_nodes {
            eprintln!("MIP:   RENS (more nodes) skipped: the sub-MIP stopped before its node limit");
        }
    }

    /// 今からサブ MIP を始めるときの時間の上限と、解のないうちの上限 (`ENOMOTO_MIP_SUBMIP_HIGHS_NOSOL`) ([`Self::solve_submip_problem`]。
    /// `ENOMOTO_MIP_RENS_RESUME` の継続も同じ決め方で今の残り時間から決め直す)。
    /// 試作 `ENOMOTO_MIP_TIMEDEP` の `u`: 外側の求解のサブ MIP の LP の反復の上限 (`u` でないとき・サブ MIP の中では 0)。
    /// `ENOMOTO_T_MIP_TIMEDEP_SUBMIP_C` (既定 5) x max(根の LP の反復, 1000) x (時間の上限の決め方の秒 / 6)。秒は残り時間の代わりに
    /// 元の時間の上限 ([`super::solver::MipParams::frac_tl`]) で数え (割合 x 上限、最大 `submip_time_max`)、6 秒 (既定の最大) を 1 とする。
    pub(super) fn submip_iter_cap_u(&self) -> u64 {
        if !super::timedep('u') || self.params.submip || self.snap.is_some() {
            return 0;
        }
        let t = (self.submip_time_frac * self.params.frac_tl()).min(self.submip_time_max);
        let c = tunable!("ENOMOTO_T_MIP_TIMEDEP_SUBMIP_C", 5.0, f64) * self.root_lp_iters.max(1000) as f64 * (t / 6.0);
        (c as u64).max(1)
    }

    pub(super) fn submip_time_limit(&self) -> (f64, Option<f64>) {
        let remaining = self.secs_left();
        // 試作 `ENOMOTO_MIP_TICKS` の `s`: 手間の期限の中のサブ MIP では、残り時間を手間の残り (秒に直したもの) にする
        let remaining = match self.tk_s_left() {
            Some(l) => l,
            None => remaining,
        };
        // `ENOMOTO_MIP_SUBMIP_HIGHS` の `t`: 根 (外側の求解) のサブ MIP の時間の上限を残り時間の `ENOMOTO_T_MIP_SUBMIP_HIGHS_TIME_FRAC` (1)
        // 倍、最大 `ENOMOTO_T_MIP_SUBMIP_HIGHS_TIME_MAX` (上限なし) にする (HiGHS の `solveSubMip` は残り時間を渡し、ノード数で止める)。
        // 木の中 (大近傍探索の予算で上限を絞る) とサブ MIP の中のサブ MIP は今のまま
        // `ENOMOTO_MIP_SUBMIP_HIGHS_TRIM`・`_RESTART` で文字を抜くサブ MIP ([`Self::hs_drop`]) は、抜いた `t`・`g` も使わない
        let hs_drop = self.hs_drop();
        let hs_on = |c: char| super::submip_highs(c) && hs_drop & super::submip_hs_bit(c) == 0;
        // `ENOMOTO_MIP_HEURGAP` の `r` ([`super::solver::heurgap`]): ヒューリスティクス役のスレッドはノードを処理する前に役に就くと
        // `nodes <= 1` のままで、根とみなされて残り時間を全部渡していた (役の 1 回の上限 `ENOMOTO_T_MIP_HEUR_ROLE_CALL_MAX` が効かない)。役の間は根とみなさない
        let time_highs = hs_on('t') && !self.params.submip && self.nodes <= 1 && !(super::solver::heurgap('r') && self.in_heur_role);
        // `t` がないときの時間の上限
        let t_plain = {
            (self.submip_time_frac * remaining).min(self.submip_time_max)
        };
        // `ENOMOTO_MIP_SUBMIP_HIGHS_NOSOL` (試作、既定では使わない): `t` で時間の上限を延ばした根のサブ MIP も、解を 1 つも見つけないうちは
        // `t` がないときの上限の `ENOMOTO_T_MIP_SUBMIP_HIGHS_NOSOL_MULT` (1) 倍で止める ([`super::solver::SubmipCtl::nosol_deadline`])
        let nosol = (time_highs && env_str!("ENOMOTO_MIP_SUBMIP_HIGHS_NOSOL").is_some()).then(|| tunable!("ENOMOTO_T_MIP_SUBMIP_HIGHS_NOSOL_MULT", 1.0, f64) * t_plain);
        let time_limit = if time_highs {
            (tunable!("ENOMOTO_T_MIP_SUBMIP_HIGHS_TIME_FRAC", 1.0, f64) * remaining).min(tunable!("ENOMOTO_T_MIP_SUBMIP_HIGHS_TIME_MAX", f64::INFINITY, f64))
        } else {
            t_plain
        };
        // `ENOMOTO_MIP_SUBCAP` の `t` ([`super::solver::subcap`]): 根のサブ MIP の時間の上限を根の時間の倍までにする
        let time_limit = if super::solver::subcap('t') && !self.params.submip && self.snap.is_none() && self.nodes <= 1 {
            time_limit.min(tunable!("ENOMOTO_T_MIP_SUBCAP_T_MIN", 2.0, f64).max(tunable!("ENOMOTO_T_MIP_SUBCAP_T", 2.0, f64) * super::solver::subcap_root_secs()))
        } else {
            time_limit
        };
        // 試作 `ENOMOTO_MIP_PRIMAL` の `x` (C4): 根の被約費用のサブ MIP の時間の上限 ([`Self::root_reduced_cost`])
        let time_limit = match PRIMAL_TIME_CAP.with(|c| c.get()) {
            Some(c) => time_limit.min(c),
            None => time_limit,
        };
        // 試作 `ENOMOTO_MIP_ROOTCAP` の `h` ([`super::solver::rootcap`]): 外側の根のヒューリスティクスの間は、1 本の上限と全体の期限までにする
        let time_limit = match self.rootcap_left().filter(|_| !self.params.submip && self.snap.is_none() && self.nodes <= 1) {
            Some(l) => time_limit.min(l.max(0.05)),
            None => time_limit,
        };
        // 試作 `ENOMOTO_MIP_SUBMIPBANK`: 貯えから回す 1 回は、貯えの全部 (秒に直したもの) を上限にする
        let time_limit = match self.smb.give {
            Some(g) => (g * 1e-9).min(remaining),
            None => time_limit,
        };
        (time_limit, nosol)
    }

    /// 加工したサブ MIP (`sub`: 列は元と同じ並び) を解き、見つかった解を元の問題の暫定解の候補にする。
    /// `cutoff` はサブ MIP の目的値の打ち切り値 (`None` なら元の打ち切り値。目的関数を変えたサブ MIP では指定する)。
    /// 戻り値は (サブ MIP の状態, 解を受け入れたか)。
    pub(super) fn solve_submip_problem(&mut self, sub: super::problem::MipProblem, node_limit: u64, cutoff: Option<f64>) -> Option<(super::solver::MipStatus, bool)> {
        // 診断 `ENOMOTO_MIP_SUBNOGOOD_DIAG` (analysis/subprob_20261204 の 5 節、解き方は変えない): 元の目的のサブ MIP (`cutoff` が `None`) が
        // 解き切った (実行不能、または最適 = その範囲に今の打ち切り値より良い解はもう無い) とき、その範囲 (整数列の境界を大域の境界より締めた所) を
        // nogood として覚える ([`super::solver::subnogood_record`])
        let diag = super::solver::subnogood_diag() && !self.params.submip && self.snap.is_none() && cutoff.is_none() && sub.n == self.p.n;
        let bounds = diag.then(|| (sub.col_lo.clone(), sub.col_up.clone()));
        // 試作 `ENOMOTO_MIP_SUBMIPBANK` ([`super::submipbank`]): 外側の求解の sub-MIP の 1 本ごとに、主ギャップの減りと手間を数える
        self.smb_begin();
        // 診断 `ENOMOTO_MIP_DIAG_SUBMIPDUMP=<dir>` (既定は切、analysis/slow_coll_20261219/hsfast.md の 7 節、解き方は変えない): 外側の求解の
        // サブ MIP を、固定を入れた境界のまま `<dir>/sub<番号>.mps` に書き、打ち切り値・上限と結果を `<dir>/sub.jsonl` に 1 行ずつ書く
        // (同じサブ問題を HiGHS でも解いて、固定の選び方とサブ MIP を解く力を切り分けるため)
        let dump = (!self.params.submip && self.snap.is_none()).then(|| env_str!("ENOMOTO_MIP_DIAG_SUBMIPDUMP")).flatten().map(|dir| {
            static K: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);
            let k = K.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
            let f = format!("{dir}/sub{k}.mps");
            let _ = sub.write_mps(&f);
            let nfix = (0..sub.n).filter(|&j| sub.is_int[j] && sub.col_lo[j] >= sub.col_up[j]).count();
            let nint = sub.is_int.iter().filter(|&&b| b).count();
            (dir, f, nfix, nint, self.prune_limit(), self.submip_time_limit().0, Instant::now())
        });
        // 試作 `ENOMOTO_MIP_SUBFJ` (既定は切、hsfast.md の 8 節): 外側の求解の、元の目的のサブ MIP の前に、固定を入れた境界のまま
        // FJ・Local-MIP (前処理の 1 スレッドの PRECHAIN L と同じ [`fj_lmip_mix`]) を回し、解を暫定解の候補にする。
        // サブ MIP の中では前処理の FJ・Local-MIP が回らず、neos-555424 の根の RENS のサブ問題は 500 ノードで解なしだったが、
        // 同じサブ問題を外側の求解として解くと PRECHAIN L が 0.24 秒で 1339300 を出した。手間の期限はサブ MIP の時間の上限の
        // `ENOMOTO_T_MIP_SUBFJ_FRAC` (0.5) 倍 (手間の時計で数える、PRECHAIN L と同じ)
        if env_str!("ENOMOTO_MIP_SUBFJ").is_some_and(|v| v != "0") && !self.params.submip && self.snap.is_none() && cutoff.is_none() && sub.n == self.p.n {
            let cap = tunable!("ENOMOTO_T_MIP_SUBFJ_FRAC", 0.5, f64) * self.submip_time_limit().0;
            if cap > 0.0 && !fj_feas_extend(&sub) {
                static K: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
                let salt = K.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                let stop = std::sync::atomic::AtomicBool::new(false);
                let best: std::sync::Mutex<Option<(f64, Vec<f64>)>> = std::sync::Mutex::new(None);
                let on_sol = |x: &[f64]| {
                    let z = sub.objective(x);
                    let mut b = best.lock().unwrap();
                    if b.as_ref().is_none_or(|(zb, _)| z < *zb) {
                        *b = Some((z, x.to_vec()));
                    }
                };
                let t = Instant::now();
                let prev_stall = MIX_STALL.with(|c| c.replace(0.0));
                let vprev = crate::ticks::vclock();
                crate::ticks::set_vclock(true);
                let ret = fj_lmip_mix(&sub, &sub.col_lo, &sub.col_up, cap, self.params.seed ^ 0x2545_F491_4F6C_DD1D ^ salt, &stop, &on_sol);
                crate::ticks::set_vclock(vprev);
                MIX_STALL.with(|c| c.set(prev_stall));
                let mut cands: Vec<Vec<f64>> = best.into_inner().unwrap().map(|(_, x)| x).into_iter().collect();
                cands.extend(ret);
                let mut acc = false;
                let mut zbest = f64::INFINITY;
                for x in cands {
                    if sub.is_feasible(&x, 1e-6) {
                        zbest = zbest.min(sub.objective(&x));
                        acc |= self.try_incumbent(x);
                    }
                }
                if self.params.verbose {
                    eprintln!("MIP:   SUBFJ ({}): FJ + Local-MIP on the sub-MIP bounds {:.2}s (cap {cap:.2}s): best {}, accepted {acc}", self.heur_label, t.elapsed().as_secs_f64(), if zbest.is_finite() { format!("{zbest:.10e}") } else { "none".to_string() });
                }
            }
        }
        let r = self.solve_submip_problem_body(sub, node_limit, cutoff);
        if let Some((dir, f, nfix, nint, pl, tl, t0)) = dump {
            use std::io::Write;
            let num = |v: f64| if v.is_finite() { format!("{v:.12e}") } else { "null".to_string() };
            let line = format!(
                "{{\"file\": \"{f}\", \"secs\": {:.3}, \"nint\": {nint}, \"nfix\": {nfix}, \"node_limit\": {node_limit}, \"time_limit\": {}, \"prune_limit\": {}, \"own_cutoff\": {}, \"incumbent\": {}, \"status\": \"{}\", \"accepted\": {}, \"solve_secs\": {:.3}}}\n",
                self.start.elapsed().as_secs_f64(),
                num(tl),
                num(pl),
                cutoff.map_or("null".to_string(), num),
                self.incumbent.as_ref().map_or("null".to_string(), |(z, _)| num(*z)),
                r.as_ref().map_or("None".to_string(), |(s, _)| format!("{s:?}")),
                r.as_ref().is_some_and(|x| x.1),
                t0.elapsed().as_secs_f64(),
            );
            if let Ok(mut fh) = std::fs::OpenOptions::new().create(true).append(true).open(format!("{dir}/sub.jsonl")) {
                let _ = fh.write_all(line.as_bytes());
            }
        }
        self.smb_end();
        if let (Some((lo, up)), Some((st, _))) = (bounds, r.as_ref()) {
            self.subnogood_record(&lo, &up, *st);
        }
        r
    }

    /// 試作 `ENOMOTO_MIP_SUBOUTER` (hsfast.md の 12.6 節): 根の RENS・RINS のサブ問題を 2 段で解く。
    /// 1. 既定の形 (`params`、サブ MIP の形) で解き、使った手間 `E_d` (このスレッドの ticks) を測る。
    /// 2. 外側の形 (`submip` を偽、`sub_outer`) で、手間の期限 `E_d`・打ち切り値は 1 段目の解 (なければ元の打ち切り値) で改善だけを探す。
    ///    改善が出るたびに期限を今 + `E_d` まで延ばす ([`subouter_extend`])。上限は段に入る前の期限と時間の上限のまま。
    /// 良い方の結果を返す (呼び出し側が暫定解の候補にする)。外側の形が改善を出さなければ、手間の増えは 1 段目の分まで
    pub(super) fn subouter_two_stage(&mut self, sub: &super::problem::MipProblem, params: super::solver::MipParams) -> super::solver::MipResult {
        let use_pre = env_str!("ENOMOTO_MIP_SUBMIP_NO_PRESOLVE").is_none();
        // 成果連動の打ち切りの情報は 1 段目の求解が受け取るので、2 段目のために写しを取っておく
        let ctl = super::solver::ROOT_SUBMIP_CTL.with(|s| s.borrow().clone());
        let carry = self.subouter_carry.take();
        let t0 = crate::ticks::total();
        let r1 = super::solve_problem(sub, params, use_pre);
        let e_d = crate::ticks::total() - t0;
        if e_d <= 0.0 || self.time_up() {
            return r1;
        }
        let cut2 = match r1.objective {
            Some(z) => params.cutoff.min(z),
            None => params.cutoff,
        };
        let p2 = super::solver::MipParams { submip: false, sub_outer: true, cutoff: cut2, ..params };
        super::solver::ROOT_SUBMIP_CTL.with(|s| *s.borrow_mut() = ctl);
        if let Some((b, pc)) = carry {
            if let Some(b) = b {
                super::solver::SUBMIP_BASIS.with(|s| *s.borrow_mut() = Some(b));
            }
            if let Some(pc) = pc {
                super::solver::SUBMIP_PC.with(|s| *s.borrow_mut() = Some(pc));
            }
        }
        let cap = crate::ticks::deadline();
        let tk_prev = crate::ticks::push_budget(e_d);
        let ext_prev = SUBOUTER_EXT.with(|c| c.replace((e_d, cap)));
        let r2 = {
            let _so = super::solver::SubOuterTls::enter();
            super::solve_problem(sub, p2, use_pre)
        };
        SUBOUTER_EXT.with(|c| c.set(ext_prev));
        crate::ticks::pop_budget(tk_prev);
        super::solver::ROOT_SUBMIP_CTL.with(|s| *s.borrow_mut() = None);
        super::solver::SUBMIP_BASIS.with(|s| *s.borrow_mut() = None);
        super::solver::SUBMIP_PC.with(|s| *s.borrow_mut() = None);
        if self.params.verbose {
            eprintln!(
                "MIP:   SUBOUTER: stage 1 {:?} {:?} ({:.3e} ticks), stage 2 {:?} {:?} ({:.3e} ticks, budget {:.3e} + extensions)",
                r1.status,
                r1.objective,
                e_d,
                r2.status,
                r2.objective,
                crate::ticks::total() - t0 - e_d,
                e_d
            );
        }
        let better = match (r1.objective, r2.objective) {
            (_, None) => false,
            (None, Some(_)) => true,
            (Some(a), Some(b)) => b < a,
        };
        if better && r2.x.is_some() {
            super::solver::MipResult { nodes: r1.nodes + r2.nodes, lp_iterations: r1.lp_iterations + r2.lp_iterations, ..r2 }
        } else {
            super::solver::MipResult { nodes: r1.nodes + r2.nodes, lp_iterations: r1.lp_iterations + r2.lp_iterations, ..r1 }
        }
    }

    fn solve_submip_problem_body(&mut self, mut sub: super::problem::MipProblem, node_limit: u64, cutoff: Option<f64>) -> Option<(super::solver::MipStatus, bool)> {
        let p = self.p;
        // `ENOMOTO_MIP_MEMGUARD` ([`crate::memguard`]): 解く写しを持てなければ解かない (持った分は解き終わって返す)
        let Some(_mg_tok) = crate::memguard::acquire(crate::memguard::Kind::SubMip, crate::memguard::est_copy(sub.m, sub.n, sub.nnz)) else {
            return None;
        };
        let (lo, up) = (std::mem::take(&mut sub.col_lo), std::mem::take(&mut sub.col_up));
        // 伝播の丸め誤差で下限 > 上限 (ごくわずか) になった列は 1 点に固定する
        let (mut lo, mut up) = (lo, up);
        for j in 0..p.n {
            if lo[j] > up[j] {
                let v = if p.is_int[j] { lo[j].round() } else { 0.5 * (lo[j] + up[j]) };
                lo[j] = v;
                up[j] = v;
            }
        }
        sub.col_lo = lo;
        sub.col_up = up;
        // 試作 `ENOMOTO_MIP_TUBR` の `s`: サブ MIP では I' を連続列にする (解は暫定解の候補にするときに繊維の LP で I' を整数にする)
        if super::solver::tubr_letter('s') && !self.params.submip && self.tubr_get() {
            if let Some(Some(m)) = self.tubr_mask_ref() {
                for j in 0..p.n {
                    if m[j] {
                        sub.is_int[j] = false;
                    }
                }
            }
        }
        // `ENOMOTO_MIP_SUBB_DIV` (試作、既定では使わない) / 診断 `ENOMOTO_MIP_SUBB_COUNT`: 外側の求解のサブ MIP の固定の集合の指紋を覚え、
        // 同じ近傍の繰り返しで固定を変える ([`Self::subb_diversify`])
        if !self.params.submip && super::subb::count_on() {
            self.subb_diversify(&mut sub, cutoff.is_some());
        }
        // `ENOMOTO_MIP_SUBMIP_CUTS`: 今の LP のカットの行のうち LP 解で効いている (等号で成り立つ) ものをサブ MIP の行に加える
        // (HiGHS はサブ MIP に今の LP (カットを含み、効いていない行を除いたもの) を渡す。元の行だけのサブ MIP は根の LP が弱く、
        // neos-3381206-awhea では 500 ノードで解が見つからない)。カットはプールで大域的に使うもので、打ち切り値で成り立つ
        // ものもサブ MIP の打ち切り値 (同じかより厳しい) では成り立つ
        if (env_str!("ENOMOTO_MIP_SUBMIP_CUTS").is_some() || self.fc_submip) && sub.n == p.n {
            let cuts = self.lp_tight_cut_rows();
            if !cuts.is_empty() {
                let mut rows = std::mem::take(&mut sub.rows);
                let mut row_lo = std::mem::take(&mut sub.row_lo);
                let mut row_up = std::mem::take(&mut sub.row_up);
                for (r, l, u) in cuts {
                    rows.push(r);
                    row_lo.push(l);
                    row_up.push(u);
                }
                let mut s2 = super::problem::MipProblem::from_rows(std::mem::take(&mut sub.col_lo), std::mem::take(&mut sub.col_up), std::mem::take(&mut sub.cost), sub.offset, sub.sense_sign, std::mem::take(&mut sub.is_int), rows, row_lo, row_up);
                s2.conflict_edges = std::mem::take(&mut sub.conflict_edges);
                s2.implied_bounds = std::mem::take(&mut sub.implied_bounds);
                sub = s2;
            }
        }
        // 試作 `ENOMOTO_MIP_HEURCL` の `s` ([`super::solver::heurcl`]): 選んだ節 ([`Self::hc_use`]) を近傍の境界で調べ、全部の文字が成り立つ
        // 節があれば解かずに捨てる (その近傍には、節の成り立つ範囲の解がない)。0-1 列だけの節 (近傍でまだ満たされていないもの) は
        // 行 Σ(x = 0 の文字の列) − Σ(x = 1 の文字の列) ≥ 1 − (x = 1 の文字の数) にして渡す (`ENOMOTO_MIP_SUBMIP_CUTS` と同じ足し方)。
        // 目的を変えたサブ MIP (`cutoff` あり) には Global の節だけ (Below(U) の節は元の目的で U より良い解でだけ成り立つ)
        if sub.n == p.n && self.hc_use('s') && (cutoff.is_none() || self.hc_at.is_some_and(|a| a.2)) {
            let (lo, up) = (&sub.col_lo, &sub.col_up);
            let holds = |&(j, upper, v): &(usize, bool, f64)| {
                let tol = if p.is_int[j] { 1e-9 * (1.0 + v.abs()) } else { 0.0 };
                if upper { up[j] <= v + tol } else { lo[j] >= v - tol }
            };
            let never = |&(j, upper, v): &(usize, bool, f64)| if upper { lo[j] > v } else { up[j] < v };
            let mut dead = false;
            let mut add: Vec<(Vec<(usize, f64)>, f64)> = Vec::new();
            if let Some(pool) = self.hc_pool.as_ref() {
                for c in pool.live() {
                    if c.iter().all(|l| holds(&l)) {
                        dead = true;
                        break;
                    }
                    if c.iter().any(|l| never(&l)) {
                        continue;
                    }
                    let mut row: Vec<(usize, f64)> = Vec::with_capacity(c.len());
                    let mut n1 = 0.0;
                    let mut ok = true;
                    for (j, upper, v) in c.iter() {
                        if !(p.is_int[j] && p.col_lo[j] >= 0.0 && p.col_up[j] <= 1.0) {
                            ok = false;
                            break;
                        }
                        match (upper, v) {
                            (true, v) if v < 1.0 => row.push((j, 1.0)),
                            (false, v) if v > 0.0 => {
                                row.push((j, -1.0));
                                n1 += 1.0;
                            }
                            _ => {
                                ok = false;
                                break;
                            }
                        }
                    }
                    if ok && !row.is_empty() {
                        row.sort_by_key(|e| e.0);
                        add.push((row, 1.0 - n1));
                    }
                }
            }
            if dead {
                super::solver::hc_add(5, 1);
                if self.params.verbose {
                    eprintln!("MIP:   HEURCL s: the sub-MIP ({}) violates a learned clause in its bounds; not solved", self.heur_label);
                }
                return Some((super::solver::MipStatus::Infeasible, false));
            }
            if !add.is_empty() {
                super::solver::hc_add(6, add.len() as u64);
                super::solver::hc_add(7, 1);
                let mut rows = std::mem::take(&mut sub.rows);
                let mut row_lo = std::mem::take(&mut sub.row_lo);
                let mut row_up = std::mem::take(&mut sub.row_up);
                for (r, l) in add {
                    rows.push(r);
                    row_lo.push(l);
                    row_up.push(f64::INFINITY);
                }
                let mut s2 = super::problem::MipProblem::from_rows(std::mem::take(&mut sub.col_lo), std::mem::take(&mut sub.col_up), std::mem::take(&mut sub.cost), sub.offset, sub.sense_sign, std::mem::take(&mut sub.is_int), rows, row_lo, row_up);
                s2.conflict_edges = std::mem::take(&mut sub.conflict_edges);
                s2.implied_bounds = std::mem::take(&mut sub.implied_bounds);
                sub = s2;
            }
        }
        // 試作 `ENOMOTO_MIP_HEUR1T` の `d` ([`super::solver::heur1t`]): 1 スレッドの外側の根で、前と同じ問題のサブ MIP は解かない
        if super::solver::heur1t('d') && !self.params.submip && self.snap.is_none() && self.pool.is_none() && self.params.threads <= 1 && self.nodes <= 1 && !self.parallel_submips {
            use std::hash::{Hash, Hasher};
            let mut h = std::collections::hash_map::DefaultHasher::new();
            for j in 0..sub.n {
                // (+ 0.0 で -0.0 を 0.0 にそろえる: 10teams の被約費用のサブ MIP と LP face は同じ固定でも 0 の符号が違う)
                (sub.col_lo[j] + 0.0).to_bits().hash(&mut h);
                (sub.col_up[j] + 0.0).to_bits().hash(&mut h);
                sub.is_int[j].hash(&mut h);
            }
            (sub.n, sub.m).hash(&mut h);
            sub.cost.iter().for_each(|c| (c + 0.0).to_bits().hash(&mut h));
            cutoff.unwrap_or_else(|| self.prune_limit()).to_bits().hash(&mut h);
            let key = h.finish();
            if self.heur1t_seen.contains(&key) {
                if self.params.verbose {
                    eprintln!("MIP:   HEUR1T d: the sub-MIP ({}) is the same as an earlier root sub-MIP; skipped", self.heur_label);
                }
                return Some((super::solver::MipStatus::NotSolved, false));
            }
            if self.params.verbose {
                eprintln!("MIP:   HEUR1T d: sub-MIP ({}) key {key:016x}", self.heur_label);
            }
            self.heur1t_seen.push(key);
        }
        // 診断用 `ENOMOTO_MIP_SUBMIP_DUMP=<接頭辞>`: 根 (外側の求解) のサブ MIP を `<接頭辞><番号>.mps` に書き出す
        if let Some(pre) = env_str!("ENOMOTO_MIP_SUBMIP_DUMP") {
            if !self.params.submip && self.nodes <= 1 {
                static K: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);
                let k = K.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                let f = format!("{pre}{k}.mps");
                let nfree = (0..sub.n).filter(|&j| sub.is_int[j] && sub.col_lo[j] < sub.col_up[j]).count();
                let _ = sub.write_mps(&f);
                eprintln!("MIP:   sub-MIP dump {f}: rows {}, free integer columns {nfree} of {} (cutoff {:.6e}, {:.2}s)", sub.m, sub.is_int.iter().filter(|&&b| b).count(), cutoff.unwrap_or_else(|| self.prune_limit()), self.start.elapsed().as_secs_f64());
            }
        }
        // 診断用 `ENOMOTO_MIP_FRAG_DIAG` (analysis/fragility_20261105): 外側の求解のサブ MIP ごとに、スレッド・時刻・ラベル・
        // 自由な整数列・定義域の指紋 (同じ部分問題の繰り返しを見る) を 1 行で出す
        let frag = (frag_diag() && !self.params.submip).then(|| {
            use std::hash::{Hash, Hasher};
            let mut h = std::collections::hash_map::DefaultHasher::new();
            for j in 0..sub.n {
                sub.col_lo[j].to_bits().hash(&mut h);
                sub.col_up[j].to_bits().hash(&mut h);
            }
            sub.m.hash(&mut h);
            let nfi = (0..sub.n).filter(|&j| sub.is_int[j] && sub.col_lo[j] < sub.col_up[j]).count();
            (h.finish() & 0xffff_ffff, nfi, self.incumbent.as_ref().map_or(f64::INFINITY, |(z, _)| *z))
        });
        // `ENOMOTO_MIP_SUBCONT`: [`Self::root_reduced_cost`] が置いた印を受け取る
        let sc_twice = std::mem::take(&mut self.sc_twice);
        let sc_t0 = crate::ticks::total();
        let sc_went = std::sync::Arc::new(std::sync::atomic::AtomicBool::new(false));
        let sc_bounds = sc_twice.then(|| (sub.col_lo.clone(), sub.col_up.clone()));
        let hs_drop = self.hs_drop();
        let r0 = self.submip_r0_on();
        // `ENOMOTO_MIP_SUBMIP_HIGHS` の `g`: ギャップを親と同じにする (HiGHS は `mip_rel_gap = 0`)
        let gap_highs = super::submip_highs('g') && hs_drop & super::submip_hs_bit('g') == 0;
        let (time_limit, nosol) = self.submip_time_limit();
        // 試作 `ENOMOTO_MIP_TIMEDEP` の `u` (analysis/timedep_20261114.md): 外側の求解のサブ MIP (木の大近傍探索の `n` が上限を決めたもの以外) を
        // 時間でなく LP の反復の上限 ([`Self::submip_iter_cap_u`]) で止め、時間の上限は 10 倍の安全網にする
        let u_cap = self.submip_iter_cap_u();
        let u_set = u_cap > 0 && !self.parallel_submips && super::solver::SUBMIP_ITER_CAP.with(|c| c.get()) == 0;
        // 試作 `ENOMOTO_MIP_TICKS` の `u` (analysis/timedep_20261114.md の 11 節): 外側の求解のサブ MIP (木の大近傍探索の `n` が手間の期限を
        // 決めたもの以外) を、時間の規則と同じ量の手間 (割合 x (元の時間の上限 - 手間で数えた経過)、最大 `submip_time_max`) の期限で止め、
        // 時間の上限は 10 倍の安全網にする。別スレッドで続きから解く RENS は使わない (手間はスレッドごとなので)
        let tk_u = super::ticks_on('u') && !self.params.submip && self.snap.is_none() && !self.parallel_submips && !crate::ticks::has_budget();
        let tk_u_budget = if tk_u {
            let el = (crate::ticks::total() - self.ticks0) * 1e-9;
            let cap = (self.submip_time_frac * (self.params.frac_tl() - el)).min(self.submip_time_max);
            // 試作 `ENOMOTO_MIP_T1RENS=f` (既定では使わない、analysis/vsscip_slow_20261118/tree3/): 外側の根の既定の RENS
            // (LP で整数値の列を全部固定、[`Self::rens_old`]) の手間の期限を、(元の時間の上限 - 経過) の f 倍まで延ばす (ノード上限 500 はそのまま)。
            // 並列の根では同じ RENS が別スレッドで `SUBMIP_HIGHS` の `t` (残り時間) の上限で回るが、1 スレッドではこの `u` の期限
            // (最大 6 秒) で止まる。dano3_5 の 1 スレッドでは 6 秒ではサブ MIP の根の LP も終わらず 0 ノードで止まり、
            // 4 スレッドでは同じ RENS が 50〜89 ノードで 577.44・576.92 (最適) を出していた
            let cap = match env_str!("ENOMOTO_MIP_T1RENS").and_then(|v| v.parse::<f64>().ok()).filter(|_| self.submip_is_rens && self.nodes <= 1) {
                Some(f) => cap.max(f * (self.params.frac_tl() - el)),
                None => cap,
            };
            // 試作 `ENOMOTO_MIP_T1ROOTSUB=f` (既定では使わない、analysis/worse_primal_20261211): T1RENS を外側の根 (ノード 1 まで) の
            // サブ MIP 全部 (被約費用・LP face・SUBFIX RENS・RINS など) に広げ、手間の期限を (元の時間の上限 - 経過) の f 倍まで延ばす。
            // 根のヒューリスティクスの 1 本の上限 (`ROOTCAP` の `h`) があればそこまで。map16715-04・splice1k1・neos-2746589-doon・
            // nursesched-medium-hint03 の 1 スレッドでは根のサブ MIP が 6 秒の期限でサブ MIP の根の LP も終わらず 0 ノードで止まり、
            // HiGHS は同じ所 (根の sub-MIP、L) で解を出していた
            let cap = match env_str!("ENOMOTO_MIP_T1ROOTSUB").and_then(|v| v.parse::<f64>().ok()).filter(|_| self.nodes <= 1) {
                Some(f) => {
                    let c = cap.max(f * (self.params.frac_tl() - el));
                    match self.rootcap_left() {
                        Some(l) => c.min(l.max(cap)),
                        None => c,
                    }
                }
                None => cap,
            };
            // 試作 `ENOMOTO_MIP_NESTHS` の `r`: 暫定解のない外側の根の被約費用のサブ MIP は、根のヒューリスティクス 1 本の枠まで
            let cap = match self.rootcap_left().filter(|_| self.heur_label == "root reduced cost" && self.nodes <= 1 && self.nesths_rrc()) {
                Some(l) => {
                    // `e`: 延ばす枠は、外側の求解がここまでに使った手間 (前処理を含む。1 スレッドは手間の秒、ほかは経過の秒) まで
                    let l = if super::solver::nesths('e') { l.min(super::solver::rr2_now().unwrap_or(l)) } else { l };
                    let now = crate::ticks::total();
                    NESTHS_EXT.with(|c| c.set((now, now + cap.max(0.05) * 1e9, 0.0)));
                    cap.max(l)
                }
                None => cap,
            };
            // 試作 `ENOMOTO_MIP_SUBMIPBANK`: 貯えから回す 1 回は、貯えの全部を期限にする
            let cap = match self.smb.give {
                Some(g) => g * 1e-9,
                None => cap,
            };
            Some(cap.max(0.05) * 1e9)
        } else if self.tk_s_left().is_some() && !self.parallel_submips {
            // 試作 `ENOMOTO_MIP_TICKS` の `s`: 入れ子のサブ MIP は、手間の残りから決めた上限 (上の `time_limit`) を手間の期限にする
            Some(time_limit.max(0.05) * 1e9)
        } else {
            None
        };
        // 試作 `ENOMOTO_MIP_RENSWHY` の `x` ([`super::solver::renswhy`]): 外側の根の被約費用・RENS のサブ MIP に、外側の根のここまでの手間を
        // 財布として仕込む (財布 = ここまでの外側の手間 − 仕込んだサブ MIP 自身の手間 − この求解で解を出さずに終わった延ばしたサブ MIP の手間)。延ばすかは、サブ MIP が最初の
        // 上限に着いた時点で決める ([`super::solver::Solver::rw_extend`])。財布が今の上限以下なら何も仕込まない (道筋は既定と同じ)
        let rw_arm = match tk_u_budget.filter(|_| super::solver::renswhy('x') && self.nodes <= 1 && !self.params.submip && (self.heur_label == "root reduced cost" || self.heur_label.starts_with("RENS"))) {
            Some(b) => {
                let key = super::solver::rr2_tk0();
                let (k0, mut used, mut sub) = RW_USED.with(|c| c.get());
                if k0.to_bits() != key.to_bits() {
                    (used, sub) = (0.0, 0.0);
                    RW_USED.with(|c| c.set((key, 0.0, 0.0)));
                }
                // 外側の手間には、仕込んだサブ MIP 自身の手間も入っているので除く (除かないと、延ばしたサブ MIP の後で財布が膨らむ)
                let wallet = super::solver::rr2_now().unwrap_or(0.0) * 1e9 - sub - used;
                (wallet > b).then_some(wallet)
            }
            None => None,
        };
        let time_limit = match tk_u_budget {
            Some(b) => self.tick_net(rw_arm.unwrap_or(b).max(b) * 1e-9),
            None => time_limit,
        };
        // `ENOMOTO_MIP_DET1T` (既定 `onil`) の `n` (analysis/det1t_20261120): 手間の期限の中 (木の大近傍探索の `ENOMOTO_MIP_TICKS` の `n` など) で解く
        // サブ MIP は、時間の上限を 10 倍の安全網にする (手間の期限より先に壁時計で止まり、同じ種でも止まる所が回ごとに変わっていた。neos-1456979)
        let net_n = super::solver::det1t('n') && tk_u_budget.is_none() && crate::ticks::has_budget() && !self.parallel_submips;
        let time_limit = if net_n {
            self.tick_net(time_limit)
        } else {
            time_limit
        };
        // 診断 `ENOMOTO_MIP_DET_DIAG` (analysis/det1t_20261120、振る舞いは変えない): サブ MIP の止め方 (手間の期限か時間か) を出す
        if env_str!("ENOMOTO_MIP_DET_DIAG").is_some() && !self.params.submip {
            eprintln!("DET_DIAG submip: tk_u {tk_u} budget {:?} time_limit {time_limit:.3} u_set {u_set} parallel {} has_budget {} nodes {}", tk_u_budget.map(|b| b * 1e-9), self.parallel_submips, crate::ticks::has_budget(), self.nodes);
        }
        // 診断 `ENOMOTO_MIP_WORKCOUNT_DIAG` (analysis/workcount_20261125): サブ MIP の中のサブ MIP も含め、手間の期限と時間の上限を出す
        if env_str!("ENOMOTO_MIP_WORKCOUNT_DIAG").is_some() {
            eprintln!("WCDIAG submip start{} ({}): budget {:?} time_limit {time_limit:.3} ticks left {:.3} wall left {:?}", if self.params.submip { " (in a sub-MIP)" } else { "" }, self.heur_label, tk_u_budget.map(|b| b * 1e-9), crate::ticks::left() * 1e-9, self.deadline.map(|d| d.saturating_duration_since(Instant::now()).as_secs_f64()));
        }
        let time_limit = if u_set {
            super::solver::SUBMIP_ITER_CAP.with(|c| c.set(u_cap));
            let remaining = self.secs_left();
            (10.0 * time_limit).min(remaining)
        } else {
            time_limit
        };
        // 試作 `ENOMOTO_MIP_HYBRID` の `a` ([`Solver::alns_cp_timed`]): 根の合間の ALNS-CP は、配分で決めた秒を超えない
        let time_limit = match self.alns_secs_cap {
            Some(c) => time_limit.min(c),
            None => time_limit,
        };
        let params = super::solver::MipParams {
            time_limit,
            net: tk_u_budget.is_some() || net_n,
            // `ENOMOTO_T_MIP_SUBMIP_NODES_MULT`: サブ MIP のノード上限 (多くは 500) の倍率 (既定 1)
            // `ENOMOTO_T_MIP_SUBMIP_NODES_MULT_ROOT`・`_TREE`・`_DEEP` (試作、既定 1): さらに、外側の根のサブ MIP・外側の木の中のサブ MIP・
            // サブ MIP の中のサブ MIP (入れ子) だけに掛ける倍率 (analysis/submip_nodes_20261101.md)
            // `ENOMOTO_MIP_SUBCAP` の `n` ([`super::solver::subcap`]): 外側の根のサブ MIP は 200 + 外側のノード数 / 20 まで (HiGHS)
            node_limit: {
                let nl = ((node_limit as f64) * tunable!("ENOMOTO_T_MIP_SUBMIP_NODES_MULT", 1.0, f64) * self.submip_node_mult * if self.params.submip {
                    tunable!("ENOMOTO_T_MIP_SUBMIP_NODES_MULT_DEEP", 1.0, f64)
                } else if self.nodes <= 1 {
                    tunable!("ENOMOTO_T_MIP_SUBMIP_NODES_MULT_ROOT", 1.0, f64)
                } else {
                    tunable!("ENOMOTO_T_MIP_SUBMIP_NODES_MULT_TREE", 1.0, f64)
                }) as u64;
                // 試作 `ENOMOTO_MIP_NESTHS` の `n`: 入れ子は親の残りのノードまで
                let nl = if self.params.submip && self.nest_on('n') {
                    let left = self.params.node_limit.saturating_sub(self.nodes).saturating_sub(NEST_NODES.with(|c| c.get()));
                    if left == 0 {
                        return None;
                    }
                    nl.min(left)
                } else {
                    nl
                };
                if super::solver::subcap('n') && !self.params.submip && self.snap.is_none() && self.nodes <= 1 {
                    nl.min(tunable!("ENOMOTO_T_MIP_SUBCAP_NODES", 200u64, u64) + self.nodes / 20)
                } else {
                    nl
                }
            },
            // サブ MIP は解を探すためのものなので、ギャップは外側の設定より緩くてよい (外側の既定 0 でも 1e-4 で止める)
            // `ENOMOTO_T_MIP_SUBMIP_NOINC_GAP` = g (> 0、試作、既定 0 で今まで通り): 外側の求解に暫定解がまだなければ、サブ MIP をギャップ g で
            // 止めて早く解を返させる (並列のサブ MIP の解は終わるまで外側に渡らない。physiciansched6-2 では Local-MIP が解を出さない回に、
            // 打ち切り値なしの根の RENS が 49324 を見つけた後もギャップ 0.1% を詰めるのに 42〜44 秒・163〜252 ノードかかり、証明が間に合わなかった)
            rel_gap: {
                let g = if gap_highs { self.params.rel_gap } else { self.params.rel_gap.max(1e-4) };
                let ng = tunable!("ENOMOTO_T_MIP_SUBMIP_NOINC_GAP", 0.0, f64);
                if ng > 0.0 && !self.params.submip && self.incumbent.is_none() { g.max(ng) } else { g }
            },
            abs_gap: self.params.abs_gap.max(1e-6),
            // 診断用: `ENOMOTO_MIP_SUBMIP_VERBOSE` ならサブ MIP の経過も出す
            verbose: self.params.verbose && env_str!("ENOMOTO_MIP_SUBMIP_VERBOSE").is_some(),
            // 試作 `ENOMOTO_MIP_FINDGATE` の `l` ([`super::solver::findgate`]): 外側の根の並列の locks は打ち切り値なし (受け取りで磨く)
            cutoff: if super::solver::findgate('l') && self.heur_label == "locks" && self.parallel_submips && !self.params.submip && self.snap.is_none() && self.nodes <= 1 {
                f64::INFINITY
            } else {
                cutoff.unwrap_or_else(|| self.prune_limit())
            },
            fc_submip: self.fc_submip,
            nest_off: if self.params.submip { self.params.nest_off } else { super::solver::nesths('k') && self.incumbent.is_some() },
            nest_led: self.params.nest_led,
            // 時間・ノードの上限は上で与えた (土台の値は使わない)
            ..super::solver::MipParams::submip_base(time_limit, 0, self.params.seed)
        };
        // 試作 `ENOMOTO_MIP_SUBOUTER` (既定は切、analysis/slow_coll_20261219/hsfast.md の 12 節): 外側の根の RENS・RINS のサブ MIP は、
        // サブ MIP の軽くした設定 (強分岐・根のカット・木の中の発見法・LCG など) を使わず、外側の求解と同じ形で解く
        // (neos-555424 の根の RENS のサブ問題は、`params.submip` の読み出しを全部外側の扱いにすると 500 ノードで 1.30e6、サブ MIP の形では
        // 1.63〜1.68e6。効く所は 1 か所に集まらない。11 節)。時間・ノードの上限と成果連動の打ち切り ([`super::solver::ROOT_SUBMIP_CTL`]) は今のまま
        // 外側の形のサブ MIP の中 (`sub_outer`。成分の子にも引き継ぐ) とサブ MIP の入れ子の中では使わない (使うと中の根の RENS がまた
        // 外側の形になり、入れ子が止まらない。neos-3118745-obra の種 3 でスタックが溢れた)
        // 2026-12-20 (HEAD5 の指示、12.6 節): まず既定の形で解いて手間 `E_d` (ticks) を測り、続けて外側の形で、手間の期限 `E_d` と
        // 打ち切り値 (既定の形の解) で改善だけを探す。外側の形が改善を出すたびに期限を今 + `E_d` まで延ばす (成果が出ている間だけ続ける。
        // 新しい閾値は置かない)。並列 (別スレッド) のサブ MIP では使わない。同じスレッドで解くため、一時停止できる RENS (`RENS_RESUME`) も使わない
        let so_cand = subouter_on() && !self.params.submip && !self.params.sub_outer && SUBMIP_DEPTH.with(|d| d.get()) == 0 && self.snap.is_none() && self.nodes <= 1 && !self.parallel_submips && (self.heur_label.contains("RENS") || self.heur_label.contains("RINS"));
        // 今の LP の基底 (列の状態) をサブ MIP の根の LP の初めの基底にする (HiGHS の `rootbasis`。`ENOMOTO_MIP_NO_SUBMIP_BASIS` で
        // 使わない)。停滞による打ち切り (`ENOMOTO_T_MIP_SUBMIP_STALL`) と合わせて 93 問 (4 スレッド・60 秒、2 回): 主ギャップの和
        // 13.77 -> 12.99、SGM 38.29 -> 37.66 秒 (analysis/mip_primal_weakness_20261016.md)
        let basis = if env_str!("ENOMOTO_MIP_NO_SUBMIP_BASIS").is_none() && sub.n == p.n && self.lp.num_rows() >= p.m { Some(self.lp.basis().col) } else { None };
        // `ENOMOTO_MIP_SUBMIP_PC_INHERIT` (既定で使う。`0` で止める): 今の pseudocost をサブ MIP の初めの pseudocost にする (HiGHS の `pscostinit`)。
        // サブ MIP は空の pseudocost から始めるので、強分岐を減らす (`ENOMOTO_T_MIP_SUBMIP_RELIABLE`・`ENOMOTO_MIP_SUBMIP_HIGHS` の `s`) と分枝の見積りが全体の平均だけになる
        let sub_pc = (env_def!("ENOMOTO_MIP_SUBMIP_PC_INHERIT", "1").is_some() && sub.n == p.n).then(|| {
            let mut pc = self.pc.clone();
            pc.set_rows(0);
            pc
        });
        // 並列モード (根のヒューリスティクスの間): 別スレッドで解き始め、結果は後で受け取る
        if self.parallel_submips {
            self.submip_basis = basis;
            self.submip_pc = sub_pc;
            self.submip_hs_drop = hs_drop;
            self.submip_r0 = r0;
            self.submip_nosol = nosol;
            self.submip_same_obj = cutoff.is_none();
            self.spawn_submip(sub, params);
            return Some((super::solver::MipStatus::NotSolved, false));
        }
        let fix_rate = self.submip_fix_rate.take();
        let depth = SUBMIP_DEPTH.with(|d| d.get());
        SUBMIP_DEPTH.with(|d| d.set(depth + 1));
        let nest_prev = NEST_NODES.with(|c| c.replace(0));
        let hs_drop_prev = SUBMIP_HS_DROP.with(|f| f.replace(hs_drop));
        let r0_prev = SUBMIP_R0.with(|f| f.replace(r0));
        // 試作 `ENOMOTO_MIP_SUBOUTER` の 2 段では、外側の形の段にも同じ基底と pseudocost を渡す ([`Self::subouter_two_stage`])
        if so_cand {
            self.subouter_carry = Some((basis.clone(), sub_pc.clone()));
        }
        if let Some(b) = basis {
            super::solver::SUBMIP_BASIS.with(|s| *s.borrow_mut() = Some(b));
        }
        if let Some(pc) = sub_pc {
            super::solver::SUBMIP_PC.with(|s| *s.borrow_mut() = Some(pc));
        }
        // `ENOMOTO_MIP_FJ_P3=submip` (試作): サブ MIP の前処理でも p5s の前処理の変更を有効にする ([`super::fj_p3_problem`]。本体の問題は変えない)
        let p3 = env_str!("ENOMOTO_MIP_FJ_P3") == Some("submip") && !crate::fj_p3_force();
        if p3 {
            crate::set_fj_p3_force(true);
        }
        let t_sub = Instant::now();
        // 手間の単位の診断: このスレッドで解くサブ MIP の手間と CPU の秒
        let (tk0, cpu0) = (crate::ticks::raw(), super::cap_clock());
        // 診断 `ENOMOTO_MIP_DEBUG_SUBMIP_COMPONENTS`: 外側の根から出したサブ MIP の自由な列の連結成分 (前処理の前。後は `solve_problem` の中で出す)
        let comp_diag = super::debug_submip_components() && depth == 0;
        if comp_diag {
            super::SUBMIP_LABEL.with(|l| l.set(self.heur_label));
            super::report_submip_components(&sub, "before presolve");
        }
        // 成果連動の打ち切り (`ENOMOTO_MIP_NO_SUBMIP_OUTCOME_STOP` で使わない): 根の (主のスレッドで解く) サブ MIP も成果で打ち切る ([`super::solver::submip_outcome_stop`])
        // 試作 `ENOMOTO_MIP_HEUR4` の `o`: `r` で足した既定の形の RENS だけは成果連動で打ち切らない ([`heur4_on`])
        if super::solver::submip_outcome_stop() && !self.params.submip && self.snap.is_none() && self.nodes <= 1 && !HEUR4_NO_OUTCOME.with(|c| c.get()) {
            let c = super::solver::SubmipCtl::new(self.prune_limit()).with_nosol(nosol).with_subcap(self.root_lp_secs).with_subcap_t(self.params.time_limit)
                .with_fj_calls(self.fj_calls.clone())
                .with_outer_t1(super::solver::heur1t('n') && self.params.threads <= 1 && self.pool.is_none());
            let c = c.with_sc_twice(tk_u_budget.filter(|_| sc_twice).map(|b| (crate::ticks::total(), b)), &sc_went);
            // 試作 `ENOMOTO_MIP_LOSE6_2_SUBLB`: 目的関数を変えないサブ MIP に外側の下界を渡す
            let c = if super::solver::lose6_2_sublb() && cutoff.is_none() { c.with_outer_lb(self.root_lb_now(), self.bg_watch_job()) } else { c };
            super::solver::ROOT_SUBMIP_CTL.with(|s| *s.borrow_mut() = Some(std::sync::Arc::new(c)));
        }
        let node_limit = params.node_limit;
        // 診断用 (`ENOMOTO_MIP_SUBMIP_VERBOSE`): サブ MIP の始め・終わり・受け入れを番号付きで出す
        let trace = (self.params.verbose && submip_trace()).then(|| {
            let parent = SUBMIP_TAG.with(|t| t.borrow().clone());
            let nfree = (0..sub.n).filter(|&j| sub.is_int[j] && sub.col_lo[j] < sub.col_up[j]).count();
            submip_trace_begin(&parent, self.heur_label, self.nodes, nfree, sub.is_int.iter().filter(|&&b| b).count(), node_limit, params.time_limit, false)
        });
        // `ENOMOTO_MIP_RENS_RESUME` ([`super::solver::rens_resume_on`]): 根の RENS は専用のスレッドで解き、ノード上限まで進んだら
        // その時点の結果を受け取ってスレッドを一時停止のまま取っておく (やり直しはその続きから。[`Self::rens_resume`])
        let resumable = self.submip_is_rens && super::solver::rens_resume_on() && self.nodes <= 1 && tk_u_budget.is_none() && !so_cand;
        let tk_prev = tk_u_budget.map(crate::ticks::push_budget);
        let rw_t0 = crate::ticks::total();
        if let Some(w) = rw_arm {
            RW_EXT.with(|c| c.set((rw_t0, rw_t0 + w, true, crate::ticks::deadline(), crate::ticks::soft())));
            if self.params.verbose {
                eprintln!("MIP:   RENSWHY x: {} sub-MIP: limit {:.3} tick-s, wallet {:.3} tick-s (outer {:.3} so far)", self.heur_label, tk_u_budget.unwrap_or(0.0) * 1e-9, w * 1e-9, super::solver::rr2_now().unwrap_or(0.0));
            }
        }
        let mut paused = None;
        let (nfree_all, nint_all) = ((0..p.n).filter(|&j| sub.col_lo[j] < sub.col_up[j]).count(), sub.is_int.iter().filter(|&&b| b).count());
        let nfree_int = (0..sub.n).filter(|&j| sub.is_int[j] && sub.col_lo[j] < sub.col_up[j]).count();
        super::wc_mark("before the sub-MIP", false);
        let r = if resumable {
            // 前の一時停止は捨てる (同時に取っておくのは 1 本だけ)
            self.drop_rens_paused("a new RENS");
            let ctl = super::solver::ROOT_SUBMIP_CTL.with(|s| s.borrow().clone());
            let (h, link) = super::solver::spawn_resumable_submip(sub, params, env_str!("ENOMOTO_MIP_SUBMIP_NO_PRESOLVE").is_none());
            match link.wait() {
                Some(r) => {
                    paused = Some(super::solver::PausedSubmip { handle: Some(h), link, ctl, node_limit, nodes: r.nodes, iters: r.lp_iterations, objective: r.objective, nfree: nfree_int, nint: nint_all, at: Instant::now(), parallel: false });
                    r
                }
                None => h.join().unwrap_or_else(|e| std::panic::resume_unwind(e)),
            }
        } else if so_cand {
            self.subouter_two_stage(&sub, params)
        } else {
            super::solve_problem(&sub, params, env_str!("ENOMOTO_MIP_SUBMIP_NO_PRESOLVE").is_none())
        };
        if let Some(prev) = tk_prev {
            crate::ticks::pop_budget(prev);
        }
        // `RENSWHY` の `x`: 延ばしたサブ MIP が解を出さずに終わったら、使った手間を財布から引く (解を出したら引かない)
        if rw_arm.is_some() {
            let (_, _, left, _, _) = RW_EXT.with(|c| c.replace((0.0, 0.0, false, 0.0, 0.0)));
            crate::ticks::clear_extend();
            let improved = r.objective.is_some_and(|z| z < self.prune_limit_ex(false));
            let spent = crate::ticks::total() - rw_t0;
            let (k, mut used, sub) = RW_USED.with(|c| c.get());
            if !left && !improved {
                used += spent;
            }
            RW_USED.with(|c| c.set((k, used, sub + spent)));
            if self.params.verbose {
                eprintln!("MIP:   RENSWHY x: {} sub-MIP ended: extended {}, improved {improved}, {:.3} tick-s, wallet used so far {:.3} tick-s", self.heur_label, !left, spent * 1e-9, RW_USED.with(|c| c.get().1) * 1e-9);
            }
        }
        super::wc_mark("after the sub-MIP (postsolve etc.)", false);
        if u_set {
            // 前処理だけで終わって求解が上限を受け取らなかったときに残さない
            super::solver::SUBMIP_ITER_CAP.with(|c| c.set(0));
        }
        if let Some((id, prev)) = &trace {
            SUBMIP_TAG.with(|t| *t.borrow_mut() = prev.clone());
            eprintln!("MIP: SMT end id={id} status={:?} nodes={} objective={:?} secs={:.3} T={:.3}{}", r.status, r.nodes, r.objective, t_sub.elapsed().as_secs_f64(), submip_trace_secs(), if paused.is_some() { " paused=1" } else { "" });
        }
        if sc_went.load(std::sync::atomic::Ordering::Relaxed) {
            self.sc_done = sc_bounds;
            if self.params.verbose {
                eprintln!("MIP:   SUBCONT: the root sub-MIP of {} went on past its limit in place of the identical LP face: nodes {}, objective {:?}, {:.3} ticks in all", self.heur_label, r.nodes, r.objective, (crate::ticks::total() - sc_t0) * 1e-9);
            }
        }
        // 試作 `ENOMOTO_MIP_NESTHS` の `r`: 延ばした枠の手間を、最初の解の前と後に分けて出す
        if !self.params.submip {
            let (t0, _, tf) = NESTHS_EXT.with(|c| c.replace((0.0, 0.0, 0.0)));
            if t0 > 0.0 && self.params.verbose {
                let all = (crate::ticks::total() - t0) * 1e-9;
                let before = if tf > 0.0 { tf * 1e-9 } else { all };
                eprintln!("MIP:   NESTHS r: root reduced cost sub-MIP: {all:.3} tick-s ({before:.3} before the first solution, {:.3} after)", all - before);
            }
        }
        self.submip_full_nodes = r.nodes >= node_limit;
        crate::mip::dyncount_pre::cap(if self.nodes <= 1 { crate::mip::dyncount_pre::K::SUBMIP_NODES_ROOT } else { crate::mip::dyncount_pre::K::SUBMIP_NODES_TREE }, r.nodes as f64, node_limit as f64);
        // 入れ子のノードを親に数える: 固定の後に自由に残る列の割合を掛け、少なくとも 1 (HiGHS と同じ)
        let nest_in = NEST_NODES.with(|c| c.replace(nest_prev));
        if self.params.submip && self.nest_on('n') {
            let nfree_par = (0..p.n).filter(|&j| self.dom.lo[j] < self.dom.up[j]).count().max(1);
            let w = (nfree_all as f64 / nfree_par as f64).min(1.0);
            let used = ((w * (r.nodes + nest_in) as f64) as u64).max(1);
            NEST_NODES.with(|c| c.set(nest_prev + used));
        }
        self.last_submip_nodes = r.nodes;
        self.last_submip_bound = r.best_bound;
        super::solver::ROOT_SUBMIP_CTL.with(|s| *s.borrow_mut() = None);
        if p3 {
            crate::set_fj_p3_force(false);
        }
        super::solver::SUBMIP_BASIS.with(|s| *s.borrow_mut() = None);
        super::solver::SUBMIP_PC.with(|s| *s.borrow_mut() = None);
        SUBMIP_DEPTH.with(|d| d.set(depth));
        SUBMIP_HS_DROP.with(|f| f.set(hs_drop_prev));
        SUBMIP_R0.with(|f| f.set(r0_prev));
        if self.params.verbose {
            let tk1 = crate::ticks::raw();
            eprintln!("MIP:   sub-MIP: {nfree_all} free columns of {}, status {:?}, nodes {}, objective {:?}, bound {:.6e}, {:.2}s, {} LP iterations, TICKS cpu {:.3} {}{}", p.n, r.status, r.nodes, r.objective, r.best_bound, t_sub.elapsed().as_secs_f64(), r.lp_iterations, super::cap_clock() - cpu0, (0..crate::ticks::NK).map(|k| format!("{} {}", crate::ticks::NAMES[k], tk1[k] - tk0[k])).collect::<Vec<_>>().join(" "), if paused.is_some() { " (paused at the node limit)" } else { "" });
        }
        // 診断 (道筋は変えない、analysis/heurbudget_20261227): サブ MIP 1 本の手間の期限・使った手間・CPU 秒・秒
        if super::solver::rhstat_on() && !self.params.submip && self.snap.is_none() {
            eprintln!("RHSUB\t{}\t{:?}\t{:.4}\t{:.4}\t{:.4}\t{}\t{:?}", self.heur_label, tk_u_budget.map(|b| b * 1e-9), (crate::ticks::total() - sc_t0) * 1e-9, super::cap_clock() - cpu0, t_sub.elapsed().as_secs_f64(), r.nodes, r.status);
        }
        if let Some((h, nfi, z0)) = frag {
            eprintln!(
                "FRAG: t {:.2} tid {} node {} label {:?} nfree_int {nfi} hash {h:08x} inc {z0} status {:?} nodes {} obj {:?} secs {:.2}",
                frag_t0().elapsed().as_secs_f64(),
                self.pool_tid,
                self.nodes,
                self.heur_label,
                r.status,
                r.nodes,
                r.objective,
                t_sub.elapsed().as_secs_f64()
            );
        }
        if comp_diag {
            eprintln!("SUBMIP_COMP: {} result: status {:?}, nodes {}, {:.2}s", self.heur_label, r.status, r.nodes, t_sub.elapsed().as_secs_f64());
            super::SUBMIP_LABEL.with(|l| l.set(""));
        }
        // 診断用 (`ENOMOTO_MIP_MEMBQ_HDIAG`、analysis/membq_path_20261105.md): 木の中の改善ヒューリスティクスのサブ MIP の結果を 1 行ずつ出す
        let hdiag = env_str!("ENOMOTO_MIP_MEMBQ_HDIAG").is_some() && !self.params.submip && self.nodes > 1;
        let hdiag_obj = r.objective;
        self.submip_nosol_timeout = r.status == super::solver::MipStatus::TimeLimit && r.x.is_none();
        self.submip_root_undone = self.submip_nosol_timeout && r.nodes == 0 && r.best_bound == f64::NEG_INFINITY;
        self.heur_iters += r.lp_iterations;
        let acc = match r.x {
            Some(x) => {
                let child = SUBMIP_CHILD.with(|c| c.replace(trace.as_ref().map_or(0, |t| t.0)));
                let a = self.try_incumbent(x);
                SUBMIP_CHILD.with(|c| c.set(child));
                a
            }
            None => false,
        };
        if let Some((id, _)) = &trace {
            eprintln!("MIP: SMT acc id={id} accepted={} T={:.3}", acc as u8, submip_trace_secs());
        }
        if hdiag {
            let inc = self.incumbent.as_ref().map_or(f64::NAN, |(z, _)| *z);
            eprintln!(
                "HDIAG: t {:.2} tid {} node {} {} free {}/{} limit {} nodes {:.2}s | status {:?} nodes {} obj {:?} {:.2}s acc {} inc {:.1} lb_k {:.1}",
                self.start.elapsed().as_secs_f64(), self.pool_tid, self.nodes, self.heur_label, nfree_int, nint_all, node_limit, time_limit, r.status, r.nodes, hdiag_obj, t_sub.elapsed().as_secs_f64(), acc as u8, inc, self.lb_k
            );
        }
        if let Some(fr) = fix_rate {
            self.note_fix_rate(fr, r.status == super::solver::MipStatus::Infeasible, acc);
        }
        self.subb_note(r.status, acc);
        if paused.is_some() {
            self.rens_paused = paused;
        }
        Some((r.status, acc))
    }

    /// `ENOMOTO_MIP_RENS_RESUME`: 一時停止している RENS のサブ MIP ([`Self::rens_paused`]) を捨てる (止めの合図を出してスレッドの終わりを待つ)。
    pub(super) fn drop_rens_paused(&mut self, why: &str) {
        if let Some(ps) = self.rens_paused.take() {
            let t0 = Instant::now();
            let (nodes, held) = (ps.nodes, ps.at.elapsed().as_secs_f64());
            drop(ps);
            if self.params.verbose {
                eprintln!("MIP:   RENS (more nodes): paused sub-MIP ({nodes} nodes, held {held:.2}s) dropped ({why}), {:.3}s to stop", t0.elapsed().as_secs_f64());
            }
        }
    }

    /// `ENOMOTO_MIP_RENS_RESUME` ([`super::solver::rens_resume_on`]): ノード上限で一時停止している RENS のサブ MIP を、ノード上限を
    /// 1 回目の上限の `submip_node_mult` 倍 (通算) に、時間の上限を今の残り時間から新しいサブ MIP と同じ決め方 ([`Self::submip_time_limit`])
    /// で、打ち切り値を今の刈り込みの上限にして続きから解く。見つけた解を受け入れたら真。
    pub(super) fn rens_resume(&mut self) -> bool {
        let Some(ps) = self.rens_paused.take() else { return false };
        let node_limit = ((ps.node_limit as f64) * self.submip_node_mult) as u64;
        let secs = self.submip_time_limit().0.min(self.rens_cont_secs);
        let cutoff = self.prune_limit();
        if secs <= 0.0 || node_limit <= ps.nodes {
            drop(ps);
            return false;
        }
        let (nodes0, iters0, held, par) = (ps.nodes, ps.iters, ps.at.elapsed().as_secs_f64(), ps.parallel);
        let trace = (self.params.verbose && submip_trace()).then(|| {
            let parent = SUBMIP_TAG.with(|t| t.borrow().clone());
            let (id, prev) = submip_trace_begin(&parent, self.heur_label, self.nodes, ps.nfree, ps.nint, node_limit, secs, false);
            let mine = SUBMIP_TAG.with(|t| t.replace(prev));
            eprintln!("MIP: SMT resume id={id} from_nodes={nodes0} T={:.3}", submip_trace_secs());
            (id, mine)
        });
        if self.params.verbose {
            eprintln!(
                "MIP:   RENS (more nodes): resuming the paused {} sub-MIP at {nodes0} nodes (objective {:?}, held {held:.2}s): node limit {} -> {node_limit}, time limit {secs:.2}s, cutoff {cutoff:.10e}",
                if par { "parallel" } else { "sequential" },
                ps.objective,
                ps.node_limit
            );
        }
        let t0 = Instant::now();
        let iters = self.submip_iter_cap_u();
        let secs = if iters > 0 { secs * 10.0 } else { secs };
        let r = ps.resume(super::solver::ResumeCmd { node_limit, secs, cutoff, iters, tag: trace.as_ref().map(|t| t.1.clone()) });
        let Some(r) = r else {
            if let Some((id, _)) = &trace {
                eprintln!("MIP: SMT end id={id} status=NotSolved nodes={nodes0} objective=None secs={:.3} T={:.3}", t0.elapsed().as_secs_f64(), submip_trace_secs());
            }
            return false;
        };
        if let Some((id, _)) = &trace {
            eprintln!("MIP: SMT end id={id} status={:?} nodes={} objective={:?} secs={:.3} T={:.3}", r.status, r.nodes, r.objective, t0.elapsed().as_secs_f64(), submip_trace_secs());
        }
        self.submip_full_nodes = r.nodes >= node_limit;
        self.heur_iters += r.lp_iterations.saturating_sub(iters0);
        if self.params.verbose {
            eprintln!("MIP:   sub-MIP (resumed): status {:?}, nodes {} ({} after the pause), objective {:?}, {:.2}s", r.status, r.nodes, r.nodes.saturating_sub(nodes0), r.objective, t0.elapsed().as_secs_f64());
        }
        let acc = match r.x {
            Some(x) => {
                let child = SUBMIP_CHILD.with(|c| c.replace(trace.as_ref().map_or(0, |t| t.0)));
                let a = self.try_incumbent(x);
                SUBMIP_CHILD.with(|c| c.set(child));
                a
            }
            None => false,
        };
        if let Some((id, _)) = &trace {
            eprintln!("MIP: SMT acc id={id} accepted={} T={:.3}", acc as u8, submip_trace_secs());
        }
        acc
    }

    /// 今の LP のカットの行 (問題の行より後ろ) のうち、LP 解で上限か下限に (相対 1e-6 で) 接しているもの。
    fn lp_tight_cut_rows(&self) -> Vec<(Vec<(usize, f64)>, f64, f64)> {
        let m0 = self.p.m;
        let nr = self.lp.num_rows();
        if nr <= m0 {
            return Vec::new();
        }
        let act = self.lp.row_activities();
        let mut out = Vec::new();
        for i in m0..nr {
            // 試作 `ENOMOTO_MIP_ROWSYMH` の `g`: 支配のカットはサブ MIP (目的や境界の違う問題) では成り立たないので写さない
            if self.is_dom_row(i) {
                continue;
            }
            let (l, u) = self.lp.row_bounds(i);
            let a = act[i];
            let tight = (u.is_finite() && a >= u - 1e-6 * (1.0 + u.abs())) || (l.is_finite() && a <= l + 1e-6 * (1.0 + l.abs()));
            if tight {
                let mut r = self.lp.row(i);
                r.sort_by_key(|&(j, _)| j);
                out.push((r, l, u));
            }
        }
        out
    }

    /// 目的値の二分探索 (`ENOMOTO_MIP_OBJ_BISECT`): 下界 `lb` と暫定解 `ub` の間の目標値
    /// `t = lb + f (ub - lb)` (f は既定 0.5) を打ち切り値にして、問題全体をノード数を限ったサブ MIP で解く。
    /// - 解が見つかれば暫定解が良くなる (f は 0.5 に戻す)
    /// - サブ MIP が探索を終えて解がなければ「t 未満の解はない」と証明できたので、下界を t にする (f は 0.5 に戻す)
    /// - 制限で終わったら f を暫定解の側へ寄せる ((1 + f) / 2、最大 0.9)
    /// 目標値は行として加えず打ち切り値として渡す (行にすると LP が強く退化する)。見つけた解なら真。
    pub(super) fn objective_bisection(&mut self, lb: f64) -> bool {
        let Some(ub) = self.incumbent.as_ref().map(|(z, _)| *z) else { return false };
        let lb = lb.max(self.bisect_lb);
        if !lb.is_finite() || ub - lb <= 1e-6 * (1.0 + ub.abs()) {
            return false;
        }
        let t = lb + self.bisect_frac * (ub - lb);
        self.bisect_stats[0] += 1;
        let mut sub = self.p.clone();
        sub.col_lo = self.dom.global_lo.clone();
        sub.col_up = self.dom.global_up.clone();
        let nodes = tunable!("ENOMOTO_T_MIP_BISECT_NODES", 2000u64, u64);
        let r = self.solve_submip_problem(sub, nodes, Some(t));
        let (status, found) = r.unwrap_or((super::solver::MipStatus::NotSolved, false));
        // 「打ち切り値 t の下で実行不能」を大域的な下界にできるのは、サブ MIP の箱が大域的な境界のままだったときだけ。試作 `SUBB_DIV`
        // ([`Self::subb_diversify`]) が箱を変えた回 (固定を足して狭めた) の実行不能は、その箱の中だけの事実なので下界にしない
        // (analysis/globalshare_20261213 の 3 節。どちらも既定は切の試作の組み合わせでだけ起きる)
        let proven = !found && matches!(status, super::solver::MipStatus::Infeasible) && !self.subb.changed;
        if found {
            self.bisect_stats[1] += 1;
            self.bisect_frac = 0.5;
        } else if proven {
            self.bisect_stats[2] += 1;
            self.bisect_lb = self.bisect_lb.max(t);
            self.bisect_frac = 0.5;
        } else {
            self.bisect_frac = (0.5 * (1.0 + self.bisect_frac)).min(0.9);
        }
        if self.params.verbose {
            eprintln!(
                "MIP: objective bisection: lb {lb:.10e} ub {ub:.10e} target {t:.10e} -> status {status:?}, found {found}, proven {proven} (calls {}, found {}, proven {})",
                self.bisect_stats[0], self.bisect_stats[1], self.bisect_stats[2]
            );
        }
        found
    }

    /// 固定 (列, 下限, 上限) を順に今の定義域に積み、1 つずつ伝播する。矛盾する固定は飛ばす (サブ MIP が丸ごと
    /// 実行不能になるのを防ぐ。HiGHS の RENS・RINS と同じ考え)。戻り値は (積んだ後の定義域の下限, 上限, 積めた数)。
    /// 定義域は戻す。
    fn propagated_fixings(&mut self, fixes: &[(usize, f64, f64)]) -> (Vec<f64>, Vec<f64>, usize) {
        let p = self.p;
        let pos = self.dom.stack_len();
        let mut applied = 0usize;
        if env_str!("ENOMOTO_MIP_SUBMIP_FIX_NO_PROP").is_some() {
            let (mut lo, mut up) = (self.dom.lo.clone(), self.dom.up.clone());
            for &(j, l, u) in fixes {
                lo[j] = lo[j].max(l);
                up[j] = up[j].min(u);
            }
            return (lo, up, fixes.len());
        }
        let work0 = self.dom.debug_work();
        let work_cap = crate::noconst_pre::or(crate::noconst_pre::Np::WcF, u64::MAX, 20 * p.rows.iter().map(|r| r.len() as u64).sum::<u64>() + 1_000_000);
        for (k, &(j, l, u)) in fixes.iter().enumerate() {
            if k % 64 == 0 && (self.time_up() || self.dom.debug_work() - work0 > work_cap) {
                break;
            }
            if self.dom.lo[j] >= l && self.dom.up[j] <= u {
                applied += 1;
                continue;
            }
            let before = self.dom.stack_len();
            self.dom.tighten_lower(p, j, l);
            self.dom.tighten_upper(p, j, u);
            if self.heur_propagate(before, 'n') {
                applied += 1;
            } else {
                self.dom.backtrack_to(p, before);
            }
        }
        crate::mip::dyncount_pre::cap(crate::mip::dyncount_pre::K::WC_FIX, (self.dom.debug_work() - work0) as f64, work_cap as f64);
        let (lo, up) = (self.dom.lo.clone(), self.dom.up.clone());
        self.dom.backtrack_to(p, pos);
        (lo, up, applied)
    }

    /// `ENOMOTO_MIP_SUBMIP_HIGHS_TRIM` (既定 `r`。`0` で止める): これから作るサブ MIP を `ENOMOTO_MIP_SUBMIP_HIGHS` の形にせず、既定の形で
    /// 解くか (そのサブ MIP の中の入れ子のサブ MIP も同じ。印は [`SUBMIP_HS_DROP`])。値の文字: `r` 外側の求解の再スタートの後の根のサブ MIP、
    /// `d` 深さ 2 以上のサブ MIP (サブ MIP の中で作るもの)。どちらの文字も含まない値なら両方。HiGHS 風のサブ MIP (hs、`-s`) は根のカット 25 ラウンド・
    /// サブ MIP の中の RENS で 1 本が重く、binkar10_1 では良い解で再スタートが 3 回起きるたびに根のヒューリスティクスを回し直し (5.9 → 25 秒)、
    /// dcmulti では入れ子の RENS のサブ MIP も 25 ラウンドのカットを回していた。一方、h80x6320d の得は最初の根のサブ MIP (LP face) が
    /// 7 秒で最適解を出すことから来る (analysis/diag_hsletters_20261031.md)
    ///
    /// `ENOMOTO_MIP_SUBMIP_HIGHS_RESTART` (試作、既定では使わない): 外側の求解の再スタートの後の根で作るサブ MIP (と中の入れ子) で使う文字。
    /// `-` で始まる並びならその文字を抜き (例 `-cht`)、そうでなければその文字だけを残す (`SUBMIP_HIGHS` にない文字は足さない)。
    /// `TRIM=r` は全部の文字を抜くのと同じ。`ENOMOTO_T_MIP_SUBMIP_RELIABLE`・`ENOMOTO_MIP_SUBMIP_PC_INHERIT` は文字ではないので変わらない
    /// (analysis/restart_letters_20261031.md)
    ///
    /// `ENOMOTO_MIP_SUBMIP_HIGHS_DEEP` (試作、既定では使わない): 深さ 2 以上のサブ MIP (サブ MIP の中で作るもの) で使う文字。書き方は
    /// `_RESTART` と同じ (`-c` なら `c` だけ抜く)。`TRIM=d` は全部の文字を抜くのと同じ。n5-3 の cand では、深さ 1 のサブ MIP の中の
    /// RENS (深さ 2) も根のカットを 25 ラウンド回し、1 本 2 秒かかっていた (analysis/cand_slow_n5-3_20261031.md)
    ///
    /// 返すのは、これから作るサブ MIP で抜く文字の印 ([`super::submip_hs_bit`] の和。今のスレッドの印も含む)
    pub(super) fn hs_drop(&self) -> u16 {
        let inherited = SUBMIP_HS_DROP.with(|f| f.get());
        let restart_root = !self.params.submip && self.params.restarts > 0 && self.nodes <= 1;
        let mut m = inherited;
        if let Some(v) = env_def!("ENOMOTO_MIP_SUBMIP_HIGHS_TRIM", "r") {
            let all = !v.contains('r') && !v.contains('d');
            if ((all || v.contains('r')) && restart_root) || ((all || v.contains('d')) && SUBMIP_DEPTH.with(|d| d.get()) >= 1) {
                m = u16::MAX;
            }
        }
        if SUBMIP_DEPTH.with(|d| d.get()) >= 1 {
            if let Some(v) = env_str!("ENOMOTO_MIP_SUBMIP_HIGHS_DEEP") {
                m |= match v.strip_prefix('-') {
                    Some(d) => super::submip_hs_mask(d),
                    None => !super::submip_hs_mask(v),
                };
            }
        }
        if restart_root {
            if let Some(v) = env_str!("ENOMOTO_MIP_SUBMIP_HIGHS_RESTART") {
                m |= match v.strip_prefix('-') {
                    Some(d) => super::submip_hs_mask(d),
                    None => !super::submip_hs_mask(v),
                };
            }
        }
        m
    }

    /// `ENOMOTO_MIP_SUBMIP_RELIABLE_RESTART_ONLY` (試作、既定では使わない) で、これから作るサブ MIP (と中の入れ子) に
    /// `ENOMOTO_T_MIP_SUBMIP_RELIABLE` を効かせるか: 外側の求解の再スタート後の根で作るサブ MIP だけ。最初の根のサブ MIP は強分岐ありのまま
    /// (h80x6320d・physiciansched6-2 の得は最初の根の hs のサブ MIP から来る。analysis/restart_pc_20261031.md)
    pub(super) fn submip_r0_on(&self) -> bool {
        SUBMIP_R0.with(|f| f.get()) || (!self.params.submip && self.params.restarts > 0 && self.nodes <= 1)
    }

    /// 暫定解がないサブ MIP の中でも、暫定解がない根の RENS を使ってよいか (`ENOMOTO_MIP_SUBMIP_RENS`)。
    /// HiGHS はサブ MIP の中でも RENS を回し (ヒューリスティクスの努力量 0.8)、30n20b8 の最初の解 553 は、根の RENS の
    /// サブ MIP の中の RENS のサブ MIP の中の RENS (深さ 3) のランダム丸めで見つけている。サブ MIP の入れ子の深さ
    /// ([`SUBMIP_DEPTH`]) が `ENOMOTO_T_MIP_SUBMIP_RENS_DEPTH` (既定 2。深さ 3 のサブ MIP まで作る) 以下のときだけ
    pub(super) fn nested_rens_ok(&self) -> bool {
        let d = SUBMIP_DEPTH.with(|d| d.get());
        if d >= 1 && self.nest_on('n') {
            return true;
        }
        (env_str!("ENOMOTO_MIP_SUBMIP_RENS").is_some() || super::submip_highs('h')) && d >= 1 && d as usize <= tunable!("ENOMOTO_T_MIP_SUBMIP_RENS_DEPTH", 2usize, usize)
    }

    /// 手間の期限 `secs` (秒に直したもの) で止めるサブ MIP に渡す時間の上限 = 壁時計の番人。10 倍と残りの短い方。
    /// 1 スレッドの手間の時計 ([`super::solver::rr2_det`]) では、ほかの番人と同じく 1 秒以上にし、比べる残りも壁時計の期限までにする
    /// ([`Self::secs_left`] は手間の番人を持つ求解では手間の残りを返すので、残りが 30 ミリ秒ぶんの手間なら番人も 30 ミリ秒になり、手間より先に
    /// 当たって道筋が走るたびに変わった。rocII-5-11、analysis/wallclock_20261225)
    fn tick_net(&self, secs: f64) -> f64 {
        if super::solver::rr2_det() {
            let wall = self.deadline.map_or(f64::INFINITY, |d| d.saturating_duration_since(Instant::now()).as_secs_f64());
            (10.0 * secs).max(1.0).min(wall)
        } else {
            (10.0 * secs).min(self.secs_left())
        }
    }

    /// 試作 `ENOMOTO_MIP_TICKS` の `s`: 手間の期限の中で解いているサブ MIP なら、このスレッドの手間の残り (秒に直したもの)
    pub(super) fn tk_s_left(&self) -> Option<f64> {
        (super::ticks_on('s') && self.params.submip && crate::ticks::has_budget()).then(|| crate::ticks::left() * 1e-9)
    }

    /// 試作 `ENOMOTO_MIP_SUBMIP_HEUR` の `l` ([`subheur`]): サブ MIP の根の終わりに Local-MIP (連鎖の手あり) を回し、見つけた解を
    /// 暫定解の候補にする。時間でなく手数で止める: 予算の仕事量 `ENOMOTO_T_MIP_SUBHEUR_LM_WORK` × 非零の数を、Local-MIP の 1 手の
    /// 仕事量の見積もり ([`super::localmip::LocalMip::run`] の `step_work` と同じ式) で割った手数まで。Local-MIP は短い切れ
    /// (`ENOMOTO_T_MIP_SUBHEUR_LM_SLICE` 秒、既定 0.05) ずつ回し、切れの間に手数を見る (時間の期限と止めの合図も見る)。
    /// `s` も付けば、暫定解 (trivial などの解) を出発点にする
    pub(super) fn subheur_local_mip(&mut self) -> bool {
        self.hs_run("subheur_local_mip", |s| s.subheur_local_mip_hs())
    }

    fn subheur_local_mip_hs(&mut self) -> bool {
        let p = self.p;
        if p.n == 0 || p.m == 0 {
            return false;
        }
        let nnz: usize = p.rows.iter().map(|r| r.len()).sum::<usize>().max(1);
        let cols = tunable!("ENOMOTO_T_MIP_LOCALMIP_SAMPLE_COLS", 64usize, usize).max(1);
        let step_work = ((nnz / p.m.max(1) + nnz / p.n.max(1) + 1) * cols) as f64;
        let budget = tunable!("ENOMOTO_T_MIP_SUBHEUR_LM_WORK", 200.0, f64) * nnz as f64;
        let max_steps = (budget / step_work).ceil().max(1.0) as u64;
        let slice = tunable!("ENOMOTO_T_MIP_SUBHEUR_LM_SLICE", 0.05, f64).max(0.001);
        let seed = self.rng ^ 0x6A09_E667_F3BC_C909;
        let t0 = Instant::now();
        // 試作 `ENOMOTO_MIP_DEPDROP` の `h`: 消した従属な等式を足した問題 (共有の写し、[`Self::heur_problem`]) で探す
        let hp = self.heur_problem();
        let p: &MipProblem = hp.as_deref().unwrap_or(p);
        let Some(mut lm) = super::localmip::LocalMip::new(p, &self.dom.global_lo, &self.dom.global_up, seed, true) else { return false };
        if subheur('s') {
            if let Some((_, inc)) = self.incumbent.as_ref() {
                lm.set_start(inc);
            }
        }
        // 試作 `ENOMOTO_MIP_LMIP_SCORE_TICKS` (analysis/workcount_20261125): 手数の上限 (予算 / 1 手の見当) の代わりに、仕事の量
        // ([`super::localmip::LocalMip::real_work`]、列の走査で実際に見た非零を含む) が予算に届いたら止める (`run` の中でも `work_cap` で止める)
        let score_ticks = env_str!("ENOMOTO_MIP_LMIP_SCORE_TICKS").is_some_and(|v| v != "0") || crate::ticks::tickfill('s');
        let max_steps = if score_ticks {
            lm.work_cap = budget as u64;
            u64::MAX
        } else {
            max_steps
        };
        let mut found = false;
        let mut slices = 0u64;
        while !lm.done && lm.res.steps < max_steps && !(score_ticks && lm.real_work(step_work as u64) >= budget as u64) && !self.time_up() {
            let mut until = Instant::now() + std::time::Duration::from_secs_f64(slice);
            if let Some(d) = self.deadline {
                until = until.min(d);
            }
            lm.run(until, None, &|_| {});
            slices += 1;
            if let Some(x) = lm.res.best.take() {
                if p.is_feasible(&x, 1e-6) && self.try_incumbent(x) {
                    found = true;
                }
            }
        }
        if self.params.verbose || env_str!("ENOMOTO_MIP_DEBUG_SUBHEUR").is_some() {
            eprintln!(
                "MIP:   SUBHEUR Local-MIP (sub-MIP depth {}): steps {} of {max_steps} (work {:.3e}, step work {step_work:.0}, real work {:.3e}), {slices} slices, found {found}, incumbent {:?} ({:.2}s)",
                SUBMIP_DEPTH.with(|d| d.get()),
                lm.res.steps,
                budget,
                lm.real_work(step_work as u64) as f64,
                self.incumbent.as_ref().map(|(z, _)| *z),
                t0.elapsed().as_secs_f64()
            );
        }
        found
    }

    /// `ENOMOTO_MIP_RENS_MAX_DEPTH` (既定 2、2026-11-01 に trim3 として既定化。大きな値 (例 `1000`) で上限なし = 元の振る舞い): これから作る RENS のサブ MIP の入れ子の深さ
    /// (今の [`SUBMIP_DEPTH`] + 1。外側の根の RENS が深さ 1、`SMT begin` の `depth` と同じ数え方) がこの値を超えるなら RENS を呼ばない。
    /// 旧来の RENS (`h` の [`Self::submip_rens_old`])・暫定解なしの RENS ([`Self::nested_rens_ok`])・`RENS (LP before cuts)`・
    /// `RENS (more nodes)` のどの道も [`Self::rens`] の入口で止める。`2` で深さ 3 の RENS を作らない (今の既定では深さ 3 の RENS は
    /// 58 問で 135 本のうち 134 本が解なし、analysis/submip_where_20261101.md)、`1` で入れ子の RENS を全部止める
    /// (analysis/rens_depth3_20261101.md)
    pub(super) fn rens_depth_ok(&self) -> bool {
        let max = tunable!("ENOMOTO_MIP_RENS_MAX_DEPTH", 2, usize);
        (SUBMIP_DEPTH.with(|d| d.get()) as usize) < max || (self.params.submip && self.nest_cut_ok() && self.nest_on('n') && crate::solvestack::room() && NESTHS_DL.with(|c| c.get()).is_none_or(|t| std::time::Instant::now() < t))
    }

    /// `ENOMOTO_MIP_SUBMIP_RENS_CUTOFF` (試作、既定では使わない): 打ち切り値が有限の (外側に暫定解がある) 深さ 1 のサブ MIP
    /// (RINS など) の根でも、暫定解がない根の RENS (ダイビング式、[`Self::nested_rens_ok`] と同じ小さいやり直し) を回し、
    /// Feasibility Pump とダイビングを使わない (`ENOMOTO_MIP_SUBMIP_LIGHT_HEUR` と同じ)。physiciansched6-2 の根の RINS の
    /// サブ MIP (自由な整数列 約 2400) は、HiGHS なら 1 ノード 1.7〜3 秒で 49424・49324 を出すが、ENOMOTO はポンプと
    /// ダイビングに 14 秒使い、木は強分岐で 1 ノード 2 秒かかって進まない。同じサブ MIP を打ち切り値なしで解くと、
    /// 入れ子の RENS が 49324 を出す (analysis/physprimal_20261024.md)
    /// 値が `old` なら、ダイビング式でなく旧来の RENS (LP 解で整数値の列を全部固定) を回し、ポンプとダイビングも使う
    /// ([`Self::submip_rens_old`])。
    pub(super) fn submip_rens_cutoff(&self) -> bool {
        self.params.submip && self.params.cutoff.is_finite() && SUBMIP_DEPTH.with(|d| d.get()) == 1 && env_str!("ENOMOTO_MIP_SUBMIP_RENS_CUTOFF").is_some_and(|v| v != "old")
    }

    /// `ENOMOTO_MIP_SUBMIP_RENS_CUTOFF=old`: [`Self::submip_rens_cutoff`] の旧来の RENS の形。
    pub(super) fn submip_rens_old(&self) -> bool {
        // `ENOMOTO_MIP_SUBMIP_HIGHS` の `h` でも使う (HiGHS はサブ MIP の中でもヒューリスティクスの努力量 0.8 で RENS を回す)
        self.params.submip && self.params.cutoff.is_finite() && SUBMIP_DEPTH.with(|d| d.get()) == 1 && (env_str!("ENOMOTO_MIP_SUBMIP_RENS_CUTOFF") == Some("old") || (super::submip_highs('h') && env_str!("ENOMOTO_MIP_SUBMIP_RENS_CUTOFF").is_none()))
    }

    /// RENS (HiGHS の `HighsPrimalHeuristics::RENS` に倣う): LP 解で整数値の整数列を、残りの自由な列の 1 割ずつ
    /// 伝播しながら固定し、そのたびに LP を解き直す (LP が実行不能になったら直前の段に戻る、最大 10 回)。整数値の列が
    /// なくなったら分数の列を丸めて固定する。整数列の固定率が目標 (成功・失敗した固定率から決める、初期 0.6) に
    /// 達したら、その定義域でサブ MIP を解く。`x` は使わない (今の LP 解から始める)。
    pub(super) fn rens(&mut self, _x: &[f64]) -> bool {
        self.hs_run("rens", |s| s.rens_hs(_x))
    }

    fn rens_hs(&mut self, _x: &[f64]) -> bool {
        let p = self.p;
        let nested = self.params.submip;
        if !self.rens_depth_ok() {
            return false;
        }
        if self.submip_rens_old() && !self.nest_on('f') {
            // 入れ子のサブ MIP に、残り時間の `ENOMOTO_T_MIP_SUBMIP_RENS_OLD_FRAC` (0.3) を与える (既定の 0.07 では 0.5 秒で時間切れ)
            let keep = self.submip_time_frac;
            self.submip_time_frac = tunable!("ENOMOTO_T_MIP_SUBMIP_RENS_OLD_FRAC", 0.3, f64);
            let r = self.rens_old(_x);
            self.submip_time_frac = keep;
            return r;
        }
        let rens_cut = self.submip_rens_cutoff();
        if nested && !self.nested_rens_ok() && !rens_cut {
            return false;
        }
        // 既定は旧来の全部固定 (ダイビング式は簡単な問題でサブ MIP に時間を取られ、40 問の幾何平均が
        // 29.91 -> 30.41 に悪化した。それを選ぶ試作 `ENOMOTO_MIP_RENS_DIVE` は 2026-11-18 に削除)
        // 暫定解がない根 (`ENOMOTO_MIP_NO_NOINC_RENS` で無効): ダイビング式で目標の固定率 0.8、サブ MIP に残り時間の 4 割
        // (最大 20 秒) を与える。neos-1456979 はこれで 12 秒で 216 を見つける (HiGHS は 13 秒で 206。以前は 60 秒で解なし)。
        // 全部まとめて固定する旧来の RENS は、この問題でサブ MIP が 0 ノードで実行不能になる
        // (再スタート後の根は暫定解を打ち切り値としてだけ持つので、打ち切り値が有限なら対象外)。
        // 40 問: 動くのは 30n20b8・flugpl・neos-1456979・timtab1 の 4 問。19 問 27.69 (無効なら 18 問 28.06)、
        // neos-1456979 は解なし -> 285、timtab1 は 1257510 -> 862380
        // `ENOMOTO_MIP_RENS_HIGHS` (試作、既定では使わない): 暫定解の有無に関係なく、外側の根の RENS をこのダイビング式 + やり直しの形に
        // する (HiGHS の `HighsPrimalHeuristics::RENS`: 目標の固定率 0.6 から、サブ MIP が解を出さなければ達した固定率の半分でやり直す)。
        // physiciansched6-2 では HiGHS の根の RENS が固定率 0.6・0.33 で実行不能、0.16 (自由な整数列 3795) で 49324 を出す
        // (根のカットを止めた回)。ENOMOTO は Local-MIP の暫定解が先にあるので、既定ではこの形に入らず、全部固定の RENS が実行不能で終わる
        // (analysis/highstree_phys_20261024.md)
        let rens_highs = env_str!("ENOMOTO_MIP_RENS_HIGHS").is_some() && !nested;
        let nest_i = nested && self.nest_on('i') && self.nest_cut_ok();
        if (((self.incumbent.is_none() && (self.prune_limit_ex(false).is_infinite() || rens_cut || (nested && self.nest_on('f')))) || nest_i || self.fj_poor()) || rens_highs) && self.nodes <= 1 && !self.noinc_rens_done && env_str!("ENOMOTO_MIP_NO_NOINC_RENS").is_none() {
            // 根の 2 回目の呼び出し (カット前の LP 解) はダイビング式では同じ LP から始めるので、この形は 1 回だけ
            self.noinc_rens_done = true;
            // 試作 `ENOMOTO_MIP_PRIMAL` の `h` (C5、[`primal`]、analysis/primal_20261117): 外側の根の暫定解なしの RENS を HiGHS の形にする。
            // ダイブで目標の固定率まで固定する代わりに、LP 解で整数値の列だけを固定し、分数の列は切り下げ・切り上げの範囲に締める ([`Self::rens_old`])。
            // 止めるのは時間でなく節点の数: 時間の上限を残りの `ENOMOTO_T_MIP_PRIMAL_RENS_TIME_FRAC` (0.5) 倍 (最大の上限なし) にし、節点の上限を
            // `ENOMOTO_T_MIP_PRIMAL_RENS_NODES_MULT` (1) 倍にする (HiGHS は tbfp-network で暫定解なしの根のサブ MIP を約 190 秒回して最適解を出す)
            if primal('h') && !nested && self.nodes <= 1 {
                let keep = (self.submip_time_frac, self.submip_time_max, self.submip_node_mult);
                self.submip_time_frac = tunable!("ENOMOTO_T_MIP_PRIMAL_RENS_TIME_FRAC", 0.5, f64);
                self.submip_time_max = f64::INFINITY;
                self.submip_node_mult *= tunable!("ENOMOTO_T_MIP_PRIMAL_RENS_NODES_MULT", 1.0, f64);
                // `g`: LP で整数値の列を全部固定する形 ([`Self::rens_old`])。tbfp-network では自由な列が 263 本しか残らず 0.2 秒で実行不能
                // (analysis/primal_20261117 の 7 節)。既定の `h` は HiGHS 1.15.1 の RENS と同じダイブ ([`Self::subfix_dive`]: lock の順に締め、
                // 目標の固定率 (初め 0.6) で止め、根で実行不能なら目標を半分にしてやり直す) を主のスレッドで解く
                let r = if primal('g') {
                    self.rens_old(_x)
                } else {
                    let keep_par = self.parallel_submips;
                    self.parallel_submips = false;
                    let r = self.subfix_dive(None, "RENS");
                    self.parallel_submips = keep_par;
                    r
                };
                (self.submip_time_frac, self.submip_time_max, self.submip_node_mult) = keep;
                if self.params.verbose {
                    eprintln!("MIP:   PRIMAL h: HiGHS-style RENS ({}): found {r} ({:.2}s)", if primal('g') { "LP-integral columns fixed" } else { "dive to the target fixing rate" }, self.start.elapsed().as_secs_f64());
                }
                return r;
            }
            let keep = (self.submip_time_frac, self.submip_time_max, self.submip_node_mult);
            self.submip_time_frac = tunable!("ENOMOTO_T_MIP_NOINC_SUBMIP_FRAC", 0.4, f64);
            self.submip_time_max = tunable!("ENOMOTO_T_MIP_NOINC_SUBMIP_MAX", 20.0, f64);
            // `ENOMOTO_T_MIP_NOINC_RENS_NODES_MULT`: このサブ MIP のノード上限 (500) の倍率。時間の上限 (残りの 4 割・最大 20 秒)
            // の方で抑える
            self.submip_node_mult *= tunable!("ENOMOTO_T_MIP_NOINC_RENS_NODES_MULT", 1.0, f64);
            // HiGHS の RENS と同じく、解が見つからなければ達した固定率の半分を目標にしてやり直す
            // (`ENOMOTO_T_MIP_NOINC_RENS_TRIES` 回まで。固定率が 0.1 未満になるか時間切れでやめる)。
            // やり直しのサブ MIP には残り時間の `ENOMOTO_T_MIP_NOINC_SUBMIP_FRAC2` (既定 0.25) を与える。
            // 既定は 1 回 (やり直さない): 30n20b8 では固定率 0.8 -> 0.4 -> 0.2 とサブ MIP が大きくなるほど進まず
            // (1601 列で 275 ノード、4817 列で 31 ノード、6417 列で 0 ノード、どれも時間切れ)、時間を使うだけだった
            let mut target = tunable!("ENOMOTO_T_MIP_NOINC_RENS_RATE", 0.8, f64);
            let mut tries = tunable!("ENOMOTO_T_MIP_NOINC_RENS_TRIES", 1usize, usize).max(1);
            // `ENOMOTO_MIP_SUBA_RATE` の `z` ([`suba_rate`]): 目標を固定率の記録から決める (初期 0.6)
            if suba_rate('z') && !nested {
                target = self.target_fix_rate();
            }
            if rens_highs {
                target = tunable!("ENOMOTO_T_MIP_RENS_HIGHS_RATE", 0.6, f64);
                tries = tunable!("ENOMOTO_T_MIP_RENS_HIGHS_TRIES", 4usize, usize).max(1);
            }
            if nested {
                // サブ MIP の中の RENS ([`Self::nested_rens_ok`]): HiGHS と同じく固定率 0.6 から始め、失敗したら半分にして
                // やり直す。サブ MIP は小さく、失敗はたいてい 0-1 ノードで実行不能と分かって安いので、やり直しを多く
                // (`ENOMOTO_T_MIP_SUBMIP_RENS_TRIES`、既定 4)、1 回を安くする: ノード上限 50 (500 の 0.1 倍)、時間は残りの 15%
                // (最大 3 秒)。30n20b8 では、ノード上限 200・残りの 4 割だと深さ 1 の 1 回が 2.6-4.4 秒かかり (中の深さ 2 の
                // やり直しも上限近くまで粘る)、外側の 20 秒を 3 回で使い切った。HiGHS の深さ 1 のやり直しは大半が 0-1 ノードで
                // 実行不能と分かり 0.05-0.4 秒で終わる
                target = tunable!("ENOMOTO_T_MIP_SUBMIP_RENS_RATE", 0.6, f64);
                tries = tunable!("ENOMOTO_T_MIP_SUBMIP_RENS_TRIES", 4usize, usize).max(1);
                self.submip_node_mult *= tunable!("ENOMOTO_T_MIP_SUBMIP_RENS_NODES_MULT", 0.1, f64);
                self.submip_time_frac = tunable!("ENOMOTO_T_MIP_SUBMIP_RENS_TIME_FRAC", 0.15, f64);
                self.submip_time_max = tunable!("ENOMOTO_T_MIP_SUBMIP_RENS_TIME_MAX", 3.0, f64);
                if self.nest_cut_ok() && self.nest_on('n') {
                    self.submip_node_mult = keep.2;
                    self.submip_time_frac = 1.0;
                    self.submip_time_max = f64::INFINITY;
                }
            }
            // 試作 `ENOMOTO_MIP_TREERENS` ([`super::solver::treerens_on`]): 2 回目以降の目標を 1 回目の結果から二分で決め ([`Self::trens_update`])、
            // 範囲を木の中の RENS に引き継ぐ。やり直しは 2 回まで (`ENOMOTO_T_MIP_NOINC_RENS_TRIES` を付ければその回数)
            let trens = super::solver::treerens_on() && !nested && !rens_highs;
            if trens {
                target = self.trens.rate;
                if env_str!("ENOMOTO_T_MIP_NOINC_RENS_TRIES").is_none() {
                    tries = 2;
                }
            }
            let mut found = false;
            for t in 0..tries {
                if nested && !self.nest_led_ok() {
                    break;
                }
                let led_t0 = crate::ticks::total();
                if t > 0 && !nested {
                    self.submip_time_frac = tunable!("ENOMOTO_T_MIP_NOINC_SUBMIP_FRAC2", 0.25, f64);
                }
                let z_par = trens.then(|| p.objective(&self.lp.col_values()));
                let (ok, fr) = self.rens_dive_with(Some(target));
                if nested {
                    self.nest_led_note(led_t0, ok);
                }
                let outcome = z_par.map(|z| self.trens_update(ok, fr, z, false));
                if self.params.verbose || (nested && env_str!("ENOMOTO_MIP_DEBUG_NOINC").is_some()) {
                    let depth = SUBMIP_DEPTH.with(|d| d.get());
                    eprintln!("MIP:   no-incumbent RENS (sub-MIP depth {depth}) try {}: target {target:.2}, fixing rate {fr:.2}, found {ok} ({:.2}s){}", t + 1, self.start.elapsed().as_secs_f64(), outcome.map_or(String::new(), |o| format!(" TREERENS {o}, range {:.3}..{:.3}, next {:.3}", self.trens.lo, self.trens.hi, self.trens.rate)));
                }
                if ok || (self.incumbent.is_some() && !rens_highs && !nest_i) {
                    found = ok;
                    break;
                }
                target = if trens { self.trens.rate } else { 0.5 * if fr > 0.0 { fr } else { target } };
                if t + 1 < tries {
                    crate::mip::dyncount_pre::gate(crate::mip::dyncount_pre::K::NOINC_RENS_LOW, target, 0.1);
                }
                if target < crate::noconst_pre::or(crate::noconst_pre::Np::NrLow, 0.0, 0.1) || self.time_up() {
                    break;
                }
            }
            (self.submip_time_frac, self.submip_time_max, self.submip_node_mult) = keep;
            return found;
        }
        if nested {
            return false;
        }
        // `ENOMOTO_MIP_SUBFIX` の `r` (試作、[`super::heur_subfix`]): 外側の根の RENS を HiGHS の形のダイブ (目標の固定率で止め、
        // 根で実行不能なら目標を半分にして深さの半分まで戻ってやり直す) にする。やり直しに結果が要るので、サブ MIP は主のスレッドで解く
        // `q`: 暫定解があるときだけ (暫定解がなければ下の既定の RENS)。試作 `ENOMOTO_MIP_INCUMB` の `r` ([`super::solver::incumb_on`]) なら参照解だけのときも
        if super::heur_subfix::on('r') && self.nodes <= 1 && !self.params.submip && (!super::heur_subfix::on('q') || self.incumbent.is_some() || (super::solver::incumb_on('r') && self.ref_sol.is_some())) {
            self.subfix_note_root_x(_x);
            let keep = self.parallel_submips;
            // `p`: 1 回目は並列のサブ MIP のまま出す (やり直しは受け取りの後に主で、[`Self::subfix_par_retry`])
            self.parallel_submips = keep && super::heur_subfix::on('p');
            self.rens_node_limited = false;
            let r = self.subfix_dive(None, "RENS");
            self.parallel_submips = keep;
            // `f`: ダイブが解を出さなければ既定の RENS も 1 回 (並列の根なら並列のサブ MIP)
            if !r && super::heur_subfix::on('f') && !self.time_up() {
                if self.params.verbose {
                    eprintln!("MIP:   SUBFIX RENS found nothing; running the default RENS as well");
                }
                return self.rens_old(_x);
            }
            // 試作 `ENOMOTO_MIP_HEUR4` の `r` (群 4 の解探し、analysis/vsscip_slow_20261118/heur4/、既定では使わない): ダイブが解を出しても
            // 暫定解と根の LP の値に差が残るなら、既定の RENS (LP で整数値の列を全部固定、SCIP の RENS と同じ近傍) も 1 回回す。
            // neos-1171448 の遅い回は、ダイブのサブ MIP が打ち切りで止まって -308 (下界 -309) のまま木に入り、木で 1 段を詰めるのに数百秒かかる。
            // ダイブの道は `rens_node_limited` を立てないので、`RENS (more nodes)` のやり直しも走らない
            if r && heur4_on('r') && !self.time_up() {
                let lpz = self.lp.objective() + self.p.offset;
                if let Some((z, _)) = self.incumbent.as_ref() {
                    let gap = (z - lpz) / z.abs().max(1.0);
                    if gap > tunable!("ENOMOTO_T_MIP_HEUR4_RENS_GAP", 1e-6, f64) {
                        if self.params.verbose {
                            eprintln!("MIP:   HEUR4 r: SUBFIX RENS found a solution with gap {gap:.2e}; running the default RENS as well");
                        }
                        let no_outcome = heur4_on('o');
                HEUR4_NO_OUTCOME.with(|c| c.set(no_outcome));
                let r2 = self.rens_old(_x);
                HEUR4_NO_OUTCOME.with(|c| c.set(false));
                return r2 || r;
                    }
                }
            }
            // 試作 `ENOMOTO_MIP_RENS_BIGGAP=g` (P2-HEUR、analysis/heurgap2_20261119/、既定では使わない): ダイブが解を出しても、
            // 暫定解と根の LP の値の間隙 (z − LP) / max(|z|, 1) が g を超えるなら、既定の RENS (LP で整数値の列を全部固定) も 1 回回す。
            // trento1 では、ダイブの打ち切られたサブ MIP が下界の約 1000 倍の解 (間隙 0.999) を出して受け入れられ、
            // 既定の RENS (0.1.9 では 6.59e7 を出した) が回らずに木へ入っていた。間隙がこれほど大きい解は、
            // 近傍を変えたサブ MIP 1 回の手間に見合う (多くの問題ではダイブの解の間隙は小さく、この分岐に入らない)
            if r && !self.time_up() {
                if let Some(g) = env_str!("ENOMOTO_MIP_RENS_BIGGAP").and_then(|v| v.parse::<f64>().ok()) {
                    let lpz = self.lp.objective() + self.p.offset;
                    if let Some((z, _)) = self.incumbent.as_ref() {
                        let gap = (z - lpz) / z.abs().max(1.0);
                        if self.params.verbose {
                            eprintln!("MIP:   RENS_BIGGAP: SUBFIX RENS found a solution with gap {gap:.3e} (threshold {g})");
                        }
                        if gap > g {
                            self.rens_biggap_done = true;
                            return self.rens_old(_x) || r;
                        }
                    }
                }
            }
            return r;
        }
        // `ENOMOTO_MIP_SUBA_RATE` の `n` ([`suba_rate`]): 外側の根の RENS の固定を目標の固定率で止める
        if suba_rate('n') && self.nodes <= 1 && !self.force_fix_cap {
            self.force_fix_cap = true;
            let r = self.rens_old(_x);
            self.force_fix_cap = false;
            return r;
        }
        self.rens_old(_x)
    }

    /// ダイビング式の RENS ([`Self::rens`] の説明を参照。固定率を成功・失敗から調整する)。暫定解がない間の木の中でも使う。
    pub(super) fn rens_dive(&mut self) -> bool {
        self.hs_run("rens_dive", |s| s.rens_dive_hs())
    }

    fn rens_dive_hs(&mut self) -> bool {
        self.rens_dive_with(None).0
    }

    /// [`Self::rens_dive`] で、目標の固定率を `target` に固定するもの (`None` なら成功・失敗から決める)。
    /// 戻り値は (解を受け入れたか, 達した固定率)。
    fn rens_dive_with(&mut self, target_fixed: Option<f64>) -> (bool, f64) {
        self.dive_neighbourhood(target_fixed, None)
    }

    /// 試作 `ENOMOTO_MIP_TREERENS` ([`super::solver::treerens_on`]): 暫定解のない RENS の 1 回の結果から、固定率の二分の範囲 (`trens`) を動かす。
    /// `z_par` は固定する前の LP の値 (元の目的の空間)。次の目標は範囲の中点。返すのは結果の名前 (ログ用)。
    /// - 解が出た: 範囲はそのまま。固定率 0.1 未満でダイブが止まった (サブ MIP を解いていない): 何もしない。
    /// - 実行不能 (固定しすぎ): 上の端を今の固定率にして下げる。
    /// - 上限で止まって解なし: サブ MIP の下界が固定前の LP の値より ([`super::solver::better_obj`] の許容を越えて) 上がっていれば、固定で良い解が
    ///   消えている (固定しすぎ) ので下げる。上がっていなければ残りが大きすぎるので、下の端を今の固定率にして上げる
    ///   (csched008 の根: 0.8 は下界 174.05 > LP 171 で下げる側、0.6・0.5・0.4 は 171.00 で上げる側。analysis/csched008_20261212 の 5 節)。
    /// - `tree` (木の中) で、ノードの上限に届かずに手間で止まったときは、加えて次の回に要る手間を倍にする ([`super::solver::Solver::treerens_tick`])
    pub(super) fn trens_update(&mut self, ok: bool, fr: f64, z_par: f64, tree: bool) -> &'static str {
        if ok {
            self.trens.found += 1;
            return "found";
        }
        if fr < 0.1 {
            return "not run";
        }
        let infeasible = self.heur_close == 0.0;
        let b = self.last_submip_bound;
        let lower = infeasible || (b.is_finite() && super::solver::better_obj(z_par, b, b));
        if tree && !infeasible && !self.submip_full_nodes {
            self.trens.need *= 2.0;
        }
        if lower {
            self.trens.hi = fr.min(self.trens.hi).max(self.trens.lo);
        } else {
            self.trens.lo = fr.max(self.trens.lo).min(self.trens.hi);
        }
        self.trens.rate = 0.5 * (self.trens.lo + self.trens.hi);
        if infeasible {
            "infeasible"
        } else if lower {
            "limit, bound rose (lower)"
        } else {
            "limit, bound flat (raise)"
        }
    }

    /// 試作 `ENOMOTO_MIP_TREERENS` ([`super::solver::Solver::treerens_tick`]) から: 今のノードの LP 解からのダイビング式 RENS
    pub(super) fn dive_neighbourhood_pub(&mut self, target_fixed: Option<f64>) -> (bool, f64) {
        self.dive_neighbourhood(target_fixed, None)
    }

    /// `ENOMOTO_MIP_ROBUST_TSTALL` (試作、既定では使わない) の 1 回分 ([`super::solver::Solver::robust_tstall_tick`])。
    /// (計測のときの名前は `ENOMOTO_MIP_ROBUST_STALL` だったが、ほかの試作 ([`super::solver::robust_stall`]) と重なったので改名した)
    /// 暫定解があれば local branching → proximity → ALNS ([`Self::alns`]) を `turn` で順に 1 つ (呼ぶ側が時間の上限を延ばす)、
    /// なければ (再スタートの後で、前の暫定解を前処理した問題で実行不能として捨て、打ち切り値だけを持つとき) ダイビング式 RENS
    /// (目標の固定率 0.8) を今のノードの LP から。
    /// 戻り値は (解を受け入れたか, 使った近傍の名前)。
    /// (1 回目の試作は ALNS の代わりに今のノードの定義域からの RENS・被約費用固定を回したが、mzzv42z では打ち切り値の下で
    /// どれも 0 ノードで実行不能だった。analysis/fragility_20261105/mzzv42z.md)
    pub(super) fn robust_tstall_rescue(&mut self, x: &[f64], turn: usize) -> (bool, &'static str) {
        if self.incumbent.is_none() {
            return (self.dive_neighbourhood(Some(tunable!("ENOMOTO_T_MIP_ROBUST_TS_RENS_RATE", 0.8, f64)), None).0, "RENS 0.8");
        }
        // `ENOMOTO_MIP_ROBUST_TSTALL=alns`: 毎回 ALNS (2 回目の試作)。既定 (`1` など) は local branching → proximity → ALNS を順に回す
        // (3 回目の試作: ALNS の UCB は、5 秒の上限で時間切れになった local branching・proximity を報酬 0 として以後選ばず、
        // 一瞬で終わる DINS ばかり選んでいた)
        if env_str!("ENOMOTO_MIP_ROBUST_TSTALL").as_deref() == Some("alns") {
            return (self.alns(x), "ALNS");
        }
        match turn % 3 {
            0 => {
                self.heur_label = "tree robust local branching";
                (self.local_branching(), "local branching")
            }
            1 => {
                self.heur_label = "tree robust proximity";
                (self.proximity_search(), "proximity")
            }
            _ => (self.alns(x), "ALNS"),
        }
    }

    /// [`Self::rens_dive_with`] の本体。`inc` が暫定解なら RINS の形 (LP 解が整数値で暫定解と同じ値の列を目標の固定率まで段ごとに固定し、
    /// なくなったら丸めると暫定解の値になる分数の列を固定する。これを使うダイビング式の RINS の試作 `ENOMOTO_MIP_RINS_DIVE` は
    /// 2026-11-18 に削除したので、今の呼び出しはどれも `None`)。
    /// [`Self::dive_neighbourhood`] の前半: 今の定義域から段ごとに固定して潜り、固定した後の (下限, 上限, 固定率, 目標, 戻った回数, 止まった理由) を返す
    /// (定義域・LP は呼ぶ前に戻す)。サブ MIP は解かない。近傍を作れなければ `None`
    pub(super) fn dive_fix(&mut self, target_fixed: Option<f64>, inc: Option<&[f64]>) -> Option<(Vec<f64>, Vec<f64>, f64, f64, usize, &'static str)> {
        let p = self.p;
        if self.params.submip && !self.nested_rens_ok() && !self.submip_rens_cutoff() {
            return None;
        }
        let ints: Vec<usize> = (0..p.n).filter(|&j| p.is_int[j] && self.dom.lo[j] < self.dom.up[j]).collect();
        if ints.is_empty() {
            return None;
        }
        let target = target_fixed.unwrap_or_else(|| self.target_fix_rate());
        let saved = self.lp.save_state();
        let pos = self.dom.stack_len();
        let it_start = self.lp.total_iterations();
        let budget = 2 * self.avg_node_iters().max(1000) + 1000;
        let nint = ints.len() as f64;
        let rate = |s: &Self| ints.iter().filter(|&&j| s.dom.lo[j] == s.dom.up[j]).count() as f64 / nint;
        let mut backtracks = 0usize;
        // `ENOMOTO_MIP_RENS_RETRY` (試作、既定では使わない。値は戻った後にやり直す回数の上限、`1` などの 0 以外の数でない値は 4):
        // 段の LP が実行不能で直前の段に戻ったとき、そこで打ち切らず、LP を解き直し、列の順を混ぜ直し、段の幅 (残りの自由な列のうち
        // 1 段で固定する割合) を半分にしてやり直す。mzzv42z では 2 段目 (固定率 0.42) の LP が実行不能になると固定率 0.36 で打ち切り、
        // 6800 列が自由なサブ MIP が 0 ノードのまま 16 秒時間切れになっていた (固定率 0.80 まで進む回は 8〜10 秒で -20270〜-20490。
        // analysis/mzzv42z_20261023.md)
        let retry_max = env_str!("ENOMOTO_MIP_RENS_RETRY").map(|v| v.parse::<usize>().unwrap_or(4)).unwrap_or(0);
        let mut step = 0.1f64;
        // やり直す分だけ LP の反復の上限を足す
        let budget = budget * (1 + retry_max) as u64;
        // 段ごとの定義域の記録位置 (LP が実行不能になったら直前の段に戻る)
        let mut stage_pos: Vec<usize> = Vec::new();
        let mut order: Vec<usize> = ints.clone();
        for k in (1..order.len()).rev() {
            let r = (self.rand() * (k + 1) as f64) as usize;
            order.swap(k, r.min(k));
        }
        // `ENOMOTO_MIP_DIVE_LOCK_ORDER` (試作、既定では使わない): HiGHS の `setupIntCols` と同じく、上向き・下向きの lock の数の
        // 積 ((ε + 上) × (ε + 下)) の大きい順に固定する (同点は上の乱数の順)。beasleyC3 では HiGHS の RENS (固定率 0.516) の近傍の
        // 最適値が 756 なのに、乱数の順の ENOMOTO の RENS (固定率 0.53) は 767 だった (analysis/beasleyC3_r3_20261020.md)
        if env_str!("ENOMOTO_MIP_DIVE_LOCK_ORDER").is_some() {
            let score = |j: usize| {
                let (mut up, mut down) = (0usize, 0usize);
                for &(i, a) in &p.cols[j] {
                    if p.row_up[i].is_finite() {
                        if a > 0.0 { up += 1 } else { down += 1 }
                    }
                    if p.row_lo[i].is_finite() {
                        if a > 0.0 { down += 1 } else { up += 1 }
                    }
                }
                (1e-6 + up as f64) * (1e-6 + down as f64)
            };
            let sc: Vec<f64> = order.iter().map(|&j| score(j)).collect();
            let mut idx: Vec<usize> = (0..order.len()).collect();
            idx.sort_by(|&a, &b| sc[b].total_cmp(&sc[a]));
            order = idx.into_iter().map(|k| order[k]).collect();
        }
        // 止まった理由 (診断の印字用): target・backtracks・budget (LP の反復の上限か時間)・nocand (固定する列がない)・lpinf・lpfail
        let mut why = "";
        loop {
            if self.time_up() || self.lp.total_iterations() - it_start > budget {
                why = "budget";
                break;
            }
            let fr = rate(self);
            if fr >= target || backtracks >= 10 {
                why = if fr >= target { "target" } else { "backtracks" };
                break;
            }
            let x = self.lp.col_values();
            let stop_rate = (1.0 - (1.0 - fr) * (1.0 - step)).min(target);
            stage_pos.push(self.dom.stack_len());
            let mut branched = 0usize;
            let mut conflict = false;
            for &j in &order {
                if self.dom.lo[j] == self.dom.up[j] {
                    continue;
                }
                let v = x[j];
                if (v - v.round()).abs() > FEASTOL {
                    continue;
                }
                // RINS: 暫定解と同じ値のときだけ
                if inc.is_some_and(|inc| (inc[j] - v.round()).abs() > 0.5) {
                    continue;
                }
                branched += 1;
                let b0 = self.dom.stack_len();
                self.dom.tighten_lower(p, j, v.round());
                self.dom.tighten_upper(p, j, v.round());
                if !self.heur_propagate(b0, 'n') {
                    conflict = true;
                    break;
                }
                if branched % 16 == 0 && rate(self) >= stop_rate {
                    break;
                }
            }
            if branched == 0 {
                // 整数値の列がない: 分数の列を、目的値の悪くなる向き (費用 0 なら近い側) に丸めて固定する
                // (丸め幅の小さい列から、丸め幅の合計が 0.5 に達するまで)。RINS では丸めると暫定解の値になる列だけ
                let mut fr_cols: Vec<(f64, usize, f64)> = order
                    .iter()
                    .filter(|&&j| self.dom.lo[j] < self.dom.up[j])
                    .filter_map(|&j| {
                        let v = x[j];
                        let fv = match inc {
                            Some(inc) => {
                                if (v.round() - inc[j]).abs() > 0.5 {
                                    return None;
                                }
                                inc[j]
                            }
                            None => {
                                if p.cost[j] > 0.0 {
                                    v.ceil()
                                } else if p.cost[j] < 0.0 {
                                    v.floor()
                                } else {
                                    v.round()
                                }
                            }
                        };
                        let fv = fv.clamp(self.dom.lo[j], self.dom.up[j]);
                        Some(((fv - v).abs(), j, fv))
                    })
                    .collect();
                fr_cols.sort_by(|a, b| a.0.total_cmp(&b.0));
                let mut change = 0.0;
                for (d, j, fv) in fr_cols {
                    branched += 1;
                    let b0 = self.dom.stack_len();
                    self.dom.tighten_lower(p, j, fv);
                    self.dom.tighten_upper(p, j, fv);
                    if !self.heur_propagate(b0, 'n') {
                        conflict = true;
                        break;
                    }
                    if rate(self) >= target {
                        break;
                    }
                    change += d;
                    if change >= 0.5 {
                        break;
                    }
                }
            }
            if branched == 0 {
                why = "nocand";
                break;
            }
            let mut ok = !conflict;
            if ok {
                self.sync_lp();
                let it0 = self.lp.total_iterations();
                let lim = budget.saturating_sub(self.lp.total_iterations() - it_start).max(500);
                let st = self.lp.solve(&self.limits_k(lim, 2));
                self.heur_iters += self.lp.total_iterations() - it0;
                ok = st == LpStatus::Optimal;
                if self.params.verbose && self.nodes <= 1 && !ok {
                    eprintln!("MIP:   neighbourhood dive: LP {:?} at fixing rate {:.2} ({} iterations, limit {lim})", st, rate(self), self.lp.total_iterations() - it0);
                }
            }
            if !ok {
                // 直前の段に戻る (この段の固定を捨てる)。戻った後は固定率をそこまでで打ち切る
                backtracks += 1;
                let sp = stage_pos.pop().unwrap();
                self.dom.backtrack_to(p, sp);
                self.sync_lp();
                if backtracks > retry_max || self.time_up() {
                    why = "lpinf";
                    break;
                }
                // `ENOMOTO_MIP_RENS_RETRY`: 戻った段の LP を解き直し、順を混ぜ直して幅を半分にしてやり直す
                let it0 = self.lp.total_iterations();
                let lim = budget.saturating_sub(self.lp.total_iterations() - it_start).max(500);
                let st = self.lp.solve(&self.limits_k(lim, 2));
                self.heur_iters += self.lp.total_iterations() - it0;
                if st != LpStatus::Optimal {
                    why = "lpfail";
                    break;
                }
                step *= 0.5;
                for k in (1..order.len()).rev() {
                    let r = (self.rand() * (k + 1) as f64) as usize;
                    order.swap(k, r.min(k));
                }
            }
        }
        let fr = rate(self);
        let (lo, up) = (self.dom.lo.clone(), self.dom.up.clone());
        self.dom.backtrack_to(p, pos);
        self.sync_lp();
        self.lp.restore_state(&saved);
        Some((lo, up, fr, target, backtracks, why))
    }

    fn dive_neighbourhood(&mut self, target_fixed: Option<f64>, inc: Option<&[f64]>) -> (bool, f64) {
        let p = self.p;
        let Some((lo, up, fr, target, backtracks, _)) = self.dive_fix(target_fixed, inc) else {
            return (false, 0.0);
        };
        if self.params.verbose && self.nodes <= 1 {
            eprintln!("MIP:   {}: fixing rate {fr:.2} (target {target:.2}, {backtracks} backtracks)", if inc.is_some() { "RINS (dive)" } else { "RENS" });
        }
        if fr < 0.1 {
            self.heur_close = 0.0;
            return (false, fr);
        }
        let mut sub = p.clone();
        sub.col_lo = lo;
        sub.col_up = up;
        // `ENOMOTO_MIP_SUBMIP_CUTS`: 根 (サブ MIP の中の根も含む) の LP にある切除平面をサブ MIP の行に加える。HiGHS の RENS は
        // カットを含む LP (`heurlp.getLp()`) からサブ MIP を作る (30n20b8 の根の RENS は 488 行 + カット 127 本)。
        // 根の LP の行 (元の行の後ろ) はどれも大域的に成り立つカットなので、木の中 (局所的な行がありうる) では加えない
        if self.nodes <= 1 && (env_str!("ENOMOTO_MIP_SUBMIP_CUTS").is_some() || self.fc_submip) {
            let added = self.append_lp_cuts(&mut sub);
            if self.params.verbose {
                eprintln!("MIP:   RENS: {added} cuts added to the sub-MIP");
            }
        }
        // 試作 `ENOMOTO_MIP_PRIMAL` の `r` (C2): 外側の根の RENS を並列のサブ MIP で出すとき、固定率を受け取りに渡す (根で実行不能なら
        // 受け取りの後に主のスレッドで固定率を半分にしてやり直す。[`super::solver::Solver::subfix_par_retry`])
        if primal('r') && inc.is_none() && self.nodes <= 1 && !self.params.submip && self.parallel_submips {
            self.submip_fix_rate = Some(fr);
        }
        let r = self.solve_submip_problem(sub, 500, None);
        // 近さの指標 ([`Solver::heur_close`]): 固定率。サブ MIP が実行不能なら 0、制限で止まったら半分
        self.heur_close = match r {
            Some((super::solver::MipStatus::Infeasible, false)) => 0.0,
            Some((_, false)) => 0.5 * fr,
            _ => fr,
        };
        match r {
            Some((_, true)) => {
                self.rens_succ.0 += fr;
                self.rens_succ.1 += 1;
                (true, fr)
            }
            Some((super::solver::MipStatus::Infeasible, false)) => {
                self.rens_infeas.0 += fr;
                self.rens_infeas.1 += 1;
                (false, fr)
            }
            _ => (false, fr),
        }
    }

    /// LP の元の行の後ろにある行 (切除平面) を `sub` に加える。加えた本数を返す。
    fn append_lp_cuts(&self, sub: &mut MipProblem) -> usize {
        let m0 = self.p.m;
        let mr = self.lp.num_rows();
        let mut added = 0;
        for i in m0..mr {
            // 試作 `ENOMOTO_MIP_ROWSYMH` の `g`: 支配のカットは写さない ([`Self::lp_tight_cut_rows`] と同じ)
            if self.is_dom_row(i) {
                continue;
            }
            let (l, u) = self.lp.row_bounds(i);
            let row: Vec<(usize, f64)> = self.lp.row(i).into_iter().collect();
            if row.is_empty() || (l == f64::NEG_INFINITY && u == f64::INFINITY) {
                continue;
            }
            let r = sub.m;
            for &(j, a) in &row {
                sub.cols[j].push((r, a));
            }
            sub.nnz += row.len();
            sub.rows.push(row);
            sub.row_lo.push(l);
            sub.row_up.push(u);
            sub.m += 1;
            added += 1;
        }
        added
    }

    /// `ENOMOTO_MIP_POLL_SUBMIPS`: 暫定解のない根の Feasibility Pump・ダイビングの途中で、別スレッドのサブ MIP のうち
    /// 終わったものの結果を受け取り、暫定解ができたら真 (呼び出し側は打ち切る)。
    pub(super) fn poll_found_solution(&mut self) -> bool {
        // 試作 `ENOMOTO_MIP_RHEUR` の `e` ([`super::solver::rheur`]): 先に出した locks などのサブ MIP の解を Pump・ダイビングの途中で受け取る
        if self.pending_submips.is_empty() || self.incumbent.is_some() || (env_str!("ENOMOTO_MIP_POLL_SUBMIPS").is_none() && !(super::solver::rheur('e') && !self.params.submip)) {
            return false;
        }
        self.poll_submips();
        self.incumbent.is_some()
    }

    /// サブ MIP の近傍の目標の固定率 (HiGHS の `determineTargetFixingRate`): 初期 0.6。サブ MIP が実行不能だった
    /// 固定率の平均の 0.9 倍を上の端に、解が見つかった固定率の平均の 0.9〜1.1 倍を含むように範囲を広げ、その中から乱数で選ぶ。
    pub(super) fn target_fix_rate(&mut self) -> f64 {
        let r0 = tunable!("ENOMOTO_T_MIP_RENS_RATE", 0.6, f64);
        let (mut low, mut high) = (r0, r0);
        if self.rens_infeas.1 > 0 {
            high = 0.9 * self.rens_infeas.0 / self.rens_infeas.1 as f64;
            low = low.min(high);
        }
        if self.rens_succ.1 > 0 {
            let r = self.rens_succ.0 / self.rens_succ.1 as f64;
            low = low.min(0.9 * r);
            high = high.max(1.1 * r);
        }
        (low + (high - low) * self.rand()).clamp(0.05, 0.95)
    }

    /// 固定率 `fr` のサブ MIP の結果を固定率の記録に入れる (実行不能なら失敗の記録、暫定解が良くなれば成功の記録)。
    pub(super) fn note_fix_rate(&mut self, fr: f64, infeasible: bool, improved: bool) {
        // `ENOMOTO_MIP_SUBFIX` (試作): 外側の求解の全スレッドで共通の記録にも入れる ([`super::heur_subfix`])
        if super::heur_subfix::any() && !self.params.submip {
            super::heur_subfix::note(fr, infeasible, improved);
        }
        if improved {
            self.rens_succ.0 += fr;
            self.rens_succ.1 += 1;
        } else if infeasible {
            self.rens_infeas.0 += fr;
            self.rens_infeas.1 += 1;
        }
    }

    /// RENS・RINS の固定を、固定率の目標 ([`Self::target_fix_rate`]) で止めるか (`ENOMOTO_MIP_SUBA_RATE` の `n` が一時的に立てる。
    /// いつも止める試作 `ENOMOTO_MIP_FIX_CAP` は 2026-11-18 に削除)。
    /// HiGHS の RENS・RINS は LP 解 (と暫定解) に合う整数列を、目標の固定率に達するまでしか固定しない。全部固定すると
    /// 近傍が狭すぎ、drayage-25-23 では 11090 列中 229 列しか残らずサブ MIP が 0 ノードで実行不能になる。
    pub(super) fn fix_cap_on(&self) -> bool {
        self.force_fix_cap
    }

    /// 固定 (列, 下限, 上限) を順に今の定義域に積み、1 つずつ伝播する ([`Self::propagated_fixings`] と同じ。矛盾する固定は
    /// 飛ばす)。ただし、`target` が 1 未満なら、今の定義域で自由な整数列のうち固定された割合が `target` に達したところで
    /// 止める (範囲を狭めるだけの固定 (下限 < 上限) は数えない)。戻り値は (下限, 上限, 達した固定率)。定義域は戻す。
    pub(super) fn capped_fixings(&mut self, fixes: &[(usize, f64, f64)], target: f64) -> (Vec<f64>, Vec<f64>, f64) {
        let p = self.p;
        let pos = self.dom.stack_len();
        let ints: Vec<usize> = (0..p.n).filter(|&j| p.is_int[j] && self.dom.lo[j] < self.dom.up[j]).collect();
        let nint = ints.len().max(1) as f64;
        let rate = |s: &Self| ints.iter().filter(|&&j| s.dom.lo[j] == s.dom.up[j]).count() as f64 / nint;
        let work0 = self.dom.debug_work();
        let work_cap = 20 * p.rows.iter().map(|r| r.len() as u64).sum::<u64>() + 1_000_000;
        // 固定率は (固定の数 / 64) ごとに数え直す (毎回数えると整数列の数 × 固定の数かかる)
        let every = (fixes.len() / 64).max(1);
        let mut fr = 0.0;
        for (k, &(j, l, u)) in fixes.iter().enumerate() {
            if k % 64 == 0 && (self.time_up() || self.dom.debug_work() - work0 > work_cap) {
                break;
            }
            if k % every == 0 && target < 1.0 {
                fr = rate(self);
                if fr >= target {
                    break;
                }
            }
            if self.dom.lo[j] >= l && self.dom.up[j] <= u {
                continue;
            }
            let before = self.dom.stack_len();
            self.dom.tighten_lower(p, j, l);
            self.dom.tighten_upper(p, j, u);
            if !self.heur_propagate(before, 'n') {
                self.dom.backtrack_to(p, before);
            }
        }
        crate::mip::dyncount_pre::cap(crate::mip::dyncount_pre::K::WC_CAPFIX, (self.dom.debug_work() - work0) as f64, work_cap as f64);
        fr = rate(self);
        let (lo, up) = (self.dom.lo.clone(), self.dom.up.clone());
        self.dom.backtrack_to(p, pos);
        (lo, up, fr)
    }

    /// 並べ替え: 乱数で混ぜてから、値が 0 でない固定を先に (1 への固定の方が伝播で多くの列を決める)。
    pub(super) fn shuffle_fixes(&mut self, fixes: &mut [(usize, f64, f64)]) {
        for k in (1..fixes.len()).rev() {
            let r = ((self.rand() * (k + 1) as f64) as usize).min(k);
            fixes.swap(k, r);
        }
        fixes.sort_by_key(|&(_, v, _)| (v == 0.0) as u8);
    }

    /// 旧来の RENS (LP 解で整数値の列を全部固定する。既定)。
    /// [`Self::rens_old`] を solver.rs から呼ぶ口 (試作 `ENOMOTO_MIP_RENS_BIGGAP` の 4 スレッドの道)
    pub(super) fn rens_old_pub(&mut self, x: &[f64]) -> bool {
        self.rens_old(x)
    }

    fn rens_old(&mut self, x: &[f64]) -> bool {
        let p = self.p;
        let mut lo = self.dom.lo.clone();
        let mut up = self.dom.up.clone();
        // 試作 `ENOMOTO_MIP_RENSCONT` の `g` ([`super::solver::renscont`]): 前処理で消えた整数列を固定に数えない
        let lost = if super::solver::renscont('g') && !self.params.submip { 0 } else { p.lost_int };
        let (mut nint, mut nfix) = (lost, lost);
        for j in 0..p.n {
            if !p.is_int[j] {
                continue;
            }
            nint += 1;
            let v = x[j];
            if (v - v.round()).abs() <= FEASTOL {
                lo[j] = v.round();
                up[j] = v.round();
                nfix += 1;
            } else {
                lo[j] = lo[j].max(v.floor());
                up[j] = up[j].min(v.ceil());
            }
        }
        crate::mip::dyncount_pre::gate(crate::mip::dyncount_pre::K::RENS_OLD_FILL, nfix as f64, 0.5 * nint as f64);
        if self.params.verbose && !self.params.submip && self.nodes <= 1 {
            eprintln!("MIP:   RENS gate: {} of {} integer columns integral in the LP, {} more removed by the presolve (counted {lost})", nfix - lost, nint - lost, p.lost_int);
        }
        self.rens_launch = (self.incumbent.as_ref().map(|(z, _)| *z), Some(Instant::now()));
        if nint == 0 || (!crate::noconst_pre::np(crate::noconst_pre::Np::RensF) && (nfix as f64) < 0.5 * nint as f64) {
            return false;
        }
        // `ENOMOTO_MIP_RENS_PROP`: HiGHS の RENS と同じく、固定を 1 つずつ伝播しながら積み、矛盾する固定は飛ばす
        // (全部まとめて固定すると、30n20b8・neos-1456979 ではサブ MIP が 0 ノードで実行不能になる)。
        // 分数の列の切り上げ・切り下げの範囲を先に、整数値の固定は LP 値の整数に近い順 (どれも同じ) に積む
        if env_str!("ENOMOTO_MIP_RENS_PROP").is_some() {
            let mut fixes: Vec<(usize, f64, f64)> = Vec::new();
            for j in 0..p.n {
                if p.is_int[j] && lo[j] < up[j] {
                    fixes.push((j, lo[j], up[j]));
                }
            }
            for j in 0..p.n {
                if p.is_int[j] && lo[j] == up[j] && self.dom.lo[j] < self.dom.up[j] {
                    fixes.push((j, lo[j], up[j]));
                }
            }
            let (lo2, up2, applied) = self.propagated_fixings(&fixes);
            if self.params.verbose {
                eprintln!("MIP:   RENS (propagated): {applied} of {} fixings applied", fixes.len());
            }
            return self.solve_submip(lo2, up2, 500);
        }
        if self.fix_cap_on() {
            // 分数の列の切り上げ・切り下げの範囲を先に、整数値の列の固定は乱数の順 (0 でない値を先) に、目標の固定率まで積む
            let target = self.target_fix_rate();
            let mut fixes: Vec<(usize, f64, f64)> = (0..p.n).filter(|&j| p.is_int[j] && lo[j] < up[j] && (lo[j] > self.dom.lo[j] || up[j] < self.dom.up[j])).map(|j| (j, lo[j], up[j])).collect();
            let mut fx: Vec<(usize, f64, f64)> = (0..p.n).filter(|&j| p.is_int[j] && lo[j] == up[j] && self.dom.lo[j] < self.dom.up[j]).map(|j| (j, lo[j], up[j])).collect();
            self.shuffle_fixes(&mut fx);
            fixes.extend(fx);
            let (lo2, up2, fr) = self.capped_fixings(&fixes, target);
            if self.params.verbose && self.nodes <= 1 {
                eprintln!("MIP:   RENS (capped): fixing rate {fr:.2} (target {target:.2}, LP-integral {:.2})", nfix as f64 / nint as f64);
            }
            let mut sub = p.clone();
            sub.col_lo = lo2;
            sub.col_up = up2;
            self.submip_is_rens = true;
            self.submip_fix_rate = Some(fr);
            let r = self.solve_submip_problem(sub, 500, None);
            self.submip_is_rens = false;
            self.rens_node_limited = matches!(r, Some((super::solver::MipStatus::NodeLimit, _))) && (!super::solver::rens_more_nodes_real() || self.submip_full_nodes);
            self.log_rens_retry_skip(&r);
            return r.is_some_and(|r| r.1);
        }
        let mut sub = p.clone();
        sub.col_lo = lo;
        sub.col_up = up;
        self.submip_is_rens = true;
        let r = self.solve_submip_problem(sub, 500, None);
        self.submip_is_rens = false;
        // `ENOMOTO_MIP_RENS_MORE_NODES_REAL`: 停滞・成果連動の打ち切りで止まったサブ MIP はやり直さない ([`super::solver::rens_more_nodes_real`])
        self.rens_node_limited = matches!(r, Some((super::solver::MipStatus::NodeLimit, _))) && (!super::solver::rens_more_nodes_real() || self.submip_full_nodes);
        self.log_rens_retry_skip(&r);
        r.is_some_and(|r| r.1)
    }

    /// RINS: 暫定解と LP 解で値が一致する整数列を固定したサブ MIP を解く。固定は伝播しながら積み、矛盾するものは飛ばす。
    pub(super) fn rins(&mut self, x: &[f64]) -> bool {
        self.hs_run("rins", |s| s.rins_hs(x))
    }

    fn rins_hs(&mut self, x: &[f64]) -> bool {
        // `ENOMOTO_MIP_RINS_FJ_BOOST` (試作、既定では使わない): 根で暫定解が Feasibility Jump のものだけのとき、RINS のサブ MIP の
        // 時間の上限を残りの `ENOMOTO_T_MIP_RINS_FJ_BOOST_FRAC` (0.25)、最大 `ENOMOTO_T_MIP_RINS_FJ_BOOST_MAX` (15 秒) にする
        // (既定は 0.07・6 秒)。physiciansched6-2 (P3 + `ENOMOTO_MIP_INC_LP_CAP`) では FJ の解 50926 / 51429 からの RINS
        // (自由な列 約 3000) が 2〜3 秒で根も終わらずに止まる回と、1 ノードで 49624 を出す回があった
        if env_str!("ENOMOTO_MIP_RINS_FJ_BOOST").is_some() && self.inc_only_fj && !self.params.submip && self.nodes <= 1 {
            let keep = (self.submip_time_frac, self.submip_time_max);
            self.submip_time_frac = tunable!("ENOMOTO_T_MIP_RINS_FJ_BOOST_FRAC", 0.25, f64);
            self.submip_time_max = tunable!("ENOMOTO_T_MIP_RINS_FJ_BOOST_MAX", 15.0, f64);
            if self.params.verbose {
                eprintln!("MIP:   RINS: incumbent only from feasibility jump, sub-MIP time fraction {:.2}, max {:.1}s", self.submip_time_frac, self.submip_time_max);
            }
            let r = self.rins_inner(x);
            (self.submip_time_frac, self.submip_time_max) = keep;
            return r;
        }
        // `ENOMOTO_MIP_S1_RINSWIDE=k` (試作、既定では使わない。analysis/highs_slow_20261106/S1.md): 根の RINS が解を出さずに短く
        // (`ENOMOTO_T_MIP_S1_RINSWIDE_SECS` 秒 (既定 1.0) 未満で) 終わったら、近傍に良い解がないと見て、一致する列の固定を
        // 乱数で `ENOMOTO_T_MIP_S1_RINSWIDE_DROP` (既定 0.25) ずつ多く外して (固定を減らして近傍を広げて) 最大 k 回やり直す。
        // physiciansched6-2 では RENS の 49424 と根の LP の一致する列 (固定率 0.88) の RINS が 0.2 秒で「実行不能」(近傍に良い解なし) で、
        // 最適解 49324 は 30 秒後に木の RINS (固定率約 0.65、自由列 約 1500) が見つける
        let t0 = Instant::now();
        let r = self.rins_inner(x);
        let wide = rins_wide();
        if r || wide == 0 || self.params.submip || self.nodes > 1 {
            return r;
        }
        let secs = tunable!("ENOMOTO_T_MIP_S1_RINSWIDE_SECS", 1.0, f64);
        let step = tunable!("ENOMOTO_T_MIP_S1_RINSWIDE_DROP", 0.25, f64);
        let mut dt = t0.elapsed().as_secs_f64();
        for k in 1..=wide {
            if dt >= secs || self.time_up() {
                break;
            }
            let drop = (step * k as f64).min(0.9);
            RINS_DROP.with(|c| c.set(drop));
            let t1 = Instant::now();
            let ok = self.rins_inner(x);
            RINS_DROP.with(|c| c.set(0.0));
            dt = t1.elapsed().as_secs_f64();
            if self.params.verbose {
                eprintln!("MIP:   RINS wide {k}: dropped {drop:.2} of the agreeing fixes, found {ok} ({dt:.2}s)");
            }
            if ok {
                return true;
            }
        }
        false
    }

    fn rins_inner(&mut self, x: &[f64]) -> bool {
        let p = self.p;
        if self.params.submip {
            return false;
        }
        // `ENOMOTO_MIP_SUBFIX` の `i` (外側の根)・`t` (木の中) (試作、[`super::heur_subfix`]): HiGHS の形のダイブで固定する
        if !self.params.submip && ((self.nodes <= 1 && super::heur_subfix::on('i')) || (self.nodes > 1 && super::heur_subfix::on('t'))) {
            let inc = match (self.incumbent.as_ref(), self.ref_sol.as_ref()) {
                (Some((_, inc)), _) => inc.clone(),
                (None, Some(r)) => r.clone(),
                (None, None) => return false,
            };
            if self.nodes <= 1 {
                self.subfix_note_root_x(x);
                let keep = self.parallel_submips;
                self.parallel_submips = false;
                let r = self.subfix_dive(Some(&inc), "RINS");
                self.parallel_submips = keep;
                return r;
            }
            return self.subfix_dive(Some(&inc), "tree RINS");
        }
        // 暫定解がなければ参照解 (`ENOMOTO_MIP_RESTART_REF`、再スタート前の暫定解) を相手にする。参照解は今の境界の外にある列が
        // あるが、下の固定は境界の中にある値だけを使い、サブ MIP は打ち切り値 (前の暫定解より良いこと) を引き継ぐ
        // 試作 `ENOMOTO_MIP_INFRINS`: どちらもなければ、FP の実行不能な丸めの点 (`infeas_ref`) を相手にする (固定は境界の中の値だけ)
        let inc = match (self.incumbent.as_ref(), self.ref_sol.as_ref()) {
            (Some((_, inc)), _) => inc.clone(),
            (None, Some(r)) => r.clone(),
            (None, None) => match self.infeas_ref.as_ref().filter(|_| infrins_on()) {
                Some(r) => r.clone(),
                None => return false,
            },
        };
        let mut fixes: Vec<(usize, f64, f64)> = Vec::new();
        let mut nint = 0usize;
        for j in 0..p.n {
            if !p.is_int[j] {
                continue;
            }
            nint += 1;
            if (x[j] - inc[j]).abs() <= FEASTOL && inc[j] >= self.dom.lo[j] && inc[j] <= self.dom.up[j] {
                fixes.push((j, inc[j], inc[j]));
            }
        }
        // `ENOMOTO_MIP_S1_RINSWIDE` のやり直し: 一致する列の固定を乱数で外す
        let drop = RINS_DROP.with(|c| c.get());
        if drop > 0.0 {
            let mut kept = Vec::with_capacity(fixes.len());
            for f in fixes {
                if self.rand() >= drop {
                    kept.push(f);
                }
            }
            fixes = kept;
        }
        if nint == 0 {
            return false;
        }
        // 根では、一致が整数列の 5 割に届かなければ、LP 解と暫定解の差の小さい列から暫定解の値に
        // 固定して 5 割まで足し、伝播しながら積む (HiGHS の `heuristicNeighbourhood` の固定率の目標に倣う)。以前は何も
        // しなかった。timtab1 は根の RINS が 1074786 -> 882815 を見つけ、60 秒の暫定解が 0.204 -> 0.081 (主ギャップ)。
        // 木の中でも足す (`ENOMOTO_MIP_RINS_FILL_TREE`) と、cvs16r128-89 で ALNS の最初の RINS のサブ MIP が 3 秒かかって
        // 大近傍探索の時間の予算を使い切り、2 回とも暫定解が悪くなった (-64 -> -35/-43)。`ENOMOTO_MIP_RINS_NO_FILL` で使わない
        if super::submip_highs('i') && self.hs_drop() & super::submip_hs_bit('i') == 0 {
            return self.rins_highs(x, fixes);
        }
        let fill = env_str!("ENOMOTO_MIP_RINS_NO_FILL").is_none() && (self.nodes <= 1 || env_str!("ENOMOTO_MIP_RINS_FILL_TREE").is_some());
        // 前もって落とした固定列 (`ENOMOTO_MIP_FINALDROP`) は一致した列に数える
        let (nint, lost) = (nint + p.lost_int, p.lost_int);
        if ((fixes.len() + lost) as f64) < 0.5 * nint as f64 {
            if !fill {
                return false;
            }
            let want = (0.5 * nint as f64).ceil() as usize;
            let mut extra: Vec<(f64, usize)> = (0..p.n)
                .filter(|&j| p.is_int[j] && (x[j] - inc[j]).abs() > FEASTOL && inc[j] >= self.dom.lo[j] && inc[j] <= self.dom.up[j])
                .map(|j| ((x[j] - inc[j]).abs(), j))
                .collect();
            extra.sort_by(|a, b| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1)));
            fixes.sort_by_key(|&(_, v, _)| (v == 0.0) as u8);
            for &(_, j) in extra.iter().take(want.saturating_sub(fixes.len() + lost)) {
                fixes.push((j, inc[j], inc[j]));
            }
            let (lo, up, _) = self.propagated_fixings(&fixes);
            return self.solve_submip(lo, up, 500);
        }
        if self.fix_cap_on() {
            let target = self.target_fix_rate();
            self.shuffle_fixes(&mut fixes);
            let (lo, up, fr) = self.capped_fixings(&fixes, target);
            if self.params.verbose && self.nodes <= 1 {
                eprintln!("MIP:   RINS (capped): fixing rate {fr:.2} (target {target:.2}, agreeing {:.2})", (fixes.len() + lost) as f64 / nint as f64);
            }
            self.submip_fix_rate = Some(fr);
            return self.solve_submip(lo, up, 500);
        }
        fixes.sort_by_key(|&(_, v, _)| (v == 0.0) as u8);
        if env_str!("ENOMOTO_MIP_RINS_PROP").is_none() {
            // 既定は旧来どおり (伝播せずに固定する)
            let (mut lo, mut up) = (self.dom.lo.clone(), self.dom.up.clone());
            for &(j, l, u) in &fixes {
                lo[j] = l;
                up[j] = u;
            }
            return self.solve_submip(lo, up, 500);
        }
        let (lo, up, _) = self.propagated_fixings(&fixes);
        self.solve_submip(lo, up, 500)
    }

    /// `ENOMOTO_MIP_SUBMIP_HIGHS` の `i`: HiGHS の `HighsPrimalHeuristics::RINS` と同じ固定の足し方。暫定解と LP 解で一致する列
    /// (`fixes`) を伝播しながら固定し、固定率 (今の定義域で自由な整数列のうち固定されたもの) が 0.25 未満なら、LP 解で分数の列を
    /// HiGHS の `getFixVal` の向き (根の LP 解からの変化が 0.4 以上ならその向き、でなければ費用が悪くなる向き、費用 0 なら最も近い
    /// 整数) で、丸めの幅の小さい順に足す。固定率が 0.1 未満ならサブ MIP にしない (HiGHS はサブ MIP を作らず深さ優先の探索だけ)。
    fn rins_highs(&mut self, x: &[f64], mut fixes: Vec<(usize, f64, f64)>) -> bool {
        let p = self.p;
        if self.nodes <= 1 && self.rins_root_x.is_none() {
            self.rins_root_x = Some(x.to_vec());
        }
        let free: Vec<usize> = (0..p.n).filter(|&j| p.is_int[j] && self.dom.lo[j] < self.dom.up[j]).collect();
        if free.is_empty() {
            return false;
        }
        fixes.sort_by_key(|&(_, v, _)| (v == 0.0) as u8);
        let rate = |lo: &[f64], up: &[f64]| free.iter().filter(|&&j| lo[j] >= up[j]).count() as f64 / free.len() as f64;
        // `ENOMOTO_MIP_SUBA_RATE` の `i`・`t` ([`suba_rate`]): 一致する列の固定を乱数の順に目標の固定率で止める
        let suba = !self.params.submip && if self.nodes <= 1 { suba_rate('i') } else { suba_rate('t') };
        let suba_target = suba.then(|| self.target_fix_rate());
        // 試作 `ENOMOTO_MIP_PRIMAL` の `i` (C2、[`primal`]): 外側の根の RINS で、暫定解と根の LP の値の差 / max(1, |暫定解|, |LP|) が
        // `ENOMOTO_T_MIP_PRIMAL_RINS_GAP` (0.5) を超える (暫定解が悪い) なら、一致する列の固定を乱数の順に `ENOMOTO_T_MIP_PRIMAL_RINS_CAP` (0.7) で止める
        // (satellites2-60-fs: 暫定解 1・LP −29 で一致による固定率 0.94 のサブ MIP が暫定解 1 を返すだけ。analysis/primal_20261117)
        let pcap = (primal('i') && !self.params.submip && self.nodes <= 1 && !suba)
            .then(|| {
                let z = self.incumbent.as_ref().map(|(z, _)| *z)?;
                let lp = self.lp.objective();
                ((z - lp).abs() / z.abs().max(lp.abs()).max(1.0) > tunable!("ENOMOTO_T_MIP_PRIMAL_RINS_GAP", 0.5, f64)).then(|| tunable!("ENOMOTO_T_MIP_PRIMAL_RINS_CAP", 0.7, f64))
            })
            .flatten();
        let suba_target = suba_target.or(pcap);
        if suba || pcap.is_some() {
            self.shuffle_fixes(&mut fixes);
        }
        let agree = fixes.clone();
        let (mut lo, mut up) = match suba_target {
            Some(t) => {
                let (lo, up, _) = self.capped_fixings(&fixes, t);
                (lo, up)
            }
            None => {
                let (lo, up, _) = self.propagated_fixings(&fixes);
                (lo, up)
            }
        };
        let mut fr = rate(&lo, &up);
        let fr0 = fr;
        if fr < 0.25 {
            let root = self.rins_root_x.clone();
            let fixval = |j: usize, v: f64, lo: &[f64], up: &[f64]| {
                let rc = root.as_ref().map_or(0.0, |r| v - r[j]);
                let c = p.cost[j];
                let f = if rc >= 0.4 {
                    v.ceil()
                } else if rc <= -0.4 {
                    v.floor()
                } else if c > 0.0 {
                    v.ceil()
                } else if c < 0.0 {
                    v.floor()
                } else {
                    (v + 0.5).floor()
                };
                f.min(up[j]).max(lo[j])
            };
            let mut cands: Vec<(f64, usize, f64)> = free
                .iter()
                .filter(|&&j| lo[j] < up[j] && (x[j] - x[j].round()).abs() > FEASTOL)
                .map(|&j| {
                    let f = fixval(j, x[j], &lo, &up);
                    ((f - x[j]).abs(), j, f)
                })
                .collect();
            cands.sort_by(|a, b| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1)));
            let mut used = 0usize;
            for _ in 0..8 {
                if fr >= 0.25 || used >= cands.len() {
                    break;
                }
                let want = ((0.25 - fr) * free.len() as f64).ceil() as usize;
                let k = (used + want.max(1)).min(cands.len());
                fixes.extend(cands[used..k].iter().map(|&(_, j, f)| (j, f, f)));
                used = k;
                (lo, up, _) = self.propagated_fixings(&fixes);
                fr = rate(&lo, &up);
            }
        }
        if self.params.verbose && self.nodes <= 1 {
            eprintln!("MIP:   RINS (HiGHS fill): fixing rate {fr0:.2} from agreeing columns, {fr:.2} after fill ({} free integer columns){}", free.len(), suba_target.map_or(String::new(), |t| format!(", SUBA_RATE target {t:.2}")));
        }
        if fr < 0.1 {
            return false;
        }
        // `ENOMOTO_MIP_S4_RINSRATE` = r (2026-11-06 から既定 0.5、`=0` で止める。analysis/highs_slow_20261106/S4.md): 外側の根の RINS は、固定率が r (既定 0.5)
        // 未満ならサブ MIP にしない。cod105 は根の RINS が固定率 0.32 (1024 列中 700 列が自由、密な行) で 113 ノード・76 秒回り、
        // 外側の暫定解 (-12、0.35 秒で既に最適値) を良くしなかった
        if let Some(r) = env_def!("ENOMOTO_MIP_S4_RINSRATE", "0.5").map(|v| v.parse::<f64>().unwrap_or(0.5)) {
            // 試作 `ENOMOTO_MIP_SUBMIPBANK` の `h`: 門を外す (sub-MIP の回数は貯えで抑える)
            if !self.params.submip && self.nodes <= 1 && fr < r && !super::submipbank::on('h') {
                if self.params.verbose {
                    eprintln!("MIP:   RINS skipped: fixing rate {fr:.2} below {r:.2} (S4_RINSRATE)");
                }
                return false;
            }
        }
        if suba {
            return self.suba_rins_solve(lo, up, fr, &agree, free.len());
        }
        self.solve_submip(lo, up, 500)
    }

    /// `ENOMOTO_MIP_SUBA_RATE` の `i`・`t` ([`suba_rate`]): 固定率 `fr` の RINS のサブ MIP を解き、固定率の記録に入れる。外側の根では、
    /// 実行不能なら達した固定率の半分 (0.25 以上) を目標に一致する列 `agree` (乱数の順) を固定し直して `ENOMOTO_T_MIP_SUBA_RATE_TRIES` 回まで解き直す
    fn suba_rins_solve(&mut self, lo: Vec<f64>, up: Vec<f64>, fr: f64, agree: &[(usize, f64, f64)], nfree: usize) -> bool {
        let (mut lo, mut up, mut fr) = (lo, up, fr);
        let tries = if self.nodes <= 1 { tunable!("ENOMOTO_T_MIP_SUBA_RATE_TRIES", 1usize, usize) } else { 0 };
        for t in 0..=tries {
            let mut sub = self.p.clone();
            sub.col_lo = lo;
            sub.col_up = up;
            self.submip_fix_rate = Some(fr);
            let r = self.solve_submip_problem(sub, 500, None);
            if self.params.verbose && self.nodes <= 1 {
                eprintln!("MIP:   RINS (SUBA_RATE) try {}: fixing rate {fr:.2}, {nfree} free integer columns, status {:?}", t + 1, r.as_ref().map(|r| r.0));
            }
            match r {
                Some((_, true)) => return true,
                Some((super::solver::MipStatus::Infeasible, false)) if t < tries && 0.5 * fr >= 0.25 && !self.time_up() => {
                    let (l2, u2, f2) = self.capped_fixings(agree, 0.5 * fr);
                    (lo, up, fr) = (l2, u2, f2);
                }
                _ => return false,
            }
        }
        false
    }

    /// 整数列を `x` の値 (丸めたもの) に固定し、連続列を元の費用の LP で解き直した点を暫定解の候補にする。
    /// LP の状態は戻す。
    pub(super) fn fixed_int_lp(&mut self, x: &[f64]) -> bool {
        if self.time_up() {
            return false;
        }
        let cost = self.lp.costs();
        let (_, _, y) = self.with_fixed_int_lp(x, true, cost, |s, j| (s.dom.global_lo[j], s.dom.global_up[j]), self.deadline, None, |_, y| y);
        y.is_some_and(|y| self.try_incumbent(y))
    }

    /// 暫定解の 2 値列を何個変えたか (Hamming 距離) の行: `sum_{inc=0} x_j - sum_{inc=1} x_j` と、その定数
    /// (`|{inc=1}|`)。距離 = 行の値 + 定数。2 値列 (大域的な境界が [0, 1]) だけを数える。
    pub(super) fn hamming_row(&self, inc: &[f64]) -> (Vec<(usize, f64)>, f64) {
        let p = self.p;
        let mut row = Vec::new();
        let mut ones = 0.0;
        for j in 0..p.n {
            if !p.is_int[j] || self.dom.global_lo[j] != 0.0 || self.dom.global_up[j] != 1.0 {
                continue;
            }
            if inc[j] > 0.5 {
                row.push((j, -1.0));
                ones += 1.0;
            } else {
                row.push((j, 1.0));
            }
        }
        (row, ones)
    }

    /// Local Branching (Fischetti & Lodi 2003): 暫定解から 2 値列を `k` 個以内しか変えない、という制約を足した
    /// サブ MIP を、暫定解より良い解だけを探して解く。`k` は結果で調整する (改善なしで解き切ったら広げ、時間切れで
    /// 解がなければ狭める)。
    pub(super) fn local_branching(&mut self) -> bool {
        if self.params.submip {
            return false;
        }
        let Some((_, inc)) = self.incumbent.as_ref() else { return false };
        let inc = inc.clone();
        let (row, ones) = self.hamming_row(&inc);
        if row.len() < 10 {
            return false;
        }
        let k = self.lb_k.clamp(2.0, row.len() as f64 / 2.0).round();
        let mut rows = self.p.rows.clone();
        let mut row_lo = self.p.row_lo.clone();
        let mut row_up = self.p.row_up.clone();
        rows.push(row);
        row_lo.push(f64::NEG_INFINITY);
        row_up.push(k - ones);
        let p = self.p;
        let sub = super::problem::MipProblem::from_rows(self.dom.global_lo.clone(), self.dom.global_up.clone(), p.cost.clone(), p.offset, p.sense_sign, p.is_int.clone(), rows, row_lo, row_up);
        let Some((st, acc)) = self.solve_submip_problem(sub, 1000, None) else { return false };
        if self.params.verbose {
            eprintln!("MIP:   local branching k={k}: {st:?}, improved {acc}");
        }
        match (st, acc) {
            (_, true) => {}
            (super::solver::MipStatus::Optimal | super::solver::MipStatus::Infeasible, false) => self.lb_k *= 1.5,
            _ => self.lb_k /= 1.5,
        }
        self.lb_k = self.lb_k.clamp(2.0, 1000.0);
        acc
    }

    /// Proximity Search (Fischetti & Monaci 2014): 目的関数を暫定解からの Hamming 距離に置き換え、元の目的値を
    /// 暫定解より `theta` 以上良くする制約を足したサブ MIP を解く (どの実行可能解も暫定解の改善)。
    pub(super) fn proximity_search(&mut self) -> bool {
        if self.params.submip {
            return false;
        }
        let Some((z, inc)) = self.incumbent.as_ref() else { return false };
        let (z, inc) = (*z, inc.clone());
        let (row, ones) = self.hamming_row(&inc);
        if row.len() < 10 {
            return false;
        }
        let p = self.p;
        // 元の目的値の改善の幅: 目的値が整数刻みならその刻み、そうでなければ相対 1e-4
        // 刻みが数値の誤差の大きさなら使わない ([`super::solver::obj_step_usable`])
        let theta = match self.obj_step {
            Some(step) if super::solver::obj_step_usable(step, z) => step,
            _ => 1e-4 * z.abs().max(1.0),
        };
        let mut cost = vec![0.0; p.n];
        for &(j, c) in &row {
            cost[j] = c;
        }
        let mut rows = p.rows.clone();
        let mut row_lo = p.row_lo.clone();
        let mut row_up = p.row_up.clone();
        rows.push((0..p.n).filter(|&j| p.cost[j] != 0.0).map(|j| (j, p.cost[j])).collect());
        row_lo.push(f64::NEG_INFINITY);
        row_up.push(z - theta - p.offset);
        let sub = super::problem::MipProblem::from_rows(self.dom.global_lo.clone(), self.dom.global_up.clone(), cost, ones, p.sense_sign, p.is_int.clone(), rows, row_lo, row_up);
        let Some((st, acc)) = self.solve_submip_problem(sub, 500, Some(f64::INFINITY)) else { return false };
        if self.params.verbose {
            eprintln!("MIP:   proximity search: {st:?}, improved {acc}");
        }
        acc
    }

    /// Mutation (SCIP): 暫定解の値で整数列の一定割合 (乱数で選ぶ) を固定したサブ MIP を解く。
    pub(super) fn mutation(&mut self) -> bool {
        if self.params.submip {
            return false;
        }
        let Some((_, inc)) = self.incumbent.as_ref() else { return false };
        let inc = inc.clone();
        let p = self.p;
        let mut lo = self.dom.global_lo.clone();
        let mut up = self.dom.global_up.clone();
        let rate = tunable!("ENOMOTO_T_MIP_MUTATION_RATE", 0.7, f64);
        // `ENOMOTO_MIP_ROBUST_LNSFREQ` (試作): 固定の割合を結果で調整した値を使う (下の結果の処理で更新する)
        let robust = super::solver::robust_lnsfreq();
        let rate = if robust { ROBUST_MUT_RATE.with(|r| r.get().unwrap_or(rate)) } else { rate };
        let mut nfix = 0usize;
        for j in 0..p.n {
            if p.is_int[j] && self.rand() < rate && inc[j] >= lo[j] && inc[j] <= up[j] {
                lo[j] = inc[j];
                up[j] = inc[j];
                nfix += 1;
            }
        }
        if nfix == 0 {
            return false;
        }
        let mut sub = p.clone();
        sub.col_lo = lo;
        sub.col_up = up;
        let r = self.solve_submip_problem(sub, 500, None);
        if self.params.verbose {
            eprintln!("MIP:   mutation ({nfix} fixed): {:?}", r);
        }
        // 近傍に良い解がないと解き切った (最適・実行不能) なら固定を減らし、解き切れずに改善もなければ固定を増やす
        if robust {
            let step = tunable!("ENOMOTO_T_MIP_ROBUST_LNSFREQ_MUT_STEP", 0.1, f64);
            let nr = match r {
                Some((_, true)) => rate,
                Some((super::solver::MipStatus::Optimal | super::solver::MipStatus::Infeasible, false)) => (rate - step).max(tunable!("ENOMOTO_T_MIP_ROBUST_LNSFREQ_MUT_MIN", 0.2, f64)),
                Some(_) => (rate + 0.5 * step).min(0.9),
                None => rate,
            };
            ROBUST_MUT_RATE.with(|c| c.set(Some(nr)));
        }
        r.is_some_and(|r| r.1)
    }

    /// 適応的な大近傍探索 (SCIP の ALNS の簡略版): RINS・Local Branching・Proximity Search・Mutation・Crossover・DINS から、
    /// 改善できた割合と試した回数で UCB1 により 1 つ選んで使う。`x` は今のノードの LP 解 (RINS 用)。
    pub(super) fn alns(&mut self, x: &[f64]) -> bool {
        let _tk = crate::mip::tkscan::span("alns");
        if self.incumbent.is_none() {
            return false;
        }
        // `ENOMOTO_MIP_ALNS` (既定) ([`super::alns_cp`]): CP-SAT の難しさを合わせる 3 本の近傍 (rins・random・graph) を使う。
        // 呼ぶ時期・予算の決め方が今の腕の成功率を使うので、腕 0〜2 の回数・報酬にも足す
        // サブ MIP (RENS などの中の木) では使わない: 中では手間の期限があるので分けたループが期限を使い切り、全スレッドで 1 つの近傍の状態も
        // サブ MIP の呼び出しで汚れる (analysis/alns_20261126/README.md 8 節。0b4133149〜c99d75d20 はサブ MIP でも使っていた)
        if super::alns_cp::on() && !self.params.submip {
            // 1 回の呼び出しの手間の期限 (木の大近傍探索の予算から決まる、[`crate::ticks::push_budget`]) があるときは、それを
            // `ENOMOTO_T_MIP_LNS_CALL_MIN` (既定 0.3 秒に当たる手間、今の 1 回の下限と同じ値) ずつに分けて近傍を続けて試す
            // (改善するか期限が尽きたら止める)。初めの近傍 (d = 0.5) が 1 回で期限を全部使って時間切れになり、d が下がる前に
            // 予算を使い切るのを防ぐ。期限がない (ヒューリスティクス役の時間の上限で回る) ときは今までどおり 1 本だけ
            let piece = tunable!("ENOMOTO_T_MIP_LNS_CALL_MIN", 0.3, f64) * 1e9;
            let split = crate::ticks::has_budget() && super::alns_cp::split_on();
            let mut any = false;
            let lnsneed = split && super::solver::lnsneed_on();
            let _ = crate::memguard::take_denied();
            loop {
                let piece = piece.max(self.lns_need);
                self.submip_root_undone = false;
                let tk_call = crate::ticks::total();
                let pack = self.packalns_weight();
                let k = super::alns_cp::pick_with(self.lcgnbr_ok(), pack);
                let z0 = self.incumbent.as_ref().map(|(z, _)| *z).unwrap();
                self.heur_label = super::alns_cp::TREE_LABELS[k];
                let ok = if split {
                    let _g = crate::ticks::budget_guard(piece.min(crate::ticks::left()));
                    self.alns_cp_run(k, x)
                } else {
                    self.alns_cp_run(k, x)
                };
                self.heur_label = "";
                // `ENOMOTO_MIP_LNSNEED`: 根の LP に収まらなかったら、次に要る手間を使った手間の倍にする
                // (d を下げればサブ MIP が小さくなるなら、手間を増やさず d に任せる)
                if lnsneed && self.submip_root_undone && self.lns_floor {
                    self.lns_need = self.lns_need.max(2.0 * (crate::ticks::total() - tk_call));
                    if self.params.verbose {
                        eprintln!("MIP: LNSNEED: node {} the sub-MIP did not finish its root LP in {:.3} tick-s, next need {:.3}", self.nodes, (crate::ticks::total() - tk_call) * 1e-9, self.lns_need * 1e-9);
                    }
                }
                let z1 = self.incumbent.as_ref().map(|(z, _)| *z).unwrap();
                // 試作の近傍 (k ≥ 3) の分も、呼ぶ時期・予算の決め方 (腕の合計だけを使う) に足す
                let ka = k.min(self.alns_count.len() - 1);
                self.alns_count[ka] += 1;
                self.alns_reward[ka] += if ok && z1 < z0 { 1.0 + ((z0 - z1) / z0.abs().max(1.0)).min(1.0) } else { 0.0 };
                any |= ok;
                // 試作 `ENOMOTO_MIP_ALNSSR` ([`super::alns_cp::sr_on`]): 成功の割合の数え (呼んだ回, 改善した回)
                if super::alns_cp::sr_on() {
                    self.alns_sr.0 += 1;
                    self.alns_sr.1 += (z1 < z0) as u32;
                }
                if z1 < z0 {
                    // Φ ([`Self::alns_rates`]) の減り: 主ギャップの減り × 未処理の重み (相対改善でなく、Φ と同じ式で測る)
                    let lb = self.global_lower_bound();
                    // 試作 `ENOMOTO_MIP_ALNSSR` の `l`: 改善 1 回の成果 ln(gap(z0)/gap(z1)) (割らない主ギャップ、同じ下界)。z1 が下界なら終わりなので数えない
                    if super::alns_cp::sr_log() && z1 - lb > 0.0 && z0 - lb > 0.0 {
                        self.alns_lgain += ((z0 - lb) / (z1 - lb)).ln();
                    }
                    // 試作 `ENOMOTO_MIP_ALNSSR` の `z`: [`Self::alns_rates`] と同じく割らない
                    let fixed = super::alns_cp::sr_fixed_scale();
                    let gap = |z: f64| ((z - lb) / if fixed { 1.0 } else { z.abs().max(1.0) }).max(0.0);
                    self.alns_lns_gain += (gap(z0) - gap(z1)).max(0.0) * self.alns_w;
                    // `ENOMOTO_MIP_ALNS_BUDGET_LOG` (記録だけ): 改善 1 回ごとの手柄 (主ギャップの減り × その時の重み)
                    if env_str!("ENOMOTO_MIP_ALNS_BUDGET_LOG").is_some() {
                        eprintln!("ALNSGAIN: z {z0:.6e} -> {z1:.6e} lb {lb:.6e} gap {:.4e} -> {:.4e} w {:.4e} gain {:.4e}", gap(z0), gap(z1), self.alns_w, (gap(z0) - gap(z1)).max(0.0) * self.alns_w);
                    }
                }
                // `ENOMOTO_MIP_MEMGUARD` ([`crate::memguard`]): サブ MIP の写しを持てなかったなら止める (手間を使わないので、続けると予算が尽きない)
                // 木が閉じた (`root_dead`: 打ち切り値より良い解がどこにもない) なら止める (近傍は全部すぐ実行不能になり、手間を使わない)
                if !split || ok || crate::ticks::left() <= 0.0 || crate::ticks::left() < self.lns_need || self.time_up() || self.incumbent.is_none() || crate::memguard::take_denied() || self.dom.root_dead {
                    break;
                }
            }
            return any;
        }
        const ARMS: usize = 6;
        let total: f64 = self.alns_count.iter().sum::<u32>() as f64;
        let arm = match (0..ARMS).find(|&a| self.alns_count[a] == 0) {
            Some(a) => a,
            None => (0..ARMS)
                .max_by(|&a, &b| {
                    let ucb = |k: usize| self.alns_reward[k] / self.alns_count[k] as f64 + (2.0 * total.ln() / self.alns_count[k] as f64).sqrt() * 0.5;
                    ucb(a).total_cmp(&ucb(b))
                })
                .unwrap(),
        };
        // `ENOMOTO_MIP_CROSSOVER_FOCUS`: 良い解がそろったら Crossover に集中する ([`Self::crossover_focus_set`])
        let focus = self.crossover_focus_set();
        let arm = if focus.is_some() && self.rand() < tunable!("ENOMOTO_T_MIP_CROSSOVER_FOCUS_PROB", 0.75, f64) { 4 } else { arm };
        let z0 = self.incumbent.as_ref().map(|(z, _)| *z).unwrap();
        let t_frag = std::time::Instant::now();
        self.heur_label = ["tree RINS", "tree local branching", "tree proximity", "tree mutation", "tree crossover", "tree DINS"][arm];
        // `ENOMOTO_MIP_MEMBQ_LNSGROW` (試作、analysis/membq_path_20261105.md): Local Branching・Proximity Search のサブ MIP が解を出さずに
        // 時間の上限で止まったら (n2seq36q では根の LP・カットを終える前に 5 秒で止まり続ける)、その腕の次の時間の上限を 2 倍にする
        // (最大 `ENOMOTO_T_MIP_MEMBQ_LNSGROW_MAX` (8) 倍)。Local Branching の近さ k は時間切れでは狭めない。既定では使わない
        let grow = (lnsgrow_on() && (arm == 1 || arm == 2)) || super::solver::heurgap('t');
        let (keep_max, keep_frac, keep_k) = (self.submip_time_max, self.submip_time_frac, self.lb_k);
        if grow {
            self.submip_time_max *= self.lns_grow[arm];
            self.submip_time_frac = (self.submip_time_frac * self.lns_grow[arm]).min(0.5);
        }
        self.submip_nosol_timeout = false;
        let ok = match arm {
            0 => self.rins(x),
            1 => self.local_branching(),
            2 => self.proximity_search(),
            3 => self.mutation(),
            // `ENOMOTO_MIP_SUBB_POOL` (試作): 解のプールの複数の解から作る近傍 ([`Self::subb_pool_lns`])
            4 if super::subb::pool_on() && focus.is_none() => self.subb_pool_lns(),
            4 => self.crossover_from(focus.as_deref()),
            _ => self.dins(x),
        };
        self.heur_label = "";
        if grow {
            self.submip_time_max = keep_max;
            self.submip_time_frac = keep_frac;
            if self.submip_nosol_timeout && !self.time_up() {
                self.lns_grow[arm] = (2.0 * self.lns_grow[arm]).min(tunable!("ENOMOTO_T_MIP_MEMBQ_LNSGROW_MAX", 8.0, f64));
                if arm == 1 {
                    self.lb_k = keep_k;
                }
            }
        }
        // 報酬: 改善できたら 1 (改善の相対的な大きさで少し上乗せ)
        let z1 = self.incumbent.as_ref().map(|(z, _)| *z).unwrap();
        let reward = if ok && z1 < z0 { 1.0 + ((z0 - z1) / z0.abs().max(1.0)).min(1.0) } else { 0.0 };
        self.alns_count[arm] += 1;
        self.alns_reward[arm] += reward;
        if self.params.verbose {
            eprintln!("MIP:   ALNS arm {arm} reward {reward:.3} (counts {:?})", self.alns_count);
        }
        if super::solver::frag_diag() && !self.params.submip {
            eprintln!(
                "FRAG: alns tid {} role {} t {:.2} arm {arm} dt {:.2} ok {ok} z {z0:.4} -> {z1:.4} nodes {} counts {:?} submip_max {:.2}",
                self.pool_tid,
                self.in_heur_role,
                self.frag_t(),
                t_frag.elapsed().as_secs_f64(),
                self.nodes,
                self.alns_count,
                self.submip_time_max
            );
        }
        if frag_diag() && !self.params.submip {
            eprintln!("FRAG: t {:.2} tid {} ALNS arm {arm} {z0} -> {z1} counts {:?} role {}", frag_t0().elapsed().as_secs_f64(), self.pool_tid, self.alns_count, self.in_heur_role);
        }
        ok
    }

    /// 根の被約費用による固定 (HiGHS の `HighsPrimalHeuristics::rootReducedCost`): 根の LP で境界にいる整数列を、
    /// 被約費用の大きい順に (打ち切り値がそれ以下なら被約費用固定で固定できる列から) その境界に固定して伝播する
    /// (矛盾する固定は飛ばす)。整数列の固定率が 5 割に達したら止め、3 割に届かなければ何もしない。残った問題を
    /// サブ MIP として解く。LP は根の最適解の状態で呼ぶ。
    pub(super) fn root_reduced_cost(&mut self) -> bool {
        let p = self.p;
        // 試作 `ENOMOTO_MIP_PRIMAL` の `x` (C4、[`primal`]): 外側の根の被約費用のサブ MIP の時間を、根の時間 (外側の求解の始めから最初の
        // 根のヒューリスティクスまで) の `ENOMOTO_T_MIP_PRIMAL_RRC_MULT` (0.5) 倍、最低 `ENOMOTO_T_MIP_PRIMAL_RRC_MIN` (5) 秒までにする
        if primal('x') && !self.params.submip && self.snap.is_none() && self.nodes <= 1 {
            let cap = tunable!("ENOMOTO_T_MIP_PRIMAL_RRC_MIN", 5.0, f64).max(tunable!("ENOMOTO_T_MIP_PRIMAL_RRC_MULT", 0.5, f64) * super::solver::subcap_root_secs());
            PRIMAL_TIME_CAP.with(|c| c.set(Some(cap)));
            let r = self.root_reduced_cost_inner();
            PRIMAL_TIME_CAP.with(|c| c.set(None));
            return r;
        }
        self.root_reduced_cost_inner()
    }

    /// 試作 `ENOMOTO_MIP_HEUR1T` の `r`: 今の LP の被約費用を lurking bound ([`super::solver::Solver::heur1t_lurk`]) に足す
    pub(super) fn heur1t_collect_lurking(&mut self) {
        // (ラウンドの初めの LP は最適に解けている: 解けなければカットのループを抜ける。候補は解を確かめるサブ MIP の近傍にだけ使う)
        let p = self.p;
        if self.heur1t_lurk.len() != p.n {
            self.heur1t_lurk = vec![[f64::NEG_INFINITY; 2]; p.n];
        }
        let z = self.lp.objective();
        let b = self.lp.basis();
        let d = self.lp.reduced_costs();
        for j in 0..p.n {
            if !p.is_int[j] || self.dom.lo[j] >= self.dom.up[j] {
                continue;
            }
            match b.col[j] {
                super::lp::VarStatus::Lower if d[j] > 1e-7 => self.heur1t_lurk[j][0] = self.heur1t_lurk[j][0].max(z + d[j]),
                super::lp::VarStatus::Upper if d[j] < -1e-7 => self.heur1t_lurk[j][1] = self.heur1t_lurk[j][1].max(z - d[j]),
                _ => {}
            }
        }
    }

    /// 試作 `ENOMOTO_MIP_NESTHS` の `r` ([`super::solver::nesths`]) が効くか: 外側の求解に暫定解も打ち切り値もないとき
    fn nesths_rrc(&self) -> bool {
        super::solver::nesths('r') && !self.params.submip && self.incumbent.is_none() && self.prune_limit_ex(false).is_infinite()
    }

    fn root_reduced_cost_inner(&mut self) -> bool {
        let p = self.p;
        // 試作 `ENOMOTO_MIP_NESTHS` の `q`: サブ MIP の中でも回す (HiGHS の `rootReducedCost` は入れ子の中でも呼ばれる)
        let nest_q = self.params.submip && self.nest_on('q') && (self.incumbent.is_none() || self.nest_on('i')) && self.nest_cut_ok() && self.rens_depth_ok();
        if self.params.submip && !nest_q {
            return false;
        }
        let b = self.lp.basis();
        let d = self.lp.reduced_costs();
        let ints: Vec<usize> = (0..p.n).filter(|&j| p.is_int[j] && self.dom.lo[j] < self.dom.up[j]).collect();
        if ints.is_empty() {
            return false;
        }
        // (|被約費用|, 列, 上限を締めるか (下限にいる列), 値)
        let mut lurking: Vec<(f64, usize, bool, f64)> = Vec::new();
        for &j in &ints {
            match b.col[j] {
                super::lp::VarStatus::Lower if d[j] > 1e-7 => lurking.push((d[j], j, true, self.dom.lo[j])),
                super::lp::VarStatus::Upper if d[j] < -1e-7 => lurking.push((-d[j], j, false, self.dom.up[j])),
                _ => {}
            }
        }
        // 試作 `ENOMOTO_MIP_HEURGAP` の `d` ([`super::solver::heurgap`]): 基底にあって境界に張り付いた整数列も、退化した双対の θ を
        // 被約費用の代わりにして候補にする (最大 `ENOMOTO_T_MIP_HEURGAP_DEGEN_MAXC` (2000) 本)。動けない列 (θ = ∞) は先頭に置く
        let ndeg0 = lurking.len();
        if super::solver::heurgap('d') && !self.params.submip {
            let maxc = tunable!("ENOMOTO_T_MIP_HEURGAP_DEGEN_MAXC", 2000usize, usize);
            for (th, k, sigma) in self.degen_thetas(maxc) {
                let th = if th.is_finite() { th } else { f64::MAX };
                if sigma > 0.0 {
                    lurking.push((th, k, true, self.dom.lo[k]));
                } else {
                    lurking.push((th, k, false, self.dom.up[k]));
                }
            }
            if self.params.verbose {
                eprintln!("MIP:   HEURGAP d: root reduced cost: {} lurking bounds from reduced costs, {} from degenerate duals ({} to the upper bound)", ndeg0, lurking.len() - ndeg0, lurking[ndeg0..].iter().filter(|t| !t.2).count());
            }
        }
        // 試作 `ENOMOTO_MIP_HEUR1T` の `r`: 根のカットの各回の LP からためた候補を足す (同じ列・向きは大きい方)
        if (super::solver::heur1t('r') || self.nesths_rrc()) && self.heur1t_lurk.len() == p.n && self.nodes <= 1 {
            let z = self.lp.objective();
            let mut best: crate::fixhash::HashMap<(usize, bool), usize> = crate::fixhash::HashMap::default();
            for (k, t) in lurking.iter().enumerate() {
                best.insert((t.1, t.2), k);
            }
            let n0 = lurking.len();
            for &j in &ints {
                for (side, upper) in [(0usize, true), (1usize, false)] {
                    let v = self.heur1t_lurk[j][side] - z;
                    if !(v > 1e-7) {
                        continue;
                    }
                    match best.get(&(j, upper)) {
                        Some(&k) => lurking[k].0 = lurking[k].0.max(v),
                        None => {
                            best.insert((j, upper), lurking.len());
                            lurking.push((v, j, upper, if upper { self.dom.lo[j] } else { self.dom.up[j] }));
                        }
                    }
                }
            }
            if self.params.verbose {
                eprintln!("MIP:   HEUR1T r: root reduced cost: {n0} lurking bounds from the last LP, {} after adding the cut rounds' LPs", lurking.len());
            }
        }
        // HiGHS は lurking bound が整数列の 1 割未満なら使わない
        crate::mip::dyncount_pre::gate(crate::mip::dyncount_pre::K::RRC_LURK, 10.0 * lurking.len() as f64, ints.len() as f64);
        if !crate::noconst_pre::np(crate::noconst_pre::Np::RLurk) && 10 * lurking.len() < ints.len() {
            return false;
        }
        lurking.sort_by(|a, b| b.0.total_cmp(&a.0));
        let pos = self.dom.stack_len();
        let nint = ints.len() as f64;
        let rate = |s: &Self| ints.iter().filter(|&&j| s.dom.lo[j] == s.dom.up[j]).count() as f64 / nint;
        let work0 = self.dom.debug_work();
        let work_cap = crate::noconst_pre::or(crate::noconst_pre::Np::WcRrc, u64::MAX, 20 * p.rows.iter().map(|r| r.len() as u64).sum::<u64>() + 1_000_000);
        let max_rate = tunable!("ENOMOTO_T_MIP_RRC_RATE", 0.5, f64);
        for (k, &(_, j, upper, v)) in lurking.iter().enumerate() {
            if k % 64 == 0 && (self.time_up() || self.dom.debug_work() - work0 > work_cap) {
                break;
            }
            let before = self.dom.stack_len();
            if upper {
                self.dom.tighten_upper(p, j, v);
            } else {
                self.dom.tighten_lower(p, j, v);
            }
            if !self.dom.propagate(p) {
                self.dom.backtrack_to(p, before);
                continue;
            }
            if k % 16 == 0 && rate(self) >= max_rate {
                break;
            }
        }
        let fr = rate(self);
        crate::mip::dyncount_pre::gate(crate::mip::dyncount_pre::K::RRC_RATE, fr, max_rate);
        crate::mip::dyncount_pre::cap(crate::mip::dyncount_pre::K::WC_RRC, (self.dom.debug_work() - work0) as f64, work_cap as f64);
        let (lo, up) = (self.dom.lo.clone(), self.dom.up.clone());
        self.dom.backtrack_to(p, pos);
        // 伝播の後に自由に残る列 (整数・連続とも) の割合 (`ENOMOTO_MIP_P2RRC` の判定と、その洗い出しのログ用)
        let free = (0..p.n).filter(|&j| lo[j] < up[j]).count() as f64 / p.n_full().max(1) as f64;
        if self.params.verbose && self.nodes <= 1 {
            eprintln!("MIP:   root reduced cost: {} lurking bounds, fixing rate {fr:.2}, free columns {free:.4}", lurking.len());
        }
        if fr < tunable!("ENOMOTO_T_MIP_RRC_MIN_RATE", 0.3, f64) {
            return false;
        }
        // `ENOMOTO_MIP_P2RRC=<割合>` (既定 0.9、=0 で以前の振る舞い、analysis/par4slow_20261119/README.md): 伝播の後に自由に残る列の割合が <割合> 以上なら、
        // サブ MIP はほぼ元の問題なので解かない (固定率は整数列だけで数えるので、連続列の多い問題では高くても元の問題と変わらない。
        // dano3_3 は整数列 25 本のうち 8 本の固定で固定率 0.32、13873 列のうち 13785 列が自由)。0.9 は固定率 ≥ 0.3 の問題の自由な列の割合の
        // 分布 (0.05〜0.82 と 0.94〜1.00) の空きに置いた値
        if env_def!("ENOMOTO_MIP_P2RRC", "0.9").and_then(|v| v.parse::<f64>().ok()).is_some_and(|t| free >= t) && !self.nesths_rrc() {
            if self.params.verbose && self.nodes <= 1 {
                eprintln!("MIP:   root reduced cost: skipped (P2RRC: free columns {free:.4})");
            }
            return false;
        }
        // サブ MIP の時間の上限 (既定は通常と同じ残りの 7%。3% では 10teams のサブ MIP が解を見つける前に止まった)
        let keep = self.submip_time_frac;
        self.submip_time_frac = tunable!("ENOMOTO_T_MIP_RRC_TIME_FRAC", 0.07, f64);
        let keep_max = self.submip_time_max;
        if nest_q {
            // 入れ子は `n` と同じく親の残りの時間まで (ノードは親の残りで止まる)
            self.submip_time_frac = 1.0;
            self.submip_time_max = f64::INFINITY;
        }
        // `ENOMOTO_MIP_SUBFIX` の `c` (試作、[`super::heur_subfix`]): 固定率と結果を RENS・RINS と共通の記録に入れる
        if super::heur_subfix::on('c') && !self.params.submip {
            self.submip_fix_rate = Some(fr);
        }
        let tk = crate::ticks::total() as f64;
        // `ENOMOTO_MIP_SUBCONT` ([`super::solver::subcont`]): 次の LP face が同じ問題なら、上限に着いてもその分の手間だけ続けさせる
        self.sc_twice = super::solver::subcont()
            && self.nodes <= 1
            && self.snap.is_none()
            && self.pool.is_none()
            && self.params.threads <= 1
            && !self.parallel_submips
            && !self.params.sub_outer
            && env_str!("ENOMOTO_MIP_NO_LPFACE").is_none()
            && env_str!("ENOMOTO_MIP_LPFACE").is_none_or(|v| v.is_empty() || v == "0")
            && self.lp_face_bounds().is_some_and(|(l, u, _, _)| l == lo && u == up);
        if nest_q && !self.nest_led_ok() {
            (self.submip_time_frac, self.submip_time_max, self.sc_twice) = (keep, keep_max, false);
            return false;
        }
        let r = self.solve_submip(lo, up, 500);
        self.sc_twice = false;
        if nest_q {
            self.nest_led_note(tk, r);
        }
        crate::mip::dyncount_pre::res(crate::mip::dyncount_pre::K::RRC_RES, r, tk, (1000.0 * fr) as u64);
        self.submip_time_frac = keep;
        self.submip_time_max = keep_max;
        // 試作 `ENOMOTO_MIP_FJLCG` の `r` ([`Self::rrc_polish`]): サブ MIP が解を出したら、その解から FJLCG の LCG と Local-MIP で磨く
        if r && super::fjlcg::has('r') {
            self.rrc_polish();
        }
        r
    }

    /// 試作 `ENOMOTO_MIP_FJLCG` の `r` (既定は切、analysis/rrcpolish_20261213。HEAD5 経由の利用者の依頼): 根の被約費用のサブ MIP が出した
    /// 暫定解を始点に、磨きの巡 ([`Self::fjlcg_polish_rounds`]) を巡で良くなる間だけ回す。1 巡の手間の予算は LCG・Local-MIP とも
    /// `ENOMOTO_T_MIP_FJLCG_R_SECS` (既定 0.5) × 1e9 の手間
    fn rrc_polish(&mut self) {
        let p = self.p;
        let Some((_, x0)) = self.incumbent.as_ref() else { return };
        let z_start = p.objective(x0);
        let secs = tunable!("ENOMOTO_T_MIP_FJLCG_R_SECS", 0.5, f64).max(0.0);
        let t0 = Instant::now();
        let mut plcg = None;
        let (rounds, n_lcg, n_lm) = self.fjlcg_polish_rounds(&mut plcg, secs, true, 0x5252_4350_4F4C_4953, 0);
        if self.params.verbose {
            let z_end = self.incumbent.as_ref().map_or(f64::INFINITY, |(_, x)| p.objective(x));
            eprintln!(
                "MIP:   FJLCG r (root reduced cost polish): {rounds} rounds, LCG improved {n_lcg}, Local-MIP improved {n_lm}, LCG closed {}, {z_start:.10e} -> {z_end:.10e} ({:.2}s)",
                plcg.as_ref().is_some_and(|e: &super::fjlcg::PLcg| e.closed),
                t0.elapsed().as_secs_f64()
            );
        }
    }

    /// 試作 `ENOMOTO_MIP_FJLCG` の `r`・`p` の磨きの巡: 今の暫定解を始点に、解探し向きの LCG ([`super::fjlcg::PLcg`]、phase を暫定解に置く) を
    /// 1 回、続けて (`use_lm` なら) Local-MIP をその回の最良の解から回す、を 1 巡とし、巡で暫定解が良くなる間だけ続ける。良い解は
    /// [`Self::try_incumbent`] で入れる。手間の予算は 1 巡で LCG・Local-MIP とも `secs` × 1e9 の手間 (壁時計ではないので 1T の道筋は決まる。
    /// LCG は壁時計でも予算の 10 倍で止める安全網がある)。範囲は今の大域の境界。`plcg` は LCG の探索役 (無ければ作る。閉じたら以後回さない)。
    /// `max_rounds` が 0 でなければ、その巡の数で止める (GAPALLOC などの腕として 1 回の切れ = 1 巡で呼ぶ口。EwwjY の依頼)。
    /// 戻り値は (巡, LCG が良くした回, Local-MIP が良くした回)
    pub(super) fn fjlcg_polish_rounds(&mut self, plcg: &mut Option<super::fjlcg::PLcg>, secs: f64, use_lm: bool, salt: u64, max_rounds: u32) -> (u32, u32, u32) {
        let p = self.p;
        let tl = self.params.time_limit;
        let t_end = if tl.is_finite() { self.start + std::time::Duration::from_secs_f64(tl.max(0.0)) } else { Instant::now() + std::time::Duration::from_secs(86_400) };
        let t_end = self.deadline.map_or(t_end, |d| d.min(t_end));
        let (lo, up) = (self.dom.lo.clone(), self.dom.up.clone());
        let seed = self.params.seed ^ salt;
        if plcg.is_none() {
            *plcg = super::fjlcg::PLcg::new(p, &lo, &up, seed);
        }
        let mut lm = if use_lm { super::localmip::LocalMip::new(p, &lo, &up, seed ^ 0x9E37_79B9_7F4A_7C15, true) } else { None };
        let (mut rounds, mut n_lcg, mut n_lm) = (0u32, 0u32, 0u32);
        // 今の暫定解の目的値 (ほかの出どころから良い解が来たかを見る)
        let inc_z = |s: &Self| s.incumbent.as_ref().map_or(f64::INFINITY, |(_, x)| p.objective(x));
        loop {
            if self.time_up() {
                break;
            }
            // 出発点はその時点の最良の暫定解 (多スレッドなら、ほかの出どころの解を先に受け取る)
            self.polish_take_outside();
            let Some((_, x)) = self.incumbent.clone() else { break };
            let z = p.objective(&x);
            rounds += 1;
            let mut cur = (z, x);
            if let Some(e) = plcg.as_mut().filter(|e| !e.closed) {
                if let Some(y) = e.run(p, secs, t_end, None, Some((cur.0, cur.1.as_slice()))) {
                    let zy = p.objective(&y);
                    if zy < cur.0 && self.try_incumbent(y.clone()) {
                        n_lcg += 1;
                        self.polish_own += super::lcgprimal::rel_imp(cur.0, zy);
                        cur = (zy, y);
                    }
                }
            }
            // 磨いている途中に、別の出どころからもっと良い暫定解が来たら、今の巡をやめて新しい最良から始め直す
            self.polish_take_outside();
            if inc_z(self) < cur.0 {
                continue;
            }
            if let Some(l) = lm.as_mut() {
                l.set_start(&cur.1);
                let best: std::cell::RefCell<Option<(f64, Vec<f64>)>> = std::cell::RefCell::new(None);
                let z_cur = cur.0;
                l.run_work(secs * 1e9, None, &|y: &[f64]| {
                    let zy = p.objective(y);
                    let mut b = best.borrow_mut();
                    if zy < z_cur && b.as_ref().is_none_or(|(zb, _)| zy < *zb) {
                        *b = Some((zy, y.to_vec()));
                    }
                });
                if let Some((zy, y)) = best.into_inner() {
                    if self.try_incumbent(y.clone()) {
                        n_lm += 1;
                        self.polish_own += super::lcgprimal::rel_imp(cur.0, zy);
                        cur = (zy, y);
                    }
                }
            }
            self.polish_take_outside();
            if inc_z(self) < cur.0 {
                continue;
            }
            // この巡で暫定解が良くならなければ止める
            if !(cur.0 < z) {
                break;
            }
            if max_rounds > 0 && rounds >= max_rounds {
                break;
            }
        }
        (rounds, n_lcg, n_lm)
    }

    /// 試作 `ENOMOTO_MIP_FJLCG` の磨きの口 (GAPALLOC などの選ぶ側用、EwwjY の依頼): 今の暫定解があり、磨き終えた印 (`polish_done`) と違うか
    #[allow(dead_code)] // GAPALLOC の腕から使う (まだ呼ぶ所はない)
    pub(super) fn polish_needed(&self) -> bool {
        self.incumbent.as_ref().is_some_and(|(_, x)| self.polish_done != Some(super::fjlcg::sol_hash(x)))
    }

    /// 試作 `ENOMOTO_MIP_FJLCG` の `p` (polish all、既定は切、analysis/rrcpolish_20261213。HEAD5 経由の利用者の依頼): 出どころを問わず新しい
    /// 暫定解が出たら ([`Self::try_incumbent`] で `polish_due` を立てる)、根のヒューリスティクスの間 (`heur!` の頭) と木のループの頭で、その解を
    /// 始点に磨きの巡 ([`Self::fjlcg_polish_rounds`]) を回す。外側の求解の主のスレッド (`pool_tid` 0) だけ。
    /// - 手間の予算: 1 巡 `ENOMOTO_T_MIP_FJLCG_P_SECS` (既定 0.2) × 2^k 秒ぶんの手間。成果 ÷ 手間で伸び縮み: 1 回の磨きで暫定解が良くなれば
    ///   k を 1 上げ (予算 2 倍)、良くならなければ 1 下げる (半分)。k は −6〜6 (予算の幅。回数の上限は置かない)。解が頻繁に更新される問題で
    ///   磨きが実らなければ予算は 1/64 まで縮む。
    /// - 多スレッドで PRECHAIN の連鎖 (FJ・Local-MIP のスレッド) が走っている間 ([`super::prechain::running`]) は磨かない (印は残し、連鎖が
    ///   止まった後の受け取る点で、その時の最良から磨く)。連鎖の側の磨きは EwwjY の `c` が受け持つ (分担: `c` は前処理と根の PRECHAIN、
    ///   `p` は連鎖が走っていない間)。1T の FJ 窓・Y の一切れは主のスレッドの中の時分けで連鎖を作らないので、1T の根では `p` が磨く。
    ///   (4ea33f7d4 までの形は「多スレッドのノード 0 では LCG だけ」だった)
    /// - 出発点はその時点の最良の暫定解だけ (印は暫定解を更新したときだけ立つ)。磨きの途中にほかの出どころから良い解が来たら、新しい最良から
    ///   始め直す ([`Self::polish_take_outside`]、多スレッドのとき)。磨き終えた解の印 (`polish_done`) を覚え、同じ解は磨き直さない。
    pub(super) fn fjlcg_polish_due(&mut self) {
        if !std::mem::take(&mut self.polish_due) {
            return;
        }
        if self.params.submip || self.snap.is_some() || self.pool_tid != 0 || self.polish_dead {
            return;
        }
        // PRECHAIN の連鎖が走っている間は磨かない (印を残す)
        if self.params.threads > 1 && super::prechain::running() {
            self.polish_due = true;
            return;
        }
        let p = self.p;
        let Some((_, x0)) = self.incumbent.as_ref() else { return };
        let z_start = p.objective(x0);
        // 磨き終えた解 (改善がなかった最良の解) は磨き直さない (同じ解の再受け取り・再スタートの後の受け直しなど)
        let h = super::fjlcg::sol_hash(x0);
        if self.polish_done == Some(h) {
            return;
        }
        // 試作 `t` ([`super::fjlcg::PolishSel`]): 磨くか、磨かずに続けるかを成果 ÷ 手間の Thompson 抽出で選ぶ
        let sel = super::fjlcg::polish_select();
        if sel && !self.polish_sel.pick(z_start, crate::ticks::total()) {
            self.polish_sel.start(z_start, crate::ticks::total());
            if self.params.verbose {
                eprintln!("MIP: FJLCG t (select): node {}, rest at {z_start:.10e}; {}", self.nodes, self.polish_sel.line());
            }
            return;
        }
        let k = self.polish_k;
        let secs = tunable!("ENOMOTO_T_MIP_FJLCG_P_SECS", 0.2, f64).max(0.0) * 2f64.powi(k);
        let t0 = Instant::now();
        let tk0 = crate::ticks::total();
        let own0 = self.polish_own;
        let label = self.heur_label;
        self.heur_label = "FJLCG polish";
        let mut plcg = self.polish_plcg.take();
        let (rounds, n_lcg, n_lm) = self.fjlcg_polish_rounds(&mut plcg, secs, true, 0x5041_4C4C_504F_4C53, 0);
        self.polish_plcg = plcg;
        self.heur_label = label;
        // この磨きで立った分は捨てる (磨きの巡は良くなる間続けた)
        self.polish_due = false;
        let z_end = self.incumbent.as_ref().map_or(f64::INFINITY, |(_, x)| p.objective(x));
        let improved = z_end < z_start;
        // 磨き終えた最良の解の印 (巡は良くならなくなるまで続けたので、今の暫定解は磨き終えている)
        self.polish_done = self.incumbent.as_ref().map(|(_, x)| super::fjlcg::sol_hash(x));
        self.polish_k = if improved { (k + 1).min(6) } else { (k - 1).max(-6) };
        let st = &mut self.polish_st;
        st[0] += 1.0;
        st[1] += f64::from(u8::from(improved));
        st[2] += crate::ticks::total() - tk0;
        st[3] += super::lcgprimal::rel_imp(z_start, z_end);
        st[4] += f64::from(rounds);
        if sel {
            let tk1 = crate::ticks::total();
            self.polish_sel.note(super::fjlcg::S_POLISH, self.polish_own - own0, tk1 - tk0);
            self.polish_sel.start(z_end, tk1);
            if self.params.verbose {
                eprintln!("MIP: FJLCG t (select): node {}, polished {z_start:.10e} -> {z_end:.10e}; {}", self.nodes, self.polish_sel.line());
            }
        }
        if self.params.verbose {
            eprintln!(
                "MIP: FJLCG p (polish): node {}, budget 2^{k} x base, {rounds} rounds, LCG improved {n_lcg}, Local-MIP improved {n_lm}, {z_start:.10e} -> {z_end:.10e} ({:.3}s); total calls {} improved {} ticks {:.3e} gain {:.4}",
                self.nodes,
                t0.elapsed().as_secs_f64(),
                st[0],
                st[1],
                st[2],
                st[3]
            );
        }
    }

    /// 自明な点 (HiGHS の trivial、SCIP の trivial・locks): 全部 0、全部下限、全部上限、lock の少ない側に寄せた点を
    /// 整数列の目標値にして固定・伝播し、連続部分は LP で解いて試す ([`Self::fix_and_propagate`])。
    pub(super) fn trivial(&mut self) -> bool {
        let p = self.p;
        let ints: Vec<usize> = (0..p.n).filter(|&j| p.is_int[j]).collect();
        if ints.is_empty() {
            return false;
        }
        let clamp0 = |lo: f64, up: f64, v: f64| v.clamp(lo, up);
        for kind in 0..4 {
            if self.time_up() {
                break;
            }
            let target: Vec<f64> = (0..p.n)
                .map(|j| {
                    let (lo, up) = (self.dom.lo[j], self.dom.up[j]);
                    let finite = |v: f64, alt: f64| if v.is_finite() { v } else { alt };
                    match kind {
                        0 => clamp0(lo, up, 0.0),
                        1 => finite(lo, clamp0(lo, up, 0.0)),
                        2 => finite(up, clamp0(lo, up, 0.0)),
                        _ => {
                            let (dl, ul) = self.locks[j];
                            if dl <= ul { finite(lo, clamp0(lo, up, 0.0)) } else { finite(up, clamp0(lo, up, 0.0)) }
                        }
                    }
                })
                .collect();
            if self.fix_and_propagate(&target, &ints) {
                if self.params.verbose && self.nodes <= 1 {
                    eprintln!("MIP:   trivial heuristic found a solution (kind {kind})");
                }
                return true;
            }
        }
        false
    }

    /// ZI round (Wallace 2010、HiGHS の ziRound の簡略版): LP 解の小数の整数列を、どの行も (今の点で) 破らない
    /// 範囲で動かせるなら、近い整数 (両方動かせれば目的値の良い方) へ動かす、を変化がなくなるまで繰り返す。
    /// 連続列は動かさない。全部整数になったら試す。
    pub(super) fn zi_round(&mut self, x: &[f64]) -> bool {
        self.hs_run("zi_round", |s| s.zi_round_hs(x))
    }

    fn zi_round_hs(&mut self, x: &[f64]) -> bool {
        // `ENOMOTO_MIP_TREEFAST` の `z` ([`super::solver::treefast`]): 行の活動量の配列をスレッドごとに使い回す (毎ノード作り直さない。値は同じ)
        if super::solver::treefast('z') {
            let mut act = ZI_ACT.with(|c| c.take());
            let r = self.zi_round_with(x, &mut act);
            ZI_ACT.with(|c| c.set(act));
            return r;
        }
        self.zi_round_with(x, &mut Vec::new())
    }

    /// [`Self::zi_round`] の本体 (`act` は作業用、中身は捨てる)
    fn zi_round_with(&mut self, x: &[f64], act: &mut Vec<f64>) -> bool {
        let p = self.p;
        // `ENOMOTO_MIP_ROOTLPRND`: 行の活動量の計算
        if self.rlr_spend(crate::ticks::LUM, (p.nnz + p.m + p.n) as u64) {
            return false;
        }
        let mut x = x.to_vec();
        act.clear();
        act.resize(p.m, 0.0);
        for (i, r) in p.rows.iter().enumerate() {
            act[i] = r.iter().map(|&(j, a)| a * x[j]).sum();
        }
        let tol = |b: f64| 1e-9 * (1.0 + b.abs());
        // [`crate::ticks::tickfill`] の `h`: 行の活動量の計算 (全部の非零) と、巡ごとの列の走査・分数の列の非零
        let fill = crate::ticks::tickfill('h');
        if fill {
            crate::ticks::add(crate::ticks::LUM, (p.nnz + p.m + p.n) as u64);
        }
        for _pass in 0..10 {
            // `ENOMOTO_MIP_ROOTLPRND`: 1 巡は多くても全部の非零
            if self.rlr_spend(crate::ticks::LUM, (p.nnz + p.n) as u64) {
                return false;
            }
            if fill {
                crate::ticks::add(crate::ticks::LUM, p.n as u64);
            }
            let mut changed = false;
            let mut nfrac = 0usize;
            for j in 0..p.n {
                if !p.is_int[j] {
                    continue;
                }
                let v = x[j];
                let (fl, ce) = ((v + FEASTOL).floor(), (v - FEASTOL).ceil());
                if fl >= ce {
                    continue; // 整数
                }
                nfrac += 1;
                if fill {
                    crate::ticks::add(crate::ticks::HEUR, p.cols[j].len() as u64);
                }
                // 上へ・下へ動かせる最大の幅 (列の境界と各行の余裕)
                let (mut up_max, mut down_max) = (self.dom.up[j] - v, v - self.dom.lo[j]);
                for &(i, a) in &p.cols[j] {
                    let (rl, ru) = (p.row_lo[i], p.row_up[i]);
                    if a > 0.0 {
                        up_max = up_max.min((ru - act[i] + tol(ru)) / a);
                        down_max = down_max.min((act[i] - rl + tol(rl)) / a);
                    } else {
                        up_max = up_max.min((act[i] - rl + tol(rl)) / (-a));
                        down_max = down_max.min((ru - act[i] + tol(ru)) / (-a));
                    }
                }
                let can_up = up_max >= ce - v - 1e-12;
                let can_down = down_max >= v - fl - 1e-12;
                let nv = match (can_up, can_down) {
                    (true, true) => {
                        if p.cost[j] * (ce - v) <= p.cost[j] * (fl - v) { ce } else { fl }
                    }
                    (true, false) => ce,
                    (false, true) => fl,
                    _ => continue,
                };
                let dv = nv - v;
                for &(i, a) in &p.cols[j] {
                    act[i] += a * dv;
                }
                x[j] = nv;
                nfrac -= 1;
                changed = true;
            }
            if nfrac == 0 {
                return self.try_incumbent(x);
            }
            if !changed {
                break;
            }
        }
        false
    }
}

/// [`ls_obj_step`] を [`super::localmip`] から使う。
pub(super) fn ls_obj_step_pub(p: &MipProblem, z: f64) -> f64 {
    ls_obj_step(p, z)
}

/// `ENOMOTO_MIP_MIXSLICE` (analysis/hybrid_20261202 12 節): FJ と Local-MIP を時分けする所 ([`fj_lmip_mix`]・
/// [`super::t1primal`]・[`super::prechain`]) で、Local-MIP の 1 切れを定数 (`ENOMOTO_T_MIP_FJ_MIX_SLICE`、0.2 秒) でなく直前の FJ の 1 回が
/// 使った秒にする (2 つの腕を同じ大きさの切れで交互に回す。配分の割合は今のまま)。T1PRIMAL・HYBRID の `l`・`r` の時分けも、
/// 最短の秒をやめ、直前の 1 回が使った秒だけ貯えがたまってから回す ([`super::hybrid::Bank`] と同じ形)。
/// **2026-12-03 に既定にした (`ENOMOTO_MIP_ROOTCAP_SMOOTH` と組、P の candp の「rcmix」、利用者の承認)。`0`・`off` で前の動き。
/// analysis/hybrid_20261202 30 節**
pub(super) fn mixslice_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_def!("ENOMOTO_MIP_MIXSLICE", "1").is_some())
}

/// FJ と Local-MIP + 連鎖の手に時間を分け合う探索 (`ENOMOTO_MIP_FJ_LMIP_MIX`、試作。並列の FJ のスレッドで使う)。
/// - FJ は 1 回 (種を変えた FJ2 を手間の上限まで) を単位、Local-MIP は `ENOMOTO_T_MIP_FJ_MIX_SLICE` (0.2) 秒ずつ続きから回す
///   ([`super::localmip::LocalMip`])。
/// - 使った時間の割合で次を決める: どちらも解がないうちは半々、解が出たら最良の解を出した方 (先導) に
///   `ENOMOTO_T_MIP_FJ_MIX_LEAD` (0.75)、もう一方に残り (探りの分)。もう一方が良い解を出せば先導が入れ替わる。
/// - FJ の解が Local-MIP の解より良ければ Local-MIP に渡し、そこから磨かせる (lift move と目的の行を締める探索)。
/// - 良くなった解は `on_sol` に渡す。`cap` 秒か `stop` まで回し、最良の解を返す。
pub(super) fn fj_lmip_mix(p: &MipProblem, lo: &[f64], up: &[f64], cap: f64, seed: u64, stop: &std::sync::atomic::AtomicBool, on_sol: &dyn Fn(&[f64])) -> Option<Vec<f64>> {
    use std::sync::atomic::Ordering;
    // 時計 (秒): 壁時計、試作 `ENOMOTO_MIP_TICKS` の `j` ([`crate::ticks::vclock`]) なら手間。`c0` からの経過で比べる
    let t0 = Instant::now();
    let c0 = crate::ticks::clock_secs(t0);
    let now = || crate::ticks::clock_secs(t0) - c0;
    let t_end = cap.max(0.0);
    super::fj::SKIP_REPAIR_ON_STOP.with(|c| c.set(true));
    let slice = tunable!("ENOMOTO_T_MIP_FJ_MIX_SLICE", 0.2, f64).max(0.01);
    let lead = tunable!("ENOMOTO_T_MIP_FJ_MIX_LEAD", 0.75, f64).clamp(0.0, 1.0);
    let mut lm = super::localmip::LocalMip::new(p, lo, up, seed ^ 0x6A09_E667_F3BC_C909, !super::lsboost('n'));
    let (mut t_fj, mut t_lm) = (0.0f64, 0.0f64);
    let mut best: Option<(f64, Vec<f64>)> = None;
    // 先導: 0 = なし、1 = FJ、2 = Local-MIP
    let mut leader = 0u8;
    let (mut n_fj, mut n_lm, mut wins) = (0u64, 0u64, [0u64; 3]);
    let mut k = 0u64;
    let mut first: Option<(f64, u8)> = None;
    // `FJ_NOSOL_CAP` があれば、解がない間はその秒数まで続ける
    let ext = FJ_NOSOL_CAP.with(|c| c.get());
    let t_ext = ext.max(cap.max(0.0));
    // `ENOMOTO_MIP_FJ_NOSOL_EXTEND=2`: 主のスレッドの暫定解が FJ のスレッドの解だけなら、解があっても同じ秒数まで続ける
    // (Local-MIP の改善を根のカットのループの終わりまで)
    let ext_all = env_def!("ENOMOTO_MIP_FJ_NOSOL_EXTEND", "2") == Some("2");
    let end_now = |b: &Option<(f64, Vec<f64>)>| if (b.is_none() || ext_all) && !main_has_incumbent() { t_ext } else { t_end };
    // 試作 `ENOMOTO_MIP_LSUNIFY` (analysis/lsunify_20261209): FJ と Local-MIP を 1 つの点・1 組の重みで回す形に置き換える
    if super::lsunify::on() {
        let r = super::lsunify::mix(p, lo, up, seed, stop, on_sol, &now, &|has: bool| if (!has || ext_all) && !main_has_incumbent() { t_ext } else { t_end });
        super::fj::SKIP_REPAIR_ON_STOP.with(|c| c.set(false));
        return r;
    }
    let stall = MIX_STALL.with(|c| c.get());
    let mut t_imp = 0.0f64;
    let mut stalled = false;
    // `LSBOOST` の `g`: 主の暫定解 (RENS・RINS などの解も含む全体の最良) が Local-MIP の最良より良ければ、Local-MIP をそこから続ける
    // ([`super::localmip::LocalMip::inject`]: 受け取った解を最良にし、目的の行を締めて探し直す。以後のやり直しもその解から)
    // 試作 `ENOMOTO_MIP_GSHARE` の `f` も、主の暫定解を同じ箱で受け取る (暫定解の更新を Local-MIP に渡す)
    let main_inc = if super::lsboost('g') || super::solver::gshare('f') { FJ_MAIN_INC.with(|f| f.borrow().clone()) } else { None };
    let (mut main_ver, mut n_inj) = (0u64, 0u64);
    // 試作 `ENOMOTO_MIP_GSHARE` の `f`: 主の大域的な境界 ([`FJ_GBOX`]) と重ねた FJ の範囲。版が変わったときだけ重ね直す。大域的な境界は
    // 打ち切り値より良い解をどれも残すので、FJ が見つける良い解は外さない (締めた範囲は FJ の 1 回ごとの始めにだけ使う。Local-MIP は
    // 範囲を変える口がないので、暫定解の受け取りだけ)
    let gbox = FJ_GBOX.with(|f| f.borrow().clone()).filter(|b| b.lock().map_or(false, |g| g.1.len() == p.n));
    let (mut glo, mut gup, mut gver) = (lo.to_vec(), up.to_vec(), 0u64);
    // 効いたかの数 (計測の印): [重ねた版の数, 最後に重ねたときに元より狭まった列の数, 狭めた範囲で回した FJ の回数, そのうち解が良くなった回数]
    let mut gstat = [0u64; 4];
    let mut last_boxed = false;
    // `MIXSLICE`: 直前の FJ の 1 回が使った秒 (Local-MIP の 1 切れにする)
    let (mixs, mut last_fj) = (mixslice_on(), None::<f64>);
    // 試作 `ENOMOTO_MIP_BLOCKLNS` ([`super::blocklns`]): 3 本目の腕 (行の塊に沿った違反を許す大近傍探索)。初めて回すときに塊を作る。
    // 腕の取り分は、どの腕にも解がないうちは 1/3 ずつ、解が出たら先導に `lead`、ほかの 2 本に残りを半分ずつ。取り分 × 合計の秒 − 使った秒
    // (足りない分) が最も大きい腕を回す。切ってあれば今までと同じ 2 本の形
    let blk_on = super::blocklns::on();
    let mut blk: Option<super::blocklns::BlockLns> = None;
    let mut blk_dead = !blk_on;
    let (mut t_blk, mut n_blk) = (0.0f64, 0u64);
    while now() < end_now(&best) && !stop.load(Ordering::Relaxed) {
        // `MIX_STALL` (`ENOMOTO_MIP_T1MIX`): 最後の改善からその秒数、良い解が出なければ打ち切る
        if stall > 0.0 && now() - t_imp >= stall {
            stalled = true;
            break;
        }
        let t_end = end_now(&best);
        let lm_share = match leader {
            0 => 0.5,
            2 => lead,
            _ => 1.0 - lead,
        };
        let lm_alive = lm.as_ref().is_some_and(|l| !l.done);
        // 塊の腕の取り分と、足りない分 (秒)
        let (s_blk, blk_due) = if blk_on {
            let sh = |a: u8| match leader {
                0 => 1.0 / 3.0,
                w if w == a => lead,
                _ => 0.5 * (1.0 - lead),
            };
            let tot = t_fj + t_lm + t_blk;
            (sh(3), sh(3) * tot - t_blk)
        } else {
            (0.0, 0.0)
        };
        let arm: u8 = if blk_on {
            let sh = |a: u8| match leader {
                0 => 1.0 / 3.0,
                w if w == a => lead,
                _ => 0.5 * (1.0 - lead),
            };
            let tot = t_fj + t_lm + t_blk;
            let mut a = 1u8;
            let mut d = sh(1) * tot - t_fj;
            if lm_alive && sh(2) * tot - t_lm > d + 1e-9 {
                a = 2;
                d = sh(2) * tot - t_lm;
            }
            if !blk_dead && blk_due > d + 1e-9 {
                a = 3;
            }
            a
        } else if lm_alive && t_lm < lm_share * (t_fj + t_lm) - 1e-9 {
            2
        } else {
            1
        };
        let use_lm = arm == 2;
        let t = now();
        // 腕の取り分と次の区切りの長さは、休んだ秒を除いて数える ([`super::fj::held_since`]。手間の時計は休んでいる間は進まない)
        let held0 = super::fj::held_base();
        let used = |t: f64| (now() - t - if crate::ticks::vclock() { 0.0 } else { super::fj::held_since(held0).as_secs_f64() }).max(0.0);
        if use_lm {
            if let (Some((bx, d)), Some(l)) = (main_inc.as_ref(), lm.as_mut()) {
                let x = {
                    let g = bx.lock().unwrap();
                    (g.0 != main_ver && !g.1.is_empty()).then(|| {
                        main_ver = g.0;
                        match d {
                            Some(d) => g.1.iter().zip(d.iter()).map(|(v, s)| v / s).collect::<Vec<f64>>(),
                            None => g.1.clone(),
                        }
                    })
                };
                if let Some(x) = x {
                    if l.inject(&x) {
                        n_inj += 1;
                    }
                }
            }
        }
        let got: Option<Vec<f64>> = if arm == 3 {
            // 塊の腕: 初めて回すときに塊を作り、違反の段では Local-MIP の今の点を出発点にする (止まっていて、Local-MIP の点の違反行が
            // より少なければそこへ移る)。1 回はサブ MIP 1 本で、時間の上限は足りない分 (少なくとも Local-MIP の 1 切れ)
            if blk.is_none() {
                blk = super::blocklns::BlockLns::new(std::borrow::Cow::Borrowed(p), lo, up, seed ^ 0xB10C_4C45_5F4C_4E53);
                match blk.as_mut() {
                    None => blk_dead = true,
                    Some(b) => {
                        if let Some((_, bx)) = best.as_ref() {
                            b.offer_solution(bx);
                        }
                    }
                }
            }
            let r = match blk.as_mut() {
                Some(b) => {
                    if b.best.is_none() {
                        if let Some(l) = lm.as_ref() {
                            let (xl, nv) = l.point();
                            if !b.has_point() || (b.stalled() && nv < b.nviol()) {
                                b.set_point(xl);
                            }
                        }
                    }
                    let sl = if mixs { last_fj.unwrap_or(slice) } else { slice };
                    let secs = blk_due.max(sl).min((t_end - t).max(0.0));
                    let (f, mv) = b.step(secs, seed.wrapping_add(n_blk.wrapping_mul(0xD1B5_4A32_D192_ED03)));
                    if mv.is_none() {
                        blk_dead = true;
                    }
                    f
                }
                None => None,
            };
            let _ = s_blk;
            t_blk += used(t);
            n_blk += 1;
            r
        } else if use_lm {
            let l = lm.as_mut().unwrap();
            let before = l.best_obj();
            let sl = if mixs { last_fj.unwrap_or(slice) } else { slice };
            // 秒のまま渡す (手間の時計 ([`crate::ticks::vclock`]) なら秒をそのまま手間にする。`Instant` の締め切りから手間を逆算すると、
            // 壁時計の数 ns のずれで止まる点が変わり、PRECHAIN L の 1 スレッドの窓で timtab1 1T がずれた。壁時計なら前と同じ)
            l.run_secs(sl.min((t_end - t).max(0.0)), Some(stop), &|_| {});
            t_lm += used(t);
            n_lm += 1;
            if l.best_obj() < before { l.res.best.clone() } else { None }
        } else {
            let left = (t_end - t).max(0.0);
            if let Some(b) = gbox.as_ref() {
                if let Ok(g) = b.lock() {
                    if g.0 != gver {
                        gver = g.0;
                        gstat[0] += 1;
                        for j in 0..p.n {
                            let (l, u) = (lo[j].max(g.1[j]), up[j].min(g.2[j]));
                            // 食い違う列 (前処理の固定と対称性の固定など) は元の範囲のまま
                            if l <= u {
                                glo[j] = l;
                                gup[j] = u;
                            }
                        }
                        gstat[1] = (0..p.n).filter(|&j| glo[j] > lo[j] || gup[j] < up[j]).count() as u64;
                    }
                }
            }
            last_boxed = gstat[1] > 0;
            gstat[2] += last_boxed as u64;
            let r = super::fj::fj2_search(p, &glo, &gup, left, seed.wrapping_add(k.wrapping_mul(0x9E37_79B9_7F4A_7C15)), Some(stop));
            k += 1;
            t_fj += used(t);
            last_fj = Some(used(t));
            n_fj += 1;
            r
        };
        if let Some(mut x) = got {
            // 試作 `ENOMOTO_MIP_ROWSYMH` の `h` ([`super::rowsym::improve_point`]): 列の空間が行だけの群 G_row と同じなら、出た解に入れ替えを
            // 施して良い代表に寄せる。良くなった解は暫定解に出し、Local-MIP の始点にもする (局所解から抜ける一歩)
            let mut swapped = false;
            if super::rowsym::space_ok(p) {
                if let Some(y) = super::rowsym::improve_point(p, &x) {
                    x = y;
                    swapped = true;
                }
            }
            let z = p.objective(&x);
            if best.as_ref().is_none_or(|(bz, _)| super::solver::better_obj(z, *bz, *bz)) {
                let who = arm;
                leader = who;
                wins[(who - 1) as usize] += 1;
                if who == 1 && last_boxed {
                    gstat[3] += 1;
                }
                first.get_or_insert((now(), who));
                on_sol(&x);
                t_imp = now();
                if who != 3 {
                    if let Some(b) = blk.as_mut() {
                        b.offer_solution(&x);
                    }
                }
                if !use_lm || swapped {
                    if let Some(l) = lm.as_mut() {
                        l.inject(&x);
                    }
                }
                best = Some((z, x));
            }
        }
        // 何も回せない (Local-MIP が終わり、FJ の時間も尽きた) なら抜ける
        if lm.as_ref().is_none_or(|l| l.done) && t_end - now() < 1e-3 {
            break;
        }
    }
    if let Some(l) = lm.as_ref() {
        super::fjstall::set_last(l.res.least_viol, l.res.viol_step, l.res.steps);
    }
    if gbox.is_some() {
        eprintln!(
            "MIP: GSHARE f: global bound versions applied {}, columns narrowed {}, FJ runs on the narrowed box {} (improvements {}), main incumbents injected {n_inj}",
            gstat[0], gstat[1], gstat[2], gstat[3]
        );
    }
    if env_str!("ENOMOTO_MIP_FJ_DEBUG").is_some() {
        eprintln!(
            "MIP:   FJ/Local-MIP mix: FJ {n_fj} runs {t_fj:.2}s ({} improvements), Local-MIP {n_lm} slices {t_lm:.2}s ({} improvements, least violated rows {}), leader {}, first {:?}, best {}, last improvement {t_imp:.2}s, stalled {stalled}, main incumbents injected {n_inj} (wall {:.2}s, ticks {:.2}s)",
            wins[0],
            wins[1],
            lm.as_ref().map_or(usize::MAX, |l| l.res.least_viol),
            ["none", "FJ", "Local-MIP", "BLOCKLNS"][leader as usize],
            first.map(|(t, w)| (format!("{t:.2}s"), ["none", "FJ", "Local-MIP", "BLOCKLNS"][w as usize])),
            best.as_ref().map_or("none".to_string(), |b| format!("{:.6e}", b.0)),
            t0.elapsed().as_secs_f64(),
            crate::ticks::total() * 1e-9 - if crate::ticks::vclock() { c0 } else { 0.0 }
        );
    }
    if blk_on {
        eprintln!(
            "BLOCKLNS (FJ thread): {n_blk} moves {t_blk:.2}s, solutions {} (first {:?}), FJ {t_fj:.2}s, Local-MIP {t_lm:.2}s, best {}, blocks {}",
            wins[2],
            first.filter(|f| f.1 == 3).map(|f| (f.0 * 100.0).round() / 100.0),
            best.as_ref().map_or("none".to_string(), |b| format!("{:.6e}", b.0)),
            blk.as_ref().map_or("none".to_string(), |b| format!("events {} resources {}", b.blocks.n_event, b.blocks.n_resource))
        );
        super::blocklns::summary("FJ thread");
    }
    super::fj::SKIP_REPAIR_ON_STOP.with(|c| c.set(false));
    best.map(|b| b.1)
}

/// 診断用 `ENOMOTO_MIP_FRAG_DIAG` (analysis/fragility_20261105): サブ MIP・ALNS の 1 行の記録を出すか。
pub(super) fn frag_diag() -> bool {
    env_str!("ENOMOTO_MIP_FRAG_DIAG").is_some()
}

/// [`frag_diag`] の時刻の基準 (最初に呼んだとき。前処理の始めに呼ぶ)。
pub(super) fn frag_t0() -> Instant {
    static T0: std::sync::OnceLock<Instant> = std::sync::OnceLock::new();
    *T0.get_or_init(Instant::now)
}

/// `ENOMOTO_MIP_SUBA_RATE=<文字の並び>` (試作、既定では使わない。analysis/submip_impr_20261106/A.md): RENS・RINS の固定率を HiGHS の
/// `determineTargetFixingRate` (初期 0.6、実行不能だった固定率の平均の 0.9 倍を上の端、解を見つけた固定率の平均の 0.9〜1.1 倍を含む範囲の乱数。
/// [`Solver::target_fix_rate`]) で決める。今の既定は RENS が LP 解で整数値の列を全部、RINS が一致する列を全部固定する
/// (physiciansched6-2 の根の RINS は固定率 0.88 で 0.2 秒で実行不能、0.68〜0.71 なら最適解を出す)。
/// - `i`: 外側の根の RINS (`ENOMOTO_MIP_SUBMIP_HIGHS` の `i` の形) の一致する列の固定を目標の固定率で止める。サブ MIP が実行不能なら
///   (近傍に打ち切り値より良い解がない)、達した固定率の半分 (0.25 以上) を目標に `ENOMOTO_T_MIP_SUBA_RATE_TRIES` (1) 回やり直す (HiGHS の RINS の retry)
/// - `t`: 木の中の RINS (ALNS の腕) にも `i` と同じ止め方をする (やり直しはしない)
/// - `n`: 外側の根の RENS (全部固定の形) を目標の固定率で止める ([`Solver::fix_cap_on`])
/// - `z`: 暫定解のない根の RENS (ダイビング式、既定の目標 0.8) の目標を [`Solver::target_fix_rate`] にする
/// 値 `1` は `inz`。固定率とその結果は RENS・RINS で共通の記録 ([`Solver::note_fix_rate`]) に入れる
pub(super) fn suba_rate(c: char) -> bool {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    let v = V.get_or_init(|| env_str!("ENOMOTO_MIP_SUBA_RATE").map_or(String::new(), |v| if v == "1" { "inz".to_string() } else { v.to_string() }));
    v.contains(c)
}

/// `ENOMOTO_MIP_HEUR4=<文字の並び>` (試作、群 4 の解探し、analysis/vsscip_slow_20261118/heur4/、既定では使わない)
/// - `r`: 外側の根の SUBFIX の RENS (ダイブ) が解を出しても暫定解と根の LP の値の差が `ENOMOTO_T_MIP_HEUR4_RENS_GAP` (1e-6) を超えるなら、
///   既定の RENS (LP で整数値の列を全部固定) も 1 回回す ([`Solver::rens`])
///   - `o`: `r` で足す RENS は成果連動の打ち切り (`ENOMOTO_MIP_NO_SUBMIP_OUTCOME_STOP`) を使わない (neos-1171448 種 4 では 50 ノードで止まり −239 だった)
pub(super) fn heur4_on(c: char) -> bool {
    env_str!("ENOMOTO_MIP_HEUR4").is_some_and(|v| v.contains(c))
}

thread_local! {
    /// 試作 `ENOMOTO_MIP_HEUR4` の `o`: 今解くサブ MIP を成果連動で打ち切らない
    static HEUR4_NO_OUTCOME: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// `ENOMOTO_MIP_S1_RINSWIDE=k` (試作、[`Solver::rins`]): 根の RINS が短く空振りしたときのやり直しの回数 (0 なら使わない)
pub(super) fn rins_wide() -> usize {
    static V: std::sync::OnceLock<usize> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_S1_RINSWIDE").map_or(0, |v| v.parse::<usize>().unwrap_or(2)))
}

thread_local! {
    /// `ENOMOTO_MIP_S1_RINSWIDE` のやり直しで外す固定の割合 ([`Solver::rins_inner`])
    static RINS_DROP: std::cell::Cell<f64> = const { std::cell::Cell::new(0.0) };
    /// `ENOMOTO_MIP_ROBUST_LNSFREQ` (試作): Mutation の固定の割合 (スレッドごと。最初は `ENOMOTO_T_MIP_MUTATION_RATE`)
    static ROBUST_MUT_RATE: std::cell::Cell<Option<f64>> = const { std::cell::Cell::new(None) };
}

/// 行 `lo <= a <= up` の違反量。許容誤差は [`super::problem::MipProblem::is_feasible`] (`1e-6 + 1e-9 |b|`) より少し狭い
/// `0.5e-6 + 1e-10 |b|` (Local-MIP の `viol_at` と同じ。違反 0 とした点が `is_feasible` で落ちないように)。`ENOMOTO_MIP_UNIFY_FIX` の `f`
#[inline]
fn viol_narrow(a: f64, lo: f64, up: f64) -> f64 {
    if a > up + 0.5 * FEASTOL + 1e-10 * up.abs() {
        a - up
    } else if a < lo - 0.5 * FEASTOL - 1e-10 * lo.abs() {
        lo - a
    } else {
        0.0
    }
}

/// 試作 `ENOMOTO_MIP_INFRINS` (既定では使わない、analysis/survey_20261202 の案 3。Gurobi 13 の「実行不能な点から始める RINS」):
/// 外側の根で Feasibility Pump が解を出さずに終わったら、LP 解にいちばん近かった丸めの点を、暫定解の代わりに根の RINS の相手にする
pub(crate) fn infrins_on() -> bool {
    env_str!("ENOMOTO_MIP_INFRINS").is_some()
}

/// 試作 `ENOMOTO_MIP_SUBOUTER` (既定は切): 外側の根の RENS・RINS のサブ MIP を外側の求解と同じ形で解く ([`super::solver::MipParams::sub_outer`])。
/// 値は `1` か文字の並び (`0` で切る)
pub(crate) fn subouter_on() -> bool {
    env_str!("ENOMOTO_MIP_SUBOUTER").is_some_and(|v| v != "0")
}

/// 試作 `ENOMOTO_MIP_NESTHS` の `r`・`b` ([`super::solver::nesths`]): 枠を延ばした根の被約費用のサブ MIP (深さ 1) が解を出したときに呼ぶ。
/// 最初の解までの手間を覚え、`b` なら期限を延ばす前に戻す (もう過ぎていれば今)。延ばした枠の外では何もしない
pub(crate) fn nesths_found() {
    let (t0, back, tf) = NESTHS_EXT.with(|c| c.get());
    if t0 > 0.0 && SUBMIP_DEPTH.with(|d| d.get()) == 1 {
        let now = crate::ticks::total();
        if tf == 0.0 {
            NESTHS_EXT.with(|c| c.set((t0, back, now - t0)));
        }
        if super::solver::nesths('b') {
            crate::ticks::lower_deadline(back.max(now));
        }
    }
}

/// 試作 `ENOMOTO_MIP_SUBOUTER` (hsfast.md の 12.6 節): 外側の形の段で暫定解が良くなったら、手間の期限を今 + `E_d` まで延ばす
/// (段に入る前の期限は越えない)。段の外では何もしない
pub(crate) fn subouter_extend() {
    let (e_d, cap) = SUBOUTER_EXT.with(|c| c.get());
    if e_d > 0.0 {
        crate::ticks::raise_deadline((crate::ticks::total() + e_d).min(cap));
    }
}

#[cfg(test)]
mod fj_old_tests {
    use super::*;

    /// 違反した行に動かせる列が 1 つもないとき、[`fj_search_old`] は秒の上限を待たずに抜ける (前は手間を数えないまま空回りした)。
    /// ほかの行に動かせる列があっても、違反した行がそれを含まなければ同じ
    #[test]
    fn fj_search_old_stops_when_no_violated_row_can_move() {
        // x0 は 1 に固定で x0 <= 0 を破る。x1 は動けるが、x1 の行は守られている
        let p = MipProblem::from_rows(vec![1.0, 0.0], vec![1.0, 5.0], vec![1.0, 1.0], 0.0, 1.0, vec![true, true], vec![vec![(0, 1.0)], vec![(1, 1.0)]], vec![f64::NEG_INFINITY, f64::NEG_INFINITY], vec![0.0, 3.0]);
        let t = Instant::now();
        assert!(fj_search_old(&p, &p.col_lo, &p.col_up, 100_000, 60.0, 1, None).is_none());
        assert!(t.elapsed().as_secs_f64() < 30.0, "秒の上限まで回った");
    }

    /// 動かせる列があれば、これまでどおり実行可能な点を見つける
    #[test]
    fn fj_search_old_still_finds_a_point() {
        let p = MipProblem::from_rows(vec![0.0; 2], vec![5.0; 2], vec![1.0, 1.0], 0.0, 1.0, vec![true, true], vec![vec![(0, 1.0), (1, 1.0)]], vec![7.0], vec![f64::INFINITY]);
        let x = fj_search_old(&p, &p.col_lo, &p.col_up, 100_000, 60.0, 1, None).expect("解がある");
        assert!(p.is_feasible(&x, 1e-9));
    }
}
