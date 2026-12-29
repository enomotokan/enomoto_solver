//! 試作 `ENOMOTO_MIP_PRELCG` (**未設定は `APQJUK` で既定で使う** (2026-12-10)、`=0` で前の形。親の依頼・利用者の承認、docs/backlog.md「前処理と並べて LCG を回し教え合う」、analysis/prelcg_20261206):
//! 前処理の回の区切り (基本の縮約の後、LP による固定・プロービングの前。かけ直しのたびに同じ所を通る) で全体の LCG の探索役を作って回し、
//! 前処理と教え合う (段 1: 1 スレッドの時分け。手間 (ticks) で配るので再現できる)。探索役は根・木 (`ROOTLCG`・`LCGBANK`) に持ち越す。
//!
//! - LCG → 前処理: 長さ 1 の衝突 = 境界の締め・固定、0-1 列の衝突の組 (長さ 2) = クリークの材料 ([`MipProblem::conflict_edges`]。
//!   クリークの行の拡張・クリークのカットが行として使う。木の含意の表には入れない)、組の対 (x ∨ y と ¬x ∨ ¬y など) = 同値 x = y・x = 1 − y
//!   (等式の行を足して前処理をかけ直し、代入で列を消す)、解 = 前処理の後の問題の開始解 (実行可能なときだけ)。
//! - プロービングは探索役の手 ([`super::lcg::Engine::probe_sweep`]): 深さ 1 の決定の後、戻る前に伝播の結果を記録する。未試行の列を順に調べ、
//!   残りの手間で衝突から学ぶ探索 (CDCL) を回す。
//! - 前処理 → LCG: 次の回では探索役の問題を前処理の今の問題に写し直す。前の回に自由で今回固定になった列 (代入で消えた列の置き場を含む) に
//!   触れる節は捨てる。打ち切り値は使わない (前処理の中の推論は実行可能性だけ。双対の縮約は探索役の中では使わない)。
//! - 配分は成果だけ (決め打ちの値なし): 1 回の手間はその回までに前処理が使った手間 (前の LCG の回から後の分)。成果 = 除いた範囲
//!   (0-1 の固定 1 本 = 1/2、長さ k の衝突 = 2^−k、同じものは 1 度だけ数える)。成果が 0 の回の後は回さない (根・木で続ける)。
//!   解を見つけたことは成果に数えない (ROOTLCG の mzzv42z の損: 解が出るたびに当たりになって取り分が張り付いた)。
use super::conflict_pool::Lit;
use super::domain::Domain;
use super::lcg::{Engine, End, Host, Leaf, Params, ProbeOut, Under};
use super::problem::MipProblem;
use std::cell::{Cell, RefCell};
use std::collections::HashSet;

/// `ENOMOTO_MIP_PRELCG` (既定は切)。値の文字:
/// - `p`: プロービングの手を使わない (衝突から学ぶ探索だけ。比べ用)
/// - `P` (プロービングの融合の段 3、親の依頼 2026-12-09): 主の求解のプロービング ([`super::probe`]) を LCG のプロービングの手に置き換える
///   ([`probe_replace`]。普通のプロービングの仕組みを足した形、analysis/probefuse_20261207 の 3 節)。前処理の LCG の回の中のプロービングの手は
///   使わない (`p` と同じ)。`Pc` (衝突から学ぶ探索も使わない) で、普通のプロービングと同じ条件の置き換えになる (前処理の LCG の回は何もしない)
/// - `X` (`P` と、比べ用。既定の `P` では使わない): `P` の列挙に、前処理の LCG が学んだ節を当てる ([`learned_for_enum`]。誤答が出たので外した。初めは `O`)
/// - `O` (比べ用): 補助の探索役の節を主の探索役 (木へ持ち越す) に渡さない
/// - `Q` (`P` と): LCG の探索役 (前処理の LCG・LCGTHREAD・LCGBANK) の定義域に、問題の衝突の組 (含意の表) と片側の含意 (`implied_bounds`、
///   理由 [`super::domain::BIMPL_REASON`] つきの伝播子) を入れる ([`engine_knowledge`])。木の定義域には入れない。2 値の含意の伝播にも理由を付ける
/// - `c`: 衝突から学ぶ探索を使わない (プロービングの手だけ。比べ用)
/// - `e`: 同値の代入をしない (比べ用)
/// - `k`: 探索役を根・木に持ち越さない (比べ用)
/// - `g`: 0-1 の衝突の組を `conflict_edges` に足さない (比べ用)
/// - `r`: 結果を前処理に返さない (境界・組・同値・解を問題に書かない。探索役は回して持ち越す)。2026-12-06 から `R` がなければいつもこの形
///   (前処理に返した固定・同値の代入で問題の対称性が崩れ、対称性の検出が何も見つけなくなった: bnatt500 は生成元 23 本 → 0 本で、
///   1T 115 秒 → 時間切れ。長さ 1 の衝突は根・木に渡し、木が大域的な境界に直すので、固定は対称性の検出の後に効く)
/// - `R`: 結果を前処理に返す (前の形。比べ用)
/// - `T`: 持ち越した節を全部、木の衝突の溜めに入れる (前の形。既定では長さ 1 の節だけ入れ、長い節は探索役の中だけで使う。
///   長い節も入れると bnatt500 1T で木の当たりが増えて LCG に時間が回らなかった: 188 秒 → 371〜412 秒)
/// - `t`: 持ち越した節を木の衝突の溜めに入れない (探索役の中だけ。比べ用)
/// - `l`: LP による固定の後の区切りでは回さない (LP の解の phase・被約費用の固定も使わない。比べ用)
/// - `o`: 対称性の検出の後に回さず、軌道で広げて返さない (段 1 の形。比べ用)
/// - `F`: 前処理の一番前で対称性を検出し ([`set_front_gens`])、前処理の回ごとに、その生成元を今の問題で確かめ直して成り立つものだけ使う
///   (群を前処理の縮約を保つ部分に絞る)。プロービングの手は軌道の代表 1 本だけ試し、示した固定・同値は軌道ごとに広げて前処理に返す
///   (軌道で閉じているので、前処理の終わりの検出を崩さない)。生成元が 1 本も成り立たなくなったら、広げずに返すのもやめる
/// - `D`: (`F` と) 前処理の終わりの検出に、一番前の生成元を引き継ぐ ([`front_seed`]。今の問題で確かめ直して通ったものを群の最初に入れる)。
///   引き継ぐと生成元の組が変わり、オービトープを見つけられなくなる問題がある (noswot: 既定は 19×4 の full orbitope、引き継ぐと
///   オービトープなしで木が 4〜7 倍。analysis/prelcg_20261206 の 11 節)。それで `F` からは外した (2026-12-07)
/// - `C`: (`F` と) 前処理の一番前の検出の列の色も、前処理の終わりの検出の初めの色に引き継ぐ (比べ用。群が小さくなりうる)
/// - `B`: LCG の手間の勘定を前処理全体と切り離す (最初の取り分 1/2、成果が前の回以上なら回の長さを倍に (手間あたりの成果が半分を割らない間)、成果のない間も倍にして試し続けるが、
///   成果のない回の合計は LCG 以外の手間を越えない)。前は「1 回の長さ = 前の回から前処理が使った手間」「成果 0 の回の後は回さない」
///   lpprobe の最初の LP の後 (2 回目の段) は、1 回目の長さ・成果を引きずらず、その時点から後の LCG 以外の手間を元に同じ規則で
///   試し直す (親の方針 2026-12-07: 時間は手間あたりの成果だけで配る。連続列の割合などの指標は使わない)。各回の行の終わりに `stage 1|2`
/// - `H`: 持ち越した探索役の活動度・phase・再スタートの間隔を根の問題に合わせて作り直してから木で続ける (学んだ節は残す)
/// - `S`: 持ち越した長さ 2 以上の節を木の衝突の溜めに選んで渡す (LCGPASS の形)。探索役の中でよく使われた・LBD の小さい節から並べ、
///   木の LCG の 1 回ごとに、その回に学んだ本数 (少なくとも 1) だけ、確率 (木で効いた + 1) / (渡した + 2) で渡す (長さの上限なし)。
///   長さ 1 の節はいつも渡す。探索役の中には全部残す
/// - `K`: 前は `A` の `k` を外す文字。2026-12-08 から `A` は `k` を含まないので、`A` と並べても変わらない (残した)
/// - `A`: まとめた形 (親の依頼、2026-12-06)。`F`・`q` (2026-12-07、葉の LP を回の残りの手間で止める直しの後) を含む。
///   2026-12-12 から `H` は含まない (HEAD5 の依頼・利用者の判断。analysis/noh_20261212: P58+lcgproof で中立、chromaticindex1024-7 で
///   1T 0.63・4T 0.54 倍、bnatt500 1T の上限 2 回を解く。悪いのは 30n20b8・qiu の 1T の一部)。前の形は `APQJUKH`
///   スレッドの数によらず、探索役を持ち越して作り直す (2026-12-08、利用者の判断。前は 2 本以上のスレッドで `k` (探索役を捨てる) を含んでいた。
///   今の版の比べで、4T は `KH` が `k` より速く (bnatt500 が時間切れから 90〜100 秒で証明、bnatt400 15 秒→6 秒)、1T でも `H` で
///   bnatt400 が 24 秒→15 秒。analysis/carrylcg_20261208。それより前の 4T の比べ (analysis/prelcg_20261206 の 10 節) では `KH` が遅かった)。
///   `B` は含めない (1T の bnatt500・mzzv42z・chromaticindex1024-7 で遅くなった。`AB` で並べる)。
///   PRECHAIN の `L` (`ENOMOTO_MIP_PRECHAIN=ebL` と同じ。FJ・Local-MIP の暫定解を LCG・LP による固定の打ち切り値へ) も入る
///   ([`super::prechain`]。`ENOMOTO_MIP_PRECHAIN` を付ければそちらが優先)
/// - `V`: 回の長さを効率で決める (親の依頼 2026-12-07)。前の回の LCG の効率 (成果 / 手間) が LCG 以外の前処理の効率 (LCG の回の間に
///   前処理が締めた境界 1 本を 1/2、足した衝突の組 1 本を 1/4 とした成果 / その手間の合計) を上回ったときだけ、倍の長さで次の回を回す。
///   lpprobe の最初の LP の後は前の回と同じ長さで 1 回試し直す
/// - `G` (`V` を含む。親の依頼 2026-12-08): 進みの兆しで回を続ける。`V` の規則で止まる回でも、前の回と比べて、学んだ節の長さの中央値・
///   LBD の中央値が下がった、または手間あたりの除いた空間 (学んだ節の重みの和) が増えたなら、倍の長さで続ける (閾値は置かない)。
///   兆しだけで続けた回の手間の合計は LCG 以外の手間を越えない (`B` の上限と同じ)
/// - `I` (親の依頼 2026-12-08): 学んだ節の成果の重みを、(1/2)^長さ の代わりに、文字ごとの成り立つ範囲の割合の積にする ([`clause_weight`])
/// - `W` (`V` を含む。親の依頼 2026-12-07): `V` の比べる相手 (LCG 以外の前処理の効率) に、最初の回の前の前処理の成果と手間も入れる。
///   成果は前処理の前の問題 ([`note_original`]) から締めた境界 1 本を 1/2・足した衝突の組 1 本を 1/4、手間はそれまでの前処理の手間。
///   前処理が出し尽くした後 (回の間の成果が 0 に近い) でも、比べる相手が 0 に寄らない
/// - `Z`: 再スタートの後の前処理でも前処理の LCG を回す (2026-12-07、利用者の提案)。前の求解の前処理の後の学んだ節を、再スタートの後の
///   問題の境界で置き直して ([`stash_for_restart`]・[`note_restart`])、最初の回で探索役の溜めに入れ、続きとして回す。
///   成果は新しい固定・長さ 2 の節・閉じた段だけ数え (持ち込んだ節は数えない)、回の効率が最初の求解の前処理の LCG の効率を下回ったら次の回を回さない。
///   compsplit の子・submip では回さない
/// - `q`: 連続列の残る葉で、答え待ち ([`Leaf::Pending`]) にして回を止める代わりに、整数を葉の値に固めた LP を解く
///   ([`super::lcgthread::solve_leaf`]、LCGTHREAD の `f` と同じ形)。実行不能・打ち切り値以上なら Farkas・双対値の証明の行
///   ([`Leaf::Infeasible`]、数値の守りも `f` と同じ)、実行可能なら解 ([`Leaf::Feasible`]、前処理の LCG の解・打ち切り値になる)。
///   LP は回ごとに今の問題で、最初の葉に着いたときに作る ([`leaf_lp`]。回の残りの手間がなければ作らない): LP による固定の最初の LP の基底を預かっていて ([`after_first_lp`])、行と列の数が
///   合えば (LP による固定の後の回) 全部の行の LP をその基底から始める。そうでなければ (前の回)、自由な連続列を含む行だけの小さい LP。
///   どちらも葉から葉へ前の基底から続けて解く。LP の手間は手間 (ticks) で数えるので、前処理の LCG の回の手間に入る
/// - `M` (既定は切、probefuse の (ii)、analysis/lpmove_20261209): LP による固定の最初の LP の後の回で、探索役の途中の段で LP を伝播子として使う
///   ([`NodeSlot`]、[`super::lcg::Host::node_lp`])。実行不能・打ち切り以上なら Farkas・双対の証明の行から節を学ぶ。
/// - `J` (既定は切、analysis/regprobe_20261208 の 7 節): PRECHAIN の `L` で受け取った FJ・Local-MIP の暫定解を phase に置かない (値だけ打ち切り値に使う)。
///   どのスレッドがどの解を先に見つけたかで探索の道が変わるのを止める
/// - `U` (既定は切、analysis/prelcgeff_20261209): `A` の回の長さの規則 (前の回から後に LCG 以外の前処理が使った手間) に、成果 ÷ 手間の止めと
///   長さの上限を足す。(1) 次の回の長さは、それまでの回で使った手間の最大の 2 倍まで (根の LP の後は LP の手間が回の長さに入り、
///   LCG の手間に直すと 1 桁以上長い回になっていた)。(2) 前の回の成果 ÷ 手間が、それより前の回をまとめた成果 ÷ 手間を下回ったら回さない
///   (成果の増え方が落ちた所で止める。閾値は置かない)。`B`・`V` を付けたときはそちらの規則のまま
/// - `w` (既定は切、analysis/prelcgeff_20261209 の「前処理の形の損」節): 前処理の LCG の回の間、ふだん数えない LCG の手間
///   (衝突解析・説明・節の足し・行の締め・LINLEARN の解析) も手間 ([`crate::ticks::total`]) に数える。数えないと回の手間が実際の時間の
///   1/100 ほどに見え (physiciansched6-2 1T: 2 回で 3.8e8 手間 = 0.4 秒のはずが 55 秒)、`U` の予算・止めの判断が効かなかった
/// - `K` (既定は切、analysis/prelcgeff_20261209 の K 節、親の依頼 2026-12-09): LP による固定 (lpprobe) の最初の LP の後の回を前処理では回さない
///   (lpprobe の前の回と、最初の LP の解を phase にする・被約費用で締めるのはそのまま)。探索役と学んだ節は今までどおり求解へ持ち越し、
///   根の LP の後に続ける: 2 スレッド以上では LCGTHREAD の専用のスレッド (`i`: 根の段から空いたコアで回る) が、1 スレッドでは
///   `ENOMOTO_MIP_ROOTLCG` (根の呼び口と LCGBANK の取り分の勘定) を合わせて使う。
pub(crate) fn on() -> bool {
    value().is_some()
}

/// `ENOMOTO_MIP_PRELCG` の値。**未設定は `APQJUK` で既定で使う** (2026-12-10、親の依頼・利用者の承認、analysis/prelcgeff_20261209 の案。
/// 根の周り (`ENOMOTO_MIP_ROOTLCG=lo`・`ENOMOTO_MIP_ROOTRESTART2=me`・`ENOMOTO_MIP_ROOTLPP=twx`) と一緒に既定にした)。
/// `0`・`off`・空で切る (前の既定の形)
pub(crate) fn value() -> Option<&'static str> {
    env_def!("ENOMOTO_MIP_PRELCG", "APQJUK").filter(|v| !v.is_empty())
}

/// 段 3 の `P` の列挙に当てる学んだ節 (親の依頼 2026-12-09 の (A)): 前処理の LCG の大域的に正しい学んだ節 (`valid`、長さ 2 以上)。
/// 回の長さの勘定に使う手間の時計: 全体の手間から、試作 PRECHAIN の `Y` の 1 スレッドの一切れ (回の終わりに回す Local-MIP) の手間を除く
/// (除かないと、一切れの手間を「LCG 以外の前処理の手間」に数え、次の回の長さが膨らむ。air03 1T で 1.1e8 → 1.9e10)。`Y` でなければ全体の手間
fn clk() -> f64 {
    crate::ticks::total() - super::prechain::y_ticks()
}

/// 打ち切り値に頼る節を学んだ状態 (`obj_dep`) や、列の数が変わった後は使わない (空)
pub(crate) fn learned_for_enum(n: usize) -> Vec<Vec<Lit>> {
    // `X` のときだけ (2026-12-09 から。`P` の既定から外した。初めは `O` だったが、N の比べ用の `O` とぶつかったので `X` に移した): 前処理の LCG の `valid` の節を当てると、fuzz_genlazy の種 200 (`AP`、1T・4T) で
    // 誤答 (−1361.97、正しくは −1374.83)。前処理が回の間に列を代入・集約すると、`valid` の節が今の問題で正しくなくなる所があるとみられる
    // (回の後に固定された列を含む節しか捨てていない)。原因を確かめるまで安全側
    if !has('X') {
        return Vec::new();
    }
    ST.with(|st| st.borrow().as_ref().filter(|s| s.n == n && !s.obj_dep).map(|s| s.valid.iter().filter(|c| c.len() >= 2).cloned().collect()).unwrap_or_default())
}

/// `PQ` (プロービングの融合の段 3): LCG の探索役の定義域に、問題の衝突の組と片側の含意 (理由つき) を入れる ([`super::lcg::Engine::new`])
pub(crate) fn engine_knowledge() -> bool {
    has('P') && has('Q')
}

pub(crate) fn has(c: char) -> bool {
    value().is_some_and(|v| v.contains(c) || (c == 'V' && (v.contains('W') || v.contains('G'))) || (v.contains('A') && implied_by_a(c)))
}

/// `A` (まとめた形) が含む文字: `F`・`q` (`H` は 2026-12-12 から含まない。持ち越した探索役の活動度・phase・再スタートの間隔をそのまま使う)。
/// PRECHAIN の `L` (`ebL`) は [`super::prechain`] の側で `A` から入れる
fn implied_by_a(c: char) -> bool {
    matches!(c, 'F' | 'q')
}

thread_local! {
    /// 試作 `ENOMOTO_MIP_ROOTLCGCORE` の `e` ([`lend_eff`]): 最後の回の (LCG の成果 ÷ 手間, LCG 以外の前処理の成果 ÷ 手間)
    static LEND: Cell<Option<(f64, f64)>> = const { Cell::new(None) };
}

/// 試作 `ENOMOTO_MIP_ROOTLCGCORE` の `e` (analysis/worse_primal_20261211 7.9 節): 前処理の LCG の最後の回の成果 ÷ 手間が、LCG 以外の前処理の
/// 成果 ÷ 手間を上回ったか (根の LP の同時実行の間に LCG の専用スレッドにコアを回すかの判断。比べる相手は今ある量で、閾値は置かない)。
/// 前処理の LCG が回っていなければ偽
pub(crate) fn lend_eff() -> (bool, Option<(f64, f64)>) {
    let v = LEND.with(|l| l.get());
    (v.is_some_and(|(l, o)| l > o), v)
}

/// 主の求解の (最初の) 前処理の間か (このスレッドで。[`super::solver::det1t_lin_work`] の `P` が使う)
pub(crate) fn in_main() -> bool {
    MAIN.with(|m| m.get())
}

/// 主の求解のスレッドの数 ([`begin`] が置く。木のスレッドからも読むので thread_local にしない)
static THREADS: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(1);

thread_local! {
    /// 主の求解の (最初の) 前処理の間か
    static MAIN: Cell<bool> = const { Cell::new(false) };
    /// 試作 `ENOMOTO_MIP_LINPRE`: 再スタートの前の最初の求解か (前の求解の節を持ち込んだ探索役の行は前処理に返さない)
    static FIRST: Cell<bool> = const { Cell::new(false) };
    /// 前処理の始めの手間 ([`crate::ticks::total`])
    static T0: Cell<f64> = const { Cell::new(0.0) };
    static ST: RefCell<Option<State>> = const { RefCell::new(None) };
    /// 前処理で見つけた解が前処理の後の問題で開始解になった
    static SOL_OK: Cell<bool> = const { Cell::new(false) };
    /// `ENOMOTO_MIP_ROOTLPP` の `x` ([`note_lpprobe_skipped`]): 前処理の LP による固定を飛ばした直後の回か
    static LPP_SKIPPED: Cell<bool> = const { Cell::new(false) };
    /// `F`: 前処理の一番前で検出した生成元
    static FRONT_GENS: RefCell<Vec<Vec<usize>>> = const { RefCell::new(Vec::new()) };
    /// `F`: 前処理の一番前の検出の、最初の細分化の後の列の色 ([`super::sympre::detect_seeded`] の戻り)
    static FRONT_COLS: RefCell<Vec<u32>> = const { RefCell::new(Vec::new()) };
    /// 記録用の集計 ([`Summary`]): 前処理の LCG の壁時計の秒 (回と、`F` の一番前の検出)、回の数、閉じた段
    static SUM: RefCell<(f64, u32, String, f64)> = const { RefCell::new((0.0, 0, String::new(), 0.0)) };
    /// 求解へ渡したときの、前処理の LCG の最後の回の成果 (根の LP の合間の続きが、回すかを決めるのに使う)
    static LAST_GAIN: Cell<f64> = const { Cell::new(0.0) };
    /// `W`: 前処理の前の問題の列の境界と衝突の組の数 ([`note_original`]。最初の回の前の前処理の成果を数える)
    static ORIG: RefCell<Option<(Vec<f64>, Vec<f64>, usize)>> = const { RefCell::new(None) };
}

#[derive(Default, Clone, Debug)]
pub(crate) struct Stats {
    pub rounds: u32,
    pub ticks: f64,
    pub probed: usize,
    pub fixed01: usize,
    pub bounds: usize,
    pub equiv: usize,
    pub edges: usize,
    pub conflicts: u64,
    pub learned: [u64; 3],
    pub gain: f64,
    pub infeasible: bool,
    pub sol: bool,
    /// 行の衝突グラフにすでにあった組 (足さない)
    pub known_pairs: usize,
    /// 前処理の中で、見つけた解が最適と示して閉じた
    pub closed_opt: bool,
    /// 確かめられない葉を外した節を捨てて溜めを作り直した回数
    pub untainted: u32,
    /// 前処理の LCG が葉に着いた数・そのうち連続列が残って答え待ちにした数
    pub leaves: [u64; 2],
    /// `F`: 一番前の生成元の数・最後の回で今の問題で成り立った数・代表だけ試して省いたプローブの数・
    /// 前処理の回で軌道で広げた固定 [広げる前, 広げた後]・同値 [広げる前, 広げた後]
    pub front_gens: usize,
    pub front_gens_used: usize,
    pub rep_skipped: usize,
    pub front_units: [usize; 2],
    pub front_equiv: [usize; 2],
    /// 対称性の検出の後: 固定 [広げる前, 広げた後, 境界を変えた数]・同値 [広げる前, 広げた後]・使った生成元の数
    pub orbit_units: [usize; 3],
    pub orbit_equiv: [usize; 2],
    pub gens: usize,
    /// LP による固定の後の区切り: LP の解を phase にした回数・被約費用で締めた境界の数
    pub lp_phase: u32,
    pub rc_fixed: usize,
    /// `q`: 葉の LP [解いた数, 証明の行で閉じた, 証明の行なしで閉じた, 解, 確かめられない]・その秒・
    /// 最初の LP の基底から始めた回の数・行を絞った LP の行の数 (回の通算) と全部の行の数 (回の通算)
    pub leaf_lp: [u64; 5],
    pub leaf_lp_secs: f64,
    pub leaf_lp_warm: u32,
    pub leaf_lp_rows: [usize; 2],
    /// 回ごとの [その回の予算 (ticks), 使った手間, 成果, 葉の LP の数, 葉の LP の秒] (`q` の記録。回を最後まで回した回だけ)
    pub per_round: Vec<[f64; 5]>,
    /// 試作 `ENOMOTO_MIP_CLSIMP` の `p`: [消えた節, 縮んだ節, 縮んだ文字, 長さ 1 になった節, 長さ 2 になった節]
    pub clsimp: [usize; 5],
}

struct State {
    eng: Engine,
    n: usize,
    lo: Vec<f64>,
    up: Vec<f64>,
    /// LCG に使った手間 (通算)
    spent: f64,
    /// 前の LCG の回が終わったときの手間
    last_end: f64,
    last_gain: f64,
    /// `B`: 前の回の長さ (手間)、前の回に縮約の成果 (境界・組・同値・閉じた) があったか、成果のない回に使った手間の合計
    last_len: f64,
    last_hard: bool,
    /// `B`: 前の回の縮約の成果 (長い衝突の分を除く)
    last_hard_gain: f64,
    nogain_spent: f64,
    /// 試作 `ENOMOTO_MIP_LCGZERO` の `p` ([`super::lcgzero`]): 縮約の成果 (長い衝突の分を除く) が 0 の回が続いた数
    zero_run: u32,
    /// `LCGZERO` の `p`: 前の回の終わりの、締めた境界・0-1 の固定・同値の通算
    solid_prev: usize,
    /// `B`: lpprobe の最初の LP の後の段 (2 回目) に入ったときの「LCG 以外の手間」。2 回目はこれから後の LCG 以外の手間だけを
    /// 勘定の元にし、1 回目の長さ・成果を引きずらない (LP の有無・phase・ウォームスタートで条件が変わるので改めて試す)
    other0: Option<f64>,
    tried: Vec<bool>,
    units: HashSet<(usize, bool, u64)>,
    edges: HashSet<(u32, u32)>,
    long_keys: HashSet<u64>,
    /// `E`: 探索の手 (深さの上限、0 = CDCL) ごとの (上限, 成果 Σ(1/2)^長さ, 手間)。lpprobe の最初の LP の後は成果・手間を 0 に戻す
    e_arms: Vec<(usize, f64, f64)>,
    /// `E`: 成果に数えた学んだ節 (同じ節を 2 度数えない)
    e_keys: HashSet<u64>,
    /// `Z`: 再スタートの後の前処理の状態か (長い節は成果に数えない)、最初の求解の前処理の LCG の効率 (成果 / 手間)、前の回の手間
    restart_eff: Option<f64>,
    last_used: f64,
    /// 試作 `ENOMOTO_MIP_PRGROW` ([`prgrow`]): 打ち切り値の下で回した一切れの、新しい節の重み Σ(1/2)^長さ と手間の通算 (この求解の全部の回)
    grow_space: f64,
    grow_ticks: f64,
    /// [`prgrow`]: 回を伸ばした一切れの数・伸ばした手間の合計 (診断)
    grow_n: u64,
    grow_ext: f64,
    /// `V`: LCG 以外の前処理の成果 (LCG の回の間に前処理が締めた境界 1 本 = 1/2、足した衝突の組 1 本 = 1/4) と手間の合計、
    /// 前の回の終わりの衝突の組の数、lpprobe の最初の LP の後の試し直しの印
    pre_gain: f64,
    pre_ticks: f64,
    edges_len: usize,
    v_retry: bool,
    /// `G`: 回ごとの進みの兆し (学んだ節の長さの中央値・LBD の中央値・手間あたりの除いた空間)。前の回と今の回
    g_prev: Option<(f64, f64, f64)>,
    g_last: Option<(f64, f64, f64)>,
    /// `G`: 進みの兆しだけで続けた回の手間の合計 (LCG 以外の手間を越えない)
    g_spent: f64,
    /// `G`: この回は兆しだけで続けた
    g_cont: bool,
    sol: Option<Vec<f64>>,
    /// 大域的に正しい学んだ衝突 (探索の `learned` とプロービングの手の長さ 1 の衝突)。探索役の溜めには、確かめられない葉を外す
    /// ノードの中だけの節 ([`Engine::is_tainted`]) も入りうるので、持ち越すのはこちら
    valid: Vec<Vec<Lit>>,
    /// 実行可能性だけから示した長さ 1 の衝突と同値 (打ち切り値に頼らない。対称性の検出の後に軌道で広げて返す。[`after_detect`])
    feas_units: Vec<Lit>,
    feas_equiv: Vec<(usize, usize, bool)>,
    /// [`after_detect`] が写し直しの基準の境界 (`lo`・`up`) を今の問題にそろえる前に、前の回で自由で固定になっていた列
    /// (代入で消えた列の置き場を含む)。そろえた後の `lo`・`up` では見分けられないので、ここに残して持ち越しで節を捨てる
    gone: Vec<bool>,
    /// [`after_detect`] が軌道で広げた同値の行 (対称性の処理の後に足す。[`take_pending_rows`])
    pending_rows: Vec<(usize, usize, bool)>,
    /// 打ち切り値に頼る節を学んだ (前処理の後の問題で解が開始解にならなければ、探索役を持ち越さない)
    obj_dep: bool,
    /// 試作 `ENOMOTO_MIP_LINPRE`: 各回の終わりに集めた、打ち切り値に頼らずに学んだ線形の行のうち、整数列だけの行 (列の数 `linpre_n` の問題の列で。
    /// 探索役の線形の行の溜めは回の間で作り直されるので、ここにためる。連続列は回の間で意味が変わりうるので持ち越さない)
    linpre_acc: Vec<(Vec<(usize, f64)>, f64, bool)>,
    linpre_n: usize,
    linpre_keys: HashSet<u64>,
    closed_opt: bool,
    /// 手ごとの成果と手間 (プロービングの手 p、衝突から学ぶ探索 c)
    gp: f64,
    gc: f64,
    /// LP による固定の最初の LP の後に被約費用で締めた境界のうち、まだ前処理のかけ直しに渡していない数
    pending_rc: usize,
    tp: f64,
    tc: f64,
    st: Stats,
    /// `q`: この回の葉の LP (最初の葉に着いたときに作る)
    leaf: LeafSlot,
    /// `M`: この回の途中の段の LP の置き場と数え ([`NodeSlot`])
    node: NodeSlot,
    /// `q`: LP による固定の最初の LP の基底 (列の数, 行の数, 基底)。次の回 (LP による固定の後の回) で使う
    first_basis: Option<(usize, usize, super::lp::Basis)>,
    /// 試作 `N` (ポートフォリオ型、[`Helper`]): 補助の探索役
    helpers: Vec<Helper>,
    /// `N`: 学んだ節の鍵 (補助の探索役の新しい節の成果を数える)
    n_keys: HashSet<u64>,
    /// `N` の数え: [回, 補助の探索役を回した切れの延べ, 補助の衝突, 補助の学んだ節, うち新しい節, 補助が閉じた, 補助の解, 主へ渡した節, 補助へ渡した節, 借りたスレッドの延べ]
    n_st: [u64; 10],
}

/// 試作 `N` (親の依頼 2026-12-09、利用者の了承済み、docs/backlog.md の「前処理の LCG の並列化」の 1): ポートフォリオ型の補助の探索役。
/// 4T 以上で、主の探索役と同じ問題・同じ取り分を、phase と再スタートの間隔を変えて並べて回す。学んだ節 (大域的に正しいもの) は
/// 主の結果に足して前処理へ返し (全スレッドの和)、LBD の順位の良い半分を主と互いに渡し合う。1T では立てない (1T の結果は変わらない)
struct Helper {
    eng: Engine,
    /// 葉の LP の置き場 (`q`。回ごとに作り直す) と葉の数え (主の数えに足す)
    leaf: LeafSlot,
    leaves: [u64; 2],
    lp_st: [u64; 5],
    lp_secs: f64,
}

/// `N`: 補助の探索役 `i` (0 から) の phase と再スタートの間隔の単位。主 (目的を良くする向き・単位 100) と違う向き・速さにする:
/// 偶数番は主と反対の境界、奇数番は列ごとに種で決めた向き。単位は 25・400・6・1600 … (主の 100 の 1/4 と 4 倍を交互に広げる)
fn helper_style(prob: &MipProblem, i: usize) -> (Vec<f64>, u64) {
    let phase: Vec<f64> = (0..prob.n)
        .map(|j| {
            let (l, u) = (prob.col_lo[j], prob.col_up[j]);
            let main_up = prob.cost[j] < 0.0;
            let up = if i % 2 == 0 {
                !main_up
            } else {
                let h = (j as u64 ^ ((i as u64 + 1) << 32)).wrapping_mul(0x9E37_79B9_7F4A_7C15);
                (h >> 63) == 1
            };
            let v = if up { u } else { l };
            if v.is_finite() {
                v
            } else if l.is_finite() {
                l
            } else if u.is_finite() {
                u
            } else {
                0.0
            }
        })
        .collect();
    let k = (i / 2 + 1) as u32;
    let unit = if i % 2 == 0 { 100u64 >> (2 * k).min(6) } else { 100u64 << (2 * k).min(20) };
    (phase, unit.max(1))
}

/// `N`: 学んだ節のうち、LBD が中央値以下のもの (渡す量を LBD の順位で決める。閾値を置かない)
fn lbd_better_half(cl: &[Vec<Lit>], lbd: &[u32]) -> Vec<Vec<Lit>> {
    if cl.is_empty() {
        return Vec::new();
    }
    let mut v: Vec<u32> = cl.iter().enumerate().map(|(i, c)| lbd.get(i).copied().unwrap_or(c.len() as u32)).collect();
    let mut s = v.clone();
    s.sort_unstable();
    let med = s[(s.len() - 1) / 2];
    let out = cl.iter().zip(v.iter_mut()).filter(|(_, b)| **b <= med).map(|(c, _)| c.clone()).collect();
    out
}

/// `N`: 補助の探索役の数 (利用者の指示 2026-12-09 で固定の形): 連鎖 (FJ・Local-MIP) が立っていれば、連鎖に 1 本を残し、
/// 主の前処理の流れ (主の探索役を兼ねる) のほかの残りを補助に当てる (4T なら補助 2 本・連鎖 1 本)。連鎖がなければ主のほかの全部。
/// 2T で連鎖があれば 0 本 (主と連鎖だけ)
fn n_plan(threads: usize, chain: bool) -> usize {
    if chain { threads.saturating_sub(2) } else { threads.saturating_sub(1) }
}

/// `N`: 回の間だけ連鎖のスレッドを借り、抜けるときに返す
struct LendGuard;

impl Drop for LendGuard {
    fn drop(&mut self) {
        super::prechain::unlend();
    }
}

/// 主の求解の前処理の間だけ有効にする印 (落とすと外す)。始めに前の求解の状態を捨てる
/// 主の求解の前処理の間だけ有効にする印。入るときに今の求解で決め直し (主の求解でなければ切)、落とすと前の値に戻す
/// (成分ごとの子の求解 (compsplit) が外の求解の中で走るとき、外の印が子に漏れて子の前処理で回っていた: fuzz_slack の種 5778)
pub(crate) struct Guard(bool, bool, u64);

pub(crate) fn begin(main: bool, threads: usize, restarts: u32) -> Guard {
    let on_now = on() && main;
    // `Z`: 再スタートの後の求解なら持ち込む物を受け取る。最初の求解なら前の求解の物を捨てる
    if on_now {
        let c = CARRY.with(|c| c.borrow_mut().take());
        PENDING.with(|p| *p.borrow_mut() = if restarts > 0 && has('Z') { c } else { None });
    }
    if on_now {
        // 試作 `ENOMOTO_MIP_PARLCG`: 前の求解で受け取られずに残った並列の LCG を止めて捨てる
        par_abandon();
        THREADS.store(threads.max(1), std::sync::atomic::Ordering::Relaxed);
        // 試作 `ENOMOTO_MIP_PARHOLD` ([`super::fj::free_cores`]): 空きの数の元のスレッドの数 (口を使わないなら 0)
        let ph = super::fj::parhold('p') || super::fj::parhold('r') || super::fj::parhold('c');
        // `c`: 前の求解 (再スタートの前の根を含む) で下ろさずに残った根の区間を下ろす
        super::fj::root_release_all();
        super::fj::set_threads(if ph { threads.max(1) } else { 0 });
    }
    let prev = MAIN.with(|m| m.replace(on_now));
    if on_now {
        FIRST.with(|f| f.set(restarts == 0));
        if restarts == 0 {
            super::linpre::reset();
        }
        ST.with(|s| *s.borrow_mut() = None);
        SOL_OK.with(|f| f.set(false));
        LAST_GAIN.with(|g| g.set(0.0));
        FRONT_GENS.with(|g| g.borrow_mut().clear());
        FRONT_COLS.with(|c| c.borrow_mut().clear());
        SUM.with(|m| *m.borrow_mut() = (0.0, 0, String::new(), 0.0));
        T0.with(|t| t.set(clk()));
        ORIG.with(|o| *o.borrow_mut() = None);
    }
    // 試作 `ENOMOTO_MIP_PARLCG`: この見張りの番号 (並列の LCG を始めた求解の見張りだけが、受け取られずに残った分を捨てる)
    let gen = if on_now { GUARD_GEN.with(|g| g.replace(g.get() + 1) + 1) } else { 0 };
    if on_now {
        CUR_GEN.with(|c| c.set(gen));
    }
    Guard(prev, on_now, gen)
}

/// 前の求解の前処理の LCG が残した物 (節・探索役・再スタートへの持ち込み・裏の並列の LCG) を全部捨てる。前処理が実行不能と言って終わると
/// [`take_for_solver`] が受け取らないまま残り、続けて前処理なしで解き直す ([`begin`] は捨てない) と、疑っている結論の節がそのまま渡っていた
/// (scripts/lp_fuzz_wide.py の WIDE_EQ=all の種 1013、analysis/widecoef_20261224)
pub(crate) fn forget() {
    par_abandon();
    ST.with(|s| *s.borrow_mut() = None);
    CARRY.with(|c| *c.borrow_mut() = None);
    PENDING.with(|c| *c.borrow_mut() = None);
    SOL_OK.with(|f| f.set(false));
    super::linpre::reset();
}

/// `W`: 前処理の前の問題 `p` の列の境界と衝突の組の数を覚える ([`begin`] の直後、主の求解の前処理の前に呼ぶ。列の番号は前処理の間保たれる)
/// 試作 `ENOMOTO_MIP_PRBCLQ=2` ([`super::lcg::prbclq_per_edge`]): 前処理のほかの仕事の (成果, 手間)。成果は前処理の前の問題 ([`note_original`]) から
/// 締めた境界 1/2・足した衝突の組 1/4 (`W` と同じ)、手間は前処理の始めからの手間から前処理の LCG の回の手間を除いたもの
pub(crate) fn other_eff(prob: &MipProblem) -> Option<(f64, f64)> {
    let t = clk() - T0.with(|t| t.get()) - ST.with(|s| s.borrow().as_ref().map_or(0.0, |s| s.spent));
    ORIG.with(|o| {
        o.borrow().as_ref().filter(|(lo, _, _)| lo.len() == prob.n).map(|(lo, up, e0)| {
            let tightened = (0..prob.n).filter(|&j| prob.col_lo[j] > lo[j] || prob.col_up[j] < up[j]).count();
            let edges = prob.conflict_edges.len().saturating_sub(*e0);
            (0.5 * tightened as f64 + 0.25 * edges as f64, t)
        })
    })
}

pub(crate) fn note_original(p: &MipProblem) {
    if (has('W') || super::lcg::prbclq_per_edge()) && MAIN.with(|m| m.get()) {
        ORIG.with(|o| *o.borrow_mut() = Some((p.col_lo.clone(), p.col_up.clone(), p.conflict_edges.len())));
    }
}

impl Drop for Guard {
    fn drop(&mut self) {
        // 試作 `ENOMOTO_MIP_PARLCG`: 受け取られずに残った並列の LCG は止めて捨てる (借りた連鎖のスレッドも返す)
        // 試作 `ENOMOTO_MIP_PARLCG`: 前処理の見張りは前処理の終わりで落ちるが、並列の LCG は対称性の検出の後の回 ([`after_detect`]) と
        // 求解への持ち越し ([`take_for_solver`]) で受け取るので、ここでは捨てない (次の求解の始め [`begin`] で捨てる)
        let _ = self.2;
        // 診断 `ENOMOTO_MIP_PRELCG_DIAG=1`: 主の求解の前処理の終わりに、前処理の LCG の成果を 1 行 (`PRELCG: {...}`、標準エラー) 出す
        if self.1 && env_str!("ENOMOTO_MIP_PRELCG_DIAG").is_some_and(|v| v == "1") {
            if let Some(st) = stats() {
                eprintln!(
                    "PRELCG: {{\"rounds\": {}, \"ticks\": {:.4e}, \"conflicts\": {}, \"learned\": [{}, {}, {}], \"leaves\": {}, \"pending\": {}, \"leaf_lps\": {}, \"leaf_proofs\": {}, \"leaf_closed_noproof\": {}, \"leaf_sols\": {}, \"leaf_unknown\": {}, \"leaf_lp_secs\": {:.4}, \"leaf_lp_warm\": {}, \"leaf_lp_rows\": [{}, {}], \"sol\": {}, \"closed_opt\": {}, \"infeasible\": {}, \"gain\": {:.4}, \"per_round\": [{}], \"clsimp\": {:?}}}",
                    st.rounds, st.ticks, st.conflicts, st.learned[0], st.learned[1], st.learned[2], st.leaves[0], st.leaves[1], st.leaf_lp[0], st.leaf_lp[1], st.leaf_lp[2], st.leaf_lp[3], st.leaf_lp[4],
                    st.leaf_lp_secs, st.leaf_lp_warm, st.leaf_lp_rows[0], st.leaf_lp_rows[1], st.sol, st.closed_opt, st.infeasible, st.gain,
                    st.per_round.iter().map(|r| format!("[{:.4e}, {:.4e}, {:.4}, {}, {:.4}]", r[0], r[1], r[2], r[3], r[4])).collect::<Vec<_>>().join(", "),
                    st.clsimp
                );
            }
        }
        MAIN.with(|m| m.set(self.0));
    }
}

pub(crate) enum Round {
    /// 問題を変えなかった (衝突の組を足しただけを含む)
    Same,
    /// 境界を締めた・同値の等式を足した (前処理をかけ直す)
    Changed,
    Infeasible,
}

struct PHost<'a> {
    p: &'a MipProblem,
    sol: &'a mut Option<Vec<f64>>,
    stop: &'a std::sync::atomic::AtomicBool,
    /// 打ち切り値 (定数項を除いた目的の上界。解がまだなければ +inf)
    lim: f64,
    /// 葉に着いた数・そのうち連続列が残って答え待ち ([`Leaf::Pending`]) にした数
    leaves: &'a mut [u64; 2],
    /// `q`: 葉の LP の置き場 (`on` でなければ今の形の答え待ち) とその診断 ([`Stats::leaf_lp`]・秒)
    leaf: &'a mut LeafSlot,
    /// `M`: 途中の段の LP ([`Host::node_lp`])
    node: &'a mut NodeSlot,
    lp_st: &'a mut [u64; 5],
    lp_secs: &'a mut f64,
    /// `q`: この回の手間の終わり ([`crate::ticks::total`] の値)。葉の LP はここまでの残りの手間で止める
    tick_end: f64,
}

/// 前処理の期限 (この求解の時間の上限) を過ぎた、または止めの合図 ([`crate::cancel::halted`]) が立った
fn past_deadline() -> bool {
    crate::cancel::halted() || super::presolve_secs_left().is_some_and(|t| t <= 0.0)
}

impl Host for PHost<'_> {
    fn limit(&self) -> f64 {
        // 探索役は 1 手ごとにここを呼ぶ。前処理の期限 (時間の上限) を過ぎたら止めの合図を立てる (手間の予算は手間で数えない処理に追いつかない
        // ことがある: nw04 の 4T で 60 秒の上限を 145 秒に越えた。analysis/prelcg_20261206 の 11 節)
        if past_deadline() {
            self.stop.store(true, std::sync::atomic::Ordering::Relaxed);
        }
        self.lim
    }
    fn on_solution(&mut self, x: &[f64]) {
        let z = self.p.objective(x) - self.p.offset;
        super::phase_inc("prelcg_sol", Some(z + self.p.offset));
        // 全体の暫定解の記録 (最初の解の時刻・`ENOMOTO_MIP_TRACE_INC`) にもその時点で入れる。今までは前処理の終わりまで記録されず、
        // 最初の解の時刻が前処理の長さだけ遅れて見えた (analysis/lockfill_20261213)。記録だけで道筋は変えない
        if self.p.is_feasible(x, 1e-6) {
            super::record_incumbent(z + self.p.offset);
        }
        if self.sol.is_none() || z <= self.lim {
            *self.sol = Some(x.to_vec());
        }
        // 解が出たら止め、呼び手がその目的値から打ち切り値を決め直して続ける
        self.stop.store(true, std::sync::atomic::Ordering::Relaxed);
    }
    fn node_lp(&mut self, d: &Domain, conflicts: u64) -> Leaf {
        let nd = &mut *self.node;
        if !nd.on {
            return Leaf::Unknown;
        }
        // 成果 ÷ 手間: 最初の 1 回は呼ぶ。以後は LP の手の (証明 + 1) / 手間 が探索の手の (矛盾 + 1) / 手間 以上の間、回の手間の半分まで
        let now = crate::ticks::total();
        let search = (now - nd.t0 - nd.used).max(1.0);
        if nd.st[0] > 0 && ((nd.st[1] as f64 + 1.0) / nd.used.max(1.0) < (conflicts as f64 + 1.0) / search || nd.used >= 0.5 * nd.budget) {
            return Leaf::Unknown;
        }
        if self.tick_end - now <= 0.0 {
            return Leaf::Unknown;
        }
        if nd.lp.is_none() {
            let Some((n, m, b)) = nd.basis.take() else {
                nd.on = false;
                return Leaf::Unknown;
            };
            if n != self.p.n || m != self.p.m {
                nd.on = false;
                return Leaf::Unknown;
            }
            crate::ticks::add(crate::ticks::PRE, (self.p.nnz + self.p.n + self.p.m) as u64);
            let mut lp = crate::simplex::mip_lp::TwoStageLp::new(&self.p.col_lo, &self.p.col_up, &self.p.cost, &self.p.rows, &self.p.row_lo, &self.p.row_up);
            lp.set_basis(&b);
            nd.lp = Some(lp);
        }
        let lp = nd.lp.as_mut().unwrap();
        nd.st[0] += 1;
        // 境界を今の定義域に置く (置く手間 = 列の数)。打ち切り値で止める
        crate::ticks::add(crate::ticks::PRE, self.p.n as u64);
        for j in 0..self.p.n {
            lp.set_col_bounds(j, d.lo[j], d.up[j]);
        }
        let lim = self.lim;
        let rest = (self.tick_end - crate::ticks::total()).min(0.5 * nd.budget - nd.used);
        let st = if rest > 0.0 {
            no_race(|| crate::ticks::with_budget(rest, || lp.solve(&super::lp::SolveLimits { cutoff: lim, ..Default::default() })))
        } else {
            super::lp::LpStatus::TimeLimit
        };
        let proof = match st {
            super::lp::LpStatus::Infeasible => Some(lp.farkas_ray().and_then(|y| {
                let neg: Vec<f64> = y.iter().map(|v| -v).collect();
                super::lcgthread::proof_row(lp, self.p, &y, false, lim, &d.lo, &d.up).or_else(|| super::lcgthread::proof_row(lp, self.p, &neg, false, lim, &d.lo, &d.up))
            })),
            super::lp::LpStatus::ObjectiveBound => Some(super::lcgthread::proof_row(lp, self.p, &lp.row_duals(), true, lim, &d.lo, &d.up)),
            super::lp::LpStatus::Optimal if lp.objective() >= lim => Some(super::lcgthread::proof_row(lp, self.p, &lp.row_duals(), true, lim, &d.lo, &d.up)),
            super::lp::LpStatus::Optimal => {
                nd.st[3] += 1;
                None
            }
            _ => {
                nd.st[4] += 1;
                None
            }
        };
        let used = (crate::ticks::total() - now).max(0.0);
        nd.used += used;
        MSTAT[5].fetch_add(used as u64, std::sync::atomic::Ordering::Relaxed);
        let k = match &proof {
            Some(Some(_)) => 1,
            Some(None) => 2,
            None => if matches!(st, super::lp::LpStatus::Optimal) { 3 } else { 4 },
        };
        MSTAT[0].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
        MSTAT[k].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
        match proof {
            Some(Some((c, rhs, tol))) => {
                nd.st[1] += 1;
                Leaf::Infeasible(Some((c, if super::linlearn::on() { rhs + tol } else { rhs })))
            }
            Some(None) => {
                nd.st[2] += 1;
                Leaf::Unknown
            }
            None => Leaf::Unknown,
        }
    }
    fn leaf(&mut self, d: &Domain) -> Leaf {
        self.leaves[0] += 1;
        // 連続列の残る葉は答え待ちにする (段 1 では葉の LP を解かず、Unknown と同じに扱われる。段 2 で待ち行列に出す口)
        if (0..self.p.n).any(|j| d.lo[j] < d.up[j]) {
            // `q`: 整数を固めた LP を解く
            if self.leaf.on {
                // 最初の葉に着いたときに LP を作る (葉に着かない回で作る手間を使わない)。回の残りの手間がなければ作らない
                if self.leaf.lp.is_none() {
                    if self.tick_end - crate::ticks::total() <= 0.0 {
                        self.lp_st[0] += 1;
                        self.lp_st[4] += 1;
                        self.stop.store(true, std::sync::atomic::Ordering::Relaxed);
                        return Leaf::Unknown;
                    }
                    let b = self.leaf.basis.take();
                    self.leaf.lp = leaf_lp(self.p, b, &mut self.leaf.warm, &mut self.leaf.rows);
                }
            }
            if self.leaf.lp.is_some() {
                let slot = &mut self.leaf.lp;
                let t = std::time::Instant::now();
                // 境界を置き直す手間 (列の数) も数える
                crate::ticks::add(crate::ticks::PRE, self.p.n as u64);
                // 回の残りの手間を LP の手間の期限にする (単体法は反復の合間に期限を見て止まる。最初の分解も含めて残りを越えない)。
                // 残りがなければ解き始めない。止まった LP は確かめられない葉 (下の `Unk`) になり、この回を止める
                let rest = self.tick_end - crate::ticks::total();
                if super::lcg::dettrace() {
                    eprintln!("DETTRACE leaf-start {} raw {:?}", self.lp_st[0], crate::ticks::raw_parts());
                }
                let r = if rest > 0.0 {
                    no_race(|| crate::ticks::with_budget(rest, || super::lcgthread::solve_leaf(slot, self.p, &d.lo, &d.up, &[], self.lim, None, None, true)))
                } else {
                    super::lcgthread::LeafLp::Unk
                };
                if super::lcg::dettrace() {
                    let k = match &r {
                        super::lcgthread::LeafLp::Feas(_) => "feas",
                        super::lcgthread::LeafLp::Inf(Some(_)) => "inf-proof",
                        super::lcgthread::LeafLp::Inf(None) => "inf",
                        super::lcgthread::LeafLp::Unk => "unk",
                    };
                    eprintln!("DETTRACE leaf {} rest {rest:.6e} -> {k} raw {:?} lx {:?}", self.lp_st[0], crate::ticks::raw_parts(), crate::ticks::lcg_raw());
                }
                *self.lp_secs += t.elapsed().as_secs_f64();
                self.lp_st[0] += 1;
                match r {
                    super::lcgthread::LeafLp::Feas(x) => {
                        self.lp_st[3] += 1;
                        return Leaf::Feasible(x);
                    }
                    super::lcgthread::LeafLp::Inf(r) => {
                        self.lp_st[if r.is_some() { 1 } else { 2 }] += 1;
                        return Leaf::Infeasible(r.map(|(c, rhs, tol)| (c, if super::linlearn::on() { rhs + tol } else { rhs })));
                    }
                    super::lcgthread::LeafLp::Unk => {
                        // 確かめられない: 答え待ちと同じく、この回の探索を止める
                        self.lp_st[4] += 1;
                        self.stop.store(true, std::sync::atomic::Ordering::Relaxed);
                        return Leaf::Unknown;
                    }
                }
            }
            self.leaves[1] += 1;
            // 段 1 では答えが来ないので、その先は確かめられない葉を外すノードの中だけの節が溜まるだけ (回の終わりに捨てる)。
            // この回の探索を止める (neos-827175 では答え待ちの葉を外す長い節が溜まり続けて、溜めが 8 GB を越えた)
            self.stop.store(true, std::sync::atomic::Ordering::Relaxed);
            return Leaf::Pending(self.leaves[1]);
        }
        let x: Vec<f64> = (0..self.p.n).map(|j| d.lo[j]).collect();
        if self.p.is_feasible(&x, 1e-6) {
            Leaf::Feasible(x)
        } else {
            Leaf::Unknown
        }
    }
}

/// DET1T の `P` (既定、analysis/parlcg_20261213 の 10 節): 前処理の LCG の葉・途中の段の LP は、スレッドの数によらず同時実行
/// (二段解法と内点法を並べて先に終わったほうを採る [`crate::simplex::mip_lp::TwoStageLp::solve`] の基底のない形) をせず 1 スレッドと
/// 同じ順で解く。同時実行は勝つ側が壁時計で決まり、手間の数も実行ごとに変わる (sp150x300d 4T: 回 1 の葉の LP の LUM の手間が
/// 125678 と 126336 の 2 通り、そこから回 2 の予算が分かれた)
fn no_race<T>(f: impl FnOnce() -> T) -> T {
    if !super::solver::det1t('P') {
        return f();
    }
    let prev = crate::simplex::mip_lp::set_cold_race_threads(1);
    let r = f();
    crate::simplex::mip_lp::set_cold_race_threads(prev);
    r
}

/// `M` の数え (全スレッドの和): [呼んだ, 証明の行を返した, 実行不能・打ち切り以上だが証明の行なし, 打ち切りより下の値, 答えなし・手間切れ, LP の手間]。
/// 主の求解の終わりのまとめの行 ([`Summary`]) で出して 0 に戻す
static MSTAT: [std::sync::atomic::AtomicU64; 6] = [const { std::sync::atomic::AtomicU64::new(0) }; 6];

/// `M` (既定は切、probefuse の (ii)「lpprobe の後の LP の手」、analysis/lpmove_20261209): 回ごとの途中の段の LP の置き場と数え。
/// LP は LP による固定の最初の LP の基底 (行と列の数が今の問題と合うとき) から、問題の全部の行で作る (その回だけ。回の間で問題が変わるので持ち越さない)。
/// 呼ぶかは成果 ÷ 手間で決める (新しい閾値なし): LP の手の (証明の数 + 1) / LP の手間 が、探索の手の (矛盾の数 + 1) / 探索の手間 以上の間。
/// 最初の 1 回はいつも呼ぶ。回の手間の半分 (プロービングの手との取り分の始めと同じ) を越えない
#[derive(Default)]
struct NodeSlot {
    on: bool,
    lp: Option<crate::simplex::mip_lp::TwoStageLp>,
    basis: Option<(usize, usize, super::lp::Basis)>,
    /// この回の LP の手間・探索の始めの手間 (`crate::ticks::total`)・回の手間の予算
    used: f64,
    t0: f64,
    budget: f64,
    /// 数え [呼んだ, 証明の行を返した, 実行不能・打ち切り以上だが証明の行なし, 打ち切りより下の値 (下界だけ), 答えなし・手間切れ]
    st: [u64; 5],
    /// 通しの数え (回をまたぐ) と LP の手間の和
    tot: [u64; 5],
    tot_ticks: f64,
}

/// `q`: 回ごとの葉の LP の置き場。LP は最初の葉に着いたときに作る ([`leaf_lp`])
#[derive(Default)]
struct LeafSlot {
    on: bool,
    lp: Option<crate::simplex::mip_lp::TwoStageLp>,
    /// LP による固定の最初の LP の基底 (この回で使う。作ったら取り出す)
    basis: Option<(usize, usize, super::lp::Basis)>,
    /// 診断: 基底から始めた数・LP の行の数 [絞った後, 全部]
    warm: u32,
    rows: [usize; 2],
}

/// `q`: この回の葉の LP を今の問題 `prob` で作る。自由な連続列がなければ `None` (葉は整数だけで決まる)。
/// - `basis` (LP による固定の最初の LP の基底) の列と行の数が `prob` と合えば、全部の行の LP をその基底から始める。
/// - そうでなければ、自由な連続列を含む行だけの LP (整数・固定の列だけの行は、葉では探索役の伝播が確かめている)。
///   そのような行がなければ全部の行の LP にする
fn leaf_lp(prob: &MipProblem, basis: Option<(usize, usize, super::lp::Basis)>, warm: &mut u32, nrows: &mut [usize; 2]) -> Option<crate::simplex::mip_lp::TwoStageLp> {
    let free: Vec<bool> = (0..prob.n).map(|j| !prob.is_int[j] && prob.col_lo[j] < prob.col_up[j]).collect();
    if !free.iter().any(|&f| f) {
        return None;
    }
    // LP を作る手間 (写す非零の数) も前処理の LCG の手間に数える (単体法の反復・LU の手間は解くときに数える)
    let full = || {
        crate::ticks::add(crate::ticks::PRE, (prob.nnz + prob.n + prob.m) as u64);
        crate::simplex::mip_lp::TwoStageLp::new(&prob.col_lo, &prob.col_up, &prob.cost, &prob.rows, &prob.row_lo, &prob.row_up)
    };
    if let Some((_, _, b)) = basis.filter(|(n, m, _)| *n == prob.n && *m == prob.m) {
        let mut lp = full();
        lp.set_basis(&b);
        *warm += 1;
        nrows[0] += prob.m;
        nrows[1] += prob.m;
        return Some(lp);
    }
    let keep: Vec<usize> = (0..prob.m).filter(|&i| prob.rows[i].iter().any(|&(j, _)| free[j])).collect();
    nrows[1] += prob.m;
    if keep.is_empty() {
        nrows[0] += prob.m;
        return Some(full());
    }
    nrows[0] += keep.len();
    let rows: Vec<Vec<(usize, f64)>> = keep.iter().map(|&i| prob.rows[i].clone()).collect();
    crate::ticks::add(crate::ticks::PRE, (prob.m + prob.n + rows.iter().map(|r| r.len()).sum::<usize>()) as u64);
    let rlo: Vec<f64> = keep.iter().map(|&i| prob.row_lo[i]).collect();
    let rup: Vec<f64> = keep.iter().map(|&i| prob.row_up[i]).collect();
    Some(crate::simplex::mip_lp::TwoStageLp::new(&prob.col_lo, &prob.col_up, &prob.cost, &rows, &rlo, &rup))
}

/// 解 `x` の目的値より厳密に良い最大の格子の点 (定数項を除いた値)。刻みは [`MipProblem::objective_step`]、形は木の刈り込みの上限
/// ([`super::solver::prune_limit_of`] の刻みのある場合) と同じ。刻みがなければ `None` (打ち切り値を使わない)
fn limit_after(p: &MipProblem, step: Option<f64>, x: &[f64]) -> Option<f64> {
    let step = step?;
    let z = p.objective(x) - p.offset;
    Some(z - step + (1e-6 * z.abs().max(1.0)).min(0.5 * step))
}

fn bin(p: &MipProblem, j: usize) -> bool {
    p.is_int[j] && p.col_lo[j] == 0.0 && p.col_up[j] == 1.0
}

/// `E`: この回の探索の手の計画 (深さの上限, 取り分の手間)。手は CDCL (上限 0) と深さ 2, 4, … の試行。
/// - 効率 = 成果 (学んだ節の Σ(1/2)^長さ) / 手間。まだ回していない手の効率は、回した手の効率の平均 (どれも回していなければ同じ)。
/// - 取り分は効率に比例 (効率 0 の手には配らない。全部 0 なら等分)。
/// - 一番深い試行の手を回していて、それが深さの試行の手の中で効率が一番高ければ、倍の深さの手を足す (k の候補を倍々に広げる)。
/// 決め打ちの深さ・取り分はない
fn e_plan(s: &mut State, rest: f64) -> Vec<(usize, f64)> {
    if s.e_arms.is_empty() {
        s.e_arms = vec![(0, 0.0, 0.0), (2, 0.0, 0.0)];
    }
    let eff = |a: &(usize, f64, f64)| a.1 / a.2;
    let dmax = s.e_arms.iter().map(|a| a.0).max().unwrap_or(0);
    if let Some(top) = s.e_arms.iter().find(|a| a.0 == dmax && a.0 >= 2).copied() {
        if top.2 > 0.0 && top.1 > 0.0 && s.e_arms.iter().filter(|a| a.0 >= 2 && a.2 > 0.0).all(|a| eff(a) <= eff(&top)) {
            s.e_arms.push((2 * dmax, 0.0, 0.0));
        }
    }
    let tried: Vec<f64> = s.e_arms.iter().filter(|a| a.2 > 0.0).map(eff).collect();
    let mean = if tried.is_empty() { 1.0 } else { tried.iter().sum::<f64>() / tried.len() as f64 };
    let w: Vec<f64> = s.e_arms.iter().map(|a| if a.2 > 0.0 { eff(a) } else { mean }).collect();
    let tot: f64 = w.iter().sum();
    let n = w.len() as f64;
    s.e_arms.iter().zip(&w).map(|(a, &wi)| (a.0, if tot > 0.0 { rest * wi / tot } else { rest / n })).collect()
}

/// `Z`: 再スタートの後の前処理へ持ち込む物 ([`take_for_solver`] で置き、再スタートで問題の境界を [`note_restart`] で置き直し、
/// 再スタートの後の求解の [`begin`] で受け取り、その最初の回で探索役の溜めに入れる)
struct Carry {
    n: usize,
    /// 節が正しい問題の境界 (この後に前処理が新しく固定した列を含む節は持ち込まない。代入で消した列は値が変わるので)
    lo: Vec<f64>,
    up: Vec<f64>,
    /// 大域的に正しい学んだ節 (打ち切り値に頼る節は、その解が暫定解になったときだけ)
    cl: Vec<Vec<Lit>>,
    /// 最初の求解の前処理の LCG の効率 (成果 / 手間)
    eff: f64,
}

thread_local! {
    static CARRY: RefCell<Option<Carry>> = const { RefCell::new(None) };
    static PENDING: RefCell<Option<Carry>> = const { RefCell::new(None) };
}

/// `Z` (2026-12-07、利用者の提案): 再スタートの後の前処理でも前処理の LCG を回す (続きとして。compsplit の子・submip では回さない)
pub(crate) fn restart_on() -> bool {
    on() && has('Z')
}

/// `Z`: 前処理の後 (開始解を決めた後) に呼ぶ。前処理の後の問題 `p` で正しい学んだ節と効率を、再スタートの後の前処理のために置く
/// (列の番号は前処理の間保たれる。前処理の終わりの段で新しく固定した列を含む節は外す)
/// `main` は呼び手が決める (主の求解: submip・compsplit の子でない。前処理の区切りの `begin` の印はここでは外れている)
pub(crate) fn stash_for_restart(p: &MipProblem, main: bool) {
    if !(main && restart_on()) {
        return;
    }
    let c = ST.with(|c| {
        let g = c.borrow();
        let s = g.as_ref()?;
        if s.n != p.n || s.st.infeasible || (s.obj_dep && !SOL_OK.with(|f| f.get())) {
            return None;
        }
        let newfix = |j: usize| (s.lo.get(j).is_some_and(|&l| l < s.up[j]) && p.col_lo[j] >= p.col_up[j]) || s.gone.get(j).copied().unwrap_or(false);
        let mut seen: HashSet<u64> = HashSet::new();
        let cl: Vec<Vec<Lit>> = s.valid.iter().filter(|c| c.iter().all(|&(j, _, _)| j < p.n && !newfix(j)) && seen.insert(key(c))).cloned().collect();
        Some(Carry { n: p.n, lo: p.col_lo.clone(), up: p.col_up.clone(), cl, eff: s.st.gain / s.st.ticks.max(1.0) })
    });
    if env_str!("ENOMOTO_MIP_PRELCG_DIAG").is_some() {
        eprintln!("MIP: PRELCG Z: stashed {:?} learned conflicts for a restart (columns {})", c.as_ref().map(|c| c.cl.len()), p.n);
    }
    CARRY.with(|x| *x.borrow_mut() = c);
}

/// 併合で値の意味が和に変わった列 `cols` (番号は同じで自由なまま) に触れる節を捨てる。固定された列と違って境界からは見分けられないので、
/// 併合した所 ([`super::merge_twin_classes`]・前処理の平行列の併合) から知らせる ([`super::mergemap`])。`gone` の印は次の写し直しで読む
pub(crate) fn note_merged(n: usize, cols: &[usize]) {
    if cols.is_empty() || !super::mergemap() {
        return;
    }
    let mut mask = vec![false; n];
    cols.iter().for_each(|&j| mask[j] = true);
    let hit = |j: usize| mask.get(j).copied().unwrap_or(false);
    let mut k = 0usize;
    ST.with(|c| {
        if let Some(s) = c.borrow_mut().as_mut().filter(|s| s.n == n) {
            s.gone.resize(n, false);
            for &j in cols {
                s.gone[j] = true;
            }
            k = s.valid.len();
            s.valid.retain(|c| !c.iter().any(|&(j, _, _)| hit(j)));
            k -= s.valid.len();
            s.feas_units.retain(|&(j, _, _)| !hit(j));
            s.feas_equiv.retain(|&(a, b, _)| !hit(a) && !hit(b));
            s.linpre_acc.retain(|(c, _, _)| !c.iter().any(|&(j, _)| hit(j)));
        }
    });
    for t in [&CARRY, &PENDING] {
        t.with(|c| {
            if let Some(c) = c.borrow_mut().as_mut().filter(|c| c.n == n) {
                c.cl.retain(|c| !c.iter().any(|&(j, _, _)| hit(j)));
            }
        });
    }
    if k > 0 && env_str!("ENOMOTO_MIP_LOG").is_some() {
        eprintln!("MIP: PRELCG: MERGEMAP: {k} learned conflicts dropped ({} merged columns)", cols.len());
    }
}

/// `Z`: 再スタートの直前に呼ぶ (木の主のスレッド)。持ち込む節の境界を、再スタートの後の問題 `newp` (根の固定が入った境界) に置き直す。
/// 根の固定は (打ち切り値の下で) 正しいので、節はそのまま正しい
pub(crate) fn note_restart(newp: &MipProblem) {
    CARRY.with(|c| {
        if let Some(c) = c.borrow_mut().as_mut().filter(|c| c.n == newp.n) {
            c.lo.clone_from(&newp.col_lo);
            c.up.clone_from(&newp.col_up);
        }
    });
}

fn key(c: &[Lit]) -> u64 {
    use std::hash::{Hash, Hasher};
    let mut l: Vec<(usize, bool, u64)> = c.iter().map(|&(j, u, v)| (j, u, v.to_bits())).collect();
    l.sort_unstable();
    let mut h = std::collections::hash_map::DefaultHasher::new();
    l.hash(&mut h);
    h.finish()
}

/// 0-1 列の文字 (成り立つ境界) を衝突の組の文字 (`2j` = x_j、`2j + 1` = 1 − x_j) にする
fn lit01(p: &MipProblem, &(j, up, v): &Lit) -> Option<u32> {
    if j >= p.n || !bin(p, j) {
        return None;
    }
    match (up, v) {
        (true, v) if v < 0.5 && v > -0.5 => Some(2 * j as u32 + 1),
        (false, v) if v > 0.5 && v < 1.5 => Some(2 * j as u32),
        _ => None,
    }
}

/// `ENOMOTO_MIP_ROOTLPP` の `x` (前処理の LP による固定を飛ばす、[`super::solver::rootlpp`]) で、LP による固定の呼び出しを飛ばしたことを
/// 次の回 (lpprobe の後の回) に知らせる。その回の長さは「前の回の後に前処理が使った手間」で決まり、飛ばすとほぼ 0 になって回が
/// 実質回らない (chromaticindex1024-7 の 1T: lpprobe の最初の LP の手間で回った 2 回目の回が前処理の解を最適と示して閉じていたのが、
/// x では回らず根の LP で時間切れ。analysis/rootlpp_20261209 9 節)。飛ばした直後の回は、経過の手間の代わりに `U` の上限 (前の回の
/// 最大の手間の 2 倍)、`U` なしでは前の回の手間を長さの下限にする (`B`・`V` の回の長さは変えない)
pub(crate) fn note_lpprobe_skipped() {
    LPP_SKIPPED.with(|f| f.set(true));
}

/// 前処理の回の区切りで 1 回回す ([`super::presolve_mip_depth`] から)。`prob` の境界・行・衝突の組を変えうる
pub(crate) fn round(prob: &mut MipProblem, verbose: bool) -> Round {
    // 試作 `ENOMOTO_MIP_PARLCG` ([`parlcg`]): 裏で回した並列の LCG の結果を、この回の始め (決まった区切り) で受け取る
    let pj = par_join(prob, verbose);
    if matches!(pj, Some(Round::Infeasible)) {
        return Round::Infeasible;
    }
    if matches!(pj, Some(Round::Changed)) && ST.with(|c| c.borrow().as_ref().is_some_and(|s| s.closed_opt)) {
        return Round::Changed;
    }
    let r = round_body(prob, verbose);
    // 流しの形 ([`parlcg_stream`]): 回の終わり (決まった区切り) で、まだ回していなければ裏で始める
    if !matches!(r, Round::Infeasible) && parlcg_stream() {
        par_start(prob, verbose, true);
    }
    if matches!(r, Round::Same) && matches!(pj, Some(Round::Changed)) {
        return Round::Changed;
    }
    r
}

fn round_body(prob: &mut MipProblem, verbose: bool) -> Round {
    let r = round_inner(prob, verbose);
    // `x` の印は直後の 1 回だけ (使わずに終わった回でも消す)
    LPP_SKIPPED.with(|f| f.set(false));
    if matches!(r, Round::Infeasible) || !super::linpre::on() || !FIRST.with(|f| f.get()) || !MAIN.with(|m| m.get()) {
        return r;
    }
    // 試作 `ENOMOTO_MIP_LINPRE`: 打ち切り値に頼らずに学んだ線形の行
    // - この回に学んだ行 (探索役の線形の行の溜めは回ごとに作り直される) は、この回の問題 `prob` (回の後に締めた境界・足した同値の行を含む) で正しい。
    // - 前処理は回の間で連続列を代入・集約し、番号を保ったまま列の意味を変える (milo-v12-6-r2-40-1: 1 回目に連続列だけで学んだ行が、
    //   前処理の後の問題の解を切って根を刈り、誤った最適値を返した。README 23 節)。そこで、次の回・前処理の終わりへ持ち越す行は、
    //   前処理の LCG が節を持ち越すときと同じく、整数列だけの行に限り、ためた後に固定された列 (前処理が除いた列を含む) を含む行は捨てる
    let rows = ST.with(|c| {
        let mut g = c.borrow_mut();
        let s = g.as_mut().filter(|s| s.n == prob.n)?;
        if s.linpre_n != prob.n {
            s.linpre_acc.clear();
            s.linpre_keys.clear();
            s.linpre_n = prob.n;
        }
        let fixed = |j: usize| prob.col_lo[j] >= prob.col_up[j];
        s.linpre_acc.retain(|(c, _, _)| c.iter().all(|&(j, _)| !fixed(j)));
        let cur = s.eng.lin_feas_rows();
        // 診断 `ENOMOTO_MIP_LINPRE_XSOL` (列の順の値のファイル): 既知の解で、この回の問題とこの回の行・ためた行を確かめる
        if let Some(f) = env_str!("ENOMOTO_MIP_LINPRE_XSOL") {
            let x: Vec<f64> = std::fs::read_to_string(f).unwrap_or_default().lines().filter_map(|l| l.trim().parse().ok()).collect();
            if x.len() == prob.n {
                let out_box = (0..prob.n).filter(|&j| x[j] < prob.col_lo[j] - 1e-6 || x[j] > prob.col_up[j] + 1e-6).count();
                let bad_rows = (0..prob.m)
                    .filter(|&i| {
                        let a: f64 = prob.rows[i].iter().map(|&(j, v)| v * x[j]).sum();
                        a < prob.row_lo[i] - 1e-6 * (1.0 + prob.row_lo[i].abs()) || a > prob.row_up[i] + 1e-6 * (1.0 + prob.row_up[i].abs())
                    })
                    .count();
                let cut = |rs: &[(Vec<(usize, f64)>, f64, bool)]| rs.iter().filter(|(c, r, _)| c.iter().map(|&(j, v)| v * x[j]).sum::<f64>() > r + 1e-6 * (1.0 + r.abs())).count();
                eprintln!(
                    "LINPRE xsol: this round rows {} cut off {}; carried rows {} cut off {}; the known solution: columns outside the bounds {out_box}, rows violated {bad_rows}",
                    cur.len(),
                    cut(&cur),
                    s.linpre_acc.len(),
                    cut(&s.linpre_acc)
                );
            }
        }
        // 持ち越す行をためる (整数列だけで、今固定されていない列の行)
        for (c, r, u) in &cur {
            if !c.iter().all(|&(j, _)| prob.is_int[j] && !fixed(j)) {
                continue;
            }
            let mut h = std::collections::hash_map::DefaultHasher::new();
            use std::hash::{Hash, Hasher};
            for &(j, a) in c {
                (j, a.to_bits()).hash(&mut h);
            }
            r.to_bits().hash(&mut h);
            if s.linpre_keys.insert(h.finish()) {
                s.linpre_acc.push((c.clone(), *r, *u));
            }
        }
        // この回の行と持ち越した行 (重なりは置き換えで同じ行として飛ぶ)
        let mut all = cur;
        all.extend(s.linpre_acc.iter().cloned());
        // 確かめ: 前処理の LCG の解 (今の問題で実行可能なもの) は、どの行も満たすはず。破る行は数えて捨てる
        if let Some(x) = s.sol.as_ref().filter(|x| x.len() == prob.n && prob.is_feasible(x, 1e-9)) {
            let ok = |c: &[(usize, f64)], r: f64| c.iter().map(|&(j, a)| a * x[j]).sum::<f64>() <= r + 1e-6 * (1.0 + r.abs());
            let before = all.len();
            all.retain(|(c, r, _)| ok(c, *r));
            s.linpre_acc.retain(|(c, r, _)| ok(c, *r));
            super::linpre::note_check(before as u64, (before - all.len()) as u64);
        }
        Some(all)
    });
    // `a` ([`super::linpre::replace`]): ためた行で、支配される元の行を置き換える
    match rows {
        Some(rows) if super::linpre::has('a') && super::linpre::replace(prob, &rows, verbose) > 0 => Round::Changed,
        _ => r,
    }
}

/// 試作 `ENOMOTO_MIP_LINPRE` の `b`: 前処理の終わりの問題 `prob` の列で、打ち切り値に頼らずに学んだ線形の行 (ためた行の列が `prob` と同じとき)
/// (前処理の後では主の求解の印 `MAIN` は落ちているので見ない。呼び手が最初の外の求解に限る)
pub(crate) fn linpre_rows(prob: &MipProblem) -> Option<Vec<(Vec<(usize, f64)>, f64, bool)>> {
    if !FIRST.with(|f| f.get()) {
        return None;
    }
    ST.with(|c| {
        let g = c.borrow();
        let s = g.as_ref()?;
        if s.linpre_n != prob.n || s.st.infeasible {
            if super::linpre::on() && !s.linpre_acc.is_empty() {
                eprintln!("LINPRE: not stashed (columns of the learned rows {} / of the problem {}, infeasible {})", s.linpre_n, prob.n, s.st.infeasible);
            }
            return None;
        }
        // ためた後に固定された列 (前処理が除いた列を含む) を含む行は捨てる
        let rows: Vec<_> = s.linpre_acc.iter().filter(|(c, _, _)| c.iter().all(|&(j, _)| prob.is_int[j] && prob.col_lo[j] < prob.col_up[j])).cloned().collect();
        // 診断 `ENOMOTO_MIP_LINPRE_XSOL`
        if let Some(f) = env_str!("ENOMOTO_MIP_LINPRE_XSOL") {
            let x: Vec<f64> = std::fs::read_to_string(f).unwrap_or_default().lines().filter_map(|l| l.trim().parse().ok()).collect();
            if x.len() == prob.n {
                let cut = rows.iter().filter(|(c, r, _)| c.iter().map(|&(j, v)| v * x[j]).sum::<f64>() > r + 1e-6 * (1.0 + r.abs())).count();
                eprintln!("LINPRE xsol: stash rows {} cut off {cut}", rows.len());
            }
        }
        Some(rows)
    })
}

/// `U` の (2): 最後の回の成果 ÷ 手間が、それより前の回をまとめた成果 ÷ 手間を下回らないか (回が 1 つなら続ける)
fn u_more(s: &State) -> bool {
    let r = &s.st.per_round;
    let Some((last, before)) = r.split_last() else { return true };
    if before.is_empty() {
        return true;
    }
    let (g, u) = before.iter().fold((0.0, 0.0), |(g, u), x| (g + x[2], u + x[1]));
    last[2] / last[1].max(1.0) >= g / u.max(1.0)
}

fn round_inner(prob: &mut MipProblem, verbose: bool) -> Round {
    if !MAIN.with(|m| m.get()) || prob.n == 0 || past_deadline() {
        return Round::Same;
    }
    // `K`: lpprobe の最初の LP の後の回は前処理では回さない (根の LP の後に続ける)
    if has('K') && ST.with(|s| s.borrow().as_ref().is_some_and(|s| s.st.lp_phase > 0)) {
        let pend = ST.with(|s| s.borrow_mut().as_mut().map_or(0, |s| std::mem::take(&mut s.pending_rc)));
        return if pend > 0 { Round::Changed } else { Round::Same };
    }
    // `w`: この回の LCG (プロービングの手・衝突から学ぶ探索) の間、ふだん数えない LCG の手間 (衝突解析の索引・説明・節の足し・行の締め・
    // LINLEARN の解析など、[`crate::ticks::lcg_count`]) も手間に数える (LCGBANK の `ENOMOTO_MIP_DET1T` の `k` と同じ数え方)
    let _lx = crate::ticks::lcg_extra_guard(has('w') || crate::ticks::lcg_extra());
    let now = clk();
    let t0 = T0.with(|t| t.get());
    let mut stx = ST.with(|s| s.borrow_mut().take());
    // 1 回の手間: 前の LCG の回から後に前処理が使った手間 (最初はそれまでの前処理の手間)
    // `B` (LCG の勘定を前処理全体と切り離す、親の補足 2026-12-06): 最初の取り分は 1/2 (それまでの LCG 以外の手間と同じ長さ)。
    // 前の回に縮約の成果があれば 1 回の長さを倍にして伸ばす。成果のない間も、回すたびに長さを倍にして試し続ける (閉じる直前まで
    // 成果が見えない証明を取りこぼさない)。ただし成果のない回の手間の合計は、LCG 以外に使った手間を越えない
    let other = (now - t0) - stx.as_ref().map_or(0.0, |s| s.spent);
    // 2 回目 (lpprobe の最初の LP の後) は、その時点から後の LCG 以外の手間を元に、最初の回と同じ規則で短く試し直す
    let b_budget = |s: &State| -> f64 {
        let other = other - s.other0.unwrap_or(0.0);
        if s.last_len <= 0.0 {
            return other;
        }
        let len = 2.0 * s.last_len;
        if s.last_hard {
            len
        } else {
            len.min(other - s.nogain_spent)
        }
    };
    // `V` (親の依頼 2026-12-07): 回の長さを効率で決める。前の回の LCG の効率 (成果 / 手間、成果は学んだ節・固定の Σ(1/2)^長さ) が、
    // LCG 以外の前処理の効率 (前の回までの LCG の回の間に前処理が締めた境界・足した衝突の組を同じ物差しで数えた成果 / その手間の合計) を
    // 上回ったときだけ、前の回の倍の長さで次の回を回す。上回らなければ回さない。lpprobe の最初の LP の後は条件が変わるので、前の回と
    // 同じ長さで 1 回試し直す。最初の回の長さは今まで通り (それまでの前処理の手間)
    // 試作 `ENOMOTO_MIP_ROOTLCGCORE` の `e` ([`lend_eff`]) も、LCG 以外の前処理の成果と手間を数える (数えるだけで回の長さは変えない)
    if has('V') || super::lcgthread::rootlcgcore('e') {
        if let Some(s) = stx.as_mut().filter(|s| s.n == prob.n && s.lo.len() == prob.n) {
            let tightened = (0..prob.n).filter(|&j| prob.col_lo[j] > s.lo[j] || prob.col_up[j] < s.up[j]).count();
            let edges = prob.conflict_edges.len().saturating_sub(s.edges_len);
            s.pre_gain += 0.5 * tightened as f64 + 0.25 * edges as f64;
            s.pre_ticks += now - s.last_end;
            s.edges_len = prob.conflict_edges.len();
        }
    }
    let v_budget = |s: &State| -> f64 {
        if s.v_retry {
            return s.last_used;
        }
        let e_lcg = s.last_gain / s.last_used.max(1.0);
        let e_pre = s.pre_gain / s.pre_ticks.max(1.0);
        if s.last_gain > 0.0 && e_lcg > e_pre {
            2.0 * s.last_used
        } else if has('G') {
            // `G`: 見える成果で続けられなくても、前の回より学んだ節の長さ・LBD の中央値が下がった、または手間あたりの除いた空間が
            // 増えたなら、倍の長さで続ける。ただし兆しだけで続けた回の手間の合計は LCG 以外の手間 (`other`) を越えない
            match (s.g_prev, s.g_last) {
                (Some((l0, b0, r0)), Some((l1, b1, r1))) if l1 < l0 || b1 < b0 || r1 > r0 => (2.0 * s.last_used).min(other - s.g_spent).max(0.0),
                _ => 0.0,
            }
        } else {
            0.0
        }
    };
    if verbose && has('V') {
        if let Some(s) = stx.as_ref() {
            eprintln!(
                "MIP: PRELCG V: last round gain {:.4e} in {:.4e} ticks ({:.4e} per tick), presolve between the rounds gain {:.4e} in {:.4e} ticks ({:.4e} per tick){}",
                s.last_gain,
                s.last_used,
                s.last_gain / s.last_used.max(1.0),
                s.pre_gain,
                s.pre_ticks,
                s.pre_gain / s.pre_ticks.max(1.0),
                if s.v_retry { ", retry after the first LP" } else { "" }
            );
        }
    }
    let mut budget = match &stx {
        None => now - t0,
        Some(s) if has('V') && s.n == prob.n && !s.st.infeasible && !s.closed_opt && !s.eng.closed() && v_budget(s) > 0.0 => v_budget(s),
        Some(_) if has('V') => {
            let pend = stx.as_mut().map_or(0, |s| std::mem::take(&mut s.pending_rc));
            ST.with(|s| *s.borrow_mut() = stx);
            return if pend > 0 { Round::Changed } else { Round::Same };
        }
        Some(s) if has('B') && s.n == prob.n && !s.st.infeasible && !s.closed_opt && !s.eng.closed() && b_budget(s) > 0.0 => b_budget(s),
        Some(s) if !has('B') && s.n == prob.n && s.last_gain > 0.0 && s.restart_eff.is_none_or(|e| s.last_gain >= e * s.last_used) && !s.st.infeasible && !s.closed_opt && !s.eng.closed() && (!has('U') || u_more(s)) => {
            // `ROOTLPP` の `x` ([`note_lpprobe_skipped`]): LP による固定を飛ばした直後の回は、経過の手間を長さにしない
            let skipped = LPP_SKIPPED.with(|f| f.replace(false));
            let el = now - s.last_end;
            let b = if has('U') {
                let cap = 2.0 * s.st.per_round.iter().map(|r| r[1]).fold(0.0, f64::max);
                if skipped { cap } else { el.min(cap) }
            } else if skipped {
                el.max(s.last_used)
            } else {
                el
            };
            // 試作 `ENOMOTO_MIP_LCGZERO` の `p`: 縮約の成果 0 の回が z 回続いていれば長さを 1/2^z に (成果が出れば戻る)
            if super::lcgzero::has('p') { b * super::lcgzero::shrink(s.zero_run) } else { b }
        }
        Some(_) => {
            // 回さない回でも、被約費用で締めた境界があれば前処理をかけ直す
            let pend = stx.as_mut().map_or(0, |s| std::mem::take(&mut s.pending_rc));
            ST.with(|s| *s.borrow_mut() = stx);
            return if pend > 0 { Round::Changed } else { Round::Same };
        }
    };
    // `G`: この回が兆しだけで続けた回か (V の規則だけなら止まる回)
    if has('G') {
        if let Some(s) = stx.as_mut() {
            s.g_cont = !s.v_retry && !(s.last_gain > 0.0 && s.last_gain / s.last_used.max(1.0) > s.pre_gain / s.pre_ticks.max(1.0));
        }
    }
    if !(budget > 0.0) {
        let pend = stx.as_mut().map_or(0, |s| std::mem::take(&mut s.pending_rc));
        ST.with(|s| *s.borrow_mut() = stx);
        return if pend > 0 { Round::Changed } else { Round::Same };
    }
    // `L`: FJ・Local-MIP の暫定解 (1 スレッドなら最初の回の前にここで短く回す。その手間はこの回の LCG の手間に数えない)
    let pre_inc = super::prechain::lcg_take_incumbent(prob);
    // 診断: 暫定解の指紋 (値の並びの FNV)。閉じた行に出す
    let pre_fp = pre_inc.as_ref().map(|x| x.iter().fold(0xcbf2_9ce4_8422_2325u64, |h, v| (h ^ v.to_bits()).wrapping_mul(0x100_0000_01b3)));
    let tr0 = crate::ticks::total();
    let _wall = WallNote(std::time::Instant::now());
    let mut dom = Domain::new(prob);
    if !dom.propagate(prob) {
        // 前処理の境界だけで矛盾 (前処理が自分で見つける): 何もしない
        ST.with(|s| *s.borrow_mut() = stx);
        return Round::Same;
    }
    // `W`: 最初の回の前の前処理の成果 (前処理の前の問題から締めた境界 1/2・足した衝突の組 1/4) と手間 (それまでの前処理の手間)。
    // V の比べる相手 (LCG 以外の前処理の効率) に、最初の回の前の分も入れる
    let w0: (f64, f64) = if has('W') && stx.is_none() {
        ORIG.with(|o| {
            o.borrow().as_ref().filter(|(lo, _, _)| lo.len() == prob.n).map_or((0.0, 0.0), |(lo, up, e0)| {
                let tightened = (0..prob.n).filter(|&j| prob.col_lo[j] > lo[j] || prob.col_up[j] < up[j]).count();
                let edges = prob.conflict_edges.len().saturating_sub(*e0);
                (0.5 * tightened as f64 + 0.25 * edges as f64, now - t0)
            })
        })
    } else {
        (0.0, 0.0)
    };
    // 作る・写し直す
    let mut s = match stx.take() {
        Some(mut s) => {
            let newfix = |j: usize| (s.lo[j] < s.up[j] && prob.col_lo[j] >= prob.col_up[j]) || s.gone.get(j).copied().unwrap_or(false);
            // 先に写しの始めを新しい問題の定義域に置き直す (古い定義域は古い問題の行の数で作ってあり、新しい問題で巻き戻せない)
            s.eng.reset_domain(prob, &dom);
            let keep = s.eng.retain_clauses(prob, |c| c.iter().all(|&(j, _, _)| j < prob.n && !newfix(j)));
            let _ = keep;
            // `N`: 補助の探索役も同じに写し直す
            let nf: Vec<bool> = (0..prob.n).map(newfix).collect();
            for hp in s.helpers.iter_mut() {
                hp.eng.reset_domain(prob, &dom);
                hp.eng.retain_clauses(prob, |c| c.iter().all(|&(j, _, _)| j < prob.n && !nf[j]));
            }
            s.valid.retain(|c| c.iter().all(|&(j, _, _)| j < prob.n && !newfix(j)));
            s.gone.clear();
            s
        }
        None => {
            let phase: Vec<f64> = (0..prob.n)
                .map(|j| {
                    // 目的を良くする向き (最小化)。無限なら反対側、どちらも無限なら 0
                    let (l, u) = (prob.col_lo[j], prob.col_up[j]);
                    let pref = if prob.cost[j] < 0.0 { u } else { l };
                    if pref.is_finite() {
                        pref
                    } else if l.is_finite() {
                        l
                    } else if u.is_finite() {
                        u
                    } else {
                        0.0
                    }
                })
                .collect();
            let mut eng = Engine::new(prob, &dom, phase, true);
            eng.set_dup_who(2);
            State {
                eng,
                n: prob.n,
                lo: Vec::new(),
                up: Vec::new(),
                spent: 0.0,
                last_end: now,
                last_gain: 0.0,
                last_len: 0.0,
                last_hard: false,
                last_hard_gain: 0.0,
                nogain_spent: 0.0,
                zero_run: 0,
                solid_prev: 0,
                other0: None,
                tried: vec![false; prob.n],
                units: HashSet::new(),
                edges: HashSet::new(),
                long_keys: HashSet::new(),
                e_arms: Vec::new(),
                e_keys: HashSet::new(),
                restart_eff: None,
                last_used: 0.0,
                grow_space: 0.0,
                grow_ticks: 0.0,
                grow_n: 0,
                grow_ext: 0.0,
                pre_gain: w0.0,
                pre_ticks: w0.1,
                edges_len: 0,
                v_retry: false,
                g_prev: None,
                g_last: None,
                g_spent: 0.0,
                g_cont: false,
                sol: None,
                feas_units: Vec::new(),
                feas_equiv: Vec::new(),
                gone: Vec::new(),
                pending_rows: Vec::new(),
                valid: Vec::new(),
                obj_dep: false,
                linpre_acc: Vec::new(),
                linpre_n: 0,
                linpre_keys: HashSet::new(),
                closed_opt: false,
                gp: 0.0,
                gc: 0.0,
                pending_rc: 0,
                tp: 0.0,
                tc: 0.0,
                st: Stats::default(),
                leaf: LeafSlot::default(),
                node: NodeSlot::default(),
                first_basis: None,
                helpers: Vec::new(),
                n_keys: HashSet::new(),
                n_st: [0; 10],
            }
        }
    };
    // `Z`: 再スタートの後の最初の回: 前の求解の学んだ節を溜めに入れて続ける (成果には数えない)
    let pend = PENDING.with(|p| p.borrow_mut().take());
    if verbose && has('Z') {
        if let Some(c) = pend.as_ref().filter(|c| c.n != prob.n) {
            eprintln!("MIP: PRELCG Z: not carried (columns {} -> {})", c.n, prob.n);
        }
    }
    if let Some(c) = pend.filter(|c| c.n == prob.n && s.st.rounds == 0) {
        let newfix = |j: usize| c.lo[j] < c.up[j] && prob.col_lo[j] >= prob.col_up[j];
        let kept: Vec<Vec<Lit>> = c.cl.into_iter().filter(|cl| cl.iter().all(|&(j, _, _)| j < prob.n && !newfix(j))).collect();
        for cl in &kept {
            match cl.len() {
                1 => {
                    s.units.insert((cl[0].0, cl[0].1, cl[0].2.to_bits()));
                }
                2 => match (lit01(prob, &cl[0]), lit01(prob, &cl[1])) {
                    (Some(a), Some(b)) => {
                        s.edges.insert((a.min(b), a.max(b)));
                    }
                    _ => {
                        s.long_keys.insert(key(cl));
                    }
                },
                _ => {
                    s.long_keys.insert(key(cl));
                }
            }
        }
        if verbose {
            eprintln!("MIP: PRELCG Z: after the restart: {} learned conflicts carried into the presolve LCG (efficiency of the first presolve LCG {:.3e})", kept.len(), c.eff);
        }
        s.valid.extend(kept.iter().cloned());
        let v = s.valid.clone();
        s.eng.reset_pool(prob, &v);
        s.restart_eff = Some(c.eff);
    }
    s.st.rounds += 1;
    SUM.with(|m| m.borrow_mut().1 += 1);
    // `F`: 前処理の一番前の生成元のうち、今の問題 (行・目的・境界・整数性) で成り立つものだけ使う
    let fgens: Vec<Vec<usize>> = if has('F') {
        let g0: Vec<Vec<usize>> = FRONT_GENS.with(|g| g.borrow().iter().filter(|g| g.len() == prob.n).cloned().collect());
        if g0.is_empty() {
            Vec::new()
        } else {
            super::symmetry::verify_generators(prob, &g0)
                .into_iter()
                .filter(|g| (0..prob.n).all(|j| prob.col_lo[g[j]] == prob.col_lo[j] && prob.col_up[g[j]] == prob.col_up[j] && prob.is_int[g[j]] == prob.is_int[j]))
                .collect()
        }
    } else {
        Vec::new()
    };
    if has('F') {
        s.st.front_gens_used = fgens.len();
        s.st.front_gens = front_gens_len();
    }
    // 軌道の代表 (最小の番号)
    let rep: Option<Vec<usize>> = (!fgens.is_empty()).then(|| {
        let mut r: Vec<usize> = (0..prob.n).collect();
        fn find(r: &mut [usize], x: usize) -> usize {
            let mut x = x;
            while r[x] != x {
                r[x] = r[r[x]];
                x = r[x];
            }
            x
        }
        for g in &fgens {
            for j in 0..prob.n {
                let (a, b) = (find(&mut r, j), find(&mut r, g[j]));
                if a != b {
                    let (lo, hi) = (a.min(b), a.max(b));
                    r[hi] = lo;
                }
            }
        }
        (0..prob.n).map(|j| find(&mut r, j)).collect()
    });
    // 試作 `ENOMOTO_MIP_PRECHAIN` の `L` (受け渡しは prechain.rs の側): FJ・Local-MIP の暫定解を phase に、目的の刻みがあれば打ち切り値にも使う
    // (刻みがなければ打ち切り値の段に入れないので、解には置かず実行可能性だけの探索を続ける)
    if let Some(x) = pre_inc {
        let z = prob.objective(&x);
        if s.sol.as_ref().is_none_or(|y| z < prob.objective(y) - 1e-9 * z.abs().max(1.0)) {
            // `J` (既定は切、analysis/regprobe_20261208 の 7 節): 暫定解を phase に置かない (値だけ打ち切り値に使う)。どの FJ のスレッドが
            // どの解を先に見つけたかで探索の道が変わらないようにする (chromaticindex1024-7 の 4T で前処理の LCG の秒が 6〜63 秒に揺れた)。
            // 初めは `P` にしたが、EwwjY の段 2 の `P` (プロービングを LCG の手に置き換える) と重なっていたので `J` に移した
            if !has('J') {
                s.eng.set_phase(prob, &x);
            }
            if prob.objective_step().is_some() {
                s.sol = Some(x);
            }
        }
    }
    let mut gain = 0.0;
    // 溜めに打ち切り値に頼る節があり (前の回までに暫定解の打ち切り値の下で探した)、その暫定解をもう持っていなければ、この回の
    // プロービングと探索の結果も打ち切り値に頼るのに、それを受け止める暫定解がない。前処理には返さず (長さ 1 は打ち切り値に頼る締めとして
    // FJ の範囲にだけ渡す)、実行不能とも言わない。暫定解は前処理の後に開始解として取り出され `s.sol` が空になるので、対称性の検出の後の回
    // ([`after_detect`]) がこれに当たる (fuzz_sym 1T の種 24: 頼る固定を大域的な固定として返し、軌道で広げて実行不能と答えた)。
    // 暫定解を持つ回は今まで通り (打ち切り値で絞った前処理は `prechain::must_start` で暫定解を開始解に持たせる)
    let dep = s.obj_dep && s.sol.is_none();
    let mut pout = ProbeOut::default();
    // 手の配分: 前の回までの成果 / 手間の比で分ける (両方の手に記録がそろうまでは半分ずつ)
    let (rp, rc) = (s.gp / s.tp.max(1.0), s.gc / s.tc.max(1.0));
    let share_p = if has('p') || has('P') {
        0.0
    } else if has('c') {
        1.0
    } else if s.tp > 0.0 && s.tc > 0.0 && rp + rc > 0.0 {
        rp / (rp + rc)
    } else {
        0.5
    };
    // プロービングの手: 未試行の自由な 0-1 列を、活動度の大きい順 (同じなら番号順) に
    let mut gain_p = 0.0;
    let tp0 = crate::ticks::total();
    if share_p > 0.0 {
        let act = s.eng.activity().to_vec();
        let all: Vec<usize> = (0..prob.n).filter(|&j| bin(prob, j) && !s.tried[j]).collect();
        // `F`: 軌道の代表 1 本だけ試す (代表 = 軌道の中の最小の番号。結果は軌道で広げて返す)
        let mut cols: Vec<usize> = all.iter().copied().filter(|&j| rep.as_ref().is_none_or(|r| r[j] == j)).collect();
        s.st.rep_skipped += all.len() - cols.len();
        cols.sort_by(|&a, &b| act[b].total_cmp(&act[a]).then(a.cmp(&b)));
        // 試作 `ENOMOTO_MIP_LINPRE`: 溜めの節が打ち切り値に頼る間に学ぶ線形の行には印を付ける
        s.eng.lin_set_dep(s.obj_dep);
        let k = s.eng.probe_sweep(prob, None, &cols, share_p * budget, &mut pout);
        for &j in &cols[..k.min(cols.len())] {
            s.tried[j] = true;
        }
        // 全部調べ終えたら、次の回は (問題が変わっていれば) 始めから調べ直す
        if k >= cols.len() {
            s.tried.iter_mut().for_each(|t| *t = false);
        }
    }
    let tp_used = crate::ticks::total() - tp0;
    let mut learned: Vec<Vec<Lit>> = Vec::new();
    let mut end_closed = false;
    let mut closed_opt = false;
    let mut conflicts = 0u64;
    let tc0 = crate::ticks::total();
    // `q`: この回の葉の LP を今の問題で作る (LP の手間はこの回の手間に入る)
    // `M`: 途中の段の LP は、LP による固定の最初の LP の基底がある回だけ (基底は葉の LP が取り出す前に写す)
    s.node.lp = None;
    s.node.basis = if has('M') { s.first_basis.clone() } else { None };
    s.node.on = s.node.basis.is_some();
    s.node.used = 0.0;
    s.node.st = [0; 5];
    s.node.t0 = crate::ticks::total();
    s.node.budget = budget;
    s.leaf = LeafSlot { on: has('q'), basis: s.first_basis.take(), ..Default::default() };
    let lp0 = (s.st.leaf_lp[0], s.st.leaf_lp_secs);
    let mut iters = 0u32;
    // `L`: 打ち切り値に頼る長さ 1 の衝突 (前処理には使わない。FJ の範囲にだけ渡す)
    let mut obj_units: Vec<Lit> = Vec::new();
    // 試作 `ENOMOTO_MIP_HEURCL` の `f` ([`super::prechain::lcg_give`]): この回に打ち切り値の下で学んだ節と、その打ち切り値 (定数項を含む目的値)
    let mut obj_cl: Vec<(Vec<Lit>, f64)> = Vec::new();
    // `L`: 打ち切り値の下での衝突と学んだ節の数 (暫定解を使えた量)
    let mut obj_used = (0u64, 0u64);
    // 目的の刻み (解が出てから打ち切り値を決めるのに使う。1 回だけ求める)
    let step = prob.objective_step();
    // 衝突から学ぶ探索: 解がなければ打ち切り値なし (実行可能性だけ。学んだ節は前処理に使う)。解が出たら、その目的値より厳密に良い格子の点を
    // 打ち切り値にして続ける (目的の刻みがある問題だけ。学んだ節は打ち切り値に頼るので前処理には使わず、探索役の中と根・木だけで使う)
    // `E` (深さ k の試行の手): 探索の取り分を、CDCL の手 (深さの上限なし) と深さ k = 2, 4, … の試行の手に、前の回までの効率
    // (学んだ節の Σ(1/2)^長さ / 手間) で分ける ([`e_plan`])。`E` がなければ CDCL の手だけ (今まで通り)
    let plan: Vec<(usize, f64)> = if has('E') { e_plan(&mut s, budget - (crate::ticks::total() - tr0)) } else { vec![(0, f64::INFINITY)] };
    let mut e_log: Vec<(usize, f64, f64)> = Vec::new();
    // `G`: この回に学んだ節の長さ・LBD と除いた空間 (`I` なら文字の重みは範囲の割合)
    let mut g_lens: Vec<f64> = Vec::new();
    let mut g_lbds: Vec<f64> = Vec::new();
    let mut g_space = 0.0f64;
    // 試作 `N` (ポートフォリオ型): この回に並べる補助の探索役の数を決め、連鎖 (FJ・Local-MIP) のスレッドを回の間だけ借りる
    let n_threads = THREADS.load(std::sync::atomic::Ordering::Relaxed);
    let n_chain = super::prechain::chain_state();
    let _n_lend = LendGuard;
    let n_active = if has('N') && n_threads >= 2 && !has('c') {
        let want = n_plan(n_threads, n_chain.is_some());
        // 連鎖があれば、補助の数だけ連鎖のスレッドを回の間だけ借りる (連鎖には 1 本残る)
        let k = match n_chain {
            None => want,
            Some(_) => super::prechain::lend(want),
        };
        s.n_st[9] += k as u64;
        while s.helpers.len() < k {
            let (ph, unit) = helper_style(prob, s.helpers.len());
            let mut e = Engine::new(prob, &dom, ph, true);
            e.set_restart_unit(unit);
            e.import_clauses(prob, &s.valid);
            s.helpers.push(Helper { eng: e, leaf: LeafSlot::default(), leaves: [0; 2], lp_st: [0; 5], lp_secs: 0.0 });
        }
        for hp in s.helpers.iter_mut() {
            hp.leaf = LeafSlot { on: has('q'), ..Default::default() };
        }
        k
    } else {
        0
    };
    // `PRGROW`: 今の一切れの始めの手間と、その間に学んだ新しい節の重み (打ち切り値の下だけ)
    let grow_on = prgrow() && plan.len() == 1;
    let (mut gs_t0, mut gs_space) = (crate::ticks::total(), 0.0f64);
    // 診断: この一切れに学んだ節の長さ・LBD・衝突の数 (`PRGROW` の行に出す)
    let (mut gs_lens, mut gs_lbds, mut gs_conf): (Vec<u32>, Vec<u32>, u64) = (Vec::new(), Vec::new(), 0);
    for &(cap, slice) in &plan {
        if !(slice > 0.0) {
            continue;
        }
        let arm_t0 = crate::ticks::total();
        let mut arm_end = (arm_t0 + slice).min(tr0 + budget);
        let mut arm_gain = 0.0f64;
        let prev_cap = super::lcg::DEPTH_CAP.with(|c| c.replace(cap));
        loop {
            let mut rest = arm_end - crate::ticks::total();
            // 試作 `ENOMOTO_MIP_PRGROW` ([`prgrow`]): 予算を使い切ったとき、打ち切り値の下の証明が進んでいる (この一切れの成果 ÷ 手間が、
            // これまでの打ち切り値の下の一切れの通算の成果 ÷ 手間以上) なら、次の一切れを「この一切れの長さ × 効率の比」だけ足す
            if grow_on && !(rest > 0.0) && s.sol.is_some() && !(has('c') || pout.infeasible || s.closed_opt || past_deadline()) {
                let t = crate::ticks::total() - gs_t0;
                let e = gs_space / t.max(1.0);
                // 比べる相手は、この一切れも含めた通算の効率 (比は通算の手間 ÷ この一切れの手間を越えないので、1 回に足す長さは
                // それまでの手間の合計まで。前の一切れの効率がごく小さいと、含めない比が跳ねた: drayage-25-23 1T で 235 倍、1.5e10 ticks)
                let had_before = s.grow_ticks > 0.0;
                let ebar = (s.grow_space + gs_space) / (s.grow_ticks + t).max(1.0);
                // 長さ = この一切れの長さ × (この一切れの効率 ÷ それまでの通算の効率)。比べる相手がなければ同じ長さ。次の一切れの見込みの成果
                // (効率 × 長さ) が単位節 1 本分の重み (1/2) に届かなければ止める
                let ext = if prgrow_diag() {
                    t
                } else {
                    let x = if had_before && ebar > 0.0 { t * e / ebar } else { t };
                    if e * x >= 0.5 { x } else { 0.0 }
                };
                let med = |v: &mut Vec<u32>| if v.is_empty() { 0 } else { v.sort_unstable(); v[v.len() / 2] };
                let (ml, mb, nc) = (med(&mut gs_lens), med(&mut gs_lbds), gs_conf);
                gs_lens.clear();
                gs_lbds.clear();
                gs_conf = 0;
                if verbose {
                    eprintln!("MIP: PRGROW: round {}: slice {:.3e} ticks, {nc} conflicts, learned len med {ml} lbd med {mb}, space {:.4e} ({:.4e} per tick) vs before {:.4e} per tick ({:.3e} ticks); extend {:.3e} ticks", s.st.rounds, t, gs_space, e, ebar, s.grow_ticks, ext);
                }
                s.grow_space += gs_space;
                s.grow_ticks += t;
                gs_t0 = crate::ticks::total();
                gs_space = 0.0;
                if ext > 0.0 {
                    s.grow_n += 1;
                    s.grow_ext += ext;
                    budget += ext;
                    arm_end += ext;
                    rest = arm_end - crate::ticks::total();
                }
            }
            if has('c') || pout.infeasible || !(rest > 0.0) || s.closed_opt || past_deadline() {
                break;
            }
            let lim = match &s.sol {
                None => f64::INFINITY,
                Some(x) => match limit_after(prob, step, x) {
                    Some(l) => l,
                    None => break,
                },
            };
            let obj: Vec<(usize, f64)> = if lim.is_finite() { (0..prob.n).filter(|&j| prob.cost[j] != 0.0).map(|j| (j, prob.cost[j])).collect() } else { Vec::new() };
            // 目的の項がなければ打ち切り値で刈れない (同じ解を見つけ続ける: mip_fuzz_vs_highs の種 107)
            if lim.is_finite() && obj.is_empty() {
                break;
            }
            let stop = std::sync::atomic::AtomicBool::new(false);
            let max_len = super::solver::conflict_max_len_of(prob.nint);
            let prm = Params { budget_ticks: rest, deadline: None, max_len, obj: &obj, phase: Vec::new(), stop: Some(&stop), max_restarts: u64::MAX };
            let mut sol = None;
            let mut h = PHost { p: prob, sol: &mut sol, stop: &stop, lim, leaves: &mut s.st.leaves, leaf: &mut s.leaf, node: &mut s.node, lp_st: &mut s.st.leaf_lp, lp_secs: &mut s.st.leaf_lp_secs, tick_end: tr0 + budget };
            let tk = crate::ticks::total();
            let prev = super::lcg::COUNT_OBJ_ROW.with(|c| c.replace(true));
            // 試作 `ENOMOTO_MIP_LINPRE`: 打ち切り値で探す間と、溜めの節が打ち切り値に頼る間に学ぶ線形の行には印を付ける
            s.eng.lin_set_dep(s.obj_dep || lim.is_finite());
            // 試作 `N`: 補助の探索役を同じ取り分で並べて回す (主が終わったら止める)。補助の結果は下で主の結果に足す
            let nh = n_active.min(s.helpers.len());
            let dep_now = s.obj_dep || lim.is_finite();
            let hstops: Vec<std::sync::atomic::AtomicBool> = (0..nh).map(|_| std::sync::atomic::AtomicBool::new(false)).collect();
            let pr: &MipProblem = &*prob;
            let (mut out, hres) = std::thread::scope(|sc| {
                let hs: Vec<_> = s.helpers[..nh]
                    .iter_mut()
                    .zip(hstops.iter())
                    .map(|(hp, hstop)| {
                        let obj = &obj;
                        sc.spawn(move || {
                            super::lcg::COUNT_OBJ_ROW.with(|c| c.set(true));
                            super::lcg::DEPTH_CAP.with(|c| c.set(cap));
                            hp.eng.lin_set_dep(dep_now);
                            let hprm = Params { budget_ticks: rest, deadline: None, max_len, obj, phase: Vec::new(), stop: Some(hstop), max_restarts: u64::MAX };
                            let mut hsol = None;
                            let te = crate::ticks::total() + rest;
                            // 補助の探索役は `M` (途中の段の LP) を使わない (何もしない置き場を渡す)
                            let mut nslot = NodeSlot::default();
                            let mut hh = PHost { p: pr, sol: &mut hsol, stop: hstop, lim, leaves: &mut hp.leaves, leaf: &mut hp.leaf, node: &mut nslot, lp_st: &mut hp.lp_st, lp_secs: &mut hp.lp_secs, tick_end: te };
                            // `w`: 補助のスレッドでも、ふだん数えない LCG の手間を数える (`lcg_extra` はスレッドごと。主は回の始めで立てる)
                            let _lx = crate::ticks::lcg_extra_guard(has('w'));
                            let (_, o) = hp.eng.solve_under(pr, None, &hprm, &mut hh, &[]);
                            let closed = o.end == End::Closed && o.unknown_leaves == 0 && !hp.eng.is_tainted();
                            (o, hsol, closed)
                        })
                    })
                    .collect();
                // 試作の診断 `ENOMOTO_MIP_PRELCG_KNUTH` ([`super::lcg::knuth_dives`]): 主の探索役の呼び出しの間だけ潜る
                let kn = super::lcg::knuth_k() > 0;
                if kn {
                    super::lcg::KNUTH_ON.with(|f| f.set(true));
                }
                let (_, o) = s.eng.solve_under(pr, None, &prm, &mut h, &[]);
                if kn {
                    super::lcg::KNUTH_ON.with(|f| f.set(false));
                }
                for hstop in &hstops {
                    hstop.store(true, std::sync::atomic::Ordering::Relaxed);
                }
                let r: Vec<_> = hs.into_iter().map(|t| t.join().expect("PRELCG N helper")).collect();
                (o, r)
            });
            super::lcg::COUNT_OBJ_ROW.with(|c| c.set(prev));
            if super::lcg::knuth_k() > 0 {
                if let Some((lr, dead, kt, md)) = s.eng.knuth_now(prob, &obj, lim) {
                    eprintln!(
                        "MIP: KNUTH round-end round {} conflicts {} ticks {:.4e} closed {} log2R {:.3} mean depth {:.2} dead {:.3} dive ticks {:.3e}",
                        s.st.rounds, out.conflicts, crate::ticks::total() - tk, s.eng.closed(), lr, md, dead, kt
                    );
                }
            }
            let mut help_closed = false;
            if nh > 0 {
                s.n_st[1] += nh as u64;
                // 主の学んだ節の良い半分を補助へ、補助の学んだ節の良い半分を主と、ほかの補助へ
                let main_share = lbd_better_half(&out.learned, &out.learned_lbd);
                let mut help_share: Vec<Vec<Vec<Lit>>> = Vec::new();
                for (o, hsol, closed) in hres {
                    s.n_st[2] += o.conflicts;
                    s.n_st[3] += o.learned.len() as u64;
                    for c in &o.learned {
                        if s.n_keys.insert(key(c)) {
                            s.n_st[4] += 1;
                        }
                    }
                    help_share.push(lbd_better_half(&o.learned, &o.learned_lbd));
                    // 前処理への成果は全スレッドの和 (大域的に正しい節。打ち切り値の下なら主と同じく打ち切り値に頼る節として扱われる)
                    out.conflicts += o.conflicts;
                    out.learned_lbd.extend(o.learned_lbd.iter().copied());
                    out.learned.extend(o.learned);
                    if closed {
                        s.n_st[5] += 1;
                        help_closed = true;
                    }
                    // 補助の解: 主に解がなければ、補助の解のうち一番良いもの (どれも打ち切り値以下)
                    if let Some(x) = hsol {
                        s.n_st[6] += 1;
                        let better = sol.as_ref().is_none_or(|y: &Vec<f64>| prob.objective(&x) < prob.objective(y));
                        if better {
                            sol = Some(x);
                        }
                    }
                }
                for c in &out.learned {
                    s.n_keys.insert(key(c));
                }
                // `O` (比べ用): 補助の節を主の探索役 (木へ持ち越す) に渡さない (前処理への成果の和と、補助どうしの渡し合いはそのまま)
                if !has('O') {
                    let to_main: Vec<Vec<Lit>> = help_share.iter().flatten().cloned().collect();
                    s.n_st[7] += s.eng.import_clauses(prob, &to_main) as u64;
                }
                for (i, hp) in s.helpers[..nh].iter_mut().enumerate() {
                    let mut give = main_share.clone();
                    for (k, hsh) in help_share.iter().enumerate() {
                        if k != i {
                            give.extend(hsh.iter().cloned());
                        }
                    }
                    s.n_st[8] += hp.eng.import_clauses(prob, &give) as u64;
                }
            }
            if has('G') {
                g_lens.extend(out.learned.iter().map(|c| c.len() as f64));
                g_lbds.extend(out.learned_lbd.iter().map(|&b| b as f64));
                g_space += out.learned.iter().map(|c| clause_weight(prob, c)).sum::<f64>();
            }
            if has('E') {
                for c in &out.learned {
                    if s.e_keys.insert(key(c)) {
                        arm_gain += crate::mip::half_pow(c.len() as i32);
                    }
                }
            }
            conflicts += out.conflicts;
            iters += 1;
            // 手間を使わずに戻った (進めない): 止める
            let no_work = crate::ticks::total() - tk <= 0.0;
            // `N`: 補助の探索役が閉じた (同じ問題・同じ打ち切り値で、確かめられない葉なしに探し切った) なら、主が閉じたのと同じ
            let closed = (out.end == End::Closed && out.unknown_leaves == 0 && !s.eng.is_tainted()) || help_closed;
            if lim.is_finite() {
                // 打ち切り値に頼る節 (前処理には使わない。根・木には持ち越す)
                s.obj_dep = true;
                s.valid.extend(out.learned.iter().cloned());
                obj_units.extend(out.learned.iter().filter(|c| c.len() == 1).map(|c| c[0]));
                if super::solver::heurcl('f') {
                    obj_cl.extend(out.learned.iter().filter(|c| c.len() > 1).map(|c| (c.clone(), lim + prob.offset)));
                }
                obj_used.0 += out.conflicts;
                obj_used.1 += out.learned.len() as u64;
                gs_lens.extend(out.learned.iter().map(|c| c.len() as u32));
                gs_lbds.extend(out.learned_lbd.iter().copied());
                gs_conf += out.conflicts;
                for c in &out.learned {
                    if s.long_keys.insert(key(c)) && (s.restart_eff.is_none() || c.len() <= 2) {
                        gain += clause_weight(prob, c);
                        gs_space += clause_weight(prob, c);
                    }
                }
                if let Some(x) = sol {
                    // 打ち切り値より良い解だけ受け取る (良くならなければ止める。許容誤差の内で同じ点を見つけ続けないように)
                    if prob.objective(&x) - prob.offset <= lim && !no_work {
                        s.sol = Some(x);
                        continue;
                    }
                    if prob.objective(&x) - prob.offset <= lim {
                        s.sol = Some(x);
                    }
                    break;
                }
                if closed {
                    // 暫定解より厳密に良い格子の点の解はない: 暫定解が最適
                    closed_opt = true;
                    s.closed_opt = true;
                }
                // `PRGROW`: 予算を使い切って戻ったなら、輪の頭で伸ばすかを決める
                if grow_on && !closed && !no_work && !(arm_end - crate::ticks::total() > 0.0) {
                    continue;
                }
                break;
            }
            s.valid.extend(out.learned.iter().cloned());
            learned.extend(out.learned);
            if let Some(x) = sol {
                s.st.sol = true;
                s.sol = Some(x);
                if no_work {
                    break;
                }
                continue;
            }
            // 解がなく、確かめられない葉もなく閉じた: 実行不能
            end_closed = closed && out.solutions == 0;
            break;
        }
        super::lcg::DEPTH_CAP.with(|c| c.set(prev_cap));
        let arm_used = crate::ticks::total() - arm_t0;
        if has('E') {
            if let Some(a) = s.e_arms.iter_mut().find(|a| a.0 == cap) {
                a.1 += arm_gain;
                a.2 += arm_used;
            }
            e_log.push((cap, arm_gain, arm_used));
        }
        if end_closed || closed_opt || s.closed_opt || pout.infeasible || has('c') {
            break;
        }
    }
    // `N`: 借りたスレッドを返し、補助の探索役の葉の数えを主に足し、次の回の数を成果で決める
    drop(_n_lend);
    if n_active > 0 {
        s.n_st[0] += 1;
        for hp in s.helpers.iter_mut() {
            for k in 0..2 {
                s.st.leaves[k] += std::mem::take(&mut hp.leaves[k]);
            }
            for k in 0..5 {
                s.st.leaf_lp[k] += std::mem::take(&mut hp.lp_st[k]);
            }
            s.st.leaf_lp_secs += std::mem::take(&mut hp.lp_secs);
            hp.leaf = LeafSlot::default();
        }
        eprintln!(
            "PRELCG_N: round {} helpers {} chain {:?} slices {} conflicts {} learned {} new {} closed {} sols {} to_main {} to_helpers {} lent {}",
            s.st.rounds, n_active, n_chain.map(|c| c.0), s.n_st[1], s.n_st[2], s.n_st[3], s.n_st[4], s.n_st[5], s.n_st[6], s.n_st[7], s.n_st[8], s.n_st[9]
        );
    }
    if verbose && has('E') {
        let t: Vec<String> = e_log.iter().map(|&(c, g, u)| format!("{}: gain {:.4} in {:.3e} ticks", if c == 0 { "CDCL".to_string() } else { format!("depth {c}") }, g, u)).collect();
        eprintln!("MIP: PRELCG E round {}: {}; trials without a conflict {}", s.st.rounds, t.join(", "), super::lcg::DEPTH_TRIALS.with(|c| c.get()));
    }
    // 試作 `ENOMOTO_MIP_CLSIMP` の `p` ([`super::clause_simp`]): 回の終わりに学んだ節を包摂・vivification で簡単にする。
    // 溜めに確かめられない葉を外した節があれば回さない。縮んだ節は、打ち切り値に頼る節が溜めになければ (`obj_dep` が偽)
    // 学んだ節と同じに前処理へ返す (長さ 1 は固定、0-1 の長さ 2 は `conflict_edges`)。頼るなら根・木に持ち越すだけ
    if super::clause_simp::has('p') && !s.eng.is_tainted() {
        if let Some(o) = s.eng.simplify_clauses(prob, None) {
            s.st.clsimp[0] += o.removed;
            s.st.clsimp[1] += o.shrunk;
            s.st.clsimp[2] += o.shrunk_lits;
            s.st.clsimp[3] += o.units.len();
            s.st.clsimp[4] += o.pairs.len();
            s.valid.extend(o.new_clauses.iter().cloned());
            if s.obj_dep {
                obj_units.extend(o.units.iter().copied());
            } else {
                learned.extend(o.new_clauses);
            }
        }
    }
    // `q`: 葉の LP は回ごとに作り直す (次の回は問題が変わる)
    s.st.leaf_lp_warm += s.leaf.warm;
    s.st.leaf_lp_rows[0] += s.leaf.rows[0];
    s.st.leaf_lp_rows[1] += s.leaf.rows[1];
    s.leaf = LeafSlot::default();
    // 確かめられない葉を外したノードの中だけの節が溜めに入ったら、大域的に正しい節だけで溜めを作り直す (残すと次の回のプロービングの手や
    // 探索がそれで伝播し、正しくない固定を出す: fuzz_objint の種 787)
    if s.eng.is_tainted() {
        s.st.untainted += 1;
        let v = s.valid.clone();
        s.eng.reset_pool(prob, &v);
    }
    // `N`: 補助の探索役も同じに作り直す
    if s.helpers.iter().any(|hp| hp.eng.is_tainted()) {
        let v = s.valid.clone();
        for hp in s.helpers.iter_mut().filter(|hp| hp.eng.is_tainted()) {
            hp.eng.reset_pool(prob, &v);
        }
    }
    // 試作 `ENOMOTO_MIP_EQLIT` の `p` ([`super::eqlit`]): 回の終わりに、探索役の溜め・含意の表の組・行の含意のグラフで同値の文字をまとめ、
    // 溜めを代表の文字で書き直し、同値の行を置く (溜めは上で大域的に正しい節だけになっている)。前処理へ返すかは下で決める
    let eq_res = if super::eqlit::has('p') { s.eng.eq_round(prob) } else { None };
    let tc_used = crate::ticks::total() - tc0;
    // 溜めが打ち切り値に頼り (暫定解より厳密に良い解についてだけ正しい節がある)、暫定解を持つ回の矛盾は、「暫定解より厳密に良い解はない」
    // (暫定解が最適) の意味で、実行不能ではない (fuzz_rcbig 1T の種 86、`AW`: lpprobe の最初の LP の後の回のプロービングが矛盾し、
    // 実行不能と答えた)。暫定解が今の問題で実行可能なら下の閉じた段 (列をその値に固定) にし、そうでなければこの回の結果を返さない
    let closed_by_cut = (pout.infeasible || end_closed) && s.obj_dep && s.sol.is_some();
    let dep = dep || closed_by_cut;
    if (pout.infeasible || end_closed) && !dep {
        s.st.infeasible = true;
        s.st.ticks += crate::ticks::total() - tr0;
        if verbose {
            eprintln!("MIP: PRELCG round {}: the problem is infeasible ({} by probing moves, {} by conflict learning)", s.st.rounds, pout.infeasible, end_closed);
        }
        SUM.with(|m| m.borrow_mut().2 = format!("infeasible@round{}", s.st.rounds));
        ST.with(|c| *c.borrow_mut() = Some(s));
        return Round::Infeasible;
    }
    // 見つけた解が狭い許容誤差 (1e-9) で実行可能でなければ (`q` の葉の LP の解は連続列が 1e-6 の内でだけ実行可能なことがある)、
    // 前処理の中では閉じない (固めた問題が後の前処理のより狭い許容誤差で実行不能になると、誤った実行不能になる。Gzru の指摘)。
    // 閉じる近道を失うだけで、根・木が同じ答えに着く
    let closed_opt = (closed_opt || closed_by_cut) && s.sol.as_ref().is_some_and(|x| prob.is_feasible(x, 1e-9));
    if closed_opt {
        // 見つけた解が最適: 列をその値に固定して前処理をかけ直す (前処理は空の問題になる。後処理で元の問題の解に戻る)
        let x = s.sol.clone().unwrap();
        for j in 0..prob.n {
            prob.col_lo[j] = x[j];
            prob.col_up[j] = x[j];
        }
        s.st.closed_opt = true;
        s.st.ticks += crate::ticks::total() - tr0;
        if verbose {
            eprintln!("MIP: PRELCG round {}: closed: the solution {:.10e} found in the presolve is optimal (no better lattice point); all columns fixed to it", s.st.rounds, prob.objective(&x));
            // 診断: この回の手間・矛盾・秒と、phase に置いた暫定解の指紋 (前処理の LCG の揺れの調べ、analysis/regprobe_20261208 の 7 節)
            let fp = pre_fp.unwrap_or(0);
            eprintln!(
                "MIP: PRELCG round {}: closed after {:.3e} ticks (budget {:.3e}), {conflicts} conflicts, {:.2}s; phase incumbent fingerprint {fp:016x}",
                s.st.rounds,
                crate::ticks::total() - tr0,
                budget,
                _wall.0.elapsed().as_secs_f64()
            );
        }
        SUM.with(|m| m.borrow_mut().2 = format!("optimal@round{}", s.st.rounds));
        s.lo.clone_from(&prob.col_lo);
        s.edges_len = prob.conflict_edges.len();
        s.up.clone_from(&prob.col_up);
        ST.with(|c| *c.borrow_mut() = Some(s));
        return Round::Changed;
    }
    // `r`: 結果を前処理に返さない (成果は数える)
    // `F` は軌道で広げてから返す (生成元が成り立たなくなったら返さない)
    let no_return = has('r') || !(has('R') || (has('F') && !fgens.is_empty()));
    // 成果を集める: 長さ 1 の衝突 (境界)、0-1 の衝突の組、長い衝突。手ごとの成果も数える (真ならプロービングの手から)
    let mut units: Vec<(Lit, bool)> = pout.units.iter().map(|&u| (u, true)).collect();
    let mut units_before = 0usize;
    let mut new_edges: Vec<((u32, u32), bool)> = pout.edges.iter().map(|&e| (e, true)).collect();
    // 打ち切り値に頼る節の分 (上で数えた) は探索の手の成果
    let mut gain_c = gain;
    // 長い衝突の分 (`B` の「縮約の成果」に数えない)
    let mut gain_long = 0.0f64;
    for c in &learned {
        match c.len() {
            1 => units.push((c[0], false)),
            2 => {
                if let (Some(a), Some(b)) = (lit01(prob, &c[0]), lit01(prob, &c[1])) {
                    if a / 2 != b / 2 {
                        new_edges.push(((a.min(b), a.max(b)), false));
                    }
                }
                s.st.learned[1] += 1;
            }
            k => {
                s.st.learned[2] += 1;
                if s.long_keys.insert(key(c)) && s.restart_eff.is_none() {
                    let w = clause_weight(prob, c);
                    gain += w;
                    gain_c += w;
                    gain_long += w;
                }
            }
        }
    }
    s.st.learned[0] += learned.iter().filter(|c| c.len() == 1).count() as u64;
    // `F`: 長さ 1 の衝突を、確かめた生成元で軌道ごとに閉じるまで広げる
    if !fgens.is_empty() && !no_return {
        units_before = units.len();
        let mut seen: HashSet<(usize, bool, u64)> = units.iter().map(|&((j, u, v), _)| (j, u, v.to_bits())).collect();
        let mut i = 0;
        while i < units.len() {
            let ((j, up, v), fp) = units[i];
            i += 1;
            for g in &fgens {
                let t = g[j];
                if t != j && seen.insert((t, up, v.to_bits())) {
                    units.push(((t, up, v), fp));
                }
            }
        }
        s.st.front_units[0] += units_before;
        s.st.front_units[1] += units.len();
    }
    s.st.conflicts += conflicts;
    let mut changed = std::mem::take(&mut s.pending_rc) > 0;
    // 溜めが打ち切り値に頼り、暫定解を持つ回 (`dep` が偽): 前処理へ返すのは、暫定解が満たすものだけ (返した結果は「暫定解より良い解」で
    // 成り立つが、暫定解そのものを破ることがある。破るものを返すと、前処理の後の問題で暫定解が実行不能になって捨てられ、最適解を失う。
    // 比べ用の `R` の fuzz_eqlit の種 4: FJ の暫定解 −97 (最適) の下で学んだ同値を返し、−97 が捨てられて −92 と答えた)。破る境界は
    // 打ち切り値に頼る境界と同じく FJ の範囲にだけ渡し、組・同値は返さない
    let solx: Option<Vec<f64>> = if s.obj_dep { s.sol.clone().filter(|x| x.len() == prob.n) } else { None };
    let unit_ok = |j: usize, up: bool, v: f64| solx.as_ref().is_none_or(|x| if up { x[j] >= v + 1.0 - 1e-6 } else { x[j] <= v - 1.0 + 1e-6 });
    let lit_true = |x: &[f64], l: u32| {
        let j = (l / 2) as usize;
        if l % 2 == 0 { x[j] >= 0.5 } else { x[j] < 0.5 }
    };
    // 境界: 衝突 {x <= v} なら x >= v + 1、{x >= v} なら x <= v − 1 (整数列だけ)
    for &((j, up, v), from_p) in &units {
        if j >= prob.n || !prob.is_int[j] || !s.units.insert((j, up, v.to_bits())) {
            continue;
        }
        if dep || !unit_ok(j, up, v) {
            obj_units.push((j, up, v));
            gain += 0.5;
            if from_p {
                gain_p += 0.5;
            } else {
                gain_c += 0.5;
            }
            continue;
        }
        s.feas_units.push((j, up, v));
        let was_bin = bin(prob, j);
        if no_return {
            gain += 0.5;
            if from_p {
                gain_p += 0.5;
            } else {
                gain_c += 0.5;
            }
            continue;
        }
        if up {
            if v + 1.0 > prob.col_lo[j] {
                prob.col_lo[j] = v + 1.0;
                changed = true;
            }
        } else if v - 1.0 < prob.col_up[j] {
            prob.col_up[j] = v - 1.0;
            changed = true;
        }
        if prob.col_lo[j] > prob.col_up[j] {
            s.st.infeasible = true;
            ST.with(|c| *c.borrow_mut() = Some(s));
            return Round::Infeasible;
        }
        if was_bin {
            s.st.fixed01 += 1;
        } else {
            s.st.bounds += 1;
        }
        gain += 0.5;
        if from_p {
            gain_p += 0.5;
        } else {
            gain_c += 0.5;
        }
    }
    // 衝突の組 (固定された列に触れるものは捨てる)。行 (と前からある組) の衝突グラフにすでにある組は数えず足さない (重なりは数えない)。
    // 同じ組は 1 度だけ数える
    let mut added_edges: Vec<(u32, u32)> = Vec::new();
    if dep {
        new_edges.clear();
    }
    if let Some(x) = solx.as_ref() {
        new_edges.retain(|&((a, b), _)| !(lit_true(x, a) && lit_true(x, b)));
    }
    let g = (!new_edges.is_empty()).then(|| {
        let binary: Vec<bool> = (0..prob.n).map(|j| bin(prob, j)).collect();
        super::clique::CliqueGraph::build_with(prob.n, &prob.rows, &prob.row_lo, &prob.row_up, &binary, &prob.col_lo, &prob.col_up, &prob.conflict_edges)
    });
    let mut known = 0usize;
    for ((a, b), from_p) in new_edges {
        let (ja, jb) = ((a / 2) as usize, (b / 2) as usize);
        if ja == jb || !bin(prob, ja) || !bin(prob, jb) {
            continue;
        }
        if g.as_ref().is_some_and(|g| g.adjacent(a, b)) {
            known += 1;
            continue;
        }
        if s.edges.insert((a, b)) {
            gain += 0.25;
            if from_p {
                gain_p += 0.25;
            } else {
                gain_c += 0.25;
            }
            added_edges.push((a, b));
        }
    }
    s.st.edges += added_edges.len();
    // 同値: 組 (a, b) と (a^1, b^1) がそろえば b = ¬a (0-1 列の値で x_jb = x_ja か 1 − x_ja)
    let mut equiv: Vec<(usize, usize, bool)> = if dep { Vec::new() } else { pout.equiv.clone() };
    for &(a, b) in &added_edges {
        if s.edges.contains(&((a ^ 1).min(b ^ 1), (a ^ 1).max(b ^ 1))) || g.as_ref().is_some_and(|g| g.adjacent(a ^ 1, b ^ 1)) {
            equiv.push(((a / 2) as usize, (b / 2) as usize, (a & 1) == (b & 1)));
        }
    }
    if let Some(x) = solx.as_ref() {
        equiv.retain(|&(a, b, neg)| if neg { (x[a] >= 0.5) != (x[b] >= 0.5) } else { (x[a] >= 0.5) == (x[b] >= 0.5) });
    }
    if !has('g') && !no_return {
        prob.conflict_edges.extend(added_edges.iter().copied());
    }
    // 試作 `ENOMOTO_MIP_SCCEQ` の `l` ([`super::scceq`]、FcsJ): 長さ 2 の節が増えたら、行・組・学んだ節の含意のグラフの強連結成分で同値と固定を足す。
    // 同値は上の組の対の同値と同じ道 (軌道で広げる・前処理に返す・対称性の検出の後に返す)、固定は長さ 1 の衝突と同じ扱い (`F` なら軌道で閉じる)
    if super::scceq::has('l') && !added_edges.is_empty() {
        super::scceq::note_pairs(&added_edges);
        let mut ce = prob.conflict_edges.clone();
        let Some(o) = super::scceq::run(prob, &prob.col_lo, &prob.col_up, &mut ce, false, "PRELCG", verbose) else {
            s.st.infeasible = true;
            ST.with(|c| *c.borrow_mut() = Some(s));
            return Round::Infeasible;
        };
        equiv.extend(o.equiv);
        let mut fix: Vec<(usize, f64)> = o.fix;
        if !fgens.is_empty() && !no_return {
            let mut seen: HashSet<usize> = fix.iter().map(|f| f.0).collect();
            let mut i = 0;
            while i < fix.len() {
                let (j, v) = fix[i];
                i += 1;
                for g in &fgens {
                    if seen.insert(g[j]) {
                        fix.push((g[j], v));
                    }
                }
            }
        }
        for (j, v) in fix {
            let u: Lit = if v == 0.0 { (j, false, 1.0) } else { (j, true, 0.0) };
            if !bin(prob, j) || !s.units.insert((u.0, u.1, u.2.to_bits())) {
                continue;
            }
            s.feas_units.push(u);
            gain += 0.5;
            gain_c += 0.5;
            if !no_return {
                if v == 0.0 {
                    prob.col_up[j] = 0.0;
                } else {
                    prob.col_lo[j] = 1.0;
                }
                s.st.fixed01 += 1;
                changed = true;
            }
        }
    }
    // 試作 `ENOMOTO_MIP_EQLIT` の `p`: 探索役の中でまとめた同値・固定は、溜めが打ち切り値に頼らない (`s.obj_dep` が偽) ときだけ、SCCEQ `l` と
    // 同じ道 (同値は上の `equiv`、固定は長さ 1 の衝突と同じ扱い) で前処理へ返す。頼るなら、暫定解を持つ回 (`dep` が偽) でも返さず、
    // 探索役の中だけで使う (`Below(U)` の印で前処理に渡す道はまだないため。安全側。比べ用の `R` の fuzz では、EQLIT なしでも溜めに
    // 今の問題で正しくない節が入って誤答が出る: analysis/eqlit_20261209 の README)
    if let Some(r) = eq_res {
        if dep || s.obj_dep || no_return {
            super::eqlit::note_returned(0, 0, r.equiv.len() + r.fix.len());
        } else {
            let mut fix: Vec<(usize, f64)> = r.fix;
            let mut nfix = 0usize;
            if !fgens.is_empty() {
                let mut seen: HashSet<usize> = fix.iter().map(|f| f.0).collect();
                let mut i = 0;
                while i < fix.len() {
                    let (j, v) = fix[i];
                    i += 1;
                    for g in &fgens {
                        if seen.insert(g[j]) {
                            fix.push((g[j], v));
                        }
                    }
                }
            }
            for (j, v) in fix {
                let u: Lit = if v == 0.0 { (j, false, 1.0) } else { (j, true, 0.0) };
                if !bin(prob, j) || !s.units.insert((u.0, u.1, u.2.to_bits())) {
                    continue;
                }
                s.feas_units.push(u);
                gain += 0.5;
                gain_c += 0.5;
                if v == 0.0 {
                    prob.col_up[j] = 0.0;
                } else {
                    prob.col_lo[j] = 1.0;
                }
                s.st.fixed01 += 1;
                nfix += 1;
                changed = true;
            }
            super::eqlit::note_returned(r.equiv.len(), nfix, 0);
            equiv.extend(r.equiv);
        }
    }
    // `F`: 同値を、確かめた生成元で軌道ごとに閉じるまで広げる
    if !fgens.is_empty() && !no_return {
        let key = |a: usize, b: usize, neg: bool| (a.min(b), a.max(b), neg);
        let mut seen: HashSet<(usize, usize, bool)> = equiv.iter().map(|&(a, b, n)| key(a, b, n)).collect();
        let e0 = equiv.len();
        let mut i = 0;
        while i < equiv.len() {
            let (a, b, neg) = equiv[i];
            i += 1;
            for g in &fgens {
                let (ta, tb) = (g[a], g[b]);
                if ta != tb && seen.insert(key(ta, tb, neg)) {
                    equiv.push((ta, tb, neg));
                }
            }
        }
        s.st.front_equiv[0] += e0;
        s.st.front_equiv[1] += equiv.len();
    }
    s.feas_equiv.extend(equiv.iter().copied());
    if !has('e') && !no_return {
        let mut seen: HashSet<(usize, usize)> = HashSet::new();
        for (j, k, neg) in equiv {
            let (a, b) = (j.min(k), j.max(k));
            if a == b || !bin(prob, a) || !bin(prob, b) || !seen.insert((a, b)) {
                continue;
            }
            let row = vec![(a, 1.0), (b, if neg { 1.0 } else { -1.0 })];
            let r = if neg { 1.0 } else { 0.0 };
            prob.rows.push(row);
            prob.row_lo.push(r);
            prob.row_up.push(r);
            s.st.equiv += 1;
            changed = true;
        }
    }
    if changed {
        // 行を足したので列の索引を作り直す (衝突の組・含意による境界は from_rows で消えるので戻す)
        let (ce, ib) = (std::mem::take(&mut prob.conflict_edges), std::mem::take(&mut prob.implied_bounds));
        *prob = MipProblem::from_rows(prob.col_lo.clone(), prob.col_up.clone(), prob.cost.clone(), prob.offset, prob.sense_sign, prob.is_int.clone(), std::mem::take(&mut prob.rows), std::mem::take(&mut prob.row_lo), std::mem::take(&mut prob.row_up));
        prob.conflict_edges = ce;
        prob.implied_bounds = ib;
    }
    s.valid.extend(pout.units.iter().map(|&u| vec![u]));
    s.st.probed += pout.probed;
    s.st.known_pairs += known;
    s.gp += gain_p;
    s.gc += gain_c;
    s.tp += tp_used;
    s.tc += tc_used;
    s.st.gain += gain;
    s.last_gain = gain;
    let used = crate::ticks::total() - tr0;
    s.spent += used;
    s.last_used = used;
    if has('G') {
        let med = |mut v: Vec<f64>| -> f64 {
            if v.is_empty() {
                return f64::INFINITY;
            }
            v.sort_by(|a, b| a.total_cmp(b));
            v[v.len() / 2]
        };
        // 兆しだけで続けた回 (V の規則では止まる回) の手間を数える
        if s.g_cont {
            s.g_spent += used;
        }
        s.g_prev = s.g_last;
        s.g_last = Some((med(g_lens), med(g_lbds), g_space / used.max(1.0)));
        if verbose {
            let (l, b, r) = s.g_last.unwrap();
            eprintln!("MIP: PRELCG G: round {}: learned len med {l} lbd med {b} space {:.4e} per tick {:.4e}; continued by the sign {} (sign rounds {:.3e} ticks)", s.st.rounds, g_space, r, s.g_cont, s.g_spent);
        }
    }
    s.v_retry = false;
    // `B`: 打ち切り値に頼る節の成果 (上の `gain` の始めの分) と境界・組・同値を縮約の成果とし、長い衝突だけの回は成果なしとする
    s.last_len = budget;
    // 倍の長さの回が前の回以上の成果を上げた (手間あたりの成果が前の回の半分を割らない) ときだけ、成果のある回として伸ばす
    let hard = gain - gain_long;
    s.last_hard = hard > 0.0 && hard >= s.last_hard_gain;
    s.last_hard_gain = hard;
    // `LCGZERO` の `p`: この回の縮約の成果 (締めた境界・0-1 の固定・同値・新しい組・閉じた) が 0 なら、成果 0 の回として数える。
    // 学んだ節だけの回は成果 0 とする (節は成果に数えるが、節だけでは伸ばさない、HEAD5 の 2026-12-11)
    let solid_cum = s.st.fixed01 + s.st.bounds + s.st.equiv;
    let solid = solid_cum.saturating_sub(s.solid_prev) + added_edges.len() + usize::from(s.st.infeasible || s.closed_opt || s.eng.closed());
    s.solid_prev = solid_cum;
    s.zero_run = if solid > 0 { 0 } else { s.zero_run + 1 };
    if !s.last_hard {
        s.nogain_spent += used;
    }
    s.st.ticks += used;
    s.last_end = clk();
    s.st.per_round.push([budget, used, gain, (s.st.leaf_lp[0] - lp0.0) as f64, s.st.leaf_lp_secs - lp0.1]);
    // 試作 `ENOMOTO_MIP_ROOTLCGCORE` の `e`: この回の LCG の成果 ÷ 手間と、LCG 以外の前処理の成果 ÷ 手間 (前の回までの LCG の回の間) を控える
    if super::lcgthread::rootlcgcore('e') {
        LEND.with(|l| l.set(Some((gain / used.max(1.0), s.pre_gain / s.pre_ticks.max(1.0)))));
    }
    // 試作 `ENOMOTO_MIP_PRBORD` の `l` ([`super::prbord`]、HNG2): 回の終わりの探索役の活動度 (VSIDS) を、プロービングの並べ方に渡す
    if super::prbord::has('l') {
        let act: Vec<(usize, f64)> = s.eng.activity().iter().copied().enumerate().filter(|&(j, a)| j < prob.n && a > 0.0).collect();
        super::prbord::note_lcg_activity(prob.n, &act);
    }
    s.lo.clone_from(&prob.col_lo);
    s.edges_len = prob.conflict_edges.len();
    s.up.clone_from(&prob.col_up);
    if verbose {
        eprintln!(
            "MIP: PRELCG round {}: budget {:.3e} ticks (probing share {:.3}), used {:.3e} (probing {:.3e}, conflict learning {:.3e}); probing moves {} columns ({} units, {} pairs, {} equivalences), conflict learning {} conflicts in {iters} calls (learned {} units, {} pairs, {} longer); applied: bounds {} (0-1 fixed {}), new pairs {} (known to the row graph {known}), equivalence rows {}; gain {:.4} (probing {gain_p:.4}, conflict learning {gain_c:.4}){}; stage {}",
            s.st.rounds,
            budget,
            share_p,
            used,
            tp_used,
            tc_used,
            pout.probed,
            pout.units.len(),
            pout.edges.len(),
            pout.equiv.len(),
            conflicts,
            learned.iter().filter(|c| c.len() == 1).count(),
            learned.iter().filter(|c| c.len() == 2).count(),
            learned.iter().filter(|c| c.len() > 2).count(),
            s.st.fixed01 + s.st.bounds,
            s.st.fixed01,
            added_edges.len(),
            s.st.equiv,
            gain,
            match (&s.sol, s.obj_dep) {
                (Some(x), true) => format!(", solution {:.10e} (searching below it)", prob.objective(x)),
                (Some(x), false) => format!(", solution {:.10e}", prob.objective(x)),
                _ => String::new(),
            },
            if s.st.lp_phase > 0 { 2 } else { 1 }
        );
    }
    // `L`: LCG の解を Local-MIP へ、打ち切り値に頼る締めを FJ の範囲へ
    super::prechain::lcg_give(prob, s.sol.as_deref(), &obj_units, obj_used);
    // 試作 `ENOMOTO_MIP_HEURCL` の `f`: この回に学んだ長さ 2 以上の節を FJ・Local-MIP の連鎖へ (打ち切り値に頼らない節は Global)
    if super::solver::heurcl('f') {
        // 溜めに打ち切り値に頼る節がある間 (`obj_dep`) に学んだ節は、どの打ち切り値に頼るか分からないので渡さない (安全側)
        let mut cl: Vec<(Vec<Lit>, f64)> = if s.obj_dep { Vec::new() } else { learned.iter().filter(|c| c.len() > 1).map(|c| (c.clone(), f64::INFINITY)).collect() };
        cl.extend(obj_cl);
        super::prechain::lcg_give_clauses(prob, cl);
    }
    ST.with(|c| *c.borrow_mut() = Some(s));
    if changed {
        Round::Changed
    } else {
        Round::Same
    }
}

/// 前処理の後の問題 `p` (列の番号は同じ) で始める求解へ探索役を渡す (`k` なら渡さない)。前の回に自由で `p` で固定になった列
/// (代入で消えた列の置き場を含む) に触れる節は捨て、写しの始めを `dom` (根の定義域、伝播済み) に置き直す。残した節も返す
/// (木の衝突の溜めに入れる)
pub(crate) fn take_for_solver(p: &MipProblem, dom: &Domain, verbose: bool) -> Option<(Option<Engine>, Vec<Vec<Lit>>)> {
    if !on() {
        return None;
    }
    // 試作 `ENOMOTO_MIP_PARLCG`: まだ受け取っていない並列の LCG があれば、ここで受け取る (境界はもう変えられないので、写しの問題で受け取って節だけ使う。
    // 閉じた・実行不能の結論は使わない)
    if PAR.with(|c| c.borrow().is_some()) {
        let mut q = p.clone();
        let _ = par_join_inner(&mut q, verbose, false);
    }
    let s = ST.with(|c| c.borrow_mut().take())?;
    if s.n != p.n || s.st.infeasible || has('k') {
        return None;
    }
    // 打ち切り値に頼る節は、その解が暫定解として求解に渡ったときだけ正しい (渡らなければ持ち越さない)
    if s.obj_dep && !SOL_OK.with(|f| f.get()) {
        if verbose {
            eprintln!("MIP: PRELCG: not carried to the solver (conflicts rely on the cutoff of a solution that is not the start solution)");
        }
        return None;
    }
    TAKEN_OBJ_DEP.with(|f| f.set(s.obj_dep));
    let mut s = s;
    let newfix = |j: usize| (s.lo.get(j).is_some_and(|&l| l < s.up[j]) && p.col_lo[j] >= p.col_up[j]) || s.gone.get(j).copied().unwrap_or(false);
    let keep = |c: &[Lit]| c.iter().all(|&(j, _, _)| j < p.n && !newfix(j));
    let mut seen: HashSet<u64> = HashSet::new();
    let mut cl: Vec<Vec<Lit>> = s.valid.iter().filter(|c| keep(c) && seen.insert(key(c))).cloned().collect();
    let any_new = (0..p.n).any(newfix);
    // `S`: 探索役の中でよく使われた節・LBD の小さい節から並べる (木に選んで渡す順。溜めにない節は 1 / 長さ)
    if has('S') {
        let rank: std::collections::HashMap<u64, f64> = s.eng.clause_ranks().iter().map(|(c, r)| (key(c), *r)).collect();
        let r = |c: &Vec<Lit>| rank.get(&key(c)).copied().unwrap_or(1.0 / c.len().max(1) as f64);
        cl.sort_by(|a, b| r(b).total_cmp(&r(a)));
    }
    let k = cl.len();
    // 診断 (`ENOMOTO_MIP_DEBUG_SOL`): 持ち越す節が既知の解を切っていないか
    if let Some(x) = &dom.dbg_sol {
        for c in &cl {
            if c.iter().all(|&(j, up, v)| if up { x[j] <= v + 1e-6 } else { x[j] >= v - 1e-6 }) {
                eprintln!("MIP_DEBUG_SOL: PRELCG carried clause cuts off the debug solution: {:?} (obj_dep {})", c, s.obj_dep);
            }
        }
    }
    // 確かめられない葉を外した探索役 (溜めにノードの中だけの節がある) は持ち越さない (節だけ渡す。各回の終わりで作り直すので、ふつうは起きない)
    // 閉じた探索役も持ち越さない (前処理の中で閉じたら、実行不能か解に固定して終えている)
    LAST_GAIN.with(|g| g.set(s.last_gain));
    let tainted = s.eng.is_tainted() || s.eng.closed();
    let eng = (!tainted).then(|| {
        s.eng.reset_domain(p, dom);
        // 新しく固定になった列があれば、溜めの外の学んだもの (線形の行など) も捨てる ([`Engine::retain_clauses`])
        if any_new {
            s.eng.retain_clauses(p, |_| false);
        }
        s.eng.reset_pool(p, &cl);
        s.eng
    });
    if verbose {
        let st = &s.st;
        eprintln!(
            "MIP: PRELCG: carried to the solver: {k} learned conflicts, the search engine {}; presolve rounds {}, ticks {:.3e}, probed {}, 0-1 fixed {}, other bounds {}, equivalences {}, pairs {}, conflicts {}, gain {:.4}; leaves {} (pending {}), LP phase {}, reduced cost fixings {}; F: front generators {} (holding in the last round {}), probes skipped by the orbit representatives {}, fixings {} -> {} and equivalences {} -> {} by the orbits",
            if tainted { "not carried (it excluded unverified leaves)" } else { "carried" },
            st.rounds, st.ticks, st.probed, st.fixed01, st.bounds, st.equiv, st.edges, st.conflicts, st.gain, st.leaves[0], st.leaves[1], st.lp_phase, st.rc_fixed, st.front_gens, st.front_gens_used, st.rep_skipped, st.front_units[0], st.front_units[1], st.front_equiv[0], st.front_equiv[1]
        );
    }
    Some((eng, cl))
}

thread_local! {
    /// 試作 `ENOMOTO_MIP_HEURCL`: [`take_for_solver`] で渡した節が打ち切り値に頼る状態で学ばれたか (頼るなら Below、頼らなければ Global)
    static TAKEN_OBJ_DEP: Cell<bool> = const { Cell::new(true) };
}

/// [`take_for_solver`] で渡した節が打ち切り値に頼るか (分からなければ真 = 安全側)
pub(crate) fn taken_obj_dep() -> bool {
    TAKEN_OBJ_DEP.with(|f| f.get())
}

/// 前処理で見つけた解 (前処理の途中の問題の列で。前処理の後の問題で実行可能なときだけ開始解にする)
pub(crate) fn take_solution() -> Option<Vec<f64>> {
    if has('r') || !(has('R') || has('F')) {
        return None;
    }
    ST.with(|c| c.borrow_mut().as_mut().and_then(|s| s.sol.take()))
}

/// 前処理で見つけた解が前処理の後の問題で開始解になったか (打ち切り値に頼る節を持ち越してよいか)
pub(crate) fn set_solution_accepted(ok: bool) {
    SOL_OK.with(|f| f.set(ok));
}

/// 診断: 前処理の段の成果
pub(crate) fn stats() -> Option<Stats> {
    ST.with(|c| c.borrow().as_ref().map(|s| s.st.clone()))
}

/// 試作 `ENOMOTO_MIP_PRELCG` (補足 3 の (2)・(3)): LP による固定 ([`super::lp_probe`]) の最初の LP の後に呼ぶ。
/// - LP の解 `x` の整数列の値を探索役の phase にする (`x` は丸めずに渡し、探索役が決定で丸める)。
/// - 前処理の LCG が解を見つけていれば、その目的値 U (定数項を除く) を打ち切り値にして被約費用で境界を締める
///   (LP の値 z と被約費用 d_j: 下限にある整数列は x_j <= lo + floor((U − z) / d_j)、上限にある列は逆向き)。
///   U は実行可能な解の値なので、U 以下の解 (最適解を含む) は残る。締めた境界は `prob` に書き、数を返す
pub(crate) fn after_first_lp(prob: &mut MipProblem, x: &[f64], rc: &[f64], z: f64, basis: Option<super::lp::Basis>, verbose: bool) -> usize {
    if !MAIN.with(|m| m.get()) || has('l') || x.len() != prob.n || rc.len() != prob.n {
        return 0;
    }
    ST.with(|c| {
        let mut g = c.borrow_mut();
        let Some(s) = g.as_mut() else { return 0 };
        if s.n != prob.n {
            return 0;
        }
        // `q`: 次の回 (LP による固定の後の回) の葉の LP の始めの基底
        if has('q') {
            s.first_basis = basis.map(|b| (prob.n, prob.m, b));
        }
        s.eng.set_phase(prob, x);
        s.st.lp_phase += 1;
        // `V`: 前の回と同じ長さで 1 回試し直す
        s.v_retry = has('V');
        // `E`: LP の有無・phase で条件が変わるので、手ごとの効率を引きずらず試し直す
        if has('E') {
            for a in s.e_arms.iter_mut() {
                a.1 = 0.0;
                a.2 = 0.0;
            }
        }
        if has('B') && s.other0.is_none() {
            // 元点は前の LCG の回の終わり (lpprobe の最初の LP の手間も 2 回目の最初の回の長さに入る。B のない形の 1 回の長さと同じ)
            s.other0 = Some((s.last_end - T0.with(|t| t.get())) - s.spent);
            s.last_len = 0.0;
            s.last_hard = false;
            s.last_hard_gain = 0.0;
            s.nogain_spent = 0.0;
        }
        // 解が狭い許容誤差でも実行可能なときだけ使う (許容誤差 1e-6 の内でだけ実行可能な点を打ち切り値にすると、その後の前処理が
        // より狭い許容誤差でその点を実行不能とみて、最適解を失いうる。Gzru の fuzz_tiny の種 1223 と同じ形)
        let Some(sol) = s.sol.as_ref().filter(|v| v.len() == prob.n && (has('R') || has('F')) && !has('r') && prob.is_feasible(v, 1e-9)) else { return 0 };
        let u = prob.objective(sol) - prob.offset;
        // 木の刈り込みの上限と同じ形の許容 (U をわずかに越える値までは残す)
        let tol = 1e-6 * u.abs().max(1.0);
        let gap = u + tol - z;
        if !(gap >= 0.0) {
            return 0;
        }
        let mut k = 0usize;
        for j in 0..prob.n {
            let (lo, up) = (prob.col_lo[j], prob.col_up[j]);
            if !prob.is_int[j] || !(lo < up) {
                continue;
            }
            let d = rc[j];
            // 双対の許容誤差の内の被約費用 (数値の揺れ) では締めない。LP による固定の打ち切り値の被約費用の固定 (mod.rs、PRECHAIN の `L`) と同じ
            // 1e-7。0 に近い被約費用で gap / d が巨大な有限の上限 (nu25-pr12: d = 2.8e-14 で 9.2e17) になり、その後の前処理が数値で崩れて
            // 誤った最適値を返していた (Gzru の広い計測の A 1T 種 2: 55805、正しくは 53905。analysis/prelcg_20261206 の 13 節)
            if d.abs() <= 1e-7 {
                continue;
            }
            if d > 0.0 && lo.is_finite() && (x[j] - lo).abs() <= 1e-9 * (1.0 + lo.abs()) {
                let nu = lo + (gap / d + 1e-9).floor();
                if nu < up {
                    prob.col_up[j] = nu;
                    k += 1;
                }
            } else if d < 0.0 && up.is_finite() && (up - x[j]).abs() <= 1e-9 * (1.0 + up.abs()) {
                let nl = up - (gap / -d + 1e-9).floor();
                if nl > lo {
                    prob.col_lo[j] = nl;
                    k += 1;
                }
            }
        }
        s.st.rc_fixed += k;
        s.pending_rc += k;
        if verbose {
            eprintln!("MIP: PRELCG: after the first LP of the LP probing: LP solution set as the phase; reduced cost fixing with the presolve LCG solution {:.10e}: {k} bounds tightened", u + prob.offset);
        }
        k
    })
}

/// 試作 `ENOMOTO_MIP_PRELCG` の段 1b (2026-12-06、利用者の承認、analysis/prelcg_20261206 の 7 節): 対称性の検出の後・対称性を崩す行
/// (オービトープ・辞書順の行など) を足す前に呼ぶ ([`super::add_symmetry_rows`] の中)。
/// 1. 前処理の LCG の続きを 1 回回す (手間の規則は前処理の回と同じ。この時点の問題には対称性を崩す行がまだないので、LCG はそれを使わない)。
/// 2. 前処理の段の全部の回で示した主の側の固定 (長さ 1 の衝突) と同値を、検出した生成元 `gens` (列の置換) で軌道ごとに閉じるまで広げ、
///    固定は `prob` の境界に書く。同値は行にして、対称性の処理の後に足す ([`take_pending_rows`])。
///    固定・同値は前処理の途中の問題で示した実行可能性だけの推論で、その後の問題 (`prob`) でも成り立ち、生成元は `prob` の対称性なので、
///    写した先でも成り立つ。打ち切り値に頼る節は広げない。
/// 主の求解の最初の求解だけ (`main`)。`R` (前処理に返す前の形) では何もしない
pub(crate) fn after_detect(mut prob: MipProblem, gens: &[Vec<usize>], main: bool, verbose: bool) -> MipProblem {
    if !on() || !main || has('R') || has('o') {
        return prob;
    }
    // 回す: 印を一時的に立てる
    let prev = MAIN.with(|m| m.replace(true));
    let r = round(&mut prob, verbose);
    MAIN.with(|m| m.set(prev));
    if matches!(r, Round::Infeasible) {
        // 実行不能を示した: 列の境界を矛盾させる (前処理の後の求解が実行不能で終える)
        if prob.n > 0 {
            prob.col_lo[0] = 1.0;
            prob.col_up[0] = 0.0;
        }
        return prob;
    }
    ST.with(|c| {
        let mut g = c.borrow_mut();
        let Some(s) = g.as_mut() else { return };
        if s.n != prob.n {
            return;
        }
        let n = prob.n;
        // 前の回の後に固定になった列 (前処理の終わりの段の代入・置き場を含む。上の回が始めで除けずに戻ったとき) を、基準の境界を
        // そろえる前に残す (軌道の固定より前。軌道の固定は解を絞るだけなので、それに触れる節は捨てない)
        if s.lo.len() == n {
            s.gone.resize(n, false);
            for j in 0..n {
                if s.lo[j] < s.up[j] && prob.col_lo[j] >= prob.col_up[j] {
                    s.gone[j] = true;
                }
            }
        }
        let gens: Vec<&Vec<usize>> = gens.iter().filter(|g| g.len() == n).collect();
        let free = |j: usize| j < n && prob.col_lo[j] < prob.col_up[j];
        // 固定: 軌道で閉じる
        let mut seen: HashSet<(usize, bool, u64)> = HashSet::new();
        let mut q: Vec<Lit> = Vec::new();
        for &(j, up, v) in &s.feas_units {
            if free(j) && seen.insert((j, up, v.to_bits())) {
                q.push((j, up, v));
            }
        }
        let n0 = q.len();
        let mut i = 0;
        while i < q.len() {
            let (j, up, v) = q[i];
            i += 1;
            for g in &gens {
                let t = g[j];
                if t != j && free(t) && prob.is_int[t] && seen.insert((t, up, v.to_bits())) {
                    q.push((t, up, v));
                }
            }
        }
        let mut fixed = 0usize;
        for &(j, up, v) in &q {
            // 衝突 {x <= v} なら x >= v + 1、{x >= v} なら x <= v − 1
            if up {
                if v + 1.0 > prob.col_lo[j] {
                    prob.col_lo[j] = v + 1.0;
                    fixed += 1;
                }
            } else if v - 1.0 < prob.col_up[j] {
                prob.col_up[j] = v - 1.0;
                fixed += 1;
            }
        }
        // 同値: 軌道で閉じる (組は (小さい番号, 大きい番号, 否定か))
        let key = |a: usize, b: usize, neg: bool| (a.min(b), a.max(b), neg);
        let bin = |j: usize| j < n && prob.is_int[j] && prob.col_lo[j] == 0.0 && prob.col_up[j] == 1.0;
        let mut eseen: HashSet<(usize, usize, bool)> = HashSet::new();
        let mut eq: Vec<(usize, usize, bool)> = Vec::new();
        for &(a, b, neg) in &s.feas_equiv {
            if a != b && bin(a) && bin(b) && eseen.insert(key(a, b, neg)) {
                eq.push(key(a, b, neg));
            }
        }
        let e0 = eq.len();
        let mut i = 0;
        while i < eq.len() {
            let (a, b, neg) = eq[i];
            i += 1;
            for g in &gens {
                let (ta, tb) = (g[a], g[b]);
                if (ta != a || tb != b) && ta != tb && bin(ta) && bin(tb) && eseen.insert(key(ta, tb, neg)) {
                    eq.push(key(ta, tb, neg));
                }
            }
        }
        s.pending_rows = eq.clone();
        // `ENOMOTO_MIP_ORBEDGE` ([`orbedge`]、既定は入): 前処理の回で学んだ衝突の組 (`s.edges`。打ち切り値に頼らず、暫定解を破らないもの) のうち
        // 今の問題の衝突の組にないものを、検出した生成元で軌道に閉じるまで広げて `conflict_edges` に足す。行は変えないので対称性の検出に
        // 触れない (固定・同値と同じく、前処理の途中の問題で示した実行可能性だけの推論で、生成元は `prob` の対称性)
        let (mut ed0, mut ed1) = (0usize, 0usize);
        if orbedge() && !has('g') {
            let lit_ok = |l: u32| bin((l / 2) as usize);
            let mut have: HashSet<(u32, u32)> = prob.conflict_edges.iter().map(|&(a, b)| (a.min(b), a.max(b))).collect();
            let mut eq2: Vec<(u32, u32)> = Vec::new();
            for &(a, b) in &s.edges {
                if a / 2 != b / 2 && lit_ok(a) && lit_ok(b) && have.insert((a.min(b), a.max(b))) {
                    eq2.push((a.min(b), a.max(b)));
                }
            }
            ed0 = eq2.len();
            let img = |g: &Vec<usize>, l: u32| (g[(l / 2) as usize] as u32) * 2 + (l & 1);
            let mut i = 0;
            while i < eq2.len() {
                let (a, b) = eq2[i];
                i += 1;
                for g in &gens {
                    let (ta, tb) = (img(g, a), img(g, b));
                    if ta / 2 != tb / 2 && lit_ok(ta) && lit_ok(tb) && have.insert((ta.min(tb), ta.max(tb))) {
                        eq2.push((ta.min(tb), ta.max(tb)));
                    }
                }
            }
            ed1 = eq2.len();
            prob.conflict_edges.extend(eq2);
        }
        s.st.orbit_units = [n0, q.len(), fixed];
        s.st.orbit_equiv = [e0, eq.len()];
        s.st.gens = gens.len();
        if verbose {
            eprintln!(
                "MIP: PRELCG after the symmetry detection ({} generators): fixings {n0} -> {} by the orbits ({fixed} bounds changed), equivalences {e0} -> {} by the orbits (rows added after the symmetry handling), pairs {ed0} -> {ed1} by the orbits (ORBEDGE)",
                gens.len(),
                q.len(),
                eq.len()
            );
        }
        // 写し直しの基準の境界を今の問題にそろえる (持ち越しで今回の固定に触れる節を捨てないように)
        s.lo.clone_from(&prob.col_lo);
        s.edges_len = prob.conflict_edges.len();
        s.up.clone_from(&prob.col_up);
        // この回で見つけた解は、前処理の後の開始解を決める所より後に出るので、ここで開始解にする (ほかに開始解がなく、今の問題で実行可能なときだけ)
        if let Some(x) = s.sol.as_ref().filter(|x| x.len() == n) {
            let mut x = x.clone();
            for j in 0..n {
                if prob.col_lo[j] >= prob.col_up[j] {
                    x[j] = prob.col_lo[j];
                }
            }
            if super::solver::START_SOL.with(|t| t.borrow().is_none()) && prob.is_feasible(&x, 1e-6) {
                super::solver::START_SOL.with(|t| *t.borrow_mut() = Some(x));
                SOL_OK.with(|f| f.set(true));
                if verbose {
                    eprintln!("MIP: PRELCG: the solution found in the presolve LCG is the start solution (after the symmetry detection)");
                }
            }
        }
    });
    // 境界の矛盾 (固定が反対の値で重なった): 実行不能
    prob
}

/// [`after_detect`] が軌道で広げた同値を行にして足す (対称性の処理の後。行は対称性で閉じている)
pub(crate) fn take_pending_rows(mut prob: MipProblem) -> MipProblem {
    let rows = ST.with(|c| c.borrow_mut().as_mut().map(|s| std::mem::take(&mut s.pending_rows)).unwrap_or_default());
    if rows.is_empty() {
        return prob;
    }
    for (a, b, neg) in rows {
        if a < prob.n && b < prob.n {
            prob.rows.push(vec![(a, 1.0), (b, if neg { 1.0 } else { -1.0 })]);
            let r = if neg { 1.0 } else { 0.0 };
            prob.row_lo.push(r);
            prob.row_up.push(r);
        }
    }
    let (ce, ib, pre) = (std::mem::take(&mut prob.conflict_edges), std::mem::take(&mut prob.implied_bounds), prob.pre.take());
    let mut q = MipProblem::from_rows(prob.col_lo, prob.col_up, prob.cost, prob.offset, prob.sense_sign, prob.is_int, prob.rows, prob.row_lo, prob.row_up);
    q.conflict_edges = ce;
    q.implied_bounds = ib;
    q.pre = pre;
    q
}

/// 求解へ渡したときの、前処理の LCG の最後の回の成果 (渡していなければ 0)
pub(crate) fn last_gain() -> f64 {
    LAST_GAIN.with(|g| g.get())
}

/// 段 1b (補足 2): 1 スレッドの根の LP の合間を、前処理の LCG の続きとして回すか。`o` (段 1 の形) と `k` (持ち越さない) では回さない
pub(crate) fn root_lp_on() -> bool {
    on() && !has('o') && !has('k') && LAST_GAIN.with(|g| g.get()) > 0.0
}

/// `F`: 前処理の一番前で検出した生成元と、最初の細分化の後の列の色を置く (主の求解の最初の前処理の入口で、[`super::solve_problem_inner`] から)
pub(crate) fn set_front_gens(gens: Vec<Vec<usize>>, cols: Vec<u32>, verbose: bool) {
    if verbose {
        eprintln!("MIP: PRELCG F: symmetry detected at the front of the presolve: {} generators, {} column colors", gens.len(), cols.iter().map(|&c| c as usize + 1).max().unwrap_or(0));
    }
    FRONT_GENS.with(|g| *g.borrow_mut() = gens);
    FRONT_COLS.with(|c| *c.borrow_mut() = cols);
}

/// `F`: 前処理の終わりの検出 ([`super::add_symmetry_rows`]) に引き継ぐ前の生成元と列の色 ([`super::sympre::detect_seeded`] に渡す)。
/// 生成元はいつも渡す (今の問題で確かめ直されて、通ったものだけ群に入る)。列の色は `C` のときだけ渡す: 前処理で初めて同じ形になった
/// 列が前の色で別のままになると群が小さくなる (結果は正しい) ため。`F` でなければ `None`
pub(crate) fn front_seed() -> Option<(Vec<Vec<usize>>, Vec<u32>)> {
    if !(on() && has('F') && has('D')) {
        return None;
    }
    let gens = FRONT_GENS.with(|g| g.borrow().clone());
    let cols = if has('C') { FRONT_COLS.with(|c| c.borrow().clone()) } else { Vec::new() };
    Some((gens, cols))
}

/// `F`: 前処理の一番前で検出した生成元の数 (記録用)
pub(crate) fn front_gens_len() -> usize {
    FRONT_GENS.with(|g| g.borrow().len())
}

/// 回の壁時計の秒を [`SUM`] に足す (回のどの抜け方でも、落ちるときに足す)
struct WallNote(std::time::Instant);

impl Drop for WallNote {
    fn drop(&mut self) {
        let e = self.0.elapsed().as_secs_f64();
        SUM.with(|m| m.borrow_mut().0 += e);
    }
}

/// `F`: 一番前の検出の秒を記録に足す
pub(crate) fn note_front_secs(secs: f64) {
    SUM.with(|m| m.borrow_mut().3 += secs);
}

/// 主の求解の終わりに 1 行の集計を出す (`ENOMOTO_MIP_LOG` のとき。計測の台本が拾う):
/// `MIP: PRELCG summary: secs <回の壁時計の秒> rounds <回の数> closed <閉じた段か -> front_secs <F の一番前の検出の秒>`。
/// 根の LP の合間の続きで閉じたときは、別の行 (`the presolve LCG continued in the root LP ... closed the gap`) に出る
pub(crate) struct Summary(pub bool);

impl Drop for Summary {
    fn drop(&mut self) {
        if !self.0 || !on() {
            return;
        }
        SUM.with(|m| {
            let m = m.borrow();
            eprintln!("MIP: PRELCG summary: secs {:.3} rounds {} closed {} front_secs {:.3}", m.0, m.1, if m.2.is_empty() { "-" } else { &m.2 }, m.3);
        });
        // `M`: 途中の段の LP の数え
        if has('M') {
            let v: Vec<u64> = MSTAT.iter().map(|a| a.swap(0, std::sync::atomic::Ordering::Relaxed)).collect();
            eprintln!("MIP: PRELCG M: node LPs {} (proof rows {}, beyond the cutoff without a proof {}, below the cutoff {}, no answer {}), LP ticks {:.3e}", v[0], v[1], v[2], v[3], v[4], v[5] as f64);
        }
        // `Q`: LCG の探索役の定義域で、片側の含意が締めた回数と、衝突の解析での説明の回数 (全スレッドの合計)
        if engine_knowledge() {
            use std::sync::atomic::Ordering::Relaxed;
            let b = &super::domain::BIMPL_COUNT;
            eprintln!(
                "MIP: PRELCG Q: implied-bound propagations {} (direction) + {} (contrapositive), explained in conflicts {} (unexplained {}), implication-table explanations {}",
                b[0].load(Relaxed),
                b[1].load(Relaxed),
                b[2].load(Relaxed),
                b[3].load(Relaxed),
                super::domain::LCG1_EXPL[1].load(Relaxed)
            );
        }
    }
}

thread_local! {
    /// [`probe_compare`] の LCG の手の使い回し (普通のプロービングの `PREMARG` の `r` と同じ規則): 前の回が成果 0 なら、その回に渡した
    /// 列の状態 (n, 整数の印, 下限, 上限) と結果。成果があれば消す。求解の始めに消す ([`reset_probe_last`])
    static PRB_LAST: std::cell::RefCell<Option<PrbLast>> = const { std::cell::RefCell::new(None) };
    /// 試作 `ENOMOTO_MIP_PRBENUM` の `k`: この求解で最後の PRELCG `P` の巡の列の調べの得 ÷ 手間 (ticks)。次の巡の列挙の途中の止めの物差し
    static PRB_SWEEP_EFF: std::cell::Cell<Option<f64>> = const { std::cell::Cell::new(None) };
}

thread_local! {
    /// 普通のプロービングがこの回、前の回の結果を使い回した ([`note_normal_reused`]。[`probe_compare`] が読んで下ろす)
    static NORMAL_REUSED: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// [`PRB_LAST`] の中身
type PrbLast = (usize, Vec<bool>, Vec<f64>, Vec<f64>, ProbeOut);

/// 別の問題 (サブ MIP) を解く間、[`PRB_LAST`] を外しておき、終わりに戻す。控えは行の違いを見ないので、列と境界が同じで行だけ違う問題に渡すと、
/// 前の問題の衝突の組を当ててしまう
pub(crate) struct PrbLastScope(Option<PrbLast>);

impl PrbLastScope {
    pub(crate) fn enter() -> Self {
        PrbLastScope(PRB_LAST.with(|c| c.borrow_mut().take()))
    }
}

impl Drop for PrbLastScope {
    fn drop(&mut self) {
        PRB_LAST.with(|c| *c.borrow_mut() = self.0.take());
    }
}

/// [`PRB_LAST`] を消す (主の求解の始め。普通のプロービングの `PROBREP_LAST` と同じ所)
pub(crate) fn reset_probe_last() {
    PRB_LAST.with(|c| *c.borrow_mut() = None);
    PRB_SWEEP_EFF.with(|c| c.set(None));
}

/// 普通のプロービングが使い回した (`PROBREP`・`PREMARG` の `r`)
pub(crate) fn note_normal_reused() {
    NORMAL_REUSED.with(|f| f.set(true));
}

/// プロービングの融合の段 3 (`P`): 主の求解のプロービング ([`super::probe`]) を LCG のプロービングの手 ([`lcg_probe`]) に置き換える。
/// 結果は普通のプロービングと同じ所に書く: 境界 (固定・締めが 1 本でもあれば)・衝突の組 (`conflict_edges`)・片側の含意 (`implied_bounds`。
/// (j, v, k, 上限か) ごとに強い方)・同値 (返す)。返り値は (普通のプロービングと同じ意味の結果, 同値, 固定の数, 締めの数):
/// 実行不能なら `Some(false)`、境界を締めたら `Some(true)`、締めなければ `None`
pub(crate) fn probe_replace(prob: &mut MipProblem, verbose: bool) -> (Option<bool>, Vec<(usize, usize, bool)>, usize, usize) {
    let n = prob.n;
    // 試作 `ENOMOTO_MIP_PARHOLD` の `p`: 並列の探り (`PRBPAR`) の P の間は解探しのスレッドを休ませる (P の始めから終わりまで)
    let hold = super::fj::ParHold::enter(if prbpar() && super::fj::parhold('p') { super::solver::mip_threads().saturating_sub(1) } else { 0 });
    let r = lcg_probe(prob, None, true, verbose, "PRELCG P");
    drop(hold);
    if r.out.infeasible || !r.root_ok {
        if verbose {
            eprintln!("MIP: PRELCG P: probing proved infeasibility ({:.2}s)", r.secs);
        }
        return (Some(false), Vec::new(), 0, 0);
    }
    let out = &r.out;
    let tol = |x: f64| 1e-9 * (1.0 + x.abs());
    let mut lo = prob.col_lo.clone();
    let mut up = prob.col_up.clone();
    let (mut fixed, mut tightened, mut half) = (0usize, 0usize, 0usize);
    for j in 0..n {
        let was_fixed = lo[j] >= up[j];
        let mut ch = false;
        if r.slo[j] > lo[j] + tol(lo[j]) {
            lo[j] = r.slo[j];
            ch = true;
        }
        if r.sup[j] < up[j] - tol(up[j]) {
            up[j] = r.sup[j];
            ch = true;
        }
        // 片側が無限の列の締め (幅は無限のまま) は成果に数えない (境界は入れる)。数えると、実行不能で下限が少しずつ上がり続ける問題
        // (fuzz_slack の種 5363・5450、`ENOMOTO_MIP_ROOTLPP` の `x` で LP による固定が無いとき) で、締め付けによる前処理のかけ直し
        // (`PRR_TIGHT` の `o`、回数の上限なし) が終わらずスタックがあふれた。幅の減りで成果を見る (無限の幅は減らない)
        if ch && (lo[j] >= up[j] || (lo[j].is_finite() && up[j].is_finite())) {
            if !was_fixed && lo[j] >= up[j] {
                fixed += 1;
            } else {
                tightened += 1;
            }
        } else if ch {
            half += 1;
        }
    }
    let free = |j: usize| j < n && lo[j] < up[j];
    let norm = |a: u32, b: u32| (a.min(b), a.max(b));
    // 衝突の組: 今までの組に LCG の組を足し、固定の列に触れる組を除く (普通と同じ)
    let mut edges: Vec<(u32, u32)> = prob.conflict_edges.iter().chain(out.edges.iter()).map(|&(a, b)| norm(a, b)).filter(|&(a, b)| a / 2 != b / 2 && free((a / 2) as usize) && free((b / 2) as usize)).collect();
    edges.sort_unstable();
    edges.dedup();
    // 同値: 両側で逆の値に固定 (`out.equiv`) と、組 (a, b)・(¬a, ¬b) がそろうもの (b = ¬a)
    let mut eq: Vec<(usize, usize, bool)> = out.equiv.iter().map(|&(a, b, s)| (a.min(b), a.max(b), s)).filter(|&(a, b, _)| a != b && free(a) && free(b)).collect();
    {
        let set: HashSet<(u32, u32)> = edges.iter().copied().collect();
        for &(a, b) in &edges {
            if set.contains(&norm(a ^ 1, b ^ 1)) {
                let (ja, jb) = ((a / 2) as usize, (b / 2) as usize);
                eq.push((ja.min(jb), ja.max(jb), (a & 1) == (b & 1)));
            }
        }
    }
    eq.sort_unstable();
    eq.dedup();
    // 片側の含意: 今までの含意と LCG の含意を合わせ、(j, v, k, 上限か) ごとに強い方。前提の列・相手の列が固定のもの、相手の今の境界より弱いものは除く
    let mut best: std::collections::HashMap<(u32, bool, u32, bool), f64> = std::collections::HashMap::new();
    for &(j, v, k, upper, val) in prob.implied_bounds.iter().chain(out.implied.iter()) {
        let (ju, ku) = (j as usize, k as usize);
        if !free(ju) || !free(ku) || (upper && val >= up[ku] - tol(up[ku])) || (!upper && val <= lo[ku] + tol(lo[ku])) {
            continue;
        }
        let e = best.entry((j, v, k, upper)).or_insert(val);
        *e = if upper { e.min(val) } else { e.max(val) };
    }
    let mut implied: Vec<(u32, bool, u32, bool, f64)> = best.into_iter().map(|((j, v, k, u), val)| (j, v, k, u, val)).collect();
    implied.sort_by(|a, b| (a.0, a.1, a.2, a.3).cmp(&(b.0, b.1, b.2, b.3)));
    if verbose {
        eprintln!(
            "MIP: PRELCG P: probing by the LCG engine: {} of {} binaries probed ({} passes{}), {fixed} fixed, {tightened} bounds tightened, {} pairs, {} equivalences, {} implied bounds ({:.2}s, ticks {:.3e})",
            out.probed,
            r.probed_cols,
            r.passes,
            if r.cut { ", stopped" } else { "" },
            edges.len(),
            eq.len(),
            implied.len(),
            r.secs,
            r.ticks
        );
    }
    prob.conflict_edges = edges;
    prob.implied_bounds = implied;
    if fixed == 0 && tightened == 0 {
        if half > 0 {
            prob.col_lo = lo;
            prob.col_up = up;
        }
        par_start(prob, verbose, false);
        return (None, eq, 0, 0);
    }
    prob.col_lo = lo;
    prob.col_up = up;
    par_start(prob, verbose, false);
    (Some(true), eq, fixed, tightened)
}

/// `ENOMOTO_MIP_PRBPAR` (2026-12-13 から既定は入、`=0`・`off` で前の形。analysis/parlcg_20261213・combo_20261213、HEAD5 の割り当て・利用者の承認。
/// 根拠は [`super::fj::parhold`] と同じ cmb の比べ):並列 (`ENOMOTO_MIP_THREADS` > 1) の
/// PRELCG `P` の探り ([`lcg_probe`]) で、巡の列を K = min(スレッドの数, 256 列の塊の数) 個に分け (列の並びで k 番目ごと)、それぞれを
/// 巡の始めの状態の写しの探索役 ([`super::lcg::Engine::probe_fork`]) で別のスレッドで調べる。結果 (長さ 1 の衝突・組・同値・含意・
/// 連続列の境界) は塊の順に 1 本の主の流れで合わせ、主の探索役に取り込んで次の巡に渡す。写しは巡の始めの状態だけから調べるので、
/// 結果はスレッドの速さによらない (前処理の止め・時間切れで止まったときを除く)。手間の上限 ([`super::lcg::ProbeCap`]) は K で割って
/// 塊ごとに持つ (全部の手間は 1 本で調べるときと同じ見込み)。1 スレッドでは何もしない
pub(crate) fn prbpar() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_def!("ENOMOTO_MIP_PRBPAR", "1").is_some())
}

/// 試作 `ENOMOTO_MIP_PRBPAR`: 塊ごとの上限の数え (巡をまたいで続ける)
#[derive(Default)]
struct ParCap {
    probed: usize,
    contingent: f64,
    gained: bool,
    stopped: bool,
    /// 使った手間・足した組の数 (前の巡までの和)
    pw: f64,
    edges: usize,
}

/// 試作 `ENOMOTO_MIP_PRBPAR` の 1 巡: `cols` を `kp` 個の塊 (列の並びで kp 番目ごと) に分けて写しの探索役で並べて調べ、結果を塊の順に `out` に
/// 合わせ、主の探索役 `eng` に取り込む。調べた列の数を返す
#[allow(clippy::too_many_arguments)]
fn prbpar_pass(pa: &MipProblem, dom: &Domain, phase: &[f64], eng: &mut Engine, cols: &[usize], kp: usize, caps: &mut Vec<ParCap>, nnz: usize, out: &mut ProbeOut, verbose: bool, tag: &str) -> usize {
    let blocks: Vec<Vec<usize>> = (0..kp).map(|b| cols.iter().copied().skip(b).step_by(kp).collect()).collect();
    if caps.len() != kp {
        *caps = blocks.iter().map(|bl| ParCap { contingent: super::lcg::ProbeCap::new(bl.len()).contingent, ..Default::default() }).collect();
    }
    let ctx = super::PresolveStopCtx::capture();
    let tp = std::time::Instant::now();
    // 写しは各スレッドの中で作る (組の多い問題では含意の表の作り直しが重い)。返すのは (調べた列, 結果, 使った手間, 足した組, 上限の状態)
    type Res = (usize, ProbeOut, f64, usize, Option<(usize, f64, bool, bool)>);
    let res: Vec<Res> = {
        let eng_r: &Engine = eng;
        std::thread::scope(|s| {
            let hs: Vec<_> = blocks
                .iter()
                .zip(caps.iter())
                .map(|(bl, pc)| {
                    let ctx = &ctx;
                    std::thread::Builder::new()
                        .stack_size(64 << 20)
                        .spawn_scoped(s, move || {
                            super::PresolveStopCtx::run(ctx, || {
                                let mut e = eng_r.probe_fork(pa, dom, phase.to_vec());
                                e.set_dup_who(2);
                                let mut c = super::lcg::ProbeCap::new(bl.len()).with_edge_cap(nnz);
                                let kf = kp as f64;
                                c.cap0 = (c.cap0 / kf - pc.pw).max(0.0);
                                c.cap1 = (c.cap1 / kf - pc.pw).max(0.0);
                                c.edge_cap = ((c.edge_cap.0 / kp).saturating_sub(pc.edges), (c.edge_cap.1 / kp).saturating_sub(pc.edges));
                                c.probed = pc.probed;
                                c.contingent = pc.contingent;
                                c.gained = pc.gained;
                                c.stopped = pc.stopped;
                                e.probe_cap = Some(c);
                                let mut o = ProbeOut::default();
                                let k = e.probe_sweep(pa, None, bl, f64::INFINITY, &mut o);
                                let (pw, ne) = e.probe_cap_used();
                                let st = e.probe_cap.as_ref().map(|c| (c.probed, c.contingent, c.gained, c.stopped));
                                (k, o, pw, ne, st)
                            })
                        })
                        .expect("PRBPAR: スレッドを作れない")
                })
                .collect();
            hs.into_iter().map(|h| h.join().expect("PRBPAR: 写しの探りが落ちた")).collect()
        })
    };
    let mut k = 0usize;
    let (mut units, mut cont, mut edges) = (Vec::new(), Vec::new(), Vec::new());
    for (b, (kb, o, pw, ne, st)) in res.into_iter().enumerate() {
        k += kb;
        if let Some((probed, contingent, gained, stopped)) = st {
            caps[b] = ParCap { probed, contingent, gained, stopped, pw: caps[b].pw + pw, edges: caps[b].edges + ne };
        }
        if verbose {
            eprintln!("MIP: {tag} PRBPAR block {b}: probed {kb} of {} (pwork {pw:.3e}, units {}, edges {}, equiv {}{})", blocks[b].len(), o.units.len(), o.edges.len(), o.equiv.len(), if caps[b].stopped { ", stopped by the cap" } else { "" });
        }
        out.infeasible |= o.infeasible;
        out.probed += o.probed;
        out.ticks += o.ticks;
        for i in 0..4 {
            out.secs[i] += o.secs[i];
        }
        units.extend_from_slice(&o.units);
        cont.extend_from_slice(&o.cont);
        edges.extend_from_slice(&o.edges);
        out.units.extend(o.units);
        out.edges.extend(o.edges);
        out.equiv.extend(o.equiv);
        out.implied.extend(o.implied);
        out.cont.extend(o.cont);
    }
    if verbose {
        eprintln!("MIP: {tag} PRBPAR: {kp} blocks in parallel ({:.3}s)", tp.elapsed().as_secs_f64());
    }
    if !out.infeasible {
        // 主の探索役に取り込み、根の境界 (`out.root`) を作り直す (空の列で呼ぶと、取り込んだ衝突と境界を当てて伝播するだけ)
        eng.probe_absorb(pa, &units, &cont, &edges);
        eng.probe_enum = false;
        eng.probe_sweep(pa, None, &[], f64::INFINITY, out);
    }
    k
}

/// [`lcg_probe`] の結果
pub(crate) struct LcgProbe {
    pub out: ProbeOut,
    pub root_ok: bool,
    /// LCG の手の後の境界 (根の伝播・長さ 1 の衝突・連続列の共通の境界と、その後の行の伝播)
    pub slo: Vec<f64>,
    pub sup: Vec<f64>,
    pub passes: u32,
    pub cut: bool,
    pub probed_cols: usize,
    pub secs: f64,
    pub ticks: f64,
}

/// LCG のプロービングの手 (プロービングの融合の段 2 の形): 始めの伝播の後の 0-1 列を行の数の多い順に、普通のプロービングと同じ上限と巡の規則で
/// 試す ([`Engine::probe_sweep`] の `probe_full`)。`time_cut` は比べ (PRBCMP) の診断だけの打ち切り (秒)。`None` (置き換え、`P`) なら前処理の
/// 止め ([`super::presolve_stop`]) で止める。`allow_reuse`: 前の回が成果 0 で、その後は列の範囲が狭まっただけなら回さず使い回す (`PREMARG` の `r`)
pub(crate) fn lcg_probe(p0: &MipProblem, time_cut: Option<f64>, allow_reuse: bool, verbose: bool, tag: &str) -> LcgProbe {
    let n = p0.n;
    // LCG のプロービングの手: 0-1 列を非零の多い順 (普通のプロービングと同じ) に、新しい長さ 1 の衝突が出なくなるまで
    let t0 = std::time::Instant::now();
    let tk0 = crate::ticks::total();
    // 試作 `ENOMOTO_MIP_PROPROW` の `p` ([`super::proprow`]): 伝播専用の行 (等式と組み合わせて列が消える行) を足した問題で伝播・プロービングする。
    // 列は同じなので、結果 (固定・組・含意・境界) はそのまま元の問題に当てられる
    let aug = if super::proprow::has('p') || super::proprow::has('s') { super::proprow::augmented(p0, verbose, tag) } else { None };
    let pa: &MipProblem = aug.as_ref().unwrap_or(p0);
    let mut dom = Domain::new(pa);
    let root_ok = dom.propagate(pa);
    let phase: Vec<f64> = (0..n).map(|j| if p0.col_lo[j].is_finite() { p0.col_lo[j] } else if p0.col_up[j].is_finite() { p0.col_up[j] } else { 0.0 }).collect();
    // 候補: 始めの伝播の後に 0-1 の整数列 (普通のプロービングと同じ。一般整数の列も伝播で [0, 1] になれば試す)
    let mut cols: Vec<usize> = (0..n).filter(|&j| p0.is_int[j] && dom.lo[j] == 0.0 && dom.up[j] == 1.0).collect();
    cols.sort_by(|&a, &b| p0.cols[b].len().cmp(&p0.cols[a].len()).then(a.cmp(&b)));
    // 試作 `ENOMOTO_MIP_PRBORD` ([`super::prbord`]、HNG2): 置き換え (`P`) のときは、普通のプロービングと同じ並べ方で並べる (比べの診断では並べない)
    if time_cut.is_none() && super::prbord::on() {
        super::prbord::order(p0, &mut cols);
    }
    let mut out = ProbeOut::default();
    let mut passes = 0u32;
    let mut cut = false;
    // 使い回し (普通のプロービングの `PREMARG` の `r` と同じ外側の仕組み。`ENOMOTO_MIP_PRBCMP_CAP=0` では使わない): 普通の側がこの回を
    // 使い回したとき (前の回が成果 0 で、その後は列の範囲が狭まっただけ) は、LCG の手も、自分の前の回が成果 0 で同じ条件なら回さず、前の回の
    // 組・含意を使う (前の回に固定でなく今回固定の列に触れるものは除く)。置き換えた後は、この規則を LCG の手の前に置く
    let pm = super::premarg('r') && !super::RESTART_PRESOLVE.with(|f| f.get()) && env_str!("ENOMOTO_MIP_PRBCMP_CAP").is_none_or(|v| v != "0");
    let reuse: Option<ProbeOut> = if pm && allow_reuse {
        PRB_LAST.with(|c| {
            c.borrow().as_ref().filter(|(n0, ii, lo, up, _)| super::premarg_restricts(*n0, None, ii, lo, up, p0)).map(|(_, _, lo, up, o)| {
                let newfix = |j: usize| lo[j] < up[j] && p0.col_lo[j] >= p0.col_up[j];
                // 使い回すのは組と片側の含意だけ (普通のプロービングと同じ)。境界・長さ 1 の衝突・連続列の境界・同値・根の境界は使わない
                // (前の回の後に前処理が列を代入・集約すると、前の回の境界は今の問題で正しくない。fuzz_bigbound の種 437 (`AP`) で、
                // 使い回した根の境界で実行不能と答えた)
                let mut o2 = ProbeOut::default();
                o2.edges = o.edges.iter().copied().filter(|&(a, b)| !newfix((a / 2) as usize) && !newfix((b / 2) as usize)).collect();
                o2.implied = o.implied.iter().copied().filter(|&(y, _, k, _, _)| !newfix(y as usize) && !newfix(k as usize)).collect();
                o2
            })
        })
    } else {
        None
    };
    let reused = reuse.is_some();
    if let Some(o) = reuse {
        out = o;
        if verbose {
            eprintln!("MIP: {tag} reused the last zero-gain LCG probing (PREMARG r)");
        }
    } else if root_ok {
        let te = std::time::Instant::now();
        let mut eng = Engine::new(pa, &dom, phase.clone(), true);
        eng.set_dup_who(2);
        // 段 2 の形 (`ENOMOTO_MIP_PRBCMP_FULL=0` で段 1 の形。置き換え (`P`) では常に段 2 の形)
        eng.probe_full = time_cut.is_none() || env_str!("ENOMOTO_MIP_PRBCMP_FULL").is_none_or(|v| v != "0");
        if eng.probe_full {
            eng.add_conflict_pairs(pa, &p0.conflict_edges);
        }
        // 置き換え (`P`) の列挙には、前処理の LCG が学んだ節も当てる (親の依頼 2026-12-09 の (A))
        if time_cut.is_none() {
            eng.enum_clauses = learned_for_enum(n);
        }
        if verbose {
            eprintln!("MIP: {tag} engine built ({:.3}s)", te.elapsed().as_secs_f64());
        }
        // 列挙の前処理が普通の側で回る設定か (`ENOMOTO_MIP_ENUM_ADAPT` の既定などで有効。切ってあれば LCG の側でも回さない)
        let enum_on = super::enum_presolve_mode().is_some();
        // 手間の上限 (`ENOMOTO_MIP_PRBCMP_CAP=0` で外す): 普通のプロービングと同じ予算・手間の上限 ([`super::lcg::ProbeCap`]) と巡の規則
        // (次の巡は、その巡の新しい固定が候補の数の 1% 以上のときだけ。巡の上限も同じ)
        let capped = eng.probe_full && env_str!("ENOMOTO_MIP_PRBCMP_CAP").is_none_or(|v| v != "0");
        let max_pass = super::probe_cap_values().4;
        if capped {
            let mut c = super::lcg::ProbeCap::new(cols.len()).with_edge_cap(p0.nnz);
            if super::lcg::prbclq_per_edge() {
                c.pre_eff = other_eff(p0);
            }
            eng.probe_cap = Some(c);
        }
        let mut seen: HashSet<(usize, bool, u64)> = HashSet::new();
        let mut seen_eq: HashSet<(usize, usize, bool)> = HashSet::new();
        let mut seen_c: HashSet<(usize, u64, u64)> = HashSet::new();
        // 試作 `ENOMOTO_MIP_PRBPAR`: 写しの塊ごとの上限の数え (巡をまたいで続ける) と、どれかが上限で止まったか
        let mut par_caps: Vec<ParCap> = Vec::new();
        let mut par_stopped = false;
        loop {
            let u0 = seen.len() + seen_eq.len() + seen_c.len();
            let f0 = seen.len();
            let tp = std::time::Instant::now();
            // 診断だけの打ち切り: 列を 256 本ずつ試し、経過が普通のプロービングの 10 倍 + 1 秒を越えたら止める (`cut`。nw04 の 4.6 万列で
            // 組が溢れて落ちた)
            let mut k = 0usize;
            // 巡ごとに 1 回、短い 0-1 行の列挙も回す (普通のプロービングも 1 回ごとに列挙の前処理を回す)
            // 試作 `ENOMOTO_MIP_PRBENUM` ([`super::lcg::Engine::prbenum`]): `k` は列挙の止めの物差しに直前の巡の列の調べの得 ÷ 手間を渡す
            // (なければ 0 = 止めない)、`a` は列挙を列の調べの後に回す
            let (pk, pa_after) = (super::lcg::Engine::prbenum('k'), super::lcg::Engine::prbenum('a') && time_cut.is_none());
            // 試作 `ENOMOTO_MIP_PRBENUM` の `c` ([`super::lcg::Engine::prbenum`]): 列挙はこの呼び出しの 1 巡目だけ
            eng.probe_enum = eng.probe_full && enum_on && !pa_after && !(super::lcg::Engine::prbenum('c') && passes > 0);
            eng.enum_ref = pk.then(|| PRB_SWEEP_EFF.with(|c| c.get()).unwrap_or(0.0));
            let acc0 = eng.sweep_acc;
            // 試作 `ENOMOTO_MIP_PRBGAIN` ([`prbgain`]): 置き換え (`P`) の巡で、塊の数が 2 の冪になるたびにそれまでの成果を見て、0 なら止める
            let pg = time_cut.is_none() && prbgain();
            let mut pg_st = PrbGain::new(p0, &out);
            // 試作 `ENOMOTO_MIP_PRBPAR` ([`prbpar`]): 巡の列を写しの探索役で並べて調べる
            let par_k = if time_cut.is_none() && capped && !pg && prbpar() { super::solver::mip_threads().min(cols.len().div_ceil(256)) } else { 1 };
            if par_k > 1 {
                // 列挙は主の探索役で先に回す (空の列で呼ぶと列挙だけ)
                if eng.probe_enum {
                    eng.probe_sweep(pa, None, &[], f64::INFINITY, &mut out);
                }
                if !out.infeasible {
                    k += prbpar_pass(pa, &dom, &phase, &mut eng, &cols, par_k, &mut par_caps, p0.nnz, &mut out, verbose, tag);
                }
                if out.infeasible || super::presolve_stop() {
                    cut = !out.infeasible;
                }
                par_stopped = par_caps.iter().any(|c| c.stopped);
            } else {
            for (ci, ch) in cols.chunks(256).enumerate() {
                k += eng.probe_sweep(pa, None, ch, f64::INFINITY, &mut out);
                if out.infeasible || time_cut.is_some_and(|t| t0.elapsed().as_secs_f64() > t) || (time_cut.is_none() && super::presolve_stop()) {
                    cut = !out.infeasible;
                    break;
                }
                if pg && (ci + 1).is_power_of_two() && ci + 1 < cols.len().div_ceil(256) && pg_st.gain(p0, &out) == 0 {
                    pg_st.stopped = true;
                    if verbose {
                        eprintln!("MIP: {tag} PRBGAIN: no gain after {} of {} columns (units, equivalences, continuous bounds, implied bounds and pairs outside a single row all 0); stopped the pass", k, cols.len());
                    }
                    break;
                }
            }
            }
            if pg_st.stopped {
                passes += 1;
                break;
            }
            if pk && eng.sweep_acc.1 > acc0.1 {
                PRB_SWEEP_EFF.with(|c| c.set(Some((eng.sweep_acc.0 - acc0.0) / (eng.sweep_acc.1 - acc0.1))));
            }
            if pa_after && eng.probe_full && enum_on && !out.infeasible && !cut {
                eng.probe_enum = true;
                eng.enum_ref = pk.then(|| PRB_SWEEP_EFF.with(|c| c.get()).unwrap_or(0.0));
                eng.probe_sweep(pa, None, &[], f64::INFINITY, &mut out);
            }
            passes += 1;
            if verbose {
            eprintln!(
                "MIP: {tag} pass {passes}: probed {k} of {} ({:.3}s, pwork {:.3e}; so far: propagation {:.3}s + fine {:.3}s, enumeration {:.3}s, sweeps {:.3}s): units {}, edges {}, equiv {}",
                cols.len(),
                tp.elapsed().as_secs_f64(),
                eng.probe_pwork(),
                out.secs[0],
                out.secs[1],
                out.secs[2],
                out.secs[3],
                out.units.len(),
                out.edges.len(),
                out.equiv.len()
            );
            }
            // 前の巡と同じ衝突を出し直すので、重ならない衝突が増えなくなったら止める
            seen.extend(out.units.iter().map(|&(j, up, v)| (j, up, v.to_bits())));
            seen_eq.extend(out.equiv.iter().map(|&(a, b, s)| (a.min(b), a.max(b), s)));
            seen_c.extend(out.cont.iter().map(|&(j, l, u)| (j, l.to_bits(), u.to_bits())));
            if out.infeasible || cut || seen.len() + seen_eq.len() + seen_c.len() == u0 {
                break;
            }
            if capped && (eng.probe_cap.as_ref().is_some_and(|c| c.stopped) || par_stopped || passes as usize >= max_pass || ((seen.len() - f0) as f64) < 0.01 * cols.len() as f64) {
                break;
            }
        }
    } else {
        out.infeasible = true;
    }
    if pm && !reused {
        // 成果: 長さ 1 の衝突と、連続列の締めのうち既定の伝播の規則で採る大きさのもの (幅の [`cont_step_frac`] 以上、または無限から有限)。
        // 細かい締め (2 段目の伝播) だけの回は成果 0 と数え、普通の側と同じ回に使い回せるようにする
        let big = |j: usize, l: f64, u: f64| {
            let (lo, up) = (p0.col_lo[j], p0.col_up[j]);
            let w = up - lo;
            let frac = super::domain::cont_step_frac();
            (l > lo && (!lo.is_finite() || !w.is_finite() || l - lo > frac * w)) || (u < up && (!up.is_finite() || !w.is_finite() || up - u > frac * w))
        };
        // 根の伝播・片側の含意から出た境界の締め (普通のプロービングの「固定・締め」に当たる) と同値も成果に数える
        let root_gain = out.root.as_ref().is_some_and(|(lo, up)| lo.len() == n && (0..n).any(|j| (lo[j] > p0.col_lo[j] && (p0.is_int[j] || big(j, lo[j], p0.col_up[j]))) || (up[j] < p0.col_up[j] && (p0.is_int[j] || big(j, p0.col_lo[j], up[j])))));
        let gain = out.infeasible || !out.units.is_empty() || !out.equiv.is_empty() || root_gain || out.cont.iter().any(|&(j, l, u)| j < n && big(j, l, u));
        PRB_LAST.with(|c| *c.borrow_mut() = if gain { None } else { Some((n, p0.is_int.clone(), p0.col_lo.clone(), p0.col_up.clone(), out.clone())) });
    }
    {
        let mut s: HashSet<(usize, bool, u64)> = HashSet::new();
        out.units.retain(|&(j, up, v)| s.insert((j, up, v.to_bits())));
    }
    // 境界: LCG の長さ 1 の衝突から境界を作る ({x <= v} なら x >= v + 1、{x >= v} なら x <= v − 1)。根の伝播の締めも入れる
    let (mut slo, mut sup): (Vec<f64>, Vec<f64>) = if root_ok { (dom.lo.clone(), dom.up.clone()) } else { (p0.col_lo.clone(), p0.col_up.clone()) };
    for &(j, up, v) in &out.units {
        if j < n {
            if up {
                slo[j] = slo[j].max(v + 1.0);
            } else {
                sup[j] = sup[j].min(v - 1.0);
            }
        }
    }
    // 段 2 の形: 探索役の終わりの根の境界 (長さ 1 の衝突と組で伝播した後)
    if let Some((lo, up)) = out.root.as_ref().filter(|(lo, _)| lo.len() == n) {
        for j in 0..n {
            slo[j] = slo[j].max(lo[j]);
            sup[j] = sup[j].min(up[j]);
        }
    }
    // 連続列の両側に共通の境界 (段 2 の形)
    for &(j, l, u) in &out.cont {
        if j < n {
            slo[j] = slo[j].max(l);
            sup[j] = sup[j].min(u);
        }
    }
    // 長さ 1 の衝突を当てた後の行の伝播の波及も入れる (普通のプロービングも固定の後に伝播する)
    if root_ok && !out.infeasible && !(out.units.is_empty() && out.cont.is_empty()) {
        let mut d2 = Domain::new(&MipProblem { col_lo: slo.clone(), col_up: sup.clone(), ..pa.clone() });
        if d2.propagate(pa) {
            slo.clone_from(&d2.lo);
            sup.clone_from(&d2.up);
        } else {
            out.infeasible = true;
        }
    }
    LcgProbe { out, root_ok, slo, sup, passes, cut, probed_cols: cols.len(), secs: t0.elapsed().as_secs_f64(), ticks: crate::ticks::total() - tk0 }
}

/// `ENOMOTO_MIP_ORBEDGE` (既定は入、`0`・`off` で前の形。2026-12-13 に利用者の決定で既定化、analysis/lockfill_20261213 9 節・analysis/orbedge_20261213。
/// 根拠: P58 1T の秒の sgm 比 0.998・4T 0.993 で解けた数は同じ (42 / 42・48 / 48)、bnatt400 1T の節点 59 → 5。親 HEAD5 の依頼): 前処理の終わりの対称性の検出の後 ([`after_detect`])
/// に、前処理の回で学んだ衝突の組 (長さ 2 の節) を検出した生成元で軌道に閉じて衝突の組 (`conflict_edges`) に足す。前処理の一番前で
/// 生成元が取れない問題 (bnatt500: 元の問題に対称性がなく、前処理で列が減って初めて対称になる) では、前処理の回で組を返さない
/// (`F` の道が通らない) ので、固定・同値と同じくここで返す
pub(crate) fn orbedge() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_def!("ENOMOTO_MIP_ORBEDGE", "1").is_some())
}

/// `ENOMOTO_MIP_PRGROW` (2026-12-13 から既定は入、`=0`・`off` で前の形。analysis/lockfill_20261213 6 節・combo_20261213、親 HEAD5 の依頼・利用者の承認。
/// 根拠は [`super::fj::parhold`] と同じ cmb の比べ):前処理の LCG の回の予算を、打ち切り値の下の証明の
/// 進みで伸ばす。回の予算を使い切ったとき、次の一切れを「この一切れの長さ × (この一切れの成果 ÷ 手間) / (この求解でそれまでに打ち切り値の
/// 下で回した一切れ (この一切れを含む) の通算の成果 ÷ 手間)」だけ足して続ける (成果は新しく学んだ節の重み Σ(1/2)^長さ)。効率が落ちれば長さは等比に縮み、
/// 次の一切れの見込みの成果 (効率 × 長さ) が単位節 1 本分の重み 1/2 に届かなければ止める。比べる相手がない (最初の一切れ) ときは同じ長さ。
/// 決め打ちの倍率・閾値は置かない。chromaticindex1024-7 は回の予算
/// (それまでの手間) が足りずに閉じず、予算が 5 倍になった走り (README 5 節) では 2 回目で閉じた
/// 診断 `ENOMOTO_MIP_PRGROW=d`: 成果によらず、毎回同じ長さの一切れを足して閉じるまで回す (証明の進みの物差しの移り変わりを見る)
fn prgrow_diag() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_PRGROW").is_some_and(|v| v.contains('d')))
}

pub(crate) fn prgrow() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_def!("ENOMOTO_MIP_PRGROW", "1").is_some())
}

/// 試作 `ENOMOTO_MIP_PRBGAIN` (既定は切、analysis/lockfill_20261213、親 HEAD5 の依頼): LCG のプロービング (`P`) の巡を 256 列の塊で進め、
/// 塊の数が 1, 2, 4, 8, … になるたびに、それまでの成果 ([`PrbGain::gain`]) を見る。0 なら巡を止める (次の巡も回さない)。閾値は置かず、
/// 成果 0 のまま試す長さは、それまでに試した長さと同じだけ (倍々)。chromaticindex1024-7 で、34448 列を 4.2 秒かけて調べて固定 0・
/// 同値 0 だった (組は全部 1 本の行から出るもの)
pub(crate) fn prbgain() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_PRBGAIN").is_some_and(|v| v != "0" && v != "off"))
}

/// [`prbgain`] の成果の数え
struct PrbGain {
    /// 巡の始めの (長さ 1 の衝突, 同値, 連続列の締め, 片側の含意, 組) の数
    base: [usize; 5],
    /// 組のうち、1 本の行から出ないもの (両方の列を含む行がない) の数 (調べ終えた組まで)
    pairs_new: usize,
    /// 調べ終えた組の数
    pairs_seen: usize,
    /// 列の行の印 (組の確かめ用)
    mark: Vec<u32>,
    stamp: u32,
    stopped: bool,
}

impl PrbGain {
    fn new(p: &MipProblem, out: &ProbeOut) -> Self {
        let b = [out.units.len(), out.equiv.len(), out.cont.len(), out.implied.len(), out.edges.len()];
        PrbGain { base: b, pairs_new: 0, pairs_seen: b[4], mark: vec![0; p.m], stamp: 0, stopped: false }
    }

    /// 巡の始めからの成果: 長さ 1 の衝突・同値・連続列の締め・片側の含意の増えと、1 本の行から出ない組の増え
    fn gain(&mut self, p: &MipProblem, out: &ProbeOut) -> usize {
        for &(a, b) in &out.edges[self.pairs_seen.min(out.edges.len())..] {
            let (ja, jb) = ((a / 2) as usize, (b / 2) as usize);
            if ja == jb || ja >= p.n || jb >= p.n {
                continue;
            }
            self.stamp = self.stamp.wrapping_add(1);
            if self.stamp == 0 {
                self.mark.iter_mut().for_each(|m| *m = 0);
                self.stamp = 1;
            }
            for &(i, _) in &p.cols[ja] {
                self.mark[i] = self.stamp;
            }
            if !p.cols[jb].iter().any(|&(i, _)| self.mark[i] == self.stamp) {
                self.pairs_new += 1;
            }
        }
        self.pairs_seen = out.edges.len();
        out.units.len().saturating_sub(self.base[0])
            + out.equiv.len().saturating_sub(self.base[1])
            + out.cont.len().saturating_sub(self.base[2])
            + out.implied.len().saturating_sub(self.base[3])
            + self.pairs_new
    }
}

/// 診断 `ENOMOTO_MIP_PRBCMP=1` (親の依頼 2026-12-07、普通のプロービングと LCG のプロービングの手の融合の段 1): 普通のプロービング
/// ([`super::probe`]、列挙のループを含めた 1 回) の前の問題 `p0` で、LCG のプロービングの手 ([`Engine::probe_sweep`]) を、新しい長さ 1 の
/// 衝突が出なくなるまで巡を重ねて回し、普通のプロービングの後の問題 `p1`・同値 `equiv` と成果を比べて 1 行 (`PRBCMP {...}`) 出す。
/// 求解は変えない (`p0` の写しの上で回す)。`secs`・`ticks` は普通のプロービングの壁時計と手間
pub(crate) fn probe_compare(p0: &MipProblem, p1: &MipProblem, equiv: &[(usize, usize, bool)], secs: f64, ticks: f64) {
    let n = p0.n;
    if p1.n != n {
        eprintln!("MIP: PRBCMP {{\"skipped\": \"columns {} -> {}\"}}", n, p1.n);
        return;
    }
    let bin = |j: usize| p0.is_int[j] && p0.col_lo[j] == 0.0 && p0.col_up[j] == 1.0;
    let normal_reused = NORMAL_REUSED.with(|f| f.replace(false));
    let LcgProbe { out, root_ok: _, slo, sup, passes, cut, probed_cols, secs: s_secs, ticks: s_ticks } = lcg_probe(p0, Some(10.0 * secs + 1.0), normal_reused, true, "PRBCMP");
    let cols_len = probed_cols;
    // 普通の締め (列の種類ごと: 0-1 の固定・整数・連続) のうち、LCG の境界が同じかより強いもの。LCG だけが締めた境界も数える
    let kind = |j: usize| if bin(j) { 0 } else if p0.is_int[j] { 1 } else { 2 };
    let tol = |x: f64| 1e-9 * (1.0 + x.abs());
    let mut b_norm = [0usize; 3];
    let mut b_both = [0usize; 3];
    let mut b_lcg = [0usize; 3];
    for j in 0..n {
        let k = kind(j);
        for (n0, n1, s1, lower) in [(p0.col_lo[j], p1.col_lo[j], slo[j], true), (p0.col_up[j], p1.col_up[j], sup[j], false)] {
            let tight = |x: f64| if lower { x > n0 + tol(n0) } else { x < n0 - tol(n0) };
            let at_least = |a: f64, b: f64| if lower { a >= b - tol(b) } else { a <= b + tol(b) };
            if tight(n1) {
                b_norm[k] += 1;
                if at_least(s1, n1) {
                    b_both[k] += 1;
                }
            }
            if tight(s1) && !(tight(n1) && at_least(n1, s1)) {
                b_lcg[k] += 1;
            }
        }
    }
    // 衝突の組: 普通のプロービングが足した組 (前からある組を除く) と LCG の組。どちらも普通の後の問題で固定の列に触れる組は除く
    let free1 = |l: u32| {
        let j = (l / 2) as usize;
        j < n && p1.col_lo[j] < p1.col_up[j]
    };
    let norm = |a: u32, b: u32| (a.min(b), a.max(b));
    let e0: HashSet<(u32, u32)> = p0.conflict_edges.iter().map(|&(a, b)| norm(a, b)).collect();
    let en: HashSet<(u32, u32)> = p1.conflict_edges.iter().map(|&(a, b)| norm(a, b)).filter(|e| !e0.contains(e) && free1(e.0) && free1(e.1)).collect();
    let el: HashSet<(u32, u32)> = out.edges.iter().map(|&(a, b)| norm(a, b)).filter(|e| !e0.contains(e) && free1(e.0) && free1(e.1)).collect();
    let e_both = en.intersection(&el).count();
    // 同値
    let qn: HashSet<(usize, usize, bool)> = equiv.iter().map(|&(a, b, s)| (a.min(b), a.max(b), s)).collect();
    let mut ql: HashSet<(usize, usize, bool)> = out.equiv.iter().map(|&(a, b, s)| (a.min(b), a.max(b), s)).collect();
    // 組から同値 (前処理の LCG の回と同じ: 組 (a, b) と (a^1, b^1) がそろえば b = ¬a。0-1 列の値で x_b = x_a か 1 − x_a)。前からある組も使う
    {
        let all: HashSet<(u32, u32)> = out.edges.iter().chain(p0.conflict_edges.iter()).map(|&(a, b)| norm(a, b)).collect();
        for &(a, b) in &all {
            if a / 2 != b / 2 && all.contains(&norm(a ^ 1, b ^ 1)) && free1(a) && free1(b) {
                let (ja, jb) = ((a / 2) as usize, (b / 2) as usize);
                ql.insert((ja.min(jb), ja.max(jb), (a & 1) == (b & 1)));
            }
        }
    }
    let q_both = qn.intersection(&ql).count();
    // 含意の境界 (implied_bounds): 相手の列の種類ごと。相手が 0-1 なら LCG の組で表せるかも見る (x_j = v ⇒ x_k = w は組 (j の v の文字, k の 1 − w の文字))
    let mut ib = [0usize; 3];
    let mut ib_bin_by_edge = 0usize;
    // LCG の片側の含意 (段 2 の形): (j, v, k, 上限か) ごとに最も強い値
    let mut lim: std::collections::HashMap<(u32, bool, u32, bool), f64> = std::collections::HashMap::new();
    for &(j, v, k, upper, val) in &out.implied {
        let e = lim.entry((j, v, k, upper)).or_insert(val);
        *e = if upper { e.min(val) } else { e.max(val) };
    }
    let mut ib_by_lcg = [0usize; 3];
    for &(j, v, k, upper, val) in &p1.implied_bounds {
        let (j, k) = (j as usize, k as usize);
        if k >= n || j >= n {
            continue;
        }
        let kk = kind(k);
        ib[kk] += 1;
        if let Some(&w) = lim.get(&(j as u32, v, k as u32, upper)) {
            if (upper && w <= val + tol(val)) || (!upper && w >= val - tol(val)) {
                ib_by_lcg[kk] += 1;
            }
        }
        if kk == 0 {
            // 含意 x_k の上限 0 (upper かつ val <= 0.5) なら x_k = 0、下限 1 なら x_k = 1
            let w = if upper { val > 0.5 } else { val > 0.5 };
            let lj = 2 * j as u32 + if v { 0 } else { 1 };
            let lk = 2 * k as u32 + if w { 1 } else { 0 };
            if el.contains(&norm(lj, lk)) {
                ib_bin_by_edge += 1;
            }
        }
    }
    // 取りこぼし (段 2 の合格の判定): 普通の出したもののうち、LCG の出したもので表せないもの。LCG の境界 (slo・sup) が
    // より強くて要らなくなったもの (組の片方の文字が偽になった・同値の 2 列とも固定・含意の前提が偽・相手の境界がもう締まっている) は数えない。
    // `ENOMOTO_MIP_PRBCMP_MISS=k` で種類ごとに k 個の例を出す
    let lit_false = |l: u32| {
        let j = (l / 2) as usize;
        if l % 2 == 0 { sup[j] < 0.5 } else { slo[j] > 0.5 }
    };
    let fixed = |j: usize| slo[j] >= sup[j] - tol(sup[j]);
    // 連続列の値は、LCG が記録に使う許容差 (1e-6 の相対) で比べる (伝播の誤差の幅で 7 + 8e-9 と 7 + 2.7e-8 のように食い違う)
    let tolk = |k: usize, x: f64| if kind(k) == 2 { 1e-6 * (1.0 + x.abs()) } else { tol(x) };
    // LCG が実行不能を示したなら、普通の出したものは全部要らない (数えない)
    let lcg_inf = out.infeasible;
    let show: usize = env_str!("ENOMOTO_MIP_PRBCMP_MISS").and_then(|v| v.parse().ok()).unwrap_or(0);
    let mut m_bounds = [0usize; 3];
    for j in 0..n {
        let k = kind(j);
        for (n0, n1, s1, lower) in [(p0.col_lo[j], p1.col_lo[j], slo[j], true), (p0.col_up[j], p1.col_up[j], sup[j], false)] {
            let tight = if lower { n1 > n0 + tol(n0) } else { n1 < n0 - tol(n0) };
            let ok = if lower { s1 >= n1 - tolk(j, n1) } else { s1 <= n1 + tolk(j, n1) };
            if tight && !ok && !lcg_inf {
                if m_bounds[k] < show {
                    eprintln!("MIP: PRBCMP miss bound: col {j} kind {k} {} normal {n1} lcg {s1} (start {n0})", if lower { "lo" } else { "up" });
                }
                m_bounds[k] += 1;
            }
        }
    }
    let mut m_edges = 0usize;
    for &(a, b) in &en {
        if !lcg_inf && !el.contains(&(a, b)) && !lit_false(a) && !lit_false(b) {
            if m_edges < show {
                eprintln!("MIP: PRBCMP miss edge: ({a}, {b}) cols {} {}", a / 2, b / 2);
            }
            m_edges += 1;
        }
    }
    let mut m_equiv = 0usize;
    for &(a, b, s) in &qn {
        if !lcg_inf && !ql.contains(&(a, b, s)) && !(fixed(a) && fixed(b)) {
            if m_equiv < show {
                eprintln!("MIP: PRBCMP miss equiv: ({a}, {b}, {s}) fixed {} {}", fixed(a), fixed(b));
            }
            m_equiv += 1;
        }
    }
    let mut m_implied = [0usize; 3];
    let mut m_step = 0usize;
    for &(j, v, k, upper, val) in &p1.implied_bounds {
        let (ju, ku) = (j as usize, k as usize);
        if ku >= n || ju >= n {
            continue;
        }
        let kk = kind(ku);
        let by_lcg = lim.get(&(j as u32, v, k as u32, upper)).is_some_and(|&w| (upper && w <= val + tolk(ku, val)) || (!upper && w >= val - tolk(ku, val)));
        // 前提 x_j = v が LCG の境界で偽
        let pre_false = if v { sup[ju] < 0.5 } else { slo[ju] > 0.5 };
        // 相手の境界が LCG でもう同じか強い
        let glob = if upper { sup[ku] <= val + tolk(ku, val) } else { slo[ku] >= val - tolk(ku, val) };
        // 相手が (LCG の境界で) 0-1 で、LCG の組で表せる
        let as_edge = p0.is_int[ku] && slo[ku] >= -tol(0.0) && sup[ku] <= 1.0 + tol(1.0) && {
            let lj = 2 * j as u32 + if v { 0 } else { 1 };
            let lk = 2 * k as u32 + if val > 0.5 { 1 } else { 0 };
            el.contains(&norm(lj, lk)) || e0.contains(&norm(lj, lk))
        };
        let covered = lcg_inf || by_lcg || pre_false || glob || as_edge;
        // 連続列の相手で、LCG にも同じ向きの含意 (または大域の境界) があり、差が既定の伝播の採る最小の締め幅 (幅の [`cont_step_frac`]) より
        // 小さいもの: 締めの順 (道筋) で止まる所が違うだけ。取りこぼしとは別に数える (LCG の両側は固定点まで締めるので、ふつうは出ない)
        let step = kk == 2 && !covered && {
            let w = lim.get(&(j as u32, v, k as u32, upper)).copied().unwrap_or(if upper { sup[ku] } else { slo[ku] });
            (w - val).abs() < super::domain::cont_step_frac() * (sup[ku] - slo[ku])
        };
        if step {
            m_step += 1;
        } else if !covered {
            if m_implied[kk] < show {
                eprintln!("MIP: PRBCMP miss implied: x{j} = {} => x{k} {} {val} (lcg bounds of x{k}: [{}, {}])", v as u8, if upper { "<=" } else { ">=" }, slo[ku], sup[ku]);
            }
            m_implied[kk] += 1;
        }
    }
    eprintln!(
        "MIP: PRBCMP miss {{\"bounds\": {:?}, \"edges\": {}, \"equiv\": {}, \"implied\": {:?}, \"implied_step\": {}}}",
        m_bounds, m_edges, m_equiv, m_implied, m_step
    );
    eprintln!(
        "MIP: PRBCMP {{\"n\": {}, \"bins\": {}, \"normal\": {{\"secs\": {:.4}, \"ticks\": {:.4e}, \"bounds\": {:?}, \"edges\": {}, \"equiv\": {}, \"implied\": {:?}}}, \"lcg\": {{\"secs\": {:.4}, \"ticks\": {:.4e}, \"passes\": {}, \"cut\": {}, \"probed\": {}, \"infeasible\": {}, \"units\": {}, \"bounds_only\": {:?}, \"edges\": {}, \"equiv\": {}}}, \"both\": {{\"bounds\": {:?}, \"edges\": {}, \"equiv\": {}, \"implied_bin_as_edge\": {}, \"implied\": {:?}}}, \"lcg_extra\": {{\"cont\": {}, \"implied\": {}}}}}",
        n,
        cols_len,
        secs,
        ticks,
        b_norm,
        en.len(),
        qn.len(),
        ib,
        s_secs,
        s_ticks,
        passes,
        cut,
        out.probed,
        out.infeasible,
        out.units.len(),
        b_lcg,
        el.len(),
        ql.len(),
        b_both,
        e_both,
        q_both,
        ib_bin_by_edge,
        ib_by_lcg,
        out.cont.len(),
        out.implied.len()
    );
}


/// 学んだ節が除く空間の割合 (成果の重み)。既定は Σ の項 (1/2)^長さ。`I` (親の依頼 2026-12-08) では、文字ごとに、その文字が成り立つ範囲の
/// 割合を掛ける (整数列の文字 {x <= v} は (v − lo + 1) / (up − lo + 1)、{x >= v} は (up − v + 1) / (up − lo + 1)。0-1 列は 1/2 で今と同じ。
/// 境界が無限の列・連続列は 1/2)
fn clause_weight(p: &MipProblem, c: &[Lit]) -> f64 {
    if !has('I') {
        return crate::mip::half_pow(c.len() as i32);
    }
    c.iter()
        .map(|&(j, up, v)| {
            if j >= p.n || !p.is_int[j] || !p.col_lo[j].is_finite() || !p.col_up[j].is_finite() {
                return 0.5;
            }
            let (lo, hi) = (p.col_lo[j], p.col_up[j]);
            let w = hi - lo + 1.0;
            let f = if up { (v - lo + 1.0) / w } else { (hi - v + 1.0) / w };
            f.clamp(0.0, 1.0)
        })
        .product()
}


// ---------------------------------------------------------------------------------------------------------------------------------
// 試作 `ENOMOTO_MIP_PARLCG` (並列の LCG、HEAD5 の割り当て・利用者の指示 2026-12-13、analysis/parlcg_20261213)

/// 試作 `ENOMOTO_MIP_PARLCG=文字` (既定は切): 並列 (2T 以上) の主の求解の前処理で、PRELCG `P` の探りの後から次の PRELCG の回の始め
/// (受け取りの区切り) までの間、空いたスレッドで LCG の探索役を回す。1T では何もしない (1T の道筋は変わらない)。
/// - `p` (ポートフォリオ): 補助の探索役 ([`helper_style`]: phase と再スタートの間隔を変える) を、P の後の問題の写しで並べて回す。
/// - `c` (cube-and-conquer): 少数の 0-1 列の値で空間を分け ([`par_cubes`])、探索役が cube を 1 つずつ受け持って仮定のもとで回す。
///   閉じた cube の否定は大域の節。終わった探索役は次の cube を取る。
///
/// 決定性: 回す手間 (予算) は始めに決め (直前の PRELCG の回の手間の 2 倍を 4 つの切れ L/4・L/4・L/2・L に分ける)、切れの手間は各スレッドの
/// 手間 ([`crate::ticks`]) で数える。切れの終わりに全部の探索役がそろってから (列の順に) 打ち切り値をそろえ、学んだ節を渡し合う
/// (LBD の良い半分。[`lbd_better_half`])。主の前処理は、受け取りの区切りで裏の仕事が終わるのを待ってから結果を受け取る。
/// 結果は主の前処理の速さ・スレッドの速さによらない (前処理の期限・止めの合図で止まったときを除く)。
///
/// 節の正しさ: どの節も問題の行 (と打ち切り値) から導かれ、仮定・phase によらない。打ち切り値に頼る節は、切れの終わりに全部の探索役の
/// 打ち切り値を一番良い解の値にそろえてから渡すので、受け取る側の打ち切り値はいつも渡す側の打ち切り値以下 (受け取る側で正しい)。
/// 確かめられない葉 (Unknown) を外した探索役 (tainted) は閉じたと数えず、切れの終わりに大域的に正しい節だけの溜めに作り直す。
/// 受け取るとき、写しの後に固定された列・整数でない列に触れる節は捨てる。
pub(crate) fn parlcg(c: char) -> bool {
    env_str!("ENOMOTO_MIP_PARLCG").is_some_and(|v| v.contains(c))
}

/// `ENOMOTO_MIP_PARLCG` の `u`・`v` (流しの形、利用者の案 2026-12-13、analysis/parlcg_20261213 6 節): 前処理の並列でない区間の空いたスレッド
/// (連鎖の FJ/Local-MIP から全部借りる) を、PRELCG の回の終わりから前処理の終わりまで、予算なしで LCG に使う。
/// - `u`: 最初の回の終わりから無条件に。`v`: 連鎖が暫定解を出すまでは連鎖のまま、出た後の回の終わりから。
/// - 切れの長さは始めの回の手間 L の 1/4。切れの終わりに裏の探索役どうしで節を渡し合う (`p` と同じ)。
/// - 前処理へ返すのは大域的に正しい事実だけ (打ち切り値に頼らない長さ 1 の衝突を境界に、閉じた結論、見つけた解)。学んだ長い節は主の探索役に入れない
///   (plan2 で受け取った節が木を変えて遅くなった)。受け取りは回の始め (決まった区切り) で、主の前処理の手間 (始めからの ticks) ÷ 切れの長さ
///   までの切れの事実だけ (裏が遅れていれば待つ)。主の手間だけで決まるので、4T でも前処理の出力は同じになる。
/// - 前処理の終わり ([`take_for_solver`]) で止め、学んだ節を、求解へ持ち越す節 (LCGTHREAD・LCGBANK の探索役の溜め) に足す
///   (打ち切り値に頼る節は、前処理の解が開始解として渡るときだけ。`p`・`c` と同じ)
fn parlcg_stream() -> bool {
    parlcg('u') || parlcg('v')
}

/// 流しの形 ([`parlcg_stream`]) の受け渡し: 切れごとの事実 (長さ 1 の節・閉じた・解) と、裏が終わったか
#[derive(Default)]
struct ParStream {
    st: std::sync::Mutex<(Vec<ParRes>, bool)>,
    cv: std::sync::Condvar,
}

/// 裏のスレッドが終わる (落ちる場合も) とき、流しの受け渡しに終わりの印を立てる
struct ParStreamFin(Option<std::sync::Arc<ParStream>>);

impl Drop for ParStreamFin {
    fn drop(&mut self) {
        if let Some(s) = &self.0 {
            if let Ok(mut g) = s.st.lock() {
                g.1 = true;
            }
            s.cv.notify_all();
        }
    }
}

/// 並列の LCG の結果
#[derive(Default)]
struct ParRes {
    /// 学んだ節 (打ち切り値に頼るか)
    cls: Vec<(Vec<Lit>, bool)>,
    /// どれかの探索役が確かめられない葉なしに閉じた (打ち切り値がなければ実行不能、あれば一番良い解が最適)
    closed: bool,
    /// 閉じたときに打ち切り値があったか
    closed_dep: bool,
    /// 一番良い解 (始めの解より良いときだけ)
    sol: Option<Vec<f64>>,
    /// 始めの節に打ち切り値に頼るものがあったか
    dep0: bool,
    /// 数え: [切れ, 衝突, 学んだ節, 渡した節, 閉じた cube, cube の数]
    st: [u64; 6],
    /// 探索役の数
    workers: usize,
}

struct ParJob {
    h: std::thread::JoinHandle<ParRes>,
    /// 写しの時の列の境界 (受け取るときに、後で固定された列を見分ける)
    lo: Vec<f64>,
    up: Vec<f64>,
    stop: std::sync::Arc<std::sync::atomic::AtomicBool>,
    t0: std::time::Instant,
    budget: f64,
    lent: bool,
    /// 試作 `ENOMOTO_MIP_PARHOLD` の `p`: 裏の探索の間は解探しのスレッドを休ませる (受け取りで下ろす)
    _hold: super::fj::ParHold,
    /// 始めた求解の見張りの番号 ([`Guard`])
    gen: u64,
    /// 流しの形 ([`parlcg_stream`]): 受け渡し、始めの主の手間 ([`clk`])、切れの長さ、受け取った切れの数
    stream: Option<std::sync::Arc<ParStream>>,
    clk0: f64,
    slice: f64,
    taken: usize,
}

thread_local! {
    static PAR: RefCell<Option<ParJob>> = const { RefCell::new(None) };
    /// 見張り ([`Guard`]) の通し番号と、今の主の求解の見張りの番号
    static GUARD_GEN: Cell<u64> = const { Cell::new(0) };
    static CUR_GEN: Cell<u64> = const { Cell::new(0) };
}

/// [`parlcg`]: P の探りの後に呼ぶ。条件が合えば裏で並列の LCG を始める
fn par_start(prob: &MipProblem, verbose: bool, stream: bool) {
    let mode = if stream {
        if !parlcg_stream() {
            return;
        }
        'p'
    } else if parlcg('c') {
        'c'
    } else if parlcg('p') {
        'p'
    } else {
        return;
    };
    if !MAIN.with(|m| m.get()) || PAR.with(|c| c.borrow().is_some()) || past_deadline() || prob.n == 0 {
        return;
    }
    let threads = THREADS.load(std::sync::atomic::Ordering::Relaxed);
    if threads < 2 {
        return;
    }
    let snap = ST.with(|c| {
        let g = c.borrow();
        let s = g.as_ref()?;
        if s.n != prob.n || s.st.infeasible || s.closed_opt || s.eng.closed() || s.eng.is_tainted() {
            return None;
        }
        Some((s.valid.clone(), s.sol.clone(), s.last_used, s.obj_dep))
    });
    let Some((valid, sol, last, dep0)) = snap else { return };
    if !(last > 0.0) {
        return;
    }
    let step = prob.objective_step();
    let lim0 = match &sol {
        Some(x) if x.len() == prob.n => match limit_after(prob, step, x) {
            Some(l) => l,
            None => return,
        },
        _ if dep0 => return,
        _ => f64::INFINITY,
    };
    if lim0.is_finite() && (0..prob.n).all(|j| prob.cost[j] == 0.0) {
        return;
    }
    let mut dom = Domain::new(prob);
    if !dom.propagate(prob) {
        return;
    }
    // 探索役の数: `N` と同じ (連鎖があれば 1 本を連鎖に残し、その分を借りる)
    let chain = super::prechain::chain_state();
    // 流しの形の `v`: 連鎖があって暫定解をまだ出していなければ始めない (次の回の終わりにまた見る)
    if stream && !parlcg('u') && chain.is_some_and(|c| c.1 == 0) {
        return;
    }
    // 流しの形: 空いたスレッドは全部 (連鎖からは全部借りる)
    let want = if stream { threads - 1 } else { n_plan(threads, chain.is_some()) };
    let k = match chain {
        None => want,
        Some(_) => super::prechain::lend(want),
    };
    if k == 0 {
        super::prechain::unlend();
        return;
    }
    let epochs = if stream { Vec::new() } else { vec![0.25 * last, 0.25 * last, 0.5 * last, last] };
    let slice = 0.25 * last;
    let budget: f64 = if stream { f64::INFINITY } else { epochs.iter().sum() };
    let sm = stream.then(|| std::sync::Arc::new(ParStream::default()));
    let sm2 = sm.clone();
    let stop = std::sync::Arc::new(std::sync::atomic::AtomicBool::new(false));
    let ctx = super::PresolveStopCtx::capture();
    let p = prob.clone();
    let st2 = stop.clone();
    let w = has('w');
    let q = has('q');
    let h = std::thread::Builder::new()
        .stack_size(256 << 20)
        .spawn(move || {
            let _fin = ParStreamFin(sm2.clone());
            super::PresolveStopCtx::run(&ctx, || par_run(&p, &dom, &valid, sol, lim0, step, k, &epochs, &st2, &ctx, mode, dep0, w, q, sm2.as_deref(), slice))
        })
        .expect("PARLCG: スレッドを作れない");
    if verbose {
        if stream {
            eprintln!("MIP: PARLCG {}: started {k} search engines in the background until the end of the presolve (slices of {slice:.3e} ticks, cutoff {})", if parlcg('u') { 'u' } else { 'v' }, if lim0.is_finite() { format!("{lim0:.6e}") } else { "none".to_string() });
        } else {
            eprintln!("MIP: PARLCG {mode}: started {k} search engines in the background after the presolve probing (budget {budget:.3e} ticks per engine in 4 slices, cutoff {})", if lim0.is_finite() { format!("{lim0:.6e}") } else { "none".to_string() });
        }
    }
    PAR.with(|c| *c.borrow_mut() = Some(ParJob { h, lo: prob.col_lo.clone(), up: prob.col_up.clone(), stop, t0: std::time::Instant::now(), budget, lent: chain.is_some(), _hold: super::fj::ParHold::enter(if super::fj::parhold('p') { k } else { 0 }), gen: CUR_GEN.with(|c| c.get()), stream: sm, clk0: clk(), slice, taken: 0 }));
}

/// 受け取られずに残った並列の LCG を止めて捨てる
pub(crate) fn par_abandon() {
    if let Some(job) = PAR.with(|c| c.borrow_mut().take()) {
        job.stop.store(true, std::sync::atomic::Ordering::Relaxed);
        let _ = job.h.join();
        if job.lent {
            super::prechain::unlend();
        }
    }
}

/// [`parlcg`]: 受け取りの区切り ([`round`] の始め)。裏の仕事が終わるのを待ち、結果を前処理の状態 (`ST`) と問題 `prob` に入れる。
/// 境界を締めたら `Changed`、実行不能を示したら `Infeasible`
fn par_join(prob: &mut MipProblem, verbose: bool) -> Option<Round> {
    if PAR.with(|c| c.borrow().is_none()) {
        return None;
    }
    if PAR.with(|c| c.borrow().as_ref().is_some_and(|j| j.stream.is_some())) {
        return par_stream_take(prob, verbose);
    }
    par_join_inner(prob, verbose, true)
}

/// 流しの形 ([`parlcg_stream`]) の回の始めの受け取り: 主の前処理の手間 (始めからの [`clk`]) ÷ 切れの長さ までの切れの事実を受け取る
/// (裏が遅れていれば待つ)。裏は止めない
fn par_stream_take(prob: &mut MipProblem, verbose: bool) -> Option<Round> {
    let (sm, target, taken, lo, up, t0) = PAR.with(|c| {
        let g = c.borrow();
        let j = g.as_ref()?;
        let sm = j.stream.clone()?;
        let target = if j.slice > 0.0 { ((clk() - j.clk0) / j.slice).floor().max(0.0) as usize } else { 0 };
        Some((sm, target, j.taken, j.lo.clone(), j.up.clone(), j.t0))
    })?;
    if target <= taken {
        return None;
    }
    let tw = std::time::Instant::now();
    let facts: Vec<ParRes> = {
        let mut g = sm.st.lock().ok()?;
        while g.0.len() < target && !g.1 {
            g = sm.cv.wait(g).ok()?;
        }
        let end = target.min(g.0.len());
        if end <= taken {
            return None;
        }
        g.0[taken..end].iter_mut().map(std::mem::take).collect()
    };
    let wait = tw.elapsed().as_secs_f64();
    let n_new = facts.len();
    PAR.with(|c| {
        if let Some(j) = c.borrow_mut().as_mut() {
            j.taken += n_new;
        }
    });
    // 切れの事実をまとめる (解は一番良いもの、数えは最後の切れの通算)
    let mut res = ParRes::default();
    for f in facts {
        res.cls.extend(f.cls);
        res.closed |= f.closed;
        res.closed_dep |= f.closed_dep;
        res.dep0 = f.dep0;
        res.workers = f.workers;
        res.st = f.st;
        if let Some(x) = f.sol {
            if res.sol.as_ref().is_none_or(|y| prob.objective(&x) < prob.objective(y)) {
                res.sol = Some(x);
            }
        }
    }
    let ran = t0.elapsed().as_secs_f64();
    par_apply(prob, res, &lo, &up, verbose, true, 1, wait, ran)
}

fn par_join_inner(prob: &mut MipProblem, verbose: bool, conclude: bool) -> Option<Round> {
    let job = PAR.with(|c| c.borrow_mut().take())?;
    let tw = std::time::Instant::now();
    // 流しの形: 止めの合図を立ててから待つ (予算がない)
    if job.stream.is_some() {
        job.stop.store(true, std::sync::atomic::Ordering::Relaxed);
    }
    let res = job.h.join();
    if job.lent {
        super::prechain::unlend();
    }
    let Ok(res) = res else {
        if verbose {
            eprintln!("MIP: PARLCG: the background search failed; nothing received");
        }
        return None;
    };
    let wait = tw.elapsed().as_secs_f64();
    let ran = job.t0.elapsed().as_secs_f64() - wait;
    // 流しの形の最後 (前処理の終わり): 学んだ節は持ち越しの節にだけ足す
    let kind = if job.stream.is_some() { 2 } else { 0 };
    let _ = job.budget;
    par_apply(prob, res, &job.lo, &job.up, verbose, conclude, kind, wait, ran)
}

/// 並列の LCG の結果 `res` を前処理の状態 (`ST`) と問題 `prob` に入れる。`lo`・`up` は写しの時の列の境界。
/// `kind`: 0 = 学んだ節を主の探索役と持ち越しの溜めに (`p`・`c`)、1 = 事実だけ (流しの形の回の始め: 長さ 1 の節を境界に、閉じた・解)、
/// 2 = 学んだ節を持ち越しの溜めにだけ (流しの形の前処理の終わり)
#[allow(clippy::too_many_arguments)]
fn par_apply(prob: &mut MipProblem, res: ParRes, lo: &[f64], up: &[f64], verbose: bool, conclude: bool, kind: u8, wait: f64, ran: f64) -> Option<Round> {
    let n = prob.n;
    if lo.len() != n {
        if verbose {
            eprintln!("MIP: PARLCG: not received (columns {} at the start, {n} now)", lo.len());
        }
        return None;
    }
    let r = ST.with(|c| {
        let mut g = c.borrow_mut();
        let Some(s) = g.as_mut() else {
            if verbose {
                eprintln!("MIP: PARLCG: not received (no presolve LCG state)");
            }
            return None;
        };
        if s.n != n {
            if verbose {
                eprintln!("MIP: PARLCG: not received (the presolve LCG state has {} columns, the problem {n})", s.n);
            }
            return None;
        }
        // 写しの後に固定された列と、使える列 (整数で、写しの後に固定されていない)
        let usable: Vec<bool> = (0..n).map(|j| prob.is_int[j] && !((lo[j] < up[j] && prob.col_lo[j] >= prob.col_up[j]) || s.gone.get(j).copied().unwrap_or(false))).collect();
        let ok = |c: &[Lit]| c.iter().all(|&(j, _, _)| j < n && usable[j]);
        // 見つけた解: 今の問題で (狭い許容誤差で) 実行可能なときだけ使う。使えなければ、その解の打ち切り値に頼る節も使わない
        let sol_ok = res.sol.as_ref().is_some_and(|x| x.len() == n && prob.is_feasible(x, 1e-9));
        let drop_dep = res.sol.is_some() && !sol_ok;
        let better = |x: &Vec<f64>| s.sol.as_ref().is_none_or(|y| prob.objective(x) < prob.objective(y));
        if verbose {
            eprintln!(
                "MIP: PARLCG: received after waiting {wait:.3}s (the background ran {:.3}s): {} engines, slices {}, conflicts {}, learned {}, shared {}, closed {} (cutoff {}), solution {}{}, cubes {} (closed {})",
                ran,
                res.workers,
                res.st[0],
                res.st[1],
                res.st[2],
                res.st[3],
                res.closed,
                res.closed_dep,
                res.sol.as_ref().map_or("none".to_string(), |x| format!("{:.10e}", prob.objective(x))),
                if drop_dep { " (not feasible in the current problem: the cutoff-dependent results are dropped)" } else { "" },
                res.st[5],
                res.st[4]
            );
        }
        if sol_ok && res.sol.as_ref().is_some_and(better) {
            s.sol = res.sol.clone();
            s.st.sol = true;
        }
        if conclude && res.closed {
            if res.closed_dep || res.dep0 {
                // 一番良い解が最適: 列をその値に固定する (前処理の LCG の回が閉じたときと同じ)
                if !drop_dep {
                    if let Some(x) = s.sol.clone().filter(|x| x.len() == n && prob.is_feasible(x, 1e-9)) {
                        for j in 0..n {
                            prob.col_lo[j] = x[j];
                            prob.col_up[j] = x[j];
                        }
                        s.closed_opt = true;
                        s.st.closed_opt = true;
                        if verbose {
                            eprintln!("MIP: PARLCG: closed: the solution {:.10e} is optimal (no better lattice point); all columns fixed to it", prob.objective(&x));
                        }
                        SUM.with(|m| m.borrow_mut().2 = "optimal@parlcg".to_string());
                        s.lo.clone_from(&prob.col_lo);
                        s.up.clone_from(&prob.col_up);
                        s.edges_len = prob.conflict_edges.len();
                        return Some(Round::Changed);
                    }
                }
            } else if res.sol.is_none() && s.sol.is_none() {
                s.st.infeasible = true;
                if verbose {
                    eprintln!("MIP: PARLCG: the problem is infeasible (closed without a cutoff)");
                }
                SUM.with(|m| m.borrow_mut().2 = "infeasible@parlcg".to_string());
                return Some(Round::Infeasible);
            }
        }
        // 節: 打ち切り値に頼らない長さ 1 は境界に (衝突 {x <= v} なら x >= v + 1、{x >= v} なら x <= v − 1)。全部を主の探索役と持ち越しの溜めに
        let mut kept: Vec<Vec<Lit>> = Vec::new();
        let mut seen: HashSet<u64> = HashSet::new();
        let mut dep_any = false;
        let mut changed = 0usize;
        for (c, dep) in &res.cls {
            // 打ち切り値に頼る節は、その解を前処理の解として渡すとき (`dep_any` で `obj_dep`、[`take_for_solver`] が開始解かを見る) だけ持ち越す
            if !ok(c) || (*dep && drop_dep) || !seen.insert(key(c)) {
                continue;
            }
            if conclude && !*dep && c.len() == 1 {
                let (j, up, v) = c[0];
                if up {
                    if v + 1.0 > prob.col_lo[j] {
                        prob.col_lo[j] = v + 1.0;
                        changed += 1;
                    }
                } else if v - 1.0 < prob.col_up[j] {
                    prob.col_up[j] = v - 1.0;
                    changed += 1;
                }
            }
            dep_any |= *dep;
            kept.push(c.clone());
        }
        if dep_any {
            s.obj_dep = true;
        }
        // 主の探索役の定義域は前の回の問題の行の数で作ってある (受け取りまでに前処理が行を足し・除くと、そのままでは行の番号がずれて落ちる:
        // peg-solitaire-a3・traininstance2 の 4T、analysis/parlcg_20261213 4 節)。回の始めと同じく今の問題の定義域に置き直してから入れる
        // 流しの形 (`kind` 1・2) は主の探索役に入れない。事実だけ (`kind` 1) なら持ち越しの溜めにも入れない
        let mut dm = Domain::new(prob);
        let imported = if kind == 0 && dm.propagate(prob) {
            s.eng.reset_domain(prob, &dm);
            s.eng.import_clauses(prob, &kept)
        } else {
            0
        };
        if kind != 1 {
            s.valid.extend(kept);
        }
        if verbose {
            eprintln!("MIP: PARLCG: {} clauses kept ({imported} new to the main engine), {changed} bounds from units", seen.len());
        }
        if changed > 0 {
            Some(Round::Changed)
        } else {
            None
        }
    });

    r
}

/// cube-and-conquer の分け目 ([`parlcg`] の `c`): 仮定にする 0-1 列を、写しの定義域の伝播の多さで選ぶ (各列を 0・1 に置いて伝播した境界の変化の
/// 数の小さい方が大きい列から)。列の数は cube の数が探索役の数の 2 倍以上になる最小 (d 列で 2^d 個)。両側が矛盾しない列だけ選ぶ
fn par_cubes(p: &MipProblem, dom: &Domain, k: usize) -> Vec<Vec<Lit>> {
    let mut d = dom.clone();
    let base = d.stack_len();
    let mut score: Vec<(usize, usize)> = Vec::new();
    let want_d = (usize::BITS - (2 * k).saturating_sub(1).leading_zeros()) as usize;
    // 調べる列: 自由な 0-1 列 (列の非零の多い順に、候補を全部)
    let mut cand: Vec<usize> = (0..p.n).filter(|&j| p.is_int[j] && d.lo[j] == 0.0 && d.up[j] == 1.0).collect();
    cand.sort_by(|&a, &b| p.cols[b].len().cmp(&p.cols[a].len()).then(a.cmp(&b)));
    for &j in &cand {
        let mut sides = [0usize; 2];
        let mut okb = true;
        for v in 0..2 {
            let mark = d.stack_len();
            d.set_external(false);
            if v == 0 {
                d.tighten_upper(p, j, 0.0);
            } else {
                d.tighten_lower(p, j, 1.0);
            }
            let ok = d.propagate(p);
            sides[v] = d.stack_len() - mark;
            d.backtrack_to(p, mark);
            d.infeasible = false;
            d.conflict = None;
            if !ok {
                okb = false;
            }
        }
        if okb {
            score.push((sides[0].min(sides[1]), j));
        }
    }
    d.backtrack_to(p, base);
    score.sort_by(|a, b| b.0.cmp(&a.0).then(a.1.cmp(&b.1)));
    let cols: Vec<usize> = score.iter().take(want_d).map(|&(_, j)| j).collect();
    if cols.is_empty() {
        return Vec::new();
    }
    // 仮定の文字: x_j = 0 は {x_j <= 0}、x_j = 1 は {x_j >= 1}
    (0..(1usize << cols.len()))
        .map(|m| cols.iter().enumerate().map(|(b, &j)| if (m >> b) & 1 == 1 { (j, true, 1.0) } else { (j, false, 0.0) }).collect())
        .collect()
}

/// 1 つの探索役の 1 切れ: 手間 `el` だけ、打ち切り値 `lim` (解を見つけたら締める) で、仮定 `assum` のもとで回す。
/// 返り値: (学んだ節 (LBD, 打ち切り値に頼るか), 一番良い解, 閉じた (確かめられない葉なし。仮定のもとなら成り立たない仮定の部分集合 core、
/// 空なら仮定なしで閉じた) と頼った打ち切り値, tainted, 衝突)
#[allow(clippy::too_many_arguments, clippy::type_complexity)]
fn par_slice(e: &mut Engine, p: &MipProblem, el: f64, mut lim: f64, step: Option<f64>, obj: &[(usize, f64)], max_len: usize, stop: &std::sync::atomic::AtomicBool, dep0: bool, assum: &[Lit], w: bool, q: bool) -> (Vec<(Vec<Lit>, u32, bool)>, Option<Vec<f64>>, Option<(Vec<Lit>, bool)>, bool, u64) {
    super::lcg::COUNT_OBJ_ROW.with(|c| c.set(true));
    super::lcg::DEPTH_CAP.with(|c| c.set(0));
    let _lx = crate::ticks::lcg_extra_guard(w);
    let t_end = crate::ticks::total() + el;
    let (mut cls, mut best, mut closed, mut conf): (Vec<(Vec<Lit>, u32, bool)>, Option<Vec<f64>>, Option<(Vec<Lit>, bool)>, u64) = (Vec::new(), None, None, 0u64);
    let (mut leaves, mut lp_st, mut lp_secs) = ([0u64; 2], [0u64; 5], 0.0f64);
    let mut leaf = LeafSlot { on: q, ..Default::default() };
    let mut node = NodeSlot::default();
    loop {
        let rest = t_end - crate::ticks::total();
        if !(rest > 0.0) || stop.load(std::sync::atomic::Ordering::Relaxed) || past_deadline() {
            break;
        }
        let objv: &[(usize, f64)] = if lim.is_finite() { obj } else { &[] };
        if lim.is_finite() && obj.is_empty() {
            break;
        }
        let hstop = std::sync::atomic::AtomicBool::new(false);
        e.lin_set_dep(dep0 || lim.is_finite());
        let prm = Params { budget_ticks: rest, deadline: None, max_len, obj: objv, phase: Vec::new(), stop: Some(&hstop), max_restarts: u64::MAX };
        let mut hsol = None;
        let tk = crate::ticks::total();
        let (u, o) = {
            let mut h = PHost { p, sol: &mut hsol, stop: &hstop, lim, leaves: &mut leaves, leaf: &mut leaf, node: &mut node, lp_st: &mut lp_st, lp_secs: &mut lp_secs, tick_end: t_end };
            e.solve_under(p, None, &prm, &mut h, assum)
        };
        conf += o.conflicts;
        let dep = dep0 || lim.is_finite();
        for (i, c) in o.learned.iter().enumerate() {
            cls.push((c.clone(), o.learned_lbd.get(i).copied().unwrap_or(c.len() as u32), dep));
        }
        let tainted = e.is_tainted();
        let no_work = crate::ticks::total() - tk <= 0.0;
        if let Some(x) = hsol {
            if !lim.is_finite() || p.objective(&x) - p.offset <= lim {
                match limit_after(p, step, &x) {
                    Some(l) => lim = l,
                    None => {
                        best = Some(x);
                        break;
                    }
                }
                best = Some(x);
                if no_work {
                    break;
                }
                continue;
            }
            break;
        }
        // 閉じた: 仮定のもとなら成り立たない仮定の部分集合 (core。空なら仮定なしで閉じた)。確かめられない葉を外していないときだけ
        if let Under::Unsat { core, cutoff } = u {
            if o.unknown_leaves == 0 && !tainted {
                closed = Some((core, dep || cutoff.is_some()));
            }
            break;
        }
        if assum.is_empty() && o.end == End::Closed && o.unknown_leaves == 0 && !tainted {
            closed = Some((Vec::new(), dep));
            break;
        }
        if no_work || tainted {
            break;
        }
    }
    (cls, best, closed, e.is_tainted(), conf)
}

/// 並列の LCG の本体 (裏のスレッド)。探索役を作り、切れごとに並べて回して、そろってから渡し合う
#[allow(clippy::too_many_arguments)]
fn par_run(p: &MipProblem, dom: &Domain, valid: &[Vec<Lit>], sol0: Option<Vec<f64>>, lim0: f64, step: Option<f64>, k: usize, epochs: &[f64], stop: &std::sync::atomic::AtomicBool, ctx: &Option<super::PresolveStopCtx>, mode: char, dep0: bool, w: bool, q: bool, stream: Option<&ParStream>, slice: f64) -> ParRes {
    let mut res = ParRes { workers: k, dep0, ..Default::default() };
    let mut engs: Vec<Engine> = (0..k)
        .map(|i| {
            let (ph, unit) = helper_style(p, i);
            let mut e = Engine::new(p, dom, ph, true);
            e.set_dup_who(2);
            e.set_restart_unit(unit);
            e.import_clauses(p, valid);
            e
        })
        .collect();
    // 大域的に正しい節 (tainted な探索役の作り直しに使う)
    let mut clean: Vec<Vec<Lit>> = valid.to_vec();
    let obj: Vec<(usize, f64)> = (0..p.n).filter(|&j| p.cost[j] != 0.0).map(|j| (j, p.cost[j])).collect();
    let max_len = super::solver::conflict_max_len_of(p.nint);
    let mut lim = lim0;
    let mut best: Option<Vec<f64>> = None;
    // `c`: cube の待ち行列 (閉じた cube は除く)。探索役 i は切れごとに次の開いた cube を取る
    let mut cubes: Vec<Vec<Lit>> = if mode == 'c' { par_cubes(p, dom, k) } else { Vec::new() };
    res.st[5] = cubes.len() as u64;
    let mut cube_closed = vec![false; cubes.len()];
    let mut next_cube = 0usize;
    // 閉じた cube の core に打ち切り値に頼るものがあったか (切れをまたいで)
    let mut any_core_dep = false;
    // 流しの形 ([`parlcg_stream`]) では止めの合図まで同じ長さの切れを続ける
    let mut ei = 0usize;
    loop {
        let el = match stream {
            Some(_) => slice,
            None => match epochs.get(ei) {
                Some(&e) => e,
                None => break,
            },
        };
        ei += 1;
        if stop.load(std::sync::atomic::Ordering::Relaxed) || past_deadline() {
            break;
        }
        // 各探索役の仮定 (`c`: 開いた cube を順に割り当てる。開いた cube がなければ仮定なし)
        let assign: Vec<Option<usize>> = (0..k)
            .map(|_| {
                if cubes.is_empty() {
                    return None;
                }
                let open: Vec<usize> = (0..cubes.len()).filter(|&c| !cube_closed[c]).collect();
                if open.is_empty() {
                    return None;
                }
                let c = open[next_cube % open.len()];
                next_cube += 1;
                Some(c)
            })
            .collect();
        let lim_e = lim;
        let outs: Vec<_> = std::thread::scope(|sc| {
            let hs: Vec<_> = engs
                .iter_mut()
                .zip(assign.iter())
                .map(|(e, a)| {
                    let (obj, cubes) = (&obj, &cubes);
                    let a = *a;
                    std::thread::Builder::new()
                        .stack_size(256 << 20)
                        .spawn_scoped(sc, move || {
                            super::PresolveStopCtx::run(ctx, || {
                                let assum: &[Lit] = a.map_or(&[], |c| &cubes[c]);
                                par_slice(e, p, el, lim_e, step, obj, max_len, stop, dep0, assum, w, q)
                            })
                        })
                        .expect("PARLCG: スレッドを作れない")
                })
                .collect();
            hs.into_iter().map(|h| h.join().expect("PARLCG: 探索役が落ちた")).collect()
        });
        res.st[0] += 1;
        let mut shares: Vec<Vec<Vec<Lit>>> = Vec::new();
        let mut tainted: Vec<bool> = Vec::new();
        let mut cores: Vec<(Vec<Lit>, bool)> = Vec::new();
        // 流しの形: この切れの事実 (打ち切り値に頼らない長さ 1 の衝突)
        let mut units: Vec<Vec<Lit>> = Vec::new();
        for (cls, sol, closed, t, conf) in outs.into_iter() {
            res.st[1] += conf;
            res.st[2] += cls.len() as u64;
            // tainted な探索役 (確かめられない葉を外した) の節は渡さず、主にも返さない (安全側)
            if t {
                shares.push(Vec::new());
            } else {
                let (cl, lbd): (Vec<Vec<Lit>>, Vec<u32>) = cls.iter().map(|(c, b, _)| (c.clone(), *b)).unzip();
                shares.push(lbd_better_half(&cl, &lbd));
                for (c, _, dep) in cls {
                    if stream.is_some() && c.len() == 1 && !dep {
                        units.push(c.clone());
                    }
                    clean.push(c.clone());
                    res.cls.push((c, dep));
                }
            }
            if let Some(x) = sol {
                if best.as_ref().is_none_or(|y| p.objective(&x) < p.objective(y)) {
                    best = Some(x);
                }
            }
            tainted.push(t);
            match closed.filter(|_| !t) {
                // 仮定なしで閉じた: 空間全体が閉じた
                Some((core, dep)) if core.is_empty() => {
                    res.closed = true;
                    res.closed_dep |= dep;
                }
                // 仮定のもとで閉じた: core (仮定の部分集合、同時に成り立たない) は大域の衝突 (¬a1 ∨ ¬a2 ∨ …)
                Some((core, dep)) => {
                    res.cls.push((core.clone(), dep));
                    clean.push(core.clone());
                    cores.push((core, dep));
                }
                None => {}
            }
        }
        // core を含む cube (core の文字を全部持つ cube) を閉じる (列の順に)
        for (core, _) in &cores {
            for (c, cube) in cubes.iter().enumerate() {
                if !cube_closed[c] && core.iter().all(|l| cube.iter().any(|m| m.0 == l.0 && m.1 == l.1 && m.2.to_bits() == l.2.to_bits())) {
                    cube_closed[c] = true;
                    res.st[4] += 1;
                }
            }
        }
        any_core_dep |= cores.iter().any(|c| c.1);
        let cores_dep = any_core_dep;
        // 全部の cube が閉じた: 空間全体が閉じた
        if !cubes.is_empty() && cube_closed.iter().all(|&c| c) {
            res.closed = true;
            res.closed_dep |= dep0 || cores_dep || best.is_some();
        }
        // 流しの形: この切れの事実を渡す (閉じた結論と、始めの解より良い一番良い解も)
        if let Some(sm) = stream {
            let sol = best.clone().filter(|x| sol0.as_ref().is_none_or(|y| p.objective(x) < p.objective(y)));
            let f = ParRes { cls: units.into_iter().map(|c| (c, false)).collect(), closed: res.closed, closed_dep: res.closed_dep, sol, dep0, st: res.st, workers: k };
            if let Ok(mut g) = sm.st.lock() {
                g.0.push(f);
            }
            sm.cv.notify_all();
        }
        if res.closed {
            break;
        }
        // 打ち切り値をそろえる (一番良い解から)
        if let Some(x) = &best {
            match limit_after(p, step, x) {
                Some(l) => lim = lim.min(l),
                None => break,
            }
        }
        // 渡し合い: 各探索役に、ほかの探索役の LBD の良い半分を (列の順に)。tainted な探索役は大域的に正しい節だけの溜めに作り直す
        for i in 0..k {
            if tainted[i] {
                engs[i].reset_pool(p, &clean);
                continue;
            }
            let give: Vec<Vec<Lit>> = shares.iter().enumerate().filter(|&(j, _)| j != i).flat_map(|(_, s)| s.iter().cloned()).collect();
            res.st[3] += engs[i].import_clauses(p, &give) as u64;
        }
        // 閉じた cube の core (仮定の部分集合の衝突、cube の否定より強い) は全部の探索役に
        if mode == 'c' {
            let closed_c: Vec<Vec<Lit>> = cores.iter().map(|c| c.0.clone()).collect();
            for e in engs.iter_mut() {
                e.import_clauses(p, &closed_c);
            }
            // 閉じた cube は待ち行列から外す
            let keep: Vec<usize> = (0..cubes.len()).filter(|&c| !cube_closed[c]).collect();
            cubes = keep.iter().map(|&c| cubes[c].clone()).collect();
            cube_closed = vec![false; cubes.len()];
            if cubes.is_empty() {
                res.closed = true;
                res.closed_dep |= dep0 || cores_dep || best.is_some();
                break;
            }
        }
    }
    if let Some(x) = best {
        if sol0.as_ref().is_none_or(|y| p.objective(&x) < p.objective(y)) {
            res.sol = Some(x);
        }
    }
    res
}
