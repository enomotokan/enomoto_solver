//! 手間の単位 (決定的な時計、analysis/timedep_20261114.md の 11 節)。
//!
//! スレッドごとに、部分 (LP・伝播・分離・前処理・ヒューリスティクス・ノード) 別の手間を数える。数えは常に行う (スレッドローカルの
//! 足し算だけで、各部分の外側のループで 1 回)。重み付きの合計 [`total`] を、秒の代わりの上限 (手間の期限 [`with_deadline`]) に使う。
//! 重みは `ENOMOTO_T_TICKS_W_<部分>` (既定は時間の規則のログから当てはめた値で、合計がおよそ CPU のナノ秒になる)。
//! 期限は既定ではない (`u64::MAX`) ので、既定の道筋は変わらない。

use std::cell::Cell;

pub const LP: usize = 0;
pub const PROP: usize = 1;
pub const SEP: usize = 2;
pub const PRE: usize = 3;
pub const HEUR: usize = 4;
pub const NODE: usize = 5;
/// LP の 1 反復ごとに 1 (反復の決まった手間の分)
pub const LPIT: usize = 6;
/// LU の分解・求解・更新 (`FtLu` の tick と同じ数え。触った非零の数)
pub const LU: usize = 7;
/// LU の求解の、1 回ごとに行の数に比例する分 (配列を順に流す: 密な右辺の掃き出し・作業配列の片付けなど。非零 1 つより安い。
/// analysis/timedep_20261114.md の 12.9 節: 行の多い neos-827175 では [`LU`] と同じ重みだと CPU 時間の 2 倍に数えていた)
pub const LUM: usize = 8;
pub const NK: usize = 9;
pub const NAMES: [&str; NK] = ["lp", "prop", "sep", "pre", "heur", "node", "lpit", "lu", "lum"];

thread_local! {
    static RAW: [Cell<u64>; NK] = const { [const { Cell::new(0) }; NK] };
    static DEADLINE: Cell<f64> = const { Cell::new(f64::INFINITY) };
    /// [`push_soft`]: 根の解探し 1 本の期限 ([`over`] だけが見る)
    static SOFT: Cell<f64> = const { Cell::new(f64::INFINITY) };
    /// [`extend_at`] の (延ばす期限, 延ばす SOFT の期限, 延長の終わり)
    static EXT: std::cell::Cell<(f64, f64, f64)> = const { std::cell::Cell::new((f64::NAN, f64::NAN, 0.0)) };
    /// [`vclock`]: このスレッドの時計を手間にするか
    static VCLOCK: Cell<bool> = const { Cell::new(false) };
    /// [`Gate`]: このスレッドの手間の門 (あれば [`over`] の中で許された手間まで止まって待つ)
    static GATE: std::cell::RefCell<Option<std::sync::Arc<Gate>>> = const { std::cell::RefCell::new(None) };
    static HAS_GATE: Cell<bool> = const { Cell::new(false) };
    /// [`ipm_work`]: 内点法の反復の手間を数えて期限で止めるか
    static IPM_WORK: Cell<bool> = const { Cell::new(false) };
    /// [`ipm_add`]: 内点法の反復の手間 (重み付き、[`total`] には足さない)
    static IPM_EXTRA: Cell<f64> = const { Cell::new(0.0) };
}

/// `ENOMOTO_MIP_DET1T` (既定 `onil`) の `i`: 内点法の手間 `n` (重み [`HEUR`]) を数える。スレッドの手間の合計 [`total`] には足さず、
/// [`ipm_over`] の期限の判定にだけ使う (合計に足すと、後で手間の割合で予算を決めるサブ MIP などの道が既定と変わる。rout の種 2 で 1.4 倍)
pub fn ipm_add(n: f64) {
    IPM_EXTRA.with(|e| e.set(e.get() + weights()[HEUR] * n));
}

/// 双対単体法で触った数のうち、[`LP`] の「行の数 + ρ の非零 + 価格付けの要素」に入っていないもの ([`lp_touch`]、analysis/ticksec_20261225)。
/// 0 ratio: 比のテストで見た列 (触れた列の一覧と、密な結果のときの全列)、1 dupd: 被約費用の更新で触った列、
/// 2 row: `x_B` の更新・離基行の選択・DSE 重みの更新で見た行、3 chk: 残差の確かめと、右辺・被約費用の作り直しで見た非零・行・列、
/// 4 setup: 求解 1 回ごとの用意と後始末で見た列・行・非零
pub const LT_N: usize = 5;
pub const LT_RATIO: usize = 0;
pub const LT_DUPD: usize = 1;
pub const LT_ROW: usize = 2;
pub const LT_CHK: usize = 3;
pub const LT_SETUP: usize = 4;

thread_local! {
    static LT: [Cell<u64>; LT_N] = const { [const { Cell::new(0) }; LT_N] };
}

fn lp_touch_mode() -> u8 {
    if ALT_TICKS.with(|v| v.get()) {
        return 2;
    }
    static V: std::sync::OnceLock<u8> = std::sync::OnceLock::new();
    *V.get_or_init(|| if tickfill('l') { 2 } else { crate::mip::tkscan::on2() as u8 })
}

/// `ENOMOTO_MIP_TICKFILL` の `y` (試作、既定に入れない。analysis/heurbudget_20261227 の 5 節): 疎な道で、していない仕事を数えない
pub fn sparse_true() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    ALT_TICKS.with(|v| v.get()) || *V.get_or_init(|| tickfill('y'))
}

/// `ENOMOTO_MIP_TICKFILL` の `z` (試作、既定に入れない。analysis/heurbudget_20261227 の 5 節): 手間の二重数えを引き戻す
pub fn untwice() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| tickfill('z'))
}

/// [`sparse_true`]・[`untwice`] のとき、先に足した部分 `k` の手間 `n` を引き戻す (足した直後、同じスレッドで呼ぶこと)
#[inline]
pub fn refund(k: usize, n: u64) {
    RAW.with(|r| r[k].set(r[k].get().wrapping_sub(n)));
}

/// 触った数を `n` 足す (診断 `ENOMOTO_MIP_TKSCAN=2` か [`tickfill`] の `l` のときだけ)。`l` なら [`LP`] にも足す (新しい重みはない)
#[inline]
pub fn lp_touch(k: usize, n: usize) {
    let md = lp_touch_mode();
    shadow(LP, n as f64);
    if md > 0 {
        LT.with(|x| x[k].set(x[k].get().wrapping_add(n as u64)));
        if md > 1 {
            add(LP, n as u64);
        }
    }
    if k == LT_ROW && md < 2 && sparse_true() {
        // 反復ごとの「行の数」の代わりに、実際に見た行を数える
        add(LP, n as u64);
    }
}

/// [`lp_touch`] の今の値 (診断用)
pub fn lp_touched() -> [u64; LT_N] {
    LT.with(|x| std::array::from_fn(|k| x[k].get()))
}

thread_local! {
    static IPM_DIAG: Cell<f64> = const { Cell::new(0.0) };
}

/// 診断用 (`ENOMOTO_MIP_TKSCAN=2`): 内点法の手間を [`ipm_work`] によらず数えたもの (単位は [`ipm_add`] の `n`)。どの判定にも使わない
pub fn ipm_diag_add(n: f64) {
    IPM_DIAG.with(|e| e.set(e.get() + n));
}

pub fn ipm_diag() -> f64 {
    IPM_DIAG.with(|e| e.get())
}

/// 内点法の仕事の量の種類 ([`ipmc`]、試作 `ENOMOTO_LP_ALT1T`)。trip: 正規方程式のパターンと行き先を作るときの組 (疎な列の長さ k の k(k+1)/2 の和)、
/// amd・metis: 並べ替えと記号分解に渡したパターンの非零と次元、flops: 数値分解の演算数、asm: 数値分解ごとの組み立ての組、fnz: 数値分解ごとの因子の非零、
/// tri: 三角求解で読む因子の非零、btri: 密な列の束ねた三角求解 (Woodbury) で読む因子の非零、wood: 密な列の積和、vec: 求解ごとの行列・ベクトル積の非零と次元、
/// nsol: 求解の回数、dim: 反復ごとの行と列の数
pub const IC_N: usize = 12;
pub const IC_TRIP: usize = 0;
pub const IC_AMD: usize = 1;
pub const IC_METIS: usize = 2;
pub const IC_FLOPS: usize = 3;
pub const IC_ASM: usize = 4;
pub const IC_FNZ: usize = 5;
pub const IC_TRI: usize = 6;
pub const IC_BTRI: usize = 7;
pub const IC_WOOD: usize = 8;
pub const IC_VEC: usize = 9;
pub const IC_NSOL: usize = 10;
pub const IC_DIM: usize = 11;
pub const IC_NAMES: [&str; IC_N] = ["trip", "amd", "metis", "flops", "asm", "fnz", "tri", "btri", "wood", "vec", "nsol", "dim"];

/// [`ipmc`] の数の重み (1 単位あたりのナノ秒)。`ENOMOTO_T_TICKS_W_IC_<名前>` で変えられる
pub fn ic_weights() -> &'static [f64; IC_N] {
    static W: std::sync::OnceLock<[f64; IC_N]> = std::sync::OnceLock::new();
    W.get_or_init(|| {
        let mut w = crate::params::simplex::LP_ALT_IC_W;
        for (k, n) in IC_NAMES.iter().enumerate() {
            if let Some(x) = std::env::var(format!("ENOMOTO_T_TICKS_W_IC_{}", n.to_uppercase())).ok().and_then(|v| v.parse::<f64>().ok()) {
                w[k] = x;
            }
        }
        w
    })
}

thread_local! {
    /// 試作 `ENOMOTO_LP_ALT1T` の交互の片側か ([`crate::cancel::with_alt`] の間だけ真)。真の間は、二段解法の手間を [`tickfill`] の `y`・`l` の形 (疎な道は実際に触った数、
    /// 比のテストなどの走査も) で数える。既定の数え方は行の多い LP で実際の 5 倍以上に数えることがあり、交代の時が外れる
    static ALT_TICKS: Cell<bool> = const { Cell::new(false) };
    /// 試作 `ENOMOTO_MIP_G5SEQ_CONT` の `t`: 上の数え方との差 (重み付き) を、手間の合計 ([`total`]) には入れずに別に数えるか。整数の問題の根の LP では、
    /// 合計の数え方を変えると後の予算まで変わるので、交互の時計 ([`alt_clock`]) だけに足す
    static ALT_SHADOW: Cell<bool> = const { Cell::new(false) };
    static SHADOW: Cell<f64> = const { Cell::new(0.0) };
}

/// [`ALT_SHADOW`] を置き、前の値を返す
pub fn set_alt_shadow(on: bool) -> bool {
    ALT_SHADOW.with(|v| v.replace(on))
}

/// [`ALT_SHADOW`] の間だけ、部分 `k` の手間の差 `n` を [`SHADOW`] に足す
#[inline]
pub fn shadow(k: usize, n: f64) {
    if ALT_SHADOW.with(|v| v.get()) {
        SHADOW.with(|s| s.set(s.get() + weights()[k] * n));
    }
}

/// [`ALT_TICKS`] を置き、前の値を返す
pub fn set_alt_ticks(on: bool) -> bool {
    ALT_TICKS.with(|v| v.replace(on))
}

/// 1 スレッドの交互の時計 (1 ≒ 1 ns、決定的): このスレッドの手間の合計に、内点法の仕事の量 ([`ipmc`]) を [`ic_weights`] で足したもの
pub fn alt_clock() -> f64 {
    let w = ic_weights();
    total() + SHADOW.with(|s| s.get()) + IC.with(|x| (0..IC_N).map(|k| w[k] * x[k].get()).sum::<f64>())
}

thread_local! {
    static IC: [Cell<f64>; IC_N] = const { [const { Cell::new(0.0) }; IC_N] };
}

/// 内点法の仕事の量 `k` を `n` 足す (いつも数える。[`total`] には入らない)
#[inline]
pub fn ipmc(k: usize, n: f64) {
    IC.with(|x| x[k].set(x[k].get() + n));
}

/// [`ipmc`] の今の値
pub fn ipmc_raw() -> [f64; IC_N] {
    IC.with(|x| std::array::from_fn(|k| x[k].get()))
}

/// 当てはめ用の診断 (`ENOMOTO_DEBUG_LPTICKS`): このスレッドの、LP の手間の数えの今の値を 1 行で出す
pub fn debug_line(at: &str) {
    if env_str!("ENOMOTO_DEBUG_LPTICKS").is_some() {
        static T0: std::sync::OnceLock<std::time::Instant> = std::sync::OnceLock::new();
        eprintln!("LPTK {at} {:.4} raw {:?} lt {:?} ipmc {:?}", T0.get_or_init(std::time::Instant::now).elapsed().as_secs_f64(), raw_parts(), lp_touched(), ipmc_raw());
    }
}

/// [`ipm_diag`] が `from` だったときからの内点法の手間 ([`ipm_add`] と同じ重み。試作 `ENOMOTO_XO_PUSH_TRIAL`)
pub fn ipm_diag_weighted(from: f64) -> f64 {
    weights()[HEUR] * (ipm_diag() - from)
}

/// このスレッドの手間の合計 ([`total`]) に内点法の手間 ([`ipm_add`]) も足したもの (試作 `ENOMOTO_MIP_G5SEQ_CONT` の交互の受け渡しの単位)
pub fn total_with_ipm() -> f64 {
    total() + IPM_EXTRA.with(|e| e.get())
}

/// [`over`] に内点法の手間 ([`ipm_add`]) も足して比べる
pub fn ipm_over() -> bool {
    over() || total() + IPM_EXTRA.with(|e| e.get()) >= DEADLINE.with(|d| d.get())
}

/// `ENOMOTO_MIP_DET1T` (既定 `onil`) の `i`: このスレッドの内点法 (`solve_box_lp`) が、反復ごとに KKT の分解の演算数を数え ([`ipm_add`])、
/// 手間の期限 ([`ipm_over`]) を過ぎたら止めるか ([`ipm_work_guard`] の間だけ真)
pub fn ipm_work() -> bool {
    IPM_WORK.with(|v| v.get())
}

/// [`ipm_work`] を真にし、捨てるときに元に戻す見張り
pub struct IpmWorkGuard(bool, f64);

pub fn ipm_work_guard() -> IpmWorkGuard {
    IpmWorkGuard(IPM_WORK.with(|v| v.replace(true)), IPM_EXTRA.with(|e| e.get()))
}

impl Drop for IpmWorkGuard {
    fn drop(&mut self) {
        IPM_WORK.with(|v| v.set(self.0));
        IPM_EXTRA.with(|e| e.set(self.1));
    }
}

thread_local! {
    /// [`lcg_extra_guard`] の間だけ真 (`ENOMOTO_MIP_DET1T` の `k` (既定))
    static LCG_EXTRA: Cell<bool> = const { Cell::new(false) };
}

/// `ENOMOTO_MIP_DET1T` の `k` (既定) (analysis/det1t_20261208): LCGBANK が回す LCG の間だけ、ふだん数えない手間 (衝突解析の前置きなど) も
/// 数えるか。既定の道の手間は変えない (この印が立つのは `k` のときだけ)
#[inline]
pub fn lcg_extra() -> bool {
    LCG_EXTRA.with(|v| v.get())
}

/// `k` の LCG の数の種類 ([`lcg_count`])。0 衝突解析の索引 (列 × 2 + 記録の長さ)、1 説明が読む項、2 節の溜めに足した文字、
/// 3 見張りの付け直しで並べた文字、4 見張りを移すときに節の中を調べた文字、5 LCG の 1 回の用意 (列 + 非零)、
/// 6 LCG の間に PROP に足された生の数 (呼び手が前後の差で足す)、7 行を締める ([`crate::mip::domain::Domain::tighten_le_row`]) ときに読む項、
/// 8〜11 LCG の間に LP・LPIT・LU・LUM に足された生の数 (呼び手が前後の差で足す。重みは既存の重みとの差で、負なら LCG の間だけ減らす)、
/// 12 線形の制約を学ぶ衝突解析 (`ENOMOTO_MIP_LINLEARN`、[`crate::mip::linlearn`]) の索引 (列 × 2 + 記録の長さ × 2) と、引いた理由の行の長さ
/// 13 説明で、列の境界の変更の鎖を遡った歩数 (`latest_before`、`ENOMOTO_MIP_LCGTKX` (既定は入) のときだけ [`total`] に入る ([`lcg_count_tkx`]))、
/// 14 LCG の間の基底の分解の組み立ての手間 (LU に足すのと同じ数。[`LX_LUB`]。葉の LP の 1 回ごとの分解し直し)
pub const LX_N: usize = 15;
pub const LX_NAMES: [&str; LX_N] = ["anal", "expl", "add", "rewatch", "scan", "setup", "prop", "tight", "lp", "lpit", "lu", "lum", "lin", "walk", "lub"];
/// `ENOMOTO_MIP_LCGLUB` (既定は入、`0`・`off` で前の形): LCG の間の基底の分解の組み立てを木と同じ重みで数える ([`lx_weights`] の 14)
pub fn lcglub() -> bool {
    env_def!("ENOMOTO_MIP_LCGLUB", "1").is_some()
}

/// [`lcg_count`] の種類: LCG の間の基底の分解の組み立て ([`crate::simplex::lu`] が LU に足す組み立ての手間と同じ数)
pub const LX_LUB: usize = 14;

thread_local! {
    static LX: [Cell<u64>; LX_N] = const { [const { Cell::new(0) }; LX_N] };
    /// [`lcg_count`] の数を、[`lcg_extra`] によらずいつも数えたもの ([`work_clock`] 用。[`total`] には入らない)
    static LXA: [Cell<u64>; LX_N] = const { [const { Cell::new(0) }; LX_N] };
}

/// 種類 `k` の数を `n` 足す。`k` の LCG の間 ([`lcg_extra`]) だけ [`total`] に入る数 (重み [`lx_weights`]) に足し、
/// [`work_clock`] 用の数にはいつも足す
#[inline]
pub fn lcg_count(k: usize, n: u64) {
    LXA.with(|x| x[k].set(x[k].get().wrapping_add(n)));
    if lcg_extra() {
        LX.with(|x| x[k].set(x[k].get().wrapping_add(n)));
    }
}

/// [`lcg_count`] と同じだが、[`total`] に入れるのは `ENOMOTO_MIP_LCGTKX` (既定は入) のときだけ (`LCGTKX=0` で前の道の手間に戻すための数の種類用)
#[inline]
pub fn lcg_count_tkx(k: usize, n: u64) {
    LXA.with(|x| x[k].set(x[k].get().wrapping_add(n)));
    if lcg_extra() && crate::mip::lcg::lcgtkx() {
        LX.with(|x| x[k].set(x[k].get().wrapping_add(n)));
    }
}

/// 手間の時計 (1 ≒ 1 ns、決定的): このスレッドの部分ごとの生の数の重み付きの和に、[`lcg_count`] の数のうち直接数える種類
/// (衝突解析の索引・説明の項・節の足し・付け直し・走査・用意・行の締め・LINLEARN の解析) を [`lx_weights`] の重みで足したもの。
/// [`total`] と違い、`k` の LCG の外でも同じ数え方になる (LCG の専用スレッドなどでも同じ単位)。手間の予算には使わず、区間の長さを
/// 比べるのに使う (`ENOMOTO_MIP_DET1T` の `w`: LINLEARN の門と溜めの判定、[`crate::mip::linlearn`])
pub fn work_clock() -> f64 {
    let w = weights();
    let lw = lx_weights();
    let base: f64 = RAW.with(|r| (0..NK).map(|k| w[k] * r[k].get() as f64).sum());
    base + LXA.with(|x| [0usize, 1, 2, 3, 4, 5, 7, 12].iter().map(|&k| lw[k] * x[k].get() as f64).sum::<f64>())
}

/// [`lcg_count`] の数の今の値 (診断と当てはめ用)
pub fn lcg_raw() -> [u64; LX_N] {
    LX.with(|x| std::array::from_fn(|k| x[k].get()))
}

/// [`lcg_count`] の種類 `k` の重み ([`lx_weights`])
/// 診断用: このスレッドの重み付きの数 (RAW の NK 種類と LX の LX_N 種類、`total_quiet` の内訳)
pub fn weighted_parts() -> Vec<(&'static str, f64)> {
    let w = weights();
    let lw = lx_weights();
    let mut v: Vec<(&'static str, f64)> = RAW.with(|r| (0..NK).map(|k| (NAMES[k], w[k] * r[k].get() as f64)).collect());
    v.extend(LX.with(|x| (0..LX_N).map(|k| (LX_NAMES[k], lw[k] * x[k].get() as f64)).collect::<Vec<_>>()));
    v
}

pub fn lx_weight(k: usize) -> f64 {
    lx_weights()[k]
}

/// [`lcg_count`] の数のいつも数える方の今の値 (診断と当てはめ用)
pub fn lcg_raw_all() -> [u64; LX_N] {
    LXA.with(|x| std::array::from_fn(|k| x[k].get()))
}

/// [`lcg_count`] の数を、種類 `kinds` について足した今の値 (いつも数える方。[`crate::mip::linlearn`] の門の時計用。重みは掛けない)
pub fn lcg_raw_always(kinds: &[usize]) -> u64 {
    LXA.with(|x| kinds.iter().map(|&k| x[k].get()).fold(0u64, |a, b| a.wrapping_add(b)))
}

/// 部分ごとの生の数の今の値 (診断と当てはめ用)
pub fn raw_parts() -> [u64; NK] {
    RAW.with(|r| std::array::from_fn(|k| r[k].get()))
}

/// [`raw_parts`] で控えた値に戻す (診断の仕事を時計に入れない)
pub fn raw_restore(c: [u64; NK]) {
    RAW.with(|r| (0..NK).for_each(|k| r[k].set(c[k])));
}

/// [`lcg_count`] の数の重み (1 単位あたりの手間)。`ENOMOTO_T_TICKS_W_LX_<名前>` で変えられる。
/// 既定は analysis/det1t_20261208 (`fit3.py`、`lcgtk_w2.jsonl` + `lcgtk_w3.jsonl`: P58 と lcgproof の 19 問、1 スレッド・種 1・60 秒の
/// LCG の 1 回 3696 回、29 問) で、LCG の 1 回の壁時計の秒に非負の最小二乗で当てはめた値。
/// `prop`・`lp`・`lpit`・`lu`・`lum` は既存の重み ([`weights`]) との差。PROP は減らさず、LP の部分は LCG の葉の LP を木の重みで数えると
/// 多すぎた (net12 で 6 倍) ので負もありうる。当てはめた後の「手間の秒 / 壁時計の秒」は問題ごとの中央値 1.03・幾何平均 1.00
/// (LCG の数を足す前は中央値 0.13)
fn lx_weights() -> &'static [f64; LX_N] {
    static W: std::sync::OnceLock<[f64; LX_N]> = std::sync::OnceLock::new();
    W.get_or_init(|| {
        // tight (7) と lin (12) は、LINLEARN が既定に入った後 (`fitlin.py`、`lcgtk_w6.jsonl`: LCG の 1 回 455 回、25 問) に当てはめ直した値
        // (4 版目の tight は 2.087。LinPool の行を締め直す仕事が増え、wachplan で手間の秒 / 壁時計の秒が 0.47 に下がっていた)
        // walk (13) は `LCGTKX` のときだけ数える (`LCGTKX=0` で前の道の手間に戻る) (重みは analysis/worse_primal_20261211 の 7 節で当てはめる)
        let mut w = [0.0, 0.0, 1018.0, 121.0, 1.826, 7.545, 10.1, 4.988, -3.48, 2927.0, -1.994, -1.44, 9.252, 0.0, 0.0];
        // `ENOMOTO_MIP_LCGTKX` (既定は入): anal・expl・walk の重みを、LCG の 1 回ごとの壁時計の秒に当てはめた値にする (ほかの重みは今のまま固定。
        // analysis/worse_primal_20261211 の 7 節、`collect2.py` x2 (67 問、1741 回) と `fitx.py`)。「手間の秒 / 壁時計の秒」は
        // 57 問で中央値 0.71 → 1.07、幾何平均 0.73 → 0.96 (qap10 0.22 → 1.2)
        if crate::mip::lcg::lcgtkx() {
            w[0] = 2.843;
            w[1] = 0.809;
            w[13] = 13.364;
        }
        // `ENOMOTO_MIP_LCGLUB` (既定は入、`0`・`off` で前の形): LCG の間の基底の分解の組み立て ([`LX_LUB`]) を、木と同じ重み (LU の 2.11) で数える
        // (LCG の間の LU の重みは 0.116 に下げてあり、葉の LP の 1 回ごとの分解し直しが数えられていなかった。satellites2-40 1T の LCGBANK の LCG は
        // 手間 / 壁時計が 0.10 (既定)・0.21 (FMELIM)。LU の生の数のうち組み立てが 73〜92% で、ここを数えると 0.53・0.79。下げた理由の net12 は
        // 組み立てが 13% で 0.22 → 0.29。analysis/sat40lcg_20261212 の 3 節)
        if lcglub() {
            w[14] = 1.994;
        }
        for (k, n) in LX_NAMES.iter().enumerate() {
            if let Ok(v) = std::env::var(format!("ENOMOTO_T_TICKS_W_LX_{}", n.to_uppercase())) {
                if let Ok(x) = v.parse::<f64>() {
                    w[k] = x;
                }
            }
        }
        w
    })
}

/// [`lcg_extra`] を真にし、捨てるときに元に戻す見張り
pub struct LcgExtraGuard(bool);

pub fn lcg_extra_guard(on: bool) -> LcgExtraGuard {
    LcgExtraGuard(LCG_EXTRA.with(|v| v.replace(on)))
}

impl Drop for LcgExtraGuard {
    fn drop(&mut self) {
        LCG_EXTRA.with(|v| v.set(self.0));
    }
}

pub fn weights() -> &'static [f64; NK] {
    static W: std::sync::OnceLock<[f64; NK]> = std::sync::OnceLock::new();
    W.get_or_init(|| {
        // 既定は 58 問の 1 スレッドの時間の規則のログ (analysis/timedep_20261114/tool/ticks_fit.py、cal4) で当てはめた重み x 1e9 (1 手間 ≒ 1 ns)
        let mut w = [3.48, 5.55, 31.7, 84.0, 16.6, 235.0, 9063.0, 2.11, 2.11];
        for (k, n) in NAMES.iter().enumerate() {
            if let Ok(v) = std::env::var(format!("ENOMOTO_T_TICKS_W_{}", n.to_uppercase())) {
                if let Ok(x) = v.parse::<f64>() {
                    w[k] = x;
                }
            }
        }
        w
    })
}

/// 伝播の数 (`PROP`) 1 つが LCG の探索役の間に数えられる手間 (既存の重み + 上乗せの数 6)
/// ([`crate::mip::lcg::lcgtkx`] のとき)
pub fn lcg_prop_weight() -> f64 {
    weights()[PROP] + lx_weights()[6]
}

/// 部分 `k` の手間を `n` 足す。
/// 足すのは部分ごとの数だけ (重み付きの合計は読むときに計算する。数えの負荷を小さくするため)。
#[inline]
#[track_caller]
pub fn add(k: usize, n: u64) {
    RAW.with(|r| r[k].set(r[k].get().wrapping_add(n)));
    if k == PROP && proptrace_on() {
        proptrace(std::panic::Location::caller(), n);
    }
}

/// 診断 `ENOMOTO_MIP_PROPTRACE` (既定は切、analysis/det1tfg_20261222 の 6 節): 値のファイル名に、伝播の手間 (`PROP`) を足すたびに
/// 「呼び出し元の場所 足した量 足した後の合計」を 1 行ずつ書く (スレッドごとに `.<スレッド名>` を付けた別のファイル)。
/// 同じ設定の 2 本を突き合わせ、手間の数えが最初に分かれる呼び出しを探すためのもの
#[inline]
fn proptrace_on() -> bool {
    static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *ON.get_or_init(|| std::env::var("ENOMOTO_MIP_PROPTRACE").is_ok_and(|v| !v.is_empty() && v != "0"))
}

#[cold]
fn proptrace(loc: &std::panic::Location<'static>, n: u64) {
    use std::io::Write;
    thread_local! {
        static W: std::cell::RefCell<Option<std::io::BufWriter<std::fs::File>>> = const { std::cell::RefCell::new(None) };
    }
    let tot = RAW.with(|r| r[PROP].get());
    // `ENOMOTO_MIP_PROPTRACE_AT` = 行番号 (1 から) の並び (コンマ区切り): その行を書くときに呼び出しの道筋も標準エラーに出す
    thread_local! {
        static CNT: std::cell::Cell<u64> = const { std::cell::Cell::new(0) };
    }
    static AT: std::sync::OnceLock<Vec<u64>> = std::sync::OnceLock::new();
    let at = AT.get_or_init(|| std::env::var("ENOMOTO_MIP_PROPTRACE_AT").unwrap_or_default().split(',').filter_map(|x| x.trim().parse().ok()).collect());
    let c = CNT.with(|c| {
        c.set(c.get() + 1);
        c.get()
    });
    if at.contains(&c) {
        eprintln!("PROPTRACE_AT {c} {}:{} {n} {tot}\n{}", loc.file(), loc.line(), std::backtrace::Backtrace::force_capture());
    }
    W.with(|w| {
        let mut w = w.borrow_mut();
        if w.is_none() {
            let base = std::env::var("ENOMOTO_MIP_PROPTRACE").unwrap_or_default();
            let th = std::thread::current().name().unwrap_or("main").replace(['/', ' '], "_");
            let id = format!("{:?}", std::thread::current().id()).replace(|c: char| !c.is_ascii_alphanumeric(), "");
            *w = std::fs::File::create(format!("{base}.{th}.{id}")).ok().map(std::io::BufWriter::new);
        }
        if let Some(f) = w.as_mut() {
            let _ = writeln!(f, "{}:{} {n} {tot}", loc.file(), loc.line());
            // 終わりに書き残さないよう、ある程度たまったら書き出す (プロセスの終わりでスレッドの後始末が走らないことがある)
            if f.buffer().len() > 1 << 16 {
                let _ = f.flush();
            }
        }
    });
}

/// 試作 `ENOMOTO_MIP_SUBMIP_TICKS` の文字 `c` (analysis/workcount_20261125、既定では使わない)。`1` は全部の文字。
/// [`tickfill`] の `d` は `d` と同じ
pub fn submip_ticks(c: char) -> bool {
    static V: std::sync::OnceLock<Option<String>> = std::sync::OnceLock::new();
    V.get_or_init(|| std::env::var("ENOMOTO_MIP_SUBMIP_TICKS").ok().filter(|v| !v.is_empty() && v != "0")).as_deref().is_some_and(|v| v.contains(c) || v.contains('1'))
        || (c == 'd' && tickfill('d'))
}

/// `ENOMOTO_MIP_TICKFILL` (analysis/ticksdl_20261208、既定 `csd`、`0`・`off` で使わない。親 HEAD5 の依頼「ticks の既知の数え漏れを埋める」、
/// analysis/unify_20261208 の 2.2 節の表): 手間の数え漏れを埋める部品を文字で選ぶ。`1` は全部。新しい閾値・重みはない (既存の試作の数えをそろえたもの)。
/// 既定の `csd` は文字ごとにも合わせても check_default が一致し、P58 の 1T・4T でばらつきの中 (4T はやや良い)。app1-1 の 4T では、手間で数える
/// FP stage 3 LS の上限 5.7 秒に対し、数え漏れで 32.6 秒回っていた (csd では 1.7 秒)。
/// - `c`: Local-MIP の連鎖の手 (`localmip::chain_move`) の手間を、どの道でも数える (今は早めの探索の 1 スレッドの上限の中と手間の時計のときだけ。
///   analysis/hang_20261117 の 2 節: 数えないと Local-MIP の手間が実時間の 1/8〜1/19)
/// - `s`: Local-MIP の列の走査で実際に見た非零を手間と仕事の上限に足す (`ENOMOTO_MIP_LMIP_SCORE_TICKS` と同じ。app1-1 では見当だけで予算の 55 倍回った、
///   analysis/workcount_20261125 の 2 節)
/// - `f` (カットの仕上げ)・`m` (c-MIR の δ の候補と反転の評価) は、P58 の線を通らず消した。差分は analysis/smallnode_20261228/tickfill_fm.patch
/// - `d`: 診断用にしか数えていない分離器 (zero-half・clique・implied bound の [`diag_add`]) の手間も合計に入れる (`SUBMIP_TICKS` の `d` と同じ)
/// - `e` (既定に入れない、analysis/det1tfg_20261222 の 10・13 節): 行の列挙の葉ごとの表の仕事 (`enumerate_rows` の `cur`・`wc`) を伝播の手間に足す。
///   道筋が変わるので、PRBEXT2 の判断の後に P58 の比を見て決める (親 HEAD5)
/// - `h` (試作、既定に入れない。analysis/tickscan_20261224): Local-MIP の、点の全体を見る仕事 (実行可能の確かめ・左辺の数え直し・解の写し) と
///   lift の掃引を手間に足す (taipa の PRECHAIN L の前置きで、上限 5 秒が 29〜46 秒になっていた)。木のノードごとの軽い丸め
///   (simple rounding・ZI round) の全部の非零の走査と、分枝の選択の列の走査・候補の点数付け、
///   カットの選抜 (点数付けと平行度の総当たり) とプールへの写し、FP の 1 回ごとの点の写し・丸めも足す
/// - `p` (試作、既定に入れない。analysis/dynparam_20261223/tickpre.md): 前処理の段 (プロービング・行の列挙・縮約・対称性・クリーク行の拡張・
///   行列の組み立て・係数の強化・Hermite 標準形) の手間を、段ごとの数と当てはめた重みで足す ([`tickfill_pre`])。前処理の道筋は
///   P58 と重い 5 問の 63 問中 30 問で変わる (PRELCG の回の予算など)。前処理の後の大きさは 63 問とも同じ
/// - `l` (試作、既定に入れない。analysis/ticksec_20261225): 双対単体法の、価格付けの後の列の走査 (比のテスト・被約費用の更新)・行の走査・
///   残差の確かめと作り直し・求解ごとの用意で触った数を LP の手間に足す ([`lp_touch`])
/// - `y` (試作、既定に入れない。analysis/heurbudget_20261227 の 5 節): 双対単体法の疎な道 (超疎の `U`・`U^T`・`L^T` 段、疎な `R` 段、
///   右辺 0 で省いた求解) で、密な道と同じ数 (行の数 m・`R` の全部の非零) の代わりに、実際に触った数だけを足す。1 反復ごとの m も、
///   見た行の数に替える。重みは変えない。再分解の時計 (`FtLu` の `tick`) は変えない
/// - `z` (試作、既定に入れない。同じ 5 節): 超疎の `U` 段を試さずに全走査へ回るときの、m の二重数え (4 か所) を引き戻す
pub fn tickfill(c: char) -> bool {
    env_def!("ENOMOTO_MIP_TICKFILL", "csd").is_some_and(|v| v.contains(c) || v.contains('1'))
}

/// `ENOMOTO_MIP_TICKFILL` の `p` (既定に入れない。analysis/dynparam_20261223/tickpre.md): 前処理の段ごとの手間の数え漏れ
/// (analysis/tickscan_20261224 の表で、CPU 秒 ÷ 手間の秒が probe 2.2・sym 6.8・clqext・build・coef_merge・hnfpre は手間 0、reduce は 0.48) を、
/// 段ごとの数 ([`PX_NAMES`]) とその重み ([`px_weights`]) で [`total`] に足す。`probe`・`reduce` は段の間に部分 (伝播・前処理) に足された
/// 生の数の差を、既存の重みとの差の重みで足す (LCG の [`lx_weights`] の `prop`・`lp` と同じ形)。ほかは段の主な仕事を数える
pub fn tickfill_pre() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| tickfill('p'))
}

/// [`tickfill_pre`] の数の種類 (段の名前は `ENOMOTO_MIP_DEBUG_PRETIME` の段と同じ)。
/// 0 probe: プロービング (主の `P` と、サブ MIP の普通のプロービング) の間に [`PROP`] に足された生の数、
/// 1 reduce: 行・列の縮約 (`run_extended_mip`) の間に [`PRE`] に足された生の数、
/// 2 sym: 対称性の検出の手間 (`symmetry::log_work` の増え: 細分化の並べ替えを L (1 + log2 L) で数えたもの)、
/// 3 clqext: クリーク行の拡張で、候補の配列を絞るときに見た候補と隣の表の要素の数と、拡張を試した行の長さ、
/// 4 build: 前処理の行列の組み立ての非零の数、5 coef: 係数の強化の非零の数、6 hnf: 整数の等式の Hermite 標準形の前の問題の非零の数、
/// 7〜9 probe_n・sym_n・clqext_n: その段の 1 回ごとの、問題の大きさ (非零 + 行 + 列。段の用意と後始末の、伝播や細分化の数に出ない分)、
/// 10 enum: 行の列挙 (`enumerate_rows`) の間に [`PROP`] に足された生の数 (プロービングの中の分は 0 にも入る。列挙は補償つきの活動量の
/// 足し引きと葉ごとの表が重く、1 単位の重みがほかの伝播より重い: analysis/det1tfg_20261222 の 10 節)
pub const PX_N: usize = 11;
pub const PX_NAMES: [&str; PX_N] = ["probe", "reduce", "sym", "clqext", "build", "coef", "hnf", "probe_n", "sym_n", "clqext_n", "enum"];
pub const PX_PROBE: usize = 0;
pub const PX_REDUCE: usize = 1;
pub const PX_SYM: usize = 2;
pub const PX_CLQEXT: usize = 3;
pub const PX_BUILD: usize = 4;
pub const PX_COEF: usize = 5;
pub const PX_HNF: usize = 6;
pub const PX_PROBE_N: usize = 7;
pub const PX_SYM_N: usize = 8;
pub const PX_CLQEXT_N: usize = 9;
pub const PX_ENUM: usize = 10;
/// [`PxWin`] で部分の差を数える種類と、その部分
const PX_PART: [Option<usize>; PX_N] = [Some(PROP), Some(PRE), None, None, None, None, None, None, None, None, Some(PROP)];

thread_local! {
    static PX: [Cell<u64>; PX_N] = const { [const { Cell::new(0) }; PX_N] };
    /// [`PxWin`] の開いている窓の、開いたときの部分の生の数 (閉じていれば `u64::MAX`)
    static PX_OPEN: [Cell<u64>; PX_N] = const { [const { Cell::new(u64::MAX) }; PX_N] };
}

/// [`tickfill_pre`] の数の重み (1 単位あたりの手間)。`ENOMOTO_T_TICKS_W_PX_<名前>` で変えられる。
/// 既定は analysis/dynparam_20261223/tickpre.md の当てはめ (`tickpre/fit.py`、P58 (60 秒) と重い 4 問 (300 秒) の 1T・種 1、主の求解と
/// サブ MIP の段 103 回): 段ごとに「正味の CPU 秒 − 今の手間の秒」をその段の数の重み付きの和で近づける非負の最小二乗 (reduce だけは負)。
/// プロービングの伝播 (`probe`) の差の重みは 0 に当たり (列挙の外の伝播は今の重みで合う)、列挙の伝播 (`enum`) は 7.9 (伝播の今の重み 5.55 の
/// 2.4 倍を足す)。直した後の「CPU 秒 ÷ 手間の秒」(段の全体): probe 2.18 → 1.06、reduce 0.54 → 0.98、sym 327 → 1.01、clqext・build・coef_merge
/// (手間 0) → 1.03・1.09・0.74
fn px_weights() -> &'static [f64; PX_N] {
    static W: std::sync::OnceLock<[f64; PX_N]> = std::sync::OnceLock::new();
    W.get_or_init(|| {
        // probe, reduce, sym, clqext, build, coef, hnf, probe_n, sym_n, clqext_n, enum
        let mut w = [0.0, -37.94, 16.41, 2.174, 9.0, 146.6, 9.32, 289.6, 275.7, 31.78, 7.878];
        for (k, n) in PX_NAMES.iter().enumerate() {
            if let Ok(v) = std::env::var(format!("ENOMOTO_T_TICKS_W_PX_{}", n.to_uppercase())) {
                if let Ok(x) = v.parse::<f64>() {
                    w[k] = x;
                }
            }
        }
        w
    })
}

/// [`tickfill_pre`] の種類 `k` の数を `n` 足す ([`tickfill_pre`] でなければ何もしない)
#[inline]
pub fn pre_add(k: usize, n: u64) {
    if tickfill_pre() {
        PX.with(|x| x[k].set(x[k].get().wrapping_add(n)));
    }
}

/// [`tickfill_pre`] の数の今の値 (開いている窓の分を含む。診断と当てはめ用)
pub fn px_raw() -> [u64; PX_N] {
    let r = raw();
    PX.with(|x| PX_OPEN.with(|o| std::array::from_fn(|k| x[k].get().wrapping_add(PX_PART[k].map_or(0, |p| open_delta(o[k].get(), r[p]))))))
}

#[inline]
fn open_delta(s0: u64, now: u64) -> u64 {
    if s0 == u64::MAX {
        0
    } else {
        now.wrapping_sub(s0)
    }
}

/// [`tickfill_pre`] の重み付きの手間 ([`total`] に足す分)
#[inline]
fn px_total() -> f64 {
    if !tickfill_pre() {
        return 0.0;
    }
    let w = px_weights();
    px_raw().iter().zip(w).map(|(&x, &w)| w * x as f64).sum()
}

/// [`tickfill_pre`] の窓 ([`pre_win`]): 開いてから閉じるまでに部分 ([`PX_PART`]) に足された生の数を種類 `k` に数える
/// (開いている間も [`total`] に入る)。同じ種類の窓の中で開いた窓は何もしない
pub struct PxWin(Option<usize>);

pub fn pre_win(k: usize) -> PxWin {
    let Some(p) = PX_PART[k].filter(|_| tickfill_pre()) else { return PxWin(None) };
    PX_OPEN.with(|o| {
        if o[k].get() != u64::MAX {
            return PxWin(None);
        }
        o[k].set(raw_one(p));
        PxWin(Some(k))
    })
}

impl Drop for PxWin {
    fn drop(&mut self) {
        if let Some(k) = self.0 {
            let now = raw_one(PX_PART[k].unwrap());
            let s0 = PX_OPEN.with(|o| o[k].replace(u64::MAX));
            PX.with(|x| x[k].set(x[k].get().wrapping_add(open_delta(s0, now))));
        }
    }
}

/// 試作 `ENOMOTO_MIP_SUBMIP_TICKS` の `d`: 診断用の手間 ([`diag_add`]、zero-half・clique・implied bound の分離器) も合計に入れる重み (入れないなら 0)
fn diag_weight() -> f64 {
    static W: std::sync::OnceLock<f64> = std::sync::OnceLock::new();
    *W.get_or_init(|| if submip_ticks('d') { tunable!("ENOMOTO_T_TICKS_W_DIAG", 2.0, f64) } else { 0.0 })
}

/// このスレッドの重み付きの手間の合計。
/// 試作 `ENOMOTO_MIP_SUBMIP_TICKS` の `d` なら、診断用の手間 ([`diag_add`]) も重み `ENOMOTO_T_TICKS_W_DIAG` で足す
#[inline]
pub fn total() -> f64 {
    let t = total_quiet();
    if PUB_ON.with(|o| o.get()) {
        publish(t);
    }
    t
}

/// [`total`] のうち LP の分 (反復・LU。重み付き)
pub fn lp_work() -> f64 {
    let w = weights();
    RAW.with(|r| [LP, LPIT, LU, LUM].iter().map(|&k| w[k] * r[k].get() as f64).sum())
}

/// [`total`] と同じ値で、歩調合わせの置き場 ([`set_publish`]) には出さない (読むだけの所用)
#[inline]
pub fn total_quiet() -> f64 {
    let w = weights();
    let wd = diag_weight();
    let base: f64 = RAW.with(|r| (0..NK).map(|k| w[k] * r[k].get() as f64).sum());
    // `ENOMOTO_MIP_DET1T` の `k` (既定) の LCG の数 (それ以外では 0 のまま)
    let lw = lx_weights();
    let base = base + LX.with(|x| (0..LX_N).map(|k| lw[k] * x[k].get() as f64).sum::<f64>());
    // `ENOMOTO_MIP_TICKFILL` の `p` (既定は切) の前処理の段の数 (切なら 0)
    let base = base + px_total();
    if wd > 0.0 { base + wd * DIAG.with(|c| c.get()) as f64 } else { base }
}

/// 伝播 1 回 (`Domain::propagate_stop`) の中の予算の判定の間引き。行を 1 本取り出すたびに [`total`] (スレッド局所の数えの和) を読むと、
/// neos-3402454-bohle の前処理の 1 割を占めた (analysis/prespeed_20261224 の 4 節)。
///
/// 伝播の間に増える数えは `PROP` だけ (`set_bound` の列の長さ。行の走査の分は伝播の終わりにまとめて足す) なので、`PROP` の増えの手間が
/// 予算の残りの半分に届くまでは、合計を読まなくても越えていないと言える (半分は浮動小数点の丸めの余裕で、結果には効かない)。
/// 1 回の伝播ごとに作り直すこと。手間の合計を外へ出している間 ([`set_publish`]) は、読む回数を変えないように間引かない
pub struct PropGate {
    /// `PROP` の生の数 1 つあたりの手間 (合計の重みと、呼び手の上乗せ)
    w: f64,
    /// `PROP` がこの値に届くまでは越えない (`None`: まだ読んでいない)
    until: Option<u64>,
    publish: bool,
    check: bool,
}

impl PropGate {
    pub fn new(extra: f64) -> Self {
        PropGate { w: weights()[PROP] + extra, until: None, publish: PUB_ON.with(|o| o.get()), check: crate::simplex::slope_intercept_dual::memlp_check() }
    }

    /// `used() > budget` と同じ答え
    #[inline]
    pub fn over(&mut self, budget: f64, used: &impl Fn() -> f64) -> bool {
        let now = raw_one(PROP);
        if self.until.is_some_and(|u| now < u) {
            debug_assert!(!(used() > budget), "伝播の間に PROP のほかの手間が増えた");
            if self.check {
                assert!(!(used() > budget), "MEMLP_CHECK: 伝播の間の予算の判定が違う");
            }
            return false;
        }
        let u = used();
        if u > budget {
            return true;
        }
        // 重みが正でない・残りが数でないときは毎回読む
        let k = 0.5 * (budget - u) / self.w;
        self.until = (!self.publish && self.w > 0.0 && k >= 1.0).then(|| now.saturating_add(k as u64));
        false
    }
}

thread_local! {
    /// 試作 `ENOMOTO_MIP_DET1T` の `C` ([`set_publish`]): このスレッドの手間を出す置き場と、その基準 (置いたときの合計)
    static PUB: std::cell::RefCell<Option<(std::sync::Arc<std::sync::atomic::AtomicU64>, f64)>> = const { std::cell::RefCell::new(None) };
    static PUB_ON: Cell<bool> = const { Cell::new(false) };
}

/// 試作 `ENOMOTO_MIP_DET1T` の `C` (前処理の連鎖の歩調合わせ、`mip::prechain`): このスレッドの手間 (置いたときからの [`total`] の増え) を、
/// [`total`] を読むたびに `a` に出す (f64 のビット。値は減らさない)。`None` で止める
pub fn set_publish(a: Option<std::sync::Arc<std::sync::atomic::AtomicU64>>) {
    PUB_ON.with(|o| o.set(false));
    let base = total();
    PUB.with(|p| *p.borrow_mut() = a.map(|a| (a, base)));
    PUB_ON.with(|o| o.set(PUB.with(|p| p.borrow().is_some())));
}

fn publish(t: f64) {
    PUB.with(|p| {
        if let Some((a, base)) = p.borrow().as_ref() {
            // 負でない f64 のビットは値と同じ順に並ぶので、最大はビットの最大で取れる
            a.fetch_max((t - base).max(0.0).to_bits(), std::sync::atomic::Ordering::AcqRel);
        }
    });
}

/// [`set_publish`] の今の手間 (出した値の最大。出していなければ 0)
pub fn published() -> f64 {
    let _ = total();
    PUB.with(|p| p.borrow().as_ref().map_or(0.0, |(a, _)| f64::from_bits(a.load(std::sync::atomic::Ordering::Acquire))))
}

thread_local! {
    /// 診断用の手間 ([`diag_add`]): 合計 [`total`] にも期限にも入れない (既定の道筋を変えない)
    static DIAG: Cell<u64> = const { Cell::new(0) };
}

/// 診断用の手間を `n` 足す (分離 [`SEP`] の単位、`ENOMOTO_MIP_SEPSTAT` の分離器ごとの手間に使う。analysis/sepeff_20261120/)。
/// [`total`] に入らないので、手間の期限・時計は変わらない。今まで手間を数えていなかった分離器 (zero-half・clique など) が使う
#[inline]
pub fn diag_add(n: u64) {
    DIAG.with(|c| c.set(c.get().wrapping_add(n)));
}

/// このスレッドの [`total`] + 診断用の手間 ([`diag_add`]) (診断用)。診断用の手間の 1 単位は `ENOMOTO_T_TICKS_W_DIAG` (既定 2、
/// 単位はビット列の 1 語の xor・隣接の 1 要素ほどの軽い操作で、seymour・nw04 の根で zero-half・implied bound・clique の時間とおよそ合う)
pub fn total_with_diag() -> f64 {
    if diag_weight() > 0.0 {
        return total();
    }
    total() + tunable!("ENOMOTO_T_TICKS_W_DIAG", 2.0, f64) * DIAG.with(|c| c.get()) as f64
}

/// このスレッドの部分 `k` の手間 ([`raw`] の 1 つ)
#[inline]
pub fn raw_one(k: usize) -> u64 {
    RAW.with(|r| r[k].get())
}

/// このスレッドの部分ごとの手間 (診断用)。
pub fn raw() -> [u64; NK] {
    RAW.with(|r| std::array::from_fn(|k| r[k].get()))
}

/// 部分ごとの数 `d` ([`raw`] の差) の重み付きの和 (診断用)
pub fn weigh(d: &[u64; NK]) -> f64 {
    let w = weights();
    (0..NK).map(|k| w[k] * d[k] as f64).sum()
}

/// 部分ごとの手間 `d` (別スレッドで測った [`raw`] の差) をこのスレッドに足す (別スレッドに任せて待った仕事の手間を呼び手に数える)。
pub fn add_raw(d: &[u64; NK]) {
    RAW.with(|r| {
        for k in 0..NK {
            r[k].set(r[k].get().wrapping_add(d[k]));
        }
    });
}

thread_local! {
    /// [`waited`] のうち、手間の合計に足さなかった分
    static WAITED: Cell<f64> = const { Cell::new(0.0) };
    /// 待った手間の、文字 `a`・`b`・`c` ごとの和 (足したかどうかによらない。診断用)
    static WAITS: Cell<[f64; 3]> = const { Cell::new([0.0; 3]) };
}

/// このスレッドが [`add_wait`] に渡した手間の、文字 `a`・`b`・`c` ごとの和 (診断用)
pub fn waits() -> [f64; 3] {
    WAITS.with(|w| w.get())
}

/// `ENOMOTO_MIP_TICKPAR=<文字の並び>` (既定は `abc`。2026-12-27 に既定化、analysis/objub_20261226/leak_4t.md。`0` で前の形): 2 スレッド以上で、別のスレッドに任せて待った手間を
/// 呼び手の手間 ([`total`]) に足す。どの読み手も、使った時間に当たるもの (手間の経過に割合を掛けた予算、段どうしの成果 ÷ 手間、手間あたりの秒)
/// なので、働き手の合計でなく待った長さに当たる分 (一番長い働き手) を足す。計算の量の上限 (プロービングの上限・強分枝の反復の上限) は、
/// どれも今までどおり合計で別に数えている。1 スレッドでは何もしない
/// - `a`: 並列プロービング (`PRBPAR`)
/// - `b`: 先回りの強分枝 (`PARSB`)。逐次の道筋が使った子だけを数える (使わなかった子を数えると、手間が台の混み具合で変わる)
/// - `c`: 根の分離の並列。仕事を早い者勝ちで取る所は、割り振りで揺れないように働き手の平均にする
pub fn tickpar(c: char) -> bool {
    env_str!("ENOMOTO_MIP_TICKPAR").is_none_or(|v| v.contains(c))
}

/// 別のスレッドに任せて待った手間 `ns` を、[`tickpar`] の文字 `c` があれば部分 `k` の手間に足し、なければ控えるだけにする ([`waited`])
pub fn add_wait(c: char, k: usize, ns: f64) {
    if !(ns > 0.0) {
        return;
    }
    if let Some(i) = "abc".find(c) {
        WAITS.with(|w| {
            let mut v = w.get();
            v[i] += ns;
            w.set(v);
        });
    }
    if tickpar(c) {
        add(k, (ns / weights()[k]).round() as u64);
    } else {
        WAITED.with(|w| w.set(w.get() + ns));
    }
}

/// このスレッドの手間と、待った手間で [`total`] に足していない分 ([`add_wait`]) の和
pub fn total_with_wait() -> f64 {
    total_quiet() + WAITED.with(|w| w.get())
}

/// このスレッドに手間の門が付いているか ([`install_gate`])
pub fn has_gate() -> bool {
    HAS_GATE.with(|g| g.get())
}

/// このスレッドの手間の期限 (重み付きの合計) を過ぎたか (期限がなければ偽)。
#[inline]
pub fn over() -> bool {
    let t = total();
    if HAS_GATE.with(|g| g.get()) && gate_check(t) {
        return true;
    }
    let (d, s) = (DEADLINE.with(|d| d.get()), SOFT.with(|d| d.get()));
    // 試作 `ENOMOTO_MIP_RENSWHY` の `x` ([`extend_at`]): 延ばした期限と同じ値の期限は、延長の終わりまでとみなす
    let (bd, bs, until) = EXT.with(|e| e.get());
    let d = if d == bd && until > d { until } else { d };
    let s = if s == bs && until > s { until } else { s };
    t >= d || t >= s
}

/// 試作 `ENOMOTO_MIP_RENSWHY` の `x` (analysis/renswhy_20261228): 手間の期限が `base_d` (SOFT は `base_s`) のままの間は、[`over`] が
/// 期限を `until` とみなす。期限を直接上げると、中の手続きが積んだ期限を戻すとき (`pop_budget`) に元の期限に戻されるので、
/// 期限の値で見分ける (中のサブ MIP が積んだ、より早い期限は延びない)。[`left`] も同じく延ばす ([`deadline`] は延ばさない)
pub fn extend_at(base_d: f64, base_s: f64, until: f64) {
    EXT.with(|e| e.set((base_d, base_s, until)));
}

/// [`extend_at`] を取り消す
pub fn clear_extend() {
    EXT.with(|e| e.set((f64::NAN, f64::NAN, 0.0)));
}

/// 今の SOFT の期限 ([`push_soft`])
pub fn soft() -> f64 {
    SOFT.with(|d| d.get())
}

/// 試作 `ENOMOTO_MIP_HEURBUD`: 今から `budget` (重み付き) を、[`over`] だけが見る期限にする (今の期限より早いときだけ縮める)。[`left`]・
/// [`has_budget`]・[`deadline`] からは見えないので、期限に着かない限り、中のサブ MIP の配分も道筋も変わらない。戻り値は [`pop_soft`] に渡す
pub fn push_soft(budget: f64) -> f64 {
    let prev = SOFT.with(|d| d.get());
    SOFT.with(|d| d.set(prev.min(total() + budget)));
    prev
}

/// [`push_soft`] の前の期限に戻す
pub fn pop_soft(prev: f64) {
    SOFT.with(|d| d.set(prev));
}

/// 試作 `ENOMOTO_MIP_TICKS` の `j` (analysis/timedep_20261114.md の 12.5 節): このスレッドの時計を手間にするか ([`set_vclock`])。
/// 真なら、FJ・Local-MIP・旧来の局所探索の時間の上限・取り分を秒の代わりに手間 ([`total`] × 1e-9 秒) で数える
pub fn vclock() -> bool {
    VCLOCK.with(|v| v.get())
}

pub fn set_vclock(on: bool) {
    VCLOCK.with(|v| v.set(on));
}

thread_local! {
    /// [`with_fj_clock`] の手間の ns と、壁時計の番人
    static FJ_CLOCK: std::cell::Cell<Option<(f64, std::time::Instant)>> = const { std::cell::Cell::new(None) };
}

/// `f` の間、FJ の時計 ([`fj_clock`]) を手間にする (`ENOMOTO_MIP_DET1T` の `J`、1 スレッドの根の FJ)。`net` は壁時計の番人。
/// 手間の合計 [`total`] とは別に数える ([`total`] への足し方を変えると、上限に当たらない問題でも後の判定がずれる)
pub fn with_fj_clock<R>(net: std::time::Instant, f: impl FnOnce() -> R) -> R {
    let c0 = FJ_CLOCK.with(|c| c.replace(Some((0.0, net))));
    let r = f();
    FJ_CLOCK.with(|c| c.set(c0));
    r
}

/// [`with_fj_clock`] の中なら、始めからの手間の ns (番人の時刻を過ぎたら無限大 = どの上限も過ぎている)
pub fn fj_clock() -> Option<f64> {
    FJ_CLOCK.with(|c| c.get()).map(|(ns, net)| if std::time::Instant::now() >= net { f64::INFINITY } else { ns })
}

/// FJ の時計を `ns` 進める ([`with_fj_clock`] の外では何もしない)
pub fn fj_clock_add(ns: f64) {
    FJ_CLOCK.with(|c| if let Some((t, net)) = c.get() { c.set(Some((t + ns, net))) });
}

/// [`vclock`] なら手間の秒 ([`total`] × 1e-9)、そうでなければ `t0` からの壁時計の秒 (経過の比べに使う。基準は呼ぶ側で引く)。
pub fn clock_secs(t0: std::time::Instant) -> f64 {
    if let Some(ns) = fj_clock() {
        return ns * 1e-9;
    }
    if vclock() { total() * 1e-9 } else { t0.elapsed().as_secs_f64() }
}

/// 手間の門 (試作 `ENOMOTO_MIP_TICKS` の `j`): 別スレッド (FJ・Local-MIP) が許された手間 (`granted`、そのスレッドの [`total`]) に
/// 着いたら [`over`] の中で止まって待ち、主が [`Gate::wait_paused`] で止まったのを確かめてから受け渡し箱を読み、[`Gate::grant`] で
/// 次の手間を許す。スレッドの計算は許し方によらず同じで、主が読む時点のスレッドの状態も決まる (止まる点は手間で決まる)。
#[derive(Default)]
pub struct Gate {
    st: std::sync::Mutex<GateState>,
    cv: std::sync::Condvar,
    /// `st.granted` の写し (f64 のビット) と止めの合図 (スレッドの速い道: ロックを取らずに比べる)
    granted_bits: std::sync::atomic::AtomicU64,
    stopped: std::sync::atomic::AtomicBool,
}

#[derive(Default, Clone, Copy)]
pub struct GateState {
    pub granted: f64,
    /// 止まった (か終わった) ときのスレッドの手間
    pub progress: f64,
    pub paused: bool,
    pub done: bool,
    pub stop: bool,
}

impl Gate {
    pub fn new(granted: f64) -> std::sync::Arc<Gate> {
        std::sync::Arc::new(Gate {
            st: std::sync::Mutex::new(GateState { granted, ..Default::default() }),
            cv: std::sync::Condvar::new(),
            granted_bits: std::sync::atomic::AtomicU64::new(granted.to_bits()),
            stopped: std::sync::atomic::AtomicBool::new(false),
        })
    }
    /// 主: スレッドが門で止まるか終わるまで待ち、その時点の状態を返す
    pub fn wait_paused(&self) -> GateState {
        let mut g = self.st.lock().unwrap();
        // 止まった印だけでは足りない: [`Gate::grant`] の後、スレッドが起きて印を下ろすまでの間は前の印が残っていて、許した手間まで
        // 進む前の状態を読んでしまう (analysis/memtree_20261224 の 5.15 節)。止まるときの手間は許した手間以上なので、それも見る
        while !(g.done || (g.paused && g.progress >= g.granted)) {
            g = self.cv.wait(g).unwrap();
        }
        *g
    }
    /// 主: 許す手間を `add` 足す (止まっていれば動き出す)
    pub fn grant(&self, add: f64) {
        let mut g = self.st.lock().unwrap();
        g.granted += add.max(0.0);
        self.granted_bits.store(g.granted.to_bits(), std::sync::atomic::Ordering::Release);
        self.cv.notify_all();
    }
    /// 主: 止めの合図 (門で止まっているスレッドは [`over`] が真を返して抜ける)
    pub fn stop(&self) {
        let mut g = self.st.lock().unwrap();
        g.stop = true;
        self.stopped.store(true, std::sync::atomic::Ordering::Release);
        self.cv.notify_all();
    }
    /// スレッド: 終わった印 ([`GateGuard`] が捨てるときに呼ぶ)
    fn finish(&self) {
        let mut g = self.st.lock().unwrap();
        g.done = true;
        g.progress = total();
        self.cv.notify_all();
    }
}

/// スレッドに門を付ける ([`over`] で止まる)。捨てるときに門を外し、終わった印を付ける (途中で戻っても・panic しても)
pub struct GateGuard(std::sync::Arc<Gate>);

pub fn install_gate(g: std::sync::Arc<Gate>) -> GateGuard {
    GATE.with(|x| *x.borrow_mut() = Some(g.clone()));
    HAS_GATE.with(|h| h.set(true));
    GateGuard(g)
}

impl Drop for GateGuard {
    fn drop(&mut self) {
        GATE.with(|x| *x.borrow_mut() = None);
        HAS_GATE.with(|h| h.set(false));
        self.0.finish();
    }
}

/// 門を見る: 許された手間に着いていれば止まって待つ。止めの合図なら真 (手間の期限を過ぎたのと同じに扱う)
fn gate_check(t: f64) -> bool {
    let Some(gate) = GATE.with(|x| x.borrow().clone()) else { return false };
    // 速い道: まだ許された手間の内で、止めの合図もない
    if !gate.stopped.load(std::sync::atomic::Ordering::Acquire) && t < f64::from_bits(gate.granted_bits.load(std::sync::atomic::Ordering::Acquire)) {
        return false;
    }
    let mut g = gate.st.lock().unwrap();
    if g.stop {
        return true;
    }
    if t < g.granted {
        return false;
    }
    g.paused = true;
    g.progress = t;
    gate.cv.notify_all();
    while t >= g.granted && !g.stop {
        g = gate.cv.wait(g).unwrap();
    }
    g.paused = false;
    g.stop
}

/// このスレッドの手間の期限までの残り (重み付き、期限がなければ +inf)。
pub fn left() -> f64 {
    // 試作 `ENOMOTO_MIP_RENSWHY` の `x` ([`extend_at`]): 延ばした期限は延長の終わりまで (サブ MIP の残り時間・LP の時間の上限もこれで決まる)
    let d = DEADLINE.with(|d| d.get());
    let (bd, _, until) = EXT.with(|e| e.get());
    let d = if d == bd && until > d { until } else { d };
    (d - total()).max(0.0)
}

/// 今から `budget` (重み付き) を手間の期限にして `f` を実行し、元に戻す (今の期限より早いときだけ縮める)。
pub fn with_budget<R>(budget: f64, f: impl FnOnce() -> R) -> R {
    let prev = DEADLINE.with(|d| d.get());
    DEADLINE.with(|d| d.set(prev.min(total() + budget)));
    let r = f();
    DEADLINE.with(|d| d.set(prev));
    r
}

/// 手間の期限を外して `f` を実行し、元に戻す (手間は数え続ける)。返す暫定解の研磨 (`crate::mip` の `polish_in_problem_warm`) の LP は、
/// 呼び出し元 (ヒューリスティクスなど) の手間の期限で数反復で止まると、研磨しないまま見積りで受け取ることになるので、壁時計の期限だけで止める
/// (analysis/nattai_20261125 の 9 節)
pub fn without_budget<R>(f: impl FnOnce() -> R) -> R {
    let prev = DEADLINE.with(|d| d.get());
    let soft = SOFT.with(|d| d.replace(f64::INFINITY));
    DEADLINE.with(|d| d.set(f64::INFINITY));
    let r = f();
    SOFT.with(|d| d.set(soft));
    DEADLINE.with(|d| d.set(prev));
    r
}

/// 今から `budget` (重み付き) を手間の期限にする (今の期限より早いときだけ縮める)。戻り値の前の期限を [`pop_budget`] に渡して戻す。
pub fn push_budget(budget: f64) -> f64 {
    let prev = DEADLINE.with(|d| d.get());
    DEADLINE.with(|d| d.set(prev.min(total() + budget)));
    prev
}

/// [`push_budget`] の前の期限に戻す。
pub fn pop_budget(prev: f64) {
    DEADLINE.with(|d| d.set(prev));
}

/// このスレッドの手間の期限 (重み付きの合計。期限がなければ無限大)。
pub fn deadline() -> f64 {
    DEADLINE.with(|d| d.get())
}

/// このスレッドの手間の期限を `to` まで上げる (今の期限より遅いときだけ。試作 `ENOMOTO_MIP_SUBOUTER` の、成果が出ている間だけ続ける形)。
pub fn raise_deadline(to: f64) {
    DEADLINE.with(|d| d.set(d.get().max(to)));
}

/// このスレッドの手間の期限を `to` まで下げる (今の期限より早いときだけ。試作 `ENOMOTO_MIP_NESTHS` の `b`)。
pub fn lower_deadline(to: f64) {
    DEADLINE.with(|d| d.set(d.get().min(to)));
}

/// このスレッドに手間の期限があるか。
pub fn has_budget() -> bool {
    DEADLINE.with(|d| d.get()).is_finite()
}

/// [`push_budget`] して、捨てるときに元の期限に戻す見張り (途中で戻る関数で使う)。
pub struct BudgetGuard(f64);

impl Drop for BudgetGuard {
    fn drop(&mut self) {
        pop_budget(self.0);
    }
}

/// 今から `budget` を手間の期限にし、戻り値を捨てるときに戻す。
pub fn budget_guard(budget: f64) -> BudgetGuard {
    BudgetGuard(push_budget(budget))
}

/// 部分 `k` の重み (ns / 手間)。
pub fn weight(k: usize) -> f64 {
    weights()[k]
}

/// 診断用: このスレッドの手間の数 (部分ごとの生の数と [`lcg_count`] の数) の写し。[`restore`] で戻すと、その間の仕事を数えなかったことになる
/// (試作の診断 `ENOMOTO_MIP_PRELCG_KNUTH` の潜りが、本体の予算と道筋を変えないため)
pub struct Snap([u64; NK], [u64; LX_N], [u64; LX_N], u64);

pub fn snap() -> Snap {
    // 診断用の手間 ([`diag_add`]) も、`ENOMOTO_MIP_SUBMIP_TICKS` の `d` なら [`total`] に入る
    Snap(raw(), lcg_raw(), lcg_raw_all(), DIAG.with(|c| c.get()))
}

impl Snap {
    /// LP の反復と LU の手間 (生の数)
    pub fn lp_work(&self) -> u64 {
        self.0[LP] + self.0[LU]
    }
}

pub fn restore(s: &Snap) {
    RAW.with(|r| (0..NK).for_each(|k| r[k].set(s.0[k])));
    LX.with(|x| (0..LX_N).for_each(|k| x[k].set(s.1[k])));
    LXA.with(|x| (0..LX_N).for_each(|k| x[k].set(s.2[k])));
    DIAG.with(|c| c.set(s.3));
}

#[cfg(test)]
mod gate_tests {
    use super::*;

    /// 許した直後に待っても、前に止まったときの状態ではなく、許した手間まで進んだ状態が返る
    #[test]
    fn wait_after_grant_sees_the_new_stop() {
        let g = Gate::new(0.0);
        let g2 = g.clone();
        let h = std::thread::spawn(move || {
            let _guard = install_gate(g2);
            while !over() {
                add(LPIT, 1);
            }
        });
        let mut last = g.wait_paused();
        for _ in 0..2000 {
            g.grant(5e4); // LPIT 1 つの手間より大きく
            let st = g.wait_paused();
            assert!(st.progress >= st.granted && st.progress > last.progress, "{} {} {}", st.progress, st.granted, last.progress);
            last = st;
        }
        g.stop();
        h.join().unwrap();
    }
}
