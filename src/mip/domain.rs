//! 変数の定義域 (境界) と、その変更の記録・巻き戻し・制約伝播 (HiGHS の `HighsDomain` に相当)。
//!
//! - 各行について、現在の境界のもとでの活動量の最小値・最大値 (有限部分と無限の項の数) を
//!   保持し、境界が変わるたびに差分で更新する。
//! - 境界の変更はスタックに積み、[`Domain::backtrack_to`] で任意の位置まで戻せる。
//!   分枝のたびに積み、別のノードへ移るときは根まで戻して積み直す。
//! - [`Domain::propagate`] は活動量から各変数の境界を締める (整数変数は丸める)。

use super::problem::{int_lo, int_up, MipProblem};

/// 新しい境界 `v` が今の境界 `old` より意味のある幅 (`eps (1 + |old|)`) だけ締まっているか (`upper` なら上限)。
/// `old` が無限の側だと右辺が ∞ − ∞ = NaN になり、前は無限 → 有限の締まりを必ず捨てていた (analysis/roottreegap_20270102)。
/// 試作 `ENOMOTO_MIP_INFTIGHT=1` (既定は切) で採る。切なら前と同じ (`old` が無限なら偽)
pub(crate) fn tighter(upper: bool, v: f64, old: f64, eps: f64) -> bool {
    tighter_ex(upper, v, old, eps, env_str!("ENOMOTO_MIP_INFTIGHT").is_some_and(|s| s != "0" && s != "off"))
}

fn tighter_ex(upper: bool, v: f64, old: f64, eps: f64, inf: bool) -> bool {
    if old.is_infinite() {
        let t = inf && v.is_finite() && upper == (old > 0.0);
        if t {
            INFTIGHT.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
        }
        return t;
    }
    let w = eps * (1.0 + old.abs());
    if upper { v < old - w } else { v > old + w }
}

/// [`tighter`] で無限 → 有限の締まりを採った数 (全スレッドの合計、発火の数え)
pub(crate) static INFTIGHT: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);

#[cfg(test)]
mod inftight_tests {
    use super::tighter_ex as t;
    const I: f64 = f64::INFINITY;

    #[test]
    fn infinite_sides() {
        for on in [false, true] {
            // 無限 → 有限: スイッチのときだけ採る
            assert_eq!(t(true, 295.0, I, 1e-9, on), on);
            assert_eq!(t(false, -40.0, -I, 1e-9, on), on);
            // 有限 → 無限は緩みなので採らない。両方無限は変わらない
            assert!(!t(true, I, 3.0, 1e-9, on) && !t(false, -I, 3.0, 1e-9, on));
            assert!(!t(true, I, I, 1e-9, on) && !t(false, -I, -I, 1e-9, on));
            // 逆の側の無限 (矛盾した境界) と NaN は採らない
            assert!(!t(true, 1.0, -I, 1e-9, on) && !t(false, 1.0, I, 1e-9, on));
            assert!(!t(true, f64::NAN, I, 1e-9, on) && !t(true, f64::NAN, 1.0, 1e-9, on));
        }
    }

    #[test]
    fn finite_sides_are_unchanged() {
        for on in [false, true] {
            for &(v, o) in &[(1.0, 2.0), (2.0, 2.0), (2.0 - 1e-9, 2.0), (2.0 - 4e-9, 2.0), (-7.0, 1e6), (3.0, 2.0)] {
                assert_eq!(t(true, v, o, 1e-9, on), v < o - 1e-9 * (1.0 + o.abs()));
                assert_eq!(t(false, -v, -o, 1e-9, on), -v > -o + 1e-9 * (1.0 + o.abs()));
            }
        }
    }
}

/// 実行可能性の許容誤差。
pub const FEASTOL: f64 = 1e-6;

/// 診断用 (デバッグ解、analysis/rootgap_20261121 の 8.3): リテラルの組 (列, 上限か, 値) をデバッグ解 `x` がどれだけ外れるかの最大
/// (正なら外れ、0 以下なら全部成り立つ)。衝突がデバッグ解を「切る」かの確かめは許容 1e-6 で見るので、許容の内側の外れ (0 < 外れ <= 1e-6) は
/// 厳密には切っていない見かけの出力になる。これが 1e-9 以下なら本物 (`MIP_DEBUG_SOL:`)、それより大きければ見かけ (`MIP_DBGTOL:`) として分けて出す
pub(crate) fn dbg_lits_gap(x: &[f64], lits: impl Iterator<Item = (usize, bool, f64)>) -> f64 {
    lits.map(|(j, up, v)| if up { x[j] - v } else { v - x[j] }).fold(f64::NEG_INFINITY, f64::max)
}

#[derive(Debug, Clone, Copy)]
struct Change {
    col: usize,
    upper: bool,
    old: f64,
    /// 変更後の値。
    new: f64,
    /// 理由: 伝播した行 (`>= 0`)、または決定 (分枝・ヒューリスティクス・被約費用固定など、`-1`)。
    reason: i32,
    /// 1 本の行の締めだけで無限から有限になった側の変更か ([`Domain::weak`])
    weak: bool,
}

/// 試作 `ENOMOTO_MIP_LEROWINF` の `u`: 境界の変更 (決定を除く) の数と、衝突の説明に選ばれた回数を [弱い変更, ほか] で数える ([`Domain::weak_pays`])
#[derive(Default)]
struct WeakUse {
    made: [u64; 2],
    used: [std::sync::atomic::AtomicU64; 2],
}

impl Clone for WeakUse {
    fn clone(&self) -> Self {
        let u = |i: usize| self.used[i].load(std::sync::atomic::Ordering::Relaxed).into();
        WeakUse { made: self.made, used: [u(0), u(1)] }
    }
}

/// 双対証明の通し番号を入れた理由の値の始まり ([`Domain::set_proof_tag`])。
const PROOF_REASON_BASE: i32 = -1001;
/// 試作 `ENOMOTO_MIP_LCG1` の `o` ([`super::lcg1`]): 目的の伝播で締めた変更の理由 (`Domain::set_obj_tag`)。衝突解析では
/// 呼び出し側の [`ProofLookup`] が目的の行と打ち切り値を返す
pub const OBJ_REASON: i32 = -1000;
/// 試作 `ENOMOTO_MIP_LCG1` の `i`: 含意表 (クリークの含意) の伝播で締めた変更の理由。解析では、締めた文字と同時に成り立たない文字のうち
/// 変更より前に成り立っていたもの 1 つで説明する
pub const IMPL_REASON: i32 = -999;
/// プロービングの融合の段 3 (`ENOMOTO_MIP_PRELCG` の `P`): 片側の含意の表 ([`Domain::add_bound_implications`]) の伝播で締めた変更の理由
/// ([`Domain::bimpl_reason`] が立つ定義域だけ)。解析では、含意の前提の文字 (x_j = v) を成り立たせた変更 (向き)、または相手の境界を
/// 含意の値の外に出した変更 (対偶) 1 つで説明する
pub const BIMPL_REASON: i32 = -998;
/// カットのプールの伝播の、写しの表の番号を入れた理由の値の始まり ([`Domain::set_cut_tag`])。
const CUT_REASON_BASE: i32 = -1_000_000_001;
/// 試作 `ENOMOTO_MIP_CYCRULE` ([`super::cycrule`]): 輪の行 (定義域が持つ表の番号) を理由とする値の始まり。カットの写しの範囲 (10 億個) の下
const CYC_REASON_BASE: i32 = -2_000_000_100;

/// 理由の値が輪の行の番号を持てば、その番号
fn cyc_reason_id(r: i32) -> Option<usize> {
    (r <= CYC_REASON_BASE).then(|| (CYC_REASON_BASE - r) as usize)
}

/// 診断用: 衝突解析で、カットの写しの番号を持つ理由 (`ENOMOTO_MIP_CONFLICT_PROOF_EXPLAIN` (既定) のカットプールの伝播、試作 `ENOMOTO_MIP_ORBITOPE_STATIC=r` の
/// オービトープの固定) を行から説明した回数 (全スレッドの合計)。
pub static CUT_REASON_EXPLAINED: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);

/// 理由の値が双対証明の通し番号を持てば、その番号。
pub fn proof_reason_id(r: i32) -> Option<u64> {
    // 通し番号は 999_000_000 未満 ([`Domain::set_proof_tag`])。その下は [`RC_REASON_BASE`] の範囲
    (r <= PROOF_REASON_BASE && r > PROOF_REASON_BASE - 999_000_000).then(|| (PROOF_REASON_BASE - r) as u64)
}

/// 試作 `ENOMOTO_MIP_LCG1` の `r`: 局所の被約費用固定の理由 (保存した証明の行の通し番号を [`RC_REASON_SPAN`] で割った余り) の始まり
pub const RC_REASON_BASE: i32 = -999_100_000;
/// [`RC_REASON_BASE`] の範囲の幅 (双対証明の範囲 (-999_001_001 まで) とカットの写しの範囲 ([`CUT_REASON_BASE`] 以下) の間)
pub const RC_REASON_SPAN: u64 = 800_000;

/// 診断 (試作 `ENOMOTO_MIP_LCG1`): 衝突解析で遡った変更の数 ([目的の伝播, 含意表, 局所の被約費用固定])。全スレッドの合計
/// 試作 `LCGX` の `e` の数: [最小化した組の数, 最小化の前の変更の数, 除いた変更の数]
pub static LCGX_MIN: [std::sync::atomic::AtomicU64; 3] = [const { std::sync::atomic::AtomicU64::new(0) }; 3];
/// 試作 `ENOMOTO_MIP_LCGCONT=5` の縮約の数 (縮約した組の数、縮約の前の変更の数、除いた変更の数)
pub static REC_MIN: [std::sync::atomic::AtomicU64; 3] = [const { std::sync::atomic::AtomicU64::new(0) }; 3];
pub static LCG1_EXPL: [std::sync::atomic::AtomicU64; 3] = [const { std::sync::atomic::AtomicU64::new(0) }; 3];
/// 診断 (`ENOMOTO_MIP_PRELCG` の `Q`、[`Domain::bimpl_reason`] の定義域だけ): [片側の含意の表の向きで締めた回数, 対偶で締めた回数,
/// 衝突の解析で [`BIMPL_REASON`] の変更を説明した回数, 説明できなかった回数]。全スレッドの合計 (数えるだけ)
pub static BIMPL_COUNT: [std::sync::atomic::AtomicU64; 4] = [const { std::sync::atomic::AtomicU64::new(0) }; 4];
/// 試作 `ENOMOTO_MIP_LIFTEXPL` の数え (出どころ 0 = 木、1 = LCG の探索役): [説明を試した数、持ち上げた説明の数、外した変更の数、
/// 弱い変更に置き換えた数、検算の数、検算で足りなかった数]
pub static LIFT_STATS: [[std::sync::atomic::AtomicU64; 6]; 2] = [const { [const { std::sync::atomic::AtomicU64::new(0) }; 6] }; 2];
/// 診断 `ENOMOTO_MIP_LIFTEXPL_DIAG`: 衝突解析が返した衝突の長さと LBD の分布 (出どころごと)。区切りは [`LIFT_BUCKETS`]。
/// `LIFT_NCONF` は [解析の呼び出しの数、返した衝突の数]
pub static LIFT_LEN_HIST: [[std::sync::atomic::AtomicU64; 8]; 2] = [const { [const { std::sync::atomic::AtomicU64::new(0) }; 8] }; 2];
pub static LIFT_LBD_HIST: [[std::sync::atomic::AtomicU64; 8]; 2] = [const { [const { std::sync::atomic::AtomicU64::new(0) }; 8] }; 2];
pub static LIFT_NCONF: [[std::sync::atomic::AtomicU64; 2]; 2] = [const { [const { std::sync::atomic::AtomicU64::new(0) }; 2] }; 2];
/// 診断 (試作 `ENOMOTO_MIP_LIFTEXPL` の数えを、説明した行の種類で分けたもの。数えるだけ): [出どころ][種類][説明を試した数、持ち上げた説明の数、
/// 外した変更の数、弱い変更に置き換えた数]。種類: 0 問題の行 (伝播の理由・矛盾した行)、1 目的と打ち切り値の行の伝播 ([`OBJ_REASON`])、
/// 2 そのほかの証明・カットの行の伝播、3 目的と打ち切り値の行の矛盾から始めた解析 (LCG の探索役が [`LIFT_OBJ_START`] を立てる)、
/// 4 そのほかの証明の行の矛盾から始めた解析
pub static LIFT_KIND: [[[std::sync::atomic::AtomicU64; 4]; 5]; 2] = [const { [const { [const { std::sync::atomic::AtomicU64::new(0) }; 4] }; 5] }; 2];
/// 数え: LCG の探索役の衝突の解析が、手間の上限 (`CONFLICT_WORK`) に当たった回数 (プロセスの通算。サブ MIP も含む)
pub static LCG_WORK_CAP: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
thread_local! {
    /// [`LIFT_KIND`] の種類 3: 次の解析は目的と打ち切り値の行の矛盾から始まる (LCG の探索役が解析の前に立て、後で下ろす)
    pub static LIFT_OBJ_START: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// 衝突の解析が、手間・長さの上限のほかの理由で説明を作れなかった (活動量が巨大、理由の行がない、始点が空)。呼び手が解析の前に下ろす。
    /// 試作 `ENOMOTO_MIP_TAINTANA` は、これが立った矛盾を大域的に正しいとは扱わない
    pub static ANA_UNSURE: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}
/// 長さ・LBD の分布の区切り (この値以下の最初の箱。最後の箱はそれより大きいもの全部)
pub const LIFT_BUCKETS: [usize; 7] = [1, 2, 3, 5, 10, 20, 50];

/// 試作 `ENOMOTO_MIP_LIFTEXPL` (既定は切、analysis/liftexpl_20261207): 衝突解析で、線形の行で締めた変更の説明 (`explain`) の
/// 余裕 (説明の組の最小活動量 − 必要量) を説明の文字に配り、文字をちょうど要る所まで弱める (Schutt, Feydy, Stuckey, Wallace 2011 の
/// 説明の持ち上げの、境界の記録の上での形)。文字は記録の位置で表すので、弱める先は同じ列・同じ側の前の変更 (前の、弱い値) か、
/// 大域的な境界 (文字を外す)。新しい閾値は置かない (余裕が負にならない範囲で弱める)。
/// 文字: `t` 木の衝突解析で使う、`l` LCG の探索役の衝突解析で使う。配る順: `d` (既定) 決定の段の深い (記録の新しい) 文字から、
/// `c` 寄与の大きい文字から。戻り値は (木で使うか、LCG で使うか、順)
pub fn liftexpl() -> (bool, bool, u8) {
    static V: std::sync::OnceLock<(bool, bool, u8)> = std::sync::OnceLock::new();
    *V.get_or_init(|| {
        let v = env_str!("ENOMOTO_MIP_LIFTEXPL").unwrap_or_default();
        if v == "0" || v == "off" {
            return (false, false, b'd');
        }
        (v.contains('t'), v.contains('l'), if v.contains('c') { b'c' } else { b'd' })
    })
}

/// 診断 `ENOMOTO_MIP_LIFTEXPL_DIAG`: 衝突の長さと LBD の分布を数える (持ち上げの有無によらない。比べの元の既定でも数える)。
/// `h` は分布だけ (時間を測る回用)。ほかの値 (`1` など) は、持ち上げた説明を行の最小活動量でも検算する (足りなければ数えて標準エラーに出す)
pub fn liftexpl_diag() -> bool {
    liftexpl_diag_mode() != 0
}

fn liftexpl_diag_mode() -> u8 {
    static V: std::sync::OnceLock<u8> = std::sync::OnceLock::new();
    *V.get_or_init(|| match env_str!("ENOMOTO_MIP_LIFTEXPL_DIAG") {
        None => 0,
        Some(v) if v == "0" || v == "off" => 0,
        Some(v) if v == "h" => b'h',
        Some(_) => b'c',
    })
}

fn lift_bucket(x: usize) -> usize {
    LIFT_BUCKETS.iter().position(|&b| x <= b).unwrap_or(LIFT_BUCKETS.len())
}

/// 理由の値が局所の被約費用固定の行の番号 (の余り) を持てば、その余り
pub fn rc_reason_id(r: i32) -> Option<u64> {
    (r <= RC_REASON_BASE && i64::from(r) > i64::from(RC_REASON_BASE) - RC_REASON_SPAN as i64).then(|| (RC_REASON_BASE - r) as u64)
}

/// 理由の値がカットの写しの表の番号を持てば、その番号。
pub fn cut_reason_id(r: i32) -> Option<usize> {
    (r <= CUT_REASON_BASE && r > CYC_REASON_BASE).then(|| (CUT_REASON_BASE - r) as usize)
}

/// `ENOMOTO_MIP_CONFLICT_PROOF_EXPLAIN` (既定): 衝突解析で、理由の値 (双対証明の通し番号・カットの写しの番号を入れたもの) から
/// 行を引く関数 (係数と右辺 `sum a_j x_j <= rhs`。もうなければ `None`)。
pub type ProofLookup<'a> = &'a dyn Fn(i32) -> Option<(Vec<(usize, f64)>, f64)>;

/// 伝播で見つかった矛盾の出どころ (衝突解析用)。
#[derive(Clone, Copy, Debug)]
pub enum ConflictSrc {
    /// 行 `i` の最小活動量が上限を超えた (`true`) / 最大活動量が下限を下回った (`false`)。
    Row(usize, bool),
    /// 列 `j` の下限が上限を超えた。
    Col(usize),
    /// 試作 `ENOMOTO_MIP_CYCRULE`: 差分制約の正の輪。番号の輪の行 ([`Domain::cyc_row`]) の最小活動量が右辺を越えた
    Cyc(usize),
}

/// [`Domain::analyze_multi`] の始点: 伝播の矛盾、または破れている証明 `sum coefs x <= rhs`。
#[derive(Clone, Copy)]
pub enum ConflictStart<'a> {
    Src(ConflictSrc),
    Proof(&'a [(usize, f64)], f64),
    /// 試作 `ENOMOTO_MIP_LCG2` ([`super::lcg`]): 全部の文字 (列, 上限か, 値) が成り立っている学んだ節 (同時には成り立たない組)。
    /// 各文字を成り立たせた最後の変更から始める
    Lits(&'a [(usize, bool, f64)]),
}

/// 試作 `ENOMOTO_MIP_BRROW` (analysis/brrow_20270101): 節だけの行の上下限。行 `i` の左辺を刻み `g[i]` で割った `t = a x / g` の範囲で持つ
/// (節の値がない側は無限)。変更は列の記録 `stack` に「何も変えない記録」を 1 つ積み、その位置と前の値を `log` に残して、
/// [`Domain::backtrack_to`] で同じ位置まで戻す
#[derive(Clone, Default)]
struct NodeRows {
    g: std::sync::Arc<Vec<f64>>,
    lo: Vec<f64>,
    up: Vec<f64>,
    /// (`stack` の位置, 行, 上限か, 前の値)
    log: Vec<(usize, usize, bool, f64)>,
    /// LP にまだ写していない行
    changed: Vec<usize>,
    /// 分枝のための式 (行の番号 `p.m + k`、同じ試作の `e`)。`g`・`lo`・`up` も同じ番号で続く
    ex: Vec<std::sync::Arc<BranchExpr>>,
    /// 深さ 0 で締まったまま大域に残った式
    perm: Vec<usize>,
}

/// 分枝のための式 `Σ c_j x_j` (整数列だけ、整数係数)
#[derive(Debug)]
pub struct BranchExpr {
    pub c: Vec<(usize, f64)>,
    /// 式がクリークの一部の和のとき、残りの文字 (`2j` = x_j、`2j + 1` = 1 − x_j)。式の下限が `rest_at` 以上なら全部偽
    pub rest: Vec<u32>,
    pub rest_at: f64,
    /// 候補の種類 (数えるためだけ。0 = 行の一部の和、1 = クリーク、2 = GMI の元の離接)
    pub kind: u8,
}

/// 変数の定義域。
#[derive(Clone)]
pub struct Domain {
    /// 現在の下限・上限。
    pub lo: Vec<f64>,
    pub up: Vec<f64>,
    /// 試作 `ENOMOTO_MIP_BRROW` ([`NodeRows`]): 節だけの行の上下限。`None` なら使わない
    nrows: Option<Box<NodeRows>>,
    /// 行ごとの最小活動量の有限部分と、`-inf` の項の数。
    min_act: Vec<f64>,
    /// `ENOMOTO_MIP_ACTCOMP` ([`actcomp_on`]、既定で使う): 最小・最大の活動量の丸めの誤差 (補償の項)。切ってあれば空
    min_err: Vec<f64>,
    /// 活動量の足し引きに丸めが起きない問題での、境界の大きさの上限 ([`act_exact_bound`])。起きうる問題では負
    act_exact: f64,
    /// `ENOMOTO_MIP_TREEFAST` の `a`・`u` ([`Self::act_comp_fin`]) を使うか
    act_fast: bool,
    act_undo: bool,
    /// `u`: 記録 (`stack`) の変更ごとの、変える前の活動量と補償の項 (列の行の順)。`act_log_at` は (記録の位置, `act_log` の始まり)
    act_log: Vec<(f64, f64)>,
    act_log_at: Vec<(usize, usize)>,
    /// `act_log` の長さの上限 = 行列の非零の数 (控えが問題そのものより大きくならないように。越えたら前の形で足し戻す)
    act_log_cap: usize,
    max_err: Vec<f64>,
    /// 慎重な解き直し ([`careful`]) の間、係数の範囲が広い問題だけ: 行ごとの活動量の丸めの大きさの上界 ([`row_round_err`])。ふだんは、前処理の代入で桁落ちした行があるときだけその誤差 ([`tagged_row_err`])、なければ空 (伝播は変わらない)。
    /// `ENOMOTO_T_MIP_ROUND_ERR`: 0 で使わない、1 (既定) で解き直しの間だけ、2 で常に
    round_err: Option<std::sync::Arc<Vec<f64>>>,
    min_inf: Vec<u32>,
    /// 行ごとの最大活動量の有限部分と、`+inf` の項の数。
    max_act: Vec<f64>,
    max_inf: Vec<u32>,
    /// 変更の記録 (巻き戻し用)。
    stack: Vec<Change>,
    /// 診断 (analysis/lcgbank1t_20261210、HEAD5 の依頼): `lcg_flag_on` の間、記録の変更ごとに「LCG の節が締めた」か (`lcg_cur`) を並べて持つ
    pub lcg_flag_on: bool,
    pub lcg_cur: bool,
    lcg_flag: Vec<bool>,
    /// 試作 (`ENOMOTO_MIP_LCGBANK` の `5`・`6`、analysis/lcgbank1t_20261210。利用者の案): 境界ごとの LCG 由来の印 (1 ビット) を、変更のたびに付ける。
    /// LCG の節の締めは印あり。行の伝播 (理由 `>= 0`) の締めは、その締めに使った行のほかの列の境界 (最小活動量なら係数正の下限・負の上限、
    /// 最大活動量なら逆) のどれかに印があれば印あり。それ以外 (分枝・決定など) は印なし。`mk_old` は記録の変更ごとの前の印 (後戻りで戻す)
    pub mk_on: bool,
    pub mk_lo: Vec<bool>,
    pub mk_up: Vec<bool>,
    mk_old: Vec<bool>,
    /// 試作 `ENOMOTO_MIP_LEROWINF=w`: 1 本の行の締め ([`Self::tighten_le_row`]) だけで無限から有限になった側 (添字は `2 列 + 上限か`、使うまで空)。
    /// 行の伝播が連続列の境界を採るかの判定 ([`Self::propose_upper`]・[`Self::propose_lower`]) では、この側を無限のままとみなす。大きいだけの境界で幅が
    /// 有限になると、採る下限が「境界の 0.1%」から「幅の 30%」に変わり、効いていた境界を捨てる (analysis/rework_20261228 の 8.7 節)
    weak: Vec<bool>,
    /// 印の変わった記録 (記録の位置, 添字, 前の印)。後戻りで戻す
    weak_log: Vec<(usize, usize, bool)>,
    /// 今の締めが 1 本の行によるものか
    weak_cur: bool,
    weak_use: WeakUse,
    /// 印の計算で行を読んだ項の数 (手間の診断)
    pub mk_work: u64,
    /// 印の付いている境界の数 (0 の間は、LCG の節の締めでなければ行を読まずに印なしとする)
    mk_cnt: usize,
    /// 前回 [`Self::take_changed_for_proofs`] から境界が変わった列 (双対証明の差分評価用、`changed` とは別に数える)。
    changed_p: Vec<usize>,
    changed_p_mark: Vec<bool>,
    /// 前回 [`Self::take_changed`] から境界が変わった列。
    changed: Vec<usize>,
    changed_mark: Vec<bool>,
    /// 前回 [`Self::take_changed_for_cutpool`] から境界が変わった列 (カットプールの伝播の活動量の差分更新用。
    /// [`Self::track_cutpool`] を呼ぶまでは数えない)。
    changed_c: Vec<usize>,
    changed_c_mark: Vec<bool>,
    /// 伝播を待つ行。
    queue: Vec<usize>,
    in_queue: Vec<bool>,
    /// 矛盾が見つかったか。
    pub infeasible: bool,
    /// 診断 (`ENOMOTO_MIP_TREEGIVE`、analysis/lcggive_20261211 の B): 含意の表による [境界の変更の数, 含意で矛盾した数] (数えるだけ)
    pub impl_hits: [u64; 2],
    /// 矛盾の出どころ (衝突解析用、巻き戻すと消える)。
    pub conflict: Option<ConflictSrc>,
    /// 今伝播している行 (境界の変更の理由として記録する。伝播の外では `-1`)。
    cur_reason: i32,
    /// `ENOMOTO_MIP_LIT_EXPLAIN=sig` (p2inf_20261119): 衝突解析で、カットの写しの表の理由 (`CUT_REASON_BASE` 以下) の変更を、
    /// 理由のない外からの変更と同じ葉として扱う (遡れる変更に数えない)。既定の偽では遡る
    pub cut_reason_leaf: bool,
    /// 試作 `LCGSYM` の葉の形・二本立て ([`super::lcg`]): カットの写しの表の理由で、解析の行の引き (`proofs`) が `None` を返す変更を、
    /// 遡れない葉として扱う (既定の偽では遡れる変更に数え、引けなければ解析を打ち切る)。LCG の探索役の写しの定義域でだけ立てる
    pub cut_none_leaf: bool,
    /// 衝突解析の出どころ (0 = 木、1 = LCG の探索役)。試作 `ENOMOTO_MIP_LIFTEXPL` の切り替えと数えの区別に使う (LCG の探索役が立てる)
    pub conf_src: u8,
    /// 試作 `ENOMOTO_MIP_PE_SIG` (analysis/slowm_20261119 §17.5): 衝突解析 1 回で遡ってよい双対証明の理由の変更の数 (既定は無制限)
    pub proof_reason_budget: u64,
    /// 試作 `ENOMOTO_MIP_LCGX` の `e` (analysis/lcg_20261202 12 節): 衝突解析で作る節を最小化する (理由が全部、節のより前の文字で
    /// 覆われる文字を除く。LCG の探索役の写しだけで立てる)
    pub minimize: bool,
    /// 試作 `ENOMOTO_MIP_LCGCONT=4` (analysis/lcgdup_20261208 の 8 節): 最初の段 (最後の段の 1-UIP) で、UIP が連続列の変更なら止めずに
    /// 理由で置き換え続け、その段の変更が整数列の変更 1 つになる所 (遅くともその段の決定) で止める。整数列の否定には緩めがないので、
    /// 学んだ節は後戻りの先で必ず伝播で効く。浅い段の文字はそのまま (LCG の探索役の写しだけで立てる)
    pub int_uip: bool,
    /// 試作 `ENOMOTO_MIP_LCGCONT=5` (analysis/lcgdup_20261208 の 10 節): `int_uip` に加えて、学んだ節の浅い段の文字を再帰の自己包摂で縮める
    /// (MiniSat の再帰の最小化の境界の文字の版。理由を遡って、節のほかの文字で覆われる文字を除く)
    pub rec_min: bool,
    /// 試作 `ENOMOTO_MIP_LCGCONT=6` (analysis/lcgdup_20261208 の 12 節): `rec_min` で、長さの上限を縮約の後の長さで比べる (10 節の形 5 の初めの形)。
    /// 偽なら縮約の前の長さで比べ、上限を越える節は縮めずに捨てる (形 4 で溜めに入る節だけを縮める)。また最初の段 (1-UIP) の節だけを縮め、
    /// 覆えなかった変更を覚えて同じたどりを繰り返さない
    pub rec_min_post: bool,
    /// core の段 0 (analysis/lcg_20261202 14 節): 真なら [`Self::analyze_multi_bumps`] は final conflict の解析をする
    /// (どの段でも、伝播による変更を理由で置き換え続け、決定と置き換えられない変更だけの組を 1 つ返す。MiniSat の `analyzeFinal`)。
    /// 頼った打ち切り値は、探索役の側で保守的に決める ([`super::lcg::Under::Unsat`])
    pub final_mode: bool,
    /// 行の伝播で連続列の境界を採る最小の締め幅 (今の幅に対する割合) を、この定義域だけ [`cont_step_frac`] から置き換える
    /// (プロービングの融合の段 2、LCG のプロービングの手の両側の伝播で `Some(0.0)`: 固定点まで締める)
    pub cont_frac: Option<f64>,
    /// 片側の含意の表の伝播の変更に理由 [`BIMPL_REASON`] を付ける (LCG の探索役の定義域だけで立てる。既定の偽では理由を記録しない)
    pub bimpl_reason: bool,
    /// [`Self::take_low_water`] から後に変更の記録が最も短くなったときの長さ (巻き戻しで下がる)。
    low_water: usize,
    /// [`Self::take_low_water_seen`] の側の同じ値 (LCG の「調べ済みの行」の判定用。[`Self::take_low_water`] とは別に下げる)
    low_water_seen: usize,
    /// [`Self::take_low_water_lr`] の側の同じ値 (診断 [`super::leafrow`] 用)
    low_water_lr: usize,
    /// 根に戻ったときに適用する大域的な境界の締め付け (列, 上限か, 値)。
    pending_global: Vec<(usize, bool, f64)>,
    /// `ENOMOTO_MIP_GLOBALFIX` (2026-11-25 から既定) の `b`: 根の伝播が矛盾した (打ち切り値より良い解がない)。以後 `reset_to_root` のたびに矛盾にする
    pub root_dead: bool,
    /// 診断用: デバッグ解 (含意の伝播がデバッグ解を切ったら表示する)。
    pub dbg_sol: Option<std::sync::Arc<Vec<f64>>>,
    /// 根に戻った回数 (活動量の誤差の蓄積を防ぐための定期的な再計算に使う)。
    resets: u64,
    /// 境界を変えた回数 (`ENOMOTO_MIP_LCGBANK` の `h`: 木の推論の数として、LCG の節の割合の分母に使う)
    pub n_set: u64,
    /// `ENOMOTO_MIP_LCGTHREAD` の `g`: [`Self::tighten_global`] で大域的な境界が締まって除いた、列の範囲の割合 ([`vol_cut`]) の和
    /// (0-1 列の固定 1 本 = 1/2 = 長さ 1 の節と同じ物差し)
    pub gtight_w: f64,
    /// 大域的な境界 (根で確定したものと、その後の大域的な締め付けを反映したもの)。
    pub global_lo: Vec<f64>,
    pub global_up: Vec<f64>,
    /// 行ごとの `max_j |a_ij| (u_j - l_j)` (作ったときの境界で。境界は締まるだけなので以後も上界)。
    /// 行の余裕がこれ以上なら、その行からはどの境界も締まらないので走査を省く (HiGHS の capacity threshold)。
    row_cap: Vec<f64>,
    /// 行ごとの、最後に走査したときの境界での |係数| × 幅の最大。境界が締まる間は上から押さえる値の
    /// ままなので、余裕がこれ以上なら走査しても何も締まらない。境界が緩むのは [`Self::backtrack_to`] だけで、そのとき `dcap_log` で戻す (analysis/memtree_20261224)
    dcap: Vec<f64>,
    /// 行ごとの |係数| の最小 (`dcap` と早い見切りを使ってよいかの判定用)。整数列は丸めの余裕が連続列の 1000 倍 (1e-6 と 1e-9) なので、係数を 1000 倍して数える
    row_amin: std::sync::Arc<Vec<f64>>,
    /// `dcap` の変更の記録 (そのときの積み重ねの長さ, 行, 前の値)
    dcap_log: Vec<(u32, u32, f64)>,
    /// 整数列に整数でない境界が入ったことがある (丸めだけで締まりうるので `dcap` を使わない)
    nonint: bool,
    /// 試作 `ENOMOTO_MIP_BIGMPROP` ([`bigmprop`]、analysis/bigm_20261209): 行ごとの大 M の 0-1 列 y (列の番号 + 1、大 M の行でなければ 0)
    bigm: Option<std::sync::Arc<Vec<u32>>>,
    /// `ENOMOTO_MIP_HNFPRE` (既定 `full`。`=bounds`・`=0` では `None`): 整数列の合同式 (上下限の丸めに使う、[`super::hnf::CongTable`])。
    pub cong: Option<std::sync::Arc<super::hnf::CongTable>>,
    /// 含意による伝播 (プロービングの `ENOMOTO_MIP_PROBE_CLIQUE`・`CLQPRB` が [`Self::add_implications`] で入れる): 文字 (`2j` は `x_j = 1`、`2j+1` は `x_j = 0`) ごとの、同時には成り立たない
    /// 文字 ([`MipProblem::conflict_edges`] から作る)。HiGHS のクリーク表の伝播に当たる (行の伝播では見えない、
    /// プロービングで見つけた含意も使う)。
    impl_adj: Option<std::sync::Arc<super::listmap::ListMap>>,
    /// 固定されて、含意を伝播するのを待つ 2 値列。
    impl_queue: Vec<usize>,
    /// 試作 `ENOMOTO_MIP_ROOT_OBJ_PROBE_HULL=2` (analysis/objprobehull_20261124): 0-1 列の値から 0-1 でない列の境界への含意
    /// (`x_j = v ⇒ y >= b` / `y <= b`、変数の境界の式 `y >= l0 + (l1 - l0) x_j` を 2 本の含意に分けたもの) の表。[`BoundImpl`]
    bimpl: Option<std::sync::Arc<BoundImpl>>,
    /// [`Self::bimpl`] の伝播を待つ列 (固定された 0-1 列 = 向き、境界が動いた y = 対偶)
    bimpl_queue: Vec<usize>,
    /// [`Self::bimpl`] で締めた回数 [x_j の固定から y, y の範囲から x_j (対偶)]
    pub bimpl_stats: [u64; 2],
    /// 試作 `ENOMOTO_MIP_CYCRULE` ([`super::cycrule`]): 差分制約の輪の伝播の状態 (使わないか、輪がなければ `None`)
    cyc: Option<Box<super::cycrule::State>>,
    /// 試作 `ENOMOTO_MIP_GRPACT` の `l`・`t` ([`super::grpact::State`]): 選びの組ごとの活動量の伝播の状態
    grp: Option<Box<super::grpact::State>>,
    /// 伝播の途中で作った行 (記録の長さ, (行, 右辺))。`cyc`・`grp` の変更の理由と矛盾の説明に使い、後戻りで捨てる
    dyn_rows: Vec<(u32, std::sync::Arc<(Vec<(usize, f64)>, f64)>)>,
}

/// 0-1 列の値から列の境界への含意の表 ([`Domain::add_bound_implications`])。
#[derive(Clone, Debug, Default)]
pub struct BoundImpl {
    /// 文字 `2j + v` (x_j = v) ごとの (y, 上限か, 値): x_j = v ⇒ y <= 値 (上限) / y >= 値
    pub by_lit: Vec<Vec<(u32, bool, f64)>>,
    /// y ごとの (文字 `2j + v`, 上限か, 値): 同じ含意を y の側から引く (対偶: y の範囲が値を外れたら x_j = 1 - v)
    pub by_col: Vec<Vec<(u32, bool, f64)>>,
}

thread_local! {
    /// 診断 `ENOMOTO_MIP_CONFDEEP_DIAG` ([`super::conflict_pool::confdeep_diag`]): [`Domain::analyze_multi_bumps`] が返した衝突ごとの形
    /// (返した順)。呼ぶ側が取り出す
    /// 同じ診断: 直前の解析の、段ごとの [段, 必要な段の上限 need, 説明に読んだ項, ナノ秒] ([`super::conflict_pool::conflev_work`])
    pub static CONF_LEVW: std::cell::RefCell<Vec<[u64; 4]>> = const { std::cell::RefCell::new(Vec::new()) };
    pub static CONF_META: std::cell::RefCell<Vec<super::conflict_pool::DeepMeta>> = const { std::cell::RefCell::new(Vec::new()) };
    static DEBUG_WORK: std::cell::Cell<u64> = const { std::cell::Cell::new(0) };
    /// 境界を変える・戻すときに更新した行の活動の数 (列の長さの合計、スレッドごと)。`ENOMOTO_MIP_PRESOLVE_WORK` のプロービングの
    /// 手間に足す (行の走査だけでは、長い列の固定が連鎖する問題 (neos-860300) の時間を数えきれない)
    static ACT_WORK: std::cell::Cell<u64> = const { std::cell::Cell::new(0) };
    /// 境界を変える・戻した回数 (スレッドごと、`ENOMOTO_MIP_PRESOLVE_WORK` の較正用)
    static CHG_COUNT: std::cell::Cell<u64> = const { std::cell::Cell::new(0) };
    /// 伝播 1 回の手間の上限で打ち切った回数 (スレッドごと、CLQPRB の診断用)
    static WORK_CUTS: std::cell::Cell<u64> = const { std::cell::Cell::new(0) };
}

/// `ENOMOTO_MIP_WALKIDX` (2026-12-29 から既定は入、`=0`・`off` で前の形。analysis/hang10035、HEAD5 の判断): 節の衝突解析
/// ([`Domain::analyze_multi_bumps`]) の「同じ列・側の前の変更」を、鎖を長く歩くようになったら索引の二分探索で引く。道筋・手間の数は同じ
pub(crate) fn walkidx() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_def!("ENOMOTO_MIP_WALKIDX", "1").is_some())
}

/// [`WORK_CUTS`] の値。
pub fn work_cuts() -> u64 {
    WORK_CUTS.with(|w| w.get())
}

/// [`CHG_COUNT`] の値。
pub fn chg_count() -> u64 {
    CHG_COUNT.with(|w| w.get())
}

/// [`DEBUG_WORK`] の値 ([`Domain::debug_work`] と同じ)。
pub fn scan_work() -> u64 {
    DEBUG_WORK.with(|w| w.get())
}

/// このスレッドの手間の数 [[`ACT_WORK`], [`CHG_COUNT`], [`DEBUG_WORK`], [`WORK_CUTS`]]。[`set_work_counters`] で戻すと、その間の仕事を数えなかったことになる
pub(super) fn work_counters() -> [u64; 4] {
    [act_work(), chg_count(), scan_work(), work_cuts()]
}

/// [`work_counters`] で控えた値に戻す
pub(super) fn set_work_counters(c: [u64; 4]) {
    ACT_WORK.with(|w| w.set(c[0]));
    CHG_COUNT.with(|w| w.set(c[1]));
    DEBUG_WORK.with(|w| w.set(c[2]));
    WORK_CUTS.with(|w| w.set(c[3]));
}

/// [`ACT_WORK`] の値。
pub fn act_work() -> u64 {
    ACT_WORK.with(|w| w.get())
}

/// `ENOMOTO_MIP_GLOBALFIX` (analysis/globalfix_20261124): 値の文字で部品を選ぶ。
/// `a` 根のノード (深さ 0) の整数列の締め付けを大域的な境界に入れる、`b` `reset_to_root` で保留中の大域的な締め付けを置いた後に伝播し切って
/// 大域的な境界にする、`c` 長さ 1 のリテラルの衝突を大域的な固定にする、`k` `c` を整数列だけにしたもの。
/// **2026-11-25 に既定にした: 値 `abc`。`0`・`off` で前の動き (どれも使わない)。** 根拠は analysis/objprop_20261124 の P
/// (同じビルド・同じ機械の既定 d2 との比が 1・4 スレッドとも 0.993、解けた数 128→131・141→140、食い違い 0) と analysis/globalfix_20261124 4 節。
/// 4 スレッドの noswot・10teams の出入りは道筋が変わったことによる揺れ (既定どうしでも 10teams 0.55・noswot 1.35) と見なした
/// (利用者の方針「道筋が変わったことによる害は本質的な害とは見なさない」)。
pub(crate) fn globalfix(c: char) -> bool {
    env_def!("ENOMOTO_MIP_GLOBALFIX", "abc").is_some_and(|v| v.contains(c))
}

/// [`globalfix`] の数え (全スレッドの合計、`ENOMOTO_MIP_LOG` の終わりに出す): [`b` の伝播の回数, `b` で締めた整数列の境界の数,
/// `b` で固定した整数列の数, `b` の矛盾の回数, `a` を当てた回数, `a` で大域にした整数列の境界の数, `a` で固定した整数列の数,
/// `c`・`k` で大域に置いた固定の数, そのうち連続列の数]
pub(crate) static GF_STATS: [std::sync::atomic::AtomicU64; 9] = [const { std::sync::atomic::AtomicU64::new(0) }; 9];

/// 診断 `ENOMOTO_MIP_DIAG_GLOBALAUDIT` (analysis/globalaudit_20261124、既定では使わない。解き方は変えない): 大域的に分かった情報を
/// 捨てている量を数えて `ENOMOTO_MIP_LOG` に出す
pub(crate) fn globalaudit_on() -> bool {
    static F: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *F.get_or_init(|| env_str!("ENOMOTO_MIP_DIAG_GLOBALAUDIT").is_some_and(|v| v != "0"))
}

/// [`globalaudit_on`] の数え (全スレッドの合計): [保留中の大域的な締め付けを置いた根への戻りの回数, 置いた締め付けの数,
/// 捨てた待ち行列を伝播すると締まる整数列の境界の数 (大域的な境界にない), そのうち固定になる整数列の数, その伝播が矛盾した回数,
/// 締まる連続列の境界の数]
pub(crate) static GA_RESET: [std::sync::atomic::AtomicU64; 6] = [const { std::sync::atomic::AtomicU64::new(0) }; 6];

/// [`globalaudit_on`] の数え (全スレッドの合計): [リテラルの衝突をプールに足した数, そのうち (大域的に成り立つリテラルを除いて) 長さ 1 のもの
/// (= 大域的な固定だが、プールに入れるだけで大域的な境界には置かない), 長さ 1 のうち取り込み (ほかのスレッドから) のもの]
pub(crate) static GA_CONF: [std::sync::atomic::AtomicU64; 3] = [const { std::sync::atomic::AtomicU64::new(0) }; 3];

/// [`Domain::tighten_le_row`] で導いた境界の丸めの誤差 `e` のうち、緩める量。`1e-9` 以下は列の許容誤差に十分収まるので 0
/// (大きさのそろった問題の値を変えない)
#[inline]
fn lerow_slack(e: f64) -> f64 {
    if e > 1e-9 { e } else { 0.0 }
}

/// [`Domain::tighten_le_row`] の結果
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum LeRowTighten {
    /// 最小活動度の無限の項が 2 つ以上で、何もしなかった
    Skip,
    /// 最小活動度が右辺を越えた (行が満たせない)
    Infeasible,
    /// 締めた列の数 (締めて空になったら `infeasible` が立つ)
    Done(usize),
}

/// 伝播 1 回の手間の上限。`ENOMOTO_T_DOMAIN_PROP_WORK_MULT` (試作、CLQPRB) はその倍率 (既定 20)
pub(crate) fn prop_limit(p: &MipProblem) -> usize {
    tunable!("ENOMOTO_T_DOMAIN_PROP_WORK_MULT", 20usize, usize) * (p.m + p.n) + 100_000
}

impl Domain {
    #[cfg(test)]
    pub(crate) fn cyc_attach(&mut self, p: &MipProblem) -> bool {
        self.cyc = super::cycrule::data(p).map(|d| Box::new(super::cycrule::State::new(p, d)));
        // 取りこぼしも見るので、手間で休ませない
        if let Some(c) = &mut self.cyc {
            c.grant = u64::MAX / 2;
        }
        self.cyc.is_some()
    }

    /// 番号 `i` の輪の行 `Σ a x ≤ b` (試作 `ENOMOTO_MIP_CYCRULE`。後戻りで消えた番号は `None`)
    pub(crate) fn cyc_row(&self, i: usize) -> Option<&(Vec<(usize, f64)>, f64)> {
        self.dyn_rows.get(i).map(|r| &*r.1)
    }

    /// 理由の値が輪の行なら、その行
    pub(crate) fn cyc_reason_row(&self, r: i32) -> Option<&(Vec<(usize, f64)>, f64)> {
        self.cyc_row(cyc_reason_id(r)?)
    }

    /// 伝播の途中で作った、大域的に正しい行 `row ≤ rhs` を、その行を理由にして伝播する。何も出なければ行は残さない。番号が足りなければ `None`
    fn dyn_row_run(&mut self, p: &MipProblem, row: Vec<(usize, f64)>, rhs: f64, frac: f64) -> Option<LeRowTighten> {
        let (pos, id, saved) = (self.stack.len(), self.dyn_rows.len(), self.cur_reason);
        if id as i64 >= i64::from(CYC_REASON_BASE) - i64::from(i32::MIN) {
            return None;
        }
        let row = std::sync::Arc::new((row, rhs));
        self.dyn_rows.push((pos as u32, row.clone()));
        self.cur_reason = CYC_REASON_BASE - id as i32;
        let res = self.tighten_le_row(p, row.0.iter().copied(), rhs, frac, false, |_| {});
        self.cur_reason = saved;
        match res {
            LeRowTighten::Infeasible => {
                if self.conflict.is_none() {
                    self.conflict = Some(ConflictSrc::Cyc(id));
                }
                self.infeasible = true;
            }
            LeRowTighten::Done(n) if n > 0 => {}
            _ => {
                self.dyn_rows.pop();
            }
        }
        Some(res)
    }

    /// 試作 `ENOMOTO_MIP_GRPACT`: 伝播子を問題 `p` で載せる (`on` が偽なら外す)
    pub(crate) fn grp_attach(&mut self, p: &MipProblem, on: bool) {
        self.grp = if on { super::grpact::State::new(p).map(Box::new) } else { None };
    }

    #[cfg(test)]
    pub(crate) fn grp_mut(&mut self) -> Option<&mut super::grpact::State> {
        self.grp.as_deref_mut()
    }

    /// 試作 `ENOMOTO_MIP_GRPACT`: 行の待ちが空になった所で、動いた列の行を組で見る。行を 1 本でも締めたら真 (ふつうの伝播へ戻る)
    fn grp_run(&mut self, p: &MipProblem, work: &mut usize) -> bool {
        let Some(mut st) = self.grp.take() else { return false };
        let (w0, s0) = (st.stat[4], self.stack.len());
        let frac = self.cont_step();
        for k in st.take() {
            let (i, sg, cap) = st.head(k);
            let (b, act, inf) = if sg > 0.0 { (p.row_up[i], self.min_act[i], self.min_inf[i]) } else { (-p.row_lo[i], -self.max_act[i], self.max_inf[i]) };
            if inf > 1 || (inf == 0 && b - act > cap) {
                continue;
            }
            let pos = self.stack.len();
            let Some((row, rhs)) = st.row(p, k, b + self.row_err(i), frac, &self.lo, &self.up) else { continue };
            // 締めるかは行を作る側が幅を見て決めた (幅が無限の連続列の下限も締めるので、ここでは割合の線を置かない)
            let Some(res) = self.dyn_row_run(p, row, rhs, 0.0) else { continue };
            let n = if let LeRowTighten::Done(n) = res { n } else { 0 };
            st.found(k, n, self.infeasible);
            // `grp` は手元にあるので、締めた列はここで待ちに積む
            for c in pos..self.stack.len() {
                st.note(self.stack[c].col);
            }
            if self.infeasible {
                break;
            }
        }
        *work += (st.stat[4] - w0) as usize;
        self.grp = Some(st);
        self.infeasible || self.stack.len() > s0
    }

    /// 試作 `ENOMOTO_MIP_CYCRULE`: 境界が変わった辺を調べ、輪の行で矛盾・固定を出す。止めたら偽 (矛盾は `infeasible`)
    fn cyc_run(&mut self, p: &MipProblem, stop: &mut Option<&mut dyn FnMut() -> bool>, work: &mut usize) -> bool {
        use super::cycrule::{add, Step};
        let Some(mut st) = self.cyc.take() else { return true };
        st.earn((*work - st.mark) as u64);
        st.settle();
        let (w0, s0, saved) = (st.work, st.split, self.cur_reason);
        let mut going = true;
        while !st.idle() {
            if stop.as_mut().is_some_and(|f| f()) {
                going = false;
                break;
            }
            let (c, conf) = match st.next(&self.lo, &self.up, self.stack.len()) {
                Step::Done => break,
                Step::Pause => {
                    // 途中で成果が出ていれば上限が伸びている
                    st.settle();
                    if st.work > st.grant {
                        break;
                    }
                    continue;
                }
                Step::Conflict(c) => (c, true),
                Step::Fix(c) => (c, false),
            };
            let rw = st.work;
            let Some((row, rhs)) = st.row(p, &c, &|i| self.row_err(i)) else { continue };
            st.work += row.len() as u64;
            st.split[3] += st.work - rw;
            if st.sh.is_some() {
                self.cyc_shadow(p, st.sh.as_mut().unwrap(), &row, rhs, conf);
                continue;
            }
            let pos = self.stack.len();
            let frac = self.cont_step();
            let Some(res) = self.dyn_row_run(p, row, rhs, frac) else { continue };
            debug_assert_eq!(self.cur_reason, saved);
            // `cyc` は手元にあるので、締めた列はここで待ちに積む
            for k in pos..self.stack.len() {
                st.note(self.stack[k].col);
            }
            match res {
                LeRowTighten::Infeasible => {
                    add(self.conf_src, 8, 1);
                    st.found(1, 1);
                }
                LeRowTighten::Done(n) if n > 0 => {
                    add(self.conf_src, 10, n as u64);
                    st.found(1, n as u64);
                }
                _ => {
                    add(self.conf_src, 18, u64::from(conf));
                }
            }
            if self.infeasible {
                break;
            }
        }
        let w = st.work - w0;
        let sp = [0, 1, 3].map(|k| st.split[k] - s0[k]);
        for (k, v) in [(20, sp[0]), (21, sp[1]), (22, w - sp.iter().sum::<u64>().min(w)), (23, sp[2])] {
            add(self.conf_src, k, v);
        }
        add(self.conf_src, 17, w);
        // 診断では手間の時計を進めない (道筋を変えない)
        if st.sh.is_none() {
            *work += w as usize;
        }
        st.mark = *work;
        self.cyc = Some(st);
        going
    }

    /// 診断 `ENOMOTO_MIP_CYCRULE_DIAG`: 輪の行で出るはずの矛盾 (節の長さ)・締めを控える (境界は変えない)
    fn cyc_shadow(&self, p: &MipProblem, sh: &mut super::cycrule::Shadow, row: &[(usize, f64)], rhs: f64, conf: bool) {
        let low = |j: usize, c: f64| if c > 0.0 { c * self.lo[j] } else { c * self.up[j] };
        let act: f64 = row.iter().map(|&(j, c)| low(j, c)).sum();
        if !act.is_finite() {
            return;
        }
        if act > rhs + 1e-6 * (1.0 + rhs.abs()) {
            if sh.conf.is_none() {
                // 大域の境界からの寄与の大きい順に、足りるまで取った文字の数
                let glob = |j: usize, c: f64| if c > 0.0 { c * self.global_lo[j] } else { c * self.global_up[j] };
                let mut base: f64 = row.iter().map(|&(j, c)| glob(j, c)).sum();
                let mut g: Vec<f64> = row.iter().map(|&(j, c)| low(j, c) - glob(j, c)).filter(|&d| d > 0.0).collect();
                g.sort_by(|a, b| b.total_cmp(a));
                let n = g.iter().take_while(|&&d| { let need = base <= rhs + 1e-6 * (1.0 + rhs.abs()); if need { base += d; } need }).count();
                sh.conf = Some((n, self.stack.len()));
            }
            return;
        }
        if conf {
            super::cycrule::add(self.conf_src, 18, 1);
        }
        let gap = rhs - act;
        for &(j, c) in row {
            let (lo, up) = (self.lo[j], self.up[j]);
            if c.abs() * (up - lo) <= gap + 1e-9 * (1.0 + gap.abs()) {
                continue;
            }
            let v = if c > 0.0 { lo + gap / c } else { up + gap / c };
            let v = if p.is_int[j] { if c > 0.0 { int_up(v) } else { int_lo(v) } } else { v };
            let gain = if c > 0.0 { up - v } else { v - lo };
            if gain > if p.is_int[j] { 0.5 } else { (self.cont_step() * (up - lo)).max(1e-6) } {
                sh.fixes.push((j as u32, c > 0.0, v));
            }
        }
    }

    /// 診断: 伝播 1 回の終わりに、輪で出るはずだったものが出ているかを数える (`s0` は始めの記録の長さ、`cut` は手間の上限で切れたか)
    fn cyc_shadow_end(&mut self, p: &MipProblem, s0: usize, work: u64, cut: bool) {
        use super::cycrule::{add, LAST};
        let src = self.conf_src;
        let Some(mut st) = self.cyc.take() else { return };
        let data = st.data.clone();
        if let Some(sh) = st.sh.as_mut() {
            add(src, 0, 1);
            let mut seen = crate::fixhash::HashSet::<(usize, bool)>::default();
            let (mut nc, mut wc, mut rc, mut rw) = (0u64, 0u64, 0u64, 0u64);
            for c in &self.stack[s0.min(self.stack.len())..] {
                let w = p.cols[c.col].len() as u64 + 1;
                nc += 1;
                wc += w;
                if data.is_node[c.col] && !seen.insert((c.col, c.upper)) {
                    rc += 1;
                    rw += w;
                }
            }
            for (k, v) in [(1, nc), (2, wc), (3, work), (4, rc), (5, rw), (6, std::mem::take(&mut sh.rescan))] {
                add(src, k, v);
            }
            LAST.with(|l| l.set(0));
            if self.infeasible {
                add(src, 7, 1);
                if let Some((n, at)) = sh.conf {
                    add(src, 8, 1);
                    add(src, 12, (self.stack.len() - at.min(self.stack.len())) as u64);
                    LAST.with(|l| l.set(n));
                }
            } else if !cut {
                add(src, 8, u64::from(sh.conf.is_some()));
                add(src, 9, u64::from(sh.conf.is_some()));
            }
            if !cut || self.infeasible {
                sh.fixes.sort_by(|a, b| (a.0, a.1).cmp(&(b.0, b.1)));
                sh.fixes.dedup_by_key(|f| (f.0, f.1));
                add(src, 10, sh.fixes.len() as u64);
                if !self.infeasible {
                    let miss = sh.fixes.iter().filter(|f| if f.1 { self.up[f.0 as usize] > f.2 + 1e-6 } else { self.lo[f.0 as usize] < f.2 - 1e-6 }).count();
                    add(src, 11, miss as u64);
                }
                sh.fixes.clear();
                sh.conf = None;
            }
            sh.call += 1;
        }
        self.cyc = Some(st);
    }

    /// これまでに伝播で走査した行の長さの合計 (スレッドごと。ヒューリスティクスの手間の上限に使う)。
    pub fn debug_work(&self) -> u64 {
        DEBUG_WORK.with(|w| w.get())
    }

    /// 問題の境界から作る (伝播はしない)。
    pub fn new(p: &MipProblem) -> Self {
        let mut d = Domain {
            lo: p.col_lo.clone(),
            up: p.col_up.clone(),
            nrows: None,
            min_act: vec![0.0; p.m],
            act_exact: if env_def!("ENOMOTO_MIP_ACTEXACT", "1").is_some() { act_exact_bound(p) } else { -1.0 },
            act_fast: super::solver::treefast('a'),
            act_undo: super::solver::treefast('u'),
            act_log: Vec::new(),
            act_log_at: Vec::new(),
            act_log_cap: p.cols.iter().map(|c| c.len()).sum(),
            min_err: if actcomp_on() { vec![0.0; p.m] } else { Vec::new() },
            max_err: if actcomp_on() { vec![0.0; p.m] } else { Vec::new() },
            round_err: max_row_err(careful(tunable!("ENOMOTO_T_MIP_ROUND_ERR", 1usize, usize)).then(|| row_round_err(p)).flatten(), int_row_err(p, tagged_row_err(p))),
            min_inf: vec![0; p.m],
            max_act: vec![0.0; p.m],
            max_inf: vec![0; p.m],
            stack: Vec::new(),
            impl_hits: [0; 2],
            lcg_flag_on: false,
            lcg_cur: false,
            lcg_flag: Vec::new(),
            mk_on: false,
            mk_lo: Vec::new(),
            mk_up: Vec::new(),
            mk_old: Vec::new(),
            weak: Vec::new(),
            weak_log: Vec::new(),
            weak_cur: false,
            weak_use: WeakUse::default(),
            mk_work: 0,
            mk_cnt: 0,
            changed_p: Vec::new(),
            changed_p_mark: vec![false; p.n],
            changed: Vec::new(),
            changed_mark: vec![false; p.n],
            changed_c: Vec::new(),
            changed_c_mark: Vec::new(),
            queue: Vec::new(),
            in_queue: vec![false; p.m],
            infeasible: false,
            conflict: None,
            cur_reason: -1,
            cut_reason_leaf: false,
            cut_none_leaf: false,
            conf_src: 0,
            proof_reason_budget: u64::MAX,
            minimize: false,
            int_uip: false,
            rec_min: false,
            rec_min_post: false,
            final_mode: false,
            cont_frac: None,
            bimpl_reason: false,
            low_water: 0,
            low_water_seen: 0,
            low_water_lr: 0,
            pending_global: Vec::new(),
            root_dead: false,
            dbg_sol: None,
            resets: 0,
            n_set: 0,
            gtight_w: 0.0,
            global_lo: p.col_lo.clone(),
            global_up: p.col_up.clone(),
            impl_adj: None,
            impl_queue: Vec::new(),
            bimpl: None,
            bimpl_queue: Vec::new(),
            bimpl_stats: [0; 2],
            grp: None,
            dyn_rows: Vec::new(),
            cyc: if super::cycrule::mode() == 0 { None } else { super::cycrule::data(p).map(|d| Box::new(super::cycrule::State::new(p, d))) },
            cong: super::hnf::table_for(p),
            bigm: bigm_table(p),
            dcap: vec![f64::INFINITY; p.m],
            row_amin: std::sync::Arc::new(p.rows.iter().map(|r| r.iter().map(|t| if p.is_int[t.0] { 1e3 * t.1.abs() } else { t.1.abs() }).fold(f64::INFINITY, f64::min)).collect()),
            dcap_log: Vec::new(),
            nonint: (0..p.n).any(|j| p.is_int[j] && (nonint(p.col_lo[j]) || nonint(p.col_up[j]))),
            row_cap: if env_str!("ENOMOTO_MIP_NO_ROWCAP").is_some() { vec![f64::INFINITY; p.m] } else { p.rows.iter().map(|r| r.iter().map(|&(j, a)| a.abs() * (p.col_up[j] - p.col_lo[j])).fold(0.0f64, f64::max)).collect() },
        };
        // 問題の境界が許容誤差の範囲で交差していたら (前処理の丸め。h80x6320d で下限 21.0、上限 20.999999999999932)
        // 上限を下限にそろえる (`set_bound` と同じ。交差したままだと `x.clamp(lo, up)` が panic する)
        for j in 0..p.n {
            if d.lo[j] > d.up[j] && d.lo[j] <= d.up[j] + bound_tol(d.lo[j]) {
                d.up[j] = d.lo[j];
                d.global_up[j] = d.lo[j];
            }
        }
        d.recompute_activities(p);
        for i in 0..p.m {
            d.mark_row(i);
        }
        for j in 0..p.n {
            if d.lo[j] > d.up[j] + bound_tol(d.lo[j]) {
                d.infeasible = true;
            }
        }
        d
    }

    fn recompute_activities(&mut self, p: &MipProblem) {
        self.act_log_clear();
        for i in 0..p.m {
            let (mut mn, mut mni, mut mx, mut mxi) = (0.0, 0u32, 0.0, 0u32);
            for &(j, a) in &p.rows[i] {
                let (cmin, cmax) = if a > 0.0 { (a * self.lo[j], a * self.up[j]) } else { (a * self.up[j], a * self.lo[j]) };
                if act_fin(cmin) {
                    mn += cmin;
                } else {
                    mni += 1;
                }
                if act_fin(cmax) {
                    mx += cmax;
                } else {
                    mxi += 1;
                }
            }
            self.min_act[i] = mn;
            if !self.min_err.is_empty() {
                self.min_err[i] = 0.0;
                self.max_err[i] = 0.0;
            }
            self.min_inf[i] = mni;
            self.max_act[i] = mx;
            self.max_inf[i] = mxi;
        }
    }

    /// 変更の記録の長さ (巻き戻し位置として使う)。
    /// 記録の位置 `pos` より後の境界の変更 (列, 上限か, 変更後の値)。同じ列・側が何度も変わったら最後のものが後に来る。
    /// 診断用: 列 `j` の側 `upper` の境界を最後に変えた記録 (位置, 理由, 変更前, 変更後)。記録になければ `None` (根の状態の境界)。
    pub fn last_change_of(&self, j: usize, upper: bool) -> Option<(usize, i64, f64, f64)> {
        self.stack.iter().enumerate().rev().find(|(_, c)| c.col == j && c.upper == upper).map(|(k, c)| (k, c.reason as i64, c.old, c.new))
    }

    /// 試作 `ENOMOTO_MIP_LCG1` の `w`・`b`: リテラル (列, 上限か, 値) ごとの、その (列, 側) を最後に変えた記録の位置 (記録になければ `None`) と
    /// 決定の段 (その位置までの決定 (理由 `-1`) の数。記録になければ 0)
    /// 文字ごとの (その列・向きの最後の変更の位置, その位置までの決定 (理由 -1) の数)。
    /// 記録を 1 度だけ前から読む (前は文字ごとに記録を後ろから探し、長い節・長い記録で 文字 × 記録 の手間になっていた。
    /// 前処理の LCG の nw04 で 1 回に 150 秒。analysis/prelcg_20261206 の 11 節)。返す値は前と同じ
    pub fn lit_pos_levels(&self, lits: &[(usize, bool, f64)]) -> Vec<(Option<usize>, u32)> {
        let mut out: Vec<(Option<usize>, u32)> = vec![(None, 0); lits.len()];
        if lits.is_empty() {
            return out;
        }
        // (列, 向き) → 文字の番号 (同じ列・向きの文字が 2 つあれば両方に同じ値を入れる)
        let mut key: Vec<((usize, bool), usize)> = lits.iter().enumerate().map(|(i, &(j, up, _))| ((j, up), i)).collect();
        key.sort_unstable();
        let (cmin, cmax) = (key[0].0 .0, key[key.len() - 1].0 .0);
        let mut ndec = 0u32;
        for (k, c) in self.stack.iter().enumerate() {
            if c.reason == -1 {
                ndec += 1;
            }
            if c.col < cmin || c.col > cmax {
                continue;
            }
            let lo = key.partition_point(|e| e.0 < (c.col, c.upper));
            for e in &key[lo..] {
                if e.0 != (c.col, c.upper) {
                    break;
                }
                out[e.1] = (Some(k), ndec);
            }
        }
        out
    }

    pub fn changes_since(&self, pos: usize) -> impl Iterator<Item = (usize, bool, f64)> + '_ {
        self.stack[pos.min(self.stack.len())..].iter().map(|c| (c.col, c.upper, c.new))
    }

    /// [`Self::changes_since`] に、変える前の値を足したもの (列, 上限側か, 前の値, 新しい値)
    pub(crate) fn changes_full(&self, pos: usize) -> impl DoubleEndedIterator<Item = (usize, bool, f64, f64)> + '_ {
        self.stack[pos.min(self.stack.len())..].iter().map(|c| (c.col, c.upper, c.old, c.new))
    }

    /// `ENOMOTO_MIP_LCGCREEP` ([`super::lcg::lcg_creep`]) の守り。固定点まで伝播をくり返す所 (LCG の探索・空間の見積もり・プロービング・
    /// 節の簡単化・節の溜めと論理の制約の伝播・木のノード) で共通に使う: 1 回の伝播が手間の上限で打ち切られ (`cuts0` は前の [`work_cuts`])、記録の位置 `from` より後に動いた列が
    /// 1 つ以上あり、全部が今も片側の無限な整数列なら真。上限のない整数列どうしの押し上げは固定点に着かないので、呼ぶ側はくり返しをやめる
    pub fn creeping(&self, p: &MipProblem, from: usize, cuts0: u64, site: &str) -> bool {
        let r = super::lcg::lcg_creep()
            && work_cuts() != cuts0
            && self.stack.len() > from
            && self.stack[from..].iter().all(|c| p.is_int[c.col] && !(self.lo[c.col].is_finite() && self.up[c.col].is_finite()));
        if r && env_str!("ENOMOTO_MIP_LOG").is_some() {
            eprintln!("MIP: LCGCREEP ({site}): only integer columns with an infinite side moved in a propagation cut by its work cap ({} changes)", self.stack.len());
        }
        r
    }

    /// `ENOMOTO_MIP_LCGCREEP` の `n` ([`super::lcg::lcg_creep_far`]、既定): [`Self::creeping`] の「幅が無限」の代わりに、終わりまでに要る周の数で決める。
    /// 手間の上限で打ち切られ、`from` より後に動いた列が全部まだ固定されていない整数列で、固定までに要る周の数 (残りの幅 ÷ この周に縮んだ幅) が、
    /// どの列も行と列の数の和を超えるなら真 (行から列へ 1 度ずつ伝わる連鎖の長さの程度を超える)。台のメモリの量によらない
    pub fn creeping_far(&self, p: &MipProblem, from: usize, cuts0: u64) -> bool {
        if !super::lcg::lcg_creep_far() {
            return false;
        }
        let Some((rounds, nc)) = self.far_rounds(p, from, cuts0) else { return false };
        let r = rounds > (p.n + p.m) as f64;
        if r && env_str!("ENOMOTO_MIP_LOG").is_some() {
            eprintln!("MIP: LCGCREEP (search, far): {nc} integer columns need {rounds:.3e} more rounds of {} changes ({} rows + columns)", self.stack.len() - from, p.n + p.m);
        }
        r
    }

    /// 試作 `ENOMOTO_MIP_PRCAP` の `b` ([`super::prelcg::prcap`]): [`Self::creeping_far`] と同じ形 (手間の上限で打ち切られ、動いた列が
    /// 全部まだ固定されていない整数列) で、固定までに要る周の数 × この周の手間 `spent` が、回の残りの予算 `rest` を超えるなら真。
    /// 行と列の数の和の代わりに残りの予算と比べる (伝播が予算の中で終わらないと見込めたら、終わるのを待たずにやめる)
    pub fn creeping_over(&self, p: &MipProblem, from: usize, cuts0: u64, spent: f64, rest: f64) -> bool {
        let Some((rounds, nc)) = self.far_rounds(p, from, cuts0) else { return false };
        let r = rounds * spent > rest;
        if r && env_str!("ENOMOTO_MIP_LOG").is_some() {
            eprintln!("MIP: PRCAP b: {nc} integer columns need {rounds:.3e} more rounds of {spent:.3e} ticks, over the rest of the budget {rest:.3e}");
        }
        r
    }

    /// [`Self::creeping_far`] と [`Self::creeping_over`] の共通: 打ち切られた伝播で `from` より後に動いた列が全部まだ固定されていない整数列なら、
    /// (固定までに要る周の数の最小 (残りの幅 ÷ この周に縮んだ幅), 動いた列の数)
    fn far_rounds(&self, p: &MipProblem, from: usize, cuts0: u64) -> Option<(f64, usize)> {
        if work_cuts() == cuts0 || self.stack.len() <= from {
            return None;
        }
        let ch = &self.stack[from..];
        if ch.iter().any(|c| !p.is_int[c.col] || self.lo[c.col] >= self.up[c.col]) {
            return None;
        }
        // 列ごとの縮んだ幅 (変更 1 件ごとの動きの和)
        let mut mv: std::collections::BTreeMap<usize, f64> = Default::default();
        for c in ch {
            *mv.entry(c.col).or_default() += (c.new - c.old).abs();
        }
        let rounds = mv.iter().map(|(&j, &m)| if m.is_finite() { (self.up[j] - self.lo[j]) / m } else { 0.0 }).fold(f64::INFINITY, f64::min);
        Some((rounds, mv.len()))
    }

    /// 前回呼んでから記録が最も短くなったときの長さを返し、今の長さから数え直す。
    pub fn take_low_water(&mut self) -> usize {
        let l = self.low_water.min(self.stack.len());
        self.low_water = self.stack.len();
        l
    }

    /// [`Self::take_low_water`] と同じ形の、LCG の「調べ済みの行」([`super::lcg::RowSeen`]) 用
    pub(crate) fn take_low_water_seen(&mut self) -> usize {
        let l = self.low_water_seen.min(self.stack.len());
        self.low_water_seen = self.stack.len();
        l
    }

    /// [`Self::take_low_water_seen`] と同じ形の、診断 [`super::leafrow`] 用
    pub(crate) fn take_low_water_lr(&mut self) -> usize {
        let l = self.low_water_lr.min(self.stack.len());
        self.low_water_lr = self.stack.len();
        l
    }

    /// 試作 `ENOMOTO_MIP_TC` の `r`・`a`: 変更の記録のうち理由が `reasons` のどれかの整数列の境界の変更を、列と向きごとに最後の (最も締まった) 値で返す
    pub fn tagged_int_changes(&self, p: &MipProblem, reasons: &[i32]) -> Vec<(usize, bool, f64)> {
        let mut out: Vec<(usize, bool, f64)> = Vec::new();
        for ch in &self.stack {
            if !reasons.contains(&ch.reason) || !p.is_int[ch.col] {
                continue;
            }
            match out.iter_mut().find(|e| e.0 == ch.col && e.1 == ch.upper) {
                Some(e) => e.2 = ch.new,
                None => out.push((ch.col, ch.upper, ch.new)),
            }
        }
        out
    }

    /// 記録の位置 `pos` から後の変更 (列, 上限か, 変更の前の値, 変更の後の値, 理由)
    pub(super) fn trail(&self, pos: usize) -> impl Iterator<Item = (usize, bool, f64, f64, i32)> + '_ {
        self.stack[pos..].iter().map(|c| (c.col, c.upper, c.old, c.new, c.reason))
    }

    pub fn stack_len(&self) -> usize {
        self.stack.len()
    }

    /// 記録の `pos` 番目から後の変更の列 (同じ列が何度も出る)
    pub fn changed_since(&self, pos: usize) -> impl Iterator<Item = usize> + '_ {
        self.stack[pos.min(self.stack.len())..].iter().map(|c| c.col)
    }

    /// [`Self::mk_on`] を始める (列の数の印の表を用意する)
    pub fn mk_start(&mut self, n: usize) {
        if !self.mk_on {
            self.mk_on = true;
            self.mk_lo = vec![false; n];
            self.mk_up = vec![false; n];
        }
    }

    /// 列 `j` の境界 (`upper`) を今の理由で締めるときの印 ([`Self::mk_on`])
    fn mark_of(&mut self, p: &MipProblem, j: usize, upper: bool) -> bool {
        if self.lcg_cur {
            return true;
        }
        if self.mk_cnt == 0 {
            return false;
        }
        let r = self.cur_reason;
        if r < 0 || r as usize >= p.m {
            return false;
        }
        let row = &p.rows[r as usize];
        self.mk_work += row.len() as u64;
        let ak = row.iter().find(|e| e.0 == j).map_or(0.0, |e| e.1);
        let use_min = upper == (ak > 0.0);
        row.iter().any(|&(k, a)| k != j && a != 0.0 && if use_min == (a > 0.0) { self.mk_lo[k] } else { self.mk_up[k] })
    }

    /// 伝播の矛盾 ([`Self::conflict`]) の行で使った境界 (列の矛盾なら両側) に印があるか ([`Self::mk_on`])
    pub fn conflict_marked(&self, p: &MipProblem) -> bool {
        if !self.mk_on {
            return false;
        }
        match self.conflict {
            Some(ConflictSrc::Row(i, min)) if i < p.m => p.rows[i].iter().any(|&(k, a)| a != 0.0 && if min == (a > 0.0) { self.mk_lo[k] } else { self.mk_up[k] }),
            Some(ConflictSrc::Col(j)) if j < p.n => self.mk_lo[j] || self.mk_up[j],
            _ => false,
        }
    }

    /// 診断 (analysis/lcgbank1t_20261210): 記録を前から辿り、変更ごとに LCG 由来の印を付けて、今の境界 (列, 上限か) の印を返す
    /// ([1 ビット, 割合] の組。記録にない境界は 0)。LCG の節が締めた変更は 1。行の伝播 (理由 `>= 0`) で締めた変更は、その締めに使った
    /// 行のほかの列の境界 (最小活動量なら係数正の下限・負の上限、最大活動量なら逆) の印から: 1 ビットはどれかに印があれば 1、割合は印の平均。
    /// それ以外 (分枝・決定・目的・証明・含意など) は 0。あわせて記録の変更のうち印の付いたものの数と、割合の和を返す
    pub fn lcg_marks(&self, p: &MipProblem) -> (Vec<[f32; 2]>, Vec<[f32; 2]>, usize, f64, usize) {
        let n = p.n;
        let mut lo = vec![[0.0f32; 2]; n];
        let mut up = vec![[0.0f32; 2]; n];
        let (mut nbit, mut sfrac) = (0usize, 0.0f64);
        for (k, c) in self.stack.iter().enumerate() {
            let m = if self.lcg_flag.get(k).copied().unwrap_or(false) {
                [1.0, 1.0]
            } else if c.reason >= 0 && (c.reason as usize) < p.m {
                let row = &p.rows[c.reason as usize];
                let ak = row.iter().find(|e| e.0 == c.col).map_or(0.0, |e| e.1);
                let use_min = c.upper == (ak > 0.0);
                let (mut any, mut sum, mut cnt) = (false, 0.0f32, 0usize);
                for &(j, a) in row {
                    if j == c.col || a == 0.0 {
                        continue;
                    }
                    let side_lo = if use_min { a > 0.0 } else { a < 0.0 };
                    let mk = if side_lo { lo[j] } else { up[j] };
                    any |= mk[0] > 0.0;
                    sum += mk[1];
                    cnt += 1;
                }
                [if any { 1.0 } else { 0.0 }, if cnt > 0 { sum / cnt as f32 } else { 0.0 }]
            } else {
                [0.0, 0.0]
            };
            nbit += usize::from(m[0] > 0.0);
            sfrac += f64::from(m[1]);
            if c.upper {
                up[c.col] = m;
            } else {
                lo[c.col] = m;
            }
        }
        (lo, up, nbit, sfrac, self.stack.len())
    }

    /// `ENOMOTO_MIP_LCGTBL` (既定) (analysis/lcg_20261202 34 節): 記録の `from` から後の変更のうち、カットの写しの表の理由
    /// ([`Self::set_cut_tag`]) で番号が `off` 以上のものの、番号 − `off` の最小。`from` まで戻すと、表のそれより後の行は指されなくなる
    pub fn min_cut_tag_since(&self, from: usize, off: usize) -> Option<usize> {
        self.stack.get(from..)?.iter().filter_map(|c| cut_reason_id(c.reason)).filter(|&i| i >= off).map(|i| i - off).min()
    }

    /// `ENOMOTO_MIP_LCGTBL` (既定) (analysis/lcg_20261202 34 節): 記録の `from` から後の変更のうち、カットの写しの表の理由で番号が `off` 以上の
    /// ものを `map` (番号 − `off` → 新しい番号 − `off`) で付け替える。`map` の外・`u32::MAX` は付け替えない (呼ぶ側が生きた番号だけを渡す)
    pub fn remap_cut_tags(&mut self, from: usize, off: usize, map: &[u32]) {
        for c in self.stack.iter_mut().skip(from) {
            if let Some(i) = cut_reason_id(c.reason).filter(|&i| i >= off) {
                if let Some(&m) = map.get(i - off).filter(|&&m| m != u32::MAX) {
                    c.reason = CUT_REASON_BASE - (off + m as usize) as i32;
                }
            }
        }
    }

    /// `from` から後の記録の各変更について、カットの写しの表の理由の番号 (`off` 以上なら番号 − `off`) を `f` に渡す
    pub fn for_cut_tags_since(&self, from: usize, off: usize, mut f: impl FnMut(usize)) {
        for c in self.stack.iter().skip(from) {
            if let Some(i) = cut_reason_id(c.reason).filter(|&i| i >= off) {
                f(i - off);
            }
        }
    }

    /// 診断 `ENOMOTO_MIP_LCGMEM`: [`Self::min_cut_tag_since`] の最大の側
    pub fn max_cut_tag_since(&self, from: usize, off: usize) -> Option<usize> {
        self.stack.get(from..)?.iter().filter_map(|c| cut_reason_id(c.reason)).filter(|&i| i >= off).map(|i| i - off).max()
    }

    /// 行の伝播で連続列の境界を採る最小の締め幅 (今の幅に対する割合): [`Self::cont_frac`] があればそれ、なければ [`cont_step_frac`]
    pub fn cont_step(&self) -> f64 {
        self.cont_frac.unwrap_or_else(cont_step_frac)
    }

    /// 診断 `ENOMOTO_MIP_LCGMEM` (analysis/savsched_oom_20261211): `from` から後の記録の内訳
    /// [整数列の変更, 連続列の変更, 変更のあった列の数, 1 列の変更の最大, その列, 理由なし (決定) の数]
    pub fn stack_profile(&self, p: &MipProblem, from: usize) -> [u64; 6] {
        let mut cnt: crate::fixhash::HashMap<usize, u64> = crate::fixhash::HashMap::default();
        let (mut ni, mut nc, mut nd) = (0u64, 0u64, 0u64);
        let mut rs: std::collections::BTreeMap<i32, u64> = Default::default();
        for c in self.stack.iter().skip(from) {
            if p.is_int[c.col] { ni += 1 } else { nc += 1 }
            if c.reason == -1 { nd += 1 }
            if !p.is_int[c.col] {
                *rs.entry(if c.reason >= 0 { 0 } else { c.reason }).or_default() += 1;
            }
            *cnt.entry(c.col).or_default() += 1;
        }
        let (mj, mx) = cnt.iter().max_by_key(|(_, v)| **v).map_or((0, 0), |(j, v)| (*j, *v));
        eprintln!("MIP: LCGMEM stack continuous changes by reason (0 = rows): {rs:?}");
        [ni, nc, cnt.len() as u64, mx, mj as u64, nd]
    }

    /// 診断 `ENOMOTO_MIP_LCGMEM`: 記録の列の (長さ, 容量のバイト)
    pub fn stack_mem(&self) -> (usize, usize) {
        (self.stack.len(), self.stack.capacity() * std::mem::size_of::<Change>())
    }

    /// 根の状態 (記録を全部巻き戻した境界) を返す。
    /// [`Self::root_bounds`] を、渡した配列に書く (配列を使い回す。`ENOMOTO_MIP_TREEFAST` の `r`)
    pub fn root_bounds_into(&self, lo: &mut Vec<f64>, up: &mut Vec<f64>) {
        lo.clone_from(&self.lo);
        up.clone_from(&self.up);
        for c in self.stack.iter().rev() {
            if c.upper {
                up[c.col] = c.old;
            } else {
                lo[c.col] = c.old;
            }
        }
    }

    pub fn root_bounds(&self) -> (Vec<f64>, Vec<f64>) {
        let (mut lo, mut up) = (self.lo.clone(), self.up.clone());
        for c in self.stack.iter().rev() {
            if c.upper {
                up[c.col] = c.old;
            } else {
                lo[c.col] = c.old;
            }
        }
        (lo, up)
    }

    /// LP へ反映していない境界の変更があるか ([`Self::take_changed`] の前)。
    pub fn has_changed(&self) -> bool {
        !self.changed.is_empty()
    }

    /// 前回呼んでから境界が変わった列を取り出す (LP への反映用)。
    pub fn take_changed(&mut self) -> Vec<usize> {
        for &j in &self.changed {
            self.changed_mark[j] = false;
        }
        std::mem::take(&mut self.changed)
    }

    fn mark_changed(&mut self, j: usize) {
        if !self.changed_mark[j] {
            self.changed_mark[j] = true;
            self.changed.push(j);
        }
        if !self.changed_p_mark[j] {
            self.changed_p_mark[j] = true;
            self.changed_p.push(j);
        }
        if !self.changed_c_mark.is_empty() && !self.changed_c_mark[j] {
            self.changed_c_mark[j] = true;
            self.changed_c.push(j);
        }
    }

    /// 境界が変わった列をカットプールの伝播のためにも数え始める ([`Self::take_changed_for_cutpool`])。
    pub fn track_cutpool(&mut self, n: usize) {
        if self.changed_c_mark.is_empty() {
            self.changed_c_mark = vec![false; n];
            self.changed_c.clear();
        }
    }

    /// 前回呼んでから境界が変わった列を取り出す (カットプールの伝播の差分評価用)。
    pub fn take_changed_for_cutpool(&mut self) -> Vec<usize> {
        for &j in &self.changed_c {
            self.changed_c_mark[j] = false;
        }
        std::mem::take(&mut self.changed_c)
    }

    /// 前回呼んでから境界が変わった列を取り出す (双対証明の差分評価用)。
    pub fn take_changed_for_proofs(&mut self) -> Vec<usize> {
        for &j in &self.changed_p {
            self.changed_p_mark[j] = false;
        }
        std::mem::take(&mut self.changed_p)
    }

    /// 記録の位置 `pos` より後に境界が変わった列の行を、伝播の待ち行列に積み直す (プロービングの融合の段 2: 締めの規則を変えて
    /// 伝播を続けるため)
    pub fn requeue_since(&mut self, p: &MipProblem, pos: usize) {
        let cols: Vec<usize> = self.stack[pos.min(self.stack.len())..].iter().map(|c| c.col).collect();
        for j in cols {
            for &(i, _) in &p.cols[j] {
                self.mark_row(i);
            }
        }
    }

    /// 診断 `ENOMOTO_MIP_DIAG_S3SHADOW` ([`super::s3shadow`]): 写しの上で、連続列の締めの幅の下限を緩めながら全部の行を伝播する。手間の数は元に戻す
    pub(super) fn s3_shadow(&self, p: &MipProblem) -> [super::s3shadow::Step; 4] {
        let snap = crate::ticks::snap();
        let (a0, c0, d0, w0) = (act_work(), chg_count(), DEBUG_WORK.with(|w| w.get()), work_cuts());
        let mut d = self.clone();
        let mut out: [super::s3shadow::Step; 4] = Default::default();
        for (s, &f) in out.iter_mut().zip(&super::s3shadow::FRACS) {
            let (k0, t0, cut0) = (d.stack.len(), crate::ticks::work_clock(), work_cuts());
            // 先頭の段は定義域の今の決まり (既定 0.3) のまま
            if f < super::s3shadow::FRACS[0] {
                d.cont_frac = Some(f);
            }
            for i in 0..p.m {
                d.mark_row(i);
            }
            s.ran = true;
            s.inf = !d.propagate(p);
            s.cap = work_cuts() > cut0;
            s.work = crate::ticks::work_clock() - t0;
            for c in &d.stack[k0..] {
                if p.is_int[c.col] {
                    s.ints.push((c.col, c.upper, c.new));
                    s.n_fix += (d.lo[c.col] == d.up[c.col]) as usize;
                } else {
                    s.n_cont += 1;
                }
            }
            if s.inf {
                break;
            }
        }
        ACT_WORK.with(|w| w.set(a0));
        CHG_COUNT.with(|w| w.set(c0));
        DEBUG_WORK.with(|w| w.set(d0));
        WORK_CUTS.with(|w| w.set(w0));
        crate::ticks::restore(&snap);
        out
    }

    fn mark_row(&mut self, i: usize) {
        if !self.in_queue[i] {
            self.in_queue[i] = true;
            self.queue.push(i);
        }
    }

    /// 列 `j` の境界を `old` から `new` に変えたときの活動量の更新。
    fn update_activity(&mut self, p: &MipProblem, j: usize, upper: bool, old: f64, new: f64) {
        self.update_activity_mark(p, j, upper, old, new, true);
    }

    /// [`Self::update_activity`] で、`mark` が偽なら行を伝播の待ち行列に積まない (戻しの終わりで待ち行列を全部捨てる [`Self::backtrack_to`] 用)
    fn update_activity_mark(&mut self, p: &MipProblem, j: usize, upper: bool, old: f64, new: f64, mark: bool) {
        act_count(p, j);
        // `ENOMOTO_MIP_ACTCOMP` (既定で使う): 活動量を補償つきで足し引きし (two-sum)、大きい項を外したときの一からの計算 (`ACTRECOMP`) をしない
        let comp = !self.min_err.is_empty();
        // 係数も境界も整数で和が 2^53 に収まるなら、足し引きは正確で補償の項はいつも 0 なので、補償つきの形と同じ値を 1 回の足し算で出せる
        if comp && !self.nonint && old.abs() <= self.act_exact && new.abs() <= self.act_exact {
            let dv = new - old;
            for &(i, a) in &p.cols[j] {
                debug_assert!(self.min_err[i] == 0.0 && self.max_err[i] == 0.0);
                if (a > 0.0) != upper {
                    self.min_act[i] += a * dv;
                } else {
                    self.max_act[i] += a * dv;
                }
                if mark {
                    self.mark_row(i);
                }
            }
            return;
        }
        // `ENOMOTO_MIP_TREEFAST` の `a`: 両方の境界が有限なら、同じ計算を無駄な分かれ道と配列の範囲の確かめなしで行う
        if comp && self.act_fast && old.is_finite() && new.is_finite() {
            if mark {
                self.act_comp_fin::<true, false>(p, j, upper, old, new);
            } else {
                self.act_comp_fin::<false, false>(p, j, upper, old, new);
            }
            return;
        }
        for &(i, a) in &p.cols[j] {
            // a > 0 なら下限は最小活動量、上限は最大活動量に効く (a < 0 なら逆)。
            let affects_min = (a > 0.0) != upper;
            let (oc, nc) = (a * old, a * new);
            if comp {
                let (act, err, inf) = if affects_min { (&mut self.min_act[i], &mut self.min_err[i], &mut self.min_inf[i]) } else { (&mut self.max_act[i], &mut self.max_err[i], &mut self.max_inf[i]) };
                if act_fin(oc) {
                    comp_add(act, err, -oc);
                } else {
                    *inf -= 1;
                }
                if act_fin(nc) {
                    comp_add(act, err, nc);
                } else {
                    *inf += 1;
                }
            } else if affects_min {
                if act_fin(oc) {
                    self.min_act[i] -= oc;
                } else {
                    self.min_inf[i] -= 1;
                }
                if act_fin(nc) {
                    self.min_act[i] += nc;
                } else {
                    self.min_inf[i] += 1;
                }
            } else {
                if act_fin(oc) {
                    self.max_act[i] -= oc;
                } else {
                    self.max_inf[i] -= 1;
                }
                if act_fin(nc) {
                    self.max_act[i] += nc;
                } else {
                    self.max_inf[i] += 1;
                }
            }
            // `ENOMOTO_MIP_ACTRECOMP` ([`actrecomp_on`]): 外した項が大きく、差分の桁落ち (項の大きさ × 計算機イプシロン) が
            // [`ACT_CANCEL_TOL`] を越えうるなら、この行の活動量を一から計算し直す (`ACTCOMP` では補償の項が誤差を持つので要らない)
            if !comp && act_fin(oc) && oc.abs() * f64::EPSILON > ACT_CANCEL_TOL && actrecomp_on() {
                self.recompute_row(p, i);
            }
            if mark {
                self.mark_row(i);
            }
        }
    }

    /// [`Self::update_activity_mark`] の補償つきの足し引きで、`old`・`new` が有限のときの形 (値はビットまで同じ)。`MARK` は行を待ち行列に積むか、
    /// `LOG` は変える前の値を `act_log` に残すか (analysis/nodecost_20270102 の 6 節)。
    /// 返す値は、どの項も有限として足し引きしたか (偽なら無限の項の数が動いたので、控えを書き戻すだけでは戻らない)
    fn act_comp_fin<const MARK: bool, const LOG: bool>(&mut self, p: &MipProblem, j: usize, upper: bool, old: f64, new: f64) -> bool {
        let mut plain = true;
        let m = self.min_act.len();
        let (mna, mne, mni) = (&mut self.min_act[..m], &mut self.min_err[..m], &mut self.min_inf[..m]);
        let (mxa, mxe, mxi) = (&mut self.max_act[..m], &mut self.max_err[..m], &mut self.max_inf[..m]);
        let inq = &mut self.in_queue[..m];
        for &(i, a) in &p.cols[j] {
            let (oc, nc) = (a * old, a * new);
            let (act, err) = if (a > 0.0) != upper { (&mut mna[i], &mut mne[i]) } else { (&mut mxa[i], &mut mxe[i]) };
            let (mut x, mut e) = (*act, *err);
            if LOG {
                self.act_log.push((x, e));
            }
            if oc.abs() <= HUGE_ACT && nc.abs() <= HUGE_ACT {
                comp_add(&mut x, &mut e, -oc);
                comp_add(&mut x, &mut e, nc);
            } else {
                plain = false;
                let inf = if (a > 0.0) != upper { &mut mni[i] } else { &mut mxi[i] };
                if act_fin(oc) {
                    comp_add(&mut x, &mut e, -oc);
                } else {
                    *inf -= 1;
                }
                if act_fin(nc) {
                    comp_add(&mut x, &mut e, nc);
                } else {
                    *inf += 1;
                }
            }
            (*act, *err) = (x, e);
            if MARK && !inq[i] {
                inq[i] = true;
                self.queue.push(i);
            }
        }
        plain
    }

    /// `act_log` を捨てる (記録の順によらずに活動量が変わったとき。控えが古くなる)
    fn act_log_clear(&mut self) {
        self.act_log.clear();
        self.act_log_at.clear();
    }

    /// 行 `i` の活動量を、今の境界から一から計算し直す ([`Self::recompute_activities`] の 1 行分)
    fn recompute_row(&mut self, p: &MipProblem, i: usize) {
        let (mut mn, mut mni, mut mx, mut mxi) = (0.0, 0u32, 0.0, 0u32);
        for &(j, a) in &p.rows[i] {
            let (cmin, cmax) = if a > 0.0 { (a * self.lo[j], a * self.up[j]) } else { (a * self.up[j], a * self.lo[j]) };
            if act_fin(cmin) {
                mn += cmin;
            } else {
                mni += 1;
            }
            if act_fin(cmax) {
                mx += cmax;
            } else {
                mxi += 1;
            }
        }
        self.min_act[i] = mn;
        if !self.min_err.is_empty() {
            self.min_err[i] = 0.0;
            self.max_err[i] = 0.0;
        }
        self.min_inf[i] = mni;
        self.max_act[i] = mx;
        self.max_inf[i] = mxi;
        ACT_RECOMP.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
    }

    fn set_bound(&mut self, p: &MipProblem, j: usize, upper: bool, v: f64, record: bool) {
        // 反対側の境界を許容誤差の範囲で越えるだけなら、反対側の境界にそろえる (下限 > 上限のまま残すと、
        // `x.clamp(lo, up)` が panic する。h80x6320d で下限 12.000000000000014、上限 12.0 になった)。
        // 許容誤差を越えるものは下で矛盾とする
        let v = if upper {
            if v < self.lo[j] && self.lo[j] <= v + bound_tol(self.lo[j]) { self.lo[j] } else { v }
        } else if v > self.up[j] && v <= self.up[j] + bound_tol(v) {
            self.up[j]
        } else {
            v
        };
        let old = if upper { self.up[j] } else { self.lo[j] };
        if old == v {
            return;
        }
        if upper {
            self.up[j] = v;
        } else {
            self.lo[j] = v;
        }
        if nonint(v) && p.is_int[j] {
            self.nonint = true;
        }
        if record {
            self.stack.push(Change { col: j, upper, old, new: v, reason: self.cur_reason, weak: false });
            if self.lcg_flag_on {
                self.lcg_flag.resize(self.stack.len() - 1, false);
                self.lcg_flag.push(self.lcg_cur);
            }
            if self.mk_on {
                let m = self.mark_of(p, j, upper);
                let side = if upper { &mut self.mk_up } else { &mut self.mk_lo };
                let old = std::mem::replace(&mut side[j], m);
                self.mk_cnt = self.mk_cnt + usize::from(m) - usize::from(old);
                self.mk_old.resize(self.stack.len() - 1, false);
                self.mk_old.push(old);
            }
        }
        if self.weak_cur && self.weak.is_empty() {
            self.weak = vec![false; 2 * p.n];
        }
        if let Some(w) = self.weak.get_mut(2 * j + usize::from(upper)) {
            let v = self.weak_cur && (*w || old.is_infinite());
            if record && v {
                self.stack.last_mut().unwrap().weak = true;
            }
            if *w != v {
                if record {
                    self.weak_log.push((self.stack.len() - 1, 2 * j + usize::from(upper), *w));
                }
                *w = v;
            }
        }
        if record && self.cur_reason != -1 {
            self.weak_use.made[usize::from(!self.stack.last().unwrap().weak)] += 1;
        }
        self.n_set += 1;
        if let Some(c) = &mut self.cyc {
            c.note(j);
        }
        if let Some(g) = &mut self.grp {
            g.note(j);
        }
        if !record {
            self.act_log_clear();
        }
        let exact = !self.nonint && old.abs() <= self.act_exact && v.abs() <= self.act_exact;
        if self.act_undo && record && !exact && !self.min_err.is_empty() && old.is_finite() && v.is_finite() && self.act_log.len() + p.cols[j].len() <= self.act_log_cap {
            act_count(p, j);
            let at = self.act_log.len();
            if self.act_comp_fin::<true, true>(p, j, upper, old, v) {
                self.act_log_at.push((self.stack.len() - 1, at));
            } else {
                self.act_log.truncate(at);
            }
        } else {
            self.update_activity(p, j, upper, old, v);
        }
        self.mark_changed(j);
        if self.impl_adj.is_some() && self.lo[j] == self.up[j] && (self.lo[j] == 0.0 || self.lo[j] == 1.0) && p.is_int[j] {
            self.impl_queue.push(j);
        }
        if let Some(b) = &self.bimpl {
            if !b.by_col[j].is_empty() || (p.is_int[j] && self.lo[j] == self.up[j] && (self.lo[j] == 0.0 || self.lo[j] == 1.0) && !b.by_lit[2 * j + self.lo[j] as usize].is_empty()) {
                self.bimpl_queue.push(j);
            }
        }
        if self.lo[j] > self.up[j] + bound_tol(self.lo[j]) {
            if !self.infeasible {
                self.conflict = Some(ConflictSrc::Col(j));
            }
            self.infeasible = true;
        }
    }

    /// 試作 `ENOMOTO_MIP_BRROW`: 節だけの行の上下限を使い始める (`g` は行の左辺の刻み、0 の行は使わない)
    pub fn set_row_units(&mut self, g: std::sync::Arc<Vec<f64>>) {
        let m = g.len();
        self.nrows = Some(Box::new(NodeRows { g, lo: vec![f64::NEG_INFINITY; m], up: vec![f64::INFINITY; m], log: Vec::new(), changed: Vec::new(), ex: Vec::new(), perm: Vec::new() }));
    }

    /// 分枝のための式を足す (番号は足した順)
    pub fn add_branch_expr(&mut self, e: std::sync::Arc<BranchExpr>) {
        if let Some(r) = self.nrows.as_mut() {
            std::sync::Arc::make_mut(&mut r.g).push(1.0);
            r.lo.push(f64::NEG_INFINITY);
            r.up.push(f64::INFINITY);
            r.ex.push(e);
        }
    }

    /// 今締まっている式 (行の番号 − `p.m`、昇順)
    pub fn active_exprs(&self, m: usize) -> Vec<usize> {
        let Some(r) = self.nrows.as_ref().filter(|r| !r.ex.is_empty()) else { return Vec::new() };
        let mut v: Vec<usize> = r.log.iter().map(|t| t.1).filter(|&i| i >= m).map(|i| i - m).chain(r.perm.iter().copied()).collect();
        v.sort_unstable();
        v.dedup();
        v
    }

    /// 締まっている式で 1 回ずつ締める。理由は -2 (外からの変更) のまま、破れは衝突の出どころにしない。動いたら真
    fn propagate_exprs(&mut self, p: &MipProblem) -> bool {
        let act = self.active_exprs(p.m);
        if act.is_empty() {
            return false;
        }
        let pos = self.stack.len();
        let saved = std::mem::replace(&mut self.cur_reason, -2);
        for k in act {
            let r = self.nrows.as_ref().unwrap();
            let (e, lo, up) = (r.ex[k].clone(), r.lo[p.m + k], r.up[p.m + k]);
            let mut bad = false;
            if up < f64::INFINITY {
                bad |= self.tighten_le_row(p, e.c.iter().copied(), up, 0.0, false, |_| {}) == LeRowTighten::Infeasible;
            }
            if !bad && !self.infeasible && lo > f64::NEG_INFINITY {
                bad |= self.tighten_le_row(p, e.c.iter().map(|&(j, a)| (j, -a)), -lo, 0.0, false, |_| {}) == LeRowTighten::Infeasible;
                if lo >= e.rest_at {
                    for &l in &e.rest {
                        let j = (l / 2) as usize;
                        if l % 2 == 0 {
                            if self.up[j] > 0.0 {
                                self.tighten_upper(p, j, 0.0);
                            }
                        } else if self.lo[j] < 1.0 {
                            self.tighten_lower(p, j, 1.0);
                        }
                        if self.infeasible {
                            break;
                        }
                    }
                }
            }
            if bad || self.infeasible {
                self.infeasible = true;
                self.conflict = None;
                break;
            }
        }
        self.cur_reason = saved;
        self.stack.len() > pos
    }

    /// 節だけの行の上下限が効いているか (この間は、行の足し合わせや道の文字だけから大域の推論をしてはいけない)
    pub fn has_node_rows(&self) -> bool {
        self.nrows.as_ref().is_some_and(|r| !r.log.is_empty())
    }

    /// 効いている節だけの行の上下限の (行, 上限か, 値) (行の番号の順)
    pub fn node_rows(&self) -> Vec<(usize, bool, f64)> {
        let Some(r) = self.nrows.as_ref().filter(|r| !r.log.is_empty()) else { return Vec::new() };
        let mut v: Vec<(usize, bool)> = r.log.iter().map(|t| (t.1, t.2)).collect();
        v.sort_unstable();
        v.dedup();
        v.into_iter().map(|(i, up)| (i, up, if up { r.up[i] } else { r.lo[i] })).collect()
    }

    /// 列 `j` の境界。`j >= n` なら行 `j - n` の節の範囲 (左辺を刻みで割った単位、節の値がない側は無限)
    #[inline]
    pub fn bounds_of(&self, j: usize) -> (f64, f64) {
        if let Some(&l) = self.lo.get(j) {
            return (l, self.up[j]);
        }
        let i = j - self.lo.len();
        self.nrows.as_ref().map_or((f64::NEG_INFINITY, f64::INFINITY), |r| (r.lo[i], r.up[i]))
    }

    /// 伝播に使う行 `i` の上下限 (節の値を重ねたもの) と、節の値で締まっているか
    #[inline]
    fn row_now(&self, p: &MipProblem, i: usize) -> (f64, f64, bool) {
        let (l, u) = (p.row_lo[i], p.row_up[i]);
        match &self.nrows {
            Some(r) if r.lo[i] > f64::NEG_INFINITY || r.up[i] < f64::INFINITY => {
                let (l2, u2) = (l.max(r.g[i] * r.lo[i]), u.min(r.g[i] * r.up[i]));
                (l2, u2, l2 > l || u2 < u)
            }
            _ => (l, u, false),
        }
    }

    /// 節の範囲が動いた行を取り出す (LP への反映用)
    pub fn take_changed_rows(&mut self) -> Vec<usize> {
        self.nrows.as_mut().map_or_else(Vec::new, |r| {
            let mut v = std::mem::take(&mut r.changed);
            v.sort_unstable();
            v.dedup();
            v
        })
    }

    /// 行 `i` の節の範囲の片側を `v` に締める。締まったら真
    #[cold]
    fn tighten_row(&mut self, p: &MipProblem, i: usize, upper: bool, v: f64) -> bool {
        let Some(r) = self.nrows.as_mut() else { return false };
        let old = if upper { r.up[i] } else { r.lo[i] };
        if if upper { v >= old } else { v <= old } {
            return false;
        }
        r.log.push((self.stack.len(), i, upper, old));
        if upper { r.up[i] = v } else { r.lo[i] = v }
        r.changed.push(i);
        let empty = r.lo[i] > r.up[i];
        // 巻き戻しの位置を 1 つ取るための、何も変えない記録 (理由は「説明できない外からの変更」)
        let j = if i < p.m { p.rows[i][0].0 } else { self.nrows.as_ref().unwrap().ex[i - p.m].c[0].0 };
        self.stack.push(Change { col: j, upper: false, old: self.lo[j], new: self.lo[j], reason: -2, weak: false });
        if self.lcg_flag_on {
            self.lcg_flag.resize(self.stack.len(), false);
        }
        if self.mk_on {
            let m = self.mk_lo[j];
            self.mk_old.resize(self.stack.len() - 1, false);
            self.mk_old.push(m);
        }
        if i < p.m {
            self.mark_row(i);
        }
        if empty {
            self.infeasible = true;
        }
        true
    }

    /// 下限を `v` 以上に締める (整数列は丸める)。締まったら真。
    pub fn tighten_lower(&mut self, p: &MipProblem, j: usize, v: f64) -> bool {
        if j >= p.n {
            return self.tighten_row(p, j - p.n, false, v);
        }
        let v = if p.is_int[j] { int_lo(v) } else { v };
        let v = match &self.cong {
            Some(t) if p.is_int[j] => t.round_up(j, v),
            _ => v,
        };
        if v > self.lo[j] {
            self.set_bound(p, j, false, v, true);
            true
        } else {
            false
        }
    }

    /// 上限を `v` 以下に締める (整数列は丸める)。締まったら真。
    pub fn tighten_upper(&mut self, p: &MipProblem, j: usize, v: f64) -> bool {
        if j >= p.n {
            return self.tighten_row(p, j - p.n, true, v);
        }
        let v = if p.is_int[j] { int_up(v) } else { v };
        let v = match &self.cong {
            Some(t) if p.is_int[j] => t.round_down(j, v),
            _ => v,
        };
        if v < self.up[j] {
            self.set_bound(p, j, true, v, true);
            true
        } else {
            false
        }
    }

    /// 含意による伝播に衝突の組 (文字の組) を足す (含意の伝播を使っていなければ使い始める)。プロービング
    /// (`ENOMOTO_MIP_PROBE_CLIQUE`) が見つけた含意を、後の列のプロービングの伝播に使う (HiGHS はプロービングで見つけた含意を
    /// クリーク表に入れ、クリーク表で伝播する。行の伝播では `x = 1 => y = 0` の対偶 `y = 1 => x = 0` が見えないことがある)。
    /// 足す前に固定されていた列の含意は伝播しないので、根で呼ぶこと。
    /// 含意の表を `edges` だけで作り直す (`ENOMOTO_MIP_CLQPRB` のプロービングで、重複を除いた後に使う)。固定済みの 0-1 の整数列を
    /// 含意の伝播の待ち行列に積む (表に後から足した含意は、それより前に固定された列からは伝播していない)。呼び手が [`Self::propagate`] する
    pub fn reset_implications(&mut self, p: &MipProblem, edges: &[(u32, u32)]) {
        self.impl_adj = None;
        self.add_implications(p.n, edges);
        if self.impl_adj.is_some() {
            for j in 0..p.n {
                if p.is_int[j] && self.lo[j] == self.up[j] && (self.lo[j] == 0.0 || self.lo[j] == 1.0) {
                    self.impl_queue.push(j);
                }
            }
        }
    }

    pub fn add_implications(&mut self, n: usize, edges: &[(u32, u32)]) {
        if edges.is_empty() {
            return;
        }
        let arc = self.impl_adj.get_or_insert_with(|| std::sync::Arc::new(super::listmap::ListMap::new(2 * n)));
        let adj = std::sync::Arc::make_mut(arc);
        for &(a, b) in edges {
            adj.push(a as usize, b);
            adj.push(b as usize, a);
        }
    }

    /// 含意の表の控え ([`Self::implications_restore`] で戻す)。写しは次に足すときに 1 回だけ作られる
    #[allow(clippy::type_complexity)]
    pub fn implications_snapshot(&self) -> Option<std::sync::Arc<super::listmap::ListMap>> {
        self.impl_adj.clone()
    }

    /// 含意の表を控えに戻す。待ち行列が空のとき (根で伝播し終えた後) に呼ぶ
    pub fn implications_restore(&mut self, t: Option<std::sync::Arc<super::listmap::ListMap>>) {
        self.impl_adj = t;
        if self.impl_adj.is_none() {
            self.impl_queue.clear();
        }
    }

    /// 含意の表に、0-1 列 a と b が同時に 1 にならない組 (文字 `2a` と `2b`) があるか (試作 `ENOMOTO_MIP_PRBCLQ=2v` の足し手のクリーク)
    pub fn conflict_ones(&self, a: usize, b: usize) -> bool {
        self.impl_adj.as_ref().is_some_and(|adj| adj.get(2 * a).contains(&(2 * b as u32)))
    }

    /// 含意の表で文字 `lit` (`2j` = x_j、`2j + 1` = 1 − x_j) と同時に 1 にならない文字の数 (試作 `ENOMOTO_MIP_PRBENUM` の `o` の行の並べ方)
    pub fn impl_degree(&self, lit: usize) -> usize {
        self.impl_adj.as_ref().map_or(0, |a| a.get(lit).len())
    }

    /// 試作 `ENOMOTO_MIP_ROOT_OBJ_PROBE_HULL=2`: 含意 (x_j = v ⇒ y <= b (上限) / y >= b) を表に足す。`list` は (j, v, y, 上限か, b)。
    /// 足したら、今の定義域で成り立つ向き (固定済みの x_j・範囲を外れた y) も待ち行列に積む。呼び手が [`Self::propagate`] する。根で呼ぶこと
    pub fn add_bound_implications(&mut self, p: &MipProblem, list: &[(usize, usize, usize, bool, f64)]) {
        if list.is_empty() {
            return;
        }
        let n = p.n;
        let arc = self.bimpl.get_or_insert_with(|| std::sync::Arc::new(BoundImpl { by_lit: vec![Vec::new(); 2 * n], by_col: vec![Vec::new(); n] }));
        let b = std::sync::Arc::make_mut(arc);
        for &(j, v, y, upper, val) in list {
            b.by_lit[2 * j + v].push((y as u32, upper, val));
            b.by_col[y].push(((2 * j + v) as u32, upper, val));
            self.bimpl_queue.push(j);
            self.bimpl_queue.push(y);
        }
    }

    /// [`Self::bimpl`] の含意の本数
    pub fn bound_implication_count(&self) -> usize {
        self.bimpl.as_ref().map_or(0, |b| b.by_lit.iter().map(|l| l.len()).sum())
    }

    /// 試作 `ENOMOTO_MIP_FIXMORE` (src/mip/fixmore.rs): 今固定されている 0-1 列を含意の伝播の待ち行列に積む ([`Self::add_implications`]
    /// より前に固定されていた列の含意も伝播させる)。
    pub fn queue_fixed_binaries(&mut self, p: &MipProblem) {
        if self.impl_adj.is_none() {
            return;
        }
        for j in 0..p.n {
            if p.is_int[j] && self.lo[j] == self.up[j] && (self.lo[j] == 0.0 || self.lo[j] == 1.0) {
                self.impl_queue.push(j);
            }
        }
    }

    /// 伝播を待っている行・含意が残っているか (`propagate` が手間の上限で打ち切ったか)。
    pub fn has_pending(&self) -> bool {
        !self.queue.is_empty() || !self.impl_queue.is_empty() || !self.bimpl_queue.is_empty()
    }

    /// 記録を `pos` まで巻き戻す (境界と活動量を戻し、矛盾の印を消す)。
    pub fn backtrack_to(&mut self, p: &MipProblem, pos: usize) {
        self.low_water = self.low_water.min(pos);
        self.low_water_seen = self.low_water_seen.min(pos);
        self.low_water_lr = self.low_water_lr.min(pos);
        // 診断 `ENOMOTO_MIP_NODEPROF` (analysis/effaudit_20261204): 戻した変更の数とその列の非零の数
        if super::nodeprof::on() && self.stack.len() > pos {
            super::nodeprof::count("dom_undo", (self.stack.len() - pos) as u64);
            super::nodeprof::count("dom_undo_nnz", self.stack[pos..].iter().map(|c| p.cols[c.col].len() as u64).sum());
        }
        let tf_b = super::solver::treefast('b');
        while self.stack.len() > pos {
            let c = self.stack.pop().unwrap();
            self.lcg_flag.truncate(self.stack.len());
            if self.mk_old.len() > self.stack.len() {
                let o = self.mk_old.pop().unwrap_or(false);
                self.mk_old.truncate(self.stack.len());
                let side = if c.upper { &mut self.mk_up } else { &mut self.mk_lo };
                let cur = std::mem::replace(&mut side[c.col], o);
                self.mk_cnt = self.mk_cnt + usize::from(o) - usize::from(cur);
            }
            let cur = if c.upper { self.up[c.col] } else { self.lo[c.col] };
            if c.upper {
                self.up[c.col] = c.old;
            } else {
                self.lo[c.col] = c.old;
            }
            // `ENOMOTO_MIP_TREEFAST` の `b`: 行を待ち行列に積まない (下で待ち行列を全部捨てるので、積んでも使われない)
            if let Some(&(_, at)) = self.act_log_at.last().filter(|t| t.0 == self.stack.len()) {
                if super::solver::treefast_check() {
                    for (&(i, a), &(x, e)) in p.cols[c.col].iter().zip(&self.act_log[at..]) {
                        let (mut y, mut f) = if (a > 0.0) != c.upper { (self.min_act[i], self.min_err[i]) } else { (self.max_act[i], self.max_err[i]) };
                        comp_add(&mut y, &mut f, -(a * cur));
                        comp_add(&mut y, &mut f, a * c.old);
                        if (x, e) != (y, f) {
                            super::solver::treefast_mismatch("u", &format!("列 {} 行 {i}: 控え {x:e} {e:e}、足し戻し {y:e} {f:e}", c.col));
                        }
                    }
                }
                act_count(p, c.col);
                for (&(i, a), &(x, e)) in p.cols[c.col].iter().zip(&self.act_log[at..]) {
                    if (a > 0.0) != c.upper {
                        (self.min_act[i], self.min_err[i]) = (x, e);
                    } else {
                        (self.max_act[i], self.max_err[i]) = (x, e);
                    }
                }
                if !tf_b {
                    for &(i, _) in &p.cols[c.col] {
                        self.mark_row(i);
                    }
                }
                self.act_log.truncate(at);
                self.act_log_at.pop();
            } else {
                self.update_activity_mark(p, c.col, c.upper, cur, c.old, !tf_b);
            }
            self.mark_changed(c.col);
        }
        if let Some(r) = self.nrows.as_mut() {
            while let Some(&(_, i, upper, old)) = r.log.last().filter(|t| t.0 >= pos) {
                if upper { r.up[i] = old } else { r.lo[i] = old }
                r.changed.push(i);
                r.log.pop();
            }
        }
        while let Some(&(_, i, old)) = self.weak_log.last().filter(|t| t.0 >= pos) {
            self.weak[i] = old;
            self.weak_log.pop();
        }
        while let Some(&(at, i, old)) = self.dcap_log.last() {
            if at as usize <= pos {
                break;
            }
            self.dcap[i as usize] = old;
            self.dcap_log.pop();
        }
        while self.dyn_rows.last().is_some_and(|r| r.0 as usize >= pos) {
            self.dyn_rows.pop();
        }
        if let Some(c) = &mut self.cyc {
            c.backtrack(pos);
            if let Some(sh) = &mut c.sh {
                sh.fixes.clear();
                sh.conf = None;
            }
        }
        self.infeasible = false;
        self.conflict = None;
        for &i in &self.queue {
            self.in_queue[i] = false;
        }
        self.queue.clear();
        self.impl_queue.clear();
        self.bimpl_queue.clear();
    }

    /// 根まで戻し、保留中の大域的な締め付けを適用する。
    pub fn reset_to_root(&mut self, p: &MipProblem) {
        self.backtrack_to(p, 0);
        let pend = std::mem::take(&mut self.pending_global);
        let mut applied = 0u64;
        for (j, upper, v) in pend {
            let tighter = if upper { v < self.up[j] } else { v > self.lo[j] };
            if tighter {
                self.set_bound(p, j, upper, v, false);
                applied += 1;
            }
        }
        // `ENOMOTO_MIP_GLOBALFIX` (2026-11-25 から既定) の `b` (analysis/globalfix_20261124): 置いた締め付けから行 (と含意) を通して締まる境界を、待ち行列を
        // 捨てずに根で伝播し切り、大域的な境界にする (`commit_root`)。根の定義域 = 大域的な境界 + 大域的に成り立つ推論なので、どのノード・
        // どのスレッドでも成り立つ。矛盾したら (打ち切り値より良い解がない) 以後の根への戻りで毎回矛盾にする (`root_dead`)
        if self.root_dead {
            self.infeasible = true;
        } else if applied > 0 && globalfix('b') {
            self.globalfix_propagate(p);
        }
        // 診断 `ENOMOTO_MIP_DIAG_GLOBALAUDIT` (analysis/globalaudit_20261124): 下で伝播の待ち行列を捨てるので、置いた締め付けから行を通して
        // 締まるはずの境界は大域的な境界に入らない。写しで伝播してその量を数える (解き方は変えない)
        if applied > 0 && globalaudit_on() && !self.infeasible {
            self.globalaudit_dropped(p, applied);
        }
        self.resets += 1;
        if self.resets % 64 == 0 {
            self.recompute_activities(p);
        }
        self.queue.iter().for_each(|&i| self.in_queue[i] = false);
        self.queue.clear();
    }

    /// `ENOMOTO_MIP_GLOBALFIX` (2026-11-25 から既定) の `b`: 根 (記録が空) で待ち行列を伝播し切り (手間の上限で打ち切られたら続けて、最大
    /// `ENOMOTO_T_MIP_FIXMORE_ROUNDS` (既定 50) 回。FIXMORE の `propagate_all` と同じ)、結果を大域的な境界にする。矛盾なら
    /// 記録を巻き戻して `root_dead` を立てる。
    fn globalfix_propagate(&mut self, p: &MipProblem) {
        use std::sync::atomic::Ordering::Relaxed;
        debug_assert!(self.stack.is_empty());
        let rounds = tunable!("ENOMOTO_T_MIP_FIXMORE_ROUNDS", 50usize, usize);
        let mut ok = true;
        let mut used = 0usize;
        for _ in 0..rounds {
            used += 1;
            if !self.propagate(p) {
                ok = false;
                break;
            }
            if !self.has_pending() {
                break;
            }
        }
        super::dyncount_branch::rec_main(super::dyncount_branch::K::FixmoreRounds, used > rounds / 2, ok && self.has_pending());
        GF_STATS[0].fetch_add(1, Relaxed);
        if !ok {
            self.backtrack_to(p, 0);
            self.root_dead = true;
            self.infeasible = true;
            GF_STATS[3].fetch_add(1, Relaxed);
            return;
        }
        let (mut ti, mut fi) = (0u64, 0u64);
        for c in &self.stack {
            if p.is_int[c.col] {
                ti += 1;
            }
        }
        for j in 0..p.n {
            if p.is_int[j] && self.lo[j] == self.up[j] && self.global_lo[j] < self.global_up[j] {
                fi += 1;
            }
        }
        GF_STATS[1].fetch_add(ti, Relaxed);
        GF_STATS[2].fetch_add(fi, Relaxed);
        if !self.stack.is_empty() {
            self.commit_root();
        }
    }

    /// [`globalaudit_on`] 用: 保留中の大域的な締め付けを置いた直後 (待ち行列を捨てる前) の定義域の写しを伝播し、締まる境界を数える。
    /// 写しの伝播の手間はこのスレッドの数え (手間の期限・時計) から差し引く (解き方を変えない)
    fn globalaudit_dropped(&self, p: &MipProblem, applied: u64) {
        use std::sync::atomic::Ordering::Relaxed;
        let (t0, a0, c0, d0, w0) = (crate::ticks::raw(), act_work(), chg_count(), DEBUG_WORK.with(|w| w.get()), work_cuts());
        let mut d = self.clone();
        let ok = d.propagate(p);
        let (mut ti, mut fi, mut tc) = (0u64, 0u64, 0u64);
        if ok {
            for j in 0..p.n {
                let t = (d.lo[j] > self.lo[j]) as u64 + (d.up[j] < self.up[j]) as u64;
                if p.is_int[j] {
                    ti += t;
                    fi += (d.lo[j] == d.up[j] && self.lo[j] < self.up[j]) as u64;
                } else {
                    tc += t;
                }
            }
        }
        let t1 = crate::ticks::raw();
        crate::ticks::add_raw(&std::array::from_fn(|k| t0[k].wrapping_sub(t1[k])));
        ACT_WORK.with(|w| w.set(a0));
        CHG_COUNT.with(|w| w.set(c0));
        DEBUG_WORK.with(|w| w.set(d0));
        WORK_CUTS.with(|w| w.set(w0));
        for (k, v) in [1u64, applied, ti, fi, (!ok) as u64, tc].into_iter().enumerate() {
            GA_RESET[k].fetch_add(v, Relaxed);
        }
    }

    /// 大域的に (すべてのノードで) 有効な締め付け。根にいればすぐ、そうでなければ次に根へ戻ったときに適用する。
    ///
    /// 診断 `ENOMOTO_MIP_GFIX_LOG` (treeclose 9.57 節、解き方は変えない): 整数列が大域的に新たに固定されるたびに、呼び出した場所と時刻を
    /// `GFIX t=外側の秒 at=ファイル:行 j=列 root=根にいるか` で標準エラーに出す
    #[track_caller]
    pub fn tighten_global(&mut self, p: &MipProblem, j: usize, upper: bool, v: f64) {
        let gfix_before = gfix_log() && p.is_int[j] && self.global_lo[j] != self.global_up[j];
        self.tighten_global_inner(p, j, upper, v);
        if gfix_before && self.global_lo[j] == self.global_up[j] {
            let at = std::panic::Location::caller();
            eprintln!("GFIX t={:.3} at={}:{} j={j} root={} sub={}", super::outer_elapsed().unwrap_or(f64::NAN), at.file(), at.line(), self.stack.is_empty(), GFIX_SUB.with(|c| c.get()));
        }
    }

    fn tighten_global_inner(&mut self, p: &MipProblem, j: usize, upper: bool, v: f64) {
        let v = if p.is_int[j] {
            if upper {
                int_up(v)
            } else {
                int_lo(v)
            }
        } else {
            v
        };
        let v = match &self.cong {
            Some(t) if p.is_int[j] => if upper { t.round_down(j, v) } else { t.round_up(j, v) },
            _ => v,
        };
        let (g0, g1) = (self.global_lo[j], self.global_up[j]);
        // 反対側の大域的な境界を許容誤差の範囲で越えるだけなら、そろえる (`set_bound` と同じ)
        if upper {
            let v = if v < self.global_lo[j] && self.global_lo[j] <= v + bound_tol(self.global_lo[j]) { self.global_lo[j] } else { v };
            self.global_up[j] = self.global_up[j].min(v);
        } else {
            let v = if v > self.global_up[j] && v <= self.global_up[j] + bound_tol(v) { self.global_up[j] } else { v };
            self.global_lo[j] = self.global_lo[j].max(v);
        }
        if self.global_lo[j] > g0 || self.global_up[j] < g1 {
            self.gtight_w += vol_cut(p.is_int[j], g0, g1, self.global_lo[j], self.global_up[j]);
        }
        if self.stack.is_empty() {
            let tighter = if upper { v < self.up[j] } else { v > self.lo[j] };
            if tighter {
                self.set_bound(p, j, upper, v, false);
            }
        } else {
            self.pending_global.push((j, upper, v));
        }
    }

    /// 根にいる間に積んだ変更を大域的なもの (巻き戻されないもの) にする。
    pub fn commit_root(&mut self) {
        // 深さ 0 で強分枝が片側を閉じた行の上下限は、列の境界と同じく以後ずっと正しい (巻き戻さない)。伝播の理由は -2 のまま
        if let Some(r) = self.nrows.as_mut() {
            let m = r.g.len() - r.ex.len();
            r.perm.extend(r.log.iter().filter(|t| t.1 >= m).map(|t| t.1 - m));
            r.log.clear();
        }
        self.stack.clear();
        self.act_log_clear();
        self.dcap_log.clear();
        self.dyn_rows.clear();
        if let Some(c) = &mut self.cyc {
            c.commit();
        }
        self.lcg_flag.clear();
        self.mk_old.clear();
        self.weak_log.clear();
        self.low_water = 0;
        self.low_water_seen = 0;
        self.low_water_lr = 0;
        self.global_lo.clone_from(&self.lo);
        self.global_up.clone_from(&self.up);
    }

    /// 伝播を待っている行をすべて処理する。矛盾がなければ真。
    pub fn propagate(&mut self, p: &MipProblem) -> bool {
        self.propagate_impl(p, None).unwrap_or(!self.infeasible)
    }

    /// [`Self::propagate`] と同じだが、待ち行列から行・含意を 1 つ取り出すたびに `stop` を見て、真なら途中で止める
    /// (時間の上限を守るため。1 周が長い問題で、止める合図・期限を固定点まで待たない)。止めたら `None`。
    /// 締めた境界は正しいままで、残りの行は待ち行列に残る (次の呼び出しで続ける)。止めたときは固定点ではないので、
    /// 呼び出し側はその結果で「閉じた」「実行不能」と判断しないこと。`Some(b)` は [`Self::propagate`] と同じ
    pub fn propagate_stop(&mut self, p: &MipProblem, stop: &mut dyn FnMut() -> bool) -> Option<bool> {
        self.propagate_impl(p, Some(stop))
    }

    fn propagate_impl(&mut self, p: &MipProblem, mut stop: Option<&mut dyn FnMut() -> bool>) -> Option<bool> {
        if self.nrows.as_ref().is_none_or(|r| r.ex.is_empty()) {
            return self.propagate_rows(p, stop);
        }
        loop {
            let r = match stop.as_mut() {
                Some(f) => self.propagate_rows(p, Some(&mut **f)),
                None => self.propagate_rows(p, None),
            };
            if r != Some(true) {
                return r;
            }
            let moved = self.propagate_exprs(p);
            if self.infeasible {
                return Some(false);
            }
            if !moved {
                return Some(true);
            }
        }
    }

    fn propagate_rows(&mut self, p: &MipProblem, mut stop: Option<&mut dyn FnMut() -> bool>) -> Option<bool> {
        if self.infeasible {
            return Some(false);
        }
        let mut stopped = false;
        let nnz_limit = prop_limit(p);
        super::dyncount::inc_main(super::dyncount::PROP_CALLS);
        let mut work = 0usize;
        let (cyc_s0, mut cyc_cut) = (self.stack.len(), false);
        let mut grp_w = (self.n_set, 0usize);
        if let Some(c) = &mut self.cyc {
            c.mark = 0;
        }
        loop {
            // 含意を先に伝播する (固定された 2 値列の文字と同時に成り立たない文字の列を、反対の値に固定する)。
            // 理由は記録しない (衝突解析では決定と同じに扱われるが、矛盾する境界の組としては正しいまま)
            // 含意の表は `Arc` を写さず (`clone` は参照の数を原子的に増減し、4 スレッドで木を分け合うと同じ数を取り合う。HOTSPOT 2026-12-11、
            // analysis/hotspot_20261211/README.md の候補 2: mzzv42z の 4T で CPU 時間の 13%)、中身を指す参照で読む
            let adj_ptr = self.impl_adj.as_ref().map(std::sync::Arc::as_ptr);
            if let Some(ptr) = adj_ptr {
                // SAFETY: `self.impl_adj` の `Arc` (と中身) を作り直すのは `add_implications`・`reset_implications`・`implications_restore` だけで、この含意のループ
                // (`set_bound`・`stop`) からは呼ばれない。`Arc` は `self` が持ち続けるので、ループの間は中身が生きていて書き換わらない
                let adj: &super::listmap::ListMap = unsafe { &*ptr };
                while let Some(j) = self.impl_queue.pop() {
                    if stop.as_mut().is_some_and(|f| f()) {
                        // 取り出した含意は戻す (次の呼び出しで続ける)
                        self.impl_queue.push(j);
                        stopped = true;
                        break;
                    }
                    if self.lo[j] != self.up[j] {
                        continue;
                    }
                    let lit = 2 * j + if self.lo[j] == 1.0 { 0 } else { 1 };
                    let list = adj.get(lit);
                    work += list.len();
                    // 診断用 (`ENOMOTO_MIP_DEBUG_IMPL_TAG`): 含意による変更の理由を -9 にして出どころを区別する (衝突解析の段の区切りが
                    // 変わるので診断のときだけ)
                    let saved_reason = self.cur_reason;
                    if env_str!("ENOMOTO_MIP_DEBUG_IMPL_TAG").is_some() {
                        self.cur_reason = -9;
                    } else if super::lcg1('i') || self.bimpl_reason {
                        // 試作 `ENOMOTO_MIP_LCG1` の `i` (と、片側の含意に理由を付ける定義域 [`Self::bimpl_reason`]): 決定と区別し、衝突解析で相手の文字から説明する ([`IMPL_REASON`])
                        self.cur_reason = IMPL_REASON;
                    }
                    for &c in list {
                        let k = (c / 2) as usize;
                        // 診断用: 含意 (x_j = lo_j => x_k = w) がデバッグ解で成り立たなければ、含意が誤り
                        if let Some(x) = &self.dbg_sol {
                            let w = if c % 2 == 0 { 0.0 } else { 1.0 };
                            if (x[j] - self.lo[j]).abs() <= 1e-6 && (x[k] - w).abs() > 1e-6 {
                                eprintln!("MIP_DEBUG_SOL: implication x{j} = {} => x{k} = {w} is violated by the debug solution (x{j} {}, x{k} {})", self.lo[j], x[j], x[k]);
                            }
                        }
                        let h0 = self.impl_hits[0];
                        if c % 2 == 0 {
                            if self.up[k] > 0.0 {
                                self.impl_hits[0] += 1;
                                self.set_bound(p, k, true, 0.0, true);
                            }
                        } else if self.lo[k] < 1.0 {
                            self.impl_hits[0] += 1;
                            self.set_bound(p, k, false, 1.0, true);
                        }
                        // 診断 `ENOMOTO_MIP_DYNCOUNT` (試作 T): 主の求解の含意の表の伝播の数え (道筋は変えない)
                        if self.impl_hits[0] != h0 && super::dyncount::on() && super::heuristics::SUBMIP_DEPTH.with(|d| d.get()) == 0 {
                            super::dyncount::inc(super::dyncount::EDGE_FIX);
                            if self.infeasible {
                                super::dyncount::inc(super::dyncount::EDGE_CONF);
                            }
                        }
                        if self.infeasible {
                            self.impl_hits[1] += 1;
                            break;
                        }
                    }
                    self.cur_reason = saved_reason;
                    if self.infeasible {
                        break;
                    }
                }
                debug_assert!(self.impl_adj.as_ref().map(std::sync::Arc::as_ptr) == Some(ptr), "含意の表が含意のループの中で作り直された");
                if self.infeasible || stopped {
                    break;
                }
            }
            // 試作 `ENOMOTO_MIP_ROOT_OBJ_PROBE_HULL=2`: 0-1 列の値から列の境界への含意 (理由は含意と同じく記録しない)
            if let Some(b) = self.bimpl.clone() {
                let saved_reason = self.cur_reason;
                if self.bimpl_reason {
                    self.cur_reason = BIMPL_REASON;
                }
                while let Some(k) = self.bimpl_queue.pop() {
                    // 向き: x_k = v に固定されていれば、y の境界を締める
                    if p.is_int[k] && self.lo[k] == self.up[k] && (self.lo[k] == 0.0 || self.lo[k] == 1.0) {
                        let lits = &b.by_lit[2 * k + self.lo[k] as usize];
                        work += lits.len();
                        for &(y, upper, val) in lits {
                            let y = y as usize;
                            let t = if upper { self.tighten_upper(p, y, val) } else { self.tighten_lower(p, y, val) };
                            self.bimpl_stats[0] += t as u64;
                            if t && self.bimpl_reason {
                                BIMPL_COUNT[0].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                            }
                            if self.infeasible {
                                break;
                            }
                        }
                    }
                    // 対偶: y の範囲が含意の値を外れたら、x_j = 1 - v
                    if !self.infeasible {
                        let rel = &b.by_col[k];
                        work += rel.len();
                        for &(lit, upper, val) in rel {
                            let out = if upper { self.lo[k] > val + bound_tol(val) } else { self.up[k] < val - bound_tol(val) };
                            if !out {
                                continue;
                            }
                            let (j, v) = ((lit / 2) as usize, (lit % 2) as f64);
                            let t = if v == 1.0 { self.tighten_upper(p, j, 0.0) } else { self.tighten_lower(p, j, 1.0) };
                            self.bimpl_stats[1] += t as u64;
                            if t && self.bimpl_reason {
                                BIMPL_COUNT[1].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                            }
                            if self.infeasible {
                                break;
                            }
                        }
                    }
                    if self.infeasible {
                        break;
                    }
                }
                self.cur_reason = saved_reason;
                if self.infeasible {
                    break;
                }
            }
            // 試作 `ENOMOTO_MIP_CYCRULE`: 行が境界を 1 つずつ動かす前に、輪を先に見る
            if self.cyc.as_ref().is_some_and(|c| !c.idle()) {
                if !self.cyc_run(p, &mut stop, &mut work) {
                    stopped = true;
                    break;
                }
                if self.infeasible {
                    break;
                }
            }
            if stop.as_mut().is_some_and(|f| f()) {
                stopped = true;
                break;
            }
            let Some(i) = self.queue.pop() else {
                // `ENOMOTO_MIP_ROOT_OBJ_PROBE_HULL=2` の含意が待ち行列に残っていれば続ける (含意だけで動いた列が行を持たないとき)
                if self.bimpl.is_some() && (!self.bimpl_queue.is_empty() || (self.impl_adj.is_some() && !self.impl_queue.is_empty())) {
                    continue;
                }
                // 試作 `ENOMOTO_MIP_GRPACT`: ふつうの伝播が止まってから、組で見る
                if self.grp.as_ref().is_some_and(|g| !g.idle()) {
                    let (w, n) = (work, self.n_set);
                    let more = self.grp_run(p, &mut work);
                    grp_w.0 += self.n_set - n;
                    grp_w.1 += work - w;
                    if more && !self.infeasible {
                        continue;
                    }
                }
                break;
            };
            self.in_queue[i] = false;
            // 走査を省いた行は数えない
            let (mut use_up, mut use_lo) = self.row_sides(p, i);
            // 走る側がなく矛盾もないと分かった行は、[`Self::propagate_row`] が何もせず真を返すので呼ばない (取り出す行の多くがこれ。analysis/rework_20261228)。
            // 走らない側は、右辺が無限・無限の項が 2 つ以上・余裕 >= 0 (`row_cap`・`dcap` は 0 以上。許しの 1e-9 は `row_tol` より小さい) のどれかなので、破れていない
            let mut idle = !use_up && !use_lo;
            if use_up || use_lo {
                work += p.rows[i].len();
                // 手間の数えは走査したものとして足す (数えを見る判断が変わらないように)
                if !self.nonint {
                    let cap = self.dcap[i];
                    let (rlo, rup, _) = self.row_now(p, i);
                    // 走る側の全部で余裕が足りるときだけ行ごと省く (片側だけ省くと、走査の途中でもう片側が締めて余裕が減った分を拾えず、順が変わる)
                    let up_ok = !use_up || (self.min_inf[i] == 0 && rup - self.min_act[i] >= cap);
                    if up_ok && (!use_lo || (self.max_inf[i] == 0 && self.max_act[i] - rlo >= cap)) {
                        (use_up, use_lo) = (false, false);
                        idle = cap >= 0.0;
                    }
                }
            }
            if idle {
                debug_assert!(self.propagate_row(p, i, false, false));
                self.cur_reason = -1;
            } else {
                if let Some(c) = self.cyc.as_mut().filter(|c| c.sh.is_some() && c.data.edge_row[i]) {
                    let sh = c.sh.as_mut().unwrap();
                    if std::mem::replace(&mut sh.row_at[i], sh.call + 1) == sh.call + 1 {
                        sh.rescan += p.rows[i].len() as u64;
                    }
                }
                // 節だけで締まった行からの締めは、大域の行では説明できないので葉 (-2) にする
                self.cur_reason = if self.row_now(p, i).2 { -2 } else { i as i32 };
                let r0 = self.stack.len();
                let ok = self.propagate_row(p, i, use_up, use_lo);
                self.cur_reason = -1;
                if let Some(c) = &mut self.cyc {
                    let n = self.stack[r0.min(self.stack.len())..].iter().filter(|x| !c.data.is_node[x.col]).count();
                    c.found(0, n as u64 + u64::from(!ok));
                }
                if !ok {
                    self.infeasible = true;
                    break;
                }
                if self.infeasible {
                    break;
                }
            }
            if work > nnz_limit {
                // 打ち切り (残りは次回に回す)
                WORK_CUTS.with(|w| w.set(w.get() + 1));
                super::dyncount::inc_main(super::dyncount::PROP_WORKCAP);
                cyc_cut = true;
                break;
            }
        }
        if let Some(c) = &mut self.cyc {
            c.earn((work - c.mark) as u64);
        }
        if let Some(g) = &mut self.grp {
            g.base.0 += (work - grp_w.1) as u64;
            g.base.1 += (self.n_set - grp_w.0) as u64;
        }
        // 走査した行の長さはまとめて足す (伝播の途中では読まないので、行ごとに足すのと同じ)
        DEBUG_WORK.with(|w| w.set(w.get() + work as u64));
        crate::ticks::add(crate::ticks::PROP, work as u64);
        if self.cyc.is_some() && super::cycrule::mode() == 2 {
            self.cyc_shadow_end(p, cyc_s0, work as u64, cyc_cut || stopped);
        }
        if stopped && !self.infeasible {
            return None;
        }
        Some(!self.infeasible)
    }

    /// 行 `i` の (上限側, 下限側) から境界が締まりうるか (走査が必要か)。余裕が行の最大の幅以上なら、その側からは
    /// どの境界も締まらない。
    fn row_sides(&self, p: &MipProblem, i: usize) -> (bool, bool) {
        let cap = self.row_cap[i];
        let (lo_r, up_r, _) = self.row_now(p, i);
        // 幅 `cap` に 1 足りない余裕を「足りる」とみてよいのは、厳密な整数の行でないときだけ
        let enough = |slack: f64| slack >= cap - 1e-9 * (1.0 + cap) && !(slack < cap - 0.5 && self.unit_row(p, i));
        let up_side = up_r.is_finite() && self.min_inf[i] <= 1 && !(self.min_inf[i] == 0 && enough(up_r - self.min_act[i]));
        let lo_side = lo_r.is_finite() && self.max_inf[i] <= 1 && !(self.max_inf[i] == 0 && enough(self.max_act[i] - lo_r));
        (up_side, lo_side)
    }

    /// 行 `i` の破れを 1 の単位で判定するか ([`super::problem::exact_int_row`]、誤差の控えのない行だけ)
    #[cold]
    fn unit_row(&self, p: &MipProblem, i: usize) -> bool {
        super::problem::introw_on() && self.row_err(i) == 0.0 && p.exact_int_row(i)
    }

    /// 行 `i` の活動が右辺を `d` だけ破る ([`row_tol`] の内) とき、厳密な整数の行の 1 以上の破れとして矛盾とみるか
    #[inline]
    fn unit_broken(&self, p: &MipProblem, i: usize, d: f64) -> bool {
        d > 0.5 && self.unit_row(p, i)
    }

    /// 行 `i` の誤差の上界 (付いていなければ 0)。行を伝播の外で使う所 ([`super::linlearn`]) も、この分だけ緩める
    #[inline]
    pub(crate) fn row_err(&self, i: usize) -> f64 {
        self.round_err.as_ref().map_or(0.0, |v| v[i])
    }

    /// 行 `i` で境界を締める。`use_up`/`use_lo` は [`Self::row_sides`] の結果 (今の活動量で計算したもの)。
    fn propagate_row(&mut self, p: &MipProblem, i: usize, use_up: bool, use_lo: bool) -> bool {
        // 係数の範囲が広い問題では、行の両側を活動量の丸めの分だけ外へ緩めてから使う ([`row_round_err`]。ふつうの問題では 0)
        let err = self.row_err(i);
        let (lo_r, up_r, node_only) = self.row_now(p, i);
        let lo_r = lo_r - err;
        let up_r = up_r + err;
        if up_r.is_finite() && self.min_inf[i] == 0 && (self.min_act[i] > up_r + row_tol(up_r, self.min_act[i]) || self.unit_broken(p, i, self.min_act[i] - up_r)) {
            if self.conflict.is_none() && !node_only {
                self.conflict = Some(ConflictSrc::Row(i, true));
            }
            return false;
        }
        if lo_r.is_finite() && self.max_inf[i] == 0 && (self.max_act[i] < lo_r - row_tol(lo_r, self.max_act[i]) || self.unit_broken(p, i, lo_r - self.max_act[i])) {
            if self.conflict.is_none() && !node_only {
                self.conflict = Some(ConflictSrc::Row(i, false));
            }
            return false;
        }
        if !use_up && !use_lo {
            return true;
        }
        let row = &p.rows[i];
        // 試作 `ENOMOTO_MIP_BIGMPROP`: 大 M の行の y と、y が決まったときの連続列の細かい締め
        let by = self.bigm.as_ref().map_or(0, |t| t[i]) as usize;
        let fine = by > 0 && bigmprop('c') && self.lo[by - 1] == self.up[by - 1];
        let saved_frac = self.cont_frac;
        if fine {
            self.cont_frac = Some(bigmprop_frac());
        }
        let mut cap = 0.0f64;
        // 締まらない列の早い見切り: |a| × 幅が走る側の余裕以下なら、候補の値は今の境界より緩いので、割り算も呼び出しもせずに飛ばす
        // (`dcap` と同じ理屈と条件。丸めの誤差が効きうる行・整数でない境界の整数列・大 M の行では使わない)。余裕は境界を動かしうる呼び出しの後で取り直す
        // 丸めの誤差は行全体で足りるか (`quick`) を先に見て、足りなければ列ごとに見る。
        // 無限の項がある側は、その項が 1 つならその列だけ、2 つ以上ならどの列も締めない ([`act_fin`] でない項も無限と数えるので、項の大きさも見る)
        let plain = !self.nonint && by == 0;
        let err = {
            let fin = |b: f64| if b.is_finite() { b.abs() } else { 0.0 };
            (2.0 * (self.min_act[i].abs() + self.max_act[i].abs()) + fin(up_r) + fin(lo_r)) * 1e-15
        };
        let quick = err <= 1e-10 * self.row_amin[i];
        let frac = if quick { 0.0 } else { 0.1 * self.cont_frac.unwrap_or_else(cont_step_frac) };
        let room = |d: &Self| -> (f64, bool) {
            if !plain {
                return (-1.0, false);
            }
            let u = if !use_up || d.min_inf[i] > 0 { f64::MAX } else { up_r - d.min_act[i] };
            let l = if !use_lo || d.max_inf[i] > 0 { f64::MAX } else { d.max_act[i] - lo_r };
            (u.min(l), (use_up && d.min_inf[i] > 0) || (use_lo && d.max_inf[i] > 0))
        };
        let (mut slack, mut inf) = room(self);
        // 厳密な整数の行か (境界の丸めの余裕 1e-6 が行の 1 単位を越える、|係数| 1e6 以上の整数列で初めて調べる)
        let mut unit: Option<bool> = None;
        // 境界が実際に動いた回数 (`n_set`)。動いていなければ、余裕と列の幅は前のまま (項目の多くは境界を動かさない。analysis/rework_20261228)
        let mut n_set = self.n_set;
        for k in 0..row.len() {
            let (j, a) = row[k];
            let w = a.abs() * (self.up[j] - self.lo[j]);
            if w <= slack
                && (quick || {
                    let e = err + a.abs() * (self.lo[j].abs() + self.up[j].abs()) * 1e-15;
                    // 整数列は 1e-6 の余裕で丸め、連続列は幅の `cont_frac` 倍より締まるときだけ採る
                    e <= if p.is_int[j] { 1e-7 * a.abs() } else { 1e-10 * a.abs() + frac * w }
                })
                && (!inf || (act_fin(a * self.lo[j]) && act_fin(a * self.up[j])))
            {
                cap = cap.max(w);
                continue;
            }
            if by == j + 1 && bigmprop('y') && self.lo[j] < self.up[j] {
                // y を、M で割らずに、y を効く値に置いた行の破れで決める (行の許容は y を置いた後の右辺の大きさで取る)
                if !self.bigm_fix_y(p, i, j, a, use_up, use_lo) {
                    self.cont_frac = saved_frac;
                    return false;
                }
            }
            if use_up && self.min_inf[i] <= 1 {
                let cmin = if a > 0.0 { a * self.lo[j] } else { a * self.up[j] };
                let rest = if act_fin(cmin) {
                    if self.min_inf[i] == 0 {
                        Some(self.min_act[i] - cmin)
                    } else {
                        None
                    }
                } else if self.min_inf[i] == 1 {
                    Some(self.min_act[i])
                } else {
                    None
                };
                if let Some(rest) = rest {
                    let v = (up_r - rest) / a;
                    let v = if a.abs() * FEASTOL >= 1.0 && *unit.get_or_insert_with(|| !self.nonint && self.unit_row(p, i)) { int_bound(up_r - rest, a, true) } else { v };
                    if a > 0.0 {
                        self.propose_upper(p, j, v);
                    } else {
                        self.propose_lower(p, j, v);
                    }
                    if self.infeasible {
                        self.cont_frac = saved_frac;
                        return false;
                    }
                }
            }
            if use_lo && self.max_inf[i] <= 1 {
                let cmax = if a > 0.0 { a * self.up[j] } else { a * self.lo[j] };
                let rest = if act_fin(cmax) {
                    if self.max_inf[i] == 0 {
                        Some(self.max_act[i] - cmax)
                    } else {
                        None
                    }
                } else if self.max_inf[i] == 1 {
                    Some(self.max_act[i])
                } else {
                    None
                };
                if let Some(rest) = rest {
                    let v = (lo_r - rest) / a;
                    let v = if a.abs() * FEASTOL >= 1.0 && *unit.get_or_insert_with(|| !self.nonint && self.unit_row(p, i)) { int_bound(lo_r - rest, a, false) } else { v };
                    if a > 0.0 {
                        self.propose_lower(p, j, v);
                    } else {
                        self.propose_upper(p, j, v);
                    }
                    if self.infeasible {
                        self.cont_frac = saved_frac;
                        return false;
                    }
                }
            }
            if self.n_set == n_set {
                cap = cap.max(w);
                continue;
            }
            n_set = self.n_set;
            cap = cap.max(a.abs() * (self.up[j] - self.lo[j]));
            (slack, inf) = room(self);
        }
        self.cont_frac = saved_frac;
        if by == 0 {
            // 候補の値 v = (右辺 − 残り) / a の丸めの誤差が 1e-10 を越えうる行では使わない (整数列の余裕は 1e-6、連続列は 1e-9)
            let mag = cap + self.min_act[i].abs() + self.max_act[i].abs() + if up_r.is_finite() { up_r.abs() } else { 0.0 } + if lo_r.is_finite() { lo_r.abs() } else { 0.0 };
            if cap < self.dcap[i] && mag * 1e-15 <= 1e-10 * self.row_amin[i] {
                if !self.stack.is_empty() {
                    self.dcap_log.push((self.stack.len() as u32, i as u32, self.dcap[i]));
                }
                self.dcap[i] = cap;
            }
        }
        true
    }

    /// 試作 `ENOMOTO_MIP_BIGMPROP` の `y`: 行 `i` の 0-1 列 `j` (係数 `a`) を、効く値に置くと行が許容を越えて破れるなら、緩む値に決める。
    /// 今の伝播 (`propose_upper`) は y の候補 (右辺 − 残り) / a を 1e-6 の余裕で丸めるので、破れが |a| × 1e-6 を越えないと決まらない
    /// (M = 1e7 なら 10)。ここでは破れを行の単位で比べる。理由は行 `i` (今の `cur_reason`)。矛盾なら偽
    fn bigm_fix_y(&mut self, p: &MipProblem, i: usize, j: usize, a: f64, use_up: bool, use_lo: bool) -> bool {
        let (lo_r, up_r, _) = self.row_now(p, i);
        let mut fix: Option<f64> = None;
        let mut extra = false;
        if use_up && up_r.is_finite() && self.min_inf[i] == 0 {
            // 残り (y を除く) の最小の活動量
            let rest = self.min_act[i] - if a > 0.0 { a * self.lo[j] } else { a * self.up[j] };
            // a > 0 なら y = 1 で、a < 0 なら y = 0 で、行 (≤ up_r) が効く
            let (v_act, b_act) = if a > 0.0 { (1.0, up_r - a) } else { (0.0, up_r) };
            if rest > b_act + row_tol(b_act, rest) {
                fix = Some(1.0 - v_act);
                // 今の伝播 (`propose_upper`・`propose_lower`) でも決まるか: y の候補 (up_r − rest) / a を 1e-6 の余裕で丸める
                let v = (up_r - rest) / a;
                extra = if a > 0.0 { int_up(v) >= 1.0 } else { int_lo(v) <= 0.0 };
            }
        }
        if fix.is_none() && use_lo && lo_r.is_finite() && self.max_inf[i] == 0 {
            let rest = self.max_act[i] - if a > 0.0 { a * self.up[j] } else { a * self.lo[j] };
            // a > 0 なら y = 0 で、a < 0 なら y = 1 で、行 (≥ lo_r) が効く
            let (v_act, b_act) = if a > 0.0 { (0.0, lo_r) } else { (1.0, lo_r + a) };
            if rest < b_act - row_tol(b_act, rest) {
                fix = Some(1.0 - v_act);
                let v = (lo_r - rest) / a;
                extra = if a > 0.0 { int_lo(v) <= 0.0 } else { int_up(v) >= 1.0 };
            }
        }
        if let Some(v) = fix {
            BIGMPROP_FIX.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
            if extra {
                BIGMPROP_EXTRA.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
            }
            if v == 0.0 {
                self.set_bound(p, j, true, 0.0, true);
            } else {
                self.set_bound(p, j, false, 1.0, true);
            }
            if self.infeasible {
                return false;
            }
        }
        true
    }

    /// 弱い変更 ([`Self::weak`]) 1 つが説明に選ばれた回数が、ほかの変更 1 つの回数以上か (どちらも 1 を足して比べる。始めは試す)
    fn weak_pays(&self) -> bool {
        let r = |i: usize| (self.weak_use.used[i].load(std::sync::atomic::Ordering::Relaxed) as f64 + 1.0) / (self.weak_use.made[i] as f64 + 1.0);
        r(0) >= r(1)
    }

    /// 列 `j` の境界 (下限, 上限)。1 本の行の締めだけで有限になった側 ([`Self::weak`]) は無限とみなす
    fn strong_bounds(&self, j: usize) -> (f64, f64) {
        let weak = |i: usize| self.weak.get(i).copied().unwrap_or(false);
        (if weak(2 * j) { f64::NEG_INFINITY } else { self.lo[j] }, if weak(2 * j + 1) { f64::INFINITY } else { self.up[j] })
    }

    /// 伝播で得た上限の候補を、意味のある締め付けなら適用する。絶対値が [`HUGE_ACT`] を越える値は置かない。
    fn propose_upper(&mut self, p: &MipProblem, j: usize, v: f64) {
        if !v.is_finite() || v.abs() > HUGE_ACT {
            return;
        }
        let (lo, cur) = self.strong_bounds(j);
        let nv = if p.is_int[j] {
            int_up(v)
        } else {
            // 数値誤差で実行可能点を切らないよう少し緩める。
            let nv = v + 1e-9 * (1.0 + v.abs());
            // 連続変数は、無限から有限になるか、幅の 30% ([`cont_step_frac`]) 以上締まるときだけ採る (細かい締め付けの連鎖を防ぐ)。
            if cur.is_finite() {
                let range = cur - lo;
                let gain = cur - nv;
                if gain > 0.0 {
                    super::dyncount::inc_main(super::dyncount::S3PROP_CONT_JUDGED);
                }
                if !(gain > self.cont_frac.unwrap_or_else(cont_step_frac) * range.max(1e-9) || (range.is_infinite() && gain > 1e-3 * (1.0 + cur.abs()))) {
                    if gain > 0.0 {
                        super::dyncount::inc_main(super::dyncount::S3PROP_CONT_REJECTED);
                    }
                    return;
                }
            }
            nv
        };
        if nv < self.up[j] {
            self.set_bound(p, j, true, nv, true);
        }
    }

    fn propose_lower(&mut self, p: &MipProblem, j: usize, v: f64) {
        if !v.is_finite() || v.abs() > HUGE_ACT {
            return;
        }
        let (cur, up) = self.strong_bounds(j);
        let nv = if p.is_int[j] {
            int_lo(v)
        } else {
            let nv = v - 1e-9 * (1.0 + v.abs());
            if cur.is_finite() {
                let range = up - cur;
                let gain = nv - cur;
                if gain > 0.0 {
                    super::dyncount::inc_main(super::dyncount::S3PROP_CONT_JUDGED);
                }
                if !(gain > self.cont_frac.unwrap_or_else(cont_step_frac) * range.max(1e-9) || (range.is_infinite() && gain > 1e-3 * (1.0 + cur.abs()))) {
                    if gain > 0.0 {
                        super::dyncount::inc_main(super::dyncount::S3PROP_CONT_REJECTED);
                    }
                    return;
                }
            }
            nv
        };
        if nv > self.lo[j] {
            self.set_bound(p, j, false, nv, true);
        }
    }

    /// 衝突解析 (含意グラフ、1-UIP): 直前の伝播の矛盾 (`conflict`) を、その原因になった境界の変更に戻し、
    /// 伝播で生じた変更をその理由 (伝播した行の、その時点の他の列の境界) で置き換える、を最後の決定のレベルで
    /// 変更が 1 つになるまで (または置き換えられない変更に当たるまで) 続ける。戻り値は、同時には成り立たない
    /// 境界の組 (列, 上限か, 値) (下限なら `x_j >= 値`、上限なら `x_j <= 値`)。根の境界 (記録にない) は大域的に
    /// 成り立つので含めない。矛盾がない、決定がない (根で矛盾)、大きすぎる場合は `None`。
    pub fn analyze_conflict(&self, p: &MipProblem, max_len: usize) -> Option<Vec<(usize, bool, f64)>> {
        let src = self.conflict?;
        self.resolve_conflict(p, Err(src), max_len, false)
    }

    /// [`Self::analyze_conflict`] で、最後の決定のレベルだけでなく全てのレベルの伝播による変更を理由で置き換え、
    /// 決定 (分枝など) だけの組にする (1-UIP の組が 0-1 列以外の境界を含んで線形の行にできないときの代わり)。
    pub fn analyze_conflict_decisions(&self, p: &MipProblem, max_len: usize) -> Option<Vec<(usize, bool, f64)>> {
        let src = self.conflict?;
        self.resolve_conflict(p, Err(src), max_len, true)
    }

    /// 今のノードで破れている証明 `sum coefs x <= rhs` (双対証明・Farkas の証明) から衝突を作る (HiGHS の
    /// `conflictAnalysis` と同じ): 証明の最小活動量を上げている境界の変更 (係数が正なら下限、負なら上限) から始めて、
    /// [`Self::analyze_conflict`] と同じく 1-UIP まで理由で置き換える。
    /// `decisions` なら [`Self::analyze_conflict_decisions`] と同じく決定だけの組にする。
    pub fn analyze_proof_conflict(&self, p: &MipProblem, coefs: &[(usize, f64)], max_len: usize, decisions: bool) -> Option<Vec<(usize, bool, f64)>> {
        self.resolve_conflict(p, Ok(coefs), max_len, decisions)
    }

    /// 以後の境界の変更を「外から来た変更」(双対証明・衝突プール・オービトープの固定など、理由で置き換えられないが
    /// 分枝の決定でもないもの、理由 `-2`) として記録する (`false` で分枝の決定 `-1` に戻す)。衝突解析の深さの
    /// 段は分枝の決定だけで区切る。
    pub fn set_external(&mut self, on: bool) {
        self.cur_reason = if on { -2 } else { -1 };
    }

    /// 1 本の行 `sum c_j x_j <= u` の最小活動度で境界を 1 回締める (カットの貯めの伝播 `cutpool_prop_cut` と、目的の行・被約費用の行の
    /// 伝播 `propagate_le_row_ex` の共通部分)。
    /// - 最小活動度 (`c > 0` なら下限、`c < 0` なら上限を使う) の無限の項が 2 つ以上なら [`LeRowTighten::Skip`]。
    ///   無限の項がなく、最小活動度が `u + 1e-6 (1 + |u|)` を越えれば [`LeRowTighten::Infeasible`]。
    /// - 無限の項が 1 つならその列だけ、なければ幅 (の係数倍) が余り `gap = u - 最小活動度` を越える列を締める。
    ///   締める量が `1e-6 (1 + min(|境界|, 1e6))` 以下なら締めない。連続列は `cont_frac > 0` なら、さらに幅の `cont_frac` 倍より
    ///   多く縮むときだけ締める。`int_only` なら整数列だけ締める。
    /// - `before` は、締め始める前に 1 回だけ呼ぶ (変更の出どころの印を置くなど。`Skip`・`Infeasible` では呼ばない)。
    /// - 締めた数を [`LeRowTighten::Done`] で返す。締めて空になったら、そこで止まる (`self.infeasible` が立つ)。
    pub fn tighten_le_row(
        &mut self,
        p: &MipProblem,
        row: impl Iterator<Item = (usize, f64)> + Clone,
        u: f64,
        cont_frac: f64,
        int_only: bool,
        before: impl FnOnce(&mut Self),
    ) -> LeRowTighten {
        // `ENOMOTO_MIP_DET1T` の `k` (既定) (LCGBANK の LCG の間だけ): 読む項の数 (下で 1 回、締めるときにもう 1 回読む)
        crate::ticks::lcg_count(7, row.size_hint().0 as u64 + 1);
        let mut minact = 0.0f64;
        let mut ninf = 0usize;
        let mut infj = usize::MAX;
        // `ENOMOTO_MIP_UNIFY_FIX` の `p`: 無限の項を積 `c b` で見る ([`Self::recompute_activities`] と同じ。境界が有限でも積があふれると
        // 最小活動度が ±∞ になり、矛盾と誤って判定しうる)
        let prod = super::solver::unify_fix('p');
        for (j, c) in row.clone() {
            let b = if c > 0.0 { self.lo[j] } else { self.up[j] };
            if if prod { act_fin(c * b) } else { b.is_finite() && act_fin(c * b) } {
                minact += c * b;
            } else {
                ninf += 1;
                infj = j;
            }
        }
        if ninf >= 2 {
            return LeRowTighten::Skip;
        }
        // 最小活動度の丸めの量 `8ε Σ |c b|` ([`MipProblem::is_feasible`] と同じ見積り)。上の許容 (右辺や境界の大きさに比例) は、大きい項が
        // 打ち消し合う行の桁落ちを見ていないので、効くときだけこの分を足す。締めるときにだけ計算する (analysis/widecoef_20261224 の 52 節)
        let on = tunable!("ENOMOTO_T_LEROW_ROUND", 1usize, usize) != 0;
        let mag = |d: &Self| -> f64 {
            let s: f64 = row.clone().map(|(j, c)| c * if c > 0.0 { d.lo[j] } else { d.up[j] }).filter(|t| act_fin(*t)).map(f64::abs).sum();
            8.0 * f64::EPSILON * (s + u.abs())
        };
        let mut round = f64::NAN;
        if ninf == 0 && minact > u + 1e-6 * (1.0 + u.abs()) {
            round = if on { mag(self) } else { 0.0 };
            if minact > u + 1e-6 * (1.0 + u.abs()) + round {
                return LeRowTighten::Infeasible;
            }
        }
        before(self);
        let gap = u - minact;
        let mut n = 0usize;
        // 弱い締めが引き合わない間は、幅が無限の側も、弱い締めで有限になった側も締めない
        let rest = lerow_inf() && lerow_use() && !self.weak_pays();
        for (j, c) in row.clone() {
            if (ninf == 1 && j != infj) || (int_only && !p.is_int[j]) {
                continue;
            }
            let (lo, up) = (self.lo[j], self.up[j]);
            if ninf == 0 && c.abs() * (up - lo) <= gap + 1e-9 * (1.0 + gap.abs()) {
                continue;
            }
            // 締める量の下限: 整数列 (と `cont_frac` が 0 の連続列) は 1e-6 (1 + min(|境界|, 1e6))
            // 幅が無限の連続列は、`cont_frac` の下限が無限になって締めない (`v < up - need` が `inf - inf` の比べで偽)。試作 `ENOMOTO_MIP_LEROWINF` は
            // 行の伝播 ([`Self::propose_upper`]) と同じく、その側が無限なら有限の新しい境界を採り、有限なら境界の大きさの 0.1% より縮むときに締める
            let wide = cont_frac > 0.0 && !p.is_int[j] && (up - lo).is_infinite();
            if rest && cont_frac > 0.0 && !p.is_int[j] && self.weak.get(2 * j + usize::from(c > 0.0)).copied().unwrap_or(false) {
                continue;
            }
            let need = |b: f64| {
                let base = 1e-6 * (1.0 + b.abs().min(1e6));
                if wide && lerow_inf() && !rest {
                    if b.is_finite() { 1e-3 * (1.0 + b.abs()) } else { 0.0 }
                } else if cont_frac > 0.0 && !p.is_int[j] {
                    (cont_frac * (up - lo)).max(base)
                } else {
                    base
                }
            };
            if wide {
                let v = if c > 0.0 { if ninf == 0 { lo + gap / c } else { gap / c } } else if ninf == 0 { up + gap / c } else { gap / c };
                let b = if c > 0.0 { up } else { lo };
                if v.abs() > HUGE_ACT || !v.is_finite() {
                    lerow_inf_note(j, b, v, 2);
                    continue;
                }
                let gain = if c > 0.0 { b - v } else { v - b };
                if gain > if b.is_finite() { 1e-3 * (1.0 + b.abs()) } else { 0.0 } {
                    lerow_inf_note(j, b, v, usize::from(lerow_inf() && !rest));
                }
            }
            self.weak_cur = !p.is_int[j] && lerow_weak();
            let tight = if c > 0.0 {
                let v = if ninf == 0 { lo + gap / c } else { gap / c };
                v < up - need(up) && {
                    if round.is_nan() {
                        round = if on { mag(self) } else { 0.0 };
                    }
                    let v = v + lerow_slack(round / c);
                    v < up - need(up) && self.tighten_upper(p, j, v)
                }
            } else {
                let v = if ninf == 0 { up + gap / c } else { gap / c };
                v > lo + need(lo) && {
                    if round.is_nan() {
                        round = if on { mag(self) } else { 0.0 };
                    }
                    let v = v - lerow_slack(round / -c);
                    v > lo + need(lo) && self.tighten_lower(p, j, v)
                }
            };
            self.weak_cur = false;
            n += tight as usize;
            if self.infeasible {
                break;
            }
        }
        LeRowTighten::Done(n)
    }

    /// 1 本の行 `sum c_j x_j <= u` (定数項を除いた打ち切り値の目的の行) で、各列を「ほかの列の最小活動量 `rest` から
    /// `c_j x_j <= u - rest`」で 1 回締める (`Solver::global_obj_prop_ex` と FIXMORE の `obj_row_pass` の共通部分)。
    /// 最小活動量の無限の項が 2 つ以上なら何もしない (`Some(0)`)。連続列は丸め誤差の分 `1e-9 (1 + |lim|)` だけ緩める。
    /// `int_slack` なら整数列も同じだけ緩める (整数列は `tighten_*` が許容誤差を足して切り捨てる)。締めた数を返し、矛盾なら None
    pub fn tighten_le_row_rest(&mut self, p: &MipProblem, row: &[(usize, f64)], u: f64, int_slack: bool) -> Option<usize> {
        let (mut minact, mut ninf) = (0.0f64, 0usize);
        // `ENOMOTO_MIP_UNIFY_FIX` の `p`: 無限の項を積 `c b` で見る ([`Self::tighten_le_row`] と同じ)
        let prod = super::solver::unify_fix('p');
        let fin = |c: f64, b: f64| if prod { act_fin(c * b) } else { b.is_finite() && act_fin(c * b) };
        for &(j, c) in row {
            let b = if c > 0.0 { self.lo[j] } else { self.up[j] };
            if fin(c, b) {
                minact += c * b;
            } else {
                ninf += 1;
            }
        }
        if ninf > 1 {
            return Some(0);
        }
        let mut round = f64::NAN;
        let mut n = 0usize;
        for &(j, c) in row {
            let b = if c > 0.0 { self.lo[j] } else { self.up[j] };
            let rest = if fin(c, b) {
                if ninf > 0 {
                    continue;
                }
                minact - c * b
            } else {
                minact
            };
            let lim = (u - rest) / c;
            let slack = if p.is_int[j] && !int_slack { 0.0 } else { 1e-9 * (1.0 + lim.abs()) };
            if if c > 0.0 { lim + slack >= self.up[j] } else { lim - slack <= self.lo[j] } {
                continue;
            }
            // 最小活動度の桁落ちの分 ([`Self::tighten_le_row`] の `ENOMOTO_T_LEROW_ROUND` と同じ。締められるときにだけ 1 回計算する)
            if round.is_nan() {
                let s: f64 = row.iter().map(|&(j, c)| c * if c > 0.0 { self.lo[j] } else { self.up[j] }).filter(|t| act_fin(*t)).map(f64::abs).sum();
                round = if tunable!("ENOMOTO_T_LEROW_ROUND", 1usize, usize) != 0 { 8.0 * f64::EPSILON * (s + u.abs()) } else { 0.0 };
            }
            let slack = slack + lerow_slack(round / c.abs());
            if c > 0.0 {
                if lim + slack < self.up[j] && self.tighten_upper(p, j, lim + slack) {
                    n += 1;
                }
            } else if lim - slack > self.lo[j] && self.tighten_lower(p, j, lim - slack) {
                n += 1;
            }
            if self.infeasible {
                return None;
            }
        }
        Some(n)
    }

    /// 診断用: 外から来た変更の出どころを理由の値で区別する (`-2 - tag`。衝突解析は `< 0` / `== -1` しか見ないので動作は同じ)。
    /// tag: 1 被約費用による局所的な固定、2 強分枝の子の打ち切りによる固定、3 オービトープの固定、4 双対証明の締め付け、
    /// 5 リテラルの衝突、6 目的関数の伝播。
    pub fn set_external_tag(&mut self, tag: i32) {
        self.cur_reason = -2 - tag;
    }

    /// 試作 `ENOMOTO_MIP_CONFLICT_PROOF_EXPLAIN` (既定、`=0` で切る): 以後の変更を「通し番号 `id` の双対証明で締めた」として記録する
    /// (理由 `PROOF_REASON_BASE - id`。番号が大きすぎれば従来の `-6`)。衝突解析で証明の行から説明できるようにする。
    pub fn set_proof_tag(&mut self, id: u64) {
        self.cur_reason = if id < 999_000_000 { PROOF_REASON_BASE - id as i32 } else { -6 };
    }

    /// 試作 `ENOMOTO_MIP_LCG1` の `r`: 以後の変更を「通し番号 `id` の局所の被約費用固定の行で締めた」として記録する ([`RC_REASON_BASE`])
    pub fn set_rc_tag(&mut self, id: u64) {
        self.cur_reason = RC_REASON_BASE - (id % RC_REASON_SPAN) as i32;
    }

    /// 最後の変更の理由を外からの変更の `tag` ([`Self::set_external_tag`] と同じ値) に置き換える (`LCG1` の `r` で、行から説明できないと分かった固定を葉に戻す)
    pub fn retag_last_external(&mut self, tag: i32) {
        if let Some(c) = self.stack.last_mut() {
            c.reason = -2 - tag;
        }
    }

    /// 試作 `ENOMOTO_MIP_LCG1` の `l` ([`super::logic`]): 以後の変更を「行 `i` で締めた」として記録する (行の伝播と同じ理由。衝突解析は行から説明する)
    pub fn set_row_reason(&mut self, i: usize) {
        self.cur_reason = i as i32;
    }

    /// 試作 `ENOMOTO_MIP_LCG1` の `o`: 以後の変更を「目的の伝播で締めた」として記録する ([`OBJ_REASON`])
    pub fn set_obj_tag(&mut self) {
        self.cur_reason = OBJ_REASON;
    }

    /// `ENOMOTO_MIP_CONFLICT_PROOF_EXPLAIN` と同じ試作: 以後の変更を「カットのプールの伝播で、写しの表の `idx` 番のカットで締めた」として記録する
    /// (番号が大きすぎれば従来の `-9`)。
    pub fn set_cut_tag(&mut self, idx: usize) {
        self.cur_reason = if idx < 1_000_000_000 { CUT_REASON_BASE - idx as i32 } else { -9 };
    }

    /// 診断用 (`ENOMOTO_MIP_REPLAY_LOG`): 変更の記録にある整数列の境界の変更を理由ごとに数える
    /// (B 決定 (分枝・含意を含む -1)、R 行の伝播、L 被約費用の局所的な固定、S 強分岐、O オービトープ、P 双対証明、
    /// F リテラルの衝突、J 目的関数の伝播、E その他の外からの変更、C カットプールの伝播、
    /// ただし C は `ENOMOTO_MIP_DEBUG_IMPL_TAG` の含意 (-9) と同じ値)。
    pub fn reason_counts_int(&self, p: &MipProblem) -> String {
        let mut c = [0u32; 10];
        for ch in &self.stack {
            if !p.is_int[ch.col] {
                continue;
            }
            let k = match ch.reason {
                -1 => 0,
                r if r >= 0 => 1,
                -3 => 2,
                -4 => 3,
                -5 => 4,
                -6 => 5,
                -7 => 6,
                -8 => 7,
                -9 => 9,
                _ => 8,
            };
            c[k] += 1;
        }
        format!("#B{},R{},L{},S{},O{},P{},F{},J{},E{},C{}", c[0], c[1], c[2], c[3], c[4], c[5], c[6], c[7], c[8], c[9])
    }

    /// 診断用 (`ENOMOTO_MIP_REPLAY_DETAIL`): 変更の記録にある整数列の境界の変更 `列{u|d}値{理由}` (理由の文字は
    /// [`Self::reason_counts_int`] と同じ)。
    pub fn int_changes_str(&self, p: &MipProblem) -> String {
        let nm = ['B', 'R', 'L', 'S', 'O', 'P', 'F', 'J', 'E', 'C'];
        let mut out = String::new();
        for ch in &self.stack {
            if !p.is_int[ch.col] {
                continue;
            }
            let k = match ch.reason {
                -1 => 0,
                r if r >= 0 => 1,
                -3 => 2,
                -4 => 3,
                -5 => 4,
                -6 => 5,
                -7 => 6,
                -8 => 7,
                -9 => 9,
                _ => 8,
            };
            out.push_str(&format!(" {}{}{}{}", ch.col, if ch.upper { 'd' } else { 'u' }, ch.new, nm[k]));
        }
        out
    }

    /// 診断用 (デバッグ解、`ENOMOTO_MIP_DEBUG_SOL`): 衝突解析の説明 1 段 (`sum_{terms} a_j x_j >= m_req` を位置 `before` より前の
    /// 変更の組 `chosen` と大域的な境界で示す) をデバッグ解 x で確かめる。`chosen` のリテラルが全部 x で成り立つのに
    /// `sum a_j x_j < m_req` なら、その段は x を誤って切る。そのとき、x が外れている大域的な境界 (使った `glo`・`gup`) も出す
    #[allow(clippy::too_many_arguments)]
    fn dbg_check_explain(&self, p: &MipProblem, terms: &[(usize, f64)], m_req: f64, before: usize, skip: usize, chosen: &[usize], glo: &dyn Fn(usize) -> f64, gup: &dyn Fn(usize) -> f64) {
        let Some(x) = &self.dbg_sol else { return };
        let holds = |k: usize| {
            let c = &self.stack[k];
            if c.upper { x[c.col] <= c.new + 1e-6 } else { x[c.col] >= c.new - 1e-6 }
        };
        if !chosen.iter().all(|&k| holds(k)) {
            return;
        }
        // 選んだ変更が許容の内側でしか成り立たなければ見かけ (デバッグ解は厳密にはその枝にない)
        let gap = dbg_lits_gap(x, chosen.iter().map(|&k| (self.stack[k].col, self.stack[k].upper, self.stack[k].new)));
        let act: f64 = terms.iter().filter(|&&(j, _)| j != skip).map(|&(j, a)| a * x[j]).sum();
        if act >= m_req - 1e-6 * (1.0 + m_req.abs()) {
            return;
        }
        let mut bad: Vec<String> = Vec::new();
        for &(j, a) in terms {
            if j == skip || a == 0.0 {
                continue;
            }
            let g = if a < 0.0 { gup(j) } else { glo(j) };
            let out = if a < 0.0 { x[j] > g + 1e-6 } else { x[j] < g - 1e-6 };
            if out {
                bad.push(format!("x{j}[{}] {} {g} (global [{}, {}])", x[j], if a < 0.0 { "upper" } else { "lower" }, self.global_lo[j], self.global_up[j]));
            }
        }
        let skip_s = if skip == usize::MAX { "start".to_string() } else { format!("for x{skip}") };
        if gap > 1e-9 {
            eprintln!("MIP_DBGTOL: conflict explanation ({skip_s}, before {before}) fails at the debug solution only within the tolerance: chosen changes miss it by {gap:.3e}, sum a x = {act:.10e} < required {m_req:.10e}");
            return;
        }
        eprintln!(
            "MIP_DEBUG_SOL: conflict explanation ({skip_s}, before {before}) is wrong at the debug solution: sum a x = {act:.10e} < required {m_req:.10e}, chosen {} changes (all hold), len {}; columns outside the bounds used as global: {}",
            chosen.len(),
            terms.len(),
            if bad.is_empty() { "none".to_string() } else { bad.join(" ") }
        );
    }

    /// HiGHS 式の衝突解析 (`HighsDomain::ConflictSet::conflictAnalysis`)。矛盾 (`start`) を、
    /// (1) 必要な分だけの境界の変更で説明し (`resolveLinearLeq`: 大域的な境界からの寄与の大きい変更から、矛盾を示すのに
    /// 足りるまで選ぶ)、(2) 分枝の深さの段ごとに、その段の変更が 1 つ (UIP) になるまで理由で置き換えて衝突を作り
    /// (最後の段から、衝突が出る限り、少なくとも 5 段)、(3) その UIP が伝播による変更なら、UIP を同じ段の理由で
    /// 置き換えた組と UIP の否定から「再収束」の衝突も作る。各衝突は同時には成り立たない境界のリテラルの組
    /// (列, 上限か, 値)。長さ `max_len` を超える衝突は作らない。
    pub fn analyze_multi(&self, p: &MipProblem, start: ConflictStart, max_len: usize, reconv: bool) -> Vec<Vec<(usize, bool, f64)>> {
        self.analyze_multi_bumps(p, start, max_len, reconv, None, None)
    }

    /// [`Self::analyze_multi`] と同じだが、`bumps` があれば HiGHS が衝突スコアを上げる境界の変更 (列, 上限か) を足す:
    /// 矛盾の最初の説明に使った変更全部 (長さの上限を調べる前) と、段ごとの置き換えで新しく加わった変更
    /// (HiGHS `conflictAnalysis` と `resolveDepth(.., increaseConflictScore = true)`。再収束の衝突の分は数えない)。
    pub fn analyze_multi_bumps(&self, p: &MipProblem, start: ConflictStart, max_len: usize, reconv: bool, mut bumps: Option<&mut Vec<(usize, bool)>>, proofs: Option<ProofLookup>) -> Vec<Vec<(usize, bool, f64)>> {
        // 遡れる変更: 行の伝播 (`>= 0`)、試作では双対証明の締め付け (通し番号つき) も
        let proof_ok = std::cell::RefCell::new(crate::fixhash::HashSet::<usize>::default());
        let resolvable = |k: usize| -> bool {
            let r = self.stack[k].reason;
            if r >= 0 {
                return true;
            }
            // 試作 `ENOMOTO_MIP_LCG1` の `o`・`i`: 目的の伝播 (行は呼び出し側が返す)・含意表の伝播
            if r == OBJ_REASON {
                return proofs.is_some();
            }
            if r == IMPL_REASON || r == BIMPL_REASON || cyc_reason_id(r).is_some() {
                return true;
            }
            if proofs.is_none() || r > PROOF_REASON_BASE {
                return false;
            }
            if r > CUT_REASON_BASE {
                // 双対証明の理由 (試作 `ENOMOTO_MIP_PE_SIG`: `proof_reason_budget` 個まで)
                if self.proof_reason_budget == u64::MAX {
                    return true;
                }
                let mut ok = proof_ok.borrow_mut();
                if ok.contains(&k) {
                    return true;
                }
                if (ok.len() as u64) < self.proof_reason_budget {
                    ok.insert(k);
                    return true;
                }
                return false;
            }
            if self.cut_none_leaf && proofs.is_some_and(|f| f(r).is_none()) {
                return false;
            }
            !self.cut_reason_leaf
        };
        let end = self.stack.len();
        let dec: Vec<usize> = (0..end).filter(|&k| self.stack[k].reason == -1).collect();
        if dec.is_empty() {
            return Vec::new();
        }
        let (rlo, rup) = self.root_bounds();
        // `ENOMOTO_MIP_DET1T` の `k` (既定) (LCGBANK の LCG の間だけ): 下の索引の確保と走査 (列 × 2 + 記録の長さ) を手間に数える
        crate::ticks::lcg_count(0, (2 * p.n + self.stack.len()) as u64);
        let glo = |j: usize| rlo[j].max(self.global_lo[j]);
        let gup = |j: usize| rup[j].min(self.global_up[j]);
        // (列, 側) ごとの最後の変更と、各変更の 1 つ前の同じ (列, 側) の変更 (前に辿って `before` より前のものを探す)
        const NONE: usize = usize::MAX;
        let mut last_lo = vec![NONE; p.n];
        let mut last_up = vec![NONE; p.n];
        let mut prev = vec![NONE; end];
        for (k, c) in self.stack.iter().enumerate() {
            let l = if c.upper { &mut last_up[c.col] } else { &mut last_lo[c.col] };
            prev[k] = *l;
            *l = k;
        }
        // `ENOMOTO_MIP_LCGTKX` (既定は入): 鎖を遡った歩数 (数の種類 13 walk)。1 回ごとに足すと重いので、この関数を抜けるときにまとめて足す
        struct Walk(std::cell::Cell<u64>);
        impl Drop for Walk {
            fn drop(&mut self) {
                crate::ticks::lcg_count_tkx(13, self.0.get());
            }
        }
        let walk = Walk(std::cell::Cell::new(0));
        // `ENOMOTO_MIP_WALKIDX` ([`walkidx`]、既定は入): 鎖を歩いた歩数の合計が記録の長さを越えたら、(列, 側) ごとに位置の順に並べた変更の索引を
        // 1 度だけ作り (記録の長さ + 列 × 2 の手間)、その後は二分探索で引く。返す変更と、`walk` に足す歩数 (鎖で歩いたはずの数 = 1 + `before` 以後の
        // 変更の数) は鎖と同じなので道筋は変わらない。鎖が短い解析では索引を作らない。境界が 1 ずつ動く整数の輪で記録が長いと、解析の 1 歩ごとに
        // 鎖を長く歩き直していた (fuzz_enum の生成元 40163 4T で前処理の LCG の手間の 99%、analysis/hang10035)
        let use_idx = walkidx();
        let idx: std::cell::RefCell<Option<(Vec<usize>, Vec<usize>)>> = std::cell::RefCell::new(None);
        let walked = std::cell::Cell::new(0u64);
        let latest_before = |j: usize, upper: bool, before: usize| -> Option<usize> {
            if use_idx && idx.borrow().is_none() && walked.get() > end as u64 {
                let mut off = vec![0usize; 2 * p.n + 1];
                for c in &self.stack {
                    off[2 * c.col + c.upper as usize + 1] += 1;
                }
                for key in 0..2 * p.n {
                    off[key + 1] += off[key];
                }
                let mut fill = off.clone();
                let mut at = vec![0usize; end];
                for (k, c) in self.stack.iter().enumerate() {
                    let key = 2 * c.col + c.upper as usize;
                    at[fill[key]] = k;
                    fill[key] += 1;
                }
                *idx.borrow_mut() = Some((off, at));
            }
            if let Some((off, at)) = idx.borrow().as_ref() {
                let key = 2 * j + upper as usize;
                let s = &at[off[key]..off[key + 1]];
                let i = s.partition_point(|&k| k < before);
                walk.0.set(walk.0.get() + 1 + (s.len() - i) as u64);
                return (i > 0).then(|| s[i - 1]);
            }
            let mut k = if upper { last_up[j] } else { last_lo[j] };
            let mut steps = 1u64;
            while k != NONE && k >= before {
                k = prev[k];
                steps += 1;
            }
            walk.0.set(walk.0.get() + steps);
            walked.set(walked.get() + steps);
            if k == NONE { None } else { Some(k) }
        };
        // 試作 `ENOMOTO_MIP_LCG1` の `i`: 含意表の伝播による変更 `k` の説明。締めた 0-1 列 j の文字 (上限 0 なら x_j = 1 (文字 2j)、
        // 下限 1 なら x_j = 0 (文字 2j+1)) と同時に成り立たない文字のうち、`k` より前に成り立っていたもの 1 つ。大域的に成り立てば説明は空
        // (`Some(None)`)、見つからなければ `None` (含意表が置き換えられたときなど。遡れない変更として扱う)
        let impl_expl0 = |k: usize| -> Option<Option<usize>> {
            let c = &self.stack[k];
            let adj = self.impl_adj.as_ref()?;
            let lit = 2 * c.col + usize::from(!c.upper);
            let mut found: Option<usize> = None;
            for &e in adj.get(lit) {
                let m = (e / 2) as usize;
                // 文字 e: 偶数なら x_m = 1 (下限 >= 1)、奇数なら x_m = 0 (上限 <= 0)
                let want_upper = e % 2 == 1;
                if if want_upper { gup(m) <= 0.0 } else { glo(m) >= 1.0 } {
                    return Some(None);
                }
                if found.is_none() {
                    if let Some(k2) = latest_before(m, want_upper, k) {
                        let v = self.stack[k2].new;
                        if if want_upper { v <= 0.0 } else { v >= 1.0 } {
                            found = Some(k2);
                        }
                    }
                }
            }
            found.map(Some)
        };
        // 同じ変更の説明は、遡れるかの確かめ (`resolvable`) と説明を取るとき (`explain_change0`) に続けて作り、作った回数の 5〜6 割が作り直しだった
        // (analysis/rework_20261228 の 7 節)。解析の間は記録も大域の境界も変わらないので、位置の下 6 ビットの枠に最後の答えを覚えて使い回す。
        // 鎖を遡った歩数 (`walk`、手間の数え) は、作り直したときと同じだけ足す
        let impl_memo: [std::cell::Cell<(usize, Option<Option<usize>>, u64)>; 64] = [const { std::cell::Cell::new((NONE, None, 0)) }; 64];
        let impl_expl = |k: usize| -> Option<Option<usize>> {
            let slot = &impl_memo[k & 63];
            let (k0, r, steps) = slot.get();
            if k0 == k {
                debug_assert_eq!(r, impl_expl0(k));
                walk.0.set(walk.0.get() + steps);
                return r;
            }
            let w0 = walk.0.get();
            let r = impl_expl0(k);
            slot.set((k, r, walk.0.get() - w0));
            r
        };
        // プロービングの融合の段 3 (`P`): 片側の含意の表の伝播による変更 `k` の説明 ([`BIMPL_REASON`])。向き (締めた列 y の含意
        // x_j = v ⇒ y の境界のうち、値が変更以上に強いもの) なら、x_j = v を成り立たせた変更。対偶 (0-1 列 x_j を 1 − v に締めた) なら、
        // 含意 x_j = v ⇒ y の境界の値の外に y を出した変更。大域的に成り立てば説明は空 (`Some(None)`)、見つからなければ `None` (遡れない変更)
        let bimpl_expl = |k: usize| -> Option<Option<usize>> {
            let c = &self.stack[k];
            let b = self.bimpl.as_ref()?;
            let y = c.col;
            for &(lit, upper, val) in &b.by_col[y] {
                if upper != c.upper {
                    continue;
                }
                // 締めた値 (整数列は丸める。[`Self::tighten_upper`] と同じ)
                let w = if p.is_int[y] { if upper { int_up(val) } else { int_lo(val) } } else { val };
                if if upper { w > c.new + bound_tol(c.new) } else { w < c.new - bound_tol(c.new) } {
                    continue;
                }
                let (j, v) = ((lit / 2) as usize, lit % 2);
                // x_j = v: v = 1 なら下限 1 以上、v = 0 なら上限 0 以下
                let want_upper = v == 0;
                if if want_upper { gup(j) <= 0.0 } else { glo(j) >= 1.0 } {
                    return Some(None);
                }
                if let Some(k2) = latest_before(j, want_upper, k) {
                    let x = self.stack[k2].new;
                    if if want_upper { x <= 0.0 } else { x >= 1.0 } {
                        return Some(Some(k2));
                    }
                }
            }
            if p.is_int[y] {
                let v = if c.upper && c.new <= 0.0 {
                    1
                } else if !c.upper && c.new >= 1.0 {
                    0
                } else {
                    return None;
                };
                for &(z, upper, val) in &b.by_lit[2 * y + v] {
                    let z = z as usize;
                    if upper {
                        if glo(z) > val + bound_tol(val) {
                            return Some(None);
                        }
                        if let Some(k2) = latest_before(z, false, k) {
                            if self.stack[k2].new > val + bound_tol(val) {
                                return Some(Some(k2));
                            }
                        }
                    } else {
                        if gup(z) < val - bound_tol(val) {
                            return Some(None);
                        }
                        if let Some(k2) = latest_before(z, true, k) {
                            if self.stack[k2].new < val - bound_tol(val) {
                                return Some(Some(k2));
                            }
                        }
                    }
                }
            }
            None
        };
        let resolvable = |k: usize| -> bool {
            resolvable(k) && (self.stack[k].reason != IMPL_REASON || impl_expl(k).is_some()) && (self.stack[k].reason != BIMPL_REASON || bimpl_expl(k).is_some())
        };
        // 1 回の解析で調べる行の項の数の上限 (長い行の問題で解析が重くなりすぎないように)
        let budget = std::cell::Cell::new(tunable!("ENOMOTO_T_MIP_CONFLICT_WORK", crate::noconst::or(crate::noconst::Nc::CWork, usize::MAX, 200_000usize), usize));
        super::dyncount::inc_main(super::dyncount::CONF_ANALYSES);
        let budget_hit = std::cell::Cell::new(false);
        // `sum_j a_j x_j >= m_req` (x_j は a_j > 0 なら下限、a_j < 0 なら上限) を示す、位置 `before` より前の変更の組。
        // 大域的な境界で足りない分を、寄与の大きい変更から選ぶ。足りなければ関わる変更を全部返す (従来の説明)
        // 試作 `ENOMOTO_MIP_LIFTEXPL` ([`liftexpl`]): 説明の持ち上げ
        let src = usize::from(self.conf_src.min(1));
        let (lift_t, lift_l, lift_ord) = liftexpl();
        let lift_on = if src == 0 { lift_t } else { lift_l };
        let lift_chk = lift_on && liftexpl_diag_mode() == b'c';
        // [`LIFT_KIND`] の種類 (説明している行の種類。数えるだけ)
        let lkind = std::cell::Cell::new(0usize);
        // 選んだ変更の組 `chosen` (係数は `coef`) で、余裕 `slack` (= 組の最小活動量 − 必要量、>= 0 のときだけ配る) を配る。
        // 変更 k (値 l、係数 a、大域的な境界 g) は、同じ列・同じ側の前の変更 (値 l' は l より弱い) に置き換えると a (l − l') を、
        // 大域的な境界に戻す (外す) と a (l − g) を余裕から使う。余裕が負にならない範囲で、最も弱い所まで弱める。
        // 前の変更は位置が小さいので、弱めた文字は浅い段に移る (衝突の段が減り、UIP に届きやすい)
        let lift = |chosen: Vec<usize>, coef: &[(usize, f64)], slack: f64| -> Vec<usize> {
            use std::sync::atomic::Ordering::Relaxed;
            LIFT_STATS[src][0].fetch_add(1, Relaxed);
            let lk = &LIFT_KIND[src][lkind.get()];
            lk[0].fetch_add(1, Relaxed);
            let mut s = slack;
            if s.partial_cmp(&0.0) != Some(std::cmp::Ordering::Greater) {
                return chosen;
            }
            let a_of = |k: usize| coef.iter().find(|&&(kk, _)| kk == k).map(|&(_, a)| a);
            let mut order: Vec<usize> = (0..chosen.len()).collect();
            if lift_ord == b'c' {
                // 寄与 (大域的な境界からの差、大域的な境界が無限なら最後) の大きい順
                let contrib = |k: usize| -> f64 {
                    let c = &self.stack[k];
                    let g = if c.upper { gup(c.col) } else { glo(c.col) };
                    match a_of(k) {
                        Some(a) if act_fin(a * g) => a * (c.new - g),
                        _ => f64::NEG_INFINITY,
                    }
                };
                order.sort_by(|&x, &y| contrib(chosen[y]).total_cmp(&contrib(chosen[x])));
            } else {
                order.sort_by(|&x, &y| chosen[y].cmp(&chosen[x]));
            }
            let mut out: Vec<Option<usize>> = chosen.iter().map(|&k| Some(k)).collect();
            let (mut dropped, mut weakened) = (0u64, 0u64);
            for i in order {
                let k = chosen[i];
                let Some(a) = a_of(k) else { continue };
                let c = &self.stack[k];
                let l = c.new;
                let g = if c.upper { gup(c.col) } else { glo(c.col) };
                if act_fin(a * g) && a * (l - g) <= s {
                    s -= a * (l - g);
                    out[i] = None;
                    dropped += 1;
                    continue;
                }
                // 同じ列・側の前の変更を、使う余裕が収まる限り遡る (前ほど弱い)
                let mut best: Option<(usize, f64)> = None;
                let mut kk = prev[k];
                while kk != NONE {
                    let use_ = a * (l - self.stack[kk].new);
                    if !(use_ <= s) {
                        break;
                    }
                    best = Some((kk, use_));
                    kk = prev[kk];
                }
                if let Some((kb, use_)) = best {
                    s -= use_;
                    out[i] = Some(kb);
                    weakened += 1;
                }
            }
            if dropped + weakened > 0 {
                LIFT_STATS[src][1].fetch_add(1, Relaxed);
                LIFT_STATS[src][2].fetch_add(dropped, Relaxed);
                LIFT_STATS[src][3].fetch_add(weakened, Relaxed);
                lk[1].fetch_add(1, Relaxed);
                lk[2].fetch_add(dropped, Relaxed);
                lk[3].fetch_add(weakened, Relaxed);
            }
            out.into_iter().flatten().collect()
        };
        // 検算 (診断): 持ち上げた組の値 (組にない列は大域的な境界) で、行の最小活動量が必要量に届くか
        let lift_check = |terms: &[(usize, f64)], chosen: &[usize], m_req: f64, tol: f64| {
            use std::sync::atomic::Ordering::Relaxed;
            LIFT_STATS[src][4].fetch_add(1, Relaxed);
            let mut act = 0.0f64;
            for &(j, a) in terms {
                let upper = a < 0.0;
                let v = chosen
                    .iter()
                    .filter(|&&k| self.stack[k].col == j && self.stack[k].upper == upper)
                    .map(|&k| self.stack[k].new)
                    .fold(if upper { gup(j) } else { glo(j) }, |acc, x| if upper { acc.min(x) } else { acc.max(x) });
                act += a * v;
            }
            if !(act >= m_req - tol) {
                let n = LIFT_STATS[src][5].fetch_add(1, Relaxed);
                if n < 5 {
                    eprintln!("MIP: LIFTEXPL check failed (src {src}): min activity {act:.12e} < required {m_req:.12e} (tol {tol:.3e}), {} changes", chosen.len());
                }
            }
        };
        // 試作 `ENOMOTO_MIP_OBJUB` の `b`・`d`・`w`: 説明に使った目的の列の境界が打ち切り値から出たものなら印を立てる (数えるだけ、説明は変えない)。
        // 変更なら目的の伝播 (`set_external_tag(6)` = -8、[`OBJ_REASON`]) によるもの、大域の境界なら打ち切り値なしで出る境界よりきついもの
        let cut_side = super::objub::CUT_SIDE.with(|c| c.get());
        let cut_change = |k: usize| cut_side.is_some_and(|(z, up, _)| self.stack[k].col == z && self.stack[k].upper == up && matches!(self.stack[k].reason, -8 | OBJ_REASON));
        let cut_global = |j: usize, upper: bool| cut_side.is_some_and(|(z, up, b)| j == z && upper == up && if up { gup(j) < b } else { glo(j) > b });
        let explain = |terms: &mut dyn Iterator<Item = (usize, f64)>, m_req: f64, before: usize, skip: usize, tol_cap: f64, err: f64| -> Option<Vec<usize>> {
            let glob_used = std::cell::Cell::new(false);
            // 診断用 (デバッグ解): 項を写しておき、説明の後でデバッグ解で確かめる ([`Self::dbg_check_explain`])
            let dbg_terms: Option<Vec<(usize, f64)>> = self.dbg_sol.as_ref().map(|_| (&mut *terms).collect());
            // 項の数 (手間の数え) が写す前と同じになるよう、1 本のスライスとして回す (`flatten` は長さの下限が 0 になり、診断で道筋が変わった)
            let mut dbg_it = dbg_terms.as_deref().unwrap_or(&[]).iter().copied();
            let terms: &mut dyn Iterator<Item = (usize, f64)> = if dbg_terms.is_some() { &mut dbg_it } else { terms };
            // `ENOMOTO_MIP_DET1T` の `k` (既定) (LCGBANK の LCG の間だけ): 説明に読む項の数を数える
            crate::ticks::lcg_count(1, terms.size_hint().0 as u64 + 1);
            let proved = std::cell::Cell::new(false);
            let res = (|| -> Option<Vec<usize>> {
            let mut base = 0.0f64;
            let mut cands: Vec<(f64, usize)> = Vec::new();
            let (lo_n, hi_n) = terms.size_hint();
            let n_terms = hi_n.unwrap_or(lo_n);
            if budget.get() < n_terms {
                if !budget_hit.replace(true) {
                    super::dyncount::inc_main(super::dyncount::CONF_WORK_CAP);
                    if self.conf_src.min(1) == 1 {
                        LCG_WORK_CAP.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                    }
                }
                return None;
            }
            budget.set(budget.get() - n_terms);
            let mut chosen: Vec<usize> = Vec::new();
            let mut all: Vec<usize> = Vec::new();
            // 試作 `LIFTEXPL`: 選んだ変更の係数 (向きをそろえた a) を覚える (持ち上げと検算に使う)
            let mut coef: Vec<(usize, f64)> = Vec::new();
            // 検算用に項を写す (診断のときだけ)
            let mut chk_terms: Vec<(usize, f64)> = Vec::new();
            for (j, a) in terms {
                if j == skip || a == 0.0 {
                    continue;
                }
                if lift_chk {
                    chk_terms.push((j, a));
                }
                let upper = a < 0.0;
                let g = if upper { gup(j) } else { glo(j) };
                if cut_side.is_some() && cut_global(j, upper) {
                    glob_used.set(true);
                }
                match latest_before(j, upper, before) {
                    Some(k) => {
                        let l = self.stack[k].new;
                        all.push(k);
                        // `ENOMOTO_MIP_HUGEACT` ([`act_fin`]): 大域の境界での寄与が巨大 (絶対値 1e15 超) なら無限の境界と同じに扱う。
                        // 巨大な a g と a (l − g) を足し引きすると桁落ちで余裕が 64〜128 ずれ、必要な変更を落として正しい解を切る節を学んでいた
                        // (fuzz_rcbig の big の種 167、LCG のスレッドが打ち切り値 120.0001 より良い解はないとして閉じた。analysis/bigbound_20261207)
                        if act_fin(a * g) {
                            base += a * g;
                            let d = a * (l - g);
                            if d > 0.0 {
                                cands.push((d, k));
                                if lift_on {
                                    coef.push((k, a));
                                }
                            }
                        } else {
                            // 今の値での寄与も巨大なら、確かな説明は作れない
                            if !act_fin(a * l) {
                                ANA_UNSURE.with(|c| c.set(true));
                                return None;
                            }
                            base += a * l;
                            chosen.push(k);
                            if lift_on {
                                coef.push((k, a));
                            }
                        }
                    }
                    None => {
                        if !act_fin(a * g) {
                            ANA_UNSURE.with(|c| c.set(true));
                            return None;
                        }
                        base += a * g;
                    }
                }
            }
            if !base.is_finite() {
                return Some(all);
            }
            let tol = (1e-9 * (1.0 + m_req.abs())).min(tol_cap) - err;
            if base < m_req - tol {
                cands.sort_by(|x, y| y.0.total_cmp(&x.0));
                for (d, k) in cands {
                    base += d;
                    chosen.push(k);
                    if base >= m_req - tol {
                        break;
                    }
                }
            }
            if base >= m_req - tol {
                proved.set(true);
                if lift_on && !chosen.is_empty() {
                    chosen = lift(chosen, &coef, base - m_req);
                    if lift_chk {
                        lift_check(&chk_terms, &chosen, m_req, tol);
                    }
                }
                Some(chosen)
            } else {
                Some(all)
            }
            })();
            if cut_side.is_some() && res.as_ref().is_some_and(|r| glob_used.get() || r.iter().any(|&k| cut_change(k))) {
                super::objub::CUT_USED.with(|c| c.set(true));
            }
            if lerow_use() {
                for &k in res.iter().flatten().filter(|&&k| self.stack[k].reason != -1) {
                    self.weak_use.used[usize::from(!self.stack[k].weak)].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                }
            }
            // 足りないときの「関わる変更を全部」は必要量を示さない (伝播したときの組そのもの) ので確かめない
            if let (Some(t), Some(r), true) = (&dbg_terms, &res, proved.get()) {
                self.dbg_check_explain(p, t, m_req, before, skip, r, &glo, &gup);
            }
            res
        };
        // 伝播による変更 `k` の説明
        let explain_change0 = |k: usize| -> Option<Vec<usize>> {
            let c = &self.stack[k];
            // 理由の行 (問題の行、または試作では双対証明 `sum a_j x_j <= rhs`)
            let owned: Option<(Vec<(usize, f64)>, f64)>;
            let (terms, row_up, row_lo): (&[(usize, f64)], f64, f64) = if c.reason >= 0 {
                let r = c.reason as usize;
                (&p.rows[r][..], p.row_up[r], p.row_lo[r])
            } else if c.reason == IMPL_REASON {
                LCG1_EXPL[1].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                return impl_expl(k).map(|e| e.into_iter().collect());
            } else if c.reason == BIMPL_REASON {
                let e = bimpl_expl(k);
                BIMPL_COUNT[if e.is_some() { 2 } else { 3 }].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                return e.map(|e| e.into_iter().collect());
            } else if cyc_reason_id(c.reason).is_some() {
                let (cf, rhs) = self.cyc_reason_row(c.reason)?;
                (&cf[..], *rhs, f64::NEG_INFINITY)
            } else {
                if c.reason == OBJ_REASON {
                    LCG1_EXPL[0].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                } else if rc_reason_id(c.reason).is_some() {
                    LCG1_EXPL[2].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                }
                let Some(f) = proofs.filter(|_| c.reason <= PROOF_REASON_BASE || c.reason == OBJ_REASON) else { return None };
                if c.reason <= CUT_REASON_BASE {
                    CUT_REASON_EXPLAINED.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                }
                owned = f(c.reason);
                let (cf, rhs) = owned.as_ref()?;
                // 右辺が NaN の写しはリテラルの衝突 (行の係数の符号が文字の側: 上限の文字は −1、下限は +1)。試作 `ENOMOTO_MIP_LIT_EXPLAIN=g`
                // (正の NaN) と試作 `ENOMOTO_MIP_LCG2` の表の行 (負の NaN) で同じ説明: ほかの文字を真にした最後の変更で説明する。
                // 外すのは、締めた向きと逆の側の同じ列の文字 (否定を課した文字) だけ。同じ列の文字を全部外すと誤る: 一般の整数列では
                // 1 つの節に同じ列の文字が 2 つ入りうる (x >= 62 と x <= 70 から x >= 62 の否定 x <= 61 を課したとき、x <= 70 を成り立たせた
                // 変更も説明に要る。外すと説明が足りず、成り立たない節を学ぶ。analysis/explainfix_20261202)。既定の `sig` はここを通らない
                if rhs.is_nan() {
                    return Some(
                        cf.iter()
                            .filter(|&&(j, a)| !(j == c.col && (a < 0.0) != c.upper))
                            .filter_map(|&(j, a)| latest_before(j, a < 0.0, k).filter(|&k2| !(j == c.col && k2 == k)))
                            .collect(),
                    );
                }
                (&cf[..], *rhs, f64::NEG_INFINITY)
            };
            let a_c = terms.iter().find(|&&(j, _)| j == c.col).map(|&(_, a)| a)?;
            let v = c.new;
            // 整数列の境界は丸めてある: 上限 v は (rhs - rest)/a < v + 1 - FEASTOL から、下限 v は > v - 1 + FEASTOL から。
            // `ENOMOTO_MIP_CONFLICT_INT_TOL` (2026-11-05 から既定、`=0` で以前の形): 以前の形では、説明が足りるかの判定の許容誤差
            // 1e-9 (1 + |必要量|) が、右辺の大きい行 (|必要量| > 1000) で余裕 |a| FEASTOL を越え、x27 >= x1 (x1 >= 20 は大域的、x1 >= 21 は
            // 局所的) から導いた x27 >= 21 を「x1 >= 20 で足りる」と説明して局所的な変更を落とし、成り立たない衝突を作っていた
            // (traininstance6 で最適解を切った。analysis/wrongans_20261105.md)。既定 (`t`) では整数列の説明の許容誤差を余裕の 1/10
            // (0.1 |a| FEASTOL) 以下に抑える。`h` は余裕を 1/2 にする形 (許容誤差はそのまま。1/2 に届かない伝播の説明が関わる変更全部に
            // なり、neos5・physiciansched6-2 が遅くなった)
            let mode = conflict_int_tol();
            let int = p.is_int[c.col];
            let w = if int && mode == b'h' {
                if c.upper { v + 0.5 } else { v - 0.5 }
            } else if int {
                if c.upper { v + 1.0 - FEASTOL } else { v - 1.0 + FEASTOL }
            } else {
                v
            };
            // 連続列 (WRONGANS blend2 の監査、2026-11-13 から既定、`ENOMOTO_MIP_CONFLICT_CONT_TOL=0` で以前の形): 連続列の境界は伝播で
            // 1e-9 (1 + |v|) だけ緩めて置かれる ([`Self::propose_upper`]) ので、説明が足りるかの判定の許容 1e-9 (1 + |必要量|) は、行のほかの項が
            // 大きいと余裕 |a| 1e-9 (1 + |v|) を大きく越え、寄与の小さい局所的な変更を落として成り立たない衝突を作る (x0 + y1 + y2 <= 1e7 で
            // y2 >= 0.005 を落とし、x0 <= 9.995 を y1 >= 9999990 だけで説明した: domain.rs のテスト)。許容を余裕の 1/10 以下に抑える
            // (足りなければ関わる変更を全部にする安全側)
            let tol_cap = if int && mode == b't' {
                0.1 * a_c.abs() * FEASTOL
            } else if !int && conflict_cont_tol() {
                0.1 * a_c.abs() * 1e-9 * (1.0 + v.abs())
            } else {
                f64::INFINITY
            };
            // 丸めの分は、余裕ではなく足りない側に数える ([`row_round_err`])
            let err = if c.reason >= 0 { self.row_err(c.reason as usize) } else { 0.0 };
            let min_side = (a_c > 0.0) == c.upper;
            // 双対証明は `<=` の片側だけ (逆側の締め付けは証明から出ない)
            if c.reason < 0 && !min_side {
                return None;
            }
            lkind.set(if c.reason >= 0 { 0 } else if c.reason == OBJ_REASON { 1 } else { 2 });
            // 厳密な整数の行の、|係数| 1e6 以上の列 ([`Self::propagate_row`] の `int_bound`): 1 つ外側の値では行が 1 以上破れる、が必要量
            let unit = int && c.reason >= 0 && a_c.abs() * FEASTOL >= 1.0 && self.unit_row(p, c.reason as usize);
            let (w, one, tol_cap) = if unit { (if c.upper { v + 1.0 } else { v - 1.0 }, 1.0, 0.5) } else { (w, 0.0, tol_cap) };
            let r = if min_side {
                explain(&mut terms.iter().copied(), row_up - a_c * w + one, k, c.col, tol_cap, err)
            } else {
                explain(&mut terms.iter().map(|&(j, a)| (j, -a)), -row_lo + a_c * w + one, k, c.col, tol_cap, err)
            };
            lkind.set(0);
            r
        };
        // 手間の上限のほかで説明を作れなかったら、[`ANA_UNSURE`] を立てる
        let explain_change = |k: usize| -> Option<Vec<usize>> {
            let r = explain_change0(k);
            if r.is_none() && !budget_hit.get() {
                ANA_UNSURE.with(|c| c.set(true));
            }
            r
        };
        // 破れた行から始めるときの (右辺からの破れの必要量, 許容の上限)。厳密な整数の行の破れは 1 以上 ([`Self::unit_broken`])
        let start_need = |i: usize, rhs: f64| {
            let t = row_tol(rhs, rhs);
            if t > 0.5 && self.unit_row(p, i) { (1.0, 0.5) } else { (t, start_tol_cap(rhs)) }
        };
        let init: Vec<usize> = match start {
            ConflictStart::Src(ConflictSrc::Row(i, true)) => {
                let u = p.row_up[i];
                let (need, cap) = start_need(i, u);
                match explain(&mut p.rows[i].iter().copied(), u + need, end, usize::MAX, cap, self.row_err(i)) {
                    Some(v) => v,
                    None => return Vec::new(),
                }
            }
            ConflictStart::Src(ConflictSrc::Row(i, false)) => {
                let l = p.row_lo[i];
                let (need, cap) = start_need(i, l);
                match explain(&mut p.rows[i].iter().map(|&(j, a)| (j, -a)), -l + need, end, usize::MAX, cap, self.row_err(i)) {
                    Some(v) => v,
                    None => return Vec::new(),
                }
            }
            ConflictStart::Src(ConflictSrc::Col(j)) => {
                let v: Vec<usize> = latest_before(j, false, end).into_iter().chain(latest_before(j, true, end)).collect();
                if cut_side.is_some_and(|(z, up, _)| z == j && (cut_global(j, up) || v.iter().any(|&k| cut_change(k)))) {
                    super::objub::CUT_USED.with(|c| c.set(true));
                }
                v
            }
            ConflictStart::Src(ConflictSrc::Cyc(i)) => {
                let Some((c, rhs)) = self.cyc_row(i) else { return Vec::new() };
                match explain(&mut c.iter().copied(), rhs + 1e-6 * (1.0 + rhs.abs()), end, usize::MAX, f64::INFINITY, 0.0) {
                    Some(v) => v,
                    None => return Vec::new(),
                }
            }
            // 学んだ節: どの文字も大域的な境界では成り立たないはずなので、成り立たせた最後の変更を集める (大域的に成り立つ文字は説明が要らない)
            ConflictStart::Lits(lits) => {
                let mut v = Vec::with_capacity(lits.len());
                for &(j, upper, val) in lits {
                    let holds_glob = if upper { gup(j) <= val + 1e-9 * (1.0 + val.abs()) } else { glo(j) >= val - 1e-9 * (1.0 + val.abs()) };
                    if holds_glob {
                        continue;
                    }
                    match latest_before(j, upper, end) {
                        Some(k) => v.push(k),
                        None => {
                            ANA_UNSURE.with(|c| c.set(true));
                            return Vec::new();
                        }
                    }
                }
                v
            }
            ConflictStart::Proof(coefs, rhs) => {
                // 証明 `sum coefs x <= rhs` が破れている: 最小活動量 > rhs
                lkind.set(if LIFT_OBJ_START.with(|c| c.get()) { 3 } else { 4 });
                let r = explain(&mut coefs.iter().copied(), rhs + 1e-6 * (1.0 + rhs.abs()), end, usize::MAX, f64::INFINITY, 0.0);
                lkind.set(0);
                match r {
                    Some(v) => v,
                    None => return Vec::new(),
                }
            }
        };
        if let Some(b) = bumps.as_deref_mut() {
            b.extend(init.iter().map(|&k| (self.stack[k].col, self.stack[k].upper)));
        }
        // 診断用 (デバッグ解): 解析の手順の記録 (デバッグ解を切る衝突が出たら出す)
        let trace: std::cell::RefCell<Vec<String>> = std::cell::RefCell::new(Vec::new());
        let desc = |k: usize| {
            let c = &self.stack[k];
            let h = self.dbg_sol.as_ref().map(|x| if c.upper { x[c.col] <= c.new + 1e-6 } else { x[c.col] >= c.new - 1e-6 });
            format!("#{k}:x{}{}{}(r{}{})", c.col, if c.upper { "<=" } else { ">=" }, c.new, c.reason, match h { Some(true) => "", Some(false) => ",X", None => "" })
        };
        if self.dbg_sol.is_some() {
            let kind = match &start {
                ConflictStart::Src(ConflictSrc::Row(i, up)) => format!("row {i} {}", if *up { "up" } else { "lo" }),
                ConflictStart::Src(ConflictSrc::Col(j)) => format!("col {j}"),
                ConflictStart::Src(ConflictSrc::Cyc(i)) => format!("cycle row {i}"),
                ConflictStart::Proof(c, r) => format!("proof len {} rhs {r}", c.len()),
                ConflictStart::Lits(l) => format!("clause len {}", l.len()),
            };
            trace.borrow_mut().push(format!("start {kind} decisions {} end {end}: {}", dec.len(), init.iter().map(|&k| desc(k)).collect::<Vec<_>>().join(" ")));
        }
        if init.is_empty() || init.len() > max_len {
            if init.is_empty() {
                ANA_UNSURE.with(|c| c.set(true));
            }
            return Vec::new();
        }
        // 組の変更を (列, 側, 位置) の順に並べた列 (`to_lits`・`rec_minimize` の覆いの判定が引く)。INCRAUDIT 2026-12-11
        // (analysis/hotspot_20261211/README.md 6 節の 4): 毎回 `BTreeMap` を作る・組を範囲で走査する代わりに、1 度並べて引く (同じ結果)
        let by_key = |set: &std::collections::BTreeSet<usize>| -> Vec<(usize, bool, usize)> {
            let mut v: Vec<(usize, bool, usize)> = set.iter().map(|&k| (self.stack[k].col, self.stack[k].upper, k)).collect();
            v.sort_unstable();
            v
        };
        let to_lits = |set: &std::collections::BTreeSet<usize>| -> Vec<(usize, bool, f64)> {
            // 同じ列・側は最も新しい (きつい) ものだけ (列・側の順。前の `BTreeMap<(列, 側), 位置>` の値の順と同じ)
            let v = by_key(set);
            let mut out = Vec::with_capacity(v.len());
            for (i, &(col, upper, k)) in v.iter().enumerate() {
                if v.get(i + 1).is_none_or(|n| (n.0, n.1) != (col, upper)) {
                    out.push((col, upper, self.stack[k].new));
                }
            }
            out
        };
        // 試作 `LCGX` の `e`: 節の最小化 (自己包摂、MiniSat の局所の最小化の境界の文字の版)。組の変更 k の理由 (`explain_change`) の
        // 変更 e が全部、k より前の組の変更 k' (同じ列・側で e 以後 = e 以上にきつい) で覆われていれば、k は残りから導けるので除く。
        // 覆いは k より前の変更だけで取るので、除いたもの同士の頼り合いは輪にならない (位置が真に減る)。定数なし
        let minimize = |set: &std::collections::BTreeSet<usize>| -> std::collections::BTreeSet<usize> {
            let mut out = set.clone();
            let mut removed = 0u64;
            for &k in set.iter() {
                let Some(ex) = explain_change(k) else { continue };
                let covered = ex.iter().all(|&e| {
                    let ce = &self.stack[e];
                    set.range(e..k).any(|&k2| {
                        let c2 = &self.stack[k2];
                        c2.col == ce.col && c2.upper == ce.upper
                    })
                });
                if covered && !ex.is_empty() {
                    out.remove(&k);
                    removed += 1;
                }
            }
            LCGX_MIN[0].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
            LCGX_MIN[1].fetch_add(set.len() as u64, std::sync::atomic::Ordering::Relaxed);
            LCGX_MIN[2].fetch_add(removed, std::sync::atomic::Ordering::Relaxed);
            out
        };
        // 試作 `LCGCONT=5` ([`Self::rec_min`]): 再帰の自己包摂。位置 `lo` (今の段の始め) より前の組の変更 k を、位置の小さい順に調べる。
        // k の理由の変更 e が全部「覆われる」なら k を除く。e が覆われるのは、組に同じ列・側で位置が e 以上 k 未満の変更があるとき
        // (それは e 以上にきつい)、または e が伝播による変更で、その理由の変更が全部 (同じ k に対して) 覆われるとき。
        // 頼るものは全部 k より前なので、位置についての帰納で除いた文字は残りから導ける (輪にならない)。
        // 覆われると分かった変更は覚える (k が増えると覆いは広がるだけなので、真の結果は使い回せる)。訪れる数は組の長さの 20 倍 + 100 まで
        let rec_minimize = |set: &std::collections::BTreeSet<usize>, lo: usize| -> std::collections::BTreeSet<usize> {
            let mut out = set.clone();
            let mut yes: crate::fixhash::HashSet<usize> = crate::fixhash::HashSet::default();
            // 覆えなかった変更 (12 節で足した)。k が増えると覆えるようになることもあるが、覚えて諦める (除く文字が減るだけで、正しさは変わらない)
            let mut no: crate::fixhash::HashSet<usize> = crate::fixhash::HashSet::default();
            let mut visits = 0usize;
            let vcap = 20 * set.len() + 100;
            let cands: Vec<usize> = set.range(..lo).copied().collect();
            let keyed = by_key(set);
            for &k in &cands {
                if self.stack[k].reason == -1 || !resolvable(k) {
                    continue;
                }
                // 深さ優先 (再帰を避けて明示の山で): (変更, 理由の変更の並び, 次に見る添字)
                let Some(ex0) = explain_change(k) else { continue };
                if ex0.is_empty() {
                    continue;
                }
                // 組に同じ列・側で位置が e 以上 k 未満の変更があるか (`set.range(e..k)` を走査するのと同じ。(列, 側, 位置) の順の列を二分探索)
                let covered_direct = |e: usize| -> bool {
                    let ce = &self.stack[e];
                    let i = keyed.partition_point(|&t| t < (ce.col, ce.upper, e));
                    let r = keyed.get(i).is_some_and(|&(c, u, k2)| c == ce.col && u == ce.upper && k2 < k);
                    // 確かめ (debug のときだけ): 組を範囲で走査した前の形と同じ
                    debug_assert_eq!(r, set.range(e..k).any(|&k2| self.stack[k2].col == ce.col && self.stack[k2].upper == ce.upper));
                    r
                };
                let mut stack: Vec<(usize, Vec<usize>, usize)> = vec![(k, ex0, 0)];
                let mut on_path: crate::fixhash::HashSet<usize> = crate::fixhash::HashSet::default();
                let mut ok = true;
                'dfs: while let Some(top) = stack.last_mut() {
                    if top.2 >= top.1.len() {
                        // この変更の理由は全部覆われた
                        let (e, _, _) = stack.pop().unwrap();
                        on_path.remove(&e);
                        if !stack.is_empty() {
                            yes.insert(e);
                        }
                        continue;
                    }
                    let e = top.1[top.2];
                    top.2 += 1;
                    if yes.contains(&e) || covered_direct(e) {
                        continue;
                    }
                    visits += 1;
                    if visits > vcap || (!self.rec_min_post && no.contains(&e)) || on_path.contains(&e) || self.stack[e].reason == -1 || !resolvable(e) {
                        no.insert(e);
                        ok = false;
                        break 'dfs;
                    }
                    match explain_change(e) {
                        Some(ex) if !ex.is_empty() => {
                            on_path.insert(e);
                            stack.push((e, ex, 0));
                        }
                        _ => {
                            no.insert(e);
                            ok = false;
                            break 'dfs;
                        }
                    }
                }
                if !ok {
                    // 道の上の変更も覆えない (道の先の変更が覆えないので)
                    no.extend(on_path.iter().copied());
                }
                if ok {
                    out.remove(&k);
                    REC_MIN[2].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                }
                if visits > vcap {
                    break;
                }
            }
            super::dyncount_branch::rec_main(super::dyncount_branch::K::RecMin, visits > vcap / 2, visits > vcap);
            REC_MIN[0].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
            REC_MIN[1].fetch_add(set.len() as u64, std::sync::atomic::Ordering::Relaxed);
            out
        };
        let cap = crate::noconst::or(crate::noconst::Nc::CSet, usize::MAX / 4, 4 * max_len + 100);
        let mut set: std::collections::BTreeSet<usize> = init.into_iter().collect();
        let mut out: Vec<Vec<(usize, bool, f64)>> = Vec::new();
        // 診断 `ENOMOTO_MIP_CONFDEEP_DIAG`: 遡った変更の数 (行, 双対証明, 写しの表) と、返す衝突ごとの形
        let deep = super::conflict_pool::confdeep_diag();
        let mut nres = [0u32; 3];
        let rkind = |k: usize| -> usize {
            let r = self.stack[k].reason;
            if r >= 0 { 0 } else if r > CUT_REASON_BASE { 1 } else { 2 }
        };
        // final conflict の解析 (`final_mode`): 最も新しい置き換えられる変更から順に理由で置き換え、残った組 (決定と、置き換えられない変更) を返す
        if self.final_mode {
            loop {
                if set.len() > cap {
                    return Vec::new();
                }
                let Some(&k) = set.iter().rev().find(|&&k| resolvable(k)) else { break };
                let Some(ex) = explain_change(k) else { return Vec::new() };
                set.remove(&k);
                set.extend(ex);
            }
            return vec![to_lits(&set)];
        }
        let mut meta: Vec<super::conflict_pool::DeepMeta> = Vec::new();
        let mut lev = dec.len();
        let mut done = 0usize;
        // 診断 `ENOMOTO_MIP_CONFDEEP_DIAG`: 段ごとの手間と、必要な段の上限 (それより前で新しい衝突が出なかった最後の段 + 1)
        let mut need = 1u32;
        let mut levw: Vec<[u64; 4]> = Vec::new();
        let mut lev_mark = if deep { Some((budget.get(), std::time::Instant::now())) } else { None };
        let ld = conflict_lev_diag();
        let mut stop_k = 6usize;
        // 数え: 解析の途中の組の大きさの最大
        let mut dcb_set = 0usize;
        'outer: while lev >= 1 {
            let lo = dec[lev - 1];
            let hi = if lev < dec.len() { dec[lev] } else { end };
            // この段の変更が 1 つになるまで、最も新しい伝播による変更を理由で置き換える
            let mut resolved = 0usize;
            let mut cnt = set.range(lo..hi).count();
            // `int_uip`: 最初の段では、残った 1 つが連続列の変更なら続けて置き換える
            let more = |set: &std::collections::BTreeSet<usize>, cnt: usize| -> bool {
                cnt > 1 || (self.int_uip && done == 0 && cnt == 1 && set.range(lo..hi).next().is_some_and(|&k| !p.is_int[self.stack[k].col]))
            };
            while more(&set, cnt) {
                dcb_set = dcb_set.max(set.len());
                if set.len() > cap {
                    stop_k = 2;
                    break 'outer;
                }
                let Some(&k) = set.range(lo..hi).rev().find(|&&k| resolvable(k)) else { break };
                let Some(ex) = explain_change(k) else {
                    stop_k = 3;
                    break 'outer;
                };
                if self.dbg_sol.is_some() {
                    trace.borrow_mut().push(format!("lev {lev} resolve {} <- {}", desc(k), ex.iter().map(|&e| desc(e)).collect::<Vec<_>>().join(" ")));
                }
                set.remove(&k);
                cnt -= 1;
                if deep {
                    nres[rkind(k)] += 1;
                }
                for e in ex {
                    let new = set.insert(e);
                    if new {
                        if let Some(b) = bumps.as_deref_mut() {
                            b.push((self.stack[e].col, self.stack[e].upper));
                        }
                    }
                    if new && e >= lo && e < hi {
                        cnt += 1;
                    }
                }
                resolved += 1;
            }
            let inlev: Vec<usize> = set.range(lo..hi).copied().collect();
            if inlev.is_empty() {
                lev -= 1;
                continue;
            }
            if conflict_lev_diag() {
                // 診断 `ENOMOTO_MIP_CONFLICT_LEV_DIAG`: 深さごとに 1-UIP まで解けたか、解けずに残った変更の理由
                use std::sync::atomic::Ordering::Relaxed;
                CONFLICT_LEV[0].fetch_add(1, Relaxed);
                if inlev.len() <= 1 {
                    CONFLICT_LEV[1].fetch_add(1, Relaxed);
                } else {
                    CONFLICT_LEV[2].fetch_add(1, Relaxed);
                    let mut nonrow = false;
                    for &k in &inlev {
                        let r = self.stack[k].reason;
                        if r < 0 {
                            CONFLICT_LEV[4 + ((-r) as usize).min(11) - 1].fetch_add(1, Relaxed);
                            nonrow |= r < -1;
                        }
                    }
                    if nonrow {
                        CONFLICT_LEV[3].fetch_add(1, Relaxed);
                    }
                }
            }
            done += 1;
            let before = out.len();
            // HiGHS と同じく、この段で置き換えが起きたときだけ衝突にする (最初の段で置き換えがなければ今の組を 1 つ作って
            // 止める: 矛盾は最後の分枝そのものから来ている)
            if resolved == 0 && done == 1 {
                let lits = to_lits(&set);
                if !lits.is_empty() && lits.len() <= max_len {
                    out.push(lits);
                    if deep {
                        meta.push([done as u32, 0, nres[0], nres[1], nres[2], need]);
                    }
                }
                stop_k = 1;
                break;
            }
            let lits = if self.minimize {
                to_lits(&minimize(&set))
            } else if self.rec_min {
                let raw = to_lits(&set);
                if !self.rec_min_post && (raw.len() > max_len || done > 1) {
                    // 縮約の前に上限を越える節は縮めない (形 4 と同じに捨てる)。縮めるのは最初の段 (1-UIP) の節だけ
                    // (1 回の衝突で段ごとに縮めると手間が段の数だけ増える。12 節)
                    raw
                } else {
                    // 縮約の手間は解析の予算から借りて、終わったら戻す (縮約で予算を使い切っても、続く段の解析は止めない)
                    let saved = budget.get();
                    let m = rec_minimize(&set, lo);
                    budget.set(saved);
                    to_lits(&m)
                }
            } else {
                to_lits(&set)
            };
            if resolved > 0 && !lits.is_empty() && lits.len() <= max_len {
                out.push(lits);
                if deep {
                    meta.push([done as u32, 1, nres[0], nres[1], nres[2], need]);
                }
            } else if ld && resolved > 0 && lits.len() > max_len {
                CONFLICT_STOP[7].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
            }
            // 再収束: UIP u (伝播による変更) を同じ段の理由で置き換えた組 R は u を導く。R かつ (u の否定) は矛盾
            if reconv && inlev.len() == 1 && resolvable(inlev[0]) {
                let u = inlev[0];
                let mut r: std::collections::BTreeSet<usize> = std::iter::once(u).collect();
                let mut ok = true;
                loop {
                    dcb_set = dcb_set.max(r.len());
                    if r.len() > cap {
                        ok = false;
                        break;
                    }
                    let Some(&k) = r.range(lo..hi).rev().find(|&&k| resolvable(k)) else { break };
                    let Some(ex) = explain_change(k) else {
                        ok = false;
                        break;
                    };
                    r.remove(&k);
                    r.extend(ex);
                    if deep {
                        nres[rkind(k)] += 1;
                    }
                }
                if ok && !r.contains(&u) && !r.is_empty() {
                    let mut lits = to_lits(&r);
                    let c = &self.stack[u];
                    let neg = if p.is_int[c.col] {
                        if c.upper { c.new + 1.0 } else { c.new - 1.0 }
                    } else if c.upper {
                        c.new + FEASTOL * (1.0 + c.new.abs())
                    } else {
                        c.new - FEASTOL * (1.0 + c.new.abs())
                    };
                    lits.retain(|&(j, up, _)| !(j == c.col && up != c.upper));
                    lits.push((c.col, !c.upper, neg));
                    if self.dbg_sol.is_some() {
                        trace.borrow_mut().push(format!("lev {lev} reconv UIP {} from {}", desc(u), r.iter().map(|&e| desc(e)).collect::<Vec<_>>().join(" ")));
                    }
                    if lits.len() <= max_len {
                        out.push(lits);
                        if deep {
                            meta.push([done as u32, 2, nres[0], nres[1], nres[2], need]);
                        }
                    }
                }
            }
            let new_here = out.len() - before;
            if let Some((b0, t0)) = lev_mark {
                levw.push([done as u64, u64::from(need), b0.saturating_sub(budget.get()) as u64, t0.elapsed().as_nanos() as u64]);
                lev_mark = Some((budget.get(), std::time::Instant::now()));
                if new_here == 0 {
                    need = done as u32 + 1;
                }
            }
            // HiGHS と同じ打ち切り: 最初の段で衝突が出なければ止める。5 段以上調べて新しい衝突がなければ止める
            // (段の数は試作 `ENOMOTO_T_MIP_CONFLICT_LEVELS`、既定 5。p2inf_20261119 の bnatt400 の切り分け用)
            if out.is_empty() || (done >= conflict_levels() && new_here == 0) {
                stop_k = if out.is_empty() { 4 } else { 5 };
                if !out.is_empty() {
                    super::dyncount::inc_main(super::dyncount::CONF_LEVELS_STOP);
                }
                break;
            }
            lev -= 1;
        }
        super::dyncount_branch::rec_main(super::dyncount_branch::K::ConfSet, dcb_set > cap / 2, dcb_set > cap);
        // 診断 `ENOMOTO_MIP_LIFTEXPL_DIAG`: 返した衝突の長さと LBD (文字が成り立った段の種類の数。成り立っていない文字 (UIP の否定) は 1 段と数える)
        if super::cycrule::mode() == 2 {
            super::cycrule::compare(self.conf_src, out.first().map_or(0, |c| c.len()));
        }
        if liftexpl_diag() {
            use std::sync::atomic::Ordering::Relaxed;
            LIFT_NCONF[src][0].fetch_add(1, Relaxed);
            // LCG の探索役は最初の衝突 (最後の段の 1-UIP) だけを使うので、その 1 本だけを数える
            let used = if src == 1 { out.len().min(1) } else { out.len() };
            LIFT_NCONF[src][1].fetch_add(used as u64, Relaxed);
            for c in &out[..used] {
                let mut levs: Vec<usize> = Vec::with_capacity(c.len());
                let mut unsat = false;
                for &(j, up, v) in c {
                    // 文字を成り立たせた最初の変更 (同じ列・側の記録を新しい方から遡り、値が文字を満たす間)
                    let mut k = if up { last_up[j] } else { last_lo[j] };
                    let mut first: Option<usize> = None;
                    while k != NONE {
                        let x = self.stack[k].new;
                        if if up { x <= v + 1e-9 * (1.0 + v.abs()) } else { x >= v - 1e-9 * (1.0 + v.abs()) } {
                            first = Some(k);
                            k = prev[k];
                        } else {
                            break;
                        }
                    }
                    match first {
                        Some(k) => levs.push(dec.partition_point(|&d| d <= k)),
                        None => unsat = true,
                    }
                }
                levs.sort_unstable();
                levs.dedup();
                let lbd = levs.len() + usize::from(unsat);
                LIFT_LEN_HIST[src][lift_bucket(c.len())].fetch_add(1, Relaxed);
                LIFT_LBD_HIST[src][lift_bucket(lbd.max(1))].fetch_add(1, Relaxed);
            }
        }
        if ld {
            use std::sync::atomic::Ordering::Relaxed;
            CONFLICT_STOP[0].fetch_add(1, Relaxed);
            CONFLICT_STOP[stop_k].fetch_add(1, Relaxed);
            CONFLICT_STOP[8].fetch_add(out.len() as u64, Relaxed);
            CONFLICT_STOP[9].fetch_add(done as u64, Relaxed);
        }
        if deep {
            // 途中で止めた段 (組が大きすぎる・説明できない・最初の段の組そのもの) の手間
            if let Some((b0, t0)) = lev_mark.filter(|x| x.0 > budget.get() || stop_k <= 3) {
                levw.push([done as u64 + u64::from(stop_k == 2 || stop_k == 3), u64::from(need), b0.saturating_sub(budget.get()) as u64, t0.elapsed().as_nanos() as u64]);
            }
            CONF_META.with(|m| *m.borrow_mut() = meta);
            CONF_LEVW.with(|m| *m.borrow_mut() = levw);
        }
        if let Some(x) = &self.dbg_sol {
            for (n, c) in out.iter().enumerate() {
                if c.iter().all(|&(j, up, v)| if up { x[j] <= v + 1e-6 } else { x[j] >= v - 1e-6 }) {
                    let gap = dbg_lits_gap(x, c.iter().copied());
                    if gap > 1e-9 {
                        eprintln!("MIP_DBGTOL: analyze_multi conflict {n} of {} misses the debug solution only by {gap:.3e} (within the tolerance): {:?}", out.len(), c);
                        continue;
                    }
                    eprintln!("MIP_DEBUG_SOL: analyze_multi conflict {n} of {} cuts off the debug solution: {:?}", out.len(), c);
                    for t in trace.borrow().iter().take(40) {
                        eprintln!("MIP_DEBUG_SOL:   trace {t}");
                    }
                }
            }
        }
        out
    }

    /// 衝突解析の本体。`start` は矛盾の出どころ (`Err`) か、破れている証明の係数 (`Ok`)。
    fn resolve_conflict(&self, p: &MipProblem, start: Result<&[(usize, f64)], ConflictSrc>, max_len: usize, decisions: bool) -> Option<Vec<(usize, bool, f64)>> {
        let Some(last_dec) = self.stack.iter().rposition(|c| c.reason < 0) else {
            CONFLICT_FAIL[0].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
            return None;
        };
        // (列, 側) ごとの記録の位置 (昇順)
        // 鍵は 2 列 + 上限か。引くだけで回さないので軽いハッシュ (analysis/waste2_20261226 の 10 節)
        let mut hist: crate::fixhash::U64Map<Vec<usize>> = crate::fixhash::U64Map::default();
        for (k, c) in self.stack.iter().enumerate() {
            hist.entry(2 * c.col as u64 + u64::from(c.upper)).or_default().push(k);
        }
        // 位置 `before` より前で (列, 側) を最後に変えた記録
        let latest_before = |j: usize, upper: bool, before: usize| -> Option<usize> {
            let v = hist.get(&(2 * j as u64 + u64::from(upper)))?;
            let idx = v.partition_point(|&k| k < before);
            if idx == 0 { None } else { Some(v[idx - 1]) }
        };
        // 行 `i` の最小活動量 (`min_side`) または最大活動量に効く、位置 `before` より前の記録 (列 `skip` を除く)
        let explain_row = |i: usize, min_side: bool, before: usize, skip: usize, out: &mut Vec<usize>| {
            for &(j, a) in &p.rows[i] {
                if j == skip {
                    continue;
                }
                // 最小活動量: a > 0 なら下限、a < 0 なら上限。最大活動量はその逆
                let upper = if min_side { a < 0.0 } else { a > 0.0 };
                if let Some(k) = latest_before(j, upper, before) {
                    out.push(k);
                }
            }
        };
        let mut set: std::collections::BTreeSet<usize> = std::collections::BTreeSet::new();
        let mut tmp: Vec<usize> = Vec::new();
        let end = self.stack.len();
        match start {
            Err(ConflictSrc::Row(i, min_side)) => explain_row(i, min_side, end, usize::MAX, &mut tmp),
            Err(ConflictSrc::Col(j)) => {
                tmp.extend(latest_before(j, false, end));
                tmp.extend(latest_before(j, true, end));
            }
            Err(ConflictSrc::Cyc(i)) => {
                for &(j, a) in &self.cyc_row(i)?.0 {
                    tmp.extend(latest_before(j, a < 0.0, end));
                }
            }
            Ok(coefs) => {
                for &(j, a) in coefs {
                    tmp.extend(latest_before(j, a < 0.0, end));
                }
            }
        }
        set.extend(tmp.drain(..));
        for _ in 0..10_000 {
            if set.len() > crate::noconst::or(crate::noconst::Nc::CSet, usize::MAX, 4 * max_len + 100) {
                CONFLICT_FAIL[1].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                return None;
            }
            let k = if decisions {
                // 全てのレベルで、伝播による変更のうち最も新しいもの
                match set.iter().rev().find(|&&k| self.stack[k].reason >= 0) {
                    Some(&k) => k,
                    None => break,
                }
            } else {
                let cur: Vec<usize> = set.range(last_dec..).copied().collect();
                if cur.len() <= 1 {
                    break;
                }
                *cur.last().unwrap()
            };
            let c = &self.stack[k];
            if c.reason < 0 {
                break; // 置き換えられない (決定に相当する) 変更
            }
            let r = c.reason as usize;
            let Some(a) = p.rows[r].iter().find(|&&(j, _)| j == c.col).map(|&(_, a)| a) else {
                CONFLICT_FAIL[2].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                return None;
            };
            // 上限を締めたのは a > 0 なら行の上限 (最小活動量) から、a < 0 なら下限 (最大活動量) から
            let min_side = (a > 0.0) == c.upper;
            set.remove(&k);
            explain_row(r, min_side, k, c.col, &mut tmp);
            set.extend(tmp.drain(..));
        }
        if set.is_empty() || set.len() > max_len {
            CONFLICT_FAIL[if set.is_empty() { 3 } else { 4 }].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
            if set.len() > max_len {
                CONFLICT_FAIL[5].fetch_add(set.len() as u64, std::sync::atomic::Ordering::Relaxed);
            }
            return None;
        }
        Some(set.iter().map(|&k| (self.stack[k].col, self.stack[k].upper, self.stack[k].new)).collect())
    }

    /// 診断 `ENOMOTO_MIP_LPCONF` ([`super::lpconf`]): 直前の伝播の矛盾 (`at` が `None`)、または今の境界 `(列, 上限か)` を、理由のない変更 (仮定) だけに戻す。
    /// 戻り値は (仮定の境界の組, たどるのに使った行)。引けない理由があれば `None`
    pub(super) fn explain_decisions(&self, p: &MipProblem, at: Option<(usize, bool)>) -> Option<(Vec<(usize, bool, f64)>, Vec<usize>)> {
        let mut hist: crate::fixhash::U64Map<Vec<usize>> = crate::fixhash::U64Map::default();
        for (k, c) in self.stack.iter().enumerate() {
            hist.entry(2 * c.col as u64 + u64::from(c.upper)).or_default().push(k);
        }
        let before = |j: usize, upper: bool, b: usize| -> Option<usize> {
            let v = hist.get(&(2 * j as u64 + u64::from(upper)))?;
            let i = v.partition_point(|&k| k < b);
            (i > 0).then(|| v[i - 1])
        };
        let row = |i: usize, min_side: bool, b: usize, skip: usize, set: &mut std::collections::BTreeSet<usize>| {
            for &(j, a) in &p.rows[i] {
                if j != skip {
                    set.extend(before(j, if min_side { a < 0.0 } else { a > 0.0 }, b));
                }
            }
        };
        let end = self.stack.len();
        let mut set = std::collections::BTreeSet::new();
        let mut rows: Vec<usize> = Vec::new();
        match (at, self.conflict) {
            (Some((j, upper)), _) => set.extend(before(j, upper, end)),
            (None, Some(ConflictSrc::Row(i, min_side))) => {
                rows.push(i);
                row(i, min_side, end, usize::MAX, &mut set);
            }
            (None, Some(ConflictSrc::Col(j))) => {
                set.extend(before(j, false, end));
                set.extend(before(j, true, end));
            }
            (None, None | Some(ConflictSrc::Cyc(_))) => return None,
        }
        let mut leaf = Vec::new();
        while let Some(k) = set.pop_last() {
            let c = &self.stack[k];
            if c.reason < 0 {
                leaf.push((c.col, c.upper, c.new));
                continue;
            }
            let r = c.reason as usize;
            let a = p.rows[r].iter().find(|t| t.0 == c.col)?.1;
            rows.push(r);
            row(r, (a > 0.0) == c.upper, k, c.col, &mut set);
        }
        rows.sort_unstable();
        rows.dedup();
        Some((leaf, rows))
    }

    /// [`Self::explain_decisions`] の速い形 ([`super::lpconf`] の試作用)。`ex` に記録の索引を持ち越す。仮定 1 つの重さを `w` で測り、
    /// 合計が `lim` 以上になったら途中でやめて `None` を返す (`true` なら重さで打ち切り)
    pub(super) fn explain_light(&self, p: &MipProblem, at: Option<(usize, bool)>, ex: &mut Expl, w: impl Fn(usize, bool) -> f64, lim: f64) -> Result<Vec<(usize, bool)>, bool> {
        ex.sync(self);
        let end = self.stack.len();
        let mut work = 0usize;
        ex.gen += 1;
        ex.heap.clear();
        match (at, self.conflict) {
            (Some((j, upper)), _) => ex.want(j, upper, end),
            (None, Some(ConflictSrc::Row(i, min_side))) => {
                work += p.rows[i].len();
                for &(j, a) in &p.rows[i] {
                    ex.want(j, if min_side { a < 0.0 } else { a > 0.0 }, end);
                }
            }
            (None, Some(ConflictSrc::Col(j))) => {
                ex.want(j, false, end);
                ex.want(j, true, end);
            }
            (None, None | Some(ConflictSrc::Cyc(_))) => return Err(false),
        }
        let mut leaf = Vec::new();
        let mut sum = 0.0;
        let mut res = Ok(());
        while let Some(k) = ex.heap.pop() {
            let k = k as usize;
            let c = &self.stack[k];
            work += 8;
            if c.reason < 0 {
                sum += w(c.col, c.upper);
                if sum >= lim {
                    res = Err(true);
                    break;
                }
                leaf.push((c.col, c.upper));
                continue;
            }
            let r = c.reason as usize;
            work += p.rows[r].len();
            let Some(a) = p.rows[r].iter().find(|t| t.0 == c.col).map(|t| t.1) else {
                res = Err(false);
                break;
            };
            let min_side = (a > 0.0) == c.upper;
            for &(j, a) in &p.rows[r] {
                if j != c.col {
                    ex.want(j, if min_side { a < 0.0 } else { a > 0.0 }, k);
                }
            }
        }
        crate::ticks::add(crate::ticks::PROP, work as u64);
        res.map(|()| leaf)
    }

    /// 記録の位置 `k` の時点の境界 (`k` 以後の変更を戻した下限・上限。core の段 0 の [`super::lcg::Engine::rebuild`])
    pub fn bounds_at(&self, k: usize) -> (Vec<f64>, Vec<f64>) {
        let (mut lo, mut up) = (self.lo.clone(), self.up.clone());
        for c in self.stack[k.min(self.stack.len())..].iter().rev() {
            if c.upper {
                up[c.col] = c.old;
            } else {
                lo[c.col] = c.old;
            }
        }
        (lo, up)
    }

    /// 試作 `ENOMOTO_MIP_CUTCONF` ([`super::cutconf`]) 用: 変更の記録 `k` の (列, 上限か, 変更後の値, 理由)。
    pub(crate) fn trail_entry(&self, k: usize) -> (usize, bool, f64, i32) {
        let c = &self.stack[k];
        (c.col, c.upper, c.new, c.reason)
    }

    /// 列 `j` が固定されているか。
    pub fn is_fixed(&self, j: usize) -> bool {
        self.lo[j] == self.up[j]
    }
}

/// [`Domain::explain_light`] の索引: 境界ごとの最後の変更と、変更ごとの同じ境界の 1 つ前の変更 (記録の位置 + 1、0 はなし)
#[derive(Default)]
pub(super) struct Expl {
    last: Vec<u32>,
    prev: Vec<u32>,
    key: Vec<u32>,
    mark: Vec<u32>,
    gen: u32,
    heap: std::collections::BinaryHeap<u32>,
}

impl Expl {
    /// 記録が `pos` まで戻される前に呼ぶ
    pub(super) fn cut(&mut self, pos: usize) {
        while self.key.len() > pos {
            let k = self.key.pop().unwrap() as usize;
            self.last[k] = self.prev.pop().unwrap();
        }
    }

    fn sync(&mut self, d: &Domain) {
        if self.last.len() < 2 * d.lo.len() {
            self.last.resize(2 * d.lo.len(), 0);
        }
        for k in self.key.len()..d.stack.len() {
            let c = &d.stack[k];
            let q = 2 * c.col + usize::from(c.upper);
            self.key.push(q as u32);
            self.prev.push(self.last[q]);
            self.last[q] = k as u32 + 1;
        }
        if self.mark.len() < d.stack.len() {
            self.mark.resize(d.stack.len(), 0);
        }
    }

    /// 境界 (列 `j`, 上限か) の、記録の位置 `b` より前の最後の変更を、まだなら待ちに入れる
    fn want(&mut self, j: usize, upper: bool, b: usize) {
        let mut k = self.last[2 * j + usize::from(upper)] as usize;
        while k > b {
            k = self.prev[k - 1] as usize;
        }
        if k > 0 && self.mark[k - 1] != self.gen {
            self.mark[k - 1] = self.gen;
            self.heap.push(k as u32 - 1);
        }
    }
}

/// 診断用: 衝突解析が失敗した理由の回数 [決定なし, 途中で長すぎ, 理由の行に列がない, 空, 最後に長すぎ, その長さの和]
pub static CONFLICT_FAIL: [std::sync::atomic::AtomicU64; 6] = [const { std::sync::atomic::AtomicU64::new(0) }; 6];
/// 診断 `ENOMOTO_MIP_CONFLICT_LEV_DIAG` の数: [調べた深さ, 1-UIP まで解けた深さ, 解けずに 2 つ以上残った深さ, そのうち行でない理由
/// (決定以外) の変更が残った深さ, 残った変更の理由ごとの数 (-1 決定, -2 外から, -3 局所の被約費用, -4 強分岐, -5 orbitope,
/// -6 双対証明, -7 リテラルの衝突, -8 目的関数の伝播, -9 含意, -10, -11 以下)]
pub static CONFLICT_LEV: [std::sync::atomic::AtomicU64; 15] = [const { std::sync::atomic::AtomicU64::new(0) }; 15];
/// 同じ診断の、解析 1 回ごとの止まり方: [解析, 最初の深さで解けず (衝突 1 本で終わり), 衝突の組が大きすぎる (cap), 行で説明できない,
/// 衝突が 0 本で止まる, 5 段の規則で止まる, 決定の深さを全部遡った, 衝突の長さの上限で捨てた衝突, 作った衝突, 遡った深さの合計]
pub static CONFLICT_STOP: [std::sync::atomic::AtomicU64; 10] = [const { std::sync::atomic::AtomicU64::new(0) }; 10];
pub fn conflict_lev_diag() -> bool {
    static F: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *F.get_or_init(|| std::env::var_os("ENOMOTO_MIP_CONFLICT_LEV_DIAG").is_some())
}

#[inline]
fn bound_tol(v: f64) -> f64 {
    FEASTOL * (1.0 + v.abs()).min(1e3)
}

/// `ENOMOTO_MIP_CONFLICT_CONT_TOL` (2026-11-13 から既定、`=0` で以前の形): 衝突解析で連続列の境界の変更を説明するとき、足りるかの判定の
/// 許容を伝播の緩めの 1/10 以下に抑える ([`Domain::analyze_multi_bumps`]、analysis/wrongans_blend2_20261113.md)
fn conflict_cont_tol() -> bool {
    env_def!("ENOMOTO_MIP_CONFLICT_CONT_TOL", "1").is_some()
}

#[inline]
/// `ENOMOTO_MIP_CONFLICT_INT_TOL` (2026-11-05 から既定 `t`、`=0` で以前の形): HiGHS 式の衝突解析で整数列の境界の変更を説明するとき、
/// 足りるかの判定の許容誤差を丸めの余裕の 1/10 以下に抑える (`t`)、または余裕を 1/2 にする (`h`) ([`Domain::analyze_multi_bumps`])。
/// 返すのは `t`・`h`・0 (以前の形)
fn conflict_int_tol() -> u8 {
    match env_def!("ENOMOTO_MIP_CONFLICT_INT_TOL", "t") {
        None => 0,
        Some(v) if v.starts_with('h') => b'h',
        Some(_) => b't',
    }
}

/// 行ごとの活動量の丸めの大きさの上界 `eps (|右辺| + Σ |a_j| max(|l_j|, |u_j|))` (無限の境界の項は除く。項を足し引きする回数の分は
/// 誤差補償で消えるので掛けない)。どの行でも、これを一番小さい係数で割った値 (境界の候補の誤差) が整数の丸めの余裕 [`FEASTOL`] を
/// 越えなければ `None` (ふつうの問題)。1 桁の係数と 1e7 の係数・1e5 の変数が同じ行にあると候補が 1e-4 ずれ、整数列の境界を 1 つ誤って
/// 締め、実行可能な問題を実行不能としていた (scripts/lp_fuzz_wide.py の MIP の種 295、analysis/widecoef_20261224)
pub(crate) fn row_round_err(p: &MipProblem) -> Option<std::sync::Arc<Vec<f64>>> {
    let mut wide = false;
    let v: Vec<f64> = (0..p.m)
        .map(|i| {
            let side = |b: f64| if b.is_finite() { b.abs() } else { 0.0 };
            let (mut s, mut small) = (side(p.row_lo[i]).max(side(p.row_up[i])), f64::INFINITY);
            for &(j, a) in &p.rows[i] {
                let t = a.abs() * side(p.col_lo[j]).max(side(p.col_up[j]));
                if act_fin(t) {
                    s += t;
                }
                if a != 0.0 {
                    small = small.min(a.abs());
                }
            }
            let e = f64::EPSILON * s;
            wide |= e > FEASTOL * small;
            e
        })
        .collect();
    wide.then(|| std::sync::Arc::new(v))
}

/// 行ごとに大きい方。慎重な確かめの間に [`row_round_err`] だけを使うと、前処理で桁落ちした行の誤差 ([`tagged_row_err`]、今の行の大きさからは
/// 見えない) が抜け、かえって誤る (scripts/lp_fuzz_wide.py の MIP の種 650。並行する別の問題の解き直しの間に起きた)
fn max_row_err(a: Option<std::sync::Arc<Vec<f64>>>, b: Option<std::sync::Arc<Vec<f64>>>) -> Option<std::sync::Arc<Vec<f64>>> {
    match (a, b) {
        (Some(a), Some(b)) => Some(std::sync::Arc::new(a.iter().zip(b.iter()).map(|(x, y)| x.max(*y)).collect())),
        (a, b) => a.or(b),
    }
}

/// `ENOMOTO_T_MIP_INT_ROWERR` (2026-12-24 から既定、`=0` で切。種 3545): 活動量の丸めだけで、整数列の境界の候補が整数の丸めの余裕 [`FEASTOL`] を越えてずれうる行に、その丸めの
/// 上界を付ける (`tagged` があれば行ごとに大きい方)。ほかの行は 0 で、1 本もなければ `tagged` のまま (ふつうの問題は変わらない)。
/// `=3` で連続列の境界の候補も見る (2026-12-26 から既定、`=1` で整数列だけ。smallcoef の種 2734 の誤答が直る代わりに、丸めだけで答えが変わる
/// 442・2294・1759 が結論なしになる。analysis/widecoef_20261224 の 34 節)。
/// ビット 4 (2026-12-27 から既定の 7 に入る) は、連続列の判定を整数の丸めの余裕でなく、連続列の候補に実際に置く緩め 1e-9 ([`Domain::propose_upper`]) に
/// 合わせる: 3.4e8 級の行の丸めで連続列の上限が 7e-9 だけ切り込み、係数 3.8e-7 の整数列がある行がそれを 1e7 倍に増やして、解のある問題を
/// 実行不能としていた (lp_fuzz_wide の種 9003893 の 4T、44 節)
/// ビット 8 (既定の 15 に入る) は、固定済みの連続列の係数も数える: 伝播は固定済みの列の境界の候補も作るので、係数 2.7e-8 の固定列で丸め 1e-10 が
/// 3.7e-3 の食い違いになり、解のある枝を実行不能としていた (fuzz_smallcoef の種 9316793、68 節)
fn int_row_err(p: &MipProblem, tagged: Option<std::sync::Arc<Vec<f64>>>) -> Option<std::sync::Arc<Vec<f64>>> {
    let mode = tunable!("ENOMOTO_T_MIP_INT_ROWERR", 15usize, usize);
    if mode == 0 {
        return tagged;
    }
    // 連続列の係数に掛ける、候補の余裕の [`FEASTOL`] に対する比
    let cont = match mode & 6 {
        0 => None,
        2 => Some(1.0),
        _ => Some(1e-9 / FEASTOL),
    };
    let fin = |b: f64| if b.is_finite() { b.abs() } else { 0.0 };
    let mut out: Vec<f64> = Vec::new();
    for i in 0..p.m {
        let (mut s, mut small) = (fin(p.row_lo[i]).max(fin(p.row_up[i])), f64::INFINITY);
        for &(j, a) in &p.rows[i] {
            let t = a.abs() * fin(p.col_lo[j]).max(fin(p.col_up[j]));
            if act_fin(t) {
                s += t;
            }
            if a != 0.0 && (p.col_lo[j] < p.col_up[j] || mode & 8 != 0 && !p.is_int[j]) {
                if let Some(r) = if p.is_int[j] { Some(1.0) } else { cont } {
                    small = small.min(r * a.abs());
                }
            }
        }
        let e = f64::EPSILON * s;
        if e > FEASTOL * small {
            if out.is_empty() {
                out = tagged.as_ref().map_or_else(|| vec![0.0; p.m], |t| t.to_vec());
            }
            out[i] = out[i].max(e);
            crate::presolve::rowerr::count(6);
        }
    }
    if out.is_empty() { tagged } else { Some(std::sync::Arc::new(out)) }
}

/// `ENOMOTO_T_ROWERR` (既定): 前処理の代入で桁落ちした行の誤差 ([`crate::presolve::rowerr`])。1 本もなければ `None`
fn tagged_row_err(p: &MipProblem) -> Option<std::sync::Arc<Vec<f64>>> {
    use crate::presolve::rowerr;
    if !rowerr::any() {
        return None;
    }
    let v: Vec<f64> = p.rows.iter().map(|r| rowerr::get(r.iter().copied())).collect();
    let k = v.iter().filter(|e| **e > 0.0).count();
    rowerr::STAT[5].fetch_add(k as u64, std::sync::atomic::Ordering::Relaxed);
    (k > 0).then(|| std::sync::Arc::new(v))
}

thread_local! {
    /// このスレッドが働いている求解が、慎重な解き直しの中か ([`Careful`])。`None` は求解の外、または印を引き継がずに立てたスレッド ([`own`] の付け忘れ)
    static CAREFUL: std::cell::Cell<Option<bool>> = const { std::cell::Cell::new(None) };
}

/// 慎重な解き直しの印 (作ってから落とすまで)。証明できない「実行不能」を前処理なしで解き直す間 ([`super::solve_mip_inner`] の INFCHK) だけ、
/// 行の伝播の丸め ([`row_round_err`]) と葉の LP の証明の余裕 (`leaf_farkas_marginal`) を確かめる。ふだんから効かせると、係数の範囲の広い
/// 普通の問題 (P58 の ran14x18-disj-8、係数 3e-9〜264) の道筋が変わるため。
///
/// 印は求解の持ち物: 求解を始めたスレッドに置き、手伝いのスレッドには立てる時に [`own`] で写す。はじめはプロセスで 1 つの数だったので、同じ
/// プロセスで並行する別の求解の解き直しで途中から値が変わり、答えが左右された (scripts/lp_fuzz_wide.py の MIP の種 650・804)
pub(crate) struct Careful(Option<bool>);

impl Careful {
    /// 慎重な解き直しに入る
    pub(crate) fn new() -> Self {
        Self::set(Some(true))
    }
    /// 求解の入口 ([`super::solve_mip`])。入れ子なら外側の印を引き継ぐ
    pub(crate) fn enter_solve() -> Self {
        Self::set(Some(CAREFUL.with(|c| c.get()).unwrap_or(false)))
    }
    fn set(v: Option<bool>) -> Self {
        Careful(CAREFUL.with(|c| c.replace(v)))
    }
}

impl Drop for Careful {
    fn drop(&mut self) {
        CAREFUL.with(|c| c.set(self.0));
    }
}

/// 別のスレッドで走らせる仕事 `f` を包み、今のスレッドの求解の持ち物を引き継がせる: 番号 ([`crate::solve_id`])、印 ([`Careful`])、スレッド数、`ENOMOTO_MIP_ZEROSIDE` の子の止めの旗 ([`super::zeroside::stopped`])、前処理で桁落ちした行の誤差の表の写し
/// ([`crate::presolve::rowerr`]。空ならただの印。写さないと、手伝いのスレッドで作る `Domain` が誤差を知らない)。`mip` の中で `spawn`・`install` する時は必ず通す
/// (付け忘れは診断 `ENOMOTO_DEBUG_ROWERR` の `unowned` に出る)
pub(crate) fn own<R>(f: impl FnOnce() -> R) -> impl FnOnce() -> R {
    let v = CAREFUL.with(|c| c.get());
    let tab = crate::presolve::rowerr::snapshot();
    let nth = super::solver::MIP_THREADS_SOLVE.with(|c| c.get());
    let id = crate::solve_id::own();
    let zs = super::zeroside::stop_flag();
    let lim = super::overrun::limit_at().filter(|_| super::solver::det1t_nonet());
    move || {
        let lim = lim.map(|d| super::overrun::set_limit(Some(d)));
        let zs = super::zeroside::set_stop_flag(zs);
        let _c = Careful::set(v);
        let _t = crate::presolve::rowerr::Carried::enter(tab);
        let prev = super::solver::MIP_THREADS_SOLVE.with(|c| c.replace(nth));
        let r = crate::solve_id::with(id, f);
        super::solver::MIP_THREADS_SOLVE.with(|c| c.set(prev));
        super::zeroside::set_stop_flag(zs);
        if let Some(d) = lim {
            super::overrun::set_limit(d);
        }
        r
    }
}

/// 印の値 `mode` (0 使わない、1 解き直しの間だけ、2 常に) で、慎重な確かめを今するか
pub(crate) fn careful(mode: usize) -> bool {
    mode >= 2
        || mode == 1
            && CAREFUL.with(|c| c.get()).unwrap_or_else(|| {
                crate::presolve::rowerr::count(10);
                false
            })
}

/// 係数の範囲が広い問題か: 1 つの列の許容 [`FEASTOL`] の誤差が、行の連鎖でほかの列を 1 以上動かしうる (問題全体の係数の比が 1e6 以上)、
/// または活動量の丸めだけで整数の丸めの余裕を越えうる ([`row_round_err`])
pub(crate) fn wide_range(p: &MipProblem) -> bool {
    wide_range_at(p, FEASTOL)
}

/// [`wide_range`] の、係数の比の境 (`1 / tol` 倍以上) を渡す形
pub(crate) fn wide_range_at(p: &MipProblem, tol: f64) -> bool {
    let (lo, hi) = p.rows.iter().flatten().filter(|t| t.1 != 0.0).fold((f64::INFINITY, 0.0f64), |(l, h), &(_, a)| (l.min(a.abs()), h.max(a.abs())));
    tol * hi >= lo || row_round_err(p).is_some()
}

/// `ENOMOTO_T_MIP_CONFLICT_START_TOL` (2026-12-24 から既定、`=0` で以前の形): 破れた行 (右辺 `rhs`) から始める衝突の説明が足りるかの判定の許容の上限。
/// 行が破れているとみる余裕 [`row_tol`] (最大 1) の半分。以前は上限がなく、許容 1e-9 (1 + |必要量|) が右辺 1e11 の行で 100 になり、係数の小さい
/// 項の変更を落として正しい解を切る衝突を学んでいた (scripts/lp_fuzz_wide.py の MIP の種 457、analysis/widecoef_20261224 の 11 節)。
/// 効くのは |右辺| が 5e8 を越える行だけ
fn start_tol_cap(rhs: f64) -> f64 {
    if tunable!("ENOMOTO_T_MIP_CONFLICT_START_TOL", 1usize, usize) == 0 { f64::INFINITY } else { 0.5 * row_tol(rhs, rhs) }
}

/// 厳密な整数の行で `a x <= room` (`le`) または `a x >= room` から出る、整数の列の境界 (余りまで正確)。商の丸めは 1 つずれるだけなので、
/// 隣を積の誤差のない FMA で確かめて直す
#[cold]
fn int_bound(room: f64, a: f64, le: bool) -> f64 {
    // `a x <= room` の形にそろえる
    let (room, a) = if le { (room, a) } else { (-room, -a) };
    let up = a > 0.0;
    let ok = |q: f64| a.mul_add(q, -room) <= 0.0;
    let mut q = (room / a).round();
    let step = if up { 1.0 } else { -1.0 };
    if !ok(q) {
        q -= step;
    } else if ok(q + step) {
        q += step;
    }
    q
}

fn row_tol(rhs: f64, act: f64) -> f64 {
    FEASTOL * (1.0 + rhs.abs().max(act.abs())).min(1e6)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 商の丸めで 1 ずれる所を余りで直す (analysis/introw_20261229)
    #[test]
    fn int_bound_uses_the_exact_remainder() {
        let a = 1e9;
        for q in [-3.0, 0.0, 4.0] {
            for (d, le_up, ge_lo) in [(-1.0, q - 1.0, q), (0.0, q, q), (1.0, q, q + 1.0)] {
                let room = a * q + d;
                assert_eq!(int_bound(room, a, true), le_up); // a x <= room
                assert_eq!(int_bound(room, a, false), ge_lo); // a x >= room
                assert_eq!(int_bound(-room, -a, false), le_up); // -a x >= -room
                assert_eq!(int_bound(-room, -a, true), ge_lo); // -a x <= -room
            }
        }
    }

    /// 節だけの行の上下限 (`ENOMOTO_MIP_BRROW`): 伝播に効き、巻き戻すと元に戻り、破れは衝突の出どころにしない
    #[test]
    fn node_row_bounds_propagate_and_undo() {
        // 2 x + 2 y <= 4、x・y は 0〜2 の整数 (左辺の刻み 2)
        let p = MipProblem::from_rows(vec![0.0, 0.0], vec![2.0, 2.0], vec![0.0, 0.0], 0.0, 1.0, vec![true, true], vec![vec![(0, 2.0), (1, 2.0)]], vec![f64::NEG_INFINITY], vec![4.0]);
        let mut d = Domain::new(&p);
        assert!(d.propagate(&p));
        d.set_row_units(std::sync::Arc::new(vec![2.0]));
        let pos = d.stack_len();
        assert!(d.tighten_upper(&p, 2, 1.0) && !d.tighten_upper(&p, 2, 1.0));
        assert!(d.propagate(&p) && d.has_node_rows());
        assert_eq!((d.up[0], d.up[1], d.bounds_of(2)), (1.0, 1.0, (f64::NEG_INFINITY, 1.0)));
        assert_eq!((d.node_rows(), d.take_changed_rows()), (vec![(0, true, 1.0)], vec![0]));
        let pos2 = d.stack_len();
        assert!(d.tighten_lower(&p, 0, 1.0) && d.tighten_lower(&p, 1, 1.0));
        assert!(!d.propagate(&p) && d.conflict.is_none());
        d.backtrack_to(&p, pos2);
        assert!(d.tighten_lower(&p, 2, 1.0) && d.propagate(&p));
        assert!(d.tighten_lower(&p, 2, 2.0) && d.infeasible);
        d.backtrack_to(&p, pos);
        assert!(!d.infeasible && !d.has_node_rows() && d.take_changed_rows() == vec![0]);
        assert_eq!((d.up[0], d.up[1], d.bounds_of(2)), (2.0, 2.0, (f64::NEG_INFINITY, f64::INFINITY)));
    }

    /// 分枝のための式 (`ENOMOTO_MIP_BRROW` の `e`): 伝播・クリークの残りの固定・巻き戻し
    #[test]
    fn branch_expr_propagates_and_undoes() {
        // x0 + x1 + x2 <= 1 の一部 x0 + x1
        let p = MipProblem::from_rows(vec![0.0; 3], vec![1.0; 3], vec![0.0; 3], 0.0, 1.0, vec![true; 3], vec![vec![(0, 1.0), (1, 1.0), (2, 1.0)]], vec![f64::NEG_INFINITY], vec![1.0]);
        let mut d = Domain::new(&p);
        d.set_row_units(std::sync::Arc::new(vec![0.0]));
        d.add_branch_expr(std::sync::Arc::new(BranchExpr { c: vec![(0, 1.0), (1, 1.0)], rest: vec![4], rest_at: 1.0, kind: 1 }));
        assert!(d.propagate(&p));
        let pos = d.stack_len();
        assert!(d.tighten_upper(&p, 4, 0.0) && d.propagate(&p));
        assert_eq!((d.up[0], d.up[1], d.up[2]), (0.0, 0.0, 1.0));
        d.backtrack_to(&p, pos);
        assert_eq!((d.up[0], d.active_exprs(1).len()), (1.0, 0));
        assert!(d.tighten_lower(&p, 4, 1.0) && d.propagate(&p));
        assert_eq!((d.up[0], d.up[2]), (1.0, 0.0));
        assert!(d.tighten_upper(&p, 0, 0.0) && d.propagate(&p) && d.lo[1] == 1.0);
        assert!(d.tighten_upper(&p, 4, 0.0) && !d.propagate(&p) && d.conflict.is_none());
        d.backtrack_to(&p, pos);
        assert!(!d.infeasible && d.up[2] == 1.0 && d.propagate(&p));
    }

    /// 右辺 1e9 級の整数だけの行の 1 の破れを、伝播が矛盾とみる。連続列の行は前の許容のまま
    #[test]
    fn propagation_sees_unit_violation_in_exact_int_row() {
        for (int, want) in [(true, false), (false, true)] {
            let p = MipProblem::from_rows(vec![1.0, 1.0], vec![1.0, 1.0], vec![0.0, 0.0], 0.0, 1.0, vec![true, int], vec![vec![(0, 1e9), (1, 1e9)]], vec![f64::NEG_INFINITY], vec![2e9 - 1.0]);
            let mut d = Domain::new(&p);
            assert_eq!(d.propagate(&p), want);
        }
    }

    /// 大きい項が打ち消し合う行の最小活動度は、右辺 0.06 に対して 0.0073 の桁落ちを含む (倍精度の和 0.0625、正しい値 0.0552)。右辺の大きさに
    /// 比例した許容だけだと、実行可能な行を矛盾とし、締めた境界が正しい点 y = 0.004 を切る (analysis/widecoef_20261224 の 52 節)
    #[test]
    fn tighten_le_row_allows_for_cancellation() {
        let x = [7.555, 8.698, 5.562];
        let row = [(0usize, 8029999999999.999), (1, 1300000000000.0), (2, -12940318230852.2), (3, 1.0)];
        assert_eq!(row[..3].iter().map(|&(j, c)| c * x[j]).sum::<f64>(), 0.0625);
        let up = |y: f64| vec![x[0], x[1], x[2], y];
        let p = MipProblem::from_rows(vec![x[0], x[1], x[2], 0.0], up(100.0), vec![0.0; 4], 0.0, 1.0, vec![false; 4], vec![], vec![], vec![]);
        for u in [0.06, 0.0635] {
            let mut d = Domain::new(&p);
            assert_eq!(d.tighten_le_row(&p, row.iter().copied(), u, 0.0, false, |_| {}), LeRowTighten::Done(1), "u = {u}");
            // 正しい上限は u - 0.0552…。緩めても、丸めの見積り (0.3 ほど) までは締まる
            assert!(d.up[3] >= u - 0.055216 && d.up[3] < 1.0, "u = {u}: {}", d.up[3]);
            let mut d = Domain::new(&p);
            assert_eq!(d.tighten_le_row_rest(&p, &row, u, false), Some(1), "u = {u}");
            assert!(d.up[3] >= u - 0.055216 && d.up[3] < 1.0, "u = {u}: {}", d.up[3]);
        }
    }

    /// 試作 `ENOMOTO_MIP_LEROWINF`: 目的の行 `c x + y <= u` (`cont_frac` 0.3) で、上限が無限の連続列は札を入れたときだけ締まる。
    /// 1e15 を越える値は採らず、片側だけ有限なら境界の大きさの 0.1% より縮むときだけ締める。整数列と幅が有限の連続列は札で変わらない
    #[test]
    fn tighten_le_row_infinite_width() {
        let inf = f64::INFINITY;
        // (下限, 上限, 係数, 右辺, 札を入れた後の下限, 上限)。相手の列は 0-1 の整数列 (係数 1、最小活動度 0)
        let cases = [
            (0.0, inf, 2.0, 10.0, 0.0, 5.0),
            (-inf, inf, 2.0, 10.0, -inf, 5.0),
            (-inf, 0.0, -2.0, 10.0, -5.0, 0.0),
            (-inf, inf, -2.0, 10.0, -5.0, inf),
            (-inf, 5.0, 2.0, 9.0, -inf, 4.5),
            (-inf, 5.0, 2.0, 9.999, -inf, 5.0),
            (0.0, inf, 1e-6, 1e10, 0.0, inf),
        ];
        for (i, &(lo, up, c, u, lo1, up1)) in cases.iter().enumerate() {
            let p = MipProblem::from_rows(vec![0.0, lo], vec![1.0, up], vec![0.0; 2], 0.0, 1.0, vec![true, false], vec![], vec![], vec![]);
            for on in [false, true] {
                LEROW_INF_TEST.set(Some(on));
                let mut d = Domain::new(&p);
                let r = d.tighten_le_row(&p, [(0usize, 1.0), (1, c)].into_iter(), u, 0.3, false, |_| {});
                let (l, h) = if on { (lo1, up1) } else { (lo, up) };
                assert_eq!(r, LeRowTighten::Done(usize::from((l, h) != (lo, up))), "{i} {on}");
                assert!((d.lo[1] == l || (d.lo[1] - l).abs() < 1e-8) && (d.up[1] == h || (d.up[1] - h).abs() < 1e-8), "{i} {on}: {} {}", d.lo[1], d.up[1]);
            }
        }
        // 有限の幅の連続列と、上限が無限の整数列は、札の有無で同じ
        for (is_int, up) in [(false, 100.0), (true, inf)] {
            let p = MipProblem::from_rows(vec![0.0], vec![up], vec![0.0], 0.0, 1.0, vec![is_int], vec![], vec![], vec![]);
            let v = [false, true].map(|on| {
                LEROW_INF_TEST.set(Some(on));
                let mut d = Domain::new(&p);
                assert_eq!(d.tighten_le_row(&p, [(0usize, 2.0)].into_iter(), 10.0, 0.3, false, |_| {}), LeRowTighten::Done(1));
                d.up[0]
            });
            assert!(v[0] == v[1] && (v[0] - 5.0).abs() < 1e-8);
        }
        LEROW_INF_TEST.set(None);
    }

    /// 試作 `ENOMOTO_MIP_LEROWINF=wu`: 1 本の行だけで有限になった側の印は、後戻りで戻り、行の伝播が締めると消える。印のある間、反対側の下限は
    /// 幅が無限のときと同じ決まりで採る。弱い変更がほかの変更より説明に使われない間は休む
    #[test]
    fn weak_bound_mark_backtracks_and_rests() {
        let inf = f64::INFINITY;
        let p = MipProblem::from_rows(vec![0.0; 2], vec![inf, 1.0], vec![0.0; 2], 0.0, 1.0, vec![false, true], vec![], vec![], vec![]);
        LEROW_INF_TEST.set(Some(true));
        let tight = |d: &mut Domain, u: f64| {
            d.set_obj_tag();
            let r = d.tighten_le_row(&p, [(0usize, 1.0)].into_iter(), u, 0.3, false, |_| {});
            d.set_external(false);
            r
        };
        let mut d = Domain::new(&p);
        assert_eq!(tight(&mut d, 1000.0), LeRowTighten::Done(1));
        assert!(d.weak[1] && d.strong_bounds(0) == (0.0, inf));
        // 幅 1000 の 30% に足りない下限 1 も採る。下限の側に印は付かない
        d.propose_lower(&p, 0, 1.0);
        assert!((d.lo[0] - 1.0).abs() < 1e-8 && !d.weak[0] && d.weak[1]);
        // 2 度目の締めも弱いまま。行の伝播の締めで印が消え、後戻りで戻る
        let k0 = d.stack_len();
        // ほかの変更 (決定を除く) がまだ無いので、弱い変更 1 つで休む。ほかの変更が積まれれば締める
        assert_eq!(d.weak_use.made, [1, 0]);
        assert_eq!(tight(&mut d, 100.0), LeRowTighten::Done(0));
        d.weak_use.made[1] = 100;
        assert_eq!(tight(&mut d, 100.0), LeRowTighten::Done(1));
        assert!(d.weak[1]);
        let k = d.stack_len();
        d.propose_upper(&p, 0, 99.0);
        assert!(!d.weak[1] && d.up[0] < 99.1);
        d.backtrack_to(&p, k);
        assert!(d.weak[1] && (d.up[0] - 100.0).abs() < 1e-6);
        d.backtrack_to(&p, k0);
        assert!(d.weak[1] && (d.up[0] - 1000.0).abs() < 1e-5);
        d.backtrack_to(&p, 0);
        assert!(!d.weak[1] && d.up[0] == inf && d.weak_log.is_empty());
        // 休む: ほかの変更だけが説明に使われていれば、無限の側も締めない
        d.weak_use = WeakUse { made: [100, 100], used: [0.into(), 50.into()] };
        assert_eq!(tight(&mut d, 1000.0), LeRowTighten::Done(0));
        d.weak_use = WeakUse { made: [100, 100], used: [50.into(), 50.into()] };
        assert_eq!(tight(&mut d, 1000.0), LeRowTighten::Done(1));
        LEROW_INF_TEST.set(None);
    }

    /// 足した含意は対偶の向きにも伝播する: `x0 = 1 => x2 = 0` (文字 0 と 4 の衝突) を足すと、x2 = 1 で x0 = 0
    #[test]
    fn add_implications_propagates_contrapositive() {
        // x0 + x1 + x2 <= 3 (何も伝播しない)
        let p = MipProblem::from_rows(vec![0.0; 3], vec![1.0; 3], vec![-1.0; 3], 0.0, 1.0, vec![true; 3], vec![vec![(0, 1.0), (1, 1.0), (2, 1.0)]], vec![f64::NEG_INFINITY], vec![3.0]);
        let mut d = Domain::new(&p);
        assert!(d.propagate(&p));
        d.add_implications(p.n, &[(0, 4)]);
        let pos = d.stack_len();
        d.tighten_lower(&p, 2, 1.0);
        assert!(d.propagate(&p));
        assert_eq!(d.up[0], 0.0);
        d.backtrack_to(&p, pos);
        d.tighten_lower(&p, 0, 1.0);
        assert!(d.propagate(&p));
        assert_eq!(d.up[2], 0.0);
    }

    /// 活動量の丸め (3.4e8 級の行で 1e-7) を係数で割った値が、連続列の候補に置く緩め 1e-9 を越える行にも、丸めの上界が付く
    /// (lp_fuzz_wide の種 9003893 の行: x0 の上限 7.25 が 7e-9 だけ切り込んでいた)。桁の広くない行には付かない
    #[test]
    fn continuous_columns_get_the_rounding_error_of_wide_rows() {
        let row = |u: f64, c: f64| {
            let p = MipProblem::from_rows(vec![0.0; 3], vec![10.0, 12.0, 54860.0], vec![0.0; 3], 0.0, 1.0, vec![false, true, true], vec![vec![(0, 4.0), (1, -2.0), (2, c)]], vec![f64::NEG_INFINITY], vec![u]);
            int_row_err(&p, None).map(|e| e[0])
        };
        let e = row(3.39473687e8, 6188.0).unwrap();
        assert!(e > 1e-7 && e < 2e-7, "{e}");
        assert_eq!(row(54900.0, 1.0), None);
    }

    fn knap() -> MipProblem {
        // 3x0 + 4x1 + 5x2 <= 7, x 0/1 整数; x0 + x1 >= 1
        MipProblem::from_rows(
            vec![0.0; 3],
            vec![1.0; 3],
            vec![-1.0, -1.0, -1.0],
            0.0,
            1.0,
            vec![true; 3],
            vec![vec![(0, 3.0), (1, 4.0), (2, 5.0)], vec![(0, 1.0), (1, 1.0)]],
            vec![f64::NEG_INFINITY, 1.0],
            vec![7.0, f64::INFINITY],
        )
    }

    #[test]
    fn propagation_and_backtrack() {
        let p = knap();
        let mut d = Domain::new(&p);
        assert!(d.propagate(&p));
        assert_eq!(d.up, vec![1.0, 1.0, 1.0]);
        let pos = d.stack_len();
        // x2 = 1 なら 3x0 + 4x1 <= 2 → x0 = x1 = 0 → 2 行目が矛盾
        d.tighten_lower(&p, 2, 1.0);
        assert!(!d.propagate(&p));
        d.backtrack_to(&p, pos);
        assert!(d.propagate(&p));
        // x0 = 0 → x1 >= 1 → x1 = 1 → 5x2 <= 3 → x2 = 0
        d.tighten_upper(&p, 0, 0.0);
        assert!(d.propagate(&p));
        assert_eq!((d.lo[1], d.up[2]), (1.0, 0.0));
        d.backtrack_to(&p, pos);
        assert_eq!(d.lo, vec![0.0; 3]);
        assert_eq!(d.up, vec![1.0; 3]);
    }

    /// 衝突解析で連続列の境界の変更を説明するときの許容 (analysis/wrongans_blend2_20261113.md の監査): 行 x0 + y1 + y2 <= 1e7 で
    /// y2 >= 0.005 (先の決定)・y1 >= 9999990 (最後の決定) から x0 <= 9.995 (+ 緩め 1e-8) を導いた変更を、許容 1e-9 (1 + |必要量|) ≈ 0.01 で
    /// 説明すると、寄与 0.005 の y2 を落として「y1 >= 9999990 だけで足りる」と読む。y1 から w >= 1 (行 w - 1e-7 y1 >= 0)、x0 >= 9.997
    /// (行 x0 - 9.997 w >= 0) とつながる矛盾の衝突が {y1 >= 9999990} だけになり、実行可能な点 (x0, y1, y2, w) = (9.998, 9999990, 0, 1) を切る
    #[test]
    fn conflict_explanation_of_continuous_bound_keeps_small_contributions() {
        let p = MipProblem::from_rows(
            vec![0.0; 4],
            vec![20.0, 1e7, 1.0, 1.0],
            vec![0.0; 4],
            0.0,
            1.0,
            vec![false, false, false, true],
            vec![vec![(0, 1.0), (1, 1.0), (2, 1.0)], vec![(0, 1.0), (3, -9.997)], vec![(3, 1.0), (1, -1e-7)]],
            vec![f64::NEG_INFINITY, 0.0, 0.0],
            vec![1e7, f64::INFINITY, f64::INFINITY],
        );
        let mut d = Domain::new(&p);
        assert!(d.propagate(&p));
        d.tighten_lower(&p, 2, 0.005);
        assert!(d.propagate(&p));
        d.tighten_lower(&p, 1, 9999990.0);
        assert!(!d.propagate(&p));
        let src = d.conflict.expect("矛盾の出どころ");
        let confs = d.analyze_multi(&p, ConflictStart::Src(src), 100, true);
        let x = [9.998, 9999990.0, 0.0, 1.0];
        for c in &confs {
            let cuts = c.iter().all(|&(j, upper, v)| if upper { x[j] <= v } else { x[j] >= v });
            assert!(!cuts, "衝突 {c:?} が実行可能な点を切る");
        }
    }

    /// 破れた行から始める説明も、行が破れているとみる余裕 (最大 1) より粗い許容で足りるとみない。行 1e6 x0 - 8 x1 >= 1e11 - 54 で、
    /// x1 >= 10 (先の決定) と x0 <= 1e5 (最後の決定) は矛盾する (最大 1e11 - 80)。許容 1e-9 (1 + |必要量|) ≈ 100 で説明すると、寄与 80 の x1 を
    /// 落として「x0 <= 1e5 だけで矛盾」と読み、実行可能な点 (1e5, 3) を切る (scripts/lp_fuzz_wide.py の MIP の種 457)
    #[test]
    fn conflict_explanation_of_violated_row_keeps_small_contributions() {
        let p = MipProblem::from_rows(vec![0.0, 0.0], vec![100010.0, 14.0], vec![0.0; 2], 0.0, 1.0, vec![true; 2], vec![vec![(0, 1e6), (1, -8.0)]], vec![1e11 - 54.0], vec![f64::INFINITY]);
        let mut d = Domain::new(&p);
        assert!(d.propagate(&p));
        d.tighten_lower(&p, 1, 10.0);
        d.tighten_upper(&p, 0, 1e5);
        assert!(!d.propagate(&p));
        let confs = d.analyze_multi(&p, ConflictStart::Src(d.conflict.expect("矛盾の出どころ")), 100, true);
        let x = [1e5, 3.0];
        for c in &confs {
            let cuts = c.iter().all(|&(j, upper, v)| if upper { x[j] <= v } else { x[j] >= v });
            assert!(!cuts, "衝突 {c:?} が実行可能な点を切る");
        }
    }

}

thread_local! {
    /// 診断 `ENOMOTO_MIP_GFIX_LOG` 用: このスレッドで走っているサブ MIP の入れ子の深さ ([`GfixSubScope`])
    static GFIX_SUB: std::cell::Cell<u32> = const { std::cell::Cell::new(0) };
}

/// 診断 `ENOMOTO_MIP_GFIX_LOG` 用: サブ MIP の求解の間だけ [`GFIX_SUB`] を 1 増やす (Drop で戻す)
pub(crate) struct GfixSubScope;

impl GfixSubScope {
    pub(crate) fn enter() -> Self {
        GFIX_SUB.with(|c| c.set(c.get() + 1));
        GfixSubScope
    }
}

impl Drop for GfixSubScope {
    fn drop(&mut self) {
        GFIX_SUB.with(|c| c.set(c.get().saturating_sub(1)));
    }
}

/// 診断 `ENOMOTO_MIP_GFIX_LOG` ([`Domain::tighten_global`])
fn gfix_log() -> bool {
    env_str!("ENOMOTO_MIP_GFIX_LOG").is_some()
}

/// 試作 `ENOMOTO_T_MIP_S3PROP_CONT_FRAC` (既定 0.3。analysis/vsscip_slow_20261118/small3/ 11 節): 行の伝播で連続列の境界を採る最小の締め幅
/// (今の幅に対する割合)。SCIP の numerics/boundstreps は 0.05。swath1 は MTZ 型の行 (u_i - u_j + 20 x_ij <= 19) が多く、
/// 連続列の小さい締め付けが積み重なって 0-1 列が固定・矛盾になる (SCIP は 141 ノードで行の伝播の打ち切り 258)
/// 試作 `ENOMOTO_MIP_BIGMPROP` (analysis/bigm_20261209、既定では使わない): 大 M の行 (0-1 列 y の係数が、ほかの列の係数の
/// `ENOMOTO_T_MIP_BIGMPROP_RATIO` (10) 倍以上で、0-1 でない列を含む行) の伝播を足す。文字:
/// - `y`: y を効く値に置くと行が許容を越えて破れるなら、y を緩む値に決める ([`Domain::bigm_fix_y`]。M で割らずに行の単位で比べる)
/// - `c`: y が決まった大 M の行では、連続列の締めを幅の `ENOMOTO_T_MIP_BIGMPROP_FRAC` (1e-4) 以上で採る (既定の伝播は幅の 30% 以上だけ)
/// 木と LCG の探索役は同じ [`Domain`] の伝播を使うので、どちらにも効く。理由は元の行
pub fn bigmprop(c: char) -> bool {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| env_str!("ENOMOTO_MIP_BIGMPROP").map(|v| if v == "1" { "yc".to_string() } else { v.to_string() }).unwrap_or_default()).contains(c)
}

fn bigmprop_frac() -> f64 {
    static V: std::sync::OnceLock<f64> = std::sync::OnceLock::new();
    *V.get_or_init(|| tunable!("ENOMOTO_T_MIP_BIGMPROP_FRAC", 1e-4, f64))
}

/// 試作 `ENOMOTO_MIP_BIGMPROP` の `y` で決めた y の数 (全スレッドの合計、診断用)
pub static BIGMPROP_FIX: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
/// そのうち、今の伝播では決まらない (y の候補を 1e-6 の余裕で丸めると決まらない) 数
pub static BIGMPROP_EXTRA: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);


/// [`bigmprop`] の表: 行ごとの大 M の 0-1 列 (列の番号 + 1、なければ 0)。印がなければ `None`
fn bigm_table(p: &MipProblem) -> Option<std::sync::Arc<Vec<u32>>> {
    if !bigmprop('y') && !bigmprop('c') {
        return None;
    }
    let ratio = tunable!("ENOMOTO_T_MIP_BIGMPROP_RATIO", 10.0, f64);
    let bin = |j: usize| p.is_int[j] && p.col_lo[j] >= 0.0 && p.col_up[j] <= 1.0 && p.col_lo[j] < p.col_up[j];
    let t: Vec<u32> = p
        .rows
        .iter()
        .map(|r| {
            let Some(&(y, ay)) = r.iter().filter(|&&(j, _)| bin(j)).max_by(|a, b| a.1.abs().total_cmp(&b.1.abs())) else { return 0 };
            let other = r.iter().filter(|&&(j, _)| j != y).map(|&(_, a)| a.abs()).fold(0.0f64, f64::max);
            let nonbin = r.iter().any(|&(j, _)| !bin(j));
            if nonbin && ay.abs() >= ratio * other { y as u32 + 1 } else { 0 }
        })
        .collect();
    t.iter().any(|&v| v > 0).then(|| std::sync::Arc::new(t))
}

/// 試作 `ENOMOTO_MIP_LEROWINF` (既定は切。`1`、[`lerow_weak`] の `w`、[`lerow_use`] の `u`、analysis/rework_20261228 の 8 節): [`Domain::tighten_le_row`] で、幅が無限の連続列も締める
fn lerow_inf() -> bool {
    #[cfg(test)]
    if let Some(v) = LEROW_INF_TEST.get() {
        return v;
    }
    env_def!("ENOMOTO_MIP_LEROWINF", "0").is_some_and(|v| v == "1" || v.contains('w') || v.contains('u'))
}

/// 試作 `ENOMOTO_MIP_LEROWINF=w`: [`lerow_inf`] に、弱い境界の印 ([`Domain::weak`]) を足した形
fn lerow_weak() -> bool {
    #[cfg(test)]
    if let Some(v) = LEROW_INF_TEST.get() {
        return v;
    }
    env_def!("ENOMOTO_MIP_LEROWINF", "0").is_some_and(|v| v.contains('w'))
}

/// 試作 `ENOMOTO_MIP_LEROWINF` の `u`: 弱い締めが説明に使われる割合がほかの変更より低い間は休む ([`Domain::weak_pays`])
fn lerow_use() -> bool {
    #[cfg(test)]
    if let Some(v) = LEROW_INF_TEST.get() {
        return v;
    }
    env_def!("ENOMOTO_MIP_LEROWINF", "0").is_some_and(|v| v.contains('u'))
}

#[cfg(test)]
thread_local! {
    /// 単体試験で [`lerow_inf`] を切り替える (環境変数はプロセスで 1 回しか読まないため)
    static LEROW_INF_TEST: std::cell::Cell<Option<bool>> = const { std::cell::Cell::new(None) };
}

/// 診断 `ENOMOTO_MIP_LEROWINF_DIAG=1` (既定は切、解き方は変えない): 幅が無限の連続列に締められる値が出た回数を
/// [見送った, 締めた, 大きすぎて (1e15 超) 採らない] と、見送った・締めた値の大きさ (1e6・1e10 超)、その側が有限だった回数、列の数で数える
fn lerow_inf_diag() -> bool {
    env_def!("ENOMOTO_MIP_LEROWINF_DIAG", "0").is_some_and(|v| v == "1")
}

#[allow(clippy::type_complexity)]
static LEROW_INF: std::sync::Mutex<([u64; 6], std::collections::BTreeSet<usize>)> = std::sync::Mutex::new(([0; 6], std::collections::BTreeSet::new()));

fn lerow_inf_note(j: usize, b: f64, v: f64, kind: usize) {
    if !lerow_inf_diag() {
        return;
    }
    let mut t = LEROW_INF.lock().unwrap();
    t.0[kind] += 1;
    if kind < 2 {
        t.0[3] += u64::from(v.abs() > 1e6);
        t.0[4] += u64::from(v.abs() > 1e10);
        t.0[5] += u64::from(b.is_finite());
        t.1.insert(j);
    }
}

/// 一番外の求解の終わりに、[`lerow_inf_diag`] の数えを 1 行出して消す (列の番号はサブ MIP の分も混ざる)
pub(crate) fn lerow_inf_report() {
    if lerow_inf_diag() {
        let mut t = LEROW_INF.lock().unwrap();
        eprintln!("LEROWINF {{\"skip\": {}, \"tight\": {}, \"huge\": {}, \"gt1e6\": {}, \"gt1e10\": {}, \"finite_side\": {}, \"cols\": {}}}", t.0[0], t.0[1], t.0[2], t.0[3], t.0[4], t.0[5], t.1.len());
        *t = ([0; 6], std::collections::BTreeSet::new());
    }
}

pub(crate) fn cont_step_frac() -> f64 {
    tunable!("ENOMOTO_T_MIP_S3PROP_CONT_FRAC", 0.3, f64)
}

/// [`Domain::analyze_multi_bumps`] の「この段数以上調べて新しい衝突がなければ止める」の段数 (`ENOMOTO_T_MIP_CONFLICT_LEVELS`、既定 5 = HiGHS)。
/// p2inf_20261119 の bnatt400 の切り分け用の試作のつまみ。
fn conflict_levels() -> usize {
    static F: std::sync::OnceLock<usize> = std::sync::OnceLock::new();
    *F.get_or_init(|| tunable!("ENOMOTO_T_MIP_CONFLICT_LEVELS", 5usize, usize))
}

/// 伝播で扱う値の大きさの上限: 絶対値がこれを越える境界の候補は置かず ([`Domain::propose_upper`]・[`Domain::propose_lower`])、
/// 活動量の寄与はこれを越えると無限と同じに数える ([`act_fin`]、SCIP の `numerics/hugeval` と同じ 1e15)
pub(crate) const HUGE_ACT: f64 = 1e15;

/// `ENOMOTO_MIP_HUGEACT` (既定で使う、2026-12-07、親の依頼・利用者の承認。`=0`・`off` で前の形。analysis/bigbound_20261207):
/// 活動量の寄与 `c` を有限の和に足すか。絶対値が [`HUGE_ACT`] を越える寄与 (9.2e17 のような巨大な有限の境界) は、無限と同じに数える。
/// 和に足すと、倍精度の桁落ちで残りの活動量 (和 − 自分の項) が 64〜128 ずれ、差分で持つ活動量には境界が締まった後も誤差が残って、
/// ほかの列の境界を誤って締め、正しい解を切り落としていた (fuzz_rcbig の big、既定で 300 問に 4 問の誤答)
#[inline]
pub(crate) fn act_fin(c: f64) -> bool {
    c.abs() <= HUGE_ACT || (c.is_finite() && !hugeact_on())
}

/// [`Domain::update_activity_mark`] で、外した項の差分の桁落ちの見積もり (項の大きさ × 計算機イプシロン) がこれを越えたら、その行の活動量を
/// 一から計算し直す ([`actrecomp_on`])。伝播の許容誤差 [`FEASTOL`] の千分の一 (|項| がおよそ 9e6 を越えるとき)
pub(crate) const ACT_CANCEL_TOL: f64 = 1e-3 * FEASTOL;

/// [`Domain::update_activity_mark`] が行の活動量を一から計算し直した回数 (全スレッドの合計、数えるだけ)
pub static ACT_RECOMP: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);

/// `ENOMOTO_MIP_ACTRECOMP` (既定で使う、2026-12-13、HEAD5 経由の利用者の了承「正しさの直しなので既定の道でも直してよい」。`=0`・`off` で前の形。
/// analysis/nodelpts_20261211 の 2 節): 活動量を差分で持つと、一度足した大きな項 (例: 連続列の上限が衝突の節で 1.4e16 に締まり、係数 0.07 を
/// 掛けて 1e15 弱。[`HUGE_ACT`] の内側なので有限として足す) を後で引いたとき、倍精度の桁落ちで残りの活動量が 0.03 ずれる。
/// LCG の探索役の定義域で、そのずれた活動量から連続列の下限を誤って締め (36 → 36.333)、最適解の葉を打ち切り値以上と判定して、
/// 探索全体を誤って閉じた (fuzz_objint の種 5007、NODELPTS の 1T で HiGHS 798・当方 805)。外す項が大きいときだけ一から計算し直す
/// `ENOMOTO_MIP_ACTCOMP` (既定で使う、2026-12-18、利用者の判断。`=0`・`off` で前の形 = `ACTRECOMP`、analysis/typegap_20261214 の 3.2.6・3.2.12 節): 活動量を補償つきの和で持つ。`ACTRECOMP` の一からの計算は、
/// 係数が大きい長い行 (turia の `AGG_SIZE2` の後の 19 万項の予算の行、係数 6e6) で固定のたびに行全体を足し直し、前処理が 2 秒から 45 秒に延びた
fn actcomp_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_def!("ENOMOTO_MIP_ACTCOMP", "1").is_some())
}

/// 補償つきの足し算 (two-sum): `act + err` に `x` を足し、`act` に主の値、`err` に丸めの誤差を残す
/// 全部の列が整数列で境界が有限の整数、係数も全部整数で、どの行も |係数| の和 × 境界の大きさの最大 B × 2 が 2^53 に収まるなら B。そうでなければ −1。
/// この B 以下の境界の間の足し引きは浮動小数で正確 ([`Domain::update_activity_mark`]。ex9 1T では求解の時間の 3 割強がこの足し引きだった、
/// analysis/ex9pre_20261225)
fn act_exact_bound(p: &MipProblem) -> f64 {
    let int = |v: f64| v.is_finite() && v == v.trunc();
    if !(0..p.n).all(|j| p.is_int[j] && int(p.col_lo[j]) && int(p.col_up[j])) {
        return -1.0;
    }
    let b = (0..p.n).fold(1.0f64, |b, j| b.max(p.col_lo[j].abs()).max(p.col_up[j].abs()));
    let lim = (2.0f64.powi(53)).min(HUGE_ACT);
    let ok = p.rows.iter().all(|r| r.iter().all(|t| int(t.1)) && 2.0 * b * r.iter().map(|t| t.1.abs()).sum::<f64>() < lim);
    if ok { b } else { -1.0 }
}

/// 活動量の足し引きの手間を数える
#[inline]
fn act_count(p: &MipProblem, j: usize) {
    let n = p.cols[j].len() as u64 + 1;
    ACT_WORK.with(|w| w.set(w.get() + n));
    crate::ticks::add(crate::ticks::PROP, n);
    CHG_COUNT.with(|w| w.set(w.get() + 1));
}

#[inline]
fn comp_add(act: &mut f64, err: &mut f64, x: f64) {
    // 0 を足すだけなら (0-1 列の片側はいつもそう)、主の値に誤差が畳み込まれている限り下の計算は何も変えない
    if x == 0.0 && *act + *err == *act {
        return;
    }
    let t = *act + x;
    let bp = t - *act;
    *err += (*act - (t - bp)) + (x - bp);
    let u = t + *err;
    *err -= u - t;
    *act = u;
}

/// 有限で整数でない値か
#[inline]
fn nonint(v: f64) -> bool {
    v.is_finite() && v.abs() < 9e15 && (v as i64) as f64 != v
}

fn actrecomp_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_def!("ENOMOTO_MIP_ACTRECOMP", "1").is_some())
}

fn hugeact_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_def!("ENOMOTO_MIP_HUGEACT", "1").is_some())
}

/// `ENOMOTO_MIP_LCGTHREAD` の `g`: 列の範囲 `[l0, u0]` が `[l1, u1]` に締まったとき、除いた割合 (探索の空間のうち除いた割合の見積り)。
/// 整数列は値の数 (u − l + 1) の比、連続列は幅の比。0-1 列の固定は 1/2 で、長さ 1 の節の (1/2)^1 と同じ。範囲が無限なら 0 (測れない)
pub(crate) fn vol_cut(int: bool, l0: f64, u0: f64, l1: f64, u1: f64) -> f64 {
    if !(l0.is_finite() && u0.is_finite()) {
        return 0.0;
    }
    let (w0, w1) = if int { (u0 - l0 + 1.0, (u1.min(u0) - l1.max(l0) + 1.0).max(0.0)) } else { (u0 - l0, (u1.min(u0) - l1.max(l0)).max(0.0)) };
    if w0 <= 0.0 {
        return 0.0;
    }
    (1.0 - w1 / w0).clamp(0.0, 1.0)
}
