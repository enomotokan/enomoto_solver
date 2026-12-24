//! 境界リテラルの衝突プール (HiGHS の `HighsConflictPool` を簡略化したもの)。
//!
//! 衝突は「同時には成り立たない境界の組」`{x_j >= v}`・`{x_j <= v}` のまま持つ (連続列・一般整数列を含んでもよい。
//! 0-1 列だけの衝突は線形の行にして証明のプールに入れるので、ここには行にできないものだけが来る)。
//! 伝播は節 (clause) と同じ: 全てのリテラルが成り立てば矛盾、1 つを除いて成り立てば残りの否定を課す
//! (整数列の `x >= v` の否定は `x <= v - 1`、連続列では緩めて `x <= v`)。

use super::domain::Domain;
use super::problem::MipProblem;

/// 衝突の 1 リテラル (列, 上限か (`x <= v`) / 下限か (`x >= v`), 値)。
pub type Lit = (usize, bool, f64);

/// 診断 `ENOMOTO_MIP_CONFDEEP_DIAG` (analysis/confdeep_20261122、解き方は変えない): 衝突ごとに作ったときの形 (長さ・段・作り方・遡った理由) と、
/// その後の使われ方 (締め付け・矛盾)・捨てられ方・寿命を数える。サブ MIP の分は数えない
pub fn confdeep_diag() -> bool {
    static F: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *F.get_or_init(|| std::env::var_os("ENOMOTO_MIP_CONFDEEP_DIAG").is_some())
}

/// 同じ診断の、衝突を作ったときの形 [段 (解析で何段目の衝突か、0 はほかの経路), 作り方 (0 最初の段の組そのもの, 1 UIP, 2 再収束, 3 ほかの経路),
/// それまでに遡った変更の数: 行, 双対証明, 写しの表 (カット・リテラルの衝突), 必要な段の上限 ([`conflev_work`] の need、0 はほかの経路)]
pub type DeepMeta = [u32; 6];

/// 同じ診断の、段ごとの成果と手間 (analysis/dynparam_20261223/conflevels.md、解き方は変えない)。
/// 時期 (木の衝突解析の回数の 2 の冪の区切り。使われた回数・調べた手間は節を作った時期に付ける) × 軸 (0 段、1 必要な段の上限 need) × 区切り ([`conflev_bin`]) で
/// [調べた段, 説明に読んだ項, 解析のナノ秒, 池に入れた節, 池で調べた回数, 池で見た文字, 矛盾, 締め]。
/// need = それより前で新しい衝突が出なかった最後の段 + 1 (なければ 1)。`CONFLICT_LEVELS` = L のとき、この段まで届くのは need <= L の段だけなので、
/// 上限を外した 1 回の走で、どの上限ならどの節と手間が残るかを分けられる
type LevC = [[[[std::sync::atomic::AtomicU64; 8]; LEV_NB]; 2]; LEV_NE];
const LEV_NB: usize = 10;
const LEV_NE: usize = 26;
static CONFLEV_C: LevC = [const { [const { [const { [const { std::sync::atomic::AtomicU64::new(0) }; 8] }; LEV_NB] }; 2] }; LEV_NE];
static CONFLEV_N: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);

/// 段・need の区切り: 0 ほかの経路, 1〜5 はそのまま, 6 = 6〜10, 7 = 11〜20, 8 = 21〜50, 9 = 51 以上
fn conflev_bin(v: u32) -> u8 {
    match v {
        0..=5 => v as u8,
        6..=10 => 6,
        11..=20 => 7,
        21..=50 => 8,
        _ => 9,
    }
}

fn conflev_add(tag: [u8; 3], f: usize, v: u64) {
    let t = &CONFLEV_C[tag[0] as usize];
    t[0][tag[1] as usize][f].fetch_add(v, std::sync::atomic::Ordering::Relaxed);
    t[1][tag[2] as usize][f].fetch_add(v, std::sync::atomic::Ordering::Relaxed);
}

fn conflev_epoch() -> u8 {
    let n = CONFLEV_N.load(std::sync::atomic::Ordering::Relaxed);
    ((64 - n.leading_zeros()) as usize).min(LEV_NE - 1) as u8
}

/// 木の衝突解析 1 回の、段ごとの [段, need, 説明に読んだ項, ナノ秒] を足す
pub fn conflev_work(w: &[[u64; 4]]) {
    if !deep_on() {
        return;
    }
    CONFLEV_N.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
    let e = conflev_epoch();
    for &[d, need, terms, ns] in w {
        let tag = [e, conflev_bin(d as u32), conflev_bin(need as u32)];
        conflev_add(tag, 0, 1);
        conflev_add(tag, 1, terms);
        conflev_add(tag, 2, ns);
    }
}

/// [`conflev_work`] の表 (時期・軸ごとに 1 行、`CONFLEV <時期> <軸> {区切り: [8 つの数]}`)
pub fn conflev_report() -> Vec<String> {
    let mut out = Vec::new();
    for (e, t) in CONFLEV_C.iter().enumerate() {
        for (ax, b) in t.iter().enumerate() {
            let cols: Vec<String> = b
                .iter()
                .enumerate()
                .map(|(k, r)| (k, r.iter().map(|x| x.load(std::sync::atomic::Ordering::Relaxed)).collect::<Vec<u64>>()))
                .filter(|(_, r)| r.iter().any(|&x| x > 0))
                .map(|(k, r)| format!("\"{k}\": {r:?}"))
                .collect();
            if !cols.is_empty() {
                out.push(format!("CONFLEV {e} {ax} {{{}}}", cols.join(", ")));
            }
        }
    }
    out
}

/// 同じ診断の集計の軸と欄。軸: 0 長さ (1, 2, 3-4, 5-8, 9-16, 17-32, 33-64, 65-)、1 段 (ほか, 1, 2, 3, 4, 5, 6-10, 11-)、
/// 2 作り方 (最初の段, UIP, 再収束, ほか)、3 遡った理由 (行だけ, 双対証明あり, 写しの表あり, 両方)。
/// 欄: 0 作った, 1 1 回以上使われた, 2 締め付け, 3 矛盾, 4 年齢で捨てた, 5 そのうち使われたことがある, 6 上書きで捨てた, 7 そのうち使われた,
/// 8 捨てるまでの寿命 (伝播の呼び出しの数) の和, 9 作ってから最初に使われるまでの呼び出しの数の和
pub struct DeepAgg {
    pub t: [[[u64; 10]; 8]; 4],
    /// 使われたときの年齢 (前に使われてから調べられた回数) の分布 (0, 1, 2-3, 4-7, ..., 512-1023, 1024-)
    pub age_hist: [u64; 12],
    /// 年齢で捨てた衝突をもう一度作った数 [全部, そのうち捨てた方が使われたことがある]
    pub relearn: [u64; 2],
    /// 伝播の呼び出し, 調べた衝突, 呼び出しの時点で残っていた衝突の数の和, 伝播の秒 (ナノ秒)
    pub prop: [u64; 4],
    /// 年齢で捨てた衝突の鍵 (使われたことがあるか)
    removed_keys: Option<crate::fixhash::HashMap<u64, bool>>,
}

/// 診断 `ENOMOTO_MIP_AGEDIAG` (既定は切、analysis/dynparam_20261223/confbudget.md の 4 節。解き方は変えない): 木の衝突の池の伝播 (列の索引の形) で、
/// 節を調べた回ごとに、節の長さの区切り ([`super::clauselen::class`]) × 調べた時の年齢 (最後に使われてから、使われずに調べられた回数) の区切り
/// (0, 1, 2〜3, …, 512〜1023, 1024〜) で [調べた回数, 見た文字の数, 矛盾に使われた回数, 締めに使われた回数] を数え、主の求解の終わりに出す。
/// 年齢の上限を「この先の使われ方 ÷ 調べる手間」で決める試作の前の数え (HEAD5 の依頼 2026-12-23)
pub fn agediag() -> bool {
    static F: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *F.get_or_init(|| env_str!("ENOMOTO_MIP_AGEDIAG").is_some_and(|v| !matches!(v, "" | "0" | "off")))
}

const AGE_NB: usize = 12;
static AGEDIAG_C: [[[std::sync::atomic::AtomicU64; 4]; AGE_NB]; super::clauselen::NCLS] =
    [const { [const { [const { std::sync::atomic::AtomicU64::new(0) }; 4] }; AGE_NB] }; super::clauselen::NCLS];

#[inline]
fn age_bucket(a: u32) -> usize {
    if a == 0 { 0 } else { (32 - a.leading_zeros() as usize).min(AGE_NB - 1) }
}

#[inline]
fn agediag_add(len: usize, age: u32, f: usize, v: u64) {
    AGEDIAG_C[super::clauselen::class(len)][age_bucket(age)][f].fetch_add(v, std::sync::atomic::Ordering::Relaxed);
}

/// [`agediag`] の行 (長さの区切りごとに 1 行、数えのある区切りだけ)。出した後は 0 に戻す
pub fn agediag_report() -> Vec<String> {
    let mut out = Vec::new();
    for (k, row) in AGEDIAG_C.iter().enumerate() {
        let v: Vec<[u64; 4]> = row.iter().map(|b| std::array::from_fn(|f| b[f].swap(0, std::sync::atomic::Ordering::Relaxed))).collect();
        if v.iter().all(|b| b[0] == 0) {
            continue;
        }
        out.push(format!("MIP: AGEDIAG len class {k}: {}", v.iter().map(|b| format!("{}/{}/{}/{}", b[0], b[1], b[2], b[3])).collect::<Vec<_>>().join(" ")));
    }
    if agefit() {
        let l: Vec<String> = AGEFIT_LIM.iter().map(|x| x.load(std::sync::atomic::Ordering::Relaxed)).map(|x| if x == u32::MAX { "-".to_string() } else { x.to_string() }).collect();
        out.push(format!("MIP: AGEFIT last limits by len class: {}", l.join(" ")));
    }
    out
}

/// 試作 `ENOMOTO_MIP_AGEFIT` (既定は切、analysis/dynparam_20261223/confbudget.md の 5 節): 木の衝突の池の年齢の上限を、節の長さの区切りごとに
/// 「調べ 1 回の見込みの得 ÷ 調べ 1 回の手間」で決める (上限は今の `ENOMOTO_T_MIP_LIT_CONFLICT_AGE` を外枠にして、それより長くはしない)。
/// 池ごとに、長さの区切り × 調べた時の年齢の区切り ([`agediag`] と同じ) で [調べた回数, 見た文字の数, 使われた回数 (矛盾 + 締め)] を数え、
/// 伝播を呼ぶたびに区切りごとの上限を決め直す。手間は決定的な数え (手間の単位 [`crate::ticks`]):
/// - 調べ 1 回の手間 = 伝播の手間の重み × (1 + 見た文字の数) (列の索引の 1 つ分と、文字 1 つの比べを、行の伝播の非零 1 つと同じ手間とみる)。
/// - 1 回の使われの得 = 池の伝播を 1 回呼ぶ間の、池の外の手間 (呼んだ時の手間の合計の増え − 上の池の手間)。使われ 1 回でノード 1 つ分ほどが浮くとみる見積もり。
/// 年齢の区切り b (1 以上) を若い方から見て、区切りの手間の合計が得 1 回分に届かないうち (数えが足りないうち) は決めず、そこで打ち切る
/// (外枠のまま)。届いた区切りで「使われ × 得 < 手間」なら、その区切りの下端の年齢を上限にする
pub fn agefit() -> bool {
    static F: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *F.get_or_init(|| env_str!("ENOMOTO_MIP_AGEFIT").is_some_and(|v| !matches!(v, "" | "0" | "off")))
}

/// [`agefit`] の最後に決めた上限 (主の求解の木の池、[`agediag`] の行と一緒に出す)
static AGEFIT_LIM: [std::sync::atomic::AtomicU32; super::clauselen::NCLS] = [const { std::sync::atomic::AtomicU32::new(u32::MAX) }; super::clauselen::NCLS];

/// [`agefit`] の数え (池ごと)
#[derive(Clone)]
struct AgeFit {
    cnt: Box<[[[f64; 3]; AGE_NB]; super::clauselen::NCLS]>,
    lim: [u32; super::clauselen::NCLS],
    /// 前に伝播を呼んだ時の手間の合計 (まだなら負)
    t_prev: f64,
    /// 呼ぶ間の手間の合計の増えの和と、その回数
    all: f64,
    calls: u64,
}

impl AgeFit {
    fn new(max_age: u32) -> Self {
        AgeFit { cnt: Box::new([[[0.0; 3]; AGE_NB]; super::clauselen::NCLS]), lim: [max_age; super::clauselen::NCLS], t_prev: -1.0, all: 0.0, calls: 0 }
    }

    /// 伝播を呼ぶ始めに: 手間を数え、区切りごとの上限を決め直す
    fn refit(&mut self, max_age: u32, report: bool) {
        let now = crate::ticks::total();
        if self.t_prev >= 0.0 {
            self.all += now - self.t_prev;
            self.calls += 1;
        }
        self.t_prev = now;
        if self.calls == 0 {
            return;
        }
        let w = crate::ticks::weight(crate::ticks::PROP);
        let pool: f64 = self.cnt.iter().flat_map(|r| r.iter()).map(|x| w * (x[0] + x[1])).sum();
        let gain = (self.all - pool) / self.calls as f64;
        if gain <= 0.0 {
            return;
        }
        for k in 0..super::clauselen::NCLS {
            let mut lim = max_age;
            for b in 1..AGE_NB {
                let [n, l, u] = self.cnt[k][b];
                let cost = w * (n + l);
                if n == 0.0 || cost < gain {
                    break;
                }
                if u * gain < cost {
                    lim = lim.min(1u32 << (b - 1));
                    break;
                }
            }
            if report {
                AGEFIT_LIM[k].store(lim, std::sync::atomic::Ordering::Relaxed);
            }
            self.lim[k] = lim;
        }
    }
}

pub static DEEP: std::sync::Mutex<DeepAgg> = std::sync::Mutex::new(DeepAgg { t: [[[0; 10]; 8]; 4], age_hist: [0; 12], relearn: [0; 2], prop: [0; 4], removed_keys: None });

fn deep_on() -> bool {
    confdeep_diag() && !super::solver::in_submip_thread()
}

fn len_bin(n: usize) -> usize {
    match n {
        0 | 1 => 0,
        2 => 1,
        3..=4 => 2,
        5..=8 => 3,
        9..=16 => 4,
        17..=32 => 5,
        33..=64 => 6,
        _ => 7,
    }
}

/// 衝突の枠ごとの形 (集計の軸ごとの区分)、使われた回数、作ったときの呼び出しの番号、最初に使われたか
#[derive(Clone, Copy, Default)]
struct SlotDeep {
    bins: [u8; 4],
    /// [`conflev_work`] の [時期, 段の区切り, need の区切り]
    lev: [u8; 3],
    used: bool,
    born: u64,
}

impl DeepAgg {
    fn add(&mut self, b: &[u8; 4], f: usize, v: u64) {
        for (d, &k) in b.iter().enumerate() {
            self.t[d][k as usize][f] += v;
        }
    }

    /// 集計を出す (1 行ずつ)
    pub fn report(&self) -> Vec<String> {
        let names = ["length (1,2,3-4,5-8,9-16,17-32,33-64,65-)", "level (other,1,2,3,4,5,6-10,11-)", "kind (first,uip,reconv,other)", "reasons (rows,proof,arena,both)"];
        let mut out = Vec::new();
        for (d, nm) in names.iter().enumerate() {
            let cols: Vec<String> = (0..8)
                .filter(|&k| self.t[d][k][0] > 0)
                .map(|k| {
                    let r = &self.t[d][k];
                    format!("[{k}] made {} used {} fix {} prune {} aged {} (used {}) overwritten {} (used {}) life {:.0} first-use {:.0}", r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8] as f64 / (r[4] + r[6]).max(1) as f64, r[9] as f64 / r[1].max(1) as f64)
                })
                .collect();
            out.push(format!("MIP: CONFDEEP by {nm}: {}", cols.join("; ")));
        }
        out.push(format!(
            "MIP: CONFDEEP pool: propagate calls {}, examined {}, mean live {:.1}, {:.2}s; age at use (0,1,2-3,..,512-1023,1024-) {:?}; relearned after aging {} (of used {})",
            self.prop[0],
            self.prop[1],
            self.prop[2] as f64 / self.prop[0].max(1) as f64,
            self.prop[3] as f64 * 1e-9,
            self.age_hist,
            self.relearn[0],
            self.relearn[1]
        ));
        out
    }
}

/// 試作 `ENOMOTO_MIP_DIVENOGOOD` (analysis/divenogood_20261202) の数 (全スレッドの和、`ENOMOTO_MIP_LOG` で出す):
/// [0] ダイビングの伝播の矛盾で衝突解析をした回数、[1] 印を付けて入れた衝突、[2] ダイビングの LP の実行不能 (信用したもの)、
/// [3] そこから入れた実行不能の証明 (Farkas)、[4] 信用しなかった LP の実行不能、[5]・[6] 印の付いた衝突が矛盾・締めに使われた回数 (木と
/// ダイビングの全部)、[7]・[8] そのうちダイビングの中、[9] ダイビングの中で衝突のプールの伝播が試しを刈った回数 (どの衝突でも)
pub static DNG: [std::sync::atomic::AtomicU64; 10] = [const { std::sync::atomic::AtomicU64::new(0) }; 10];

#[inline]
pub fn dng_add(k: usize, v: u64) {
    if v > 0 {
        DNG[k].fetch_add(v, std::sync::atomic::Ordering::Relaxed);
    }
}

/// 試作 `ENOMOTO_MIP_TPOOL` (既定は切、analysis/tpool_20261207): 木の学んだ節のプールを LCG の探索役の中のプールと同じ形にする。
/// - 伝播は 2 watched literal (`ENOMOTO_MIP_LCG1` の `w` と同じ)。列ごとの索引から全部の節を調べる形をやめる。
/// - LCG の探索役から入れた節 (`mark_lcg`) と木の節 (自前・ほかのスレッドから取り込んだもの) を別の溜め (部分) で持つ。
///   埋まったら古い順に上書きするのをやめ、その部分だけを順位 (使われた回数 + 1) / LBD の悪い方から半分捨てる
///   (Glucose の reduceDB、LCG の探索役の `ENOMOTO_MIP_LCGX` の `c` と同じ順位)。互いに押し出さない。
/// - LBD: 木の節は木の決定の段で数える (`b` と同じ)。LCG の節は LCG の側で学んだときの値をもらう ([`LitConflictPool::set_last_lbd`])。
///   見張る文字は、木の今の定義域で成り立たない文字を先に選ぶ ([`LitConflictPool::rewatch_last_import`])。
/// - 部分ごとの上限は今の木のプールの上限 (`ENOMOTO_T_MIP_LIT_CONFLICT_POOL`、5000) のまま、使われない回数で消す年齢の上限 (1000) もそのまま
///   (LCG の探索役の中のプールも、上限 1 万本と同じ年齢の上限を持つ。上限はメモリを抑えるために要る)
/// 診断 `ENOMOTO_MIP_TPOOLCHK` (analysis/tpool_20261207): [`LitConflictPool::full_check`] を伝播ごとに回す (遅い)
pub fn tpoolchk() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_TPOOLCHK").is_some_and(|v| !matches!(v, "" | "0" | "off")))
}

/// 診断 `ENOMOTO_MIP_TPOOL=c` (analysis/tpool_20261207): 部分と LBD で半分捨てるのはそのまま、伝播は見張りでなく列の索引 (既定と同じ) で行う
pub fn tpool_c() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_TPOOL").is_some_and(|v| v.contains('c')))
}

/// 診断 `ENOMOTO_MIP_TPOOL` の `o`: 見張りの伝播で締めを枠の番号の順に課す
pub fn tpool_o() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_TPOOL").is_some_and(|v| v.contains('o')))
}

/// 診断 `ENOMOTO_MIP_TPOOL` の `l`: 見張りの伝播で締めを短い節から課す
pub fn tpool_l() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_TPOOL").is_some_and(|v| v.contains('l')))
}

/// `ENOMOTO_MIP_TPOOL` の `s` (2026-12-07 から `TPOOL=1` の中身。`u` で外す): 見張りの伝播で同じ (列, 側) の締めを強い方から課す
/// (analysis/tpool_20261207: 弱い締めから課すと理由が積まれ、timtab1 1T が約 4 割遅かった)。`o`・`l` を付けたときはそちらの順
pub fn tpool_s() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| tpool() && env_str!("ENOMOTO_MIP_TPOOL").is_some_and(|v| !v.contains('u') && !v.contains('o') && !v.contains('l')))
}

/// 試作 `ENOMOTO_MIP_FIXSORT` (既定は切、analysis/tpool_20261207): 衝突の節で締めを課す順の文字
/// - `s`: 列の索引の伝播 (既定) でも、同じ (列, 側) の締めを強い方から課す (`TPOOL` の `s` と同じ順)。不動点は変わらず、理由と締めの回数だけが変わる
/// - `g`: 診断。`s` の並べ替えのうち「強い方から」だけを取る (同じ (列, 側) の組を最初に現れた位置に置き、組の中を強い方から。ほかの順は今のまま)
/// - `b`: 同じ (列, 側, 値) の締めが並んだら LBD の小さい節を理由にする (見張りの伝播の `s` にも効く)。既定の道でも木の節の LBD を数える
pub fn fixsort(c: char) -> bool {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| env_str!("ENOMOTO_MIP_FIXSORT").map(|v| if v == "1" { "s".to_string() } else { v.to_string() }).unwrap_or_default()).contains(c)
}

pub fn tpool() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_TPOOL").is_some_and(|v| !matches!(v, "" | "0" | "off")))
}

/// 衝突の鍵 ([`LitConflictPool::add`] と同じ作り: 文字を並べ替えてからハッシュ)
pub fn clause_key(lits: &[Lit]) -> u64 {
    let mut l: Vec<Lit> = lits.to_vec();
    l.sort_by(|a, b| (a.0, a.1).cmp(&(b.0, b.1)).then(a.2.total_cmp(&b.2)));
    use std::hash::{Hash, Hasher};
    let mut hs = std::collections::hash_map::DefaultHasher::new();
    for &(j, u, v) in &l {
        (j, u, v.to_bits()).hash(&mut hs);
    }
    hs.finish()
}

/// 成り立たないと分かった 2 文字: 列 × 2 + (上限の文字なら 1) と、許容を足した後の境目 ([`LitConflictPool`] の `open2`)
#[derive(Clone, Copy)]
struct OpenPair {
    e: [u32; 2],
    th: [f64; 2],
}

impl OpenPair {
    const NONE: OpenPair = OpenPair { e: [u32::MAX; 2], th: [0.0; 2] };

    /// 2 つともまだ成り立たないか (比べは節を読むときと同じ)
    #[inline]
    fn still_open(&self, dom: &Domain) -> bool {
        let open = |k: usize| {
            let j = (self.e[k] >> 1) as usize;
            if self.e[k] & 1 == 1 { !(dom.up[j] <= self.th[k]) } else { !(dom.lo[j] >= self.th[k]) }
        };
        self.e[0] != u32::MAX && open(0) && open(1)
    }
}

#[derive(Clone)]
pub struct LitConflictPool {
    /// 試作 `ENOMOTO_MIP_CLSIMP` ([`super::clause_simp`]): 前に簡単にしてから、この溜めの持ち主が探索に使った手間 (持ち主が足す)と、
    /// 前に置き直したときの記録 (成果を後から数える)
    pub(crate) simp_search: f64,
    pub(crate) simp_track: Option<Box<super::clause_simp::Track>>,
    /// 診断 `ENOMOTO_MIP_LCGWASTE`: 枠が埋まって古い衝突を上書きした数
    pub overwritten: u64,
    /// 試作 `ENOMOTO_MIP_TPOOL` ([`tpool`]): 部分に分けて持つか、枠ごとの部分 (0 = 木の節、1 = LCG の節)、部分ごとの生きた数の見積もり
    /// (足すたびに増やし、年齢で消えた分は数えない。上限に届いたら数え直す)、部分ごとに捨てた数 (順位で)
    part_mode: bool,
    chk: [u64; 4],
    part_slot: Vec<u8>,
    part_n: [usize; 2],
    pub part_reduced: [u64; 2],
    /// 衝突 (枠ごと。古いものから上書きする)。
    slots: Vec<Option<Vec<Lit>>>,
    next: usize,
    cap: usize,
    /// 列ごとの、その列を含む衝突の枠 (上書きで古くなった項目も残る。評価は衝突そのもので行うので害はない)。
    /// 値は 枠 × 2 + (その列のリテラルが上限 (`x <= v`) なら 1) (試作 `ENOMOTO_MIP_PROOFPROP` の `l` で向きを見る)。
    col_index: Vec<Vec<u32>>,
    index_len: usize,
    live_lits: usize,
    keys: crate::fixhash::HashSet<u64>,
    /// 診断 `ENOMOTO_MIP_LCGDUP` ([`super::lcg::lcgdup`]): 捨てた衝突の鍵 → 捨てた訳 (1 = 部分の順位、2 = LBD、3 = 順位 (使われた回数 + 1) / LBD、
    /// 4 = 枠の上書き、5 = 年齢)。`Some` のときだけ記録する
    pub rm_why: Option<crate::fixhash::HashMap<u64, u8>>,
    slot_key: Vec<u64>,
    /// 評価済みの印 (呼び出しごとに `stamp` を進める)。
    seen: Vec<u32>,
    stamp: u32,
    /// 衝突ごとの年齢 (伝播・矛盾に使われずに調べられた回数。上限を超えたら消す: HiGHS の conflict aging)
    ages: Vec<u32>,
    max_age: u32,
    /// 試作 [`agefit`] の数え (切なら `None`)
    agefit: Option<AgeFit>,
    pub removed: u64,
    /// 年齢で消して空いた枠
    free: Vec<usize>,
    /// 前回の伝播の後に衝突を加えたか (加えたら次は記録の最初から調べる)
    pub dirty: bool,
    /// 診断用: 枠ごとの、ほかのスレッドから取り込んだ衝突か。
    imported: Vec<bool>,
    /// 枠ごとの、使われたらほかのスレッドに知らせる (自前でまだ知らせていない) 衝突か (既定。`ENOMOTO_MIP_TREE_SHARE_LITS_AT_ONCE` なら作ったときに知らせる)。
    unshared: Vec<bool>,
    /// 使われた、まだ知らせていない自前の衝突 ([`Self::take_used_unshared`] で取り出す)。
    used_buf: Vec<Vec<Lit>>,
    /// 診断用: [自前, 取り込み] ごとの [調べた, 矛盾 (ノードを刈った), 境界を締めた, 使われずに年齢で消えた]。
    pub stats: [[u64; 4]; 2],
    /// 診断 `ENOMOTO_MIP_CONFDEEP_DIAG`: 次に [`Self::add`] する衝突の形 (呼ぶ側が置く)、枠ごとの形、伝播の呼び出しの数
    pub pending_meta: Option<DeepMeta>,
    deep: Vec<SlotDeep>,
    calls: u64,
    /// 試作 `ENOMOTO_MIP_LCG1` の `w`: 2 watched literal の伝播 ([`Self::propagate_watch`])。`watches[2j + 上限か]` はその (列, 側) の文字を
    /// 見張る枠 (古い項目は見るときに外す)、`slot_w[枠]` は見張る 2 つの文字の衝突の中の位置
    wmode: bool,
    watches: Vec<Vec<u32>>,
    slot_w: Vec<[u32; 2]>,
    /// 試作 `ENOMOTO_MIP_LCG1` の `b`: 枠ごとの LBD (作ったときの、文字の決定の段の種類の数)。枠が埋まったら LBD の大きい半分を捨てる
    /// (Glucose の reduceDB。上書きの代わり)
    lbdmode: bool,
    lbd: Vec<u32>,
    /// 最後に [`Self::add`] した枠
    last_slot: usize,
    /// 試作 `ENOMOTO_MIP_DIVENOGOOD` (analysis/divenogood_20261202): 真の間に [`Self::add`] した衝突に「ダイビングで学んだ」印を付ける
    /// (呼ぶ側がダイビングの衝突解析の間だけ立てる)。印は数えるためだけで、伝播・捨て方は変えない
    pub mark_dive: bool,
    dive_slot: Vec<bool>,
    /// 印の付いた衝突が [矛盾 (ノード・試しを刈った), 境界を締めた] に使われた回数と、[2] 印を付けて入れた数
    pub dive_stats: [u64; 3],
    /// 試作 LCG の配分 (`HYBRID` の `g`、analysis/lcg_20261202 10 節): 真の間に [`Self::add`] した衝突に「LCG の探索役が学んだ」印を付ける
    /// (`mark_dive` と同じ形。数えるためだけ)。`lcg_stats` は印の付いた衝突が [矛盾, 境界を締めた] に使われた回数と、[2] 入れた数
    /// ([1] には長さ 1 で大域的な境界に直した数も足す、[`super::solver`] の `add_lit_conflict`)
    pub mark_lcg: bool,
    lcg_slot: Vec<bool>,
    /// 試作 `ENOMOTO_MIP_CLAUSELEN` ([`super::clauselen`]): 真の間、足した節に群 (出どころ, 長さの区切り) の印を付け、群ごとに
    /// [入れた本数, 入れた文字の数, 伝播で調べられた回数, 矛盾・締めに使われた回数] を数える (数えるだけで伝播・捨て方は変えない)。
    /// 出どころは `mark_lcg` なら LCG、そうでなければ `grp_org` (既定は自分で学んだ節)。`grp_slot` は枠ごとの群 + 1 (0 は印なし)
    pub grp_on: bool,
    pub grp_org: u8,
    grp_slot: Vec<u8>,
    pub grp: Vec<[u64; 4]>,
    pub lcg_stats: [u64; 3],
    /// 出どころ「heur」(ヒューリスティクスの中の LCG が学んだ節、[`HeurClauses`]。LCGPRIMAL・CLAUSELEN の共通の口): 真の間に
    /// [`Self::add`] した衝突に印を付ける (数えるためだけ。`mark_lcg` とは別の印で、LCG の配分の数え `lcg_stats` には入れない)。
    /// `heur_stats` は印の付いた衝突が [矛盾, 境界を締めた] に使われた回数と、[2] 入れた数
    pub mark_heur: bool,
    heur_slot: Vec<bool>,
    pub heur_stats: [u64; 3],
    /// 試作 `ENOMOTO_MIP_LCGLPARM` ([`super::lcglparm`]): `mark_lcg` の間に足した節のうち、LCG の途中の段の LP の証明から学んだ節の印 (数えるだけ)。
    /// `lp_stats` は印の付いた節が [矛盾, 境界を締めた] に使われた回数と、[2] 入れた数
    lp_slot: Vec<bool>,
    pub lp_stats: [u64; 3],
    /// 試作 (`ENOMOTO_MIP_LCGBANK` の `H`・`K`・`3`、analysis/lcgbank1t_20261210): `lcg_tlog_on` の間、LCG の節が締めた境界 (列, 上限か) を記録する
    pub lcg_tlog: Vec<(usize, bool)>,
    pub lcg_tlog_on: bool,
    /// 試作 `ENOMOTO_MIP_LCGPASS` (analysis/treeconf_20261203): 印の付いた衝突の枠ごとの「入れてから一度でも矛盾・締め付けに使われたか」と、
    /// その数 (入れた LCG の節のうち効いた本数。枠が上書きされても数は減らさない。渡す確率の事後の平均に使う)
    lcg_used: Vec<bool>,
    pub lcg_used_n: u64,
    /// 試作 `LCGSYM` の `i` (analysis/lcg_20261202 29 節): 真の間に [`Self::add`] した衝突に「LCG の学んだ節を生成元で写した節」の印を付ける
    /// (数えるためだけ)。枠ごとに 0 = 印なし、1 = 写した節で未使用、2 = 使われた。`img_stats` は [入れた数, 一度でも矛盾・締め付けに使われた本数]
    pub mark_img: bool,
    img_slot: Vec<u8>,
    pub img_stats: [u64; 2],
    /// 試作 `ENOMOTO_MIP_LCGLITE` (analysis/lcglite_20261206): 真の間に [`Self::add`] した衝突に「ノードの下の LCG が学んだ節」の印を付ける
    /// (数えるためだけ。`mark_img` と同じ形)。枠ごとに 0 = 印なし、1 = 未使用、2 = 使われた。`node_stats` は [入れた数, 一度でも矛盾・締め付けに使われた本数]
    pub mark_node: bool,
    node_slot: Vec<u8>,
    /// 試作 `ENOMOTO_MIP_LCG1` の `k` の診断 (analysis/rootlcg_20261206): 真の間に [`Self::add`] した衝突に「再スタートの前から持ち越した」印を付ける
    /// (数えるためだけ、`mark_img` と同じ形)。`carry_stats` は [入れた数, 一度でも矛盾・締め付けに使われた本数]
    pub mark_carry: bool,
    carry_slot: Vec<u8>,
    pub carry_stats: [u64; 2],
    pub node_stats: [u64; 2],
    /// 試作 `ENOMOTO_MIP_LCGX` の `c`: 枠ごとの、前の [`Self::reduce_rank`] から矛盾・締め付けに使われた回数 (節の活動度)
    uses: Vec<u32>,
    /// 試作 `ENOMOTO_MIP_LCG2`: 伝播が `Err` で終わったとき、全部の文字が成り立った衝突 (見張りの伝播のときだけ置く。締め付けで定義域が
    /// 空になった矛盾では `None`)
    pub last_conflict: Option<Vec<Lit>>,
    /// `ENOMOTO_MIP_TREEFAST` の `c` ([`super::solver::treefast`]): 節のリテラルの平たい写し (伝播の輪で、節ごとに別の割り当てをたどらない)。
    /// `flat_j` は 列 × 2 + (上限の文字なら 1)、`flat_v` は値、`span[枠]` は (始まり, 長さ)。節は足すとき (`slots[枠] = Some`) にだけ書き、
    /// 中身は変えないので、生きている枠の写しは常に正しい。捨てた節の分は、写しが生きているリテラルの 2 倍を超えたら `slots` から作り直して詰める
    flat_j: Vec<u32>,
    flat_v: Vec<f64>,
    span: Vec<(u32, u32)>,
    /// 枠ごとの、前に調べて成り立たなかった 2 文字 ([`OpenPair`])。2 つともまだ成り立たなければ、節を読まずに「2 つ以上」とわかる
    open2: Vec<OpenPair>,
    /// 写しを使うか (作ったときの `c` の値)
    flat_on: bool,
    /// 試作 `ENOMOTO_MIP_LCGSHARE` (analysis/lcg_20261202 の 29 節): 足した衝突の通し番号 (1 から) と、枠ごとのその番号 ([`Self::since`])
    seq: u64,
    slot_seq: Vec<u64>,
    /// 試作 `ENOMOTO_MIP_HEURCL` ([`super::solver::heurcl`]、analysis/heurcl_20261209): 枠ごとの知識の印 ([`super::knowscope`] の `u`。
    /// 無限なら Global、有限なら Below(u)、NaN は印の分からない節 (呼び手が [`Self::set_last_u`] を呼ばなかった。Global には数えない)
    slot_u: Vec<f64>,
}

/// リテラルが今の定義域で成り立つか。整数列は境界が整数なので許容 1e-9 で比べる。連続列は許容なしで比べる
/// (WRONGANS blend2、analysis/wrongans_blend2_20261113.md): 連続列の境界は伝播で 1e-9 (1 + |v|) だけ緩めて置かれる
/// ([`Domain::propose_upper`]) ので、同じ大きさの許容で比べると、上限 2127.999997871 (= 2128 − 1e-9 × 2129) の下で作った衝突
/// `x ≤ 2127.999997871` を上限 2128 のノードでも「成り立つ」と読み、x = 2128 の最適解を含むノードで残りのリテラルの否定を課して
/// 最適解を捨てていた。リテラルの値は定義域の境界そのものなので、許容なしの比べで足りる (成り立つと読む場合が減るだけで、安全側)
#[inline]
fn holds(p: &MipProblem, dom: &Domain, &(j, upper, v): &Lit) -> bool {
    let tol = if p.is_int[j] { 1e-9 * (1.0 + v.abs()) } else { 0.0 };
    if upper {
        dom.up[j] <= v + tol
    } else {
        dom.lo[j] >= v - tol
    }
}

impl LitConflictPool {
    pub fn new(n: usize, cap: usize) -> Self {
        LitConflictPool {
            overwritten: 0,
            part_mode: tpool(),
            chk: [0; 4],
            part_slot: Vec::new(),
            part_n: [0; 2],
            part_reduced: [0; 2],
            slots: Vec::new(),
            next: 0,
            cap: cap.max(1),
            col_index: vec![Vec::new(); n],
            index_len: 0,
            live_lits: 0,
            keys: crate::fixhash::HashSet::default(),
            rm_why: None,
            slot_key: Vec::new(),
            seen: Vec::new(),
            stamp: 0,
            dirty: false,
            ages: Vec::new(),
            max_age: tunable!("ENOMOTO_T_MIP_LIT_CONFLICT_AGE", 1000u32, u32),
            agefit: agefit().then(|| AgeFit::new(tunable!("ENOMOTO_T_MIP_LIT_CONFLICT_AGE", 1000u32, u32))),
            removed: 0,
            free: Vec::new(),
            imported: Vec::new(),
            unshared: Vec::new(),
            used_buf: Vec::new(),
            stats: [[0; 4]; 2],
            pending_meta: None,
            deep: Vec::new(),
            calls: 0,
            wmode: super::lcg1('w') || (tpool() && !tpool_c()),
            watches: if super::lcg1('w') || tpool() { vec![Vec::new(); 2 * n] } else { Vec::new() },
            slot_w: Vec::new(),
            lbdmode: super::lcg1('b') || tpool(),
            lbd: Vec::new(),
            last_slot: usize::MAX,
            mark_dive: false,
            dive_slot: Vec::new(),
            dive_stats: [0; 3],
            mark_lcg: false,
            lcg_slot: Vec::new(),
            mark_heur: false,
            heur_slot: Vec::new(),
            heur_stats: [0; 3],
            lp_slot: Vec::new(),
            lp_stats: [0; 3],
            grp_on: false,
            grp_org: 0,
            grp_slot: Vec::new(),
            grp: Vec::new(),
            lcg_stats: [0; 3],
            lcg_tlog: Vec::new(),
            lcg_tlog_on: false,
            lcg_used: Vec::new(),
            lcg_used_n: 0,
            mark_img: false,
            img_slot: Vec::new(),
            mark_node: false,
            node_slot: Vec::new(),
            mark_carry: false,
            carry_slot: Vec::new(),
            carry_stats: [0; 2],
            node_stats: [0; 2],
            img_stats: [0; 2],
            uses: Vec::new(),
            simp_search: 0.0,
            simp_track: None,
            last_conflict: None,
            flat_j: Vec::new(),
            flat_v: Vec::new(),
            span: Vec::new(),
            open2: Vec::new(),
            flat_on: super::solver::treefast('c'),
            seq: 0,
            slot_seq: Vec::new(),
            slot_u: Vec::new(),
        }
    }

    /// 試作 `ENOMOTO_MIP_LCGSHARE` の `c`: 通し番号 `after` より後に足して今も生きている衝突 (LCG の探索役から入れたもの (`lcg_slot`) は除く:
    /// 探索役が自分で学んだ節を返さない) と、今の通し番号。番号の順
    pub fn since(&self, after: u64) -> (Vec<Vec<Lit>>, u64) {
        let mut v: Vec<(u64, &Vec<Lit>)> = (0..self.slots.len())
            .filter(|&s| self.slot_seq.get(s).is_some_and(|&q| q > after) && !self.lcg_slot.get(s).copied().unwrap_or(false))
            .filter_map(|s| self.slots[s].as_ref().map(|c| (self.slot_seq[s], c)))
            .collect();
        v.sort_by_key(|x| x.0);
        (v.into_iter().map(|(_, c)| c.clone()).collect(), self.seq)
    }

    /// 試作 `ENOMOTO_MIP_LCGSHARE` の `c`: ほかから受け取った衝突 `lits` (大域的に正しいもの) を、取り込みの印を付けて足す (見張りの形の
    /// プールで使う)。見張りは今の定義域 `dom` で成り立たない文字を先に、足りなければ成り立つ文字のうち最後に成り立ったものを選ぶ。
    /// 成り立つ文字を見張れば、記録の始めから伝播を流し直したときに調べられる (呼び手が流し直す)。LBD は長さのまま (解析の段がないので)。
    /// 足したら真 (同じ衝突があれば偽)
    pub fn add_import(&mut self, p: &MipProblem, dom: &Domain, lits: &[Lit]) -> bool {
        if !self.add(lits, true) {
            return false;
        }
        self.rewatch_last_import(p, dom);
        true
    }

    /// 最後に足した衝突の見張る文字を、定義域 `dom` で成り立たない文字から選び直す ([`Self::add_import`] と同じ選び方。
    /// 試作 `ENOMOTO_MIP_TPOOL` では、木に入れる LCG の節にも使う: 木の今の定義域は節を学んだ所と関係ないので、最後に変わった文字を見張る形は合わない)
    pub fn rewatch_last_import(&mut self, p: &MipProblem, dom: &Domain) {
        let s = self.last_slot;
        if !self.wmode {
            return;
        }
        let Some(c) = self.slots.get(s).and_then(|c| c.as_ref()) else { return };
        if c.len() < 2 {
            return;
        }
        let hold: Vec<bool> = c.iter().map(|l| holds(p, dom, l)).collect();
        // 成り立たない文字が 2 つ以上なら、その最初の 2 つ。足りなければ、成り立つ文字は最後に成り立った変更の位置の大きい順 (記録をたどるので、要るときだけ)
        let mut idx: Vec<usize> = (0..c.len()).filter(|&t| !hold[t]).collect();
        if idx.len() < 2 {
            let pl = dom.lit_pos_levels(c);
            let mut h: Vec<usize> = (0..c.len()).filter(|&t| hold[t]).collect();
            h.sort_by_key(|&t| std::cmp::Reverse(pl[t].0.map_or(0, |k| k + 1)));
            idx.extend(h);
        }
        let neww = [idx[0] as u32, idx[1] as u32];
        let old = self.slot_w[s];
        let oldkeys = [Self::wkey(&c[old[0] as usize]), Self::wkey(&c[old[1] as usize])];
        for &t in &neww {
            let k = Self::wkey(&c[t as usize]);
            if !oldkeys.contains(&k) {
                self.watches[k].push(s as u32);
            }
        }
        self.slot_w[s] = neww;
    }

    /// 試作 `ENOMOTO_MIP_TPOOL`: 最後に足した衝突の LBD を置く (LCG の側で学んだときの値)
    pub fn set_last_lbd(&mut self, lbd: u32) {
        if let Some(x) = self.lbd.get_mut(self.last_slot) {
            *x = lbd.max(1);
        }
    }

    /// 試作 `ENOMOTO_MIP_TPOOL`: 部分 `part` の生きた衝突を数え直し、上限に届いていれば順位 (使われた回数 + 1) / LBD の悪い方から半分を捨てる
    /// (同じ順位は年齢の大きい方から。残りの使われた回数は 0 に戻す)
    fn reduce_part(&mut self, part: u8) {
        let count = |me: &Self, q: u8| (0..me.slots.len()).filter(|&s| me.slots[s].is_some() && me.part_slot.get(s).copied().unwrap_or(0) == q).count();
        self.part_n = [count(self, 0), count(self, 1)];
        if self.part_n[part as usize] < self.cap {
            return;
        }
        let mut live: Vec<usize> = (0..self.slots.len()).filter(|&s| self.slots[s].is_some() && self.part_slot.get(s).copied().unwrap_or(0) == part).collect();
        let rank = |s: usize| -> f64 { (f64::from(self.uses.get(s).copied().unwrap_or(0)) + 1.0) / f64::from(self.lbd[s].max(1)) };
        live.sort_by(|&a, &b| rank(a).total_cmp(&rank(b)).then(self.ages[b].cmp(&self.ages[a])).then(a.cmp(&b)));
        let k = live.len() / 2;
        for &s in &live[..k] {
            if let Some(old) = self.slots[s].take() {
                self.live_lits -= old.len();
                if let Some(m) = self.rm_why.as_mut() { m.insert(self.slot_key[s], 1); }
                self.keys.remove(&self.slot_key[s]);
                self.deep_remove(s, true, self.slot_key[s]);
                self.removed += 1;
                self.free.push(s);
            }
        }
        for &s in &live[k..] {
            if let Some(u) = self.uses.get_mut(s) {
                *u = 0;
            }
        }
        self.part_reduced[part as usize] += k as u64;
        self.part_n[part as usize] -= k;
    }

    /// 試作 `ENOMOTO_MIP_LCGSHARE`: 取り込んだ衝突が [矛盾 (刈った), 境界を締めた] に使われた回数 (診断)
    pub fn imported_uses(&self) -> [u64; 2] {
        [self.stats[1][1], self.stats[1][2]]
    }

    /// `ENOMOTO_MIP_TREEFAST` の `c`: 枠 `slot` の節 `l` を平たい写しの後ろに書き、多すぎれば生きている節だけで作り直す
    fn flat_put(&mut self, slot: usize) {
        if self.span.len() < self.slots.len() {
            self.span.resize(self.slots.len(), (0, 0));
            self.open2.resize(self.slots.len(), OpenPair::NONE);
        }
        if self.flat_j.len() > 2 * self.live_lits + 1024 {
            self.flat_j.clear();
            self.flat_v.clear();
            for s in 0..self.slots.len() {
                if s == slot {
                    continue;
                }
                if let Some(c) = &self.slots[s] {
                    self.span[s] = (self.flat_j.len() as u32, c.len() as u32);
                    for &(j, up, v) in c {
                        self.flat_j.push(2 * j as u32 + u32::from(up));
                        self.flat_v.push(v);
                    }
                }
            }
        }
        let c = self.slots[slot].as_ref().unwrap();
        self.open2[slot] = OpenPair::NONE;
        self.span[slot] = (self.flat_j.len() as u32, c.len() as u32);
        for &(j, up, v) in c {
            self.flat_j.push(2 * j as u32 + u32::from(up));
            self.flat_v.push(v);
        }
    }

    /// 見張り (`w`) と LBD (`b`) を環境変数によらず選んで作る (試作 `ENOMOTO_MIP_LCG2` の探索役の中の学んだ節)
    /// 診断 `ENOMOTO_MIP_LCGWASTE`: 同じ衝突 (鍵が同じもの) が生きているか
    pub fn contains(&self, lits: &[Lit]) -> bool {
        !lits.is_empty() && self.keys.contains(&clause_key(lits))
    }

    /// 診断 `ENOMOTO_MIP_LCGWASTE`: 枠の数の上限
    pub fn cap(&self) -> usize {
        self.cap
    }

    /// 診断 `ENOMOTO_MIP_LCGWASTE`: 年齢の上限を置き直す (`u32::MAX` で年齢では消さない)
    pub fn set_max_age(&mut self, a: u32) {
        self.max_age = a;
        self.agefit = None;
    }

    pub fn new_with(n: usize, cap: usize, wmode: bool, lbdmode: bool) -> Self {
        let mut s = Self::new(n, cap);
        s.wmode = wmode;
        s.lbdmode = lbdmode;
        s.part_mode = false;
        s.watches = if wmode { vec![Vec::new(); 2 * n] } else { Vec::new() };
        s
    }

    /// (列, 側) の見張りの表の番号
    #[inline]
    /// 列の数を `n` に増やす (列を後ろに足した問題で使い続ける。core の段 0 の [`super::lcg::Engine::rebuild`])
    pub fn grow(&mut self, n: usize) {
        if self.col_index.len() < n {
            self.col_index.resize(n, Vec::new());
        }
        if !self.watches.is_empty() && self.watches.len() < 2 * n {
            self.watches.resize(2 * n, Vec::new());
        }
    }

    fn wkey(&(j, upper, _): &Lit) -> usize {
        2 * j + usize::from(upper)
    }

    /// 試作 `ENOMOTO_MIP_LCG1` の `b`: 枠が埋まったとき、LBD の大きい (同じなら年齢の大きい) 半分を捨てて空ける (Glucose の reduceDB)
    fn reduce_by_lbd(&mut self) {
        let mut live: Vec<usize> = (0..self.slots.len()).filter(|&s| self.slots[s].is_some()).collect();
        live.sort_by(|&a, &b| (self.lbd[b], self.ages[b]).cmp(&(self.lbd[a], self.ages[a])));
        let k = live.len() / 2;
        for &s in &live[..k] {
            if let Some(old) = self.slots[s].take() {
                self.live_lits -= old.len();
                if let Some(m) = self.rm_why.as_mut() { m.insert(self.slot_key[s], 2); }
                self.keys.remove(&self.slot_key[s]);
                self.deep_remove(s, true, self.slot_key[s]);
                self.removed += 1;
                self.free.push(s);
            }
        }
    }

    /// 試作 `ENOMOTO_MIP_LCGX` の `c` (Exact の学んだ制約の削除の、定数を置かない形。analysis/lcg_20261202 12 節): 順位
    /// (使われた回数 + 1) / LBD の悪い方から半分を捨て、残りの回数を 0 に戻す (前の削除からの活動度)。LCG の探索役が再スタートごとに呼ぶ
    /// ので、残す本数は再スタートの間隔 (Luby 列 × 100 衝突) とともに伸びる。同じ順位は古い方 (年齢の大きい方) から捨てる
    pub fn reduce_rank(&mut self) {
        let mut live: Vec<usize> = (0..self.slots.len()).filter(|&s| self.slots[s].is_some()).collect();
        let rank = |s: usize| -> f64 { (f64::from(self.uses.get(s).copied().unwrap_or(0)) + 1.0) / f64::from(self.lbd[s].max(1)) };
        live.sort_by(|&a, &b| rank(a).total_cmp(&rank(b)).then(self.ages[b].cmp(&self.ages[a])));
        let k = live.len() / 2;
        for &s in &live[..k] {
            if let Some(old) = self.slots[s].take() {
                self.live_lits -= old.len();
                if let Some(m) = self.rm_why.as_mut() { m.insert(self.slot_key[s], 3); }
                self.keys.remove(&self.slot_key[s]);
                self.deep_remove(s, true, self.slot_key[s]);
                self.removed += 1;
                self.free.push(s);
            }
        }
        for u in self.uses.iter_mut() {
            *u = 0;
        }
    }

    /// 試作 `ENOMOTO_MIP_HEURCL`: 最後に [`Self::add`] した衝突の知識の印 `u` (無限なら Global) を置く
    pub fn set_last_u(&mut self, u: f64) {
        if let Some(x) = self.slot_u.get_mut(self.last_slot) {
            *x = u;
        }
    }

    /// 診断 `ENOMOTO_MIP_LRNDIAG` ([`super::lrncut`]): 生きている衝突と、その知識の印 `u` (無限なら Global、有限なら Below(u)、NaN は印なし)
    pub fn live_tagged(&self) -> Vec<(&Vec<Lit>, f64)> {
        (0..self.slots.len()).filter_map(|s| self.slots[s].as_ref().map(|c| (c, self.slot_u.get(s).copied().unwrap_or(f64::NAN)))).collect()
    }

    /// 足した衝突の通し番号 (今まで足した本数)
    pub fn seq(&self) -> u64 {
        self.seq
    }

    /// 試作 `ENOMOTO_MIP_HEURCL`: 解探しに渡す衝突 (文字, LBD)。`global_only` なら印が Global (`u` が無限) の節だけ。
    /// 候補を [`Self::reduce_rank`] と同じ順位 ((使われた回数 + 1) / LBD、同じ順位は新しい方を上) で並べ、reduce_rank が残す側の半分
    /// (切り上げ) だけを返す (新しい閾値は置かない)
    /// `extra` (呼び手の節と順位、溜めの外の節。前処理の LCG の節) も同じ並べに混ぜる
    pub fn heur_select(&self, global_only: bool, extra: &[(Vec<Lit>, f64)]) -> Vec<(Vec<Lit>, u32)> {
        let live: Vec<usize> = (0..self.slots.len())
            .filter(|&s| self.slots[s].is_some() && (!global_only || self.slot_u.get(s).is_some_and(|&u| u == f64::INFINITY)))
            .collect();
        let rank = |s: usize| -> f64 { (f64::from(self.uses.get(s).copied().unwrap_or(0)) + 1.0) / f64::from(self.lbd.get(s).copied().unwrap_or(1).max(1)) };
        // (順位, 年齢, 溜めの枠 または usize::MAX − 混ぜた節の番号)
        let mut cand: Vec<(f64, u32, usize)> = live.iter().map(|&s| (rank(s), self.ages[s], s)).collect();
        cand.extend(extra.iter().enumerate().filter(|(_, (c, _))| !self.contains(c)).map(|(i, (_, r))| (*r, 0, usize::MAX - i)));
        cand.sort_by(|a, b| b.0.total_cmp(&a.0).then(a.1.cmp(&b.1)).then(a.2.cmp(&b.2)));
        cand.truncate(cand.len().div_ceil(2));
        cand.into_iter()
            .filter_map(|(_, _, s)| if s < self.slots.len() { self.slots[s].as_ref().map(|c| (c.clone(), self.lbd[s])) } else { extra.get(usize::MAX - s).map(|(c, _)| (c.clone(), c.len() as u32)) })
            .collect()
    }

    /// 最後に [`Self::add`] した衝突の文字 (並べ替えた後の順)
    pub fn last_lits(&self) -> Option<&[Lit]> {
        self.slots.get(self.last_slot).and_then(|c| c.as_deref())
    }

    /// 試作 `ENOMOTO_MIP_LCG1` の `w`・`b`: 最後に足した衝突の、文字ごとの (最後の変更の位置, 決定の段) ([`super::domain::Domain::lit_pos_levels`]、
    /// [`Self::last_lits`] の順) から、見張る文字を最後に変わった 2 つにし (後戻りで最初に成り立たなくなる)、LBD (0 でない段の種類の数、最小 1) を置く
    pub fn rewatch_last(&mut self, pl: &[(Option<usize>, u32)]) {
        let s = self.last_slot;
        let Some(c) = self.slots.get(s).and_then(|c| c.as_ref()) else { return };
        if pl.len() != c.len() {
            return;
        }
        // `ENOMOTO_MIP_DET1T` の `k` (既定) (LCGBANK の LCG の間だけ): 並べる文字の数
        crate::ticks::lcg_count(3, c.len() as u64);
        if self.lbdmode || fixsort('b') {
            let mut lv: Vec<u32> = pl.iter().map(|&(_, l)| l).filter(|&l| l > 0).collect();
            lv.sort_unstable();
            lv.dedup();
            self.lbd[s] = lv.len().max(1) as u32;
        }
        if self.wmode && c.len() > 1 {
            let mut idx: Vec<usize> = (0..c.len()).collect();
            idx.sort_by_key(|&t| std::cmp::Reverse(pl[t].0.map_or(0, |k| k + 1)));
            let neww = [idx[0] as u32, idx[1] as u32];
            let old = self.slot_w[s];
            let oldkeys = [Self::wkey(&c[old[0] as usize]), Self::wkey(&c[old[1] as usize])];
            for &t in &neww {
                let k = Self::wkey(&c[t as usize]);
                if !oldkeys.contains(&k) {
                    self.watches[k].push(s as u32);
                }
            }
            self.slot_w[s] = neww;
        }
    }


    /// 診断: 枠 `s` の衝突を捨てる (`aged` なら年齢で、そうでなければ上書きで)
    fn deep_remove(&self, s: usize, aged: bool, key: u64) {
        if !deep_on() || s >= self.deep.len() {
            return;
        }
        let d = self.deep[s];
        let mut g = DEEP.lock().unwrap();
        g.add(&d.bins, if aged { 4 } else { 6 }, 1);
        if d.used {
            g.add(&d.bins, if aged { 5 } else { 7 }, 1);
        }
        g.add(&d.bins, 8, self.calls - d.born);
        if aged {
            g.removed_keys.get_or_insert_with(Default::default).insert(key, d.used);
        }
    }

    /// 診断: 枠 `s` の衝突が使われた (`prune` なら矛盾、そうでなければ締め付け)。年齢はリセットする前の値
    fn deep_use(&mut self, s: usize, prune: bool, age: u32) {
        if !deep_on() || s >= self.deep.len() {
            return;
        }
        let d = &mut self.deep[s];
        let mut g = DEEP.lock().unwrap();
        g.add(&d.bins, if prune { 3 } else { 2 }, 1);
        conflev_add(d.lev, if prune { 6 } else { 7 }, 1);
        if !d.used {
            d.used = true;
            g.add(&d.bins, 1, 1);
            g.add(&d.bins, 9, self.calls - d.born);
        }
        let b = if age == 0 { 0 } else { (32 - age.leading_zeros() as usize).min(11) };
        g.age_hist[b] += 1;
    }

    /// 残っている衝突 (試作 `ENOMOTO_MIP_LCG1` の `k` で再スタートへ持ち越す)
    /// 生きている衝突と順位 ((使われた回数 + 1) / LBD、[`Self::reduce_rank`] と同じ)。試作 `ENOMOTO_MIP_PRELCG` の `S` が渡す順に使う
    pub fn live_ranked(&self) -> Vec<(&Vec<Lit>, f64)> {
        (0..self.slots.len())
            .filter_map(|s| self.slots[s].as_ref().map(|c| (c, (f64::from(self.uses.get(s).copied().unwrap_or(0)) + 1.0) / f64::from(self.lbd.get(s).copied().unwrap_or(c.len() as u32).max(1)))))
            .collect()
    }

    pub fn live(&self) -> impl Iterator<Item = &Vec<Lit>> + '_ {
        self.slots.iter().flatten()
    }

    /// 試作 `ENOMOTO_MIP_CLSIMP` ([`super::clause_simp`]): 生きている衝突と、使われた回数・LBD
    pub fn live_meta(&self) -> Vec<(Vec<Lit>, u32, u32)> {
        (0..self.slots.len())
            .filter_map(|s| self.slots[s].as_ref().map(|c| (c.clone(), self.uses.get(s).copied().unwrap_or(0), self.lbd.get(s).copied().unwrap_or(c.len() as u32).max(1))))
            .collect()
    }

    /// 試作 `ENOMOTO_MIP_CLSIMP`: 同じ形 (上限・見張り・LBD の扱い・年齢の上限) の新しい溜めに、`clauses` (衝突, LBD) だけを入れて返す
    pub fn rebuilt(&self, n: usize, clauses: &[(Vec<Lit>, u32)]) -> Self {
        let mut q = Self::new_with(n, self.cap, self.wmode, self.lbdmode);
        q.max_age = self.max_age;
        q.rm_why = self.rm_why.clone();
        for (c, lbd) in clauses {
            if !c.is_empty() && q.add(c, false) {
                q.set_last_lbd(*lbd);
            }
        }
        q
    }

    /// 試作 `ENOMOTO_MIP_DIVENOGOOD`: 生きている衝突のうちダイビングで学んだものの数
    pub fn live_dive(&self) -> usize {
        self.slots.iter().enumerate().filter(|(s, c)| c.is_some() && self.dive_slot.get(*s).copied().unwrap_or(false)).count()
    }

    /// 診断 `ENOMOTO_MIP_LCGMEM` (analysis/lcg_20261202 34 節): [生きた衝突の本数, 文字の数, 確保しているバイトの見積もり
    /// (枠の文字の列・列の索引・見張り・鍵の表・枠ごとの表の容量の和)]
    pub fn mem_stats(&self) -> [u64; 3] {
        let lit = std::mem::size_of::<Lit>();
        let mut b = self.slots.capacity() * std::mem::size_of::<Option<Vec<Lit>>>();
        let (mut n, mut l) = (0u64, 0u64);
        for c in self.slots.iter().flatten() {
            n += 1;
            l += c.len() as u64;
            b += c.capacity() * lit;
        }
        b += self.col_index.iter().map(|v| v.capacity() * 4 + 24).sum::<usize>();
        b += self.watches.iter().map(|v| v.capacity() * 4 + 24).sum::<usize>();
        b += self.keys.capacity() * 16;
        b += self.used_buf.iter().map(|v| v.capacity() * lit + 24).sum::<usize>();
        b += (self.slot_key.capacity() + self.seen.capacity() * 4 / 8 + self.ages.capacity() * 4 / 8 + self.lbd.capacity() * 4 / 8) * 8;
        b += self.deep.capacity() * std::mem::size_of::<SlotDeep>() + self.free.capacity() * 8 + self.slot_w.capacity() * 8;
        [n, l, b as u64]
    }

    pub fn len(&self) -> usize {
        self.slots.iter().filter(|s| s.is_some()).count()
    }

    /// 使われた、まだ知らせていない自前の衝突を取り出す。
    pub fn take_used_unshared(&mut self) -> Vec<Vec<Lit>> {
        std::mem::take(&mut self.used_buf)
    }

    /// 診断用: 残っている衝突の数 ([自前, 取り込み])。
    pub fn live_by_origin(&self) -> [usize; 2] {
        let mut n = [0; 2];
        for (s, c) in self.slots.iter().enumerate() {
            if c.is_some() {
                n[self.imported[s] as usize] += 1;
            }
        }
        n
    }

    /// 衝突を加える (同じものがあれば加えずに偽)。`imported` はほかのスレッドから取り込んだものか (診断用)。
    pub fn add(&mut self, lits: &[Lit], imported: bool) -> bool {
        if lits.is_empty() {
            return false;
        }
        // `ENOMOTO_MIP_DET1T` の `k` (既定) (LCGBANK の LCG の間だけ): 整列・重複の確かめ・見張りの付け直しを節の長さで数える
        crate::ticks::lcg_count(2, lits.len() as u64 + 1);
        let mut l: Vec<Lit> = lits.to_vec();
        l.sort_by(|a, b| (a.0, a.1).cmp(&(b.0, b.1)).then(a.2.total_cmp(&b.2)));
        use std::hash::{Hash, Hasher};
        let mut hs = std::collections::hash_map::DefaultHasher::new();
        for &(j, u, v) in &l {
            (j, u, v.to_bits()).hash(&mut hs);
        }
        let key = hs.finish();
        if !self.keys.insert(key) {
            return false;
        }
        // 試作 `ENOMOTO_MIP_TPOOL`: 部分ごとの上限に届いたら、その部分だけ順位で半分捨てる (上書きしない)
        let part = u8::from(self.mark_lcg);
        if self.lbdmode && !self.part_mode {
            let live = self.slots.len() - self.free.len();
            super::dyncount_branch::rec_main(super::dyncount_branch::K::PoolCap, live >= self.cap / 2, live >= self.cap);
        }
        if self.part_mode {
            if self.part_n[part as usize] >= self.cap {
                self.reduce_part(part);
            }
            self.part_n[part as usize] += 1;
        } else if self.lbdmode && self.free.is_empty() && self.slots.len() >= self.cap {
            self.reduce_by_lbd();
        }
        let slot = if let Some(f) = self.free.pop() {
            f
        } else if self.slots.len() < self.cap || self.part_mode {
            crate::noconst::see_pool(0, self.slots.len() + 1);
            self.slots.push(None);
            self.slot_key.push(0);
            self.seen.push(0);
            self.ages.push(0);
            self.imported.push(false);
            self.unshared.push(false);
            self.slot_w.push([0, 0]);
            self.lbd.push(0);
            self.slots.len() - 1
        } else {
            let s = self.next % self.cap;
            self.next += 1;
            if let Some(old) = self.slots[s].take() {
                self.overwritten += 1;
                self.live_lits -= old.len();
                if let Some(m) = self.rm_why.as_mut() { m.insert(self.slot_key[s], 4); }
                self.keys.remove(&self.slot_key[s]);
                self.deep_remove(s, false, self.slot_key[s]);
            }
            s
        };
        let meta = self.pending_meta.take();
        if deep_on() {
            let m = meta.unwrap_or([0, 3, 0, 0, 0, 0]);
            let lev = match m[0] {
                0..=5 => m[0] as u8,
                6..=10 => 6,
                _ => 7,
            };
            let rs = u8::from(m[3] > 0) + 2 * u8::from(m[4] > 0);
            let bins = [len_bin(l.len()) as u8, lev, m[1].min(3) as u8, rs];
            if self.deep.len() < self.slots.len() {
                self.deep.resize(self.slots.len(), SlotDeep::default());
            }
            let tag = [conflev_epoch(), conflev_bin(m[0]), conflev_bin(m[5])];
            conflev_add(tag, 3, 1);
            self.deep[slot] = SlotDeep { bins, lev: tag, used: false, born: self.calls };
            let mut g = DEEP.lock().unwrap();
            g.add(&bins, 0, 1);
            if let Some(u) = g.removed_keys.as_mut().and_then(|m| m.remove(&key)) {
                g.relearn[0] += 1;
                g.relearn[1] += u64::from(u);
            }
        }
        for &(j, u, _) in &l {
            self.col_index[j].push(((slot as u32) << 1) | u as u32);
        }
        self.index_len += l.len();
        self.live_lits += l.len();
        self.slot_key[slot] = key;
        if self.wmode {
            let w1 = u32::from(l.len() > 1);
            self.slot_w[slot] = [0, w1];
            self.watches[Self::wkey(&l[0])].push(slot as u32);
            if w1 == 1 && Self::wkey(&l[1]) != Self::wkey(&l[0]) {
                self.watches[Self::wkey(&l[1])].push(slot as u32);
            }
        }
        self.lbd[slot] = l.len() as u32;
        self.last_slot = slot;
        self.slots[slot] = Some(l);
        self.seq += 1;
        if self.slot_seq.len() < self.slots.len() {
            self.slot_seq.resize(self.slots.len(), 0);
        }
        self.slot_seq[slot] = self.seq;
        if self.slot_u.len() < self.slots.len() {
            self.slot_u.resize(self.slots.len(), f64::NAN);
        }
        self.slot_u[slot] = f64::NAN;
        if self.flat_on {
            self.flat_put(slot);
        }
        self.ages[slot] = 0;
        self.imported[slot] = imported;
        if self.dive_slot.len() < self.slots.len() {
            self.dive_slot.resize(self.slots.len(), false);
        }
        self.dive_slot[slot] = self.mark_dive;
        if self.lcg_slot.len() < self.slots.len() {
            self.lcg_slot.resize(self.slots.len(), false);
        }
        self.lcg_slot[slot] = self.mark_lcg;
        if self.heur_slot.len() < self.slots.len() {
            self.heur_slot.resize(self.slots.len(), false);
        }
        self.heur_slot[slot] = self.mark_heur;
        self.heur_stats[2] += u64::from(self.mark_heur);
        if super::lcglparm::on() {
            if self.lp_slot.len() < self.slots.len() {
                self.lp_slot.resize(self.slots.len(), false);
            }
            let lp = self.mark_lcg && self.slots[slot].as_ref().is_some_and(|c| super::lcglparm::is_lp_clause(c));
            self.lp_slot[slot] = lp;
            self.lp_stats[2] += u64::from(lp);
        }
        if self.grp_slot.len() < self.slots.len() {
            self.grp_slot.resize(self.slots.len(), 0);
        }
        self.grp_slot[slot] = 0;
        if self.grp_on {
            let org = if self.mark_heur { super::clauselen::ORG_HEUR } else if self.mark_lcg { super::clauselen::ORG_LCG } else { self.grp_org as usize };
            let n = self.slots[slot].as_ref().map_or(0, |c| c.len());
            let g = super::clauselen::grp(org, n);
            if self.grp.len() < super::clauselen::NGRP {
                self.grp.resize(super::clauselen::NGRP, [0; 4]);
            }
            self.grp[g][0] += 1;
            self.grp[g][1] += n as u64;
            self.grp_slot[slot] = g as u8 + 1;
        }
        if self.part_slot.len() < self.slots.len() {
            self.part_slot.resize(self.slots.len(), 0);
        }
        self.part_slot[slot] = part;
        if self.lcg_used.len() < self.slots.len() {
            self.lcg_used.resize(self.slots.len(), false);
        }
        self.lcg_used[slot] = false;
        if self.img_slot.len() < self.slots.len() {
            self.img_slot.resize(self.slots.len(), 0);
        }
        self.img_slot[slot] = u8::from(self.mark_img);
        self.img_stats[0] += u64::from(self.mark_img);
        if self.node_slot.len() < self.slots.len() {
            self.node_slot.resize(self.slots.len(), 0);
        }
        self.node_slot[slot] = u8::from(self.mark_node);
        self.node_stats[0] += u64::from(self.mark_node);
        if self.carry_slot.len() < self.slots.len() {
            self.carry_slot.resize(self.slots.len(), 0);
        }
        self.carry_slot[slot] = u8::from(self.mark_carry);
        self.carry_stats[0] += u64::from(self.mark_carry);
        if self.uses.len() < self.slots.len() {
            self.uses.resize(self.slots.len(), 0);
        }
        self.uses[slot] = 0;
        self.lcg_stats[2] += u64::from(self.mark_lcg);
        self.dive_stats[2] += u64::from(self.mark_dive);
        dng_add(1, u64::from(self.mark_dive));
        self.unshared[slot] = !imported && env_str!("ENOMOTO_MIP_TREE_SHARE_LITS_AT_ONCE").is_none();
        self.dirty = true;
        // 古い索引の項目が増えたら作り直す
        if self.index_len > 4 * self.live_lits + 1000 {
            for v in self.col_index.iter_mut() {
                v.clear();
            }
            self.index_len = 0;
            for (s, c) in self.slots.iter().enumerate() {
                if let Some(c) = c {
                    for &(j, u, _) in c {
                        self.col_index[j].push(((s as u32) << 1) | u as u32);
                    }
                    self.index_len += c.len();
                }
            }
        }
        true
    }

    /// 試作 `ENOMOTO_MIP_TC` の `l` (treeclose 9.58 節): 全部の衝突を定義域 `dom` (大域的な境界の写し) で 1 巡見る。全部のリテラルが
    /// 成り立つ衝突があれば `Err`、1 つだけ成り立たないものは、その否定を `out` に足す (年齢・統計は変えない)
    pub fn scan_global(&self, p: &MipProblem, dom: &Domain, out: &mut Vec<(usize, bool, f64)>) -> Result<(), ()> {
        for c in self.slots.iter().flatten() {
            let mut open: Option<&Lit> = None;
            let mut nopen = 0;
            for lit in c {
                if !holds(p, dom, lit) {
                    nopen += 1;
                    if nopen > 1 {
                        break;
                    }
                    open = Some(lit);
                }
            }
            match (nopen, open) {
                (0, _) => return Err(()),
                (1, Some(&(k, upper, v))) => {
                    let int = p.is_int[k];
                    if upper {
                        out.push((k, false, if int { v.floor() + 1.0 } else { v }));
                    } else {
                        out.push((k, true, if int { v.ceil() - 1.0 } else { v }));
                    }
                }
                _ => {}
            }
        }
        Ok(())
    }

    /// 試作 `ENOMOTO_MIP_CONFCUT` (analysis/confcut_20261124): 全てのリテラルが 0-1 列 (整数で大域的な境界が [0, 1]) の `x >= 1`・`x <= 0` で
    /// ある衝突を線形の不等式 Σ_{x>=1} x − Σ_{x<=0} x <= k − 1 − (x<=0 の数) (各リテラルの真の度合い x・1 − x の和 <= k − 1) にし、
    /// 点 `x` が破るもの (破れ > 1e-6 (1 + |右辺|)) を (係数 (列の昇順), 右辺) で `out` に足す。0-1 でない列・大域的に固定された列を
    /// 含む衝突は飛ばす (一般整数・連続のリテラルは線形にすると弱いか、1 つまでしか書けない: [`super::solver`] の `add_conflict_lits`)。
    /// 年齢・統計は変えない
    pub fn violated_binary_rows(&self, p: &MipProblem, glo: &[f64], gup: &[f64], x: &[f64], out: &mut Vec<(Vec<(usize, f64)>, f64)>) {
        'c: for c in self.slots.iter().flatten() {
            let (mut act, mut rhs) = (0.0, c.len() as f64 - 1.0);
            for &(j, upper, v) in c {
                if !p.is_int[j] || glo[j] != 0.0 || gup[j] != 1.0 {
                    continue 'c;
                }
                if !upper && v == 1.0 {
                    act += x[j];
                } else if upper && v == 0.0 {
                    act -= x[j];
                    rhs -= 1.0;
                } else {
                    continue 'c;
                }
            }
            if act - rhs <= 1e-6 * (1.0 + rhs.abs()) {
                continue;
            }
            // リテラルは列・向きの順に並べてある (`add`)。同じ列の両側 (それ自体で矛盾) は使わない
            if c.windows(2).any(|w| w[0].0 == w[1].0) {
                continue;
            }
            out.push((c.iter().map(|&(j, upper, _)| (j, if upper { -1.0 } else { 1.0 })).collect(), rhs));
        }
    }

    /// 診断 (`ENOMOTO_MIP_CONFCUT_DIAG`): 残っている衝突の数と、そのうち全てのリテラルが 0-1 列 (大域的な境界 [0, 1]) のものの数
    pub fn count_binary(&self, p: &MipProblem, glo: &[f64], gup: &[f64]) -> (usize, usize) {
        let live: Vec<&Vec<Lit>> = self.slots.iter().flatten().collect();
        let bin = live.iter().filter(|c| c.iter().all(|&(j, _, _)| p.is_int[j] && glo[j] == 0.0 && gup[j] == 1.0)).count();
        (live.len(), bin)
    }

    /// 定義域の記録の位置 `start` より後に境界が変わった列を含む衝突で伝播する (固定点まで、各回の後に行の伝播も)。
    /// 矛盾なら `Err`、そうでなければ締めた境界の数。
    pub fn propagate(&mut self, p: &MipProblem, dom: &mut Domain, start: usize) -> Result<usize, ()> {
        self.propagate_tag(p, dom, start, None)
    }

    /// [`Self::propagate`] と同じだが、`tagger` があれば境界を締める前に、締める根拠の衝突のリテラルを渡して呼ぶ
    /// (試作 `ENOMOTO_MIP_LIT_EXPLAIN`: 衝突を行にして変更の理由に付け、衝突解析で遡れるようにする)。
    pub fn propagate_tag(&mut self, p: &MipProblem, dom: &mut Domain, start: usize, tagger: Option<&mut dyn FnMut(&[Lit], &mut Domain)>) -> Result<usize, ()> {
        if self.live_lits == 0 {
            return Ok(0);
        }
        // 見張りの形の池 (LCG の探索役) は数えない (2026-12-23 に直した: 前は診断を入れると LCG の池まで列の索引の形で伝播し、道筋が変わっていた。
        // analysis/dynparam_20261223/conflevels.md)
        if deep_on() && !self.wmode {
            self.calls += 1;
            let t0 = std::time::Instant::now();
            let ex0 = self.stats[0][0] + self.stats[1][0];
            let live = self.slots.iter().filter(|s| s.is_some()).count() as u64;
            let r = self.propagate_inner(p, dom, start, tagger);
            let mut g = DEEP.lock().unwrap();
            g.prop[0] += 1;
            g.prop[1] += self.stats[0][0] + self.stats[1][0] - ex0;
            g.prop[2] += live;
            g.prop[3] += t0.elapsed().as_nanos() as u64;
            return r;
        }
        if self.wmode {
            let r = self.propagate_watch(p, dom, start, tagger);
            if r.is_ok() && tpoolchk() {
                self.full_check(p, dom);
            }
            return r;
        }
        // 診断 `ENOMOTO_MIP_NODEPROF` (analysis/effaudit_20261204): 調べた衝突の数と、呼んだときに残っていた衝突のリテラルの数
        if super::nodeprof::on() {
            let ex0 = self.stats[0][0] + self.stats[1][0];
            let live = self.live_lits as u64;
            let r = self.propagate_inner(p, dom, start, tagger);
            super::nodeprof::count("cl_chk", self.stats[0][0] + self.stats[1][0] - ex0);
            super::nodeprof::count("cl_live_lits", live);
            return r;
        }
        let r = self.propagate_inner(p, dom, start, tagger);
        if r.is_ok() && tpoolchk() {
            self.full_check(p, dom);
        }
        r
    }

    /// 診断 `ENOMOTO_MIP_TPOOLCHK` (analysis/tpool_20261207): 伝播が Ok で終わった後に生きた衝突を全部調べ、伝播が拾わなかった
    /// [調べた回数, 矛盾 (全部成り立つ), 締め (1 つだけ成り立たず、その否定がまだ課されていない), 調べた衝突の数] を数える
    fn full_check(&mut self, p: &MipProblem, dom: &Domain) {
        self.chk[0] += 1;
        for c in self.slots.iter().flatten() {
            self.chk[3] += 1;
            let mut open: Option<&Lit> = None;
            let mut n = 0;
            for lit in c {
                if !holds(p, dom, lit) {
                    n += 1;
                    if n > 1 {
                        break;
                    }
                    open = Some(lit);
                }
            }
            match (n, open) {
                (0, _) => self.chk[1] += 1,
                (1, Some(&(k, upper, v))) => {
                    let int = p.is_int[k];
                    let implied = if upper { dom.lo[k] >= if int { v.floor() + 1.0 } else { v } - 1e-9 } else { dom.up[k] <= if int { v.ceil() - 1.0 } else { v } + 1e-9 };
                    if !implied {
                        self.chk[2] += 1;
                    }
                }
                _ => {}
            }
        }
    }

    /// 診断 (ログ): 木の衝突の溜めの中身。生きた衝突の数・長さの平均・LBD の分布 (1, 2, 3-4, 5-8, 9-16, 17-)・使われた回数の分布 (0, 1, 2-3, 4-)、
    /// 部分ごとの数と半分捨てた数、年齢で捨てた数・上書きした数、`ENOMOTO_MIP_TPOOLCHK` の数
    pub fn diag_line(&self) -> String {
        let (mut n, mut l, mut lb, mut us) = (0u64, 0u64, [0u64; 6], [0u64; 4]);
        for (s, c) in self.slots.iter().enumerate() {
            let Some(c) = c else { continue };
            n += 1;
            l += c.len() as u64;
            let b = self.lbd.get(s).copied().unwrap_or(0);
            lb[match b { 0 | 1 => 0, 2 => 1, 3..=4 => 2, 5..=8 => 3, 9..=16 => 4, _ => 5 }] += 1;
            let u = self.uses.get(s).copied().unwrap_or(0);
            us[match u { 0 => 0, 1 => 1, 2..=3 => 2, _ => 3 }] += 1;
        }
        format!("live {n} len avg {:.1} lbd {lb:?} uses {us:?} part_n {:?} part_reduced {:?} aged_out {} overwritten {} chk {:?} watch_mode {}",
            l as f64 / n.max(1) as f64, self.part_n, self.part_reduced, self.removed, self.overwritten, self.chk, self.wmode)
    }

    /// 試作 `ENOMOTO_MIP_LCG1` の `w`: [`Self::propagate_inner`] と同じ働きを 2 watched literal で行う。変わった (列, 側) を見張る衝突だけを
    /// 見て、見張りの文字が成り立てば成り立たない別の文字に見張りを移す。移せなければ、もう一方の見張りが成り立てば矛盾、成り立たなければその
    /// 否定を課す。年齢は見張りを移した (使われなかった) ときに足す。締め付け・矛盾の後の扱い (統計・共有・行の伝播) は同じ
    /// `ENOMOTO_MIP_FIXSORT` の `b`: 締めの順で同じ (列, 側, 値) の節を並べる鍵 (LBD、切なら 0 で枠の番号の順のまま)
    fn lbd_key(&self, s: usize) -> u32 {
        if fixsort('b') { self.lbd.get(s).copied().unwrap_or(0) } else { 0 }
    }

    fn propagate_watch(&mut self, p: &MipProblem, dom: &mut Domain, start: usize, mut tagger: Option<&mut dyn FnMut(&[Lit], &mut Domain)>) -> Result<usize, ()> {
        self.last_conflict = None;
        let mut pos = start;
        let mut tightened = 0usize;
        for _ in 0..10 {
            let end = dom.stack_len();
            if pos >= end {
                break;
            }
            let changed: Vec<(usize, bool)> = dom.changes_since(pos).map(|(j, up, _)| (j, up)).collect();
            pos = end;
            let mut fixes: Vec<(usize, bool, f64, usize, usize)> = Vec::new();
            let mut fix_age: Vec<u32> = Vec::new();
            for (j, up) in changed {
                let key = 2 * j + usize::from(up);
                let mut i = 0usize;
                crate::ticks::add(crate::ticks::PROP, self.watches[key].len() as u64 + 1);
                while i < self.watches[key].len() {
                    let s = self.watches[key][i] as usize;
                    let Some(c) = self.slots[s].as_ref() else {
                        self.watches[key].swap_remove(i);
                        continue;
                    };
                    let [w0, w1] = self.slot_w[s];
                    // この (列, 側) を見張っている側 (古い項目なら外す)
                    let w = if Self::wkey(&c[w0 as usize]) == key {
                        0
                    } else if Self::wkey(&c[w1 as usize]) == key {
                        1
                    } else {
                        self.watches[key].swap_remove(i);
                        continue;
                    };
                    let (me, other) = if w == 0 { (w0 as usize, w1 as usize) } else { (w1 as usize, w0 as usize) };
                    let org = self.imported[s] as usize;
                    self.stats[org][0] += 1;
                    if self.grp_on {
                        let g = self.grp_slot.get(s).copied().unwrap_or(0);
                        if g > 0 {
                            self.grp[g as usize - 1][2] += 1;
                        }
                    }
                    if !holds(p, dom, &c[me]) {
                        i += 1;
                        continue;
                    }
                    // 成り立たない別の文字へ見張りを移す
                    let found = (0..c.len()).find(|&t| t != me && t != other && !holds(p, dom, &c[t]));
                    // `ENOMOTO_MIP_DET1T` の `k` (既定) (LCGBANK の LCG の間だけ): 節の中を調べた文字の数
                    crate::ticks::lcg_count(4, found.map_or(c.len(), |t| t + 1) as u64);
                    if let Some(t) = found {
                        let nk = Self::wkey(&c[t]);
                        self.slot_w[s][w] = t as u32;
                        if nk != key {
                            self.watches[nk].push(s as u32);
                            self.watches[key].swap_remove(i);
                        } else {
                            i += 1;
                        }
                        self.ages[s] += 1;
                        if self.ages[s] > self.max_age {
                            if let Some(old) = self.slots[s].take() {
                                self.live_lits -= old.len();
                                if let Some(m) = self.rm_why.as_mut() { m.insert(self.slot_key[s], 5); }
                                self.keys.remove(&self.slot_key[s]);
                                self.deep_remove(s, true, self.slot_key[s]);
                                self.removed += 1;
                                self.stats[org][3] += 1;
                                self.free.push(s);
                            }
                        }
                        continue;
                    }
                    let age = self.ages[s];
                    self.ages[s] = 0;
                    if other == me || holds(p, dom, &c[other]) {
                        // 全部成り立つ: 矛盾
                        self.last_conflict = Some(c.clone());
                        self.stats[org][1] += 1;
                        if self.dive_slot.get(s).copied().unwrap_or(false) { self.dive_stats[0] += 1; dng_add(5, 1); }
                        if self.heur_slot.get(s).copied().unwrap_or(false) { self.heur_stats[0] += 1; } if self.lp_slot.get(s).copied().unwrap_or(false) { self.lp_stats[0] += 1; } if self.lcg_slot.get(s).copied().unwrap_or(false) { self.lcg_stats[0] += 1; if !self.lcg_used.get(s).copied().unwrap_or(true) { self.lcg_used[s] = true; self.lcg_used_n += 1; } }
                        if self.grp_on { let g = self.grp_slot.get(s).copied().unwrap_or(0); if g > 0 { self.grp[g as usize - 1][3] += 1; } }
                    if self.img_slot.get(s) == Some(&1) { self.img_slot[s] = 2; self.img_stats[1] += 1; } if self.node_slot.get(s) == Some(&1) { self.node_slot[s] = 2; self.node_stats[1] += 1; } if self.carry_slot.get(s) == Some(&1) { self.carry_slot[s] = 2; self.carry_stats[1] += 1; }
                        if let Some(u) = self.uses.get_mut(s) { *u += 1; }
                        if self.unshared[s] {
                            self.unshared[s] = false;
                            self.used_buf.push(c.clone());
                        }
                        self.deep_use(s, true, age);
                        return Err(());
                    }
                    // もう一方の見張りだけが成り立たない: その否定を課す
                    let (k, upper, v) = c[other];
                    let int = p.is_int[k];
                    if upper {
                        fixes.push((k, false, if int { v.floor() + 1.0 } else { v }, org, s));
                    } else {
                        fixes.push((k, true, if int { v.ceil() - 1.0 } else { v }, org, s));
                    }
                    fix_age.push(age);
                    i += 1;
                }
            }
            if fixes.is_empty() {
                break;
            }
            // 診断 `ENOMOTO_MIP_TPOOL` の `o` (analysis/tpool_20261207): 締めを節の枠の番号の順に課す (列の索引の伝播に近い順)
            // `l`: 短い節の締めから課す (同じ境界を締める節が並べば短い節が理由になる。同じ長さは枠の番号の順)
            if tpool_o() || tpool_l() || tpool_s() {
                let mut ord: Vec<usize> = (0..fixes.len()).collect();
                if tpool_s() {
                    // `s`: 同じ (列, 側) の締めは強い方から (上限は小さい方、下限は大きい方)。弱い方は `will` で飛ばされ、理由が積まれない
                    ord.sort_by(|&a, &b| {
                        let (ka, ua, va, _, sa) = fixes[a];
                        let (kb, ub, vb, _, sb) = fixes[b];
                        (ka, ua).cmp(&(kb, ub)).then(if ua { va.total_cmp(&vb) } else { vb.total_cmp(&va) }).then(self.lbd_key(sa).cmp(&self.lbd_key(sb))).then(sa.cmp(&sb))
                    });
                } else if tpool_l() {
                    ord.sort_by_key(|&i| (self.slots[fixes[i].4].as_ref().map_or(0, |c| c.len()), fixes[i].4));
                } else {
                    ord.sort_by_key(|&i| fixes[i].4);
                }
                fixes = ord.iter().map(|&i| fixes[i]).collect();
                fix_age = ord.iter().map(|&i| fix_age[i]).collect();
            }
            dom.set_external_tag(5);
            for (i, (k, upper, v, org, s)) in fixes.into_iter().enumerate() {
                // `ENOMOTO_MIP_LCGTBL` (既定) (analysis/lcg_20261202 34 節): 締まらない (同じ文字を課す節が先に締めた) ときは印を付けない
                // (LCG では印ごとに理由の表に 1 行積むので、空振りの行が溜まる)
                let will = if upper { v < dom.up[k] } else { v > dom.lo[k] };
                if will || !super::lcgtbl() {
                    if let Some(t) = tagger.as_mut() {
                        if let Some(c) = &self.slots[s] {
                            t(c, dom);
                        }
                    }
                }
                dom.lcg_cur = (dom.lcg_flag_on || dom.mk_on) && self.lcg_slot.get(s).copied().unwrap_or(false);
                let ch = if upper {
                    v < dom.up[k] && { dom.tighten_upper(p, k, v); true }
                } else {
                    v > dom.lo[k] && { dom.tighten_lower(p, k, v); true }
                };
                dom.lcg_cur = false;
                if ch {
                    tightened += 1;
                    self.deep_use(s, dom.infeasible, fix_age[i]);
                    self.stats[org][2] += 1;
                    if self.dive_slot.get(s).copied().unwrap_or(false) { self.dive_stats[1] += 1; dng_add(6, 1); }
                    if self.heur_slot.get(s).copied().unwrap_or(false) { self.heur_stats[1] += 1; } if self.lp_slot.get(s).copied().unwrap_or(false) { self.lp_stats[1] += 1; } if self.lcg_slot.get(s).copied().unwrap_or(false) { self.lcg_stats[1] += 1; if self.lcg_tlog_on { self.lcg_tlog.push((k, upper)); } if !self.lcg_used.get(s).copied().unwrap_or(true) { self.lcg_used[s] = true; self.lcg_used_n += 1; } }
                    if self.grp_on { let g = self.grp_slot.get(s).copied().unwrap_or(0); if g > 0 { self.grp[g as usize - 1][3] += 1; } }
                    if self.img_slot.get(s) == Some(&1) { self.img_slot[s] = 2; self.img_stats[1] += 1; } if self.node_slot.get(s) == Some(&1) { self.node_slot[s] = 2; self.node_stats[1] += 1; } if self.carry_slot.get(s) == Some(&1) { self.carry_slot[s] = 2; self.carry_stats[1] += 1; }
                    if let Some(u) = self.uses.get_mut(s) { *u += 1; }
                    if self.unshared[s] {
                        self.unshared[s] = false;
                        if let Some(c) = &self.slots[s] {
                            self.used_buf.push(c.clone());
                        }
                    }
                }
                if dom.infeasible {
                    dom.set_external(false);
                    if !ch {
                        self.deep_use(s, true, fix_age[i]);
                    }
                    self.stats[org][1] += 1;
                        if self.dive_slot.get(s).copied().unwrap_or(false) { self.dive_stats[0] += 1; dng_add(5, 1); }
                        if self.heur_slot.get(s).copied().unwrap_or(false) { self.heur_stats[0] += 1; } if self.lp_slot.get(s).copied().unwrap_or(false) { self.lp_stats[0] += 1; } if self.lcg_slot.get(s).copied().unwrap_or(false) { self.lcg_stats[0] += 1; if !self.lcg_used.get(s).copied().unwrap_or(true) { self.lcg_used[s] = true; self.lcg_used_n += 1; } }
                        if self.grp_on { let g = self.grp_slot.get(s).copied().unwrap_or(0); if g > 0 { self.grp[g as usize - 1][3] += 1; } }
                    if self.img_slot.get(s) == Some(&1) { self.img_slot[s] = 2; self.img_stats[1] += 1; } if self.node_slot.get(s) == Some(&1) { self.node_slot[s] = 2; self.node_stats[1] += 1; } if self.carry_slot.get(s) == Some(&1) { self.carry_slot[s] = 2; self.carry_stats[1] += 1; }
                        if let Some(u) = self.uses.get_mut(s) { *u += 1; }
                    return Err(());
                }
            }
            dom.set_external(false);
            if !dom.propagate(p) {
                return Err(());
            }
        }
        Ok(tightened)
    }

    fn propagate_inner(&mut self, p: &MipProblem, dom: &mut Domain, start: usize, mut tagger: Option<&mut dyn FnMut(&[Lit], &mut Domain)>) -> Result<usize, ()> {
        if let Some(af) = self.agefit.as_mut() {
            af.refit(self.max_age, agediag() && !super::solver::in_submip_thread());
        }
        let mut pos = start;
        let mut tightened = 0usize;
        for _ in 0..10 {
            let end = dom.stack_len();
            if pos >= end {
                break;
            }
            let changed = dom.changes_since(pos);
            pos = end;
            self.stamp = self.stamp.wrapping_add(1);
            if self.stamp == 0 {
                self.seen.iter_mut().for_each(|s| *s = 0);
                self.stamp = 1;
            }
            let mut fixes: Vec<(usize, bool, f64, usize, usize)> = Vec::new();
            let mut fix_age: Vec<u32> = Vec::new();
            // 試作 `ENOMOTO_MIP_PROOFPROP` の `l` ([`super::solver::proofprop`]): 境界の変更と同じ向きのリテラル (上限の変更なら `x <= v`) を持つ衝突だけを
            // 調べる (違う向きのリテラルは、この変更では新たに成り立たない)。調べた回数で数える年齢が変わるので道筋は変わりうる
            let side = super::solver::proofprop('l');
            // 診断 `ENOMOTO_MIP_NODEPROF`: 見た変更の数と、見たリテラルの数
            let npc = super::nodeprof::on();
            let tf_check = self.flat_on && super::solver::treefast_check();
            // 見たリテラルの数を使う診断・試作があるときは、`open2` を使わず前と同じだけ読む
            let use_pair = self.flat_on && !npc && !tf_check && self.agefit.is_none() && !deep_on() && !agediag();
            let mut nlit = 0u64;
            let mut nchg = 0u64;
            for (j, up, _) in changed {
                nchg += 1;
                crate::ticks::add(crate::ticks::PROP, self.col_index[j].len() as u64 + 1);
                for &e in &self.col_index[j] {
                    if side && (e & 1 == 1) != up {
                        continue;
                    }
                    let s = (e >> 1) as usize;
                    if self.seen[s] == self.stamp {
                        continue;
                    }
                    self.seen[s] = self.stamp;
                    let Some(c) = &self.slots[s] else { continue };
                    let org = self.imported[s] as usize;
                    self.stats[org][0] += 1;
                    if self.grp_on {
                        let g = self.grp_slot.get(s).copied().unwrap_or(0);
                        if g > 0 {
                            self.grp[g as usize - 1][2] += 1;
                        }
                    }
                    let mut open: Option<&Lit> = None;
                    let mut nopen = 0;
                    let nlit0 = nlit;
                    if self.flat_on {
                        // `ENOMOTO_MIP_TREEFAST` の `c`: 平たい写しで調べる ([`holds`] と同じ比べ)。成り立たない文字が 1 つだけなら、その位置の文字を節から取る
                        let (st, ln) = self.span[s];
                        let (st, ln) = (st as usize, ln as usize);
                        let mut open_t = usize::MAX;
                        let mut first = (u32::MAX, 0.0f64);
                        let known = use_pair && self.open2[s].still_open(dom);
                        if known {
                            nopen = 2;
                        }
                        for t in if known { st..st } else { st..st + ln } {
                            nlit += 1;
                            let e = self.flat_j[t];
                            let (j, v) = ((e >> 1) as usize, self.flat_v[t]);
                            let tol = if p.is_int[j] { 1e-9 * (1.0 + v.abs()) } else { 0.0 };
                            let h = if e & 1 == 1 { dom.up[j] <= v + tol } else { dom.lo[j] >= v - tol };
                            if !h {
                                nopen += 1;
                                let th = if e & 1 == 1 { v + tol } else { v - tol };
                                if nopen > 1 {
                                    if use_pair {
                                        self.open2[s] = OpenPair { e: [first.0, e], th: [first.1, th] };
                                    }
                                    break;
                                }
                                first = (e, th);
                                open_t = t - st;
                            }
                        }
                        if nopen == 1 {
                            open = Some(&c[open_t]);
                        }
                        // 確かめの口: 前の形 (節そのものを [`holds`] で調べる) と同じか
                        if tf_check {
                            let mut o2: Option<&Lit> = None;
                            let mut n2 = 0;
                            for lit in c {
                                if !holds(p, dom, lit) {
                                    n2 += 1;
                                    if n2 > 1 {
                                        break;
                                    }
                                    o2 = Some(lit);
                                }
                            }
                            if n2 != nopen || (nopen == 1 && o2 != open) || ln != c.len() {
                                super::solver::treefast_mismatch("c", &format!("slot {s}: flat open {nopen} vs clause {n2}"));
                            }
                        }
                    } else {
                        for lit in c {
                            nlit += 1;
                            if !holds(p, dom, lit) {
                                nopen += 1;
                                if nopen > 1 {
                                    break;
                                }
                                open = Some(lit);
                            }
                        }
                    }
                    if let Some(af) = self.agefit.as_mut() {
                        let x = &mut af.cnt[super::clauselen::class(c.len())][age_bucket(self.ages[s])];
                        x[0] += 1.0;
                        x[1] += (nlit - nlit0) as f64;
                        if nopen == 0 || (nopen == 1 && open.is_some()) {
                            x[2] += 1.0;
                        }
                    }
                    if deep_on() {
                        if let Some(d) = self.deep.get(s) {
                            conflev_add(d.lev, 4, 1);
                            conflev_add(d.lev, 5, nlit - nlit0);
                        }
                    }
                    if agediag() && !super::solver::in_submip_thread() {
                        let (len, a) = (c.len(), self.ages[s]);
                        agediag_add(len, a, 0, 1);
                        agediag_add(len, a, 1, nlit - nlit0);
                        match (nopen, open) {
                            (0, _) => agediag_add(len, a, 2, 1),
                            (1, Some(_)) => agediag_add(len, a, 3, 1),
                            _ => {}
                        }
                    }
                    match (nopen, open) {
                        (0, _) => {
                            let age = self.ages[s];
                            self.ages[s] = 0;
                            self.stats[org][1] += 1;
                        if self.dive_slot.get(s).copied().unwrap_or(false) { self.dive_stats[0] += 1; dng_add(5, 1); }
                        if self.heur_slot.get(s).copied().unwrap_or(false) { self.heur_stats[0] += 1; } if self.lp_slot.get(s).copied().unwrap_or(false) { self.lp_stats[0] += 1; } if self.lcg_slot.get(s).copied().unwrap_or(false) { self.lcg_stats[0] += 1; if !self.lcg_used.get(s).copied().unwrap_or(true) { self.lcg_used[s] = true; self.lcg_used_n += 1; } }
                        if self.grp_on { let g = self.grp_slot.get(s).copied().unwrap_or(0); if g > 0 { self.grp[g as usize - 1][3] += 1; } }
                    if self.img_slot.get(s) == Some(&1) { self.img_slot[s] = 2; self.img_stats[1] += 1; } if self.node_slot.get(s) == Some(&1) { self.node_slot[s] = 2; self.node_stats[1] += 1; } if self.carry_slot.get(s) == Some(&1) { self.carry_slot[s] = 2; self.carry_stats[1] += 1; }
                        if let Some(u) = self.uses.get_mut(s) { *u += 1; }
                            if self.unshared[s] {
                                self.unshared[s] = false;
                                self.used_buf.push(c.clone());
                            }
                            self.deep_use(s, true, age);
                            return Err(());
                        }
                        (1, Some(&(k, upper, v))) => {
                            let age = self.ages[s];
                            self.ages[s] = 0;
                            // 否定: x <= v の否定は x >= v + 1 (整数) / x >= v (連続、緩めたもの)
                            let int = p.is_int[k];
                            if upper {
                                fixes.push((k, false, if int { v.floor() + 1.0 } else { v }, org, s));
                            } else {
                                fixes.push((k, true, if int { v.ceil() - 1.0 } else { v }, org, s));
                            }
                            fix_age.push(age);
                        }
                        _ => {
                            self.ages[s] += 1;
                            let lim = self.agefit.as_ref().map_or(self.max_age, |af| af.lim[super::clauselen::class(c.len())]);
                            if self.ages[s] > lim {
                                if let Some(old) = self.slots[s].take() {
                                    self.live_lits -= old.len();
                                    if let Some(m) = self.rm_why.as_mut() { m.insert(self.slot_key[s], 5); }
                                    self.keys.remove(&self.slot_key[s]);
                                    self.deep_remove(s, true, self.slot_key[s]);
                                    self.removed += 1;
                                    self.stats[org][3] += 1;
                                    self.free.push(s);
                                }
                            }
                        }
                    }
                }
            }
            if npc {
                super::nodeprof::count("cl_lits", nlit);
                super::nodeprof::count("cl_chg", nchg);
            }
            if fixes.is_empty() {
                break;
            }
            // 試作 `ENOMOTO_MIP_FIXSORT` の `s`・`b`: 同じ (列, 側) の締めは強い方から、同じ値なら (`b` で) LBD の小さい節から。
            // `s` なしの `b` は、同じ (列, 側, 値) の組の中だけを並べ替える (組は最初に現れた位置に置き、ほかの順は今のまま)
            if fixsort('s') || fixsort('b') || fixsort('g') {
                let mut ord: Vec<usize> = (0..fixes.len()).collect();
                if fixsort('s') {
                    ord.sort_by(|&a, &b| {
                        let (ka, ua, va, _, sa) = fixes[a];
                        let (kb, ub, vb, _, sb) = fixes[b];
                        (ka, ua).cmp(&(kb, ub)).then(if ua { va.total_cmp(&vb) } else { vb.total_cmp(&va) }).then(self.lbd_key(sa).cmp(&self.lbd_key(sb))).then(a.cmp(&b))
                    });
                } else if fixsort('g') {
                    let mut first: crate::fixhash::HashMap<(usize, bool), usize> = crate::fixhash::HashMap::default();
                    let grp: Vec<usize> = (0..fixes.len()).map(|i| *first.entry((fixes[i].0, fixes[i].1)).or_insert(i)).collect();
                    ord.sort_by(|&a, &b| {
                        let (_, ua, va, _, sa) = fixes[a];
                        let (_, _, vb, _, sb) = fixes[b];
                        grp[a].cmp(&grp[b]).then(if ua { va.total_cmp(&vb) } else { vb.total_cmp(&va) }).then(self.lbd_key(sa).cmp(&self.lbd_key(sb))).then(a.cmp(&b))
                    });
                } else {
                    let mut first: crate::fixhash::HashMap<(usize, bool, u64), usize> = crate::fixhash::HashMap::default();
                    let grp: Vec<usize> = (0..fixes.len()).map(|i| *first.entry((fixes[i].0, fixes[i].1, fixes[i].2.to_bits())).or_insert(i)).collect();
                    ord.sort_by_key(|&i| (grp[i], self.lbd_key(fixes[i].4), i));
                }
                fixes = ord.iter().map(|&i| fixes[i]).collect();
                fix_age = ord.iter().map(|&i| fix_age[i]).collect();
            }
            dom.set_external_tag(5);
            for (i, (k, upper, v, org, s)) in fixes.into_iter().enumerate() {
                // `ENOMOTO_MIP_LCGTBL` (既定) (analysis/lcg_20261202 34 節): 締まらない (同じ文字を課す節が先に締めた) ときは印を付けない
                // (LCG では印ごとに理由の表に 1 行積むので、空振りの行が溜まる)
                let will = if upper { v < dom.up[k] } else { v > dom.lo[k] };
                if will || !super::lcgtbl() {
                    if let Some(t) = tagger.as_mut() {
                        if let Some(c) = &self.slots[s] {
                            t(c, dom);
                        }
                    }
                }
                dom.lcg_cur = (dom.lcg_flag_on || dom.mk_on) && self.lcg_slot.get(s).copied().unwrap_or(false);
                let ch = if upper {
                    v < dom.up[k] && { dom.tighten_upper(p, k, v); true }
                } else {
                    v > dom.lo[k] && { dom.tighten_lower(p, k, v); true }
                };
                dom.lcg_cur = false;
                if ch {
                    tightened += 1;
                    self.deep_use(s, dom.infeasible, fix_age[i]);
                    self.stats[org][2] += 1;
                    if self.dive_slot.get(s).copied().unwrap_or(false) { self.dive_stats[1] += 1; dng_add(6, 1); }
                    if self.heur_slot.get(s).copied().unwrap_or(false) { self.heur_stats[1] += 1; } if self.lp_slot.get(s).copied().unwrap_or(false) { self.lp_stats[1] += 1; } if self.lcg_slot.get(s).copied().unwrap_or(false) { self.lcg_stats[1] += 1; if self.lcg_tlog_on { self.lcg_tlog.push((k, upper)); } if !self.lcg_used.get(s).copied().unwrap_or(true) { self.lcg_used[s] = true; self.lcg_used_n += 1; } }
                    if self.grp_on { let g = self.grp_slot.get(s).copied().unwrap_or(0); if g > 0 { self.grp[g as usize - 1][3] += 1; } }
                    if self.img_slot.get(s) == Some(&1) { self.img_slot[s] = 2; self.img_stats[1] += 1; } if self.node_slot.get(s) == Some(&1) { self.node_slot[s] = 2; self.node_stats[1] += 1; } if self.carry_slot.get(s) == Some(&1) { self.carry_slot[s] = 2; self.carry_stats[1] += 1; }
                    if let Some(u) = self.uses.get_mut(s) { *u += 1; }
                    if self.unshared[s] {
                        self.unshared[s] = false;
                        if let Some(c) = &self.slots[s] {
                            self.used_buf.push(c.clone());
                        }
                    }
                }
                if dom.infeasible {
                    dom.set_external(false);
                    if !ch {
                        self.deep_use(s, true, fix_age[i]);
                    }
                    self.stats[org][1] += 1;
                        if self.dive_slot.get(s).copied().unwrap_or(false) { self.dive_stats[0] += 1; dng_add(5, 1); }
                        if self.heur_slot.get(s).copied().unwrap_or(false) { self.heur_stats[0] += 1; } if self.lp_slot.get(s).copied().unwrap_or(false) { self.lp_stats[0] += 1; } if self.lcg_slot.get(s).copied().unwrap_or(false) { self.lcg_stats[0] += 1; if !self.lcg_used.get(s).copied().unwrap_or(true) { self.lcg_used[s] = true; self.lcg_used_n += 1; } }
                        if self.grp_on { let g = self.grp_slot.get(s).copied().unwrap_or(0); if g > 0 { self.grp[g as usize - 1][3] += 1; } }
                    if self.img_slot.get(s) == Some(&1) { self.img_slot[s] = 2; self.img_stats[1] += 1; } if self.node_slot.get(s) == Some(&1) { self.node_slot[s] = 2; self.node_stats[1] += 1; } if self.carry_slot.get(s) == Some(&1) { self.carry_slot[s] = 2; self.carry_stats[1] += 1; }
                        if let Some(u) = self.uses.get_mut(s) { *u += 1; }
                    return Err(());
                }
            }
            dom.set_external(false);
            if !dom.propagate(p) {
                return Err(());
            }
        }
        Ok(tightened)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// WRONGANS blend2 (analysis/wrongans_blend2_20261113.md): 連続列の上限 2128 は、衝突のリテラル `x0 ≤ 2128 − 1e-9 × 2129`
    /// (伝播の緩めと同じ大きさだけ締まった上限の下で作ったもの) を満たさない。旧い比べ (許容 1e-9 (1 + |v|)) は満たすと読み、
    /// 残りのリテラル x1 ≥ 1 の否定 x1 ≤ 0 を課していた (x0 = 2128, x1 = 1 の解を捨てる)
    #[test]
    fn continuous_literal_is_compared_without_tolerance() {
        // x0 連続 [0, 2128]、x1・x2 は 0-1 整数。x0 + x1 + x2 <= 1e6 (何も伝播しない)
        let p = MipProblem::from_rows(
            vec![0.0; 3],
            vec![2128.0, 1.0, 1.0],
            vec![1.0, 1.0, 1.0],
            0.0,
            1.0,
            vec![false, true, true],
            vec![vec![(0, 1.0), (1, 1.0), (2, 1.0)]],
            vec![f64::NEG_INFINITY],
            vec![1e6],
        );
        let v = 2128.0 - 1e-9 * 2129.0;
        let mut pool = LitConflictPool::new(p.n, 100);
        assert!(pool.add(&[(0, true, v), (1, false, 1.0), (2, false, 1.0)], false));
        let mut d = Domain::new(&p);
        assert!(d.propagate(&p));
        let pos = d.stack_len();
        d.tighten_lower(&p, 2, 1.0);
        assert!(d.propagate(&p));
        // 上限 2128 では x0 のリテラルは成り立たないので、x1 は締めない
        assert_eq!(pool.propagate(&p, &mut d, pos), Ok(0));
        assert_eq!(d.up[1], 1.0);
        // 上限をリテラルの値まで締めれば成り立ち、x1 ≤ 0 を課す
        let pos = d.stack_len();
        d.tighten_upper(&p, 0, v);
        assert_eq!(pool.propagate(&p, &mut d, pos), Ok(1));
        assert_eq!(d.up[1], 0.0);
    }
}

/// ヒューリスティクスの中の LCG (LCGPRIMAL の腕 2・3 の FJ・Local-MIP との往復など) が学んだ節の
/// 受け渡しの形 (出どころ「heur」。HEAD5 経由の利用者の取り決め、2026-12-11)。木へは 1T・木のスレッドなら
/// [`super::solver::Solver::give_heur_clauses`]、別のスレッドからは [`super::lcgthread::Shared::push_heur`] (LCG の専用スレッドの受け渡し) で入れる。
/// - `cl`: 節 (木の問題の列の番号)。`lbd`: 節ごとの LBD (足りない分・0 は長さ)。
/// - `u`: 正しさの札。+∞ なら Global (打ち切り値に頼らない。仮定の下で学んだ節は、仮定を決定として置いた解析で仮定の否定を文字に含むので
///   Global のまま)。有限なら Below(u) (定数項を除いた目的の値が u より良い解でだけ成り立つ。木は今の刈りの上限が u 以下のときだけ使う)。
/// - `who`: 出した試作の名前 (診断)。
pub(crate) struct HeurClauses {
    pub cl: Vec<Vec<Lit>>,
    pub lbd: Vec<u32>,
    pub u: f64,
    pub who: &'static str,
}
