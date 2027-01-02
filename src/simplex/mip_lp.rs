//! 分枝限定法から傾き・切片二段解法 ([`super::slope_intercept_dual`]) を使うためのラッパー。
//!
//! 前処理を通さずに、MIP の LP (`row_lo <= a_i x <= row_up`, `lo <= x <= up`) を標準形
//! `σ_i a_i x + s_i = b_i` (スラック `s_i >= 0`、等式行は `s_i = 0`、`>=` だけの行は `σ_i = -1`) に
//! 直して [`StdForm`] として持つ。構造列は「有限の境界のうち下側 (なければ上側) が 0」になるよう
//! 平行移動する (`x = x' + shift`、二段解法の前提)。境界の変更は平行移動量と右辺 `b` の差分更新で
//! 反映するので、行列は作り直さない。行の追加・削除と費用の変更のときだけ作り直す。
//!
//! 毎回の求解は、前回の最適基底 (基底列の集合) を渡して二段解法の warm start
//! (`solve_slope_intercept_dual_from_basis`) で解く。打ち切り条件 (反復上限・目的値・時刻) は
//! [`super::slope_intercept_dual::set_ext_control`] で渡す。

use super::slope_intercept_dual::{self as sid, ExtControl, ExtStop};
use super::StdForm;
use crate::sparse::{CscMat, CsrMat};
use crate::mip::dyncount_lp as dcl;
use crate::mip::lp::{Basis, LpStatus, SolveLimits, VarStatus};
use crate::types::{LpOptions, Status};
use std::cell::OnceCell;
use std::sync::Arc;

// 試作 `ENOMOTO_MIP_ROOTLP3=3` の 3 本同時 (analysis/rootlp3_20261111.md)
pub(crate) mod back;
mod pdlrc;
mod race3;
pub use pdlrc::{PdlrcBest, PdlrcJob};
pub(crate) use race3::take_race3_winner;

/// 内点法 ([`TwoStageLp::interior_point`]) を打ち切る追加の条件 (見張りのスレッドが 5 ミリ秒ごとに呼ぶ)。
pub type IpmAbort = Arc<dyn Fn() -> bool + Send + Sync>;

/// 検査 `ENOMOTO_MIP_BINV_ROW_DENSE=check` の [照合した回数, ビット一致しなかった要素の数]
/// 診断 `ENOMOTO_MIP_LPACCT` (既定は切、analysis/rrcpolish_20261213 の 9 節): [`TwoStageLp::solve`] の回数・反復・秒 (ns) を、スレッドごと
/// ([`lpacct_thread`]) と全体 ([`lpacct_all`]) で数える。FJLCG の推論だけの形 (`i`) で LP の手間が減るかを見る物差し
pub(crate) fn lpacct_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_LPACCT").is_some_and(|v| !v.is_empty() && v != "0"))
}
thread_local! {
    static LPACCT: std::cell::Cell<[u64; 3]> = const { std::cell::Cell::new([0; 3]) };
    static LPACCT_DEPTH: std::cell::Cell<u32> = const { std::cell::Cell::new(0) };
}
static LPACCT_ALL: [std::sync::atomic::AtomicU64; 3] = [const { std::sync::atomic::AtomicU64::new(0) }; 3];
/// このスレッドの [回数, 反復, 秒] (`ENOMOTO_MIP_LPACCT`)
pub(crate) fn lpacct_thread() -> (u64, u64, f64) {
    let v = LPACCT.with(|c| c.get());
    (v[0], v[1], v[2] as f64 * 1e-9)
}
/// 全スレッドの [回数, 反復, 秒] (`ENOMOTO_MIP_LPACCT`)
pub(crate) fn lpacct_all() -> (u64, u64, f64) {
    let g = |k: usize| LPACCT_ALL[k].load(std::sync::atomic::Ordering::Relaxed);
    (g(0), g(1), g(2) as f64 * 1e-9)
}
/// 外側の求解の始めに数えを 0 に戻す (このスレッドと全体)
pub(crate) fn lpacct_reset() {
    LPACCT.with(|c| c.set([0; 3]));
    for a in &LPACCT_ALL {
        a.store(0, std::sync::atomic::Ordering::Relaxed);
    }
}

pub(crate) static BINV_ROW_CHECK: [std::sync::atomic::AtomicU64; 2] = [const { std::sync::atomic::AtomicU64::new(0) }; 2];

thread_local! {
    /// [`TwoStageLp::basis_inverse_row`] の超疎の単位 BTRAN の作業領域 (次数, 作業, 出力, `e_tilde`)。出力は作業の非零の記録と対で使い回す
    static BINV_ROW_WORK: std::cell::RefCell<Option<(usize, super::lu::UnitBtranWork, Vec<f64>, Vec<f64>)>> = const { std::cell::RefCell::new(None) };
}

thread_local! {
    static IPM_ABORT: std::cell::RefCell<Option<IpmAbort>> = const { std::cell::RefCell::new(None) };
}

/// `abort` をこのスレッドの内点法の追加の打ち切り条件にして `f` を実行し、元に戻す
/// (試作 `ENOMOTO_MIP_S1_IPMFIND`: 解発見スレッドが解を出したら根の内点法の丸めを止める)。
pub fn with_ipm_abort<R>(abort: Option<IpmAbort>, f: impl FnOnce() -> R) -> R {
    let prev = IPM_ABORT.with(|a| std::mem::replace(&mut *a.borrow_mut(), abort));
    let r = f();
    IPM_ABORT.with(|a| *a.borrow_mut() = prev);
    r
}

/// 最適基底とその LU、最終の被約費用 ([`TwoStageLp::lu_cache`])。状態の保存 ([`TwoStageLp::save_state`]) と
/// [`TwoStageLp::lu`] は `Arc` で共有し、求解で LU を渡すときだけ (共有中なら) 複製する。
struct LuCache {
    basis: Vec<usize>,
    lu: Arc<super::lu::FtLu>,
    d: Option<Vec<f64>>,
}

/// [`TwoStageLp::optface_move`] の結果 (試作 `ENOMOTO_MIP_OPTFACE_PARCUTS`・`MPSEP`。`OPTFACE_MOVE` は 2026-11-18 に削除)。
#[derive(Clone, Debug, Default)]
pub struct OptFaceStats {
    /// 最初の基底での候補 (被約費用 0 で動ける非基底) の数 (双対退化の目安)
    pub cands0: usize,
    /// 軸の入れ替え・境界の入れ替え・そのうち退化 (歩幅 0) の数
    pub pivots: usize,
    pub flips: usize,
    pub degenerate: usize,
    /// FTRAN の回数・動けなかった候補の数
    pub ftran: usize,
    pub dead: usize,
    /// 値の変わった構造列の数・基底の違う変数の数
    pub moved_cols: usize,
    pub basis_diff: usize,
    /// 確かめの解き直しの反復・目的値の差・最適で目的値が同じか
    pub resolve_iters: u64,
    pub obj_diff: f64,
    pub ok: bool,
    pub stopped: bool,
    pub singular: bool,
    /// 移動だけの秒・確かめを含む秒
    pub secs_move: f64,
    pub secs: f64,
}

/// 行だけで決まる LP の行列 (列の境界・費用によらない): 正規化した行と、標準形の行形式・列形式
#[derive(Clone)]
struct LpMats {
    rows: Arc<Vec<Vec<(usize, f64)>>>,
    std_rows: Arc<CsrMat>,
    std_cols: Arc<CscMat>,
}

/// 同じ問題 (同じ行と行の境界) の LP を作る所どうしで [`LpMats`] を 1 つにするための置き場所。最初に要った所が組み立て、ほかはそれを
/// 待って使う。中身は組み立てる所によらず同じなので、解き方は変わらない (analysis/memtree_20261224/README.md)
#[derive(Default)]
pub(crate) struct LpShare {
    plain: std::sync::Mutex<Option<LpMats>>,
    /// 尺度つきの写し ([`TwoStageLp::scaled_copy`]) と、その行・列の尺度
    scaled: std::sync::Mutex<Option<(Vec<f64>, Vec<f64>, LpMats)>>,
}

/// LP を作るときの行の渡し方 ([`TwoStageLp::new_shared`]): 写すもの・共有できるもの
#[derive(Clone, Copy)]
pub(crate) enum RowsOf<'a> {
    Slice(&'a [Vec<(usize, f64)>]),
    Arc(&'a Arc<Vec<Vec<(usize, f64)>>>),
}

/// 生きている LP の行列の控え。同じ問題 (同じ行の実体・同じ列の数・行の両側の形) から LP を作るとき、組み立て直さずに共有する。
/// 弱い参照なので、使う LP がなくなれば行列は放される (analysis/bohlemem_20261228)
struct LiveMats {
    n: usize,
    sides: Vec<u8>,
    rows: std::sync::Weak<Vec<Vec<(usize, f64)>>>,
    std_rows: std::sync::Weak<CsrMat>,
    std_cols: std::sync::Weak<CscMat>,
}

static LIVE_MATS: std::sync::Mutex<Vec<LiveMats>> = std::sync::Mutex::new(Vec::new());

/// 二段解法を使う MIP 用の LP。
#[derive(Clone)]
pub struct TwoStageLp {
    /// 根の LP の最後の手 ([`Self::solve_noise_rescue`]) で解けた LP。以後の解き直し (写しも) も同じ扱いで解く
    row_noise: bool,
    /// 行列をほかの LP と共有しているときの置き場所 (行か行の境界を変えたら外す)
    share: Option<Arc<LpShare>>,
    /// 直近の求解の最後の DSE 重み (基底位置順) と、そのときの基底。次の求解の基底が同じなら引き継ぐ
    /// (行を加えたら新しい行の重みを 1 で足す)。状態の保存と共有する。
    dse_cache: Option<Arc<(Vec<usize>, Vec<f64>)>>,
    /// [`Self::dse_cache`] の重みの育ち具合 (重みを初期化してからの反復の数、厳密な値で初期化したら `u64::MAX`。
    /// [`sid::last_dse_age`])。外から当てはめた重み ([`Self::set_dse_vars`]・[`Self::adopt_lu_snapshot`]) は分からないので 0
    dse_age: u64,
    n: usize,
    /// `ENOMOTO_MIP_FINALDROP` が前もって落とした固定列の (数, 非零の数)。列の数・大きさで決まる線だけが足して使う (既定は 0)
    lost: (usize, usize),
    /// 元の行 (列番号の昇順) と行の境界。
    rows: Arc<Vec<Vec<(usize, f64)>>>,
    row_lo: Vec<f64>,
    row_up: Vec<f64>,
    /// 元の費用と列の境界。
    cost: Vec<f64>,
    lo: Vec<f64>,
    up: Vec<f64>,
    /// 行の符号 σ_i (`>=` だけの行は -1)。
    sigma: Vec<f64>,
    /// 列の平行移動量。
    shift: Vec<f64>,
    std: StdForm,
    /// 試作 `ENOMOTO_MIP_ROOTLP_CRASH`: 基底のない次の求解の出発の基底 ([`Self::crash_singletons`])。基底 (`basis`) とは別に持ち、
    /// 冷えた求解の道の選び方 (G5SEQ・尺度つきの写し・同時実行) は変えない。1 回の [`Self::solve`] で外す
    start_basis: Option<Vec<usize>>,
    /// `ENOMOTO_MIP_ROOTLP_CRASH=t`: 全スラックから始め、LP の手間がこれだけかかっても終わらなければ `start_basis` から解き直す (0 なら始めから使う)
    start_after: f64,
    /// 基底 (基底列の番号、長さ m。構造列 j < n、スラック n + i)。`None` なら全スラック基底から。
    basis: Option<Vec<usize>>,
    /// 直近の解 (元の空間の構造列の値)、双対 (標準形の行)、状態。
    x: Vec<f64>,
    y: Vec<f64>,
    status: Option<LpStatus>,
    /// `ENOMOTO_T_DUAL_TOL_NOISE` (既定 16): 直近の求解の仕上げが緩めた許容で最適と受け入れたときの、c·x と安全なラグランジュの下界の差の上限
    /// ([`sid::take_polish_gap`])。[`Self::objective`] はこれを引いた値を返す (受け入れのない求解では 0 で、前と同じ)
    polish_gap: f64,
    /// LP の外で足す目的の定数 ([`Self::set_objective_offset`]、既定 0)。目的値の相対差の許容の基準だけに使う。
    /// 与えられていないか、費用が `obj_off0` の費用の写しと違うあいだ (発見法などの別の目的) は `None`
    obj_off: Option<f64>,
    obj_off0: Option<(f64, Arc<[f64]>)>,
    /// 目的値の格子 ([`Self::set_objective_grid`]): 費用がこの写しと同じあいだ、整数解の c·x は刻み `.0` の倍数。
    /// [`Self::objective`] が c·x − gap を格子の点に切り上げるのに使う (gap が 0 なら使わない)
    obj_grid: Option<(f64, Arc<[f64]>)>,
    /// 今の費用が `obj_grid` の写しと同じか ([`Self::set_costs`] で付け直す)
    obj_grid_on: bool,
    /// 直近に分解した基底の LU (tableau 行用、基底が変わったら捨てる)。`lu_cache` の LU と共有することがある。
    lu: Option<Arc<super::lu::FtLu>>,
    /// 直近の最適基底とその LU (次の warm start で分解を省く)。
    lu_cache: Option<Arc<LuCache>>,
    /// 試作 `ENOMOTO_MIP_BINV_KEEP` ([`binv_keep_mode`]): 消した行のスラックがすべて基底にあった行の削除の前の LU と、位置・行の対応
    binv_keep: Option<Arc<BinvKeep>>,
    /// 試作 `ENOMOTO_MIP_LU_EXTEND` ([`lu_extend_on`]): 行を外した・足したあと標準形を作り直すまでのあいだ持ち越す、今の基底に対する
    /// 分解の列順・行順・fill の基準と、その基底 (行の追加・削除の中だけで使い、作り直しの直後に [`Self::lu_ext_finish`] が消費する)
    lu_ext: Option<(Vec<usize>, Vec<usize>, usize, Vec<usize>)>,
    /// 試作 `ENOMOTO_MIP_LU_EXTEND`: 延ばし・縮めを使ってよいか (木の探索に入ってから真、[`Self::set_lu_extend_tree`])。根の LP・根のカットの
    /// ループ (と同じ求解の根の前処理・ヒューリスティクス) では偽で、分解は今までどおり一から作る
    lu_ext_tree: bool,
    iters: u64,
    /// 制約行列の識別子 (作り直すたびに新しい値。PRICE 用の行列の使い回しに使う)。
    price_key: u64,
    /// 直前の求解が実行不能だったときの双対射線 (元の行の向き)。
    ray: Option<Vec<f64>>,
    /// 直前の求解が非有界だったときの切片問題の境界 (標準形の列ごとの下限・上限、[`Self::intercept_bounds`])。
    intercept: Option<(Vec<Option<f64>>, Vec<Option<f64>>)>,
    /// 直近の状態についての [`Self::basis`]・[`Self::reduced_costs`] の結果 (1 ノードで何度も呼ばれるので覚えておく)。
    /// 境界・行・費用・基底・解・双対を変えたら捨てる ([`Self::clear_memo`])。
    basis_memo: OnceCell<Basis>,
    rc_memo: OnceCell<Vec<f64>>,
    /// 打ち切られた求解の続きを解くときの非基底列の置き場所 (`ENOMOTO_MIP_LP_RESUME`、[`Self::solve_inner`])。
    /// 行・境界・基底が変わったら捨てる ([`Self::clear_memo`])。
    resume_nb: Option<Vec<i8>>,
    /// 試作 (`ENOMOTO_MIP_BASIS_NB`、[`Self::set_basis_nb`]): 保存した [`Basis`] の上限・下限から作った、次の求解の非基底列の
    /// 置き場所の希望 (標準形の列ごとに -1 下限、+1 上限、0 は今の推し量り [`Self::nb_hint`] のまま)。次の求解で使い切る。
    /// 行・解が変わったら捨てる ([`Self::clear_memo`])。列の境界の変更では捨てず、求解のときに今の境界と照らす
    basis_nb: Option<Vec<i8>>,
    /// 診断用 (`ENOMOTO_MIP_NB_DIAG`): 直前の [`Self::set_basis`] に渡された置き場所 (次の求解で `nb_hint` と比べる)
    nb_diag: Option<Box<super::nb_diag::Pending>>,
    /// 直近の解 `x` についての [`Self::row_activities`] の結果 (行と `x` にだけよるので、`x` か行を変えたら捨てる。
    /// 列の境界・基底を変えただけなら残し、次の求解の [`Self::nb_hint`] でも使う)。
    act_memo: OnceCell<Vec<f64>>,
    /// `ENOMOTO_MIP_ROOTLP_SCALE` (既定で使う) ([`Self::request_scale_once`]): 次の求解 1 回だけ、基底があっても行と列の尺度を調整した写しで解く
    /// ([`Self::solve_scaled`])。求解の始めに使い切る
    scale_once: bool,
    /// 両側とも無限の境界の行があるか ([`Self::free_row`]、試作 `ENOMOTO_MIP_CLQ_LAZY`)。偽なら双対・tableau の重みの確かめを省く
    has_free_rows: bool,
    /// 試作 `ENOMOTO_MIP_LPSCALE` (analysis/mip_lp_scale_20261106.md): 行と列の尺度をかけた双子 (係数 `r_i a_ij c_j`)。
    /// 本体を変える操作は双子にも写し、求解は双子で解いてから本体 (元の尺度) で確かめる ([`Self::solve_tw`])。
    tw: Option<Box<TwoStageLp>>,
    /// 双子の行の尺度 `r_i` (行と同じ並び) と列の尺度 `c_j` (2 の冪)。
    tw_rs: Vec<f64>,
    tw_cs: Arc<Vec<f64>>,
    /// 双子の基底・解が次の求解の出発点として使えるか (直前の求解を双子で解き、その後に本体の基底が外から置かれていない)。
    /// 偽なら次の求解の前に本体から写す ([`Self::tw_pull`])
    tw_sync: bool,
    /// 試作 `ENOMOTO_MIP_OBJUB` ([`crate::mip::objub::lp_hide`]): 外から与えられた境界を見せない側 (列, 上限か, 代わりに置く値)
    hide: Option<(usize, bool, f64)>,
    /// 試作 `ENOMOTO_MIP_LPSCALE=h`: 尺度なしの求解が重かったら双子を作る ([`Self::solve_once`])
    tw_lazy: bool,
    /// 試作 `ENOMOTO_MIP_DSE_COST` ([`sid::dse_cost_skip`]): 直前の求解の反復の数と、この LP の求解の手間・反復の数の合計
    /// (次の求解の見込みの手間 = 直前の反復の数 × 1 反復の手間)
    dc_last_it: Option<u64>,
    dc_ticks: f64,
    dc_iters: u64,
    /// 分解できた基底の控え ([`back`]、根のカットのループの間だけ持つ。[`Self::set_basis_back`])
    back: Option<Box<back::Back>>,
    /// 試作 `ENOMOTO_MIP_BRROW` ([`Self::set_row_units`]): 行の左辺の刻み g (列 `n + i` の境界の単位。0 の行は分けない)
    br_g: Option<Arc<Vec<f64>>>,
    /// 同じ試作: 節だけの上下限を持つ行 (行, 大域の下限, 大域の上限)。`row_lo`・`row_up` には節の値が入っている
    br_rows: Vec<(usize, f64, f64)>,
    /// 試作 `ENOMOTO_MIP_BRROW` の `e`: 分枝のために足した式の (式の番号, 行)。列 `n + br_g の長さ + 式の番号` の境界として行を締める
    br_ex: Vec<(usize, usize)>,
}

/// 試作 `ENOMOTO_MIP_LPSCALE` の双子の状態 ([`TwoStageState`]・[`LuSnapshot`] に付ける)。
#[derive(Clone)]
struct TwState {
    basis: Option<Vec<usize>>,
    x: Vec<f64>,
    lu_cache: Option<Arc<LuCache>>,
    dse_cache: Option<Arc<(Vec<usize>, Vec<f64>)>>,
    dse_age: u64,
    sync: bool,
}

/// 試作 `ENOMOTO_MIP_LPSCALE` の数 (求解、双子の反復、仕上げの反復、仕上げで基底が動いた回数、打ち切りを採った回数、実行不能を採った回数、
/// 本体で解き直した回数、時間・反復の上限、双子を作った LP の数、仕上げの秒 (マイクロ秒)、双子の秒 (マイクロ秒))
/// 、確かめで仕上げを省いた回数、確かめで外れて仕上げた回数、確かめの秒 (マイクロ秒))
/// 、`h` で重い求解を見て双子に切り替えた回数)
pub(crate) static LPSCALE_STATS: [std::sync::atomic::AtomicU64; 15] = [const { std::sync::atomic::AtomicU64::new(0) }; 15];

/// `ENOMOTO_MIP_LPSCALE` の数を表示する (`ENOMOTO_MIP_LPSCALE_LOG`、MIP の終わりに呼ぶ)
/// 試作 `ENOMOTO_MIP_PRIMAL_DEL` ([`TwoStageLp::primal_before_delete`]) を使うか
thread_local! {
    /// 診断 `ENOMOTO_MIP_PRIMAL_DEL_LOG`: 直前に効いているカット (スラックが非基底の行) を外したか (外した後の最初の求解の反復を出す)
    static DEL_PENDING: std::cell::Cell<Option<(usize, u64)>> = const { std::cell::Cell::new(None) };
}

fn primal_del_on() -> bool {
    env_str!("ENOMOTO_MIP_PRIMAL_DEL").is_some_and(|v| v != "0" && v != "off")
}

pub(crate) fn lpscale_report() {
    if env_def!("ENOMOTO_MIP_LPSCALE", "h").is_none_or(|v| v == "0") {
        return;
    }
    let g = |k: usize| LPSCALE_STATS[k].load(std::sync::atomic::Ordering::Relaxed);
    eprintln!(
        "LPSCALE: lps {} solves {} tw_iters {} polish_iters {} polish_moved {} objbound {} infeas {} fallback {} limit {} polish_s {:.2} tw_s {:.2} check_ok {} check_fail {} check_s {:.2} switched {}",
        g(8), g(0), g(1), g(2), g(3), g(4), g(5), g(6), g(7), g(9) as f64 * 1e-6, g(10) as f64 * 1e-6, g(11), g(12), g(13) as f64 * 1e-6, g(14)
    );
}

/// 試作 `ENOMOTO_MIP_LPSCALE=h` (analysis/mip_lp_scale_20261106.md の改良 (11-08)): 尺度なしの LP の求解が重かった (1 回が
/// `ENOMOTO_T_MIP_LPSCALE_HEAVY_SECS` 秒 (既定 1) 以上、または数値の破綻) のを見て立てる印。立った後に作る LP (サブ MIP・再スタート・
/// 潜りの写しなど) は作るときに双子を持つ。外側の求解の始めに下ろす ([`lpscale_disarm`])
static LPSCALE_ARMED: crate::solve_id::Val<bool> = crate::solve_id::Val::new(|| false);

thread_local! {
    /// このスレッドの直近の求解 ([`TwoStageLp::solve_inner`]) が、止める合図 ([`ExtStop::Cancelled`]) で結論なしに戻ったか
    static LAST_CANCELLED: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

pub(crate) fn lpscale_disarm() {
    LPSCALE_ARMED.store(false, std::sync::atomic::Ordering::Relaxed);
}

/// `ENOMOTO_MIP_LPSCALE` の形: 0 使わない、1 作るときから (条件 [`TwoStageLp::attach_tw`])、2 重い求解を見てから (`h`)
fn lpscale_mode() -> u8 {
    match env_def!("ENOMOTO_MIP_LPSCALE", "h") {
        None | Some("0") => 0,
        Some("h") => 2,
        Some(_) => 1,
    }
}

fn lpscale_add(k: usize, v: u64) {
    LPSCALE_STATS[k].fetch_add(v, std::sync::atomic::Ordering::Relaxed);
}

/// 試作 `ENOMOTO_MIP_BASIS_NB` ([`TwoStageLp::set_basis_nb`]) を、場所 `site` (`t` 木のノードの基底の復元、`s` サブ MIP の根、
/// `b` 裏のカットの写しの根 (と解探索のスレッドの根)、`w` 主の根の LP が 1 秒以上の問題の裏のカットの写しの根だけ、`r` 再スタートの後の根、`p` 前処理の LP による固定の基底からの根 (root_probe)) で使うか。`1` なら全部、`t,s` のようにカンマ区切りで場所を選ぶ
pub fn basis_nb_on(site: char) -> bool {
    match env_def!("ENOMOTO_MIP_BASIS_NB", "t") {
        None | Some("0") | Some("off") => false,
        Some("1") => true,
        Some(v) => v.split(',').any(|s| s.trim().starts_with(site)),
    }
}

/// [`basis_nb_on`] のどれかの場所で使うか。
pub fn basis_nb_any() -> bool {
    matches!(env_def!("ENOMOTO_MIP_BASIS_NB", "t"), Some(v) if v != "0" && v != "off")
}

/// 診断: [`TwoStageLp::set_basis_nb`] の希望を使った求解の数、今の境界で有効だった希望の数、推し量りから変えた数。
pub static BASIS_NB_STATS: [std::sync::atomic::AtomicU64; 3] = [const { std::sync::atomic::AtomicU64::new(0) }; 3];

/// [`TwoStageLp::price_key`] の発行元。
static NEXT_PRICE_KEY: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(1);

fn new_price_key() -> u64 {
    NEXT_PRICE_KEY.fetch_add(1, std::sync::atomic::Ordering::Relaxed)
}

/// `ENOMOTO_MIP_ROOTLP_SAFEBD` (既定で使う、`0`・`off` で使わない。analysis/rootlp_iter_20261211 の 6.2 節): 根の LP が時間切れ・打ち切りで
/// 終わったとき、下界なし (-inf) の代わりに、止めたときの基底の双対 y からラグランジュの下界
/// `L(y) = b·y + Σ_j min_{lb_j <= x_j <= ub_j} (c - A^T y)_j x_j` (標準形 `A x = b`、どの y でも正しい) を安全側に丸めて出す
pub(crate) fn rootlp_safebd_on() -> bool {
    env_def!("ENOMOTO_MIP_ROOTLP_SAFEBD", "1").is_some()
}

/// [`rootlp_safebd_on`] の下界の置き場 (行の数, 下界 (LP の座標、定数を含む)) の最大。同じ LP の写し (尺度つき・同時実行の別スレッドの二段解法
/// など) の下界はどれも同じ LP の最適値の下界なので、最大を採ってよい。写しを解く別スレッドにも [`SafebdScope`] で渡す
/// 3 つ目は、行の右辺の丸めで下界が動きうる幅 ([`TwoStageLp::rhs_round`])
#[derive(Default)]
pub(crate) struct SafebdSinkIn {
    rec: std::sync::Mutex<Option<(usize, f64, f64)>>,
    /// `ENOMOTO_MIP_ROOTLP_BDSTOP`: 途中の下界がここに届いたら求解を止める打ち切り値 ([`rootbd_set`])
    stop: std::sync::Mutex<Option<RootBd>>,
}
pub(crate) type SafebdSink = Arc<SafebdSinkIn>;

/// `ENOMOTO_MIP_ROOTLP_BDSTOP` (既定 `1`、`0` で前の動き。analysis/rootbd_20261228): 根の LP の途中で、双対からの安全な下界が打ち切り値に届いたら止める。
/// `log` は届いた時刻を出すだけで止めない。届くまでの道筋はどちらも変わらない。根の LP の置き場 ([`SafebdSink`]) に持たせるので、この LP を解くスレッドと
/// 同時実行の写しだけに伝わり、並行して別の LP (整数を解の値に固定した LP・同じプロセスの別の求解) を解くスレッドには当たらない
#[derive(Clone)]
pub(crate) struct RootBd {
    /// 打ち切り値 (LP の座標、LP の定数を含む)
    pub cut: f64,
    pub t0: std::time::Instant,
    pub id: u64,
    /// 前に見てからの LP の手間が、見る手間の何倍たまったら見るか (0 なら毎反復。見る手間を LP の手間に対して小さく保つ)
    pub every: u64,
    /// 根の LP の行・列の数 (同じスレッドが解く縮めた LP などに当てない)
    pub dim: (usize, usize),
    /// 届いた側が、安全な下界を記録した後に立てる、同時実行の相手 (内点法など) を止める合図 (主の側が渡したもの)
    pub halt: Option<Arc<std::sync::atomic::AtomicBool>>,
    /// `halt` を立てたのがこの機構か
    pub fired: Arc<std::sync::atomic::AtomicBool>,
}

/// このスレッドの置き場に [`RootBd`] を置く・外す
pub(crate) fn rootbd_set(v: Option<RootBd>) {
    SAFEBD_SINK.with(|c| {
        if let Some(s) = c.borrow().as_ref() {
            *s.stop.lock().unwrap_or_else(|e| e.into_inner()) = v;
        }
    });
}

thread_local! {
    /// [`rootlp_safebd_on`]: このスレッドの求解が時間・反復の上限で止まったら下界を記録する置き場 (なければ記録しない)
    static SAFEBD_SINK: std::cell::RefCell<Option<SafebdSink>> = const { std::cell::RefCell::new(None) };
}

/// [`rootlp_safebd_on`]: このスレッドで、これからの求解が時間・反復の上限で止まったときの下界を記録し始める
pub(crate) fn safebd_begin() {
    SAFEBD_SINK.with(|c| *c.borrow_mut() = Some(Arc::default()));
}

/// `ENOMOTO_MIP_SBCAPLB` (既定、強分枝の子の LP、`crate::mip::solver`): 前の置き場を退けて新しい置き場で記録を始める (戻すのは [`safebd_pop`])。
/// 根の LP の記録 ([`safebd_begin`]) の最中に呼ばれても、そちらの置き場を壊さない
pub(crate) fn safebd_push() -> Option<SafebdSink> {
    SAFEBD_SINK.with(|c| c.replace(Some(Arc::default())))
}

thread_local! {
    /// 試作 `ENOMOTO_MIP_SBLPP`: このスレッドの直前の求解が上限で止まって安全な下界を記録したときの (行の数, 下界 (LP の座標、定数を含む), その y の被約費用)
    static STOP_RC: std::cell::RefCell<Option<(usize, f64, Vec<f64>)>> = const { std::cell::RefCell::new(None) };
}

/// 試作 `ENOMOTO_MIP_SBLPP`: [`STOP_RC`] を取り出す (求解の前にも呼んで古い値を捨てる)
pub(crate) fn take_stop_rc() -> Option<(usize, f64, Vec<f64>)> {
    STOP_RC.with(|c| c.borrow_mut().take())
}

/// [`safebd_push`] の記録をやめて前の置き場に戻し、記録した下界の最大 (行の数, 下界 (LP の座標、定数を含む), 右辺の丸めの幅) を返す
pub(crate) fn safebd_pop(prev: Option<SafebdSink>) -> Option<(usize, f64, f64)> {
    SAFEBD_SINK.with(|c| c.replace(prev)).and_then(|s| *s.rec.lock().unwrap_or_else(|e| e.into_inner()))
}

/// [`rootlp_safebd_on`]: 記録をやめ、記録した下界の最大 (行の数, 下界, 右辺の丸めの幅) を返す (別スレッドの写しが後から書いても、もう読まない)
pub(crate) fn safebd_end() -> Option<(usize, f64, f64)> {
    SAFEBD_SINK.with(|c| c.borrow_mut().take()).and_then(|s| *s.rec.lock().unwrap_or_else(|e| e.into_inner()))
}

/// このスレッドの根の LP の文脈 (下界の置き場と、試作 `ENOMOTO_MIP_ROOTLP_PERTURB` の摂動の係数)。別スレッドに渡す用
fn safebd_sink() -> (Option<SafebdSink>, f64) {
    (SAFEBD_SINK.with(|c| c.borrow().clone()), crate::simplex::root_perturb_mult())
}

/// 別スレッドで写しを解く間、そのスレッドに根の LP の文脈 ([`safebd_sink`]) を置き、抜けるときに前の値へ戻す
struct SafebdScope(Option<SafebdSink>, f64);

impl SafebdScope {
    fn enter(s: (Option<SafebdSink>, f64)) -> Self {
        let prev_m = crate::simplex::set_root_perturb_mult(s.1);
        SafebdScope(SAFEBD_SINK.with(|c| c.replace(s.0)), prev_m)
    }
}

impl Drop for SafebdScope {
    fn drop(&mut self) {
        let prev = self.0.take();
        SAFEBD_SINK.with(|c| *c.borrow_mut() = prev);
        crate::simplex::set_root_perturb_mult(self.1);
    }
}

/// 置き場に下界を足す (同じ行の数の値との最大)
fn safebd_record(s: &SafebdSink, m: usize, lb: f64, round: f64) {
    let mut g = s.rec.lock().unwrap_or_else(|e| e.into_inner());
    if !g.is_some_and(|(m0, v0, _)| m0 == m && v0 >= lb) {
        *g = Some((m, lb, round));
    }
}

thread_local! {
    /// 試作 `ENOMOTO_MIP_CUT_LP_CAP_ROBUST` (根のカットのループ、`crate::mip::separation`): 次の 1 回の求解だけ、時間・反復の上限で
    /// 止まったら止まった基底・DSE 重み・置き場所を残す (`ENOMOTO_MIP_LP_RESUME` と同じ。`d` で上限を倍にして続けるため)
    pub(crate) static FORCE_RESUME_ONCE: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// 同じく `p`: 次の 1 回の求解だけ、反復が `from` に達した後は双対の目的値の進みで打ち切る ((from, window, frac, 出発の目的値 (元の座標)))
    pub(crate) static PROGRESS_STOP_ONCE: std::cell::Cell<Option<(usize, usize, f64, f64)>> = const { std::cell::Cell::new(None) };
    /// このスレッドの基底のない求解を同時実行にするときのスレッド数 ([`TwoStageLp::solve`]。1 なら同時実行しない)。
    static COLD_RACE_THREADS: std::cell::Cell<usize> = const { std::cell::Cell::new(1) };
    /// `ENOMOTO_MIP_G5SEQ` (2026-11-18 から既定、`=0` で使わない。analysis/vsscip_slow_20261118/g5/README.md): 1 スレッドの MIP の入口
    /// ([`crate::mip::solve_mip`]) が立てる。立っていて同時実行をしない (`COLD_RACE_THREADS` が 1) 基底のない大きい求解は、
    /// 二段解法に反復の上限を付け、上限に当たれば同じスレッドで内点法 + クロスオーバーに切り替える ([`TwoStageLp::solve_seq_ipm`])
    static SEQ_IPM: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// [`SEQ_IPM`] を設定し、前の値を返す。
pub(crate) fn set_seq_ipm(on: bool) -> bool {
    SEQ_IPM.with(|c| c.replace(on))
}

/// 試作 `ENOMOTO_MIP_G5SEQ_CONT` (既定では使わない、`=1` で使う。analysis/regress_20261205/triptim1.md の 4 節): G5SEQ の上限に着いたら、内点法 +
/// クロスオーバーだけに切り替えず、止めた二段解法の続きと手間で交互に回して先に結論を出した方を採る ([`TwoStageLp::seq_ipm_cont`])。
/// triptim1 の 1 スレッドでは、二段解法が上限の 6.6 倍の反復で端数 2 本の頂点に着くのに、上限で内点法の端数 599 本の頂点に切り替わって
/// 600 秒で解けなくなっていた。chromaticindex512-7 では内点法 + クロスオーバーが先に着く (上限の得を残す)
pub(crate) fn g5seq_cont_on() -> bool {
    env_str!("ENOMOTO_MIP_G5SEQ_CONT").is_some_and(|v| v != "0")
}

/// 試作 `ENOMOTO_MIP_G5SEQ_CONT` の `q` (既定では使わない。analysis/g5q_20261206): [`g5seq_cont_on`] の形を、`ENOMOTO_MIP_G5SEQ_SCALE_CAP`
/// によらず使う。内点法 + クロスオーバーが先に結論を出しても尺度の比べ (二段解法) をすぐには止めず、内点法の側が使ったのと同じ手間だけ
/// 続けさせる ([`crate::cancel::WorkRace::set_grace`])。その間に二段解法も結論を出したら、整数の列の端数の少ない頂点を採る (同じなら二段解法)。
/// 整数の列は MIP の根の LP の求解の前に [`set_g5q_int`] で渡す (渡されていなければ端数を比べず、内点法の頂点を採る)
pub(crate) fn g5seq_cont_q() -> bool {
    env_str!("ENOMOTO_MIP_G5SEQ_CONT").is_some_and(|v| v.contains('q'))
}

/// 試作 `ENOMOTO_MIP_G5SEQ_CONT` の `t` (既定では使わない。analysis/rootheavy_20261228): 内点法 + クロスオーバーを始める時を、G5SEQ の反復の上限でなく
/// 手間の見込みで決める ([`crate::cancel::WorkRace::new_alt`])
fn g5seq_cont_t() -> bool {
    env_str!("ENOMOTO_MIP_G5SEQ_CONT").is_some_and(|v| v.contains('t'))
}

thread_local! {
    /// [`g5seq_cont_q`] の端数の比べに使う (整数の列の印, 整数とみなす距離)
    static G5Q_INT: std::cell::RefCell<Option<(Vec<bool>, f64)>> = const { std::cell::RefCell::new(None) };
}

/// [`g5seq_cont_q`] の端数の比べに使う整数の列を、このスレッドに置く (`None` で外す)
pub(crate) fn set_g5q_int(v: Option<(Vec<bool>, f64)>) {
    G5Q_INT.with(|c| *c.borrow_mut() = v);
}

/// [`g5seq_cont_q`] の行を出すか (`ENOMOTO_MIP_LOG` のとき。道筋は変えない)
fn g5q_log() -> bool {
    env_str!("ENOMOTO_MIP_LOG").is_some()
}

/// `ENOMOTO_MIP_G5SEQ_KEEP` (既定で使う、`0`・`off` で使わない。analysis/rootlp_iter_20261211 の 6.1 節): G5SEQ の二段解法が上限に着いた
/// ときの基底・DSE の重み・非基底の置き場所を残し (`ENOMOTO_MIP_LP_RESUME` と同じ仕組みを、上限の求解 1 回だけに使う)、内点法 +
/// クロスオーバーが失敗したり内点法に入れなかったりしたときの解き直しを、全スラック基底からではなく止めた所から続ける。
/// s250r10 (1T) では上限 140807 反復で止めた後に全スラック基底から 158605 反復を解き直していた
fn g5seq_keep_on() -> bool {
    env_def!("ENOMOTO_MIP_G5SEQ_KEEP", "1").is_some()
}

/// `ENOMOTO_MIP_ROOTLP_CRASH` の値 (既定は `t`、`0`・`off` で切る (`None`)): 根の LP の手間が基準に着いても終わらないとき、1 つの行にしか出ない列の基底から
/// 解き直す ([`MipLp::crash_singletons`]、analysis/rootlp_20261224)
pub(crate) fn rootlp_crash() -> Option<&'static str> {
    env_def!("ENOMOTO_MIP_ROOTLP_CRASH", "t")
}

/// `ENOMOTO_MIP_G5SEQ` が有効か (既定で有効、`0`・`off` で無効)。
pub(crate) fn g5seq_on() -> bool {
    env_def!("ENOMOTO_MIP_G5SEQ", "1").is_some()
}

thread_local! {
    /// 試作 `ENOMOTO_MIP_ROOTLP_BOTH`: 次の基底のない同時実行 1 回だけ、負けた側を止めずに続ける ((待ちの比 k, 待ちの絶対の上限 (秒), 待ちの下限 (秒)))
    static BOTH_REQ: std::cell::Cell<Option<(f64, f64, f64)>> = const { std::cell::Cell::new(None) };
    /// 同じく、続けている負けた側 ([`TwoStageLp::solve_race_both`] が置き、[`take_both_loser`] で取り出す)
    static BOTH_LOSER: std::cell::RefCell<Option<BothLoser>> = const { std::cell::RefCell::new(None) };
}

/// 試作 `ENOMOTO_MIP_ROOTLP_BOTH`: このスレッドの次の基底のない同時実行 1 回だけ、勝った側の後も負けた側を止めずに続ける。
/// 負けた側は勝った側の時間の `ratio` 倍 (少なくとも `min_secs`、多くとも `max_secs`) まで続け、それを過ぎたら止める。
pub(crate) fn request_both(ratio: f64, max_secs: f64, min_secs: f64) {
    BOTH_REQ.with(|c| c.set(Some((ratio, max_secs, min_secs))));
    BOTH_LOSER.with(|c| *c.borrow_mut() = None);
}

/// [`request_both`] の取り消し (同時実行が起きなかったときの残りも消す) と、続けている負けた側の取り出し。
pub(crate) fn take_both_loser() -> Option<BothLoser> {
    BOTH_REQ.with(|c| c.set(None));
    BOTH_LOSER.with(|c| c.borrow_mut().take())
}

type RaceWon = (Vec<f64>, Option<(Vec<f64>, Vec<Option<usize>>)>);

enum BothMsg {
    /// 内点法 + クロスオーバーの最適な頂点 (標準形の空間) と仕上げの記録。得られなければ `None`
    Ipm(Option<RaceWon>),
    /// 二段解法で解いた LP の写し
    Simplex(LpStatus, Box<TwoStageLp>, u8),
}

/// 試作 `ENOMOTO_MIP_ROOTLP_BOTH`: 根の LP の同時実行で負けた側 (裏で続いている)。落とすと止める。
pub struct BothLoser {
    /// 負けた側 ("ipm" または "simplex")
    pub kind: &'static str,
    rx: std::sync::mpsc::Receiver<BothMsg>,
    cancel: Arc<std::sync::atomic::AtomicBool>,
    /// 内点法側の頂点を当てはめる元の LP (基底のない写し)
    base: Option<Box<TwoStageLp>>,
    lim: SolveLimits,
    /// 勝った側の時間 (同時実行の始めから)
    pub win_secs: f64,
    /// 負けた側を止める時刻
    pub give_up: std::time::Instant,
    t0: std::time::Instant,
}

impl Drop for BothLoser {
    fn drop(&mut self) {
        self.cancel.store(true, std::sync::atomic::Ordering::SeqCst);
    }
}

impl BothLoser {
    /// 待たずに見る (試作 `ENOMOTO_MIP_RACEVTX`): 負けた二段解法がまだ解いていれば `None`。終わっていれば `Some`
    /// (最適ならその頂点を基底解にした LP と、同時実行の始めから届くまでの時間。解けなかった・止まった・内点法側なら `Some(None)`)。
    pub fn try_take(&mut self) -> Option<Option<(TwoStageLp, f64)>> {
        let msg = match self.rx.try_recv() {
            Ok(m) => m,
            Err(std::sync::mpsc::TryRecvError::Empty) => {
                if std::time::Instant::now() < self.give_up {
                    return None;
                }
                self.cancel.store(true, std::sync::atomic::Ordering::SeqCst);
                return Some(None);
            }
            Err(std::sync::mpsc::TryRecvError::Disconnected) => return Some(None),
        };
        let secs = self.t0.elapsed().as_secs_f64();
        match msg {
            BothMsg::Simplex(st, lp, _) => Some((st == LpStatus::Optimal).then(|| (*lp, secs))),
            BothMsg::Ipm(_) => Some(None),
        }
    }

    /// 負けた側の結果を `until` (と止める時刻の早い方) まで待つ。最適に解けていれば、その頂点を基底解にした LP と、
    /// 同時実行の始めから届くまでの時間を返す。待ちきれない・解けなかったら `None` (負けた側は止める)。
    pub fn wait(mut self, until: std::time::Instant) -> Option<(TwoStageLp, f64)> {
        let end = until.min(self.give_up);
        let msg = self.rx.recv_timeout(end.saturating_duration_since(std::time::Instant::now())).ok();
        self.cancel.store(true, std::sync::atomic::Ordering::SeqCst);
        let secs = self.t0.elapsed().as_secs_f64();
        match msg? {
            BothMsg::Simplex(st, lp, _) => (st == LpStatus::Optimal).then(|| (*lp, secs)),
            BothMsg::Ipm(w) => {
                let (x, duals) = w?;
                let mut lp = self.base.take()?;
                let st = lp.adopt_ipm_vertex(&x, duals, &self.lim, false, self.t0);
                lp.status = Some(st);
                (st == LpStatus::Optimal).then(|| (*lp, secs))
            }
        }
    }
}

/// このスレッドの基底のない求解の同時実行のスレッド数を設定し、前の値を返す ([`crate::mip::solve_mip`] が入口で
/// `threads` に、木の探索の従のスレッドを始めるときに 1 にする)。
pub(crate) fn set_cold_race_threads(k: usize) -> usize {
    COLD_RACE_THREADS.with(|c| c.replace(k.max(1)))
}

/// このスレッドの [`set_cold_race_threads`] の値。
pub(crate) fn cold_race_threads() -> usize {
    COLD_RACE_THREADS.with(|c| c.get())
}

/// 診断用 [`TwoStageLp::diag_both`] の結果。
pub struct BothDiag {
    /// 二段解法で解いた写しと状態、時間 (始めからの秒)。
    pub lp_s: TwoStageLp,
    pub st_s: LpStatus,
    pub t_simplex: f64,
    /// 内点法 + クロスオーバーの頂点を採った写しと状態 (最適な頂点が得られなければ `None`)。
    pub lp_i: TwoStageLp,
    pub st_i: Option<LpStatus>,
    /// 内点法が終わった時刻・クロスオーバーまで終わった時刻 (始めからの秒)、頂点を採る手間 (秒)。
    pub t_ipm: Option<f64>,
    pub t_xo: f64,
    pub t_adopt: f64,
}

/// [`TwoStageLp::interior_point`] の結果 (元の空間の構造列の値)。
pub struct InteriorPoint {
    /// 内点法の解。
    pub x: Vec<f64>,
    /// クロスオーバーの押し出しで作った (基底 (標準形の列番号), 頂点 (主実行可能でなければ `None`))。
    /// 基底は双対実行可能とは限らない。
    pub vertex: Option<(Vec<usize>, Option<Vec<f64>>)>,
    /// 試作 `ENOMOTO_MIP_FIXMORE` の `u`: 費用つきの点の双対 `y` のラグランジュ下界 `L(y)` (元の単位、MIP の定数項は含まない) と
    /// 構造列の被約費用 `c - A^T y` (`lagrange_std`)。どの `y` でも正しい下界。
    pub lag: Option<(f64, Vec<f64>)>,
    /// 試作 `ENOMOTO_MIP_HO4_ACFIX` の `d`: 費用 0 の点の双対 `y` (最大の絶対値で 1 に揃えたもの) の、費用 0 のラグランジュ下界 `L(y)`
    /// (0 以下) と構造列の被約費用 `-A^T y`。実行可能などの点でも `Σ_j d_j (x_j - 境界) = -L` なので、`d_j > 0` の列は
    /// `x_j - 下限 <= -L / d_j` (`d_j < 0` なら上限の側) を満たす (費用 0・上界 0 の被約費用の固定)
    pub acdual: Option<(f64, Vec<f64>)>,
    /// 試作 `ENOMOTO_MIP_POLISH_IPM` (src/mip/mod.rs `polish_ipm`): 費用つきの点の双対 (標準形の行、近似。符号は内点法の向きのまま)
    pub y: Option<Vec<f64>>,
}

/// 状態の保存 (強分岐用)。
#[derive(Clone)]
pub struct TwoStageState {
    lo: Vec<f64>,
    up: Vec<f64>,
    basis: Option<Vec<usize>>,
    x: Vec<f64>,
    y: Vec<f64>,
    status: Option<LpStatus>,
    lu_cache: Option<Arc<LuCache>>,
    dse_cache: Option<Arc<(Vec<usize>, Vec<f64>)>>,
    dse_age: u64,
    /// 試作 `ENOMOTO_MIP_LPSCALE` の双子の状態
    tw: Option<Box<TwState>>,
    /// 節だけの上下限を持つ行 (行, 下限, 上限)
    br: Vec<(usize, f64, f64)>,
}

/// 取り出した LU キャッシュと DSE 重み ([`TwoStageLp::lu_snapshot`]。どちらも `Arc` の共有)。分枝で潜らない側の
/// 兄弟ノードと一緒に持ち、兄弟へ戻って親の基底を置いたときに [`TwoStageLp::adopt_lu_snapshot`] で戻して分解を省く。
#[derive(Clone)]
pub struct LuSnapshot {
    /// 本体の LU (試作 `ENOMOTO_MIP_LPSCALE` で本体の仕上げを省いたときは `None`、双子の LU だけ)。
    lu: Option<Arc<LuCache>>,
    /// `lu` の基底の DSE 重み (基底位置の順)。
    dse: Option<Arc<(Vec<usize>, Vec<f64>)>>,
    /// 取り出したときの行列の識別子 ([`TwoStageLp::price_key`]。行の追加・削除で変わる)。
    price_key: u64,
    /// 試作 `ENOMOTO_MIP_LPSCALE` の双子の LU
    tw: Option<Box<LuSnapshot>>,
}

/// 試作 `ENOMOTO_XO_MIP_SCALE=1` (既定では使わない。analysis/rootlp_ipm_fail_20261105.md): MIP の LP の内点法 + クロスオーバー
/// (根の LP の競争・解き直し) を、行と列の尺度をそろえた写し ([`scale_factors`]、2 の冪) の標準形で解く。解は `x = c x'`、双対は
/// `y = r y'` で元の尺度に戻す (基底は尺度によらない)。目的値は尺度によらないので、二段解法と共有する下界もそのまま使える。
/// momentum1 の根の LP: 元の尺度では双対の乗数が 1e7〜1e12 で、内点法が停滞し、押し出しの基底からの仕上げの単体法も破綻した
/// (LP 単独の入口 (前処理で尺度をそろえる) では 14.7 秒で解ける)。
struct IpmScale {
    std: StdForm,
    /// 仕上げに非基底の向きを渡さないか (係数の幅が `ENOMOTO_T_XO_MIP_SCALE_NOHINT_RANGE` (既定 1e8) 以上。momentum1 (幅 7.9e9) は
    /// 渡すと仕上げが 1.5 → 15.5 秒、satellites2-40 (6.6e5) は渡さないと 7.3 → 59.9 秒。この 2 問だけで決めた値)
    no_hint: bool,
    rs: Vec<f64>,
    cs: Vec<f64>,
    sc_shift: Vec<f64>,
    shift: Vec<f64>,
}


/// 内点法 + クロスオーバーを (`sc` があれば尺度をそろえた写しで) 解き、解 (標準形の構造列の空間) と記録した双対を元の尺度に戻す。
/// 試作 `ENOMOTO_MIP_IPMRC` (analysis/ipmrc_20261111.md、既定では使わない) に文字 `c` が入っているか。`u`: 根の LP の同時実行で
/// 内点法の点が手に入ったら、その双対のラグランジュ下界と被約費用を被約費用による固定に使う (`src/mip/xolazy.rs` の
/// `ipmrc_store`)。`w`: 二段解法が先に最適で終わっても内点法の点が届くまで待つ (採るのは二段解法の結果)。`t`: `u` の固定を
/// 再スタートの判断には使わず、木に入るときに足す (`ipmrc_tree_start`)
pub(crate) fn ipmrc_has(c: char) -> bool {
    env_str!("ENOMOTO_MIP_IPMRC").is_some_and(|v| v.contains(c))
}

/// 診断 `ENOMOTO_MIP_XOLAZY_LOG` (analysis/xolazy_20261111.md、振る舞いは変えない) が立っているか
pub(crate) fn xolazy_log() -> bool {
    env_str!("ENOMOTO_MIP_XOLAZY_LOG").is_some()
}

/// 基底のない LP の同時実行 ([`TwoStageLp::solve_race`]) の記録 (診断 `ENOMOTO_MIP_XOLAZY_LOG`)。秒はどれも同時実行の始めから。
#[derive(Clone, Debug, Default)]
pub struct RaceDiag {
    /// 勝った側: `simplex` 二段解法・`ipm` 内点法 + クロスオーバー (最適基底をそのまま採った)・`ipm_resolve` (頂点から解き直した)・
    /// `none` (内点法側も結論なし、二段解法で解き直した)
    pub winner: &'static str,
    /// 勝ち負けが決まった時刻 (二段解法が勝ったときはその終わり、内点法が勝ったときは頂点が届いた時刻)
    pub t_win: f64,
    /// 勝ち負けが決まった時点までに内点法が終わっていればその時刻
    pub t_ipm: Option<f64>,
    /// 同じく押し出しが終わっていれば (仕上げの単体法の始め) その時刻
    pub t_push: Option<f64>,
    /// 同じく仕上げが終わっていればその時刻
    pub t_xo: Option<f64>,
    /// 同時実行を抜けた時刻 (内点法が勝ったときは頂点を採る・解き直しを含む)
    pub t_end: f64,
    /// 内点法が勝った (最適で終わった) ときの、ラグランジュ緩和の下界 `L(y)` の最適値との差 (最適な双対の `L` − その双対の `L`、
    /// 0 以上なら弱い)。`simplex` は止められた二段解法が最後に下界を計算した途中の基底の双対、`ipm` は内点法の双対 (押し出しの前)。
    /// 無限の境界の向きに被約費用がある列があれば `inf`
    pub gap_simplex: Option<f64>,
    pub gap_ipm: Option<f64>,
    /// 最適な双対 (この LP の双対) のラグランジュ下界と主の目的値の差 (双対の精度と余裕の分)
    pub gap_opt: Option<f64>,
    /// 内点法の双対のラグランジュ下界 (元の列の単位の目的値、定数項 `offset` は含まない。浮動小数の誤差の余裕を引いた値)
    pub lb_ipm: Option<f64>,
    /// 同時実行で共有した下界 (二段解法の途中の基底からの値) の最適値との差
    pub gap_shared: Option<f64>,
    /// 構造列の被約費用 (最小化形): 最適な双対・途中の基底の双対・内点法の双対
    pub d_opt: Option<Vec<f64>>,
    pub d_simplex: Option<Vec<f64>>,
    pub d_ipm: Option<Vec<f64>>,
    /// 診断 `ENOMOTO_MIP_IPMRC_WAIT`: 二段解法が勝った後、内点法の点を待った秒
    pub t_wait: Option<f64>,
}

thread_local! {
    static RACE_DIAG: std::cell::RefCell<Option<RaceDiag>> = const { std::cell::RefCell::new(None) };
}

/// このスレッドで最後に記録した同時実行の記録を取り出す (診断 `ENOMOTO_MIP_XOLAZY_LOG`)
pub fn take_race_diag() -> Option<RaceDiag> {
    RACE_DIAG.with(|d| d.borrow_mut().take())
}

fn xolazy_record(winner: &'static str, t0: std::time::Instant, stamp: Option<&super::crossover::XoStamp>, t_win: Option<f64>) {
    let Some(stamp) = stamp else { return };
    let t_end = t0.elapsed().as_secs_f64();
    let a = stamp.lock().map(|a| a.t).unwrap_or([None; 3]);
    let f = |t: Option<std::time::Instant>| t.map(|t| t.saturating_duration_since(t0).as_secs_f64());
    let d = RaceDiag { winner, t_win: t_win.unwrap_or(t_end), t_ipm: f(a[0]), t_push: f(a[1]), t_xo: f(a[2]), t_end, ..Default::default() };
    RACE_DIAG.with(|r| *r.borrow_mut() = Some(d));
}

/// [`TwoStageLp::std_lower_bound_safe`] の中身 (二段解法の途中の確かめ [`RootBd`] でも使う)
pub(crate) fn lower_bound_safe_at(std: &StdForm, y: &[f64]) -> f64 {
    if y.len() != std.n_rows || y.iter().any(|v| !v.is_finite()) {
        return f64::NEG_INFINITY;
    }
    let eps = f64::EPSILON;
    let ymax = y.iter().fold(0.0f64, |a, v| a.max(v.abs()));
    let tiny = sid::lb_tiny(ymax);
    let mut lb = 0.0f64;
    let mut mag = 0.0f64;
    let mut terms = 0usize;
    for (b, yi) in std.b.iter().zip(y) {
        let t = b * yi;
        lb += t;
        mag += t.abs();
        terms += 1;
    }
    for j in 0..std.n_total {
        let mut d = std.c[j];
        let mut dm = std.c[j].abs();
        let mut k = 0usize;
        for &(i, a) in std.cols.col(j) {
            let t = a * y[i];
            d -= t;
            dm += t.abs();
            k += 1;
        }
        let e = (k as f64 + 2.0) * eps * dm;
        let (lo, hi) = (std.lb[j], std.ub[j]);
        // d を [d - e, d + e] のどこに取っても下界になる値: 下の境界に掛かる (d - e > 0) か、上の境界に掛かる (d + e < 0) か、
        // 両方の向きがありうるなら両方の境界で小さい方
        let t = if d - e > 0.0 {
            if lo.is_finite() { (d - e) * lo.max(0.0) + (d + e) * lo.min(0.0) } else if d > tiny { return f64::NEG_INFINITY; } else { 0.0 }
        } else if d + e < 0.0 {
            if hi.is_finite() { (d + e) * hi.max(0.0) + (d - e) * hi.min(0.0) } else if -d > tiny { return f64::NEG_INFINITY; } else { 0.0 }
        } else {
            // |d| <= e: 両端の値の小さい方 (無限の境界は 0 とみなす。|d| <= e は tiny よりずっと小さい)
            let f = |x: f64| if x.is_finite() { ((d - e) * x).min((d + e) * x) } else { 0.0 };
            f(lo).min(f(hi))
        };
        if !t.is_finite() {
            return f64::NEG_INFINITY;
        }
        lb += t;
        mag += t.abs();
        terms += 1;
    }
    lb - (terms as f64 + 1.0) * eps * mag
}

/// 標準形の行の双対 `y` (どの `y` でもよい) からラグランジュ緩和の下界 `L(y) = b·y + Σ_j min_{l_j <= x_j <= u_j} (c - A^T y)_j x_j`
/// (標準形の目的の単位、浮動小数の誤差の余裕を引いた値) と構造列の被約費用を返す。無限の境界の向きに被約費用がある列があれば `L = -inf`。
thread_local! {
    /// 診断 `ENOMOTO_MIP_SBCAPPEN` の `g` ([`StopDual`]): `Some` の間だけ、反復の上限で止まったときに書く
    static STOP_DUAL: std::cell::Cell<Option<StopDual>> = const { std::cell::Cell::new(None) };
}

/// 反復の上限で止めた時点の双対 `y1` の下界が −∞ のときの内訳 (LP の座標、定数を含む)
#[derive(Clone, Copy, Debug, Default)]
pub(crate) struct StopDual {
    /// 無限の向きの被約費用の項を 0 とみなした値 (正しい下界ではない)、その項の数、|d| の最大
    pub relaxed: f64,
    pub bad: usize,
    pub dmax: f64,
    /// 解き始めの双対 `y0` との間 `y0 + θ (y1 − y0)` で、無限の向きの項が出ない一番先の θ と、そこでの値
    pub theta: f64,
    pub mixed: f64,
}

pub(crate) fn stop_dual_set(v: Option<StopDual>) -> Option<StopDual> {
    STOP_DUAL.with(|c| c.replace(v))
}

/// `y` のラグランジュの値 (無限の向きの項は 0 とみなす) と、列ごとの被約費用、その項の数、|d| の最大
fn lag_relaxed(std: &StdForm, y: &[f64]) -> (f64, Vec<f64>, usize, f64) {
    let mut v: f64 = std.b.iter().zip(y).map(|(b, y)| b * y).sum();
    let (mut bad, mut dmax) = (0usize, 0.0f64);
    let d: Vec<f64> = (0..std.n_total).map(|j| std.c[j] - std.cols.col(j).iter().map(|&(i, a)| a * y[i]).sum::<f64>()).collect();
    for (j, &d) in d.iter().enumerate() {
        let b = if d > 0.0 { std.lb[j] } else { std.ub[j] };
        if d == 0.0 {
        } else if b.is_finite() {
            v += d * b;
        } else {
            bad += 1;
            dmax = dmax.max(d.abs());
        }
    }
    (v, d, bad, dmax)
}

/// [`StopDual`] を作る。`y0`・`y1` は標準形の行の双対
fn stop_dual(std: &StdForm, y0: &[f64], y1: &[f64]) -> StopDual {
    let (relaxed, d1, bad, dmax) = lag_relaxed(std, y1);
    let mut r = StopDual { relaxed, bad, dmax, theta: 0.0, mixed: f64::NEG_INFINITY };
    if y0.len() == y1.len() {
        let (_, d0, ..) = lag_relaxed(std, y0);
        let mut th = 1.0f64;
        for j in 0..std.n_total {
            if (d1[j] < 0.0 && std.ub[j] == f64::INFINITY) || (d1[j] > 0.0 && std.lb[j] == f64::NEG_INFINITY) {
                // 親の側の向きの誤差は 0 とみなす
                let (a, b) = if d1[j] < 0.0 { (d0[j].max(0.0), -d1[j]) } else { ((-d0[j]).max(0.0), d1[j]) };
                th = th.min(a / (a + b));
            }
        }
        let y: Vec<f64> = y0.iter().zip(y1).map(|(a, b)| a + th * (b - a)).collect();
        r.theta = th;
        r.mixed = lag_relaxed(std, &y).0;
    }
    r
}

fn lagrange_std(std: &StdForm, n: usize, y: &[f64]) -> Option<(f64, Vec<f64>)> {
    lagrange_std_c(std, n, y, false)
}

/// [`lagrange_std`] の費用を選べる形 (`zero_cost` なら費用 0 とみなす)
fn lagrange_std_c(std: &StdForm, n: usize, y: &[f64], zero_cost: bool) -> Option<(f64, Vec<f64>)> {
    let cj = |j: usize| if zero_cost { 0.0 } else { std.c[j] };
    if y.len() != std.n_rows || y.iter().any(|v| !v.is_finite()) {
        return None;
    }
    // 近似の双対 (内点法) はスラック列 (片側だけ有限の境界) の被約費用の符号がわずかに逆になり `L = -inf` になりやすいので、
    // スラック列の被約費用が境界の無限の向きに 0 となるよう行の双対を射影する (射影した `y` でも `L(y)` は正しい下界)
    let mut y = y.to_vec();
    for j in n..std.n_total {
        let col = std.cols.col(j);
        if col.len() != 1 {
            continue;
        }
        let (i, a) = col[0];
        let d = cj(j) - a * y[i];
        if (d > 0.0 && !std.lb[j].is_finite()) || (d < 0.0 && !std.ub[j].is_finite()) {
            y[i] = cj(j) / a;
        }
    }
    let y = &y[..];
    let mut lb: f64 = std.b.iter().zip(y).map(|(b, y)| b * y).sum();
    // 浮動小数の和の誤差の余裕に使う、項の絶対値の和
    let mut abs: f64 = std.b.iter().zip(y).map(|(b, y)| (b * y).abs()).sum();
    let mut dn = vec![0.0; n];
    for j in 0..std.n_total {
        let mut d = cj(j);
        for &(i, a) in std.cols.col(j) {
            d -= a * y[i];
        }
        if j < n {
            dn[j] = d;
        }
        if d > 0.0 {
            lb += if std.lb[j].is_finite() { d * std.lb[j] } else { f64::NEG_INFINITY };
            abs += (d * std.lb[j]).abs();
        } else if d < 0.0 {
            lb += if std.ub[j].is_finite() { d * std.ub[j] } else { f64::NEG_INFINITY };
            abs += (d * std.ub[j]).abs();
        }
    }
    // 余裕: 和の丸めの誤差 (項の絶対値の和の 1e-9 倍) と、値の大きさの 1e-9 倍を引いた値を下界とする
    let lb = lb - 1e-9 * abs - 1e-9 * (1.0 + lb.abs());
    Some((lb, dn))
}

/// 試作 `ENOMOTO_MIP_HO4_ACFIX` の `k` の診断 ([`TwoStageLp::acdual_diag`]): [`lagrange_std_c`] (費用 0) と同じ下界を、構造列の無限の境界の側に
/// `alt_lo`・`alt_up` (標準形の空間、有限なら使う) を入れて計算し、無限の境界を持つ構造列の内訳も数える。
/// 戻り値: (下界, 構造列の被約費用, [両側とも無限, 片側だけ無限, 符号が無限の側を向いた列, 入れても無限のまま向いた列], 向いた列の |d| の最大, 和)
#[allow(clippy::type_complexity)]
fn lagrange_std_alt(std: &StdForm, n: usize, y: &[f64], alt_lo: &[f64], alt_up: &[f64]) -> Option<(f64, Vec<f64>, [usize; 4], f64, f64)> {
    if y.len() != std.n_rows || y.iter().any(|v| !v.is_finite()) {
        return None;
    }
    let mut y = y.to_vec();
    for j in n..std.n_total {
        let col = std.cols.col(j);
        if col.len() != 1 {
            continue;
        }
        let (i, a) = col[0];
        let d = -a * y[i];
        if (d > 0.0 && !std.lb[j].is_finite()) || (d < 0.0 && !std.ub[j].is_finite()) {
            y[i] = 0.0;
        }
    }
    let y = &y[..];
    let mut lb: f64 = std.b.iter().zip(y).map(|(b, y)| b * y).sum();
    let mut abs: f64 = std.b.iter().zip(y).map(|(b, y)| (b * y).abs()).sum();
    let mut dn = vec![0.0; n];
    let (mut cnt, mut bmax, mut bsum) = ([0usize; 4], 0.0f64, 0.0f64);
    for j in 0..std.n_total {
        let mut d = 0.0;
        for &(i, a) in std.cols.col(j) {
            d -= a * y[i];
        }
        let (mut l, mut u) = (std.lb[j], std.ub[j]);
        if j < n {
            dn[j] = d;
            if l < u {
                match (l.is_finite(), u.is_finite()) {
                    (false, false) => cnt[0] += 1,
                    (true, true) => {}
                    _ => cnt[1] += 1,
                }
            }
            if (d > 0.0 && !l.is_finite()) || (d < 0.0 && !u.is_finite()) {
                cnt[2] += 1;
                bmax = bmax.max(d.abs());
                bsum += d.abs();
            }
            if !l.is_finite() && alt_lo[j].is_finite() {
                l = alt_lo[j];
            }
            if !u.is_finite() && alt_up[j].is_finite() {
                u = alt_up[j];
            }
            if (d > 0.0 && !l.is_finite()) || (d < 0.0 && !u.is_finite()) {
                cnt[3] += 1;
            }
        }
        if d > 0.0 {
            lb += if l.is_finite() { d * l } else { f64::NEG_INFINITY };
            abs += (d * l).abs();
        } else if d < 0.0 {
            lb += if u.is_finite() { d * u } else { f64::NEG_INFINITY };
            abs += (d * u).abs();
        }
    }
    let lb = lb - 1e-9 * abs - 1e-9 * (1.0 + lb.abs());
    Some((lb, dn, cnt, bmax, bsum))
}

fn ipm_crossover_run(std: &StdForm, sc: Option<&IpmScale>) -> Option<super::SimplexResult> {
    // 診断 `ENOMOTO_MIP_DYNCOUNT`
    let t0 = dcl::now();
    let r = ipm_crossover_run_inner(std, sc);
    dcl::add(dcl::SEQ + 7, 1);
    dcl::add_us(dcl::SEQ + 9, t0);
    r
}

fn ipm_crossover_run_inner(std: &StdForm, sc: Option<&IpmScale>) -> Option<super::SimplexResult> {
    crate::memguard::trace("race IPM side start");
    let Some(s) = sc else {
        return super::crossover::solve_ipm_crossover(std);
    };
    let prev = super::crossover::XO_NO_CLEANUP_HINT.with(|f| f.replace(s.no_hint));
    let r = super::crossover::solve_ipm_crossover(&s.std);
    super::crossover::XO_NO_CLEANUP_HINT.with(|f| f.set(prev));
    if sid::duals_requested() {
        if let Some((y, bp)) = sid::take_duals() {
            let y2: Vec<f64> = y.iter().zip(&s.rs).map(|(v, r)| v * r).collect();
            sid::put_duals(y2, bp);
        }
    }
    r.map(|mut r| {
        if let Some(x) = r.x.as_mut() {
            let n = s.cs.len().min(x.len());
            for j in 0..n {
                x[j] = (x[j] + s.sc_shift[j]) * s.cs[j] - s.shift[j];
            }
        }
        r
    })
}

/// 試作 `ENOMOTO_SIMPLEX_SCALE=1` (既定では使わない。analysis/rootlp_simplex_fail_20261105.md): 基底のない求解
/// ([`TwoStageLp::solve_once`]、MIP の根の LP・LP プロービングの最初の LP など) を、行と列の尺度を調整した写しで解く
/// ([`TwoStageLp::solve_scaled`])。HiGHS は尺度を調整してから解き、uccase12 の根の LP は調整なし (`simplex_scale_strategy=0`) だと
/// 120 秒で終わらない (調整ありは 2 秒)。行の数が `ENOMOTO_T_SIMPLEX_SCALE_MIN_M` (既定 10000、2026-11-09 から) 未満、または係数の幅 ([`coef_range`]) が
/// `ENOMOTO_T_SIMPLEX_SCALE_MIN_RANGE` (既定 1e4、2026-11-09 から) 未満なら使わない
fn scale_cold_on() -> bool {
    env_def!("ENOMOTO_SIMPLEX_SCALE", "1").is_some_and(|v| v != "0")
}

/// 試作 `ENOMOTO_SIMPLEX_SCALE` の行と列の尺度 (`r_i`, `s_j`、2 の冪): 調整した係数は `r_i a_ij s_j`。幾何平均の調整
/// (行と列を交互に `1 / sqrt(min |a| max |a|)`、最大 `ENOMOTO_T_SIMPLEX_SCALE_PASSES` 回 (既定 4)) の後、列の最大の絶対値を 1 に近づける。
/// 尺度は 2^-20..2^20 に収める (HiGHS の `allowed_matrix_scale_factor` と同じ)。
fn scale_factors(n: usize, rows: &[Vec<(usize, f64)>]) -> (Vec<f64>, Vec<f64>) {
    let m = rows.len();
    let mut rs = vec![1.0f64; m];
    let mut cs = vec![1.0f64; n];
    let passes = tunable!("ENOMOTO_T_SIMPLEX_SCALE_PASSES", 4usize, usize);
    let lim = 2f64.powi(20);
    let clamp = |v: f64| if v.is_finite() && v > 0.0 { v.clamp(1.0 / lim, lim) } else { 1.0 };
    for _ in 0..passes {
        // 行
        for (i, r) in rows.iter().enumerate() {
            let (mut mn, mut mx) = (f64::INFINITY, 0.0f64);
            for &(j, v) in r {
                let a = (v * cs[j]).abs();
                if a > 0.0 {
                    mn = mn.min(a);
                    mx = mx.max(a);
                }
            }
            if mx > 0.0 {
                rs[i] = clamp(1.0 / (mn * mx).sqrt());
            }
        }
        // 列
        let mut mn = vec![f64::INFINITY; n];
        let mut mx = vec![0.0f64; n];
        for (i, r) in rows.iter().enumerate() {
            for &(j, v) in r {
                let a = (v * rs[i]).abs();
                if a > 0.0 {
                    mn[j] = mn[j].min(a);
                    mx[j] = mx[j].max(a);
                }
            }
        }
        for j in 0..n {
            if mx[j] > 0.0 {
                cs[j] = clamp(1.0 / (mn[j] * mx[j]).sqrt());
            }
        }
    }
    // 列の最大を 1 に
    let mut mx = vec![0.0f64; n];
    for (i, r) in rows.iter().enumerate() {
        for &(j, v) in r {
            mx[j] = mx[j].max((v * rs[i] * cs[j]).abs());
        }
    }
    for j in 0..n {
        if mx[j] > 0.0 {
            cs[j] = clamp(cs[j] / mx[j]);
        }
    }
    let p2 = |v: f64| 2f64.powi(v.log2().round() as i32);
    (rs.into_iter().map(p2).collect(), cs.into_iter().map(p2).collect())
}

/// 試作 `ENOMOTO_MIP_ROOTLP_SCALE_IMPROVE=r` の行と列の尺度 (修正 Ruiz、2 の冪): 各回、行ごとに `1 / sqrt(行の最大 |a|)`、続いて列ごとに
/// `1 / sqrt(列の最大 |a|)` を 2 の冪に丸めて掛ける (Ruiz の無限ノルムの均衡)。丸めた倍率がどの行・列でも 1 になったら止める
/// (2 の冪に丸めるので、行・列の最大がおよそ [1/2, 2] に入れば止まる)。回数の上限 `RUIZ_MAX_PASSES` は止まらないときの安全のため。
/// 尺度は 2^-20..2^20 に収める ([`scale_factors`] と同じ)
fn ruiz_factors(n: usize, rows: &[Vec<(usize, f64)>]) -> (Vec<f64>, Vec<f64>) {
    ruiz_factors_ext(n, rows, RuizStop::Stable).0
}

/// 修正 Ruiz の繰り返しの打ち切り方 (試作 `ENOMOTO_MIP_ROOTLP_SCALE_IMPROVE` の `r`・`ri`・`r1`、analysis/scalerace_20261201)
#[derive(Clone, Copy, PartialEq, Debug)]
enum RuizStop {
    /// 丸めた倍率がどこでも 1 になるまで (値 `r`)
    Stable,
    /// 1 回繰り返すごとに行・列の均衡のばらつき ([`equil_spread`]) を測り、丸めの単位 (2 倍) 以上に改善しなかった回は戻して止める (値 `ri`)
    Improve2,
    /// 1 回だけ (値 `r1`)
    One,
}

/// 行・列の均衡のばらつき: 行ごと・列ごとの均衡の値 `e = 1 / sqrt(min |a| max |a|)` の `max e / min e` を、行と列で足したもの
/// ([`scale_improvement`] の最初の項と同じ量)
fn equil_spread(n: usize, rows: &[Vec<(usize, f64)>], rs: &[f64], cs: &[f64]) -> f64 {
    let m = rows.len();
    let (mut rmin, mut rmax) = (vec![f64::INFINITY; m], vec![0.0f64; m]);
    let (mut cmin, mut cmax) = (vec![f64::INFINITY; n], vec![0.0f64; n]);
    for (i, r) in rows.iter().enumerate() {
        for &(j, v) in r {
            let a = (v * rs[i] * cs[j]).abs();
            if a > 0.0 {
                rmin[i] = rmin[i].min(a);
                rmax[i] = rmax[i].max(a);
                cmin[j] = cmin[j].min(a);
                cmax[j] = cmax[j].max(a);
            }
        }
    }
    let spread = |mn: &[f64], mx: &[f64]| -> f64 {
        let (mut lo, mut hi) = (f64::INFINITY, 0.0f64);
        for (a, b) in mn.iter().zip(mx) {
            if *b > 0.0 {
                let e = 1.0 / (a * b).sqrt();
                lo = lo.min(e);
                hi = hi.max(e);
            }
        }
        if hi > 0.0 { hi / lo } else { 1.0 }
    };
    spread(&rmin, &rmax) + spread(&cmin, &cmax)
}

/// [`ruiz_factors`] の本体。返すのは (行・列の倍率, 採った繰り返しの回数)
fn ruiz_factors_ext(n: usize, rows: &[Vec<(usize, f64)>], stop: RuizStop) -> ((Vec<f64>, Vec<f64>), usize) {
    const RUIZ_MAX_PASSES: usize = 100;
    let m = rows.len();
    let mut rs = vec![1.0f64; m];
    let mut cs = vec![1.0f64; n];
    let lim = 2f64.powi(20);
    let p2 = |v: f64| 2f64.powi(v.log2().round() as i32);
    let mut v_prev = if stop == RuizStop::Improve2 { equil_spread(n, rows, &rs, &cs) } else { 0.0 };
    let mut passes = 0;
    for _ in 0..RUIZ_MAX_PASSES {
        let (rs0, cs0) = if stop == RuizStop::Improve2 { (rs.clone(), cs.clone()) } else { (Vec::new(), Vec::new()) };
        let mut changed = false;
        for (i, r) in rows.iter().enumerate() {
            let mx = r.iter().fold(0.0f64, |a, &(j, v)| a.max((v * rs[i] * cs[j]).abs()));
            if mx > 0.0 {
                let f = p2(1.0 / mx.sqrt());
                if f != 1.0 {
                    let nv = (rs[i] * f).clamp(1.0 / lim, lim);
                    changed |= nv != rs[i];
                    rs[i] = nv;
                }
            }
        }
        let mut cmax = vec![0.0f64; n];
        for (i, r) in rows.iter().enumerate() {
            for &(j, v) in r {
                cmax[j] = cmax[j].max((v * rs[i] * cs[j]).abs());
            }
        }
        for j in 0..n {
            if cmax[j] > 0.0 {
                let f = p2(1.0 / cmax[j].sqrt());
                if f != 1.0 {
                    let nv = (cs[j] * f).clamp(1.0 / lim, lim);
                    changed |= nv != cs[j];
                    cs[j] = nv;
                }
            }
        }
        if !changed {
            break;
        }
        if stop == RuizStop::Improve2 {
            let v = equil_spread(n, rows, &rs, &cs);
            if v_prev < 2.0 * v {
                // 2 倍以上に改善しなかった回は戻して止める
                rs = rs0;
                cs = cs0;
                break;
            }
            v_prev = v;
        }
        passes += 1;
        if stop == RuizStop::One {
            break;
        }
    }
    ((rs, cs), passes)
}

/// 行 `rs`・列 `cs` の尺度をかけた LP の写し (係数 `rs_i a_ij cs_j`、列の値 `x' = x / cs`)
#[allow(clippy::too_many_arguments)]
/// 試作 `ENOMOTO_MIP_RACE_SCALED_FRESH` (既定は切、`1` で使う。analysis/regress_20261205/traininstance6.md): 基底のない LP の同時実行
/// ([`TwoStageLp::solve_race`]) で尺度つきの写しが勝ったとき、尺度なしの二段解法が止められるまでに進めた分 (反復・手間・内部の状態) を捨て、
/// 同時実行の前の状態から写しの基底で解き直す。traininstance6 の 4 スレッドでは、尺度なしが止められる前に最適まで着いたか (80 反復) どうかで、
/// 同じ写しの基底からの解き直しが別の頂点に着き、根のカットが 27 本と 1076 本に分かれていた
pub(crate) fn race_scaled_fresh_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_RACE_SCALED_FRESH").is_some_and(|v| v != "0" && v != "off" && v != "s"))
}

/// `ENOMOTO_MIP_RACE_SCALED_FRESH=s` (試作、既定は切): 基底のない LP を、スレッドが 2 本以上でも同時実行せず、1 スレッドと同じ順で解く
/// (大きさが `ENOMOTO_T_MIP_G5SEQ_SIZE` 以上なら G5SEQ の二段解法 → 内点法 + クロスオーバー、小さければ二段解法だけ)。
/// 勝ち手を時刻で決めないので、根の頂点がスレッドの数と止まる時刻によらない (大きな LP では内点法の並列を使わない分だけ遅くなりうる)
pub(crate) fn race_same_1t() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_RACE_SCALED_FRESH") == Some("s"))
}

fn scaled_copy_of(lo: &[f64], up: &[f64], cost: &[f64], rows: &[Vec<(usize, f64)>], row_lo: &[f64], row_up: &[f64], rs: &[f64], cs: &[f64], share: Option<&LpShare>) -> TwoStageLp {
    let n = lo.len();
    let slo: Vec<f64> = (0..rs.len()).map(|i| row_lo[i] * rs[i]).collect();
    let sup: Vec<f64> = (0..rs.len()).map(|i| row_up[i] * rs[i]).collect();
    let clo: Vec<f64> = (0..n).map(|j| lo[j] / cs[j]).collect();
    let cup: Vec<f64> = (0..n).map(|j| up[j] / cs[j]).collect();
    let ccost: Vec<f64> = (0..n).map(|j| cost[j] * cs[j]).collect();
    let build = || {
        let srows: Vec<Vec<(usize, f64)>> = rows.iter().enumerate().map(|(i, r)| r.iter().map(|&(j, v)| (j, v * rs[i] * cs[j])).collect()).collect();
        TwoStageLp::new_raw(&clo, &cup, &ccost, &srows, &slo, &sup)
    };
    let Some(s) = share else { return build() };
    let mut g = s.scaled.lock().unwrap_or_else(|e| e.into_inner());
    match g.as_ref() {
        // 尺度まで同じときだけ共有する (尺度の決め方は環境変数で変わる)
        Some((r, c, m)) if r == rs && c == cs => {
            let m = m.clone();
            drop(g);
            TwoStageLp::new_mats(&clo, &cup, &ccost, m.rows.clone(), &slo, &sup, Some(&m))
        }
        Some(_) => {
            drop(g);
            build()
        }
        None => {
            let lp = build();
            *g = Some((rs.to_vec(), cs.to_vec(), lp.mats()));
            lp
        }
    }
}

/// `ENOMOTO_MIP_SB_FRESH_LU` (2026-12-26 から既定、`=0`・`off` で前の形。analysis/rootwaste_20261226 の 10 節、HEAD5 の依頼): 強分枝の子の LP は、
/// 保存した親の状態に戻してから解く。親の LU の Forrest-Tomlin の更新が上限 (`ENOMOTO_T_MIP_LU_MAX_UPD`、64) 以上だと LU を渡さず、
/// 子ごとに親の基底を一から分解し直していた (neos-873061 1T の 2 つ目のノードで 82 本、強分枝 116 秒のうち分解が大半)。
/// 強分枝の間 ([`SbFreshGuard`])、子の warm start が親の基底を一から分解したら、分解したての LU と分解の手間を控え、次の子からは
/// 同じ基底・同じ行列 (列の中身の鍵) のときに分解の代わりにその写しを使い、同じ手間を数える。LU も手間も一から分解したときと同じなので道筋は変わらない
pub(crate) fn sb_fresh_on() -> bool {
    env_def!("ENOMOTO_MIP_SB_FRESH_LU", "1").is_some()
}

thread_local! {
    /// 強分枝の間か ([`SbFreshGuard`]) と、控えた分解したての LU
    static SB_FRESH_ACTIVE: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    static SB_FRESH: std::cell::RefCell<Option<sid::FreshLu>> = const { std::cell::RefCell::new(None) };
}

/// 強分枝の間だけ [`sb_fresh_on`] の控えを使う印 (作ると立て、落とすと消して控えも捨てる)
pub(crate) struct SbFreshGuard(bool);

impl SbFreshGuard {
    pub(crate) fn new() -> Self {
        let on = sb_fresh_on();
        if on {
            SB_FRESH_ACTIVE.with(|a| a.set(true));
            SB_FRESH.with(|f| *f.borrow_mut() = None);
        }
        SbFreshGuard(on)
    }
}

impl Drop for SbFreshGuard {
    fn drop(&mut self) {
        if self.0 {
            SB_FRESH_ACTIVE.with(|a| a.set(false));
            SB_FRESH.with(|f| *f.borrow_mut() = None);
            sid::set_fresh_in(None);
            sid::set_fresh_capture(false);
        }
    }
}

/// LU を渡せない warm start の前 (基底 `b`): 控えが同じ基底なら渡し、なければ分解したてを控えるよう頼む
fn sb_fresh_arm(b: &[usize]) {
    if !SB_FRESH_ACTIVE.with(|a| a.get()) {
        return;
    }
    SB_FRESH.with(|f| match &*f.borrow() {
        Some(c) if c.0.as_slice() == b => sid::set_fresh_in(Some(c.clone())),
        _ => sid::set_fresh_capture(true),
    });
}

/// 求解の後: 控えを頼んで分解したてが出ていれば置き、使わなかった渡し・頼みを消す
fn sb_fresh_after() {
    if !SB_FRESH_ACTIVE.with(|a| a.get()) {
        return;
    }
    if let Some(c) = sid::take_fresh_out() {
        SB_FRESH.with(|f| *f.borrow_mut() = Some(c));
    }
    sid::set_fresh_in(None);
    sid::set_fresh_capture(false);
}

/// `ENOMOTO_MIP_G5SEQ_SCALE` (2026-12-02 から既定、`=0`・`off` で使わない。analysis/scalerace_20261201): G5SEQ (1 スレッドの基底のない大きい求解) で、二段解法が上限 L に
/// 着いた後、内点法 + クロスオーバーの代わりに、尺度なしの続きと修正 Ruiz の尺度つきの写しを 1 本ずつ交互に (反復の数で交代して) 解く。
/// 値 `f` は fuzz 用の診断 (尺度なしを解かず、写しだけで解いて受け渡す)
/// 試作 `ENOMOTO_MIP_BINV_KEEP` (既定は切。`1` で使う、`check` は道筋を変えずに照合だけ。analysis/rootwaste_20261226 の 11.3 節、HEAD5 の案 1):
/// 根のカットのループは、ラウンドの LP の後に効いていないカットの行を消し (消す行のスラックは基底にある)、そのとき LU の控えを捨てるので、
/// 次の tableau 行のために一から分解し直していた (thor50dday 1T で根の 33%)。消す行のスラックがすべて基底にあれば、残る基底変数の B⁻¹ の行は、
/// 削除の前の B⁻¹ の行から消した行の成分を除いたものと (数学的に) 同じ。そこで削除の前の LU を控え、tableau 行はそれで作って詰める。
/// 値は一から分解した LU とビットで違いうる (道筋は変わる)。`check` では両方を作って差を数え ([`binv_keep_report`])、一から分解した方を返す
pub(crate) fn binv_keep_mode() -> Option<char> {
    static V: std::sync::OnceLock<Option<char>> = std::sync::OnceLock::new();
    *V.get_or_init(|| match env_str!("ENOMOTO_MIP_BINV_KEEP") {
        Some("check") => Some('c'),
        Some(v) if v != "0" && v != "off" => Some('1'),
        _ => None,
    })
}

/// [`binv_keep_mode`] の控え
pub(crate) struct BinvKeep {
    lu: Arc<super::lu::FtLu>,
    /// 削除の後の基底 (この基底のときだけ使う)
    basis: Vec<usize>,
    /// 新しい基底の位置 → 削除の前の位置
    old_pos: Vec<usize>,
    /// 削除の前の行 → 新しい行 (消した行は `usize::MAX`)
    new_row: Vec<usize>,
}

/// `check` の数え: [行の数, 照合した要素の数, 相対の差の最大 (1e-9 を下限に |一から| で割る) のビット, 消した行に落ちた |値| の最大のビット,
/// 行ごとの差の最大を行の |値| の最大で割ったものの最大のビット]
static BINV_KEEP_CHECK: [std::sync::atomic::AtomicU64; 5] = [const { std::sync::atomic::AtomicU64::new(0) }; 5];

fn atomic_max_f64(a: &std::sync::atomic::AtomicU64, v: f64) {
    let mut cur = a.load(std::sync::atomic::Ordering::Relaxed);
    while f64::from_bits(cur) < v {
        match a.compare_exchange_weak(cur, v.to_bits(), std::sync::atomic::Ordering::Relaxed, std::sync::atomic::Ordering::Relaxed) {
            Ok(_) => break,
            Err(c) => cur = c,
        }
    }
}

/// `ENOMOTO_MIP_BINV_KEEP=check` の数えを 1 行出す (一番外の求解の終わり)
pub(crate) fn binv_keep_report() {
    if binv_keep_mode() != Some('c') {
        return;
    }
    let g = |k: usize| BINV_KEEP_CHECK[k].load(std::sync::atomic::Ordering::Relaxed);
    eprintln!(
        "BINV_KEEP check: rows {}, entries {}, max relative difference {:.3e}, max difference relative to the row's largest |value| {:.3e}, max |value| on the removed rows {:.3e}",
        g(0),
        g(1),
        f64::from_bits(g(2)),
        f64::from_bits(g(4)),
        f64::from_bits(g(3))
    );
}

/// `check`: 控えで作った行 `kr` と一から分解した LU の行 `fr` (どちらも (行, 値)) の差を数える
fn binv_keep_compare(kr: &[(usize, f64)], fr: &[(usize, f64)], m: usize) {
    let mut a = vec![0.0f64; m];
    for &(i, v) in kr {
        if i < m {
            a[i] = v;
        }
    }
    let mut b = vec![0.0f64; m];
    for &(i, v) in fr {
        if i < m {
            b[i] = v;
        }
    }
    let mut mx = 0.0f64;
    let mut n = 0u64;
    let mut dmax = 0.0f64;
    let mut bmax = 0.0f64;
    for i in 0..m {
        if a[i] != 0.0 || b[i] != 0.0 {
            n += 1;
            mx = mx.max((a[i] - b[i]).abs() / b[i].abs().max(1e-9));
            dmax = dmax.max((a[i] - b[i]).abs());
            bmax = bmax.max(b[i].abs());
        }
    }
    if bmax > 0.0 {
        atomic_max_f64(&BINV_KEEP_CHECK[4], dmax / bmax);
    }
    BINV_KEEP_CHECK[0].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
    BINV_KEEP_CHECK[1].fetch_add(n, std::sync::atomic::Ordering::Relaxed);
    atomic_max_f64(&BINV_KEEP_CHECK[2], mx);
}

thread_local! {
    static BINV_KEEP_WORK: std::cell::RefCell<Option<(usize, super::lu::UnitBtranWork, Vec<f64>, Vec<f64>)>> = const { std::cell::RefCell::new(None) };
}

/// 診断 `ENOMOTO_MIP_RUIZ_ONE_DIAG` (既定は切、解き方は変えない。analysis/rootwaste_20261226 の 13 節): 根の LP の尺度の競争 (`where`) に入るとき、
/// 修正 Ruiz の係数のうち 1 でない数を `RUIZ_ONE {where} k of n` で出す。値に `x` があれば出したところで処理を終える (多くの問題で数えるため)
fn ruiz_one_diag(at: &str, rs: &[f64], cs: &[f64]) {
    let Some(v) = env_str!("ENOMOTO_MIP_RUIZ_ONE_DIAG") else { return };
    let k = rs.iter().chain(cs).filter(|&&x| x != 1.0).count();
    eprintln!("RUIZ_ONE {at} {k} of {}", rs.len() + cs.len());
    if v.contains('x') {
        std::process::exit(0);
    }
}

/// `ENOMOTO_MIP_G5SEQ_SAME` (既定で入。2026-12-27 に既定化、analysis/seqlead_20261226 の 2 節・rootwaste_20261226 の 13 節。`0`・`off` で前の形): [`g5seq_scale_on`] の交互の解きで、修正 Ruiz の尺度の係数が全部 1
/// (尺度つきの写しが元と同じ LP) なら写しを解かない
fn g5seq_same_on() -> bool {
    env_str!("ENOMOTO_MIP_G5SEQ_SAME").is_none_or(|v| v != "0" && v != "off")
}

/// 試作 `ENOMOTO_MIP_G5SEQ_TICKS` (既定は切、analysis/seqlead_20261226 の 7 節): [`g5seq_scale_on`] の交互の解きで、写しが使った手間を呼び手の
/// スレッドの手間に足す。写しと側 0 は番を渡し合って交互に進むので、呼び手が待った長さは写しの手間に等しい
fn g5seq_ticks_on() -> bool {
    env_str!("ENOMOTO_MIP_G5SEQ_TICKS").is_some_and(|v| v != "0" && v != "off")
}

fn g5seq_scale_on() -> bool {
    env_def!("ENOMOTO_MIP_G5SEQ_SCALE", "1").is_some()
}

/// 根の LP の同時実行 ([`TwoStageLp::solve_race_ext`]) で先に終わった相手の結果
enum RootWon {
    /// 内点法 + クロスオーバーの頂点と、仕上げの二段解法の双対・基底
    Ipm(Vec<f64>, Option<(Vec<f64>, Vec<Option<usize>>)>),
    /// 尺度つきの写し (`ENOMOTO_MIP_ROOTLP_SCALE_RACE`) の最適基底・元の尺度の解・反復数
    Scaled(Vec<usize>, Vec<f64>, u64),
}

/// 同時実行の相手の結果を待つ: 勝った相手 (合図を立てた 1 本) の結果が届くか、送り手がみな終わる (`None`) か、期限まで。
/// 負けた相手は `None` を送るので、最初に届いたものだけを見ない
fn race_recv(rx: &std::sync::mpsc::Receiver<Option<RootWon>>, deadline: Option<std::time::Instant>) -> Option<RootWon> {
    loop {
        let r = match deadline {
            Some(d) => rx.recv_timeout(d.saturating_duration_since(std::time::Instant::now())).ok()?,
            None => rx.recv().ok()?,
        };
        if r.is_some() {
            return r;
        }
    }
}

/// `ENOMOTO_MIP_ROOTLP_SCALE_IMPROVE` の値 ([`TwoStageLp::scale_once_applies`]、冷えた始動の尺度の判断 [`TwoStageLp::cold_scale_wanted`] も同じ):
/// 1 (既定、2026-12-12 から。analysis/rootlp_iter_20261211 の 16 節) 行の数の条件は残し、
/// HiGHS と同じ均衡の改善の係数 (>= 1) で決める、2 改善の係数だけで決める、3 (`r`) 条件なしで一律に修正 Ruiz の尺度をかける
fn scale_improve_mode() -> u8 {
    match env_str!("ENOMOTO_MIP_ROOTLP_SCALE_IMPROVE") {
        Some("2") => 2,
        Some("r") => 3,
        Some("ri") => 4,
        Some("r1") => 5,
        _ => 1,
    }
}

/// 尺度 `rs`・`cs` (係数 `rs_i a_ij cs_j`) をかけたときの均衡の改善の係数 (HiGHS の `equilibrationScaleMatrix` の判断にならう。1 以上なら改善)。
/// 行・列ごとの均衡の値 `e = 1 / sqrt(min |a| max |a|)` (理想は 1) について、
/// (かける前の 行・列の `max e / min e` の和) / (かけた後の和) × sqrt((かける前の 行・列の `max(e, 1/e)` の平均の積) / (かけた後の積))
/// × (かける前の係数の最大/最小) / (かけた後の最大/最小)。
/// ns1644855 では HiGHS のログの極端値の改善 2.236・係数の比の改善 4 と同じ値になる (平均の項は HiGHS のログの数字から形を推したもの)
fn scale_improvement(n: usize, rows: &[Vec<(usize, f64)>], rs: &[f64], cs: &[f64]) -> f64 {
    let measure = |scaled: bool| -> (f64, f64, f64) {
        let m = rows.len();
        let (mut rmin, mut rmax) = (vec![f64::INFINITY; m], vec![0.0f64; m]);
        let (mut cmin, mut cmax) = (vec![f64::INFINITY; n], vec![0.0f64; n]);
        for (i, r) in rows.iter().enumerate() {
            for &(j, v) in r {
                let a = if scaled { (v * rs[i] * cs[j]).abs() } else { v.abs() };
                if a > 0.0 {
                    rmin[i] = rmin[i].min(a);
                    rmax[i] = rmax[i].max(a);
                    cmin[j] = cmin[j].min(a);
                    cmax[j] = cmax[j].max(a);
                }
            }
        }
        // (max e / min e, max(e, 1/e) の平均) を行・列の組で
        let stat = |mn: &[f64], mx: &[f64]| -> (f64, f64) {
            let (mut lo, mut hi, mut sum, mut k) = (f64::INFINITY, 0.0f64, 0.0f64, 0usize);
            for (a, b) in mn.iter().zip(mx) {
                if *b > 0.0 {
                    let e = 1.0 / (a * b).sqrt();
                    lo = lo.min(e);
                    hi = hi.max(e);
                    sum += e.max(1.0 / e);
                    k += 1;
                }
            }
            if k == 0 { (1.0, 1.0) } else { (hi / lo, sum / k as f64) }
        };
        let (re, rm) = stat(&rmin, &rmax);
        let (ce, cm) = stat(&cmin, &cmax);
        let gmin = rmin.iter().copied().fold(f64::INFINITY, f64::min);
        let gmax = rmax.iter().copied().fold(0.0f64, f64::max);
        let ratio = if gmax > 0.0 { gmax / gmin } else { 1.0 };
        (re + ce, (rm * cm).sqrt(), ratio)
    };
    let (e0, m0, r0) = measure(false);
    let (e1, m1, r1) = measure(true);
    (e0 / e1) * (m0 / m1) * (r0 / r1)
}

/// 試作 `ENOMOTO_SIMPLEX_SCALE` の条件 `ENOMOTO_T_SIMPLEX_SCALE_MIN_RANGE` (既定 0 = いつも): 係数の絶対値の最大 / 最小。
/// 根の LP の 9 問では、尺度の調整が効いたのは 4e4 以上 (uccase12・snp-02-004-104・uccase9)、悪くしたのは 4.2e3 (supportcase42)・1.2e3 (sing326)
fn coef_range(rows: &[Vec<(usize, f64)>]) -> f64 {
    let (mn, mx) = coef_minmax(rows);
    if mx > 0.0 { mx / mn } else { 1.0 }
}

/// 係数の絶対値の (最小, 最大)。0 の係数は数えない。係数がなければ (∞, 0)
fn coef_minmax(rows: &[Vec<(usize, f64)>]) -> (f64, f64) {
    let (mut mn, mut mx) = (f64::INFINITY, 0.0f64);
    for r in rows {
        for &(_, v) in r {
            let a = v.abs();
            if a > 0.0 {
                mn = mn.min(a);
                mx = mx.max(a);
            }
        }
    }
    (mn, mx)
}

fn shift_of(lo: f64, up: f64) -> f64 {
    if lo.is_finite() {
        lo
    } else if up.is_finite() {
        up
    } else {
        0.0
    }
}

/// 診断 `ENOMOTO_MIP_REBUILD_DIAG` が有効か
pub fn rebuild_diag_on() -> bool {
    env_str!("ENOMOTO_MIP_REBUILD_DIAG").is_some()
}

/// [`rebuild_diag_on`] の数 (全部のスレッドの和): 標準形の作り直しの回数、そのときの行の非零の和、ナノ秒
pub static REBUILD_DIAG: [std::sync::atomic::AtomicU64; 3] = [const { std::sync::atomic::AtomicU64::new(0) }; 3];

/// 右辺の丸めの誤差の見積もり: 足し引きした項の一番大きいものに対する相対 (境界の更新で足し引きを繰り返す分の余裕を入れる)
const RHS_ROUND: f64 = 16.0 * f64::EPSILON;

/// [`TwoStageLp::basis_solver`] の返り値。std の形 `σ_i a_i x + s_i = b_i`、`s_i = b_i − σ_i r_i` の LU を、行の符号 `row` と
/// 列の符号 `col` (活動量の列は −σ) で `a_i x − r_i = 0` の形に直して使う
pub struct BasisSolver {
    lu: Arc<super::lu::FtLu>,
    row: Vec<f64>,
    col: Vec<f64>,
    w: Vec<f64>,
    o: Vec<f64>,
}

impl BasisSolver {
    /// B y = v (v は行の空間、返り値は基底の位置)。`v` に上書きする
    pub fn ftran(&mut self, v: &mut [f64]) {
        for (a, s) in v.iter_mut().zip(&self.row) {
            *a *= s;
        }
        let t = self.lu.synth_tick();
        self.lu.solve_into(v, &mut self.w, &mut self.o);
        self.lu.restore_synth_tick(t);
        for ((a, o), c) in v.iter_mut().zip(&self.o).zip(&self.col) {
            *a = o * c;
        }
    }

    /// Bᵀ w = c (c は基底の位置、返り値は行の重み)。`c` に上書きする
    pub fn btran(&mut self, c: &mut [f64]) {
        for (a, d) in c.iter_mut().zip(&self.col) {
            *a *= d;
        }
        let t = self.lu.synth_tick();
        self.lu.solve_transpose_into(c, &mut self.w, &mut self.o);
        self.lu.restore_synth_tick(t);
        for ((a, o), s) in c.iter_mut().zip(&self.o).zip(&self.row) {
            *a = o * s;
        }
    }
}

impl TwoStageLp {
    /// MIP の LP を作る。試作 `ENOMOTO_MIP_LPSCALE=1` で条件 ([`Self::attach_tw`]) に当たれば、尺度をかけた双子も持つ。
    pub fn new(col_lo: &[f64], col_up: &[f64], cost: &[f64], rows: &[Vec<(usize, f64)>], row_lo: &[f64], row_up: &[f64]) -> Self {
        Self::new_shared(col_lo, col_up, cost, RowsOf::Slice(rows), row_lo, row_up, None)
    }

    /// [`Self::new`] と同じ LP を、問題の行を写さずに持って作る ([`Self::new_raw_arc`])
    pub fn new_arc(col_lo: &[f64], col_up: &[f64], cost: &[f64], rows: &Arc<Vec<Vec<(usize, f64)>>>, row_lo: &[f64], row_up: &[f64]) -> Self {
        Self::new_shared(col_lo, col_up, cost, RowsOf::Arc(rows), row_lo, row_up, None)
    }

    /// [`Self::new`] と同じ LP を、行列を `share` のほかの LP と共有して作る。`share` は同じ `rows`・`row_lo`・`row_up` にだけ使う
    pub(crate) fn new_shared(col_lo: &[f64], col_up: &[f64], cost: &[f64], rows: RowsOf<'_>, row_lo: &[f64], row_up: &[f64], share: Option<Arc<LpShare>>) -> Self {
        let mut lp = match &share {
            None => Self::new_raw_of(col_lo, col_up, cost, rows, row_lo, row_up),
            Some(s) => {
                let mut g = s.plain.lock().unwrap_or_else(|e| e.into_inner());
                match g.clone() {
                    Some(m) => {
                        drop(g);
                        Self::new_mats(col_lo, col_up, cost, m.rows.clone(), row_lo, row_up, Some(&m))
                    }
                    None => {
                        let lp = Self::new_raw_of(col_lo, col_up, cost, rows, row_lo, row_up);
                        *g = Some(lp.mats());
                        lp
                    }
                }
            }
        };
        lp.share = share;
        match lpscale_mode() {
            1 => lp.attach_tw(),
            2 if LPSCALE_ARMED.load(std::sync::atomic::Ordering::Relaxed) => lp.attach_tw(),
            2 => lp.tw_lazy = true,
            _ => {}
        }
        lp
    }

    /// 試作 `ENOMOTO_MIP_LPSCALE`: 行の数が `ENOMOTO_T_MIP_LPSCALE_MIN_M` (既定 0) 以上、係数の幅が `ENOMOTO_T_MIP_LPSCALE_MIN_RANGE`
    /// (既定 0) 以上なら、行と列の尺度 ([`scale_factors`]) を決めて双子を作る。尺度がすべて 1 なら作らない
    fn attach_tw(&mut self) {
        if self.rows.len() < tunable!("ENOMOTO_T_MIP_LPSCALE_MIN_M", 0usize, usize) {
            return;
        }
        let range = coef_range(&self.rows);
        if range < tunable!("ENOMOTO_T_MIP_LPSCALE_MIN_RANGE", 1e4f64, f64) {
            return;
        }
        let (rs, cs) = scale_factors(self.n, &self.rows);
        if rs.iter().chain(&cs).all(|&v| v == 1.0) {
            return;
        }
        // 双子の行の上下限も、大域の値で作ってから節の値を当てる (`ENOMOTO_MIP_BRROW`)
        let node = self.node_rows_now();
        for &(i, l, u) in &self.br_rows {
            self.row_lo[i] = l;
            self.row_up[i] = u;
        }
        let mut tw = self.scaled_copy(&rs, &cs);
        for (i, l, u) in node {
            self.row_lo[i] = l;
            self.row_up[i] = u;
            tw.set_row_node(i, l * rs[i], u * rs[i]);
        }
        if env_str!("ENOMOTO_MIP_LPSCALE_LOG").is_some() {
            eprintln!("LPSCALE: scaled twin for {} rows x {} cols (range {range:.3e} -> {:.3e})", self.rows.len(), self.n, coef_range(&tw.rows));
        }
        lpscale_add(8, 1);
        tw.lu_ext_tree = self.lu_ext_tree;
        self.tw = Some(Box::new(tw));
        self.tw_rs = rs;
        self.tw_cs = Arc::new(cs);
        self.tw_sync = false;
    }

    /// 双子を作らずに LP を作る (尺度をかけた写し・双子そのもの)
    fn new_raw(col_lo: &[f64], col_up: &[f64], cost: &[f64], rows: &[Vec<(usize, f64)>], row_lo: &[f64], row_up: &[f64]) -> Self {
        let sorted: Vec<Vec<(usize, f64)>> = rows.iter().map(|r| {
            let mut s: Vec<(usize, f64)> = Vec::with_capacity(r.len());
            s.extend(r.iter().filter(|&&(_, v)| v != 0.0));
            // 既に昇順で重複がなければ (ほとんどの行) そのまま使う
            if s.windows(2).all(|w| w[0].0 < w[1].0) {
                return s;
            }
            s.sort_unstable_by_key(|&(j, _)| j);
            // 同じ列の重複を足し合わせる
            let mut out: Vec<(usize, f64)> = Vec::with_capacity(s.len());
            for &(j, v) in s.iter() {
                match out.last_mut() {
                    Some(last) if last.0 == j => last.1 += v,
                    _ => out.push((j, v)),
                }
            }
            out
        }).collect();
        Self::new_mats(col_lo, col_up, cost, Arc::new(sorted), row_lo, row_up, None)
    }

    fn new_raw_of(col_lo: &[f64], col_up: &[f64], cost: &[f64], rows: RowsOf<'_>, row_lo: &[f64], row_up: &[f64]) -> Self {
        match rows {
            RowsOf::Slice(r) => Self::new_raw(col_lo, col_up, cost, r, row_lo, row_up),
            RowsOf::Arc(r) => Self::new_raw_arc(col_lo, col_up, cost, r, row_lo, row_up),
        }
    }

    /// [`Self::new_raw`] と同じ LP。行がもう正規の形 (列の昇順・重複なし・0 なし) なら写さずに共有し、同じ行から作った LP が
    /// 生きていれば標準形の行列も共有する ([`LiveMats`])。行を変えるときは分かれる (`Arc::make_mut`) ので、解き方は変わらない
    fn new_raw_arc(col_lo: &[f64], col_up: &[f64], cost: &[f64], rows: &Arc<Vec<Vec<(usize, f64)>>>, row_lo: &[f64], row_up: &[f64]) -> Self {
        if !rows.iter().all(|r| r.iter().all(|e| e.1 != 0.0) && r.windows(2).all(|w| w[0].0 < w[1].0)) {
            return Self::new_raw(col_lo, col_up, cost, rows, row_lo, row_up);
        }
        // 標準形の行列は、行・列の数と、行のどちら側が有限かだけで決まる ([`Self::build_std`])
        let n = col_lo.len();
        let sides: Vec<u8> = row_lo.iter().zip(row_up).map(|(l, u)| u.is_finite() as u8 * 2 + (l.is_finite() && !u.is_finite()) as u8).collect();
        let hit = {
            let mut g = LIVE_MATS.lock().unwrap_or_else(|e| e.into_inner());
            g.retain(|e| e.std_cols.strong_count() > 0 && e.std_rows.strong_count() > 0 && e.rows.strong_count() > 0);
            g.iter()
                .filter(|e| std::ptr::eq(e.rows.as_ptr(), Arc::as_ptr(rows)) && e.n == n && e.sides == sides)
                .find_map(|e| Some(LpMats { rows: rows.clone(), std_rows: e.std_rows.upgrade()?, std_cols: e.std_cols.upgrade()? }))
        };
        let lp = Self::new_mats(col_lo, col_up, cost, rows.clone(), row_lo, row_up, hit.as_ref());
        if hit.is_none() {
            let m = LiveMats { n, sides, rows: Arc::downgrade(rows), std_rows: Arc::downgrade(&lp.std.rows), std_cols: Arc::downgrade(&lp.std.cols) };
            LIVE_MATS.lock().unwrap_or_else(|e| e.into_inner()).push(m);
        }
        if crate::mip::rowshare_diag() {
            let f = Self::new_raw(col_lo, col_up, cost, rows, row_lo, row_up);
            let same = *f.rows == *lp.rows
                && (0..f.std.n_rows).all(|i| f.std.rows.row(i) == lp.std.rows.row(i))
                && (0..f.std.n_total).all(|j| f.std.cols.col(j) == lp.std.cols.col(j))
                && f.std.b == lp.std.b
                && f.sigma == lp.sigma;
            assert!(same, "ROWSHARE: the shared LP matrix differs");
            eprintln!("ROWSHARE: LP rows shared, standard form {}", if hit.is_some() { "shared" } else { "built" });
        }
        lp
    }

    /// ほかの LP と共有できる行列
    fn mats(&self) -> LpMats {
        LpMats { rows: self.rows.clone(), std_rows: self.std.rows.clone(), std_cols: self.std.cols.clone() }
    }

    /// 正規化した行 `sorted` から LP を作る。`mats` は同じ行・行の境界の標準形の行列 (あれば組み立てない)
    fn new_mats(col_lo: &[f64], col_up: &[f64], cost: &[f64], sorted: Arc<Vec<Vec<(usize, f64)>>>, row_lo: &[f64], row_up: &[f64], mats: Option<&LpMats>) -> Self {
        let n = col_lo.len();
        let m = sorted.len();
        let shift: Vec<f64> = (0..n).map(|j| shift_of(col_lo[j], col_up[j])).collect();
        let dummy = Self::build_std(n, &sorted, row_lo, row_up, cost, col_lo, col_up, &shift, mats);
        TwoStageLp {
            row_noise: false,
            share: None,
            n,
            lost: (0, 0),
            rows: sorted,
            row_lo: row_lo.to_vec(),
            row_up: row_up.to_vec(),
            cost: cost.to_vec(),
            lo: col_lo.to_vec(),
            up: col_up.to_vec(),
            sigma: dummy.1,
            shift,
            std: dummy.0,
            start_basis: None,
            start_after: 0.0,
            basis: None,
            x: vec![0.0; n],
            y: vec![0.0; m],
            status: None,
            polish_gap: 0.0,
            obj_off: None,
            obj_off0: None,
            obj_grid: None,
            obj_grid_on: false,
            lu: None,
            lu_cache: None,
            binv_keep: None,
            lu_ext: None,
            lu_ext_tree: false,
            dse_cache: None,
            dse_age: 0,
            dc_last_it: None,
            dc_ticks: 0.0,
            dc_iters: 0,
            back: None,
            iters: 0,
            price_key: new_price_key(),
            ray: None,
            intercept: None,
            basis_memo: OnceCell::new(),
            rc_memo: OnceCell::new(),
            act_memo: OnceCell::new(),
            scale_once: false,
            has_free_rows: row_lo.iter().zip(row_up).any(|(&l, &u)| l == f64::NEG_INFINITY && u == f64::INFINITY),
            tw: None,
            tw_rs: Vec::new(),
            tw_cs: Arc::new(Vec::new()),
            tw_sync: false,
            hide: None,
            br_g: None,
            br_rows: Vec::new(),
            br_ex: Vec::new(),
            tw_lazy: false,
            resume_nb: None,
            basis_nb: None,
            nb_diag: None,
        }
    }

    /// 覚えておいた基底・被約費用を捨てる (列の境界・基底・費用・双対が変わったとき)。行の活動量は残す。
    fn clear_state_memo(&mut self) {
        self.basis_memo.take();
        self.rc_memo.take();
    }

    /// 覚えておいた基底・被約費用・行の活動量をすべて捨てる (解 `x` か行が変わったとき)。
    fn clear_memo(&mut self) {
        self.clear_state_memo();
        self.act_memo.take();
        self.resume_nb = None;
        self.basis_nb = None;
        self.tw_sync = false;
    }

    /// 標準形を作る。戻り値は (標準形, 行の符号)。行列は `mats` があればそれを使う
    #[allow(clippy::too_many_arguments)]
    fn build_std(n: usize, rows: &[Vec<(usize, f64)>], row_lo: &[f64], row_up: &[f64], cost: &[f64], lo: &[f64], up: &[f64], shift: &[f64], mats: Option<&LpMats>) -> (StdForm, Vec<f64>) {
        let m = rows.len();
        let n_total = n + m;
        // 行形式を直接組み立てる (行ごとの `Vec` を経ない)
        let (mut offsets, mut entries) = match mats {
            Some(_) => (Vec::new(), Vec::new()),
            None => (Vec::with_capacity(m + 1), Vec::with_capacity(rows.iter().map(|r| r.len() + 1).sum())),
        };
        if mats.is_none() {
            offsets.push(0usize);
        }
        let mut b = Vec::with_capacity(m);
        let mut b_tol = Vec::with_capacity(m);
        let mut slb = vec![0.0; n_total];
        let mut sub = vec![0.0; n_total];
        let mut sigma = Vec::with_capacity(m);
        for j in 0..n {
            slb[j] = lo[j] - shift[j];
            sub[j] = up[j] - shift[j];
        }
        for i in 0..m {
            let (l, u) = (row_lo[i], row_up[i]);
            // (σ, 右辺, スラックの上限)
            let (sg, rhs, s_up, empty) = if l.is_finite() && u.is_finite() {
                (1.0, u, u - l, false)
            } else if u.is_finite() {
                (1.0, u, f64::INFINITY, false)
            } else if l.is_finite() {
                (-1.0, -l, f64::INFINITY, false)
            } else if freerow_off('s') {
                // 診断 `ENOMOTO_MIP_FREEROW_OFF` の `s`: 空の行にせず、係数を残してスラックを自由変数にする (a·x + s = 0、s は無限の範囲)
                (1.0, 0.0, f64::NEG_INFINITY, false)
            } else {
                // 制約のない行: 空の行 (0 = 0) にする
                (1.0, 0.0, 0.0, true)
            };
            let mut rhs = rhs;
            let mut mag = rhs.abs();
            if !empty {
                if mats.is_none() {
                    entries.extend(rows[i].iter().map(|&(j, v)| (j, sg * v)));
                }
                for &(j, v) in &rows[i] {
                    rhs -= sg * v * shift[j];
                    mag = mag.max((v * shift[j]).abs());
                }
            }
            if mats.is_none() {
                entries.push((n + i, 1.0));
                offsets.push(entries.len());
            }
            b.push(rhs);
            b_tol.push(RHS_ROUND * mag);
            if s_up == f64::NEG_INFINITY {
                slb[n + i] = f64::NEG_INFINITY;
                sub[n + i] = f64::INFINITY;
            } else {
                slb[n + i] = 0.0;
                sub[n + i] = s_up.max(0.0);
            }
            sigma.push(sg);
        }
        let mut c = vec![0.0; n_total];
        c[..n].copy_from_slice(cost);
        let (rows_m, cols_m) = match mats {
            Some(s) => (s.std_rows.clone(), s.std_cols.clone()),
            None => {
                debug_assert!(offsets.windows(2).all(|w| entries[w[0]..w[1]].windows(2).all(|e: &[(usize, f64)]| e[0].0 < e[1].0)), "StdForm rows must be strictly column-ascending");
                let a = CsrMat::from_flat(n_total, offsets, entries);
                let c = a.to_csc();
                (Arc::new(a), Arc::new(c))
            }
        };
        (StdForm { n_total, n_rows: m, c, rows: rows_m, cols: cols_m, b, lb: slb, ub: sub, b_tol, tags: None, off: Default::default() }, sigma)
    }

    /// 標準形を作り直す。節だけの行の上下限 ([`Self::br_rows`]) があれば、行の符号 σ が変わらないよう大域の値で作ってから当て直す
    fn rebuild(&mut self) {
        let node = self.node_rows_now();
        for &(i, l, u) in &std::mem::take(&mut self.br_rows) {
            self.row_lo[i] = l;
            self.row_up[i] = u;
        }
        self.rebuild_global();
        for (i, l, u) in node {
            self.put_row_node(i, l, u);
        }
    }

    fn rebuild_global(&mut self) {
        // 行か行の境界が変わった: ほかの LP と共有していた行列はもう使えない
        self.share = None;
        sid::xcount("n_rebuild");
        // 診断 `ENOMOTO_MIP_REBUILD_DIAG` (analysis/deadline_20261213 の 10 節、解き方は変えない): 全部のスレッドの標準形の作り直しの回数・行の非零・秒
        let t_rb = rebuild_diag_on().then(std::time::Instant::now);
        // 診断 `ENOMOTO_MIP_NODEPROF` (analysis/effaudit_20261204): 標準形を作り直した回数と行の非零の数
        if crate::mip::nodeprof::on() {
            crate::mip::nodeprof::count("lp_rebuild", self.rows.iter().map(|r| r.len() as u64).sum());
        }
        self.lu_cache = None;
        self.lu = None;
        // 前の行列は使わないので、作る前に捨てる (前は新しい行列を作る間、2 組を同時に持っていた。analysis/bohlemem_20261228)
        self.std.rows = Arc::new(CsrMat::from_flat(0, vec![0], Vec::new()));
        self.std.cols = Arc::new(self.std.rows.to_csc());
        let (std, sigma) = Self::build_std(self.n, &self.rows, &self.row_lo, &self.row_up, &self.cost, &self.lo, &self.up, &self.shift, None);
        self.std = StdForm { tags: self.std.tags.take(), ..std };
        self.sigma = sigma;
        self.price_key = new_price_key();
        if let Some(t) = t_rb {
            use std::sync::atomic::Ordering::Relaxed;
            REBUILD_DIAG[0].fetch_add(1, Relaxed);
            REBUILD_DIAG[1].fetch_add(self.rows.iter().map(|r| r.len() as u64).sum(), Relaxed);
            REBUILD_DIAG[2].fetch_add(t.elapsed().as_nanos() as u64, Relaxed);
        }
    }

    pub fn num_cols(&self) -> usize {
        self.n
    }

    pub fn num_rows(&self) -> usize {
        self.rows.len()
    }

    pub fn total_iterations(&self) -> u64 {
        self.iters
    }

    pub fn set_total_iterations(&mut self, v: u64) {
        self.iters = v;
    }

    /// 診断用: 今の基底の LU (tableau 行用と最適基底のもの) の演算量の数え。LU は写しの間でも共有され、この数えを次の双対単体法の再分解の判断が
    /// 読むので、道筋を変えない影の計算の前後で [`Self::restore_lu_ticks`] と組で使う
    pub fn lu_ticks(&self) -> [Option<u64>; 2] {
        [self.lu.as_ref().map(|l| l.synth_tick()), self.lu_cache.as_ref().map(|c| c.lu.synth_tick())]
    }

    pub fn restore_lu_ticks(&self, t: [Option<u64>; 2]) {
        if let (Some(l), Some(v)) = (&self.lu, t[0]) {
            l.restore_synth_tick(v);
        }
        if let (Some(c), Some(v)) = (&self.lu_cache, t[1]) {
            c.lu.restore_synth_tick(v);
        }
    }

    /// 列 `j` の境界。`j >= n` は行 `j - n` の節だけの上下限 (左辺を刻みで割った単位、節の値がない側は無限。[`Self::set_row_units`])
    pub fn col_bounds(&self, j: usize) -> (f64, f64) {
        if j >= self.n {
            let Some((i, g)) = self.br_row(j - self.n) else { return (f64::NEG_INFINITY, f64::INFINITY) };
            let Some(&(_, gl, gu)) = self.br_rows.iter().find(|r| r.0 == i) else { return (f64::NEG_INFINITY, f64::INFINITY) };
            let (l, u) = (self.row_lo[i], self.row_up[i]);
            return (if l > gl { l / g } else { f64::NEG_INFINITY }, if u < gu { u / g } else { f64::INFINITY });
        }
        (self.lo[j], self.up[j])
    }

    /// 行 `i` の大域の上下限 (節だけの値は含まない)
    pub fn row_bounds(&self, i: usize) -> (f64, f64) {
        if let Some(r) = self.br_rows.iter().find(|r| r.0 == i) {
            return (r.1, r.2);
        }
        (self.row_lo[i], self.row_up[i])
    }

    /// 今の LP が使っている行 `i` の上下限 (節だけの値を含む)
    pub fn row_bounds_node(&self, i: usize) -> (f64, f64) {
        (self.row_lo[i], self.row_up[i])
    }

    /// 節だけの上下限を持つ行があるか (あれば、行の重みの足し合わせは大域の証明にならない)
    pub fn has_node_rows(&self) -> bool {
        !self.br_rows.is_empty()
    }

    /// 試作 `ENOMOTO_MIP_BRROW`: 行の左辺の刻みを置く。以後 `set_col_bounds(n + i, lo, up)` は行 `i` を `g lo <= a x <= g up` にも縛る
    pub fn set_row_units(&mut self, g: Arc<Vec<f64>>) {
        self.br_g = Some(g);
    }

    /// 行 `i` の節だけの上下限を、大域の値と重ねて置く (行列・行の符号・基底は変えない)。大域の値と同じなら節の値を外す
    fn set_row_node(&mut self, i: usize, lo: f64, up: f64) {
        let (gl, gu) = self.row_bounds(i);
        // 両側とも無限の行は標準形では空の行なので縛れない (節の LP が緩いままになるだけ)
        if gl == f64::NEG_INFINITY && gu == f64::INFINITY {
            return;
        }
        let (lo, up) = (lo.max(gl), up.min(gu));
        if (lo, up) == (self.row_lo[i], self.row_up[i]) {
            return;
        }
        self.put_row_node(i, lo, up);
        self.status = None;
        self.clear_state_memo();
        if let Some(t) = self.tw.as_mut() {
            let r = self.tw_rs[i];
            t.set_row_node(i, lo * r, up * r);
        }
    }

    /// [`Self::set_row_node`] の、行の値と標準形の右辺・スラックの幅を置く所
    fn put_row_node(&mut self, i: usize, lo: f64, up: f64) {
        let (gl, gu) = self.row_bounds(i);
        self.br_rows.retain(|r| r.0 != i);
        if (lo, up) != (gl, gu) {
            self.br_rows.push((i, gl, gu));
        }
        self.row_lo[i] = lo;
        self.row_up[i] = up;
        self.fresh_rhs(i);
        // 行の符号は大域の値で決めたもの (σ > 0 なら s = up - a x、σ < 0 なら s = a x - lo)
        let w = up - lo;
        self.std.ub[self.n + i] = if w.is_nan() { f64::INFINITY } else { w.max(0.0) };
    }

    /// 行 `i` の標準形の右辺を、今のずらしから計算し直す (採り方は [`Self::build_std`] と同じ)
    fn fresh_rhs(&mut self, i: usize) {
        let (l, u, sg) = (self.row_lo[i], self.row_up[i], self.sigma[i]);
        let mut rhs = if sg < 0.0 && l.is_finite() { -l } else if u.is_finite() { u } else { 0.0 };
        let mut mag = rhs.abs();
        for &(k, a) in &self.rows[i] {
            rhs -= sg * a * self.shift[k];
            mag = mag.max((a * self.shift[k]).abs());
        }
        self.std.b[i] = rhs;
        self.std.b_tol[i] = RHS_ROUND * mag;
    }

    pub fn row(&self, i: usize) -> Vec<(usize, f64)> {
        self.rows[i].clone()
    }

    pub fn row_ref(&self, i: usize) -> &[(usize, f64)] {
        &self.rows[i]
    }

    pub fn costs(&self) -> Vec<f64> {
        self.cost.clone()
    }

    /// 以後、列 `h.0` の片側 (`h.1` なら上限) をいつも `h.2` に据える ([`Self::set_col_bounds`] の値を使わない)
    pub fn hide_bound(&mut self, h: (usize, bool, f64)) {
        self.hide = Some(h);
        let (lo, up) = self.col_bounds(h.0);
        self.set_col_bounds(h.0, lo, up);
    }

    /// 列 `j` のずらしを `d` だけ動かした丸めの誤差が `fresh` を越えうる行の右辺を、足し引きの続きでなく今のずらしから計算し直す。
    /// 無限の境界を持つ列の下限が伝播で一度 3e16 に置かれて戻ると、`b -= v d` の往復で右辺の桁が落ち (−46.67 が −49.6)、LP の下界が
    /// 最適値を越えて最適解を切った (fuzz_genlazy 種 988 の 1T、analysis/kumeu_cut_20261228)。`ENOMOTO_T_LP_SHIFT_FRESH=inf` で従来
    #[cold]
    fn refresh_rhs(&mut self, j: usize, d: f64, fresh: f64) {
        let mut todo = Vec::new();
        for &(i, v) in self.std.cols.col(j) {
            if RHS_ROUND * (v * d).abs() <= fresh {
                continue;
            }
            todo.push(i);
        }
        for i in todo {
            self.fresh_rhs(i);
        }
    }

    /// 列 `n + i` が指す (LP の行, 刻み)
    fn br_row(&self, i: usize) -> Option<(usize, f64)> {
        let v = self.br_g.as_ref()?;
        match v.get(i) {
            Some(&g) => (g > 0.0).then_some((i, g)),
            None => self.br_ex.iter().find(|e| e.0 == i - v.len()).map(|e| (e.1, 1.0)),
        }
    }

    /// 分枝のために足した式が LP のどの行にあるか ((式の番号, 行)) を置き直す
    pub fn set_expr_rows(&mut self, v: Vec<(usize, usize)>) {
        self.br_ex = v;
    }

    pub fn set_col_bounds(&mut self, j: usize, lo: f64, up: f64) {
        if j >= self.n {
            // 刻みの表がない LP・分けない行・LP にない式では縛らない (緩いままで正しい)
            let Some((i, g)) = self.br_row(j - self.n) else { return };
            return self.set_row_node(i, lo * g, up * g);
        }
        let (lo, up) = match self.hide {
            Some((k, true, v)) if k == j => (lo, v),
            Some((k, false, v)) if k == j => (v, up),
            _ => (lo, up),
        };
        if self.lo[j] == lo && self.up[j] == up {
            return;
        }
        self.lo[j] = lo;
        self.up[j] = up;
        let ns = shift_of(lo, up);
        let d = ns - self.shift[j];
        if d != 0.0 {
            let fresh = tunable!("ENOMOTO_T_LP_SHIFT_FRESH", 1e-7, f64);
            let mut lost = false;
            for &(i, v) in self.std.cols.col(j) {
                self.std.b[i] -= v * d;
                // 桁落ちの後も丸めの誤差は動かした量の大きさのまま残る ([`StdForm::b_tol`])
                self.std.b_tol[i] = self.std.b_tol[i].max(RHS_ROUND * (v * d).abs());
                lost |= RHS_ROUND * (v * d).abs() > fresh;
            }
            self.shift[j] = ns;
            if lost {
                self.refresh_rhs(j, d, fresh);
            }
        }
        self.std.lb[j] = lo - ns;
        self.std.ub[j] = up - ns;
        self.status = None;
        self.clear_state_memo();
        if let Some(t) = self.tw.as_mut() {
            let c = self.tw_cs[j];
            t.set_col_bounds(j, lo / c, up / c);
        }
    }

    /// 行 `i` が両側とも無限の境界か (標準形では空の行 0 = 0 になり、双対・tableau の重みは意味を持たないので 0 として返す。
    /// 試作 `ENOMOTO_MIP_CLQ_LAZY` が余裕のあるクリーク型の行をこの形にする)
    fn free_row(&self, i: usize) -> bool {
        self.row_lo[i] == f64::NEG_INFINITY && self.row_up[i] == f64::INFINITY
    }

    /// 双対・Farkas・tableau の重み・被約費用で空の行を 0 として扱うか (診断 `ENOMOTO_MIP_FREEROW_OFF` の `d` で扱わない)
    fn zero_free(&self) -> bool {
        self.has_free_rows && !freerow_off('d')
    }

    /// 行の境界をまとめて変える (標準形の作り直しは 1 回)。試作 `ENOMOTO_MIP_CLQ_LAZY` 用。
    pub fn set_row_bounds_many(&mut self, ch: &[(usize, f64, f64)]) {
        if ch.is_empty() {
            return;
        }
        let node = self.node_rows_now();
        self.drop_node_rows();
        for &(i, lo, up) in ch {
            self.row_lo[i] = lo;
            self.row_up[i] = up;
        }
        self.has_free_rows = (0..self.rows.len()).any(|i| self.free_row(i));
        self.rebuild();
        // 空にした行のスラックを基底に入れる (今の基底で非基底だった行)
        self.repair_basis();
        self.lu = None;
        self.status = None;
        let sync = self.tw_sync;
        self.clear_memo();
        let ch2: Vec<(usize, f64, f64)> = ch.iter().map(|&(i, lo, up)| (i, lo * self.tw_rs.get(i).copied().unwrap_or(1.0), up * self.tw_rs.get(i).copied().unwrap_or(1.0))).collect();
        if let Some(t) = self.tw.as_mut() {
            t.set_row_bounds_many(&ch2);
            self.tw_sync = sync;
        }
        for (i, l, u) in node {
            self.set_row_node(i, l, u);
        }
    }

    /// 節だけの上下限を持つ行の (行, 今の下限, 今の上限)
    fn node_rows_now(&self) -> Vec<(usize, f64, f64)> {
        self.br_rows.iter().map(|r| (r.0, self.row_lo[r.0], self.row_up[r.0])).collect()
    }

    /// 試作 `ENOMOTO_MIP_GCUTTIGHT` (既定は切、analysis/finclean_20261209): 行の係数と境界をその場で差し替える (行の番号・基底はそのまま)。
    /// 呼び出し側は、スラックが基底にある行 (効いていない行) だけを渡す (基底行列が変わらず、双対実行可能なまま)。
    /// LU・DSE の重みは捨てる (重みは差し替えた行の分だけ古くなるので、作り直しに任せる)
    pub fn replace_rows(&mut self, ch: &[(usize, Vec<(usize, f64)>, f64, f64)]) {
        if ch.is_empty() {
            return;
        }
        let node = self.node_rows_now();
        self.drop_node_rows();
        for (i, r, lo, up) in ch {
            let mut r: Vec<(usize, f64)> = r.iter().filter(|&&(_, v)| v != 0.0).cloned().collect();
            r.sort_unstable_by_key(|&(j, _)| j);
            Arc::make_mut(&mut self.rows)[*i] = r;
            self.row_lo[*i] = *lo;
            self.row_up[*i] = *up;
        }
        self.has_free_rows = (0..self.rows.len()).any(|i| self.free_row(i));
        self.rebuild();
        self.lu = None;
        self.lu_cache = None;
        self.lu_ext = None;
        self.dse_cache = None;
        self.status = None;
        let sync = self.tw_sync;
        self.clear_memo();
        if self.tw.is_some() {
            let cs = self.tw_cs.clone();
            let ch2: Vec<(usize, Vec<(usize, f64)>, f64, f64)> = ch
                .iter()
                .map(|(i, _, _, _)| {
                    let r = self.tw_rs.get(*i).copied().unwrap_or(1.0);
                    (*i, self.rows[*i].iter().map(|&(j, v)| (j, v * r * cs[j])).collect(), self.row_lo[*i] * r, self.row_up[*i] * r)
                })
                .collect();
            self.tw.as_mut().unwrap().replace_rows(&ch2);
            self.tw_sync = sync;
        }
        // 差し替えた行は左辺が別物になりうるので、節の値は差し替えていない行にだけ戻す
        for (i, l, u) in node {
            if !ch.iter().any(|c| c.0 == i) {
                self.set_row_node(i, l, u);
            }
        }
    }

    /// 節だけの行の上下限を全部外して大域の値に戻す
    pub fn drop_node_rows(&mut self) {
        for (i, l, u) in self.br_rows.clone() {
            self.set_row_node(i, l, u);
            debug_assert!(!self.br_rows.iter().any(|r| r.0 == i));
        }
    }

    pub fn set_row_bounds(&mut self, i: usize, lo: f64, up: f64) {
        let node = self.node_rows_now();
        self.drop_node_rows();
        self.row_lo[i] = lo;
        self.row_up[i] = up;
        self.has_free_rows = (0..self.rows.len()).any(|k| self.free_row(k));
        self.rebuild();
        self.status = None;
        let sync = self.tw_sync;
        self.clear_memo();
        if let Some(t) = self.tw.as_mut() {
            let r = self.tw_rs[i];
            t.set_row_bounds(i, lo * r, up * r);
            self.tw_sync = sync;
        }
        for (k, l, u) in node {
            self.set_row_node(k, l, u);
        }
    }

    pub fn set_costs(&mut self, c: &[f64]) {
        self.cost.copy_from_slice(c);
        self.obj_grid_on = self.obj_grid.as_ref().is_some_and(|(_, c0)| c0[..] == c[..]);
        self.obj_off = self.obj_off0.as_ref().filter(|(_, c0)| c0[..] == c[..]).map(|v| v.0);
        self.std.c[..self.n].copy_from_slice(c);
        self.status = None;
        self.clear_state_memo();
        if let Some(t) = self.tw.as_mut() {
            let cs: Vec<f64> = c.iter().zip(self.tw_cs.iter()).map(|(v, s)| v * s).collect();
            t.set_costs(&cs);
            t.obj_off = self.obj_off;
        }
    }

    /// 行を加える。標準形を作り直し (`rebuild`: 凍結した行列を作り直し、PRICE 用の行列の識別子を変え、最適基底の LU の
    /// キャッシュを捨てる)、新しい行のスラックを基底に入れる。次の求解は基底を分解し直す (HiGHS は
    /// `kExtendInvertWhenAddingRows` で INVERT を拡張する)。コストの実測 (mik-250、HiGHS 流のカット管理で 40 秒、3192 回の
    /// 追加 + 削除): この関数 0.9 秒、`delete_rows` 0.7 秒、再分解 0.1 秒未満。LP の反復 (16 秒) に比べ小さいので、
    /// 試作 `ENOMOTO_MIP_LU_EXTEND`: 行の追加・削除の始めに、今の基底に対する分解の列順・行順を用意する (持ち越し中のものか、
    /// 今の基底と同じ基底の LU のキャッシュから)。使えなければ `None`。
    fn lu_ext_start(&mut self) -> Option<(Vec<usize>, Vec<usize>, usize, Vec<usize>)> {
        if !lu_extend_on() || !(self.lu_ext_tree || lu_extend_root()) {
            return None;
        }
        let b = self.basis.as_ref()?;
        if let Some(o) = self.lu_ext.take() {
            if o.3 == *b {
                return Some(o);
            }
        }
        let c = self.lu_cache.as_ref().filter(|c| c.basis == *b)?;
        let (col, row, fill) = c.lu.pivot_order()?;
        (col.len() == b.len()).then(|| (col.to_vec(), row.to_vec(), fill, b.clone()))
    }

    /// 試作 `ENOMOTO_MIP_LU_EXTEND`: 延ばし・縮めを使うかを切り替える (木の探索に入るときに真にする。尺度を調整した写しにも渡す)。
    /// 根では使わない: nw04 (根で解ける集合分割) では、根のカットのループで延ばした分解から解くと、退化した LP の最適面の別の頂点に
    /// 落ちてカットが変わり、根で閉じなくなって木に入る (analysis/luxroot_20261124)
    pub fn set_lu_extend_tree(&mut self, on: bool) {
        self.lu_ext_tree = on;
        if !on {
            self.lu_ext = None;
        }
        if let Some(tw) = self.tw.as_mut() {
            tw.set_lu_extend_tree(on);
        }
    }

    /// 試作 `ENOMOTO_MIP_LU_EXTEND`: 標準形を作り直した直後に、持ち越した列順で今の基底を分解し ([`super::basis_kernel::factorize_basis_order`])、
    /// LU のキャッシュに置く (次の求解の warm start が分解を省く)。分解できなければ何もしない (次の求解が普通に分解する)。
    fn lu_ext_finish(&mut self) {
        let Some((col, row, fill, b)) = self.lu_ext.take() else { return };
        if self.basis.as_ref() != Some(&b) || b.len() != self.rows.len() {
            return;
        }
        let mut pos = vec![None; self.std.n_total];
        for (p, &v) in b.iter().enumerate() {
            if v >= pos.len() || pos[v].is_some() {
                return;
            }
            pos[v] = Some(p);
        }
        if let Some(lu) = super::basis_kernel::factorize_basis_order(&self.std, &pos, &col, &row, fill) {
            sid::xcount("n_lu_ext");
            self.lu_cache = Some(Arc::new(LuCache { basis: b, lu: Arc::new(lu), d: None }));
        } else {
            sid::xcount("n_lu_ext_fail");
        }
    }

    /// LU の拡張は実装していない (`ENOMOTO_MIP_XPROF` の `lp_add_rows` / `lp_del_rows` で測れる)。
    /// 行を加える。既存の基底に新しい行のスラックを足し、DSE 重みも引き継ぐ (新しい行の重みは 1)。
    /// `ENOMOTO_MIP_ROWS_DSE_EXACT` (試作、既定では使わない): 新しい行の重みを 1 ではなく「未知」(`NaN`) にし、次の求解が
    /// 分解した直後にその基底での厳密な値を BTRAN で埋める ([`super::DseState::fill_missing`]、行ごとに BTRAN 1 回)。
    /// 新しい行 k (スラックが基底) の `B^-1` の行は `[-a_k(B) B_old^-1, 1]` なので重みは `1 + |B_old^-T a_k(B)|^2` で、
    /// 1 からかけ離れる (physiciansched6-2 のカットの行で最大 1e3〜4e3)。古い行の `B^-1` の行は変わらないので引き継いだ
    /// 重みはそのまま正しい。重み 1 のままだと、カットを足した LP の行の選択が Dantzig 規則に近くなって反復が 10 倍以上に
    /// 増え (HiGHS の 2224 反復に対し 30948 反復)、根のカットのループの 1 回の LP の時間の上限で止まっていた
    /// (analysis/lp_hang_20261021.md)
    pub fn add_rows(&mut self, new_rows: &[(Vec<(usize, f64)>, f64, f64)]) {
        sid::xprof("lp_pre_add");
        self.add_rows_inner(new_rows, true);
        sid::xprof("lp_add_rows");
    }

    /// [`Self::add_rows`] の本体。`rebuild` が偽なら標準形を作り直さない (呼び出し側が後で 1 回だけ作り直す、
    /// [`Self::delete_and_add_rows`])。
    fn add_rows_inner(&mut self, new_rows: &[(Vec<(usize, f64)>, f64, f64)], rebuild: bool) {
        self.binv_keep = None;
        let m0 = self.rows.len();
        // 試作 `ENOMOTO_MIP_LU_EXTEND`: 足す前の基底の分解の順 (足した行のスラックは順の最後に置く)
        let ext = self.lu_ext_start();
        let new_w = if env_str!("ENOMOTO_MIP_ROWS_DSE_EXACT").is_some() { f64::NAN } else { 1.0 };
        for (r, l, u) in new_rows {
            let mut r: Vec<(usize, f64)> = r.iter().filter(|&&(_, v)| v != 0.0).cloned().collect();
            r.sort_unstable_by_key(|&(j, _)| j);
            Arc::make_mut(&mut self.rows).push(r);
            self.row_lo.push(*l);
            self.row_up.push(*u);
        }
        if let Some(b) = self.back.as_mut() {
            b.add_rows(new_rows.len());
        }
        if rebuild {
            self.rebuild();
        }
        // 新しい行のスラックを基底に入れる (スラックの番号は n + i なので、既存の基底は番号が変わらない)
        let same = matches!((&self.basis, self.dse_cache.as_deref()), (Some(b), Some((cb, _))) if b == cb);
        if let Some(b) = self.basis.as_mut() {
            for i in m0..self.rows.len() {
                b.push(self.n + i);
            }
        }
        // 試作 `ENOMOTO_MIP_LU_EXTEND`: 順の最後に新しい行のスラック (基底の位置 m0..、行 m0..) を足して持ち越し、作り直していれば分解する
        if let (Some((mut col, mut row, fill, _)), Some(b)) = (ext, self.basis.as_ref()) {
            col.extend(m0..self.rows.len());
            row.extend(m0..self.rows.len());
            self.lu_ext = Some((col, row, fill, b.clone()));
            if rebuild {
                self.lu_ext_finish();
            }
        }
        // DSE 重みも引き継ぎ、新しい行の重みは 1 (スラックが基底の行)
        if same {
            if let (Some(b), Some(c)) = (&self.basis, self.dse_cache.as_mut()) {
                let (cb, w) = Arc::make_mut(c);
                cb.clone_from(b);
                w.resize(b.len(), new_w);
            }
        } else {
            self.dse_cache = None;
        }
        self.y.resize(self.rows.len(), 0.0);
        self.status = None;
        let sync = self.tw_sync;
        self.clear_memo();
        if self.tw.is_some() {
            // 新しい行の尺度: 列の尺度をかけた係数の幾何平均 (`1 / sqrt(min max)`、2 の冪)。列の尺度は変えない
            let lim = 2f64.powi(20);
            let cs = self.tw_cs.clone();
            let mut srows: Vec<(Vec<(usize, f64)>, f64, f64)> = Vec::with_capacity(new_rows.len());
            for i in m0..self.rows.len() {
                let (mut mn, mut mx) = (f64::INFINITY, 0.0f64);
                for &(j, v) in &self.rows[i] {
                    let a = (v * cs[j]).abs();
                    mn = mn.min(a);
                    mx = mx.max(a);
                }
                let r = if mx > 0.0 && mn.is_finite() { (1.0 / (mn * mx).sqrt()).clamp(1.0 / lim, lim) } else { 1.0 };
                let r = if r.is_finite() && r > 0.0 { 2f64.powi(r.log2().round() as i32) } else { 1.0 };
                self.tw_rs.push(r);
                srows.push((self.rows[i].iter().map(|&(j, v)| (j, v * r * cs[j])).collect(), self.row_lo[i] * r, self.row_up[i] * r));
            }
            self.tw.as_mut().unwrap().add_rows_inner(&srows, rebuild);
            self.tw_sync = sync;
        }
    }

    pub fn delete_rows(&mut self, remove: &[bool]) {
        sid::xprof("lp_pre_del");
        self.primal_before_delete(remove);
        self.delete_rows_inner(remove, true);
        sid::xprof("lp_del_rows");
    }

    /// 行を消してから行を加える ([`Self::delete_rows`] の後に [`Self::add_rows`] と同じ結果)。標準形の作り直し
    /// (`rebuild`) は最後に 1 回だけ行う (`ENOMOTO_MIP_CUT_KEEP_LU`: 根のカットのループで効いていないカットを外すのと
    /// 新しいカットを加えるのを 1 回にまとめる)。
    pub fn delete_and_add_rows(&mut self, remove: &[bool], new_rows: &[(Vec<(usize, f64)>, f64, f64)]) {
        sid::xprof("lp_pre_del");
        self.primal_before_delete(remove);
        self.delete_rows_inner(remove, false);
        self.add_rows_inner(new_rows, true);
        sid::xprof("lp_del_add_rows");
    }

    /// 試作 `ENOMOTO_MIP_PRIMAL_DEL` (既定オフ、analysis/primal_20261129): 行を外す前に、外す行のうちスラックが非基底の行 (効いているカット) の
    /// スラックの境界を両側無限にした標準形を、今の最適な基底と解から主単体法で温めて解く ([`super::primal::solve_warm`])。行を外しても
    /// 今の解は主実行可能のまま (崩れるのは双対実行可能さだけ) なので、主単体法の第 2 段だけで解ける。自由にしたスラックは被約費用が 0 でなければ
    /// 基底に入るので、その後の [`Self::delete_rows_inner`] は基底のスラックごと行を消せる (今の [`Self::repair_basis`] は余った基底の構造列を
    /// 理由なく外して境界に置くので、主実行可能さも崩れていた)。外す行のスラックがすべて基底にあれば何もしない (反復は要らない)。
    /// 解けなければ何もしない (今までどおり)
    fn primal_before_delete(&mut self, remove: &[bool]) {
        let log = env_str!("ENOMOTO_MIP_PRIMAL_DEL_LOG").is_some();
        if log && self.status == Some(LpStatus::Optimal) {
            if let Some(b) = &self.basis {
                let n = self.n;
                let k = (0..remove.len()).filter(|&i| remove[i] && !b.contains(&(n + i))).count();
                if k > 0 {
                    DEL_PENDING.with(|c| c.set(Some((k, 0))));
                }
            }
        }
        if !primal_del_on() || self.status != Some(LpStatus::Optimal) || self.tw.is_some() {
            return;
        }
        let (n, m) = (self.n, self.rows.len());
        let Some(b) = self.basis.clone() else { return };
        if b.len() != m || self.std.n_rows != m || remove.len() != m {
            return;
        }
        let mut is_basic = vec![false; n + m];
        for &v in &b {
            is_basic[v] = true;
        }
        let freed: Vec<usize> = (0..m).filter(|&i| remove[i] && !is_basic[n + i]).collect();
        if freed.is_empty() {
            return;
        }
        let t0 = std::time::Instant::now();
        let mut std = self.std.clone();
        // 標準形の全列の値 (構造の列は平行移動の後、スラックは b - A x)
        let mut x = vec![0.0; n + m];
        for j in 0..n {
            x[j] = self.x[j] - self.shift[j];
        }
        let mut act = vec![0.0; m];
        for j in 0..n {
            if x[j] != 0.0 {
                for &(i, v) in std.cols.col(j) {
                    act[i] += v * x[j];
                }
            }
        }
        for i in 0..m {
            x[n + i] = std.b[i] - act[i];
        }
        for &i in &freed {
            std.lb[n + i] = f64::NEG_INFINITY;
            std.ub[n + i] = f64::INFINITY;
        }
        let it0 = sid::ext_iterations();
        let out = super::primal::solve_warm(&std, b, x);
        let iters = sid::ext_iterations() - it0;
        self.iters += iters;
        DEL_PENDING.with(|c| c.set(c.get().map(|(k, _)| (k, iters))));
        match out.and_then(|o| o.opt) {
            Some((nb, xa, y, _d, _lu)) => {
                let still = freed.iter().filter(|&&i| !nb.contains(&(n + i))).count();
                if log {
                    eprintln!("PRIMAL_DEL: {} rows removed, {} with a nonbasic slack: primal {iters} iterations ({:.4}s), {still} slacks still nonbasic", remove.iter().filter(|&&r| r).count(), freed.len(), t0.elapsed().as_secs_f64());
                }
                for j in 0..n {
                    self.x[j] = xa[j] + self.shift[j];
                }
                self.y = y;
                self.basis = Some(nb);
                self.lu = None;
                self.lu_cache = None;
                self.dse_cache = None;
                self.clear_memo();
            }
            None => {
                if log {
                    eprintln!("PRIMAL_DEL: {} rows with a nonbasic slack: the primal simplex did not finish ({iters} iterations); left as before", freed.len());
                }
            }
        }
    }

    /// 分解できた基底の控え ([`back`]) を始める・やめる (やめるときは控えを捨てる)
    pub fn set_basis_back(&mut self, on: bool) {
        self.back = (on && back::on()).then(|| Box::new(back::Back::new(self.rows.len())));
        if let Some(t) = self.tw.as_mut() {
            t.set_basis_back(on);
        }
    }

    /// 行列 (行の集合) の識別子 ([`Self::price_key`]。行の追加・削除・行の境界の変更で変わる。写しは同じ値を持つ)。
    pub fn matrix_key(&self) -> u64 {
        self.price_key
    }

    /// [`Self::delete_rows`] の本体。`rebuild` が偽なら標準形を作り直さない (直後に [`Self::add_rows_inner`] が作り直す)。
    /// 基底の修復 ([`Self::repair_basis`]) は標準形を見ないので、作り直しの前に行ってよい。
    fn delete_rows_inner(&mut self, remove: &[bool], rebuild: bool) {
        let m = self.rows.len();
        // 試作 `ENOMOTO_MIP_BINV_KEEP` ([`binv_keep_mode`]): 消す行のスラックがすべて基底にあり、今の基底の LU が控えにあれば、
        // 削除の前の LU・残る位置 (削除の前の位置)・削除の後に見込む基底を取っておく (下で基底が見込みどおりなら控える)
        self.binv_keep = None;
        let keep_prev = binv_keep_mode().and_then(|_| {
            let b = self.basis.as_ref()?;
            let c = self.lu_cache.as_ref().filter(|c| c.basis == *b && b.len() == m)?;
            let n = self.n;
            let mut basic_slack = vec![false; m];
            for &v in b {
                if v >= n && v - n < m {
                    basic_slack[v - n] = true;
                }
            }
            if (0..m).any(|i| remove[i] && !basic_slack[i]) {
                return None;
            }
            let mut ni = vec![usize::MAX; m];
            let mut k = 0usize;
            for i in 0..m {
                if !remove[i] {
                    ni[i] = k;
                    k += 1;
                }
            }
            let mut old_pos = Vec::with_capacity(k);
            let mut nb = Vec::with_capacity(k);
            for (p, &v) in b.iter().enumerate() {
                if v < n || !remove[v - n] {
                    old_pos.push(p);
                    nb.push(if v < n { v } else { n + ni[v - n] });
                }
            }
            Some((c.lu.clone(), old_pos, nb, ni))
        });
        // 試作 `ENOMOTO_MIP_LU_EXTEND`: 外す前の基底の分解の順 (外した行のスラックが基底にあった位置と、その行を順から抜く)
        let ext = self.lu_ext_start();
        if let Some(b) = self.back.as_mut() {
            b.delete_rows(self.n, remove, &self.rows);
        }
        let mut new_index = vec![usize::MAX; m];
        let mut k = 0;
        for i in 0..m {
            if !remove[i] {
                new_index[i] = k;
                k += 1;
            }
        }
        let keep = |v: &mut Vec<f64>| {
            let mut i = 0;
            v.retain(|_| {
                i += 1;
                !remove[i - 1]
            });
        };
        keep(&mut self.row_lo);
        keep(&mut self.row_up);
        keep(&mut self.y);
        self.br_rows.retain_mut(|r| {
            r.0 = new_index[r.0];
            r.0 != usize::MAX
        });
        self.br_ex.retain_mut(|r| {
            r.1 = new_index[r.1];
            r.1 != usize::MAX
        });
        let mut i = 0;
        Arc::make_mut(&mut self.rows).retain(|_| {
            i += 1;
            !remove[i - 1]
        });
        let n = self.n;
        let cache = self.dse_cache.take();
        if env_str!("ENOMOTO_MIP_DEBUG_DSE_CHECK").is_some() {
            let nonbasic_removed = (0..m).filter(|&i| remove[i] && self.basis.as_ref().is_some_and(|b| !b.contains(&(n + i)))).count();
            eprintln!("DSE_CHECK delete_rows: removing {} rows, {} of them with a nonbasic slack", remove.iter().filter(|&&r| r).count(), nonbasic_removed);
        }
        if let Some(b) = self.basis.take() {
            let same = matches!(cache.as_deref(), Some((cb, w)) if *cb == b && w.len() == b.len());
            let mut nb: Vec<usize> = Vec::with_capacity(k);
            let mut nw: Vec<f64> = Vec::with_capacity(k);
            for (p, &v) in b.iter().enumerate() {
                let keep = v < n || !remove[v - n];
                if keep {
                    nb.push(if v < n { v } else { n + new_index[v - n] });
                    if same {
                        nw.push(cache.as_ref().unwrap().1[p]);
                    }
                }
            }
            if same {
                self.dse_cache = Some(Arc::new((nb.clone(), nw)));
            }
            // 試作 `ENOMOTO_MIP_LU_EXTEND`: 外した行のスラックがすべて基底にあったときだけ、順から外した位置と行を抜いて番号を詰める
            // (基底の位置は残った位置の順、行は残った行の順)。外した行の数と外れた基底の位置の数が違えば (基底の外のスラックの行を
            // 外した) 使わない (基底が足りなくなり、下の修復が列を足す)
            if let Some((col, row, fill, _)) = ext {
                let mut new_pos = vec![usize::MAX; b.len()];
                let mut k2 = 0usize;
                for (p, &v) in b.iter().enumerate() {
                    if v < n || !remove[v - n] {
                        new_pos[p] = k2;
                        k2 += 1;
                    }
                }
                if k2 == k {
                    let col: Vec<usize> = col.iter().filter_map(|&p| (new_pos[p] != usize::MAX).then_some(new_pos[p])).collect();
                    let row: Vec<usize> = row.iter().filter_map(|&r| (new_index[r] != usize::MAX).then_some(new_index[r])).collect();
                    if col.len() == k && row.len() == k {
                        self.lu_ext = Some((col, row, fill, nb.clone()));
                    }
                }
            }
            self.basis = Some(nb);
        }
        if rebuild {
            self.rebuild();
        }
        self.repair_basis();
        if rebuild {
            self.lu_ext_finish();
        }
        // 基底を直したら重みは使わない
        if !matches!((&self.basis, self.dse_cache.as_deref()), (Some(b), Some((cb, _))) if b == cb) {
            self.dse_cache = None;
        }
        self.status = None;
        let sync = self.tw_sync;
        self.clear_memo();
        if let Some(t) = self.tw.as_mut() {
            let mut i = 0;
            self.tw_rs.retain(|_| {
                i += 1;
                !remove[i - 1]
            });
            t.delete_rows_inner(remove, rebuild);
            self.tw_sync = sync;
        }
        if let Some((lu, old_pos, nb, new_row)) = keep_prev {
            if self.basis.as_ref() == Some(&nb) {
                self.binv_keep = Some(Arc::new(BinvKeep { lu, basis: nb, old_pos, new_row }));
            }
        }
    }

    /// 基底列の数を行数に合わせる (多ければ構造列を外し、足りなければ非基底の行のスラックを入れる)。
    fn repair_basis(&mut self) {
        let m = self.rows.len();
        let n = self.n;
        let Some(b) = self.basis.as_mut() else { return };
        let mut used = vec![false; n + m];
        b.retain(|&v| v < n + m && !std::mem::replace(&mut used[v], true));
        // 両側とも無限の境界の行 (標準形では空の行、試作 `ENOMOTO_MIP_CLQ_LAZY`) のスラックは必ず基底に入れる (非基底だと基底が特異になり、
        // 分解の修復でスラックに置き換えられる列が増えて解き直しが重くなる)。余った分は下で構造列を後ろから外す
        if self.has_free_rows && !freerow_off('r') {
            for i in 0..m {
                if !used[n + i] && self.row_lo[i] == f64::NEG_INFINITY && self.row_up[i] == f64::INFINITY {
                    used[n + i] = true;
                    b.insert(0, n + i);
                }
            }
        }
        while b.len() > m {
            if let Some(pos) = b.iter().rposition(|&v| v < n) {
                let v = b.remove(pos);
                used[v] = false;
            } else {
                b.pop();
            }
        }
        let mut i = 0;
        while b.len() < m && i < m {
            if !used[n + i] {
                used[n + i] = true;
                b.push(n + i);
            }
            i += 1;
        }
    }

    pub fn basis(&self) -> Basis {
        self.basis_ref().clone()
    }

    /// [`Self::basis`] の参照 (同じ状態で何度呼んでも 1 回だけ作る)。
    pub fn basis_ref(&self) -> &Basis {
        self.basis_memo.get_or_init(|| self.compute_basis())
    }

    fn compute_basis(&self) -> Basis {
        let n = self.n;
        let m = self.rows.len();
        let mut col = vec![VarStatus::Lower; n];
        let mut row = vec![VarStatus::Lower; m];
        let mut is_basic = vec![false; n + m];
        if let Some(b) = &self.basis {
            for &v in b {
                is_basic[v] = true;
            }
        } else {
            for i in 0..m {
                is_basic[n + i] = true;
            }
        }
        for j in 0..n {
            col[j] = if is_basic[j] {
                VarStatus::Basic
            } else if self.lo[j].is_finite() && (self.x[j] - self.lo[j]).abs() <= 1e-9 * (1.0 + self.lo[j].abs()) {
                VarStatus::Lower
            } else if self.up[j].is_finite() && (self.x[j] - self.up[j]).abs() <= 1e-9 * (1.0 + self.up[j].abs()) {
                VarStatus::Upper
            } else if !self.lo[j].is_finite() && !self.up[j].is_finite() {
                VarStatus::Zero
            } else if self.lo[j].is_finite() {
                VarStatus::Lower
            } else {
                VarStatus::Upper
            };
        }
        // `ENOMOTO_MIP_BASIS_NB` (試作) を使うときは、範囲行でスラックが上限 (行の幅) にある行を反対の側 (σ = +1 なら下限) とする
        // (既定はスラックの位置を見ずに、スラック 0 の側とする)
        let ranged_side = basis_nb_any();
        for i in 0..m {
            // スラック 0 は σ = +1 なら行が上限、σ = -1 なら下限にある
            let at_su = ranged_side && !is_basic[n + i] && {
                let su = self.std.ub[n + i];
                su.is_finite() && su > 0.0 && {
                    let act = self.row_activities_ref()[i];
                    let sl = if self.sigma[i] > 0.0 { self.row_up[i] - act } else { act - self.row_lo[i] };
                    (sl - su).abs() <= 1e-9 * (1.0 + su.abs())
                }
            };
            row[i] = if is_basic[n + i] {
                VarStatus::Basic
            } else if (self.sigma[i] > 0.0) != at_su {
                VarStatus::Upper
            } else {
                VarStatus::Lower
            };
        }
        Basis { col, row }
    }

    pub fn set_basis(&mut self, b: &Basis) {
        let n = self.n;
        let mut list: Vec<usize> = (0..n).filter(|&j| b.col[j] == VarStatus::Basic).collect();
        list.extend((0..b.row.len().min(self.rows.len())).filter(|&i| b.row[i] == VarStatus::Basic).map(|i| n + i));
        self.basis = Some(list);
        self.repair_basis();
        self.lu = None;
        self.status = None;
        self.basis_nb = None;
        self.tw_sync = false;
        self.clear_state_memo();
        if super::nb_diag::on() {
            self.nb_diag = Some(Box::new(super::nb_diag::Pending::new(&b.col, &b.row, &self.sigma, n, self.rows.len())));
        }
    }

    /// 試作 (`ENOMOTO_MIP_BASIS_NB`): [`Self::set_basis`] に加えて、`b` の非基底の列・行の上限・下限 (Upper / Lower) を次の
    /// 求解の非基底列の置き場所の希望 ([`sid::set_warm_nb`]、[`Self::resume_nb`] と同じ -1 / +1) として渡す。既定の
    /// [`Self::set_basis`] は基底に入る列の集合だけを使い、置き場所は直前に解いた点 `x` からの推し量り ([`Self::nb_hint`]) で決める。
    /// `skip` の列 (分枝で固定・締めた列など、保存のときから境界の変わった列) と、Basic の列 (修復で基底から外れた列を含む)、
    /// 求解のときに指す側の境界が無限・固定 (下限 = 上限) の列は 0 (推し量りのまま) にする
    pub fn set_basis_nb(&mut self, b: &Basis, skip: &[usize]) {
        self.set_basis(b);
        self.resume_nb = None;
        let n = self.n;
        let m = self.rows.len();
        let mut h = vec![0i8; n + m];
        for j in 0..n.min(b.col.len()) {
            h[j] = match b.col[j] {
                VarStatus::Lower => -1,
                VarStatus::Upper => 1,
                _ => 0,
            };
        }
        for &j in skip {
            if j < n {
                h[j] = 0;
            }
        }
        // 行: σ = +1 ならスラック 0 (下限) は行が上限、σ = -1 なら行が下限
        for i in 0..m.min(b.row.len()) {
            let pos = self.sigma[i] > 0.0;
            h[n + i] = match (b.row[i], pos) {
                (VarStatus::Upper, true) | (VarStatus::Lower, false) => -1,
                (VarStatus::Lower, true) | (VarStatus::Upper, false) => 1,
                _ => 0,
            };
        }
        if let Some(bs) = &self.basis {
            for &v in bs {
                h[v] = 0;
            }
        }
        self.basis_nb = Some(h);
    }

    /// [`Self::basis_nb`] の希望を今の境界と照らして推し量り `h` に重ねる。変えた数を数える ([`BASIS_NB_STATS`])。
    fn apply_basis_nb(&self, h: &mut [i8], w: &[i8]) {
        let n = self.n;
        let (mut given, mut changed) = (0u64, 0u64);
        for k in 0..h.len().min(w.len()) {
            if w[k] == 0 {
                continue;
            }
            let (lo, up) = (self.std.lb[k], self.std.ub[k]);
            let ok = if k < n {
                lo < up && if w[k] < 0 { lo.is_finite() } else { up.is_finite() }
            } else {
                // スラックの下限は 0。等式行 (上限 0) は置き場所が意味を持たない
                up > 0.0 && (w[k] < 0 || up.is_finite())
            };
            if ok {
                given += 1;
                if h[k] != w[k] {
                    changed += 1;
                    h[k] = w[k];
                }
            }
        }
        use std::sync::atomic::Ordering::Relaxed;
        BASIS_NB_STATS[0].fetch_add(1, Relaxed);
        BASIS_NB_STATS[1].fetch_add(given, Relaxed);
        BASIS_NB_STATS[2].fetch_add(changed, Relaxed);
    }

    /// 費用 0 の内点法の双対 `y` (標準形の行、縮尺は問わない) から、`ENOMOTO_MIP_HO4_ACFIX` の `d` の証明に使う (下界 L, 被約費用 d) を作る
    /// ([`Self::interior_point`] の `acdual`。途中の反復の双対でも正しい: 試作 `ENOMOTO_MIP_HO4_ACFIX` の `k`・`p`)
    pub fn acdual_of(&self, y: &[f64]) -> Option<(f64, Vec<f64>)> {
        let n = self.n;
        let acdual = Some(y).and_then(|y| {
            let s = y.iter().fold(0.0f64, |a, v| a.max(v.abs()));
            (s > 0.0 && s.is_finite()).then(|| y.iter().map(|v| v / s).collect::<Vec<f64>>())
        });
        // 内点法の双対の向き (`c + A^T y` か `c - A^T y`) によらないよう、両方の符号で作って `-L` の小さい方を使う (どちらも正しい)
        acdual.and_then(|y| {
            let neg: Vec<f64> = y.iter().map(|v| -v).collect();
            let a = lagrange_std_c(&self.std, n, &y, true);
            let b = lagrange_std_c(&self.std, n, &neg, true);
            match (a, b) {
                (Some(a), Some(b)) => Some(if a.0 >= b.0 { a } else { b }),
                (a, b) => a.or(b),
            }
            // 受け取りの許容 (行・列の境界を 1e-6 まで破る点も実行可能とみなす) の分だけ下界を下げる: そういう点の活動量のずれは
            // 1e-6 × (Σ|y_i| + Σ|d_j|) を越えない。これがないと、`|d_j|` が許容と同じくらい小さい列で、受け取るはずの点を切りうる
            // (satellites2-60-fs では余裕を足しても固定 13140 列のまま。analysis/acfix_20261226)
            .map(|(l, d)| (l - 1e-6 * (y.iter().map(|v| v.abs()).sum::<f64>() + d.iter().map(|v| v.abs()).sum::<f64>()), d))
        })
    }

    /// 試作 `ENOMOTO_MIP_ZEROCOL` の `s`: 近似の双対 `y` で、境界が無限の側をわずかに向いた構造列があると下界は -∞ になる。そういう列が触れる行の `y` を
    /// ちょうど 0 にして (列の被約費用もちょうど 0 になる)、向く列がなくなるまで繰り返した `y` を返す。最大の絶対値で正規化する。触れる行が証明に要らない
    /// (双対が 0 へ行く) なら失うものはわずかで、要る行なら下界が悪くなって証明が通らないだけ: どの `y` でも [`Self::acdual_of`] の証明は正しい。
    /// 正規化・符号は [`Self::acdual_of`] が選ぶので、`y` と `-y` の両方に使うこと。戻り値は (y, 0 にした行の数, 0 にした |y| の最大)
    pub fn acdual_repair(&self, y: &[f64]) -> Option<(Vec<f64>, usize, f64)> {
        let (n, std) = (self.n, &self.std);
        let s = y.iter().fold(0.0f64, |a, v| a.max(v.abs()));
        if y.len() != std.n_rows || !(s > 0.0 && s.is_finite()) {
            return None;
        }
        let mut y: Vec<f64> = y.iter().map(|v| v / s).collect();
        for j in n..std.n_total {
            if let [(i, a)] = *std.cols.col(j) {
                let d = -a * y[i];
                if (d > 0.0 && !std.lb[j].is_finite()) || (d < 0.0 && !std.ub[j].is_finite()) {
                    y[i] = 0.0;
                }
            }
        }
        let inf: Vec<usize> = (0..n).filter(|&j| !std.lb[j].is_finite() || !std.ub[j].is_finite()).collect();
        let (mut cnt, mut big) = (0usize, 0.0f64);
        loop {
            let mut hit = false;
            for &j in &inf {
                let d: f64 = -std.cols.col(j).iter().map(|&(i, a)| a * y[i]).sum::<f64>();
                if (d > 0.0 && !std.lb[j].is_finite()) || (d < 0.0 && !std.ub[j].is_finite()) {
                    hit = true;
                    for &(i, _) in std.cols.col(j) {
                        if y[i] != 0.0 {
                            cnt += 1;
                            big = big.max(y[i].abs());
                            y[i] = 0.0;
                        }
                    }
                }
            }
            if !hit {
                break;
            }
        }
        Some((y, cnt, big))
    }

    /// 試作 `ENOMOTO_MIP_HO4_ACFIX` の `k` の診断: [`Self::acdual_of`] と同じ正規化・両符号・許容の余裕で、構造列の無限の境界の側に
    /// `alt_lo`・`alt_up` (元の空間の構造列の境界。有限なら使う) を入れた下界と被約費用、無限の境界の列の内訳 ([`lagrange_std_alt`]) を返す
    #[allow(clippy::type_complexity)]
    pub fn acdual_diag(&self, y: &[f64], alt_lo: &[f64], alt_up: &[f64]) -> Option<(f64, Vec<f64>, [usize; 4], f64, f64)> {
        let n = self.n;
        let s = y.iter().fold(0.0f64, |a, v| a.max(v.abs()));
        if !(s > 0.0 && s.is_finite()) {
            return None;
        }
        let y: Vec<f64> = y.iter().map(|v| v / s).collect();
        let neg: Vec<f64> = y.iter().map(|v| -v).collect();
        let lo: Vec<f64> = (0..n).map(|j| alt_lo[j] - self.shift[j]).collect();
        let up: Vec<f64> = (0..n).map(|j| alt_up[j] - self.shift[j]).collect();
        let a = lagrange_std_alt(&self.std, n, &y, &lo, &up);
        let b = lagrange_std_alt(&self.std, n, &neg, &lo, &up);
        let r = match (a, b) {
            (Some(a), Some(b)) => Some(if a.0 >= b.0 { a } else { b }),
            (a, b) => a.or(b),
        };
        r.map(|(l, d, c, m, sm)| (l - 1e-6 * (y.iter().map(|v| v.abs()).sum::<f64>() + d.iter().map(|v| v.abs()).sum::<f64>()), d, c, m, sm))
    }

    /// 試作 `ENOMOTO_MIP_HO4_ACFIX` の `k` の診断 (k3): 終わりの双対 `y_end` で、境界の無限の側を向く被約費用の構造列があって下界が -∞ の
    /// とき、その列がどれも正しい向き (か 0) にある途中の双対 `y_mid` と y = (1-t) y_end + t y_mid に混ぜる (どちらも最大の絶対値で正規化)。
    /// t は、逆に出た列 j の |d_end_j| / (|d_end_j| + |d_mid_j|) の最大 (d_mid_j = 0 なら 1) を少し越える値で、列ごとの比から決まる。
    /// 混ぜた双対の下界は [`Self::acdual_of`] と同じ安全な計算で出し直す。両方の符号を試し、下界の大きい方の (t, 下界, 被約費用) を返す
    #[allow(clippy::type_complexity)]
    pub fn acdual_mix(&self, y_end: &[f64], y_mid: &[f64]) -> Option<(f64, f64, Vec<f64>)> {
        let (n, std) = (self.n, &self.std);
        let nz = |y: &[f64]| {
            let s = y.iter().fold(0.0f64, |a, v| a.max(v.abs()));
            (y.len() == std.n_rows && s > 0.0 && s.is_finite()).then(|| y.iter().map(|v| v / s).collect::<Vec<f64>>())
        };
        let (ye, ym) = (nz(y_end)?, nz(y_mid)?);
        let dcol = |y: &[f64], j: usize| -> f64 { std.cols.col(j).iter().map(|&(i, a)| -a * y[i]).sum() };
        let mut best: Option<(f64, f64, Vec<f64>)> = None;
        for sg in [1.0f64, -1.0] {
            let mut t = 0.0f64;
            let mut ok = true;
            for j in 0..n {
                let (l, u) = (std.lb[j], std.ub[j]);
                if l >= u || (l.is_finite() && u.is_finite()) {
                    continue;
                }
                let bad = |d: f64| (d > 0.0 && !l.is_finite()) || (d < 0.0 && !u.is_finite());
                let (de, dm) = (sg * dcol(&ye, j), sg * dcol(&ym, j));
                if bad(dm) {
                    ok = false;
                    break;
                }
                if bad(de) {
                    t = t.max(if dm == 0.0 { 1.0 } else { de.abs() / (de.abs() + dm.abs()) });
                }
            }
            if !ok || t == 0.0 {
                continue;
            }
            let t = (t * (1.0 + 1e-6) + 1e-12).min(1.0);
            let y: Vec<f64> = ye.iter().zip(&ym).map(|(a, b)| sg * ((1.0 - t) * a + t * b)).collect();
            if let Some((l, d)) = self.acdual_of(&y) {
                if best.as_ref().is_none_or(|b| l > b.1) {
                    best = Some((t, l, d));
                }
            }
        }
        best
    }

    /// 今の LP (行・列の境界・費用) を内点法で解いた点 (元の空間の構造列の値) を返す。`zero_cost` なら費用 0
    /// (実行可能領域の中心付近の点)。`want_vertex` なら、その点からクロスオーバーの押し出しだけで作った頂点と
    /// 基底 (標準形の列番号: 構造列 j < n、スラック n + i) も返す。この基底は**双対実行可能とは限らない**ので、
    /// warm start ([`Self::set_basis_cols`]) にだけ使い、最適基底 (下界・被約費用) として使ってはいけない。
    /// `deadline` を過ぎたら打ち切って `None`。
    pub fn interior_point(&self, zero_cost: bool, want_vertex: bool, deadline: std::time::Instant) -> Option<InteriorPoint> {
        use std::sync::atomic::{AtomicBool, Ordering};
        use std::sync::Arc;
        let token = Arc::new(AtomicBool::new(false));
        let done = Arc::new(AtomicBool::new(false));
        let abort = IPM_ABORT.with(|a| a.borrow().clone());
        // 時間切れ (か、呼び手が渡した打ち切りの条件 [`with_ipm_abort`]) でトークンを立てる見張り (内点法・クロスオーバーはトークンを見て止まる)
        let watch = {
            let (token, done) = (token.clone(), done.clone());
            std::thread::spawn(move || {
                while !done.load(Ordering::Relaxed) {
                    if std::time::Instant::now() >= deadline || abort.as_ref().is_some_and(|f| f()) {
                        token.store(true, Ordering::Relaxed);
                        return;
                    }
                    std::thread::park_timeout(std::time::Duration::from_millis(5));
                }
            })
        };
        let r = crate::cancel::with_token(Some(token.clone()), || super::crossover::interior_point(&self.std, zero_cost, want_vertex));
        done.store(true, Ordering::Relaxed);
        // 眠りの残り (最大 5 ミリ秒) を待たない: 小さい問題では内点法そのものより長い
        watch.thread().unpark();
        let _ = watch.join();
        if token.load(Ordering::Relaxed) {
            return None;
        }
        let r = r?;
        let n = self.n;
        let to_orig = |z: &[f64]| -> Vec<f64> { (0..n).map(|j| z[j] + self.shift[j]).collect() };
        let x = to_orig(&r.x);
        let vertex = r.vertex.map(|(b, xv)| (b, xv.map(|v| to_orig(&v))));
        // 標準形の目的は平行移動した列 `x' = x - shift` のもの: 元の単位は `c·shift` を足す (`xolazy_duals` と同じ)
        let lag = r.y.as_deref().and_then(|y| lagrange_std(&self.std, n, y)).map(|(l, d)| (l + (0..n).map(|j| self.std.c[j] * self.shift[j]).sum::<f64>(), d));
        let acdual = r.y0.as_deref().and_then(|y| self.acdual_of(y));
        let y = r.y.clone();
        Some(InteriorPoint { x, vertex, lag, acdual, y })
    }

    /// 基底を標準形の列番号 (長さ m) で直接与える (特異なら修復する)。`x` を渡すと、次の求解の非基底列の
    /// 置き場所の希望 ([`Self::nb_hint`]) をその点から作る。基底は双対実行可能でなくてよい (二段解法の warm start は
    /// 非基底列を被約費用の符号の側 (無限なら記号的な M) に置くか費用をずらして始め、最後に真の費用で仕上げる)。
    pub fn set_basis_cols(&mut self, b: &[usize], x: Option<&[f64]>) {
        if b.len() != self.rows.len() {
            return;
        }
        self.basis = Some(b.to_vec());
        self.repair_basis();
        if let Some(x) = x {
            self.x.copy_from_slice(&x[..self.n]);
        }
        self.lu = None;
        self.status = None;
        self.clear_memo();
    }

    pub fn basic_var(&self, s: usize) -> usize {
        match &self.basis {
            Some(b) => b[s],
            None => self.n + s,
        }
    }

    /// 今の基底の DSE 重み (直前の求解の最後の値。基底が変わっていなければ) を、基底変数の番号 (構造列 j < n、
    /// 行 n + i) との組で返す。待ち行列のノードに基底と一緒に保存する。
    pub fn dse_snapshot(&self) -> Option<Vec<(u32, f32)>> {
        // 双子で解いた後は双子の重み (基底変数の番号との組なので基底の並びによらない。本体の仕上げで基底が動いていても、
        // 戻すときに [`Self::set_dse_vars`] が今の基底にない変数を捨て、ない変数は 1 にする)。本体の重みは仕上げ (単位重みから始めて
        // ふつう 0 ピボット) のもので、保存すると戻したノードの LP が単位重みで始まる (uccase12 で 1 回 1 万反復超)
        if let Some(t) = self.tw.as_deref().filter(|_| self.tw_sync) {
            return t.dse_snapshot();
        }
        match (&self.basis, self.dse_cache.as_deref()) {
            (Some(b), Some((cb, w))) if b == cb && w.len() == b.len() => Some(b.iter().zip(w).map(|(&v, &x)| (v as u32, x as f32)).collect()),
            _ => None,
        }
    }

    /// [`Self::dse_snapshot`] の重みを今の基底に当てはめる (番号は今の LP の行に合わせてあること)。基底にない
    /// 変数の重みは捨て、重みのない基底変数は 1。次の求解が引き継ぐかは [`sid::WARM_DSE_ONCE`] などで決まる。
    pub fn set_dse_vars(&mut self, w: &[(u32, f32)]) {
        let Some(b) = &self.basis else { return };
        // 渡されなかった重みは `INFINITY` の印 (1 にする)。渡された `NaN` (未知、求解の始めに厳密な値を埋める) はそのまま
        let mut map = vec![f32::INFINITY; self.n + self.rows.len()];
        for &(v, x) in w {
            if (v as usize) < map.len() {
                map[v as usize] = x;
            }
        }
        // 試作 `ENOMOTO_MIP_DSE_INIT` の `m` ([`sid::dse_init_has`]): 重みのない基底変数は 1 でなく未知 (求解の始めに厳密な値で埋める)
        let missing = if sid::dse_init_has('m') { f64::NAN } else { 1.0 };
        let ws: Vec<f64> = b.iter().map(|&v| if map[v].is_infinite() { missing } else if map[v].is_nan() { f64::NAN } else { (map[v] as f64).max(1e-8) }).collect();
        self.dse_cache = Some(Arc::new((b.clone(), ws)));
        self.dse_age = 0;
    }

    /// 今の基底の DSE 重み ([`Self::dse_cache`]) の育ち具合 (重みを初期化してからの反復の数、厳密な値なら `u64::MAX`)。
    /// 重みがない (次の求解は単位重みから始まる) なら `None`。
    pub fn dse_age(&self) -> Option<u64> {
        if let Some(t) = self.tw_same() {
            return t.dse_age();
        }
        match (&self.basis, self.dse_cache.as_deref()) {
            (Some(b), Some((cb, w))) if b == cb && w.len() == b.len() => Some(self.dse_age),
            _ => None,
        }
    }

    /// 試作 `ENOMOTO_MIP_BG_CUTS_DSE=g`: 今の基底 (直前の最適基底) の厳密な DSE 重みを、手元の LU キャッシュから行ごとの
    /// BTRAN で計算し、次の求解に引き継ぐ重みにする。`stop` は 32 行ごとに見て、真ならやめて今の重みを残す。
    /// 計算したら `Some(true)`、やめたら `Some(false)`、同じ基底の LU がなければ `None`。
    pub fn recompute_dse_exact(&mut self, stop: &dyn Fn() -> bool) -> Option<bool> {
        if self.tw_same().is_some() {
            return self.tw.as_mut().unwrap().recompute_dse_exact(stop);
        }
        let b = self.basis.as_ref()?;
        let c = self.lu_cache.as_ref()?;
        if c.basis != *b || b.len() != self.rows.len() {
            return None;
        }
        match super::exact_dse_weights_stoppable(b.len(), &c.lu, stop) {
            Some(w) => {
                self.dse_cache = Some(Arc::new((b.clone(), w)));
                self.dse_age = u64::MAX;
                Some(true)
            }
            None => Some(false),
        }
    }

    /// 今の基底の LU キャッシュ (直前の最適基底のもので、基底がそのままなら) を DSE 重みと一緒に取り出す。
    pub fn lu_snapshot(&self) -> Option<LuSnapshot> {
        let tw = self.tw_same().and_then(|t| t.lu_snapshot()).map(Box::new);
        let c = match self.lu_cache.as_ref() {
            Some(c) if matches!(&self.basis, Some(b) if *b == c.basis) => c,
            // 本体の LU がない (双子の確かめで仕上げを省いた) なら双子の LU だけ
            _ => return tw.map(|tw| LuSnapshot { lu: None, dse: None, price_key: self.price_key, tw: Some(tw) }),
        };
        // `ENOMOTO_MIP_NO_SIBLING_LU_DSE`: DSE 重みは持たない (戻したときは置いた基底の重みがあればそれを使う)
        let dse = match &self.dse_cache {
            Some(d) if d.0 == c.basis && d.1.len() == c.basis.len() && env_str!("ENOMOTO_MIP_NO_SIBLING_LU_DSE").is_none() => Some(d.clone()),
            _ => None,
        };
        Some(LuSnapshot { lu: Some(c.clone()), dse, price_key: self.price_key, tw })
    }

    /// [`Self::lu_snapshot`] を戻す。行列が取り出したときのままで、今の基底が LU の基底と同じ集合のときだけ、基底を
    /// LU の基底位置の順に並べ直して LU キャッシュと DSE 重みを差し替え、真を返す ([`Self::set_basis`] は番号順に
    /// 並べるので、並びを合わせないと次の求解が LU を使わない)。それ以外は何もしない。
    pub fn adopt_lu_snapshot(&mut self, s: &LuSnapshot) -> bool {
        // 試作 `ENOMOTO_MIP_LPSCALE`: 双子の LU があれば先に双子に戻す (次の求解は双子で解くので、本体の LU はなくてよい)
        if let (Some(stw), true) = (s.tw.as_deref(), self.tw.is_some()) {
            if s.price_key != self.price_key {
                return false;
            }
            let self_ok = s.lu.is_some() && self.adopt_lu_snapshot_own(s);
            if !self_ok {
                self.tw_sync = false;
            }
            // 本体の基底を双子に写してから (同じ集合のときだけ) 双子の LU の並びに直す
            self.tw_pull();
            if self.tw.as_mut().unwrap().adopt_lu_snapshot(stw) {
                if !self_ok {
                    self.basis = self.tw.as_ref().unwrap().basis.clone();
                    self.lu = None;
                    self.status = None;
                    self.clear_state_memo();
                }
                self.tw_sync = true;
                return true;
            }
            self.tw_sync = false;
            return self_ok;
        }
        if s.lu.is_none() {
            return false;
        }
        self.adopt_lu_snapshot_own(s)
    }

    /// [`Self::adopt_lu_snapshot`] の本体の LU の分 (`s.lu` があること)
    fn adopt_lu_snapshot_own(&mut self, s: &LuSnapshot) -> bool {
        let m = self.rows.len();
        let nt = self.n + m;
        let Some(slu) = s.lu.as_ref() else { return false };
        let cb = &slu.basis;
        if s.price_key != self.price_key || cb.len() != m {
            return false;
        }
        let Some(b) = &self.basis else { return false };
        if b.len() != m {
            return false;
        }
        // 同じ集合か (どちらも重複のない m 個)
        let mut pos = vec![usize::MAX; nt];
        for (k, &v) in b.iter().enumerate() {
            if v < nt {
                pos[v] = k;
            }
        }
        if cb.iter().any(|&v| v >= nt || pos[v] == usize::MAX) {
            return false;
        }
        // DSE 重み: 取り出したときの重み、なければ今の基底の重み (ノードに保存した重みなど) を並べ直す
        let dse: Option<Arc<(Vec<usize>, Vec<f64>)>> = match (&s.dse, self.dse_cache.as_deref()) {
            (Some(d), _) if d.1.len() == m => Some(d.clone()),
            (_, Some((db, w))) if db == b && w.len() == m => Some(Arc::new((cb.clone(), cb.iter().map(|&v| w[pos[v]]).collect::<Vec<f64>>()))),
            _ => None,
        };
        sid::xcount("n_sib_lu");
        self.basis = Some(cb.clone());
        self.dse_cache = dse;
        self.dse_age = 0;
        self.lu_cache = Some(slu.clone());
        self.lu = None;
        self.status = None;
        self.tw_sync = false;
        self.clear_state_memo();
        true
    }

    /// 双子が本体と同じ基底を持ち、次の求解の出発点になっているなら双子
    fn tw_same(&self) -> Option<&TwoStageLp> {
        let t = self.tw.as_deref()?;
        if !self.tw_sync {
            return None;
        }
        let (Some(a), Some(b)) = (t.basis.as_ref(), self.basis.as_ref()) else { return None };
        if a.len() != b.len() {
            return None;
        }
        if a == b {
            return Some(t);
        }
        // 同じ集合か (並びは仕上げの分解で変わりうる)
        let mut seen = vec![false; self.n + self.rows.len()];
        for &v in a {
            if v < seen.len() {
                seen[v] = true;
            }
        }
        b.iter().all(|&v| v < seen.len() && seen[v]).then_some(t)
    }

    /// 双子を本体に合わせる (本体の基底が外から置かれた後、双子で解く前): 基底・解 (`x / c`)・非基底列の置き場所の希望・
    /// (同じ基底の) DSE 重み。双子の LU キャッシュは双子の中で基底と照らして使う
    fn tw_pull(&mut self) {
        let Some(t) = self.tw.as_mut() else { return };
        t.clear_memo();
        t.basis = self.basis.clone();
        for j in 0..self.n {
            t.x[j] = self.x[j] / self.tw_cs[j];
        }
        t.resume_nb = self.resume_nb.clone();
        t.basis_nb = self.basis_nb.clone();
        t.dse_cache = self.dse_cache.clone();
        t.dse_age = self.dse_age;
        t.lu = None;
        t.status = None;
        t.ray = None;
        t.intercept = None;
        self.tw_sync = true;
    }

    pub fn dse_weight(&self, _s: usize) -> f64 {
        1.0
    }

    pub fn last_status(&self) -> Option<LpStatus> {
        self.status
    }

    /// LU と DSE 重みは `Arc` の共有 (複製しない)。
    pub fn save_state(&self) -> TwoStageState {
        let tw = self.tw.as_deref().map(|t| Box::new(TwState { basis: t.basis.clone(), x: t.x.clone(), lu_cache: t.lu_cache.clone(), dse_cache: t.dse_cache.clone(), dse_age: t.dse_age, sync: self.tw_sync }));
        TwoStageState { lo: self.lo.clone(), up: self.up.clone(), basis: self.basis.clone(), x: self.x.clone(), y: self.y.clone(), status: self.status, lu_cache: self.lu_cache.clone(), dse_cache: self.dse_cache.clone(), dse_age: self.dse_age, tw, br: self.node_rows_now() }
    }

    pub fn restore_state(&mut self, s: &TwoStageState) {
        self.binv_keep = None;
        for j in 0..self.n {
            if self.lo[j] != s.lo[j] || self.up[j] != s.up[j] {
                self.set_col_bounds(j, s.lo[j], s.up[j]);
            }
        }
        if !self.br_rows.is_empty() || !s.br.is_empty() {
            for (i, l, u) in self.br_rows.clone() {
                if !s.br.iter().any(|r| r.0 == i) {
                    self.set_row_node(i, l, u);
                }
            }
            for &(i, l, u) in &s.br {
                self.set_row_node(i, l, u);
            }
        }
        if self.basis != s.basis {
            self.lu = None;
        }
        self.basis = s.basis.clone();
        self.lu_cache = s.lu_cache.clone();
        self.dse_cache = s.dse_cache.clone();
        self.dse_age = s.dse_age;
        self.x.clone_from(&s.x);
        self.y.clone_from(&s.y);
        self.status = s.status;
        self.clear_memo();
        // 双子も保存したときの状態に戻す (列の境界は `set_col_bounds` が写した)
        if let (Some(t), Some(ts)) = (self.tw.as_mut(), s.tw.as_deref()) {
            if t.basis != ts.basis {
                t.lu = None;
            }
            t.basis = ts.basis.clone();
            t.lu_cache = ts.lu_cache.clone();
            t.dse_cache = ts.dse_cache.clone();
            t.dse_age = ts.dse_age;
            t.x.clone_from(&ts.x);
            t.status = None;
            t.clear_memo();
            self.tw_sync = ts.sync;
        }
    }

    /// [`Self::lost`] を置く。使うのは二段解法の反復の上限 (`ENOMOTO_T_MIP_G5SEQ_C`・`ENOMOTO_T_MIP_TIMEDEP_RACE_C`) と大きさの門
    /// (`ENOMOTO_T_MIP_G5SEQ_SIZE`)。落とす前と同じ線にしないと、neos-933966 の根の LP が上限に早く着き、同じ LP を 2 回解いた
    /// (4.2 → 8.9 秒、analysis/finaldrop_20261226 の 7.1 節)
    pub(crate) fn set_lost(&mut self, cols: usize, nnz: usize) {
        self.lost = (cols, nnz);
    }

    /// 費用の揺らしを引く列の番号 ([`super::ColTags`]) を置く
    pub(crate) fn set_col_tags(&mut self, t: super::ColTags) {
        self.std.tags = t;
    }

    /// LP を解く。基底がなく (warm start できない)、このスレッドの [`set_cold_race_threads`] が 2 以上なら、
    /// 二段解法と内点法 + クロスオーバーで同時に解く ([`Self::solve_race`])。それ以外は二段解法だけ ([`Self::solve_once`])。
    pub fn solve(&mut self, lim: &SolveLimits) -> LpStatus {
        use crate::mip::dyncount_pre as dc;
        let t_dc = (dc::on() && lim.deadline.is_some()).then(std::time::Instant::now);
        let r = self.solve_acct(lim);
        let r = self.prunechk(r, lim, true);
        if let Some(t) = t_dc {
            dc::wall(dc::K::LP_WALL, t, lim.deadline, r == LpStatus::TimeLimit && !crate::ticks::over() && lim.deadline.is_some_and(|d| std::time::Instant::now() >= d));
        }
        self.start_basis = None;
        if detlog_on() {
            detlog(&format!("lp {r:?} it {} obj {:016x} n {} m {} tk {:.0} cut {:016x}", self.iters, self.objective().to_bits(), self.n, self.rows.len(), crate::ticks::total(), lim.cutoff.to_bits()));
        }
        r
    }

    /// `ENOMOTO_MIP_PRUNECHK` ([`super::prunechk`]) の関門: 求解の結論 `st` (打ち切り値以上・実行不能) を元の行と境界から確かめる。
    /// 確かめられなければ、標準形を今の行と境界から作り直して打ち切り値なしで 1 回だけ解き直し (`retry`)、それでもだめなら `Error`
    /// (呼び手は LP の値なしで分ける)
    pub(crate) fn prunechk(&mut self, st: LpStatus, lim: &SolveLimits, retry: bool) -> LpStatus {
        use super::prunechk as pc;
        if pc::mode() == 0 {
            return st;
        }
        let t0 = std::time::Instant::now();
        let ns = |t: std::time::Instant| t.elapsed().as_nanos() as u64;
        let Some(k) = self.prunechk_kind(st, lim.cutoff) else {
            if st == LpStatus::Optimal && (pc::optimal_too() || pc::offset_mode() == 2 && self.offset_cancels()) {
                self.prunechk_optimal();
                pc::add(13, ns(t0));
            }
            return st;
        };
        pc::add(k, 1);
        let st0 = st;
        let ok = self.prunechk_ok(k, lim.cutoff);
        pc::add(13, ns(t0));
        if ok {
            return st;
        }
        pc::add(3 + k, 1);
        let debug = env_str!("ENOMOTO_MIP_DEBUG_PRUNECHK").is_some();
        if debug {
            self.prunechk_dump(k, lim.cutoff);
        }
        if k != 2 {
            let v = pc::View { rows: &self.rows, row_lo: &self.row_lo, row_up: &self.row_up, lo: &self.lo, up: &self.up };
            if pc::polish_ok(&v, &self.cost, &self.row_duals(), (k == 1).then_some(&self.x[..]), lim.cutoff, self.obj_off.unwrap_or(0.0)) {
                pc::add(18, 1);
                return st;
            }
        }
        if pc::mode() == 1 {
            return st;
        }
        if retry {
            pc::add(7, 1);
            let t0 = std::time::Instant::now();
            // 解き直しても結論が同じなら、この状態に戻す (道筋を変えない)
            let (keep, obj0) = (self.save_state(), self.objective());
            self.rebuild();
            self.lu = None;
            self.dse_cache = None;
            self.resume_nb = None;
            self.basis_nb = None;
            self.clear_memo();
            let st = self.solve_acct(&SolveLimits { cutoff: f64::INFINITY, ..*lim });
            pc::add(14, ns(t0));
            match self.prunechk_kind(st, lim.cutoff) {
                None => {
                    pc::add(if st == LpStatus::Optimal { 9 } else { 10 }, 1);
                    if st == LpStatus::Optimal {
                        self.prunechk_optimal();
                    }
                    return st;
                }
                Some(k1) if self.prunechk_ok(k1, lim.cutoff) => {
                    pc::add(8, 1);
                    if debug {
                        eprintln!("PRUNECHK re-solved: kind {k} -> {k1} obj {obj0:.12e} -> {:.12e}", self.objective());
                    }
                    if k != 2 && k1 != 2 {
                        pc::add(19, 1);
                        self.restore_state(&keep);
                        return st0;
                    }
                    return st;
                }
                _ => {}
            }
        }
        pc::add(11, 1);
        self.status = Some(LpStatus::Error);
        LpStatus::Error
    }

    /// 今の費用の、LP の外で足す目的の定数を与える (元の目的値 = `c·x` + 定数)。[`super::prunechk::size`] と
    /// [`StdForm::obj_size`] が許容の基準に使う
    pub(crate) fn set_objective_offset(&mut self, off: f64) {
        self.obj_off0 = (super::prunechk::offset_mode() != 0 && off.is_finite()).then(|| (off, Arc::from(&self.cost[..])));
        self.obj_off = self.obj_off0.as_ref().map(|v| v.0);
    }

    /// 最適値 `c·x` が目的の定数と打ち消し合い、元の目的値が `c·x` より小さいか (`ENOMOTO_MIP_PRUNECHK_OFF=1o` で打ち切り値より下の最適値も検算する場合)
    fn offset_cancels(&self) -> bool {
        let v = self.objective();
        self.obj_off.is_some_and(|o| (v + o).abs() < v.abs())
    }

    /// 最適に終わった LP の値を確かめ、行の重みから言える下界に届かない分を `polish_gap` に入れる ([`Self::objective`] はこれを引く)
    fn prunechk_optimal(&mut self) {
        use super::prunechk as pc;
        pc::add(15, 1);
        let v = pc::View { rows: &self.rows, row_lo: &self.row_lo, row_up: &self.row_up, lo: &self.lo, up: &self.up };
        let obj = self.objective();
        match pc::optimal_gap(&v, &self.cost, &self.row_duals(), &self.x, obj, self.obj_off.unwrap_or(0.0)) {
            Some(g) if g > 0.0 => {
                pc::add(16, 1);
                if env_str!("ENOMOTO_MIP_DEBUG_PRUNECHK").is_some() {
                    let s = pc::split(&v, &self.cost, &self.row_duals(), &self.x);
                    // 同じ行・境界の写しを一から解き、その点の値 (上界) と、行の重みからの下界で、値が本当に高いかを見る
                    let mut f = TwoStageLp::new(&self.lo, &self.up, &self.cost, &self.rows, &self.row_lo, &self.row_up);
                    let sf = f.solve_acct(&SolveLimits::default());
                    let yf = f.row_duals();
                    let b = if yf.len() == self.rows.len() { pc::bound(&v, Some(&self.cost), &yf, 1.0, 1e-9 * (1.0 + yf.iter().fold(0.0f64, |a, t| a.max(t.abs()))), true) } else { f64::NAN };
                    eprintln!("PRUNECHK optimal: m {} n {} obj {obj:.12e} lowered by {g:.6e} rows {:?} cols {:?} fresh {sf:?} value {:.12e} bound {b:.12e}", self.rows.len(), self.n, s[0], s[1], f.objective());
                }
                if pc::mode() == 2 {
                    self.polish_gap += g;
                }
            }
            None => pc::add(17, 1),
            _ => {}
        }
    }

    /// 枝を捨てる根拠になる結論か (0: 打ち切り値で止めた、1: 最適値が打ち切り値以上、2: 実行不能)
    fn prunechk_kind(&self, st: LpStatus, cutoff: f64) -> Option<usize> {
        match st {
            LpStatus::ObjectiveBound => Some(0),
            LpStatus::Optimal if cutoff.is_finite() && self.objective() >= cutoff => Some(1),
            LpStatus::Infeasible => Some(2),
            _ => None,
        }
    }

    fn prunechk_ok(&self, k: usize, cutoff: f64) -> bool {
        let v = super::prunechk::View { rows: &self.rows, row_lo: &self.row_lo, row_up: &self.row_up, lo: &self.lo, up: &self.up };
        if k == 2 {
            self.farkas_ray().is_some_and(|y| super::prunechk::infeasible_ok(&v, &y))
        } else {
            super::prunechk::bound_ok(&v, &self.cost, &self.row_duals(), cutoff, self.obj_off.unwrap_or(0.0))
        }
    }

    /// 診断 `ENOMOTO_MIP_DEBUG_PRUNECHK`: 落ちた検算の中身
    fn prunechk_dump(&self, k: usize, cutoff: f64) {
        let v = super::prunechk::View { rows: &self.rows, row_lo: &self.row_lo, row_up: &self.row_up, lo: &self.lo, up: &self.up };
        let y = if k == 2 { self.farkas_ray().unwrap_or_default() } else { self.row_duals() };
        let ymax = y.iter().fold(0.0f64, |a, t| a.max(t.abs()));
        let c = (k != 2).then_some(&self.cost[..]);
        let t = 1e-6f64.min(1e-9 * (1.0 + ymax));
        let b = |s: f64, t: f64| super::prunechk::bound(&v, c, &y, s, t, true);
        let shift = self.shift.iter().fold(0.0f64, |a, t| a.max(t.abs()));
        eprintln!(
            "PRUNECHK fail: kind {k} m {} n {} cutoff {cutoff:.12e} obj {:.12e} bound {:.12e} / {:.6e}, with any reduced cost at infinite bounds {:.12e} / {:.6e}, ymax {ymax:.3e} |y| {} max shift {shift:.3e}",
            self.rows.len(), self.n, self.objective(), b(1.0, t), b(-1.0, t), b(1.0, f64::INFINITY), b(-1.0, f64::INFINITY), y.len()
        );
        if k == 1 {
            eprintln!("PRUNECHK split (sum, max, weight): rows {:?} cols {:?}", super::prunechk::split(&v, &self.cost, &y, &self.x)[0], super::prunechk::split(&v, &self.cost, &y, &self.x)[1]);
        }
    }

    fn solve_acct(&mut self, lim: &SolveLimits) -> LpStatus {
        self.binv_keep = None;
        let _tk = crate::mip::tkscan::span("lp");
        // 診断 `ENOMOTO_MIP_LPACCT` ([`lpacct_on`]): 一番外の呼び出しだけ、回数・反復・秒を数える
        if !lpacct_on() || LPACCT_DEPTH.with(|d| d.get()) > 0 {
            return self.solve_core(lim);
        }
        LPACCT_DEPTH.with(|d| d.set(1));
        let (it0, t0) = (self.iters, std::time::Instant::now());
        let r = self.solve_core(lim);
        LPACCT_DEPTH.with(|d| d.set(0));
        let add = [1, self.iters.saturating_sub(it0), t0.elapsed().as_nanos() as u64];
        LPACCT.with(|c| {
            let mut v = c.get();
            for k in 0..3 {
                v[k] += add[k];
                LPACCT_ALL[k].fetch_add(add[k], std::sync::atomic::Ordering::Relaxed);
            }
            c.set(v);
        });
        r
    }

    fn solve_core(&mut self, lim: &SolveLimits) -> LpStatus {
        // 試作 `ENOMOTO_MIP_DLSTRICT` の `e` ([`crate::mip::dlstrict`]): 期限を過ぎていれば、基底の分解などの用意をせずに打ち切る
        // (neos-873061 の裏のカット・neos-3402454-bohle の強分枝の子で、期限の後に反復の前の用意が 0.5〜1 秒回っていた)
        // 成分分解の成分の求解の中では、外側の求解の期限で見る ([`crate::mip::compsplit::dl_override`])
        if crate::mip::dlstrict('e') && crate::mip::compsplit::dl_override(lim.deadline).is_some_and(|d| std::time::Instant::now() >= d) {
            return LpStatus::TimeLimit;
        }
        let cold = !matches!(&self.basis, Some(b) if b.len() == self.rows.len());
        if cold && crate::cancel::current().is_none() {
            let k = COLD_RACE_THREADS.with(|c| c.get());
            // `ENOMOTO_MIP_RACE_SCALED_FRESH=s` ([`race_same_1t`]): 同時実行をせず、1 スレッドと同じ順 (大きければ G5SEQ、小さければ二段解法だけ) で解く
            let same1 = k >= 2 && race_same_1t();
            if same1 {
                let _ = BOTH_REQ.with(|c| c.take());
            }
            if k >= 2 && !same1 {
                if let Some(cfg) = BOTH_REQ.with(|c| c.take()) {
                    return self.solve_race_both(lim, k, cfg);
                }
                return self.solve_race(lim, k);
            }
            if same1 || SEQ_IPM.with(|c| c.get()) {
                let nnz: usize = self.rows.iter().map(|r| r.len()).sum();
                let size = self.std.n_total + nnz + self.lost.0 + self.lost.1;
                // 診断 `ENOMOTO_MIP_DYNCOUNT` ([`crate::mip::dyncount_lp`])
                dcl::add(dcl::SEQ, 1);
                dcl::add(dcl::SEQ + 1 + [25_000, 50_000, 100_000].iter().filter(|&&b| size >= b).count(), 1);
                if size as f64 >= tunable!("ENOMOTO_T_MIP_G5SEQ_SIZE", crate::noconst::or(crate::noconst::Nc::G5Size, 0.0, 50000.0), f64) {
                    let (it0, t0) = (self.iters, dcl::now());
                    let st = self.solve_seq_ipm(lim);
                    if dcl::on() {
                        let l = (tunable!("ENOMOTO_T_MIP_G5SEQ_C", 0.5, f64) * (self.rows.len() + self.n + self.lost.0) as f64).max(100.0) as u64;
                        let its = self.iters - it0;
                        dcl::add_us(dcl::SEQ + 8, t0);
                        dcl::add(dcl::SEQ + 5, (its >= l) as u64);
                        dcl::add(dcl::SEQ + 6, (2 * its >= l && its < l) as u64);
                    }
                    return st;
                }
            }
        }
        self.solve_once(lim)
    }

    /// 試作 `ENOMOTO_MIP_ROOTPAR_PH` の `j` (研磨の LP の重い場合、analysis/rootpar_ph_20261126): 基底のない求解の既存の入口を、
    /// 大きさの判定 (`G5SEQ_SIZE`) によらず使う。このスレッドの [`set_cold_race_threads`] が 2 以上なら同時実行 ([`Self::solve_race`])、
    /// そうでなければ二段解法 (反復の上限つき) → 内点法 + クロスオーバー ([`Self::solve_seq_ipm`])
    pub(crate) fn solve_cold_entry(&mut self, lim: &SolveLimits) -> LpStatus {
        self.basis = None;
        let k = COLD_RACE_THREADS.with(|c| c.get());
        if k >= 2 && crate::cancel::current().is_none() {
            return self.solve_race(lim, k);
        }
        self.solve_seq_ipm(lim)
    }

    /// `ENOMOTO_MIP_G5SEQ` (既定、1 スレッドの基底のない大きい求解): 二段解法を反復の上限
    /// L = `ENOMOTO_T_MIP_G5SEQ_C` (既定 0.5) x (行 + 列) で解き、L 以内に結論が出なければ同じスレッドで内点法 + クロスオーバーを解いて
    /// その頂点を採る (TIMEDEP の `r` を 1 スレッドで順に回す形)。頂点が得られなければ二段解法を続ける。
    fn solve_seq_ipm(&mut self, lim: &SolveLimits) -> LpStatus {
        self.solve_seq_ipm_ext(lim, false)
    }

    /// [`Self::solve_seq_ipm`] の本体。`guarded` (試作 `ENOMOTO_MIP_MEMGUARD_PRE` の `q`、根の LP の同時実行の写しを持てなかった 4 スレッドなど
    /// から落ちてきた) なら、内点法の見積りの勘定 ([`crate::memguard::acquire`]) の代わりに、内点法に入る前と各段の前に実測の確かめ
    /// ([`crate::memguard::room_for`] など、[`crate::memguard::factor_check_scope`] の中) を通し、越えるなら二段解法を続ける
    fn solve_seq_ipm_ext(&mut self, lim: &SolveLimits, guarded: bool) -> LpStatus {
        // `q` の道は `ENOMOTO_MIP_MEMGUARD_LOG` でも G5SEQ の行を出す (道筋は変えない)
        let debug = env_str!("ENOMOTO_DEBUG_RACE").is_some() || (guarded && env_str!("ENOMOTO_MIP_MEMGUARD_LOG").is_some());
        if guarded && debug {
            eprintln!("MEMGUARD: race copy not held; sequential fallback (G5SEQ order, rows {}, columns {})", self.rows.len(), self.n);
        }
        let l = (tunable!("ENOMOTO_T_MIP_G5SEQ_C", 0.5, f64) * (self.rows.len() + self.n + self.lost.0) as f64).max(100.0) as u64;
        // 診断の値 `f` (fuzz 用、`ENOMOTO_MIP_G5SEQ_LEAD`): 上限を 1 反復にして、小さな問題でも番の受け渡しを必ず通す
        let l = if env_str!("ENOMOTO_MIP_G5SEQ_LEAD") == Some("f") { 1 } else { l };
        let it_dc = self.total_iterations();
        let cap = SolveLimits { iteration_limit: lim.iteration_limit.min(l), ..*lim };
        let t0 = std::time::Instant::now();
        let nnz: usize = self.rows.iter().map(|r| r.len()).sum();
        // `q`: 尺度つきの写し (LP の写し 1 つ) を作る前にも実測の確かめをする
        let scale_room = !guarded || crate::memguard::factor_check_scope(|| crate::memguard::room_for("scaled copy", crate::memguard::est_lp(self.rows.len(), self.n, nnz)));
        // `t`: 係数の幅が広く尺度の比べを使わない LP (`tw`) でも、二段解法 1 本と内点法を交互に進める
        if g5seq_cont_t() && !guarded && self.tw.is_some() && cap.iteration_limit < lim.iteration_limit {
            return self.seq_scale_cont(lim, l, debug, t0);
        }
        let st = if g5seq_scale_on() && self.tw.is_none() && cap.iteration_limit < lim.iteration_limit && scale_room {
            if !guarded && (g5seq_cont_q() || (g5seq_cont_on() && env_str!("ENOMOTO_MIP_G5SEQ_SCALE_CAP").is_some_and(|v| v != "0" && v != "off"))) {
                return self.seq_scale_cont(lim, l, debug, t0);
            }
            match self.seq_scale_race(lim, l, debug, t0) {
                Ok(st) => return st,
                Err(st) => st,
            }
        } else if g5seq_keep_on() {
            // `ENOMOTO_MIP_G5SEQ_KEEP`: 上限で止めた基底を残させる (求解の入口で消費されなかったときも次へ持ち越さない)
            FORCE_RESUME_ONCE.with(|c| c.set(true));
            let st = self.solve_once(&cap);
            FORCE_RESUME_ONCE.with(|c| c.set(false));
            st
        } else {
            self.solve_once(&cap)
        };
        let conclusive = matches!(st, LpStatus::Optimal | LpStatus::Infeasible | LpStatus::Unbounded | LpStatus::ObjectiveBound | LpStatus::TimeLimit);
        if cap.iteration_limit < lim.iteration_limit {
            crate::mip::dyncount_pre::cap(crate::mip::dyncount_pre::K::G5SEQ_C, if conclusive { (self.total_iterations() - it_dc) as f64 } else { l as f64 }, l as f64);
        }
        if conclusive || cap.iteration_limit >= lim.iteration_limit {
            if debug {
                eprintln!("MIP G5SEQ: simplex concluded within the cap {l} ({st:?}, {:.3}s)", t0.elapsed().as_secs_f64());
            }
            return st;
        }
        // `ENOMOTO_MIP_MEMGUARD` ([`crate::memguard`]): 内点法の KKT 系を持てなければ、二段解法を続ける。`q` では勘定の代わりに、
        // 待つのをやめた並べ替えが回っていないことと、今の使用量 + KKT 系の見積り ([`crate::memguard::est_ipm`]) が上限以下であることを確かめる
        let _mg_tok = if guarded {
            let room = !crate::memguard::ordering_busy() && crate::memguard::factor_check_scope(|| crate::memguard::room_for("IPM entry", crate::memguard::est_ipm(self.rows.len(), self.n, nnz)));
            if !room {
                return self.solve_once(lim);
            }
            None
        } else {
            let Some(t) = crate::memguard::acquire(crate::memguard::Kind::Ipm, crate::memguard::est_ipm(self.rows.len(), self.n, nnz)) else {
                return self.solve_once(lim);
            };
            Some(t)
        };
        let t1 = std::time::Instant::now();
        let sc = self.ipm_scale();
        let pool = rayon::ThreadPoolBuilder::new().num_threads(1).thread_name(|i| format!("enomoto-mip-seqipm-{i}")).build();
        let ih = crate::cancel::inherit();
        let run = || {
            sid::request_duals(true);
            // 共有の下界 (誰も書かない) を付けて、同時実行のときと同じく押し出しの時間の上限をかけない (止める役目は LP の期限が持つ)
            let bound = crate::cancel::SharedBound::new(self.std.n_total, self.std.n_rows);
            let r = crate::cancel::with_deadline(lim.deadline, || {
                crate::cancel::with_bound(Some(bound), || {
                    ih.clone().run(|| if guarded { crate::memguard::factor_check_scope(|| ipm_crossover_run(&self.std, sc.as_deref())) } else { ipm_crossover_run(&self.std, sc.as_deref()) })
                })
            });
            let duals = sid::take_duals();
            // `ENOMOTO_T_DUAL_TOL_NOISE` (既定 16): クロスオーバーの仕上げが緩めた許容で受け入れた分の差 (このスレッドの記録) を持ち帰る
            let xg = sid::take_polish_gap();
            sid::request_duals(false);
            if debug {
                eprintln!("MIP G5SEQ: ipm_crossover status {:?}", r.as_ref().map(|r| r.status.clone()));
            }
            r.filter(|r| r.status == Status::Optimal).and_then(|r| r.x).map(|x| (x, duals, xg))
        };
        let got = match &pool {
            Ok(p) => p.install(run),
            Err(_) => run(),
        };
        if debug {
            eprintln!("MIP G5SEQ: simplex hit the cap {l} at {:.3}s ({st:?}); ipm_crossover {} after {:.3}s", t1.duration_since(t0).as_secs_f64(), if got.is_some() { "found a vertex" } else { "failed" }, t1.elapsed().as_secs_f64());
        }
        let Some((x, duals, xg)) = got else {
            if lim.deadline.is_some_and(|d| std::time::Instant::now() >= d) {
                return LpStatus::TimeLimit;
            }
            return self.solve_once(lim);
        };
        user_log!("Root LP: the two-phase method hit the iteration cap {l}; took the interior-point method + crossover vertex ({:.2}s, G5SEQ)", t0.elapsed().as_secs_f64());
        // `ENOMOTO_MIP_G5SEQ_KEEP` で残した非基底の置き場所は、内点法の頂点の基底には合わないので捨てる
        self.resume_nb = None;
        let st = self.adopt_ipm_vertex(&x, duals, lim, debug, t0);
        if st == LpStatus::Optimal {
            self.polish_gap = self.polish_gap.max(xg);
        }
        st
    }

    /// 二段解法で 1 回解く。
    fn solve_once(&mut self, lim: &SolveLimits) -> LpStatus {
        if self.iters == 0 && env_str!("ENOMOTO_MIP_XPROF").is_some() {
            sid::xprof_enable(true);
        }
        let t0 = std::time::Instant::now();
        // 試作 `ENOMOTO_MIP_TICKS` の `h`: 重い求解の判定 (`LPSCALE` の `h`) を、この求解の手間 (1e9 手間 ≒ 1 秒) で決める
        let tk0 = (self.tw_lazy && crate::mip::ticks_on('h')).then(crate::ticks::total);
        let it0 = self.iters;
        let pol0 = sid::ext_polish_iterations();
        let scale_once = std::mem::take(&mut self.scale_once);
        // 調べ用 (`ENOMOTO_SIMPLEX_SCALE_LOG`): 根の LP・最初の LP の大きさと係数の幅、条件に当たったか (analysis/rootlp_scale_20261106.md)
        if scale_once && env_str!("ENOMOTO_SIMPLEX_SCALE_LOG").is_some() {
            let warm = matches!(&self.basis, Some(b) if b.len() == self.rows.len());
            eprintln!("ROOTLP_SCALE: rows {} cols {} range {:.3e} warm {warm} applies {}", self.rows.len(), self.n, coef_range(&self.rows), self.scale_once_applies());
        }
        if dcl::on() && self.tw.is_none() && (scale_once || !matches!(&self.basis, Some(b) if b.len() == self.rows.len())) {
            let m = self.rows.len();
            dcl::add(dcl::SCL, 1);
            dcl::add(dcl::SCL + 1, (5_000..10_000).contains(&m) as u64);
            dcl::add(dcl::SCL + 2, (10_000..20_000).contains(&m) as u64);
            dcl::add(dcl::SCL + 3, (m >= 20_000) as u64);
        }
        let st = if self.tw.is_some() {
            self.solve_tw(lim)
        } else if (scale_once && self.scale_once_applies())
            || (scale_cold_on()
                && !matches!(&self.basis, Some(b) if b.len() == self.rows.len())
                && self.rows.len() >= tunable!("ENOMOTO_T_SIMPLEX_SCALE_MIN_M", crate::noconst::or(crate::noconst::Nc::Scale, 0, 10000usize), usize)
                && self.cold_scale_wanted())
        {
            dcl::add(dcl::SCL + 4, 1);
            self.solve_scaled(lim)
        } else {
            self.solve_inner(lim)
        };
        // 試作 `ENOMOTO_MIP_LPSCALE=h`: 尺度なしの求解が重かった (または数値の破綻) なら、この LP に双子を作って以後は双子で解き、
        // 以後に作る LP も双子を持つ印を立てる。破綻ならすぐ双子で解き直す
        let mut st = st;
        if self.tw_lazy && self.tw.is_none() {
            let secs = match tk0 {
                Some(k0) => (crate::ticks::total() - k0) * 1e-9,
                None => t0.elapsed().as_secs_f64(),
            };
            // 止める合図で戻った求解 (同時実行で相手が先に解いた、など) も `Error` で返るが、数値の破綻ではないので数えない。前はこれを破綻と読み、
            // Local-MIP の整数を固定した LP が根の前に印を立てて、以後の LP が全部双子で解かれていた (timok 4T。analysis/contlperr_20261227)。
            // `ENOMOTO_MIP_LPSCALE_CANCEL=1` で前の形
            let failed = st == LpStatus::Error && (!LAST_CANCELLED.with(|c| c.get()) || env_str!("ENOMOTO_MIP_LPSCALE_CANCEL").is_some_and(|v| v == "1"));
            if failed || secs >= tunable!("ENOMOTO_T_MIP_LPSCALE_HEAVY_SECS", 1.0f64, f64) {
                self.tw_lazy = false;
                self.attach_tw();
                if self.tw.is_some() {
                    LPSCALE_ARMED.store(true, std::sync::atomic::Ordering::Relaxed);
                    lpscale_add(14, 1);
                    if env_str!("ENOMOTO_MIP_LPSCALE_LOG").is_some() {
                        eprintln!("LPSCALE: heavy unscaled solve ({st:?}, {} iters, {secs:.2}s, {} rows); switching to the scaled twin", self.iters - it0, self.rows.len());
                    }
                    if failed {
                        st = self.solve_tw(lim);
                    }
                }
            }
        }
        if super::nb_diag::on() {
            super::nb_diag::record(self.nb_diag.take().map(|p| *p), self.iters - it0, t0.elapsed().as_secs_f64());
        }
        if env_str!("ENOMOTO_MIP_DEBUG_LP").is_some() {
            eprintln!("TSLP solve st={st:?} iters={} polish={} us={} warm={} dse_cache={} lu_cache={}", self.iters - it0, sid::ext_polish_iterations() - pol0, t0.elapsed().as_micros(), self.basis.is_some(), self.dse_cache.is_some(), self.lu_cache.is_some());
        }
        self.status = Some(st);
        st
    }

    /// 試作 `ENOMOTO_MIP_LPSCALE` の求解 (analysis/mip_lp_scale_20261106.md 1.2 節): 双子 (尺度をかけた LP) で解き、元の尺度で確かめる。
    /// 最適なら双子の基底と解から本体を warm start で解き直す (仕上げ)。打ち切り・実行不能は双子の双対・射線を元の尺度に戻して本体の
    /// 標準形で確かめて採り、確かめられなければ本体で (双子に渡す前の基底から) 解き直す。非有界・数値の破綻も本体で解き直す。
    /// 時間・反復の上限はそのまま返す (本体は変えない)
    fn solve_tw(&mut self, lim: &SolveLimits) -> LpStatus {
        let t0 = std::time::Instant::now();
        if !self.tw_sync {
            self.tw_pull();
        }
        lpscale_add(0, 1);
        let t = self.tw.as_mut().unwrap();
        let it0 = t.iters;
        // 始めの基底 (`ENOMOTO_MIP_ROOTLP_CRASH`) は列の番号なので、双子にもそのまま渡す
        if let Some(b) = &self.start_basis {
            t.start_basis = Some(b.clone());
            t.start_after = self.start_after;
        }
        let st_t = t.solve_inner(lim);
        t.start_basis = None;
        let it_t = t.iters - it0;
        t.status = Some(st_t);
        self.iters += it_t;
        lpscale_add(1, it_t);
        lpscale_add(10, t0.elapsed().as_micros() as u64);
        let debug = env_str!("ENOMOTO_MIP_LPSCALE_LOG").is_some_and(|v| v == "2");
        let n = self.n;
        let m = self.rows.len();
        // 双子で解いた後は、双子の基底・解を次の求解の出発点にする (本体で解き直したら `solve_inner0` が偽にする)
        let fall_back = |me: &mut Self, why: &str| -> LpStatus {
            lpscale_add(6, 1);
            if debug {
                eprintln!("LPSCALE: twin {st_t:?} ({it_t} iters): {why}; re-solving the unscaled LP");
            }
            let left = lim.iteration_limit.saturating_sub(it_t);
            me.solve_inner(&SolveLimits { iteration_limit: left, ..*lim })
        };
        match st_t {
            LpStatus::Optimal => {
                let t = self.tw.as_ref().unwrap();
                let Some(b) = t.basis.clone().filter(|b| b.len() == m) else {
                    return fall_back(self, "no basis");
                };
                let xo: Vec<f64> = (0..n).map(|j| t.x[j] * self.tw_cs[j]).collect();
                let yo: Vec<f64> = if t.y.len() == m { (0..m).map(|i| t.y[i] * self.tw_rs[i]).collect() } else { Vec::new() };
                // 元の尺度で主・双対の実行可能性を確かめ、満たせば本体の仕上げ (LU の分解) を省く
                // (`ENOMOTO_MIP_LPSCALE_POLISH=1` ならいつも仕上げる)
                let tc = std::time::Instant::now();
                let ok = env_str!("ENOMOTO_MIP_LPSCALE_POLISH").is_none_or(|v| v == "0") && yo.len() == m && self.tw_check(&xo, &yo, &b);
                lpscale_add(13, tc.elapsed().as_micros() as u64);
                if ok {
                    lpscale_add(11, 1);
                    self.x = xo;
                    self.y = yo;
                    self.basis = Some(b);
                    self.lu = None;
                    self.lu_cache = None;
                    self.dse_cache = None;
                    self.ray = None;
                    self.intercept = None;
                    self.clear_memo();
                    self.tw_sync = true;
                    return LpStatus::Optimal;
                }
                lpscale_add(12, 1);
                self.x = xo;
                self.basis = Some(b);
                self.lu = None;
                self.lu_cache = None;
                self.dse_cache = None;
                self.status = None;
                self.clear_memo();
                let t1 = std::time::Instant::now();
                let it1 = self.iters;
                // 仕上げの反復の上限: 残り (双子が使い切っていても仕上げは少しは回す)
                let left = lim.iteration_limit.saturating_sub(it_t).max(50);
                let lazy = super::DseLazyScope::new();
                let st = self.solve_inner(&SolveLimits { iteration_limit: left, ..*lim });
                drop(lazy);
                let it_p = self.iters - it1;
                lpscale_add(2, it_p);
                // 反復の数は最適の確かめの 1 回を含む (ピボットなしでも 1)
                if it_p > 1 {
                    lpscale_add(3, 1);
                }
                lpscale_add(9, t1.elapsed().as_micros() as u64);
                if debug {
                    eprintln!("LPSCALE: twin Optimal {it_t} iters {:.3}s; unscaled polish {st:?} {it_p} iters {:.3}s", t1.duration_since(t0).as_secs_f64(), t1.elapsed().as_secs_f64());
                }
                self.tw_sync = true;
                st
            }
            LpStatus::ObjectiveBound => {
                let t = self.tw.as_ref().unwrap();
                if t.y.len() != m {
                    return fall_back(self, "no duals");
                }
                let y: Vec<f64> = (0..m).map(|i| t.y[i] * self.tw_rs[i]).collect();
                let const_obj: f64 = (0..n).map(|j| self.cost[j] * self.shift[j]).sum();
                let lb = self.std_lower_bound(&y) + const_obj;
                if !(lb + 1e-12 * (1.0 + lim.cutoff.abs()) >= lim.cutoff) {
                    return fall_back(self, &format!("bound {lb:e} below the cutoff {:e} in the original scale", lim.cutoff));
                }
                lpscale_add(4, 1);
                self.y = y;
                self.ray = None;
                self.intercept = None;
                self.clear_state_memo();
                self.tw_sync = true;
                LpStatus::ObjectiveBound
            }
            LpStatus::Infeasible => {
                let t = self.tw.as_ref().unwrap();
                let Some(ray) = t.ray.as_ref().filter(|r| r.len() == m) else {
                    return fall_back(self, "no ray");
                };
                // 元の行の向きの射線 (双子の行は r 倍)
                let ray_o: Vec<f64> = (0..m).map(|i| ray[i] * self.tw_rs[i]).collect();
                let ystd: Vec<f64> = (0..m).map(|i| ray_o[i] * self.sigma[i]).collect();
                if !self.std_farkas_ok(&ystd) {
                    return fall_back(self, "the ray does not prove infeasibility in the original scale");
                }
                lpscale_add(5, 1);
                self.ray = Some(ray_o);
                self.intercept = None;
                self.clear_state_memo();
                self.tw_sync = true;
                LpStatus::Infeasible
            }
            LpStatus::TimeLimit | LpStatus::IterationLimit => {
                lpscale_add(7, 1);
                self.tw_sync = true;
                st_t
            }
            _ => fall_back(self, "not conclusive"),
        }
    }

    /// 双子の最適な基底解を元の尺度に戻した `x` (構造列)・`y` (標準形の行の双対)・基底 `b` が、本体の標準形で最適と言えるか:
    /// 非基底の列が境界にあり (`1e-9 (1 + |境界|)`)、被約費用の符号が置き場所と合い (`1e-7 (1 + |c|)`、[`Self::adopt_basic_solution`] と同じ)、
    /// 基底の列とスラックが境界の内側にある (`1e-9 (1 + max(|境界|, 行の項の大きさ))`)
    fn tw_check(&self, x: &[f64], y: &[f64], b: &[usize]) -> bool {
        let n = self.n;
        let m = self.rows.len();
        let nt = n + m;
        let mut basic = vec![false; nt];
        for &v in b {
            if v >= nt || std::mem::replace(&mut basic[v], true) {
                return false;
            }
        }
        let dbg = env_str!("ENOMOTO_MIP_LPSCALE_LOG").is_some_and(|v| v == "3");
        for v in 0..nt {
            let (z, mag) = if v < n {
                (x[v] - self.shift[v], 0.0)
            } else {
                let i = v - n;
                let mut act = 0.0;
                let mut mag = 0.0f64;
                for &(j, a) in &self.rows[i] {
                    act += a * x[j];
                    mag += (a * x[j]).abs();
                }
                let sl = if self.sigma[i] > 0.0 { self.row_up[i] - act } else { act - self.row_lo[i] };
                (sl, mag)
            };
            let (l, u) = (self.std.lb[v], self.std.ub[v]);
            let tl = 1e-9 * (1.0 + l.abs().max(mag));
            let tu = 1e-9 * (1.0 + u.abs().max(mag));
            if basic[v] {
                if (l.is_finite() && z < l - tl) || (u.is_finite() && z > u + tu) || !z.is_finite() {
                    if dbg {
                        eprintln!("LPSCALE check: basic {v} (n={n}) infeasible: z={z:e} l={l:e} u={u:e}");
                    }
                    return false;
                }
                continue;
            }
            let at_l = l.is_finite() && (z - l).abs() <= tl;
            let at_u = u.is_finite() && (z - u).abs() <= tu;
            let free = !l.is_finite() && !u.is_finite() && z.abs() <= 1e-9;
            if !(at_l || at_u || free) {
                if dbg {
                    eprintln!("LPSCALE check: nonbasic {v} (n={n}) off its bounds: z={z:e} l={l:e} u={u:e}");
                }
                return false;
            }
            if at_l && at_u {
                continue;
            }
            let d = self.std.c[v] - self.std.cols.col(v).iter().map(|&(i, a)| a * y[i]).sum::<f64>();
            let sc = 1e-7 * (1.0 + self.std.c[v].abs());
            let ok = if at_l { d >= -sc } else if at_u { d <= sc } else { d.abs() <= sc };
            if !ok {
                if dbg {
                    eprintln!("LPSCALE check: nonbasic {v} (n={n}) dual infeasible: d={d:e} at_l={at_l} at_u={at_u}");
                }
                return false;
            }
        }
        true
    }

    /// 本体の標準形での下界 `L(y) = b·y + Σ_j min_{lb_j <= x_j <= ub_j} (c - A^T y)_j x_j` (標準形の空間、定数なし。
    /// `slope_intercept_dual::lower_bound_from_basis` と同じ式・同じ小さい値の扱い)
    fn std_lower_bound(&self, y: &[f64]) -> f64 {
        let std = &self.std;
        let ymax = y.iter().fold(0.0f64, |a, v| a.max(v.abs()));
        let tiny = sid::lb_tiny(ymax);
        let mut lb: f64 = std.b.iter().zip(y).map(|(b, y)| b * y).sum();
        for j in 0..std.n_total {
            let mut d = std.c[j];
            for &(i, a) in std.cols.col(j) {
                d -= a * y[i];
            }
            if d > 0.0 {
                if std.lb[j].is_finite() {
                    lb += d * std.lb[j];
                } else if d > tiny {
                    return f64::NEG_INFINITY;
                }
            } else if d < 0.0 {
                if std.ub[j].is_finite() {
                    lb += d * std.ub[j];
                } else if -d > tiny {
                    return f64::NEG_INFINITY;
                }
            }
        }
        lb
    }

    /// [`rootlp_safebd_on`]: [`Self::std_lower_bound`] を浮動小数点の丸めの分だけ安全側 (小さい側) に寄せたもの。各列の被約費用
    /// `d_j = c_j - Σ a_ij y_i` の誤差を `(k_j + 2) ε (|c_j| + Σ |a_ij y_i|)` (k_j は列の非零の数) で抑え、有限の境界では
    /// `min_{d ∈ [d_j - e_j, d_j + e_j]} d x_j` を採る。和の誤差は項の絶対値の和 × (項の数 + 1) ε で抑えて引く。
    /// 無限の境界の向きの被約費用は [`Self::std_lower_bound`] と同じ (`1e-9 (1 + max |y|)` 以下なら 0) で、越えれば -inf
    fn std_lower_bound_safe(&self, y: &[f64]) -> f64 {
        lower_bound_safe_at(&self.std, y)
    }

    /// 行の右辺に乗る丸めで、双対値 `y` の下界が動きうる幅 `4ε Σ |y_i b_i|` (`crate::mip::solver` の `lp_bound_rounded` と同じ見積り)
    fn rhs_round(&self, y: &[f64]) -> f64 {
        let s: f64 = (0..self.rows.len().min(y.len()))
            .map(|i| (y[i] * if y[i] > 0.0 { self.row_lo[i] } else { self.row_up[i] }).abs())
            .filter(|t| t.is_finite())
            .sum();
        4.0 * f64::EPSILON * s
    }

    /// 本体の標準形 `A x = b, lb <= x <= ub` で、行の乗数 `y` が実行不能を示すか (Farkas: `y·b` が箱の上の `(A^T y)·x` の範囲の外)。
    /// 無限の境界の向きの `A^T y` の成分は `1e-9 (1 + max |y|)` 以下なら 0 とみなす ([`Self::std_lower_bound`] と同じ)
    fn std_farkas_ok(&self, y: &[f64]) -> bool {
        let std = &self.std;
        let ymax = y.iter().fold(0.0f64, |a, v| a.max(v.abs()));
        if !(ymax > 0.0) || !ymax.is_finite() {
            return false;
        }
        let tiny = sid::lb_tiny(ymax);
        let yb: f64 = std.b.iter().zip(y).map(|(b, y)| b * y).sum();
        let (mut zlo, mut zhi, mut mag) = (0.0f64, 0.0f64, yb.abs());
        let (mut lo_inf, mut hi_inf) = (false, false);
        for j in 0..std.n_total {
            let mut z = 0.0;
            for &(i, a) in std.cols.col(j) {
                z += a * y[i];
            }
            if z == 0.0 {
                continue;
            }
            let (l, u) = (std.lb[j], std.ub[j]);
            // z x の最小と最大
            let (vmin, vmax) = if z > 0.0 { (z * l, z * u) } else { (z * u, z * l) };
            let small = z.abs() <= tiny;
            if vmin.is_finite() {
                zlo += vmin;
                mag += vmin.abs();
            } else if !small {
                lo_inf = true;
            }
            if vmax.is_finite() {
                zhi += vmax;
                mag += vmax.abs();
            } else if !small {
                hi_inf = true;
            }
        }
        // 右辺の丸めの分 ([`StdForm::b_tol`])
        let rhs_err: f64 = std.b_tol.iter().zip(y).map(|(e, y)| e * y.abs()).sum();
        let tol = (1e-9 * (1.0 + mag)).max(rhs_err);
        if env_str!("ENOMOTO_MIP_DEBUG_LPINF").is_some() {
            eprintln!("LPINF farkas: yb {yb:.10e} zlo {zlo:.10e} zhi {zhi:.10e} lo_inf {lo_inf} hi_inf {hi_inf} tol {tol:.3e} ymax {ymax:.3e} mag {mag:.3e}");
        }
        (!hi_inf && yb > zhi + tol) || (!lo_inf && yb < zlo - tol)
    }

    /// 行の尺度 `rs`・列の尺度 `cs` ([`scale_factors`]) をかけた写し: 係数 `a_ij rs_i cs_j`、行の範囲 `× rs_i`、列の範囲 `/ cs_j`、
    /// 費用 `× cs_j`。[`Self::attach_tw`]・[`Self::ipm_scale`]・[`Self::solve_scaled`] の共通部分 (analysis/unify_20261126 の 1 節の 11)
    fn scaled_copy(&self, rs: &[f64], cs: &[f64]) -> TwoStageLp {
        // 出発の基底は列の番号なので尺度によらない
        let mut t = TwoStageLp { start_basis: self.start_basis.clone(), start_after: self.start_after, ..scaled_copy_of(&self.lo, &self.up, &self.cost, &self.rows, &self.row_lo, &self.row_up, rs, cs, self.share.as_deref()) };
        t.std.tags = self.std.tags.clone();
        t.obj_off = self.obj_off;
        t
    }

    /// 試作 `ENOMOTO_XO_MIP_SCALE` の写し ([`IpmScale`])。環境変数がなければ `None`。
    fn ipm_scale(&self) -> Option<Arc<IpmScale>> {
        if !env_str!("ENOMOTO_XO_MIP_SCALE").is_some_and(|v| v != "0") {
            return None;
        }
        // 係数の幅 (最大 / 最小の絶対値) が `ENOMOTO_T_XO_MIP_SCALE_MIN_RANGE` (既定 1e5) 未満なら使わない (opm2-z10-s4 (幅 4.1e3) は
        // 尺度をそろえた写しで基底の選択が 600 秒戻らなかった。momentum1 は幅 7.9e9、satellites2-40 は 6.6e5)
        let (amin, amax) = coef_minmax(&self.rows);
        if !(amax / amin >= tunable!("ENOMOTO_T_XO_MIP_SCALE_MIN_RANGE", 1e5f64, f64)) {
            return None;
        }
        let (rs, cs) = scale_factors(self.n, &self.rows);
        let sc = self.scaled_copy(&rs, &cs);
        let no_hint = amax / amin >= tunable!("ENOMOTO_T_XO_MIP_SCALE_NOHINT_RANGE", 1e8f64, f64);
        Some(Arc::new(IpmScale { std: sc.std, no_hint, rs, cs, sc_shift: sc.shift, shift: self.shift.clone() }))
    }

    /// `ENOMOTO_MIP_ROOTLP_SCALE` (既定で使う) (analysis/momentum1_rootlp_20261106.md): 次の求解 1 回 (MIP の根の LP・前処理の LP による固定の
    /// 最初の LP) だけ、基底の有無によらず尺度を調整した写しで解く ([`Self::solve_scaled`])。行の数が `ENOMOTO_T_MIP_ROOTLP_SCALE_MIN_M`
    /// (既定 10000) 未満、または尺度をかけても均衡が改善しない ([`scale_improvement`] < 1) なら何もしない
    pub fn request_scale_once(&mut self) {
        self.scale_once = true;
    }

    /// 冷えた始動の尺度付け (`ENOMOTO_SIMPLEX_SCALE`) をかけるか (行の数の条件の後):
    /// HiGHS と同じく均衡の改善の係数 >= 1 で決める
    fn cold_scale_wanted(&self) -> bool {
        let (rs, cs) = scale_factors(self.n, &self.rows);
        scale_improvement(self.n, &self.rows, &rs, &cs) >= 1.0
    }

    fn scale_once_applies(&self) -> bool {
        // 診断 `ENOMOTO_MIP_ROOTLP_SCALE_COUNT` (analysis/nslp_20261201 の 13 節、P で当たる問題を数える): 最初の判断で行の数・係数の幅・
        // 改善の係数を 1 行出してプロセスを終える
        if env_str!("ENOMOTO_MIP_ROOTLP_SCALE_COUNT").is_some() {
            let (rs, cs) = scale_factors(self.n, &self.rows);
            // 修正 Ruiz の 3 つの打ち切り方ごとに: 1 でない倍率の行・列の割合、倍率の最大 (log2 の絶対値)、採った回数、ばらつき・係数の幅の前後
            let mut ruiz = String::new();
            for (name, stop) in [("r", RuizStop::Stable), ("ri", RuizStop::Improve2), ("r1", RuizStop::One)] {
                let ((rr, cc), passes) = ruiz_factors_ext(self.n, &self.rows, stop);
                let frac = |v: &[f64]| if v.is_empty() { 0.0 } else { v.iter().filter(|&&f| f != 1.0).count() as f64 / v.len() as f64 };
                let mx = |v: &[f64]| v.iter().map(|f| f.log2().abs()).fold(0.0f64, f64::max);
                let scaled: Vec<Vec<(usize, f64)>> = self.rows.iter().enumerate().map(|(i, r)| r.iter().map(|&(j, v)| (j, v * rr[i] * cc[j])).collect()).collect();
                ruiz.push_str(&format!(
                    ", \"{name}\": {{\"row_frac\": {:.6}, \"col_frac\": {:.6}, \"row_maxlog2\": {}, \"col_maxlog2\": {}, \"passes\": {passes}, \"spread0\": {:.6e}, \"spread1\": {:.6e}, \"range1\": {:.6e}}}",
                    frac(&rr),
                    frac(&cc),
                    mx(&rr),
                    mx(&cc),
                    equil_spread(self.n, &self.rows, &vec![1.0; self.rows.len()], &vec![1.0; self.n]),
                    equil_spread(self.n, &self.rows, &rr, &cc),
                    coef_range(&scaled)
                ));
            }
            eprintln!("ROOTLP_SCALE_COUNT {{\"rows\": {}, \"cols\": {}, \"range\": {:.6e}, \"improve\": {:.6}{ruiz}}}", self.rows.len(), self.n, coef_range(&self.rows), scale_improvement(self.n, &self.rows, &rs, &cs));
            std::process::exit(0);
        }
        let mode = scale_improve_mode();
        // 値 `r` は条件なしで一律に修正 Ruiz の尺度をかける ([`ruiz_factors`])
        if mode >= 3 {
            return true;
        }
        // 値 `2` は行の数の条件 (`ENOMOTO_T_MIP_ROOTLP_SCALE_MIN_M`) も外し、改善の係数だけで決める
        if mode != 2 && self.rows.len() < tunable!("ENOMOTO_T_MIP_ROOTLP_SCALE_MIN_M", crate::noconst::or(crate::noconst::Nc::Scale, 0, 10000usize), usize) {
            return false;
        }
        // `ENOMOTO_MIP_ROOTLP_SCALE_IMPROVE` (既定 1、2026-12-12 から。analysis/nslp_20261201 の 13 節・rootlp_iter_20261211 の 16 節): 係数の幅の閾値の代わりに、
        // 尺度 ([`scale_factors`]) をかけると均衡が改善するか ([`scale_improvement`] >= 1、HiGHS の `equilibrationScaleMatrix` と同じ判断) で決める
        let (rs, cs) = scale_factors(self.n, &self.rows);
        let f = scale_improvement(self.n, &self.rows, &rs, &cs);
        if env_str!("ENOMOTO_SIMPLEX_SCALE_LOG").is_some() {
            eprintln!("ROOTLP_SCALE improve: factor {f:.4} -> {}", if f >= 1.0 { "scale" } else { "no scale" });
        }
        f >= 1.0
    }

    /// 根の LP の安全網 ([`crate::mip`] の根の LP が `Error`・`IterationLimit` で終わったとき): 尺度を調整した写しを基底なしで解き、
    /// 最適ならその基底から元の LP を warm start で解き直す ([`Self::solve_scaled`])。係数の幅が `ENOMOTO_T_MIP_ROOTLP_RESCUE_MIN_RANGE`
    /// (既定 1e4) 未満なら `None` (試さない)
    pub fn solve_scaled_rescue(&mut self, lim: &SolveLimits) -> Option<LpStatus> {
        if coef_range(&self.rows) < tunable!("ENOMOTO_T_MIP_ROOTLP_RESCUE_MIN_RANGE", 1e4f64, f64) {
            return None;
        }
        self.basis = None;
        self.lu = None;
        self.lu_cache = None;
        self.dse_cache = None;
        self.resume_nb = None;
        self.basis_nb = None;
        self.status = None;
        self.clear_memo();
        let st = self.solve_scaled(lim);
        self.status = Some(st);
        Some(st)
    }

    /// [`Self::solve_scaled`] が使う行と列の尺度
    fn solve_scaled_factors(&self) -> (Vec<f64>, Vec<f64>) {
        match scale_improve_mode() {
            3 => ruiz_factors(self.n, &self.rows),
            4 => ruiz_factors_ext(self.n, &self.rows, RuizStop::Improve2).0,
            5 => ruiz_factors_ext(self.n, &self.rows, RuizStop::One).0,
            _ => scale_factors(self.n, &self.rows),
        }
    }

    /// 次の [`Self::solve_once`] が、元の係数のままの LP を解くか (尺度をかけない、または係数が全部 1)。基底のない求解だけで使う
    fn solve_once_unscaled(&self) -> bool {
        if self.tw.is_some() {
            return false;
        }
        let cold = scale_cold_on() && self.rows.len() >= tunable!("ENOMOTO_T_SIMPLEX_SCALE_MIN_M", crate::noconst::or(crate::noconst::Nc::Scale, 0, 10000usize), usize) && self.cold_scale_wanted();
        if !cold && !(self.scale_once && self.scale_once_applies()) {
            return true;
        }
        let (rs, cs) = self.solve_scaled_factors();
        rs.iter().chain(&cs).all(|&v| v == 1.0)
    }

    /// 根の LP の最後の手 (二段解法・尺度つき・内点法がすべて結論を出せなかったとき): 逸脱が丸め誤差の見積もり以下の行を実行可能と
    /// みなす双対単体法 ([`sid::RowNoise`]) で、基底なしで解く。最適なら、元の行の違反が 1e-6 × その行の最大の係数
    /// (1 列の 1e-6 のずれの分) + 1e-9 × 最大の項 (相対の分) 以下、列も同じ形で以下のときだけ採り、以後の解き直しも同じ扱いにする。双対実行可能な基底の
    /// 目的値なので、違反が残っても下界としては正しい。採れなければ `None`
    pub fn solve_noise_rescue(&mut self, lim: &SolveLimits) -> Option<LpStatus> {
        self.drop_basis();
        self.row_noise = true;
        let st = self.solve_inner(lim);
        self.status = Some(st);
        let ok = match st {
            LpStatus::Optimal => {
                let over = |v: f64, l: f64, u: f64, tol: f64| !v.is_finite() || (l - v).max(v - u) > tol;
                let bad_row = self.rows.iter().enumerate().any(|(i, r)| {
                    let (mut v, mut coef, mut term) = (0.0f64, 1.0f64, 0.0f64);
                    for &(j, a) in r {
                        let t = a * self.x[j];
                        v += t;
                        coef = coef.max(a.abs());
                        term = term.max(t.abs());
                    }
                    over(v, self.row_lo[i], self.row_up[i], 1e-6 * coef + 1e-9 * term)
                });
                !bad_row && (0..self.n).all(|j| !over(self.x[j], self.lo[j], self.up[j], 1e-6 + 1e-9 * self.x[j].abs()))
            }
            LpStatus::Infeasible | LpStatus::TimeLimit => true,
            _ => false,
        };
        if !ok {
            self.row_noise = false;
            self.status = Some(LpStatus::Error);
        }
        ok.then_some(st)
    }

    /// 試作 `ENOMOTO_SIMPLEX_SCALE` ([`scale_cold_on`]) の本体: 行と列の尺度を調整した写し ([`scale_factors`]) を基底なしで解き、
    /// 最適ならその基底 (尺度によらない) から元の LP を warm start で解き直す。写しが最適で終わらなければ、時間・反復の上限はそのまま返し、
    /// それ以外 (実行不能・非有界・数値の破綻など) は元の LP を基底なしで解き直す (証明・双対を元の尺度で得るため)。
    fn solve_scaled(&mut self, lim: &SolveLimits) -> LpStatus {
        let t0 = std::time::Instant::now();
        let (rs, cs) = self.solve_scaled_factors();
        let mut sc = self.scaled_copy(&rs, &cs);
        // 基底があれば (`ENOMOTO_MIP_ROOTLP_SCALE` の warm start) 写しに渡す。基底と非基底の置き場所は尺度によらない。
        // 解 `x` は写しの尺度に直す (`x' = x / c`)。DSE 重みは尺度による (元の LP の重みは写しでは使わない)
        let warm = matches!(&self.basis, Some(b) if b.len() == self.rows.len());
        if warm {
            sc.basis = self.basis.clone();
            for j in 0..self.n {
                sc.x[j] = self.x[j] / cs[j];
            }
            sc.resume_nb = self.resume_nb.clone();
            sc.basis_nb = self.basis_nb.take();
        }
        let st_s = sc.solve_inner(lim);
        let t_s = t0.elapsed().as_secs_f64();
        self.iters += sc.iters;
        let debug = env_str!("ENOMOTO_SIMPLEX_SCALE_LOG").is_some();
        let st = match (st_s, sc.basis.take()) {
            (LpStatus::Optimal, Some(b)) if b.len() == self.rows.len() => {
                for j in 0..self.n {
                    self.x[j] = sc.x[j] * cs[j];
                }
                self.basis = Some(b);
                self.lu_cache = None;
                self.dse_cache = None;
                self.resume_nb = None;
                self.clear_memo();
                let it1 = self.iters;
                let st = self.solve_inner(lim);
                if debug {
                    eprintln!("SIMPLEX_SCALE: scaled{} {st_s:?} {} iters {t_s:.3}s; unscaled warm {st:?} {} iters {:.3}s", if warm { " (from the basis)" } else { "" }, sc.iters, self.iters - it1, t0.elapsed().as_secs_f64() - t_s);
                }
                st
            }
            (LpStatus::TimeLimit | LpStatus::IterationLimit, _) => {
                if debug {
                    eprintln!("SIMPLEX_SCALE: scaled {st_s:?} {} iters {t_s:.3}s", sc.iters);
                }
                st_s
            }
            _ => {
                let it1 = self.iters;
                let st = self.solve_inner(lim);
                if debug {
                    eprintln!("SIMPLEX_SCALE: scaled {st_s:?} {} iters {t_s:.3}s; unscaled cold {st:?} {} iters {:.3}s", sc.iters, self.iters - it1, t0.elapsed().as_secs_f64() - t_s);
                }
                st
            }
        };
        st
    }

    /// 診断用 (`ENOMOTO_MIP_ROOTLP_SIMPLEX_DIAG`): 同時実行をせず二段解法だけで 1 回解く ([`Self::solve_once`])。
    pub fn solve_simplex_only(&mut self, lim: &SolveLimits) -> LpStatus {
        self.solve_once(lim)
    }

    pub fn solve_primal(&mut self, lim: &SolveLimits) -> LpStatus {
        self.solve(lim)
    }

    /// 基底のない LP の同時実行 (`threads` >= 2): 二段解法を 1 スレッドの専用プールで ([`Self::solve_once`])、内点法 +
    /// クロスオーバーを `threads - 1` スレッドの専用プールで同時に解き、先に結論を出した側の基底解を採る (LP の
    /// [`super::race`] と同じ配分。始める前にプールを分けるので、二段解法の並列区間 (LU・行列ベクトル積) と内点法の
    /// 分解がスレッドを取り合わない)。内点法側が採るのは最適な頂点が得られたときだけ。そのときは二段解法を打ち切り、クロスオーバーの仕上げ
    /// (二段解法の主ループ) が記録した最適基底と双対をそのまま使う ([`Self::adopt_basic_solution`])。仕上げの記録が
    /// 使えない (双対化した問題を解いた経路など) ときだけ、頂点で境界の内側にある列を基底にして warm start で解き直す。
    /// 二段解法が結論を出せずに終わった (`Error`・`IterationLimit`) ときは勝ちとせず、期限まで内点法側の結果を待つ。
    fn solve_race(&mut self, lim: &SolveLimits, threads: usize) -> LpStatus {
        self.solve_race_ext(lim, threads, false)
    }

    /// [`Self::solve_race`] の本体。`force_ipm` なら二段解法が先に最適で終わっても内点法 + クロスオーバーの頂点を待つ
    /// (`ENOMOTO_MIP_ROOT_LP_IPM` と同じ)
    fn solve_race_ext(&mut self, lim: &SolveLimits, threads: usize, force_ipm: bool) -> LpStatus {
        use std::sync::atomic::{AtomicBool, Ordering};
        use std::sync::{mpsc, Arc};
        if threads < 2 {
            return self.solve_once(lim);
        }
        // `ENOMOTO_MIP_MEMGUARD` ([`crate::memguard`]): 内点法側 (問題の写しと KKT 系) を持てなければ、二段解法だけで解く。持った分は内点法側の
        // スレッドの終わりに返す
        let nnz: usize = self.rows.iter().map(|r| r.len()).sum();
        // 試作 `ENOMOTO_MIP_MEMGUARD_PRE` の `y`: 待つのをやめた並べ替えがまだ回っていれば、内点法側を持たない
        // 試作 `ENOMOTO_MIP_MEMGUARD_PRE` の `q`: 持てなかったときは二段解法だけでなく、1 スレッドと同じ順 (二段解法 → 内点法 + クロスオーバー) に落とす
        if crate::memguard::race_blocked() {
            return if crate::memguard::seq_fallback() { self.solve_seq_ipm_ext(lim, true) } else { self.solve_once(lim) };
        }
        let Some(mg_tok) = crate::memguard::acquire(crate::memguard::Kind::Race, crate::memguard::race_bytes(self.rows.len(), self.n, nnz)) else {
            return if crate::memguard::seq_fallback() { self.solve_seq_ipm_ext(lim, true) } else { self.solve_once(lim) };
        };
        let build = |k: usize, name: &'static str| rayon::ThreadPoolBuilder::new().num_threads(k).thread_name(move |i| format!("enomoto-mip-{name}-{i}")).build();
        crate::memguard::trace(&format!("race start (rows {}, columns {}, nonzeros {nnz})", self.rows.len(), self.n));
        let Ok(pool_s) = build(1, "simplex") else {
            return self.solve_once(lim);
        };
        let debug = env_str!("ENOMOTO_DEBUG_RACE").is_some();
        // 試作 `ENOMOTO_MIP_TIMEDEP` の `r` (analysis/timedep_20261114.md): 勝ち手を時間でなく手間で決める。二段解法に反復の上限
        // L = `ENOMOTO_T_MIP_TIMEDEP_RACE_C` (既定 1) x (行 + 列) を付け、内点法側からは止めさせない。L 以内に結論を出せば二段解法、
        // 出せなければ内点法 + クロスオーバーの頂点を待って採る (頂点が得られなければ二段解法を続ける)。内点法は二段解法の書く
        // 共有の下界を読まない (止まる反復が二段解法の進みで変わるため)
        // 試作 `ENOMOTO_MIP_TICKS` の `r` (analysis/timedep_20261114.md の 12.5 節) も同じ形
        let td = !force_ipm && (env_str!("ENOMOTO_MIP_TIMEDEP").is_some_and(|v| v.contains('r')) || crate::mip::ticks_on('r'));
        let td_lim = if td {
            let l = (tunable!("ENOMOTO_T_MIP_TIMEDEP_RACE_C", 1.0, f64) * (self.rows.len() + self.n + self.lost.0) as f64).max(100.0) as u64;
            SolveLimits { iteration_limit: lim.iteration_limit.min(l), ..*lim }
        } else {
            *lim
        };
        let t0 = std::time::Instant::now();
        let cancel = Arc::new(AtomicBool::new(false));
        let bound = crate::cancel::SharedBound::new(self.std.n_total, self.std.n_rows);
        let (tx, rx) = mpsc::channel::<Option<RootWon>>();
        // `ENOMOTO_MIP_ROOTLP_SCALE_RACE` (2026-12-02 から既定、`=0`・`off` で使わない。analysis/scalerace_20261201): 一律に修正 Ruiz の尺度 ([`ruiz_factors`]) をかけた写しの
        // 双対単体法を 1 本加える。本数は内点法側から 1 本回す (内点法側が 1 本以上残るときだけ、つまり `threads` >= 3)
        let scale_race = !td && !force_ipm && threads >= 3 && self.tw.is_none() && env_def!("ENOMOTO_MIP_ROOTLP_SCALE_RACE", "1").is_some();
        let ipm_threads = if scale_race { threads - 2 } else { threads - 1 };
        // 診断の値 `f` (fuzz 用、尺度つきの写しの受け渡しを確かめる): 二段解法と内点法を走らせず、尺度つきの写しの結果だけを採る
        let scale_only = scale_race && env_str!("ENOMOTO_MIP_ROOTLP_SCALE_RACE") == Some("f");
        // 診断 `ENOMOTO_MIP_XOLAZY_LOG` (振る舞いは変えない): 内点法側の時刻を記録させる
        let stamp: Option<super::crossover::XoStamp> = (xolazy_log() || ipmrc_has('u')).then(Default::default);
        let Ok(pool) = build(ipm_threads, "ipm") else {
            return self.solve_once(lim);
        };
        // 尺度つきの写し: 尺度なしの二段解法と反復の数で比べ ([`crate::cancel::IterRace`])、少ない反復で最適に着けば、その基底 (尺度によらない) と
        // 元の尺度に戻した解を渡す ([`Self::solve_scaled`] と同じ受け渡し)。内点法側との勝ち負けは今までどおり先に終わった側
        let mut pair: Option<(Arc<crate::cancel::IterRace>, mpsc::Receiver<Option<(RootWon, u64)>>)> = None;
        // 組 (尺度なしと写し) の止めの合図: 内点法側が先に頂点で勝ったときだけ立てる。組のどちらかが結論を出したら `cancel` で内点法側に
        // 勝ちを告げる (組の相手は止めない。反復の数で比べるため)
        let pair_stop = Arc::new(AtomicBool::new(false));
        if scale_race {
            let nnz: usize = self.rows.iter().map(|r| r.len()).sum();
            // 写しの二段解法も 1 スレッドの専用プールで解く (並列区間が大域のプールを使わないように)
            if let (Some(tok), Ok(pool_c)) = (crate::memguard::acquire(crate::memguard::Kind::Race, crate::memguard::est_lp(self.rows.len(), self.n, nnz)), build(1, "scaled")) {
                let (rs, cs) = ruiz_factors(self.n, &self.rows);
                ruiz_one_diag("ROOTLP_SCALE_RACE", &rs, &cs);
                let mut sc = self.scaled_copy(&rs, &cs);
                let ir = crate::cancel::IterRace::new();
                let (tx_s, rx_s) = mpsc::channel::<Option<(RootWon, u64)>>();
                let (cancel, ir2, pstop) = (cancel.clone(), ir.clone(), pair_stop.clone());
                let flags = sid::tl_flags();
                let sbk = safebd_sink();
                let ih = crate::cancel::inherit();
                let lim = *lim;
                let spawned = std::thread::Builder::new()
                    .name("enomoto-mip-scaled".into())
                    .spawn(move || {
                        let _tok = tok;
                        sid::set_tl_flags(flags);
                        let _sbg = SafebdScope::enter(sbk.clone());
                        let ts = std::time::Instant::now();
                        let ((st, _), ks) = pool_c.install(|| {
                            let run = || {
                                let st = crate::cancel::with_token(Some(pstop), || ih.run(|| sc.solve_inner(&lim)));
                                (st, sc.basis.is_some())
                            };
                            crate::cancel::with_iter_race(ir2.clone(), 1, run, |&(st, b)| st == LpStatus::Optimal && b)
                        });
                        if debug {
                            eprintln!("MIP root race: scaled copy ended {st:?} ({} iters, iteration work {ks}, {:.3}s, stopped {})", sc.iters, ts.elapsed().as_secs_f64(), ir2.stopped[1].load(Ordering::Acquire));
                        }
                        let r = match (st, sc.basis.take()) {
                            (LpStatus::Optimal, Some(b)) if !ir2.stopped[1].load(Ordering::Acquire) => {
                                cancel.store(true, Ordering::SeqCst);
                                Some((RootWon::Scaled(b, (0..sc.n).map(|j| sc.x[j] * cs[j]).collect(), sc.iters), ks))
                            }
                            _ => None,
                        };
                        let _ = tx_s.send(r);
                    })
                    .is_ok();
                if spawned {
                    pair = Some((ir, rx_s));
                }
            }
            if debug {
                eprintln!("MIP root race: scaled copy {} (threads {threads}, ipm threads {ipm_threads})", if pair.is_some() { "started" } else { "not started (memguard or thread)" });
            }
        }
        // `ENOMOTO_T_DUAL_TOL_NOISE` (既定 16): 内点法側のクロスオーバーの仕上げが緩めた許容で受け入れた分の差 (そのスレッドの記録) を持ち帰る
        let ipm_gap = Arc::new(std::sync::atomic::AtomicU64::new(0));
        {
            let ipm_gap = ipm_gap.clone();
            let (std, cancel, bound, pstop) = (Arc::new(self.std.clone()), cancel.clone(), bound.clone(), pair_stop.clone());
            let sc = self.ipm_scale();
            let ih = crate::cancel::inherit();
            let deadline = lim.deadline;
            let stamp = stamp.clone();
            std::thread::spawn(move || {
                let _mg_tok = mg_tok;
                if scale_only {
                    let _ = tx.send(None);
                    return;
                }
                let r = pool.install(|| {
                    super::crossover::XO_STAMP.with(|s| *s.borrow_mut() = stamp);
                    // 仕上げの二段解法の最適基底と双対を記録させる
                    sid::request_duals(true);
                    let r = crate::cancel::with_deadline(deadline, || {
                        crate::cancel::with_token(Some(cancel.clone()), || crate::cancel::with_bound((!td).then_some(bound), || ih.clone().run(|| crate::memguard::factor_check_scope(|| ipm_crossover_run(&std, sc.as_deref())))))
                    });
                    let duals = sid::take_duals();
                    ipm_gap.store(sid::take_polish_gap().to_bits(), Ordering::Release);
                    sid::request_duals(false);
                    super::crossover::XO_STAMP.with(|s| *s.borrow_mut() = None);
                    r.filter(|r| r.status == Status::Optimal).and_then(|r| r.x).map(|x| (x, duals))
                });
                // 最適な頂点が得られ、二段解法より先なら合図を立てて二段解法を止める (`td` では止めず、結果を渡すだけ)
                let won = r.is_some() && (td || !cancel.swap(true, Ordering::SeqCst));
                if won {
                    pstop.store(true, Ordering::SeqCst);
                }
                // 診断 (`ENOMOTO_DEBUG_RACE`): 内点法側のスレッドの終わりの時刻。負けたときは、勝負がついてから止まるまでの遅れを見るため
                if debug {
                    eprintln!("MIP root race: ipm_crossover thread ended at {:.3}s (vertex {}, won {won})", t0.elapsed().as_secs_f64(), r.is_some());
                }
                let _ = tx.send(if won { r.map(|(x, d)| RootWon::Ipm(x, d)) } else { None });
            });
        }
        // 試作 `ENOMOTO_MIP_RACE_SCALED_FRESH` ([`race_scaled_fresh_on`]): 尺度つきの写しが勝ったら、尺度なしの二段解法が止められるまでに
        // 進めた状態 (反復の数・手間・内部の状態) を捨て、同時実行の前の状態から写しの基底で解き直す (止まる時刻で頂点が変わらないように)
        let pre_race = (scale_race && race_scaled_fresh_on()).then(|| self.clone());
        // 二段解法は 1 スレッドのプールで解く。スレッドごとの設定 (MIP のポートフォリオの設定など) を持ち込み、持ち帰る
        let flags = sid::tl_flags();
        let sbk = safebd_sink();
        let ihs = crate::cancel::inherit();
        let shared_lb = bound.clone();
        let ir0 = pair.as_ref().map(|(ir, _)| ir.clone());
        let (st, flags, y_mid, tk_d) = pool_s.install(|| {
            let tk0 = crate::ticks::raw();
            sid::set_tl_flags(flags);
            let _sbg = SafebdScope::enter(sbk.clone());
            let _ = stamp.is_some().then(sid::take_bound_duals);
            let st = if scale_only {
                LpStatus::Error
            } else if td {
                crate::cancel::with_bound(Some(bound), || ihs.clone().run(|| self.solve_once(&td_lim)))
            } else if let Some(ir) = ir0.as_ref() {
                let (st, _) = crate::cancel::with_iter_race(ir.clone(), 0, || crate::cancel::with_token(Some(pair_stop.clone()), || crate::cancel::with_bound(Some(bound), || ihs.clone().run(|| self.solve_once(lim)))), |st| st.concluded());
                if matches!(st, LpStatus::Optimal | LpStatus::Infeasible | LpStatus::Unbounded | LpStatus::ObjectiveBound) && !ir.stopped[0].load(Ordering::Acquire) {
                    cancel.store(true, Ordering::SeqCst);
                }
                st
            } else {
                crate::cancel::with_token(Some(cancel.clone()), || crate::cancel::with_bound(Some(bound), || ihs.clone().run(|| self.solve_once(lim))))
            };
            // 診断 `ENOMOTO_MIP_XOLAZY_LOG`: 二段解法が最後に下界を計算した途中の基底の双対
            let y_mid = stamp.is_some().then(sid::take_bound_duals);
            let tk1 = crate::ticks::raw();
            (st, sid::tl_flags(), y_mid, std::array::from_fn(|k| tk1[k].wrapping_sub(tk0[k])))
        });
        sid::set_tl_flags(flags);
        crate::memguard::trace(&format!("race: main dual simplex ended {st:?}"));
        if debug {
            eprintln!("MIP root race: main dual simplex returned {st:?} at {:.3}s", t0.elapsed().as_secs_f64());
        }
        // 二段解法の手間 (1 スレッドのプールで解いた分) を呼び手のスレッドに数える (試作 `ENOMOTO_MIP_TICKS` の `j` で主の進みを測るため)
        // `RACE_SCALED_FRESH` のときは、勝ち手が決まるまで足さない (写しが勝ったら足さない)
        if pre_race.is_none() {
            crate::ticks::add_raw(&tk_d);
        }
        let conclusive = matches!(st, LpStatus::Optimal | LpStatus::Infeasible | LpStatus::Unbounded | LpStatus::ObjectiveBound | LpStatus::TimeLimit);
        // 尺度つきの写しとの比べ (組): 内点法側が先に勝っていなければ (`pair_stop`)、写しの終わりを待ち (尺度なしが結論を出していれば、
        // 写しはその反復の数を越えたところで止まる)、写しが最適で尺度なしより少ない反復なら写しを、そうでなければ尺度なしの結果を採る
        let mut pair_won: Option<Option<RootWon>> = None;
        if let Some((ir, rx_s)) = pair.as_ref() {
            let stopped0 = ir.stopped[0].load(Ordering::Acquire);
            if st == LpStatus::IterationLimit && lim.iteration_limit != u64::MAX && !stopped0 && !pair_stop.load(Ordering::SeqCst) {
                // `RACE_ITERCAP_NOWAIT` と同じ: 待たずに止めて返す
                pair_stop.store(true, Ordering::SeqCst);
                cancel.store(true, Ordering::SeqCst);
                if pre_race.is_some() {
                    crate::ticks::add_raw(&tk_d);
                }
                return st;
            }
            let ju = ir.done[0].load(Ordering::Acquire);
            if debug {
                eprintln!("MIP root race: unscaled ended {st:?} at {:.3}s (iteration work {ju}, stopped {stopped0}); waiting for the scaled copy", t0.elapsed().as_secs_f64());
            }
            let s = rx_s.recv().ok().flatten();
            if debug {
                eprintln!("MIP root race: the scaled copy's result received at {:.3}s", t0.elapsed().as_secs_f64());
            }
            if !pair_stop.load(Ordering::SeqCst) {
                match s {
                    Some((w, ks)) if ks < ju => pair_won = Some(Some(w)),
                    _ if conclusive && !stopped0 => {
                        cancel.store(true, Ordering::SeqCst);
                        if pre_race.is_some() {
                            crate::ticks::add_raw(&tk_d);
                        }
                        crate::phase_timing::mark("race_simplex_won");
                        user_log!("Root LP: the two-phase method finished first ({:.2}s, fewer iterations than the scaled copy)", t0.elapsed().as_secs_f64());
                        return st;
                    }
                    // 組のどちらも結論を出せなかった: 内点法側を待つ (下の既存の形)
                    _ => pair_won = Some(None),
                }
            } else {
                pair_won = Some(None);
            }
        }
        if td {
            if conclusive {
                cancel.store(true, Ordering::SeqCst);
                user_log!("Root LP: the two-phase method concluded within the iteration cap {} ({:.2}s, TIMEDEP r)", td_lim.iteration_limit, t0.elapsed().as_secs_f64());
                return st;
            }
            let r = match lim.deadline {
                Some(d) => rx.recv_timeout(d.saturating_duration_since(std::time::Instant::now())).ok(),
                None => rx.recv().ok(),
            };
            cancel.store(true, Ordering::SeqCst);
            let Some(RootWon::Ipm(x, duals)) = r.flatten() else {
                if lim.deadline.is_some_and(|d| std::time::Instant::now() >= d) {
                    return LpStatus::TimeLimit;
                }
                user_log!("Root LP: no vertex from the interior-point method; the two-phase method continues ({:.2}s, TIMEDEP r)", t0.elapsed().as_secs_f64());
                return self.solve_once(lim);
            };
            user_log!("Root LP: the two-phase method hit the iteration cap {}; took the interior-point method + crossover vertex ({:.2}s, TIMEDEP r)", td_lim.iteration_limit, t0.elapsed().as_secs_f64());
            let st = self.adopt_ipm_vertex(&x, duals, lim, debug, t0);
            if st == LpStatus::Optimal {
                self.polish_gap = self.polish_gap.max(f64::from_bits(ipm_gap.load(Ordering::Acquire)));
            }
            return st;
        }
        // `ENOMOTO_MIP_ROOT_LP_IPM` (診断用、既定では使わない): 二段解法が先に最適で終わっても内点法 + クロスオーバーの頂点を待って採る。
        // beasleyC3 では、どちらが先かで根の頂点が変わり、背景のカットの後の下界が 741.96 (二段解法) と 746.3 (内点法) に分かれ、
        // 解けるかどうかがほぼこれで決まった (analysis/beasleyC3_r3_20261020.md)
        let wait_ipm = st == LpStatus::Optimal && (force_ipm || env_str!("ENOMOTO_MIP_ROOT_LP_IPM").is_some());
        // 診断 `ENOMOTO_MIP_IPMRC_WAIT` (analysis/ipmrc_20261111.md、採る結果は変えない): 二段解法が先に最適で終わっても、内点法の点
        // (押し出しの前の双対) が届くか内点法側が終わるまで待ってから止める (その間に内点法側が頂点で勝っても、二段解法の結果を採る)。
        // 待った時間は [`RaceDiag::t_wait`]
        let mut t_wait = None;
        if conclusive && !wait_ipm && st == LpStatus::Optimal && stamp.is_some() && (env_str!("ENOMOTO_MIP_IPMRC_WAIT").is_some() || ipmrc_has('w')) {
            let tw = std::time::Instant::now();
            let cap = tunable!("ENOMOTO_T_MIP_IPMRC_WAIT_MAX", 60.0, f64);
            let sp = stamp.as_ref().unwrap();
            loop {
                // 内点法の点が届いた・内点法側が終わった (頂点で勝った、または失敗した)・待つ上限・期限
                if sp.lock().map(|a| a.y_ipm.is_some()).unwrap_or(true) || cancel.load(Ordering::SeqCst) || rx.try_recv().is_ok() || tw.elapsed().as_secs_f64() >= cap || lim.deadline.is_some_and(|d| std::time::Instant::now() >= d) {
                    break;
                }
                std::thread::sleep(std::time::Duration::from_millis(1));
            }
            t_wait = Some(tw.elapsed().as_secs_f64());
        }
        if pre_race.is_some() && !matches!(pair_won, Some(Some(RootWon::Scaled(..)))) {
            crate::ticks::add_raw(&tk_d);
        }
        let won = if let Some(pw) = pair_won {
            match pw {
                Some(w) => Some(w),
                None => {
                    // 内点法側の勝ち、または組のどちらも結論なし: 内点法側の結果を期限まで待つ
                    let r = race_recv(&rx, lim.deadline);
                    cancel.store(true, Ordering::SeqCst);
                    pair_stop.store(true, Ordering::SeqCst);
                    match r {
                        Some(w) => Some(w),
                        None if lim.deadline.is_some_and(|d| std::time::Instant::now() >= d) => return LpStatus::TimeLimit,
                        None if scale_only => return self.solve_once(lim),
                        None => return st,
                    }
                }
            }
        } else if conclusive && !wait_ipm {
            if t_wait.is_some() || !cancel.swap(true, Ordering::SeqCst) {
                if t_wait.is_some() {
                    // 待つ間に内点法側が頂点で勝っていたら (合図を立てた後)、その結果は受け取って捨てる
                    cancel.store(true, Ordering::SeqCst);
                }
                // 二段解法が先 (内点法側は確認点で止まる。待たない)
                if debug {
                    eprintln!("MIP root race: simplex won at {:.3}s ({st:?})", t0.elapsed().as_secs_f64());
                }
                crate::phase_timing::mark("race_simplex_won");
                user_log!("Root LP: the two-phase method finished first ({:.2}s)", t0.elapsed().as_secs_f64());
                xolazy_record("simplex", t0, stamp.as_ref(), None);
                if let Some(sp) = stamp.as_ref() {
                    RACE_DIAG.with(|r| {
                        if let Some(d) = r.borrow_mut().as_mut() {
                            d.t_wait = t_wait;
                        }
                    });
                    if st == LpStatus::Optimal {
                        self.xolazy_duals(sp, y_mid.as_deref(), &shared_lb);
                    }
                }
                return st;
            }
            race_recv(&rx, None)
        } else if st == LpStatus::IterationLimit && lim.iteration_limit != u64::MAX && env_def!("ENOMOTO_MIP_RACE_ITERCAP_NOWAIT", "1").is_some_and(|v| v != "0") {
            // `ENOMOTO_MIP_RACE_ITERCAP_NOWAIT` (2026-11-18 から既定、`=0` で従来の待つ形): 二段解法が呼び手の反復の上限 (手間の予算、前処理の LP による固定の
            // 最初の LP の `ENOMOTO_MIP_PRESOLVE_WORK` など) で止まったら、内点法側を待たずに止めて返す。待つと時間の安全網まで空費する
            // (ns1116954 の 4 スレッド・60 秒で早めの FJ が外れた回: 二段解法は約 2270 反復で止まり、内点法 + クロスオーバーを 30 秒の安全網まで
            // 待って何も得なかった。analysis/hang_20261117/README.md の 16 節)
            cancel.store(true, Ordering::SeqCst);
            if debug {
                eprintln!("MIP root race: simplex hit the iteration cap at {:.3}s; not waiting for ipm_crossover (RACE_ITERCAP_NOWAIT)", t0.elapsed().as_secs_f64());
            }
            return st;
        } else {
            // 二段解法は結論を出せなかった (数値的な破綻など): 内点法側を止めずに、期限まで結果を待つ。leo1・leo2 では
            // 二段解法が 0.1 秒で `Error` を返して勝ちとされ、内点法側を止めて MIP が `NotSolved` で終わっていた
            if debug {
                eprintln!("MIP root race: simplex ended without a conclusion at {:.3}s ({st:?}), waiting for ipm_crossover", t0.elapsed().as_secs_f64());
            }
            let r = race_recv(&rx, lim.deadline);
            cancel.store(true, Ordering::SeqCst);
            match r {
                Some(w) => Some(w),
                None => return if lim.deadline.is_some_and(|d| std::time::Instant::now() >= d) { LpStatus::TimeLimit } else { st },
            }
        };
        let (x, duals) = match won {
            Some(RootWon::Ipm(x, duals)) => (x, duals),
            Some(RootWon::Scaled(b, x, its)) => {
                // 尺度つきの写しが先に最適: その基底と解から元の LP を warm start で解き直す ([`Self::solve_scaled`] と同じ)
                crate::phase_timing::mark("race_scaled_won");
                let t_won = t0.elapsed().as_secs_f64();
                if let Some(pre) = pre_race {
                    *self = pre;
                }
                let it1 = self.iters + its;
                let st = self.adopt_scaled(b, &x, its, lim);
                user_log!("Root LP: the scaled dual simplex copy finished first ({t_won:.2}s, {its} iters); unscaled warm re-solve {st:?} in {} iters ({:.2}s)", self.iters - it1, t0.elapsed().as_secs_f64());
                if debug {
                    eprintln!("MIP root race: scaled copy won at {t_won:.3}s ({its} iters), warm re-solve {st:?} {} iters", self.iters - it1);
                }
                return st;
            }
            None => {
                xolazy_record("none", t0, stamp.as_ref(), None);
                return self.solve_once(lim);
            }
        };
        crate::phase_timing::mark("race_ipm_crossover_won");
        user_log!("Root LP: the interior-point method + crossover finished first ({:.2}s)", t0.elapsed().as_secs_f64());
        let t_won = t0.elapsed().as_secs_f64();
        let st = self.adopt_ipm_vertex(&x, duals, lim, debug, t0);
        if st == LpStatus::Optimal {
            self.polish_gap = self.polish_gap.max(f64::from_bits(ipm_gap.load(Ordering::Acquire)));
        }
        xolazy_record(if st == LpStatus::Optimal { "ipm" } else { "ipm_resolve" }, t0, stamp.as_ref(), Some(t_won));
        if let (Some(stamp), LpStatus::Optimal) = (stamp.as_ref(), st) {
            self.xolazy_duals(stamp, y_mid.as_deref(), &shared_lb);
        }
        st
    }

    /// [`g5seq_scale_on`] の本体: 尺度なし (側 0、このスレッド) と尺度つきの写し (側 1、別スレッドだが同時には動かない) を
    /// [`crate::cancel::IterRace::new_baton`] で交互に解く。側 0 は反復の数が `l` (G5SEQ の上限) に着くまで 1 本で進み、そこで結論が出れば
    /// 写しは解かない (今と同じ)。勝ちは少ない反復で結論を出した側 (同じなら尺度なし)。どちらも結論を出せなければ `Err` (内点法へ)
    fn seq_scale_race(&mut self, lim: &SolveLimits, l: u64, debug: bool, t0: std::time::Instant) -> Result<LpStatus, LpStatus> {
        self.seq_scale_race_cont(lim, l, debug, t0, None)
    }

    /// [`g5seq_cont_on`] の本体: 尺度の比べ ([`Self::seq_scale_race`]) を上限 `l` で止めずに続け (比べの規則はそのまま)、上限に着いたら
    /// 内点法 + クロスオーバー (標準形の写し、別スレッド) と手間 ([`crate::cancel::WorkRace`]) で交互に進め、先に結論を出した方を採る。
    /// 上限の前に比べが結論を出せば内点法は始めない。どちらも結論を出せなければ二段解法を続ける (今の上限の後と同じ)
    fn seq_scale_cont(&mut self, lim: &SolveLimits, l: u64, debug: bool, t0: std::time::Instant) -> LpStatus {
        // `t`: 反復の上限でなく、内点法 1 回の手間の見込みで門を開ける (LP の交互 `ENOMOTO_LP_ALT1T` と同じ規則・時計)
        let race = if g5seq_cont_t() {
            let gate = crate::interior_point::boxed::alt_ipm_work(None, self.std.cols.nnz(), self.std.n_total, self.std.n_rows) as u64;
            crate::cancel::WorkRace::new_alt(tunable!("ENOMOTO_T_LP_ALT_RATIO", crate::params::simplex::LP_ALT_RATIO, f64).max(1.0), gate)
        } else {
            crate::cancel::WorkRace::new(1)
        };
        let q = g5seq_cont_q();
        if q && env_str!("ENOMOTO_MIP_G5SEQ_CONT").is_some_and(|v| v.contains('w')) {
            race.set_grace_self();
        } else if q {
            race.set_grace();
        }
        let std_c = self.std.clone();
        let sc = self.ipm_scale();
        let flags = sid::tl_flags();
        let sbk = safebd_sink();
        let ih = crate::cancel::inherit();
        let deadline = lim.deadline;
        let (res, got, t_gate) = std::thread::scope(|s| {
            let race2 = race.clone();
            let (std_c, sc2) = (&std_c, sc.clone());
            let h = s.spawn(move || {
                if !race2.wait_gate() {
                    race2.finish(0, false);
                    return (None, None);
                }
                let tg = std::time::Instant::now();
                let pool = rayon::ThreadPoolBuilder::new().num_threads(1).thread_name(|i| format!("enomoto-mip-seqcont-{i}")).build();
                let run = || {
                    sid::set_tl_flags(flags);
                    let _sbg = SafebdScope::enter(sbk.clone());
                    let _ipm_work = crate::ticks::ipm_work_guard();
                    sid::request_duals(true);
                    let bound = crate::cancel::SharedBound::new(std_c.n_total, std_c.n_rows);
                    let r = crate::cancel::with_work_race(
                        race2.clone(),
                        0,
                        || crate::cancel::with_deadline(deadline, || crate::cancel::with_bound(Some(bound), || ih.run(|| ipm_crossover_run(std_c, sc2.as_deref())))),
                        |r| r.as_ref().is_some_and(|r| r.status == Status::Optimal && r.x.is_some()),
                    );
                    let duals = sid::take_duals();
                    sid::request_duals(false);
                    r.filter(|r| r.status == Status::Optimal).and_then(|r| r.x).map(|x| (x, duals))
                };
                let got = match &pool {
                    Ok(p) => p.install(run),
                    Err(_) => run(),
                };
                (got, Some(tg))
            });
            let res = if self.tw.is_some() {
                crate::cancel::join_work_race(&race, 1);
                let st = self.solve_once(lim);
                if st.concluded() || st == LpStatus::TimeLimit { Ok(st) } else { Err(st) }
            } else {
                self.seq_scale_race_cont(lim, l, debug, t0, Some(race.clone()))
            };
            crate::cancel::leave_work_race();
            race.finish(1, res.is_ok());
            let (got, tg) = h.join().unwrap_or((None, None));
            (res, got, tg)
        });
        let ipm_won = race.won(0);
        if debug {
            eprintln!(
                "MIP G5SEQ cont: {} ({:?}, ipm_crossover {}, gate {}, work [ipm, two-phase] {:?}) at {:.3}s",
                if ipm_won { "ipm_crossover won" } else if res.is_ok() { "the scale race concluded first" } else { "no side concluded" },
                res,
                if got.is_some() { "found a vertex" } else { "no vertex" },
                t_gate.map_or("closed".to_string(), |t| format!("opened {:.3}s ago", t.elapsed().as_secs_f64())),
                race.work(),
                t0.elapsed().as_secs_f64()
            );
        }
        // `q`: 内点法が先でも、二段解法が猶予の間に最適に着いていれば、整数の列の端数の少ない頂点を採る (同じなら二段解法の頂点)
        if q && ipm_won {
            if let (Ok(LpStatus::Optimal), Some((x, _))) = (&res, got.as_ref()) {
                let fr = G5Q_INT.with(|c| {
                    c.borrow().as_ref().map(|(is_int, tol)| {
                        let n = self.n.min(is_int.len());
                        let cnt = |v: &dyn Fn(usize) -> f64| (0..n).filter(|&j| is_int[j] && { let a = v(j); (a - a.round()).abs() > *tol }).count();
                        (cnt(&|j| self.x[j]), cnt(&|j| x.get(j).copied().unwrap_or(0.0) + self.shift[j]))
                    })
                });
                if g5q_log() || debug {
                    eprintln!("MIP G5SEQ q: ipm_crossover concluded first; the scale race also reached Optimal within the grace; fractional integer columns: simplex {:?}, ipm_crossover {:?} ({:.3}s)", fr.map(|f| f.0), fr.map(|f| f.1), t0.elapsed().as_secs_f64());
                }
                if let Some((fs, fi)) = fr {
                    if fs <= fi {
                        user_log!("Root LP: the dual simplex vertex has fewer fractional integer columns ({fs} vs {fi}); kept it ({:.2}s, G5SEQ_CONT q)", t0.elapsed().as_secs_f64());
                        return LpStatus::Optimal;
                    }
                }
            } else if g5q_log() || debug {
                eprintln!("MIP G5SEQ q: ipm_crossover concluded first; the scale race did not conclude within the grace ({:?}); ipm_crossover {} ({:.3}s)", res, if got.is_some() { "found a vertex" } else { "no vertex" }, t0.elapsed().as_secs_f64());
            }
        } else if q && (g5q_log() || debug) {
            eprintln!("MIP G5SEQ q: {} ({:?}) at {:.3}s", if res.is_ok() { "the scale race concluded first" } else { "no side concluded" }, res, t0.elapsed().as_secs_f64());
        }
        match res {
            Ok(st) if !ipm_won => st,
            _ => {
                if let (true, Some((x, duals))) = (ipm_won, got) {
                    user_log!("Root LP: the scale race passed the iteration cap {l}; the interior-point method + crossover concluded first ({:.2}s, G5SEQ_CONT)", t0.elapsed().as_secs_f64());
                    return self.adopt_ipm_vertex(&x, duals, lim, debug, t0);
                }
                if lim.deadline.is_some_and(|d| std::time::Instant::now() >= d) {
                    return LpStatus::TimeLimit;
                }
                self.solve_once(lim)
            }
        }
    }

    fn seq_scale_race_cont(&mut self, lim: &SolveLimits, l: u64, debug: bool, t0: std::time::Instant, cont: Option<Arc<crate::cancel::WorkRace>>) -> Result<LpStatus, LpStatus> {
        if env_str!("ENOMOTO_MIP_RUIZ_ONE_DIAG").is_some() {
            let (rs, cs) = ruiz_factors(self.lo.len(), &self.rows);
            ruiz_one_diag("G5SEQ_SCALE", &rs, &cs);
        }
        use std::sync::atomic::Ordering;
        let ir = crate::cancel::IterRace::new_baton_cont(l, cont.clone());
        let (tx, rx) = std::sync::mpsc::channel::<(Option<(Vec<usize>, Vec<f64>, u64, u64)>, [u64; crate::ticks::NK], LpStatus)>();
        {
            let (lo, up, cost, rows, row_lo, row_up) = (self.lo.clone(), self.up.clone(), self.cost.clone(), self.rows.clone(), self.row_lo.clone(), self.row_up.clone());
            let (start, start_after, tags) = (self.start_basis.clone(), self.start_after, self.std.tags.clone());
            // 側 0 も `ENOMOTO_MIP_ROOTLP_SCALE` の尺度で解くことがある (supportcase42: そちらは 54617 反復、係数が全部 1 の写しは 24881 反復)。
            // 写しと同じ道なのは、側 0 が元の係数のまま解くときだけ
            let same = g5seq_same_on() && self.solve_once_unscaled();
            let ir2 = ir.clone();
            let flags = sid::tl_flags();
            let sbk = safebd_sink();
            let ih = crate::cancel::inherit();
            let lim2 = *lim;
            let deadline = match (lim.deadline, crate::cancel::deadline()) {
                (Some(a), Some(b)) => Some(a.min(b)),
                (a, b) => a.or(b),
            };
            let spawned = std::thread::Builder::new().name("enomoto-mip-seqscaled".into()).spawn(move || {
                let out = crate::cancel::with_deadline(deadline, || {
                    ir2.wait_turn(1);
                    if !ir2.baton_passed() {
                        // 側 0 が上限の前に終わった: 写しは解かない
                        ir2.finish(1);
                        return (None, [0; crate::ticks::NK], LpStatus::IterationLimit);
                    }
                    let tk0 = crate::ticks::raw();
                    let (rs, cs) = ruiz_factors(lo.len(), &rows);
                    // `ENOMOTO_MIP_G5SEQ_SAME` ([`g5seq_same_on`]): 尺度の係数が全部 1 なら写しは元と同じ LP で、同じ道をたどるだけ
                    // (rail01 1T: 両側が反復ごとに同じ行・列を選び、同じ反復の数で終わる)。写しを解かずに降り、尺度なしを 1 本で続けさせる
                    let n_scaled = rs.iter().chain(&cs).filter(|&&v| v != 1.0).count();
                    if env_str!("ENOMOTO_DEBUG_RACE").is_some() {
                        eprintln!("MIP G5SEQ scale: Ruiz factors different from 1: {n_scaled} of {}", rs.len() + cs.len());
                    }
                    if n_scaled == 0 && same {
                        ir2.finish(1);
                        return (None, [0; crate::ticks::NK], LpStatus::IterationLimit);
                    }
                    let pool = rayon::ThreadPoolBuilder::new().num_threads(1).thread_name(|i| format!("enomoto-mip-seqscaled-{i}")).build();
                    let run = || {
                        let ti0 = crate::ticks::raw();
                        sid::set_tl_flags(flags);
                        let _sbg = SafebdScope::enter(sbk.clone());
                        let mut sc = scaled_copy_of(&lo, &up, &cost, &rows, &row_lo, &row_up, &rs, &cs, None);
                        sc.start_basis = start;
                        sc.std.tags = tags;
                        sc.start_after = start_after;
                        drop((lo, up, cost, rows, row_lo, row_up));
                        let run_sc = || {
                            let st = ih.run(|| sc.solve_inner(&lim2));
                            (st, sc.basis.is_some())
                        };
                        let ((st, _), ks) = crate::cancel::with_iter_race(ir2.clone(), 1, run_sc, |&(st, b)| st == LpStatus::Optimal && b);
                        crate::cancel::leave_work_race();
                        if env_str!("ENOMOTO_DEBUG_RACE").is_some() {
                            eprintln!("MIP G5SEQ scale: the scaled copy ended {st:?} after {} iters (stopped {})", sc.iters, ir2.stopped[1].load(Ordering::Acquire));
                        }
                        let r = match (st, sc.basis.take()) {
                            (LpStatus::Optimal, Some(b)) if !ir2.stopped[1].load(Ordering::Acquire) => {
                                Some((b, (0..sc.n).map(|j| sc.x[j] * cs[j]).collect(), sc.iters, ks))
                            }
                            _ => None,
                        };
                        let ti1 = crate::ticks::raw();
                        let ti: [u64; crate::ticks::NK] = std::array::from_fn(|k| ti1[k].wrapping_sub(ti0[k]));
                        (r, st, ti)
                    };
                    let (r, st, ti) = match &pool {
                        Ok(p) => p.install(run),
                        Err(_) => run(),
                    };
                    if env_str!("ENOMOTO_DEBUG_RACE").is_some() {
                        eprintln!("MIP G5SEQ scale: the scaled copy's work {:.6} tick-s (counted {})", crate::ticks::weigh(&ti) * 1e-9, g5seq_ticks_on());
                    }
                    if g5seq_ticks_on() {
                        return (r, ti, st);
                    }
                    // 既定の形: 写しはプールのスレッドで解くので、このスレッドで読む差は (プールを作れなかったときのほかは) いつも 0
                    let tk1 = crate::ticks::raw();
                    (r, std::array::from_fn(|k| tk1[k].wrapping_sub(tk0[k])), st)
                });
                let _ = tx.send(out);
            });
            if spawned.is_err() {
                return Err(self.solve_once(&SolveLimits { iteration_limit: lim.iteration_limit.min(l), ..*lim }));
            }
        }
        // 診断の値 `f` (fuzz 用): 尺度なしを解かず、写しだけを解いて受け渡す
        let (st, ju0) = if env_str!("ENOMOTO_MIP_G5SEQ_SCALE") == Some("f") {
            ir.skip_side0();
            (LpStatus::Error, 0)
        } else {
            crate::cancel::with_iter_race(ir.clone(), 0, || self.solve_once(lim), |st| st.concluded())
        };
        let stopped0 = ir.stopped[0].load(Ordering::Acquire);
        let concl = matches!(st, LpStatus::Optimal | LpStatus::Infeasible | LpStatus::Unbounded | LpStatus::ObjectiveBound) && !stopped0;
        let ju = if concl { ju0 } else { u64::MAX };
        let (got, tk, st_s) = rx.recv().unwrap_or((None, [0; crate::ticks::NK], LpStatus::Error));
        // 写しの手間をこのスレッドに数える (1 スレッドの手間の予算のため。実際に数えるのは [`g5seq_ticks_on`] のときだけ)
        crate::ticks::add_raw(&tk);
        if debug {
            eprintln!(
                "MIP G5SEQ scale: unscaled {st:?} (iteration work {ju0}, stopped {stopped0}), scaled {st_s:?} {} at {:.3}s",
                got.as_ref().map_or("-".to_string(), |g| format!("{} iters (work {})", g.2, g.3)),
                t0.elapsed().as_secs_f64()
            );
        }
        match got {
            Some((b, x, its, ks)) if ks < ju => {
                let it1 = self.iters + its;
                let st = self.adopt_scaled(b, &x, its, lim);
                user_log!("Root LP: the scaled dual simplex copy concluded in fewer iterations ({its}); unscaled warm re-solve {st:?} in {} iters ({:.2}s, G5SEQ)", self.iters - it1, t0.elapsed().as_secs_f64());
                if debug {
                    eprintln!("MIP G5SEQ scale: scaled copy won ({its} iters), warm re-solve {st:?} {} iters ({:.3}s)", self.iters - it1, t0.elapsed().as_secs_f64());
                }
                Ok(st)
            }
            _ if concl || st == LpStatus::TimeLimit => Ok(st),
            _ => Err(st),
        }
    }

    /// 尺度つきの写しの最適基底 `b` と元の尺度に戻した解 `x` (写しの反復 `its`) から、この LP を warm start で解き直す
    /// ([`Self::solve_scaled`] と同じ受け渡し。根の LP の同時実行 `ENOMOTO_MIP_ROOTLP_SCALE_RACE` と G5SEQ の `ENOMOTO_MIP_G5SEQ_SCALE`)
    fn adopt_scaled(&mut self, b: Vec<usize>, x: &[f64], its: u64, lim: &SolveLimits) -> LpStatus {
        self.iters += its;
        self.x[..x.len()].copy_from_slice(x);
        self.basis = Some(b);
        self.lu = None;
        self.lu_cache = None;
        self.dse_cache = None;
        self.resume_nb = None;
        self.basis_nb = None;
        self.status = None;
        self.clear_memo();
        self.solve_inner(lim)
    }

    /// 診断 `ENOMOTO_MIP_XOLAZY_LOG`: 最適な双対・途中の基底の双対・内点法の双対のラグランジュ下界と被約費用を [`RACE_DIAG`] に足す
    /// (時刻を測った後に呼ぶ。最適で終わったときだけ)
    fn xolazy_duals(&self, stamp: &super::crossover::XoStamp, y_mid: Option<&[f64]>, shared_lb: &crate::cancel::SharedBound) {
        let n = self.n;
        let Some((l_opt0, d_opt)) = lagrange_std(&self.std, n, &self.y) else { return };
        // 下界の差の基準は主の目的値 (標準形の単位、`x' = x - shift`)。最適な双対の `L` を基準にすると、その双対が少しでも
        // 最適でないとき他の双対の下界を高く見積もる (khb05250 で内点法の下界が LP の値を 0.05 越えて見えた)
        let l_opt = (0..n).map(|j| self.std.c[j] * (self.x[j] - self.shift[j])).sum::<f64>();
        let y_ipm = stamp.lock().ok().and_then(|mut a| a.y_ipm.take());
        let ls = y_mid.and_then(|y| lagrange_std(&self.std, n, y));
        let li = y_ipm.as_deref().and_then(|y| lagrange_std(&self.std, n, y));
        let sh = shared_lb.get();
        RACE_DIAG.with(|r| {
            if let Some(d) = r.borrow_mut().as_mut() {
                d.gap_simplex = ls.as_ref().map(|v| l_opt - v.0);
                d.gap_ipm = li.as_ref().map(|v| l_opt - v.0);
                d.gap_shared = sh.is_finite().then(|| l_opt - sh);
                d.gap_opt = Some(l_opt - l_opt0);
                // 標準形の目的は平行移動した列 `x' = x - shift` のもの: 元の単位は `c·shift` を足す
                d.lb_ipm = li.as_ref().map(|v| v.0 + (0..n).map(|j| self.std.c[j] * self.shift[j]).sum::<f64>());
                d.d_opt = Some(d_opt);
                d.d_simplex = ls.map(|v| v.1);
                d.d_ipm = li.map(|v| v.1);
            }
        });
    }

    /// 診断用 (`ENOMOTO_MIP_ROOTLP_BOTH_DIAG`、既定では呼ばない。analysis/rootlp_both_diff_20261105.md): この LP の写しを 2 つ作り、
    /// [`Self::solve_race`] と同じ配分 (二段解法は 1 スレッド、内点法 + クロスオーバーは `threads - 1` スレッド、下界は共有) で同時に、
    /// どちらも止めずに最後まで解く。返す写しは、二段解法の写しと、内点法の頂点を採った写し (競争で内点法が勝ったときと同じ
    /// [`Self::adopt_ipm_vertex`])。自分は変えない。
    pub fn diag_both(&self, lim: &SolveLimits, threads: usize) -> BothDiag {
        use std::sync::mpsc;
        let threads = threads.max(2);
        let build = |k: usize, name: &'static str| rayon::ThreadPoolBuilder::new().num_threads(k).thread_name(move |i| format!("enomoto-mip-diag-{name}-{i}")).build().unwrap();
        let (pool_s, pool) = (build(1, "simplex"), build(threads - 1, "ipm"));
        let bound = crate::cancel::SharedBound::new(self.std.n_total, self.std.n_rows);
        let t0 = std::time::Instant::now();
        type Got = (Option<(Vec<f64>, Option<(Vec<f64>, Vec<Option<usize>>)>)>, f64, Option<f64>);
        let (tx, rx) = mpsc::channel::<Got>();
        {
            let (std, bound) = (Arc::new(self.std.clone()), bound.clone());
            let sc = self.ipm_scale();
            let ih = crate::cancel::inherit();
            let deadline = lim.deadline;
            std::thread::spawn(move || {
                let r = pool.install(|| {
                    super::crossover::XO_IPM_END.with(|t| t.set(None));
                    sid::request_duals(true);
                    let r = crate::cancel::with_deadline(deadline, || crate::cancel::with_bound(Some(bound), || ih.clone().run(|| ipm_crossover_run(&std, sc.as_deref()))));
                    let duals = sid::take_duals();
                    sid::request_duals(false);
                    let t_ipm = super::crossover::XO_IPM_END.with(|t| t.get()).map(|e| e.saturating_duration_since(t0).as_secs_f64());
                    (r.filter(|r| r.status == Status::Optimal).and_then(|r| r.x).map(|x| (x, duals)), t0.elapsed().as_secs_f64(), t_ipm)
                });
                let _ = tx.send(r);
            });
        }
        let mut lp_s = self.clone();
        // 診断 `ENOMOTO_MIP_ROOTLP_IPM_ONLY=1` (analysis/rootlp_ipm_fail_20261105.md): 二段解法を走らせず、内点法 + クロスオーバーだけを解く
        // (二段解法の下界の共有もない。`st_s` は `IterationLimit`)
        let ipm_only = env_str!("ENOMOTO_MIP_ROOTLP_IPM_ONLY").is_some();
        let flags = sid::tl_flags();
        let sbk = safebd_sink();
        let ihs = crate::cancel::inherit();
        let (st_s, flags) = pool_s.install(|| {
            sid::set_tl_flags(flags);
            let _sbg = SafebdScope::enter(sbk.clone());
            let st = if ipm_only { LpStatus::IterationLimit } else { crate::cancel::with_bound(Some(bound), || ihs.clone().run(|| lp_s.solve_once(lim))) };
            (st, sid::tl_flags())
        });
        sid::set_tl_flags(flags);
        let t_simplex = t0.elapsed().as_secs_f64();
        let (got, t_xo, t_ipm) = rx.recv().unwrap_or((None, t0.elapsed().as_secs_f64(), None));
        let mut lp_i = self.clone();
        let t1 = std::time::Instant::now();
        let st_i = match got {
            Some((x, duals)) => Some(lp_i.adopt_ipm_vertex(&x, duals, lim, false, t1)),
            None => None,
        };
        let t_adopt = t1.elapsed().as_secs_f64();
        if let Some(st) = st_i {
            lp_i.status = Some(st);
        }
        BothDiag { lp_s, st_s, t_simplex, lp_i, st_i, t_ipm, t_xo, t_adopt }
    }

    /// 試作 `ENOMOTO_MIP_ROOTLP_BOTH` の同時実行 ([`request_both`])。[`Self::solve_race_ext`] と同じく二段解法 (1 スレッド) と
    /// 内点法 + クロスオーバー (`threads - 1` スレッド) で解くが、二段解法もこの LP の写しで別のスレッドに解かせ、先に最適で
    /// 終わった側を採った後、負けた側を止めずに続ける ([`BothLoser`]、[`take_both_loser`] で取り出す)。負けた側は勝った側の時間の
    /// `ratio` 倍 (`min_secs` 以上 `max_secs` 以下) の後に見張りのスレッドが止める。
    fn solve_race_both(&mut self, lim: &SolveLimits, threads: usize, cfg: (f64, f64, f64)) -> LpStatus {
        use std::sync::atomic::{AtomicBool, Ordering};
        use std::sync::mpsc;
        let build = |k: usize, name: &'static str| rayon::ThreadPoolBuilder::new().num_threads(k).thread_name(move |i| format!("enomoto-mip-{name}-{i}")).build();
        let (Ok(pool_s), Ok(pool)) = (build(1, "simplex"), build(threads - 1, "ipm")) else {
            return self.solve_once(lim);
        };
        let debug = env_str!("ENOMOTO_DEBUG_RACE").is_some();
        let t0 = std::time::Instant::now();
        let cancel_i = Arc::new(AtomicBool::new(false));
        let cancel_s = Arc::new(AtomicBool::new(false));
        let bound = crate::cancel::SharedBound::new(self.std.n_total, self.std.n_rows);
        let (tx, rx) = mpsc::channel::<BothMsg>();
        let base = Box::new(self.clone());
        {
            let (std, cancel, bound, tx) = (Arc::new(self.std.clone()), cancel_i.clone(), bound.clone(), tx.clone());
            let sc = self.ipm_scale();
            let ih = crate::cancel::inherit();
            let deadline = lim.deadline;
            std::thread::spawn(move || {
                let r = pool.install(|| {
                    sid::request_duals(true);
                    let r = crate::cancel::with_deadline(deadline, || {
                        crate::cancel::with_token(Some(cancel.clone()), || crate::cancel::with_bound(Some(bound), || ih.clone().run(|| ipm_crossover_run(&std, sc.as_deref()))))
                    });
                    let duals = sid::take_duals();
                    sid::request_duals(false);
                    r.filter(|r| r.status == Status::Optimal).and_then(|r| r.x).map(|x| (x, duals))
                });
                let _ = tx.send(BothMsg::Ipm(if cancel.load(Ordering::SeqCst) { None } else { r }));
            });
        }
        {
            let (mut lp, cancel, bound, tx, lim) = (Box::new(self.clone()), cancel_s.clone(), bound, tx, *lim);
            let ihs = crate::cancel::inherit();
            let flags = sid::tl_flags();
            let sbk = safebd_sink();
            std::thread::Builder::new().name("e-lprace".into())
                .stack_size(64 << 20)
                .spawn(move || {
                    let (st, flags) = pool_s.install(|| {
                        sid::set_tl_flags(flags);
                        let _sbg = SafebdScope::enter(sbk.clone());
                        let st = crate::cancel::with_token(Some(cancel.clone()), || crate::cancel::with_bound(Some(bound), || ihs.run(|| lp.solve_once(&lim))));
                        (st, sid::tl_flags())
                    });
                    let _ = tx.send(BothMsg::Simplex(st, lp, flags));
                })
                .expect("spawn");
        }
        let recv = |rx: &mpsc::Receiver<BothMsg>| match lim.deadline {
            Some(d) => rx.recv_timeout(d.saturating_duration_since(std::time::Instant::now())).ok(),
            None => rx.recv().ok(),
        };
        let mut ipm_failed = false;
        let mut simplex_failed: Option<LpStatus> = None;
        loop {
            let Some(msg) = recv(&rx) else {
                cancel_i.store(true, Ordering::SeqCst);
                cancel_s.store(true, Ordering::SeqCst);
                return LpStatus::TimeLimit;
            };
            let win_secs = t0.elapsed().as_secs_f64();
            let (ratio, max_secs, min_secs) = cfg;
            let wait = (ratio * win_secs).max(min_secs).min(max_secs);
            let give_up = std::time::Instant::now() + std::time::Duration::from_secs_f64(wait);
            match msg {
                BothMsg::Simplex(st, lp, flags) => {
                    let conclusive = matches!(st, LpStatus::Optimal | LpStatus::Infeasible | LpStatus::Unbounded | LpStatus::ObjectiveBound | LpStatus::TimeLimit);
                    if !conclusive {
                        if ipm_failed {
                            return st;
                        }
                        simplex_failed = Some(st);
                        if debug {
                            eprintln!("MIP root race (both): simplex ended without a conclusion at {win_secs:.3}s ({st:?}), waiting for ipm_crossover");
                        }
                        continue;
                    }
                    *self = *lp;
                    sid::set_tl_flags(flags);
                    if debug {
                        eprintln!("MIP root race (both): simplex won at {win_secs:.3}s ({st:?}); ipm_crossover continues for up to {wait:.3}s");
                    }
                    crate::phase_timing::mark("race_simplex_won");
                    user_log!("Root LP: the two-phase method finished first ({:.2}s)", win_secs);
                    if st == LpStatus::Optimal && !ipm_failed {
                        let c = cancel_i.clone();
                        std::thread::spawn(move || {
                            std::thread::sleep(std::time::Duration::from_secs_f64(wait));
                            c.store(true, Ordering::SeqCst);
                        });
                        BOTH_LOSER.with(|b| *b.borrow_mut() = Some(BothLoser { kind: "ipm", rx, cancel: cancel_i, base: Some(base), lim: *lim, win_secs, give_up, t0 }));
                    } else {
                        cancel_i.store(true, Ordering::SeqCst);
                    }
                    return st;
                }
                BothMsg::Ipm(None) => {
                    ipm_failed = true;
                    if let Some(st) = simplex_failed {
                        return st;
                    }
                    continue;
                }
                BothMsg::Ipm(Some((x, duals))) => {
                    crate::phase_timing::mark("race_ipm_crossover_won");
                    user_log!("Root LP: the interior-point method + crossover finished first ({:.2}s)", win_secs);
                    let st = self.adopt_ipm_vertex(&x, duals, lim, debug, t0);
                    if debug {
                        eprintln!("MIP root race (both): ipm_crossover won at {win_secs:.3}s ({st:?}); simplex continues for up to {wait:.3}s");
                    }
                    if st == LpStatus::Optimal && simplex_failed.is_none() {
                        let c = cancel_s.clone();
                        std::thread::spawn(move || {
                            std::thread::sleep(std::time::Duration::from_secs_f64(wait));
                            c.store(true, Ordering::SeqCst);
                        });
                        BOTH_LOSER.with(|b| *b.borrow_mut() = Some(BothLoser { kind: "simplex", rx, cancel: cancel_s, base: None, lim: *lim, win_secs, give_up, t0 }));
                    } else {
                        cancel_s.store(true, Ordering::SeqCst);
                    }
                    self.status = Some(st);
                    return st;
                }
            }
        }
    }

    /// 内点法 + クロスオーバーで単独に解き (このスレッドで、期限は `lim.deadline`)、得られた最適な頂点をこの LP の解として採る
    /// ([`Self::solve_race`] の内点法側と同じ)。二段解法が結論を出せなかった LP (MIP の根) の解き直しに使う。
    pub fn solve_ipm_rescue(&mut self, lim: &SolveLimits) -> LpStatus {
        let t0 = std::time::Instant::now();
        let std = self.std.clone();
        let sc = self.ipm_scale();
        sid::request_duals(true);
        let r = crate::cancel::with_deadline(lim.deadline, || ipm_crossover_run(&std, sc.as_deref()));
        let duals = sid::take_duals();
        let ipm_gap = sid::take_polish_gap();
        sid::request_duals(false);
        let Some(x) = r.filter(|r| r.status == Status::Optimal).and_then(|r| r.x) else {
            return if lim.deadline.is_some_and(|d| std::time::Instant::now() >= d) { LpStatus::TimeLimit } else { LpStatus::Error };
        };
        let st = self.adopt_ipm_vertex(&x, duals, lim, env_str!("ENOMOTO_DEBUG_RACE").is_some(), t0);
        // `ENOMOTO_T_DUAL_TOL_NOISE` (既定 16): クロスオーバーの仕上げが緩めた許容で受け入れた分の差も下界から引く
        if st == LpStatus::Optimal {
            self.polish_gap = self.polish_gap.max(ipm_gap);
        }
        self.status = Some(st);
        st
    }

    /// 内点法 + クロスオーバーの最適な頂点 `x` (標準形の空間) と仕上げの記録 `duals` を、この LP の解として採る。
    fn adopt_ipm_vertex(&mut self, x: &[f64], duals: Option<(Vec<f64>, Vec<Option<usize>>)>, lim: &SolveLimits, debug: bool, t0: std::time::Instant) -> LpStatus {
        let n = self.n;
        let xo: Vec<f64> = (0..n).map(|j| x.get(j).copied().unwrap_or(0.0) + self.shift[j]).collect();
        if let Some((y, bpos)) = duals {
            let bpos_keep = env_str!("ENOMOTO_XO_MIP_SCALE").is_some_and(|v| v != "0").then(|| bpos.clone());
            if self.adopt_basic_solution(&xo, y, &bpos) {
                if debug {
                    eprintln!("MIP root race: ipm_crossover won at {:.3}s, its optimal basis adopted", t0.elapsed().as_secs_f64());
                }
                return LpStatus::Optimal;
            }
            // 試作 `ENOMOTO_XO_MIP_SCALE`: 尺度をそろえた写しの最適基底は元の尺度では丸めで判定に通らないことがある。その基底から
            // warm start で解き直す (最適基底なのでほとんど反復しない)
            let m = self.rows.len();
            let b: Option<Vec<usize>> = bpos_keep.filter(|bp| bp.len() == n + m).and_then(|bp| {
                let mut b = vec![usize::MAX; m];
                for (v, p) in bp.iter().enumerate() {
                    if let Some(p) = *p {
                        if p >= m {
                            return None;
                        }
                        b[p] = v;
                    }
                }
                (!b.contains(&usize::MAX)).then_some(b)
            });
            if let Some(b) = b {
                self.basis = Some(b);
                self.x.copy_from_slice(&xo);
                self.lu = None;
                self.lu_cache = None;
                self.dse_cache = None;
                self.status = None;
                self.clear_memo();
                let it0 = self.iters;
                let st = self.solve_once(lim);
                if debug || env_str!("ENOMOTO_DEBUG_ADOPT").is_some() {
                    eprintln!("MIP root race: ipm_crossover (scaled) basis -> warm re-solve {st:?} in {} iters", self.iters - it0);
                }
                return st;
            }
        }
        // 仕上げの記録が使えない: 頂点で境界の内側にある列 (足りなければスラック) を基底にして warm start で解き直す
        self.warm_from_point(xo, lim, debug, t0)
    }

    /// 元の空間の点 `xo` (長さ `n`) から基底を作って warm start で解き直す: 境界の内側にある列と行のスラックを基底にし
    /// ([`Self::repair_basis`] で数をそろえる)、`xo` を出発の点にする。[`Self::adopt_ipm_vertex`] の仕上げの記録がないときと、
    /// 試作 `ENOMOTO_MIP_ROOTLP_PRESOLVE` (LP の経路 (前処理つき) で解いた最適解からの根の LP、[`Self::solve_from_point`]) で使う。
    fn warm_from_point(&mut self, xo: Vec<f64>, lim: &SolveLimits, debug: bool, t0: std::time::Instant) -> LpStatus {
        let n = self.n;
        let m = self.rows.len();
        let inside = |v: f64, l: f64, u: f64| v > l + 1e-9 * (1.0 + l.abs()) && v < u - 1e-9 * (1.0 + u.abs());
        let mut b: Vec<usize> = (0..n).filter(|&j| inside(xo[j], self.lo[j], self.up[j])).collect();
        for i in 0..m {
            if inside(self.slack_value(i, &xo), 0.0, self.std.ub[n + i]) {
                b.push(n + i);
            }
        }
        if debug && env_str!("ENOMOTO_MIP_ROOTLP_PRESOLVE").is_some() {
            let nc = b.iter().filter(|&&v| v < n).count();
            eprintln!("MIP: ROOTLP_PRESOLVE: point inside its bounds: columns {nc}, slacks {} (rows {m})", b.len() - nc);
        }
        self.basis = Some(b);
        self.repair_basis();
        self.x.copy_from_slice(&xo);
        self.lu = None;
        self.lu_cache = None;
        self.dse_cache = None;
        self.status = None;
        self.clear_memo();
        let it0 = self.iters;
        let st = self.solve_once(lim);
        if debug {
            eprintln!("MIP root race: ipm_crossover won at {:.3}s, no usable basis -> warm re-solve {st:?} in {} iters", t0.elapsed().as_secs_f64(), self.iters - it0);
        }
        st
    }

    /// 試作 `ENOMOTO_MIP_ROOTLP_PRESOLVE` (analysis/highsonly_20261123): 元の空間の点 `xo` (LP の経路で解いた最適解) から基底を作り、
    /// warm start で解き直す ([`Self::warm_from_point`])。長さが合わなければ `None`。
    pub fn solve_from_point(&mut self, xo: &[f64], lim: &SolveLimits) -> Option<LpStatus> {
        if xo.len() != self.n {
            return None;
        }
        let st = self.warm_from_point(xo.to_vec(), lim, true, std::time::Instant::now());
        self.status = Some(st);
        Some(st)
    }

    /// 試作 `ENOMOTO_MIP_ROOTLP_CRASH=1` (analysis/rootlp_20261224): 1 つの行にしか出ない列を、その行の基底に入れた始めの基底を、次の冷えた求解の出発点に置く
    /// (ほかの行はスラック)。固定費用の行 `x <= u y` (y は費用が正で、この行にしか出ない) では LP の最適解で行が張り付いて `y = x / u` になる
    /// ので、HiGHS の LP の前処理が y を代入で消すのと同じ形になる。行の双対 `c_j / a_ij` の符号が行の向きに合う列だけを使い、候補が複数なら
    /// 比の絶対値が最小の列にする (同じ行のほかの候補の被約費用が負にならない)。戻り値は基底に入れた列の数 (0 なら何もしない)
    pub fn crash_singletons(&mut self, after: f64) -> usize {
        let (n, m) = (self.n, self.rows.len());
        let mut cnt = vec![0u32; n];
        for r in self.rows.iter() {
            for &(j, _) in r.iter() {
                cnt[j] = cnt[j].saturating_add(1);
            }
        }
        let mut k = 0;
        let b: Vec<usize> = (0..m)
            .map(|i| {
                let su = self.std.ub[n + i];
                let mut best: Option<(f64, usize)> = None;
                for &(j, a) in self.rows[i].iter() {
                    let c = self.std.c[j];
                    if cnt[j] != 1 || c == 0.0 || a == 0.0 || self.std.lb[j] >= self.std.ub[j] {
                        continue;
                    }
                    // 標準形の行 σ a x + s = b。不等式 (s >= 0 が動ける) は、s を 0 に置いて双対実行可能になる向き (双対 <= 0) だけ
                    let pi = c / (self.sigma[i] * a);
                    if su > 0.0 && pi > 0.0 {
                        continue;
                    }
                    if best.is_none_or(|(v, _)| pi.abs() < v) {
                        best = Some((pi.abs(), j));
                    }
                }
                best.map_or(n + i, |(_, j)| {
                    k += 1;
                    j
                })
            })
            .collect();
        // `after` > 0 (値 `t`): 切り替えると、それまでの手間 W を捨てる。残りの手間も W と同じくらいとみると (どこまで続くか分からない求解の
        // 普通の見積り)、作り直しで見込める減りは 2 W k / m なので、捨てる W を上回る (2 k > m) ときだけ用意する
        if after > 0.0 && 2 * k <= m {
            return 0;
        }
        if k > 0 {
            // 値 `b`: 基底として渡す (冷えた求解の道に入らない、比べ用)
            if rootlp_crash().is_some_and(|v| v.contains('b')) {
                self.set_basis_cols(&b, None);
            } else {
                self.start_basis = Some(b);
                // 作り直しで見込める減りは手間の k / m (当てはまる行の割合) の分とみる。それが `after` に着くのは手間が `after` m / k のとき
                self.start_after = after * m as f64 / k as f64;
            }
        }
        k
    }

    /// 試作 `ENOMOTO_MIP_ROOTLP_PRESOLVE=d` (analysis/highsonly_20261123): 元の空間の最適解 `xo` と元の行の双対 `pi` (LP の符号:
    /// 被約費用 `c - A^T pi`。LP の経路で双対の問題を解いて得たもの) を、この LP の標準形の点 (行は `σ_i` 倍) に直して
    /// クロスオーバーに与え ([`super::crossover::XoOptions::given_point`])、得た最適基底を採る ([`Self::adopt_ipm_vertex`])。
    /// クロスオーバーが失敗したら点だけから始める ([`Self::warm_from_point`])。長さが合わなければ `None`。
    pub fn solve_from_primal_dual(&mut self, xo: &[f64], pi: &[f64], lim: &SolveLimits) -> Option<LpStatus> {
        let n = self.n;
        let m = self.rows.len();
        if xo.len() != n || pi.len() != m {
            return None;
        }
        let t0 = std::time::Instant::now();
        let mut xs = vec![0.0; n + m];
        for j in 0..n {
            xs[j] = (xo[j] - self.shift[j]).clamp(self.std.lb[j], self.std.ub[j]);
        }
        for i in 0..m {
            xs[n + i] = self.slack_value(i, xo).clamp(self.std.lb[n + i], self.std.ub[n + i]);
        }
        // 標準形の行 i は σ_i x (元の行) + s なので、LP の符号の双対は σ_i π_i。クロスオーバーに渡す向き: 診断 `ENOMOTO_T_MIP_ROOTLP_DUAL_SIGN`
        // (既定 1 = LP の符号のまま、-1 = 負にする。neos-873061 では -1 だと非 D の列のほぼすべてが双対実行不能と判定された)
        let sgn = tunable!("ENOMOTO_T_MIP_ROOTLP_DUAL_SIGN", 1.0, f64);
        let y: Vec<f64> = (0..m).map(|i| sgn * self.sigma[i] * pi[i]).collect();
        sid::request_duals(true);
        let r = crate::cancel::with_deadline(lim.deadline, || {
            super::crossover::solve_ipm_crossover_with(&self.std, &super::crossover::XoOptions { given_point: Some((&xs, &y, 0.0)), fill_by_s: 4, ..Default::default() })
        });
        let duals = sid::take_duals();
        sid::request_duals(false);
        let t_xo = t0.elapsed().as_secs_f64();
        let got = r.filter(|r| r.status == Status::Optimal).and_then(|r| r.x);
        eprintln!("MIP: ROOTLP_PRESOLVE=d: crossover from the primal-dual point: {} ({t_xo:.2}s)", if got.is_some() { "optimal" } else { "failed" });
        let it0 = self.iters;
        let st = match got {
            Some(x) => self.adopt_ipm_vertex(&x, duals, lim, true, t0),
            None => self.warm_from_point(xo.to_vec(), lim, true, t0),
        };
        eprintln!("MIP: ROOTLP_PRESOLVE=d: {st:?} after {} more iters ({:.2}s)", self.iters - it0, t0.elapsed().as_secs_f64() - t_xo);
        self.status = Some(st);
        Some(st)
    }

    /// 直前の求解が非有界 (段階 A が `z^1 < 0`、段階 B で実行可能) だったときの切片問題 (論文の式 (8)) の境界を、元の
    /// 空間の (列の下限, 列の上限, 行の下限, 行の上限) で返す。行列は同じ。切片問題の実行可能解 `x^0` と段階 A の傾き
    /// `x^1` (`A x^1 = 0`、目的値を下げる) から `x^0 + M x^1` (M → ∞) が元の問題の実行可能解になるので、切片問題を整数に
    /// 制限した問題が実行可能なら元の整数最適化は非有界、実行不能なら実行不能。
    pub fn intercept_bounds(&self) -> Option<(Vec<f64>, Vec<f64>, Vec<f64>, Vec<f64>)> {
        let (lo, up) = self.intercept.as_ref()?;
        let n = self.n;
        let m = self.rows.len();
        if lo.len() != n + m || up.len() != n + m {
            return None;
        }
        let inf = f64::INFINITY;
        // 構造列: 標準形の値 x' = x - shift
        let col_lo: Vec<f64> = (0..n).map(|j| lo[j].map_or(-inf, |b| b + self.shift[j])).collect();
        let col_up: Vec<f64> = (0..n).map(|j| up[j].map_or(inf, |b| b + self.shift[j])).collect();
        // スラック s_i (σ_i a_i x + s_i = b_i): σ = +1 なら a_i x = 上限 - s、σ = -1 なら a_i x = 下限 + s
        let mut row_lo = vec![-inf; m];
        let mut row_up = vec![inf; m];
        for i in 0..m {
            let (sl, su) = (lo[n + i].unwrap_or(-inf), up[n + i].unwrap_or(inf));
            if self.sigma[i] > 0.0 {
                row_lo[i] = self.row_up[i] - su;
                row_up[i] = self.row_up[i] - sl;
            } else {
                row_lo[i] = self.row_lo[i] + sl;
                row_up[i] = self.row_lo[i] + su;
            }
        }
        Some((col_lo, col_up, row_lo, row_up))
    }

    /// 行 `i` のスラック (標準形の値、`σ_i a_i x + s_i = b_i`) を元の空間の点 `x` から求める。
    fn slack_value(&self, i: usize, x: &[f64]) -> f64 {
        let act: f64 = self.rows[i].iter().map(|&(j, a)| a * x[j]).sum();
        if self.sigma[i] > 0.0 {
            self.row_up[i] - act
        } else {
            act - self.row_lo[i]
        }
    }

    /// 別のスレッドで求めた基底解 (元の空間の点 `x`、標準形の双対 `y`、列ごとの基底位置 `bpos`) を、この LP の最適解と
    /// して採る。大きさが合い、非基底の列が境界にあり、被約費用 `c - Aᵀy` の符号が非基底の列の位置と合う (双対実行可能)
    /// ときだけ採って真を返す。LU と DSE 重みは持たない (次の求解で分解し直す)。
    fn adopt_basic_solution(&mut self, x: &[f64], y: Vec<f64>, bpos: &[Option<usize>]) -> bool {
        let n = self.n;
        let m = self.rows.len();
        // 診断 `ENOMOTO_DEBUG_ADOPT=1` (analysis/rootlp_ipm_fail_20261105.md): 採らなかった理由を stderr に出す
        let dbg = env_str!("ENOMOTO_DEBUG_ADOPT").is_some();
        if y.len() != m || bpos.len() != n + m {
            if dbg {
                eprintln!("ADOPT: size mismatch y={} (m={m}) bpos={} (n+m={})", y.len(), bpos.len(), n + m);
            }
            return false;
        }
        let mut b = vec![usize::MAX; m];
        for (v, p) in bpos.iter().enumerate() {
            if let Some(p) = *p {
                if p >= m || b[p] != usize::MAX {
                    return false;
                }
                b[p] = v;
            }
        }
        if b.iter().any(|&v| v == usize::MAX) {
            if dbg {
                eprintln!("ADOPT: basis positions incomplete");
            }
            return false;
        }
        let tol = 1e-7;
        let row_scale_tol = env_str!("ENOMOTO_MIP_ADOPT_ROW_SCALE").is_some_and(|v| v != "0");
        for v in 0..n + m {
            if bpos[v].is_some() {
                continue;
            }
            // 標準形の値 (平行移動した空間) と境界
            let z = if v < n { x[v] - self.shift[v] } else { self.slack_value(v - n, x) };
            let (l, u) = (self.std.lb[v], self.std.ub[v]);
            // 試作 `ENOMOTO_MIP_ADOPT_ROW_SCALE=1` (既定では使わない。analysis/rootlp_ipm_fail_20261105.md): スラックの値は `x` から行の
            // 活動量を計算し直すので、丸めの誤差は行の項の大きさ `Σ|a_ij x_j|` と右辺に比例する。許容をそれに比例させる
            // (opm2-z10-s4 の根の LP: 右辺・活動量が 1e6 級の行で、最適基底のスラック -5.6e-9 が許容 2e-9 を超えて捨てられ、解き直しに 85 秒)。
            let mag = if v >= n && row_scale_tol {
                let i = v - n;
                self.rows[i].iter().map(|&(j, a)| (a * x[j]).abs()).sum::<f64>().max(self.row_lo[i].abs().min(1e300)).max(if self.row_up[i].is_finite() { self.row_up[i].abs() } else { 0.0 })
            } else {
                0.0
            };
            let at_l = l.is_finite() && (z - l).abs() <= 1e-9 * (1.0 + l.abs().max(mag)) + 1e-9;
            let at_u = u.is_finite() && (z - u).abs() <= 1e-9 * (1.0 + u.abs().max(mag)) + 1e-9;
            let free = !l.is_finite() && !u.is_finite() && z.abs() <= 1e-9;
            if !(at_l || at_u || free) {
                if dbg {
                    eprintln!("ADOPT: nonbasic {v} (n={n}) off its bounds: z={z:e} l={l:e} u={u:e}");
                }
                return false;
            }
            if at_l && at_u {
                continue; // 固定列は被約費用の符号を問わない
            }
            let d = self.std.c[v] - self.std.cols.col(v).iter().map(|&(i, a)| a * y[i]).sum::<f64>();
            let scale = tol * (1.0 + self.std.c[v].abs());
            let ok = if at_l { d >= -scale } else if at_u { d <= scale } else { d.abs() <= scale };
            if !ok {
                if dbg {
                    eprintln!("ADOPT: nonbasic {v} (n={n}) dual infeasible: d={d:e} at_l={at_l} at_u={at_u} tol={scale:e}");
                }
                return false;
            }
        }
        self.x.copy_from_slice(&x[..n]);
        self.y = y;
        self.basis = Some(b);
        self.lu = None;
        self.lu_cache = None;
        self.dse_cache = None;
        self.ray = None;
        self.status = Some(LpStatus::Optimal);
        self.clear_memo();
        true
    }

    fn solve_inner(&mut self, lim: &SolveLimits) -> LpStatus {
        let _noise = self.row_noise.then(sid::RowNoise::on);
        // `ENOMOTO_T_DUAL_TOL_NOISE` (既定 16): この求解の仕上げが緩めた許容で受け入れた分の差 (このスレッドで記録される) を拾う
        sid::take_polish_gap();
        let st = self.solve_inner1(lim);
        let g = sid::take_polish_gap();
        self.polish_gap = if st == LpStatus::Optimal { g } else { 0.0 };
        st
    }

    fn solve_inner1(&mut self, lim: &SolveLimits) -> LpStatus {
        // 試作 `ENOMOTO_MIP_NODECUT_LIVE`・診断 `ENOMOTO_MIP_NODECUT_STAT` ([`set_nodecut_src`])。既定では入れない
        let src = if NC_SRC_ON.with(|c| c.get()) { NC_SRC.with(|c| c.borrow().as_ref().filter(|s| s.cutoff_bits == lim.cutoff.to_bits()).map(|s| (s.f.clone(), s.kind))) } else { None };
        let Some((f, kind)) = src else { return self.solve_inner0(lim) };
        let n = self.n;
        let const_obj: f64 = (0..n).map(|j| self.cost[j] * self.shift[j]).sum();
        let apply = nodecut_live();
        let every = tunable!("ENOMOTO_T_MIP_NODECUT_LIVE_EVERY", 32usize, usize).max(1);
        sid::set_ext_live(Some(sid::ExtLive { f: f.clone(), shift: const_obj, every, apply }));
        let it0 = sid::ext_iterations();
        let st = self.solve_inner0(lim);
        let r = sid::ext_nc_rec();
        sid::set_ext_live(None);
        if nodecut_stat() {
            let it = sid::ext_iterations() - it0;
            let k = 32 * (kind as usize).min(3);
            let end = f().min(lim.cutoff);
            let add = |i: usize, v: u64| NODECUT_STATS[k + i].fetch_add(v, std::sync::atomic::Ordering::Relaxed);
            add(0, 1);
            add(1, it);
            if !lim.cutoff.is_finite() {
                add(20, 1);
            }
            if r.lower_at.is_some() {
                add(11, 1);
            }
            add(24, r.checks as u64);
            add(25, r.inf_checks as u64);
            // 標準形の空間の値を元に戻す (`ExtLive::shift` = const_obj)
            let shadow_hit = r.shadow_hit;
            match st {
                LpStatus::ObjectiveBound => {
                    add(2, 1);
                    add(3, it);
                    if r.lower_at.is_some() {
                        add(12, 1);
                        add(13, it);
                    }
                    if let Some(h) = shadow_hit {
                        add(14, 1);
                        add(15, it.saturating_sub(h as u64));
                    }
                }
                LpStatus::Optimal => {
                    let o = self.objective();
                    add(18, 1);
                    add(19, it);
                    if o >= lim.cutoff {
                        add(4, 1);
                        add(5, it);
                        match r.first_b {
                            None => {
                                add(6, 1);
                                add(7, it);
                            }
                            Some(b) => {
                                if env_str!("ENOMOTO_MIP_NODECUT_TRACE").is_some() {
                                    eprintln!("NODECUT_TRACE: kind {kind} iters {it} first_b {b} checks {} last_check {:?} cutoff {:.10e} obj {:.10e} (std cutoff {:.10e})", r.checks, r.last_check, lim.cutoff, o, lim.cutoff - const_obj);
                                }
                                add(16, it.saturating_sub(b as u64));
                                if r.last_check.is_some_and(|(_, v)| v == f64::NEG_INFINITY) {
                                    add(26, 1);
                                    add(27, it);
                                }
                                if let Some(h) = r.relaxed_hit {
                                    add(28, 1);
                                    add(29, it.saturating_sub(h as u64));
                                }
                                if r.checks == 0 {
                                    add(17, 1);
                                }
                            }
                        }
                    } else if o >= end {
                        add(8, 1);
                        add(9, it);
                        if let Some(h) = shadow_hit {
                            add(10, it.saturating_sub(h as u64));
                        }
                        if r.first_b.is_none() {
                            add(21, 1);
                        }
                    }
                }
                LpStatus::Infeasible => {
                    add(22, 1);
                    add(23, it);
                }
                _ => {}
            }
        }
        st
    }

    fn solve_inner0(&mut self, lim: &SolveLimits) -> LpStatus {
        // `ENOMOTO_MIP_ROOTLP_CRASH=t`: まず今までどおり全スラックから解く。手間が `start_after` に着く前に終われば道筋は今と同じ。
        // 着いても終わらなければ進みを捨てて、始めの基底から解く (呼び手の G5SEQ・同時実行の比べは、合わせた反復で続く)
        if self.start_after > 0.0 && self.basis.is_none() {
            if let Some(b) = self.start_basis.take().filter(|b| b.len() == self.rows.len()) {
                let it0 = self.iters;
                let (st, hit) = crate::cancel::with_lp_work_cap(self.start_after, || self.solve_inner_std(lim));
                if !hit || matches!(st, LpStatus::Optimal | LpStatus::Infeasible | LpStatus::Unbounded | LpStatus::ObjectiveBound) || crate::cancel::is_cancelled() || lim.deadline.is_some_and(|d| std::time::Instant::now() >= d) {
                    return st;
                }
                user_log!("Root LP: restarted from the singleton-column basis after {} iterations (work {:.3e})", self.iters - it0, self.start_after);
                if env_str!("ENOMOTO_MIP_LOG").is_some() {
                    eprintln!("ROOTLP_CRASH fired: restarted from the singleton-column basis after {} iterations ({:.3} tick-s)", self.iters - it0, self.start_after * 1e-9);
                }
                self.basis = None;
                self.resume_nb = None;
                self.basis_nb = None;
                self.start_basis = Some(b);
            }
        }
        self.solve_inner_std(lim)
    }

    fn solve_inner_std(&mut self, lim: &SolveLimits) -> LpStatus {
        let n = self.n;
        // 目的値の定数 (平行移動の分): c·x = c·x' + c·shift
        let const_obj: f64 = (0..n).map(|j| self.cost[j] * self.shift[j]).sum();
        // 被約費用の符号違いを許す判定など (`sid::fast_finish_dual_bad`) が、`c·x'` でなく元の目的値の大きさでも差を測るように
        self.std.off = self.obj_off.map_or_else(Default::default, |o| super::ObjOffset { on: true, cols: Vec::new(), rest: const_obj + o, split: false });
        let ctrl = ExtControl {
            iteration_limit: usize::try_from(lim.iteration_limit).unwrap_or(usize::MAX),
            cutoff: lim.cutoff - const_obj,
            deadline: lim.deadline,
        };
        let opts = LpOptions { distinguish_infeasible_unbounded: true, ..Default::default() };
        let it0 = sid::ext_iterations();
        sid::xprof("between");
        sid::set_ext_control(Some(ctrl));
        // `ENOMOTO_MIP_LP_RESUME` (試作、既定では使わない): 時間・反復の上限で止まった求解の基底・DSE 重み・非基底列の
        // 置き場所を残し、次の求解をそこから始める (続きを解く)。従来は打ち切られた求解の進みを捨て、次の求解は前の最適
        // 基底から単位重みでやり直していた (根のカットのループの「LP を続ける」がやり直しになっていた、
        // analysis/lp_hang_20261021.md)
        let resume_on = env_str!("ENOMOTO_MIP_LP_RESUME").is_some() || FORCE_RESUME_ONCE.with(|c| c.replace(false));
        sid::request_stop_state(resume_on);
        let safebd = safebd_sink().0;
        sid::request_stop_duals(safebd.is_some());
        // `ENOMOTO_MIP_ROOTLP_BDSTOP` ([`RootBd`])。定数の丸めの分だけ打ち切り値を高く (届きにくく) する
        let rootbd = safebd.as_ref().and_then(|s| s.stop.lock().unwrap_or_else(|e| e.into_inner()).clone()).filter(|b| b.dim == (self.rows.len(), n));
        sid::rootbd_enter(rootbd.as_ref().map(|b| sid::RootBdStd { cut: b.cut - const_obj + (n as f64 + 1.0) * f64::EPSILON * (0..n).map(|j| (self.cost[j] * self.shift[j]).abs()).sum::<f64>(), t0: b.t0, id: b.id, every: b.every }), &self.std);
        sid::set_ext_progress(PROGRESS_STOP_ONCE.with(|c| c.take()).map(|(from, window, frac, start)| sid::ExtProgress { from, window, frac, start: start - const_obj }));
        sid::set_fast_reopt(env_str!("ENOMOTO_MIP_NO_FAST_REOPT").is_none());
        sid::request_duals(true);
        sid::request_lu(true);
        sid::request_intercept(true);
        sid::set_price_key(Some(self.price_key));
        let r = match self.basis.clone() {
            Some(b) if b.len() == self.rows.len() => {
                // 同じ基底の LU が手元にあれば渡す (分解を省く)。LU は求解で更新されるので所有権を渡す
                // (状態の保存や `self.lu` と共有中なら複製する)
                self.lu = None;
                match self.lu_cache.take() {
                    // Forrest-Tomlin の更新が積み重なった LU は FTRAN/BTRAN が遅いので、分解し直させる
                    // (主ループの上限 3m に任せると、再分解は減るがノードの処理数はかえって減った)
                    Some(c) if c.basis == b && c.lu.update_count() < tunable!("ENOMOTO_T_MIP_LU_MAX_UPD", 64usize, usize) => {
                        // 診断 `ENOMOTO_MIP_DYNCOUNT` (候補 U): 渡した数と、更新が 32〜63 の数 (数えるだけ)
                        crate::mip::dyncount::inc(crate::mip::dyncount::LU_WARM);
                        if c.lu.update_count() >= 32 {
                            crate::mip::dyncount::inc(crate::mip::dyncount::LU_UPD_32_63);
                        }
                        if env_str!("ENOMOTO_MIP_DEBUG_LP2").is_some() {
                            eprintln!("TSLP2 warm lu upd {}", c.lu.update_count());
                        }
                        let warm_d = env_str!("ENOMOTO_MIP_WARM_D").is_some();
                        let (lu, d) = match Arc::try_unwrap(c) {
                            Ok(c) => (c.lu, c.d),
                            Err(c) => (c.lu.clone(), if warm_d { c.d.clone() } else { None }),
                        };
                        sid::set_warm_lu(Some(Arc::try_unwrap(lu).unwrap_or_else(|lu| (*lu).clone())));
                        // 前回の求解の最終の被約費用は使わない: 主ループが増分で保つ値は求解をまたぐと誤差が積もり
                        // (相対 1e-4 程度)、価格付けしない固定列の値は更新されないので、双対実行可能性の判定を誤る
                        if warm_d {
                            sid::set_warm_d(d);
                        }
                    }
                    Some(c) if c.basis == b => {
                        sid::xcount("n_upd64");
                        // 診断 `ENOMOTO_MIP_DYNCOUNT` (候補 U): 更新が上限以上で渡さなかった数と、そのうち 64〜127 の数
                        crate::mip::dyncount::inc(crate::mip::dyncount::LU_UPD_CAP);
                        if c.lu.update_count() < 128 {
                            crate::mip::dyncount::inc(crate::mip::dyncount::LU_UPD_64_127);
                        }
                        sid::set_warm_lu(None);
                        sb_fresh_arm(&b);
                    }
                    Some(_) => {
                        sid::xcount("n_diffb");
                        sid::set_warm_lu(None);
                        sb_fresh_arm(&b);
                    }
                    None => {
                        sid::xcount("n_nocache");
                        sid::set_warm_lu(None);
                        sb_fresh_arm(&b);
                    }
                }
                // 打ち切られた求解の続き (`resume_nb`) なら止まったときの置き場所、それ以外は前回の解から
                if let Some(h) = self.resume_nb.take() {
                    sid::set_warm_nb(Some(h));
                } else if env_str!("ENOMOTO_MIP_NO_NB_HINT").is_none() {
                    let mut h = self.nb_hint(if self.nb_diag.is_some() || sid::warm_sing_repair() { None } else { Some(&b) });
                    if let Some(p) = self.nb_diag.as_deref_mut() {
                        p.compare(&h, &b, &self.std.lb, &self.std.ub);
                    }
                    // 試作 `ENOMOTO_MIP_BASIS_NB`: 保存した基底の上限・下限の置き場所を重ねる
                    if let Some(w) = self.basis_nb.take() {
                        self.apply_basis_nb(&mut h, &w);
                    }
                    sid::set_warm_nb(Some(h));
                }
                // 前回の最後の DSE 重み (同じ基底のとき)
                if let Some((cb, w)) = self.dse_cache.as_deref() {
                    if *cb == b && w.len() == b.len() {
                        sid::set_warm_dse(Some(w.clone()));
                        sid::set_warm_dse_age(self.dse_age);
                    } else if env_str!("ENOMOTO_MIP_DEBUG_LP").is_some() {
                        eprintln!("TSLP solve: dse_cache basis differs (len {} vs {})", cb.len(), b.len());
                    }
                }
                // 試作 `ENOMOTO_MIP_DSE_COST`: この求解の見込みの手間を置く (厳密な DSE 重みを作り直すかの判断)
                let dc = sid::dse_cost_on();
                if dc {
                    sid::set_dse_cost_hint(self.dc_last_it.filter(|_| self.dc_iters > 0).map(|e| e as f64 * self.dc_ticks / self.dc_iters as f64));
                }
                let dc_t0 = if dc { crate::ticks::total() } else { 0.0 };
                let dc_it0 = sid::ext_iterations();
                let r = if self.back.is_some() { self.solve_from_basis_back(&opts, b) } else { sid::solve_slope_intercept_dual_from_basis(&self.std, &opts, b) };
                if dc {
                    sid::set_dse_cost_hint(None);
                    let it = (sid::ext_iterations() - dc_it0) as u64;
                    let (dec, cost, budget) = sid::take_dse_cost_last();
                    if dec != 0 && sid::dse_cost_log_on() {
                        eprintln!(
                            "DSE_COST ev {} rebuild {:.0} budget {:.0} last_it {:?} it {} ticks {:.0}",
                            if dec == 1 { "skip" } else { "built" },
                            cost,
                            budget,
                            self.dc_last_it,
                            it,
                            crate::ticks::total() - dc_t0
                        );
                    }
                    self.dc_last_it = Some(it);
                    self.dc_ticks += crate::ticks::total() - dc_t0;
                    self.dc_iters += it;
                }
                r
            }
            _ => match self.start_basis.take() {
                Some(b) if b.len() == self.rows.len() => sid::solve_slope_intercept_dual_from_basis(&self.std, &opts, b),
                _ => sid::solve_slope_intercept_dual(&self.std, &opts),
            },
        };
        let rootbd_stopped = sid::rootbd_enter(None, &self.std);
        sid::xprof("wrapper");
        // 解・双対・基底が変わる (非最適で終わっても双対は変わりうる)
        self.clear_memo();
        sid::set_warm_lu(None);
        sid::set_warm_d(None);
        sid::set_warm_nb(None);
        sid::set_warm_dse(None);
        sid::set_warm_dse_age(0);
        let last_dse = sid::take_last_dse();
        let last_dse_age = sid::last_dse_age();
        self.dse_cache = None;
        sid::set_price_key(None);
        let stop = sid::ext_stop();
        sid::set_ext_control(None);
        sid::clear_ext_progress();
        sid::set_fast_reopt(false);
        let duals = sid::take_duals();
        sid::request_duals(false);
        sid::request_stop_duals(false);
        if r.is_some() {
            sid::request_stop_state(false);
        }
        let last_lu = sid::take_last_lu();
        sb_fresh_after();
        let last_d = sid::take_last_d();
        if env_str!("ENOMOTO_MIP_DEBUG_LP2").is_some() {
            eprintln!("TSLP2 r={} st={:?} duals={} last_lu={} last_dse={} stop={stop:?}", r.is_some(), r.as_ref().map(|x| x.status.clone()), duals.is_some(), last_lu.is_some(), last_dse.as_ref().map(|w| w.len()).unwrap_or(0));
        }
        let ray = sid::take_last_ray();
        self.ray = None;
        let intercept = sid::take_intercept();
        sid::request_intercept(false);
        self.intercept = None;
        sid::request_lu(false);
        self.lu_cache = None;
        LAST_CANCELLED.with(|c| c.set(r.is_none() && stop == ExtStop::Cancelled));
        self.iters += sid::ext_iterations() - it0;
        if let Some((k, pit)) = DEL_PENDING.with(|c| c.take()) {
            eprintln!("PRIMAL_DEL_NEXT: {k} rows with a nonbasic slack removed: primal {pit} + next solve {} iterations", sid::ext_iterations() - it0);
        }
        self.lu = None;
        sid::xprof("after");
        match r {
            Some(res) => match res.status {
                Status::Optimal => {
                    let xs = res.x.unwrap_or_default();
                    for j in 0..n {
                        self.x[j] = xs.get(j).copied().unwrap_or(0.0) + self.shift[j];
                    }
                    if let Some((y, bpos)) = duals {
                        self.y = y;
                        let mut b = vec![usize::MAX; self.rows.len()];
                        for (v, p) in bpos.iter().enumerate() {
                            if let Some(p) = *p {
                                if p < b.len() {
                                    b[p] = v;
                                }
                            }
                        }
                        if b.iter().all(|&v| v != usize::MAX) {
                            if let Some(lu) = last_lu {
                                self.lu_cache = Some(Arc::new(LuCache { basis: b.clone(), lu: Arc::new(lu), d: last_d }));
                            }
                            if let Some(w) = last_dse.filter(|w| w.len() == b.len()) {
                                self.dse_cache = Some(Arc::new((b.clone(), w)));
                                self.dse_age = last_dse_age;
                            }
                            self.basis = Some(b);
                            if env_str!("ENOMOTO_MIP_DEBUG_DSE_CHECK").is_some() {
                                self.debug_dse_check(&format!("after solve ({} iters, polish {})", sid::ext_iterations() - it0, sid::ext_polish_iterations()));
                            }
                        }
                    }
                    LpStatus::Optimal
                }
                Status::Infeasible => {
                    if env_str!("ENOMOTO_MIP_DEBUG_LPINF").is_some() {
                        let ok = ray.as_ref().filter(|r| r.len() >= self.rows.len()).map(|r| self.std_farkas_ok(&r[..self.rows.len()]));
                        // 今の行・境界から標準形を作り直して比べる (増分の更新のずれ・同期漏れを見る)
                        let (f, _) = Self::build_std(self.n, &self.rows, &self.row_lo, &self.row_up, &self.cost, &self.lo, &self.up, &self.shift, None);
                        let db = f.b.iter().zip(&self.std.b).enumerate().map(|(i, (a, b))| ((a - b).abs(), i)).fold((0.0f64, 0), |m, v| if v.0 > m.0 { v } else { m });
                        let dl = (0..f.n_total).filter(|&j| f.lb[j] != self.std.lb[j] || f.ub[j] != self.std.ub[j]).count();
                        let fresh_ok = ray.as_ref().filter(|r| r.len() >= self.rows.len()).map(|r| {
                            let mut g = self.std.clone();
                            g.b = f.b.clone();
                            g.lb = f.lb.clone();
                            g.ub = f.ub.clone();
                            let me = std::mem::replace(&mut self.std, g);
                            let ok = self.std_farkas_ok(&r[..self.rows.len()]);
                            self.std = me;
                            ok
                        });
                        eprintln!("LPINF ray: farkas check {ok:?} on the rebuilt std {fresh_ok:?} (warm basis {}); max |b - b_rebuilt| {:.3e} at row {} (b {:.6e}), bound mismatches {dl}, n_rows {} vs {}", self.basis.is_some(), db.0, db.1, self.std.b.get(db.1).copied().unwrap_or(f64::NAN), self.std.n_rows, f.n_rows);
                    }
                    // 標準形の行は元の行に符号 σ を掛けたもの
                    self.ray = ray.filter(|r| r.len() >= self.rows.len()).map(|r| (0..self.rows.len()).map(|i| r[i] * self.sigma[i]).collect());
                    LpStatus::Infeasible
                }
                Status::Unbounded | Status::InfeasibleOrUnbounded => {
                    if res.status == Status::Unbounded {
                        self.intercept = intercept;
                    }
                    LpStatus::Unbounded
                }
                _ => LpStatus::Error,
            },
            None => {
                if resume_on && matches!(stop, ExtStop::TimeLimit | ExtStop::IterationLimit) {
                    if let Some((b, w, h)) = sid::take_stop_state() {
                        let m = self.rows.len();
                        let nt = n + m;
                        let mut seen = vec![false; nt];
                        let ok = b.len() == m && w.len() == m && h.len() == nt && b.iter().all(|&v| v < nt && !std::mem::replace(&mut seen[v], true));
                        if ok {
                            if env_str!("ENOMOTO_MIP_DEBUG_LP").is_some() {
                                let changed = self.basis.as_ref().map_or(m, |ob| b.iter().zip(ob).filter(|(a, c)| a != c).count());
                                eprintln!("TSLP solve: {stop:?}; keeping the basis reached so far ({changed} positions changed) for the next solve");
                            }
                            self.basis = Some(b.clone());
                            self.dse_cache = Some(Arc::new((b, w)));
                            self.dse_age = last_dse_age;
                            self.resume_nb = Some(h);
                        }
                    }
                }
                sid::request_stop_state(false);
                if let Some(sink) = safebd.as_ref().filter(|_| matches!(stop, ExtStop::TimeLimit | ExtStop::IterationLimit)) {
                    let yb = sid::take_bound_duals();
                    // 定数 (列のずらし) の和も丸めの分だけ下げる
                    let cm: f64 = (0..n).map(|j| (self.cost[j] * self.shift[j]).abs()).sum();
                    let lb = self.std_lower_bound_safe(&yb) + const_obj - (n as f64 + 1.0) * f64::EPSILON * cm;
                    if !lb.is_finite() && yb.len() == self.rows.len() && STOP_DUAL.with(|c| c.get()).is_some() {
                        // `self.y` は最後まで解いたときだけ書くので、まだ解き始めの双対
                        let mut r = stop_dual(&self.std, &self.y, &yb);
                        r.relaxed += const_obj;
                        r.mixed += const_obj;
                        stop_dual_set(Some(r));
                    }
                    // `ENOMOTO_MIP_PRUNECHK` の `s` (既定で入): 今の行と境界からも確かめる (標準形の右辺は行の追加・境界の変更で差分で更新した値)
                    let lb = if lb.is_finite() && super::prunechk::stopped_too() {
                        let v = super::prunechk::View { rows: &self.rows, row_lo: &self.row_lo, row_up: &self.row_up, lo: &self.lo, up: &self.up };
                        let y: Vec<f64> = yb.iter().zip(&self.sigma).map(|(y, s)| y * s).collect();
                        super::prunechk::stopped_bound(&v, &self.cost, &y, lb, self.obj_off.unwrap_or(0.0))
                    } else {
                        lb
                    };
                    if env_str!("ENOMOTO_MIP_DEBUG_SAFEBD").is_some() {
                        eprintln!("SAFEBD: {stop:?} after {} iterations; Lagrangian bound {lb:.10e} (duals {})", self.iters, yb.len());
                    }
                    if lb.is_finite() {
                        safebd_record(sink, self.rows.len(), lb, self.rhs_round(&yb));
                        // 根の LP が続いている間だけ合図を立てる (主の側が置き場から外した後は立てない。[`rootbd_set`] と同じ錠の中で見る)
                        if rootbd_stopped {
                            if let Some(RootBd { halt: Some(h), fired, .. }) = &*sink.stop.lock().unwrap_or_else(|e| e.into_inner()) {
                                fired.store(true, std::sync::atomic::Ordering::Release);
                                h.store(true, std::sync::atomic::Ordering::Release);
                            }
                        }
                        // 試作 `ENOMOTO_MIP_SBLPP` (既定は切): 下界を作った y の被約費用を、強分枝の共通の締めに渡す ([`take_stop_rc`])
                        if env_str!("ENOMOTO_MIP_SBLPP").is_some() && yb.len() == self.rows.len() {
                            let d = self.reduced_costs_for(&yb);
                            STOP_RC.with(|c| *c.borrow_mut() = Some((self.rows.len(), lb, d)));
                        }
                    }
                }
                match stop {
                ExtStop::IterationLimit => LpStatus::IterationLimit,
                ExtStop::ObjectiveBound => {
                    // 打ち切ったときの双対 (双対証明に使う)
                    let yb = sid::take_bound_duals();
                    if yb.len() == self.rows.len() {
                        self.y = yb;
                    }
                    LpStatus::ObjectiveBound
                }
                ExtStop::TimeLimit => LpStatus::TimeLimit,
                ExtStop::None | ExtStop::Cancelled => LpStatus::Error,
                }
            }
        }
    }

    /// 基底 `b` からの求解 ([`sid::solve_slope_intercept_dual_from_basis`])。`b` が特異で受け取れなければ、分解できた基底の控え
    /// ([`back`]) を新しい順に試し、どれも使えなければ今までどおり全スラック基底から解く。`b` を受け取れたときの経路は変わらない
    fn solve_from_basis_back(&mut self, opts: &LpOptions, b: Vec<usize>) -> Option<super::SimplexResult> {
        let depth = self.back.as_ref().map_or(0, |k| k.len());
        // 検査 `ENOMOTO_T_MIP_BASIS_BACK_TEST` = k (既定 0 で使わない): 控えのある求解の k 回に 1 回、特異だったことにする (誤答の検査だけに使う)
        let test = match tunable!("ENOMOTO_T_MIP_BASIS_BACK_TEST", 0u64, u64) {
            k if k > 0 && depth > 0 => back::test_tick() % k == 0,
            _ => false,
        };
        sid::arm_warm_sing(depth > 0);
        let mut out = if test { None } else { sid::solve_slope_intercept_dual_from_basis(&self.std, opts, b.clone()) };
        sid::arm_warm_sing(false);
        let mut used = Some(b);
        if sid::take_warm_sing() || test {
            let mut hit = None;
            // 前の求解の LU・被約費用・DSE 重みは `b` のもの
            sid::set_warm_lu(None);
            sid::set_warm_d(None);
            sid::set_warm_dse(None);
            sid::set_warm_dse_age(0);
            for k in 0..depth {
                let Some(c) = self.back.as_ref().and_then(|s| s.basis(k, self.n, &self.rows)) else { continue };
                sid::set_warm_nb(Some(self.nb_hint(None)));
                sid::arm_warm_sing(true);
                out = sid::solve_slope_intercept_dual_from_basis(&self.std, opts, c.clone());
                sid::arm_warm_sing(false);
                if !sid::take_warm_sing() {
                    hit = Some(k);
                    used = Some(c);
                    break;
                }
            }
            if hit.is_none() {
                // 受け取れない基底を今までどおり渡す (全スラック基底から始まる)
                out = sid::solve_slope_intercept_dual_from_basis(&self.std, opts, used.clone().unwrap_or_default());
            }
            back::count(hit);
            if env_str!("ENOMOTO_MIP_LOG").is_some() {
                eprintln!("MIP: BASIS_BACK: singular warm basis ({} rows); {}", self.rows.len(), hit.map_or("no kept basis usable, slack basis".to_string(), |k| format!("continued from kept basis {k}")));
            }
        }
        // 出発の基底を一から分解できたときだけ控える (前の求解の LU を引き継いだ基底は、分解できるか分からない)
        if sid::take_warm_factored() {
            if let (Some(c), Some(s)) = (used, self.back.as_mut()) {
                s.remember(self.n, &c);
            }
        }
        out
    }

    /// 前回の解での非基底列の位置 (標準形の列ごと: -1 下限、+1 上限、0 不明)。
    ///
    /// `basis` を渡すと、スラックが基底にある行は 0 のまま活動量も計らない (warm start が希望を見るのは非基底の列だけ。
    /// 基底の列が非基底に回りうる特異の修復 ([`sid::warm_sing_repair`]) では渡さない)。
    fn nb_hint(&self, basis: Option<&[usize]>) -> Vec<i8> {
        let n = self.n;
        let m = self.rows.len();
        let mut h = vec![0i8; n + m];
        let at = |v: f64, b: f64| b.is_finite() && (v - b).abs() <= 1e-9 * (1.0 + b.abs());
        for j in 0..n {
            let (v, lo, up) = (self.x[j], self.lo[j], self.up[j]);
            h[j] = if at(v, lo) { -1 } else if at(v, up) { 1 } else { 0 };
        }
        // スラック s_i = b_i - σ_i a_i x (元の空間で): 0 なら下限、上限 (範囲行の幅) なら上限
        // 求解の間に誰かが計った活動量があれば使い、なければ要る行だけ同じ式で計る
        const SKIP: i8 = 2;
        for &v in basis.unwrap_or(&[]) {
            if v >= n && v < n + m {
                h[v] = SKIP;
            }
        }
        let acts = if basis.is_some() { self.act_memo.get().map(|a| a.as_slice()) } else { Some(self.row_activities_ref()) };
        for i in 0..m {
            if h[n + i] == SKIP {
                h[n + i] = 0;
                continue;
            }
            let act = match acts {
                Some(a) => a[i],
                None => self.rows[i].iter().map(|&(j, a)| a * self.x[j]).sum(),
            };
            let (l, u) = (self.row_lo[i], self.row_up[i]);
            let sl = if self.sigma[i] > 0.0 { u - act } else { act - l };
            let su = self.std.ub[n + i];
            h[n + i] = if sl.abs() <= 1e-9 * (1.0 + act.abs()) { -1 } else if su.is_finite() && (sl - su).abs() <= 1e-9 * (1.0 + su.abs()) { 1 } else { 0 };
        }
        h
    }

    /// LP の目的値の安全な下界 (c·x − gap、[`Self::polish_gap`])。被約費用の固定・双対の証明など、下界に項を足し引きして
    /// 証明に使う所はこちら (格子に切り上げた [`Self::objective_node`] は LP の下界でなく整数解の下界なので、証明に使えない)
    pub fn objective(&self) -> f64 {
        (0..self.n).map(|j| self.cost[j] * self.x[j]).sum::<f64>() - self.polish_gap
    }

    /// 節点の下界 (刈り・子の下界・節点の選び・擬似費用) に使う目的値: 整数解の c·x の下界。gap が 0 なら c·x ([`Self::objective`] と同じ)。
    /// gap があり目的値の格子があれば (MIP の木の LP、[`Self::set_objective_grid`])、整数解の c·x は格子に乗って l = c·x − gap 以上なので、
    /// l 以上の最小の格子の点 r も整数解の下界。min(c·x, r) を返す (c·x が格子の点ちょうどなら c·x そのもので、受け入れのない求解と
    /// 同じ値。そうでなければ c·x か r で、どちらも r 以下)。格子がなければ l。
    /// 10teams (P58 1T 種 1、analysis/shiftreg_20261223 の 10 節): サブ MIP の節点の下界が 904 でなく 904 − 5e-7 になり、
    /// 節点の選び方が変わって根の RENS が解を見つけず、2.3 秒 → 46.9 秒
    pub fn objective_node(&self) -> f64 {
        let cx = (0..self.n).map(|j| self.cost[j] * self.x[j]).sum::<f64>();
        let g = self.polish_gap;
        if g == 0.0 {
            return cx;
        }
        let l = cx - g;
        if env_str!("ENOMOTO_DEBUG_OBJ_GRID").is_some() {
            eprintln!("OBJ_GRID: cx {cx:.10e} gap {g:.3e} grid {:?} on {}", self.obj_grid.as_ref().map(|v| v.0), self.obj_grid_on);
        }
        if self.obj_grid_on {
            if let Some((s, _)) = self.obj_grid.as_ref() {
                let r = (l / s).ceil() * s;
                if r >= l {
                    return r.min(cx);
                }
            }
        }
        l
    }

    /// テスト用: 仕上げの gap を直接置く ([`Self::objective`]・[`Self::objective_node`] の確かめ)
    #[cfg(test)]
    pub(crate) fn set_polish_gap_for_test(&mut self, g: f64) {
        self.polish_gap = g;
    }

    /// 目的値の格子を与える: 今の費用 c で、整数解 (MIP の木が探す解) の c·x がいつも `step` の倍数になるとき `Some(step)`
    /// (MIP の刈りの刻み `obj_step`、目的の定数は c·x に入らない)。費用を変えると ([`Self::set_costs`]) 同じ費用に戻すまで使わない
    pub fn set_objective_grid(&mut self, step: Option<f64>) {
        self.obj_grid = step.filter(|s| *s > 0.0 && s.is_finite()).map(|s| (s, Arc::from(&self.cost[..])));
        self.obj_grid_on = self.obj_grid.is_some();
    }

    /// 今の基底 (基底列の番号、長さ m。構造列 j < n、スラック n + i)。`None` なら全スラック基底。
    pub fn basis_cols(&self) -> Option<Vec<usize>> {
        self.basis.clone()
    }

    /// 診断用 (`ENOMOTO_MIP_DEBUG_CUT_LP_RESOLVE`): 今の LP (行・境界・費用) から新しい LP を作り、`basis`・今の解 `x`・
    /// `weights` を与えて上限なしで解き直し、反復数を表示する。同じプロセス・同じスレッドで、LP の内部状態 (列の平行移動量、
    /// LU のピボット閾値など) だけを新しくしたときに求解の経路が変わるかを見る (analysis/lp_hang_20261021.md)。
    pub fn resolve_fresh_debug(&self, basis: Option<&[usize]>, weights: Option<&[f64]>) {
        let Some(b) = basis else { return };
        let mut lp = TwoStageLp::new(&self.lo, &self.up, &self.cost, &self.rows, &self.row_lo, &self.row_up);
        lp.set_basis_cols(b, Some(&self.x));
        if let Some(w) = weights.filter(|w| w.len() == b.len()) {
            let pairs: Vec<(u32, f32)> = b.iter().zip(w).map(|(&v, &x)| (v as u32, x as f32)).collect();
            lp.set_dse_vars(&pairs);
        }
        let t0 = std::time::Instant::now();
        let st = lp.solve(&SolveLimits::default());
        eprintln!("TSLP resolve_fresh_debug: {st:?} after {} iters ({:.3}s), obj {:.10e}", lp.total_iterations(), t0.elapsed().as_secs_f64(), lp.objective());
    }

    /// 診断 (`ENOMOTO_MIP_DEBUG_CUT_LP_RESOLVE=v`、analysis/tickscan_20261224 の 3 節): 求解の前に取った状態 `s` に戻し、引き継ぐものを
    /// 1 つずつ外して解き直す (1 回 20 秒まで)。長い求解が、引き継いだどの状態から来るかの切り分け。終わりに呼ぶ前の状態に戻す
    pub fn resolve_variants_debug(&mut self, s: &TwoStageState) {
        let after = self.save_state();
        for v in ["same", "nolu", "same", "f32", "newkey", "x1e-12", "nodse", "nonb", "same"] {
            self.restore_state(s);
            if v.contains("nolu") {
                self.lu = None;
                self.lu_cache = None;
            }
            if v.contains("nodse") {
                self.dse_cache = None;
            }
            // 重みを f32 に丸める・解を 1e-12 だけ揺らす: 道筋がわずかな丸めの違いでどれだけ変わるか
            if v == "f32" {
                if let Some(c) = self.dse_cache.as_mut() {
                    Arc::make_mut(c).1.iter_mut().for_each(|w| *w = *w as f32 as f64);
                }
            }
            if v == "newkey" {
                self.price_key = new_price_key();
            }
            if v == "x1e-12" {
                if let Some(c) = self.dse_cache.as_mut() {
                    Arc::make_mut(c).1.iter_mut().enumerate().for_each(|(i, w)| *w *= 1.0 + 1e-12 * (i % 7) as f64);
                }
            }
            let lu = self.lu_cache.as_ref().map(|c| (Some(&c.basis) == self.basis.as_ref(), c.lu.update_count()));
            let dse = self.dse_cache.as_deref().map(|c| (Some(&c.0) == self.basis.as_ref(), self.dse_age));
            if v.contains("nonb") {
                self.x = vec![0.0; self.n];
            }
            let (it0, t0) = (self.total_iterations(), std::time::Instant::now());
            let st = self.solve(&SolveLimits { deadline: Some(t0 + std::time::Duration::from_secs(20)), ..Default::default() });
            eprintln!("TSLP variant {v} (LU {lu:?}, DSE {dse:?}): {st:?} after {} iters {:.2}s, obj {:.10e}", self.total_iterations() - it0, t0.elapsed().as_secs_f64(), self.objective());
        }
        self.restore_state(&after);
    }

    /// 基底を捨てる (次の求解は基底のない求解になり、[`Self::solve`] の同時実行に入る)。試作 `ENOMOTO_MIP_PROBE_BASIS_GUARD`
    /// (analysis/probe_basis_20261106.md) の切り替え (`x`) で、warm start が反復の上限に当たったときに使う。
    pub fn drop_basis(&mut self) {
        self.basis = None;
        self.lu = None;
        self.lu_cache = None;
        self.dse_cache = None;
        self.resume_nb = None;
        self.basis_nb = None;
        self.status = None;
        self.clear_memo();
    }

    /// 試作 `ENOMOTO_MIP_ROOTLP3` (analysis/rootlp3_20261111.md): 次の求解が warm start する基底 (行の数の大きさ) を持つか
    /// ([`Self::solve`] の `cold` の否定)。
    pub fn has_warm_basis(&self) -> bool {
        matches!(&self.basis, Some(b) if b.len() == self.rows.len())
    }

    /// 同: 今の基底の LU が特異か (warm start が全スラック基底からの解き直しになるか。単体法の `refactorize` と同じ分解)。
    /// 基底がなければ偽。
    pub fn warm_basis_singular(&self) -> bool {
        let Some(b) = self.basis.as_ref().filter(|b| b.len() == self.rows.len()) else { return false };
        let mut pos = vec![None; self.std.n_total];
        for (p, &v) in b.iter().enumerate() {
            if v >= pos.len() || pos[v].is_some() {
                return true;
            }
            pos[v] = Some(p);
        }
        super::basis_kernel::factorize_basis(&self.std, &pos, None).is_none()
    }

    /// [`Self::solve_race`] を基底があっても呼ぶ (試作 `ENOMOTO_MIP_PROBE_BASIS_GUARD` の `r`): 二段解法側は今の基底から warm start、
    /// 内点法 + クロスオーバー側は基底なしで同時に解く。`threads` < 2 なら二段解法だけ。
    pub fn solve_race_warm(&mut self, lim: &SolveLimits, threads: usize) -> LpStatus {
        self.solve_race(lim, threads)
    }

    /// 診断用 (`ENOMOTO_MIP_PROBE_BASIS_DIAG`・試作 `ENOMOTO_MIP_PROBE_BASIS_GUARD`): 今の基底 ([`Self::set_basis`] の後、修復済み) の
    /// 出発の点の性質。基底の LU が特異なら `None`。特異でなければ (主実行不能な基底変数の数, その量の和 (1 + |境界| で割った相対値))。
    /// 非基底の構造列は `col` (渡した列の状態) の側 (Upper なら上限、それ以外は有限な下限、なければ上限、なければ 0)、
    /// 非基底のスラックは下限 0 (行がどちらかの境界) に置く。
    pub fn basis_start_info(&self, col: &[VarStatus]) -> Option<(usize, f64)> {
        let b = self.basis.as_ref()?;
        self.start_info_of_list(b, col)
    }

    /// 試作 `ENOMOTO_MIP_RESTORE_MAP` の `s`: 渡した基底 `bs` (今の LP の行の数に合うもの) を今の境界で置いたときの出発の点の性質
    /// ([`Self::basis_start_info`] と同じ (主実行不能な基底変数の数, 量の和))。LP の状態は変えない。数が合わない・特異なら `None`。
    pub fn basis_start_info_of(&self, bs: &Basis) -> Option<(usize, f64)> {
        let n = self.n;
        let mut list: Vec<usize> = (0..n.min(bs.col.len())).filter(|&j| bs.col[j] == VarStatus::Basic).collect();
        list.extend((0..bs.row.len().min(self.rows.len())).filter(|&i| bs.row[i] == VarStatus::Basic).map(|i| n + i));
        self.start_info_of_list(&list, &bs.col)
    }

    fn start_info_of_list(&self, b: &[usize], col: &[VarStatus]) -> Option<(usize, f64)> {
        let m = self.rows.len();
        if b.len() != m {
            return None;
        }
        let nt = self.std.n_total;
        let mut pos = vec![None; nt];
        for (p, &v) in b.iter().enumerate() {
            pos[v] = Some(p);
        }
        let lu = super::basis_kernel::factorize_basis(&self.std, &pos, None)?;
        let mut rhs = self.std.b.clone();
        for j in 0..nt {
            if pos[j].is_some() {
                continue;
            }
            let (lb, ub) = (self.std.lb[j], self.std.ub[j]);
            let up = j < self.n && col.get(j) == Some(&VarStatus::Upper);
            let v = if up && ub.is_finite() {
                ub
            } else if lb.is_finite() {
                lb
            } else if ub.is_finite() {
                ub
            } else {
                0.0
            };
            if v != 0.0 {
                for &(i, a) in self.std.cols.col(j) {
                    rhs[i] -= a * v;
                }
            }
        }
        let mut xb = vec![0.0; m];
        let mut scratch = vec![0.0; m];
        lu.solve_into(&rhs, &mut scratch, &mut xb);
        let (mut cnt, mut sum) = (0usize, 0.0f64);
        for (&j, &v) in b.iter().zip(&xb) {
            let (lb, ub) = (self.std.lb[j], self.std.ub[j]);
            let d = if v < lb - 1e-7 {
                (lb - v) / (1.0 + lb.abs())
            } else if v > ub + 1e-7 {
                (v - ub) / (1.0 + ub.abs())
            } else {
                0.0
            };
            if d > 0.0 {
                cnt += 1;
                sum += d;
            }
        }
        Some((cnt, sum))
    }

    /// 診断用: 今の基底を分解して、その厳密な DSE 重み (基底位置順、[`super::DseState::from_basis`]) を返す。
    /// 基底がない・特異なら `None`。
    pub fn exact_dse_weights(&self) -> Option<Vec<f64>> {
        let b = self.basis.as_ref()?;
        let m = self.rows.len();
        if b.len() != m {
            return None;
        }
        let mut pos = vec![None; self.n + m];
        for (p, &v) in b.iter().enumerate() {
            pos[v] = Some(p);
        }
        let lu = super::basis_kernel::factorize_basis(&self.std, &pos, None)?;
        Some(super::DseState::from_basis(m, &lu).w)
    }

    /// 診断用 (`ENOMOTO_MIP_DEBUG_DSE_CHECK`): 今の基底について、次の求解に渡す DSE 重みと厳密な重みを比べて表示する
    /// (`tag` は場面)。重みがなければその旨。比が 10 倍以上・1/10 以下の行の数と最大・最小の比、比が最大の 3 行を出す。
    pub fn debug_dse_check(&self, tag: &str) {
        let Some(b) = &self.basis else { return };
        let m = self.rows.len();
        let Some(w) = self.dse_weights() else {
            eprintln!("DSE_CHECK {tag}: rows {m}, no weights to carry");
            return;
        };
        let Some(ex) = self.exact_dse_weights() else {
            eprintln!("DSE_CHECK {tag}: rows {m}, basis singular");
            return;
        };
        let mut ratios: Vec<(f64, usize)> = (0..m).filter(|&i| !w[i].is_nan()).map(|i| (w[i] / ex[i], i)).collect();
        ratios.sort_by(|a, b| a.0.partial_cmp(&b.0).unwrap());
        let k = ratios.len();
        let (over, under) = (ratios.iter().filter(|r| r.0 >= 10.0).count(), ratios.iter().filter(|r| r.0 <= 0.1).count());
        let top: Vec<String> = ratios.iter().rev().take(3).map(|&(r, i)| format!("pos {i} var {} w {:.2e} exact {:.2e} ratio {:.1e}", b[i], w[i], ex[i], r)).collect();
        let bot: Vec<String> = ratios.iter().take(2).map(|&(r, i)| format!("pos {i} var {} w {:.2e} exact {:.2e} ratio {:.1e}", b[i], w[i], ex[i], r)).collect();
        eprintln!("DSE_CHECK {tag}: rows {m} (nan {}), ratio >=10: {over}, <=0.1: {under}, max {:.1e}, min {:.1e} | {} | {}", m - k, ratios.last().map_or(0.0, |r| r.0), ratios.first().map_or(0.0, |r| r.0), top.join("; "), bot.join("; "));
    }

    /// 次の求解に渡す DSE 重み (基底位置順。今の基底のものがなければ `None`)。
    pub fn dse_weights(&self) -> Option<Vec<f64>> {
        match (&self.basis, self.dse_cache.as_deref()) {
            (Some(b), Some((cb, w))) if b == cb && w.len() == b.len() => Some(w.clone()),
            _ => None,
        }
    }

    /// 診断用 (`ENOMOTO_MIP_DEBUG_DUMP_CUT_LP`): 今の LP (行・列の境界・費用、カットの行を含む。最小化形、整数の印なし) を
    /// `<prefix>.mps` (自由 MPS、列 `c<番号>`・行 `r<番号>`) に、出発の基底を `<prefix>.bas` に書き出す。`.bas` は
    /// 1 行目 `n m`、2 行目 基底列の番号 (m 個。空なら全スラック基底)、3 行目 直近の解 `x` (n 個。非基底列の置き場所の希望
    /// [`Self::nb_hint`] の元)、4 行目 次の求解に渡す DSE 重み (基底位置順。引き継ぐ重みがなければ空行)。`basis` を渡せばその基底を書く (求解の前に取り出した出発の基底)。
    /// 読み戻しは `cut_lp_debug` テスト (ENOMOTO) と `analysis/lp_hang_20261021/solve_dump.py` (HiGHS)。
    pub fn dump_lp(&self, prefix: &str, basis: Option<&[usize]>, weights: Option<&[f64]>) -> std::io::Result<()> {
        use std::fmt::Write as _;
        let n = self.n;
        let m = self.rows.len();
        let p = crate::mip::problem::MipProblem::from_rows(self.lo.clone(), self.up.clone(), self.cost.clone(), 0.0, 1.0, vec![false; n], self.rows.to_vec(), self.row_lo.clone(), self.row_up.clone());
        p.write_mps(&format!("{prefix}.mps"))?;
        let mut o = String::new();
        let _ = writeln!(o, "{n} {m}");
        let b: Vec<String> = basis.map(|b| b.to_vec()).or_else(|| self.basis.clone()).unwrap_or_default().iter().map(|v| v.to_string()).collect();
        let _ = writeln!(o, "{}", b.join(" "));
        let xs: Vec<String> = self.x.iter().map(|v| format!("{v:.17e}")).collect();
        let _ = writeln!(o, "{}", xs.join(" "));
        // 4 行目: 次の求解に渡す DSE 重み (基底位置順、[`Self::dse_cache`] が書く基底のものなら。なければ空行)
        let ws: Vec<String> = weights.map(|w| w.to_vec()).or_else(|| self.dse_weights()).unwrap_or_default().iter().map(|v| format!("{v:.17e}")).collect();
        let _ = writeln!(o, "{}", ws.join(" "));
        std::fs::write(format!("{prefix}.bas"), o)
    }

    pub fn col_values(&self) -> Vec<f64> {
        self.x.clone()
    }

    pub fn col_value(&self, j: usize) -> f64 {
        self.x[j]
    }

    pub fn row_activities(&self) -> Vec<f64> {
        self.row_activities_ref().to_vec()
    }

    /// [`Self::row_activities`] の参照 (同じ解で何度呼んでも 1 回だけ計算する)。
    pub fn row_activities_ref(&self) -> &[f64] {
        self.act_memo.get_or_init(|| self.rows.iter().map(|r| r.iter().map(|&(j, a)| a * self.x[j]).sum()).collect())
    }

    /// 被約費用 `c - A^T y` (元の空間。標準形の行の符号を考慮)。
    pub fn reduced_costs(&self) -> Vec<f64> {
        self.reduced_costs_ref().to_vec()
    }

    /// [`Self::reduced_costs`] の参照 (同じ状態で何度呼んでも 1 回だけ計算する)。
    pub fn reduced_costs_ref(&self) -> &[f64] {
        self.rc_memo.get_or_init(|| self.compute_reduced_costs())
    }

    fn compute_reduced_costs(&self) -> Vec<f64> {
        self.reduced_costs_for(&self.y)
    }

    /// 行の乗数 `y` (`self.y` と同じ座標) の被約費用 (`compute_reduced_costs` と同じ式)
    fn reduced_costs_for(&self, y: &[f64]) -> Vec<f64> {
        let mut d = self.cost.clone();
        for (i, r) in self.rows.iter().enumerate() {
            let yi = y.get(i).copied().unwrap_or(0.0) * self.sigma[i];
            if yi != 0.0 && !(self.zero_free() && self.free_row(i)) {
                for &(j, a) in r {
                    d[j] -= yi * a;
                }
            }
        }
        d
    }

    /// 行の双対値 (元の行の向き)。
    pub fn farkas_ray(&self) -> Option<Vec<f64>> {
        let mut r = self.ray.clone();
        if self.zero_free() {
            if let Some(r) = r.as_mut() {
                for (i, v) in r.iter_mut().enumerate().take(self.rows.len()) {
                    if self.free_row(i) {
                        *v = 0.0;
                    }
                }
            }
        }
        r
    }

    pub fn row_duals(&self) -> Vec<f64> {
        (0..self.rows.len()).map(|i| if self.zero_free() && self.free_row(i) { 0.0 } else { self.y.get(i).copied().unwrap_or(0.0) * self.sigma[i] }).collect()
    }

    /// 基底位置 `s` の `e_s^T B^{-1}` を、元の行に掛ける重みとして返す
    /// (`sum_i w_i (a_i x - r_i) = 0` が基底変数 `basic_var(s)` についての tableau 行)。
    /// 試作 `ENOMOTO_MIP_OPTFACE_PARCUTS` (`OPTFACE_MOVE` は 2026-11-18 に削除) (既定では呼ばない。analysis/optface_cuts_20261105.md): 最適な
    /// 今の基底から、被約費用が (許容誤差で) 0 の非基底変数を入れる主単体法の軸の入れ替え (双対退化の向き) を最大 `k` 回行い、
    /// 目的値を変えずに最適面の上の別の最適基底 (頂点) へ移る。比の判定は Harris の 2 段 (主の実行可能性を保つ)。入れる変数は
    /// 候補から最大 `sample` 本を引いて FTRAN し、`mode` で選ぶ: `r` 乱数 (最初に引いた有効な候補)、`f` 分数の値の整数の基底列の
    /// tableau の行を変える数 (α ≠ 0) が多い候補、`d` 動く距離 (構造列の値の変化の和) が大きい候補 (退化でない入れ替えを優先)。
    /// 一度基底から出た変数は入れ直さない (戻りを避ける)。終わったら今の基底と値をこの LP に入れ、warm start で解き直して最適と
    /// 目的値を確かめる (解き直しの反復も返す)。最適でない・基底がない・分解できないなら `None`。
    pub fn optface_move(&mut self, k: usize, sample: usize, mode: char, seed: u64, is_int: &[bool], deadline: Option<std::time::Instant>) -> Option<OptFaceStats> {
        let t0 = std::time::Instant::now();
        if self.status != Some(LpStatus::Optimal) {
            return None;
        }
        let n = self.n;
        let m = self.rows.len();
        let nt = n + m;
        let mut basis = self.basis.clone().filter(|b| b.len() == m)?;
        if self.y.len() != m || self.std.n_total != nt {
            return None;
        }
        let obj0 = self.objective();
        let mut z: Vec<f64> = (0..nt).map(|v| if v < n { self.x[v] - self.shift[v] } else { self.slack_value(v - n, &self.x) }).collect();
        let x_start = z.clone();
        let mut pos: Vec<Option<usize>> = vec![None; nt];
        for (p, &v) in basis.iter().enumerate() {
            pos[v] = Some(p);
        }
        let mut lu = super::basis_kernel::factorize_basis(&self.std, &pos, None)?;
        let (lb, ub, c) = (&self.std.lb, &self.std.ub, &self.std.c);
        let btran = |lu: &super::lu::FtLu, basis: &[usize]| -> Vec<f64> {
            let cb: Vec<f64> = basis.iter().map(|&v| c[v]).collect();
            let mut scratch = vec![0.0; m];
            let mut out = vec![0.0; m];
            lu.solve_transpose_into(&cb, &mut scratch, &mut out);
            out
        };
        let mut y = btran(&lu, &basis);
        let mut rng = seed.wrapping_mul(0x9E37_79B9_7F4A_7C15) | 1;
        let mut next = move || {
            rng ^= rng << 13;
            rng ^= rng >> 7;
            rng ^= rng << 17;
            rng
        };
        let mut tabu = vec![false; nt];
        let mut st = OptFaceStats::default();
        let ptol = 1e-9;
        let frac = |v: usize, zv: f64| -> bool {
            if v >= n || !is_int.get(v).copied().unwrap_or(false) {
                return false;
            }
            let xv = zv + self.shift[v];
            (xv - xv.round()).abs() > 1e-6
        };
        while st.pivots + st.flips < k {
            if deadline.is_some_and(|d| std::time::Instant::now() >= d) || crate::ticks::over() {
                st.stopped = true;
                break;
            }
            // 被約費用 0 の非基底の候補 (向き付き)
            let mut cands: Vec<(usize, f64)> = Vec::new();
            for v in 0..nt {
                if pos[v].is_some() || tabu[v] || lb[v] >= ub[v] {
                    continue;
                }
                let d = c[v] - self.std.cols.col(v).iter().map(|&(i, a)| a * y[i]).sum::<f64>();
                if d.abs() > 1e-9 * (1.0 + c[v].abs()) {
                    continue;
                }
                let at_l = lb[v].is_finite() && (z[v] - lb[v]).abs() <= 1e-9 * (1.0 + lb[v].abs());
                let at_u = ub[v].is_finite() && (z[v] - ub[v]).abs() <= 1e-9 * (1.0 + ub[v].abs());
                let dir = if at_l {
                    1.0
                } else if at_u {
                    -1.0
                } else if !lb[v].is_finite() && !ub[v].is_finite() {
                    if next() & 1 == 0 { 1.0 } else { -1.0 }
                } else {
                    continue;
                };
                cands.push((v, dir));
            }
            if st.pivots + st.flips == 0 {
                st.cands0 = cands.len();
            }
            if cands.is_empty() {
                break;
            }
            // 候補を引いて FTRAN と比の判定
            let s = sample.max(1).min(cands.len());
            for i in 0..s {
                let j = i + (next() as usize) % (cands.len() - i);
                cands.swap(i, j);
            }
            // (候補, 向き, 歩幅 t, 出る位置 (None は境界の入れ替え), α, 点数)
            let mut best: Option<(usize, f64, f64, Option<usize>, Vec<f64>, f64)> = None;
            for &(q, dir) in &cands[..s] {
                let mut rhs = vec![0.0; m];
                for &(i, a) in self.std.cols.col(q).iter() {
                    rhs[i] = a;
                }
                let alpha = lu.solve(&rhs);
                st.ftran += 1;
                // Harris の 1 段目: 許容誤差つきの上限
                let mut tmax = if lb[q].is_finite() && ub[q].is_finite() { ub[q] - lb[q] } else { f64::INFINITY };
                for (p, &a) in alpha.iter().enumerate() {
                    if a.abs() <= ptol {
                        continue;
                    }
                    let v = basis[p];
                    let delta = -dir * a;
                    let lim = if delta < 0.0 {
                        if !lb[v].is_finite() { continue }
                        (z[v] - lb[v] + 1e-9 * (1.0 + lb[v].abs())) / -delta
                    } else {
                        if !ub[v].is_finite() { continue }
                        (ub[v] - z[v] + 1e-9 * (1.0 + ub[v].abs())) / delta
                    };
                    tmax = tmax.min(lim);
                }
                if !tmax.is_finite() {
                    continue; // 最適面の中の半直線 (動かない)
                }
                // 2 段目: 上限以下の中で |α| が最大の行
                let flip = if lb[q].is_finite() && ub[q].is_finite() { ub[q] - lb[q] } else { f64::INFINITY };
                let mut r: Option<usize> = None;
                let mut ra = 0.0;
                let mut t = flip;
                for (p, &a) in alpha.iter().enumerate() {
                    if a.abs() <= ptol {
                        continue;
                    }
                    let v = basis[p];
                    let delta = -dir * a;
                    let lim = if delta < 0.0 {
                        if !lb[v].is_finite() { continue }
                        (z[v] - lb[v]) / -delta
                    } else {
                        if !ub[v].is_finite() { continue }
                        (ub[v] - z[v]) / delta
                    };
                    if lim <= tmax && a.abs() > ra {
                        ra = a.abs();
                        r = Some(p);
                        t = lim.max(0.0);
                    }
                }
                if r.is_some() && flip <= t {
                    r = None;
                    t = flip;
                }
                if r.is_none() && !flip.is_finite() {
                    continue;
                }
                let noise = (next() % 1024) as f64 / 1024.0 * 1e-3;
                let score = match mode {
                    'f' => alpha.iter().enumerate().filter(|&(p, &a)| a.abs() > ptol && Some(p) != r && frac(basis[p], z[basis[p]])).count() as f64 + noise,
                    'd' => {
                        let mv: f64 = alpha.iter().enumerate().filter(|&(p, _)| basis[p] < n).map(|(_, a)| a.abs()).sum::<f64>() + if q < n { 1.0 } else { 0.0 };
                        (t * mv).min(1e12) + if t > 1e-9 { 1e6 } else { 0.0 } + noise
                    }
                    // 試作 `ENOMOTO_MIP_CUTVERT=q` (analysis/cutrobust_20261124): 整数列の分数の度合い Σ min(f, 1 − f) の増え
                    // (入る変数と基底の整数列の値の動きから計算する。増えない入れ替えは選ばず、局所最大で止まる)
                    'q' => {
                        let phi = |v: usize, zv: f64| -> f64 {
                            if v >= n || !is_int.get(v).copied().unwrap_or(false) {
                                return 0.0;
                            }
                            let xv = zv + self.shift[v];
                            let f = xv - xv.floor();
                            if f < 1e-6 || f > 1.0 - 1e-6 { 0.0 } else { f.min(1.0 - f) }
                        };
                        let mut g = phi(q, z[q] + dir * t) - phi(q, z[q]);
                        if t > 0.0 {
                            for (p, &a) in alpha.iter().enumerate() {
                                if a != 0.0 {
                                    let v = basis[p];
                                    g += phi(v, z[v] - dir * a * t) - phi(v, z[v]);
                                }
                            }
                        }
                        g
                    }
                    _ => noise,
                };
                if mode == 'q' && score <= 1e-9 {
                    continue;
                }
                if best.as_ref().is_none_or(|b| score > b.5) {
                    best = Some((q, dir, t, r, alpha, score));
                }
                if mode == 'r' && best.is_some() {
                    break;
                }
            }
            if mode == 'q' && best.is_none() {
                // 分数の度合いを増やす入れ替えがない (局所最大)
                break;
            }
            let Some((q, dir, t, r, alpha, _)) = best else {
                // 引いた候補がどれも動けない: 引いた分を除いて続ける
                for &(q, _) in &cands[..s] {
                    tabu[q] = true;
                }
                st.dead += s;
                continue;
            };
            // 値の更新
            if t > 0.0 {
                z[q] += dir * t;
                for (p, &a) in alpha.iter().enumerate() {
                    if a != 0.0 {
                        let v = basis[p];
                        z[v] -= dir * a * t;
                    }
                }
            }
            match r {
                None => {
                    // 境界の入れ替え (基底は同じ、点が動く)
                    z[q] = if dir > 0.0 { ub[q] } else { lb[q] };
                    st.flips += 1;
                    tabu[q] = true;
                }
                Some(p) => {
                    let v = basis[p];
                    z[v] = if -dir * alpha[p] < 0.0 { lb[v] } else { ub[v] };
                    basis[p] = q;
                    pos[v] = None;
                    pos[q] = Some(p);
                    match super::basis_kernel::factorize_basis(&self.std, &pos, None) {
                        Some(l) => lu = l,
                        None => {
                            // 特異: 戻してやめる
                            basis[p] = v;
                            pos[q] = None;
                            pos[v] = Some(p);
                            st.singular = true;
                            break;
                        }
                    }
                    tabu[v] = true;
                    st.pivots += 1;
                    if t <= 1e-12 {
                        st.degenerate += 1;
                    }
                    y = btran(&lu, &basis);
                }
            }
        }
        // 基底の値を今の LU で計算し直す (誤差を消す): x_B = B^-1 (b - N x_N)
        let mut rhs = self.std.b.clone();
        for v in 0..nt {
            if pos[v].is_none() && z[v] != 0.0 {
                for &(i, a) in self.std.cols.col(v).iter() {
                    rhs[i] -= a * z[v];
                }
            }
        }
        let xb = lu.solve(&rhs);
        for (p, &v) in basis.iter().enumerate() {
            z[v] = xb[p];
        }
        st.moved_cols = (0..n).filter(|&j| (z[j] - x_start[j]).abs() > 1e-7 * (1.0 + x_start[j].abs())).count();
        let b0: crate::fixhash::HashSet<usize> = self.basis.as_ref().unwrap().iter().copied().collect();
        st.basis_diff = basis.iter().filter(|v| !b0.contains(v)).count();
        st.secs_move = t0.elapsed().as_secs_f64();
        if st.pivots + st.flips == 0 {
            return Some(st);
        }
        // この LP に入れて解き直す (最適の確かめ。双対の許容誤差の分だけ数反復かかることがある)
        for j in 0..n {
            self.x[j] = z[j] + self.shift[j];
        }
        self.basis = Some(basis);
        self.lu = None;
        self.lu_cache = None;
        self.dse_cache = None;
        self.status = None;
        self.ray = None;
        self.clear_memo();
        // 確かめの解き直しは移動の期限 (もう過ぎていることがある) ではなく反復の上限で縛る (ふつうは 0〜数反復)
        let it0 = self.iters;
        let stt = self.solve(&SolveLimits { iteration_limit: (1000 + 2 * m) as u64, ..Default::default() });
        st.resolve_iters = self.iters - it0;
        st.obj_diff = self.objective() - obj0;
        st.ok = stt == LpStatus::Optimal && st.obj_diff.abs() <= 1e-7 * obj0.abs().max(1.0);
        st.secs = t0.elapsed().as_secs_f64();
        Some(st)
    }

    /// [`Self::basis_inverse_row`] の非零だけ (行, 値) を返す版。超疎の単位 BTRAN の非零の行の記録をそのまま使うので、
    /// 呼び手は行の全部 (m 個) を回さずに済む (値は密な版とビット一致)。
    pub fn basis_inverse_row_sparse(&mut self, s: usize) -> Vec<(usize, f64)> {
        let mut r = self.basis_inverse_row_sparse_raw(s);
        if self.zero_free() {
            r.retain(|&(i, _)| !self.free_row(i));
        }
        r
    }

    fn basis_inverse_row_sparse_raw(&mut self, s: usize) -> Vec<(usize, f64)> {
        let m = self.rows.len();
        match self.binv_keep_pick(s) {
            Some((mut kr, false)) => {
                kr.sort_unstable_by_key(|e| e.0);
                kr
            }
            Some((kr, true)) => {
                let r = self.basis_inverse_row_sparse_fresh(s);
                binv_keep_compare(&kr, &r, m);
                r
            }
            None => self.basis_inverse_row_sparse_fresh(s),
        }
    }

    fn basis_inverse_row_sparse_fresh(&mut self, s: usize) -> Vec<(usize, f64)> {
        let m = self.rows.len();
        if env_str!("ENOMOTO_MIP_BINV_ROW_DENSE").is_some_and(|v| v != "0") {
            let r = self.basis_inverse_row(s);
            return r.into_iter().enumerate().filter(|&(_, v)| v != 0.0).collect();
        }
        self.binv_ensure_lu();
        let Some(lu) = &self.lu else { return Vec::new() };
        let k = self.basic_var(s);
        let sc = if k >= self.n { -self.sigma[k - self.n] } else { 1.0 };
        let tick0 = lu.synth_tick();
        let r = BINV_ROW_WORK.with(|c| {
            let mut c = c.borrow_mut();
            if c.as_ref().is_none_or(|w| w.0 != m) {
                *c = Some((m, super::lu::UnitBtranWork::new(m), vec![0.0; m], vec![0.0; m]));
            }
            let (_, work, out, et) = c.as_mut().unwrap();
            work.set_density(0.0);
            // 非零だけを返すので、決定的な手間の時計にも超疎の経路の長さ m の固定の分を数えない (`ENOMOTO_DSE_UNIT_TICK` の `b`)
            let _ut = super::lu::UnitTickGuard::new('b');
            lu.solve_transpose_unit_work_sparse(s, out, et, work, None);
            let mut r: Vec<(usize, f64)> = Vec::new();
            match work.nonzero_rows() {
                Some(rows) => {
                    for &i in rows {
                        let v = out[i] * self.sigma[i] / sc;
                        if v != 0.0 {
                            r.push((i, v));
                        }
                    }
                }
                None => {
                    for i in 0..m {
                        let v = out[i] * self.sigma[i] / sc;
                        if v != 0.0 {
                            r.push((i, v));
                        }
                    }
                }
            }
            r
        });
        lu.restore_synth_tick(tick0);
        r
    }

    /// [`Self::basis_inverse_row`] の前段: 今の基底の LU がなければ (最適基底の LU を共有するか) 分解する。
    fn binv_ensure_lu(&mut self) {
        let m = self.rows.len();
        if self.lu.is_none() {
            if let (Some(c), Some(b)) = (&self.lu_cache, &self.basis) {
                if c.basis == *b {
                    self.lu = Some(c.lu.clone());
                }
            }
        }
        if self.lu.is_none() && env_str!("ENOMOTO_MIP_BINV_FACT_LOG").is_some() {
            // 診断 `ENOMOTO_MIP_BINV_FACT_LOG` (既定は切、解き方は変えない。analysis/rootwaste_20261226 の 11 節): tableau 行のために一から分解する訳。
            // 控えの基底と今の基底の長さ・共通の変数の数・控えにだけある変数のうちスラック (列番号 n 以上) の数
            match (&self.lu_cache, &self.basis) {
                (Some(c), Some(b)) => {
                    let cs: crate::fixhash::HashSet<usize> = c.basis.iter().copied().collect();
                    let common = b.iter().filter(|v| cs.contains(v)).count();
                    let bs: crate::fixhash::HashSet<usize> = b.iter().copied().collect();
                    let only_c = c.basis.iter().filter(|v| !bs.contains(v)).count();
                    let only_c_slack = c.basis.iter().filter(|&&v| !bs.contains(&v) && v >= self.n).count();
                    eprintln!("BINV_FACT: m {m}, cache basis {} (n then {}), current basis {}, common {common}, only in the cache {only_c} (slacks {only_c_slack}), only now {}", c.basis.len(), c.lu.dim(), b.len(), b.len() - common);
                }
                (None, Some(b)) => eprintln!("BINV_FACT: m {m}, no cache, current basis {}", b.len()),
                _ => eprintln!("BINV_FACT: m {m}, no basis"),
            }
        }
        if self.lu.is_none() {
            let n_total = self.n + m;
            let mut pos: Vec<Option<usize>> = vec![None; n_total];
            match &self.basis {
                Some(b) => {
                    for (k, &v) in b.iter().enumerate() {
                        pos[v] = Some(k);
                    }
                }
                None => {
                    for i in 0..m {
                        pos[self.n + i] = Some(i);
                    }
                }
            }
            let t_bf = env_str!("ENOMOTO_MIP_BINV_FACT_LOG").is_some().then(std::time::Instant::now);
            self.lu = super::basis_kernel::factorize_basis(&self.std, &pos, None).map(Arc::new);
            if let Some(t) = t_bf {
                eprintln!("BINV_FACT_SECS {:.4} m {m}", t.elapsed().as_secs_f64());
            }
        }
    }

    /// 今の基底の行列 B (列は x の列と、行の活動量 r の列。LP の行 `a_i x − r_i = 0` の向き) の FTRAN・BTRAN。
    /// 試作 `ENOMOTO_MIP_TABSTAGE` の段 2 用 ([`BasisSolver`])。分解できなければ `None`
    pub fn basis_solver(&mut self) -> Option<BasisSolver> {
        self.binv_ensure_lu();
        let m = self.rows.len();
        let lu = self.lu.clone()?;
        let col = (0..m).map(|s| self.basic_var(s)).map(|k| if k >= self.n { -self.sigma[k - self.n] } else { 1.0 }).collect();
        Some(BasisSolver { lu, row: self.sigma[..m].to_vec(), col, w: vec![0.0; m], o: vec![0.0; m] })
    }

    pub fn basis_inverse_row(&mut self, s: usize) -> Vec<f64> {
        let mut r = self.basis_inverse_row_raw(s);
        if self.zero_free() {
            for (i, v) in r.iter_mut().enumerate() {
                if self.free_row(i) {
                    *v = 0.0;
                }
            }
        }
        r
    }

    fn basis_inverse_row_raw(&mut self, s: usize) -> Vec<f64> {
        let m = self.rows.len();
        match self.binv_keep_pick(s) {
            Some((kr, false)) => {
                let mut r = vec![0.0; m];
                for (i, v) in kr {
                    r[i] = v;
                }
                r
            }
            Some((kr, true)) => {
                let r = self.basis_inverse_row_fresh(s);
                let fr: Vec<(usize, f64)> = r.iter().enumerate().filter(|&(_, &v)| v != 0.0).map(|(i, &v)| (i, v)).collect();
                binv_keep_compare(&kr, &fr, m);
                r
            }
            None => self.basis_inverse_row_fresh(s),
        }
    }

    /// [`binv_keep_mode`]: 控えで作った行 (新しい行の番号と値) と、照合だけか (`check`)。使えなければ `None`
    fn binv_keep_pick(&mut self, s: usize) -> Option<(Vec<(usize, f64)>, bool)> {
        let mode = binv_keep_mode()?;
        self.binv_keep.as_ref()?;
        let cache_ok = matches!((&self.lu_cache, &self.basis), (Some(c), Some(b)) if c.basis == *b);
        if mode == '1' && (self.lu.is_some() || cache_ok) {
            return None;
        }
        self.binv_keep_row(s).map(|r| (r, mode == 'c'))
    }

    /// [`binv_keep_mode`] の控え (削除の前の LU) で、基底の位置 `s` の B⁻¹ の行を作り、新しい行の番号に詰める (σ と符号は [`Self::basis_inverse_row`] と同じ)
    fn binv_keep_row(&self, s: usize) -> Option<Vec<(usize, f64)>> {
        let kp = self.binv_keep.as_ref()?;
        let m = self.rows.len();
        if self.basis.as_ref() != Some(&kp.basis) || s >= kp.old_pos.len() || self.sigma.len() < m || kp.basis.len() != m {
            return None;
        }
        let mo = kp.new_row.len();
        let k = self.basic_var(s);
        let sc = if k >= self.n { -self.sigma[k - self.n] } else { 1.0 };
        let lu = &kp.lu;
        let tick0 = lu.synth_tick();
        let (r, lost) = BINV_KEEP_WORK.with(|c| {
            let mut c = c.borrow_mut();
            if c.as_ref().is_none_or(|w| w.0 != mo) {
                *c = Some((mo, super::lu::UnitBtranWork::new(mo), vec![0.0; mo], vec![0.0; mo]));
            }
            let (_, work, out, et) = c.as_mut().unwrap();
            work.set_density(0.0);
            lu.solve_transpose_unit_work_sparse(kp.old_pos[s], out, et, work, None);
            let mut r: Vec<(usize, f64)> = Vec::new();
            let mut lost = 0.0f64;
            let mut take = |i: usize| {
                let v = out[i];
                if v != 0.0 {
                    let ni = kp.new_row[i];
                    if ni == usize::MAX {
                        lost = lost.max(v.abs());
                    } else {
                        r.push((ni, v * self.sigma[ni] / sc));
                    }
                }
            };
            match work.nonzero_rows() {
                Some(rows) => {
                    for &i in rows {
                        take(i);
                    }
                }
                None => {
                    for i in 0..mo {
                        take(i);
                    }
                }
            }
            (r, lost)
        });
        lu.restore_synth_tick(tick0);
        if binv_keep_mode() == Some('c') {
            atomic_max_f64(&BINV_KEEP_CHECK[3], lost);
        }
        Some(r)
    }

    fn basis_inverse_row_fresh(&mut self, s: usize) -> Vec<f64> {
        let m = self.rows.len();
        if self.lu.is_none() {
            // 最適基底の LU を共有する (解くだけなので複製しない)
            if let (Some(c), Some(b)) = (&self.lu_cache, &self.basis) {
                if c.basis == *b {
                    self.lu = Some(c.lu.clone());
                }
            }
        }
        if self.lu.is_none() && env_str!("ENOMOTO_MIP_BINV_FACT_LOG").is_some() {
            // 診断 `ENOMOTO_MIP_BINV_FACT_LOG` (既定は切、解き方は変えない。analysis/rootwaste_20261226 の 11 節): tableau 行のために一から分解する訳。
            // 控えの基底と今の基底の長さ・共通の変数の数・控えにだけある変数のうちスラック (列番号 n 以上) の数
            match (&self.lu_cache, &self.basis) {
                (Some(c), Some(b)) => {
                    let cs: crate::fixhash::HashSet<usize> = c.basis.iter().copied().collect();
                    let common = b.iter().filter(|v| cs.contains(v)).count();
                    let bs: crate::fixhash::HashSet<usize> = b.iter().copied().collect();
                    let only_c = c.basis.iter().filter(|v| !bs.contains(v)).count();
                    let only_c_slack = c.basis.iter().filter(|&&v| !bs.contains(&v) && v >= self.n).count();
                    eprintln!("BINV_FACT: m {m}, cache basis {} (n then {}), current basis {}, common {common}, only in the cache {only_c} (slacks {only_c_slack}), only now {}", c.basis.len(), c.lu.dim(), b.len(), b.len() - common);
                }
                (None, Some(b)) => eprintln!("BINV_FACT: m {m}, no cache, current basis {}", b.len()),
                _ => eprintln!("BINV_FACT: m {m}, no basis"),
            }
        }
        if self.lu.is_none() {
            let n_total = self.n + m;
            let mut pos: Vec<Option<usize>> = vec![None; n_total];
            match &self.basis {
                Some(b) => {
                    for (k, &v) in b.iter().enumerate() {
                        pos[v] = Some(k);
                    }
                }
                None => {
                    for i in 0..m {
                        pos[self.n + i] = Some(i);
                    }
                }
            }
            let t_bf = env_str!("ENOMOTO_MIP_BINV_FACT_LOG").is_some().then(std::time::Instant::now);
            self.lu = super::basis_kernel::factorize_basis(&self.std, &pos, None).map(Arc::new);
            if let Some(t) = t_bf {
                eprintln!("BINV_FACT_SECS {:.4} m {m}", t.elapsed().as_secs_f64());
            }
        }
        let Some(lu) = &self.lu else { return vec![0.0; m] };
        // σ_i a_i x + s_i = b_i で s_i = b_i - σ_i r_i なので、重みは ρ_i σ_i
        // (スラックが基底の行では、基底変数 s_i の係数は 1 で、r_i については -σ_i)
        let k = self.basic_var(s);
        let sc = if k >= self.n { -self.sigma[k - self.n] } else { 1.0 };
        // 既定: 反復の中と同じ超疎の単位 BTRAN (値は密な版とビット一致)。作業領域はスレッドごとに使い回し、LU の決定的演算量
        // カウンタ (双対単体法の再分解の判断が読む) には残さない。`ENOMOTO_MIP_BINV_ROW_DENSE=1` で従来の密な BTRAN
        if env_str!("ENOMOTO_MIP_BINV_ROW_DENSE").is_none_or(|v| v == "0" || v == "check") {
            let tick0 = lu.synth_tick();
            let r = BINV_ROW_WORK.with(|c| {
                let mut c = c.borrow_mut();
                if c.as_ref().is_none_or(|w| w.0 != m) {
                    *c = Some((m, super::lu::UnitBtranWork::new(m), vec![0.0; m], vec![0.0; m]));
                }
                let (_, work, out, et) = c.as_mut().unwrap();
                work.set_density(0.0);
                lu.solve_transpose_unit_work_sparse(s, out, et, work, None);
                let mut r = vec![0.0; m];
                match work.nonzero_rows() {
                    Some(rows) => {
                        for &i in rows {
                            r[i] = out[i] * self.sigma[i] / sc;
                        }
                    }
                    None => {
                        for i in 0..m {
                            r[i] = out[i] * self.sigma[i] / sc;
                        }
                    }
                }
                r
            });
            lu.restore_synth_tick(tick0);
            // 検査 `ENOMOTO_MIP_BINV_ROW_DENSE=check`: 密な版と照合し、ビット一致しない要素の数を数える
            if env_str!("ENOMOTO_MIP_BINV_ROW_DENSE") == Some("check") {
                let mut out = vec![0.0; m];
                let mut scratch = vec![0.0; m];
                lu.solve_transpose_unit(s, &mut scratch, &mut out);
                let bad = (0..m).filter(|&i| (out[i] * self.sigma[i] / sc).to_bits() != r[i].to_bits() && !(r[i] == 0.0 && out[i] == 0.0)).count();
                BINV_ROW_CHECK[0].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                BINV_ROW_CHECK[1].fetch_add(bad as u64, std::sync::atomic::Ordering::Relaxed);
                lu.restore_synth_tick(tick0);
            }
            return r;
        }
        let mut out = vec![0.0; m];
        let mut scratch = vec![0.0; m];
        lu.solve_transpose_unit(s, &mut scratch, &mut out);
        (0..m).map(|i| out[i] * self.sigma[i] / sc).collect()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 係数 2e9 の行で、基底の列が境界を 1 単位破っても「行の右辺の 1e-9 倍の内」として最適を返していた (境界 [6, 6] の列が 5)。
    /// 逸脱は列の単位で測る (`polish_with_true_bounds`、scripts/mip_fuzz_wideint.py の種 2009592)
    #[test]
    fn a_unit_violation_in_a_huge_row_is_not_noise() {
        let mut lp = TwoStageLp::new(&[0.0, 5.0], &[9.0, 7.0], &[-1.0, 1.0], &[vec![(0, 1.0), (1, -2e9)]], &[f64::NEG_INFINITY], &[-9999999996.0]);
        for (j, l, u, x1) in [(0, 0.0, 9.0, 5.0), (0, 9.0, 9.0, 5.0), (1, 6.0, 7.0, 6.0), (1, 6.0, 6.0, 6.0)] {
            lp.set_col_bounds(j, l, u);
            assert_eq!(lp.solve(&SolveLimits::default()), LpStatus::Optimal);
            assert!((lp.x[1] - x1).abs() < 1e-6, "[{l}, {u}] {:?}", lp.x);
        }
    }

    /// 無限の上限を持つ列の下限が 3e16 に置かれて戻っても、標準形の右辺が作り直した値のまま (`refresh_rhs`、fuzz_genlazy 種 988)
    #[test]
    fn rhs_survives_a_huge_column_shift() {
        let inf = f64::INFINITY;
        let rows = vec![vec![(0, -3.3), (1, -2.4)], vec![(0, 1.7), (1, 3.1)], vec![(0, 1.0), (1, -0.7)]];
        let (lo, up) = ([1.3, 0.0], [5.8, inf]);
        let mut lp = TwoStageLp::new(&lo, &up, &[1.0, 1.0], &rows, &[-inf, 2.2, 0.1], &[-46.66897134481797, inf, 7.3]);
        lp.set_col_bounds(1, 3.0481657777618188e16, inf);
        lp.set_col_bounds(1, 0.0, inf);
        lp.set_col_bounds(0, 2.1, 5.8);
        let (f, _) = TwoStageLp::build_std(lp.n, &lp.rows, &lp.row_lo, &lp.row_up, &lp.cost, &lp.lo, &lp.up, &lp.shift, None);
        for (a, b) in f.b.iter().zip(&lp.std.b) {
            assert!((a - b).abs() <= 1e-12 * (1.0 + a.abs()), "{a} {b}");
        }
    }

    /// 節だけの行の上下限 (`ENOMOTO_MIP_BRROW`): 置いた LP は初めから作った LP と同じ値、行の追加・削除をまたいで残り、外せば元の標準形に戻る
    #[test]
    fn node_row_bounds_match_a_fresh_lp_and_undo() {
        let inf = f64::INFINITY;
        let rows = vec![vec![(0, 2.0), (1, 4.0), (2, 2.0)], vec![(0, 1.0), (1, 1.0)], vec![(1, 3.0), (2, 1.0)]];
        let (lo, up, cost) = ([1.0, 0.0, -2.0], [5.0, 4.0, 6.0], [-3.0, -5.0, -1.0]);
        // (下限だけの行・上限だけの行・両側の行)
        let (rl, ru) = ([-2.0, -inf, 1.0], [inf, 6.0, 11.0]);
        let lim = SolveLimits::default();
        let val = |rl: &[f64], ru: &[f64], c: &[f64]| {
            let mut f = TwoStageLp::new(&lo, &up, c, &rows, rl, ru);
            (f.solve(&lim), f.objective())
        };
        for sg in [1.0, -1.0] {
            let cost = cost.map(|v| v * sg);
            let mut lp = TwoStageLp::new(&lo, &up, &cost, &rows, &rl, &ru);
            lp.set_row_units(Arc::new(vec![2.0, 1.0, 1.0]));
            assert_eq!(lp.solve(&lim), LpStatus::Optimal);
            let base = (lp.std.b.clone(), lp.std.lb.clone(), lp.std.ub.clone(), lp.sigma.clone());
            let st = lp.save_state();
            for (i, l, u) in [(0usize, -inf, 7.0), (0, 3.0, 5.0), (1, 3.0, inf), (1, -inf, 4.0), (2, 2.0, 8.0)] {
                lp.set_col_bounds(3 + i, l, u);
                assert!(lp.has_node_rows());
                assert_eq!(lp.row_bounds(i), (rl[i], ru[i]));
                let g = [2.0, 1.0, 1.0][i];
                let (mut l2, mut u2) = (rl, ru);
                l2[i] = l2[i].max(g * l);
                u2[i] = u2[i].min(g * u);
                assert_eq!(lp.row_bounds_node(i), (l2[i], u2[i]));
                let (s, z) = val(&l2, &u2, &cost);
                assert_eq!(lp.solve(&lim), s);
                assert!(s != LpStatus::Optimal || (lp.objective() - z).abs() < 1e-7, "row {i}: {} {z}", lp.objective());
                // 行を足して外しても残る
                lp.add_rows(&[(vec![(0, 1.0), (2, 1.0)], -inf, 100.0)]);
                assert_eq!(lp.row_bounds_node(i), (l2[i], u2[i]));
                assert_eq!(lp.sigma[..3], base.3[..]);
                lp.delete_rows(&[false, false, false, true]);
                assert_eq!(lp.solve(&lim), s);
                assert!(s != LpStatus::Optimal || (lp.objective() - z).abs() < 1e-7);
                let inner = lp.save_state();
                lp.restore_state(&st);
                assert!(!lp.has_node_rows());
                assert_eq!((&lp.std.b, &lp.std.lb, &lp.std.ub, &lp.sigma), (&base.0, &base.1, &base.2, &base.3));
                lp.restore_state(&inner);
                assert_eq!(lp.row_bounds_node(i), (l2[i], u2[i]));
                lp.set_col_bounds(3 + i, -inf, inf);
                assert_eq!((&lp.std.b, &lp.std.ub), (&base.0, &base.2));
            }
        }
    }

    /// 書き出したカットの LP (`ENOMOTO_MIP_DEBUG_DUMP_CUT_LP`) をここだけで解き直す道具 (検査ではない。analysis/tickscan_20261224 の 3 節):
    /// `ENOMOTO_REPLAY_LP=<.mps/.bas の前の部分>`、`ENOMOTO_REPLAY_MODE` = `warm` (書き出した基底・重み)・`warm:<e>/<種>` (重みを相対 1e-e で揺らす)・`nodse` (重みなし)・`slack` (全スラック基底)、
    /// `ENOMOTO_REPLAY_FROM` = 進みの判定を始める反復 (`k`、窓は `k / 4`。0 で付けない)
    #[test]
    #[ignore]
    fn replay_cut_lp() {
        let Ok(prefix) = std::env::var("ENOMOTO_REPLAY_LP") else { return };
        let mode = std::env::var("ENOMOTO_REPLAY_MODE").unwrap_or("warm".into());
        let from: usize = std::env::var("ENOMOTO_REPLAY_FROM").ok().and_then(|v| v.parse().ok()).unwrap_or(0);
        let d = crate::mps::parse_mps(&std::fs::read_to_string(format!("{prefix}.mps")).unwrap()).unwrap();
        let s = std::fs::read_to_string(format!("{prefix}.bas")).unwrap();
        let l: Vec<&str> = s.lines().collect();
        let nums = |k: usize| -> Vec<f64> { l.get(k).map_or(Vec::new(), |t| t.split_whitespace().map(|v| v.parse().unwrap()).collect()) };
        let b: Vec<usize> = nums(1).iter().map(|&v| v as usize).collect();
        let (x, w) = (nums(2), nums(3));
        let n = d.cost.len();
        assert_eq!(b.len(), d.rows.len());
        let mut lp = TwoStageLp::new(&d.col_lb, &d.col_ub, &d.cost, &(0..d.rows.len()).map(|i| d.rows.row(i).collect()).collect::<Vec<_>>(), &d.row_lo, &d.row_hi);
        if mode == "slack" {
            lp.set_basis_cols(&(n..n + b.len()).collect::<Vec<_>>(), Some(&vec![0.0; n]));
        } else {
            lp.set_basis_cols(&b, Some(&x));
            // 根のカットのループと同じく、前の重みを f64 のまま渡す (`warm:<e>` なら重みを相対 1e-e の大きさで揺らす)
            if let Some(e) = mode.strip_prefix("warm").filter(|_| w.len() == b.len()) {
                sid::WARM_DSE_ON.store(true, std::sync::atomic::Ordering::Relaxed);
                let (k, h) = e.trim_start_matches(':').split_once('/').map_or((0.0, 0), |(a, b)| (10f64.powi(-a.parse::<i32>().unwrap()), b.parse::<u64>().unwrap()));
                let w = w.iter().enumerate().map(|(i, v)| v * (1.0 + k * ((i as u64 * 7919 + h * 104729) % 1000) as f64 / 1000.0)).collect();
                lp.dse_cache = Some(Arc::new((b.clone(), w)));
                lp.dse_age = u64::MAX;
            }
        }
        if from > 0 {
            PROGRESS_STOP_ONCE.with(|c| c.set(Some((from, (from / 4).max(1), 0.0, 0.0))));
        }
        let t = std::time::Instant::now();
        let st = lp.solve(&SolveLimits { deadline: Some(t + std::time::Duration::from_secs(60)), ..Default::default() });
        eprintln!("REPLAY {mode}: {st:?} after {} iters {:.2}s, obj {:.10e}", lp.total_iterations(), t.elapsed().as_secs_f64(), lp.objective());
    }

    #[test]
    fn small_lp_and_bound_change() {
        // min -x - y  s.t. x + 2y <= 4, 3x + y <= 6, x, y in [0, 10]
        let mut lp = TwoStageLp::new(&[0.0, 0.0], &[10.0, 10.0], &[-1.0, -1.0], &[vec![(0, 1.0), (1, 2.0)], vec![(0, 3.0), (1, 1.0)]], &[f64::NEG_INFINITY; 2], &[4.0, 6.0]);
        assert_eq!(lp.solve(&SolveLimits::default()), LpStatus::Optimal);
        assert!((lp.objective() - (-2.8)).abs() < 1e-9, "{}", lp.objective());
        lp.set_col_bounds(0, 0.0, 1.0);
        assert_eq!(lp.solve(&SolveLimits::default()), LpStatus::Optimal);
        assert!((lp.objective() - (-2.5)).abs() < 1e-9, "{}", lp.objective());
        lp.set_col_bounds(0, 3.0, 10.0);
        assert_eq!(lp.solve(&SolveLimits::default()), LpStatus::Infeasible);
    }

    #[test]
    fn optface_move_keeps_objective() {
        // min -x - y  s.t. x + y <= 4, x, y in [0, 3]: 最適面は (1, 3)-(3, 1) の線分 (双対退化)。最適面の上を動いて
        // 目的値 -4 のまま別の頂点に移る
        let mut lp = TwoStageLp::new(&[0.0, 0.0], &[3.0, 3.0], &[-1.0, -1.0], &[vec![(0, 1.0), (1, 1.0)]], &[f64::NEG_INFINITY], &[4.0]);
        assert_eq!(lp.solve(&SolveLimits::default()), LpStatus::Optimal);
        let x0 = lp.col_values();
        for mode in ['f', 'd', 'r'] {
            let mut alt = lp.clone();
            let st = alt.optface_move(10, 4, mode, 1, &[true, true], None).expect("optimal basis");
            assert!(st.cands0 >= 1, "{st:?}");
            assert!(st.ok, "{st:?}");
            assert!((alt.objective() - (-4.0)).abs() < 1e-9, "{}", alt.objective());
            let x = alt.col_values();
            assert!(x[0] + x[1] <= 4.0 + 1e-9 && x.iter().all(|&v| (-1e-9..=3.0 + 1e-9).contains(&v)), "{x:?}");
            assert!(st.pivots + st.flips >= 1 && (x[0] - x0[0]).abs() > 1e-6, "mode {mode}: {st:?} {x0:?} -> {x:?}");
        }
    }

    #[test]
    fn interior_point_and_crossover_vertex() {
        // min -x - y  s.t. x + y <= 4, x, y in [0, 3]: 最適面は (1, 3)-(3, 1) の線分。内点法の点はその内側、
        // 押し出しの頂点は実行可能な頂点
        let lp = TwoStageLp::new(&[0.0, 0.0], &[3.0, 3.0], &[-1.0, -1.0], &[vec![(0, 1.0), (1, 1.0)]], &[f64::NEG_INFINITY], &[4.0]);
        let far = std::time::Instant::now() + std::time::Duration::from_secs(60);
        let ip = lp.interior_point(false, true, far).expect("interior point");
        assert!((ip.x[0] + ip.x[1] - 4.0).abs() < 1e-5, "{:?}", ip.x);
        assert!(ip.x[0] > 1.0 + 1e-3 && ip.x[0] < 3.0 - 1e-3, "not interior to the optimal face: {:?}", ip.x);
        let (b, xv) = ip.vertex.expect("vertex");
        assert_eq!(b.len(), 1);
        let xv = xv.expect("primal feasible vertex");
        assert!(xv[0] + xv[1] <= 4.0 + 1e-9 && xv.iter().all(|&v| (-1e-9..=3.0 + 1e-9).contains(&v)), "{xv:?}");
        // 費用 0: 実行可能領域の中心付近
        let ac = lp.interior_point(true, false, far).expect("analytic center");
        assert!(ac.x[0] + ac.x[1] < 4.0 - 1e-3 && ac.x.iter().all(|&v| v > 1e-3 && v < 3.0 - 1e-3), "{:?}", ac.x);
    }

    /// `ENOMOTO_T_DUAL_TOL_NOISE` (既定 16) の gap と目的値の格子 ([`TwoStageLp::set_objective_grid`]): c·x − gap を格子の点に切り上げ、
    /// c·x を越えない。格子がない・費用を変えたときは c·x − gap のまま。gap が 0 なら c·x
    #[test]
    fn objective_grid_rounds_polished_bound() {
        // min -x - y  s.t. x + 2y <= 4, 3x + y <= 6: 最適値 -2.8 (格子 1 の点でない)。費用を整数にした問題で確かめる
        let mut lp = TwoStageLp::new(&[0.0, 0.0], &[3.0, 3.0], &[-1.0, -1.0], &[vec![(0, 1.0), (1, 1.0)]], &[f64::NEG_INFINITY], &[4.0]);
        assert_eq!(lp.solve(&SolveLimits::default()), LpStatus::Optimal);
        assert_eq!(lp.objective_node(), -4.0);
        // 格子なし: c·x − gap (objective と objective_node で同じ)
        lp.polish_gap = 5e-7;
        assert_eq!(lp.objective_node(), -4.0 - 5e-7);
        assert_eq!(lp.objective(), -4.0 - 5e-7);
        // 格子 1: c·x が格子の点ちょうどなら c·x
        lp.set_objective_grid(Some(1.0));
        assert_eq!(lp.objective_node(), -4.0);
        // 証明に使う objective は格子があっても切り上げない
        assert_eq!(lp.objective(), -4.0 - 5e-7);
        // 格子 3: −4 − 5e-7 以上の最小の点は −3 で c·x を越えるので c·x
        lp.set_objective_grid(Some(3.0));
        assert_eq!(lp.objective_node(), -4.0);
        // gap が格子の点を跨ぐ (c·x = −4、l = −4.6、格子 0.5): −4.5
        lp.polish_gap = 0.6;
        lp.set_objective_grid(Some(0.5));
        assert_eq!(lp.objective_node(), -4.5);
        // 費用を変えると使わない。元の費用に戻すとまた使う
        let c0 = lp.costs();
        lp.set_costs(&[-1.0, -2.0]);
        lp.x = vec![1.0, 3.0];
        lp.polish_gap = 0.6;
        assert!((lp.objective_node() - (-7.6)).abs() < 1e-12, "{}", lp.objective_node());
        lp.set_costs(&c0);
        lp.x = vec![1.0, 3.0];
        lp.polish_gap = 0.6;
        assert_eq!(lp.objective_node(), -4.5);
        // gap 0 なら c·x
        lp.polish_gap = 0.0;
        assert_eq!(lp.objective_node(), -4.0);
    }

    #[test]
    fn warm_start_from_dual_infeasible_basis() {
        // min -x - 2y  s.t. x + y <= 4, x, y in [0, 3]。基底 {x} (y、スラックは非基底) は被約費用
        // d_y = -2 - (-1) = -1 < 0 で双対実行可能でない。そこから始めても最適値 -7 (x = 1, y = 3) に達する
        let mut lp = TwoStageLp::new(&[0.0, 0.0], &[3.0, 3.0], &[-1.0, -2.0], &[vec![(0, 1.0), (1, 1.0)]], &[f64::NEG_INFINITY], &[4.0]);
        lp.set_basis_cols(&[0], Some(&[3.0, 0.0]));
        assert_eq!(lp.solve(&SolveLimits::default()), LpStatus::Optimal);
        assert!((lp.objective() - (-7.0)).abs() < 1e-9, "{}", lp.objective());
    }

    fn xorshift() -> impl FnMut() -> f64 {
        let mut st = 0x9e37_79b9_7f4a_7c15u64;
        move || {
            st ^= st << 13;
            st ^= st >> 7;
            st ^= st << 17;
            (st >> 11) as f64 / (1u64 << 53) as f64
        }
    }

    /// 実行可能な乱数の LP
    fn random_lp(rnd: &mut impl FnMut() -> f64) -> TwoStageLp {
        let n = 5 + (rnd() * 40.0) as usize;
        let m = 3 + (rnd() * 30.0) as usize;
        let mut lo = vec![0.0; n];
        let mut up = vec![0.0; n];
        let mut x0 = vec![0.0; n];
        for j in 0..n {
            let r = rnd();
            let a = (rnd() * 20.0 - 10.0).round();
            let w = (1.0 + rnd() * 10.0).round();
            // 箱型が多め、片側が無限・自由も混ぜる
            let (l, u) = if r < 0.6 { (a, a + w) } else if r < 0.75 { (a, f64::INFINITY) } else if r < 0.9 { (f64::NEG_INFINITY, a) } else { (f64::NEG_INFINITY, f64::INFINITY) };
            lo[j] = l;
            up[j] = u;
            x0[j] = if l.is_finite() && u.is_finite() { l + rnd() * (u - l) } else if l.is_finite() { l + rnd() * 5.0 } else if u.is_finite() { u - rnd() * 5.0 } else { rnd() * 10.0 - 5.0 };
        }
        let cost: Vec<f64> = (0..n).map(|_| (rnd() * 20.0 - 10.0).round() * if rnd() < 0.3 { 0.37 } else { 1.0 }).collect();
        let mut rows = Vec::with_capacity(m);
        let (mut rlo, mut rup) = (vec![0.0; m], vec![0.0; m]);
        for i in 0..m {
            let mut r: Vec<(usize, f64)> = Vec::new();
            for j in 0..n {
                if rnd() < 0.3 {
                    r.push((j, (rnd() * 10.0 - 5.0).round().max(-5.0) + if rnd() < 0.2 { 0.5 } else { 0.0 }));
                }
            }
            r.retain(|&(_, a)| a != 0.0);
            if r.is_empty() {
                r.push(((rnd() * n as f64) as usize % n, 1.0));
            }
            let act: f64 = r.iter().map(|&(j, a)| a * x0[j]).sum();
            let k = rnd();
            // 等式・片側・範囲 (x0 で実行可能)
            (rlo[i], rup[i]) = if k < 0.3 { (act, act) } else if k < 0.6 { (f64::NEG_INFINITY, act + rnd() * 3.0) } else if k < 0.85 { (act - rnd() * 3.0, f64::INFINITY) } else { (act - rnd() * 2.0, act + rnd() * 2.0) };
            rows.push(r);
        }
        TwoStageLp::new(&lo, &up, &cost, &rows, &rlo, &rup)
    }

    /// `ENOMOTO_MIP_ROOTLP_SAFEBD` の確かめ (fuzz): 乱数の LP を反復の上限で途中で止め、止めたときの双対からの下界
    /// ([`safebd_begin`]・[`safebd_end`]) が最後まで解いた最適値を越えないこと。`ENOMOTO_SAFEBD_FUZZ_N` で問題の数を変える (既定 300)
    #[test]
    fn safebd_fuzz_bound_below_optimum() {
        let count: u64 = std::env::var("ENOMOTO_SAFEBD_FUZZ_N").ok().and_then(|v| v.parse().ok()).unwrap_or(300);
        let mut rnd = xorshift();
        let (mut solved, mut finite, mut checks) = (0usize, 0usize, 0usize);
        let mut worst = f64::NEG_INFINITY;
        for _ in 0..count {
            let base = random_lp(&mut rnd);
            let (n, m) = (base.n, base.rows.len());
            let mut full = base.clone();
            if full.solve(&SolveLimits::default()) != LpStatus::Optimal {
                continue;
            }
            solved += 1;
            let z = full.objective();
            let iters = full.total_iterations().max(1);
            for k in 1..iters {
                let mut lp = base.clone();
                safebd_begin();
                let st = lp.solve(&SolveLimits { iteration_limit: k, ..Default::default() });
                let lb = safebd_end();
                if st == LpStatus::Optimal {
                    continue;
                }
                checks += 1;
                if let Some((mm, v, _)) = lb {
                    assert_eq!(mm, m);
                    finite += 1;
                    assert!(v <= z + 1e-9 * (1.0 + z.abs()), "bound {v:.12e} above the optimum {z:.12e} (n {n}, m {m}, cap {k})");
                    worst = worst.max(v - z);
                }
            }
        }
        eprintln!("SAFEBD fuzz: LPs solved {solved}, interrupted solves {checks}, finite bounds {finite}, max (bound - optimum) {worst:.3e}");
        assert!(solved > 0 && checks > 0);
    }

    /// `ENOMOTO_MIP_ROOTLP_BDSTOP` ([`RootBd`]) の確かめ (fuzz): 最適値以下の打ち切り値では、止まったら記録した下界が打ち切り値以上・最適値以下で、相手を
    /// 止める合図が立つ。最適値より上の打ち切り値・大きさの違う LP では止まらず最後まで解ける。止まった LP は続きを解けば同じ最適値になる
    #[test]
    fn rootbd_fuzz_stops_only_when_proven() {
        let mut rnd = xorshift();
        let (mut stopped, mut above) = (0usize, 0usize);
        for _ in 0..300 {
            let base = random_lp(&mut rnd);
            let mut full = base.clone();
            if full.solve(&SolveLimits::default()) != LpStatus::Optimal {
                continue;
            }
            let z = full.objective();
            let e = 1e-7 * (1.0 + z.abs());
            for (cut, dm) in [(z - (0.01 + rnd()) * (1.0 + z.abs()), 0), (z - 10.0 * e, 0), (z + 10.0 * e, 0), (z - 1.0 - z.abs(), 1)] {
                let (halt, fired) = (Arc::new(std::sync::atomic::AtomicBool::new(false)), Arc::new(std::sync::atomic::AtomicBool::new(false)));
                let mut lp = base.clone();
                safebd_begin();
                rootbd_set(Some(RootBd { cut, t0: std::time::Instant::now(), id: 0, every: 0, dim: (base.rows.len() + dm, base.n), halt: Some(halt.clone()), fired: fired.clone() }));
                let st = lp.solve(&SolveLimits::default());
                rootbd_set(None);
                let lb = safebd_end();
                let on = halt.load(std::sync::atomic::Ordering::Relaxed);
                assert_eq!(on, fired.load(std::sync::atomic::Ordering::Relaxed));
                if st == LpStatus::TimeLimit {
                    assert!(cut < z && dm == 0 && on, "stopped with the cutoff {cut:.12e}, optimum {z:.12e}");
                    let v = lb.unwrap().1;
                    assert!(v >= cut - 0.01 * e && v <= z + 0.01 * e, "bound {v:.12e} cutoff {cut:.12e} optimum {z:.12e}");
                    stopped += 1;
                    assert_eq!(lp.solve(&SolveLimits::default()), LpStatus::Optimal);
                } else {
                    assert!(st == LpStatus::Optimal && !on);
                    above += 1;
                }
                assert!((lp.objective() - z).abs() <= e, "{} vs {z}", lp.objective());
            }
        }
        eprintln!("ROOTBD fuzz: stopped {stopped}, solved to the end {above}");
        assert!(stopped > 100 && above > 100);
    }
}

/// 試作 `ENOMOTO_MIP_NODECUT_LIVE`・診断 `ENOMOTO_MIP_NODECUT_STAT` (analysis/nodecutoff_20261106.md) の打ち切り値の読み直し口。
/// 分枝限定法が `limits()` で入れ、打ち切り値 (`SolveLimits::cutoff`) がビット単位で同じ求解だけが使う
/// (サブ MIP など、別の求解の値を取り違えないため)。`kind` は 0 = ノードの LP、1 = 強分枝の子、2 = 潜り、3 = その他
pub(crate) struct NodecutSrc {
    pub cutoff_bits: u64,
    pub f: std::rc::Rc<dyn Fn() -> f64>,
    pub kind: u8,
}

thread_local! {
    static NC_SRC_ON: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    static NC_SRC: std::cell::RefCell<Option<NodecutSrc>> = const { std::cell::RefCell::new(None) };
}

/// [`NodecutSrc`] を入れる (`None` で外す)。
pub(crate) fn set_nodecut_src(s: Option<NodecutSrc>) {
    NC_SRC_ON.with(|c| c.set(s.is_some()));
    NC_SRC.with(|c| *c.borrow_mut() = s);
}

/// `ENOMOTO_MIP_NODECUT_LIVE` (試作、既定では使わない): 双対単体法の途中で共有の最良値を読み直して打ち切り値を下げる。
pub(crate) fn nodecut_live() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_NODECUT_LIVE").is_some_and(|v| v != "0"))
}

/// `ENOMOTO_MIP_NODECUT_STAT` (診断、既定では出さない): 打ち切り値による LP の打ち切りの計数をログの終わりに出す。
pub(crate) fn nodecut_stat() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_NODECUT_STAT").is_some_and(|v| v != "0"))
}

/// [`nodecut_stat`] の計数 (種類ごとに 32 個、プロセス全体)。添字は [`nodecut_report`] を見よ。
pub(crate) static NODECUT_STATS: [std::sync::atomic::AtomicU64; 128] = [const { std::sync::atomic::AtomicU64::new(0) }; 128];

/// [`nodecut_stat`] の計数を出す。
pub(crate) fn nodecut_report() {
    let names = ["node", "sb", "dive", "other"];
    for (k, name) in names.iter().enumerate() {
        let v: Vec<u64> = (0..32).map(|i| NODECUT_STATS[32 * k + i].load(std::sync::atomic::Ordering::Relaxed)).collect();
        if v[0] == 0 {
            continue;
        }
        eprintln!(
            "MIP: nodecut {name}: lps {} iters {} | objbound stops {} iters {} | optimal {} iters {} | optimal >= start cutoff {} iters {} (no stage B {} iters {}; stage B iters after entering B {}; stage B but never compared {}) | optimal < start but >= cutoff re-read at end {} iters {} est saved {} (no stage B {}) | cutoff lowered during LP {} (objbound after lowering {} iters {}) | objbound where re-read cutoff hit earlier {} est saved {} | infeasible {} iters {} | start cutoff inf {} | bound checks {} of which -inf {} | optimal >= start with the last bound -inf {} iters {} | -inf bound whose relaxed value (skipping the -inf columns) passed the cutoff {} est saved {}",
            v[0], v[1], v[2], v[3], v[18], v[19], v[4], v[5], v[6], v[7], v[16], v[17], v[8], v[9], v[10], v[21], v[11], v[12], v[13], v[14], v[15], v[22], v[23], v[20], v[24], v[25], v[26], v[27], v[28], v[29]
        );
    }
}

/// 診断 `ENOMOTO_MIP_FREEROW_OFF` (GENLAZY の mzzv11 の切り分け、既定では使わない): 両側とも無限の境界の行 (空の行) の扱いを文字で 1 つずつ元に戻す。
/// `r` 基底の修復で空の行のスラックを基底に入れない、`d` 双対・Farkas・tableau の重み・被約費用で 0 にしない、
/// `s` 標準形で空の行にせず係数を残してスラックを自由変数にする、`p` 受け渡しの基底の直し (`fix_pool_basis`) で空の行を特別に扱わない
pub(crate) fn freerow_off(c: char) -> bool {
    env_str!("ENOMOTO_MIP_FREEROW_OFF").is_some_and(|v| v.contains(c))
}

/// 試作 `ENOMOTO_MIP_LU_EXTEND` (analysis/lpiter_20261123、既定では使わない): LP に行を足した・外したとき、LU のキャッシュを捨てて
/// 次の求解で一から分解する代わりに、直前の分解の列順を写した順で分解し直してキャッシュに置く ([`TwoStageLp::lu_ext_finish`])。
/// 足した行のスラック (基底) は列順の最後に置くので、古い基底列の新しい行の係数は `L` に入り、新しいスラックは対角 1 のピボットになる
/// (HiGHS の `HFactor::addRows` と同じ形の分解。探索なしの左視の再生で作る)。外した行は、そのスラックがすべて基底にあったときだけ
/// その位置と行を順から抜く。分解の作り直しの条件 (更新の回数の上限・数値の確かめ) は今までどおり
pub(crate) fn lu_extend_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_LU_EXTEND").is_some_and(|v| v != "0"))
}

/// 試作 `ENOMOTO_MIP_LU_EXTEND=r` (確かめ用、analysis/luxroot_20261124): 延ばし・縮めを根の LP・根のカットのループでも使う
/// (直す前の形。単体法の道筋が分解の違いで変わるかを調べる)
pub(crate) fn lu_extend_root() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_LU_EXTEND").is_some_and(|v| v.contains('r')))
}

/// 診断 `ENOMOTO_T_DETLOG=<ファイルの頭>` (analysis/det1t_20270102、振る舞いは変えない): LP を 1 回解くたびに、状態・通しの反復・目的値 (ビット)・
/// 大きさ・手間を 1 行ずつ、スレッドごとのファイル `<頭>.<スレッド名>` に書く。同じ計算の 2 本を突き合わせて、初めて分かれる所を探すのに使う
fn detlog_on() -> bool {
    env_str!("ENOMOTO_T_DETLOG").is_some()
}

fn detlog(s: &str) {
    use std::io::Write;
    thread_local! {
        static OUT: std::cell::RefCell<Option<std::fs::File>> = const { std::cell::RefCell::new(None) };
    }
    OUT.with(|o| {
        let mut o = o.borrow_mut();
        if o.is_none() {
            let t = std::thread::current();
            let f = format!("{}.{}", env_str!("ENOMOTO_T_DETLOG").unwrap_or(""), t.name().unwrap_or("noname").replace('/', "_"));
            *o = std::fs::OpenOptions::new().create(true).append(true).open(f).ok();
        }
        if let Some(w) = o.as_mut() {
            let _ = w.write_all(format!("{s}\n").as_bytes());
        }
    })
}
