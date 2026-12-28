//! `ENOMOTO_MIP_ALNS` (2026-11-27 から既定 `1b`、2026-11-30 から `1bi`。`=0`・`off` で以前の木の大近傍探索 (6 本の腕) に戻る。analysis/alns_20261126/README.md): OR-Tools CP-SAT の「難しさを自動で合わせる大近傍探索」
//! (ortools/sat/cp_model_lns.{h,cc}、ortools/util/adaptative_parameter_value.h) を、木の大近傍探索 ([`Solver::alns`]) の中で使う。
//!
//! - 近傍 3 本: `rins` (LP 解と暫定解の違う整数列を先に外す)、`random` (乱数)、`graph` (制約グラフで近い整数列、目的に効く列から幅優先)。
//!   どれも外す整数列の数 = ⌈d × 動ける整数列の数⌉ で、外さない整数列は暫定解の値に固定する (連続列は元の境界のまま)。
//! - 難しさ d (近傍ごと): CP-SAT の `AdaptiveParameterValue` の移植。初め 0.5、サブ MIP を解き切った (最適・実行不能) ら Increase、
//!   時間・ノードの上限で止まったら Decrease。係数 f = 1 + 1/√(変更回数 + 1) の乗算で、新しい閾値はない。上げ下げが d と 1 − d で
//!   対称なので、成功と失敗が釣り合う所 (成功率 50%: 二値の結果が最も不確かで、1 回の試行から得る情報が最も多い所) に落ち着く。
//! - 選び方: CP-SAT の `GetUCBScore` と同じ UCB1 (10 回までは無限大、以後 平均利得 + √(2 ln N / n))。利得 = 相対改善 /
//!   (1 + 決定的な時間 (tick 秒))。100 回までは単純平均、以後は 0.9 / 0.1 の指数平均。
//! - 呼ぶ時期・予算 (`ENOMOTO_T_MIP_LNS_FREQ`・`LNS_TIME_*`・HEUR_ADAPT など) と、4 スレッドのヒューリスティクス役 (tid 3 の
//!   `heur_role_run`) は今の木の大近傍探索のものをそのまま使う (使う間は今の 6 本の腕の代わりにこの 3 本を使う)。

use super::lp_api::MipLp;
use super::solver::{MipStatus, Solver};

/// 値 (付けなければ既定の `1bi`: 1 スレッドの予算 b を差分で積む形と、1 回を分ける形)。付けた値は既定に置き換わる (`=1` なら予算 b なし、
/// `=1b` なら 2026-11-30 より前の既定 (予算を「割合 × 全体の経過」で与える形))
fn val() -> Option<&'static str> {
    env_def!("ENOMOTO_MIP_ALNS", "1bi")
}

pub(crate) fn on() -> bool {
    val().is_some()
}

/// `b` (budget): 1 スレッドの木の大近傍探索の割合を、ALNS-CP の効き目のシグモイドで決める ([`super::solver::Solver::alns_budget_frac`])
/// 試作 `ENOMOTO_MIP_ALNSSR` (既定は切、analysis/frac_20261226): 1 スレッドの木の大近傍探索の割合 ([`super::Solver::alns_budget_frac`]) の r_lns に
/// ALNS-CP の成功の割合 (改善した回 + 1)/(呼んだ回 + 2) を掛け、r_lns の窓の切り替えを「暫定解が変わった時」から「ALNS-CP が改善した時」に移す。
/// 率が測れない間 (r_lns と r_tree がどちらも 0) の割合も、真ん中 0.5 でなく同じ成功の割合にする。noswot では木の初めの 1 回の大きな改善が
/// 窓に残り、91 回で改善 1 回でも割合が 0.7 のままだった。上限 `ENOMOTO_T_MIP_HEUR_ROLE_FRAC` を外した形 (1.0) と組で確かめる
pub(crate) fn sr_on() -> bool {
    env_str!("ENOMOTO_MIP_ALNSSR").is_some()
}

/// 試作 `ENOMOTO_MIP_ALNSSR` の `t`: r_tree にも仮の 1 回を足し、木の Φ が減らない間に share が 1 に張り付かないようにする
pub(crate) fn sr_tree_prior() -> bool {
    env_str!("ENOMOTO_MIP_ALNSSR").is_some_and(|v| v.contains('t'))
}

/// 試作 `ENOMOTO_MIP_ALNSSR` の `s`: 両側 (r_lns・r_tree) に同じ大きさの仮の成果を 1 回ずつ足す (`t` より先に見る)
pub(crate) fn sr_sym_prior() -> bool {
    env_str!("ENOMOTO_MIP_ALNSSR").is_some_and(|v| v.contains('s'))
}

/// 試作 `ENOMOTO_MIP_ALNSSR` の `z`: Φ と ALNS-CP の手柄で、主ギャップを割らない (暫定解 − 下界をそのまま使う。割る大きさは share で約分される)
pub(crate) fn sr_fixed_scale() -> bool {
    env_str!("ENOMOTO_MIP_ALNSSR").is_some_and(|v| v.contains('z'))
}

/// 試作 `ENOMOTO_MIP_ALNSSR` の `l`: 成果を直前の Φ に対する割合の対数で数える (`z`・`s`・`t` より先に見る)
pub(crate) fn sr_log() -> bool {
    env_str!("ENOMOTO_MIP_ALNSSR").is_some_and(|v| v.contains('l'))
}

/// 試作 `ENOMOTO_MIP_ALNSWIN` (既定は切、analysis/smallnode_20261228): 1 スレッドの木の大近傍探索の割合 ([`super::Solver::alns_budget_frac`]) が、
/// 成果のないまま続いても下がりきらない 2 つの理由を、文字で 1 つずつ外す。
/// - `w`: r_lns の窓を「暫定解が変わった時」でなく「ALNS-CP が改善した時」に切り替える (木が解を出しても大近傍探索の失敗を忘れない)。
///   `ENOMOTO_MIP_ALNSSR` と違い、成功の割合は掛けない
/// - `n`: 仮の 1 回の成果と下限 `ENOMOTO_T_MIP_LNS_TIME_MIN` をなくす (成果がなければ割合は 0)。二度と測れなくならないように、
///   木の手間が前に呼んだ時の 2 倍になったら、1 回の下限 (`ENOMOTO_T_MIP_LNS_CALL_MIN`) だけ試す。初めの試しは、その 1 回が木の手間の
///   割合の上限 (`ENOMOTO_T_MIP_HEUR_ROLE_FRAC`) に収まる時。試しの合計は log2 (木の手間) でしか増えない。試しの手間は貯えから引かない
pub(crate) fn win(c: char) -> bool {
    env_str!("ENOMOTO_MIP_ALNSWIN").is_some_and(|v| v.contains(c))
}

pub(crate) fn budget_on() -> bool {
    val().is_some_and(|v| v.contains('b'))
}

/// `i` (2026-11-30 に既定化、`ENOMOTO_MIP_ALNS=1b` で前の形。analysis/whyoff_20261130 2.2・5 節): `b` の割合を「割合 × この求解の全体の経過」で一度に与えず、ノードごとに
/// 手間の経過の差分に掛けて積む (`HEUR_ADAPT` の `heur_adapt_extra` と同じ形)。割合が改善の直後に跳ね上がると、それまでの経過の全体に
/// 高い割合が掛かって予算がまとめて出る (rococoC10-001000 の 1 スレッド: 100 秒の窓で 76〜84 秒を ALNS-CP に使い、改善 0〜3 回)。新しい閾値はない
pub(crate) fn budget_integrate() -> bool {
    budget_on() && val().is_some_and(|v| v.contains('i'))
}

/// 1 回の呼び出しの手間の期限を `ENOMOTO_T_MIP_LNS_CALL_MIN` ずつに分けて近傍を続ける ([`super::solver::Solver::alns`])。
/// 既定は分ける。値に `w` (whole) を含めば以前の 1 回 1 本
pub(crate) fn split_on() -> bool {
    !val().is_some_and(|v| v.contains('w'))
}

/// `ENOMOTO_MIP_ALNS_XO` (試作、既定では使わない。analysis/cuopt_20261202/README.md 5 節): cuOpt の解の集団と交叉 (diversity/) から取った 3 つ。
/// 値の文字で選ぶ (例 `cgp`)。どれも新しい閾値を置かない。
/// - `c`: 近傍 `xo` (交叉) を足す。暫定解と解のプールの 1 解 (暫定解と整数部が違う解から乱数で 1 つ) で値の違う整数列を先に外し、
///   足りない分を乱数で埋める (rins の LP 解をプールの解に替えたもの)。違う解がプールに無ければ乱数の近傍と同じになる。
/// - `g`: 近傍 `guide` を足す。1 つ前の暫定解と今の暫定解で値の違う整数列 (直前の改善で動いた列) を先に外す (cuOpt の guidance pool)。
///   1 つ前の暫定解が無ければ乱数の近傍と同じになる。
/// - `p`: 解のプールを crowding 型にする ([`Solver::pool_add`])。新しい解は、整数列のハミング距離が最も近い解より良ければその解と入れ替え、
///   そうでなければ空きがあれば入れ、満杯なら最悪の解より良いときだけ最悪と入れ替える。今は目的値の良い順の上位 10 個なので、
///   同じ谷の似た解でプールが埋まり、交叉の相手が暫定解とほとんど同じになりやすい。
/// 足した近傍の難しさ d・UCB は今の 3 本と同じ ([`Adaptive`]・[`AlnsCp::pick`])
pub(crate) fn xo() -> Option<&'static str> {
    env_str!("ENOMOTO_MIP_ALNS_XO")
}

pub(crate) fn xo_has(c: char) -> bool {
    xo().is_some_and(|v| v.contains(c))
}

/// `ENOMOTO_MIP_ALNS_CST` (試作、既定では使わない。analysis/cuopt_20261202/README.md 5 節、analysis/cpsatab_20261202/README.md 1 節):
/// CP-SAT の「制約で選ぶ近傍」(cp_model_lns.cc の RandomConstraintsGraphNeighborhoodGenerator・ConstraintGraphNeighborhoodGenerator) を足す。
/// 値の文字で選ぶ (例 `rg`)。どちらも外す整数列の数は今の 3 本と同じ ⌈d × 動ける整数列の数⌉ で、新しい閾値はない。
/// - `r`: 近傍 `rnd_cst`。行を乱数の順に並べ、行に出る動ける整数列を (行の中も乱数の順に) 外す列が足りるまで足す。
/// - `g`: 近傍 `graph_cst`。乱数で選んだ行から、行 → その行の列 → その列の出る行 → … と行と列を交互に幅優先でたどり (各段は乱数の順)、
///   たどった行の動ける整数列を足りるまで足す。今の `graph` (目的の列から始め、列の近さで選ぶ) の行を起点にした版。
/// CP-SAT の `graph_arc` (回路の制約の弧) は MIP に当たる制約がないので作らない。`graph_dec` は `g` とほぼ同じたどり方なので、まず `g` で見る
pub(crate) fn cst_has(c: char) -> bool {
    env_str!("ENOMOTO_MIP_ALNS_CST").is_some_and(|v| v.contains(c))
}

/// `ENOMOTO_MIP_ALNS_HINT` (試作、既定では使わない。analysis/cpsatab_20261202/README.md 3 節の案 2): CP-SAT の LNS が基の解をヒントとして
/// 部分問題に渡すのに倣い、ALNS-CP のサブ MIP に暫定解を渡す。外さない整数列は暫定解に固定しているので暫定解は部分問題でも実行可能だが、
/// 打ち切り値で切られるので暫定解にはならない。サブ MIP の根 (サブ MIP では FJ を回さない) で、その点から FJ2 を 1 回回して
/// 目的を良くする手を探す ([`super::solver::FJ_HINT`])。FJ2 の時間の上限は外側の根の FJ と同じ式 (サブ MIP の時間の上限の 5%、最大 5 秒) で、新しい閾値はない
pub(crate) fn hint_on() -> bool {
    env_str!("ENOMOTO_MIP_ALNS_HINT").is_some_and(|v| v != "0" && v != "off")
}

/// `ENOMOTO_MIP_ALNS_HINT` の回数 (サブ MIP の根で FJ2 を回した回数, 打ち切り値より良い解を受け入れた回数)。[`summary`] で出す
pub(crate) static HINT_STATS: [std::sync::atomic::AtomicU64; 2] = [std::sync::atomic::AtomicU64::new(0), std::sync::atomic::AtomicU64::new(0)];

/// `ENOMOTO_MIP_ALNS_ARMS` (2026-12-20 に利用者の判断で既定化: 既定は `0` (足す腕なし、いつもの 3 本だけ)。
/// 試しの段 (呼んだ回数が 10 回以下の腕) は、文字によらずいつも巡回 ([`AlnsCp::pick_ok`])。
/// 根拠は analysis/alnsarm_recheck_20261219/README.md (69 問 × 種 1・2 × 1T/4T で `0` / `cdp` の時間比 0.980、解けた数 223 → 224、
/// neos-911970 が 1T で 2〜5 倍速い)。`cdp` などの文字を渡すと腕を使う。2026-12-14〜12-19 は既定 `cd`→`cdp` だった。
/// analysis/alnsarm_20261213/README.md §4): 以前の木の大近傍探索の 6 本の腕のうち、コードはあるが使われていなかった近傍を、
/// ALNS-CP の近傍として同じ難しさ d と UCB で選ばせる。値の文字で選ぶ (例 `cdm`)。既定化は 55 組 × 種 1・2 × 1T/4T で
/// 勝ち負けが cd に少し良く (1T 18 / 13、4T 20 / 12)、primal integral はほぼ同じだったことによる (利用者の判断)。
/// - `c`: 近傍 `crossover` (SCIP の heur_crossover、[`Solver::crossover`])。暫定解と解のプールの 2 解 (暫定解以外から乱数で) で値の
///   そろわない整数列を先に外し、足りない分を乱数で埋める。外す数は ⌈d × 動ける整数列の数⌉ (今の 3 本と同じ)。`xo` (プールの 1 解) の 3 解版
/// - `d`: 近傍 `dins` ([`Solver::dins`])。暫定解と LP 解の差 |inc − x| の大きい整数列から順に ⌈d × 動ける整数列の数⌉ 個を外し、外した列は
///   DINS と同じく暫定解 ± max(差, 1) の範囲 (切り上げ・切り捨て) に締める (差が 0 の列も外したら ±1 は動ける)
/// - `m`: 近傍 `mutation` (SCIP の heur_mutation、[`Solver::mutation`])。乱数で選んだ ⌈d × 動ける整数列の数⌉ 個を外す。形は `random` と
///   同じだが、d と UCB の状態を別に持つ (依頼のとおり本数を絞らない)
///
/// - `b` (試作、既定では使わない。analysis/structheur_20261218 の優先順 3、HEAD5 の依頼 2026-12-18): 近傍 `bigm` ([`bigm_rows`])。
///   大 M の離接の行 (2 値 1 本と、係数の和が 0 の非 2 値 2 本の 3 本の行) の 2 値を、同じ非 2 値の列でつながる塊として幅優先で
///   ⌈d × 大 M の行の動ける 2 値の数⌉ 本外す。大 M の行の 2 値でない動ける整数列 (時刻など) も全部外し、ほかの整数列は暫定解に固定する
///   (連続列は元の境界のまま。どちらもサブ MIP の LP で直す)。
///   外した 2 値を反転した点を、サブ MIP の根の FJ2 の出発点として渡す (`SUBMIP_HINT`)。大 M の行がなければ作らない (UCB の候補から外れる)
///
/// local branching・proximity search の近傍 (以前の `l`・`p`) は 90 問の計測でほぼ改善しなかったので消した
/// (analysis/alnsarm_20261213/README.md §3)。
pub(crate) fn arms_has(c: char) -> bool {
    env_def!("ENOMOTO_MIP_ALNS_ARMS", "0").is_some_and(|v| v.contains(c))
}

/// 試作 `ENOMOTO_MIP_ALNSROT=1` (既定は切。analysis/alnsrot_20261228、HEAD5 の依頼): UCB と「10 回以下は試しの段」の決め打ちをなくし、
/// ずっと巡回 (呼んだ回数 ÷ 重み の一番少ない腕) で選ぶ。平均の利得 (1e-5〜1e-3) に比べて UCB の探索の項 (100 回の後でも 0.3 ほど) が
/// ずっと大きく、UCB は実際には均等割りにしかなっていない (analysis/alnsarms_20261226/README.md) ため
fn rot_on() -> bool {
    env_def!("ENOMOTO_MIP_ALNSROT", "0").is_some_and(|v| v == "1")
}

/// 近傍 `k` を使うか (0〜2 はいつも、3 は `xo`、4 は `guide`、5 は `rnd_cst`、6 は `graph_cst`、7〜9 は `ENOMOTO_MIP_ALNS_ARMS` の `c` `d` `m`、
/// 10 は同じく `k` (試作 `LCGNBR`、[`super::lcgnbr`])、11 は空き (試作 `ENOMOTO_MIP_FACLNS` (施設の開閉) の番号。効かずに 2026-12-18 に消した、analysis/structheur_20261218/faclns/README.md)、12 は `ENOMOTO_MIP_ALNS_ARMS` の `b` (試作 `bigm`)、
/// 15 は空き (試作 `z` の min-max の目的の二分。効かずに 2026-12-18 に消した、analysis/structheur_20261218/minmax/README.md)、
/// 17 は同じく `p` (試作の詰め込みの DP、[`super::binpack`])。13 は空き (試作 `ENOMOTO_MIP_TWIN` の `f` (時間の窓)。効かずに 2026-12-18 に消した、analysis/structheur_20261218/twin/README.md)、14・16 はほかの試作の枠)
fn arm_on(k: usize) -> bool {
    match k {
        0..=2 => true,
        3 => xo_has('c'),
        4 => xo_has('g'),
        5 => cst_has('r'),
        6 => cst_has('g'),
        7 => arms_has('c'),
        8 => arms_has('d'),
        9 => arms_has('m'),
        10 => super::lcgnbr::on(),
        11 => false,
        12 => arms_has('b'),
        17 => arms_has('p'),
        _ => false,
    }
}

/// 近傍の作り方 ([`Solver::alns_cp_build`] の返り値)。d の上げ下げ・利得・UCB は近傍によらず [`Solver::alns_cp_run`] で共通
pub(crate) enum Nbhd {
    /// 外す整数列 (残りの動ける整数列は暫定解の値に固定、連続列は元の境界のまま)
    Relax(Vec<usize>),
    /// 部分問題をそのまま渡す (境界を変える近傍: dins)。`size` はログに出す大きさ
    Problem { sub: super::problem::MipProblem, size: usize },
    /// [`Nbhd::Relax`] と同じく外す整数列 (1 つ目)。加えて、2 つ目の 2 値を反転した暫定解をサブ MIP の根の FJ2 の出発点に渡す (`bigm`)
    RelaxFlip(Vec<usize>, Vec<usize>),
    /// サブ MIP を使わず、近傍の中で直した解をそのまま渡す (詰め込みの DP: packdp)。直せなければ `None`
    Direct(Option<Vec<f64>>),
}

/// CP-SAT の `AdaptiveParameterValue`
#[derive(Clone, Copy)]
pub(crate) struct Adaptive {
    pub value: f64,
    changes: u64,
}

impl Default for Adaptive {
    fn default() -> Self {
        Adaptive::new()
    }
}

impl Adaptive {
    pub const fn new() -> Self {
        Adaptive { value: 0.5, changes: 0 }
    }
    /// 初めの値を `v` にする (試作 `ENOMOTO_MIP_BLOCKLNS` が塊 1 つ分の大きさから始めるのに使う)
    pub fn with_value(v: f64) -> Self {
        Adaptive { value: v.clamp(0.0, 1.0), changes: 0 }
    }
    fn factor(&mut self) -> f64 {
        self.changes += 1;
        1.0 + 1.0 / ((self.changes + 1) as f64).sqrt()
    }
    pub fn increase(&mut self) {
        let f = self.factor();
        self.value = (1.0 - (1.0 - self.value) / f).min(self.value * f);
    }
    pub fn decrease(&mut self) {
        let f = self.factor();
        self.value = (self.value / f).max(1.0 - (1.0 - self.value) * f);
    }
}

pub(crate) const NAMES: [&str; NARM] = [
    "rins", "random", "graph", "xo", "guide", "rnd_cst", "graph_cst", "crossover", "dins", "mutation", "lcgnbr", "unused11", "bigm", "unused13", "nb14", "unused15", "nb16", "packdp",
];
pub(crate) const NARM: usize = 18;
/// `heur_label` (木の中・根のカットの合間)
pub(crate) const TREE_LABELS: [&str; NARM] = [
    "tree ALNS-CP rins", "tree ALNS-CP random", "tree ALNS-CP graph", "tree ALNS-CP xo", "tree ALNS-CP guide", "tree ALNS-CP rnd_cst", "tree ALNS-CP graph_cst",
    "tree ALNS-CP crossover", "tree ALNS-CP dins", "tree ALNS-CP mutation", "tree ALNS-CP lcgnbr", "tree ALNS-CP unused11", "tree ALNS-CP bigm", "tree ALNS-CP unused13",
    "tree ALNS-CP nb14", "tree ALNS-CP unused15", "tree ALNS-CP nb16", "tree ALNS-CP packdp",
];
const ROOT_LABELS: [&str; NARM] = [
    "root ALNS-CP rins", "root ALNS-CP random", "root ALNS-CP graph", "root ALNS-CP xo", "root ALNS-CP guide", "root ALNS-CP rnd_cst", "root ALNS-CP graph_cst",
    "root ALNS-CP crossover", "root ALNS-CP dins", "root ALNS-CP mutation", "root ALNS-CP lcgnbr", "root ALNS-CP unused11", "root ALNS-CP bigm", "root ALNS-CP unused13",
    "root ALNS-CP nb14", "root ALNS-CP unused15", "root ALNS-CP nb16", "root ALNS-CP packdp",
];

/// 近傍 `bigm` ([`arms_has`] の `b`) の大 M の離接の行と、型の割合 ([`super::structype::analyze`] の `shares.bigm`)。
/// 行は型の判定と同じ数え方: 固定の列を除いて 3 本の行で、2 値の列 ([`super::structype::StructType::binary`]) が 1 本、ほかの 2 本の係数の和が 0
/// (S_i − S_j + M y ≤ M の形)。返り値は ((行の番号, その 2 値の列) の並び, 割合)。割合が 0 なら行も空
pub(crate) fn bigm_rows(p: &super::problem::MipProblem) -> (Vec<(usize, usize)>, f64) {
    let st = super::structype::analyze(p);
    let share = st.shares.bigm;
    let mut out = Vec::new();
    if share <= 0.0 {
        return (out, 0.0);
    }
    let fixed = |j: usize| p.col_lo[j] >= p.col_up[j];
    for (i, r) in p.rows.iter().enumerate().take(p.m) {
        let r: Vec<(usize, f64)> = r.iter().copied().filter(|&(j, a)| a != 0.0 && !fixed(j)).collect();
        if r.len() != 3 {
            continue;
        }
        let nb = r.iter().filter(|&&(j, _)| st.binary[j]).count();
        if nb != 1 {
            continue;
        }
        let o: Vec<f64> = r.iter().filter(|&&(j, _)| !st.binary[j]).map(|&(_, a)| a).collect();
        if (o[0] + o[1]).abs() < 1e-9 {
            let b = r.iter().find(|&&(j, _)| st.binary[j]).map(|&(j, _)| j).unwrap();
            out.push((i, b));
        }
    }
    (out, share)
}

/// 共有の状態 (求解に 1 つ。求解の始めに [`reset`] で初めに戻す)
static STATE: crate::solve_id::Slots<AlnsCp> = crate::solve_id::Slots::new(AlnsCp::new);

/// 次に使う近傍 (CP-SAT の UCB1)
pub(crate) fn pick() -> usize {
    state().pick_ok(true, false)
}

/// [`pick`] と同じ。`pack` は試作 `ENOMOTO_MIP_PACKALNS` ([`Solver::packalns_weight`]) の腕 17 `packdp` の重み (この回で使わなければ `None`)。
/// 試作 `LCGNBR` (10 番) は `lcg_ok` (主の LCG の探索役の情報がある、[`Solver::lcgnbr_ok`]) のときだけ候補にする
/// (情報のない回に乱数の近傍で代えて、その成果を LCGNBR に付けないため)
pub(crate) fn pick_with(lcg_ok: bool, pack: Option<f64>) -> usize {
    let mut s = state();
    if let Some(w) = pack {
        s.w[17] = w;
    }
    s.pick_ok(lcg_ok, pack.is_some())
}

/// 全スレッドの合計を 1 行で出す (`ENOMOTO_MIP_LOG`、外側の求解の終わり)
pub(crate) fn summary() {
    let s = state().clone();
    // 試作の近傍 (`ENOMOTO_MIP_ALNS_XO`) を使わないときは今までと同じ 3 本の形で出す
    let n = if (3..NARM).any(arm_on) { NARM } else { 3 };
    let fmt = |v: Vec<String>| format!("[{}]", v.join(", "));
    eprintln!(
        "ALNS-CP summary: calls {:?} solved {:?} improved {:?} d {} avg gain {}",
        &s.calls[..n],
        &s.solved[..n],
        &s.improved[..n],
        fmt(s.d[..n].iter().map(|a| format!("{:.3}", a.value)).collect()),
        fmt(s.avg[..n].iter().map(|a| format!("{a:.2e}")).collect())
    );
    // 使った近傍ごとの 呼んだ回数/改善した回数/手間 (tick 秒) を 1 行で
    let v: Vec<String> = (0..NARM).filter(|&k| arm_on(k) || s.calls[k] > 0).map(|k| format!("{} {}/{}/{:.2}", NAMES[k], s.calls[k], s.improved[k], s.work[k])).collect();
    eprintln!("ALNS-CP arms (calls/improved/work): {}", v.join(", "));
    if super::lcgnbr::on() {
        let w: Vec<u64> = super::lcgnbr::WHY.iter().map(|a| a.load(std::sync::atomic::Ordering::Relaxed)).collect();
        eprintln!("MIP: LCGNBR: activity looked up {} times: 1T engine none {} tainted {} no conflicts {}, 4T copy none {}, usable {}", w.iter().sum::<u64>(), w[0], w[1], w[2], w[3], w[4]);
    }
    if hint_on() {
        let h: Vec<u64> = HINT_STATS.iter().map(|c| c.load(std::sync::atomic::Ordering::Relaxed)).collect();
        eprintln!("ALNS-CP hint: FJ from the incumbent in the sub-MIP {} times, accepted {}", h[0], h[1]);
    }
}

/// 外側の求解の始めに呼ぶ (サブ MIP の中では呼ばない)
pub(crate) fn reset() {
    *state() = AlnsCp::new();
    for c in &HINT_STATS {
        c.store(0, std::sync::atomic::Ordering::Relaxed);
    }
}

fn state() -> crate::solve_id::SlotGuard<AlnsCp> {
    STATE.lock().unwrap_or_else(|e| e.into_inner())
}

/// 近傍ごとの状態。CP-SAT と同じく、外側の求解の全スレッド・再スタートの後の求解で 1 つを共有する ([`STATE`])
#[derive(Clone)]
pub(crate) struct AlnsCp {
    pub d: [Adaptive; NARM],
    pub calls: [u64; NARM],
    pub avg: [f64; NARM],
    pub solved: [u64; NARM],
    pub improved: [u64; NARM],
    /// 手間 (決定的な時間、tick 秒) の和
    pub work: [f64; NARM],
    /// 作れなかった近傍 ([`Solver::alns_cp_build`] が None を返した): この求解では UCB の候補から外す (回数も付けない)
    pub off: [bool; NARM],
    /// 腕の重み (型の割合。初めは 1、構造の近傍 (`bigm`) は最初に作った時に型の割合を置く): UCB の値に掛け、試しの段の巡回は 回数 ÷ 重み で選ぶ
    pub w: [f64; NARM],
}

impl AlnsCp {
    pub const fn new() -> Self {
        AlnsCp { d: [Adaptive::new(); NARM], calls: [0; NARM], avg: [0.0; NARM], solved: [0; NARM], improved: [0; NARM], work: [0.0; NARM], off: [false; NARM], w: [1.0; NARM] }
    }
    /// CP-SAT の `GetUCBScore`
    pub fn ucb(&self, k: usize, total: u64) -> f64 {
        if self.calls[k] <= 10 {
            return f64::INFINITY;
        }
        self.avg[k] + (2.0 * (total.max(1) as f64).ln() / self.calls[k] as f64).sqrt()
    }
    pub fn pick(&self) -> usize {
        self.pick_ok(true, false)
    }
    /// `pack`: 詰め込みの腕 17 番を候補に入れる (`ENOMOTO_MIP_PACKALNS`)
    pub fn pick_ok(&self, lcg_ok: bool, pack: bool) -> usize {
        let total: u64 = self.calls.iter().sum();
        let rot = rot_on();
        // 0 (rins) はいつも候補に残す (作れない近傍だけになっても選ぶものがあるように)。試作 `LCGNBR` (10 番) は `lcg_ok` のときだけ
        let ok = |k: usize| (arm_on(k) || (pack && k == 17)) && (k == 0 || !self.off[k]) && (k != 10 || lcg_ok);
        // 試しの段: まだ 10 回以下の腕 (UCB が ∞) は、番号順に 11 回ずつではなく、呼んだ回数の一番少ない腕 (同じなら番号の小さい腕) から
        // 1 回ずつ巡回で試す (短い求解でも後ろの番号の腕が選ばれるように)。2026-12-28 に利用者が正式な既定として承認した。
        // 番号順の形とは 1T・4T とも差がなかった (analysis/alnsarms_20261226/README.md)
        // 重み ([`AlnsCp::w`]、初めは 1) で割った回数の少ない腕から (重みが全部 1 なら前と同じ順)。試作 [`rot_on`] ではこれをずっと続ける
        if let Some(k) = (0..NARM).filter(|&k| ok(k) && (rot || self.calls[k] <= 10)).min_by(|&a, &b| (self.calls[a] as f64 / self.w[a]).total_cmp(&(self.calls[b] as f64 / self.w[b])).then(a.cmp(&b))) {
            return k;
        }
        let score = |k: usize| if self.w[k] == 1.0 { self.ucb(k, total) } else { self.w[k] * self.ucb(k, total) };
        (0..NARM).filter(|&k| ok(k)).max_by(|&a, &b| score(a).total_cmp(&score(b)).then(b.cmp(&a))).unwrap()
    }
    pub fn add_gain(&mut self, k: usize, gain: f64) {
        self.calls[k] += 1;
        crate::mip::dyncount_pre::gate(crate::mip::dyncount_pre::K::ALNS_CALLS10, self.calls[k] as f64, 11.0);
        crate::mip::dyncount_pre::gate(crate::mip::dyncount_pre::K::ALNS_CALLS100, self.calls[k] as f64, 101.0);
        if self.calls[k] <= 100 || crate::noconst_pre::np(crate::noconst_pre::Np::Alns) {
            self.avg[k] += (gain - self.avg[k]) / self.calls[k] as f64;
        } else {
            self.avg[k] = 0.9 * self.avg[k] + 0.1 * gain;
        }
    }
}

impl<'a, L: MipLp> Solver<'a, L> {
    /// 乱数の並べ替え (Fisher–Yates、[`Solver::rand`] を使うので種で決まる)
    fn alns_cp_shuffle(&mut self, v: &mut [usize]) {
        for i in (1..v.len()).rev() {
            let j = ((self.rand() * (i + 1) as f64) as usize).min(i);
            v.swap(i, j);
        }
    }

    /// 近傍 `k` で外す整数列 (大域的に動ける整数列 `free` の中から `target` 個)
    fn alns_cp_relax(&mut self, k: usize, free: &[usize], target: usize, x: &[f64], inc: &[f64]) -> Vec<usize> {
        let p = self.p;
        match k {
            0 => {
                // rins: LP 解と暫定解の違う列を先に (どちらも乱数の順)
                let (mut diff, mut same): (Vec<usize>, Vec<usize>) = free.iter().partition(|&&j| (x[j] - inc[j]).abs() > 1e-6);
                self.alns_cp_shuffle(&mut diff);
                self.alns_cp_shuffle(&mut same);
                diff.extend(same);
                diff.truncate(target);
                diff
            }
            1 | 9 => {
                let mut v = free.to_vec();
                self.alns_cp_shuffle(&mut v);
                v.truncate(target);
                v
            }
            7 => {
                // crossover: プールの 2 解 (暫定解と整数部が違うものから乱数で、なければあるだけ) と暫定解で値のそろわない列を先に (どちらも乱数の順)
                let mut cands: Vec<usize> =
                    (0..self.sol_pool.len()).filter(|&q| free.iter().any(|&j| (self.sol_pool[q].1[j] - inc[j]).abs() > 0.5)).collect();
                let mut others: Vec<Vec<f64>> = Vec::new();
                while others.len() < 2 && !cands.is_empty() {
                    let i = ((self.rand() * cands.len() as f64) as usize).min(cands.len() - 1);
                    others.push(self.sol_pool[cands.swap_remove(i)].1.clone());
                }
                let (mut diff, mut same): (Vec<usize>, Vec<usize>) = free.iter().partition(|&&j| others.iter().any(|y| (y[j] - inc[j]).abs() > 0.5));
                self.alns_cp_shuffle(&mut diff);
                self.alns_cp_shuffle(&mut same);
                diff.extend(same);
                diff.truncate(target);
                diff
            }
            3 | 4 => {
                // xo: プールの 1 解 (暫定解と整数部が違うものから乱数で)、guide: 1 つ前の暫定解。その解と暫定解の違う列を先に (どちらも乱数の順)
                let other: Option<Vec<f64>> = if k == 3 {
                    let cands: Vec<usize> =
                        (0..self.sol_pool.len()).filter(|&q| free.iter().any(|&j| (self.sol_pool[q].1[j] - inc[j]).abs() > 0.5)).collect();
                    (!cands.is_empty()).then(|| {
                        let q = cands[((self.rand() * cands.len() as f64) as usize).min(cands.len() - 1)];
                        self.sol_pool[q].1.clone()
                    })
                } else {
                    self.alns_prev_inc.clone().filter(|y| y.len() == inc.len())
                };
                let (mut diff, mut same): (Vec<usize>, Vec<usize>) = match &other {
                    Some(y) => free.iter().partition(|&&j| (y[j] - inc[j]).abs() > 0.5),
                    None => (Vec::new(), free.to_vec()),
                };
                self.alns_cp_shuffle(&mut diff);
                self.alns_cp_shuffle(&mut same);
                diff.extend(same);
                diff.truncate(target);
                diff
            }
            5 | 6 => {
                // rnd_cst: 行を乱数の順に。graph_cst: 乱数の行から、行と列を交互に幅優先 (各段は乱数の順)。たどった行の動ける整数列を足す
                let mut is_free = vec![false; p.n];
                for &j in free {
                    is_free[j] = true;
                }
                let rows: Vec<usize> = (0..p.m).filter(|&r| p.rows[r].iter().any(|&(j, _)| is_free[j])).collect();
                let mut out: Vec<usize> = Vec::new();
                let mut taken = vec![false; p.n];
                let mut take_row = |s: &mut Self, r: usize, out: &mut Vec<usize>| {
                    let mut cols: Vec<usize> = p.rows[r].iter().map(|&(j, _)| j).filter(|&j| is_free[j] && !taken[j]).collect();
                    s.alns_cp_shuffle(&mut cols);
                    for j in cols {
                        if out.len() >= target {
                            break;
                        }
                        taken[j] = true;
                        out.push(j);
                    }
                };
                if !rows.is_empty() {
                    if k == 5 {
                        let mut order = rows;
                        self.alns_cp_shuffle(&mut order);
                        for r in order {
                            if out.len() >= target {
                                break;
                            }
                            take_row(self, r, &mut out);
                        }
                    } else {
                        let first = rows[((self.rand() * rows.len() as f64) as usize).min(rows.len() - 1)];
                        let mut seen_r = vec![false; p.m];
                        let mut seen_c = vec![false; p.n];
                        seen_r[first] = true;
                        let mut level = vec![first];
                        while !level.is_empty() && out.len() < target {
                            let mut next_cols: Vec<usize> = Vec::new();
                            for &r in &level {
                                if out.len() >= target {
                                    break;
                                }
                                take_row(self, r, &mut out);
                                for &(j, _) in &p.rows[r] {
                                    if !seen_c[j] {
                                        seen_c[j] = true;
                                        next_cols.push(j);
                                    }
                                }
                            }
                            self.alns_cp_shuffle(&mut next_cols);
                            let mut next: Vec<usize> = Vec::new();
                            for j in next_cols {
                                for &(r, _) in &p.cols[j] {
                                    if !seen_r[r] {
                                        seen_r[r] = true;
                                        next.push(r);
                                    }
                                }
                            }
                            self.alns_cp_shuffle(&mut next);
                            level = next;
                        }
                    }
                }
                // 行でつながらない分は乱数で足す
                if out.len() < target {
                    let mut rest: Vec<usize> = free.iter().copied().filter(|&j| !taken[j]).collect();
                    self.alns_cp_shuffle(&mut rest);
                    rest.truncate(target - out.len());
                    out.extend(rest);
                }
                out
            }
            _ => {
                // graph: 目的の係数のある動ける整数列から乱数で始め、同じ行に出る列を幅優先 (行は 1 度だけ読む、各段で混ぜる)
                let mut is_free = vec![false; p.n];
                for &j in free {
                    is_free[j] = true;
                }
                let objv: Vec<usize> = free.iter().copied().filter(|&j| p.cost[j] != 0.0).collect();
                let pool = if objv.is_empty() { free } else { &objv[..] };
                let first = pool[((self.rand() * pool.len() as f64) as usize).min(pool.len() - 1)];
                let mut visited = vec![false; p.n];
                let mut scanned = vec![false; p.m];
                let mut order = vec![first];
                visited[first] = true;
                let mut out = vec![first];
                let mut i = 0;
                while i < order.len() && out.len() < target {
                    let mut next: Vec<usize> = Vec::new();
                    for &(r, _) in &p.cols[order[i]] {
                        if scanned[r] {
                            continue;
                        }
                        scanned[r] = true;
                        for &(j, _) in &p.rows[r] {
                            if !visited[j] {
                                visited[j] = true;
                                next.push(j);
                            }
                        }
                    }
                    self.alns_cp_shuffle(&mut next);
                    for j in next {
                        order.push(j);
                        if is_free[j] && out.len() < target {
                            out.push(j);
                        }
                    }
                    i += 1;
                }
                // 連結でつながらない分は乱数で足す
                if out.len() < target {
                    let mut rest: Vec<usize> = free.iter().copied().filter(|&j| !out.contains(&j)).collect();
                    self.alns_cp_shuffle(&mut rest);
                    rest.truncate(target - out.len());
                    out.extend(rest);
                }
                out
            }
        }
    }

    /// 試作 `ENOMOTO_MIP_HYBRID` の `a` (根のカットのラウンドの合間の ALNS-CP、配分は [`super::hybrid`] の枠): UCB で腕を 1 本選び、
    /// サブ MIP の時間を `secs` 秒までにして 1 回回す。`x` は今の LP 解 (rins の腕が使う)。
    /// 返り値は (使った秒 (壁時計), 暫定解を改善したか)。暫定解がない・解放できる整数列がない (近傍が作れない) ときは None。
    /// 腕の状態 (難しさ d・UCB) は木の呼び出しと共有する。木の予算の決め方に使う回数 (`alns_count`・`alns_reward`) には足さない
    pub(super) fn alns_cp_timed(&mut self, x: &[f64], secs: f64) -> Option<(f64, bool)> {
        if self.params.submip || secs <= 0.0 || x.len() != self.p.n {
            return None;
        }
        let (z0, _) = self.incumbent.as_ref()?;
        let z0 = *z0;
        let (p, glo, gup) = (self.p, &self.dom.global_lo, &self.dom.global_up);
        if !(0..p.n).any(|j| p.is_int[j] && glo[j] < gup[j]) {
            return None;
        }
        let w0 = std::time::Instant::now();
        let pack = self.packalns_weight();
        let k = pick_with(self.lcgnbr_ok(), pack);
        self.heur_label = ROOT_LABELS[k];
        let prev = self.alns_secs_cap.replace(secs);
        let ok = self.alns_cp_run(k, x);
        self.alns_secs_cap = prev;
        self.heur_label = "";
        let z1 = self.incumbent.as_ref().map_or(z0, |(z, _)| *z);
        Some((w0.elapsed().as_secs_f64(), ok && z1 < z0))
    }

    /// 近傍 `k` を難しさ `d` で作る。`free` は大域的に動ける整数列、`x` は LP 解、`inc` は暫定解。
    /// None なら作れない: その近傍はこの求解では UCB の候補から外す ([`AlnsCp::off`]。回数・手間は付けない)
    pub(crate) fn alns_cp_build(&mut self, k: usize, d: f64, free: &[usize], x: &[f64], inc: &[f64]) -> Option<Nbhd> {
        let p = self.p;
        let target = ((d * free.len() as f64).ceil() as usize).clamp(1, free.len());
        match k {
            10 => {
                // 試作 `LCGNBR` ([`super::lcgnbr`]): 主の LCG の探索役の活動度の高い列から外す (情報のない回は [`pick_with`] が選ばない)
                // 選んだ後に情報が消えた (まれ) ときは、None (この求解で候補から外れる) ではなく乱数の近傍で代える
                // (情報は求解の始めにはなく、後で使えるようになるので、外したままにしない)
                let mut v = free.to_vec();
                self.alns_cp_shuffle(&mut v);
                Some(Nbhd::Relax(match self.lcgnbr_act() {
                    Some(act) => super::lcgnbr::relax(&act, v, target),
                    None => {
                        v.truncate(target);
                        v
                    }
                }))
            }
            12 => {
                // bigm ([`bigm_rows`]): 大 M の行の動ける 2 値を、同じ非 2 値の列でつながる塊として幅優先で外す
                // 型の割合 (`structype` の bigm) が 0 なら作らない (この求解では候補から外れる)。割合は腕の重み ([`AlnsCp::w`]) にする
                let (rows, share) = bigm_rows(p);
                state().w[k] = share;
                if rows.is_empty() {
                    return None;
                }
                let mut is_free = vec![false; p.n];
                for &j in free {
                    is_free[j] = true;
                }
                // 2 値 → その大 M の行、非 2 値の列 → それを含む大 M の行
                let mut by_bin: crate::fixhash::HashMap<usize, Vec<usize>> = crate::fixhash::HashMap::default();
                let mut by_other: crate::fixhash::HashMap<usize, Vec<usize>> = crate::fixhash::HashMap::default();
                for (q, &(i, b)) in rows.iter().enumerate() {
                    if !is_free[b] {
                        continue;
                    }
                    by_bin.entry(b).or_default().push(q);
                    for &(j, _) in &p.rows[i] {
                        if j != b {
                            by_other.entry(j).or_default().push(q);
                        }
                    }
                }
                let mut bins: Vec<usize> = by_bin.keys().copied().collect();
                if bins.is_empty() {
                    return None;
                }
                bins.sort_unstable();
                let target = ((d * bins.len() as f64).ceil() as usize).clamp(1, bins.len());
                let mut taken: crate::fixhash::HashSet<usize> = crate::fixhash::HashSet::default();
                let mut seen_o: crate::fixhash::HashSet<usize> = crate::fixhash::HashSet::default();
                let mut out: Vec<usize> = Vec::new();
                let mut start: Vec<usize> = bins.clone();
                self.alns_cp_shuffle(&mut start);
                for b0 in start {
                    if out.len() >= target {
                        break;
                    }
                    if taken.contains(&b0) {
                        continue;
                    }
                    taken.insert(b0);
                    out.push(b0);
                    let mut level = vec![b0];
                    while !level.is_empty() && out.len() < target {
                        let mut next: Vec<usize> = Vec::new();
                        for &b in &level {
                            for &q in &by_bin[&b] {
                                for &(j, _) in &p.rows[rows[q].0] {
                                    if j == b || !seen_o.insert(j) {
                                        continue;
                                    }
                                    for &q2 in by_other.get(&j).map_or(&[][..], |v| &v[..]) {
                                        let b2 = rows[q2].1;
                                        if is_free[b2] && taken.insert(b2) {
                                            next.push(b2);
                                        }
                                    }
                                }
                            }
                        }
                        self.alns_cp_shuffle(&mut next);
                        for &b in &next {
                            if out.len() < target {
                                out.push(b);
                            }
                        }
                        level = next;
                    }
                }
                // 大 M の行の 2 値でない動ける整数列 (時刻など) は全部外す (2 値を反転したら動ける必要がある。差の行だけなら LP の解が整数になる)
                let mut relax = out.clone();
                let mut keys: Vec<usize> = by_other.keys().copied().filter(|&j| is_free[j]).collect();
                keys.sort_unstable();
                relax.extend(keys);
                Some(Nbhd::RelaxFlip(relax, out))
            }
            8 => {
                // dins: |inc − x| の大きい列から (同じ差は乱数の順) target 個を外し、暫定解 ± max(差, 1) に締める
                if x.len() != p.n {
                    return None;
                }
                let mut v = free.to_vec();
                self.alns_cp_shuffle(&mut v);
                v.sort_by(|&a, &b| (inc[b] - x[b]).abs().total_cmp(&(inc[a] - x[a]).abs()));
                v.truncate(target);
                let (mut lo, mut up) = self.alns_cp_fix_rest(free, &v, inc);
                for &j in &v {
                    let dj = (inc[j] - x[j]).abs().max(1.0);
                    lo[j] = lo[j].max((inc[j] - dj).floor());
                    up[j] = up[j].min((inc[j] + dj).ceil());
                }
                let mut sub = p.clone();
                sub.col_lo = lo;
                sub.col_up = up;
                Some(Nbhd::Problem { sub, size: v.len() })
            }
            17 => {
                // 試作の詰め込みの DP ([`super::binpack`]): 暫定解の箱を DP で詰め直して減らす。形がなければ None (この求解では選ばない)
                let seed = self.params.seed ^ (state().calls[17].wrapping_mul(0x9E37_79B9_7F4A_7C15));
                self.binpack_direct(inc, seed).map(Nbhd::Direct)
            }
            _ => Some(Nbhd::Relax(self.alns_cp_relax(k, free, target, x, inc))),
        }
    }

    /// `relax` 以外の動ける整数列 `free` を暫定解の値に固定した境界 (大域の境界から)
    fn alns_cp_fix_rest(&self, free: &[usize], relax: &[usize], inc: &[f64]) -> (Vec<f64>, Vec<f64>) {
        let (mut lo, mut up) = (self.dom.global_lo.clone(), self.dom.global_up.clone());
        let mut keep = vec![false; self.p.n];
        for &j in relax {
            keep[j] = true;
        }
        for &j in free {
            if !keep[j] {
                let v = inc[j].round().clamp(lo[j], up[j]);
                lo[j] = v;
                up[j] = v;
            }
        }
        (lo, up)
    }

    /// 近傍 `k` の 1 回 ([`Solver::alns`] から)。改善したら真
    pub(super) fn alns_cp_run(&mut self, k: usize, x: &[f64]) -> bool {
        let _tk = crate::mip::tkscan::span("alns_cp");
        let Some((z0, inc)) = self.incumbent.clone() else { return false };
        let p = self.p;
        let free: Vec<usize> = (0..p.n).filter(|&j| p.is_int[j] && self.dom.global_lo[j] < self.dom.global_up[j]).collect();
        if free.is_empty() {
            return false;
        }
        let d = state().d[k].value;
        // 作れない近傍 (dins で LP 解がない) は、この求解では選ばない (回数を付けずに戻る。
        // 呼ぶ側の分けたループは次の近傍を選び直す)
        let t0_nb = crate::ticks::total();
        let Some(nb) = self.alns_cp_build(k, d, &free, x, &inc) else {
            state().off[k] = true;
            return false;
        };
        // サブ MIP を使わない近傍 (packdp): 直した解をそのまま渡し、同じ尺度 (目的の改善の割合 ÷ (1 + 手間)) で数える
        // (手間は近傍を作るところ = DP から数える)
        if let Nbhd::Direct(sol) = nb {
            let t0 = t0_nb;
            let acc = sol.is_some_and(|y| self.try_incumbent(y));
            let dt = (crate::ticks::total() - t0) / 1e9;
            let z1 = self.incumbent.as_ref().map_or(z0, |(z, _)| *z);
            let mut s = state();
            if z1 < z0 {
                s.d[k].increase();
                s.solved[k] += 1;
                s.improved[k] += 1;
            } else {
                s.d[k].decrease();
            }
            s.work[k] += dt;
            s.add_gain(k, ((z0 - z1) / z0.abs().max(1.0)).max(0.0) / (1.0 + dt));
            if self.params.verbose {
                eprintln!("MIP:   ALNS-CP tid {} {} direct improved {acc} z {z0:.6e} -> {z1:.6e} dtick {dt:.3}", self.pool_tid, NAMES[k]);
            }
            return acc && z1 < z0;
        }
        // `ENOMOTO_MIP_ALNS_HINT` ([`hint_on`]): 暫定解をサブ MIP に渡す (サブ MIP の前処理の後の空間に写して根で使う。使われなければ下で消す)
        let mut flip_hint: Option<Vec<f64>> = None;
        let (sub, size) = match nb {
            Nbhd::Relax(relax) => {
                let (lo, up) = self.alns_cp_fix_rest(&free, &relax, &inc);
                let mut sub = p.clone();
                sub.col_lo = lo;
                sub.col_up = up;
                (sub, relax.len())
            }
            Nbhd::RelaxFlip(relax, flips) => {
                let (lo, up) = self.alns_cp_fix_rest(&free, &relax, &inc);
                let mut h = inc.clone();
                for &j in &flips {
                    h[j] = 1.0 - h[j].round();
                }
                flip_hint = Some(h);
                let mut sub = p.clone();
                sub.col_lo = lo;
                sub.col_up = up;
                (sub, relax.len())
            }
            Nbhd::Problem { sub, size } => (sub, size),
            Nbhd::Direct(_) => unreachable!(),
        };
        // 試作 `ENOMOTO_MIP_LNSNEED`: 緩めた列が自由な列の半分より少なければ、d を下げてもサブ MIP はほとんど小さくならない
        if super::solver::lnsneed_on() {
            let nfree = (0..p.n).filter(|&j| sub.col_lo[j] < sub.col_up[j]).count();
            self.lns_floor = 2 * size < nfree;
        }
        let t0 = crate::ticks::total();
        let w0 = std::time::Instant::now();
        if let Some(h) = flip_hint {
            super::SUBMIP_HINT.with(|s| *s.borrow_mut() = Some(h));
        } else if hint_on() {
            super::SUBMIP_HINT.with(|s| *s.borrow_mut() = Some(inc.clone()));
        }
        let r = self.solve_submip_problem(sub, 500, None);
        super::SUBMIP_HINT.with(|s| *s.borrow_mut() = None);
        let dt = (crate::ticks::total() - t0) / 1e9;
        let z1 = self.incumbent.as_ref().map_or(z0, |(z, _)| *z);
        let Some((st, acc)) = r else { return false };
        let solved = matches!(st, MipStatus::Optimal | MipStatus::Infeasible);
        let mut s = state();
        if solved {
            s.d[k].increase();
            s.solved[k] += 1;
        } else {
            s.d[k].decrease();
        }
        let gain = ((z0 - z1) / z0.abs().max(1.0)).max(0.0) / (1.0 + dt);
        if z1 < z0 {
            s.improved[k] += 1;
        }
        s.work[k] += dt;
        s.add_gain(k, gain);
        let s = s.clone();
        if self.params.verbose {
            eprintln!(
                "MIP:   ALNS-CP tid {} {} d {d:.3} -> {:.3} relaxed {}/{} {st:?} improved {acc} z {z0:.6e} -> {z1:.6e} dtick {dt:.3} ({:.2}s) calls {:?} solved {:?} improved {:?}",
                self.pool_tid,
                NAMES[k],
                s.d[k].value,
                size,
                free.len(),
                w0.elapsed().as_secs_f64(),
                s.calls,
                s.solved,
                s.improved
            );
        }
        acc && z1 < z0
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn adaptive_moves_like_cpsat() {
        let mut a = Adaptive::default();
        a.increase();
        // f = 1 + 1/√2、d = min(1 - 0.5/f, 0.5 f)
        let f = 1.0 + 1.0 / 2f64.sqrt();
        assert!((a.value - (1.0 - 0.5 / f).min(0.5 * f)).abs() < 1e-12);
        let mut b = Adaptive::default();
        b.decrease();
        assert!((b.value - (0.5 / f).max(1.0 - 0.5 * f)).abs() < 1e-12);
        // 上げ下げは d と 1 − d で対称 (成功と失敗を入れ替えた列を 1 − d から始めると、いつも 1 − d の位置にいる)。この対称性のために、
        // 成功率が 50% になる d で釣り合う (d = 0.5 に戻るのではない: 係数が回ごとに小さくなるので、成功・失敗を交互に与えると
        // 初めの向きの側 (Increase からなら 0.6 付近) に落ち着く)
        let mut c = Adaptive::default();
        let mut m = Adaptive::default();
        let mut x = 0x9e37_79b9_7f4a_7c15u64;
        for i in 0..300 {
            x ^= x << 13;
            x ^= x >> 7;
            x ^= x << 17;
            if x % 2 == 0 {
                c.increase();
                m.decrease();
            } else {
                c.decrease();
                m.increase();
            }
            assert!((c.value + m.value - 1.0).abs() < 1e-9, "step {i}: {} + {} != 1", c.value, m.value);
            assert!((0.0..=1.0).contains(&c.value));
        }
        let mut a = Adaptive::default();
        for i in 0..200 {
            if i % 2 == 0 { a.increase() } else { a.decrease() }
        }
        assert!(a.value > 0.5 && a.value < 0.75, "alternating from Increase settles above 0.5: {}", a.value);
        // 値は [0, 1] から出ない
        let mut e = Adaptive::default();
        for _ in 0..100 {
            e.increase();
        }
        assert!(e.value <= 1.0 && e.value > 0.9);
    }

    /// 試しの段は、番号順に 11 回ずつではなく、呼んだ回数の少ない腕から 1 回ずつの巡回 (2026-12-28 に正式な既定)。
    /// 作れなかった腕 (`off`) は飛ばす。
    #[test]
    fn trial_stage_is_round_robin() {
        let mut s = AlnsCp::new();
        let mut order = Vec::new();
        for _ in 0..33 {
            let k = s.pick();
            order.push(k);
            s.add_gain(k, 0.0);
        }
        assert_eq!(order, (0..33).map(|i| i % 3).collect::<Vec<_>>());
        let mut s = AlnsCp::new();
        s.off[1] = true;
        let mut order = Vec::new();
        for _ in 0..4 {
            let k = s.pick();
            order.push(k);
            s.add_gain(k, 0.0);
        }
        assert_eq!(order, [0, 2, 0, 2]);
    }

    /// 既定が "0"・"off" の `env_def!` は、付けなければ `None` (付けて切るのと同じ)
    #[test]
    fn env_def_unset_off_is_none() {
        assert!(!env_def!("ENOMOTO_TEST_ENV_DEF_UNSET_A", "0").is_some_and(|_| true));
        assert!(!env_def!("ENOMOTO_TEST_ENV_DEF_UNSET_B", "off").is_some_and(|_| true));
        assert_eq!(env_def!("ENOMOTO_TEST_ENV_DEF_UNSET_C", "1"), Some("1"));
    }
}
