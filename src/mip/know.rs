//! 知識の倉庫 (KnowStore、analysis/knowstore_20261208 の設計、2026-12-09 から段 1、親の依頼・利用者の承認)。
//! 求解の間に分かった知識を、長さで分けた段に、有効の範囲の印 (札 [`Scope`]) と出どころ ([`Src`]) をつけて 1 か所に溜める。
//! 今ばらばらに持っている所 (大域の境界・`conflict_edges`・含意の表・LCG の溜め・SCCEQ・EQLIT など) の読み書きの口を、段ごとにここへ寄せる。
//!
//! # 段
//! - **K1 (境界の倉庫)**: 根で成り立つ (木のどのノードでも成り立つ) 列の境界の締め・固定。
//! - **K2 (含意のグラフ)**: 0-1 列の文字の衝突の組 (長さ 2 の節)。文字は [`super::problem::MipProblem::conflict_edges`] と同じ
//!   (`2j` は x_j = 1、`2j + 1` は x_j = 0)。組 (a, b) は「a と b は同時に真にならない」。SCCEQ のグラフ ([`super::scceq::analyze`]) を土台にする。
//! - K3 (長い節)・K4 (線形の行) は後の段。
//!
//! # 札 ([`Scope`])
//! 有効の範囲を、打ち切り値の上限 `below` と 2 つの印で持つ。
//! - `below = +∞`: Global (この求解の問題のどの解でも成り立つ)。有限の U なら Below(U) (目的値 (定数項を含む内部の最小化の値。前処理で変わらない) が U より良い解でだけ成り立つ。
//!   U は刈りの上限 ([`super::solver`] の `prune_limit`) と同じ物差し)。
//! - `sym`: 対称性の扱い (lex・orbitope の行、orbital fixing、ORBPP の根の固定など) に頼る (代表を選ぶ約束の下でだけ成り立つ)。
//! - `dom`: 支配の議論 (同点の支配・双対の固定) に頼る (最適解を 1 つ残すだけ)。
//! - 組み合わせ ([`Scope::and`]): `below` は小さい方 (両方が成り立つのは目的値が両方より良い解だけ)、印は「または」。
//! - 使ってよいか ([`Scope::usable`]): 読み手の今の刈りの上限 L が U 以下 (L ≤ U) で、`sym`・`dom` は読み手がその約束を守ると言うときだけ。
//! - 「この求解の問題」は、木が解く問題 (前処理の後、対称性の扱いを足す前)。前処理の縮約 (支配を含む) はこの問題の土台に入っているので印を付けない。
//!   木の問題に対称性の扱いを足した求解では、木で出た知識はすべて `sym` を持つ ([`set_sym_active`]。安全側)。
//!
//! # 口 (API。ほかの作業もこの形で読み書きする)
//! - 書く: [`k1_note`] (列 `j` の上限か下限を値 `v` に締めた。札・出どころつき)、[`k2_note`] (組 (a, b)、札・出どころつき)。
//! - 読む: [`k1_since`]・[`k2_since`] (読み手ごとの位置 `pos` から先の追記を取り出す。位置は呼び手が持つ)、[`k1_bounds`] (使ってよい境界を列ごとに)。
//! - 区切り: [`reset`] (一番外の求解の始め、前処理の前。倉庫を空にする)、[`begin`] (木の問題が決まったところで列の数を置く)、
//!   [`map_cols`] (再スタートで列を詰めたとき)、[`set_sym_active`]。書き手は [`cols`] が自分の問題の列の数と同じときだけ書く。
//! - 数え: [`summary`] (求解の終わりに `MIP: KNOW {...}` を 1 行)。
//! - 書くのはどのスレッドからでもよい (錠 1 つ。書く回数は境界の締めの回数で、多くない)。サブ MIP・ヒューリスティクスの写しの定義域・
//!   ほかのスレッドから写した境界は書かない (呼び手が書かない)。
//!
//! # 段 1 (今): K1 の写しだけ
//! - 木の大域の境界を締める所 (`Solver::tighten_global_k1` を通る所) で、締まったときだけ K1 に書く。読み手はまだない (道筋は変わらない)。
//! - `ENOMOTO_MIP_KNOW` (既定 `1`。`0`・`off` で書かない)。
use std::sync::Mutex;

/// 有効の範囲の札 (上の説明)
#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) struct Scope {
    /// 打ち切り値の上限 U (Global は +∞)
    pub below: f64,
    /// 対称性の扱いに頼る
    pub sym: bool,
    /// 支配の議論に頼る
    pub dom: bool,
}

impl Scope {
    pub(crate) const GLOBAL: Scope = Scope { below: f64::INFINITY, sym: false, dom: false };

    pub(crate) fn below(u: f64) -> Scope {
        Scope { below: if u.is_nan() { f64::NEG_INFINITY } else { u }, sym: false, dom: false }
    }

    /// 両方に頼って導いたものの札
    pub(crate) fn and(self, o: Scope) -> Scope {
        Scope { below: self.below.min(o.below), sym: self.sym || o.sym, dom: self.dom || o.dom }
    }

    pub(crate) fn is_global(&self) -> bool {
        self.below == f64::INFINITY && !self.sym && !self.dom
    }

    /// 刈りの上限 `limit` の読み手が使ってよいか (`sym`・`dom` は、読み手がその約束を守るときだけ `allow_*` を真にする)
    pub(crate) fn usable(&self, limit: f64, allow_sym: bool, allow_dom: bool) -> bool {
        limit <= self.below && (allow_sym || !self.sym) && (allow_dom || !self.dom)
    }

    fn class(&self) -> usize {
        // 数えの分け方: 0 Global、1 Below、2 sym を含む、3 dom を含む
        if self.dom {
            3
        } else if self.sym {
            2
        } else if self.below.is_finite() || self.below == f64::NEG_INFINITY {
            1
        } else {
            0
        }
    }
}

/// 出どころ (数えと調べのため。札とは別)
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum Src {
    /// 根の被約費用の固定 (根・カットの各ラウンド・IPM・RCSTRONG)
    RedCost,
    /// 打ち切り値つきの目的の伝播
    ObjProp,
    /// 打ち切り値つきの LP プロービング (GAP1 u など)
    LpProbe,
    /// 目的のプロービング (OBJPROBE)
    ObjProbe,
    /// 学んだ長さ 1 の節 (木の衝突の解析)
    Conflict,
    /// 根で成り立つ全部の開いたノード・溜めの大域の伝播 (TC)
    TreeCommon,
    /// 領域のプロービング (regprobe)
    RegProbe,
    /// 手伝いのスレッドの固定 (PAR4ROLE)
    Helper,
    /// プロービング
    Probe,
    /// LCG
    Lcg,
    /// そのほか (木の固定をまとめて入れる所など)
    Other,
    /// 行の構造から自明に成り立つ節 (試作 `ENOMOTO_MIP_STRUCTCUT` の `k`: 大 M の順序の式の長さ 2 の節)
    Struct,
}

const NSRC: usize = 12;

fn src_name(s: Src) -> &'static str {
    match s {
        Src::RedCost => "redcost",
        Src::ObjProp => "objprop",
        Src::LpProbe => "lpprobe",
        Src::ObjProbe => "objprobe",
        Src::Conflict => "conflict",
        Src::TreeCommon => "treecommon",
        Src::RegProbe => "regprobe",
        Src::Helper => "helper",
        Src::Probe => "probe",
        Src::Lcg => "lcg",
        Src::Other => "other",
        Src::Struct => "struct",
    }
}

fn src_idx(s: Src) -> usize {
    s as usize
}

/// K1 の 1 件: 列 `col` の上限 (`upper`) か下限を `val` に締めた
#[derive(Clone, Copy, Debug)]
pub(crate) struct K1 {
    pub col: u32,
    pub upper: bool,
    pub val: f64,
    pub scope: Scope,
    pub src: Src,
}

/// K2 の 1 件: 文字 `a` と `b` は同時に真にならない
#[derive(Clone, Copy, Debug)]
pub(crate) struct K2 {
    pub a: u32,
    pub b: u32,
    pub scope: Scope,
    pub src: Src,
}

#[derive(Default)]
struct Store {
    /// 列の数 (0 なら使っていない)
    n: usize,
    k1: Vec<K1>,
    k2: Vec<K2>,
    /// 木の問題に対称性の扱いがある
    sym_active: bool,
    /// 木の LP に支配のカット (試作 `ENOMOTO_MIP_ROWSYMH` の `g`) を入れた (再スタートで落とす: 子の木では入れない)
    dom_active: bool,
    /// 数え: K1 の [札の分類][出どころ] の本数、締めた固定の数
    k1_count: [[u64; NSRC]; 4],
    k1_fixed: u64,
    k2_count: [[u64; NSRC]; 4],
    /// 再スタートで列を詰めて捨てた件数
    dropped: u64,
    /// 再スタートで子に渡す刈りの上限 (親が引き継ぐものだけで決めた `know_ref`)。子の読み手の門に使う
    restart_ref: Option<f64>,
    /// 再スタートの子の前処理で、列が固定・消去・併合された (意味が変わった) ので捨てた件数
    dropped_pre: u64,
    /// 読み手 `e` の数 (読んだ組, 探索役に足した組)
    read_e: [u64; 2],
    /// 試作 `ENOMOTO_MIP_IBCARRY` ([`ib_set`]): 前の木の問題のプロービングの含意 (y, v, k, 上限か, b) (`MipProblem::implied_bounds` と同じ形)。
    /// K1・K2 と同じく `map_cols`・`rebase`・`clear` で写す
    ib: Vec<(u32, bool, u32, bool, f64)>,
}

static STORE: Mutex<Option<Store>> = Mutex::new(None);

/// 診断 `ENOMOTO_MIP_KNOWPROF=1` (既定は切、解き方は変えない。親 HEAD5 の依頼の索引の段 1): 口ごとの呼ばれた回数と時間 (錠の待ちを含む)、
/// 錠の待ちだけの時間を数え、[`summary`] の `prof` に出す。口の並びは [`PROF_NAMES`]
fn prof_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_KNOWPROF").is_some_and(|v| v == "1"))
}
const PROF_NAMES: [&str; 8] = ["cols", "tree_scope", "k1_note", "k2_note", "k1_since", "k2_since", "k2_len", "k1_bounds"];
/// [口ごとの (回数, ナノ秒)]、最後は錠の待ち (回数, ナノ秒)
static PROF: [[std::sync::atomic::AtomicU64; 2]; 9] = [const { [const { std::sync::atomic::AtomicU64::new(0) }; 2] }; 9];

fn prof_add(k: usize, ns: u64) {
    use std::sync::atomic::Ordering::Relaxed;
    PROF[k][0].fetch_add(1, Relaxed);
    PROF[k][1].fetch_add(ns, Relaxed);
}

/// 口 `k` を計って呼ぶ (診断が切なら計らない)
fn timed<R>(k: usize, f: impl FnOnce() -> R) -> R {
    if !prof_on() {
        return f();
    }
    let t = std::time::Instant::now();
    let r = f();
    prof_add(k, t.elapsed().as_nanos() as u64);
    r
}

fn with<R>(f: impl FnOnce(&mut Store) -> R) -> Option<R> {
    let t = prof_on().then(std::time::Instant::now);
    let mut g = STORE.lock().unwrap_or_else(|e| e.into_inner());
    if let Some(t) = t {
        prof_add(8, t.elapsed().as_nanos() as u64);
    }
    g.as_mut().filter(|s| s.n > 0).map(f)
}

/// 倉庫を使うか (`ENOMOTO_MIP_KNOW`、既定で使う。`0`・`off` で使わない)
pub(crate) fn on() -> bool {
    env_def!("ENOMOTO_MIP_KNOW", "1").is_some()
}

/// 試作 `ENOMOTO_MIP_KNOWREAD` (既定は切): 読み手を倉庫に移す。文字ごとに 1 つの読み手。
/// - `b`: 再スタートの子の木の問題に、K1 (境界) と K2 (衝突の組) のうち子の打ち切り値で使えるものを入れる (`mod.rs` の `know_read_into`)
/// - `T` (試し、fuzz の力を上げる用): 再スタートの前に全部の列の大域の境界を K1 に書く
/// - `X` (試し、fuzz の力を確かめる用。誤答を出しうる): 再スタートの子の前処理の後の写し (`rebase`) を飛ばす
/// - `c`: クリークのカットの表 (`clique_graph_get`) を、問題の衝突の組 + K2 の使える組で作る (LEARN2 `t` の代わり)
/// - `r`: 再スタートで持ち越す長さ 2 の節 (LEARN2 `r`・`e`、SCCEQ `r` の材料) を、自分のスレッドの `learned2` の代わりに K2 から読む
///   (札が基準で使えるもの、対称性・支配の札は除く)
/// - `e`: 木の LCG の探索役 (`hy_lcg`) を回す前に、K2 の組のうち今の刈りの上限で使えるもの (対称性・支配の札は除く) を、探索役の含意の表
///   (`impl_edges`。EQLIT の材料も兼ねる) に足す (`Solver::lcgshare_feed`)
pub(crate) fn read_has(c: char) -> bool {
    env_str!("ENOMOTO_MIP_KNOWREAD").is_some_and(|v| v.contains(c))
}

/// 読み手 `e` の数を足す (読んだ組, 探索役に足した組)
pub(crate) fn note_read_e(got: u64, added: u64) {
    with(|s| {
        s.read_e[0] += got;
        s.read_e[1] += added;
    });
}

/// 一番外の求解の始め (前処理の前) に倉庫を空にする。列の数はまだ置かない (書き手も読み手も [`begin`] までは何もしない)
pub(crate) fn reset() {
    let mut g = STORE.lock().unwrap_or_else(|e| e.into_inner());
    *g = on().then(Store::default);
}

/// 木の問題 (前処理と対称性の扱いの後) が決まったところで列の数 `n` を置く。[`reset`] の後の最初の 1 回だけ効く
/// (成分分解の子・サブ MIP が後から呼んでも上書きしない)
pub(crate) fn begin(n: usize) {
    let mut g = STORE.lock().unwrap_or_else(|e| e.into_inner());
    if let Some(s) = g.as_mut().filter(|s| s.n == 0) {
        s.n = n;
    }
}

/// 倉庫の列の数 (使っていなければ 0)。書き手は自分の問題の列の数と同じときだけ書く
pub(crate) fn cols() -> usize {
    timed(0, || with(|s| s.n).unwrap_or(0))
}

/// 木の問題に対称性の扱いを足したか ([`set_sym_active`] が立てた印。倉庫がなければ偽)
pub(crate) fn sym_active() -> bool {
    timed(1, || with(|s| s.sym_active).unwrap_or(false))
}

/// 木の問題に対称性の扱い (lex・orbitope の行、orbital fixing、鏡映など) を足した (以後、木で出た知識は `sym` を持つ)。
/// [`begin`] の前に呼ばれるので、列の数を置く前の倉庫にも立てる。一度立てたら落とさない (安全な側)
pub(crate) fn set_sym_active() {
    let mut g = STORE.lock().unwrap_or_else(|e| e.into_inner());
    if let Some(s) = g.as_mut() {
        s.sym_active = true;
    }
}

/// 木の LP に支配のカット (全部の最適解で成り立つが、実行可能解の全部では成り立たない行。試作 `ENOMOTO_MIP_ROWSYMH` の `g`) を入れた
/// (以後、木で出た知識は `dom` を持つ。再スタートで列を写すときに、`dom` の知識と一緒に落とす)
pub(crate) fn set_dom_active() {
    let mut g = STORE.lock().unwrap_or_else(|e| e.into_inner());
    if let Some(s) = g.as_mut() {
        s.dom_active = true;
    }
}

/// 木で出た知識の札: `base` に、対称性の扱いがあれば `sym` を、支配のカットを入れていれば `dom` を足す
pub(crate) fn tree_scope(base: Scope) -> Scope {
    let (sym, dom) = timed(1, || with(|s| (s.sym_active, s.dom_active)).unwrap_or((false, false)));
    Scope { sym: base.sym || sym, dom: base.dom || dom, ..base }
}

impl Store {
    fn k1_note(&mut self, j: usize, upper: bool, v: f64, scope: Scope, src: Src, fixed: bool) {
        if j >= self.n {
            return;
        }
        self.k1.push(K1 { col: j as u32, upper, val: v, scope, src });
        self.k1_count[scope.class()][src_idx(src)] += 1;
        self.k1_fixed += u64::from(fixed);
    }

    fn k2_note(&mut self, a: u32, b: u32, scope: Scope, src: Src) {
        if (a / 2) as usize >= self.n || (b / 2) as usize >= self.n {
            return;
        }
        self.k2.push(K2 { a: a.min(b), b: a.max(b), scope, src });
        self.k2_count[scope.class()][src_idx(src)] += 1;
    }

    fn k1_since(&self, pos: &mut usize) -> Vec<K1> {
        let v = self.k1.get(*pos..).map(|x| x.to_vec()).unwrap_or_default();
        *pos = self.k1.len();
        v
    }

    fn k2_since(&self, pos: &mut usize) -> Vec<K2> {
        let v = self.k2.get(*pos..).map(|x| x.to_vec()).unwrap_or_default();
        *pos = self.k2.len();
        v
    }

    fn k1_bounds(&self, limit: f64, allow_sym: bool, allow_dom: bool) -> (Vec<f64>, Vec<f64>) {
        let mut lo = vec![f64::NEG_INFINITY; self.n];
        let mut up = vec![f64::INFINITY; self.n];
        for e in self.k1.iter().filter(|e| e.scope.usable(limit, allow_sym, allow_dom)) {
            let j = e.col as usize;
            if e.upper {
                up[j] = up[j].min(e.val);
            } else {
                lo[j] = lo[j].max(e.val);
            }
        }
        (lo, up)
    }

    fn rebase(&mut self, n: usize, col: &dyn Fn(usize) -> Option<f64>) {
        if self.n != n {
            return;
        }
        let d: Vec<Option<f64>> = (0..n).map(col).collect();
        let before = self.k1.len() + self.k2.len();
        // 対称性の札の知識は再スタートの子へ持ち越さない (`map_cols` と同じ。列を詰めない再スタートもここを通る)。支配の札も同じ
        self.k1.retain(|e| !e.scope.sym && !e.scope.dom);
        self.k2.retain(|e| !e.scope.sym && !e.scope.dom);
        self.dom_active = false;
        self.k1 = self.k1.iter().filter_map(|e| d[e.col as usize].map(|dj| K1 { val: e.val / dj, ..*e })).collect();
        // K2 は 0-1 の文字なので、尺度が 1 の列だけ残す
        self.k2.retain(|e| d[(e.a / 2) as usize] == Some(1.0) && d[(e.b / 2) as usize] == Some(1.0));
        self.dropped_pre += (before - self.k1.len() - self.k2.len()) as u64;
        // 含意: y は 0-1 の文字なので尺度 1 だけ、x_k は K1 と同じく値を尺度で割る (尺度は正: 呼び手が正でない尺度を None にする)
        self.ib = self
            .ib
            .iter()
            .filter_map(|&(y, v, k, u, b)| {
                (d[y as usize] == Some(1.0)).then_some(())?;
                let dk = d[k as usize]?;
                Some((y, v, k, u, b / dk))
            })
            .collect();
    }

    fn clear(&mut self, n: usize) {
        self.dropped_pre += (self.k1.len() + self.k2.len()) as u64;
        self.k1.clear();
        self.k2.clear();
        self.ib.clear();
        self.dom_active = false;
        self.n = n;
    }

    fn map_cols(&mut self, n: usize, keep: &[usize]) {
        if self.n != n {
            return;
        }
        let mut map = vec![u32::MAX; n];
        for (k, &j) in keep.iter().enumerate() {
            if j < n {
                map[j] = k as u32;
            }
        }
        let before = self.k1.len() + self.k2.len();
        // 対称性の札 (`sym`) の知識は、それを作った木の対称性の扱い (代表の選び方) の下でだけ成り立つ。再スタートの子は対称性を検出し直して
        // 別の代表を選びうるので、ここで捨てる (`sym_active` は落とさない: 子の木も親の対称性の表を使い続けうるので、子で出た知識にも札を付ける)
        // 支配の札 (`dom`、`ROWSYMH` の `g` のカットに頼る) も再スタートの境で捨てる (子の木はそのカットを使わない)
        self.k1.retain(|e| !e.scope.sym && !e.scope.dom);
        self.k2.retain(|e| !e.scope.sym && !e.scope.dom);
        self.dom_active = false;
        self.k1 = self.k1.iter().filter_map(|e| (map[e.col as usize] != u32::MAX).then(|| K1 { col: map[e.col as usize], ..*e })).collect();
        let lit = |l: u32| -> Option<u32> {
            let m = map[(l / 2) as usize];
            // `then_some` は引数を先に計算するので、捨てる列 (m = u32::MAX) でも 2m が桁あふれする (debug 版で panic、release 版は回り込んだ値を
            // 捨てるので動きは同じ)。残る列のときだけ計算する
            (m != u32::MAX).then(|| 2 * m + (l & 1))
        };
        self.k2 = self.k2.iter().filter_map(|e| Some(K2 { a: lit(e.a)?, b: lit(e.b)?, ..*e })).collect();
        self.dropped += (before - self.k1.len() - self.k2.len()) as u64;
        // 含意は両方の列が残るものだけ (消えた列は固定された列)
        self.ib = self
            .ib
            .iter()
            .filter_map(|&(y, v, k, u, b)| {
                let (my, mk) = (map[y as usize], map[k as usize]);
                (my != u32::MAX && mk != u32::MAX).then_some((my, v, mk, u, b))
            })
            .collect();
        self.n = keep.len();
    }
}

/// 試作 `ENOMOTO_MIP_IBCARRY` (既定は切、HEAD5 の依頼、analysis/ibcarry_20261210): 再スタートの子へプロービングの含意を持ち越す
pub(crate) fn ibcarry_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_IBCARRY").is_some_and(|v| v != "0" && v != "off"))
}

/// 木の問題の含意を倉庫に置く (前の物は置き換える)。倉庫の列の数が `n` と違えば何もしない
pub(crate) fn ib_set(n: usize, ib: &[(u32, bool, u32, bool, f64)]) {
    with(|s| {
        if s.n == n {
            s.ib = ib.to_vec();
        }
    });
}

/// 倉庫の含意 (写した後) を取り出す (倉庫の列の数が `n` と違えば空)
pub(crate) fn ib_take(n: usize) -> Vec<(u32, bool, u32, bool, f64)> {
    with(|s| if s.n == n { std::mem::take(&mut s.ib) } else { Vec::new() }).unwrap_or_default()
}

/// K1 に書く (列 `j` の上限 (`upper`) か下限を `v` に締めた。`fixed` はこれで固定になったか)
pub(crate) fn k1_note(j: usize, upper: bool, v: f64, scope: Scope, src: Src, fixed: bool) {
    timed(2, || with(|s| s.k1_note(j, upper, v, scope, src, fixed)));
}

/// K2 に書く (組 (a, b))
pub(crate) fn k2_note(a: u32, b: u32, scope: Scope, src: Src) {
    timed(3, || with(|s| s.k2_note(a, b, scope, src)));
}

/// K1 の位置 `pos` から先の追記を返し、`pos` を進める
pub(crate) fn k1_since(pos: &mut usize) -> Vec<K1> {
    timed(4, || with(|s| s.k1_since(pos)).unwrap_or_default())
}

/// K2 の位置 `pos` から先の追記を返し、`pos` を進める
pub(crate) fn k2_since(pos: &mut usize) -> Vec<K2> {
    timed(5, || with(|s| s.k2_since(pos)).unwrap_or_default())
}

/// K2 の件数 (倉庫を使っていなければ 0)
pub(crate) fn k2_len() -> usize {
    timed(6, || with(|s| s.k2.len()).unwrap_or(0))
}

/// K1 のうち、刈りの上限 `limit` の読み手が使ってよい境界を列ごとに締めた (下限, 上限)。倉庫を使っていなければ `None`
pub(crate) fn k1_bounds(limit: f64, allow_sym: bool, allow_dom: bool) -> Option<(Vec<f64>, Vec<f64>)> {
    timed(7, || with(|s| s.k1_bounds(limit, allow_sym, allow_dom)))
}

/// 再スタートで列を詰めたとき (`keep` は新しい列 → 元の列、`n` は元の列の数): K1・K2 を詰めた番号に写し、消えた列に触れるものは捨てる
pub(crate) fn map_cols(n: usize, keep: &[usize]) {
    with(|s| s.map_cols(n, keep));
}

/// 再スタートの子の前処理の後 (列の番号は保つ前処理): 列 `j` の知識を、`col(j)` が `Some(d)` なら尺度 d で写し (x = d x' なので値を d で割る)、
/// `None` なら捨てる (前処理で固定・消去された列、平行列の併合で残した列 (意味が変わる)、整数列で尺度が 1 でない列など。呼び手が決める)。
/// `n` は前処理の前後の列の数 (倉庫の列の数と違えば何もしない)
pub(crate) fn rebase(n: usize, col: impl Fn(usize) -> Option<f64>) {
    with(|s| s.rebase(n, &col));
}

/// 再スタートの親が、子に引き継ぐもの (自分の暫定解・利用者の打ち切り値) だけで決まる刈りの上限を置く (子の読み手が門に使う)
pub(crate) fn set_restart_ref(u: f64) {
    with(|s| s.restart_ref = Some(u));
}

/// [`set_restart_ref`] で置いた値 (なければ `None`)
pub(crate) fn restart_ref() -> Option<f64> {
    with(|s| s.restart_ref).flatten()
}

/// 列の意味の対応が分からない書き換え (列の番号を保たない前処理など) の後: 倉庫の中身を全部捨て、列の数を `n` に置き直す
pub(crate) fn clear(n: usize) {
    with(|s| s.clear(n));
}

/// 数えの 1 行 (`MIP: KNOW {...}`)。倉庫を使っていなければ `None`
pub(crate) fn summary() -> Option<String> {
    with(|s| {
        let cls = ["global", "below", "sym", "dom"];
        let per = |cnt: &[[u64; NSRC]; 4]| -> String {
            cls.iter()
                .enumerate()
                .map(|(c, name)| {
                    let v: Vec<String> = (0..NSRC).filter(|&k| cnt[c][k] > 0).map(|k| format!("\"{}\": {}", src_name(SRCS[k]), cnt[c][k])).collect();
                    format!("\"{name}\": {{{}}}", v.join(", "))
                })
                .collect::<Vec<_>>()
                .join(", ")
        };
        format!(
            "{{\"k1\": {{{}}}, \"k1_total\": {}, \"k1_fixed\": {}, \"k2\": {{{}}}, \"k2_total\": {}, \"sym_active\": {}, \"dropped_by_restart\": {}, \"dropped_by_presolve\": {}, \"read_e\": {:?}{}}}",
            per(&s.k1_count),
            s.k1.len(),
            s.k1_fixed,
            per(&s.k2_count),
            s.k2.len(),
            s.sym_active,
            s.dropped,
            s.dropped_pre,
            s.read_e,
            prof_line()
        )
    })
}

/// [`summary`] の `prof` (診断が切なら空)。各口の [回数, ミリ秒]、`lock_wait` は錠の待ち
fn prof_line() -> String {
    use std::sync::atomic::Ordering::Relaxed;
    if !prof_on() {
        return String::new();
    }
    let v: Vec<String> = (0..9)
        .map(|k| format!("\"{}\": [{}, {:.3}]", if k < 8 { PROF_NAMES[k] } else { "lock_wait" }, PROF[k][0].load(Relaxed), PROF[k][1].load(Relaxed) as f64 * 1e-6))
        .collect();
    format!(", \"prof\": {{{}}}", v.join(", "))
}

const SRCS: [Src; NSRC] = [Src::RedCost, Src::ObjProp, Src::LpProbe, Src::ObjProbe, Src::Conflict, Src::TreeCommon, Src::RegProbe, Src::Helper, Src::Probe, Src::Lcg, Src::Other, Src::Struct];

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn scope_combines_and_gates_readers() {
        let g = Scope::GLOBAL;
        let b10 = Scope::below(10.0);
        let b5 = Scope::below(5.0);
        assert!(g.is_global() && !b10.is_global());
        // Global と Below(U) は Below(U)、Below(10) と Below(5) は Below(5)
        assert_eq!(g.and(b10), b10);
        assert_eq!(b10.and(b5), b5);
        let s = Scope { sym: true, ..b10 };
        assert!(s.and(b5).sym && s.and(b5).below == 5.0);
        // 刈りの上限 L の読み手は L ≤ U のときだけ使う
        assert!(b10.usable(10.0, false, false) && b10.usable(3.0, false, false) && !b10.usable(11.0, false, false));
        assert!(g.usable(f64::INFINITY, false, false));
        assert!(!s.usable(1.0, false, false) && s.usable(1.0, true, false));
        let d = Scope { dom: true, ..g };
        assert!(!d.usable(1.0, true, false) && d.usable(1.0, false, true));
    }

    #[test]
    fn store_logs_reads_and_maps() {
        // 大域の倉庫ではなく手元の倉庫で確かめる (ほかの確かめの求解と並んで走っても壊れないよう)
        let mut s = Store { n: 4, ..Default::default() };
        s.k1_note(1, true, 0.0, Scope::GLOBAL, Src::Probe, true);
        s.k1_note(2, false, 1.0, Scope::below(7.0), Src::RedCost, true);
        s.k2_note(1, 6, Scope::GLOBAL, Src::Probe);
        let mut p1 = 0usize;
        assert_eq!(s.k1_since(&mut p1).len(), 2);
        assert_eq!(p1, 2);
        assert!(s.k1_since(&mut p1).is_empty());
        let (lo, up) = s.k1_bounds(8.0, false, false);
        // 上限 8 の読み手は Below(7) を使えない
        assert_eq!(up[1], 0.0);
        assert_eq!(lo[2], f64::NEG_INFINITY);
        let (lo, _) = s.k1_bounds(7.0, false, false);
        assert_eq!(lo[2], 1.0);
        // 列 0 と 2 を残して詰める: 列 1 の K1 と組 (1, 6) (列 0 と 3) は捨てる
        s.map_cols(4, &[0, 2]);
        let mut p = 0usize;
        let k = s.k1_since(&mut p);
        assert_eq!(k.len(), 1);
        assert_eq!(k[0].col, 1);
        let mut q = 0usize;
        assert!(s.k2_since(&mut q).is_empty());
        assert_eq!(s.dropped, 2);
    }

    #[test]
    fn restart_drops_sym_tagged_knowledge() {
        let mut s = Store { n: 2, ..Default::default() };
        let sym = Scope { sym: true, ..Scope::GLOBAL };
        s.k1_note(0, true, 0.0, sym, Src::Conflict, true);
        s.k1_note(1, true, 0.0, Scope::GLOBAL, Src::Conflict, true);
        s.k2_note(0, 2, sym, Src::Conflict);
        s.map_cols(2, &[0, 1]);
        assert_eq!(s.k1.len(), 1);
        assert_eq!(s.k1[0].col, 1);
        assert!(s.k2.is_empty());
        s.k1_note(0, true, 0.0, sym, Src::Conflict, true);
        s.rebase(2, &|_| Some(1.0));
        assert_eq!(s.k1.len(), 1);
    }

    #[test]
    fn rebase_scales_and_drops_changed_columns() {
        let mut s = Store { n: 3, ..Default::default() };
        let g = Scope::GLOBAL;
        s.k1_note(0, true, 4.0, g, Src::RedCost, false); // 連続列 0: 尺度 2 → 値 2
        s.k1_note(1, false, 1.0, g, Src::Conflict, false); // 列 1: 意味が変わった → 捨てる
        s.k1_note(2, true, 0.0, g, Src::Conflict, true); // 0-1 列 2: 尺度 1
        s.k2_note(0, 4, g, Src::Conflict); // 列 0 (尺度 2) と列 2: 0-1 の文字ではないので捨てる
        s.k2_note(5, 4, g, Src::Conflict); // 列 2 どうし (同じ列の組はここでは試さない): 残る
        s.rebase(3, &|j| match j {
            0 => Some(2.0),
            1 => None,
            _ => Some(1.0),
        });
        let mut p = 0usize;
        let k = s.k1_since(&mut p);
        assert_eq!(k.len(), 2);
        assert_eq!((k[0].col, k[0].val), (0, 2.0));
        assert_eq!(k[1].col, 2);
        let mut q = 0usize;
        assert_eq!(s.k2_since(&mut q).len(), 1);
        assert_eq!(s.dropped_pre, 2);
        // 列の数が違えば何もしない
        s.rebase(4, &|_| None);
        assert_eq!(s.k1.len(), 2);
        s.clear(5);
        assert!(s.k1.is_empty() && s.k2.is_empty());
        assert_eq!((s.n, s.dropped_pre), (5, 5));
    }
}
