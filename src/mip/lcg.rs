//! 試作 `ENOMOTO_MIP_LCG2` (analysis/lcg_20261202 の段 2): LCG の探索役。LP を使わず、整数列の境界リテラルの上で衝突から学ぶ深い探索
//! (CDCL: 伝播・決定・1-UIP の学習・後戻り・再スタート) を回す。
//!
//! - **場所:** ノードの定義域の写しの上で探す (木の定義域は変えない)。ノードの分枝の変更も写しの中では決定 (理由 `-1`) なので、解析で
//!   作る節は、要ればノードの範囲の文字を自然に含み、大域的に正しい (6 節の約束の「節の大域化」)。
//! - **伝播:** 行の伝播 ([`Domain::propagate`])、目的と打ち切りの伝播 (段 1 の `o` と同じ理由 [`OBJ_REASON`])、学んだ節のプール
//!   (2 watched literal・LBD、[`LitConflictPool::new_with`])、論理の制約の見方 ([`LogicView`]、あれば)。
//! - **解析:** [`Domain::analyze_multi_bumps`] の最初の衝突 (最後の段の 1-UIP)。学んだ節で締めた変更の理由は写しの表の番号
//!   ([`Domain::set_cut_tag`]) に下駄 [`TAG_OFF`] をはかせたもので、表の行は節 (右辺 NaN の形、`explain_change` がほかの文字の変更で説明する)。
//!   木の求解がノードの変更に付けた写しの表の番号 (下駄より小さい) は、この探索役の表ではないので遡らない (葉として扱う)。
//! - **決定:** 活動度 (解析で説明に使った列を 1/0.95 倍ずつ増す増分で上げる。VSIDS) の最も高い自由な整数列。値は phase
//!   (暫定解があればその値、なければ呼び出し側が渡す値 (ノードの LP の解)、後戻りで外した値を覚える)。0-1 列は値に固定、一般の整数列は
//!   `x <= round(phase)` (届かなければ `x >= round(phase)`) を決める。
//! - **再スタート:** Luby 列 × 100 衝突で写しの始め (ノード) まで戻す。学んだ節・活動度・phase は残す (Exact・CP-SAT と同じ)。
//! - **葉:** 整数列が全部決まり、連続列がなければ解 (実行可能かを確かめて呼び出し側に渡し、打ち切りが締まる)。連続列があれば呼び出し側に
//!   確かめを頼む ([`Leaf`])。確かめられなければ (LP なし・時間切れなど) 漏れなく調べたとは言えないので、その後はノードを閉じない。
//! - **ノードを閉じる:** 決定なしで矛盾した (ノードの範囲と打ち切りだけから矛盾が出た) ときだけ ([`End::Closed`])。それまでに葉の確かめを
//!   諦めたら閉じない。時間切れは [`End::Timeout`] で、呼び出し側はノードを変えずに木に返す。
//! - **木に渡す節:** 解析で作った節だけ。ノードの中だけで正しい節 (解析できなかったときの決定の否定、確かめられない葉を外す節) を
//!   足した後は、学ぶ節がそれを理由に使いうるので渡さない。
//! - 新しい閾値はない。Luby の単位 100 衝突と活動度の減衰 0.95 は CDCL の既定の値 (Exact・MiniSat) を持ち込んだもの。
use super::conflict_pool::{Clause, Lit, LitConflictPool};
use super::domain::{ConflictStart, Domain, LeRowTighten, OBJ_REASON};
use super::logic::LogicView;
use super::problem::MipProblem;

/// 探索役の表の番号の下駄: 木の求解の写しの表 (カットのプールの写し) の番号と重ならないように、探索役の表の番号はこれ以上にする
const TAG_OFF: usize = 500_000_000;
/// 理由の表の番号の入る幅 ([`super::domain::Domain::set_cut_tag`] は番号 10 億以上を -9 (含意) にするので、表は `TAG_OFF` から 10 億まで)。
/// `ENOMOTO_MIP_LCGTBL` では表がこの半分を超える前に詰める (詰めた後の本数は始めより上の記録の数以下で、記録がそこまで伸びることはない)
const TAG_ROOM: usize = 1_000_000_000 - TAG_OFF;

/// 試作 `LCGSYM` ([`Engine::set_symmetry`]) の印: 対称性の約束 (π の辞書式) に頼った表の行の右辺。探索役の節の印 (負の NaN) の
/// 下位の 1 ビットを立てたもの (負の NaN のまま)。解析がこの行を遡ったら、学ぶ節は約束に頼る (印付き) とする
const SYM_MARK: u64 = 0xFFF8_0000_0000_0001;
/// 二本立て (`d`) の印付きの行のうち、すぐ後ろの行に大域的に正しい対の節があるもの (木に渡す側の解析はその対の節でさかのぼる)
const SYM_MARK_PAIR: u64 = 0xFFF8_0000_0000_0002;

fn is_sym_row(r: f64) -> bool {
    r.to_bits() == SYM_MARK || r.to_bits() == SYM_MARK_PAIR
}

/// 節の鍵 (文字を並べたもの。二本立ての対の節の表に使う)
fn clause_key(c: &[Lit]) -> Vec<(usize, bool, u64)> {
    let mut k: Vec<(usize, bool, u64)> = c.iter().map(|&(j, up, v)| (j, up, v.to_bits())).collect();
    k.sort_unstable();
    k
}

/// 印付きの溜め・写しの溜めの節の数の上限 (学んだ節の溜めと同じ値)
const POOL_CAP: usize = 10_000;

/// [`POOL_CAP`] (試作 `ENOMOTO_MIP_NOCONST=pool` なら上限なし)
fn pool_cap() -> usize {
    crate::noconst::or(crate::noconst::Nc::Pool, usize::MAX, POOL_CAP)
}

/// 試作 `LCGSYM`: 全体の LCG の対称性の扱い (親の依頼、利用者の承認。analysis/lcg_20261202 31 節)。
/// - 並び π: LCG がある整数列を初めて決めたとき末尾に足す (戻り・再スタートでも位置は変えない)。
/// - 約束 (`lex`): 生成元 γ ごとに、π の順の辞書式で x ≥_lex γ(x) (γ(x)_v = x_{γ(v)}) を伝播する。π は延びるだけなので、
///   ある時点の π での約束は、最後の π (を残りの列で延ばした全順序) での約束から出る。どの軌道にも辞書式で最大の代表があるので、
///   約束の下で「閉じた」は、約束なしでも打ち切りより良い解がないことの証明になる (始めの定義域・問題・目的が γ で変わらないことを
///   [`Engine::set_symmetry`] で確かめる)。約束に頼った締め・節は印を付け、探索役の中だけで使う (木には渡さない)。
/// - 写し (`images`): 印のない (大域的に正しい) 学んだ節を生成元で写した節も足す (写した節は木にも渡してよい)。写すのは学んだ節
///   そのものだけで、写した節をさらに写すことはしない (1 本の節から生成元の数までの本数。決め打ちの上限は置かない)
struct SymLex {
    gens: Vec<Vec<u32>>,
    /// 列ごとの、その列を動かす生成元の番号
    moving: Vec<Vec<u32>>,
    pi: Vec<u32>,
    inpi: Vec<bool>,
    /// 生成元ごとの、それが動かす π の位置 (昇順。π が延びると後ろに足す)
    gpos: Vec<Vec<u32>>,
    /// 始めの定義域の境界 (始めから成り立つ文字は理由に入れない)
    blo: Vec<f64>,
    bup: Vec<f64>,
    lex: bool,
    images: bool,
    /// 葉の形 (`f`): 約束 (と印付きの節) で決まった変更を解析でさかのぼらず、決定と同じ葉として節に残す (木の解析がオービトープなどの
    /// 対称性の固定を扱うのと同じ形)。学んだ節は大域的に正しいまま (印なし) で、木にも渡せる。約束の矛盾そのものから学ぶ節だけは印付き
    leaf: bool,
    /// 二本立て (`d`): 衝突ごとに解析を 2 通り行う。LCG の中では約束までさかのぼった節 (印付き) を使い、木には約束で決まった値を葉と
    /// した大域的に正しい節を渡す。印付きの節ごとに対の節 (大域的に正しい) を `pairs` に持ち、木に渡す側の解析は、印付きの節が伝播した
    /// 変更をその対の節でさかのぼる (対の節が今の記録で同じ文字を伝播するときだけ。そうでなければ葉)
    dual: bool,
    pairs: crate::fixhash::HashMap<Vec<(usize, bool, u64)>, Vec<Lit>>,
}

impl SymLex {
    fn push_pi(&mut self, j: usize) {
        if self.inpi[j] {
            return;
        }
        let i = self.pi.len() as u32;
        self.pi.push(j as u32);
        self.inpi[j] = true;
        for &k in &self.moving[j] {
            self.gpos[k as usize].push(i);
        }
    }

    /// 列 j が値 c に固定されていることを表す文字 (始めから成り立つものは除く) を足す
    fn eq_lits(&self, j: usize, c: f64, out: &mut Vec<Lit>) {
        if self.bup[j] > c {
            out.push((j, true, c));
        }
        if self.blo[j] < c {
            out.push((j, false, c));
        }
    }
}

/// 理由の表の行の係数。学んだ線形の行は、締めるたびに写さずに溜め ([`super::linlearn::LinPool`]) の行を共有する (analysis/rootlp_20261224 の
/// 15 節: neos-873061 の 4T で、同じ行の写しが 3 GB を越えていた)
enum TCoefs {
    Own(Vec<(usize, f64)>),
    Shared(std::sync::Arc<[(usize, f64)]>),
}

/// 理由の表の行 (係数, 右辺か節の印)
type TRow = (TCoefs, f64);

/// 係数を持つ行
fn own(r: (Vec<(usize, f64)>, f64)) -> TRow {
    (TCoefs::Own(r.0), r.1)
}

/// 係数を写した行 (解析に渡す形)
fn trow_vec(r: &TRow) -> (Vec<(usize, f64)>, f64) {
    let c = match &r.0 {
        TCoefs::Own(v) => v.clone(),
        TCoefs::Shared(v) => v.to_vec(),
    };
    (c, r.1)
}

/// [`SymLex`] の約束の伝播 (生成元ごとに π の順で、先頭から両辺が等しく決まっている間は進み、最初に差が出うる位置で
/// x_v ≥ x_{γ(v)} を締める)。締めた変更には、先頭が等しいことと相手の境界の文字からなる節を理由として付ける (印付き)。
/// 戻り値は締めた数、矛盾なら全部の文字が成り立つ節 (印付きの始点)
/// `ENOMOTO_MIP_LCGTBL` (既定) (analysis/lcg_20261202 34 節): 理由の表から、写しの始め `base` より上の記録が指さない行を除いて詰め、
/// 記録の理由と決定の表の長さ (`decs` の 2 つ目) を付け替える。決定のない段で戻すと、後ろの生きた行の前に死んだ行が挟まり、末尾を
/// 切るだけでは除けない。生きた行の数を返す
fn compact_table(d: &mut Domain, base: usize, table: &mut Vec<TRow>, decs: &mut [(usize, usize)]) -> usize {
    let mut live = vec![false; table.len()];
    d.for_cut_tags_since(base, TAG_OFF, |i| {
        if let Some(l) = live.get_mut(i) {
            *l = true;
        }
    });
    let mut map = vec![u32::MAX; table.len()];
    // before[t] = 番号 t より前の生きた行の数 (決定の表の長さの付け替え)
    let mut before = Vec::with_capacity(table.len() + 1);
    let mut k = 0u32;
    for (i, &l) in live.iter().enumerate() {
        before.push(k as usize);
        if l {
            map[i] = k;
            k += 1;
        }
    }
    before.push(k as usize);
    let mut i = 0usize;
    table.retain(|_| {
        let keep = live[i];
        i += 1;
        keep
    });
    table.shrink_to_fit();
    d.remap_cut_tags(base, TAG_OFF, &map);
    for dc in decs.iter_mut() {
        dc.1 = before[dc.1.min(before.len() - 1)];
    }
    k as usize
}

fn sym_lex_prop(s: &SymLex, p: &MipProblem, d: &mut Domain, table: &mut Vec<TRow>) -> Result<usize, Vec<Lit>> {
    let enc = |c: &[Lit]| -> (Vec<(usize, f64)>, f64) { (c.iter().map(|&(j, up, _)| (j, if up { -1.0 } else { 1.0 })).collect(), f64::from_bits(SYM_MARK)) };
    let mut changed = 0usize;
    let mut prefix: Vec<Lit> = Vec::new();
    for (k, pos) in s.gpos.iter().enumerate() {
        if pos.is_empty() {
            continue;
        }
        let g = &s.gens[k];
        prefix.clear();
        for &i in pos {
            let v = s.pi[i as usize] as usize;
            let b = g[v] as usize;
            let (xl, xu, yl, yu) = (d.lo[v], d.up[v], d.lo[b], d.up[b]);
            if xl == xu && yl == yu && xl == yl {
                s.eq_lits(v, xl, &mut prefix);
                if b != v {
                    s.eq_lits(b, yl, &mut prefix);
                }
                continue;
            }
            if xl > yu {
                break;
            }
            if xu < yl {
                let mut c = prefix.clone();
                c.push((v, true, xu));
                c.push((b, false, yl));
                return Err(c);
            }
            // x_v ≥ lo(x_b)
            if xl < yl {
                let mut c = prefix.clone();
                c.push((b, false, yl));
                c.push((v, true, yl - 1.0));
                table.push(own(enc(&c)));
                d.set_cut_tag(TAG_OFF + table.len() - 1);
                d.tighten_lower(p, v, yl);
                d.set_external(false);
                changed += 1;
            }
            // x_b ≤ up(x_v)
            if yu > xu {
                let mut c = prefix.clone();
                c.push((v, true, xu));
                c.push((b, false, xu + 1.0));
                table.push(own(enc(&c)));
                d.set_cut_tag(TAG_OFF + table.len() - 1);
                d.tighten_upper(p, b, xu);
                d.set_external(false);
                changed += 1;
            }
            break;
        }
    }
    Ok(changed)
}

/// 探索の終わり方
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum End {
    /// ノードの範囲と打ち切りの下では、打ち切りより良い解はない (ノードを閉じてよい)
    Closed,
    /// 手間の予算を使い切った (ノードは木に返す)
    Timeout,
}

/// 葉で良い解がないと示せた (証明の行なし) ときの決定の否定を、溜め (`pool`・`spool`) に入れる長さを `max_len` までにするか
/// (既定は入。`ENOMOTO_MIP_LCGLEAFLEN=0`・`off` で前の形 = 長さで切らない)。0-1 列の多い問題では葉までの決定が多く、
/// neos-4413714-turia (0-1 列 19 万本) では 1 本が約 10 万 3 千文字の節が葉ごとに溜まり、4T で RSS が 90 秒で 7 GB を超えて
/// メモリの見張りで止まっていた (analysis/notsolved4t_20261212)。溜めの上限は本数だけで長さを見ない。
/// 切った節も今の枝の理由には使うので、探索の正しさは変わらない (後で同じ葉に戻りうるだけ)
pub(crate) fn leaf_len_cap() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| !matches!(env_str!("ENOMOTO_MIP_LCGLEAFLEN"), Some("0") | Some("off")))
}

/// `ENOMOTO_MIP_TAINTSOL` (既定は入、`=0`・`off` で前の形。P58 1T・lcgproof 1T・P58 4T で中立、HEAD5 経由の利用者の方針
/// 「守りの遅れを正しさを保って取り戻す直しは、中立なら入れる」、2026-12-13): 連続列のない問題で、根から始めた探索役が打ち切りを締めない解の葉
/// (点が全部決まり、目的値が上限 `u` 以上) に着いたら、良い解がないと示せた葉 (`bounded_leaf`) として扱う。目的の伝播は `≤ u` で
/// 等号の点を通すので、上限ちょうどの解が多い問題 (30n20b8: 根の LCG で目的値 706 の解に 1878 回着いた) では、これまで葉ごとに
/// 探索役が tainted になり、閉じたを捨てる守り ([`super::lcgprimal::taint_guard`]) で木の終わりが遅れていた (1T 62 → 162 秒)。
/// その点は上限より良くないので、決定の否定は上限の下で大域的に正しい (後の上限は締まるだけ)
pub(crate) fn taint_sol() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| !matches!(env_str!("ENOMOTO_MIP_TAINTSOL"), Some("0") | Some("off")))
}

/// 試作 `ENOMOTO_MIP_TAINTREOPEN=1` (既定は切、analysis/comp07_20261225): tainted のまま閉じた (呼び手が「閉じた」を捨てる) 探索役を、次の呼び出しの
/// 頭で、tainted になる前に学んだ大域の節だけの溜めから開き直す。前の開き直しから新しい節が増えていなければ、同じ探索のくり返しになるので開かない
pub(crate) fn taint_reopen() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_TAINTREOPEN").is_some_and(|v| v != "0" && v != "off") && super::lcgprimal::taint_guard())
}

/// `ENOMOTO_MIP_TAINTANA` (既定は入、`=0`・`off` で前の形、analysis/comp07_20261225): 衝突の解析が節を返さなかった (長さの上限を越えたなど) とき、代わりに
/// 学ぶ決定全部の否定を、根から始めた探索役では大域的に正しい節として扱う (tainted にしない)。
/// 値に `k` があれば、その否定の節は探索役の中 (後戻りと証明) だけで使い、木へは渡さない ([`taint_ana_keep`]。HEAD5 の案)
pub(crate) fn taint_ana() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| !matches!(env_str!("ENOMOTO_MIP_TAINTANA"), Some("0") | Some("off")))
}

/// [`taint_ana`] の値の `k`: 決定全部の否定の節を木へ渡さない
fn taint_ana_keep() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| taint_ana() && env_str!("ENOMOTO_MIP_TAINTANA").is_some_and(|v| v.contains('k')))
}

/// [`taint_ana`] の値の `b` (試作、既定は切。analysis/comp07_20261225 の 18 節の切り分け): 探索役が決定全部の否定を大域の節とした後は、その節が木で効いた分の
/// 重みの減りを LCG の成果に数えない (1T では LCG の成果を全部数えない。役の配分を切のときと同じにする。切では、そこで tainted になって以後の節は木に渡らない)
pub(crate) fn taint_ana_noshare() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| taint_ana() && env_str!("ENOMOTO_MIP_TAINTANA").is_some_and(|v| v.contains('b')))
}

/// 数え (解き方は変えない): 衝突の解析が節を返さず決定全部の否定を学んだ回数 (プロセスの全部の探索役)
/// [大域の節とした, 局所の節とした (そこで tainted になった), 局所の節とした (もう tainted だった)]
pub(crate) static NEG_COUNT: [std::sync::atomic::AtomicU64; 3] = [const { std::sync::atomic::AtomicU64::new(0) }; 3];

/// `ENOMOTO_T_LCG_LEAF_OPEN` (既定 1、0 で前の形): 打ち切り値に届かない点・受け取られなかった解の葉を、良い解がない葉とみなさない。
/// 葉の LP の最適点が行の絶対値の確かめに通らないと、始めの連続列の値のままの (最適でない) 点が解として返ることがあり、その目的値が
/// 打ち切り値以上でも、同じ整数の組にもっと良い点が残る。前はこれを数えずに [`End::Closed`] を返し、最適な組を捨てていた
/// (analysis/widecoef_20261224 の 42 節)
pub(crate) fn leaf_open() -> bool {
    tunable!("ENOMOTO_T_LCG_LEAF_OPEN", 1u32, u32) != 0
}

/// 葉 (整数列が全部決まった) の確かめの答え ([`search`] の `leaf`)
pub enum Leaf {
    /// 実行可能な解 (元の問題の列の数の値)
    Feasible(Vec<f64>),
    /// 整数を固めると実行不能、または打ち切りより悪い (葉の LP で示した。木が LP の下界でノードを刈るのと同じ確かさ)。
    /// 証明の行 `Σ coefs x <= rhs` (今の境界で破れている) があれば添え、そこから解析する。なければ決定の否定を学ぶ
    /// (探索役が根から始めたもの ([`Engine::new`] の `root`) なら大域的に正しい節)
    Infeasible(Option<(Vec<(usize, f64)>, f64)>),
    /// 確かめられなかった
    Unknown,
    /// 試作 `ENOMOTO_MIP_PRELCG` の口 (段 2 の準備): 葉の LP を待ち行列に出し、答えを待つ (番号はその LP の通し番号)。
    /// 段 2 では、決定を全部打ち消す仮の節を足して先へ進み、仮の節とそれから学んだ節には頼る LP の番号を持たせ、答えが出るまで外に出さず
    /// 閉じない (答えが出たら強い節か解に置き換える)。段 1 では [`Leaf::Unknown`] と同じに扱う (以後は閉じず、学ぶ節も外に出さない)
    Pending(u64),
}

/// 決定の列の山 (MiniSat の order heap): 活動度の大きい順 (同じなら番号の小さい順) の二分ヒープ。
/// 決定のたびに全部の列を走査する (O(列数)) 代わりに O(log 列数) で選ぶ。選ぶ列は走査と同じ (活動度の最大、同じなら番号の最小)。
/// 固定された列は取り出すときに外し (遅れて外す)、後戻りで固定が外れた列は入れ直す ([`VarHeap::insert`])
#[derive(Default)]
struct VarHeap {
    heap: Vec<usize>,
    /// 列ごとの山の中の位置 (`usize::MAX` なら山の外)
    pos: Vec<usize>,
}

impl VarHeap {
    fn new(p: &MipProblem, act: &[f64]) -> Self {
        let mut h = VarHeap { heap: Vec::new(), pos: vec![usize::MAX; p.n] };
        for j in 0..p.n {
            if p.is_int[j] {
                h.insert(j, act);
            }
        }
        h
    }
    /// a が b より前 (活動度が大きい、同じなら番号が小さい)
    fn before(a: usize, b: usize, act: &[f64]) -> bool {
        act[a] > act[b] || (act[a] == act[b] && a < b)
    }
    fn grow(&mut self, n: usize) {
        if self.pos.len() < n {
            self.pos.resize(n, usize::MAX);
        }
    }
    fn insert(&mut self, j: usize, act: &[f64]) {
        if self.pos[j] != usize::MAX {
            return;
        }
        self.pos[j] = self.heap.len();
        self.heap.push(j);
        self.up(self.heap.len() - 1, act);
    }
    /// 列 `j` の活動度が増えた
    fn increased(&mut self, j: usize, act: &[f64]) {
        if let Some(&i) = self.pos.get(j).filter(|&&i| i != usize::MAX) {
            self.up(i, act);
        }
    }
    fn top(&self) -> Option<usize> {
        self.heap.first().copied()
    }
    fn pop(&mut self, act: &[f64]) {
        let Some(j) = self.heap.first().copied() else { return };
        let last = self.heap.pop().unwrap();
        self.pos[j] = usize::MAX;
        if last != j {
            self.heap[0] = last;
            self.pos[last] = 0;
            self.down(0, act);
        }
    }
    fn up(&mut self, mut i: usize, act: &[f64]) {
        let j = self.heap[i];
        while i > 0 {
            let par = (i - 1) / 2;
            if !Self::before(j, self.heap[par], act) {
                break;
            }
            self.heap[i] = self.heap[par];
            self.pos[self.heap[i]] = i;
            i = par;
        }
        self.heap[i] = j;
        self.pos[j] = i;
    }
    fn down(&mut self, mut i: usize, act: &[f64]) {
        let j = self.heap[i];
        let n = self.heap.len();
        loop {
            let l = 2 * i + 1;
            if l >= n {
                break;
            }
            let r = l + 1;
            let c = if r < n && Self::before(self.heap[r], self.heap[l], act) { r } else { l };
            if !Self::before(self.heap[c], j, act) {
                break;
            }
            self.heap[i] = self.heap[c];
            self.pos[self.heap[i]] = i;
            i = c;
        }
        self.heap[i] = j;
        self.pos[j] = i;
    }
}

/// 位置 `target` まで戻す前に、そこから後に変わった整数列を決定の列の山に入れ直す (固定が外れる列を戻す)
fn heap_reinsert(heap: &mut VarHeap, p: &MipProblem, d: &Domain, target: usize, act: &[f64]) {
    for (j, _, _) in d.changes_since(target) {
        if p.is_int[j] {
            heap.insert(j, act);
        }
    }
}

/// 仮定つきの探索 ([`Engine::solve_under`]、core の段 0) の結果
#[derive(Debug, Clone, PartialEq)]
pub enum Under {
    /// 仮定を全部満たす解 (打ち切り値より良い。呼び出し側の `on_solution` にも渡した)
    Sat(Vec<f64>),
    /// 仮定の部分集合 `core` は (探索役の始めの定義域で) 同時には成り立たない。`cutoff` は頼った打ち切り値 (目的の伝播を使ったなら
    /// その値。`None` なら打ち切り値によらない)。`core` が空なら、仮定なしで閉じた (打ち切り値より良い解がない)
    Unsat { core: Vec<Lit>, cutoff: Option<f64> },
    /// 予算 (手間・期限・止める合図) で止まった。状態は残り、続きから回せる
    Budget,
    /// 試作 `LCGNODE` の cube の形 ([`Engine::set_cube_rule`]): 整数列を全部決めた葉を確かめられなかった。その枝を諦める節
    /// (ノードの中だけで正しい) を足す代わりに、仮定の後の決定の前の部分 (cube、決定の文字の並び) を返して止める。
    /// 呼び出し側は、ノードを cube と、その否定の分け (¬l1、l1∧¬l2、…) の分枝の列に分けて木に返す
    Cube(Vec<Lit>),
}

/// 探索の結果
pub struct Out {
    pub end: End,
    /// 学んだ節のうち、大域的に正しいもの (解析で作ったもの。木の衝突のプールに入れてよい)
    pub learned: Vec<Vec<Lit>>,
    pub conflicts: u64,
    pub decisions: u64,
    pub restarts: u64,
    pub solutions: u64,
    /// 葉の確かめを諦めた回数 (1 以上なら閉じない)
    pub unknown_leaves: u64,
    /// 葉の LP の証明の行から解析した回数
    pub proof_leaves: u64,
    /// 途中の段の LP ([`Host::node_lp`]) の証明の行から解析した回数
    pub node_lp_proofs: u64,
    /// ノードの中だけで正しい節 (決定の否定) を足した回数: 解析で節ができなかった、打ち切りが締まらない・確かめられない葉
    pub local_anal: u64,
    pub local_leaf: u64,
    /// 期限を見る間隔 (1 周) の最大の秒 (期限を越える幅の目安)
    pub max_step: f64,
    /// 伝播の途中で止める合図・期限により止めた回数
    pub prop_halts: u64,
    /// 試作 `LCGSYM` ([`Engine::set_symmetry`]): [約束で締めた境界, 約束の矛盾, 印付きで学んだ節, 足した写しの節, π の長さ,
    /// 写しの節で締めた境界, 写しの節の矛盾]。写しの節は約束の伝播が止まった後にだけ伝播するので、最後の 2 つは約束では刈れなかった分
    /// [7] 二本立ての 2 回目の解析の数、[8] その秒 (µs)、[9] 衝突の解析 (1 回目) の秒 (µs)、
    /// [10] 約束の伝播の秒 (µs)、[11] 写しの節の伝播の秒 (µs)、[12] 写しの節を作る秒 (µs)、[13] 写しの節のうち LCG の締め付け・矛盾に
    /// 一度でも使われた本数 (この呼び出しで)、[14] この呼び出し全体の秒 (µs)
    pub sym: [u64; 15],
    /// 試作 `LCGSYM` の `i`: 学んだ節を写した節のうち木に渡すもの (`learned` とは別。木で効いた数を分けて数えるため)
    pub learned_img: Vec<Vec<Lit>>,
    /// 試作 `LCGFJ` ([`Engine::set_fj01`]): [0-1 列を全部決め切った点に着いた数, 残りを探した数 ([`Host::search01`]), そこで出た解の数,
    /// 探した秒 (µs)]
    pub fj: [u64; 4],
    /// `learned` の節ごとの LBD (学んだときの、文字の決定の段の種類の数。0 の段は数えない、最小 1)。試作 `ENOMOTO_MIP_TPOOL` で木のプールに渡す
    pub learned_lbd: Vec<u32>,
}

impl Out {
    /// 何もしなかった回の結果 (終わり方 `end`)
    pub fn empty(end: End) -> Self {
        Out { end, learned: Vec::new(), conflicts: 0, decisions: 0, restarts: 0, solutions: 0, unknown_leaves: 0, proof_leaves: 0, node_lp_proofs: 0, local_anal: 0, local_leaf: 0, max_step: 0.0, prop_halts: 0, sym: [0; 15], learned_img: Vec::new(), fj: [0; 4], learned_lbd: Vec::new() }
    }

    /// 続けて回した `o` を足す (節・数。終わり方は `o` のもの)
    pub fn absorb(&mut self, o: Out) {
        self.end = o.end;
        self.learned.extend(o.learned);
        self.learned_img.extend(o.learned_img);
        self.learned_lbd.extend(o.learned_lbd);
        self.conflicts += o.conflicts;
        self.decisions += o.decisions;
        self.restarts += o.restarts;
        self.solutions += o.solutions;
        self.unknown_leaves += o.unknown_leaves;
        self.proof_leaves += o.proof_leaves;
        self.local_anal += o.local_anal;
        self.local_leaf += o.local_leaf;
        self.max_step = self.max_step.max(o.max_step);
    }
}

/// [`Engine::probe_sweep`] の作業の置き場。呼び手は列を 256 本ずつに分けて呼ぶので、呼ぶたびに列の数だけの配列を作り直すと、
/// 列の多い問題 (supportcase19: 131 万列、5122 回) で探りの 41.6 秒のうち約 37 秒がゼロ埋めと写しになっていた
/// (analysis/prespeed_20261224 の 4 節)
#[derive(Default)]
struct ProbeScratch {
    /// 列ごとの印 (`stamp` と同じ値の列だけ有効) と、x_j = 1 の側の境界 (印の有効な列だけ読む)
    marks: Vec<u32>,
    side_b: Vec<(f64, f64)>,
    stamp: u32,
    /// 前の呼び出しの終わりの根の境界 (下限, 上限) と、そのうち探索役の始め (`Engine::base`) から変わっていた列。
    /// 始めを置き直したら捨てる ([`Engine::reset_domain`] など)
    root: Option<(Vec<f64>, Vec<f64>)>,
    root_cols: Vec<usize>,
}

/// 試作 `ENOMOTO_MIP_PRELCG` の手 [`Engine::probe_sweep`] の結果 (呼び出しをまたいで足す)
#[derive(Default, Debug, Clone)]
pub struct ProbeOut {
    /// 長さ 1 の衝突 (成り立たない境界の文字)。失敗リテラルと両側に共通の境界
    pub units: Vec<Lit>,
    /// 衝突の組 (0-1 列の文字 `2j` = x_j、`2j + 1` = 1 − x_j。同時に 1 にならない。[`MipProblem::conflict_edges`] と同じ形)
    pub edges: Vec<(u32, u32)>,
    /// 同値な 0-1 列 (j, k, 否定か): 否定なら x_k = 1 − x_j、でなければ x_k = x_j
    pub equiv: Vec<(usize, usize, bool)>,
    /// 調べた列の数
    pub probed: usize,
    /// 使った手間
    pub ticks: f64,
    /// 問題に解がないと分かった
    pub infeasible: bool,
    /// [`Engine::probe_full`] のとき: 連続列の両側に共通の境界 (列, 下限, 上限)。前処理の縮約 (大域の境界) として返す
    pub cont: Vec<(usize, f64, f64)>,
    /// [`Engine::probe_full`] のとき: 片側の含意 (j, v, k, 上限か, 値): x_j = v なら列 k (一般整数・連続) の境界がその値に締まる
    /// ([`super::problem::MipProblem::implied_bounds`] と同じ形)
    pub implied: Vec<(u32, bool, u32, bool, f64)>,
    /// [`Engine::probe_full`] のとき: 最後の呼び出しの終わりの根の境界 (見つけた長さ 1 の衝突と組で伝播した後。下限, 上限)。
    /// 呼び手 (`lcg_probe`) が終わりに [`Engine::take_probe_root`] から入れる
    pub root: Option<(Vec<f64>, Vec<f64>)>,
    /// 診断 (`probe_full`): 壁時計の秒の内訳 [両側の伝播の 1 段目, 2 段目 (細かい締め), 列挙, 呼び出し全体]
    pub secs: [f64; 4],
}

/// 診断 `ENOMOTO_MIP_DETTRACE` (既定では使わない): LCG の衝突ごとの指紋を stderr に出す (前処理の LCG の葉の LP の前後の手間も [`super::prelcg`] で出す)
pub(crate) fn dettrace() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_DETTRACE").is_some())
}

/// 探索の入力
/// `ENOMOTO_MIP_LCGTKX` (既定は入、`0`・`off` で前の形): どの LCG の探索でも、前は数えなかった仕事 (衝突解析・説明・節の足し・
/// rewatch など) を手間に数える ([`Engine::run_under`]、analysis/worse_primal_20261211 §7)
/// 含意の組 (a, b) (a ≤ b の文字の番号) を [`Engine`] の `impl_seen` の鍵 (`u64`) にする
#[inline]
fn pair_key(a: u32, b: u32) -> u64 {
    ((a as u64) << 32) | b as u64
}

pub(crate) fn lcgtkx() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| !env_str!("ENOMOTO_MIP_LCGTKX").is_some_and(|v| matches!(v, "0" | "off")))
}

/// 試作の診断 `ENOMOTO_MIP_PRELCG_KNUTH=k` (analysis/worse_primal_20261211 7.8 節、HEAD5 の依頼): PRELCG の主の探索役で、再スタートごとと
/// 回の終わりに、今の節の集まり (元の行・学んだ節・目的の打ち切り) の上でランダムな決定 + 伝播の潜りを k 本回し、Knuth の見積もりで
/// 残りの探索木の大きさを出す。潜りは定義域と節の溜めの写しで回し、乱数は本体と別の種、手間は数えずに戻す (既定の道筋と本体の状態を変えない)
pub(crate) fn knuth_k() -> usize {
    static V: std::sync::OnceLock<usize> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_PRELCG_KNUTH").and_then(|v| v.parse().ok()).unwrap_or(0))
}

thread_local! {
    /// [`knuth_k`]: PRELCG の主の探索役の呼び出しの間だけ立てる (ほかの LCG の呼び出しでは潜らない)
    pub(crate) static KNUTH_ON: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    static KNUTH_RNG: std::cell::Cell<u64> = const { std::cell::Cell::new(0x9e37_79b9_7f4a_7c15) };
}

/// [`knuth_k`] の潜り。戻り値は (log2 R、行き止まりで終わった潜りの割合、潜りの手間、潜りの深さの平均)。R は潜りごとの 2^(決定の数) の平均
/// (2 分木の葉の数の Knuth の見積もり。矛盾した子は葉)。決定は乱数で選んだ未固定の整数列を、0-1 なら乱数の値に、一般の整数なら
/// 範囲の中ほどで乱数の側に締める
pub(crate) fn knuth_dives(p: &MipProblem, d0: &Domain, base: usize, pool0: &LitConflictPool, obj: &[(usize, f64)], u: f64, k: usize) -> (f64, f64, f64, f64) {
    let snap = crate::ticks::snap();
    let t0 = crate::ticks::total();
    let mut rng = KNUTH_RNG.with(|r| r.get());
    let mut next = |m: usize| -> usize {
        rng ^= rng << 13;
        rng ^= rng >> 7;
        rng ^= rng << 17;
        ((rng >> 11) % m as u64) as usize
    };
    let mut d = d0.clone();
    d.backtrack_to(p, base);
    d.infeasible = false;
    d.conflict = None;
    let mut pool = pool0.clone();
    let ints: Vec<usize> = (0..p.n).filter(|&j| p.is_int[j]).collect();
    // 固定点まで伝播する。矛盾なら false
    let fix = |d: &mut Domain, pool: &mut LitConflictPool, from: usize| -> bool {
        let mut pos = from;
        loop {
            let s0 = d.stack_len();
            d.set_external(false);
            let wc0 = super::domain::work_cuts();
            if d.propagate_stop(p, &mut || false) != Some(true) {
                return false;
            }
            // 見積もりだけなので、固定点の手前で次の決定へ進んでよい
            if d.creeping(p, s0, wc0, "size estimate") {
                return true;
            }
            if u.is_finite() && !obj.is_empty() {
                let cf = d.cont_step();
                if matches!(d.tighten_le_row(p, obj.iter().copied(), u, cf, false, |_| {}), LeRowTighten::Infeasible) {
                    return false;
                }
                d.set_external(false);
                if d.infeasible {
                    return false;
                }
            }
            if pool.propagate_tag(p, d, pos.min(s0), None).is_err() {
                d.set_external(false);
                return false;
            }
            d.set_external(false);
            pos = s0;
            if d.infeasible {
                return false;
            }
            if d.stack_len() == s0 {
                return true;
            }
        }
    };
    let mut logs: Vec<f64> = Vec::with_capacity(k);
    let mut dead = 0usize;
    let root_ok = fix(&mut d, &mut pool, base);
    for _ in 0..k {
        if !root_ok {
            logs.push(0.0);
            dead += 1;
            continue;
        }
        let s_root = d.stack_len();
        let mut depth = 0usize;
        loop {
            let open: Vec<usize> = ints.iter().copied().filter(|&j| d.lo[j] < d.up[j]).collect();
            if open.is_empty() {
                break;
            }
            let j = open[next(open.len())];
            let s0 = d.stack_len();
            d.set_external(false);
            let side = next(2) == 0;
            if d.up[j] - d.lo[j] <= 1.0 {
                let _ = if side { d.tighten_upper(p, j, d.lo[j]) } else { d.tighten_lower(p, j, d.up[j]) };
            } else {
                let mid = ((d.lo[j] + d.up[j]) * 0.5).floor();
                let _ = if side { d.tighten_upper(p, j, mid) } else { d.tighten_lower(p, j, mid + 1.0) };
            }
            depth += 1;
            if d.infeasible || !fix(&mut d, &mut pool, s0) {
                dead += 1;
                break;
            }
        }
        logs.push(depth as f64);
        d.backtrack_to(p, s_root);
        d.infeasible = false;
        d.conflict = None;
    }
    KNUTH_RNG.with(|r| r.set(rng));
    let m = logs.iter().cloned().fold(0.0f64, f64::max);
    let log2r = m + (logs.iter().map(|&l| (l - m).exp2()).sum::<f64>() / k.max(1) as f64).log2();
    let ticks = crate::ticks::total() - t0;
    crate::ticks::restore(&snap);
    (log2r, dead as f64 / k.max(1) as f64, ticks, logs.iter().sum::<f64>() / k.max(1) as f64)
}

/// 診断 `ENOMOTO_MIP_LCGTK_DIAG=2` ([`Engine::run_under`])
fn lcgtk_diag2() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_LCGTK_DIAG").is_some_and(|v| v == "2"))
}

thread_local! {
    /// 試作 `ENOMOTO_MIP_PRELCG` の前処理の LCG の間だけ立てる ([`super::prelcg`]): 打ち切り値の目的の行の締め (伝播の周ごとに目的の項の数だけ読む)
    /// を手間に数える。数えないと、目的の項の多い問題 (nw04: 4.6 万) で手間の予算が壁時計に追いつかない (analysis/prelcg_20261206 の 11 節)。
    /// 他の呼び手 (根・木) の手間は変えない
    pub(crate) static COUNT_OBJ_ROW: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// 試作 `ENOMOTO_MIP_PRELCG` の `E` (深さ k の試行の手、[`super::prelcg`] が立てる。0 なら使わない): 仮定のない探索で、決定が k 個置かれて
    /// 矛盾がなければ、根 (写しの始め) まで戻して次の試行に移る (矛盾すれば普段どおり解析して節を学び、続ける)。
    /// 試行の最初の決定は、まだ最初に試していない列を活動度の順に選ぶ ([`TRIED_FIRST`]。一巡したら始めから)
    pub(crate) static DEPTH_CAP: std::cell::Cell<usize> = const { std::cell::Cell::new(0) };
    /// `E`: 試行の最初の決定に使った列 (列の数が変わったら作り直す)
    pub(crate) static TRIED_FIRST: std::cell::RefCell<Vec<bool>> = const { std::cell::RefCell::new(Vec::new()) };
    /// `E`: 矛盾なく深さ k に着いて戻した試行の数 (診断用)
    pub(crate) static DEPTH_TRIALS: std::cell::Cell<u64> = const { std::cell::Cell::new(0) };
}

pub struct Params<'a> {
    /// 手間の予算 ([`crate::ticks::total`] の増え)
    pub budget_ticks: f64,
    /// 壁時計の期限 (手間の予算と早い方で止める。時間の上限を守るため)
    pub deadline: Option<std::time::Instant>,
    /// 学ぶ節の長さの上限 (木の解析と同じ)
    pub max_len: usize,
    /// 目的の列 (係数 0 でないもの)
    pub obj: &'a [(usize, f64)],
    /// 列ごとの好む値 (phase の初め)
    pub phase: Vec<f64>,
    /// 止める合図 (副の流れが前処理の終わりで止めるため。期限と同じく毎周見る: 大きな問題では 1 周 (伝播の固定点) が長く、
    /// 64 周ごとでは期限を十数秒越えた。neos-3555904-turama 1T の `HYBRID=etg` で 78.9 秒、analysis/lcg_20261202 10 節)
    pub stop: Option<&'a std::sync::atomic::AtomicBool>,
    /// この回数の再スタートで止める (腕の最初の 1 回を探索の自然な単位 = Luby の 1 区切りにするため。`u64::MAX` で止めない)
    pub max_restarts: u64,
}

/// Luby 列の i 番目 (1 から)
fn luby(mut i: u64) -> u64 {
    loop {
        let mut k = 1u32;
        while (1u64 << k) - 1 < i {
            k += 1;
        }
        if (1u64 << k) - 1 == i {
            return 1u64 << (k - 1);
        }
        i -= (1u64 << (k - 1)) - 1;
    }
}

/// 探索役を呼ぶ側 (木の求解) への問い合わせ
pub trait Host {
    /// 今の打ち切り値 (定数項を除いた目的の上界、`c x <= limit`。なければ +inf)
    fn limit(&self) -> f64;
    /// 見つけた解を渡す (暫定解にするかは呼び出し側が決める)
    fn on_solution(&mut self, x: &[f64]);
    /// 直前の [`Self::on_solution`] の解を受け取らずに捨てたか (その葉にはまだ良い解が残りうる)。後で受け取る形なら偽
    fn dropped(&self) -> bool {
        false
    }
    /// 学んだ節の長さを知らせる (試作 `ENOMOTO_MIP_LCGSEGFRUIT`、既定は何もしない)
    fn on_learn(&mut self, _len: usize) {}
    /// 連続列のある葉 (整数列が全部決まった定義域) の確かめ
    fn leaf(&mut self, d: &Domain) -> Leaf;
    /// 直前の [`Self::leaf`] が、LP の手間の上限で止まって答えを出せなかったか (`ENOMOTO_MIP_LCGLEAFCAP`、既定)。真なら、探索役はその葉を確かめられない葉に
    /// 数えず (数えると以後は閉じられない)、予算切れと同じにこの回を終える
    fn leaf_cut(&mut self) -> bool {
        false
    }
    /// 試作 `LCGFJ`: 0-1 列が全部決まった定義域 `d` (0-1 でない整数列・連続列は残る) で、残りの列を局所探索で探す (秒の上限 `cap`)。
    /// 見つけた実行可能解を返す。探すだけで、見つからなくても何も示さない
    fn search01(&mut self, _d: &Domain, _cap: f64) -> Option<Vec<f64>> {
        None
    }
    /// 試作 `ENOMOTO_MIP_PRELCG` の `M` (probefuse の (ii)「lpprobe の後の LP の手」、既定は何もしない): 伝播が矛盾なく終わった途中の段
    /// (決定が 1 つ以上) の定義域 `d` で LP を解き、実行不能・打ち切り以上なら証明の行を返す ([`Leaf::Infeasible`] の `Some`。今の境界で破れている)。
    /// `conflicts` はこの呼び出しの探索の矛盾の数 (呼び手が LP の手と探索の手の成果 ÷ 手間を比べるのに使う)。ほかは何もしない
    fn node_lp(&mut self, _d: &Domain, _conflicts: u64) -> Leaf {
        Leaf::Unknown
    }
}

/// 探索の状態 (呼ぶたびに予算の分だけ続きから回す。学んだ節・活動度・phase を持ち続ける)
pub struct Engine {
    /// プロービングの融合の段 2 (親の方針 2026-12-08): [`Engine::probe_sweep`] で、出した衝突の組を長さ 2 の節として溜めに入れて後の列の
    /// 伝播に使い、連続列の両側に共通の境界 ([`ProbeOut::cont`]) と、相手が一般整数・連続列の片側の含意 ([`ProbeOut::implied`]) も出す
    pub probe_full: bool,
    /// 診断 `ENOMOTO_MIP_DIAG_CARRY` ([`super::carrydiag`])
    pub(crate) cdiag: Option<Box<super::carrydiag::Eng>>,
    /// `probe_full`: 次の [`Self::probe_sweep`] の始めに、短い 0-1 行の解を全部並べる列挙 (普通のプロービングの列挙の前処理
    /// `enumerate_rows` と同じ手) を 1 回回す (呼ぶ側が巡ごとに立てる。回したら下ろす)
    pub probe_enum: bool,
    /// `probe_enum` の列挙の葉で解を捨てる学んだ節 (段 3 の `P`: 前処理の LCG が学んだ大域的に正しい節。[`super::prelcg::learned_for_enum`])
    pub enum_clauses: Vec<Vec<Lit>>,
    /// `probe_full`: 普通のプロービングと同じ手間の上限 ([`ProbeCap`])。`None` なら上限なし
    pub probe_cap: Option<ProbeCap>,
    /// `probe_full`: プロービングの手が見つけた長さ 1 の衝突 (次の呼び出しの始めに当てる)
    probe_units: Vec<Lit>,
    /// [`Self::probe_sweep`] の作業の置き場 (呼び出しをまたいで使い回す。[`ProbeScratch`])
    probe_scratch: ProbeScratch,
    /// `probe_full`: 見つけた連続列の両側に共通の境界 (列, 下限, 上限)。呼び出しの始めに当て直す
    probe_cont: Vec<(usize, f64, f64)>,
    /// [`Self::add_conflict_pairs`]・`probe_full` のプロービングの手が定義域の含意の表に入れた組
    impl_edges: Vec<(u32, u32)>,
    /// 含意の組 (小さい文字, 大きい文字) を 1 つの `u64` (上位 32 ビットに小さい方) に詰めた印 (挿入と問い合わせだけで、回さない)。
    /// 前は `(u32, u32)` を SipHash にかけていて、doon の前処理の 26% がそれだった (analysis/dynparam_20261223/tickleak.md)
    impl_seen: crate::fixhash::U64Set,
    d: Option<Domain>,
    base: usize,
    pool: LitConflictPool,
    table: Vec<TRow>,
    decs: Vec<(usize, usize)>,
    act: Vec<f64>,
    /// 決定の列の山 ([`VarHeap`])
    heap: VarHeap,
    inc: f64,
    /// 数え `ENOMOTO_MIP_DYNCOUNT` ([`super::dyncount_branch`]): 減衰 0.95 を 0.975・0.9 にした活動度の影 (増分, 活動度) と決定の番号
    dcb_act: Option<Box<([(f64, Vec<f64>); 2], u64)>>,
    phase: Vec<f64>,
    has_cont: bool,
    prop_pos: usize,
    tainted: bool,
    /// [`taint_ana`]: 決定全部の否定を大域の節としたことがあるか (切なら、そこで tainted になっていた)
    neg_global: bool,
    /// 診断: 最初に tainted にした元 (0 なし・1 答えの出ない LP・2 局所の解析・3 確かめられない葉・4 打ち切りを締めない解の葉・5 根からでない探索役の葉)
    taint_from: u8,
    /// 試作 `ENOMOTO_MIP_TAINTREOPEN` ([`taint_reopen`]): tainted になる前に学んだ大域の節 (新しい方から [`pool_cap`] 本まで) とその鍵、
    /// 前に開き直してから足した数
    valid: std::collections::VecDeque<Vec<Lit>>,
    valid_seen: crate::fixhash::HashSet<u64>,
    valid_new: u64,
    restart_i: u64,
    next_restart: u64,
    /// 再スタートの間隔の単位 (衝突の数、Luby 列に掛ける。既定 100。試作 PRELCG の `N` の補助の探索役で変える)
    restart_unit: u64,
    /// 通算の衝突の数 (再スタートの間隔に使う)
    conflicts: u64,
    /// 通算の確かめられない葉の数 (1 以上なら閉じない)
    unknown_leaves: u64,
    /// 閉じた (以後は呼んでも何もしない)
    closed: bool,
    /// 根の定義域から始めた (決定の否定が大域的に正しいことがある。[`Leaf::Infeasible`])
    root: bool,
    /// 呼び出し側の打ち切り値と別に置く打ち切り値 ([`Self::set_cutoff`]、締めるだけ)。目的の伝播は `host.limit()` との小さい方で行う
    cutoff: f64,
    /// 前の呼び出しが仮定つきだった (次の呼び出しの始めに写しの始めまで戻す)
    under: bool,
    /// 仮定つきの探索で、仮定を全部置いて伝播が固定点に着いた (自由な決定の前の) ときの、始めの定義域から締まった列の境界
    /// (列, 下限, 上限)。仮定・学んだ節 (大域的に正しい)・打ち切り値だけから出るので、仮定のノードの部分木で成り立つ (試作 `LCGNODE`)。
    /// 後戻りで仮定の段より下に戻るたびに取り直す (後の方が学んだ節の分だけ強い)
    under_snap: Option<Vec<(usize, f64, f64)>>,
    /// 試作 `LCGNODE` の cube の形 (0 = 使わない、1 = 案 a、2 = 案 b。[`Engine::set_cube_rule`])
    cube_rule: u8,
    /// 試作 `LCGFJ` ([`Engine::set_fj01`]): 0 = 使わない、1 = 0-1 列を先に決める、2 = それに加えて 0-1 列を決め切った点で残りを探す
    fj01: u8,
    /// 試作 `LCGFJ`: 前に残りを探してから LCG が探索に使った秒 (呼び出しをまたいで足す。次に探す秒の上限)
    fj_credit: f64,
    /// 目的の伝播を使ったことがある (学んだ節が打ち切り値に頼りうる)
    obj_dep: bool,
    /// 試作 `ENOMOTO_MIP_LCGSHARE` の `p` ([`Engine::set_rows`]): 木から受け取った行 `Σ a x <= 右辺` (係数, 定数, 目的の証明か)。
    /// 目的の証明の右辺は (打ち切り値 − 定数)、ほかは定数。伝播の輪で、境界の変わった列を含む行だけ締める
    rows: std::sync::Arc<Vec<(Vec<(usize, f64)>, f64, bool)>>,
    /// 列ごとの、その列を含む `rows` の番号
    row_cols: std::sync::Arc<Vec<Vec<u32>>>,
    /// 次の伝播で `rows` を全部調べる (置き直した直後)
    rows_all: bool,
    /// 試作 `ENOMOTO_MIP_LCGSHARE`: 木から受け取った行が [矛盾 (刈った), 境界を締めた数] に使われた回数
    pub row_stats: [u64; 2],
    /// 診断 `ENOMOTO_MIP_LCGSHARE_DIAG`: 目的と打ち切りの行の伝播が [矛盾した回数, 境界を締めた数]
    pub obj_stats: [u64; 2],
    /// 診断 `ENOMOTO_MIP_LCGPROOF`: 矛盾したときの決定の深さ [和, 回数, 最大] (数えるだけで道筋は変えない)
    pub dep_stats: [u64; 3],
    /// 試作 `LCGSYM` の対称性 ([`SymLex`]、[`Engine::set_symmetry`])。なければ使わない
    sym: Option<Box<SymLex>>,
    /// 試作 `LCGSYM`: 印付きの学んだ節 (約束に頼る。探索役の中だけで使い、木には渡さない)
    spool: LitConflictPool,
    /// 試作 `LCGSYM` の `i`: 学んだ節を生成元で写した節 (大域的に正しい)。約束の伝播が止まった後にだけ伝播する
    ipool: LitConflictPool,
    /// 試作 `ENOMOTO_MIP_LCGTHREAD` の `q` ([`Engine::set_leaf_queue`]): 答え待ちの葉 ([`Leaf::Pending`]) を段 2 の形で扱う
    leafq: bool,
    /// 試作 `ENOMOTO_MIP_LCGPRIMAL` の `p` ([`Engine::set_primal`]): 打ち切り値がない (暫定解がない) 間、解探しの形で決める。
    /// 矛盾したときの記録 (写しの始めからの変更) が今までで一番長ければ、そのときの整数列の値を `tgt` に覚え (CaDiCaL の target phase の形)、
    /// 再スタートのたびに phase をそれに戻す (phase の初めは呼ぶ側の LP 解)
    primal: bool,
    /// 試作 `ENOMOTO_MIP_LCGPRIMAL` の `c` (腕 3、[`Engine::set_assume_only`]): 仮定つきの呼び出しで、仮定を全部置いて伝播が固定点に着いたら
    /// (自由な決定の前で) 止める (伝播だけ。仮定の下の境界を [`Engine::take_under_bounds`] で取れる)
    assume_only: bool,
    /// 連続列の仮定 `x ≤ v` は、下限が `v` に届いたら破れたとみなす ([`super::rowprobe`])。否定の文字 `x ≥ v` は点 `x = v` を残すので、
    /// 立てないと同じ矛盾を予算いっぱい繰り返す。このときの核の意味は「仮定の内側 (`x < v`) に解がない」
    cont_open: bool,
    /// 学ぶ節を、短くなるときは決定だけの切り口に替える (core2 の仮定つきの探索だけ、[`Engine::set_dec_cut`])
    dec_cut: bool,
    /// 替えた数と、その前後の長さの和、解析した節の数
    pub dec_cut_n: [u64; 4],
    /// `b`・`c`: 打ち切り値がない間、`primal_frac` だけを数える (値の選び方は変えない。[`Engine::set_track_frac`])
    track_frac: bool,
    tgt: Vec<f64>,
    tgt_len: usize,
    /// `p`: 矛盾なく決めきれた整数列の割合の最大 (今までの `tgt` のときの、固定された整数列の数 / 整数列の数)。解が出たら 1
    pub primal_frac: f64,
    /// `q`: 出した答え待ちの番号の最大と、答えが全部揃って本物になった番号 (これ以下は全部答えた)
    issued: u64,
    confirmed: u64,
    /// `q`: 外に出すのを待っている学んだ節 (頼りうる番号の最大, 節)。番号は、その節を学んだ呼び出しの終わりの `issued`
    /// (節は学んだ時点までに出した仮の節にしか頼れないので、上から押さえる)
    held: Vec<(u64, Vec<Lit>)>,
    /// 診断 `ENOMOTO_MIP_LCGWASTE` ([`super::lcgwaste`]): 学んだ大域的に正しい節を、長さの上限で落とす前に全部ためる ([`Self::take_hist`])
    hist: Option<Vec<Vec<Lit>>>,
    /// 試作 `ENOMOTO_MIP_LINLEARN` ([`super::linlearn`]): 学んだ線形の行の溜め
    lin: super::linlearn::LinPool,
    /// 診断 `ENOMOTO_MIP_LCGDUP` ([`DupDiag`])
    dup: Option<Box<DupDiag>>,
    /// 診断 `ENOMOTO_MIP_DEBUG_LEAFROW` ([`super::leafrow`])
    leafrow: Option<Box<super::leafrow::LeafRow>>,
    /// 診断 `ENOMOTO_MIP_DEBUG_PACKLCG` ([`super::packlcg`])
    packlcg: Option<Box<super::packlcg::PackLcg>>,
    /// 試作 `ENOMOTO_MIP_LEAFROW` ([`RawRows`])
    raw: Option<Box<RawRows>>,
    /// 試作 `ENOMOTO_MIP_EQLIT` ([`super::eqlit`]): 同値の文字のまとめの状態 (置いている同値・固定・書き直した行)。行は `rows` の後ろに並べる
    eq: super::eqlit::State,
    /// `rows` のうち [`Self::set_rows`] で置いた行 (前に並べる)
    ext_rows: std::sync::Arc<Vec<(Vec<(usize, f64)>, f64, bool)>>,
    /// 試作 `ENOMOTO_MIP_PROPB` の `l` ([`super::propb`]): 伝播専用の行 (`ext_rows` の前に必ず並べる)
    propb_rows: std::sync::Arc<Vec<(Vec<(usize, f64)>, f64, bool)>>,
}

/// `ENOMOTO_MIP_LCGCONT` (analysis/lcgdup_20261208、既定は形 5): 学んだ節の課す文字が連続列で、緩めた否定が定義域を締めないとき、
/// 決定を全部打ち消す節で代える (同じ衝突の学び直しの輪を断つ)
pub fn lcgcont() -> bool {
    lcgcont_mode() != 0
}

/// `ENOMOTO_MIP_LCGCONT` の形: 1 = 決定を打ち消す節を溜めに足し、成り立たない文字が 1 つならその否定を課す、2 = 1 つのときだけ足して課す、
/// 3 = 溜めに足さず、1 つのときだけ課す (理由の表にだけ置く)。どれも大域でない節 (探索役の中だけで使う節) にも使う。
/// 4 = 解析で整数列の UIP まで遡る ([`super::domain::Domain::int_uip`])。それでも課す文字が連続列で定義域を締めないとき (連続列の決定がある・
/// 遡れない理由があるとき) は形 1 と同じに決定を打ち消す節を使う。5 = 4 に加えて、学んだ節の浅い段の文字を再帰の自己包摂で縮める
/// ([`super::domain::Domain::rec_min`])。長さの上限は縮約の前の長さで比べ、最初の段の節だけを縮める (12 節で直した)。6 = 5 の初めの形 (上限を縮約の後の長さで比べ、どの段の節も縮める、
/// [`super::domain::Domain::rec_min_post`])。
/// 2026-12-09 に既定を 4 にし (analysis/lcgdup_20261208 の 11 節)、同じ日に 5 にした (13 節。どちらも親の依頼・利用者の承認)。
/// `4` で形 4 に、`0`・`off` で前の既定 (何もしない) に戻る
pub fn lcgcont_mode() -> u8 {
    static V: std::sync::OnceLock<u8> = std::sync::OnceLock::new();
    *V.get_or_init(|| match env_str!("ENOMOTO_MIP_LCGCONT") {
        None | Some("") => 5,
        Some("0") | Some("off") => 0,
        Some(v) => v.parse().unwrap_or(1),
    })
}

/// 診断 `ENOMOTO_MIP_LCGDUP` (analysis/lcgdup_20261208): LCG の探索役が同じ節を学び直す訳を数える (道筋は変えない)
pub fn lcgdup() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_LCGDUP").is_some_and(|v| !matches!(v, "" | "0" | "off")))
}

/// 診断 `ENOMOTO_MIP_LCGDUP`: 学んで外に出す節 (大域的に正しい、印なし) を、学んだ時点の溜めと照らして分ける。
/// 行 `who` (0 = そのほか、1 = 専用スレッド、2 = 前処理)、列: 0 = 初めて、1 = 溜めにある (連続列の文字を含む)、2 = 溜めにある (整数列だけ)、
/// 3〜7 = 溜めから捨てた (訳 1〜5: 部分の順位・LBD・順位・上書き・年齢、[`LitConflictPool::rm_why`])、8 = 前に学んだが溜めになく捨てた記録もない
/// (溜めを作り直して失った)、9 = うち葉の決定の否定で学んだ数。エンジンを捨てるときに `LCGDUP:` の行を出す
#[derive(Default)]
pub struct DupDiag {
    pub who: usize,
    ever: crate::fixhash::HashSet<u64>,
    pub n: [[u64; 10]; 3],
    /// 連続列の文字を課す否定が定義域を締めなかった回数、そのうち決定を打ち消す節を足した回数 (`LCGCONT`)、そのうち否定を課した回数
    pub cont: [u64; 3],
    /// 診断 `ENOMOTO_MIP_LCGCONT_DBG`: 最後に決定を打ち消す節を課したときの記録
    pub last: String,
    /// 衝突で学んだ大域の節 (印なし) の [本数, 長さの和, LBD の和]、決定を打ち消す節 (`LCGCONT`) の [本数, 長さの和]
    pub size: [u64; 5],
    /// 溜めにある (整数列だけ) の例 (最初の数本、診断の行に出す)
    ex: Vec<Vec<Lit>>,
}

impl DupDiag {
    fn note(&mut self, p: &MipProblem, pool: &LitConflictPool, c: &[Lit], leaf: bool) {
        let k = super::conflict_pool::clause_key(c);
        let w = self.who;
        let cat = if self.ever.insert(k) {
            0
        } else if pool.contains(c) {
            if c.iter().any(|&(j, _, _)| !p.is_int[j]) {
                1
            } else {
                if self.ex.len() < 3 {
                    self.ex.push(c.to_vec());
                    if env_str!("ENOMOTO_MIP_LCGCONT_DBG").is_some() {
                        eprintln!("LCGCONT_DBG relearn {:?} last_cont {}", c, self.last);
                    }
                }
                2
            }
        } else {
            match pool.rm_why.as_ref().and_then(|m| m.get(&k)) {
                Some(&r) if (1..=5).contains(&r) => 2 + r as usize,
                _ => 8,
            }
        };
        self.n[w][cat] += 1;
        if leaf {
            self.n[w][9] += 1;
        }
    }
}

impl Drop for Engine {
    fn drop(&mut self) {
        if let Some(l) = self.leafrow.as_ref() {
            l.report(self.lin.leaf_st);
        }
        if let Some(l) = self.packlcg.as_mut() {
            l.report();
        }
        if let Some(w) = self.raw.as_ref() {
            w.report();
        }
        if let Some(dd) = self.dup.as_ref() {
            // `rm`: 形 5 の縮約の数 (縮約した組、縮約の前の変更、除いた変更。プロセス全体の累計)
            let rm: Vec<u64> = super::domain::REC_MIN.iter().map(|a| a.load(std::sync::atomic::Ordering::Relaxed)).collect();
            eprintln!("LCGDUP: {{\"n\": {:?}, \"cont\": {:?}, \"size\": {:?}, \"rm\": {:?}, \"ex\": {:?}}}", dd.n, dd.cont, dd.size, rm, dd.ex);
        }
    }
}

/// プロービングの融合の段 2: LCG のプロービングの手の手間の上限。主の求解の普通のプロービング ([`super::probe`]) と同じ考え方と値
/// ([`super::probe_cap_values`]): 手間は同じ重み (およそナノ秒) で数え (`pwork` = 重み · (行の走査, 活動の更新, 境界の変更, 足した含意))、
/// 成果 (固定・締め) が出るまでは `cap0`、出た後は `cap1` で止める。試す列の数の予算は候補の数 × 倍率から始め、1 列で出た成果の数だけ増やす
/// (HiGHS の `runProbing` と同じ)。呼び出しをまたいで足す (1 回のプロービング = 何巡かの間)
#[derive(Clone, Debug)]
pub struct ProbeCap {
    pub w: [f64; 4],
    pub cap0: f64,
    pub cap1: f64,
    pub contingent: f64,
    pub probed: usize,
    pub gained: bool,
    pub stopped: bool,
    /// `ENOMOTO_MIP_PRBEXT` ([`super::prbext_on`]、既定で入): 最後に得が出た時点の手間 (上限を max(上限, 2 × これ) にする)
    pub last_gain_pw: f64,
    /// ログ (`ENOMOTO_MIP_LOG`) で、列の探りが PRBEXT の延長で基準の上限を越えたことを出したか (1 回だけ出す)
    pub ext_logged: bool,
    /// 始めの数え (行の走査, 活動の更新, 境界の変更, 含意の数)
    pub start: (u64, u64, u64, usize),
    /// 組の本数の上限 (成果 0 の間, 成果の後)。[`Self::with_edge_cap`]
    pub edge_cap: (usize, usize),
    /// 診断 `ENOMOTO_MIP_DYNCOUNT` (analysis/dynparam_20261223/edgecap.md): 組の上限 [`Self::edge_room`] で記録しなかった組の数 (成果 0 の間, 成果の後)。
    /// 数えるだけで道筋は変えない
    pub edge_drop: (u64, u64),
    /// 試作 `ENOMOTO_MIP_PRBCLQ` ([`prbclq_on`]): 列ごとの集合詰めの行 (Σ x ≤ 1、係数が同じ 0-1 の行) の番号 (昇順)。探りの始めに作る
    spp_of: Option<Vec<Vec<u32>>>,
    /// 同: 集合詰めの行ごとの列の数・数えの作業用 (行ごとの当たりの数, 当たった行)
    spp_len: Vec<u32>,
    spp_cnt: Vec<u32>,
    spp_hit: Vec<u32>,
    /// 同: 成果に数えた (j, S) (j << 32 | S)。探りの回をまたいで同じものを数え直さない
    spp_seen: crate::fixhash::HashSet<u64>,
    /// 同: 成果に数えた行 S (重複を除く)。記録 (`ENOMOTO_MIP_PRBCLQ_TRACE`) に出す
    spp_rows: crate::fixhash::HashSet<u32>,
    /// 同 `=2v` ([`prbclq_viol`]): LP の点 x*、行 S ごとの (x*(S), x*(G), G)、基準の段の (破れの増えの和, 列の数)、窓を始めた時刻
    lp_x: Option<Vec<f64>>,
    spp_x: crate::fixhash::HashMap<u32, (f64, f64, Vec<u32>)>,
    viol_base: (f64, f64),
    clq_bal_at: Option<std::time::Instant>,
    /// 同 `=2`: 列ごとの (成果, 含意の数) の和 (基準の段、今の窓)。窓の終わりに比の事後 (正規近似) から Thompson 抽出で続けるか決める
    clq_acc0: ClqAcc,
    clq_accw: ClqAcc,
    /// 同 `=2`: Thompson 抽出の乱数 (求解の種 [`super::solver::default_seed`] から決める)
    clq_rng: u64,
    /// 同 `=2`: 次の窓の標本の列の数 (0 なら引かない)。[`Engine::probe_sweep`] がまだ探っていない列から無作為に選んで先に探る
    pub(crate) clq_sample: usize,
    /// 同 `=2`: 比べる相手 (前処理のほかの仕事の成果, 手間)。`None` なら窓を伸ばさない
    pub(crate) pre_eff: Option<(f64, f64)>,
    /// 同: 成果 = 広がる集合詰めの行の数 (x_j = 1 で行 S の列が全部 0 になり、j が S に入っていない (j, S) の数。
    /// クリークの拡張がその行に j を足せる)。組の数ではなく、組から実際に起きることで数える (air03 は組を多く作るが
    /// 等式の集合分割の行は x_j = 1 で全部 0 にはならない (なれば j が固定される) ので成果にならない)
    pub clq_gain: usize,
    /// 同: クリークの成果で伸ばす窓 (基準の率 = 基準の手間の上限までの成果 ÷ 手間、今の窓の始めの (手間, 成果)、今の窓の終わりの手間)。
    /// 基準の上限を越えたら窓 (幅 `cap0`) を足していき、窓の成果 ÷ 手間が基準の率を下回ったら止める
    /// 末尾の 2 つは `=2` ([`prbclq_per_edge`]) の基準の比 (成果 ÷ 組の数) と窓の始めの組の数
    clq_win: Option<(f64, f64, usize, f64, f64, usize)>,
    /// 試作 `=2s` ([`prbclq_bal`]): 窓を始めた時の ticks
    clq_bal: Option<f64>,
}

/// 試作 `ENOMOTO_MIP_PRBCLQ` (既定は切、analysis/worse_dual3_20261212): PRELCG P の探り ([`Engine::probe_sweep`] の [`ProbeCap`]) で、
/// 新しい組のうち、両方が x = 1 の文字 (x_j + x_k ≤ 1) で元の集合詰めの行のどれにも一緒に入っていないもの (行に書かれていないクリークの辺。
/// クリークの拡張で行を太らせられる) を、固定・締めと同じく成果に数える (`gained` と試す列の予算)。nursesched-medium-hint03 は組を 169 万
/// 見つけても成果 0 のまま `cap0` で 33930 本中 2064 本で打ち切られ、全部探ると根の LP 35.1 → 58.2 (HiGHS 58.03)
pub(crate) fn prbclq_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_PRBCLQ").is_some_and(|v| v != "0" && v != "off"))
}

/// 試作 `ENOMOTO_MIP_PRBCLQ=2`: 窓を続ける価値を、同じ手間を前処理のほかの仕事に回した場合の成果の率と比べる (GAPALLOC と同じ考え方)。
/// 窓の成果はクリークの拡張 (j, S) を PRELCG の長さ 2 の節と同じ 1/4 で数え、相手は前処理の前の問題から締めた境界 1/2・足した衝突の組 1/4 ÷
/// それまでの前処理の手間 ([`super::prelcg::other_eff`]、PRELCG の `W` と同じ数え方)。両方の事後から Thompson 抽出で決める。
/// `=1` は手間あたりの成果 (窓の成果 ÷ 手間が基準の段の率を下回ったら止める)
pub(crate) fn prbclq_per_edge() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_PRBCLQ").is_some_and(|v| v.starts_with('2')))
}

/// 試作 `ENOMOTO_MIP_PRBCLQ=2s` (presolvegap_20261213 の 9 節、`=2` に足す): 窓に使う手間 (窓を始めてからの ticks) が、窓を始めるまでに
/// 求解が使った手間 (求解の始めからの ticks) を越えたら止める (投機の探りに、すでに使った分より多くは使わない。固定の数なし)。
/// 窓の途中でも 16 列ごとに見る (`=2` の窓は倍々に広がり、turama・eil33-2 では 1 つの窓が時間の上限まで続いた: worse_dual3 の 7 節)
fn prbclq_bal() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_PRBCLQ").is_some_and(|v| v.starts_with('2') && (v.contains('s') || v.contains('v'))))
}

/// 試作 `ENOMOTO_MIP_PRBCLQ=2v` (presolvegap_20261213 の 12 節。HEAD5 の依頼、`2s` の釣り合いの止めを含む): 窓の成果を、LP の点での
/// クリークの拡張の効き (拡張した行の左辺の増え) で数える。
/// - 窓を始める所 (基準の上限を越え、クリークの成果がある所) で、今の定義域の LP を 1 回解いて点 x* を得る (この手間も窓の手間に数える)。
/// - 行 S ごとに貪欲なクリーク G (互いに衝突する足し手。含意の表で確かめる) を持ち、j を G に足すときの左辺の増え x*_j を、
///   その列の成果とする (破れ max(0, x*(S) + x*(G) − 1) そのものは足し手が溜まるまで 0 なので使わない)。
/// - 基準の段の (j, S) の組も同じ物差しで数え直し、列あたりの平均を基準にする (基準の段の列だけの拡張では根の LP が変わらない問題
///   (sprint02) では 0 になるので、0 でも窓は始める)。
/// - 窓では、x* が 0 の列は探らずに飛ばす (x*_j = 0 の足し手は点を切らない)。
/// - 窓の列ごとの左辺の増えの事後 (正規近似) から引いた値が基準の平均以下なら止める (x* が正の列を探り尽くすと 0 になり止まる)。
/// - 前処理の期限 (時間の上限) までの残りの秒が、窓に使った秒より少なくなったら止める (窓で得た組を拡張が使う前に時間が尽きる道を避ける)。
/// 固定の数は足さない
fn prbclq_viol() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_PRBCLQ").is_some_and(|v| v.starts_with('2') && v.contains('v')))
}

/// 試作 `ENOMOTO_MIP_PRBCLQ_TRACE`: 窓ごとの成果・手間・組の数を標準エラーに出す (物差しの見比べ用)
fn prbclq_trace() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_PRBCLQ_TRACE").is_some())
}

/// 列ごとの集合詰めの行の番号 (昇順)
fn spp_rows_of(p: &MipProblem) -> Vec<Vec<u32>> {
    let mut out: Vec<Vec<u32>> = vec![Vec::new(); p.n];
    for (i, r) in p.rows.iter().enumerate() {
        if r.len() < 2 {
            continue;
        }
        let c = r[0].1;
        if !r.iter().all(|&(j, a)| a == c && p.is_int[j] && p.col_lo[j] == 0.0 && p.col_up[j] == 1.0) {
            continue;
        }
        let ok = if c > 0.0 { (p.row_up[i] - c).abs() <= 1e-9 * c } else { (p.row_lo[i] - c).abs() <= 1e-9 * c.abs() };
        if ok {
            for &(j, _) in r {
                out[j].push(i as u32);
            }
        }
    }
    out
}

/// 試作 `ENOMOTO_MIP_PRBCLQ=2`: 列ごとの (成果 g, 含意の数 e) の和。比 R = Σg / Σe の事後を正規近似で作る
/// (平均 R、標準誤差はデルタ法: √(Σ(g − R e)² / (n (n − 1))) / ē)
#[derive(Default, Clone, Copy, Debug)]
struct ClqAcc {
    n: f64,
    g: f64,
    e: f64,
    gg: f64,
    ee: f64,
    ge: f64,
}

impl ClqAcc {
    fn add(&mut self, g: f64, e: f64) {
        self.n += 1.0;
        self.g += g;
        self.e += e;
        self.gg += g * g;
        self.ee += e * e;
        self.ge += g * e;
    }

    /// (平均, 標準誤差)
    fn post(&self) -> (f64, f64) {
        if self.n < 2.0 || self.e <= 0.0 {
            return (if self.e > 0.0 { self.g / self.e } else { 0.0 }, 0.0);
        }
        let r = self.g / self.e;
        let ss = (self.gg - 2.0 * r * self.ge + r * r * self.ee).max(0.0);
        let eb = self.e / self.n;
        (r, (ss / (self.n * (self.n - 1.0))).sqrt() / eb)
    }
}

/// splitmix64 の一様乱数 (0, 1)
fn clq_unif(st: &mut u64) -> f64 {
    *st = st.wrapping_add(0x9e37_79b9_7f4a_7c15);
    let mut z = *st;
    z = (z ^ (z >> 30)).wrapping_mul(0xbf58_476d_1ce4_e5b9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94d0_49bb_1331_11eb);
    z ^= z >> 31;
    ((z >> 11) as f64 + 0.5) / (1u64 << 53) as f64
}

/// 正規分布の標本 (Box–Muller)
/// 試作 `=2v` ([`prbclq_viol`]): 今の定義域 `d` の境界で LP を 1 回解き、最適なら列の値を返す (期限は前処理の期限)
fn clq_lp_point(p: &MipProblem, d: &Domain) -> Option<Vec<f64>> {
    let mut lp = crate::simplex::mip_lp::TwoStageLp::new_arc(&d.lo, &d.up, &p.cost, p.rows.arc(), &p.row_lo, &p.row_up);
    let st = lp.solve(&super::lp::SolveLimits { deadline: super::presolve_deadline(), ..Default::default() });
    (st == super::lp::LpStatus::Optimal).then(|| lp.col_values())
}

/// 試作 `=2v`: 行 S に列 j を足すときの、LP の点 x* での行の左辺の増え x*_j。j が S の貪欲なクリーク G の全員と衝突するときだけ
/// G に足す (衝突しなければ 0)。破れ (左辺 − 1 の正の部分) は足し手が溜まって初めて正になり、途中の窓では 0 に見えるので、
/// 左辺の増えを数える (x*_j = 0 の足し手は根の LP の点に効かない)。x*(S) は記録用 (初めて見たときに数える)
fn clq_viol_add(p: &MipProblem, d: &Domain, x: &[f64], sx: &mut crate::fixhash::HashMap<u32, (f64, f64, Vec<u32>)>, r: u32, j: usize) -> f64 {
    // x*_j = 0 の足し手は点を切らないので、クリークにも入れない (入れると、後の x* が正の足し手を「全員と衝突しない」として外してしまう)
    let xj = x[j].max(0.0);
    if xj <= 0.0 {
        return 0.0;
    }
    let e = sx.entry(r).or_insert_with(|| (p.rows[r as usize].iter().map(|&(q, _)| x[q]).sum::<f64>(), 0.0, Vec::new()));
    if !e.2.iter().all(|&m| d.conflict_ones(j, m as usize)) {
        return 0.0;
    }
    e.1 += xj;
    e.2.push(j as u32);
    xj
}

fn clq_normal(st: &mut u64, mean: f64, sd: f64) -> f64 {
    let (u1, u2) = (clq_unif(st), clq_unif(st));
    mean + sd * (-2.0 * u1.ln()).sqrt() * (2.0 * std::f64::consts::PI * u2).cos()
}

impl ProbeCap {
    pub fn new(cands: usize) -> Self {
        let (w, cap0, cap1, mult, _) = super::probe_cap_values();
        ProbeCap { w, cap0, cap1, contingent: mult * cands as f64, probed: 0, gained: false, stopped: false, last_gain_pw: 0.0, ext_logged: false, start: (u64::MAX, 0, 0, 0), edge_cap: (usize::MAX, usize::MAX), edge_drop: (0, 0), spp_of: None, clq_gain: 0, clq_win: None, spp_len: Vec::new(), spp_cnt: Vec::new(), spp_hit: Vec::new(), spp_seen: Default::default(), spp_rows: Default::default(), lp_x: None, spp_x: Default::default(), viol_base: (0.0, 0.0), clq_bal_at: None, clq_acc0: ClqAcc::default(), clq_accw: ClqAcc::default(), clq_rng: super::solver::default_seed() ^ 0x9e37_79b9_7f4a_7c15, clq_sample: 0, pre_eff: None, clq_bal: None }
    }

    /// 組の本数の上限 (普通のプロービングと同じ: 成果が出るまでは含意を使わない形の `ENOMOTO_T_MIP_PROBE_EDGE_CAP_MULT` · 非零数 + 1 万、
    /// 出た後は CLQPRB の形の上限)。上限に届いたら、列は試し続けるが組は記録しない (普通と同じ)
    pub fn with_edge_cap(mut self, nnz: usize) -> Self {
        self.edge_cap = super::probe_edge_caps(nnz);
        self
    }

    fn edge_room(&self, n_impl: usize) -> bool {
        // クリークの成果で窓を伸ばしている間は組の本数で止めない (組は手間 `pwork` に数わるので、窓の規則が止める。メモリは [`Self::over_cap`] が見る)
        let e = n_impl.saturating_sub(self.start.3);
        self.clq_win.is_some() || e < if self.gained { self.edge_cap.1 } else { self.edge_cap.0 }
    }

    /// 列の探りの延長を含む上限 (PRBEXT の max(基準, 2 × 最後に得が出た時点の手間)。`ENOMOTO_MIP_PRBEXT2` の `e`・`f` なら延ばさない
    /// ([`super::prbext_sweep_on`]))
    fn ext_base(&self) -> f64 {
        let base0 = if self.gained { self.cap1 } else { self.cap0 };
        if super::prbext_sweep_on() { base0.max(2.0 * self.last_gain_pw) } else { base0 }
    }

    /// 手間の上限を越えたか。成果 0 の間は `cap0`、成果の後は `cap1`。試作 `ENOMOTO_MIP_PRBCLQ` でクリークの成果があれば、上限を越えるたびに
    /// 幅 `cap0` の窓を足し、直前の窓の成果 ÷ 手間が基準 (最初に上限を越えたときの成果 ÷ 手間) を下回ったら止める (決め打ちの上限なし)
    fn over_cap(&mut self, pw: f64, n_impl: usize) -> bool {
        let base = self.ext_base();
        let base0 = if self.gained { self.cap1 } else { self.cap0 };
        if pw > base0 && pw <= base && !self.ext_logged && env_str!("ENOMOTO_MIP_LOG").is_some() {
            self.ext_logged = true;
            eprintln!("MIP: PRBEXT: the column sweep runs past the base cap {base0:.3e} (work {pw:.3e}, extended cap {base:.3e}, probed {})", self.probed);
        }
        let gain = self.clq_gain as f64;
        let edges = n_impl.saturating_sub(self.start.3);
        match self.clq_win {
            None => {
                if pw <= base {
                    return false;
                }
                if self.clq_gain == 0 || pw <= 0.0 {
                    return true;
                }
                let ratio0 = gain / edges.max(1) as f64;
                if prbclq_trace() {
                    eprintln!("PRBCLQ trace base: probed {} gain {} pw {:.3e} edges {} gain/pw {:.3e} gain/edge {:.3e}", self.probed, self.clq_gain, pw, edges, gain / pw, ratio0);
                }
                // `=2`: 窓は小さく始めて (判定の間隔 16 列分の、基準の段の列あたりの平均の手間)、続ける間だけ倍にする
                if prbclq_per_edge() {
                    if self.pre_eff.is_none() {
                        return true;
                    }
                    // `=2v`: LP の点がない (解けなかった・前処理の止めの後) なら窓を始めない
                    if prbclq_viol() && self.lp_x.is_none() {
                        if prbclq_trace() {
                            eprintln!("PRBCLQ trace 2v: no window (LP point {}, base violation {:.3e} over {} columns)", self.lp_x.is_some(), self.viol_base.0, self.viol_base.1);
                        }
                        return true;
                    }
                    // `=2`: 窓は、まだ探っていない列全体から無作為に選んだ 16 列 (判定の間隔) から始め、続ける間だけ倍にする
                    // (窓の比が残り全体の比の偏らない見積もりになる。窓の (始め, 終わり) は探った列の数)
                    let p0 = self.probed as f64;
                    self.clq_win = Some((gain / pw, p0, self.clq_gain, p0 + 16.0, ratio0, edges));
                    if self.clq_bal.is_none() {
                        self.clq_bal = Some(crate::ticks::total());
                        self.clq_bal_at = Some(std::time::Instant::now());
                    }
                    self.clq_sample = 16;
                    self.clq_accw = ClqAcc::default();
                    return false;
                }
                self.clq_win = Some((gain / pw, pw, self.clq_gain, pw + self.cap0, ratio0, edges));
                false
            }
            Some((rate0, w0, g0, end, ratio0, e0)) => {
                // メモリの守り: プロセスの RSS がメモリの見張り (`ENOMOTO_MIP_MEMCAP`) の使えるメモリの半分を越えたら止める
                if super::solver::rss_bytes().is_some_and(|r| r > super::solver::memcap_limit() / 2) {
                    return true;
                }
                // `=2s`: 窓に使った手間が、窓の前に求解が使った手間を越えたら止める (窓の途中でも)
                if let Some(tb) = self.clq_bal.filter(|_| prbclq_bal()) {
                    let (now, s0) = (crate::ticks::total(), super::solve_ticks0());
                    if now - tb > tb - s0 {
                        if env_str!("ENOMOTO_MIP_LOG").is_some() {
                            eprintln!("MIP: PRBCLQ 2s: stopped the windows after {} probed columns: window work {:.3e} ticks > work before the windows {:.3e} ticks", self.probed, now - tb, tb - s0);
                        }
                        return true;
                    }
                }
                // `=2v`: 前処理の期限までの残りの秒が、窓に使った秒より少なければ止める
                if prbclq_viol() {
                    if let (Some(at), Some(dl)) = (self.clq_bal_at, super::presolve_deadline()) {
                        let now = std::time::Instant::now();
                        if dl.saturating_duration_since(now) < now.duration_since(at) {
                            if env_str!("ENOMOTO_MIP_LOG").is_some() {
                                eprintln!("MIP: PRBCLQ 2v: stopped the windows after {} probed columns: {:.2}s left before the deadline < {:.2}s in the windows", self.probed, dl.saturating_duration_since(now).as_secs_f64(), now.duration_since(at).as_secs_f64());
                            }
                            return true;
                        }
                    }
                }
                if prbclq_per_edge() && (self.probed as f64) < end {
                    return false;
                }
                if !prbclq_per_edge() && pw <= end {
                    return false;
                }
                if prbclq_per_edge() {
                    // Thompson 抽出: 窓と基準の段の比の事後から 1 つずつ引き、窓が基準以上なら続ける (窓は倍に)
                    // 相手: 成果を 1/4 単位の数 N と見て、率の事後 (一様な事前の Gamma(N + 1, T)) を平均 (1/4)(N + 1)/T・
                    // 標準偏差 (1/4)√(N + 1)/T の正規で近似する (成果 0 でも率は 0 にならない)
                    let (m0, s0) = self.pre_eff.map_or((f64::INFINITY, 0.0), |(g, t)| {
                        let k = g / 0.25 + 1.0;
                        (0.25 * k / t.max(1.0), 0.25 * k.sqrt() / t.max(1.0))
                    });
                    let (mw, sw) = self.clq_accw.post();
                    // `=2v`: 相手は基準の段の列あたりの破れの増え (点で比べる)
                    let (m0, s0) = if prbclq_viol() { (self.viol_base.0 / self.viol_base.1.max(1.0), 0.0) } else { (m0, s0) };
                    let (x0, xw) = (clq_normal(&mut self.clq_rng, m0, s0), clq_normal(&mut self.clq_rng, mw, sw));
                    if prbclq_trace() {
                        eprintln!("PRBCLQ trace thompson: rows {} probed {} gain {} pw {:.3e} window n {} ratio {:.3e} ± {:.2e} draw {:.3e} | other {:?} rate {:.3e} ± {:.2e} draw {:.3e}", self.spp_rows.len(), self.probed, self.clq_gain, pw, self.clq_accw.n, mw, sw, xw, self.pre_eff, m0, s0, x0);
                    }
                    // `=2v`: 窓の破れの増えが基準以下 (どちらも 0 を含む) なら止める
                    if xw < x0 || (prbclq_viol() && xw <= x0) {
                        return true;
                    }
                    let (p0, m) = (self.probed as f64, 2.0 * (end - w0));
                    self.clq_win = Some((rate0, p0, self.clq_gain, p0 + m, ratio0, edges));
                    self.clq_sample = m as usize;
                    self.clq_accw = ClqAcc::default();
                    return false;
                }
                let dg = gain - g0 as f64;
                let rate = dg / (pw - w0).max(1.0);
                let ratio = dg / edges.saturating_sub(e0).max(1) as f64;
                if prbclq_trace() {
                    eprintln!("PRBCLQ trace window: probed {} gain {} pw {:.3e} edges {} gain/pw {:.3e} (base {:.3e}) gain/edge {:.3e} (base {:.3e})", self.probed, self.clq_gain, pw, edges, rate, rate0, ratio, ratio0);
                }
                if if prbclq_per_edge() { ratio < ratio0 } else { rate < rate0 } {
                    return true;
                }
                let w1 = if prbclq_per_edge() { 2.0 * (pw - w0) } else { self.cap0 };
                self.clq_win = Some((rate0, pw, self.clq_gain, pw + w1, ratio0, edges));
                false
            }
        }
    }

    pub fn pwork(&self, d: &Domain, n_impl: usize) -> f64 {
        let s = self.start;
        self.w[0] * d.debug_work().saturating_sub(s.0) as f64
            + self.w[1] * super::domain::act_work().saturating_sub(s.1) as f64
            + self.w[2] * super::domain::chg_count().saturating_sub(s.2) as f64
            + self.w[3] * n_impl.saturating_sub(s.3) as f64
    }
}

/// プロービングの融合の段 3 (`ENOMOTO_MIP_PRELCG` の `PQ`、[`super::prelcg::engine_knowledge`]): 問題の衝突の組を含意の表に、片側の含意
/// (`implied_bounds`) を理由つきの伝播子 ([`super::domain::BIMPL_REASON`]) として、探索役の定義域 `d` に入れる (前処理の LCG・LCGTHREAD・
/// LCGBANK の探索役。木の定義域には入れない)。固定の列に触れるものは入れない。`PQ` でなければ何もしない
pub(crate) fn add_engine_knowledge(p: &MipProblem, d: &mut Domain) {
    if !super::prelcg::engine_knowledge() {
        return;
    }
    let n = p.n;
    let free = |d: &Domain, j: usize| d.lo[j] < d.up[j];
    let bin = |d: &Domain, j: usize| p.is_int[j] && d.lo[j] >= 0.0 && d.up[j] <= 1.0 && free(d, j);
    let e: Vec<(u32, u32)> = p.conflict_edges.iter().copied().filter(|&(a, b)| a / 2 != b / 2 && bin(d, (a / 2) as usize) && bin(d, (b / 2) as usize)).collect();
    let ib: Vec<(usize, usize, usize, bool, f64)> = p
        .implied_bounds
        .iter()
        .filter(|&&(j, _, k, _, _)| (j as usize) < n && (k as usize) < n && bin(d, j as usize) && free(d, k as usize))
        .map(|&(j, v, k, upper, val)| (j as usize, usize::from(v), k as usize, upper, val))
        .collect();
    d.bimpl_reason = true;
    if !e.is_empty() {
        d.add_implications(n, &e);
        d.queue_fixed_binaries(p);
    }
    if !ib.is_empty() {
        d.add_bound_implications(p, &ib);
    }
}

impl Engine {
    /// 試作 `ENOMOTO_MIP_IMPLKEEP` の `p`: 片側の含意 `list` のうち、`best` (今までに足した分の強い方) より強いものを根の定義域に足す。足した数を返す
    pub fn learn_implied(&mut self, p: &MipProblem, list: &[(u32, bool, u32, bool, f64)], best: &mut std::collections::BTreeMap<(u32, bool, u32, bool), f64>) -> usize {
        self.to_base(p);
        let Some(mut d) = self.d.take() else { return 0 };
        let mut new = std::collections::BTreeMap::new();
        for &(j, v, k, up, b) in list {
            let (ju, ku) = (j as usize, k as usize);
            let bin = p.is_int[ju] && d.lo[ju] == 0.0 && d.up[ju] == 1.0;
            if !bin || d.lo[ku] >= d.up[ku] || (up && b >= d.up[ku] - 1e-6) || (!up && b <= d.lo[ku] + 1e-6) {
                continue;
            }
            let e = best.entry((j, v, k, up)).or_insert(if up { f64::INFINITY } else { f64::NEG_INFINITY });
            if (up && b < *e - 1e-6) || (!up && b > *e + 1e-6) {
                *e = b;
                new.insert((j, v, k, up), b);
            }
        }
        let add: Vec<(usize, usize, usize, bool, f64)> = new.into_iter().map(|((j, v, k, up), b)| (j as usize, usize::from(v), k as usize, up, b)).collect();
        d.bimpl_reason = true;
        d.add_bound_implications(p, &add);
        let _ = d.propagate(p);
        self.d = Some(d);
        add.len()
    }

    /// ノードの定義域 `dom` (伝播済み) の写しで始める。`phase` は列ごとの好む値の初め
    pub fn new(p: &MipProblem, dom: &Domain, phase: Vec<f64>, root: bool) -> Self {
        let n = p.n;
        let mut d = dom.clone();
        d.minimize = super::lcgx('e');
        d.int_uip = matches!(lcgcont_mode(), 4..=6);
        d.rec_min = matches!(lcgcont_mode(), 5 | 6);
        d.rec_min_post = lcgcont_mode() == 6;
        d.cut_reason_leaf = false;
        d.proof_reason_budget = u64::MAX;
        add_engine_knowledge(p, &mut d);
        let base = d.stack_len();
        let has_cont = (0..n).any(|j| !p.is_int[j] && d.lo[j] < d.up[j]);
        let mut e = Engine {
            probe_full: false,
            cdiag: None,
            probe_enum: false,
            enum_clauses: Vec::new(),
            probe_cap: None,
            probe_units: Vec::new(),
            probe_scratch: ProbeScratch::default(),
            probe_cont: Vec::new(),
            impl_edges: Vec::new(),
            impl_seen: crate::fixhash::U64Set::default(),
            d: Some(d),
            base,
            // 学んだ節で締めた変更の理由の表 (写しの表の番号。記録の順に積み、後戻りで切り詰める)
            pool: LitConflictPool::new_with(n, 10_000, true, true),
            table: Vec::new(),
            // 決定ごとの (記録の位置, その時点の表の長さ)
            decs: Vec::new(),
            act: vec![0.0; n],
            heap: VarHeap::new(p, &vec![0.0; n]),
            inc: 1.0,
            dcb_act: super::dyncount_branch::main_on().then(|| Box::new(([(1.0, vec![0.0; n]), (1.0, vec![0.0; n])], 0))),
            phase,
            has_cont,
            prop_pos: base,
            tainted: false,
            neg_global: false,
            taint_from: 0,
            valid: Default::default(),
            valid_seen: Default::default(),
            valid_new: 0,
            restart_i: 1,
            next_restart: 100 * luby(1),
            restart_unit: 100,
            conflicts: 0,
            unknown_leaves: 0,
            closed: false,
            root,
            cutoff: f64::INFINITY,
            under: false,
            under_snap: None,
            cube_rule: 0,
            fj01: 0,
            fj_credit: 0.0,
            obj_dep: false,
            rows: std::sync::Arc::new(Vec::new()),
            row_cols: std::sync::Arc::new(Vec::new()),
            rows_all: false,
            eq: super::eqlit::State::default(),
            ext_rows: std::sync::Arc::new(Vec::new()),
            propb_rows: std::sync::Arc::new(Vec::new()),
            row_stats: [0; 2],
            obj_stats: [0; 2],
            dep_stats: [0; 3],
            sym: None,
            spool: LitConflictPool::new_with(n, 10_000, true, true),
            ipool: LitConflictPool::new_with(n, 10_000, true, true),
            leafq: false,
            primal: false,
            assume_only: false,
            cont_open: false,
            dec_cut: false,
            dec_cut_n: [0; 4],
            track_frac: false,
            tgt: Vec::new(),
            tgt_len: 0,
            primal_frac: 0.0,
            issued: 0,
            confirmed: 0,
            held: Vec::new(),
            hist: super::lcgwaste::on().then(Vec::new),
            lin: super::linlearn::LinPool::new(n, pool_cap()),
            dup: lcgdup().then(|| Box::new(DupDiag::default())),
            leafrow: super::leafrow::LeafRow::make(),
            packlcg: super::packlcg::PackLcg::make(),
            raw: RawRows::make(n),
        };
        if e.dup.is_some() {
            e.pool.rm_why = Some(Default::default());
        }
        // 試作 `ENOMOTO_MIP_PROPB` の `l`: 伝播専用の行を始めから置く
        e.propb_refresh(p);
        e
    }

    /// 試作 `ENOMOTO_MIP_PROPB` の `l`: 伝播専用の行を、いまの問題 `p` から作った行に置き直す。前処理の回をまたいで探索役を使い回すと
    /// (PRELCG の `reset_domain` など) 問題が替わり、前の問題の行は列の意味が変わりうるので、問題を替える所すべてで呼ぶ
    /// (blend2 の誤答: 前の回の行が残り、最適解を切り落とした。analysis/slow240e_20261219/deep2.md 11 節)
    fn propb_refresh(&mut self, p: &MipProblem) {
        // 試作 `ENOMOTO_MIP_GRPACT` の `l`: 組ごとの活動量の伝播子も、同じ所でいまの問題から載せ直す
        if let Some(d) = self.d.as_mut().filter(|_| !super::grpact::val().is_empty()) {
            d.grp_attach(p, super::grpact::val().contains('l'));
        }
        if !super::propb::has('l') {
            return;
        }
        let rows = super::propb::rows_for(p);
        let new: Vec<(Vec<(usize, f64)>, f64, bool)> = super::propb::le_rows(&rows).into_iter().map(|(c, r)| (c, r, false)).collect();
        if new.is_empty() && self.propb_rows.is_empty() {
            return;
        }
        self.propb_rows = std::sync::Arc::new(new);
        self.install_rows(p);
    }

    /// 診断 `ENOMOTO_MIP_LCGDUP`: これから学ぶ節を数える行 (0 = そのほか、1 = 木と並行の専用スレッド、2 = 前処理)
    pub fn set_dup_who(&mut self, w: usize) {
        if let Some(dd) = self.dup.as_mut() {
            dd.who = w.min(2);
        }
    }

    /// 診断 `ENOMOTO_MIP_LCGWASTE`: 前に取り出してから学んだ大域的に正しい節 (長さの上限で落とす前の全部)
    pub fn take_hist(&mut self) -> Vec<Vec<Lit>> {
        self.hist.as_mut().map(std::mem::take).unwrap_or_default()
    }

    /// 試作 `ENOMOTO_MIP_LCGTHREAD` の `q`: 答え待ちの葉 ([`Leaf::Pending`]) を段 2 の形で扱う。
    /// 葉で決定を全部打ち消す仮の節を足して先へ進み (根から始めた探索役なら、閉じる判定にも使う)、その呼び出しで学んだ節は
    /// 番号 (呼び出しの終わりの答え待ちの番号の最大) を付けて [`Self::resolve`] まで外に出さない。
    /// 閉じた ([`Self::closed`]) ときも、[`Self::pending_open`] の間は呼び出し側が閉じたと知らせない
    pub fn set_leaf_queue(&mut self, on: bool) {
        self.leafq = on;
    }

    /// `q`: 答えの揃っていない答え待ちの葉がある (閉じても、それに頼りうる)
    pub fn pending_open(&self) -> bool {
        self.issued > self.confirmed
    }

    /// `q`: 出した答え待ちの番号の最大
    pub fn issued(&self) -> u64 {
        self.issued
    }

    /// `q`: 答えがそろって本物にした番号の最大
    pub fn confirmed(&self) -> u64 {
        self.confirmed
    }

    /// `q`: 番号 `upto` までの答え待ちの葉に答えが揃った。`ok` (どれも実行不能・打ち切り以上・解のどれか) なら仮の節は本物になり、
    /// 番号 `upto` 以下の待っていた節を返す (外に出してよい)。`ok` でない (答えの出ない LP があった) なら、仮の節に頼った節は正しいとは
    /// 限らないので、待っていた節を捨て、以後は学ぶ節を外に出さず閉じない (今の「確かめられない葉」と同じ)
    pub fn resolve(&mut self, upto: u64, ok: bool) -> Vec<Vec<Lit>> {
        if !ok {
            if !self.tainted {
                self.taint_from = 1;
            }
            self.tainted = true;
            self.unknown_leaves += 1;
            self.held.clear();
            return Vec::new();
        }
        self.confirmed = self.confirmed.max(upto);
        let c = self.confirmed;
        let (out, keep): (Vec<_>, Vec<_>) = std::mem::take(&mut self.held).into_iter().partition(|(t, _)| *t <= c);
        self.held = keep;
        out.into_iter().map(|(_, cl)| cl).collect()
    }

    /// `q`: 葉の LP の答え (双対の証明) から作った節 (大域的に正しい) を学んだ節の溜めに足す。写しを始めまで戻し、伝播は記録の始めから
    /// 流し直す。足した本数を返す
    /// 試作 `ENOMOTO_MIP_CLAUSELEN` ([`super::clauselen`]): 学んだ節の溜めで群 (出どころ, 長さ) ごとに数え始める
    pub fn cl_on(&mut self) {
        self.pool.grp_on = true;
    }

    /// 同: 溜めの群ごとの数 ([入れた本数, 入れた文字の数, 調べられた回数, 使われた回数])
    pub fn cl_grp(&self) -> &[[u64; 4]] {
        &self.pool.grp
    }

    /// 同: 出どころ `org` の印を付けて節を足す ([`Self::add_learned`])
    pub fn add_learned_from(&mut self, p: &MipProblem, clauses: &[Vec<Lit>], org: usize) -> usize {
        self.pool.grp_org = org as u8;
        let k = self.add_learned(p, clauses);
        self.pool.grp_org = 0;
        k
    }

    pub fn add_learned(&mut self, p: &MipProblem, clauses: &[Vec<Lit>]) -> usize {
        if self.closed || clauses.is_empty() || self.d.is_none() {
            return 0;
        }
        self.to_base(p);
        let mut k = 0usize;
        for c in clauses {
            if !c.is_empty() && self.pool.add(c, false) {
                k += 1;
            }
        }
        if k > 0 {
            self.prop_pos = 0;
        }
        k
    }

    /// 写しを始め (`base`) まで戻す (決定・表を捨てる。学んだ節・活動度・phase は残す)
    fn to_base(&mut self, p: &MipProblem) {
        let Some(d) = self.d.as_mut() else { return };
        // `ENOMOTO_MIP_LCGTBL` (既定) (34 節): 始めまで戻すと、表の行を指す記録は残らない (始めを決めるときに表を空にする) ので表を空にする
        let tlen = if super::lcgtbl() { 0 } else { self.decs.first().map_or(self.table.len(), |&(_, t)| t) };
        heap_reinsert(&mut self.heap, p, d, self.base, &self.act);
        d.backtrack_to(p, self.base);
        self.decs.clear();
        self.table.truncate(tlen);
        self.prop_pos = self.prop_pos.min(self.base);
        // 試作 `ENOMOTO_MIP_LINLEARN`: 始めまで戻すと始めの段の締めも消えるので、次の伝播で学んだ行を全部調べる
        self.lin.all = true;
    }

    /// 試作 `ENOMOTO_MIP_LCGSHARE` の `c`: 木の衝突のプールの節 (大域的に正しいもの) を、取り込みの印を付けて学んだ節のプールに足す。
    /// 写しを始めまで戻し、伝播を記録の始めから流し直す (見張りが成り立つ文字に置かれた節も調べられる)。足した本数を返す
    pub fn import_clauses(&mut self, p: &MipProblem, clauses: &[Vec<Lit>]) -> usize {
        if self.closed || clauses.is_empty() || self.d.is_none() {
            return 0;
        }
        self.to_base(p);
        let d = self.d.as_ref().unwrap();
        let mut k = 0usize;
        for c in clauses {
            if !c.is_empty() && self.pool.add_import(p, d, c) {
                k += 1;
            }
        }
        if k > 0 {
            self.prop_pos = 0;
        }
        k
    }

    /// 試作 `ENOMOTO_MIP_PRELCG` (analysis/prelcg_20261206): 学んだ節 (大域的に正しい衝突) のうち `keep` が真のものだけ残す
    /// (前処理で消えた列に触れる節を捨てる)。写しを始めまで戻し、伝播は記録の始めから流し直す。残した本数を返す
    pub fn retain_clauses(&mut self, p: &MipProblem, keep: impl Fn(&[Lit]) -> bool) -> usize {
        self.to_base(p);
        let cl: Vec<Vec<Lit>> = self.pool.live().map(|c| c.to_vec()).filter(|c| keep(c)).collect();
        self.pool = LitConflictPool::new_with(p.n, pool_cap(), true, true);
        if self.dup.is_some() {
            self.pool.rm_why = Some(Default::default());
        }
        let mut k = 0usize;
        for c in &cl {
            if self.pool.add(c, false) {
                k += 1;
            }
        }
        // 対称性の写しの節も捨てる (列が変わると約束が成り立つとは限らない)
        self.sym = None;
        self.spool = LitConflictPool::new_with(p.n, pool_cap(), true, true);
        self.ipool = LitConflictPool::new_with(p.n, pool_cap(), true, true);
        // 試作 `ENOMOTO_MIP_LINLEARN`: 学んだ線形の行も捨てる (列が変わりうる)。打ち切り値に頼る印の向き (`dep_mode`) は引き継ぐ
        let dm = self.lin.dep_mode;
        self.lin = super::linlearn::LinPool::new(p.n, pool_cap());
        self.lin.dep_mode = dm;
        if let Some(w) = self.raw.as_mut() {
            w.clear(p.n);
        }
        // 試作 `ENOMOTO_MIP_EQLIT`: 同値の行も捨てる (溜めの節から出たもの。列も変わりうる)
        self.eq_clear(p);
        self.propb_refresh(p);
        self.prop_pos = 0;
        k
    }

    /// 試作 `ENOMOTO_MIP_PRELCG`: 学んだ節の溜めを `clauses` (大域的に正しい衝突) だけで作り直す。確かめられない葉を外したノードの中だけの節
    /// ([`Self::is_tainted`]) を捨て、その印と確かめられない葉の数も戻す (外した葉はまた探す範囲に戻るので、以後の閉じる判定は正しい)。
    /// 写しを始めまで戻し、伝播は記録の始めから流し直す
    pub fn reset_pool(&mut self, p: &MipProblem, clauses: &[Vec<Lit>]) {
        self.to_base(p);
        self.pool = LitConflictPool::new_with(p.n, pool_cap(), true, true);
        if self.dup.is_some() {
            self.pool.rm_why = Some(Default::default());
        }
        for c in clauses {
            self.pool.add(c, false);
        }
        self.sym = None;
        self.spool = LitConflictPool::new_with(p.n, pool_cap(), true, true);
        self.ipool = LitConflictPool::new_with(p.n, pool_cap(), true, true);
        self.tainted = false;
        self.taint_from = 0;
        self.unknown_leaves = 0;
        // 試作 `ENOMOTO_MIP_EQLIT`: 同値の行も捨てる (前の溜めの節から出たもの)
        self.eq_clear(p);
        self.propb_refresh(p);
        self.prop_pos = 0;
    }

    /// 試作 `ENOMOTO_MIP_PRELCG`: 生きている学んだ節 (衝突) の写し
    /// 学んだ節の順位 ([`LitConflictPool::live_ranked`]、節の鍵 → 順位)
    pub fn clause_ranks(&self) -> Vec<(Vec<Lit>, f64)> {
        self.pool.live_ranked().into_iter().map(|(c, r)| (c.to_vec(), r)).collect()
    }

    /// 試作 `ENOMOTO_MIP_CLSIMP` ([`super::clause_simp::run`]): 学んだ節の溜めを包摂・vivification で簡単にする。写しを始めまで戻し、
    /// 伝播は記録の始めから流し直す。答え待ちの葉がある間 (`q`) は回さない
    pub fn simplify_clauses(&mut self, p: &MipProblem, logic: Option<&mut LogicView>) -> Option<super::clause_simp::Out> {
        if self.closed || self.d.is_none() || (self.leafq && self.issued > self.confirmed) {
            return None;
        }
        self.to_base(p);
        let mut d = self.d.take().unwrap();
        let r = super::clause_simp::run(p, &mut d, &mut self.pool, logic, self.base);
        self.d = Some(d);
        self.prop_pos = 0;
        r
    }

    pub fn live_clauses(&self) -> Vec<Vec<Lit>> {
        self.pool.live().map(|c| c.to_vec()).collect()
    }

    /// 試作 `ENOMOTO_MIP_PRELCG` (analysis/prelcg_20261206): プロービングを探索役の手として行う。`cols` の 0-1 列を順に、写しの始めの
    /// 固定点 (学んだ節の伝播を含む) から深さ 1 の決定 x = 0・x = 1 として置き、行・学んだ節・論理の制約で固定点まで伝播し、戻る前に結果を記録する。
    /// - 片側が矛盾: 失敗リテラル (深さ 1 の矛盾で学ぶ節 ¬(x = v) と同じ)。長さ 1 の衝突として節の溜めに足し、始めの固定点で締める。
    /// - 両側が矛盾: 問題に解がない (打ち切り値を使わないので実行不能)。閉じる。
    /// - 両側とも成り立つ: 両側に共通の整数列の境界は締め (長さ 1 の衝突として足す)、0-1 列の両側の値から同値 x = y・x = 1 − y を出し、
    ///   片側の含意 (x = v なら y = w) を衝突の組 (x = v と y = 1 − w は同時に成り立たない) として返す。
    /// `budget_ticks` (手間) を越えたら止める (調べた列の数を返す)。打ち切り値は使わない (前処理の道具は実行可能性の推論だけ)
    /// 衝突の組 (0-1 列の文字 `2j` = x_j、`2j + 1` = 1 − x_j。同時に 1 にならない。[`MipProblem::conflict_edges`] と同じ形) を、探索役の定義域の
    /// 含意の表 ([`Domain::add_implications`]。理由は衝突の解析で説明できる) に入れ、伝播に使う (プロービングの融合の段 2: 普通のプロービングが
    /// 含意として伝播に使う組を、探索役も知る)。学んだ節の溜めには入れない (本数の上限で上書きされる)。入れた数を返す
    /// `probe_cap` の今の手間 (診断)
    pub fn probe_pwork(&self) -> f64 {
        match (self.probe_cap.as_ref(), self.d.as_ref()) {
            (Some(c), Some(d)) if c.start.0 != u64::MAX => c.pwork(d, self.impl_edges.len()),
            _ => 0.0,
        }
    }

    /// 診断: 探索役の定義域の含意の表による [境界の変更の数, 含意で矛盾した数] ([`super::domain::Domain::impl_hits`])
    pub fn impl_hits(&self) -> [u64; 2] {
        self.d.as_ref().map_or([0; 2], |d| d.impl_hits)
    }

    pub fn add_conflict_pairs(&mut self, p: &MipProblem, pairs: &[(u32, u32)]) -> usize {
        let Some(d) = self.d.as_mut() else { return 0 };
        let ok: Vec<(u32, u32)> = pairs.iter().map(|&(a, b)| (a.min(b), a.max(b))).filter(|&(a, b)| a / 2 != b / 2 && ((b / 2) as usize) < p.n && self.impl_seen.insert(pair_key(a, b))).collect();
        self.impl_edges.extend_from_slice(&ok);
        let all = std::mem::take(&mut self.impl_edges);
        d.reset_implications(p, &all);
        self.impl_edges = all;
        self.prop_pos = 0;
        ok.len()
    }

    /// 試作 `ENOMOTO_MIP_PRBPAR` ([`super::prelcg::prbpar`]): 探りの写しを作る。`dom`・`phase` はこの探索役を作ったときのもの。
    /// 写しは、今までの探り ([`Self::probe_sweep`]) が見つけた長さ 1 の衝突・連続列の共通の境界・組 (含意の表) を持って始まる
    /// (学んだ節はプロービングでは足さないので、これで探りの始めの状態と同じ)
    pub fn probe_fork(&self, p: &MipProblem, dom: &Domain, phase: Vec<f64>) -> Engine {
        let mut e = Engine::new(p, dom, phase, true);
        e.probe_full = self.probe_full;
        if self.closed || self.d.is_none() {
            e.closed = true;
            return e;
        }
        e.add_conflict_pairs(p, &self.impl_edges);
        for &u in &self.probe_units {
            e.pool.add(&[u], false);
        }
        e.probe_units = self.probe_units.clone();
        e.probe_cont = self.probe_cont.clone();
        e
    }

    /// 試作 `ENOMOTO_MIP_PRBPAR`: 写しの探りの結果 (長さ 1 の衝突・連続列の共通の境界・組) を取り込む。次の探りの始めに当たる
    pub fn probe_absorb(&mut self, p: &MipProblem, units: &[Lit], cont: &[(usize, f64, f64)], edges: &[(u32, u32)]) {
        if self.closed || self.d.is_none() {
            return;
        }
        let mut have: crate::fixhash::HashSet<(usize, bool, u64)> = self.probe_units.iter().map(|&(j, up, v)| (j, up, v.to_bits())).collect();
        for &u in units {
            if have.insert((u.0, u.1, u.2.to_bits())) {
                self.pool.add(&[u], false);
                self.probe_units.push(u);
            }
        }
        self.probe_cont.extend_from_slice(cont);
        if self.probe_full && !edges.is_empty() {
            self.add_conflict_pairs(p, edges);
        }
    }

    /// 試作 `ENOMOTO_MIP_PRBPAR`: `probe_cap` の使った手間と、足した組の数 (どちらも上限の始めから)
    pub fn probe_cap_used(&self) -> (f64, usize) {
        match self.probe_cap.as_ref() {
            Some(c) if c.start.0 != u64::MAX => (self.probe_pwork(), self.impl_edges.len().saturating_sub(c.start.3)),
            _ => (0.0, 0),
        }
    }

    /// 試作の診断 `ENOMOTO_MIP_PRELCG_KNUTH` ([`knuth_dives`]): 今の探索役の定義域 (始めの段) と節の溜めの写しで潜る
    pub fn knuth_now(&self, p: &MipProblem, obj: &[(usize, f64)], u: f64) -> Option<(f64, f64, f64, f64)> {
        let d = self.d.as_ref()?;
        Some(knuth_dives(p, d, self.base, &self.pool, obj, u, knuth_k()))
    }

    /// 試作 `ENOMOTO_MIP_PRBSIMPLE=文字` (既定では使わない。analysis/worse_slow_20261212、利用者の案「各 0-1 列を 0 と 1 に固定して LCG の伝播を
    /// 回すだけで十分では」): `probe_full` の探りから部品を外す。
    /// - `f`: 片側の伝播の 2 段目 (連続列の細かい締めを固定点まで) を回さない (neos-1122047 では探りの秒の 9 割がここ)
    /// - `c`: 連続列の変化を記録しない (両側に共通の連続列の境界・連続列への片側の含意を出さない)
    /// - `n`: 探りの中の短い 0-1 行の列挙をしない
    /// `fcn` で「0-1 の固定・一般整数の締め・0-1 どうしの組と同値だけ」の簡素な形。
    /// 既定は `fcn` (2026-12-12、HEAD5 の指示。P58+lcgproof 60 秒で 1T・4T とも sgm10 0.981、M の探りが 1 秒以上の 11 問 4T 600 秒で 0.985。
    /// 既知の悪化: neos-911970 (連続列への含意 270 → 0 で後のカットが減る)・drayage-25-23。analysis/worse_slow_20261212 の 4 節)。
    /// 2026-12-23 (利用者の了承・HEAD5 の依頼、analysis/nodesep_20261222 の 5.20 節): 既定を `fn` に (`c` を外し、連続列の変化を記録して
    /// 連続列への含意を残す)。implied bound カットの採り方の `ENOMOTO_MIP_IBYLD=hc` ([`super::ibyld`]) と組で既定。12-12 の前の既定は `=fcn`。
    /// `=0`・`off` で前の形 (全部回す)
    pub fn probe_simple(c: char) -> bool {
        // 診断 `ENOMOTO_MIP_PRBSIMPLE_SUB` ([`super::SubPreGuard`]): サブ MIP の前処理の間だけ別の値
        if let Some(v) = super::prbsimple_sub() {
            return v.is_some_and(|v| v.contains(c));
        }
        env_def!("ENOMOTO_MIP_PRBSIMPLE", "fn").is_some_and(|v| v.contains(c))
    }

    /// `ENOMOTO_MIP_PRBENUM=文字` (既定は `bm`、下の注記。`a`・`o`・`c` は試作。`b` でない止め方 (`k` と、行の数・空振りの上限) は 2026-12-24 に消した (analysis/removeA_20261224)。analysis/worse_slow_20261212 の型 P1、ex9・ns1760995): PRELCG `P` の巡の列挙の扱い。
    /// - `b` (analysis/presolvegap_20261213 の案 N1): 巡の列挙を、列の探りと同じ手間の上限 ([`ProbeCap`]) だけで止める (新しい閾値なし)。
    ///   net12 は決め手の行が並びの 600 番より後ろにあり、`z` の止め (16 行) では届かない
    /// - `c` (`b` と組み合わせる。presolvegap_20261213 の 5 節の (i)・(ii)): 列挙は PRELCG `P` の 1 回の呼び出しの 1 巡目だけにし、
    ///   列挙の固定・締めは列の探りの成果に数えない (成果の後の上限 `cap1` に上げない。mzzv42z で列挙の 897 個の締めが列の探りを延ばしていた)
    /// - `m` (`b` と組み合わせる。presolvegap_20261213 の 7 節): 列挙の結果を呼び出しをまたいで持ち越し、前の列挙で成果 (締め・同値な組) が
    ///   なかった行で、行が変わっていない (固定されていない列と係数・固定された列の寄与・両辺が同じ) ものを候補から外す ([`super::ENUM_MEMO`])
    /// - `o` (同じく案 N2): 列挙の候補の行を、列の含意の数 (x = 1 側 × x = 0 側) の平均の大きい順に並べる (HiGHS の並べ方に寄せる)
    /// - `a`: 巡の列挙を列の調べの後に回す (列の調べで分かった含意を列挙の伝播に使う。普通のプロービングの「プロービングの後の列挙」と同じ順)
    /// 既定は `bm` (2026-12-14、利用者の決定。analysis/presolvegap_20261213 の 7・8 節)。`b` がなければ (`=0`・`off` を含む) 列挙しない
    pub fn prbenum(c: char) -> bool {
        env_def!("ENOMOTO_MIP_PRBENUM", "bm").is_some_and(|v| v.contains(c))
    }

    /// 試作 `ENOMOTO_MIP_PRBIMPL=1` (既定では使わない。analysis/nodesep_20261222 の 5.20 節、HEAD5 の依頼): `PRBSIMPLE` の `c`
    /// (既定) のままでも、0-1 列を固定して伝播したあとの連続列の上下界の変化を片側の含意 (`out.implied`) としてだけ残す。
    /// 理由はたどらず、変化を読むだけ。両側に共通の連続列の境界 (`out.cont`、前処理の縮約) は `c` のとおり出さない。
    /// (列, 0-1 列, 向き) ごとに最も締まった 1 本だけ持ち、今の境界より弱いものを捨てるのは後段 (`prelcg.rs` の `best`) が既にする。
    /// 全体の上限は [`prbimpl_cap`]。`c` が止めていたのは記録だけで、伝播の手間 (`f` が止める 2 段目を含む) は変わらない
    pub fn prbimpl() -> bool {
        env_str!("ENOMOTO_MIP_PRBIMPL").is_some_and(|v| v == "1")
    }
}

/// [`Engine::prbimpl`] の含意の数の上限: HiGHS 1.16.1 の可変上下界の上限
/// `HighsImplications::calcMaxVarBounds` (highs/mip/HighsImplications.h、`5000000 + 10 * numcol`、`tooManyVarBounds` で足すのを止める) と同じ値
pub(super) fn prbimpl_cap(ncols: usize) -> usize {
    5_000_000 + 10 * ncols
}

impl Engine {

    pub fn probe_sweep(&mut self, p: &MipProblem, mut logic: Option<&mut LogicView>, cols: &[usize], budget_ticks: f64, out: &mut ProbeOut) -> usize {
        if self.closed || self.d.is_none() {
            return 0;
        }
        let t0 = crate::ticks::total();
        self.to_base(p);
        let mut d = self.d.take().unwrap();
        // `probe_full`: 両側の伝播では連続列も細かい締めを採る (固定点まで。既定の伝播は幅の 30% 以上の締めだけ採るので、締めの順で
        // 止まる所が変わり、普通のプロービングの締め・含意を取りこぼす。固定点はどの順の途中よりも強い)。返す前に戻す
        let cont_frac0 = d.cont_frac;
        // 診断 `ENOMOTO_MIP_PRBCMP_FRAC=x`: 2 段目の連続列の締め幅を x にする (既定 0 = 固定点まで)
        let fine_frac: f64 = env_str!("ENOMOTO_MIP_PRBCMP_FRAC").and_then(|v| v.parse().ok()).unwrap_or(0.0);
        // 固定点まで伝播する (行・学んだ節・論理の制約)。矛盾なら `Some(false)`、手間の予算を越えて途中で止めたら `None`
        // (連続列の境界の締めが収束しない問題がある。止めたら固定点ではないので何も結論しない)
        // `probe_full`: 行の伝播が 1 回の手間の上限 (`ENOMOTO_T_DOMAIN_PROP_WORK_MULT`) で途中で止まったら、そこまでの締めで止める
        // (普通のプロービングも各側の伝播は 1 回で、上限で止まった残りは回さない。繰り返すと連続列の長い締めの連鎖を最後までたどり、
        // supportcase26 で普通の 50 倍の手間になった)。途中まででも締めは正しい
        // `probe_full` の伝播は 2 段: 1 段目は既定の締めの規則 (連続列は幅の 30% 以上の締めだけ。普通のプロービングと同じ) で固定点まで。
        // 1 段目が手間の上限で止まらずに終わったら、2 段目として連続列も細かい締めを採り (`fine_frac`)、1 段目で変わった列の行から伝播を
        // 続ける。1 段目は普通の側と同じ所まで締め、2 段目はその先 (固定点) まで締める (どの締めの順の途中よりも強い)。どちらかの段が
        // 上限で止まったら、そこまでの締めで止める
        let full = self.probe_full;
        // `side`: プロービングの片側の伝播か。2 段目はそこでだけ回す (根の伝播で細かく締めると、根の連続列の幅が細かく狭まり、各側の
        // 1 段目 (幅の割合で決まる締め) が小さな締めを長く続ける。supportcase26 で 1 列あたり普通の約 600 倍の手間になった)
        // 診断の内訳: 2 段目を始めた時刻と、段ごとの秒
        let fine_at: std::cell::Cell<Option<std::time::Instant>> = std::cell::Cell::new(None);
        let phase_secs: std::cell::Cell<[f64; 2]> = std::cell::Cell::new([0.0; 2]);
        let sweep_t0 = std::time::Instant::now();
        let fix_inner = |d: &mut Domain, pool: &mut LitConflictPool, logic: &mut Option<&mut LogicView>, from: usize, side: bool| -> Option<bool> {
            let mut pos = from;
            // 予算が無限 (置き換え `P` の道) なら手間の時計を読まない。読んでも決して真にならず、行を 1 本取り出すたびの
            // `ticks::total` (スレッド局所の数えの和) が ex9 の `P` の命令の 22% を占めていた (analysis/prepass1_20261222 の 2.3 節)
            let finite = budget_ticks.is_finite();
            let mut halt = || finite && crate::ticks::total() - t0 > budget_ticks;
            let mut fine = false;
            // 2 段目の手間 (行の走査) は 1 段目の手間まで (2 段目を足しても各側の手間は高々 2 倍)
            let w_start = d.debug_work();
            let mut w_fine = (0u64, 0u64);
            if full {
                d.cont_frac = cont_frac0;
            }
            loop {
                if fine && d.debug_work() - w_fine.0 > w_fine.1 {
                    return Some(true);
                }
                let s0 = d.stack_len();
                d.set_external(false);
                let wc0 = super::domain::work_cuts();
                match d.propagate_stop(p, &mut halt) {
                    None => return None,
                    Some(false) => return Some(false),
                    Some(true) => {}
                }
                if full && super::domain::work_cuts() != wc0 {
                    return Some(true);
                }
                if d.creeping(p, s0, wc0, "probing") {
                    return None;
                }
                if pool.propagate_tag(p, d, pos.min(s0), None).is_err() {
                    d.set_external(false);
                    return Some(false);
                }
                d.set_external(false);
                if let Some(l) = logic.as_deref_mut() {
                    if l.propagate(p, d, pos.min(s0)).is_err() {
                        return Some(false);
                    }
                }
                pos = s0;
                if d.infeasible {
                    return Some(false);
                }
                if d.stack_len() == s0 {
                    if full && side && !fine && !Self::probe_simple('f') {
                        fine = true;
                        fine_at.set(Some(std::time::Instant::now()));
                        w_fine = (d.debug_work(), d.debug_work() - w_start);
                        d.cont_frac = Some(fine_frac);
                        d.requeue_since(p, from);
                        continue;
                    }
                    return Some(true);
                }
                if halt() {
                    return None;
                }
            }
        };
        let fix = |d: &mut Domain, pool: &mut LitConflictPool, logic: &mut Option<&mut LogicView>, from: usize, side: bool| -> Option<bool> {
            let t = std::time::Instant::now();
            fine_at.set(None);
            let r = fix_inner(d, pool, logic, from, side);
            let mut ps = phase_secs.get();
            match fine_at.get() {
                Some(tf) => {
                    ps[0] += tf.duration_since(t).as_secs_f64();
                    ps[1] += tf.elapsed().as_secs_f64();
                }
                None => ps[0] += t.elapsed().as_secs_f64(),
            }
            phase_secs.set(ps);
            r
        };
        let r0 = fix(&mut d, &mut self.pool, &mut logic, 0, false);
        if r0.is_none() {
            d.backtrack_to(p, self.base);
            d.infeasible = false;
            d.conflict = None;
            d.cont_frac = cont_frac0;
        self.d = Some(d);
            out.ticks += crate::ticks::total() - t0;
            return 0;
        }
        if r0 == Some(false) {
            self.closed = true;
            out.infeasible = true;
            d.backtrack_to(p, self.base);
            d.cont_frac = cont_frac0;
        self.d = Some(d);
            return 0;
        }
        // `probe_full`: 前の呼び出しで見つけた長さ 1 の衝突を当てる
        if self.probe_full && !(self.probe_units.is_empty() && self.probe_cont.is_empty()) {
            for &(k, up, v) in &self.probe_units {
                d.set_external(false);
                if up {
                    d.tighten_lower(p, k, v + 1.0);
                } else {
                    d.tighten_upper(p, k, v - 1.0);
                }
            }
            // 連続列の両側に共通の境界も当て直す (普通のプロービングも締めた境界から後の列を試す)
            for &(k, l, u) in &self.probe_cont {
                d.set_external(false);
                if l > d.lo[k] {
                    d.tighten_lower(p, k, l);
                }
                if u < d.up[k] {
                    d.tighten_upper(p, k, u);
                }
            }
            match fix(&mut d, &mut self.pool, &mut logic, 0, false) {
                Some(true) => {}
                Some(false) => {
                    self.closed = true;
                    out.infeasible = true;
                    d.backtrack_to(p, self.base);
                    d.cont_frac = cont_frac0;
        self.d = Some(d);
                    return 0;
                }
                None => {
                    d.backtrack_to(p, self.base);
                    d.infeasible = false;
                    d.conflict = None;
                    d.cont_frac = cont_frac0;
        self.d = Some(d);
                    out.ticks += crate::ticks::total() - t0;
                    return 0;
                }
            }
        }
        // `probe_enum`: 短い 0-1 行の列挙 (写しの定義域で回し、どの解でも成り立つ境界は長さ 1 の衝突 (連続列は共通の境界)、
        // どの解にも現れない文字の組は含意の表、どの解でも同じ・逆の列の組は同値として、探索役に入れる)
        let enum_t0 = std::time::Instant::now();
        // `ENOMOTO_MIP_PRBENUM` の `b` (既定) ([`Self::prbenum`]): `PRBSIMPLE` の `n` があっても列挙を回し、列の探りと同じ手間の上限 (`probe_cap`) で止める。
        // 上限の数えの始めを列挙の前に置く (列挙の手間も列の探りと同じ予算から使う)。上限に届いていれば列挙しない
        let pb = Self::prbenum('b') && self.probe_cap.is_some();
        let pcap = if pb {
            self.probe_cap.as_mut().and_then(|c| {
                if c.start.0 == u64::MAX {
                    c.start = (d.debug_work(), super::domain::act_work(), super::domain::chg_count(), self.impl_edges.len());
                }
                let base = if c.gained { c.cap1 } else { c.cap0 };
                // `ENOMOTO_MIP_PRBEXT`: 列挙の上限も max(上限, 2 × 最後に得が出た時点の手間) にする (列挙の中で得が出れば列挙が延ばす)。
                // `ENOMOTO_MIP_PRBEXT2` の `f` ([`super::prbext_enum_on`]) なら、この求解の最初の `P` だけ
                let base = if super::prbext_enum_on() { base.max(2.0 * c.last_gain_pw) } else { base };
                super::ENUM_LAST_GAIN_PW.with(|g| g.set(if super::prbext_enum_on() { c.last_gain_pw } else { 0.0 }));
                let lim = base - c.w[3] * self.impl_edges.len().saturating_sub(c.start.3) as f64;
                (!c.stopped && c.pwork(&d, self.impl_edges.len()) < base).then_some(([c.w[0], c.w[1], c.w[2]], (c.start.0, c.start.1, c.start.2), lim))
            })
        } else {
            None
        };
        let run_enum = self.probe_full && std::mem::take(&mut self.probe_enum);
        if let Some(pcap) = pcap.filter(|_| run_enum) {
            let bin0: Vec<bool> = (0..p.n).map(|j| p.is_int[j] && d.lo[j] == 0.0 && d.up[j] == 1.0).collect();
            let (mut eq, mut ed) = (Vec::new(), Vec::new());
            let mut d2 = d.clone();
            let ec = (!self.enum_clauses.is_empty()).then(|| super::EnumClauses::new(&self.enum_clauses));
            let res = super::enumerate_rows(p, &mut d2, &bin0, Some(&mut eq), Some(&mut ed), ec.as_ref(), &pcap);
            // `ENOMOTO_MIP_PRBEXT`: 列挙で最後に得が出た時点の手間を、列の探りの上限に引き継ぐ
            if super::prbext_on() {
                let g = super::ENUM_LAST_GAIN_PW.with(|g| g.get());
                if let Some(c) = self.probe_cap.as_mut() {
                    c.last_gain_pw = c.last_gain_pw.max(g);
                }
            }
            drop(d2);
            let ok = match res {
                None => false,
                Some((wc, _, _)) => {
                    // `b`: 列挙の固定・締めも列の探りの成果と同じに数える (成果の後の上限 `cap1`・巡の続き)
                    if !wc.is_empty() && !Self::prbenum('c') {
                        if let Some(c) = self.probe_cap.as_mut() {
                            c.contingent += wc.len() as f64;
                            c.gained = true;
                        }
                    }
                    let l0 = d.stack_len();
                    for (k, upper, v) in wc {
                        d.set_external(false);
                        if p.is_int[k] {
                            // 上限 v は {x_k >= v + 1} が偽、下限 v は {x_k <= v − 1} が偽
                            let u: Lit = if upper { (k, false, v + 1.0) } else { (k, true, v - 1.0) };
                            if (upper && v < d.up[k]) || (!upper && v > d.lo[k]) {
                                self.pool.add(&[u], false);
                                out.units.push(u);
                                self.probe_units.push(u);
                            }
                        } else {
                            let (l, h) = if upper { (d.lo[k], v) } else { (v, d.up[k]) };
                            out.cont.push((k, l, h));
                            self.probe_cont.push((k, l, h));
                        }
                        if upper {
                            d.tighten_upper(p, k, v);
                        } else {
                            d.tighten_lower(p, k, v);
                        }
                    }
                    let mut new_pairs: Vec<(u32, u32)> = Vec::new();
                    for (a, b) in ed {
                        let e = (a.min(b), a.max(b));
                        out.edges.push(e);
                        if self.impl_seen.insert(pair_key(e.0, e.1)) {
                            new_pairs.push(e);
                        }
                    }
                    if !new_pairs.is_empty() {
                        d.add_implications(p.n, &new_pairs);
                        self.impl_edges.extend_from_slice(&new_pairs);
                    }
                    out.equiv.extend(eq);
                    fix(&mut d, &mut self.pool, &mut logic, l0, false) != Some(false)
                }
            };
            if !ok {
                self.closed = true;
                out.infeasible = true;
                d.backtrack_to(p, self.base);
                d.cont_frac = cont_frac0;
                self.d = Some(d);
                return 0;
            }
        }
        out.secs[2] += enum_t0.elapsed().as_secs_f64();
        // `ENOMOTO_MIP_PRBENUM`: 列の調べの得と手間を数え始める
        let mut lvl0 = d.stack_len();
        let mut done = 0usize;
        // 列ごとの印 (重複を除く) と、x_j = 1 の側の境界の密な配列
        // (前の呼び出しの配列を使い回す。印は前の続きの値なので消さなくてよい。列の数が違うか、印の値を使い切りそうなら作り直す)
        let (mut marks, mut side_b, mut stamp) = (std::mem::take(&mut self.probe_scratch.marks), std::mem::take(&mut self.probe_scratch.side_b), self.probe_scratch.stamp);
        if marks.len() != p.n || side_b.len() != p.n || stamp > u32::MAX / 2 {
            marks = vec![0; p.n];
            side_b = vec![(0.0, 0.0); p.n];
            stamp = 0;
        }
        // 片側の含意の数の上限 ([`prbimpl_cap`]、HiGHS と同じ値。普通のプロービングで最も多い unitcal_7 の 50 万本より大きい)
        let imp_cap = prbimpl_cap(p.n_full());
        if let Some(c) = self.probe_cap.as_mut() {
            if c.start.0 == u64::MAX {
                c.start = (d.debug_work(), super::domain::act_work(), super::domain::chg_count(), self.impl_edges.len());
            }
            if prbclq_on() && c.spp_of.is_none() {
                let so = spp_rows_of(p);
                let mut len = vec![0u32; p.rows.len()];
                for rs in &so {
                    for &r in rs {
                        len[r as usize] += 1;
                    }
                }
                c.spp_cnt = vec![0; len.len()];
                c.spp_len = len;
                c.spp_of = Some(so);
            }
        }
        // 試作 `ENOMOTO_MIP_PRBCLQ=2`: 窓の標本を前に出すので、列の順を手元に写して回す
        let mut order: Vec<usize> = cols.to_vec();
        let mut pos = 0usize;
        while pos < order.len() {
            let mut j = order[pos];
            pos += 1;
            let t_col = crate::ticks::total();
            if crate::ticks::total() - t0 > budget_ticks {
                break;
            }
            // 前処理の止めの合図 (期限・取り消し、[`super::presolve_stop`]) を列ごとに見る。呼び手 (`lcg_probe`) は 256 列の塊ごとにしか
            // 見ないので、1 列が重い問題では期限を大きく越えていた (ns1760995 1T: 1 列 0.35 秒、塊 1 つで約 90 秒。600 秒の上限で 670 秒で返った、
            // analysis/det1tfg_20261222 の 9 節)
            if super::presolve_stop() {
                break;
            }
            if j >= p.n || !p.is_int[j] || !(d.lo[j] == 0.0 && d.up[j] == 1.0) {
                continue;
            }
            // `probe_cap`: 普通のプロービングと同じ上限で止める (普通と同じく 16 列ごとに見る)
            if let Some(c) = self.probe_cap.as_mut() {
                if env_str!("ENOMOTO_MIP_PRBCMP_CAPDBG").is_some() && c.probed % 16 == 0 {
                    // PRBEXT の延長の様子 (analysis/det1tfg_20261222 の 9.2 節): 最後に得が出た時点の手間 `lg`・基準の上限 `base`・得の累計
                    // (この呼び出しの固定・連続の締め・同値・組) と前処理の期限までの残りの秒
                    eprintln!(
                        "MIP: PRBCMP capdbg probed {} pwork {:.3e} contingent {} ticks {:.3e} lg {:.3e} base {:.3e} gained {} units {} cont {} equiv {} edges {} left {:.1}",
                        c.probed,
                        c.pwork(&d, self.impl_edges.len()),
                        c.contingent,
                        crate::ticks::total() - t0,
                        c.last_gain_pw,
                        if c.gained { c.cap1 } else { c.cap0 },
                        c.gained,
                        out.units.len(),
                        out.cont.len(),
                        out.equiv.len(),
                        out.edges.len(),
                        super::presolve_deadline().map_or(f64::INFINITY, |dl| dl.saturating_duration_since(std::time::Instant::now()).as_secs_f64())
                    );
                }
                // 試作 `=2v` ([`prbclq_viol`]): 窓を始める所 (基準の上限を越え、クリークの成果がある所) で LP の点を得て、基準の段の組を
                // 同じ物差し (破れの増え) で数え直す。LP の手間も窓の手間 (釣り合いの止め) に数える
                if prbclq_viol() && c.probed % 16 == 0 && !c.stopped && c.clq_win.is_none() && c.lp_x.is_none() && c.clq_gain > 0 && c.pre_eff.is_some() {
                    let pw = c.pwork(&d, self.impl_edges.len());
                    if pw > if c.gained { c.cap1 } else { c.cap0 } {
                        c.clq_bal = Some(crate::ticks::total());
                        c.clq_bal_at = Some(std::time::Instant::now());
                        let tl = std::time::Instant::now();
                        c.lp_x = if super::presolve_stop() { None } else { clq_lp_point(p, &d) };
                        if let Some(x) = c.lp_x.as_ref() {
                            let mut pairs: Vec<u64> = c.spp_seen.iter().copied().collect();
                            pairs.sort_unstable();
                            let mut v = 0.0;
                            for jr in pairs {
                                v += clq_viol_add(p, &d, x, &mut c.spp_x, (jr & 0xffff_ffff) as u32, (jr >> 32) as usize);
                            }
                            c.viol_base = (v, c.probed as f64);
                        }
                        if env_str!("ENOMOTO_MIP_LOG").is_some() {
                            eprintln!("MIP: PRBCLQ 2v: LP point {} ({:.2}s), base violation {:.3e} over {} columns ({} pairs)", c.lp_x.is_some(), tl.elapsed().as_secs_f64(), c.viol_base.0, c.probed, c.spp_seen.len());
                        }
                    }
                }
                if c.stopped || (c.probed % 16 == 0 && (c.probed as f64 >= c.contingent || c.over_cap(c.pwork(&d, self.impl_edges.len()), self.impl_edges.len()))) {
                    c.stopped = true;
                    break;
                }
                // `=2v`: 窓では、LP の点 x* が 0 の列は探らずに飛ばす (x*_j = 0 の足し手は根の LP の点を切らない。sprint02 では基準の段で
                // 探った列の x* が全部 0 で、x* が正の 0-1 列 (10190 列のうち 449) は探りの順の後ろの塊にあった)。無作為の標本は引かない
                if prbclq_viol() && c.clq_win.is_some() {
                    if let Some(x) = c.lp_x.as_ref() {
                        c.clq_sample = 0;
                        if !(j < x.len() && x[j] > 0.0) {
                            continue;
                        }
                    }
                }
                if c.clq_sample > 0 {
                    // 窓の標本: まだ探っていない列 (order[pos - 1..]) から無作為に選び、残りの順を保ったまま前に出す
                    let rest = &order[pos - 1..];
                    let m = std::mem::take(&mut c.clq_sample).min(rest.len());
                    let mut idx: Vec<usize> = (0..rest.len()).collect();
                    for t in 0..m {
                        let r = t + ((clq_unif(&mut c.clq_rng) * (idx.len() - t) as f64) as usize).min(idx.len() - t - 1);
                        idx.swap(t, r);
                    }
                    let mut pick = vec![false; rest.len()];
                    for &t in &idx[..m] {
                        pick[t] = true;
                    }
                    let mut head: Vec<usize> = idx[..m].iter().map(|&t| rest[t]).collect();
                    head.extend(rest.iter().enumerate().filter(|&(t, _)| !pick[t]).map(|(_, &q)| q));
                    order.truncate(pos - 1);
                    order.extend(head);
                    j = order[pos - 1];
                    if j >= p.n || !p.is_int[j] || !(d.lo[j] == 0.0 && d.up[j] == 1.0) {
                        continue;
                    }
                }
                c.probed += 1;
            }
            done += 1;
            // side[v]: x_j = v の後に変わった整数列の境界 (列, 下限, 上限)。None は矛盾
            let mut side: [Option<Vec<(usize, f64, f64)>>; 2] = [None, None];
            let mut halted = false;
            for v in 0..2 {
                let mark = d.stack_len();
                d.set_external(false);
                if v == 0 {
                    d.tighten_upper(p, j, 0.0);
                } else {
                    d.tighten_lower(p, j, 1.0);
                }
                match fix(&mut d, &mut self.pool, &mut logic, mark, true) {
                    Some(true) => {
                        // 変わった列を 1 回ずつ (印の配列で重複を除く。普通のプロービングの密な配列と同じ形)
                        stamp += 1;
                        // 試作 `PRBIMPL` ([`Self::prbimpl`]): `c` のままでも連続列の変化を集める (片側の含意にだけ使う)
                        let full = self.probe_full && (!Self::probe_simple('c') || Self::prbimpl());
                        let mut ch: Vec<(usize, f64, f64)> = Vec::new();
                        for (k, _, _) in d.changes_since(mark) {
                            if k != j && (full || p.is_int[k]) && marks[k] != stamp {
                                marks[k] = stamp;
                                ch.push((k, d.lo[k], d.up[k]));
                            }
                        }
                        side[v] = Some(ch);
                    }
                    Some(false) => {}
                    None => halted = true,
                }
                d.backtrack_to(p, mark);
                d.infeasible = false;
                d.conflict = None;
                if halted {
                    break;
                }
            }
            // 予算で途中で止めた列からは何も結論しない
            if halted {
                done -= 1;
                break;
            }
            // 診断 `ENOMOTO_MIP_PRBCMP_DBG=列`: その列の両側の変化を出す
            if self.probe_full && env_str!("ENOMOTO_MIP_PRBCMP_DBG").and_then(|v| v.parse::<usize>().ok()) == Some(j) {
                eprintln!("MIP: PRBCMP dbg col {j}: side0 {:?} side1 {:?}", side[0], side[1]);
            }
            let mut units: Vec<Lit> = Vec::new();
            // 連続列の両側に共通の境界 (`probe_full`): その場で定義域に入れ、後の列はそこから試す (普通のプロービングと同じ)
            let mut conts: Vec<(usize, f64, f64)> = Vec::new();
            match (&side[0], &side[1]) {
                (None, None) => {
                    self.closed = true;
                    out.infeasible = true;
                    break;
                }
                (None, Some(_)) => units.push((j, true, 0.0)),
                (Some(_), None) => units.push((j, false, 1.0)),
                (Some(a), Some(b)) => {
                    // x_j = 1 の側の変化を密な配列に (印が今の値の列だけ有効)
                    stamp += 1;
                    for &(k, l, u) in b {
                        marks[k] = stamp;
                        side_b[k] = (l, u);
                    }
                    for &(k, l0, u0) in a {
                        if marks[k] == stamp {
                            let (l1, u1) = side_b[k];
                            let (lo, up) = (l0.min(l1), u0.max(u1));
                            // 連続列 (`probe_full` のときだけ記録される): 両側に共通の境界は前処理の縮約として返す
                            if !p.is_int[k] {
                                // 試作 `PRBIMPL`: `c` のときは両側に共通の境界を出さない (前の既定と同じ前処理にする)
                                if Self::probe_simple('c') {
                                    continue;
                                }
                                let tol = |x: f64| 1e-9 * (1.0 + x.abs());
                                let nlo = if lo > d.lo[k] + tol(d.lo[k]) { lo } else { d.lo[k] };
                                let nup = if up < d.up[k] - tol(d.up[k]) { up } else { d.up[k] };
                                if nlo > d.lo[k] || nup < d.up[k] {
                                    out.cont.push((k, nlo, nup));
                                    conts.push((k, nlo, nup));
                                }
                                continue;
                            }
                            if lo > d.lo[k] {
                                units.push((k, true, lo - 1.0));
                            }
                            if up < d.up[k] {
                                units.push((k, false, up + 1.0));
                            }
                            // 0-1 列の同値: 両側で逆の値に固定 (x = 0 で y = a、x = 1 で y = 1 − a)
                            if d.lo[k] == 0.0 && d.up[k] == 1.0 && l0 == u0 && l1 == u1 && l0 != l1 {
                                out.equiv.push((j, k, l0 == 1.0));
                            }
                        }
                    }
                    // 片側の含意を衝突の組に (0-1 列だけ): x_j = v かつ x_k = 1 − w は成り立たない
                    let mut new_pairs: Vec<(u32, u32)> = Vec::new();
                    // 試作 `ENOMOTO_MIP_PRBCLQ=2`: この列の探りで出た新しい組 (まだ知られていない 0-1 の含意) の数 (記録の上限によらない。比の分母)
                    let mut n_found = 0usize;
                    for (v, s) in [(0u32, a), (1u32, b)] {
                        let lj = 2 * j as u32 + (1 - v);
                        for &(k, l, u) in s {
                            if p.is_int[k] && d.lo[k] == 0.0 && d.up[k] == 1.0 && l == u {
                                let w = l as u32;
                                // x_k = 1 − w の文字: 1 − w = 1 なら 2k、0 なら 2k + 1
                                let lk = 2 * k as u32 + w;
                                if !self.impl_seen.contains(&pair_key(lj.min(lk), lj.max(lk))) {
                                    n_found += 1;
                                }
                                // `probe_cap` の組の上限に届いたら記録しない (普通のプロービングと同じ)
                                if self.probe_cap.as_ref().is_some_and(|c| !c.edge_room(self.impl_edges.len() + new_pairs.len())) {
                                    if let Some(c) = self.probe_cap.as_mut() {
                                        if c.gained {
                                            c.edge_drop.1 += 1;
                                        } else {
                                            c.edge_drop.0 += 1;
                                        }
                                    }
                                    continue;
                                }
                                out.edges.push((lj.min(lk), lj.max(lk)));
                                if self.probe_full && self.impl_seen.insert(pair_key(lj.min(lk), lj.max(lk))) {
                                    new_pairs.push((lj.min(lk), lj.max(lk)));
                                }
                            } else if self.probe_full && !(p.is_int[k] && d.lo[k] == 0.0 && d.up[k] == 1.0) && out.implied.len() < imp_cap {
                                // 相手が一般整数・連続列の片側の含意 (x_j = v なら k の境界が締まる)
                                let tol = |x: f64| 1e-6 * (1.0 + x.abs());
                                if u < d.up[k] - tol(d.up[k]) {
                                    out.implied.push((j as u32, v == 1, k as u32, true, u));
                                }
                                if l > d.lo[k] + tol(d.lo[k]) {
                                    out.implied.push((j as u32, v == 1, k as u32, false, l));
                                }
                            }
                        }
                    }
                    // 試作 `ENOMOTO_MIP_PRBCLQ` ([`prbclq_on`]): x_j = 1 で列が全部 0 になる集合詰めの行 S (j は S に無い) の数を成果に数える
                    // (クリークの拡張が S に j を足せる)
                    if let Some(c) = self.probe_cap.as_mut() {
                        if let Some(so) = c.spp_of.as_ref() {
                            let mut k = 0usize;
                            // `=2v`: 窓の中では、この列の破れの増えの和を成果にする
                            let mut vj = 0.0f64;
                            let viol_win = prbclq_viol() && c.clq_win.is_some() && c.lp_x.is_some();
                            let own = &so[j];
                            for &(q, l, u) in b {
                                if q == j || !(l == 0.0 && u == 0.0 && p.is_int[q] && d.lo[q] == 0.0 && d.up[q] == 1.0) {
                                    continue;
                                }
                                for &r in &so[q] {
                                    if own.binary_search(&r).is_ok() {
                                        continue;
                                    }
                                    let ri = r as usize;
                                    if c.spp_cnt[ri] == 0 {
                                        c.spp_hit.push(r);
                                    }
                                    c.spp_cnt[ri] += 1;
                                    if c.spp_cnt[ri] == c.spp_len[ri] && c.spp_seen.insert((j as u64) << 32 | r as u64) {
                                        k += 1;
                                        c.spp_rows.insert(r);
                                        if viol_win {
                                            vj += clq_viol_add(p, &d, c.lp_x.as_ref().unwrap(), &mut c.spp_x, r, j);
                                        }
                                    }
                                }
                            }
                            for &r in &c.spp_hit {
                                c.spp_cnt[r as usize] = 0;
                            }
                            c.spp_hit.clear();
                            c.clq_gain += k;
                            if viol_win {
                                c.clq_accw.add(vj, 1.0);
                            } else {
                                if c.clq_win.is_some() { &mut c.clq_accw } else { &mut c.clq_acc0 }.add(0.25 * k as f64, crate::ticks::total() - t_col);
                            }
                            let _ = n_found;
                            c.contingent += k as f64;
                            // `=2` ([`prbclq_per_edge`]) では基準の上限 (cap0 → cap1) を上げない (基準の段は既定と同じ量。伸ばすのは窓だけ)
                            if !prbclq_per_edge() {
                                c.gained |= k > 0;
                            }
                        }
                    }
                    // `probe_full`: 組を定義域の含意の表に入れ、後の列の伝播に使う (普通のプロービングの CLQPRB の `g`・EQUIV2 に当たる。
                    // 今の列 j と相手はどちらも決まっていないので、待ち行列に積まなくてよい)
                    if !new_pairs.is_empty() && env_str!("ENOMOTO_MIP_PRBCMP_NOIMPL").is_none() {
                        d.add_implications(p.n, &new_pairs);
                        self.impl_edges.extend_from_slice(&new_pairs);
                    }
                }
            }
            if let Some(c) = self.probe_cap.as_mut() {
                let g = units.len() + conts.len();
                c.contingent += g as f64;
                c.gained |= g > 0;
                // `ENOMOTO_MIP_PRBEXT`: 得が出た時点の手間を覚える。`ENOMOTO_MIP_PRBEXT2` の `g` ([`super::prbext2`]) なら、得は固定 (`units`) だけ
                // (連続列の境界の締め `conts` は列を消さないので数えない)
                let g_ext = if super::prbext2('g') { units.len() } else { g };
                if g_ext > 0 && super::prbext_on() {
                    c.last_gain_pw = c.pwork(&d, self.impl_edges.len());
                }
            }
            if !units.is_empty() || !conts.is_empty() {
                // 長さ 1 の衝突を足し、始めの固定点で締める
                d.backtrack_to(p, lvl0);
                for &(k, l, u) in &conts {
                    self.probe_cont.push((k, l, u));
                    d.set_external(false);
                    if l > d.lo[k] {
                        d.tighten_lower(p, k, l);
                    }
                    if u < d.up[k] {
                        d.tighten_upper(p, k, u);
                    }
                }
                for u in &units {
                    self.pool.add(&[*u], false);
                    out.units.push(*u);
                    if self.probe_full {
                        self.probe_units.push(*u);
                    }
                    let (k, up, v) = *u;
                    d.set_external(false);
                    // 衝突 {x_k <= v} なら x_k >= v + 1、{x_k >= v} なら x_k <= v − 1
                    if up {
                        d.tighten_lower(p, k, v + 1.0);
                    } else {
                        d.tighten_upper(p, k, v - 1.0);
                    }
                }
                match fix(&mut d, &mut self.pool, &mut logic, lvl0, false) {
                    Some(false) => {
                        self.closed = true;
                        out.infeasible = true;
                        break;
                    }
                    None => break,
                    Some(true) => {}
                }
                lvl0 = d.stack_len();
            }
        }
        out.probed += done;
        out.ticks += crate::ticks::total() - t0;
        {
            let ps = phase_secs.get();
            out.secs[0] += ps[0];
            out.secs[1] += ps[1];
            out.secs[3] += sweep_t0.elapsed().as_secs_f64();
        }
        self.probe_scratch.marks = marks;
        self.probe_scratch.side_b = side_b;
        self.probe_scratch.stamp = stamp;
        // 根の境界: 始めの境界との違いは記録にある列だけなので、前の呼び出しの写しをその列だけ直す (全部の列は写さない)
        let want_root = self.probe_full && !out.infeasible;
        let mut rcols: Vec<usize> = if want_root { d.changes_since(self.base).map(|(k, _, _)| k).collect() } else { Vec::new() };
        rcols.sort_unstable();
        rcols.dedup();
        let rvals: Vec<(f64, f64)> = rcols.iter().map(|&k| (d.lo[k], d.up[k])).collect();
        let chk = (want_root && crate::simplex::slope_intercept_dual::memlp_check()).then(|| (d.lo.clone(), d.up.clone()));
        d.backtrack_to(p, self.base);
        if want_root {
            let sc = &mut self.probe_scratch;
            match sc.root.as_mut().filter(|(l, _)| l.len() == d.lo.len()) {
                // 前の呼び出しで変わっていた列を始めの境界に戻す
                Some((l, u)) => {
                    for &k in &sc.root_cols {
                        (l[k], u[k]) = (d.lo[k], d.up[k]);
                    }
                }
                None => sc.root = Some((d.lo.clone(), d.up.clone())),
            }
            let (l, u) = sc.root.as_mut().unwrap();
            for (&k, &(a, b)) in rcols.iter().zip(&rvals) {
                (l[k], u[k]) = (a, b);
            }
            sc.root_cols = rcols;
            if let Some((l0, u0)) = chk {
                let same = |a: &[f64], b: &[f64]| a.len() == b.len() && a.iter().zip(b).all(|(x, y)| x.to_bits() == y.to_bits());
                assert!(same(&l0, l) && same(&u0, u), "MEMLP_CHECK: 列の探りの根の境界が写しと違う");
            }
        }
        d.infeasible = false;
        d.conflict = None;
        d.cont_frac = cont_frac0;
        self.d = Some(d);
        self.prop_pos = 0;
        done
    }

    /// [`Self::probe_full`] の [`Self::probe_sweep`] の最後の呼び出しの終わりの根の境界 (下限, 上限) を取り出す
    pub fn take_probe_root(&mut self) -> Option<(Vec<f64>, Vec<f64>)> {
        self.probe_scratch.root.take()
    }

    /// 試作 `ENOMOTO_MIP_LCGSHARE` の `b`: 写しの始めを、木の根の定義域 `dom` (大域的な境界で伝播し直したもの) に置き直す。学んだ節・活動度・
    /// phase・打ち切り値・受け取った行は残し、決定・表は捨てる。伝播は記録の始めから流し直す
    pub fn reset_domain(&mut self, p: &MipProblem, dom: &Domain) {
        if self.closed || self.d.is_none() {
            return;
        }
        let old = self.d.take().unwrap();
        let mut d = dom.clone();
        add_engine_knowledge(p, &mut d);
        d.minimize = old.minimize;
        d.int_uip = old.int_uip;
        d.rec_min = old.rec_min;
        d.rec_min_post = old.rec_min_post;
        d.cut_reason_leaf = old.cut_reason_leaf;
        d.proof_reason_budget = old.proof_reason_budget;
        self.base = d.stack_len();
        self.probe_scratch.root = None;
        self.prop_pos = 0;
        self.decs.clear();
        self.table.clear();
        self.heap = VarHeap::new(p, &self.act);
        self.has_cont = (0..p.n).any(|j| !p.is_int[j] && d.lo[j] < d.up[j]);
        self.under = false;
        self.rows_all = true;
        self.d = Some(d);
        // 試作 `ENOMOTO_MIP_EQLIT`: 同値の行も捨てる (始めの定義域が替わる)
        self.eq_clear(p);
        self.propb_refresh(p);
        // 試作 `LCGSYM`: 新しい始めの定義域を変える生成元を外し、外れたら約束に頼る節を捨てる (対称性がなければ何もしない)
        self.recheck_symmetry(p);
    }

    /// 試作 `ENOMOTO_MIP_LCGSHARE` の `p`: 木の双対証明の行 (大域的に正しいもの。係数, 定数, 目的の証明か) を、伝播の行として置き直す
    /// (前に置いた行は捨てる: 木の証明のプールの整理 (年齢・効いた数) をそのまま使う)。写しを始めまで戻し、次の伝播で全部の行を調べる
    pub fn set_rows(&mut self, p: &MipProblem, rows: Vec<(Vec<(usize, f64)>, f64, bool)>) {
        if self.closed || self.d.is_none() {
            return;
        }
        self.to_base(p);
        self.ext_rows = std::sync::Arc::new(rows);
        self.install_rows(p);
    }

    /// `rows` を [`Self::set_rows`] の行と、試作 `ENOMOTO_MIP_EQLIT` の行 (後ろ) を並べたものに置き直す。次の伝播で全部の行を調べる
    fn install_rows(&mut self, p: &MipProblem) {
        let rows: Vec<(Vec<(usize, f64)>, f64, bool)> = if self.eq.rows.is_empty() && self.propb_rows.is_empty() {
            (*self.ext_rows).clone()
        } else {
            self.propb_rows.iter().chain(self.ext_rows.iter()).chain(self.eq.rows.iter()).cloned().collect()
        };
        let mut cols: Vec<Vec<u32>> = vec![Vec::new(); p.n];
        for (r, (c, _, _)) in rows.iter().enumerate() {
            for &(j, _) in c {
                if j < p.n {
                    cols[j].push(r as u32);
                }
            }
        }
        self.rows = std::sync::Arc::new(rows);
        self.row_cols = std::sync::Arc::new(cols);
        self.rows_all = true;
    }

    /// 試作 `ENOMOTO_MIP_EQLIT`: 置いている同値の行を捨てる (溜め・定義域・問題を置き換えたとき)
    fn eq_clear(&mut self, p: &MipProblem) {
        if self.eq.rows.is_empty() && self.eq.equiv.is_empty() && self.eq.fix.is_empty() {
            self.eq.clear();
            return;
        }
        self.eq.clear();
        self.install_rows(p);
    }

    /// 試作 `ENOMOTO_MIP_EQLIT` の `p` ([`super::eqlit::reduce`]): 前処理の LCG の回の終わりに、学んだ節の溜め・含意の表の組・行の含意の
    /// グラフで同値の文字をまとめる。写しを始めまで戻し、溜めを書き直したら伝播を記録の始めから流し直す。回さなければ `None`。
    /// 答え待ちの葉がある間 (`q`) と、対称性の約束を使う間は回さない
    pub fn eq_round(&mut self, p: &MipProblem) -> Option<super::eqlit::Res> {
        if self.closed || self.d.is_none() || (self.leafq && self.issued > self.confirmed) || self.sym.is_some() {
            return None;
        }
        self.to_base(p);
        let r = super::eqlit::reduce(p, &mut self.pool, &self.impl_edges, &mut self.eq)?;
        if r.rows_changed {
            self.install_rows(p);
        }
        if r.pool_changed {
            self.prop_pos = 0;
        }
        Some(r)
    }

    /// 試作 `ENOMOTO_MIP_LCGSHARE`: 木から受け取った節が [矛盾, 締め付け] に使われた回数
    pub fn imported_clause_uses(&self) -> [u64; 2] {
        self.pool.imported_uses()
    }

    /// 診断 `ENOMOTO_MIP_LCGSHARE_DIAG`: 通算の衝突の数
    pub fn total_conflicts(&self) -> u64 {
        self.conflicts
    }

    /// 試作 `ENOMOTO_MIP_TAINTREOPEN`: 捨てられる「閉じた」の後、次の呼び出しで開き直せるか
    pub fn can_reopen(&self) -> bool {
        taint_reopen() && self.closed && self.tainted && self.root && !self.leafq && self.sym.is_none() && self.d.is_some() && self.valid_new > 0
    }

    /// 閉じたか
    pub fn closed(&self) -> bool {
        self.closed
    }

    /// 好む値を置き直す (暫定解が変わったとき、整数列だけ)
    /// 試作 `LCGNODE` の cube の形を選ぶ。仮定つきの探索で、整数列を全部決めた葉を確かめられないとき ([`Leaf::Unknown`])、
    /// 決定の否定 (ノードの中だけで正しい節) を足して続ける代わりに [`Under::Cube`] を返して止める。cube は仮定の後の決定の前の部分で、
    /// どこまでにするかは決め打ちの段数を置かずに決める:
    /// - 1 (案 a): 伝播で決定のほかに何かを決めた最後の段まで (その後の決定は何も伝えていないので、LP に任せても失うものが少ない)。
    /// - 2 (案 b): 残りの自由な整数列の数が連続列の数以下になった最初の段まで (そこから先は連続の部分の方が大きく、LP の方が向く)。
    ///   残りの自由な整数列は、葉では整数列が全部決まっているので、始めから葉までに変わった整数列から、その段までに変わったものを引いて数える。
    /// どちらでも cube が空 (戻る段がない) なら、cube を返さず予算切れと同じに止める (節は足さない)
    /// 試作 `LCGFJ` (analysis/lcg_20261202 32 節): `mode` 1 なら、決定で 0-1 列 (整数で問題の範囲が [0, 1] の中) を先に選ぶ
    /// (0-1 列が全部決まってから、0-1 でない整数列を選ぶ。探索の範囲は変えない)。2 なら、それに加えて、矛盾なく 0-1 列を全部決め切った
    /// 点で一度、残りの列を [`Host::search01`] で探す。見つからなくても節は学ばず、そのまま 0-1 でない整数列の決定へ進む (閉じる力は変わらない)。
    /// 探す秒の上限は、前に探してから LCG が使った秒 (探す秒は LCG の秒を越えない) と期限までの残りの小さい方。仮定つきの探索 (LCGNODE) では探さない
    /// 診断 `ENOMOTO_MIP_LCGMEM` (analysis/lcg_20261202 34 節): [学んだ節の溜めの本数・文字・バイト, 写しの溜め (spool) の同じ 3 つ,
    /// 像の溜め (ipool) の同じ 3 つ, 定義域の記録の長さ・バイト, 理由の表の本数・バイト, 記録が指す表の番号の最大 + 1]
    pub fn mem_stats(&self) -> [u64; 14] {
        let (a, b, c) = (self.pool.mem_stats(), self.spool.mem_stats(), self.ipool.mem_stats());
        let (sl, sb) = self.d.as_ref().map_or((0, 0), |d| d.stack_mem());
        let tb: usize = self.table.capacity() * std::mem::size_of::<TRow>() + self.table.iter().map(|(v, _)| if let TCoefs::Own(v) = v { v.capacity() * 16 } else { 0 }).sum::<usize>();
        let mx = self.d.as_ref().and_then(|d| d.max_cut_tag_since(self.base, TAG_OFF)).map_or(0, |i| i as u64 + 1);
        let fin = self.table.iter().filter(|r| r.1.is_finite()).count();
        let mut refd = 0u64;
        if let Some(d) = self.d.as_ref() {
            d.for_cut_tags_since(self.base, TAG_OFF, |_| refd += 1);
        }
        eprintln!("MIP: LCGMEM table rows: finite rhs (LP rows) {fin}, clause rows {}, trail entries with a table reason {refd}", self.table.len() - fin);
        [a[0], a[1], a[2], b[0], b[1], b[2], c[0], c[1], c[2], sl as u64, sb as u64, self.table.len() as u64, tb as u64, mx]
    }

    /// 診断 `ENOMOTO_MIP_LCGMEM` (analysis/savsched_oom_20261211): 定義域の記録の内訳 (根の分 = `base` より前、探索の分)
    pub fn stack_profile(&self, p: &MipProblem) -> ([u64; 6], [u64; 6], usize, u32) {
        let d = self.d.as_ref();
        (d.map_or([0; 6], |d| d.stack_profile(p, 0)), d.map_or([0; 6], |d| d.stack_profile(p, self.base)), self.base, self.decs.len() as u32)
    }

    pub fn set_fj01(&mut self, mode: u8) {
        self.fj01 = mode;
    }

    pub fn set_cube_rule(&mut self, r: u8) {
        self.cube_rule = r;
    }

    /// ノードの中だけで正しい節 (確かめられない葉を外す決定の否定・解析で大域の節が作れなかったときの決定の否定) を足したか。
    /// 足した後は、学ぶ節も仮定の下の矛盾 (`Under::Unsat`) もそれに頼りうるので、ほかのノード (仮定) では正しくない (試作 `LCGNODE`)
    /// 試作 PRELCG の `N` ([`super::prelcg`]、ポートフォリオ型の補助の探索役): 再スタートの間隔の単位を変える (次の再スタートから)
    pub(crate) fn set_restart_unit(&mut self, u: u64) {
        self.restart_unit = u.max(1);
        self.next_restart = self.conflicts + self.restart_unit * luby(self.restart_i);
    }

    /// 試作 `ENOMOTO_MIP_LINPRE` ([`super::linpre`]): これから学ぶ線形の行に、打ち切り値に頼る印を付けるか
    pub(crate) fn lin_set_dep(&mut self, on: bool) {
        self.lin.dep_mode = on;
    }

    /// 試作 `ENOMOTO_MIP_LINPRE`: 打ち切り値に頼らずに学んだ線形の行 ([`super::linlearn::LinPool::feas_rows`])
    pub(crate) fn lin_feas_rows(&self) -> Vec<(Vec<(usize, f64)>, f64, bool)> {
        self.lin.feas_rows()
    }

    pub fn is_tainted(&self) -> bool {
        self.tainted
    }

    /// [`taint_ana`]: 決定全部の否定を大域の節としたことがあるか
    pub(crate) fn neg_global(&self) -> bool {
        self.neg_global
    }

    /// 診断: 最初に tainted にした元 ([`Self::is_tainted`]、0 なし・1 答えの出ない LP・2 局所の解析・3 確かめられない葉・4 打ち切りを締めない解の葉・5 根からでない探索役の葉)
    pub fn taint_from(&self) -> u8 {
        self.taint_from
    }

    /// 学んだ節の文字を決定 (仮定) まで遡った組が短ければ、それを学ぶ。仮定が千本以上ある core の探索では、1-UIP の節に「仮定 1 つから出た
    /// 何百もの境界」が並び、節も核も長くなる (splice1k1)
    pub(crate) fn set_dec_cut(&mut self, on: bool) {
        self.dec_cut = on;
    }

    /// 連続列の仮定を、反対の側の端が仮定の値に届いたら破れたとみなすか (行の試し)
    pub fn set_cont_open(&mut self, on: bool) {
        self.cont_open = on;
    }

    /// 試作 `ENOMOTO_MIP_LCGPRIMAL` の `c`: 仮定つきの呼び出しを、仮定を全部置いて伝播したところで止める形にするか
    pub fn set_assume_only(&mut self, on: bool) {
        self.assume_only = on;
    }

    /// 試作 `ENOMOTO_MIP_LCGPRIMAL` の `b`・`c`: 打ち切り値がない間の `primal_frac` を数えるか (値の選び方は変えない)
    pub fn set_track_frac(&mut self, on: bool) {
        self.track_frac = on;
    }

    /// 試作 `ENOMOTO_MIP_LCGPRIMAL` の `p`: 解探しの形を入れ切りする。入れるとき `phase` (列の数だけ) があれば、それを phase の初めと
    /// 覚えた値 (`tgt`) の初めにする (覚えた長さは 0 から)。打ち切り値 (暫定解) が付けば、入れたままでも解探しの形は働かない
    pub fn set_primal(&mut self, p: &MipProblem, on: bool, phase: Option<&[f64]>) {
        self.primal = on;
        if on {
            if let Some(x) = phase.filter(|x| x.len() == p.n) {
                self.set_phase(p, x);
                self.tgt = x.to_vec();
                self.tgt_len = 0;
            } else if self.tgt.len() != p.n {
                self.tgt = self.phase.clone();
                self.tgt_len = 0;
            }
        }
    }

    /// 直前の仮定つきの探索の、仮定の段の定義域で始めの定義域から締まった列 (列, 下限, 上限)。仮定のノードの部分木でだけ成り立つ
    /// (試作 `LCGNODE`)。仮定を全部置けなかった・仮定なしの呼び出しなら `None`
    pub fn take_under_bounds(&mut self) -> Option<Vec<(usize, f64, f64)>> {
        self.under_snap.take()
    }

    /// 試作 `LCGSYM` ([`SymLex`]): 生成元 `gens` (列の置換) のうち、問題 (行・目的・境界・整数性、[`super::symmetry::verify_generators`]) と
    /// 写しの始めの定義域を変えないものを使う。`lex` なら π の辞書式の約束を伝播し、`images` なら印のない学んだ節を写して足す。
    /// 作った直後 (まだ回していない探索役) にだけ呼ぶ。仮定つきの探索 ([`Self::solve_under`]) では使えない (core が約束に頼りうる)。
    /// 戻り値は使う生成元の数
    pub fn set_symmetry(&mut self, p: &MipProblem, gens: &[Vec<usize>], lex: bool, images: bool, leaf: bool, dual: bool) -> usize {
        let Some(d) = self.d.as_ref() else { return 0 };
        if !lex && !images {
            return 0;
        }
        let (blo, bup) = d.bounds_at(self.base);
        let ok: Vec<Vec<usize>> = super::symmetry::verify_generators(p, &gens.iter().filter(|g| g.len() == p.n).cloned().collect::<Vec<_>>())
            .into_iter()
            .filter(|g| (0..p.n).all(|j| blo[g[j]] == blo[j] && bup[g[j]] == bup[j] && p.is_int[g[j]] == p.is_int[j]) && g.iter().enumerate().any(|(j, &t)| j != t))
            .collect();
        if ok.is_empty() {
            return 0;
        }
        let mut moving = vec![Vec::new(); p.n];
        for (k, g) in ok.iter().enumerate() {
            for (j, &t) in g.iter().enumerate() {
                if t != j {
                    moving[j].push(k as u32);
                }
            }
        }
        let k = ok.len();
        // 葉の形・二本立てでは、解析の行の引きが `None` を返す約束の変更を葉にする (打ち切らない)
        if let Some(d) = self.d.as_mut() {
            d.cut_none_leaf = leaf || dual;
        }
        self.sym = Some(Box::new(SymLex {
            gens: ok.into_iter().map(|g| g.into_iter().map(|t| t as u32).collect()).collect(),
            moving,
            pi: Vec::new(),
            inpi: vec![false; p.n],
            gpos: vec![Vec::new(); k],
            blo,
            bup,
            lex,
            images,
            leaf,
            dual: dual && !leaf,
            pairs: crate::fixhash::HashMap::default(),
        }));
        k
    }

    /// 試作 `LCGSYM`: 写しの始めの定義域を置き直した後 (試作 `LCGSHARE` の `reset_domain`) に、生成元を確かめ直す。新しい始めの定義域を
    /// 変える生成元は外し、1 本でも外れたら印付きの節 (外した生成元の約束に頼りうる) と対の節を捨てる。π と写しの節 (前の始めの定義域で
    /// 正しく、それより狭い正しい定義域でも正しい) は残す。戻り値は残した生成元の数
    pub fn recheck_symmetry(&mut self, p: &MipProblem) -> usize {
        let (Some(d), Some(s)) = (self.d.as_ref(), self.sym.as_mut()) else { return 0 };
        let (blo, bup) = d.bounds_at(self.base);
        let keep: Vec<bool> = s.gens.iter().map(|g| (0..p.n.min(g.len())).all(|j| blo[g[j] as usize] == blo[j] && bup[g[j] as usize] == bup[j])).collect();
        s.blo = blo;
        s.bup = bup;
        if keep.iter().all(|&k| k) {
            return s.gens.len();
        }
        let gens: Vec<Vec<u32>> = s.gens.iter().zip(&keep).filter(|(_, &k)| k).map(|(g, _)| g.clone()).collect();
        let mut moving = vec![Vec::new(); p.n];
        for (k, g) in gens.iter().enumerate() {
            for (j, &t) in g.iter().enumerate() {
                if t as usize != j {
                    moving[j].push(k as u32);
                }
            }
        }
        let mut gpos = vec![Vec::new(); gens.len()];
        for (i, &j) in s.pi.iter().enumerate() {
            for &k in &moving[j as usize] {
                gpos[k as usize].push(i as u32);
            }
        }
        s.gens = gens;
        s.moving = moving;
        s.gpos = gpos;
        s.pairs.clear();
        self.spool = LitConflictPool::new_with(p.n, pool_cap(), true, true);
        if s.gens.is_empty() {
            self.sym = None;
            return 0;
        }
        s.gens.len()
    }

    /// 列ごとの活動度 (VSIDS、決定の順に使う値。試作 `LCGNODE` の診断が読む)
    pub fn activity(&self) -> &[f64] {
        &self.act
    }

    /// 決定の順の状態 (活動度・決定の山・増分) と再スタートの間隔を作り直し、phase を `phase` にする。学んだ節・打ち切り値・閉じたかは残す
    /// (試作 `ENOMOTO_MIP_PRELCG` の `H`: 前処理で回した探索役を、根の問題に合わせてから木で続ける)
    /// 列を詰めた問題 `q` (伝播済みの定義域 `dom`、残した列 `keep`) の探索役に作り直す ([`super::finaldrop`])。活動度・phase・再スタートの間隔・
    /// 印は引き継ぎ、溜めは空にする (節は呼ぶ側が写して [`Self::reset_pool`] で入れる)
    pub fn renumbered(mut self, q: &MipProblem, dom: &Domain, keep: &[usize]) -> Engine {
        let sel = |v: &[f64]| if v.is_empty() { Vec::new() } else { keep.iter().map(|&j| v[j]).collect::<Vec<f64>>() };
        let mut e = Engine::new(q, dom, sel(&self.phase), self.root);
        e.act = sel(&self.act);
        e.heap = VarHeap::new(q, &e.act);
        e.inc = self.inc;
        (e.restart_i, e.next_restart, e.restart_unit, e.conflicts) = (self.restart_i, self.next_restart, self.restart_unit, self.conflicts);
        (e.tainted, e.taint_from, e.neg_global, e.unknown_leaves, e.closed) = (self.tainted, self.taint_from, self.neg_global, self.unknown_leaves, self.closed);
        (e.cutoff, e.obj_dep, e.leafq) = (self.cutoff, self.obj_dep, self.leafq);
        (e.row_stats, e.obj_stats, e.dep_stats) = (self.row_stats, self.obj_stats, self.dep_stats);
        e.lin.dep_mode = self.lin.dep_mode;
        e.dup = self.dup.take();
        e
    }

    pub fn reset_heuristics(&mut self, p: &MipProblem, phase: Vec<f64>) {
        self.to_base(p);
        self.act = vec![0.0; p.n];
        self.heap = VarHeap::new(p, &self.act);
        self.inc = 1.0;
        self.restart_i = 1;
        self.next_restart = self.conflicts + self.restart_unit * luby(1);
        if phase.len() == p.n {
            self.phase = phase;
        }
    }

    /// 試作 `ENOMOTO_MIP_RCROW` ([`super::rcrow`]): 外の行 (被約費用の行) を線形の行の溜めに足す (`u` は今の打ち切り値、定数項なし)。
    /// 写しを始めまで戻し、次の伝播で溜めの行を全部調べる。足した本数を返す
    pub fn add_lin_rows(&mut self, p: &MipProblem, rows: Vec<super::rcrow::RcRow>, u: f64) -> usize {
        if self.closed || rows.is_empty() || self.d.is_none() {
            return 0;
        }
        self.to_base(p);
        let mut k = 0usize;
        for r in rows {
            if self.lin.add_ext(p, r.coefs, r.scale, r.base, r.int_rhs, u, 1) {
                k += 1;
            }
        }
        k
    }

    /// 診断 [`super::leafrow`]: 木の行を影の溜めに足す (探索には使わない)。影の溜めが何か出した回数を返す
    pub(crate) fn leafrow_tree(&mut self, rows: Vec<super::rcrow::RcRow>, u: f64) -> u64 {
        self.leafrow.as_mut().map_or(0, |l| l.add_tree(rows, u))
    }

    /// 試作 `ENOMOTO_MIP_RCROW`: 外の行の右辺を打ち切り値 `u` で締め直す。締まった行があれば写しを始めまで戻す。締まった行の数を返す
    pub fn lin_retarget(&mut self, p: &MipProblem, u: f64) -> usize {
        if self.closed || !self.lin.has_ext || self.d.is_none() {
            return 0;
        }
        let k = self.lin.retarget(p, u);
        if k > 0 {
            self.to_base(p);
        }
        k
    }

    /// 試作 `ENOMOTO_MIP_RCROW`: 外の行の数え [足した, 重なり, 矛盾, 締め, 締め直し, 生きている]
    pub fn lin_ext_stats(&self) -> [u64; 6] {
        let mut e = self.lin.ext_st;
        e[5] = self.lin.ext_live() as u64;
        e
    }

    pub fn set_phase(&mut self, p: &MipProblem, x: &[f64]) {
        for j in 0..p.n.min(x.len()) {
            if p.is_int[j] {
                self.phase[j] = x[j];
            }
        }
    }

    /// 問題を `p` (前の問題の列と行の後ろに、列・行をまとめて足したもの) に替える (core の段 0、OLL の新しい列と行)。
    /// 写しの始めの境界 (締めた境界を含む) を新しい定義域の大域的な境界として置き直し、伝播して新しい写しの始めにする。
    /// 学んだ節・活動度・phase・打ち切り値は残す (列の番号は変わらないので、そのまま使える)。表と決定は捨てる。
    /// 新しい列の phase は下限 (無限なら上限、それも無限なら 0)。戻り値は使った手間 ([`crate::ticks::total`] の増え)。
    /// 伝播で矛盾したら閉じる (打ち切り値より良い解がない)
    pub fn rebuild(&mut self, p: &MipProblem) -> f64 {
        let t0 = crate::ticks::total();
        let Some(old) = self.d.take() else { return 0.0 };
        // 試作 `LCGSYM`: 問題が替わると対称性が成り立つとは限らないので、約束と印付きの節を捨てる
        self.sym = None;
        self.spool = LitConflictPool::new_with(p.n, 10_000, true, true);
        self.ipool = LitConflictPool::new_with(p.n, 10_000, true, true);
        let (lo0, up0) = old.bounds_at(self.base);
        let mut d = Domain::new(p);
        d.cut_reason_leaf = old.cut_reason_leaf;
        d.proof_reason_budget = old.proof_reason_budget;
        d.minimize = old.minimize;
        d.int_uip = old.int_uip;
        d.rec_min = old.rec_min;
        d.rec_min_post = old.rec_min_post;
        for j in 0..lo0.len().min(p.n) {
            if lo0[j] > d.lo[j] {
                d.tighten_global(p, j, false, lo0[j]);
            }
            if up0[j] < d.up[j] {
                d.tighten_global(p, j, true, up0[j]);
            }
        }
        if !d.propagate(p) {
            self.closed = true;
        }
        self.base = d.stack_len();
        self.probe_scratch.root = None;
        self.prop_pos = self.base;
        self.decs.clear();
        self.table.clear();
        self.pool.grow(p.n);
        self.act.resize(p.n, 0.0);
        self.heap = VarHeap::new(p, &self.act);
        for j in self.phase.len()..p.n {
            let v = if d.lo[j].is_finite() { d.lo[j] } else if d.up[j].is_finite() { d.up[j] } else { 0.0 };
            self.phase.push(v);
        }
        self.has_cont = (0..p.n).any(|j| !p.is_int[j] && d.lo[j] < d.up[j]);
        self.under = false;
        self.d = Some(d);
        // 試作 `ENOMOTO_MIP_EQLIT`: 問題が替わるので同値の行も捨てる
        self.eq_clear(p);
        self.propb_refresh(p);
        crate::ticks::total() - t0
    }

    /// 写しの始めの (決定のない段の) 境界 (試作 `ENOMOTO_MIP_CORE2`)
    pub fn root_bounds(&self) -> (Vec<f64>, Vec<f64>) {
        self.d.as_ref().map_or((Vec::new(), Vec::new()), |d| d.bounds_at(self.base))
    }

    /// 写しの始めの境界を `lits` (列, 上限か, 値。大域的に正しい締め) で締め、行と学んだ節で固定点まで伝播して新しい始めにする
    /// (試作 `ENOMOTO_MIP_CORE2`)。矛盾したら閉じて偽を返す
    pub fn tighten_root(&mut self, p: &MipProblem, lits: &[Lit]) -> bool {
        if self.closed || self.d.is_none() {
            return !self.closed;
        }
        self.to_base(p);
        let mut d = self.d.take().unwrap();
        d.commit_root();
        for &(j, up, v) in lits {
            d.tighten_global(p, j, up, v);
        }
        self.settle_root(p, d)
    }

    /// 問題を `p` (前の問題の後ろに列・行を足したもの) に替える ([`Self::rebuild`] と同じ仕事に、含意の表 ([`add_engine_knowledge`]) の
    /// 置き直しと、学んだ節の見張りの選び直しを足したもの。`rebuild` は前の始めで成り立っていた見張りの節を起こさない)。矛盾したら閉じて偽を返す
    pub fn extend(&mut self, p: &MipProblem) -> bool {
        self.rebuild(p);
        if self.closed {
            return false;
        }
        let mut d = self.d.take().unwrap();
        add_engine_knowledge(p, &mut d);
        self.settle_root(p, d)
    }

    /// [`Self::tighten_root`]・[`Self::extend`] の後半: 固定点まで伝播し、始めを置き直す
    fn settle_root(&mut self, p: &MipProblem, mut d: Domain) -> bool {
        let mut ok = !d.infeasible;
        let mut out = Vec::new();
        while ok {
            ok = d.propagate(p);
            if !ok {
                break;
            }
            d.commit_root();
            out.clear();
            // tainted な溜めの節は大域的に正しいとは限らないので見ない
            if !self.tainted && self.pool.scan_global(p, &d, &mut out).is_err() {
                ok = false;
                break;
            }
            out.retain(|&(j, up, v)| if up { v < d.up[j] } else { v > d.lo[j] });
            if out.is_empty() {
                break;
            }
            for &(j, up, v) in &out {
                d.tighten_global(p, j, up, v);
            }
            ok = !d.infeasible;
        }
        d.commit_root();
        self.pool.rewatch_all(p, &d);
        self.base = d.stack_len();
        self.prop_pos = self.base;
        self.decs.clear();
        self.table.clear();
        self.probe_scratch.root = None;
        self.heap = VarHeap::new(p, &self.act);
        self.has_cont = (0..p.n).any(|j| !p.is_int[j] && d.lo[j] < d.up[j]);
        self.under = false;
        self.rows_all = true;
        self.lin.all = true;
        self.closed = !ok;
        self.d = Some(d);
        ok
    }

    /// 打ち切り値を締める (緩める値は無視する。core の段 0)
    pub fn set_cutoff(&mut self, c: f64) {
        self.cutoff = self.cutoff.min(c);
    }

    /// 予算の分だけ続きから探す (`prm.phase` は使わない)。返す数はこの呼び出しの分 (学んだ節もこの呼び出しで学んだもの)
    pub fn run(&mut self, p: &MipProblem, logic: Option<&mut LogicView>, prm: &Params, host: &mut dyn Host) -> Out {
        self.run_under(p, logic, prm, host, &[]).0
    }

    /// 仮定 `assum` (境界の文字の並び) のもとで予算の分だけ探す (core の段 0、analysis/core_20261202 3.5 節)。
    /// - 仮定は、根の直後の決定として並びの順に置く (成り立っていれば飛ばす)。学んだ節は仮定の決定を文字に含むので大域的なまま。
    /// - 仮定が成り立たなくなったら (その否定が伝播で成り立った)、final conflict の解析で仮定の部分集合 (core) を返す ([`Under::Unsat`])。
    /// - 仮定を全部満たす解が出たら [`Under::Sat`]。予算で止まれば [`Under::Budget`] (状態は残り、同じ仮定で続けられる)。
    /// - 仮定を変えて呼べば、学んだ節・活動度・phase・打ち切り値を残したまま、写しの始めから探し直す (逐次の呼び出し)。
    pub fn solve_under(&mut self, p: &MipProblem, logic: Option<&mut LogicView>, prm: &Params, host: &mut dyn Host, assum: &[Lit]) -> (Under, Out) {
        let _tk = crate::mip::tkscan::span("lcg");
        let (out, u) = self.run_under(p, logic, prm, host, assum);
        (u, out)
    }

    /// [`Self::run_under_inner`] を、`ENOMOTO_MIP_LCGTKX` (既定は入) の数え方と診断 `ENOMOTO_MIP_LCGTK_DIAG=2` で包む
    /// (analysis/worse_primal_20261211 の 7 節)。
    /// - `ENOMOTO_MIP_LCGTKX` (既定は入、`0`・`off` で切): どの LCG の探索 (前処理の PRELCG・根の ROOTLCG・専用スレッド・取り分の LCGBANK・サブ MIP の前段など) でも、
    ///   ふだん数えない仕事 (衝突解析の索引・説明の項・節の足し・付け直し・走査・行の締め・LINLEARN の解析、[`crate::ticks::lcg_count`]) を
    ///   手間に数える (今は DET1T の `k` の LCGBANK・ROOTLCG と PRELCG の `w`・サブ MIP の前段の間だけ)。
    /// - `ENOMOTO_MIP_LCGTK_DIAG=2`: 1 回ごとに `LCGTK2:` の行 (回したスレッドの名前 (専用スレッドは `lcg`)・壁時計の秒・手間の増え・数えたか・衝突の数・学んだ節の文字の数・
    ///   部分ごとの生の数の増え・LCG の数 (いつも数える方) の増え・定義域の数 (更新の長さ・更新の回数・走査・打ち切り) の増え) を標準エラーに出す (重みの当てはめ用)
    fn run_under(&mut self, p: &MipProblem, logic: Option<&mut LogicView>, prm: &Params, host: &mut dyn Host, assum: &[Lit]) -> (Out, Under) {
        let _lx = crate::ticks::lcg_extra_guard(crate::ticks::lcg_extra() || lcgtkx());
        let d0 = super::domain::work_counters();
        let (w0, t0, r0, x0) = (std::time::Instant::now(), crate::ticks::total(), crate::ticks::raw_parts(), crate::ticks::lcg_raw_all());
        let r = self.run_under_inner(p, logic, prm, host, assum);
        if let Some(cd) = self.cdiag.as_mut() {
            cd.secs += w0.elapsed().as_secs_f64();
            cd.ticks += crate::ticks::total() - t0;
        }
        let r1 = crate::ticks::raw_parts();
        // `ENOMOTO_MIP_LCGTKX`: この呼び出しの間の伝播の上乗せ (数 6) を足す (LCGBANK の呼び手は `LCGTKX` のとき足さない)
        if lcgtkx() {
            crate::ticks::lcg_count(6, r1[crate::ticks::PROP].wrapping_sub(r0[crate::ticks::PROP]));
        }
        if !lcgtk_diag2() {
            return r;
        }
        let x1 = crate::ticks::lcg_raw_all();
        let dr: Vec<u64> = (0..crate::ticks::NK).map(|k| r1[k].wrapping_sub(r0[k])).collect();
        let dx: Vec<u64> = (0..crate::ticks::LX_N).map(|k| x1[k].wrapping_sub(x0[k])).collect();
        let lits: usize = r.0.learned.iter().map(|c| c.len()).sum();
        eprintln!(
            "LCGTK2: thr {} wall {:.6} ticks {:.0} extra {} conflicts {} learned {} lits {} raw {:?} lx {:?} dom {:?}",
            std::thread::current().name().unwrap_or("-"),
            w0.elapsed().as_secs_f64(),
            crate::ticks::total() - t0,
            crate::ticks::lcg_extra() as u8,
            r.0.conflicts,
            r.0.learned.len(),
            lits,
            dr,
            dx,
            super::domain::work_counters().iter().zip(&d0).map(|(a, b)| a.wrapping_sub(*b)).collect::<Vec<_>>()
        );
        r
    }

    fn run_under_inner(&mut self, p: &MipProblem, mut logic: Option<&mut LogicView>, prm: &Params, host: &mut dyn Host, assum: &[Lit]) -> (Out, Under) {
        let n = p.n;
        let _ = n;
        if self.can_reopen() {
            let v: Vec<Vec<Lit>> = self.valid.iter().cloned().collect();
            self.reset_pool(p, &v);
            self.closed = false;
            self.valid_new = 0;
        }
        if self.closed {
            let u = Under::Unsat { core: Vec::new(), cutoff: (self.obj_dep).then_some(self.cutoff) };
            return (Out { end: End::Closed, learned: Vec::new(), conflicts: 0, decisions: 0, restarts: 0, solutions: 0, unknown_leaves: 0, proof_leaves: 0, node_lp_proofs: 0, local_anal: 0, local_leaf: 0, max_step: 0.0, prop_halts: 0, sym: [0; 15], learned_img: Vec::new(), fj: [0; 4], learned_lbd: Vec::new() }, u);
        }
        // 試作 `LCGSYM`: 約束に頼る締め・節があるので、仮定の core は正しくない。仮定つきでは回さない
        if !assum.is_empty() && self.sym.is_some() {
            return (Out { end: End::Timeout, learned: Vec::new(), conflicts: 0, decisions: 0, restarts: 0, solutions: 0, unknown_leaves: self.unknown_leaves, proof_leaves: 0, node_lp_proofs: 0, local_anal: 0, local_leaf: 0, max_step: 0.0, prop_halts: 0, sym: [0; 15], learned_img: Vec::new(), fj: [0; 4], learned_lbd: Vec::new() }, Under::Budget);
        }
        let t0 = crate::ticks::total();
        // 線形の学び (c-MIR・線形の解析) にも探索の期限と止めの合図を見せる ([`super::linlearn::DeadlineScope`])。
        // 期限を渡さない呼び出し (前処理の PRELCG など) でも、求解の期限 (前処理の期限、[`super::presolve_deadline`]) を線形の学びにだけ見せる。
        // `prm.deadline` 自体は変えない (伝播の中の手間の予算の判定・壁時計の安全網は期限のないときだけ働くので、渡すと期限の前の道筋が変わる)。
        // 期限・合図の前の道筋は変わらない (analysis/hang10035)
        let _lin_dl = super::linlearn::DeadlineScope::new(prm.deadline.or_else(super::presolve_deadline), prm.stop);
        // `ENOMOTO_MIP_LCGTKX` (既定は入): LCG の間の伝播 (PROP の生の数) に LCG 用の上乗せの重み (数の種類 6) を、予算の判定でその場で足す
        // (LCGBANK は呼び出しの後で足すので、呼び出しの中の判定に効かなかった)。呼び出しの後で数 6 に足す ([`Self::run_under`])
        let (tkx_w6, prop0) = if lcgtkx() { (crate::ticks::lx_weight(6), crate::ticks::raw_one(crate::ticks::PROP)) } else { (0.0, 0) };
        let used = || crate::ticks::total() - t0 + tkx_w6 * crate::ticks::raw_one(crate::ticks::PROP).wrapping_sub(prop0) as f64;
        // 期限を渡さない呼び出し (手間の予算だけ。`PRELCG` の前処理の中など) の壁時計の安全網: 手間の予算の 10 倍の秒 (1 手間 ≒ 1 ns、1 秒以上)。
        // 手間に数えない仕事 (`k` の外の衝突解析・説明・節の足し) が重い問題で、手間が壁時計より 1 桁以上軽く進む: bab2 の 4T で PRELCG の
        // 1 回目 (予算 1.89e9) が 200 秒で 1.27e9 しか進まず、前処理が時間の上限まで終わらなかった (analysis/worse_primal_20261211 の 6 節)。
        // 止まる点は手間で決まり、安全網に掛かるのは手間が壁時計の 10 分の 1 より軽い時だけ (localmip の LP の期限と同じ形)
        let wall_net = std::cell::Cell::new(prm.deadline.is_none().then(|| super::solver::net_at((10.0 * prm.budget_ticks * 1e-9).clamp(1.0, 1e6))));
        let mut d = self.d.take().expect("the engine domain");
        // 衝突解析の出どころは LCG の探索役 (試作 `ENOMOTO_MIP_LIFTEXPL` の `l` と数えの区別)
        d.conf_src = 1;
        let base = self.base;
        let mut pool = std::mem::replace(&mut self.pool, LitConflictPool::new(0, 1));
        let mut spool = std::mem::replace(&mut self.spool, LitConflictPool::new(0, 1));
        let mut ipool = std::mem::replace(&mut self.ipool, LitConflictPool::new(0, 1));
        // 試作 `ENOMOTO_MIP_CLSIMP`: 探索の手間を溜めに足す起点
        let mut simp_s0 = t0;
        // 写した節のうち LCG の伝播・矛盾に一度でも使われた本数を数える (数えるためだけ)
        ipool.mark_img = true;
        let img_used0 = ipool.img_stats[1];
        let t_run = std::time::Instant::now();
        // 試作 `LCGFJ`: 0-1 列の印 (問題の範囲で決める)、この呼び出しで LCG が探索に使った秒の区切りの始め、残りを探した段 (決定の数)
        let bin: Vec<bool> = if self.fj01 != 0 { (0..p.n).map(|j| p.is_int[j] && p.col_lo[j] >= 0.0 && p.col_up[j] <= 1.0).collect() } else { Vec::new() };
        let mut fj_seg = std::time::Instant::now();
        let mut fj_mark: Option<usize> = None;
        let mut sym = self.sym.take();
        // 印付きの表の行の文字の符号 (探索役の節と同じ形で、右辺を [`SYM_MARK`] にする)
        let encode_sym = |c: &[Lit]| -> (Vec<(usize, f64)>, f64) { (c.iter().map(|&(j, up, _)| (j, if up { -1.0 } else { 1.0 })).collect(), f64::from_bits(SYM_MARK)) };
        let mut table = std::mem::take(&mut self.table);
        // `ENOMOTO_MIP_LCGTBL` (既定) (34 節): 写しの始めまで戻すときに理由の表を空にする
        let lcgtbl = super::lcgtbl();
        let mut tbl_next = 0usize;
        let mut decs = std::mem::take(&mut self.decs);
        let mut act = std::mem::take(&mut self.act);
        let mut heap = std::mem::take(&mut self.heap);
        heap.grow(p.n);
        let mut inc = self.inc;
        let mut phase = std::mem::take(&mut self.phase);
        let has_cont = self.has_cont;
        let mut prop_pos = self.prop_pos;
        let mut tainted = self.tainted;
        let mut taint_from = self.taint_from;
        let leafq = self.leafq;
        let mut issued = self.issued;
        let mut restart_i = self.restart_i;
        let mut next_restart = self.next_restart;
        let c0 = self.conflicts;
        let mut out = Out { end: End::Timeout, learned: Vec::new(), conflicts: c0, decisions: 0, restarts: 0, solutions: 0, unknown_leaves: self.unknown_leaves, proof_leaves: 0, node_lp_proofs: 0, local_anal: 0, local_leaf: 0, max_step: 0.0, prop_halts: 0, sym: [0; 15], learned_img: Vec::new(), fj: [0; 4], learned_lbd: Vec::new() };
        // 診断 `ENOMOTO_MIP_PRELCG_PROG=1`: 前処理の LCG の中 ([`COUNT_OBJ_ROW`] が立つ間) で、再スタートごとに、前の再スタートから学んだ節の
        // 長さ・LBD の分布と除いた空間の量を 1 行出す ([`prog_line`])
        let prog = COUNT_OBJ_ROW.with(|c| c.get()) && env_str!("ENOMOTO_MIP_PRELCG_PROG").is_some_and(|v| v == "1");
        let mut prog_i = 0usize;
        let prog_t0 = crate::ticks::total();
        // 表の行: 文字の側を係数の符号で (上限の文字は負)、右辺は負の NaN (探索役の節の印。`explain_change` が同じ列の文字も説明に入れる)
        let encode = |c: &[Lit]| -> (Vec<(usize, f64)>, f64) { (c.iter().map(|&(j, up, _)| (j, if up { -1.0 } else { 1.0 })).collect(), -f64::NAN) };
        // 溜めの節 (詰めた形) から直に作るもの
        let encode_cl = |c: &Clause, mark: f64| -> (Vec<(usize, f64)>, f64) { (c.iter().map(|(j, up, _)| (j, if up { -1.0 } else { 1.0 })).collect(), mark) };
        let cutoff = self.cutoff;
        let mut obj_dep = self.obj_dep;
        // 試作 `ENOMOTO_MIP_LCGSHARE` の `p`: 受け取った行 (共有の参照なので写さない)
        let mut rows = self.rows.clone();
        let mut row_cols = self.row_cols.clone();
        let mut rows_all = self.rows_all;
        // `ENOMOTO_MIP_LCGSEEN` (既定): 前に調べてから効く側の境界が変わっていない行 (目的の行・学んだ線形の行) を調べ直さない ([`RowSeen`])
        let mut seen_rows = lcg_seen().then(|| RowSeen::new(p.n, prm.obj));
        let mut lin_long = false; // `LCGOBJSTEP` の `g` が働いたか (診断)
        // 試作 `ENOMOTO_MIP_EQLIT`: 同値の行を置いている間は、写しの始めから伝播し直すたびに行を全部調べる (始めの段の締めは後戻りで消え、
        // 境界の変わった列を含む行だけを調べる形では、動かない列の固定・同値の行が働かないため)
        let mut eq_rows = !self.eq.rows.is_empty();
        // 試作 `ENOMOTO_MIP_LINLEARN` ([`super::linlearn`]): 葉の証明の行 (`o` なら目的の行の矛盾も) を c-MIR で強めて学び、伝播に使う
        // 試作 `ENOMOTO_MIP_RCROW`: 外から足した行 (被約費用の行) があれば、線形の行の伝播を回す
        let lin_on = super::linlearn::on() || self.lin.has_ext;
        let lin_obj = super::linlearn::obj_on();
        // 段 2 (`c`): 衝突を線形の制約のままでも解析する
        let lin_conf = super::linlearn::conf_on();
        let mut lin = std::mem::take(&mut self.lin);
        // 診断 `ENOMOTO_MIP_DEBUG_LEAFROW`: 葉の証明の行の影の溜め (定義域も溜めも変えない)
        let mut leafrow = self.leafrow.take();
        let lr_w0 = crate::ticks::lcg_raw_always(&RAW_KINDS);
        if let Some(l) = leafrow.as_mut() {
            l.begin_run(p);
        }
        // 診断 `ENOMOTO_MIP_DEBUG_PACKLCG`: 箱詰めの判定の影の数え (定義域も溜めも変えない)
        let mut packlcg = self.packlcg.take();
        if let Some(l) = packlcg.as_mut() {
            l.begin_run(p);
        }
        // 試作 `ENOMOTO_MIP_LEAFROW`: 葉の LP の証明の行の溜め
        let mut raw = self.raw.take();
        if let Some(w) = raw.as_mut() {
            w.begin_run(p);
        }
        let mut under = Under::Budget;
        // 仮定つきの呼び出しの前後は写しの始めから (前の仮定の決定を残さない)
        if !assum.is_empty() || self.under {
            let tlen = if lcgtbl { 0 } else { decs.first().map_or(table.len(), |&(_, t)| t) };
            heap_reinsert(&mut heap, p, &d, base, &act);
            d.backtrack_to(p, base);
            decs.clear();
            table.truncate(tlen);
            prop_pos = base;
        }
        self.under = !assum.is_empty();
        self.under_snap = None;
        // 仮定の段の定義域を取ったときの衝突の数 (衝突の後の降り直しで取り直す。決定ごとには取らない)
        let mut snap_c = u64::MAX;
        let aset: crate::fixhash::HashSet<(usize, bool, u64)> = assum.iter().map(|&(j, up, v)| (j, up, v.to_bits())).collect();
        // 成り立っていると確かめた仮定の数 (前から続けて。後戻りで 0 に戻す)
        let mut ai0 = 0usize;
        let mut pend_proof: Option<(Vec<(usize, f64)>, f64)> = None;
        // 試作 `LCGLPARM` ([`super::lcglparm`]): `pend_proof` が途中の段の LP の証明か (葉の LP の証明なら偽) と、今の矛盾がそれから始まったか
        let mut pend_node = false;
        let mut conf_node = false;
        let mut last = std::time::Instant::now();
        // 診断 `ENOMOTO_MIP_DYNCOUNT`: 秒の期限で止まったか
        let mut wall_hit = false;
        // 試作 `LCGSYM` の `i`: 写しの節の溜めが見終えた記録の位置 (後戻りで `prop_pos` とともに下げる)
        let mut ipos = prop_pos;
        'main: loop {
            ipos = ipos.min(prop_pos);
            let now = std::time::Instant::now();
            out.max_step = out.max_step.max((now - last).as_secs_f64());
            last = now;
            if used() > prm.budget_ticks
                || prm.stop.is_some_and(|f| f.load(std::sync::atomic::Ordering::Relaxed))
                || super::zeroside::stopped()
                || prm.deadline.is_some_and(|dl| now >= dl)
                || wall_net.get().is_some_and(|w| now >= w)
            {
                wall_hit = !(used() > prm.budget_ticks) && !prm.stop.is_some_and(|f| f.load(std::sync::atomic::Ordering::Relaxed)) && !super::zeroside::stopped();
                out.end = End::Timeout;
                break 'main;
            }
            // 伝播 (固定点まで)。矛盾なら解析の始点
            let u = host.limit().min(cutoff);
            obj_dep |= u.is_finite();
            conf_node = false;
            // 次の矛盾が葉の LP の証明の行そのものから始まるか (診断)
            let conf_leaf = pend_proof.is_some() && !pend_node;
            let conflict: Option<Start> = 'prop: loop {
                // 葉の LP の証明の行 (前の周で受け取った。定義域は変えていないので破れたまま)
                if let Some((c, r)) = pend_proof.take() {
                    conf_node = pend_node;
                    break 'prop Some(Start::Proof(c, r));
                }
                let s0 = d.stack_len();
                // 伝播の途中でも止める合図・期限を見る (1 周が長い問題で時間の上限を越えないため)。止めたら固定点ではないので、
                // 矛盾とも閉じたとも見ずに打ち切る (締めた境界は正しいまま)
                // 期限を渡さない呼び出し (手間の予算だけ。試作 `PRELCG` の前処理の中) では、伝播の途中でも手間の予算を見る
                // (連続列の境界の締めが収束しない問題で伝播が終わらなかった: fuzz_slack の種 555)
                // 壁時計の安全網 (`wall_net`) は 256 回に 1 回だけ読む (行ごとに呼ばれる)。期限も 64 回に 1 回だけ時刻を読む (行ごとの
                // `Instant::now` が伝播の手間の何割かになっていた。analysis/wasteaudit_20261213 の 3 節。止まるのが高々 63 行遅れるだけで、
                // 期限で止まるのはもともと壁時計しだい。手間の予算・止めの合図は毎回見る)
                // 手間の合計も、伝播の間に増えうる量が残りに届くまでは読まない (止まる所は毎回読むのと同じ。[`crate::ticks::PropGate`])
                let mut gate = crate::ticks::PropGate::new(tkx_w6);
                let mut nh = 0u32;
                let mut halt = || {
                    nh = nh.wrapping_add(1);
                    prm.stop.is_some_and(|f| f.load(std::sync::atomic::Ordering::Relaxed))
                        || super::zeroside::stopped()
                        || (nh & 63 == 0 && prm.deadline.is_some_and(|dl| std::time::Instant::now() >= dl))
                        || (prm.deadline.is_none() && gate.over(prm.budget_ticks, &used))
                        || (nh & 255 == 0 && wall_net.get().is_some_and(|w| std::time::Instant::now() >= w))
                };
                let wc0 = super::domain::work_cuts();
                let u0 = used();
                match d.propagate_stop(p, &mut halt) {
                    // `ENOMOTO_MIP_LCGCREEP` ([`lcg_creep`]): 上限のない整数列どうしの押し上げが終わらない。この回をやめ、記録を捨てる
                    Some(true) if d.creeping(p, s0, wc0, "search") => {
                        heap_reinsert(&mut heap, p, &d, base, &act);
                        d.backtrack_to(p, base);
                        let tlen = if lcgtbl { 0 } else { decs.first().map_or(table.len(), |&(_, t)| t) };
                        decs.clear();
                        table.truncate(tlen);
                        prop_pos = base;
                        out.end = End::Timeout;
                        break 'main;
                    }
                    Some(true) => {}
                    Some(false) => break 'prop Some(Start::Src),
                    None => {
                        wall_hit = !(used() > prm.budget_ticks) && !prm.stop.is_some_and(|f| f.load(std::sync::atomic::Ordering::Relaxed));
                        out.end = End::Timeout;
                        out.prop_halts += 1;
                        out.max_step = out.max_step.max(last.elapsed().as_secs_f64());
                        break 'main;
                    }
                }
                if u.is_finite() && !prm.obj.is_empty() {
                    if COUNT_OBJ_ROW.with(|c| c.get()) {
                        crate::ticks::add(crate::ticks::PROP, prm.obj.len() as u64);
                    }
                    // `ENOMOTO_MIP_LCGOBJSTEP` の `o` (既定は入、2026-12-11 に既定化。analysis/savsched_oom_20261211): 連続列は行の伝播と同じ締め幅の決まり
                    // ([`super::domain::Domain::cont_step`]) で締める。`=0` の前の形は締め幅の下限なしで、目的に連続列の多い
                    // savsched1 では決定ごとに連続列のほぼ全部 (3 万列) を少しずつ締め、探索役の記録が 1 区切りで 1 億項目 (数 GB) を越えた
                    let cf = if lcg_obj_step('o') { d.cont_step() } else { 0.0 };
                    let skip = seen_rows.as_mut().is_some_and(|s| s.obj_skip(&mut d, u, cf));
                    let q = d.stack_len();
                    let res = if skip {
                        debug_assert!(matches!(d.clone().tighten_le_row(p, prm.obj.iter().copied(), u, cf, false, |_| {}), LeRowTighten::Done(0) | LeRowTighten::Skip));
                        crate::ticks::lcg_count(7, prm.obj.len() as u64 + 1);
                        LeRowTighten::Skip
                    } else {
                        d.tighten_le_row(p, prm.obj.iter().copied(), u, cf, false, |dd| dd.set_obj_tag())
                    };
                    if let Some(s) = seen_rows.as_mut().filter(|_| !skip) {
                        s.obj_note(q, u, cf, matches!(res, LeRowTighten::Done(0) | LeRowTighten::Skip));
                    }
                    match res {
                        LeRowTighten::Infeasible => {
                            self.obj_stats[0] += 1;
                            if lin_obj {
                                let (c, r) = lin.learn_obj(p, &d, prm.obj.to_vec(), u);
                                break 'prop Some(Start::Proof(c, r));
                            }
                            break 'prop Some(Start::Obj(u));
                        }
                        LeRowTighten::Done(nn) => self.obj_stats[1] += nn as u64,
                        LeRowTighten::Skip => {}
                    }
                    d.set_external(false);
                    if d.infeasible {
                        break 'prop Some(Start::Src);
                    }
                }
                // 試作 `ENOMOTO_MIP_LCGSHARE` の `p`: 木から受け取った行 (境界の変わった列を含むもの。置き直した直後は全部) で締める。締めた変更の
                // 理由は表の行 (係数, 右辺) にして、解析で遡れるようにする。破れていれば、その行から解析する
                if !rows.is_empty() {
                    let mut idx: Vec<u32> = if std::mem::take(&mut rows_all) || (eq_rows && prop_pos.min(s0) <= base) {
                        (0..rows.len() as u32).collect()
                    } else {
                        let mut v: Vec<u32> = Vec::new();
                        for (j, _, _) in d.changes_since(prop_pos.min(s0)) {
                            if let Some(rs) = row_cols.get(j) {
                                v.extend_from_slice(rs);
                            }
                        }
                        v.sort_unstable();
                        v.dedup();
                        v
                    };
                    for r in idx.drain(..) {
                        let (c, k, is_obj) = &rows[r as usize];
                        let rhs = if *is_obj { u - k } else { *k };
                        if !rhs.is_finite() {
                            continue;
                        }
                        let tl = &mut table;
                        // `ENOMOTO_MIP_LCGOBJSTEP` の `l`: 受け取った行も行の伝播と同じ締め幅の決まりで締める
                        let cf = if lcg_obj_step('l') { d.cont_step() } else { 0.0 };
                        // 理由の表には、締め始める前に空の行で番号だけ取り、締めたときだけ行の中身を入れる (締めなければ捨てる。
                        // 以前は調べる行ごとに行を複製して入れ、締めなければ捨てていた。analysis/copyaudit_20261213。表は解析でしか読まない)
                        match d.tighten_le_row(p, c.iter().copied(), rhs, cf, false, |dd| {
                            tl.push((TCoefs::Own(Vec::new()), rhs));
                            dd.set_cut_tag(TAG_OFF + tl.len() - 1);
                        }) {
                            LeRowTighten::Infeasible => {
                                self.row_stats[0] += 1;
                                break 'prop Some(Start::Proof(c.clone(), rhs));
                            }
                            LeRowTighten::Done(0) => {
                                table.pop();
                            }
                            LeRowTighten::Done(nn) => {
                                table.last_mut().unwrap().0 = TCoefs::Own(c.clone());
                                self.row_stats[1] += nn as u64;
                            }
                            LeRowTighten::Skip => {}
                        }
                        d.set_external(false);
                        if d.infeasible {
                            self.row_stats[0] += 1;
                            break 'prop Some(Start::Src);
                        }
                    }
                }
                // 試作 `ENOMOTO_MIP_LINLEARN`: 学んだ線形の行 (境界の変わった列を含むものと新しいもの。整理の後と始めに戻した後は全部) で締める。
                // 理由は表の行 (係数, 右辺) にする (受け取った行と同じ形。説明の持ち上げもそのまま使える)。破れていれば、その行から解析する
                let tlin = lin_conf.then(|| super::linlearn::LinClock::start(super::linlearn::clock_kind::LIN_PROP));
                if lin_on && lin.len() > 0 {
                    // `ENOMOTO_MIP_LCGOBJSTEP` の `g`: 始めからの変更の記録が、全列の上下限の数 (2n) より長い間だけ、行の伝播と同じ締め幅の下限を
                    // 当てる。0-1 の列は 1 度固定すれば終わりなので、この長さを越えるのは、成果 (列の固定) なしに同じ列を狭め直しているとき。
                    // neos-873061 の 4T では、外から入れた 12 万項の行 2 本が、決定 1 回ごとに連続列 2〜4 万本をわずかに締め、整数列は 1 つも
                    // 動かず、決定 1.4 万回で記録が 1.7 億項目 (数 GB) になっていた (analysis/rootlp_20261224 の 15 節)
                    let long = lcg_obj_step('g') && d.stack_len().saturating_sub(base) > 2 * p.n;
                    if long && !lin_long {
                        lin_long = true;
                        if super::hybrid::lcgmem() {
                            eprintln!("MIP: LCGOBJSTEP g: change record {} > 2n {} after {} decisions", d.stack_len() - base, 2 * p.n, decs.len());
                        }
                    }
                    let lin_step = if lcg_obj_step('l') || long { d.cont_step() } else { 0.0 };
                    let all = std::mem::take(&mut lin.all);
                    if let Some(s) = seen_rows.as_mut() {
                        s.begin(&mut d, &lin, all);
                    }
                    let idx: Vec<u32> = if all {
                        lin.fresh.clear();
                        (0..lin.len() as u32).collect()
                    } else {
                        let mut v: Vec<u32> = std::mem::take(&mut lin.fresh);
                        for (j, _, _) in d.changes_since(prop_pos.min(s0)) {
                            v.extend(lin.rows_of(j).iter().map(|&e| e >> 1));
                        }
                        v.sort_unstable();
                        v.dedup();
                        v
                    };
                    for r in idx {
                        // 調べても前と同じく何も起きない行: 数え (手間も) だけ、調べたときと同じに足す
                        let known = seen_rows.as_mut().and_then(|s| {
                            s.scan(&d, &lin);
                            s.row_skip(r, lin.row(r).1, lin_step)
                        });
                        if let Some(skipped) = known {
                            debug_assert!(matches!(d.clone().tighten_le_row(p, lin.row(r).0.iter().copied(), lin.row(r).1, lin_step, false, |_| {}), LeRowTighten::Done(0) | LeRowTighten::Skip));
                            crate::ticks::lcg_count(7, lin.row(r).0.len() as u64 + 1);
                            lin.st[10] += 1;
                            lin.st[11] += 1;
                            lin.st[12] += u64::from(skipped);
                            lin.note_check(r, false);
                            continue;
                        }
                        let q = d.stack_len();
                        // 差分で持つ活動量から、何も締まらないと分かる行: 読まずに、調べたときと同じに数える
                        if seen_rows.as_mut().is_some_and(|s| s.act_skip(r, &d, &lin)) {
                            debug_assert!(matches!(d.clone().tighten_le_row(p, lin.row(r).0.iter().copied(), lin.row(r).1, lin_step, false, |_| {}), LeRowTighten::Done(0)));
                            crate::ticks::lcg_count(7, lin.row(r).0.len() as u64 + 1);
                            lin.st[10] += 1;
                            lin.st[11] += 1;
                            lin.note_check(r, false);
                            if let Some(s) = seen_rows.as_mut() {
                                s.row_note(r, q, lin.row(r).1, lin_step, &LeRowTighten::Done(0));
                            }
                            continue;
                        }
                        let res = {
                            let (c, rhs) = lin.row(r);
                            let tl = &mut table;
                            // `ENOMOTO_MIP_LCGOBJSTEP` の `l`: 学んだ線形の行も行の伝播と同じ締め幅の決まりで締める
                            let cf = lin_step;
                            // 理由の表の行の中身は、締めたときだけ下で入れる (受け取った行と同じ)
                            d.tighten_le_row(p, c.iter().copied(), rhs, cf, false, |dd| {
                                tl.push((TCoefs::Own(Vec::new()), rhs));
                                dd.set_cut_tag(TAG_OFF + tl.len() - 1);
                            })
                        };
                        if matches!(res, LeRowTighten::Done(nn) if nn > 0) {
                            table.last_mut().unwrap().0 = TCoefs::Shared(lin.row_shared(r));
                        }
                        if let Some(s) = seen_rows.as_mut() {
                            s.row_note(r, q, lin.row(r).1, lin_step, &res);
                        }
                        lin.st[10] += 1;
                        lin.note_check(r, !matches!(res, LeRowTighten::Done(0) | LeRowTighten::Skip));
                        if matches!(res, LeRowTighten::Done(0) | LeRowTighten::Skip) {
                            lin.st[11] += 1;
                        }
                        if matches!(res, LeRowTighten::Skip) {
                            lin.st[12] += 1;
                        }
                        match res {
                            LeRowTighten::Infeasible => {
                                lin.note_use(r, true, 0);
                                let (c, rhs) = lin.row(r);
                                break 'prop Some(Start::Proof(c.to_vec(), rhs));
                            }
                            LeRowTighten::Done(0) => {
                                table.pop();
                            }
                            LeRowTighten::Done(nn) => lin.note_use(r, false, nn),
                            LeRowTighten::Skip => {}
                        }
                        d.set_external(false);
                        if d.infeasible {
                            lin.note_use(r, true, 0);
                            break 'prop Some(Start::Src);
                        }
                    }
                }
                if let Some(t) = tlin {
                    lin.us[1] += t.us();
                }
                let tcl = lin_conf.then(|| super::linlearn::LinClock::start(super::linlearn::clock_kind::CL_PROP));
                let tl = &mut table;
                let lrr = leafrow.as_deref();
                let mut tagger = |c: &Clause, dd: &mut Domain| {
                    if let Some(l) = lrr {
                        l.note_prop(l.is_leaf_clause(&c.to_vec()));
                    }
                    tl.push(own(encode_cl(c, -f64::NAN)));
                    dd.set_cut_tag(TAG_OFF + tl.len() - 1);
                };
                let pres = pool.propagate_tag(p, &mut d, prop_pos.min(s0), Some(&mut tagger));
                if let Some(t) = tcl {
                    lin.us[2] += t.us();
                }
                if pres.is_err() {
                    d.set_external(false);
                    break 'prop Some(match pool.last_conflict.take() {
                        Some(c) if !d.infeasible => Start::Lits(c),
                        _ => Start::Src,
                    });
                }
                if sym.is_some() {
                    let tl = &mut table;
                    let sy = sym.as_deref();
                    let mut stagger = |c: &Clause, dd: &mut Domain| {
                        // 二本立て: 対の節が今の記録で同じ文字を伝播するなら、印付きの行のすぐ後ろに対の節の行を置く
                        let pc = sy.filter(|s| s.dual && !s.pairs.is_empty()).and_then(|s| s.pairs.get(&clause_key(&c.to_vec())));
                        if let Some(pc) = pc {
                            let open: Vec<Lit> = c.iter().filter(|l| !lit_holds(p, dd, l)).collect();
                            if open.len() == 1 && pc.contains(&open[0]) && pc.iter().all(|l| *l == open[0] || lit_holds(p, dd, l)) {
                                tl.push(own(encode_cl(c, f64::from_bits(SYM_MARK_PAIR))));
                                tl.push(own(encode(pc)));
                                dd.set_cut_tag(TAG_OFF + tl.len() - 2);
                                return;
                            }
                        }
                        tl.push(own(encode_cl(c, f64::from_bits(SYM_MARK))));
                        dd.set_cut_tag(TAG_OFF + tl.len() - 1);
                    };
                    if spool.propagate_tag(p, &mut d, prop_pos.min(s0), Some(&mut stagger)).is_err() {
                        d.set_external(false);
                        break 'prop Some(match spool.last_conflict.take() {
                            Some(c) if !d.infeasible => Start::SymLits(c),
                            _ => Start::Src,
                        });
                    }
                }
                if let Some(l) = logic.as_deref_mut() {
                    if l.propagate(p, &mut d, prop_pos.min(s0)).is_err() {
                        break 'prop Some(Start::Src);
                    }
                }
                prop_pos = s0;
                // `ENOMOTO_MIP_LCGCREEP` の `n` (既定): 押し上げは節の溜めの伝播の中でも起きるので、1 周の終わりで見る。この回をやめ、記録を捨てる
                // 試作 `ENOMOTO_MIP_PRCAP` の `b` ([`super::prelcg::prcap`]): 手間の予算だけの呼び出し (前処理の LCG) で、打ち切られた伝播が
                // 回の残りの予算の中で固定点に着かないと見込めたら、同じくやめる
                if d.creeping_far(p, s0, wc0) || (prm.deadline.is_none() && super::prelcg::prcap('b') && d.creeping_over(p, s0, wc0, used() - u0, prm.budget_ticks - used())) {
                    heap_reinsert(&mut heap, p, &d, base, &act);
                    d.backtrack_to(p, base);
                    let tlen = if lcgtbl { 0 } else { decs.first().map_or(table.len(), |&(_, t)| t) };
                    decs.clear();
                    table.truncate(tlen);
                    prop_pos = base;
                    out.end = End::Timeout;
                    break 'main;
                }
                if d.stack_len() == s0 {
                    // 試作 `LCGSYM`: 固定点で約束を伝播する (締めたら伝播を続ける)
                    if let Some(s) = sym.as_deref().filter(|s| s.lex) {
                        let tl0 = std::time::Instant::now();
                        let rl = sym_lex_prop(s, p, &mut d, &mut table);
                        out.sym[10] += tl0.elapsed().as_micros() as u64;
                        match rl {
                            Err(c) => {
                                out.sym[1] += 1;
                                break 'prop Some(Start::SymLits(c));
                            }
                            Ok(0) => {}
                            Ok(k) => {
                                // 約束の締めの後は、写しの節より先に伝播をやり直す
                                out.sym[0] += k as u64;
                                if d.infeasible {
                                    break 'prop Some(Start::Src);
                                }
                                continue 'prop;
                            }
                        }
                    }
                    // 試作 `LCGSYM` の `i`: 写しの節 (約束の伝播が止まった後だけ)
                    if sym.as_deref().is_some_and(|s| s.images) {
                        let tl = &mut table;
                        let mut ni = 0u64;
                        let mut itagger = |c: &Clause, dd: &mut Domain| {
                            tl.push(own(encode_cl(c, -f64::NAN)));
                            dd.set_cut_tag(TAG_OFF + tl.len() - 1);
                            ni += 1;
                        };
                        let ti0 = std::time::Instant::now();
                        let r = ipool.propagate_tag(p, &mut d, ipos.min(s0), Some(&mut itagger));
                        out.sym[11] += ti0.elapsed().as_micros() as u64;
                        ipos = s0;
                        out.sym[5] += ni;
                        if r.is_err() {
                            d.set_external(false);
                            out.sym[6] += 1;
                            break 'prop Some(match ipool.last_conflict.take() {
                                Some(c) if !d.infeasible => Start::Lits(c),
                                _ => Start::Src,
                            });
                        }
                        if d.stack_len() != s0 {
                            continue 'prop;
                        }
                    }
                    // 試作 `ENOMOTO_MIP_LEAFROW`: ほかの伝播が全部止まった所で、葉の LP の証明の行を調べる (出たものは全部、ほかの知識にない情報)
                    if let Some(w) = raw.as_mut().filter(|w| w.pool.len() > 0) {
                        let others = pool.stats[0][1] + pool.stats[0][2] + lin.st[4] + lin.st[5];
                        match w.prop(p, &mut d, &mut table, u, others) {
                            RawRes::Conflict(c, r) => break 'prop Some(Start::Proof(c, r)),
                            RawRes::Src => break 'prop Some(Start::Src),
                            RawRes::Tight => continue 'prop,
                            RawRes::None => {}
                        }
                    }
                    break 'prop None;
                }
            };
            prop_pos = d.stack_len();
            if let Some(l) = leafrow.as_mut() {
                match &conflict {
                    Some(st) => l.on_conflict(&mut d, conf_leaf, if let Start::Lits(c) = st { Some(c) } else { None }),
                    None => {
                        for (k, c, r) in l.check(&mut d, p, u, decs.len()) {
                            if !l.ana_ok() {
                                break;
                            }
                            // 診断 [`super::cutrow`]: 影の矛盾を今の道と同じ解析にかけ、学ぶ節の長さを見る (別のスレッドで回し、手間の時計に入れない)
                            let ta = std::time::Instant::now();
                            let (dd, tb, obj, ml) = (&d, &table, prm.obj, prm.max_len);
                            let f = super::domain::own(move || {
                                let look = |r: i32| -> Option<(Vec<(usize, f64)>, f64)> {
                                    if r == OBJ_REASON {
                                        return u.is_finite().then(|| (obj.to_vec(), u));
                                    }
                                    super::domain::cut_reason_id(r).and_then(|i| i.checked_sub(TAG_OFF)).and_then(|i| tb.get(i).map(trow_vec))
                                };
                                let v = dd.analyze_multi_bumps(p, ConflictStart::Proof(&c, r), ml, false, None, Some(&look)).into_iter().next().filter(|c| !c.is_empty())?;
                                let mut lv: Vec<u32> = dd.lit_pos_levels(&v).iter().map(|&(_, l)| l).filter(|&l| l > 0).collect();
                                lv.sort_unstable();
                                lv.dedup();
                                Some((v.len() as u64, lv.len() as u64))
                            });
                            let v = std::thread::scope(|s| s.spawn(f).join().ok().flatten());
                            let n = decs.len() as u64;
                            let (len, lbd) = v.unwrap_or((n, n));
                            l.note_shadow(k, len, lbd, v.is_none(), ta.elapsed().as_nanos() as u64);
                        }
                    }
                }
            }
            if let Some(l) = packlcg.as_mut() {
                if conflict.is_some() {
                    l.on_conflict(&mut d);
                } else {
                    let pre = decs.len() <= assum.len() && decs.iter().all(|&(k, _)| k < d.stack_len() && { let e = d.trail_entry(k); aset.contains(&(e.0, e.1, e.2.to_bits())) });
                    if let Some(sh) = l.check(&mut d, p, prm.obj, u, decs.len(), pre) {
                        // 影の矛盾を今の道と同じ解析と、決定だけの切り口にかける (別のスレッドで回し、手間の時計に入れない)
                        let ta = std::time::Instant::now();
                        let (dd, tb, obj, ml) = (&mut d, &table, prm.obj, prm.max_len);
                        let f = super::domain::own(move || {
                            let look = |r: i32| -> Option<(Vec<(usize, f64)>, f64)> {
                                if r == OBJ_REASON {
                                    return u.is_finite().then(|| (obj.to_vec(), u));
                                }
                                super::domain::cut_reason_id(r).and_then(|i| i.checked_sub(TAG_OFF)).and_then(|i| tb.get(i)).filter(|w| !is_sym_row(w.1)).map(trow_vec)
                            };
                            let v = dd.analyze_multi_bumps(p, ConflictStart::Lits(&sh.why), ml, false, None, Some(&look)).into_iter().next().filter(|c| !c.is_empty())?;
                            let mut lv: Vec<u32> = dd.lit_pos_levels(&v).iter().map(|&(_, l)| l).filter(|&l| l > 0).collect();
                            lv.sort_unstable();
                            lv.dedup();
                            let fm = std::mem::replace(&mut dd.final_mode, true);
                            let c = dd.analyze_multi_bumps(p, ConflictStart::Lits(&sh.why), usize::MAX / 8, false, None, Some(&look)).into_iter().next().map_or(0, |c| c.len());
                            dd.final_mode = fm;
                            Some((v.len() as u64, lv.len() as u64, c as u64))
                        });
                        let r = std::thread::scope(|s| s.spawn(f).join().ok().flatten());
                        l.note_shadow(r, ta.elapsed().as_nanos() as u64);
                    }
                }
            }
            if let Some(st) = conflict {
                out.conflicts += 1;
                // 診断 `ENOMOTO_MIP_DETTRACE` (既定では使わない、analysis/parlcg_20261213 の 9 節): 衝突ごとに、スレッド・衝突の数・手間の部分ごとの生の数・
                // 決定の並びの指紋を出す (同じ条件の 2 回の実行で、最初に分かれる所を探す)
                if dettrace() {
                    let h = format!("{decs:?}").bytes().fold(0xcbf2_9ce4_8422_2325u64, |h, b| (h ^ b as u64).wrapping_mul(0x100_0000_01b3));
                    let hd = (0..p.n).fold(0xcbf2_9ce4_8422_2325u64, |h, j| (h ^ d.lo[j].to_bits() ^ d.up[j].to_bits().rotate_left(17)).wrapping_mul(0x100_0000_01b3));
                    eprintln!("DETTRACE {:?} c {} decs {} stack {} h {h:016x} dom {hd:016x} raw {:?} lx {:?}", std::thread::current().id(), out.conflicts, decs.len(), d.stack_len(), crate::ticks::raw_parts(), crate::ticks::lcg_raw());
                }
                // 試作 `ENOMOTO_MIP_LCGPRIMAL` の `p`: 打ち切り値がない間、今までで一番長い記録なら、決まった整数列の値を覚える
                if (self.primal || self.track_frac) && !u.is_finite() && d.stack_len() - base > self.tgt_len && (self.tgt.len() == p.n || !self.primal) {
                    self.tgt_len = d.stack_len() - base;
                    if self.primal {
                        for (j, _, _) in d.changes_since(base) {
                            if p.is_int[j] && d.lo[j] == d.up[j] {
                                self.tgt[j] = d.lo[j];
                            }
                        }
                    }
                    let (mut ni, mut nf) = (0usize, 0usize);
                    for j in 0..p.n {
                        if p.is_int[j] {
                            ni += 1;
                            nf += usize::from(d.lo[j] == d.up[j]);
                        }
                    }
                    if ni > 0 {
                        self.primal_frac = self.primal_frac.max(nf as f64 / ni as f64);
                    }
                }
                self.dep_stats[0] += decs.len() as u64;
                self.dep_stats[1] += 1;
                self.dep_stats[2] = self.dep_stats[2].max(decs.len() as u64);
                if decs.is_empty() {
                    // 決定なしで矛盾: ノードの範囲と打ち切りだけから矛盾が出た
                    out.end = if out.unknown_leaves == 0 { End::Closed } else { End::Timeout };
                    break 'main;
                }
                let obj_lim = u;
                // 試作 `LCGSYM`: 印付きの行を遡ったか (学ぶ節が約束に頼るか)
                let sym_used = std::cell::Cell::new(matches!(st, Start::SymLits(_)));
                // 始点の種類 (1 = 約束の矛盾)
                let st_kind = if matches!(st, Start::SymLits(_)) { 1 } else { 0 };
                let sym_leaf = sym.as_deref().is_some_and(|s| s.leaf);
                let lookup = |r: i32| -> Option<(Vec<(usize, f64)>, f64)> {
                    if r == OBJ_REASON {
                        return obj_lim.is_finite().then(|| (prm.obj.to_vec(), obj_lim));
                    }
                    // 下駄より小さい番号は木の求解の表 (この探索役の表ではない): 遡らない
                    let row = super::domain::cut_reason_id(r).and_then(|i| i.checked_sub(TAG_OFF)).and_then(|i| table.get(i).map(trow_vec));
                    if row.as_ref().is_some_and(|rw| is_sym_row(rw.1)) {
                        // 葉の形: さかのぼらない (変更の文字が節に残る)
                        if sym_leaf {
                            return None;
                        }
                        sym_used.set(true);
                    }
                    row
                };
                let mut bumps: Vec<(usize, bool)> = Vec::new();
                let obj_row;
                let lits_c;
                let proof_c;
                // 診断 (LIFTEXPL の数えの種類): 目的と打ち切り値の行の矛盾から始める解析か
                let obj_start = matches!(st, Start::Obj(_));
                let start = match st {
                    Start::Src => match d.conflict {
                        Some(src) => ConflictStart::Src(src),
                        None => ConflictStart::Lits(&[]),
                    },
                    Start::Obj(uu) => {
                        obj_row = prm.obj.to_vec();
                        ConflictStart::Proof(&obj_row, uu)
                    }
                    Start::Lits(c) | Start::SymLits(c) => {
                        lits_c = c;
                        ConflictStart::Lits(&lits_c)
                    }
                    Start::Proof(c, r) => {
                        proof_c = c;
                        ConflictStart::Proof(&proof_c, r)
                    }
                };
                let ta = std::time::Instant::now();
                // LINLEARN の門 (段 5) に渡す節の解析の手間 ([`super::linlearn::LinClock`]。`ENOMOTO_MIP_DET1T` の `w` なら触った項の数)
                let ta_lin = super::linlearn::LinClock::start(super::linlearn::clock_kind::CL_ANAL);
                super::domain::LIFT_OBJ_START.with(|c| c.set(obj_start));
                super::domain::ANA_UNSURE.with(|c| c.set(false));
                let mut confs = d.analyze_multi_bumps(p, start, prm.max_len, false, Some(&mut bumps), Some(&lookup));
                let ana_unsure = super::domain::ANA_UNSURE.with(|c| c.get());
                if self.dec_cut {
                    if let Some(c) = confs.first_mut().filter(|c| c.len() > 2) {
                        d.final_mode = true;
                        let f = d.analyze_multi_bumps(p, ConflictStart::Lits(c), usize::MAX / 8, false, None, Some(&lookup)).into_iter().next();
                        d.final_mode = false;
                        self.dec_cut_n[3] += 1;
                        if let Some(f) = f.filter(|f| !f.is_empty() && f.len() < c.len()) {
                            self.dec_cut_n[0] += 1;
                            self.dec_cut_n[1] += c.len() as u64;
                            self.dec_cut_n[2] += f.len() as u64;
                            *c = f;
                        }
                    }
                }
                super::domain::LIFT_OBJ_START.with(|c| c.set(false));
                out.sym[9] += ta.elapsed().as_micros() as u64;
                // 試作 `ENOMOTO_MIP_LINLEARN` の段 2 (`c`): 同じ衝突を線形の制約のままでも解析する (大域的に正しい節だけの溜めのとき。
                // 約束 (対称性) の行は遡らない)。溜めに入れるかは、節を決めた後に成果で決める
                // 段 5 (`g`): 線形の成果が節に及ばない間は、節の解析の時間 × 成果の比の分だけ線形の解析をする
                let lin_res = if lin_conf && !tainted && st_kind == 0 && {
                    let cu = ta_lin.us();
                    lin.us[3] += cu;
                    lin.gate(cu, pool.stats[0][1] + pool.stats[0][2])
                } {
                    let llook = |r: i32| -> Option<(Vec<(usize, f64)>, f64)> {
                        if r == OBJ_REASON {
                            return obj_lim.is_finite().then(|| (prm.obj.to_vec(), obj_lim));
                        }
                        let row = super::domain::cut_reason_id(r).and_then(|i| i.checked_sub(TAG_OFF)).and_then(|i| table.get(i))?;
                        (!is_sym_row(row.1)).then(|| trow_vec(row))
                    };
                    lin.analyze(p, &d, &start, &llook, prm.max_len, (prm.obj, obj_lim))
                } else {
                    None
                };
                // 二本立て: 約束に頼った (印付きの) 節なら、木に渡す側の解析をもう 1 回 (約束の行は葉、対の節があればそれでさかのぼる)。
                // 約束の矛盾そのものが始点なら、大域的に正しい節は作れないので行わない
                let weak: Option<Vec<Lit>> = if sym.as_deref().is_some_and(|s| s.dual) && sym_used.get() && !matches!(st_kind, 1) {
                    let tw = std::time::Instant::now();
                    let wlookup = |r: i32| -> Option<(Vec<(usize, f64)>, f64)> {
                        if r == OBJ_REASON {
                            return obj_lim.is_finite().then(|| (prm.obj.to_vec(), obj_lim));
                        }
                        let i = super::domain::cut_reason_id(r).and_then(|i| i.checked_sub(TAG_OFF))?;
                        let row = table.get(i)?;
                        if row.1.to_bits() == SYM_MARK_PAIR {
                            return table.get(i + 1).map(trow_vec);
                        }
                        if is_sym_row(row.1) {
                            return None;
                        }
                        Some(trow_vec(row))
                    };
                    let w = d.analyze_multi_bumps(p, start, prm.max_len, false, None, Some(&wlookup)).into_iter().next().filter(|c| !c.is_empty());
                    out.sym[7] += 1;
                    out.sym[8] += tw.elapsed().as_micros() as u64;
                    w
                } else {
                    None
                };
                if let Some(sh) = self.dcb_act.as_mut() {
                    for ((si, sa), g) in sh.0.iter_mut().zip([0.975, 0.9]) {
                        sa.resize(p.n, 0.0);
                        for (j, _) in bumps.iter() {
                            sa[*j] += *si;
                        }
                        *si /= g;
                        if *si > 1e100 {
                            sa.iter_mut().for_each(|a| *a *= 1e-100);
                            *si *= 1e-100;
                        }
                    }
                }
                for (j, _) in bumps {
                    act[j] += inc;
                    if act[j] > 1e100 {
                        // 全部を同じ倍率で縮めるので、山の順は変わらない
                        act.iter_mut().for_each(|a| *a *= 1e-100);
                        inc *= 1e-100;
                    }
                    heap.increased(j, &act);
                }
                inc /= if super::rmb5::on('l') { 1.0 } else { tunable!("ENOMOTO_T_MIP_LCG_DECAY", 0.95, f64) };
                // 学んだ節: 最後の段の 1-UIP (なければ決定の否定の組。ノードの中だけで使う)
                // `neg`: 学ぶ節が決定全部の否定か
                let mut neg = false;
                let (learned, global) = match confs.into_iter().next() {
                    Some(c) if !c.is_empty() => (c, true),
                    _ => {
                        neg = true;
                        let c: Vec<Lit> = decs.iter().map(|&(k, _)| d.trail_entry(k)).map(|(j, up, v, _)| (j, up, v)).collect();
                        // `ENOMOTO_MIP_TAINTANA` ([`taint_ana`]): 根から始めた探索役が、大域的に正しい節・行と打ち切り値だけから矛盾に着いたなら
                        // (まだ tainted でなく、対称性の約束も使っていない)、決定全部の否定も大域的に正しい (`bounded_leaf` と同じ理屈)
                        // 解析が手間・長さの上限で止まったときだけ (行の説明を確かに作れなかったときは、矛盾そのものを疑って今までどおり汚す)
                        (c, taint_ana() && self.root && !tainted && sym.is_none() && !ana_unsure)
                    }
                };
                if neg {
                    NEG_COUNT[if global { 0 } else if tainted { 2 } else { 1 }].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                    self.neg_global |= global;
                }
                let mut replaced = false;
                if let Some((lc, lr, lbd)) = lin_res {
                    let prod = pool.stats[0][1] + pool.stats[0][2];
                    replaced = lin.offer(p, lc, lr, lbd, learned.len(), prod) == super::linlearn::Offer::Replace;
                }
                // 後戻りの段: 節の文字の段 (今の記録で、その文字を成り立たせた変更の決定の段、1 から)。最も高い段の文字が 1 つ (UIP) なら
                // 2 番目に高い段まで戻し (その文字が成り立たなくなり、否定を課せる)、2 つ以上 (解析が UIP まで行き着かなかった) なら最も高い段を
                // 丸ごと外す (否定は課さない)。写しの始めより前には戻さない
                let pl = d.lit_pos_levels(&learned);
                let all_dec: Vec<usize> = (0..d.stack_len()).filter(|&k| d.trail_entry(k).3 == -1).collect();
                let mut lv: Vec<u32> = pl.iter().map(|&(_, l)| l).collect();
                lv.sort_unstable_by(|a, b| b.cmp(a));
                let top = lv.first().copied().unwrap_or(0) as usize;
                let second = lv.get(1).copied().unwrap_or(0) as usize;
                // 段 L を残す = 段 L + 1 の決定 (all_dec[L]) の位置まで戻す
                let keep_lv = if top == second { top.saturating_sub(1) } else { second };
                let target = if keep_lv < all_dec.len() { all_dec[keep_lv].max(base) } else { d.stack_len() };
                let keep = decs.iter().position(|&(k, _)| k >= target).unwrap_or(decs.len());
                // 葉の形: 戻す前の決定の文字 (学んだ節が何も課せないときに、外した段の決定の否定を印付きで課すため)
                let dec_lits: Vec<Lit> = if sym.as_deref().is_some_and(|s| s.lex && s.leaf) {
                    decs.iter().map(|&(k, _)| d.trail_entry(k)).map(|(j, up, v, _)| (j, up, v)).collect()
                } else {
                    Vec::new()
                };
                // 試作 `ENOMOTO_MIP_LCGCONT` (analysis/lcgdup_20261208): 連続列の文字を含む大域の節を学んだら、戻す前の決定の文字を全部覚える
                // (課す文字の否定が緩めた形で定義域を変えないとき、決定の否定の節で代える)
                let cont_dec: Vec<Lit> = if (lcgcont() || self.dup.is_some()) && learned.iter().any(|&(j, _, _)| !p.is_int[j]) {
                    let v: Vec<Lit> = decs.iter().map(|&(k, _)| d.trail_entry(k)).map(|(j, up, v, _)| (j, up, v)).collect();
                    if v.iter().all(|&(j, _, _)| p.is_int[j]) { v } else { Vec::new() }
                } else {
                    Vec::new()
                };
                // phase を覚える (外す 0-1 列の値)
                for (j, _, _) in d.changes_since(target) {
                    if p.is_int[j] && d.lo[j] == d.up[j] {
                        phase[j] = d.lo[j];
                    }
                }
                let tlen = decs.get(keep).map_or(table.len(), |&(_, t)| t);
                // `ENOMOTO_MIP_LCGTBL` (既定) (34 節): 外す決定がない (決定のない段で戻す) ときも、外す記録が指す表の行から後を捨てる
                let tlen = if lcgtbl { d.min_cut_tag_since(target, TAG_OFF).map_or(tlen, |i| i.min(tlen)) } else { tlen };
                heap_reinsert(&mut heap, p, &d, target, &act);
                ai0 = 0;
                d.backtrack_to(p, target);
                decs.truncate(keep);
                table.truncate(tlen);
                // `ENOMOTO_MIP_LCGTBL` (既定): 表が始めより上の記録の 2 倍を超えたら、生きた行だけに詰める (詰める手間は前回から積んだ行の数で償却)
                if lcgtbl && table.len() > tbl_next {
                    compact_table(&mut d, base, &mut table, &mut decs);
                    tbl_next = (2 * (d.stack_len() - base).max(1)).min(TAG_ROOM / 2);
                }
                prop_pos = prop_pos.min(target);
                let marked = sym_used.get();
                out.sym[2] += marked as u64;
                if let Some(l) = leafrow.as_mut() {
                    let mut lv: Vec<u32> = pl.iter().map(|&(_, l)| l).filter(|&l| l > 0).collect();
                    lv.sort_unstable();
                    lv.dedup();
                    l.note_learned(learned.len() as u64, lv.len() as u64);
                }
                if let Some(l) = packlcg.as_mut() {
                    let mut lv: Vec<u32> = pl.iter().map(|&(_, l)| l).filter(|&l| l > 0).collect();
                    lv.sort_unstable();
                    lv.dedup();
                    l.note_learned(learned.len() as u64, lv.len() as u64);
                }
                if let Some(l) = leafrow.as_mut().filter(|_| conf_leaf) {
                    l.note_clause(&learned);
                }
                if let Some(cd) = self.cdiag.as_mut() {
                    cd.note(&learned, !obj_dep);
                }
                if global && !tainted && !marked {
                    if let Some(h) = self.hist.as_mut() {
                        h.push(learned.clone());
                    }
                }
                if global && !tainted && !marked {
                    if let Some(dd) = self.dup.as_mut() {
                        let mut lvs: Vec<u32> = pl.iter().map(|&(_, l)| l).collect();
                        lvs.sort_unstable();
                        lvs.dedup();
                        dd.size[0] += 1;
                        dd.size[1] += learned.len() as u64;
                        dd.size[2] += lvs.len() as u64;
                        dd.note(p, &pool, &learned, false);
                    }
                }
                if global && !tainted && !marked && learned.len() <= prm.max_len && !(neg && taint_ana_keep()) {
                    // 試作 `LCGLPARM`: 途中の段の LP の証明から学んだ節を覚える (木で使われた回数を数えるため。数えるだけ)
                    if conf_node && super::lcglparm::on() {
                        super::lcglparm::note_lp_clause(&learned);
                    }
                    host.on_learn(learned.len());
                    out.learned.push(learned.clone());
                    let mut lv: Vec<u32> = pl.iter().map(|&(_, l)| l).filter(|&l| l > 0).collect();
                    lv.sort_unstable();
                    lv.dedup();
                    out.learned_lbd.push(lv.len().max(1) as u32);
                }
                // 二本立て: 対の節 (大域的に正しい) を覚え、木に渡す (写しの節も作る)
                if let (Some(w), Some(s)) = (weak.as_ref().filter(|_| global && marked), sym.as_deref_mut()) {
                    if s.pairs.len() >= pool_cap() {
                        s.pairs.clear();
                    }
                    s.pairs.insert(clause_key(&learned), w.clone());
                    if !tainted && w.len() <= prm.max_len {
                        out.learned.push(w.clone());
                        out.learned_lbd.push(w.len().max(1) as u32);
                    }
                }
                if !global && !tainted {
                    taint_from = 2;
                }
                tainted |= !global;
                out.local_anal += (!global) as u64;
                // 節を足し、成り立っていない文字が 1 つなら、その否定を理由つきで課す (戻した後は普通それが UIP)。
                // 印付きの節は印付きの溜めに入れる (試作 `LCGSYM`)
                let tp = if marked { &mut spool } else { &mut pool };
                // 段 4 (`LINLEARN` の `r`): 個数の形を節の代わりに入れたら、節は溜めに入れない (後戻りと課す文字には使う)
                if !(replaced && !marked) && tp.add(&learned, false) {
                    tp.rewatch_last(&pl);
                }
                // 試作 `LCGSYM` の写し: 印のない大域の節を生成元で写した節も足す (写した節は写さない)
                // 写す元: 印のない学んだ節、二本立てなら印付きの節の対の節
                let src: Option<&Vec<Lit>> = if !marked { Some(&learned) } else { weak.as_ref() };
                if let (Some(s), Some(src)) = (sym.as_deref().filter(|s| s.images && global), src) {
                    let tc0 = std::time::Instant::now();
                    for g in &s.gens {
                        let img: Vec<Lit> = src.iter().map(|&(j, up, v)| (g[j] as usize, up, v)).collect();
                        if ipool.add(&img, false) {
                            let ipl = d.lit_pos_levels(&img);
                            ipool.rewatch_last(&ipl);
                            out.sym[3] += 1;
                            if !tainted && img.len() <= prm.max_len {
                                out.learned_img.push(img);
                            }
                        }
                    }
                    out.sym[12] += tc0.elapsed().as_micros() as u64;
                }
                let open: Vec<&Lit> = learned.iter().filter(|l| !lit_holds(p, &d, l)).collect();
                if open.len() >= 2 && keep < dec_lits.len() {
                    // 葉の形で、学んだ節 (約束の値を葉に残した) が何も課せない: そのままでは同じ決定に戻って同じ衝突を繰り返す。
                    // 外した段の決定までの否定 (決定と伝播 (約束を含む) から矛盾したので、約束の下で正しい。印付き) を課して進める
                    let c: Vec<Lit> = dec_lits[..=keep].to_vec();
                    spool.add(&c, false);
                    out.sym[2] += 1;
                    let (j, up, v) = dec_lits[keep];
                    table.push(own(encode_sym(&c)));
                    d.set_cut_tag(TAG_OFF + table.len() - 1);
                    let int = p.is_int[j];
                    if up {
                        d.tighten_lower(p, j, if int { v.floor() + 1.0 } else { v });
                    } else {
                        d.tighten_upper(p, j, if int { v.ceil() - 1.0 } else { v });
                    }
                    d.set_external(false);
                } else if open.len() == 1 && {
                    // 課す文字が連続列で、その否定 (緩めた形 x >= v・x <= v) が今の定義域を締めない: このままでは同じ決定に戻って同じ衝突を
                    // 学び直す (analysis/lcgdup_20261208)。`LCGCONT` では、決定を全部打ち消す節 (大域的に正しい。衝突は決定と大域の事実から出た)
                    // を溜めに足し、成り立たない文字が 1 つならその否定を課す
                    let (j, up, v) = *open[0];
                    let noop = !p.is_int[j] && if up { d.lo[j] >= v } else { d.up[j] <= v };
                    if noop {
                        if let Some(dd) = self.dup.as_mut() {
                            dd.cont[0] += 1;
                        }
                    }
                    noop && lcgcont() && !marked && !cont_dec.is_empty()
                } {
                    let c = cont_dec;
                    let op: Vec<Lit> = c.iter().filter(|l| !lit_holds(p, &d, l)).copied().collect();
                    let cm = lcgcont_mode();
                    if (cm == 1 || (4..=6).contains(&cm) || (cm == 2 && op.len() == 1)) && pool.add(&c, false) {
                        pool.set_last_lbd(c.len().max(1) as u32);
                        pool.rewatch_last_import(p, &d);
                    }
                    if let Some(dd) = self.dup.as_mut() {
                        dd.size[3] += 1;
                        dd.size[4] += c.len() as u64;
                        dd.cont[1] += 1;
                        dd.cont[2] += (op.len() == 1) as u64;
                        if env_str!("ENOMOTO_MIP_LCGCONT_DBG").is_some() {
                            let ld: Vec<(usize, bool, f64, f64, f64)> = learned.iter().map(|&(j, u, v)| (j, u, v, d.lo[j], d.up[j])).collect();
                            let cd: Vec<(usize, bool, f64, f64, f64, bool)> = c.iter().map(|&(j, u, v)| (j, u, v, d.lo[j], d.up[j], p.is_int[j])).collect();
                            dd.last = format!("learned {ld:?} dec {cd:?} op {op:?}");
                        }
                    }
                    if op.len() == 1 {
                        let (j, up, v) = op[0];
                        table.push(own(encode(&c)));
                        d.set_cut_tag(TAG_OFF + table.len() - 1);
                        if up {
                            d.tighten_lower(p, j, v.floor() + 1.0);
                        } else {
                            d.tighten_upper(p, j, v.ceil() - 1.0);
                        }
                        d.set_external(false);
                    }
                } else if open.len() == 1 {
                    let (j, up, v) = *open[0];
                    table.push(own(if marked { encode_sym(&learned) } else { encode(&learned) }));
                    d.set_cut_tag(TAG_OFF + table.len() - 1);
                    let int = p.is_int[j];
                    if up {
                        d.tighten_lower(p, j, if int { v.floor() + 1.0 } else { v });
                    } else {
                        d.tighten_upper(p, j, if int { v.ceil() - 1.0 } else { v });
                    }
                    d.set_external(false);
                } else if open.is_empty() {
                    if target <= base {
                        // 写しの始めまで戻しても全部成り立つ: ノードの範囲と打ち切りだけで矛盾
                        out.end = if out.unknown_leaves == 0 { End::Closed } else { End::Timeout };
                        break 'main;
                    }
                    // (段の数え違いの安全網) 写しの始めまで戻して見直す
                    for (j, _, _) in d.changes_since(base) {
                        if p.is_int[j] && d.lo[j] == d.up[j] {
                            phase[j] = d.lo[j];
                        }
                    }
                    let tlen = if lcgtbl { 0 } else { decs.first().map_or(table.len(), |&(_, t)| t) };
                    heap_reinsert(&mut heap, p, &d, base, &act);
                    ai0 = 0;
                    d.backtrack_to(p, base);
                    decs.clear();
                    table.truncate(tlen);
                    prop_pos = base;
                    if learned.iter().all(|l| lit_holds(p, &d, l)) {
                        out.end = if out.unknown_leaves == 0 { End::Closed } else { End::Timeout };
                        break 'main;
                    }
                }
                // 再スタート
                if out.conflicts >= next_restart {
                    // 試作の診断 `ENOMOTO_MIP_PRELCG_KNUTH` ([`knuth_dives`]): PRELCG の主の探索役の再スタートごと
                    if knuth_k() > 0 && KNUTH_ON.with(|f| f.get()) {
                        let uk = host.limit().min(cutoff);
                        let kw = std::time::Instant::now();
                        let (lr, dead, kt, md) = knuth_dives(p, &d, base, &pool, prm.obj, uk, knuth_k());
                        // 潜りの壁時計の分、安全網を後ろへずらす (本体の道筋を変えない)
                        wall_net.set(wall_net.get().map(|w| w + kw.elapsed()));
                        eprintln!("MIP: KNUTH restart conflicts {} ticks {:.4e} log2R {:.3} mean depth {:.2} dead {:.3} dive ticks {:.3e}", out.conflicts, used(), lr, md, dead, kt);
                    }
                    super::dyncount_branch::rec_main(super::dyncount_branch::K::Luby, true, true);
                    restart_i += 1;
                    next_restart = out.conflicts + self.restart_unit * luby(restart_i);
                    out.restarts += 1;
                    if super::lcgx('c') {
                        pool.reduce_rank();
                        if sym.is_some() {
                            spool.reduce_rank();
                            ipool.reduce_rank();
                        }
                    }
                    for (j, _, _) in d.changes_since(base) {
                        if p.is_int[j] && d.lo[j] == d.up[j] {
                            phase[j] = d.lo[j];
                        }
                    }
                    // 試作 `ENOMOTO_MIP_LCGPRIMAL` の `p`: 打ち切り値がない間は、phase を一番長い記録のときの値に戻す
                    if self.primal && !u.is_finite() && self.tgt.len() == p.n {
                        for j in 0..p.n {
                            if p.is_int[j] {
                                phase[j] = self.tgt[j];
                            }
                        }
                    }
                    let tlen = if lcgtbl { 0 } else { decs.first().map_or(table.len(), |&(_, t)| t) };
                    heap_reinsert(&mut heap, p, &d, base, &act);
                    ai0 = 0;
                    d.backtrack_to(p, base);
                    decs.clear();
                    table.truncate(tlen);
                    prop_pos = base;
                    if prog {
                        prog_line(p, &d, base, &out, &mut prog_i, crate::ticks::total() - prog_t0, "restart");
                    }
                    // 試作 `ENOMOTO_MIP_CLSIMP` の `r`: 再スタートで学んだ節を簡単にする (答え待ちの葉がある間は回さない)
                    if super::clause_simp::has('r') && !(leafq && issued > self.confirmed) {
                        pool.simp_search += crate::ticks::total() - simp_s0;
                        if super::clause_simp::run(p, &mut d, &mut pool, logic.as_deref_mut(), base).is_some() {
                            prop_pos = 0;
                        }
                        simp_s0 = crate::ticks::total();
                    }
                    // 試作 `ENOMOTO_MIP_EQLIT` の `r` ([`super::eqlit`]): 再スタートで、途中で学んだ長さ 2 の節も材料にして同値の文字をまとめる
                    // (答え待ちの葉がある間と、対称性の約束を使う間は回さない)
                    if super::eqlit::has('r') && !(leafq && issued > self.confirmed) && sym.is_none() {
                        if let Some(r) = super::eqlit::reduce(p, &mut pool, &self.impl_edges, &mut self.eq) {
                            if r.pool_changed {
                                prop_pos = 0;
                            }
                            if r.rows_changed {
                                self.install_rows(p);
                                rows = self.rows.clone();
                                row_cols = self.row_cols.clone();
                                rows_all = true;
                                eq_rows = !self.eq.rows.is_empty();
                            }
                        }
                    }
                    if out.restarts >= prm.max_restarts {
                        out.end = End::Timeout;
                        break 'main;
                    }
                }
                continue;
            }
            // 仮定: 並びの順に、成り立っていない最初のものを決定として置く。否定が成り立っていれば final conflict の解析で core を返す
            if !assum.is_empty() {
                let mut next: Option<Lit> = None;
                // 前から続けて成り立っている仮定は、後戻りまで成り立ち続ける (境界は締まるだけ) ので、`ai0` から見る
                let mut all_held = true;
                for (ai, a) in assum.iter().enumerate().skip(ai0) {
                    if lit_holds(p, &d, a) {
                        if all_held {
                            ai0 = ai + 1;
                        }
                        continue;
                    }
                    all_held = false;
                    let (j, up, v) = *a;
                    let falsified = if up { d.lo[j] > v } else { d.up[j] < v } || (self.cont_open && !p.is_int[j] && if up { d.lo[j] >= v } else { d.up[j] <= v });
                    if !falsified {
                        next = Some(*a);
                        break;
                    }
                    // 否定 (成り立っている文字) から決定まで遡る
                    let neg: Lit = if up { (j, false, d.lo[j]) } else { (j, true, d.up[j]) };
                    let obj_lim = u;
                    let lookup = |r: i32| -> Option<(Vec<(usize, f64)>, f64)> {
                        if r == OBJ_REASON {
                            return obj_lim.is_finite().then(|| (prm.obj.to_vec(), obj_lim));
                        }
                        super::domain::cut_reason_id(r).and_then(|i| i.checked_sub(TAG_OFF)).and_then(|i| table.get(i).map(trow_vec))
                    };
                    d.final_mode = true;
                    let fin = d.analyze_multi_bumps(p, ConflictStart::Lits(&[neg]), usize::MAX / 8, false, None, Some(&lookup));
                    d.final_mode = false;
                    let lits: Option<&Vec<Lit>> = fin.first().filter(|c| !c.is_empty());
                    // 残った文字に、置いた仮定から出ないもの (理由の付かない伝播で決まった変更) があれば、どの仮定に頼ったかは分からない。
                    // 仮定の全部を核とする (弱くなる向きだけ)。黙って落とすと、要る仮定の抜けた核になる (analysis/presgap_20270102 の 17 節)
                    let sure = lits.is_none_or(|c| c.iter().all(|l| assum.iter().any(|b| b.0 == l.0 && b.1 == l.1 && if l.1 { b.2 <= l.2 + 1e-9 * (1.0 + l.2.abs()) } else { b.2 >= l.2 - 1e-9 * (1.0 + l.2.abs()) })));
                    // 診断 `ENOMOTO_MIP_DEBUG_CORE`: 核を作るたびに 1 行 (仮定の数・置いた仮定の全部にしたか・自由な決定の数)
                    if env_str!("ENOMOTO_MIP_DEBUG_CORE").is_some() {
                        let free = decs.iter().filter(|&&(k, _)| { let (j, up, v, _) = d.trail_entry(k); !aset.contains(&(j, up, v.to_bits())) }).count();
                        eprintln!("MIP: DEBUG_CORE assum {} all {} free {free} lits {:?}", assum.len(), !sure, lits.filter(|_| !sure).map(|c| c.iter().take(6).collect::<Vec<_>>()));
                    }
                    let lits = lits.filter(|_| sure);
                    // core: 組に決定として現れた仮定 (同じ列・側) と、成り立たなくなった仮定そのもの。解析できなければ、置いた仮定の全部
                    let mut core: Vec<Lit> = assum
                        .iter()
                        .filter(|b| *b != a && lit_holds(p, &d, b) && lits.is_none_or(|c| c.iter().any(|&(j2, up2, _)| j2 == b.0 && up2 == b.1)))
                        .copied()
                        .collect();
                    core.push(*a);
                    under = Under::Unsat { core, cutoff: obj_dep.then_some(u) };
                    break;
                }
                if !matches!(under, Under::Budget) {
                    break 'main;
                }
                // 置かれている決定が全部仮定のときだけ (衝突の後の後戻りが仮定の段より上で止まると、自由な決定が残っている。
                // その決定に頼る境界はノードの部分木でも成り立たない)
                if next.is_none()
                    && snap_c != out.conflicts
                    && decs.iter().all(|&(k, _)| {
                        let (j, up, v, _) = d.trail_entry(k);
                        aset.contains(&(j, up, v.to_bits()))
                    })
                {
                    snap_c = out.conflicts;
                    let mut seen = crate::fixhash::HashSet::default();
                    let snap: Vec<(usize, f64, f64)> = d.changes_since(base).filter(|&(j, _, _)| seen.insert(j)).map(|(j, _, _)| (j, d.lo[j], d.up[j])).collect();
                    self.under_snap = Some(snap);
                }
                // 試作 `ENOMOTO_MIP_LCGPRIMAL` の `c`: 仮定を全部置いて伝播が着いたら、自由な決定の前で止める (仮定の下の境界を残す)
                if next.is_none() && self.assume_only {
                    if self.under_snap.is_none() || snap_c != out.conflicts {
                        let mut seen = crate::fixhash::HashSet::default();
                        let snap: Vec<(usize, f64, f64)> = d.changes_since(base).filter(|&(j, _, _)| seen.insert(j)).map(|(j, _, _)| (j, d.lo[j], d.up[j])).collect();
                        self.under_snap = Some(snap);
                    }
                    break 'main;
                }
                if let Some((j, up, v)) = next {
                    // `ENOMOTO_MIP_LCGTBL` (既定): 決定の前にも詰める (伝播の中で積んで記録に残らない行も除く)
            if lcgtbl && table.len() > tbl_next {
                compact_table(&mut d, base, &mut table, &mut decs);
                tbl_next = (2 * (d.stack_len() - base).max(1)).min(TAG_ROOM / 2);
            }
            decs.push((d.stack_len(), table.len()));
                    out.decisions += 1;
                    d.set_external(false);
                    if up {
                        d.tighten_upper(p, j, v);
                    } else {
                        d.tighten_lower(p, j, v);
                    }
                    continue;
                }
            }
            // 試作 `PRELCG` の `E`: 深さ k の試行。矛盾なく k 個の決定を置けたら根まで戻す (再スタートと同じ戻し方)
            let depth_cap = DEPTH_CAP.with(|c| c.get());
            if depth_cap > 0 && assum.is_empty() && decs.len() >= depth_cap {
                DEPTH_TRIALS.with(|c| c.set(c.get() + 1));
                for (j, _, _) in d.changes_since(base) {
                    if p.is_int[j] && d.lo[j] == d.up[j] {
                        phase[j] = d.lo[j];
                    }
                }
                let tlen = if lcgtbl { 0 } else { decs.first().map_or(table.len(), |&(_, t)| t) };
                heap_reinsert(&mut heap, p, &d, base, &act);
                ai0 = 0;
                d.backtrack_to(p, base);
                decs.clear();
                table.truncate(tlen);
                prop_pos = base;
                continue;
            }
            // 試作 `PRELCG` の `M` ([`Host::node_lp`]): 途中の段で LP を伝播子として使う。証明の行があれば、葉の LP の証明と同じ道で解析する
            if !decs.is_empty() {
                super::lcglparm::set_depth(decs.len());
                if let Leaf::Infeasible(Some(pr)) = host.node_lp(&d, out.conflicts) {
                    out.node_lp_proofs += 1;
                    pend_node = true;
                    pend_proof = Some(if lin_on { lin.learn(p, &d, pr.0, pr.1) } else { pr });
                    continue;
                }
            }
            // 決定: 活動度の最も高い自由な整数列 (同じなら番号の小さい方)
            // (山の先頭から固定された列を外し、最初の自由な列。走査と同じ列になる)
            // 試作 `LCGFJ`: 0-1 でない自由な整数列は脇に置いて 0-1 列を先に選ぶ (脇に置いた列は山に戻す)
            let mut held: Vec<usize> = Vec::new();
            let mut best: Option<usize> = loop {
                match heap.top() {
                    None => break None,
                    Some(j) if d.lo[j] < d.up[j] => {
                        if !bin.is_empty() && !bin[j] {
                            held.push(j);
                            heap.pop(&act);
                            continue;
                        }
                        break Some(j);
                    }
                    Some(_) => heap.pop(&act),
                }
            };
            if !bin.is_empty() {
                for &j in &held {
                    heap.insert(j, &act);
                }
                if fj_mark.is_some_and(|m| decs.len() < m) {
                    fj_mark = None;
                }
                if best.is_none() && !held.is_empty() {
                    // 0-1 列を矛盾なく全部決め切った (0-1 でない整数列が残る)
                    if fj_mark.is_none() {
                        fj_mark = Some(decs.len());
                        out.fj[0] += 1;
                        if self.fj01 >= 2 && assum.is_empty() {
                            let now = std::time::Instant::now();
                            let credit = self.fj_credit + now.duration_since(fj_seg).as_secs_f64();
                            let cap = prm.deadline.map_or(credit, |dl| credit.min(dl.saturating_duration_since(now).as_secs_f64()));
                            let got = if cap > 0.0 {
                                out.fj[1] += 1;
                                let x = host.search01(&d, cap);
                                out.fj[3] += now.elapsed().as_micros() as u64;
                                self.fj_credit = 0.0;
                                fj_seg = std::time::Instant::now();
                                x
                            } else {
                                None
                            };
                            if let Some(x) = got {
                                // 解: 暫定解にするかは呼び出し側。打ち切りが締まれば、次の周の目的の伝播で矛盾する
                                out.fj[2] += 1;
                                out.solutions += 1;
                                self.primal_frac = 1.0;
                                host.on_solution(&x);
                                for (k, &v) in x.iter().enumerate() {
                                    if p.is_int[k] {
                                        phase[k] = v;
                                    }
                                }
                                continue;
                            }
                        }
                    }
                    best = loop {
                        match heap.top() {
                            None => break None,
                            Some(j) if d.lo[j] < d.up[j] => break Some(j),
                            Some(_) => heap.pop(&act),
                        }
                    };
                }
            }
            // 数え: 減衰を変えた影の活動度で選ぶ列が変わるか (走査するので 16 回に 1 回)
            if let (Some(sh), Some(b), true) = (self.dcb_act.as_mut(), best, bin.is_empty()) {
                sh.1 += 1;
                if sh.1 % 16 == 0 {
                    let mut df = [false; 2];
                    for (x, (_, sa)) in df.iter_mut().zip(sh.0.iter_mut()) {
                        sa.resize(p.n, 0.0);
                        // 既定で選んだ列より高い (同じなら番号の小さい) 自由な整数列があるか
                        *x = (0..p.n).any(|j| p.is_int[j] && d.lo[j] < d.up[j] && (sa[j] > sa[b] || (sa[j] == sa[b] && j < b)));
                    }
                    super::dyncount_branch::rec_main(super::dyncount_branch::K::Vsids, df[0], df[1]);
                }
            }
            // `E`: 試行の最初の決定は、まだ最初に試していない列から (活動度の順。脇に置いた列は山に戻す)
            if depth_cap > 0 && assum.is_empty() && decs.is_empty() && best.is_some() {
                let mut held2: Vec<usize> = Vec::new();
                TRIED_FIRST.with(|t| {
                    let mut t = t.borrow_mut();
                    if t.len() != p.n {
                        *t = vec![false; p.n];
                    }
                    best = loop {
                        match heap.top() {
                            None => break None,
                            Some(j) if d.lo[j] < d.up[j] && !t[j] && (bin.is_empty() || bin[j]) => break Some(j),
                            Some(j) => {
                                heap.pop(&act);
                                if d.lo[j] < d.up[j] {
                                    held2.push(j);
                                }
                            }
                        }
                    };
                    if best.is_none() {
                        // 一巡した: 始めから
                        t.iter_mut().for_each(|x| *x = false);
                        best = held2.iter().copied().find(|&j| bin.is_empty() || bin[j]).or(held2.first().copied());
                    }
                    if let Some(j) = best {
                        t[j] = true;
                    }
                });
                for &j in &held2 {
                    heap.insert(j, &act);
                }
            }
            let Some(j) = best else {
                // 葉: 整数列が全部決まった
                let mut bounded_leaf = false;
                let x: Option<Vec<f64>> = if has_cont {
                    if let Some(l) = leafrow.as_mut() {
                        l.on_leaf(&mut d);
                    }
                    match host.leaf(&d) {
                        Leaf::Feasible(x) => Some(x),
                        Leaf::Infeasible(Some(pr)) => {
                            // 証明の行から解析する (次の周の始めで)
                            out.proof_leaves += 1;
                            pend_node = false;
                            if let Some(w) = raw.as_mut() {
                                w.add(p, &d, &pr.0, u);
                            }
                            let prc = leafrow.as_ref().map(|_| pr.clone());
                            let k0 = lin.st[1] + lin.st[8];
                            lin.leaf_mode = true;
                            pend_proof = Some(if lin_on { lin.learn(p, &d, pr.0, pr.1) } else { pr });
                            lin.leaf_mode = false;
                            if let (Some(l), Some((c, r))) = (leafrow.as_mut(), prc) {
                                l.add(p, &d, c, r, lin.st[1] + lin.st[8] > k0);
                            }
                            continue;
                        }
                        Leaf::Infeasible(None) => {
                            // 良い解がないと示せたが証明の行がない: 決定の否定を学ぶ (根から始めたなら大域的)
                            bounded_leaf = true;
                            None
                        }
                        Leaf::Pending(t) if leafq => {
                            // `q`: 答え待ち。決定の否定を仮の節として足して先へ進む (答えが出れば本物になる。出なければ [`Engine::resolve`] で
                            // 以後は外に出さず閉じない)
                            issued = issued.max(t);
                            bounded_leaf = true;
                            None
                        }
                        Leaf::Unknown if host.leaf_cut() => {
                            under = Under::Budget;
                            out.end = End::Timeout;
                            break 'main;
                        }
                        Leaf::Unknown | Leaf::Pending(_) => {
                            // 確かめられない葉: この枝は諦め、以後は閉じない
                            out.unknown_leaves += 1;
                            // 試作 `LCGNODE` の cube の形: 節を足さずに cube を返して止める
                            if self.cube_rule != 0 && !assum.is_empty() {
                                let lev_end = |i: usize| if i + 1 < decs.len() { decs[i + 1].0 } else { d.stack_len() };
                                let free: Vec<usize> = (0..decs.len())
                                    .filter(|&i| {
                                        let (j, up, v, _) = d.trail_entry(decs[i].0);
                                        !aset.contains(&(j, up, v.to_bits()))
                                    })
                                    .collect();
                                let cut = if self.cube_rule == 1 {
                                    free.iter().rposition(|&i| lev_end(i) - decs[i].0 > 1).map_or(0, |k| k + 1)
                                } else {
                                    let n_cont = (0..p.n).filter(|&j| !p.is_int[j] && d.lo[j] < d.up[j]).count();
                                    let mut seen = crate::fixhash::HashSet::default();
                                    let all: usize = d.changes_since(base).filter(|&(j, _, _)| p.is_int[j] && seen.insert(j)).count();
                                    let mut seen2 = crate::fixhash::HashSet::default();
                                    let mut cut = free.len();
                                    let mut pos = base;
                                    for (k, &i) in free.iter().enumerate() {
                                        let e = lev_end(i);
                                        let touched = d.changes_since(pos).take(e - pos).filter(|&(j, _, _)| p.is_int[j] && seen2.insert(j)).count();
                                        let _ = touched;
                                        pos = e;
                                        if all - seen2.len() <= n_cont {
                                            cut = k + 1;
                                            break;
                                        }
                                    }
                                    cut
                                };
                                if cut > 0 {
                                    let cube: Vec<Lit> = free[..cut]
                                        .iter()
                                        .map(|&i| {
                                            let (j, up, v, _) = d.trail_entry(decs[i].0);
                                            (j, up, v)
                                        })
                                        .collect();
                                    under = Under::Cube(cube);
                                } else {
                                    under = Under::Budget;
                                }
                                break 'main;
                            }
                            None
                        }
                    }
                } else {
                    let x: Vec<f64> = d.lo.clone();
                    if p.is_feasible(&x, 1e-6) {
                        Some(x)
                    } else {
                        out.unknown_leaves += 1;
                        None
                    }
                };
                let leaf_sol = x.is_some();
                if let (Some(l), Some(x)) = (leafrow.as_mut(), x.as_ref()) {
                    if p.objective(x) - p.offset < u {
                        l.on_sol(&mut d);
                    }
                }
                if let (Some(l), Some(x)) = (packlcg.as_mut(), x.as_ref()) {
                    if p.objective(x) - p.offset < u {
                        l.on_sol(&mut d, x);
                    }
                }
                if let Some(x) = x {
                    out.solutions += 1;
                    self.primal_frac = 1.0;
                    host.on_solution(&x);
                    for (k, &v) in x.iter().enumerate() {
                        if p.is_int[k] {
                            phase[k] = v;
                        }
                    }
                    // 打ち切りが締まったので、目的の伝播で矛盾する (次の周で解析する)
                    if !assum.is_empty() {
                        under = Under::Sat(x);
                        break 'main;
                    }
                    if host.limit().min(cutoff) < u {
                        continue;
                    }
                    // `ENOMOTO_MIP_TAINTSOL` ([`taint_sol`]、既定は入): 連続列がなく点が全部決まった葉で、目的値が上限 `u` 以上なら良い解がない葉
                    if taint_sol() && !has_cont && u.is_finite() && prm.obj.iter().map(|&(j, c)| c * x[j]).sum::<f64>() >= u {
                        bounded_leaf = true;
                    }
                    // 診断 `ENOMOTO_MIP_TAINTDIAG`: 打ち切りを締めない解の葉 (目的値・締める前後の上限)
                    if env_str!("ENOMOTO_MIP_TAINTDIAG").is_some() {
                        eprintln!("MIP: TAINTDIAG solution leaf without tightening: obj {:.10e} u {:.10e} limit {:.10e} cutoff {:.10e} root {} assum {} has_cont {}", p.objective(&x), u, host.limit(), cutoff, self.root, assum.len(), has_cont);
                    }
                }
                // 受け取る側が断った解の葉は、確かめられない葉と同じ: この先は閉じない ([`leaf_open`])。
                // 最適でない点が打ち切り値に届かない葉は、葉を解く側が [`Leaf::Unknown`] で返す
                if leaf_sol && !bounded_leaf && host.dropped() && leaf_open() {
                    out.unknown_leaves += 1;
                    if env_str!("ENOMOTO_DEBUG_FEASABS").is_some() {
                        eprintln!("FEASABS: LCG leaf left open: the solution was not accepted");
                    }
                }
                // 打ち切りが締まらない・確かめられない葉: 最後の決定を外して反対へ (ノードの中だけの節として決定の否定を学ぶ)
                if decs.is_empty() {
                    // 決定なしの葉に良い解がないと示せた: ノードの範囲と打ち切りだけで閉じる
                    out.end = if bounded_leaf && out.unknown_leaves == 0 { End::Closed } else { End::Timeout };
                    break 'main;
                }
                let c: Vec<Lit> = decs.iter().map(|&(k, _)| d.trail_entry(k)).map(|(j, up, v, _)| (j, up, v)).collect();
                // 試作 `LCGSYM` の約束を伝播していれば、葉の値は約束の締めにも頼りうるので、決定の否定は印付きにする。
                // 葉の形 (`f`) なら、約束・印付きの節で決まった変更も文字として足した節 (大域的に正しい、印なし) も作る (後戻りの前に集める)。
                // 最後の決定を反対へ進める理由は、決定だけの否定 (約束に頼る、印付き) のまま
                let sym_lex = sym.as_deref().is_some_and(|s| s.lex);
                let full: Option<Vec<Lit>> = sym.as_deref().filter(|s| s.lex && (s.leaf || s.dual)).map(|_| {
                    let mut c2: Vec<Lit> = (base..d.stack_len())
                        .map(|k| d.trail_entry(k))
                        .filter(|&(_, _, _, r)| super::domain::cut_reason_id(r).and_then(|i| i.checked_sub(TAG_OFF)).and_then(|i| table.get(i)).is_some_and(|rw| is_sym_row(rw.1)))
                        .map(|(j, up, v, _)| (j, up, v))
                        .collect();
                    c2.extend(c.iter().copied());
                    c2
                });
                let (k_last, tlen) = *decs.last().unwrap();
                heap_reinsert(&mut heap, p, &d, k_last, &act);
                ai0 = 0;
                d.backtrack_to(p, k_last);
                decs.pop();
                table.truncate(tlen);
                // `ENOMOTO_MIP_LCGTBL` (既定): 衝突の後と同じく詰める
                if lcgtbl && table.len() > tbl_next {
                    compact_table(&mut d, base, &mut table, &mut decs);
                    tbl_next = (2 * (d.stack_len() - base).max(1)).min(TAG_ROOM / 2);
                }
                prop_pos = prop_pos.min(k_last);
                // 診断 `ENOMOTO_MIP_LCGDUP`: 溜めに足す前に照らす (外に出す節だけ)
                if bounded_leaf && self.root && !tainted {
                    if let (Some(dd), Some(pc)) = (self.dup.as_mut(), if !sym_lex { Some(&c) } else { full.as_ref() }) {
                        dd.note(p, &pool, pc, true);
                    }
                }
                // 決定の否定を溜めに入れるのは、衝突の節・木に渡す節と同じ長さの上限 (`prm.max_len`) まで ([`leaf_len_cap`])。
                // 越える節は今の枝の理由 (`table`) にだけ使う
                let keep = |c: &[Lit]| c.len() <= prm.max_len || !leaf_len_cap();
                // 葉の仕事 (葉の点の組み立て = 列の数、決定の否定の組み立て = 長さ) を、LCG の 1 回の用意と同じ種類で手間に数える。
                // 溜めに入れていたころは足した文字が手間 (`add`) に数えられていたが、入れない葉は手間に数えられず、根の LP と並べて回す LCG が
                // 予算の中で葉を回り続けて止まらなかった (app1-2 1T の根の LP 1.5 秒 → 132 秒、analysis/notsolved4t_20261212 の 6 節)
                if leaf_len_cap() {
                    crate::ticks::lcg_count(5, (p.n + c.len()) as u64);
                }
                if sym_lex {
                    if keep(&c) {
                        spool.add(&c, false);
                    }
                    out.sym[2] += 1;
                } else if keep(&c) {
                    pool.add(&c, false);
                }
                if let Some(f) = full.as_deref().filter(|f| keep(f)) {
                    pool.add(f, false);
                }
                // 木に渡す節: 約束がなければ決定の否定、葉の形なら文字を足した節。さかのぼる形 (印) では渡さない
                let pass: Option<&Vec<Lit>> = if !sym_lex { Some(&c) } else { full.as_ref() };
                if bounded_leaf && self.root {
                    if let (Some(h), Some(pc)) = (self.hist.as_mut(), pass.filter(|_| !tainted)) {
                        h.push(pc.clone());
                    }
                    // 根から始めた探索役で、良い解がないと示せた葉: 決定の否定は大域的に正しい
                    if let Some(pc) = pass.filter(|pc| !tainted && pc.len() <= prm.max_len) {
                        out.learned.push(pc.clone());
                        // 決定の否定: 文字ごとに別の決定の段
                        out.learned_lbd.push(pc.len().max(1) as u32);
                    }
                } else {
                    if !tainted {
                        taint_from = if !self.root { 5 } else if leaf_sol { 4 } else { 3 };
                    }
                    tainted = true;
                    out.local_leaf += 1;
                }
                let leaf_marked = sym_lex;
                let (j2, up2, v2) = *c.last().unwrap();
                table.push(own(if leaf_marked { encode_sym(&c) } else { encode(&c) }));
                d.set_cut_tag(TAG_OFF + table.len() - 1);
                let int = p.is_int[j2];
                if up2 {
                    d.tighten_lower(p, j2, if int { v2.floor() + 1.0 } else { v2 });
                } else {
                    d.tighten_upper(p, j2, if int { v2.ceil() - 1.0 } else { v2 });
                }
                d.set_external(false);
                continue;
            };
            let (lo, up) = (d.lo[j], d.up[j]);
            let v = phase.get(j).copied().unwrap_or(lo).round().clamp(lo, up);
            // 試作 `LCGSYM`: 初めて決める列を π の末尾に足す
            if let Some(s) = sym.as_deref_mut() {
                s.push_pi(j);
            }
            // `ENOMOTO_MIP_LCGTBL` (既定): 決定の前にも詰める (伝播の中で積んで記録に残らない行も除く)
            if lcgtbl && table.len() > tbl_next {
                compact_table(&mut d, base, &mut table, &mut decs);
                tbl_next = (2 * (d.stack_len() - base).max(1)).min(TAG_ROOM / 2);
            }
            decs.push((d.stack_len(), table.len()));
            out.decisions += 1;
            d.set_external(false);
            if v < up {
                d.tighten_upper(p, j, v);
            } else {
                d.tighten_lower(p, j, v);
            }
        }
        {
            use super::dyncount_pre as dc;
            // 壁時計の期限 (`prm.deadline` は手間の予算の 10 倍の安全網か求解の期限) に掛かったか
            dc::wall(dc::K::LCG_WALL, t_run, prm.deadline.or(wall_net.get()), wall_hit);
        }
        if out.end == End::Closed {
            under = Under::Unsat { core: Vec::new(), cutoff: obj_dep.then_some(host.limit().min(cutoff)) };
        }
        self.obj_dep = obj_dep;
        if prog {
            prog_line(p, &d, base, &out, &mut prog_i, crate::ticks::total() - prog_t0, match out.end {
                End::Closed => "closed",
                _ => "end",
            });
        }
        // 状態を戻す (衝突・確かめられない葉の数は通算、返す数はこの呼び出しの分)
        self.conflicts = out.conflicts;
        self.unknown_leaves = out.unknown_leaves;
        out.conflicts -= c0;
        self.closed = out.end == End::Closed;
        self.d = Some(d);
        pool.simp_search += crate::ticks::total() - simp_s0;
        self.pool = pool;
        self.spool = spool;
        out.sym[13] = ipool.img_stats[1] - img_used0;
        out.sym[14] = t_run.elapsed().as_micros() as u64;
        self.fj_credit += fj_seg.elapsed().as_secs_f64();
        self.ipool = ipool;
        out.sym[4] = sym.as_ref().map_or(0, |s| s.pi.len() as u64);
        self.sym = sym;
        self.table = table;
        self.decs = decs;
        self.act = act;
        self.heap = heap;
        self.inc = inc;
        self.phase = phase;
        self.prop_pos = prop_pos;
        self.rows_all = rows_all;
        self.lin = lin;
        if let Some(l) = leafrow.as_mut() {
            l.set_others(crate::ticks::lcg_raw_always(&RAW_KINDS).wrapping_sub(lr_w0), self.pool.stats[0][1] + self.pool.stats[0][2] + self.lin.st[4] + self.lin.st[5]);
            l.end_run();
        }
        self.leafrow = leafrow;
        if let Some(l) = packlcg.as_mut() {
            l.end_run(crate::ticks::lcg_raw_always(&RAW_KINDS).wrapping_sub(lr_w0), self.pool.stats[0][1] + self.pool.stats[0][2] + self.lin.st[4] + self.lin.st[5]);
        }
        self.packlcg = packlcg;
        if let Some(w) = raw.as_mut() {
            w.end_run();
        }
        self.raw = raw;
        self.tainted = tainted;
        self.taint_from = taint_from;
        self.issued = issued;
        // 試作 `ENOMOTO_MIP_TAINTREOPEN`: 外に出す節 (tainted になる前のものだけ) を覚える
        if taint_reopen() && self.root && !leafq {
            for c in out.learned.iter().chain(out.learned_img.iter()) {
                if self.valid_seen.insert(super::conflict_pool::clause_key(c)) {
                    self.valid.push_back(c.clone());
                    self.valid_new += 1;
                }
            }
            while self.valid.len() > pool_cap() {
                self.valid.pop_front();
            }
        }
        // `q`: 答えの揃っていない仮の節があれば、この呼び出しで学んだ節は番号を付けて待たせる
        if leafq && issued > self.confirmed {
            out.learned_lbd.clear();
            for c in out.learned.drain(..).chain(out.learned_img.drain(..)) {
                self.held.push((issued, c));
            }
        }
        if out.conflicts > c0 {
            // 区切りの終わりで、次の再スタートまでの衝突の半分を過ぎていた (半分の単位なら再スタートしていた)
            super::dyncount_branch::rec_main(super::dyncount_branch::K::Luby, 2 * (next_restart - out.conflicts.min(next_restart)) <= self.restart_unit * luby(restart_i), false);
        }
        self.restart_i = restart_i;
        self.next_restart = next_restart;
        (out, under)
    }
}

/// ノードの定義域 `dom` (伝播済み) の写しの上で探す (1 回だけ回す [`Engine`])
pub fn search(p: &MipProblem, dom: &Domain, logic: Option<&mut LogicView>, prm: Params, host: &mut dyn Host) -> Out {
    let mut e = Engine::new(p, dom, prm.phase.clone(), false);
    e.run(p, logic, &prm, host)
}


/// 解析の始点の種類 ([`search`] の中)
enum Start {
    /// 定義域の矛盾 (`Domain::conflict`)
    Src,
    /// 目的の行 `c x <= u` が破れた
    Obj(f64),
    /// 学んだ節の全部の文字が成り立った
    Lits(Vec<Lit>),
    /// 試作 `LCGSYM`: 約束 (印付きの節か π の辞書式) の矛盾。全部の文字が成り立つ節
    SymLits(Vec<Lit>),
    /// 葉の LP の証明の行 `a x <= b` (Farkas か双対証明、[`Leaf::Infeasible`]) が破れた
    Proof(Vec<(usize, f64)>, f64),
}

/// 文字が今の定義域で成り立つか (衝突のプールの `holds` と同じ比べ)
fn lit_holds(p: &MipProblem, d: &Domain, &(j, upper, v): &Lit) -> bool {
    let tol = if p.is_int[j] { 1e-9 * (1.0 + v.abs()) } else { 0.0 };
    if upper {
        d.up[j] <= v + tol
    } else {
        d.lo[j] >= v - tol
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 試し用の呼び出し側: 打ち切り値は最良の解の値 − `step` (目的が整数の刻みのとき)、葉は確かめない
    struct TestHost<'a> {
        p: &'a MipProblem,
        best: f64,
        step: f64,
        sols: usize,
    }

    impl Host for TestHost<'_> {
        fn limit(&self) -> f64 {
            self.best - self.step
        }
        fn on_solution(&mut self, x: &[f64]) {
            self.sols += 1;
            self.best = self.best.min(self.p.objective(x));
        }
        fn leaf(&mut self, _d: &Domain) -> Leaf {
            Leaf::Unknown
        }
    }

    /// 試作 `LCGFJ` の試し用: 残りを探すと、0-1 でない整数列を下限から順に上げて最初に実行可能な点を返す (列 `y` は 1 本だけ)
    struct FjHost<'a> {
        t: TestHost<'a>,
        y: usize,
        calls: usize,
    }

    impl Host for FjHost<'_> {
        fn limit(&self) -> f64 {
            self.t.limit()
        }
        fn on_solution(&mut self, x: &[f64]) {
            self.t.on_solution(x);
        }
        fn leaf(&mut self, d: &Domain) -> Leaf {
            self.t.leaf(d)
        }
        fn search01(&mut self, d: &Domain, _cap: f64) -> Option<Vec<f64>> {
            self.calls += 1;
            let mut x = d.lo.clone();
            let mut v = d.lo[self.y];
            while v <= d.up[self.y] {
                x[self.y] = v;
                if self.t.p.is_feasible(&x, 1e-9) {
                    return Some(x);
                }
                v += 1.0;
            }
            None
        }
    }

    /// 試作 `LCGFJ`: 0-1 列 a, b, c と一般の整数 y ∈ [0, 5]。min -5a - 4b - 3c - y st 2a + 3b + c + y <= 6。最適は a = b = c = 1, y = 0 (-12)。
    /// 0-1 列を先に決める形 (1)・決め切った点で探す形 (2) とも、最適を見つけて閉じる (探して見つからない点でも節を学ばずに進む)
    #[test]
    fn lcgfj_closes_with_optimum() {
        let n = 4;
        let p = MipProblem::from_rows(vec![0.0; n], vec![1.0, 1.0, 1.0, 5.0], vec![-5.0, -4.0, -3.0, -1.0], 0.0, 1.0, vec![true; n], vec![vec![(0, 2.0), (1, 3.0), (2, 1.0), (3, 1.0)]], vec![f64::NEG_INFINITY], vec![6.0]);
        let mut dom = Domain::new(&p);
        assert!(dom.propagate(&p));
        let obj: Vec<(usize, f64)> = vec![(0, -5.0), (1, -4.0), (2, -3.0), (3, -1.0)];
        for mode in [1u8, 2] {
            let prm = Params { budget_ticks: 1e12, deadline: None, max_len: 100, obj: &obj, phase: vec![0.0; n], stop: None, max_restarts: u64::MAX };
            let mut h = FjHost { t: TestHost { p: &p, best: f64::INFINITY, step: 1.0, sols: 0 }, y: 3, calls: 0 };
            let mut e = Engine::new(&p, &dom, vec![0.0; n], true);
            e.set_fj01(mode);
            let out = e.run(&p, None, &prm, &mut h);
            assert_eq!(out.end, End::Closed, "mode {mode}");
            assert_eq!(h.t.best, -12.0, "mode {mode}");
            assert!(out.fj[0] > 0, "mode {mode}: 0-1 complete points {:?}", out.fj);
            if mode == 2 {
                assert!(h.calls > 0 && out.fj[1] as usize == h.calls);
            } else {
                assert_eq!(h.calls, 0);
            }
        }
    }

    /// 解を渡しても受け取られない葉: 探索役はその葉を閉じたとみなさない ([`leaf_open`])
    #[test]
    fn dropped_leaf_solutions_do_not_close() {
        struct Drop;
        impl Host for Drop {
            fn limit(&self) -> f64 {
                -1.0
            }
            fn on_solution(&mut self, _x: &[f64]) {}
            fn dropped(&self) -> bool {
                true
            }
            fn leaf(&mut self, d: &Domain) -> Leaf {
                Leaf::Feasible(d.lo.clone())
            }
        }
        // min -x - y、x は 0-1、y ∈ [0, 10] は連続、x + y <= 5
        let p = MipProblem::from_rows(vec![0.0; 2], vec![1.0, 10.0], vec![-1.0, -1.0], 0.0, 1.0, vec![true, false], vec![vec![(0, 1.0), (1, 1.0)]], vec![f64::NEG_INFINITY], vec![5.0]);
        let mut dom = Domain::new(&p);
        assert!(dom.propagate(&p));
        let obj: Vec<(usize, f64)> = vec![(0, -1.0), (1, -1.0)];
        let prm = Params { budget_ticks: 1e6, deadline: None, max_len: 100, obj: &obj, phase: vec![0.0; 2], stop: None, max_restarts: u64::MAX };
        let mut e = Engine::new(&p, &dom, vec![0.0; 2], true);
        let out = e.run(&p, None, &prm, &mut Drop);
        assert_eq!(out.end, End::Timeout);
        assert!(out.solutions > 0 && out.unknown_leaves > 0);
        assert!(out.learned.is_empty());
    }

    /// 葉の LP が手間の上限で止まった回 ([`Host::leaf_cut`]) は予算切れで終わり、その葉は確かめられない葉に数えない。次の回が同じ葉から続け、
    /// 解けるようになれば閉じる
    #[test]
    fn cut_leaves_end_the_round_and_are_retried() {
        struct Cut {
            left: u32,
            cut: bool,
            best: f64,
            seen: Vec<f64>,
        }
        impl Host for Cut {
            fn limit(&self) -> f64 {
                self.best
            }
            fn on_solution(&mut self, x: &[f64]) {
                self.best = self.best.min(-x[0] - x[1]);
            }
            fn leaf(&mut self, d: &Domain) -> Leaf {
                if self.left > 0 {
                    self.left -= 1;
                    self.cut = true;
                    self.seen.push(d.lo[0]);
                    return Leaf::Unknown;
                }
                let y = 5.0 - d.lo[0];
                if -d.lo[0] - y < self.best - 1e-9 {
                    Leaf::Feasible(vec![d.lo[0], y])
                } else {
                    Leaf::Infeasible(None)
                }
            }
            fn leaf_cut(&mut self) -> bool {
                std::mem::take(&mut self.cut)
            }
        }
        // min -x - y、x は 0-1、y ∈ [0, 10] は連続、x + y <= 5 (最適 -5)
        let p = MipProblem::from_rows(vec![0.0; 2], vec![1.0, 10.0], vec![-1.0, -1.0], 0.0, 1.0, vec![true, false], vec![vec![(0, 1.0), (1, 1.0)]], vec![f64::NEG_INFINITY], vec![5.0]);
        let mut dom = Domain::new(&p);
        assert!(dom.propagate(&p));
        let obj: Vec<(usize, f64)> = vec![(0, -1.0), (1, -1.0)];
        let prm = Params { budget_ticks: 1e9, deadline: None, max_len: 100, obj: &obj, phase: vec![0.0; 2], stop: None, max_restarts: u64::MAX };
        let mut e = Engine::new(&p, &dom, vec![0.0; 2], true);
        let mut h = Cut { left: 3, cut: false, best: f64::INFINITY, seen: Vec::new() };
        for _ in 0..3 {
            let out = e.run(&p, None, &prm, &mut h);
            assert_eq!(out.end, End::Timeout);
            assert_eq!(out.unknown_leaves, 0);
            assert!(out.learned.is_empty());
        }
        assert!(h.seen.iter().all(|&v| v == h.seen[0]));
        let out = e.run(&p, None, &prm, &mut h);
        assert_eq!(out.end, End::Closed);
        assert_eq!(out.unknown_leaves, 0);
        assert!((h.best + 5.0).abs() < 1e-9);
    }

    #[test]
    fn luby_sequence() {
        let v: Vec<u64> = (1..=15).map(luby).collect();
        assert_eq!(v, vec![1, 1, 2, 1, 1, 2, 4, 1, 1, 2, 1, 1, 2, 4, 8]);
    }

    /// 鳩の巣 (3 羽・2 巣): 実行不能をノードを閉じる形で示す。目的なし
    #[test]
    fn pigeonhole_is_closed() {
        // x_{ij}: 鳩 i (0..3) が巣 j (0..2) に。列 2i + j
        let n = 6;
        let mut rows = Vec::new();
        let (mut lo, mut up) = (Vec::new(), Vec::new());
        for i in 0..3 {
            rows.push(vec![(2 * i, 1.0), (2 * i + 1, 1.0)]);
            lo.push(1.0);
            up.push(f64::INFINITY);
        }
        for j in 0..2 {
            rows.push((0..3).map(|i| (2 * i + j, 1.0)).collect());
            lo.push(f64::NEG_INFINITY);
            up.push(1.0);
        }
        let p = MipProblem::from_rows(vec![0.0; n], vec![1.0; n], vec![0.0; n], 0.0, 1.0, vec![true; n], rows, lo, up);
        let mut dom = Domain::new(&p);
        assert!(dom.propagate(&p));
        let prm = Params { budget_ticks: 1e12, deadline: None, max_len: 100, obj: &[], phase: vec![0.0; n], stop: None, max_restarts: u64::MAX };
        let mut h = TestHost { p: &p, best: f64::INFINITY, step: 0.0, sols: 0 };
        let out = search(&p, &dom, None, prm, &mut h);
        assert_eq!(out.end, End::Closed);
        assert_eq!(h.sols, 0);
    }

    /// 鳩 `h` 羽・巣 `k` 個の問題 (列 k·i + j)、目的は `cost`、生成元は隣どうしの鳩の入れ替えと隣どうしの巣の入れ替え
    fn php(h: usize, k: usize, cost: Vec<f64>) -> (MipProblem, Vec<Vec<usize>>) {
        let n = h * k;
        let mut rows = Vec::new();
        let (mut lo, mut up) = (Vec::new(), Vec::new());
        for i in 0..h {
            rows.push((0..k).map(|j| (k * i + j, 1.0)).collect());
            lo.push(1.0);
            up.push(f64::INFINITY);
        }
        for j in 0..k {
            rows.push((0..h).map(|i| (k * i + j, 1.0)).collect());
            lo.push(f64::NEG_INFINITY);
            up.push(1.0);
        }
        let p = MipProblem::from_rows(vec![0.0; n], vec![1.0; n], cost, 0.0, 1.0, vec![true; n], rows, lo, up);
        let mut gens = Vec::new();
        for a in 0..h - 1 {
            gens.push((0..n).map(|c| if c / k == a { c + k } else if c / k == a + 1 { c - k } else { c }).collect());
        }
        for b in 0..k - 1 {
            gens.push((0..n).map(|c| if c % k == b { c + 1 } else if c % k == b + 1 { c - 1 } else { c }).collect());
        }
        (p, gens)
    }

    /// 試作 `LCGSYM`: 鳩の巣 (5 羽・4 巣) を約束と写しで閉じる。印のない節だけを木に渡す (渡した節は鳩の巣の解を切らない: 解がないので
    /// ここでは確かめられないが、約束の矛盾・印付きの節が数えられていることを見る)
    #[test]
    fn lcgsym_pigeonhole_closed() {
        for (lex, images, leaf, dual) in [(true, false, false, false), (false, true, false, false), (true, true, false, false), (true, false, true, false), (true, true, true, false), (true, false, false, true), (true, true, false, true)] {
            let (p, gens) = php(5, 4, vec![0.0; 20]);
            let mut dom = Domain::new(&p);
            assert!(dom.propagate(&p));
            let prm = Params { budget_ticks: 1e12, deadline: None, max_len: 100, obj: &[], phase: vec![0.0; 20], stop: None, max_restarts: u64::MAX };
            let mut h = TestHost { p: &p, best: f64::INFINITY, step: 0.0, sols: 0 };
            let mut e = Engine::new(&p, &dom, prm.phase.clone(), true);
            assert_eq!(e.set_symmetry(&p, &gens, lex, images, leaf, dual), gens.len());
            let out = e.run(&p, None, &prm, &mut h);
            assert_eq!(out.end, End::Closed);
            assert_eq!(h.sols, 0);
        }
    }

    /// 試作 `LCGSYM`: 解のある対称な問題 (4 羽・4 巣、目的は全部 1) で、約束の下でも解を見つけてから閉じる (約束が解を全部切らない)。
    /// 目的が対称でない生成元 (巣 0 だけ費用 2) は使わない
    #[test]
    fn lcgsym_feasible_keeps_solution() {
        for (lex, images, leaf, dual) in [(true, false, false, false), (false, true, false, false), (true, true, false, false), (true, false, true, false), (true, true, true, false), (true, false, false, true), (true, true, false, true)] {
            let (p, gens) = php(4, 4, vec![1.0; 16]);
            let obj: Vec<(usize, f64)> = (0..16).map(|j| (j, 1.0)).collect();
            let mut dom = Domain::new(&p);
            assert!(dom.propagate(&p));
            let prm = Params { budget_ticks: 1e12, deadline: Some(std::time::Instant::now() + std::time::Duration::from_secs(5)), max_len: 100, obj: &obj, phase: vec![1.0; 16], stop: None, max_restarts: u64::MAX };
            let mut h = TestHost { p: &p, best: f64::INFINITY, step: 0.5, sols: 0 };
            let mut e = Engine::new(&p, &dom, prm.phase.clone(), true);
            assert_eq!(e.set_symmetry(&p, &gens, lex, images, leaf, dual), gens.len());
            let out = e.run(&p, None, &prm, &mut h);
            assert_eq!(out.end, End::Closed);
            assert_eq!(h.best, 4.0);
        }
        let cost: Vec<f64> = (0..16).map(|c| if c % 4 == 0 { 2.0 } else { 1.0 }).collect();
        let (p, gens) = php(4, 4, cost);
        let dom = Domain::new(&p);
        let mut e = Engine::new(&p, &dom, vec![0.0; 16], true);
        // 鳩の入れ替え 3 本は目的を変えない。巣 0 と 1 の入れ替えは変える
        assert_eq!(e.set_symmetry(&p, &gens, true, true, false, false), 5);
    }

    /// 小さなナップサック (最大化を最小化に): 最適値を見つけ、打ち切りの下で閉じる
    #[test]
    fn knapsack_optimum_then_closed() {
        // max 5a + 4b + 3c st 2a + 3b + c <= 4 -> min -5a - 4b - 3c。最適は a = c = 1 (-8)
        let n = 3;
        let p = MipProblem::from_rows(vec![0.0; n], vec![1.0; n], vec![-5.0, -4.0, -3.0], 0.0, 1.0, vec![true; n], vec![vec![(0, 2.0), (1, 3.0), (2, 1.0)]], vec![f64::NEG_INFINITY], vec![4.0]);
        let mut dom = Domain::new(&p);
        assert!(dom.propagate(&p));
        let obj: Vec<(usize, f64)> = vec![(0, -5.0), (1, -4.0), (2, -3.0)];
        let prm = Params { budget_ticks: 1e12, deadline: None, max_len: 100, obj: &obj, phase: vec![0.0; n], stop: None, max_restarts: u64::MAX };
        let mut h = TestHost { p: &p, best: f64::INFINITY, step: 0.5, sols: 0 };
        let out = search(&p, &dom, None, prm, &mut h);
        assert_eq!(out.end, End::Closed);
        assert_eq!(h.best, -8.0);
    }

    /// 仮定つきの探索 (core の段 0): x0 + x1 + x2 <= 1 のもとで、仮定 x0 >= 1・x2 >= 1 は同時に成り立たない (core は 2 つ)。
    /// 仮定 x1 >= 1 だけなら解がある。仮定を変えて同じ探索役を続けて呼ぶ
    #[test]
    fn solve_under_core_and_sat() {
        let n = 3;
        let p = MipProblem::from_rows(vec![0.0; n], vec![1.0; n], vec![0.0; n], 0.0, 1.0, vec![true; n], vec![vec![(0, 1.0), (1, 1.0), (2, 1.0)]], vec![f64::NEG_INFINITY], vec![1.0]);
        let mut dom = Domain::new(&p);
        assert!(dom.propagate(&p));
        let prm = Params { budget_ticks: 1e12, deadline: None, max_len: 100, obj: &[], phase: vec![0.0; n], stop: None, max_restarts: u64::MAX };
        let mut h = TestHost { p: &p, best: f64::INFINITY, step: 0.0, sols: 0 };
        let mut e = Engine::new(&p, &dom, vec![0.0; n], true);
        let (u, _) = e.solve_under(&p, None, &prm, &mut h, &[(0, false, 1.0), (2, false, 1.0)]);
        match u {
            Under::Unsat { mut core, cutoff } => {
                core.sort_by_key(|l| l.0);
                assert_eq!(core, vec![(0, false, 1.0), (2, false, 1.0)]);
                assert_eq!(cutoff, None);
            }
            other => panic!("expected a core, got {other:?}"),
        }
        let (u, _) = e.solve_under(&p, None, &prm, &mut h, &[(1, false, 1.0)]);
        match u {
            Under::Sat(x) => assert_eq!(x, vec![0.0, 1.0, 0.0]),
            other => panic!("expected a solution, got {other:?}"),
        }
    }

    /// 理由の付かない伝播 (理由なしの含意の表: x0 = 1 なら x1 = 0) で仮定 x1 >= 1 が成り立たなくなったら、core に x0 を落とさない
    #[test]
    fn solve_under_core_without_reason() {
        let n = 3;
        let p = MipProblem::from_rows(vec![0.0; n], vec![1.0; n], vec![0.0; n], 0.0, 1.0, vec![true; n], vec![vec![(0, 1.0), (1, 1.0), (2, 1.0)]], vec![f64::NEG_INFINITY], vec![2.0]);
        let mut dom = Domain::new(&p);
        assert!(dom.propagate(&p));
        let prm = Params { budget_ticks: 1e12, deadline: None, max_len: 100, obj: &[], phase: vec![0.0; n], stop: None, max_restarts: u64::MAX };
        let mut h = TestHost { p: &p, best: f64::INFINITY, step: 0.0, sols: 0 };
        let mut e = Engine::new(&p, &dom, vec![0.0; n], true);
        e.add_conflict_pairs(&p, &[(0, 2)]);
        e.d.as_mut().unwrap().bimpl_reason = false;
        let (u, _) = e.solve_under(&p, None, &prm, &mut h, &[(0, false, 1.0), (1, false, 1.0)]);
        match u {
            Under::Unsat { mut core, .. } => {
                core.sort_by_key(|l| l.0);
                assert_eq!(core, vec![(0, false, 1.0), (1, false, 1.0)]);
            }
            other => panic!("expected a core, got {other:?}"),
        }
    }

    /// core は成り立たない仮定だけを含む: x0 + x1 <= 1 で、仮定 x2 >= 1 (無関係)・x0 >= 1・x1 >= 1 の core は {x0, x1}
    #[test]
    fn solve_under_core_is_minimal_here() {
        let n = 3;
        let p = MipProblem::from_rows(vec![0.0; n], vec![1.0; n], vec![0.0; n], 0.0, 1.0, vec![true; n], vec![vec![(0, 1.0), (1, 1.0)]], vec![f64::NEG_INFINITY], vec![1.0]);
        let mut dom = Domain::new(&p);
        assert!(dom.propagate(&p));
        let prm = Params { budget_ticks: 1e12, deadline: None, max_len: 100, obj: &[], phase: vec![0.0; n], stop: None, max_restarts: u64::MAX };
        let mut h = TestHost { p: &p, best: f64::INFINITY, step: 0.0, sols: 0 };
        let mut e = Engine::new(&p, &dom, vec![0.0; n], true);
        let (u, _) = e.solve_under(&p, None, &prm, &mut h, &[(2, false, 1.0), (0, false, 1.0), (1, false, 1.0)]);
        match u {
            Under::Unsat { mut core, .. } => {
                core.sort_by_key(|l| l.0);
                assert_eq!(core, vec![(0, false, 1.0), (1, false, 1.0)]);
            }
            other => panic!("expected a core, got {other:?}"),
        }
    }

    /// 打ち切り値の締め (set_cutoff) と目的の伝播: min -x0 - x1 で x0 + x1 <= 1。打ち切り値 -1.5 (解 -1 は打ち切り値より悪い) なら、
    /// 仮定なしで閉じ、頼った打ち切り値を返す
    #[test]
    fn set_cutoff_closes() {
        let n = 2;
        let p = MipProblem::from_rows(vec![0.0; n], vec![1.0; n], vec![-1.0, -1.0], 0.0, 1.0, vec![true; n], vec![vec![(0, 1.0), (1, 1.0)]], vec![f64::NEG_INFINITY], vec![1.0]);
        let mut dom = Domain::new(&p);
        assert!(dom.propagate(&p));
        let obj: Vec<(usize, f64)> = vec![(0, -1.0), (1, -1.0)];
        let prm = Params { budget_ticks: 1e12, deadline: None, max_len: 100, obj: &obj, phase: vec![0.0; n], stop: None, max_restarts: u64::MAX };
        let mut h = TestHost { p: &p, best: f64::INFINITY, step: 0.0, sols: 0 };
        let mut e = Engine::new(&p, &dom, vec![0.0; n], true);
        e.set_cutoff(-1.5);
        e.set_cutoff(10.0);
        let (u, out) = e.solve_under(&p, None, &prm, &mut h, &[(0, false, 1.0)]);
        assert_eq!(h.sols, 0);
        match u {
            Under::Unsat { core, cutoff } => {
                assert!(core.is_empty() || core == vec![(0, false, 1.0)], "{core:?}");
                assert_eq!(cutoff, Some(-1.5));
            }
            other => panic!("expected unsat, got {other:?} ({:?})", out.end),
        }
    }

    /// rebuild: 列 2 と行 x0 + x1 - x2 <= 0 を足した問題に替えても、学んだ節と打ち切り値を残して続けられる。
    /// 新しい列を含む仮定 (x2 <= 0) と x0 >= 1 は同時に成り立たない
    #[test]
    fn rebuild_with_new_column_and_row() {
        let p1 = MipProblem::from_rows(vec![0.0; 2], vec![1.0; 2], vec![0.0; 2], 0.0, 1.0, vec![true; 2], vec![vec![(0, 1.0), (1, 1.0)]], vec![f64::NEG_INFINITY], vec![1.0]);
        let mut dom = Domain::new(&p1);
        assert!(dom.propagate(&p1));
        let prm = Params { budget_ticks: 1e12, deadline: None, max_len: 100, obj: &[], phase: vec![0.0; 2], stop: None, max_restarts: u64::MAX };
        let mut h = TestHost { p: &p1, best: f64::INFINITY, step: 0.0, sols: 0 };
        let mut e = Engine::new(&p1, &dom, vec![0.0; 2], true);
        let (u, _) = e.solve_under(&p1, None, &prm, &mut h, &[(0, false, 1.0)]);
        assert!(matches!(u, Under::Sat(_)), "{u:?}");
        let p2 = MipProblem::from_rows(
            vec![0.0; 3],
            vec![1.0; 3],
            vec![0.0; 3],
            0.0,
            1.0,
            vec![true; 3],
            vec![vec![(0, 1.0), (1, 1.0)], vec![(0, 1.0), (1, 1.0), (2, -1.0)]],
            vec![f64::NEG_INFINITY, f64::NEG_INFINITY],
            vec![1.0, 0.0],
        );
        let tk = e.rebuild(&p2);
        assert!(tk >= 0.0);
        let prm2 = Params { budget_ticks: 1e12, deadline: None, max_len: 100, obj: &[], phase: vec![0.0; 3], stop: None, max_restarts: u64::MAX };
        let mut h2 = TestHost { p: &p2, best: f64::INFINITY, step: 0.0, sols: 0 };
        let (u, _) = e.solve_under(&p2, None, &prm2, &mut h2, &[(2, true, 0.0), (0, false, 1.0)]);
        match u {
            Under::Unsat { mut core, .. } => {
                core.sort_by_key(|l| l.0);
                assert_eq!(core, vec![(0, false, 1.0), (2, true, 0.0)]);
            }
            other => panic!("expected a core, got {other:?}"),
        }
        let (u, _) = e.solve_under(&p2, None, &prm2, &mut h2, &[(0, false, 1.0)]);
        match u {
            Under::Sat(x) => assert_eq!(x, vec![1.0, 0.0, 1.0]),
            other => panic!("expected a solution, got {other:?}"),
        }
    }
}


/// 診断 `ENOMOTO_MIP_PRELCG_PROG` の 1 行 (前処理の LCG の進みの兆し): `out.learned[*i..]` (前の行から後に学んだ節) の長さ・LBD の
/// 中央値・平均・分布 (1・2・3-4・5-8・9-16・17 以上)、Σ(1/2)^長さ、長さ 1・2 の数と、根 (`base`) で固定の整数列の数。呼び出しの始めからの
/// 衝突の数・手間も出す
fn prog_line(p: &MipProblem, d: &Domain, base: usize, out: &Out, i: &mut usize, ticks: f64, what: &str) {
    let a = (*i).min(out.learned.len());
    let lens: Vec<usize> = out.learned[a..].iter().map(|c| c.len()).collect();
    let lbds: Vec<u32> = out.learned_lbd.get(a..).map_or(Vec::new(), |s| s.to_vec());
    *i = out.learned.len();
    let med = |mut v: Vec<f64>| -> f64 {
        if v.is_empty() {
            return f64::NAN;
        }
        v.sort_by(|x, y| x.total_cmp(y));
        v[v.len() / 2]
    };
    let mean = |v: &[f64]| if v.is_empty() { f64::NAN } else { v.iter().sum::<f64>() / v.len() as f64 };
    let lf: Vec<f64> = lens.iter().map(|&l| l as f64).collect();
    let bf: Vec<f64> = lbds.iter().map(|&l| l as f64).collect();
    let mut hist = [0usize; 6];
    for &l in &lens {
        let b = match l {
            0 | 1 => 0,
            2 => 1,
            3..=4 => 2,
            5..=8 => 3,
            9..=16 => 4,
            _ => 5,
        };
        hist[b] += 1;
    }
    let space: f64 = lens.iter().map(|&l| crate::mip::half_pow(l as i32)).sum();
    // 根で固定の整数列 (戻した後の定義域。`base` より上の分は数えない)
    let _ = base;
    let fixed = (0..p.n).filter(|&j| p.is_int[j] && d.lo[j] == d.up[j]).count();
    eprintln!(
        "MIP: PRELCG PROG {what}: conflicts {} restarts {} ticks {:.4e}: learned {} len med {} mean {:.2} lbd med {} mean {:.2} hist [1, 2, 3-4, 5-8, 9-16, 17+] {:?} space {:.4e} units {} pairs {} fixed {}",
        out.conflicts,
        out.restarts,
        ticks,
        lens.len(),
        med(lf.clone()),
        mean(&lf),
        med(bf.clone()),
        mean(&bf),
        hist,
        space,
        hist[0],
        hist[1],
        fixed
    );
}

/// `ENOMOTO_MIP_LCGSEEN` (既定で使う。`0`・`off` で毎回調べる): [`RowSeen`] で、調べても何も起きない行を飛ばす (道筋も手間の数えも変わらない)
fn lcg_seen() -> bool {
    env_def!("ENOMOTO_MIP_LCGSEEN", "1").is_some()
}

/// 前に調べた行の覚え (LCG の伝播の繰り返しの中、[`Domain::tighten_le_row`] で締める行 `Σ c x ≤ u` のためのもの)。
///
/// 行を調べた結果は、最小活動度に効く側の境界 (`c > 0` なら下限、`c < 0` なら上限) と右辺だけで決まる。締めうるのは反対の側で、
/// 反対の側の境界は狭まるほど締まりにくい。だから、前に調べて何も起きなかった行は、その後の変更が反対の側だけで、
/// 記録がその位置より短く巻き戻されていなければ、調べ直しても何も起きない。
/// 伝播の周は「前の周の始めからの変更」に触れた行を調べるので、同じ変更で同じ行を 2 度調べることが多い
/// (cost266-UUE 1T で時間の 25%。analysis/waste2_20261226)
struct RowSeen {
    /// 目的の行の列ごとの係数の符号 (目的に入らない列は 0)
    sign: Vec<i8>,
    /// 目的の行を調べた (何も起きなかった) 位置・右辺・締め幅の割合と、そのときの巻き戻しの通し番号
    obj: Option<(usize, u64, u64, u64)>,
    /// 学んだ行ごとの同じもの (位置は `usize::MAX` なら覚えなし) と、無限の項が 2 つ以上だったか
    rows: Vec<Seen>,
    /// 学んだ行ごとの、効く側の境界が最後に変わった記録の位置 + 1
    rel: Vec<usize>,
    /// `rel` を直し終えた記録の位置
    scanned: usize,
    /// 巻き戻しの記録 (通し番号, その後の最も短い長さ)。番号も長さも昇順
    lows: Vec<(u64, usize)>,
    now: u64,
    /// 学んだ行ごとの、差分で直す最小活動度 ([`RowAct`])
    act: Vec<RowAct>,
    /// `act` に入れた変更 (列, 上限側か, 前の値, 新しい値)。記録の始めから `scanned` まで。後戻りで `act` を戻すため
    log: Vec<(u32, bool, f64, f64)>,
    /// 後戻りで、`log` のうちまだ生きている長さ (次の [`Self::begin`] で戻す)
    keep: usize,
    /// `act` に差分を足した変更の延べ数
    ops: u64,
    /// 記録の始めでの上下限 (最初に要るときに作る)
    base: Option<(Vec<f64>, Vec<f64>)>,
    /// 後戻りの印を [`Domain::take_low_water_lr`] から取る ([`RawRows`] の側)
    lr: bool,
}

/// 学んだ行 `Σ c x ≤ u` の、差分で直す最小活動度と、締まりうるかの見分けに使う値 ([`RowSeen::act_skip`])。
///
/// 行の調べの大半は、余裕 `u − 最小活動度` が大きくて何も締まらない (supportcase26 の 4T で読んだ項の 99%、air05 で 98%。analysis/rework_20261228 の 7 節)。
/// 余裕が `cap = max |c| × 記録の始めでの列の幅` 以上なら、今の幅はそれ以下なので、行を読まなくても何も締まらないと分かる。
/// 差分の丸めのずれは `(足した回数 + 項の数) × 4ε × Σ |c| max(|下限|, |上限|)` で上から見積もり、その分だけ余裕を少なく見る
#[derive(Clone, Copy)]
struct RowAct {
    act: f64,
    /// 無限なら使わない (上下限が無限の列を含む行)
    cap: f64,
    mag: f64,
    ops0: u64,
    /// 0 = まだ見ていない、1 = 1 回調べた、2 = 値を作った
    st: u8,
}

const NO_ACT: RowAct = RowAct { act: 0.0, cap: f64::INFINITY, mag: 0.0, ops0: 0, st: 0 };

#[derive(Clone, Copy)]
struct Seen {
    at: usize,
    rhs: u64,
    cf: u64,
    no: u64,
    skip: bool,
}

const NOT_SEEN: Seen = Seen { at: usize::MAX, rhs: 0, cf: 0, no: 0, skip: false };

impl RowSeen {
    fn new(n: usize, obj: &[(usize, f64)]) -> Self {
        let mut sign = vec![0i8; if obj.is_empty() { 0 } else { n }];
        for &(j, c) in obj {
            sign[j] = if c > 0.0 { 1 } else { -1 };
        }
        RowSeen { sign, obj: None, rows: Vec::new(), rel: Vec::new(), scanned: 0, lows: Vec::new(), now: 0, act: Vec::new(), log: Vec::new(), keep: 0, ops: 0, base: None, lr: false }
    }

    /// 前に見てからの巻き戻しを取り込む
    fn sync(&mut self, d: &mut Domain) {
        let low = if self.lr { d.take_low_water_lr() } else { d.take_low_water_seen() };
        self.now += 1;
        while self.lows.last().is_some_and(|l| l.1 >= low) {
            self.lows.pop();
        }
        self.lows.push((self.now, low));
        self.scanned = self.scanned.min(low);
        self.keep = self.keep.min(low);
    }

    /// 通し番号 `no` の時に長さ `at` だった記録が、そのまま今の記録の始めの部分か
    fn intact(&self, no: u64, at: usize) -> bool {
        self.lows.get(self.lows.partition_point(|l| l.0 <= no)).is_none_or(|l| l.1 >= at)
    }

    /// 目的の行を飛ばしてよいか
    fn obj_skip(&mut self, d: &mut Domain, u: f64, cf: f64) -> bool {
        self.sync(d);
        let Some((at, u0, cf0, no)) = self.obj else { return false };
        if u0 != u.to_bits() || cf0 != cf.to_bits() || !self.intact(no, at) || d.changes_since(at).any(|(j, up, _)| self.sign[j] == if up { -1 } else { 1 }) {
            self.obj = None;
            return false;
        }
        // 効く側は変わっていないので、今の位置で調べたのと同じ
        self.obj = Some((d.stack_len(), u0, cf0, self.now));
        true
    }

    fn obj_note(&mut self, at: usize, u: f64, cf: f64, none: bool) {
        self.obj = none.then(|| (at, u.to_bits(), cf.to_bits(), self.now));
    }

    /// 学んだ行を調べる前に 1 回: 変更に触れた行の `rel` を直す。`all` は行の番号が変わったとき (覚えを捨てる)
    fn begin(&mut self, d: &mut Domain, lin: &super::linlearn::LinPool, all: bool) {
        self.sync(d);
        if all {
            self.rows.clear();
            self.rel.clear();
            self.act.clear();
            self.log.truncate(self.keep);
        }
        self.rows.resize(lin.len(), NOT_SEEN);
        self.rel.resize(lin.len(), 0);
        self.act.resize(lin.len(), NO_ACT);
        // 後戻りした変更の分を `act` から引く
        while self.log.len() > self.keep {
            let (j, up, old, new) = self.log.pop().unwrap();
            self.shift(lin, j as usize, up, new, old);
        }
        if all {
            // 覚えがないので、今までの変更は見なくてよい
            self.log.extend(d.changes_full(self.scanned).map(|(j, up, old, new)| (j as u32, up, old, new)));
            self.scanned = d.stack_len();
            self.keep = self.scanned;
        }
        self.scan(d, lin);
    }

    /// 前に見た所から後の変更で `rel` を直す (周の中で前の行が締めた分も、次の行を飛ばす前に見る)
    fn scan(&mut self, d: &Domain, lin: &super::linlearn::LinPool) {
        let from = self.scanned;
        if from == d.stack_len() {
            return;
        }
        for (k, (j, up, old, new)) in d.changes_full(from).enumerate() {
            let (rs, cs) = lin.terms_of(j);
            for (&e, &c) in rs.iter().zip(cs) {
                if (e & 1 == 1) == up {
                    let r = (e >> 1) as usize;
                    self.rel[r] = from + k + 1;
                    self.act[r].act += c * (new - old);
                }
            }
            self.ops += 1;
            self.log.push((j as u32, up, old, new));
        }
        self.scanned = d.stack_len();
        self.keep = self.scanned;
    }

    /// 列 `j` の境界を `from` から `to` に変えた分を、効く行の `act` に足す
    fn shift(&mut self, lin: &super::linlearn::LinPool, j: usize, up: bool, from: f64, to: f64) {
        let (rs, cs) = lin.terms_of(j);
        for (&e, &c) in rs.iter().zip(cs) {
            if (e & 1 == 1) == up {
                self.act[(e >> 1) as usize].act += c * (to - from);
            }
        }
        self.ops += 1;
    }

    /// 学んだ行 `r` を読まずに「何も締まらない」と分かるか ([`RowAct`])。[`Self::scan`] の後に呼ぶ。
    /// 1 度しか調べない行のために値を作らないよう、2 度目に調べるときに作る
    fn act_skip(&mut self, r: u32, d: &Domain, lin: &super::linlearn::LinPool) -> bool {
        debug_assert!(self.scanned == d.stack_len() && self.log.len() == self.scanned);
        let i = r as usize;
        if self.act[i].st < 2 {
            self.act[i].st += 1;
            if self.act[i].st < 2 {
                return false;
            }
            self.act_make(i, d, lin);
        }
        let (row, u) = lin.row(r);
        // `margin` を引いた余裕 `g` で、[`Domain::tighten_le_row`] の「締めない」の条件 (|c| × 幅 ≤ 余裕 + 1e-9 (1 + |余裕|)) が全部の列で成り立つか
        let ok = |a: &RowAct, margin: f64| {
            let g = u - a.act - margin;
            g >= 0.0 && a.cap <= g + 1e-9 * (1.0 + g)
        };
        let margin = |a: &RowAct, ops: u64| ((ops - a.ops0) as f64 + row.len() as f64) * 4.0 * f64::EPSILON * a.mag;
        let a = self.act[i];
        if !a.cap.is_finite() || !ok(&a, 0.0) {
            return false;
        }
        if ok(&a, margin(&a, self.ops)) {
            return true;
        }
        // 見積もったずれのためだけに決まらない: 値を作り直す
        self.act_make(i, d, lin);
        let a = self.act[i];
        a.cap.is_finite() && ok(&a, margin(&a, self.ops))
    }

    fn act_make(&mut self, i: usize, d: &Domain, lin: &super::linlearn::LinPool) {
        let (blo, bup) = self.base.get_or_insert_with(|| {
            let (mut lo, mut up) = (d.lo.clone(), d.up.clone());
            for (j, upper, old, _) in d.changes_full(0).rev() {
                if upper {
                    up[j] = old;
                } else {
                    lo[j] = old;
                }
            }
            (lo, up)
        });
        let (mut act, mut cap, mut mag) = (0.0f64, 0.0f64, 0.0f64);
        for &(j, c) in lin.row(i as u32).0 {
            act += c * if c > 0.0 { d.lo[j] } else { d.up[j] };
            let m = c.abs() * blo[j].abs().max(bup[j].abs());
            mag += m;
            cap = if super::domain::act_fin(m) { cap.max(c.abs() * (bup[j] - blo[j])) } else { f64::INFINITY };
        }
        self.act[i] = RowAct { act, cap, mag, ops0: self.ops, st: 2 };
    }

    /// 学んだ行 `r` を飛ばしてよいか (よければ、前の結果が「無限の項が 2 つ以上」だったか)
    fn row_skip(&self, r: u32, rhs: f64, cf: f64) -> Option<bool> {
        let s = &self.rows[r as usize];
        (s.at != usize::MAX && self.rel[r as usize] <= s.at && s.rhs == rhs.to_bits() && s.cf == cf.to_bits() && self.intact(s.no, s.at)).then_some(s.skip)
    }

    fn row_note(&mut self, r: u32, at: usize, rhs: f64, cf: f64, res: &LeRowTighten) {
        let none = matches!(res, LeRowTighten::Done(0) | LeRowTighten::Skip);
        self.rows[r as usize] = if none { Seen { at, rhs: rhs.to_bits(), cf: cf.to_bits(), no: self.now, skip: matches!(res, LeRowTighten::Skip) } } else { NOT_SEEN };
    }
}

/// `ENOMOTO_MIP_LCGCREEP` (既定で入。2026-12-27 に既定化、analysis/wallclock_20261225 の 9 節。`0`・`off` で前の形): 上限のない整数列どうしが境界を 1 ずつ押し上げ合う問題では
/// 伝播が固定点に着かず、記録だけが伸びる (7〜9 列の問題で 1 分に 1.9 億件・8 GB)。伝播をくり返す所で、押し上げと分かったら ([`Domain::creeping`])
/// くり返しをやめる (答えには使わない)。LCG の探索はその回の決定だけ捨て、学んだ節は残す。片側の無限な整数列が動かなければ働かない。
/// 既定では、LCG の探索で幅が有限でも、終わりまでに要る周の数の見込みが行と列の数の和を超えるならやめる ([`Domain::creeping_far`]、`n`、同じ 9.2.5 節)。
/// `1` は `n` なし (幅が無限のときだけ)
pub(crate) fn lcg_creep() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_LCGCREEP").is_none_or(|v| v != "0" && v != "off"))
}

/// [`lcg_creep`] の `n` (既定で入。2026-12-27 に既定化): 札がないか、`n` を含むとき
pub(crate) fn lcg_creep_far() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| lcg_creep() && env_str!("ENOMOTO_MIP_LCGCREEP").is_none_or(|v| v.contains('n')))
}

/// `ENOMOTO_MIP_LCGOBJSTEP` (既定は `og`。`o` は 2026-12-11 に既定化、analysis/savsched_oom_20261211。`g` は analysis/rootlp_20261224): LCG の探索役の伝播で、連続列を行の伝播と同じ締め幅の決まり
/// ([`super::domain::Domain::cont_step`]) で締める。`0`・`off` は前の形 (締め幅の下限なし)。文字 (`1` は既定と同じ、`l` は試作で既定は切):
/// - `o`: 目的の行 (savsched1 の 4T のメモリ不足の直し。1T の LCGBANK でも道筋が変わる: mik-250-20-75-4 のノード数)
/// - `g`: 学んだ線形の行を、変更の記録が全列の上下限の数より長い間だけ (analysis/rootlp_20261224 の 15 節)
/// - `l`: 学んだ線形の行 (`LINLEARN`、既定) と、試作 `LCGSHARE` の `p` の受け取った行 (HEAD5 の依頼でそろえる)
fn lcg_obj_step(c: char) -> bool {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| match env_str!("ENOMOTO_MIP_LCGOBJSTEP") {
        Some("0") | Some("off") => String::new(),
        None | Some("") | Some("1") => "og".to_string(),
        Some(v) => v.to_string(),
    })
    .contains(c)
}

/// 試作 `ENOMOTO_MIP_LEAFROW` ([`super::leafrow::mode`]、既定は切。analysis/leafrow_20261229): 葉の LP の証明の行を元の形で残し、伝播に使う。
///
/// - 溜めは学んだ線形の行と同じ型 ([`super::linlearn::LinPool`]) をもう 1 つ持つ (c-MIR の行・線形の解析の成果の数え・上限に混ざらないように)。
///   行の丸め・右辺の締め直し・上限のときの捨て方は、外の行・学んだ行と同じ。
/// - 調べるのは、ほかの伝播が全部止まった節点だけ。だから行の成果 (矛盾・締め) は、ほかの知識にない情報だけを数える。
/// - 捨てる・間引くの物差し (しきい値なし): 効き = (矛盾と締めの数 + 1) / (読んだ項の数 + 1)。ほかの知識 (節と学んだ線形の行) の効きを、同じ数
///   ([`crate::ticks::lcg_raw_always`] の節の伝播・衝突解析・説明・行の締め・線形の解析) で測る。
///   - 行ごと: 調べて何も出ず、その行の効きがほかの知識の効きより悪くなったら捨てる。
///   - 合計: 葉の行全体の効きがほかの知識より悪い間は、葉の行の手間を (ほかの手間 × 効きの比) までに抑える。
pub(crate) struct RawRows {
    pool: super::linlearn::LinPool,
    seen: RowSeen,
    /// 調べ終えた記録の位置
    pos: usize,
    /// 新しい行・締め直した行を初めて調べた (位置, 巻き戻しの通し番号, 行)。その位置より上へ戻ったら調べ直す
    first: Vec<(usize, u64, u32)>,
    u: f64,
    keep_all: bool,
    /// ほかの知識の手間 (前の呼び出しまでの和) と、この呼び出しの始めの数・葉の行の分
    other0: u64,
    t0: u64,
    own: u64,
    /// 生きている葉の行の手間・成果の和
    work: u64,
    gain: u64,
    /// 数え: [新しい, 重なり, 戻した, 作れない, 調べた節点, 間引いた節点, 調べた行, 読んだ行, 矛盾, 締め, 捨てた, 締め直し, 最大の本数]
    st: [u64; 13],
    ns: u64,
    others: u64,
}

const RAW_KINDS: [usize; 6] = [0, 1, 3, 4, 7, 12];

enum RawRes {
    None,
    Tight,
    Conflict(Vec<(usize, f64)>, f64),
    Src,
}

impl RawRows {
    fn make(n: usize) -> Option<Box<RawRows>> {
        super::leafrow::mode().map(|v| {
            let mut w = Box::new(RawRows {
                pool: super::linlearn::LinPool::new(n, pool_cap()),
                seen: RowSeen::new(n, &[]),
                pos: 0,
                first: Vec::new(),
                u: f64::INFINITY,
                keep_all: v.contains('k'),
                other0: 0,
                t0: 0,
                own: 0,
                work: 0,
                gain: 0,
                st: [0; 13],
                ns: 0,
                others: 0,
            });
            w.seen.lr = true;
            w
        })
    }

    /// 列が変わりうるので、行を全部捨てる
    fn clear(&mut self, n: usize) {
        self.pool = super::linlearn::LinPool::new(n, pool_cap());
        self.first.clear();
        self.pos = 0;
        (self.work, self.gain) = (0, 0);
    }

    fn begin_run(&mut self, p: &MipProblem) {
        // 覚え (`seen`) は呼び出しごとに作り直す (間に定義域が替わりうる)。初めて調べた行は、始めの段でもう 1 度調べる
        self.seen = RowSeen::new(p.n, &[]);
        self.seen.lr = true;
        if self.pool.leaf_compact(p.n) {
            self.pos = 0;
        } else if !self.pool.all {
            for (_, _, r) in std::mem::take(&mut self.first) {
                self.pool.fresh.push(r);
            }
        }
        self.first.clear();
        let s = self.pool.leaf_sum();
        (self.work, self.gain) = (s[1], s[2]);
        self.t0 = crate::ticks::lcg_raw_always(&RAW_KINDS);
        self.own = 0;
    }

    fn end_run(&mut self) {
        self.other0 += crate::ticks::lcg_raw_always(&RAW_KINDS).wrapping_sub(self.t0).saturating_sub(self.own);
    }

    fn add(&mut self, p: &MipProblem, d: &Domain, c: &[(usize, f64)], u: f64) {
        let t = std::time::Instant::now();
        let k = self.pool.add_leaf(p, d, c, super::leafrow::last_kind(), u);
        self.st[k] += 1;
        self.st[12] = self.st[12].max(self.pool.len() as u64);
        self.ns += t.elapsed().as_nanos() as u64;
    }

    /// 触れた葉の行で締める。`others` はほかの知識の矛盾と締めの数
    fn prop(&mut self, p: &MipProblem, d: &mut Domain, table: &mut Vec<TRow>, u: f64, others: u64) -> RawRes {
        let t = std::time::Instant::now();
        let k0 = crate::ticks::lcg_raw_always(&RAW_KINDS);
        let r = self.prop_in(p, d, table, u, others, k0);
        let w = crate::ticks::lcg_raw_always(&RAW_KINDS).wrapping_sub(k0);
        self.own += w;
        // 行を締める手間 (種類 7) が手間の時計に入らない所 (LCGBANK の外) では、伝播の手間として数える。数えないと、決定なしで矛盾する探索役が
        // 予算を使わずに呼ばれ続ける (根の LCG。fuzz_enum の種 3250 で 4182 回)
        if !crate::ticks::lcg_extra() {
            crate::ticks::add(crate::ticks::PROP, w + 1);
        }
        self.ns += t.elapsed().as_nanos() as u64;
        r
    }

    fn prop_in(&mut self, p: &MipProblem, d: &mut Domain, table: &mut Vec<TRow>, u: f64, others: u64, k0: u64) -> RawRes {
        self.others = others;
        if u < self.u {
            self.u = u;
            self.st[11] += self.pool.retarget(p, u) as u64;
        }
        let all = std::mem::take(&mut self.pool.all);
        self.seen.begin(d, &self.pool, all);
        // `begin` が取り込んだ後戻りで、調べ終えた位置も下げる
        let low = self.seen.lows.last().map_or(0, |l| l.1);
        self.pos = self.pos.min(low);
        let at = d.stack_len();
        let mut v: Vec<u32> = std::mem::take(&mut self.pool.fresh);
        if all {
            v = (0..self.pool.len() as u32).collect();
            self.first.clear();
        }
        while let Some(&(a, no, r)) = self.first.last().filter(|e| !self.seen.intact(e.1, e.0)) {
            let _ = (a, no);
            self.first.pop();
            v.push(r);
        }
        v.sort_unstable();
        v.dedup();
        self.first.extend(v.iter().map(|&r| (at, self.seen.now, r)));
        let mut touch = 0u64;
        for (j, _, _) in d.changes_since(self.pos) {
            let rs = self.pool.rows_of(j);
            touch += rs.len() as u64;
            v.extend(rs.iter().map(|&e| e >> 1));
        }
        self.pos = at;
        crate::ticks::lcg_count(7, touch);
        if v.is_empty() {
            return RawRes::None;
        }
        v.sort_unstable();
        v.dedup();
        self.st[4] += 1;
        // ほかの知識の効きと、葉の行全体の効きの比べ
        let other_w = self.other0 + k0.wrapping_sub(self.t0).saturating_sub(self.own);
        let other = (others as f64 + 1.0) / (other_w as f64 + 1.0);
        if !self.keep_all {
            let ratio = (self.gain as f64 + 1.0) / (self.work as f64 + 1.0) / other;
            if ratio < 1.0 && self.work as f64 > other_w as f64 * ratio {
                self.st[5] += 1;
                return RawRes::None;
            }
        }
        let cf = d.cont_step();
        let mut tight = false;
        for r in v {
            if self.pool.leaf_dead(r) {
                continue;
            }
            self.st[6] += 1;
            self.seen.scan(d, &self.pool);
            let (rhs, len) = (self.pool.row(r).1, self.pool.row(r).0.len() as u64);
            if self.seen.row_skip(r, rhs, cf).is_some() || self.seen.act_skip(r, d, &self.pool) {
                crate::ticks::lcg_count(7, 1);
                self.note(r, 1, 0, other);
                continue;
            }
            self.st[7] += 1;
            let q = d.stack_len();
            let res = d.tighten_le_row(p, self.pool.row(r).0.iter().copied(), rhs, cf, false, |dd| {
                table.push((TCoefs::Own(Vec::new()), rhs));
                dd.set_cut_tag(TAG_OFF + table.len() - 1);
            });
            self.seen.row_note(r, q, rhs, cf, &res);
            match res {
                LeRowTighten::Infeasible => {
                    self.note(r, len + 1, 1, other);
                    self.pool.note_use(r, true, 0);
                    self.st[8] += 1;
                    return RawRes::Conflict(self.pool.row(r).0.to_vec(), rhs);
                }
                LeRowTighten::Done(0) => {
                    table.pop();
                    self.note(r, len + 1, 0, other);
                }
                LeRowTighten::Done(nn) => {
                    table.last_mut().unwrap().0 = TCoefs::Shared(self.pool.row_shared(r));
                    self.note(r, len + 1, nn as u64, other);
                    self.pool.note_use(r, false, nn);
                    self.st[9] += nn as u64;
                    tight = true;
                }
                LeRowTighten::Skip => self.note(r, len + 1, 0, other),
            }
            d.set_external(false);
            if d.infeasible {
                self.st[8] += 1;
                return RawRes::Src;
            }
        }
        if tight { RawRes::Tight } else { RawRes::None }
    }

    fn note(&mut self, r: u32, work: u64, gain: u64, other: f64) {
        self.work += work;
        self.gain += gain;
        if self.pool.leaf_note(r, work, gain, if self.keep_all { 0.0 } else { other }) {
            self.st[10] += 1;
        }
    }

    fn report(&self) {
        if self.st[..4].iter().sum::<u64>() == 0 {
            return;
        }
        let s = self.pool.leaf_sum();
        diag_log!(
            "LEAFROWS: {{\"who\": \"{}\", \"new\": {}, \"dup\": {}, \"back\": {}, \"none\": {}, \"fix\": {}, \"held\": {}, \"rows\": {}, \"read\": {}, \"conflicts\": {}, \"tightened\": {}, \"dropped\": {}, \"retargets\": {}, \"max\": {}, \"live\": {}, \"work\": {}, \"gain\": {}, \"other_work\": {}, \"other_gain\": {}, \"secs\": {:.4}}}",
            std::thread::current().name().unwrap_or("?"),
            self.st[0], self.st[1], self.st[2], self.st[3], self.st[4], self.st[5], self.st[6], self.st[7], self.st[8], self.st[9], self.st[10], self.st[11], self.st[12],
            s[0], s[1], s[2], self.other0, self.others, self.ns as f64 * 1e-9
        );
    }
}
