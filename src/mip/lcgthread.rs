//! `ENOMOTO_MIP_LCGTHREAD` (既定 `efi`、`=0`・`off` で切 = 前の形。親の依頼、利用者の承認。analysis/lcgthread_20261206):
//! 複数スレッドの求解で、LCG の探索役 ([`super::lcg::Engine`]) を 1 本の専用のスレッドで回し続ける。
//!
//! 値の文字 (`1` だけなら段 1):
//! - (段 1、いつも) 今の既定は 0 番のスレッドが木の仕事の合間に取り分 (LCGBANK) で LCG を回す。これを入れると、根の始めから木の終わりまで
//!   専用のスレッドが LCG を回す。0 番のスレッドの取り分の LCG は回さない。段 1 では木のスレッドを 1 本減らす (使うコアの数は同じ)。
//! - `e` (段 2): 木のスレッドは減らさず、最後の木のスレッドを入れ替わりのスレッドにする。役 ([`Shared::role`]) が LCG の間は
//!   入れ替わりのスレッドが手元のノードを共有の待ち行列へ出してノードを取らずに待ち、木の間は LCG のスレッドが止まって入れ替わりの
//!   スレッドが木の仕事をする。どちらの役にするかは効率 (成果 / 秒) の比べで決める ([`Eff`])。決め打ちの値は置かない。
//! - `f`: 葉の LP が実行不能・打ち切り以上なら、Farkas の射線・双対値から証明の行を作って返す (試作 `LCGF` の `lcg_leaf_lp` と同じ形)。
//!   証明が作れなくても、LP が示した葉は「確かめられない」でなく閉じた葉にする (決定の否定を学ぶ。探索役は根から始めたので大域的に正しい)。
//! - `i` (`e` と使う): 根の段 (木のスレッドを起こす前) は、空きのコアがあるときだけ回る。自分以外で走っている・走るのを待っている
//!   スレッド (根の LP の取り合い・FJ / Local-MIP・カットなど) の数が使うコアの数 (スレッド数) に届いている間は休み、前の区切りの
//!   壁時計の秒だけ待って見直す。決め打ちの値は置かず、空きの有無だけで決める。木の段は `e` の役の入れ替えのまま。
//!   空きは Linux の `/proc` で数える。Linux 以外 (macOS・Windows) や `/proc` が読めないときは数えられないので「空きあり」とし、
//!   `ef` と同じ動きになる (cfg で分けず、読めなければそう扱う)。
//! - `q` (葉の LP を補助のスレッドで解く形、analysis/lcgleafq_20261207): 連続列の残る葉で LP を解かずに待ち行列へ出し、答え待ち
//!   ([`Leaf::Pending`]、番号は出した順) を返して先へ進む。探索役は決定を全部打ち消す仮の節を足し ([`Engine::set_leaf_queue`])、
//!   その間に学んだ節は番号を付けて外に出さない。
//!   - 補助: 木のスレッドがノードの区切りで、LCG の効率 (LCG の成果 / (LCG の秒 + 補助が LCG の LP に使った秒)) が木の効率以上の間、
//!     待ち行列の LP を 1 つ取って解く ([`Shared::try_help`])。補助の LP は問題の行だけの写し (スレッドごと、守りの見積りに入れる)。
//!   - 受け取りは区切りで: LCG の 1 区切り (`solve_under` の 1 回) の後、残りの LP は LCG のスレッドが自分で解き、解いている途中の LP を
//!     待って、その区切りで出した番号までの答えを全部そろえて番号の順に入れる (どの答えがどの区切りで入るかは、誰が解いたかによらない)。
//!     実行不能・打ち切り以上なら証明の行から短い節 (整数列の葉の境界のうち、外しても証明の行が破れたままのものを落とす) を作り、
//!     探索役と木に入れる。実行可能なら解として渡す (打ち切りが締まり、その葉を除く仮の節が正しくなる)。
//!     答えが全部そろえば仮の節は本物になり、待っていた節を木へ出す。答えの出ない LP があれば以後は外に出さず閉じない。
//!   - 区切りの長さ: 答え待ちの数が補助のスレッドの数 (スレッド数 − 1 = 並べて解ける数) に届いたら、その区切りを止めて受け取る
//!     (区切りの終わりまで受け取らないと、強い節・解が届かないまま弱い仮の節で先へ進み、葉が膨らんだ。neos17 で 666 → 16 万葉)。
//!   - 閉じても、答えがそろうまでは閉じたと知らせない (そろえるのは同じ区切りの後なので、閉じた区切りの後に必ずそろう)。
//!   - 補助の LP の温め (前に解いた基底) はスレッドごとなので、証明の行の中身は誰が解いたかで変わりうる。
//!
//! - `z` (既定、analysis/lcgcut_20261207): 木 → LCG の打ち切り値を、暫定解が良くなったその場で書く。今までは 0 番のスレッドが LCG の
//!   結果を取り込む区切り ([`Shared::post_limit`]) でだけ書いていた。暫定解を受け付けたとき (0 番のスレッドの `try_incumbent`) と、
//!   どのスレッドでも共有の最良値 ([`super::solver::Portfolio::publish`]) が良くなったときに、木と同じ式 ([`Rule`]) で締めた値を
//!   受け渡し箱 (atomic) に書く。正しさは変わらない (木が使う打ち切り値と同じ値を早く渡すだけ)。
//! - `o` (既定、同): LCG 自身が見つけた解の打ち切り値を、木と同じ式 ([`Rule`]、目的の刻み・格子・ギャップ) で締める。今までは解の値 z
//!   そのものだった (z より良い解だけを探す)。式は 0 番のスレッドが区切りごとに置く (格子は根で締め直されるので)。
//! - `g` (`e` と使う、analysis/lcggain_20261208): 役の入れ替えの成果を、LCG と木で同じ物差し (探索の空間のうち除いた割合の見積り) で測る。
//!   今までの物差しは「0 番のスレッドのノードで LCG の節が効いた分の、開いたノードの重みの減り」だけで、LCG の節が木のノードに効かない
//!   問題では LCG の成果が 0 になり、最適解の後も木の役に寄っていた (analysis/lcgproof_20261207 の 6.2 節)。
//!   - LCG の成果: 区切りごとに、学んだ節 (木へ出す節。木に効く前の分も) の Σ (1/2)^長さ。長さ 1 の節 (大域の境界の締め) は、
//!     列の範囲のうち除いた割合 ([`super::domain::vol_cut`]、0-1 列の固定 1 本 = 1/2 = (1/2)^1。整数列を 1 ずつ締める節を 1 本 1/2 に
//!     数えると、assign1-5-8 では 90 秒で 4000 を越えた)。LCG が閉じたら 1 (空間の全部)。閾値は置かない。
//!   - 木の成果 (同じ物差し): 開いたノードの重み Σ 0.5^深さ (全スレッド) の減り (刈ったノードの重み。それまでの最小より下がった分だけ数える。
//!     今の `e` の数え方は減りだけを足すので、ノードがスレッドの間を渡る途中の一時の増減を何度も数え、mas76 の 4T では 4800 になった。
//!     始めの重みは 1 なので、減りの合計は 1 を越えないはず) と、木が締めた大域の境界の除いた割合
//!     (0 番のスレッドの [`super::domain::Domain::gtight_w`] から、LCG の節を取り込んで締まった分を引いたもの。ほかのスレッドの締めも
//!     共有の道で 0 番のスレッドに入れば数える)。0 番のスレッドで LCG の節が効いた間の重みの減りは、LCG の節を学んだときに数えたので
//!     どちらにも足さない (二重に数えない)。
//!   - 効率の比べと試し直しは `e` のまま (成果 / 秒)。
//! - `u` (`g` と使う、analysis/lcgdup_20261208 の 7 節): LCG の成果を節の重みの和ではなく、除いた割合の和集合の見積りの増分で数える。
//!   節ごとの除く割合 w を独立と見なし、まだ除いていない割合 r (始め 1) から r·w を成果とし、r ← r·(1 − w)。閉じたら残りの r 全部。
//!   和は節どうしの重なりを数えるので上限がなく (bnatt500 で 270)、1 を越えない木の成果 (重みの減り) と釣り合わなかった。
//!   `u` では LCG の成果も 1 回の求解で 1 を越えない。閾値は置かない。
//! - `k` (`e` と使う、`g` なしの物差し。analysis/lcgdup_20261208 の 13 節): 0 番のスレッドのノードで重みが減ったとき、LCG の成果に数えるのは、
//!   そのノードで LCG の節が矛盾 (ノードを切った) に使われたときだけにする。締めに使われただけなら木の成果に数える。
//!   形 5 の短い節が締めに何度も使われ、木の進みが全部 LCG の成果になって LCG に時間を回しすぎた (wachplan) のを抑える。
//! - `w` (既定、2026-12-10 から。`e` と使う、同じ所の案 2。解き方は変えない): 0 番のスレッドがノードごとに数える開いた重みのうち、
//!   共有の待ち行列の分を、入れ出しのたびに深さごとの数から出し直した値 (錠なしで読む) にする。前は錠を取って共有の待ち行列のノードを
//!   全部なめていて、neos5 の 4T で壁時計の 5〜13% になった。値は丸めの順序の差を除いて同じ (`=efizo` で前の形)。
//! - `c` (`e` と使う、同じ所の案 3): 入れ替わりのスレッドは、役が LCG になっても、LCG がその役で区切りを 1 つ終えるまでは手元のノードを
//!   共有の待ち行列へ出さずに持ったまま待つ (役が木に戻れば続きから回す)。成果 0 の腕の試し直しは 1 区切りで木に戻ることが多く、
//!   そのたびに手元のノードを全部手放して潜りの続きと LP の基底が切れていた。役 LCG が 1 区切りを越えて続くときは今と同じく手放す。
//!
//! 受け渡し:
//! - 向きは今の既定と同じ: LCG の学んだ節・見つけた解・閉じたことを木へ (0 番のスレッドが取り込む。長さ 1 の節は大域の境界になり、
//!   ほかのスレッドへは今の共有の道で伝わる)。木から LCG へは打ち切り値と好む値 (phase、暫定解) だけ。cbp (木の節・双対証明) は入れない。
//! - 区切りは手間で決める: LCG の 1 区切りは、再スタート 1 回か、前の区切りの間に 0 番のスレッドが使った手間 (ticks) と同じ手間の早い方
//!   (最初の区切りは、起こすまでに 0 番のスレッドが使った手間)。木の側は 0 番のスレッドのノードの区切り (と根の段の決まった所) で取り込む。
//!   壁時計では区切らない。ただし今の複数スレッドの木そのものが決定的でない (錠と目安で受け渡す) ので、全体が同じ道筋になるわけではない。
//! - LCG が閉じたら、0 番のスレッドが `root_dead` を立て、CLOSESTOP の形で全スレッドを止める。
//! - 葉 (整数列が全部決まった定義域) の確かめは、このスレッドが自分の LP (問題の行だけ) で連続列を解く。
//! - 探索役は外から渡せる ([`spawn`] の `eng`)。後で前処理から回し続ける形 (融合の段 2) とつなぐため。
//! - 写しのメモリ (探索役・問題・LP) は、memguard の写し 1 つ ([`crate::memguard::est_copy`]、`MEMGUARD_PRE=m` の実測の比を掛けたもの) として
//!   取る。持てなければ専用のスレッドを起こさない (今の既定の取り分の LCG に戻る)。
use super::conflict_pool::Lit;
use super::domain::{Domain, FEASTOL};
use super::lcg::{Engine, Host, Leaf, Params};
use super::lp::{LpStatus, SolveLimits};
use super::logic::LogicView;
use super::problem::MipProblem;
use std::collections::VecDeque;
use std::sync::atomic::{AtomicBool, AtomicU64, AtomicU8, Ordering};
use std::sync::{Arc, Condvar, Mutex};
use std::time::Instant;

thread_local! {
    /// 根のヒューリスティクスの間だけ主のスレッドに置く、LCG の専用スレッドの閉じた印 ([`Shared::closed`])。同じスレッドで解くサブ MIP・局所探索も見る
    static WATCH: std::cell::RefCell<Option<Arc<AtomicBool>>> = const { std::cell::RefCell::new(None) };
}

/// [`watch`] の印を、落とすと前の値に戻す
pub(crate) struct WatchGuard(Option<Arc<AtomicBool>>);

impl Drop for WatchGuard {
    fn drop(&mut self) {
        WATCH.with(|w| *w.borrow_mut() = self.0.take());
    }
}

/// このスレッドの長い段に、閉じた印 `c` を見せる (`None` なら今の印のまま)。戻り値を持っている間だけ
pub(crate) fn watch(c: Option<Arc<AtomicBool>>) -> Option<WatchGuard> {
    c.map(|c| WatchGuard(WATCH.with(|w| w.borrow_mut().replace(c))))
}

/// 今置いてある印の写し (子のスレッドを待つ側が見る)
pub(crate) fn watched() -> Option<Arc<AtomicBool>> {
    WATCH.with(|w| w.borrow().clone())
}

/// 印が置いてあって、LCG の専用スレッドが閉じたか
pub(crate) fn watch_closed() -> bool {
    WATCH.with(|w| w.borrow().as_ref().is_some_and(|c| c.load(Ordering::Acquire)))
}

/// 値 (既定 `efizow`。2026-12-10 に `efizo` から `w` を足した (親の依頼・利用者の承認、analysis/lcgharm_20261210 の 4 節)。
/// `=efizo` で前の既定、`0`・`off` で切 = 前の形の取り分の LCG)
fn val() -> &'static str {
    env_def!("ENOMOTO_MIP_LCGTHREAD", "efizow").unwrap_or("")
}

/// 使うか (既定で使う。`ENOMOTO_MIP_LCGTHREAD` が `0`・`off` なら切)
pub(crate) fn on() -> bool {
    !val().is_empty()
}

/// 値に文字 `c` があるか
/// `ENOMOTO_MIP_LCGHALT` (2026-12-21 から既定、`0`・`off` で前の形): 専用のスレッドの中の LP (葉の LP の [`solve_leaf`] など) も、
/// 木の側の止める合図 ([`Handle::stop_join`]) で反復の途中から抜ける。前は LP が `SolveLimits` の期限しか見ず、neos-1367061 の 4T では
/// 10 万行の葉の LP (1 本約 117 秒) を解き終えるまで主が最大 460 秒待った (最適値を見つけた後に止まれない。
/// analysis/v031cmp_20261221/neos-1367061.md、HEAD5 の依頼)
pub(crate) fn lcghalt() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_def!("ENOMOTO_MIP_LCGHALT", "1").is_some())
}

pub(crate) fn has(c: char) -> bool {
    on() && val().contains(c)
}

/// `ENOMOTO_MIP_LCGTCLK` (既定 `a`、`0`・`off` で前の形。analysis/lcgtclk_20261214、HEAD5 経由の利用者の決定): 専用スレッドの普通の区切りを、
/// LCG 自身の手間 ([`crate::ticks::total`] の `budget_ticks`) でなく木の手間の進みで止める。予算 (前の区切りの間の木の手間の進み) と止め方が
/// 同じ木の時計になり、LCG の手間の数え方 (`ENOMOTO_MIP_LCGTKX`・`ENOMOTO_MIP_LINMIR_TICK`・重み) が区切りの長さに効かなくなる
/// (前の形は 2 つの時計の比の分だけ区切りが毎回縮むか伸び、timtab1 4T では 0.4 ms まで縮んだ回があった)。
/// - `a` (既定): 区切りの始めに手間を書いていた木のスレッドの手間の進みの平均 (0 番のスレッドが長い LP などで止まっても、ほかのスレッドが進めば進む)。
/// - `t` (試作): 木の 0 番のスレッドの手間 (前の形の予算の数え方と同じ)。
///
/// 木のスレッドは [`Tclk::post`] で自分の手間を書く ([`super::solver::Solver::time_up`] から、サブ MIP の外だけ)。区切りの状態は
/// 求解ごとの [`Shared`] の [`Tclk`] に持つ (同じプロセスの別の求解と混ざらない)。葉の LP の待ち行列 (`q`)・CUBE の依頼に譲る区切りは前の形のまま。
pub(crate) fn tclk() -> Option<char> {
    static V: std::sync::OnceLock<Option<char>> = std::sync::OnceLock::new();
    *V.get_or_init(|| match env_def!("ENOMOTO_MIP_LCGTCLK", "a") {
        Some("a") => Some('a'),
        Some("t") => Some('t'),
        _ => None,
    })
}

/// 試作 `ENOMOTO_T_MIP_LCGTCLK_LATE` (既定は切): 区切りの始めにどの木のスレッドもまだ手間を書いていなければ、その区切りの中で最初に書いた手間を
/// 始めの手間にする ([`Tclk::post`])。
/// これがないと、専用スレッドを起こした後の主の最初の [`Tclk::post`] より先に最初の区切りが始まったとき、始めの手間が全部 0 (= 数えない
/// スレッド) になって [`Tclk::progress`] が 0 のまま変わらず、その区切りは木の手間では止まらない。LCG 自身の再スタートで終わるが、矛盾が
/// 出ない問題では再スタートもなく、求解の終わりまで続いて、学んだ節が木に渡らず溜まり続ける (waihi 4T で 26 万本・4 GB。既定の 4T の 36 問では
/// 20 問で競争が起き、多くは再スタートで終わっていた。analysis/objub_20261226 の README 12.26 節)
fn tclk_late() -> bool {
    tunable!("ENOMOTO_T_MIP_LCGTCLK_LATE", 0usize, usize) != 0
}

/// 試作 `ENOMOTO_MIP_LCGSEGFRUIT=1` (既定は切、4T の専用スレッド。analysis/objub_20261226 の README 12.31 節): 役の入れ替え
/// ([`Eff::tree_better`]) は区切りの終わりでしか決めないので、矛盾の出ない長い区切り (waihi 4T の始めの区切りは 253 秒) の間は成果が 0 でも
/// 抜けられない。区切りの途中でも、0 番のスレッドが成果を測るたび ([`Shared::account`]) に、今の区切りの分 (学んだ節の重み (1/2)^長さ・秒) を
/// 足した効率を木の効率と比べ、木が高ければ区切りを止める (役はいつもの決まりで区切りの終わりに決まる)。始めの揺れで止めないよう、最後の
/// 成果 (節・解) からの秒が、これまでに木の成果が途切れた最長の秒と、この区切りで成果が出るまでにかかった秒の両方を越えたときだけ比べる
fn segfruit() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_LCGSEGFRUIT").is_some_and(|v| v == "1"))
}

/// [`segfruit`] の、今の区切りの始め・最後の成果の時刻 (求解の始めからの秒) と成果の和。`on` は区切りの中か
#[derive(Default)]
pub(crate) struct SegFruit {
    on: bool,
    t0: f64,
    last: f64,
    gain: f64,
}

/// [`Tclk`] の欄の数 (木のスレッドの番号がこれ以上なら書かない。平均から外れるだけ)
const TCLK_N: usize = 32;

/// [`tclk`] の区切りの状態 (求解ごと。[`Shared::tclk`])
#[derive(Default)]
pub(crate) struct Tclk {
    /// 木のスレッドごとの今の手間 (f64 のビット。0 はまだ書いていない)
    now: [AtomicU64; TCLK_N],
    /// 今の区切りの始めの手間 (0 はその区切りで数えないスレッド)
    start: [AtomicU64; TCLK_N],
    /// 今の区切りの予算 (木の手間の進み。0 は区切りの外)
    target: AtomicU64,
    /// 今の区切りを止める合図 (予算に届いた、または [`Handle::stop_join`])
    stop: AtomicBool,
}

impl Tclk {
    /// 今の区切りの間の木の手間の進み
    fn progress(&self) -> f64 {
        let ld = |a: &AtomicU64| f64::from_bits(a.load(Ordering::Relaxed));
        if tclk() == Some('a') {
            let (mut s, mut n) = (0.0, 0usize);
            for i in 0..TCLK_N {
                let s0 = ld(&self.start[i]);
                if s0 > 0.0 {
                    s += (ld(&self.now[i]) - s0).max(0.0);
                    n += 1;
                }
            }
            if n > 0 {
                return s / n as f64;
            }
        }
        let s0 = ld(&self.start[0]);
        if s0 > 0.0 { (ld(&self.now[0]) - s0).max(0.0) } else { 0.0 }
    }

    /// 木のスレッド `tid` が今の手間 `t` を書く。区切りの中で予算に届いていれば止める合図を立てる
    pub(crate) fn post(&self, tid: usize, t: f64) {
        if tid >= TCLK_N || t <= 0.0 {
            return;
        }
        self.now[tid].store(t.to_bits(), Ordering::Relaxed);
        let target = f64::from_bits(self.target.load(Ordering::Relaxed));
        if target > 0.0 && tclk_late() {
            self.adopt(tid, t);
        }
        if target > 0.0 && !self.stop.load(Ordering::Relaxed) && self.progress() >= target {
            self.stop.store(true, Ordering::Relaxed);
        }
    }

    /// 今の区切りで数えるスレッドが 1 つもなければ、`tid` の手間 `t` を始めの手間にする ([`tclk_late`])
    fn adopt(&self, tid: usize, t: f64) {
        if self.unstarted() {
            self.start[tid].store(t.to_bits(), Ordering::Relaxed);
        }
    }

    /// 今の区切りの始めに手間を書いていた木のスレッドが 1 つもないか
    fn unstarted(&self) -> bool {
        self.start.iter().all(|a| a.load(Ordering::Relaxed) == 0)
    }

    /// 区切りを始める (始めの手間を写し、予算を置き、止める合図を下ろす)
    fn begin(&self, budget: f64) {
        for i in 0..TCLK_N {
            self.start[i].store(self.now[i].load(Ordering::Relaxed), Ordering::Relaxed);
        }
        self.stop.store(false, Ordering::Relaxed);
        self.target.store(budget.max(f64::MIN_POSITIVE).to_bits(), Ordering::Relaxed);
        if super::hybrid::lcgmem() && self.unstarted() {
            eprintln!("MIP: LCGMEM thread: a round began before any tree thread posted its clock (ENOMOTO_T_MIP_LCGTCLK_LATE=0: the tree clock never stops it)");
        }
    }

    /// 区切りを終え、その間の木の手間の進みを返す
    fn end(&self) -> f64 {
        self.target.store(0, Ordering::Relaxed);
        self.progress()
    }
}

/// 役: LCG のスレッドが回る (入れ替わりのスレッドは待つ)
pub(crate) const ROLE_LCG: u8 = 0;
/// 役: 入れ替わりのスレッドが木の仕事をする (LCG のスレッドは待つ)
pub(crate) const ROLE_TREE: u8 = 1;
/// 試作 `GAPALLOC` の `n`: 入れ替わりのスレッドが改善の腕 ([`Shared::imp_arm`]) を自分で回す (LCG のスレッドは待つ)
pub(crate) const ROLE_IMP: u8 = 2;

/// 段 2 の成果の勘定 (成果報酬の物差しに後で乗せ替えられるよう、成果と秒を腕ごとに持つだけにする)。
/// - 成果 = 開いたノードの重み Σ 0.5^深さ (全スレッド) の減り。0 番のスレッドがノードごとに測り、その間に 0 番のスレッドで LCG の節が
///   効いた (矛盾か締めに使われた) なら LCG の成果、そうでなければ木の成果に足す (LCGBANK の `e` の (b) と同じ数え方。
///   ほかのスレッドで効いた LCG の節は見ない)。LCG が閉じたら終わり。
/// - 秒: LCG はこのスレッドが回った秒。木は木のスレッドの秒 (働いている木のスレッドの数 × 経過秒)。
/// - 効率は腕ごとに自分の成果だけでならす (LCGBANK の `o`): e = 成果 / 秒。木の効率が LCG より高ければ木へ、低ければ LCG へ。
/// - 成果 0 の腕の試し直し: 木の役にした後、暫定解が変わったか、木の役にしてからの経過秒が、木の役にした時刻 (求解の始めから) を越えたら
///   (待つ長さを倍々にする) LCG を 1 区切り試し直す。
#[derive(Default, Clone, Debug)]
pub(crate) struct Eff {
    pub p_lcg: f64,
    pub p_tree: f64,
    pub t_lcg: f64,
    pub t_tree: f64,
    /// 木の役にした時刻 (求解の始めからの秒) と、そのときの暫定解の値
    pub parked_at: f64,
    pub parked_z: Option<f64>,
    /// 試作 [`segfruit`]: 木の成果が最後に増えた時刻と、途切れた最長の秒
    pub tree_last: Option<f64>,
    pub tree_gap: f64,
    /// 0 番のスレッドの前の測り: (時刻, 開いた重み, LCG の節が効いた数)
    pub prev: Option<(f64, f64, u64)>,
    /// 役を変えた回数 [木へ, LCG へ]
    pub flips: [u64; 2],
    /// 診断 `ENOMOTO_MIP_LCGHARM` ([`harm_on`]): 役を変えた時刻 (求解の始めからの秒)、向き (0 = 木へ、1 = LCG へ)、そのときの
    /// [p_lcg, p_tree, t_lcg, t_tree]
    pub flip_log: Vec<(f64, u8, [f64; 4])>,
    /// `g`: 0 番のスレッドの前の測りの、木が締めた大域の境界の分 ([`super::domain::vol_cut`] の和)
    pub prev_gt: Option<f64>,
    /// `g`: それまでの開いたノードの重みの最小
    pub wmin: Option<f64>,
    /// `g` の内訳 (診断): LCG の [節の重み, 閉じた分]、木の [重みの減り, 大域の締め]
    pub g_lcg: [f64; 2],
    pub g_tree: [f64; 2],
    /// `g`: LCG が学び直した (前に数えた節と同じ) 節の数
    pub g_dup: u64,
    /// 試作 `ENOMOTO_MIP_GAPALLOC` の `m` (段 2 の始め): 木 (0)・LCG (1) の腕の Thompson 抽出 ([`super::gapalloc::ShareAlloc`])、
    /// 今の木の切れの始め (0 番のスレッドの手間, その時の `p_tree`)、LCG の区切りの手間の [和, 数] (木の切れの長さ = その平均)
    pub ga: Option<super::gapalloc::ShareAlloc>,
    pub ga_ts: Option<(f64, f64)>,
    pub ga_lt: (f64, u64),
    /// 試作 `GAPALLOC` の `n` (2 段の選び): 下の段 (改善の集まりの中、0 = LCG・1 = Local-MIP・2 = FJLCG の磨き) と、腕を選んだ時の打ち切り値
    pub ga_low: Option<super::gapalloc::ShareAlloc>,
    pub ga_z0: f64,
    /// 試作 `GAPALLOC` の `s` (1T の木の切れの直しと同じ形): 今の木の切れの長さ (0 番のスレッドの手間、0 なら LCG の区切りの平均)
    pub ga_tslice: f64,
    /// 試作 `GAPALLOC` の `d`: 前に選んだ時の打ち切り値 (良くなったら成果 0 の腕を試し直す)
    pub ga_zlast: Option<f64>,
}

impl Eff {
    /// 木の効率が LCG の効率より高いか (どちらも秒があり、木に成果があるときだけ比べる)
    fn tree_better(&self) -> bool {
        if self.t_lcg <= 0.0 || self.t_tree <= 0.0 || self.p_tree <= 0.0 {
            return false;
        }
        self.p_tree / self.t_tree > self.p_lcg / self.t_lcg
    }
}

/// 専用のスレッドと木の間の受け渡し箱
#[derive(Default)]
pub(crate) struct Shared {
    /// `ENOMOTO_MIP_LCGTCLK` ([`tclk`]): 区切りを木の手間の進みで止めるための状態 (この求解の木のスレッドが書く)
    pub(crate) tclk: Tclk,
    /// 試作 [`segfruit`]: 今の区切りの成果
    pub(crate) seg: Mutex<SegFruit>,
    /// 木の側が立てる: 止める
    pub stop: AtomicBool,
    /// [`lcghalt`]: `stop` と同時に立てる印。専用のスレッドの止める合図 ([`crate::cancel::install_halt`]) に置き、葉の LP などの
    /// LP の反復が見て抜ける (`stop` は LCG の探索しか見ない)
    pub halt: Arc<AtomicBool>,
    /// 診断: 専用のスレッドが今いる段 (0 = 区切りの外、1 = 区切りの頭、2 = CUBE の解き、3 = LCGPRIMAL の FJ の腕、4 = 壊して直す腕、
    /// 5 = 区切りの LCG の解き)。止める合図の後に待った秒が長いとき [`Handle::stop_join`] が出す
    pub(crate) step: AtomicU8,
    /// LCG が閉じた (打ち切り値より良い解がない、または実行不能)
    pub closed: Arc<AtomicBool>,
    /// 閉じたときの LCG の打ち切り値 (`f64` のビット、定数項を除く)。閉じた印の印 ([`super::knowscope`]、木の側で自分の刈りの上限と比べる)
    pub closed_u: AtomicU64,
    /// 診断 (`ENOMOTO_MIP_KNOWCLOSE` の `d`): 閉じたときの、LCG 自身の解の最良の値と、木が書いた打ち切り値 (`f64` のビット、定数項を除く)
    pub(crate) closed_best: AtomicU64,
    pub(crate) closed_lim: AtomicU64,
    /// 数え: tainted なので捨てた「閉じた」の回数と、初めに捨てた時刻 (求解の始めからの ms。0 はなし)
    pub(crate) dropped: AtomicU64,
    pub(crate) drop_at: AtomicU64,
    /// [`super::lcg::taint_ana_noshare`]: 専用のスレッドの探索役が決定全部の否定を大域の節とした (以後の節の効きを LCG の成果に数えない)
    pub(crate) neg_seen: AtomicBool,
    /// 段 2 の役 ([`ROLE_LCG`]・[`ROLE_TREE`])
    pub role: AtomicU8,
    /// 段 2: 入れ替わりのスレッドがいる (木のスレッドを起こした後に立つ)
    pub swing: AtomicBool,
    /// 試作 `ENOMOTO_MIP_CORE2` ([`super::core2`]): core の役のスレッドがこの枠 (LCG の役の 1 本分のコア) を使っている。
    /// 立つ間は LCG のスレッドも入れ替わりのスレッドも休む (既定では立たない)
    pub core_busy: AtomicBool,
    /// 試作 `GAPALLOC` の `n`: 役 [`ROLE_IMP`] で入れ替わりのスレッドが回す改善の腕 (1 = Local-MIP・2 = FJLCG の磨き)
    pub imp_arm: AtomicU8,
    /// `c`: 役を最後に LCG にしたときの区切りの数 (`stats[3]`)
    pub lcg_from_round: AtomicU64,
    /// 試作 `ENOMOTO_MIP_TREEGIVE` の `g` ([`super::hybrid::treegive`]): 木の 0 番のスレッドが送る、Global と確かめた長さ 2 の 0-1 の節
    /// (衝突の組。文字は `2j` = x_j = 1、`2j + 1` = x_j = 0)。区切りの頭で探索役の含意の表に足す
    pub tree_pairs: Mutex<Vec<(u32, u32)>>,
    /// `TREEGIVE` の数え: [受け取った組, 含意の表に新しく足した組]
    pub tg_st: [AtomicU64; 2],
    /// `TREEGIVE` の診断: 探索役の含意の表による [境界の変更, 矛盾] (区切りの終わりに写す、[`super::lcg::Engine::impl_hits`])
    pub tg_hits: [AtomicU64; 2],
    /// 試作 `ENOMOTO_MIP_CLAUSELEN` の `t` ([`super::clauselen`]): 木が送った Global の節 (長さによらない)。LCG のスレッドが区切りの頭で
    /// 出どころ「木」の印を付けて学んだ節の溜めに足す
    pub cl_in: Mutex<Vec<Vec<Lit>>>,
    /// 同: LCG の学んだ節の溜めの群ごとの数の写し (区切りの頭で書く。木が渡す長さの調節に読む)
    pub cl_grp: Mutex<Vec<[u64; 4]>>,
    /// 同の `h`: ヒューリスティクスの節のうち木の 0 番のスレッドが LCG へ回す Global のもの。
    /// LCG のスレッドが区切りの頭で出どころ「heur」の印を付けて足す
    pub cl_in_h: Mutex<Vec<Vec<Lit>>>,
    /// 段 2 の成果の勘定
    pub eff: Mutex<Eff>,
    /// 木の側が書く打ち切り値 (定数項を除いた目的の上界、f64 のビット)
    limit: AtomicU64,
    /// 0 番のスレッドが使った手間 (ticks、f64 のビット。取り込みのたびに書く)
    tree_ticks: AtomicU64,
    /// 木の側が書く好む値 (通し番号, 値)
    phase: Mutex<(u64, Vec<f64>)>,
    /// LCG から木へ: 学んだ節と見つけた最良の解
    out: Mutex<Outbox>,
    /// 診断: [LCG の秒 (µs), 衝突, 再スタート, 区切りの数, 学んだ節, 解, 閉じた時刻 (求解の始めからの ms、閉じなければ 0),
    /// 確かめられない葉, 葉の LP の数, 葉の LP の秒 (µs), 木が取り込んだ節, 木が取り込んだ解, 使った手間 (ticks),
    /// 葉の証明の行 (`f`), 証明の行なしで閉じた葉 (`f`)]
    /// 15: 根の段で空きのコアを待って休んだ秒 (µs、`i`)、16: 休んだ回数 (`i`)
    /// `q`: 17 待ち行列に出した葉の LP、18 補助が解いた数、19 補助の秒 (µs)、20 LCG のスレッドが区切りで自分で解いた数、
    /// 21 その秒 (µs)、22 待ち行列の長さの最大、23 出してから受け取るまでの遅れの和 (µs)、24 その最大 (µs)、25 証明から作った節の数、
    /// 26 その長さの和、27 答えの出なかった LP、28 区切りで補助の途中の LP を待った秒 (µs)、29 解の答え
    pub stats: [AtomicU64; 30],
    /// 診断 `ENOMOTO_MIP_LCGPROOF` (数えるだけ、[`Self::stat`] では 30 から): 30 決定の数、31 矛盾したときの決定の深さの和、32 その回数、33 その最大、
    /// 34 学んだ節 (木へ出す分) の長さの和、35 目的と打ち切りの行の伝播の矛盾、36 同じく締めた境界の数、37 段 2 の木の役で待った秒 (µs)、
    /// 38 LCG の秒のうち暫定解の値が今のもの (打ち切り値が変わってから) の秒 (µs)、39 打ち切り値が変わった回数
    pub pstats: [AtomicU64; 10],
    /// 打ち切り値の遅れ (診断、`z` の有無によらず数える): 0 木の暫定解が良くなってから LCG が締まった打ち切り値を使い始めるまでの数、
    /// 1 その遅れの和 (µs)、2 その最大 (µs)、3 LCG 自身の解で追い越して数えなかった数
    lim_stats: [AtomicU64; 4],
    /// 木と同じ打ち切り値の式 (0 番のスレッドが置く。[`Rule`])
    rule: Mutex<Option<Rule>>,
    /// 遅れの診断: 木の暫定解から出した打ち切り値のうち、LCG がまだ使っていないものの最小と、その最も早い時刻
    pend: Mutex<Option<(f64, Instant)>>,
    pend_on: AtomicBool,
    /// `ENOMOTO_MIP_RCROW` (既定 `re`) ([`super::rcrow`]): 木のスレッドが作った被約費用の行 (LCG のスレッドが区切りの頭で取り込む)
    rc_in: Mutex<Vec<super::rcrow::RcRow>>,
    /// 診断 `ENOMOTO_MIP_DEBUG_LEAFROW_TREE` ([`super::leafrow`]): 影の溜めだけに入れる木の行と、[作るのに使った µs, 影で何か出した回数]
    lr_in: Mutex<Vec<super::rcrow::RcRow>>,
    lr_st: [AtomicU64; 2],
    /// `RCROW` の数え: 0 作った行、1 作るのに使った秒 (µs、全スレッドの和)、2〜7 LCG の溜めの外の行の数え
    /// ([`super::lcg::Engine::lin_ext_stats`]: 足した, 重なり, 矛盾, 締め, 締め直し, 生きている。LCG のスレッドが区切りごとに写す)
    rc_st: [AtomicU64; 8],
    /// `RCROW`: 使うコアの数 (取り分の秒の勘定に使う)
    cores: AtomicU64,
    /// `q`: 葉の LP の待ち行列と答え
    q: LeafQ,
    /// `q`: 補助が解くための問題 (LCG のスレッドと同じもの)
    prob: std::sync::OnceLock<Arc<MipProblem>>,
    /// 試作 `ENOMOTO_MIP_LCGACT` ([`super::pseudocost::lcgact`]): LCG の探索役の活動度の写し (区切りごとに置く) と、その版
    act: std::sync::Mutex<Option<Arc<Vec<f64>>>>,
    act_ver: AtomicU64,
    /// 試作 `ENOMOTO_MIP_CUBE` ([`cube_on`]): 木のスレッドが出した依頼 (証明の段の開いたノードの仮定)
    pub(crate) cube_req: Mutex<VecDeque<CubeReq>>,
    /// 同: 閉じたノードの core (依頼したスレッドの番号, core, 頼った打ち切り値 (定数項を除く))。依頼したスレッドが取り出して衝突の節にする
    pub(crate) cube_ret: Mutex<Vec<(usize, Vec<Lit>, f64)>>,
    /// 同の数: 0 依頼, 1 試した, 2 閉じた (Unsat), 3 予算で止まった, 4 汚れ, 5 解, 6 閉じた回の秒 (µs), 7 試した秒 (µs), 8 木が節を入れた数, 9 core が空 (全体が閉じた)
    pub(crate) cube_st: [AtomicU64; 10],
    /// 同: 木が依頼を出したら立てる。専用のスレッドの探索の区切りを止める合図 (止めるときにも立てる)
    pub(crate) cube_kick: AtomicBool,
}

/// 試作 `ENOMOTO_MIP_CUBE` の依頼 1 つ
pub(crate) struct CubeReq {
    /// 依頼した木のスレッドの番号 (`pool_tid`)
    pub tid: usize,
    /// ノードの深さ (成果の物差し `g` の重み 0.5^深さ)
    pub depth: usize,
    /// 仮定 (整数列の境界のうち大域の境界より締まったもの)
    pub assum: Vec<Lit>,
}

/// 試作 `ENOMOTO_MIP_CUBE` (既定は切、analysis/cube_20261209 の段 1。親の依頼・利用者の案): 証明の段 (最後の暫定解の改善から
/// max(10 秒, 経過の 1 割) が過ぎた。暫定解がなければ求解の始めから) に、木のスレッドが手元の待ち行列の開いたノードのうち刈りの上限との差の
/// 小さいもの (LP では閉じにくいもの) の仮定を依頼に出す ([`Shared::cube_req`])。専用のスレッドは区切りを 1 つおきに依頼に使い、
/// 別の探索役 (根の定義域から作る。汚れたら作り直す) で `solve_under` を回す。閉じたら (Unsat) core を依頼したスレッドに返し
/// ([`Shared::cube_ret`])、そのスレッドは core を衝突の節にする (ノードを取り出したときに節の伝播で刈れる。ほかのノードにも効く)。
/// core が空なら全体が閉じた。学んだ節は今までどおり木へ出す。成果の物差し `g` には閉じたノードの 0.5^深さ を足す。
/// 値の文字はまだない (`1` など何でも)
pub(crate) fn cube_on() -> bool {
    static F: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *F.get_or_init(|| env_str!("ENOMOTO_MIP_CUBE").is_some_and(|v| !v.is_empty() && v != "0" && v != "off"))
}

/// `q`: 葉の LP の仕事 (番号, 葉の列の境界, 出したときの打ち切り値, 出した時刻)
struct Job {
    t: u64,
    lo: Vec<f64>,
    up: Vec<f64>,
    limit: f64,
    at: Instant,
}

/// `q`: 葉の LP の答え
enum Ans {
    /// 実行可能な解
    Feas(Vec<f64>),
    /// 実行不能・打ち切り以上 (証明の行から作った節があれば添える)
    Inf(Option<Vec<Lit>>),
    /// 答えが出なかった
    Unk,
}

/// `q`: 木のスレッドの補助の LP (問題の行だけの写し) と、その写しのメモリの守りの札
pub(crate) struct Helper {
    lp: Option<crate::simplex::mip_lp::TwoStageLp>,
    _tok: Option<crate::memguard::Token>,
}

#[derive(Default)]
struct LeafQ {
    jobs: Mutex<VecDeque<Job>>,
    /// (番号, 答え, 出した時刻)
    done: Mutex<Vec<(u64, Ans, Instant)>>,
    /// 補助が解いている途中の数 (`jobs` の錠の下で増やし、`done` に入れてから減らす)
    inflight: AtomicU64,
    cv: Condvar,
    cv_m: Mutex<()>,
}

#[derive(Default)]
struct Outbox {
    clauses: Vec<Vec<Lit>>,
    /// 試作 `ENOMOTO_MIP_TPOOL`: `clauses` の節ごとの LCG の側の LBD (足りない分は長さ)
    lbds: Vec<u32>,
    /// 診断 `ENOMOTO_MIP_LCGWASTE`: 学んだ節の全部 (長さの上限で落とす前)
    hist: Vec<Vec<Lit>>,
    sol: Option<(f64, Vec<f64>)>,
    /// `clauses` の印 ([`super::knowscope`]): 足したときの LCG の打ち切り値の最小 (定数項を除く。どの節もこれより良い解では成り立つ)
    u: Option<f64>,
    /// 出どころ「heur」の節 ([`super::conflict_pool::HeurClauses`]、[`Shared::push_heur`])。印 (打ち切り値) ごとに分けて持つ
    heur: Vec<super::conflict_pool::HeurClauses>,
}

impl Outbox {
    /// 節を足す (`lbd` は節ごとの LBD、0 なら長さ。`u` は足したときの LCG の打ち切り値)
    fn push(&mut self, cl: Vec<Vec<Lit>>, lbd: Vec<u32>, u: f64) {
        if !cl.is_empty() {
            self.u = Some(self.u.map_or(u, |v| v.min(u)));
        }
        for (k, c) in cl.into_iter().enumerate() {
            let l = lbd.get(k).copied().filter(|&v| v > 0).unwrap_or(c.len() as u32);
            self.lbds.push(l);
            self.clauses.push(c);
        }
    }
}

impl Shared {
    pub(crate) fn new(limit: f64, ticks: f64) -> Self {
        let s = Self::default();
        s.limit.store(limit.to_bits(), Ordering::Relaxed);
        s.tree_ticks.store(ticks.to_bits(), Ordering::Relaxed);
        s
    }
    /// 出どころ「heur」の節を木へ渡す (別のスレッドから。0 番のスレッドが LCG の節の取り込みと同じ区切りで
    /// [`super::solver::Solver::give_heur_clauses`] に入れる)
    pub(crate) fn push_heur(&self, h: super::conflict_pool::HeurClauses) {
        if !h.cl.is_empty() {
            self.out.lock().unwrap().heur.push(h);
        }
    }
    /// 木の側: 出どころ「heur」の節を取る
    pub(crate) fn take_heur(&self) -> Vec<super::conflict_pool::HeurClauses> {
        std::mem::take(&mut self.out.lock().unwrap().heur)
    }
    /// 木の側: 打ち切り値を書く (良くなったときだけ)
    pub(crate) fn post_limit(&self, v: f64) {
        let _ = self.limit.fetch_update(Ordering::Relaxed, Ordering::Relaxed, |b| (v < f64::from_bits(b)).then_some(v.to_bits()));
    }
    pub(crate) fn limit(&self) -> f64 {
        f64::from_bits(self.limit.load(Ordering::Relaxed))
    }
    /// 試作 `LCGNBR` ([`super::lcgnbr`]): 今の活動度の写し (版によらず。なければ `None`)
    pub(crate) fn act_now(&self) -> Option<Arc<Vec<f64>>> {
        self.act.lock().unwrap().clone()
    }
    /// 試作 `ENOMOTO_MIP_LCGACT`: 木の側。版 `ver` より新しい活動度の写しがあれば返して `ver` を進める
    pub(crate) fn act_since(&self, ver: &mut u64) -> Option<Arc<Vec<f64>>> {
        let v = self.act_ver.load(Ordering::Acquire);
        if v == *ver {
            return None;
        }
        *ver = v;
        self.act.lock().unwrap().clone()
    }
    /// 木の側 (0 番のスレッド): 打ち切り値の式を置く (格子・刻みが変わりうるので区切りごとに置き直す)
    pub(super) fn set_rule(&self, r: Rule) {
        *self.rule.lock().unwrap() = Some(r);
    }
    /// 木と同じ式で、目的値 `z` (定数項を含む) の解の打ち切り値 (定数項なし。式がまだなければ `None`、試作 `ENOMOTO_MIP_CORE2`)
    pub(crate) fn rule_limit(&self, z: f64) -> Option<f64> {
        (*self.rule.lock().unwrap()).map(|r| r.limit(z))
    }
    /// 木の側 (どのスレッドからでも): 目的値 `z` (定数項を含む) の暫定解が見つかった。木と同じ式で締めた打ち切り値を、`z` なら
    /// その場で書く。遅れの診断のため、LCG がまだ使っていない値と時刻を控える (`z` の有無によらず)
    pub(crate) fn note_incumbent(&self, z: f64) {
        super::tjit(6);
        let Some(r) = *self.rule.lock().unwrap() else { return };
        let v = r.limit(z);
        // 渡し済みの値以上なら何もしない (`z` では、その場で書いた値に届いている)
        if !(v < self.limit()) {
            return;
        }
        {
            let mut g = self.pend.lock().unwrap();
            let now = Instant::now();
            *g = Some(match *g {
                Some((v0, t0)) => (v0.min(v), t0),
                None => (v, now),
            });
            self.pend_on.store(true, Ordering::Release);
        }
        if has('z') {
            self.post_limit(v);
        }
    }
    /// `ENOMOTO_MIP_RCROW` (既定 `re`) (木の側、どのスレッドからでも): 行を作ってよいか。作る秒の和が、(外の行が LCG で使われた数 + 1) /
    /// (それ + LCG の矛盾の数 + 1) × `budget_secs` (求解の秒 × スレッド数) 以下のときだけ (閾値なし)
    pub(crate) fn rc_allow(&self, elapsed: f64) -> bool {
        self.rc_allow_by(elapsed, self.rc_st[4].load(Ordering::Relaxed) + self.rc_st[5].load(Ordering::Relaxed), self.rc_st[1].load(Ordering::Relaxed))
    }
    /// 診断 [`super::leafrow`] の木の行: [`Self::rc_allow`] と同じ取り分で作ってよいか
    pub(crate) fn lr_allow(&self, elapsed: f64) -> bool {
        self.rc_allow_by(elapsed, self.lr_st[1].load(Ordering::Relaxed), self.lr_st[0].load(Ordering::Relaxed))
    }
    pub(crate) fn lr_push(&self, row: Option<super::rcrow::RcRow>, us: u64) {
        self.lr_st[0].fetch_add(us, Ordering::Relaxed);
        self.lr_in.lock().unwrap().extend(row);
    }
    fn rc_allow_by(&self, elapsed: f64, used: u64, us: u64) -> bool {
        let budget_secs = elapsed * self.cores.load(Ordering::Relaxed).max(1) as f64;
        if self.closed.load(Ordering::Relaxed) {
            return false;
        }
        let used = used as f64;
        let conf = self.stats[1].load(Ordering::Relaxed) as f64;
        let spent = us as f64 * 1e-6;
        spent <= (used + 1.0) / (used + conf + 1.0) * budget_secs
    }
    /// `ENOMOTO_MIP_RCROW` (既定 `re`) (木の側): 作った行を渡す (`us` は作るのに使った µs。行がなくても秒は数える)
    pub(crate) fn rc_push(&self, row: Option<super::rcrow::RcRow>, us: u64) {
        self.rc_st[1].fetch_add(us, Ordering::Relaxed);
        if let Some(r) = row {
            self.rc_st[0].fetch_add(1, Ordering::Relaxed);
            self.rc_in.lock().unwrap().push(r);
        }
    }

    /// LCG の側: 打ち切り値を使うときに、控えた値に届いていれば遅れを数える (`own` は LCG 自身の解の打ち切り値)
    fn note_use(&self, cur: f64, own: f64) {
        if !self.pend_on.load(Ordering::Acquire) {
            return;
        }
        let mut g = self.pend.lock().unwrap();
        let Some((v, t)) = *g else { return };
        let tol = 1e-12 * v.abs().max(1.0);
        if cur <= v + tol {
            let dl = t.elapsed().as_micros() as u64;
            self.lim_stats[0].fetch_add(1, Ordering::Relaxed);
            self.lim_stats[1].fetch_add(dl, Ordering::Relaxed);
            self.lim_stats[2].fetch_max(dl, Ordering::Relaxed);
        } else if own <= v + tol {
            self.lim_stats[3].fetch_add(1, Ordering::Relaxed);
        } else {
            return;
        }
        *g = None;
        self.pend_on.store(false, Ordering::Release);
    }
    /// 木の側: 0 番のスレッドが使った手間を書く
    pub(crate) fn post_ticks(&self, t: f64) {
        self.tree_ticks.store(t.to_bits(), Ordering::Relaxed);
    }
    fn tree_ticks(&self) -> f64 {
        f64::from_bits(self.tree_ticks.load(Ordering::Relaxed))
    }
    /// 木の側: 好む値を置く (暫定解が変わったとき)
    pub(crate) fn post_phase(&self, x: &[f64]) {
        let mut g = self.phase.lock().unwrap();
        g.0 += 1;
        g.1 = x.to_vec();
    }
    /// 木の側: LCG からの節と解を取り出す
    /// 木の側: 節・LBD・解と、節の印 (LCG の打ち切り値、定数項を除く。節がなければ無限) を取る
    pub(crate) fn take(&self) -> (Vec<Vec<Lit>>, Vec<u32>, Option<Vec<f64>>, f64) {
        let mut g = self.out.lock().unwrap();
        let cl = std::mem::take(&mut g.clauses);
        let lbds = std::mem::take(&mut g.lbds);
        let x = g.sol.take().map(|(_, x)| x);
        let u = g.u.take().unwrap_or(f64::INFINITY);
        self.stats[10].fetch_add(cl.len() as u64, Ordering::Relaxed);
        self.stats[11].fetch_add(u64::from(x.is_some()), Ordering::Relaxed);
        (cl, lbds, x, u)
    }
    pub(crate) fn stat(&self, i: usize) -> u64 {
        if i >= 30 {
            return self.pstats[i - 30].load(Ordering::Relaxed);
        }
        self.stats[i].load(Ordering::Relaxed)
    }
    /// 診断 `ENOMOTO_MIP_LCGWASTE`: 学んだ節の全部を取り出す
    pub(crate) fn take_hist(&self) -> Vec<Vec<Lit>> {
        std::mem::take(&mut self.out.lock().unwrap().hist)
    }
    /// `c`: 役が LCG になってから、LCG がまだ区切りを 1 つも終えていないか (入れ替わりのスレッドが手元のノードを持ったまま待つ間)
    pub(crate) fn lcg_first_round(&self) -> bool {
        self.stat(3) <= self.lcg_from_round.load(Ordering::Acquire)
    }
    /// 段 2: 役が LCG か (入れ替わりのスレッドが待つべきか)
    pub(crate) fn role_lcg(&self) -> bool {
        self.role.load(Ordering::Acquire) == ROLE_LCG || self.core_busy.load(Ordering::Acquire)
    }

    /// 段 2 (木の側、0 番のスレッドがノードごとに呼ぶ): 成果と木の秒を足し、木の役なら LCG に戻すかを決める。
    /// `now` は求解の始めからの秒、`w` は開いたノードの重み (全スレッド)、`cnt` は 0 番のスレッドで LCG の節が効いた数、
    /// `n_tree` は木のスレッドの数 (入れ替わりのスレッドを含む)、`gt` は木が締めた大域の境界の分 (`g` で使う)
    /// `tk0` は 0 番のスレッドの手間 ([`crate::ticks::total`]、`GAPALLOC` の `m` の木の切れに使う)
    #[allow(clippy::too_many_arguments)]
    pub(crate) fn account(&self, now: f64, w: f64, cnt: u64, n_tree: usize, gt: f64, tk0: f64) {
        let mut e = self.eff.lock().unwrap();
        let lcg_role = self.role_lcg();
        let g = has('g');
        let pt0 = e.p_tree;
        if let Some((t0, w0, c0)) = e.prev {
            let away = lcg_role || self.role.load(Ordering::Acquire) == ROLE_IMP;
            let busy = if away && self.swing.load(Ordering::Relaxed) { n_tree.saturating_sub(1) } else { n_tree };
            e.t_tree += (now - t0).max(0.0) * busy as f64;
            if g {
                // `g`: 重みの減りは、それまでの最小より下がった分だけ数える (ノードがスレッドの間を渡る途中で重みが一時に増減する分を
                // 何度も数えない。全部で始めの重み (1) を越えない)。LCG の節が効いた間の減りは、節を学んだときに数えたので足さない
                let m = e.wmin.unwrap_or(w0);
                if w < m {
                    if cnt == c0 {
                        e.p_tree += m - w;
                        e.g_tree[0] += m - w;
                    }
                    e.wmin = Some(w);
                } else if e.wmin.is_none() {
                    e.wmin = Some(m);
                }
            } else if w < w0 {
                if cnt > c0 && !self.neg_seen.load(Ordering::Relaxed) {
                    e.p_lcg += w0 - w;
                } else {
                    e.p_tree += w0 - w;
                }
            }
        }
        if g {
            // 締めの分が減ったら (0 番のスレッドの定義域が作り直された) 数え直す
            if let Some(g0) = e.prev_gt.filter(|&g0| gt >= g0) {
                let d = gt - g0;
                e.p_tree += d;
                e.g_tree[1] += d;
            }
            e.prev_gt = Some(gt);
        }
        e.prev = Some((now, w, cnt));
        if segfruit() {
            let last = *e.tree_last.get_or_insert(now);
            e.tree_gap = e.tree_gap.max(now - last);
            if e.p_tree > pt0 {
                e.tree_last = Some(now);
            }
            if lcg_role && self.swing.load(Ordering::Relaxed) {
                let s = self.seg.lock().unwrap();
                if s.on && now - s.last > e.tree_gap.max(s.last - s.t0) {
                    let (pl, tl) = (e.p_lcg + s.gain, e.t_lcg + (now - s.t0));
                    if e.t_tree > 0.0 && tl > 0.0 && e.p_tree / e.t_tree > pl / tl && !self.tclk.stop.swap(true, Ordering::Relaxed) && super::hybrid::lcgmem() {
                        eprintln!("MIP: LCGSEGFRUIT stop at {now:.2}s: segment {:.2}s, last fruit {:.2}s ago, gain {:.3e}, tree gap {:.2}s, tree {:.3e}/s, lcg {:.3e}/s", now - s.t0, now - s.last, s.gain, e.tree_gap, e.p_tree / e.t_tree, pl / tl);
                    }
                }
            }
        }
        // 試作 `GAPALLOC` の `m` (段 2 の始め、HEAD5 経由の利用者の方針): 木の役の間、木の切れ (LCG の区切りの手間の平均、0 番のスレッドの手間で
        // 数える) ごとに、その切れの木の成果 (`p_tree` の増え) と木のスレッドの手間 (0 番のスレッドの手間 × 木のスレッドの数) を木の腕に記して、
        // 次の腕を成果 ÷ 手間の Thompson 抽出 (1T の GAPALLOC と同じ `ShareAlloc`、割り引きは開いたノードの重みの比) で選ぶ。
        // 前の形の「暫定解が変わった・待ちが倍になったら LCG に戻す」の決め打ちは使わない
        if super::gapalloc::has('m') {
            if self.role.load(Ordering::Acquire) == ROLE_TREE && !self.closed.load(Ordering::Relaxed) {
                let p_now = e.p_tree;
                match e.ga_ts {
                    None => e.ga_ts = Some((tk0, p_now)),
                    Some((k0, p0)) => {
                        let unit = if e.ga_lt.1 > 0 { e.ga_lt.0 / e.ga_lt.1 as f64 } else { 0.0 };
                        let slice = if super::gapalloc::has('s') && e.ga_tslice > 0.0 { e.ga_tslice } else { unit };
                        if tk0 - k0 >= slice {
                            let ga = e.ga.get_or_insert_with(|| super::gapalloc::ShareAlloc::new(2, 0x6A9C_110C_5EED_0002));
                            ga.note(0, (p_now - p0).max(0.0), (tk0 - k0).max(1.0) * n_tree.max(1) as f64);
                            // `s` (HEAD5 経由の利用者の方針、1T の木の切れの直しと同じ形): 次の木の切れ = 直前の木の 1 回 × 2 × 効率の取り分
                            // (木の成果 ÷ 手間を改善の集まりと比べる。成果の率には全部の腕の 1 回の平均を 1 回分の事前として足す)。最初は LCG の
                            // 1 区切りの平均 (自然な単位)。LCG の区切りの平均のままだと、木の切れが短すぎて閉じた重みがほぼ 0 のまま数回で
                            // 成果なしと見られ、木の腕が選ばれなくなった (pk1・timtab1 4T の mn で木 4 回・改善 1 万回)
                            let new_ts = if super::gapalloc::has('s') {
                                let (tg, tn) = (ga.tgain[0] + ga.tgain[1], (ga.n[0][0] + ga.n[1][0]) as f64);
                                let m = tg / (tn + 1.0);
                                let mt = (ga.tticks[0] + ga.tticks[1]) / (tn + 1.0);
                                let rate = |i: usize| (ga.tgain[i] + m) / (ga.tticks[i] + mt).max(1.0);
                                let (rt, ri) = (rate(0), rate(1));
                                let eff = if rt + ri > 0.0 { rt / (rt + ri) } else { 0.5 };
                                Some(((tk0 - k0) * 2.0 * eff).max(unit).max(1.0))
                            } else {
                                None
                            };
                            // `n`: 2 段の選び (上の段 木 / 改善の集まり、下の段 LCG・Local-MIP・FJLCG の磨き)
                            let role = if super::gapalloc::has('n') { self.ga_choose(&mut e, w) } else if ga.pick(&[true, true], w) == 1 { ROLE_LCG } else { ROLE_TREE };
                            if role == ROLE_IMP {
                                e.ga_ts = None;
                                self.role.store(ROLE_IMP, Ordering::Release);
                            } else if role == ROLE_LCG {
                                e.ga_ts = None;
                                e.flips[1] += 1;
                                self.lcg_from_round.store(self.stat(3), Ordering::Release);
                                if harm_on() {
                                    let q = [e.p_lcg, e.p_tree, e.t_lcg, e.t_tree];
                                    e.flip_log.push((now, 1, q));
                                }
                                self.role.store(ROLE_LCG, Ordering::Release);
                            } else {
                                e.ga_ts = Some((tk0, p_now));
                            }
                            if let Some(v) = new_ts {
                                e.ga_tslice = v;
                            }
                        }
                    }
                }
            }
            return;
        }
        // 木の役のとき: LCG の効率が高い、暫定解 (打ち切り値) が変わった、待ちが倍になったら LCG に戻す
        if !lcg_role && !self.closed.load(Ordering::Relaxed) {
            let back = !e.tree_better() || self.limit_z() != e.parked_z || now - e.parked_at >= e.parked_at;
            if back {
                e.flips[1] += 1;
                self.lcg_from_round.store(self.stat(3), Ordering::Release);
                if harm_on() {
                    let q = [e.p_lcg, e.p_tree, e.t_lcg, e.t_tree];
                    e.flip_log.push((now, 1, q));
                }
                self.role.store(ROLE_LCG, Ordering::Release);
            }
        }
    }
}

/// `g`: LCG の学んだ節の重み。長さ 2 以上は (1/2)^長さ。長さ 1 (大域の境界の締め) は、このスレッドが控えた大域の範囲のうち除いた割合
/// ([`super::domain::vol_cut`]。0-1 列の固定は 1/2 で (1/2)^1 と同じ。整数列を 1 ずつ締める節は、範囲の値の数で割った分になる)
pub(crate) struct GainW {
    lo: Vec<f64>,
    up: Vec<f64>,
    /// 数えた節 (文字の並びのハッシュ)。同じ節を学び直しても除く空間は増えないので 2 回目からは 0 (assign1-5-8 の 4T では、
    /// 20 秒で同じ長さ 3 の節を 29345 回学び直していた)
    seen: crate::fixhash::HashSet<u64>,
    /// 学び直した (2 回目からの) 節の数 (診断)
    dup: u64,
    /// `u`: まだ除いていない割合の見積り (始め 1)。節の重み w を独立と見なし、成果を r·w、r ← r·(1 − w) とする
    rem: f64,
    union: bool,
}

impl GainW {
    fn new(p: &MipProblem) -> Self {
        Self { lo: p.col_lo.clone(), up: p.col_up.clone(), seen: Default::default(), dup: 0, rem: 1.0, union: has('u') }
    }
    /// 試作 `LCGLPARM` ([`super::lcglparm`]): `u` の形 (和集合の見積り) にいつもする
    pub(crate) fn new_union(p: &MipProblem) -> Self {
        Self { union: true, ..Self::new(p) }
    }
    /// 節の成果 (`u` なら和集合の見積りの増分)
    pub(crate) fn weight(&mut self, p: &MipProblem, c: &[Lit]) -> f64 {
        let w = self.weight0(p, c).clamp(0.0, 1.0);
        if !self.union {
            return w;
        }
        let d = self.rem * w;
        self.rem -= d;
        d
    }
    /// 閉じたときの成果 (`u` なら残りの割合の全部、さもなくば 1)
    pub(crate) fn close(&mut self) -> f64 {
        if !self.union {
            return 1.0;
        }
        std::mem::replace(&mut self.rem, 0.0)
    }
    fn weight0(&mut self, p: &MipProblem, c: &[Lit]) -> f64 {
        use std::hash::{Hash, Hasher};
        let mut ks: Vec<(usize, bool, u64)> = c.iter().map(|&(j, u, v)| (j, u, v.to_bits())).collect();
        ks.sort_unstable();
        let mut hs = std::collections::hash_map::DefaultHasher::new();
        ks.hash(&mut hs);
        if !self.seen.insert(hs.finish()) {
            self.dup += 1;
            return 0.0;
        }
        if c.len() != 1 {
            return crate::mip::half_pow(c.len().min(2000) as i32);
        }
        // 衝突の文字 (j, upper, v) は「x_j <= v (upper) / x_j >= v は成り立たない」: 否定は x_j >= floor(v)+1 / x_j <= ceil(v)-1 (整数列)
        let (j, upper, v) = c[0];
        if j >= p.n {
            return 0.0;
        }
        let int = p.is_int[j];
        let (l0, u0) = (self.lo[j], self.up[j]);
        let (l1, u1) = if upper { ((if int { v.floor() + 1.0 } else { v }).max(l0), u0) } else { (l0, (if int { v.ceil() - 1.0 } else { v }).min(u0)) };
        let w = super::domain::vol_cut(int, l0, u0, l1, u1);
        self.lo[j] = l1;
        self.up[j] = u1;
        w
    }
}

/// 専用のスレッドの手綱 (落とすと止めて待つ)
pub(crate) struct Handle {
    pub sh: Arc<Shared>,
    th: Option<std::thread::JoinHandle<()>>,
    _mg: Option<crate::memguard::Token>,
}

/// 診断 `ENOMOTO_MIP_LCGHARM` (既定は切、解き方は変えない。analysis/lcgharm_20261210): 役の入れ替えの時刻を `LCGHARM flips:` の行に、
/// 木の 0 番のスレッドで LCG の節が使われた数を `MIP: LCGHARM tree:` の行に出す
/// `ENOMOTO_MIP_LCGHARM` の数え: [0 番のスレッドの成果の勘定 (`account` と開いた重みの和) の回数, その ns, 入れ替わりのスレッドが役 LCG で
/// ノードを手放した回数, 手放したノードの数, `c` で持ったまま待って木に戻った回数, `c` で待った後に手放した回数,
/// `w` の突き合わせの回数, その相対の差の最大 (f64 のビット)]。`report` で出して 0 に戻す
pub(crate) static HARM: [AtomicU64; 8] = [const { AtomicU64::new(0) }; 8];

pub(crate) fn harm_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_LCGHARM").is_some_and(|v| !matches!(v, "" | "0" | "off")))
}

/// 診断の行 (`LCGTHREAD: {...}`、標準エラー)。止めて待った後に 1 回出す (再スタートがあれば求解ごとに出る。最後の行が最後の求解)
fn report(sh: &Shared) {
    let s = |i| sh.stat(i);
    let l = |i: usize| sh.lim_stats[i].load(Ordering::Relaxed);
    let r = |i: usize| sh.rc_st[i].load(Ordering::Relaxed);
    let e = sh.eff.lock().unwrap().clone();
    // 試作 `GAPALLOC` の `m`・`n`: 上の段・下の段の腕の数え
    if super::gapalloc::has('m') {
        let up = e.ga.as_ref().map_or(String::new(), |g| g.line(&["tree", if super::gapalloc::has('n') { "improve" } else { "LCG" }]));
        let low = e.ga_low.as_ref().map_or(String::new(), |g| g.line(&["LCG", "Local-MIP", "FJLCG-polish"]));
        eprintln!("MIP: GAPALLOC m (LCGTHREAD): upper: {up}; lower: {low}");
    }
    if super::hybrid::treegive('g') || harm_on() {
        let l = |i: usize| sh.tg_st[i].load(Ordering::Relaxed);
        let hh = |i: usize| sh.tg_hits[i].load(Ordering::Relaxed);
        eprintln!("LCGTREEGIVE: {{\"recv\": {}, \"added\": {}, \"impl_changes\": {}, \"impl_conflicts\": {}}}", l(0), l(1), hh(0), hh(1));
    }
    if harm_on() {
        let v: Vec<String> = e.flip_log.iter().take(400).map(|(t, d, q)| format!("[{t:.3}, {d}, {:.4e}, {:.4e}, {:.3}, {:.3}]", q[0], q[1], q[2], q[3])).collect();
        let h: Vec<u64> = HARM.iter().map(|a| a.swap(0, Ordering::Relaxed)).collect();
        eprintln!("LCGHARM flips: {{\"n\": {}, \"acct_n\": {}, \"acct_secs\": {:.4}, \"donate_ev\": {}, \"donate_nodes\": {}, \"held_back\": {}, \"held_then_donated\": {}, \"w_checks\": {}, \"w_maxrel\": {:.3e}, \"log\": [{}]}}", e.flip_log.len(), h[0], h[1] as f64 * 1e-9, h[2], h[3], h[4], h[5], h[6], f64::from_bits(h[7]), v.join(", "));
    }
    diag_log!(
        "LCGTHREAD: {{\"lcg_secs\": {:.3}, \"conflicts\": {}, \"restarts\": {}, \"rounds\": {}, \"learned\": {}, \"solutions\": {}, \"closed_at\": {}, \"unknown_leaves\": {}, \"leaf_lps\": {}, \"leaf_lp_secs\": {:.3}, \"tree_clauses\": {}, \"tree_sols\": {}, \"ticks\": {}, \"leaf_proofs\": {}, \"leaf_closed_noproof\": {}, \"p_lcg\": {:.4e}, \"p_tree\": {:.4e}, \"t_lcg\": {:.3}, \"t_tree\": {:.3}, \"to_tree\": {}, \"to_lcg\": {}, \"root_wait_secs\": {:.3}, \"root_waits\": {}, \"q_jobs\": {}, \"q_helped\": {}, \"q_help_secs\": {:.3}, \"q_self\": {}, \"q_self_secs\": {:.3}, \"q_maxlen\": {}, \"q_delay_avg\": {:.4}, \"q_delay_max\": {:.4}, \"q_nogoods\": {}, \"q_nogood_len_avg\": {:.2}, \"q_unknown\": {}, \"q_wait_secs\": {:.3}, \"q_sols\": {}, \"lim_delays\": {}, \"lim_delay_avg\": {:.4}, \"lim_delay_max\": {:.4}, \"lim_overtaken\": {}, \"g_lcg\": [{:.4e}, {:.4e}], \"g_tree\": [{:.4e}, {:.4e}], \"g_dup\": {}, \"rc_made\": {}, \"rc_make_secs\": {:.3}, \"rc_added\": {}, \"rc_dup\": {}, \"rc_conflicts\": {}, \"rc_tightened\": {}, \"rc_retargets\": {}, \"rc_live\": {}, \"dropped\": {}, \"drop_at\": {}, \"work_cap\": {}}}",
        s(0) as f64 * 1e-6,
        s(1),
        s(2),
        s(3),
        s(4),
        s(5),
        if s(6) > 0 { format!("{:.3}", s(6) as f64 * 1e-3) } else { "null".into() },
        s(7),
        s(8),
        s(9) as f64 * 1e-6,
        s(10),
        s(11),
        s(12),
        s(13),
        s(14),
        e.p_lcg,
        e.p_tree,
        e.t_lcg,
        e.t_tree,
        e.flips[0],
        e.flips[1],
        s(15) as f64 * 1e-6,
        s(16),
        s(17),
        s(18),
        s(19) as f64 * 1e-6,
        s(20),
        s(21) as f64 * 1e-6,
        s(22),
        if s(17) > 0 { s(23) as f64 * 1e-6 / s(17) as f64 } else { 0.0 },
        s(24) as f64 * 1e-6,
        s(25),
        if s(25) > 0 { s(26) as f64 / s(25) as f64 } else { 0.0 },
        s(27),
        s(28) as f64 * 1e-6,
        s(29),
        l(0),
        if l(0) > 0 { l(1) as f64 * 1e-6 / l(0) as f64 } else { 0.0 },
        l(2) as f64 * 1e-6,
        l(3),
        e.g_lcg[0],
        e.g_lcg[1],
        e.g_tree[0],
        e.g_tree[1],
        e.g_dup,
        r(0),
        r(1) as f64 * 1e-6,
        r(2),
        r(3),
        r(4),
        r(5),
        r(6),
        r(7),
        sh.dropped.load(Ordering::Relaxed),
        sh.drop_at.load(Ordering::Relaxed) as f64 * 1e-3,
        super::domain::LCG_WORK_CAP.load(Ordering::Relaxed)
    );
}

impl Handle {
    pub(crate) fn stop_join(&mut self) {
        self.sh.stop.store(true, Ordering::Relaxed);
        self.sh.halt.store(true, Ordering::Relaxed);
        self.sh.cube_kick.store(true, Ordering::Relaxed);
        self.sh.tclk.stop.store(true, Ordering::Relaxed);
        if let Some(t) = self.th.take() {
            let (t0, step) = (Instant::now(), self.sh.step.load(Ordering::Relaxed));
            // `i` の休み ([`std::thread::park_timeout`]) から起こす
            t.thread().unpark();
            let _ = t.join();
            // 診断: 止める合図から 1 秒より長く待ったら、そのときの段を出す (savsched1 の 4T で求解の終わりが約 110 秒遅れた件、
            // analysis/rowsymh_20261210 の 11 節。どこで合図・期限を見ていないかを突き止めるため)
            let w = t0.elapsed().as_secs_f64();
            // 診断 ([`super::overrun`]): 長く待ったら上限の超過の印にも置く
            if w > 1.0 {
                super::overrun::mark(&format!("LCG thread joined {w:.2}s after the stop (step {step})"));
            }
            if w > 1.0 && env_str!("ENOMOTO_MIP_LOG").is_some() {
                eprintln!("MIP: LCGTHREAD: waited {w:.2}s for the thread to stop (step {step} at the stop signal)");
            }
            report(&self.sh);
        }
    }
}

impl Drop for Handle {
    fn drop(&mut self) {
        self.stop_join();
    }
}

/// 探索役から専用のスレッドへの問い合わせ (自分の LP で葉の連続列を解く)
struct H<'a> {
    p: &'a MipProblem,
    sh: &'a Shared,
    lp: Option<crate::simplex::mip_lp::TwoStageLp>,
    /// LCG 自身の解の最良の値 (定数項なし)
    best: f64,
    /// LCG 自身の解の打ち切り値 (定数項なし。`o` なら木と同じ式で締めた値、そうでなければ `best`)
    own_lim: f64,
    deadline: Option<Instant>,
    x0: Vec<f64>,
    /// `q`: 葉の LP を待ち行列に出す。出した番号の最大
    queue: bool,
    next_t: u64,
    /// `q`: 前の受け取りでそろえた番号と、受け取りを待たずに出してよい数 (補助のスレッドの数 = 並べて解ける数)。
    /// 答え待ちがこの数に届いたら、その区切りを止める合図 `rstop` を立てる (答えの強い節・解が LCG に届かないまま先へ進みすぎないように)
    synced: u64,
    window: u64,
    rstop: &'a AtomicBool,
    /// 試作 `LCGLPARM` ([`super::lcglparm`]): 途中の段の LP (腕 1 の区切りだけ解く。LP は葉の LP と同じ置き場 `lp`)
    nlp: super::lcglparm::NodeLp,
    /// 求解の始めの時刻 (試作 [`segfruit`])
    t0: Instant,
}

/// 葉の LP の結果 (証明の行は (係数, 右辺, 数値の誤差の見積もり))。前処理の LCG の葉 ([`super::prelcg`] の `q`) も使う
pub(crate) enum LeafLp {
    Feas(Vec<f64>),
    Inf(Option<(Vec<(usize, f64)>, f64, f64)>),
    Unk,
}

/// 葉 (整数列を `lo` に固めた境界 `lo`・`up`) の連続列を LP で解く。`x0` は連続列の初めの値 (LP を解かない問題で使う)。
/// `fp` (`f` の形) なら連続列も葉の境界にし、実行不能・打ち切り以上なら証明の行を作る。`lp_slot` が空なら問題の全部の行で LP を作る
/// (呼び手が先に入れておけば、その LP (行を絞ったもの・基底を置いたもの) を使う。行は問題の行の部分でよい)
#[allow(clippy::too_many_arguments)]
pub(crate) fn solve_leaf(lp_slot: &mut Option<crate::simplex::mip_lp::TwoStageLp>, p: &MipProblem, lo: &[f64], up: &[f64], x0: &[f64], limit: f64, deadline: Option<Instant>, lp_stats: Option<&Shared>, fp: bool) -> LeafLp {
    let mut x: Vec<f64> = (0..p.n).map(|j| if p.is_int[j] { lo[j] } else { x0.get(j).copied().unwrap_or(lo[j]).clamp(lo[j], up[j]) }).collect();
    // 連続列の値が葉の LP の最適か (LP が最適で終わらなかったときの `x` は始めの点のまま)
    let mut opt = true;
    if !p.is_int.iter().all(|&b| b) {
        let lp = lp_slot.get_or_insert_with(|| crate::simplex::mip_lp::TwoStageLp::new_arc(&p.col_lo, &p.col_up, &p.cost, p.rows.arc(), &p.row_lo, &p.row_up));
        // `f`: 連続列も葉の定義域の範囲にする (証明の行が葉の境界で破れるように。試作 `LCGF` と同じ)。`f` なしは元の境界
        // (今の既定の `resolve_continuous` と同じ)
        for j in 0..p.n {
            let (l, u) = if p.is_int[j] {
                (lo[j], lo[j])
            } else if fp {
                (lo[j], up[j])
            } else {
                (p.col_lo[j], p.col_up[j])
            };
            lp.set_col_bounds(j, l, u);
        }
        let t = Instant::now();
        let st = lp.solve(&SolveLimits { deadline, ..Default::default() });
        if let Some(sh) = lp_stats {
            sh.stats[8].fetch_add(1, Ordering::Relaxed);
            sh.stats[9].fetch_add(t.elapsed().as_micros() as u64, Ordering::Relaxed);
        }
        opt = st == LpStatus::Optimal;
        match st {
            LpStatus::Optimal => {
                let y = lp.col_values();
                for j in 0..p.n {
                    if !p.is_int[j] {
                        x[j] = y[j];
                    }
                }
                if fp && p.objective(&x) - p.offset >= limit {
                    return LeafLp::Inf(proof_row(lp, p, &lp.row_duals(), true, limit, lo, up));
                }
            }
            // 際どい実行不能は信用しない ([`super::solver::leaf_farkas_marginal`])
            LpStatus::Infeasible if fp && super::solver::leaf_farkas_marginal(&*lp, p) => return LeafLp::Unk,
            LpStatus::Infeasible if fp => {
                let r = lp.farkas_ray().and_then(|y| {
                    let neg: Vec<f64> = y.iter().map(|v| -v).collect();
                    proof_row(lp, p, &y, false, limit, lo, up).or_else(|| proof_row(lp, p, &neg, false, limit, lo, up))
                });
                return LeafLp::Inf(r);
            }
            _ => {}
        }
    }
    // 最適でない点が打ち切り値に届かなくても、良い解がないとは言えない ([`super::lcg::leaf_open`])
    if p.is_feasible(&x, FEASTOL) && (opt || p.objective(&x) - p.offset < limit || !super::lcg::leaf_open()) {
        LeafLp::Feas(x)
    } else {
        LeafLp::Unk
    }
}

/// `q`: 証明の行 `Σ a x <= rhs` (葉の境界 `lo`・`up` で破れている) から節 (成り立たない文字の組) を作る。
/// 連続列は問題の境界で最小活動量に入れ (無限なら作らない)、整数列は葉の境界の文字 (a > 0 なら x >= lo、a < 0 なら x <= up) から始め、
/// 外しても (その列を問題の境界に戻しても) 最小活動量が右辺を誤差の見積もりを越えて超えたままのものを、外す幅の小さい順に落とす
fn proof_nogood(p: &MipProblem, coefs: &[(usize, f64)], rhs: f64, tol: f64, lo: &[f64], up: &[f64]) -> Option<Vec<Lit>> {
    let mut minact = 0.0f64;
    let mut cand: Vec<(f64, Lit)> = Vec::new();
    for &(j, a) in coefs {
        let (b, g) = if a > 0.0 { (lo[j], p.col_lo[j]) } else { (up[j], p.col_up[j]) };
        if p.is_int[j] {
            minact += a * b;
            let gain = a * b - a * g;
            if gain > 0.0 {
                cand.push((gain, (j, a < 0.0, b)));
            }
        } else {
            minact += a * g;
        }
    }
    let mut slack = minact - rhs - tol;
    if !(slack > 0.0 && slack.is_finite()) {
        return None;
    }
    cand.sort_by(|x, y| x.0.total_cmp(&y.0).then(x.1 .0.cmp(&y.1 .0)));
    let mut c: Vec<Lit> = Vec::new();
    for (gain, l) in cand {
        if gain < slack {
            slack -= gain;
        } else {
            c.push(l);
        }
    }
    (!c.is_empty()).then_some(c)
}

impl Host for H<'_> {
    fn limit(&self) -> f64 {
        // `q`: 全体の止める合図を区切りの合図にも写す (区切りの探索は区切りの合図だけを見る)
        if self.queue && self.sh.stop.load(Ordering::Relaxed) {
            self.rstop.store(true, Ordering::Relaxed);
        }
        let cur = self.sh.limit();
        self.sh.note_use(cur, self.own_lim);
        cur.min(self.own_lim)
    }
    fn on_learn(&mut self, len: usize) {
        if segfruit() {
            let w = crate::mip::half_pow(len.min(2000) as i32);
            let now = self.t0.elapsed().as_secs_f64();
            let mut s = self.sh.seg.lock().unwrap();
            s.gain += w;
            s.last = now;
        }
    }
    fn on_solution(&mut self, x: &[f64]) {
        let p = self.p;
        let z = p.objective(x) - p.offset;
        self.sh.stats[5].fetch_add(1, Ordering::Relaxed);
        if z < self.best {
            if segfruit() {
                self.sh.seg.lock().unwrap().last = self.t0.elapsed().as_secs_f64();
            }
            self.best = z;
            let r = if has('o') { *self.sh.rule.lock().unwrap() } else { None };
            let v = if super::knowscope::close_has('g') {
                r.map_or(z, |r| r.own(p.objective(x), z))
            } else {
                r.map_or(z, |r| r.limit(z + p.offset))
            };
            self.own_lim = self.own_lim.min(v);
            let mut g = self.sh.out.lock().unwrap();
            if g.sol.as_ref().is_none_or(|(z0, _)| z < *z0) {
                g.sol = Some((z, x.to_vec()));
            }
        }
    }
    fn node_lp(&mut self, d: &Domain, conflicts: u64) -> Leaf {
        if !super::lcglparm::on() {
            return Leaf::Unknown;
        }
        let lim = if self.nlp.on { self.limit() } else { f64::INFINITY };
        self.nlp.run(&mut self.lp, self.p, d, lim, self.deadline, conflicts)
    }
    fn leaf(&mut self, d: &Domain) -> Leaf {
        let p = self.p;
        // `q`: 連続列の残る葉は待ち行列に出して先へ進む
        if self.queue && !p.is_int.iter().all(|&b| b) {
            self.next_t += 1;
            let job = Job { t: self.next_t, lo: d.lo.clone(), up: d.up.clone(), limit: self.limit(), at: Instant::now() };
            let mut g = self.sh.q.jobs.lock().unwrap();
            g.push_back(job);
            self.sh.stats[17].fetch_add(1, Ordering::Relaxed);
            self.sh.stats[22].fetch_max(g.len() as u64, Ordering::Relaxed);
            if self.next_t - self.synced >= self.window {
                self.rstop.store(true, Ordering::Relaxed);
            }
            return Leaf::Pending(self.next_t);
        }
        let limit = self.limit();
        if super::lcglparm::on() {
            self.nlp.leaf();
        }
        let (ot, otk) = (Instant::now(), crate::ticks::total());
        let r = solve_leaf(&mut self.lp, p, &d.lo, &d.up, &self.x0, limit, self.deadline, Some(self.sh), has('f'));
        // 枠は木の手間の進みの予算 ([`Tclk`])。葉の LP の間に区切りの止める合図が立ったかも出す
        super::hybrid::leafover(
            "thread",
            crate::ticks::total() - otk,
            f64::from_bits(self.sh.tclk.target.load(Ordering::Relaxed)),
            ot.elapsed().as_secs_f64(),
            if self.sh.tclk.stop.load(Ordering::Relaxed) { "stop" } else { "run" },
        );
        match r {
            LeafLp::Feas(x) => Leaf::Feasible(x),
            LeafLp::Inf(r) => {
                self.sh.stats[if r.is_some() { 13 } else { 14 }].fetch_add(1, Ordering::Relaxed);
                // 試作 `ENOMOTO_MIP_LINLEARN`: 学ぶ行を安全側にするため、右辺に数値誤差の見積もりを足す (証明の行はこの右辺でも破れている)
                Leaf::Infeasible(r.map(|(c, rhs, tol)| (c, if super::linlearn::on() { rhs + tol } else { rhs })))
            }
            LeafLp::Unk => {
                self.sh.stats[7].fetch_add(1, Ordering::Relaxed);
                Leaf::Unknown
            }
        }
    }
}

/// LP の行の重み `y` から証明の行 `coefs x <= rhs` を作る (試作 `LCGF` の `lcg_proof_row` と同じ作り。LP は問題の行だけなので、
/// 大域の境界の代わりに問題の列の境界を使う)。`obj` なら双対証明 (`c - y A`、右辺 `limit - Σ y b`)、そうでなければ Farkas (`-y A`、右辺 `-Σ y b`)。
/// 固定された列と極小の係数は境界で右辺に移す。定義域 `d` で最小活動量が右辺を (数値誤差の見積もりを越えて) 超えていれば返す
pub(crate) fn proof_row(lp: &crate::simplex::mip_lp::TwoStageLp, p: &MipProblem, y: &[f64], obj: bool, limit: f64, lo: &[f64], up: &[f64]) -> Option<(Vec<(usize, f64)>, f64, f64)> {
    let nr = lp.num_rows();
    let m = y.iter().take(nr).fold(0.0f64, |m, v| m.max(v.abs()));
    if !(m > 0.0 && m.is_finite()) {
        return None;
    }
    let sc = if obj { 1.0 } else { 1.0 / m };
    let mut dv = if obj { p.cost.clone() } else { vec![0.0; p.n] };
    let (mut konst, mut num_err) = (0.0f64, 0.0f64);
    for (i, &yi0) in y.iter().enumerate().take(nr) {
        let yi = yi0 * sc;
        if yi.abs() <= 1e-12 {
            continue;
        }
        let (lo, up) = lp.row_bounds(i);
        let b = if yi > 0.0 { lo } else { up };
        if !b.is_finite() {
            continue;
        }
        konst += yi * b;
        num_err += yi.abs() * (1.0 + b.abs());
        for &(j, a) in lp.row_ref(i) {
            dv[j] -= yi * a;
        }
    }
    let dmax = dv.iter().fold(0.0f64, |m, v| m.max(v.abs()));
    if dmax <= 1e-9 {
        return None;
    }
    let mut coefs: Vec<(usize, f64)> = Vec::new();
    for (j, &dj) in dv.iter().enumerate() {
        if dj == 0.0 {
            continue;
        }
        let (gl, gu) = (p.col_lo[j], p.col_up[j]);
        if gl == gu || dj.abs() <= 1e-9 * dmax {
            let mm = if dj > 0.0 { dj * gl } else { dj * gu };
            if mm.is_finite() {
                konst += mm;
                num_err += dj.abs() * (1.0 + gl.abs().max(gu.abs()));
            } else if gl != gu {
                coefs.push((j, dj));
            }
            continue;
        }
        let b = if dj > 0.0 { lo[j] } else { up[j] };
        if b.is_finite() {
            num_err += dj.abs() * (1.0 + b.abs());
        }
        coefs.push((j, dj));
    }
    let rhs = if obj { limit - konst } else { -konst };
    let minact: f64 = coefs.iter().map(|&(j, a)| if a > 0.0 { a * lo[j] } else { a * up[j] }).sum();
    let tol = num_err * tunable!("ENOMOTO_T_MIP_PROOF_NUM_TOL", 1e-9, f64);
    super::leafrow::note_kind(obj, limit, rhs, tol);
    (minact.is_finite() && rhs.is_finite() && minact > rhs + tol).then_some((coefs, rhs, tol))
}

/// 専用のスレッドを起こす。`eng` は始めの探索役 (根の定義域から作ったもの、または外から渡すもの)。`start` は求解の始め (閉じた時刻・
/// 段 2 の勘定の時計)。`ticks0` は起こすまでに 0 番のスレッドが使った手間 (最初の区切りの手間)。写しのメモリを持てなければ `None`
#[allow(clippy::too_many_arguments)]
pub(crate) fn spawn(
    p: Arc<MipProblem>,
    mut eng: Engine,
    mut logic: Option<LogicView>,
    max_len: usize,
    limit: f64,
    deadline: Option<Instant>,
    start: Instant,
    ticks0: f64,
    cores: usize,
    cube_dom: Option<Domain>,
) -> Option<Handle> {
    let mg = if crate::memguard::on() {
        Some(crate::memguard::acquire(crate::memguard::Kind::Worker, crate::memguard::est_copy(p.m, p.n, p.nnz))?)
    } else {
        None
    };
    let sh = Arc::new(Shared::new(limit, ticks0));
    sh.cores.store(cores as u64, Ordering::Relaxed);
    let sh2 = sh.clone();
    // `q`: 葉の LP を待ち行列に出す (連続列のある問題だけ)
    let leafq = has('q') && !p.is_int.iter().all(|&b| b);
    if leafq {
        let _ = sh.prob.set(p.clone());
        eng.set_leaf_queue(true);
    }
    eng.set_dup_who(1);
    if super::clauselen::has('t') || super::clauselen::has('h') {
        eng.cl_on();
    }
    let stage2 = has('e');
    let gain_g = stage2 && has('g');
    // `i`: 根の段 (木のスレッドを起こす前) は空きのコアがあるときだけ回る
    let root_idle = stage2 && has('i');
    // `ENOMOTO_MIP_DLSTRICT` の `l` ([`super::dlstrict`]、analysis/ticksdl_20261208): 求解の期限をこのスレッドの期限にする ([`crate::cancel::with_deadline`])。
    // 葉の LP は `SolveLimits` の期限を見るが、基底のない大きい LP の始めの用意 (同時実行の写し・分解) はスレッドの期限しか見ず、
    // buildingenergy の 4T では期限の後に葉の LP が 2〜4 秒回って主の join を待たせていた。期限の前の動きは変えない
    let dl_l = if super::dlstrict('l') { deadline } else { None };
    let th = std::thread::Builder::new()
        .name("lcg".into())
        .spawn(crate::mip::domain::own(move || crate::cancel::with_deadline(dl_l, move || {
            // [`lcghalt`]: 木の側の止める合図をこのスレッドの止める合図にする (このスレッドはこの仕事だけをして終わるので戻さない)
            if lcghalt() {
                crate::cancel::install_halt(sh2.halt.clone());
            }
            let p = &*p;
            let sh = &*sh2;
            let obj: Vec<(usize, f64)> = (0..p.n).filter(|&j| p.cost[j] != 0.0).map(|j| (j, p.cost[j])).collect();
            let rstop = AtomicBool::new(false);
            let window = (cores.saturating_sub(1)).max(1) as u64;
            let mut h = H { p, sh, lp: None, best: f64::INFINITY, own_lim: f64::INFINITY, deadline, x0: Vec::new(), queue: leafq, next_t: 0, synced: 0, window, rstop: &rstop, nlp: Default::default(), t0: start };
            let mut seen = 0u64;
            // 試作 `LCGLPARM`: 普通の探索の区切りごとに、途中の段の LP を使うかを成果 ÷ 手間の Thompson 抽出で選ぶ
            let mut lparm = super::lcglparm::on().then(|| super::lcglparm::Arm::new(p, 0x4C50_4152_4D00_0004));
            let mut gw = GainW::new(p);
            // 1 区切りの手間: 前の区切りの間に 0 番のスレッドが使った手間 (最初は起こすまでの手間)。0 番のスレッドが取り込んでいなければ前のまま
            let mut budget = ticks0.max(f64::MIN_POSITIVE);
            let me = own_tid();
            // 試作 `ENOMOTO_MIP_CUBE`: 依頼を試す探索役 (根の定義域から作る) と、区切りを 1 つおきに依頼に使う印
            let mut ceng: Option<Engine> = None;
            // 依頼に使った秒と、依頼があってからの探索の秒 (依頼と探索に秒をおおよそ半分ずつ回す)
            let (mut cube_t, mut main_t) = (0.0f64, 0.0f64);
            let mut clogic: Option<LogicView> = cube_dom.as_ref().map(|d| LogicView::build(p, &d.global_lo, &d.global_up));
            // 根の段で空きを見直す間合い: 前の区切りの壁時計の秒 (最初は見張りと同じ 0.5 ms)
            let mut wait = std::time::Duration::from_micros(500);
            // 試作 `ENOMOTO_MIP_LCGPRIMAL` の `p`: 打ち切り値がない間は解探しの形 (覚えた値の初めは探索役の今の phase = LP 解)
            let lcgp_on = super::lcgprimal('p');
            if lcgp_on {
                eng.set_primal(p, true, None);
            }
            // 試作 `ENOMOTO_MIP_PARHOLD` ([`super::fj::free_cores`]、HEAD5・FnawU の wasteaudit 6 節): LCG のスレッドも空きのコアで動く worker の
            // 0 番 (空きが 0 の間、区切りの頭で休む。内点法の並列の分解の間など)
            super::fj::SEARCH_ID.with(|f| f.set(Some(0)));
            let sh3 = sh2.clone();
            super::fj::HOLD_STOP.with(|h| *h.borrow_mut() = Some(Box::new(move || sh3.stop.load(Ordering::Relaxed))));
            // `LCGPRIMAL` の `b`・`c` (腕 2・3): 暫定解がない間の区切りを「FJ の割り当てを仮定にして LCG で直す」1 回にする。LP 解は根の LP の後に
            // 木が置く好む値 (PRELCG の `K`、暫定解がない間)
            let mut ar: Option<super::lcgprimal::Ar> = (super::lcgprimal('b') || super::lcgprimal('c')).then(|| super::lcgprimal::Ar::new(p, &p.col_lo, &p.col_up, super::lcgprimal('c'), 0x2545_F491_4F6C_DD1D));
            let mut lp_x: Option<Vec<f64>> = None;
            // 暫定解がない間の区切りを、今の探索と回のどちらに使うか (成果 ÷ 秒、[`super::lcgprimal::Pick`])
            let mut pick = super::lcgprimal::Pick::default();
            // `LCGPRIMAL` の `r` (腕 4、RUINLM): 暫定解がある間の区切りを、今の探索と「暫定解を壊して直す」1 回から成果 ÷ 秒で選ぶ。
            // 暫定解は木が置いた好む値 (暫定解が変わったとき) と、この腕が出した解のうち良い方 (目的値は定数項を含む)
            let mut ruin: Option<super::lcgprimal::Ruin> = super::lcgprimal('r').then(|| super::lcgprimal::Ruin::new(0x5255_494E_4C4D_0001));
            let mut rpick = super::lcgprimal::Pick::default();
            let mut rx: Option<(f64, Vec<f64>)> = None;
            if ar.is_some() {
                eng.set_track_frac(true);
            }
            // 診断 `ENOMOTO_MIP_TAINTDIAG` (analysis/taintspread_20261225): tainted な探索役の「閉じた」を捨てた記録 (最初に捨てた時刻、捨てた回数、
            // 捨てた区切りの秒の和、最後に出した行の打ち切り値)
            let taint_diag = env_str!("ENOMOTO_MIP_TAINTDIAG").is_some();
            let mut td: Option<(Instant, u64, f64, f64)> = None;
            // 再スタートの後の求解は時計を始め直すので、このプロセスの最初の求解の始めからの秒 (total) も出す
            static TD_T0: std::sync::OnceLock<Instant> = std::sync::OnceLock::new();
            let td_t0 = *TD_T0.get_or_init(|| start);
            while !sh.stop.load(Ordering::Relaxed) && deadline.is_none_or(|d| Instant::now() < d) {
                sh.step.store(1, Ordering::Relaxed);
                super::fj::hold_point();
                // 段 2: 木の役の間は待つ (試作 `CORE2` が枠を使う間も)
                if (stage2 && !sh.role_lcg()) || sh.core_busy.load(Ordering::Acquire) {
                    let t = Instant::now();
                    std::thread::sleep(std::time::Duration::from_micros(500));
                    sh.pstats[7].fetch_add(t.elapsed().as_micros() as u64, Ordering::Relaxed);
                    continue;
                }
                // `i`: 根の段で、ほかのスレッドがコアを全部使っている間は休む (空きの有無だけで決める)
                if root_idle && !sh.swing.load(Ordering::Relaxed) && !ROOT_LEND.load(Ordering::Relaxed) && !idle_core(me.as_deref(), cores) {
                    let t = Instant::now();
                    // 眠る長さは前の区切りの秒 (`wait`) だが、止める合図 ([`Handle::stop_join`] が起こす) と求解の期限で起きる。
                    // savsched1 の 4T で 1 区切りが 132 秒かかり、その後の眠りが合図を見ずに求解の終わりを約 110 秒遅らせていた
                    // (analysis/rowsymh_20261210 の 11 節)。期限の前の眠りの長さは変えない
                    let nap = deadline.map_or(wait, |d| wait.min(d.saturating_duration_since(t)));
                    std::thread::park_timeout(nap);
                    sh.stats[15].fetch_add((t.elapsed().as_secs_f64() * 1e6) as u64, Ordering::Relaxed);
                    sh.stats[16].fetch_add(1, Ordering::Relaxed);
                    continue;
                }
                // 区切りの頭で好む値を取り込む
                {
                    let g = sh.phase.lock().unwrap();
                    if g.0 != seen {
                        seen = g.0;
                        eng.set_phase(p, &g.1);
                        h.x0 = g.1.clone();
                        // `r`: 打ち切り値があるときに置かれた好む値は暫定解
                        if ruin.is_some() && h.limit().is_finite() && g.1.len() == p.n && p.is_feasible(&g.1, 1e-6) {
                            let z = p.objective(&g.1);
                            if rx.as_ref().is_none_or(|r| z < r.0) {
                                rx = Some((z, g.1.clone()));
                            }
                        }
                        // `LCGPRIMAL`: 暫定解がない間に置かれた好む値は根の LP 解 (覚えた値もそこから)
                        if !h.limit().is_finite() && g.1.len() == p.n {
                            if lcgp_on {
                                eng.set_primal(p, true, Some(&g.1));
                            }
                            lp_x = Some(g.1.clone());
                        }
                    }
                }
                // `ENOMOTO_MIP_RCROW` (既定 `re`): 木が作った被約費用の行を取り込み、外の行の右辺を今の打ち切り値で締め直す
                if super::rcrow::on() {
                    let rows = std::mem::take(&mut *sh.rc_in.lock().unwrap());
                    let u = h.limit();
                    if u.is_finite() {
                        if !rows.is_empty() {
                            eng.add_lin_rows(p, rows, u);
                        }
                        eng.lin_retarget(p, u);
                    }
                }
                if super::leafrow::tree_on() {
                    let u = h.limit();
                    if u.is_finite() {
                        let rows = std::mem::take(&mut *sh.lr_in.lock().unwrap());
                        sh.lr_st[1].store(eng.leafrow_tree(rows, u), Ordering::Relaxed);
                    }
                }
                // 試作 `ENOMOTO_MIP_TREEGIVE` の `g`: 木が送った Global の組を含意の表に足す (行と問題の境界だけから出ると確かめた組なので、
                // 探索役の打ち切り値によらずずっと正しい)
                {
                    let pairs = std::mem::take(&mut *sh.tree_pairs.lock().unwrap());
                    if !pairs.is_empty() {
                        let added = eng.add_conflict_pairs(p, &pairs);
                        sh.tg_st[0].fetch_add(pairs.len() as u64, Ordering::Relaxed);
                        sh.tg_st[1].fetch_add(added as u64, Ordering::Relaxed);
                    }
                }
                if leafq {
                    rstop.store(sh.stop.load(Ordering::Relaxed), Ordering::Relaxed);
                }
                // 試作 `ENOMOTO_MIP_CLAUSELEN` の `t`: 木が送った Global の節を足し、溜めの群ごとの数を木へ写す
                if super::clauselen::has('t') || super::clauselen::has('h') {
                    let cl = std::mem::take(&mut *sh.cl_in.lock().unwrap());
                    if !cl.is_empty() {
                        eng.add_learned_from(p, &cl, super::clauselen::ORG_TREE);
                    }
                    let cl = std::mem::take(&mut *sh.cl_in_h.lock().unwrap());
                    if !cl.is_empty() {
                        eng.add_learned_from(p, &cl, super::clauselen::ORG_HEUR);
                    }
                    let g = eng.cl_grp().to_vec();
                    *sh.cl_grp.lock().unwrap() = g;
                }
                {
                    let ih = eng.impl_hits();
                    sh.tg_hits[0].store(ih[0], Ordering::Relaxed);
                    sh.tg_hits[1].store(ih[1], Ordering::Relaxed);
                }
                let t = Instant::now();
                let k0 = crate::ticks::total();
                let tt0 = sh.tree_ticks();
                let lim0 = sh.limit();
                let mut tc_prog: Option<f64> = None;
                // `LCGPRIMAL` の `p`: この区切りの始めに打ち切り値がなければ、解探しの伸びを成果に数える
                let lcgp_seg = lcgp_on && !h.limit().is_finite();
                let lcgp_f0 = eng.primal_frac;
                // `b`・`c`: この区切りが選びの対象か (暫定解がない) と、選んだ腕、回の成果の始め
                let pick_on = ar.is_some() && !h.limit().is_finite();
                let pick_k = if pick_on { pick.choose() } else { 0 };
                let ar_f0 = ar.as_ref().map_or(0.0, |a| a.best_frac);
                // 試作 `ENOMOTO_MIP_CUBE`: 依頼があり、依頼に使った秒が探索の秒以下なら、この区切りを依頼に使う。
                // 依頼に使った秒が探索の秒以下の間は、探索の区切りを依頼の合図 (`cube_kick`) で止める (秒を半分ずつに寄せる)
                let creq = if cube_dom.is_some() && cube_t <= main_t { sh.cube_req.lock().unwrap().pop_front() } else { None };
                let kickable = cube_dom.is_some() && creq.is_none() && cube_t <= main_t;
                if kickable {
                    sh.cube_kick.store(false, Ordering::Relaxed);
                    // 合図を下ろす前に来た依頼は、次の区切りで受ける
                    if !sh.cube_req.lock().unwrap().is_empty() {
                        sh.cube_kick.store(true, Ordering::Relaxed);
                    }
                }
                let is_cube = creq.is_some();
                // `r`: この区切りが腕 4 と今の探索の選びの対象か (暫定解がある) と、選んだ腕
                let rpick_on = ruin.is_some() && h.limit().is_finite() && rx.is_some() && !is_cube;
                let rpick_k = if rpick_on { rpick.choose() } else { 0 };
                let own0 = sh.limit().min(h.own_lim);
                let mut ruin_seg = false;
                let mut ruin_gain = 0.0f64;
                // `LCGPRIMAL` の `b`・`c` の区切りか (学んだ節を出どころ「heur」で渡す)
                let mut ar_seg = false;
                let mut cube_gain = 0.0f64;
                let mut out = if let Some(rq) = creq {
                    if ceng.is_none() {
                        // 好む値: 暫定解があればそれ、なければ列の下限 (なければ上限、0) (探索役は並びが列の数だけあると見る)
                        let d0 = cube_dom.as_ref().unwrap();
                        let ph: Vec<f64> = if h.x0.len() == p.n {
                            h.x0.clone()
                        } else {
                            (0..p.n).map(|j| if d0.lo[j].is_finite() { d0.lo[j] } else if d0.up[j].is_finite() { d0.up[j] } else { 0.0 }).collect()
                        };
                        let mut e = Engine::new(p, d0, ph, true);
                        e.set_dup_who(1);
                        ceng = Some(e);
                    }
                    let e = ceng.as_mut().unwrap();
                    let ku = sh.limit().min(h.own_lim);
                    let tc = Instant::now();
                    sh.step.store(2, Ordering::Relaxed);
                    let (u, mut o) = e.solve_under(
                        p,
                        clogic.as_mut(),
                        &Params { budget_ticks: budget, deadline, max_len, obj: &obj, phase: Vec::new(), stop: Some(&sh.stop), max_restarts: 1 },
                        &mut h,
                        &rq.assum,
                    );
                    let us = tc.elapsed().as_micros() as u64;
                    let tainted = e.is_tainted();
                    let cs = &sh.cube_st;
                    cs[1].fetch_add(1, Ordering::Relaxed);
                    cs[7].fetch_add(us, Ordering::Relaxed);
                    let mut all_closed = false;
                    if tainted {
                        // ノードの中だけの節を足した探索役: 閉じた・学んだ節はそれに頼りうるので使わず、探索役を作り直す
                        ceng = None;
                        o.learned.clear();
                        o.learned_img.clear();
                        o.learned_lbd.clear();
                        cs[4].fetch_add(1, Ordering::Relaxed);
                    } else {
                        match u {
                            super::lcg::Under::Unsat { core, .. } => {
                                cs[2].fetch_add(1, Ordering::Relaxed);
                                cs[6].fetch_add(us, Ordering::Relaxed);
                                if core.is_empty() {
                                    cs[9].fetch_add(1, Ordering::Relaxed);
                                    all_closed = true;
                                } else {
                                    sh.cube_ret.lock().unwrap().push((rq.tid, core, ku));
                                    cube_gain += crate::mip::half_pow(rq.depth.min(1000) as i32);
                                }
                            }
                            super::lcg::Under::Sat(_) => {
                                cs[5].fetch_add(1, Ordering::Relaxed);
                            }
                            _ => {
                                cs[3].fetch_add(1, Ordering::Relaxed);
                            }
                        }
                    }
                    // 仮定つきの探索の「閉じた」は仮定の下の話。全体が閉じたのは core が空のときだけ
                    o.end = if all_closed {
                        super::lcg::End::Closed
                    } else if o.end == super::lcg::End::Closed {
                        super::lcg::End::Timeout
                    } else {
                        o.end
                    };
                    o
                } else if let Some(ar) = ar.as_mut().filter(|_| pick_on && pick_k == 1) {
                    ar_seg = true;
                    // `LCGPRIMAL` の `b`・`c`: FJ の秒の上限はこの区切りの手間の予算 (1e9 手間 = 1 秒)、仮定つきの LCG の手間は FJ が使った手間
                    let mut acc = super::lcg::Out::empty(super::lcg::End::Timeout);
                    let lpx = lp_x.clone();
                    sh.step.store(3, Ordering::Relaxed);
                    let res = ar.step(p, budget * 1e-9, lpx.as_deref(), Some(&sh.stop), &mut |assum: &[Lit], bt: f64| {
                        // 腕 3: 仮定を全部置いて伝播したところで止める (締めた境界を FJ に返す)
                        eng.set_assume_only(super::lcgprimal('c'));
                        let (u, o) = eng.solve_under(
                            p,
                            logic.as_mut(),
                            &Params { budget_ticks: bt, deadline, max_len, obj: &obj, phase: Vec::new(), stop: Some(&sh.stop), max_restarts: u64::MAX },
                            &mut h,
                            assum,
                        );
                        let u = super::lcgprimal::untaint(u, eng.is_tainted());
                        eng.set_assume_only(false);
                        let b = eng.take_under_bounds();
                        acc.absorb(o);
                        (u, b)
                    });
                    let infeas = matches!(res, super::lcgprimal::Step::Infeasible);
                    match res {
                        super::lcgprimal::Step::Sol(x) => {
                            if p.is_feasible(&x, 1e-6) {
                                super::lcg::Host::on_solution(&mut h, &x);
                            }
                        }
                        super::lcgprimal::Step::Infeasible => acc.end = super::lcg::End::Closed,
                        super::lcgprimal::Step::Nothing => {}
                    }
                    // 仮定つきの「閉じた」は仮定の下の話 (全体が閉じたのは仮定なしで矛盾したときだけ)
                    if acc.end == super::lcg::End::Closed && !infeas {
                        acc.end = super::lcg::End::Timeout;
                    }
                    acc
                } else if let Some(ru) = ruin.as_mut().filter(|_| rpick_on && rpick_k == 1) {
                    ruin_seg = true;
                    // `r`: 壊して直す 1 回 (手間の予算はこの区切りの予算)
                    let (zx, x) = rx.clone().unwrap();
                    let mut acc = super::lcg::Out::empty(super::lcg::End::Timeout);
                    let mut cores: Vec<Vec<Lit>> = Vec::new();
                    sh.step.store(4, Ordering::Relaxed);
                    let (res, g) = ru.step(p, &p.col_lo, &p.col_up, &x, zx, budget, Some(&sh.stop), &mut |assum: &[Lit], bt: f64, only: bool| {
                        // `only` (印 `g`、[`super::proprepair::propagate`]): 仮定を全部置いて伝播したところで止め、締めた境界を返す
                        eng.set_assume_only(only);
                        let (u, o) = eng.solve_under(
                            p,
                            logic.as_mut(),
                            &Params { budget_ticks: bt, deadline, max_len, obj: &obj, phase: Vec::new(), stop: Some(&sh.stop), max_restarts: u64::MAX },
                            &mut h,
                            assum,
                        );
                        let u = super::lcgprimal::untaint(u, eng.is_tainted());
                        eng.set_assume_only(false);
                        let b = eng.take_under_bounds();
                        acc.absorb(o);
                        (u, if only { b } else { None })
                    }, &mut cores);
                    ruin_gain += g;
                    let closed = matches!(res, super::lcgprimal::RStep::Closed);
                    if let super::lcgprimal::RStep::Sol(y) = res {
                        if p.is_feasible(&y, 1e-6) {
                            let zy = p.objective(&y);
                            super::lcg::Host::on_solution(&mut h, &y);
                            if rx.as_ref().is_none_or(|r| zy < r.0) {
                                rx = Some((zy, y));
                            }
                        }
                    }
                    // 核 (近傍に良い解がない証明) は学んだ節と一緒に heur の節として渡す
                    acc.learned.extend(cores);
                    // 仮定つきの「閉じた」は仮定の下の話 (全体が閉じたのは仮定なしで矛盾したときだけ)
                    acc.end = if closed { super::lcg::End::Closed } else if acc.end == super::lcg::End::Closed { super::lcg::End::Timeout } else { acc.end };
                    acc
                } else {
                    // 試作 `LCGLPARM`: 区切りの頭で腕を選ぶ (LP はこの区切りの手間の予算の中で解く)
                    if let Some(a) = lparm.as_mut() {
                        a.begin(&mut h.nlp, budget);
                    }
                    // `ENOMOTO_MIP_LCGTCLK` ([`tclk`]): 葉の LP の待ち行列・CUBE の依頼に譲る区切りでなければ、木の手間の進みで止める
                    let tc = tclk().is_some() && !leafq && !kickable;
                    if tc {
                        if sh.stop.load(Ordering::Relaxed) {
                            break;
                        }
                        sh.tclk.begin(budget);
                        if segfruit() {
                            let now = start.elapsed().as_secs_f64();
                            *sh.seg.lock().unwrap() = SegFruit { on: true, t0: now, last: now, gain: 0.0 };
                        }
                    }
                    sh.step.store(5, Ordering::Relaxed);
                    let o = eng
                        .solve_under(
                            p,
                            logic.as_mut(),
                            &Params {
                                budget_ticks: if tc { f64::INFINITY } else { budget },
                                deadline,
                                max_len,
                                obj: &obj,
                                phase: Vec::new(),
                                stop: Some(if tc { &sh.tclk.stop } else if leafq { &rstop } else if kickable { &sh.cube_kick } else { &sh.stop }),
                                max_restarts: 1,
                            },
                            &mut h,
                            &[],
                        )
                        .1;
                    if tc {
                        tc_prog = Some(sh.tclk.end());
                        if segfruit() {
                            sh.seg.lock().unwrap().on = false;
                        }
                    }
                    if let Some(a) = lparm.as_mut() {
                        let closed = o.end == super::lcg::End::Closed && !(super::lcgprimal::taint_guard() && eng.is_tainted());
                        a.end(&mut h.nlp, p, &o, closed);
                    }
                    o
                };
                if cube_dom.is_some() {
                    let el = t.elapsed().as_secs_f64();
                    if is_cube {
                        cube_t += el;
                    } else if !sh.cube_req.lock().unwrap().is_empty() || (kickable && sh.cube_kick.load(Ordering::Relaxed)) {
                        // 依頼が来た区切りの探索の秒 (証明の段の前の探索は数えない)
                        main_t += el;
                    }
                }
                // `LCGTCLK`: 予算も同じ木の時計 (この区切りの間の木の手間の進み) で決める
                let dtt = tc_prog.take().unwrap_or_else(|| sh.tree_ticks() - tt0);
                let bud0 = budget;
                if dtt > 0.0 {
                    budget = dtt;
                }
                // 試作 `ENOMOTO_MIP_LCGACT`: 区切りごとに活動度の写しを置く (木のスレッドが分枝の前に読む)
                // 試作 `LCGNBR` ([`super::lcgnbr`]): ALNS-CP の近傍のためにも置く。tainted な探索役・衝突のない探索役の写しは置かない
                // (LCGACT が切のときは、前の写しも消す)
                let nbr_ok = super::lcgnbr::on() && !eng.is_tainted() && eng.total_conflicts() > 0;
                if super::pseudocost::lcgact().is_some() || nbr_ok {
                    *sh.act.lock().unwrap() = Some(Arc::new(eng.activity().to_vec()));
                    sh.act_ver.fetch_add(1, Ordering::Release);
                } else if super::lcgnbr::on() {
                    *sh.act.lock().unwrap() = None;
                }
                let secs = t.elapsed().as_secs_f64();
                if pick_on && !is_cube {
                    // 始めの測り (0 から最初の値へ) は伸びに数えない (その腕の起点)
                    let g = if ar_seg { if ar_f0 > 0.0 { ar.as_ref().map_or(0.0, |a| a.best_frac) - ar_f0 } else { 0.0 } } else if lcgp_f0 > 0.0 { eng.primal_frac - lcgp_f0 } else { 0.0 };
                    pick.note(usize::from(ar_seg), g, secs);
                }
                wait = t.elapsed().max(std::time::Duration::from_micros(500));
                if super::lcg::taint_ana_noshare() && eng.neg_global() {
                    sh.neg_seen.store(true, Ordering::Relaxed);
                }
                let st = &sh.stats;
                st[0].fetch_add((secs * 1e6) as u64, Ordering::Relaxed);
                st[1].fetch_add(out.conflicts, Ordering::Relaxed);
                st[2].fetch_add(out.restarts, Ordering::Relaxed);
                st[3].fetch_add(1, Ordering::Relaxed);
                st[4].fetch_add((out.learned.len() + out.learned_img.len()) as u64, Ordering::Relaxed);
                st[12].fetch_add((crate::ticks::total() - k0).max(0.0) as u64, Ordering::Relaxed);
                if super::rcrow::on() {
                    for (i, v) in eng.lin_ext_stats().into_iter().enumerate() {
                        sh.rc_st[2 + i].store(v, Ordering::Relaxed);
                    }
                }
                // 診断 `ENOMOTO_MIP_LCGPROOF`: 探索役の通しの数は書き写し、区切りの数は足す
                sh.pstats[0].fetch_add(out.decisions, Ordering::Relaxed);
                sh.pstats[1].store(eng.dep_stats[0], Ordering::Relaxed);
                sh.pstats[2].store(eng.dep_stats[1], Ordering::Relaxed);
                sh.pstats[3].store(eng.dep_stats[2], Ordering::Relaxed);
                sh.pstats[4].fetch_add(out.learned.iter().chain(out.learned_img.iter()).map(|c| c.len() as u64).sum::<u64>(), Ordering::Relaxed);
                sh.pstats[5].store(eng.obj_stats[0], Ordering::Relaxed);
                sh.pstats[6].store(eng.obj_stats[1], Ordering::Relaxed);
                if sh.limit() != lim0 {
                    sh.pstats[9].fetch_add(1, Ordering::Relaxed);
                } else {
                    sh.pstats[8].fetch_add((secs * 1e6) as u64, Ordering::Relaxed);
                }
                if super::lcgwaste::on() {
                    let hist = eng.take_hist();
                    if !hist.is_empty() {
                        sh.out.lock().unwrap().hist.extend(hist);
                    }
                }
                // `LCGPRIMAL` の `p`: 矛盾なく決めきれた整数列の割合の最大の伸び (依頼の区切りでは数えない)
                let lcgp_gain = if lcgp_seg && !is_cube { (eng.primal_frac - lcgp_f0).max(0.0) } else { 0.0 };
                // `g`: この区切りで学んだ節の重み (木へ出す節。`q` の受け取りの節は下で足す)
                let mut gain = if gain_g { out.learned.iter().chain(out.learned_img.iter()).map(|c| gw.weight(p, c)).sum::<f64>() } else { 0.0 };
                if gain_g {
                    gain += cube_gain;
                }
                // `r`: 選びの成果 (暫定解の改善の相対の量 + 新しく出した節の重み)。腕 4 の回は回の成果に学んだ節の分を足す
                if rpick_on {
                    let mut g = super::lcgprimal::rel_imp(own0, sh.limit().min(h.own_lim));
                    if let Some(ru) = ruin.as_mut() {
                        if ruin_seg {
                            // 回の成果は改善を数えた後なので、節の分だけ足す
                            g = ruin_gain;
                        }
                        g += out.learned.iter().chain(out.learned_img.iter()).map(|c| ru.clause_gain(c)).sum::<f64>();
                    }
                    if ruin_seg {
                        ruin_gain = g;
                    }
                    rpick.note(usize::from(ruin_seg), g, secs);
                }
                if (ar_seg || ruin_seg) && (!out.learned.is_empty() || !out.learned_img.is_empty()) {
                    // 出どころ「heur」(仮定の下で学んだ節は仮定の否定を含むので Global。打ち切り値はこの区切りの LCG のもの)
                    let ku = sh.limit().min(h.own_lim);
                    let mut cl = std::mem::take(&mut out.learned);
                    let mut lb = std::mem::take(&mut out.learned_lbd);
                    lb.resize(cl.len(), 0);
                    cl.extend(std::mem::take(&mut out.learned_img));
                    sh.push_heur(super::conflict_pool::HeurClauses { cl, lbd: lb, u: ku, who: if ruin_seg { "RUINLM" } else { "LCGPRIMAL" } });
                }
                if !out.learned.is_empty() || !out.learned_img.is_empty() {
                    let mut g = sh.out.lock().unwrap();
                    let mut lb = out.learned_lbd;
                    lb.resize(out.learned.len(), 0);
                    let ku = sh.limit().min(h.own_lim);
                    g.push(out.learned, lb, ku);
                    let lb: Vec<u32> = out.learned_img.iter().map(|c| c.len() as u32).collect();
                    g.push(out.learned_img, lb, ku);
                }
                // 診断 `ENOMOTO_MIP_LCGMEM`: 区切りごとの予算 (木の手間) と、その間の木の手間・秒・矛盾・再スタート
                if super::hybrid::lcgmem() {
                    eprintln!(
                        "MIP: LCGMEM thread budget {bud0:.3e} tree {dtt:.3e} own {:.3e} secs {secs:.3} conflicts {} restarts {} end {:?} at {:.1}s",
                        crate::ticks::total() - k0,
                        out.conflicts,
                        out.restarts,
                        out.end,
                        start.elapsed().as_secs_f64()
                    );
                }
                // 診断 `ENOMOTO_MIP_LCGMEM` (analysis/savsched_oom_20261211): 区切りごとに RSS・探索役の溜め・受け渡し箱の大きさを出す
                if super::hybrid::lcgmem() {
                    let e = eng.mem_stats();
                    let (on, ol) = {
                        let g = sh.out.lock().unwrap();
                        (g.clauses.len(), g.clauses.iter().map(|c| c.len()).sum::<usize>())
                    };
                    let mb = |b: u64| b as f64 / 1e6;
                    eprintln!(
                        "MIP: LCGMEM thread round {} rss {:.0} MB | LCG pool {} cl {} lits {:.1} MB, spool {} cl {:.1} MB, ipool {} cl {:.1} MB, stack {} ({:.1} MB), table {} ({:.1} MB) | outbox {on} cl {ol} lits",
                        st[3].load(Ordering::Relaxed),
                        super::solver::rss_bytes().unwrap_or(0) as f64 / 1e6,
                        e[0], e[1], mb(e[2]), e[3], mb(e[5]), e[6], mb(e[8]), e[9], mb(e[10]), e[11], mb(e[12])
                    );
                    let (a, b, base, lv) = eng.stack_profile(p);
                    eprintln!("MIP: LCGMEM thread stack: all {a:?} | since base {base}: {b:?} | decisions {lv} ([int, cont, cols, max per col, col, decisions])");
                }
                // `q`: 区切りの受け取り。この区切りまでに出した番号の答えを全部そろえて入れる
                let mut q_failed = false;
                if leafq && eng.pending_open() {
                    let upto = eng.issued();
                    let (ok, extra) = leafq_sync(sh, p, &mut h, &mut eng, upto, max_len, deadline);
                    q_failed = !ok;
                    if !extra.is_empty() {
                        if gain_g {
                            gain += extra.iter().map(|c| gw.weight(p, c)).sum::<f64>();
                        }
                        let lb: Vec<u32> = extra.iter().map(|c| c.len() as u32).collect();
                        let ku = sh.limit().min(h.own_lim);
                        sh.out.lock().unwrap().push(extra, lb, ku);
                    }
                    if sh.stop.load(Ordering::Relaxed) || deadline.is_some_and(|d| Instant::now() >= d) {
                        break;
                    }
                }
                // `q`: 閉じたが答えの出ない LP に頼りうる: 閉じたと知らせず、LCG を止める
                if q_failed && out.end == super::lcg::End::Closed {
                    break;
                }
                // 探索役が tainted (確かめられない葉の枝を諦めた・試作 `LCGPRIMAL` の腕 2〜4 の仮定つきの回) なら「閉じた」は捨てる。
                // 探索役は閉じるときにその呼び出しの確かめられない葉しか見ないので、前の呼び出しで足したノードの中だけの節に頼って閉じうる
                // (正しさの直し、HEAD5 経由の利用者の方針)
                if out.end == super::lcg::End::Closed && super::lcgprimal::taint_guard() && eng.is_tainted() {
                    out.end = super::lcg::End::Timeout;
                    if taint_diag {
                        let u = sh.limit().min(h.own_lim);
                        let d = td.get_or_insert((Instant::now(), 0, 0.0, f64::NAN));
                        d.1 += 1;
                        d.2 += secs;
                        // 打ち切り値が変わった回だけ 1 行出す (最初の回を含む)
                        if d.3.to_bits() != u.to_bits() {
                            d.3 = u;
                            eprintln!(
                                "MIP: TAINTDIAG drop {} at {:.3}s (LCG thread, total {:.3}s, sense {}, limit {:.12e}, with constant {:.12e}, from {}, engine closed {}, conflicts {}, call: unknown leaves {}, local anal {}, local leaf {}, {:.4}s)",
                                d.1,
                                start.elapsed().as_secs_f64(),
                                td_t0.elapsed().as_secs_f64(),
                                p.sense_sign,
                                u,
                                u + p.offset,
                                eng.taint_from(),
                                eng.closed(),
                                eng.total_conflicts(),
                                out.unknown_leaves,
                                out.local_anal,
                                out.local_leaf,
                                secs
                            );
                        }
                    }
                    // 試作 `ENOMOTO_MIP_TAINTREOPEN`: 開き直せない探索役はもう何もしないので、空回りさせずにコアを木へ返す
                    // (根の段は休む。止める合図 ([`Handle::stop_join`]) で起きる)
                    if sh.dropped.fetch_add(1, Ordering::Relaxed) == 0 {
                        sh.drop_at.store(start.elapsed().as_millis().max(1) as u64, Ordering::Relaxed);
                    }
                    if super::lcg::taint_reopen() {
                        if !eng.can_reopen() {
                            if stage2 && sh.swing.load(Ordering::Relaxed) {
                                let mut e = sh.eff.lock().unwrap();
                                e.parked_at = start.elapsed().as_secs_f64();
                                e.parked_z = sh.limit_z();
                                e.flips[0] += 1;
                                sh.role.store(ROLE_TREE, Ordering::Release);
                            } else {
                                std::thread::park_timeout(std::time::Duration::from_millis(10));
                            }
                            continue;
                        }
                    }
                }
                if out.end == super::lcg::End::Closed {
                    if gain_g {
                        let mut e = sh.eff.lock().unwrap();
                        e.t_lcg += secs;
                        let cl = gw.close();
                        e.p_lcg += gain + cl + lcgp_gain + ruin_gain;
                        e.g_lcg[0] += gain;
                        e.g_lcg[1] += cl;
                    }
                    st[6].store(start.elapsed().as_millis().max(1) as u64, Ordering::Relaxed);
                    sh.closed_u.store(sh.limit().min(h.own_lim).to_bits(), Ordering::Relaxed);
                    sh.closed_best.store(h.best.to_bits(), Ordering::Relaxed);
                    sh.closed_lim.store(sh.limit().to_bits(), Ordering::Relaxed);
                    sh.closed.store(true, Ordering::Release);
                    break;
                }
                // 段 2: 区切りの終わりで、木の効率が高ければ木の役にする (入れ替わりのスレッドがいるときだけ)
                let mut e = sh.eff.lock().unwrap();
                e.t_lcg += secs;
                e.p_lcg += lcgp_gain + ruin_gain;
                if gain_g {
                    e.p_lcg += gain;
                    e.g_lcg[0] += gain;
                    e.g_dup = gw.dup;
                }
                // 試作 `ENOMOTO_MIP_CUBE`: 閉じたノードの重み (木の成果と同じ 0.5^深さ) を LCG の成果に足す (`g` では上の gain に入っている)
                if !gain_g {
                    e.p_lcg += cube_gain;
                }
                // 試作 `GAPALLOC` の `m`: この区切りの成果と手間を LCG の腕に記して、次の腕を Thompson 抽出で選ぶ (木なら木の役にする)
                let to_tree = if super::gapalloc::has('m') {
                    let seg_tk = (crate::ticks::total() - k0).max(1.0);
                    let seg_gain = lcgp_gain + ruin_gain + if gain_g { gain } else { cube_gain };
                    e.ga_lt.0 += seg_tk;
                    e.ga_lt.1 += 1;
                    let w = e.prev.map_or(1.0, |p| p.1);
                    let ga = e.ga.get_or_insert_with(|| super::gapalloc::ShareAlloc::new(2, 0x6A9C_110C_5EED_0002));
                    ga.note(1, seg_gain, seg_tk);
                    if super::gapalloc::has('n') {
                        // `n`: 下の段の LCG の腕にも相対改善を記して、2 段で次の役を選ぶ (改善の腕なら入れ替わりのスレッドに回させる)
                        if !(stage2 && sh.swing.load(Ordering::Relaxed)) {
                            false
                        } else {
                            let _ = sh.ga_low_note(&mut e, 0, seg_tk);
                            let role = sh.ga_choose(&mut e, w);
                            if role == ROLE_IMP {
                                e.flips[0] += 1;
                                e.ga_ts = None;
                                sh.role.store(ROLE_IMP, Ordering::Release);
                            }
                            role == ROLE_TREE
                        }
                    } else {
                        stage2 && sh.swing.load(Ordering::Relaxed) && ga.pick(&[true, true], w) == 0
                    }
                } else {
                    stage2 && sh.swing.load(Ordering::Relaxed) && e.tree_better()
                };
                if to_tree {
                    let now = start.elapsed().as_secs_f64();
                    e.parked_at = now;
                    e.parked_z = sh.limit_z();
                    e.flips[0] += 1;
                    if harm_on() {
                        let q = [e.p_lcg, e.p_tree, e.t_lcg, e.t_tree];
                        e.flip_log.push((now, 0, q));
                    }
                    sh.role.store(ROLE_TREE, Ordering::Release);
                }
            }
            super::carrydiag::finish(&mut eng);
            if let Some((t1, k, sec, _)) = td {
                eprintln!(
                    "MIP: TAINTDIAG end at {:.3}s (LCG thread, total {:.3}s, {k} drops, {:.3}s since the first drop, {sec:.3}s in dropped calls, closed later {}, tainted now {})",
                    start.elapsed().as_secs_f64(),
                    td_t0.elapsed().as_secs_f64(),
                    t1.elapsed().as_secs_f64(),
                    sh.closed.load(Ordering::Relaxed),
                    eng.is_tainted()
                );
            }
            // 試作 `LCGLPARM`: 腕ごとの選ばれた回数・成果・手間と途中の段の LP の数えを 1 行 (標準エラー) 出す
            if let Some(a) = lparm.as_ref() {
                eprintln!("{}", a.line("thread", &h.nlp));
            }
            if lcgp_on && env_str!("ENOMOTO_MIP_LOG").is_some() {
                eprintln!("MIP: LCGPRIMAL (LCG thread): most integer columns fixed before a conflict {:.4} (1 = found a solution), limit {:.6e}", eng.primal_frac, sh.limit());
            }
            if let Some(ar) = ar.as_ref().filter(|_| env_str!("ENOMOTO_MIP_LOG").is_some()) {
                eprintln!("MIP: LCGPRIMAL (LCG thread) arm {}: {}; {}", if super::lcgprimal('c') { 3 } else { 2 }, ar.line(), pick.line());
            }
            if let Some(ru) = ruin.as_ref().filter(|_| env_str!("ENOMOTO_MIP_LOG").is_some()) {
                // 「search」は今の LCG の探索、「rounds」は腕 4 の回 (問題ごとの時間の割合はこの秒)
                eprintln!("MIP: RUINLM (LCG thread): {}; {}", ru.line(), rpick.line());
            }
        })))
        .expect("LCG のスレッドを起こせない");
    Some(Handle { sh, th: Some(th), _mg: mg })
}

/// `q`: LCG のスレッドの区切りの受け取り。残りの仕事を自分で解き、補助が解いている途中の仕事を待ってから、番号 `upto` までの答えを
/// 番号の順に入れる: 解は打ち切りを締め ([`Host::on_solution`])、証明から作った節は探索役に足す。答えが全部出れば仮の節を本物にし
/// ([`Engine::resolve`])、待っていた節と証明の節を返す (木へ出す)。答えの出ない LP があれば `false` (証明の節だけ返す)
fn leafq_sync(sh: &Shared, p: &MipProblem, h: &mut H, eng: &mut Engine, upto: u64, max_len: usize, deadline: Option<Instant>) -> (bool, Vec<Vec<Lit>>) {
    // 残りを自分で解く (自分の葉の LP を使う)
    while sh.solve_one(&mut h.lp, deadline, 20, 21) {}
    // 補助の途中の仕事を待つ
    let tw = Instant::now();
    {
        let mut g = sh.q.cv_m.lock().unwrap();
        while sh.q.inflight.load(Ordering::Acquire) > 0 && !sh.stop.load(Ordering::Relaxed) && deadline.is_none_or(|d| Instant::now() < d) {
            g = sh.q.cv.wait_timeout(g, std::time::Duration::from_millis(1)).unwrap().0;
        }
    }
    sh.stats[28].fetch_add(tw.elapsed().as_micros() as u64, Ordering::Relaxed);
    let mut got: Vec<(u64, Ans, Instant)> = {
        let mut g = sh.q.done.lock().unwrap();
        let (now, later): (Vec<_>, Vec<_>) = std::mem::take(&mut *g).into_iter().partition(|(k, _, _)| *k <= upto);
        *g = later;
        now
    };
    got.sort_by_key(|(k, _, _)| *k);
    let all = got.len() as u64 == upto - eng.confirmed();
    let mut ok = all;
    let mut nogoods: Vec<Vec<Lit>> = Vec::new();
    let now = Instant::now();
    for (_, a, at) in got {
        let dl = now.duration_since(at).as_micros() as u64;
        sh.stats[23].fetch_add(dl, Ordering::Relaxed);
        sh.stats[24].fetch_max(dl, Ordering::Relaxed);
        match a {
            Ans::Feas(x) => {
                sh.stats[29].fetch_add(1, Ordering::Relaxed);
                h.on_solution(&x);
            }
            Ans::Inf(Some(c)) => {
                sh.stats[25].fetch_add(1, Ordering::Relaxed);
                sh.stats[26].fetch_add(c.len() as u64, Ordering::Relaxed);
                nogoods.push(c);
            }
            Ans::Inf(None) => {}
            Ans::Unk => {
                sh.stats[27].fetch_add(1, Ordering::Relaxed);
                ok = false;
            }
        }
    }
    h.synced = upto;
    let mut give = eng.resolve(upto, ok);
    if !nogoods.is_empty() {
        eng.add_learned(p, &nogoods);
        give.extend(nogoods.into_iter().filter(|c| c.len() <= max_len));
    }
    (ok, give)
}

/// このスレッドの番号 (`/proc/thread-self` の指す先の最後)。読めなければ `None`
pub(crate) fn own_tid() -> Option<String> {
    let l = std::fs::read_link("/proc/thread-self").ok()?;
    Some(l.file_name()?.to_string_lossy().into_owned())
}

/// `i`: 空きのコアがあるか。自分以外で走っている・走るのを待っている (状態 `R`) スレッドの数がコアの数より少なければ空きあり。
/// 読めなければ空きありとみなす (今の e と同じ動き)
/// 試作 `ENOMOTO_MIP_ROOTLCGCORE` (analysis/worse_primal_20261211 7.9 節): 主が根の LP の同時実行の間に立てる。立っている間は `i` で休まない
/// (同時実行の内点法を 1 本減らす `p`、FJ のスレッドを休ませる `f`、何も減らさない `o` のどれかでコアを回す)
pub(crate) static ROOT_LEND: crate::solve_id::Val<bool> = crate::solve_id::Val::new(|| false);

/// 試作 `ENOMOTO_MIP_ROOTLCGCORE` (既定は切。analysis/worse_primal_20261211 7.9 節): 4T 以上で LCG の専用スレッドがあるとき、根の LP の同時実行の間も
/// LCG を `i` で休ませない。コアの回し方は `p` (同時実行の内点法を 1 本減らす)・`f` (FJ のスレッドの FJ・Local-MIP を休ませる)・`o` (何も減らさない、比べ用)。
/// `e`: 回すかを、前処理の LCG の最後の回の成果 ÷ 手間が LCG 以外の前処理の成果 ÷ 手間を上回るかで決める ([`super::prelcg::lend_eff`])。`e` がなければいつも回す
pub(crate) fn rootlcgcore(c: char) -> bool {
    static V: std::sync::OnceLock<Option<String>> = std::sync::OnceLock::new();
    V.get_or_init(|| env_str!("ENOMOTO_MIP_ROOTLCGCORE").filter(|v| !matches!(*v, "" | "0" | "off")).map(|v| v.to_string())).as_deref().is_some_and(|v| v.contains(c))
}

pub(crate) fn idle_core(me: Option<&str>, cores: usize) -> bool {
    let Ok(rd) = std::fs::read_dir("/proc/self/task") else {
        return true;
    };
    let mut busy = 0usize;
    for e in rd.flatten() {
        let name = e.file_name();
        if me.is_some_and(|m| name.to_str() == Some(m)) {
            continue;
        }
        let Ok(st) = std::fs::read_to_string(e.path().join("stat")) else {
            continue;
        };
        // 形: "tid (名前) 状態 ..."。名前に括弧が入りうるので最後の ')' の後を読む
        if st.rfind(')').and_then(|k| st[k + 1..].trim_start().chars().next()) == Some('R') {
            busy += 1;
            if busy >= cores {
                return false;
            }
        }
    }
    true
}

impl Shared {
    /// `q`: 待ち行列の仕事を 1 つ解いて答えに入れる (補助の秒を `stat_secs`・`stat_n` に数える)。仕事がなければ `false`
    fn solve_one(&self, lp: &mut Option<crate::simplex::mip_lp::TwoStageLp>, deadline: Option<Instant>, stat_n: usize, stat_secs: usize) -> bool {
        let Some(p) = self.prob.get() else {
            return false;
        };
        let job = {
            let mut g = self.q.jobs.lock().unwrap();
            let j = g.pop_front();
            if j.is_some() {
                self.q.inflight.fetch_add(1, Ordering::AcqRel);
            }
            j
        };
        let Some(job) = job else {
            return false;
        };
        let t = Instant::now();
        let ans = match solve_leaf(lp, p, &job.lo, &job.up, &[], job.limit, deadline, None, has('f')) {
            LeafLp::Feas(x) => Ans::Feas(x),
            LeafLp::Inf(r) => Ans::Inf(r.and_then(|(c, rhs, tol)| proof_nogood(p, &c, rhs, tol, &job.lo, &job.up))),
            LeafLp::Unk => Ans::Unk,
        };
        let secs = t.elapsed().as_secs_f64();
        self.stats[stat_n].fetch_add(1, Ordering::Relaxed);
        self.stats[stat_secs].fetch_add((secs * 1e6) as u64, Ordering::Relaxed);
        // 補助の秒は LCG の秒に足す (LCG の効率 = LCG の成果 / (LCG の秒 + 補助の秒))
        self.eff.lock().unwrap().t_lcg += secs;
        self.q.done.lock().unwrap().push((job.t, ans, job.at));
        {
            let _g = self.q.cv_m.lock().unwrap();
            self.q.inflight.fetch_sub(1, Ordering::AcqRel);
            self.q.cv.notify_all();
        }
        true
    }

    /// `q` (木の側、ノードの区切りで): 待ち行列に葉の LP があり、LCG の効率が木の効率以上 (木が良いと言えない) なら 1 つ解く
    /// (`check_eff` が偽なら効率は比べない: ノードを待っているスレッド)。
    /// `lp` はこのスレッドの補助の LP (なければ作る。写しのメモリを守りの見積りで取れなければ解かない)
    pub(crate) fn try_help(&self, h: &mut Option<Helper>, deadline: Option<Instant>, check_eff: bool) -> bool {
        if self.closed.load(Ordering::Relaxed) || self.q.jobs.lock().unwrap().is_empty() || (check_eff && self.eff.lock().unwrap().tree_better()) {
            return false;
        }
        let Some(p) = self.prob.get() else {
            return false;
        };
        if h.is_none() {
            let tok = if crate::memguard::on() {
                match crate::memguard::acquire(crate::memguard::Kind::Worker, crate::memguard::est_lp(p.m, p.n, p.nnz)) {
                    Some(t) => Some(t),
                    None => return false,
                }
            } else {
                None
            };
            *h = Some(Helper { lp: None, _tok: tok });
        }
        self.solve_one(&mut h.as_mut().unwrap().lp, deadline, 18, 19)
    }

    /// 段 2 の試し直しの目安にする暫定解の値 (打ち切り値で代える。暫定解が変われば打ち切り値も変わる)
    fn limit_z(&self) -> Option<f64> {
        let v = self.limit();
        v.is_finite().then_some(v)
    }

    /// 試作 `GAPALLOC` の `n`: 役が [`ROLE_IMP`] か
    pub(crate) fn role_imp(&self) -> bool {
        self.role.load(Ordering::Acquire) == ROLE_IMP
    }

    /// 試作 `GAPALLOC` の `n`: 改善の腕の 1 切れの手間 (LCG の区切りの手間の平均)
    pub(crate) fn ga_slice_ticks(&self) -> f64 {
        let e = self.eff.lock().unwrap();
        if e.ga_lt.1 > 0 { e.ga_lt.0 / e.ga_lt.1 as f64 } else { 0.0 }
    }

    /// 試作 `GAPALLOC` の `n` (段 2 の 2 段の選び、HEAD5 経由の利用者の方針): 上の段で木 (0) と改善の集まり (1) を残りの重みの物差しで選び
    /// (`e.ga`、引数 `w` は開いたノードの重みで割り引き)、改善の集まりなら下の段 (`e.ga_low`) で LCG (0)・Local-MIP (1)・FJLCG の磨き (2) を
    /// 相対改善 ÷ 手間で選ぶ (事前は全部の腕で同じ。暫定解がない間は LCG だけ)。返り値は次の役。腕を選んだ時の打ち切り値を控える
    fn ga_choose(&self, e: &mut Eff, w: f64) -> u8 {
        // `d`: 打ち切り値が良くなっていれば、成果 0 の腕を試し直す
        let z = self.limit();
        let better = e.ga_zlast.is_some_and(|z0| z < z0);
        e.ga_zlast = Some(z);
        if better {
            if let Some(g) = e.ga.as_mut() {
                g.reset_zero();
            }
            if let Some(g) = e.ga_low.as_mut() {
                g.reset_zero();
            }
        }
        let ga = e.ga.get_or_insert_with(|| super::gapalloc::ShareAlloc::new(2, 0x6A9C_110C_5EED_0002));
        if ga.pick(&[true, true], w) == 0 {
            return ROLE_TREE;
        }
        let has_inc = self.limit().is_finite();
        let low = e.ga_low.get_or_insert_with(|| super::gapalloc::ShareAlloc::new(3, 0x6A9C_110C_5EED_0003));
        let k = low.pick(&[true, has_inc, has_inc], f64::INFINITY);
        e.ga_z0 = self.limit();
        if k == 0 {
            ROLE_LCG
        } else {
            self.imp_arm.store(k as u8, Ordering::Release);
            ROLE_IMP
        }
    }

    /// 試作 `GAPALLOC` の `n`: 下の段の腕 `k` に、腕を選んだ時の打ち切り値から今の打ち切り値への相対改善 (最初の解は 1) と手間を記す。
    /// 上の段の改善の集まりの成果 (返り値) は、最初の解なら 1、ほかは 0 (改善で刈れる重みは 0 番のスレッドの重みの減りに入る)
    fn ga_low_note(&self, e: &mut Eff, k: usize, used: f64) -> f64 {
        let (z0, z1) = (e.ga_z0, self.limit());
        let (r, up) = if !z0.is_finite() && z1.is_finite() {
            (1.0, 1.0)
        } else if z0.is_finite() && z1 < z0 {
            (super::lcgprimal::rel_imp(z0, z1), 0.0)
        } else {
            (0.0, 0.0)
        };
        if let Some(l) = e.ga_low.as_mut() {
            l.note(k, r, used);
        }
        up
    }

    /// 試作 `GAPALLOC` の `i` (HEAD5 経由の利用者の方針): ノードを取れない木のスレッドが回す改善の腕を、下の段で選ぶ (Local-MIP 1・FJLCG の磨き 2。
    /// LCG は専用のスレッドが回すので選ばない)。暫定解がない、または 1 切れの長さ (LCG の区切りの手間の平均) がまだないときは `None`
    pub(crate) fn idle_pick(&self) -> Option<(u8, f64)> {
        if !self.limit().is_finite() || self.closed.load(Ordering::Relaxed) {
            return None;
        }
        let mut e = self.eff.lock().unwrap();
        if e.ga_lt.1 == 0 {
            return None;
        }
        let slice = e.ga_lt.0 / e.ga_lt.1 as f64;
        let low = e.ga_low.get_or_insert_with(|| super::gapalloc::ShareAlloc::new(3, 0x6A9C_110C_5EED_0003));
        Some((low.pick(&[false, true, true], f64::INFINITY) as u8, slice))
    }

    /// 試作 `GAPALLOC` の `i`: ノードを取れない木のスレッドが回した改善の腕 `k` の成果 (始めの目的値 `z0` から `z1` への相対改善、定数項を除く) と手間を
    /// 下の段に記す
    pub(crate) fn idle_note(&self, k: u8, z0: f64, z1: f64, used: f64) {
        let r = if z0.is_finite() && z1 < z0 { super::lcgprimal::rel_imp(z0, z1) } else { 0.0 };
        let mut e = self.eff.lock().unwrap();
        if let Some(l) = e.ga_low.as_mut() {
            l.note(k as usize, r, used);
        }
    }

    /// 試作 `GAPALLOC` の `n` (入れ替わりのスレッドの側): 改善の腕の 1 切れを終えた。成果を記して次の役を選ぶ
    pub(crate) fn imp_done(&self, used: f64) {
        let mut e = self.eff.lock().unwrap();
        let k = self.imp_arm.load(Ordering::Acquire) as usize;
        let up = self.ga_low_note(&mut e, k, used);
        let w = e.prev.map_or(1.0, |p| p.1);
        if let Some(ga) = e.ga.as_mut() {
            ga.note(1, up, used);
        }
        if self.closed.load(Ordering::Relaxed) {
            return;
        }
        let role = self.ga_choose(&mut e, w);
        if role == ROLE_LCG {
            e.flips[1] += 1;
            self.lcg_from_round.store(self.stat(3), Ordering::Release);
        } else if role == ROLE_TREE {
            e.flips[0] += 1;
            e.ga_ts = None;
        }
        self.role.store(role, Ordering::Release);
    }
}

/// 木と同じ打ち切り値の式 ([`super::solver::prune_limit_of`] の引数のうち、暫定解の値でないもの)。木の Solver に依らずに使う
/// (`z`・`o`)。根のサブ MIP の外側の上限は、LCG のスレッドがサブ MIP では起きないので持たない
#[derive(Clone, Copy, Debug)]
pub(super) struct Rule {
    pub obj_step: Option<f64>,
    pub lat: Option<super::solver::ObjLat>,
    pub off: f64,
    pub rel_gap: f64,
    pub abs_gap: f64,
    pub cutoff: f64,
}

impl Rule {
    /// 目的値 `z` (定数項を含む) の解があるときの打ち切り値 (定数項なし、LCG の空間)
    pub(crate) fn limit(&self, z: f64) -> f64 {
        super::solver::prune_limit_of(Some(z), f64::INFINITY, self.obj_step, self.lat, self.off, self.rel_gap, self.abs_gap, self.cutoff) - self.off
    }

    /// `ENOMOTO_MIP_KNOWCLOSE` の `g`: LCG 自身の解 (目的値 `z`、定数項を除いた値 `z0`) で締める打ち切り値 (定数項なし)。許容ギャップは引かない。
    /// 目的値の格子があればその解より良い最大の格子の点まで、なければ解の値まで。
    ///
    /// LCG と木は同じ解を別々に計算する (木は研磨する) ので、木の値が LCG の値よりわずかに大きいことがある。両方がギャップを引くと、LCG の
    /// 打ち切り値 `f(z)` が木の `f(z')` をその差だけ下回り、LCG の知識を木が使えなくなる。引かなければ、差がギャップより小さい限り `f(z')` の方が
    /// 小さく、木の値が届いた後の LCG の打ち切り値は `f(z')` そのものになる
    pub(crate) fn own(&self, z: f64, z0: f64) -> f64 {
        let lattice = self.lat.map_or(self.obj_step, |l| Some(l.s)).is_some_and(|s| super::solver::obj_step_usable(s, z));
        if lattice {
            super::solver::prune_limit_of(Some(z), f64::INFINITY, self.obj_step, self.lat, self.off, 0.0, 0.0, self.cutoff) - self.off
        } else {
            z0.min(self.cutoff - self.off)
        }
    }
}

#[cfg(test)]
mod tclk_tests {
    use super::*;

    /// `ENOMOTO_MIP_LCGTCLK` の区切りの状態は求解ごと ([`Shared::tclk`]): 片方の箱に書いた木の手間・立った止めの合図は、もう片方に効かない
    /// (前の試作はプロセス全体で 1 組の静的な欄で、同じプロセスで同時に回す 2 つの求解の区切りが混ざった)
    #[test]
    fn tclk_state_is_per_solve() {
        let a = Shared::default();
        let b = Shared::default();
        a.tclk.post(0, 100.0);
        b.tclk.post(0, 100.0);
        a.tclk.begin(50.0);
        b.tclk.begin(1e9);
        // a の木だけが 100 進む: a は予算 50 に届いて止まり、b は進まず止まらない
        a.tclk.post(0, 200.0);
        assert!(a.tclk.stop.load(Ordering::Relaxed));
        assert!(!b.tclk.stop.load(Ordering::Relaxed));
        assert_eq!(b.tclk.progress(), 0.0);
        assert_eq!(a.tclk.end(), 100.0);
        // b の区切りは自分の木の進みで止まる
        b.tclk.post(0, 100.0 + 1e9);
        assert!(b.tclk.stop.load(Ordering::Relaxed));
    }

    /// 木の手間が 1 度も書かれないうちに始めた区切りは、最初に書いた手間を始めにすれば、そこから予算だけ進んで止まる ([`tclk_late`])。
    /// 始めにしなければ、木がどれだけ進んでも進みは 0 のまま
    #[test]
    fn round_begun_before_the_first_post_starts_at_that_post() {
        let a = Shared::default();
        a.tclk.begin(50.0);
        a.tclk.now[0].store(1e12f64.to_bits(), Ordering::Relaxed);
        assert_eq!(a.tclk.progress(), 0.0);
        a.tclk.adopt(0, 100.0);
        // 2 つ目からは採らない
        a.tclk.adopt(1, 7.0);
        a.tclk.post(0, 120.0);
        assert!(!a.tclk.stop.load(Ordering::Relaxed));
        a.tclk.post(0, 151.0);
        assert!(a.tclk.stop.load(Ordering::Relaxed));
        assert_eq!(a.tclk.end(), 51.0);
    }
}
