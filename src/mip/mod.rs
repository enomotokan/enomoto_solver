//! 整数変数を含むモデルのための分枝限定法 (計画は `docs/branch_and_cut_plan.md`)。
//!
//! - [`lp`]・[`lp_api`]: LP の基底・結果の型と、分枝限定法が LP に求める操作 (実装は `simplex::mip_lp::TwoStageLp`)。
//! - [`problem`]: 最小化形の問題データ。
//! - [`domain`]: 変数の定義域、変更の記録と巻き戻し、制約伝播。
//! - [`queue`]: 未処理ノードの待ち行列。
//! - [`pseudocost`]: pseudocost と分枝スコア。
//! - [`solver`]: 探索の本体 (reliability 分岐、plunge、暫定解による枝刈り)。

#[macro_use]
pub(crate) mod rmcut;
mod orbdir;
pub(crate) mod dropmap;
mod dualagg;
pub(crate) mod finaldrop;
pub(crate) mod clqstr;
pub(crate) mod viagg;
/// 分枝切除法の LP とやり取りする型 (基底・結果・打ち切り条件)。
pub(crate) mod lp;
pub(crate) mod idxset;
pub(crate) mod rootcpu;
pub(crate) mod carrydiag;
// 診断 `ENOMOTO_MIP_DIAG_ROOTCUTS` (analysis/proofcmp_20261222 の 8.4 節、道筋は変えない)
pub(crate) mod rootcutdiag;
// 試作 `ENOMOTO_MIP_FACTOR` (既定オフ、analysis/factor_20261202): 共通部分のくくり出し
pub(crate) mod factor;
// 前処理の限界の効率の記録 (くくり出しの打ち切りの比べ先、analysis/factor_20261202・analysis/longpre_20261202 と共有)
pub(crate) mod premarg;
pub(crate) mod prbord;
pub(crate) mod lrncut;
pub(crate) mod lpconf;
pub(crate) mod lpcut;
// 試作 `ENOMOTO_MIP_PRELCG` (既定は切、analysis/prelcg_20261206): 前処理の回の区切りで全体の LCG を回し、前処理と教え合う
pub(crate) mod prelcg;
pub(crate) mod rowprobe;
pub(crate) mod liftspp;
// 試作 `ENOMOTO_MIP_SCCEQ` (強連結成分による同値の代入、analysis/scceq_20261207)
pub(crate) mod scceq;
// `ENOMOTO_MIP_PAIRROW` (連続列の部分が同じ行の引き算、analysis/pairrow_20261225)
pub(crate) mod pairrow;
pub(crate) mod intbin;
pub(crate) mod balcut;
pub(crate) mod mtz;
pub(crate) mod formup;
pub(crate) mod vallink;
mod zerocol;
pub(crate) mod psplit;
pub(crate) mod eqact;
pub(crate) mod grpact;
pub(crate) mod eqlit;
pub(crate) mod symbrk;
pub(crate) mod symkeep;
mod rowidxchk;
pub(crate) mod rowsym;
pub(crate) mod clrsym;
// 試作 `ENOMOTO_MIP_ROWFOLD` (行だけの色分けで畳んで対称な形の解を作る、analysis/rowfold_20261211)
pub(crate) mod rowfold;
mod sumfold;
pub(crate) mod sumcut;
pub(crate) mod impcut;
pub(crate) mod rlt;
// 診断 `ENOMOTO_MIP_PACKCUT_LOG` (analysis/binpackcut_20261229、既定では使わない)
pub(crate) mod packcut;
pub(crate) mod enumrel;
/// `ENOMOTO_MIP_ZEROSIDE`: 暫定解がない間、目的を 0 にした根の問題を横で解いて最初の解を渡す
pub(crate) mod zeroside;
pub(crate) mod structype;
pub(crate) mod carry;
pub(crate) mod rcrow;
pub(crate) mod brrow;
pub(crate) mod regprobe;
/// 試作 `ENOMOTO_MIP_REGPROBE` の `l`: 条件つきの下界の溜め
pub(crate) mod condlb;
/// `ENOMOTO_MIP_FOLD` (既定): 色の細分化で MIP を畳む。
pub(crate) mod fold;
/// 完全単模の判定 (fold と implint_tu で共通)。
pub(crate) mod tu;
pub(crate) mod network;
pub(crate) mod tubr;
pub(crate) mod reflsym;
pub(crate) mod lp_api;
pub(crate) mod problem;
#[cfg(test)]
mod leaktest;
pub(crate) mod domain;
pub(crate) mod conflict_pool;
pub(crate) mod logic;
pub(crate) mod lcg;
pub(crate) mod clause_simp;
pub(crate) mod lcgthread;
pub(crate) mod lcglparm;
pub(crate) mod lcgprimal;
pub(crate) mod lockfill;
pub(crate) mod proprepair;
pub(crate) mod clauselen;
pub(crate) mod lcgwaste;
pub(crate) mod cutrow;
// 診断 `ENOMOTO_MIP_DEBUG_PACKLCG` (analysis/packlcg_20261229、既定では使わない)
pub(crate) mod packlcg;
pub(crate) mod leafrow;
pub(crate) mod submipbank;
pub(crate) mod rowdeg;
// 知識の有効の範囲の印と数え (段 0・段 0b、analysis/knowstore_20261208)
pub(crate) mod knowscope;
pub(crate) mod cutconf;
pub(crate) mod queue;
mod nodecap_diag;
pub(crate) mod nodeprof;
/// 試作 `ENOMOTO_MIP_CWM`: 衝突の重みの倍率を部分木ごとに割り振って対で比べる。
pub(crate) mod cwm;
pub(crate) mod replay;
pub(crate) mod pseudocost;
pub(crate) mod solver;
pub(crate) mod solvestate;
pub(crate) mod lbboard;
pub(crate) mod corerole;
pub(crate) mod core2;
pub(crate) mod fj;
pub(crate) mod localmip;
pub(crate) mod lsunify;
pub(crate) mod fjeject;
pub(crate) mod fjsub;
mod fjstall;
mod heurbal;
mod heuristics;
pub(crate) mod origchk;
pub(crate) mod outcome_pre;
mod t1primal;
mod hybrid;
mod plunge;
mod sideflow;
pub(crate) mod fjlcg;
pub(crate) mod gapalloc;
mod subb;
mod alns_cp;
/// 試作 `ENOMOTO_MIP_POOLBACK` (根のループで選ばれずプールに残った、破られたカットを LP に戻す)
pub(crate) mod poolback;
pub(crate) mod dyncount;
pub(crate) mod dyncount_branch;
pub(crate) mod rankdiag;
pub(crate) mod rmb5;
pub(crate) mod dyncount_cuts;
pub(crate) mod dyncount_lp;
pub(crate) mod dyncount_pre;
pub(crate) mod poolcount;
mod qlpshadow;
mod s3shadow;
mod sblpp;
mod lcgnbr;
mod vblift;
mod lazyprobe;
mod binpack;
pub(crate) mod blocklns;
pub(crate) mod sympre;
mod sympre0;
pub(crate) mod heur_subfix;
pub(crate) mod condrev;
pub(crate) mod heur_scip;
pub(crate) mod rootlp3;
pub(crate) mod xolazy;
pub(crate) mod heur_ipm;
pub(crate) mod heur_shift;
pub(crate) mod symmetry;
pub(crate) mod symdyn;
pub(crate) mod overrun;
pub(crate) mod cuts;
pub(crate) mod separation;
pub(crate) mod snfmodk;
pub(crate) mod lassoagg;
pub(crate) mod zerohalf;
pub(crate) mod hnf;
pub(crate) mod hnflat;
pub(crate) mod latk;
mod formstage;
mod ibagg;
mod ibyld;
pub(crate) mod hnfcut;
pub(crate) mod cutclq;
pub(crate) mod lcgclq;
pub(crate) mod hnfsubst;
pub(crate) mod implint_tu;
pub(crate) mod implint_scale;
pub(crate) mod cmirdelta;
pub(crate) mod genmemo;
pub(crate) mod linlearn;
pub(crate) mod listmap;
pub(crate) mod cutdom;
pub(crate) mod vbmat;
pub(crate) mod linpre;
pub(crate) mod seplearn;
pub(crate) mod sepalloc;
pub(crate) mod tabstage;
pub(crate) mod tabstr;
pub(crate) mod treedepth;
pub(crate) mod treeedge;
pub(crate) mod adapt;
pub(crate) mod rlppu;
pub(crate) mod lcgzero;
pub(crate) mod proprow;
// 試作 `ENOMOTO_MIP_PROPB` (既定は切): 書き換える前の行・符号のそろう組み合わせの行を伝播専用の行として木と LCG に足す
pub(crate) mod propb;
pub(crate) mod trgain;
pub(crate) mod cutmix;
pub(crate) mod mcf;
mod hidnet;
pub(crate) mod clique;
pub(crate) mod alldiff;
pub(crate) mod cycrule;
pub(crate) mod compsplit;
pub(crate) mod subcompact;
pub(crate) mod vbclq;
pub(crate) mod objclq;
pub(crate) mod objub;
pub(crate) mod sms;
pub(crate) mod dfprobe;
pub(crate) mod lscut;
pub(crate) mod pretime;
pub(crate) mod tkscan;
pub(crate) mod tpre;
pub(crate) mod plsb;
pub(crate) mod prechain;
pub(crate) mod rootstop;
mod propagg;
pub(crate) mod rcstrong;
pub(crate) mod intprobe;
pub(crate) mod dualstack;
pub(crate) mod fixmore;
pub(crate) mod objagg;
pub(crate) mod propcut;
pub(crate) mod lpbox;
pub(crate) mod pentier;
mod utry;

use crate::solver::solve_lp;
use crate::types::{ConstraintRow, LpOptions, MipSettings, MipSummary, Objective, RootSolver, SolveResult, Status, VarType, VariableData};
use problem::MipProblem;
use solver::{MipParams, MipStatus};

/// 時間で決める上限 (根のカットのループ・探り) に使う時計 [秒]: このスレッドが使った CPU 時間 (Linux)。ほかの
/// プロセスに CPU を取られている間は進まないので、マシンの負荷で打ち切りの位置が変わりにくい (nw04: 負荷で根のカットの
/// 1 ラウンドが 1.9 -> 4.0 秒になり、時間の上限で 2 ラウンドで止まって根で閉じず 9 -> 17 秒)。Linux 以外と
/// `ENOMOTO_MIP_WALL_CAPS` では経過時間。差だけを使う。
/// `ENOMOTO_MIP_GR_AUTO` (試作、inv/gfrsplit-20261021): 一般整数 (0-1 でない整数) の列がある問題だけで
/// 一般整数の列への含意の implied bound カット (全体で使う試作 `ENOMOTO_MIP_IMPLBD_GENINT` は 2026-11-18 に削除) と `ENOMOTO_T_MIP_CUT_LP_RETRY=4` を働かせる。一般整数がなければ G はカットを増やさない
/// (プロービングで 0-1 の相手の含意を集めなくなるだけ) が、R はカットを入れた LP の時間の上限を延ばして根の経路を変える
/// (neos-960392 (全部 0-1) では根の RENS が解を出すかが根のカットの経路で決まり、gfr では 4 回とも -2 だった)。
/// `=2` なら一般整数がある問題では根の面の頂点の分離も止める (`ENOMOTO_MIP_FACE_SEP=off` と同じ。mzzv42z・roll3000 は
/// G+R に F がないと根が崩れる)
/// 2026-10-21 から既定で `=2` 相当 (`ENOMOTO_T_MIP_GR_AUTO_MIN_FRAC` 0.01 と合わせて、計測 QP・QC の 4 組で解けた数 +7、
/// SGM は 8 つ中 6 つ良い)。`ENOMOTO_MIP_NO_GR_AUTO` で使わない
/// `ENOMOTO_MIP_DLSTRICT` (analysis/overrun_20261202 の 5・7 節、2026-12-02 から既定 `1`、`0`・`off` で前の形): 求解の期限の後に回っていた段に、期限の確かめを足す。
/// 値の文字で部品を選ぶ (`1` = `epwf` 全部)。新しい閾値はない。期限の前の動きは変えない。
/// `e` = 分枝限定法の LP の求解の入口 ([`crate::simplex::mip_lp::TwoStageLp::solve`]) で、`SolveLimits` の期限を過ぎていれば用意 (基底の分解・
/// 作業領域) をせずに `TimeLimit` を返す、`p` = 強分枝の子の LP の束 (PARSB) で期限を過ぎたら子の LP を写さずに打ち切る (結果のない子は逐次の強分枝の道)、
/// `w` = 期限を過ぎていれば木の従のスレッドを始めない、`f` = 1 スレッドの根の FJ の時間の上限を期限までの残りで切る
/// 2026-12-03 から `1` = `epwfsz` (analysis/overrun_20261202 の 11 節、square47 の 1T・60 秒が 64.9 秒で返っていた)。`epwf` で前の既定:
/// `s` = 前処理の期限 ([`presolve_stop`]) を過ぎたら、前処理の後半の任意の段 (遅い疎化 (中でも見る)・DUALEQ の late・HNFPRE・ROWCLEAN・
/// [`build_prestruct`]) を飛ばし、その時点の問題で続ける、`z` = 外側の求解で残りの時間が 0 の求解 ([`solver::solve`]) は、開始解がなければ
/// LP・錠・FJ を作らずに時間切れ (解なし) を返す
/// 2026-12-08 から `1` = `epwfszjl` (analysis/ticksdl_20261208、親 HEAD5 の依頼「重い段で時間の上限を見る」)。`epwfsz` で前の既定:
/// `j` = FJ のスレッド全体を求解の期限の下で回す ([`crate::cancel::with_deadline`]。Local-MIP の研磨の LP などがスレッドの期限で止まる)、
/// `l` = LCG のスレッド ([`lcgthread`]) も同じく求解の期限の下で回す
pub(crate) fn dlstrict(c: char) -> bool {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| env_def!("ENOMOTO_MIP_DLSTRICT", "1").map(|v| if v == "1" { "epwfszjl".to_string() } else { v.to_string() }).unwrap_or_default()).contains(c)
}

/// `ENOMOTO_MIP_DLSTRICT` の `s`: 外側の求解の前処理で期限を過ぎたか (過ぎたら前処理の後半の任意の段を飛ばす)
fn late_skip(params: &MipParams) -> bool {
    dlstrict('s') && !params.submip && presolve_stop()
}

/// 試作 `ENOMOTO_MIP_LCG1` (既定オフ、analysis/lcg_20261202 の段 1): LCG の探索役の土台。値の文字で部品を選ぶ (新しい閾値はない)。
/// - `o`: 目的の伝播で締めた境界に理由 (目的の行と打ち切り値) を付け、衝突解析で遡れるようにする (今は葉)
/// - `i`: 含意表 (クリークの含意) の伝播で締めた 0-1 列に理由を付ける (今は決定 `-1` に見えて段の区切りになる)。解析では、
///   締める前に成り立っていた相手の文字 1 つで説明する
/// - `r`: 局所の被約費用固定に理由 (ノードの LP の双対から作る証明の行) を付ける
/// - `k`: リテラルの衝突を再スタート (前処理からのやり直し) を越えて持ち越す
/// - `w`: リテラルの衝突の伝播を 2 watched literal にする、`b`: 衝突に LBD を持たせ、捨てるときに使う
/// - `l`: 0-1 の列だけの行のうち節・高々 1 つと同値なものを論理の制約として持ち ([`logic`])、ノードの伝播に足す (理由は元の行)
pub(crate) fn lcg1(c: char) -> bool {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| env_str!("ENOMOTO_MIP_LCG1").map(|v| if v == "1" { "oirkwbl".to_string() } else { v.to_string() }).unwrap_or_default()).contains(c)
}

/// `ENOMOTO_MIP_LCGTBL` (2026-12-06 から既定で使う、`0`・`off` で前の形。利用者の判断、analysis/lcg_20261202 34 節): LCG の探索役 ([`lcg`]) が写しの始めまで戻す
/// (再スタート・仮定つきの呼び出しの前後・節の取り込み・段の数え違いの安全網) ときに、理由の表を空にする。表の行を指すのは始めより上の
/// 記録だけ (始めを決めるときに表を空にしている) なので、戻した後は 1 本も指されない。今までは、決定がないときに切り詰める長さを
/// 「今の長さ」としていたため、根の段で積んだ理由の行が消えずに溜まり続けた (rocI-4-11 1T で 60 秒に 1.9 億本・14.7 GB、MEMCAP で打ち切り)。
/// 探索の道筋は変えない (行の番号の振り直しだけ)
pub(crate) fn lcgtbl() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| !matches!(env_str!("ENOMOTO_MIP_LCGTBL"), Some("0") | Some("off")))
}

/// 試作 `ENOMOTO_MIP_LCGX` (既定オフ、analysis/lcg_20261202 12 節): LCG の探索役 ([`lcg`]) に Exact の案 c・e を定数なしの形で入れる。
/// 値の文字 (`1` = `ce`):
/// - `c`: 学んだ節の削除を、再スタートごとに順位 (使われた回数 + 1) / LBD の悪い半分を捨てる形にする ([`conflict_pool::LitConflictPool::reduce_rank`])
/// - `e`: 衝突解析で作る節を最小化する (自己包摂、[`domain::Domain`] の `minimize`)
pub(crate) fn lcgx(c: char) -> bool {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| env_str!("ENOMOTO_MIP_LCGX").map(|v| if v == "1" { "ce".to_string() } else { v.to_string() }).unwrap_or_default()).contains(c)
}

/// 試作 `ENOMOTO_MIP_LCGPRIMAL` (既定は切、analysis/lcgprimal_20261211): 暫定解がまだない間、LCG の探索役を解探しの役にする。文字:
/// - `p` (腕 1): 打ち切り値がない間、LCG は一番長い矛盾までの記録の値を覚えて再スタートのたびに phase をそれに戻し (target phase、
///   [`super::lcg::Engine::set_primal`])、phase の初めは LP 解 (根の LP があればその値)。「矛盾なく決めきれた整数列の割合の最大」の伸びを
///   LCG の成果に足す (1 スレッドの取り分 `LCGBANK` の LCG の腕、複数スレッドの `LCGTHREAD` の役の比べ)。最初の解が出たら今の形に戻る
/// - `b` (腕 2)・`c` (腕 3、`b` より優先): 暫定解がない間、LCG の 1 回を「FJ の違反の最も少ない割り当てを仮定にして LCG で解き、矛盾したら
///   核の仮定だけ外す」形 ([`lcgprimal::Ar`]) にする。`c` は仮定を RINS・RENS (LP 解があるとき)・crossover (ないとき) の型で選び、
///   仮定の下の伝播で締めた境界で次の FJ を回す (FJ と LCG の交互)
/// - `n` (`b`・`c` と使う): 仮定にする列を、違反の行の近く (違反の行の列と行を共にする列) に絞る
/// - `r` (腕 4、RUINLM): 暫定解がある間、LCG の 1 回を「暫定解の一部を壊して Local-MIP で直し、直せなければ壊していない列を仮定にした
///   打ち切り値の下の LCG で近傍を解く」形 ([`lcgprimal::Ruin`]) にするかを、今の LCG の探索と成果 ÷ 秒で選ぶ ([`lcgprimal::Pick`]。
///   1 スレッドは `LCGBANK` の LCG の腕の中、複数スレッドは `LCGTHREAD` の LCG の役の中。今の LCG を置き換えない)。近傍に良い解が
///   ないことの証明 (核) と学んだ節は出どころ「heur」(`RUINLM`) で木に渡す
/// - `a` (`r` と使う、Gzxc の案): 腕 4 の壊し方に BLOCKLNS の塊の軸 A (事象の塊)・B (資源の成分) を足す ([`blocklns::Blocks::grow`])
/// - `o` (`r` と使う、利用者の案): 腕 4 で直した解の整数列を固め、連続列の LP を元の目的で解いて研磨する ([`polish_in_problem`])。
///   研磨するかは、研磨の成果 ÷ 手間と回の全体の成果 ÷ 手間を Thompson 抽出で比べて決める。連続列のない問題では回さない
pub(crate) fn lcgprimal(c: char) -> bool {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| env_str!("ENOMOTO_MIP_LCGPRIMAL").filter(|v| *v != "0" && *v != "off").unwrap_or("").to_string()).contains(c)
}

/// 試作 `ENOMOTO_MIP_LPLCG` (既定は切、analysis/lockfill_20261213、親 HEAD5 の依頼の (2)): 根の LP の値が証明に効かない問題で、LCG を優先する。
/// - 根の LP の中 (ROOTLCG l): 暫定解があり目的が整数値 (刻みあり) なら、LP の合間の LCG の取り分を 1 にする (LCG は LP と同じ秒まで)。
/// - 根の LP の後 (カットの前): 根の LP の値が刈りの上限に届かない (切り上げても暫定解 − 刻みより下) なら、全体の探索役を、この求解でここまでに
///   使った手間を予算として回す。閉じれば根を閉じる (カット・発見法・木を省く)。
/// chromaticindex1024-7 1T: 根の LP 約 5 秒の値 3 は暫定解 4 の証明に効かず、証明は LCG (約 3400 衝突) だけでついていた
pub(crate) fn lplcg() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_LPLCG").is_some_and(|v| v != "0" && v != "off"))
}

/// 試作 `ENOMOTO_MIP_LCGPHASE` (既定オフ、analysis/lcg_20261202 18 節): LCG の探索役の好む値 (phase) の出所。
/// - `l`: LP 解を丸めた値 (暫定解でなく)。HYBRID の `g` の腕では、引くたびに今の LP 解で置き直す。下界が最適値に届いていて暫定解だけが
///   遠い問題 (supportcase18: 下界 48、暫定解 50) で、暫定解のまわりでなく LP 解のまわりを探す
pub(crate) fn lcgphase(c: char) -> bool {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| env_str!("ENOMOTO_MIP_LCGPHASE").unwrap_or_default().to_string()).contains(c)
}

/// 試作 `ENOMOTO_MIP_DIVENOGOOD` (既定オフ、analysis/divenogood_20261202): ダイビングで行き詰まったときの衝突を衝突のプールに入れ、木と後の
/// ダイビングで使う。値の文字で部品を選ぶ (`1` = `cfp`)。`c`: 伝播の矛盾から衝突解析 (1-UIP) をして入れる。`f`: LP の実行不能から実行不能の証明
/// (Farkas) を作り、そこから衝突解析をして入れる。`p`: ダイビングの伝播で衝突のプールも伝播する (後のダイビングが同じ失敗を避ける)
pub(crate) fn divenogood(c: char) -> bool {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| env_str!("ENOMOTO_MIP_DIVENOGOOD").filter(|v| *v != "0").map(|v| if v == "1" { "cfp".to_string() } else { v.to_string() }).unwrap_or_default()).contains(c)
}

/// `ENOMOTO_MIP_LSBOOST` (2026-12-04 から既定 `o`、candp2_20261203。2026-12-04 (2 回目) から 2026-12-05 まで既定 `od`、analysis/lsboost_20261202 の 13〜15 節。2026-12-05 から既定 `o` に戻す (`d` で krka・fhnw-binpack4-48 が後退、analysis/regress_20261205/krka_binpack48.md)。`0`・`off` で切る、`od` で 12-04 の既定): FJ・Local-MIP・FP の中身の強化。値の文字で部品を選ぶ (`1` = `rbdqfgv`)。
/// 新しい閾値は置かない。どれもスレッドごとの乱数・手数だけで決まり、スレッドの数に依らない。
/// `r` = Local-MIP の再出発を、重みを残したまま違反の最良点 (チェックポイント) へ戻すやり方と、今の全部やり直しの交互にする (cuOpt の escape)、
/// `b` = Local-MIP の手の比べの同点を robust bonus (行の余裕が許容誤差を超えて「しっかり満たす」行になるかの重み付きの数) で崩す、
/// `d` = Local-MIP の重みを上げるとき、DDFW の寄付 (上げた分を、同じ列でつながる満たされた行で重みの最も大きい 1 本から引く。下限 1)、
/// `q` = Local-MIP の全部やり直しを暫定解から始めるときも、暫定解がないときと同じく整数列を乱数で崩す (CP-SAT の fj_restart の perturb)、
/// `f` = Feasibility Pump が循環しても終わらず、その丸めの点から FJ2・Local-MIP (やり直しの判断まで) を回し、だめなら整数列を乱数で崩して続ける、
/// `v` = FJ2 で解がまだないまま最後の改善からの手間の上限に着いたら、全体の手間の上限まで、違反の行の数が最も少なかった点へ戻り、
/// 違反の残った行ごとに 1 列を乱数で置き直し、重みは残して続ける (崩す量は違反の残った行の数で決まる)、
/// `g` = 主の暫定解 (RENS・RINS などの解も含む全体の最良) を FJ・Local-MIP の混ぜる形 ([`heuristics::fj_lmip_mix`]) の Local-MIP へ渡し、
/// Local-MIP の最良より良ければそこから続ける (以後のやり直しもその解から。analysis/survey_20261202 の案 2)、
/// `k` = Local-MIP で、違反した強制の等式 (0-1 列だけ、右辺 0、Σ a x = c y の形で負の係数は y だけ) が y = 1 で x が足りないとき、
/// y と 1 の x をまとめて 0 にする手を候補に足す (highschool1-aigio の違反の多くがこの形。`1` には入れない)、
/// `n` = FJ・Local-MIP の混ぜる形 ([`heuristics::fj_lmip_mix`]) の Local-MIP で連鎖の手を使わない (highschool1-aigio では連鎖の手の探索が
/// Local-MIP の時間の 6〜7 割を使い、切ると手の数が 8 倍、違反の最少が 139 → 87 行。`1` には入れない)、
/// `o` = FJ2 の目的の項を費用の絶対値の平均 (非零の費用で) で割って数える (NuPBO の目的の正規化。analysis/pbls_20261202 の 6・7 節)、
/// `w` = FJ2 の行の重み (初期値と増分) を 1 / 行の係数の絶対値の平均にする (行の違反を係数の平均で割って数えるのと同じ。NuPBO の制約の正規化)、
/// `a` = FJ2 で手のスコアが同じなら、最後に動かしてから長い変数を選ぶ (NuPBO の同点の崩し)、
/// `x` = HYBRID の局所探索の腕 ([`t1primal`] の Mix) の FJ2 を、0-1 だけの問題では全体の手間の上限で止めない (改善が止まるか腕の秒まで回す。腕の秒は Thompson の取り分)、
/// (`h` = 連鎖の手を印付きの密な配列で行う形は、2026-12-02 に既定 `ENOMOTO_MIP_CHAIN_FAST` になった。`h` の文字は今は何もしない)
pub(crate) fn lsboost(c: char) -> bool {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| env_def!("ENOMOTO_MIP_LSBOOST", "o").map(|v| if v == "1" { "rbdqfgv".to_string() } else { v.to_string() }).unwrap_or_default()).contains(c)
}

/// 試作 `ENOMOTO_MIP_LEARN2` (既定は切、analysis/learn2_20261205): 木の衝突のプールに入った長さ 2 の 0-1 の節 (自前・取り込み・LCG の節。
/// LCGSYM の写した節は除く) を、構造の表に入れる。どれも大域的に (打ち切り値より良い解で) 成り立つ節。値の文字:
/// - `r`: 再スタートで、学んだ節を衝突の組 ([`problem::MipProblem::conflict_edges`]) として新しい問題に渡す
///   (再スタートの後の前処理のプロービング・クリークの拡張・支配の固定・クリークのカットの表が使う)
/// - `e`: 再スタートで、衝突の組 (前処理の分と学んだ分) のうち「x ∨ y」と「¬x ∨ ¬y」がそろう組から x + y = 1、
///   「¬x ∨ y」と「x ∨ ¬y」がそろう組から x = y の等式の行を新しい問題に足す (前処理の 2 項の等式の消去が列を代入で消す)
/// - `p`: 求解の始めに、問題の衝突の組を木の定義域の含意の表 ([`domain::Domain::add_implications`]) に入れる (表を使う伝播)
/// - `t`: 木の中で、学んだ節をすぐ定義域の含意の表に足し、学んだ節が前の 2 倍になるたびにクリークのカットの表を学んだ節も入れて作り直す
pub(crate) fn learn2(c: char) -> bool {
    env_str!("ENOMOTO_MIP_LEARN2").is_some_and(|v| v != "0" && v != "off" && v.contains(c))
}

/// `ENOMOTO_MIP_EFFFIX` の既定 (全部の文字)。[`efffix`] を見ること
const EFFFIX_ALL: &str = "cprkmetdjv";

/// `ENOMOTO_MIP_EFFFIX` (2026-12-04 から既定で全部、analysis/effaudit_20261204/root.md の 8 節。`0`・`off` で前の形): 前処理と根の、
/// 結果を変えずに (同じ道筋のまま) 速くする直し。値の文字で部品を選ぶ (`1` = 全部)。どれも前の形と同じ値を同じ順で返す:
/// `c` = 衝突グラフ ([`clique::CliqueGraph`]) の隣接を HashSet でなく Vec に積み、最後に並べ替えて重複を除く、
/// `p` = プロービングの 1 回の試しの後始末 (両分岐で締まる境界・同値な組・implied bound の集め) の (列, 側) の表を、HashMap でなく
/// 密な配列と世代印で持つ (`ProbeBook`。並べた鍵の順は dethash の HashMap と同じ。dethash が切なら前の形)
/// `r` = 根のカットの選び方の比べ (`ENOMOTO_MIP_CUTSEL_PROBE`) で、k ラウンドの比べを 1 ラウンドの比べの終わりの状態から続ける
/// (1 ラウンド目を両側とも 2 回回さない。手間で数えるときだけ。手間・本数・クリークの行の数はやり直したときと同じ量を足す)
/// `k` = 根のカットの 1 本の集約行の候補から最良を残すとき (`keep_best`)、目的係数のノルムを毎回 O(n) で計らず、求解器を作るときに 1 度だけ計る
/// `m` = CMIR の補変数化の向きの反転の評価 (最大 50 回) で、整数の項の a / δ の切り捨てと端数を先に計り、反転した項だけ計り直す (同じ式・同じ足す順)
/// `e` = 1 本の行の分離 (`generate_cuts`) で、拡張被覆に CMIR のために置き換えた項を渡す (同じ行・右辺の置き換えをやり直さない)
/// `t` = 最適面の頂点での表の行の照合のハッシュ (診断 `ENOMOTO_MIP_DEBUG_FACE` と試作 `ENOMOTO_MIP_FACE_TAB_SKIP` にしか使わない) を、そのどちらかのときだけ計る
/// `d` = 支配した 0-1 の固定 ([`dominated_binary_fixings`]) で、同じ列の固定を入れた問題を丸ごと写さず境界だけ写す、列が行の番号の順なら写さず借りる、
/// 文字の上限 1 が行から導けるか (`implied_up`) を文字ごとに覚える
/// `j` = FJ2 の手 ([`fj`] の `do_move`) で、行の重みと行の今と前の左辺の点数を係数ごとに計り直さず、行ごとに 1 度だけ計る
/// `v` = 対称性の置換の確かめ ([`symmetry`] の `verify`) を、置換が動かす列とそれに触れる行だけで行う (全部の行のハッシュの多重集合の比べと同じ判定)
pub(crate) fn efffix(c: char) -> bool {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    if EFFFIX_OLD.with(|o| o.get()) {
        return false;
    }
    V.get_or_init(|| match std::env::var("ENOMOTO_MIP_EFFFIX") {
        Ok(v) if v == "0" || v == "off" => String::new(),
        Ok(v) if v == "1" => EFFFIX_ALL.to_string(),
        Ok(v) => v,
        Err(_) => EFFFIX_ALL.to_string(),
    })
    .contains(c)
}

/// 診断 `ENOMOTO_MIP_EFFFIX_CHECK` (既定オフ): [`efffix`] の部品で、前の形と新しい形の両方を計算して比べる (違えば `EFFFIX_CHECK <文字> differ ...` を
/// 標準エラーに出す。比べた回数は 1・2・4・8… 回目に `EFFFIX_CHECK <文字> same n` で出す)。部品が切 (前の形) なら比べない
pub(crate) fn efffix_check() -> bool {
    env_str!("ENOMOTO_MIP_EFFFIX_CHECK").is_some_and(|v| v != "0")
}

thread_local! {
    /// [`efffix_old`] の中 (このスレッドでは [`efffix`] を全部切にする)
    static EFFFIX_OLD: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// [`efffix_check`] 用: `f` をこのスレッドで前の形 ([`efffix`] が全部切) で計る
pub(crate) fn efffix_old<T>(f: impl FnOnce() -> T) -> T {
    let prev = EFFFIX_OLD.with(|o| o.replace(true));
    let r = f();
    EFFFIX_OLD.with(|o| o.set(prev));
    r
}

static EFFFIX_CNT: [std::sync::atomic::AtomicU64; 26] = [const { std::sync::atomic::AtomicU64::new(0) }; 26];

/// [`efffix_check`] の比べの結果を記録する (`same` が偽なら `what` を出す)
pub(crate) fn efffix_report(c: char, same: bool, what: &dyn Fn() -> String) {
    if !same {
        eprintln!("EFFFIX_CHECK {c} differ {}", what());
        return;
    }
    let k = (c as u8).wrapping_sub(b'a') as usize % 26;
    let n = EFFFIX_CNT[k].fetch_add(1, std::sync::atomic::Ordering::Relaxed) + 1;
    if n.is_power_of_two() {
        eprintln!("EFFFIX_CHECK {c} same {n}");
    }
}

pub(crate) fn gr_auto() -> bool {
    env_str!("ENOMOTO_MIP_GR_AUTO").is_some() || env_str!("ENOMOTO_MIP_NO_GR_AUTO").is_none()
}

/// [`gr_auto`] で根の面の頂点の分離も止めるか (`ENOMOTO_MIP_GR_AUTO=2`、既定。`ENOMOTO_MIP_GR_AUTO` に 2 以外を与えると止めない)
pub(crate) fn gr_auto_face_off() -> bool {
    match env_str!("ENOMOTO_MIP_GR_AUTO") {
        Some(v) => v == "2",
        None => env_str!("ENOMOTO_MIP_NO_GR_AUTO").is_none(),
    }
}

/// この問題で G (一般整数の含意の implied bound カット) を働かせるか ([`gr_auto`] で一般整数があるとき)
/// `ENOMOTO_T_MIP_GR_AUTO_MIN_FRAC` (既定 0.01): 一般整数の列が固定されていない列のこの割合に満たない問題では働かせない。
/// nursesched-sprint02 (一般整数 20 / 10250 列) では根の頂点が変わって根のヒューリスティクスが外れ (71、既定は 59)、再スタートで
/// 固まる列が 7000 本前後 -> 1382 本になり時間切れになる回がある。mzzv42z は 235 / 11717 列 (2.0%)
pub(crate) fn implbd_genint_for(is_int: &[bool], lo: &[f64], up: &[f64]) -> bool {
    if !gr_auto() {
        return false;
    }
    let ngen = (0..is_int.len()).filter(|&k| is_int[k] && lo[k] < up[k] && !(lo[k] >= 0.0 && up[k] <= 1.0)).count();
    let nfree = (0..is_int.len()).filter(|&k| lo[k] < up[k]).count();
    ngen > 0 && (rmb5::on('q') || ngen as f64 >= tunable!("ENOMOTO_T_MIP_GR_AUTO_MIN_FRAC", 0.01, f64) * nfree as f64)
}

/// `ENOMOTO_MIP_GR_RESTART` (試作、inv/mzzv42z-r4-20261021、既定では使わない): 一般整数のある問題 ([`implbd_genint_for`] が真、
/// 既定の P3 と同じ条件) だけで、再スタートと根の扱いを変える ((1) と (3)。(2) は `=readd` のときだけ)。
/// (1) `ENOMOTO_MIP_RESTART_REF` (再スタート前の暫定解を参照解として残す・打ち切り値に届かない解を暫定解にしない・下界を報告する)、
/// (2) `ENOMOTO_MIP_RESTART_CUTS_READD` (再スタート前に効いていたカットを問題の行にせず、根の LP の前にカットの行として足す)、
/// (3) `ENOMOTO_MIP_BG_CUTS_REHEUR=rins` (背景のカットで置き換えた根の LP の解で、丸めと RINS をもう一度回す)。
/// mzzv42z (4 スレッド・60 秒) では、根の RENS が固定率 0.35〜0.43 に崩れる回 (根のカットの 1 ラウンド目の LP が時間の上限に
/// 当たって根のカットが 1〜2 ラウンドで止まる回) でも背景のカットの後の RINS で -20400 台が出て、再スタートで暫定解を
/// 捨てて根の LP を解き直す (6〜19 秒) のをやめる (analysis/mzzv42z_r4_20261021.md)
/// 再スタートで持ち込むカットの扱いの修正 (既定で使う。`ENOMOTO_MIP_NO_RESTART_CUTS_FIX` で使わない)。(1) 前の求解が readd と
/// 決めたら新しい求解でも根の LP の前にカットの行として戻す (以前はカットプールに入るだけで、exp-1-500-5-5 では根の LP が毎周
/// 2.87e4 から作り直していた)、(2) プールの経路のカットは、大域的に固定された列を代入してから持ち込む (以前は前処理で固定された
/// 列を含むカットを捨てていて、p200x1188c では持ち込んだ 67 本が全部捨てられていた)。
/// 手元 16 スレッド・60 秒 ([`restart_cuts_subst`] と合わせて): exp-1-500-5-5 10.4 -> 4.3 秒、p200x1188c 3.0 -> 2.5 秒
/// (analysis/restart_cuts_fix_20261028.md)
pub(crate) fn restart_cuts_fix() -> bool {
    env_str!("ENOMOTO_MIP_NO_RESTART_CUTS_FIX").is_none()
}

/// `ENOMOTO_MIP_RESTART_CUTS_ROWS` (試作、既定では使わない。以前の `ENOMOTO_MIP_RESTART_CUTS_FIX` の修正 3): 再スタートで新たに
/// 固定される整数列が多い (`ENOMOTO_T_MIP_RESTART_CUTS_ROWS_FRAC`) ときは readd でも問題の行として持ち込む。前処理がカットの行の
/// 列を消せなくなり、p200x1188c では前処理後 266 行 -> 947 行になって遅くなりうる (手元 16 スレッドで 3.4 -> 4.8 秒の回)。
/// [`restart_cuts_subst`] で写せば要らない
pub(crate) fn restart_cuts_rows() -> bool {
    env_str!("ENOMOTO_MIP_RESTART_CUTS_ROWS").is_some()
}

/// `ENOMOTO_MIP_RESTART_HCM_KEEP` (試作): 再スタート前の求解が HiGHS 流のカット管理を自動で選んでいたら、再スタート後の求解でも
/// 最初から使う ([`RESTART_HCM`])。以前は新しい求解でその判定が立たず、exp-1-500-5-5 では 1 回目の再スタートだけが readd の
/// 経路で、2 回目からはカットを問題の行として持ち込み (行が 550 -> 893)、木のカットの扱いも既定に戻っていた
pub(crate) fn restart_hcm_keep() -> bool {
    env_str!("ENOMOTO_MIP_RESTART_HCM_KEEP").is_some()
}

/// 再スタートのカットを代入で写す (既定で使う。`ENOMOTO_MIP_NO_RESTART_CUTS_SUBST` で使わない): 再スタート前のカットを前処理後の
/// 空間に写すとき、前処理で消された列を含むカットを捨てずに、後処理の手順を代入して写す ([`map_restart_cut_subst`])。
/// p200x1188c は再スタートの前処理が列を別の列で置き換える (代入 47 手) ので、持ち込んだ 61〜67 本が全部捨てられていた (今は全部写す)
pub(crate) fn restart_cuts_subst() -> bool {
    env_str!("ENOMOTO_MIP_NO_RESTART_CUTS_SUBST").is_none()
}

/// `ENOMOTO_MIP_MERGEMAP` (既定で使う。`=0` で前の形): 平行列・双子の併合で残した列は、番号はそのままで値の意味が和に変わる。併合の前に作った
/// カット ([`map_restart_row`])・前処理の LCG の節 ([`prelcg::note_merged`]) を写すとき、この変化を見て、写せないものを捨てる
pub(crate) fn mergemap() -> bool {
    env_def!("ENOMOTO_MIP_MERGEMAP", "1").is_some()
}

/// 再スタート前のカット `c x <= r` (前処理前の空間) を、前処理後の問題 `prob` の列だけのカットに写す。尺度 (`x = d x'`) を
/// 掛けた後、後処理の手順をログの順に代入する (後処理は逆順に当てるので、前の手順の式に出てくる列は後の手順で決まる):
/// 代入 (`Sub`) は線形の式で置き換え、平行列の併合は `x_kept + s x_var` の形 (消した列の係数が残した列の係数の `s` 倍) の
/// ときだけ残した列に移す。強制列と、形の合わない平行列を含むカットは捨てる。最後に前処理後の問題で固定された列を右辺に移す
fn map_restart_cut_subst(c: &[(usize, f64)], r: f64, p: &MipProblem, prob: &MipProblem, post: &[crate::presolve::PostsolveStep], d: &[f64]) -> Option<(Vec<(usize, f64)>, f64)> {
    map_restart_row(c, r, p, prob, post, d).filter(|(out, _)| !out.is_empty())
}

/// [`map_restart_cut_subst`] の中身。写すと項が残らない行も `Some` (空の行) で返す (試作 `ENOMOTO_MIP_MCFCARRY` は空になった節点の行を
/// 「品種がその節点を通らない」として扱う)。写せない (代入できない列を含む・右辺が有限でない) ときだけ None
///
/// 2026-12-25 までは、残した列だけを含むカットをそのまま通していた (和の値に対するカットになり、正しい解を切りうる)
fn map_restart_row(c: &[(usize, f64)], r: f64, p: &MipProblem, prob: &MipProblem, post: &[crate::presolve::PostsolveStep], d: &[f64]) -> Option<(Vec<(usize, f64)>, f64)> {
    use crate::presolve::PostsolveStep;
    let mut coef: crate::fixhash::HashMap<usize, f64> = crate::fixhash::HashMap::default();
    for &(j, v) in c {
        if j >= p.n {
            return None;
        }
        *coef.entry(j).or_insert(0.0) += v * d.get(j).copied().unwrap_or(1.0);
    }
    let mut rhs = r;
    for step in post {
        match step {
            PostsolveStep::Sub(s) => {
                let Some(a) = coef.remove(&s.var).filter(|&a| a != 0.0) else { continue };
                let f = a / s.coeff;
                rhs -= f * s.rhs;
                for &(k, v) in &s.terms {
                    *coef.entry(k).or_insert(0.0) -= f * v;
                }
            }
            PostsolveStep::ParallelCol(s) => {
                let av = coef.get(&s.var).copied().unwrap_or(0.0);
                let ak = coef.get(&s.kept).copied().unwrap_or(0.0);
                // 残した列だけを含むカットも、形が合わない (残した列の値は和 `x_kept + s x_var` に変わる) ので捨てる
                if av == 0.0 && (ak == 0.0 || !mergemap()) {
                    continue;
                }
                if (av - s.s * ak).abs() > 1e-9 * (1.0 + av.abs()) {
                    return None;
                }
                coef.remove(&s.var);
            }
            PostsolveStep::Forcing(fc) => {
                if coef.get(&fc.var).is_some_and(|&a| a != 0.0) {
                    return None;
                }
            }
            PostsolveStep::Slack(sc) => {
                if coef.get(&sc.var).is_some_and(|&a| a != 0.0) {
                    return None;
                }
            }
        }
    }
    let mut out: Vec<(usize, f64)> = Vec::new();
    for (j, a) in hm_entries(&coef) {
        if a.abs() <= 1e-12 {
            continue;
        }
        if prob.col_lo[j] < prob.col_up[j] {
            out.push((j, a));
        } else {
            rhs -= a * prob.col_lo[j];
        }
    }
    if !rhs.is_finite() {
        return None;
    }
    out.sort_unstable_by_key(|&(j, _)| j);
    Some((out, rhs))
}

/// 根の被約費用の早めの記録 (既定で使う。`ENOMOTO_MIP_NO_EARLY_REDCOST` で使わない): 根のヒューリスティクスの前 (根のカットの後) と
/// 背景のカットで LP を置き換えた後にも根の被約費用を記録して固定する。以前は根のヒューリスティクスと背景のカットの後にしか
/// 記録しなかったので、根の途中で見つかった解 (FJ・Local-MIP・ヒューリスティクス) で被約費用による固定が進まなかった
pub(crate) fn early_redcost_on() -> bool {
    env_str!("ENOMOTO_MIP_NO_EARLY_REDCOST").is_none()
}

/// 早めの再スタート (既定で使う。`ENOMOTO_MIP_NO_EARLY_RESTART` で使わない): 根のヒューリスティクスで暫定解が良くなり、
/// 新たに固定された整数列が根の始めに自由だった整数列の `ENOMOTO_T_MIP_RESTART_FIRST_FAC` (0.01) 以上なら、残りの根の
/// ヒューリスティクスを飛ばして再スタートする。[`early_redcost_on`] と組んで効く (固定が根の途中で進むため)。
/// 負けている 21 問 (16 スレッド・60 秒・2 回): 解けた回数 35 -> 37、SGM 21.99 -> 20.89 秒
/// (p200x1188c 6.5 -> 3.4 秒、h80x6320d 52 -> 43 秒、exp-1-500-5-5 15.4 -> 12.6 秒、swath1 23.5 -> 31.1 秒)
pub(crate) fn early_restart_on() -> bool {
    env_str!("ENOMOTO_MIP_NO_EARLY_RESTART").is_none()
}

pub(crate) fn gr_restart_for(p: &MipProblem) -> bool {
    env_def!("ENOMOTO_MIP_GR_RESTART", "1").is_some() && implbd_genint_for(&p.is_int, &p.col_lo, &p.col_up)
}

/// [`gr_restart_for`] で (2) `ENOMOTO_MIP_RESTART_CUTS_READD` も使うか (`ENOMOTO_MIP_GR_RESTART=readd` のときだけ。
/// カットを問題の行にしないと再スタート後の根のカットが弱くなる問題がある: mik-250-20-75-4 は -53829 -> -53948、7.4〜7.9 秒 -> 9.5〜10.5 秒。
/// mzzv42z では (2) がなくても再スタート後 12〜13 秒で木に入る (あれば 8〜12 秒))
pub(crate) fn gr_restart_readd_for(p: &MipProblem) -> bool {
    env_def!("ENOMOTO_MIP_GR_RESTART", "1") == Some("readd") && gr_restart_for(p)
}

/// [`gr_restart_for`] で、2 回目以降の再スタートの割合の分母を根の始めに自由だった整数列の数にするか
/// (`ENOMOTO_MIP_RESTART_FRAC_FREE` と同じ。`ENOMOTO_MIP_GR_RESTART=ff` のときだけ)。HiGHS の `percentageInactiveIntegers` は
/// 再スタート後の (前処理で縮んだ) 問題の整数列に対する割合なので、最適解を得た後に 2〜4 回再スタートし、そのたびに根のカットで
/// 下界を上げる (mzzv42z: -20811 -> -20683 -> -20640 -> 1 ノードで証明)。分母が全部の整数列 (11717 本) だと、こちらは再スタート後に
/// 新たに固定した 287〜304 列が閾値 (293) に届かず 2 回目の再スタートが起きない (analysis/mzzcmp_20261023.md)
pub(crate) fn gr_restart_ff_for(p: &MipProblem) -> bool {
    env_def!("ENOMOTO_MIP_GR_RESTART", "1") == Some("ff") && gr_restart_for(p)
}

/// 再スタート前の暫定解を参照解として残すか ([`gr_restart_for`] の (1)。全体で使う試作 `ENOMOTO_MIP_RESTART_REF` は 2026-11-18 に削除)

/// 診断 `ENOMOTO_MIP_RSTINC_DIAG` (analysis/restartinc_20261222): 再スタート前の暫定解 `x` (前処理の後の空間に写したもの) が前処理の
/// 後の問題 `q` のどこで外れたかを出す。境界の外の列 (固定された列とそれ以外)・整数でない整数列・外れた行の数と、最大の外れ、
/// 目的値と打ち切り値
pub(crate) fn rstinc_diag(q: &MipProblem, x: &[f64], cutoff: f64, at: &str) {
    let tol = 1e-6;
    let (mut nb_fixed, mut nb_free, mut nint, mut nrow) = (0usize, 0usize, 0usize, 0usize);
    let (mut mb, mut mr) = (0.0f64, 0.0f64);
    let mut ex: Vec<String> = Vec::new();
    for j in 0..q.n {
        let v = x[j];
        let d = (q.col_lo[j] - v).max(v - q.col_up[j]);
        if d > tol + 1e-9 * q.col_lo[j].abs().max(q.col_up[j].abs()).min(1e30) {
            if q.col_lo[j] == q.col_up[j] {
                nb_fixed += 1;
            } else {
                nb_free += 1;
            }
            mb = mb.max(d);
            if ex.len() < 5 {
                ex.push(format!("col {j} x {v:.6} in [{:.6}, {:.6}] int {}", q.col_lo[j], q.col_up[j], q.is_int[j]));
            }
        }
        if q.is_int[j] && (v - v.round()).abs() > tol {
            nint += 1;
        }
    }
    for i in 0..q.m {
        let act: f64 = q.rows[i].iter().map(|&(j, a)| a * x[j]).sum();
        let d = (q.row_lo[i] - act).max(act - q.row_up[i]);
        if d > tol + 1e-9 * q.row_lo[i].abs().max(q.row_up[i].abs()).min(1e30) {
            nrow += 1;
            mr = mr.max(d);
            if ex.len() < 8 {
                ex.push(format!("row {i} act {act:.6} in [{:.6}, {:.6}] len {}", q.row_lo[i], q.row_up[i], q.rows[i].len()));
            }
        }
    }
    eprintln!(
        "MIP: RSTINC_DIAG {at}: objective {:.10e} cutoff {cutoff:.10e}; out of bounds: fixed columns {nb_fixed}, other columns {nb_free} (max {mb:.3e}); non-integral {nint}; violated rows {nrow} of {} (max {mr:.3e}); {}",
        q.objective(x),
        q.m,
        ex.join("; ")
    );
}

pub(crate) fn restart_ref_for(p: &MipProblem) -> bool {
    gr_restart_for(p)
}

/// 試作 `ENOMOTO_MIP_TIMEDEP` = 文字の並び (既定では使わない、analysis/timedep_20261114.md): 経過時間で決めていた分かれ道・量を
/// 手間 (LP の反復・入れ替えの数・ラウンド数・触った非零の数) で決める。時間の上限は安全網として大きくして残す。
/// - `m`: 多点分離 (MPSEP `o`) の最適面の上の移動を、入れ替えの数の上限 max(`ENOMOTO_T_MIP_TIMEDEP_MPSEP_P0` (既定 16、初版は 125),
///   `ENOMOTO_T_MIP_TIMEDEP_MPSEP_C` (既定 0、初版は 0.03) x 根の LP の反復) で止める (時間は `ENOMOTO_T_MIP_TIMEDEP_MPSEP_SAFE` 秒 (既定 1) の安全網)
/// - `p`: 根のカットのループの第 2 段階の上限を、手間 (カットの LP の反復 / 根の LP の反復 + 0.05 x ラウンド数) で第 1 段階の
///   `ENOMOTO_T_MIP_CUT_PHASE2_TIME_MULT` 倍 (最低 `ENOMOTO_T_MIP_TIMEDEP_PHASE2_MIN` (既定 1)) にする (時間は 10 倍の安全網)
/// - `l`: 根の局所探索を、触った非零の数 `ENOMOTO_T_MIP_TIMEDEP_LS_RATE` (既定 1.5e8) x 今の時間の枠の秒 で止める (時間は 10 倍の安全網)
/// - `r`: 根の LP (基底のない求解) の同時実行の勝ち手を、二段解法の反復の上限 (`ENOMOTO_T_MIP_TIMEDEP_RACE_C` (既定 1) x (行 + 列)) 以内に
///   結論が出たかで決める (出なければ内点法 + クロスオーバーの頂点。simplex/mip_lp.rs の `solve_race_ext`)
/// - `c`: カット選びの比べ (CUTSEL_PROBE) の伸びの速さ・合計の予算を手間で数える (予算 `ENOMOTO_T_MIP_TIMEDEP_PROBE_WORK` (既定 5) 回分の根の LP)
/// - `w`: 根のカットのループの上限 (CPU 時間で全体の 0.1 倍) を手間 (`ENOMOTO_T_MIP_CUT_WORK_CAP` の形、既定 12。時間は 2 倍の安全網) にする
/// - `n`: 木の大近傍探索の予算を木の LP の反復の割合で数え、1 回のサブ MIP を LP の反復の上限で止める
/// - `N` (`n` と一緒に): 木の大近傍探索のサブ MIP の時間の上限を残り時間によらず `submip_time_max` (既定 6 秒) にする
/// - `e`: 木の中の再スタートのガード (`TREEEFF` の `r`) の木の秒・根の秒を LP の反復で数える
/// - `t`: 木の中の分離をするか・続けるか (`tree_sep_budget_ok`) を秒でなく LP の反復で比べる
/// - `y`: 前処理の対称性の探り (`ENOMOTO_MIP_SYMPRE=probe`) を手間の上限だけで止める (時間は 10 倍の安全網)
/// - `b`: 割合で決める量 (時間の上限 x 割合) の基準を、前処理・再スタートの後の残り時間でなく元の時間の上限にする ([`solver::MipParams::frac_tl`])
/// - `u`: 外側の求解のサブ MIP (根の RENS・RINS など。木の大近傍探索は `n`) を時間でなく LP の反復の上限で止める (時間は 10 倍の安全網。
///   `heuristics::Solver::submip_iter_cap_u`、係数 `ENOMOTO_T_MIP_TIMEDEP_SUBMIP_C` 既定 5)
/// 試作 `ENOMOTO_MIP_TICKS` (既定では使わない。analysis/timedep_20261114.md の 11 節): 秒の代わりに手間の単位 ([`crate::ticks`]、
/// 当てはめた重みで 1 手間 ≒ 1 ns) で、時間の規則と同じ式で決める。文字:
/// - `t`: 木の分離の予算 (`tree_sep_budget_ok`・`node_cut_adapt_due`・`nca_lp_budget_ok`)
/// - `n`: 木の大近傍探索の予算と 1 回の上限 (サブ MIP は手間の期限で止める)
/// - `w`: [`cap_clock`] (スレッドの CPU 時間) を手間の秒にする (根のカットのループ・CUTSEL_PROBE・局所探索など)
/// - `u`: 外側の求解のサブ MIP (根の RENS など) を時間の規則と同じ量の手間の期限で止める
/// - `m`: MPSEP の最適面の移動を入れ替えの数 (`ENOMOTO_T_MIP_TIMEDEP_MPSEP_P0`、既定 16) で止める (時間は 1 秒の安全網。TIMEDEP の `m` と同じ)
/// - `c`: CUTSEL_PROBE の比べの経過・打ち切り・LP の上限を手間の秒にする
/// - `f`: 前処理の早い FJ・Local-MIP (1 本のとき) の全体の上限と Local-MIP の 1 切れを手間で数える
/// - `l`: 局所探索の時間の上限を同じ量の手間の上限にする
/// - `s`: 手間の期限の中のサブ MIP の中で作るサブ MIP (入れ子) の時間の上限を、壁時計の残りでなく手間の残りから同じ式で決め、手間の期限で止める
///   (時間の上限は 10 倍の安全網)
/// - `h`: LP の重い求解の判定 (`ENOMOTO_MIP_LPSCALE` の `h`: 尺度なしの求解が `ENOMOTO_T_MIP_LPSCALE_HEAVY_SECS` (1) 秒以上なら尺度をかけた双子に
///   切り替え、以後に作る LP も双子を持つ) を、その求解の手間で決める
/// - `k`: ノードの分離の時間の割合の判定のうち `t` の外のもの (HiGHS 流のカット管理のノードの分離・TREESEP2・FC の分離) を手間で比べる
/// - `r`: 根の LP の同時解き (`solve_race_ext`) の勝ち手を、先に終わった方でなく二段解法の反復の上限で決める (TIMEDEP の `r` と同じ)
/// - `j`: FJ・Local-MIP のスレッド (4 スレッドの根) の時計を手間にし (FJ と Local-MIP の取り分・切れ・上限。上限は元の時間の上限から)、
///   主とは手間の門 ([`crate::ticks::Gate`]) で受け渡す: 主は受け渡し箱を見る所でスレッドが許された手間に着くまで待って読み、
///   前に許してからの主のスレッドの手間を次に許す。主の暫定解の有無はスレッドに伝えない。LMBOOST は使わない
/// 試作 `ENOMOTO_MIP_DETHASH` (既定では使わない。analysis/timedep_20261114.md の 12 節): 結果に効く `HashMap` の走査を鍵の順にする
/// (既定の `RandomState` はプロセスごとに種が変わり、走査順で implied bound カットの順・同値の組の順・足し合わせの順が変わる)。
///
/// **cand1118 (2026-11-16、analysis/treeclose_20261114.md 9.51 節) で既定にした: 値 `1`。`0`・`off` で 0.1.7 までの動き (使わない)。**
pub(crate) fn dethash() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| std::env::var("ENOMOTO_MIP_DETHASH").map_or(true, |v| !v.is_empty() && v != "0" && v != "off"))
}

/// 0.5^n の表 (n = 0..=HALF_POW_N)。`0.5f64.powi(n)` と同じ値 (2 の冪なので 0.5 を掛けていくだけで丸めは起きず、2^-1074 より小さい所は
/// どちらも 0。単体の試験 `half_pow_matches_powi` で全部の n をビットで比べる)。
const HALF_POW_N: usize = 2048;
static HALF_POW: [f64; HALF_POW_N + 1] = {
    let mut t = [0.0f64; HALF_POW_N + 1];
    let mut x = 1.0f64;
    let mut i = 0;
    while i <= HALF_POW_N {
        t[i] = x;
        x *= 0.5;
        i += 1;
    }
    t
};

/// `0.5f64.powi(n)` と同じ値を表から引く (HOTSPOT 2026-12-11、analysis/hotspot_20261211/README.md の候補 1)。指数が変数の `powi` は
/// LLVM が `__powidf2` (指数の桁ごとのループ) の呼び出しにし、待ち行列の重み Σ 0.5^深さ をノードごとに足す所 (pk1 で時間の 15%) が重かった。
/// 表の外 (負・2048 より大きい) は `powi` のまま
#[inline]
pub(crate) fn half_pow(n: i32) -> f64 {
    if (0..=HALF_POW_N as i32).contains(&n) { HALF_POW[n as usize] } else { 0.5f64.powi(n) }
}

/// `m` の組を取り出す ([`dethash`] なら鍵の順に並べる。そうでなければ今までと同じ走査順)。
pub(crate) fn hm_entries<K: Ord + Copy + std::hash::Hash + Eq, V: Copy, S: std::hash::BuildHasher>(m: &std::collections::HashMap<K, V, S>) -> Vec<(K, V)> {
    let mut v: Vec<(K, V)> = m.iter().map(|(k, x)| (*k, *x)).collect();
    if dethash() {
        v.sort_by(|a, b| a.0.cmp(&b.0));
    }
    v
}

///
/// **cand1118 (2026-11-16、analysis/treeclose_20261114.md 9.51 節) で既定にした: 値 `ntwumcflshk`。`0`・`off` で 0.1.7 までの動き (使わない)。**
pub(crate) fn ticks_on(c: char) -> bool {
    env_def!("ENOMOTO_MIP_TICKS", "ntwumcflshk").is_some_and(|v| v.contains(c))
}

/// 試作 `ENOMOTO_MIP_PCL` の文字 (既定では使わない、analysis/disj_20261119.md の 11 節): `a` 打ち切った強分岐の子の値を下限の観測に・
/// lookahead に数えない、`b` 観測のない列の費用を似た列で埋める、`c` 信頼性をばらつきで決める、`d` 解き直した後の上がり幅を観測にする
pub(crate) fn pcl(c: char) -> bool {
    env_str!("ENOMOTO_MIP_PCL").is_some_and(|v| v.contains(c))
}

/// 試作 `ENOMOTO_MIP_ROOTSB` の文字の並び (既定では使わない、`Solver::select_branch_inner`、analysis/disj_20261119.md の 9 節)
pub(crate) fn rootsb_flags() -> Option<&'static str> {
    env_str!("ENOMOTO_MIP_ROOTSB").filter(|v| !v.is_empty() && *v != "0")
}

/// `ENOMOTO_MIP_TIMEDEP` の文字 (analysis/timedep_20261114.md)。既定 `b` (割合で決める量の基準を元の時間上限にする。2026-11-21 に
/// `ENOMOTO_MIP_DET1T=onil` と組で既定化、analysis/det1t_20261120。`=0` で以前の形。ほかの文字を指定すると `b` は外れるので、続けて使うなら `bw` のように足す)
pub(crate) fn timedep(c: char) -> bool {
    env_def!("ENOMOTO_MIP_TIMEDEP", "b").is_some_and(|v| v.contains(c))
}

/// このスレッドの本当の CPU 時間 (秒、Linux 以外は経過時間)。[`cap_clock`] と違い、`ENOMOTO_MIP_TICKS` の `w` でも手間にしない (診断用)
pub(crate) fn real_thread_cpu() -> f64 {
    #[cfg(target_os = "linux")]
    {
        #[repr(C)]
        struct Timespec {
            tv_sec: i64,
            tv_nsec: i64,
        }
        extern "C" {
            fn clock_gettime(clk: i32, tp: *mut Timespec) -> i32;
        }
        let mut ts = Timespec { tv_sec: 0, tv_nsec: 0 };
        // SAFETY: `ts` は有効な書き込み先で、clock_gettime はそこに書くだけ
        if unsafe { clock_gettime(3, &mut ts) } == 0 {
            return ts.tv_sec as f64 + ts.tv_nsec as f64 * 1e-9;
        }
    }
    static EPOCH: std::sync::OnceLock<std::time::Instant> = std::sync::OnceLock::new();
    EPOCH.get_or_init(std::time::Instant::now).elapsed().as_secs_f64()
}

thread_local! {
    /// 診断 [`wc_mark`]: 前の印の (本当の CPU 秒, 手間の合計, 部分ごとの手間)
    static WC_LAST: std::cell::Cell<Option<(f64, f64, [u64; crate::ticks::NK])>> = const { std::cell::Cell::new(None) };
}

/// 診断 `ENOMOTO_MIP_WORKCOUNT_DIAG` (analysis/workcount_20261125、解き方は変えない): 前の印からの本当の CPU 時間の増えと、手間 (重み付き、秒) の増えを
/// `WCDIAG` の行に出す。手間の数えていない処理を、印の間の比 (CPU / 手間) で探す
pub(crate) fn wc_mark(label: &str, submip: bool) {
    if env_str!("ENOMOTO_MIP_WORKCOUNT_DIAG").is_none() {
        return;
    }
    let (c, t, r) = (real_thread_cpu(), crate::ticks::total() * 1e-9, crate::ticks::raw());
    if let Some((c0, t0, r0)) = WC_LAST.with(|w| w.get()) {
        let parts: Vec<String> = (0..crate::ticks::NK).filter(|&k| r[k] != r0[k]).map(|k| format!("{} {}", crate::ticks::NAMES[k], r[k].wrapping_sub(r0[k]))).collect();
        eprintln!("WCDIAG {}{label}: cpu {:.3} ticks {:.3} ratio {:.2} | {}", if submip { "sub " } else { "" }, c - c0, t - t0, (c - c0) / (t - t0).max(1e-9), parts.join(" "));
    }
    WC_LAST.with(|w| w.set(Some((c, t, r))));
}

pub(crate) fn cap_clock() -> f64 {
    // 試作 `ENOMOTO_MIP_TICKS` の `w`: このスレッドの CPU 時間の代わりに手間の単位 ([`crate::ticks`]、1 手間 ≒ 1 ns) の秒を返す
    // (根のカットのループ・CUTSEL_PROBE・局所探索などの CPU 時間の上限がまとめて手間になる)
    // 試作 `ENOMOTO_MIP_SUMCUT` の子も手間で数える (走るたびに同じにするため)
    if ticks_on('w') || sumcut::lossless() {
        return crate::ticks::total() * 1e-9;
    }
    #[cfg(target_os = "linux")]
    {
        if env_str!("ENOMOTO_MIP_WALL_CAPS").is_none() {
            #[repr(C)]
            struct Timespec {
                tv_sec: i64,
                tv_nsec: i64,
            }
            extern "C" {
                fn clock_gettime(clk: i32, tp: *mut Timespec) -> i32;
            }
            const CLOCK_THREAD_CPUTIME_ID: i32 = 3;
            let mut ts = Timespec { tv_sec: 0, tv_nsec: 0 };
            // SAFETY: `ts` は有効な書き込み先で、clock_gettime はそこに書くだけ
            if unsafe { clock_gettime(CLOCK_THREAD_CPUTIME_ID, &mut ts) } == 0 {
                return ts.tv_sec as f64 + ts.tv_nsec as f64 * 1e-9;
            }
        }
    }
    static EPOCH: std::sync::OnceLock<std::time::Instant> = std::sync::OnceLock::new();
    EPOCH.get_or_init(std::time::Instant::now).elapsed().as_secs_f64()
}

/// 求解の経過の記録 (ベンチマークの指標用: 最初の暫定解の時刻と目的値、根の下界)。最小化形・定数項込みの値で、
/// サブ MIP の中のものは記録しない。プロセスで 1 つなので、同じプロセスで同時に複数の求解をすると混ざる (診断用)。
pub(crate) struct RunStats {
    pub(crate) t0: Option<std::time::Instant>,
    /// 最初の暫定解 (求解の開始からの秒, 目的値)。
    pub(crate) first_sol: Option<(f64, f64)>,
    /// 根の切除平面ループを終えた時点の LP の目的値 (再スタート後の根があれば最後のもの)。暫定解の目的値で上から切り詰める ([`record_root_bound`])。
    pub(crate) root_bound: Option<f64>,
    /// 最初の根のヒューリスティクスを始めた時刻 (求解の開始からの秒。[`root_submip_ref_secs`] の基準)。
    pub(crate) root_heur_t: Option<f64>,
    /// 最初の根の LP (カットの前) の (目的値, 解くのにかかった秒)。再スタートの後の根の LP では書き直さない (記録だけ、ベンチマークで
    /// 道筋の違いと根の LP 自体の違いを分けるため)。
    pub(crate) root_lp: Option<(f64, f64)>,
    /// 最後に暫定解が良くなった時刻 (求解の開始からの秒。`ENOMOTO_MIP_ROBUST_LNSFREQ` の停滞の判定に使う)。
    pub(crate) last_sol: Option<f64>,
    /// [`record_incumbent`] で受け取った最良の目的値 (スレッドごとの暫定解は全体の最良より悪いことがあるので、全体で良くなったときだけ `last_sol` を進める)。
    pub(crate) best_z: f64,
}

pub(crate) static RUN_STATS: std::sync::Mutex<RunStats> = std::sync::Mutex::new(RunStats { t0: None, first_sol: None, root_bound: None, root_lp: None, root_heur_t: None, last_sol: None, best_z: f64::INFINITY });

/// 試作 `ENOMOTO_MIP_OBJTARGET=文字` (analysis/objtarget_20261119/、既定では使わない): FJ (`f`)・Local-MIP (`l`) に「目的値 ≤ T」の目標を置く
pub(crate) fn objtarget(c: char) -> bool {
    env_str!("ENOMOTO_MIP_OBJTARGET").is_some_and(|v| v.contains(c))
}

/// [`objtarget`] の目標の材料: (下界 L = 根の切除平面ループの後の LP の値, 上界 U = 全体の最良の暫定解 (なければ +inf))。
/// どちらも外側の求解の目的値 (定数項を含む)。根がまだ終わっていなければ `None`
pub(crate) fn objtarget_bounds() -> Option<(f64, f64)> {
    let s = RUN_STATS.lock().ok()?;
    let l = s.root_bound?;
    l.is_finite().then_some((l, s.best_z))
}

/// 試験用の時刻の揺らぎ (`ENOMOTO_T_MIP_JITTER="種,最大ミリ秒"`、既定で切): 解の公表・前処理の受け渡しなど `site` の所で、
/// 半分の確率で 0〜最大ミリ秒眠る。時刻で結果が変わる所 (前処理中に見つかった解の扱いなど) を 4T の fuzz で早く出すためのもの。
/// 付けなければ環境変数を 1 回読むだけで何もしない。初めて眠る前に `MIP_TJIT: on` を 1 行出す
pub(crate) fn tjit(site: u64) {
    use std::sync::atomic::{AtomicU64, Ordering};
    static CFG: std::sync::OnceLock<Option<(u64, u64)>> = std::sync::OnceLock::new();
    static CNT: AtomicU64 = AtomicU64::new(0);
    let Some((seed, max)) = *CFG.get_or_init(|| {
        let v = std::env::var("ENOMOTO_T_MIP_JITTER").ok()?;
        let (a, b) = v.split_once(',')?;
        let c = (a.trim().parse::<u64>().ok()?, b.trim().parse::<u64>().ok()?);
        eprintln!("MIP_TJIT: on (seed {}, up to {} ms)", c.0, c.1);
        Some(c)
    }) else {
        return;
    };
    // splitmix64 で (種, 所, 何回目) から引く
    let mut z = seed ^ site.wrapping_mul(0x9E37_79B9_7F4A_7C15) ^ CNT.fetch_add(1, Ordering::Relaxed).wrapping_mul(0xBF58_476D_1CE4_E5B9);
    z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
    z ^= z >> 31;
    if z & 1 == 1 {
        std::thread::sleep(std::time::Duration::from_millis((z >> 1) % (max + 1)));
    }
}

/// 暫定解の記録 ([`RUN_STATS`])。最初のものだけを残す。
/// 成分分解 ([`compsplit::try_solve`]) の成分の求解の中で受け取る `z` は成分の目的値なので、[`INC_TRACE`] の成分の表で全体の値
/// (全成分の最良の和 + 定数) に直して記録し、全成分に解がそろうまでは記録しない (それまでは first_solution_* が成分の値になっていて、
/// MIP-INC は全成分の求解が始まるまで出なかった。analysis/hybrid_20261202 40 節)。記録の値は報告と既定オフの試作だけが読む (求解の道筋は変えない)
pub(crate) fn record_incumbent(z: f64) {
    record_incumbent_from(inc_ctx(), z);
}

/// [`record_incumbent`] の、値を出す側が作られたときの文脈 `ctx` ([`inc_ctx`]) を添える形。前処理で起動して成分分解の後も
/// 動き続けるスレッド (`prechain` の作業スレッド・`sideflow` の制御スレッド) は、作られたときの文脈で値を出す。
/// 成分分解の前に作られたものの値は全体の値なので、成分の表を通さずにそのまま記録する。今までは今の成分の値として表に入り、
/// 全体の値が二重に足されて最適値より良い値が記録された (mzzv42z の 4T、analysis/mzzv42z_inc_20261219)
pub(crate) fn record_incumbent_from(ctx: u64, z: f64) {
    tjit(1);
    if ctx == INC_CTX_SUB {
        return;
    }
    let Some(g) = whole_value(ctx, z) else { return };
    let Ok(mut s) = RUN_STATS.lock() else { return };
    let t = s.t0.map_or(0.0, |t0| t0.elapsed().as_secs_f64());
    if s.first_sol.is_none() {
        s.first_sol = Some((t, g));
    }
    if solver::better_obj(g, s.best_z, g) {
        s.best_z = g;
        s.last_sol = Some(t);
    }
    drop(s);
    if trace_inc_on() && FOLD_RELAX.load(std::sync::atomic::Ordering::Relaxed) == 0 {
        trace_inc(t, g);
    }
}

/// 診断 `ENOMOTO_MIP_TRACE_INC`: 全体の暫定解が良くなるたびに `MIP-INC 秒 値` (最小化形・定数項込みの目的値) を標準エラーに 1 行出す
/// (primal integral の計算用、analysis/cpsat_20261202)。値は [`record_incumbent`] が全体の値に直したもの。求解の道筋は変えない。
/// - 求解の終わりに、返す解の目的値が出した最良より良ければもう 1 行出す ([`trace_inc_final`]。[`record_incumbent`] を通らない改善を落とさない)。
pub(crate) fn trace_inc_on() -> bool {
    env_str!("ENOMOTO_MIP_TRACE_INC").is_some()
}

/// 全体の暫定解の記録の状態 ([`record_incumbent`]・[`trace_inc_on`]。外側の求解ごとに [`solve_mip`] が戻す)
pub(crate) struct IncTrace {
    /// `MIP-INC` に出した最良の値
    best: f64,
    /// 成分分解の中なら、その成分の表
    comp: Option<CompTrace>,
}

/// 成分分解の中の [`IncTrace`] の表
pub(crate) struct CompTrace {
    /// 定数 (元の定数 + 固定された列の費用)
    constant: f64,
    /// 成分ごとに値を取る成分 (自分、写しなら代表)
    rep: Vec<usize>,
    /// 成分ごとの最良の値 (成分の目的値)
    best: Vec<f64>,
    /// 成分の問題に目的の定数として渡した値 ([`trace_inc_comp_off`]。成分の求解の中から来る値から引く)
    off: Vec<f64>,
    /// この表の世代 ([`inc_ctx`]。表を置くたびに [`COMP_GEN`] から取る、1 から)
    gen: u64,
    /// 今解いている成分 (成分を並べて同時に解くときは `usize::MAX` で、各スレッドの [`COMP_CUR`] を見る)
    cur: usize,
    /// 成分ごとの最初の根の LP の (値, 秒) と、根の下界 (成分の目的値。[`record_root_lp`]・[`record_root_bound`] が成分の中で書く。
    /// 成分分解の終わりに [`comp_root_finish`] が全体の値 (定数 + 和) にまとめて [`RUN_STATS`] に置く。記録だけで求解の道筋は変えない)
    root_lp: Vec<Option<(f64, f64)>>,
    root_bound: Vec<Option<f64>>,
}

/// 成分の表の世代の数え ([`CompTrace::gen`])
static COMP_GEN: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);

/// 暫定解の記録の今の文脈: 成分分解の中ならその表の世代、外なら 0 ([`record_incumbent_from`] に添える)
pub(crate) fn inc_ctx() -> u64 {
    // 試作 `ENOMOTO_MIP_SUBOUTER` (analysis/slow_coll_20261219/hsfast.md の 12 節): 外側の形で解くサブ MIP (`submip` が偽) の中の値は
    // サブ問題の値なので記録しない ([`INC_CTX_SUB`])。中で作られたスレッドも、作られたときのこの文脈で外れる
    if in_submip() {
        return INC_CTX_SUB;
    }
    INC_TRACE.lock().ok().and_then(|s| s.comp.as_ref().map(|c| c.gen)).unwrap_or(0)
}

/// [`inc_ctx`] の、サブ MIP の中の文脈 ([`record_incumbent_from`] は記録しない)
const INC_CTX_SUB: u64 = u64::MAX;

/// 試作 `ENOMOTO_MIP_SUBOUTER` が入っていて、サブ MIP の中か ([`record_root_bound`]・[`record_root_lp`]・[`record_root_heur_start`] は
/// 記録しない。`submip` が偽のサブ MIP も入れ子の深さで外す)。試作が切なら今までどおり (既定の記録は変えない)
fn in_submip() -> bool {
    // `ENOMOTO_MIP_SUMCUT`・`ENOMOTO_MIP_ZEROSIDE` の子の値も主の求解の値ではない
    sumcut::lossless() || zeroside::child_on() || formup::relax::aside() || heuristics::subouter_on() && heuristics::SUBMIP_DEPTH.with(|d| d.get()) > 0
}

pub(crate) static INC_TRACE: std::sync::Mutex<IncTrace> = std::sync::Mutex::new(IncTrace { best: f64::INFINITY, comp: None });

thread_local! {
    /// 成分を並べて同時に解くとき ([`compsplit`] の `p`)、このスレッドが解いている成分 (`usize::MAX` なら [`CompTrace::cur`] を見る)
    static COMP_CUR: std::cell::Cell<usize> = const { std::cell::Cell::new(usize::MAX) };
}

/// 成分の表で今の成分の番号
fn comp_cur_of(c: &CompTrace) -> usize {
    let t = COMP_CUR.with(|v| v.get());
    if t != usize::MAX { t } else { c.cur }
}

/// [`record_incumbent_from`] の値 `z` を全体の値に直す (成分分解の外ならそのまま。中なら今の成分の最良を更新して、全成分にそろえば和 + 定数、
/// そろわなければ・どの成分か分からなければ `None`)。
/// 値を出す側の文脈 `ctx` が今の表と違うとき: 0 (成分分解の前に作られた側) なら `z` は全体の値なのでそのまま、
/// 別の世代 (終わった成分分解の中で作られた側) なら成分の値で全体の値に直せないので `None`
fn whole_value(ctx: u64, z: f64) -> Option<f64> {
    let Ok(mut s) = INC_TRACE.lock() else { return Some(z) };
    let Some(c) = s.comp.as_mut() else { return (ctx == 0).then_some(z) };
    if ctx != c.gen {
        return (ctx == 0).then_some(z);
    }
    let cur = comp_cur_of(c);
    if cur >= c.best.len() {
        return None;
    }
    c.best[cur] = c.best[cur].min(z - c.off[cur]);
    let mut g = c.constant;
    for d in 0..c.rep.len() {
        // 写しは代表と同じ費用なので代表の値 (自分で解き直した写しは自分の値)
        g += if c.best[d].is_finite() { c.best[d] } else { c.best[c.rep[d]] };
    }
    g.is_finite().then_some(g)
}

/// 成分分解の中なら、今の成分の最良の値 ([`record_root_bound`] の切り詰め用。成分の根の下界は成分の値なので、全体の値では切り詰めない)
fn comp_best_cur() -> Option<f64> {
    let s = INC_TRACE.lock().ok()?;
    let c = s.comp.as_ref()?;
    let cur = comp_cur_of(c);
    Some(if cur < c.best.len() { c.best[cur] } else { f64::INFINITY })
}

fn trace_inc(t: f64, g: f64) {
    let Ok(mut s) = INC_TRACE.lock() else { return };
    if g.is_finite() && g < s.best {
        s.best = g;
        eprintln!("MIP-INC {t:.4} {g:.15e}");
    }
}

/// 成分分解の始まり・終わりを [`INC_TRACE`] に知らせる (`None` で終わり)
pub(crate) fn trace_inc_comp(constant: f64, rep: Option<Vec<usize>>) {
    if let Ok(mut s) = INC_TRACE.lock() {
        s.comp = rep.map(|rep| {
            let gen = COMP_GEN.fetch_add(1, std::sync::atomic::Ordering::Relaxed) + 1;
            CompTrace { constant, best: vec![f64::INFINITY; rep.len()], off: vec![0.0; rep.len()], root_lp: vec![None; rep.len()], root_bound: vec![None; rep.len()], rep, gen, cur: usize::MAX }
        });
    }
}

/// サブ MIP の中の成分分解 (`ENOMOTO_MIP_SUBCOMP`・`ENOMOTO_MIP_SUBOUTER`) の間、外側の成分の表を退避する (終わりに
/// [`trace_inc_comp_restore`] で戻す。退避しないと、外側が成分に分かれている問題 (uccase8) で外側の表を上書きして最後に消す)
pub(crate) fn trace_inc_comp_take() -> Option<CompTrace> {
    INC_TRACE.lock().ok().and_then(|mut s| s.comp.take())
}

/// [`trace_inc_comp_take`] で退避した表を戻す
pub(crate) fn trace_inc_comp_restore(c: Option<CompTrace>) {
    if let Ok(mut s) = INC_TRACE.lock() {
        s.comp = c;
    }
}

/// 成分 `c` の問題に目的の定数として渡した値を置く ([`trace_inc_comp`] の中)
pub(crate) fn trace_inc_comp_off(c: usize, off: f64) {
    if let Ok(mut s) = INC_TRACE.lock() {
        if let Some(o) = s.comp.as_mut().and_then(|t| t.off.get_mut(c)) {
            *o = off;
        }
    }
}

/// 今解いている成分 ([`trace_inc_comp`] の中。`usize::MAX` で受け取らない)
pub(crate) fn trace_inc_cur(c: usize) {
    if let Ok(mut s) = INC_TRACE.lock() {
        if let Some(ct) = s.comp.as_mut() {
            ct.cur = c;
        }
    }
}

/// 成分を並べて同時に解くとき、このスレッドが解く成分を置く (`usize::MAX` で戻す)
pub(crate) fn trace_inc_thread_cur(c: usize) {
    COMP_CUR.with(|v| v.set(c));
}

/// 外側の求解の終わり: 返す解の目的値 (最小化形) が出した最良より良ければ、終わりの時刻で 1 行出す
fn trace_inc_final(z: Option<f64>) {
    let t = RUN_STATS.lock().ok().and_then(|s| s.t0).map_or(0.0, |t0| t0.elapsed().as_secs_f64());
    if let (Ok(mut s), Some(z)) = (INC_TRACE.lock(), z) {
        s.comp = None;
        if z.is_finite() && z < s.best - 1e-9 * z.abs().max(1.0) {
            s.best = z;
            eprintln!("MIP-INC {t:.4} {z:.15e}");
        }
    }
}

/// 外側の求解の時計の今の秒 (始まっていなければ 0)
pub(crate) fn run_elapsed() -> f64 {
    RUN_STATS.lock().ok().and_then(|s| s.t0).map_or(0.0, |t0| t0.elapsed().as_secs_f64())
}

/// 整数の組で畳んだ問題 (元の問題の緩和になりうる) を解いている深さ ([`fold`] が上げ下げする)。0 でない間は、暫定解の値
/// (畳んだ問題の値で、元の問題の値ではない) を診断 `MIP-INC` ([`trace_inc_on`]) に出さない。代わりに、受け取った解を元の問題へ戻した値を
/// [`trace_inc_at`] で出す ([`origchk::capture_begin`])。以前は畳んだ値をそのまま出し、neos-3083784-nive の `MIP-INC` の最後が 0 になった。
/// [`RUN_STATS`] の記録 (求解の道筋が読む) は今までどおり
pub(crate) static FOLD_RELAX: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);

/// 診断 `MIP-INC` に、外側の求解の時計の `t` 秒に元の問題の値 `g` (最小化形・定数項込み) の暫定解を見つけたとして出す
/// ([`FOLD_RELAX`] の間に、受け取った解を元の問題へ戻した値)
pub(crate) fn trace_inc_at(t: f64, g: f64) {
    if trace_inc_on() {
        trace_inc(t, g);
    }
}

/// 最後に暫定解が良くなってからの秒 (外側の求解の時計。暫定解がまだなければ `None`)。
pub(crate) fn secs_since_last_incumbent() -> Option<f64> {
    let s = RUN_STATS.lock().ok()?;
    let t0 = s.t0?;
    s.last_sol.map(|t| t0.elapsed().as_secs_f64() - t)
}

/// 診断 `ENOMOTO_MIP_PHASE_INC` (既定は切、analysis/presolinc_20261212): 段 `name` に初めて来た時刻 (外側の求解の時計) と、
/// その時点の値を `MIP-PHASE 名 秒 値` で標準エラーに 1 回だけ出す。値は `z` (見つけた解の目的値) か、`None` なら
/// その時点の全体の暫定解の値 ([`RunStats::best_z`]、無ければ inf)。記録だけで求解の道筋は変えない
pub(crate) fn phase_inc(name: &str, z: Option<f64>) {
    static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    static SEEN: std::sync::Mutex<Vec<String>> = std::sync::Mutex::new(Vec::new());
    // 診断 ([`overrun`]): 段の名前を上限の超過の印にも置く (成分分解の中は置かない)
    if !INC_TRACE.lock().ok().is_some_and(|s| s.comp.is_some()) {
        overrun::mark(name);
    }
    if !*ON.get_or_init(|| env_str!("ENOMOTO_MIP_PHASE_INC").is_some()) {
        return;
    }
    // 段の印は主の求解だけ: 成分分解の中 ([`trace_inc_comp`] の表がある間。成分の小さな求解・その手伝いのスレッド) では段を記録せず、
    // 代わりに `compsplit` の印を 1 回だけ出す (成分の値は全体の値でなく、成分の根 LP の時刻を全体の段と取り違えた、README 7 節)
    let in_comp = INC_TRACE.lock().ok().is_some_and(|s| s.comp.is_some());
    let name = if in_comp { "compsplit" } else { name };
    let z = if in_comp { None } else { z };
    let Ok(mut seen) = SEEN.lock() else { return };
    if seen.iter().any(|s| s == name) {
        return;
    }
    seen.push(name.to_string());
    let (t, b) = RUN_STATS.lock().ok().map_or((0.0, f64::INFINITY), |s| (s.t0.map_or(0.0, |t0| t0.elapsed().as_secs_f64()), s.best_z));
    eprintln!("MIP-PHASE {name} {t:.4} {:.15e}", z.unwrap_or(b));
}

/// 外側の求解 ([`solve_mip`]) の始まりからの経過秒 ([`RUN_STATS`] の `t0`。再スタートを通して同じ時計)。
pub(crate) fn outer_elapsed() -> Option<f64> {
    RUN_STATS.lock().ok().and_then(|s| s.t0).map(|t0| t0.elapsed().as_secs_f64())
}

/// 最初の根のヒューリスティクスを始めた時刻を記録する (2 回目以降は何もしない)。
pub(crate) fn record_root_heur_start() {
    if in_submip() {
        return;
    }
    if let Ok(mut s) = RUN_STATS.lock() {
        if s.root_heur_t.is_none() {
            s.root_heur_t = s.t0.map(|t0| t0.elapsed().as_secs_f64());
        }
    }
}

/// 根の時間の基準の秒 (`ENOMOTO_MIP_SUBCAP` の [`super::solver::subcap_root_secs`]): 最初の根のヒューリスティクスを始めた時刻 (記録がなければ今の経過秒)。
pub(crate) fn root_submip_ref_secs() -> Option<f64> {
    RUN_STATS.lock().ok().and_then(|s| s.root_heur_t).or_else(outer_elapsed)
}

/// 根の下界の記録 ([`RUN_STATS`])。暫定解があれば、その目的値 (`best_z`) より大きくは記録しない (`ENOMOTO_MIP_ROOT_BOUND_CLAMP=0` で
/// 切り詰めない、元の記録)。暫定解を得た後の根 (再スタートの後の根や、被約費用の固定の後に解き直した根の LP) は
/// 「暫定解より良い解」だけを残した問題 (打ち切り値による被約費用の固定、刈り込みの上限) の下界で、暫定解が最適なら
/// その LP の値は最適値を越えうる (nw04 で 16866.37 > 16862、analysis/nw04_bound_20261106.md)。元の問題の下界は
/// min(暫定解の目的値, その LP の値) なので、ここで切り詰める
/// 最初の根の LP の目的値 `z` と秒 `secs` を記録する ([`RunStats::root_lp`]、最初の 1 回だけ)
pub(crate) fn record_root_lp(z: f64, secs: f64) {
    if in_submip() {
        return;
    }
    if comp_root_record(|c, k| {
        let v = (z - c.off[k], secs);
        c.root_lp[k].get_or_insert(v);
    }) {
        return;
    }
    if let Ok(mut s) = RUN_STATS.lock() {
        if s.root_lp.is_none() {
            s.root_lp = Some((z, secs));
        }
    }
}

pub(crate) fn record_root_bound(z: f64) {
    if in_submip() {
        return;
    }
    let cb = comp_best_cur();
    let clamp = env_str!("ENOMOTO_MIP_ROOT_BOUND_CLAMP").is_none_or(|v| v != "0");
    if let Some(best) = cb {
        // 成分分解の中: 成分の値として成分の表に置く (全体の値は [`comp_root_finish`] がまとめる)
        if comp_root_record(|c, k| {
            let z = z - c.off[k];
            c.root_bound[k] = Some(if clamp && best.is_finite() { z.min(best) } else { z });
        }) {
            return;
        }
    }
    if let Ok(mut s) = RUN_STATS.lock() {
        let best = cb.unwrap_or(s.best_z);
        s.root_bound = Some(if clamp && best.is_finite() { z.min(best) } else { z });
    }
}

/// 成分分解の中なら、今の成分の番号で成分の表に `f` を当てて `true`。外 (または今の成分が分からない) なら `false`
fn comp_root_record(f: impl FnOnce(&mut CompTrace, usize)) -> bool {
    let Ok(mut s) = INC_TRACE.lock() else { return false };
    let Some(c) = s.comp.as_mut() else { return false };
    let k = comp_cur_of(c);
    if k >= c.root_lp.len() {
        return false;
    }
    f(c, k);
    true
}

/// 成分分解の終わり ([`compsplit`] が [`trace_inc_comp`] の `None` の前に呼ぶ): 成分ごとの根の LP・根の下界を全体の値
/// (定数 + 成分の値の和) にまとめて [`RUN_STATS`] の `root_lp`・`root_bound` に置く。根の LP を解かなかった成分 (前処理で閉じたなど) は、
/// 写しなら代表の値、そうでなければその成分の結果の下界 `bounds[k]` を使う (秒は根の LP を解いた成分の和)。
/// 前は成分の中の記録がそのまま残り、`root_lp_value` は最初に根の LP を解いた成分の値、`root_bound` は最後の成分の値 (どちらも定数とほかの
/// 成分を含まない) になっていた (seymour1・uccase9、analysis/cutgap_20261213 1 節)。記録だけで求解の道筋は変えない
pub(crate) fn comp_root_finish(bounds: &[f64]) {
    let Ok(s) = INC_TRACE.lock() else { return };
    let Some(c) = s.comp.as_ref() else { return };
    if c.root_lp.len() != bounds.len() {
        return;
    }
    let pick_lp = |k: usize| c.root_lp[k].or(c.root_lp[c.rep[k]]);
    let pick_rb = |k: usize| c.root_bound[k].or(c.root_bound[c.rep[k]]);
    let any_lp = (0..bounds.len()).any(|k| pick_lp(k).is_some());
    let mut lp = c.constant;
    let mut rb = c.constant;
    let mut secs = 0.0;
    for k in 0..bounds.len() {
        match pick_lp(k) {
            Some((z, t)) => {
                lp += z;
                secs += t;
            }
            None => lp += bounds[k],
        }
        rb += pick_rb(k).unwrap_or(bounds[k]);
    }
    let any_rb = (0..bounds.len()).any(|k| pick_rb(k).is_some());
    drop(s);
    if let Ok(mut st) = RUN_STATS.lock() {
        if any_lp && lp.is_finite() {
            st.root_lp = Some((lp, secs));
        }
        if any_rb && rb.is_finite() {
            st.root_bound = Some(rb);
        }
    }
}

/// 木の探索に使えるスレッドの数の上限: このプロセスが使える CPU の数 (Linux では CPU affinity と cgroup の割り当てを
/// 反映する `std::thread::available_parallelism`)。環境変数 `ENOMOTO_MIP_MAX_THREADS` でさらに小さくできる。
pub fn max_threads() -> usize {
    // 診断用: `ENOMOTO_MIP_DIAG_HW_THREADS` で使える CPU の数を上書きする (CPU の少ない計算機で多スレッドの振る舞いを再現する)
    let hw = env_str!("ENOMOTO_MIP_DIAG_HW_THREADS")
        .and_then(|v| v.parse::<usize>().ok())
        .unwrap_or_else(|| std::thread::available_parallelism().map(|n| n.get()).unwrap_or(1));
    let cap = env_str!("ENOMOTO_MIP_MAX_THREADS").and_then(|v| v.parse::<usize>().ok()).filter(|&v| v >= 1).unwrap_or(usize::MAX);
    hw.min(cap).max(1)
}

/// スレッドの数を指定しないときの既定値: このプロセスが使える CPU ([`max_threads`]) の数 + 1 の半分 (HiGHS の
/// `threads = 0` と同じ。論理コアが 4 なら 2、8 なら 4)。
pub fn default_threads() -> usize {
    max_threads().div_ceil(2).max(1)
}

/// (混合) 整数最適化問題を解く。整数変数が 1 つもなければ `solve_lp` を 1 回呼ぶだけ。
/// `v` を別のスレッドで落とす (大きな問題の解放を、求解の結果を返す道から外す)。スレッドを立てられなければ、ここで落とす
fn drop_off_thread<T: Send + 'static>(v: T) {
    let cell = std::sync::Arc::new(std::sync::Mutex::new(Some(v)));
    let c2 = cell.clone();
    if std::thread::Builder::new().name("enomoto-drop".into()).spawn(move || drop(c2.lock().ok().and_then(|mut g| g.take()))).is_err() {
        drop(cell.lock().ok().and_then(|mut g| g.take()));
    }
}

pub fn solve_mip(
    variables: &[VariableData],
    objective: &Objective,
    constraints: &[ConstraintRow],
    root_solver: RootSolver,
    opts: LpOptions,
    settings: MipSettings,
) -> SolveResult {
    // 診断 `ENOMOTO_MIP_LPACCT`: 呼んだスレッド (主のスレッド) と全体の LP の回数・反復・秒
    let acct = crate::simplex::mip_lp::lpacct_on();
    if acct {
        crate::simplex::mip_lp::lpacct_reset();
    }
    // 求解の番号: 求解ごとの控え ([`crate::solve_id::PerSolve`]) を、次の求解・同時に走る別の求解と分ける (サブ MIP はここを通らない)
    let _id = crate::solve_id::enter();
    let _careful_own = domain::Careful::enter_solve();
    overrun::clear();
    let r = solve_mip_inner(variables, objective, constraints, root_solver, opts, settings);
    overrun::clear();
    if acct {
        let (a, b) = (crate::simplex::mip_lp::lpacct_thread(), crate::simplex::mip_lp::lpacct_all());
        eprintln!("MIP: LPACCT main thread: {} solves, {} iters, {:.3}s; all threads: {} solves, {} iters, {:.3}s", a.0, a.1, a.2, b.0, b.1, b.2);
    }
    r
}

fn solve_mip_inner(
    variables: &[VariableData],
    objective: &Objective,
    constraints: &[ConstraintRow],
    root_solver: RootSolver,
    opts: LpOptions,
    settings: MipSettings,
) -> SolveResult {
    // 時間の上限はここから数える (問題の組み立て・畳み込みの判定の時間も含める。[`fold::solve_folded_any`] の後の `dispatch` を参照)
    let t_entry = std::time::Instant::now();
    let has_discrete = variables.iter().any(|v| v.vtype != VarType::Continuous);
    if !has_discrete {
        // 制限時間: 期限を過ぎると各解法は結論なしで戻る ([`crate::cancel::with_deadline`])。そのときは `TimeLimit`
        let deadline = settings.time_limit.filter(|t| t.is_finite()).map(|t| std::time::Instant::now() + std::time::Duration::from_secs_f64(t.max(0.0)));
        let mut r = crate::cancel::with_deadline(deadline, || solve_lp(variables, objective, constraints, root_solver, opts));
        if r.status == Status::NotSolved && deadline.is_some_and(|d| std::time::Instant::now() >= d) {
            r.status = Status::TimeLimit;
        }
        return r;
    }
    let p = MipProblem::from_model(variables, objective, constraints);
    // 診断 `ENOMOTO_MIP_DIAG_PREBOUNDS`・`ENOMOTO_MIP_DIAG_PREDUMP`・`ENOMOTO_MIP_DIAG_PREORDER` ([`diag_pre_input`]、既定オフ)
    let p = diag_pre_input(p);
    if let Ok(mut st) = RUN_STATS.lock() {
        *st = RunStats { t0: Some(std::time::Instant::now()), first_sol: None, root_bound: None, root_lp: None, root_heur_t: None, last_sol: None, best_z: f64::INFINITY };
    }
    if let Ok(mut s) = INC_TRACE.lock() {
        *s = IncTrace { best: f64::INFINITY, comp: None };
    }
    // 試作 `ENOMOTO_MIP_LPSCALE=h`: 重い LP を見て立てた印は外側の求解ごとに下ろす
    crate::simplex::mip_lp::lpscale_disarm();
    // `ENOMOTO_MIP_WORK_LIMIT` の手間の数えは外側の求解ごとに 0 から
    solver::WORK_BASE.store(0, std::sync::atomic::Ordering::Relaxed);
    // 既定値 < 環境変数 < 引数の順に優先する。
    let env_f64 = |v: Option<&str>| v.and_then(|s| s.parse::<f64>().ok());
    let d = MipParams::default();
    let params = MipParams {
        verbose: env_str!("ENOMOTO_MIP_LOG").is_some(),
        rel_gap: settings.rel_gap.or(env_f64(env_str!("ENOMOTO_MIP_REL_GAP"))).unwrap_or(d.rel_gap),
        time_limit: settings.time_limit.or(env_f64(env_str!("ENOMOTO_MIP_TIME_LIMIT"))).unwrap_or(d.time_limit),
        node_limit: settings.node_limit.or(env_f64(env_str!("ENOMOTO_MIP_NODE_LIMIT")).map(|v| v as u64)).unwrap_or(d.node_limit),
        // 未指定なら `opts.threads` (Python の `Model.solve` は未指定のとき [`default_threads`] を渡す)
        threads: settings.threads.or(env_f64(env_str!("ENOMOTO_MIP_TREE_THREADS")).map(|v| v as usize)).unwrap_or(opts.threads.max(d.threads)).clamp(1, max_threads()),
        distinguish: opts.distinguish_infeasible_unbounded,
        // 診断用 (`ENOMOTO_MIP_CUTOFF`): 打ち切り値を元の目的の向きで与える (この値以上の下界のノードを捨てる)。
        // 最適値が分かっている問題で、暫定解を見つける運の良し悪しと証明の時間を切り分けるために使う
        // (pk1 の揺れの調査。最適値 11 の整数目的なら 10.5 を与えると、暫定解 11 を持って始めたのと同じ木になる)
        cutoff: env_f64(env_str!("ENOMOTO_MIP_CUTOFF")).map_or(d.cutoff, |v| p.sense_sign * v),
        // 乱数の種: 引数 (`Model.solve(seed=...)`) があればそれ、なければ環境変数 `ENOMOTO_T_MIP_SEED`、なければ 0 ([`solver::default_seed`])
        seed: settings.seed.unwrap_or(d.seed),
        ..d
    };
    // 元の問題の空間で暫定解を確かめる鎖の番号 ([`origchk`]、HIGHSFIX)
    // (`MipParams` は写せる型なので、帳簿は残したまま参照で渡す。試作の間だけ、求解 1 回に約 100 バイト)
    let nest_led = solver::nesths('g').then(|| &*Box::leak(Box::<solver::NestLed>::default()));
    let params = MipParams { tl_base: params.time_limit, chain_id: origchk::new_id(), nest_led, ..params };
    // 診断用 (`ENOMOTO_MIP_DEBUG_AS_SUBMIP`): 書き出したサブ MIP (`ENOMOTO_MIP_SUBMIP_DUMP`) を、根のサブ MIP と同じ形
    // (入れ子の深さ 1・1 スレッド・ギャップ 1e-4) で解く。打ち切り値は `ENOMOTO_MIP_CUTOFF` で与える
    let params = if env_str!("ENOMOTO_MIP_DEBUG_AS_SUBMIP").is_some() {
        heuristics::SUBMIP_DEPTH.with(|d| d.set(1));
        MipParams { submip: true, threads: 1, rel_gap: params.rel_gap.max(1e-4), abs_gap: params.abs_gap.max(1e-6), nest_off: false, ..params }
    } else {
        params
    };
    // 基底のない LP の求解 (根・再スタート後の根) を `threads` 本で同時実行にする (木の探索の従のスレッドを始めたら、
    // またヒューリスティクスのサブ MIP の中では 1)
    // 診断用 (`ENOMOTO_MIP_START_FILE`): 最初の暫定解を与える (元の問題の列の順に 1 行 1 値)。再スタートで暫定解を
    // 引き継ぐ経路 (`RESTART_SOL`) に置くので、前処理後の問題で実行可能なときだけ使われる。主側 (解を見つける) と
    // 双対側 (証明) の切り分けに使う (mzzv42z・neos-960392 の調査)。
    if let Some(f) = env_str!("ENOMOTO_MIP_START_FILE") {
        match std::fs::read_to_string(f) {
            Ok(s) => {
                let x: Vec<f64> = s.lines().filter_map(|l| l.trim().parse().ok()).collect();
                let ok = x.len() == p.n;
                eprintln!(
                    "MIP_START_FILE: {} values (n = {}), objective {} feasible {}",
                    x.len(),
                    p.n,
                    if ok { p.sense_sign * p.objective(&x) } else { f64::NAN },
                    ok && p.is_feasible(&x, 1e-6)
                );
                if ok {
                    RESTART_SOL.with(|s| *s.borrow_mut() = Some(x));
                }
            }
            Err(e) => eprintln!("MIP_START_FILE: cannot read {f}: {e}"),
        }
    }
    // `ENOMOTO_MIP_THREAD_BUDGET`: 根の LP の同時実行は FJ のスレッドの分を 1 本引く
    let race_threads = if solver::thread_budget_on() && params.threads > 1 { params.threads - 1 } else { params.threads };
    // 試作 `ENOMOTO_MIP_ROOTSEQ` (既定では使わない、analysis/deep_triptim1_20261203): 主の求解の基底のない大きい LP (根の LP など) を、
    // スレッド数によらず 1 スレッドと同じ順 (二段解法 → 内点法 + クロスオーバー、`ENOMOTO_MIP_G5SEQ`) で解き、同時実行しない。
    // 根の頂点がスレッド数で変わらないようにする。triptim1 では、4 スレッドの同時実行は内点法 + クロスオーバーが 16 秒で勝って
    // 端数の多い頂点に着き、600 秒で解けなかった (1 スレッドは二段解法で 160 秒、カット 2 本で整数になり 185 秒で最適)
    let race_threads = if env_str!("ENOMOTO_MIP_ROOTSEQ").is_some() && !params.submip { 1 } else { race_threads };
    let prev_race = crate::simplex::mip_lp::set_cold_race_threads(race_threads);
    // `ENOMOTO_MIP_G5SEQ` (既定): 1 スレッドでは基底のない大きい求解を二段解法 → 内点法 + クロスオーバーの順に回す
    let prev_seq = crate::simplex::mip_lp::set_seq_ipm(race_threads < 2 && !params.submip && crate::simplex::mip_lp::g5seq_on());
    // 根のサブ MIP・Feasibility Jump を別スレッドで回すかなどの判定 ([`solver::mip_threads`]) も、`ENOMOTO_MIP_THREADS` が
    // なければこのスレッド数にする
    solver::MIP_THREADS_DEFAULT.update(|_| params.threads);
    let prev_mts = solver::MIP_THREADS_SOLVE.with(|c| c.replace(params.threads));
    let t_solve = std::time::Instant::now();
    // 診断 ([`overrun`]): 外側の求解で上限を越えて返ったときに出す段の印を始める
    if !params.submip {
        overrun::begin(params.time_limit);
    }
    // `ENOMOTO_MIP_MEMGUARD` ([`crate::memguard`]): 外側の求解で、写し 1 つの見積りと木の従のスレッドの予定の本数を置く
    if !params.submip {
        crate::memguard::begin(p.m, p.n, p.nnz, params.threads.saturating_sub(1));
        heurbal::begin();
        fjstall::begin();
        if outer_first(&params) {
            // 前の求解が残した状態 (合同式の表・再スタートの持ち越しなど) を捨てる
            solvestate::begin();
        }
        // `ENOMOTO_MIP_MEMCAP` の段階 3 で止めたかの印を戻す (返す状態を `memory_limit` にするかに使う)
        solver::MEMCAP_STOPPED.store(false, std::sync::atomic::Ordering::Relaxed);
    }
    // 見張りは根から (前処理の前から) 回す。以前は木のノードのループで初めて立てていて、根の間は誰も見ていなかった
    let _memcap = (!params.submip && solver::memcap()).then(solver::MemcapRun::new);
    // 診断用 (`ENOMOTO_MIP_NB_DIAG`): `set_basis` の置き場所と `nb_hint` の食い違いの集計 (analysis/basis_nb_diag_20261102.md)
    if crate::simplex::nb_diag::on() {
        crate::simplex::nb_diag::reset();
    }
    let dispatch = |q: &MipProblem, tl: f64| {
        let params = MipParams { time_limit: tl, ..params };
        if env_str!("ENOMOTO_MIP_PORTFOLIO").is_some() {
            solve_portfolio(q, params)
        } else if env_str!("ENOMOTO_MIP_PERMRACE").is_some() && params.threads >= 2 && !params.submip {
            solve_permrace(q, params)
        } else if let Some(seed) = env_str!("ENOMOTO_MIP_DIAG_SOLVEORDER").and_then(|v| v.parse::<u64>().ok()).filter(|&k| k > 0 && !params.submip) {
            // 診断 `ENOMOTO_MIP_DIAG_SOLVEORDER=k` (既定オフ、analysis/presolveorder_20261204 の 6 節): 行・列を種 k で並べ替えた同値な問題
            // ([`permuted_problem`]) を 1 本で解き、解を元の列の並びに戻す (PERMRACE の並べ替えた側だけ)。前処理の結果が順で変わるのを求解で比べる
            let (pp, cp) = permuted_problem(q, seed);
            let mut r = solve_problem(&pp, params, env_str!("ENOMOTO_MIP_NO_PRESOLVE").is_none());
            if let Some(x) = r.x.take() {
                let mut y = vec![0.0; q.n];
                for (k, &j) in cp.iter().enumerate() {
                    y[j] = x[k];
                }
                r.x = Some(y);
            }
            r
        } else {
            solve_problem(q, params, env_str!("ENOMOTO_MIP_NO_PRESOLVE").is_none())
        }
    };
    // `ENOMOTO_MIP_FOLD` (2026-11-10 から既定、`0` で止める。analysis/drcr_20261110.md): 色の細分化で畳んで解き、元に戻す ([`fold`])
    let dispatch_np = |q: &MipProblem, tl: f64| solve_problem(q, MipParams { time_limit: tl, ..params }, false);
    // 試作 `ENOMOTO_MIP_ORDINV` の `c` ([`canonical_problem`]): 行・列を鍵の順に並べ直して解き、解を元の並びに戻す
    // `ENOMOTO_MIP_REORDER` ([`reorder_rcm`]、既定は `h`): 混ぜた並びに近い入力を、中身から決めた順に並べ直して解き、解を元の並びに戻す
    let canon = if crate::presolve::ordkey::ordinv('c') { Some(canonical_problem(&p)) } else if !params.submip { reorder_rcm(&p, params.verbose) } else { None };
    let _reordered = Reordered::enter(canon.is_some() && !params.submip && !crate::presolve::ordkey::ordinv('c'));
    let pr = canon.as_ref().map_or(&p, |(q, _)| q);
    // 診断 `ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED2=ファイル`: 書き出す列は並べ直した後の番号なので、入力の列の番号を `ファイル.perm` に書く
    if let (Some((_, cp)), Some(f)) = (&canon, env_str!("ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED2").filter(|_| !params.submip)) {
        let _ = std::fs::write(format!("{f}.perm"), cp.iter().map(|j| format!("{j}\n")).collect::<String>());
    }
    // 診断用のデバッグ解 (`ENOMOTO_MIP_DEBUG_SOL`) も並べ直す (前は元の並びのまま当てていて、並べ直した問題では実行不能の点になっていた)
    if !params.submip {
        linlearn::set_debug_perm(canon.as_ref().map(|(_, cp)| cp.clone()));
    }
    // 診断用の開始解 (`ENOMOTO_MIP_START_FILE`) も並べ直す
    if let Some((_, cp)) = &canon {
        RESTART_SOL.with(|s| {
            if let Some(x) = s.borrow_mut().as_mut().filter(|x| x.len() == cp.len()) {
                *x = cp.iter().map(|&j| x[j]).collect();
            }
        });
    }
    // `ENOMOTO_MIP_VUBAGG` (既定で使う。`=0` で切る。analysis/vsscip_slow_20261118/g1): 双対の集約 ([`vub_dual_agg_pairs`])。畳み込み・前処理の前に
    // x_j を y に置き換えた問題を解き、解の x_j を y の値で埋める。畳み込み (既定) は平行な x を先に束ねて形を崩すので、その前に見る
    let vub = if env_def!("ENOMOTO_MIP_VUBAGG", "1").is_some() && !params.submip && !sumcut::lossless() {
        let t0 = std::time::Instant::now();
        let pairs = vub_dual_agg_pairs(pr);
        if params.verbose {
            eprintln!("MIP: VUBAGG {} columns x = y from variable upper bound rows ({:.2}s)", pairs.len(), t0.elapsed().as_secs_f64());
        }
        // 試作 `ENOMOTO_T_MIP_VUBAGG_MIN_FRAC` = f (既定 0 = 従来どおり。analysis/regv019_20261119): まとめる列が全部の列の f に満たなければ
        // まとめない。働く問題でまとめる割合は neos-787933 99% (200〜470 秒 → 0.4 秒)・neos-4722843-widden 6.9% (中立) と、
        // physiciansched6-2 2.0% (前処理の後は同じ大きさになり、根のカットの道が変わって 4 スレッドで 3 種とも 0.61〜0.90 倍遅い)・
        // piperout-27 0.5%・neos8 0.07% (中立) に分かれる
        let min_frac = tunable!("ENOMOTO_T_MIP_VUBAGG_MIN_FRAC", 0.0, f64);
        let small = (pairs.len() as f64) < min_frac * pr.n as f64;
        if params.verbose && small && !pairs.is_empty() {
            eprintln!("MIP: VUBAGG not used ({} of {} columns < {min_frac})", pairs.len(), pr.n);
        }
        (!pairs.is_empty() && !small).then(|| (vub_dual_agg_problem(pr, &pairs), pairs))
    } else {
        None
    };
    let pr = vub.as_ref().map_or(pr, |(q, _)| q);
    // 試作 `ENOMOTO_MIP_BIGM_SPLIT` (既定では使わない。analysis/scipslow_20261119): 大 M の行の分解 ([`bigm_split_problem`])。列は変えないので解はそのまま
    let bigm = if env_str!("ENOMOTO_MIP_BIGM_SPLIT").is_some() && !params.submip {
        let t0 = std::time::Instant::now();
        let q = bigm_split_problem(pr);
        if params.verbose {
            eprintln!(
                "MIP: BIGM_SPLIT {} ({:.2}s)",
                q.as_ref().map_or("none".to_string(), |q| format!("rows {} -> {}, nonzeros {} -> {}", pr.m, q.m, pr.nnz, q.nnz)),
                t0.elapsed().as_secs_f64()
            );
        }
        q
    } else {
        None
    };
    let pr = bigm.as_ref().unwrap_or(pr);
    // 試作 `ENOMOTO_MIP_BIGMCYC` (既定では使わない。analysis/bigm_20261209): 大 M の順序の式から、向きが逆の 2 つ・循環する 3 つの順序の
    // 文字が同時に成り立たない節を行で足す ([`bigm_cycle_problem`])。列は変えないので解はそのまま
    let bigmcyc = if env_str!("ENOMOTO_MIP_BIGMCYC").is_some() && !params.submip {
        let t0 = std::time::Instant::now();
        let q = bigm_cycle_problem(pr, &env_str!("ENOMOTO_MIP_BIGMCYC").map(|v| if v == "1" { "23".to_string() } else { v.to_string() }).unwrap_or_default());
        if params.verbose {
            eprintln!(
                "MIP: BIGMCYC {} ({:.2}s)",
                q.as_ref().map_or("none".to_string(), |(q, n2, n3)| format!("rows {} -> {} (pairs {n2}, triangles {n3})", pr.m, q.m)),
                t0.elapsed().as_secs_f64()
            );
        }
        q.map(|(q, _, _)| q)
    } else {
        None
    };
    let pr = bigmcyc.as_ref().unwrap_or(pr);
    // 試作 `ENOMOTO_MIP_FORMUP` の `l` (既定オフ、[`formup::outer_step`]): 列を終わりに足した問題を解き、解の連続の列を直して初めの `pr.n` 列を返す
    let formed = if params.submip { None } else { formup::outer_step(pr, params.verbose, |f| RESTART_SOL.with(|s| s.borrow_mut().as_mut().into_iter().for_each(f))) };
    let formed_from = pr;
    let pr = formed.as_ref().map_or(pr, |t| &t.0);
    if !params.submip {
        bigmcyc_eff_reset();
    }
    // 時間の上限から、入口からここまで (問題の組み立てなど) と畳み込みの判定 (畳まないと決めるまで) の時間を引いて渡す。引かなかった版では
    // highschool1-aigio (列 32 万) で畳み込みの判定に 2.7 秒かかり、その分だけ時間の上限を越えていた (4 スレッド 600 秒で 603〜606 秒。
    // analysis/hang_20261117/README.md)。`ENOMOTO_MIP_NO_ENTRY_DEADLINE` で引かない (直す前と同じ、切り分け用)
    let entry_off = env_str!("ENOMOTO_MIP_NO_ENTRY_DEADLINE").is_none();
    let left = |tl: f64| if entry_off && tl.is_finite() { (tl - t_entry.elapsed().as_secs_f64()).max(0.0) } else { tl };
    // 診断 `ENOMOTO_MIP_SUMFOLD_DUMP` ([`sumfold`]): 「和だけ整数」で畳んだ問題を書き出して、解かずに終わる
    if let Some(f) = env_str!("ENOMOTO_MIP_SUMFOLD_DUMP") {
        sumfold::dump(pr, f);
        std::process::exit(0);
    }
    // 前処理なし・丸めの余裕を数える慎重な形での解き直し (答えを疑うときだけ使う)。「結論なし」に終わったら、残りの時間で、見つけた解を始めの解にして
    // 1 スレッドでもう一度解く: 1 スレッドは根の LP の前に LCG が全体を見るので、根の LP が解けない問題でも「それより良い解はない」の証明が付くことがある
    // (fuzz_smallcoef の種 1564・1742 など。4 スレッドの LCG は別のスレッドにあり、根の LP が解けないとそこで終わっていた)。`ENOMOTO_T_MIP_CAREFUL_1T=0` で 2 回目をしない
    // `resolve` が真 (答えが手元にある RISE_RESOLVE) なら、根の LP が解けなかった後の解探しを手間で止める ([`solver::with_rise_resolve`])。2 回目は常に止める
    let careful_np = |q: &MipProblem, start: Option<Vec<f64>>, resolve: bool| {
        let _careful = domain::Careful::new();
        prelcg::forget();
        RESTART_SOL.with(|s| *s.borrow_mut() = start);
        let r = if resolve {
            solver::with_rise_resolve(|| dispatch_np(q, left(params.time_limit)))
        } else {
            // `ENOMOTO_MIP_INFCHK_NOHEUR`: 解のない間の根の解探しを省いて解き直す。証明にも最適にも着かなければ (葉の際どい LP を「結論なし」に
            // するので、解探しがないと解を持たないまま木が尽きることがある。scripts/lp_fuzz_wide.py の MIP の種 212・274)、省かずにもう 1 度解く
            let r = solver::with_infchk_noheur(|| dispatch_np(q, left(params.time_limit)));
            if solver::infchk_noheur_on() && r.status == MipStatus::NotSolved {
                if params.verbose && crate::diag_on() {
                    eprintln!("MIP: INFCHK_NOHEUR: no conclusion without the root heuristics: solving again with them ({:.2}s)", t_entry.elapsed().as_secs_f64());
                }
                dispatch_np(q, left(params.time_limit))
            } else {
                r
            }
        };
        // 取り出されずに残った解を次の求解へ持ち越さない
        RESTART_SOL.with(|s| *s.borrow_mut() = None);
        if r.status != MipStatus::NotSolved || (params.threads <= 1 && r.x.is_none()) || left(params.time_limit) <= 0.0 || tunable!("ENOMOTO_T_MIP_CAREFUL_1T", 1usize, usize) == 0 {
            return r;
        }
        if params.verbose {
            eprintln!("MIP: CAREFUL_1T: the careful solve without presolve ended without a conclusion: solving once more with 1 thread ({:.2}s)", t_entry.elapsed().as_secs_f64());
        }
        prelcg::forget();
        RESTART_SOL.with(|s| *s.borrow_mut() = r.x.clone());
        let r1 = solver::with_rise_resolve(|| solve_problem(q, MipParams { time_limit: left(params.time_limit), threads: 1, ..params }, false));
        RESTART_SOL.with(|s| *s.borrow_mut() = None);
        let (nodes, lp_iterations) = (r.nodes + r1.nodes, r.lp_iterations + r1.lp_iterations);
        // 2 回目の結論を使う。それが前の回の解と食い違う (解が要るのに実行不能・悪い値の最適) か、結論がなければ、良い方の解を「結論なし」のまま返す
        let (z, z1) = (r.objective.unwrap_or(f64::INFINITY), r1.objective.unwrap_or(f64::INFINITY));
        let proved = match r1.status {
            MipStatus::Optimal => z >= z1 - proof_tol((params.abs_gap, params.rel_gap), z1),
            MipStatus::Infeasible => r.x.is_none(),
            _ => false,
        };
        let best = if proved || z1 < z { r1 } else { r };
        let status = if proved || best.status == MipStatus::TimeLimit { best.status } else { MipStatus::NotSolved };
        solver::MipResult { status, nodes, lp_iterations, ..best }
    };
    // 慎重な解き直しを済ませたか
    let mut careful_done = false;
    if !params.submip {
        PRESOLVE_INFEAS.with(|f| f.set(0));
    }
    let mut r = match fold::solve_folded_any(pr, left(params.time_limit), params.verbose, &dispatch, &dispatch_np) {
        Some(r) => r,
        None => dispatch(pr, left(params.time_limit)),
    };
    // 係数の範囲が広い問題の「実行不能」は、元の問題の上の厳密な伝播 (丸めを外向きに取る) で証明できなければ、前処理なしで解き直して確かめる
    // ([`unproved_infeasible`]。前処理の代入・境界の締めの丸めが増幅され、実行可能な問題を閉じることがある。analysis/widecoef_20261224)
    // 試験用 `ENOMOTO_MIP_DEBUG_INFCHK_FORCE` (analysis/infeas_20261224): 1 回目の答えが誤って「実行不能」だったものとして、必ず解き直す
    // (解き直しだけで正しい答えに着くかの fuzz 用)
    let force = !params.submip && env_str!("ENOMOTO_MIP_DEBUG_INFCHK_FORCE").is_some();
    if force || !params.submip && env_str!("ENOMOTO_MIP_NO_PRESOLVE").is_none() && r.status == MipStatus::Infeasible && r.x.is_none() && !params.cutoff.is_finite() && unproved_infeasible(pr, PRESOLVE_INFEAS.with(|f| f.get()) == 1) {
        if params.verbose {
            eprintln!("MIP: INFCHK: the infeasibility is not proved on the original problem: solving again without presolve ({:.2}s)", t_entry.elapsed().as_secs_f64());
        }
        r = careful_np(pr, None, false);
        careful_done = true;
    }
    if let (Some((_, forms)), Some(x)) = (&formed, r.x.as_mut()) {
        forms.back(x);
        x.truncate(formed_from.n);
        r.objective = Some(formed_from.objective(x));
    }
    if let (Some((_, pairs)), Some(x)) = (&vub, r.x.as_mut()) {
        for &(j, y, _) in pairs {
            x[j] = x[y];
        }
    }
    // 注意: `if let (Some(..), Some(x)) = (&canon, r.x.take())` と書くと、canon が None (既定) でも `r.x.take()` が評価されて
    // 解が捨てられる (af29a20a の形。既定ですべての問題が「最適・解なし」になっていた。analysis/wrong3470_20261114.md)
    if let Some((_, cp)) = &canon {
        if let Some(x) = r.x.take() {
            let mut y = vec![0.0; p.n];
            for (q, &j) in cp.iter().enumerate() {
                y[j] = x[q];
            }
            r.x = Some(y);
        }
    }
    // 利用者の打ち切り値より良くない解は返さない ([`patch_user_cutoff`])
    let r = if params.submip { r } else { patch_user_cutoff(r, params.cutoff, params.verbose) };
    if !params.submip && trace_inc_on() {
        trace_inc_final(r.objective);
    }
    if !params.submip {
        cycrule::report();
        if params.verbose {
            grpact::report();
        }
    }
    // 診断 (試作 `ENOMOTO_MIP_LIFTEXPL`・`ENOMOTO_MIP_LIFTEXPL_DIAG`、`ENOMOTO_MIP_LOG` のとき): 説明の持ち上げの数と、衝突の長さ・LBD の分布
    if !params.submip && params.verbose && (env_str!("ENOMOTO_MIP_LIFTEXPL").is_some() || domain::liftexpl_diag()) {
        use std::sync::atomic::Ordering::Relaxed;
        for (src, name) in [(0usize, "tree"), (1, "lcg")] {
            let st: Vec<u64> = domain::LIFT_STATS[src].iter().map(|x| x.load(Relaxed)).collect();
            let lh: Vec<u64> = domain::LIFT_LEN_HIST[src].iter().map(|x| x.load(Relaxed)).collect();
            let bh: Vec<u64> = domain::LIFT_LBD_HIST[src].iter().map(|x| x.load(Relaxed)).collect();
            let nc: Vec<u64> = domain::LIFT_NCONF[src].iter().map(|x| x.load(Relaxed)).collect();
            eprintln!(
                "MIP: LIFTEXPL {name}: explains {} lifted {} dropped {} weakened {} check {} failed {}; analyses {} conflicts {}; len hist {:?} lbd hist {:?} (bucket upper bounds {:?})",
                st[0], st[1], st[2], st[3], st[4], st[5], nc[0], nc[1], lh, bh, domain::LIFT_BUCKETS
            );
            let kd: Vec<Vec<u64>> = domain::LIFT_KIND[src].iter().map(|k| k.iter().map(|x| x.load(Relaxed)).collect()).collect();
            eprintln!("MIP: LIFTEXPL {name} by kind [explains, lifted, dropped, weakened]: row {:?} obj_prop {:?} proof_prop {:?} obj_conflict {:?} proof_conflict {:?}", kd[0], kd[1], kd[2], kd[3], kd[4]);
        }
    }
    // 診断 (試作 `ENOMOTO_MIP_LCG1`、`ENOMOTO_MIP_LOG` のとき): 衝突解析で新しい理由から遡った変更の数
    if !params.submip && params.verbose && env_str!("ENOMOTO_MIP_LCG1").is_some() {
        let g = |k: usize| domain::LCG1_EXPL[k].load(std::sync::atomic::Ordering::Relaxed);
        eprintln!("MIP: LCG1 explained changes: objective {} implications {} reduced-cost fixings {}", g(0), g(1), g(2));
    }
    // 診断 (試作 `ENOMOTO_MIP_LCGX` の `e`、`ENOMOTO_MIP_LOG` のとき): 最小化した組の数、最小化の前の変更の数、除いた変更の数
    if !params.submip && params.verbose && lcgx('e') {
        let g = |k: usize| domain::LCGX_MIN[k].load(std::sync::atomic::Ordering::Relaxed);
        eprintln!("MIP: LCGX e: minimized {} clauses, {} changes before, {} removed", g(0), g(1), g(2));
    }
    // 診断 (試作 `ENOMOTO_MIP_DIVENOGOOD`、`ENOMOTO_MIP_LOG` のとき): ダイビングで学んだ衝突の数と使われ方 ([`conflict_pool::DNG`])
    if !params.submip && params.verbose && env_str!("ENOMOTO_MIP_DIVENOGOOD").is_some() {
        let g = |k: usize| conflict_pool::DNG[k].load(std::sync::atomic::Ordering::Relaxed);
        eprintln!(
            "MIP: DIVENOGOOD propagation conflicts analyzed {} clauses added {} lp infeasible {} (untrusted {}) farkas proofs {}; dive clauses used: conflicts {} tightenings {} (in dives {} / {}); pool pruned dive tries {}",
            g(0), g(1), g(2), g(4), g(3), g(5), g(6), g(7), g(8), g(9)
        );
    }
    if !params.submip {
        overrun::end(t_solve.elapsed().as_secs_f64(), params.time_limit, &r.status);
    }
    if !params.submip {
        crate::presolve::rowerr::report("end");
    }
    if solver::end_diag() || params.verbose {
        eprintln!(
            "MIP: solve returned {:?} after {:.2}s (time limit {:.2}s; {:.2}s from the entry of solve_mip)",
            r.status,
            t_solve.elapsed().as_secs_f64(),
            params.time_limit,
            t_entry.elapsed().as_secs_f64()
        );
    }
    // 診断 `ENOMOTO_MIP_REBUILD_DIAG`: LP の標準形の作り直し (全部のスレッド・サブ MIP を含む) の回数・行の非零・秒
    if !params.submip && crate::simplex::mip_lp::rebuild_diag_on() {
        let g = |k: usize| crate::simplex::mip_lp::REBUILD_DIAG[k].load(std::sync::atomic::Ordering::Relaxed);
        eprintln!("MIP: REBUILD_DIAG rebuilds {} nonzeros {} secs {:.3} (solve {:.2}s)", g(0), g(1), g(2) as f64 * 1e-9, t_solve.elapsed().as_secs_f64());
    }
    // `ENOMOTO_MIP_SUBA_CUT` (試作): サブ MIP が打ち切り値より悪いとして捨てた解の数
    if params.verbose && solver::suba_cut() {
        eprintln!("MIP: SUBA_CUT rejected {} sub-MIP solutions worse than the cutoff", solver::SUBA_CUT_REJECTS.load(std::sync::atomic::Ordering::Relaxed));
    }
    if crate::simplex::nb_diag::on() {
        crate::simplex::nb_diag::print(t_solve.elapsed().as_secs_f64());
    }
    // `ENOMOTO_MIP_MEMGUARD`: 写しを持てなかった回数 (1 回もなければ出さない)
    if !params.submip {
        if params.verbose {
            crate::memguard::summary();
        }
        crate::memguard::end();
        // 診断 `ENOMOTO_MIP_KNOWSCOPE` ([`knowscope`]): 溜め場所ごとの印の数え
        knowscope::report();
        regprobe::report();
    }
    crate::simplex::mip_lp::set_cold_race_threads(prev_race);
    crate::simplex::mip_lp::set_seq_ipm(prev_seq);
    solver::MIP_THREADS_SOLVE.with(|c| c.set(prev_mts));
    // (サブ MIP の終わりでは出さない: 同じスレッドの外側の計時の途中の値になる。analysis/proofprop_20261123)
    if env_str!("ENOMOTO_MIP_XPROF").is_some() && (!params.submip || env_str!("ENOMOTO_MIP_DEBUG_AS_SUBMIP").is_some()) {
        crate::simplex::slope_intercept_dual::xprof("tail");
        // どのスレッドの計時か (スレッドごとに貯めるので、同じスレッドで 2 回出れば後の方が全部を含む)
        eprintln!("XPROFBLOCK {:?}", std::thread::current().id());
        for (l, ns) in crate::simplex::slope_intercept_dual::xprof_take() {
            eprintln!("XPROF {l:10} {:10.1} ms", ns as f64 / 1e6);
        }
        // 木を分け合う従のスレッドの合計 (analysis/proofprop_20261123)
        for (l, ns) in crate::simplex::slope_intercept_dual::xprof_workers_take() {
            eprintln!("XPROFW {l:10} {:10.1} ms", ns as f64 / 1e6);
        }
    }
    // 診断 `ENOMOTO_MIP_NODEPROF` (analysis/effaudit_20261204): 外側の求解の木の区間計時と回数 (再スタートで入れ子になれば、出すたびに消すので和が全体)
    if !params.submip {
        nodeprof::report();
    }
    // 診断 `ENOMOTO_DEBUG_TICKSUM` (analysis/lpgap_20261126 の 9.8 節): このスレッドの分解の数と ticks の部分ごとの数 (lpit は LP の反復) と重み付きの合計
    if env_str!("ENOMOTO_DEBUG_TICKSUM").is_some() && !params.submip {
        let raw = crate::ticks::raw();
        let parts: Vec<String> = (0..crate::ticks::NK).map(|k| format!("{}={}", crate::ticks::NAMES[k], raw[k])).collect();
        eprintln!("TICKSUM builds={} total={:.4e} {}", crate::simplex::lu::LU_BUILDS.with(|c| c.get()), crate::ticks::total(), parts.join(" "));
    }
    let s = p.sense_sign;
    let mut r = r;
    // 最後の研磨で値が上がり、「最適」の証明が崩れた回の、研磨の前の値 (下の `ENOMOTO_T_MIP_RISE_RESOLVE`)
    let mut risen: Option<f64> = None;
    // 返す解を研磨し、目的値を誤差補償つきの和で計算し直す ([`polish_solution`])
    if r.status != MipStatus::Unbounded {
        if let Some(x) = r.x.as_mut() {
            // `ENOMOTO_MIP_LATE_NO_RESOLVE`: 時間を使い切っていれば研磨の LP は解かない (整数の丸めと目的値の計算し直しだけ)。
            // 研磨は元の問題の前処理 + LP で 0.2-0.35 秒かかり、時間の上限の超過の残りの大半だった (uccase12・physiciansched6-2)
            // `ENOMOTO_MIP_POLISH_STRICT` (2026-11-25 から既定。analysis/nattai_20261125/): 時間を使い切っていても研磨し、研磨の LP に期限を渡さない。
            // 時間切れの回の暫定解は研磨されず、B&B の LP の許容誤差の範囲の違反 (行ごとには 1e-6 以下) が積もって、目的値が本当の値より
            // 低いまま返っていた (neos-5188808-nattai: 0.12230 と返した解の整数を固定した LP は 0.12240、既知の最適値 0.110284 より良い 0.110186 も返した)
            // `ENOMOTO_MIP_POLISH_WARM`: 返す解は木の求解の終わりに問題の空間で研磨してあるので、ここは既定と同じ扱い (時間を使い切って
            // いれば解かない・期限を渡す) にし、取り替えなければ木の求解の終わりに置いた漏れの見積り ([`WARM_LEAK`]) を足す
            let warm = polish_strict() && polish_warm_mode() > 0;
            let strict = polish_strict() && !warm;
            // 期限は solve_mip の入口から数える (求解に渡す残りの秒 `left` と同じ時計。`t_solve` から数えると、入口から `t_solve` までの
            // 問題の組み立ての秒 (square47 で 1.3 秒) だけ研磨が上限を越えうる。analysis/hybrid_20261202 41 節)
            let late = !strict && env_def!("ENOMOTO_MIP_LATE_NO_RESOLVE", "1").is_some() && t_entry.elapsed().as_secs_f64() >= params.time_limit;
            // `ENOMOTO_MIP_POLISH_DEADLINE` (既定 1、`=0` で以前の形 = 期限なし): 研磨の LP に求解の期限 (始め + 時間の上限) を渡し、
            // 間に合わなければ研磨しない (整数の丸めと目的値の計算し直しだけ)。dano3_3 では MIP が 50〜52 秒で最適で終わった後、整数を固定した
            // LP を基底なしの単体法で解くのに 16〜17 秒かかり、60 秒の上限を越えて 66〜69 秒で返っていた (analysis/ipmx_harm_20261106.md)
            let dl = (!strict && env_def!("ENOMOTO_MIP_POLISH_DEADLINE", "1").is_some() && params.time_limit.is_finite())
                .then(|| t_entry + std::time::Duration::from_secs_f64(params.time_limit.clamp(0.0, 1e9)));
            let z_tree = exact_objective(&p, x);
            let x0 = warm.then(|| x.clone());
            let mut z = crate::cancel::with_deadline(dl, || polish_solution(variables, objective, constraints, &p, x, !late));
            if let Some(x0) = x0 {
                use std::sync::atomic::Ordering;
                let leak = f64::from_bits(WARM_LEAK.load(Ordering::Relaxed));
                // 研磨が整数の丸めだけ (連続列が変わらない) なら、漏れは残っている
                let same = (0..p.n).all(|j| p.is_int[j] || x[j] == x0[j]);
                // `ENOMOTO_MIP_RAWOBJ` (既定入、`=0`・`off` で前の形): 返す目的値は返す解 x の元の問題の目的値 c^T x (上の `polish_solution` の
                // 誤差補償つきの和、最小化形。最大化は下の `s` で戻す) のままにし、漏れの見積りを足さない (返す x と値をそろえる。
                // 下界は下の `min(z)` で c^T x を越えない。analysis/closedgap_20261222 の 5・7 節)。
                // 最適と返すときの証明は c^T x に対しても成り立つ: 木は見積りの入った値 z' (>= c^T x、見積りは 0 以上) で刈ったので、
                // 刈りの上限 lim(z') >= lim(c^T x)。刈った枝 (下界 >= lim(z')) は lim(c^T x) でも刈られる枝なので、c^T x より許容を越えて
                // 良い解はどの枝にもない
                if same && leak > 0.0 && !rawobj_on() {
                    z += leak;
                }
                if solver::end_diag() || params.verbose || env_str!("ENOMOTO_MIP_POLISH_STATS").is_some() {
                    eprintln!(
                        "MIP: POLISH_WARM: LPs {} (replaced {}, not solved {}), leak estimates {}, {:.3}s, {} iters; uncertain estimates in the tree {}; uncertain at the end {} (returned the verified solution {}, polished without the deadline {} in {:.3}s); final leak estimate {leak:.3e} ({})",
                        WARM_POLISH[0].load(Ordering::Relaxed),
                        WARM_POLISH[1].load(Ordering::Relaxed),
                        WARM_POLISH[2].load(Ordering::Relaxed),
                        WARM_POLISH[3].load(Ordering::Relaxed),
                        WARM_POLISH[4].load(Ordering::Relaxed) as f64 / 1e9,
                        WARM_POLISH[5].load(Ordering::Relaxed),
                        WARM_POLISH[6].load(Ordering::Relaxed),
                        WARM_POLISH[7].load(Ordering::Relaxed),
                        WARM_POLISH[8].load(Ordering::Relaxed),
                        WARM_POLISH[9].load(Ordering::Relaxed),
                        WARM_POLISH[10].load(Ordering::Relaxed) as f64 / 1e9,
                        if same && !rawobj_on() { "added" } else if same { "not added: RAWOBJ" } else { "not added: polished" }
                    );
                }
            }
            if (solver::end_diag() || params.verbose) && polish_keep_on() {
                let c: Vec<u64> = POLISH_KEEP_STATS.iter().map(|c| c.load(std::sync::atomic::Ordering::Relaxed)).collect();
                eprintln!("MIP: POLISH_KEEP: given {}, fell back {}, fixed columns kept in the basis {}, tight cut rows exchanged {}, stopped against the cold work {}", c[0], c[1], c[2], c[3], c[4]);
            }
            if (solver::end_diag() || params.verbose) && solver::FINALCHK_STATS.iter().any(|c| c.load(std::sync::atomic::Ordering::Relaxed) > 0) {
                let c: Vec<u64> = solver::FINALCHK_STATS.iter().map(|c| c.load(std::sync::atomic::Ordering::Relaxed)).collect();
                eprintln!("MIP: FINALCHK: returned the unverified solution after a direct check {} (within rounding) + {} (within the tolerance), capped polish LPs {}", c[0], c[1], c[2]);
            }
            if solver::end_diag() || params.verbose {
                eprintln!("MIP: polished the solution ({:.2}s)", t_solve.elapsed().as_secs_f64());
            }
            if polish_strict_mode() >= 2 && (solver::end_diag() || params.verbose || env_str!("ENOMOTO_MIP_POLISH_STATS").is_some()) {
                use std::sync::atomic::Ordering;
                eprintln!(
                    "MIP: POLISH_STRICT=2: incumbent polishes {} (replaced {}), {:.3}s; polished on acceptance (POLISH_NEED) {}",
                    INC_POLISH[0].load(Ordering::Relaxed),
                    INC_POLISH[1].load(Ordering::Relaxed),
                    INC_POLISH[2].load(Ordering::Relaxed) as f64 / 1e9,
                    NEED_POLISH[0].load(Ordering::Relaxed)
                );
                eprintln!("{}", origchk::stats_line());
            }
            // 診断: 木が返した値・下界と、返した点の値、研磨の後の値
            if env_str!("ENOMOTO_DEBUG_BESTGUARD").is_some() && !params.submip {
                eprintln!("FINALPOLISH: status {:?} tree objective {:?} bound {:.10e}, point {z_tree:.10e}, polished {z:.10e}", r.status, r.objective, r.best_bound);
            }
            // 木が枝を閉じたのは木の返した値 (受け取りの場で元の問題で直した値を含む)。返す点の値がそれより悪いときも、証明は崩れている
            // ([`pair_raised`] で点を替えられなかった回。`ENOMOTO_T_MIP_PAIR_VALUE=0` で点の値だけを見る前の形)
            let z_tree = if tunable!("ENOMOTO_T_MIP_PAIR_VALUE", 1usize, usize) != 0 { r.objective.map_or(z_tree, |v| v.min(z_tree)) } else { z_tree };
            if r.status == MipStatus::Optimal && z - z_tree > proof_tol((params.abs_gap, params.rel_gap), z_tree) {
                risen = Some(z_tree);
            }
            // ギャップの指定があれば、最適でも下界は木が証明した値のまま ([`solver::Solver::closed_bound`])
            if r.status == MipStatus::Optimal && !params.gap_given() {
                r.best_bound = z;
            } else {
                r.best_bound = r.best_bound.min(z);
            }
            r.objective = Some(z);
        }
    }
    // `ENOMOTO_T_MIP_RISE_RESOLVE` (既定 1): 木は「これより良い解はない」を研磨の前の値で証明している。元の問題での研磨で値がギャップの許容を
    // 越えて上がったら、その点は元の行を破って良く見えていただけで、間にもっと良い解がありうる。前処理なしで (丸めの余裕を数える慎重な形で)
    // 解き直し、それも崩れるなら「最適」と言わない (fuzz_smallcoef 種 664: 成分ごとに解いた点をつなぐと元の行を 5.0 破り、研磨で
    // 27625 -> 45853 に上がったまま「最適」と返していた。最適は 27648)
    // 解を持ったまま「結論なし」で終わったときも同じ道で解き直す: 研磨で値が上がって木の求解の終わりに「最適」を取り下げた回 (fuzz_smallcoef の種 193・1100)
    // や、前処理の後の問題が元の問題と食い違い、確かめで落ちた点が残って証明が閉じない回 (lp_fuzz_wide の MIP の種 325・1748)。
    // 慎重な解き直しの答えなら繰り返さない (`ENOMOTO_T_MIP_FEASABS` では繰り返す)
    let unproved = !params.submip && r.status == MipStatus::NotSolved && r.x.is_some() && left(params.time_limit) > 0.0 && (!careful_done || problem::feas_abs_on());
    if unproved && risen.is_none() {
        risen = r.objective.map(|z| z.min(r.best_bound));
    }
    if let Some(zt) = risen.filter(|_| !params.submip && tunable!("ENOMOTO_T_MIP_RISE_RESOLVE", 1usize, usize) != 0) {
        if params.verbose || env_str!("ENOMOTO_DEBUG_BESTGUARD").is_some() {
            let why = if unproved { "the search ended without a proof" } else { "the final polish raised the optimal objective" };
            eprintln!("MIP: RISE_RESOLVE: {why} {zt:.10e} -> {:.10e}: solving again without presolve ({:.2}s)", r.objective.unwrap_or(f64::NAN), t_entry.elapsed().as_secs_f64());
        }
        let mut r2 = patch_user_cutoff(careful_np(&p, r.x.clone(), true), params.cutoff, params.verbose);
        let mut proved = r2.status == MipStatus::Optimal;
        if let Some(x) = r2.x.as_mut() {
            let zt2 = exact_objective(&p, x);
            // 解き直しが時間を使い切っていることがあるので、この研磨にも求解の期限を渡す (前は期限なし。analysis/snpover_20261226 の 9 節)。
            // 期限に掛かったら値を確かめられていないので、証明できたとは言わない
            let dl = params.time_limit.is_finite().then(|| t_entry + std::time::Duration::from_secs_f64(params.time_limit.clamp(0.0, 1e9)));
            let past = || dl.is_some_and(|d| std::time::Instant::now() >= d);
            let z2 = if past() { zt2 } else { crate::cancel::with_deadline(dl, || polish_solution(variables, objective, constraints, &p, x, true)) };
            proved &= !past() && z2 - zt2 <= proof_tol((params.abs_gap, params.rel_gap), zt2) && p.is_feasible(x, domain::FEASTOL);
            r2.objective = Some(z2);
        }
        let better = |a: &Option<f64>, b: &Option<f64>| a.unwrap_or(f64::INFINITY) < b.unwrap_or(f64::INFINITY);
        let status = if matches!(r2.status, MipStatus::TimeLimit | MipStatus::NodeLimit) { r2.status } else { MipStatus::NotSolved };
        let (nodes, lp_iterations) = (r.nodes + r2.nodes, r.lp_iterations + r2.lp_iterations);
        // 解き直しの証明があり、前の解の方がそれより良いという矛盾もなければ、解き直しの答えを使う
        // (`FEASABS`: 前の解が元の行を絶対値で許容より大きく破る (丸めの幅の内で通った) なら、良く見えていても矛盾とみない)
        let beyond_tol = unproved && problem::feas_abs_on() && r.x.as_ref().is_some_and(|x| max_violation(&p, x) > domain::FEASTOL);
        r = if proved && (beyond_tol || r.objective.unwrap_or(f64::INFINITY) >= r2.objective.unwrap_or(f64::NAN) - proof_tol((params.abs_gap, params.rel_gap), r2.objective.unwrap_or(f64::NAN))) {
            let z2 = r2.objective.unwrap();
            solver::MipResult { best_bound: if params.gap_given() { r2.best_bound.min(z2) } else { z2 }, ..r2 }
        } else {
            // 証明なしで終わった後の解き直しの下界は、それだけで証明できている (前の求解の下界で下げない)。解があるのに「実行不能」という
            // 矛盾で終わった解き直しの下界 (+∞) は使わない
            let best_bound = if !unproved {
                r2.best_bound.min(zt)
            } else if r2.best_bound < f64::INFINITY {
                r2.best_bound.min(r.objective.unwrap_or(f64::INFINITY)).min(r2.objective.unwrap_or(f64::INFINITY))
            } else {
                f64::NEG_INFINITY
            };
            solver::MipResult { status, best_bound, ..if better(&r2.objective, &r.objective) { r2 } else { r } }
        };
        (r.nodes, r.lp_iterations) = (nodes, lp_iterations);
    }
    // `ENOMOTO_T_MIP_EXCLUDE` (既定 32 = 解く回数の上限、0 で使わない): 上の解き直しも「結論なし」で終わったら、手元の解の整数の選び方を除いた
    // 残り ([`Part::without`]) を解く。大 M の行では許容の内の破れが目的値をギャップの許容より大きく動かし、木は同じ選び方の良く見える点の値で
    // 枝を閉じるので、何度解き直しても研磨で値が上がって証明が崩れる (analysis/control30_20261228/fuzz_switch.py の種 2734)。除いた選び方の値は整数を固定した
    // LP の最適値で決まるので、残りの下界が一番良い値に届けば「最適」と言える
    let rounds = tunable!("ENOMOTO_T_MIP_EXCLUDE", 32usize, usize);
    let mut excluded = false;
    if rounds > 0 && !params.submip && r.status == MipStatus::NotSolved && r.x.is_some() && !params.cutoff.is_finite() && p.is_int.iter().any(|&b| b) {
        // 整数を固定した LP の最適解とその値 (解けない・元の問題の許容を破るなら `None`)
        let settle = |x: &[f64]| -> Option<(f64, Vec<f64>)> {
            let fixed: Vec<VariableData> = variables
                .iter()
                .enumerate()
                .map(|(j, v)| if p.is_int[j] { VariableData { vtype: VarType::Continuous, lb: x[j].round(), ub: x[j].round() } } else { v.clone() })
                .collect();
            let dl = params.time_limit.is_finite().then(|| t_entry + std::time::Duration::from_secs_f64(params.time_limit.clamp(0.0, 1e9)));
            let s = crate::cancel::with_deadline(dl, || solve_lp(&fixed, objective, constraints, RootSolver::Simplex, LpOptions::default()));
            let mut y = s.x.filter(|_| s.status == Status::Optimal)?;
            for j in (0..p.n).filter(|&j| p.is_int[j]) {
                y[j] = x[j].round();
            }
            p.is_feasible(&y, domain::FEASTOL).then(|| (exact_objective(&p, &y), y))
        };
        let within = |z: f64, lb: f64| z - lb <= proof_tol((params.abs_gap, params.rel_gap), z);
        // 残りの部分 (整数列の範囲と足した行) と、その中で見つけた点 (まだ解いていなければ `None`)
        let mut parts = vec![(Part { lo: p.col_lo.clone(), up: p.col_up.clone(), rows: Vec::new() }, r.x.clone())];
        let mut best: Option<(f64, Vec<f64>)> = None;
        let (mut lb_all, mut solves, mut iters) = (f64::INFINITY, 0usize, 0u64);
        // 手間の上限 (LP の反復): ここまでの求解の 4 倍と 1 万
        let cap = 4 * r.lp_iterations as u64 + 10_000;
        let proved = loop {
            let Some((part, x)) = parts.pop() else { break true };
            if let Some(x) = x {
                let Some(s) = settle(&x) else { break false };
                if best.as_ref().is_none_or(|b| s.0 < b.0) {
                    best = Some(s);
                }
                let Some(rest) = part.without(&p.is_int, &x) else { break false };
                parts.extend(rest.into_iter().map(|q| (q, None)));
                continue;
            }
            let z = best.as_ref().map_or(f64::INFINITY, |b| b.0);
            if solves >= rounds || iters > cap || left(params.time_limit) <= 0.0 {
                break false;
            }
            let (mut rows, mut lo, mut up) = ((*p.rows).clone(), p.row_lo.clone(), p.row_up.clone());
            for (row, rhs) in &part.rows {
                rows.push(row.clone());
                lo.push(*rhs);
                up.push(f64::INFINITY);
            }
            let q = MipProblem::from_rows(part.lo.clone(), part.up.clone(), p.cost.clone(), p.offset, p.sense_sign, p.is_int.clone(), rows, lo, up);
            let r2 = careful_np(&q, None, true);
            solves += 1;
            iters += r2.lp_iterations as u64;
            (r.nodes, r.lp_iterations) = (r.nodes + r2.nodes, r.lp_iterations + r2.lp_iterations);
            // この部分のすべての選び方の下界
            let lb = match r2.status {
                MipStatus::Infeasible => f64::INFINITY,
                MipStatus::Optimal => r2.best_bound.min(r2.objective.unwrap_or(f64::NEG_INFINITY)),
                _ => f64::NEG_INFINITY,
            };
            let done = within(z, lb);
            if params.verbose || env_str!("ENOMOTO_DEBUG_BESTGUARD").is_some() {
                eprintln!("MIP: EXCLUDE: solve {solves}: best settled {z:.10e}, a part of the other integer choices {:?} bound {lb:.10e}: {}, {} parts left", r2.status, if done { "closed" } else { "not closed" }, parts.len());
            }
            if done {
                lb_all = lb_all.min(lb);
            } else if r2.x.is_some() {
                parts.push((part, r2.x));
            } else {
                break false;
            }
        };
        if let Some((z, x)) = best.filter(|_| proved) {
            excluded = true;
            r = solver::MipResult { status: MipStatus::Optimal, objective: Some(z), best_bound: if params.gap_given() { lb_all.min(z) } else { z }, x: Some(x), ..r };
        }
    }
    if !params.submip {
        // 確かめる時間がなくて退けた点があれば、木を閉じていても「最適」「実行不能」とは言わない ([`origchk::late_min`])
        if let Some(zl) = origchk::late_min(params.chain_id) {
            if matches!(r.status, MipStatus::Optimal | MipStatus::Infeasible | MipStatus::InfeasibleOrUnbounded) {
                r.status = MipStatus::TimeLimit;
            }
            r.best_bound = r.best_bound.min(zl);
        }
        r = best_guard(&p, r, &params, excluded);
    }
    // `ENOMOTO_MIP_BOUND_STEP` (試作、既定では使わない): 元の問題の目的値が刻みの格子 (`offset + k * step`) にしか乗らなければ、
    // 報告の下界を格子の点に切り上げる (木の中の切り上げ [`solver::Solver::step_lb`] は前処理後の問題の刻みで行う。こちらは
    // 前処理・後処理の修復・再スタートを通った後の値に、元の問題で確かな刻みを当てる)。切り上げた下界が暫定解の値に届けば最適
    // 下界がまだ無限なら切り上げても変わらない。列の多い問題では刻みの計算だけで 0.9 秒かかる (supportcase19、列 143 万。analysis/snpover_20261226 の 9 節)
    if solver::bound_step_on() && !params.submip && r.best_bound.is_finite() && matches!(r.status, MipStatus::TimeLimit | MipStatus::NodeLimit | MipStatus::NotSolved) {
        // 試作 `ENOMOTO_MIP_OBJINT` の `c`: 元の問題でも、HO2 の暗黙の整数・固定の列・有界な連続部の範囲 ([`solver::ObjLat`]) で切り上げる
        let lat = if solver::objint('c') { solver::ObjLat::of(&p, &p.implied_integers_ho2(), &p.col_lo, &p.col_up) } else { None };
        let st = match lat {
            Some(l) => Some((l.s, l.round_up(r.best_bound))),
            None => p.objective_step().map(|step| (step, solver::round_lb_to_step(r.best_bound, step, p.offset))),
        };
        if let Some((step, lb)) = st {
            match r.objective {
                Some(z) => {
                    r.best_bound = lb.min(z).max(r.best_bound.min(z));
                    if lb >= z && r.status != MipStatus::NotSolved {
                        if params.verbose {
                            eprintln!("MIP: the lower bound {:.10e} rounded up by the objective step {step} reaches the incumbent {z:.10e}; optimal", r.best_bound);
                        }
                        r.status = MipStatus::Optimal;
                        r.best_bound = z;
                    }
                }
                None => r.best_bound = lb,
            }
        }
    }
    // 非有界なら目的値・解は返さない (見つけた実行可能解は最適ではない)
    let unbounded = r.status == MipStatus::Unbounded;
    let objective_value = if unbounded { None } else { r.objective.map(|z| s * z) };
    let gap = match r.objective {
        Some(z) if r.best_bound.is_finite() => ((z - r.best_bound).max(0.0)) / z.abs().max(1.0),
        Some(_) if r.status == MipStatus::Optimal => 0.0,
        _ => f64::INFINITY,
    };
    let (first_sol, root_bound, root_lp) = RUN_STATS.lock().map(|st| (st.first_sol, st.root_bound, st.root_lp)).unwrap_or((None, None, None));
    let summary = MipSummary {
        best_bound: s * r.best_bound,
        gap,
        nodes: r.nodes,
        lp_iterations: r.lp_iterations,
        root_bound: root_bound.map_or(f64::NAN, |z| s * z),
        root_lp_value: root_lp.map_or(f64::NAN, |(z, _)| s * z),
        root_lp_time: root_lp.map_or(f64::NAN, |(_, t)| t),
        // 打ち切り値より良くない最初の解は数えない (返す解と揃える、[`patch_user_cutoff`])
        first_solution_time: first_sol.filter(|&(_, z)| params.submip || !at_or_above(z, params.cutoff)).map_or(f64::NAN, |(t, _)| t),
        first_solution_objective: first_sol.filter(|&(_, z)| params.submip || !at_or_above(z, params.cutoff)).map_or(f64::NAN, |(_, z)| s * z),
    };
    let status = match r.status {
        MipStatus::Optimal => Status::Optimal,
        MipStatus::Infeasible => Status::Infeasible,
        MipStatus::Unbounded => Status::Unbounded,
        MipStatus::InfeasibleOrUnbounded => Status::InfeasibleOrUnbounded,
        // `ENOMOTO_MIP_MEMCAP` の段階 3 で止めたなら、時間切れではなくメモリでの打ち切りとして返す (analysis/notsolved4t_20261212)
        MipStatus::TimeLimit if !params.submip && solver::MEMCAP_STOPPED.load(std::sync::atomic::Ordering::Relaxed) => Status::MemoryLimit,
        MipStatus::TimeLimit => Status::TimeLimit,
        MipStatus::NodeLimit => Status::NodeLimit,
        MipStatus::NotSolved => Status::NotSolved,
    };
    // 大きな問題 (元の問題と、その写し) の解放を返す道から外し、別のスレッドで落とす。関数の終わりで落とすと、square47 (非零 2733 万) の
    // 1T・60 秒で解放に 0.1〜0.2 秒かかり、時間の上限を越えていた (analysis/hybrid_20261202 31 節)
    drop_off_thread((p, canon, vub, bigm));
    // 診断 `ENOMOTO_MIP_DYNCOUNT` (analysis/dynparam_20261223): 上限・閾値に当たった回数の 1 行
    if let Some(l) = dyncount_pre::line() {
        eprintln!("{l}");
    }
    if let Some(l) = dyncount::line() {
        eprintln!("{l}");
    }
    if let Some(l) = dyncount_cuts::line() {
        eprintln!("{l}");
    }
    // 診断 `ENOMOTO_MIP_DIAG_S3SHADOW` ([`s3shadow`]): 連続列の締めの幅の下限が捨てている締めの影の伝播の数え
    if let Some(l) = s3shadow::line() {
        eprintln!("{l}");
    }
    // 診断 `ENOMOTO_MIP_SBLPP_DIAG` (analysis/sblpp_20261223): 強分枝の両側の子の被約費用の共通の締めの数え
    if let Some(l) = sblpp::line() {
        eprintln!("{l}");
    }
    if let Some(l) = sblpp::proto_line() {
        eprintln!("{l}");
    }
    if params.verbose {
        crate::simplex::slope_intercept_dual::rangechk_summary();
        eprintln!("MIP: solve_mip ends {:.2}s after its entry", t_entry.elapsed().as_secs_f64());
    }
    SolveResult { status, objective: objective_value, x: if unbounded { None } else { r.x }, node_limit_hit: r.status == MipStatus::NodeLimit, mip: Some(summary) }
}

/// 誤差補償つき (Neumaier) の和。
fn exact_sum(it: impl Iterator<Item = f64>) -> f64 {
    let (mut sum, mut comp) = (0.0f64, 0.0f64);
    for v in it {
        let t = sum + v;
        comp += if sum.abs() >= v.abs() { (sum - t) + v } else { (v - t) + sum };
        sum = t;
    }
    sum + comp
}

/// 元の問題での点 `x` の境界・行の違反の最大値 (行の活動量は誤差補償つきの和)。
fn max_violation(p: &MipProblem, x: &[f64]) -> f64 {
    // NaN の違反は無限とする (`f64::max` は NaN を捨てるので、そのままでは NaN を含む点の違反が 0 になり、研磨の採否で通ってしまう)
    let upd = |v: f64, d: f64| if d.is_nan() { f64::INFINITY } else { v.max(d) };
    let mut v = 0.0f64;
    for j in 0..p.n {
        v = upd(upd(v, p.col_lo[j] - x[j]), x[j] - p.col_up[j]);
    }
    for (i, row) in p.rows.iter().enumerate() {
        let a = exact_sum(row.iter().map(|&(j, c)| c * x[j]));
        v = upd(upd(v, p.row_lo[i] - a), a - p.row_up[i]);
    }
    v
}

/// 点 `x` の行の破れ (誤差補償つきの和) が、倍精度で書いた値の丸め `ε (|右辺| + Σ_連続列 |a_j x_j|)` の内か。整数列の値は厳密なので、その項 (大 M の行の
/// `M w`) は丸めに数えない: 数えると、M = 1e7 の行を 1e-8 破って良く見える点まで丸めの内になる
fn within_roundoff(p: &MipProblem, x: &[f64]) -> bool {
    (0..p.n).all(|j| x[j] >= p.col_lo[j] && x[j] <= p.col_up[j])
        && p.rows.iter().enumerate().all(|(i, row)| {
            let a = exact_sum(row.iter().map(|&(j, c)| c * x[j]));
            let mag: f64 = row.iter().filter(|&&(j, _)| !p.is_int[j]).map(|&(j, c)| (c * x[j]).abs()).sum();
            [p.row_lo[i] - a, a - p.row_up[i]].iter().zip([p.row_lo[i], p.row_up[i]]).all(|(&d, b)| d <= if b.is_finite() { f64::EPSILON * (b.abs() + mag) } else { 0.0 })
        })
}

/// 受け取る暫定解 `x` (漏れの見積り `est`) を、返す前の 1 回だけの研磨 (`ENOMOTO_MIP_POLISH_FINAL`) の既定でもこの場で研磨するか
/// (HIGHSFIX、analysis/highsfix_20261211、利用者の判断 2026-12-11)。新しい閾値を置かず、丸めの量そのもので決める:
/// 漏れの見積りが目的値の計算の丸め `4 ε (|定数| + Σ|c_j x_j|)` を越える、またはある行・境界の違反がその行の計算の丸め
/// `4 ε (|右辺| + Σ|a_j x_j|)` を越える (許容の内でも、丸めでは説明できない破れがある) とき。どちらでもない解 (LP の頂点をそのまま
/// 取った解など、ふつうの問題のほとんど) は以前どおり研磨しない。`ENOMOTO_T_POLISH_NEED=0` で使わない
pub(super) fn needs_polish(p: &MipProblem, x: &[f64], est: f64) -> bool {
    if tunable!("ENOMOTO_T_POLISH_NEED", 1usize, usize) == 0 {
        return false;
    }
    let why = polish_reason(p, x, est);
    // 診断 `ENOMOTO_MIP_POLISH_STATS` の `v`: どの判定が研磨を求めたか (見積り・列・行、番号、量、境界または右辺、計算の大きさ)
    if let Some((k, i, v, b, mag)) = why {
        if env_str!("ENOMOTO_MIP_POLISH_STATS").is_some_and(|s| s.contains('v')) {
            eprintln!("MIP: POLISH_NEED: {k} {i} amount {v:.3e} bound {b:.6e} magnitude {mag:.3e}");
        }
    }
    why.is_some()
}

/// 試作 `ENOMOTO_MIP_POLISH_ROOT` の `e` ([`solver::polish_root`]): 破れが丸めの差だけなら研磨の LP を解かずに済ませる。連続列の値を境界に切り詰め
/// (境界 0 の列の −1.7e-17 など)、行の破れは次の丸めの幅で見る。決め打ちの値はない。
/// - その行の `k` 項の和の丸め `(k + 4) ε (|右辺| + Σ|a_j x_j|)`
/// - 列の値が受け継いだ丸め `Σ|a_j| δ_j`。`δ_j` は、列 j の出る行 i の計算の丸め `(k_i + 4) ε (|右辺_i| + Σ_l|a_il x_l|)` を行の最大の係数の大きさ
///   で割った値の最大 (列の値は、出ている行の計算から決まる。`|a_ij|` で割ると小さい係数の列で幅が膨らみ、許容の内でずれた解
///   (fuzz_smallcoef 種 1463) を通しうるので、狭い側の最大の係数で割る)
///
/// 見積り `est` の判定は [`needs_polish`] と同じ。切り詰めた点が判定に掛からなければ、その点を返す
pub(super) fn clamp_roundoff(p: &MipProblem, x: &[f64], est: f64) -> Option<Vec<f64>> {
    let eps = f64::EPSILON;
    let y: Vec<f64> = (0..p.n).map(|j| if p.is_int[j] { x[j] } else { x[j].max(p.col_lo[j]).min(p.col_up[j]) }).collect();
    if est > 4.0 * eps * (p.offset.abs() + (0..p.n).map(|j| (p.cost[j] * y[j]).abs()).sum::<f64>()) {
        return None;
    }
    // 行ごとの (活動量, 丸めの幅)
    let mut act = Vec::with_capacity(p.m);
    let mut delta = vec![0.0f64; p.n];
    for i in 0..p.m {
        let (mut a, mut mag, mut big) = (0.0f64, 0.0f64, 0.0f64);
        for &(j, c) in &p.rows[i] {
            a += c * y[j];
            mag += (c * y[j]).abs();
            big = big.max(c.abs());
        }
        let b = [p.row_lo[i], p.row_up[i]].iter().filter(|v| v.is_finite()).fold(0.0f64, |m, v| m.max(v.abs()));
        let w = (p.rows[i].len() as f64 + 4.0) * eps * (b + mag);
        if big > 0.0 {
            for &(j, _) in &p.rows[i] {
                if !p.is_int[j] {
                    delta[j] = delta[j].max(w / big);
                }
            }
        }
        act.push((a, w));
    }
    for i in 0..p.m {
        let (a, w) = act[i];
        let v = (p.row_lo[i] - a).max(a - p.row_up[i]);
        if v > w && v > w + p.rows[i].iter().map(|&(j, c)| c.abs() * delta[j]).sum::<f64>() {
            return None;
        }
    }
    Some(y)
}

/// [`needs_polish`] の判定の本体: 研磨の要る最初の理由 (種類, 番号, 量, 境界または右辺, 計算の大きさ)
fn polish_reason(p: &MipProblem, x: &[f64], est: f64) -> Option<(&'static str, usize, f64, f64, f64)> {
    let eps4 = 4.0 * f64::EPSILON;
    let obj_mag = p.offset.abs() + (0..p.n).map(|j| (p.cost[j] * x[j]).abs()).sum::<f64>();
    if est > eps4 * obj_mag {
        return Some(("estimate", 0, est, 0.0, obj_mag));
    }
    for j in 0..p.n {
        if x[j] < p.col_lo[j] - eps4 * p.col_lo[j].abs() {
            return Some(("column lower", j, p.col_lo[j] - x[j], p.col_lo[j], x[j].abs()));
        }
        if x[j] > p.col_up[j] + eps4 * p.col_up[j].abs() {
            return Some(("column upper", j, x[j] - p.col_up[j], p.col_up[j], x[j].abs()));
        }
    }
    for i in 0..p.m {
        let (mut act, mut mag) = (0.0f64, 0.0f64);
        for &(j, a) in &p.rows[i] {
            act += a * x[j];
            mag += (a * x[j]).abs();
        }
        let lo = p.row_lo[i];
        let up = p.row_up[i];
        if lo.is_finite() && act < lo - eps4 * (lo.abs() + mag) {
            return Some(("row lower", i, lo - act, lo, mag));
        }
        if up.is_finite() && act > up + eps4 * (up.abs() + mag) {
            return Some(("row upper", i, act - up, up, mag));
        }
    }
    None
}

/// [`needs_polish`] の集計: [0] 受け取る場で研磨した解の数
pub(super) static NEED_POLISH: [std::sync::atomic::AtomicU64; 1] = [const { std::sync::atomic::AtomicU64::new(0) }; 1];

/// 最小化形の目的値 (定数項込み) を誤差補償つきの和で計算する。
fn exact_objective(p: &MipProblem, x: &[f64]) -> f64 {
    exact_sum(std::iter::once(p.offset).chain((0..p.n).map(|j| p.cost[j] * x[j])))
}

/// 返す解の研磨: 整数変数をちょうどの整数に丸め、連続変数があれば整数変数をその値に固定した元の問題の LP を
/// 解き直して連続変数の値を取り替える。分枝限定法の中の LP は前処理・スケーリング・境界の摂動・許容誤差の
/// 範囲の解を返すので、そのままでは目的値に 1e-12〜1e-9 程度の相対誤差が残る (khb05250, binkar10_1)。
/// 解き直した解は、元の問題の違反 (境界・行) が増えず目的値が悪くならないとき、または違反が真に減って目的値の悪化が
/// 相対 1e-6 以下のときに採る。最小化形の目的値を返す
/// (誤差補償つきの和)。`ENOMOTO_MIP_NO_POLISH` なら丸めと目的値の計算し直しだけ。
/// `ENOMOTO_MIP_POLISH_STRICT` (analysis/nattai_20261125/) の段階: 0 = 使わない、
/// 1 = [`polish_solution`] を時間切れの回でも回し、違反が減る解き直しは目的値が悪くなっても採る、
/// 2 = 1 に加えて、暫定解を受け入れるたびに [`polish_in_problem`] で研磨し、打ち切り値・共有する最良値も研磨した値にする
/// (`ENOMOTO_MIP_POLISH_WARM` の既定では [`polish_in_problem_warm`] で温めて研磨する)。
/// **2026-11-25 に既定にした: 値 `2` (`ENOMOTO_MIP_POLISH_WARM=d` と組)。`0`・`off` で前の動き (使わない)。**
/// 根拠: analysis/polishp_20261125/ の P 58 問 × 種 1〜3 × 1・4 スレッド (1044 回、README の「P 全体での WARM=d の比べ」):
/// 1 スレッド 0.998 [0.989, 1.006]・解けた 118→123、4 スレッド 0.995 [0.979, 1.012]・139→139、食い違い 0、60.5 秒の超過 0。
/// 返す目的値が許容誤差の漏れで本当の値より低くなる問題 (neos-5188808-nattai で 1e-4) を正す
pub(super) fn polish_strict_mode() -> u8 {
    static V: std::sync::OnceLock<u8> = std::sync::OnceLock::new();
    *V.get_or_init(|| match env_def!("ENOMOTO_MIP_POLISH_STRICT", "2") {
        Some(v) if v == "2" => 2,
        Some(_) => 1,
        None => 0,
    })
}

pub(super) fn polish_strict() -> bool {
    polish_strict_mode() >= 1
}

/// `ENOMOTO_MIP_POLISH_STRICT=2` の集計: 研磨した回数、解を取り替えた回数、かかった時間 (ナノ秒)
pub(super) static INC_POLISH: [std::sync::atomic::AtomicU64; 3] = [const { std::sync::atomic::AtomicU64::new(0) }; 3];

/// 範囲つきの行 `lo <= a x <= up` の並びを、LP の入口 (`solve_lp` など) の行 ([`ConstraintRow`]) に直す: `lo == up` なら等式 1 本、
/// そうでなければ有限な側ごとに `>=`・`<=` (この順) の 2 本まで。`cap` は行の数の見込み。研磨・後処理の修復・前処理の代わりの道・
/// 根の LP の前処理つきの解き直しの共通部分 (analysis/unify_20261126 の 1 節の 12)
pub(crate) fn ranged_constraints<'r>(rows: impl Iterator<Item = (&'r [(usize, f64)], f64, f64)>, cap: usize) -> Vec<ConstraintRow> {
    use crate::types::{LinearExpr, RowSense};
    let mut cons = Vec::with_capacity(cap);
    for (row, lo, up) in rows {
        let expr = LinearExpr { coeffs: row.iter().copied().collect(), constant: 0.0 };
        if lo == up {
            cons.push(ConstraintRow { expr, sense: RowSense::Eq, rhs: lo });
            continue;
        }
        if lo.is_finite() {
            cons.push(ConstraintRow { expr: expr.clone(), sense: RowSense::Ge, rhs: lo });
        }
        if up.is_finite() {
            cons.push(ConstraintRow { expr, sense: RowSense::Le, rhs: up });
        }
    }
    cons
}

/// 問題 `p` の行を [`ranged_constraints`] で直したもの
fn problem_constraints(p: &MipProblem) -> Vec<ConstraintRow> {
    ranged_constraints((0..p.m).map(|i| (&p.rows[i][..], p.row_lo[i], p.row_up[i])), p.m)
}

/// 費用 `cost` (0 の列は除く) と定数 `constant` の最小化の目的
pub(crate) fn min_objective(cost: &[f64], constant: f64) -> Objective {
    use crate::types::{LinearExpr, Sense};
    Objective { expr: LinearExpr { coeffs: (0..cost.len()).filter(|&j| cost[j] != 0.0).map(|j| (j, cost[j])).collect(), constant }, sense: Sense::Minimize }
}

/// 整数の組を決めた問題の解き直し ([`refine_fixed`]) の結論
pub(super) enum Refined {
    /// 行の確かめ (`is_feasible`) を通る点
    Feas(Vec<f64>),
    /// ずれの LP が実行不能
    Infeasible,
    /// どちらとも言えない
    Unknown,
}

/// `ENOMOTO_T_MIP_FEASABS` の葉の解き直し: 整数を `x` の値に決め、連続列は `x` からのずれ `d` を変数にした LP を解く。行の右辺は
/// `b - a x` (積と和の誤差を足し戻した 2 倍の精度) になるので、右辺 1e11 の行でも LP の許容が絶対値で効く (反復改良)。3 回まで。
/// 2 回目からは、行を許容 (丸めの幅を含む) の半分だけ緩めたうえで、ずれと右辺を `k` 倍に拡大して解く (LP の許容は行の係数の大きさで割り引かれるので、
/// 係数 1e6 の行では拡大しないと 1e-5 の破れが残る)。「実行不能」は 3 回目の答えだけ信じる
pub(super) fn refine_fixed(p: &MipProblem, x: &[f64]) -> Refined {
    let mut x: Vec<f64> = x.iter().enumerate().map(|(j, &v)| if p.is_int[j] { v.round() } else { v.clamp(p.col_lo[j], p.col_up[j]) }).collect();
    let cont: Vec<usize> = (0..p.n).filter(|&j| !p.is_int[j]).collect();
    let mut at = vec![usize::MAX; p.n];
    for (k, &j) in cont.iter().enumerate() {
        at[j] = k;
    }
    for round in 0..3 {
        // 2 回目からは、呼び手の渡した期限 ([`crate::cancel::with_deadline`]) か止めの合図の後なら続けない (どちらとも言えない。
        // analysis/snpover_20261226 の 9 節)
        if round > 0 && (crate::cancel::deadline_passed() || crate::cancel::halted()) {
            return Refined::Unknown;
        }
        let k = [1.0, 1e3, 1e6][round];
        // 行の緩め: 確かめ (`is_feasible`) の幅「1e-6 + 8ε Σ|a x|」の半分 (右辺 4e14 の行では、倍精度の点の丸めだけで 1 近くずれる。
        // fuzz_smallcoef 種 405)
        let slack: Vec<f64> = p.rows.iter().map(|r| if round == 0 { 0.0 } else { 0.5 * (domain::FEASTOL + 8.0 * f64::EPSILON * r.iter().map(|&(j, a)| (a * x[j]).abs()).sum::<f64>()) }).collect();
        // `b - Σ a x` を誤差つきの和で (TwoSum と FMA の積の誤差)
        let resid = |i: usize, b: f64| -> f64 {
            let (mut s, mut e) = (b, 0.0f64);
            for &(j, a) in &p.rows[i] {
                let t = -a * x[j];
                let te = (-a).mul_add(x[j], -t);
                let n = s + t;
                let bb = n - s;
                e += (s - (n - bb)) + (t - bb) + te;
                s = n;
            }
            s + e
        };
        let mut lo = Vec::with_capacity(p.m);
        let mut up = Vec::with_capacity(p.m);
        for i in 0..p.m {
            lo.push(if p.row_lo[i].is_finite() { resid(i, p.row_lo[i]) } else { p.row_lo[i] });
            up.push(if p.row_up[i].is_finite() { resid(i, p.row_up[i]) } else { p.row_up[i] });
            // 連続列のない行は、ここで決まる
            if !p.rows[i].iter().any(|&(j, a)| a != 0.0 && !p.is_int[j]) && {
                let w = domain::FEASTOL + 8.0 * f64::EPSILON * p.rows[i].iter().map(|&(j, a)| (a * x[j]).abs()).sum::<f64>();
                // 厳密な整数の行は 1 の単位で ([`problem::exact_int_row`])
                let w = if w > 0.5 && problem::introw_on() && p.exact_int_row(i) { 0.5 } else { w };
                lo[i] > w || up[i] < -w
            } {
                return Refined::Infeasible;
            }
        }
        if cont.is_empty() {
            return Refined::Feas(x);
        }
        let rows: Vec<Vec<(usize, f64)>> = p.rows.iter().map(|r| r.iter().filter(|&&(j, _)| !p.is_int[j]).map(|&(j, a)| (at[j], a)).collect()).collect();
        for i in 0..p.m {
            lo[i] = (lo[i] - slack[i]) * k;
            up[i] = (up[i] + slack[i]) * k;
        }
        let q = MipProblem::from_rows(
            cont.iter().map(|&j| (p.col_lo[j] - x[j]) * k).collect(),
            cont.iter().map(|&j| (p.col_up[j] - x[j]) * k).collect(),
            cont.iter().map(|&j| p.cost[j]).collect(),
            0.0,
            1.0,
            vec![false; cont.len()],
            rows,
            lo,
            up,
        );
        let vars: Vec<VariableData> = (0..q.n).map(|k| VariableData { vtype: VarType::Continuous, lb: q.col_lo[k], ub: q.col_up[k] }).collect();
        let r = solve_lp(&vars, &min_objective(&q.cost, 0.0), &problem_constraints(&q), RootSolver::Simplex, LpOptions::default());
        match (r.status, r.x) {
            (Status::Optimal, Some(d)) => {
                for (c, &j) in cont.iter().enumerate() {
                    x[j] = (x[j] + d[c] / k).clamp(p.col_lo[j], p.col_up[j]);
                }
                if p.is_feasible(&x, domain::FEASTOL) {
                    return Refined::Feas(x);
                }
            }
            // ずれの幅が LP の許容 (1e-9) より細いと、実行可能でも「実行不能」になる (fuzz_smallcoef 種 28: 幅 6.6e-10)。拡大した最後の回だけ信じる
            (Status::Infeasible, _) if round == 2 => match infeasible_certified(&q) {
                Ok(()) => return Refined::Infeasible,
                Err(None) => return Refined::Unknown,
                Err(Some(d)) => {
                    for (c, &j) in cont.iter().enumerate() {
                        x[j] = (x[j] + d[c] / k).clamp(p.col_lo[j], p.col_up[j]);
                    }
                    return if p.is_feasible(&x, domain::FEASTOL) { Refined::Feas(x) } else { Refined::Unknown };
                }
            },
            (Status::Infeasible, _) => {}
            (st, _) => {
                if env_str!("ENOMOTO_DEBUG_FEASABS").is_some() {
                    eprintln!("FEASABS: refine: LP {st:?}");
                }
                return Refined::Unknown;
            }
        }
    }
    if env_str!("ENOMOTO_DEBUG_FEASABS").is_some() {
        let bad: Vec<(usize, f64)> = (0..p.m)
            .map(|i| {
                let act: f64 = p.rows[i].iter().map(|&(j, a)| a * x[j]).sum();
                (i, (p.row_lo[i] - act).max(act - p.row_up[i]))
            })
            .filter(|t| t.1 > domain::FEASTOL)
            .take(4)
            .collect();
        eprintln!("FEASABS: refine: still infeasible after 3 rounds, rows {bad:?}");
    }
    Refined::Unknown
}

/// [`refine_fixed`] の「実行不能」を信じてよいか。前処理と単体法の答えは許容誤差つきなので、一から作った LP (前処理なし) を解き、
/// その双対の射線が丸めを外向きに取っても証明になる ([`solver::farkas_gap_outward`]) ときだけ `Ok`。一から作った LP が点を見つけたら
/// `Err(Some(点))`、どちらでもなければ `Err(None)` (葉は開いたまま)。`ENOMOTO_T_REFINE_CERT`: 1 (既定) で確かめる、0 で以前の形
/// (そのまま信じる)、2 は射線が証明にならなくても、一から作った LP も実行不能なら信じる。analysis/widecoef_20261224 の 52 節
fn infeasible_certified(q: &MipProblem) -> Result<(), Option<Vec<f64>>> {
    let level = tunable!("ENOMOTO_T_REFINE_CERT", 1usize, usize);
    if level == 0 {
        return Ok(());
    }
    let mut lp = crate::simplex::mip_lp::TwoStageLp::new_arc(&q.col_lo, &q.col_up, &q.cost, q.rows.arc(), &q.row_lo, &q.row_up);
    let st = lp.solve(&lp::SolveLimits { deadline: crate::cancel::deadline(), ..Default::default() });
    let r = match st {
        lp::LpStatus::Infeasible => {
            let proof = lp.farkas_ray().and_then(|y| solver::farkas_gap_outward(&y, &|i| (q.rows.get(i).map_or(&[][..], |r| &r[..]), q.row_lo[i], q.row_up[i]), &q.col_lo, &q.col_up));
            if proof.is_some() || level == 2 { Ok(()) } else { Err(None) }
        }
        lp::LpStatus::Optimal => Err(Some(lp.col_values())),
        _ => Err(None),
    };
    if env_str!("ENOMOTO_DEBUG_REFINECERT").is_some() {
        eprintln!("REFINECERT: {st:?} {}", match &r { Ok(()) => "trusted", Err(None) => "unknown", Err(Some(_)) => "point" });
    }
    r
}

/// `ENOMOTO_MIP_POLISH_STRICT=2` (試作): 暫定解 `x` (問題 `p` の空間、目的値 `z`) の整数列を固定した `p` を、B&B の LP とは別に
/// 一から (前処理 + 単体法) 解き直す。B&B の LP はカット・境界のずらしの入った問題を許容誤差の範囲で解くので、行ごとには許容誤差以下の違反が
/// 多くの行で積もり、目的値が本当の値より低い暫定解になる (neos-5188808-nattai: 112 行 × 9.5e-7 で 1e-4)。採り方は [`polish_solution`] の
/// 試作と同じ (違反が増えず目的値が悪くならない、または違反が真に減る)。取り替えたら新しい目的値を返す
pub(super) fn polish_in_problem(p: &MipProblem, x: &mut Vec<f64>, z: f64) -> Option<f64> {
    use std::sync::atomic::Ordering;
    if p.is_int.iter().all(|&b| b) {
        return None;
    }
    let t = std::time::Instant::now();
    // `ENOMOTO_T_MIP_FEASABS`: 右辺の大きい行だけを破る点は、先にずれの LP で直す。ふつうの LP の研磨は許容が行の大きさに比例し、別の大きい行を
    // 丸めの幅の内で大きく破って値だけ良く見える点に取り替えることがある (lp_fuzz_wide の MIP の種 1748: 破れ 2.8e-6 → 5.0e-5、値が 3 良く見え、正しい解を刈った)
    if p.only_big_rows_violated(x, domain::FEASTOL) {
        if let Refined::Feas(y) = refine_fixed(p, x) {
            *x = y;
            INC_POLISH[2].fetch_add(t.elapsed().as_nanos() as u64, Ordering::Relaxed);
            return Some(exact_objective(p, x));
        }
    }
    let vars: Vec<VariableData> = (0..p.n)
        .map(|j| {
            let (lb, ub) = if p.is_int[j] { (x[j].round(), x[j].round()) } else { (p.col_lo[j], p.col_up[j]) };
            VariableData { vtype: VarType::Continuous, lb, ub }
        })
        .collect();
    let objective = min_objective(&p.cost, p.offset);
    let cons = problem_constraints(p);
    let r = solve_lp(&vars, &objective, &cons, RootSolver::Simplex, LpOptions::default());
    INC_POLISH[0].fetch_add(1, Ordering::Relaxed);
    let mut out = None;
    // 研磨した点が、右辺の大きい行だけを破って確かめに落ちるか (`ENOMOTO_T_MIP_FEASABS`)
    let mut big_only = false;
    if let (Status::Optimal, Some(mut xn)) = (r.status, r.x) {
        for j in 0..p.n {
            if p.is_int[j] {
                xn[j] = x[j].round();
            }
        }
        let zn = exact_objective(p, &xn);
        let (vo, vn) = (max_violation(p, x), max_violation(p, &xn));
        let scale = z.abs().max(1.0);
        // 絶対の違反の最大は、右辺が 1e10 級の行の丸め (1e-5) が小さい行の本物の違反 (1.5e-6) を隠すので、もとの点が許容の外・解き直した点が許容の内なら
        // 違反の最大によらず取り替える (`ENOMOTO_T_POLISH_FEAS`。scripts/lp_fuzz_wide.py の MIP の種 807: 正しい解を全部拒んでいた)
        let cured = |xn: &[f64]| tunable!("ENOMOTO_T_POLISH_FEAS", 1usize, usize) != 0 && !p.is_feasible(x, domain::FEASTOL) && p.is_feasible(xn, domain::FEASTOL);
        big_only = p.only_big_rows_violated(&xn, domain::FEASTOL);
        let usual = (vn <= vo.max(1e-9) && zn <= z + 1e-9 * scale) || vn < vo;
        if usual || cured(&xn) {
            if !usual {
                crate::presolve::rowerr::count(9);
            }
            *x = xn;
            out = Some(zn);
            INC_POLISH[1].fetch_add(1, Ordering::Relaxed);
        }
    }
    // `ENOMOTO_T_MIP_FEASABS`: 研磨しても行を絶対値で破るなら、ずれの LP で解き直す
    if (big_only || p.only_big_rows_violated(x, domain::FEASTOL)) && !p.is_feasible(x, domain::FEASTOL) {
        let rf = refine_fixed(p, x);
        if env_str!("ENOMOTO_DEBUG_FEASABS").is_some() && !matches!(rf, Refined::Feas(_)) {
            eprintln!("FEASABS: polish refine {}", if matches!(rf, Refined::Infeasible) { "infeasible" } else { "unknown" });
        }
        if let Refined::Feas(y) = rf {
            out = Some(exact_objective(p, &y));
            *x = y;
        }
    }
    INC_POLISH[2].fetch_add(t.elapsed().as_nanos() as u64, Ordering::Relaxed);
    out
}

/// `ENOMOTO_MIP_POLISH_PRESOLVE` (analysis/overrun240_20261127。`1` を既定、下の記述): 最後の研磨の LP (整数を固定した `p`) を、温めた単体法の代わりに
/// LP の前処理 + 単体法で解く ([`polish_in_problem`] と同じ解き方、[`polish_presolved`])。`1` = 最適で終わらないとき (時間切れなど。W を使う最適の判定に関わらない) だけ、`a` = いつも。
/// 整数を固定すると多くの行が 1 列の境界になる問題 (thor50dday・neos-873061・cuanza・kasavu) で、研磨の LP が前処理で大きく縮む (README 4.3 節)。
/// この経路は双対値を返さないので、許容の漏れの上界 W ([`POLISH_TOL_LEAK`]) は 0 にする (最適の判定が厳しい側になるだけ)
/// `d` (利用者の承認 (δ)、2026-11-28、10 節): `1` と同じ場面で、LP の前処理だけを先にかけ、前処理の後の LP (行 + 列 + 非零) が研磨の LP
/// (行 + 固定していない列 + その列の非零) より小さければ前処理つきで解き、小さくなければ解かずに温めた単体法へ回す ([`polish_presolved`] の `gate`)。
/// 前処理で縮まない型 (dano3_5・snp-02-004-104) で、一から解く前処理の経路が温めた研磨より遅かった (8 節) ため
///
/// **2026-11-29 に既定にした: 値 `1` (`ENOMOTO_MIP_OVERRUN240=p` と組、analysis/overrun240_20261127 の 11.2 節、利用者の承認)。
/// `0`・`off` で使わない (最後の研磨を温めた単体法で期限なしに解く、前の形)。**
pub(super) fn polish_presolve_mode() -> Option<char> {
    static V: std::sync::OnceLock<Option<char>> = std::sync::OnceLock::new();
    *V.get_or_init(|| match env_def!("ENOMOTO_MIP_POLISH_PRESOLVE", "1") {
        Some(v) if v.contains('a') => Some('a'),
        Some(v) if v.contains('d') || v.contains('r') => Some('d'),
        Some(_) => Some('1'),
        None => None,
    })
}

/// 試作 `ENOMOTO_MIP_POLISH_PRESOLVE`: 暫定解 `x` (問題 `p` の空間、目的値 `z`) の整数列を固定した `p` を LP の前処理 + 単体法で解き、
/// 採り方は [`polish_in_problem_warm`] と同じ (違反が増えず目的値が悪くならない、または違反が真に減る)。期限 `deadline` で止める。
/// 解けなければ `NotSolved` (呼び出し側は温めた単体法に回す)。元の空間への戻し (前処理の後始末) の誤りは、戻した解の違反を元の問題で測る
/// 採り方の判定で捨てられる
pub(super) fn polish_presolved(p: &MipProblem, x: &mut Vec<f64>, z: f64, deadline: Option<std::time::Instant>) -> WarmPolish {
    polish_presolved_ext(p, x, z, deadline, polish_presolve_mode() == Some('d'))
}

/// 試作 `ENOMOTO_MIP_POLISH_PRESOLVE=r` (利用者の提案、2026-11-28、10 節。`d` を含む): 2 スレッド以上の最後の研磨で、前処理つきの研磨と
/// 温めた研磨を同時に回し、先に終わったほうを採る ([`polish_race`])。1 スレッドは `d` のまま
pub(super) fn polish_presolve_race() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_POLISH_PRESOLVE").is_some_and(|v| v.contains('r')))
}

/// `POLISH_PRESOLVE=r` ([`polish_presolve_race`]): 最後の研磨を 2 本で回す。別のスレッドで前処理つきの研磨 ([`polish_presolved_ext`]、
/// `d` の大きさの門つき、期限 `dl_pre`) を始め、門の判定を待つ。
/// - 前処理の後の LP が小さくなければ (`d` と同じ): その研磨は解かずに終わるので、温めた研磨を期限 `dl_warm` で 1 本で解く。
/// - 小さければ: このスレッドで温めた研磨 (基底 `basis`、期限 `dl_pre`) を同時に解き、先に終わったほう (解けたもの) を採って、もう一方は打ち切る。
///
/// どちらも打ち切りのトークンを持つので、温めた研磨は内点法との同時実行をしない (単体法 1 本。mip_lp の `solve`)。使うのは 2 本だけ。
/// 前処理つきの研磨が勝てば、許容の漏れの上界 W ([`POLISH_TOL_LEAK`]) は 0 (前処理の経路と同じ)
pub(super) fn polish_race(p: &MipProblem, x: &mut Vec<f64>, z: f64, basis: &lp::Basis, dl_pre: Option<std::time::Instant>, dl_warm: Option<std::time::Instant>) -> WarmPolish {
    use std::sync::atomic::{AtomicBool, AtomicU8, Ordering};
    use std::sync::Arc;
    let t0 = std::time::Instant::now();
    let sig = Arc::new(AtomicU8::new(0));
    let (tok_pre, tok_warm) = (Arc::new(AtomicBool::new(false)), Arc::new(AtomicBool::new(false)));
    let done_pre = Arc::new(AtomicBool::new(false));
    let stats = env_str!("ENOMOTO_MIP_POLISH_STATS").is_some_and(|v| v.contains('v'));
    let (r, xo, who) = std::thread::scope(|sc| {
        let x0 = x.clone();
        let (sig2, tp, tw, dp) = (sig.clone(), tok_pre.clone(), tok_warm.clone(), done_pre.clone());
        let h = sc.spawn(crate::mip::domain::own(move || {
            let mut xp = x0;
            crate::simplex::PRESOLVE_GATE_SIGNAL.with(|g| *g.borrow_mut() = Some(sig2));
            let r = crate::cancel::with_token(Some(tp), || polish_presolved_ext(p, &mut xp, z, dl_pre, true));
            crate::simplex::PRESOLVE_GATE_SIGNAL.with(|g| *g.borrow_mut() = None);
            dp.store(true, Ordering::Release);
            // 解けたら温めた研磨を打ち切る
            if matches!(r, WarmPolish::Replaced(_) | WarmPolish::Kept) {
                tw.store(true, Ordering::Relaxed);
            }
            (r, xp)
        }));
        // 門の判定 (か、前処理つきの研磨の終わり) を待つ
        while sig.load(Ordering::Acquire) == 0 && !done_pre.load(Ordering::Acquire) {
            std::thread::sleep(std::time::Duration::from_micros(200));
        }
        if sig.load(Ordering::Acquire) != 1 {
            // 縮まない (または前処理の経路が門の前に終わった): 前処理つきの研磨の結果を待ち、解けていればそれを、なければ温めた研磨を 1 本で
            let (rp, xp) = h.join().expect("polish_race: presolve thread");
            if matches!(rp, WarmPolish::Replaced(_) | WarmPolish::Kept) {
                POLISH_TOL_LEAK.with(|c| c.set((0.0, 0.0)));
                return (rp, xp, "presolve");
            }
            let mut xw = x.clone();
            let rw = polish_in_problem_warm(p, &mut xw, z, Some(basis), dl_warm);
            return (rw, xw, "warm alone");
        }
        // 縮んだ: 温めた研磨を同時に解く
        let mut xw = x.clone();
        let rw = crate::cancel::with_token(Some(tok_warm.clone()), || polish_in_problem_warm(p, &mut xw, z, Some(basis), dl_pre));
        let warm_ok = matches!(rw, WarmPolish::Replaced(_) | WarmPolish::Kept) && !tok_warm.load(Ordering::Relaxed);
        if warm_ok {
            tok_pre.store(true, Ordering::Relaxed);
        }
        let (rp, xp) = h.join().expect("polish_race: presolve thread");
        let pre_ok = matches!(rp, WarmPolish::Replaced(_) | WarmPolish::Kept);
        if warm_ok {
            (rw, xw, "warm won")
        } else if pre_ok {
            POLISH_TOL_LEAK.with(|c| c.set((0.0, 0.0)));
            (rp, xp, "presolve won")
        } else {
            (WarmPolish::NotSolved, xw, "neither")
        }
    });
    if stats {
        eprintln!("MIP: POLISH_RACE: {who} {:.3}s -> {}", t0.elapsed().as_secs_f64(), match r {
            WarmPolish::Replaced(_) => "replaced",
            WarmPolish::Kept => "kept",
            WarmPolish::NotSolved => "not solved",
        });
    }
    if matches!(r, WarmPolish::Replaced(_)) {
        *x = xo;
    }
    r
}

/// `ENOMOTO_MIP_POLISH_IPM` (analysis/overrun240_20261127 の 13 節、利用者の承認 2026-11-28。`i` を既定、下の記述): 最後の研磨の LP を、
/// クロスオーバーなしの内点法で解く ([`polish_ipm`])。研磨では基底は要らず、解だけが要るため。値の文字で部品を選ぶ。
/// `i` = 最適で終わらないとき (`POLISH_PRESOLVE=1` と同じ場面) に、前処理つきの単体法を反復の上限 [`polish_iter_cap`] つきで解き、
/// 上限に当たったら内点法だけ ([`polish_ipm`]) に切り替え、採れなければ温めた研磨で仕上げる ([`polish_presolved_capped`])。スレッドの数によらない
///
/// **2026-11-29 に既定にした: 値 `i` (analysis/overrun240_20261127 の 13 節、利用者の承認)。`0`・`off` で使わない (前の形)。**
pub(super) fn polish_ipm_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_def!("ENOMOTO_MIP_POLISH_IPM", "i").is_some_and(|v| v.contains('i')))
}

/// 試作 `ENOMOTO_MIP_POLISH_IPM` ([`polish_ipm_on`]): 暫定解 `x` (目的値 `z`) の整数列を固定した `p` の LP を、内点法だけで解く (クロスオーバー・
/// 仕上げの単体法なし。整数を固定した列は内点法の前に外れる: `crossover::interior_point` の `reduce_fixed`)。
/// 採る決まり (最適の定義 W_mip の内の最適に合わせる。新しい閾値は置かない):
/// - 内点法の点の違反が MIP の許容 ([`domain::FEASTOL`]、`is_feasible` と同じ 1e-6 + 1e-9 |b|) の内、かつ
/// - 目的値が今の値より悪くない (1e-9 相対の丸めの内)。今の解が許容の外 (ありえないが) なら、内点法の双対ギャップ g = z_ipm − L(y) の内まで悪くてよい。
/// 許容の漏れの上界 W ([`POLISH_TOL_LEAK`]) は、内点法の双対 y と被約費用 d (ラグランジュの形 `lagrange_std`) で [`tol_leak_bound`] と同じ式で計算し、
/// 双対ギャップ g を引いて 0 で切る (内点法の点は最適から g まで離れうるので、W を小さく = 最適の判定を厳しい側に寄せる)。
/// `abort` が立てば打ち切る。戻り値は (結果, (W_lp, W_mip), 診断の文字列)
pub(super) fn polish_ipm(p: &MipProblem, x: &mut Vec<f64>, z: f64, deadline: Option<std::time::Instant>, abort: Option<std::sync::Arc<std::sync::atomic::AtomicBool>>) -> (WarmPolish, (f64, f64), String) {
    if p.is_int.iter().all(|&b| b) {
        return (WarmPolish::Kept, (0.0, 0.0), String::new());
    }
    let t = std::time::Instant::now();
    let mut lo = p.col_lo.clone();
    let mut up = p.col_up.clone();
    for j in 0..p.n {
        if p.is_int[j] {
            let v = x[j].round();
            lo[j] = v;
            up[j] = v;
        }
    }
    let lp = crate::simplex::mip_lp::TwoStageLp::new_arc(&lo, &up, &p.cost, p.rows.arc(), &p.row_lo, &p.row_up);
    let dl = deadline.unwrap_or_else(|| std::time::Instant::now() + std::time::Duration::from_secs(1 << 30));
    let ab: Option<crate::simplex::mip_lp::IpmAbort> = abort.map(|a| std::sync::Arc::new(move || a.load(std::sync::atomic::Ordering::Relaxed)) as crate::simplex::mip_lp::IpmAbort);
    let ip = crate::ticks::without_budget(|| crate::simplex::mip_lp::with_ipm_abort(ab, || lp.interior_point(false, false, dl)));
    let secs = t.elapsed().as_secs_f64();
    let Some(ip) = ip else {
        return (WarmPolish::NotSolved, (0.0, 0.0), format!("ipm not solved {secs:.3}s"));
    };
    let mut xn = ip.x.clone();
    for j in 0..p.n {
        if p.is_int[j] {
            xn[j] = x[j].round();
        }
    }
    let zn = exact_objective(p, &xn);
    let scale = z.abs().max(1.0);
    // 双対ギャップ (L は MIP の定数項を含まない)。下界が取れなければ無限 (W は 0、悪くなる向きの許しもなし)
    let gap = ip.lag.as_ref().map_or(f64::INFINITY, |(l, _)| (zn - (l + p.offset)).max(0.0));
    let (vo, vn) = (max_violation(p, x), max_violation(p, &xn));
    let feas_n = p.is_feasible(&xn, domain::FEASTOL);
    let feas_o = p.is_feasible(x, domain::FEASTOL);
    let ok = feas_n && (zn <= z + 1e-9 * scale || (!feas_o && gap.is_finite() && zn <= z + gap));
    // W: tol_leak_bound と同じ式を内点法の双対で
    let mut w = (0.0, 0.0);
    if let (Some(y), Some((_, d))) = (ip.y.as_ref(), ip.lag.as_ref()) {
        if y.len() == p.m && d.len() == p.n && gap.is_finite() {
            let b = |a: f64, c: f64| [a, c].iter().filter(|v| v.is_finite()).fold(0.0f64, |m, v| m.max(v.abs()));
            let (mut w1, mut w2) = (0.0, 0.0);
            for i in 0..p.m {
                let bb = b(p.row_lo[i], p.row_up[i]);
                w1 += y[i].abs() * 1e-9 * bb.max(1.0);
                w2 += y[i].abs() * (domain::FEASTOL + 1e-9 * bb);
            }
            for j in 0..p.n {
                if !p.is_int[j] {
                    let bb = b(p.col_lo[j], p.col_up[j]);
                    w1 += d[j].abs() * 1e-9 * bb.max(1.0);
                    w2 += d[j].abs() * (domain::FEASTOL + 1e-9 * bb);
                }
            }
            w = ((w1 - gap).max(0.0), (w2 - gap).max(0.0));
        }
    }
    let info = format!("ipm {secs:.3}s z {z:.10e} -> {zn:.10e} gap {gap:.3e} viol {vo:.3e} -> {vn:.3e} feasible {feas_n} W ({:.3e}, {:.3e})", w.0, w.1);
    if ok {
        *x = xn;
        (WarmPolish::Replaced(zn), w, info + " -> replaced")
    } else {
        (WarmPolish::NotSolved, (0.0, 0.0), info + " -> not taken")
    }
}

thread_local! {
    /// [`polish_presolved_capped`]: 次の 1 回の前処理つきの研磨の反復の上限と、上限に当たったか
    static PRESOLVED_CAP: std::cell::Cell<Option<usize>> = const { std::cell::Cell::new(None) };
    static PRESOLVED_CAP_HIT: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// 試作 `ENOMOTO_MIP_POLISH_IPM` の 1 スレッドの最後の研磨 (利用者の案、13 節): 前処理つきの研磨 ([`polish_presolved`]) を、既存の反復の上限
/// [`polish_iter_cap`] (`G5SEQ_C` × (行 + 列)、研磨の LP の大きさ) つきで解く。上限に当たったら、内点法だけ ([`polish_ipm`]、クロスオーバーも
/// 仕上げの単体法もなし) に切り替える。内点法の点が採れなければ `NotSolved` を返す (呼び出し側が温めた研磨で仕上げる、安全側)。
/// 戻り値は (結果, 内点法で採ったときの W、診断の文字列)
pub(super) fn polish_presolved_capped(p: &MipProblem, x: &mut Vec<f64>, z: f64, deadline: Option<std::time::Instant>) -> (WarmPolish, Option<(f64, f64)>, String) {
    let t = std::time::Instant::now();
    let (r, hit, cap) = polish_presolved_cap(p, x, z, deadline);
    if !hit || matches!(r, WarmPolish::Replaced(_) | WarmPolish::Kept) {
        return (r, None, format!("presolved simplex within the cap {cap}: {:.3}s", t.elapsed().as_secs_f64()));
    }
    let t1 = t.elapsed().as_secs_f64();
    let (ri, w, info) = polish_ipm(p, x, z, deadline, None);
    let ok = matches!(ri, WarmPolish::Replaced(_) | WarmPolish::Kept);
    (ri, ok.then_some(w), format!("presolved simplex hit the cap {cap} at {t1:.3}s, then {info}"))
}

/// 前処理つきの研磨 ([`polish_presolved`]) を、反復の上限 [`polish_iter_cap`] つきで解く。戻り値は (結果, 上限に当たったか, 上限)
pub(super) fn polish_presolved_cap(p: &MipProblem, x: &mut Vec<f64>, z: f64, deadline: Option<std::time::Instant>) -> (WarmPolish, bool, usize) {
    let cap = polish_iter_cap(p.m, p.n) as usize;
    PRESOLVED_CAP.with(|c| c.set(Some(cap)));
    PRESOLVED_CAP_HIT.with(|c| c.set(false));
    let r = polish_presolved(p, x, z, deadline);
    PRESOLVED_CAP.with(|c| c.set(None));
    let hit = PRESOLVED_CAP_HIT.with(|c| c.replace(false));
    (r, hit, cap)
}

/// `ENOMOTO_MIP_POLISH_REUSE` (analysis/overrun240_20261127 の 16 節、利用者の承認 (B1) 2026-11-29。`b` を既定、下の記述): 研磨の LP
/// (整数を固定した `p`、元の問題の行だけ) を、前の研磨の最適基底から温めて解く。値の文字で部品を選ぶ。
/// `b` = 裏の研磨 (`POLISH_BG`) と最後の研磨で使う ([`polish_warm_capped`]、src/mip/solver.rs の `PolishBg`)
///
/// **2026-11-29 に既定にした: 値 `b` (analysis/overrun240_20261127 の 16 節、利用者の承認)。`0`・`off` で使わない (前の形)。**
pub(super) fn polish_reuse_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_def!("ENOMOTO_MIP_POLISH_REUSE", "b").is_some_and(|v| v.contains('b')))
}

thread_local! {
    /// [`polish_warm_capped`]: 次の 1 回の温めた研磨の反復の上限、上限に当たったか、最適で終わったときの基底
    static WARM_CAP: std::cell::Cell<Option<u64>> = const { std::cell::Cell::new(None) };
    static WARM_HIT_CAP: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    static WARM_OUT_BASIS: std::cell::RefCell<Option<lp::Basis>> = const { std::cell::RefCell::new(None) };
}

/// 試作 `ENOMOTO_MIP_POLISH_REUSE` ([`polish_reuse_on`]): 研磨の LP を、基底 `basis` (前の研磨の最適基底か、研磨を頼んだスレッドの LP の基底) から
/// 温めて、既存の反復の上限 [`polish_iter_cap`] つきの単体法 1 本で解く。変わった整数の列は固定値が変わるだけ (基底に入っていれば外す、
/// [`polish_in_problem_warm_ext`] と同じ)。基底は主実行不能になりうるが、双対単体法がそのまま解く。
/// 戻り値は (結果, 最適で終わったときの基底 (次の研磨に取っておく), 上限に当たったか)。採り方は温めた研磨と同じ
pub(super) fn polish_warm_capped(p: &MipProblem, x: &mut Vec<f64>, z: f64, basis: &lp::Basis, deadline: Option<std::time::Instant>) -> (WarmPolish, Option<lp::Basis>, bool) {
    WARM_CAP.with(|c| c.set(Some(polish_iter_cap(p.m, p.n))));
    WARM_HIT_CAP.with(|c| c.set(false));
    WARM_OUT_BASIS.with(|c| *c.borrow_mut() = None);
    let r = polish_in_problem_warm_ext(p, x, z, Some(basis), deadline, false, None);
    WARM_CAP.with(|c| c.set(None));
    let hit = WARM_HIT_CAP.with(|c| c.replace(false));
    let nb = WARM_OUT_BASIS.with(|c| c.borrow_mut().take());
    (r, nb, hit)
}

/// [`polish_presolved`] の本体。`gate` なら、前処理の後の LP が研磨の LP より小さくないとき解かずに `NotSolved` を返す (`POLISH_PRESOLVE=d`)
pub(super) fn polish_presolved_ext(p: &MipProblem, x: &mut Vec<f64>, z: f64, deadline: Option<std::time::Instant>, gate: bool) -> WarmPolish {
    if p.is_int.iter().all(|&b| b) {
        return WarmPolish::Kept;
    }
    if deadline.is_some_and(|d| std::time::Instant::now() >= d) {
        return WarmPolish::NotSolved;
    }
    let t = std::time::Instant::now();
    let vars: Vec<VariableData> = (0..p.n)
        .map(|j| {
            let (lb, ub) = if p.is_int[j] { (x[j].round(), x[j].round()) } else { (p.col_lo[j], p.col_up[j]) };
            VariableData { vtype: VarType::Continuous, lb, ub }
        })
        .collect();
    let objective = min_objective(&p.cost, p.offset);
    let cons = problem_constraints(p);
    let tb = t.elapsed().as_secs_f64();
    if gate {
        // 比べる大きさ: 温めた研磨が解く LP (行の数、固定していない列の数、その列の非零の数)
        let free = |j: usize| vars[j].lb < vars[j].ub;
        let n0 = (0..p.n).filter(|&j| free(j)).count();
        let z0: usize = cons.iter().map(|c| c.expr.coeffs.keys().filter(|&&j| free(j)).count()).sum();
        crate::simplex::PRESOLVE_GATE.with(|g| g.set(Some((cons.len(), n0, z0))));
        crate::simplex::PRESOLVE_GATE_OUT.with(|o| o.set(None));
    }
    // `POLISH_IPM` の 1 スレッド ([`polish_presolved_capped`]): 反復の上限をつける (分枝限定法の LP と同じ `ExtControl`)
    let cap = PRESOLVED_CAP.with(|c| c.take());
    if let Some(k) = cap {
        crate::simplex::slope_intercept_dual::set_ext_control(Some(crate::simplex::slope_intercept_dual::ExtControl { iteration_limit: k, cutoff: f64::INFINITY, deadline }));
    }
    let r = crate::ticks::without_budget(|| crate::cancel::with_deadline(deadline, || solve_lp(&vars, &objective, &cons, RootSolver::Simplex, LpOptions::default())));
    if cap.is_some() {
        let hit = crate::simplex::slope_intercept_dual::ext_stop() == crate::simplex::slope_intercept_dual::ExtStop::IterationLimit;
        crate::simplex::slope_intercept_dual::set_ext_control(None);
        PRESOLVED_CAP_HIT.with(|c| c.set(hit));
    }
    // 診断 `ENOMOTO_MIP_POLISH_STATS` の `t` (analysis/overrun240_20261127 の 12 節): 前処理つきの経路の段ごとの時刻 (`phase_timing` の節目:
    // presolve_end = 前処理の終わり、simplex_end = 単体法の終わり。全体との差が後始末 (前処理の戻し) と解の組み立て)
    if env_str!("ENOMOTO_MIP_POLISH_STATS").is_some_and(|v| v.contains('t')) {
        let ev = crate::phase_timing::events();
        eprintln!("MIP: POLISH_STATS t: presolved path {:?} total {:.3}s since building, events {:?}", r.status, t.elapsed().as_secs_f64() - tb, ev);
    }
    let gate_info = if gate {
        crate::simplex::PRESOLVE_GATE.with(|g| g.set(None));
        crate::simplex::PRESOLVE_GATE_OUT.with(|o| o.take())
    } else {
        None
    };
    if let Some((m1, n1, z1, ps, false)) = gate_info {
        if env_str!("ENOMOTO_MIP_POLISH_STATS").is_some_and(|v| v.contains('v') || v.contains('r')) {
            eprintln!("MIP: POLISH_PRESOLVE: gate: not smaller after presolve ({m1} rows, {n1} columns, {n1z} nonzeros; presolve {ps:.3}s) -> warm polish", n1z = z1);
        }
        return WarmPolish::NotSolved;
    }
    let gate_dbg = gate_info.map_or(String::new(), |(m1, n1, z1, ps, _)| format!(" gate: smaller after presolve ({m1} rows, {n1} columns, {z1} nonzeros; presolve {ps:.3}s)"));
    POLISH_TOL_LEAK.with(|c| c.set((0.0, 0.0)));
    let mut out = WarmPolish::NotSolved;
    let mut info = String::new();
    let st_dbg = format!("{:?}", r.status);
    if let (Status::Optimal, Some(mut xn)) = (r.status, r.x) {
        out = WarmPolish::Kept;
        for j in 0..p.n {
            if p.is_int[j] {
                xn[j] = x[j].round();
            }
        }
        let zn = exact_objective(p, &xn);
        let (vo, vn) = (max_violation(p, x), max_violation(p, &xn));
        let scale = z.abs().max(1.0);
        info = format!(" z {z:.10e} -> {zn:.10e} viol {vo:.3e} -> {vn:.3e}");
        if (vn <= vo.max(1e-9) && zn <= z + 1e-9 * scale) || vn < vo {
            *x = xn;
            out = WarmPolish::Replaced(zn);
        }
    }
    if env_str!("ENOMOTO_MIP_POLISH_STATS").is_some_and(|v| v.contains('v') || v.contains('r')) {
        eprintln!("MIP: POLISH_PRESOLVE: {st_dbg} {:.3}s (building {tb:.3}s){gate_dbg}{info} -> {}", t.elapsed().as_secs_f64(), match out {
            WarmPolish::Replaced(_) => "replaced",
            WarmPolish::Kept => "kept",
            WarmPolish::NotSolved => "not solved",
        });
    }
    out
}

/// `ENOMOTO_MIP_POLISH_WARM` (`ENOMOTO_MIP_POLISH_STRICT` と組で使う。analysis/nattai_20261125/。
/// **2026-11-25 に既定にした: 値 `d`。`0`・`off` で使わない (研磨の LP を前処理つきで一から解き、期限を渡さない前の形)。**
/// **2026-11-26 から、付けなければ [`polish_final_on`] (既定) で `e`。**
/// 根拠は [`polish_strict_mode`] と同じ。dano3_3・dano3_5 の時間切れの回で上限を越えない (60.02 秒。期限なしでは 73〜78 秒)):
/// 0 = 使わない、1 = 研磨の LP を B&B の LP の基底から温めて解く (返す前の研磨には期限を渡さない)、
/// 2 (`d`) = 1 に加えて返す前の研磨にも期限を渡し、間に合わなければ漏れの見積り ([`solver::Solver::leak_estimate`]) で目的値を正す、
/// 3 (`e`) = 研磨の LP を解かず、いつも漏れの見積りで目的値を正す。
/// 木の中の研磨 (`ENOMOTO_MIP_POLISH_STRICT=2`) には、どれも求解の期限を渡し、間に合わなければ研磨せずに受け取って見積りを足し、
/// 「未研磨」の印をつける。返す前の研磨は、木の中で研磨が済んだ暫定解なら飛ばす。
/// 見積りの双対値と温める基底は、暫定解の連続部を出した LP ([`solver::Solver::resolve_continuous`] の整数を固定した LP、
/// または双対値で最適と示せた今の LP) のもの
/// `ENOMOTO_MIP_POLISH_WARM` を付けていなければ、[`polish_final_on`] (既定) で 3 (`e`)、切っていれば 2 (`d`)。
pub(super) fn polish_warm_mode() -> u8 {
    static V: std::sync::OnceLock<u8> = std::sync::OnceLock::new();
    *V.get_or_init(|| {
        if env_str!("ENOMOTO_MIP_POLISH_WARM").is_none() && polish_final_on() {
            return 3;
        }
        match env_def!("ENOMOTO_MIP_POLISH_WARM", "d") {
            Some(v) if v == "e" => 3,
            Some(v) if v == "d" => 2,
            Some(_) => 1,
            None => 0,
        }
    })
}

/// `ENOMOTO_MIP_POLISH_FINAL` (**2026-11-26 に既定にした。`0`・`off` で前の形 `POLISH_WARM=d` に戻す**。analysis/rootpar_ph_20261126 の 5 節):
/// 研磨は返す前の 1 回だけにする。木の中では暫定解を研磨せず、漏れの見積りを足して受け取る (`POLISH_WARM=e`)。返す前に研磨の LP を期限なしで
/// 1 回解き (試作 `ROOTPAR_PH` の `g`)、空いたスレッドがあれば温めた単体法と内点法 + クロスオーバーの同時実行で解く (`j`)。
/// 最後の研磨で上がった幅が刈りの余裕と W_mip (研磨の LP の双対値 × MIP の実行可能性の許容) の大きい方を越えれば最適と言わない
/// (「最適」は MIP の実行可能性の許容の中での最適。以前の `d` は単体法の主の許容の水準)。dano3_3 (4 スレッド) で木の中の研磨 22〜33 秒が
/// 最後の 1 回 3.3 秒になる。`ENOMOTO_MIP_POLISH_WARM` を付ければその形 (`g`・`j` は `ROOTPAR_PH` で付けたときだけ)
pub(super) fn polish_final_on() -> bool {
    env_def!("ENOMOTO_MIP_POLISH_FINAL", "1").is_some()
}

/// `ENOMOTO_MIP_POLISH_WARM` で、返す暫定解の目的値に足す漏れの見積り (f64 のビット)。木の求解の終わり ([`solver::Solver::finish`]) で
/// 主のスレッドが置き、返す前の研磨が解き直した解に取り替えなかったときに足す
pub(super) static WARM_LEAK: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);

/// `ENOMOTO_MIP_POLISH_WARM` の集計: 研磨の LP を解いた回数、取り替えた回数、間に合わなかった回数、見積りで正した回数、
/// かかった時間 (ナノ秒)、単体法の反復の数、
/// 木の中で見積りが当てにならなかった回数 ([`solver::WarmMark::Unknown`])、返す解の値が確かでないまま終わった回数、
/// そのとき研磨で確かめた解に戻した回数、期限なしで研磨の LP を解いた回数、その時間 (ナノ秒) (analysis/nattai_20261125 の 10 節)
pub(super) static WARM_POLISH: [std::sync::atomic::AtomicU64; 11] = [const { std::sync::atomic::AtomicU64::new(0) }; 11];

/// 研磨の LP の (回数, ナノ秒の和) (求解ごと、[`crate::solve_id`])。期限を過ぎた後の研磨の LP の上限 (平均の秒) に使う
pub(super) static POLISH_AVG: crate::solve_id::PerSolve<(u64, u64)> = crate::solve_id::PerSolve::new();

/// `ENOMOTO_MIP_POLISH_WARM` の研磨の結果
pub(super) enum WarmPolish {
    /// 解き直した解に取り替えた (新しい目的値)
    Replaced(f64),
    /// 解き直したが、取り替えなかった
    Kept,
    /// 期限までに解けなかった、または解かなかった
    NotSolved,
}

/// `ENOMOTO_MIP_POLISH_WARM=1` (試作): 暫定解 `x` (問題 `p` の空間、目的値 `z`) の整数列を固定した `p` を、B&B の LP の基底 `basis`
/// (カットの行の分は捨てる) から温めて単体法で解く。前処理はしない。`deadline` を過ぎたら打ち切る。採り方は [`polish_in_problem`] と同じ
pub(super) fn polish_in_problem_warm(p: &MipProblem, x: &mut Vec<f64>, z: f64, basis: Option<&lp::Basis>, deadline: Option<std::time::Instant>) -> WarmPolish {
    polish_in_problem_warm_ext(p, x, z, basis, deadline, false, None)
}

thread_local! {
    /// 試作 `ROOTPAR_PH` の `f`・`g` (README 5.7 節): このスレッドで最後に解けた研磨の LP の双対値で測った、許容の中で実行可能な点が持ちうる漏れの最大
    /// W(ε) = Σ_行 |y_i| ε(b_i) + Σ_連続列 |d_j| ε(境界)。(W_lp, W_mip) の 2 つ: W_lp は ε = 1e-9 max(1, |b|) (単体法の主の許容。研磨した解 = `d` の水準)、
    /// W_mip は ε = 1e-6 + 1e-9 |b| (MIP の実行可能性の許容 [`domain::FEASTOL`]、`is_feasible` と同じ。木が暫定解を受け取る水準)
    pub(super) static POLISH_TOL_LEAK: std::cell::Cell<(f64, f64)> = const { std::cell::Cell::new((0.0, 0.0)) };
}

/// 研磨の LP の双対値から [`POLISH_TOL_LEAK`] の (W_lp, W_mip) を計算する
fn tol_leak_bound(p: &MipProblem, lp: &crate::simplex::mip_lp::TwoStageLp) -> (f64, f64) {
    let b = |a: f64, c: f64| [a, c].iter().filter(|v| v.is_finite()).fold(0.0f64, |m, v| m.max(v.abs()));
    let e_lp = |bb: f64| 1e-9 * bb.max(1.0);
    let e_mip = |bb: f64| domain::FEASTOL + 1e-9 * bb;
    let y = lp.row_duals();
    let d = lp.reduced_costs();
    let (mut w1, mut w2) = (0.0, 0.0);
    for i in 0..p.m.min(y.len()) {
        let bb = b(p.row_lo[i], p.row_up[i]);
        w1 += y[i].abs() * e_lp(bb);
        w2 += y[i].abs() * e_mip(bb);
    }
    for j in 0..p.n.min(d.len()) {
        if !p.is_int[j] {
            let bb = b(p.col_lo[j], p.col_up[j]);
            w1 += d[j].abs() * e_lp(bb);
            w2 += d[j].abs() * e_mip(bb);
        }
    }
    (w1, w2)
}

/// 研磨の LP の反復の上限 (試作 `ROOTPAR_PH` の `j`): `ENOMOTO_T_MIP_G5SEQ_C` (0.5) × (行 + 列)。1 スレッドの基底のない求解の
/// 二段解法 → 内点法 + クロスオーバーの切り替え (`G5SEQ`) と同じ物差し
pub(super) fn polish_iter_cap(rows: usize, cols: usize) -> u64 {
    (tunable!("ENOMOTO_T_MIP_G5SEQ_C", 0.5, f64) * (rows + cols) as f64).max(100.0) as u64
}

/// `ENOMOTO_MIP_POLISH_KEEP` (**2026-12-26 に既定化**、既定 `w`、`=0`・`off` で前の形。analysis/unowned_20261225 の 7 節): 温めた研磨の LP に、固定した整数列を
/// 基底に残したまま渡す ([`polish_keep_basis`])
pub(super) fn polish_keep_on() -> bool {
    env_def!("ENOMOTO_MIP_POLISH_KEEP", "w").is_some_and(|v| v != "0")
}

/// [`polish_keep_on`] の値の `w`: 温めた研磨を反復の決め打ちの上限でなく、使った手間が冷たく解く手間に着いたら止める
/// ([`crate::simplex::slope_intercept_dual::ExtRace`])。偽は今の上限
fn polish_race_on() -> bool {
    env_def!("ENOMOTO_MIP_POLISH_KEEP", "w").is_some_and(|v| v.contains('w'))
}

thread_local! {
    /// 次の研磨の「冷たく解く手間」の見積り (0 = 分からない)。呼び手 (`Solver::polish_cold_ref`) が研磨の前に入れ、後で 0 に戻す
    pub(super) static POLISH_COLD: std::cell::Cell<f64> = const { std::cell::Cell::new(0.0) };
    /// 直前の研磨で冷たく解いた手間 (0 = 冷たく解かなかった)。呼び手が取り出して平均に入れる
    pub(super) static POLISH_COLD_SEEN: std::cell::Cell<f64> = const { std::cell::Cell::new(0.0) };
}

/// [`polish_keep_on`] の数 (全スレッド): [渡した回数, 作れずに前の渡し方に戻した回数, 基底に残した固定列の計, 列を入れ替えたカットの行の計,
/// 冷たく解く手間と比べて止めた回数]
pub(super) static POLISH_KEEP_STATS: [std::sync::atomic::AtomicU64; 5] = [const { std::sync::atomic::AtomicU64::new(0) }; 5];

/// 木の LP (問題の行 `p.m` 本 + カットの行) の基底 `b` を、研磨の LP (問題の行だけ、整数列は固定) の基底にする。固定した整数列は基底から外さない
/// (列の固定は境界が動くだけなので、基底は正則のまま。主の破れは双対単体法が直す)。カットの行は、スラックが基底にいれば行ごと除き、非基底
/// (効いている行) なら `cut_row` で取った中身を使って、入れ替えて外す列を軸の大きさで選ぶ ([`crate::simplex::mip_lp::back::drop_rows`])。
/// 作れなければ `None` (前の渡し方に戻す)。戻り値は (標準形の列番号の基底, 残した固定列の数, 入れ替えた行の数)
fn polish_keep_basis(p: &MipProblem, b: &lp::Basis, cut_row: Option<&dyn Fn(usize) -> Vec<(usize, f64)>>) -> Option<(Vec<usize>, usize, usize)> {
    if b.col.len() != p.n || b.row.len() < p.m {
        return None;
    }
    let basic = |s: &lp::VarStatus| *s == lp::VarStatus::Basic;
    let mut cols: Vec<usize> = (0..p.n).filter(|&j| basic(&b.col[j])).collect();
    let kept = cols.iter().filter(|&&j| p.is_int[j]).count();
    cols.extend((0..p.m).filter(|&i| basic(&b.row[i])).map(|i| p.n + i));
    let tight: Vec<usize> = (p.m..b.row.len()).filter(|&i| !basic(&b.row[i])).collect();
    let gone: Vec<Vec<(usize, f64)>> = match cut_row {
        Some(f) => tight.iter().map(|&i| f(i)).collect(),
        None if tight.is_empty() => Vec::new(),
        None => return None,
    };
    crate::simplex::mip_lp::back::drop_rows(p.n, &p.rows, &gone, cols).map(|c| (c, kept, gone.len()))
}

/// [`polish_in_problem_warm`] の本体。`cold` なら基底を使わず、基底のない求解の既存の入口 (`solve_cold_entry`: 空いたスレッドがあれば同時実行、
/// なければ二段解法 → 内点法 + クロスオーバー) で解く。試作 `ROOTPAR_PH` の `j` ([`solver::rootpar_ph`]) では、温めた単体法に反復の上限
/// [`polish_iter_cap`] を付け、上限に当たれば基底を捨てて同じ入口で解き直す (基底が当てにならない扱い)。このスレッドに同時実行のスレッドが
/// 2 本以上あれば、上限を付けずに温めた単体法と内点法 + クロスオーバーを同時に解く (`solve_race_warm`)
pub(super) fn polish_in_problem_warm_ext(p: &MipProblem, x: &mut Vec<f64>, z: f64, basis: Option<&lp::Basis>, deadline: Option<std::time::Instant>, cold: bool, cut_row: Option<&dyn Fn(usize) -> Vec<(usize, f64)>>) -> WarmPolish {
    use std::sync::atomic::Ordering;
    if p.is_int.iter().all(|&b| b) {
        return WarmPolish::Kept;
    }
    if deadline.is_some_and(|d| std::time::Instant::now() >= d) {
        return WarmPolish::NotSolved;
    }
    let t = std::time::Instant::now();
    let mut lo = p.col_lo.clone();
    let mut up = p.col_up.clone();
    for j in 0..p.n {
        if p.is_int[j] {
            let v = x[j].round();
            lo[j] = v;
            up[j] = v;
        }
    }
    let mut lp = crate::simplex::mip_lp::TwoStageLp::new_arc(&lo, &up, &p.cost, p.rows.arc(), &p.row_lo, &p.row_up);
    // 基底の写し: 固定した整数列は基底から外し (非基底の下限)、カットの行の分は捨てる (行の数の過不足は `set_basis` の修復でスラックを足す・構造列を外す)
    let mut info = (0usize, 0usize, 0usize);
    // 診断 `ENOMOTO_MIP_POLISH_STATS` の `c`: 基底を写さずに解く (温める効き目の比べ)
    let basis = basis.filter(|_| !cold && !env_str!("ENOMOTO_MIP_POLISH_STATS").is_some_and(|v| v.contains('c')));
    // 診断 `ENOMOTO_MIP_POLISH_STATS` の `e` (analysis/overrun240_20261127): 基底を捨てて基底のない求解の入口 (`solve_cold_entry`) で解く
    let cold = cold || env_str!("ENOMOTO_MIP_POLISH_STATS").is_some_and(|v| v.contains('e'));
    let basis = basis.filter(|_| !cold);
    // `ENOMOTO_MIP_POLISH_KEEP`: 固定した整数列を基底に残して渡す。作れなければ下の前の渡し方
    let keep = basis.filter(|_| polish_keep_on()).map(|b| {
        let tk = std::time::Instant::now();
        let r = polish_keep_basis(p, b, cut_row);
        match &r {
            Some((_, k, g)) => {
                POLISH_KEEP_STATS[0].fetch_add(1, Ordering::Relaxed);
                POLISH_KEEP_STATS[2].fetch_add(*k as u64, Ordering::Relaxed);
                POLISH_KEEP_STATS[3].fetch_add(*g as u64, Ordering::Relaxed);
            }
            None => {
                POLISH_KEEP_STATS[1].fetch_add(1, Ordering::Relaxed);
            }
        }
        if env_str!("ENOMOTO_MIP_POLISH_STATS").is_some_and(|v| v.contains('v')) {
            eprintln!("MIP: POLISH_KEEP: {:?} (fixed columns kept in the basis, tight cut rows exchanged) of {} rows, {:.4}s", r.as_ref().map(|r| (r.1, r.2)), b.row.len(), tk.elapsed().as_secs_f64());
        }
        r
    });
    if let Some(Some((cols, _, _))) = &keep {
        lp.set_basis_cols(cols, Some(x));
    } else if let Some(b) = basis {
        let mut b = b.clone();
        for j in 0..p.n.min(b.col.len()) {
            if p.is_int[j] && b.col[j] == lp::VarStatus::Basic {
                b.col[j] = lp::VarStatus::Lower;
                info.0 += 1;
            }
        }
        info.1 = b.row.len().saturating_sub(p.m);
        b.row.truncate(p.m);
        info.2 = b.col.iter().filter(|&&s| s == lp::VarStatus::Basic).count() + b.row.iter().filter(|&&s| s == lp::VarStatus::Basic).count();
        lp.set_basis(&b);
        // 診断 `ENOMOTO_MIP_POLISH_STATS` の `b` (analysis/overrun240_20261127): 写した基底 (修復の後) の出発の点の主の実行不能 (数と相対の量の和)
        if env_str!("ENOMOTO_MIP_POLISH_STATS").is_some_and(|v| v.contains('b')) {
            let tb = std::time::Instant::now();
            let si = lp.basis_start_info(&b.col);
            eprintln!("MIP: POLISH_STATS b: start basis primal infeasible {:?} (count, relative sum), {:.3}s", si, tb.elapsed().as_secs_f64());
        }
    }
    // 診断 `ENOMOTO_MIP_POLISH_STATS` の `s`: 研磨の LP の大きさ (行・列・非零、整数を固定した列、固定されない連続列)
    if env_str!("ENOMOTO_MIP_POLISH_STATS").is_some_and(|v| v.contains('s')) {
        let nnz: usize = p.rows.iter().map(|r| r.len()).sum();
        let nint = p.is_int.iter().filter(|&&b| b).count();
        let ncont_free = (0..p.n).filter(|&j| !p.is_int[j] && p.col_lo[j] < p.col_up[j]).count();
        // 整数を固定した後の行ごとの自由な連続列の数 (0 = 定数の行、1 = 列の境界になる行。前処理で消せる行の目安)
        let mut k0 = 0usize;
        let mut k1 = 0usize;
        for r in &p.rows {
            let c = r.iter().filter(|&&(j, _)| !p.is_int[j] && p.col_lo[j] < p.col_up[j]).count();
            if c == 0 {
                k0 += 1;
            } else if c == 1 {
                k1 += 1;
            }
        }
        // 前処理の見積り: 整数を固定し、自由な連続列が 1 本の行を列の境界にして外し、境界が閉じた列を固定することを繰り返して残る行の数
        let mut fixed: Vec<bool> = (0..p.n).map(|j| p.is_int[j] || p.col_lo[j] >= p.col_up[j]).collect();
        let (mut clo, mut cup) = (p.col_lo.clone(), p.col_up.clone());
        let mut alive = vec![true; p.m];
        let mut passes = 0;
        loop {
            passes += 1;
            let mut changed = false;
            for (i, r) in p.rows.iter().enumerate() {
                if !alive[i] {
                    continue;
                }
                let free: Vec<&(usize, f64)> = r.iter().filter(|&&(j, _)| !fixed[j]).collect();
                if free.len() > 1 {
                    continue;
                }
                alive[i] = false;
                changed = true;
                if let [&(j, a)] = free[..] {
                    let rest: f64 = r.iter().filter(|&&(k, _)| k != j).map(|&(k, b)| b * if p.is_int[k] { x[k].round() } else { clo[k] }).sum();
                    let (l, u) = ((p.row_lo[i] - rest) / a, (p.row_up[i] - rest) / a);
                    let (l, u) = if a > 0.0 { (l, u) } else { (u, l) };
                    clo[j] = clo[j].max(l);
                    cup[j] = cup[j].min(u);
                    if clo[j] >= cup[j] - 1e-12 {
                        fixed[j] = true;
                    }
                }
            }
            if !changed || passes >= 20 {
                break;
            }
        }
        let left = alive.iter().filter(|&&a| a).count();
        let cols_left = (0..p.n).filter(|&j| !fixed[j]).count();
        eprintln!(
            "MIP: POLISH_STATS s: rows {} cols {} nonzeros {} integer (fixed) {} continuous not fixed {}; rows with 0 free continuous columns {} with 1 {}; after singleton-row reductions ({passes} passes) rows left {left} free columns left {cols_left}",
            p.m, p.n, nnz, nint, ncont_free, k0, k1
        );
    }
    // 呼び出し元の手間の期限 ([`crate::ticks::push_budget`]) は外し、求解の期限 (壁時計) だけで止める。ヒューリスティクスの中で受け取った
    // 解の研磨が手間の期限で 3 反復で止まり、研磨しないまま見積り (その解を出した LP の双対値がなく、今の LP の双対値から取った小さな値) で
    // 受け取って、4 スレッドの nattai が最適値より 9.4e-5 良い値を返した (analysis/nattai_20261125 の 9 節)
    let lim = lp::SolveLimits { deadline, ..Default::default() };
    let jcap = solver::polish_final('j');
    let mut how = "";
    let mut race_out: Option<crate::simplex::slope_intercept_dual::ExtRace> = None;
    let w_all = crate::ticks::lp_work();
    let reuse_cap = WARM_CAP.with(|c| c.get());
    let st = crate::ticks::without_budget(|| {
        if let Some(k) = reuse_cap.filter(|_| basis.is_some()) {
            // `POLISH_REUSE` ([`polish_warm_capped`]): 前の研磨の基底から、反復の上限つきの単体法 1 本で解く (同時実行しない)
            how = " (reuse, capped)";
            let st = lp.solve(&lp::SolveLimits { iteration_limit: k, ..lim });
            WARM_HIT_CAP.with(|c| c.set(st == lp::LpStatus::IterationLimit));
            st
        } else if cold {
            how = " (cold entry)";
            lp.solve_cold_entry(&lim)
        } else if jcap && basis.is_some() && crate::simplex::mip_lp::cold_race_threads() >= 2 && crate::cancel::current().is_none() {
            // 空いたスレッドがあれば (外側の根・求解の終わりの主のスレッド)、温めた単体法と内点法 + クロスオーバーを最初から同時に解く
            // (既存の `solve_race_warm`。上限まで温めた側だけで待つ分がない。dano3_3 の最後の研磨で、上限まで 8 秒 + 同時実行 7.5 秒だった)
            how = " (warm race)";
            lp.solve_race_warm(&lim, crate::simplex::mip_lp::cold_race_threads())
        } else if jcap && basis.is_some() {
            // `POLISH_KEEP=w` ([`polish_race_on`]): 反復の決め打ちの上限の代わりに、冷たく解く手間と比べて止める。冷たく解く手間が
            // 分からない (根の LP の前、別スレッドの研磨) か、固定列を残した基底を作れなかったときは今の上限のまま
            let cold_ref = POLISH_COLD.with(|c| c.get()) * tunable!("ENOMOTO_T_MIP_POLISH_RACE_C", 1.0, f64);
            let race = polish_race_on() && cold_ref > 0.0 && matches!(keep, Some(Some(_)));
            let st = if race {
                let prev = crate::simplex::slope_intercept_dual::set_ext_race(Some(crate::simplex::slope_intercept_dual::ExtRace::new(cold_ref)));
                let st = lp.solve(&lim);
                race_out = crate::simplex::slope_intercept_dual::set_ext_race(prev);
                st
            } else {
                lp.solve(&lp::SolveLimits { iteration_limit: polish_iter_cap(p.m, p.n), ..lim })
            };
            if st == lp::LpStatus::IterationLimit {
                how = if race { " (warm stopped against the cold work, then cold entry)" } else { " (warm hit the cap, then cold entry)" };
                POLISH_KEEP_STATS[4].fetch_add(race as u64, Ordering::Relaxed);
                let w0 = crate::ticks::lp_work();
                let st = lp.solve_cold_entry(&lim);
                if st == lp::LpStatus::Optimal {
                    POLISH_COLD_SEEN.with(|c| c.set(crate::ticks::lp_work() - w0));
                }
                st
            } else {
                st
            }
        } else {
            lp.solve(&lim)
        }
    });
    // 診断 `ENOMOTO_MIP_POLISH_STATS` の `v`: 手間の比べの記録 (手間は tick 秒)
    if let Some(r) = race_out.filter(|_| env_str!("ENOMOTO_MIP_POLISH_STATS").is_some_and(|v| v.contains('v'))) {
        eprintln!(
            "MIP: POLISH_RACE: cold {:.3} tick-s, stopped at {:?}, whole {:.3} tick-s, cold solve seen {:.3}",
            r.cold * 1e-9,
            r.stopped.map(|s| s * 1e-9),
            (crate::ticks::lp_work() - w_all) * 1e-9,
            POLISH_COLD_SEEN.with(|c| c.get()) * 1e-9
        );
    }
    WARM_POLISH[0].fetch_add(1, Ordering::Relaxed);
    POLISH_AVG.update(|v| v.map_or((1, 0), |(n, s)| (n + 1, s)));
    WARM_POLISH[5].fetch_add(lp.total_iterations(), Ordering::Relaxed);
    // 診断 `ENOMOTO_MIP_POLISH_STATS` の `r` (`ENOMOTO_MIP_XOLAZY_LOG` と組): 同時実行の記録 (勝った側と時刻)。1 反復あたりの秒も出す
    if env_str!("ENOMOTO_MIP_POLISH_STATS").is_some_and(|v| v.contains('r')) {
        let it = lp.total_iterations();
        let secs = t.elapsed().as_secs_f64();
        eprintln!(
            "MIP: POLISH_STATS r: {st:?}{how} {it} iters {secs:.3}s ({:.3} ms/iter), race {:?}",
            1e3 * secs / it.max(1) as f64,
            crate::simplex::mip_lp::take_race_diag().map(|d| (d.winner, d.t_win, d.t_ipm, d.t_push, d.t_xo, d.t_end))
        );
    }
    let mut out = WarmPolish::NotSolved;
    if st == lp::LpStatus::Optimal {
        out = WarmPolish::Kept;
        if reuse_cap.is_some() {
            WARM_OUT_BASIS.with(|c| *c.borrow_mut() = Some(lp.basis()));
        }
        if jcap || solver::rootpar_ph('f') || solver::polish_final('g') {
            POLISH_TOL_LEAK.with(|c| c.set(tol_leak_bound(p, &lp)));
        }
        let mut xn = lp.col_values();
        for j in 0..p.n {
            if p.is_int[j] {
                xn[j] = x[j].round();
            }
        }
        let zn = exact_objective(p, &xn);
        let (vo, vn) = (max_violation(p, x), max_violation(p, &xn));
        let scale = z.abs().max(1.0);
        if env_str!("ENOMOTO_MIP_POLISH_STATS").is_some_and(|v| v.contains('v')) {
            eprintln!(
                "MIP: POLISH_WARM: {st:?}{how} {} iters {:.3}s z {z:.10e} -> {zn:.10e} viol {vo:.3e} -> {vn:.3e} (basis: ints taken out {}, cut rows dropped {}, basic {} of {} rows)",
                lp.total_iterations(),
                t.elapsed().as_secs_f64(),
                info.0,
                info.1,
                info.2,
                p.m
            );
        }
        if (vn <= vo.max(1e-9) && zn <= z + 1e-9 * scale) || vn < vo {
            *x = xn;
            out = WarmPolish::Replaced(zn);
            WARM_POLISH[1].fetch_add(1, Ordering::Relaxed);
        }
    } else {
        WARM_POLISH[2].fetch_add(1, Ordering::Relaxed);
        if env_str!("ENOMOTO_MIP_POLISH_STATS").is_some_and(|v| v.contains('v')) {
            eprintln!("MIP: POLISH_WARM: {st:?}{how} {} iters {:.3}s", lp.total_iterations(), t.elapsed().as_secs_f64());
        }
    }
    WARM_POLISH[4].fetch_add(t.elapsed().as_nanos() as u64, Ordering::Relaxed);
    let ns = t.elapsed().as_nanos() as u64;
    POLISH_AVG.update(|v| v.map_or((0, ns), |(n, s)| (n, s + ns)));
    out
}

thread_local! {
    /// 今の外側の求解で、前処理が「実行不能」と言ったか: 0 言っていない、1 縮約 (行・列の消去、境界の締め、HNFPRE) が言った、
    /// 2 中の探索 (プロービング・LCG) が示した ([`searched_infeasible`]、[`unproved_infeasible`])
    static PRESOLVE_INFEAS: std::cell::Cell<u8> = const { std::cell::Cell::new(0) };
}

/// 前処理の中の探索が示した「実行不能」。外側の求解なら、縮約の答えと分けるために印を付ける
fn searched_infeasible(submip: bool) -> Option<Presolved> {
    if !submip && !PRESOLVE_IN_SUBMIP.with(|f| f.get()) {
        PRESOLVE_INFEAS.with(|f| f.set(2));
    }
    Some(Presolved::Infeasible)
}

/// すべての列が整数列で、係数・右辺・境界も整数、どの行も項の絶対値の和が f64 で整数を正確に表せる大きさ (2^53) までか。前処理の足し引きに丸めが出ない。無限の境界の項は
/// 除く ([`domain::row_round_err`] と同じ。列の上限が無限の enlight11 を疑うと、合同式で 0.01 秒で済む証明に、前処理なしで 5 秒かかる)
fn exact_integer_data(p: &MipProblem) -> bool {
    let int = |v: f64| v == v.round();
    let side = |b: f64| if b.is_finite() { b.abs() } else { 0.0 };
    let lim = 1.0 / f64::EPSILON * 2.0;
    (0..p.n).all(|j| p.is_int[j] && int(p.col_lo[j]) && int(p.col_up[j]))
        && (0..p.m).all(|i| {
            let s: f64 = p.rows[i].iter().map(|&(j, a)| a.abs() * side(p.col_lo[j]).max(side(p.col_up[j]))).sum();
            p.rows[i].iter().all(|&(_, a)| int(a)) && int(p.row_lo[i]) && int(p.row_up[i]) && s + side(p.row_lo[i]).max(side(p.row_up[i])) <= lim
        })
}

/// 「実行不能」の答えを疑うべきか: 係数の範囲が広く ([`domain::wide_range`])、かつ元の行と境界だけの厳密な伝播
/// ([`crate::simplex::lpcheck::proves_infeasible`]) では実行不能を証明できない。
/// `ENOMOTO_T_MIP_INFCHK=0` で確かめない。
/// `presolve` ([`PRESOLVE_INFEAS`]: 前処理の縮約が言った答え) なら、係数の範囲によらず疑う: 連続列を消した 1e-11 の丸めが別の行の係数 3.4e6 で
/// 拡大され、係数の比 7.6e5 の問題を実行不能としていた (fuzz_frac.py の種 2102、analysis/infeas_20261224 の 13 節)。ただし前処理の足し引きが厳密な問題
/// ([`exact_integer_data`]) は除く。前処理の中の探索 (プロービング・衝突の学習) が示した答えは、木の証明と同じく範囲の広い問題だけを疑う
/// (前処理なしでは maritime-jg3d9 が 17 秒 → 120 秒で終わらず、neos-3218348-suir が 2.6 → 22 秒になる)。`ENOMOTO_T_MIP_INFCHK_PRE=0` で範囲の広い問題だけを疑う (前の形)
fn unproved_infeasible(p: &MipProblem, presolve: bool) -> bool {
    if tunable!("ENOMOTO_T_MIP_INFCHK", 1usize, usize) == 0 {
        return false;
    }
    let pre = presolve && tunable!("ENOMOTO_T_MIP_INFCHK_PRE", 1usize, usize) != 0 && !exact_integer_data(p);
    if !pre && !domain::wide_range_at(p, tunable!("ENOMOTO_T_MIP_INFCHK_RANGE", 1e-6, f64)) {
        return false;
    }
    let rows: Vec<(Vec<(usize, f64)>, f64, f64)> = (0..p.m).map(|i| (p.rows[i].clone(), p.row_lo[i], p.row_up[i])).collect();
    !crate::simplex::lpcheck::proves_infeasible(&p.col_lo, &p.col_up, &|j| p.is_int[j], &rows)
}

/// 整数の選び方の一部: 列の範囲と、足した行 `(係数, 下限)`
#[derive(Clone)]
struct Part {
    lo: Vec<f64>,
    up: Vec<f64>,
    rows: Vec<(Vec<(usize, f64)>, f64)>,
}

impl Part {
    /// 点 `x` の整数の選び方だけを除いた残りを、重ならない部分に分ける。範囲の端にない整数列は、その値より下・上・その値に固定、に順に分け、最後 (端にない列を
    /// すべて固定した部分) には、端にある列のどれかが 1 以上離れる行 `Σ (x_j - lo_j) + Σ (up_j - x_j) >= 1` を足す。大きい数で 1 の差を表せなければ `None`
    fn without(mut self, is_int: &[bool], x: &[f64]) -> Option<Vec<Part>> {
        let (mut out, mut row, mut rhs) = (Vec::new(), Vec::new(), 1.0);
        for j in (0..x.len()).filter(|&j| is_int[j]) {
            let (v, l, u) = (x[j].round(), self.lo[j], self.up[j]);
            if l == u {
                continue;
            }
            if v.abs() >= 1e9 || v < l || v > u {
                return None;
            }
            if v == l {
                row.push((j, 1.0));
                rhs += v;
            } else if v == u {
                row.push((j, -1.0));
                rhs -= v;
            } else {
                let (mut below, mut above) = (self.clone(), self.clone());
                below.up[j] = v - 1.0;
                above.lo[j] = v + 1.0;
                out.extend([below, above]);
                (self.lo[j], self.up[j]) = (v, v);
            }
        }
        if !row.is_empty() {
            if rhs.abs() >= 1e9 {
                return None;
            }
            self.rows.push((row, rhs));
            out.push(self);
        }
        Some(out)
    }
}

fn polish_solution(variables: &[VariableData], objective: &Objective, constraints: &[ConstraintRow], p: &MipProblem, x: &mut Vec<f64>, lp: bool) -> f64 {
    for j in 0..p.n {
        if p.is_int[j] {
            x[j] = x[j].round();
        }
    }
    let z = exact_objective(p, x);
    if !lp || p.is_int.iter().all(|&b| b) || env_str!("ENOMOTO_MIP_NO_POLISH").is_some() {
        return z;
    }
    let fixed: Vec<VariableData> = variables
        .iter()
        .enumerate()
        .map(|(j, v)| if p.is_int[j] { VariableData { vtype: VarType::Continuous, lb: x[j], ub: x[j] } } else { v.clone() })
        .collect();
    let r = solve_lp(&fixed, objective, constraints, RootSolver::Simplex, LpOptions::default());
    if let (Status::Optimal, Some(mut xn)) = (r.status, r.x) {
        for j in 0..p.n {
            if p.is_int[j] {
                xn[j] = x[j];
            }
        }
        let zn = exact_objective(p, &xn);
        let (vo, vn) = (max_violation(p, x), max_violation(p, &xn));
        // 違反が増えず目的値も (丸め誤差を除いて) 悪くならなければ採る。違反が真に減るなら、目的値が少し悪くなっても採る:
        // 許容誤差の範囲の違反で目的値が実際の最適値より良く見えていた分 (双対値が大きい行では 1e-9 の違反が 1e-8 程度の
        // 相対差になる。binkar10_1) を正すため
        // 違反の比較には丸め誤差の分 (1e-9) の余裕を持たせる: 元の解の違反がちょうど 0 だと、解き直した解の 1e-15 程度の
        // 丸め誤差だけで捨てていた (bppc4-08 で目的値 59.994 -> 57 の研磨を捨てていた)
        let scale = z.abs().max(1.0);
        // `ENOMOTO_MIP_POLISH_STRICT` (試作): 違反が真に減るなら目的値の悪化の大きさによらず採る。違反は行ごとに許容誤差以下でも、
        // 多くの行で積もると目的値を許容誤差よりずっと大きく動かす (neos-5188808-nattai: 112 行 × 9.5e-7 で 1e-4)
        // 違反の最大 (`max_violation`) は行の大きさを見ないので、右辺 2e11 の行の計算の丸め (1e-5 ほど) に隠れて、小さい行の本当の破れを見逃す。
        // 最後の確かめ (`is_feasible`) を通っている点を、通らない点に置き換えない (lp_fuzz_wide の種 9064360: 右辺 5e4 の行を 4.9e-6 破る点に
        // 替えていた。`ENOMOTO_T_MIP_POLISH_FEAS=0` で以前の形。analysis/widecoef_20261224 の 54 節)
        let worse = |p: &MipProblem| tunable!("ENOMOTO_T_MIP_POLISH_FEAS", 1usize, usize) != 0 && !p.is_feasible(&xn, domain::FEASTOL) && p.is_feasible(x, domain::FEASTOL);
        if ((vn <= vo.max(1e-9) && zn <= z + 1e-9 * scale) || (vn < vo && (polish_strict() || zn <= z + 1e-6 * scale))) && !worse(p) {
            *x = xn;
            return zn;
        }
    }
    z
}

/// 行・列を種 `seed` の乱数で並べ替えた同値な問題と、列の対応 (新しい列 q は元の列 `cp[q]`) を作る
/// (試作 `ENOMOTO_MIP_PERMRACE` の 2 本目の求解用)
fn permuted_problem(p: &MipProblem, seed: u64) -> (MipProblem, Vec<usize>) {
    let (cp, rp) = random_orders(p, seed);
    (reorder_problem(p, &cp, &rp), cp)
}

/// 種 `seed` の乱数の列の順・行の順
fn random_orders(p: &MipProblem, seed: u64) -> (Vec<usize>, Vec<usize>) {
    let mut st = seed.wrapping_mul(0x9e37_79b9_7f4a_7c15).wrapping_add(0x1234_5678);
    let mut next = move || {
        st ^= st << 13;
        st ^= st >> 7;
        st ^= st << 17;
        st
    };
    let mut cp: Vec<usize> = (0..p.n).collect();
    for i in (1..p.n).rev() {
        let k = (next() % (i as u64 + 1)) as usize;
        cp.swap(i, k);
    }
    let mut rp: Vec<usize> = (0..p.m).collect();
    for i in (1..p.m).rev() {
        let k = (next() % (i as u64 + 1)) as usize;
        rp.swap(i, k);
    }
    (cp, rp)
}

/// 試作 `ENOMOTO_MIP_ORDINV` の `c` (crate::presolve::ordkey): 行・列を鍵 (並びに依らないハッシュ) の順に並べ直した問題と列の対応
/// (新しい列 q は元の列 `cp[q]`)。鍵が同じなら元の番号の順
fn canonical_problem(p: &MipProblem) -> (MipProblem, Vec<usize>) {
    let rr: Vec<(Vec<(usize, f64)>, f64, f64)> = (0..p.m).map(|i| (p.rows[i].clone(), p.row_lo[i], p.row_up[i])).collect();
    let salt = tunable!("ENOMOTO_T_MIP_ORDINV_SALT", 0u64, u64);
    // 精密化は `ENOMOTO_T_MIP_ORDINV_ROUNDS` 回 (既定 8。色の数が増えなくなれば打ち切る代わりに固定回数)
    let rounds = tunable!("ENOMOTO_T_MIP_ORDINV_ROUNDS", 8usize, usize);
    let (rk, ck) = crate::presolve::ordkey::row_and_column_keys(p.n, &rr, &p.cost, &p.col_lo, &p.col_up, &p.is_int, salt, rounds);
    if env_str!("ENOMOTO_MIP_LOG").is_some() {
        let distinct = |v: &[u64]| v.iter().collect::<crate::fixhash::HashSet<_>>().len();
        eprintln!("MIP: ORDINV c: canonical order by keys ({rounds} rounds): {} distinct column keys of {}, {} distinct row keys of {}", distinct(&ck), p.n, distinct(&rk), p.m);
    }
    let mut cp: Vec<usize> = (0..p.n).collect();
    cp.sort_by_key(|&j| (ck[j], j));
    let mut rp: Vec<usize> = (0..p.m).collect();
    rp.sort_by_key(|&i| (rk[i], i));
    (reorder_problem(p, &cp, &rp), cp)
}

/// 列を `cp` (新しい列 q は元の列 `cp[q]`)、行を `rp` の順に並べ直した同値な問題
fn reorder_problem(p: &MipProblem, cp: &[usize], rp: &[usize]) -> MipProblem {
    let mut inv = vec![0usize; p.n];
    for (q, &j) in cp.iter().enumerate() {
        inv[j] = q;
    }
    let pick = |v: &Vec<f64>| cp.iter().map(|&j| v[j]).collect::<Vec<f64>>();
    let rows: Vec<Vec<(usize, f64)>> = rp
        .iter()
        .map(|&i| {
            let mut r: Vec<(usize, f64)> = p.rows[i].iter().map(|&(j, a)| (inv[j], a)).collect();
            r.sort_unstable_by_key(|e| e.0);
            r
        })
        .collect();
    let mut q = MipProblem::from_rows(
        pick(&p.col_lo),
        pick(&p.col_up),
        pick(&p.cost),
        p.offset,
        p.sense_sign,
        cp.iter().map(|&j| p.is_int[j]).collect(),
        rows,
        rp.iter().map(|&i| p.row_lo[i]).collect(),
        rp.iter().map(|&i| p.row_up[i]).collect(),
    );
    let lit = |l: u32| -> u32 { 2 * inv[(l / 2) as usize] as u32 + (l % 2) };
    q.conflict_edges = p.conflict_edges.iter().map(|&(a, b)| (lit(a), lit(b))).collect();
    q.implied_bounds = p.implied_bounds.iter().map(|&(j, v, k, u, b)| (inv[j as usize] as u32, v, inv[k as usize] as u32, u, b)).collect();
    q
}

/// `ENOMOTO_MIP_REORDER` (既定は `h`、`0` で切る。analysis/reorder_20261227・analysis/orderkind_20261228): 名前と入力の順に依らない、
/// 中身から決めた順 ([`rcm_orders`]) に行と列を並べ直して解き、解を元の並びに戻す。混ぜた並びの入力で、置き場所と道筋の損を戻すため。
/// - `h`: 元の並びが混ぜた並びに近いとき ([`shuffled_like`]) だけ `s` と同じ形で並べ直す。作り手の並びの入力の多くは門が閉じ、道筋は切ったときと同じ
/// - `s`: 元の順と並べ直した順の近さ ([`order_spans`] の行の幅 + 列の幅) を比べ、元のほうが近い (以下) なら元のまま解く
/// - `a`: いつも並べ直す (正しさの確かめ用)
fn reorder_mode() -> Option<char> {
    env_def!("ENOMOTO_MIP_REORDER", "h").and_then(|v| v.chars().next()).filter(|c| matches!(c, 'a' | 's' | 'h'))
}

/// 列と行の「種類」 (名前も番号も使わない粗い組、analysis/orderkind_20261228 の `permkind.py` と同じ分け方)。
/// 列: (整数か, 上下限の形, 次数の round(log2), 費用の符号)。行: (型, 次数の round(log2), 係数の形)。
/// 返すのは頂点 (列 0..n、行 n..n+m) ごとの種類の番号 (組の小さい順、列が先)
fn vertex_kinds(p: &MipProblem) -> Vec<u32> {
    let lg = |d: usize| if d == 0 { -1i32 } else { (d as f64).log2().round() as i32 };
    let inf = |v: f64| v.abs() >= 1e20;
    let mut t: Vec<(u8, u8, i32, u8)> = Vec::with_capacity(p.n + p.m);
    for j in 0..p.n {
        let (l, u) = (p.col_lo[j], p.col_up[j]);
        let b = if l == u {
            0
        } else if l == 0.0 && u == 1.0 {
            1
        } else {
            2 + 2 * (if l == 0.0 { 0 } else if inf(l) { 1 } else { 2 }) + inf(u) as u8
        };
        let c = p.cost[j];
        t.push((p.is_int[j] as u8, b, lg(p.cols[j].len()), if c > 0.0 { 2 } else { (c < 0.0) as u8 }));
    }
    for i in 0..p.m {
        let (l, u) = (p.row_lo[i], p.row_up[i]);
        let ty = if l == u { 0 } else if inf(l) { 1 } else if inf(u) { 2 } else { 3 };
        let r = &p.rows[i];
        let a0 = r.first().map_or(0.0, |e| e.1.abs());
        let same_abs = r.iter().all(|e| e.1.abs() == a0);
        let same_sign = r.iter().all(|e| (e.1 > 0.0) == (r[0].1 > 0.0));
        let s = 2 * (if !same_abs { 2 } else { (a0 != 1.0) as u8 }) + same_sign as u8;
        t.push((10 + ty, 0, lg(r.len()), s));
    }
    let mut u = t.clone();
    u.sort_unstable();
    u.dedup();
    t.iter().map(|x| u.binary_search(x).unwrap() as u32).collect()
}

/// 門 ([`shuffled_like`]) の比べ先の、整えた並び: 行と列の 2 部グラフを幅優先でたどり (隣は (種類, 入力の番号) の順)、たどった順を保ったまま種類ごとに固める。
/// 種類の中の順が、別の種類との対応でそろう (x_ij の塊と y_j の塊が同じ j の順になる)。同点は入力の番号で崩すので、
/// 作り手の並びの入力では、その順がなるべく残る。始点は成分の (次数, 番号) の最小の列から 2 回たどった端
fn kind_orders(p: &MipProblem, kind: &[u32]) -> (Vec<usize>, Vec<usize>) {
    let (n, tot) = (p.n, p.n + p.m);
    let deg = |u: usize| if u < n { p.cols[u].len() } else { p.rows[u - n].len() };
    let mut mark = vec![0u32; tot];
    let mut lvl = vec![0u32; tot];
    let mut stamp = 0u32;
    let mut nb: Vec<usize> = Vec::new();
    let mut bfs = |s: usize, mark: &mut Vec<u32>, lvl: &mut Vec<u32>| -> Vec<usize> {
        stamp += 1;
        let mut out = vec![s];
        mark[s] = stamp;
        lvl[s] = 0;
        let mut h = 0;
        while h < out.len() {
            let u = out[h];
            h += 1;
            nb.clear();
            if u < n {
                nb.extend(p.cols[u].iter().map(|&(i, _)| n + i).filter(|&w| mark[w] != stamp));
            } else {
                nb.extend(p.rows[u - n].iter().map(|&(j, _)| j).filter(|&w| mark[w] != stamp));
            }
            nb.sort_unstable_by_key(|&w| (kind[w], w));
            nb.dedup();
            for &w in nb.iter() {
                mark[w] = stamp;
                lvl[w] = lvl[u] + 1;
                out.push(w);
            }
        }
        out
    };
    let mut seen = vec![false; tot];
    let mut comps: Vec<(usize, usize, Vec<usize>)> = Vec::new();
    for s in 0..tot {
        if seen[s] {
            continue;
        }
        let comp = bfs(s, &mut mark, &mut lvl);
        for &u in &comp {
            seen[u] = true;
        }
        let mut st = comp.iter().copied().filter(|&u| u < n).min_by_key(|&u| (deg(u), u)).unwrap_or(s);
        let mut o = if st == s { comp } else { bfs(st, &mut mark, &mut lvl) };
        for _ in 0..2 {
            let top = o.iter().map(|&u| lvl[u]).max().unwrap_or(0);
            let nst = o.iter().copied().filter(|&u| lvl[u] == top).min_by_key(|&u| (u >= n, deg(u), u)).unwrap_or(st);
            if nst == st {
                break;
            }
            st = nst;
            o = bfs(st, &mut mark, &mut lvl);
        }
        comps.push((usize::MAX - o.len(), s, o));
    }
    comps.sort_unstable_by_key(|x| (x.0, x.1));
    let order: Vec<usize> = comps.into_iter().flat_map(|c| c.2).collect();
    // 種類の塊の順は、たどって初めて出た順
    let mut first = vec![usize::MAX; tot];
    for (k, &u) in order.iter().enumerate() {
        let f = &mut first[kind[u] as usize];
        *f = (*f).min(k);
    }
    let mut cp: Vec<usize> = order.iter().copied().filter(|&u| u < n).collect();
    let mut rp: Vec<usize> = order.iter().copied().filter(|&u| u >= n).collect();
    cp.sort_by_key(|&u| first[kind[u] as usize]);
    rp.sort_by_key(|&u| first[kind[u] as usize]);
    rp.iter_mut().for_each(|u| *u -= n);
    (cp, rp)
}

/// 並びの乱れ: 行ごと・列ごとに、つながる相手を種類ごとに分け、種類の中の順位の隣どうしの間隔が 1 つ前の間隔と違う割合 (行と列を合わせて数える)。
/// 添字の輪で作った並びでは間隔が一定なので 0 に近く、混ぜた並びでは 1 に近い。種類の順や混ざり方には依らない
fn order_breaks(p: &MipProblem, kind: &[u32], cp: &[usize], rp: &[usize]) -> f64 {
    let n = p.n;
    let mut cnt = vec![0i64; kind.iter().map(|&k| k as usize + 1).max().unwrap_or(0)];
    let mut rank = vec![0i64; n + p.m];
    for u in cp.iter().copied().chain(rp.iter().map(|&i| n + i)) {
        let c = &mut cnt[kind[u] as usize];
        rank[u] = *c;
        *c += 1;
    }
    let (mut bad, mut all) = (0u64, 0u64);
    // (種類, 順位) を 1 語に詰めて並べる (順位は 2^40 より小さい)。種類が同じ 3 つでは、鍵の差 = 順位の差
    let mut v: Vec<u64> = Vec::new();
    for (lists, base) in [(&p.rows, 0usize), (&p.cols, n)] {
        for l in lists.iter().filter(|l| l.len() > 2) {
            v.clear();
            v.extend(l.iter().map(|&(w, _)| (kind[base + w] as u64) << 40 | rank[base + w] as u64));
            v.sort_unstable();
            for w in v.windows(3) {
                if w[0] >> 40 == w[2] >> 40 {
                    all += 1;
                    bad += (w[2] - w[1] != w[1] - w[0]) as u64;
                }
            }
        }
    }
    bad as f64 / all.max(1) as f64
}

/// `ENOMOTO_MIP_REORDER=h` の門: 元の並びの乱れ ([`order_breaks`]) が、[`kind_orders`] の順の乱れと、決まった乱数で混ぜた順の乱れの真ん中より大きい
/// (= 整えた並びより混ぜた並びに近い) か。元の乱れが整えた順の乱れ以下なら閉じる
fn shuffled_like(p: &MipProblem, verbose: bool) -> bool {
    let t0 = std::time::Instant::now();
    let kind = vertex_kinds(p);
    let id_c: Vec<usize> = (0..p.n).collect();
    let id_r: Vec<usize> = (0..p.m).collect();
    let b0 = order_breaks(p, &kind, &id_c, &id_r);
    let shuffled = |len: usize, salt: u64| {
        let mut v: Vec<usize> = (0..len).collect();
        v.sort_unstable_by_key(|&j| (crate::presolve::ordkey::mix((j as u64 + 1).wrapping_mul(0x9e37_79b9_7f4a_7c15) ^ salt), j));
        v
    };
    let br = order_breaks(p, &kind, &shuffled(p.n, 1), &shuffled(p.m, 2));
    // 整えた順の乱れ b1 は 0 以上なので、b0 <= br / 2 なら b1 を数えなくても閉じると決まる
    let b1 = if b0 <= 0.5 * br {
        f64::NAN
    } else {
        let (cp, rp) = kind_orders(p, &kind);
        order_breaks(p, &kind, &cp, &rp)
    };
    // 整えた順が混ぜた順より乱れていれば (b1 >= br) 開かない (`ENOMOTO_MIP_REORDER_TIDY=0` で見ない、analysis/orderkind_20261228)。
    // 3 つの乱れがほぼ同じ問題 (mas76: 0.1123・0.1119・0.1090) では、上の 2 つの条件だけだと並べ直しても整わないのに開く
    let tidy = env_str!("ENOMOTO_MIP_REORDER_TIDY").is_some_and(|v| v == "0") || b1 < br;
    let open = !b1.is_nan() && b0 > b1 && b0 > 0.5 * (b1 + br) && tidy;
    if verbose {
        eprintln!("MIP: REORDER h gate: order breaks original {b0:.4} arranged {b1:.4} shuffled {br:.4}; {} ({:.3}s)", if open { "open" } else { "closed" }, t0.elapsed().as_secs_f64());
    }
    open
}

/// 並びの近さ: (行の幅, 列の幅)。行の幅は、非零が 2 つ以上の行ごとの (列の位置の最大 − 最小) / (n − 1) の平均。
/// 列の幅は同じものを列ごとに行の位置で (/ (m − 1))。`cpos[j]` は列 j の位置、`rpos[i]` は行 i の位置
fn order_spans(p: &MipProblem, cpos: &[usize], rpos: &[usize]) -> (f64, f64) {
    let span = |lists: &Vec<Vec<(usize, f64)>>, pos: &[usize], len: usize| {
        let (mut s, mut k) = (0.0f64, 0usize);
        for l in lists.iter() {
            if l.len() < 2 {
                continue;
            }
            let (mut lo, mut hi) = (usize::MAX, 0usize);
            for &(j, _) in l {
                lo = lo.min(pos[j]);
                hi = hi.max(pos[j]);
            }
            s += (hi - lo) as f64 / (len.max(2) - 1) as f64;
            k += 1;
        }
        s / k.max(1) as f64
    };
    (span(&p.rows, cpos, p.n), span(&p.cols, rpos, p.m))
}

/// 中身から決めた列の順と行の順 (新しい列 q は元の列 `cp[q]`、新しい行 k は元の行 `rp[k]`)。行と列の 2 部グラフの逆 Cuthill–McKee:
/// - 頂点の鍵は (次数, 色)。色は [`crate::presolve::ordkey::row_and_column_keys`] (係数・費用・境界・整数性からの色の精密化 8 回)。
///   鍵が同じ頂点の間だけ入力の番号で崩す
/// - 成分ごとに、鍵の最小の列から BFS を 2 回して端に近い始点 (最後の段の鍵の最小の列) を選び、そこからの BFS (隣は鍵の順) を逆にする
/// - 成分どうしは (大きい順, 始点の色)
fn rcm_orders(p: &MipProblem) -> (Vec<usize>, Vec<usize>) {
    let (n, m) = (p.n, p.m);
    let rr: Vec<(Vec<(usize, f64)>, f64, f64)> = (0..m).map(|i| (p.rows[i].clone(), p.row_lo[i], p.row_up[i])).collect();
    let (rk, ck) = crate::presolve::ordkey::row_and_column_keys(n, &rr, &p.cost, &p.col_lo, &p.col_up, &p.is_int, 0, 8);
    drop(rr);
    let tot = n + m;
    let deg = |u: usize| if u < n { p.cols[u].len() } else { p.rows[u - n].len() };
    let key = |u: usize| (deg(u), if u < n { ck[u] } else { rk[u - n] }, u);
    let mut mark = vec![0u32; tot];
    let mut lvl = vec![0u32; tot];
    let mut stamp = 0u32;
    let mut nb: Vec<usize> = Vec::new();
    let mut bfs = |s: usize, mark: &mut Vec<u32>, lvl: &mut Vec<u32>| -> Vec<usize> {
        stamp += 1;
        let mut out = vec![s];
        mark[s] = stamp;
        lvl[s] = 0;
        let mut h = 0;
        while h < out.len() {
            let u = out[h];
            h += 1;
            nb.clear();
            if u < n {
                nb.extend(p.cols[u].iter().map(|&(i, _)| n + i).filter(|&w| mark[w] != stamp));
            } else {
                nb.extend(p.rows[u - n].iter().map(|&(j, _)| j).filter(|&w| mark[w] != stamp));
            }
            nb.sort_unstable_by_key(|&w| key(w));
            nb.dedup();
            for &w in nb.iter() {
                mark[w] = stamp;
                lvl[w] = lvl[u] + 1;
                out.push(w);
            }
        }
        out
    };
    let mut start: Vec<usize> = (0..tot).collect();
    start.sort_unstable_by_key(|&u| key(u));
    let mut seen = vec![false; tot];
    let mut comps: Vec<(usize, u64, Vec<usize>)> = Vec::new();
    for &s in &start {
        if seen[s] {
            continue;
        }
        let comp = bfs(s, &mut mark, &mut lvl);
        for &u in &comp {
            seen[u] = true;
        }
        let mut st = comp.iter().copied().filter(|&u| u < n).min_by_key(|&u| key(u)).unwrap_or(s);
        let mut order = comp;
        for _ in 0..2 {
            order = bfs(st, &mut mark, &mut lvl);
            let top = order.iter().map(|&u| lvl[u]).max().unwrap_or(0);
            let last = |only_cols: bool| order.iter().copied().filter(|&u| lvl[u] == top && (!only_cols || u < n)).min_by_key(|&u| key(u));
            let nst = last(true).or_else(|| last(false)).unwrap_or(st);
            if nst == st {
                break;
            }
            st = nst;
        }
        let mut order = bfs(st, &mut mark, &mut lvl);
        order.reverse();
        let c = key(st).1;
        comps.push((usize::MAX - order.len(), c, order));
    }
    comps.sort_unstable_by_key(|x| (x.0, x.1));
    let mut cp = Vec::with_capacity(n);
    let mut rp = Vec::with_capacity(m);
    for (_, _, o) in comps {
        for u in o {
            if u < n {
                cp.push(u);
            } else {
                rp.push(u - n);
            }
        }
    }
    (cp, rp)
}

/// `ENOMOTO_MIP_REORDER` の入口: 並べ直すなら (並べ直した問題, 列の対応) を返す。元のまま解くなら `None` (切ったときと同じ道筋)
fn reorder_rcm(p: &MipProblem, verbose: bool) -> Option<(MipProblem, Vec<usize>)> {
    let mode = reorder_mode()?;
    // `h`: 門 ([`shuffled_like`]) が開いたときだけ `s` と同じ形で並べ直す
    if mode == 'h' && !shuffled_like(p, verbose) {
        return None;
    }
    let t0 = std::time::Instant::now();
    let (cp, rp) = rcm_orders(p);
    let t_order = t0.elapsed().as_secs_f64();
    let pos = |o: &[usize], len: usize| {
        let mut v = vec![0usize; len];
        for (k, &j) in o.iter().enumerate() {
            v[j] = k;
        }
        v
    };
    let id_c: Vec<usize> = (0..p.n).collect();
    let id_r: Vec<usize> = (0..p.m).collect();
    let (r0, c0) = order_spans(p, &id_c, &id_r);
    let (r1, c1) = order_spans(p, &pos(&cp, p.n), &pos(&rp, p.m));
    let keep = matches!(mode, 's' | 'h') && r0 + c0 <= r1 + c1;
    let out = (!keep).then(|| (reorder_problem(p, &cp, &rp), cp));
    if verbose {
        eprintln!(
            "MIP: REORDER {mode}: rows {} cols {} nnz {}; spans (row, column) original ({r0:.4}, {c0:.4}) reordered ({r1:.4}, {c1:.4}); use {} (order {t_order:.3}s, total {:.3}s)",
            p.m,
            p.n,
            p.nnz,
            if keep { "original" } else { "reordered" },
            t0.elapsed().as_secs_f64()
        );
    }
    out
}
thread_local! {
    /// 診断 `ENOMOTO_MIP_DIAG_PREDUMP` ([`diag_pre_input`]): 並べ替えた問題の列 q が元の列 `cp[q]` であることと、前処理の前の元の列の境界・整数か
    static DIAG_PRE: std::cell::RefCell<Option<(Vec<usize>, Vec<f64>, Vec<f64>, Vec<bool>)>> = const { std::cell::RefCell::new(None) };
}

/// 診断 `ENOMOTO_MIP_DIAG_PREDUMP=ファイル` (既定オフ、analysis/presolveorder_20261204): 一番外の求解で前処理だけを回し、前処理の後の
/// 列の境界・含意・衝突の組を元の列の番号で書き出して、プロセスを終える (求解はしない)
pub(crate) fn diag_predump_on() -> bool {
    env_str!("ENOMOTO_MIP_DIAG_PREDUMP").is_some()
}

/// 診断の入口 ([`solve_mip`] で問題を作った直後):
/// - `ENOMOTO_MIP_DIAG_PREBOUNDS=ファイル`: 行 `j 下限 上限` (元の列の番号) で列の境界を締める (緩めはしない)。合わせた推論を入れて解く確かめ用
/// - `ENOMOTO_MIP_DIAG_PREORDER=k` (`ENOMOTO_MIP_DIAG_PREDUMP` と一緒のときだけ): k ≥ 1 なら行・列を種 k の乱数で並べ替えた同値な問題
///   ([`permuted_problem`]) を前処理にかける。並べ替えは種から決まる。前処理の各段が行・列を見る順が変わる。0・未設定は並べ替えない
/// どれも未設定なら問題をそのまま返す (道筋は変わらない)
/// - `ENOMOTO_MIP_FORMUP_CHECK_INPUT=ファイル` (列の順の値): 読んだままの問題に `ENOMOTO_MIP_FORMUP` の手だけをかけ、足す行・置き換えた問題を点が破らないかを出して終える
/// - `ENOMOTO_MIP_CONGFIX_CHECK_INPUT=ファイル` (列の順の値): 読んだままの問題に [`hnf::candidates`] だけをかけ、締めた境界・等式にした行・
///   「実行不能」を点が破らないかを出して、プロセスを終える (求解はしない)
fn diag_pre_input(mut p: MipProblem) -> MipProblem {
    if let Some(f) = env_str!("ENOMOTO_MIP_CONGFIX_CHECK_INPUT") {
        let x: Vec<f64> = std::fs::read_to_string(f).unwrap_or_default().split_whitespace().filter_map(|v| v.parse().ok()).collect();
        let c = hnf::candidates(&p, &vec![true; p.n], &[]);
        let same = x.len() == p.n;
        let bad = (0..p.n).filter(|&j| same && (x[j] < c.lo[j] - 1e-6 || x[j] > c.up[j] + 1e-6)).count();
        let badrow = c.must.iter().filter(|&&i| same && p.rows[i].iter().all(|e| x[e.0].abs() < 0.5 || p.col_lo[e.0] == p.col_up[e.0])).count();
        eprintln!("CONGFIX_INPUT: 列 {} 同じ {same} 点が実行可能 {} 固定 {} 締め {} 等式 {} 実行不能 {} 破る {bad} {badrow} 手間 {}", p.n, same && p.is_feasible(&x, 1e-5), c.fixed, c.tightened, c.must.len(), c.infeasible, c.work);
        std::process::exit(0);
    }
    if let Some(f) = env_str!("ENOMOTO_MIP_FORMUP_CHECK_INPUT") {
        formup::check_input(&p, &std::fs::read_to_string(f).unwrap_or_default());
        std::process::exit(0);
    }
    if let Some(f) = env_str!("ENOMOTO_MIP_DIAG_PREBOUNDS") {
        let s = std::fs::read_to_string(f).unwrap_or_default();
        let (mut nlo, mut nup) = (0usize, 0usize);
        for l in s.lines() {
            let t: Vec<&str> = l.split_whitespace().collect();
            if t.len() != 3 {
                continue;
            }
            let (Ok(j), Ok(lo), Ok(up)) = (t[0].parse::<usize>(), t[1].parse::<f64>(), t[2].parse::<f64>()) else { continue };
            if j >= p.n {
                continue;
            }
            if lo > p.col_lo[j] {
                p.col_lo[j] = lo;
                nlo += 1;
            }
            if up < p.col_up[j] {
                p.col_up[j] = up;
                nup += 1;
            }
        }
        eprintln!("MIP: DIAG_PREBOUNDS: tightened {nlo} lower and {nup} upper bounds from {f}");
    }
    if !diag_predump_on() {
        return p;
    }
    let seed: u64 = env_str!("ENOMOTO_MIP_DIAG_PREORDER").and_then(|v| v.parse().ok()).unwrap_or(0);
    let (q, cp) = if seed > 0 { permuted_problem(&p, seed) } else { (p.clone(), (0..p.n).collect()) };
    DIAG_PRE.with(|d| *d.borrow_mut() = Some((cp, p.col_lo.clone(), p.col_up.clone(), p.is_int.clone())));
    q
}

/// [`diag_predump_on`] の書き出し (一番外の求解の前処理の終わりに呼ぶ)。`prob` は前処理の後の問題 (前処理は列の番号を保つ。
/// 尺度 `d` で x = d·x' と戻す)、`postsolve` で消した列 (代入・平行な列・強制列・スラック列) は元の変数の境界を言えないので「残らない」とする。
/// 行の形式 (番号は元の列):
/// - `H 状態 行 列 非零 秒 手間 hnf`
/// - `C j 元の下限 元の上限 下限 上限 残ったか 整数か`
/// - `E a b`: 衝突の組 (文字 `2j` は x_j = 1、`2j+1` は x_j = 0。残った 0-1 列どうし、前処理の後の行と衝突の組から作るクリーク表の辺)
/// - `L 文字...`: 長いクリーク行 (辺にしなかったもの。`ENOMOTO_MIP_CLQROW` のときだけ) は数だけ `H` の後の `X` 行に書く
/// - `I j v k 上限か b`: 含意 x_j = v ⇒ x_k ≤ b (上限) / ≥ b
/// 書いたらプロセスを終える
fn diag_predump(prob: Option<(&MipProblem, &[crate::presolve::PostsolveStep], &[f64])>, status: &str, secs: f64, ticks: f64, hnf: bool) {
    let Some(f) = env_str!("ENOMOTO_MIP_DIAG_PREDUMP") else { return };
    use std::fmt::Write as _;
    let Some((cp, lo0, up0, int0)) = DIAG_PRE.with(|d| d.borrow_mut().take()) else { return };
    let n0 = cp.len();
    let mut out = String::new();
    match prob {
        Some((q, post, d)) if q.n >= n0 && d.len() >= n0 => {
            let _ = writeln!(out, "H {status} {} {} {} {secs:.4} {ticks:.0} {}", q.m, q.n, q.nnz, hnf as u8);
            // 後処理で値を決める列は残らない (`Sub` の項がないものは値で固定)
            let mut kept = vec![true; q.n];
            let mut fixv: Vec<Option<f64>> = vec![None; q.n];
            for s in post {
                use crate::presolve::PostsolveStep as P;
                match s {
                    P::Sub(sub) => {
                        if sub.terms.is_empty() && sub.coeff != 0.0 && kept[sub.var] && fixv[sub.var].is_none() {
                            fixv[sub.var] = Some(sub.rhs / sub.coeff);
                        } else {
                            fixv[sub.var] = None;
                        }
                        kept[sub.var] = false;
                    }
                    P::ParallelCol(s) => {
                        kept[s.var] = false;
                        kept[s.kept] = false;
                        fixv[s.var] = None;
                        fixv[s.kept] = None;
                    }
                    P::Forcing(s) => {
                        kept[s.var] = false;
                        fixv[s.var] = None;
                    }
                    P::Slack(s) => {
                        kept[s.var] = false;
                        fixv[s.var] = None;
                    }
                }
            }
            let bnd = |qj: usize| -> (f64, f64) {
                let (a, b) = (q.col_lo[qj] * d[qj], q.col_up[qj] * d[qj]);
                if d[qj] < 0.0 { (b, a) } else { (a, b) }
            };
            for qj in 0..n0 {
                let j = cp[qj];
                let (k, (lo, up)) = match (kept[qj], fixv[qj]) {
                    (true, _) => (1, bnd(qj)),
                    (false, Some(v)) => (2, (v * d[qj], v * d[qj])),
                    (false, None) => (0, (f64::NEG_INFINITY, f64::INFINITY)),
                };
                let _ = writeln!(out, "C {j} {:e} {:e} {lo:e} {up:e} {k} {}", lo0[j], up0[j], int0[j] as u8);
            }
            // 衝突の組: 残った 0-1 列 (尺度 1) どうし
            let ok01 = |qj: usize| qj < n0 && kept[qj] && d[qj] == 1.0 && q.is_int[qj] && q.col_lo[qj] >= 0.0 && q.col_up[qj] <= 1.0 && q.col_lo[qj] < q.col_up[qj];
            let binary: Vec<bool> = (0..q.n).map(|j| q.is_int[j] && q.col_lo[j] >= 0.0 && q.col_up[j] <= 1.0).collect();
            let g = clique::CliqueGraph::build_with(q.n, &q.rows, &q.row_lo, &q.row_up, &binary, &q.col_lo, &q.col_up, &q.conflict_edges);
            let lit = |l: u32| -> u32 { 2 * cp[(l / 2) as usize] as u32 + (l % 2) };
            let _ = writeln!(out, "X edges_all {} long_rows {} conflict_edges {} implied_bounds {}", g.num_edges(), g.num_long_rows(), q.conflict_edges.len(), q.implied_bounds.len());
            // 衝突の組が `ENOMOTO_T_MIP_DIAG_PREDUMP_MAX_EDGES` (既定 400 万) を超えるなら書かない (書き出しの大きさを抑える。数は `X` 行にある)
            let max_edges = tunable!("ENOMOTO_T_MIP_DIAG_PREDUMP_MAX_EDGES", 4_000_000usize, usize);
            let write_edges = g.num_edges() <= max_edges;
            if !write_edges {
                let _ = writeln!(out, "X edges_skipped {}", g.num_edges());
            }
            for u in 0..(2 * q.n) as u32 {
                if !write_edges || !ok01((u / 2) as usize) {
                    continue;
                }
                for &v in g.neighbors(u) {
                    if v > u && ok01((v / 2) as usize) {
                        let (a, b) = (lit(u), lit(v));
                        let _ = writeln!(out, "E {} {}", a.min(b), a.max(b));
                    }
                }
            }
            for &(j, v, k, upper, b) in &q.implied_bounds {
                let (j, k) = (j as usize, k as usize);
                if ok01(j) && k < n0 && kept[k] && d[k] > 0.0 {
                    let _ = writeln!(out, "I {} {} {} {} {:e}", cp[j], v as u8, cp[k], upper as u8, b * d[k]);
                }
            }
        }
        Some((q, _, _)) => {
            let _ = writeln!(out, "H mismatch {} {} {} {secs:.4} {ticks:.0} {}", q.m, q.n, q.nnz, hnf as u8);
        }
        None => {
            let _ = writeln!(out, "H {status} 0 0 0 {secs:.4} {ticks:.0} 0");
        }
    }
    if let Err(e) = std::fs::write(f, out) {
        eprintln!("MIP: DIAG_PREDUMP: cannot write {f}: {e}");
    }
    std::process::exit(0);
}

/// 求解を回すスレッドのスタックの大きさ。再スタートは求解の入れ子の呼び出し (1 段で約 0.2 MB) で、回数の上限は既定で外してある
/// (NOCONST の `rstmax`) ので、rayon の既定の 2 MB では約 10 回の再スタートであふれて落ちていた (analysis/objub_20261226 の 5 節)。
/// 使った分しか実メモリは取られない
pub(crate) const SOLVE_STACK: usize = 256 << 20;

/// 試作 `ENOMOTO_MIP_PERMRACE` (既定では使わない。analysis/robust2_20261114.md の「4」): スレッドを半分ずつに分け、元の問題と
/// 行・列を並べ替えた同値な問題 ([`permuted_problem`]) を同時に解く。並べ替えると前処理の後の列の順・同点の崩し方・候補の順が
/// 変わり、流れ (崖のどちら側に落ちるか) が別になる (analysis/robust_20261114.md: 揺れの元は種より並べ替えのほうが大きい)。
/// 見つけた解の目的値は [`solver::Portfolio`] で共有して互いの打ち切りに使い、片方が探索を終えたら (最適・実行不能) もう片方を止める
/// ([`solve_portfolio`] と同じ)。並べ替えた側の解は元の列の並びに戻して返す。値の数字 k があれば並べ替えの種を k にする (既定 1)
fn solve_permrace(p: &MipProblem, params: MipParams) -> solver::MipResult {
    use std::sync::atomic::Ordering;
    let shared = std::sync::Arc::new(solver::Portfolio::new());
    let use_presolve = env_str!("ENOMOTO_MIP_NO_PRESOLVE").is_none();
    let proven: std::sync::Mutex<Option<f64>> = std::sync::Mutex::new(None);
    let seed = env_str!("ENOMOTO_MIP_PERMRACE").and_then(|v| v.trim_matches(|c: char| !c.is_ascii_digit()).parse::<u64>().ok()).unwrap_or(1);
    let (pp, cp) = permuted_problem(p, seed);
    let t0 = params.threads.div_ceil(2);
    let t1 = (params.threads - t0).max(1);
    if params.verbose {
        eprintln!("MIP: PERMRACE: the original problem with {t0} threads and a permuted copy (seed {seed}) with {t1} threads");
    }
    let results: Vec<solver::MipResult> = std::thread::scope(|sc| {
        let hs: Vec<_> = [(p, t0, 0usize), (&pp, t1, 1usize)]
            .into_iter()
            .map(|(q, th, k)| {
                let shared = shared.clone();
                let proven = &proven;
                let params = MipParams { verbose: params.verbose && k == 0, threads: th, ..params };
                std::thread::Builder::new().name("e-race".into())
                    .stack_size(256 << 20)
                    .spawn_scoped(sc, crate::mip::domain::own(move || {
                        crate::solvestack::enter(256 << 20);
                        solver::MIP_THREADS_TL.with(|c| c.set(th));
                        solver::set_thread_portfolio(Some(shared.clone()));
                        let r = solve_problem(q, params, use_presolve);
                        solver::set_thread_portfolio(None);
                        let stopped = shared.stop.load(Ordering::Relaxed);
                        if !stopped && matches!(r.status, MipStatus::Optimal | MipStatus::Infeasible) {
                            let own = r.objective.unwrap_or(f64::INFINITY);
                            *proven.lock().unwrap() = Some(own.min(shared.best()));
                            shared.stop.store(true, Ordering::Relaxed);
                        }
                        r
                    }))
                    .expect("failed to spawn a PERMRACE thread")
            })
            .collect();
        hs.into_iter().map(|h| h.join().unwrap()).collect()
    });
    // 並べ替えた側の解を元の列の並びに戻す
    let mut results = results;
    if let Some(x) = results[1].x.take() {
        let mut y = vec![0.0; p.n];
        for (q, &j) in cp.iter().enumerate() {
            y[j] = x[q];
        }
        results[1].x = Some(y);
    }
    if params.verbose {
        for (k, r) in results.iter().enumerate() {
            eprintln!("MIP: PERMRACE: solve {k} returned {:?} objective {:?} bound {:.10e} nodes {}", r.status, r.objective, r.best_bound, r.nodes);
        }
    }
    let proven = *proven.lock().unwrap();
    let tree_bound = results.iter().map(|r| r.best_bound).fold(f64::NEG_INFINITY, f64::max);
    let mut best: Option<&solver::MipResult> = None;
    for r in &results {
        if let Some(z) = r.objective {
            if best.is_none_or(|b| z < b.objective.unwrap()) {
                best = Some(r);
            }
        }
    }
    let nodes = results.iter().map(|r| r.nodes).sum();
    let lp_iterations = results.iter().map(|r| r.lp_iterations).sum();
    match (best, proven) {
        (Some(b), Some(_)) => {
            let z = b.objective.unwrap();
            let sb = shared.best();
            // 見積りのない目的値どうしで比べる (`ENOMOTO_MIP_RAWCHK`、[`solver::rawchk_on`])
            let (zc, sbc) = if solver::rawchk_on() { (b.x.as_ref().map_or(z, |x| p.objective(x)), shared.best_raw()) } else { (z, sb) };
            if solver::better_obj(sbc, zc, z) {
                eprintln!("MIP: WARNING: PERMRACE: the shared best value {sb:.10e} (c^T x {sbc:.10e}) is better than the best returned solution {z:.10e} (c^T x {zc:.10e}); not reporting optimality");
                return solver::MipResult { status: MipStatus::NotSolved, x: b.x.clone(), objective: Some(z), best_bound: tree_bound.min(z), nodes, lp_iterations };
            }
            solver::MipResult { status: MipStatus::Optimal, x: b.x.clone(), objective: Some(z), best_bound: portfolio_bound(&params, z), nodes, lp_iterations }
        }
        (None, Some(_)) => {
            let r = results.iter().find(|r| matches!(r.status, MipStatus::Infeasible | MipStatus::Optimal)).unwrap();
            solver::MipResult { status: r.status, x: None, objective: None, best_bound: r.best_bound, nodes, lp_iterations }
        }
        (Some(b), None) => {
            let z = b.objective.unwrap();
            let status = results.iter().map(|r| r.status).find(|s| *s != MipStatus::Optimal).unwrap_or(b.status);
            solver::MipResult { status, x: b.x.clone(), objective: Some(z), best_bound: tree_bound.min(z), nodes, lp_iterations }
        }
        (None, None) => solver::MipResult { status: results[0].status, x: None, objective: None, best_bound: tree_bound, nodes, lp_iterations },
    }
}

/// ポートフォリオ並列 (`ENOMOTO_MIP_PORTFOLIO`): 設定の違う 2 つの求解を別スレッドで同時に走らせる
/// (0: 既定、1: 以前の形 = DSE 重みを引き継がず最適面の頂点も使わない。得意な問題が分かれる)。
/// 見つけた解の目的値を共有して互いの打ち切りに使い、片方が探索を終えたら (最適・実行不能) もう片方を止める。
/// 片方が「共有の最良値より良い解はない」と示して終われば、もう片方の最良の解が最適。
fn solve_portfolio(p: &MipProblem, params: MipParams) -> solver::MipResult {
    use std::sync::atomic::Ordering;
    let shared = std::sync::Arc::new(solver::Portfolio::new());
    let use_presolve = env_str!("ENOMOTO_MIP_NO_PRESOLVE").is_none();
    // 探索を終えたスレッドが示した「これより良い解はない」値 (そのスレッドの打ち切りに使った値)
    let proven: std::sync::Mutex<Option<f64>> = std::sync::Mutex::new(None);
    // `ENOMOTO_MIP_PORTFOLIO_BISECT`: 3 本目のスレッドで目的値の二分探索を回す ([`bisection_worker`])
    // `ENOMOTO_MIP_BISECT_FRACS`: 二分探索のスレッドごとの最初の目標値の位置 (下界と最良値の間の割合、コンマ区切り。
    // 既定 "0.5,0.25" の 2 本。木の探索のスレッド (割合 1 にあたる) と合わせて 1, 1/2, 1/4 の 3 本で始める)。
    // 示した下界と見つけた解はスレッドの間で共有し、区間が変わったら二分探索のスレッドは新しい区間の同じ割合で解き直す
    let bisect = env_str!("ENOMOTO_MIP_PORTFOLIO_BISECT").is_some();
    let fracs: Vec<f64> = if bisect {
        env_str!("ENOMOTO_MIP_BISECT_FRACS").map(|s| s.split(',').filter_map(|v| v.trim().parse::<f64>().ok()).filter(|v| *v > 0.0 && *v < 1.0).collect()).unwrap_or_else(|| vec![0.5, 0.25])
    } else {
        Vec::new()
    };
    // `ENOMOTO_MIP_PORTFOLIO_TREES`: 木の探索のスレッドの数 (1 なら既定の設定だけ、2 なら以前の形も。
    // 既定は二分探索のスレッドがあれば 1、なければ 2)
    let ntrees = env_str!("ENOMOTO_MIP_PORTFOLIO_TREES").and_then(|v| v.parse::<u8>().ok()).unwrap_or(if bisect { 1 } else { 2 }).clamp(1, 2);
    let bis_result: std::sync::Mutex<Vec<(Option<solver::MipResult>, f64)>> = std::sync::Mutex::new(Vec::new());
    let results: Vec<solver::MipResult> = std::thread::scope(|sc| {
        for &f0 in &fracs {
            let shared = shared.clone();
            let bis_result = &bis_result;
            sc.spawn(crate::mip::domain::own(move || {
                let r = bisection_worker(p, params, use_presolve, shared, f0);
                bis_result.lock().unwrap().push(r);
            }));
        }
        let hs: Vec<_> = (0..ntrees)
            .map(|prof| {
                let shared = shared.clone();
                let proven = &proven;
                let params = MipParams { verbose: params.verbose && prof == 0, ..params };
                sc.spawn(crate::mip::domain::own(move || {
                    crate::simplex::slope_intercept_dual::set_mip_profile(prof);
                    solver::set_thread_portfolio(Some(shared.clone()));
                    let r = solve_problem(p, params, use_presolve);
                    solver::set_thread_portfolio(None);
                    let stopped = shared.stop.load(Ordering::Relaxed);
                    if !stopped && matches!(r.status, MipStatus::Optimal | MipStatus::Infeasible) {
                        // このスレッドは探索を終えた: 自分の解か共有の最良値より良い解はない
                        let own = r.objective.unwrap_or(f64::INFINITY);
                        *proven.lock().unwrap() = Some(own.min(shared.best()));
                        shared.stop.store(true, Ordering::Relaxed);
                    }
                    r
                }))
            })
            .collect();
        hs.into_iter().map(|h| h.join().unwrap()).collect()
    });
    let mut proven = *proven.lock().unwrap();
    // 問題全体の下界は、木の探索のスレッドの下界と、二分探索のスレッドが示した厳密な下界からだけ作る
    // (二分探索の求解が返す下界は打ち切り値で絞った問題のもので、全体の下界ではない)
    let tree_bound = results.iter().map(|r| r.best_bound).fold(f64::NEG_INFINITY, f64::max).max(shared.proven());
    let mut results = results;
    let mut plb = f64::NEG_INFINITY;
    for (r, v) in bis_result.into_inner().unwrap() {
        if let Some(r) = r {
            results.push(r);
        }
        plb = plb.max(v);
    }
    plb = plb.max(shared.proven());
    {
        // 二分探索のスレッドが示した「plb 未満の解はない」: 最良の解がそれに届いていれば最適
        let bz = results.iter().filter_map(|r| r.objective).fold(f64::INFINITY, f64::min);
        if bz.is_finite() && plb >= bz - (params.rel_gap * bz.abs().max(1.0)).max(params.abs_gap) {
            proven = Some(proven.map_or(plb, |v: f64| v.max(plb)));
        }
    }
    // 最良の解
    let mut best: Option<&solver::MipResult> = None;
    for r in &results {
        if let Some(z) = r.objective {
            if best.is_none_or(|b| z < b.objective.unwrap()) {
                best = Some(r);
            }
        }
    }
    let nodes = results.iter().map(|r| r.nodes).sum();
    let lp_iterations = results.iter().map(|r| r.lp_iterations).sum();
    let mut bound = tree_bound;
    match (best, proven) {
        (Some(b), Some(_)) => {
            // 探索を終えたスレッドは、共有の最良値 (= この解以下) より良い解がないことを示した
            let z = b.objective.unwrap();
            // 共有の最良値の解がどのスレッドの結果にもない (届かなかった) なら、この解を最適とは言えない
            let sb = shared.best();
            // 見積りのない目的値どうしで比べる (`ENOMOTO_MIP_RAWCHK`、[`solver::rawchk_on`])
            let (zc, sbc) = if solver::rawchk_on() { (b.x.as_ref().map_or(z, |x| p.objective(x)), shared.best_raw()) } else { (z, sb) };
            if solver::better_obj(sbc, zc, z) && env_str!("ENOMOTO_MIP_NO_FINAL_SHARED_CHECK").is_none() {
                eprintln!("MIP: WARNING: the shared best value {sb:.10e} (c^T x {sbc:.10e}) is better than the best returned solution {z:.10e} (c^T x {zc:.10e}); not reporting optimality");
                return solver::MipResult { status: MipStatus::NotSolved, x: b.x.clone(), objective: Some(z), best_bound: sb, nodes, lp_iterations };
            }
            solver::MipResult { status: MipStatus::Optimal, x: b.x.clone(), objective: Some(z), best_bound: portfolio_bound(&params, z), nodes, lp_iterations }
        }
        (None, Some(_)) => {
            // どちらも解がなく、片方が探索を終えた
            let r = results.iter().find(|r| matches!(r.status, MipStatus::Infeasible | MipStatus::Optimal)).unwrap();
            solver::MipResult { status: r.status, x: None, objective: None, best_bound: r.best_bound, nodes, lp_iterations }
        }
        (Some(b), None) => {
            let z = b.objective.unwrap();
            bound = bound.min(z);
            let status = results.iter().map(|r| r.status).find(|s| *s != MipStatus::Optimal).unwrap_or(b.status);
            solver::MipResult { status, x: b.x.clone(), objective: Some(z), best_bound: bound, nodes, lp_iterations }
        }
        (None, None) => {
            let r = &results[0];
            solver::MipResult { status: r.status, x: None, objective: None, best_bound: bound, nodes, lp_iterations }
        }
    }
}

/// ポートフォリオ並列の目的値の二分探索のスレッド: 共有の最良値 `ub` と木の探索のスレッドの下界 `lb` の間の目標値
/// `t = lb + f (ub - lb)` を打ち切り値にして問題全体を (時間を区切って) 解く。
/// - 解が見つかれば共有の最良値が良くなる (求解の中で知らせる。f は 0.5 に戻す)
/// - 探索を終えて解がなければ「t (と共有の最良値の小さい方) 未満の解はない」と示せたので、下界をそこへ上げる
///   (f は 0.5 に戻す)。最適で終われば、その値未満の解はない (見つけた解が最適)
/// - 時間で終わったら f を暫定解の側へ寄せる
/// 下界が最良値に届いたら全スレッドを止める。戻り値は (見つけた最良の解, 示した下界)。
fn bisection_worker(p: &MipProblem, params: MipParams, use_presolve: bool, shared: std::sync::Arc<solver::Portfolio>, frac0: f64) -> (Option<solver::MipResult>, f64) {
    use std::sync::atomic::Ordering;
    // `ENOMOTO_MIP_BISECT_NO_HEUR`: ヒューリスティクスを走らせず、下界の証明だけに集中する
    // `ENOMOTO_MIP_BISECT_ROOT_HEUR`: 根のヒューリスティクスだけ走らせる (見つけた解は共有の最良値になる)
    crate::simplex::slope_intercept_dual::set_mip_profile(if env_str!("ENOMOTO_MIP_BISECT_NO_HEUR").is_some() {
        2
    } else if env_str!("ENOMOTO_MIP_BISECT_ROOT_HEUR").is_some() {
        3
    } else {
        0
    });
    solver::set_thread_portfolio(Some(shared.clone()));
    let t0 = std::time::Instant::now();
    let tl = params.time_limit;
    let mut frac = frac0;
    let mut proven = f64::NEG_INFINITY;
    let mut best: Option<solver::MipResult> = None;
    let verbose = params.verbose && env_str!("ENOMOTO_MIP_BISECT_VERBOSE").is_some();
    // `ENOMOTO_MIP_BISECT_SNAPSHOT`: 2 回目からの求解は、木の探索のスレッドの探索木の写し ([`solver::TreeSnapshot`]) の
    // 未処理のノードから始める (根の LP・カット・ヒューリスティクスを解き直さない)。写しのノードの部分木を探索し終えるたびに、
    // 木の探索のスレッドはそのノードの子孫の下界を上げる
    let use_snap = env_str!("ENOMOTO_MIP_BISECT_SNAPSHOT").is_some();
    let mut solves = 0u64;
    let mut last_serial = 0u64;
    loop {
        let el = t0.elapsed().as_secs_f64();
        if shared.stop.load(Ordering::Relaxed) || el >= tl - 0.5 {
            break;
        }
        let ub = shared.best();
        proven = proven.max(shared.proven());
        let lb = shared.lb().max(proven);
        if !ub.is_finite() || !lb.is_finite() {
            std::thread::sleep(std::time::Duration::from_millis(50));
            continue;
        }
        let tol = (params.rel_gap * ub.abs().max(1.0)).max(params.abs_gap);
        if lb >= ub - tol {
            // 共有の下界は木の探索のスレッドの待ち行列からの目安で、厳密ではない (処理中のノードを含まない)。
            // 止める合図には使わず、自分で示した下界 (`proven`) だけで判断する
            if proven >= ub - tol {
                shared.stop.store(true, Ordering::Relaxed);
                break;
            }
            std::thread::sleep(std::time::Duration::from_millis(50));
            continue;
        }
        let t = lb + frac * (ub - lb);
        // 既定 (区間が変わったら解き直す): 時間は区切らず、最良値か厳密な下界が変わったら (どのスレッドが変えても)
        // 求解を打ち切って、新しい区間で同じ割合の目標値から解き直す。`ENOMOTO_MIP_BISECT_SLICED` なら以前の形
        // (時間で区切り、決着がつかなければ割合を最良値の側へ寄せる)
        let sliced = env_str!("ENOMOTO_MIP_BISECT_SLICED").is_some();
        let slice = if sliced { (tunable!("ENOMOTO_T_MIP_BISECT_SLICE", 0.1, f64) * tl).max(2.0).min(tl - el) } else { tl - el };
        let pr = MipParams { time_limit: slice, cutoff: t, verbose: false, ..params };
        // 木の探索のスレッドが根で作ったカットを、この求解の最初に LP に入れる (成り立つ範囲が目標値を含むときだけ)
        if let Some(c) = shared.cuts().filter(|c| t <= c.1 && env_str!("ENOMOTO_MIP_BISECT_SHARE_CUTS").is_some()) {
            RESTART_CUTS.with(|s| *s.borrow_mut() = Some(c.0.clone()));
        }
        if !sliced {
            // 打ち切るのは、厳密な下界が自分の目標値に届いたとき (自分の区間に解がないとほかのスレッドが示した) だけ。
            // 最良値が下がっても打ち切らずに同じ木を続ける (枝刈りの値は共有の最良値まで下がるので、続けても
            // 「min(t, 最良値) 未満の解はない」の証明として正しい。解き直すと、それまでの木を捨てることになる)。
            // `ENOMOTO_MIP_BISECT_ABORT_ON_UB` なら以前の形 (最良値が区間の 1/2 の点を下回ったら打ち切る)
            let trig = if env_str!("ENOMOTO_MIP_BISECT_ABORT_ON_UB").is_some() { lb + 0.5 * (ub - lb) } else { f64::NEG_INFINITY };
            solver::set_thread_watch(Some((trig.min(t), t)));
        }
        let snap = if use_snap && solves > 0 {
            // 新しい写しを求めて待つ (木の探索のスレッドは待ち行列の頭で作る)。来なければ前の写しを使う (古くても
            // 打ち切り値が成り立つ範囲に入っていれば正しい)
            shared.snap_req.store(true, Ordering::Release);
            let w0 = std::time::Instant::now();
            let wait = tunable!("ENOMOTO_T_MIP_BISECT_SNAP_WAIT", 1.0, f64);
            let mut got = None;
            while w0.elapsed().as_secs_f64() < wait && !shared.stop.load(Ordering::Relaxed) && t0.elapsed().as_secs_f64() < tl - 0.5 {
                if let Some(sn) = shared.snapshot().filter(|sn| sn.serial > last_serial) {
                    got = Some(sn);
                    break;
                }
                std::thread::sleep(std::time::Duration::from_millis(5));
            }
            got.or_else(|| shared.snapshot()).filter(|sn| t <= sn.valid_below)
        } else {
            None
        };
        solves += 1;
        let from_snap = snap.is_some();
        let snap_info = snap.as_ref().map(|sn| (sn.serial, sn.nodes.len()));
        let r = match snap {
            Some(sn) => {
                last_serial = last_serial.max(sn.serial);
                // 解は写しの問題の空間なので返さない (木の探索のスレッドが受け取る)
                let mut r = solver::solve_snapshot(sn, pr);
                r.x = None;
                r
            }
            None => solve_problem(p, pr, use_presolve),
        };
        solver::set_thread_watch(None);
        let used_cut = t.min(shared.best());
        if verbose {
            eprintln!("MIP: bisection thread: lb {lb:.10e} ub {ub:.10e} target {t:.10e} -> {:?} {:?} bound {:.10e} nodes {} snapshot {:?} ({:.1}s)", r.status, r.objective, r.best_bound, r.nodes, snap_info, t0.elapsed().as_secs_f64());
        }
        // 写しから解いた結果は解 (x) を持たないので、最良の解の候補にしない
        let r = if from_snap { solver::MipResult { objective: r.objective.filter(|&z| z < used_cut), ..r } } else { r };
        let keep = |best: &mut Option<solver::MipResult>, r: solver::MipResult| {
            if let (false, Some(z)) = (from_snap, r.objective) {
                if best.as_ref().is_none_or(|b| z < b.objective.unwrap()) {
                    *best = Some(r);
                }
            }
        };
        match (r.status, r.objective) {
            (MipStatus::Optimal, Some(z)) if z < used_cut => {
                // 打ち切り値未満で最良の解 = 全体の最適 (打ち切り値以上の解はヒューリスティクスが打ち切り値に関係なく
                // 見つけたもので、探索を終えても「t 未満の解はない」ことしか示さない: 下の腕で扱う)
                proven = proven.max(z);
                shared.publish_proven(proven);
                keep(&mut best, r);
                shared.stop.store(true, Ordering::Relaxed);
                break;
            }
            (MipStatus::Infeasible, _) | (MipStatus::Optimal, _) => {
                keep(&mut best, r);
                proven = proven.max(used_cut);
                shared.publish_proven(proven);
                frac = frac0;
            }
            (_, Some(_)) => {
                keep(&mut best, r);
                frac = frac0;
            }
            _ => {
                if sliced {
                    frac = (0.5 * (1.0 + frac)).min(0.9);
                }
            }
        }
    }
    solver::set_thread_portfolio(None);
    (best, proven)
}

/// `p` を (`use_presolve` なら MIP 前処理をかけてから) 分枝限定法で解き、解を `p` の空間に戻す。
/// 戻した解が `p` で実行可能でなければ (前処理の誤りの安全網)、前処理なしで解き直す。
/// サブ MIP (RENS/RINS) もこれで解く。
thread_local! {
    /// 試作 `ENOMOTO_MIP_HO4_CUT0` (analysis/highs_only_20261105/G4.md): 前処理の LP による固定の最初の LP の反復 (このスレッドで最後に解いたもの)
    pub(crate) static HO4_PROBE_ITERS: std::cell::Cell<u64> = const { std::cell::Cell::new(0) };
}

thread_local! {
    /// `ENOMOTO_MIP_PROBE_REPRESOLVE` (試作) の外側の求解で、プロービングの後の前処理のかけ直し ([`represolve_after_probe`]) を実際にしたか
    pub(crate) static PRR_APPLIED: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// [`represolve_after_probe`] の締め付けでのかけ直し (`PRR_TIGHT`) の、直前の周の入口の問題の (列の下限, 上限, 行の数, 非零の数)。
    /// その周の成果 ([`prr_tight_gain`]) を測るのに使う
    pub(crate) static PRR_TIGHT_PREV: std::cell::RefCell<Option<(Vec<f64>, Vec<f64>, usize, usize)>> = const { std::cell::RefCell::new(None) };
    /// 締め付けでのかけ直しを繰り返しで回している周の深さ (回し手、[`represolve_after_probe`])。回し手の中のかけ直しは再帰せず、
    /// [`PRR_CONTINUE`] を立てて問題を返す (回し手が次の周を回す)
    pub(crate) static PRR_LOOP_OWNER: std::cell::Cell<Option<u32>> = const { std::cell::Cell::new(None) };
    /// 回し手の中のかけ直しが「もう 1 周」を頼んだか
    pub(crate) static PRR_CONTINUE: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// 立っていれば [`represolve_after_probe`] はかけ直さない (かけ直した問題の根の LP が破綻した後の解き直し、[`solve_problem`])
    pub(crate) static PRR_OFF: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// 外側の求解 (サブ MIP・再スタートでない) の最初の根の LP が二段解法でも内点法でも解けずに諦めたか ([`solver::Solver`] が立てる)
    /// 根の LP の失敗で前処理なしの解き直しをするか: 1 = 失敗したら解探し ([`solver`] の `rootfail_rescue`) に入らずに戻る、2 = 戻った
    pub(crate) static ROOTFAIL_RETRY: std::cell::Cell<u8> = const { std::cell::Cell::new(0) };
    pub(crate) static ROOT_LP_FAILED: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// 再スタートの後の求解 (サブ MIP でない) の根の LP が二段解法でも内点法でも解けずに諦めたか ([`solver::Solver`] が立て、再スタートした
    /// 側が [`restart_lpfail_nocuts`] の解き直しの判定に使う)
    pub(crate) static RESTART_ROOT_LP_FAILED: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// 根のカットの後の LP が、カットを外しても解けずに諦めたか ([`solver::Solver`] が立てる)
    pub(crate) static ROOT_CUTS_FAILED: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// 立っている間、根のカットを回さない ([`ROOT_CUTS_FAILED`] の後の解き直し)
    pub(crate) static ROOT_CUTS_OFF: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// 最後のプロービング ([`probe`]) が固定した列の数 ([`represolve_after_probe`] の条件に使う)
    pub(crate) static PROBE_FIXED: std::cell::Cell<usize> = const { std::cell::Cell::new(0) };
    /// 試作 `ENOMOTO_MIP_PRR_PRECHECK` ([`represolve_after_probe`]): かけ直しの前処理の深さ・入る前の行の数・捨てる割合。その深さの
    /// [`presolve_mip_depth`] はプロービングの前に行の減り方を見て、捨てられると決まっていればプロービングせずに返す
    pub(crate) static PRR_PRECHECK: std::cell::Cell<Option<(u32, usize, f64)>> = const { std::cell::Cell::new(None) };
    /// 今の前処理がサブ MIP のものか ([`solve_problem_inner`] が `params.submip` で立てる)。既定の `ENOMOTO_MIP_SUBMIP_HIGHS` の `p` では
    /// サブ MIP の前処理にも `submip = false` が渡るので、[`prr_active`] はこちらを見る
    pub(crate) static PRESOLVE_IN_SUBMIP: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// 今の前処理の求解の乱数の種 (`MipParams::seed`、[`solve_problem_inner`] が立てる)。前処理の中のサブ MIP (VB01) に渡す。
    /// 立っていなければ [`solver::default_seed`]
    pub(crate) static PRESOLVE_SEED: std::cell::Cell<Option<u64>> = const { std::cell::Cell::new(None) };
}

/// `ENOMOTO_MIP_PROBE_REPRESOLVE` (試作) がこの前処理で効くか: 環境変数があり、安全網の解き直し ([`PRR_OFF`]) でも FJ だけに渡す問題の
/// 前処理 ([`fj_p3_problem`]) でもなく、サブ MIP の前処理なら `ENOMOTO_MIP_PROBE_REPRESOLVE_SUBMIP` もあるとき。効かないときの前処理は既定とまったく同じ
fn prr_active(submip: bool) -> bool {
    env_def!("ENOMOTO_MIP_PROBE_REPRESOLVE", "1").is_some()
        && !PRR_OFF.with(|f| f.get())
        && !crate::fj_p3_force()
        && (!(submip || PRESOLVE_IN_SUBMIP.with(|f| f.get())) || env_str!("ENOMOTO_MIP_PROBE_REPRESOLVE_SUBMIP").is_some())
}

thread_local! {
    /// 次の [`solve_problem`] に渡す最初の暫定解 (`p` の空間)。開始時に取り出し、前処理後の空間に移して
    /// [`solver::START_SOL`] に置く (再スタートで暫定解を引き継ぐ)。
    pub(crate) static RESTART_SOL: std::cell::RefCell<Option<Vec<f64>>> = const { std::cell::RefCell::new(None) };
    /// 次に解くサブ MIP に渡す暫定解 (サブ MIP の列の空間、前処理の前。試作 `ENOMOTO_MIP_ALNS_HINT`、[`alns_cp::hint_on`])。
    /// サブ MIP の [`solve_problem_inner`] の始めに取り出し、前処理の後の空間に写して [`solver::FJ_HINT`] に置く
    pub(crate) static SUBMIP_HINT: std::cell::RefCell<Option<Vec<f64>>> = const { std::cell::RefCell::new(None) };
    /// 試作 `ENOMOTO_MIP_LCG1` の `k`: 再スタートで持ち越すリテラルの衝突 (列, 上限か, 値)。[`RESTART_CUTS`] と同じく、再スタートが
    /// [`solve_problem`] に渡す問題の空間で置き、列を詰める段 ([`restart_drop_fixed`])・前処理の後の空間へ写して ([`map_restart_lits`])、求解の開始時に衝突のプールに入れる
    pub(crate) static RESTART_LITS: std::cell::RefCell<Option<Vec<Vec<(usize, bool, f64)>>>> = const { std::cell::RefCell::new(None) };
    /// 試作 `ENOMOTO_MIP_VBCLQ` の `e`: この求解の前処理で、最初の LP (LP による固定) の前の VB01 と pseudoobj を回したか。
    /// 回していなければ (再スタートの後・LP による固定のない道)、Solver が根の LP (その求解の最初の LP) の前に回す
    pub(crate) static VBCLQ_E_RAN: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// `ENOMOTO_MIP_VBCLQ_E_ONCE` ([`vbclq_e_once`]): この求解の前処理で VBCLQ e を回して、VB01 の解も与えた打ち切り値もなかったか
    pub(crate) static VBCLQ_E_NONE: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// 再スタート前のカット (`係数 x <= 右辺`)。再スタートが [`solve_problem`] に渡す問題の空間で置き、前処理後の空間に
    /// 移して置き直し、求解の開始時にカットプールに入れる (static TLS の領域が足りないので 1 つで済ませる)。
    pub(crate) static RESTART_CUTS: std::cell::RefCell<Option<Vec<(Vec<(usize, f64)>, f64)>>> = const { std::cell::RefCell::new(None) };
    /// [`super::restart_cuts_fix`] の (1): 再スタート前の求解が [`RESTART_CUTS`] を「根の LP の前にカットの行として戻す」(readd) と
    /// 決めたか。新しい求解は HiGHS 流のカット管理をまだ判定していないので、この印で戻す
    pub(crate) static RESTART_CUTS_READD: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// 試作 `ENOMOTO_MIP_MCFCARRY` ([`mcf::McfCarry`]): 再スタートで持ち越す根の MCF の網
    pub(crate) static RESTART_MCF: std::cell::RefCell<Option<Box<mcf::McfCarry>>> = const { std::cell::RefCell::new(None) };
    /// `ENOMOTO_MIP_RESTART_HCM_KEEP` (試作): 再スタート前の求解が HiGHS 流のカット管理を自動で選んだ (`hcm_auto`) か。新しい求解は
    /// 根の LP がカット込みの値から始まるので、強いカットの判定 (カットが根の LP を 3 割以上上げる) がまず立たない
    pub(crate) static RESTART_HCM: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// 再スタート前の pseudocost (木の中の再スタートで引き継ぐとき。全体で使う試作 `ENOMOTO_MIP_RESTART_PC` は 2026-11-18 に削除)。再スタートが [`solve_problem`] に渡す問題の空間で置き、前処理後の空間に
    /// 写して置き直し ([`pseudocost::Pseudocost::remap_for_restart`])、再スタート後の求解の開始時に取り出す (static TLS の領域のため Box)
    pub(crate) static RESTART_PC: std::cell::RefCell<Option<Box<pseudocost::Pseudocost>>> = const { std::cell::RefCell::new(None) };
}

/// 試作 `ENOMOTO_MIP_LCG1` の `k`: リテラル `x <= v` (`upper`) / `x >= v` を列の境界 [lo, up] で見る。いつも成り立つなら `Ok(true)`、
/// 決して成り立たないなら `Err(())`、どちらでもなければ `Ok(false)`。比べ方は衝突のプールの `holds` と同じ (整数列だけ 1e-9 (1 + |v|) の許容)
pub(crate) fn lit_vs_bounds(lo: f64, up: f64, int: bool, upper: bool, v: f64) -> Result<bool, ()> {
    let tol = if int { 1e-9 * (1.0 + v.abs()) } else { 0.0 };
    if upper {
        if up <= v + tol {
            Ok(true)
        } else if lo > v + tol {
            Err(())
        } else {
            Ok(false)
        }
    } else if lo >= v - tol {
        Ok(true)
    } else if up < v - tol {
        Err(())
    } else {
        Ok(false)
    }
}

/// 試作 `ENOMOTO_MIP_LCG1` の `k`: [`RESTART_LITS`] の衝突を写す。`f(列, 上限か, 値)` は `Ok(Some(文字))` で写した文字、`Ok(None)` でいつも成り立つ
/// 文字 (外す)、`Err(())` でその衝突を捨てる (成り立たない文字がある・写せない列がある)。文字がなくなった衝突も捨てる
pub(crate) fn map_restart_lits(f: impl Fn(usize, bool, f64) -> Result<Option<(usize, bool, f64)>, ()>) -> (usize, usize) {
    carrydiag::map(&f);
    RESTART_LITS.with(|s| {
        let mut b = s.borrow_mut();
        let Some(cs) = b.as_mut() else { return (0, 0) };
        let n0 = cs.len();
        *cs = std::mem::take(cs)
            .into_iter()
            .filter_map(|c| {
                let mut out = Vec::with_capacity(c.len());
                for (j, u, v) in c {
                    match f(j, u, v) {
                        Ok(Some(l)) => out.push(l),
                        Ok(None) => {}
                        Err(()) => return None,
                    }
                }
                (!out.is_empty()).then_some(out)
            })
            .collect();
        (n0, cs.len())
    })
}

/// 目的値 `z` が打ち切り値 `cutoff` (最小化形) 以上か (相対 1e-9 の余裕)。`cutoff` が無限なら偽。
fn at_or_above(z: f64, cutoff: f64) -> bool {
    cutoff.is_finite() && z >= cutoff - 1e-9 * cutoff.abs().max(1.0)
}

/// 並列に解いて誰かが閉じたときの下界: どのスレッドも最良の解 `z` からギャップの許容の分より先は刈っていない。ギャップの指定がなければ `z`
fn portfolio_bound(params: &MipParams, z: f64) -> f64 {
    if params.gap_given() { z - params.abs_gap.max(params.rel_gap * z.abs().max(1.0)) } else { z }
}

/// 残りの秒 `left` から決まる求解の期限 ([`false_win`] の研磨の LP に渡す)。上限なしなら `None`
fn chk_dl(left: f64) -> Option<std::time::Instant> {
    left.is_finite().then(|| std::time::Instant::now() + std::time::Duration::from_secs_f64(left.clamp(0.0, 1e9)))
}

/// 木の解 `x` (元の問題 `p` の点、値 `z`) が、別に知っている解の値 `u` に、行を破った分だけの偽の値で勝っているか。勝っていれば研磨した値を返す。
/// 木が受け取りの場 ([`origchk`]) で値を直しても、点は木の問題の点のままなので、返る値は点から計算し直した直す前の値に戻っている。そのまま
/// 比べると正しい解を捨てる (fuzz_smallcoef 種 1111 の 4 スレッド: 元の行を絶対 4.6e-4 破る −16.999 (研磨すると 99981) が、前処理と並走する
/// 解探しの見つけた正しい −12.999 に勝っていた。再スタートの戻りの `ENOMOTO_T_MIP_ORIGCHK_RST` と同じ形)。
/// 研磨するのは `u` に勝ち、破れが丸めを越える点だけ。研磨の LP が解けなければ今までどおり木の解を採る。`ENOMOTO_T_MIP_TPRE_RECHK=0` で前の形
///
/// 研磨の LP は求解の期限 `dl` までにする (期限なしで一から解いて、snp-02-004-104 の 4 スレッドで上限を 60 秒越えていた。
/// analysis/snpover_20261226)。間に合わなければ、元の行を絶対の許容の内で守る点 ([`origchk::abs_ok`]) だけを採り、それも破る点は勝ちと
/// 認めない (呼び出し側が、確かめてある解に戻す)。`ENOMOTO_T_MIP_CHK_DL=0` で期限なし (前の形)
fn false_win(p: &MipProblem, x: &[f64], z: f64, u: f64, tol: f64, dl: Option<std::time::Instant>) -> Option<f64> {
    if z >= u - tol || tunable!("ENOMOTO_T_MIP_TPRE_RECHK", 1usize, usize) == 0 || origchk::rel_viol(p, x) <= 4.0 * f64::EPSILON * (p.n.max(1) as f64).sqrt() {
        return None;
    }
    match origchk::polish_until(p, &mut x.to_vec(), z, dl) {
        origchk::Timed::Done(r) => r.filter(|&zn| zn > z + tol && zn >= u - tol),
        origchk::Timed::Late => (!origchk::abs_ok(p, x)).then_some(z),
    }
}

/// テスト用: 前処理の中の解を取り出す前に待つ時間 (並走する解探しが先に解を見つける順番を作る)
#[cfg(test)]
thread_local! {
    pub(crate) static ORIG_BEST_DELAY: std::cell::Cell<std::time::Duration> = const { std::cell::Cell::new(std::time::Duration::ZERO) };
}

/// 「最適」の証明が崩れたとみる値の差: ギャップの許容と、相対 1e-6 の大きい方
/// (`gaps` はギャップの許容 (絶対, 相対))
fn proof_tol(gaps: (f64, f64), z: f64) -> f64 {
    gaps.0.max(gaps.1.max(1e-6) * z.abs().max(1.0))
}

/// 返す直前の守り: 途中で見つけて元の問題で確かめた一番良い解 ([`origchk::take_best`]) より悪い値を返さない。返す値がそれより悪ければ
/// (解の引き継ぎや比べ方の誤り。fuzz_smallcoef 種 1111)、控えた解を返す。差がギャップの許容を越えるのに「最適」としていたら、その証明は
/// 当てにならないので「結論なし」にする。実行不能としていたときも同じ。発火は `ENOMOTO_DEBUG_BESTGUARD` でも出す。
///
/// ただし、控えた解が良いのは確かめの許容 1e-6 のすき間を使ったからかもしれない (係数の小さい行では、1e-6 が値を大きく動かす)。最適の証明を取り消す前に、
/// 控えた解の整数列を固定した LP を元の問題で解き ([`repair_postsolved`])、その最適値が返す値より良くなければ、証明と食い違わないのでそのまま返す。
/// LP でも良いまま、LP が解けない、または LP の値が返す値より 1e-6 を越えて悪い (返す値の方もすき間を使っている。fuzz_smallcoef 種 643: 3.99986、
/// 厳密には 4) ときは「結論なし」にする (lp_fuzz_wide の種 9045137: 正しい最適 162.507497 を 162.506359 の点が
/// 取り消していた。analysis/widecoef_20261224 の 49 節)。`ENOMOTO_T_MIP_BESTGUARD=0` で守りを使わない、1 で LP の裁定なし (2026-12-27 から既定 2)
fn best_guard(p: &MipProblem, mut r: solver::MipResult, params: &MipParams, excluded: bool) -> solver::MipResult {
    let Some((zb, xb)) = origchk::take_best(params.chain_id) else { return r };
    let mode = tunable!("ENOMOTO_T_MIP_BESTGUARD", 2usize, usize);
    if mode == 0 || r.status == MipStatus::Unbounded || at_or_above(zb, params.cutoff) || xb.len() != p.n || !p.is_feasible(&xb, domain::FEASTOL) {
        return r;
    }
    let z = r.objective.unwrap_or(f64::INFINITY);
    if zb >= z - 1e-6 * zb.abs().max(1.0) {
        return r;
    }
    if params.verbose || env_str!("ENOMOTO_DEBUG_BESTGUARD").is_some() {
        eprintln!("MIP: BESTGUARD: returning {z:.10e} ({:?}), but {zb:.10e} was found and checked in the original problem", r.status);
    }
    // 控えた解は元の問題で確かめてある (整数・境界は厳密に、行の破れは丸めの幅の内。[`origchk::keep_best`]) ので、すぐ下の LP の裁定で返す場合を除き、そちらを返す。
    // ここで決めるのは状態だけ。「最適」の証明は、返す値 `z` を分母にしたギャップで成り立っている。控えた解の値を分母にすると、相対ギャップの指定が大きいとき正しい証明を取り消す
    // (mip_fuzz_rootbd の種 40193: 0.5 で値 18・下界 9 の証明を、控えた 11 との差 7 > 0.5 * 11 で取り消していた)
    let gap = proof_tol((params.abs_gap, params.rel_gap), z);
    // `excluded` (選び方を除く解き直し `ENOMOTO_T_MIP_EXCLUDE` で付けた証明) では、控えた解の行の破れが丸めの内 ([`within_roundoff`]) なら裁定で退けない:
    // 固定した LP の値の方が、係数の小さい行の許容の分だけ悪いことがある (fuzz_smallcoef 種 9340062: 1.50000328、厳密な最適は控えの 1.50000009)。
    // ふつうの証明には使わない: 活動量 1e9 の行の丸めの内で良く見えるだけの点が、正しい答えを取り消す (種 9310967: 厳密な最適 -55 に対して -55.001)
    if mode >= 2 && r.status == MipStatus::Optimal && z - zb > gap && !(excluded && within_roundoff(p, &xb)) {
        // 時間は `repair_postsolved` の下限 (2 秒) だけ
        let zn = repair_postsolved(p, &xb, MipParams { time_limit: 0.0, ..params.clone() }).map(|xn| p.objective(&xn));
        if params.verbose || env_str!("ENOMOTO_DEBUG_BESTGUARD").is_some() {
            eprintln!("MIP: BESTGUARD: the same integers give {zn:?} in the original LP");
        }
        if zn.is_some_and(|zn| zn >= z - gap.max(1e-9 * z.abs()) && zn <= z + proof_tol((params.abs_gap, params.rel_gap), z)) {
            return r;
        }
    }
    if matches!(r.status, MipStatus::Infeasible | MipStatus::InfeasibleOrUnbounded) || (r.status == MipStatus::Optimal && z - zb > gap) {
        r.status = MipStatus::NotSolved;
        r.best_bound = f64::NEG_INFINITY;
    }
    r.best_bound = r.best_bound.min(zb);
    r.objective = Some(zb);
    r.x = Some(xb);
    r
}

/// 一番外側の結果に利用者の打ち切り値 (`ENOMOTO_MIP_CUTOFF`、最小化形) を当てる: 打ち切り値は「これ以上の解は要らない」なので、返す解の値が
/// 打ち切り値以上ならその解は返さない。木は刈り込みの上限を `min(打ち切り値, 暫定解)` にするので、打ち切り値より悪い暫定解 (根の
/// ヒューリスティクスや前処理の解は打ち切り値と比べずに受け入れる) を持ったまま木を刈り尽くして「最適」で終わっても、示したのは
/// 「打ち切り値より良い解はない」だけで、その解が最適だとは言えない (misc07 に打ち切り値 1000 を与えると 3670 を「最適」と返していた。
/// 最適値は 2810。analysis/ti6_20261124)。そこで「最適」は「実行不能 (打ち切り値より良い解はない)」にし、時間・ノードの上限なら状態は
/// そのままで解なしにする。打ち切り値が無限 (既定) なら何もしない。
fn patch_user_cutoff(mut r: solver::MipResult, cutoff: f64, verbose: bool) -> solver::MipResult {
    let Some(z) = r.objective else { return r };
    if !at_or_above(z, cutoff) {
        return r;
    }
    if verbose {
        eprintln!("MIP: the solution {z:.10e} is not better than the cutoff {cutoff:.10e}; not returned");
    }
    r.x = None;
    r.objective = None;
    if r.status == MipStatus::Optimal {
        r.status = MipStatus::Infeasible;
        r.best_bound = f64::INFINITY;
    }
    r
}

pub(crate) fn solve_problem(p: &MipProblem, params: MipParams, use_presolve: bool) -> solver::MipResult {
    crate::solvestack::touch();
    // `ENOMOTO_MIP_SUBCOMPACT` (既定、[`subcompact`]): サブ MIP は固定された列を落とした問題にして解く (詰めた問題でもう一度ここに入る)
    if params.submip && params.restarts == 0 && subcompact::on() {
        if let Some(r) = subcompact::solve(p, &params, use_presolve) {
            return r;
        }
    }
    // 試作 `HYBRID` の `e` ([`sideflow`]): サブ MIP (前処理の中の VB01 など) の中では、1 スレッドの副の流れの呼び口を止める
    // (サブ MIP の時間の上限を副の流れが食い、VB01 が解に届かなくなる。README 20 節)
    let _ys = params.submip.then(crate::cancel::suspend_yield);
    // 試作 `ENOMOTO_MIP_SUBOUTER` の外側の形のサブ MIP (`sub_outer`) も一番外の求解ではない (共有の状態を戻さない。hsfast.md の 12 節)
    let outer = !params.submip && !params.sub_outer && params.restarts == 0;
    // プロービングの使い回しの控え ([`prelcg::prb_last_swap`]) は行の違いを見ない。別の問題 (サブ MIP) に渡さず、終わりに外側の分を戻す
    // (同じ形で行だけ違う列生成の価格付けの問題に前の問題の衝突の組を当て、下界が最適値を越えた。neos-911970 の並べ替え、4T)
    let _prb = (!outer && params.restarts == 0 && tunable!("ENOMOTO_T_MIP_PRBLAST_SCOPE", 1usize, usize) != 0).then(prelcg::PrbLastScope::enter);
    // 最後の確かめ ([`final_check`]) に渡すギャップの許容 (`params` は途中で手放す)
    let gaps = (params.abs_gap, params.rel_gap);
    // `ENOMOTO_MIP_SUBB_SYM` (試作、既定では使わない): サブ MIP の求解の間は外側の対称性の表を退避し、サブ MIP が自分で検出した表を使う
    // (終わりに外側の表を戻す。[`subb::SymScope`])
    let _subb_sym = (params.submip && params.restarts == 0 && subb::sym_on()).then(subb::SymScope::enter);
    // 診断用のデバッグ解 (`ENOMOTO_MIP_DEBUG_SOL`) は外側の縮約後の空間の解なので、同じスレッドで走るサブ MIP の間は退避する
    // (退避しないと、サブ MIP の行・列に外側の解を当てて「デバッグ解を切った」と誤って出す。終わりに戻す)
    let _dbg_sol = params.submip.then(DebugSolScope::enter);
    // 診断 `ENOMOTO_MIP_GFIX_LOG`: 大域の固定の記録にサブ MIP の中かどうかを付ける
    let _gfix_sub = params.submip.then(domain::GfixSubScope::enter);
    // `ENOMOTO_MIP_SUBMIP_FEASTOL` ([`crate::presolve::submip_feastol_on`]): サブ MIP の前処理の実行不能の判定を MIP の実行可能性の許容誤差より厳しくしない
    let _sub_feastol = (params.submip && crate::presolve::submip_feastol_on()).then(crate::presolve::SubmipFeasTolScope::enter);
    // 試作 `ENOMOTO_MIP_LBBOARD` ([`lbboard`]): 一番外の求解の間だけ厳密な下界の口を置く (ポートフォリオのスレッドなら共有の口、なければ新しく作る)
    let _board = outer.then(|| {
        lbboard::BoardScope::enter(lbboard::lbboard_on().then(|| solver::thread_portfolio_board().unwrap_or_else(|| std::sync::Arc::new(lbboard::LbBoard::new()))))
    });
    // 試作 `ENOMOTO_MIP_LINLEARN` の診断 (`ENOMOTO_MIP_LINLEARN_CHECK`): 前処理なしでは縮約後の空間が `p` と同じなので、デバッグ解をそのまま渡す
    if outer && !use_presolve {
        linlearn::set_check_sol_file(p);
    }
    // 前処理の代入で桁落ちした行の誤差の表 ([`crate::presolve::rowerr`])
    let _rowerr = crate::presolve::rowerr::Scope::enter();
    if outer {
        subb::reset();
        heur_subfix::reset();
        // 試作 `ENOMOTO_MIP_OBJSHAVE`: 下界の専任が示した下界の持ち越しを戻す
        solver::OBJSHAVE_CARRY.with(|c| c.set(f64::NEG_INFINITY));
        condrev::decide(p, params.verbose);
    }
    if outer {
        for c in &SST_X_STATS {
            c.store(0, std::sync::atomic::Ordering::Relaxed);
        }
        for c in &heuristics::FP_STATS {
            c.store(0, std::sync::atomic::Ordering::Relaxed);
        }
        for c in &heuristics::FP3_STATS {
            c.store(0, std::sync::atomic::Ordering::Relaxed);
        }
        ORBITOPES.with(|t| *t.borrow_mut() = None);
        SYM_ORIG.with(|t| *t.borrow_mut() = None);
        SYM_LEX_GENS.with(|t| *t.borrow_mut() = None);
        SYM_SST_CHAIN.with(|t| *t.borrow_mut() = None);
        SYM_OF_GENS.with(|t| *t.borrow_mut() = None);
        SYM_ALL_GENS.with(|t| *t.borrow_mut() = None);
        symdyn::reset();
        SYM_CUT_GENS.with(|t| *t.borrow_mut() = None);
        prelcg::reset_probe_last();
        PREMARG_DOM.with(|c| *c.borrow_mut() = None);
        PM_HANDOFF_OK.with(|f| f.set(false));
        FEAS_EARLY_DRY.with(|f| f.set(false));
        cutmix::reset();
    }
    let prr = outer && env_def!("ENOMOTO_MIP_PROBE_REPRESOLVE", "1").is_some();
    if prr {
        PRR_APPLIED.with(|f| f.set(false));
        PRR_OFF.with(|f| f.set(false));
        ROOT_LP_FAILED.with(|f| f.set(false));
        ROOT_CUTS_FAILED.with(|f| f.set(false));
        ROOTFAIL_RETRY.with(|f| f.set(if use_presolve && rootfail_nopre() { 1 } else { 0 }));
    }
    // `ENOMOTO_MIP_HNFPRE_LAT` の文字 `k` (既定で入る。`0`・`off` で切る): markshare 型を目的値の水準ごとの格子点の列挙で解く ([`latk`])。
    // 最適 (または実行不能) を証明できなければ、使った時間を引いて普通の解き方に戻る
    let mut params = params;
    if outer && latk::on() && !HNF_LAT_ACTIVE.with(|f| f.get()) {
        let t_k = std::time::Instant::now();
        if let Some(r) = latk::solve(p, params.time_limit, params.verbose) {
            return r;
        }
        params.time_limit = (params.time_limit - t_k.elapsed().as_secs_f64()).max(0.0);
    }
    // 試作 `ENOMOTO_MIP_HNFPRE_LAT` (既定では使わない): 整数列を格子の簡約した基底で置き換えた問題を解いて戻す ([`hnflat`])
    if outer && hnflat::on() && !HNF_LAT_ACTIVE.with(|f| f.get()) {
        if let Some(lr) = hnflat::reform(p, params.verbose) {
            HNF_LAT_ACTIVE.with(|f| f.set(true));
            let t1 = std::time::Instant::now();
            let mut r = solve_problem(&lr.q, MipParams { time_limit: (params.time_limit - lr.lll_secs).max(0.0), ..params }, use_presolve);
            HNF_LAT_ACTIVE.with(|f| f.set(false));
            if let Some(y) = r.x.take() {
                let x = lr.map_back(p.n, &y);
                if p.is_feasible(&x, 1e-6) {
                    r.objective = Some(p.objective(&x));
                    r.x = Some(x);
                } else {
                    // 安全網: 戻した解が元の問題で実行可能でなければ、書き直さずに残りの時間で解き直す
                    eprintln!("HNFPRE_LAT: the mapped solution is not feasible in the original problem; solving the original");
                    let left = (params.time_limit - lr.lll_secs - t1.elapsed().as_secs_f64()).max(0.0);
                    HNF_LAT_ACTIVE.with(|f| f.set(true));
                    let r2 = solve_problem(p, MipParams { time_limit: left, ..params }, use_presolve);
                    HNF_LAT_ACTIVE.with(|f| f.set(false));
                    return r2;
                }
            }
            return r;
        }
    }
    // 試作 `ENOMOTO_MIP_FOLD_COUNT` (診断): サブ MIP・再スタートの後の問題で畳める構造を数える (サブ MIP は秒と手間も)
    let _fc_span = if params.submip { fold::CountSpan::enter() } else { None };
    if params.submip || params.restarts > 0 {
        fold::count_hook(p, &p.col_lo, &p.col_up, &if params.submip { "submip".to_string() } else { format!("restart {}", params.restarts) });
    }
    if outer && solver::treeconf_diag() {
        solver::treeconf_reset();
    }
    if outer && solver::nodepre_mode().is_some() {
        solver::nodepre_reset();
    }
    if outer && (solver::heurstat_on() || solver::heurcl_any()) {
        solver::heurstat_reset();
    }
    if outer && prbord::on() {
        prbord::reset();
    }
    // (成分の求解に渡る問題の境界は、もう伝播が緩めた後のもの。元のデータの端数は一番外でずらしてある)
    let real_frac = if outer && !compsplit::in_child() { problem::split_real_fractions(p) } else { None };
    // 最後の確かめ ([`final_check`]) は、ずらす前の問題で行う。ずらした問題で確かめると、右辺 5e8 の行で 7e-6 (許容の幅の 5 倍) 破る点を通していた
    // (fuzz_smallcoef の種 9108829 など。`ENOMOTO_T_FINALCHECK_ORIG=0` で以前の形。analysis/widecoef_20261224 の 56 節)
    let p_check = if tunable!("ENOMOTO_T_FINALCHECK_ORIG", 1usize, usize) != 0 { p } else { real_frac.as_ref().unwrap_or(p) };
    let p = real_frac.as_ref().unwrap_or(p);
    let t0 = std::time::Instant::now();
    let lap = params.lap();
    let tk_all = outer.then(|| tkscan::span("rest"));
    let objub_o = objub::has('o') && objub::has('c') && objub::pre_on() && use_presolve && outer && !compsplit::in_child();
    if objub_o {
        objub::set_orig(Some(p));
    }
    if objub::has('3') && outer && !compsplit::in_child() {
        objub::begin();
    }
    // 試作 `ENOMOTO_MIP_UTRY` ([`utry`]): 一番外の求解に、元の問題と勘定を置く
    let utry_on = utry::on() && use_presolve && outer && !compsplit::in_child() && p.cost.iter().any(|&c| c != 0.0);
    if utry_on && params.threads <= 1 {
        utry::begin(p);
    } else if utry_on {
        utry::begin_mt(p, chk_dl(params.time_limit), params.verbose);
    }
    // 試作 `ENOMOTO_MIP_OBJUB` の `f`: 前処理の前に元の問題で短く解を探し、その値を目的の列の境界に入れてから前処理する (かけ直しが要らない)
    let first = if objub::has('f') && objub::pre_on() && use_presolve && outer && outer_first(&params) && !compsplit::in_child() { objub::first_solution(p, &params, t0) } else { None };
    let mut r = match first {
        Some((q, u, x)) => {
            RESTART_SOL.with(|s| *s.borrow_mut() = Some(x.clone()));
            let left = (params.time_limit - t0.elapsed().as_secs_f64()).max(0.0);
            let dl = chk_dl(left);
            let r = solve_problem_inner(&q, MipParams { time_limit: left, cutoff: params.cutoff.min(u), ..params }, use_presolve);
            objub_patch(p, r, u, x, &params, dl)
        }
        None => solve_problem_inner(p, params, use_presolve),
    };
    // 試作 `ENOMOTO_MIP_OBJUB` の `o`: 良くなった解の値を元の問題に入れて、前処理からやり直す。それまでの下界は残す
    while objub_o && objub::take_again() {
        // やり直すと決めた後に解き終わっていれば、そのまま返す
        if matches!(r.status, MipStatus::Optimal | MipStatus::Infeasible | MipStatus::Unbounded | MipStatus::InfeasibleOrUnbounded) {
            break;
        }
        let (lb, nodes, left) = (r.best_bound, r.nodes, (params.time_limit - t0.elapsed().as_secs_f64()).max(0.0));
        let (Some(u), Some(x)) = (r.objective, r.x.clone()) else {
            // 解を元の空間に戻せなかった: 途中で打ち切ったままにせず、`o` なしで残りの時間を解く
            objub::set_orig(None);
            r = solve_problem_inner(p, MipParams { time_limit: left, node_limit: params.node_limit.saturating_sub(nodes), ..params }, use_presolve);
            r.nodes += nodes;
            r.best_bound = r.best_bound.max(lb);
            break;
        };
        let mut q = p.clone();
        objub::put_kept(&mut q, u);
        if objub::has('p') {
            objub::tighten(&mut q, u, params.verbose);
        }
        objub::note(u);
        if params.verbose {
            eprintln!("MIP: OBJUB o: solving again from the original problem with the solution {u:.10e}, bound {lb:.10e} ({:.2}s)", t0.elapsed().as_secs_f64());
        }
        RESTART_SOL.with(|s| *s.borrow_mut() = Some(x.clone()));
        objub::AGAIN.with(|f| f.set(true));
        let sub = MipParams { time_limit: left, node_limit: params.node_limit.saturating_sub(nodes), cutoff: params.cutoff.min(u), ..params };
        let dl = chk_dl(left);
        let r2 = solve_problem_inner(&q, sub, use_presolve);
        objub::AGAIN.with(|f| f.set(false));
        r = objub_patch(p, r2, u, x, &params, dl);
        r.nodes += nodes;
        r.best_bound = r.best_bound.max(lb.min(r.objective.unwrap_or(u)));
    }
    if objub_o {
        objub::set_orig(None);
    }
    // 試作 `ENOMOTO_MIP_UTRY`: 試しが見つけた解と、示した下界を答えに入れる
    if let Some((lb, best)) = utry_on.then(utry::end).flatten() {
        if let Some((u, x)) = best {
            r = objub_patch(p, r, u, x, &params, chk_dl((params.time_limit - t0.elapsed().as_secs_f64()).max(0.0)));
        }
        if !matches!(r.status, MipStatus::Optimal | MipStatus::Infeasible | MipStatus::InfeasibleOrUnbounded | MipStatus::Unbounded) {
            r.best_bound = r.best_bound.max(lb.min(r.objective.unwrap_or(f64::INFINITY)));
        }
    }
    if outer {
        drop(tk_all);
        tkscan::report();
        domain::lerow_inf_report();
        crate::simplex::mip_lp::binv_keep_report();
    }
    // 試作 `ENOMOTO_MIP_LCGSHARE` の診断 (analysis/lcg_20261202 の 29 節): LCG の秒・当たりと、木から渡した数・LCG で効いた数
    if outer && hybrid::lcgshare_diag() {
        let v: Vec<u64> = hybrid::LCGSHARE_STATS.iter().map(|a| a.load(std::sync::atomic::Ordering::Relaxed)).collect();
        eprintln!(
            "LCGSHARE: lcg_secs {:.2} pulls {} hits {} clauses_in {} resets {} rows_in {} clause_conf {} clause_tight {} row_conf {} row_tight {} lcg_conflicts {} lcg_closed {} obj_conf {} obj_tight {}",
            v[0] as f64 / 1000.0, v[1], v[2], v[3], v[4], v[5], v[6], v[7], v[8], v[9], v[10], v[11], v[12], v[13]
        );
    }
    // `ENOMOTO_MIP_TREEFAST_CHECK` (analysis/effaudit_20261204): 新旧の形の食い違いの数 (一番外の求解の終わりに)
    if outer && solver::treefast_check() {
        eprintln!("TREEFAST_CHECK: {} mismatches", solver::TREEFAST_MISMATCH.load(std::sync::atomic::Ordering::Relaxed));
    }
    if outer && solver::treeconf_diag() {
        solver::treeconf_report(t0.elapsed().as_secs_f64());
    }
    if outer && solver::nodepre_mode().is_some() {
        solver::nodepre_report();
    }
    if outer {
        solver::heurstat_report();
    }
    // 診断 (道筋は変えない): 双対単体法の仕上げから主単体法への引き継ぎの回数・時間と、試作 `ENOMOTO_T_PRIMAL_BOUND_PERTURB` の回数
    if outer && params.verbose {
        eprintln!("MIP: {}", crate::simplex::slope_intercept_dual::handoff_report());
    }
    // `ENOMOTO_MIP_PRBORD` ([`prbord`]): 並べ方の数えを 1 行
    if outer && prbord::on() {
        eprintln!("{}", prbord::report());
    }
    // `ENOMOTO_T_MIP_ROOTFAIL_NOPRE` ([`rootfail_nopre`]): 前処理の後の根の LP が解けずに諦めたら、残りの時間で前処理なしで解き直す
    // (前処理が係数の比を広げた問題では、元の LP は解ける。scripts/lp_fuzz_wide.py の MIP の種 3682)
    if outer && ROOTFAIL_RETRY.with(|f| f.replace(0)) == 2 && r.status == MipStatus::NotSolved {
        let left = params.time_limit - lap.secs();
        if left > 0.0 && !crate::cancel::is_cancelled() {
            if params.verbose {
                eprintln!("MIP: ROOTFAIL_NOPRE: the root LP of the presolved problem failed; solving again without presolve ({left:.2}s left)");
            }
            solver::ROOT_BASIS.with(|t| *t.borrow_mut() = None);
            solver::ROOT_DSE.with(|t| *t.borrow_mut() = None);
            solver::ROOT_BASIS_ROWS.with(|t| *t.borrow_mut() = None);
            solver::ROOT_BASIS_SAVED.with(|t| *t.borrow_mut() = None);
            ORBITOPES.with(|t| *t.borrow_mut() = None);
            SYM_ORIG.with(|t| *t.borrow_mut() = None);
            SYM_LEX_GENS.with(|t| *t.borrow_mut() = None);
            SYM_SST_CHAIN.with(|t| *t.borrow_mut() = None);
            SYM_OF_GENS.with(|t| *t.borrow_mut() = None);
            SYM_ALL_GENS.with(|t| *t.borrow_mut() = None);
            symdyn::reset();
            SYM_CUT_GENS.with(|t| *t.borrow_mut() = None);
            RESTART_SOL.with(|s| *s.borrow_mut() = r.x.clone().filter(|x| x.len() == p.n));
            let r2 = solve_problem_inner(p, MipParams { time_limit: left, ..params }, false);
            // 解き直しが解を失ったとき (「実行不能」を含む) は、先の回の暫定解と「結論なし」を残す
            if r2.x.is_some() || r.x.is_none() {
                r = solver::MipResult { nodes: r.nodes + r2.nodes, lp_iterations: r.lp_iterations + r2.lp_iterations, ..r2 };
            }
        }
    }
    // `ENOMOTO_MIP_PROBE_REPRESOLVE` (試作) の安全網 (既定では通らない): かけ直した問題の根の LP が二段解法でも内点法でも解けずに
    // 諦めた (`NotSolved`) なら、かけ直しをせずに残りの時間で解き直す (暫定解は引き継ぐ)。momentum1 はかけ直した問題 (行 24303 ->
    // 14953) の根の LP の基底が特異になって 20 秒ほどで破綻し、34 秒で `not_solved` (下界なし) を返していた
    // (analysis/prr_harm_20261106.md)。かけ直す前の問題の根の LP は破綻しない (60 秒では解き終わらない)
    if prr && r.status == MipStatus::NotSolved && PRR_APPLIED.with(|f| f.get()) && ROOT_LP_FAILED.with(|f| f.get()) {
        let left = params.time_limit - lap.secs();
        if left > 1.0 && !crate::cancel::is_cancelled() {
            if params.verbose {
                eprintln!("MIP: PROBE_REPRESOLVE: the root LP of the re-presolved problem failed; solving again without re-presolving ({left:.2}s left)");
            }
            solver::ROOT_BASIS.with(|t| *t.borrow_mut() = None);
            solver::ROOT_DSE.with(|t| *t.borrow_mut() = None);
            solver::ROOT_BASIS_ROWS.with(|t| *t.borrow_mut() = None);
            solver::ROOT_BASIS_SAVED.with(|t| *t.borrow_mut() = None);
            ORBITOPES.with(|t| *t.borrow_mut() = None);
            SYM_ORIG.with(|t| *t.borrow_mut() = None);
            SYM_LEX_GENS.with(|t| *t.borrow_mut() = None);
            SYM_SST_CHAIN.with(|t| *t.borrow_mut() = None);
            SYM_OF_GENS.with(|t| *t.borrow_mut() = None);
        SYM_ALL_GENS.with(|t| *t.borrow_mut() = None);
            symdyn::reset();
            SYM_CUT_GENS.with(|t| *t.borrow_mut() = None);
            RESTART_SOL.with(|s| *s.borrow_mut() = r.x.clone().filter(|x| x.len() == p.n));
            PRR_OFF.with(|f| f.set(true));
            let r2 = solve_problem_inner(p, MipParams { time_limit: left, ..params }, use_presolve);
            PRR_OFF.with(|f| f.set(false));
            // 解き直しが暫定解を失ったときは元の暫定解を残す
            if r2.x.is_some() || r.x.is_none() {
                r = solver::MipResult { nodes: r.nodes + r2.nodes, lp_iterations: r.lp_iterations + r2.lp_iterations, ..r2 };
            }
        }
    }
    // `ENOMOTO_T_MIP_ROOTCUT_RETRY` (既定 1、0 で前の形。analysis/kumeu_cut_20261228): 根のカットの後の LP が、カットを外しても最適にも確かな
    // 実行不能にもならずに諦めた (`NotSolved`) なら、残りの時間で根のカットなしで解き直す。根のカットの間に「暫定解より良い解」だけを残すよう
    // 狭めた境界のもとで LP が正しく実行不能になっても、係数 1e9 の行の 1 単位の食い違いは証明の隙間が信用の線を下回るので閉じられず、木にも
    // 進まなかった (mip_fuzz_wideint の種 6044061)。葉まで分枝すれば、整数の値を決めた厳密な確かめで閉じられる
    if prr && r.status == MipStatus::NotSolved && ROOT_CUTS_FAILED.with(|f| f.get()) && tunable!("ENOMOTO_T_MIP_ROOTCUT_RETRY", 1usize, usize) != 0 {
        let left = params.time_limit - lap.secs();
        if left > 0.0 && !crate::cancel::is_cancelled() {
            if params.verbose {
                eprintln!("MIP: ROOTCUT_RETRY: the LP after the root cuts failed; solving again without root cuts ({left:.2}s left)");
            }
            solver::ROOT_BASIS.with(|t| *t.borrow_mut() = None);
            solver::ROOT_DSE.with(|t| *t.borrow_mut() = None);
            solver::ROOT_BASIS_ROWS.with(|t| *t.borrow_mut() = None);
            solver::ROOT_BASIS_SAVED.with(|t| *t.borrow_mut() = None);
            ORBITOPES.with(|t| *t.borrow_mut() = None);
            SYM_ORIG.with(|t| *t.borrow_mut() = None);
            SYM_LEX_GENS.with(|t| *t.borrow_mut() = None);
            SYM_SST_CHAIN.with(|t| *t.borrow_mut() = None);
            SYM_OF_GENS.with(|t| *t.borrow_mut() = None);
            SYM_ALL_GENS.with(|t| *t.borrow_mut() = None);
            symdyn::reset();
            SYM_CUT_GENS.with(|t| *t.borrow_mut() = None);
            RESTART_SOL.with(|s| *s.borrow_mut() = r.x.clone().filter(|x| x.len() == p.n));
            ROOT_CUTS_OFF.with(|f| f.set(true));
            let r2 = solve_problem_inner(p, MipParams { time_limit: left, ..params }, use_presolve);
            ROOT_CUTS_OFF.with(|f| f.set(false));
            // 解き直しが暫定解を失ったときは元の暫定解を残す
            if r2.x.is_some() || r.x.is_none() {
                r = solver::MipResult { nodes: r.nodes + r2.nodes, lp_iterations: r.lp_iterations + r2.lp_iterations, ..r2 };
            }
        }
    }
    if outer {
        if params.verbose {
            subb::report();
            if heur_subfix::any() {
                eprintln!("MIP: SUBFIX summary: {}", heur_subfix::summary());
            }
        }
        // 診断 `ENOMOTO_MIP_FP_STATS`: Feasibility Pump の回数 ([`heuristics::FP_STATS`])
        if env_str!("ENOMOTO_MIP_FP_STATS").is_some() {
            let c: Vec<u64> = heuristics::FP_STATS.iter().map(|c| c.load(std::sync::atomic::Ordering::Relaxed)).collect();
            eprintln!(
                "MIP: FP_STATS calls {} found {} passes {} conflicts {} caps {} fixed_not_found {} | ends integral_lp {} rounding {} cycle {} budget {} lp_stop {} passes100 {} | conflict_pos_permille_avg {}",
                c[0], c[1], c[2], c[3], c[4], c[5], c[6], c[7], c[8], c[9], c[10], c[11], if c[3] > 0 { c[12] / c[3] } else { 0 }
            );
        }
        // 診断 `ENOMOTO_MIP_FP3_STATS`: FP の第 3 段の回数 ([`heuristics::FP3_STATS`])
        if env_str!("ENOMOTO_MIP_FP3_STATS").is_some() {
            let c: Vec<u64> = heuristics::FP3_STATS.iter().map(|c| c.load(std::sync::atomic::Ordering::Relaxed)).collect();
            eprintln!("MIP: FP3_STATS main {} found {} secs {:.3} | submip {} found {} secs {:.3}", c[0], c[1], c[2] as f64 * 1e-6, c[3], c[4], c[5] as f64 * 1e-6);
        }
        tpre::clear_pending();
        // 試作 `ENOMOTO_MIP_SYM_SST=x` の写しの回数 (計測で数えるため、ログの有無にかかわらず出す)
        if sym_sst_x() {
            let c: Vec<u64> = SST_X_STATS.iter().map(|c| c.load(std::sync::atomic::Ordering::Relaxed)).collect();
            eprintln!("MIP: SST=x: mapped {}, failed (rows still violated) {}, failed (check) {}, dropped after a restart {}, not better than the cutoff {}", c[0], c[1], c[2], c[3], c[4]);
        }
        ORBITOPES.with(|t| *t.borrow_mut() = None);
        SYM_ORIG.with(|t| *t.borrow_mut() = None);
        SYM_LEX_GENS.with(|t| *t.borrow_mut() = None);
        SYM_SST_CHAIN.with(|t| *t.borrow_mut() = None);
        SYM_OF_GENS.with(|t| *t.borrow_mut() = None);
        SYM_ALL_GENS.with(|t| *t.borrow_mut() = None);
        symdyn::reset();
        SYM_CUT_GENS.with(|t| *t.borrow_mut() = None);
        solver::ROOT_BASIS.with(|t| *t.borrow_mut() = None);
        solver::ROOT_DSE.with(|t| *t.borrow_mut() = None);
        solver::RESTART_BASIS.with(|t| *t.borrow_mut() = None);
        solver::ROOT_BASIS_ROWS.with(|t| *t.borrow_mut() = None);
        solver::ROOT_BASIS_SAVED.with(|t| *t.borrow_mut() = None);
        solver::RESTART_X.with(|t| *t.borrow_mut() = None);
    }
    // 安全網 `ENOMOTO_MIP_FINALCHECK` (2026-12-09 から既定、`0`・`off` で前の形。親の依頼・利用者の承認、analysis/oneopt72_20261209):
    // 一番外の求解の終わりで、返す解を元の問題で確かめ直す ([`final_check`])。前処理なしの解き直しの道 (後処理で戻した解が元の問題で
    // 実行不能だったとき) と、前処理で何も縮まなかった道は、返す前に元の問題で確かめていなかった。ここで全部の返り道をまとめて確かめる
    if outer && final_check_on() {
        let z = r.objective.unwrap_or(0.0);
        pair_raised(p_check, &mut r, params.chain_id, proof_tol(gaps, z));
        let z = r.objective.unwrap_or(0.0);
        final_check(p_check, &mut r, proof_tol(gaps, z));
    }
    r
}

/// 返す解の点と値を同じ解のものにする ([`origchk::take_raised`]、`ENOMOTO_T_MIP_ORIGCHK_PAIR`): 返す点が元の問題 `p` で最後の確かめに落ち、
/// 受け取りの場で値を直した研磨した点のうち値の合うものがあれば、その点を返す (研磨した点も最後の確かめを通すので、通らなければ今までどおり落ちる)。
/// 返す点が確かめを通り、値も木の値と合うときは何もしない (普通の問題の道筋は変わらない)。
/// 点が実行可能でも、値が木の値より証明の許容 `tol` を越えて悪ければ替える (`ENOMOTO_T_MIP_PAIR_VALUE`、既定 1、0 で前の形): 木は直した値で枝を
/// 閉じているので、悪い点を「最適」と返すと誤答になる (smallcoef の種 9333138: 研磨した点は -26.1、木の問題の点は 66.29、厳密な最適は 23.26。
/// analysis/widecoef_20261224 の 69 節)
fn pair_raised(p: &MipProblem, r: &mut solver::MipResult, chain_id: u64, tol: f64) {
    let (Some(x), Some(z)) = (r.x.as_ref(), r.objective) else {
        origchk::take_raised(chain_id, f64::NAN);
        return;
    };
    let worse = tunable!("ENOMOTO_T_MIP_PAIR_VALUE", 1usize, usize) != 0 && x.len() == p.n && p.objective(x) - z > tol;
    if !origchk::pair_on() || x.len() != p.n || (p.is_feasible(x, 1e-6) && !worse) {
        origchk::take_raised(chain_id, f64::NAN);
        return;
    }
    if let Some(xr) = origchk::take_raised(chain_id, z).filter(|xr| xr.len() == p.n && p.is_feasible(xr, 1e-6)) {
        let why = if worse { "has a worse value than the search proved" } else { "is infeasible in the original problem" };
        eprintln!("MIP: ORIGCHK_PAIR: the returned point {why}; returning the polished point of the same value {z:.10e}");
        let zr = p.objective(&xr);
        r.objective = Some(zr);
        // 下界は返す値を越えない (最小化形)
        r.best_bound = r.best_bound.min(zr);
        r.x = Some(xr);
    }
}

/// `ENOMOTO_T_MIP_ROOTFAIL_NOPRE` (2026-12-24 から既定、`=0` で前の形): 前処理の後の根の LP が時間の上限の 5% までに失敗したら、LP なしの解探しに
/// 入らずに前処理なしで解き直す (analysis/widecoef_20261224 の 15 節)
fn rootfail_nopre() -> bool {
    tunable!("ENOMOTO_T_MIP_ROOTFAIL_NOPRE", 1usize, usize) != 0
}

/// `ENOMOTO_MIP_RAWOBJ` (2026-12-22 から既定、`=0`・`off` で前の形): 返す目的値に漏れの見積り ([`WARM_LEAK`]) を足さず、返す解の c^T x にする
fn rawobj_on() -> bool {
    env_def!("ENOMOTO_MIP_RAWOBJ", "1").is_some()
}

/// `ENOMOTO_T_MIP_ROWERR_LP` (既定 1、0 で以前の動き。analysis/widecoef_20261224 の 21・27 節): 前処理で桁落ちした行 (`presolve::rowerr` の表にある行) の両辺を、
/// 木に渡す前に誤差の分だけ緩める。表は伝播しか見ておらず、ノードの LP は許容 1e-9 で行をそのまま解くので、右辺が 5e-8 ずれた行で
/// 正しい点のノードを「実行不能」として刈っていた (lp_fuzz_wide `WIDE_EQ=all` の種 9201)。表が空なら何もしない
fn relax_rowerr_rows(p: &mut MipProblem) {
    if let Some((lo, up)) = rowerr_sides(p) {
        (p.row_lo, p.row_up) = (lo, up);
    }
}

/// `p` の桁落ちした行を誤差の分だけ緩めた写し ([`relax_rowerr_rows`] と同じ)。緩める行がなければ `None`
fn rowerr_relaxed(p: &MipProblem) -> Option<MipProblem> {
    rowerr_sides(p).map(|(row_lo, row_up)| MipProblem { row_lo, row_up, ..p.clone() })
}

/// [`relax_rowerr_rows`] の両辺。緩める行がなければ (印が切・表が空) `None`
fn rowerr_sides(p: &MipProblem) -> Option<(Vec<f64>, Vec<f64>)> {
    use crate::presolve::rowerr;
    let small = rowerr::small_any();
    if !(rowerr::any() || small) || tunable!("ENOMOTO_T_MIP_ROWERR_LP", 1usize, usize) == 0 {
        return None;
    }
    // 小さい誤差 ([`rowerr::small_any`]) は、行の連続列のどれかを動かす量 `誤差 / |a_ij|` が、その列のほかの行でノードの LP の許容を越える行だけ
    // 読む (整数列の境界は整数に丸めるときの余裕が吸う)。固定列は動かないので数えない
    let cmax: Vec<f64> = if small {
        let mut c = vec![0.0f64; p.n];
        for &(j, a) in p.rows.iter().flatten() {
            c[j] = c[j].max(a.abs());
        }
        c
    } else {
        Vec::new()
    };
    let spreads = |i: usize, e: f64| p.rows[i].iter().any(|&(j, a)| a != 0.0 && !p.is_int[j] && p.col_lo[j] < p.col_up[j] && e * cmax[j] > crate::params::slope_intercept_dual::ROW_INFEAS_TOL * a.abs());
    // 動く列が整数列だけの行では、整数が全部決まった葉で誤差がそのまま行の破れになり、丸めの余裕は吸わない: 誤差 1.1e-4 の行
    // `2096594.8 (x12 + x30) >= 31448922.000003` が、`x12 + x30 = 15` の正しい葉を 3e-6 の破れで「解なし」とし、3452.678 の問題で 3514.244 を
    // 最適と返した (lp_fuzz_wide の MIP の種 711909、analysis/fixederr_20270101)。`ENOMOTO_T_ROWERR_INTROW=0` で以前の動き
    let introw = tunable!("ENOMOTO_T_ROWERR_INTROW", 1usize, usize) != 0;
    let lands = |i: usize, e: f64| {
        let free = |j: usize| p.col_lo[j] < p.col_up[j];
        introw && e > crate::params::slope_intercept_dual::ROW_INFEAS_TOL && p.rows[i].iter().any(|&(j, a)| a != 0.0 && free(j)) && p.rows[i].iter().all(|&(j, a)| a == 0.0 || p.is_int[j] || !free(j))
    };
    let mut r: Option<(Vec<f64>, Vec<f64>)> = None;
    for i in 0..p.m {
        let mut e = rowerr::get(p.rows[i].iter().copied());
        if small && e == 0.0 {
            e = rowerr::small(&p.rows[i]);
            if e > 0.0 && !spreads(i, e) && !lands(i, e) {
                e = 0.0;
            }
        }
        if e > 0.0 {
            let (lo, up) = r.get_or_insert_with(|| (p.row_lo.clone(), p.row_up.clone()));
            if env_str!("ENOMOTO_DEBUG_ROWERR").is_some() {
                eprintln!("ROWERR_LP: row {i} [{:e}, {:e}] relaxed by {e:e}", lo[i], up[i]);
            }
            lo[i] -= e;
            up[i] += e;
        }
    }
    r
}

/// 前処理の途中の問題 `p` の LP (境界は `lo`・`up`、目的は `c`)。桁落ちした行は誤差の分だけ緩める ([`rowerr_sides`])
fn presolve_lp(p: &MipProblem, lo: &[f64], up: &[f64], c: &[f64]) -> crate::simplex::mip_lp::TwoStageLp {
    match rowerr_sides(p) {
        Some((rl, ru)) => crate::simplex::mip_lp::TwoStageLp::new_arc(lo, up, c, p.rows.arc(), &rl, &ru),
        None => crate::simplex::mip_lp::TwoStageLp::new_arc(lo, up, c, p.rows.arc(), &p.row_lo, &p.row_up),
    }
}

/// 安全網 `ENOMOTO_MIP_FINALCHECK` を使うか (既定で使う。`0`・`off` で使わない)
fn final_check_on() -> bool {
    env_def!("ENOMOTO_MIP_FINALCHECK", "1").is_some()
}

/// 返す解が元の問題 `p` で実行可能かを確かめる (許容は後処理の後の確かめと同じ `p.is_feasible(x, 1e-6)`)。落ちたら解を返さず、
/// 最適と言わない (`Optimal` なら `NotSolved`。下界はそのまま)。新しい閾値はない
///
/// 捨てる前に、整数の値を固定して元の問題の連続列を解き直す ([`refine_fixed`]、2 秒まで)。実行可能な点になれば、それを返す。その値が元の値より
/// `tol` (証明の許容 [`proof_tol`]) を越えて悪ければ、示した下界と合わないので「最適」とは言わない。`ENOMOTO_T_FINALCHECK_REFINE=0` で以前の形
/// (すぐ捨てる)。analysis/widecoef_20261224 の 53 節
fn final_check(p: &MipProblem, r: &mut solver::MipResult, tol: f64) {
    let Some(x) = r.x.as_ref() else { return };
    if x.len() == p.n && p.is_feasible(x, 1e-6) {
        return;
    }
    if x.len() == p.n && tunable!("ENOMOTO_T_FINALCHECK_REFINE", 1usize, usize) != 0 {
        let dl = std::time::Instant::now() + std::time::Duration::from_secs(2);
        if let Refined::Feas(y) = crate::cancel::with_deadline(Some(dl), || refine_fixed(p, x)) {
            let (z, zn) = (r.objective.unwrap_or(f64::NEG_INFINITY), p.objective(&y));
            eprintln!("MIP: FINALCHECK: the solution to be returned (status {:?}, objective {z:e}) is infeasible in the original problem; re-solved with the same integers: objective {zn:e}", r.status);
            if r.status == MipStatus::Optimal && !(zn <= z + tol) {
                r.status = MipStatus::NotSolved;
            }
            r.best_bound = r.best_bound.min(zn);
            r.objective = Some(zn);
            r.x = Some(y);
            return;
        }
    }
    eprintln!(
        "MIP: FINALCHECK: the solution to be returned (status {:?}, objective {:?}) is infeasible in the original problem; returning it as not solved (bound {:e} kept)",
        r.status, r.objective, r.best_bound
    );
    r.x = None;
    r.objective = None;
    if r.status == MipStatus::Optimal {
        r.status = MipStatus::NotSolved;
    }
}

/// `ENOMOTO_MIP_RESTART_LPFAIL_NOCUTS` (analysis/ab72_20261121。**既定で使う: `=0`・`off` で使わない (前の形)**): 再スタートでカットを
/// 問題の行として持ち込んだ求解の根の LP が、二段解法でも内点法 + クロスオーバーでも解けずに諦めた (`NotSolved`) なら、持ち込んだカットの
/// 行を除いた問題 (元の行と再スタートの大域的な境界だけ) で残りの時間で解き直す。カットは大域的に成り立つ不等式なので、除いても
/// 解の集合は変わらない。ab72-40-100 (4 スレッド) は根のカットのうち係数の幅が 1e4 ほどの密な行 (4000 列超) 4 本が持ち込まれ、目的の係数
/// (4e9 まで) と合わさって再スタートの後の根の LP が基底なしでは解けず (HiGHS でも同じ LP で「双対値が大きすぎる」誤り)、`not_solved` で止まっていた
pub(crate) fn restart_lpfail_nocuts() -> bool {
    env_def!("ENOMOTO_MIP_RESTART_LPFAIL_NOCUTS", "1").is_some()
}

/// `ENOMOTO_MIP_RESTART_DROP_FIXED` (analysis/objtarget_20261119/ の 10 節。**2026-11-20 に既定にした: `=0`・`off` で使わない (前の形)**): 再スタートで渡す問題から、大域的に
/// 固定された列を落として列の番号を詰める (固定された列の値は行の両辺と目的の定数へ移す)。再スタートの後の前処理は列の番号を保つので、
/// 落とさないと固定された列も前処理・プロービングの定義域・FJ_P3 の前処理などで列の数だけ回る (nw04: 87482 列のうち 81107 列が
/// 再スタートで固定され、自由な列は 1842 本)。解は [`DropFixed::expand`] で元の番号へ戻す。
/// 列の番号つきで再スタートの後の求解へ渡すもののうち、暫定解 ([`RESTART_SOL`]) とプールのカット ([`RESTART_CUTS`])、
/// 根の LP の基底・LP の解も写す。写さないもの (木の中の再スタートの pseudocost・含意・対称性の表) が渡されるときは落とさない
pub(crate) struct DropFixed {
    pub(crate) q: MipProblem,
    /// 新しい列 -> 元の列
    keep: Vec<usize>,
    /// 元の列の数だけの値 (固定された列は固定の値、ほかは 0)
    base: Vec<f64>,
    /// 子の求解の間だけ詰めた問題に置き換えた [`SYM_ORIG`] の元の値 (戻すため)
    saved_orig: Option<Option<std::sync::Arc<MipProblem>>>,
    /// 詰める前の対称性の表 (写したときだけ。戻すため)
    saved_tables: Option<dropmap::Tables>,
    /// [`RESTART_NINT_BASE`] の元の値 (戻すため)
    prev_base: usize,
    /// `q` の番号に写した行の誤差の表 ([`drop_fixed_rowerr`])。`q` の求解の間だけ置く
    pub(crate) rowerr: Option<crate::fixhash::HashMap<u64, f64>>,
}

impl DropFixed {
    /// 新しい列 -> 元の列
    pub(crate) fn keep(&self) -> &[usize] {
        &self.keep
    }

    pub(crate) fn expand(&mut self, mut r: solver::MipResult) -> solver::MipResult {
        if let Some(o) = self.saved_orig.take() {
            SYM_ORIG.with(|t| *t.borrow_mut() = o);
        }
        if let Some(t) = self.saved_tables.take() {
            t.store();
        }
        RESTART_NINT_BASE.with(|c| c.set(self.prev_base));
        if let Some(y) = r.x.take() {
            if y.len() == self.q.n {
                let mut x = self.base.clone();
                for (k, &j) in self.keep.iter().enumerate() {
                    x[j] = y[k];
                }
                r.x = Some(x);
            } else {
                r.x = Some(y);
            }
        }
        r
    }
}

thread_local! {
    /// [`restart_drop_fixed`] で列を詰める前の整数列の数 (再スタートの判定の分母、[`restart_nint_base`])
    static RESTART_NINT_BASE: std::cell::Cell<usize> = const { std::cell::Cell::new(0) };
}

/// 再スタートの判定の分母に使う整数列の数の下限 ([`restart_drop_fixed`] で詰めた子の求解の間だけ 0 でない)。詰めると子の問題の整数列の数
/// (`p.nint`) は自由な列だけになり、「整数列の 2.5%」の分母が小さくなって続けて再スタートしやすくなる (nw04 の pl で 1 → 4 回)。
/// 詰めない形では前処理が列の番号を保つので分母は最初の問題の整数列の数のままなので、それに合わせる
pub(crate) fn restart_nint_base() -> usize {
    RESTART_NINT_BASE.with(|c| c.get())
}

pub(crate) fn restart_drop_fixed_on() -> bool {
    env_def!("ENOMOTO_MIP_RESTART_DROP_FIXED", "1").is_some()
}

/// 前処理で桁落ちした行の誤差の表 ([`crate::presolve::rowerr`]、列の番号を含む指紋で引く) を、列を詰めた問題 `q` の番号に写す
/// (サブ MIP の [`subcompact`] と同じ関数・同じ決まり)。写さないと、詰めた後の行が表から外れて伝播が誤差を見なくなる。
/// 固定の列を右辺へ移した丸めも足す。`ENOMOTO_T_MIP_DROPFIXED_ROWERR=0` で前の形 (元の番号の表のまま)
fn drop_fixed_rowerr(p: &MipProblem, q: &mut MipProblem, map: &[usize], base: &[f64]) -> Option<crate::fixhash::HashMap<u64, f64>> {
    use crate::presolve::rowerr;
    let whole = |v: f64| !v.is_finite() || v.fract() == 0.0;
    let side = |b: f64| if b.is_finite() { b.abs() } else { 0.0 };
    let errs: Vec<f64> = (0..p.m)
        .map(|i| {
            let (mut mag, mut exact) = (0.0, whole(p.row_lo[i]) && whole(p.row_up[i]));
            let mut values = 0.0;
            for &(j, a) in p.rows[i].iter().filter(|t| map[t.0] == usize::MAX) {
                mag += (a * base[j]).abs();
                exact &= whole(a) && whole(base[j]);
                values += a.abs() * rowerr::fixed_err(j, base[j]);
            }
            let s = mag + side(p.row_lo[i]).max(side(p.row_up[i]));
            let moved = if mag == 0.0 || exact && s < 9e15 { 0.0 } else { f64::EPSILON * s };
            rowerr::get(p.rows[i].iter().copied()) + moved + values
        })
        .collect();
    let (mut lo, mut up) = (q.row_lo.clone(), q.row_up.clone());
    let tab = rowerr::renumbered(&q.rows, &errs, &mut lo, &mut up, &q.col_lo, &q.col_up);
    q.row_lo = lo;
    q.row_up = up;
    tab
}

#[cfg(test)]
mod drop_fixed_tests {
    use super::*;
    use crate::presolve::rowerr;

    /// 再スタートで列を詰めても、桁落ちした行の誤差が詰めた番号で引ける (前の形では表の外になり 0)
    /// 併合で残した列だけを含むカットは写さない (残した列の値が和になり、正しい解を切る)。両方が比 s で入っていれば写す
    #[test]
    fn restart_cut_with_only_the_kept_parallel_column_is_dropped() {
        use crate::presolve::{parallelcols::Substitution, PostsolveStep};
        let mk = |up: Vec<f64>| MipProblem::from_rows(vec![0.0; 3], up, vec![0.0; 3], 0.0, 1.0, vec![false, false, true], vec![], vec![], vec![]);
        let (p, q) = (mk(vec![2.0, 5.0, 1.0]), mk(vec![7.0, 0.0, 1.0]));
        let post = [PostsolveStep::ParallelCol(Substitution { var: 1, kept: 0, s: 1.0, var_lb: 0.0, var_ub: 5.0, kept_lb: 0.0 })];
        let map = |c: &[(usize, f64)], r: f64| map_restart_cut_subst(c, r, &p, &q, &post, &[1.0; 3]);
        // x0 <= 2 x2 は正しいが、x0 が和 (最大 7) になった後の x0 <= 2 x2 は正しくない
        assert_eq!(map(&[(0, 1.0), (2, -2.0)], 0.0), None);
        assert_eq!(map(&[(1, 1.0), (2, -5.0)], 0.0), None);
        assert_eq!(map(&[(0, 1.0), (1, 1.0), (2, -7.0)], 0.0), Some((vec![(0, 1.0), (2, -7.0)], 0.0)));
        assert_eq!(map(&[(2, 1.0)], 1.0), Some((vec![(2, 1.0)], 1.0)));
    }

    /// 上の写しの端から端まで: 再スタートの後の求解に正しいカット x0 + y0 <= 3 (x0 <= 2) を LP の行として渡す。前処理が連続の平行列 x0・x1 を
    /// 併合するので、そのまま写すと和 (最大 7) に掛かって最適解を切る (見つけ手が先に最適解を拾うと隠れるので、係数を変えて多数回す。
    /// `ENOMOTO_MIP_MERGEMAP=0` では 60 問中 3 問が誤る)
    #[test]
    fn restart_cut_on_a_merged_column_keeps_the_optimum() {
        let mut st = 7u64;
        let mut rnd = |k: u64| -> f64 {
            st = st.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            ((st >> 33) % k) as f64
        };
        const K: usize = 10;
        let mut bad = Vec::new();
        for t in 0..60 {
            let (a, b, d, c): (Vec<f64>, Vec<f64>, Vec<f64>, Vec<f64>) = ((0..K).map(|_| 1.0 + rnd(20) / 10.0).collect(), (0..K).map(|_| 5.0 + rnd(60)).collect(), (0..K).map(|_| rnd(30) / 10.0 - 1.0).collect(), (0..K).map(|_| rnd(12) / 10.0).collect());
            let cap = (b.iter().sum::<f64>() * 0.5).floor();
            let row = |s: f64, y: &[f64], g: f64| -> Vec<(usize, f64)> { [(0, s), (1, s)].into_iter().chain((0..K).map(|k| (k + 2, g * y[k]))).filter(|t| t.1 != 0.0).collect() };
            let mut cost = vec![-1.0, -1.0];
            cost.extend(&c);
            let (mut up, mut int) = (vec![2.0, 5.0], vec![false, false]);
            up.extend([1.0; K]);
            int.extend([true; K]);
            let p = MipProblem::from_rows(vec![0.0; K + 2], up, cost, 0.0, 1.0, int, vec![row(1.0, &a, -1.0), row(0.0, &b, 1.0), row(1.0, &d, 1.0)], vec![f64::NEG_INFINITY; 3], vec![0.0, cap, 8.0]);
            let mut best = f64::INFINITY;
            for m in 0..1usize << K {
                let dot = |v: &[f64]| -> f64 { (0..K).filter(|&k| m >> k & 1 == 1).map(|k| v[k]).sum() };
                let z = dot(&a).min(7.0).min(8.0 - dot(&d));
                if dot(&b) <= cap && z >= 0.0 {
                    best = best.min(dot(&c) - z);
                }
            }
            RESTART_CUTS.with(|s| *s.borrow_mut() = Some(vec![(vec![(0, 1.0), (2, 1.0)], 3.0)]));
            RESTART_CUTS_READD.with(|f| f.set(true));
            let r = solve_problem(&p, MipParams { restarts: 1, rel_gap: 1e-9, ..Default::default() }, true);
            if (r.objective.unwrap_or(f64::INFINITY) - best).abs() > 1e-6 {
                bad.push((t, r.objective, best));
            }
        }
        RESTART_CUTS.with(|s| *s.borrow_mut() = None);
        RESTART_CUTS_READD.with(|f| f.set(false));
        assert!(bad.is_empty(), "{} {:?}", bad.len(), bad.first());
    }

    #[test]
    fn restart_drop_fixed_carries_row_errors() {
        let inf = f64::INFINITY;
        let rows = vec![vec![(0, 3.0), (1, 1.5), (2, 1.0)], vec![(1, 1.0), (2, 1.0)]];
        let p = MipProblem::from_rows(vec![2.0, 0.0, 0.0], vec![2.0, 9.0, 9.0], vec![1.0; 3], 0.0, 1.0, vec![true, true, false], rows, vec![-inf; 2], vec![20.5, 12.0]);
        let tab = rowerr::renumbered(&p.rows[..1], &[1e-7], &mut [-inf], &mut [20.5], &p.col_lo, &p.col_up);
        let _outer = rowerr::Carried::enter(tab);
        let mut df = restart_drop_fixed(&p, false).expect("固定された列がある");
        assert_eq!(df.keep(), &[1, 2]);
        let tab = drop_fixed_rowerr(&p, &mut df.q, &[usize::MAX, 0, 1], &[2.0, 0.0, 0.0]);
        let _inner = rowerr::Carried::enter(tab);
        assert!((rowerr::get(df.q.rows[0].iter().copied()) - 1e-7).abs() < 1e-12);
        assert_eq!(rowerr::get(df.q.rows[1].iter().copied()), 0.0);
    }
}

/// 問題 `a` の列を詰める (残す列 `keep`、元の列 -> 新しい列 `map`。落とす列は `base` の値で行の両辺へ移す。目的の定数は `offset`)。
/// `done` は同じ `keep`・`map` で詰め終えた (元, 詰めたもの) の組: 元の行が同じなら詰めた行・列も同じなので、作り直さずに共有する
/// (解く問題・[`SYM_ORIG`]・[`rowsym`] の表の元は同じ行のことが多く、別々に詰めると neos-3402454-bohle で 1 組 約 400 MB。analysis/bohlemem_20261228)
pub(crate) fn squeeze_fixed(a: &MipProblem, offset: f64, keep: &[usize], map: &[usize], base: &[f64], done: &[(&MipProblem, &MipProblem)]) -> MipProblem {
    let same = done.iter().find(|(o, q)| o.n == a.n && q.n == keep.len() && o.rows == a.rows).map(|(_, q)| *q);
    let (mut rows, mut row_lo, mut row_up) = (Vec::with_capacity(if same.is_some() { 0 } else { a.m }), Vec::with_capacity(a.m), Vec::with_capacity(a.m));
    for i in 0..a.m {
        let mut c = 0.0;
        for &(j, v) in a.rows[i].iter().filter(|e| map[e.0] == usize::MAX) {
            c += v * base[j];
        }
        if same.is_none() {
            rows.push(a.rows[i].iter().filter(|e| map[e.0] != usize::MAX).map(|&(j, v)| (map[j], v)).collect::<Vec<(usize, f64)>>());
        }
        row_lo.push(a.row_lo[i] - c);
        row_up.push(a.row_up[i] - c);
    }
    let sel = |v: &[f64]| keep.iter().map(|&j| v[j]).collect::<Vec<f64>>();
    let (lo, up, cost, int) = (sel(&a.col_lo), sel(&a.col_up), sel(&a.cost), keep.iter().map(|&j| a.is_int[j]).collect());
    let Some(q) = same else { return MipProblem::from_rows(lo, up, cost, offset, a.sense_sign, int, rows, row_lo, row_up) };
    if rowshare_diag() {
        assert!(q.rows.iter().zip(a.rows.iter()).all(|(x, r)| x.iter().copied().eq(r.iter().filter(|e| map[e.0] != usize::MAX).map(|&(j, v)| (map[j], v)))) && q.rows.len() == a.m, "ROWSHARE: squeezed rows differ");
        assert!(*q.cols == MipProblem::columns_of(q.n, &q.rows), "ROWSHARE: squeezed columns differ");
        eprintln!("ROWSHARE: squeezed problem shared ({} nonzeros)", q.nnz);
    }
    MipProblem::from_rows_cols(lo, up, cost, offset, a.sense_sign, int, q.rows.clone(), q.cols.clone(), row_lo, row_up)
}

/// 診断 `ENOMOTO_MIP_ROWSHARE_DIAG` (解き方は変えない): 共有した行・列・LP の行列 ([`squeeze_fixed`]・
/// [`crate::simplex::mip_lp::TwoStageLp::new_arc`]) を一から作ったものと照合し、違えば止める
pub(crate) fn rowshare_diag() -> bool {
    env_str!("ENOMOTO_MIP_ROWSHARE_DIAG").is_some()
}

/// [`DropFixed`] を作る (落とせないとき・落とす列がないときは `None`)。[`RESTART_SOL`]・[`RESTART_CUTS`] はここで詰めた番号に写す
pub(crate) fn restart_drop_fixed(p: &MipProblem, verbose: bool) -> Option<DropFixed> {
    if !restart_drop_fixed_on() {
        return None;
    }
    drop_fixed(p, verbose, false)
}

/// [`restart_drop_fixed`] の本体。`carry` なら擬似費用・含意・対称性の表も [`dropmap`] で写し、見送らない ([`finaldrop`])
pub(crate) fn drop_fixed(p: &MipProblem, verbose: bool, carry: bool) -> Option<DropFixed> {
    let tag = if carry { "FINALDROP" } else { "RESTART_DROP_FIXED" };
    // 次の求解へ渡すもの。詰めた番号に写すもの (`carry`) 以外が 1 つでもあれば見送る (理由は全部出す)
    let mut tables = dropmap::Tables::load();
    let has_pc = RESTART_PC.with(|s| s.borrow().is_some());
    let has_imp = !p.conflict_edges.is_empty() || !p.implied_bounds.is_empty();
    let has_sym = !tables.is_empty();
    let mut why: Vec<&str> = Vec::new();
    if has_pc && !(carry && RESTART_PC.with(|s| s.borrow().as_ref().is_some_and(|c| c.len() == p.n))) {
        why.push("pseudocosts carried");
    }
    if has_imp && !carry {
        why.push("implications carried");
    }
    if has_sym && !(carry && tables.fits(p.n)) || !SYM_ORIG.with(|t| t.borrow().as_ref().is_none_or(|o| o.n == p.n)) {
        why.push("symmetry tables");
    }
    let bounds = if has_imp && why.is_empty() { dropmap::implied(p) } else { Some((p.col_lo.clone(), p.col_up.clone())) };
    if bounds.is_none() {
        why.push("implications contradict the fixings");
    }
    if !why.is_empty() {
        if verbose {
            eprintln!("MIP: {tag}: not used ({}; {} fixed columns of {})", why.join(", "), (0..p.n).filter(|&j| p.col_lo[j] == p.col_up[j]).count(), p.n);
        }
        return None;
    }
    let (lo, up) = bounds?;
    let saved_tables = tables.clone();
    let (need, sym_st) = if has_sym { tables.needed(&lo, &up) } else { ((0..p.n).map(|j| lo[j] < up[j]).collect(), Default::default()) };
    let keep: Vec<usize> = (0..p.n).filter(|&j| need[j]).collect();
    if keep.len() == p.n {
        return None;
    }
    let mut map = vec![usize::MAX; p.n];
    for (k, &j) in keep.iter().enumerate() {
        map[j] = k;
    }
    let mut base = vec![0.0; p.n];
    let mut offset = p.offset;
    for j in 0..p.n {
        if map[j] == usize::MAX {
            base[j] = lo[j];
            offset += p.cost[j] * lo[j];
        }
    }
    let nnz0 = p.nnz;
    let mut q = squeeze_fixed(p, offset, &keep, &map, &base, &[]);
    if has_imp {
        for (k, &j) in keep.iter().enumerate() {
            q.col_lo[k] = lo[j];
            q.col_up[k] = up[j];
        }
        subcompact::map_implications(p, &mut q, |j| (map[j] != usize::MAX).then_some(map[j] as u32));
    }
    let rowerr = if tunable!("ENOMOTO_T_MIP_DROPFIXED_ROWERR", 1usize, usize) == 0 {
        crate::presolve::rowerr::snapshot()
    } else {
        drop_fixed_rowerr(p, &mut q, &map, &base)
    };
    // 子の求解のヒューリスティクス・FJ のスレッドが使う最初の求解の問題 ([`SYM_ORIG`]、対称性の生成元がなくても置かれる) も詰める。
    // 落とす列は再スタートの問題で固定された値に固定する (再スタートの問題の解はこの値なので、詰めた問題は子の問題の緩和のまま)
    let saved_orig = SYM_ORIG.with(|t| {
        let o = t.borrow().clone();
        let o2 = o.as_ref().map(|o| {
            let off = o.offset + (0..o.n).filter(|&j| map[j] == usize::MAX).map(|j| o.cost[j] * base[j]).sum::<f64>();
            std::sync::Arc::new(squeeze_fixed(o, off, &keep, &map, &base, &[(p, &q)]))
        });
        *t.borrow_mut() = o2;
        o
    });
    let saved_tables = has_sym.then(|| {
        tables.renumber(&keep, &map).store();
        saved_tables
    });
    RESTART_PC.with(|s| {
        if let Some(pc) = s.borrow_mut().as_mut() {
            pc.select(&keep);
        }
    });
    RESTART_SOL.with(|s| {
        if let Some(x) = s.borrow_mut().as_mut() {
            if x.len() == p.n {
                *x = keep.iter().map(|&j| x[j]).collect();
            }
        }
    });
    // 根の LP の基底 (`ENOMOTO_MIP_RESTART_BASIS`): 列の状態は残す列だけ、行は固定された列を除いた係数にする (行は係数で照らし合わせる)
    solver::RESTART_BASIS.with(|s| {
        if let Some((cols, rws)) = s.borrow_mut().as_mut() {
            if cols.len() == p.n {
                *cols = keep.iter().map(|&j| cols[j]).collect();
            }
            for (r, _) in rws.iter_mut() {
                *r = std::mem::take(r).into_iter().filter_map(|(j, a)| (j < p.n && map[j] != usize::MAX).then(|| (map[j], a))).collect();
            }
        }
    });
    solver::RESTART_X.with(|s| {
        if let Some(x) = s.borrow_mut().as_mut() {
            if x.len() == p.n {
                *x = keep.iter().map(|&j| x[j]).collect();
            }
        }
    });
    let mut ncuts = (0usize, 0usize);
    RESTART_CUTS.with(|s| {
        if let Some(cs) = s.borrow_mut().as_mut() {
            ncuts.0 = cs.len();
            *cs = std::mem::take(cs)
                .into_iter()
                .filter_map(|(c, r)| {
                    let mut rr = r;
                    let cc: Vec<(usize, f64)> = c.into_iter().filter_map(|(j, a)| if j < p.n && map[j] != usize::MAX { Some((map[j], a)) } else { rr -= a * base.get(j).copied().unwrap_or(0.0); None }).collect();
                    (!cc.is_empty()).then_some((cc, rr))
                })
                .collect();
            ncuts.1 = cs.len();
        }
    });
    // 試作 `ENOMOTO_MIP_LCG1` の `k`: 落とした (固定された) 列の文字は固定の値で判定し、ほかは詰めた番号へ
    let nlits = map_restart_lits(|j, u, v| {
        if j >= p.n {
            return Err(());
        }
        if map[j] == usize::MAX {
            return lit_vs_bounds(base[j], base[j], p.is_int[j], u, v).map(|_| None);
        }
        Ok(Some((map[j], u, v)))
    });
    if verbose {
        eprintln!("MIP: {tag}: columns {} -> {}, nonzeros {} -> {}, pool cuts {} -> {}, literal conflicts {} -> {}", p.n, q.n, nnz0, q.nnz, ncuts.0, ncuts.1, nlits.0, nlits.1);
        if has_pc || has_imp || has_sym {
            let nfix = |l: &[f64], u: &[f64]| (0..p.n).filter(|&j| l[j] == u[j]).count();
            eprintln!(
                "MIP: {tag}: pseudocosts {}, implications {} -> {} (fixed {} more columns), symmetry {}: held {} fixed columns, dropped {} of {} broken generators",
                has_pc,
                p.conflict_edges.len() + p.implied_bounds.len(),
                q.conflict_edges.len() + q.implied_bounds.len(),
                nfix(&lo, &up) - nfix(&p.col_lo, &p.col_up),
                has_sym,
                sym_st.held,
                sym_st.dead,
                sym_st.gens
            );
        }
    }
    let prev_base = RESTART_NINT_BASE.with(|c| c.replace(c.get().max(p.nint)));
    Some(DropFixed { q, keep, base, rowerr, saved_orig: Some(saved_orig), saved_tables, prev_base })
}

/// 行の並び (列番号と係数) の指紋 ([`solver::ROOT_BASIS_ROWS`] で、基底を作った LP と根の LP の行が同じかを見る)。
pub(crate) fn rows_fingerprint(rows: &[Vec<(usize, f64)>]) -> u64 {
    use std::hash::{Hash, Hasher};
    let mut h = std::collections::hash_map::DefaultHasher::new();
    rows.len().hash(&mut h);
    for r in rows {
        r.len().hash(&mut h);
        for &(j, v) in r {
            j.hash(&mut h);
            v.to_bits().hash(&mut h);
        }
    }
    h.finish()
}

/// 外側の求解か (サブ MIP でも、成分に分けた子の求解 ([`compsplit`]) でもない)。補助スレッド (PRECHAIN・TPRE・副の流れ) や前処理の
/// 受け渡し (PRELCG・SCCEQ) を立てる所は、これで守る。子は別のスレッドで根だけ解いて一時停止したまま戻らないことがあり、立てると
/// 止める所を通らずに溜まる (analysis/clsimp_20261207 の 6 節、analysis/unify_20261208 の 5 節)
fn outer_solve(params: &MipParams) -> bool {
    !params.submip && !params.sub_outer && !compsplit::in_child()
}

/// 外側の最初の求解か (再スタートの後の求解でもない)
fn outer_first(params: &MipParams) -> bool {
    outer_solve(params) && params.restarts == 0
}

/// 試作 `ENOMOTO_MIP_OBJUB`: 前処理の終わりに知っている一番良い解 (開始解と `kept` の良い方) の値を、元の問題 `p` の目的の列の境界に
/// 入れた問題と、その値・解 (元の空間)。対象でない・見合わないなら `None`。`secs`・`work` はこの周の前処理の秒と手間 (ns)、`left` は残りの秒
fn objub_problem(p: &MipProblem, params: &MipParams, presolved: &Option<Presolved>, kept: Option<&(f64, Vec<f64>)>, plain: bool, (secs, left): (f64, f64), work: f64) -> Option<(MipProblem, f64, Vec<f64>)> {
    if objub::sole(p).is_none() && !objub::any_objective() {
        return None;
    }
    let back = |x: Vec<f64>| {
        let x = match presolved {
            Some(Presolved::Reduced { prob, postsolve, scaling }) if x.len() == prob.n => {
                let mut y = x;
                postsolve.iter().rev().for_each(|s| s.apply(&mut y));
                crate::presolve::scaling::unscale_x(scaling, &y)
            }
            None => x,
            _ => return None,
        };
        (x.len() == p.n && p.is_feasible(&x, 1e-6)).then(|| (p.objective(&x), x))
    };
    let start = solver::START_SOL.with(|s| s.borrow().clone()).filter(|_| plain).and_then(back);
    let best = [start.as_ref(), kept].into_iter().flatten().min_by(|a, b| a.0.total_cmp(&b.0)).cloned();
    // `3`: 前処理の後の問題で Local-MIP を回して解を良くする。良くなった解は、かけ直さないときのために開始解にも置く。
    // 手持ちの解だけで縮みが見合うなら、縮んでいない問題では探さずにすぐかけ直す
    let mut better = None;
    let mut undo = None;
    if objub::has('3') && plain {
        if let Some((u, x)) = best.clone().filter(|_| !objub::AGAIN.with(|f| f.get())) {
            let r = objub_again(p, params, presolved, u, x, secs, work);
            if r.is_some() {
                return r;
            }
        }
        let q = match presolved {
            Some(Presolved::Reduced { prob, .. }) => prob,
            _ => p,
        };
        let z0 = best.as_ref().map(|(u, _)| *u);
        let (clk, mut kept) = (objub::clock(), false);
        let old = solver::START_SOL.with(|s| s.borrow().clone());
        if let Some(y) = objub::improve(q, z0, params, work, left) {
            let gains = |z: f64, u: Option<f64>| u.is_none_or(|u| z < u - domain::FEASTOL * u.abs().max(1.0));
            if let Some((z, x)) = back(y.clone()).filter(|(z, _)| gains(*z, z0) && *z <= params.cutoff) {
                solver::START_SOL.with(|s| *s.borrow_mut() = Some(y));
                kept = true;
                // 2 周目からは、前の周の解 (打ち切り値) より良くなったときだけ続ける。同じ値の解をまた見つけただけで続けると終わらない
                // (decomp2 の目的の行の形では、最適解を見つけ直して 100 周していた)
                let prev = Some(params.cutoff).filter(|u| u.is_finite() && objub::AGAIN.with(|f| f.get()));
                better = gains(z, prev).then_some((z, x));
            }
        }
        // 解が良くならなかった解探しは、なかったことにする
        if !kept {
            objub::unuse(clk);
        } else if objub::has('h') && !objub::AGAIN.with(|f| f.get()) {
            undo = Some((clk, old));
        }
    }
    // (`3` では手持ちの解を上でもう見た。2 周目からも、解が良くなったときだけ)
    let (u, x) = if objub::has('3') && plain { better? } else { better.or(best)? };
    let r = objub_again(p, params, presolved, u, x, secs, work);
    // `h`: かけ直さなければ、`3` で見つけた解と使った手間もなかったことにする
    if let (None, Some((clk, old))) = (&r, undo) {
        solver::START_SOL.with(|s| *s.borrow_mut() = old);
        objub::unuse(clk);
    }
    r
}

/// [`objub_problem`] の判定: 元の問題 `p` の目的の列に解 `x` の値 `u` を入れた問題を、かけ直すのが見合うなら返す
fn objub_again(p: &MipProblem, params: &MipParams, presolved: &Option<Presolved>, u: f64, x: Vec<f64>, secs: f64, work: f64) -> Option<(MipProblem, f64, Vec<f64>)> {
    if u > params.cutoff {
        return None;
    }
    objub::note(u);
    let mut q = p.clone();
    let mut moved = objub::put_kept(&mut q, u);
    if !moved && !objub::has('p') {
        return None;
    }
    // 縮みの見積もり: かけ直すのと同じ、元の問題で測る。waihi では、前処理の後の問題からでは大 M の行をまとめ直せず、縮みが見えない
    // (元の問題からなら 84204 行 → 7455 行、前処理の後の問題からでは非零の 2% だけ)
    let clk = objub::clock();
    let (te, ke) = (std::time::Instant::now(), crate::ticks::total_with_wait());
    let est = match presolved {
        Some(Presolved::Reduced { prob, .. }) => Some(objub::estimate(prob, p.clone(), Some(u))),
        _ => Some(objub::estimate(p, p.clone(), Some(u))),
    };
    // `q`: プロービングを飛ばした見積もりを、プロービング済みの問題と比べると縮みを小さく見るので、そのままで見合わないときは、同じ軽い前処理を
    // 解なしでかけた問題と比べ直す (そのままで見合えば、2 つ目は要らない)
    let est = est.map(|(f, c, r)| {
        if !objub::has('q') || !objub::has('k') || objub::lap_pays(f, work, crate::ticks::total_with_wait() - ke) {
            return (f, c, r);
        }
        let now = match presolved {
            Some(Presolved::Reduced { prob, .. }) => prob,
            _ => p,
        };
        // 比べ相手 (解なしの軽い前処理の後) の非零は元の問題より多くないと見て、元の問題と比べても見合わなければ、作らない
        // (turia は元の問題も前処理の後も 76 万非零で縮みは変わらないのに、作るのに 3 秒かかっていた)
        let most = 1.0 - (1.0 - f) * now.nnz as f64 / p.nnz.max(1) as f64;
        let light = if objub::lap_pays(most, work, crate::ticks::total_with_wait() - ke) {
            let base = objub::base_estimate(now, p);
            if base < 1.0 { f.max(1.0 - (1.0 - f) / (1.0 - base)) } else { f }
        } else {
            f
        };
        // 軽い段で見合わなければ、全部の列のプロービングも入れた見積もり。ただし、その手間が全体に比べて軽いと見込めるときだけ
        // (supportcase20 はプロービングで初めて非零の 95% が消えるが、その手間はないに等しい)
        if objub::lap_pays(light, work, crate::ticks::total_with_wait() - ke) || !objub::probe_cheap() {
            return (light, c, r);
        }
        let full = objub::with_probe(|| match presolved {
            Some(Presolved::Reduced { prob, .. }) => objub::estimate(prob, p.clone(), Some(u)),
            _ => objub::estimate(p, p.clone(), Some(u)),
        });
        if full.0 > light { full } else { (light, c, r) }
    });
    let te = te.elapsed().as_secs_f64();
    // `k`: これまでの手間 (前処理) と同じだけは後に続くと見て、減る分 (割合 f) がかけ直しの手間 (残る 1 − f) に見合うときだけ
    let go = !objub::has('k') || est.is_some_and(|(f, ..)| objub::lap_pays(f, work, crate::ticks::total_with_wait() - ke));
    if params.verbose {
        eprintln!(
            "MIP: OBJUB: solution {u:.10e} after the presolve ({secs:.2}s); estimated reduction {} (estimate {te:.3}s); {}",
            est.map_or("unknown".to_string(), |(f, c, r)| format!("{:.4} of the nonzeros ({c} columns fixed, {r} rows redundant)", f)),
            if go { "presolving again with the bound on the objective" } else { "not used" }
        );
    }
    // `p`: 見合うときだけ、決まる境界を元の問題で求めて写す (何も締まらなければかけ直さない)
    if go && objub::has('p') {
        moved |= objub::tighten(&mut q, u, params.verbose);
        if !moved {
            objub::unuse(clk);
            return None;
        }
    }
    if go {
        objub::worked();
    } else {
        objub::unuse(clk);
    }
    go.then_some((q, u, x))
}

/// 試作 `ENOMOTO_MIP_OBJUB`: 境界を入れた問題の結果 `r` に、手元の解 `(u, x)` を当てはめる (より良い解がなければ `x`。実行不能・最適なら
/// 「`u` より良い解はない」なので最適。下界は `u` まで)
fn objub_patch(p: &MipProblem, mut r: solver::MipResult, u: f64, x: Vec<f64>, params: &MipParams, dl: Option<std::time::Instant>) -> solver::MipResult {
    if let (Some(z), Some(y)) = (r.objective, &r.x) {
        if false_win(p, y, z, u, proof_tol((params.abs_gap, params.rel_gap), z), dl).is_some() {
            (r.x, r.objective) = (None, None);
            if r.status == MipStatus::Optimal {
                r.status = MipStatus::NotSolved;
            }
        }
    }
    if r.x.is_none() || r.objective.is_none_or(|z| z > u) {
        let best_kept = r.status == MipStatus::Optimal;
        (r.x, r.objective) = (Some(x), Some(u));
        if matches!(r.status, MipStatus::Infeasible | MipStatus::Optimal | MipStatus::InfeasibleOrUnbounded) {
            r.status = MipStatus::Optimal;
            if !(params.gap_given() && best_kept) {
                r.best_bound = u;
            }
        }
    }
    r.best_bound = r.best_bound.min(u);
    r
}

fn solve_problem_inner(p: &MipProblem, params: MipParams, use_presolve: bool) -> solver::MipResult {
    wc_mark("before the solve", params.submip);
    // `ENOMOTO_MIP_OBJCLQ` (2026-12-20 から既定) ([`objclq`]): 再スタートの後の求解では、打ち切り値でクリークを使う目的の伝播をかけ、覆いの行を
    // 「1 本以上」に締めて固定を入れてから前処理に渡す
    let objclq_q;
    let p = if objclq::on() && !params.submip && params.restarts > 0 && !compsplit::in_child() {
        match objclq::tighten(p, params.cutoff, params.verbose) {
            Some(q) => {
                objclq_q = q;
                &objclq_q
            }
            None => p,
        }
    } else {
        p
    };
    if objclq::on() && !params.submip && !params.sub_outer && !compsplit::in_child() {
        objclq::reset();
    }
    if outer_first(&params) {
        // 診断用 (`ENOMOTO_MIP_DEBUG_DUMP_INPUT=ファイル`、analysis/components_20261201): 前処理の前の問題を書き出す (列の番号は
        // `ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED` と同じ。前処理は列を消さずに固定するので、前と後の列をそのまま突き合わせられる)
        if let Some(f) = env_str!("ENOMOTO_MIP_DEBUG_DUMP_INPUT") {
            dump_mps(p, &f);
        }
        report_outer_components(p, 0, "before presolve");
        if !objub::AGAIN.with(|f| f.get()) {
            objub::reset();
        }
    }
    let start = RESTART_SOL.with(|s| s.borrow_mut().take());
    // 試作 `ENOMOTO_MIP_ALNS_HINT`: サブ MIP に渡された暫定解 (入れ子のサブ MIP に残さないよう、ここで取り出す)
    let hint = if params.submip { SUBMIP_HINT.with(|s| s.borrow_mut().take()) } else { None };
    if !params.submip {
        // 試作 `ENOMOTO_MIP_VBCLQ` の `e`: この求解の前処理で回したかの印を消す (前の求解の残りを持ち越さない)
        VBCLQ_E_RAN.with(|f| f.set(false));
        VBCLQ_E_NONE.with(|f| f.set(false));
    }
    let t_pre = std::time::Instant::now();
    // 試作 `ENOMOTO_MIP_FACTOR` ([`factor_step`]): 前処理の始めの手間 (前処理のほかの段の効率を測る)
    let tk_pre = crate::ticks::total();
    if !params.submip {
        NONLP0.with(|c| c.set(tk_pre - crate::ticks::lp_work()));
    }
    // [`premarg`] の `g`: 前処理の始めの手間 (窓のスレッドの手間を含む)
    let pm_pre0 = premarg::now();
    // 前処理の中で入れ子の求解 (畳み込みなど) が走っても、外側の記録を空に戻さない (まだ貯めていないときだけ始める)
    // 試作 `HYBRID` の `e` ([`sideflow`]): 1 スレッドの副の流れの時分けで、前処理の腕の当たりを前処理の効率で数える
    // `ENOMOTO_MIP_PREMARG` (既定 `rdg`) の `g` ([`premarg`]): 限界の効率で繰り返す段を打ち切る
    if (factor::mode().is_some() || hybrid::has('e') || premarg('g')) && !params.submip && params.restarts == 0 {
        premarg::start();
        premarg::set_base(p.nnz);
    }
    if !params.submip && (params.restarts == 0 || pretime::restart_on()) {
        pretime::start();
    }
    // 試作 `ENOMOTO_MIP_TPRE` ([`tpre`]): 並列の「仮の暫定値つき前処理」を 1 本のスレッドで始める (前処理の後で待って取り込む)
    // `t` (pt): 空いたスレッドで FJ・Local-MIP を前処理の間回し続ける (手間の門で再現する)
    let pt_job = (tpre::mode().is_some_and(|m| m.contains('t') || m.contains('T')) && outer_first(&params) && params.threads >= 2 && start.is_none())
        .then(|| tpre::pt_spawn(p, params.threads, 0x7E1E_5EED ^ params.seed));
    // `ENOMOTO_T_MIP_TPRE_MIN_NNZ` (既定 0): 非零がこれより少ない問題では TPRE (p・pl) を使わない (小さい問題は前処理がすぐ終わり、主が待つ分が目立つ。
    // PPL の計測で 10teams・misc07 など 1〜5 秒の問題が数倍遅かった)
    let tpre_big = p.rows.iter().map(|r| r.len()).sum::<usize>() as f64 >= tunable!("ENOMOTO_T_MIP_TPRE_MIN_NNZ", 0.0, f64);
    let tpre_job = (tpre_big && tpre::mode().is_some_and(|m| !m.contains('t') && !m.contains('T')) && outer_first(&params) && params.threads >= 2 && start.is_none()).then(|| {
        let q = p.clone();
        let safety = if params.time_limit.is_finite() { 0.25 * params.time_limit } else { 60.0 };
        let seed = 0x7E1E_5EED ^ params.seed;
        let stop: tpre::Stop = std::sync::Arc::new(std::sync::atomic::AtomicBool::new(false));
        let slot: tpre::SolSlot = std::sync::Arc::new(std::sync::Mutex::new(None));
        let (st2, sl2) = (stop.clone(), slot.clone());
        // `g`: 手間の門を付けて、主の手間で読む中身を決める (種ごとに再現)
        let gate = tpre::mode().is_some_and(|m| m.contains('g')).then(|| crate::ticks::Gate::new(0.0));
        if let Some(g) = gate.as_ref() {
            tpre::set_gated(g.clone(), slot.clone());
        }
        (std::thread::spawn(crate::mip::domain::own(move || {
            let _gg = gate.map(crate::ticks::install_gate);
            tpre::run(&q, safety, seed, st2, sl2)
        })), stop, slot)
    });
    // 試作 `ENOMOTO_MIP_PRECHAIN` ([`prechain`]): 最初の求解の前処理の途中で FJ・Local-MIP のスレッドを立てる用意をし、戻るときに止める
    struct Disarm(bool);
    impl Drop for Disarm {
        fn drop(&mut self) {
            if self.0 {
                // 試作 `ENOMOTO_MIP_PARLCG`・`ENOMOTO_MIP_PARHOLD`: 受け取られずに残った並列の LCG と根の区間を、連鎖を止める前に下ろす
                // (区間が残ると空きが 0 のままになる。analysis/parlcg_20261213 4 節)
                prelcg::par_abandon();
                fj::root_release_all();
                prechain::disarm();
            }
        }
    }
    // 成分に分けた子の求解 ([`compsplit`]) では立てない: 子は別のスレッドで根だけ解いて一時停止したまま戻らないことがあり、そのとき
    // `disarm` が走らず、連鎖のスレッドが期限 (時間の上限がなければ 2^30 秒) まで回り続けて溜まる (fuzz_components の PRELCG=A・4T で
    // 数百本になり止まった。analysis/clsimp_20261207 の 6 節)
    let _prechain = Disarm(outer_first(&params) && prechain::on());
    // 試作 `ENOMOTO_MIP_ROOTRESTART2`: 1 スレッドの決定的な時計の起点と時間の上限 ([`solver::rr2_arm`])
    if outer_first(&params) {
        // 上限は元の時間の上限 (`tl_base`)。`time_limit` はここまでにかかった壁時計の秒 (問題の組み立て、同型の行・列をまとめる段) を引いた残りで、
        // 手間の残り ([`solver::det1t_left`]) と、そこから決まる量 (根の発見法の枠・成分の基準) が 1 スレッドでも走りごとに変わっていた
        // (physiciansched6-2・uccase12、analysis/wallclock_20261225)。期限は今までどおり `time_limit` の壁時計で守る
        solver::rr2_arm(if params.tl_base.is_finite() { params.tl_base } else { params.time_limit });
    }
    if _prechain.0 {
        prechain::arm(params.threads, params.time_limit, params.frac_tl(), params.verbose, params.seed);
    }
    // 前処理の重い手順の期限 ([`presolve_stop`]): この求解の時間の上限。戻るときに前の値 (外側の求解のもの) に戻す
    struct RestoreDeadline(Option<std::time::Instant>);
    impl Drop for RestoreDeadline {
        fn drop(&mut self) {
            PRESOLVE_DEADLINE.with(|d| d.set(self.0));
        }
    }
    // `ENOMOTO_MIP_PRBEXT2` の `f` ([`prbext2`]): この求解の最初の `P` の印。戻るときに前の値 (外側の求解のもの) に戻す
    struct RestorePrbFirst(bool);
    impl Drop for RestorePrbFirst {
        fn drop(&mut self) {
            PRBEXT_P_DONE.with(|c| c.set(self.0));
        }
    }
    let _restore_prb = RestorePrbFirst(PRBEXT_P_DONE.with(|c| c.replace(false)));
    let _restore = RestoreDeadline(PRESOLVE_DEADLINE.with(|d| d.replace(params.deadline_from(t_pre))));
    if !params.submip && params.restarts == 0 {
        enum_adapt_reset();
    }
    // 診断 `ENOMOTO_MIP_SUBMEMO=sep`・`ENOMOTO_MIP_PRBSIMPLE_SUB` ([`SubPreGuard`]、既定では使わない。analysis/nodesep_20261222 の 5.20 節、roll3000)
    let _subpre = SubPreGuard::new(params.submip);
    // 時間上限は前処理・対称性の検出の時間も含める (分枝限定法の時計は `solver::solve` の開始から測るので、渡す前に引く)
    // (手間の時計で切るサブ MIP (`wall_end`) では、使った手間の秒を引く)
    let tk_pre = crate::ticks::total();
    let remaining = |params: MipParams| {
        let used = if params.wall_end.is_some() || (params.net && solver::det1t_nonet()) { (crate::ticks::total() - tk_pre) * 1e-9 } else { t_pre.elapsed().as_secs_f64() };
        MipParams { time_limit: (params.time_limit - used).max(0.0), ..params }
    };
    // 前処理の LP による固定 ([`lp_probe`]) は最初の求解だけ (サブ MIP・再スタートの後は使わない)
    // 試作 `ENOMOTO_MIP_VBCLQ` の `l` (analysis/scipgate_20261120): 前処理の LP による固定をしない (根の LP の前の vbounds の解と
    // pseudoobj の固定の後で、B&B の根の LP を小さく解くため。hypothyroid-k1 では LP probing が固定の前に根の LP を丸ごと解く)
    let lp_probe_secs = (env_str!("ENOMOTO_MIP_NO_LP_PROBE").is_none() && !solver::vbclq().is_some_and(|v| v.contains('l')) && !params.submip && params.restarts == 0)
        .then(|| if params.time_limit.is_finite() { tunable!("ENOMOTO_T_MIP_LP_PROBE_TIME_FRAC", 0.05, f64) * params.time_limit } else { 10.0 })
        // `ENOMOTO_MIP_PRESOLVE_WORK`: 打ち切りは LP の手間で決め ([`lp_probe`])、時間は安全網 (`ENOMOTO_T_MIP_PRESOLVE_WORK_LP_SECS` 秒、
        // 既定 30 秒。時間制限の半分まで) だけにする (時間制限で前処理の結果が変わらないように)
        .map(|s| if presolve_work() { tunable!("ENOMOTO_T_MIP_PRESOLVE_WORK_LP_SECS", 30.0, f64).min(if params.time_limit.is_finite() { 0.5 * params.time_limit } else { f64::INFINITY }) } else { s });
    let prev_rp = RESTART_PRESOLVE.with(|f| f.replace(params.restarts > 0));
    // `ENOMOTO_MIP_SUBMIP_HIGHS` の `p`: サブ MIP でも親と同じ前処理 (HiGHS の `solveSubMip` は親と同じ前処理の設定で解く)
    let pre_submip = params.submip && !submip_highs('p');
    FEAS_FJ_SOL.with(|s| *s.borrow_mut() = None);
    FEAS_FJ_EARLY.with(|c| {
        c.set((feas_fj_early_on() && lp_probe_secs.is_some() && !UNB_CHECK.with(|f| f.get())).then(|| {
            let cap = if params.time_limit.is_finite() { tunable!("ENOMOTO_T_MIP_FEAS_FJ_EARLY_FRAC", 0.1, f64) * params.time_limit } else { 10.0 };
            // `ENOMOTO_MIP_ZEROSIDE` の子: 本体が同じ探しを根の前にもう回しているので、上限を本体の枠 (`prechain` の `pre1t_fj` の式) にそろえる
            // (300 秒の 8 問で、この段で解が出たのは最初の 1 回で出る neos-1354092 だけ。ほかの 7 問は手間 30 秒を使い切って木が遅れた)
            let cap = if zeroside::child_on() { cap.min(prechain::pre1t_win(params.time_limit)) } else { cap };
            (params.threads.max(1), cap)
        }))
    });
    let prev_in_sub = PRESOLVE_IN_SUBMIP.with(|f| f.replace(params.submip));
    let prev_seed = PRESOLVE_SEED.with(|f| f.replace(Some(params.seed)));
    // 診断 `ENOMOTO_MIP_SYMREFL_PRE_DIAG` (analysis/symdyn_20261110.md): 前処理の前の問題で反転を含む対称性を数える (求解は変えない)
    if env_str!("ENOMOTO_MIP_SYMREFL_PRE_DIAG").is_some() && !params.submip && params.restarts == 0 {
        let t = std::time::Instant::now();
        let g = symdyn::detect_reflections(p, tunable!("ENOMOTO_T_MIP_SYMREFL_PRE_TIME", 5.0, f64), false);
        let cols: std::collections::BTreeSet<u32> = g.iter().flat_map(|s| s.moves.iter().filter(|m| m.2).map(|m| m.0)).collect();
        eprintln!("MIP: SYMREFL_PRE before presolve: {} reflection generators, {} reflected columns of {} ({:.2}s)", g.len(), cols.len(), p.n, t.elapsed().as_secs_f64());
        if env_str!("ENOMOTO_MIP_SYMREFL_PRE_DIAG").is_some_and(|v| v.contains('v')) {
            for (k, s) in g.iter().enumerate().take(4) {
                for &(v, b, r) in s.moves.iter().take(24) {
                    let (v, b) = (v as usize, b as usize);
                    eprintln!("MIP: SYMREFL_PRE gen {k}: col {v} -> {b}{} [{}, {}] int {} cost {} nnz {}", if r { " (reflected)" } else { "" }, p.col_lo[v], p.col_up[v], p.is_int[v], p.cost[v], p.cols[v].len());
                }
            }
        }
    }
    // 診断 `ENOMOTO_MIP_SYMPRE0_DIAG` (analysis/sympre0_20261111.md): 前処理の前 (DRCR の後) の問題で置換の対称性を数える (求解は変えない)
    if env_str!("ENOMOTO_MIP_SYMPRE0_DIAG").is_some() && !params.submip && params.restarts == 0 {
        sympre0::diag(p, "before");
    }
    // `ENOMOTO_MIP_CLRSYM` ([`clrsym::front`]、2026-12-12 から既定で入、`0`・`off` で切、analysis/clrsym_20261212): 前処理の一番前で色の組 (分割の行と組の入れ替えの対称性) を
    // 構造から見つけ、互いに衝突する分割の行を違う組に固定した問題 P' を、以後の求解の問題にする (P' の最適値は元と同じ、P' の解は元の解)
    let clr_fixed;
    let p = if clrsym::on() && use_presolve && outer_solve(&params) && !compsplit::in_child() {
        match clrsym::front(p, params.verbose) {
            Some(q) => {
                clr_fixed = q;
                &clr_fixed
            }
            None => p,
        }
    } else {
        p
    };
    // 試作 `ENOMOTO_MIP_HYBRID` の `e` ([`sideflow`]): 前処理と並べて、元の問題で FJ + Local-MIP の副の流れを回す (1 スレッドは時分け)
    let side = (use_presolve && outer_first(&params) && hybrid::has('e')).then(|| sideflow::SideFlow::start(p, &params)).flatten();
    // 試作 `ENOMOTO_MIP_PRELCG` ([`prelcg`]): 主の求解の最初の前処理の間だけ有効にする
    let _prelcg = prelcg::begin(use_presolve && outer_solve(&params) && (params.restarts == 0 || prelcg::restart_on()), params.threads, params.restarts);
    prelcg::note_original(p);
    // 試作 `ENOMOTO_MIP_DFPROBE`: 前の求解の呼び出しの記録を消す
    dfprobe::reset();
    // 主の求解の終わりに前処理の LCG の集計を 1 行出す ([`prelcg::Summary`])
    // 試作 `ENOMOTO_MIP_SCCEQ` ([`scceq`]): 最上段の求解の始めに状態 (学んだ節・手数の勘定) を消し、終わりに合計を出す
    if scceq::on() && outer_first(&params) {
        scceq::reset();
    }
    // 再スタートの持ち越し ([`carry`]): 最上段の求解の始めに空にし、木の問題が決まったら列の数を置く
    if outer_first(&params) && !compsplit::in_child() {
        carry::reset();
    }
    let _scceq_sum = scceq::Summary(params.verbose && outer_first(&params));
    // 試作 `ENOMOTO_MIP_EQLIT` ([`eqlit`]): 最上段の求解の始めに通算を消し、終わりに 1 行出す (印が立っていればログの設定によらず出す)
    if eqlit::on() && outer_first(&params) {
        eqlit::reset();
    }
    let _eqlit_sum = eqlit::Summary(outer_first(&params));
    let _prelcg_sum = prelcg::Summary(params.verbose && use_presolve && outer_first(&params));
    // 試作 `ENOMOTO_MIP_PRELCG` の `F` ([`prelcg::set_front_gens`]): 前処理の一番前で、元の問題の対称性を検出する (上限は前処理の終わりの検出と同じ)
    // 試作 `ENOMOTO_MIP_SYMKEEP` ([`symkeep`]): 同じ検出で元の群を置き、前処理の段ごとに数える
    if (prelcg::has('F') || symkeep::on()) && use_presolve && outer_first(&params) {
        let tc = tunable!("ENOMOTO_T_MIP_SYM_TIME", 0.3, f64);
        let (tc, wc, lc) = if presolve_work() {
            (tc * presolve_work_safe(), tunable!("ENOMOTO_T_MIP_PRESOLVE_WORK_SYM", 2.5e7, f64) as u64, tunable!("ENOMOTO_T_MIP_PRESOLVE_WORK_SYM_LOG", 1.3e8, f64) as u64)
        } else {
            (tc, u64::MAX, u64::MAX)
        };
        let tf = std::time::Instant::now();
        let (sym, _, cols) = sympre::detect_seeded(p, tc, tunable!("ENOMOTO_T_MIP_SYM_TRIES", 2000usize, usize), wc, lc, &[], None, &[], params.verbose);
        let mut gens = sym.map(|s| s.generators).unwrap_or_default();
        // 試作 `ENOMOTO_MIP_SYMKEEP` の `r` (ROWSYMH の段 1 の数え): 守る元の群を、目的を見ない行だけの群 G_row にする
        if symkeep::has('r') {
            let mut q = p.clone();
            q.cost.iter_mut().for_each(|c| *c = 0.0);
            gens = sympre::detect_seeded(&q, tc, tunable!("ENOMOTO_T_MIP_SYM_TRIES", 2000usize, usize), wc, lc, &[], None, &[], false).0.map(|s| s.generators).unwrap_or_default();
        }
        if symkeep::on() {
            symkeep::set_front(p.n, gens.clone(), tf.elapsed().as_secs_f64());
            symkeep::stage("original problem", p);
        }
        if prelcg::has('F') {
            prelcg::note_front_secs(tf.elapsed().as_secs_f64());
            prelcg::set_front_gens(gens, cols, params.verbose);
        }
    }
    // 試作 `ENOMOTO_MIP_ROWSYMH` の診断 `d` ([`rowsym::front`]): 元の問題の G と行だけの群 G_row を検出して形を出す (道筋は変えない)
    if rowsym::diag() && use_presolve && outer_first(&params) {
        let tc = tunable!("ENOMOTO_T_MIP_SYM_TIME", 0.3, f64);
        let caps = if presolve_work() {
            (tunable!("ENOMOTO_T_MIP_PRESOLVE_WORK_SYM", 2.5e7, f64) as u64, tunable!("ENOMOTO_T_MIP_PRESOLVE_WORK_SYM_LOG", 1.3e8, f64) as u64)
        } else {
            (u64::MAX, u64::MAX)
        };
        rowsym::front(p, if presolve_work() { tc * presolve_work_safe() } else { tc }, caps);
    }
    // 試作 `ENOMOTO_MIP_LIFTSPP=c`: 前の求解などの残りを捨ててから前処理を回す
    let _ = liftspp::take_raw();
    let presolved = if use_presolve {
        // 試作 `ENOMOTO_MIP_FMELIM` は外側の最初の解きの最初の前処理の呼び出しだけで回す (再スタートでは回さない、analysis/fmelim_20261211 の 6 節)
        crate::presolve::set_fmelim_allowed(outer_first(&params));
        let r = match side.as_ref().filter(|s| s.time_shared()) {
            Some(s) => crate::cancel::with_yield(s.hook(), || presolve_mip(p, params.verbose, pre_submip, lp_probe_secs)),
            None => presolve_mip(p, params.verbose, pre_submip, lp_probe_secs),
        };
        crate::presolve::set_fmelim_allowed(false);
        r
    } else {
        None
    };
    // 試作 `ENOMOTO_MIP_PRECHAIN` の `L` ([`prechain::presolve_retry`]): 前処理の LP による固定が打ち切り値で問題を絞り、前処理が実行不能で
    // 終わったか、打ち切り値を出した暫定解が前処理の後の問題で実行可能でなければ、打ち切り値を使わずに前処理をやり直す
    // 試作 `ENOMOTO_MIP_LIFTSPP=c` の持ち上げた行は、使う前処理 (やり直したならやり直しの方) で作ったものだけを取る
    let mut lift_raw = liftspp::take_raw();
    let presolved = match &presolved {
        Some(Presolved::Infeasible) if prechain::presolve_retry(None) => {
            let r = presolve_mip(p, params.verbose, pre_submip, lp_probe_secs);
            lift_raw = liftspp::take_raw();
            r
        }
        Some(Presolved::Reduced { prob, .. }) if prechain::presolve_retry(Some(prob)) => {
            let r = presolve_mip(p, params.verbose, pre_submip, lp_probe_secs);
            lift_raw = liftspp::take_raw();
            r
        }
        _ => presolved,
    };
    // 試作 `ENOMOTO_MIP_ZEROCOL` ([`zerocol`]、既定は切): LP の実行可能領域でいつも境界にある整数列を固定し、前処理をもう一巡する (外側の最初の求解だけ)
    let mut zerocol_ran = None;
    let presolved = if use_presolve && zerocol::mode().is_some_and(|v| !v.contains('r')) && outer_first(&params) && !params.submip && !compsplit::in_child() {
        let r = zerocol::after_presolve(p, presolved, &params, &mut zerocol_ran);
        let l = liftspp::take_raw();
        if !l.is_empty() {
            lift_raw = l;
        }
        r
    } else {
        presolved
    };
    let params = MipParams { zerocol_ran, ..params };
    // PRELCG の印は前処理 (やり直しを含む) の間だけ
    // 印は前処理の間だけ (求解・再スタートの前処理では回さない。落とし忘れると再スタートの前処理で、最初の前処理の始めからの手間を
    // 1 回の予算にして回していた: mzzv42z・swath1)
    drop(_prelcg);
    // 副の流れの解 (元の空間) を、開始解がなければ開始解にする。TPRE の解と同じ扱い (下の `tpre_start`): 前処理の後の問題で実行不能なら
    // FJ で直し、直せなくても元の問題の解として打ち切り値と予備の答えにする (`tpre_orig`)
    // 前処理の中の VB01 の解 (`VBCLQ_E_SOL`、下で開始解の席が空なら使う) の方が良ければ、副の流れの解は使わない (splice1k1 では
    // VB01 の −121 を副の流れの 0 が締め出していた、README 17 節)
    // (値は VB01 が前処理の途中の問題で測ったもの [`VBCLQ_E_Z`]。点を元の問題の目的で測り直すと値が合わず、splice1k1 の種 3 で VB01 の −121 を
    // 副の流れの −3 が締め出していた、README 21 節)
    let vb_z = VBCLQ_E_SOL.with(|s| s.borrow().as_ref().is_some_and(|x| x.len() == p.n)).then(|| VBCLQ_E_Z.with(|c| c.get()));
    let (start, side_start) = match side.and_then(|s| s.finish(p)) {
        // 診断 `ENOMOTO_MIP_SIDE_NOSTART`: 副の流れの解を開始解にしない (開始解の有無で木の進み方を比べる用、README 24 節)
        Some(x) if start.is_none() && vb_z.is_none_or(|vz| p.objective(&x) < vz) && env_str!("ENOMOTO_MIP_SIDE_NOSTART").is_none() => (Some(x), true),
        _ => (start, false),
    };
    // `e` のためだけに始めた前処理の記録を片付ける (`FACTOR` なら後で `factor_step` が使って片付ける)
    if hybrid::has('e') && factor::mode().is_none() && !params.submip && params.restarts == 0 {
        premarg::reset();
    }
    wc_mark("presolve", params.submip);
    pretime::mark("presolve_mip");
    // 診断 `ENOMOTO_MIP_DEBUG_PRESOLVE_COLS=ファイル` (CLQPRB、analysis/clqprb_20261112.md): 最初の前処理の後の列ごとに
    // (番号, 下限, 上限, 残った行の非零の数) を書く。前処理は列の番号を保つので、HiGHS の前処理で消えた列と突き合わせられる
    if let (Some(_), Some(Presolved::Reduced { prob, .. })) = (env_str!("ENOMOTO_MIP_DEBUG_INTCENSUS"), &presolved) {
        if !params.submip && params.restarts == 0 {
            int_census(prob, &prob.col_lo, &prob.col_up, None, "b_probing");
        }
    }
    if let (Some(_), Some(Presolved::Reduced { prob, .. })) = (env_str!("ENOMOTO_MIP_DEBUG_CLQACT"), &presolved) {
        if !params.submip && params.restarts == 0 {
            clqact_census(prob, "b_probing");
        }
    }
    if let (Some(_), Some(Presolved::Reduced { prob, .. })) = (env_str!("ENOMOTO_MIP_DEBUG_CLQTAB"), &presolved) {
        if !params.submip && params.restarts == 0 {
            clqtab_census(prob, "b_probing");
        }
    }
    if let (Some(path), Some(Presolved::Reduced { prob, .. })) = (env_str!("ENOMOTO_MIP_DEBUG_PRESOLVE_COLS"), &presolved) {
        if !params.submip && params.restarts == 0 && prob.n == p.n {
            use std::io::Write;
            if let Ok(mut f) = std::fs::File::create(path) {
                for j in 0..prob.n {
                    let _ = writeln!(f, "{j}\t{}\t{}\t{}", prob.col_lo[j], prob.col_up[j], prob.cols[j].len());
                }
            }
        }
    }
    PRESOLVE_IN_SUBMIP.with(|f| f.set(prev_in_sub));
    PRESOLVE_SEED.with(|f| f.set(prev_seed));
    FEAS_FJ_EARLY.with(|c| c.set(None));
    RESTART_PRESOLVE.with(|f| f.set(prev_rp));
    // 前処理の最後の疎化 (`ENOMOTO_MIP_SPARSIFY_LATE`、2026-11-18〜12-12) は片付けた。疎化はプロービングの前に [`proprow`] の `s` (既定) が行う
    // (後ろの疎化は `s` の後ではどの問題でも書き換える行が 0 本だった。analysis/worse_dual_20261211 の 12 節、analysis/proprow_20261212)
    // `ENOMOTO_MIP_DUALEQ` ([`dualeq`]、2026-11-28 から既定 `1`。`=0`・`off` で使わない。analysis/presolve2_20261111.md・
    // analysis/dualeq2_20261127): 前処理の最後に、双対の議論で不等式行を
    // 等式にし ([`dual_row_equalities`])、等式にした行があれば前処理をもう一度かける (2 項等式の消去が `y_b = 1 - y_a` などを代入する)。
    // 前処理の後の問題でかけるのは、冗長な行が消え双対の固定が済んだ後で錠を数えるため。最適解の集合を狭めるだけなので後処理は要らない
    let presolved = match presolved {
        Some(Presolved::Reduced { prob, postsolve, scaling })
            if dualeq().is_some_and(|v| v != "early") && !params.submip && params.restarts == 0 && scaling.d.iter().all(|&d| d == 1.0) && !late_skip(&params) =>
        {
            let free_cols = |q: &MipProblem| (0..q.n).filter(|&j| q.col_lo[j] < q.col_up[j]).count();
            let MipProblem { col_lo, col_up, cost, offset, sense_sign, is_int, rows, mut row_lo, mut row_up, cols, .. } = prob.clone();
            let t0 = std::time::Instant::now();
            let (k, kcs) = dual_row_equalities(&rows, &mut row_lo, &mut row_up, &cols, &cost, &is_int, &col_lo, &col_up);
            // 等式にした行のうち、固定でない列が 2 本の行 (2 項等式の消去が列を代入で消せる行) の数
            let k2 = (0..rows.len())
                .filter(|&i| row_lo[i] == row_up[i] && prob.row_lo[i] != prob.row_up[i] && rows[i].iter().filter(|e| col_lo[e.0] < col_up[e.0]).count() == 2)
                .count();
            if params.verbose {
                eprintln!("MIP: presolve: DUALEQ made {k} rows equations ({k2} with two columns) (late, {:.2}s)", t0.elapsed().as_secs_f64());
                if let Some(v) = dualeq_cs() {
                    eprintln!("MIP: presolve: DUALEQ_CS={v}: {kcs} rows by costed continuous column singletons{}", if v == "n" { " (counted only)" } else { "" });
                }
            }
            // 2 列の行が 1 本もなければかけ直さない (`ENOMOTO_T_MIP_DUALEQ_NEED2=0` で数を見ない)。ns1116954 は 741 行を等式にしても
            // かけ直しが何も減らさず、かけ直し (プロービングを含む約 3 秒) の分だけ遅くなっていた
            let need2 = tunable!("ENOMOTO_T_MIP_DUALEQ_NEED2", 1usize, usize) != 0;
            // 列シングルトンによる行 (`ENOMOTO_MIP_DUALEQ_CS`、既定 `1`) は、かけ直しの列シングルトンの代入が列を消すのでかけ直す
            let kcs_used = if dualeq_cs() == Some("n") { 0 } else { kcs };
            if k == 0 || (need2 && k2 == 0 && kcs_used == 0) {
                Some(Presolved::Reduced { prob, postsolve, scaling })
            } else {
                let q = MipProblem::from_rows(col_lo, col_up, cost, offset, sense_sign, is_int, rows, row_lo, row_up);
                // 診断用 (`ENOMOTO_MIP_DEBUG_DUMP_DUALEQ=<接頭辞>`): 等式にする前 (`<接頭辞>_pre.mps`) と後 (`<接頭辞>_eq.mps`) の問題を書き出す
                if let Some(f) = env_str!("ENOMOTO_MIP_DEBUG_DUMP_DUALEQ") {
                    dump_mps(&prob, &format!("{f}_pre.mps"));
                    dump_mps(&q, &format!("{f}_eq.mps"));
                }
                match presolve_mip(&q, params.verbose, pre_submip, None) {
                    Some(Presolved::Infeasible) => Some(Presolved::Infeasible),
                    // かけ直しで行か固定でない列が減ったときだけ使う。減らなければ等式にする前の問題に戻す (等式は縮約の
                    // きっかけとしてだけ意味があり、縮まないまま等式を残すと LP の基底の引き継ぎを失い遅くなる: ns1116954 は 741 行を
                    // 等式にしても何も減らず、60 秒の回で 3〜6 秒 -> 26〜51 秒、メモリ 359 -> 2340 MB)
                    // `ENOMOTO_T_MIP_DUALEQ_MINRED` = f (試作、既定 0 = 見ない。analysis/dualeq2_20261113.md): 減った行の割合と固定でない列の
                    // 割合の大きい方が f 未満なら使わない。binkar10_1 は 822 行のうち 1 行 (C792 + C2147 ≥ 1 を等式にして連続列 1 本を代入) だけで、
                    // 等式の問題は既定でもノードが約 1.7 倍になる (カットのループの回り方は原因ではない)
                    Some(Presolved::Reduced { prob: prob2, postsolve: post2, scaling: sc2 })
                        if sc2.d.iter().all(|&d| d == 1.0) && (prob2.m < prob.m || free_cols(&prob2) < free_cols(&prob)) && {
                            let f = tunable!("ENOMOTO_T_MIP_DUALEQ_MINRED", 0.0, f64);
                            let (fc, fc2) = (free_cols(&prob), free_cols(&prob2));
                            let red = ((prob.m - prob2.m.min(prob.m)) as f64 / prob.m.max(1) as f64).max((fc - fc2.min(fc)) as f64 / fc.max(1) as f64);
                            if params.verbose {
                                eprintln!("MIP: presolve: DUALEQ: presolve again: rows {} -> {}, free columns {fc} -> {fc2} (reduction {red:.4}, min {f})", prob.m, prob2.m);
                            }
                            red >= f
                        } =>
                    {
                        let mut postsolve = postsolve;
                        postsolve.extend(post2);
                        Some(Presolved::Reduced { prob: prob2, postsolve, scaling })
                    }
                    _ => {
                        if params.verbose {
                            eprintln!("MIP: presolve: DUALEQ: presolve again reduced nothing, the equations are not used");
                        }
                        Some(Presolved::Reduced { prob, postsolve, scaling })
                    }
                }
            }
        }
        other => other,
    };
    // `ENOMOTO_MIP_HNFPRE` (既定 `full`、`=bounds` で根の上下限だけ、`=0` で使わない): 整数列だけの等式の Hermite 標準形 ([`hnf`])
    let presolved = match presolved {
        Some(Presolved::Reduced { prob, postsolve, scaling }) if (hnf::mode().is_some() || hnfsubst::on()) && !params.submip && !late_skip(&params) => {
            let _pt = pretime::guard("hnfpre");
            // `ENOMOTO_MIP_TICKFILL` の `p` (既定は切): 前の問題の非零の数
            crate::ticks::pre_add(crate::ticks::PX_HNF, prob.nnz as u64);
            hnf_presolve(prob, postsolve, scaling, pre_submip)
        }
        other => other,
    };
    // 試作 `ENOMOTO_MIP_HNFSUBST` (既定では使わない): 合同式の出た一般整数列を x_j = r_j + g_j y_j に置き換える ([`hnf_subst`])。
    // `hnf_subst_map` は置き換えの一覧 (暫定解を前処理後の空間に写すのに使う。空なら置き換えなし)
    let (presolved, hnf_subst_map) = match presolved {
        Some(Presolved::Reduced { prob, postsolve, scaling }) if hnfsubst::on() && !params.submip => hnf_subst(prob, postsolve, scaling, pre_submip),
        other => (other, Vec::new()),
    };
    // 利用者向けのログ (サブ MIP の前処理は出さない)
    if !params.submip {
        let free = |q: &MipProblem| (0..q.n).filter(|&j| q.col_lo[j] < q.col_up[j]).count();
        match &presolved {
            Some(Presolved::Reduced { prob, .. }) => {
                user_log!("Presolve: {} rows, {} columns -> {} rows, {} columns ({:.2}s)", p.m, free(p), prob.m, free(prob), t_pre.elapsed().as_secs_f64())
            }
            Some(Presolved::Infeasible) => {
                PRESOLVE_INFEAS.with(|f| f.set(f.get().max(1)));
                user_log!("Presolve: the problem is infeasible ({:.2}s)", t_pre.elapsed().as_secs_f64())
            }
            None => {}
        }
    }
    // 前処理は列の番号を保ち、列の尺度 d を掛ける (x = d x')。前処理後の空間に移して実行可能なら渡す
    // (代入で消えた列などで合わなければ渡さない)
    // `ENOMOTO_MIP_RESTART_REF` (試作): 再スタート前の暫定解 (元の行を満たす) から前処理の前後の目的値のずれを求めておき、
    // 再スタート後の求解が暫定解なしで終わっても下界を報告する
    let mut ref_shift: Option<f64> = None;
    // `ENOMOTO_MIP_TPRE`: 並列の仮の暫定値つき前処理の終わりを待ち、一番良い解を開始解に、`b` なら T 以下の解があったときに P_T の伝播の境界を持ち込む
    let mut presolved = presolved;
    let mut tpre_start = side_start;
    let start = match pt_job {
        Some(job) => {
            let tw = std::time::Instant::now();
            let (w, b) = job.finish(p);
            eprintln!(
                "MIP: TPRE pt: granted {:.3e} work, best {} ; waited {:.2}s at {:.2}s",
                w,
                match &b { Some((z, _, t)) => format!("{z:.10e} (thread {t})"), None => "none".into() },
                tw.elapsed().as_secs_f64(),
                t_pre.elapsed().as_secs_f64()
            );
            match (start, b) {
                (None, Some((_, x, _))) => {
                    tpre_start = true;
                    Some(x)
                }
                (s, _) => s,
            }
        }
        None => start,
    };
    let start = match tpre_job {
        // 前処理で早めの FJ が実行可能性問題の解を見つけ木に入らない道 (ns1116954) では待たない (結果は捨てる)
        Some((_, stop, _)) if FEAS_FJ_SOL.with(|s| s.borrow().is_some()) => {
            stop.store(true, std::sync::atomic::Ordering::Relaxed);
            tpre::clear_pending();
            start
        }
        // `g`: 主の手間まで許して門で止まるのを待ち、その時点の箱の解を開始解にする。以後は根と木の受け取る点で同じように読む
        Some((_, stop, _)) if tpre::mode().is_some_and(|m| m.contains('g')) => {
            let d = match &presolved {
                Some(Presolved::Reduced { scaling, .. }) => scaling.d.clone(),
                _ => vec![1.0; p.n],
            };
            let tw = std::time::Instant::now();
            let x = tpre::gated_take_orig();
            tpre::gated_set_d(d);
            eprintln!("MIP: TPRE g: at the end of the presolve: solution {} (waited {:.2}s at {:.2}s)", x.as_ref().map_or("none".to_string(), |x| format!("{:.10e}", p.objective(x))), tw.elapsed().as_secs_f64(), t_pre.elapsed().as_secs_f64());
            let _ = stop;
            match (start, x) {
                (None, Some(x)) => {
                    tpre_start = true;
                    Some(x)
                }
                (s, _) => s,
            }
        }
        // 既定は待たない (親の方針): 前処理の終わりでスレッドが終わっていなければ、主は待たずに根へ進み、スレッドは回し続ける。
        // 途中の解は箱に置かれ、主が根と木の決まった所 (`poll_lmip_thread`) で、その時点で出来上がっていれば受け取る (再現しない)。
        // `w` なら終わりを待つ (種ごとに再現するが、小さい問題で主が待つ分が目立つ: PPL で 1〜5 秒の問題が数倍遅かった)
        Some((h, stop, slot)) if !h.is_finished() && !tpre::mode().is_some_and(|m| m.contains('w')) => {
            let d = match &presolved {
                Some(Presolved::Reduced { scaling, .. }) => scaling.d.clone(),
                _ => vec![1.0; p.n],
            };
            eprintln!("MIP: TPRE: not finished at the end of the presolve ({:.2}s); the root takes its solution when ready", t_pre.elapsed().as_secs_f64());
            tpre::set_pending(slot, d, stop);
            start
        }
        Some((h, _, _)) => {
            let tw = std::time::Instant::now();
            let out = h.join().ok();
            let wait = tw.elapsed().as_secs_f64();
            let mut applied = 0usize;
            if let (Some(o), Some(Presolved::Reduced { prob, scaling, .. })) = (out.as_ref(), presolved.as_mut()) {
                if o.below_t && tpre::mode().is_some_and(|m| m.contains('b')) && prob.n == p.n && o.lo.len() == p.n {
                    for j in 0..prob.n {
                        let dj = scaling.d[j];
                        if !(dj > 0.0) || !(prob.col_lo[j] < prob.col_up[j]) {
                            continue;
                        }
                        let (mut lo, mut up) = (o.lo[j] / dj, o.up[j] / dj);
                        if prob.is_int[j] {
                            lo = (lo - 1e-6).ceil();
                            up = (up + 1e-6).floor();
                        }
                        let mut changed = false;
                        if lo > prob.col_lo[j] + 1e-9 {
                            prob.col_lo[j] = lo.min(prob.col_up[j]);
                            changed = true;
                        }
                        if up < prob.col_up[j] - 1e-9 {
                            prob.col_up[j] = up.max(prob.col_lo[j]);
                            changed = true;
                        }
                        applied += changed as usize;
                    }
                }
            }
            if let Some(o) = out.as_ref() {
                eprintln!(
                    "MIP: TPRE: L {:?} (PDLP {} iterations, {:.2}s), U {:?} ({:.2}s), T {:?}, P_T propagation: {} tightened, {} fixed, infeasible {} ({:.2}s), FJ in P_T found {} ({:.2}s), best {:.10e}; applied {applied} bounds; waited {wait:.2}s at {:.2}s",
                    o.l, o.l_iters, o.secs[0], o.u, o.secs[1], o.t, o.n_tight, o.n_fix, o.infeasible_t, o.secs[2], o.below_t, o.secs[3], o.x_z, t_pre.elapsed().as_secs_f64()
                );
            }
            tpre_start = start.is_none() && out.as_ref().is_some_and(|o| o.x.is_some());
            start.or(out.and_then(|o| o.x))
        }
        None => start,
    };
    // `ENOMOTO_MIP_TPRE` (p・pl・pt) の解: 前処理後の問題で直せなくても捨てない (下の `tpre_orig`)
    let tpre_x_orig = if tpre_start { start.clone() } else { None };
    // 試作 `ENOMOTO_MIP_VBCLQ` の `e`: 前処理の中で VB01 が見つけた解 (列の番号は前処理の前と同じ) を開始解にする (前処理後の問題で
    // 実行可能なときだけ使われる。下の確かめ)
    let vbclq_x = VBCLQ_E_SOL.with(|s| s.borrow_mut().take()).filter(|x| start.is_none() && x.len() == p.n);
    // 前処理後の問題で実行不能 (前処理の双対の簡約・対称性の固定などで外れる) でも捨てない: 元の問題の空間に戻せれば (前処理の
    // 後処理の手順を当てた点か、そのままの点が元の問題で実行可能なら) TPRE の解と同じく外側の答えの候補と打ち切り値にする (`tpre_orig`)
    let tpre_x_orig = tpre_x_orig.or_else(|| {
        let x = vbclq_x.as_ref()?;
        let via_post = match &presolved {
            Some(Presolved::Reduced { postsolve, scaling, .. }) => {
                let mut y = x.clone();
                for step in postsolve.iter().rev() {
                    step.apply(&mut y);
                }
                Some(crate::presolve::scaling::unscale_x(scaling, &y))
            }
            _ => None,
        };
        via_post.filter(|y| p.is_feasible(y, 1e-6)).or_else(|| Some(x.clone()).filter(|y| p.is_feasible(y, 1e-6)))
    });
    let start = match vbclq_x {
        Some(x) => Some(x),
        None => start,
    };
    // 試作 `ENOMOTO_MIP_ALNS_HINT`: 暫定解を前処理の後の空間に写す (前処理は列の番号を保ち x = d x'。開始解と同じ写し方)。
    // 実行可能かは問わない (FJ2 の出発点にするだけで、解として受け入れるのは FJ2 が見つけた点)
    match (&presolved, hint) {
        (Some(Presolved::Reduced { prob, scaling, .. }), Some(x)) if x.len() == prob.n => {
            let mut xr: Vec<f64> = x.iter().zip(&scaling.d).map(|(v, d)| v / d).collect();
            hnfsubst::forward(&hnf_subst_map, &mut xr);
            solver::FJ_HINT.with(|s| *s.borrow_mut() = Some(xr));
        }
        (None, Some(x)) if x.len() == p.n => solver::FJ_HINT.with(|s| *s.borrow_mut() = Some(x)),
        _ => {}
    }
    match (&presolved, start) {
        (Some(Presolved::Reduced { prob, scaling, .. }), Some(x)) if x.len() == prob.n => {
            let mut xr: Vec<f64> = x.iter().zip(&scaling.d).map(|(v, d)| v / d).collect();
            hnfsubst::forward(&hnf_subst_map, &mut xr);
            if params.restarts > 0 && restart_ref_for(p) {
                ref_shift = Some(p.objective(&x) - prob.objective(&xr));
            }
            // `ENOMOTO_MIP_TPRE`: 元の問題の解が前処理後の問題で実行不能 (前処理の双対の固定などで外れる) なら、その点から前処理後の問題で
            // FJ を 1 回回して直す (手間は非零の数で決まる)
            let xr = if tpre_start && !prob.is_feasible(&xr, 1e-6) {
                let safety = if params.time_limit.is_finite() { 0.05 * params.time_limit } else { 10.0 };
                // 診断 `ENOMOTO_MIP_TPRE_NOREPAIR`: 直さない (直せなかった道 (`tpre_orig`) の確かめ用)
                let fixed = if env_str!("ENOMOTO_MIP_TPRE_NOREPAIR").is_some() { None } else { fj::fj2_search_from(prob, &prob.col_lo, &prob.col_up, Some(&xr), safety, 0x7E1E_5EED, None).filter(|y| prob.is_feasible(y, 1e-6)) };
                eprintln!("MIP: TPRE: the start solution is not feasible in the presolved problem; FJ from it in the presolved problem {}", match &fixed { Some(y) => format!("found {:.10e}", prob.objective(y)), None => "found nothing".into() });
                fixed.unwrap_or(xr)
            } else {
                xr
            };
            // 診断 `ENOMOTO_MIP_TPRE_FORCE_ORIG`: TPRE の解を開始解にせず、いつも外側の答えの候補と打ち切り値にする (`tpre_orig` の fuzz 用)
            let force_orig = tpre_start && env_str!("ENOMOTO_MIP_TPRE_FORCE_ORIG").is_some();
            if prob.is_feasible(&xr, 1e-6) && !force_orig {
                solver::START_SOL.with(|s| *s.borrow_mut() = Some(xr));
            } else {
                // `ENOMOTO_MIP_RESTART_REF` (試作、既定では使わない): 再スタート前の暫定解が再スタート後の問題で実行不能
                // (打ち切り値による固定で外れる) なら、暫定解にはせず RINS の参照解として渡す
                let as_ref = params.restarts > 0 && restart_ref_for(p);
                // 診断 `ENOMOTO_MIP_RSTINC_DIAG` (analysis/restartinc_20261222): 前処理の後の問題のどこで外れたか (境界・整数性・行) を出す
                if env_str!("ENOMOTO_MIP_RSTINC_DIAG").is_some() {
                    rstinc_diag(prob, &xr, params.cutoff, "presolved");
                }
                if as_ref {
                    solver::REF_SOL.with(|s| *s.borrow_mut() = Some(xr));
                }
                if params.verbose || env_str!("ENOMOTO_MIP_START_FILE").is_some() {
                    eprintln!("MIP: the start solution is not feasible in the presolved problem; dropped{}", if as_ref { " (kept as the RINS reference)" } else { "" });
                }
            }
        }
        (None, Some(x)) if x.len() == p.n => solver::START_SOL.with(|s| *s.borrow_mut() = Some(x)),
        _ => {}
    }
    // 試作 `ENOMOTO_MIP_PRELCG` ([`prelcg`]): 前処理の中の LCG が見つけた解 (前処理の途中の問題の列。前処理は列の番号を保つ) を、
    // 前処理の後の問題で固定の列を固定の値にして、実行可能なら開始解にする (ほかに開始解がないときだけ)。
    // 取り出すのは主の求解だけ (前処理の中の VB01 などの sub-MIP・成分の子が取ると、主の前処理の LCG が暫定解を失い、打ち切り値に
    // 頼る節の溜めのまま打ち切り値なしで次の回を探す: mzzv42z)
    let prelcg_sol = if outer_solve(&params) { prelcg::take_solution() } else { None };
    if let (Some(Presolved::Reduced { prob, .. }), Some(mut x)) = (&presolved, prelcg_sol) {
        if x.len() == prob.n && hnf_subst_map.is_empty() && solver::START_SOL.with(|s| s.borrow().is_none()) {
            for j in 0..prob.n {
                if prob.col_lo[j] >= prob.col_up[j] {
                    x[j] = prob.col_lo[j];
                }
            }
            let ok = prob.is_feasible(&x, 1e-6);
            if params.verbose {
                eprintln!("MIP: PRELCG: the solution found in the presolve is {} in the presolved problem", if ok { "feasible (the start solution)" } else { "not feasible (dropped)" });
            }
            prelcg::set_solution_accepted(ok);
            if ok {
                solver::START_SOL.with(|s| *s.borrow_mut() = Some(x));
            }
        }
    }
    // 試作 `ENOMOTO_MIP_PRELCG` の `Z` ([`prelcg::stash_for_restart`]): 再スタートの後の前処理に持ち込む学んだ節を置く (列の置き換えがないときだけ)
    if let Some(Presolved::Reduced { prob, .. }) = &presolved {
        if hnf_subst_map.is_empty() {
            prelcg::stash_for_restart(prob, use_presolve && outer_solve(&params) && (params.restarts == 0 || prelcg::restart_on()));
        }
    }
    // 試作 `ENOMOTO_MIP_PRECHAIN` の `L` ([`prechain::take_presolve_solution`]): 前処理の中で知った最良の解 (1 スレッドの短い FJ の解など) を、
    // 同じく固定の列をそろえて実行可能なら開始解にする (ほかに開始解がないときだけ)
    // 打ち切り値で絞った前処理をそのまま使うとき (`prechain::must_start`) は、ほかの開始解の方が悪ければ置き換える (暫定解の値より良い解だけを
    // 残した問題なので、暫定解かそれより良い解を木に持たせないと、許容誤差の内の点しか残らないとき答えを失う)
    // 前処理の中で知った解が開始解より良いのに前処理の後の問題で実行可能でない (後の前処理の双対の固定などで外れる) ときは捨てず、元の問題の
    // 空間に戻して外側の答えの候補と打ち切り値にする (下の `tpre_orig`。neos-4532248-waihi 1T: PRECHAIN L の FJ + Local-MIP が 7 秒で 102.2 を
    // 見つけたが、後の前処理で外れて捨てられ、前処理の LCG の 643.2 が開始解になり、600 秒で 628.2 を返していた。analysis/lockfill_20261213 7 節)
    let mut prechain_orig: Option<Vec<f64>> = None;
    // `ENOMOTO_MIP_PRE1T_INFFIRST=p`・`po` (2026-12-20 から既定、今の既定は `po`、[`prechain::pre1t_at_presolve_end`]): 1 スレッドの FJ を前処理の後に回す
    if let Some(Presolved::Reduced { prob, .. }) = &presolved {
        if hnf_subst_map.is_empty() && outer_solve(&params) {
            prechain::pre1t_at_presolve_end(prob);
        }
    }
    if let (Some(Presolved::Reduced { prob, .. }), Some(mut x)) = (&presolved, prechain::take_presolve_solution()) {
        // ほかの開始解 (前処理の LCG の解など) より良ければ置き換える (どちらも前処理の後の問題で実行可能なものだけを開始解にする)。
        // 前は打ち切り値で絞った前処理 (`prechain::must_start`) のときだけ置き換えていた
        let replace = |s: &Option<Vec<f64>>| match s {
            None => true,
            Some(y) => y.len() != prob.n || prob.objective(y) > prob.objective(&x) + 1e-9 * prob.objective(&x).abs().max(1.0),
        };

        if x.len() == prob.n && hnf_subst_map.is_empty() && solver::START_SOL.with(|s| replace(&s.borrow())) {
            for j in 0..prob.n {
                if prob.col_lo[j] >= prob.col_up[j] {
                    x[j] = prob.col_lo[j];
                }
            }
            let ok = prob.is_feasible(&x, 1e-6);
            if ok {
                solver::START_SOL.with(|s| *s.borrow_mut() = Some(x));
            }
            if params.verbose {
                eprintln!("MIP: PRECHAIN L: the best solution known in the presolve is {} in the presolved problem", if ok { "feasible (the start solution)" } else { "not feasible (dropped)" });
            }
        }
    }
    // 前処理の中で見つけた解のうち見つけた問題での値が一番良いもの ([`prechain::take_orig_best`]) を、元の問題の空間に戻す
    // (後処理の手順を当てた点か、そのままの点が元の問題で実行可能なら)。開始解より良いときだけ下の `tpre_orig` で使う
    // 取り出すのは主の求解だけ (前処理の中の VB01 などのサブ MIP が取ると、主の解を失う。[`prelcg::take_solution`] と同じ)
    #[cfg(test)]
    if outer_solve(&params) {
        std::thread::sleep(ORIG_BEST_DELAY.with(|d| d.get()));
    }
    let orig_best = if outer_solve(&params) { prechain::take_orig_best() } else { None };
    // 前処理の中で (打ち切り値より良い) 解を見つけていたか。見つけていれば問題は実行可能なので、「実行不能」で終わる答えは信じない:
    // 前処理の丸めが解を切ったか、その解を打ち切り値に使って「それより良い解はない」と示しただけのどちらか。どの出口 (PRELCG の回・`P` の
    // プロービング・PARLCG・前処理のかけ直し・Hermite 標準形) から来ても、前処理なしで解き直す (analysis/infeas_20261224 の「不具合 (b)」:
    // 前処理の LCG が最適解を見つけた後のかけ直しが実行不能で終わり、解ごと捨てて実行不能と答えていた)
    let pre_sol_seen = orig_best.as_ref().is_some_and(|(z, _)| *z < params.cutoff);
    if pre_sol_seen && matches!(presolved, Some(Presolved::Infeasible)) {
        if params.verbose {
            eprintln!("MIP: the presolve ended infeasible although it had found a solution; solving without presolve");
        }
        presolved = None;
        if let Some((_, x)) = orig_best.as_ref().filter(|(_, x)| x.len() == p.n && p.is_feasible(x, 1e-6)) {
            solver::START_SOL.with(|s| *s.borrow_mut() = Some(x.clone()));
        }
    }
    if let (Some(Presolved::Reduced { postsolve, scaling, .. }), Some((z, raw))) = (&presolved, orig_best) {
        if raw.len() == p.n && hnf_subst_map.is_empty() {
            let mut y = raw.clone();
            for step in postsolve.iter().rev() {
                step.apply(&mut y);
            }
            let y = crate::presolve::scaling::unscale_x(scaling, &y);
            prechain_orig = Some(y).filter(|y| p.is_feasible(y, 1e-6)).or_else(|| Some(raw).filter(|y| p.is_feasible(y, 1e-6)));
            if params.verbose {
                eprintln!("MIP: PRECHAIN L: the best solution found in the presolve ({z:.10e} where found) is {} in the original problem", if prechain_orig.is_some() { "feasible" } else { "not feasible" });
            }
        }
    }
    // `ENOMOTO_MIP_PENTIER` の `p` (既定。[`pentier::pre_fj`]): 元の問題で罰金の列を費用の大きい段から下限に固定して FJ を回す。見つけた解は、前処理の後の
    // 問題に写して実行可能なら開始解、そうでなければ下の `tpre_orig` の候補にする
    if outer_first(&params) && pentier::pre_on() && hnf_subst_map.is_empty() {
        let known = |q: &MipProblem| solver::START_SOL.with(|s| s.borrow().as_ref().filter(|y| y.len() == q.n).map(|y| q.objective(y)));
        let z0 = match &presolved {
            Some(Presolved::Reduced { prob, .. }) => known(prob),
            _ => known(p),
        };
        let z = [z0, prechain_orig.as_ref().map(|x| p.objective(x))].into_iter().flatten().fold(params.cutoff, f64::min);
        let left = PRESOLVE_DEADLINE.with(|d| d.get()).map_or(f64::INFINITY, |d| d.saturating_duration_since(std::time::Instant::now()).as_secs_f64());
        if let Some(y) = pentier::pre_fj(p, z, left, params.seed, params.verbose) {
            let mapped = match &presolved {
                Some(Presolved::Reduced { prob, scaling, .. }) if prob.n == p.n => {
                    let x: Vec<f64> = (0..p.n).map(|j| if prob.col_lo[j] >= prob.col_up[j] { prob.col_lo[j] } else { y[j] / scaling.d[j] }).collect();
                    Some(x).filter(|x| prob.is_feasible(x, 1e-6))
                }
                _ => Some(y.clone()),
            };
            if params.verbose && crate::diag_on() {
                eprintln!("MIP: PENTIER P: the solution {:.10e} is {} in the presolved problem", p.objective(&y), if mapped.is_some() { "feasible (the start solution)" } else { "not feasible" });
            }
            if mapped.is_some() {
                solver::START_SOL.with(|s| *s.borrow_mut() = mapped);
            }
            prechain_orig = Some(y);
        }
    }
    // `ENOMOTO_MIP_TPRE`: 元の問題で実行可能な解 x_orig が前処理後の問題で直せなかったら、外側で答えの候補として持ち、その目的値 U を
    // 前処理後の問題の打ち切り値にする。前処理の双対の簡約は最適解を少なくとも 1 つ残し、前処理後の問題の目的値は元の問題と同じ
    // (定数項を含む。前処理は列の番号を保ち x = d x' の尺度だけ) なので、U 以上を刈っても最適解は失わない。木が U より良い解を
    // 見つけなければ x_orig を返し、「U より良い解はない」で終われば最適として返す (対称性の側の `orig_only` と同じ考え)
    // 打ち切り値 (利用者の `ENOMOTO_MIP_CUTOFF`、サブ MIP なら親の暫定解) 以上の解は予備の答えにしない: 木の打ち切り値は小さい方の打ち切り値に
    // なるので、木が示せるのは「打ち切り値より良い解はない」だけで、x_orig の値 u との間は調べていない。それでも予備の答えにすると、木が
    // 実行不能で終わったとき u を「最適」と返していた (analysis/ti6_20261124: traininstance6 で打ち切り値 28290.03 に対し VB01 の 41160 を
    // 返し、下の [`patch_user_cutoff`] の再現 (misc07・打ち切り値 1000) と同じ形)
    // 前処理の中で知った解 (`prechain_orig`) は、開始解がないか、開始解より良いときに使う (前処理の後の問題の目的値は元の問題と同じ)
    let start_z = match &presolved {
        Some(Presolved::Reduced { prob, .. }) => solver::START_SOL.with(|s| s.borrow().as_ref().filter(|y| y.len() == prob.n).map(|y| prob.objective(y))),
        _ => None,
    };
    let prechain_orig = prechain_orig.filter(|x| x.len() == p.n && p.is_feasible(x, 1e-6) && start_z.is_none_or(|z| p.objective(x) < z - 1e-9 * z.abs().max(1.0)));
    let tpre_orig: Option<(f64, Vec<f64>)> = tpre_x_orig
        .filter(|x| x.len() == p.n && p.is_feasible(x, 1e-6) && solver::START_SOL.with(|s| s.borrow().is_none()))
        .or(prechain_orig)
        // 前処理なしの慎重な解き直しでは、許容のすき間を使って良く見えている値を打ち切り値にしない: 整数の組を固定した LP を解いた点に替える
        // (替えないと、木は「その値より良い解はない」しか示せず、最後の研磨で値が上がって「結論なし」になる。fuzz_smallcoef 種 9313285・9315651)
        .and_then(|x| if !use_presolve && !params.submip && domain::careful(tunable!("ENOMOTO_T_MIP_TPRE_NOPRE", 1usize, usize).min(1)) { repair_postsolved(p, &x, remaining(params)) } else { Some(x) })
        .map(|x| (p.objective(&x), x))
        .filter(|(u, _)| !(*u >= params.cutoff - 1e-9 * params.cutoff.abs().max(1.0)));
    let params = match &tpre_orig {
        Some((u, _)) => {
            if params.verbose {
                eprintln!("MIP: TPRE: keeping the solution {u:.10e} of the original problem as the cutoff and the fallback answer");
            }
            MipParams { cutoff: params.cutoff.min(*u), ..params }
        }
        None => params,
    };
    // 結果に x_orig を当てはめる (木の解が U より悪いかなければ x_orig。実行不能・最適 (= U より良い解はない) なら最適、下界は U 以下に)
    // 木から戻ったときに偽の勝ちでないと確かめた点 (同じ点の研磨の LP を `tpre_patch` でもう一度解かない。答えは同じ)
    let win_ok: std::cell::RefCell<Option<Vec<f64>>> = std::cell::RefCell::new(None);
    let tpre_patch = |mut r: solver::MipResult| -> solver::MipResult {
        if let Some((u, x)) = tpre_orig.as_ref() {
            // 前処理なしの解き直しでも、木が元の行を破る点を許容の内として受け取ることがある: 偽の値の勝ちなら捨て、証明も信じない
            if let (false, Some(z), Some(y)) = (params.submip, r.objective, &r.x) {
                if win_ok.borrow().as_ref() != Some(y) && false_win(p, y, z, *u, proof_tol((params.abs_gap, params.rel_gap), z), chk_dl(remaining(params).time_limit)).is_some() {
                    (r.x, r.objective) = (None, None);
                    if r.status == MipStatus::Optimal {
                        r.status = MipStatus::NotSolved;
                    }
                }
            }
            if r.objective.is_none_or(|z| z > *u + 1e-9 * u.abs().max(1.0)) || r.x.is_none() {
                let best_kept = r.status == MipStatus::Optimal;
                r.x = Some(x.clone());
                r.objective = Some(*u);
                if matches!(r.status, MipStatus::Infeasible | MipStatus::Optimal | MipStatus::InfeasibleOrUnbounded) {
                    r.status = MipStatus::Optimal;
                    // 最適 (打ち切り値 U の下でギャップで閉じた) なら下界は木の値のまま。下で U に抑える
                    if !(params.gap_given() && best_kept) {
                        r.best_bound = *u;
                    }
                }
            }
            r.best_bound = r.best_bound.min(*u);
        }
        r
    };
    // 診断 `ENOMOTO_MIP_DEBUG_ESTLEAK`: 前処理の終わりに見積もりを空回しし、手間の時計だけ戻す。見積もりが状態を残さなければ、1 スレッドの道筋は空回しなしと同じ
    if use_presolve && outer_first(&params) && !objub::AGAIN.with(|f| f.get()) && env_str!("ENOMOTO_MIP_DEBUG_ESTLEAK").is_some() {
        let q = match &presolved {
            Some(Presolved::Reduced { prob, .. }) => prob,
            _ => p,
        };
        objub::estimate_dry(p, q, params.verbose);
    }
    // 試作 `ENOMOTO_MIP_OBJUB` の `a`・`k` ([`objub`]): 知っている一番良い解の値を目的の列の境界に入れて、前処理からやり直す
    if objub::pre_on() && use_presolve && outer_first(&params) && (!objub::AGAIN.with(|f| f.get()) || (objub::has('3') && hnf_subst_map.is_empty())) && !UNB_CHECK.with(|f| f.get()) {
        if let Some((q, u, x)) = objub_problem(p, &params, &presolved, tpre_orig.as_ref(), hnf_subst_map.is_empty(), (t_pre.elapsed().as_secs_f64(), remaining(params).time_limit), crate::ticks::total() - tk_pre) {
            // 診断 `ENOMOTO_MIP_FORMSTAGE` の `R`: 解の値を入れる前の、最初の前処理の後の大きさを縮みの基準にする
            if formstage::at('R') {
                let b = match &presolved {
                    Some(Presolved::Reduced { prob, .. }) => prob,
                    _ => p,
                };
                formstage::presolved((0..b.n).filter(|&j| b.col_lo[j] < b.col_up[j]).count());
            }
            drop(presolved);
            drop(_prechain);
            solver::START_SOL.with(|s| *s.borrow_mut() = None);
            solver::REF_SOL.with(|s| *s.borrow_mut() = None);
            RESTART_SOL.with(|s| *s.borrow_mut() = Some(x.clone()));
            objub::AGAIN.with(|f| f.set(true));
            let r = solve_problem_inner(&q, remaining(MipParams { cutoff: params.cutoff.min(u), ..params }), true);
            objub::AGAIN.with(|f| f.set(false));
            return objub_patch(p, r, u, x, &params, chk_dl(remaining(params).time_limit));
        }
    }
    // 再スタート前のカット: 前処理は列の番号を保ち x = d x' と尺度を変えるので係数に d を掛ける。前処理で新たに
    // 固定された (消された・代入された) 列を含むカットは捨てる (代入された列の値は前処理後の境界からは分からない)
    // 試作 `ENOMOTO_MIP_MCFCARRY`: 持ち越した根の網の行を、カットと同じく後処理の手順を代入して前処理後の問題の列へ写す
    // (`lo <= c x <= up` は `c x = c' x' − r0` (r0 は `c x <= 0` を写した右辺) なので `lo + r0 <= c' x' <= up + r0`)
    if let Some(mut carry) = RESTART_MCF.with(|c| c.borrow_mut().take()) {
        if let Some(Presolved::Reduced { prob, scaling, postsolve }) = &presolved {
            if prob.n == p.n && carry.mapped.is_none() {
                let mapped = carry
                    .rows
                    .iter()
                    .map(|(&r, (c, lo, up))| (r, map_restart_row(c, 0.0, p, prob, postsolve, &scaling.d).map(|(c2, r0)| (c2, lo + r0, up + r0))))
                    .collect();
                carry.mapped = Some(mapped);
                RESTART_MCF.with(|c| *c.borrow_mut() = Some(carry));
            }
        }
    }
    // 試作 `ENOMOTO_MIP_LIFTSPP=c`: 前処理の中で溜めた持ち上げた行を、後処理の手順の代入で前処理の後の列へ写す (写せないもの・項が残らない
    // ものは捨てる)。後の前処理 (DUALEQ のかけ直しなど) が溜めた分は捨てる
    let _ = liftspp::take_raw();
    if !lift_raw.is_empty() && !params.submip {
        let n0 = lift_raw.len();
        let mapped: Vec<(Vec<(usize, f64)>, f64)> = match &presolved {
            Some(Presolved::Reduced { prob, scaling, postsolve }) if prob.n == p.n && hnf_subst_map.is_empty() => {
                lift_raw.iter().filter_map(|(c, r)| map_restart_cut_subst(c, *r, p, prob, postsolve, &scaling.d)).collect()
            }
            None => std::mem::take(&mut lift_raw),
            _ => Vec::new(),
        };
        if params.verbose {
            eprintln!("MIP: LIFTSPP c: {} of {n0} lifted rows mapped to the presolved columns", mapped.len());
        }
        liftspp::POOL.with(|s| *s.borrow_mut() = Some(mapped));
    }
    let cuts = RESTART_CUTS.with(|s| s.borrow_mut().take());
    match (&presolved, cuts) {
        // 捨てずに後処理の手順を代入して写す (`ENOMOTO_MIP_NO_RESTART_CUTS_SUBST` で使わない) ([`map_restart_cut_subst`])
        (Some(Presolved::Reduced { prob, scaling, postsolve }), Some(cuts)) if prob.n == p.n && restart_cuts_subst() => {
            let n0 = cuts.len();
            let pairs: Vec<(usize, (Vec<(usize, f64)>, f64))> = cuts.iter().enumerate().filter_map(|(i, (c, r))| map_restart_cut_subst(c, *r, p, prob, postsolve, &scaling.d).map(|m| (i, m))).collect();
            // 診断用 (`ENOMOTO_MIP_DEBUG_RESTART_CUT_USE`): 写したカットの確かめ。前処理後の暫定解 x' での写したカットの余裕と、
            // 後処理で戻した解での元のカットの余裕は (代入が線形なので) 一致するはず
            if env_str!("ENOMOTO_MIP_DEBUG_RESTART_CUT_USE").is_some() {
                if let Some(xr) = solver::START_SOL.with(|s| s.borrow().clone()) {
                    let mut x = xr.clone();
                    for step in postsolve.iter().rev() {
                        step.apply(&mut x);
                    }
                    let x = crate::presolve::scaling::unscale_x(scaling, &x);
                    let (mut maxdiff, mut viol) = (0.0f64, 0usize);
                    for (i, (m, mr)) in &pairs {
                        let (c, r) = &cuts[*i];
                        let s0 = r - c.iter().map(|&(j, v)| v * x[j]).sum::<f64>();
                        let s1 = mr - m.iter().map(|&(j, v)| v * xr[j]).sum::<f64>();
                        maxdiff = maxdiff.max((s0 - s1).abs() / (1.0 + r.abs()));
                        viol += (s1 < -1e-6 * (1.0 + mr.abs())) as usize;
                    }
                    eprintln!("RESTART_CUT_USE: substitution check at the start solution: max slack difference {maxdiff:.3e}, mapped cuts violated {viol} of {}", pairs.len());
                }
            }
            let mapped: Vec<(Vec<(usize, f64)>, f64)> = pairs.into_iter().map(|(_, m)| m).collect();
            if params.verbose {
                let old = cuts.iter().filter(|(c, _)| c.iter().all(|&(j, _)| j < p.n && (p.col_lo[j] == p.col_up[j] || prob.col_lo[j] < prob.col_up[j]))).count();
                eprintln!("MIP: restart cuts mapped through the presolve by substitution: {} of {n0} kept (without substitution {old})", mapped.len());
            }
            RESTART_CUTS.with(|s| *s.borrow_mut() = Some(mapped));
        }
        // 代入で写さないとき (`ENOMOTO_MIP_NO_RESTART_CUTS_SUBST`)
        // 前処理で新たに固定された列を含むカットは捨てる。(試作だった `ENOMOTO_MIP_RESTART_CUTS_FIXED` (後処理が値を書き換えない固定列を
        // 含むカットは残す) は、代入で写す方がその範囲を全部含む (p200x1188c で 43/65 本 対 全部) ので消した)
        (Some(Presolved::Reduced { prob, scaling, postsolve }), Some(cuts)) if prob.n == p.n && hnf_subst_map.is_empty() => {
            // 併合で残した列は値の意味が変わるので、含むカットは捨てる
            let merged: crate::fixhash::HashSet<usize> = if mergemap() { crate::presolve::merged_kept(postsolve).into_iter().collect() } else { Default::default() };
            let keep_col = |j: usize| (p.col_lo[j] == p.col_up[j] || prob.col_lo[j] < prob.col_up[j]) && !merged.contains(&j);
            let mapped: Vec<(Vec<(usize, f64)>, f64)> = cuts
                .into_iter()
                .filter(|(c, _)| c.iter().all(|&(j, _)| j < p.n && keep_col(j)))
                .map(|(c, r)| (c.into_iter().map(|(j, v)| (j, v * scaling.d[j])).collect(), r))
                .collect();
            RESTART_CUTS.with(|s| *s.borrow_mut() = Some(mapped));
        }
        (None, Some(cuts)) => RESTART_CUTS.with(|s| *s.borrow_mut() = Some(cuts)),
        _ => {}
    }
    // `ENOMOTO_MIP_ORBHIDE` (既定で使う。`=0` で前の形): 再スタートの前処理が代入・併合などで消した列を、持ち越したオービトープに記す
    // ([`symmetry::hide_eliminated`])。消した列の境界は仮の値で、そのまま読むと正しい解を切る (analysis/packalns_20261225 の bp59)
    if params.restarts > 0 && (!params.submip || subb::sub_tables()) && env_def!("ENOMOTO_MIP_ORBHIDE", "1").is_some() {
        if let (Some(Presolved::Reduced { prob, scaling, postsolve }), Some(orbs)) = (&presolved, ORBITOPES.with(|t| t.borrow().clone())) {
            if prob.n == p.n {
                if let Some((o, hit)) = symmetry::hide_eliminated(&orbs, p, postsolve, &scaling.d) {
                    if params.verbose {
                        eprintln!("MIP: symmetry: ORBHIDE: {hit} columns of the orbitopes eliminated by the presolve after the restart");
                    }
                    ORBITOPES.with(|t| *t.borrow_mut() = Some(std::rc::Rc::new(o)));
                }
            }
        }
    }
    // 試作 `ENOMOTO_MIP_LCG1` の `k`: 再スタートで持ち越すリテラルの衝突を前処理の後の列へ写す。前処理は列の番号を保ち、尺度 d を掛ける
    // (x = d x') ので、前処理の後も自由な列の文字は値を d で割る (d <= 0、整数列で d != 1 なら捨てる)。前処理の前から固定されていた列の
    // 文字は固定の値で判定し、前処理で新たに固定・消去された列 (別の列で置き換えられたものを含む) の文字を持つ衝突は捨てる。
    // 写した後、前処理の後の境界でいつも成り立つ文字は外し、成り立たない文字を持つ衝突は捨てる
    if RESTART_LITS.with(|s| s.borrow().is_some()) || carrydiag::pending() {
        let (n0, n1) = match &presolved {
            Some(Presolved::Reduced { prob, scaling, postsolve }) if prob.n == p.n && hnf_subst_map.is_empty() => {
                // 後処理の段に出る列 (代入・平行列の併合の両方の列・強制列・スラック列) は値の決まり方が変わる (併合で残した列は 2 列の和の意味になる)。
                // その列の文字を持つ衝突は捨てる (前は併合で残した列を見ていなかった)
                let mut moved = vec![false; p.n];
                for st in postsolve {
                    for j in st.cols() {
                        if j < p.n {
                            moved[j] = true;
                        }
                    }
                }
                map_restart_lits(|j, u, v| {
                if j >= p.n {
                    return Err(());
                }
                if p.col_lo[j] == p.col_up[j] {
                    return lit_vs_bounds(p.col_lo[j], p.col_up[j], p.is_int[j], u, v).map(|_| None);
                }
                if !(prob.col_lo[j] < prob.col_up[j]) || moved[j] {
                    return Err(());
                }
                let d = scaling.d.get(j).copied().unwrap_or(1.0);
                if !(d > 0.0) || (prob.is_int[j] && d != 1.0) {
                    return Err(());
                }
                let v = v / d;
                if lit_vs_bounds(prob.col_lo[j], prob.col_up[j], prob.is_int[j], u, v)? { Ok(None) } else { Ok(Some((j, u, v))) }
                })
            }
            None => map_restart_lits(|j, u, v| {
                if j >= p.n {
                    return Err(());
                }
                if lit_vs_bounds(p.col_lo[j], p.col_up[j], p.is_int[j], u, v)? { Ok(None) } else { Ok(Some((j, u, v))) }
            }),
            _ => {
                carrydiag::drop_pending();
                let n0 = RESTART_LITS.with(|s| s.borrow_mut().take().map_or(0, |c| c.len()));
                (n0, 0)
            }
        };
        if params.verbose {
            eprintln!("MIP: LCG1 k: literal conflicts carried through the presolve: {n1} of {n0}");
        }
    }
    // `ENOMOTO_MIP_RESTART_PC`: 再スタート前の pseudocost を前処理の後の列へ写す (列の番号は同じ。前処理で消えた・固定された列の観測は捨てる)
    if let Some(mut pc) = RESTART_PC.with(|s| s.borrow_mut().take()) {
        let mapped = match &presolved {
            Some(Presolved::Reduced { prob, scaling, .. }) if prob.n == p.n && pc.len() == p.n => {
                let keep: Vec<bool> = (0..p.n).map(|j| prob.col_lo[j] < prob.col_up[j]).collect();
                // `ENOMOTO_MIP_HNFSUBST`: 置き換えた列は y の 1 刻みが x の g 刻み
                let mut d = scaling.d.clone();
                for s in &hnf_subst_map {
                    d[s.j] *= s.g;
                }
                pc.remap_for_restart(&keep, &d);
                Some(pc)
            }
            None if pc.len() == p.n => {
                let keep: Vec<bool> = (0..p.n).map(|j| p.col_lo[j] < p.col_up[j]).collect();
                pc.remap_for_restart(&keep, &[]);
                Some(pc)
            }
            _ => None,
        };
        RESTART_PC.with(|s| *s.borrow_mut() = mapped);
    }
    match presolved {
        Some(Presolved::Infeasible) => {
            if outer_first(&params) {
                diag_predump(None, "infeasible", t_pre.elapsed().as_secs_f64(), crate::ticks::total() - tk_pre, false);
            }
            // 診断用 (`ENOMOTO_MIP_DEBUG_DUMP_SUBINF=接頭辞`): 前処理で実行不能になったサブ MIP を前処理の前の形で `接頭辞_番号.mps` に書く
            // (本当に実行不能かを別のソルバーで確かめる。analysis/primalgap_20261121/)
            if let Some(f) = env_str!("ENOMOTO_MIP_DEBUG_DUMP_SUBINF").filter(|_| params.submip) {
                static CNT: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);
                let f = format!("{f}_{}.mps", CNT.fetch_add(1, std::sync::atomic::Ordering::Relaxed));
                dump_mps(p, &f);
                eprintln!("MIP: DUMP_SUBINF: the sub-MIP infeasible by presolve written to {f}");
            }
            solver::START_SOL.with(|s| *s.borrow_mut() = None);
            solver::REF_SOL.with(|s| *s.borrow_mut() = None);
            RESTART_CUTS.with(|s| *s.borrow_mut() = None);
            RESTART_LITS.with(|s| *s.borrow_mut() = None);
            solver::MipResult { status: MipStatus::Infeasible, x: None, objective: None, best_bound: f64::INFINITY, nodes: 0, lp_iterations: 0 }
        }
        Some(Presolved::Reduced { mut prob, mut postsolve, scaling }) => {
            // (子の中のサブ MIP の前処理は別の問題なので受け取らない)
            if sumcut::lossless() && !params.submip && heuristics::SUBMIP_DEPTH.with(|d| d.get()) == 0 {
                sumcut::child_scale(&scaling.d);
            }
            // [`premarg`] の `p`: 外側の最初の求解 (成分に分けた子でもない) の前処理の記録だけを FJ のスレッドに渡す ([`premarg_handoff`])
            PM_HANDOFF_OK.with(|f| f.set(outer_first(&params) && use_presolve && scaling.d.iter().all(|&d| d == 1.0)));
            if outer_solve(&params) {
                report_outer_components(&prob, params.restarts, &format!("after presolve ({:.2} s)", t_pre.elapsed().as_secs_f64()));
            }
            if params.submip && debug_submip_components() && heuristics::SUBMIP_DEPTH.with(|d| d.get()) == 1 {
                report_submip_components(&prob, "after presolve");
            }
            if crate::fj_p3_force() {
                let k = dual_bound_tightening(&mut prob);
                if params.verbose {
                    eprintln!("MIP: presolve: tightened {k} continuous column bounds by dual arguments");
                }
            }
            // 診断 `ENOMOTO_MIP_DEBUG_IMPLINTCOUNT` (src/mip/implint_tu.rs): 暗黙の整数の数を判定ごとに数える。`=stop` なら終える
            if let Some(v) = env_str!("ENOMOTO_MIP_DEBUG_IMPLINTCOUNT").filter(|_| !params.submip && params.restarts == 0) {
                implint_tu::debug_count(&prob, v == "stop");
            }
            // 診断 `ENOMOTO_MIP_TUBR_COUNT` (src/mip/tubr.rs、analysis/tubr_20261112.md): 分枝しなくてよい整数列 I' を数える。`=stop` なら終える
            if let Some(v) = env_str!("ENOMOTO_MIP_TUBR_COUNT").filter(|_| !params.submip && params.restarts == 0) {
                tubr::debug_count(&prob, v == "stop");
            }
            // 診断 `ENOMOTO_MIP_REFLSYM_COUNT` (src/mip/reflsym.rs、analysis/reflsym_20261112.md): 反転を含む対称性を数える。値に `stop` があれば
            // 数えた後に終える (再スタートの後も数えるなら値に `r`)
            if let Some(v) = env_str!("ENOMOTO_MIP_REFLSYM_COUNT").filter(|v| !params.submip && (params.restarts == 0 || v.contains('r'))) {
                reflsym::debug_count(&prob, &if params.restarts == 0 { "presolved".to_string() } else { format!("restart {}", params.restarts) });
                if v.contains("stop") {
                    std::process::exit(0);
                }
            }
            if let Some(f) = env_str!("ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED").filter(|_| !params.submip && params.restarts == 0) {
                dump_mps(&prob, &f);
            }
            // `ENOMOTO_MIP_FEAS_FJ_EARLY`: 前処理の中の早めの FJ が解を見つけていれば、クリーク行の拡張・対称性・木を飛ばす
            let early = FEAS_FJ_SOL.with(|s| s.borrow_mut().take()).filter(|x| x.len() == prob.n && prob.is_feasible(x, 1e-6));
            let early_sol = early.is_some();
            let prob = if early_sol { prob } else if env_str!("ENOMOTO_MIP_NO_CLIQUE_EXTEND").is_none() && (!params.submip || env_str!("ENOMOTO_MIP_CLIQUE_EXTEND_SUBMIP").is_some() || submip_highs('p')) { extend_clique_rows(prob, params.verbose) } else { prob };
            // 試作 `ENOMOTO_MIP_OBJUB` の `m`: 前処理の間だけ持った目的の行を外す
            let prob = if outer_solve(&params) { objub::drop_row(prob, params.cutoff, params.verbose) } else { prob };
            // `ENOMOTO_MIP_ROWCLEAN` (2026-11-28 に既定化、`=0`・`off` で切る。analysis/presize240_20261127 の 7・8 節): 列の境界だけで両辺が満たされる行 (全部の列が固定された行を含む) を落とす
            // サブ MIP では使わない (presize240 の 8 節: noswot はサブ MIP で行を落とすと RINS などの道筋が変わり、種 2・3 で 15 -> 30 秒)
            let prob = if rowclean_on() && !early_sol && !params.submip && !late_skip(&params) { drop_redundant_rows(prob, params.verbose) } else { prob };
            // 試作 `ENOMOTO_MIP_FACTOR` (既定オフ、analysis/factor_20261202、[`factor`]): 共通部分のくくり出し。既定の置き場所は ROWCLEAN の後・構造の検出の前
            let factor_ok = !early_sol && !params.submip && params.restarts == 0 && hnf_subst_map.is_empty();
            let prob = match factor::mode() {
                Some(m) if factor_ok && !m.contains('q') => factor_step(prob, m, params.verbose, p.nnz, tk_pre),
                _ => prob,
            };
            // 試作 `ENOMOTO_MIP_INTBIN` の `x`・`y` (既定オフ、[`intbin`]): 範囲の狭い整数列を値ごとの 0-1 列で書く (FACTOR と同じ場所・同じ条件)
            let prob = match intbin::mode() {
                Some(m) if factor_ok => intbin_step(prob, m, params.verbose),
                _ => prob,
            };
            // 試作 `ENOMOTO_MIP_FORMUP` の置き換える手 (既定オフ、[`formup`]): FACTOR と同じ場所・同じ条件
            let prob = if factor_ok {
                formup::presolve_step(prob, params.verbose, |f| [&solver::START_SOL, &solver::REF_SOL, &solver::DEBUG_SOL].into_iter().for_each(|s| s.with(|t| t.borrow_mut().as_mut().into_iter().for_each(f))))
            } else {
                prob
            };
            // 診断 `ENOMOTO_MIP_DIAG_GRPACT` ([`grpact::census`]): 前処理の後の問題で、組ごとの活動量で新しく締まる分を数える。値が `stop` なら数えて終える
            if let Some(v) = env_str!("ENOMOTO_MIP_DIAG_GRPACT").filter(|v| !v.starts_with("sol:") && !params.submip && params.restarts == 0 && !compsplit::in_child()) {
                grpact::census(&prob);
                if v == "stop" {
                    std::process::exit(0);
                }
            }
            // 診断用: クリーク行の拡張の後の問題 (`ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED2=ファイル`)
            // 成分分解の子の問題 ([`compsplit::in_child`]) では書かない: 子が外側の問題の書き出しを上書きしていた (seymour1、analysis/lpstrong_20261218)
            if let Some(f) = env_str!("ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED2").filter(|_| !params.submip && params.restarts == 0 && !compsplit::in_child()) {
                dump_mps(&prob, &f);
                // `ENOMOTO_MIP_DEBUG_STOP_PRESOLVED=2`: ここ (対称性の行・成分分解の前) で終える (analysis/presolcut_20261228)
                if env_str!("ENOMOTO_MIP_DEBUG_STOP_PRESOLVED") == Some("2") {
                    eprintln!("MIP: stopped after the presolve (ENOMOTO_MIP_DEBUG_STOP_PRESOLVED=2, {:.3}s, offset {})", t_pre.elapsed().as_secs_f64(), prob.offset);
                    std::process::exit(0);
                }
            }
            // `ENOMOTO_MIP_SMS` の `p` (既定、[`sms`]、analysis/deep_murg_20261203): 単一機械スケジューリングの位置の行を足す (検出されなければ何もしない)
            // 根の再スタートの後の求解では足さない: 前の求解で足した行は再スタートの問題に残っていて、再スタートの後の前処理で形が変わる
            // (係数の強化など) ので、同じ行と分からずに重ねて足していた (timtab1)
            // `ENOMOTO_MIP_SMSRESTART` (2026-12-20 から既定) ([`sms::restart_on`]): 最初の求解で機械が 0 台なら、再スタートの後の問題で検出をやり直す
            let sms_redo = sms::sms_has('p') && !params.submip && params.restarts > 0 && sms::restart_on() && !compsplit::in_child() && sms::none_found(params.chain_id);
            if sms::sms_has('p') && !params.submip && params.restarts > 0 && !sms_redo && params.verbose {
                eprintln!("MIP: SMS: skipped after the restart (the position rows of the earlier solve are carried over)");
            }
            let prob = if sms::sms_has('p') && !params.submip && (params.restarts == 0 || sms_redo) {
                let mut q = prob;
                let mc = sms::detect(&q);
                let k = sms::add_pos_rows(&mut q, &mc);
                if !compsplit::in_child() {
                    sms::note_found(params.chain_id, mc.len(), params.restarts == 0);
                }
                if params.verbose {
                    eprintln!(
                        "MIP: SMS: {} machines ({} jobs), {k} position rows added{}",
                        mc.len(),
                        mc.iter().map(|m| m.s.len()).sum::<usize>(),
                        if sms_redo { format!(" (SMSRESTART: after restart {})", params.restarts) } else { String::new() }
                    );
                }
                q
            } else {
                prob
            };
            // 前処理が時間の上限を過ぎていれば ([`presolve_stop`]) 対称性を探さない (止めを見ず、遅い機械で 3 秒ほどかかっていた:
            // cryptanalysiskb128n5obj14、analysis/overrun_crypt_20261101.md。残り時間がないので求解はすぐ時間切れで終わる)
            let sym_late = presolve_stop();
            if sym_late && !params.submip {
                overrun::mark("presolve returned past the deadline");
            }
            if sym_late && params.verbose {
                eprintln!("MIP: symmetry: skipped (the presolve passed the time limit, {:.2}s)", t_pre.elapsed().as_secs_f64());
            }
            // `ENOMOTO_MIP_HO6_SYMRESTART` (試作、既定では使わない): 再スタートの後の問題でも、それまでに対称性が見つかっていなければ
            // 探し直す ([`ho6_symrestart_due`])。HiGHS は再スタートのたびに前処理の後の模型で対称性を探す (uccase12: 元の模型には
            // 対称性がなく、根の被約費用などで固定が進んだ再スタートの後の模型で生成元 187〜262 個)。列の番号は再スタートで変わらない
            // (前処理は列を固定するだけ) ので、見つけた生成元・オービトープはそのまま次の段の求解に渡る
            let sym_restart = !early_sol && !params.submip && params.restarts > 0 && !sym_late && env_str!("ENOMOTO_MIP_NO_SYMMETRY").is_none() && (ho6_symrestart_due() || ho6_symrestart_lost(&prob, &params));
            // `ENOMOTO_MIP_SUBB_SYM` (試作): サブ MIP も自分の表 ([`subb::SymScope`]) に検出する
            // 診断 `ENOMOTO_MIP_SYMPRE0_DIAG`: 前処理の後の問題で同じ数え方をする
            if env_str!("ENOMOTO_MIP_SYMPRE0_DIAG").is_some() && !params.submip && params.restarts == 0 && !early_sol {
                sympre0::diag(&prob, "after");
            }
            // `ENOMOTO_MIP_DEPDROP=s` (2026-12-03 から 2026-12-20 まで既定、analysis/nodewarm_20261129 の 14 節。今の既定は `sa`): 対称性の検出の前に、消す前の行から構造
            // (多品種フローの網) を探し、従属な等式を消す ([`solver::depdrop_struct`])。順は ROWCLEAN → 構造の検出 → 従属な等式を消す →
            // 対称性の検出 (利用者の判断: nu25-pr12 では消した後の検出で生成元 13 個、消す前は 1 個)。`sa` (2026-12-21 から既定) は対称性の検出の後に消す (nu25-pr12 の生成元は 1 個に戻るが、P58 の時間は変わらない。
            // DEPDROP が群を壊して解けなかった neos-1324574・neos-1330346 が解ける。analysis/slow_coll_20261219/neos-1324574.md)
            let dds = solver::depdrop_struct_mode().filter(|_| !early_sol && !params.submip);
            // 前処理の最後に作り、全スレッドで共有する構造 ([`problem::PreStruct`]、[`build_prestruct`])。ROWCLEAN の後・対称性の検出の前に、
            // 対称性の行を足す前の行から作る ([`add_symmetry_rows`] は引き継ぐ)。サブ MIP は通らない
            // 診断 `ENOMOTO_MIP_DEBUG_ROWREV` (analysis/depdrop3_20261201): 構造を作る前に行の順を逆にする (行の順だけによる道筋の揺れを見る)
            let prob = if !early_sol && !params.submip && env_str!("ENOMOTO_MIP_DEBUG_ROWREV").is_some() { reverse_rows(prob) } else { prob };
            let prob = if !early_sol && !params.submip && !late_skip(&params) { build_prestruct(prob, &params) } else { prob };
            // 診断 `ENOMOTO_MIP_HIDNET_COUNT` (analysis/hidnet_20261201): 前処理の後の問題で隠れた網の構造を数えて 1 行出す ([`hidnet::count_line`])。
            // 比べ先は補いをしない従来の網の検出 ([`mcf::extract_base`])。値に `s` があれば条件を正しくした数え直し ([`hidnet::strict_line`]、
            // (N)・(T) は数えない) で、比べ先は今の既定の検出 ([`mcf::extract`]、補いつき)。
            // 動きは変えない。値に `x` があれば出した後でプロセスを終える
            if env_str!("ENOMOTO_MIP_HIDNET_COUNT").is_some() && !early_sol && !params.submip && params.restarts == 0 {
                let strict = env_str!("ENOMOTO_MIP_HIDNET_COUNT").is_some_and(|v| v.contains('s'));
                let t = std::time::Instant::now();
                let (nets, st) = if strict { mcf::extract(&prob) } else { mcf::extract_base(&prob) };
                if strict {
                    eprintln!("{}", hidnet::strict_line(&prob, &nets, st.fail, t.elapsed().as_secs_f64()));
                } else {
                    eprintln!("{}", hidnet::count_line(&prob, &nets, st.fail, t.elapsed().as_secs_f64()));
                }
                if env_str!("ENOMOTO_MIP_HIDNET_COUNT").is_some_and(|v| v.contains('x')) {
                    std::process::exit(0);
                }
            }
            // 診断 `ENOMOTO_MIP_MCF_REPAIR_DIAG` (動きは変えない、analysis/mcfrepair_20261130): 前処理の後の問題で、網の検出の結果と、
            // 品種ごとに欠けた節点の行を補った問題での検出の結果を出す。値が `x` なら出した後でプロセスを終える (数えるだけの計測用)
            if let Some(v) = env_str!("ENOMOTO_MIP_MCF_REPAIR_DIAG").filter(|_| !early_sol && !params.submip && params.restarts == 0) {
                eprintln!("MCF REPAIR DIAG: rows {} cols {} | {}", prob.m, prob.n, mcf::repair_diag(&prob));
                if v == "x" {
                    std::process::exit(0);
                }
            }
            let prob = if dds.is_some_and(|m| !m.contains('a')) { solver::depdrop_struct(prob, &params) } else { prob };
            // `ENOMOTO_MIP_ROWDOM` (2026-12-03 から既定、analysis/rowdom_20261201): 構造の検出の後・対称性の検出の前に、ほかの行の側と列の境界から出る
            // 不等式の側を外す ([`rowdom`])。サブ MIP では使わない
            let prob = match rowdom_mode() {
                Some(m) if !early_sol && !params.submip => rowdom(prob, m, params.verbose),
                _ => prob,
            };
            // 試作 `ENOMOTO_MIP_FACTOR` の `q`: ROWDOM の後・成分分解と対称性の検出の前にくくり出す (構造 (`pre`) は作り直しになる)
            let prob = match factor::mode() {
                Some(m) if factor_ok && m.contains('q') => factor_step(prob, m, params.verbose, p.nnz, tk_pre),
                _ => prob,
            };
            // 外側の求解だけが記録を片付ける (前処理の中で同じスレッドのサブ MIP がここを通る)
            if factor_ok && factor::mode().is_some() {
                premarg::reset();
            }
            // 成分分解 `ENOMOTO_MIP_COMPSPLIT` (2026-12-01 に既定化、`=0` で切る。analysis/components_20261201): 対称性の検出の前に連結成分に分け、成分ごとに MIP として解く
            // ([`compsplit::try_solve`]。対称性の検出は成分ごとの求解の中で行う)。分けたら、この問題では対称性を探さず木も作らない
            // 試作 `ENOMOTO_MIP_DOMIMPL` (既定では使わない。analysis/cpsatpre_20261202 5 節): 0-1 列どうしの支配から含意の行 y_k ≤ y_j を足す
            // ([`dom_implication_rows`])。対称性の検出が足した行を見るよう、検出 (と成分分解) の前に置く
            let prob = if env_str!("ENOMOTO_MIP_DOMIMPL").is_some_and(|v| v != "0") && !early_sol && !params.submip { dom_implication_rows(prob, params.verbose) } else { prob };
            // 診断 `ENOMOTO_MIP_SUMFOLD_LP` ([`sumfold::lp`]): 根の LP の畳みの数え (対称性の行を足す前と後)
            if !params.submip && params.restarts == 0 {
                sumfold::lp(&prob, "b");
            }
            let comp_r = if !early_sol && !diag_predump_on() { compsplit::try_solve(&prob, remaining(params)) } else { None };
            // 試作 `ENOMOTO_MIP_FORMUP` の `c` (既定オフ、[`formup::relax`]): 費用 0 の整数列を外した芯を解いて 1 度だけ埋め直す。最適と示せた時だけ結果になる
            let comp_r = if comp_r.is_none() && factor_ok && outer_first(&params) && !diag_predump_on() { formup::relax::try_solve(&prob, &remaining(params)) } else { comp_r };
            // 試作 `ENOMOTO_MIP_SUMCUT` ([`sumcut`]): 畳んだ問題の根のカットを戻して足す用意 (元の列への置き換えの記録が別にあるときは使わない)
            let _sumcut = if outer_first(&params) && !early_sol && comp_r.is_none() && hnf_subst_map.is_empty() { sumcut::start(p, &prob, &postsolve, &scaling.d, &remaining(params)) } else { None };
            let prob = if comp_r.is_none() && !early_sol && (!params.submip || subb::sub_tables()) && params.restarts == 0 && env_str!("ENOMOTO_MIP_NO_SYMMETRY").is_none() && !sumcut::lossless() && !sym_late {
                // 試作 `ENOMOTO_MIP_PRELCG` の段 1b: 軌道で広げた同値の行は対称性の処理の後に足す ([`prelcg::take_pending_rows`])
                enumrel::SYM_FROM.with(|c| c.set(prob.m));
                prelcg::take_pending_rows(add_symmetry_rows(prob, &params, &mut postsolve, false))
            } else if sym_restart {
                add_symmetry_rows(prob, &params, &mut postsolve, true)
            } else {
                prob
            };
            // 対称性の印 ([`carry`]): 最初の木の問題で使い始める
            if comp_r.is_none() && outer_first(&params) && !compsplit::in_child() {
                carry::begin();
                // `ENOMOTO_MIP_CLRSYM`: 前処理の一番前の固定は実行可能解の全部では成り立たないので、木の知識に sym の札を付ける
                if clrsym::on() && clrsym::applied() {
                    carry::set_sym_active();
                }
            }
            // 試作 `ENOMOTO_MIP_LINPRE` の `b` ([`linpre::stash_cuts`]): 前処理の LCG が打ち切り値に頼らずに学んだ線形の行を、根のカットの候補に預ける
            if linpre::on() && !params.submip && params.restarts == 0 {
                if linpre::has('b') {
                    if let Some(rows) = prelcg::linpre_rows(&prob) {
                        linpre::stash_cuts(&prob, rows);
                    }
                }
                linpre::report("pre");
            }
            // 診断用 (`ENOMOTO_MIP_DEBUG_STOP_AFTER_SYM`、analysis/symsign_20261106.md): 最初の対称性の検出の後でプロセスを終える
            // (検出の生成元・軌道・時間だけを数える計測用)
            if !params.submip && params.restarts == 0 && env_str!("ENOMOTO_MIP_DEBUG_STOP_AFTER_SYM").is_some() {
                eprintln!("MIP: stopped after the symmetry detection (ENOMOTO_MIP_DEBUG_STOP_AFTER_SYM, {:.2}s)", t_pre.elapsed().as_secs_f64());
                std::process::exit(0);
            }
            if (!params.submip || subb::sub_tables()) && params.restarts > 0 && !sym_restart {
                sym_of_reverify(&prob, &params);
            }
            // `ENOMOTO_MIP_DEPDROP=sa` (2026-12-21 に既定にした (利用者の承認)、analysis/slow_coll_20261219/neos-1324574.md。`=s` で前の既定): 対称性の検出の後に消す (対称性の生成元は列の置換なので、含意される行を消しても使える)
            let prob = if dds.is_some_and(|m| m.contains('a')) { solver::depdrop_struct(prob, &params) } else { prob };
            // 試作 `ENOMOTO_MIP_FINCLEAN` (既定は切、[`finclean`]): 対称性の行・同値の行などを足した後に、伝播・固定列の畳み出し・冗長な行の削除・
            // 係数の締めをまとめてかけ直す (初回・再スタートの後・成分の子の求解。サブ MIP では使わない)
            let prob = if env_str!("ENOMOTO_MIP_FINCLEAN").is_some_and(|v| v != "0" && v != "off") && comp_r.is_none() && !early_sol && !params.submip && !late_skip(&params) {
                let (m0, nnz0, t0) = (prob.m, prob.nnz, std::time::Instant::now());
                let (q, st) = finclean(prob);
                if params.verbose {
                    eprintln!(
                        "MIP: FINCLEAN: fixed {} columns, folded fixed columns out of {} rows, dropped {} rows, tightened {} coefficients, normalized {} rows in {} rounds (rows {} -> {}, nonzeros {} -> {}, {:.3}s)",
                        st[0], st[1], st[2], st[3], st[4], st[5], m0, q.m, nnz0, q.nnz, t0.elapsed().as_secs_f64()
                    );
                }
                q
            } else {
                prob
            };
            if !params.submip && params.restarts == 0 && comp_r.is_none() {
                sumfold::lp(&prob, "s");
            }
            // 診断用: 対称性の行を加えた後の問題 (`ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3=ファイル`)。`ENOMOTO_MIP_DEBUG_STOP_PRESOLVED` なら
            // 書き出した後にプロセスを終える (前処理の結果の再現性の確かめ用。前処理の時間は書き出しの前に出す)
            // 成分分解の子 ([`compsplit::in_child`]) と、成分に分けた外側の問題 (`comp_r`) では書かない (子が上書きしていた。analysis/lpstrong_20261218)
            if let Some(f) = env_str!("ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3").filter(|_| !params.submip && params.restarts == 0 && !compsplit::in_child() && comp_r.is_none()) {
                eprintln!("MIP: presolve finished in {:.3}s (before the dump, offset {})", t_pre.elapsed().as_secs_f64(), prob.offset);
                dump_mps(&prob, &f);
                if env_str!("ENOMOTO_MIP_DEBUG_STOP_PRESOLVED").is_some() {
                    eprintln!("MIP: stopped after the presolve (ENOMOTO_MIP_DEBUG_STOP_PRESOLVED)");
                    std::process::exit(0);
                }
            }
            // 診断 `ENOMOTO_MIP_DEBUG_DUMP_RESTART_PRE=接頭辞`: 再スタートの後の前処理・対称性の行の後の問題を `接頭辞_q回数.mps` に書く。前処理の前は
            // `ENOMOTO_MIP_DEBUG_DUMP_RESTART` の `_r回数.mps` (列の番号は同じ)。analysis/presolcut_20261228
            if let Some(f) = env_str!("ENOMOTO_MIP_DEBUG_DUMP_RESTART_PRE").filter(|_| !params.submip && params.restarts > 0 && !compsplit::in_child()) {
                dump_mps(&prob, &format!("{f}_q{}.mps", params.restarts));
            }
            // 試作 `ENOMOTO_MIP_FOLD_COUNT` (診断): サブ MIP の前処理の後でも数える
            if params.submip {
                fold::count_hook(&prob, &prob.col_lo, &prob.col_up, "submip_pre");
            }
            // 診断 `ENOMOTO_MIP_BINPACK_DETECT_ONLY` (既定は切): 前処理の後で詰め込みの形の検出だけを出して終える
            if !params.submip && params.restarts == 0 && env_str!("ENOMOTO_MIP_BINPACK_DETECT_ONLY").is_some() {
                binpack::detect_report(&prob);
                std::process::exit(0);
            }
            if let Some(f) = env_str!("ENOMOTO_MIP_DEBUG_SOL").filter(|_| !params.submip) {
                let x0: Vec<f64> = linlearn::debug_perm(std::fs::read_to_string(f).unwrap().lines().map(|l| l.trim().parse().unwrap()).collect());
                let xd: Vec<f64> = (0..prob.n).map(|j| if prob.col_lo[j] == prob.col_up[j] { prob.col_lo[j] } else { x0[j] }).collect();
                eprintln!("MIP_DEBUG_SOL: reduced objective {} feasible {}", prob.objective(&xd), prob.is_feasible(&xd, 1e-6));
                // 試作 `ENOMOTO_MIP_LINLEARN` の診断 (`ENOMOTO_MIP_LINLEARN_CHECK`): LCG のスレッドからも見えるように写す
                linlearn::set_check_sol(&xd);
                solver::DEBUG_SOL.with(|d| *d.borrow_mut() = Some(xd));
            }
            let mut prob = prob;
            relax_rowerr_rows(&mut prob);
            let outer_level = !params.submip && params.restarts == 0;
            // `ENOMOTO_MIP_HNFSUBST` で置き換えたら尺度だけでは元の空間に戻せないので渡さない (カットの共有をしない)
            if outer_level && hnf_subst_map.is_empty() {
                solver::set_thread_scale(Some(scaling.d.clone()));
            }
            // `ENOMOTO_MIP_RENS_RESUME`: 一時停止できるサブ MIP なら、一時停止のときの結果を元の問題の空間に戻す手続きを置く
            let ps = std::rc::Rc::new((postsolve, scaling));
            // 元の問題の空間で暫定解を確かめる鎖 ([`origchk`]): この段の前処理前の問題と後処理。成分の求解・HNF の置き換えは戻せないので壁
            let _oc = if params.submip { origchk::Guard::none() } else { origchk::push_level(params.chain_id, p, Some((&ps.0, &ps.1)), if compsplit::in_child() && !origchk::child_on() { Some("component") } else { (!hnf_subst_map.is_empty()).then_some("hnf") }) };
            install_resume_hook(p, params, Some(ps.clone()));
            let _mem3 = Mem3Level::push(p, &params, Some(ps.clone()));
            // `ENOMOTO_MIP_FINALDROP` ([`finaldrop`]): 固定された列を取り除いた問題 (解く直前の 1 か所)
            // 再スタートの前に落としていれば、落とす前の番号の表を引き継ぐ (前処理は列の番号を保つ)
            if prob.col_tags.is_none() && prob.n == p.n {
                prob.col_tags = p.col_tags.clone();
                prob.lost_int = p.lost_int;
            }
            let fin = if comp_r.is_none() && early.is_none() && _sumcut.is_none() { finaldrop::prepare(&prob, &params, &ps.1.d) } else { None };
            if fin.is_some() && outer_level && hnf_subst_map.is_empty() {
                solver::set_thread_scale(fin.as_ref().map(|f| f.d().to_vec()));
            }
            if HNF_PENDING.with(|f| f.replace(false)) {
                let (q, d) = fin.as_ref().map_or((&prob, &ps.1.d[..]), |f| (f.q(), f.d()));
                hnf_register_final(q, d);
            }
            if outer_first(&params) {
                diag_predump(Some((&prob, &ps.0, &ps.1.d)), if early.is_some() { "early" } else { "reduced" }, t_pre.elapsed().as_secs_f64(), crate::ticks::total() - tk_pre, !hnf_subst_map.is_empty());
            }
            let mut r = if let Some(rc) = comp_r { rc } else { match early {
                // 目的関数が全部 0 なので、どの実行可能解も最適 (下界 = 目的値 = 定数)
                Some(xr) => {
                    if !params.submip && (params.restarts == 0 || pretime::restart_on()) {
                        pretime::report(prob.m, prob.n, prob.nnz, 0);
                    }
                    let z = prob.objective(&xr);
                    if params.verbose {
                        eprintln!("MIP: the early FJ solution is optimal (objective {z:e}, feasibility problem); no tree search ({:.2}s)", t_pre.elapsed().as_secs_f64());
                    }
                    solver::MipResult { status: MipStatus::Optimal, x: Some(xr), objective: Some(z), best_bound: z, nodes: 0, lp_iterations: 0 }
                }
                None => {
                    if !params.submip && (params.restarts == 0 || pretime::restart_on()) {
                        pretime::report(prob.m, prob.n, prob.nnz, (0..prob.n).filter(|&j| prob.col_lo[j] < prob.col_up[j]).count());
                    }
                    match fin {
                        Some(f) => f.run(&mut prob, remaining(params)),
                        None => solver::solve(&prob, remaining(params)),
                    }
                }
            } };
            if outer_level && hnfcut::on() && crate::diag_on() && env_str!("ENOMOTO_MIP_HNFPRE_QUIET").is_none() {
                eprintln!("{}", hnfcut::stats_line());
            }
            solver::RESUME_HOOK.with(|s| *s.borrow_mut() = None);
            let (postsolve, scaling) = (&ps.0, &ps.1);
            if outer_level {
                solver::set_thread_scale(None);
            }
            let mut ok = true;
            let mut refined: Option<solver::MipResult> = None;
            if let Some(xr) = r.x.take() {
                let xr = debug_postsolve_noise(&prob, xr);
                let mut x = xr.clone();
                for step in postsolve.iter().rev() {
                    step.apply(&mut x);
                }
                let mut x = crate::presolve::scaling::unscale_x(&scaling, &x);
                postsolve_clip(p, &mut x, params.verbose);
                // 試作 `ENOMOTO_MIP_ROWSYMH` の `h`: 入れ替えの数えを 1 行
                if rowsym::heur() && outer_level && params.verbose {
                    if let Some(l) = rowsym::heur_line() {
                        eprintln!("{l}");
                    }
                }
                // `ENOMOTO_MIP_ROWSYMH` の `g` (2026-12-14 から既定): 支配のカットの数えを 1 行 (ログのときだけ)
                if rowsym::dom_cuts() && outer_level && params.verbose {
                    if let Some(l) = rowsym::dom_line() {
                        eprintln!("{l}");
                    }
                }
                // 試作 `ENOMOTO_MIP_ROWSYMH` の診断 `t`: 木の中の不等式の破れの数えを 1 行
                if rowsym::tree_diag() && outer_level {
                    if let Some(l) = rowsym::tree_line() {
                        eprintln!("{l}");
                    }
                }
                // 試作 `ENOMOTO_MIP_ROWSYMH` の `d` ([`rowsym::finish`]): 最初の暫定解の改善の幅を出す (道筋は変えない)
                if rowsym::diag() && outer_level {
                    let back = |y: &[f64]| {
                        let mut v = y.to_vec();
                        for step in postsolve.iter().rev() {
                            step.apply(&mut v);
                        }
                        let mut v = crate::presolve::scaling::unscale_x(scaling, &v);
                        postsolve_clip(p, &mut v, false);
                        v
                    };
                    rowsym::finish(p, prob.n, &back, &scaling.d);
                }
                if p.is_feasible(&x, 1e-6) {
                    let z_orig = p.objective(&x);
                    let shift = z_orig - prob.objective(&xr);
                    if params.verbose && shift.abs() > 1e-9 * z_orig.abs().max(1.0) {
                        eprintln!("MIP: presolve: objective shift {shift:e} between the presolved problem and the original at the incumbent (expected ~0)");
                    }
                    r.best_bound += shift;
                    r.objective = Some(z_orig);
                    r.x = Some(x);
                } else {
                    if params.verbose {
                        eprintln!("MIP: the postsolved solution is infeasible in the original problem; solving without presolve");
                    }
                    // 診断用 (`ENOMOTO_MIP_DEBUG_POSTSOLVE`): どの行・列がどれだけ破れるか、破れる行の列を後処理のどの手順が戻したか
                    if env_str!("ENOMOTO_MIP_DEBUG_POSTSOLVE").is_some() {
                        postsolve_diag(p, &prob, &xr, &x, &postsolve, &scaling.d, params.restarts);
                    }
                    // `ENOMOTO_MIP_POSTSOLVE_REPAIR` (試作、既定では使わない): 整数列を後処理した解の値に固定して `p` の LP を解き、
                    // 連続列を直す ([`repair_postsolved`])。直れば前処理なしで解き直さない
                    // `ENOMOTO_T_MIP_FEASABS`: 右辺の大きい行の絶対値の確かめで落ちた点は、直しても答えにしない (前処理を疑う合図。下の `None` の注記。
                    // fuzz_smallcoef 種 852: 直すと 29 のまま、最適は 26.0005)
                    let doubt = !params.submip && p.only_big_rows_violated(&x, 1e-6);
                    match if doubt { None } else { repair_postsolved(p, &x, remaining(params)) } {
                        Some(xn) => {
                            let z_orig = p.objective(&xn);
                            // 直して値が許容を越えて上がったら、木の証明は直す前の値に対するもの (種 664: 27625 -> 45853)。最適と言わず、外側の解き直しに任せる
                            if problem::feas_abs_on() && !params.submip && r.status == MipStatus::Optimal && z_orig - p.objective(&x) > proof_tol((params.abs_gap, params.rel_gap), p.objective(&x)) {
                                r.status = MipStatus::NotSolved;
                            }
                            // 下界のずれは前処理後の問題と元の問題の目的値の定数の差で、後処理した (直す前の) 解 `x` で測る。
                            // 以前の式 (既定) は直した解 `xn` で測り、修復で目的値が上がった分まで下界を上げていた (根拠がなく、
                            // 木が閉じていると下界が最適値を越えうる)。`ENOMOTO_MIP_FZ3_REPAIR_BOUND` (2026-11-04 から既定、`=0` で以前の式) で
                            // `x` で測る (analysis/fuzz_tiny_classify_20261103.md)
                            let shift = if env_def!("ENOMOTO_MIP_FZ3_REPAIR_BOUND", "1").is_some() {
                                p.objective(&x) - prob.objective(&xr)
                            } else {
                                z_orig - prob.objective(&xr)
                            };
                            if params.verbose {
                                eprintln!(
                                    "MIP: postsolve repair: bound shift {shift:e} (at the postsolved point {:e}, at the repaired point {:e})",
                                    p.objective(&x) - prob.objective(&xr),
                                    z_orig - prob.objective(&xr)
                                );
                            }
                            r.best_bound += shift;
                            if env_def!("ENOMOTO_MIP_FZ3_REPAIR_BOUND", "1").is_some() {
                                // 直した解は元の問題で実行可能なので、最適値はその値以下 (下界がそれを越えたら抑える)
                                r.best_bound = r.best_bound.min(z_orig);
                            }
                            r.objective = Some(z_orig);
                            r.x = Some(xn);
                        }
                        None => {
                            ok = false;
                            // `ENOMOTO_T_MIP_FEASABS`: ずれの LP で直した点 ([`refine_fixed`]、値が目的値の許容を越えて変わらないときだけ) を控える。
                            // 元の問題に落ちたのは前処理を疑う合図なので、答えにはせず、前処理なしの解き直しが最適まで着かないときに使う
                            // (fuzz_smallcoef 種 1858 は解き直しでは解けず、lp_fuzz_wide 種 5155 は解き直しで正しい値に着く)
                            if problem::feas_abs_on() && !params.submip {
                                // 期限の後に戻った点は下で使わない (解き直しもしない) ので、解き直しの LP も期限までにする
                                if let Refined::Feas(y) = crate::cancel::with_deadline(chk_dl(remaining(params).time_limit), || refine_fixed(p, &x)) {
                                    let (z0, z) = (p.objective(&x), p.objective(&y));
                                    if (z - z0).abs() <= domain::FEASTOL * z0.abs().max(1.0) {
                                        let lb = (r.best_bound + z0 - prob.objective(&xr)).min(z);
                                        refined = Some(solver::MipResult { status: r.status, x: Some(y), objective: Some(z), best_bound: lb, nodes: r.nodes, lp_iterations: r.lp_iterations });
                                    }
                                }
                            }
                        }
                    }
                }
            } else if let Some(shift) = ref_shift.filter(|_| r.status != MipStatus::Infeasible) {
                r.best_bound += shift;
            }
            // 暫定解がなくても下界はそのまま報告する: 前処理は代入で生じた目的値の定数を `offset` に入れる ([`presolve_mip`]。
            // 後処理は縮約後の点についてアフィン) ので、前処理後の問題の下界は元の問題の下界でもある。以前は定数のずれが
            // 分からないとして -inf にしていた (根の下界が分かっているのに -inf を返していた: 暫定解なしの physiciansched6-2、
            // 再スタート後の求解が暫定解なしで終わる mzzv42z。analysis/bound_inf_20261021.md)
            // `ENOMOTO_MIP_LATE_NO_RESOLVE`: 時間を使い切っていれば前処理なしで解き直さない (解き直しは根の LP を解くだけで時間切れに
            // なり、時間の上限を 0.3-0.45 秒超えていた: uccase12 の再スタートの後。analysis/overrun_20261023.md)。下界はそのまま
            // HIGHSFIX ([`origchk`]): 木が解なしで終わり、元の問題での確かめで暫定解にしなかった解があれば、前処理の後の問題が元の問題と
            // 食い違うとみて前処理なしで解き直す (確かめの前は、その解を暫定解にして、後処理した解が実行不能なので解き直していた)
            if ok && r.x.is_none() && !params.submip && origchk::rejected(params.chain_id) {
                if params.verbose {
                    eprintln!("MIP: ORIGCHK: no incumbent and some solutions were rejected in the original problem; solving without presolve");
                }
                ok = false;
            }
            // 前処理の中で解を見つけていたのに (`pre_sol_seen`)、それを答えの候補にできないまま木が「実行不能」で終わった: 前処理の後の問題が
            // 元の問題と食い違うので、前処理なしで解き直す
            if ok && r.x.is_none() && r.status == MipStatus::Infeasible && pre_sol_seen && tpre_orig.is_none() {
                if params.verbose {
                    eprintln!("MIP: the search ended infeasible although the presolve had found a solution; solving without presolve");
                }
                ok = false;
            }
            let mut careful = None;
            // 木の解が、前処理の中で知った解 (`tpre_orig`) に偽の値で勝っていないか ([`false_win`])。「最適」なら証明も怪しいので前処理なしで
            // (丸めの余裕を数える慎重な形で) 解き直し、時間切れなどなら木の解を捨てる (どちらも、下の `tpre_patch` が前の解を予備の答えにする)
            if let (true, false, Some((u, _)), Some(z), Some(x)) = (ok, params.submip, &tpre_orig, r.objective, &r.x) {
                if let Some(zn) = false_win(p, x, z, *u, proof_tol((params.abs_gap, params.rel_gap), z), chk_dl(remaining(params).time_limit)) {
                    if params.verbose {
                        let how = if zn == z { " (could not be checked before the deadline)" } else { "" };
                        eprintln!("MIP: TPRE_RECHK: the tree solution {z:.10e} is {zn:.10e} after polishing in the original problem and does not beat the known {u:.10e}{how}");
                    }
                    (r.x, r.objective) = (None, None);
                    ok = r.status != MipStatus::Optimal;
                    careful = (!ok).then(domain::Careful::new);
                } else {
                    *win_ok.borrow_mut() = Some(x.clone());
                }
            }
            if !ok && r.status == MipStatus::TimeLimit && remaining(params).time_limit <= 0.0 && env_def!("ENOMOTO_MIP_LATE_NO_RESOLVE", "1").is_some() {
                if params.verbose {
                    eprintln!("MIP: no time left; not re-solving without presolve");
                }
                r.objective = None;
                if let Some(shift) = ref_shift {
                    r.best_bound += shift;
                }
                return tpre_patch(r);
            }
            if ok {
                tpre_patch(r)
            } else {
                // `ENOMOTO_MIP_RESOLVE_SYM_RESET` (2026-11-12 から既定、`=0` で以前の形): 前処理なしで解き直す前に、前処理した問題で作った
                // 対称性の控え (`SYM_ORIG` など) を消す。残すと、解き直しの木が `SYM_ORIG` (前処理した問題。列の数が `p` と同じなら
                // 見分けられない) で実行可能な点を「対称性の行にだけ反する解」として打ち切り値に使い、最後に答えとして返す
                // (`ENOMOTO_MIP_SYM_ORIG_CUT`)。前処理が誤って実行不能な問題を縮めたとき、解き直しの根の LP が実行不能と分かっても
                // その点を「最適」と返していた (analysis/objint_20261112/wrong_seed14.py、analysis/wrongans_20261112.md)
                if !params.submip && env_def!("ENOMOTO_MIP_RESOLVE_SYM_RESET", "1").is_some() {
                    clear_sym_state();
                }
                let r2 = solver::solve(p, remaining(params));
                drop(careful);
                tpre_patch(match refined {
                    // 解き直しが、元の問題の行を満たす最適解にも、控えた点より良い解にも着かない
                    Some(k) if r2.status != MipStatus::Optimal || r2.x.as_ref().is_some_and(|x| !p.is_feasible(x, domain::FEASTOL)) => {
                        let zk = k.objective.unwrap_or(f64::INFINITY);
                        let better = r2.objective.is_some_and(|z| z < zk - domain::FEASTOL * z.abs().max(1.0));
                        if better && r2.x.as_ref().is_some_and(|x| p.is_feasible(x, domain::FEASTOL)) {
                            r2
                        } else {
                            // もっと良い値の候補があったなら、控えた点を最適とは言わない (lp_fuzz_wide 種 6558: 解き直しの「最適」解が行を破る)
                            let (status, best_bound) = match r2.status {
                                MipStatus::Optimal if better => (MipStatus::NotSolved, r2.best_bound),
                                s if better || s == MipStatus::TimeLimit => (s, r2.best_bound),
                                _ => (k.status, k.best_bound),
                            };
                            solver::MipResult { status, best_bound, nodes: k.nodes + r2.nodes, lp_iterations: k.lp_iterations + r2.lp_iterations, ..k }
                        }
                    }
                    _ => r2,
                })
            }
        }
        None => {
            if outer_solve(&params) {
                report_outer_components(p, params.restarts, &format!("after presolve (no reduction, {:.2} s)", t_pre.elapsed().as_secs_f64()));
            }
            if params.submip && debug_submip_components() && heuristics::SUBMIP_DEPTH.with(|d| d.get()) == 1 {
                report_submip_components(p, "after presolve (no reduction)");
            }
            if (!params.submip || subb::sub_tables()) && params.restarts > 0 {
                sym_of_reverify(p, &params);
            }
            if outer_first(&params) && diag_predump_on() {
                diag_predump(Some((p, &[], &vec![1.0; p.n])), "none", t_pre.elapsed().as_secs_f64(), crate::ticks::total() - tk_pre, false);
            }
            let _oc = if params.submip { origchk::Guard::none() } else { origchk::push_level(params.chain_id, p, None, (compsplit::in_child() && !origchk::child_on()).then_some("component")) };
            install_resume_hook(p, params, None);
            let _mem3 = Mem3Level::push(p, &params, None);
            // 診断用: 前処理なしの求解でもデバッグ解を置く
            if let Some(f) = env_str!("ENOMOTO_MIP_DEBUG_SOL").filter(|_| !params.submip) {
                let xd: Vec<f64> = linlearn::debug_perm(std::fs::read_to_string(f).unwrap().lines().map(|l| l.trim().parse().unwrap()).collect());
                eprintln!("MIP_DEBUG_SOL: (no presolve) objective {} feasible {}", p.objective(&xd), p.is_feasible(&xd, 1e-6));
                linlearn::set_check_sol(&xd);
                solver::DEBUG_SOL.with(|d| *d.borrow_mut() = Some(xd));
            }
            let r = solver::solve(p, remaining(params));
            solver::RESUME_HOOK.with(|s| *s.borrow_mut() = None);
            // 前処理が何も縮めなくても、上で `tpre_orig` の値を打ち切り値にしている。木の「最適」は「それより良い解はない」の意味なので、
            // ここでも当てはめる (前は落ちていて、打ち切り値より 2.0 悪い手元の解を「最適」と返していた。fuzz_smallcoef 種 9301460、
            // analysis/widecoef_20261224 の 62 節)。`ENOMOTO_T_MIP_TPRE_NOPRE=0` で前の形
            if tunable!("ENOMOTO_T_MIP_TPRE_NOPRE", 1usize, usize) != 0 {
                tpre_patch(r)
            } else {
                r
            }
        }
    }
}

/// 再スタートの後の求解の前処理の間か ([`knowscope::dom_fix`] の数え用)
pub(crate) fn restart_presolve_now() -> bool {
    RESTART_PRESOLVE.with(|f| f.get())
}

/// 動的な orbitope (`ORBITOPES`、木で伝播するもの。ORBPP の静的なものも含む) の列と、その入れ替えが動かす列の印 (長さ `n`)
pub(crate) fn orbitope_cols(n: usize) -> Vec<bool> {
    let mut m = vec![false; n];
    ORBITOPES.with(|t| {
        for o in t.borrow().iter().flat_map(|v| v.iter()) {
            for &j in o.vars.iter().flatten() {
                if j < n {
                    m[j] = true;
                }
            }
            for (_, _, perm) in &o.swaps {
                for j in (0..perm.len().min(n)).filter(|&j| perm[j] != j) {
                    m[j] = true;
                }
            }
        }
    });
    m
}

/// 今の対称性の表 (動的な orbitope の列と、その入れ替えが動かす列・`SYM_LEX_GENS`・`SYM_SST_CHAIN`・orbital fixing の生成元が動かす列) の印 (長さ `n`)
pub(crate) fn sym_table_cols(n: usize) -> Vec<bool> {
    let mut m = vec![false; n];
    let mut set = |j: usize| {
        if j < n {
            m[j] = true;
        }
    };
    ORBITOPES.with(|t| {
        for o in t.borrow().iter().flat_map(|v| v.iter()) {
            o.vars.iter().flatten().for_each(|&j| set(j));
            for (_, _, perm) in &o.swaps {
                (0..perm.len()).filter(|&j| perm[j] != j).for_each(&mut set);
            }
        }
    });
    for t in [&SYM_LEX_GENS, &SYM_OF_GENS] {
        t.with(|t| {
            for g in t.borrow().iter().flat_map(|v| v.iter()) {
                (0..g.len()).filter(|&j| g[j] != j).for_each(&mut set);
            }
        });
    }
    SYM_SST_CHAIN.with(|t| {
        for l in t.borrow().iter().flat_map(|v| v.iter()) {
            l.moved_cols().for_each(&mut set);
        }
    });
    m
}

/// 固定 `fixes` (列, 値) が当たった動的な orbitope の行を数える: (行の一部の列だけ、または行の中で値がそろわずに当たった数, 行の全部の列に同じ値で当たった数)
pub(crate) fn orbitope_row_hits(fixes: &[(usize, f64)]) -> (u64, u64) {
    let fx: crate::fixhash::HashMap<usize, f64> = fixes.iter().copied().collect();
    let (mut partial, mut full) = (0u64, 0u64);
    ORBITOPES.with(|t| {
        for o in t.borrow().iter().flat_map(|v| v.iter()) {
            for line in &o.vars {
                let vals: Vec<Option<f64>> = line.iter().map(|j| fx.get(j).copied()).collect();
                if vals.iter().all(Option::is_none) {
                    continue;
                }
                if vals.iter().all(|v| v.is_some() && *v == vals[0]) {
                    full += 1;
                } else {
                    partial += 1;
                }
            }
        }
    });
    (partial, full)
}

/// 対称性の検出が置いたスレッドごとの控え (オービトープ・対称性の行を加える前の問題・生成元) を消す
fn clear_sym_state() {
    ORBITOPES.with(|t| *t.borrow_mut() = None);
    SYM_ORIG.with(|t| *t.borrow_mut() = None);
    SYM_LEX_GENS.with(|t| *t.borrow_mut() = None);
    SYM_SST_CHAIN.with(|t| *t.borrow_mut() = None);
    SYM_OF_GENS.with(|t| *t.borrow_mut() = None);
        SYM_ALL_GENS.with(|t| *t.borrow_mut() = None);
    symdyn::reset();
    SYM_CUT_GENS.with(|t| *t.borrow_mut() = None);
}

/// 後処理した解の列を元の問題の境界に収める (`ENOMOTO_MIP_POSTSOLVE_CLIP`、2026-11-05 から既定、`=0` で以前の形)。
/// 代入で消した列の値は後処理で行から計算し直す ([`crate::presolve::PostsolveStep::Sub`]) ので、縮約後の解が行を許容誤差の中で
/// わずかに破る (1e-8 程度) と、境界の外 (例えば下限 0 の列が -1.2e-8) になる。費用の大きい列 (binkar10_1 の費用 1e6 の罰金の列)
/// ではそれだけで目的値が 0.012 下がり、そのずれを下界にも足すので、最適値より小さい値を「最適」と返していた
/// (analysis/wrongans_20261105.md)。収めた後で元の問題の許容誤差 (1e-6) を破るなら収めない (今まで通りの解で確かめと修復に回す)
fn postsolve_clip(p: &MipProblem, x: &mut [f64], verbose: bool) {
    if env_def!("ENOMOTO_MIP_POSTSOLVE_CLIP", "1").is_none() {
        return;
    }
    let mut y = x.to_vec();
    let mut moved = 0usize;
    let mut dz = 0.0f64;
    for j in 0..p.n {
        let v = y[j].max(p.col_lo[j]).min(p.col_up[j]);
        if v != y[j] && v.is_finite() {
            dz += p.cost[j] * (v - y[j]);
            y[j] = v;
            moved += 1;
        }
    }
    if moved == 0 {
        return;
    }
    let ok = p.is_feasible(&y, 1e-6) || !p.is_feasible(x, 1e-6);
    if verbose && (dz.abs() > 1e-9 * p.objective(x).abs().max(1.0) || env_str!("ENOMOTO_MIP_DEBUG_POSTSOLVE").is_some()) {
        eprintln!("MIP: postsolve clip: {moved} columns moved into their bounds, objective change {dz:e} ({})", if ok { "used" } else { "not used: infeasible after clipping" });
    }
    if ok {
        x.copy_from_slice(&y);
    }
}

/// 診断用 (`ENOMOTO_MIP_DEBUG_POSTSOLVE_NOISE=幅`): 後処理の前に、縮約後の解の連続列へ 幅·(1+|x|) の決まった雑音を足す
/// (境界の上の列は境界の外へ、中の列は列の番号で決まる ± の向き)。
/// 縮約後の解が行をわずかに破るときに後処理がどう振る舞うかを再現する (binkar10_1 の誤答の確かめ用)
fn debug_postsolve_noise(prob: &MipProblem, mut x: Vec<f64>) -> Vec<f64> {
    let Some(w) = env_str!("ENOMOTO_MIP_DEBUG_POSTSOLVE_NOISE").and_then(|v| v.parse::<f64>().ok()) else { return x };
    for j in 0..prob.n {
        if !prob.is_int[j] {
            let sgn = if (j.wrapping_mul(2654435761) >> 7) % 2 == 0 { 1.0 } else { -1.0 };
            // 境界の上の列は外へ (許容誤差の中で境界を越える解を真似る)、中の列は ±
            let sgn = if x[j] <= prob.col_lo[j] { -1.0 } else if x[j] >= prob.col_up[j] { 1.0 } else { sgn };
            x[j] += sgn * w * (1.0 + x[j].abs());
        }
    }
    x
}

type Mem3Ps = std::rc::Rc<(Vec<crate::presolve::PostsolveStep>, crate::presolve::scaling::Scaling)>;
thread_local! {
    /// 診断用 (`ENOMOTO_MIP_MEM3_DEBUG_INC`、一時): 入れ子の求解 (最初の求解・再スタートの後の求解) ごとの (その段の前処理前の問題,
    /// 前処理の後処理の手順と尺度, 再スタートの回数)。外側から内側の順
    static MEM3_CHAIN: std::cell::RefCell<Vec<(std::rc::Rc<MipProblem>, Option<Mem3Ps>, u32)>> = const { std::cell::RefCell::new(Vec::new()) };
    /// 元の問題で書き出した暫定解の数
    static MEM3_COUNT: std::cell::Cell<usize> = const { std::cell::Cell::new(0) };
}

pub(crate) fn mem3_debug_inc_on() -> bool {
    env_str!("ENOMOTO_MIP_MEM3_DEBUG_INC").is_some()
}

/// 固定された列の非零の数 (固定した列は次のかけ直しで消えるので、プロービングの段が外した非零とみなす)
fn fixed_nnz(p: &MipProblem) -> usize {
    (0..p.n).filter(|&j| p.col_lo[j] == p.col_up[j]).map(|j| p.cols[j].len()).sum()
}

/// プロービングの段を回し、使った手間と新たに固定した列の非零を [`premarg`] に記録する
fn pre_staged<T>(name: &'static str, prob: &mut MipProblem, f: impl FnOnce(&mut MipProblem) -> T) -> T {
    let on = premarg::is_on();
    let (mk, z0) = (premarg::begin(name), if on { fixed_nnz(prob) } else { 0 });
    // 試作 `ENOMOTO_MIP_SYMKEEP` の `x` ([`symkeep::after_step`]): 推論の段が締めた境界を、段の前に成り立っていた元の群の軌道で広げる
    let sk = symkeep::before_step(name, prob);
    // 試作 `ENOMOTO_MIP_ROWSYMH` の `d` ([`rowsym::after_step`]): 締めた境界を元の G・G_row で閉じたら何本増えるかを数える (置かない)
    let rs = if rowsym::diag() { rowsym::before_step(name, prob) } else { None };
    let r = f(prob);
    if let Some(b) = rs {
        rowsym::after_step(b, prob);
    }
    if let Some(b) = sk {
        symkeep::after_step(b, prob);
    }
    if on {
        premarg::end(mk, fixed_nnz(prob) as f64 - z0 as f64);
    }
    r
}

/// [`intbin::apply`] をかけ、元の列の点で持っている解も新しい列の分だけ伸ばす
fn intbin_step(prob: MipProblem, m: &str, verbose: bool) -> MipProblem {
    let Some((q, sp)) = intbin::apply(&prob, m, verbose) else { return prob };
    for s in [&solver::START_SOL, &solver::REF_SOL, &solver::DEBUG_SOL] {
        s.with(|t| {
            if let Some(x) = t.borrow_mut().as_mut() {
                intbin::extend_point(x, prob.n, &sp);
            }
        });
    }
    q
}

/// 試作 `ENOMOTO_MIP_FACTOR` ([`factor`]): くくり出した問題を返す (塊がなければ `prob` のまま)。前処理の後の空間の開始解・参照解・デバッグ解に
/// 新しい列の値を足す。値に `c` があれば数えるだけ (`cx` なら数えて出したらプロセスを終える)、`v` があればログなしでも 1 行出す (fuzz 用)
/// 逓減の打ち切りの比べ先は、この問題の前処理の限界の効率: 前処理の記録 ([`premarg`]、縮約は回りごと) のうち手間を払って成果を出したものの
/// 効率 (外した非零 ÷ 使った手間) の最小 (利用者の判断 (b)、2026-12-02)。手間を払った段がどれも成果を出していなければ 0、
/// 手間を払った段がなければ平均 (元の非零 `nnz0` から外した非零 ÷ 前処理の始め `tk0` から使った手間)。値に `a` があれば平均 (前の形)、`u` があれば逓減で止めない (前処理の期限・止めの合図だけ、比べ用)
fn factor_step(prob: MipProblem, m: &str, verbose: bool, nnz0: usize, tk0: f64) -> MipProblem {
    let count_only = m.contains('c');
    let used = crate::ticks::total() - tk0;
    let stages = premarg::take();
    let avg = (used > 0.0).then(|| nnz0.saturating_sub(prob.nnz) as f64 / used);
    // 限界の効率 ([`premarg::marginal_of`]: 成果を出した記録の効率の最小)。成果を出した記録がなければ平均に戻る。
    // 値に `z` があれば、成果のなかった記録 (効率 0) も含めて最小を取る (手間を払った記録のどれかが成果 0 なら 0、比べ用)
    let marginal = if m.contains('z') {
        stages.iter().filter(|s| s.1 > 0.0).map(|s| s.2.max(0.0) / s.1).fold(None, |a: Option<f64>, x| Some(a.map_or(x, |a| a.min(x))))
    } else {
        premarg::marginal_of(&stages)
    };
    if verbose || m.contains('c') || m.contains('v') {
        let argmin = stages.iter().filter(|s| s.1 > 0.0 && s.2 > 0.0).min_by(|a, b| (a.2 / a.1).total_cmp(&(b.2 / b.1)));
        let mut per: Vec<(&str, usize, f64, f64)> = Vec::new();
        for s in &stages {
            match per.iter_mut().find(|e| e.0 == s.0) {
                Some(e) => {
                    e.1 += 1;
                    e.2 += s.2;
                    e.3 += s.1;
                }
                None => per.push((s.0, 1, s.2, s.1)),
            }
        }
        let v: Vec<String> = per.iter().map(|e| format!("{} x{} {:.3e}/{:.3e}", e.0, e.1, e.2, e.3)).collect();
        eprintln!(
            "MIP: FACTOR: presolve records (removed/ticks): [{}], marginal {:.3e} (at {}), average {:.3e}",
            v.join(", "),
            marginal.unwrap_or(f64::NAN),
            argmin.map_or("-".to_string(), |s| format!("{} {:.3e}/{:.3e}", s.0, s.2, s.1)),
            avg.unwrap_or(f64::NAN)
        );
    }
    let eff = if m.contains('u') { None } else if m.contains('a') { avg } else { marginal.or(avg) };
    let r = factor::apply(&prob, verbose || m.contains('v'), count_only, &presolve_stop, eff);
    if count_only && m.contains('x') {
        std::process::exit(0);
    }
    let Some((q, blocks)) = r else { return prob };
    let n0 = prob.n;
    for s in [&solver::START_SOL, &solver::REF_SOL, &solver::DEBUG_SOL] {
        s.with(|t| {
            if let Some(x) = t.borrow_mut().as_mut() {
                factor::extend_point(x, n0, &blocks);
            }
        });
    }
    q
}

/// [`MEM3_CHAIN`] に段を積み、落ちるときに降ろす
struct Mem3Level(bool);
impl Mem3Level {
    fn push(p: &MipProblem, params: &MipParams, ps: Option<Mem3Ps>) -> Mem3Level {
        if params.submip || !mem3_debug_inc_on() {
            return Mem3Level(false);
        }
        MEM3_CHAIN.with(|c| c.borrow_mut().push((std::rc::Rc::new(p.clone()), ps, params.restarts)));
        Mem3Level(true)
    }
}
impl Drop for Mem3Level {
    fn drop(&mut self) {
        if self.0 {
            MEM3_CHAIN.with(|c| c.borrow_mut().pop());
        }
    }
}

/// 点 `x` の `q` での違反の要約: (最大の違反, その場所, 1e-6 (`is_feasible` と同じ許容誤差) を超える行の数, 列の境界の数, 整数性の数,
/// 違反の大きい行の上位 (行, 違反, 行の長さ))
fn mem3_viol(q: &MipProblem, x: &[f64]) -> (f64, String, usize, usize, usize, Vec<(usize, f64, usize)>) {
    let tol = |b: f64| 1e-6 + 1e-9 * b.abs();
    let (mut v, mut at) = (0.0f64, String::from("-"));
    let (mut nr, mut nc, mut ni) = (0, 0, 0);
    for j in 0..q.n {
        let e = (q.col_lo[j] - x[j]).max(x[j] - q.col_up[j]);
        if e > v {
            v = e;
            at = format!("col {j} [{}, {}] x {:.12e} int {}", q.col_lo[j], q.col_up[j], x[j], q.is_int[j]);
        }
        nc += (x[j] < q.col_lo[j] - tol(q.col_lo[j]) || x[j] > q.col_up[j] + tol(q.col_up[j])) as usize;
        ni += (q.is_int[j] && (x[j] - x[j].round()).abs() > 1e-6) as usize;
    }
    let mut top = Vec::new();
    for (i, row) in q.rows.iter().enumerate() {
        let a = exact_sum(row.iter().map(|&(j, c)| c * x[j]));
        let e = (q.row_lo[i] - a).max(a - q.row_up[i]);
        if e > v {
            v = e;
            at = format!("row {i} [{}, {}] act {:.12e} len {}", q.row_lo[i], q.row_up[i], a, row.len());
        }
        if a < q.row_lo[i] - tol(q.row_lo[i]) || a > q.row_up[i] + tol(q.row_up[i]) {
            nr += 1;
        }
        if e > 1e-7 {
            top.push((i, e, row.len()));
        }
    }
    top.sort_by(|a, b| b.1.total_cmp(&a.1));
    top.truncate(5);
    (v, at, nr, nc, ni, top)
}

/// 診断用 (`ENOMOTO_MIP_MEM3_DEBUG_INC`、一時): 木の求解 (サブ MIP でない) が暫定解 `x` (問題 `tp` の空間、目的値 `z`) を受け取ったとき、
/// 内側の段から順に後処理の手順と尺度で戻し、各段の前処理前の問題での違反と目的値を出す。元の問題まで戻した解は、値が
/// `1` でなければ `<値>_<番号>.txt` に 1 行 1 値で書く (元の問題の列の順。目的は最小化形のまま)
pub(crate) fn mem3_debug_inc(tp: &MipProblem, x: &[f64], z: f64, label: &str, nodes: u64) {
    let chain = MEM3_CHAIN.with(|c| c.borrow().clone());
    if chain.is_empty() {
        return;
    }
    let k = MEM3_COUNT.with(|c| {
        c.set(c.get() + 1);
        c.get()
    });
    let t = outer_elapsed().unwrap_or(f64::NAN);
    let (v, at, nr, nc, ni, top) = mem3_viol(tp, x);
    eprintln!("MEM3_INC #{k} [{label}] node {nodes} t {t:.2}: tree problem (restarts {}): z {z:.10e} obj {:.10e} maxviol {v:.3e} at {at}; viol rows {nr} cols {nc} int {ni}; top {top:?}", chain.last().unwrap().2, exact_objective(tp, x));
    let mut x = x.to_vec();
    for (p, ps, r) in chain.iter().rev() {
        if let Some(ps) = ps {
            for step in ps.0.iter().rev() {
                step.apply(&mut x);
            }
            x = crate::presolve::scaling::unscale_x(&ps.1, &x);
        }
        if x.len() != p.n {
            eprintln!("MEM3_INC #{k}:   level restarts {r}: length {} != n {}", x.len(), p.n);
            return;
        }
        let (v, at, nr, nc, ni, top) = mem3_viol(p, &x);
        eprintln!(
            "MEM3_INC #{k}:   level restarts {r} (before its presolve, {} rows): obj {:.10e} maxviol {v:.3e} at {at}; viol rows {nr} cols {nc} int {ni}; feasible {}; top {top:?}",
            p.m,
            exact_objective(p, &x),
            p.is_feasible(&x, 1e-6)
        );
    }
    if let Some(f) = env_str!("ENOMOTO_MIP_MEM3_DEBUG_INC").filter(|v| *v != "1") {
        let s: String = x.iter().map(|v| format!("{v:.17e}\n")).collect();
        let _ = std::fs::write(format!("{f}_{k}.txt"), s);
    }
}

/// `ENOMOTO_MIP_RENS_RESUME` ([`solver::rens_resume_on`]): このスレッドに一時停止の合図 ([`solver::RESUME_LINK`]) があれば取り出し、
/// 一時停止のときの結果 (前処理の後の問題の解) を後処理で元の問題 `p` の空間に戻してから渡す手続きを [`solver::RESUME_HOOK`] に置く
/// (次に作る求解が取り出す)。後処理した解が `p` で実行不能なら解なしとして渡す (終わりの後処理の、前処理なしの解き直しはしない)。
/// 成分分解 (`ENOMOTO_MIP_COMPSPLIT` の `r`、[`compsplit`]) の成分の求解も、根だけの段で一時停止させるのにこれを使う。
fn install_resume_hook(p: &MipProblem, params: MipParams, ps: Option<std::rc::Rc<(Vec<crate::presolve::PostsolveStep>, crate::presolve::scaling::Scaling)>>) {
    if outer_solve(&params) {
        return;
    }
    // 成分の求解 (サブ MIP でない段) は成分分解の専用の欄から取る (前処理・根のヒューリスティクスのサブ MIP が先に取らないように)
    let comp = !params.submip && compsplit::in_child();
    let link = if comp { compsplit::COMP_LINK.with(|s| s.borrow_mut().take()) } else { solver::RESUME_LINK.with(|s| s.borrow_mut().take()) };
    let Some(link) = link else { return };
    // 成分の求解では、一時停止に使わないまま手続きが捨てられたら (根の再スタートで求解を作り直すとき) 合図をこのスレッドに戻し、
    // 再スタートの後の求解が自分の後処理で手続きを置き直せるようにする (一時停止に使った後は戻さない: 2 回目の一時停止には
    // 呼び出し側が応じない)。サブ MIP (RENS) の振る舞いは変えない
    struct LinkHolder(Option<solver::ResumeChild>, bool);
    impl Drop for LinkHolder {
        fn drop(&mut self) {
            if self.1 {
                if let Some(l) = self.0.take() {
                    compsplit::COMP_LINK.with(|s| *s.borrow_mut() = Some(l));
                }
            }
        }
    }
    let mut holder = LinkHolder(Some(link), comp);
    let p = p.clone();
    let hook: solver::ResumeHook = Box::new(move |mut r: solver::MipResult| {
        if let Some(xr) = r.x.take() {
            let x = match &ps {
                Some(ps) => {
                    let mut x = xr;
                    for step in ps.0.iter().rev() {
                        step.apply(&mut x);
                    }
                    crate::presolve::scaling::unscale_x(&ps.1, &x)
                }
                None => xr,
            };
            if p.is_feasible(&x, 1e-6) {
                r.objective = Some(p.objective(&x));
                r.x = Some(x);
            } else {
                r.objective = None;
            }
        }
        let link = holder.0.take()?;
        link.pause(r)
    });
    solver::RESUME_HOOK.with(|s| *s.borrow_mut() = Some(hook));
}

thread_local! {
    /// `ENOMOTO_MIP_FEAS_FJ_EARLY` ([`feas_fj_early_on`]): 前処理の中の早めの FJ の (スレッドの数, 時間の上限 (秒))。最初の求解の
    /// 前処理の前に置き、前処理の後に消す (サブ MIP・再スタートでは置かない)
    static FEAS_FJ_EARLY: std::cell::Cell<Option<(usize, f64)>> = const { std::cell::Cell::new(None) };
    /// 早めの FJ が見つけた解 (その時点の前処理後の問題の空間)。[`solve_problem_inner`] が取り出し、木を解かずに最適で終える
    static FEAS_FJ_SOL: std::cell::RefCell<Option<Vec<f64>>> = const { std::cell::RefCell::new(None) };
    /// 試作 `ENOMOTO_MIP_VBCLQ` の `e`: かけ直しの前処理の中 (固定の後) では、もう一度かけない
    static VBCLQ_E_ACTIVE: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// 試作 `ENOMOTO_MIP_VBCLQ` の `e`: 前処理の中で見つけた暫定解 (列の番号は前処理の前と同じ)。前処理の後で開始解にする
    static VBCLQ_E_SOL: std::cell::RefCell<Option<Vec<f64>>> = const { std::cell::RefCell::new(None) };
    /// [`VBCLQ_E_SOL`] の解の値 (VB01 が前処理の途中の問題で測った値)。`VBCLQ_E_SOL` の点は前処理の途中の問題の空間 (消した列は 0 など) なので、
    /// 元の問題の目的で測り直すと値が合わない。試作 `HYBRID` の `e` の比べに使う
    static VBCLQ_E_Z: std::cell::Cell<f64> = const { std::cell::Cell::new(f64::INFINITY) };
}

/// `ENOMOTO_MIP_FEAS_FJ_EARLY` (既定 `fl`、`=0` で使わない。flbgx として既定にした: analysis/flbgx_default_20261102.md): 実行可能性問題 (前処理後の目的関数が全部 0) では、前処理の LP による固定
/// ([`lp_probe`]) の前に、種を変えた FJ2 をスレッドの数だけ並べて回す ([`feas_fj_early`])。見つかればどの実行可能解も最適なので、
/// 残りの前処理 (LP による固定・プロービング・クリーク行の拡張・対称性) も根の LP も飛ばして最適で終える。
/// ns1116954 (4 スレッド・60 秒) は既定で 27〜33 秒のうち、前処理の LP による固定が 11〜13 秒 (固定 0)、根の LP の解き直しが 12 秒で、
/// FJ のスレッドは根の LP の途中で解を見つけているのに主が根の LP の終わりまで受け取らない (analysis/ns1116954_20261101.md)
thread_local! {
    /// 根の緩和が非有界のときの実行可能性の問題 ([`solver::Solver::resolve_unbounded_root`]) を解いている間だけ真。早めの FJ/Local-MIP
    /// ([`feas_fj_early_on`]、時間の上限がなければ 10 秒) を飛ばす: 整数解のない問題ではそれだけ空回りしていた (slack240 で 10 秒)
    pub(crate) static UNB_CHECK: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

pub(crate) fn feas_fj_early_on() -> bool {
    env_def!("ENOMOTO_MIP_FEAS_FJ_EARLY", "fl").is_some()
}

/// `ENOMOTO_MIP_FEAS_FJ_EARLY=fl` (既定): 早めの探索で FJ2 と Local-MIP を並べる ([`feas_fj_lmip_early`])。ほかの値 (`=1`) は FJ2 だけ
fn feas_fj_early_lmip() -> bool {
    env_def!("ENOMOTO_MIP_FEAS_FJ_EARLY", "fl") == Some("fl")
}

/// 早めの FJ ([`feas_fj_early_on`]) の本体: `threads` 本のスレッドで種を変えた FJ2 を `cap` 秒まで繰り返し、どれかが実行可能解を
/// 見つけたら全部止めて返す。種は FJ のスレッド ([`heuristics::fj_search`]) と重ならないようにずらす
fn feas_fj_early(prob: &MipProblem, threads: usize, cap: f64, verbose: bool) -> Option<Vec<f64>> {
    use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
    let t0 = std::time::Instant::now();
    let stop = AtomicBool::new(false);
    let tries = AtomicU64::new(0);
    let found: std::sync::Mutex<Option<Vec<f64>>> = std::sync::Mutex::new(None);
    // 前処理の期限 ([`presolve_stop`]) はスレッド局所なので、ここで読んで渡す
    let deadline = PRESOLVE_DEADLINE.with(|d| d.get());
    let base = tunable!("ENOMOTO_T_MIP_FEAS_FJ_EARLY_SEED", 0u64, u64).wrapping_mul(0xD1B5_4A32_D192_ED03) ^ 0x2545_F491_4F6C_DD1D;
    std::thread::scope(|s| {
        for t in 0..threads.max(1) {
            let (stop, tries, found) = (&stop, &tries, &found);
            s.spawn(crate::mip::domain::own(move || {
                let mut k = 0u64;
                loop {
                    let left = cap - t0.elapsed().as_secs_f64();
                    if stop.load(Ordering::Relaxed) || left <= 0.05 || deadline.is_some_and(|d| std::time::Instant::now() >= d) {
                        break;
                    }
                    let seed = base.wrapping_add((t as u64 + k * threads.max(1) as u64).wrapping_mul(0x9E37_79B9_7F4A_7C15));
                    tries.fetch_add(1, Ordering::Relaxed);
                    if let Some(x) = fj::fj2_search(prob, &prob.col_lo, &prob.col_up, left, seed, Some(stop)) {
                        if prob.is_feasible(&x, 1e-6) {
                            let mut g = found.lock().unwrap();
                            if g.is_none() {
                                *g = Some(x);
                            }
                            stop.store(true, Ordering::Relaxed);
                            break;
                        }
                    }
                    k += 1;
                }
            }));
        }
    });
    let r = found.into_inner().unwrap();
    if verbose {
        eprintln!(
            "MIP: presolve: early FJ for the feasibility problem: {} threads, {} tries, found {} ({:.2}s, cap {cap:.2}s)",
            threads.max(1),
            tries.load(Ordering::Relaxed),
            r.is_some(),
            t0.elapsed().as_secs_f64()
        );
    }
    r
}

/// 早めの探索の FJ2 と Local-MIP を並べる形 (`ENOMOTO_MIP_FEAS_FJ_EARLY=fl`、[`feas_fj_early_on`])。FJ が苦手で Local-MIP が得意な
/// 実行可能性問題もあるので、`threads` 本を FJ 3 対 Local-MIP 1 に分け (Local-MIP は 4 分の 1 の切り捨て、少なくとも 1 本。
/// 4 本なら FJ 3 + Local-MIP 1、8 本なら 6 + 2)、FJ 側で種を変えた FJ2 を繰り返し、残りで種を変えた Local-MIP
/// (連鎖の手あり、[`localmip::LocalMip`]) を回す。どれかが実行可能解を見つけたら止めの合図で全部止めて返す。
/// - スレッドが 1 本なら 1 本の中で交互に回す: FJ2 を 1 回、Local-MIP を `ENOMOTO_T_MIP_FEAS_EARLY_LMIP_SLICE` (0.2) 秒ずつ続きから。
/// - 時間の上限は `cap` 秒と前処理の期限 ([`PRESOLVE_DEADLINE`]) の早い方。Local-MIP は 16 手ごとにそれと止めの合図を見る。
///   Local-MIP の初期化 (行の左辺の計算・集合の行の表) は止めを見ないので、始める前に一度見る。
/// - FJ2 は止めの合図が立った後に LP 修復をしない (`fj::SKIP_REPAIR_ON_STOP`、[`heuristics::fj_lmip_mix`] と同じ)。
/// - 問題は `=1` と同じ (前処理後、LP による固定の前。FJ_P3 の前処理はかけない)。
/// `ENOMOTO_MIP_FEAS_NORETRY` (analysis/rootlp_20261120): 目的が全て 0 の問題 (実行可能性問題) で、前処理の早めの
/// FJ/Local-MIP ([`feas_fj_lmip_early`]) が解なしで上限まで回ったら、根の後のやり直し (solver の `robust_fj_retry`) を回さない。
/// fhnw-binpack4-4 (実行不能) は 4 スレッドで早めの探索 60 秒・やり直し 30 秒・木 17 秒。解ける実行可能性問題 (fhnw-binpack4-48・
/// neos-3004026-krka・ns1116954) は早めの探索が 3〜51 秒で解を見つけ、やり直しが見つけた記録はない (analysis/hang_20261117 の F)
///
/// **2026-11-20 から既定 (`=0` で以前の形、やり直しを回す)。** F の計測 (目的が全て 0 の 11 問 × 種 1〜3、NO_CHAIN と合わせて): 4 スレッド 17/17・
/// −24.9% [−39.2, −7.2]、1 スレッド 15/15・−71.2% [−92.0, −27.4]、全種で遅い問題なし (analysis/rootlp_20261120)
pub(crate) fn feas_noretry_on() -> bool {
    env_def!("ENOMOTO_MIP_FEAS_NORETRY", "1").is_some()
}

thread_local! {
    /// [`feas_noretry_on`]: この求解の早めの探索が解なしで上限まで回った (最初の求解の始めに消す)
    pub(crate) static FEAS_EARLY_DRY: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

pub(crate) fn feas_fj_lmip_early(prob: &MipProblem, threads: usize, cap: f64, verbose: bool) -> Option<Vec<f64>> {
    feas_fj_lmip_early_salt(prob, threads, cap, verbose, 0)
}

/// [`feas_fj_lmip_early`] の種をずらせる形 (`salt` = 0 なら同じ)。試作 `ENOMOTO_MIP_ROBUST` の `f` (根を暫定解なしで終えるときの
/// 追加の FJ・Local-MIP、[`solver::robust`]) が、最初の早めの探索と重ならない種で回すのに使う
pub(crate) fn feas_fj_lmip_early_salt(prob: &MipProblem, threads: usize, cap: f64, verbose: bool, salt: u64) -> Option<Vec<f64>> {
    feas_fj_lmip_early_from(prob, threads, cap, verbose, salt, None, false)
}

/// [`feas_fj_lmip_early_salt`] に出発点を付けた形 (試作 `ENOMOTO_MIP_FP_STAGE3_LS`、[`heuristics`] の `fp_stage3`)。
/// `start` があれば、FJ2 は毎回その点から ([`fj::fj2_search_from`])、Local-MIP もその点から始める ([`localmip::LocalMip::set_start`]、
/// Local-MIP の中のやり直しもこの点に戻る)。`until_restart` なら、Local-MIP が自分のやり直しの判断 (改善のない手数
/// `ENOMOTO_T_MIP_LOCALMIP_RESTART`) に着いたところで止める (出発点の周りで行き詰まった印。1 本のときだけ見る)
pub(crate) fn feas_fj_lmip_early_from(prob: &MipProblem, threads: usize, cap: f64, verbose: bool, salt: u64, start: Option<&[f64]>, until_restart: bool) -> Option<Vec<f64>> {
    use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
    use std::time::{Duration, Instant};
    let t0 = Instant::now();
    let threads = threads.max(1);
    // `ENOMOTO_T_MIP_FEAS_EARLY_LMIP_THREADS`: Local-MIP のスレッドの数 (既定は 4 分の 1 の切り捨てで少なくとも 1 本 = FJ 3 対
    // Local-MIP 1。半分ずつ (4 本で 2 + 2) は ns1116954 で 58 秒、3 + 1 は 6 秒 (analysis/feas_early_lmip_20261102.md)。
    // スレッドが 1 本なら交互)
    // 試作 `ENOMOTO_MIP_FEAS_EARLY_MIX` (既定では使わない。analysis/speedup_20261204 の 9 節): 2 本以上でも、各スレッドが 1 本のときと同じ
    // 手順 (FJ2 を 1 回と Local-MIP の 1 切れを交互、上限 `cap`) を自分の種で回す (スレッド数によらない形。予算は割らない)。
    // 既定の 2 本以上の形 (FJ 3 本 + Local-MIP 1 本、1 本ごとに `cap`) は、FJ と Local-MIP の手間の数えのずれ (Local-MIP の見当が
    // 問題により実時間の 0〜19 倍) で、1 本のときと探索の配分が変わる (fhnw-binpack4-4: 1 本は 6.5 秒、4 本の FJ は 33 秒回る)
    let mix = threads > 1 && env_str!("ENOMOTO_MIP_FEAS_EARLY_MIX").is_some_and(|v| v != "0");
    let n_fj = if threads == 1 { 1 } else if mix { threads } else { threads - tunable!("ENOMOTO_T_MIP_FEAS_EARLY_LMIP_THREADS", (threads / 4).max(1), usize).min(threads) };
    // `ENOMOTO_MIP_ZEROSIDE` の子が止められた後なら回さない (止めの後は下の `helper` の札が付かず、立てるスレッドから合図が見えない)
    let stop = AtomicBool::new(zeroside::stopped());
    let (fj_tries, lm_steps) = (AtomicU64::new(0), AtomicU64::new(0));
    // 見つけた解と、見つけた方 (1 = FJ、2 = Local-MIP) と時刻
    let found: std::sync::Mutex<Option<(Vec<f64>, u8, f64)>> = std::sync::Mutex::new(None);
    let deadline = PRESOLVE_DEADLINE.with(|d| d.get());
    // 試作 `ENOMOTO_MIP_TICKS` の `f` ([`ticks_on`]): 1 本のときは、全体の上限と Local-MIP の 1 切れを手間 ([`crate::ticks`]) で数え、
    // 時間は 10 倍の安全網にする。FJ・Local-MIP の交互の回し方が時刻によらなくなる。
    // ただし前処理の期限 (= 求解の時間の上限) は安全網の中でも守る (期限に掛かるのは時間の上限で止まるときだけなので、決定性は崩さない)。
    // 見なかった版では、根の後のやり直し ([`solver`] の robust の `g`、実行可能性問題は残りの 0.5 = cap 155 秒) の安全網が 1550 秒になり、
    // 手間の数えが実時間の約 5 分の 1 だった fhnw-binpack4-4 の 1 スレッドが時間の上限 600 秒を越えて 900 秒で kill された
    // (analysis/hang_20261117/README.md)。`ENOMOTO_MIP_FEAS_EARLY_NO_DEADLINE` で見ない (直す前と同じ、切り分け用)
    // `ENOMOTO_MIP_PAR4` の `f` (既定、[`solver::par4`]): 2 本以上でも、1 本ごとに同じ手間の期限を置く (時間は 10 倍の安全網)
    let tk_f = ticks_on('f') && (threads == 1 || solver::par4('f'));
    // 試作 `ENOMOTO_MIP_FEAS_EARLY_SPLIT` (既定では使わない、`=1` で使う。analysis/speedup_20261204 の 5 節・7.4): 2 本以上のとき、
    // 1 本ごとの手間の期限を `cap / threads` にする (全体の手間は 1 本のときと同じ `cap`、スレッド数によらない)。
    // 既定では 1 本ごとに `cap` を丸ごと持ち、全体の手間はスレッド数倍 (fhnw-binpack4-4 は実行不能で、1 本 6.5 秒・4 本 35.7 秒)。
    // 2026-12-04 に一度既定にしたが、P の 4T で ns1116954 が 2.5 倍遅くなり (割った予算では FJ が解を見つける前に止まる。1 本は解けない)、
    // 並列の利点を消すので外した (利用者の判断)。fhnw-binpack4-4 の遅れの元は FJ の手間の数えが実時間より遅いこと (同 8 節)
    let per_thread = if threads > 1 && env_str!("ENOMOTO_MIP_FEAS_EARLY_SPLIT").is_some_and(|v| v != "0") { cap.max(0.0) / threads as f64 } else { cap.max(0.0) };
    // 試作 `ENOMOTO_MIP_HEURBAL` の `4` ([`heurbal::Outside`]): 解がない間は、証明の側の手間の残りを 1 本ごとの期限にする
    let bal = heurbal::outside_left().map(|l| l * 1e-9).filter(|_| tk_f);
    let bal_cut = bal.is_some_and(|b| b < per_thread);
    let (per_thread, tk_cap) = bal.map_or((per_thread, cap.max(0.0)), |b| (per_thread.min(b), cap.max(0.0).min(b)));
    // スレッドごとの手間のうち一番多いもの
    let most = AtomicU64::new(0);
    // `ENOMOTO_MIP_FJSTALL`: Local-MIP の違反の最小と、そこに着いた歩み・歩みの合計 (何本かあれば最小の一番小さいもの)
    let viol = std::sync::Mutex::new((usize::MAX, 0u64, 0u64));
    let put_viol = |l: &localmip::LocalMip| {
        let mut g = viol.lock().unwrap();
        if l.res.least_viol < g.0 {
            *g = (l.res.least_viol, l.res.viol_step, l.res.steps);
        }
    };
    let t_end = if tk_f {
        let safe = if solver::det1t_nonet() { solver::net_at(1e6) } else { t0 + Duration::from_secs_f64(10.0 * cap.max(0.0)) };
        match deadline {
            Some(d) if env_str!("ENOMOTO_MIP_FEAS_EARLY_NO_DEADLINE").is_none() => d.min(safe),
            _ => safe,
        }
    } else {
        deadline.map_or(t0 + Duration::from_secs_f64(cap.max(0.0)), |d| d.min(t0 + Duration::from_secs_f64(cap.max(0.0))))
    };
    let slice = tunable!("ENOMOTO_T_MIP_FEAS_EARLY_LMIP_SLICE", 0.2, f64).max(0.01);
    let base = tunable!("ENOMOTO_T_MIP_FEAS_FJ_EARLY_SEED", 0u64, u64).wrapping_mul(0xD1B5_4A32_D192_ED03) ^ 0x2545_F491_4F6C_DD1D;
    let base = if salt == 0 { base } else { base ^ salt.wrapping_mul(0x94D0_49BB_1331_11EB) };
    let done = |x: Vec<f64>, who: u8| {
        let mut g = found.lock().unwrap();
        if g.is_none() {
            *g = Some((x, who, t0.elapsed().as_secs_f64()));
        }
        stop.store(true, Ordering::Relaxed);
    };
    // `ENOMOTO_MIP_ZEROSIDE` ([`zeroside::helper`]): 子の中では、ここで立てるスレッドも本体と番を守る
    let zs = if threads == 1 { zeroside::helper() } else { None };
    let over = || (zs.is_some() && zeroside::pause()) || stop.load(Ordering::Relaxed) || Instant::now() + Duration::from_millis(50) >= t_end || (tk_f && crate::ticks::over());
    std::thread::scope(|s| {
        let zs = &zs;
        let mut hs = Vec::with_capacity(threads);
        for t in 0..threads {
            let (fj_tries, lm_steps, done, over, stop, most, put_viol) = (&fj_tries, &lm_steps, &done, &over, &stop, &most, &put_viol);
            hs.push(s.spawn(crate::mip::domain::own(move || {
                if let Some(z) = zs {
                    z.enter();
                }
                let tk_all0 = crate::ticks::total_quiet();
                fj::SKIP_REPAIR_ON_STOP.with(|c| c.set(true));
                let fj_seed = |k: u64| base.wrapping_add((t as u64 + k * n_fj as u64).wrapping_mul(0x9E37_79B9_7F4A_7C15));
                let fj_once = |k: u64| -> bool {
                    let left = t_end.saturating_duration_since(Instant::now()).as_secs_f64();
                    fj_tries.fetch_add(1, Ordering::Relaxed);
                    match fj::fj2_search_from(prob, &prob.col_lo, &prob.col_up, start, left, fj_seed(k), Some(stop)) {
                        Some(x) if prob.is_feasible(&x, 1e-6) => {
                            done(x, 1);
                            true
                        }
                        _ => false,
                    }
                };
                let lm_seed = base ^ 0x6A09_E667_F3BC_C909 ^ ((t as u64 + 1).wrapping_mul(0xBF58_476D_1CE4_E5B9));
                // `ENOMOTO_MIP_FEAS_EARLY_LMIP_NO_CHAIN` (2026-11-20 から既定、`=0` で連鎖の手を使う以前の形。analysis/rootlp_20261120 の 1・3 節):
                // 連鎖の手を使わない。連鎖の手は 1 手が重く手間の数えが実時間の約 1/7 で、fhnw-binpack4-48 は連鎖なしの方が速く解を見つける
                // (1 スレッド 51 → 0.2 秒)。目的が全て 0 の 11 問の計測 (F、ENOMOTO_MIP_FEAS_NORETRY と合わせて) で 4 スレッド −24.9%・1 スレッド −71.2%
                let chain = env_def!("ENOMOTO_MIP_FEAS_EARLY_LMIP_NO_CHAIN", "1").is_none();
                let lm_new = || {
                    if over() {
                        return None;
                    }
                    let ti = Instant::now();
                    let mut r = localmip::LocalMip::new(prob, &prob.col_lo, &prob.col_up, lm_seed, chain);
                    if let (Some(l), Some(x)) = (r.as_mut(), start) {
                        l.set_start(x);
                    }
                    if verbose {
                        eprintln!("MIP:   early Local-MIP thread {t}: initialized in {:.2}s", ti.elapsed().as_secs_f64());
                    }
                    r
                };
                // Local-MIP を `until` まで続きから回す。見つけたら真
                let lm_run = |lm: &mut localmip::LocalMip, until: Instant| -> bool {
                    let before = lm.res.steps;
                    lm.run(until.min(t_end), Some(stop), &|_| {});
                    lm_steps.fetch_add(lm.res.steps.saturating_sub(before), Ordering::Relaxed);
                    match lm.res.best.take() {
                        Some(x) if prob.is_feasible(&x, 1e-6) => {
                            done(x, 2);
                            true
                        }
                        _ => false,
                    }
                };
                if threads == 1 || mix {
                    // 1 本 (と `mix` の各スレッド): FJ2 を 1 回と Local-MIP の 1 切れを交互に (`f` なら全体の上限は手間の期限)
                    let _tk_all = tk_f.then(|| crate::ticks::budget_guard(tk_cap * 1e9));
                    // 連鎖の手の手間も数える (数えないと Local-MIP の手間が実時間の 1/8 程度になり、上限の数倍回る。
                    // `ENOMOTO_MIP_FEAS_EARLY_NO_CHAIN_TICKS` で数えない (直す前と同じ、切り分け用))
                    let _tk_chain = (tk_f && env_str!("ENOMOTO_MIP_FEAS_EARLY_NO_CHAIN_TICKS").is_none()).then(localmip::count_chain_guard);
                    let mut lm = lm_new();
                    let mut k = 0u64;
                    // 診断 (ログ): FJ と Local-MIP の実時間と手間 ([`crate::ticks::total`]、1 手間 ≒ 1 ns のつもり) の合計
                    let mut diag = [0.0f64; 4];
                    let mut timed = |i: usize, f: &mut dyn FnMut() -> bool| -> bool {
                        let (ti, ki) = (Instant::now(), crate::ticks::total());
                        let r = f();
                        diag[i] += ti.elapsed().as_secs_f64();
                        diag[i + 1] += (crate::ticks::total() - ki) * 1e-9;
                        r
                    };
                    while !over() {
                        if timed(0, &mut || fj_once(k)) {
                            break;
                        }
                        k += 1;
                        if let Some(l) = lm.as_mut().filter(|l| !l.done) {
                            let _tk_slice = tk_f.then(|| crate::ticks::budget_guard(slice * 1e9));
                            let until = if tk_f { t_end } else { Instant::now() + Duration::from_secs_f64(slice) };
                            if !over() && timed(2, &mut || lm_run(l, until)) {
                                break;
                            }
                        }
                        if until_restart && lm.as_ref().is_none_or(|l| l.done || l.restarts() > 0) {
                            break;
                        }
                    }
                    if let Some(l) = lm.as_ref() {
                        put_viol(l);
                    }
                    if verbose {
                        eprintln!(
                            "MIP:   early FJ/Local-MIP (1 thread): FJ {:.2}s ({:.2}s in ticks), Local-MIP {:.2}s ({:.2}s in ticks), budget in ticks {}",
                            diag[0], diag[1], diag[2], diag[3], tk_f
                        );
                    }
                } else if t < n_fj {
                    // `PAR4` の `f`: このスレッドの手間の期限 (`per_thread`、連鎖の手も数える)
                    let _tk_all = tk_f.then(|| crate::ticks::budget_guard(per_thread * 1e9));
                    let mut k = 0u64;
                    while !over() {
                        if fj_once(k) {
                            break;
                        }
                        k += 1;
                    }
                } else if let Some(mut lm) = {
                    // `PAR4` の `f`: Local-MIP のスレッドも手間の期限で止める (連鎖の手の手間も数える)
                    lm_new()
                } {
                    let _tk_all = tk_f.then(|| crate::ticks::budget_guard(per_thread * 1e9));
                    let _tk_chain = (tk_f && env_str!("ENOMOTO_MIP_FEAS_EARLY_NO_CHAIN_TICKS").is_none()).then(localmip::count_chain_guard);
                    // Local-MIP は中でやり直し (restart) をするので、上限まで 1 本を回し続ける
                    // 試作 `ENOMOTO_MIP_ROBUST` のやり直し (`salt != 0`) では `slice` ごとに見つけたかを見る。1 本で回し続けると、
                    // 途中で実行可能解を見つけても上限まで改善を続けてから返す (blend2 の 4 スレッド: 見つけたのに 6 秒使い切る)
                    let piece = |now: Instant| if salt == 0 { t_end } else { now + Duration::from_secs_f64(slice) };
                    while !over() && !lm.done {
                        if lm_run(&mut lm, piece(Instant::now())) {
                            break;
                        }
                    }
                    put_viol(&lm);
                    if verbose {
                        eprintln!(
                            "MIP:   early Local-MIP thread {t}: {} steps, least violated rows {}, chain moves {} (mean length {:.1}), {:.2}s",
                            lm.res.steps,
                            lm.res.least_viol,
                            lm.res.pair_moves,
                            lm.res.chain_len as f64 / lm.res.pair_moves.max(1) as f64,
                            t0.elapsed().as_secs_f64()
                        );
                    }
                }
                fj::SKIP_REPAIR_ON_STOP.with(|c| c.set(false));
                most.fetch_max((crate::ticks::total_quiet() - tk_all0) as u64, Ordering::Relaxed);
                if let Some(z) = zs {
                    z.leave();
                }
            })));
        }
        // 根のヒューリスティクスの中なら、待つ間に LCG の専用スレッドが閉じたら止める
        if let Some(c) = lcgthread::watched() {
            while !hs.iter().all(|h| h.is_finished()) {
                if c.load(Ordering::Acquire) {
                    stop.store(true, Ordering::Relaxed);
                    break;
                }
                std::thread::sleep(Duration::from_millis(2));
            }
        }
    });
    if let Some(z) = zs {
        z.joined();
    }
    let r = found.into_inner().unwrap();
    let v = *viol.lock().unwrap();
    fjstall::set_last(v.0, v.1, v.2);
    fjstall::FEAS_WORK.with(|c| c.set(most.load(Ordering::Relaxed) as f64 * 1e-9));
    heurbal::note_outside(most.load(Ordering::Relaxed) as f64);
    // `ENOMOTO_MIP_FEAS_NORETRY` ([`feas_noretry_on`]): 最初の早めの探索 (`salt` = 0) が解なしで上限まで回ったか (`HEURBAL` で切ったなら上限までは
    // 回っていないので、根の後のやり直しに続きを任せる)
    if salt == 0 {
        FEAS_EARLY_DRY.with(|f| f.set(r.is_none() && !bal_cut));
    }
    if verbose && bal.is_some() {
        eprintln!("MIP: HEURBAL: {:.3}s of work left per thread for this search, used {:.3}s (cut {bal_cut})", bal.unwrap_or(0.0), most.load(Ordering::Relaxed) as f64 * 1e-9);
    }
    if verbose {
        eprintln!(
            "MIP: presolve: early FJ/Local-MIP for the feasibility problem: {threads} threads (FJ {n_fj}, Local-MIP {}), FJ {} tries, Local-MIP {} steps, found {} by {} ({:.2}s, cap {cap:.2}s)",
            if threads == 1 { 1 } else { threads - n_fj },
            fj_tries.load(Ordering::Relaxed),
            lm_steps.load(Ordering::Relaxed),
            r.is_some(),
            r.as_ref().map_or("none", |f| ["none", "FJ", "Local-MIP"][f.1 as usize]),
            r.as_ref().map_or(t0.elapsed().as_secs_f64(), |f| f.2),
        );
    }
    r.map(|f| f.0)
}

thread_local! {
    /// [`quick_probe_fixings`] の後の前処理のかけ直しの中か (早めのプロービング。かけ直しの中では行わない)。
    static QUICK_PROBE_ACTIVE: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// [`tighten_vubs`] の後の前処理のかけ直しの中か (`ENOMOTO_MIP_TIGHTEN_VUBS`、かけ直しの中ではもう締めない)
    static VUBS_ACTIVE: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// [`presolve_mip`] の 行をまとめた後のかけ直し (`ENOMOTO_MIP_NO_MERGE_REPRESOLVE` で使わない) の 2 回目の前処理の中か。
    static MERGE_REPRESOLVING: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// [`presolve_mip`] の `ENOMOTO_MIP_DOMCOL` のかけ直しの中か。
    static DOMCOL_REPRESOLVING: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// [`presolve_mip`] の `ENOMOTO_MIP_SPARSIFY` のかけ直しの中か。
    static SPARSIFY_REPRESOLVING: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// [`probe`] が見つけた同値な 0-1 列の組 (j, k, 否定か) (`ENOMOTO_MIP_NO_PROBE_EQUIV` で使わない)。
    static PROBE_EQUIV: std::cell::RefCell<Vec<(usize, usize, bool)>> = const { std::cell::RefCell::new(Vec::new()) };
    /// 同値な列による前処理のかけ直しの深さ。
    static PROBE_EQUIV_DEPTH: std::cell::Cell<usize> = const { std::cell::Cell::new(0) };
    /// `ENOMOTO_MIP_PREGD` の `e` ([`prr_early_return`]、既定で使う): 代入のかけ直しの間、プロービングをしない
    static EQUIV_NOPROBE: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// [`tighten_coefficients`] が許容誤差の範囲で冗長として縮めなかった係数の数 (ログ用)
    static COEF_TIGHTEN_SKIPPED: std::cell::Cell<usize> = const { std::cell::Cell::new(0) };
    /// 再スタート後の求解の前処理の間か ([`probe`] の `ENOMOTO_MIP_PROBE_EQUIV2_RESTART` などの判定)
    static RESTART_PRESOLVE: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

thread_local! {
    /// 今の求解 (再スタートを含む) で使う完全オービトープ ([`add_symmetry_rows`] が置き、外側の求解の終わりに消す)。
    pub(crate) static ORBITOPES: std::cell::RefCell<Option<std::rc::Rc<Vec<symmetry::Orbitope>>>> = const { std::cell::RefCell::new(None) };
    /// 対称性の行・固定を加える前の問題 (同じく外側の求解の終わりに消す)。
    pub(crate) static SYM_ORIG: std::cell::RefCell<Option<std::sync::Arc<MipProblem>>> = const { std::cell::RefCell::new(None) };
    /// lex-leader の行を作った生成元 (`ENOMOTO_MIP_SYM_LEX_CANON` でヒューリスティクスの解を写すのに使う。同じく消す)。
    pub(crate) static SYM_LEX_GENS: std::cell::RefCell<Option<std::rc::Rc<Vec<Vec<usize>>>>> = const { std::cell::RefCell::new(None) };
    /// 試作 `ENOMOTO_MIP_SYM_SST=x` ([`sym_sst_x`]): SST の行を作った段 (ヒューリスティクスの解を SST の行を満たす代表に写すのに使う。同じく消す)。
    pub(crate) static SYM_SST_CHAIN: std::cell::RefCell<Option<std::rc::Rc<Vec<symmetry::SstLevel>>>> = const { std::cell::RefCell::new(None) };
    /// orbital fixing の生成元 ([`sym_of`]。lex-leader の行の代わり。再スタートの後は [`symmetry::verify_generators`] で
    /// 確かめ直したものに置き換える。同じく消す)。
    pub(crate) static SYM_OF_GENS: std::cell::RefCell<Option<std::rc::Rc<Vec<Vec<usize>>>>> = const { std::cell::RefCell::new(None) };
    /// 試作 `ENOMOTO_MIP_LCGSYM` ([`hybrid::lcgsym`]): 検出した生成元の全部 (オービトープ・lex-leader の行の分も含む)。全体の LCG が
    /// 問題と始めの定義域で確かめ直してから使う ([`lcg::Engine::set_symmetry`])。同じく消す。
    pub(crate) static SYM_ALL_GENS: std::cell::RefCell<Option<std::rc::Rc<Vec<Vec<usize>>>>> = const { std::cell::RefCell::new(None) };
    /// 根のカットの像を作る生成元 ([`sym_cuts`]。根の時点で対称性を崩す処理がないときだけ置く。同じく消す)。
    pub(crate) static SYM_CUT_GENS: std::cell::RefCell<Option<std::rc::Rc<Vec<Vec<usize>>>>> = const { std::cell::RefCell::new(None) };
}

/// `ENOMOTO_MIP_SYM_CUTS` (試作、既定では使わない): 再スタート前の根のカットを、検出した対称性の生成元で写した像もカットプールに入れ、
/// 違反していれば次のラウンドの候補にする。同じ形のブロック (箱・機械) が多数ある問題では、50 本ずつ切っても LP が切られていない
/// 別のブロックに移るだけで下界が動かないことがある (neos-3381206-awhea)。像が正しいのは、カットが対称な問題 (行・目的関数が生成元で
/// 不変) の改善解の集合で成り立つとき: 根の時点で対称性を崩す処理 (lex-leader の行・静的なオービトープの固定) が入っていなければ、
/// 根のカット (打ち切り値・被約費用による固定を使ったものも、改善解の集合が生成元で閉じているので) の像は正しい。動的な
/// orbitopal fixing・orbital fixing は分枝で固定した列から始めるので根では何も固定しない
pub(crate) fn sym_cuts() -> bool {
    env_str!("ENOMOTO_MIP_SYM_CUTS").is_some()
}

/// 試作 `ENOMOTO_MIP_SYMAVG` (analysis/symavg_20261121/、既定では使わない): 根のカットのループで、選んだカットを対称性の群で平均した 1 本
/// (列 k の係数 = k の軌道の上のカットの係数の和 / 軌道の大きさ、右辺は同じ) を足す。群の元の像の凸結合なので、像が正しい条件
/// ([`sym_cuts`] と同じ: 根の時点で対称性を崩す処理がない) の下で正しい。LP の行が群で不変なら、平均の 1 本を足した LP の値は
/// 像を全部足した LP の値と同じ (不変な LP の最適値は対称な点で取れ、対称な点ではカットとその平均の値が等しい)。
/// `=1`: 平均したカットを次のラウンドで必ず LP に入れる。`=v`: 次のラウンドで今の LP の解を破るときだけ候補にする。
pub(crate) fn sym_avg() -> Option<char> {
    env_str!("ENOMOTO_MIP_SYMAVG").and_then(|v| v.chars().next()).filter(|&c| c != '0')
}

/// 既定 (2026-10-29、`ENOMOTO_MIP_NO_SYM_OF` で以前の lex-leader の行): オービトープにならない対称性を、lex-leader の行 (`x_i - x_k >= 0`) の代わりに探索中の
/// orbital fixing (HiGHS の `StabilizerOrbits::orbitalFixing`) で扱う。行を足さないので LP が重くならず、ヒューリスティクスの
/// 解が対称性の行に反して捨てられることもない。
/// 試作 `ENOMOTO_MIP_SYM_SST`: 対称性を orbital fixing でなく Schreier-Sims の表のカットで扱う ([`symmetry::sst_pairs_except`])
pub(crate) fn sym_sst() -> bool {
    env_str!("ENOMOTO_MIP_SYM_SST").is_some_and(|v| v != "0")
}

/// `ENOMOTO_MIP_SYM_PPLEX` (analysis/scipsym_20261120/、2026-11-20 に既定にした。`=0` で以前の動き): 詰め込みの行に入る対合の多い成分を
/// 2 列の静的な詰め込みオービトープで扱う ([`symmetry::packing_orbisacks`])
pub(crate) fn sym_pplex() -> bool {
    env_def!("ENOMOTO_MIP_SYM_PPLEX", "1").is_some_and(|v| v != "0")
}

/// 試作 `ENOMOTO_MIP_SYM_SST=x` (analysis/sstx_20261119/、既定では使わない): [`sym_sst`] に加えて、ヒューリスティクスの解が SST の行だけに
/// 反するとき、元の問題 (SST の行を足す前) で実行可能なら、SST の段の群で写して行を満たす代表にしてから暫定解にする
/// ([`symmetry::sst_canonicalize`])。写せなければ目的値だけを打ち切りに使う (解は元の問題の解として持つ)。
/// SST を使う実行可能性問題 ([`sym_sst_feas`]) でも同じく写す
/// [`sym_sst_x`] の写しの回数 (外側の求解ごと、全スレッドの和): [写して SST の行を満たした, 写しても行に反した (元の x を暫定解に),
/// 写した解の確かめに落ちた (同じく元の x), 再スタートの後で写せず捨てた, 写しても今の問題で実行不能だが刈り込みの上限より悪い (捨ててよい)]。
/// 1 (写しても反した) は「今の問題 (再スタートの後の固定・カットの行を含む) で実行不能」で、SST の行に反するとは限らない。外側の求解の終わりに `MIP: SST=x:` の行で出す
pub(crate) static SST_X_STATS: [std::sync::atomic::AtomicU64; 5] = [const { std::sync::atomic::AtomicU64::new(0) }; 5];

pub(crate) fn sym_sst_x() -> bool {
    env_str!("ENOMOTO_MIP_SYM_SST").is_some_and(|v| v == "x")
}

/// `ENOMOTO_MIP_SYM_SST_FEAS` (p2inf_20261119、2026-11-19 に既定にした。`=0` で以前の動き): 目的が全部 0 の問題 (実行可能性問題) に限って [`sym_sst`] と同じく
/// SST のカットを使う。SST を orbital fixing の代わりにすると対称性のある最適化問題で遅くなる (hang_20261117 15.2・15.3 節) が、
/// fhnw-binpack4-4 (目的が全部 0) は SST で初めて実行不能を示せる。同じ成分で orbital fixing と混ぜると代表の選び方が食い違うので混ぜない
pub(crate) fn sym_sst_feas() -> bool {
    env_def!("ENOMOTO_MIP_SYM_SST_FEAS", "1").is_some_and(|v| v != "0")
}

pub(crate) fn sym_of() -> bool {
    env_str!("ENOMOTO_MIP_NO_SYM_OF").is_none()
}

/// [`sym_of`] で、再スタートの後の問題 `p` で前の求解の生成元を確かめ直し、成り立つものだけを残す。
/// `ENOMOTO_MIP_HO6_SYMRESTART` の値 `c` (試作、案 C、analysis/slow_coll_20261219/neos-826650.md): 前の段の orbital fixing の生成元のうち、
/// 再スタートの後の問題 `p` で成り立たなくなったものがあれば探し直す ([`sym_of_reverify`] と同じ確かめを前に回す)。
/// 前の段のオービトープ・lex-leader の生成元は見ない (それだけのときは探し直さない)
fn ho6_symrestart_lost(p: &MipProblem, params: &MipParams) -> bool {
    if !env_str!("ENOMOTO_MIP_HO6_SYMRESTART").is_some_and(|v| v.contains('c')) {
        return false;
    }
    let Some(gens) = SYM_OF_GENS.with(|t| t.borrow().clone()) else { return false };
    if gens.is_empty() {
        return false;
    }
    let view = solver::depeq_sym_view(p, params);
    let p = view.as_ref().unwrap_or(p);
    let kept = symmetry::verify_generators(p, &gens).len();
    if params.verbose {
        eprintln!("MIP: symmetry: HO6_SYMRESTART c: {kept} of {} generators hold after the restart{}", gens.len(), if kept < gens.len() { " (detecting again)" } else { "" });
    }
    kept < gens.len()
}

/// `ENOMOTO_MIP_HO6_SYMRESTART` (試作): 再スタートの後に対称性を探し直すか。それまでの段で対称性 (orbital fixing の生成元・
/// lex-leader の生成元・オービトープ) が 1 つも見つかっていないときだけ
fn ho6_symrestart_due() -> bool {
    if env_str!("ENOMOTO_MIP_HO6_SYMRESTART").is_none() {
        return false;
    }
    // 値に `a` があれば (試作、analysis/slow_coll_20261219/neos-826650.md): 前の段で対称性が見つかっていても、再スタートのたびに探し直す
    // (再スタートの根の固定で前の生成元が全部崩れても、HiGHS と同じく今の問題で新しい群を探す)
    if env_str!("ENOMOTO_MIP_HO6_SYMRESTART").is_some_and(|v| v.contains('a')) {
        return true;
    }
    let none = |v: Option<usize>| v.is_none_or(|k| k == 0);
    none(SYM_OF_GENS.with(|t| t.borrow().as_ref().map(|g| g.len()))) && none(SYM_LEX_GENS.with(|t| t.borrow().as_ref().map(|g| g.len()))) && none(ORBITOPES.with(|t| t.borrow().as_ref().map(|o| o.len())))
}

/// `ENOMOTO_MIP_ROWDOM` (2026-12-03 から既定 `1`、`0`・`off` で前の形。analysis/rowdom_20261201・candabl_20261202): 支配される不等式の側を外す。`c` は数えるだけ (問題を変えない)、
/// それ以外 (`1`) は外す
fn rowdom_mode() -> Option<&'static str> {
    env_def!("ENOMOTO_MIP_ROWDOM", "1")
}

/// 試作 `ENOMOTO_MIP_ROWDOM`: ほかの行の側と列の境界から出る不等式の側 ([`crate::presolve::rowdominance::find_dominated_sides`]) を外す。
/// 範囲つきの行は外れた側を無限にし、両側とも無くなった行は消す ([`solver::drop_rows`])。等式の行と、MCF の網 ([`MipProblem::mcf_pre`]) が
/// 使う行は外さない。`mode == "c"` なら数を出すだけで問題は変えない
fn rowdom(p: MipProblem, mode: &str, _verbose: bool) -> MipProblem {
    // 前処理の期限・止めの合図を過ぎていれば回さない (変化なし。square47 の 4T で期限の後 0.18 秒回っていた、analysis/hybrid_20261202 34 節)
    if presolve_stop() {
        return p;
    }
    let t0 = std::time::Instant::now();
    let mut protect = vec![false; p.m];
    if let Some(pre) = p.mcf_pre() {
        for g in &pre.nets {
            for r in g.rows_used() {
                if r < p.m {
                    protect[r] = true;
                }
            }
        }
    }
    // 止める合図 (analysis/rowdom_mem_20261203 4 節。neos-3402454-bohle は組が 85 億あり、285 秒かけて外せる側は 0 だった)。DEPEQ の密 QR
    // (`solver::dependent_equalities`) と同じ形:
    // - 前処理の止めの合図・期限 ([`presolve_stop`])。
    // - 始める前に、見込みの手間 (組ごとの 2 本の行の長さの和の総和) を、この求解の前処理で測った手間あたりの秒 ([`premarg::secs_per_tick`]) で
    //   秒に直し、前処理の期限までの残りの秒を超えるなら始めない。始めた後は、ここまでの歩数と経過秒から残りの秒を見込み、残りを超えるならやめる。
    // - 始める前に、得の上限 (外しうる行の非零の和) ÷ 見込みの手間 が、前処理の限界の効率 ([`premarg::limit`]) を下回るなら始めない。
    // 手間の単位は前処理の手間 ([`crate::ticks::PRE`]) の重みで手間に直す。新しい閾値はない。やめたら何も外さない
    let marg = premarg::limit(p.nnz);
    let wpre = crate::ticks::weight(crate::ticks::PRE);
    // 見込みの時計は比べを始める時点 (始める前の 1 回目の呼び出し) から回す (索引作りなどの前準備の秒を、最初の数組の秒に入れない)
    let mut t_run = std::time::Instant::now();
    let mut why: Option<&'static str> = None;
    let mut est_secs: Option<f64> = None;
    let mut stop = |est: f64, done: f64, gain_ub: f64| -> bool {
        if presolve_stop() {
            why = Some("the presolve stop or deadline");
        } else if done == 0.0 {
            t_run = std::time::Instant::now();
            let el = premarg::expect_left(est * wpre);
            est_secs = el.map(|e| e.0);
            if el.is_some_and(|(e, left)| e > left) {
                why = Some("the expected seconds exceed the presolve time left");
            } else if est > 0.0 && marg.is_some_and(|m| gain_ub / (est * wpre) < m) {
                why = Some("the efficiency bound is below the presolve marginal efficiency");
            }
        } else {
            // 1 スレッドの手間の時計では、残りの見込みも手間の秒で数える (壁時計の期限は上の `presolve_stop` が守る)
            let over = if solver::rr2_det() {
                premarg::work_left().is_some_and(|left| (est - done).max(0.0) * wpre * 1e-9 > left)
            } else {
                let el = t_run.elapsed().as_secs_f64();
                presolve_secs_left().is_some_and(|left| el * ((est - done).max(0.0) / done) > left)
            };
            if over {
                why = Some("the projected seconds exceed the presolve time left");
            }
        }
        why.is_some()
    };
    let (sides, npairs) = crate::presolve::rowdominance::find_dominated_sides(p.n, &p.rows, &p.row_lo, &p.row_up, &p.col_lo, &p.col_up, &protect, &mut stop);
    if let Some(w) = why {
        diag_log!("MIP: ROWDOM: stopped by {w} after {npairs} pairs ({:.3}s, expected {est_secs:?}s by the measured seconds per tick, time left {:?})", t0.elapsed().as_secs_f64(), presolve_secs_left());
        return p;
    }
    // 探している間に期限を過ぎたら、見つけた分も使わない (変化なし)
    if presolve_stop() {
        return p;
    }
    let mut lo_off = vec![false; p.m];
    let mut up_off = vec![false; p.m];
    for &(i, up) in &sides {
        if up { up_off[i] = true } else { lo_off[i] = true }
    }
    let drop: Vec<bool> = (0..p.m).map(|i| (up_off[i] || !p.row_up[i].is_finite()) && (lo_off[i] || !p.row_lo[i].is_finite()) && (up_off[i] || lo_off[i])).collect();
    let ndrop = drop.iter().filter(|&&d| d).count();
    let nhalf = sides.len() - (0..p.m).filter(|&i| drop[i]).map(|i| up_off[i] as usize + lo_off[i] as usize).sum::<usize>();
    // 段階 1 の数え (既定オフの試作なので verbose に依らず出す)
    diag_log!("MIP: ROWDOM: {} dominated sides of {} rows ({} rows dropped, {} ranged rows lose one side), {} pairs compared ({:.3}s{})", sides.len(), p.m, ndrop, nhalf, npairs, t0.elapsed().as_secs_f64(), if mode == "c" { ", count only" } else { "" });
    if mode == "c" || sides.is_empty() {
        return p;
    }
    let mut p = p;
    for i in 0..p.m {
        if !drop[i] {
            if up_off[i] {
                p.row_up[i] = f64::INFINITY;
            }
            if lo_off[i] {
                p.row_lo[i] = f64::NEG_INFINITY;
            }
        }
    }
    solver::drop_rows(p, &drop, false)
}

/// 試作 `ENOMOTO_MIP_MCFCARRY` ([`mcf::carry_nets`]): 写した根の網の行を `p` の行に突き合わせる。行を最初の係数で割って並べた形が同じ
/// `p` の行があればその行 (α 倍)、無ければ等式は集約の材料、それ以外は写せないとする
fn carry_prestruct(p: &MipProblem, nets: &[mcf::McfNetwork], mapped: &crate::fixhash::HashMap<usize, Option<(Vec<(usize, f64)>, f64, f64)>>) -> Option<mcf::McfPre> {
    let key = |r: &[(usize, f64)]| -> Option<(Vec<(usize, i64)>, f64)> {
        let mut v: Vec<(usize, f64)> = r.iter().copied().filter(|t| t.1 != 0.0).collect();
        v.sort_unstable_by_key(|t| t.0);
        let a = v.first()?.1;
        Some((v.iter().map(|&(j, x)| (j, (x / a * 1e9).round() as i64)).collect(), a))
    };
    let mut lp: crate::fixhash::HashMap<Vec<(usize, i64)>, (usize, f64)> = crate::fixhash::HashMap::default();
    for i in 0..p.m {
        if let Some((k, a)) = key(&p.rows[i]) {
            lp.entry(k).or_insert((i, a));
        }
    }
    // 写せない行の内訳 (代入できない後処理の手順を含む行、LP に無い不等式)
    let (gone, ineq) = (std::cell::Cell::new(0usize), std::cell::Cell::new(0usize));
    let fate = |r: usize| -> mcf::RowFate {
        let Some(m) = mapped.get(&r) else { return mcf::RowFate::Gone };
        let Some((c, lo, up)) = m else {
            gone.set(gone.get() + 1);
            return mcf::RowFate::Gone;
        };
        let Some((k, a)) = key(c) else { return mcf::RowFate::Empty };
        if let Some(&(i, b)) = lp.get(&k) {
            // LP の行 i = (b / a) × 写した行。両側の境界が写した行の境界と合うときだけ使う (行の側が変わっていれば別の行)
            let al = b / a;
            let (l2, u2) = if al > 0.0 { (al * lo, al * up) } else { (al * up, al * lo) };
            let close = |x: f64, y: f64| (x.is_infinite() && y.is_infinite() && x.signum() == y.signum()) || (x - y).abs() <= 1e-9 * (1.0 + x.abs());
            if close(l2, p.row_lo[i]) && close(u2, p.row_up[i]) {
                return mcf::RowFate::Lp(i, al);
            }
        }
        if (lo - up).abs() <= 1e-9 * (1.0 + lo.abs()) {
            mcf::RowFate::Aux(c.clone(), *lo)
        } else {
            ineq.set(ineq.get() + 1);
            mcf::RowFate::Gone
        }
    };

    let (nets, aux, st) = mcf::carry_nets(nets, &fate, p.m);
    if env_str!("ENOMOTO_MIP_LOG").is_some() || env_str!("ENOMOTO_MIP_DEBUG_MCF").is_some() {
        eprintln!("MIP: MCFCARRY: {} networks carried over the restart ({} rows matched to LP rows, {} equations as aggregation material, {} commodities dropped, {} arcs uncapacitated; unmappable rows {}, inequalities not in the LP {})", nets.len(), st[0], st[1], st[2], st[3], gone.get(), ineq.get());
    }
    (!nets.is_empty()).then(|| mcf::McfPre { nets, aux: std::sync::Arc::new(aux), base_m: p.m })
}

/// 前処理の最後 (ROWCLEAN の後・対称性の検出の前) に [`problem::PreStruct`] の欄を 1 つずつ埋め、[`MipProblem::pre`] に置く。何も埋めなければ `p` をそのまま返す。
/// - `vb`: 変数上下限 ([`cuts::VarBounds::from_rows`])。分離 ([`solver::Solver::separate`]) とヒューリスティクス (vbounds) が、
///   スレッドごと・呼ぶごとに作っていたのを 1 回にする。結果は変わらない (同じ p の行から作る)。`ENOMOTO_MIP_PRE_VB=0` で作らない
fn build_prestruct(mut p: MipProblem, _params: &MipParams) -> MipProblem {
    // 診断 `ENOMOTO_MIP_STRUCTYPE_DEBUG`: 型の判定 ([`structype`]) の結果を出す (動きは変えない)
    if !_params.submip {
        structype::debug_print(&p);
    }
    let mut s = problem::PreStruct::default();
    if env_def!("ENOMOTO_MIP_PRE_VB", "1").is_some() {
        s.vb = Some(std::sync::Arc::new(cuts::VarBounds::from_rows(p.n, &p.is_int, &p.rows, &p.row_lo, &p.row_up)));
    }
    // 試作 `ENOMOTO_MIP_DEPDROP=s` (analysis/nodewarm_20261129 の 14 節): 多品種フローの網 (根の最初の分離からここへ移した) とクリークのグラフを、
    // 従属な等式を消す前 ([`solver::depdrop_struct`] の前) の行から作る
    if solver::depdrop_struct_mode().is_some() {
        // 網の検出の中でも前処理の期限を見る (期限を過ぎると網なしで抜ける。savsched1 で 10 秒前後かかる。analysis/snpover_20261226 の 8 節)
        let (nets, _) = crate::cancel::with_deadline(presolve_deadline().filter(|_| dlstrict('s')), || mcf::extract(&p));
        if !nets.is_empty() {
            s.mcf = Some(std::sync::Arc::new(mcf::McfPre { nets, aux: std::sync::Arc::new(Vec::new()), base_m: p.m }));
        }
        let binary: Vec<bool> = (0..p.n).map(|j| p.is_int[j] && p.col_lo[j] >= 0.0 && p.col_up[j] <= 1.0).collect();
        s.clique = clique::CliqueGraph::build_with_stop(p.n, &p.rows, &p.row_lo, &p.row_up, &binary, &p.col_lo, &p.col_up, &p.conflict_edges, &presolve_stop).map(std::sync::Arc::new);
    }
    // 試作 `ENOMOTO_MIP_MCFCARRY`: 再スタートの後なら、持ち越した根の網 (行は前処理後の列へ写したもの) を今の問題の行へ付け替えて置く
    if let Some(carry) = RESTART_MCF.with(|c| c.borrow_mut().take()) {
        if let (Some(mapped), true) = (carry.mapped.as_ref(), s.mcf.is_none()) {
            if let Some(pre) = carry_prestruct(&p, &carry.nets, mapped) {
                s.mcf = Some(std::sync::Arc::new(pre));
            }
        }
    }
    if s.vb.is_some() || s.mcf.is_some() || s.clique.is_some() {
        p.pre = Some(std::sync::Arc::new(s));
    }
    rowidxchk::note_built(&p);
    p
}

/// 診断 `ENOMOTO_MIP_DEBUG_ROWREV`: 行の順を逆にした問題 (含意は持ち越す。前処理の最後の構造はまだ無い所で使う)
fn reverse_rows(p: MipProblem) -> MipProblem {
    let MipProblem { col_lo, col_up, cost, offset, sense_sign, is_int, mut rows, mut row_lo, mut row_up, conflict_edges, implied_bounds, .. } = p;
    rows.reverse();
    row_lo.reverse();
    row_up.reverse();
    let mut q = MipProblem::from_rows(col_lo, col_up, cost, offset, sense_sign, is_int, rows, row_lo, row_up);
    q.conflict_edges = conflict_edges;
    q.implied_bounds = implied_bounds;
    q
}

fn sym_of_reverify(p: &MipProblem, params: &MipParams) {
    let verbose = params.verbose;
    // 試作 `ENOMOTO_MIP_PRESOLVE_DEPEQ` の `y` ([`solver::depeq_sym_view`]): 検出と同じく、従属な等式を除いた写しで確かめる
    let view = solver::depeq_sym_view(p, params);
    let p = view.as_ref().unwrap_or(p);
    symdyn::reverify(p, verbose);
    let Some(gens) = SYM_OF_GENS.with(|t| t.borrow().clone()) else { return };
    let kept = symmetry::verify_generators(p, &gens);
    if verbose {
        eprintln!("MIP: symmetry: orbital fixing after the restart keeps {} of {} generators", kept.len(), gens.len());
    }
    SYM_OF_GENS.with(|t| *t.borrow_mut() = Some(std::rc::Rc::new(kept)));
}

/// `ENOMOTO_MIP_POSTSOLVE_REPAIR` (試作、既定では使わない): 後処理した解 `x` が `p` で実行不能なとき、整数列を `x` の値 (丸めた値) に
/// 固定した `p` の LP を解いて連続列を直す。直った解 (`p` で実行可能) を返す。整数列が境界・整数性を破っていれば試さない。
/// uccase12 では再スタート後の前処理で代入により消した連続列が、後処理で下限 0 を 1e-5 ほど破り (前処理後の問題の行の
/// 許容誤差 1e-6 が代入で拡大する。行は破れない)、11507.41 の解が捨てられていた (analysis/uccase12_20261023.md)。
/// LP の期限は残り時間と `ENOMOTO_T_MIP_POSTSOLVE_REPAIR_SECS` 秒 (既定 2 秒) の大きい方 (時間を使い切った後でも試す)
fn repair_postsolved(p: &MipProblem, x: &[f64], params: MipParams) -> Option<Vec<f64>> {
    // `params.time_limit` は残り時間
    if env_def!("ENOMOTO_MIP_POSTSOLVE_REPAIR", "1").is_none() {
        return None;
    }
    let t0 = std::time::Instant::now();
    let (mut lo, mut up) = (p.col_lo.clone(), p.col_up.clone());
    for j in 0..p.n {
        if p.is_int[j] {
            let v = x[j].round();
            if (x[j] - v).abs() > 1e-6 || v < p.col_lo[j] - 1e-6 || v > p.col_up[j] + 1e-6 {
                return None;
            }
            let v = v.clamp(p.col_lo[j], p.col_up[j]);
            lo[j] = v;
            up[j] = v;
        }
    }
    let secs = params.time_limit.max(tunable!("ENOMOTO_T_MIP_POSTSOLVE_REPAIR_SECS", 2.0, f64));
    // 時間の上限なし (`time_limit` が inf) だと `from_secs_f64` が panic する (fuzz_mixtiny の seed 58・189・230、
    // analysis/fuzz_tiny_classify_20261103.md)。`ENOMOTO_MIP_FZ3_REPAIR_BOUND` (2026-11-04 から既定、`=0` で以前の形) では期限なしにする
    let deadline = if env_def!("ENOMOTO_MIP_FZ3_REPAIR_BOUND", "1").is_some() {
        std::time::Duration::try_from_secs_f64(secs).ok().and_then(|d| t0.checked_add(d))
    } else {
        Some(t0 + std::time::Duration::from_secs_f64(secs))
    };
    // LP の前処理つきで解く (整数列を固定すると大きく縮む。前処理なしの LP は uccase12 の再スタート 1 回目の問題 (8.8 万行) で
    // 2 秒に収まらなかった。研磨 ([`polish_solution`]) と同じ経路)
    let vars: Vec<VariableData> = (0..p.n).map(|j| VariableData { vtype: VarType::Continuous, lb: lo[j], ub: up[j] }).collect();
    let cons = problem_constraints(p);
    let objective = min_objective(&p.cost, 0.0);
    let r = crate::cancel::with_deadline(deadline, || solve_lp(&vars, &objective, &cons, RootSolver::Simplex, LpOptions::default()));
    let st = r.status;
    let xn = match (&st, r.x) {
        (&Status::Optimal, Some(mut xn)) => {
            for j in 0..p.n {
                if p.is_int[j] {
                    xn[j] = lo[j];
                }
            }
            // LP の許容は行の大きさに比例するので、大きさ 1e10 の行がある問題では、最適な点でも絶対値の確かめを破れる。破れたら同じ整数の組のまま、
            // ずれの LP ([`refine_fixed`]) で磨く。落とすと前処理なしの解き直しに回り、その木は同じ破れで点を捨て続けて終わらない
            // (lp_fuzz_wide の MIP の種 1010253、analysis/fixederr_20270101 の 7 節)。`ENOMOTO_T_MIP_REPAIR_REFINE=0` で以前の動き
            if p.is_feasible(&xn, 1e-6) {
                Some(xn)
            } else if tunable!("ENOMOTO_T_MIP_REPAIR_REFINE", 1usize, usize) != 0 {
                match crate::cancel::with_deadline(deadline, || refine_fixed(p, &xn)) {
                    Refined::Feas(y) => Some(y),
                    _ => None,
                }
            } else {
                None
            }
        }
        _ => None,
    };
    if params.verbose {
        eprintln!(
            "MIP: postsolve repair: fixed-integer LP {st:?}, {} (objective {:.10e} -> {:?}, {:.2}s)",
            if xn.is_some() { "repaired" } else { "not repaired" },
            p.objective(x),
            xn.as_ref().map(|xn| p.objective(xn)),
            t0.elapsed().as_secs_f64()
        );
    }
    xn
}

/// 診断用 (`ENOMOTO_MIP_DEBUG_POSTSOLVE`): 後処理した解 `x` が元の問題 `p` で実行不能なとき、前処理後の解 `xr` が前処理後の
/// 問題 `prob` で実行可能か、`p` で破れる列の境界・行 (破れの大きい順に 8 本) と、破れる行の列を後処理のどの手順が戻したかを出す。
fn postsolve_diag(p: &MipProblem, prob: &MipProblem, xr: &[f64], x: &[f64], postsolve: &[crate::presolve::PostsolveStep], d: &[f64], restarts: u32) {
    use crate::presolve::PostsolveStep;
    // 列ごとに、最後に値を決めた後処理の手順 (S: 代入、P: 平行列の消された列、K: 平行列の残した列、F: 強制列。'-' は前処理後の値のまま)
    let mut kind = vec!['-'; p.n];
    // (後処理はログを逆順に当てるので、ログの前の手順ほど後に値を書く)
    for step in postsolve.iter().rev() {
        match step {
            PostsolveStep::Sub(s) => kind[s.var] = 'S',
            PostsolveStep::ParallelCol(s) => {
                kind[s.var] = 'P';
                kind[s.kept] = 'K';
            }
            PostsolveStep::Forcing(f) => kind[f.var] = 'F',
            PostsolveStep::Slack(s) => kind[s.var] = 'L',
        }
    }
    let (nsub, npar, nforce) = postsolve.iter().fold((0, 0, 0), |(a, b, c), s| match s {
        PostsolveStep::Sub(_) => (a + 1, b, c),
        PostsolveStep::ParallelCol(_) => (a, b + 1, c),
        PostsolveStep::Forcing(_) | PostsolveStep::Slack(_) => (a, b, c + 1),
    });
    eprintln!(
        "POSTSOLVE_DIAG level {restarts}: reduced solution feasible in the presolved problem {} (1e-6), {} (1e-9); steps {} (sub {nsub}, parallel {npar}, forcing {nforce})",
        prob.is_feasible(xr, 1e-6),
        prob.is_feasible(xr, 1e-9),
        postsolve.len()
    );
    let mut bad_cols: Vec<(f64, usize)> = Vec::new();
    for j in 0..p.n {
        let v = x[j];
        let viol = (p.col_lo[j] - v).max(v - p.col_up[j]).max(if p.is_int[j] { (v - v.round()).abs() } else { 0.0 });
        if !(viol <= 1e-6) {
            bad_cols.push((viol, j));
        }
    }
    bad_cols.sort_by(|a, b| b.0.total_cmp(&a.0));
    eprintln!("POSTSOLVE_DIAG bound/integrality violations {}", bad_cols.len());
    for &(viol, j) in bad_cols.iter().take(8) {
        eprintln!("POSTSOLVE_DIAG   col {j} int {} value {:.9e} bounds [{:.6e}, {:.6e}] viol {viol:.3e} step {} scale {:.4e}", p.is_int[j], x[j], p.col_lo[j], p.col_up[j], kind[j], d.get(j).copied().unwrap_or(1.0));
    }
    // 破れの大きい 3 列: 代入の式 (前処理の尺度の空間) と、式の各項が前処理後の問題の境界をどれだけ外れているか
    let mut xs = xr.to_vec();
    let mut subs: Vec<Option<&crate::presolve::colsingleton::Substitution>> = vec![None; p.n];
    for step in postsolve.iter().rev() {
        if let PostsolveStep::Sub(sub) = step {
            subs[sub.var] = Some(sub);
        }
        step.apply(&mut xs);
    }
    for &(_, j) in bad_cols.iter().take(3) {
        let Some(sub) = subs[j] else { continue };
        let mut amp = 0.0;
        let mut desc: Vec<String> = Vec::new();
        for &(k, v) in &sub.terms {
            // 前処理後の問題に残った列だけ (消した列の前処理後の境界は 0 に固定してある)
            let out = if kind[k] == '-' { (prob.col_lo[k] - xs[k]).max(xs[k] - prob.col_up[k]).max(0.0) } else { 0.0 };
            amp += (v / sub.coeff).abs() * out;
            desc.push(format!("{k}{}:{v:.4}*{:.9}[{:.4},{:.4}]{}", if p.is_int[k] { "i" } else { "" }, xs[k], prob.col_lo[k], prob.col_up[k], kind[k]));
        }
        eprintln!(
            "POSTSOLVE_DIAG   sub col {j}: scaled value {:.9e} = ({:.9e} - sum) / {:.6e}, {} terms, sum of |a_k/coeff| * (bound excess of x_k) {amp:.3e}: {}",
            xs[j],
            sub.rhs,
            sub.coeff,
            sub.terms.len(),
            desc.iter().take(16).cloned().collect::<Vec<_>>().join(" ")
        );
    }
    let mut bad_rows: Vec<(f64, usize, f64)> = Vec::new();
    for i in 0..p.m {
        let act: f64 = p.rows[i].iter().map(|&(j, a)| a * x[j]).sum();
        let viol = (p.row_lo[i] - act).max(act - p.row_up[i]);
        if !(viol <= 1e-6 + 1e-9 * p.row_lo[i].abs().max(p.row_up[i].abs()).min(1e300)) {
            bad_rows.push((viol, i, act));
        }
    }
    bad_rows.sort_by(|a, b| b.0.total_cmp(&a.0));
    eprintln!("POSTSOLVE_DIAG row violations {}", bad_rows.len());
    for &(viol, i, act) in bad_rows.iter().take(8) {
        let cols: Vec<String> = p.rows[i].iter().map(|&(j, a)| format!("{j}{}:{a:.4}*{:.6}[{:.4},{:.4}]{}", if p.is_int[j] { "i" } else { "" }, x[j], p.col_lo[j], p.col_up[j], kind[j])).collect();
        eprintln!("POSTSOLVE_DIAG   row {i} act {act:.9e} [{:.9e}, {:.9e}] viol {viol:.3e} len {}: {}", p.row_lo[i], p.row_up[i], p.rows[i].len(), cols.iter().take(12).cloned().collect::<Vec<_>>().join(" "));
    }
}

/// `ENOMOTO_MIP_SYM_TWINS`: 対称性の検出の前に同じ列 (双子、[`symmetry::twin_classes`]) を列のハッシュで見つけ、
/// 探索ではその組を探さない。探索で見つけた生成元が動かさない双子の組は 1 列に併合し (後処理の `ParallelCol`)、動かす組
/// (より大きな対称性の一部) は隣どうしの入れ替えを生成元に足して対称性の扱いに回す。
///
/// **cand1119 (2026-11-17、analysis/treeclose_20261114.md 9.74 節) で既定にした。`0`・`off` で以前の動き (使わない)。**
pub(crate) fn sym_twins() -> bool {
    env_def!("ENOMOTO_MIP_SYM_TWINS", "1").is_some()
}

/// 既定 (2026-10-29、`ENOMOTO_MIP_NO_SYM_TWIN_ORBITOPE` で止める): 双子の組 ([`symmetry::twin_classes`]) を併合せず、探索で見つけた生成元が動かさない
/// 整数列の組を、生成元を作らずに 1xk のオービトープ (`local`、列の入れ替えが組の中だけ) として直接扱う。0-1 列のまま
/// 残り、LP の行も足さない。生成元が動かす組は [`sym_twins`] と同じく入れ替えを生成元に足す。
pub(crate) fn sym_twin_orbitope() -> bool {
    env_def!("ENOMOTO_MIP_NO_SYM_TWIN_ORBITOPE", "1").is_none()
}

/// 双子の組 `classes` をそれぞれ先頭の列に併合した問題を返し、後処理の手順を `postsolve` に足す (`parallelcols` と同じ
/// `z = x_kept + x_var`)。併合した列は境界 [0, 0]・費用 0 にして全ての行から除く。併合した列を含むプロービングの含意は捨てる。
/// [`solver::START_SOL`]・[`solver::DEBUG_SOL`] があれば同じ写しで移す。
fn merge_twin_classes(mut prob: MipProblem, classes: &[Vec<usize>], postsolve: &mut Vec<crate::presolve::PostsolveStep>) -> MipProblem {
    // 列の側は作り直すので先に返す
    prob.cols = Default::default();
    let MipProblem { mut col_lo, mut col_up, mut cost, offset, sense_sign, is_int, rows, row_lo, row_up, conflict_edges, implied_bounds, pre, .. } = prob;
    let mut removed = vec![false; col_lo.len()];
    let mut touched = vec![false; col_lo.len()];
    let mut moves: Vec<(usize, usize)> = Vec::new();
    // 前処理の LCG の節: 0-1 列どうしの双子は、入れ替えても同じ節が成り立つので、和の列の節としても正しい (和 >= 1 ならどれかが 1、和 <= 0 なら
    // どれも 0)。ほかの列は正しくない (x >= 2 を含む節は、和 1 + 1 を禁じない)
    let changed: Vec<usize> = classes.iter().map(|c| c[0]).filter(|&j| !(is_int[j] && col_lo[j] >= 0.0 && col_up[j] <= 1.0)).collect();
    prelcg::note_merged(col_lo.len(), &changed);
    for c in classes {
        let kept = c[0];
        touched[kept] = true;
        let mut cur_lb = col_lo[kept];
        let mut cur_ub = col_up[kept];
        for &var in &c[1..] {
            postsolve.push(crate::presolve::PostsolveStep::ParallelCol(crate::presolve::parallelcols::Substitution { var, kept, s: 1.0, var_lb: col_lo[var], var_ub: col_up[var], kept_lb: cur_lb }));
            cur_lb += col_lo[var];
            cur_ub += col_up[var];
            removed[var] = true;
            touched[var] = true;
            col_lo[var] = 0.0;
            col_up[var] = 0.0;
            cost[var] = 0.0;
            moves.push((var, kept));
        }
        col_lo[kept] = cur_lb;
        col_up[kept] = cur_ub;
    }
    let rows: Vec<Vec<(usize, f64)>> = rows.into_inner().into_iter().map(|r| r.into_iter().filter(|&(j, _)| !removed[j]).collect()).collect();
    // 併合した整数列の上限を行から締める (前処理はこの後に走らないので、集合分割の行の 0-1 列の双子が [0, 2] のまま残り、
    // 0-1 列向けの手法 (クリーク・衝突の辺) から外れていた。nw04)。行の最小・最大活動量 (無限の項の数つき) を 1 回作り、
    // 併合先の列ごとに他の項の活動量から上限を求める
    let act = |i: usize, upper: bool| -> (f64, usize) {
        let (mut v, mut inf) = (0.0, 0usize);
        for &(j, a) in &rows[i] {
            let b = if (a > 0.0) == upper { col_up[j] } else { col_lo[j] };
            if b.is_finite() { v += a * b } else { inf += 1 }
        }
        (v, inf)
    };
    let (minact, maxact): (Vec<(f64, usize)>, Vec<(f64, usize)>) = ((0..rows.len()).map(|i| act(i, false)).collect(), (0..rows.len()).map(|i| act(i, true)).collect());
    let mut kept_cols: Vec<usize> = classes.iter().map(|c| c[0]).collect();
    kept_cols.sort_unstable();
    let mut col_rows: crate::fixhash::HashMap<usize, Vec<(usize, f64)>> = kept_cols.iter().map(|&k| (k, Vec::new())).collect();
    for (i, r) in rows.iter().enumerate() {
        for &(j, a) in r {
            if let Some(v) = col_rows.get_mut(&j) {
                v.push((i, a));
            }
        }
    }
    for &k in &kept_cols {
        if !is_int[k] {
            continue;
        }
        let mut ub = col_up[k];
        for &(i, a) in &col_rows[&k] {
            // a > 0: a z <= row_up - (他の項の最小活動量)。a < 0: a z >= row_lo - (他の項の最大活動量)
            let (bound, (v, inf), own) = if a > 0.0 { (row_up[i], minact[i], col_lo[k]) } else { (row_lo[i], maxact[i], col_lo[k]) };
            if !bound.is_finite() || !own.is_finite() || inf > 0 {
                continue;
            }
            let others = v - a * own;
            ub = ub.min(((bound - others) / a + if fz2_fix('m') { 1e-6 } else { 1e-9 }).floor());
        }
        if ub < col_up[k] && ub >= col_lo[k] {
            col_up[k] = ub;
        }
    }
    // プロービングの含意: 消した列のものは捨てる。併合先は 0-1 に戻れば残す (双子のどちらが 1 でも、もう一方と同じ含意が
    // 成り立つ)。一般整数のままなら捨てる
    let drop = |j: usize| removed[j] || (touched[j] && !(col_lo[j] == 0.0 && col_up[j] == 1.0));
    let drop: Vec<bool> = (0..removed.len()).map(drop).collect();
    let mut q = MipProblem::from_rows(col_lo, col_up, cost, offset, sense_sign, is_int, rows, row_lo, row_up);
    q.conflict_edges = conflict_edges.into_iter().filter(|&(a, b)| !drop[(a / 2) as usize] && !drop[(b / 2) as usize]).collect();
    q.implied_bounds = implied_bounds.into_iter().filter(|&(j, _, k, _, _)| !drop[j as usize] && !drop[k as usize]).collect();
    // 前処理の最後の構造 ([`MipProblem::pre`]): 併合で消した列の項を行から除いたので、変数上下限は併合の後の行から作り直す
    // (前に作ったものも妥当だが、作り直さないと、構造を共有する前 (分離がその場で作っていた) と結果が変わる)。ほかの欄はそのまま引き継ぐ
    q.pre = pre.map(|s| {
        let mut s = (*s).clone();
        s.vbx = Default::default();
        // クリークのグラフは捨てる (併合した列は上限が 1 を超えうる。分離がその場で作り直す)。MCF の網はそのまま使える
        // (網は行の重みを選ぶだけで、消した従属な等式は残りの等式の一次結合なので、双子の係数は消した行でも等しい)
        if removed.iter().any(|&r| r) {
            s.clique = None;
            // 試作 `DEPDROP` の `h` の消した行も捨てる (消した列の項が残るので、局所探索の問題に足すと食い違う)
            s.dep_rows = None;
        }
        if s.vb.is_some() {
            s.vb = Some(std::sync::Arc::new(cuts::VarBounds::from_rows(q.n, &q.is_int, &q.rows, &q.row_lo, &q.row_up)));
        }
        std::sync::Arc::new(s)
    });
    let shift = |x: &mut Vec<f64>| {
        if x.len() == removed.len() {
            for &(var, kept) in &moves {
                x[kept] += x[var];
                x[var] = 0.0;
            }
        }
    };
    solver::START_SOL.with(|t| t.borrow_mut().as_mut().map(shift));
    solver::DEBUG_SOL.with(|t| t.borrow_mut().as_mut().map(shift));
    q
}

/// 対称性を探し、対称性を崩す不等式 `x_i - x_k >= 0` ([`symmetry::lex_leader_pairs`]) を行として加えた問題を返す。
/// [`sym_twins`] で双子を併合したときは後処理の手順を `postsolve` に足す。
/// `restart` が真なら再スタートの後の探し直し (`ENOMOTO_MIP_HO6_SYMRESTART`): 時間の上限は `ENOMOTO_T_MIP_HO6_SYM_TIME` (既定 5 秒)。
/// `ENOMOTO_MIP_SUBB_SYM`: サブ MIP の検出の終わり (どの return でも) に表を数える
struct SubSymNote(std::time::Instant);

impl Drop for SubSymNote {
    fn drop(&mut self) {
        subb::note_sub_detection(self.0.elapsed().as_secs_f64());
    }
}

/// 試作 `ENOMOTO_MIP_DOMIMPL` の本体 (CP-SAT の DetectDominanceRelations の `domination: added implications`、analysis/cpsatpre_20261202)。
/// 文字 y (0-1 列 x の y = x か y = 1 − x) について、y_j が y_k を支配する (最小化で費用 c(y_j) ≤ c(y_k)、上限側の行で係数 a(y_j) ≤ a(y_k)、
/// 下限側の行で a(y_j) ≥ a(y_k)) なら、y_k = 1・y_j = 0 の解は y_k を 0・y_j を 1 に入れ替えても実行可能で目的も悪くならない。
/// 支配に順位 r (y_j が y_k を支配すれば r(y_j) > r(y_k)、r(1 − y) = −r(y)。互いに支配する組は下の f の大きい方を上に) をつけると、
/// Σ r(y) y (すべての文字で) は入れ替えで 2 (r(y_j) − r(y_k)) > 0 増えるので、それが最大の最適解は、足すすべての含意 y_k ≤ y_j を同時に満たす。含意は行 (y_k − y_j ≤ 0) として足し、後の対称性の検出が見る。
/// 候補は、y_k が行を助ける向き (上限側で係数が負、下限側で正) の行のうち最も短いものの列 (y_j が y_k を支配するならそこに入る)。
/// 調べる組の数は非零の数に比例させる (20 × 非零 + 10 万)。すでに固定まで進めた組は前処理 ([`dominated_binary_fixings`]) が扱う。
fn dom_implication_rows(mut prob: MipProblem, verbose: bool) -> MipProblem {
    let t0 = std::time::Instant::now();
    let n = prob.n;
    let binary: Vec<bool> = (0..n).map(|j| prob.is_int[j] && prob.col_lo[j] == 0.0 && prob.col_up[j] == 1.0).collect();
    let mut cols: Vec<Vec<(usize, f64)>> = prob.cols.to_vec();
    for c in cols.iter_mut() {
        c.sort_unstable_by_key(|e| e.0);
    }
    // 文字 (j, sj) が (k, sk) を支配するか
    let dominates = |j: usize, sj: f64, k: usize, sk: f64| -> bool {
        // 許すのは比べる 2 つの値の丸めの分だけ。1e-9 (1 + 大きさ) では、費用や係数が 1e9 のとき 1 単位の差を見逃し、含意の行が最適解を切る
        // (既定の支配の固定 [`domcol_worst_tol`] と同じ。analysis/kumeu_cut_20261228)
        let ulps = |x: f64, y: f64| 4.0 * f64::EPSILON * (x.abs() + y.abs());
        if sj * prob.cost[j] > sk * prob.cost[k] + ulps(prob.cost[j], prob.cost[k]) {
            return false;
        }
        let (cj, ck) = (&cols[j], &cols[k]);
        let (mut a, mut b) = (0, 0);
        while a < cj.len() || b < ck.len() {
            let (i, aj, ak) = if b >= ck.len() || (a < cj.len() && cj[a].0 < ck[b].0) {
                a += 1;
                (cj[a - 1].0, sj * cj[a - 1].1, 0.0)
            } else if a >= cj.len() || ck[b].0 < cj[a].0 {
                b += 1;
                (ck[b - 1].0, 0.0, sk * ck[b - 1].1)
            } else {
                a += 1;
                b += 1;
                (cj[a - 1].0, sj * cj[a - 1].1, sk * ck[b - 1].1)
            };
            let tol = ulps(aj, ak);
            if prob.row_up[i].is_finite() && aj > ak + tol {
                return false;
            }
            if prob.row_lo[i].is_finite() && aj < ak - tol {
                return false;
            }
        }
        true
    };
    let budget = 20 * prob.nnz as u64 + 100_000;
    let mut pairs = 0u64;
    let mut seen: crate::fixhash::HashSet<(u32, u32)> = crate::fixhash::HashSet::default();
    let mut add: Vec<(usize, f64, usize, f64)> = Vec::new(); // (k, sk, j, sj): y_k ≤ y_j
    'k: for k in 0..n {
        if !binary[k] {
            continue;
        }
        for sk in [1.0f64, -1.0] {
            // y_k が行を助ける向きの最も短い行
            let help = cols[k].iter().filter(|&&(i, a)| (prob.row_lo[i].is_finite() && sk * a > 0.0) || (prob.row_up[i].is_finite() && sk * a < 0.0)).min_by_key(|&&(i, _)| prob.rows[i].len());
            let Some(&(i0, _)) = help else { continue };
            for &(j, _) in &prob.rows[i0] {
                if j == k || !binary[j] {
                    continue;
                }
                for sj in [1.0f64, -1.0] {
                    pairs += 1;
                    if pairs > budget {
                        break 'k;
                    }
                    if !dominates(j, sj, k, sk) {
                        continue;
                    }
                    // 互いに支配する組は f(y) = s (列の番号 + 1) の大きい方を上にする。f(1 − x) = −f(x) なので、y_j が y_k の上なら
                    // 否定どうしでは ¬y_k が ¬y_j の上になり (含意 y_k ≤ y_j と同じ向き)、同じ 2 列に逆向きの含意を足して両方を 0 に
                    // 縛ることがない (同じ列が詰め込みの行に 2 本あるとき、どちらか 1 本を残せる)
                    let f = |c: usize, sc: f64| sc * (c as f64 + 1.0);
                    if f(j, sj) < f(k, sk) && dominates(k, sk, j, sj) {
                        continue;
                    }
                    let lk = 2 * k as u32 + (sk < 0.0) as u32;
                    let lj = 2 * j as u32 + (sj < 0.0) as u32;
                    // y_k ≤ y_j と ¬y_j ≤ ¬y_k は同じ行
                    if seen.insert((lk, lj).min((lj ^ 1, lk ^ 1))) {
                        add.push((k, sk, j, sj));
                    }
                }
            }
        }
    }
    let m0 = prob.m;
    for &(k, sk, j, sj) in &add {
        // y_k − y_j ≤ 0。y = x (s = +1) か 1 − x (s = −1)
        let mut rhs = 0.0;
        let ck = if sk > 0.0 {
            1.0
        } else {
            rhs += 1.0;
            -1.0
        };
        let cj = if sj > 0.0 {
            -1.0
        } else {
            rhs -= 1.0;
            1.0
        };
        let i = prob.rows.len();
        prob.rows.push(vec![(k.min(j), if k < j { ck } else { cj }), (k.max(j), if k < j { cj } else { ck })]);
        prob.row_lo.push(f64::NEG_INFINITY);
        // 定数 rhs (y_k の 1 − x_k の 1 と、−y_j の −(1 − x_j) の −1) を右辺へ
        prob.row_up.push(-rhs);
        prob.cols[k].push((i, ck));
        prob.cols[j].push((i, cj));
    }
    prob.m = prob.rows.len();
    prob.nnz += 2 * (prob.m - m0);
    if verbose {
        eprintln!("MIP: presolve: DOMIMPL added {} implication rows from the column dominance ({pairs} pairs checked, {:.2}s)", add.len(), t0.elapsed().as_secs_f64());
    }
    prob
}

/// 試作 `ENOMOTO_MIP_SYMAMO` の本体 (CP-SAT の前処理の `Num fixable by intersecting at_most_one with orbits`、analysis/cpsatpre_20261202)。
/// 群 H (生成元 `sym` のうち残したもの) の軌道 O と行 i の交わり I (行 i の向きで係数が正の O の列) が 2 列以上で、I のどの 2 列も同時に 1 になれない
/// (I の小さい方から 2 つの係数の和が、右辺から行の最小活動量を引いた値を超える) なら、I の代表 r (最小の番号) 以外を 0 に固定する。
/// 正しさ: x が実行可能で I の列 j が 1 なら、j を r に写す H の元 g で g(x) も実行可能で目的値は同じ、g(x) は行 i を満たすので I で 1 なのは r だけ。
/// O が自由な 0-1 列だけからなるときに使う。固定の後の問題の対称性として正しいのは、固定した列の集合をそれ自身に写す生成元だけなので、ほかは捨て、
/// 残りの生成元で軌道と交わりを数え直す (捨てた生成元があるときだけ)。閾値は使わない。手間は (残す生成元の数が変わった回数 + 1) × (非零 + 生成元の台)。
fn sym_amo_fix(sym: Option<symmetry::Symmetry>, mut prob: MipProblem, verbose: bool) -> (Option<symmetry::Symmetry>, MipProblem) {
    let Some(s) = sym else { return (None, prob) };
    let t0 = std::time::Instant::now();
    let n = prob.n;
    let moved: Vec<Vec<(usize, usize)>> = s.generators.iter().map(|g| (0..n).filter(|&j| g[j] != j).map(|j| (j, g[j])).collect()).collect();
    let mut keep = vec![true; s.generators.len()];
    let mut fixed = vec![false; n];
    let (mut nfix, mut nsets, mut passes) = (0usize, 0usize, 0usize);
    fn root(uf: &mut [usize], mut x: usize) -> usize {
        while uf[x] != x {
            uf[x] = uf[uf[x]];
            x = uf[x];
        }
        x
    }
    loop {
        passes += 1;
        // 残した生成元での軌道 (根の番号)
        let mut uf: Vec<usize> = (0..n).collect();
        for (gi, mv) in moved.iter().enumerate() {
            if keep[gi] {
                for &(j, gj) in mv {
                    let (x, y) = (root(&mut uf, j), root(&mut uf, gj));
                    if x != y {
                        uf[x] = y;
                    }
                }
            }
        }
        let lab: Vec<usize> = (0..n).map(|j| root(&mut uf, j)).collect();
        let mut size = vec![0usize; n];
        let mut good = vec![true; n]; // 軌道が自由な 0-1 列だけからなるか
        for j in 0..n {
            size[lab[j]] += 1;
            if !(prob.is_int[j] && prob.col_lo[j] == 0.0 && prob.col_up[j] == 1.0) || fixed[j] {
                good[lab[j]] = false;
            }
        }
        // 行ごとに交わりを数え、軌道ごとに最も大きい交わりの行を取る
        let mut best: crate::fixhash::HashMap<usize, (usize, usize, f64)> = crate::fixhash::HashMap::default(); // 軌道 → (|I|, 行, 向き)
        let mut cnt: crate::fixhash::HashMap<usize, (usize, f64, f64)> = crate::fixhash::HashMap::default();
        for i in 0..prob.m {
            for sg in [1.0f64, -1.0] {
                let rhs = if sg > 0.0 { prob.row_up[i] } else { -prob.row_lo[i] };
                if !rhs.is_finite() {
                    continue;
                }
                let mut l = 0.0f64;
                cnt.clear();
                for &(j, a) in &prob.rows[i] {
                    let a = sg * a;
                    let b = if a > 0.0 { prob.col_lo[j] } else { prob.col_up[j] };
                    l += a * b;
                    let q = lab[j];
                    if a > 0.0 && size[q] >= 2 && good[q] {
                        let e = cnt.entry(q).or_insert((0, f64::INFINITY, f64::INFINITY));
                        e.0 += 1;
                        if a < e.1 {
                            e.2 = e.1;
                            e.1 = a;
                        } else if a < e.2 {
                            e.2 = a;
                        }
                    }
                }
                if !l.is_finite() {
                    continue;
                }
                for (&q, &(c, c1, c2)) in &cnt {
                    if c >= 2 && c1 + c2 > rhs - l + 1e-9 * (1.0 + rhs.abs()) && best.get(&q).is_none_or(|b| b.0 < c) {
                        best.insert(q, (c, i, sg));
                    }
                }
            }
        }
        if best.is_empty() {
            break;
        }
        // 軌道の番号の順に固定する。生成元を捨てたら数え直す
        let mut qs: Vec<(usize, (usize, usize, f64))> = best.into_iter().collect();
        qs.sort_by_key(|&(q, _)| q);
        let kept_before = keep.iter().filter(|&&k| k).count();
        // `k` の形 (`ENOMOTO_MIP_SYMAMO=k`): 候補ごとに固定の後に残る生成元を数え、残りが最も多い候補を 1 つだけ使う。生成元が 1 つも残らない
        // 候補は使わない (木の中の orbitope・lex-leader・orbital fixing を失う。cod105 では 55 列の固定と引き換えに 11 生成元を全部失い、解けなくなった)
        let keep_mode = env_str!("ENOMOTO_MIP_SYMAMO").is_some_and(|v| v.contains('k'));
        let mut mark = vec![false; n];
        let mut survivors = |inter: &[usize], fixed: &[bool], keep: &[bool]| -> usize {
            for &j in &inter[1..] {
                mark[j] = true;
            }
            let fx = |j: usize| fixed[j] || mark[j];
            let c = moved.iter().enumerate().filter(|(gi, mv)| keep[*gi] && !mv.iter().any(|&(j, gj)| fx(j) != fx(gj))).count();
            for &j in &inter[1..] {
                mark[j] = false;
            }
            c
        };
        let mut chosen: Vec<(usize, usize, f64)> = qs.iter().map(|&(q, (_, i, sg))| (q, i, sg)).collect();
        if keep_mode {
            let mut best_c: Option<((usize, usize, f64), usize)> = None;
            for &(q, i, sg) in &chosen {
                let mut inter: Vec<usize> = prob.rows[i].iter().filter(|&&(j, a)| lab[j] == q && sg * a > 0.0).map(|&(j, _)| j).collect();
                inter.sort_unstable();
                let sv = survivors(&inter, &fixed, &keep);
                if sv > 0 && best_c.is_none_or(|b| b.1 < sv) {
                    best_c = Some(((q, i, sg), sv));
                }
            }
            chosen = best_c.map(|b| vec![b.0]).unwrap_or_default();
        }
        for (q, i, sg) in chosen {
            if keep.iter().filter(|&&k| k).count() != kept_before {
                break;
            }
            let mut inter: Vec<usize> = prob.rows[i].iter().filter(|&&(j, a)| lab[j] == q && sg * a > 0.0).map(|&(j, _)| j).collect();
            inter.sort_unstable();
            for &j in &inter[1..] {
                prob.col_up[j] = 0.0;
                fixed[j] = true;
            }
            nfix += inter.len() - 1;
            nsets += 1;
            for (gi, mv) in moved.iter().enumerate() {
                if keep[gi] && mv.iter().any(|&(j, gj)| fixed[j] != fixed[gj]) {
                    keep[gi] = false;
                }
            }
        }
        if keep.iter().filter(|&&k| k).count() == kept_before || !keep.iter().any(|&k| k) {
            break;
        }
    }
    if verbose {
        eprintln!(
            "MIP: symmetry: SYMAMO fixed {nfix} columns to 0 in {nsets} orbit-row intersections; {} of {} generators kept ({passes} passes, {:.2}s)",
            keep.iter().filter(|&&k| k).count(),
            s.generators.len(),
            t0.elapsed().as_secs_f64()
        );
    }
    if nfix == 0 {
        return (Some(s), prob);
    }
    let gens: Vec<Vec<usize>> = s.generators.into_iter().zip(&keep).filter(|(_, &k)| k).map(|(g, _)| g).collect();
    (symmetry::Symmetry::from_generators(n, gens), prob)
}

fn add_symmetry_rows(prob: MipProblem, params: &MipParams, postsolve: &mut Vec<crate::presolve::PostsolveStep>, restart: bool) -> MipProblem {
    let verbose = params.verbose;
    let _pt = pretime::guard("sym");
    // `ENOMOTO_MIP_TICKFILL` の `p` (既定は切): 抜けるときに対称性の検出の手間 ([`symmetry::log_work`] の増え) を足す
    struct SymTicks(u64);
    impl Drop for SymTicks {
        fn drop(&mut self) {
            crate::ticks::pre_add(crate::ticks::PX_SYM, symmetry::log_work().wrapping_sub(self.0));
        }
    }
    let _st = SymTicks(symmetry::log_work());
    crate::ticks::pre_add(crate::ticks::PX_SYM_N, (prob.nnz + prob.m + prob.n) as u64);
    let t0 = std::time::Instant::now();
    // 診断 `ENOMOTO_MIP_SYMPROF` ([`symmetry::symprof`]): 抜けるときに秒の内訳を出す
    struct SymProfOut(std::time::Instant, bool);
    impl Drop for SymProfOut {
        fn drop(&mut self) {
            symmetry::prof_dump(if self.1 { "restart" } else { "first" }, self.0.elapsed().as_secs_f64());
        }
    }
    let _prof = symmetry::symprof().then(|| SymProfOut(t0, restart));
    let twin_orb = sym_twin_orbitope();
    let twins = if sym_twins() || twin_orb { symmetry::twin_classes(&prob) } else { Vec::new() };
    // 既定 (`ENOMOTO_MIP_NO_SYM_TWIN_ORBITOPE` で止める) で、生成元が動かさない整数列の双子の組から作る 1xk のオービトープ
    let mut twin_orbs: Vec<symmetry::Orbitope> = Vec::new();
    let t_twins = t0.elapsed().as_secs_f64();
    symmetry::prof_mark("twin_classes", t_twins);
    // `ENOMOTO_MIP_SUBB_SYM` のサブ MIP の検出は小さい上限 (`ENOMOTO_T_MIP_SUBB_SYM_TIME`)
    let in_sub = subb::sub_tables();
    let time_cap = if in_sub {
        tunable!("ENOMOTO_T_MIP_SUBB_SYM_TIME", 0.05, f64)
    } else if restart {
        tunable!("ENOMOTO_T_MIP_HO6_SYM_TIME", 5.0, f64)
    } else {
        tunable!("ENOMOTO_T_MIP_SYM_TIME", 0.3, f64)
    };
    let _note = in_sub.then(|| SubSymNote(t0));
    if restart && verbose {
        eprintln!("MIP: symmetry: detecting again after the restart (ENOMOTO_MIP_HO6_SYMRESTART, {} rows, {} free columns)", prob.m, (0..prob.n).filter(|&j| prob.col_lo[j] < prob.col_up[j]).count());
    }
    // `ENOMOTO_MIP_PRESOLVE_WORK` (試作): 時間 (0.3 秒) の代わりに手間 (`ENOMOTO_T_MIP_PRESOLVE_WORK_SYM`、細分化で読んだ非零などの数) で打ち切る
    // 2 つ目の上限 `ENOMOTO_T_MIP_PRESOLVE_WORK_SYM_LOG` は細分化の並べ替えを L (1 + log2 L) で数えたもの ([`symmetry::log_work`])。
    // 行が少なく長い問題 (nw04: 36 行で 1 行 1.7 万の非零) では 1 つ目の数え方が細分化を軽く見て、生成元を既定 (1〜2 個) より多く (3 個)
    // 見つけ、根のカットの経路が変わって遅くなる (1 個 7〜8 秒、2 個 9.5〜10.7 秒、3 個 12.5〜13.4 秒)。0.3 秒に掛かるほかの問題では
    // 1 つ目が先に効く
    let (time_cap, work_cap, log_cap) = if presolve_work() {
        (time_cap * presolve_work_safe(), tunable!("ENOMOTO_T_MIP_PRESOLVE_WORK_SYM", 2.5e7, f64) as u64, tunable!("ENOMOTO_T_MIP_PRESOLVE_WORK_SYM_LOG", 1.3e8, f64) as u64)
    } else {
        (time_cap, u64::MAX, u64::MAX)
    };
    let (sw0, vw0, lw0, rt0) = (symmetry::search_work(), symmetry::verify_work(), symmetry::log_work(), symmetry::refine_time());
    // `ENOMOTO_MIP_HO3_SYMNORM` (2026-11-06 から既定、`=0` で止める。analysis/highs_only_20261105/G3.md): 検出に渡す問題だけ、行の向き (-1 倍) を
    // 列の順によらない形にそろえる ((下限, 上限, 係数の並べた列) と (-上限, -下限, -係数) の小さい方)。行を -1 倍しても実行可能な集合は
    // 同じなので、写しで見つけた置換は元の問題の対称性でもある。前処理は `<= 2` と `>= -2` の 2 本を 1 本の幅つきの行にまとめるが、
    // 向きが行ごとにばらばらで (fastxgemm-n2r6s0t2 では -2 <= -a-b-c+d <= 2 が 1151 本、-2 <= -a+b+c+d <= 2 が 385 本)、
    // 行を -1 倍して写す対称性が見えない (生成元 1 個、HiGHS は 39 個)
    let symnorm = env_def!("ENOMOTO_MIP_HO3_SYMNORM", "1").is_some();
    let (mut sym_caps, mut sym_time) = ((work_cap, log_cap), time_cap);
    // `ENOMOTO_MIP_SYMSIGN` (2026-11-06 から既定、`=0` で止める。analysis/symsign_20261106.md・symsign_default_20261106.md): 同点の行
    // (-1 倍しても形が同じ行) を -1 倍でも写せるようにする写し ([`symmetry::detection_copy`]。向きのそろえも含む)。
    // `ENOMOTO_MIP_SYMSCALE` (試作、既定では使わない): 行を正の倍率でそろえる。
    // `ENOMOTO_MIP_SYMZERO` (2026-11-06 から既定、`=0` で止める): 向きのそろえを、右辺 0 の等式も係数で向きを決める形 (-0.0 を 0.0 にそろえる) で行う。
    // どちらも `ENOMOTO_MIP_HO3_SYMNORM=0` (向きをそろえない) のときは既定では働かない (明示すれば働く)
    let symsign = if symnorm { env_def!("ENOMOTO_MIP_SYMSIGN", "1").is_some() } else { env_str!("ENOMOTO_MIP_SYMSIGN").is_some_and(|v| v != "0") };
    let symscale = env_str!("ENOMOTO_MIP_SYMSCALE").is_some();
    let symzero = if symnorm { env_def!("ENOMOTO_MIP_SYMZERO", "1").is_some() } else { env_str!("ENOMOTO_MIP_SYMZERO").is_some_and(|v| v != "0") };
    // 試作 `ENOMOTO_MIP_PRESOLVE_DEPEQ` の `y` ([`solver::depeq_sym_view`]): 検出に渡す問題だけ、従属な等式を除いた写しにする
    let view = solver::depeq_sym_view(&prob, params);
    let det: &MipProblem = view.as_ref().unwrap_or(&prob);
    let normed = if symsign || symscale || symzero {
        let (q, [flipped, scaled, ties]) = symmetry::detection_copy(det, symscale, symsign);
        // 同点の行を二重にした分だけ確かめ ([`symmetry::detect`] の verify) の手間が増え、手間の上限に早く届いて試す組が減る
        // (neos-827175: 生成元 57 -> 46)。手間と時間の上限を写しの大きさ (非零 + 行) の比で広げ、試せる組の数を元の問題と同じくらいにする
        if ties > 0 {
            let r = (q.nnz + q.m) as f64 / (det.nnz + det.m).max(1) as f64;
            sym_caps = (((sym_caps.0 as f64) * r).min(u64::MAX as f64) as u64, ((sym_caps.1 as f64) * r).min(u64::MAX as f64) as u64);
            sym_time *= r;
        }
        if verbose {
            eprintln!("MIP: symmetry: SYMSIGN {symsign} SYMSCALE {symscale}: flipped {flipped}, scaled {scaled}, tie rows doubled {ties} of {} rows for the detection", det.m);
        }
        Some(q)
    } else if symnorm {
        let mut q = det.clone();
        let mut flipped = 0usize;
        for i in 0..q.m {
            let mut a: Vec<f64> = q.rows[i].iter().map(|t| t.1).collect();
            a.sort_by(f64::total_cmp);
            let mut b: Vec<f64> = q.rows[i].iter().map(|t| -t.1).collect();
            b.sort_by(f64::total_cmp);
            let ka = (q.row_lo[i], q.row_up[i]);
            let kb = (-q.row_up[i], -q.row_lo[i]);
            let cmp = ka.0.total_cmp(&kb.0).then(ka.1.total_cmp(&kb.1)).then_with(|| {
                for (x, y) in a.iter().zip(&b) {
                    let c = x.total_cmp(y);
                    if c != std::cmp::Ordering::Equal {
                        return c;
                    }
                }
                std::cmp::Ordering::Equal
            });
            if cmp == std::cmp::Ordering::Greater {
                flipped += 1;
                q.row_lo[i] = kb.0;
                q.row_up[i] = kb.1;
                for t in q.rows[i].iter_mut() {
                    t.1 = -t.1;
                }
                for t in q.rows[i].iter() {
                    if let Ok(k) = q.cols[t.0].binary_search_by_key(&i, |e| e.0) {
                        q.cols[t.0][k].1 = -q.cols[t.0][k].1;
                    } else if let Some(e) = q.cols[t.0].iter_mut().find(|e| e.0 == i) {
                        e.1 = -e.1;
                    }
                }
            }
        }
        if verbose {
            eprintln!("MIP: symmetry: HO3_SYMNORM flipped {flipped} of {} rows for the detection", q.m);
        }
        Some(q)
    } else {
        None
    };
    symmetry::prof_mark("detection_copy", t0.elapsed().as_secs_f64());
    // 試作 `ENOMOTO_MIP_PRELCG` の `F` ([`prelcg::front_seed`]): 主の求解の最初の検出では、前処理の一番前の検出の生成元 (`C` なら列の色も) を引き継ぐ
    let mut seed = (!in_sub && !restart && outer_first(&params)).then(prelcg::front_seed).flatten();
    // 試作 `ENOMOTO_MIP_SYMKEEP` の `c` ([`symkeep`]): 元の群の生成元を種として渡す (今の問題で確かめて通ったものだけ群に入る)。
    // 再スタートの検出でも、列の数が元と同じなら渡す
    if symkeep::has('c') && !in_sub {
        let g = symkeep::seed(prob.n);
        if !g.is_empty() {
            match &mut seed {
                Some((gens, _)) => gens.extend(g),
                None => seed = Some((g, Vec::new())),
            }
        }
    }
    if symkeep::on() && !in_sub {
        symkeep::stage(if restart { "before the detection at a restart" } else { "before the detection" }, &prob);
    }
    let (sym, sym_work) = match &seed {
        Some((gens, cols)) => {
            let (sym, w, _) = sympre::detect_seeded(normed.as_ref().unwrap_or(det), sym_time, tunable!("ENOMOTO_T_MIP_SYM_TRIES", 2000usize, usize), sym_caps.0, sym_caps.1, &twins, (!cols.is_empty()).then_some(&cols[..]), gens, verbose);
            if verbose {
                eprintln!("MIP: PRELCG F: the symmetry detection at the end of the presolve with {} front generators and {} front column colors: {} generators", gens.len(), cols.len(), sym.as_ref().map_or(0, |s| s.generators.len()));
            }
            (sym, w)
        }
        None => sympre::detect(normed.as_ref().unwrap_or(det), sym_time, tunable!("ENOMOTO_T_MIP_SYM_TRIES", 2000usize, usize), sym_caps.0, sym_caps.1, &twins, verbose),
    };
    // 診断用 (`ENOMOTO_MIP_DEBUG_DUMP_SYMGRAPH=ファイル`、analysis/sassy_20261110.md): 最初の検出に渡した問題と生成元を書き出す
    if let Some(f) = env_str!("ENOMOTO_MIP_DEBUG_DUMP_SYMGRAPH").filter(|_| !in_sub && !restart) {
        let gens: &[Vec<usize>] = sym.as_ref().map(|s| &s.generators[..]).unwrap_or(&[]);
        sympre::dump(normed.as_ref().unwrap_or(det), &twins, gens, t0.elapsed().as_secs_f64(), &f);
    }
    symmetry::prof_mark("detect", t0.elapsed().as_secs_f64());
    // 試作 `ENOMOTO_MIP_SYMKEEP`: 検出した群の大きさ (自由な列の上) と、種の生成元のうち通ったもの
    if symkeep::on() && !in_sub {
        let free: Vec<bool> = (0..prob.n).map(|j| prob.col_lo[j] < prob.col_up[j]).collect();
        let gens: &[Vec<usize>] = sym.as_ref().map(|s| &s.generators[..]).unwrap_or(&[]);
        let (g, m, o, mx) = symkeep::group_stats(prob.n, gens, Some(&free));
        let tv = std::time::Instant::now();
        // 種のうち今の問題で成り立つ数は、診断の `d` のときだけ数える (数えるのに生成元を確かめ直すので)
        let held = if symkeep::has('c') && symkeep::has('d') { symkeep::valid_idx(&prob).len() } else { 0 };
        eprintln!("MIP: SYMKEEP detected{}: {g} generators, {m} moved free columns, {o} orbits (largest {mx}); original generators holding and passed as seeds {held} (counted in {:.3}s)", if restart { " at a restart" } else { "" }, tv.elapsed().as_secs_f64());
        if let Some(l) = symkeep::ex_line() {
            eprintln!("MIP: SYMKEEP expanded{}: {l}", if restart { " at a restart" } else { "" });
        }
    }
    // 試作 `ENOMOTO_MIP_ROWSYMH` の `d` ([`rowsym::post`]): 木の問題の G_row を検出し、検出した G と並べて出す
    // `h` ([`rowsym::improve_point`]) も、ここで検出した G_row を使う
    if (rowsym::diag() || rowsym::heur() || rowsym::tree_diag() || rowsym::dom_cuts()) && !in_sub && !restart {
        let gens: &[Vec<usize>] = sym.as_ref().map(|s| &s.generators[..]).unwrap_or(&[]);
        rowsym::post(&prob, gens, sym_time, sym_caps, verbose);
    }
    drop(normed);
    drop(view);
    // 双子の組の扱い: 探索で見つけた生成元が動かす組は入れ替えを生成元に足し (対称性で扱う)、ほかは併合する (併合できないもの
    // (下限が無限、整数列で境界が整数でない) も入れ替えを足す)。足す入れ替えは `ENOMOTO_T_MIP_SYM_TWIN_GENS` 個 (既定 500) と、
    // 生成元の大きさ (列の数) の合計 2e7 までに抑える
    let (sym, prob) = if twins.is_empty() {
        (sym, prob)
    } else {
        let n = prob.n;
        let mut moved = vec![false; n];
        if let Some(s) = &sym {
            for g in &s.generators {
                for j in 0..n {
                    if g[j] != j {
                        moved[j] = true;
                    }
                }
            }
        }
        // 整数列の組は、併合した列の上限が行から組の列の上限まで締まる (0-1 列なら 0-1 のまま) ときだけ併合する。締まらないと
        // 一般整数列になり、0-1 列向けの手法・ヒューリスティクスが弱まる (swath1: 費用 0 で 1 行だけの 0-1 列 28 本が [0, 28] の
        // 1 列になり、根の RINS の解が 395 -> 517 と悪く、再スタートの固定が 1114 -> 1 列に減った)。行の最小活動量 (無限の項の数つき)
        // を 1 回作り、組の列の分を引いて求める
        let act_min: Vec<(f64, usize)> = (0..prob.m)
            .map(|i| {
                let (mut v, mut inf) = (0.0, 0usize);
                for &(j, a) in &prob.rows[i] {
                    let b = if a > 0.0 { prob.col_lo[j] } else { prob.col_up[j] };
                    if b.is_finite() { v += a * b } else { inf += 1 }
                }
                (v, inf)
            })
            .collect();
        let act_max: Vec<(f64, usize)> = (0..prob.m)
            .map(|i| {
                let (mut v, mut inf) = (0.0, 0usize);
                for &(j, a) in &prob.rows[i] {
                    let b = if a > 0.0 { prob.col_up[j] } else { prob.col_lo[j] };
                    if b.is_finite() { v += a * b } else { inf += 1 }
                }
                (v, inf)
            })
            .collect();
        let sum_ub = |c: &Vec<usize>| -> f64 {
            // z = 組の列の和。a > 0 の行: a z <= row_up - (組の外の最小活動量)。a < 0 の行: a z >= row_lo - (組の外の最大活動量)
            let lo = prob.col_lo[c[0]];
            let k = c.len() as f64;
            let mut ub: f64 = c.iter().map(|&j| prob.col_up[j]).sum();
            for &(i, a) in &prob.cols[c[0]] {
                // 組の列は最小活動量 (a > 0) にも最大活動量 (a < 0) にも下限で入っている
                let (bound, (v, inf)) = if a > 0.0 { (prob.row_up[i], act_min[i]) } else { (prob.row_lo[i], act_max[i]) };
                if !bound.is_finite() || !lo.is_finite() || inf > 0 {
                    continue;
                }
                // `ENOMOTO_MIP_UNIFY_FIX` の `m`: 丸めの余裕を `merge_twin_classes` (`FZ2_FIX` の `m`) と同じ 1e-6 にする
                ub = ub.min((bound - (v - a * lo * k)) / a + if solver::unify_fix('m') { 1e-6 } else { 1e-9 });
            }
            ub.floor()
        };
        let mergeable = |c: &Vec<usize>| {
            c.iter().all(|&j| prob.col_lo[j].is_finite())
                && (!prob.is_int[c[0]] || (c.iter().all(|&j| prob.col_lo[j].fract() == 0.0 && prob.col_up[j].fract() == 0.0) && sum_ub(c) <= prob.col_up[c[0]]))
        };
        let cap = tunable!("ENOMOTO_T_MIP_SYM_TWIN_GENS", 500usize, usize).min((2e7 / n.max(1) as f64) as usize);
        let (mut merge, mut keep): (Vec<Vec<usize>>, Vec<Vec<usize>>) = (Vec::new(), Vec::new());
        for c in twins {
            if twin_orb {
                // 併合せず、生成元が動かさない整数列の組は 1xk のオービトープ (連続列の組は分枝しないので扱わない)
                if c.iter().any(|&j| moved[j]) {
                    keep.push(c);
                } else if prob.is_int[c[0]] {
                    twin_orbs.push(symmetry::Orbitope { vars: vec![c.clone()], packing: false, row_packing: vec![false], swaps: Vec::new(), local: true, static_pp: false, hidden: Default::default() });
                }
            } else if !c.iter().any(|&j| moved[j]) && mergeable(&c) {
                merge.push(c);
            } else {
                keep.push(c);
            }
        }
        if verbose && twin_orb {
            eprintln!("MIP: symmetry: twins as orbitopes: {} classes ({} columns)", twin_orbs.len(), twin_orbs.iter().map(|o| o.vars[0].len()).sum::<usize>());
        }
        let mut gens = sym.map(|s| s.generators).unwrap_or_default();
        let mut added = 0usize;
        let mut dropped = 0usize;
        for c in &keep {
            for w in c.windows(2) {
                if added >= cap {
                    dropped += 1;
                    continue;
                }
                let mut g: Vec<usize> = (0..n).collect();
                g.swap(w[0], w[1]);
                gens.push(g);
                added += 1;
            }
        }
        let merged_cols: usize = merge.iter().map(|c| c.len() - 1).sum();
        if verbose {
            eprintln!(
                "MIP: symmetry: twins {} classes ({:.3}s): merged {} classes ({merged_cols} columns), {} classes left to the symmetry handling ({added} swaps as generators{})",
                merge.len() + keep.len(),
                t_twins,
                merge.len(),
                keep.len(),
                if dropped > 0 { format!(", {dropped} dropped by the cap") } else { String::new() }
            );
        }
        // 診断用 (`ENOMOTO_MIP_DEBUG_TWINS`): 組ごとの大きさ・整数性・境界・費用・列の非零の数・併合するか
        if env_str!("ENOMOTO_MIP_DEBUG_TWINS").is_some() {
            for (c, m) in merge.iter().map(|c| (c, true)).chain(keep.iter().map(|c| (c, false))).take(40) {
                let j = c[0];
                eprintln!("TWINS: {} cols, int {}, bounds [{}, {}], cost {}, nnz {}, merge {m}, first {:?}", c.len(), prob.is_int[j], prob.col_lo[j], prob.col_up[j], prob.cost[j], prob.cols[j].len(), &c[..c.len().min(4)]);
            }
        }
        let prob = if merge.is_empty() { prob } else { merge_twin_classes(prob, &merge, postsolve) };
        (symmetry::Symmetry::from_generators(n, gens), prob)
    };
    // 試作 `ENOMOTO_MIP_SYMAMO` (既定では使わない。analysis/cpsatpre_20261202 5 節): 「高々 1 つ」の行に入る軌道を、代表の 1 列を残して 0 に固定する
    // ([`sym_amo_fix`])。固定は下の SYM_ORIG より前に入れる (ヒューリスティクスの解も固定を守る)
    let (sym, prob) = if env_str!("ENOMOTO_MIP_SYMAMO").is_some_and(|v| v != "0") && !in_sub { sym_amo_fix(sym, prob, verbose) } else { (sym, prob) };
    // 対称性の行・固定を加える前の問題 (ヒューリスティクスはこちらで解を探し、並べ替えてから使う)
    SYM_ORIG.with(|t| *t.borrow_mut() = Some(std::sync::Arc::new(prob.clone())));
    SYM_SST_CHAIN.with(|t| *t.borrow_mut() = None);
    let td = t0.elapsed().as_secs_f64();
    let sym_diag = format!("detect {td:.2}s, refine {:.2}s, log work {}", symmetry::refine_time() - rt0, symmetry::log_work() - lw0);
    // 双子のオービトープだけのとき (探索で生成元が見つからない) も、下でオービトープを置くため空の対称性で続ける
    let sym = if sym.is_none() && !twin_orbs.is_empty() { Some(symmetry::Symmetry { generators: Vec::new(), orbit: vec![usize::MAX; prob.n], num_orbits: 0 }) } else { sym };
    if verbose && (env_def!("ENOMOTO_MIP_HO6_SYMWORK", "1").is_some() || env_def!("ENOMOTO_MIP_HO6_SYMREFINE", "1").is_some()) {
        let (c, k) = symmetry::refine_capped();
        eprintln!("MIP: symmetry: refinements stopped by the iteration cap {c} of {k} (ENOMOTO_MIP_HO6_SYMREFINE {})", env_def!("ENOMOTO_MIP_HO6_SYMREFINE", "1").is_some());
    }
    // 試作 `ENOMOTO_MIP_SYMREFL` (analysis/symdyn_20261110.md): 反転を含む対称性を列を 2 倍にした写しで探す。lex-leader の行
    // (`ENOMOTO_MIP_NO_SYM_OF`) とは混ぜない。下でオービトープの列を動かすものを除いて置く
    let refl = if symdyn::symrefl() && !in_sub && sym_of() { symdyn::detect_reflections(&prob, tunable!("ENOMOTO_T_MIP_SYMREFL_TIME", 1.0, f64), verbose) } else { Vec::new() };
    // 試作 `ENOMOTO_MIP_PRELCG` の段 1b ([`prelcg::after_detect`]): 対称性の検出の後・対称性を崩す行を足す前に、前処理の LCG の続きを回し、
    // 示した固定・同値を生成元で軌道ごとに広げて返す (主の求解の最初の求解だけ)
    let prob = if prelcg::on() && !in_sub && !restart {
        let gens: &[Vec<usize>] = sym.as_ref().map_or(&[][..], |s| &s.generators[..]);
        prelcg::after_detect(prob, gens, outer_first(&params), verbose)
    } else {
        prob
    };
    // 試作 `ENOMOTO_MIP_ROWPROBE` (既定は切、[`rowprobe`]): 行の活動を端の値と仮定して LCG を回し、矛盾した行の端を締める
    let prob = if rowprobe::on() && !in_sub && !restart && outer_first(&params) { rowprobe::run(prob, verbose) } else { prob };
    let Some(sym) = sym else {
        if !refl.is_empty() {
            symdyn::set_refl(refl);
            if !params.submip {
                carry::set_sym_active();
            }
        }
        if verbose {
            eprintln!("MIP: symmetry: none ({:.2}s, work {sym_work}, search {}, verify {}, {sym_diag})", t0.elapsed().as_secs_f64(), symmetry::search_work() - sw0, symmetry::verify_work() - vw0);
        }
        return prob;
    };
    // 読むのは試作 `ENOMOTO_MIP_LCGSYM` だけ (生成元 1 本が列の数の長さなので、使わない写しは持たない)
    if !in_sub && hybrid::lcgsym('*') {
        SYM_ALL_GENS.with(|t| *t.borrow_mut() = Some(std::rc::Rc::new(sym.generators.clone())));
    }
    if !params.submip {
        carry::set_sym_active();
    }
    // 完全オービトープは探索中の固定 (orbitopal fixing) で扱い、残りの生成元だけ lex-leader の行にする
    symmetry::prof_mark("twins_amo", t0.elapsed().as_secs_f64());
    let (mut orbs, mut used) = if env_str!("ENOMOTO_MIP_NO_ORBITOPE").is_none() { symmetry::find_orbitopes(&prob, &sym) } else { (Vec::new(), vec![false; sym.generators.len()]) };
    // `ENOMOTO_MIP_ORBGRP` (既定 `m`、`0` で切。[`symmetry::find_orbitopes_grp`]、analysis/orbgrp_20261209・symdef_20261209): 上で使わなかった成分を、群の構造から
    // 完全オービトープにする (生成元が 2-巡回の形でなくても、列の上の群が対称群なら)
    if symmetry::orbgrp() && env_str!("ENOMOTO_MIP_NO_ORBITOPE").is_none() {
        let tg = std::time::Instant::now();
        let (go, gused) = symmetry::find_orbitopes_grp(
            &prob,
            &sym,
            &used,
            // 試作 `ENOMOTO_MIP_ORBGRP_LAZYK` ([`symmetry::orbgrp_lazyk`]): 核の元を探さない形は手間の上限を `ENOMOTO_T_MIP_ORBGRP_WORK_LAZYK` (2e9) にする
            if symmetry::orbgrp_lazyk() { tunable!("ENOMOTO_T_MIP_ORBGRP_WORK_LAZYK", 2_000_000_000u64, u64) } else { tunable!("ENOMOTO_T_MIP_ORBGRP_WORK", 50_000_000u64, u64) },
            tunable!("ENOMOTO_T_MIP_ORBGRP_MAXS", 256usize, usize),
        );
        for &k in &gused {
            used[k] = true;
        }
        if verbose {
            let rows: usize = go.iter().map(|o| o.vars.len()).sum();
            eprintln!("MIP: symmetry: ORBGRP: {} orbitopes ({rows} rows) from {} generators ({:.2}s)", go.len(), gused.len(), tg.elapsed().as_secs_f64());
        }
        orbs.extend(go);
    }
    symmetry::prof_mark("orbitopes", t0.elapsed().as_secs_f64());
    orbs.extend(twin_orbs);
    // `ENOMOTO_MIP_SYM_PPLEX` (既定、`=0` で切る。[`symmetry::packing_orbisacks`]、analysis/scipsym_20261120/): 詰め込みの行に入る対合の多い成分を、
    // 対合ごとの 2 列の静的な詰め込みオービトープ (lex-leader の orbisack) で扱う。根で各オービトープの 1 行目の右の列を 0 に固定し
    // (下の `pplex_fix`)、ORBPP_REPROBE の伝播・プロービングにかける。サブ MIP では使わない
    let mut pplex_fix: Vec<usize> = Vec::new();
    if sym_pplex() && !in_sub {
        let mut orb_moved = vec![false; prob.n];
        for o in &orbs {
            for line in &o.vars {
                for &j in line {
                    orb_moved[j] = true;
                }
            }
            for (_, _, perm) in &o.swaps {
                for (j, &t) in perm.iter().enumerate() {
                    if t != j {
                        orb_moved[j] = true;
                    }
                }
            }
        }
        let tp = std::time::Instant::now();
        let (pp, pused, st) = symmetry::packing_orbisacks(
            &prob,
            &sym,
            &used,
            &orb_moved,
            tunable!("ENOMOTO_T_MIP_SYM_PPLEX_NEW", 100usize, usize),
            tunable!("ENOMOTO_T_MIP_SYM_PPLEX_WORK", 50_000_000u64, u64),
        );
        for &k in &pused {
            used[k] = true;
        }
        pplex_fix = pp.iter().map(|o| o.vars[0][1]).collect();
        if verbose {
            let rows: usize = pp.iter().map(|o| o.vars.len()).sum();
            eprintln!(
                "MIP: symmetry: PPLEX: {} of {} components upgraded, {} packing orbisacks ({rows} rows) from {} generators and {} new involutions ({:.2}s)",
                st[1], st[0], pp.len(), pused.len(), st[2], tp.elapsed().as_secs_f64()
            );
        }
        orbs.extend(pp);
    }
    let mut in_orb = vec![false; prob.n];
    for o in &orbs {
        for line in &o.vars {
            for &j in line {
                in_orb[j] = true;
            }
        }
    }
    // 試作 `ENOMOTO_MIP_SYM_SST` ([`symmetry::sst_pairs_except`]): orbital fixing の代わりに Schreier-Sims の表のカットの行を足す
    // (SCIP 10 は fhnw-binpack4-4 をこれで 10 秒で実行不能と示す。analysis/hang_20261117/README.md)。サブ MIP では使わない
    let sst = (sym_sst() || (sym_sst_feas() && prob.cost.iter().all(|&c| c == 0.0))) && !in_sub;
    let of = sym_of() && !sst;
    let pairs = if of {
        Vec::new()
    } else if sst {
        let (pairs, levels, chain) = symmetry::sst_pairs_except(
            &sym,
            &used,
            &in_orb,
            tunable!("ENOMOTO_T_MIP_SYM_SST_GENS", 64usize, usize),
            tunable!("ENOMOTO_T_MIP_SYM_SST_WORK", 50_000_000u64, u64),
            sym_sst_x(),
        );
        if verbose {
            eprintln!("MIP: symmetry: SST cuts: {} rows in {levels} levels{}", pairs.len(), if sym_sst_x() { " (solutions mapped to the SST representative, ENOMOTO_MIP_SYM_SST=x)" } else { "" });
        }
        if !chain.is_empty() {
            SYM_SST_CHAIN.with(|t| *t.borrow_mut() = Some(std::rc::Rc::new(chain)));
        }
        pairs
    } else {
        symmetry::lex_leader_pairs_except(&sym, &used, &in_orb)
    };
    if (sym_cuts() || sym_avg().is_some()) && pairs.is_empty() && env_str!("ENOMOTO_MIP_ORBITOPE_STATIC").is_none() && !sym.generators.is_empty() {
        SYM_CUT_GENS.with(|t| *t.borrow_mut() = Some(std::rc::Rc::new(sym.generators.clone())));
    }
    if of {
        // オービトープの生成元が動かす列 (オービトープの外の列を含む) を動かす生成元は使わない (群が直積に分かれる
        // ときだけ、オービトープの固定と orbital fixing を混ぜてよい。HiGHS もオービトープの成分の置換を落とす)
        let mut orb_moved = in_orb.clone();
        for o in &orbs {
            for (_, _, perm) in &o.swaps {
                for (j, &t) in perm.iter().enumerate() {
                    if t != j {
                        orb_moved[j] = true;
                    }
                }
            }
        }
        let mut gens = symmetry::lex_leader_generators_except(&sym, &used, &orb_moved);
        // `ENOMOTO_MIP_SUBB_SYM` の `ENOMOTO_T_MIP_SUBB_SYM_OF_MAX` (既定は上限なし): サブ MIP では生成元がこの数より多ければ orbital fixing を
        // 使わない (オービトープは使う。trento1 では生成元 931 のサブ MIP の 1 ノードが約 2.5 倍遅かった)
        if in_sub && gens.len() > tunable!("ENOMOTO_T_MIP_SUBB_SYM_OF_MAX", usize::MAX, usize) {
            gens.clear();
        }
        if verbose {
            eprintln!("MIP: symmetry: orbital fixing with {} of {} generators", gens.len(), sym.generators.len());
        }
        if env_str!("ENOMOTO_MIP_SYMCOMP_DIAG").is_some() && !in_sub {
            eprintln!("MIP: symmetry: SYMCOMP {}", symdyn::component_diag(prob.n, &sym.generators, &used, &orb_moved));
        }
        SYM_OF_GENS.with(|t| *t.borrow_mut() = Some(std::rc::Rc::new(gens)));
        if !refl.is_empty() {
            let k0 = refl.len();
            let refl: Vec<symdyn::SignedGen> = refl.into_iter().filter(|s| s.moves.iter().all(|m| !orb_moved[m.0 as usize] && !orb_moved[m.1 as usize])).collect();
            if verbose {
                eprintln!("MIP: symmetry: SYMREFL keeps {} of {k0} reflection generators (not moving orbitope columns)", refl.len());
            }
            symdyn::set_refl(refl);
        }
    } else {
        SYM_LEX_GENS.with(|t| *t.borrow_mut() = Some(std::rc::Rc::new(symmetry::lex_leader_generators_except(&sym, &used, &in_orb))));
    }
    // パッキング・分割の行 (係数が全て 1、右辺 <= 1) に含まれるオービトープの行だけで作ったオービトープに置き換える
    // (列の入れ替えは全体の対称性なので、その部分行列の列を辞書式に並べた解が必ずある)。パッキングの行が半分以上の
    // ときだけ。すると列 c の最初の 1 は行 c 以降なので、x_{i,c} = 0 (c > i) を根で固定できる
    let mut orbs = orbs;
    let mut prob = prob;
    let mut static_fix = 0usize;
    for j in pplex_fix {
        if prob.col_up[j] > 0.0 && prob.col_lo[j] <= 0.0 {
            prob.col_up[j] = 0.0;
            static_fix += 1;
        }
    }
    // 既定は動的な orbitopal fixing (分枝した行をその順に使う、HiGHS と同じ): 行ごとのパッキングの印だけ付ける。
    // 根での固定 (x_{i,c} = 0, c > i) は行の固定の順に依るので、動的な固定とは混ぜられない
    let static_orbitope = env_str!("ENOMOTO_MIP_ORBITOPE_STATIC").is_some();
    for o in orbs.iter_mut() {
        let flags: Vec<bool> = o
            .vars
            .iter()
            .map(|line| {
                let set: crate::fixhash::HashSet<usize> = line.iter().copied().collect();
                prob.cols[line[0]].iter().any(|&(i, _)| {
                    let r = &prob.rows[i];
                    prob.row_up[i] <= 1.0 + 1e-9 && r.iter().all(|&(k, a)| a == 1.0 && prob.col_lo[k] >= 0.0) && r.iter().filter(|&&(k, _)| set.contains(&k)).count() == line.len()
                })
            })
            .collect();
        o.row_packing = flags;
        o.packing = o.row_packing.iter().all(|&b| b);
    }
    if static_orbitope && env_str!("ENOMOTO_MIP_NO_PACKING_ORBITOPE").is_none() {
        for o in orbs.iter_mut() {
            let packing_rows: Vec<Vec<usize>> = o
                .vars
                .iter()
                .filter(|line| {
                    let set: crate::fixhash::HashSet<usize> = line.iter().copied().collect();
                    let j0 = line[0];
                    prob.cols[j0].iter().any(|&(i, _)| {
                        let r = &prob.rows[i];
                        prob.row_up[i] <= 1.0 + 1e-9 && r.iter().all(|&(k, a)| a == 1.0 && prob.col_lo[k] >= 0.0) && r.iter().filter(|&&(k, _)| set.contains(&k)).count() == line.len()
                    })
                })
                .cloned()
                .collect();
            if 2 * packing_rows.len() >= o.vars.len() && !packing_rows.is_empty() {
                for (i, line) in packing_rows.iter().enumerate() {
                    for (c, &j) in line.iter().enumerate() {
                        if c > i && prob.col_up[j] > 0.0 {
                            prob.col_up[j] = 0.0;
                            static_fix += 1;
                        }
                    }
                }
                let k = packing_rows.len();
                o.vars = packing_rows;
                o.packing = true;
                o.row_packing = vec![true; k];
            }
        }
    }
    if verbose && static_fix > 0 {
        eprintln!("MIP: symmetry: packing orbitopes fixed {static_fix} columns to 0");
    }
    // ここまでに静的なのは PPLEX ([`symmetry`] の packing orbisack) のオービトープ (cod105 は 66 個、下の cond の対象ではない)
    if !static_orbitope && env_def!("ENOMOTO_MIP_ORBPP", "cond").is_some() && orbs.iter().any(|o| o.static_pp) {
        // 静的な固定で対称性を崩したので、根のカットの対称な像 (`ENOMOTO_MIP_SYM_CUTS`) は使えない
        SYM_CUT_GENS.with(|t| *t.borrow_mut() = None);
    }
    // `ENOMOTO_MIP_ORBPP_REPROBE` (2026-11-19 から既定で使う。`=0` で使わない。analysis/scipslow_20261119 の 4・6・7 節): 静的なオービトープの固定の後に、
    // 行の伝播・オービトープの固定・プロービング (固定だけ) を繰り返し、冗長になった行を外す ([`orbpp_reprobe`])。静的なオービトープがなければ何もしない
    if static_fix > 0 && orbs.iter().any(|o| o.static_pp) && env_def!("ENOMOTO_MIP_ORBPP_REPROBE", "1").is_some() {
        let t0 = std::time::Instant::now();
        let st = orbpp_reprobe(&mut prob, &orbs);
        if verbose {
            eprintln!(
                "MIP: symmetry: ORBPP_REPROBE: {} rounds, fixed by propagation {}, by the orbitopes {}, by probing {}, free binaries {} -> {}, redundant rows dropped {} ({:.2}s)",
                st[0] % 1000, st[1], st[2], st[3], st[4], st[5], st[0] / 1000, t0.elapsed().as_secs_f64()
            );
        }
    }
    // `ENOMOTO_MIP_ORBPP` (既定で使う。`=0` で切る。analysis/vsscip_slow_20261118/g1・analysis/orbpp_20261121): 成分ごとに扱いを選ぶ。0-1 で局所でなく、
    // 過半の行がパッキング・分割の行に含まれるオービトープだけを静的に扱い (根で x_{i,c} = 0 (c > i) を固定し、木では全ての行を固定の順で使う)、
    // ほかは動的なまま (van Doornmalen・Hojny の 5.1 節 (c)、SCIP の orbitope_pp)。オービトープどうしは列が交わらないので、成分ごとに違う規則の代表を
    // 残してよい (群が直積に分かれる)。静的にするかは写しの問題で決める: 静的に固定した写しに [`orbpp_reprobe`] をかけ、比べのために、静的にしない写しにも
    // 同じ REPROBE をかける (オービトープによらない伝播・プロービングの固定を差し引くため)。静的にした写しだけで固定された列 (静的固定そのものは除く) が
    // 1 列でもあればその写しを採り、0 なら捨てて動的に戻す。閾値は置かない。neos-911970 (固定 0、静的にすると遅くなる) と misc07 (45 列、2.3 倍速い)・
    // graph20-20-1rand (2183 列が約 340 列) を分ける。行の数 (3 以上)・列の数 (10 以上はいつも静的) の下限は 2026-12-24 に消した
    // (analysis/noconst_20261224 の 8 節)。REPROBE を切れば (`ENOMOTO_MIP_ORBPP_REPROBE=0`) 決められないので動的なまま
    if !static_orbitope && env_def!("ENOMOTO_MIP_ORBPP", "cond").is_some() && env_def!("ENOMOTO_MIP_ORBPP_REPROBE", "1").is_some() {
        let mut q = prob.clone();
        let mut o2 = orbs.clone();
        let mut add = 0usize;
        let mut sfix = vec![false; q.n];
        let mut k_new = 0usize;
        for o in o2.iter_mut() {
            if o.static_pp {
                continue;
            }
            let binary = o.vars.iter().flatten().all(|&j| q.is_int[j] && q.col_lo[j] >= 0.0 && q.col_up[j] <= 1.0);
            let rows: Vec<usize> = (0..o.vars.len()).filter(|&i| o.row_packing[i]).collect();
            if o.local || 2 * rows.len() < o.vars.len() || rows.is_empty() || !binary {
                continue;
            }
            let swaps = std::mem::take(&mut o.swaps);
            *o = o.sub_rows(&rows);
            o.swaps = swaps;
            o.static_pp = true;
            k_new += 1;
            for (i, line) in o.vars.iter().enumerate() {
                for (c, &j) in line.iter().enumerate() {
                    if c > i && q.col_up[j] > 0.0 {
                        q.col_up[j] = 0.0;
                        sfix[j] = true;
                        add += 1;
                    }
                }
            }
        }
        if k_new > 0 {
            let t0 = std::time::Instant::now();
            let mut q0 = prob.clone();
            let st0 = orbpp_reprobe(&mut q0, &orbs);
            let st = orbpp_reprobe(&mut q, &o2);
            let fixed = |p: &MipProblem, j: usize| p.col_lo[j] == p.col_up[j];
            let mut new = (0..q.n).filter(|&j| q.is_int[j] && !sfix[j] && fixed(&q, j) && !fixed(&q0, j)).count();
            if verbose {
                eprintln!(
                    "MIP: symmetry: ORBPP cond: {k_new} orbitopes, static fixed {add}, REPROBE fixed {} (propagation {}, orbitopes {}, probing {}), without them {}, new {new} -> {} ({:.2}s)",
                    st[1] + st[2] + st[3],
                    st[1],
                    st[2],
                    st[3],
                    st0[1] + st0[2] + st0[3],
                    if new > 0 { "static" } else { "reverted to dynamic" },
                    t0.elapsed().as_secs_f64()
                );
            }
            // `ENOMOTO_MIP_ORBDIR` (既定は `g`、`0` で使わない。[`orbdir`]、analysis/perm_orbdir_20261227): 行の順を入力の並びでなく問題の中身で選び直した写しも作り、
            // 自由な整数列が減るときだけそちらを採る。採らなければ数えを戻す (道筋は既定と同じ)
            if orbdir::on() {
                let td = std::time::Instant::now();
                let meter = orbdir::Meter::new();
                let mut o3 = o2.clone();
                let pick: Vec<bool> = o2.iter().zip(&orbs).map(|(a, b)| a.static_pp && !b.static_pp).collect();
                let mut take = false;
                if orbdir::reorder(&prob, &mut o3, &pick, orbpp_reprobe_cap(&prob), verbose) {
                    let mut q3 = prob.clone();
                    let mut sfix3 = vec![false; q3.n];
                    for (o, _) in o3.iter().zip(&pick).filter(|(_, &b)| b) {
                        for (i, line) in o.vars.iter().enumerate() {
                            for &j in line.iter().skip(i + 1).filter(|&&j| prob.col_up[j] > 0.0) {
                                q3.col_up[j] = 0.0;
                                sfix3[j] = true;
                            }
                        }
                    }
                    let st3 = orbpp_reprobe(&mut q3, &o3);
                    let new3 = (0..q3.n).filter(|&j| q3.is_int[j] && !sfix3[j] && fixed(&q3, j) && !fixed(&q0, j)).count();
                    let free = |p: &MipProblem| (0..p.n).filter(|&j| p.is_int[j] && !fixed(p, j)).count();
                    let (f_def, f3) = (free(if new > 0 { &q } else { &q0 }), free(&q3));
                    take = new3 > 0 && (f3 < f_def || orbdir::always());
                    if verbose {
                        eprintln!(
                            "MIP: symmetry: ORBDIR: REPROBE fixed {} (propagation {}, orbitopes {}, probing {}), new {new3}, free integers {f_def} -> {f3}: {} ({:.2}s)",
                            st3[1] + st3[2] + st3[3],
                            st3[1],
                            st3[2],
                            st3[3],
                            if take { "taken" } else { "not taken" },
                            td.elapsed().as_secs_f64()
                        );
                    }
                    if take {
                        (q, o2, new) = (q3, o3, new3);
                    }
                }
                if !take {
                    meter.restore();
                }
            }
            if new > 0 {
                prob = q;
                orbs = o2;
                SYM_CUT_GENS.with(|t| *t.borrow_mut() = None);
            }
        }
    }
    if env_str!("ENOMOTO_MIP_SYM_DEBUG").is_some() {
        // オービトープの各行に、その行の列だけからなる (他の列も含んでよい) 集合分割・パッキング行があるか
        for o in &orbs {
            let mut packing = 0;
            for line in &o.vars {
                let set: crate::fixhash::HashSet<usize> = line.iter().copied().collect();
                let has = prob.rows.iter().enumerate().any(|(i, r)| prob.row_up[i] == 1.0 && r.iter().all(|&(_, a)| a == 1.0) && line.iter().all(|j| r.iter().any(|&(k, _)| k == *j)) && r.iter().filter(|&&(k, _)| set.contains(&k)).count() == line.len());
                packing += has as usize;
            }
            eprintln!("SYM orbitope {}x{}: {} of {} rows lie in a packing/partitioning row", o.vars.len(), o.vars[0].len(), packing, o.vars.len());
        }
    }
    if verbose && !orbs.is_empty() {
        let dims: Vec<String> = orbs.iter().map(|o| format!("{}x{}{}", o.vars.len(), o.vars[0].len(), if o.packing { " packing" } else { "" })).collect();
        eprintln!("MIP: symmetry: {} full orbitopes ({})", orbs.len(), dims.join(", "));
    }
    // 診断 `ENOMOTO_MIP_DIAG_ORBDUMP=<ファイル>` (既定は切、解き方は変えない、analysis/slow_coll_20261219/neos-826650.md): 完全オービトープの
    // 行列 (行ごとの列の番号) とパッキングの行の印を 1 個 1 行の JSON で書き足す (分枝した列のオービトープの位置を数えるため)
    if let Some(f) = env_str!("ENOMOTO_MIP_DIAG_ORBDUMP").filter(|_| !params.submip) {
        use std::io::Write;
        if let Ok(mut w) = std::fs::OpenOptions::new().create(true).append(true).open(f) {
            for (k, o) in orbs.iter().enumerate() {
                let rows: Vec<String> = o.vars.iter().map(|r| format!("[{}]", r.iter().map(|j| j.to_string()).collect::<Vec<_>>().join(","))).collect();
                let pk: Vec<&str> = o.row_packing.iter().map(|&b| if b { "1" } else { "0" }).collect();
                let _ = writeln!(w, "{{\"k\": {k}, \"restarts\": {}, \"rows\": [{}], \"row_packing\": [{}]}}", params.restarts, rows.join(","), pk.join(","));
            }
        }
    }
    ORBITOPES.with(|t| *t.borrow_mut() = Some(std::rc::Rc::new(orbs)));
    if env_str!("ENOMOTO_MIP_SYM_DEBUG").is_some() {
        for (k, g) in sym.generators.iter().enumerate() {
            // 巡回の長さの分布
            let mut seen = vec![false; g.len()];
            let mut lens: std::collections::BTreeMap<usize, usize> = std::collections::BTreeMap::new();
            for j in 0..g.len() {
                if seen[j] || g[j] == j {
                    continue;
                }
                let mut l = 0;
                let mut x = j;
                while !seen[x] {
                    seen[x] = true;
                    x = g[x];
                    l += 1;
                }
                *lens.entry(l).or_insert(0) += 1;
            }
            let moved: Vec<usize> = (0..g.len()).filter(|&j| g[j] != j).take(12).collect();
            eprintln!("SYM gen {k}: cycles {lens:?} first moved {moved:?} -> {:?}", moved.iter().map(|&j| g[j]).collect::<Vec<_>>());
        }
    }
    if verbose {
        let moved = sym.orbit.iter().filter(|&&o| o != usize::MAX).count();
        eprintln!("MIP: symmetry: {} generators, {} orbits on {moved} columns, {} lex-leader rows ({:.2}s, work {sym_work}, search {}, verify {}, {sym_diag})", sym.generators.len(), sym.num_orbits, pairs.len(), t0.elapsed().as_secs_f64(), symmetry::search_work() - sw0, symmetry::verify_work() - vw0);
    }
    if pairs.is_empty() || env_str!("ENOMOTO_MIP_SYM_DETECT_ONLY").is_some() {
        return prob;
    }
    let MipProblem { col_lo, col_up, cost, offset, sense_sign, is_int, mut rows, mut row_lo, mut row_up, conflict_edges, implied_bounds, pre, .. } = prob;
    for (i, k) in pairs {
        rows.push(vec![(i.min(k), if i < k { 1.0 } else { -1.0 }), (i.max(k), if i < k { -1.0 } else { 1.0 })]);
        row_lo.push(0.0);
        row_up.push(f64::INFINITY);
    }
    // プロービングの含意は行を足しても成り立つので引き継ぐ (以前は落としていた)
    let mut q = MipProblem::from_rows(col_lo, col_up, cost, offset, sense_sign, is_int, rows, row_lo, row_up);
    q.conflict_edges = conflict_edges;
    q.implied_bounds = implied_bounds;
    // 前処理の最後の構造 ([`MipProblem::pre`]) も引き継ぐ (行は後ろに足すだけで、元の行の番号は変わらない。変数上下限は列だけで書かれる)
    q.pre = pre;
    q
}

/// 診断用 (`ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED=ファイル`): 前処理後の問題 (最小化形) を固定形式でない MPS に書き出す。列は `C<番号>`、
/// 行は `R<番号>`。目的の定数項 `offset` は目的の行の右辺 (` RHS OBJ -offset`、[`MipProblem::write_mps`] と同じ書き方) に書く
/// (以前は書かず、LP の値を元の問題と比べられなかった。analysis/lpstrong_20261218)。
pub(crate) fn dump_mps(p: &MipProblem, f: &str) {
    use std::fmt::Write as _;
    let mut s = String::new();
    let _ = writeln!(s, "NAME presolved\nROWS\n N OBJ");
    for i in 0..p.m {
        let t = if p.row_lo[i] == p.row_up[i] { "E" } else if p.row_up[i].is_finite() { "L" } else { "G" };
        let _ = writeln!(s, " {t} R{i}");
    }
    let _ = writeln!(s, "COLUMNS");
    let mut in_int = false;
    for j in 0..p.n {
        if p.is_int[j] != in_int {
            let _ = writeln!(s, "    M{j} 'MARKER' {}", if p.is_int[j] { "'INTORG'" } else { "'INTEND'" });
            in_int = p.is_int[j];
        }
        if p.cost[j] != 0.0 {
            let _ = writeln!(s, "    C{j} OBJ {:e}", p.cost[j]);
        }
        for &(i, a) in &p.cols[j] {
            let _ = writeln!(s, "    C{j} R{i} {a:e}");
        }
        if p.cost[j] == 0.0 && p.cols[j].is_empty() {
            let _ = writeln!(s, "    C{j} OBJ 0");
        }
    }
    if in_int {
        let _ = writeln!(s, "    MEND 'MARKER' 'INTEND'");
    }
    let _ = writeln!(s, "RHS");
    if p.offset != 0.0 {
        let _ = writeln!(s, "    RHS OBJ {:.17e}", -p.offset);
    }
    for i in 0..p.m {
        let r = if p.row_up[i].is_finite() { p.row_up[i] } else { p.row_lo[i] };
        if r != 0.0 {
            let _ = writeln!(s, "    RHS R{i} {r:e}");
        }
    }
    let _ = writeln!(s, "RANGES");
    for i in 0..p.m {
        if p.row_lo[i] != p.row_up[i] && p.row_lo[i].is_finite() && p.row_up[i].is_finite() {
            let _ = writeln!(s, "    RNG R{i} {:e}", p.row_up[i] - p.row_lo[i]);
        }
    }
    let _ = writeln!(s, "BOUNDS");
    for j in 0..p.n {
        let (l, u) = (p.col_lo[j], p.col_up[j]);
        if l == u {
            let _ = writeln!(s, " FX BND C{j} {l:e}");
            continue;
        }
        if l == f64::NEG_INFINITY {
            let _ = writeln!(s, " MI BND C{j}");
        } else if l != 0.0 {
            let _ = writeln!(s, " LO BND C{j} {l:e}");
        }
        if u.is_finite() {
            let _ = writeln!(s, " UP BND C{j} {u:e}");
        } else if p.is_int[j] {
            let _ = writeln!(s, " PL BND C{j}");
        }
    }
    let _ = writeln!(s, "ENDATA");
    let _ = std::fs::write(f, s);
    eprintln!("MIP: presolved problem written to {f} (objective offset {:e})", p.offset);
}

thread_local! {
    /// この求解の前処理の期限 ([`presolve_stop`])。[`solve_problem_inner`] が前処理の間だけ置く
    static PRESOLVE_DEADLINE: std::cell::Cell<Option<std::time::Instant>> = const { std::cell::Cell::new(None) };
}

/// 前処理の重い手順 (クリーク行の拡張 ([`extend_clique_rows`])・プロービング) を打ち切るか: このスレッドの止めの合図
/// ([`crate::cancel::halted`]、木の探索の従のスレッド) が立った、またはこの求解の時間の上限 (前処理の始めから数える) を過ぎた。
/// 木のヒューリスティクス役の従が出したサブ MIP (`ENOMOTO_MIP_SUBMIP_HIGHS` の `p` で親と同じ前処理) のクリーク行の拡張が、
/// 主の止めの合図の後も 4.8 秒回り、主がその従を待つ間に時間の上限を 2.7 秒過ぎていた (neos-960392、analysis/bgw_overrun_20261031.md)。
/// `ENOMOTO_MIP_NO_PRESOLVE_STOP` で使わない (切り分け用)
/// 前処理の期限までの残りの秒 (期限がなければ `None`)
pub(super) fn presolve_secs_left() -> Option<f64> {
    PRESOLVE_DEADLINE.with(|d| d.get()).map(|d| d.saturating_duration_since(std::time::Instant::now()).as_secs_f64())
}

pub(crate) fn presolve_stop() -> bool {
    // 試作 `HYBRID` の `e`: 1 スレッドの副の流れの時分けの呼び口 ([`sideflow`])
    crate::cancel::poll_yield();
    (crate::cancel::halted() || crate::ticks::over() || PRESOLVE_DEADLINE.with(|d| d.get()).is_some_and(|d| std::time::Instant::now() >= d)) && env_str!("ENOMOTO_MIP_NO_PRESOLVE_STOP").is_none()
}

/// `ENOMOTO_MIP_DLSTRICT` の `s`: 止めの合図が来たか、前処理の期限を過ぎたか。[`presolve_stop`] と違い、手間の上限と時分けの呼び口は見ない
/// (期限の前の道筋を変えずに、重い段の途中で抜けるため)
fn presolve_late() -> bool {
    dlstrict('s') && (crate::cancel::halted() || presolve_deadline().is_some_and(|d| std::time::Instant::now() >= d))
}

/// `ENOMOTO_MIP_PRESOLVE_STOP_FINE` (analysis/objtarget_20261119/ の 10 節。**2026-11-20 に既定にした: `=0`・`off` で使わない (前の形)**): プロービングで止めの合図
/// ([`presolve_stop`]) を候補ごとに見て、`ENOMOTO_MIP_PREPAR` の窓 (rayon のスレッドで先の候補を試す) の中でも見る。
/// 前の形は 16 候補ごと、窓の中では見ない。rayon のスレッドは止めの合図・前処理の期限 (どちらもスレッドごと) を受け継がないので、
/// 窓 (最大 64 x 4 候補) を試し終えるまで止まらない。nw04 の再スタートの後の FJ_P3 の前処理で、FJ のスレッドが止めの合図の後
/// 4.6〜4.9 秒回っていた
pub(super) fn presolve_stop_fine() -> bool {
    env_def!("ENOMOTO_MIP_PRESOLVE_STOP_FINE", "1").is_some()
}

/// 前処理の止めの合図と期限を、別のスレッド (rayon の窓) に渡すための写し ([`presolve_stop_fine`] のときだけ)
#[derive(Clone)]
pub(super) struct PresolveStopCtx(Option<std::sync::Arc<std::sync::atomic::AtomicBool>>, Option<std::time::Instant>);
impl PresolveStopCtx {
    pub(super) fn capture() -> Option<Self> {
        presolve_stop_fine().then(|| PresolveStopCtx(crate::cancel::inherit().flag(), PRESOLVE_DEADLINE.with(|d| d.get())))
    }
    /// 写した合図・期限をこのスレッドに置いて `f` を実行する
    pub(super) fn run<R>(this: &Option<Self>, f: impl FnOnce() -> R) -> R {
        match this {
            Some(c) => crate::cancel::with_halt(c.0.clone(), || {
                let prev = PRESOLVE_DEADLINE.with(|d| d.replace(c.1));
                let r = f();
                PRESOLVE_DEADLINE.with(|d| d.set(prev));
                r
            }),
            None => f(),
        }
    }
}

/// `deadline` を過ぎたか ([`with_presolve_deadline`] と同じく `ENOMOTO_MIP_NO_FJ_P3_DEADLINE` なら常に偽)。
pub(super) fn past_presolve_deadline(deadline: Option<std::time::Instant>) -> bool {
    env_str!("ENOMOTO_MIP_NO_FJ_P3_DEADLINE").is_none() && deadline.is_some_and(|d| std::time::Instant::now() >= d)
}

/// このスレッドの前処理の期限 ([`presolve_stop`]) を `deadline` にして `f` を実行し、元に戻す。
/// [`solve_problem_inner`] を通らずに前処理 ([`presolve_mip`]) を回す別スレッド (FJ・Local-MIP のスレッドの [`fj_p3_problem`]) が、
/// 外側の求解の期限を過ぎたらプロービングなどを打ち切るのに使う。FJ のスレッドは `std::thread::spawn` で作るので期限が付いておらず、
/// 主が根の LP を時間の上限で打ち切って `join_fj_thread` で待つ間も FJ_P3 の前処理のプロービングを回し続け、
/// cryptanalysiskb128n5obj14・16 で時間の上限を 3〜22 秒過ぎていた (analysis/overrun_crypt_20261101.md)。
/// `ENOMOTO_MIP_NO_FJ_P3_DEADLINE` で期限を置かない (切り分け用、直す前と同じ)
pub(super) fn with_presolve_deadline<R>(deadline: Option<std::time::Instant>, f: impl FnOnce() -> R) -> R {
    if env_str!("ENOMOTO_MIP_NO_FJ_P3_DEADLINE").is_some() {
        return f();
    }
    struct Restore(Option<std::time::Instant>);
    impl Drop for Restore {
        fn drop(&mut self) {
            PRESOLVE_DEADLINE.with(|d| d.set(self.0));
        }
    }
    let _restore = Restore(PRESOLVE_DEADLINE.with(|d| d.replace(deadline)));
    f()
}

/// クリーク行の拡張 (既定で使う。`ENOMOTO_MIP_NO_CLIQUE_EXTEND` で使わない。HiGHS の前処理の probing の "lifted nonzeros" に当たる):
/// 0-1 列だけで「文字の和 <= 1」の形の片側の行 (集合詰め込み行、`1 - x` の文字を含む) について、行のすべての文字と衝突する
/// (衝突グラフ = 行から作る組 + プロービングの含意 [`MipProblem::conflict_edges`]) 文字を行に加える。加えた文字どうしも
/// 衝突するものだけ足すので、行は大きなクリークのままで整数解は変わらず、LP の緩和だけが締まる。
/// 等式の行 (文字の和 = 1) では、すべての文字と衝突する文字は偽に固定できる (`ENOMOTO_MIP_CLIQUE_EXTEND_FIX`)。
/// 1 行に加える文字は `ENOMOTO_T_MIP_CLIQUE_EXTEND_MAX` 個まで (既定 1000)。拡張でまったく同じになった行は 1 本にする。
/// 試作 `ENOMOTO_MIP_CLQEXT_KNAP` (WINWHY、既定では使わない。analysis/winwhy_20261111.md) を使うか。
fn clqext_knap_on() -> bool {
    env_str!("ENOMOTO_MIP_CLQEXT_KNAP").is_some()
}

/// [`clqext_knap_on`] の本体: 0-1 列だけの行 `sum a x <= b` (>= は向きを反転、等式は両向き) で、係数が ±1 だけではないものから、
/// どの 2 つも同時に真にできない文字の組 (クリーク) を取り出し、集合詰め込み行 `sum 文字 <= 1` として返す ((行, 右辺の上限) の組。
/// 負の文字 1 - x_j は係数 -1 と右辺の -1 で表す)。負の係数の列は 1 - x_j に置き換えて全部の重み w > 0・右辺 B にし、重みの大きい順に
/// 並べて、上から k 個のうち最後の 2 つの和が B を越える最大の k を取る (重みは大きい順なので、上から k 個のどの 2 つの和も B を越える)。
/// k >= `ENOMOTO_T_MIP_CLQEXT_KNAP_MIN` (既定 3) のときだけ足す。1 つで B を越える文字 (それだけで偽に固定できる) を含む行は飛ばす
/// (前処理が扱う)。neos-950242 ではクリーク行の拡張だけで根の LP が 1 -> 4 (= 最適値) になり、HiGHS に 3 倍勝つ。拡張は係数 ±1 の
/// 行にしか当たらないので、ナップサック行に隠れたクリークにも当たるように広げる。足した行は続く拡張でさらに広げ、含まれる行は消す
fn knapsack_clique_rows(rows: &[Vec<(usize, f64)>], row_lo: &[f64], row_up: &[f64], binary: &[bool], col_lo: &[f64], col_up: &[f64]) -> Vec<(Vec<(usize, f64)>, f64)> {
    let kmin = tunable!("ENOMOTO_T_MIP_CLQEXT_KNAP_MIN", 3usize, usize).max(2);
    let mut out = Vec::new();
    let mut seen: crate::fixhash::HashSet<Vec<u32>> = crate::fixhash::HashSet::default();
    for i in 0..rows.len() {
        let r = &rows[i];
        if r.len() < kmin || !r.iter().all(|&(j, _)| binary[j]) || r.iter().all(|&(_, a)| (a.abs() - 1.0).abs() <= 1e-12) {
            continue;
        }
        for sg in [1.0f64, -1.0] {
            let b = if sg > 0.0 { row_up[i] } else { -row_lo[i] } + crate::presolve::rowerr::logic(r);
            if !b.is_finite() {
                continue;
            }
            // 固定された列は右辺に移し、残りを文字と重みにする
            let mut bb = b;
            let mut lits: Vec<(f64, u32)> = Vec::new();
            for &(j, a) in r {
                let c = sg * a;
                if col_lo[j] == col_up[j] {
                    bb -= c * col_lo[j];
                } else if c > 1e-12 {
                    lits.push((c, 2 * j as u32));
                } else if c < -1e-12 {
                    // c x = c - c (1 - x): 文字 1 - x の重み -c、右辺に -c を足す
                    bb -= c;
                    lits.push((-c, 2 * j as u32 + 1));
                }
            }
            if lits.len() < kmin {
                continue;
            }
            let tol = 1e-9 * (1.0 + bb.abs());
            lits.sort_by(|x, y| y.0.partial_cmp(&x.0).unwrap_or(std::cmp::Ordering::Equal));
            if lits[0].0 > bb + tol || lits[0].0 + lits[1].0 <= bb + tol {
                continue;
            }
            let mut k = 2;
            while k < lits.len() && lits[k - 1].0 + lits[k].0 > bb + tol {
                k += 1;
            }
            if k < kmin {
                continue;
            }
            let mut key: Vec<u32> = lits[..k].iter().map(|&(_, l)| l).collect();
            key.sort_unstable();
            if !seen.insert(key.clone()) {
                continue;
            }
            let nneg = key.iter().filter(|&&l| l % 2 == 1).count() as f64;
            let row: Vec<(usize, f64)> = key.iter().map(|&l| ((l / 2) as usize, if l % 2 == 0 { 1.0 } else { -1.0 })).collect();
            out.push((row, 1.0 - nneg));
        }
    }
    out
}

/// 診断 `ENOMOTO_MIP_G5CLQ_RSS` (振る舞いは変えない。analysis/vsscip_slow_20261118/g5/README.md): クリーク行の拡張の各段の RSS を標準エラーへ
fn g5clq_rss(tag: &str) {
    if env_str!("ENOMOTO_MIP_G5CLQ_RSS").is_some() {
        let rss = std::fs::read_to_string("/proc/self/status").ok().and_then(|s| s.lines().find(|l| l.starts_with("VmRSS:")).and_then(|l| l.split_whitespace().nth(1)).and_then(|v| v.parse::<u64>().ok())).unwrap_or(0);
        eprintln!("G5CLQ_RSS {tag} {} MB", rss / 1024);
    }
}

/// 今の RSS (MB、/proc/self/status の VmRSS。読めなければ 0)
fn rss_mb() -> u64 {
    std::fs::read_to_string("/proc/self/status").ok().and_then(|s| s.lines().find(|l| l.starts_with("VmRSS:")).and_then(|l| l.split_whitespace().nth(1)).and_then(|v| v.parse::<u64>().ok())).unwrap_or(0) / 1024
}

/// 診断 `ENOMOTO_MIP_DEBUG_CLQEXTTAB` (analysis/cliquetable_20261220、求解は変えない): クリーク行の拡張 ([`extend_clique_rows`]) の
/// 衝突グラフを作った所で、グラフの辺の数・作る時間・RSS の増え、行の形で持った行 (`ENOMOTO_MIP_CLQEXT_ROWS`)、含意の組の数、
/// 行の片側ごとのクリーク表の大きさと 1 行の上限に当たる行 ([`clique::CliqueGraph::table_census`])、双子の文字 ([`clique::CliqueGraph::twin_census`]) を
/// `CLQEXTTAB {json}` の 1 行で出す
fn clqexttab_report(prob: &MipProblem, binary: &[bool], g: &clique::CliqueGraph, build_s: f64, rss0: u64) {
    let rss1 = rss_mb();
    let t0 = std::time::Instant::now();
    let census = clique::CliqueGraph::table_census(&prob.rows, &prob.row_lo, &prob.row_up, binary, &prob.col_lo, &prob.col_up);
    let twins = g.twin_census();
    eprintln!(
        "CLQEXTTAB {{\"m\":{},\"n\":{},\"nnz\":{},\"n_bin\":{},\"edges\":{},\"impl_pairs\":{},\"crows\":{},\"crows_lits\":{},\"build_s\":{build_s:.3},\"rss0_mb\":{rss0},\"rss1_mb\":{rss1},{census},{twins},\"census_s\":{:.3}}}",
        prob.rows.len(),
        prob.n,
        prob.rows.iter().map(|r| r.len()).sum::<usize>(),
        binary.iter().filter(|&&b| b).count(),
        g.num_edges(),
        prob.conflict_edges.len(),
        g.num_long_rows(),
        g.long_rows_lits(),
        t0.elapsed().as_secs_f64()
    );
}

/// `ENOMOTO_MIP_ROWCLEAN` (2026-11-28 に既定化、`=0`・`off` で切る。analysis/presize240_20261127 の 7・8 節) を使うか
pub(crate) fn rowclean_on() -> bool {
    env_def!("ENOMOTO_MIP_ROWCLEAN", "1").is_some()
}

/// 列の境界だけで満たされる行を捨てる判定の許容 `t` (右辺・活動量に比例) を、解の受け取りの幅 `1e-6 + 4 ε mag` (`mag` は |右辺| と項の大きさの和) で
/// 頭打ちにする。比例だけだと、右辺 2.3e11 の行は 57 足りなくても「満たされる」として捨てられ、その行を破る点が最適になった (fuzz_smallcoef 種 9340343 の
/// 0.3.9。先端では解の確かめ `ENOMOTO_T_MIP_FEASABS` が退けていた)。右辺が 1e3 より小さい行では変わらない。`ENOMOTO_T_MIP_ROWDROP_ABS=0` で前の形
/// 量が 1e15 級の行では丸めの幅も 1 を越えるので、厳密な整数の行 ([`problem::exact_int_row`]) は 1 の単位で見る (解の受け取り・伝播と同じ判定)
pub(crate) fn rowdrop_tol(p: &MipProblem, i: usize, t: f64, mag: f64) -> f64 {
    if tunable!("ENOMOTO_T_MIP_ROWDROP_ABS", 1usize, usize) == 0 {
        return t;
    }
    let t = t.min(1e-6 + 4.0 * f64::EPSILON * mag);
    if t > 0.5 && p.exact_int_row(i) { 0.5 } else { t }
}

/// 試作 `ENOMOTO_MIP_ROWCLEAN`: 前処理の後の最後のプロービング・列挙の固定 (ここでは前処理をかけ直さない) で、列の境界だけで
/// 両辺が満たされるようになった行 (全部の列が固定された行を含む) を落とす。ex9 は最後のプロービングが 1250 列を固定し、
/// 自由な列 196 本に対して 13727 行が根の LP に残っていた (HiGHS・SCIP は前処理で空)。行の活動の最小が下限以上、最大が上限以下
/// (許容 1e-9 (1 + |端|)、[`rowdrop_tol`] で頭打ち) の行だけを落とすので、どの点の実行可能性も変わらず、後処理は要らない (列の境界はそのまま)。
/// 全部の列が固定されて破れている行は残す (実行不能の判定は LP に任せる)。落とした行の数が 0 なら問題をそのまま返す
fn drop_redundant_rows(prob: MipProblem, verbose: bool) -> MipProblem {
    let t0 = std::time::Instant::now();
    let tol = |i: usize, b: f64, mag: f64| rowdrop_tol(&prob, i, 1e-9 * (1.0 + b.abs()), b.abs() + mag);
    let keep: Vec<bool> = (0..prob.m)
        .map(|i| {
            let (mut lo, mut up, mut mlo, mut mup) = (0.0f64, 0.0f64, 0.0f64, 0.0f64);
            for &(j, a) in &prob.rows[i] {
                let (l, u) = (prob.col_lo[j], prob.col_up[j]);
                let (x, y) = if a > 0.0 { (a * l, a * u) } else { (a * u, a * l) };
                lo += if x.is_nan() { f64::NEG_INFINITY } else { x };
                up += if y.is_nan() { f64::INFINITY } else { y };
                mlo += x.abs();
                mup += y.abs();
            }
            let ok_lo = prob.row_lo[i] == f64::NEG_INFINITY || (lo.is_finite() && lo >= prob.row_lo[i] - tol(i, prob.row_lo[i], mlo));
            let ok_up = prob.row_up[i] == f64::INFINITY || (up.is_finite() && up <= prob.row_up[i] + tol(i, prob.row_up[i], mup));
            !(ok_lo && ok_up)
        })
        .collect();
    let dropped = keep.iter().filter(|&&k| !k).count();
    if verbose {
        eprintln!("MIP: ROWCLEAN: dropped {dropped} of {} rows implied by the column bounds ({:.3}s)", prob.m, t0.elapsed().as_secs_f64());
    }
    if dropped == 0 {
        return prob;
    }
    keep_rows(prob, &keep)
}

/// 印のある行だけを残した問題 (列・含意はそのまま)
pub(crate) fn keep_rows(prob: MipProblem, keep: &[bool]) -> MipProblem {
    let MipProblem { col_lo, col_up, cost, offset, sense_sign, is_int, rows, row_lo, row_up, conflict_edges, implied_bounds, .. } = prob;
    let mut it = keep.iter();
    let rows: Vec<_> = rows.into_inner().into_iter().filter(|_| *it.next().unwrap()).collect();
    let mut it = keep.iter();
    let row_lo: Vec<_> = row_lo.into_iter().filter(|_| *it.next().unwrap()).collect();
    let mut it = keep.iter();
    let row_up: Vec<_> = row_up.into_iter().filter(|_| *it.next().unwrap()).collect();
    let mut q = MipProblem::from_rows(col_lo, col_up, cost, offset, sense_sign, is_int, rows, row_lo, row_up);
    q.conflict_edges = conflict_edges;
    q.implied_bounds = implied_bounds;
    q
}

/// `ENOMOTO_MIP_CLQEXT_CAP` (既定で使う、`0`・`off` で使わない。analysis/rootlp_iter_20261211 の 8 節): クリーク行の拡張 ([`extend_clique_rows`]) で
/// 足す文字 (非零) の数の全体に、拡張の前のモデルの非零の数までの上限を置く。HiGHS のクリークの統合 (`HighsCliqueTable::runCliqueMerging`) の
/// `maxNewEntries = numEntries + numModelNonzeros` (足す項目はモデルの非零の数まで) と同じ考えで、新しい閾値は作らない。
/// ns1760995 では上限がなく、非零 160 万の問題に 5487 万を足して (55 秒) 根の LP が 600 秒で終わらなかった。
///
/// 上限は正味の増え (2026-12-12、利用者の判断・HEAD5 の依頼、analysis/worse_slow_20261212 の 4 節): 足した文字の数から、支配されて消える
/// クリーク行の非零を引いた数で比べる (HiGHS の `numEntries` もクリークの包含で消したクリークの分だけ減る)。拡張を 1 行ずつ進め、
/// 行の拡張の後の集合 S が既にある行に含まれれば S の行は拡張せずに消し、S に含まれる既にある行は消して (拡張していれば元の形に戻して
/// 足した分を返す) 正味に数える。PRBSIMPLE=fcn の後の ns1760995 は 58 万行を拡張して 57 万行が支配で消え、根の LP が 57 万行 → 2.7 万行に
/// なる (総量の上限では 1.4 万行で止まり、根の LP が 600 秒で終わらなかった)。消える行の組は最後の支配の判定と同じ。
/// `=total` で前の形 (総量で比べる)
fn clqext_cap_on() -> bool {
    env_def!("ENOMOTO_MIP_CLQEXT_CAP", "1").is_some()
}

/// `ENOMOTO_MIP_CLQEXT_ROWS` (**2026-12-20 に利用者の判断で既定化**、`=0`・`off` で前の形。analysis/lpstrong_20261218 の 8〜10 節): クリーク行の拡張 ([`extend_clique_rows`]) の衝突グラフで、
/// 1 行から作る辺の上限 (`clique::MAX_ROW_EDGES`) にかかる行のうち行全体が clique の行を、辺にせず行の形で持ち、
/// 候補の集めと隣接の判定に入れる (HiGHS のクリーク表は行の clique を clique のまま持つ)。既定では上限を越えた分の辺が落ち、
/// nursesched-sprint02 (336 列の集合分割の行、5.6 万組) では拡張が極大にならず、根の LP が HiGHS の前処理の後の LP より低かった
/// 既定化の根拠 (README §9・§10): 240 問 × 種 1・600 秒で 1T は解けた数 104 → 104・秒の比 1.002、4T は 120 → 123・0.974、誤答・crash 0。
/// nursesched の 4 問 (sprint02・medium04・sprint-hidden09・sprint-late03) が 1T で解けるようになる。eil33-2 の遅れは根のカットの
/// 選び方の比べ (CUTSEL_PROBE) の揺れ (密な表のカット 1 本の当たり外れ) によるもので、拡張の仕組みによるものではない
fn clqext_rows_on() -> bool {
    env_def!("ENOMOTO_MIP_CLQEXT_ROWS", "1").is_some()
}

/// `ENOMOTO_MIP_CLQEXT_COVERED` (既定 `1`、`0`・`off` で前の形。analysis/clqcover_20261224、HEAD5 の依頼): 片側のクリーク行の元の文字が、既にある
/// (拡張した後の) クリーク行に全部含まれるなら、その行は冗長なので、拡張せずに消す。上限 ([`clqext_cap_on`]) に着いた後の行も、拡張はしないが
/// 含まれるなら消す。既定の判定は拡張した後の文字の集合で見るので、別の文字を足して残る行や、上限の後の行は消えない。
/// 1 = 使う、`n` = 数えるだけ (道筋は変えない。含まれる行の数と、その行の拡張にかかった秒を出す)
fn clqext_covered() -> Option<bool> {
    env_def!("ENOMOTO_MIP_CLQEXT_COVERED", "1").map(|v| v != "n")
}

/// `ENOMOTO_MIP_CLQEXT_ORDER` (既定は `r`、`0` で切、analysis/orderkind_20261228): 値 `l` は、クリーク行の拡張 ([`extend_clique_rows`]) が足す文字の上限
/// ([`clqext_cap_on`]) に着いたら、始めの状態に戻し、元の行の長い順 (同点は番号の順) でやり直す。番号の順では、どの行を拡張するかが入力の並びで
/// 決まり、nursesched の 5 問は並べ替えると拡張の後の LP が弱くなっていた。上限に着かない問題の道筋は変わらない。
/// 値 `r` は、`ENOMOTO_MIP_REORDER` が入力を並べ直した求解 ([`Reordered`]) の中だけ `l` と同じに働く (元の並びのまま解く問題の道筋は変わらない)
fn clqext_long_on() -> bool {
    let v = env_str!("ENOMOTO_MIP_CLQEXT_ORDER").unwrap_or("r");
    v == "l" || v == "r" && REORDERED.with(|c| c.get())
}

thread_local! {
    /// いまの求解が [`reorder_rcm`] の並べ直した問題を解いているか ([`Reordered`] が立てて戻す)
    static REORDERED: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// [`REORDERED`] を立て、落ちるときに前の値へ戻す。入れ子の求解 (成分ごとの求解など) は外側の値を引き継ぐ
struct Reordered(bool);
impl Reordered {
    fn enter(on: bool) -> Self {
        Reordered(REORDERED.with(|c| c.replace(c.get() || on)))
    }
}
impl Drop for Reordered {
    fn drop(&mut self) {
        REORDERED.with(|c| c.set(self.0));
    }
}

fn extend_clique_rows(mut prob: MipProblem, verbose: bool) -> MipProblem {
    let _pt = pretime::guard("clqext");
    g5clq_rss("start");
    let t0 = std::time::Instant::now();
    let n = prob.n;
    let binary: Vec<bool> = (0..n).map(|j| prob.is_int[j] && prob.col_lo[j] == 0.0 && prob.col_up[j] == 1.0).collect();
    // 時間の上限・止めの合図 ([`presolve_stop`]) で衝突グラフを作り切れなければ拡張しない
    let ext_rows_on = clqext_rows_on();
    // 診断 `ENOMOTO_MIP_DEBUG_CLQEXTTAB` ([`clqexttab_report`]): 衝突グラフを作る時間と RSS の増え
    let tab_diag = env_str!("ENOMOTO_MIP_DEBUG_CLQEXTTAB").is_some();
    let tab_t0 = std::time::Instant::now();
    let tab_rss0 = if tab_diag { rss_mb() } else { 0 };
    // 診断 `ENOMOTO_MIP_DIAG_CLQTAB_USE` の `a` ([`clique::clqtab_use`]): 付けなければ `ENOMOTO_MIP_CLQTAB` と同じ
    let Some(g) = clique::CliqueGraph::build_with_stop_rows_tab(n, &prob.rows, &prob.row_lo, &prob.row_up, &binary, &prob.col_lo, &prob.col_up, &prob.conflict_edges, &presolve_stop, ext_rows_on || clique::clqrow_on(), clique::clqtab_use('a')) else {
        if verbose {
            eprintln!("MIP: clique extension: stopped while building the conflict graph (time limit or stop signal, {:.2}s); not used", t0.elapsed().as_secs_f64());
        }
        return prob;
    };
    if tab_diag {
        clqexttab_report(&prob, &binary, &g, tab_t0.elapsed().as_secs_f64(), tab_rss0);
    }
    // `ENOMOTO_MIP_TICKFILL` の `p` (既定は切): 衝突グラフの組み立ての手間 (隣の表と長い行の文字の数) と問題の大きさ
    if crate::ticks::tickfill_pre() {
        crate::ticks::pre_add(crate::ticks::PX_CLQEXT_N, (g.adj_lits() + g.long_rows_lits() + prob.nnz + prob.m + prob.n) as u64);
    }
    cutmix::log_clique(&prob, &binary, g.num_edges());
    g5clq_rss("graph");
    // `ENOMOTO_MIP_CLIQUE_EXTEND_ROWS_FIRST` (試作、既定では使わない): まず行から作る衝突グラフ (プロービングの含意なし) だけで
    // 文字を足し、その後に含意を含むグラフで足せるだけ足す。含意の辺が多いと (mzzv42z は行から 205346 辺、含意から 1186997 本)、
    // 番号順の貪欲が LP に効かない文字を先に取り、行から作る辺だけの拡張 (HiGHS の前処理の clique merging に当たる) を塞ぐ。
    // mzzv42z の根の LP は既定 -21534、プロービングなし -21424 (HiGHS の前処理後の問題と同じ値)
    // 値 `fix0` は下の 0 に固定された列の扱いだけ使う (切り分け用)
    let rows_first = env_str!("ENOMOTO_MIP_CLIQUE_EXTEND_ROWS_FIRST");
    let skip_fixed0 = rows_first.is_some();
    let g_rows = (rows_first.is_some_and(|v| v != "fix0") && !prob.conflict_edges.is_empty())
        .then(|| clique::CliqueGraph::build_with(n, &prob.rows, &prob.row_lo, &prob.row_up, &binary, &prob.col_lo, &prob.col_up, &[]));
    let max_add = tunable!("ENOMOTO_T_MIP_CLIQUE_EXTEND_MAX", crate::noconst_pre::or(crate::noconst_pre::Np::ClqExt, usize::MAX, 1000usize), usize);
    // `ENOMOTO_MIP_CLQEXT_CAP` ([`clqext_cap_on`]): 足す文字の数の全体の上限 = 拡張の前のモデルの非零の数 (HiGHS の `maxNewEntries`)
    // 確かめ用 `ENOMOTO_T_MIP_CLQEXT_CAP_DIV` (既定 1 = 割らない): 上限をこの数で割り、小さな問題の fuzz でも上限に着くようにする
    // (`ENOMOTO_MIP_CLQEXT_ORDER` のやり直しを通すため。analysis/orderkind_20261228)
    let add_cap = if clqext_cap_on() { prob.rows.iter().map(|r| r.len()).sum::<usize>() / tunable!("ENOMOTO_T_MIP_CLQEXT_CAP_DIV", 1usize, usize).max(1) } else { usize::MAX };
    let mut capped = false;
    let want_fix = env_str!("ENOMOTO_MIP_CLIQUE_EXTEND_FIX").is_some();
    // 変える所だけ取り出す (期限で止めたら元に戻して `prob` をそのまま返すため。作り直さない)
    let mut col_lo = std::mem::take(&mut prob.col_lo);
    let mut col_up = std::mem::take(&mut prob.col_up);
    let mut rows = std::mem::take(&mut prob.rows);
    let mut row_lo = std::mem::take(&mut prob.row_lo);
    let mut row_up = std::mem::take(&mut prob.row_up);
    let m0 = rows.len();
    // 拡張した行の元の形 (止めたときに戻す)
    let mut undo: Vec<(usize, Vec<(usize, f64)>, f64, f64)> = Vec::new();
    // 試作 `ENOMOTO_MIP_CLQEXT_KNAP` (WINWHY、既定では使わない。analysis/winwhy_20261111.md): ナップサック行のクリークも行にして拡張する
    let knap_rows = if clqext_knap_on() { knapsack_clique_rows(&rows, &row_lo, &row_up, &binary, &col_lo, &col_up) } else { Vec::new() };
    let n_knap = knap_rows.len();
    for (r, up) in knap_rows {
        rows.push(r);
        row_lo.push(f64::NEG_INFINITY);
        row_up.push(up);
    }
    if verbose && clqext_knap_on() {
        eprintln!("MIP: clique extension: CLQEXT_KNAP added {n_knap} clique rows from knapsack rows");
    }
    let (mut ext_rows, mut added, mut fixed) = (0usize, 0usize, 0usize);
    let mut fix_lits: Vec<u32> = Vec::new();
    // 試作 `ENOMOTO_MIP_ORDINV` の `q`: 列の鍵 (行・列の並びに依らないハッシュ)
    let okeys: Option<Vec<u64>> = crate::presolve::ordkey::ordinv('q').then(|| {
        let rr: Vec<(Vec<(usize, f64)>, f64, f64)> = rows.iter().zip(row_lo.iter().zip(&row_up)).map(|(r, (&l, &u))| (r.clone(), l, u)).collect();
        crate::presolve::ordkey::column_keys(n, &rr, &prob.cost, &col_lo, &col_up, &prob.is_int)
    });
    // 片側の集合詰め込み行の文字の集合 (拡張の後)。ほかの片側の集合詰め込み行に含まれる行は冗長なので消す
    // (`ENOMOTO_MIP_CLIQUE_EXTEND_KEEP_DOMINATED` で消さない)。HiGHS のクリークの統合も含まれるクリークを消す
    let mut clique_rows: Vec<(usize, Vec<u32>)> = Vec::new();
    // `CLQEXT_CAP` の正味の数え (支配の判定を拡張と並べて進める。`ENOMOTO_MIP_CLIQUE_EXTEND_KEEP_DOMINATED` では行を消さないので総量)
    // `ENOMOTO_MIP_CLQEXT_CAP=total` で前の形 (足した文字の総量で比べる。比べの腕と戻す口)
    let inc_dom = clqext_cap_on() && env_def!("ENOMOTO_MIP_CLQEXT_CAP", "1") != Some("total") && env_str!("ENOMOTO_MIP_CLIQUE_EXTEND_KEEP_DOMINATED").is_none();
    // 文字 -> それを含むクリーク行 (clique_rows の添字)、最小の文字 -> その文字で始まるクリーク行、消えたクリーク行、拡張した行の undo の位置
    let mut inc_by_lit: crate::fixhash::HashMap<u32, Vec<usize>> = crate::fixhash::HashMap::default();
    let mut inc_first: crate::fixhash::HashMap<u32, Vec<usize>> = crate::fixhash::HashMap::default();
    let mut inc_gone: Vec<bool> = Vec::new();
    let mut undo_at: crate::fixhash::HashMap<usize, usize> = crate::fixhash::HashMap::default();
    let mut removed = 0usize;
    // 途中で止めたか ([`presolve_stop`])。そこまでに足した文字はどれも衝突グラフの辺によるので正しい。支配された行の除去はしない
    let mut stopped = false;
    let mut crow_mk = clique::CrowMark::default();
    let (strong, mut n_strong) = (clqunit('b'), 0usize);
    let covered_mode = if inc_dom { clqext_covered() } else { None };
    // `CLQEXT_COVERED` の数え: クリーク行、含まれる行 (上限の前)、そのうち既定でも拡張の後に消える行、上限の後のクリーク行、そのうち含まれる行、拡張の秒、含まれる行の拡張の秒
    let mut cov = (0usize, 0usize, 0usize, 0usize, 0usize, 0.0f64, 0.0f64);
    // `ENOMOTO_MIP_CLQEXT_ORDER` ([`clqext_long_on`]): 上限に着いたら始めの状態に戻し、元の行の長い順 (同点は番号の順) でやり直す
    let mut redo_long = clqext_long_on();
    let mut ext_order: Vec<usize> = (0..rows.len()).collect();
    let mut pos = 0usize;
    while pos < ext_order.len() {
        let i = ext_order[pos];
        pos += 1;
        // `ENOMOTO_MIP_TICKFILL` の `p` (既定は切): 前の行の拡張の手間を足す (止めの合図の前に。期限の判定が拡張の手間を見るように)
        crate::ticks::pre_add(crate::ticks::PX_CLQEXT, std::mem::take(&mut crow_mk.work));
        // 期限・止めの合図を行ごとに見る (前は 64 行ごと。1 行の候補探しが重い問題で期限を越えていた、analysis/hybrid_20261202 34 節)
        if presolve_stop() {
            // 上限に着いた後 (`CLQEXT_COVERED` の消しだけの所) なら、ここまでの拡張は使う
            stopped = !capped;
            break;
        }
        // 全体の上限に着いたら、残りの行は拡張しない (HiGHS も上限を越えたクリークの後で止める)。ここまでの拡張は使う
        // (`CLQEXT_COVERED` では、含まれる行を消すためだけに残りの行も見る)
        if redo_long && added.saturating_sub(removed) >= add_cap {
            redo_long = false;
            if verbose {
                eprintln!("MIP: clique extension: CLQEXT_ORDER l: the cap was reached after {ext_rows} rows in the row order; starting over from the longest rows ({:.2}s)", t0.elapsed().as_secs_f64());
            }
            for (k, r, l, u) in std::mem::take(&mut undo).into_iter().rev() {
                rows[k] = r;
                row_lo[k] = l;
                row_up[k] = u;
            }
            fix_lits.clear();
            clique_rows.clear();
            inc_by_lit.clear();
            inc_first.clear();
            inc_gone.clear();
            undo_at.clear();
            (ext_rows, added, removed, n_strong) = (0, 0, 0, 0);
            cov = (0, 0, 0, 0, 0, cov.5, cov.6);
            ext_order.sort_by_key(|&k| std::cmp::Reverse(rows[k].len()));
            pos = 0;
            continue;
        }
        if capped || added.saturating_sub(removed) >= add_cap {
            capped = true;
            if covered_mode.is_none() {
                break;
            }
        }
        let (l, u) = (row_lo[i], row_up[i]);
        let eq = l == u;
        // sg * row <= b の向き (等式は <= の向きで見る)
        let sg = if u.is_finite() && (eq || !l.is_finite()) {
            1.0
        } else if l.is_finite() && !u.is_finite() {
            -1.0
        } else {
            continue;
        };
        let b = if sg > 0.0 { u } else { -l };
        // `ENOMOTO_MIP_CLIQUE_EXTEND_ROWS_FIRST` では 0 に固定された列 (プロービングの固定は前処理をかけ直すまで行に残る) を
        // 行にないものとして見る。既定では固定された列を含む行は集合詰め込み行と見ない
        let r: Vec<(usize, f64)> = if skip_fixed0 { rows[i].iter().copied().filter(|&(j, _)| !(col_lo[j] == 0.0 && col_up[j] == 0.0)).collect() } else { rows[i].clone() };
        if r.len() < 2 || !r.iter().all(|&(j, a)| binary[j] && ((sg * a) - 1.0).abs() <= 1e-12 || binary[j] && ((sg * a) + 1.0).abs() <= 1e-12) {
            continue;
        }
        // 文字の和 <= b + (負の係数の数)
        let nneg = r.iter().filter(|&&(_, a)| sg * a < 0.0).count() as f64;
        if ((b + nneg) - 1.0).abs() > 1e-9 {
            continue;
        }
        let lits: Vec<u32> = r.iter().map(|&(j, a)| if sg * a > 0.0 { 2 * j as u32 } else { 2 * j as u32 + 1 }).collect();
        // `ENOMOTO_MIP_CLQEXT_COVERED` ([`clqext_covered`])
        let mut is_cov = false;
        if covered_mode.is_some() && !eq {
            is_cov = lits.iter().min_by_key(|x| inc_by_lit.get(x).map_or(0, |v| v.len())).and_then(|x0| inc_by_lit.get(x0)).is_some_and(|v| {
                v.iter().any(|&d| !inc_gone[d] && clique_rows[d].1.len() >= lits.len() && lits.iter().all(|x| clique_rows[d].1.binary_search(x).is_ok()))
            });
            if capped {
                cov.3 += 1;
                cov.4 += is_cov as usize;
            } else {
                cov.0 += 1;
                cov.1 += is_cov as usize;
            }
            if is_cov && covered_mode == Some(true) {
                clique_rows.push((i, Vec::new()));
                inc_gone.push(true);
                removed += rows[i].len();
                continue;
            }
        }
        if capped {
            continue;
        }
        let cov_t0 = covered_mode.is_some().then(std::time::Instant::now);
        let in_row: crate::fixhash::HashSet<usize> = r.iter().map(|&(j, _)| j).collect();
        let mut add: Vec<u32> = Vec::new();
        // 行から作るグラフだけで足す (`ENOMOTO_MIP_CLIQUE_EXTEND_ROWS_FIRST`)。足した文字は含意を含むグラフでも互いに隣接する
        if let Some(g0) = &g_rows {
            let &l0 = lits.iter().min_by_key(|&&x| g0.neighbors(x).len()).unwrap();
            for &c in g0.neighbors(l0) {
                if add.len() >= max_add {
                    break;
                }
                let jc = (c / 2) as usize;
                if in_row.contains(&jc) || col_lo[jc] == col_up[jc] {
                    continue;
                }
                if lits.iter().all(|&x| x == l0 || g0.adjacent(x, c)) && add.iter().all(|&y| (y / 2) as usize != jc && g0.adjacent(y, c)) {
                    add.push(c);
                }
            }
        }
        // 候補: 隣接の最も少ない文字の隣接から
        // 試作 `ENOMOTO_MIP_ORDINV` の `q` (crate::presolve::ordkey): 同点の文字と候補の順を列番号でなく列の鍵の順にする
        // (候補を番号順に貪欲に足すと、並べ替えで足す文字が変わる: roll3000・ns1116954・physiciansched6-2)
        // `ENOMOTO_MIP_CLQEXT_ROWS` (既定) ([`clqext_rows_on`]): 隣接に長い行 (行の形で持つ clique) を含める
        let deg = |x: u32| if ext_rows_on { g.degree_rows(x) } else { g.neighbors(x).len() };
        let adjf = |x: u32, y: u32| if ext_rows_on { g.adjacent_rows(x, y) } else { g.adjacent(x, y) };
        let l0 = match &okeys {
            Some(k) => *lits.iter().min_by_key(|&&x| (deg(x), k[(x / 2) as usize], x % 2, x)).unwrap(),
            None => *lits.iter().min_by_key(|&&x| deg(x)).unwrap(),
        };
        let nb_rows: Option<Vec<u32>> = ext_rows_on.then(|| g.neighbors_rows(l0));
        let nb0: &[u32] = nb_rows.as_deref().unwrap_or(g.neighbors(l0));
        // 候補 (行の全部の文字と隣接するもの) を、候補どうしの隣接の数の多い順 (同点は列の鍵) に並べる。番号の順の貪欲より
        // 大きなクリークを作りやすく、同じ鍵の列どうしの同点も減る。候補が多すぎるときは鍵の順だけ
        let cand_sorted: Option<Vec<u32>> = okeys.as_ref().map(|k| {
            let mut v: Vec<u32> = nb0
                .iter()
                .copied()
                .filter(|&c| {
                    let jc = (c / 2) as usize;
                    !in_row.contains(&jc) && col_lo[jc] != col_up[jc] && lits.iter().all(|&x| x == l0 || adjf(x, c))
                })
                .collect();
            if v.len() <= tunable!("ENOMOTO_T_MIP_ORDINV_CLQ_DEG_MAX", 2000usize, usize) {
                let deg: crate::fixhash::HashMap<u32, usize> = v.iter().map(|&c| (c, v.iter().filter(|&&d| d / 2 != c / 2 && adjf(c, d)).count())).collect();
                v.sort_by_key(|&x| (std::cmp::Reverse(deg[&x]), k[(x / 2) as usize], x % 2, x));
            } else {
                v.sort_by_key(|&x| (k[(x / 2) as usize], x % 2, x));
            }
            v
        });
        // 隣接に長い行を含める既定の形 (候補の並べ替えなし、先に足した文字なし) では、下の 1 つずつの貪欲 (候補ごとに行の文字と
        // 足した文字の全部と照らす) と同じ文字を同じ順で足す: 行の文字と隣接する候補を文字ごとに候補の並び全体で絞り
        // ([`clique::CliqueGraph::retain_adjacent_rows`])、足すたびに残りを絞る
        let use_pre = ext_rows_on && cand_sorted.is_none() && add.is_empty();
        let crow_mk = &mut crow_mk;
        // `ENOMOTO_MIP_TICKFILL` の `p` の数: 行の文字と候補の数
        crow_mk.work += (lits.len() + nb0.len()) as u64;
        let pre: Option<Vec<u32>> = use_pre.then(|| {
            let mut v: Vec<u32> = nb0
                .iter()
                .copied()
                .filter(|&c| {
                    let jc = (c / 2) as usize;
                    !in_row.contains(&jc) && col_lo[jc] != col_up[jc]
                })
                .collect();
            for &x in &lits {
                if v.is_empty() {
                    break;
                }
                if x != l0 {
                    g.retain_adjacent_rows(x, &mut v, crow_mk);
                }
            }
            // 足した文字と隣接し、足した文字と列の違う候補だけが残るように、足すたびに残りの候補を絞る
            // (候補ごとに足した文字の全部と照らすのと同じ。ns1760995 では照らしが 39 億回で、拡張の秒の大半だった)
            let mut k = 0;
            while k < v.len() && k < max_add {
                // 試作 `ENOMOTO_MIP_CLQUNIT` の `b` ([`strongest_lit`])。回して残りの候補の昇順を保つ
                if strong {
                    let t = strongest_lit(&g, &v, k, ext_rows_on, &mut crow_mk.work);
                    n_strong += usize::from(t != k);
                    v[k..=t].rotate_right(1);
                }
                let c = v[k];
                g.retain_adjacent_rows_from(c, &mut v, k + 1, |d| d / 2 != c / 2, crow_mk);
                k += 1;
            }
            v.truncate(k);
            v
        });
        if let Some(v) = pre {
            add.extend(v);
        }
        for &c in if use_pre { &[][..] } else { cand_sorted.as_deref().unwrap_or(nb0) } {
            if add.len() >= max_add {
                break;
            }
            let jc = (c / 2) as usize;
            if in_row.contains(&jc) || col_lo[jc] == col_up[jc] {
                continue;
            }
            if lits.iter().all(|&x| x == l0 || adjf(x, c)) && add.iter().all(|&y| (y / 2) as usize != jc && adjf(y, c)) {
                add.push(c);
            }
        }
        crate::mip::dyncount_pre::cap(crate::mip::dyncount_pre::K::CLIQUE_EXTEND_MAX, add.len() as f64, max_add as f64);
        if let Some(t) = cov_t0 {
            let d = t.elapsed().as_secs_f64();
            cov.5 += d;
            if is_cov {
                cov.6 += d;
            }
        }
        if !eq {
            let mut all: Vec<u32> = lits.iter().chain(&add).copied().collect();
            all.sort_unstable();
            if inc_dom {
                let c_new = clique_rows.len();
                // (イ) 既にある行 d (同じ大きさなら番号の小さい d) が S を含むなら、S の行は消える: 拡張しない
                let dominated_now = all.iter().min_by_key(|x| inc_by_lit.get(x).map_or(0, |v| v.len())).is_some_and(|x0| {
                    inc_by_lit.get(x0).is_some_and(|v| v.iter().any(|&d| !inc_gone[d] && clique_rows[d].1.len() >= all.len() && all.iter().all(|x| clique_rows[d].1.binary_search(x).is_ok())))
                });
                if dominated_now {
                    clique_rows.push((i, Vec::new()));
                    inc_gone.push(true);
                    removed += rows[i].len();
                    cov.2 += is_cov as usize;
                    continue;
                }
                // (ロ) S に真に含まれる既にある行は消える (最小の文字が S にある行だけが候補)。拡張していれば元の形に戻して足した分を返す
                let mut gone_now: Vec<usize> = Vec::new();
                for x in &all {
                    if let Some(v) = inc_first.get(x) {
                        for &c in v {
                            if !inc_gone[c] && clique_rows[c].1.len() < all.len() && clique_rows[c].1.iter().all(|y| all.binary_search(y).is_ok()) {
                                gone_now.push(c);
                            }
                        }
                    }
                }
                for c in gone_now {
                    inc_gone[c] = true;
                    let ic = clique_rows[c].0;
                    removed += rows[ic].len();
                    if let Some(&k) = undo_at.get(&ic) {
                        rows[ic] = undo[k].1.clone();
                        row_lo[ic] = undo[k].2;
                        row_up[ic] = undo[k].3;
                    }
                    clique_rows[c].1 = Vec::new();
                }
                for &x in &all {
                    inc_by_lit.entry(x).or_default().push(c_new);
                }
                inc_first.entry(all[0]).or_default().push(c_new);
                inc_gone.push(false);
            }
            clique_rows.push((i, all));
        }
        if add.is_empty() {
            continue;
        }
        if eq {
            // 等式: 行のどれかが真なので、全員と衝突する文字は偽
            if want_fix {
                fix_lits.extend(add.iter().copied());
            }
            continue;
        }
        if inc_dom {
            undo_at.insert(i, undo.len());
        }
        undo.push((i, rows[i].clone(), row_lo[i], row_up[i]));
        let mut b2 = b;
        for &c in &add {
            let jc = (c / 2) as usize;
            if c % 2 == 0 {
                rows[i].push((jc, sg));
            } else {
                rows[i].push((jc, -sg));
                b2 -= 1.0;
            }
        }
        rows[i].sort_unstable_by_key(|e| e.0);
        if sg > 0.0 {
            row_up[i] = b2;
        } else {
            row_lo[i] = -b2;
        }
        ext_rows += 1;
        added += add.len();
    }
    crate::ticks::pre_add(crate::ticks::PX_CLQEXT, std::mem::take(&mut crow_mk.work));
    g5clq_rss("loop");
    // 期限・止めの合図で止めたら「変化なし」: 拡張した行を戻し、足した行 (CLQEXT_KNAP) を外して、元の問題をそのまま返す (作り直さない。
    // 変化 0 でも `from_rows` で作り直すと、square47 の前処理の後の問題 (非零 847 万) で期限の後 0.2〜0.4 秒かかっていた)
    if stopped {
        for (i, r, l, u) in undo.into_iter().rev() {
            rows[i] = r;
            row_lo[i] = l;
            row_up[i] = u;
        }
        rows.truncate(m0);
        row_lo.truncate(m0);
        row_up.truncate(m0);
        if verbose {
            eprintln!("MIP: clique extension: stopped by the time limit or the stop signal after {ext_rows} rows ({:.2}s); not used", t0.elapsed().as_secs_f64());
        }
        prob.col_lo = col_lo;
        prob.col_up = col_up;
        prob.rows = rows;
        prob.row_lo = row_lo;
        prob.row_up = row_up;
        return prob;
    }
    for c in fix_lits {
        let j = (c / 2) as usize;
        if col_lo[j] < col_up[j] {
            // 文字 x_j (c 偶数) が偽なら x_j = 0、文字 1 - x_j が偽なら x_j = 1
            if c % 2 == 0 {
                col_up[j] = 0.0;
            } else {
                col_lo[j] = 1.0;
            }
            fixed += 1;
        }
    }
    // 拡張でまったく同じになった行を 1 本にする
    let mut seen: crate::fixhash::HashMap<(Vec<(usize, u64)>, u64, u64), ()> = crate::fixhash::HashMap::default();
    let mut keep = vec![true; rows.len()];
    let mut dup = 0usize;
    let mut dominated = 0usize;
    if !stopped && env_str!("ENOMOTO_MIP_CLIQUE_EXTEND_KEEP_DOMINATED").is_none() {
        // 文字 -> それを含むクリーク行 (clique_rows の添字)
        let mut by_lit: crate::fixhash::HashMap<u32, Vec<usize>> = crate::fixhash::HashMap::default();
        for (c, (_, ls)) in clique_rows.iter().enumerate() {
            for &l in ls {
                by_lit.entry(l).or_default().push(c);
            }
        }
        let mut order: Vec<usize> = (0..clique_rows.len()).collect();
        order.sort_by_key(|&c| clique_rows[c].1.len());
        let mut gone = vec![false; clique_rows.len()];
        // `CLQEXT_CAP` の正味の数えで消えた行は消えたまま (その集合は空にしてある)
        if inc_dom {
            for (c, &g) in inc_gone.iter().enumerate() {
                if g {
                    gone[c] = true;
                    keep[clique_rows[c].0] = false;
                    dominated += 1;
                }
            }
        }
        for &c in &order {
            let (i, ls) = &clique_rows[c];
            // 含む行の候補: 文字のうち含む行の最も少ないものから
            let Some(l0) = ls.iter().min_by_key(|l| by_lit.get(l).map_or(0, |v| v.len())) else { continue };
            let found = by_lit[l0].iter().any(|&d| {
                d != c && !gone[d] && {
                    let ld = &clique_rows[d].1;
                    (ld.len() > ls.len() || (ld.len() == ls.len() && d < c)) && ls.iter().all(|x| ld.binary_search(x).is_ok())
                }
            });
            if found {
                gone[c] = true;
                keep[*i] = false;
                dominated += 1;
            }
        }
    }
    for i in 0..rows.len() {
        if !keep[i] {
            continue;
        }
        let key = (rows[i].iter().map(|&(j, a)| (j, a.to_bits())).collect::<Vec<_>>(), row_lo[i].to_bits(), row_up[i].to_bits());
        if seen.insert(key, ()).is_some() {
            keep[i] = false;
            dup += 1;
        }
    }
    g5clq_rss("dominated");
    if dup + dominated > 0 {
        let mut k = 0;
        rows.retain(|_| {
            k += 1;
            keep[k - 1]
        });
        let mut k = 0;
        row_lo.retain(|_| {
            k += 1;
            keep[k - 1]
        });
        let mut k = 0;
        row_up.retain(|_| {
            k += 1;
            keep[k - 1]
        });
    }
    if covered_mode.is_some() && verbose && crate::diag_on() {
        eprintln!(
            "MIP: CLQEXT_COVERED: clique rows {} covered {} (removed after the extension anyway {}); after the cap {} covered {}; extension {:.3}s, of covered rows {:.3}s; total {:.3}s, capped {}",
            cov.0, cov.1, cov.2, cov.3, cov.4, cov.5, cov.6, t0.elapsed().as_secs_f64(), capped
        );
    }
    if verbose {
        if strong {
            eprintln!("MIP: clique extension: CLQUNIT b: took a stronger literal {n_strong} times");
        }
        eprintln!("MIP: clique extension: {ext_rows} rows extended, {added} nonzeros added, {fixed} columns fixed, {dup} duplicate and {dominated} dominated rows removed ({} edges, {:.2}s){}{}", g.num_edges(), t0.elapsed().as_secs_f64(), if inc_dom { format!(" (net {} nonzeros against the cap {add_cap})", added as i64 - removed as i64) } else { String::new() }, if stopped { " (stopped by the time limit or the stop signal)" } else if capped { " (stopped at the cap on added nonzeros, CLQEXT_CAP)" } else { "" });
    }
    let mut q = MipProblem::from_rows(col_lo, col_up, std::mem::take(&mut prob.cost), prob.offset, prob.sense_sign, std::mem::take(&mut prob.is_int), rows, row_lo, row_up);
    q.conflict_edges = std::mem::take(&mut prob.conflict_edges);
    q.implied_bounds = std::mem::take(&mut prob.implied_bounds);
    q
}

/// 試作 `ENOMOTO_MIP_DUALEQ` (既定では使わない、analysis/presolve2_20261111.md): 双対の議論による行の等式化。列 `j` を目的の
/// 悪くならない向き (費用 `c_j <= 0` なら増やす、`c_j >= 0` なら減らす) に動かしたとき破れうる行 (錠) がちょうど 1 本 `r` なら、
/// どの最適解からも `x_j` をその向きに `r` が等号になるまで動かせば、目的は悪くならず、ほかの行は緩む向きにしか動かない。
/// ただし (1) `r` が等号になる前に `x_j` の境界に当たらない (`r` から導かれる `x_j` の境界が `x_j` の境界より内側)、
/// (2) `x_j` が整数列なら、`r` のほかの列がすべて整数列で、係数と右辺が `a_rj` の整数倍 (動かす幅が整数になる) のときだけ。
/// このとき `r` を等式にしても最適解が 1 つは残る。1 回の呼び出しで複数の組 (j, r) を選ぶときは、選んだ列はほかの選んだ行に
/// 現れないようにする (動かす順によらず等号が保たれる)。HiGHS はこの形で neos859080 の `y_a + y_b <= 1` (y_b は費用 0 で、
/// ほかには `x_k <= 10 y_b` にしか出ない) を等式にして `y_b = 1 - y_a` と代入し、0-1 列 40 本を消す (等式は既定の 2 項等式の
/// 消去が代入する)。最適解の集合を狭めるだけ (実行可能な点は変えない) なので後処理は要らない。
///
/// `ENOMOTO_MIP_DUALEQ_CS` (2026-12-20 に既定にした (利用者の承認)、analysis/slow_coll_20261219/nsrand-ipx.md 6 節。`=0`・`off` で前の形): 上の (4) の例外として、費用のある連続の
/// 列シングルトン `j` も使う。`r` のほかの列はすべて整数列 (か整数値に固定) に限る。`r` を等式にすると、かけ直しの列シングルトンの
/// 代入が `j` を消し、目的に刻みが出る (nsrand-ipx: `z - Σ a_k x_k ≥ 0`、`a_k` は 160 の倍数で刻み 160)。刻みが出るのは、
/// 費用のある連続列がすべてこうして消え、代入した後の目的 (`c_k - Σ c_j b_k / a_rj`) の係数に共通の刻みがある
/// ([`MipProblem::step_of`]) ときだけなので、そうでなければ列シングルトンによる行はすべて戻す (neos-1367061 は費用のある連続列が
/// 35000 本あり、294 行を等式にしても刻みは出ず、49 秒で解けていたのが 600 秒で解けなくなった)。既定 `1` で使い、`=n` は数えるだけ
/// (行は変えない。ふるい用)。
///
/// 返すのは (等式にした行の数、そのうち列シングルトンによる行の数 (`=n` では数えただけの行の数で、前の数には入れない))
#[allow(clippy::too_many_arguments)]
fn dual_row_equalities(rows: &[Vec<(usize, f64)>], row_lo: &mut [f64], row_up: &mut [f64], cols: &[Vec<(usize, f64)>], cost: &[f64], is_int: &[bool], col_lo: &[f64], col_up: &[f64]) -> (usize, usize) {
    let m = rows.len();
    let n = cols.len().min(cost.len());
    let integral = |v: f64| (v - v.round()).abs() <= (1e-9 * v.abs().max(1.0)).min(1e-6);
    let introw = tunable!("ENOMOTO_T_DUALEQ_INTROW", 1usize, usize) != 0;
    // 等式にした行と、選んだ列が現れる行 (後で選ぶ行はこれらを含まない)
    let mut used_row = vec![false; m];
    let mut blocked_row = vec![false; m];
    let mut count = 0usize;
    let mut count_cs = 0usize;
    // 列シングルトンによる行 (行、元の両辺、列、係数) と、費用のある連続列 (固定でない) の数
    let mut cs_rows: Vec<(usize, f64, f64, usize, f64)> = Vec::new();
    let costed_cont = (0..n).filter(|&j| cost[j] != 0.0 && !is_int[j] && col_lo[j] < col_up[j]).count();
    // 費用のある連続列がすべて列シングルトンでなければ、どう選んでも刻みは出ないので使わない
    let cs = dualeq_cs().filter(|_| costed_cont > 0 && (0..n).all(|j| cost[j] == 0.0 || is_int[j] || col_lo[j] >= col_up[j] || cols[j].len() == 1));
    // 等式にした行の元の両辺 (前処理の期限・止めの合図で止めたら戻し、変化なしにする。analysis/hybrid_20261202 35 節)
    let mut undo: Vec<(usize, f64, f64)> = Vec::new();
    for j in 0..n {
        if presolve_stop() {
            for (r, l, u) in undo.into_iter().rev() {
                row_lo[r] = l;
                row_up[r] = u;
            }
            return (0, 0);
        }
        // 1 行にしか出ない列は列シングルトンの縮約 (不等式のまま扱う方が強い) に任せる。ただし `ENOMOTO_MIP_DUALEQ_CS` (既定) では
        // 費用のある連続の列シングルトンを使う (刻みの条件は行を決めた後で見る)
        let single = cols[j].len() == 1;
        if col_lo[j] >= col_up[j] || cols[j].is_empty() || (single && !(cs.is_some() && !is_int[j] && cost[j] != 0.0)) {
            continue;
        }
        for dir in [1.0f64, -1.0] {
            if dir * cost[j] > 0.0 {
                continue;
            }
            // 錠の行: x_j を dir の向きに動かすと破れうる側を持つ行
            let mut lock: Option<(usize, f64)> = None;
            let mut cnt = 0usize;
            for &(i, a) in &cols[j] {
                if i >= m || a == 0.0 {
                    continue;
                }
                let s = a * dir;
                if (s > 0.0 && row_up[i].is_finite()) || (s < 0.0 && row_lo[i].is_finite()) {
                    cnt += 1;
                    lock = Some((i, a));
                }
            }
            if cnt != 1 {
                continue;
            }
            let (r, a) = lock.unwrap();
            if row_lo[r] == row_up[r] || used_row[r] || blocked_row[r] || cols[j].iter().any(|&(i, _)| i < m && used_row[i]) {
                continue;
            }
            let upper = a * dir > 0.0;
            let rhs = if upper { row_up[r] } else { row_lo[r] };
            // 等式にすると r のほかの列 k に逆の向きの錠が 1 本増える。その向きに錠がなく目的も悪くならない列 (双対の固定で
            // 境界に固定できる列) があれば選ばない (gt2 では `Σ x <= 6` の費用 0 の列 8 本の固定を失っていた)
            let breaks_dualfix = rows[r].iter().any(|&(k, b)| {
                if k == j || k >= n || b == 0.0 {
                    return false;
                }
                let dk = if upper { -b.signum() } else { b.signum() };
                dk * cost[k] <= 0.0
                    && !cols[k].iter().any(|&(i, c)| i < m && ((c * dk > 0.0 && row_up[i].is_finite()) || (c * dk < 0.0 && row_lo[i].is_finite())))
            });
            if breaks_dualfix {
                continue;
            }
            // r のほかの列の活動の範囲と、整数性の条件
            let (mut smin, mut smax) = (0.0f64, 0.0f64);
            let mut int_ok = true;
            for &(k, b) in &rows[r] {
                if k == j {
                    continue;
                }
                let (lo, up) = (col_lo[k], col_up[k]);
                if b > 0.0 {
                    smin += b * lo;
                    smax += b * up;
                } else {
                    smin += b * up;
                    smax += b * lo;
                }
                if is_int[j] && (!is_int[k] || !integral(b / a)) {
                    int_ok = false;
                }
                // 比の端数は行の単位で測る (`ENOMOTO_T_DUALEQ_INTROW`、2026-12-28 から既定、`=0` で前の動き): `1e9 x_j + x_k <= 1e11` の比 1e-9 を整数 0 と見ると、
                // 等式にした行が整数の x_k = 0 を強いて最適解を切る (analysis/kumeu_cut_20261228)
                if introw && is_int[j] && b != 0.0 {
                    let q = (b / a).round();
                    if q == 0.0 || q.mul_add(-a, b).abs() * lo.abs().max(up.abs()).max(1.0) > 1e-9 {
                        int_ok = false;
                    }
                }
            }
            if introw && is_int[j] && (rhs / a).round().mul_add(-a, rhs).abs() > 1e-9 {
                continue;
            }
            if is_int[j] && (!int_ok || !integral(rhs / a)) {
                continue;
            }
            // 列シングルトン: 代入で j を消した後の目的に r のほかの列が整数列 (か整数値に固定) としてだけ入るときだけ (刻みは最後に見る)
            if single && !rows[r].iter().all(|&(k, b)| k == j || b == 0.0 || (k < n && (is_int[k] || (col_lo[k] == col_up[k] && integral(col_lo[k]))))) {
                continue;
            }
            // 等号にしたときの x_j = (rhs - S) / a の、dir の向きの端が x_j の境界を越えない
            let bound = if dir > 0.0 { col_up[j] } else { col_lo[j] };
            if bound.is_finite() {
                let (x1, x2) = ((rhs - smin) / a, (rhs - smax) / a);
                if !x1.is_finite() || !x2.is_finite() {
                    continue;
                }
                let far = if dir > 0.0 { x1.max(x2) } else { x1.min(x2) };
                // はみ出しの許容 (HIGHSFIX、analysis/highsfix_20261211): 絶対の 1e-9 と、x_j = (rhs - S) / a の計算の丸め誤差だけ。
                // 従来の `1e-9 * (1 + |bound|)` は境界が 1e9 の整数列で 1 単位のはみ出しを通し、行を等式にして最適解を切った
                // (x <= 1e9 と x + y <= 1e9 + 1 で y >= 1 を強いた)。`ENOMOTO_T_DUALEQ_ABS=0` で従来の判定
                // 丸め誤差の分も許すと、右辺 7e14・係数 7e5 の行で本物のはみ出し 7.3e-7 (行の単位で 0.5) を見逃し、等式にして最適解を切った
                // (fuzz_smallcoef の種 9310439)。`2` (既定) は、はみ出しを倍々精度で測り、丸め誤差の分は許さない (analysis/widecoef_20261224 の 68 節)
                let mode = tunable!("ENOMOTO_T_DUALEQ_ABS", 2usize, usize);
                let (over, lim) = match mode {
                    0 => (dir * (far - bound), 1e-9 * (1.0 + bound.abs())),
                    1 => (dir * (far - bound), 1e-9 + 4.0 * f64::EPSILON * (rhs.abs() + smin.abs().max(smax.abs())) / a.abs()),
                    _ => {
                        // はみ出し × |a|: 等式にした行で x_j が境界を越える向きの、ほかの列の活動の端から測る
                        let mut s = solver::Dd::default().add_prod(rhs, 1.0).add_prod(-a, bound);
                        for &(k, b) in &rows[r] {
                            if k != j {
                                s = s.add_prod(-b, if (b > 0.0) == upper { col_lo[k] } else { col_up[k] });
                            }
                        }
                        (if upper { s.0 } else { -s.0 } / a.abs(), tunable!("ENOMOTO_T_DUALEQ_LIM", 1e-9, f64))
                    }
                };
                if over > lim {
                    continue;
                }
            }
            if single {
                count_cs += 1;
                cs_rows.push((r, row_lo[r], row_up[r], j, a));
                // `=n` は数えるだけ (行は変えない)
                if cs == Some("n") {
                    break;
                }
            }
            undo.push((r, row_lo[r], row_up[r]));
            if upper {
                row_lo[r] = row_up[r];
            } else {
                row_up[r] = row_lo[r];
            }
            used_row[r] = true;
            for &(i, _) in &cols[j] {
                if i < m {
                    blocked_row[i] = true;
                }
            }
            count += 1;
            break;
        }
    }
    // 列シングルトンによる行: 費用のある連続列がすべて消え、代入した後の目的に刻みがあるときだけ残す。そうでなければ戻す
    // (戻した行を除いても、残りの等式化はそれぞれの列の議論のまま成り立つ)
    if !cs_rows.is_empty() {
        let mut c2: Vec<f64> = (0..n).map(|k| if col_lo[k] < col_up[k] && !(cs_rows.iter().any(|e| e.3 == k)) { cost[k] } else { 0.0 }).collect();
        for &(r, _, _, j, a) in &cs_rows {
            for &(k, b) in &rows[r] {
                if k != j && k < n && col_lo[k] < col_up[k] {
                    c2[k] -= cost[j] * b / a;
                }
            }
        }
        let all_int = (0..n).all(|k| c2[k] == 0.0 || is_int[k]);
        let coefs: Vec<(f64, f64)> = (0..n).filter(|&k| c2[k] != 0.0).map(|k| (c2[k].abs(), col_lo[k].abs().max(col_up[k].abs()))).collect();
        if cs_rows.len() < costed_cont || !all_int || MipProblem::step_of(&coefs).is_none() {
            if cs != Some("n") {
                for &(r, l, u, _, _) in &cs_rows {
                    row_lo[r] = l;
                    row_up[r] = u;
                }
                count -= cs_rows.len();
            }
            count_cs = 0;
        }
    }
    (count, count_cs)
}

/// [`tree2_forceq_rows`]・[`forceq_int_rows`] で、列 `j` (係数 `a`、境界 `[lo, up]`) の項の幅 `|a| (up - lo)` が一致の許容 `tol` 以下か
/// (HIGHSFIX、analysis/highsfix_20261211)。そうなら行はこの列の値を見分けられない (定義域の全体を動いても許容の内) ので、`y` との 2 項等式を
/// 作らない (元の行はそのまま残るので、作らないのは常に正しい)。fuzz_smallcoef 種 127: `-x1 - 2.4e-9 x3 - 4 x0 = b` (x3 の幅 1e-3) で、
/// x3 を x0 の値ごとに境界の片端に結び、x0 = 1 の最適解 (21.9) を切って 29.9 を返した。`ENOMOTO_T_FORCEQ_NEGLIGIBLE=0` で従来どおり結ぶ
fn forceq_negligible(a: f64, lo: f64, up: f64, tol: f64) -> bool {
    tunable!("ENOMOTO_T_FORCEQ_NEGLIGIBLE", 1usize, usize) != 0 && a.abs() * (up - lo) <= tol
}

/// [`tree2_forceq_rows`]・[`forceq_int_rows`] で、列の値が強制される値 (境界) からどれだけずれうるかを見る。行の活動と右辺の食い違い `gap` と、桁落ちした行の
/// 誤差 `err` は、係数 `a` の列では `(gap + err) / |a|` の値のずれになる。一致は行の単位の 1e-9 で見るので、係数が小さいと境界が値を決めない: 係数 4.3e-5 の
/// 連続列の下限 8.9999993 (行の誤差の分だけ緩めた境界で、行が決める値は 9) を強制された値として 2 項等式にし、最適解を切った (lp_fuzz_wide の
/// 種 9078172、analysis/widecoef_20261224 の 48 節)。連続列は伝播の許容 1e-9、整数列は整数の丸めの余裕 1e-6 を越えるなら結ばない
/// (元の行は残るので、作らないのは常に正しい)。`ENOMOTO_T_FORCEQ_SHIFT=0` で以前の動き (2026-12-27 から既定 1)
fn forceq_shifted(a: f64, int: bool, gap: f64, err: f64) -> bool {
    let e = gap + err;
    e > 0.0 && e > if int { 1e-6 } else { 1e-9 } * a.abs() && tunable!("ENOMOTO_T_FORCEQ_SHIFT", 1usize, usize) != 0
}

/// [`tree2_forceq_rows`]・[`forceq_int_rows`] で、行の活動の端と右辺の食い違い `gap` が計算の丸め (`mag` = 項と右辺の大きさの和) を越えるか。越えるなら
/// 2 項等式を作らない (元の行は残るので、作らないのは常に正しい)。境界の値で作った 2 項等式を元の行に代入すると、食い違いが `gap·y = gap` の形で残り、
/// 0-1 列 `y` が決まってしまう: `v = a w` の行と、余裕 1e-9 だけ広げた v の境界から `v = -1e-9 + (a + 1e-9) w` を足し、w = 1 に固定して最適解
/// -629.87 を切り -1.66 を返した (analysis/control30_20261228/fuzz_switch.py --wide の種 27022、analysis/widecoef_20261224 の 72 節)。
/// `ENOMOTO_T_FORCEQ_EXACT=0` で以前の動き
fn forceq_inexact(gap: f64, mag: f64) -> bool {
    gap > 8.0 * f64::EPSILON * mag && tunable!("ENOMOTO_T_FORCEQ_EXACT", 1usize, usize) != 0
}

/// 桁落ちした行の誤差 (表に入れなかった小さいものも)
fn forceq_row_err(r: &[(usize, f64)]) -> f64 {
    use crate::presolve::rowerr;
    rowerr::logic(r).max(if rowerr::small_any() { rowerr::small(r) } else { 0.0 })
}

/// 試作 `ENOMOTO_MIP_TREE2_FORCEQ` (既定では使わない、analysis/tree_close2_20261104.md): 等式行 `Σ_{k≠y} a_k x_k + a_y y = b` で、
/// `y` が 0-1 列 1 本、残りの列の活動の範囲 `[L, U]` について `y = 0` と `y = 1` の右辺 (`b` と `b - a_y`) が `L` と `U` の
/// 一方ずつに一致するもの (強制行が `y` の値ごとに決まる) から、残りの列ごとに `x_k = v0_k + (v1_k - v0_k) y` の 2 項等式を作る
/// (`v0_k`・`v1_k` は `y = 0`・`y = 1` で強制される境界)。整数解では元の行と同値で、LP の緩和だけが締まる。足した等式は
/// 既定の前処理 (2 項等式・Aggregator) が連続列の代入に使う。HiGHS は neos-1445765 でこの形の行 (`Σ x = K y`、x は [0,1] の
/// 連続列が K 本) から連続列 18467 本を消し、根の LP が -24699 -> -18811 になる。連続列だけを対象にし、行の長さは
/// `ENOMOTO_T_MIP_TREE2_FORCEQ_MAXLEN` (既定 1000) まで
fn tree2_forceq_rows(rows: &[Vec<(usize, f64)>], row_lo: &[f64], row_up: &[f64], col_lo: &[f64], col_up: &[f64], is_int: &[bool]) -> Vec<(Vec<(usize, f64)>, f64)> {
    let maxlen = tunable!("ENOMOTO_T_MIP_TREE2_FORCEQ_MAXLEN", crate::noconst_pre::or(crate::noconst_pre::Np::ForcEq, usize::MAX, 1000usize), usize);
    let mut out = Vec::new();
    let mut seen: crate::fixhash::HashSet<(usize, usize)> = crate::fixhash::HashSet::default();
    for (i, r) in rows.iter().enumerate() {
        if row_lo[i] == row_up[i] && row_lo[i].is_finite() {
            crate::mip::dyncount_pre::gate(crate::mip::dyncount_pre::K::FORCEQ_MAXLEN, r.len() as f64, maxlen as f64 + 0.5);
        }
        if row_lo[i] != row_up[i] || !row_lo[i].is_finite() || r.len() < 2 || r.len() > maxlen {
            continue;
        }
        let b = row_lo[i];
        // 0-1 列がちょうど 1 本、残りは有限の境界を持つ連続列
        let mut y: Option<(usize, f64)> = None;
        let mut ok = true;
        for &(j, a) in r {
            if a == 0.0 {
                continue;
            }
            if is_int[j] && col_lo[j] == 0.0 && col_up[j] == 1.0 {
                if y.is_some() {
                    ok = false;
                    break;
                }
                y = Some((j, a));
            } else if is_int[j] || !col_lo[j].is_finite() || !col_up[j].is_finite() || col_lo[j] == col_up[j] {
                ok = false;
                break;
            }
        }
        let Some((yj, ay)) = y else { continue };
        if !ok {
            continue;
        }
        let (mut lo, mut hi, mut mag) = (0.0f64, 0.0f64, b.abs() + ay.abs());
        for &(j, a) in r {
            if j == yj || a == 0.0 {
                continue;
            }
            let (l, u) = if a > 0.0 { (a * col_lo[j], a * col_up[j]) } else { (a * col_up[j], a * col_lo[j]) };
            lo += l;
            hi += u;
            mag += l.abs() + u.abs();
        }
        // 一致の許容誤差は絶対値 1e-9 (和の丸めの分だけ `mag` に比例して広げる)。以前は `1e-9 * mag` で、unitcal_7 (DUALEQ が
        // `x_a + x_b - 1000 y <= 0` を等式にした行、x_b の上限 1.002e-6) で上限との差 1.002e-6 を一致と見なし、y = 1 で
        // `x_b = 1.002e-6` と決めつけて実行可能な点 (x_b = 0, x_a = 1000) を切り、根の LP が実行不能になった
        // (analysis/review2_20261113.md の誤答の節)
        let tol = 1e-9f64.max(8.0 * f64::EPSILON * mag);
        // 桁落ちした行の一致は信用しない (右辺が誤差の分だけずれ、強制されない列まで 2 項等式で縛る)
        if crate::presolve::rowerr::logic(r) > tol {
            continue;
        }
        let (r0, r1) = (b, b - ay);
        // `y = 0` で下側に強制されるか (`r0 = L`, `r1 = U`)、上側か (`r0 = U`, `r1 = L`)
        let low_at_0 = if (r0 - lo).abs() <= tol && (r1 - hi).abs() <= tol {
            true
        } else if (r0 - hi).abs() <= tol && (r1 - lo).abs() <= tol {
            false
        } else {
            continue;
        };
        let gap = if low_at_0 { (r0 - lo).abs().max((r1 - hi).abs()) } else { (r0 - hi).abs().max((r1 - lo).abs()) };
        if forceq_inexact(gap, mag) {
            continue;
        }
        let err = forceq_row_err(r);
        for &(j, a) in r {
            if j == yj || a == 0.0 || forceq_negligible(a, col_lo[j], col_up[j], tol) || forceq_shifted(a, false, gap, err) || !seen.insert((j, yj)) {
                continue;
            }
            // 行の活動が下側 (L) に強制されるとき x_j は a > 0 なら下限、a < 0 なら上限
            let at_low = if a > 0.0 { col_lo[j] } else { col_up[j] };
            let at_high = if a > 0.0 { col_up[j] } else { col_lo[j] };
            let (v0, v1) = if low_at_0 { (at_low, at_high) } else { (at_high, at_low) };
            // x_j - (v1 - v0) y = v0
            let mut row = vec![(j, 1.0), (yj, -(v1 - v0))];
            row.sort_unstable_by_key(|&(k, _)| k);
            out.push((row, v0));
        }
    }
    out
}

/// `ENOMOTO_MIP_FORCEQ_INT` (2026-12-01 から既定、`=0`・`off` で使わない。analysis/presaigio_20261201): [`tree2_forceq_rows`] を整数列にも広げる。
/// 等式行 `Σ a_k x_k + a_y y = b` (3 列以上) で、0-1 列 `y` を 1 本選ぶと `y = 0` と `y = 1` の右辺が残りの列の活動の範囲 `[L, U]` の
/// 一方ずつに一致するもの (行が `y` の値ごとに強制される) から、残りの列ごとに `x_k = v0_k + (v1_k - v0_k) y` の 2 項等式を作る。
/// 残りの列は有限の境界を持ち、整数列なら境界が整数 (`v0_k`・`v1_k` が整数なので、`y` が整数なら `x_k` も整数)。`y` の候補は行の
/// 0-1 列を順に試し、最初に条件を満たしたものを使う。highschool1-aigio の `linkXY` (`Σ_{5 本} x - 5 y = 0`、x は 0-1) では
/// x 25 万本がどれも `y` に等しくなる (HiGHS は前処理の最初の掃引で x を全部消す。当方は確率の予算の中のプロービングで同値の組を
/// 少しずつ見つけるだけ)。`done` は既定の [`tree2_forceq_rows`] が作った組 (重複して作らない)
fn forceq_int_rows(rows: &[Vec<(usize, f64)>], row_lo: &[f64], row_up: &[f64], col_lo: &[f64], col_up: &[f64], is_int: &[bool], done: &[(Vec<(usize, f64)>, f64)]) -> Vec<(Vec<(usize, f64)>, f64)> {
    let mut seen: crate::fixhash::HashSet<(usize, usize)> = crate::fixhash::HashSet::default();
    for (r, _) in done {
        if r.len() == 2 {
            seen.insert((r[0].0, r[1].0));
            seen.insert((r[1].0, r[0].0));
        }
    }
    let mut out = Vec::new();
    for (i, r) in rows.iter().enumerate() {
        if row_lo[i] != row_up[i] || !row_lo[i].is_finite() || r.len() < 3 {
            continue;
        }
        let b = row_lo[i];
        let (mut lo, mut hi, mut mag) = (0.0f64, 0.0f64, b.abs());
        let mut ok = true;
        for &(j, a) in r {
            if a == 0.0 {
                continue;
            }
            if !col_lo[j].is_finite() || !col_up[j].is_finite() || col_lo[j] == col_up[j] || (is_int[j] && (col_lo[j].fract() != 0.0 || col_up[j].fract() != 0.0)) {
                ok = false;
                break;
            }
            let (l, u) = if a > 0.0 { (a * col_lo[j], a * col_up[j]) } else { (a * col_up[j], a * col_lo[j]) };
            lo += l;
            hi += u;
            mag += l.abs() + u.abs();
        }
        if !ok {
            continue;
        }
        // 許容誤差は [`tree2_forceq_rows`] と同じ
        let tol = 1e-9f64.max(8.0 * f64::EPSILON * mag);
        // 桁落ちした行の一致は信用しない (右辺が誤差の分だけずれ、強制されない列まで 2 項等式で縛る)
        if crate::presolve::rowerr::logic(r) > tol {
            continue;
        }
        let mut pick: Option<(usize, bool, f64)> = None;
        for &(yj, ay) in r {
            if ay == 0.0 || !is_int[yj] || col_lo[yj] != 0.0 || col_up[yj] != 1.0 {
                continue;
            }
            // y を除いた残りの範囲 (y ∈ [0, 1] の寄与は [min(0, a_y), max(0, a_y)])
            let (l, h) = (lo - ay.min(0.0), hi - ay.max(0.0));
            let (r0, r1) = (b, b - ay);
            if (r0 - l).abs() <= tol && (r1 - h).abs() <= tol {
                pick = Some((yj, true, (r0 - l).abs().max((r1 - h).abs())));
            } else if (r0 - h).abs() <= tol && (r1 - l).abs() <= tol {
                pick = Some((yj, false, (r0 - h).abs().max((r1 - l).abs())));
            }
            if pick.is_some() {
                break;
            }
        }
        let Some((yj, low_at_0, gap)) = pick else { continue };
        if forceq_inexact(gap, mag) {
            continue;
        }
        let err = forceq_row_err(r);
        for &(j, a) in r {
            if j == yj || a == 0.0 || forceq_negligible(a, col_lo[j], col_up[j], tol) || forceq_shifted(a, is_int[j], gap, err) || !seen.insert((j, yj)) {
                continue;
            }
            seen.insert((yj, j));
            let at_low = if a > 0.0 { col_lo[j] } else { col_up[j] };
            let at_high = if a > 0.0 { col_up[j] } else { col_lo[j] };
            let (v0, v1) = if low_at_0 { (at_low, at_high) } else { (at_high, at_low) };
            let mut row = vec![(j, 1.0), (yj, -(v1 - v0))];
            row.sort_unstable_by_key(|&(k, _)| k);
            out.push((row, v0));
        }
    }
    out
}

/// 前処理の結果。
enum Presolved {
    Infeasible,
    Reduced { prob: MipProblem, postsolve: Vec<crate::presolve::PostsolveStep>, scaling: crate::presolve::scaling::Scaling },
}

thread_local! {
    /// 試作 `ENOMOTO_MIP_HNFPRE_LAT`: 書き直した問題を解いている間 (入れ子で書き直さない)
    static HNF_LAT_ACTIVE: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// `ENOMOTO_MIP_HNFPRE` (既定 `full`): 前処理で合同式が見つかり、解く直前に表を作ることになっているか
    static HNF_PENDING: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// `ENOMOTO_MIP_HNFPRE` (既定 `full`): 解く直前の問題 `prob` で整数列だけの等式を解析し直し、合同式の表を登録する (分枝・伝播の丸めに使う)。
fn hnf_register_final(prob: &MipProblem, d: &[f64]) {
    let int_ok: Vec<bool> = (0..prob.n).map(|j| d.get(j).is_none_or(|&d| d == 1.0)).collect();
    let res = hnf::analyze(prob, &int_ok);
    let t = if res.stats.infeasible { None } else { hnf::make_table(prob, &int_ok, &res.info) };
    if crate::diag_on() && env_str!("ENOMOTO_MIP_HNFPRE_QUIET").is_none() {
        eprintln!("HNFPRE: final table: {} congruences ({:.3}s)", t.as_ref().map_or(0, |t| t.m.iter().filter(|&&m| m > 1).count()), res.stats.secs);
    }
    if let Some(t) = t {
        hnf::register(t);
    }
}

/// `ENOMOTO_MIP_HNFPRE` (既定 `full`): 前処理の後の問題の整数列だけの等式を Hermite 標準形で解析し ([`hnf::analyze`])、実行不能なら
/// `Infeasible`、固定・合同式で上下限が詰まれば詰めて前処理をかけ直す (尺度が掛かっていなければ。最大 3 回)。`Full` (既定) なら最後の
/// 問題の合同式を登録する (分枝・伝播の丸めに使う、[`hnf::table_for`])。
fn hnf_presolve(mut prob: MipProblem, mut postsolve: Vec<crate::presolve::PostsolveStep>, scaling: crate::presolve::scaling::Scaling, pre_submip: bool) -> Option<Presolved> {
    // `ENOMOTO_MIP_HNFSUBST` だけなら `bounds` と同じ (実行不能・固定・上下限の丸め) をしてから置き換える
    let mode = hnf::mode().or(hnfsubst::on().then_some(hnf::Mode::Bounds))?;
    let quiet = !crate::diag_on() || env_str!("ENOMOTO_MIP_HNFPRE_QUIET").is_some();
    for round in 0..4 {
        let int_ok: Vec<bool> = (0..prob.n).map(|j| scaling.d.get(j).is_none_or(|&d| d == 1.0)).collect();
        let res = hnf::analyze(&prob, &int_ok);
        let s = &res.stats;
        if !quiet {
            eprintln!(
                "HNFPRE: round {round} eq {} int_eq {} rat_skip {} comps {} done {} gave_up {} cols {} rank {} fixes {} congs {} (gen {}, tighten {}, max_mod {}) infeasible {} ({:.3}s) gave_up_why {}/{}/{}",
                s.eq_rows, s.int_eq_rows, s.rat_skipped, s.comps, s.comps_done, s.comps_gave_up, s.cols, s.rank, s.fixes, s.congs, s.congs_gen, s.congs_tighten, s.max_mod, s.infeasible, s.secs, s.gave_overflow, s.gave_work, s.gave_size
            );
        }
        if mode == hnf::Mode::Count {
            return Some(Presolved::Reduced { prob, postsolve, scaling });
        }
        if s.infeasible {
            return Some(Presolved::Infeasible);
        }
        let (mut lo, mut up) = (prob.col_lo.clone(), prob.col_up.clone());
        let k = match hnf::apply_bounds(&mut lo, &mut up, &res.info) {
            Err(()) => {
                if !quiet {
                    eprintln!("HNFPRE: bounds and the lattice conflict: infeasible");
                }
                return Some(Presolved::Infeasible);
            }
            Ok(k) => k,
        };
        if !quiet {
            eprintln!("HNFPRE: round {round} tightened {k} columns");
        }
        // `ENOMOTO_MIP_CONGFIX`: 列の合同式を「1 つだけ選ぶ」組の候補へ戻す ([`hnf::candidates`])
        let mut k = k;
        if hnf::congfix() {
            let mut q = prob.clone();
            q.col_lo = lo.clone();
            q.col_up = up.clone();
            match congfix_apply(&q, &int_ok, &res.info, "hnf") {
                Err(()) => return Some(Presolved::Infeasible),
                Ok(Some(q)) => {
                    k += (0..q.n).filter(|&j| q.col_lo[j] != lo[j] || q.col_up[j] != up[j]).count();
                    k += (0..q.m).filter(|&i| q.row_lo[i] != prob.row_lo[i] || q.row_up[i] != prob.row_up[i]).count();
                    lo = q.col_lo;
                    up = q.col_up;
                    prob.row_lo = q.row_lo;
                    prob.row_up = q.row_up;
                }
                Ok(None) => {}
            }
        }
        // 試作 `ENOMOTO_T_MIP_HNFPRE_REPRE_MIN` (既定 1 = 今まで通り、analysis/slow2_20261117): 締めた列がこの本数より少なければ、
        // 前処理を (プロービングごと) かけ直さず、締めた境界だけ置いて返す。mzzv42z の再スタートでは 1 列締めるたびのかけ直しが 2 回で 11.6 秒
        if k == 0 || round == 3 || k < tunable!("ENOMOTO_T_MIP_HNFPRE_REPRE_MIN", 1usize, usize) {
            if k > 0 {
                prob.col_lo = lo;
                prob.col_up = up;
            }
            // 合同式があれば、解く直前の最終の問題 (クリーク行・対称性の行の追加、前処理のかけ直し、双子の併合の後) で解析を
            // やり直して表を作る ([`hnf_register_final`])。ここで作った表を使うと、その後の変換で列の意味が変わったときに誤る
            if mode == hnf::Mode::Full && res.info.iter().any(|&(j, _, g)| g > 1 && prob.col_lo[j] < prob.col_up[j]) {
                HNF_PENDING.with(|f| f.set(true));
            }
            return Some(Presolved::Reduced { prob, postsolve, scaling });
        }
        prob.col_lo = lo;
        prob.col_up = up;
        if !scaling.d.iter().all(|&d| d == 1.0) {
            continue;
        }
        match presolve_mip(&prob, false, pre_submip, None) {
            Some(Presolved::Infeasible) => return Some(Presolved::Infeasible),
            Some(Presolved::Reduced { prob: p2, postsolve: post2, scaling: sc2 }) if sc2.d.iter().all(|&d| d == 1.0) && p2.n == prob.n => {
                postsolve.extend(post2);
                prob = p2;
            }
            _ => {}
        }
    }
    Some(Presolved::Reduced { prob, postsolve, scaling })
}

/// 試作 `ENOMOTO_MIP_HNFSUBST`: [`hnf_presolve`] の後の問題を解析し直し、合同式 `x_j ≡ r_j (mod g_j)` (g_j > 1) の出た一般整数列を
/// `x_j = r_j + g_j y_j` に置き換える ([`hnfsubst::substitute`])。後処理の手順 (自己参照の代入) を最後に足す。
/// 前処理の中で置いた前処理後の空間の値 (早めの FJ の解) は y に写す。根の基底は列の状態をそのまま使う (下の注)。
fn hnf_subst(mut prob: MipProblem, mut postsolve: Vec<crate::presolve::PostsolveStep>, scaling: crate::presolve::scaling::Scaling, pre_submip: bool) -> (Option<Presolved>, Vec<hnfsubst::Subst>) {
    let int_ok: Vec<bool> = (0..prob.n).map(|j| scaling.d.get(j).is_none_or(|&d| d == 1.0)).collect();
    let res = hnf::analyze(&prob, &int_ok);
    let fp0 = rows_fingerprint(&prob.rows);
    let map = if res.stats.infeasible { Vec::new() } else { hnfsubst::substitute(&mut prob, &res.info, &int_ok) };
    if env_str!("ENOMOTO_MIP_HNFSUBST_QUIET").is_none() {
        let gens = res.info.iter().filter(|&&(j, _, g)| g > 1 && prob.col_lo[j] < prob.col_up[j]).count();
        eprintln!("HNFSUBST: substituted {} of {gens} congruence columns (max modulus {}) ({:.3}s)", map.len(), map.iter().map(|s| s.g).fold(0.0, f64::max), res.stats.secs);
    }
    if map.is_empty() {
        return (Some(Presolved::Reduced { prob, postsolve, scaling }), map);
    }
    postsolve.extend(map.iter().map(hnfsubst::postsolve_step));
    FEAS_FJ_SOL.with(|s| {
        if let Some(x) = s.borrow_mut().as_mut() {
            hnfsubst::forward(&map, x);
        }
    });
    // 前処理の LP による固定の基底 (列の状態) はそのまま使える (有限の上下限は合同式に合うよう詰めてあるので、x の上下限の
    // 状態は y の上下限の状態。基本列は基本列)。行は係数・右辺が変わるだけで並びは同じなので、行の指紋が置き換えの前の行と
    // 合っていたなら置き換えの後の行の指紋にする (合わなくなると行の状態が使われず、根の LP が遠い基底から解き直す: snp-02-004-104
    // で根の LP が 6 秒で終わらなかった)。DSE の重み・行の中身の写しは捨てる
    let fp1 = rows_fingerprint(&prob.rows);
    solver::ROOT_BASIS_ROWS.with(|s| {
        let mut s = s.borrow_mut();
        if *s == Some(fp0) {
            *s = Some(fp1);
        }
    });
    solver::ROOT_DSE.with(|s| *s.borrow_mut() = None);
    solver::ROOT_BASIS_SAVED.with(|s| *s.borrow_mut() = None);
    solver::PROBE_BASIS_INFO.with(|s| *s.borrow_mut() = None);
    solver::RESTART_BASIS.with(|s| *s.borrow_mut() = None);
    solver::RESTART_X.with(|s| *s.borrow_mut() = None);
    // `ENOMOTO_MIP_HNFSUBST=re` (改良 11-08、試作): 置き換えた問題に前処理をかけ直す (割った行の丸めから上下限の伝播・係数の締め付け)。
    // 尺度が掛からず列の数が同じときだけ使い、後処理の手順は置き換えの手順の後に並べる (逆順に戻すので、かけ直しの手順が先に戻る)
    if env_str!("ENOMOTO_MIP_HNFSUBST") == Some("re") && scaling.d.iter().all(|&d| d == 1.0) {
        let (m0, free0) = (prob.m, (0..prob.n).filter(|&j| prob.col_lo[j] < prob.col_up[j]).count());
        match presolve_mip(&prob, false, pre_submip, None) {
            Some(Presolved::Infeasible) => return (Some(Presolved::Infeasible), map),
            Some(Presolved::Reduced { prob: p2, postsolve: post2, scaling: sc2 }) if sc2.d.iter().all(|&d| d == 1.0) && p2.n == prob.n => {
                if env_str!("ENOMOTO_MIP_HNFSUBST_QUIET").is_none() {
                    let free1 = (0..p2.n).filter(|&j| p2.col_lo[j] < p2.col_up[j]).count();
                    eprintln!("HNFSUBST: re-presolved: rows {m0} -> {}, free columns {free0} -> {free1}", p2.m);
                }
                postsolve.extend(post2);
                prob = p2;
                // 早めの FJ の解はかけ直した問題で実行不能なら捨てる (かけ直しは列を固定・代入するだけ)
                FEAS_FJ_SOL.with(|s| {
                    let bad = s.borrow().as_ref().is_some_and(|x| x.len() != prob.n || !prob.is_feasible(x, 1e-6));
                    if bad {
                        *s.borrow_mut() = None;
                    }
                });
            }
            _ => {}
        }
    }
    (Some(Presolved::Reduced { prob, postsolve, scaling }), map)
}

/// 前処理を回すスレッドに求解の始めの印 ([`ENUM_T0`]、主のスレッドの求解の始めに置く) がなければ、この前処理の始めを印にし、見張りを捨てるときに
/// 元に戻す ([`presolve_mip`] の入口で作る。入れ子の呼び出しは印があるので何もしない)。[`solve_ticks0`] の起点を、主でないスレッドの前処理
/// (FJ のスレッドの FJ_P3・PRECHAIN・TPRE・並列のサブ MIP など) でもその前処理の始めにするため
struct EnumClockGuard(bool);

impl EnumClockGuard {
    fn new() -> Self {
        let on = !ENUM_T0.with(|c| c.get());
        if on {
            ENUM_T0.with(|c| c.set(true));
            ENUM_TK0.with(|c| c.set(crate::ticks::total()));
        }
        EnumClockGuard(on)
    }
}

impl Drop for EnumClockGuard {
    fn drop(&mut self) {
        if self.0 {
            ENUM_T0.with(|c| c.set(false));
        }
    }
}

/// 前処理の入口。`ENOMOTO_MIP_VALLINK` の `s` (既定では入らない) ([`vallink`]) は、最初の呼び出しで行を値ごとの行に書き換えてから本体に渡す
fn presolve_mip(p: &MipProblem, verbose: bool, submip: bool, lp_probe_secs: Option<f64>) -> Option<Presolved> {
    let at = vallink::Enter::new();
    if at.0 && !submip && vallink::has('s') && !presolve_stop() {
        if let Some(q) = vallink::run(p, verbose, "s") {
            // 書き換えた行は元の行より強いので、残りの前処理が何も変えなくても書き換えた問題を返す
            return presolve_mip_body(&q, verbose, submip, lp_probe_secs).or_else(|| {
                let scaling = crate::presolve::scaling::Scaling { d: vec![1.0; q.n], e_a: Vec::new(), e_g: Vec::new() };
                Some(Presolved::Reduced { prob: q, postsolve: Vec::new(), scaling })
            });
        }
    }
    // 試作 `ENOMOTO_MIP_FORMUP` の、前処理の始めに置く手 (既定オフ、[`formup::entry_step`]): 最初の求解の最初の呼び出しだけ
    if at.0 && !submip && !restart_presolve_now() && !presolve_stop() {
        if let Some(q) = formup::entry_step(p, verbose) {
            return presolve_mip_body(&q, verbose, submip, lp_probe_secs).or_else(|| {
                let scaling = crate::presolve::scaling::Scaling { d: vec![1.0; q.n], e_a: Vec::new(), e_g: Vec::new() };
                Some(Presolved::Reduced { prob: q, postsolve: Vec::new(), scaling })
            });
        }
    }
    // 試作 `ENOMOTO_MIP_GRPACT` (既定は切、[`grpact`]): 選びの組 (ちょうど 1 つ・高々 1 つ) ごとの活動量で締めてから、残りの前処理に渡す (かけ直しのたびに見直す)
    thread_local!(static GRPACT_IN: std::cell::Cell<bool> = const { std::cell::Cell::new(false) });
    if grpact::on(false) && !submip && !presolve_stop() && !GRPACT_IN.with(|f| f.replace(false)) {
        match grpact::apply(p, false) {
            Err(()) => return Some(Presolved::Infeasible),
            Ok(Some(q)) => {
                // すぐ下の呼び出しの入口だけを飛ばす (その中のかけ直しでは、またここを通る)
                GRPACT_IN.with(|f| f.set(true));
                let r = presolve_mip(&q, verbose, submip, lp_probe_secs);
                GRPACT_IN.with(|f| f.set(false));
                return r.or_else(|| {
                    let scaling = crate::presolve::scaling::Scaling { d: vec![1.0; q.n], e_a: Vec::new(), e_g: Vec::new() };
                    Some(Presolved::Reduced { prob: q, postsolve: Vec::new(), scaling })
                });
            }
            Ok(None) => {}
        }
    }
    // 試作 `ENOMOTO_MIP_EQACT` (既定は切、[`eqact`]): 「ちょうど 1 つ」の等式を使う活動量で境界を締めてから、残りの前処理に渡す (かけ直しのたびに見直す)
    thread_local!(static EQACT_IN: std::cell::Cell<bool> = const { std::cell::Cell::new(false) });
    if eqact::on() && !submip && !presolve_stop() && !EQACT_IN.with(|f| f.replace(false)) {
        match eqact::apply(p) {
            Err(()) => return Some(Presolved::Infeasible),
            Ok(Some(q)) => {
                // すぐ下の呼び出しの入口だけを飛ばす (その中のかけ直しでは、またここを通る)
                EQACT_IN.with(|f| f.set(true));
                let r = presolve_mip(&q, verbose, submip, lp_probe_secs);
                EQACT_IN.with(|f| f.set(false));
                return r.or_else(|| {
                    let scaling = crate::presolve::scaling::Scaling { d: vec![1.0; q.n], e_a: Vec::new(), e_g: Vec::new() };
                    Some(Presolved::Reduced { prob: q, postsolve: Vec::new(), scaling })
                });
            }
            Ok(None) => {}
        }
    }
    // `ENOMOTO_MIP_CONGFIX` (既定オン、[`hnf::candidates`]): 等式の合同で候補を消してから本体に渡す。前処理のかけ直し (入れ子の呼び出し) の
    // たびに見直す。固定・境界は解を 1 つも失わないので、残りの前処理が何も変えなくても締めた問題を返す
    if hnf::congfix() && !submip && !presolve_stop() {
        match congfix_apply(p, &vec![true; p.n], &[], "entry") {
            Err(()) => return Some(Presolved::Infeasible),
            Ok(Some(q)) => {
                return presolve_mip_body(&q, verbose, submip, lp_probe_secs).or_else(|| {
                    let scaling = crate::presolve::scaling::Scaling { d: vec![1.0; q.n], e_a: Vec::new(), e_g: Vec::new() };
                    Some(Presolved::Reduced { prob: q, postsolve: Vec::new(), scaling })
                })
            }
            Ok(None) => {}
        }
    }
    presolve_mip_body(p, verbose, submip, lp_probe_secs)
}

/// `ENOMOTO_MIP_CONGFIX`: [`hnf::candidates`] の固定・境界・等式にした行を入れた問題を返す (何も出なければ `None`、実行不能なら `Err`)
fn congfix_apply(p: &MipProblem, int_ok: &[bool], info: &[(usize, i64, i64)], tag: &str) -> Result<Option<MipProblem>, ()> {
    let _pt = pretime::guard("congfix");
    let t0 = std::time::Instant::now();
    let c = hnf::candidates(p, int_ok, info);
    crate::ticks::pre_add(crate::ticks::PX_HNF, c.work);
    diag_log!(
        "CONGFIX: {tag} rows {} fixed {} tightened {} congs {} must {} infeasible {} work {} ({:.4}s) sub {}",
        c.rows, c.fixed, c.tightened, c.congs, c.must.len(), c.infeasible, c.work, t0.elapsed().as_secs_f64(), hnf::in_submip()
    );
    if hnf::congfix_count() {
        return Ok(None);
    }
    if c.infeasible {
        return Err(());
    }
    if c.fixed + c.tightened + c.must.len() == 0 {
        return Ok(None);
    }
    let mut q = p.clone();
    q.col_lo = c.lo;
    q.col_up = c.up;
    for i in c.must {
        // `a Σz ≤ a` (a > 0) は上側、a < 0 は下側が「高々 1 つ」の側
        let a = p.rows[i].iter().find(|e| p.col_lo[e.0] < p.col_up[e.0]).map_or(1.0, |e| e.1);
        if a > 0.0 {
            q.row_lo[i] = q.row_up[i];
        } else {
            q.row_up[i] = q.row_lo[i];
        }
    }
    // 診断 `ENOMOTO_MIP_CONGFIX_CHECK=ファイル` (列の順の値を空白で並べたもの。`ENOMOTO_MIP_REORDER=0` で使う): 締める前の問題で実行可能な
    // 点が、締めた後も実行可能か (双対の簡約などで先に外れた点は「外れ済み」)
    if let Some(f) = env_str!("ENOMOTO_MIP_CONGFIX_CHECK") {
        let x: Vec<f64> = std::fs::read_to_string(f).unwrap_or_default().split_whitespace().filter_map(|v| v.parse().ok()).collect();
        // 列の数が増えていたら (前処理のスラック列など)、前にある列だけで境界を照らす
        let before = x.len() == p.n && p.is_feasible(&x, 1e-6);
        // 今回締めた境界のうち、締める前は満たし、締めた後に点が破るもの (点がほかの所で先に外れていても数える)
        let bad = (0..p.n.min(x.len())).filter(|&j| x[j] >= p.col_lo[j] - 1e-6 && x[j] <= p.col_up[j] + 1e-6 && (x[j] < q.col_lo[j] - 1e-6 || x[j] > q.col_up[j] + 1e-6)).count();
        let hit = (0..p.n.min(x.len())).filter(|&j| q.col_lo[j] != p.col_lo[j] || q.col_up[j] != p.col_up[j]).count();
        eprintln!("CONGFIX_CHECK: {tag} {} 締めた {hit} 破る {bad} 列 {}/{}", if !before { "外れ済み" } else if q.is_feasible(&x, 1e-6) { "残った" } else { "失った" }, x.len(), p.n);
    }
    Ok(Some(q))
}

fn presolve_mip_body(p: &MipProblem, verbose: bool, submip: bool, lp_probe_secs: Option<f64>) -> Option<Presolved> {
    let _enum_clock = EnumClockGuard::new();
    // 試作 `ENOMOTO_MIP_INTSING` の `h` (既定はオフ、[`crate::presolve::colsingleton::INTSING_HOLD`]): 最上段の呼び出しの間は INTSING を保留し、
    // 支配される 0-1 列の固定の後のかけ直しで消す。入れ子の呼び出し (かけ直し) は状態をそのまま受け継ぐ
    use crate::presolve::colsingleton::{intsing_domfirst, intsing_order, INTSING_HELD, INTSING_HOLD};
    // `ENOMOTO_MIP_INTSING` の `o` (2026-11-19 から既定の `1go` に含む、analysis/slowm_20261119 §13.4): 最上段の呼び出しで、支配される 0-1 列の固定
    // ([`dominated_binary_fixings`]) を前処理の前の元の問題に先にかける (固定が自由な列の `ENOMOTO_T_MIP_DOMCOL_MIN_FRAC` に満たなければ捨てる、
    // 後の段と同じ規則)。INTSING が列の費用を行の他の列へ移して費用が負の列を作る前に固定を済ませる (air03: 1g では固定 2297 → 160 本)。
    // 固定を捨てた問題は、`o` なしとまったく同じ前処理になる
    // INTSING が働かない問題を変えないよう、元の問題に「費用を移すと費用 ≥ 0 の列の費用が負になる」整数列シングルトンがあるときだけ
    let cost_negating_singleton = |p: &MipProblem| {
        let isint = |v: f64| (v - v.round()).abs() <= (1e-12 * (1.0 + v.abs())).min(1e-6);
        (0..p.n).any(|j| {
            if !p.is_int[j] || p.cols[j].len() != 1 || p.cost[j] == 0.0 || p.col_lo[j] >= p.col_up[j] {
                return false;
            }
            let (i, aj) = p.cols[j][0];
            if p.row_lo[i] != p.row_up[i] || !isint(p.row_lo[i]) || (aj.abs() - 1.0).abs() > 1e-12 {
                return false;
            }
            let row = &p.rows[i];
            row.iter().all(|&(k, v)| k == j || (p.is_int[k] && isint(v)))
                && row.iter().any(|&(k, v)| k != j && p.cost[k] >= 0.0 && p.cost[k] - p.cost[j] * v / aj < -1e-9 * (1.0 + p.cost[k].abs()))
        })
    };
    if !submip && INTSING_HOLD.with(|h| h.get()) == 0 && !DOMCOL_REPRESOLVING.with(|f| f.get()) && domcol_on() && intsing_domfirst() && cost_negating_singleton(p) {
        let t0 = std::time::Instant::now();
        let mut fix = dominated_binary_fixings(p);
        knowscope::domsym_filter(0, &mut fix, |_| true);
        domcol_net_filter(p, &mut fix, verbose);
        symkeep::note_dom(0, p.n, &fix, |_| true);
        symkeep::filter_dom(p.n, &mut fix);
        let nfree = (0..p.n).filter(|&j| p.col_lo[j] < p.col_up[j]).count();
        let min_frac = tunable!("ENOMOTO_T_MIP_DOMCOL_MIN_FRAC", 0.1, f64);
        let keep = !fix.is_empty() && (domcol_all().is_some() || (fix.len() as f64) >= min_frac * nfree as f64);
        if verbose {
            eprintln!("MIP: presolve: {} dominated binaries before the presolve, {} (of {nfree} free columns, {:.2}s, ENOMOTO_MIP_INTSING o)", fix.len(), if keep { "fixed" } else { "dropped" }, t0.elapsed().as_secs_f64());
        }
        if keep {
            let mut q = p.clone();
            for &(j, v) in &fix {
                q.col_lo[j] = v;
                q.col_up[j] = v;
            }
            INTSING_HOLD.with(|h| h.set(3));
            let r = presolve_mip_depth(&q, verbose, submip, lp_probe_secs, 0);
            INTSING_HOLD.with(|h| h.set(0));
            return r;
        }
    }
    if !submip && INTSING_HOLD.with(|h| h.get()) == 0 && !DOMCOL_REPRESOLVING.with(|f| f.get()) && domcol_on() && intsing_order() {
        INTSING_HOLD.with(|h| h.set(1));
        INTSING_HELD.with(|h| h.set(0));
        let r = presolve_mip_depth(p, verbose, submip, lp_probe_secs, 0);
        // 支配の固定の段まで来ずに終わった (途中で返った) のに消す候補があったなら、前処理の結果にもう一度かけて、そこで消す
        let held = INTSING_HELD.with(|h| h.get());
        let r = if INTSING_HOLD.with(|h| h.get()) == 1 && held > 0 {
            INTSING_HOLD.with(|h| h.set(2));
            if verbose {
                eprintln!("MIP: presolve: INTSING held {held} integer singleton candidates; presolving the result again (ENOMOTO_MIP_INTSING h)");
            }
            match r {
                Some(Presolved::Reduced { prob, postsolve, scaling }) => {
                    // かけ直しと同じく、プロービングと支配の固定はしない
                    DOMCOL_REPRESOLVING.with(|f| f.set(true));
                    let r2 = presolve_mip_depth(&prob, verbose, submip, None, 0);
                    DOMCOL_REPRESOLVING.with(|f| f.set(false));
                    match r2 {
                        Some(Presolved::Infeasible) => Some(Presolved::Infeasible),
                        Some(Presolved::Reduced { prob: prob2, postsolve: post2, scaling: sc2 }) if sc2.d.iter().chain(&scaling.d).all(|&d| d == 1.0) => {
                            let mut postsolve = postsolve;
                            postsolve.extend(post2);
                            Some(Presolved::Reduced { prob: prob2, postsolve, scaling })
                        }
                        _ => Some(Presolved::Reduced { prob, postsolve, scaling }),
                    }
                }
                other => other,
            }
        } else {
            r
        };
        INTSING_HOLD.with(|h| h.set(0));
        return r;
    }
    presolve_mip_depth(p, verbose, submip, lp_probe_secs, 0)
}

/// 試作 `ENOMOTO_MIP_FOLD` の `P`・`Q` (前処理の後に畳む、[`fold::solve_folded_after_presolve`]) 用: 前処理をかけた問題と、その問題の解を
/// 元の問題の解に戻す関数。前処理で実行不能と分かったか、何も縮まなかったなら `None`。
pub(crate) type Unpresolve = Box<dyn Fn(&[f64]) -> Vec<f64>>;
pub(crate) fn presolve_for_fold(p: &MipProblem, verbose: bool) -> Option<(MipProblem, Unpresolve)> {
    match presolve_mip(p, verbose, false, None)? {
        Presolved::Infeasible => None,
        Presolved::Reduced { prob, postsolve, scaling } => {
            let n = p.n;
            if let Some(f) = env_str!("ENOMOTO_MIP_SUMFOLD_DUMP").filter(|f| *f != "-") {
                sumfold::write_log(&postsolve, &scaling.d, &format!("{f}.p.log"));
            }
            let f = move |xr: &[f64]| -> Vec<f64> {
                let mut x = xr.to_vec();
                for step in postsolve.iter().rev() {
                    step.apply(&mut x);
                }
                let mut x = crate::presolve::scaling::unscale_x(&scaling, &x);
                x.truncate(n);
                x
            };
            Some((prob, Box::new(f)))
        }
    }
}

thread_local! {
    /// [`light_presolve`] の間: LP の秒がなくても早めのプロービング ([`quick_probe_fixings`]) を通す
    static LIGHT_PROBE: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// 縮みの見積もり ([`objub`]) の間に、前処理のスレッドごとの記憶を退避し、終わり (早い戻りを含む) に元へ戻す。見積もりは一時の写しにかける
/// 前処理なので、結果のほかは何も残してはいけない (GGo5 の報告 2026-12-27: 列挙の記憶 [`ENUM_MEMO`] が書き換わり、「not used」で終わっても後の
/// 前処理の道筋が変わっていた)。[`PRESOLVE_INFEAS`] は正しさにも効く: 写しの「U より良い解はない」が残ると、本体の「実行不能」の確かめ直しの
/// 判定 ([`unproved_infeasible`]) が変わる。見積もりは記憶を今の中身のまま読む。手間の時計は戻さない (使った手間は数える)
pub(super) struct EstimateGuard {
    memo: crate::fixhash::HashSet<u64>,
    infeas: u8,
    dom: Option<PremargDom>,
    probe: (usize, (usize, usize, usize), Vec<(usize, usize, bool)>, f64, bool),
    prb_last: Option<prelcg::PrbLast>,
    hnf: bool,
    lifted: Vec<(Vec<(usize, f64)>, f64)>,
    _pm: premarg::Pause,
    _rowerr: crate::presolve::rowerr::Carried,
    copy: crate::memguard::CopySize,
}

impl EstimateGuard {
    pub(super) fn new() -> Self {
        EstimateGuard {
            memo: ENUM_MEMO.with(|m| m.borrow().clone()),
            infeas: PRESOLVE_INFEAS.with(|f| f.get()),
            dom: PREMARG_DOM.with(|c| c.borrow().clone()),
            probe: (PROBE_FIXED.with(|f| f.get()), PROBE_GAIN.with(|g| g.get()), PROBE_EQUIV.with(|e| e.borrow().clone()), ENUM_LAST_GAIN_PW.with(|c| c.get()), PRBEXT_P_DONE.with(|c| c.get())),
            prb_last: prelcg::prb_last_swap(None),
            hnf: HNF_PENDING.with(|f| f.get()),
            lifted: liftspp::take_raw(),
            _pm: premarg::pause(),
            _rowerr: crate::presolve::rowerr::Carried::enter(crate::presolve::rowerr::snapshot()),
            copy: crate::memguard::copy_size(),
        }
    }
}

impl Drop for EstimateGuard {
    fn drop(&mut self) {
        ENUM_MEMO.with(|m| *m.borrow_mut() = std::mem::take(&mut self.memo));
        PRESOLVE_INFEAS.with(|f| f.set(self.infeas));
        PREMARG_DOM.with(|c| *c.borrow_mut() = self.dom.take());
        PROBE_FIXED.with(|f| f.set(self.probe.0));
        PROBE_GAIN.with(|g| g.set(self.probe.1));
        PROBE_EQUIV.with(|e| *e.borrow_mut() = std::mem::take(&mut self.probe.2));
        ENUM_LAST_GAIN_PW.with(|c| c.set(self.probe.3));
        PRBEXT_P_DONE.with(|c| c.set(self.probe.4));
        prelcg::prb_last_swap(self.prb_last.take());
        HNF_PENDING.with(|f| f.set(self.hnf));
        liftspp::RAW.with(|s| *s.borrow_mut() = std::mem::take(&mut self.lifted));
        crate::memguard::restore_copy_size(&self.copy);
    }
}

/// [`objub::estimate`] 用: 軽い前処理 (プロービング・LP・解探しなし) を 1 回かけた問題 (何も減らなければ `q` のまま)。列の番号は変わらない。
/// 実行不能なら `None`。手間は、前処理の巡の上限 × 非零で数える
fn light_presolve(q: MipProblem) -> Option<MipProblem> {
    crate::ticks::add(crate::ticks::PRE, (crate::params::simplex::PRESOLVE_ROUNDS * q.nnz) as u64);
    let size = (q.m, q.n, q.nnz);
    // 早めのプロービングは本物の前処理と同じ位置で通す (後から別にかけると、間の段で形が変わって何も決まらないことがある: waihi の解 167 で 0 列と 52360 列)
    let prev = LIGHT_PROBE.with(|f| f.replace(true));
    // (診断 `ENOMOTO_MIP_DEBUG_ESTSTAGE=v`: 中の段のログも出す)
    let r = presolve_mip(&q, env_str!("ENOMOTO_MIP_DEBUG_ESTSTAGE") == Some("v"), false, None);
    LIGHT_PROBE.with(|f| f.set(prev));
    crate::memguard::set_copy(size.0, size.1, size.2);
    match r {
        Some(Presolved::Infeasible) => None,
        Some(Presolved::Reduced { prob, .. }) => Some(prob),
        None => Some(q),
    }
}

fn presolve_mip_depth(p: &MipProblem, verbose: bool, submip: bool, lp_probe_secs: Option<f64>, depth: u32) -> Option<Presolved> {
    // 診断 `ENOMOTO_MIP_DYNCOUNT` ([`dyncount::PRE_US`]): 入口から要約までの時間
    let dc_t0 = std::time::Instant::now();
    // 試作 `ENOMOTO_MIP_SYMKEEP` の `d` ([`symkeep::stage`]): 前処理の呼び出し (かけ直しを含む) の入口で、元の群が成り立つかを数える
    if symkeep::has('d') && !submip {
        symkeep::stage(&format!("presolve call (depth {depth}{})", if restart_presolve_now() { ", restart" } else { "" }), p);
    }
    use crate::params::simplex::{PRESOLVE_ROUNDS, PROPAGATION_PASSES, ROWSINGLETON_COLSINGLETON_INNER_ROUNDS};
    // 前処理の期限・止めの合図を過ぎていれば、前処理を (かけ直しも) 始めない。`None` は「変化なし」で、呼び手は今の問題をそのまま使う
    // (かけ直しは毎回核の前処理とプロービングを最初からやり直すので、期限の後に始めると長く越えていた。analysis/hybrid_20261202 35 節)
    if presolve_stop() {
        if verbose {
            eprintln!("MIP: presolve (depth {depth}): not started (past the presolve deadline or the stop signal)");
        }
        return None;
    }
    let _pt_nest = pretime::nest();
    // サブ MIP の前処理は限界の効率の記録 ([`premarg`]) に入れない
    let _pm = submip.then(premarg::pause);
    let pt_build = pretime::guard("build");
    // `ENOMOTO_MIP_TICKFILL` の `p` (既定は切): 行列の組み立ての非零の数
    crate::ticks::pre_add(crate::ticks::PX_BUILD, p.nnz as u64);
    // 前の呼び出しのプロービングが残した同値な列の組は使わない (列の番号が違いうる)
    PROBE_EQUIV.with(|e| e.borrow_mut().clear());
    let n = p.n;
    // 幅が許容誤差以下の列を 1 点に固定する ([`fix_tiny_width_columns`]。再スタートの問題の大域的な境界、プロービングで締めた境界を含む)
    let (mut col_lo, mut col_up) = (p.col_lo.clone(), p.col_up.clone());
    let (mut p_row_lo, mut p_row_up) = (p.row_lo.clone(), p.row_up.clone());
    let tiny0 = fix_tiny_width_columns(&p.rows, &mut p_row_lo, &mut p_row_up, &mut col_lo, &mut col_up, &p.is_int, submip, "pre0");
    // `ENOMOTO_MIP_DUALEQ=early` (試作、既定の `1` では使わない。PRESOLVE2): 前処理の前に、双対の議論で不等式行を等式にする
    // ([`dual_row_equalities`])。元の行で錠を数えるので、前処理で消える冗長な行も錠に数えてしまう (gt2)。ふつうは `=1` (前処理の最後)
    if dualeq() == Some("early") && !submip {
        let t0 = std::time::Instant::now();
        let (k, _) = dual_row_equalities(&p.rows, &mut p_row_lo, &mut p_row_up, &p.cols, &p.cost, &p.is_int, &col_lo, &col_up);
        if verbose {
            eprintln!("MIP: presolve: DUALEQ made {k} rows equations ({:.2}s)", t0.elapsed().as_secs_f64());
        }
    }
    // `ENOMOTO_MIP_DUAL_BOUND2` (試作): 双対の推論による境界の締め付け ([`dual_bound_tightening2`]、整数列も)
    if env_str!("ENOMOTO_MIP_DUAL_BOUND2").is_some() {
        let k = dual_bound_tightening2(&p.rows, &p_row_lo, &p_row_up, &p.cols, &p.cost, &p.is_int, &mut col_lo, &mut col_up);
        if verbose && k > 0 {
            eprintln!("MIP: presolve: tightened {k} column bounds by dual arguments (DUAL_BOUND2)");
        }
    }
    // 元の制約 (境界は丸め済みの MipProblem の値を使う)。行を `LinearExpr` (BTreeMap) に詰め直して範囲制約を 2 本に分けてから
    // `build_a_g` に渡す代わりに、行から直接作る ([`crate::presolve::build_a_g_from_ranged_rows`]、結果はビット単位で同じ)。
    // 行の列番号が狭義の昇順でないなどで作れなければ従来の経路で作る
    // 診断用 (`ENOMOTO_MIP_DEBUG_FASTPACK_CHECK`): 両方の経路で作り、ビット単位で同じかを確かめる
    let fastpack_check = env_str!("ENOMOTO_MIP_DEBUG_FASTPACK_CHECK").is_some();
    // `ENOMOTO_MIP_TREE2_FORCEQ` (2026-11-04 から既定、`=0` で使わない。[`tree2_forceq_rows`]): 0-1 列 1 本の強制等式から `x_j = v0 + d y` の 2 項等式を足す
    let forceq: Vec<(Vec<(usize, f64)>, f64)> = if env_def!("ENOMOTO_MIP_TREE2_FORCEQ", "1").is_some() {
        let t0 = std::time::Instant::now();
        let r = tree2_forceq_rows(&p.rows, &p_row_lo, &p_row_up, &col_lo, &col_up, &p.is_int);
        if verbose {
            eprintln!("MIP: presolve: TREE2_FORCEQ added {} doubleton equalities from forcing rows ({:.2}s)", r.len(), t0.elapsed().as_secs_f64());
        }
        let mut r = r;
        // `ENOMOTO_MIP_FORCEQ_INT` (2026-12-01 から既定、`=0`・`off` で使わない。[`forceq_int_rows`]、analysis/presaigio_20261201)
        if env_def!("ENOMOTO_MIP_FORCEQ_INT", "1").is_some() {
            let t1 = std::time::Instant::now();
            let ri = forceq_int_rows(&p.rows, &p_row_lo, &p_row_up, &col_lo, &col_up, &p.is_int, &r);
            if verbose {
                eprintln!("MIP: presolve: FORCEQ_INT added {} doubleton equalities from forcing rows on a 0-1 column ({:.2}s)", ri.len(), t1.elapsed().as_secs_f64());
            }
            r.extend(ri);
        }
        r
    } else {
        Vec::new()
    };
    let aug_rows: std::borrow::Cow<'_, Vec<Vec<(usize, f64)>>> = if forceq.is_empty() {
        std::borrow::Cow::Borrowed(&p.rows)
    } else {
        let mut r = p.rows.to_vec();
        for (row, rhs) in &forceq {
            r.push(row.clone());
            p_row_lo.push(*rhs);
            p_row_up.push(*rhs);
        }
        std::borrow::Cow::Owned(r)
    };
    let fast = crate::presolve::build_a_g_from_ranged_rows(&col_lo, &col_up, &aug_rows, &p_row_lo, &p_row_up);
    let fast_ok = fast.is_some();
    let (a, b, g, h) = match fast.filter(|_| !fastpack_check) {
        Some(r) => r,
        None => {
            let vars: Vec<VariableData> = (0..n).map(|j| VariableData { vtype: if p.is_int[j] { VarType::Integer } else { VarType::Continuous }, lb: col_lo[j], ub: col_up[j] }).collect();
            let cons = ranged_constraints((0..aug_rows.len()).map(|i| (&aug_rows[i][..], p_row_lo[i], p_row_up[i])), aug_rows.len());
            let r = crate::presolve::build_a_g(&vars, &cons);
            if fastpack_check && fast_ok {
                let f = crate::presolve::build_a_g_from_ranged_rows(&col_lo, &col_up, &aug_rows, &p_row_lo, &p_row_up).unwrap();
                let bits = |v: &[f64]| v.iter().map(|x| x.to_bits()).collect::<Vec<u64>>();
                let mat = |m: &crate::sparse::FaerCsr| (m.nrows(), m.ncols(), crate::sparse::csr_rows(m).into_iter().map(|r| r.into_iter().map(|(j, v)| (j, v.to_bits())).collect::<Vec<_>>()).collect::<Vec<_>>());
                let same = mat(&f.0) == mat(&r.0) && bits(&f.1) == bits(&r.1) && mat(&f.2) == mat(&r.2) && bits(&f.3) == bits(&r.3);
                eprintln!("MIP: presolve: FASTPACK_CHECK {} (rows {}, eq {}, ineq {})", if same { "same" } else { "DIFFERENT" }, p.m, r.0.nrows(), r.2.nrows());
            }
            r
        }
    };
    drop(pt_build);
    let pt_red = pretime::guard("reduce");
    // `ENOMOTO_MIP_TICKFILL` の `p` (既定は切): 縮約の手間 (多めに数えている) を重みの差で直す ([`crate::ticks::pre_win`])
    let pw_red = crate::ticks::pre_win(crate::ticks::PX_REDUCE);
    let mut pre = crate::presolve::run_extended_mip(n, &a, &b, &g, &h, &p.cost, &p.is_int, PROPAGATION_PASSES, PRESOLVE_ROUNDS, ROWSINGLETON_COLSINGLETON_INNER_ROUNDS);
    drop(pw_red);
    drop(pt_red);
    // 縮約の前の行列はもう読まない。この後のプロービングなどの間 (前処理のメモリの山) まで持たない
    drop((a, b, g, h));
    if pre.infeasible {
        return Some(Presolved::Infeasible);
    }
    if pre.unbounded {
        return None;
    }
    // 外側の求解の時間の上限 (壁時計) を過ぎていれば、この縮約は使わずに戻る。`None` は「変化なし」で、呼び手は今の問題をそのまま使う
    // (上の `presolve_stop` と同じ)。この後の係数の締め・行の併合・プロービング・支配を上限の後に回さない
    if overrun::past_limit() {
        overrun::guard();
        return None;
    }
    if !submip {
        prelcg::note_merged(n, &crate::presolve::merged_kept(&pre.postsolve_log));
    }
    let mut rows: Vec<Vec<(usize, f64)>> = Vec::new();
    let mut row_lo = Vec::new();
    let mut row_up = Vec::new();
    // 縮約の結果の行列も、行に写したら (不等式の行は移したら) 返す
    let (pre_a, pre_b) = (std::mem::replace(&mut pre.a, crate::sparse::csr_from_rows(&[], 0)), std::mem::take(&mut pre.b));
    let a_rows = crate::sparse::csr_rows(&pre_a);
    drop(pre_a);
    // 項がすべて消えた行の食い違い (`0 = b`、`0 <= h < 0`)。縮約の回りの中では `foldfixed` が見るが、最後の回りの後の代入 (`freevar`) や
    // 打ち切りの後に残ったものは誰も見ない。黙って捨てると実行不能を見落とすので、この縮約は使わず、縮約する前の問題で解く
    let empty_bad = |v: f64| v > crate::params::presolve::EMPTY_ROW_FEAS_TOL;
    for (i, r) in a_rows.into_iter().enumerate() {
        if r.is_empty() {
            if empty_bad(pre_b[i].abs()) {
                return None;
            }
            continue;
        }
        rows.push(r);
        row_lo.push(pre_b[i]);
        row_up.push(pre_b[i]);
    }
    for (r, rhs) in std::mem::take(&mut pre.real_rows).into_iter().zip(std::mem::take(&mut pre.real_rhs)) {
        if r.is_empty() {
            if empty_bad(-rhs) {
                return None;
            }
            continue;
        }
        rows.push(r);
        row_lo.push(f64::NEG_INFINITY);
        row_up.push(rhs);
    }
    // 前処理 (伝播・行シングルトンなど) が締めた境界でも、幅が許容誤差以下になった列を固定する (係数の強化の前)
    let tiny1 = fix_tiny_width_columns(&rows, &mut row_lo, &mut row_up, &mut pre.lb, &mut pre.ub, &p.is_int, submip, "pre1");
    if verbose && tiny0 + tiny1 > 0 {
        eprintln!("MIP: presolve: fixed {} columns of width within tolerance ({tiny0} before, {tiny1} after the reductions)", tiny0 + tiny1);
    }
    let loosened = crate::presolve::rowerr::relax_bounds(&rows, &mut pre.lb, &mut pre.ub, &col_lo, &col_up, &p.is_int);
    if verbose && loosened > 0 {
        eprintln!("MIP: presolve: ROWERR loosened the bounds of {loosened} columns by their rounding error");
    }
    // 係数の強化 (片側の行の 0-1 列の係数を、整数解を変えずに LP の緩和が締まる値に縮める)
    let pt_coef = pretime::guard("coef_merge");
    if env_str!("ENOMOTO_MIP_NO_COEF_TIGHTEN").is_none() {
        let is_int_now: Vec<bool> = p.is_int.clone();
        // `ENOMOTO_MIP_TICKFILL` の `p` (既定は切): 係数の強化で見る非零の数
        crate::ticks::pre_add(crate::ticks::PX_COEF, rows.iter().map(|r| r.len() as u64).sum());
        COEF_TIGHTEN_SKIPPED.with(|c| c.set(0));
        let tightened = tighten_coefficients(&mut rows, &mut row_lo, &mut row_up, &pre.lb, &pre.ub, &is_int_now, env_str!("ENOMOTO_MIP_COEF_TIGHTEN_GENERAL").is_some());
        let skipped = COEF_TIGHTEN_SKIPPED.with(|c| c.get());
        // 試作 `ENOMOTO_MIP_CLQUNIT` の `a`
        if clqunit('a') {
            let k = unit_integer_rows(&mut rows, &mut row_lo, &mut row_up, &pre.lb, &pre.ub, &is_int_now);
            if verbose && k > 0 {
                eprintln!("MIP: presolve: CLQUNIT a: scaled {k} integer rows of one coefficient size to ±1");
            }
        }
        let normalized = normalize_integer_rows(&mut rows, &mut row_lo, &mut row_up, &pre.lb, &pre.ub, &is_int_now);
        if verbose && (tightened > 0 || normalized > 0 || skipped > 0) {
            eprintln!("MIP: presolve: tightened {tightened} coefficients (skipped {skipped} in rows redundant within tolerance), normalized {normalized} integer rows");
        }
    }
    // `ENOMOTO_MIP_VBLIFT` ([`vblift`]、2026-12-14 に `lmg` を既定に、`=0`・`off` で切): 0-1 の `x ≤ y` の行を使って片側の行から y の項を落とし、変数の下限の行をクリークでまとめる
    if vblift::on() && !submip {
        // `g`: 書き換えの前の行を控え、まとめが無ければ全部、あれば `m` に使われなかった `l` の書き換えを元に戻す
        let gate = vblift::has('g');
        let snap = gate.then(|| (rows.clone(), row_lo.clone(), row_up.clone()));
        if vblift::has('l') {
            let (r, t, v) = vblift::lift(&mut rows, &mut row_lo, &mut row_up, &pre.lb, &pre.ub, &p.is_int);
            if verbose {
                eprintln!("MIP: presolve: VBLIFT l: dropped {t} terms in {r} rows using {v} implications x <= y");
            }
        }
        let mut used = vec![false; rows.len()];
        let mut merged = 0usize;
        if vblift::has('m') {
            let (m, c, u) = vblift::merge(&mut rows, &mut row_lo, &mut row_up, &pre.lb, &pre.ub, &p.is_int);
            used = u;
            merged = m;
            if verbose {
                eprintln!("MIP: presolve: VBLIFT m: merged variable lower bound rows into {m} rows ({c} rows emptied)");
            }
        }
        if let Some((r0, lo0, up0)) = snap {
            let mut reverted = 0usize;
            for i in 0..rows.len() {
                if (merged == 0 || !used[i]) && (rows[i] != r0[i] || row_lo[i] != lo0[i] || row_up[i] != up0[i]) {
                    rows[i] = r0[i].clone();
                    row_lo[i] = lo0[i];
                    row_up[i] = up0[i];
                    reverted += 1;
                }
            }
            if verbose {
                eprintln!("MIP: presolve: VBLIFT g: reverted {reverted} rows (merged rows {merged})");
            }
        }
    }
    // 係数が定数倍の関係にある行をまとめる (上限側と下限側の組は範囲制約 1 本に、同じ向きはきつい方に)。
    // 前処理は範囲制約を 2 本の不等式で表すので、そのままだと LP の行が倍になる
    let eq0 = (0..rows.len()).filter(|&i| row_lo[i] == row_up[i]).count();
    let merged = if env_str!("ENOMOTO_MIP_NO_ROW_MERGE").is_none() { merge_parallel_rows(&mut rows, &mut row_lo, &mut row_up) } else { 0 };
    // 行をまとめて新しくできた等式 (`x - y <= 0` と `x - y >= 0` から `x = y` など) の数
    let new_eq = (0..rows.len()).filter(|&i| row_lo[i] == row_up[i]).count().saturating_sub(eq0);
    drop(pt_coef);

    if verbose && merged > 0 {
        eprintln!("MIP: presolve: merged {merged} parallel rows ({new_eq} new equations)");
    }
    // `ENOMOTO_MIP_SPARSIFY`: 等式の倍数を引いて行を疎にする ([`sparsify_rows`])。書き換えたら前処理をかけ直す (下の
    // MERGE_REPRESOLVE と同じ形。疎になった行が冗長・強制になったり、列が支配されたりする)
    let sparsified = if env_str!("ENOMOTO_MIP_SPARSIFY").is_some() && !submip && !SPARSIFY_REPRESOLVING.with(|f| f.get()) {
        let k = if env_str!("ENOMOTO_MIP_SPARSIFY").is_some_and(|v| v == "highs") {
            sparsify_rows_highs(&mut rows, &mut row_lo, &mut row_up, &p.is_int, &pre.lb, &pre.ub, n, None, None)
        } else {
            sparsify_rows(&mut rows, &mut row_lo, &mut row_up, &p.is_int, n)
        };
        if verbose {
            eprintln!("MIP: presolve: sparsified {k} rows");
        }
        k
    } else {
        0
    };
    let fixed = (0..n).filter(|&j| pre.lb[j] == pre.ub[j]).count();
    if !submip && dyncount::on() {
        let nnz1: usize = rows.iter().map(|r| r.len()).sum();
        let free0 = (0..n).filter(|&j| p.col_lo[j] < p.col_up[j]).count();
        dyncount::inc_main(dyncount::PRE_MIP_CALLS);
        dyncount::add_main(dyncount::PRE_ROWS_DEL, p.m.saturating_sub(rows.len()) as u64);
        dyncount::add_main(dyncount::PRE_COLS_DEL, free0.saturating_sub(n - fixed) as u64);
        dyncount::add_main(dyncount::PRE_NNZ_DEL, p.nnz.saturating_sub(nnz1) as u64);
        dyncount::add_main(dyncount::PRE_US, dc_t0.elapsed().as_micros() as u64);
    }
    if verbose {
        let nnz0 = p.nnz;
        let nnz1: usize = rows.iter().map(|r| r.len()).sum();
        let par = |int: bool| pre.postsolve_log.iter().filter(|s| matches!(s, crate::presolve::PostsolveStep::ParallelCol(c) if p.is_int[c.var] == int)).count();
        eprintln!(
            "MIP: presolve: rows {} -> {}, free columns {} -> {}, nonzeros {nnz0} -> {nnz1}, postsolve steps {} (parallel columns merged: {} integer, {} continuous)",
            p.m,
            rows.len(),
            (0..n).filter(|&j| p.col_lo[j] < p.col_up[j]).count(),
            n - fixed,
            pre.postsolve_log.len(),
            par(true),
            par(false)
        );
    }
    // 代入消去で目的関数に生じた定数を offset に入れる (後処理は縮約後の点について
    // アフィンなので、任意の 1 点で元の目的値との差を測ればよい)。定数が抜けていると
    // 相対ギャップによる終了判定や目的値の刻みによる打ち切りが誤ったスケールで働く。
    // 測る点は実行可能とは限らないので、値を境界へ丸めない後処理 (`apply_affine`) で戻す
    let x_red: Vec<f64> = (0..n).map(|j| 0.0f64.clamp(pre.lb[j].min(pre.ub[j]), pre.ub[j].max(pre.lb[j]))).collect();
    let mut x_orig = x_red.clone();
    for step in pre.postsolve_log.iter().rev() {
        step.apply_affine(&mut x_orig);
    }
    let x_orig = crate::presolve::scaling::unscale_x(&pre.scaling, &x_orig);
    let shift = p.objective(&x_orig) - (pre.c.iter().zip(&x_red).map(|(c, x)| c * x).sum::<f64>() + p.offset);
    let offset = if shift.is_finite() { p.offset + shift } else { p.offset };
    let mut prob = MipProblem::from_rows(pre.lb.clone(), pre.ub.clone(), pre.c.clone(), offset, p.sense_sign, p.is_int.clone(), rows, row_lo, row_up);
    // 試作 `ENOMOTO_MIP_MEMGUARD_PRE` の `s` ([`crate::memguard::set_copy`]): 外側の求解の前処理の後で、写し 1 つの見積りを前処理の後の問題の
    // 大きさに置き直す (写しを作る並列はどれも前処理の後の問題を写すので、木の従のスレッドのために取っておく分もその大きさで数える)
    if !submip {
        crate::memguard::set_copy(prob.m, prob.n, prob.nnz);
    }
    // 診断 `ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED=接頭辞` (振る舞いは変えない): 前処理の後の問題を `接頭辞_番号.mps` に書く (サブ MIP は除く)
    if let Some(f) = env_str!("ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED").filter(|_| !submip) {
        static CNT: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);
        let id = format!("{f}_{}.mps", CNT.fetch_add(1, std::sync::atomic::Ordering::Relaxed));
        dump_mps(&prob, &id);
        eprintln!("MIP: presolve: dumped the presolved problem to {id} (offset {})", prob.offset);
    }
    // `ENOMOTO_MIP_KEEP_IMPLICATIONS`: 元の問題が持っていた含意 (サブ MIP なら親のプロービングの結果) を引き継ぐ。前処理は
    // 列の番号を変えないので、両端が前処理後も尺度 1 の 0-1 列のままの組だけ残す (HiGHS もサブ MIP に含意とクリーク表を渡す)
    let keep_impl = env_str!("ENOMOTO_MIP_KEEP_IMPLICATIONS").is_some();
    if keep_impl && !p.conflict_edges.is_empty() {
        let bin = |j: usize| prob.is_int[j] && prob.col_lo[j] == 0.0 && prob.col_up[j] == 1.0 && pre.scaling.d.get(j).is_none_or(|&d| d == 1.0);
        prob.conflict_edges = p.conflict_edges.iter().copied().filter(|&(a, b)| bin((a / 2) as usize) && bin((b / 2) as usize)).collect();
    }
    // 試作 `ENOMOTO_MIP_IMPLKEEP` の `k` ([`prelcg::implkeep`]): 片側の含意 (x_j = v なら x_k の境界) も引き継ぐ。縮約した問題の解は、値を写し直した
    // 元の解に戻るので、写しで値の変わらない列 (後処理の段が触れず、尺度 1) どうしの含意はそのまま正しい。平行列の併合で残した列は和の意味に変わるので除く
    if prelcg::implkeep('k') && !p.implied_bounds.is_empty() {
        let mut same: Vec<bool> = (0..prob.n).map(|j| prob.col_lo[j] < prob.col_up[j] && pre.scaling.d.get(j).is_none_or(|&d| d == 1.0)).collect();
        for j in pre.postsolve_log.iter().flat_map(|s| s.cols()) {
            same[j] = false;
        }
        let bin = |j: usize| prob.is_int[j] && prob.col_lo[j] == 0.0 && prob.col_up[j] == 1.0;
        prob.implied_bounds = p.implied_bounds.iter().copied().filter(|&(j, _, k, _, _)| same[j as usize] && same[k as usize] && bin(j as usize)).collect();
        if verbose {
            eprintln!("MIP: presolve: IMPLKEEP k: {} of {} implied bounds kept", prob.implied_bounds.len(), p.implied_bounds.len());
        }
    }
    // 行をまとめた後のかけ直し (既定で使う。`ENOMOTO_MIP_NO_MERGE_REPRESOLVE` で使わない): 行をまとめて等式ができたら、前処理をもう一度かける (1 回だけ)。前処理の中では向きの逆の
    // 不等式の組は等式として見えないので、`x = y`・`x + y = 1` の代入 (二項等式の消去) がされずに残る。physiciansched6-2 は
    // こうしてできた 0-1 列どうしの `x - y = 0` が 3482 本、`x + y = 1` が 46 本残り (HiGHS の前処理後は等式 283 本)、
    // Feasibility Jump が解を見つけられない。後処理は内側の手順の後に外側の手順を並べる (LP による固定と同じ)
    let merge_rp = new_eq > 0 && env_str!("ENOMOTO_MIP_NO_MERGE_REPRESOLVE").is_none() && !MERGE_REPRESOLVING.with(|f| f.get());
    if merge_rp || sparsified > 0 {
        // 疎化のかけ直しの中では疎化しない (1 回だけ)
        let (was_m, was_s) = (MERGE_REPRESOLVING.with(|f| f.get()), SPARSIFY_REPRESOLVING.with(|f| f.get()));
        MERGE_REPRESOLVING.with(|f| f.set(was_m || merge_rp));
        SPARSIFY_REPRESOLVING.with(|f| f.set(was_s || sparsified > 0));
        let r = presolve_mip(&prob, verbose, submip, lp_probe_secs);
        MERGE_REPRESOLVING.with(|f| f.set(was_m));
        SPARSIFY_REPRESOLVING.with(|f| f.set(was_s));
        match r {
            Some(Presolved::Infeasible) => return Some(Presolved::Infeasible),
            Some(Presolved::Reduced { prob: prob2, postsolve: post2, scaling: sc2 }) if sc2.d.iter().chain(&pre.scaling.d).all(|&d| d == 1.0) => {
                let mut postsolve = pre.postsolve_log;
                postsolve.extend(post2);
                return Some(Presolved::Reduced { prob: prob2, postsolve, scaling: pre.scaling });
            }
            // 何も減らない (または尺度が掛かった): このまま続ける
            _ => {}
        }
    }
    // `ENOMOTO_MIP_TIGHTEN_VUBS` (試作、既定では使わない): VUB の行の連続列の境界を LP で締め ([`tighten_vubs`])、締めたら
    // 前処理をかけ直す (係数の強化が `x <= M y` の `M` を締めた境界まで縮める)。根の問題で 1 回だけ (再スタートでは使わない)
    if lp_probe_secs.is_some() && !submip && env_str!("ENOMOTO_MIP_TIGHTEN_VUBS").is_some() && !VUBS_ACTIVE.with(|f| f.get()) && !RESTART_PRESOLVE.with(|f| f.get()) {
        match tighten_vubs(&mut prob, verbose) {
            None => return Some(Presolved::Infeasible),
            Some(k) if k > 0 => {
                let mut postsolve = pre.postsolve_log;
                VUBS_ACTIVE.with(|f| f.set(true));
                let r = presolve_mip_depth(&prob, verbose, submip, lp_probe_secs, depth);
                VUBS_ACTIVE.with(|f| f.set(false));
                return match r {
                    Some(Presolved::Infeasible) => Some(Presolved::Infeasible),
                    Some(Presolved::Reduced { prob: prob2, postsolve: post2, scaling: sc2 }) => {
                        debug_assert!(sc2.d.iter().chain(&pre.scaling.d).all(|&d| d == 1.0));
                        postsolve.extend(post2);
                        Some(Presolved::Reduced { prob: prob2, postsolve, scaling: pre.scaling })
                    }
                    None => Some(Presolved::Reduced { prob, postsolve, scaling: pre.scaling }),
                };
            }
            Some(_) => {}
        }
    }
    // 早めのプロービングとかけ直し (既定で使う。`ENOMOTO_MIP_NO_PROBE_EARLY_REPRESOLVE` で使わない。以前の試作名は
    // `ENOMOTO_MIP_PROBE_EARLY_REPRESOLVE`): LP による固定の前に、少しだけプロービングし ([`quick_probe_fixings`])、
    // 列の多くが固定されたらその境界で前処理をかけ直す (LP による固定・プロービングは小さくなった問題で行う)。
    // 手元 16 スレッド・60 秒: neos8 16.2 -> 6.6 秒、drayage-100-23 5.9 -> 3.0 秒 (analysis/eprostop_16t_20261028.md)
    // `ENOMOTO_MIP_CLQACT` (試作): 最初の前処理の後、プロービング・LP による固定の前に、行の活動量のクリーク分割で係数と境界を締める
    // ([`clqact_tighten`])。LP による固定の後にかけると、その LP の基底を根で使えなくなる (uccase9 で根の LP が 130 → 16462 反復)
    if clqact_on() && lp_probe_secs.is_some() && !submip && depth == 0 && !RESTART_PRESOLVE.with(|f| f.get()) && !QUICK_PROBE_ACTIVE.with(|f| f.get()) {
        clqact_tighten(&mut prob, verbose);
    }
    // 試作 `ENOMOTO_MIP_GRPACT` ([`grpact`]): 同じ所で、列ごとの締めが済んだ後の問題に組ごとの活動量をかける (行の並びを変えるので、LP による固定の前)
    if grpact::on(true) && lp_probe_secs.is_some() && !submip && depth == 0 && !RESTART_PRESOLVE.with(|f| f.get()) && !QUICK_PROBE_ACTIVE.with(|f| f.get()) {
        match grpact::apply(&prob, true) {
            Err(()) => return Some(Presolved::Infeasible),
            Ok(Some(q)) => prob = q,
            Ok(None) => {}
        }
    }
    if env_str!("ENOMOTO_MIP_DEBUG_INTCENSUS").is_some() && lp_probe_secs.is_some() && !submip && depth == 0 && !RESTART_PRESOLVE.with(|f| f.get()) && !QUICK_PROBE_ACTIVE.with(|f| f.get()) {
        int_census(&prob, &prob.col_lo, &prob.col_up, None, "a_presolve");
    }
    if (lp_probe_secs.is_some() || LIGHT_PROBE.with(|f| f.get())) && !submip && env_str!("ENOMOTO_MIP_NO_PROBE_EARLY_REPRESOLVE").is_none() && !QUICK_PROBE_ACTIVE.with(|f| f.get()) {
        match pre_staged("quick_probe", &mut prob, |q| quick_probe_fixings(q, verbose, submip)) {
            None => return Some(Presolved::Infeasible),
            Some(k) if k > 0 => {
                let mut postsolve = pre.postsolve_log;
                QUICK_PROBE_ACTIVE.with(|f| f.set(true));
                let r = presolve_mip_depth(&prob, verbose, submip, lp_probe_secs, depth);
                QUICK_PROBE_ACTIVE.with(|f| f.set(false));
                return match r {
                    Some(Presolved::Infeasible) => Some(Presolved::Infeasible),
                    Some(Presolved::Reduced { prob: prob2, postsolve: post2, scaling: sc2 }) => {
                        debug_assert!(sc2.d.iter().chain(&pre.scaling.d).all(|&d| d == 1.0));
                        postsolve.extend(post2);
                        Some(Presolved::Reduced { prob: prob2, postsolve, scaling: pre.scaling })
                    }
                    // かけ直しが何も減らさない: 固定した境界を持つ問題をそのまま使う
                    None => Some(Presolved::Reduced { prob, postsolve, scaling: pre.scaling }),
                };
            }
            Some(_) => {}
        }
    }
    // `ENOMOTO_MIP_INTPROBE` の `a` ([`intprobe::pre`]、既定で入): 一般の整数列の試し固定。締めた境界は後の LCG・プロービングが使う
    if !submip && !PRESOLVE_IN_SUBMIP.with(|f| f.get()) && pre_staged("intprobe", &mut prob, |q| intprobe::pre(q, verbose)).is_none() {
        return Some(Presolved::Infeasible);
    }
    // 試作 `ENOMOTO_MIP_PRECHAIN` ([`prechain::start`]): 軽い縮約 (行をまとめた後のかけ直し・早めのプロービングとかけ直しを含む) の後、
    // LP による固定・プロービングなどの重い前処理の前に、FJ・Local-MIP のスレッドを立てる (最初の求解で 1 回だけ)。`p` なら並列の
    // プロービングと分け合う。立てた後にかけ直しの前処理がここを通ったら、縮んだ問題に乗り換えさせる ([`prechain::refresh`])
    // サブ MIP の前処理では呼ばない (根の後も連鎖が生きている `r`・`R` で、主のスレッドで解くサブ MIP の前処理がサブ MIP の問題を
    // 渡して連鎖を乗り換えさせていた。analysis/restchain_20261111.md)
    if !submip && prechain::on() && !PRESOLVE_IN_SUBMIP.with(|f| f.get()) && !LIGHT_PROBE.with(|f| f.get()) {
        if prechain::start(&prob).is_none() {
            prechain::refresh(&prob);
        }
    }
    // LP による固定は含意を集めるプロービングの前に行う (固定をプロービングの伝播に使い、固定した列の含意を作らない)。
    // 固定したら前処理をもう一度かける (固定した列と、それで冗長になった行を消し、縮約を続ける。プロービングもそちらで行う)。
    // 前処理は列の番号を保ち、整数最適化では列の尺度をかけない (d = 1) ので、後処理は内側の手順の後に外側の手順を並べればよい
    if lp_probe_secs.is_some() && !submip && heuristics::fj_feas_extend(&prob) {
        if let Some((threads, cap)) = FEAS_FJ_EARLY.with(|c| c.take()) {
            pretime::mark("fj_early_start");
            let pt_fj = pretime::guard("fj_early");
            let t_dc = std::time::Instant::now();
            // 試作 `ENOMOTO_MIP_HEURBAL` の `4e`: ここまでの証明の側 (前処理) の手間までにする
            let _bal = heurbal::Outside::enter(heurbal::Kind::Fj, heurbal::left(heurbal::Kind::Fj).filter(|_| heurbal::early_on()));
            let r = if feas_fj_early_lmip() { feas_fj_lmip_early(&prob, threads, cap, verbose) } else { feas_fj_early(&prob, threads, cap, verbose) };
            drop(pt_fj);
            crate::mip::dyncount_pre::rec(crate::mip::dyncount_pre::K::FEAS_FJ_EARLY, r.is_none(), r.is_none() || t_dc.elapsed().as_secs_f64() >= 0.5 * cap, r.is_none(), r.is_none());
            pretime::mark("fj_early_end");
            if let Some(x) = r {
                FEAS_FJ_SOL.with(|s| *s.borrow_mut() = Some(x));
                return Some(Presolved::Reduced { prob, postsolve: pre.postsolve_log, scaling: pre.scaling });
            }
        }
    }
    // `ENOMOTO_MIP_VBCLQ` の `e` (既定、`=0` で使わない。[`presolve_vbclq_e`]、analysis/scipgate_20261120): LP による固定の前に、暫定解の値を上限にした
    // pseudoobj の固定をかける。固定したら前処理をかけ直し (固定した列と冗長になった行を消す)、その問題で LP による固定を回す
    // 診断 `R` (値 `eR`): 前処理の中では回さず、根の LP の前の道 (前処理で回らなかった求解の道) だけで回す (fuzz でその道を確かめる)
    // `ENOMOTO_MIP_VBCLQ_E_ONCE` ([`vbclq_e_once`]): 同じ求解の前処理で一度回して解なしだったら、かけ直し (PRELCG の回が境界を締めた後など) では回さない
    let e_skip = vbclq_e_once() && VBCLQ_E_NONE.with(|f| f.get());
    if e_skip && verbose && lp_probe_secs.is_some() && !submip {
        eprintln!("MIP: VBCLQ e: skipped in the repeated presolve (no solution in the earlier run of this solve, VBCLQ_E_ONCE)");
    }
    if lp_probe_secs.is_some() && !submip && !e_skip && !VBCLQ_E_ACTIVE.with(|f| f.get()) && solver::vbclq().is_some_and(|v| v.contains('e') && !v.contains('R')) {
        // 固定の前の問題を取っておく: 固定の後のかけ直しが実行不能と言ったら、それは信じずに (VB01 の解は許容誤差 1e-6 の内で実行可能で、
        // 厳密な最適より良い値のことがある。その値を上限にした固定で厳密に実行可能な点が全て消える: fuzz_tiny の種 64・362)、
        // 固定の前の問題で続ける (VB01 の解は開始解としてそのまま渡す)
        let saved = prob.clone();
        let k = presolve_vbclq_e(&mut prob, verbose, lp_probe_secs.unwrap_or(10.0));
        VBCLQ_E_RAN.with(|f| f.set(true));
        if k == usize::MAX {
            // 最適と証明済み: 早い FJ の解と同じく、前処理の残り・クリーク行の拡張・対称性・木を飛ばす
            return Some(Presolved::Reduced { prob, postsolve: pre.postsolve_log, scaling: pre.scaling });
        }
        if k > 0 {
            VBCLQ_E_ACTIVE.with(|f| f.set(true));
            let r = presolve_mip_depth(&prob, verbose, submip, lp_probe_secs, depth);
            VBCLQ_E_ACTIVE.with(|f| f.set(false));
            match r {
                Some(Presolved::Infeasible) => {
                    if verbose {
                        eprintln!("MIP: VBCLQ e: the presolve after the fixings says infeasible; the fixings are dropped");
                    }
                    prob = saved;
                }
                Some(Presolved::Reduced { prob: prob2, postsolve: post2, scaling: sc2 }) => {
                    debug_assert!(sc2.d.iter().chain(&pre.scaling.d).all(|&d| d == 1.0));
                    let mut postsolve = pre.postsolve_log;
                    postsolve.extend(post2);
                    return Some(Presolved::Reduced { prob: prob2, postsolve, scaling: pre.scaling });
                }
                None => return Some(Presolved::Reduced { prob, postsolve: pre.postsolve_log, scaling: pre.scaling }),
            }
        }
    }
    // `ENOMOTO_MIP_VALLINK` の `e` (既定で入。[`vallink`]): 縮約の後の行を値ごとの行に書き換え、前処理をかけ直す (書き換えた行はもう当てはまらない)
    if !submip && !PRESOLVE_IN_SUBMIP.with(|f| f.get()) && vallink::has('e') && !vallink::in_nested() {
        if let Some(q) = vallink::run(&prob, verbose, "e") {
            prob = q;
            match vallink::nested(|| presolve_mip_depth(&prob, verbose, submip, lp_probe_secs, depth)) {
                Some(Presolved::Infeasible) => return Some(Presolved::Infeasible),
                Some(Presolved::Reduced { prob: prob2, postsolve: post2, scaling: sc2 }) => {
                    debug_assert!(sc2.d.iter().chain(&pre.scaling.d).all(|&d| d == 1.0));
                    let mut postsolve = pre.postsolve_log;
                    postsolve.extend(post2);
                    return Some(Presolved::Reduced { prob: prob2, postsolve, scaling: pre.scaling });
                }
                None => {}
            }
        }
    }
    // 試作 `ENOMOTO_MIP_DUALAGG` (既定は切、[`dualagg`]): 双対の集約の一般形で等式・固定を足し、前処理をかけ直す (1 回だけ)
    if dualagg::on() && !submip && !PRESOLVE_IN_SUBMIP.with(|f| f.get()) && !sumcut::lossless() && dualagg::run(&mut prob, verbose) > 0 {
        match dualagg::nested(|| presolve_mip_depth(&prob, verbose, submip, lp_probe_secs, depth)) {
            Some(Presolved::Infeasible) => return Some(Presolved::Infeasible),
            Some(Presolved::Reduced { prob: prob2, postsolve: post2, scaling: sc2 }) => {
                debug_assert!(sc2.d.iter().chain(&pre.scaling.d).all(|&d| d == 1.0));
                let mut postsolve = pre.postsolve_log;
                postsolve.extend(post2);
                return Some(Presolved::Reduced { prob: prob2, postsolve, scaling: pre.scaling });
            }
            None => {}
        }
    }
    // `ENOMOTO_MIP_PAIRROW` (既定で入、[`pairrow`]): 連続列の部分が同じ行の引き算で出る同値・固定を足し、前処理をかけ直す (1 回だけ)。
    // 衝突の組は `conflict_edges` に足す (かけ直した前処理は組を捨てるが、またここを通って作り直す)
    if !submip && !PRESOLVE_IN_SUBMIP.with(|f| f.get()) {
        match pairrow::run(&mut prob, verbose) {
            pairrow::Out::Infeasible => return Some(Presolved::Infeasible),
            pairrow::Out::Changed => match pairrow::nested(|| presolve_mip_depth(&prob, verbose, submip, lp_probe_secs, depth)) {
                Some(Presolved::Infeasible) => return Some(Presolved::Infeasible),
                Some(Presolved::Reduced { prob: prob2, postsolve: post2, scaling: sc2 }) => {
                    debug_assert!(sc2.d.iter().chain(&pre.scaling.d).all(|&d| d == 1.0));
                    let mut postsolve = pre.postsolve_log;
                    postsolve.extend(post2);
                    return Some(Presolved::Reduced { prob: prob2, postsolve, scaling: pre.scaling });
                }
                None => {}
            },
            pairrow::Out::Same => {}
        }
    }
    // 試作 `ENOMOTO_MIP_PRELCG` ([`prelcg::round`]): LP による固定・プロービングの前の回の区切りで全体の LCG を回す。境界を締めたか
    // 同値の等式を足したら、前処理をかけ直す (かけ直しもここを通り、成果があった間は次の回を回す)
    if !submip && !PRESOLVE_IN_SUBMIP.with(|f| f.get()) {
        match prelcg::round(&mut prob, verbose) {
            prelcg::Round::Infeasible => return searched_infeasible(submip),
            prelcg::Round::Changed => match presolve_mip_depth(&prob, verbose, submip, lp_probe_secs, depth) {
                Some(Presolved::Infeasible) => return Some(Presolved::Infeasible),
                Some(Presolved::Reduced { prob: prob2, postsolve: post2, scaling: sc2 }) => {
                    debug_assert!(sc2.d.iter().chain(&pre.scaling.d).all(|&d| d == 1.0));
                    let mut postsolve = pre.postsolve_log;
                    postsolve.extend(post2);
                    return Some(Presolved::Reduced { prob: prob2, postsolve, scaling: pre.scaling });
                }
                // かけ直しが始まらなかった (期限): 締めた問題のまま、この回の残り (LP による固定・プロービング) へ進む
                None => {}
            },
            prelcg::Round::Same => {}
        }
    }
    // 試作 `ENOMOTO_MIP_DFPROBE` ([`dfprobe`]、既定は切): probing の部分問題の中の双対の固定から 0-1 列の同値を見つけて等式の行で足す。
    // 足したら前処理をかけ直し、2 列の等式の置き換えで同値の列を消す (PRELCG の同値の等式と同じ形)。かけ直しの中では回さない (1 回の前処理で 1 度)
    if dfprobe::on() && !submip && !PRESOLVE_IN_SUBMIP.with(|f| f.get()) && !dfprobe::in_redo() {
        if dfprobe::run(&mut prob, verbose) > 0 {
            let _g = dfprobe::RedoGuard::new();
            match presolve_mip_depth(&prob, verbose, submip, lp_probe_secs, depth) {
                Some(Presolved::Infeasible) => return Some(Presolved::Infeasible),
                Some(Presolved::Reduced { prob: prob2, postsolve: post2, scaling: sc2 }) => {
                    debug_assert!(sc2.d.iter().chain(&pre.scaling.d).all(|&d| d == 1.0));
                    let mut postsolve = pre.postsolve_log;
                    postsolve.extend(post2);
                    return Some(Presolved::Reduced { prob: prob2, postsolve, scaling: pre.scaling });
                }
                // かけ直しが始まらなかった (期限): 行を足した問題のまま進む
                None => {}
            }
        }
    }
    // 前処理の LP による固定 (`lp_probe`) は 2026-12-24 に消した (既定の `ENOMOTO_MIP_ROOTLPP` の `x` が飛ばしていて通らなかった。
    // analysis/removeA_20261224)。根の後の LP プロービングに任せる ([`solver::rootlpp`])。飛ばしたことを次の PRELCG の回に知らせる
    // (その回の長さを経過の手間で決めない、[`prelcg::note_lpprobe_skipped`])
    if lp_probe_secs.is_some() {
        prelcg::note_lpprobe_skipped();
    }
    // 試作 `ENOMOTO_MIP_PRELCG` ([`prelcg::round`]、補足 3 の (3)): LP による固定の後の区切りで、同じ探索役の続きを回す (LP の解を phase にし、
    // LP による固定・被約費用の固定を取り込む)。境界を締めたか同値の等式を足したら前処理をかけ直す (LP による固定はもうしない)
    if lp_probe_secs.is_some() && !submip && !PRESOLVE_IN_SUBMIP.with(|f| f.get()) && !prelcg::has('l') {
        match prelcg::round(&mut prob, verbose) {
            prelcg::Round::Infeasible => return searched_infeasible(submip),
            prelcg::Round::Changed => match presolve_mip_depth(&prob, verbose, submip, None, depth) {
                Some(Presolved::Infeasible) => return Some(Presolved::Infeasible),
                Some(Presolved::Reduced { prob: prob2, postsolve: post2, scaling: sc2 }) => {
                    debug_assert!(sc2.d.iter().chain(&pre.scaling.d).all(|&d| d == 1.0));
                    let mut postsolve = pre.postsolve_log;
                    postsolve.extend(post2);
                    return Some(Presolved::Reduced { prob: prob2, postsolve, scaling: pre.scaling });
                }
                None => {}
            },
            prelcg::Round::Same => {}
        }
    }
    // 試作 `ENOMOTO_MIP_PRR_PRECHECK` (既定では使わない、analysis/slow2_20261117): プロービングの後のかけ直しの前処理で、
    // プロービングの前の時点で行が捨てる割合ほど減っていなければ、ここで返す (呼び手 [`represolve_after_probe`] は行の減り方を見て
    // 結果を捨てる)。mzzv42z ではかけ直しが 10460 -> 10039 -> 10006 行 (4%) で捨てられ、中の 2 回のプロービングに 10.7 秒使っていた
    if let Some((d, m_in, frac)) = PRR_PRECHECK.with(|c| c.get()) {
        if d == depth && (m_in as f64 - prob.m as f64) < frac * m_in as f64 {
            if verbose {
                eprintln!("MIP: presolve again after probing: rows {m_in} -> {} before probing (less than {:.0}% fewer), probing skipped (ENOMOTO_MIP_PRR_PRECHECK)", prob.m, 100.0 * frac);
            }
            return Some(Presolved::Reduced { prob, postsolve: pre.postsolve_log, scaling: pre.scaling });
        }
    }
    // `ENOMOTO_MIP_DOMCOL_NOPROBE2` (2026-11-18 から既定、`=0` で止める): `ENOMOTO_MIP_DOMCOL` の固定の後のかけ直しではプロービングをしない。プロービングは
    // 固定の前に済んでいて、air03 では 2297 列の固定の後のかけ直しで 2.8 秒のプロービングをやり直し (固定 0)、4.5 → 6.8 秒になっていた
    let skip_probe2 = (DOMCOL_REPRESOLVING.with(|f| f.get()) && env_def!("ENOMOTO_MIP_DOMCOL_NOPROBE2", "1").is_some()) || EQUIV_NOPROBE.with(|f| f.get());
    if env_str!("ENOMOTO_MIP_NO_PROBING").is_none() && !skip_probe2 {
        match pre_staged("probe", &mut prob, |q| probe(q, verbose, submip)) {
            Some(false) => return searched_infeasible(submip),
            Some(true) => return represolve_after_probe(prob, pre.postsolve_log, pre.scaling, verbose, submip, depth),
            _ => {}
        }
    }
    // `ENOMOTO_MIP_DOMCOL` (2026-11-18 から既定、`=0` で止める。docs/improvement_history.md): 支配される 0-1 列を固定し ([`dominated_binary_fixings`])、前処理をかけ直す (LP による固定と同じ形、1 回だけ)
    // `ENOMOTO_MIP_PREMARG` の `d` ([`premarg`]): 前の回の固定が 0 で、その後は列の範囲が狭まっただけなら回さない
    let pm_dom = premarg('d') && !RESTART_PRESOLVE.with(|f| f.get());
    let dom_skip = pm_dom && PREMARG_DOM.with(|c| c.borrow().as_ref().is_some_and(|(n, cost, ii, lo, up)| premarg_restricts(*n, Some(cost), ii, lo, up, &prob)));
    if dom_skip && verbose {
        eprintln!("MIP: presolve: dominated binary fixings skipped (PREMARG d: the last one fixed nothing and only rows and narrower bounds changed since)");
    }
    // 外側の求解の時間の上限 (壁時計) を過ぎていれば探さない (uc720-7-4-4-8 で 1.5 秒かかる)
    if domcol_on() && !submip && !DOMCOL_REPRESOLVING.with(|f| f.get()) && !dom_skip && !overrun::past_limit() {
        let t0 = std::time::Instant::now();
        let mut fix = dominated_binary_fixings(&prob);
        if verbose {
            eprintln!("MIP: presolve: {} dominated binaries fixed ({:.2}s)", fix.len(), t0.elapsed().as_secs_f64());
        }
        // DOMCOL の固定は、支配する列との費用の差を持たないので、安全側で全部を同点として数える
        knowscope::dom_fix(0, prob.n, &fix, |_| true);
        // Dom-1 の備え ([`knowscope::domsym_filter`]、`ENOMOTO_MIP_DOMSYM`): 再スタートの前処理では、動的な orbitope の列に当てない
        // (支配する列との費用の差を持たないので、全部を同点として扱う。README 8 節)
        knowscope::domsym_filter(0, &mut fix, |_| true);
        domcol_net_filter(&prob, &mut fix, verbose);
        symkeep::note_dom(0, prob.n, &fix, |_| true);
        symkeep::filter_dom(prob.n, &mut fix);
        // 診断 `ENOMOTO_MIP_DIAG_COSTSHIFT` (analysis/slowm_20261119 §14、振る舞いは変えない): 等式でずらした費用 c' = c − λᵀA_E で固定が増えるか数える
        if env_str!("ENOMOTO_MIP_DIAG_COSTSHIFT").is_some() {
            diag_costshift(&prob, fix.len());
        }
        // `ENOMOTO_T_MIP_DOMCOL_MIN_FRAC` (2026-11-18 から既定 0.1、`=0` で使わない): 固定が自由な列のこの割合に満たなければ固定を捨てる。drev の P
        // (analysis/vsscip_slow_20261118/tree2/README.md 4 節) で遅くなった nw04 (3440 / 87482 列 = 3.9%、2.35 倍)・nu25-pr12 (3.6%、1.58 倍)・
        // fiber (2.4%、1.35 倍) は固定が少なく、効いた rail507・fast0507 (58%)・air03 (21%) と分かれる
        let min_frac = tunable!("ENOMOTO_T_MIP_DOMCOL_MIN_FRAC", 0.1, f64);
        if min_frac > 0.0 && !fix.is_empty() && domcol_all().is_none() {
            let nfree0 = (0..n).filter(|&j| prob.col_lo[j] < prob.col_up[j]).count();
            if (fix.len() as f64) < min_frac * nfree0 as f64 {
                if verbose {
                    eprintln!("MIP: presolve: the dominated binary fixings dropped ({} < {min_frac} x {nfree0} free columns)", fix.len());
                }
                fix.clear();
            }
        }
        if pm_dom {
            let snap = fix.is_empty().then(|| (prob.n, prob.cost.clone(), prob.is_int.clone(), prob.col_lo.clone(), prob.col_up.clone()));
            PREMARG_DOM.with(|c| *c.borrow_mut() = snap);
        }
        for &(j, v) in &fix {
            prob.col_lo[j] = v;
            prob.col_up[j] = v;
        }
        // 固定が 1 本でも残っていればかけ直す (少ない固定は上で `ENOMOTO_T_MIP_DOMCOL_MIN_FRAC` が捨てている)
        // INTSING の `h`: 保留していた (状態 1) なら解き放ち (状態 2)、消す候補があったなら固定が少なくてもかけ直して、そこで消す
        let intsing_release = crate::presolve::colsingleton::INTSING_HOLD.with(|h| h.get()) == 1 && {
            crate::presolve::colsingleton::INTSING_HOLD.with(|h| h.set(2));
            let held = crate::presolve::colsingleton::INTSING_HELD.with(|h| h.get());
            if verbose {
                eprintln!("MIP: presolve: INTSING held {held} integer singleton candidates until the dominated binary fixings (ENOMOTO_MIP_INTSING h)");
            }
            held > 0
        };
        let represolve = match domcol_all() {
            Some('f') => false,
            _ => !fix.is_empty(),
        };
        if intsing_release || represolve {
            DOMCOL_REPRESOLVING.with(|f| f.set(true));
            let r = presolve_mip(&prob, verbose, submip, None);
            DOMCOL_REPRESOLVING.with(|f| f.set(false));
            match r {
                Some(Presolved::Infeasible) => return Some(Presolved::Infeasible),
                Some(Presolved::Reduced { prob: prob2, postsolve: post2, scaling: sc2 }) if sc2.d.iter().chain(&pre.scaling.d).all(|&d| d == 1.0) => {
                    let mut postsolve = pre.postsolve_log;
                    postsolve.extend(post2);
                    return Some(Presolved::Reduced { prob: prob2, postsolve, scaling: pre.scaling });
                }
                _ => {}
            }
        }
    }
    match substitute_probe_equiv(&prob, pre.postsolve_log, pre.scaling, verbose, submip) {
        Ok(r) => Some(r),
        Err((postsolve, scaling)) => Some(Presolved::Reduced { prob, postsolve, scaling }),
    }
}

/// 大きさの和が `w` の係数をまとめたときの「打ち消しの残り」とみなす大きさ。組を作る側 (`Σ a_j <= M` の許容) と、代入の後に係数を落とす側で同じ線を使う。
/// 相対 1e-12 だけでは係数の差が 1e-10 ほどのときに残りが y を固定し、`+ 1e-9` だけでは係数が全部 1e-9 以下の行で本物の係数を落とす
/// (INFEAS の 12000 問の計測、2026-12-26)。1 つだけの係数は `|a| = w` なので落ちない
fn vub_dual_agg_slop(w: f64) -> f64 {
    1e-12 * w + 1e-9 * w.min(1.0)
}

/// `ENOMOTO_MIP_VUBAGG` (既定で使う) の双対の集約 (SCIP の setppc・linear の双対の前処理に当たる。neos-787933 で SCIP は 236376 列を 1764 列にして根で解く)。
/// 行 `Σ a_j x_j − M y ≤ 0` (≥ の形は符号を反転して同じ。右辺 0、y は 0-1、x_j は全て 0-1 で a_j > 0、`Σ a_j ≤ M`) は、y = 0 なら x = 0、
/// y = 1 なら冗長なので、`x_j ≤ y` (j ごと) と同じ。x_j の費用が 0 以下で、x_j を増やして苦しくなる行 (上向きの錠) がこの行だけなら、
/// x_j を y まで上げても実行可能で目的は悪くならないので、`x_j = y` の最適解がある (列ごとに独立に上げてよい)。組 `(x_j, y, false)` を返す。
/// 同値な 0-1 列の組と同じ形 ([`PROBE_EQUIV`])。
fn vub_dual_agg_pairs(prob: &MipProblem) -> Vec<(usize, usize, bool)> {
    let binary = |j: usize| prob.is_int[j] && prob.col_lo[j] == 0.0 && prob.col_up[j] == 1.0;
    // 列ごとの上向きの錠の数 (係数 > 0 で上側が有限、係数 < 0 で下側が有限)
    let mut uplocks = vec![0u32; prob.n];
    for (i, r) in prob.rows.iter().enumerate() {
        for &(j, a) in r {
            if (a > 0.0 && prob.row_up[i].is_finite()) || (a < 0.0 && prob.row_lo[i].is_finite()) {
                uplocks[j] += 1;
            }
        }
    }
    let mut out = Vec::new();
    let mut used = vec![false; prob.n];
    for (i, r) in prob.rows.iter().enumerate() {
        if r.len() < 2 {
            continue;
        }
        // 向き: ≤ 0 なら sg = 1、≥ 0 なら sg = −1 (両側が有限な行は使わない)
        let sg = if prob.row_up[i] == 0.0 && prob.row_lo[i] == f64::NEG_INFINITY {
            1.0
        } else if prob.row_lo[i] == 0.0 && prob.row_up[i] == f64::INFINITY {
            -1.0
        } else {
            continue;
        };
        let neg: Vec<(usize, f64)> = r.iter().filter(|&&(_, a)| sg * a < 0.0).copied().collect();
        if neg.len() != 1 || !binary(neg[0].0) {
            continue;
        }
        let (y, m) = (neg[0].0, -sg * neg[0].1);
        if !r.iter().all(|&(j, a)| j == y || (sg * a > 0.0 && binary(j))) {
            continue;
        }
        let sum: f64 = r.iter().filter(|&&(j, _)| j != y).map(|&(_, a)| sg * a).sum();
        if sum > m + vub_dual_agg_slop(m) {
            continue;
        }
        for &(j, _) in r {
            if j != y && !used[j] && prob.cost[j] <= 0.0 && uplocks[j] == 1 {
                used[j] = true;
                out.push((j, y, false));
            }
        }
    }
    // y が別の組の x なら、その組は使わない (代入の連鎖・輪を作らない)
    out.retain(|&(_, y, _)| !used[y]);
    out
}

/// [`orbpp_reprobe`] の手間の上限 (走査した行の長さの合計。1 列も固定できない間は、固定を調べたオービトープの成分の数も足す。試作 [`orbdir`] の行の順の数えにも使う)
fn orbpp_reprobe_cap(prob: &MipProblem) -> u64 {
    (tunable!("ENOMOTO_T_MIP_ORBPP_REPROBE_WORK", crate::noconst_pre::or(crate::noconst_pre::Np::RepW, f64::INFINITY, 200.0), f64) * prob.nnz.max(1) as f64) as u64
}

/// `ENOMOTO_MIP_VUBAGG` (既定で使う): 組 `x_j = y` ([`vub_dual_agg_pairs`]) で x_j を全ての行から y に置き換え、x_j の費用を y に足し、x_j を 0 に固定した問題。
/// 解は `x_j = x_y` で戻す。列の番号は変えない。
/// `ENOMOTO_MIP_ORBPP_REPROBE` (既定で使う。`=0` で使わない): 静的なオービトープ (`ENOMOTO_MIP_ORBPP`) の固定の後に、(1) 行の伝播、(2) 静的なオービトープの固定
/// ([`symmetry::orbitopal_fixing`]、詰め込みの固定を含む)、(3) 自由な 0-1 列のプロービング (片側が行の伝播で矛盾すれば反対側に固定) を、
/// 何も変わらなくなるか `ENOMOTO_T_MIP_ORBPP_REPROBE_ROUNDS` (5) 回まで繰り返し、境界を問題に書き込む。どれも主の推論 (実行可能な点を消さない)
/// なので、木のオービトープの固定 (列の対応) はそのまま使える (列のまとめ・置き換え・双対の縮小はしない)。graph20-20-1rand では SCIP が
/// 双対の前処理を全部切っても対称性の後のプロービング (164 列) と logicor の伝播 (458 列) で 2183 → 326 列、最初の根の LP −12 (当方 −25.7)。
/// プロービングの手間は伝播で走査した行の長さの合計で `ENOMOTO_T_MIP_ORBPP_REPROBE_WORK` (200) x 非零まで。最後に列を固定できてからの手間には、
/// 固定を調べたオービトープの成分の数も足して同じ上限と比べる。成分の数は 2026-12-28 まで数えておらず、chromaticindex1024-7 (18413 行 x 2) を並べ直すと上限が効かずに 26〜32 秒かけて 1 列も固定しなかった
/// (analysis/orderkind_20261228)。前の状態が固定点で、列が 1 つも動いていないオービトープは調べない (結果は同じ)
/// 戻り値は [回数, 伝播の固定, オービトープの固定, プロービングの固定, 前の自由な 0-1 列, 後の自由な 0-1 列]
fn orbpp_reprobe(prob: &mut MipProblem, orbs: &[symmetry::Orbitope]) -> [usize; 6] {
    let bin = |p: &MipProblem, j: usize| p.is_int[j] && p.col_lo[j] >= 0.0 && p.col_up[j] <= 1.0;
    let free_bin = |p: &MipProblem| (0..p.n).filter(|&j| bin(p, j) && p.col_lo[j] < p.col_up[j]).count();
    let mut st = [0usize; 6];
    st[4] = free_bin(prob);
    let rows_only = env_str!("ENOMOTO_MIP_ORBPP_REPROBE") == Some("r");
    let work_cap = orbpp_reprobe_cap(prob);
    let mut dom = domain::Domain::new(prob);
    let w0 = dom.debug_work();
    let stat: Vec<&symmetry::Orbitope> = orbs.iter().filter(|o| o.static_pp).collect();
    let cells = |o: &symmetry::Orbitope| (o.vars.len() * o.vars[0].len()) as u64;
    // 固定を調べたオービトープの成分の数
    let mut owork = 0u64;
    // 最後に列を固定できた時点の手間 (行の長さ + 成分の数)
    let mut last_hit = 0u64;
    // 列ごとの、その列を成分に持つオービトープ。`hidden` のある物は成分の外の列も読むので、いつも調べる
    let mut of_col: Vec<Vec<u32>> = vec![Vec::new(); prob.n];
    for (k, o) in stat.iter().enumerate().filter(|(_, o)| o.hidden.is_empty()) {
        for &j in o.vars.iter().flatten() {
            of_col[j].push(k as u32);
        }
    }
    // clean[k]: 今の (プロービングの外の) 定義域で、オービトープ k から新しい固定が出ないと分かっている
    let mut clean = vec![false; stat.len()];
    // やめるのは、行の手間の合計が上限を超えたか、1 列も固定できないまま成分の手間も含めて上限の分だけ使ったとき。成分の手間を合計の方に足すと、
    // cod105 で固定が進んでいる途中に止まり (830 → 478 列)、2.4 秒が 28.5 秒になった
    let over = |d: &domain::Domain, owork: u64, last_hit: u64| {
        let w = d.debug_work() - w0;
        w > work_cap || w + owork - last_hit > work_cap
    };
    let count_fixed = |d: &domain::Domain, p: &MipProblem| (0..p.n).filter(|&j| bin(p, j) && d.lo[j] == d.up[j]).count();
    loop {
        st[0] += 1;
        let before = count_fixed(&dom, prob);
        // (1) 行の伝播
        let f0 = count_fixed(&dom, prob);
        if !dom.propagate(prob) {
            return st;
        }
        st[1] += count_fixed(&dom, prob) - f0;
        // (2) 静的なオービトープの固定 (変わらなくなるまで)
        loop {
            let mut fixes: Vec<(usize, f64)> = Vec::new();
            for o in &stat {
                owork += cells(o);
                match symmetry::orbitopal_fixing(o, &dom.lo, &dom.up) {
                    None => return st,
                    Some(f) => fixes.extend(f),
                }
            }
            let f0 = count_fixed(&dom, prob);
            for (j, v) in fixes {
                dom.tighten_lower(prob, j, v);
                dom.tighten_upper(prob, j, v);
            }
            if dom.infeasible || !dom.propagate(prob) {
                return st;
            }
            let got = count_fixed(&dom, prob) - f0;
            st[2] += got;
            if got == 0 {
                break;
            }
            last_hit = dom.debug_work() - w0 + owork;
        }
        for (k, o) in stat.iter().enumerate() {
            clean[k] = o.hidden.is_empty();
        }
        // (3) プロービング (固定だけ)
        let f0 = count_fixed(&dom, prob);
        for j in 0..prob.n {
            if over(&dom, owork, last_hit) || presolve_late() {
                break;
            }
            if !bin(prob, j) || dom.lo[j] == dom.up[j] {
                continue;
            }
            let mut ok = [true; 2];
            let base = dom.stack_len();
            for (k, v) in [0.0, 1.0].into_iter().enumerate() {
                let pos = dom.stack_len();
                dom.tighten_lower(prob, j, v);
                dom.tighten_upper(prob, j, v);
                // 行の伝播とオービトープの固定を、変わらなくなるまで交互に (`ENOMOTO_MIP_ORBPP_REPROBE=r` なら行の伝播だけ)。SCIP のプロービングも
                // orbitope_pp の伝播を含む (固定の後のプロービングで 164 列を固定する)
                ok[k] = !dom.infeasible && dom.propagate(prob);
                while ok[k] && !rows_only {
                    let mut fixes: Vec<(usize, f64)> = Vec::new();
                    let mut hit: Vec<bool> = clean.iter().map(|c| !c).collect();
                    for c in dom.changed_since(pos) {
                        for &t in &of_col[c] {
                            hit[t as usize] = true;
                        }
                    }
                    for (o, _) in stat.iter().zip(&hit).filter(|(_, &h)| h) {
                        owork += cells(o);
                        match symmetry::orbitopal_fixing(o, &dom.lo, &dom.up) {
                            None => {
                                ok[k] = false;
                                break;
                            }
                            Some(f) => fixes.extend(f.into_iter().filter(|&(c, v)| dom.lo[c] != v || dom.up[c] != v)),
                        }
                    }
                    if !ok[k] || fixes.is_empty() {
                        break;
                    }
                    for (c, v) in fixes {
                        dom.tighten_lower(prob, c, v);
                        dom.tighten_upper(prob, c, v);
                    }
                    ok[k] = !dom.infeasible && dom.propagate(prob);
                }
                dom.backtrack_to(prob, pos);
            }
            match ok {
                [false, false] => return st,
                [false, true] => {
                    dom.tighten_lower(prob, j, 1.0);
                }
                [true, false] => {
                    dom.tighten_upper(prob, j, 0.0);
                }
                _ => continue,
            }
            if dom.infeasible || !dom.propagate(prob) {
                return st;
            }
            last_hit = dom.debug_work() - w0 + owork;
            for c in dom.changed_since(base) {
                for &t in &of_col[c] {
                    clean[t as usize] = false;
                }
            }
        }
        st[3] += count_fixed(&dom, prob) - f0;
        // 境界を問題に書き込む (伝播で締まった連続列・整数列の境界も)
        for j in 0..prob.n {
            prob.col_lo[j] = prob.col_lo[j].max(dom.lo[j]);
            prob.col_up[j] = prob.col_up[j].min(dom.up[j]);
        }
        if crate::mip::dyncount_pre::on() {
            crate::mip::dyncount_pre::cap(crate::mip::dyncount_pre::K::REPROBE_WORK, (dom.debug_work() - w0) as f64, work_cap as f64);
        }
        if count_fixed(&dom, prob) == before || over(&dom, owork, last_hit) || presolve_late() {
            break;
        }
    }
    st[5] = free_bin(prob);
    // 固定で冗長になった行 (今の境界で最小・最大の活動量が両方とも行の範囲に入る行。列が全て固定された行を含む) を外す。graph20-20-1rand は
    // 自由な列 425 に対し行 4810 (非零 3220) が LP に残り、ノードの LP が全体の 2/3 を占めた。列の並びは変えないので、オービトープの列の対応はそのまま
    // (`ENOMOTO_MIP_ORBPP_REPROBE` の値に `k` があれば外さない)
    if !env_str!("ENOMOTO_MIP_ORBPP_REPROBE").is_some_and(|v| v.contains('k')) {
        let keep: Vec<bool> = (0..prob.m)
            .map(|i| {
                let (mut lo, mut hi) = (0.0f64, 0.0f64);
                for &(j, a) in &prob.rows[i] {
                    let (l, u) = (prob.col_lo[j], prob.col_up[j]);
                    if a > 0.0 {
                        lo += a * l;
                        hi += a * u;
                    } else {
                        lo += a * u;
                        hi += a * l;
                    }
                }
                let mag: f64 = prob.rows[i].iter().map(|&(j, a)| (a * prob.col_lo[j]).abs().max((a * prob.col_up[j]).abs())).sum();
                let tol = rowdrop_tol(prob, i, 1e-9 * (1.0 + lo.abs().max(hi.abs())), mag);
                !(lo.is_finite() && hi.is_finite() && lo >= prob.row_lo[i] - tol && hi <= prob.row_up[i] + tol)
            })
            .collect();
        let dropped = keep.iter().filter(|&&k| !k).count();
        if dropped > 0 {
            let rows: Vec<Vec<(usize, f64)>> = (0..prob.m).filter(|&i| keep[i]).map(|i| prob.rows[i].clone()).collect();
            let lo: Vec<f64> = (0..prob.m).filter(|&i| keep[i]).map(|i| prob.row_lo[i]).collect();
            let up: Vec<f64> = (0..prob.m).filter(|&i| keep[i]).map(|i| prob.row_up[i]).collect();
            let mut q = MipProblem::from_rows(prob.col_lo.clone(), prob.col_up.clone(), prob.cost.clone(), prob.offset, prob.sense_sign, prob.is_int.clone(), rows, lo, up);
            q.conflict_edges = std::mem::take(&mut prob.conflict_edges);
            q.implied_bounds = std::mem::take(&mut prob.implied_bounds);
            *prob = q;
        }
        st[0] += 1000 * dropped;
    }
    st
}

/// 試作 `ENOMOTO_MIP_FINCLEAN` (既定は切、analysis/finclean_20261209): 前処理の最後の仕上げの片付け。対称性の行・前処理の LCG の同値の行
/// ([`prelcg::take_pending_rows`]) など、前処理の本体の片付けの後に問題を変える段のさらに後 (solver に渡す前) に置く。
/// (1) 全行の伝播で整数列の境界を締め、固定された列を書く (連続列は固定されたときだけ書く。含意された境界を LP に入れない) →
/// (2) 固定列の項を行から畳み出す (列は残す。列の番号は対称性の表・後処理・再スタートの写しが持つので詰めない) →
/// (3) 列の境界だけで両辺が満たされる行を消す → (4) 係数の締め ([`tighten_coefficients`]) と整数行の正規化 ([`normalize_integer_rows`]) →
/// 固定・締めが出たら (1) から繰り返す (上限は [`orbpp_reprobe`] と同じ `ENOMOTO_T_MIP_ORBPP_REPROBE_ROUNDS` 回)。
/// どれも推論だけ (実行可能な集合、係数の締めは整数解の集合を変えない) で、支配・双対の固定は使わない (対称性の行と食い違うため、DOMSYM と同じ考え)。
/// 前の片付けから何も変わっていなければ何も変えない (閾値なし)。MCF の網の行 ([`super::mcf`]) は網が係数を持つので触らない。
/// 伝播で実行不能と分かったら何も変えずに返す (求解が改めて見つける)。返すのは問題と [固定した列, 畳んだ項, 消した行, 締めた係数, 正規化した行, 回数]
fn finclean(mut prob: MipProblem) -> (MipProblem, [usize; 6]) {
    let mut st = [0usize; 6];
    let max_rounds = tunable!("ENOMOTO_T_MIP_ORBPP_REPROBE_ROUNDS", 5usize, usize);
    let general = env_str!("ENOMOTO_MIP_COEF_TIGHTEN_GENERAL").is_some();
    for _ in 0..max_rounds {
        if presolve_stop() {
            break;
        }
        st[5] += 1;
        let mut protect = vec![false; prob.m];
        if let Some(pre) = prob.mcf_pre() {
            for g in &pre.nets {
                for r in g.rows_used() {
                    if r < prob.m {
                        protect[r] = true;
                    }
                }
            }
        }
        // (1) 伝播
        let mut dom = domain::Domain::new(&prob);
        if !dom.propagate(&prob) || dom.infeasible {
            break;
        }
        let mut fixed = 0;
        for j in 0..prob.n {
            let (l, u) = (prob.col_lo[j].max(dom.lo[j]), prob.col_up[j].min(dom.up[j]));
            if l > u {
                continue;
            }
            if prob.is_int[j] || l == u {
                if l == u && prob.col_lo[j] < prob.col_up[j] {
                    fixed += 1;
                }
                prob.col_lo[j] = l;
                prob.col_up[j] = u;
            }
        }
        st[0] += fixed;
        // (2) 固定列の項を畳み出す
        let mut folded = 0;
        for i in 0..prob.m {
            if protect[i] || !prob.rows[i].iter().any(|&(j, _)| prob.col_lo[j] == prob.col_up[j]) {
                continue;
            }
            let mut shift = 0.0;
            let (lo, up) = (&prob.col_lo, &prob.col_up);
            prob.rows[i].retain(|&(j, a)| {
                if lo[j] == up[j] {
                    shift += a * lo[j];
                    false
                } else {
                    true
                }
            });
            folded += 1;
            if prob.row_lo[i].is_finite() {
                prob.row_lo[i] -= shift;
            }
            if prob.row_up[i].is_finite() {
                prob.row_up[i] -= shift;
            }
        }
        st[1] += folded;
        // (3) 冗長な行 (列の境界だけで両辺が満たされる行。空の行を含む)
        let redundant = |p: &MipProblem, i: usize| {
            let (mut lo, mut hi) = (0.0f64, 0.0f64);
            for &(j, a) in &p.rows[i] {
                let (l, u) = (p.col_lo[j], p.col_up[j]);
                if a > 0.0 {
                    lo += a * l;
                    hi += a * u;
                } else {
                    lo += a * u;
                    hi += a * l;
                }
            }
            let mag: f64 = p.rows[i].iter().map(|&(j, a)| (a * p.col_lo[j]).abs().max((a * p.col_up[j]).abs())).sum();
            let tol = rowdrop_tol(p, i, 1e-9 * (1.0 + lo.abs().max(hi.abs())), mag);
            lo.is_finite() && hi.is_finite() && lo >= p.row_lo[i] - tol && hi <= p.row_up[i] + tol
        };
        let drop: Vec<bool> = (0..prob.m).map(|i| !protect[i] && redundant(&prob, i)).collect();
        let dropped = drop.iter().filter(|&&d| d).count();
        st[2] += dropped;
        // (4) 係数の締め・正規化 (網の行と消す行は除く)
        let idx: Vec<usize> = (0..prob.m).filter(|&i| !protect[i] && !drop[i]).collect();
        let mut rows: Vec<Vec<(usize, f64)>> = idx.iter().map(|&i| std::mem::take(&mut prob.rows[i])).collect();
        let mut rlo: Vec<f64> = idx.iter().map(|&i| prob.row_lo[i]).collect();
        let mut rup: Vec<f64> = idx.iter().map(|&i| prob.row_up[i]).collect();
        let tightened = if env_str!("ENOMOTO_MIP_NO_COEF_TIGHTEN").is_none() {
            tighten_coefficients(&mut rows, &mut rlo, &mut rup, &prob.col_lo, &prob.col_up, &prob.is_int, general)
        } else {
            0
        };
        let before: Vec<(f64, f64)> = rlo.iter().copied().zip(rup.iter().copied()).collect();
        if clqunit('a') {
            unit_integer_rows(&mut rows, &mut rlo, &mut rup, &prob.col_lo, &prob.col_up, &prob.is_int);
        }
        let normalized = if fz2_fix('n') { normalize_integer_rows(&mut rows, &mut rlo, &mut rup, &prob.col_lo, &prob.col_up, &prob.is_int) } else { 0 };
        // 正規化は割った・丸めた行を数える。同じ行を毎回数えないよう、右辺が変わった行だけを繰り返しの理由にする
        let renorm = before.iter().zip(rlo.iter().zip(rup.iter())).filter(|((a, b), (c, d))| a != *c || b != *d).count();
        for (k, &i) in idx.iter().enumerate() {
            prob.rows[i] = std::mem::take(&mut rows[k]);
            prob.rows[i].retain(|&(_, a)| a != 0.0);
            prob.row_lo[i] = rlo[k];
            prob.row_up[i] = rup[k];
        }
        st[3] += tightened;
        st[4] += normalized.min(renorm);
        let changed = fixed + folded + dropped + tightened + renorm > 0;
        if changed {
            // 列方向の表現と非零の数を作り直す (含意・前処理の最後の構造は持ち越す)。行を消すのは網の行の番号を付け替える [`solver::drop_rows`] で
            let mut q = MipProblem::from_rows(
                std::mem::take(&mut prob.col_lo),
                std::mem::take(&mut prob.col_up),
                std::mem::take(&mut prob.cost),
                prob.offset,
                prob.sense_sign,
                std::mem::take(&mut prob.is_int),
                std::mem::take(&mut prob.rows),
                std::mem::take(&mut prob.row_lo),
                std::mem::take(&mut prob.row_up),
            );
            q.conflict_edges = std::mem::take(&mut prob.conflict_edges);
            q.implied_bounds = std::mem::take(&mut prob.implied_bounds);
            q.pre = prob.pre.take();
            prob = solver::drop_rows(q, &drop, false);
        }
        if fixed + tightened + renorm == 0 {
            break;
        }
    }
    (prob, st)
}

/// 試作 `ENOMOTO_MIP_BIGM_SPLIT`: 0-1 の列だけで係数が全て正の「≤」の行 `a y + Σ c_i x_i ≤ b` のうち、y = 0 なら冗長 (`Σ c_i ≤ b`)、
/// y = 1 なら他の全ての列が 0 (`c_i > b − a` かつ `a ≤ b`) になるもの (大 M の行) を、同じ実行可能集合の `x_i + y ≤ 1` (i ごと) に置き換える。
/// LP の緩和は強くなる (hypothyroid-k1 の 2512 行「45y + Σ x_i ≤ 45」。SCIP は knapsack の前処理で同じ分解をし、最初の LP 値 −2857 (最適 −2851)。
/// 当方の既定の根の LP は −2903)。足す非零が元の非零の `ENOMOTO_T_MIP_BIGM_SPLIT_NNZ` (1) 倍を超えるなら、行の短い順にそこまでにする。
/// 置き換える行がなければ None
fn bigm_split_problem(p: &MipProblem) -> Option<MipProblem> {
    let bin = |j: usize| p.is_int[j] && p.col_lo[j] >= 0.0 && p.col_up[j] <= 1.0;
    let mut cand: Vec<(usize, usize)> = Vec::new();
    for (i, r) in p.rows.iter().enumerate() {
        let b = p.row_up[i];
        if !b.is_finite() || p.row_lo[i].is_finite() || r.len() < 3 || !r.iter().all(|&(j, a)| a > 0.0 && bin(j)) {
            continue;
        }
        let (k, &(y, a)) = r.iter().enumerate().max_by(|x, z| x.1 .1.total_cmp(&z.1 .1)).unwrap();
        let tol = 1e-9 * b.abs().max(1.0);
        let rest: f64 = r.iter().enumerate().filter(|&(q, _)| q != k).map(|(_, &(_, c))| c).sum();
        let cmin = r.iter().enumerate().filter(|&(q, _)| q != k).map(|(_, &(_, c))| c).fold(f64::INFINITY, f64::min);
        if a <= b + tol && rest <= b + tol && cmin > b - a + tol {
            cand.push((i, y));
        }
    }
    if cand.is_empty() {
        return None;
    }
    let cap = tunable!("ENOMOTO_T_MIP_BIGM_SPLIT_NNZ", 1.0, f64) * p.nnz as f64;
    cand.sort_by_key(|&(i, _)| p.rows[i].len());
    let mut add = 0.0;
    let mut split: crate::fixhash::HashMap<usize, usize> = crate::fixhash::HashMap::default();
    for &(i, y) in &cand {
        let more = 2.0 * (p.rows[i].len() - 1) as f64;
        if add + more > cap {
            break;
        }
        add += more;
        split.insert(i, y);
    }
    if split.is_empty() {
        return None;
    }
    let (mut rows, mut lo, mut up) = (Vec::new(), Vec::new(), Vec::new());
    for (i, r) in p.rows.iter().enumerate() {
        match split.get(&i) {
            Some(&y) => {
                for &(j, _) in r.iter().filter(|&&(j, _)| j != y) {
                    let mut e = vec![(j, 1.0), (y, 1.0)];
                    e.sort_by_key(|&(c, _)| c);
                    rows.push(e);
                    lo.push(f64::NEG_INFINITY);
                    up.push(1.0);
                }
            }
            None => {
                rows.push(r.clone());
                lo.push(p.row_lo[i]);
                up.push(p.row_up[i]);
            }
        }
    }
    Some(MipProblem::from_rows(p.col_lo.clone(), p.col_up.clone(), p.cost.clone(), p.offset, p.sense_sign, p.is_int.clone(), rows, lo, up))
}

/// 試作 `ENOMOTO_MIP_BIGMCYC` (analysis/bigm_20261209 の 3 節の (ii)): 3 列の大 M の順序の式 a s_u − a s_v + c y ≤ b (≥ の行は符号を変える。
/// s_u・s_v は 0-1 でない列、y は 0-1 列) から、y を効く値 v (c > 0 なら 1、c < 0 なら 0) に置いたときの含意
/// 「y = v ⇒ s_u + g ≤ s_v (g = −(b − c v) / a > 0)」を読み、向きの辺 u → v (文字 (y, v)、隙間 g) のグラフを作る。
/// - 文字 `2`: 逆向きの 2 辺 u → v (L1)・v → u (L2) は同時に成り立たない (s_u + g1 ≤ s_v + … ≤ s_u − g2)。節 ¬L1 ∨ ¬L2 を足す
///   (L2 が L1 の否定なら恒真なので足さない。同じ 0-1 列 2 本の行がもうあれば足さない)
/// - 文字 `3`: 循環する 3 辺 u → v → w → u も同時に成り立たない。節 ¬L1 ∨ ¬L2 ∨ ¬L3 を足す
/// 節は文字 (y, 1) を y、(y, 0) を 1 − y として Σ ≤ (文字の数 − 1) の行にする。隙間は各辺 `ENOMOTO_T_MIP_BIGMCYC_GAP` (1e-4) 以上、
/// 和が 1e-3 以上のものだけ使う (行の許容で破れた解を切らないため)。足す行は元の行の数の `ENOMOTO_T_MIP_BIGMCYC_MAX` (1) 倍まで。
/// `mode` は印の値 (`=1` は `23`)。足す行がなければ None。返り値は (問題, 2 つの節の数, 3 つの節の数)
fn bigm_cycle_problem(p: &MipProblem, mode: &str) -> Option<(MipProblem, usize, usize)> {
    let cap = (tunable!("ENOMOTO_T_MIP_BIGMCYC_MAX", 1.0, f64) * p.m as f64) as usize;
    let (cl, n2, n3) = bigm_cycle_clauses(p, mode.contains('2'), mode.contains('3'), cap)?;
    let (mut rows, mut lo, mut up) = (p.rows.clone(), p.row_lo.clone(), p.row_up.clone());
    for l in &cl {
        let (r, u) = clause_row(l);
        rows.push(r);
        lo.push(f64::NEG_INFINITY);
        up.push(u);
    }
    let mut q = MipProblem::from_rows(p.col_lo.clone(), p.col_up.clone(), p.cost.clone(), p.offset, p.sense_sign, p.is_int.clone(), rows, lo, up);
    q.conflict_edges = p.conflict_edges.clone();
    q.implied_bounds = p.implied_bounds.clone();
    Some((q, n2, n3))
}

/// 試作 `ENOMOTO_MIP_BIGMCYC` の `c` (既定では使わない、analysis/bigm_20261209 の 7 節): 大 M の順序の式の 2 つ・3 つの節を、行で足さずに
/// カットの分離で足す ([`bigmcyc_violated`])
pub(crate) fn bigmcyc_sep() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_BIGMCYC").is_some_and(|v| v.contains('c')))
}

/// 試作 `ENOMOTO_MIP_BIGMCYC` の `e` (既定では使わない、analysis/bigm_20261209 の 10 節。`c` と組で使う): 分離の節を 1 つの段とみて、成果と手間で
/// 止める ([`BigmEff`])。物差しは `ENOMOTO_MIP_STAGEEFF` ([`super::solver::StageEff::over`]) と同じ取り分の式で、閾値は置かない
pub(crate) fn bigmcyc_eff() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_BIGMCYC").is_some_and(|v| v.contains('c') && v.contains('e')))
}

/// [`bigmcyc_eff`] の勘定 (外側の求解 1 回で 1 つ。全スレッドで共有。入口で [`bigmcyc_eff_reset`])。
/// - 根のカットのループ (外側の主だけ): 周ごとに、選んだカットのうち節の本数の割合 a を、その周の下界の上がりと LP の秒にかけて
///   節の分とし、節の分離の秒を足す。節の段の効率 e_S = p_S / t_S と、ループの残り (ほかの分離器・LP・選択など) の効率 e_T = p_T / t_T
///   (t_T = ループの秒 − t_S、p_T = ループの下界の上がり − p_S。どちらも目的の単位なので暫定解は要らない) から取り分 e_S / (e_S + e_T) を
///   出し、t_S が取り分 × (t_S + t_T) を越えたら止める。成果がまだ 0 の間は事前 1/2 (t_S が t_T を越えるまで)。`StageEff::over` と同じ式。
///   (残りの仕事 W で測ると、暫定解のない根では下界の上がりが 0 に数えられ、kakapo の節 (根の下界 0.5 → 963) を止めてしまった)
/// - 根のループを抜けたとき: 成果が 0 なら止める。成果があれば、その取り分を固定して木へ持ち越す
/// - 木の中 (全スレッド): 節の分離の秒の和が 取り分 × 経った秒 × スレッドの数 を越えたら止める (木の中の成果は節の分に分けられないので、
///   根で測った取り分を使う)
/// - 止めたら、新しい節を分離しない (カットの溜めに入った節はほかのカットと同じに使う)
#[derive(Default, Debug, Clone)]
pub(crate) struct BigmEff {
    /// 止めたか、止めた所 (0: まだ、1: 根のループの中、2: 根のループの終わり (成果 0)、3: 木の中)
    pub stopped: u8,
    /// 根で測った取り分 (根のループを抜けたときに決める。`None` はまだ)
    pub share: Option<f64>,
    /// 節の段の秒 (分離 + LP の取り分) と成果
    pub t_s: f64,
    pub p_s: f64,
    /// 根のループの節の分離の秒・LP の取り分の秒
    pub root_sep: f64,
    pub root_lp: f64,
    /// 根の周の数・節が選ばれた周の数・選ばれた節の本数・選ばれたカットの本数
    pub rounds: u64,
    pub rounds_with: u64,
    pub chosen: u64,
    pub chosen_all: u64,
    /// 木の中の節の分離の秒 (全スレッド)・分離の回数・候補の本数
    pub tree_sep: f64,
    pub tree_calls: u64,
    pub tree_cands: u64,
    /// 止めると決めたときの経った秒
    pub stop_at: f64,
    /// 節の本数 (分離で見た最大、診断)
    pub clauses: u64,
}

pub(crate) static BIGMCYC_EFF: crate::solve_id::Slots<Option<BigmEff>> = crate::solve_id::Slots::new(|| None);

/// [`bigmcyc_eff`]: 外側の求解の入口で勘定を始める
pub(crate) fn bigmcyc_eff_reset() {
    if bigmcyc_eff() {
        *BIGMCYC_EFF.lock().unwrap() = Some(BigmEff::default());
    }
}

/// [`bigmcyc_eff`]: 節の分離を止めたか
pub(crate) fn bigmcyc_stopped() -> bool {
    bigmcyc_eff() && BIGMCYC_EFF.lock().unwrap().as_ref().is_some_and(|e| e.stopped > 0)
}

/// [`bigmcyc_eff`]: 節の分離 1 回の秒と候補の本数を足す。`in_root` は外側の主の根のカットのループの中か。木の中なら止めの判定もする
/// (`elapsed` は求解の始めからの秒、`threads` はスレッドの数)
pub(crate) fn bigmcyc_note_sep(secs: f64, ncand: usize, in_root: bool, elapsed: f64, threads: usize, verbose: bool) {
    let mut g = BIGMCYC_EFF.lock().unwrap();
    let Some(e) = g.as_mut() else { return };
    e.clauses = e.clauses.max(bigmcyc_nclauses() as u64);
    if in_root {
        e.root_sep += secs;
        e.t_s += secs;
        return;
    }
    e.tree_sep += secs;
    e.tree_calls += 1;
    e.tree_cands += ncand as u64;
    if e.stopped == 0 {
        if let Some(sh) = e.share {
            if e.tree_sep > sh * elapsed * threads.max(1) as f64 {
                e.stopped = 3;
                e.stop_at = elapsed;
                if verbose {
                    eprintln!("MIP: BIGMCYC e: stopped in the tree at {elapsed:.2}s (clause separation {:.3}s in {} calls > share {sh:.4} x {elapsed:.2}s x {threads} threads)", e.tree_sep, e.tree_calls);
                }
            }
        }
    }
}

/// [`bigmcyc_eff`]: 根のカットのループの 1 周の勘定。選んだカット `nall` 本のうち節が `nb` 本、周の下界の上がりが `gain` (目的の単位)、
/// 周の LP の秒が `lp_secs`。`loop_secs`・`loop_gain` はループの始めからの秒と下界の上がり。止めると決めたら真
#[allow(clippy::too_many_arguments)]
pub(crate) fn bigmcyc_note_round(nb: usize, nall: usize, gain: f64, lp_secs: f64, loop_secs: f64, loop_gain: f64, round: usize, verbose: bool) -> bool {
    let mut g = BIGMCYC_EFF.lock().unwrap();
    let Some(e) = g.as_mut() else { return false };
    if e.stopped > 0 {
        return true;
    }
    e.rounds += 1;
    e.chosen += nb as u64;
    e.chosen_all += nall as u64;
    if nb > 0 && nall > 0 {
        e.rounds_with += 1;
        let a = nb as f64 / nall as f64;
        e.p_s += a * gain.max(0.0);
        e.root_lp += a * lp_secs;
        e.t_s += a * lp_secs;
    }
    let (stop, t_t, p_t) = bigmcyc_over(e, loop_secs, loop_gain);
    if stop {
        e.stopped = 1;
        e.stop_at = loop_secs;
        if verbose {
            eprintln!("MIP: BIGMCYC e: stopped in the root cut loop at round {round} ({loop_secs:.2}s into the loop): clause stage {:.3}s bound gain {:.6e}; the rest of the loop {t_t:.2}s bound gain {p_t:.6e}", e.t_s, e.p_s);
        }
    }
    stop
}

/// 節の段とループの残りの比べ ([`super::solver::StageEff::over`] と同じ式)。(止めるか, 残りの秒, 残りの下界の上がり)
fn bigmcyc_over(e: &BigmEff, loop_secs: f64, loop_gain: f64) -> (bool, f64, f64) {
    let t_t = (loop_secs - e.t_s).max(1e-9);
    let p_t = (loop_gain - e.p_s).max(0.0);
    let stop = if e.p_s <= 0.0 {
        e.t_s > t_t
    } else if p_t <= 0.0 {
        false
    } else {
        let es = e.p_s / e.t_s.max(1e-9);
        let et = p_t / t_t;
        e.t_s > es / (es + et) * (e.t_s + t_t)
    };
    (stop, t_t, p_t)
}

/// [`bigmcyc_eff`]: 根のカットのループを抜けたとき (外側の主)。成果が 0 なら止め、あれば取り分を決めて木へ持ち越す
pub(crate) fn bigmcyc_root_end(loop_secs: f64, loop_gain: f64, verbose: bool) {
    let mut g = BIGMCYC_EFF.lock().unwrap();
    let Some(e) = g.as_mut() else { return };
    if e.stopped == 0 {
        if e.p_s <= 0.0 {
            e.stopped = 2;
            e.stop_at = loop_secs;
        } else {
            let t_t = (loop_secs - e.t_s).max(1e-9);
            let p_t = (loop_gain - e.p_s).max(0.0);
            let es = e.p_s / e.t_s.max(1e-9);
            let et = p_t / t_t;
            e.share = Some(es / (es + et));
        }
    }
    if verbose {
        eprintln!("MIP: BIGMCYC e: root (loop {loop_secs:.2}s, bound gain {loop_gain:.6e}) {}", bigmcyc_eff_line(e));
    }
}

/// [`bigmcyc_eff`]: 勘定の 1 行 (診断)
pub(crate) fn bigmcyc_eff_line(e: &BigmEff) -> String {
    format!(
        "clauses {}, rounds {} (with clauses {}), clauses chosen {} of {} cuts, root separation {:.3}s, root LP share {:.3}s, stage {:.3}s progress {:.4}, share {}, tree separation {:.3}s in {} calls ({} candidates), stopped {} at {:.2}s",
        e.clauses,
        e.rounds,
        e.rounds_with,
        e.chosen,
        e.chosen_all,
        e.root_sep,
        e.root_lp,
        e.t_s,
        e.p_s,
        e.share.map_or("-".to_string(), |s| format!("{s:.4}")),
        e.tree_sep,
        e.tree_calls,
        e.tree_cands,
        ["no", "root loop", "root end (no progress)", "tree"][e.stopped as usize],
        e.stop_at
    )
}

thread_local! {
    /// [`bigmcyc_violated`] の節の写し: 問題の中身 ([`solvestate::RowsKey`]) ごとに 1 回作る (スレッドごと)
    static BIGMCYC_CL: std::cell::RefCell<Option<(solvestate::RowsKey, std::sync::Arc<Vec<Vec<(usize, bool)>>>)>> = const { std::cell::RefCell::new(None) };
}

/// [`bigmcyc_sep`]: 問題 `p` (前処理の後、この求解の問題) の行から [`bigm_cycle_clauses`] で 2 つ・3 つの節を作り (`p` ごとに 1 回)、
/// 点 `x` が破る節 (破れ 1e-6 超) を破れの大きい順に `ENOMOTO_T_MIP_BIGMCYC_SEP` (300) 本まで、行 (係数, 右辺) で返す。
/// 節は `p` の行だけから出るので、`p` で大域に成り立つ (2 つの節はほかの行と重ならないものだけ)。節の数は `p` の行の数の 10 倍まで
pub(crate) fn bigmcyc_violated(p: &MipProblem, x: &[f64]) -> Vec<(Vec<(usize, f64)>, f64)> {
    let cl = BIGMCYC_CL.with(|c| {
        let mut c = c.borrow_mut();
        if c.as_ref().is_none_or(|(k, _)| !k.is(p)) {
            let v = bigm_cycle_clauses(p, true, true, 10 * p.m.max(1)).map_or_else(Vec::new, |(v, _, _)| v);
            *c = Some((solvestate::RowsKey::of(p), std::sync::Arc::new(v)));
        }
        c.as_ref().unwrap().1.clone()
    });
    if cl.is_empty() || x.len() < p.n {
        return Vec::new();
    }
    let mut viol: Vec<(f64, usize)> = cl
        .iter()
        .enumerate()
        .filter_map(|(i, l)| {
            let s: f64 = l.iter().map(|&(j, v)| if v { x[j] } else { 1.0 - x[j] }).sum();
            let d = s - (l.len() as f64 - 1.0);
            (d > 1e-6).then_some((d, i))
        })
        .collect();
    crate::ticks::add(crate::ticks::SEP, cl.len() as u64 * 3);
    viol.sort_by(|a, b| b.0.total_cmp(&a.0));
    viol.truncate(tunable!("ENOMOTO_T_MIP_BIGMCYC_SEP", 300usize, usize));
    viol.into_iter().map(|(_, i)| clause_row(&cl[i])).collect()
}

/// [`bigmcyc_violated`] がこのスレッドで最後に作った節の本数 (診断)
pub(crate) fn bigmcyc_nclauses() -> usize {
    BIGMCYC_CL.with(|c| c.borrow().as_ref().map_or(0, |(_, v)| v.len()))
}

/// 試作 `ENOMOTO_MIP_STRUCTCUT` (既定は切、analysis/bigm_20261209 の 13 節。HEAD5 の依頼・利用者の承認): 行の構造から自明に成り立つ不等式を
/// 最初から使う。値の文字:
/// - `k`: 大 M の順序の式の長さ 2 の節 ([`bigm_cycle_clauses`] の 2 つの節。0-1 の 2 文字) を、LP の行やカットにせず、
///   木の定義域の含意の表 (LCG の探索役は木の定義域を写して作るので、そこにも入る)・知識の倉庫の K2 (札 Global、
///   出どころ `struct`) に入れ、伝播で効かせる。前処理の後の問題 (外側の主の求解) から作る。再スタートの後は、その問題から作り直す。
///   倉庫は既定では使われていない (列の数が合わないので書かない)
/// - `q`: 同じ節をクリークのグラフにも入れる (前処理の最後のグラフを使わず、今の大域の境界で作り直すので、クリークのカットの道筋が変わる)
pub(crate) fn structcut(c: char) -> bool {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    let v = V.get_or_init(|| env_str!("ENOMOTO_MIP_STRUCTCUT").filter(|v| *v != "0" && *v != "off").map(|v| v.to_string()).unwrap_or_default());
    v.contains(c)
}

thread_local! {
    /// [`structcut_pairs`] の作った組 (問題の中身を鍵に)
    static STRUCTCUT_PAIRS: std::cell::RefCell<Option<(solvestate::RowsKey, std::sync::Arc<Vec<(u32, u32)>>)>> = const { std::cell::RefCell::new(None) };
}

/// [`structcut`] の `k`: 問題 `p` の大域の境界で自由な 0-1 列どうしの、大 M の順序の式の長さ 2 の節を、衝突の組 (文字 `2j` = x_j、
/// `2j + 1` = 1 − x_j。同時に 1 にならない。[`problem::MipProblem::conflict_edges`] と同じ形) で返す (同じ問題ならこのスレッドで作り置きを返す)。
/// 節 (y1 = v1 と y2 = v2 は同時に成り立たない) の文字 (y, v) は、v なら 2y、そうでなければ 2y + 1
pub(crate) fn structcut_pairs(p: &MipProblem) -> std::sync::Arc<Vec<(u32, u32)>> {
    STRUCTCUT_PAIRS.with(|c| {
        let mut c = c.borrow_mut();
        if c.as_ref().is_none_or(|(k, _)| !k.is(p)) {
            let bin = |j: usize| p.is_int[j] && p.col_lo[j] >= 0.0 && p.col_up[j] <= 1.0 && p.col_lo[j] < p.col_up[j];
            let lit = |(j, v): (usize, bool)| 2 * j as u32 + u32::from(!v);
            let mut e: Vec<(u32, u32)> = bigm_cycle_clauses(p, true, false, 10 * p.m.max(1))
                .map_or_else(Vec::new, |(v, _, _)| v)
                .into_iter()
                .filter(|l| l.len() == 2 && l[0].0 != l[1].0 && bin(l[0].0) && bin(l[1].0))
                .map(|l| {
                    let (a, b) = (lit(l[0]), lit(l[1]));
                    (a.min(b), a.max(b))
                })
                .collect();
            e.sort_unstable();
            e.dedup();
            *c = Some((solvestate::RowsKey::of(p), std::sync::Arc::new(e)));
        }
        c.as_ref().unwrap().1.clone()
    })
}

/// 節 (文字 (列, 値) の組。同時には全部成り立たない) を行 Σ ≤ 右辺 にする: 文字 (y, 1) は y、(y, 0) は 1 − y で、和 ≤ 文字の数 − 1
pub(super) fn clause_row(l: &[(usize, bool)]) -> (Vec<(usize, f64)>, f64) {
    let neg = l.iter().filter(|&&(_, v)| !v).count() as f64;
    (l.iter().map(|&(j, v)| (j, if v { 1.0 } else { -1.0 })).collect(), l.len() as f64 - 1.0 - neg)
}

/// [`bigm_cycle_problem`] の節を作る (2 つの節は `two`、3 つの節は `three` のとき。合わせて `cap` 本まで)。
/// 試作 `ENOMOTO_MIP_BIGMCYC` の `c` ([`super::separation`] の分離) も、前処理の後の問題から同じ節を作って使う。返り値は (節, 2 つの数, 3 つの数)
pub(super) fn bigm_cycle_clauses(p: &MipProblem, two: bool, three: bool, cap: usize) -> Option<(Vec<Vec<(usize, bool)>>, usize, usize)> {
    use crate::fixhash::{HashMap, HashSet};
    let bin = |j: usize| p.is_int[j] && p.col_lo[j] >= 0.0 && p.col_up[j] <= 1.0 && p.col_lo[j] < p.col_up[j];
    let min_gap = tunable!("ENOMOTO_T_MIP_BIGMCYC_GAP", 1e-4, f64);
    // 辺: u → [(v, 文字 (y, 値), 隙間)]
    let mut out: HashMap<usize, Vec<(usize, (usize, bool), f64)>> = HashMap::default();
    let mut pair_rows: HashSet<(usize, usize)> = HashSet::default();
    for (i, r) in p.rows.iter().enumerate() {
        if r.len() == 2 && bin(r[0].0) && bin(r[1].0) {
            pair_rows.insert((r[0].0.min(r[1].0), r[0].0.max(r[1].0)));
        }
        if r.len() != 3 {
            continue;
        }
        let ys: Vec<usize> = (0..3).filter(|&k| bin(r[k].0)).collect();
        if ys.len() != 1 {
            continue;
        }
        let (y, cy) = r[ys[0]];
        let others: Vec<(usize, f64)> = (0..3).filter(|&k| k != ys[0]).map(|k| r[k]).collect();
        let (a0, a1) = (others[0].1, others[1].1);
        if a0 * a1 >= 0.0 || (a0.abs() - a1.abs()).abs() > 1e-9 * a0.abs() {
            continue;
        }
        for (sgn, b) in [(1.0, p.row_up[i]), (-1.0, -p.row_lo[i])] {
            if !b.is_finite() {
                continue;
            }
            let c = sgn * cy;
            let v = c > 0.0;
            let b_act = b - if v { c } else { 0.0 };
            // a (s_u − s_v) ≤ b_act で a > 0 になる向きに u, v を取る
            let (u, w, a) = if sgn * a0 > 0.0 { (others[0].0, others[1].0, sgn * a0) } else { (others[1].0, others[0].0, sgn * a1) };
            let g = -b_act / a;
            if g >= min_gap {
                out.entry(u).or_default().push((w, (y, v), g));
            }
        }
    }
    if out.is_empty() {
        return None;
    }
    let mut seen: HashSet<Vec<(usize, bool)>> = HashSet::default();
    let mut cl: Vec<Vec<(usize, bool)>> = Vec::new();
    let (mut n2, mut n3) = (0usize, 0usize);
    // 節を足す (同じ列の文字が同じ値なら 1 つにまとめ、逆の値なら恒真なので足さない)
    let mut add = |lits: &[(usize, bool)], cl: &mut Vec<Vec<(usize, bool)>>| -> bool {
        let mut l: Vec<(usize, bool)> = lits.to_vec();
        l.sort();
        l.dedup();
        if l.windows(2).any(|w| w[0].0 == w[1].0) || l.len() < 2 || !seen.insert(l.clone()) {
            return false;
        }
        cl.push(l);
        true
    };
    let mut keys: Vec<usize> = out.keys().copied().collect();
    keys.sort_unstable();
    'outer: for &u in &keys {
        for &(v, l1, g1) in &out[&u] {
            let Some(ev) = out.get(&v) else { continue };
            for &(w, l2, g2) in ev {
                if two && w == u && n2 + n3 < cap && !pair_rows.contains(&(l1.0.min(l2.0), l1.0.max(l2.0))) && g1 + g2 >= 1e-3 && add(&[l1, l2], &mut cl) {
                    n2 += 1;
                }
                if !three || w == u {
                    continue;
                }
                let Some(ew) = out.get(&w) else { continue };
                for &(x, l3, g3) in ew {
                    if n2 + n3 >= cap {
                        break 'outer;
                    }
                    if x == u && g1 + g2 + g3 >= 1e-3 && add(&[l1, l2, l3], &mut cl) {
                        n3 += 1;
                    }
                }
            }
        }
    }
    (n2 + n3 > 0).then_some((cl, n2, n3))
}

fn vub_dual_agg_problem(p: &MipProblem, pairs: &[(usize, usize, bool)]) -> MipProblem {
    let mut rep: Vec<usize> = (0..p.n).collect();
    for &(j, y, _) in pairs {
        rep[j] = y;
    }
    let mut cost = p.cost.clone();
    let (mut col_lo, mut col_up) = (p.col_lo.clone(), p.col_up.clone());
    for &(j, y, _) in pairs {
        cost[y] += cost[j];
        cost[j] = 0.0;
        col_lo[j] = 0.0;
        col_up[j] = 0.0;
    }
    let rows: Vec<Vec<(usize, f64)>> = p
        .rows
        .iter()
        .map(|r| {
            // 列 -> (係数の和, 大きさの和)
            let mut m: std::collections::BTreeMap<usize, (f64, f64)> = std::collections::BTreeMap::new();
            for &(j, a) in r {
                let e = m.entry(rep[j]).or_insert((0.0, 0.0));
                *e = (e.0 + a, e.1 + a.abs());
            }
            // まとめて打ち消し合った係数の残りは落とす (y は 0-1 なので、行の左辺はこの大きさしか変わらない)。[`vub_dual_agg_pairs`] は
            // `Σ a_j` が M をこの許容だけ越える行も使うので、残すと `1.4e-17 y <= 0` のような行が y を 0 に固定して最適解を失う
            // (`0.06666666666666667 x - 0.06666666666666665 y <= 0`。analysis/viagg_20261226 の fuzz_unit.py で 1500 件中 10 件の誤答)
            m.into_iter().filter(|&(_, (a, w))| a != 0.0 && a.abs() > vub_dual_agg_slop(w)).map(|(j, (a, _))| (j, a)).collect()
        })
        .collect();
    MipProblem::from_rows(col_lo, col_up, cost, p.offset, p.sense_sign, p.is_int.clone(), rows, p.row_lo.clone(), p.row_up.clone())
}

/// 同値な 0-1 列の代入 ([`presolve_mip`] の最後)。代入してかけ直した前処理が問題を減らしたらその結果を返す。
/// 減らなければ受け取った後処理と尺度を返す。
fn substitute_probe_equiv(prob: &MipProblem, mut postsolve: Vec<crate::presolve::PostsolveStep>, scaling: crate::presolve::scaling::Scaling, verbose: bool, submip: bool) -> Result<Presolved, (Vec<crate::presolve::PostsolveStep>, crate::presolve::scaling::Scaling)> {
    // 同値な 0-1 列の代入 (既定で使う。`ENOMOTO_MIP_NO_PROBE_EQUIV` で使わない): プロービングで見つけた同値な 0-1 列を等式 (`x_k - x_j = 0` / `x_k + x_j = 1`) として足し、
    // 前処理をもう一度かける (二項等式の消去が列を代入で消す)。かけ直しは `ENOMOTO_T_MIP_PROBE_EQUIV_ROUNDS` 回まで (既定 2)
    let equiv = PROBE_EQUIV.with(|e| std::mem::take(&mut *e.borrow_mut()));
    let depth = PROBE_EQUIV_DEPTH.with(|d| d.get());
    // 時間の上限・止めの合図 ([`presolve_stop`]) を過ぎていれば、代入せずに (前処理をかけ直さずに) 返す (代入しない問題も正しい)。
    // FJ のスレッドの FJ_P3 の前処理が期限の後にかけ直しを 1 回 (遅い機械で 0.5〜1 秒) 回していた (analysis/overrun_crypt_20261101.md)
    if !equiv.is_empty() {
        crate::mip::dyncount_pre::gate(crate::mip::dyncount_pre::K::PROBE_EQUIV_ROUNDS, depth as f64, tunable!("ENOMOTO_T_MIP_PROBE_EQUIV_ROUNDS", crate::noconst_pre::or(crate::noconst_pre::Np::PEqR, usize::MAX, 2usize), usize) as f64);
    }
    if !equiv.is_empty() && depth < tunable!("ENOMOTO_T_MIP_PROBE_EQUIV_ROUNDS", crate::noconst_pre::or(crate::noconst_pre::Np::PEqR, usize::MAX, 2usize), usize) && !presolve_stop() {
        // `ENOMOTO_MIP_EQUIV_EXTEND_FIRST` (試作、既定では使わない): 組の等式を足す前に、プロービングの含意を含む衝突グラフで
        // クリーク行の拡張 ([`extend_clique_rows`]) をかける (HiGHS の探りは延長 (持ち上げ) を先に入れてから同値の列を代入する)。
        // physiciansched6-2 では代入を先にすると、その後の延長が弱く (HiGHS の探りでも持ち上げ 1745 -> 140〜580 個)、
        // HiGHS の根のカットも 49324 に届かない。延長を先にすると HiGHS は 13 ラウンドで 49324 に着く (analysis/phys_equiv_20261025.md)
        let ext_first = env_str!("ENOMOTO_MIP_EQUIV_EXTEND_FIRST").is_some() && !submip && env_str!("ENOMOTO_MIP_NO_CLIQUE_EXTEND").is_none();
        let mut base = if ext_first { extend_clique_rows(prob.clone(), verbose) } else { prob.clone() };
        // 列の側は作り直す。取り出さずに残すと、下のかけ直しの間ずっと持ち続ける (neos-5114902-kasavu で 124 MB)
        base.cols = Default::default();
        let MipProblem { col_lo, col_up, cost, offset, sense_sign, is_int, mut rows, mut row_lo, mut row_up, .. } = base;
        for &(j, k, neg) in &equiv {
            let (a, b) = (j.min(k), j.max(k));
            rows.push(vec![(a, 1.0), (b, if neg { 1.0 } else { -1.0 })]);
            let r = if neg { 1.0 } else { 0.0 };
            row_lo.push(r);
            row_up.push(r);
        }
        let q = MipProblem::from_rows(col_lo, col_up, cost, offset, sense_sign, is_int, rows, row_lo, row_up);
        // 診断用 (`ENOMOTO_MIP_DEBUG_DUMP_PROBE=接頭辞`): 組の等式を足した問題を `接頭辞_q番号.mps` に書く
        if let Some(f) = env_str!("ENOMOTO_MIP_DEBUG_DUMP_PROBE").filter(|_| !submip) {
            static CNT: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);
            let f = format!("{f}_q{}.mps", CNT.fetch_add(1, std::sync::atomic::Ordering::Relaxed));
            dump_mps(&q, &f);
            eprintln!("MIP: probing: dumped the problem with {} equivalence rows to {f} (offset {})", equiv.len(), q.offset);
        }
        PROBE_EQUIV_DEPTH.with(|d| d.set(depth + 1));
        let r = presolve_mip(&q, verbose, submip, None);
        PROBE_EQUIV_DEPTH.with(|d| d.set(depth));
        match r {
            Some(Presolved::Infeasible) => return Ok(Presolved::Infeasible),
            Some(Presolved::Reduced { prob: prob2, postsolve: post2, scaling: sc2 }) if sc2.d.iter().chain(&scaling.d).all(|&d| d == 1.0) => {
                let mut prob2 = prob2;
                if EQUIV_NOPROBE.with(|f| f.get()) {
                    carry_probe_knowledge(prob, &equiv, &post2, &mut prob2, verbose);
                }
                postsolve.extend(post2);
                return Ok(Presolved::Reduced { prob: prob2, postsolve, scaling });
            }
            _ => {}
        }
    }
    Err((postsolve, scaling))
}

/// `ENOMOTO_MIP_PREGD` の `e` (既定で使う): 同値な組 `equiv` を代入した後の問題 `q` (後処理 `post`) に、代入の前の問題 `p` のプロービングの組と片側の含意を引き継ぐ。
/// `q` の解は `post` で `p` の解に戻り、後処理の段が触れない列の値はそのままなので、触れない列どうしの組・含意は `q` でも正しい。
/// 代入で消えた列の文字は、同値な列のうち残ったものの文字に読み替える (同値は `p` の解の全部で成り立つ)
fn carry_probe_knowledge(p: &MipProblem, equiv: &[(usize, usize, bool)], post: &[crate::presolve::PostsolveStep], q: &mut MipProblem, verbose: bool) {
    let mut same = vec![true; q.n];
    for j in post.iter().flat_map(|s| s.cols()) {
        same[j] = false;
    }
    let bin = |j: usize| same[j] && q.is_int[j] && q.col_lo[j] == 0.0 && q.col_up[j] == 1.0;
    // 同値な列の組 (根からの符号つきの木)。`up[j] = (親, 反転か)`
    let mut up: Vec<(usize, bool)> = (0..p.n).map(|j| (j, false)).collect();
    fn find(up: &mut [(usize, bool)], j: usize) -> (usize, bool) {
        let (mut r, mut s) = (j, false);
        while up[r].0 != r {
            let (a, t) = up[r];
            (r, s) = (a, s ^ t);
        }
        // 経路を縮める
        let (mut x, mut sx) = (j, s);
        while up[x].0 != x {
            let (a, t) = up[x];
            up[x] = (r, sx);
            (x, sx) = (a, sx ^ t);
        }
        (r, s)
    }
    for &(j, k, neg) in equiv {
        let ((a, s), (b, t)) = (find(&mut up, j), find(&mut up, k));
        if a != b {
            up[b] = (a, s ^ t ^ neg);
        }
    }
    // 組ごとに残った列 (番号の小さいもの): 根の値 = 列の値 (反転なら 1 - 値)
    let mut rep: Vec<Option<(usize, bool)>> = vec![None; p.n];
    let root: Vec<(usize, bool)> = (0..p.n).map(|j| find(&mut up, j)).collect();
    for j in (0..p.n).filter(|&j| bin(j)) {
        rep[root[j].0].get_or_insert((j, root[j].1));
    }
    // 文字 (`2j` は x_j = 1、`2j + 1` は x_j = 0) の読み替え
    let lit = |l: u32| -> Option<u32> {
        let j = (l / 2) as usize;
        if bin(j) {
            return Some(l);
        }
        let (r, s) = root[j];
        rep[r].map(|(k, t)| 2 * k as u32 + ((l & 1) ^ (s ^ t) as u32))
    };
    let mut e: Vec<(u32, u32)> = p.conflict_edges.iter().filter_map(|&(a, b)| Some((lit(a)?, lit(b)?))).filter(|&(a, b)| a / 2 != b / 2).map(|(a, b)| (a.min(b), a.max(b))).collect();
    e.sort_unstable();
    e.dedup();
    e.shrink_to_fit();
    let mut im: Vec<(u32, bool, u32, bool, f64)> = p
        .implied_bounds
        .iter()
        .filter(|&&(_, _, k, _, _)| same[k as usize] && q.col_lo[k as usize] < q.col_up[k as usize])
        .filter_map(|&(j, v, k, u, b)| lit(2 * j + !v as u32).map(|l| (l / 2, l & 1 == 0, k, u, b)))
        .filter(|&(j, _, k, _, _)| j != k)
        .collect();
    im.sort_by(|a, b| (a.0, a.1, a.2, a.3).cmp(&(b.0, b.1, b.2, b.3)));
    im.dedup_by(|x, e| {
        let eq = (x.0, x.1, x.2, x.3) == (e.0, e.1, e.2, e.3);
        if eq {
            e.4 = if e.3 { e.4.min(x.4) } else { e.4.max(x.4) };
        }
        eq
    });
    if verbose {
        eprintln!("MIP: presolve: {} equivalent pairs substituted without probing again: {} of {} pairs, {} of {} implied bounds kept (ENOMOTO_MIP_PREGD e)", equiv.len(), e.len(), p.conflict_edges.len(), im.len(), p.implied_bounds.len());
    }
    q.conflict_edges = e;
    q.implied_bounds = im;
}

/// 締め付けでの前処理のかけ直しの形 (`ENOMOTO_MIP_PRR_TIGHT` の値)。既定は `o` (締め付けだけで固定の無い周にだけ使う。
/// analysis/rootbound_20261126 の 6 節)、`0` か `off` で使わない (従来の形)、`1` などそれ以外の値は固定のある周でも使う
fn prr_tight_mode() -> Option<&'static str> {
    match env_str!("ENOMOTO_MIP_PRR_TIGHT") {
        None => Some("o"),
        Some("0") | Some("off") => None,
        Some(v) => Some(v),
    }
}

/// [`represolve_after_probe`] の締め付けでのかけ直し (`PRR_TIGHT`) を繰り返しで回す (回し手)。各周は前処理をかけ直し
/// ([`presolve_mip_depth`]、中でプロービングする)、その中のかけ直しが [`PRR_CONTINUE`] を立てて返したら、返った問題で次の周を回す。
/// 止める条件は [`represolve_after_probe`] の中 (プロービングの成果・[`prr_tight_gain`]・前処理の期限)。後処理は周の順に並べる
fn represolve_tight_loop(prob: MipProblem, mut postsolve: Vec<crate::presolve::PostsolveStep>, scaling: crate::presolve::scaling::Scaling, verbose: bool, submip: bool, depth: u32) -> Option<Presolved> {
    PRR_LOOP_OWNER.with(|c| c.set(Some(depth)));
    let mut cur = prob;
    let mut d = depth;
    let out = loop {
        if verbose {
            eprintln!("MIP: presolve again after probing (round {})", d + 1);
        }
        let prev_pc = PRR_PRECHECK.with(|c| c.replace(None));
        let pm_m0 = premarg::now();
        PM_REPRESOLVE.with(|c| c.borrow_mut().push(pm_m0));
        PRR_CONTINUE.with(|c| c.set(false));
        let r = presolve_mip_depth(&cur, verbose, submip, None, d + 1);
        let more = PRR_CONTINUE.with(|c| c.replace(false));
        PM_REPRESOLVE.with(|c| c.borrow_mut().pop());
        if premarg::is_on() {
            let nz2 = match &r {
                Some(Presolved::Reduced { prob: prob2, .. }) => prob2.nnz,
                _ => cur.nnz,
            };
            premarg::record("represolve", premarg_cost(pm_m0), cur.nnz.saturating_sub(nz2) as f64);
        }
        PRR_PRECHECK.with(|c| c.set(prev_pc));
        match r {
            Some(Presolved::Infeasible) => break Some(Presolved::Infeasible),
            Some(Presolved::Reduced { prob: prob2, postsolve: post2, scaling: sc2 }) => {
                debug_assert!(sc2.d.iter().chain(&scaling.d).all(|&x| x == 1.0));
                postsolve.extend(post2);
                if more {
                    cur = prob2;
                    d += 1;
                    continue;
                }
                break Some(Presolved::Reduced { prob: prob2, postsolve, scaling });
            }
            // 何も減らない: プロービングの結果 (含意・締めた境界) を持つ問題を使う
            None => break Some(Presolved::Reduced { prob: cur, postsolve, scaling }),
        }
    };
    PRR_LOOP_OWNER.with(|c| c.set(None));
    if !submip && !PRESOLVE_IN_SUBMIP.with(|f| f.get()) {
        PRR_APPLIED.with(|f| f.set(true));
    }
    out
}

/// 締め付けでのかけ直しの 1 周の成果: 直前の周の入口の問題 `prev` (列の下限, 上限, 行の数, 非零の数) から、今の周の入口の問題 `p` までに
/// 有意に締まった境界の数と、減った行・非零の数の和。有意は外側の前処理の不動点の判定と同じ `FIXPOINT_RELTOL`
/// (`|新 - 旧| > 1e-9 × (1 + |旧|)`、無限から有限は有意、固定は有意、整数列は 1 以上動くので有意)
fn prr_tight_gain(prev: &(Vec<f64>, Vec<f64>, usize, usize), p: &MipProblem) -> usize {
    let (lo0, up0, m0, nnz0) = prev;
    if lo0.len() != p.n {
        return 1;
    }
    let rt0 = tunable!("ENOMOTO_T_FIXPOINT_RELTOL", crate::params::presolve::FIXPOINT_RELTOL, f64);
    let count = |rt: f64| {
        let sig = |old: f64, new: f64, int: bool| !old.is_finite() || int || (old - new).abs() > rt * (1.0 + old.abs());
        let mut g = m0.saturating_sub(p.m) + nnz0.saturating_sub(p.nnz);
        for j in 0..p.n {
            let (l, u) = (p.col_lo[j], p.col_up[j]);
            let newly_fixed = l == u && lo0[j] < up0[j];
            if newly_fixed || (l > lo0[j] && sig(lo0[j], l, p.is_int[j])) || (u < up0[j] && sig(up0[j], u, p.is_int[j])) {
                g += 1;
            }
        }
        g
    };
    let g = count(rt0);
    // 診断 `ENOMOTO_MIP_DYNCOUNT`: 成果が 0 か否かが、許容の半分・2 倍・0 で変わるか
    if dyncount_pre::on() {
        let z = |rt: f64| (count(rt) == 0) != (g == 0);
        dyncount_pre::rec(dyncount_pre::K::FIXPOINT_RELTOL_PRR, g == 0, z(0.5 * rt0), z(2.0 * rt0), z(0.0));
    }
    g
}

/// [`represolve_after_probe`] がかけ直さずに戻るときの結果。`ENOMOTO_MIP_PREGD` の `e` (既定で使う) か `d` (試作、analysis/pregd_20261128 の 4 節) なら、
/// そのプロービングが見つけた同値な 0-1 列の組を捨てずに代入する ([`substitute_probe_equiv`])。前の既定 (`pg`) では、プロービングが境界を締めて固定が 0 本だと
/// かけ直しの判定で早く戻り、組を代入しないまま次のプロービングで消していた (rocI-4-11 を `ENOMOTO_MIP_TREE2_INTAGG=1` で解くと最後の 90 組が残り、
/// HiGHS の前処理をかけると 1132 -> 1055 列になる)
fn prr_early_return(prob: MipProblem, postsolve: Vec<crate::presolve::PostsolveStep>, scaling: crate::presolve::scaling::Scaling, verbose: bool, submip: bool) -> Option<Presolved> {
    if (pregd('d') || pregd('e')) && PROBE_EQUIV.with(|e| !e.borrow().is_empty()) {
        if verbose {
            eprintln!("MIP: presolve again after probing: substituting {} equivalent pairs before returning (ENOMOTO_MIP_PREGD d)", PROBE_EQUIV.with(|e| e.borrow().len()));
        }
        // `e` (既定で使う、analysis/pregdtime_20261227): ここへ来たのは「もうプロービングしない」と決めたからなので、代入のかけ直しの中でもしない
        // (`d` は中でまたプロービングし、piperout-08 では 5 回・5.5e9 ticks で 26 列しか減らない)
        let prev = EQUIV_NOPROBE.with(|f| f.replace(pregd('e')));
        let r = substitute_probe_equiv(&prob, postsolve, scaling, verbose, submip);
        EQUIV_NOPROBE.with(|f| f.set(prev));
        return match r {
            Ok(r) => Some(r),
            Err((postsolve, scaling)) => Some(Presolved::Reduced { prob, postsolve, scaling }),
        };
    }
    Some(Presolved::Reduced { prob, postsolve, scaling })
}

/// かけ直した前処理の結果 `p2` を捨てるか (元の問題 `p`): 問題が小さくなっていなければ (行・列・非零のどれかが増えたか、どれも減らなければ) 捨てる。
/// かけ直しの手間はもう払った後なので、小さくなった問題を捨てる理由は道筋の害 (prr_harm_20261106 の drayage-25-23) だけだった。
/// 捨てると、かけ直しの中のプロービングが得た固定・締め・含意も捨てる (30n20b8 で LCG が閉じるまでの矛盾が 6.5 倍、
/// analysis/dynparam_20261223/prrepeat.md の 5.5 節)。行の減りの割合 (`PRR_MIN_ROW_FRAC` 0.1) で決める前の形と、それに戻す
/// `ENOMOTO_MIP_PRR_SMALLER=0` は 2026-12-24 に消した (analysis/noconst_20261224)
fn prr_discard(p: &MipProblem, p2: &MipProblem) -> bool {
    !(p2.m <= p.m && p2.n <= p.n && p2.nnz <= p.nnz && (p2.m < p.m || p2.n < p.n || p2.nnz < p.nnz))
}

/// プロービングの後の前処理のかけ直し (試作、`ENOMOTO_MIP_PROBE_REPRESOLVE` で使う。既定では使わない): プロービングが
/// 境界を締めた (固定した) とき、締めた境界で前処理をもう一度かける (`ENOMOTO_T_MIP_PROBE_REPRESOLVE_MAX` 回まで、既定 2)。
/// プロービングは連続列の境界も締める (drayage-25-23 では時刻の列の境界) が、その境界で冗長になった行・強められる係数は
/// 前処理をかけ直さないと残る。drayage-25-23 では 3212 行のまま根を解き、再スタートの前処理で初めて 3873 -> 1150 行になる
/// (HiGHS は前処理の中で 732 行まで減らす)。かけ直した前処理は新しい問題でプロービングをやり直す (含意はそちらで集め直す)。
/// 前処理は列の番号を保ち、整数最適化では列の尺度をかけない (d = 1) ので、後処理は内側の手順の後に外側の手順を並べればよい
fn represolve_after_probe(prob: MipProblem, mut postsolve: Vec<crate::presolve::PostsolveStep>, scaling: crate::presolve::scaling::Scaling, verbose: bool, submip: bool, depth: u32) -> Option<Presolved> {
    // 締め付けでのかけ直しの状態は同じ求解のかけ直しの鎖の中だけで使う (前の求解の状態を持ち越すと、同じ問題を続けて解いたときに道が変わる)
    if depth == 0 && PRR_LOOP_OWNER.with(|c| c.get()).is_none() {
        PRR_TIGHT_PREV.with(|c| *c.borrow_mut() = None);
        PRR_CONTINUE.with(|c| c.set(false));
    }
    // `ENOMOTO_MIP_PRR_TIGHT` ([`prr_tight_mode`]、既定は `o`。analysis/cutgap_20261123 の 3 節): 固定が 0 本でも、プロービングが境界を締めたらかけ直し、
    // 締めた境界で前処理 (係数の強化) をかけて、またプロービングする、を繰り返す (SCIP は probing と linear の前処理を交互に回す。istanbul-no-cutoff
    // では 13 周で境界の変更 14294 本・係数の締め 47989)。回数の上限・行の減り方の判定は使わず、SCIP の前処理の打ち切り (`presolving/abortfac` 0.0008:
    // 1 周の変更が列の数のその割合より少なければやめる) と同じ形で、その周のプロービングの固定と締め付けが列の数の 0.0008 倍に届かなければやめる
    let mut tight = prr_tight_mode().is_some() && !submip && !PRESOLVE_IN_SUBMIP.with(|f| f.get());
    // `ENOMOTO_MIP_PRR_TIGHT=o` (analysis/rootbound_20261126 の 6 節): 締め付けだけで固定の無い周にだけ PRR_TIGHT の規則 (回数の上限・行の減り方の
    // 判定を使わない) を使い、固定のある周は既定の規則 (`PRR_MIN_FIXED`・`PROBE_REPRESOLVE_MAX`) のままにする。
    // `=1` は固定のある周でも行の減り方の判定を外すので、misc07・dcmulti・nw04 (締め付け 0 本) の道筋まで変わっていた。
    // 2026-11-27 に `o` を既定にした (P で 1 スレッド 1.001・4 スレッド 1.013、istanbul-no-cutoff の根 107.7 -> 143.4)
    if tight && prr_tight_mode() == Some("o") && !submip {
        let (gf, gt, _) = PROBE_GAIN.with(|f| f.get());
        let fixed = PROBE_FIXED.with(|f| f.get());
        if gt == 0 || gf > 0 || fixed >= tunable!("ENOMOTO_T_MIP_PRR_MIN_FIXED", 1usize, usize) {
            tight = false;
        }
    }
    let max = if tight { u32::MAX } else { tunable!("ENOMOTO_T_MIP_PROBE_REPRESOLVE_MAX", crate::noconst_pre::or(crate::noconst_pre::Np::PrrMax, u32::MAX, 2u32), u32) };
    if !prr_active(submip) || depth >= max {
        return prr_early_return(prob, postsolve, scaling, verbose, submip);
    }
    if tight {
        let (gf, gt, _) = PROBE_GAIN.with(|f| f.get());
        if gf + gt == 0 || ((gf + gt) as f64) < 0.0008 * prob.n as f64 {
            if verbose {
                eprintln!("MIP: presolve again after probing: PRR_TIGHT: stopped (probing fixed {gf}, tightened {gt} of {} columns)", prob.n);
            }
            return prr_early_return(prob, postsolve, scaling, verbose, submip);
        }
        // 成果で止める (2026-12-12): 直前の周の入口から今の周の入口までに、有意に締まった境界も減った行・非零もなければやめる。
        // プロービングは毎周「境界を 1 本締めた」と数えても、ほとんど平行な 2 行の間で連続列の上限を毎周 3e-4 (幅の 0.03%) ずつ
        // 締めるだけのことがある (analysis/proprow_20261212 の fuzz_sparsify 種 894: 締め切るまで約 3400 周。再帰で 339 周目にスタックを溢れた)。
        // 前処理の期限・止めの合図 ([`presolve_stop`]) でもやめる
        // `ENOMOTO_PRESOLVE_NEARPAR=0` で成果では止めない (前の形。時間の比べ用)
        let gain = PRR_TIGHT_PREV.with(|c| c.borrow().as_ref().map(|pv| prr_tight_gain(pv, &prob))).filter(|_| env_str!("ENOMOTO_PRESOLVE_NEARPAR") != Some("0"));
        if gain == Some(0) || (depth >= 1 && crate::mip::presolve_stop()) {
            if verbose {
                eprintln!("MIP: presolve again after probing: PRR_TIGHT: stopped ({})", if gain == Some(0) { "no significant change since the previous round" } else { "presolve deadline" });
            }
            return prr_early_return(prob, postsolve, scaling, verbose, submip);
        }
        PRR_TIGHT_PREV.with(|c| *c.borrow_mut() = Some((prob.col_lo.clone(), prob.col_up.clone(), prob.m, prob.nnz)));
    }
    // プロービングが列を `ENOMOTO_T_MIP_PRR_MIN_FIXED` 本 (既定 1) より少なくしか固定しなければ (境界を締めただけなら)、かけ直さない。
    // drayage-25-23 (連続列の境界を 8 本締めるだけ) では、かけ直しが行を 2〜5% しか減らさず、下の判定で捨てるかけ直しに再スタートの
    // 度に 0.4 秒ほど使っていた
    let fixed = PROBE_FIXED.with(|f| f.get());
    if !tight && fixed < tunable!("ENOMOTO_T_MIP_PRR_MIN_FIXED", 1usize, usize) {
        if verbose {
            eprintln!("MIP: presolve again after probing: skipped (probing fixed {fixed} columns)");
        }
        return prr_early_return(prob, postsolve, scaling, verbose, submip);
    }
    // `ENOMOTO_MIP_PREMARG` の `g` ([`premarg`]): 2 回目からのかけ直しは、見込みの効率 (直前のプロービングが新たに固定した列の非零 ÷
    // 前のかけ直しの手間) がかけ直しを除いた前処理の限界の効率を下回れば回さない
    // (2 回目のかけ直しは 1 回目の中から呼ばれるので、前のかけ直しの手間は「今のかけ直しがここまでに使った手間」で見込む)
    if depth >= 1 && premarg('g') && premarg::is_on() && !submip {
        let cur = PM_REPRESOLVE.with(|c| c.borrow().last().map(|&m0| premarg_cost(m0)));
        if let (Some(tk), Some((_, g)), Some(m)) = (cur, premarg::last_rec("probe_round").or(premarg::last_rec("probe")), premarg::marginal_except("represolve")) {
            if tk > 0.0 && g / tk < m {
                if verbose {
                    eprintln!("MIP: presolve again after probing: PREMARG g: expected {g:.3e} nnz / {tk:.3e} ticks vs marginal {m:.3e} -> skip (round {})", depth + 1);
                }
                return prr_early_return(prob, postsolve, scaling, verbose, submip);
            }
        }
    }
    // 締め付けでのかけ直しは再帰でなく繰り返しで回す (2026-12-12、種 894 の再帰でのスタックの溢れ)。回し手の中のかけ直しなら、
    // ここで返して回し手に次の周を頼む
    if tight && PRR_LOOP_OWNER.with(|c| c.get()).is_some_and(|o| o < depth) {
        PRR_CONTINUE.with(|c| c.set(true));
        return Some(Presolved::Reduced { prob, postsolve, scaling });
    }
    if tight {
        return represolve_tight_loop(prob, postsolve, scaling, verbose, submip, depth);
    }
    if verbose {
        eprintln!("MIP: presolve again after probing (round {})", depth + 1);
    }
    // かけ直した結果が小さくなっていなければ捨てて元の問題を使う ([`prr_discard`])。捨てるときは、かけ直しの中のプロービングが置いた
    // 同値な組を元に戻す
    let saved_equiv = PROBE_EQUIV.with(|e| e.borrow().clone());
    // 試作 `ENOMOTO_MIP_FMELIM` の段 3 (analysis/fmelim_20261211 の 7 節): FM 消去が列を消した解きでは、PRR_PRECHECK を使う
    // (かけ直しの中の前処理がプロービングの前に行を 1 割減らしていなければ、中のプロービングを省く)。satellites2 では FM が 0-1 列どうしを
    // 直接つなぐ行を作り、探査が同値の組と締めを見つけてかけ直すが、行が 3.5% しか減らず結果を捨てていた。`ENOMOTO_MIP_FMELIM_PRECHECK=0` で使わない
    let fm_pc = crate::presolve::fmelim_fired() && env_str!("ENOMOTO_MIP_FMELIM").is_some() && env_str!("ENOMOTO_MIP_FMELIM_PRECHECK").is_none_or(|v| v != "0");
    let precheck = fm_pc || env_str!("ENOMOTO_MIP_PRR_PRECHECK").is_some_and(|v| v != "0");
    let prev_pc = PRR_PRECHECK.with(|c| c.replace(precheck.then(|| (depth + 1, prob.m, tunable!("ENOMOTO_T_MIP_PRR_PRECHECK_FRAC", 0.1, f64)))));
    let pm_m0 = premarg::now();
    PM_REPRESOLVE.with(|c| c.borrow_mut().push(pm_m0));
    let prr_t0 = (dyncount::on() && !submip).then(std::time::Instant::now);
    let r = presolve_mip_depth(&prob, verbose, submip, None, depth + 1);
    PM_REPRESOLVE.with(|c| c.borrow_mut().pop());
    // 診断 `ENOMOTO_MIP_DYNCOUNT=1` (試作 L、analysis/dynparam_20261223/prrepeat.md): かけ直し 1 回の行・列・非零の減りと手間・秒、
    // 結果を採ったかを 1 行出す。数えて出すだけで道筋・手間の時計は変えない
    if let Some(t0) = prr_t0 {
        let (m2, n2, z2, st) = match &r {
            Some(Presolved::Reduced { prob: p2, .. }) => (p2.m, p2.n, p2.nnz, if prr_discard(&prob, p2) { "discard" } else { "use" }),
            Some(Presolved::Infeasible) => (0, 0, 0, "infeasible"),
            None => (prob.m, prob.n, prob.nnz, "none"),
        };
        eprintln!(
            "PRRDIAG depth={} m={}->{} n={}->{} nnz={}->{} frac={:.4} ticks={:.4e} secs={:.3} total_ticks={:.4e} {}",
            depth + 1, prob.m, m2, prob.n, n2, prob.nnz, z2, if prob.m > 0 { (prob.m as f64 - m2 as f64) / prob.m as f64 } else { 0.0 },
            premarg_cost(pm_m0), t0.elapsed().as_secs_f64(), crate::ticks::total(), st
        );
    }
    if premarg::is_on() {
        let nz2 = match &r {
            Some(Presolved::Reduced { prob: prob2, .. }) => prob2.nnz,
            _ => prob.nnz,
        };
        premarg::record("represolve", premarg_cost(pm_m0), prob.nnz.saturating_sub(nz2) as f64);
    }
    PRR_PRECHECK.with(|c| c.set(prev_pc));
    if let Some(Presolved::Reduced { prob: prob2, .. }) = &r {
        if prr_discard(&prob, prob2) {
            if verbose {
                eprintln!("MIP: presolve again after probing: rows {} -> {}, columns {} -> {}, nonzeros {} -> {} (not smaller), the result is not used", prob.m, prob2.m, prob.n, prob2.n, prob.nnz, prob2.nnz);
            }
            PROBE_EQUIV.with(|e| *e.borrow_mut() = saved_equiv);
            return Some(Presolved::Reduced { prob, postsolve, scaling });
        }
    }
    if !submip && !PRESOLVE_IN_SUBMIP.with(|f| f.get()) {
        PRR_APPLIED.with(|f| f.set(true));
    }
    match r {
        Some(Presolved::Infeasible) => Some(Presolved::Infeasible),
        Some(Presolved::Reduced { prob: prob2, postsolve: post2, scaling: sc2 }) => {
            debug_assert!(sc2.d.iter().chain(&scaling.d).all(|&d| d == 1.0));
            postsolve.extend(post2);
            Some(Presolved::Reduced { prob: prob2, postsolve, scaling })
        }
        // 何も減らない: プロービングの結果 (含意・締めた境界) を持つ元の問題を使う
        None => Some(Presolved::Reduced { prob, postsolve, scaling }),
    }
}

/// LP による固定 (既定で使う。`ENOMOTO_MIP_NO_LP_PROBE` で使わない。前処理の最後、含意を集めるプロービングの前): LP 緩和を解き、LP 解で分数値の整数列
/// x_j = v ごとに、上の子 (x_j >= ceil v) と下の子 (x_j <= floor v) の LP を反復上限つきで解く。片方が実行不能なら逆側に
/// 固定し (根の強分枝で子が実行不能になったときの固定と同じ。どの整数解でも成り立つ)、両方なら問題は実行不能。固定したら
/// LP を解き直し、新しく分数値になった列で繰り返す (`ENOMOTO_T_MIP_LP_PROBE_PASSES` 回まで)。手間の上限は LP の反復の合計
/// (`ENOMOTO_T_MIP_LP_PROBE_ITER_MULT` x 最初の LP の反復 + 5000) と時間 `secs`。最後の LP の基底は根の LP に渡す
/// ([`solver::ROOT_BASIS`])。
///
/// app1-1 では 0-1 列 1030 個のうち 925 個が「1 にすると LP が実行不能」で、LP 解の分数値の 19 個を固定するだけで LP 値が
/// −20.96 → −3.98 (目的関数は整数なので下界 −3 = 最適値) になる。HiGHS は経路集約・tableau のカットで根を −4 にし、こちらは
/// 根のカットのループで −7〜−8.6 にしかならず、木の根の強分枝で初めて −3.99 に届いていた。
/// 固定した列の数を返す。実行不能と分かったら `None`。
/// `ENOMOTO_MIP_TIGHTEN_VUBS` (試作): CBC の `CbcModel::tightenVubs` (CbcModel.cpp 15861-16130) にならい、VUB の行
/// (固定されていない列が連続列 1 本と 0-1 列 1 本だけの行、`x <= M y` など) の連続列について、LP で `x` を最小化・最大化して
/// 境界を締める。LP の解の値は LP の緩和の実行可能領域の端なので、整数解の集合は変わらない。CBC と同じく、締めるのは
/// 改善が 1e-4 を超えるときだけで、`1e-8 (1 + |境界|)` だけ緩めて置く。候補は `ENOMOTO_T_MIP_TIGHTEN_VUBS_MAX` 本
/// (既定 200、行の多い列から)、時間は `ENOMOTO_T_MIP_TIGHTEN_VUBS_TIME` 秒 (既定 1 秒) まで。締めた境界の本数を返す
/// (最初の LP が実行不能なら `None`)。
fn tighten_vubs(prob: &mut MipProblem, verbose: bool) -> Option<usize> {
    use lp::{LpStatus, SolveLimits};
    let t0 = std::time::Instant::now();
    let n = prob.n;
    let free = |j: usize| prob.col_up[j] - prob.col_lo[j] > 1e-8;
    let binary = |j: usize| prob.is_int[j] && prob.col_lo[j] == 0.0 && prob.col_up[j] == 1.0;
    let mut cand = vec![false; n];
    for r in &prob.rows {
        let (mut nb, mut nc, mut cont) = (0usize, 0usize, usize::MAX);
        for &(j, _) in r {
            if !free(j) {
                continue;
            }
            if binary(j) {
                nb += 1;
            } else {
                nc += 1;
                cont = j;
            }
        }
        if nc == 1 && nb == 1 && !prob.is_int[cont] {
            cand[cont] = true;
        }
    }
    let mut list: Vec<usize> = (0..n).filter(|&j| cand[j]).collect();
    if list.is_empty() {
        return Some(0);
    }
    list.sort_by_key(|&j| std::cmp::Reverse(prob.cols[j].len()));
    list.truncate(tunable!("ENOMOTO_T_MIP_TIGHTEN_VUBS_MAX", 200usize, usize));
    let deadline = t0 + std::time::Duration::from_secs_f64(tunable!("ENOMOTO_T_MIP_TIGHTEN_VUBS_TIME", 1.0, f64));
    let mut c = vec![0.0; n];
    let mut lp = crate::simplex::mip_lp::TwoStageLp::new_arc(&prob.col_lo, &prob.col_up, &c, prob.rows.arc(), &prob.row_lo, &prob.row_up);
    match lp.solve(&SolveLimits { deadline: Some(deadline), ..Default::default() }) {
        LpStatus::Optimal => {}
        LpStatus::Infeasible => return None,
        _ => return Some(0),
    }
    let (mut k, mut solved) = (0usize, 0usize);
    'cols: for &j in &list {
        for up in [false, true] {
            crate::mip::dyncount_pre::wall(crate::mip::dyncount_pre::K::TIGHTEN_VUBS_TIME, t0, Some(deadline), std::time::Instant::now() > deadline);
        if std::time::Instant::now() > deadline {
                break 'cols;
            }
            c[j] = if up { -1.0 } else { 1.0 };
            lp.set_costs(&c);
            let st = lp.solve(&SolveLimits { deadline: Some(deadline), ..Default::default() });
            c[j] = 0.0;
            solved += 1;
            if st != LpStatus::Optimal {
                if st == LpStatus::Infeasible {
                    return None;
                }
                continue;
            }
            let v = lp.col_value(j);
            let (lo, hi) = (prob.col_lo[j], prob.col_up[j]);
            if up && v < hi - 1e-4 {
                let mut nv = hi.min(v + 1e-8 * (hi.abs() + 1.0));
                if nv - lo < 1e-7 {
                    nv = lo;
                }
                prob.col_up[j] = nv;
                lp.set_col_bounds(j, lo, nv);
                k += 1;
            } else if !up && v > lo + 1e-4 {
                let mut nv = lo.max(v - 1e-8 * (lo.abs() + 1.0));
                if hi - nv < 1e-7 {
                    nv = hi;
                }
                prob.col_lo[j] = nv;
                lp.set_col_bounds(j, nv, hi);
                k += 1;
            }
        }
    }
    if verbose {
        eprintln!("MIP: presolve: tightened {k} bounds of {} VUB columns by {solved} LPs (TIGHTEN_VUBS, {:.2}s)", list.len(), t0.elapsed().as_secs_f64());
    }
    Some(k)
}

/// `ENOMOTO_MIP_VBCLQ` の `e` (既定、`=0` で使わない。analysis/scipgate_20261120): 前処理の LP による固定の前に、暫定解の値 z を上限 (`cost · x <= z - offset`、
/// 暫定解そのものは残る) にして [`vbclq::pseudoobj`] で 0-1 列を固定し、定義域の伝播の結果も列の境界に書く。暫定解の出どころ:
/// - VB01 ([`heur_scip::vbounds01_on_problem`]、SCIP-VB の試作の Solver の外の版)。
/// - 診断 `ENOMOTO_MIP_VBCLQ_PRE_CUTOFF=<値>` (元の問題の目的の値。解は持たない、上限だけ。VB01 の解より良ければこちら)。
/// 解があれば [`VBCLQ_E_SOL`] に置き、前処理の後で開始解にする。境界を変えた列の数を返す。解が目的の最小値に届いて最適と証明できたら
/// [`FEAS_FJ_SOL`] に置いて `usize::MAX` を返す (問題は変えない)
/// 試作 `ENOMOTO_MIP_VBCLQ_E_ONCE` (既定は切、`=1` で使う。analysis/rootwaste_20261226 の 5 節、HEAD5 の依頼): 同じ求解の前処理で
/// [`presolve_vbclq_e`] を一度回して解なし (VB01 の解も与えた打ち切り値もない) だったら、前処理のかけ直しでは回さない。
/// neos-4532248-waihi 1T では、PRELCG の 1 回目が境界を 1 つ締めた後のかけ直しで VB01 がもう一度 21.5 秒回り、また解なしだった
/// (1 回目 26.7 秒、固定の数 15464 と 15461 でほとんど同じ問題)。
/// 前処理の後の行・列・非零は切と同じだが、続く PRELCG の回の予算が経過の手間で決まるので短くなり (waihi で 2.845e10 → 1.430e9 tick)、
/// 木に持ち越す学んだ衝突が 1598 → 808 本に変わる。重複した仕事を減らすだけではないので既定にしない (HEAD5 の判断、既定化は利用者に伺う)
fn vbclq_e_once() -> bool {
    env_str!("ENOMOTO_MIP_VBCLQ_E_ONCE").is_some_and(|v| v != "0" && v != "off")
}

fn presolve_vbclq_e(prob: &mut MipProblem, verbose: bool, secs: f64) -> usize {
    let t0 = std::time::Instant::now();
    // VB01 (SCIP-VB の Solver の外の版、[`heur_scip::vbounds01_on_problem`]) の解。サブ MIP 1 本の時間の上限は `secs` (前処理の
    // LP による固定の時間の上限と同じ安全網。サブ MIP は 500 ノードまで)
    let vb = heur_scip::vbounds01_on_problem(prob, verbose, secs, PRESOLVE_SEED.with(|f| f.get()).unwrap_or_else(solver::default_seed));
    let given = env_str!("ENOMOTO_MIP_VBCLQ_PRE_CUTOFF").and_then(|s| s.parse::<f64>().ok()).map(|v| prob.sense_sign * v);
    let (z, src) = match (&vb, given) {
        (Some((zv, _)), Some(zg)) if zg < *zv => (zg, "given cutoff"),
        (Some((zv, _)), _) => (*zv, "VB01 solution"),
        (None, Some(zg)) => (zg, "given cutoff"),
        (None, None) => {
            if verbose {
                eprintln!("MIP: VBCLQ e: before the LP probing: no solution ({:.2}s)", t0.elapsed().as_secs_f64());
            }
            VBCLQ_E_NONE.with(|f| f.set(true));
            return 0;
        }
    };
    // 試作 `HYBRID` の `e` ([`sideflow`]): VB01 の解の値 (前処理の途中の問題で測った値。元の問題の目的と同じ尺度) を残す
    VBCLQ_E_Z.with(|c| c.set(vb.as_ref().map_or(f64::INFINITY, |(z, _)| *z)));
    let vb_x = vb.map(|(_, x)| x);
    let mut dom = domain::Domain::new(prob);
    if !prob.conflict_edges.is_empty() {
        dom.add_implications(prob.n, &prob.conflict_edges);
    }
    if !dom.propagate(prob) {
        return 0;
    }
    let binary: Vec<bool> = (0..prob.n).map(|j| prob.is_int[j] && prob.col_lo[j] >= 0.0 && prob.col_up[j] <= 1.0).collect();
    // 前処理の期限・止めの合図を過ぎていれば、擬似目的による固定はしない (VB01 の解だけ残す。変化なし。analysis/hybrid_20261202 35 節)
    let g = if presolve_stop() { None } else { clique::CliqueGraph::build_with_stop(prob.n, &prob.rows, &prob.row_lo, &prob.row_up, &binary, &prob.col_lo, &prob.col_up, &prob.conflict_edges, &presolve_stop) };
    let Some(g) = g else {
        if let Some(x) = vb_x {
            VBCLQ_E_SOL.with(|s| *s.borrow_mut() = Some(x));
        }
        if verbose {
            eprintln!("MIP: VBCLQ e: past the presolve deadline; the pseudo-objective fixing is skipped ({:.2}s)", t0.elapsed().as_secs_f64());
        }
        return 0;
    };
    let o = vbclq::pseudoobj(prob, &mut dom, &g, z - prob.offset);
    vbclq::count_file(&o, "e");
    // 目的の最小値 (pseudoobj の最初の余裕 = 上限 − 目的の最小値) が解の値に届いていれば (|余裕| が許容誤差の内)、その解が最適と
    // 証明済み: 前処理の残りと木を飛ばす ([`FEAS_FJ_SOL`] の道。decomp2 は VB01 の解 −160 で余裕 0)
    let tol = 1e-9 * (z - prob.offset).abs().max(1.0);
    if let Some(x) = vb_x.as_ref().filter(|_| o.slack0.abs() <= tol && src == "VB01 solution") {
        if verbose {
            eprintln!("MIP: VBCLQ e: the VB01 solution {z:.10e} reaches the pseudo-objective bound (slack {:.3e}); optimal ({:.2}s)", o.slack0, t0.elapsed().as_secs_f64());
        }
        vbclq::count_file(&vbclq::PseudoObjOut { infeas: true, ..o }, "eopt");
        FEAS_FJ_SOL.with(|s| *s.borrow_mut() = Some(x.clone()));
        return usize::MAX;
    }
    if let Some(x) = vb_x {
        VBCLQ_E_SOL.with(|s| *s.borrow_mut() = Some(x));
    }
    // 上限より良い解がない (暫定解が最適) ときも、固定は書かない (暫定解の値の解は残るはずなので、数値の揺れとみなす)
    let mut changed = 0usize;
    if !o.infeas && o.fixed > 0 {
        for j in 0..prob.n {
            if dom.lo[j] > prob.col_lo[j] || dom.up[j] < prob.col_up[j] {
                changed += 1;
                prob.col_lo[j] = prob.col_lo[j].max(dom.lo[j]);
                prob.col_up[j] = prob.col_up[j].min(dom.up[j]);
            }
        }
    }
    if verbose {
        eprintln!(
            "MIP: VBCLQ e: before the LP probing, bound {:.10e} ({src}): {} objective columns substituted, {} fixed in {} passes{}, slack {:.6e}, {changed} columns changed ({:.2}s)",
            z,
            o.nsub,
            o.fixed,
            o.passes,
            if o.infeas { ", no solution better than the bound (not applied)" } else { "" },
            o.slack0,
            t0.elapsed().as_secs_f64()
        );
    }
    changed
}

/// `ENOMOTO_MIP_PRESOLVE_WORK` (既定 1、`0` で外す。計測 21 で既定化): 前処理の中の打ち切り (LP による固定・プロービング・対称性の検出) を
/// 壁時計・CPU 時間ではなく手間 (LP の反復の数・伝播で走査した行の長さ・色の細分化で読んだ非零の数) の上限で決める。
/// 前処理の結果が時間の上限・機械の速さ・負荷・回で変わらないようにする。時間の上限は安全網として残す
/// ([`presolve_work_safe`] 倍)。
pub(crate) fn presolve_work() -> bool {
    env_def!("ENOMOTO_MIP_PRESOLVE_WORK", "1").is_some()
}

/// プロービングの融合の段 3 ([`lcg::ProbeCap::with_edge_cap`]): 主の求解の [`probe`] の組の本数の上限と同じ値 (同じつまみ・同じ既定)。
/// (含意を使わない形の上限, 含意を使う形の上限)
pub(crate) fn probe_edge_caps(nnz: usize) -> (usize, usize) {
    let c0 = tunable!("ENOMOTO_T_MIP_PROBE_EDGE_CAP_MULT", 10usize, usize) * nnz + 10_000;
    let c1 = (tunable!("ENOMOTO_T_MIP_CLQPRB_EDGE_MULT", 40usize, usize) * nnz).min(tunable!("ENOMOTO_T_MIP_CLQPRB_EDGE_MAX", 6_000_000usize, usize)).max(10 * nnz) + 10_000;
    (c0, c1)
}

/// プロービングの融合の段 2 ([`lcg::Engine::probe_sweep`] の [`lcg::ProbeCap`]): 主の求解の [`probe`] の成果連動の上限と同じ値
/// (同じつまみ・同じ既定)。(手間の重み (行の走査, 活動の更新, 境界の変更, 含意), 成果 0 の間の手間の上限, 成果の後の上限,
/// 予算の候補の数の倍率 (`ENOMOTO_T_MIP_CLQPRB_BASE_MULT`), 巡の上限)
pub(crate) fn probe_cap_values() -> ([f64; 4], f64, f64, f64, usize) {
    let w = [
        tunable!("ENOMOTO_T_MIP_PRESOLVE_WORK_PROBE_W_ROW", 2.5, f64),
        tunable!("ENOMOTO_T_MIP_PRESOLVE_WORK_PROBE_W_ACT", 5.0, f64),
        tunable!("ENOMOTO_T_MIP_PRESOLVE_WORK_PROBE_W_CHG", 68.0, f64),
        tunable!("ENOMOTO_T_MIP_PRESOLVE_WORK_PROBE_W_IMPL", 190.0, f64),
    ];
    let (c0, c1) = if presolve_work() {
        (tunable!("ENOMOTO_T_MIP_PRESOLVE_WORK_PROBE0", 1.15e9, f64), tunable!("ENOMOTO_T_MIP_PRESOLVE_WORK_PROBE", 3.0e9, f64))
    } else {
        (f64::INFINITY, f64::INFINITY)
    };
    let base_mult = tunable!("ENOMOTO_T_MIP_CLQPRB_BASE_MULT", 2.0, f64);
    (w, c0, c1, base_mult, tunable!("ENOMOTO_T_MIP_PROBE_PASSES", 10usize, usize).max(1))
}

/// [`presolve_work`] のとき、元の時間の上限を何倍の安全網にするか (`ENOMOTO_T_MIP_PRESOLVE_WORK_SAFE`、既定 10 倍)。
pub(crate) fn presolve_work_safe() -> f64 {
    tunable!("ENOMOTO_T_MIP_PRESOLVE_WORK_SAFE", 10.0, f64)
}

/// 列 1 本の試し ([`probe_spec_block`]) の結果: x_j = 0 と x_j = 1 の伝播が成り立つか
struct ProbeSpec {
    ok0: bool,
    ok1: bool,
    /// 両側が成り立つときの集計 (写しの定義域で求める。窓を作った時点から定義域が変わっていなければ主の定義域と同じ値)
    derived: Option<ProbeDerived>,
}

/// [`ProbeSpec`] の集計: 衝突の組・含意による境界・同値な組・両側で締まる境界 (列の番号の順)
struct ProbeDerived {
    edges: Vec<(u32, u32)>,
    implied: Vec<(u32, bool, u32, bool, f64)>,
    equiv: Vec<(usize, usize, bool)>,
    tight: Vec<(usize, bool, f64)>,
}

/// [`probe_spec_block`] が集計に使う設定 ([`probe`] の同名の値)
struct ProbeSpecCtx<'a> {
    bin0: &'a [bool],
    genint_on: bool,
    want_impl: bool,
    want_implied: bool,
    want_equiv: bool,
}

/// x_j の両側の変更 `ch0`・`ch1` (どちらの側も伝播が成り立ったとき) から、両側の弱い方 (下限は小さい方、上限は大きい方) が
/// 今の境界 `lo`・`up` より締まる列の境界 (列, 上限か, 値) を列の番号の順に返す ([`probe_derive`] の締め付けの部品。
/// 根の打ち切り値つきプロービング (`ENOMOTO_MIP_ROOT_OBJ_PROBE_HULL`) でも使う)。同じ列・側が何度も変わったら最後 (最も締まった) の値を使う
pub(super) fn probe_hull_bounds(j: usize, ch0: &[(usize, bool, f64)], ch1: &[(usize, bool, f64)], lo: &[f64], up: &[f64]) -> Vec<(usize, bool, f64)> {
    let mut first: std::collections::BTreeMap<(usize, bool), f64> = std::collections::BTreeMap::new();
    for &(k, upper, v) in ch0 {
        first.insert((k, upper), v);
    }
    let mut last1: crate::fixhash::HashMap<(usize, bool), f64> = crate::fixhash::HashMap::default();
    for &(k, upper, v) in ch1 {
        last1.insert((k, upper), v);
    }
    let mut tight = Vec::new();
    for (&(k, upper), &v0) in &first {
        if k == j {
            continue;
        }
        let Some(&v1) = last1.get(&(k, upper)) else { continue };
        if upper {
            let u = v0.max(v1);
            if u < up[k] - 1e-9 * (1.0 + u.abs()) {
                tight.push((k, true, u));
            }
        } else {
            let l = v0.min(v1);
            if l > lo[k] + 1e-9 * (1.0 + l.abs()) {
                tight.push((k, false, l));
            }
        }
    }
    tight
}

/// x_j の両側の変更 `ch0`・`ch1` から [`ProbeDerived`] を作る ([`probe`] の (true, true) の枝と同じ規則。ハッシュ表の順の代わりに
/// 列の番号の順に並べる)
fn probe_derive(j: usize, ch0: &[(usize, bool, f64)], ch1: &[(usize, bool, f64)], lo: &[f64], up: &[f64], cx: &ProbeSpecCtx) -> ProbeDerived {
    if !efffix('p') {
        return probe_derive_old(j, ch0, ch1, lo, up, cx);
    }
    // `ENOMOTO_MIP_EFFFIX` の `p`: (列, 側) の表を密な配列と世代印で持つ ([`ProbeBook`]。鍵の順は BTreeMap と同じ)。表はスレッドごと
    thread_local! {
        static BOOK: std::cell::RefCell<ProbeBook> = std::cell::RefCell::new(ProbeBook::default());
    }
    let n = lo.len();
    let d = BOOK.with(|b| {
        let mut b = b.borrow_mut();
        let mut edges = Vec::new();
        let mut implied = Vec::new();
        if cx.want_impl {
            for (v, ch) in [(1u32, ch1), (0u32, ch0)].into_iter().rev() {
                let lj = 2 * j as u32 + if v == 1 { 0 } else { 1 };
                for &(k, upper, val) in ch {
                    if k == j || !cx.bin0[k] {
                        continue;
                    }
                    if upper && val <= 0.5 {
                        edges.push((lj, 2 * k as u32));
                    } else if !upper && val >= 0.5 {
                        edges.push((lj, 2 * k as u32 + 1));
                    }
                }
            }
            if cx.want_implied {
                for (vb, ch) in [(false, ch0), (true, ch1)] {
                    b.begin(n);
                    for &(k, upper, val) in ch {
                        if k != j {
                            b.fold(2 * k + upper as usize, val, upper);
                        }
                    }
                    for ((k, upper), val) in b.entries() {
                        if cx.genint_on && cx.bin0[k] {
                            continue;
                        }
                        let (l, u) = (lo[k], up[k]);
                        if !l.is_finite() || !u.is_finite() {
                            continue;
                        }
                        let gain = if upper { u - val } else { val - l };
                        if gain > 1e-6 * (1.0 + val.abs()) {
                            implied.push((j as u32, vb, k as u32, upper, val));
                        }
                    }
                }
            }
        }
        b.begin(n);
        for &(k, upper, v) in ch0 {
            b.set0(2 * k + upper as usize, v);
        }
        for &(k, upper, v) in ch1 {
            b.set1(2 * k + upper as usize, v);
        }
        let items = b.items();
        let mut equiv = Vec::new();
        let mut tight = Vec::new();
        for &(k, upper, v0, v1s, v1n) in &items {
            if cx.want_equiv && k != j && cx.bin0[k] && lo[k] != up[k] {
                if let Some(v1) = v1n {
                    if upper && v0 <= 0.5 && v1 >= 0.5 {
                        equiv.push((j, k, false));
                    } else if !upper && v0 >= 0.5 && v1 <= 0.5 {
                        equiv.push((j, k, true));
                    }
                }
            }
            if k == j {
                continue;
            }
            let Some(v1) = v1s else { continue };
            if upper {
                let u = v0.max(v1);
                if u < up[k] - 1e-9 * (1.0 + u.abs()) {
                    tight.push((k, true, u));
                }
            } else {
                let l = v0.min(v1);
                if l > lo[k] + 1e-9 * (1.0 + l.abs()) {
                    tight.push((k, false, l));
                }
            }
        }
        ProbeDerived { edges, implied, equiv, tight }
    });
    if efffix_check() {
        let o = probe_derive_old(j, ch0, ch1, lo, up, cx);
        efffix_report('p', o.edges == d.edges && o.implied == d.implied && o.equiv == d.equiv && o.tight == d.tight, &|| format!("probe_derive at column {j}"));
    }
    d
}

/// [`probe_derive`] の前の形 (`ENOMOTO_MIP_EFFFIX` の `p` が切のとき・確かめ)
fn probe_derive_old(j: usize, ch0: &[(usize, bool, f64)], ch1: &[(usize, bool, f64)], lo: &[f64], up: &[f64], cx: &ProbeSpecCtx) -> ProbeDerived {
    let mut edges = Vec::new();
    let mut implied = Vec::new();
    if cx.want_impl {
        for (v, ch) in [(1u32, ch1), (0u32, ch0)].into_iter().rev() {
            let lj = 2 * j as u32 + if v == 1 { 0 } else { 1 };
            for &(k, upper, val) in ch {
                if k == j || !cx.bin0[k] {
                    continue;
                }
                if upper && val <= 0.5 {
                    edges.push((lj, 2 * k as u32));
                } else if !upper && val >= 0.5 {
                    edges.push((lj, 2 * k as u32 + 1));
                }
            }
        }
        if cx.want_implied {
            for (vb, ch) in [(false, ch0), (true, ch1)] {
                let mut best: std::collections::BTreeMap<(usize, bool), f64> = std::collections::BTreeMap::new();
                for &(k, upper, val) in ch {
                    if k == j {
                        continue;
                    }
                    let e = best.entry((k, upper)).or_insert(val);
                    *e = if upper { e.min(val) } else { e.max(val) };
                }
                for ((k, upper), val) in best {
                    if cx.genint_on && cx.bin0[k] {
                        continue;
                    }
                    let (l, u) = (lo[k], up[k]);
                    if !l.is_finite() || !u.is_finite() {
                        continue;
                    }
                    let gain = if upper { u - val } else { val - l };
                    if gain > 1e-6 * (1.0 + val.abs()) {
                        implied.push((j as u32, vb, k as u32, upper, val));
                    }
                }
            }
        }
    }
    let mut first: std::collections::BTreeMap<(usize, bool), f64> = std::collections::BTreeMap::new();
    for &(k, upper, v) in ch0 {
        first.insert((k, upper), v);
    }
    let mut last1: crate::fixhash::HashMap<(usize, bool), f64> = crate::fixhash::HashMap::default();
    for &(k, upper, v) in ch1 {
        last1.insert((k, upper), v);
    }
    let mut equiv = Vec::new();
    if cx.want_equiv {
        for (&(k, upper), &v0) in &first {
            if k == j || !cx.bin0[k] || lo[k] == up[k] {
                continue;
            }
            let Some(&v1) = last1.get(&(k, !upper)) else { continue };
            if upper && v0 <= 0.5 && v1 >= 0.5 {
                equiv.push((j, k, false));
            } else if !upper && v0 >= 0.5 && v1 <= 0.5 {
                equiv.push((j, k, true));
            }
        }
    }
    let tight = probe_hull_bounds(j, ch0, ch1, lo, up);
    ProbeDerived { edges, implied, equiv, tight }
}

/// 塊の候補を、`base` の写しで順に試す (各候補の後に巻き戻す)。`base` で固定されている候補は `None`
fn probe_spec_block(prob: &MipProblem, base: &domain::Domain, js: &[usize], cx: &ProbeSpecCtx) -> Vec<Option<ProbeSpec>> {
    let mut d = base.clone();
    let fine = presolve_stop_fine();
    js.iter()
        .map(|&j| {
            // `ENOMOTO_MIP_PRESOLVE_STOP_FINE`: 止めの合図の後は試さない (`None` の候補は主が逐次に試すが、主も候補ごとに合図を見て抜ける)
            if d.lo[j] == d.up[j] || (fine && presolve_stop()) {
                return None;
            }
            let pos = d.stack_len();
            d.tighten_upper(prob, j, 0.0);
            let ok0 = d.propagate(prob);
            let ch0: Vec<_> = if ok0 { d.changes_since(pos).collect() } else { Vec::new() };
            d.backtrack_to(prob, pos);
            d.tighten_lower(prob, j, 1.0);
            let ok1 = d.propagate(prob);
            let ch1: Vec<_> = if ok1 { d.changes_since(pos).collect() } else { Vec::new() };
            d.backtrack_to(prob, pos);
            let derived = (ok0 && ok1).then(|| probe_derive(j, &ch0, &ch1, &d.lo, &d.up, cx));
            Some(ProbeSpec { ok0, ok1, derived })
        })
        .collect()
}

/// 診断 `ENOMOTO_MIP_DEBUG_INTCENSUS` (CLQPRB の続き、analysis/clqprb_20261112.md §7): 整数列の幅と暗黙の整数の本数を数え、
/// `INTCENSUS {json}` の 1 行を標準エラーに出す (求解は変えない)。`lo`・`up` はその時点の (大域的な) 境界、`base` は
/// クリーク表・衝突グラフを作った時点の境界 (根の後の時点で、後から [0,1] に締まった整数列が表に載っていないかを数える)
pub(crate) fn int_census(p: &MipProblem, lo: &[f64], up: &[f64], base: Option<(&[f64], &[f64])>, tag: &str) {
    let n = p.n;
    let free = |j: usize| lo[j] < up[j];
    let (mut b01, mut w1nz, mut w2, mut w3, mut wide) = (0usize, 0usize, 0usize, 0usize, 0usize);
    for j in 0..n {
        if !p.is_int[j] || !free(j) {
            continue;
        }
        let w = up[j] - lo[j];
        if w == 1.0 {
            if lo[j] == 0.0 { b01 += 1 } else { w1nz += 1 }
        } else if w == 2.0 {
            w2 += 1
        } else if w == 3.0 {
            w3 += 1
        } else {
            wide += 1
        }
    }
    let integral = |v: f64| (v - v.round()).abs() <= (1e-9 * v.abs().max(1.0)).min(1e-6);
    // 暗黙の整数 ([`MipProblem::implied_integers`] と同じ規則)。`dual`: 双対側の規則も使う、`fixc`: 固定された列を定数として右辺に移す
    let implied = |dual: bool, fixc: bool| -> Vec<bool> {
        let mut mark = p.is_int.clone();
        let fixed = |k: usize| fixc && lo[k] == up[k];
        loop {
            let mut changed = false;
            for j in 0..n {
                if mark[j] || !free(j) {
                    continue;
                }
                // 行 i の、j と固定列 (fixc のとき) を除く列がすべて印つきで係数が a の整数倍か。固定列の寄与 (定数) を返す
                let rest = |i: usize, a: f64| -> Option<f64> {
                    let mut c = 0.0;
                    for &(k, b) in &p.rows[i] {
                        if k == j {
                            continue;
                        }
                        if fixed(k) {
                            c += b * lo[k];
                        } else if !(mark[k] && integral(b / a)) {
                            return None;
                        }
                    }
                    Some(c)
                };
                let ok = p.cols[j].iter().any(|&(i, a)| p.row_lo[i] == p.row_up[i] && rest(i, a).is_some_and(|c| integral((p.row_lo[i] - c) / a)))
                    || (dual && p.cols[j].len() == 1 && p.cost[j] != 0.0 && {
                        let (i, a) = p.cols[j][0];
                        let side = if (p.cost[j] > 0.0) == (a > 0.0) { p.row_lo[i] } else { p.row_up[i] };
                        [lo[j], up[j]].iter().all(|&v| !v.is_finite() || integral(v)) && rest(i, a).is_some_and(|c| !side.is_finite() || integral((side - c) / a))
                    });
                if ok {
                    mark[j] = true;
                    changed = true;
                }
            }
            if !changed {
                return mark;
            }
        }
    };
    let cnt = |m: &[bool]| (0..n).filter(|&j| m[j] && !p.is_int[j] && free(j)).count();
    let (pr, prd, prf, prdf) = (implied(false, false), implied(true, false), implied(false, true), implied(true, true));
    let pr01 = (0..n).filter(|&j| prf[j] && !p.is_int[j] && free(j) && up[j] - lo[j] == 1.0).count();
    let cont_free = (0..n).filter(|&j| !p.is_int[j] && free(j)).count();
    // 連続列で実質 0-1: [0,1] の連続列が、固定でない列がちょうど 2 本の等式で、係数の絶対値が同じ 0-1 の整数列と結ばれている
    let bin = |k: usize| p.is_int[k] && lo[k] == 0.0 && up[k] == 1.0;
    let cont01 = (0..n)
        .filter(|&j| {
            !p.is_int[j] && lo[j] == 0.0 && up[j] == 1.0 && p.cols[j].iter().any(|&(i, a)| {
                if p.row_lo[i] != p.row_up[i] {
                    return false;
                }
                let others: Vec<(usize, f64)> = p.rows[i].iter().copied().filter(|&(k, _)| k != j && free(k)).collect();
                others.len() == 1 && bin(others[0].0) && (others[0].1.abs() - a.abs()).abs() <= 1e-9 * a.abs()
            })
        })
        .count();
    // 表を作った時点より後に [0,1] に締まった整数列 (表を作った時点では 0-1 でなかった)
    let late01 = base.map_or(0, |(bl, bu)| (0..n).filter(|&j| bin(j) && !(bl[j] == 0.0 && bu[j] == 1.0)).count());
    let late_w1 = base.map_or(0, |(bl, bu)| (0..n).filter(|&j| p.is_int[j] && free(j) && up[j] - lo[j] == 1.0 && lo[j] != 0.0 && bu[j] - bl[j] > 1.0).count());
    eprintln!(
        "INTCENSUS {{\"at\":\"{tag}\",\"n\":{n},\"m\":{},\"int_free\":{},\"bin01\":{b01},\"w1_lo_nz\":{w1nz},\"w2\":{w2},\"w3\":{w3},\"wide\":{wide},\"cont_free\":{cont_free},\"impl_primal\":{},\"impl_primal_dual\":{},\"impl_primal_fixc\":{},\"impl_primal_dual_fixc\":{},\"impl_primal_fixc_w1\":{pr01},\"cont01_linked\":{cont01},\"late01\":{late01},\"late_w1_lo_nz\":{late_w1}}}",
        p.m,
        (0..n).filter(|&j| p.is_int[j] && free(j)).count(),
        cnt(&pr),
        cnt(&prd),
        cnt(&prf),
        cnt(&prdf)
    );
}

/// 診断 `ENOMOTO_MIP_DEBUG_CLQACT` (CLQACT の数え上げ、analysis/clqprb_20261112.md §10): 前処理の後の問題と含意 (`conflict_edges`) で
/// 衝突グラフを作り、行ごと・向きごと (`a x <= b` の形) に 0-1 の項の文字を寄与の大きい順に貪欲にクリークに分け、クリークごとの寄与を
/// 「最大の 1 つ」にしたとき、(1) 最大の活動量が下がる行、(2) それで冗長になる行、(3) 係数の締め付け (0-1 列 x_k を 0 にしたとき
/// 行が冗長になる) が新しく効く係数、(4) 最小の活動量が上がる行、(5) それで境界が締まる列 (0-1 列の固定を含む) を数え、
/// `CLQACT {json}` の 1 行を出す (求解は変えない)。文字の数が `ENOMOTO_T_MIP_CLQACT_MAXLITS` (既定 1000) を超える行は見ない
pub(crate) fn clqact_census(prob: &MipProblem, tag: &str) {
    let t0 = std::time::Instant::now();
    let n = prob.n;
    let (lo, up) = (&prob.col_lo, &prob.col_up);
    let binary: Vec<bool> = (0..n).map(|j| prob.is_int[j] && lo[j] == 0.0 && up[j] == 1.0).collect();
    let g = clique::CliqueGraph::build_with(n, &prob.rows, &prob.row_lo, &prob.row_up, &binary, lo, up, &prob.conflict_edges);
    let maxlits = tunable!("ENOMOTO_T_MIP_CLQACT_MAXLITS", 1000usize, usize);
    // 文字と重み (正) の列を貪欲にクリークに分け、(クリークごとの最大の和, 文字ごとの「その文字を除いたときの和の減り」) を返す
    // `own`: この行 (の同じ向き) 自身が 2 文字の衝突を導く余裕 (重みの和がこれを超える組は行そのものから出る組なので使わない。
    // 使うと集合詰め込みの行が自分の辺で冗長に見える)
    let partition = |lits: &mut Vec<(f64, u32)>, own: f64| -> (f64, Vec<f64>) {
        lits.sort_by(|a, b| b.0.total_cmp(&a.0));
        let mut cls: Vec<Vec<usize>> = Vec::new();
        let mut of = vec![0usize; lits.len()];
        for (q, &(w, l)) in lits.iter().enumerate() {
            let mut put = None;
            for (c, cl) in cls.iter().enumerate().take(64) {
                if cl.iter().all(|&o| w + lits[o].0 <= own && g.adjacent(l, lits[o].1)) {
                    put = Some(c);
                    break;
                }
            }
            match put {
                Some(c) => {
                    cls[c].push(q);
                    of[q] = c;
                }
                None => {
                    of[q] = cls.len();
                    cls.push(vec![q]);
                }
            }
        }
        // 重みの大きい順に入れたので、クリークの先頭が最大、2 番目が次
        let total: f64 = cls.iter().map(|cl| lits[cl[0]].0).sum();
        let dec: Vec<f64> = (0..lits.len())
            .map(|q| {
                let cl = &cls[of[q]];
                if cl[0] == q { lits[q].0 - cl.get(1).map_or(0.0, |&o| lits[o].0) } else { 0.0 }
            })
            .collect();
        (total, dec)
    };
    let (mut rows_max, mut rows_red, mut coefs, mut rows_min, mut bnd_cont, mut bnd_int, mut fix_bin, mut skipped) = (0usize, 0usize, 0usize, 0usize, 0usize, 0usize, 0usize, 0usize);
    let mut seen_red = vec![false; prob.m];
    for (i, r) in prob.rows.iter().enumerate() {
        for (sign, b, b_other) in [(1.0, prob.row_up[i], -prob.row_lo[i]), (-1.0, -prob.row_lo[i], prob.row_up[i])] {
            if !b.is_finite() {
                continue;
            }
            let tol = 1e-9 * (1.0 + b.abs());
            // 最大の活動量: 0-1 の項は「寄与が増える文字」(a > 0 なら x、a < 0 なら 1 - x) と増分 |a|、ほかの列は端
            let (mut base_max, mut base_min, mut oth_span, mut fin) = (0.0, 0.0, 0.0, true);
            let (mut up_lits, mut dn_lits): (Vec<(f64, u32)>, Vec<(f64, u32)>) = (Vec::new(), Vec::new());
            let mut other: Vec<(usize, f64)> = Vec::new();
            for &(j, a0) in r {
                let a = sign * a0;
                if lo[j] == up[j] {
                    base_max += a * lo[j];
                    base_min += a * lo[j];
                } else if binary[j] {
                    if a > 0.0 {
                        up_lits.push((a, 2 * j as u32));
                        dn_lits.push((a, 2 * j as u32 + 1));
                        base_min += a;
                    } else {
                        up_lits.push((-a, 2 * j as u32 + 1));
                        dn_lits.push((-a, 2 * j as u32));
                        base_max += a;
                    }
                } else {
                    let (mx, mn) = if a > 0.0 { (a * up[j], a * lo[j]) } else { (a * lo[j], a * up[j]) };
                    if !mx.is_finite() || !mn.is_finite() {
                        fin = false;
                    }
                    base_max += mx;
                    base_min += mn;
                    oth_span += mx - mn;
                    other.push((j, a));
                }
            }
            if !fin || up_lits.len() < 2 {
                continue;
            }
            if up_lits.len() > maxlits {
                skipped += 1;
                continue;
            }
            let old_up: f64 = up_lits.iter().map(|t| t.0).sum();
            // この向きで行自身が導く組: 文字を全部偽・ほかの列を最小の端にした活動量 (base_max - oth_span) からの余裕を重みの和が超える組
            let own_up = b - (base_max - oth_span) + tol;
            let (new_up, dec_up) = partition(&mut up_lits, own_up);
            let (max_old, max_new) = (base_max + old_up, base_max + new_up);
            if max_new < max_old - tol {
                rows_max += 1;
                if max_new <= b + tol && max_old > b + tol && !seen_red[i] {
                    rows_red += 1;
                    seen_red[i] = true;
                }
                // 係数の締め付け: 文字 l を偽にしたときの最大の活動量が b を下回れば、l の係数を減らせる (新しく効くものだけ)
                if max_new > b + tol {
                    for (q, &(w, _)) in up_lits.iter().enumerate() {
                        let old_wo = max_old - w;
                        let new_wo = max_new - dec_up[q];
                        if new_wo < b - tol && old_wo >= b - tol {
                            coefs += 1;
                        }
                    }
                }
            }
            // 最小の活動量: 0-1 の項は「寄与が減る文字」と減り |a| (base_min は全部が増える側の値)
            let old_dn: f64 = dn_lits.iter().map(|t| t.0).sum();
            // 減る側の文字の組は、逆の向き (-a x <= b_other) から出うる。その向きの最小の活動量は -(この向きの最大の活動量)
            let own_dn = if b_other.is_finite() { b_other + base_min + oth_span + tol } else { f64::INFINITY };
            let (new_dn, dec_dn) = partition(&mut dn_lits, own_dn);
            let (min_old, min_new) = (base_min - old_dn, base_min - new_dn);
            if min_new > min_old + tol {
                rows_min += 1;
                for &(j, a) in &other {
                    // a x_j <= b - (min - a の端)
                    let cmin = if a > 0.0 { a * lo[j] } else { a * up[j] };
                    let (bo, bn) = ((b - (min_old - cmin)) / a, (b - (min_new - cmin)) / a);
                    let improved = if a > 0.0 { bn < bo - 1e-9 * (1.0 + bo.abs()) && domain::tighter(true, bn, up[j], 1e-9) } else { bn > bo + 1e-9 * (1.0 + bo.abs()) && domain::tighter(false, bn, lo[j], 1e-9) };
                    if improved {
                        if prob.is_int[j] { bnd_int += 1 } else { bnd_cont += 1 }
                    }
                }
                // 0-1 列: 文字 l を真 (寄与 +w) にすると最小の活動量が b を超えるなら固定できる (新しく効くものだけ)
                for (q, &(w, _)) in dn_lits.iter().enumerate() {
                    // dn_lits の文字 l の補を真にすると寄与が w 増える: 最小の活動量は (l を除いた最小) + w
                    let old_with = min_old + w;
                    let new_with = min_new + dec_dn[q];
                    if new_with > b + tol && old_with <= b + tol {
                        fix_bin += 1;
                    }
                }
            }
        }
    }
    eprintln!(
        "CLQACT {{\"at\":\"{tag}\",\"m\":{},\"edges\":{},\"rows_max_down\":{rows_max},\"rows_redundant\":{rows_red},\"coefs_tighten\":{coefs},\"rows_min_up\":{rows_min},\"bounds_cont\":{bnd_cont},\"bounds_int\":{bnd_int},\"fix_bin\":{fix_bin},\"rows_skipped\":{skipped},\"secs\":{:.2}}}",
        prob.m,
        g.num_edges(),
        t0.elapsed().as_secs_f64()
    );
}

/// 診断 `ENOMOTO_MIP_DEBUG_CLQTAB` (クリーク表の持ち方の見直しの数え上げ、analysis/clqprb_20261112.md §11): 前処理の後の問題で、
/// 衝突グラフ ([`clique::CliqueGraph`]) の辺の数・作る時間・行の上限で落ちる行と組、含意の組 (`conflict_edges`) のうち行の辺と重なる数、
/// 残りの含意の組を貪欲にクリークにまとめたときの個数と総文字数を数え、`CLQTAB {json}` の 1 行を出す (求解は変えない)
pub(crate) fn clqtab_census(prob: &MipProblem, tag: &str) {
    let n = prob.n;
    let (lo, up) = (&prob.col_lo, &prob.col_up);
    let binary: Vec<bool> = (0..n).map(|j| prob.is_int[j] && lo[j] == 0.0 && up[j] == 1.0).collect();
    let t0 = std::time::Instant::now();
    let g = clique::CliqueGraph::build_with(n, &prob.rows, &prob.row_lo, &prob.row_up, &binary, lo, up, &prob.conflict_edges);
    let t_full = t0.elapsed().as_secs_f64();
    let t1 = std::time::Instant::now();
    let g0 = clique::CliqueGraph::build(n, &prob.rows, &prob.row_lo, &prob.row_up, &binary, lo, up);
    let t_rows = t1.elapsed().as_secs_f64();
    let cap = clique::CliqueGraph::row_cap_stats(&prob.rows, &prob.row_lo, &prob.row_up, &binary, lo, up);
    // 含意の組 (重複・固定の列・同じ列を除く)
    let mut imp: Vec<(u32, u32)> = prob
        .conflict_edges
        .iter()
        .filter(|&&(a, b)| a / 2 != b / 2 && binary[(a / 2) as usize] && binary[(b / 2) as usize])
        .map(|&(a, b)| (a.min(b), a.max(b)))
        .collect();
    imp.sort_unstable();
    imp.dedup();
    let n_imp = imp.len();
    let rest: Vec<(u32, u32)> = imp.iter().copied().filter(|&(a, b)| !g0.adjacent(a, b)).collect();
    let n_rest = rest.len();
    // 残りの組を貪欲にクリークにまとめる: 次数の大きい文字から、まだ覆っていない隣を全体のグラフ g で互いに隣なものから足していく
    let t2 = std::time::Instant::now();
    let mut adj: crate::fixhash::HashMap<u32, Vec<u32>> = crate::fixhash::HashMap::default();
    for &(a, b) in &rest {
        adj.entry(a).or_default().push(b);
        adj.entry(b).or_default().push(a);
    }
    let rest_set: crate::fixhash::HashSet<(u32, u32)> = rest.iter().copied().collect();
    let mut covered: crate::fixhash::HashSet<(u32, u32)> = crate::fixhash::HashSet::with_capacity_and_hasher(n_rest, Default::default());
    let mut order: Vec<u32> = adj.keys().copied().collect();
    order.sort_by_key(|u| (std::cmp::Reverse(adj[u].len()), *u));
    let (mut n_cl, mut n_lits, mut max_cl, mut timed_out) = (0usize, 0usize, 0usize, false);
    let key = |a: u32, b: u32| (a.min(b), a.max(b));
    let tmax = tunable!("ENOMOTO_T_MIP_CLQTAB_TIME", 60.0, f64);
    'outer: for &u in &order {
        loop {
            if t2.elapsed().as_secs_f64() > tmax {
                timed_out = true;
                break 'outer;
            }
            let nb: Vec<u32> = adj[&u].iter().copied().filter(|&v| !covered.contains(&key(u, v))).collect();
            if nb.is_empty() {
                break;
            }
            let mut cl = vec![u, nb[0]];
            for &w in &nb[1..] {
                if cl.len() >= 256 {
                    break;
                }
                if cl[1..].iter().all(|&c| g.adjacent(w, c)) {
                    cl.push(w);
                }
            }
            let mut newly = 0usize;
            for x in 0..cl.len() {
                for y in (x + 1)..cl.len() {
                    let k = key(cl[x], cl[y]);
                    if rest_set.contains(&k) && covered.insert(k) {
                        newly += 1;
                    }
                }
            }
            if newly == 0 {
                // 進まない (覆いの印が rest にない組だけ): u の残りを 1 組ずつ覆う
                for &v in &nb {
                    covered.insert(key(u, v));
                    n_cl += 1;
                    n_lits += 2;
                }
                break;
            }
            n_cl += 1;
            n_lits += cl.len();
            max_cl = max_cl.max(cl.len());
        }
    }
    eprintln!(
        "CLQTAB {{\"at\":\"{tag}\",\"n_bin\":{},\"edges_full\":{},\"edges_rows\":{},\"build_full_s\":{t_full:.2},\"build_rows_s\":{t_rows:.2},\"adj_mb\":{:.1},\"rows_over_edges\":{},\"pairs_over_edges\":{},\"row_pairs_total\":{},\"impl_pairs\":{n_imp},\"impl_not_rows\":{n_rest},\"impl_cliques\":{n_cl},\"impl_clique_lits\":{n_lits},\"impl_clique_max\":{max_cl},\"cover_s\":{:.2},\"cover_timeout\":{timed_out}}}",
        binary.iter().filter(|&&b| b).count(),
        g.num_edges(),
        g0.num_edges(),
        (g.num_edges() * 2 * 4) as f64 / 1e6,
        cap[0],
        cap[1],
        cap[2],
        t2.elapsed().as_secs_f64()
    );
}

/// 文字と重み (正) の並びを、衝突グラフ `g` で重みの大きい順に貪欲にクリークに分ける (1 文字あたり先頭 64 個のクリークまで試す)。
/// 重みの和が `own` を超える組は使わない (行そのものから出る組)。(クリークごとの最大の和, 文字ごとの「その文字を除いたときの和の減り」)。
/// `lits` は重みの降順に並べ替える
fn clq_partition(g: &clique::CliqueGraph, lits: &mut [(f64, u32)], own: f64) -> (f64, Vec<f64>) {
    lits.sort_by(|a, b| b.0.total_cmp(&a.0));
    let mut cls: Vec<Vec<usize>> = Vec::new();
    let mut of = vec![0usize; lits.len()];
    for (q, &(w, l)) in lits.iter().enumerate() {
        let mut put = None;
        for (c, cl) in cls.iter().enumerate().take(64) {
            if cl.iter().all(|&o| w + lits[o].0 <= own && g.adjacent(l, lits[o].1)) {
                put = Some(c);
                break;
            }
        }
        match put {
            Some(c) => {
                cls[c].push(q);
                of[q] = c;
            }
            None => {
                of[q] = cls.len();
                cls.push(vec![q]);
            }
        }
    }
    let total: f64 = cls.iter().map(|cl| lits[cl[0]].0).sum();
    let dec: Vec<f64> = (0..lits.len())
        .map(|q| {
            let cl = &cls[of[q]];
            if cl[0] == q { lits[q].0 - cl.get(1).map_or(0.0, |&o| lits[o].0) } else { 0.0 }
        })
        .collect();
    (total, dec)
}

/// 試作 `ENOMOTO_MIP_CLQACT` (既定では使わない。analysis/clqprb_20261112.md §12): 前処理の後の問題で、行の活動量にクリーク分割を使って
/// (1) 片側の行の 0-1 列の係数を締め (x_k の文字を偽にしたときの最大の活動量が右辺を下回るなら、その差 d だけ係数と右辺を減らす)、
/// (2) 連続列・一般の整数列の境界を締める (最小の活動量から)。行は消さない。
/// 使う衝突の組は前処理の後の**元の行**から出る組 ([`clique::CliqueGraph::build`]) で、締める行そのものから出る組は使わない
/// (プロービングの含意は出どころが分からないので使わない)。係数を締めても行から出る組は減らない (右辺と係数が同じだけ減るので、
/// 含む組は同じ、含まない組は増えるだけ) ので、ほかの行の元の組はずっと成り立ち、順にかけても整数の実行可能な点の集合は変わらない。
/// (締めた係数の数, 締めた境界の数) を返す
pub(crate) fn clqact_tighten(prob: &mut MipProblem, verbose: bool) -> (usize, usize) {
    let t0 = std::time::Instant::now();
    let n = prob.n;
    let binary: Vec<bool> = (0..n).map(|j| prob.is_int[j] && prob.col_lo[j] == 0.0 && prob.col_up[j] == 1.0).collect();
    let g = clique::CliqueGraph::build(n, &prob.rows, &prob.row_lo, &prob.row_up, &binary, &prob.col_lo, &prob.col_up);
    let maxlits = tunable!("ENOMOTO_T_MIP_CLQACT_MAXLITS", 1000usize, usize);
    let (mut ncoef, mut nbnd) = (0usize, 0usize);
    // 行 i の `sign * a x <= b` の形について、(固定・0-1 以外の列の (列, 符号つき係数), 増える側の文字, 減る側の文字, 0-1 以外の列の幅の和, 文字が全部偽の最大の活動量, 最小の活動量) を作る
    #[allow(clippy::type_complexity)]
    let parts = |prob: &MipProblem, i: usize, sign: f64| -> Option<(Vec<(usize, f64)>, Vec<(f64, u32)>, Vec<(f64, u32)>, f64, f64, f64)> {
        let (lo, up) = (&prob.col_lo, &prob.col_up);
        let (mut base_max, mut base_min, mut span) = (0.0, 0.0, 0.0);
        let (mut ul, mut dl, mut other) = (Vec::new(), Vec::new(), Vec::new());
        for &(j, a0) in &prob.rows[i] {
            let a = sign * a0;
            if lo[j] == up[j] {
                base_max += a * lo[j];
                base_min += a * lo[j];
            } else if binary[j] {
                if a > 0.0 {
                    ul.push((a, 2 * j as u32));
                    dl.push((a, 2 * j as u32 + 1));
                    base_min += a;
                } else {
                    ul.push((-a, 2 * j as u32 + 1));
                    dl.push((-a, 2 * j as u32));
                    base_max += a;
                }
            } else {
                let (mx, mn) = if a > 0.0 { (a * up[j], a * lo[j]) } else { (a * lo[j], a * up[j]) };
                if !mx.is_finite() || !mn.is_finite() {
                    return None;
                }
                base_max += mx;
                base_min += mn;
                span += mx - mn;
                other.push((j, a));
            }
        }
        (ul.len() >= 2 && ul.len() <= maxlits).then_some((other, ul, dl, span, base_max, base_min))
    };
    for i in 0..prob.m {
        // (1) 係数の締め付け (片側の行だけ)
        let side = match (prob.row_lo[i].is_finite(), prob.row_up[i].is_finite()) {
            (false, true) => Some(1.0),
            (true, false) => Some(-1.0),
            _ => None,
        };
        if let Some(sign) = side {
            for _ in 0..32 {
                let b = if sign > 0.0 { prob.row_up[i] } else { -prob.row_lo[i] };
                let tol = 1e-9 * (1.0 + b.abs());
                let Some((_, mut ul, _, span, base_max, _)) = parts(prob, i, sign) else { break };
                let (tot, dec) = clq_partition(&g, &mut ul, b - (base_max - span) + tol);
                let max_new = base_max + tot;
                if max_new <= b + tol {
                    break;
                }
                // 締め幅 d = b - (l を偽にしたときの最大の活動量) が最大の文字
                let best = (0..ul.len()).map(|q| (b - (max_new - dec[q]), q)).filter(|&(d, q)| d > 1e-6 * (1.0 + b.abs()) && d < ul[q].0 - 1e-9).max_by(|x, y| x.0.total_cmp(&y.0));
                let Some((d, q)) = best else { break };
                let l = ul[q].1;
                let j = (l / 2) as usize;
                let pos_lit = l % 2 == 0; // 文字が x_j (符号つき係数 > 0) か 1 - x_j (< 0) か
                // 符号つきの形で: x_j の文字なら a' = a - d、b' = b - d。1 - x_j の文字なら a' = a + d、b は同じ
                let k = prob.rows[i].iter().position(|t| t.0 == j).unwrap();
                let a_signed = sign * prob.rows[i][k].1;
                let (a2, b2) = if pos_lit { (a_signed - d, b - d) } else { (a_signed + d, b) };
                prob.rows[i][k].1 = sign * a2;
                if let Some(e) = prob.cols[j].iter_mut().find(|e| e.0 == i) {
                    e.1 = sign * a2;
                }
                if sign > 0.0 {
                    prob.row_up[i] = b2;
                } else {
                    prob.row_lo[i] = -b2;
                }
                ncoef += 1;
            }
        }
        // (2) 0-1 以外の列の境界 (両方の向き)
        for (sign, b, b_other) in [(1.0, prob.row_up[i], -prob.row_lo[i]), (-1.0, -prob.row_lo[i], prob.row_up[i])] {
            if !b.is_finite() {
                continue;
            }
            let Some((other, _, mut dl, span, _, base_min)) = parts(prob, i, sign) else { continue };
            if other.is_empty() {
                continue;
            }
            let old_dn: f64 = dl.iter().map(|t| t.0).sum();
            let own_dn = if b_other.is_finite() { b_other + base_min + span + 1e-9 * (1.0 + b_other.abs()) } else { f64::INFINITY };
            let (new_dn, _) = clq_partition(&g, &mut dl, own_dn);
            let min_new = base_min - new_dn;
            if min_new <= base_min - old_dn + 1e-9 * (1.0 + b.abs()) {
                continue;
            }
            for &(j, a) in &other {
                let cmin = if a > 0.0 { a * prob.col_lo[j] } else { a * prob.col_up[j] };
                let v = (b - (min_new - cmin)) / a;
                if a > 0.0 {
                    let mut nv = v + 1e-9 * (1.0 + v.abs());
                    if prob.is_int[j] {
                        nv = problem::int_up(v);
                    }
                    if domain::tighter(true, nv, prob.col_up[j], 1e-7) && nv >= prob.col_lo[j] {
                        prob.col_up[j] = nv;
                        nbnd += 1;
                    }
                } else {
                    let mut nv = v - 1e-9 * (1.0 + v.abs());
                    if prob.is_int[j] {
                        nv = problem::int_lo(v);
                    }
                    if domain::tighter(false, nv, prob.col_lo[j], 1e-7) && nv <= prob.col_up[j] {
                        prob.col_lo[j] = nv;
                        nbnd += 1;
                    }
                }
            }
        }
    }
    if verbose {
        eprintln!("MIP: presolve: CLQACT tightened {ncoef} coefficients and {nbnd} bounds ({} edges from rows, {:.2}s)", g.num_edges(), t0.elapsed().as_secs_f64());
    }
    (ncoef, nbnd)
}

/// [`clqact_tighten`] を使うか (`ENOMOTO_MIP_CLQACT`)。
pub(crate) fn clqact_on() -> bool {
    env_str!("ENOMOTO_MIP_CLQACT").is_some_and(|v| v != "0")
}

thread_local! {
    /// 最後の [`probe`] の成果 (固定, 締め付け, 同値な組)
    static PROBE_GAIN: std::cell::Cell<(usize, usize, usize)> = const { std::cell::Cell::new((0, 0, 0)) };
}

/// `ENOMOTO_MIP_EFFFIX` の `p`: プロービングの試しの後始末の (列, 側) の表 (鍵 q = 2k + 側)。値は 2 組 (x_j = 0 と x_j = 1 の分岐)、
/// 世代印で毎回の消去を省き、触れた鍵だけを並べ替えて鍵の順に取り出す (HashMap + [`hm_entries`] の鍵の順と同じ)
#[derive(Default)]
struct ProbeBook {
    v0: Vec<f64>,
    v1: Vec<f64>,
    s0: Vec<u32>,
    s1: Vec<u32>,
    ep: u32,
    keys: Vec<usize>,
}

impl ProbeBook {
    /// 新しい試しを始める (`n` 列)
    fn begin(&mut self, n: usize) {
        if self.v0.len() < 2 * n {
            self.v0.resize(2 * n, 0.0);
            self.v1.resize(2 * n, 0.0);
            self.s0.resize(2 * n, 0);
            self.s1.resize(2 * n, 0);
        }
        if self.ep == u32::MAX {
            self.s0.iter_mut().for_each(|x| *x = 0);
            self.s1.iter_mut().for_each(|x| *x = 0);
            self.ep = 0;
        }
        self.ep += 1;
        self.keys.clear();
    }
    /// 1 組目に値を置く (同じ鍵は後の値で上書き、HashMap の insert と同じ)
    fn set0(&mut self, q: usize, v: f64) {
        if self.s0[q] != self.ep {
            self.s0[q] = self.ep;
            self.keys.push(q);
        }
        self.v0[q] = v;
    }
    /// 2 組目に値を置く (上書き)
    fn set1(&mut self, q: usize, v: f64) {
        self.s1[q] = self.ep;
        self.v1[q] = v;
    }
    /// 1 組目で、上限 (`upper`) なら小さい方・下限なら大きい方を残す (HashMap の entry().or_insert と同じ畳み方)
    fn fold(&mut self, q: usize, v: f64, upper: bool) {
        if self.s0[q] != self.ep {
            self.s0[q] = self.ep;
            self.keys.push(q);
            self.v0[q] = v;
        }
        let e = self.v0[q];
        self.v0[q] = if upper { e.min(v) } else { e.max(v) };
    }
    /// 1 組目の (鍵, 値) を鍵の順に
    fn entries(&mut self) -> Vec<((usize, bool), f64)> {
        self.keys.sort_unstable();
        self.keys.iter().map(|&q| ((q / 2, q & 1 == 1), self.v0[q])).collect()
    }
    /// 1 組目の鍵の順に (列, 側, 1 組目の値, 2 組目の同じ側, 2 組目の反対側)
    fn items(&mut self) -> Vec<(usize, bool, f64, Option<f64>, Option<f64>)> {
        self.keys.sort_unstable();
        let g1 = |q: usize| (self.s1[q] == self.ep).then(|| self.v1[q]);
        self.keys.iter().map(|&q| (q / 2, q & 1 == 1, self.v0[q], g1(q), g1(q ^ 1))).collect()
    }
}

thread_local! {
}

/// `ENOMOTO_MIP_PREMARG` (2026-12-03 から既定 `rdg`、2026-12-05 から既定 `rdgcvs` (analysis/regress_20261205/kasai.md 6 節)、`=rdg` で前の既定、`=0`・`off` で使わない。利用者の承認、P の candp の `pre`。analysis/longpre_20261202): 前処理のかけ直し (疎化・双対の等式・プロービングの後のかけ直し・
/// 支配の固定の後など、同じ求解の前処理の中) で、前の回が成果 0 だった重い段を、その後の変化が「行の書き直しと列の範囲を狭めること」だけなら
/// 回さない。値の文字:
/// - `r`: プロービング ([`probe`]、中の列挙を含む)。前の回の含意・含意による境界はそのまま使う (狭めた問題でも成り立つ)。
/// - `d`: 支配される 0-1 列の固定 ([`dominated_binary_fixings`])。前の回に固定が 0 (または少なくて捨てた) なら回さない。
/// - `c`・`v`・`s` (2026-12-05 から既定、analysis/regress_20261205/kasai.md 6 節): `g` の前処理の最後の疎化の後のかけ直しの判定の直しだった。
///   最後の疎化は 2026-12-12 に片付けたので働かない (1 列以下に縮んだ行を境界に換えるのは [`proprow`] の `s` が [`sparsify_unit_rows`] で行う)。
/// - `f`: 確かめ用。`r` で、成果のあった回の含意も控えて使い回す (省く道を fuzz で通す)。
/// - `g`: 一般の形 (analysis/longpre_20261202 3 節)。繰り返す段の次の回の見込みの効率 (見込みの得 ÷ 見込みの手間) が、その段を除いた
///   前処理の限界の効率 ([`premarg::marginal_except`]: 手間を払って成果を出した段の効率の最小) を下回れば回さない。得の単位は外した非零。
///   - 疎化の後のかけ直し: 得 = 疎化で減った非零、手間 = ここまでの前処理の手間 (かけ直しは前処理全体)。回さなければ疎化する前の問題を使う。
///   - プロービングの後の 2 回目からのかけ直し ([`represolve_after_probe`]): 得 = 直前のプロービングが新たに固定した列の非零、
///     手間 = 今のかけ直し (1 回目。2 回目はその中から呼ばれる) がここまでに使った手間。
///   記録 ([`premarg`] の部品、JhRi のくくり出しと共有) は `g` のときも始める。
///
/// 根拠は限界の効率: 成果 0 の段の効率は 0 で、前処理のどの段の効率よりも低い。行の書き直し・列の範囲の狭まりで新しく見つかる分は
/// あり得るが、かけ直しのきっかけ (疎化で 1〜120 行、固定 0〜13 列) は小さく、段の手間 (supportcase6 でプロービング 7 秒・支配 2 秒) に見合わない。
/// 新しい閾値は置かない (判定は「成果 0」と「狭めたか」の真偽だけ)。再スタートの前処理には使わない (カットの行で含意が増える。probrep の 2 節)
/// 疎化 ([`proprow`] の `s` の (a)) の後の行のうち、非零が 1 本以下の行を列の境界に換える (前は前処理の最後の疎化の `PREMARG` の `s`)。返り値は (下限, 上限, 残す行の印)。
/// 非零 0 の行が破れる・境界が交差する (許容誤差 [`domain::FEASTOL`] を越えて) なら `None` (前の形 = 疎化する前の問題を使う)。
/// 整数列の境界は許容誤差の内で切り上げ・切り捨てる ([`domain::Domain::tighten_lower`] と同じ丸め)
fn sparsify_unit_rows(col_lo: &[f64], col_up: &[f64], is_int: &[bool], rows: &[Vec<(usize, f64)>], row_lo: &[f64], row_up: &[f64]) -> Option<(Vec<f64>, Vec<f64>, Vec<bool>)> {
    let tol = domain::FEASTOL;
    let (mut lo, mut up) = (col_lo.to_vec(), col_up.to_vec());
    let mut keep = vec![true; rows.len()];
    for (i, r) in rows.iter().enumerate() {
        let nz: Vec<&(usize, f64)> = r.iter().filter(|e| e.1 != 0.0).collect();
        match nz.len() {
            0 => {
                if row_lo[i] > tol || row_up[i] < -tol {
                    return None;
                }
                keep[i] = false;
            }
            1 => {
                let (j, a) = *nz[0];
                let (mut l, mut u) = (row_lo[i] / a, row_up[i] / a);
                if a < 0.0 {
                    std::mem::swap(&mut l, &mut u);
                }
                if is_int[j] {
                    l = (l - tol).ceil();
                    u = (u + tol).floor();
                }
                if l > lo[j] {
                    lo[j] = l;
                }
                if u < up[j] {
                    up[j] = u;
                }
                if lo[j] > up[j] + tol {
                    return None;
                }
                if lo[j] > up[j] {
                    // すれ違いは両方の端の丸めの誤差で、正しい値は両端の間のどこか。片端に固定すると、その誤差を係数の大きい行が読んで正しい点を
                    // 切る (幅 2.2e-9 の列 × 係数 1001 の行で、正しい 0-1 の値を「不可能」とした。scripts/lp_fuzz_wide.py の MIP の種 5001538)。
                    // 両端を入れ替えた狭い区間で残す (行を緩めた上での固定は [`fix_tiny_width_columns`])。`ENOMOTO_T_UNITROW_SWAP=0` で以前の形
                    if !is_int[j] && tunable!("ENOMOTO_T_UNITROW_SWAP", 1usize, usize) != 0 {
                        std::mem::swap(&mut lo[j], &mut up[j]);
                    } else {
                        up[j] = lo[j];
                    }
                }
                keep[i] = false;
            }
            _ => {}
        }
    }
    Some((lo, up, keep))
}

/// 2026-12-08 から既定に `p` (FJ のスレッドの前処理に主の成果 0 の記録を渡す、[`premarg_handoff`]) を足した。`rdgcvs` で前の既定
pub(crate) fn premarg(c: char) -> bool {
    env_def!("ENOMOTO_MIP_PREMARG", "rdgcvsp").is_some_and(|v| v.contains(c))
}

/// [`premarg`] の `g`: 段の手間 ([`premarg::cost_since`]: このスレッドの手間と、窓のスレッドの手間の和)
fn premarg_cost(m0: (f64, f64)) -> f64 {
    premarg::cost_since(m0)
}

/// [`premarg`]: 問題 `p` が、控えた列の状態 (列の数・整数の印 (と目的係数) が同じ) の範囲を狭めたものか
/// `cost` が `None` なら目的係数は比べない (プロービングの含意は実行可能集合だけから決まる。かけ直しの前処理は等式で目的係数をずらすことがあり、
/// supportcase6 では疎化の後のかけ直しで 701 列の係数が変わる)。支配の固定は目的係数を使うので比べる
fn premarg_restricts(n: usize, cost: Option<&[f64]>, is_int: &[bool], lo: &[f64], up: &[f64], p: &MipProblem) -> bool {
    p.n == n && cost.is_none_or(|c| p.cost == c) && p.is_int == is_int && (0..n).all(|j| p.col_lo[j] >= lo[j] && p.col_up[j] <= up[j])
}

/// [`PREMARG_DOM`] の列の状態 (n, 目的, 整数の印, 下限, 上限)
type PremargDom = (usize, Vec<f64>, Vec<bool>, Vec<f64>, Vec<f64>);

thread_local! {
    /// [`premarg`] の `g`: 走っているプロービングの後のかけ直しの始め ([`premarg::now`])。入れ子の順
    static PM_REPRESOLVE: std::cell::RefCell<Vec<(f64, f64)>> = const { std::cell::RefCell::new(Vec::new()) };
    /// [`premarg`] の `d`: この求解の前処理で、最後の支配の固定が 0 (捨てたものを含む) だったなら、そのときの列の状態 (n, 目的, 整数の印, 下限, 上限)
    static PREMARG_DOM: std::cell::RefCell<Option<PremargDom>> = const { std::cell::RefCell::new(None) };
}

thread_local! {
    /// [`premarg`] の `p`: このスレッドの最後の前処理の記録 ([`PREMARG_DOM`]) を、同じ問題に前処理をかけ直す別のスレッド
    /// (FJ のスレッドの FJ_P3) に渡してよいか (外側の最初の求解の前処理で、尺度が恒等のときだけ真)
    static PM_HANDOFF_OK: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// [`premarg`] の `p` で別のスレッドに渡す、前処理の成果 0 の記録 ([`premarg_handoff`]・[`premarg_install`])
pub(super) struct PmHandoff {
    dom: PremargDom,
}

/// `ENOMOTO_MIP_PREMARG` の `p` (analysis/ticksdl_20261208、親 HEAD5 の依頼の案 4「前処理のかけ直しで、前の回の成果が 0 の重い段を飛ばす」):
/// FJ のスレッドは、主の前処理の後の問題に前処理 (FJ_P3、[`fj_p3_problem`]) をもう一度かける。支配の固定の「前の回が成果 0」の記録
/// ([`PREMARG_DOM`]) はスレッドごとなので、FJ のスレッドは主で成果 0 だった重い段を初めから回し直していた
/// (eilA101-2 12.5 秒・s250r10 10.9 秒・supportcase6 10.6 秒・kasavu 7.9 秒、行も列もほとんど減らない)。主の記録を写して渡せば、`d` の判定
/// (前の回が成果 0 で、その後は列の範囲が狭まっただけ) がそのまま働く。新しい閾値はない。
/// 主の外側の最初の求解の前処理の後で、尺度が恒等のときだけ渡す (含意による境界の値を、尺度の違う空間で使わないため)
pub(super) fn premarg_handoff() -> Option<PmHandoff> {
    if !premarg('p') || !PM_HANDOFF_OK.with(|f| f.get()) {
        return None;
    }
    PREMARG_DOM.with(|c| c.borrow().clone()).map(|dom| PmHandoff { dom })
}

/// [`premarg_handoff`] で受け取った記録を、このスレッドの記録にする
pub(super) fn premarg_install(h: PmHandoff) {
    PREMARG_DOM.with(|c| *c.borrow_mut() = Some(h.dom));
}

/// プロービング (SCIP・HiGHS の前処理と同じ): 0-1 列 `x_j` を 0 にして伝播した結果と 1 にして伝播した結果を比べる。
///
/// - 両方矛盾すれば問題は実行不能 (`Some(false)` を返す)。
/// - 片方だけ矛盾すれば、もう片方の値に固定する。
/// - どちらも矛盾しなければ、各列の境界を両方の結果の弱い方 (下限は小さい方、上限は大きい方) まで締める
///   (どちらの値でも成り立つので、大域的に成り立つ)。
///
/// 列の値は変えない (境界を締めるだけ) ので後処理は要らない。手間は伝播で走査した行の長さの合計
/// (非零数の `ENOMOTO_T_MIP_PROBE_WORK` 倍、既定 20 倍) と時間 (`ENOMOTO_T_MIP_PROBE_TIME` 秒、既定 0.5 秒。固定・締め付けが
/// 出ていれば `ENOMOTO_T_MIP_PROBE_TIME_FOUND` 秒、既定 0.5 秒。長い行の多い問題 (nw04・air03) は 1 回が重く何も得られない) で打ち切る。
/// 締めた境界があれば `Some(true)`、何もなければ `None`。
fn probe(prob: &mut MipProblem, verbose: bool, submip: bool) -> Option<bool> {
    // 試作 `ENOMOTO_MIP_PRELCG` の `P` ([`prelcg::probe_replace`]、プロービングの融合の段 3): LCG のプロービングの手に置き換える
    // (列挙・使い回し・手間の上限も中で同じ規則で回す)。サブ MIP では普通のまま
    if !submip && prelcg::has('P') {
        let _pt = pretime::guard("probe");
        // `ENOMOTO_MIP_TICKFILL` の `p` (既定は切): この段の伝播の手間を重みの差で足す ([`crate::ticks::pre_win`])
        let _pw = crate::ticks::pre_win(crate::ticks::PX_PROBE);
        // 外側の求解の時間の上限を過ぎているか止めの合図が来ていれば、この段を始めない。前は上限の後も疎化 (PROPROW s) とプロービングの機関の
        // 組み立てを終えてから結果を捨てていて、非零の多い問題で 1〜2 秒越えていた (supportcase19・temuka・kasavu、上限 20 秒。
        // analysis/snpover_20261226 の 9 節)。上限の内側では必ず偽なので、道筋は変わらない
        let too_late = || {
            let late = overrun::past_limit_or_halted();
            if late {
                overrun::guard();
                PROBE_EQUIV.with(|e| e.borrow_mut().clear());
                PROBE_FIXED.with(|f| f.set(0));
                PROBE_GAIN.with(|g| g.set((0, 0, 0)));
            }
            late
        };
        // 試作 `ENOMOTO_MIP_OBJUB` の `q`: 縮みの見積もり ([`light_presolve`]) の中では、全部の列を試すこのプロービングを飛ばす (早めのプロービングは残る)
        if LIGHT_PROBE.with(|f| f.get()) && objub::skip_probe() {
            PROBE_EQUIV.with(|e| e.borrow_mut().clear());
            PROBE_FIXED.with(|f| f.set(0));
            PROBE_GAIN.with(|g| g.set((0, 0, 0)));
            return None;
        }
        if too_late() {
            return None;
        }
        crate::ticks::pre_add(crate::ticks::PX_PROBE_N, (prob.nnz + prob.m + prob.n) as u64);
        // 試作 `ENOMOTO_MIP_PROPROW` の `s` ([`proprow::split`]): プロービングの前に疎化を 2 つに分ける ((a) 非零が減る組み合わせは行を書き換え、
        // (b) 連続列が減るだけの組み合わせは伝播専用の行としてこの回のプロービングに渡す)
        if proprow::has('s') {
            proprow::split(prob, verbose);
            // 疎化の間に上限を過ぎたとき。疎化した問題はそのまま使える (同値な書き換え)
            if too_late() {
                proprow::take_pending();
                return None;
            }
        }
        let k0 = crate::ticks::total_with_wait();
        let (r, eq, fx, tg) = prelcg::probe_replace(prob, verbose);
        objub::note_probe(crate::ticks::total_with_wait() - k0);
        overrun::late("PRELCG P");
        // `ENOMOTO_MIP_LIFTSPP` ([`liftspp::lift`]、既定 `m` = min-max の形の行だけ。`=0`・`off` で切): プロービングの含意と集合詰めの行で行を持ち上げ、そろった行を平行な行の併合で 1 本にする
        if liftspp::cut_mode() && r != Some(false) {
            // 試作 `ENOMOTO_MIP_LIFTSPP=c` ([`liftspp::cut_mode`]): 行は書き換えず、持ち上げた行をカットとして溜める (前処理の後に写して求解のカットプールへ)
            let k = liftspp::lift_cuts(prob, verbose);
            if verbose && k > 0 {
                eprintln!("MIP: LIFTSPP c: {k} lifted rows kept as cuts (the rows are not changed)");
            }
        } else if liftspp::on() && r != Some(false) {
            // 試作 `ENOMOTO_MIP_LIFTSPP=lp` ([`liftspp::lp_gate`]): 持ち上げの前後で LP を解き、LP の値が上がらなければ持ち上げを捨てる
            let gate = liftspp::lp_gate().then(|| (prob.rows.clone(), prob.row_lo.clone(), prob.row_up.clone(), prob.cols.clone(), prob.m, prob.nnz));
            let (lr, _) = liftspp::lift(prob, verbose);
            overrun::late("LIFTSPP");
            let z0 = if gate.is_some() && lr > 0 {
                let g = gate.as_ref().unwrap();
                liftspp::lp_value(&prob.col_lo, &prob.col_up, &prob.cost, &g.0, &g.1, &g.2)
            } else {
                None
            };
            // 外側の求解の時間の上限 ([`overrun::past_limit`]) を過ぎていれば、持ち上げた後の平行な行の併合と列の作り直しはしない ([`liftspp::lift`] が列は
            // 作り直してある。併合は省いても正しい)。uc720-7-4-4-8 の 4T で、期限の直前に終わった持ち上げの後のこの併合が 3.4 秒回っていた
            // (analysis/infeas_20261224/README.md 9 節)。期限の内側では何も変えない
            if lr > 0 && overrun::past_limit() {
                overrun::guard();
                if verbose {
                    eprintln!("MIP: LIFTSPP: past the presolve deadline or the stop signal; the parallel rows after the lifting are not merged");
                }
            } else if lr > 0 {
                let m0 = prob.rows.len();
                let merged = merge_parallel_rows(&mut prob.rows, &mut prob.row_lo, &mut prob.row_up);
                prob.m = prob.rows.len();
                prob.cols = Default::default();
                prob.cols = MipProblem::columns_of(prob.n, &prob.rows).into();
                prob.nnz = prob.rows.iter().map(|row| row.len()).sum();
                if verbose {
                    eprintln!("MIP: LIFTSPP: merged {merged} parallel rows after the lifting (rows {m0} -> {}, nonzeros {})", prob.m, prob.nnz);
                }
                if let Some(g) = gate {
                    let t0 = std::time::Instant::now();
                    let z1 = liftspp::lp_value(&prob.col_lo, &prob.col_up, &prob.cost, &prob.rows, &prob.row_lo, &prob.row_up);
                    let keep = match (z0, z1) {
                        (Some(a), Some(b)) => b > a + 1e-6 * (1.0 + a.abs()),
                        (None, Some(_)) => false,
                        // 持ち上げた後の LP が解けない (実行不能など): 持ち上げは正しい推論なので残す
                        (_, None) => true,
                    };
                    if verbose {
                        eprintln!("MIP: LIFTSPP lp: LP {:?} -> {:?}, {} ({:.2}s)", z0, z1, if keep { "kept" } else { "dropped" }, t0.elapsed().as_secs_f64());
                    }
                    if !keep {
                        (prob.rows, prob.row_lo, prob.row_up, prob.cols, prob.m, prob.nnz) = g;
                    }
                }
            }
        }
        let ne = eq.len();
        PROBE_EQUIV.with(|e| *e.borrow_mut() = eq);
        PROBE_FIXED.with(|f| f.set(fx));
        PROBE_GAIN.with(|g| g.set((fx, tg, ne)));
        if r == Some(true) {
            let tiny = fix_tiny_width_columns(&prob.rows, &mut prob.row_lo, &mut prob.row_up, &mut prob.col_lo, &mut prob.col_up, &prob.is_int, submip, "probe");
            if verbose && tiny > 0 {
                eprintln!("MIP: probing: fixed {tiny} columns of width within tolerance");
            }
        }
        return r;
    }
    let _pt = pretime::guard("probe");
    let _pw = crate::ticks::pre_win(crate::ticks::PX_PROBE);
    crate::ticks::pre_add(crate::ticks::PX_PROBE_N, (prob.nnz + prob.m + prob.n) as u64);
    // ここから下は普通のプロービング。主の求解は上の `P` が受け持つので、通るのはサブ MIP の前処理 (`submip` が真) だけ。
    // 主の求解だけで使っていた形 (列挙の繰り返し・CLQPRB・EQUIV2・PREPAR の窓・成果連動の予算・PRBORD・PRB_RESUME・PRB_TABLE・PRBDUAL・
    // PROBE_STRENGTHEN・IMPLAGG・PROBREP・PRBWORK など) は 2026-12-24 に消した (analysis/removeA_20261224)
    use domain::Domain;
    let t0 = std::time::Instant::now();
    let c0 = cap_clock();
    let n = prob.n;
    let nnz = prob.nnz;
    // 手間の上限は非零数の 20 倍、時間の上限は 0.5 秒 (固定・締め付けが出ていれば `ENOMOTO_T_MIP_PROBE_TIME_FOUND` 秒)
    let work_cap = if crate::noconst_pre::np(crate::noconst_pre::Np::PWork) { u64::MAX } else { (tunable!("ENOMOTO_T_MIP_PROBE_WORK", 20.0, f64) * nnz as f64) as u64 + 100_000 };
    let time_cap = tunable!("ENOMOTO_T_MIP_PROBE_TIME", 0.5, f64);
    let time_cap_found = tunable!("ENOMOTO_T_MIP_PROBE_TIME_FOUND", 0.5, f64);
    let mut dom = Domain::new(prob);
    if !dom.propagate(prob) {
        return Some(false);
    }
    // 行の多い列から
    let mut cands: Vec<usize> = (0..n).filter(|&j| prob.is_int[j] && dom.lo[j] == 0.0 && dom.up[j] == 1.0).collect();
    cands.sort_by_key(|&j| std::cmp::Reverse(prob.cols[j].len()));
    let work0 = dom.debug_work();
    let wcut0 = domain::work_cuts();
    let (mut probed, mut fixed, mut tightened) = (0usize, 0usize, 0usize);
    // 含意 (`ENOMOTO_MIP_NO_PROBE_IMPLICATIONS` で集めない): x_j = v で 0-1 列 x_k が固定されれば、
    // 「x_j = v かつ x_k が固定と逆の値」は成り立たない (衝突の組)。上限は非零数の 10 倍
    let want_impl = env_str!("ENOMOTO_MIP_NO_PROBE_IMPLICATIONS").is_none();
    let want_implied = env_str!("ENOMOTO_MIP_IMPLBD_CUTS").is_some() || env_str!("ENOMOTO_MIP_NO_IMPLBD_CONT").is_none();
    // `ENOMOTO_T_MIP_PROBE_EDGE_CAP_MULT`: 含意の本数の上限の倍率 (既定 10)
    let edge_cap = tunable!("ENOMOTO_T_MIP_PROBE_EDGE_CAP_MULT", 10usize, usize) * nnz + 10_000;
    let bin0: Vec<bool> = (0..n).map(|k| prob.is_int[k] && prob.col_lo[k] == 0.0 && prob.col_up[k] == 1.0).collect();
    let genint_on = implbd_genint_for(&prob.is_int, &prob.col_lo, &prob.col_up);
    // 引き継いだ含意 ([`presolve_mip`] の `ENOMOTO_MIP_KEEP_IMPLICATIONS`) に足していく
    let mut edges: Vec<(u32, u32)> = std::mem::take(&mut prob.conflict_edges);
    // 含意による境界 (implied bound カット用): x_j = v で x_k の境界が締まるもの。上限は非零数の 10 倍
    let mut implied: Vec<(u32, bool, u32, bool, f64)> = Vec::new();
    // `ENOMOTO_MIP_EFFFIX` の `p`: 試しの後始末の (列, 側) の表を、HashMap でなく密な配列と世代印と触れた鍵の並べ替えで持つ
    // (鍵 (k, 側) を 2k + 側 に写す。並べ替えた鍵の順は [`hm_entries`] (dethash) の鍵の順と同じ)。dethash が切なら前の形
    let pfast = efffix('p') && dethash();
    let pcheck = pfast && efffix_check();
    let mut pb = ProbeBook::default();
    let mut ai = ProbeBook::default();
    let mut add_implied = |j: usize, v: bool, ch: &[(usize, bool, f64)], dom: &Domain, implied: &mut Vec<(u32, bool, u32, bool, f64)>| {
        let old = |ch: &[(usize, bool, f64)]| -> Vec<((usize, bool), f64)> {
            let mut best: crate::fixhash::HashMap<(usize, bool), f64> = crate::fixhash::HashMap::default();
            for &(k, upper, val) in ch {
                if k == j {
                    continue;
                }
                let e = best.entry((k, upper)).or_insert(val);
                *e = if upper { e.min(val) } else { e.max(val) };
            }
            hm_entries(&best)
        };
        let ents: Vec<((usize, bool), f64)> = if pfast {
            ai.begin(n);
            for &(k, upper, val) in ch {
                if k != j {
                    ai.fold(2 * k + upper as usize, val, upper);
                }
            }
            let e = ai.entries();
            if pcheck {
                let o = old(ch);
                efffix_report('p', o.len() == e.len() && o.iter().zip(&e).all(|(a, b)| a.0 == b.0 && a.1.to_bits() == b.1.to_bits()), &|| format!("add_implied at column {j}: {} vs {} entries", o.len(), e.len()));
            }
            e
        } else {
            old(ch)
        };
        for ((k, upper), val) in ents {
            if implied.len() >= edge_cap {
                return;
            }
            // `ENOMOTO_MIP_IMPLBD_GENINT`: 0-1 列どうしの含意は衝突の組 (clique) と同じなので集めない (HiGHS も 0-1 列の含意は
            // clique 表に入れ、implied bound には使わない)。0-1 列の含意で上限を使い切り、一般整数の含意が落ちるのを防ぐ
            if genint_on && bin0[k] {
                continue;
            }
            let (l, u) = (dom.lo[k], dom.up[k]);
            if !l.is_finite() || !u.is_finite() {
                continue;
            }
            let gain = if upper { u - val } else { val - l };
            if gain > 1e-6 * (1.0 + val.abs()) {
                implied.push((j as u32, v, k as u32, upper, val));
            }
        }
    };
    let mut add_edges = |j: usize, v: u32, ch: &[(usize, bool, f64)], edges: &mut Vec<(u32, u32)>| {
        let lj = 2 * j as u32 + if v == 1 { 0 } else { 1 };
        for &(k, upper, val) in ch {
            if k == j || !bin0[k] || edges.len() >= edge_cap {
                continue;
            }
            // x_k <= 0 なら x_k = 1 (文字 2k) と衝突、x_k >= 1 なら x_k = 0 (文字 2k+1) と衝突
            if upper && val <= 0.5 {
                edges.push((lj, 2 * k as u32));
            } else if !upper && val >= 0.5 {
                edges.push((lj, 2 * k as u32 + 1));
            }
        }
    };
    // `ENOMOTO_MIP_PRESOLVE_WORK`: 上の時間の上限 (CPU 時間) は安全網として `ENOMOTO_T_MIP_PRESOLVE_WORK_SAFE` 倍に延ばし、手間の上限 `work_cap` で止める
    // (別の手間の数え `PRESOLVE_WORK_PROBE_SUB` 5e8 は、測った範囲では `work_cap` より先に効くことがなかったので 2026-12-24 に消した。analysis/removeA_20261224)
    let (time_cap, time_cap_found) = if presolve_work() { (time_cap * presolve_work_safe(), time_cap_found * presolve_work_safe()) } else { (time_cap, time_cap_found) };
    for (cnt, &j) in cands.iter().enumerate() {
        let cap = if fixed + tightened > 0 { time_cap_found } else { time_cap };
        // 診断用 (`ENOMOTO_MIP_DEBUG_PROBE_PROGRESS`): 16 候補ごとの経過 (CPU 時間・試した数・固定・締め付け・含意の数)
        if cnt % 16 == 0 && verbose && env_str!("ENOMOTO_MIP_DEBUG_PROBE_PROGRESS").is_some() {
            eprintln!("MIP:   probing progress: candidate {cnt}, probed {probed}, fixed {fixed}, tightened {tightened}, implications {}, cpu {:.3}s", edges.len(), cap_clock() - c0);
        }
        if (cnt % 16 == 0 && (dom.debug_work() - work0 > work_cap || cap_clock() - c0 > cap || presolve_stop())) || (presolve_stop_fine() && presolve_stop()) {
            break;
        }
        if dom.lo[j] == dom.up[j] {
            continue;
        }
        probed += 1;
        let (ok0, ch0, ok1, ch1) = {
            let _fp = pretime::fine("prb_prop");
            let pos = dom.stack_len();
            // x_j = 0 (変わった境界だけ覚える: 全列の境界を写すと列の多い問題で重い)
            dom.tighten_upper(prob, j, 0.0);
            let ok0 = dom.propagate(prob);
            let ch0: Vec<_> = if ok0 { dom.changes_since(pos).collect() } else { Vec::new() };
            dom.backtrack_to(prob, pos);
            // x_j = 1
            dom.tighten_lower(prob, j, 1.0);
            let ok1 = dom.propagate(prob);
            let ch1: Vec<_> = if ok1 { dom.changes_since(pos).collect() } else { Vec::new() };
            dom.backtrack_to(prob, pos);
            (ok0, ch0, ok1, ch1)
        };
        match (ok0, ok1) {
            (false, false) => return Some(false),
            (false, true) | (true, false) => {
                let v = if ok1 { 1.0 } else { 0.0 };
                dom.tighten_lower(prob, j, v);
                dom.tighten_upper(prob, j, v);
                if !dom.propagate(prob) {
                    return Some(false);
                }
                fixed += 1;
                if env_str!("ENOMOTO_MIP_DEBUG_PROBE").is_some() {
                    eprintln!("MIP:   probing fixed column {j} at candidate {cnt} ({} rows)", prob.cols[j].len());
                }
            }
            (true, true) => {
                let _fb = pretime::fine("prb_book");
                if want_impl {
                    let fi = pretime::fine("prb_impl");
                    add_edges(j, 0, &ch0, &mut edges);
                    add_edges(j, 1, &ch1, &mut edges);
                    drop(fi);
                    // implied bound カットを使うときだけ集める (既定は相手が連続変数のものだけ使う。`ENOMOTO_MIP_NO_IMPLBD_CONT` で使わない)
                    if want_implied {
                        add_implied(j, false, &ch0, &dom, &mut implied);
                        add_implied(j, true, &ch1, &dom, &mut implied);
                    }
                }
                // 両方の結果で変わった (列, 側) だけが締まりうる。値は両方の弱い方。
                // 表の組 (列, 側, x_j = 0 の最後の値, x_j = 1 の同じ側の最後の値, x_j = 1 の反対側の最後の値) を鍵の順に作る
                // (`ENOMOTO_MIP_EFFFIX` の `p` なら密な配列で。前の形と同じ並び)
                let old_items = |ch0: &[(usize, bool, f64)], ch1: &[(usize, bool, f64)]| -> Vec<(usize, bool, f64, Option<f64>, Option<f64>)> {
                    let mut first: crate::fixhash::HashMap<(usize, bool), f64> = crate::fixhash::HashMap::default();
                    for &(k, upper, v) in ch0 {
                        first.insert((k, upper), v);
                    }
                    let mut last1: crate::fixhash::HashMap<(usize, bool), f64> = crate::fixhash::HashMap::default();
                    for &(k, upper, v) in ch1 {
                        last1.insert((k, upper), v);
                    }
                    hm_entries(&first).into_iter().map(|((k, upper), v0)| (k, upper, v0, last1.get(&(k, upper)).copied(), last1.get(&(k, !upper)).copied())).collect()
                };
                let items = if pfast {
                    pb.begin(n);
                    for &(k, upper, v) in &ch0 {
                        pb.set0(2 * k + upper as usize, v);
                    }
                    for &(k, upper, v) in &ch1 {
                        pb.set1(2 * k + upper as usize, v);
                    }
                    let it = pb.items();
                    if pcheck {
                        let o = old_items(&ch0, &ch1);
                        let b = |x: Option<f64>| x.map(f64::to_bits);
                        efffix_report(
                            'p',
                            o.len() == it.len() && o.iter().zip(&it).all(|(a, c)| a.0 == c.0 && a.1 == c.1 && a.2.to_bits() == c.2.to_bits() && b(a.3) == b(c.3) && b(a.4) == b(c.4)),
                            &|| format!("probe at column {j}: {} vs {} items", o.len(), it.len()),
                        );
                    }
                    it
                } else {
                    old_items(&ch0, &ch1)
                };
                let mut any = false;
                for &(k, upper, v0, v1s, _) in &items {
                    if k == j {
                        continue;
                    }
                    let Some(v1) = v1s else { continue };
                    if upper {
                        let u = v0.max(v1);
                        if u < dom.up[k] - 1e-9 * (1.0 + u.abs()) {
                            dom.tighten_upper(prob, k, u);
                            any = true;
                            tightened += 1;
                        }
                    } else {
                        let l = v0.min(v1);
                        if l > dom.lo[k] + 1e-9 * (1.0 + l.abs()) {
                            dom.tighten_lower(prob, k, l);
                            any = true;
                            tightened += 1;
                        }
                    }
                }
                if any && !dom.propagate(prob) {
                    return Some(false);
                }
            }
        }
    }
    crate::mip::dyncount_pre::cap(crate::mip::dyncount_pre::K::PROBE_WORK_SUB, (dom.debug_work() - work0) as f64, work_cap as f64);
    crate::mip::dyncount_pre::cap(crate::mip::dyncount_pre::K::PROBE_TIME_SUB, cap_clock() - c0, if fixed + tightened > 0 { time_cap_found } else { time_cap });
    // 固定した列を含む組は捨てる (固定後は意味がない)
    if verbose && env_str!("ENOMOTO_MIP_DEBUG_PROBE_WORKCUT").is_some() {
        eprintln!("MIP: probing: {} implications collected before the dedup (cap {edge_cap})", edges.len());
    }
    edges.retain(|&(a, b)| dom.lo[(a / 2) as usize] < dom.up[(a / 2) as usize] && dom.lo[(b / 2) as usize] < dom.up[(b / 2) as usize]);
    edges.sort_unstable();
    edges.dedup();
    if verbose && env_str!("ENOMOTO_MIP_DEBUG_PROBE_WORKCUT").is_some() {
        eprintln!("MIP: probing: {} propagations stopped by the work limit", domain::work_cuts() - wcut0);
    }
    if verbose {
        eprintln!(
            "MIP: probing: {probed} of {} binaries probed, {fixed} fixed, {tightened} bounds tightened, {} implications ({:.2}s, cpu {:.2}s, work {})",
            cands.len(),
            edges.len(),
            t0.elapsed().as_secs_f64(),
            cap_clock() - c0,
            dom.debug_work() - work0
        );
    }
    PROBE_FIXED.with(|f| f.set(fixed));
    prob.conflict_edges = edges;
    // 固定した列を含む含意は捨てる
    implied.retain(|&(j, _, k, _, _)| dom.lo[j as usize] < dom.up[j as usize] && dom.lo[k as usize] < dom.up[k as usize]);
    // 診断 `ENOMOTO_MIP_DEBUG_PROBE_IMPLIED` (analysis/prbimp_20261113.md): implied bound の本数
    if verbose && env_str!("ENOMOTO_MIP_DEBUG_PROBE_IMPLIED").is_some() {
        eprintln!("MIP: probing: {} implied bounds kept", implied.len());
    }
    prob.implied_bounds = implied;
    PROBE_GAIN.with(|f| f.set((fixed, tightened, 0)));
    if fixed == 0 && tightened == 0 {
        return None;
    }
    // 締めた境界を問題に入れる (連続列の境界は伝播の誤差の分だけ緩めてある)
    for k in 0..n {
        if dom.lo[k] > prob.col_lo[k] {
            prob.col_lo[k] = dom.lo[k];
        }
        if dom.up[k] < prob.col_up[k] {
            prob.col_up[k] = dom.up[k];
        }
    }
    // 緩めた分で幅が許容誤差以下になった列 (値 0 のはずの連続列が `[0, 1e-9]` など) は 1 点に固定する ([`fix_tiny_width_columns`])
    let tiny = fix_tiny_width_columns(&prob.rows, &mut prob.row_lo, &mut prob.row_up, &mut prob.col_lo, &mut prob.col_up, &prob.is_int, submip, "probe");
    if verbose && tiny > 0 {
        eprintln!("MIP: probing: fixed {tiny} columns of width within tolerance");
    }
    Some(true)
}

thread_local! {
    /// 診断 `ENOMOTO_MIP_DEBUG_SUBMIP_COMPONENTS` 用: このスレッドで解いているサブ MIP を出したヒューリスティクスの名前
    pub(crate) static SUBMIP_LABEL: std::cell::Cell<&'static str> = const { std::cell::Cell::new("") };
}

/// 診断 `ENOMOTO_MIP_DEBUG_SUBMIP_COMPONENTS` か。
pub(crate) fn debug_submip_components() -> bool {
    env_str!("ENOMOTO_MIP_DEBUG_SUBMIP_COMPONENTS").is_some()
}

/// 自由な列 (下限 < 上限) だけで見た連結成分の大きさ (列の数、大きい順)。行は自由な列を 2 本以上含むものだけがつなぐ。
/// `drop` が真の列はつながりから外す (分枝で固定したと思った列。成分の数にも数えない)。
fn free_column_components(p: &MipProblem, drop: &[bool]) -> Vec<usize> {
    free_column_components_int(p, drop).into_iter().map(|(k, _)| k).collect()
}

/// [`free_column_components`] と同じ連結成分を、(列の数, そのうち整数列の数) で返す (列の数の大きい順、同じなら整数列の多い順)。
fn free_column_components_int(p: &MipProblem, drop: &[bool]) -> Vec<(usize, usize)> {
    let comps = compsplit::free_components(p, |j| p.col_lo[j] < p.col_up[j] && !drop[j]);
    let size: Vec<(usize, usize)> = comps.iter().map(|c| (c.len(), c.iter().filter(|&&j| p.is_int[j]).count())).collect();
    let mut s: Vec<(usize, usize)> = size.into_iter().filter(|&(k, _)| k > 0).collect();
    s.sort_unstable_by(|a, b| b.cmp(a));
    s
}

/// 診断 `ENOMOTO_MIP_DEBUG_PRESOLVED_MPS=ファイル` (既定では使わない。動きは変えない。analysis/dwscan_20261211): 外側の問題の最初の
/// 前処理の後 (再スタートの前) の問題を自由 MPS 形式 ([`MipProblem::write_mps`]、列 `c<j>`・行 `r<i>`) で書き出す。`.part` に書いてから
/// 名前を変えるので、ファイルができた時点で書き終わっている。既にあれば書かない
fn dump_presolved_mps(p: &MipProblem, restarts: u32, stage: &str) {
    let Some(path) = env_str!("ENOMOTO_MIP_DEBUG_PRESOLVED_MPS") else { return };
    if restarts > 0 || !stage.starts_with("after presolve") || std::path::Path::new(path).exists() {
        return;
    }
    let part = format!("{path}.part");
    if p.write_mps(&part).is_ok() {
        let _ = std::fs::rename(&part, path);
        eprintln!("MIP: DEBUG_PRESOLVED_MPS: wrote {path} ({} rows, {} columns, {stage})", p.m, p.n);
    }
}

/// 診断 `ENOMOTO_MIP_DEBUG_COMPONENTS` (既定では使わない。動きは変えない): 外側の問題の前処理の後 (再スタートの後も) に、自由な列の
/// 連結成分 ([`free_column_components_int`]: 2 列以上の行がつなぐ) を 1 行出す。2 列以上の成分の数、最大の成分の列の数と自由な列に
/// 占める割合、1 列だけの成分の数、大きい成分から 8 つの「列の数/整数列の数」、数えるのにかかった時間。
/// 元の問題を成分ごとに分けて解く案 (SCIP の presol components に当たるもの) の見込みを数える (analysis/components_20261201/)
pub(crate) fn report_outer_components(p: &MipProblem, restarts: u32, stage: &str) {
    dump_presolved_mps(p, restarts, stage);
    if restarts == 0 && stage.starts_with("after presolve") {
        pairrow::diag(p);
    }
    if env_str!("ENOMOTO_MIP_DEBUG_COMPONENTS").is_none() {
        return;
    }
    let t0 = std::time::Instant::now();
    let comps = free_column_components_int(p, &vec![false; p.n]);
    let secs = t0.elapsed().as_secs_f64();
    let nfree: usize = comps.iter().map(|c| c.0).sum();
    let nint: usize = comps.iter().map(|c| c.1).sum();
    let multi: Vec<&(usize, usize)> = comps.iter().filter(|c| c.0 >= 2).collect();
    let single = comps.len() - multi.len();
    let single_int = comps.iter().filter(|c| c.0 == 1 && c.1 == 1).count();
    let largest = multi.first().map(|c| c.0).unwrap_or(0);
    let frac = if nfree > 0 { largest as f64 / nfree as f64 } else { 0.0 };
    // 2 列以上で整数列を含む成分の数 (分けて解くと木が足し算になるもの)
    let multi_int = multi.iter().filter(|c| c.1 > 0).count();
    let top: Vec<String> = multi.iter().take(8).map(|c| format!("{}/{}", c.0, c.1)).collect();
    eprintln!(
        "COMP: restarts {restarts} {stage}: rows {}, cols {}, free cols {nfree} (int {nint}); components>=2 {} (with int {multi_int}), largest {largest} ({frac:.4}), singletons {single} (int {single_int}); top [{}]; {:.6} s",
        p.m,
        p.n,
        multi.len(),
        top.join(","),
        secs
    );
}

/// 診断 `ENOMOTO_MIP_DEBUG_SUBMIP_COMPONENTS` (既定では使わない): サブ MIP `p` の自由な列の連結成分を 1 行出す。そのまま (`as is`) と、
/// 自由な整数列のうち行の数の多い上位 1%・5% をつながりから外したとき (分枝で先に固定すれば分かれるか)。`stage` は前処理の前か後か
pub(crate) fn report_submip_components(p: &MipProblem, stage: &str) {
    let fmt = |s: &[usize]| {
        let top: Vec<String> = s.iter().take(5).map(|k| k.to_string()).collect();
        let single = s.iter().filter(|&&k| k == 1).count();
        format!("{} components (largest {}, singletons {single}, top [{}])", s.len(), s.first().copied().unwrap_or(0), top.join(","))
    };
    let none = vec![false; p.n];
    let base = free_column_components(p, &none);
    let nfree: usize = base.iter().sum();
    let mut ints: Vec<usize> = (0..p.n).filter(|&j| p.is_int[j] && p.col_lo[j] < p.col_up[j]).collect();
    ints.sort_by_key(|&j| std::cmp::Reverse(p.cols[j].len()));
    let mut parts = vec![format!("as is {}", fmt(&base))];
    for pct in [1usize, 5] {
        let k = (ints.len() * pct).div_ceil(100);
        let mut drop = vec![false; p.n];
        for &j in ints.iter().take(k) {
            drop[j] = true;
        }
        parts.push(format!("top {pct}% ({k} int cols) dropped {}", fmt(&free_column_components(p, &drop))));
    }
    eprintln!("SUBMIP_COMP: {} {stage}: rows {}, free cols {nfree} (int {}); {}", SUBMIP_LABEL.with(|l| l.get()), p.m, ints.len(), parts.join("; "));
}

/// 早めのプロービングとかけ直し (`ENOMOTO_MIP_NO_PROBE_EARLY_REPRESOLVE` で使わない) の短いプロービング: 行の多い 0-1 列から `ENOMOTO_T_MIP_PROBE_EARLY_CANDS` 本 (既定 64)
/// だけ [`probe`] と同じ規則 (片方が矛盾すれば固定、両方の結果の弱い方まで境界を締める) で試し、新たに固定された列が自由な列の
/// `ENOMOTO_T_MIP_PROBE_EARLY_FRAC` (既定 0.1) 以上なら、締めた境界を `prob` に入れてその数を返す (少なければ `prob` は変えず 0)。
/// 含意は集めない。実行不能と分かれば `None`。
/// neos8 では最初の 32 本のプロービング (0.3 秒) で 0-1 列 23035 本のうち 21379 本が固定されるが、既定ではプロービングが前処理の
/// 最後で、かけ直さないので 46070 行・23039 列のまま LP による固定 (4.9 秒) とプロービング (10.5 秒、含意集め) を回し、根も
/// その大きさで解いていた (HiGHS の前処理は 6496 行・659 列。analysis/smallprob_overhead_20261028.md)
fn quick_probe_fixings(prob: &mut MipProblem, verbose: bool, submip: bool) -> Option<usize> {
    let _pt = pretime::guard("qprobe");
    use domain::Domain;
    let t0 = std::time::Instant::now();
    let n = prob.n;
    // 前処理の期限・止めの合図を、入口と候補ごとに見る。止めたら固定なし (変化なし。analysis/hybrid_20261202 35 節)
    if presolve_stop() {
        return Some(0);
    }
    let free0 = (0..n).filter(|&j| prob.col_lo[j] < prob.col_up[j]).count();
    let mut dom = Domain::new(prob);
    if !dom.propagate(prob) {
        return None;
    }
    let mut cands: Vec<usize> = (0..n).filter(|&j| prob.is_int[j] && dom.lo[j] == 0.0 && dom.up[j] == 1.0).collect();
    cands.sort_by_key(|&j| std::cmp::Reverse(prob.cols[j].len()));
    let max_cands = tunable!("ENOMOTO_T_MIP_PROBE_EARLY_CANDS", 64usize, usize);
    crate::mip::dyncount_pre::gate(crate::mip::dyncount_pre::K::PROBE_EARLY_CANDS, cands.len() as f64, max_cands as f64 + 0.5);
    let mut probed = 0usize;
    for &j in &cands {
        if probed >= max_cands {
            break;
        }
        if presolve_stop() {
            if verbose {
                eprintln!("MIP: early probing: stopped by the presolve deadline or the stop signal after {probed} probes; not used ({:.2}s)", t0.elapsed().as_secs_f64());
            }
            return Some(0);
        }
        if dom.lo[j] == dom.up[j] {
            continue;
        }
        probed += 1;
        let pos = dom.stack_len();
        dom.tighten_upper(prob, j, 0.0);
        let ok0 = dom.propagate(prob);
        let ch0: Vec<_> = if ok0 { dom.changes_since(pos).collect() } else { Vec::new() };
        dom.backtrack_to(prob, pos);
        dom.tighten_lower(prob, j, 1.0);
        let ok1 = dom.propagate(prob);
        let ch1: Vec<_> = if ok1 { dom.changes_since(pos).collect() } else { Vec::new() };
        dom.backtrack_to(prob, pos);
        match (ok0, ok1) {
            (false, false) => return None,
            (false, true) | (true, false) => {
                let v = if ok1 { 1.0 } else { 0.0 };
                dom.tighten_lower(prob, j, v);
                dom.tighten_upper(prob, j, v);
                if !dom.propagate(prob) {
                    return None;
                }
            }
            (true, true) => {
                let mut first: crate::fixhash::HashMap<(usize, bool), f64> = crate::fixhash::HashMap::default();
                for &(k, upper, v) in &ch0 {
                    first.insert((k, upper), v);
                }
                let mut last1: crate::fixhash::HashMap<(usize, bool), f64> = crate::fixhash::HashMap::default();
                for &(k, upper, v) in &ch1 {
                    last1.insert((k, upper), v);
                }
                let mut any = false;
                for ((k, upper), v0) in hm_entries(&first) {
                    if k == j {
                        continue;
                    }
                    let Some(&v1) = last1.get(&(k, upper)) else { continue };
                    if upper {
                        let u = v0.max(v1);
                        if u < dom.up[k] - 1e-9 * (1.0 + u.abs()) {
                            dom.tighten_upper(prob, k, u);
                            any = true;
                        }
                    } else {
                        let l = v0.min(v1);
                        if l > dom.lo[k] + 1e-9 * (1.0 + l.abs()) {
                            dom.tighten_lower(prob, k, l);
                            any = true;
                        }
                    }
                }
                if any && !dom.propagate(prob) {
                    return None;
                }
            }
        }
    }
    let newly = (0..n).filter(|&j| prob.col_lo[j] < prob.col_up[j] && dom.lo[j] == dom.up[j]).count();
    if newly > 0 {
        crate::mip::dyncount_pre::gate(crate::mip::dyncount_pre::K::PROBE_EARLY_FRAC, newly as f64, tunable!("ENOMOTO_T_MIP_PROBE_EARLY_FRAC", 0.1, f64) * free0 as f64);
    }
    let use_it = newly > 0 && newly as f64 >= tunable!("ENOMOTO_T_MIP_PROBE_EARLY_FRAC", 0.1, f64) * free0 as f64;
    if verbose {
        eprintln!("MIP: early probing: {probed} probed, {newly} of {free0} free columns fixed ({:.2}s){}", t0.elapsed().as_secs_f64(), if use_it { ", presolve again" } else { ", not used" });
    }
    if !use_it {
        return Some(0);
    }
    // 整数列は丸めた境界、連続列は伝播の誤差の分だけ緩めた境界 ([`probe`] と同じ)
    for k in 0..n {
        if dom.lo[k] > prob.col_lo[k] {
            prob.col_lo[k] = dom.lo[k];
        }
        if dom.up[k] < prob.col_up[k] {
            prob.col_up[k] = dom.up[k];
        }
    }
    fix_tiny_width_columns(&prob.rows, &mut prob.row_lo, &mut prob.row_up, &mut prob.col_lo, &mut prob.col_up, &prob.is_int, submip, "quick");
    Some(newly)
}

/// 診断 (既定では使わない。analysis/nodesep_20261222 の 5.20 節、HEAD5 の依頼 2026-12-23): サブ MIP の前処理の間だけ効く 2 つのつまみ。
/// - `ENOMOTO_MIP_SUBMEMO=sep`: サブ MIP の前処理は、列挙の記憶 ([`ENUM_MEMO`]、`PRBENUM` の `m`) を空で始め、終わったら外側の記憶に戻す
///   (外側の記憶を読まず、サブ MIP の記録も外側に残さない)。今の形は、外側の求解の始めにしか空にせず、サブ MIP と外側で同じ記憶を読み書きする。
/// - `ENOMOTO_MIP_PRBSIMPLE_SUB=文字`: サブ MIP の前処理の間だけ、LCG のプロービングの簡素な形 ([`lcg::Engine::probe_simple`]) をこの値にする
///   (`0`・`off` で全部回す)。外側の前処理は `ENOMOTO_MIP_PRBSIMPLE` のまま
pub(super) struct SubPreGuard {
    memo: Option<crate::fixhash::HashSet<u64>>,
    sub: Option<bool>,
}

impl SubPreGuard {
    fn new(submip: bool) -> Self {
        let memo = (submip && env_str!("ENOMOTO_MIP_SUBMEMO") == Some("sep")).then(|| ENUM_MEMO.with(|m| std::mem::take(&mut *m.borrow_mut())));
        let sub = (submip && env_str!("ENOMOTO_MIP_PRBSIMPLE_SUB").is_some()).then(|| SUBPRE.with(|c| c.replace(true)));
        SubPreGuard { memo, sub }
    }
}

impl Drop for SubPreGuard {
    fn drop(&mut self) {
        if let Some(m) = self.memo.take() {
            ENUM_MEMO.with(|x| *x.borrow_mut() = m);
        }
        if let Some(prev) = self.sub {
            SUBPRE.with(|c| c.set(prev));
        }
    }
}

thread_local! {
    /// [`SubPreGuard`]: サブ MIP の前処理の間 (`ENOMOTO_MIP_PRBSIMPLE_SUB` があるときだけ立てる)
    static SUBPRE: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// [`SubPreGuard`] の `ENOMOTO_MIP_PRBSIMPLE_SUB`: サブ MIP の前処理の間なら、その値 (`0`・`off` なら `Some(None)`)
pub(crate) fn prbsimple_sub() -> Option<Option<&'static str>> {
    if !SUBPRE.with(|c| c.get()) {
        return None;
    }
    static V: std::sync::OnceLock<Option<String>> = std::sync::OnceLock::new();
    let v = V.get_or_init(|| env_str!("ENOMOTO_MIP_PRBSIMPLE_SUB").map(|s| s.to_string()));
    v.as_deref().map(|s| (s != "0" && s != "off").then_some(s))
}

/// 求解の始め ([`solve_problem_inner`]、サブ MIP でない最初の求解) に、手間の起点と列挙の記録 ([`ENUM_MEMO`]) を置き直す
pub(super) fn enum_adapt_reset() {
    ENUM_T0.with(|c| c.set(true));
    ENUM_TK0.with(|c| c.set(crate::ticks::total()));
    ENUM_MEMO.with(|m| m.borrow_mut().clear());
}

/// 前処理の期限 ([`PRESOLVE_DEADLINE`]。時間の上限がなければ `None`)
pub(super) fn presolve_deadline() -> Option<std::time::Instant> {
    PRESOLVE_DEADLINE.with(|d| d.get())
}

/// 求解の始め ([`enum_adapt_reset`]) の手間 ([`crate::ticks::total`])。試作 `ENOMOTO_MIP_PRBCLQ=2s` の釣り合いの物差し
pub(super) fn solve_ticks0() -> f64 {
    ENUM_TK0.with(|c| c.get())
}

thread_local! {
    /// 求解の始めの手間 [`ENUM_TK0`] を置いたか ([`enum_adapt_reset`])
    static ENUM_T0: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// [`ENUM_T0`] を置いたときの手間 ([`solve_ticks0`])
    static ENUM_TK0: std::cell::Cell<f64> = const { std::cell::Cell::new(0.0) };
    /// 試作 `ENOMOTO_MIP_PRBENUM` の `m` ([`enum_row_key`]): この求解で列挙して成果 (締め・同値な組) のなかった行の鍵。
    /// 求解の始め ([`enum_adapt_reset`]) で空にする。前処理の間は列の番号が保たれる (prelcg.rs の `Z` の注記) ので、呼び出しをまたいで使える
    static ENUM_MEMO: std::cell::RefCell<crate::fixhash::HashSet<u64>> = std::cell::RefCell::new(crate::fixhash::HashSet::default());
}

/// 試作 `ENOMOTO_MIP_PRBENUM` の `m`: 行 `i` の鍵 (問題の列の数、固定されていない列の番号と係数、固定された列の寄与、行の両辺)。
/// 鍵が同じなら行は変わっていない (列挙の結果はほかの列の境界にもよるが、飛ばしても推論が誤ることはない。得を逃すだけ)
fn enum_row_key(prob: &MipProblem, dom: &domain::Domain, i: usize) -> u64 {
    use std::hash::{Hash, Hasher};
    let mut h = std::collections::hash_map::DefaultHasher::new();
    // `ENOMOTO_MIP_SUBCOMPACT` (既定、[`subcompact`]): 固定された列を落としたサブ MIP でも外側と同じ鍵になるように、列は外側の番号で、
    // 両辺は固定された列の分を引いた値 (足し引きの順の丸めの差を消すため単精度) で作る
    if subcompact::on() {
        let km = subcompact::key_map(prob.n);
        km.as_ref().map_or(prob.n, |m| m.0).hash(&mut h);
        let mut fixed = 0.0f64;
        for &(j, a) in &prob.rows[i] {
            if dom.lo[j] == dom.up[j] {
                fixed += a * dom.lo[j];
            } else {
                (km.as_ref().map_or(j, |m| m.1[j]), a.to_bits()).hash(&mut h);
            }
        }
        for b in [prob.row_lo[i], prob.row_up[i]] {
            ((b - fixed) as f32 + 0.0).to_bits().hash(&mut h);
        }
        return h.finish();
    }
    prob.n.hash(&mut h);
    let mut fixed = 0.0f64;
    for &(j, a) in &prob.rows[i] {
        if dom.lo[j] == dom.up[j] {
            fixed += a * dom.lo[j];
        } else {
            (j, a.to_bits()).hash(&mut h);
        }
    }
    (fixed.to_bits(), prob.row_lo[i].to_bits(), prob.row_up[i].to_bits()).hash(&mut h);
    h.finish()
}

/// `ENOMOTO_MIP_PRBEXT` (2026-12-22 から既定で入、`=0`・`off` で前の形。analysis/roottime_20261221 の 8 節): PRELCG `P` の列の探りと列挙の手間の上限を、得で延ばす。
/// 最後に得 (固定・締め・同値な組) が出た時点の手間を w_g として、上限を max(今の上限, 2 w_g) にする (損益分岐: 得のない手間が、
/// 得の出るまでに使った手間を越えたら止める。決め打ちの上限は置かない)。得が出るたびに w_g が進むので、得の分だけ予算が延びる。
/// 得の出ない問題は今の上限のまま止まる。ex9・ex10 は上限で 1 巡 2000 行中 100 行ほどで止まり、同値な組の置き換えが効く前に終わっていた。
/// 根拠: ex9 65 → 39 秒・ex10 261 → 102 秒 (1T)、P58 は 1T 1.001・4T 1.017 (秒+10 の幾何平均、1T は両方解けた 49 問でノードがすべて同じ)。
/// 損: mzzv42z 1T 24.5 → 31.8 秒 (P が 2 巡 → 4 巡に延び、4 巡目は固定が増えず同値な組だけで延びた)、nursesched-sprint02 +11%。
/// 旧名は PRBGAIN だったが、prelcg.rs の古い試作 `ENOMOTO_MIP_PRBGAIN` (別物) と同名だったので改名した
pub(crate) fn prbext_on() -> bool {
    !env_str!("ENOMOTO_MIP_PRBEXT").is_some_and(|v| v == "0" || v == "off")
}

thread_local! {
    /// [`enumerate_rows`] の 1 行の列挙 (`rec`) の呼び出しの数と、途中で前処理の止めの合図を見て列挙をやめたか
    static ENUM_REC_CALLS: std::cell::Cell<u64> = const { std::cell::Cell::new(0) };
    static ENUM_REC_STOP: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// [`prbext_on`]: [`enumerate_rows`] で最後に得が出た時点の手間 ([`ENUM_PCAP`] の物差し)。列の探りの上限に引き継ぐ
    pub(super) static ENUM_LAST_GAIN_PW: std::cell::Cell<f64> = const { std::cell::Cell::new(0.0) };
    /// [`prbext2`] の `f`: この求解で PRELCG `P` の探り (`lcg_probe`) をもう回したか (最初の `P` だけ延ばす)。求解の始めに偽に戻し、戻るときに前の値に戻す
    pub(super) static PRBEXT_P_DONE: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// [`prbext2`] の `f`: いま回している `P` が、この求解の最初の `P` か
    pub(super) static PRBEXT_P_FIRST: std::cell::Cell<bool> = const { std::cell::Cell::new(true) };
}

/// `ENOMOTO_MIP_PRBEXT2` (**2026-12-23 に `efg` で既定にした** (利用者の承認、親 HEAD5 の依頼)。`=0`・`off` で前の形 (PRBEXT の延長をそのまま使う)。
/// analysis/det1tfg_20261222 の 9.4・13・14 節。親 HEAD5 の判断で 3+4 と `g`。重い行・列で毎回上限を見る `b` は ns1760995 で効かなかったので外した): PRBEXT の延長の歯止め。文字で選ぶ。`1` は全部。
/// 値は足さない (延長の規則は PRBEXT のまま、延ばす所を絞るだけ)。ns1760995 1T は PRBEXT で前処理が 556 秒・時間の上限を越えた
/// - `e`: 延長は行の列挙 ([`enumerate_rows`]) だけにし、列の探り (`lcg.rs` の `probe_sweep`) は基準の上限で止める
///   (ex9・ex10 の得はほぼ全部が行の列挙。ns1760995 は列の探りの延長が 1 回目の P で 360〜500 秒)
/// - `f`: 延長はこの求解の最初の `P` (`prelcg.rs` の `lcg_probe` の最初の呼び出し) だけにする (ns1760995 は前処理のかけ直しの後の `P` が 150〜190 秒)
/// - `g`: 行の列挙の延長に数える得を、固定した列と実際に消える同値の列だけにする (境界を締めただけでは数えない。neos-5273874-yomtsa 1T は
///   0-1 でない整数列の締めが 16 行ごとに 1700〜3400 本出続け、`ef` でも延長が止まらなかった。README 13 節)
pub(crate) fn prbext2(c: char) -> bool {
    env_def!("ENOMOTO_MIP_PRBEXT2", "efg").is_some_and(|v| v.contains(c) || v.contains('1'))
}

/// 行の列挙の延長 (PRBEXT) を使うか ([`prbext_on`] と、[`prbext2`] の `f` の最初の `P` か)
pub(crate) fn prbext_enum_on() -> bool {
    prbext_on() && (!prbext2('f') || PRBEXT_P_FIRST.with(|c| c.get()))
}

/// 列の探りの延長 (PRBEXT) を使うか ([`prbext_enum_on`] で、[`prbext2`] の `e` でない)
pub(crate) fn prbext_sweep_on() -> bool {
    prbext_enum_on() && !prbext2('e')
}

/// [`ENUM_PCAP`] の物差しでの今の手間
fn enum_pcap_pw(pc: &([f64; 3], (u64, u64, u64), f64), dom: &domain::Domain, sel: u64) -> f64 {
    let (w, s, _) = pc;
    w[0] * (dom.debug_work().saturating_sub(s.0) + sel) as f64 + w[1] * domain::act_work().saturating_sub(s.1) as f64 + w[2] * domain::chg_count().saturating_sub(s.2) as f64
}

/// [`ENUM_PCAP`] の上限を越えたか (`sel` は行の重なりの比べで見た列の延べ本数。行の走査の重み w0 で数える)
fn enum_pcap_over(pc: &([f64; 3], (u64, u64, u64), f64), dom: &domain::Domain, sel: u64) -> bool {
    let (w, s, lim) = pc;
    let pw = w[0] * (dom.debug_work().saturating_sub(s.0) + sel) as f64 + w[1] * domain::act_work().saturating_sub(s.1) as f64 + w[2] * domain::chg_count().saturating_sub(s.2) as f64;
    pw > *lim
}

/// 列挙の葉で解を捨てる学んだ節 (プロービングの融合の段 3 の `P`、[`prelcg::lcg_probe`]): 節 (文字 (列, 上限の文字か, 値) の組。全部は
/// 成り立たない) と、列ごとの節の番号
pub(crate) struct EnumClauses<'a> {
    cl: &'a [Vec<(usize, bool, f64)>],
    by_col: crate::fixhash::HashMap<usize, Vec<u32>>,
}

impl<'a> EnumClauses<'a> {
    pub(crate) fn new(cl: &'a [Vec<(usize, bool, f64)>]) -> Self {
        let mut by_col: crate::fixhash::HashMap<usize, Vec<u32>> = crate::fixhash::HashMap::default();
        for (i, c) in cl.iter().enumerate() {
            for &(j, _, _) in c {
                by_col.entry(j).or_default().push(i as u32);
            }
        }
        EnumClauses { cl, by_col }
    }

    /// 今の定義域 (葉: 行の列は全部固定) で、`vars` の列に触れる節のどれかの文字が全部成り立つ (この解は節に反する)
    fn violated(&self, dom: &domain::Domain, vars: &[usize]) -> bool {
        let holds = |&(j, up, v): &(usize, bool, f64)| if up { dom.up[j] <= v } else { dom.lo[j] >= v };
        vars.iter().filter_map(|j| self.by_col.get(j)).flatten().any(|&i| self.cl[i as usize].iter().all(holds))
    }
}

/// [`enumerate_rows`] の行の選びで、残っている行の数と長さの和を位置の後ろ側について答える Fenwick の木
struct AliveSum {
    cnt: Vec<u64>,
    len: Vec<u64>,
    tot: (u64, u64),
}

impl AliveSum {
    fn new(lens: &[u64]) -> Self {
        let n = lens.len();
        let (mut cnt, mut len) = (vec![0u64; n + 1], vec![0u64; n + 1]);
        for (i, &l) in lens.iter().enumerate() {
            let mut k = i + 1;
            while k <= n {
                cnt[k] += 1;
                len[k] += l;
                k += k & k.wrapping_neg();
            }
        }
        AliveSum { cnt, len, tot: (n as u64, lens.iter().sum()) }
    }
    /// 位置 `i` の行を外す (長さ `l`)
    fn remove(&mut self, i: usize, l: u64) {
        let n = self.cnt.len() - 1;
        let mut k = i + 1;
        while k <= n {
            self.cnt[k] -= 1;
            self.len[k] -= l;
            k += k & k.wrapping_neg();
        }
        self.tot.0 -= 1;
        self.tot.1 -= l;
    }
    /// 位置 `from` 以後の残っている行の (数, 長さの和)
    fn suffix(&self, from: usize) -> (u64, u64) {
        let (mut c, mut l) = (0u64, 0u64);
        let mut k = from.min(self.cnt.len() - 1);
        while k > 0 {
            c += self.cnt[k];
            l += self.len[k];
            k -= k & k.wrapping_neg();
        }
        (self.tot.0 - c, self.tot.1 - l)
    }
}

/// [`enumerate_rows`] の葉の表の鍵: 列 `k` と上限か (`2 k + 上限`)
#[inline]
fn enum_key(k: usize, upper: bool) -> u64 {
    2 * k as u64 + upper as u64
}

/// 試作 `ENOMOTO_MIP_ENUMPAR` (既定オフ、親の依頼。analysis/par4_20261228 の 6 節): スレッドが 2 本以上のとき、行の列挙 ([`enumerate_rows`]) を並べて回す。
/// 続く行を塊にして塊の始めの定義域の写しで列挙し、結果は行の順に 1 本で取り込む。塊は 1 本 1 行から始め、締めが出なければ 2 倍 (16 行まで)、
/// 出たら 1 行に戻す。締めが出ない間は 1 本で回すときと同じ結果で、出た塊の残りの行はその締めを知らないまま列挙した弱い結果になる (正しさは同じ)。
/// 値に `s` があれば、締めが出た時点で塊の残りを捨てて解き直す (結果は 1 本で回すときと同じ)
fn enumpar() -> Option<&'static str> {
    static V: std::sync::OnceLock<Option<String>> = std::sync::OnceLock::new();
    V.get_or_init(|| env_str!("ENOMOTO_MIP_ENUMPAR").filter(|v| *v != "0" && *v != "off").map(|v| v.to_string())).as_deref()
}

/// [`enumerate_rows`] の 1 行の列挙の結果: (列, 記憶の鍵, 解, どの解でも締まる境界)
type EnumRowOut = (Vec<usize>, Option<u64>, Vec<u32>, Vec<(usize, bool, f64)>);

/// [`enumpar`] の 1 行の結果と、その手間 ([`domain::work_counters`] の差)
struct EnumRow {
    out: Option<Option<EnumRowOut>>,
    work: [u64; 4],
}

/// [`enumpar`] の 1 行の仕事。手間の数は控えて元に戻す (取り込むときに行の順に足す)
fn enum_row_job(f: &(impl Fn(&mut domain::Domain, usize) -> Option<Option<EnumRowOut>> + Sync), d: &mut domain::Domain, i: usize) -> EnumRow {
    let c0 = domain::work_counters();
    let out = f(d, i);
    let c1 = domain::work_counters();
    domain::set_work_counters(c0);
    EnumRow { out, work: std::array::from_fn(|q| c1[q] - c0[q]) }
}

/// HiGHS 1.15.1 の Enumeration 前処理 (`HPresolve::enumerateSolutions`) と同じ規則の行の列挙。
/// 固定されていない列がすべて 0-1 で 2〜8 本の行を選び (列の行の数の平均の大きい順、列の重なりが 5 割を超える行は後ろの方を外す)、行の列のすべての割り当てを伝播つきで列挙する。どの実行可能な割り当てでも締まる境界 (各解の境界の弱い方) を返し、
/// 行の中でどの解でも同じ値・逆の値の列の組を `equiv` に足す。
/// 実行可能な割り当てのない行があれば `None` (問題は実行不能)。返り値は (締める境界、列挙した行の数、解の数の合計)。
/// physiciansched6-2 では HiGHS の前処理のこの規則を切ると、HiGHS の前処理後の問題に対する ENOMOTO の根の LP が 48974 -> 48374 に下がる
/// 手間の上限 `pcap` (手間の重み w0..w2, 数えの始め, 上限。PRELCG `P` の列の探りと同じ [`lcg::ProbeCap`]) と前処理の時間の止めだけで止める
/// (行の数 400・空振り 6 の上限と、列挙とプロービングの繰り返し (`ENUM_ADAPT`・`ENUM_WHERE`・`ENUM_PRESOLVE`) は 2026-12-24 に消した。analysis/removeA_20261224)
#[allow(clippy::too_many_arguments)]
fn enumerate_rows(prob: &MipProblem, dom: &mut domain::Domain, bin0: &[bool], mut equiv: Option<&mut Vec<(usize, usize, bool)>>, mut edges: Option<&mut Vec<(u32, u32)>>, conf: Option<&EnumClauses>, pc: &([f64; 3], (u64, u64, u64), f64)) -> Option<(Vec<(usize, bool, f64)>, usize, usize)> {
    const MAX_ROW: usize = 8;
    // `ENOMOTO_MIP_TICKFILL` の `p` (既定は切): 列挙の伝播の手間を重みの差で足す ([`crate::ticks::pre_win`])
    let _pw = crate::ticks::pre_win(crate::ticks::PX_ENUM);
    // ここまでの得 (締めた境界と同値な組の数)
    let mut gain_k = 0usize;
    // 行の重なりの比べで見た列の延べ本数 (`b` の手間に数える)
    let mut sel_work = 0u64;
    let row_vars = |dom: &domain::Domain, i: usize| -> Option<Vec<usize>> {
        let mut v = Vec::new();
        for &(j, _) in &prob.rows[i] {
            if dom.lo[j] == dom.up[j] {
                continue;
            }
            if !bin0[j] || v.len() >= MAX_ROW {
                return None;
            }
            v.push(j);
        }
        if v.len() < 2 {
            return None;
        }
        v.sort_unstable();
        Some(v)
    };
    let fs = pretime::fine("enum_sel");
    // 候補の行 (HiGHS は列のプロービングの点数の平均で並べる。ここでは列の行の数の平均)
    // `PRBENUM` の `m` (既定): 前の列挙で成果のなかった、変わっていない行を外す
    let memo_on = lcg::Engine::prbenum('m');
    let memo: crate::fixhash::HashSet<u64> = if memo_on { ENUM_MEMO.with(|m| m.borrow().clone()) } else { Default::default() };
    let mut n_memo_skip = 0usize;
    // 診断 `ENOMOTO_MIP_DEBUG_MEMOCHK=1` (道筋は変わる。数えるだけ): 記憶で飛ばす行も列挙し、その行で得が出たかを数える
    // (外側の再スタート・サブ MIP で、前に成果のなかった行が今の境界では得を出す割合。HEAD5 の依頼 2026-12-23)
    let memo_chk = memo_on && env_str!("ENOMOTO_MIP_DEBUG_MEMOCHK").is_some();
    let mut memo_rows: crate::fixhash::HashSet<usize> = Default::default();
    let mut rows: Vec<(f64, usize, Vec<usize>)> = (0..prob.m)
        .filter(|&i| {
            let skip = memo_on && !memo.is_empty() && memo.contains(&enum_row_key(prob, dom, i));
            n_memo_skip += skip as usize;
            if skip && memo_chk {
                memo_rows.insert(i);
                return true;
            }
            !skip
        })
        .filter_map(|i| row_vars(dom, i).map(|v| (v.iter().map(|&j| prob.cols[j].len() as f64).sum::<f64>() / v.len() as f64, i, v)))
        .collect();
    let mut memo_chk_n = [0usize; 2];
    if n_memo_skip > 0 && env_str!("ENOMOTO_MIP_LOG").is_some() {
        eprintln!("MIP: PRBENUM m: skipped {n_memo_skip} unchanged rows without gain in an earlier enumeration ({} candidate rows left)", rows.len());
    }
    // 試作 `ENOMOTO_MIP_PRBENUM` の `o` (analysis/presolvegap_20261213 の 2 節): HiGHS の並べ方 (`computeProbingScore`) に寄せ、
    // 列の含意の数 (x = 1 側 × x = 0 側。含意の表 [`domain::Domain::impl_degree`]) の平均の大きい順に並べる (同じなら列の行の数の平均の順)。
    // HiGHS の頭打ち (5000・100) は使わない
    if lcg::Engine::prbenum('o') {
        let sc = |v: &[usize]| v.iter().map(|&j| dom.impl_degree(2 * j) as f64 * dom.impl_degree(2 * j + 1) as f64).sum::<f64>() / v.len() as f64;
        let mut r2: Vec<(f64, f64, usize, Vec<usize>)> = rows.into_iter().map(|(a, i, v)| (sc(&v), a, i, v)).collect();
        r2.sort_by(|a, b| b.0.total_cmp(&a.0).then(b.1.total_cmp(&a.1)).then(a.2.cmp(&b.2)));
        rows = r2.into_iter().map(|(_, a, i, v)| (a, i, v)).collect();
    } else {
        rows.sort_by(|a, b| b.0.total_cmp(&a.0).then(a.1.cmp(&b.1)));
    }
    // 重なりの多い行を外す
    let mut keep: Vec<(usize, Vec<usize>)> = Vec::new();
    let mut removed = vec![false; rows.len()];
    // 行どうしの重なりを全部の組で比べず (行の数の 2 乗)、列ごとの行の並びから列を共有する後ろの行だけ数える。
    // 外れる行・残る行と、比べの手間の数 `sel_work` (`PRBENUM` の `b` の上限に使う) は全部の組で比べる形と同じ
    // (後ろの残っている行の数と長さの和を Fenwick の木で持つ)。physiciansched3-4 で前処理の 4 割がこの比べだった (analysis/dynparam_20261223/prebreak.md)
    let mut col_rows: Vec<Vec<u32>> = vec![Vec::new(); prob.n];
    for (b, r) in rows.iter().enumerate() {
        for &c in &r.2 {
            col_rows[c].push(b as u32);
        }
    }
    let mut ovc: Vec<u32> = vec![0; rows.len()];
    let mut touched: Vec<usize> = Vec::new();
    let mut alive = AliveSum::new(&rows.iter().map(|r| r.2.len() as u64).collect::<Vec<_>>());
    for a in 0..rows.len() {
        if removed[a] {
            continue;
        }
        keep.push((rows[a].1, rows[a].2.clone()));
        // `b`: 行を選ぶ間も手間の上限を見る (重なりの比べは行の数の 2 乗の手間)
        if keep.len() % 16 == 0 && enum_pcap_over(pc, dom, sel_work) {
            if env_str!("ENOMOTO_MIP_LOG").is_some() {
                eprintln!("MIP: PRBENUM b: stopped choosing the rows at the probing work cap after {} of {} candidate rows", keep.len(), rows.len());
            }
            break;
        }
        let va = &rows[a].2;
        // 後ろの残っている行との比べの手間 (前の形で 1 組ごとに足していた |va| + |vb| の和) をまとめて足す
        let (cnt, len) = alive.suffix(a + 1);
        sel_work += va.len() as u64 * cnt + len;
        // 列を共有する後ろの行だけ重なりを数える (共有しない行は重なり 0 で外れない)
        for &c in va {
            let lst = &col_rows[c];
            for &b in &lst[lst.partition_point(|&b| b as usize <= a)..] {
                let b = b as usize;
                if removed[b] {
                    continue;
                }
                if ovc[b] == 0 {
                    touched.push(b);
                }
                ovc[b] += 1;
            }
        }
        for &b in &touched {
            let ov = ovc[b] as usize;
            ovc[b] = 0;
            if 100 * ov / va.len().min(rows[b].2.len()) > 50 {
                removed[b] = true;
                alive.remove(b, rows[b].2.len() as u64);
            }
        }
        touched.clear();
    }
    drop(fs);
    // 列挙 (深さ優先、割り当てるたびに伝播)
    fn rec(prob: &MipProblem, dom: &mut domain::Domain, vars: &[usize], idx: usize, pos0: usize, sols: &mut Vec<u32>, wc: &mut Option<crate::fixhash::U64Map<f64>>, conf: Option<&EnumClauses>) {
        // 1 行の列挙の途中でも、前処理の止めの合図 (期限・取り消し) を 4096 回の呼び出しごとに見る。止めの後はこの行の列挙をやめる
        // (呼び手が [`ENUM_REC_STOP`] を見て、この行の解を捨てる)。止めの合図は期限の後にしか立たないので、期限の前の道筋は変わらない
        // (analysis/det1tfg_20261222 の 13 節: 1 行の列挙には手間の上限も期限の確かめもなく、1 行だけで期限を越えうる)
        if ENUM_REC_STOP.with(|c| c.get()) {
            return;
        }
        let calls = ENUM_REC_CALLS.with(|c| {
            c.set(c.get().wrapping_add(1));
            c.get()
        });
        if calls % 4096 == 0 && presolve_stop() {
            ENUM_REC_STOP.with(|c| c.set(true));
            return;
        }
        let mut i = idx;
        while i < vars.len() && dom.lo[vars[i]] == dom.up[vars[i]] {
            i += 1;
        }
        if i == vars.len() {
            // `P`: 学んだ節に反する解は捨てる
            if conf.is_some_and(|c| c.violated(dom, vars)) {
                return;
            }
            let _fl = pretime::fine("enum_leaf");
            let mut mask = 0u32;
            for (t, &j) in vars.iter().enumerate() {
                if dom.lo[j] >= 0.5 {
                    mask |= 1 << t;
                }
            }
            sols.push(mask);
            // この解で締まった境界 (同じ列の側が何度も変わったら一番締まった値)。鍵は 2 k + 上限か ([`enum_key`]、ハッシュの軽い表。
            // 回す順は呼び手で列の番号の順に並べ直す (`DETORDER` の `e`)、analysis/dynparam_20261223/prebreak.md)
            let mut cur: crate::fixhash::U64Map<f64> = crate::fixhash::U64Map::default();
            for (k, upper, v) in dom.changes_since(pos0) {
                let e = cur.entry(enum_key(k, upper)).or_insert(v);
                *e = if upper { e.min(v) } else { e.max(v) };
            }
            // `ENOMOTO_MIP_TICKFILL` の `e` (既定に入れない、analysis/det1tfg_20261222 の 10・13 節): 葉ごとの表の仕事 (境界の変化を集める `cur` と、
            // 前の解との突き合わせの `wc`) を伝播の手間に足す。数えていないと、行の列挙の手間の秒が壁時計の 1/2.4 しか進まなかった (neos-578379 1T)
            if crate::ticks::tickfill('e') {
                crate::ticks::add(crate::ticks::PROP, (dom.stack_len().saturating_sub(pos0) + wc.as_ref().map_or(0, |w| w.len())) as u64 + 1);
            }
            match wc {
                None => *wc = Some(cur),
                Some(w) => {
                    w.retain(|key, v| match cur.get(key) {
                        Some(&c) => {
                            *v = if key & 1 == 1 { v.max(c) } else { v.min(c) };
                            true
                        }
                        None => false,
                    });
                }
            }
            return;
        }
        let j = vars[i];
        for val in [0.0, 1.0] {
            let pos = dom.stack_len();
            if val == 0.0 {
                dom.tighten_upper(prob, j, 0.0);
            } else {
                dom.tighten_lower(prob, j, 1.0);
            }
            if dom.propagate(prob) {
                rec(prob, dom, vars, i + 1, pos0, sols, wc, conf);
            }
            dom.backtrack_to(prob, pos);
        }
    }
    // 1 行の列挙 (定義域は元の点に戻す): `None` は途中で止めの合図、`Some(None)` は対象の行でない、ほかは (列, 記憶の鍵, 解, どの解でも締まる境界)
    let one_row = |dom: &mut domain::Domain, i: usize, with_key: bool| -> Option<Option<EnumRowOut>> {
        let Some(vars) = row_vars(dom, i) else { return Some(None) };
        let key = (memo_on && with_key).then(|| enum_row_key(prob, dom, i));
        let pos0 = dom.stack_len();
        let mut sols: Vec<u32> = Vec::new();
        let mut wc: Option<crate::fixhash::U64Map<f64>> = None;
        let fr = pretime::fine("enum_rec");
        ENUM_REC_STOP.with(|c| c.set(false));
        rec(prob, dom, &vars, 0, pos0, &mut sols, &mut wc, conf);
        drop(fr);
        if ENUM_REC_STOP.with(|c| c.replace(false)) {
            return None;
        }
        // どの解でも締まる境界は、この先の行の列挙にも使う
        let mut tight: Vec<(usize, bool, f64)> = Vec::new();
        for (key, v) in wc.unwrap_or_default() {
            let (k, upper) = ((key >> 1) as usize, key & 1 == 1);
            if (upper && v < dom.up[k] - 1e-9 * (1.0 + v.abs())) || (!upper && v > dom.lo[k] + 1e-9 * (1.0 + v.abs())) {
                tight.push((k, upper, v));
            }
        }
        // `ENOMOTO_MIP_DETORDER` の `e` (既定、[`detorder`]): `wc` は HashMap で回す順が走りごとに変わる (種がプロセスごと) ので、締めを列の番号の順にする。
        // 締めの順で伝播の待ち行列の順と手間が変わり、同じ設定でも道筋が分かれていた (30n20b8 1T 種 2、analysis/det1tfg_20261222 の 6 節)
        if detorder('e') {
            tight.sort_unstable_by_key(|&(k, upper, _)| (k, upper));
        }
        Some(Some((vars, key, sols, tight)))
    };
    let mut out: Vec<(usize, bool, f64)> = Vec::new();
    let (mut done, mut nsol) = (0usize, 0usize);
    // 診断 `ENOMOTO_MIP_ENUMREL` の `e` ([`enumrel`]): 列挙の始めの定義域を写しておき、終わった後に同じ行を写しで数え直す
    let mut rel_d = (enumrel::has('e') || enumrel::has('w')).then(|| dom.clone());
    let mut rel_rows = 0usize;
    // ログで、PRBEXT の延長で基準の上限を越えたことを出したか (1 回だけ出す)
    let mut enum_ext_logged = false;
    // `ENOMOTO_MIP_PRBEXT2` の `g`: この呼び出しで見つけた同値の列のまとまり (素集合。使うときだけ作る)
    let mut eq_dsu: Option<Vec<usize>> = None;
    fn dsu_find(d: &mut [usize], mut x: usize) -> usize {
        while d[x] != x {
            d[x] = d[d[x]];
            x = d[x];
        }
        x
    }
    // 試作 `ENOMOTO_MIP_ENUMPAR` ([`enumpar`]): 続く行を塊にし、塊の始めの定義域の写しで並べて列挙しておき、結果はこのループで行の順に取り込む
    let par_k = if enumpar().is_some() && keep.len() > 1 { solver::mip_threads() } else { 1 };
    let par_exact = enumpar().is_some_and(|v| v.contains('s'));
    let mut par_doms: Vec<domain::Domain> = Vec::new();
    // 前の塊で主が取り込んだ締め (行ごと。写しにも次の塊の始めに同じ順で入れる)
    let mut par_pend: Vec<Vec<(usize, bool, f64)>> = Vec::new();
    let mut par_res: std::collections::VecDeque<EnumRow> = Default::default();
    // 1 本あたりの行の数と、今の塊で締めが出たか
    let (mut par_b, mut par_gain) = (0usize, false);
    let mut par_st = [0usize; 4];
    let mut par_keys: std::collections::VecDeque<Option<u64>> = Default::default();
    for (t_row, (i, _)) in keep.iter().enumerate() {
        // 前処理の止めの合図 (期限・取り消し) は、行が重いとき (手間の上限の物差しで 1 行が上限の 1/16 を越えるとき) は毎行見る。16 行ごとだと、
        // 1 行 1 秒前後の ns1760995 1T で期限を 14 秒越えた (analysis/det1tfg_20261222 の 9.4 節)。軽い行は今までどおり 16 行ごと
        let heavy_rows = done > 0 && 16.0 * enum_pcap_pw(pc, dom, sel_work) / done as f64 > pc.2;
        if (done % 16 == 0 || heavy_rows) && presolve_stop() {
            break;
        }
        // 診断 `ENOMOTO_MIP_PRBCMP_CAPDBG` (analysis/det1tfg_20261222 の 9.2 節): 列挙の 16 行ごとの手間・得・最後に得が出た時点の手間
        if done % 16 == 0 && env_str!("ENOMOTO_MIP_PRBCMP_CAPDBG").is_some() {
            eprintln!(
                "MIP: PRBCMP enumdbg rows {done} of {} pw {:.3e} cap {:.3e} lg {:.3e} gain {gain_k} out {}",
                keep.len(),
                enum_pcap_pw(pc, dom, sel_work),
                pc.2,
                ENUM_LAST_GAIN_PW.with(|c| c.get()),
                out.len()
            );
        }
        // `ENOMOTO_MIP_PRBEXT` ([`prbext_on`]): 上限を max(上限, 2 × 最後に得が出た時点の手間) にする
        // `ENOMOTO_MIP_PRBEXT2` の `f` ([`prbext_enum_on`]): 最初の `P` でなければ延ばさない
        let over = if prbext_enum_on() {
            let pw = enum_pcap_pw(pc, dom, sel_work);
            let ext = 2.0 * ENUM_LAST_GAIN_PW.with(|c| c.get());
            if done > 0 && done % 16 == 0 && pw > pc.2 && pw <= ext && !enum_ext_logged && env_str!("ENOMOTO_MIP_LOG").is_some() {
                enum_ext_logged = true;
                eprintln!("MIP: PRBEXT: the enumeration runs past the base cap {:.3e} (work {pw:.3e}, extended cap {ext:.3e}, row {done} of {}, first P {})", pc.2, keep.len(), PRBEXT_P_FIRST.with(|c| c.get()));
            }
            pw > pc.2.max(ext)
        } else {
            enum_pcap_over(pc, dom, sel_work)
        };
        if done > 0 && done % 16 == 0 && over {
            if env_str!("ENOMOTO_MIP_LOG").is_some() {
                eprintln!("MIP: PRBENUM b: stopped the enumeration at the probing work cap after {done} of {} rows: gain {gain_k}", keep.len());
            }
            break;
        }
        if par_k > 1 && par_res.is_empty() {
            par_b = if par_gain || par_b == 0 { 1 } else { (2 * par_b).min(16) };
            par_gain = false;
            let batch = &keep[t_row..(t_row + par_k * par_b).min(keep.len())];
            while par_doms.len() + 1 < par_k.min(batch.len()) {
                par_doms.push(dom.clone());
            }
            par_st[0] += 1;
            par_st[1] += batch.len();
            // 記憶の鍵は主のスレッドで作る (塊の始めの定義域 = 写しの定義域で。鍵に使う外側の列の番号の表 [`subcompact::key_map`] はスレッドごとの値で、
            // 手伝いのスレッドで作るとサブ MIP の鍵が変わり、記憶に当たらなくなる)
            par_keys = batch.iter().map(|(i, _)| memo_on.then(|| enum_row_key(prob, dom, *i))).collect();
            // 仕事の割り当ては行の番号だけで決める (早い者勝ちにしない)。写しは主と同じ締めを同じ順に入れるので、結果は台の混み具合によらない
            let part = |d: &mut domain::Domain, w: usize| -> Vec<EnumRow> { batch.iter().skip(w).step_by(par_k).map(|(i, _)| enum_row_job(&|d: &mut domain::Domain, i: usize| one_row(d, i, false), d, *i)).collect() };
            let ctx = PresolveStopCtx::capture();
            let pend = std::mem::take(&mut par_pend);
            let (mine, rest, tk_main) = std::thread::scope(|sc| {
                let hs: Vec<_> = par_doms
                    .iter_mut()
                    .enumerate()
                    .map(|(w, d)| {
                        let (ctx, pend, part) = (&ctx, &pend, &part);
                        sc.spawn(domain::own(move || {
                            PresolveStopCtx::run(ctx, || {
                                let tk0 = crate::ticks::total_quiet();
                                for g in pend {
                                    for &(k, upper, v) in g {
                                        if upper {
                                            d.tighten_upper(prob, k, v);
                                        } else {
                                            d.tighten_lower(prob, k, v);
                                        }
                                    }
                                    d.propagate(prob);
                                }
                                let r = part(d, w + 1);
                                (r, crate::ticks::total_quiet() - tk0)
                            })
                        }))
                    })
                    .collect();
                let tk0 = crate::ticks::total_quiet();
                let mine = part(dom, 0);
                let tk = crate::ticks::total_quiet() - tk0;
                (mine, hs.into_iter().map(|h| h.join().expect("ENUMPAR: 写しの列挙が落ちた")).collect::<Vec<_>>(), tk)
            });
            // 主の時計は、一番長い 1 本の分だけ進める (PRBPAR と同じ)
            let tk_max = rest.iter().map(|r| r.1).fold(0.0, f64::max);
            crate::ticks::add_wait('a', crate::ticks::PRE, tk_max - tk_main);
            let mut its: Vec<_> = std::iter::once(mine).chain(rest.into_iter().map(|r| r.0)).map(|v| v.into_iter()).collect();
            for q in 0..batch.len() {
                par_res.push_back(its[q % par_k].next().expect("ENUMPAR: 行の数が合わない"));
            }
        }
        let row = if par_k > 1 {
            let r = par_res.pop_front().expect("ENUMPAR: 結果がない");
            // 手間は取り込むときに行の順に足す (列挙の上限・延長の判定は 1 本で回すときと同じ数え方になる)
            let c = domain::work_counters();
            domain::set_work_counters(std::array::from_fn(|q| c[q] + r.work[q]));
            r.out
        } else {
            one_row(dom, *i, true)
        };
        // 1 行の列挙の途中で前処理の止めの合図が立ったら、この行の解は不完全なので捨てて、列挙をやめる (定義域は `rec` の戻しで元の点に戻っている)
        let Some(row) = row else { break };
        rel_rows = t_row + 1;
        let par_key = if par_k > 1 { par_keys.pop_front().flatten() } else { None };
        let Some((vars, key, sols, mut tight)) = row else { continue };
        let key = key.or(par_key);
        // `m`: 列挙の前の行の鍵と、ここまでの得 (締め・同値な組)
        let memo_key = key.map(|k| (k, gain_k));
        done += 1;
        if sols.is_empty() {
            return None;
        }
        nsol += sols.len();
        let mut found = 0usize;
        if par_k > 1 && !tight.is_empty() {
            // 塊の始めの後に同じ塊の前の行が締めた分を除く
            let n0 = tight.len();
            tight.retain(|&(k, upper, v)| (upper && v < dom.up[k] - 1e-9 * (1.0 + v.abs())) || (!upper && v > dom.lo[k] + 1e-9 * (1.0 + v.abs())));
            par_st[2] += n0 - tight.len();
            if !tight.is_empty() {
                par_gain = true;
                par_pend.push(tight.clone());
                if par_exact {
                    par_st[3] += par_res.len();
                    par_res.clear();
                    par_keys.clear();
                }
            }
        }
        for &(k, upper, v) in &tight {
            if upper {
                dom.tighten_upper(prob, k, v);
            } else {
                dom.tighten_lower(prob, k, v);
            }
        }
        if !tight.is_empty() && !dom.propagate(prob) {
            return None;
        }
        found += tight.len();
        // `ENOMOTO_MIP_PRBEXT2` の `g` ([`prbext2`]): PRBEXT の延長に数える得は、固定した列 (下限 = 上限になった列) と、実際に消える同値の列だけ
        let mut found_g = tight.iter().filter(|&&(k, _, _)| dom.lo[k] == dom.up[k]).count();
        gain_k += tight.len();
        out.extend(tight);
        if let Some(eq) = equiv.as_deref_mut() {
            for a in 0..vars.len() {
                for b in a + 1..vars.len() {
                    if dom.lo[vars[a]] == dom.up[vars[a]] || dom.lo[vars[b]] == dom.up[vars[b]] {
                        continue;
                    }
                    let same = sols.iter().all(|&s| ((s >> a) & 1) == ((s >> b) & 1));
                    let comp = sols.iter().all(|&s| ((s >> a) & 1) != ((s >> b) & 1));
                    if same || comp {
                        eq.push((vars[a], vars[b], comp));
                        found += 1;
                        gain_k += 1;
                        // `g`: 同値は、まだつながっていない 2 つのまとまりをつないだときだけ 1 列と数える (連鎖した同値・同じ組の数え直しを除く)
                        if prbext2('g') {
                            let dsu = eq_dsu.get_or_insert_with(|| (0..prob.n).collect());
                            let (ra, rb) = (dsu_find(dsu, vars[a]), dsu_find(dsu, vars[b]));
                            if ra != rb {
                                dsu[ra] = rb;
                                found_g += 1;
                            }
                        }
                    }
                }
            }
        }
        // `ENOMOTO_MIP_PRBEXT`: この行で得 (締め・同値な組) が出たら、その時点の手間を覚える。`ENOMOTO_MIP_PRBEXT2` の `g` なら、得は固定した列と
        // 実際に消える同値の列だけ (境界を締めただけでは数えない。neos-5273874-yomtsa は 0-1 でない整数列の締めが行ごとに出続け、延長が止まらなかった)
        if (if prbext2('g') { found_g > 0 } else { found > 0 }) && prbext_on() {
            let pw = enum_pcap_pw(pc, dom, sel_work);
            ENUM_LAST_GAIN_PW.with(|c| c.set(pw));
        }
        // どの解にも現れない文字の組 (x_a = va かつ x_b = vb) は衝突の組 (HiGHS は列挙で行がクリークになると分かればクリーク表に入れる)。
        // 文字は 2j (x_j = 1)・2j + 1 (x_j = 0)
        if let Some(ed) = edges.as_deref_mut() {
            for a in 0..vars.len() {
                for b in a + 1..vars.len() {
                    if dom.lo[vars[a]] == dom.up[vars[a]] || dom.lo[vars[b]] == dom.up[vars[b]] {
                        continue;
                    }
                    for va in 0..2u32 {
                        for vb in 0..2u32 {
                            if !sols.iter().any(|&s| ((s >> a) & 1) == va && ((s >> b) & 1) == vb) {
                                let la = 2 * vars[a] as u32 + (1 - va);
                                let lb = 2 * vars[b] as u32 + (1 - vb);
                                ed.push((la.min(lb), la.max(lb)));
                            }
                        }
                    }
                }
            }
        }
        if let Some((key, g0)) = memo_key {
            if gain_k == g0 {
                ENUM_MEMO.with(|m| m.borrow_mut().insert(key));
            }
            // 診断 `DEBUG_MEMOCHK`: 記憶で飛ばすはずだった行の列挙の結果
            if memo_chk && memo_rows.contains(i) {
                memo_chk_n[(gain_k > g0) as usize] += 1;
            }
        }
    }
    if env_str!("ENOMOTO_MIP_LOG").is_some() && !keep.is_empty() {
        eprintln!(
            "MIP: ENUM: {done} of {} rows, tightened {}, fixed {}, gain {gain_k}, solutions {nsol}; threads {par_k}, batches {} rows {} (tightenings already known {}, rows redone {})",
            keep.len(),
            out.len(),
            out.iter().filter(|x| dom.lo[x.0] == dom.up[x.0]).map(|x| x.0).collect::<std::collections::BTreeSet<_>>().len(),
            par_st[0],
            par_st[1],
            par_st[2],
            par_st[3]
        );
    }
    if let Some(mut d) = rel_d.take() {
        enumrel::presolve_diag(prob, &mut d, &keep[..rel_rows], pc.0, conf.map_or(0, |c| c.cl.len()));
    }
    if memo_chk {
        eprintln!("MIP: MEMOCHK: {} rows the memo would skip: enumerated {}, with gain {}, without gain {}", memo_rows.len(), memo_chk_n[0] + memo_chk_n[1], memo_chk_n[1], memo_chk_n[0]);
    }
    Some((out, done, nsol))
}

/// 幅の極めて小さな列の固定 (既定で使う。`ENOMOTO_MIP_NO_TINY_WIDTH_FIX` で使わない): 幅 `up - lo` が許容誤差
/// (`ENOMOTO_T_MIP_TINY_WIDTH_TOL`、既定は MIP の実行可能性の許容誤差 [`domain::FEASTOL`] = 1e-6) 以下の列を 1 点に固定する
/// (許容誤差の内の交差 `lo > up` も同じ)。HiGHS 1.15.1 の前処理 (`HPresolve::checkColBounds`) は幅が
/// `mip_feasibility_tolerance` 以下で、幅が `small_matrix_value` (1e-9) 以下か列の最大の |係数| × 幅が許容誤差以下の列を
/// 下限で固定する。プロービング・伝播は連続列の境界を伝播の誤差の分 (1e-9) だけ緩めて入れるので、値 0 のはずの列が
/// `[0, 1e-9]` で残り、許容誤差の範囲で冗長な行 (`x + y <= 1 - 1e-9`) を係数の強化が縮めて最適解を厳密に切っていた
/// (uccase12 の再スタート後、analysis/equiv2_bug_20261022.md)。固定してしまえば幅の小さな列はどの手順からも見えない。
///
/// - 固定する点: 区間に整数 (0 を含む) があればそれ (伝播が緩める前の値)、なければ下限 (HiGHS と同じ)。目的の係数の側の端は
///   使わない: 緩めた側の端 (元の問題では値を取れない) に固定すると、連続列の等式の連鎖が 1e-8 の大きさで破れ、前処理
///   (許容誤差 1e-9) が実行不能と判定する (benchmarks/tinywidth_20261022 の fuzz_mixtiny、seed 68 など)。
///   整数列は丸め済みなので、交差か幅の小さな区間が 1 つの整数を囲むときだけ当たる。
/// - 行の扱い: 固定で列の値は固定する点から最大 `s_j` (遠い方の端までの距離) 動く。不等式の行は失う余裕 `|a_ij| s_j` だけ
///   右辺を緩める (元の問題で厳密に実行可能な点は 1 つも切らない。緩めないと `x + y <= 1 - 2e-9` が整数だけの行
///   `x <= 1 - 2e-9` になり、整数の行の丸め (許容誤差 1e-9) が x = 1 を切る)。各行の緩めの和 `Σ |a_ij| s_j` は許容誤差まで
///   (越える列は固定しない。緩めには丸めの余裕 1e-9 (1 + |b|) を足す)。等式の行は緩められないので、破れの和が `1e-9 (1 + |b|)` (前処理の許容誤差) までの列だけ固定する。
///
/// 固定した列の数を返す。
pub(crate) fn fix_tiny_width_columns(rows: &[Vec<(usize, f64)>], row_lo: &mut [f64], row_up: &mut [f64], lo: &mut [f64], up: &mut [f64], is_int: &[bool], submip: bool, site: &'static str) -> usize {
    if env_str!("ENOMOTO_MIP_NO_TINY_WIDTH_FIX").is_some() {
        return 0;
    }
    let tol = tunable!("ENOMOTO_T_MIP_TINY_WIDTH_TOL", domain::FEASTOL, f64);
    let n = lo.len();
    // 固定する候補 (列, 点, 遠い方の端までの距離)
    let mut cand: Vec<(usize, f64, f64)> = Vec::new();
    for j in 0..n {
        let (l, u) = (lo[j], up[j]);
        if !(l.is_finite() && u.is_finite()) || l == u || u - l > tol || l - u > tol {
            continue;
        }
        let (a, b) = (l.min(u), l.max(u));
        let k = (0.5 * (a + b)).round();
        let v = if is_int[j] || (a <= k && k <= b) {
            k
        } else if l > u {
            0.5 * (l + u)
        } else {
            l
        };
        let s = (v - a).abs().max((b - v).abs());
        if s > tol {
            continue;
        }
        cand.push((j, v, s));
    }
    if cand.is_empty() {
        return 0;
    }
    let mut is_cand = vec![usize::MAX; n];
    for (c, &(j, _, _)) in cand.iter().enumerate() {
        is_cand[j] = c;
    }
    let mut cols: Vec<Vec<(usize, f64)>> = vec![Vec::new(); cand.len()];
    for (i, r) in rows.iter().enumerate() {
        for &(j, a) in r {
            if is_cand[j] != usize::MAX {
                cols[is_cand[j]].push((i, a));
            }
        }
    }
    let mut used = vec![0.0f64; rows.len()];
    // 等式の行の予算は、候補の列を固定して右辺へ移した後の右辺 `b − Σ a_ij v_j` でも測り、小さい方を使う。元の右辺だけで測ると、
    // 固定した列の項を移した後の行 (右辺が小さい) で前処理の伝播の許容誤差 `1e-9 (1 + max(Σ|項|, |b|))` を破れが越え、
    // 実行可能な問題を実行不能と判定していた (analysis/pregd_20261128 の fuzz_domcol の種 1399: `3 x3 + 3 x4 + 2 x6 = 5.973`
    // の x6 を 2.5e-9 ずらして固定し、右辺 3 の行の破れ 5e-9 が許容誤差 4e-9 を越えた)
    // すでに 1 点に固定された列の項も右辺へ移して測る (analysis/infeas_20261224 の「不具合 (b)」: `10 x10 + 34 x16 − 47 x18 = −205` は
    // x18 = 5 が固定済みで実際は右辺 30。−205 のまま測った予算 2.1e-7 で x16 を 5e-9 ずらして固定し (破れ 1.7e-7)、x10 が決まるもう 1 本の
    // 等式と両立しなくなって、実行可能な問題を実行不能と答えた)
    let mut moved: Vec<f64> = rows.iter().map(|r| r.iter().filter(|&&(j, _)| lo[j] == up[j]).map(|&(j, a)| a * lo[j]).sum()).collect();
    for (c, &(_, v, _)) in cand.iter().enumerate() {
        for &(i, a) in &cols[c] {
            moved[i] += a * v;
        }
    }
    let budget = |i: usize, row_lo: &[f64], row_up: &[f64]| {
        if row_lo[i] != row_up[i] {
            return tol;
        }
        // 等式の行は緩められないので、ずれは LP の行の許容 (絶対値) と行の丸めの分まで。右辺に比例させると、右辺 6.9e4 の等式に 1.4e-7 のずれが
        // 残り、ほかの行を通って広がって最適解を切った (lp_fuzz_wide の MIP の種 1615728、analysis/fixederr_20270101 の 8 節)。`ENOMOTO_T_TINY_EQ_ABS=0` で以前の動き
        let b = row_up[i].abs().min((row_up[i] - moved[i]).abs());
        if tunable!("ENOMOTO_T_TINY_EQ_ABS", 1usize, usize) == 0 { 1e-9 * (1.0 + b) } else { 1e-9 * (1.0 + b.min(1.0)) + 4.0 * f64::EPSILON * b }
    };
    let mut fixed = 0;
    for (c, &(j, v, s)) in cand.iter().enumerate() {
        if cols[c].iter().any(|&(i, a)| used[i] + a.abs() * s > budget(i, row_lo, row_up)) {
            continue;
        }
        for &(i, a) in &cols[c] {
            used[i] += a.abs() * s;
        }
        lo[j] = v;
        up[j] = v;
        fixed += 1;
    }
    // 緩める量には前処理の丸めの余裕 1e-9 (1 + |b|) を足す: 右辺 1 - 2e-9 を 1e-9 だけ緩めた 0.9999999989999999 は、整数の行の
    // 正規化 ([`normalize_integer_rows`] の `floor(b + 1e-9)`) の境目のわずかに下で 0 に丸められる (fuzz_tiny の seed 21)
    // `ENOMOTO_MIP_MEM3_TINY_MARGIN` (2026-11-04 から既定、`=0` で以前の 1e-9 (1 + |b|) に戻す): 丸めの余裕を 1e-9 (1 + min(|b|, 1)) + 4 eps |b| にする (右辺の大きい行を
    // 1e-9 |b| (右辺 5590 で 5.6e-6、許容誤差 1e-6 の数倍) 緩めない)。正規化の floor(b + 1e-9) の境目の心配は |b| ≤ 1 の行と同じに残る。
    // uccase12 では再スタートの後の前処理のプロービングがこの余裕で右辺 5000 前後の行を 5.6e-6 ずつ緩め、木の暫定解が元の問題で
    // 連続列の下限 0 を 1.1e-5 破っていた (analysis/uccase12_mem3_20261103.md)
    // 既定 (`m`、2026-11-04) は外側の求解 (再スタートを含む) だけで小さい余裕にし、サブ MIP では以前の余裕のまま (サブ MIP の解は元の問題で
    // 確かめてから使う。qiu はサブ MIP でも小さい余裕にすると系統的に遅くなった (仕組みは未確認)、
    // analysis/halve_submip_20261030.md の bench24)。`=1` でサブ MIP でも小さい余裕
    // 注意: 既定の `ENOMOTO_MIP_SUBMIP_HIGHS` (`p` を含む) ではサブ MIP の前処理にも `submip = false` が渡るので、`m` でもサブ MIP の前処理は小さい余裕になる
    // (qiu の遅れの本当の仕組みは根の解発見スレッドを止める時刻、uccase12 はサブ MIP の小さい余裕にも頼っている。analysis/qiu_margin_20261104.md)
    // `m` のサブ MIP の判定に `SUBMIP_DEPTH` も使う試作 (`ENOMOTO_MIP_QIU_MARGIN_DEPTH`) は uccase12 の下限を破るので削除した
    // (2026-11-18、analysis/qiu_margin_20261104.md・analysis/cleanup_20261118/)
    let mut small = env_def!("ENOMOTO_MIP_MEM3_TINY_MARGIN", "m").is_some_and(|v| v != "m" || !submip);
    // 調査用 (`ENOMOTO_MIP_QIU_MARGIN_SITES`、一時、analysis/qiu_margin_20261104.md): 小さい余裕を使う呼び出し元を並べる (コンマ区切り)。
    // 各項は `o:場所` (外側の求解) か `s:場所` (サブ MIP)、場所は pre0・pre1・probe・quick・restart か `*`。設定すると MEM3_TINY_MARGIN より優先する
    if let Some(v) = env_str!("ENOMOTO_MIP_QIU_MARGIN_SITES") {
        // サブ MIP かは `SUBMIP_DEPTH` でも見る (既定の `ENOMOTO_MIP_SUBMIP_HIGHS` の `p` ではサブ MIP の前処理にも `submip = false` が渡る)
        let who = if submip || heuristics::SUBMIP_DEPTH.with(|d| d.get()) > 0 { "s" } else { "o" };
        small = v.split(',').map(str::trim).any(|t| t == "*" || t == format!("{who}:{site}") || t == format!("{who}:*"));
    }
    let margin = |b: f64| if small { 1e-9 * (1.0 + b.abs().min(1.0)) + 4.0 * f64::EPSILON * b.abs() } else { 1e-9 * (1.0 + b.abs()) };
    let (mut nrel, mut wmax, mut mmax) = (0usize, 0.0f64, 0.0f64);
    for (i, &w) in used.iter().enumerate() {
        if w > 0.0 && row_lo[i] < row_up[i] {
            let (ml, mu) = (margin(row_lo[i]), margin(row_up[i]));
            nrel += 1;
            wmax = wmax.max(w);
            mmax = mmax.max(if row_up[i].is_finite() { mu } else { 0.0 }).max(if row_lo[i].is_finite() { ml } else { 0.0 });
            row_lo[i] -= w + ml;
            row_up[i] += w + mu;
        }
    }
    // 診断用 (`ENOMOTO_MIP_MEM3_DEBUG_INC`、一時): 緩めた行の数、固定でずれた分の最大、丸めの余裕の最大
    if mem3_debug_inc_on() && fixed > 0 {
        let depth = heuristics::SUBMIP_DEPTH.with(|d| d.get());
        eprintln!("MEM3_TINY: site {site} submip {submip} depth {depth}: fixed {fixed} columns; relaxed {nrel} rows, max shift {wmax:.3e}, max margin {mmax:.3e} (small margin {small})");
    }
    fixed
}

/// 係数の強化 (coefficient tightening、SCIP・HiGHS の前処理と同じ): 片側の行 `sum a_j x_j <= b` (`>=` の行は符号を
/// 反転して扱う) の最大活動量 `M` (有限のとき) について、幅 1 の整数列 `x_j` (`[l, l + 1]`) の係数を縮める。
///
/// - `a_j > 0` で `M - a_j < b` (x_j が下限なら行は常に満たされる): `δ = b - (M - a_j)` だけ `a_j` と `b` を減らす。
///   x_j が上限なら他の列への制約は変わらず、下限なら行は `M - a_j <= b - δ` で常に満たされる。
/// - `a_j < 0` で `M + a_j < b` (x_j が上限なら常に満たされる): `δ = b - (M + a_j)` だけ `a_j` を増やす (`b` はそのまま)。
///
/// どちらも整数解の集合を変えず、LP の緩和だけを締める (例: 0-1 列の `sum 21 y >= 2` は `sum 2 y >= 2`)。
/// 列の値は変えないので後処理は要らない。縮めた係数の数を返す。
fn tighten_coefficients(rows: &mut [Vec<(usize, f64)>], row_lo: &mut [f64], row_up: &mut [f64], lo: &[f64], up: &[f64], is_int: &[bool], general: bool) -> usize {
    // 対象の列: 既定は幅 1 の整数列 (0-1 型)。`ENOMOTO_MIP_COEF_TIGHTEN_GENERAL` なら両側の境界が有限な整数列すべて。
    // x_j ∈ [l, u] (整数) で a > 0 なら、x_j <= u - 1 で行が冗長 (M - a <= b) のとき d = b - (M - a) だけ縮め、
    // 右辺を d u 減らす (x_j = u では元と同じ、x_j <= u - 1 では残りの最大活動量で成り立つ)。a < 0 なら右辺を d l 増やす。
    // 幅 1 (0-1 列) はその特別な場合。一般整数まで広げる (`ENOMOTO_MIP_COEF_TIGHTEN_GENERAL`) と gt2 の前処理後の LP が
    // 13460 -> 20146.8 (HiGHS と同じ) になるが、40 問では mik-250-20-75-4 が 2 回とも遅くなり (31.7 -> 56-60 秒) 既定にはしない
    let bin_only = !general;
    let unit = |j: usize| {
        is_int[j]
            && lo[j].is_finite()
            && up[j].is_finite()
            && up[j] - lo[j] >= 1.0 - 1e-9
            && (lo[j] - lo[j].round()).abs() <= 1e-9
            && (up[j] - up[j].round()).abs() <= 1e-9
            && (!bin_only || (up[j] - lo[j] - 1.0).abs() <= 1e-9)
    };
    let mut count = 0;
    // 縮めた項の (行の中の位置, 元の係数)
    let mut old: Vec<(usize, f64)> = Vec::new();
    for i in 0..rows.len() {
        let (l, u) = (row_lo[i], row_up[i]);
        // 片側の行だけ (等式・範囲制約は両側の条件が絡むので扱わない)
        let sg = if u.is_finite() && !l.is_finite() {
            1.0
        } else if l.is_finite() && !u.is_finite() {
            -1.0
        } else {
            continue;
        };
        if !rows[i].iter().any(|&(j, _)| unit(j)) {
            continue;
        }
        // sg * row <= b
        let mut b = if sg > 0.0 { u } else { -l };
        let mut maxact = 0.0;
        let mut finite = true;
        for &(j, a) in &rows[i] {
            let a = sg * a;
            let v = if a > 0.0 { up[j] } else { lo[j] };
            if !v.is_finite() {
                finite = false;
                break;
            }
            maxact += a * v;
        }
        if !finite {
            continue;
        }
        // 代入で桁落ちした行 ([`crate::presolve::rowerr`]) は、右辺を誤差の分だけ緩めた行とみなして縮める
        let row_err = crate::presolve::rowerr::get(rows[i].iter().copied());
        b += row_err;
        // 前の段の丸めは右辺の 4 ulp とみる ([`normalize_integer_rows`] と同じ)。右辺 4.2e6 の行を 65 に縮めると、縮めた行からはその丸め (2.6e-10) が
        // 見えず、係数 10 の列の下限と係数 3.5e5 の行を通って 9e-6 の破れになり、最適解を切っていた (lp_fuzz_wide の MIP の種 1609112、
        // analysis/fixederr_20270101 の 8 節)。LP の行の許容を越えるときだけ緩める。`ENOMOTO_T_COEF_TIGHTEN_ROUND=0` で以前の動き
        let rnd = 4.0 * f64::EPSILON * b.abs();
        if rnd > crate::params::slope_intercept_dual::ROW_INFEAS_TOL && tunable!("ENOMOTO_T_COEF_TIGHTEN_ROUND", 1usize, usize) != 0 {
            b += rnd;
        }
        // 小さい誤差は右辺に足さず、書き換えた行へ引き継ぐ (縮めても辺のずれは元の誤差を越えない)
        let small_err = if row_err == 0.0 && crate::presolve::rowerr::small_any() { crate::presolve::rowerr::small(&rows[i]) } else { 0.0 };
        let tol = 1e-9 * (1.0 + b.abs()).max(maxact.abs());
        // 縮めた後の係数の大きさは `M - b` (残りの最大活動量が右辺を越える分)。これが許容誤差 (`1e-6 (1 + |b|)`) 以下の行は
        // 許容誤差の範囲で冗長なので縮めない (`ENOMOTO_MIP_COEF_TIGHTEN_TINY` で以前どおり縮める)。縮めると、許容誤差の範囲でしか
        // 成り立たない点を厳密に切る行になる: uccase12 の再スタート後の問題では、伝播の誤差の分だけ緩めた幅 1e-9 の連続列 y と
        // 0-1 列 x の行 `x + y <= 1 - 1e-9` (M - b = 2e-9) が `2e-9 x + y <= 1e-9` になり、x = 1 (最適解の値) を切っていた
        // (行の尺度をかけた LP では違反が 1e-9 でなく 0.5 になる)。根の LP が 11507.36 -> 12043.6 と最適値 11507.405 を越え、
        // 誤った最適値を返した (analysis/equiv2_bug_20261022.md)
        let red_tol = if env_str!("ENOMOTO_MIP_COEF_TIGHTEN_TINY").is_some() { 0.0 } else { 1e-6 * (1.0 + b.abs()) };
        let mut changed = false;
        let b0 = b;
        old.clear();
        for (t, e) in rows[i].iter_mut().enumerate() {
            let j = e.0;
            if !unit(j) {
                continue;
            }
            let a = sg * e.1;
            if a > 0.0 {
                let d = b - (maxact - a);
                if d > tol && d < a && d >= a - red_tol {
                    COEF_TIGHTEN_SKIPPED.with(|c| c.set(c.get() + 1));
                }
                if d > tol && d < a - red_tol {
                    old.push((t, e.1));
                    e.1 = sg * (a - d);
                    // 右辺は d u_j 減る (0-1 型なら u_j = l_j + 1)。最大活動量も x_j の上限での寄与の分 d u_j 減る
                    b -= d * up[j];
                    maxact -= d * up[j];
                    count += 1;
                    changed = true;
                }
            } else if a < 0.0 {
                let d = b - (maxact + a);
                if d > tol && d < -a && d >= -a - red_tol {
                    COEF_TIGHTEN_SKIPPED.with(|c| c.set(c.get() + 1));
                }
                if d > tol && d < -a - red_tol {
                    old.push((t, e.1));
                    e.1 = sg * (a + d);
                    // 最大活動量は x_j の下限での寄与 a l_j が (a + d) l_j になる
                    maxact += d * lo[j];
                    b += d * lo[j];
                    count += 1;
                    changed = true;
                }
            }
        }
        if changed {
            let exact = tunable!("ENOMOTO_T_COEF_TIGHTEN_EXACT", 2usize, usize);
            // 診断用 (`ENOMOTO_DEBUG_COEF_TIGHTEN`): 縮める前と後の行
            let dbg = env_str!("ENOMOTO_DEBUG_COEF_TIGHTEN").is_some();
            if dbg {
                eprintln!("COEF_TIGHTEN: old {old:?} b0 {b0:e} -> {:?} b {b:e} bounds {:?}", rows[i], rows[i].iter().map(|e| (lo[e.0], up[e.0])).collect::<Vec<_>>());
            }
            if exact != 0 {
                b = tightened_exactly(&mut rows[i], &old, sg, b0, b, lo, up, exact >= 2);
            }
            if dbg {
                eprintln!("COEF_TIGHTEN: exact {:?} b {b:e} row_err {row_err:e} small {small_err:e}", rows[i]);
            }
            if row_err > 0.0 {
                crate::presolve::rowerr::count(4);
            }
            crate::presolve::rowerr::carry_small(&rows[i], small_err);
            if sg > 0.0 {
                row_up[i] = b;
            } else {
                row_lo[i] = -b;
            }
        }
    }
    count
}

/// [`tighten_coefficients`] で縮めた行の係数と右辺の桁落ちを直す (`ENOMOTO_T_COEF_TIGHTEN_EXACT`、既定 2、0 で直さない)。`old` は縮めた項の (位置, 元の
/// 係数)、`b0`・`b` は縮める前と後の右辺 (`sg` を掛けた `<=` の向き)。直した右辺を返す。
///
/// 縮めた係数の大きさはどれも「縮める前の最大活動量 `M` − `b0`」に等しいが、`a ∓ d` で求めると元の係数の大きさの丸めが残る: 係数 -284335 を
/// -0.999999 に縮めた行に 7.6e-12 の誤差が残り、同じ行の係数 5.3e-8 の列の境界が 1.4e-4 ずれて最適解を切った (fuzz_smallcoef の種 9319038、
/// analysis/widecoef_20261224 の 68 節)。倍々精度で求め直し、ずれが行の一番小さい係数の列を 1e-9 を越えて動かすときだけ入れ替える
/// (ふつうの行の値は変えない)。
///
/// `rounding` (`ENOMOTO_T_COEF_TIGHTEN_EXACT=2`、2026-12-28 から既定、=1 で前の動き): ずれが縮めた後の行の大きさでの丸めを越えたら、いつも入れ替える。1e-9 だけで見ると、
/// 誤差 1.76e-9 だけ緩めた `x + 1139886 z >= 1` を縮めた行に係数と右辺の食い違い 1e-10 が残り、後の代入 `z = 1 - x` で係数が 1.9e-9 に縮んで
/// `x >= 0.054`、整数に切り上げて `x = 1` となり、最適解を切った (neos-3656078-kumeu の並べ替え、analysis/kumeu_cut_20261228)
#[allow(clippy::too_many_arguments)]
fn tightened_exactly(row: &mut [(usize, f64)], old: &[(usize, f64)], sg: f64, b0: f64, b: f64, lo: &[f64], up: &[f64], rounding: bool) -> f64 {
    let mut orig = old.iter().peekable();
    let mut z = solver::Dd::default().add_prod(-1.0, b0);
    for (t, &(j, v)) in row.iter().enumerate() {
        let a = sg * orig.next_if(|o| o.0 == t).map_or(v, |o| o.1);
        z = z.add_prod(a, if a > 0.0 { up[j] } else { lo[j] });
    }
    let z = z.0;
    // 右辺: `x_j` が残る側の境界 (a > 0 なら上限、a < 0 なら下限) では元の行と同じ
    let mut nb = solver::Dd::default().add_prod(1.0, b0);
    let mut diff = 0.0f64;
    for &(t, o) in old {
        let (j, v) = row[t];
        let a = sg * o;
        let (n, x) = if a > 0.0 { (z, up[j]) } else { (-z, lo[j]) };
        nb = nb.add_prod(-a, x).add_prod(n, x);
        diff += (sg * v - n).abs() * lo[j].abs().max(up[j].abs());
    }
    diff += (nb.0 - b).abs();
    let small = row.iter().filter(|e| e.1 != 0.0).fold(f64::INFINITY, |m, e| m.min(e.1.abs()));
    let mut allow = 1e-9 * small;
    if rounding {
        allow = allow.min(4.0 * f64::EPSILON * row.iter().fold(b.abs(), |m, &(j, v)| m.max(v.abs() * lo[j].abs().max(up[j].abs()).max(1.0))));
    }
    if !(diff > allow) || !(z > 0.0) {
        return b;
    }
    for &(t, o) in old {
        row[t].1 = z.copysign(o);
    }
    nb.0
}

/// `ENOMOTO_MIP_FZ2_FIX` (2026-11-22 に既定化、`=0` で切る): 前処理の整数への丸めの余裕を許容誤差 (1e-6) に揃える
/// (analysis/fuzz_tiny_worse_20261103.md、analysis/shelved_20261122)
/// 既定 (未指定) と値 `1` は全部、文字の並びならその部分だけ: `n` 整数行の正規化 ([`normalize_integer_rows`])、`m` 併合した整数列の上限
pub(crate) fn fz2_fix(c: char) -> bool {
    match env_str!("ENOMOTO_MIP_FZ2_FIX") {
        None => true,
        Some(v) => v != "0" && (v == "1" || v.contains(c)),
    }
}

/// `ENOMOTO_T_NORMROW_ABS` (既定 1、0 で以前の動き): 整数の行を割って右辺を丸める余裕を、元の行の右辺の量で見るか ([`normalize_integer_rows`])
fn normrow_abs() -> bool {
    tunable!("ENOMOTO_T_NORMROW_ABS", 1usize, usize) != 0
}

/// 整数列だけで係数が整数の片側の行を係数の最大公約数で割り、右辺を整数に丸める (`<=` は切り下げ、`>=` は切り上げ。
/// 整数解では左辺が整数なので成り立つ)。例: `2 y0 + 2 y1 >= 2` -> `y0 + y1 >= 1`。割った (または丸めた) 行の数を返す。
fn normalize_integer_rows(rows: &mut [Vec<(usize, f64)>], row_lo: &mut [f64], row_up: &mut [f64], lo: &[f64], up: &[f64], is_int: &[bool]) -> usize {
    fn gcd(a: u64, b: u64) -> u64 {
        if b == 0 { a } else { gcd(b, a % b) }
    }
    let mut count = 0;
    for i in 0..rows.len() {
        let (l, u) = (row_lo[i], row_up[i]);
        if l.is_finite() == u.is_finite() || rows[i].is_empty() {
            continue;
        }
        if !rows[i].iter().all(|&(j, a)| is_int[j] && (a - a.round()).abs() <= 1e-9 && a.abs() < 1e9) {
            continue;
        }
        let g = rows[i].iter().fold(0u64, |g, &(_, a)| gcd(g, a.round().abs() as u64)) as f64;
        if g < 1.0 {
            continue;
        }
        // `ENOMOTO_MIP_FZ2_FIX` (既定、`=0` で切る): 丸めの余裕を 1e-9 でなく整数の許容誤差 1e-6 にする。1e-9 だと右辺
        // `1 - 2e-9` が 0 に切り下がり、許容誤差の内 (違反 2e-9) で実行可能な点を厳密に切る (右辺 `1 - 1e-9` は 1 に残るので、
        // 違反 1e-9 は通し 2e-9 は切る不揃いになる。analysis/fuzz_tiny_worse_20261103.md)
        let rt = if fz2_fix('n') { 1e-6 } else { 1e-9 };
        // 係数の 1e-9 までの端数を消すと、左辺が「端数 × 列の値」だけ動く。その分も右辺の余裕に足す: 係数の強化で 1 - 2e-11 になった
        // 係数を 1 に丸めた行 `x4 - x7 <= -86149` の右辺が、x7 の下限 86149 倍の端数で -86150 に切り下がり、最適解を切っていた
        // (lp_fuzz_wide の MIP の種 1616089、analysis/fixederr_20270101 の 8 節)。範囲が無限の列は端数の分を抑えられないので割らない。`ENOMOTO_T_NORMROW_SNAP=0` で以前の動き
        let snap: f64 = if tunable!("ENOMOTO_T_NORMROW_SNAP", 1usize, usize) == 0 {
            0.0
        } else {
            rows[i].iter().filter(|e| e.1 != e.1.round()).map(|&(j, a)| (a - a.round()).abs() * lo[j].abs().max(up[j].abs())).sum()
        };
        if !snap.is_finite() {
            continue;
        }
        let row_err = crate::presolve::rowerr::get(rows[i].iter().copied()) + snap;
        // 前の段の丸めは右辺の 4 ulp とみる。右辺 64783999999 が前の段で 1 ulp (7.6e-6) 減ると 1e-6 では拾えず、1 小さい整数に切り下がって最適解を
        // 切っていた。誤差の表 ([`crate::presolve::rowerr`]) に入れない誤差の上限 `4 ε × 行の尺度` を使うと、上限 9.2e17 の列を持つ行の右辺が丸まらなくなり、
        // 終わらない問題が出る (scripts/mip_fuzz_bigbound.py)。
        // 余裕はどれも元の行の右辺の量なので、割った後では 1 / g にする: 割った後の右辺に 1e-6 を足すと、g が 1e6 を越える行 `2e6 x <= 2e6 k - 1` の
        // 右辺が k に切り上がって 1 単位の破れを許し、前処理の後の問題の「解」が元の問題で退けられて、実行可能な問題を実行不能と返していた。
        // `ENOMOTO_T_NORMROW_ABS=0` で以前の動き (割った後の 1e-6。analysis/kumeu_cut_20261228)
        let b = if u.is_finite() { u } else { l };
        let rt = if normrow_abs() { rt / g } else { rt } + (row_err + 4.0 * f64::EPSILON * b.abs()) / g;
        let (nl, nu) = if u.is_finite() { (l, (u / g + rt).floor()) } else { ((l / g - rt).ceil(), u) };
        if g > 1.0 || (u.is_finite() && nu != u) || (l.is_finite() && nl != l) {
            for e in rows[i].iter_mut() {
                e.1 = (e.1 / g).round();
            }
            row_lo[i] = nl;
            row_up[i] = nu;
            count += 1;
        }
    }
    count
}

/// 試作 `ENOMOTO_MIP_CLQUNIT` (既定は切、analysis/viagg_20261226): 文字の並びで部分を選ぶ (`1` は全部)。
/// `a` = 係数の大きさが揃った整数の行を ±1 に直す ([`unit_integer_rows`])、`b` = クリーク行に足す文字を含意の鎖の一番強いものにする
/// ([`strongest_lit`])
fn clqunit(c: char) -> bool {
    env_str!("ENOMOTO_MIP_CLQUNIT").is_some_and(|v| v == "1" || v.contains(c))
}

/// 整数列だけで係数の大きさ c が揃った片側の行を c で割り、右辺を整数に切り下げる (`Σ ±c x <= b` → `Σ ±x <= floor(b / c)`)。
/// [`normalize_integer_rows`] は係数が整数の行しか割らないので、係数の強化の後の `x/15 - y/15 <= 0` のような行が残り、
/// クリーク行の拡張 (係数 ±1 の行だけを見る) から漏れる (neos-631710 の 6156 本)。
/// 係数の強化の引き算で末尾の桁だけ違う係数が普通なので、大きさのずれは「列の範囲での左辺の誤差の和が 1e-9 以下」で見る
/// (ずれが 0 の列は範囲が無限でもよい)。右辺を切り下げるのは、次の整数の点が元の行を許容誤差を越えて破るときだけ
fn unit_integer_rows(rows: &mut [Vec<(usize, f64)>], row_lo: &mut [f64], row_up: &mut [f64], lo: &[f64], up: &[f64], is_int: &[bool]) -> usize {
    let mut count = 0;
    for i in 0..rows.len() {
        let (l, u) = (row_lo[i], row_up[i]);
        if l.is_finite() == u.is_finite() || rows[i].is_empty() || !rows[i].iter().all(|&(j, _)| is_int[j]) {
            continue;
        }
        let c = rows[i].iter().fold(0.0f64, |m, &(_, a)| m.max(a.abs()));
        if c == 0.0 || rows[i].iter().all(|&(_, a)| a.abs() == 1.0) {
            continue;
        }
        let err: f64 = rows[i]
            .iter()
            .map(|&(j, a)| {
                let d = (a.abs() / c - 1.0).abs();
                if d == 0.0 { 0.0 } else { d * lo[j].abs().max(up[j].abs()) }
            })
            .sum::<f64>()
            + crate::presolve::rowerr::get(rows[i].iter().copied()) / c;
        if !(err <= 1e-9) {
            continue;
        }
        // `<=` の向き
        let b = if u.is_finite() { u } else { -l };
        // 1e-6 は元の行の右辺の余裕なので、割る数が 1 より大きければ割る ([`normalize_integer_rows`] と同じ)
        let k = (b / c + if normrow_abs() { (1e-6 + 4.0 * f64::EPSILON * b.abs()) / c.max(1.0) } else { 1e-6 } + err).floor();
        if c * (k + 1.0 - err) - b <= 1e-6 * (1.0 + b.abs()) {
            continue;
        }
        for e in rows[i].iter_mut() {
            e.1 = e.1.signum();
        }
        if u.is_finite() {
            row_up[i] = k;
        } else {
            row_lo[i] = -k;
        }
        count += 1;
    }
    count
}

/// クリーク行に足す文字の候補 `v[k..]` (昇順、どれもそこまでの文字の全部と衝突する) の中で、`v[k]` から含意 (c が真なら d も真 =
/// c と ¬d が衝突する) をたどって着く一番強い文字の位置。`Σ x + (1 - y1) <= 1` と `Σ x + (1 - y2) <= 1` で y2 <= y1 なら、後のほうが
/// 前を含む。`y2` の行が残ると `x <= y2` の行もクリーク行に含まれずに残る (neos-631710)
fn strongest_lit(g: &clique::CliqueGraph, v: &[u32], k: usize, ext_rows: bool, work: &mut u64) -> usize {
    let mut at = k;
    let mut seen: crate::fixhash::HashSet<usize> = std::iter::once(k).collect();
    loop {
        let nb = if ext_rows { g.neighbors_rows(v[at]) } else { g.neighbors(v[at]).to_vec() };
        *work += nb.len() as u64;
        // 隣 e = ¬d なので d = e ^ 1
        // c → d なら d と衝突する文字はどれも c とも衝突するので、隣の数が最も少ない文字が鎖の先にある。1 段ずつたどらずにそこへ跳ぶ
        let deg = |t: usize| if ext_rows { g.degree_rows(v[t]) } else { g.neighbors(v[t]).len() };
        let next = nb.iter().filter_map(|&e| v[k..].binary_search(&(e ^ 1)).ok().map(|t| k + t)).filter(|t| !seen.contains(t)).min_by_key(|&t| (deg(t), t));
        match next {
            Some(t) => {
                seen.insert(t);
                at = t;
            }
            None => return at,
        }
    }
}

/// 双対の推論による連続列の境界の締め付け (FJ の問題の前処理 `ENOMOTO_MIP_FJ_P3` で使う): 費用が非負 (最小化) の連続列 x_j が、
/// x_j を増やすと楽になる行 (`<=` の向きで係数が負) では、ほかの列が最悪の値 (その行の最大活動) でも行を満たす値
/// `u* = max_i (maxact_i(j を除く) - b_i) / |a_ij|` を超える必要はない。x_j を増やすと苦しくなる向き (等式を含む) には出ない
/// ときだけ使う。u* より大きい解は x_j を u* に下げても行は破れず目的も悪くならないので、上限を `max(lb, u*)` にできる。
/// 費用が非正なら向きを逆にして下限を締める。physiciansched6-2 の罰則の列 (`100 Σx + 600 z - w <= 600` だけに出る費用 1 の w、
/// 416 本) は ENOMOTO では [0, ∞) のまま残り、HiGHS の前処理後は [0, 100〜600] になる。上限がないと Feasibility Jump が
/// 解を見つけられない (同じ問題で上限を入れるだけで 20 回中 0 回 → 19 回)。締めた境界の数を返す (1 回だけ、連鎖しない)。
/// `ENOMOTO_MIP_SUBMIP_HIGHS` (既定 `-s`、`0` か `off` で使わない (2026-10-31 より前の既定)。analysis/cand_default_20261031.md): サブ MIP の解き方を HiGHS の `HighsPrimalHeuristics::solveSubMip` に寄せる部分 `c`
/// を使うか (サブ MIP の中かどうかは呼び出し側で見る)。値が `1` (など下の文字を含まない値) なら全部、文字の並びならその部分だけ、
/// `-` で始まる文字の並びならその部分を除いた全部 (例 `-t`。`q` はまとめに入らない)。部分: `p` 前処理を親と同じにする、`c` 根のカットを親と同じだけ回す
/// (25 ラウンド・停滞 10 回・時間はサブ MIP の 5 割。部分は親と同じ `ENOMOTO_MIP_CUT_AGG` の値)、`q` サブ MIP の根のカットで集約カットの
/// 枠 (`CUT_AGG` の `q`、50 本) を使う、`s` 擬似費用の信頼の観測を 0 にする (強分岐をしない)、`g` ギャップを親と同じにする、
/// `t` 時間の上限を残り時間にする、`i` RINS の固定率が足りないときの足し方を HiGHS と同じにする、`h` サブ MIP の中でも RENS を回す、
/// `f` 双対の証明・衝突を使う (analysis/submip_20261024.md)
pub(super) fn submip_highs(c: char) -> bool {
    // `q` は文字で明示したときだけ (まとめ (`1`・`-…`) には入れない: physiciansched6-2 の根の RINS の書き出し 3 つで、`q` を足すと
    // 20 秒で解けるのが 3 つ → 1 つに減った)
    const ALL: &str = "pcqsgtihf";
    // `ENOMOTO_MIP_SUBMIP_HIGHS_TRIM`・`ENOMOTO_MIP_SUBMIP_HIGHS_RESTART` で文字を抜いたサブ MIP の中 ([`heuristics::SUBMIP_HS_DROP`])
    if heuristics::SUBMIP_HS_DROP.with(|f| f.get()) & submip_hs_bit(c) != 0 {
        return false;
    }
    match env_def!("ENOMOTO_MIP_SUBMIP_HIGHS", "-s") {
        None => false,
        Some(v) if v.starts_with('-') => c != 'q' && !v.contains(c),
        Some(v) if v.chars().any(|d| ALL.contains(d)) => v.contains(c),
        Some(_) => c != 'q',
    }
}

/// [`submip_highs`] の文字の並び (`pcqsgtihf`) での `c` の位置の印 (知らない文字は 0)。[`heuristics::SUBMIP_HS_DROP`] で使う
pub(super) fn submip_hs_bit(c: char) -> u16 {
    "pcqsgtihf".find(c).map_or(0, |i| 1 << i)
}

/// 文字の並び `v` の [`submip_hs_bit`] の和
pub(super) fn submip_hs_mask(v: &str) -> u16 {
    v.chars().fold(0, |m, c| m | submip_hs_bit(c))
}

/// [`fj_p3_problem`] を使うか (既定で使う。`ENOMOTO_MIP_NO_FJ_P3` で止める。`ENOMOTO_MIP_FJ_P3` を与えたときも使う)。
pub(super) fn fj_p3_on() -> bool {
    env_str!("ENOMOTO_MIP_FJ_P3").is_some() || env_str!("ENOMOTO_MIP_NO_FJ_P3").is_none()
}

pub(super) type FjP3 = (MipProblem, std::sync::Arc<Vec<crate::presolve::PostsolveStep>>, std::sync::Arc<Option<crate::presolve::scaling::Scaling>>);
/// [`fj_p3_problem`] の結果の控え (試作 `ENOMOTO_MIP_FJP3_CACHE`、analysis/objtarget_20261119/ の再スタートの費用): 同じ問題 (行・列・境界・費用の指紋が同じ)
/// なら前処理をかけ直さずに使う。再スタートの後の FJ のスレッドは、最初の回と同じ元の問題 (対称性の行を足す前) から FJ_P3 の問題を作り直していた
/// (nw04: 8.7 万列の前処理に 7.7〜9 秒、その間は止めの合図を見ず、主が再スタートの後の根で 4.8〜6.6 秒待った)。プロセスで 1 つだけ控え、新しい問題が来たら置き換える。
static FJP3_CACHE: std::sync::Mutex<Option<(u64, std::sync::Arc<FjP3>)>> = std::sync::Mutex::new(None);

fn fjp3_key(pc: &MipProblem) -> u64 {
    use std::hash::{Hash, Hasher};
    let mut h = std::collections::hash_map::DefaultHasher::new();
    (pc.n, pc.m).hash(&mut h);
    for j in 0..pc.n {
        pc.col_lo[j].to_bits().hash(&mut h);
        pc.col_up[j].to_bits().hash(&mut h);
        pc.cost[j].to_bits().hash(&mut h);
        pc.is_int[j].hash(&mut h);
    }
    for i in 0..pc.m {
        pc.row_lo[i].to_bits().hash(&mut h);
        pc.row_up[i].to_bits().hash(&mut h);
        for &(j, a) in &pc.rows[i] {
            j.hash(&mut h);
            a.to_bits().hash(&mut h);
        }
    }
    h.finish()
}

/// Feasibility Jump だけに渡す問題 (`ENOMOTO_MIP_FJ_P3`、既定で使う ([`fj_p3_on`])): 本体の前処理後の問題 `pc` に、このスレッドだけ
/// 不等式行の列シングルトンと目的を定める連続列の消去 (削除した試作 `ENOMOTO_MIP_INEQ_SINGLETON`・`_CS_OBJ_PIVOT` と同じ処理) を有効にした前処理をもう一度かけ、双対の推論で連続列の境界を締める
/// ([`dual_bound_tightening`])。本体の問題は変えない。前処理は列の番号を保つので、FJ の解は `postsolve` を逆順に当てて尺度を
/// 戻せば `pc` の空間の解になる ([`fj_p3_solution`])。physiciansched6-2 では FJ が解を見つけるのにこの 3 つと FJ の LP 修復の
/// 4 つが全部要る (1 つでも外すと 20 秒で解なし) が、p5s として本体の前処理に入れると beasleyC3・uccase12 で証明が遅れる
pub(super) fn fj_p3_problem(pc: &MipProblem) -> Option<FjP3> {
    let cache = env_str!("ENOMOTO_MIP_FJP3_CACHE").is_some();
    let key = if cache { fjp3_key(pc) } else { 0 };
    if cache {
        if let Some((k, v)) = FJP3_CACHE.lock().ok().and_then(|c| c.clone()) {
            if k == key {
                if env_str!("ENOMOTO_MIP_LOG").is_some() {
                    eprintln!("MIP: FJ problem (FJ_P3): reused the cached presolve (ENOMOTO_MIP_FJP3_CACHE)");
                }
                return Some((v.0.clone(), v.1.clone(), v.2.clone()));
            }
        }
    }
    let r = fj_p3_problem_inner(pc).map(|(q, post, sc)| (q, std::sync::Arc::new(post), std::sync::Arc::new(sc)));
    // 止めの合図・期限で途中で終わった前処理は控えない (同じ問題でも結果が変わりうる)
    if cache && !presolve_stop() {
        if let (Some(v), Ok(mut c)) = (r.as_ref(), FJP3_CACHE.lock()) {
            *c = Some((key, std::sync::Arc::new((v.0.clone(), v.1.clone(), v.2.clone()))));
        }
    }
    r
}

fn fj_p3_problem_inner(pc: &MipProblem) -> Option<(MipProblem, Vec<crate::presolve::PostsolveStep>, Option<crate::presolve::scaling::Scaling>)> {
    let t0 = std::time::Instant::now();
    // 診断: `ENOMOTO_MIP_FJ_DEBUG` と `ENOMOTO_MIP_DEBUG_PRETIME` があれば、FJ_P3 の前処理の段ごとの秒も出す (FJ のスレッドの表)
    let pt = env_str!("ENOMOTO_MIP_FJ_DEBUG").is_some() && pretime::env_on();
    if pt {
        pretime::start();
        eprint!("MIP:   FJ_P3 ");
    }
    crate::set_fj_p3_force(true);
    let r = presolve_mip(pc, false, false, None);
    crate::set_fj_p3_force(false);
    if pt {
        pretime::report(pc.m, pc.n, pc.nnz, 0);
    }
    let (mut prob, post, sc) = match r {
        Some(Presolved::Reduced { prob, postsolve, scaling }) if prob.n == pc.n => (prob, postsolve, Some(scaling)),
        Some(Presolved::Reduced { .. }) | Some(Presolved::Infeasible) => return None,
        None => (pc.clone(), Vec::new(), None),
    };
    let k = dual_bound_tightening(&mut prob);
    if env_str!("ENOMOTO_MIP_FJ_SP_BOUNDS").is_some() {
        let ks = localmip::sp_implied_bounds(&mut prob);
        eprintln!("MIP: FJ problem: {ks} column bounds tightened by set-partitioning rows (FJ_SP_BOUNDS)");
    }
    if env_str!("ENOMOTO_MIP_LOG").is_some() {
        eprintln!("MIP: FJ problem (FJ_P3): rows {} -> {}, free columns {} -> {}, {k} continuous bounds tightened ({:.2}s{})", pc.m, prob.m, (0..pc.n).filter(|&j| pc.col_lo[j] < pc.col_up[j]).count(), (0..prob.n).filter(|&j| prob.col_lo[j] < prob.col_up[j]).count(), t0.elapsed().as_secs_f64(), if presolve_stop() { ", past the deadline" } else { "" });
    }
    Some((prob, post, sc))
}

/// [`fj_p3_problem`] の問題での解 `x` を元の問題 `pc` の空間に戻す。
pub(super) fn fj_p3_solution(x: Vec<f64>, post: &[crate::presolve::PostsolveStep], sc: &Option<crate::presolve::scaling::Scaling>) -> Vec<f64> {
    let mut x = x;
    for step in post.iter().rev() {
        step.apply(&mut x);
    }
    match sc {
        Some(sc) => crate::presolve::scaling::unscale_x(sc, &x),
        None => x,
    }
}

/// 双対の推論による境界の締め付け (`ENOMOTO_MIP_DUAL_BOUND2`、試作。HiGHS の前処理が gt2 の整数列の上限を 9 -> 4 にする縮約):
/// 費用が `c_j >= 0` の列 x_j の上限は、x_j を増やすと楽になる行 (の向き) をすべて、ほかの列の最悪の値でも満たす x_j の値
/// `need` まで下げてよい (x_j > need の解は x_j = need にしても、楽になる行は満たしたまま、苦しくなる行は楽になり、目的は
/// 悪くならない)。下限も向きを逆にして同じ。整数列は `need` を切り上げる。[`dual_bound_tightening`] は苦しくなる行が
/// 1 本でもあるとやめるが、その条件は要らない。締めた境界は次の列の最悪の活動に使う (順に、それまでに締めた問題で正しい)。
/// 締めた境界の数を返す。
#[allow(clippy::too_many_arguments)]
fn dual_bound_tightening2(rows: &[Vec<(usize, f64)>], row_lo: &[f64], row_up: &[f64], cols: &[Vec<(usize, f64)>], cost: &[f64], is_int: &[bool], col_lo: &mut [f64], col_up: &mut [f64]) -> usize {
    let m = rows.len();
    let (mut mn, mut mx) = (vec![0.0f64; m], vec![0.0f64; m]);
    let (mut mn_inf, mut mx_inf) = (vec![0u32; m], vec![0u32; m]);
    let contrib = |a: f64, l: f64, u: f64| if a > 0.0 { (a * l, a * u) } else { (a * u, a * l) };
    for (i, r) in rows.iter().enumerate() {
        for &(j, a) in r {
            let (lo_c, up_c) = contrib(a, col_lo[j], col_up[j]);
            if domain::act_fin(lo_c) { mn[i] += lo_c } else { mn_inf[i] += 1 }
            if domain::act_fin(up_c) { mx[i] += up_c } else { mx_inf[i] += 1 }
        }
    }
    let mut count = 0;
    for j in 0..cols.len() {
        if col_lo[j] >= col_up[j] || cols[j].is_empty() {
            continue;
        }
        for d in [1.0f64, -1.0] {
            if d * cost[j] < 0.0 {
                continue;
            }
            // y = d x_j。cur は y の上限、other は y の下限
            let cur = if d > 0.0 { col_up[j] } else { -col_lo[j] };
            let other = if d > 0.0 { col_lo[j] } else { -col_up[j] };
            if !other.is_finite() {
                continue;
            }
            let mut need = other;
            let mut ok = true;
            'rows: for &(i, a) in &cols[j] {
                for (side, b) in [(1.0f64, row_up[i]), (-1.0, -row_lo[i])] {
                    // side 向きの行: side * row <= b。y の係数 c。c > 0 の向きは y を減らすと楽になるので見なくてよい
                    let c = side * d * a;
                    if !b.is_finite() || c >= 0.0 {
                        continue;
                    }
                    // y を増やすと楽になる向き: c y <= b - (ほかの列の活動)。ほかの列の最悪 = side 向きの最大活動
                    let (act, inf) = if side > 0.0 { (mx[i], mx_inf[i]) } else { (-mn[i], mn_inf[i]) };
                    let ax = side * a;
                    let own = if ax > 0.0 { ax * col_up[j] } else { ax * col_lo[j] };
                    let own_inf = !domain::act_fin(own);
                    if inf - own_inf as u32 > 0 {
                        ok = false;
                        break 'rows;
                    }
                    let rest = if own_inf { act } else { act - own };
                    need = need.max((rest - b) / (-c));
                }
            }
            if !ok || !need.is_finite() {
                continue;
            }
            let nb = if is_int[j] { (need - 1e-9 * (1.0 + need.abs())).ceil().max(other) } else { need + 1e-9 * (1.0 + need.abs()) };
            if nb < cur - 1e-6 * (1.0 + cur.abs().min(1e9)) {
                // 行の活動を新しい境界で更新する
                let (ol, ou) = (col_lo[j], col_up[j]);
                if d > 0.0 { col_up[j] = nb } else { col_lo[j] = -nb }
                for &(i, a) in &cols[j] {
                    let (l0, u0) = contrib(a, ol, ou);
                    let (l1, u1) = contrib(a, col_lo[j], col_up[j]);
                    if domain::act_fin(l0) { mn[i] -= l0 } else { mn_inf[i] -= 1 }
                    if domain::act_fin(u0) { mx[i] -= u0 } else { mx_inf[i] -= 1 }
                    if domain::act_fin(l1) { mn[i] += l1 } else { mn_inf[i] += 1 }
                    if domain::act_fin(u1) { mx[i] += u1 } else { mx_inf[i] += 1 }
                }
                count += 1;
            }
        }
    }
    count
}

fn dual_bound_tightening(prob: &mut MipProblem) -> usize {
    let m = prob.rows.len();
    let (mut mn, mut mx) = (vec![0.0f64; m], vec![0.0f64; m]);
    let (mut mn_inf, mut mx_inf) = (vec![0u32; m], vec![0u32; m]);
    for (i, r) in prob.rows.iter().enumerate() {
        for &(j, a) in r {
            let (l, u) = (prob.col_lo[j], prob.col_up[j]);
            let (lo_c, up_c) = if a > 0.0 { (a * l, a * u) } else { (a * u, a * l) };
            if domain::act_fin(lo_c) { mn[i] += lo_c } else { mn_inf[i] += 1 }
            if domain::act_fin(up_c) { mx[i] += up_c } else { mx_inf[i] += 1 }
        }
    }
    let mut count = 0;
    let cols = prob.cols.clone();
    for j in 0..prob.n {
        if prob.is_int[j] || prob.col_lo[j] == prob.col_up[j] || cols[j].is_empty() {
            continue;
        }
        // d = +1: 上限を締める (費用 >= 0)、d = -1: 下限を締める (費用 <= 0)。費用 0 は両方を試す
        for d in [1.0f64, -1.0] {
            if d * prob.cost[j] < 0.0 {
                continue;
            }
            let cur = if d > 0.0 { prob.col_up[j] } else { -prob.col_lo[j] };
            let other = if d > 0.0 { prob.col_lo[j] } else { -prob.col_up[j] };
            if !other.is_finite() {
                continue;
            }
            // y = d x_j を増やすと楽になる行だけか。楽になる行ごとに必要な y の値の最大
            let mut need = other;
            let mut ok = true;
            for &(i, a) in &cols[j] {
                let ay = d * a; // y の係数
                for (side, b) in [(1.0f64, prob.row_up[i]), (-1.0, -prob.row_lo[i])] {
                    if !b.is_finite() {
                        continue;
                    }
                    // side 向きの行: side * row <= b。y の係数 side * ay
                    let c = side * ay;
                    if c > 0.0 {
                        ok = false; // y を増やすと苦しくなる向きがある
                        break;
                    }
                    // 楽になる向き: c y <= b - (ほかの列の活動)。ほかの列の最悪 = side 向きの最大活動
                    let (act, inf) = if side > 0.0 { (mx[i], mx_inf[i]) } else { (-mn[i], mn_inf[i]) };
                    let own = {
                        let ax = side * a;
                        if ax > 0.0 { ax * prob.col_up[j] } else { ax * prob.col_lo[j] }
                    };
                    let own_inf = !domain::act_fin(own);
                    if inf - own_inf as u32 > 0 {
                        ok = false;
                        break;
                    }
                    let rest = if own_inf { act } else { act - own };
                    // c y <= b - rest かつ c < 0: y >= (rest - b) / |c|
                    need = need.max((rest - b) / (-c));
                }
                if !ok {
                    break;
                }
            }
            if !ok || !need.is_finite() {
                continue;
            }
            // 少し余裕を持たせる (丸め誤差で最適解を落とさない)
            let nb = need + 1e-9 * (1.0 + need.abs());
            if nb < cur - 1e-6 * (1.0 + cur.abs().min(1e9)) {
                if d > 0.0 {
                    prob.col_up[j] = nb;
                } else {
                    prob.col_lo[j] = -nb;
                }
                count += 1;
            }
        }
    }
    count
}

/// 支配される 0-1 列の固定 (`ENOMOTO_MIP_DOMCOL`、2026-11-18 から既定 (`=0` で止める)。HiGHS の前処理の "dominated columns"、Gamrath ら 2015):
/// 0-1 列の文字 (`y = x` か `y = 1 - x`) で考える。文字 y_j・y_k で、費用が `c(y_j) <= c(y_k)`、すべての行で y_j の係数が y_k の
/// 係数より行を破りにくい (上限のある向きで `a_ij <= a_ik`、下限のある向きで `a_ij >= a_ik`、等式は等しい) とき、y_j は y_k を
/// 支配する: y_k = 1 の解から y_k を 0 に、y_j を 1 増やすと、行はどれも破れず目的も悪くならない。よって
/// - y_j と y_k が衝突する (同時に 1 にならない。衝突グラフの辺) なら y_k = 0 の最適解がある
/// - y_j の上限 1 が行から導ける (ほかの列の境界と 1 本の行で `y_j <= 1` が出る。増やしても境界を越えない) なら y_k = 0
/// のどちらかで y_k を 0 に固定する。候補は、衝突グラフの y_j の隣と、(上限が導けるとき) y_j の最も短い行の列。
/// 固定した列を含む組は使わない (固定は順に、それまでの固定をした問題で正しい。支配と「導ける」は境界を締めても崩れない)。
/// 調べる組は `ENOMOTO_T_MIP_DOMCOL_MAX_PAIRS` まで (既定 100 万)。固定 (列, 値) を返す。
/// 診断 `ENOMOTO_MIP_DIAG_COSTSHIFT` (analysis/slowm_20261119 §14): 等式の行 `A_E x = b_E` で費用をずらした `c' = c − λᵀA_E` (実行可能な点では
/// 目的が定数 `λᵀb_E` だけ違うだけ) で [`dominated_binary_fixings_with`] を数える。λ は (r) 根の LP の双対値の等式の分と、(l) LP
/// `min Σ_{j: 0-1 列で等式に出る} max(0, −c'_j)` の解。元の費用の固定の数 `base` と並べて 1 行で出す。
fn diag_costshift(prob: &MipProblem, base: usize) {
    use crate::simplex::mip_lp::TwoStageLp;
    use lp::{LpStatus, SolveLimits};
    let t0 = std::time::Instant::now();
    let n = prob.n;
    let eq: Vec<bool> = (0..prob.m).map(|i| prob.row_lo[i] == prob.row_up[i] && prob.row_lo[i].is_finite()).collect();
    let neq = eq.iter().filter(|&&e| e).count();
    let binary = |j: usize| prob.is_int[j] && prob.col_lo[j] == 0.0 && prob.col_up[j] == 1.0;
    let in_eq: Vec<bool> = (0..n).map(|j| prob.cols[j].iter().any(|&(i, _)| eq[i])).collect();
    let jset: Vec<usize> = (0..n).filter(|&j| binary(j) && in_eq[j]).collect();
    let nfree = (0..n).filter(|&j| prob.col_lo[j] < prob.col_up[j]).count();
    let shifted = |lam: &[f64]| -> Vec<f64> { (0..n).map(|j| prob.cost[j] - prob.cols[j].iter().filter(|&&(i, _)| eq[i]).map(|&(i, a)| lam[i] * a).sum::<f64>()).collect() };
    let count = |c: &[f64]| -> (usize, usize) {
        let mut q = prob.clone();
        q.cost = c.to_vec();
        let neg = jset.iter().filter(|&&j| c[j] < -1e-9).count();
        (dominated_binary_fixings_with(&q, env_def!("ENOMOTO_MIP_DOMCOL_PRED", "1").is_some()).len(), neg)
    };
    let neg0 = jset.iter().filter(|&&j| prob.cost[j] < -1e-9).count();
    // (r) 根の LP の双対値
    let deadline = Some(std::time::Instant::now() + std::time::Duration::from_secs(60));
    let t1 = std::time::Instant::now();
    let mut lp = TwoStageLp::new_arc(&prob.col_lo, &prob.col_up, &prob.cost, prob.rows.arc(), &prob.row_lo, &prob.row_up);
    let st_r = lp.solve(&SolveLimits { deadline, ..Default::default() });
    let it_r = lp.total_iterations();
    let (fix_r, neg_r) = if st_r == LpStatus::Optimal {
        let y = lp.row_duals();
        let lam: Vec<f64> = (0..prob.m).map(|i| if eq[i] { y[i] } else { 0.0 }).collect();
        count(&shifted(&lam))
    } else {
        (usize::MAX, usize::MAX)
    };
    let secs_r = t1.elapsed().as_secs_f64();
    // (l) λ を LP で選ぶ: 変数 λ_i (等式 i、自由) と t_j ≥ 0 (j ∈ jset)、行 t_j − Σ_i a_ij λ_i ≥ −c_j、min Σ t_j
    let t2 = std::time::Instant::now();
    let eqi: Vec<usize> = (0..prob.m).filter(|&i| eq[i]).collect();
    let mut pos = vec![usize::MAX; prob.m];
    for (k, &i) in eqi.iter().enumerate() {
        pos[i] = k;
    }
    let ne = eqi.len();
    let nv = ne + jset.len();
    let mut lo = vec![f64::NEG_INFINITY; nv];
    let up = vec![f64::INFINITY; nv];
    let mut cc = vec![0.0; nv];
    for t in 0..jset.len() {
        lo[ne + t] = 0.0;
        cc[ne + t] = 1.0;
    }
    let mut rows = Vec::with_capacity(jset.len());
    let (mut rlo, mut rup) = (Vec::with_capacity(jset.len()), Vec::with_capacity(jset.len()));
    for (t, &j) in jset.iter().enumerate() {
        let mut r: Vec<(usize, f64)> = prob.cols[j].iter().filter(|&&(i, _)| eq[i]).map(|&(i, a)| (pos[i], -a)).collect();
        r.push((ne + t, 1.0));
        r.sort_unstable_by_key(|e| e.0);
        rows.push(r);
        rlo.push(-prob.cost[j]);
        rup.push(f64::INFINITY);
    }
    let (mut fix_l, mut neg_l, mut it_l, mut st_l) = (usize::MAX, usize::MAX, 0usize, LpStatus::Optimal);
    if ne > 0 && !jset.is_empty() {
        let mut lp2 = TwoStageLp::new(&lo, &up, &cc, &rows, &rlo, &rup);
        st_l = lp2.solve(&SolveLimits { deadline: Some(std::time::Instant::now() + std::time::Duration::from_secs(60)), ..Default::default() });
        it_l = lp2.total_iterations() as usize;
        if st_l == LpStatus::Optimal {
            let v = lp2.col_values();
            let mut lam = vec![0.0; prob.m];
            for (k, &i) in eqi.iter().enumerate() {
                lam[i] = v[k];
            }
            (fix_l, neg_l) = count(&shifted(&lam));
        }
    }
    let secs_l = t2.elapsed().as_secs_f64();
    eprintln!(
        "COSTSHIFT {{\"n\":{n},\"free\":{nfree},\"m\":{},\"eq\":{neq},\"bin_in_eq\":{},\"base\":{base},\"neg0\":{neg0},\"root\":{{\"st\":\"{st_r:?}\",\"iters\":{it_r},\"fix\":{},\"neg\":{},\"secs\":{secs_r:.3}}},\"lam\":{{\"st\":\"{st_l:?}\",\"iters\":{it_l},\"fix\":{},\"neg\":{},\"secs\":{secs_l:.3}}},\"secs\":{:.3}}}",
        prob.m, jset.len(), fix_r as i64, neg_r as i64, fix_l as i64, neg_l as i64, t0.elapsed().as_secs_f64()
    );
}

/// 試作 `ENOMOTO_MIP_DOMCOL_ALL` (既定では使わない。analysis/cpsatpre_20261202 5 節): 支配される 0-1 列の固定を、固定が自由な列の
/// `ENOMOTO_T_MIP_DOMCOL_MIN_FRAC` (0.1) に満たなくても捨てずに使う (CP-SAT の DetectDominanceRelations は閾値なしで固定する)。
/// `r` (`1` も同じ) は固定が 1 本でもあればかけ直す、
/// `f` はかけ直さずに境界だけ固定する (手間は見つける仕事だけ)。
pub(crate) fn domcol_all() -> Option<char> {
    match env_str!("ENOMOTO_MIP_DOMCOL_ALL") {
        None => None,
        Some(v) if v == "0" || v == "off" => None,
        Some(v) if v.contains('f') => Some('f'),
        Some(_) => Some('r'),
    }
}

/// 試作 `ENOMOTO_MIP_DOMCOL_ALL` の `n` (analysis/cpsatpre_20261202 の 7 節): 支配の固定から、今の問題で検出した MCF の網の流量の列を外す。
/// 流量の列を 0 に固定すると、品種の節点の行が前処理で消え (行が 0 = 0 になる、または残った 2 列の代入でまとまる)、網の検出が食い違うか、
/// 弱い網になる (nu25-pr12 で根の mcf の伸びが 462 → 287・0)。固定の数の割合の閾値の代わりに、固定で失う構造があるかで決める
fn domcol_net_filter(prob: &MipProblem, fix: &mut Vec<(usize, f64)>, verbose: bool) {
    if fix.is_empty() || !env_str!("ENOMOTO_MIP_DOMCOL_ALL").is_some_and(|v| v.contains('n')) {
        return;
    }
    let (nets, _) = mcf::extract(prob);
    if nets.is_empty() {
        return;
    }
    let mut flow = vec![false; prob.n];
    for g in &nets {
        for c in g.flow_cols() {
            flow[c] = true;
        }
    }
    let before = fix.len();
    fix.retain(|&(j, _)| !flow[j]);
    if verbose {
        eprintln!("MIP: presolve: DOMCOL_ALL n kept {} of {before} dominated binary fixings off the MCF flow columns", fix.len());
    }
}

fn dominated_binary_fixings(prob: &MipProblem) -> Vec<(usize, f64)> {
    // `ENOMOTO_MIP_PREGD` の `p` (既定で使う) ([`identical_col_fixings`]): 同じ列で費用の違う列を先に固定し、固定した問題で 0-1 列の支配を調べる
    if pregd('p') {
        let ident = identical_col_fixings(prob);
        if !ident.is_empty() {
            let pred = env_def!("ENOMOTO_MIP_DOMCOL_PRED", "1").is_some();
            // `ENOMOTO_MIP_EFFFIX` の `d`: 問題を丸ごと写さず、境界だけを写して固定を入れる
            let old = || {
                let mut q = prob.clone();
                for &(j, v) in &ident {
                    q.col_lo[j] = v;
                    q.col_up[j] = v;
                }
                dominated_binary_fixings_with(&q, pred)
            };
            let rest = if efffix('d') {
                let (mut lo, mut up) = (prob.col_lo.clone(), prob.col_up.clone());
                for &(j, v) in &ident {
                    lo[j] = v;
                    up[j] = v;
                }
                let r = dominated_binary_fixings_b(prob, &lo, &up, pred);
                if efffix_check() {
                    let o = efffix_old(old);
                    efffix_report('d', o == r, &|| format!("dominated binary fixings {} vs {}", o.len(), r.len()));
                }
                r
            } else {
                old()
            };
            let mut out = ident;
            out.extend(rest);
            return out;
        }
    }
    let pred = env_def!("ENOMOTO_MIP_DOMCOL_PRED", "1").is_some();
    let r = dominated_binary_fixings_with(prob, pred);
    if efffix('d') && efffix_check() {
        let o = efffix_old(|| dominated_binary_fixings_with(prob, pred));
        efffix_report('d', o == r, &|| format!("dominated binary fixings {} vs {}", o.len(), r.len()));
    }
    r
}

/// `ENOMOTO_MIP_PREGD` (analysis/pregd_20261128) の形の文字 `c` が入っているか。既定は `pg` (2026-11-28 に既定にした。P で 1 スレッド 0.988・
/// 4 スレッド 0.989、nw04 0.45〜0.53、seymour1 335 -> 167 秒、supportcase7 349 -> 235 秒)。`0`・`off` で使わない (前の形)。値を与えると既定を置き換える
/// `e` (早く戻るときに同値な組を代入する。2026-12-28 に既定に足した、analysis/pregdtime_20261227) を外した前の既定は `pg`。
/// `d` は `e` の代わりに代入のかけ直しの中でまたプロービングする形 (試作、既定オフ)
fn pregd(c: char) -> bool {
    env_def!("ENOMOTO_MIP_PREGD", "pge").is_some_and(|v| v.contains(c))
}

/// `ENOMOTO_MIP_PREGD` の `p` (analysis/pregd_20261128): 係数が全く同じ列 (同じ型) の組で、費用の安い列 x_j が高い列 x_k を支配する
/// (HiGHS の dominatedColumns の、等式の行では係数が等しくなければならない場合。nw04 は 87482 列のうち 41292 列がこれで、HiGHS は 36777 列を固定する)。
/// x_k を下限から δ 上げた解は、x_k を下限に戻して x_j を δ 上げても行の活動は同じで、目的は (c_k − c_j) δ ≥ 0 だけ良くなる。x_j を上げられるのは
/// (a) x_j の上限が無いとき、か (b) 両方 0-1 で同時に 1 にできない (同じ列なので、ある行で 2 本とも 1 にすると最小活動でも破れる) とき。
/// どちらかなら x_k を下限に固定する (同じ組の固定はみな x_j に移せる: (a) は上限が無く、(b) は組の中で 1 になれるのは 1 本だけ)。
/// x_j は固定しない。返り値は (列, 値)。
fn identical_col_fixings(prob: &MipProblem) -> Vec<(usize, f64)> {
    let n = prob.n;
    let m = prob.rows.len();
    // 行の最小・最大活動 (無限の項の数つき)
    let (mut mn, mut mx) = (vec![0.0f64; m], vec![0.0f64; m]);
    let (mut mn_inf, mut mx_inf) = (vec![0u32; m], vec![0u32; m]);
    for (i, r) in prob.rows.iter().enumerate() {
        for &(j, a) in r {
            let (l, u) = (prob.col_lo[j], prob.col_up[j]);
            let (lo_c, up_c) = if a > 0.0 { (a * l, a * u) } else { (a * u, a * l) };
            if domain::act_fin(lo_c) { mn[i] += lo_c } else { mn_inf[i] += 1 }
            if domain::act_fin(up_c) { mx[i] += up_c } else { mx_inf[i] += 1 }
        }
    }
    let binary = |j: usize| prob.is_int[j] && prob.col_lo[j] == 0.0 && prob.col_up[j] == 1.0;
    let mut groups: crate::fixhash::HashMap<(bool, Vec<(usize, u64)>), Vec<usize>> = crate::fixhash::HashMap::default();
    for j in 0..n {
        if prob.col_lo[j] >= prob.col_up[j] || prob.cols[j].is_empty() {
            continue;
        }
        let mut key: Vec<(usize, u64)> = prob.cols[j].iter().map(|&(i, a)| (i, (a + 0.0).to_bits())).collect();
        key.sort_unstable();
        groups.entry((prob.is_int[j], key)).or_default().push(j);
    }
    let mut out = Vec::new();
    for mut g in groups.into_values() {
        if g.len() < 2 {
            continue;
        }
        g.sort_by(|&a, &b| prob.cost[a].total_cmp(&prob.cost[b]).then(a.cmp(&b)));
        let j = g[0];
        // (b): 組の 0-1 列のどれか 2 本を 1 にすると破れる行があるか (組の列は 0-1 で下限 0 なので、最小活動に組の列は入っていない)
        let conflict = g.iter().all(|&k| binary(k))
            && prob.cols[j].iter().any(|&(i, a)| {
                let tol = 1e-9 * (1.0 + prob.row_up[i].abs().min(1e12).max(prob.row_lo[i].abs().min(1e12))) + crate::presolve::rowerr::logic(&prob.rows[i]);
                (a > 0.0 && prob.row_up[i].is_finite() && mn_inf[i] == 0 && mn[i] + 2.0 * a > prob.row_up[i] + tol)
                    || (a < 0.0 && prob.row_lo[i].is_finite() && mx_inf[i] == 0 && mx[i] + 2.0 * a < prob.row_lo[i] - tol)
            });
        let up_free = prob.col_up[j] == f64::INFINITY;
        if !conflict && !up_free {
            continue;
        }
        for &k in &g[1..] {
            if prob.col_lo[k].is_finite() {
                out.push((k, prob.col_lo[k]));
            }
        }
    }
    out
}

/// [`dominated_binary_fixings`] の本体。`pred` は `ENOMOTO_MIP_DOMCOL_PRED` (予測の境界の (c) も使う)。
fn dominated_binary_fixings_with(prob: &MipProblem, pred: bool) -> Vec<(usize, f64)> {
    dominated_binary_fixings_b(prob, &prob.col_lo, &prob.col_up, pred)
}

/// 支配された 0-1 列の固定 ([`dominated_binary_fixings_b`] の `worst_case_ok`) で、最悪の場合の活動が行の右辺 `rhs` を越えてよい量
/// (HIGHSFIX、analysis/highsfix_20261211)。絶対の 1e-9 と、活動の計算の丸め誤差 `4 ε (|rhs| + |活動|)` だけ。従来の `1e-9 (1 + |rhs|)` は
/// 右辺 2e9 の行で 2 単位のはみ出しを通し、x4 = 0 の固定で最適解を切った (fuzz_smallcoef 種 340: −1019 → −1015)。
/// DUALEQ のはみ出しの許容 (`ENOMOTO_T_DUALEQ_ABS`) と同じ形。`ENOMOTO_T_DOMCOL_WORST_ABS=0` で従来の判定
fn domcol_worst_tol(rhs: f64, act: f64) -> f64 {
    if tunable!("ENOMOTO_T_DOMCOL_WORST_ABS", 1usize, usize) == 0 {
        return 1e-9 * (1.0 + rhs.abs());
    }
    if tunable!("ENOMOTO_T_DOMCOL_COEF_ABS", 1usize, usize) != 0 {
        // 行を 1e9 で割った後は絶対の 1e-9 が 1 単位に当たるので、丸めの分だけにする
        return 16.0 * f64::EPSILON * (rhs.abs() + act);
    }
    1e-9 + 4.0 * f64::EPSILON * (rhs.abs() + act)
}

/// [`dominated_binary_fixings_with`] の本体で、列の境界を `clo`・`cup` で与えるもの (`ENOMOTO_MIP_EFFFIX` の `d`: 同じ列の固定を入れた問題を
/// 丸ごと写さず、境界だけを写して渡す)
fn dominated_binary_fixings_b(prob: &MipProblem, clo: &[f64], cup: &[f64], pred: bool) -> Vec<(usize, f64)> {
    let n = prob.n;
    let binary: Vec<bool> = (0..n).map(|j| prob.is_int[j] && clo[j] == 0.0 && cup[j] == 1.0).collect();
    // `ENOMOTO_MIP_PREGD` の `g` (既定で使う) (analysis/pregd_20261128): 0-1 列に限らず、両側に有限の境界を持つ列 (一般の整数・連続) も調べる。
    // 文字は y = x − l (s = +1) か y = u − x (s = −1) で、幅は w = u − l。支配の補題 (y_j が y_k を支配すれば、y_j = w_j か y_k = 0 の
    // 最適解がある: y_k を下げた分を y_j に移す) は、移す量が y_j の型に合う限り型によらない。整数の y_j が連続の y_k を支配することは
    // 使わない (HiGHS の dominatedColumns と同じ)。衝突グラフ (候補 (a)) は 0-1 列だけ。
    let gen = pregd('g');
    // 係数の比べの許容は丸めの分 (16 ε × 係数) だけにする (`ENOMOTO_T_DOMCOL_COEF_ABS`、0 で従来の 1e-9 (1 + 係数))。1e-9 だと係数 1e9 と 1e9 + 1 を
    // (行を 1e9 で割った後なら 1 と 1 + 1e-9 を) 同じとみなし、支配されない列を固定して最適解を切る (scripts/mip_fuzz_wideint.py、
    // analysis/kumeu_cut_20261228)
    let coefabs = tunable!("ENOMOTO_T_DOMCOL_COEF_ABS", 1usize, usize) != 0;
    // `ENOMOTO_MIP_HUGEACT` ([`domain::act_fin`]): 絶対値が 1e15 を越える境界は無限と同じに見る (9.2e17 のような巨大な有限の境界の列は調べない)
    let elig: Vec<bool> = (0..n).map(|j| binary[j] || (gen && clo[j] < cup[j] && domain::act_fin(clo[j]) && domain::act_fin(cup[j]))).collect();
    // 文字 (j, s) が 0 (top = false) か w (top = true) のときの x の値
    let x_at = |j: usize, s: f64, top: bool| if (s > 0.0) == top { cup[j] } else { clo[j] };
    // 前処理の期限・止めの合図を見る (作る途中・各ループの列ごと)。止めたら固定なし (変化なし)。analysis/hybrid_20261202 35 節
    let Some(g) = clique::CliqueGraph::build_with_stop(n, &prob.rows, &prob.row_lo, &prob.row_up, &binary, clo, cup, &prob.conflict_edges, &presolve_stop) else {
        return Vec::new();
    };
    let max_pairs = tunable!("ENOMOTO_T_MIP_DOMCOL_MAX_PAIRS", 1_000_000usize, usize);
    // `ENOMOTO_MIP_EFFFIX` の `d`: 列が行の番号の順に並んでいれば (`from_rows` で作った列はそう) 写さずに借りる (並べた結果は同じ)
    let cols_sorted = efffix('d') && prob.cols.iter().all(|c| c.windows(2).all(|w| w[0].0 <= w[1].0));
    let cols_own: Vec<Vec<(usize, f64)>> = if cols_sorted {
        Vec::new()
    } else {
        let mut cols = prob.cols.to_vec();
        for c in cols.iter_mut() {
            c.sort_unstable_by_key(|e| e.0);
        }
        cols
    };
    let cols: &[Vec<(usize, f64)>] = if cols_sorted { &prob.cols } else { &cols_own };
    // 行ごとの最小・最大活動 (有限部分と無限の項の数)
    let m = prob.rows.len();
    let (mut mn, mut mx) = (vec![0.0f64; m], vec![0.0f64; m]);
    let (mut mn_inf, mut mx_inf) = (vec![0u32; m], vec![0u32; m]);
    for (i, r) in prob.rows.iter().enumerate() {
        for &(j, a) in r {
            let (l, u) = (clo[j], cup[j]);
            let (lo_c, up_c) = if a > 0.0 { (a * l, a * u) } else { (a * u, a * l) };
            if domain::act_fin(lo_c) { mn[i] += lo_c } else { mn_inf[i] += 1 }
            if domain::act_fin(up_c) { mx[i] += up_c } else { mx_inf[i] += 1 }
        }
    }
    // 文字 (j, s) の上限 1 が行から導けるか (s = +1: x_j <= 1、s = -1: x_j >= 0)。0-1 列の寄与は有限
    // `ENOMOTO_MIP_EFFFIX` の `d`: 文字ごとの答えを覚える (活動と境界は調べる間変わらないので、同じ文字は同じ答え)
    let up_memo: Vec<std::cell::Cell<u8>> = if efffix('d') { (0..2 * n).map(|_| std::cell::Cell::new(0)).collect() } else { Vec::new() };
    let implied_up_raw = |j: usize, s: f64| -> bool {
        cols[j].iter().any(|&(i, a)| {
            // 向き d (上限側 +1: a x <= up、下限側 -1: -a x <= -lo) ごとに、文字の係数が正になる向きで
            [(1.0, prob.row_up[i]), (-1.0, -prob.row_lo[i])].into_iter().any(|(d, b)| {
                let al = d * a * s; // 文字 y の係数 (x = y か 1 - y)
                if !b.is_finite() || al <= 0.0 {
                    return false;
                }
                // d 向きの最小活動 (j を除く)
                let (act, inf) = if d > 0.0 { (mn[i], mn_inf[i]) } else { (-mx[i], mx_inf[i]) };
                if inf > 0 {
                    return false;
                }
                let aj = d * a;
                let own = if aj > 0.0 { aj * clo[j] } else { aj * cup[j] };
                let rest = act - own;
                // 文字 y の項: aj x = aj x(y = 0) + al y (定数 aj x(y = 0) は右辺へ。0-1 列なら s = +1 で 0、s = -1 で aj)
                let bb = b + crate::presolve::rowerr::logic(&prob.rows[i]) - aj * x_at(j, s, false);
                (bb - rest) / al <= (cup[j] - clo[j]) + 1e-9
            })
        })
    };
    let implied_up = |j: usize, s: f64| -> bool {
        if up_memo.is_empty() {
            return implied_up_raw(j, s);
        }
        let q = 2 * j + (s < 0.0) as usize;
        match up_memo[q].get() {
            1 => false,
            2 => true,
            _ => {
                let v = implied_up_raw(j, s);
                up_memo[q].set(1 + v as u8);
                v
            }
        }
    };
    // 支配しないことを列を読まずに見分ける印 (行の番号を 64 個に散らしたビットの和)。`have[j]` は列 j のある行、`help[2 j + (s < 0)]` は文字 (j, s) を
    // 1 にすると助かる行 (下限側で係数が正、上限側で負)。支配するには、y_k の助ける行の全部に y_j があり、y_j の害する行 (= 逆の文字の助ける行) の
    // 全部に y_k がなければならない (係数 0 と比べて、下の `dominates` の許容を越える項だけを印に入れるので、答えは同じ)。
    // proteindesign122trx11p8 のサブ MIP の前処理で、合わない組の列の突き合わせが時間の 15% だった (analysis/waste2_20261226)
    let (mut have, mut help) = (vec![0u64; n], vec![0u64; 2 * n]);
    for j in 0..n {
        for &(i, a) in &cols[j] {
            let bit = 1u64 << ((i as u64).wrapping_mul(0x9E37_79B9_7F4A_7C15) >> 58);
            have[j] |= bit;
            if a.abs() > 1e-9 * (1.0 + a.abs()) {
                let (up, lo) = (prob.row_up[i].is_finite(), prob.row_lo[i].is_finite());
                if (lo && a > 0.0) || (up && a < 0.0) {
                    help[2 * j] |= bit;
                }
                if (lo && a < 0.0) || (up && a > 0.0) {
                    help[2 * j + 1] |= bit;
                }
            }
        }
    }
    // 文字 (j, sj) が (k, sk) を支配するか
    let dominates = |j: usize, sj: f64, k: usize, sk: f64| -> bool {
        if help[2 * k + (sk < 0.0) as usize] & !have[j] != 0 || help[2 * j + (sj > 0.0) as usize] & !have[k] != 0 {
            return false;
        }
        if prob.is_int[j] && !prob.is_int[k] {
            return false;
        }
        // 費用も同じ (代入の後の費用 3e9 と 3e9 + 1 を同じとみなして、目的の 2 悪い点に固定していた。wideint の種 2000016)
        let ctol = if coefabs { 16.0 * f64::EPSILON * (prob.cost[j].abs().max(prob.cost[k].abs())) } else { 1e-9 * (1.0 + prob.cost[k].abs()) };
        if sj * prob.cost[j] > sk * prob.cost[k] + ctol {
            return false;
        }
        let (cj, ck) = (&cols[j], &cols[k]);
        let (mut a, mut b) = (0, 0);
        while a < cj.len() || b < ck.len() {
            let (i, aj, ak) = if b >= ck.len() || (a < cj.len() && cj[a].0 < ck[b].0) {
                a += 1;
                (cj[a - 1].0, sj * cj[a - 1].1, 0.0)
            } else if a >= cj.len() || ck[b].0 < cj[a].0 {
                b += 1;
                (ck[b - 1].0, 0.0, sk * ck[b - 1].1)
            } else {
                a += 1;
                b += 1;
                (cj[a - 1].0, sj * cj[a - 1].1, sk * ck[b - 1].1)
            };
            let big = aj.abs().max(ak.abs());
            let tol = if coefabs { 16.0 * f64::EPSILON * big } else { 1e-9 * (1.0 + big) };
            if prob.row_up[i].is_finite() && aj > ak + tol {
                return false;
            }
            if prob.row_lo[i].is_finite() && aj < ak - tol {
                return false;
            }
        }
        true
    };
    // `ENOMOTO_MIP_DOMCOL_PRED` (2026-11-18 から既定、`=0` で止める): HiGHS の予測の境界 (Gamrath ら 2015 の定理 3 (vi)) に当たる (c) も使う: y_j が y_k を支配し
    // c(y_k) >= 0 のとき、y_j = 1・y_k = 0 にして、y_k を下げると破れうる行 (y_k の係数が上限側で負・下限側で正) が、ほかの
    // 列の最悪の値でも満たされるなら y_k = 0 にできる (支配の補題で y_j = 1 か y_k = 0 の最適解があり、y_j = 1 の側でも
    // y_k を 0 に下げて行は破れず目的も悪くならない)。physiciansched6-2 には係数も費用も同じ 0-1 列が 3 本ずつの組が 13 あり、
    // HiGHS は各組の 2 本をこれで 0 に固定する (3 本の和が 1 を超えても得をしない)
    // 文字 (k, sk) の費用が負か。負でも 0 とみなすのは、列を反対の端まで動かしても目的が 1e-9 しか変わらないときだけ (`presolve::dualfix` と同じ)。
    // 費用だけを 1e-9 (1 + |c|) と比べると、費用 -5e-10・幅 1e9 の列を悪い側の端に固定し、目的を 0.5 失う (analysis/kumeu_cut_20261228)。
    // `ENOMOTO_T_DOMCOL_COST_RANGE=0` で以前の動き
    let cost_range = tunable!("ENOMOTO_T_DOMCOL_COST_RANGE", 1usize, usize) != 0;
    let cost_negative = |k: usize, sk: f64| -> bool {
        let c = sk * prob.cost[k];
        if cost_range { c < 0.0 && -c * (cup[k] - clo[k]) > 1e-9 } else { c < -1e-9 * (1.0 + prob.cost[k].abs()) }
    };
    // y_j = w_j・y_k = 0 にしたときに、y_k を下げると破れうる行がほかの列の最悪の値でも満たされるか
    let worst_case_ok = |j: usize, sj: f64, k: usize, sk: f64| -> bool {
        if cost_negative(k, sk) {
            return false;
        }
        let (xj, xk) = (x_at(j, sj, true), x_at(k, sk, false));
        cols[k].iter().all(|&(i, ak)| {
            // y_k を下げると (x_k の向き -sk) 行の活動は -sk * ak だけ動く
            let dk = -sk * ak;
            let aj = cols[j].binary_search_by_key(&i, |e| e.0).map(|p| cols[j][p].1).unwrap_or(0.0);
            // j・k を除いたほかの列の最大・最小活動
            let contrib = |jj: usize, a: f64| if a > 0.0 { (a * clo[jj], a * cup[jj]) } else { (a * cup[jj], a * clo[jj]) };
            let (jl, ju) = contrib(j, aj);
            let (kl, ku) = contrib(k, ak);
            let fixed_act = aj * xj + ak * xk;
            // 上限側: 活動が増える向き (dk > 0) なら最大活動で確かめる
            if prob.row_up[i].is_finite() && dk > 0.0 {
                if mx_inf[i] > 0 {
                    return false;
                }
                let act = mx[i] - ju - ku + fixed_act;
                if act > prob.row_up[i] + domcol_worst_tol(prob.row_up[i], mx[i].abs().max(act.abs())) {
                    return false;
                }
            }
            if prob.row_lo[i].is_finite() && dk < 0.0 {
                if mn_inf[i] > 0 {
                    return false;
                }
                let act = mn[i] - jl - kl + fixed_act;
                if act < prob.row_lo[i] - domcol_worst_tol(prob.row_lo[i], mn[i].abs().max(act.abs())) {
                    return false;
                }
            }
            true
        })
    };
    let mut fixed = vec![false; n];
    let mut out = Vec::new();
    let mut pairs = 0usize;
    let (mut pred_pairs, max_pred_pairs) = (0usize, tunable!("ENOMOTO_T_MIP_DOMCOL_PRED_MAX_PAIRS", 1_000_000usize, usize));
    let mut cand: Vec<(usize, f64, bool)> = Vec::new(); // (k, sk, 衝突しているか)
    'outer: for j in 0..n {
        if presolve_stop() {
            return Vec::new();
        }
        if !elig[j] {
            continue;
        }
        for sj in [1.0, -1.0] {
            if fixed[j] {
                continue 'outer;
            }
            let lj = if sj > 0.0 { 2 * j as u32 } else { 2 * j as u32 + 1 };
            cand.clear();
            for &lk in g.neighbors(lj) {
                cand.push(((lk / 2) as usize, if lk % 2 == 0 { 1.0 } else { -1.0 }, true));
            }
            // (b) の候補 (y_j の最も短い行)
            if implied_up(j, sj) {
                if let Some(&(i0, _)) = cols[j].iter().min_by_key(|&&(i, _)| prob.rows[i].len()) {
                    for &(k, _) in &prob.rows[i0] {
                        cand.push((k, 1.0, false));
                        cand.push((k, -1.0, false));
                    }
                }
            }
            // (c) の候補: HiGHS の bestRowPlus (文字 y_j の係数が行を締める向き (上限側で正、上限がなく下限側で負) の最も
            // 短い行)。y_j が y_k を支配するなら y_k はその行にある。(a)(b) の候補の後に、別の上限
            // `ENOMOTO_T_MIP_DOMCOL_PRED_MAX_PAIRS` (既定 100 万) の中で調べる (同じ上限にすると長い行で (a)(b) の手間を使い切る。
            // blp-ar98 で固定が 1539 → 16 になった)
            let n_ab = cand.len();
            if pred && pred_pairs < max_pred_pairs {
                let best = cols[j].iter().filter(|&&(i, a)| (if prob.row_up[i].is_finite() { 1.0 } else { -1.0 }) * a * sj > 0.0).min_by_key(|&&(i, _)| prob.rows[i].len());
                if let Some(&(i0, _)) = best {
                    for &(k, _) in &prob.rows[i0] {
                        cand.push((k, 1.0, false));
                        cand.push((k, -1.0, false));
                    }
                }
            }
            let up_j = pred && implied_up(j, sj);
            for (ci, &(k, sk, conf)) in cand.iter().enumerate() {
                if k == j || !elig[k] || fixed[k] {
                    continue;
                }
                if ci < n_ab {
                    pairs += 1;
                    if pairs > max_pairs {
                        break 'outer;
                    }
                } else {
                    pred_pairs += 1;
                    if pred_pairs > max_pred_pairs {
                        break;
                    }
                }
                if dominates(j, sj, k, sk) && (!pred || conf || up_j || worst_case_ok(j, sj, k, sk)) {
                    // y_k = 0: sk = +1 なら x_k = 0、sk = -1 なら x_k = 1
                    fixed[k] = true;
                    out.push((k, x_at(k, sk, false)));
                }
            }
        }
    }
    // `ENOMOTO_MIP_DOMCOL_REV` (2026-11-18 から既定、`=0` で止める。`ENOMOTO_MIP_DOMCOL_PRED` と併せて働く): 支配される側 y_k から候補を探す。上の (c) は
    // 支配する側 y_j の最も短い行から y_k を探すが、y_j が y_k を支配するなら、y_k が行を「助ける」向き (下限側で係数が正、
    // 上限側で負) の行には必ず y_j も (同じ向きにより大きく) 入るので、y_k のそういう行で最も短いものから y_j を探せば漏れがない。
    // 集合被覆 (rail507・fast0507。Σ x ≥ 1 の行だけ) では y_j の列が y_k の列を含むのが支配で、上の探し方では候補がほとんど
    // 出ない (rail507 で 26 本、上限を外しても 9428 本・13 秒。SCIP の domcol は 42278 本・0.6 秒)。
    // 固定は (c) と同じく worst_case_ok (か y_j の上限 1 が行から導ける) のときだけ。y_j に固定済みの列は使わない。
    // 調べる組は `ENOMOTO_T_MIP_DOMCOL_REV_MAX_PAIRS` まで (既定 5000 万)。
    if pred && env_def!("ENOMOTO_MIP_DOMCOL_REV", "1").is_some() {
        let max_rev = tunable!("ENOMOTO_T_MIP_DOMCOL_REV_MAX_PAIRS", 50_000_000usize, usize);
        let mut rev_pairs = 0usize;
        'rev: for k in 0..n {
            if presolve_stop() {
                return Vec::new();
            }
            if !elig[k] {
                continue;
            }
            for sk in [1.0, -1.0] {
                if fixed[k] {
                    continue 'rev;
                }
                // 文字 y_k の費用が負なら worst_case_ok が通らないので飛ばす
                if cost_negative(k, sk) {
                    continue;
                }
                let best = cols[k]
                    .iter()
                    .filter(|&&(i, a)| (prob.row_lo[i].is_finite() && a * sk > 0.0) || (prob.row_up[i].is_finite() && a * sk < 0.0))
                    .min_by_key(|&&(i, _)| prob.rows[i].len());
                let Some(&(i0, _)) = best else { continue };
                for &(j, _) in &prob.rows[i0] {
                    if j == k || !elig[j] || fixed[j] {
                        continue;
                    }
                    for sj in [1.0, -1.0] {
                        rev_pairs += 1;
                        if rev_pairs > max_rev {
                            break 'rev;
                        }
                        if dominates(j, sj, k, sk) && (worst_case_ok(j, sj, k, sk) || implied_up(j, sj)) {
                            fixed[k] = true;
                            out.push((k, x_at(k, sk, false)));
                            continue 'rev;
                        }
                    }
                }
            }
        }
        crate::mip::dyncount_pre::cap(crate::mip::dyncount_pre::K::DOMCOL_PAIRS, pairs as f64, max_pairs as f64);
        crate::mip::dyncount_pre::cap(crate::mip::dyncount_pre::K::DOMCOL_PRED, pred_pairs as f64, max_pred_pairs as f64);
        crate::mip::dyncount_pre::cap(crate::mip::dyncount_pre::K::DOMCOL_REV, rev_pairs as f64, max_rev as f64);
        if env_str!("ENOMOTO_MIP_DOMCOL_DIAG").is_some() {
            eprintln!("DOMCOL_DIAG: pairs {pairs}/{max_pairs} pred {pred_pairs}/{max_pred_pairs} rev {rev_pairs}/{max_rev} fixed {}", out.len());
        }
    }
    // 試作 `ENOMOTO_MIP_DOMGEN` (既定オフ、analysis/cpsatpre_20261202): 支配する側 y_j の文字の向きに境界がない (sj = +1 で上限 ∞、sj = -1 で下限 -∞) なら、
    // 支配の補題 (y_k を下げた分 δ を y_j に移しても、行は破れず (≤ 行で a_j ≤ a_k、≥ 行で a_j ≥ a_k、等式で等しい) 目的も悪くならない) で δ = y_k 全部を
    // 移せるので、y_k = 0 (x_k を文字の向きの境界) の最適解がある。上の (c)・REV は y_j の幅が有限の列だけを扱い、境界のない列 (一般の整数・連続) は漏れる。
    // 型は上と同じ (整数の y_j が連続の y_k を支配することは使わない)。固定した列は支配する側に使わない (固定ごとに、それまでの固定を入れた問題で補題が成り立つ)。
    // 候補は REV と同じく y_k が行を助ける向きの最も短い行の列。調べる組の上限は 20 × 非零 + 10 万 (前処理の手間に比例、閾値ではない)。
    if env_str!("ENOMOTO_MIP_DOMGEN").is_some_and(|v| v != "0") {
        let nnz: usize = prob.rows.iter().map(|r| r.len()).sum();
        let max_gen = 20 * nnz + 100_000;
        let (mut gen_pairs, mut ngen) = (0usize, 0usize);
        let free = |j: usize| clo[j] < cup[j];
        'gen: for k in 0..n {
            if !free(k) || fixed[k] {
                continue;
            }
            for sk in [1.0, -1.0] {
                let bk = if sk > 0.0 { clo[k] } else { cup[k] };
                if !bk.is_finite() {
                    continue;
                }
                let best = cols[k]
                    .iter()
                    .filter(|&&(i, a)| (prob.row_lo[i].is_finite() && a * sk > 0.0) || (prob.row_up[i].is_finite() && a * sk < 0.0))
                    .min_by_key(|&&(i, _)| prob.rows[i].len());
                let Some(&(i0, _)) = best else { continue };
                for &(j, _) in &prob.rows[i0] {
                    if j == k || !free(j) || fixed[j] {
                        continue;
                    }
                    for sj in [1.0, -1.0] {
                        let unb = if sj > 0.0 { cup[j] == f64::INFINITY } else { clo[j] == f64::NEG_INFINITY };
                        if !unb {
                            continue;
                        }
                        gen_pairs += 1;
                        if gen_pairs > max_gen {
                            break 'gen;
                        }
                        if dominates(j, sj, k, sk) {
                            fixed[k] = true;
                            out.push((k, bk));
                            ngen += 1;
                            continue 'gen;
                        }
                    }
                }
            }
        }
        if env_str!("ENOMOTO_MIP_DOMCOL_DIAG").is_some() {
            eprintln!("DOMCOL_DIAG: DOMGEN pairs {gen_pairs}/{max_gen} fixed {ngen}");
        }
    }
    out
}

/// 行の疎化 (`ENOMOTO_MIP_SPARSIFY`、既定では使わない。HiGHS の前処理の Sparsify の、フィルインのない半分): 等式の行 `e`
/// (2 列以上) の列がすべて行 `r` に含まれるとき、`r` から `s e` (`s` は消せる列の最も多い倍率) を引いて非零を減らす。
/// 等式の倍数を足し引きするだけなので実行可能領域は変わらず、後処理も要らない。整数列だけの行で係数が整数なら `s` も整数に限る
/// (係数を整数のまま保つ。係数の強化・カットの前提)。書き換えた行は、この呼び出しでは等式として使わず、等式として使った行は
/// 書き換えない (相互に引き合うと系が壊れる)。1 行から複数の等式を引いてよい。手間は 1 本の等式あたり、その最も出現の少ない
/// 列を含む行の数まで。
///
/// physiciansched6-2 では、勤務の数の長い行 (77 列の `Σ ≤ 26`) から同じ列の部分集合の等式 (66 列の `Σ = 18`) を引くと
/// 11 列の `Σ ≤ 8` になる (66 列は互いに素な 18 本の等式 `Σ = 1`)。HiGHS の前処理は 4 本しか書き換えないが、これを切ると
/// Feasibility Jump が解を見つけられない。
/// 書き換えた行の数を返す。
fn sparsify_rows(rows: &mut [Vec<(usize, f64)>], row_lo: &mut [f64], row_up: &mut [f64], is_int: &[bool], n: usize) -> usize {
    let m = rows.len();
    let max_len = tunable!("ENOMOTO_T_MIP_SPARSIFY_MAX_EQ_LEN", 1000usize, usize);
    let mut col_rows: Vec<Vec<usize>> = vec![Vec::new(); n];
    for (i, r) in rows.iter().enumerate() {
        for &(j, _) in r {
            col_rows[j].push(i);
        }
    }
    // 長い等式から (長い行ほど減らせる非零が多い)
    let mut eqs: Vec<usize> = (0..m).filter(|&i| row_lo[i] == row_up[i] && rows[i].len() >= 2 && rows[i].len() <= max_len).collect();
    eqs.sort_by_key(|&i| std::cmp::Reverse(rows[i].len()));
    let mut changed = vec![false; m];
    let mut pivot = vec![false; m];
    let mut count = 0usize;
    for e in eqs {
        if changed[e] {
            continue;
        }
        let re = rows[e].clone();
        let be = row_lo[e];
        let Some(&(anchor, _)) = re.iter().min_by_key(|&&(j, _)| col_rows[j].len()) else { continue };
        let cand = col_rows[anchor].clone();
        for r in cand {
            if r == e || pivot[r] || rows[r].len() <= re.len() {
                continue;
            }
            let rr = &rows[r];
            // r の係数 (列は昇順でないこともあるので探す表を作る)
            let coef: crate::fixhash::HashMap<usize, f64> = rr.iter().copied().collect();
            if !re.iter().all(|(j, _)| coef.contains_key(j)) {
                continue;
            }
            // 倍率の候補: 各列の a_r / a_e。最も多く出るもの
            let mut ratios: Vec<f64> = re.iter().map(|&(j, a)| coef[&j] / a).collect();
            ratios.sort_by(|a, b| a.total_cmp(b));
            let (mut best, mut best_cnt) = (0.0, 0usize);
            let mut k = 0;
            while k < ratios.len() {
                let mut l = k;
                while l < ratios.len() && (ratios[l] - ratios[k]).abs() <= 1e-12 * (1.0 + ratios[k].abs()) {
                    l += 1;
                }
                if l - k > best_cnt {
                    best_cnt = l - k;
                    best = ratios[k];
                }
                k = l;
            }
            if best_cnt == 0 || best == 0.0 {
                continue;
            }
            // 整数列だけで係数が整数の行は、倍率も整数に限る
            let int_row = rr.iter().all(|&(j, a)| is_int[j] && a == a.round());
            if int_row && (best != best.round() || !re.iter().all(|&(_, a)| a == a.round())) {
                continue;
            }
            let ecoef: crate::fixhash::HashMap<usize, f64> = re.iter().copied().collect();
            let mut nr: Vec<(usize, f64)> = Vec::with_capacity(rr.len());
            for &(j, a) in rr {
                let v = match ecoef.get(&j) {
                    Some(&ae) => {
                        let v = a - best * ae;
                        if v.abs() <= 1e-12 * (1.0 + a.abs()) { 0.0 } else { v }
                    }
                    None => a,
                };
                if v != 0.0 {
                    nr.push((j, v));
                }
            }
            if nr.len() >= rr.len() {
                continue;
            }
            let shift = best * be;
            if env_str!("ENOMOTO_MIP_DEBUG_SPARSIFY").is_some() {
                eprintln!("MIP:   sparsify row {r} (len {} -> {}, [{}, {}]) by equation {e} (len {}, = {be}) x {best}", rr.len(), nr.len(), row_lo[r], row_up[r], re.len());
            }
            if row_lo[r].is_finite() {
                row_lo[r] -= shift;
            }
            if row_up[r].is_finite() {
                row_up[r] -= shift;
            }
            rows[r] = nr;
            if !changed[r] {
                count += 1;
            }
            changed[r] = true;
            pivot[e] = true;
        }
    }
    count
}

/// 行の疎化を HiGHS 1.15.1 の `HPresolve::sparsify` と同じ選び方でする (`ENOMOTO_MIP_SPARSIFY=highs`、既定では使わない)。
/// [`sparsify_rows`] との違い:
/// - 等式は **短い順** (HiGHS の `equations` は (行の長さ, 行) の順の集合で、呼び出しの初めの写しを順に使う)。書き換えた等式も
///   その後に (その時の中身で) 等式として使う
/// - 候補の行は等式の最も出現の少ない列を含む行。フィルインを 1 列まで許す (等式が連続列だけで候補の行に整数列があれば 0。
///   一般整数列 (幅 1.5 超) のフィルインは許さない)。加えて、最も出現の少ない列が一般整数でなければ、2 番目に少ない列を含み
///   最も少ない列を含まない行 (等式のほかの列はすべて含む) も候補にする (等式が連続列だけなら整数列のある行は除く)
/// - 倍率は `|s| <= 1e3` で、消える非零の最も多いもの (同数なら |s| の小さい方)。倍率どうしが `sqrt(1e-6)/|a|` より近いときの
///   扱いも HiGHS と同じ。消える数がフィルインより多ければ書き換える。整数の倍率に限らない
/// - 書き換えで絶対値 1e-9 以下になった係数は消す (`small_matrix_value`)
/// 書き換えた行の数を返す。`ops` を渡すと、書き換えの手順 (行, 等式, 倍率) を順に積む ([`proprow`] が組み合わせを安全側に作り直すのに使う)。
/// `pb` を渡すと ([`proprow`] の `s`)、上の規則では書き換えない (非零が減らない) が、等式の倍を足すと **連続列の数が減る** 候補の
/// 組み合わせ (その時の行 + 倍率 × 等式) を、伝播専用の行 (列の昇順の (列, 係数), 下限, 上限) として積む (行は書き換えない)。
/// 候補の行は上と同じ (等式の最も出現の少ない列を含む行) で、フィルインの数は問わない。倍率は消える非零の最も多いもの。
/// 数値は安全側: 絶対値 1e-9 以下の係数は列の境界が有限のときだけ消してその寄与だけ範囲を広げ、最後に両側を 1e-9·(1 + |範囲|) 広げる。
/// 係数の大きさの比が 1e9 を越える組み合わせは積まない。
fn sparsify_rows_highs(rows: &mut [Vec<(usize, f64)>], row_lo: &mut [f64], row_up: &mut [f64], is_int: &[bool], col_lo: &[f64], col_up: &[f64], n: usize, mut ops: Option<&mut Vec<(usize, usize, f64)>>, mut pb: Option<&mut Vec<(Vec<(usize, f64)>, f64, f64)>>) -> usize {
    use std::collections::BTreeSet;
    use crate::fixhash::HashMap;
    let m = rows.len();
    let small = 1e-9;
    let min_nz = 1e-6f64.sqrt();
    let general = |j: usize| is_int[j] && col_up[j] - col_lo[j] > 1.5;
    // 行を表に写す準備だけで非零 760 万の問題 (temuka) では 1 秒かかるので、準備の前と途中でも期限を見る (過ぎていれば何も書き換えない。
    // 下の等式ごとの確かめで 1 本目の前に抜けるのと同じ結果。analysis/snpover_20261226 の 9 節)
    let late = || !PRESOLVE_IN_SUBMIP.with(|f| f.get()) && presolve_late();
    let mut r: Vec<HashMap<usize, f64>> = Vec::with_capacity(m);
    for (i, row) in rows.iter().enumerate() {
        if i % 1024 == 0 && late() {
            return 0;
        }
        r.push(row.iter().copied().filter(|&(_, a)| a != 0.0).collect());
    }
    let mut col_rows: Vec<BTreeSet<usize>> = vec![BTreeSet::new(); n];
    for (i, row) in r.iter().enumerate() {
        if i % 1024 == 0 && late() {
            return 0;
        }
        for &j in row.keys() {
            col_rows[j].insert(i);
        }
    }
    if late() {
        return 0;
    }
    let nint = |row: &HashMap<usize, f64>| row.keys().filter(|&&j| is_int[j]).count();
    let mut eqs: Vec<usize> = (0..m).filter(|&i| row_lo[i] == row_up[i] && r[i].len() >= 2).collect();
    eqs.sort_by_key(|&i| (r[i].len(), i));
    let mut changed = vec![false; m];
    let debug = env_str!("ENOMOTO_MIP_DEBUG_SPARSIFY").is_some();
    // possibleScales: 倍率の昇順の (倍率, 数)。数 -1 は数値的に悪い倍率
    let add_scale = |ps: &mut Vec<(f64, i64)>, scale: f64, eqv: f64, candv: f64| {
        let tol = min_nz / eqv.abs();
        let pos = ps.partition_point(|&(s, _)| s < scale - tol);
        if pos < ps.len() && (ps[pos].0 - scale).abs() <= tol {
            if ps[pos].1 == -1 {
                return;
            }
            if (ps[pos].0 * eqv + candv).abs() <= small {
                ps[pos].1 += 1;
            } else {
                ps[pos].1 = -1;
            }
        } else {
            ps.insert(pos, (scale, 1));
        }
    };
    // 試作 `ENOMOTO_MIP_SPARSIFY_TIE=a` (既定は切、analysis/slow240e_20261219 の deep2.md 6 節): 消せる非零の数が同じ倍率の中では、HiGHS の
    // |倍率| の小さいもの (行の係数の向きを保つ) ではなく、倍率の値の小さいもの (前の `sparsify_rows` と同じ選び方) を採る
    let tie_asc = sparsify_tie_asc();
    let best_scale = |ps: &[(f64, i64)], misses: i64| -> (f64, i64) {
        let (mut scale, mut num) = (0.0f64, 0i64);
        for &(s, c) in ps {
            if c <= misses {
                continue;
            }
            if c > num || (c == num && !tie_asc && s.abs() < scale.abs()) {
                scale = s;
                num = c;
            }
        }
        (scale, num)
    };
    // `ENOMOTO_T_MIP_SPARSIFY_CANCEL` (2026-12-24 から既定、`=0` で切。analysis/widecoef_20261224 の 8 節): 桁落ちして丸めの誤差が効く書き換えを
    // 見送る。大きい係数どうしを打ち消すと、行は小さくなるのに誤差は元の量に比例したまま残り、後の段はその行を正しいとみなす
    // (`scripts/lp_fuzz_wide.py` の MIP の種 804: 右辺 1e11 が 1e3 に縮み、後の LCG の葉の LP が正しい点を実行不能とする)
    let cancel = tunable!("ENOMOTO_T_MIP_SPARSIFY_CANCEL", 1usize, usize) != 0;
    // 行の最小の係数の下からの見積もり (書き換えで消えた係数の分は戻さない)
    let mut rmin: Vec<f64> = if cancel { r.iter().map(|row| row.values().fold(f64::INFINITY, |m, v| m.min(v.abs()))).collect() } else { Vec::new() };
    // 前処理から引き継いだ行の誤差 ([`crate::presolve::rowerr`]、誤差のある行がなければ `None` で何もしない)。書き換えた行は指紋が変わって表から外れるので、
    // 等式の誤差の倍率倍を足して入れ直す (fuzz_frac の種 8804: 誤差 7e-5 の行がここで書き換わり、LCG が正しい点を「解なし」と閉じた)
    let mut errs: Option<Vec<f64>> = (crate::presolve::rowerr::any() && tunable!("ENOMOTO_T_ROWERR_SPARSIFY", 1usize, usize) != 0)
        .then(|| rows.iter().map(|row| crate::presolve::rowerr::get(row.iter().copied())).collect::<Vec<f64>>())
        .filter(|v| v.iter().any(|&e| e > 0.0));
    // 書き換えの足し引きで新しく積もる丸め (`ENOMOTO_T_ROWERR_SPARSIFY_NEW`、`=0` で以前の動き)。見送るほどでない桁落ちでも、後の代入で
    // 縮むと広がる: 係数 8.67 を 0.875 に縮めた行の誤差 2.7e-15 が、係数の強化と代入で係数 1.25e-9 だけになった行で x <= 0.999998 になり、整数列の上限が 0 に
    // 切り下がって最適解を切った (round_mip_10606、analysis/preswap_20270102 の 5 節)。右辺は動かさず、小さい誤差 ([`crate::presolve::rowerr::carry_small`]) として渡す。
    // 大きさの見積もりを足していくと、書き換えた行で次の行を書き換える鎖で段ごとに倍になる (supportcase20 は 298 段で 5.9e77 になり、行が消えた)。
    // そこで、正しい行との食い違いを列ごとに **符号つきで** 運ぶ: 行と同じ足し引きなので、行と同じように打ち消し合う。1 回の丸めの余りは厳密に出せる
    // (整数の係数なら 0)。`dev[i]` = (列ごとの 正しい係数 − 今の係数、下限・上限の同じ差)
    // もう 1 つの元は、疎化の前の行の係数と辺が 1/3 のように倍精度でちょうど表せない分 (1 つ ε 以内、`noise`。10606 はこちら)。向きは分からないが行ごとに
    // 1 つなので、どの行を何倍足したか (`comb`、これも符号つき) を運べば、鎖で打ち消し合う分は数えずに済む
    let mut dev: Vec<(HashMap<usize, f64>, f64, f64)> = if cancel && tunable!("ENOMOTO_T_ROWERR_SPARSIFY_NEW", 1usize, usize) != 0 { vec![Default::default(); rows.len()] } else { Vec::new() };
    let mut comb: Vec<HashMap<usize, f64>> = vec![Default::default(); dev.len()];
    // `old + s a` を `v` と計算したときの余り (正しい値 − v)
    let lost = |old: f64, s: f64, a: f64, v: f64| -> f64 {
        let p = s * a;
        let t = old + p;
        let b = t - old;
        ((old - (t - b)) + (p - b)) + s.mul_add(a, -p) + (t - v)
    };
    let term_range = tunable!("ENOMOTO_T_SPARSIFY_TERM_RANGE", 1usize, usize) != 0;
    let maxb = |j: usize| col_lo[j].abs().max(col_up[j].abs());
    let fin = |x: f64| if x.is_finite() { x } else { 0.0 };
    // 疎化の前の行の、ちょうど表せない数 (単精度に直すと変わる数で見分ける) の丸めが活動量と辺を動かす量の上限
    let noise: Vec<f64> = if dev.is_empty() {
        Vec::new()
    } else {
        let e = |v: f64| if v.is_finite() && v as f32 as f64 != v && v != v.round() { f64::EPSILON * v.abs() } else { 0.0 };
        (0..m).map(|i| e(row_lo[i]).max(e(row_up[i])) + rows[i].iter().map(|&(j, a)| fin(e(a) * maxb(j))).sum::<f64>()).collect()
    };
    // 食い違いが行の活動量と辺を動かす量の上限
    let dev_err = |i: usize, d: &(HashMap<usize, f64>, f64, f64), c: &HashMap<usize, f64>| {
        d.1.abs().max(d.2.abs()) + d.0.iter().map(|(&j, &v)| fin(v.abs() * maxb(j))).sum::<f64>() + noise[i] + c.iter().map(|(&k, &v)| v.abs() * noise[k]).sum::<f64>()
    };
    // 試作 `ENOMOTO_MIP_SPARSIFY_SIGN` (既定は切、analysis/bab6iter_20261226 の 9 節): 不等式の行の書き換えを係数の符号で見送る。
    // `f` = 残る係数のどれかの符号が裏返る書き換えを見送る、`b` = 整数列の符号がそろった行を正負の混ざった行にする書き換えを見送る、
    // `u` = 整数列の符号がそろった行で、残る係数の符号が裏返る書き換えだけを見送る 、
    // `m` = `b` と `f` の両方に当たる (符号のそろった行で、残る係数の一部だけが裏返って混ざる) 書き換えだけを見送る。app1-2 は行の符号が全部裏返って反対向きに
    // そろう形で、LP の値を上げているので残す、
    // `n` = 数えるだけ (道筋は変えない)。waihi では負荷の行 (z >= Σ p x) に割り当ての等式の倍を足して符号が裏返り、
    // 非零は 1% しか減らないのに根の LP の反復が 15 倍になる
    let sign_mode = env_str!("ENOMOTO_MIP_SPARSIFY_SIGN").filter(|v| *v != "0" && *v != "off");
    let (mut sg_ops, mut sg_ineq, mut sg_flip, mut sg_mix, mut sg_uni) = (0usize, 0usize, 0usize, 0usize, 0usize);
    let mut count = 0usize;
    // `ENOMOTO_MIP_DLSTRICT` の `s`: 外側の求解で期限を過ぎたら等式の残りを試さない (呼び手が期限を見て、疎化した結果を捨てる)
    let stop_on = dlstrict('s') && !PRESOLVE_IN_SUBMIP.with(|f| f.get());
    for e in eqs {
        if stop_on && presolve_stop() {
            break;
        }
        if r[e].len() < 2 || row_lo[e] != row_up[e] {
            continue;
        }
        let mut re: Vec<(usize, f64)> = r[e].iter().map(|(&j, &a)| (j, a)).collect();
        re.sort_unstable_by_key(|x| x.0);
        let rhs = row_lo[e];
        let eq_int = re.iter().filter(|x| is_int[x.0]).count();
        // `pb` の候補を探すのは連続列を含む等式だけ
        let want_b = pb.is_some() && eq_int < re.len();
        // 最も出現の少ない列と 2 番目
        let (mut c1, mut c2) = (usize::MAX, usize::MAX);
        for &(j, _) in &re {
            if c1 == usize::MAX || col_rows[j].len() < col_rows[c1].len() {
                c2 = c1;
                c1 = j;
            } else if c2 == usize::MAX || col_rows[j].len() < col_rows[c2].len() {
                c2 = j;
            }
        }
        let mut targets: Vec<(usize, f64)> = Vec::new();
        let mut ps: Vec<(f64, i64)> = Vec::new();
        for &cand in &col_rows[c1] {
            if cand == e {
                continue;
            }
            ps.clear();
            let cr = &r[cand];
            let mut misses = 0i64;
            let max_misses = if eq_int == 0 && nint(cr) != 0 { 0 } else { 1 };
            // `pb` のときは早く打ち切らずに全部の列を見る (書き換えの判定は打ち切ったときと同じ)
            let mut gen_hit = false;
            for &(j, a) in &re {
                let Some(&cv) = cr.get(&j) else {
                    if general(j) {
                        gen_hit = true;
                        if !want_b {
                            break;
                        }
                    }
                    misses += 1;
                    if misses > max_misses && !want_b {
                        break;
                    }
                    continue;
                };
                let scale = -cv / a;
                if scale.abs() > 1e3 {
                    continue;
                }
                add_scale(&mut ps, scale, a, cv);
            }
            if ps.is_empty() {
                continue;
            }
            if !gen_hit && misses <= max_misses {
                let (scale, num) = best_scale(&ps, misses);
                if num > misses {
                    targets.push((cand, scale));
                    continue;
                }
            }
            if let Some(b) = pb.as_deref_mut().filter(|_| want_b) {
                let (scale, num) = best_scale(&ps, 0);
                if num >= 1 {
                    if let Some(mut row) = proprow::combine(cr, &re, scale, rhs, row_lo[cand], row_up[cand], is_int, col_lo, col_up) {
                        if let Some(er) = &errs {
                            let t = er[cand] + scale.abs() * er[e];
                            row.1 -= t;
                            row.2 += t;
                        }
                        b.push(row);
                    }
                }
            }
        }
        if !general(c1) && c2 != usize::MAX {
            for &cand in &col_rows[c2] {
                if cand == e || r[cand].contains_key(&c1) {
                    continue;
                }
                let cr = &r[cand];
                if eq_int == 0 && nint(cr) != 0 {
                    continue;
                }
                ps.clear();
                let mut skip = false;
                for &(j, a) in &re {
                    if j == c1 {
                        continue;
                    }
                    let Some(&cv) = cr.get(&j) else {
                        skip = true;
                        break;
                    };
                    let scale = -cv / a;
                    if scale.abs() > 1e3 {
                        continue;
                    }
                    add_scale(&mut ps, scale, a, cv);
                }
                if skip || ps.is_empty() {
                    continue;
                }
                let (scale, num) = best_scale(&ps, 1);
                if num > 1 {
                    targets.push((cand, scale));
                }
            }
        }
        let sg_coef: HashMap<usize, f64> = if sign_mode.is_some() && !targets.is_empty() { re.iter().copied().collect() } else { HashMap::default() };
        for (row, scale) in targets {
            if let Some(mode) = sign_mode {
                sg_ops += 1;
                if row_lo[row] != row_up[row] {
                    sg_ineq += 1;
                    let mut flips = false;
                    // 書き換えの前と後の、整数列の係数の (正がある, 負がある)
                    let sgn = |t: &mut (bool, bool), v: f64| if v > 0.0 { t.0 = true } else { t.1 = true };
                    let (mut before, mut after) = ((false, false), (false, false));
                    for (&j, &old) in &r[row] {
                        let v = old + scale * sg_coef.get(&j).copied().unwrap_or(0.0);
                        flips |= v.abs() > small && old * v < 0.0;
                        if is_int[j] {
                            sgn(&mut before, old);
                            if v.abs() > small {
                                sgn(&mut after, v);
                            }
                        }
                    }
                    for &(_, a) in re.iter().filter(|x| is_int[x.0] && !r[row].contains_key(&x.0)) {
                        sgn(&mut after, scale * a);
                    }
                    let mixes = before != (true, true) && after == (true, true);
                    sg_flip += flips as usize;
                    sg_mix += mixes as usize;
                    sg_uni += (flips && mixes) as usize;
                    if (mode == "f" && flips) || (mode == "b" && mixes) || (mode == "m" && flips && mixes) || (mode == "u" && flips && before != (true, true)) {
                        continue;
                    }
                }
            }
            // 係数が `small` 以下になって消える項は、列の値を掛けても無視できるときだけ消してよい: −2 + 1.9999999994 = −6e-10 の項は値 4252 の列で 2.6e-6 に
            // なり、行が締まって最適解を切った (analysis/preswap_20270102 の 6.3 節)。代入の `rewrite_row`・`axpy_row_safe` と同じく、行の一番小さい係数の
            // 列でも `small` を越えて動かさないことを見て、越えるなら打ち消せたとはみなさず書き換えを見送る。丸めの残り (`residue_top` の内) は消してよい
            // (寄与は下の誤差の見積もりに入る)。`ENOMOTO_T_SPARSIFY_TERM_RANGE=0` で以前の動き
            if term_range {
                let mut lost = 0.0f64;
                for &(j, a) in &re {
                    let Some(&old) = r[row].get(&j) else { continue };
                    let v = (old + scale * a).abs();
                    if v > 0.0 && v <= small && v > crate::sparse::residue_top(old.abs() + (scale * a).abs()) {
                        lost += v * maxb(j);
                    }
                }
                if lost > 0.0 {
                    let coef: HashMap<usize, f64> = re.iter().copied().collect();
                    let kept = r[row].iter().map(|(j, &v)| (v + scale * coef.get(j).copied().unwrap_or(0.0)).abs());
                    let added = re.iter().filter(|x| !r[row].contains_key(&x.0)).map(|x| (scale * x.1).abs());
                    let fine = kept.chain(added).filter(|&v| v > small).fold(1.0, f64::min);
                    if !(lost <= small * fine) {
                        if env_str!("ENOMOTO_MIP_DEBUG_SPARSIFY").is_some() {
                            eprintln!("MIP:   sparsify(highs) row {row} by equation {e} x {scale} skipped: dropped terms {lost:e} > {small:e} x {fine:e}");
                        }
                        continue;
                    }
                }
            }
            if cancel {
                let side = |b: f64| fin(b.abs());
                let mut mag = side(row_lo[row]).max(side(row_up[row])) + (scale * rhs).abs();
                let mut mn = rmin[row];
                for &(j, a) in &re {
                    let old = r[row].get(&j).copied().unwrap_or(0.0);
                    let v = old + scale * a;
                    if v.abs() > small {
                        mn = mn.min(v.abs());
                    }
                    mag += fin((old.abs() + (scale * a).abs()) * maxb(j));
                }
                let err = f64::EPSILON * mag;
                // 候補の誤差 (誤差 / 最小の係数) が整数の丸めの余裕を越えうるときだけ (前処理の 1e-9 で切ると P58 の blend2 で 57 回発火した)
                if err > domain::FEASTOL * mn {
                    // 新しい行の大きさから見た見積もり (`relax_rounding` の 4 ε) で足りるなら桁落ちではない
                    let coef: HashMap<usize, f64> = re.iter().copied().collect();
                    let mut now = side(row_lo[row] + scale * rhs).max(side(row_up[row] + scale * rhs));
                    for (&j, &v) in &r[row] {
                        now += fin((v + scale * coef.get(&j).copied().unwrap_or(0.0)).abs() * maxb(j));
                    }
                    for &(j, a) in re.iter().filter(|x| !r[row].contains_key(&x.0)) {
                        now += fin((scale * a).abs() * maxb(j));
                    }
                    if err > 4.0 * f64::EPSILON * now {
                        crate::presolve::rowerr::count(7);
                        continue;
                    }
                }
                if !dev.is_empty() {
                    let mut d = dev[row].clone();
                    let de = &dev[e];
                    for (&j, &v) in &de.0 {
                        *d.0.entry(j).or_insert(0.0) += scale * v;
                    }
                    d.1 += scale * de.1;
                    d.2 += scale * de.2;
                    for &(j, a) in &re {
                        let old = r[row].get(&j).copied().unwrap_or(0.0);
                        let v = old + scale * a;
                        // 下で捨てる係数は 0 になる (両側を緩めて捨てる分は数えない)
                        let residue = v.abs() > small && v.abs() <= crate::sparse::residue_top(old.abs() + (scale * a).abs());
                        let l = lost(old, scale, a, if v.abs() <= small { 0.0 } else { v }) + if residue && row_lo[row] == row_up[row] { v } else { 0.0 };
                        if l != 0.0 {
                            *d.0.entry(j).or_insert(0.0) += l;
                        }
                    }
                    for (side, t) in [(row_lo[row], &mut d.1), (row_up[row], &mut d.2)] {
                        if side.is_finite() {
                            *t += lost(side, scale, rhs, side + scale * rhs);
                        }
                    }
                    d.0.retain(|_, v| *v != 0.0);
                    let mut c = comb[row].clone();
                    for (&k, &v) in comb[e].iter().chain((noise[e] > 0.0).then_some((&e, &1.0))) {
                        *c.entry(k).or_insert(0.0) += scale * v;
                    }
                    c.retain(|_, v| *v != 0.0);
                    // 食い違いが行の許容を越え、今の行の大きさから見た見積もり (4 ε) でも足りないなら、行を緩めて LP を弱くするより書き換えない方がよい
                    let now = dev_err(row, &d, &c);
                    if now > domain::FEASTOL {
                        let coef: HashMap<usize, f64> = re.iter().copied().collect();
                        let mag = side(row_lo[row] + scale * rhs).max(side(row_up[row] + scale * rhs))
                            + r[row].iter().map(|(&j, &v)| fin((v + scale * coef.get(&j).copied().unwrap_or(0.0)).abs() * maxb(j))).sum::<f64>()
                            + re.iter().filter(|x| !r[row].contains_key(&x.0)).map(|&(j, a)| fin((scale * a).abs() * maxb(j))).sum::<f64>();
                        if now > 4.0 * f64::EPSILON * mag {
                            crate::presolve::rowerr::count(7);
                            continue;
                        }
                    }
                    comb[row] = c;
                    dev[row] = d;
                }
                rmin[row] = mn;
            }
            if let Some(o) = ops.as_deref_mut() {
                o.push((row, e, scale));
            }
            if let Some(er) = &mut errs {
                er[row] += scale.abs() * er[e];
            }
            if debug {
                eprintln!("MIP:   sparsify(highs) row {row} (len {}, [{}, {}]) by equation {e} (len {}, = {rhs}) x {scale}", r[row].len(), row_lo[row], row_up[row], re.len());
            }
            if row_lo[row].is_finite() {
                row_lo[row] += scale * rhs;
            }
            if row_up[row].is_finite() {
                row_up[row] += scale * rhs;
            }
            for &(j, a) in &re {
                let old = r[row].get(&j).copied().unwrap_or(0.0);
                let v = old + scale * a;
                // `small` を越える打ち消しの残り ([`crate::sparse::residue_top`]) も落とし、列の範囲での寄与の分だけ両側を緩める
                let residue = v.abs() > small && v.abs() <= crate::sparse::residue_top(old.abs() + (scale * a).abs());
                if residue && row_lo[row] < row_up[row] {
                    let t = fin(v.abs() * maxb(j));
                    row_lo[row] -= t;
                    row_up[row] += t;
                }
                if v.abs() <= small || residue {
                    if r[row].remove(&j).is_some() {
                        col_rows[j].remove(&row);
                    }
                } else if r[row].insert(j, v).is_none() {
                    col_rows[j].insert(row);
                }
            }
            if !changed[row] {
                count += 1;
                changed[row] = true;
            }
        }
    }
    if let Some(mode) = sign_mode {
        diag_log!("MIP: SPARSIFY_SIGN {mode}: {sg_ops} rewrites, {sg_ineq} on inequality rows, {sg_flip} flip a sign, {sg_mix} mix the signs, {count} rows changed, {sg_uni} both");
    }
    for (i, row) in r.into_iter().enumerate() {
        if changed[i] {
            let mut v: Vec<(usize, f64)> = row.into_iter().collect();
            v.sort_unstable_by_key(|x| x.0);
            if let Some(er) = &errs {
                // 1 列だけになった行は表に入れられないので、辺を誤差の分だけ緩める
                let t = crate::presolve::rowerr::tag(&v, er[i]);
                row_lo[i] -= t;
                row_up[i] += t;
            }
            if let Some(d) = dev.get(i) {
                let err = dev_err(i, d, &comb[i]);
                // 今の行の大きさから見た見積もり (4 ε) で足りる行は覚えない ([`crate::presolve::rowerr::Rewrite::note`] と同じ)
                let now = fin(row_lo[i].abs()).max(fin(row_up[i].abs())) + v.iter().map(|&(j, a)| fin(a.abs() * maxb(j))).sum::<f64>();
                if err > 4.0 * f64::EPSILON * now {
                    crate::presolve::rowerr::carry_small(&v, err);
                    // 1 列だけになった不等式はすぐ境界になり、誤差を引き継ぐ先がないので、辺を緩める
                    if v.len() == 1 && row_lo[i] < row_up[i] {
                        row_lo[i] -= err;
                        row_up[i] += err;
                    }
                }
            }
            rows[i] = v;
        }
    }
    count
}

/// 係数が定数倍の関係にある行をまとめる。各行を最初の係数で割った形で分類し、同じ形の行の
/// `base x` の範囲の共通部分を、最初の行 (元の倍率) の範囲制約 1 本にする。共通部分が空 (実行不能) なら
/// その組はまとめない (伝播・LP が検出する)。まとめた (消した) 行の数を返す。
fn merge_parallel_rows(rows: &mut Vec<Vec<(usize, f64)>>, row_lo: &mut Vec<f64>, row_up: &mut Vec<f64>) -> usize {
    use crate::fixhash::HashMap;
    /// 行の形: (列, 比の格子の値, 比の仮数を丸めた値)
    type RowForm = Vec<(usize, u64, u64)>;
    let m = rows.len();
    // 係数の比 v = a / s の鍵: 絶対 1e-12 の格子の値と、仮数を 40 ビットに丸めた値 (相対約 1e-12) の組。両方が合うときだけ同じ形とみなす。
    // - 格子の値は f64 のまま持つ。以前は `i64` に直していて、比が 9.2e6 を越えると最大値に張り付き、係数 1e7 と 9999998 の行を平行とみなして
    //   まとめていた (scripts/mip_fuzz_bigm.py の種 8012: 行の下側が 2 ゆるみ、最適値 65 の問題で 71 を最適と返した。analysis/wrongans_20261224)
    // - 最初の係数が大きい行 (1e7 y + x ...) では比が小さく、絶対の格子だけでは x の係数 1 と 1.000004 を見分けられない
    let ratio_key = |v: f64| -> Option<(u64, u64)> {
        let g = (v * 1e12).round() + 0.0; // -0 は 0 に揃える
        g.is_finite().then(|| (g.to_bits(), (v + 0.0).to_bits().wrapping_add(1 << 11) >> 12))
    };
    let key_of = |r: &[(usize, f64)]| -> Option<(RowForm, f64)> {
        let s = r.first()?.1;
        if s == 0.0 {
            return None;
        }
        let mut k: RowForm = r.iter().map(|&(j, a)| ratio_key(a / s).map(|(g, m)| (j, g, m))).collect::<Option<_>>()?;
        k.sort_unstable();
        Some((k, s))
    };
    // 形 -> (最初の行, その倍率, base x の下限, 上限)
    let mut groups: HashMap<RowForm, (usize, f64, f64, f64)> = HashMap::default();
    // 残す行の番号 -> 組の中の桁落ちした行の誤差の最大 (base x の尺度)。残す行の表の値は自分の分だけなので、消す行の辺を取ったら足りない
    let mut errs: HashMap<usize, f64> = HashMap::default();
    let mut keep = vec![true; m];
    let mut merged = 0usize;
    for i in 0..m {
        let Some((k, s)) = key_of(&rows[i]) else { continue };
        // row_lo <= s (base x) <= row_up -> base x の範囲
        let (bl, bu) = if s > 0.0 { (row_lo[i] / s, row_up[i] / s) } else { (row_up[i] / s, row_lo[i] / s) };
        match groups.entry(k) {
            std::collections::hash_map::Entry::Vacant(v) => {
                v.insert((i, s, bl, bu));
            }
            std::collections::hash_map::Entry::Occupied(mut g) => {
                let g = g.get_mut();
                let (nl, nu) = (g.2.max(bl), g.3.min(bu));
                if nl > nu + 1e-9 * (1.0 + nl.abs().max(nu.abs())) {
                    continue; // 実行不能な組はまとめない
                }
                g.2 = nl;
                g.3 = nu;
                let e = crate::presolve::rowerr::logic(&rows[i]) / s.abs();
                if e > 0.0 {
                    let v = errs.entry(g.0).or_insert(0.0);
                    *v = v.max(e);
                }
                keep[i] = false;
                merged += 1;
            }
        }
    }
    if merged == 0 {
        return 0;
    }
    for (_, (i, s, bl, bu)) in groups {
        let (lo, up) = if s > 0.0 { (bl * s, bu * s) } else { (bu * s, bl * s) };
        // 1 列だけの行は表に入らないので辺を緩める (等式は等式のまま残す)
        let t = errs.get(&i).map_or(0.0, |&e| crate::presolve::rowerr::rewritten(&rows[i], e * s.abs()));
        let t = if lo < up { t } else { 0.0 };
        row_lo[i] = lo - t;
        row_up[i] = up + t;
    }
    let mut k = 0;
    for i in 0..m {
        if keep[i] {
            rows.swap(k, i);
            row_lo.swap(k, i);
            row_up.swap(k, i);
            k += 1;
        }
    }
    rows.truncate(k);
    row_lo.truncate(k);
    row_up.truncate(k);
    merged
}

#[cfg(test)]
mod tests {
    /// [`super::half_pow`] (表引き) が `0.5f64.powi(n)` とビットで同じ (表の全部・表の外・負の n)
    #[test]
    fn half_pow_matches_powi() {
        for n in -40..5000i32 {
            assert_eq!(super::half_pow(n).to_bits(), 0.5f64.powi(n).to_bits(), "n = {n}");
        }
        for n in [i32::MIN, i32::MIN + 1, -1_000_000, 1_000_000, i32::MAX] {
            assert_eq!(super::half_pow(n).to_bits(), 0.5f64.powi(n).to_bits(), "n = {n}");
        }
    }

    /// 安全網 `ENOMOTO_MIP_FINALCHECK` ([`final_check`]): 元の問題で実行不能な解は返さず、最適と言わない (下界は残す)。実行可能な解はそのまま
    /// (fuzz_bigbound の rc 種 72 の形: 行 x0 − x1 <= 0 を x0 = 1、x1 = 0 で 1 破る解)
    #[test]
    fn final_check_drops_solutions_infeasible_in_the_original_problem() {
        let p = MipProblem::from_rows(vec![0.0; 2], vec![1.0; 2], vec![1.0, 1.0], 0.0, 1.0, vec![true; 2], vec![vec![(0, 1.0), (1, -1.0)]], vec![f64::NEG_INFINITY], vec![0.0]);
        let r = |status, x: Vec<f64>| solver::MipResult { status, objective: Some(x.iter().sum()), x: Some(x), best_bound: 0.5, nodes: 0, lp_iterations: 0 };
        let mut a = r(MipStatus::Optimal, vec![1.0, 0.0]);
        final_check(&p, &mut a, 1e-6);
        assert_eq!(a.status, MipStatus::NotSolved);
        assert!(a.x.is_none() && a.objective.is_none() && a.best_bound == 0.5);
        let mut b = r(MipStatus::TimeLimit, vec![1.0, 0.0]);
        final_check(&p, &mut b, 1e-6);
        assert_eq!(b.status, MipStatus::TimeLimit);
        assert!(b.x.is_none());
        let mut c = r(MipStatus::Optimal, vec![1.0, 1.0]);
        final_check(&p, &mut c, 1e-6);
        assert_eq!(c.status, MipStatus::Optimal);
        assert_eq!(c.x, Some(vec![1.0, 1.0]));
        // 連続列を解き直せば実行可能になる解 (n + y >= 1 を y = 0.5 で破る) は、直した点を返す。値が示した下界より悪くなるので「最適」は外す
        let p = MipProblem::from_rows(vec![0.0; 2], vec![1.0; 2], vec![1.0, 1.0], 0.0, 1.0, vec![true, false], vec![vec![(0, 1.0), (1, 1.0)]], vec![1.0], vec![f64::INFINITY]);
        let mut d = r(MipStatus::Optimal, vec![0.0, 0.5]);
        final_check(&p, &mut d, 1e-6);
        assert_eq!(d.status, MipStatus::NotSolved);
        assert!((d.objective.unwrap() - 1.0).abs() < 1e-6 && d.best_bound == 0.5 && p.is_feasible(d.x.as_ref().unwrap(), 1e-6));
        let mut e = r(MipStatus::Optimal, vec![0.0, 0.5]);
        final_check(&p, &mut e, 0.6);
        assert_eq!(e.status, MipStatus::Optimal);
    }

    /// 右辺 2.3e11 の行は 57 足りなければ満たされない (相対の許容 1e-9 では 230 の内。fuzz_smallcoef 種 9340343 の 0.3.9 の誤答)。丸めの分の足りなさや、
    /// 右辺の小さい行の 1e-9 の足りなさは今までどおり捨てる
    #[test]
    fn a_big_row_short_by_units_is_not_redundant() {
        let rows = |b: f64, d: f64| (vec![vec![(0usize, 1.0), (1, -d)]], vec![b], vec![f64::INFINITY]);
        let left = |b: f64, d: f64| {
            let (r, lo, up) = rows(b, d);
            let q = MipProblem::from_rows(vec![b, 0.0], vec![b, 1.0], vec![0.0, -1.0], 0.0, 1.0, vec![false, true], r, lo, up);
            drop_redundant_rows(q, false).m
        };
        assert_eq!(left(2.3e11, 57.0), 1);
        assert_eq!(left(2.3e11, 1e-5), 0);
        assert_eq!(left(100.0, 1e-8), 0);
        assert_eq!(left(100.0, 1e-3), 1);
        // 4e15 の行では丸めの幅が 1 を越えるが、整数だけの行の 1 の不足は残す (連続列があれば幅の内)
        let unit = |int0: bool| {
            let q = MipProblem::from_rows(vec![4.0, 0.0], vec![4.0, 1.0], vec![0.0, -1.0], 0.0, 1.0, vec![int0, true], vec![vec![(0, 1e15), (1, -1.0)]], vec![4e15], vec![f64::INFINITY]);
            drop_redundant_rows(q, false).m
        };
        assert_eq!((unit(true), unit(false)), (1, 0));
    }

    /// [`Part::without`] の部分は、与えた選び方だけを除き、ほかの選び方をちょうど 1 度ずつ含む (分けた部分をもう 1 度分けても同じ)
    #[test]
    fn parts_cover_every_other_choice_once() {
        let (lo, up, is_int) = (vec![0.0, -1.0, 0.0, 2.0, 0.0], vec![3.0, 1.0, 1.0, 2.0, 9.5], [true, true, true, true, false]);
        let choices: Vec<Vec<f64>> = (0..24).map(|k| vec![(k % 4) as f64, (k / 4 % 3) as f64 - 1.0, (k / 12) as f64, 2.0, 0.5]).collect();
        let has = |q: &Part, x: &[f64]| (0..5).all(|j| q.lo[j] <= x[j] && x[j] <= q.up[j]) && q.rows.iter().all(|(r, b)| r.iter().map(|&(j, c)| c * x[j]).sum::<f64>() >= *b);
        for x in &choices {
            let parts = Part { lo: lo.clone(), up: up.clone(), rows: Vec::new() }.without(&is_int, x).unwrap();
            for y in &choices {
                assert_eq!(parts.iter().filter(|q| has(q, y)).count(), (x != y) as usize, "{x:?} {y:?}");
            }
            for (k, part) in parts.iter().enumerate() {
                let Some(y) = choices.iter().find(|y| has(part, y)) else { continue };
                let rest = part.clone().without(&is_int, y).unwrap();
                for z in choices.iter().filter(|z| has(part, z)) {
                    assert_eq!(rest.iter().filter(|q| has(q, z)).count(), (y != z) as usize, "{x:?} part {k} {y:?} {z:?}");
                }
            }
        }
    }

    /// 返す直前の守り ([`best_guard`]): 控えた解が本当に良ければ「最適」を取り消し、大きい値の打ち消しの丸めの幅を使って良く見えているだけなら
    /// 取り消さない。問題は min y, u - v + 0.01 y >= 0.01, u <= v (0 <= u, v <= 1e8, 0 <= y <= 10、ほかに 0-1 の列が 1 本)、最適は y = 1
    #[test]
    fn best_guard_cancels_only_wrong_proofs() {
        let inf = f64::INFINITY;
        let rows = vec![vec![(1, 1.0), (2, -1.0), (3, 0.01)], vec![(1, 1.0), (2, -1.0)]];
        let is_int = vec![true, false, false, false];
        let p = MipProblem::from_rows(vec![0.0; 4], vec![1.0, 1e8, 1e8, 10.0], vec![0.0, 0.0, 0.0, 1.0], 0.0, 1.0, is_int, rows, vec![0.01, -inf], vec![inf, 0.0]);
        let guard = |id: u64, y: f64, kept: &[f64]| {
            let params = MipParams { chain_id: id, ..Default::default() };
            origchk::keep_best(id, &p, kept, kept[3]);
            let r = solver::MipResult { status: MipStatus::Optimal, x: Some(vec![0.0, 0.0, 0.0, y]), objective: Some(y), best_bound: y, nodes: 0, lp_iterations: 0 };
            let r = best_guard(&p, r, &params, false);
            assert!(origchk::take_best(id).is_none());
            r
        };
        // 控えのほうが本当に良い: 結論なしにして、控えた点を返す
        let kept = [1.0, 0.0, 0.0, 1.0];
        let a = guard(u64::MAX - 1, 2.0, &kept);
        assert_eq!((a.status, a.objective, a.x), (MipStatus::NotSolved, Some(1.0), Some(kept.to_vec())));
        assert!(a.best_bound <= 1.0);
        // 控えは行を 2e-7 破る (許容 1e-6 と丸めの幅 3.6e-7 の内) ので良く見えるだけ: 元のまま (`BESTGUARD=1` では取り消していた)
        let b = guard(u64::MAX - 2, 1.0, &[1.0, 1e8, 1e8, 1.0 - 2e-5]);
        assert_eq!((b.status, b.objective, b.best_bound), (MipStatus::Optimal, Some(1.0), 1.0));
        assert_eq!(b.x, Some(vec![0.0, 0.0, 0.0, 1.0]));
    }

    /// 相対ギャップを指定した「最適」は、返す値を分母にしたギャップの内で控えた解に負けていても取り消さず、控えた解を返す。越えて負けていれば取り消す
    #[test]
    fn best_guard_measures_the_gap_at_the_returned_value() {
        let p = MipProblem::from_rows(vec![0.0], vec![30.0], vec![1.0], 0.0, 1.0, vec![true], vec![vec![(0, 1.0)]], vec![5.0], vec![f64::INFINITY]);
        let guard = |id: u64, kept: f64| {
            let params = MipParams { chain_id: id, rel_gap: 0.5, ..Default::default() };
            origchk::keep_best(id, &p, &[kept], kept);
            let r = solver::MipResult { status: MipStatus::Optimal, x: Some(vec![18.0]), objective: Some(18.0), best_bound: 9.0, nodes: 0, lp_iterations: 0 };
            let r = best_guard(&p, r, &params, false);
            (r.status, r.objective, r.best_bound)
        };
        assert_eq!(guard(u64::MAX - 3, 11.0), (MipStatus::Optimal, Some(11.0), 9.0));
        assert_eq!(guard(u64::MAX - 4, 9.0), (MipStatus::Optimal, Some(9.0), 9.0));
        assert_eq!(guard(u64::MAX - 5, 8.0), (MipStatus::NotSolved, Some(8.0), f64::NEG_INFINITY));
    }

    /// 利用者の打ち切り値より良くない解は返さない ([`patch_user_cutoff`]、analysis/ti6_20261124 の再現: misc07 に打ち切り値 1000 を与えると
    /// 3670 を「最適」と返していた)。最適で終わっていれば「実行不能 (打ち切り値より良い解はない)」、時間切れなら解なし、良い解はそのまま。
    #[test]
    fn user_cutoff_drops_solutions_not_better_than_it() {
        let r = |status, z: Option<f64>| solver::MipResult { status, x: z.map(|_| vec![1.0]), objective: z, best_bound: 1425.0, nodes: 0, lp_iterations: 0 };
        let a = patch_user_cutoff(r(MipStatus::Optimal, Some(3670.0)), 1000.0, false);
        assert_eq!(a.status, MipStatus::Infeasible);
        assert!(a.x.is_none() && a.objective.is_none() && a.best_bound == f64::INFINITY);
        let b = patch_user_cutoff(r(MipStatus::TimeLimit, Some(41160.0)), 28290.02829, false);
        assert_eq!(b.status, MipStatus::TimeLimit);
        assert!(b.x.is_none() && b.objective.is_none() && b.best_bound == 1425.0);
        // 打ち切り値と同じ値 (余裕の内) も返さない
        let c = patch_user_cutoff(r(MipStatus::Optimal, Some(1000.0)), 1000.0, false);
        assert_eq!(c.status, MipStatus::Infeasible);
        // 打ち切り値より良い解・打ち切り値なし (既定) はそのまま
        let d = patch_user_cutoff(r(MipStatus::Optimal, Some(2810.0)), 2810.5, false);
        assert_eq!(d.status, MipStatus::Optimal);
        assert_eq!(d.objective, Some(2810.0));
        let e = patch_user_cutoff(r(MipStatus::Optimal, Some(3670.0)), f64::INFINITY, false);
        assert_eq!(e.status, MipStatus::Optimal);
        assert_eq!(e.objective, Some(3670.0));
    }

    use super::*;

    /// TREE2_FORCEQ ([`tree2_forceq_rows`]): 本当に強制される行 (`x_a + x_b = 1000 y`、x_a・x_b ∈ [0, 500]) は 2 項等式を作り、
    /// 上限との差が小さいだけの行 (x_b の上限 1.002e-6、unitcal_7 の DUALEQ の後の行) は作らない (作ると y = 1, x_b = 0 の点を切る)
    #[test]
    fn tree2_forceq_rejects_near_forcing_rows() {
        let rows = vec![vec![(0, -1000.0), (1, 1.0), (2, 1.0)]];
        let is_int = vec![true, false, false];
        let eqs = tree2_forceq_rows(&rows, &[0.0], &[0.0], &[0.0, 0.0, 0.0], &[1.0, 500.0, 500.0], &is_int);
        assert_eq!(eqs.len(), 2);
        assert!(eqs.iter().all(|(r, rhs)| *rhs == 0.0 && r.contains(&(0, -500.0))));
        let eqs = tree2_forceq_rows(&rows, &[0.0], &[0.0], &[0.0, 0.0, 0.0], &[1.0, 1000.0, 1.001999987900842e-06], &is_int);
        assert!(eqs.is_empty(), "{eqs:?}");
        // 境界が余裕 1e-9 だけ広がった `x = a y` からは作らない (元の行に代入すると `1e-9 y = 1e-9` が残って y = 1 に決まる)
        let rows = vec![vec![(0, -0.0041), (1, 1.0)]];
        let eqs = tree2_forceq_rows(&rows, &[0.0], &[0.0], &[0.0, -1e-9], &[1.0, 0.0041 + 1e-9], &[true, false]);
        assert!(eqs.is_empty(), "{eqs:?}");
    }

    /// FORCEQ_INT ([`forceq_int_rows`]): `x0 + x1 + x2 - 3 y = 0` (0-1 列) は x ごとに `x - y = 0`。`x0 - x1 + 2 y = 1`
    /// (y = 0 で x0 - x1 = 1 → x0 = 1・x1 = 0、y = 1 で -1 → x0 = 0・x1 = 1) は `x0 + y = 1`・`x1 - y = 0`。
    /// 強制されない行 (`x0 + x1 - y = 0`) からは作らない
    #[test]
    fn forceq_int_rows_ties_columns_to_the_binary() {
        let is_int = vec![true; 4];
        let (lo, up) = (vec![0.0; 4], vec![1.0; 4]);
        let rows = vec![vec![(0, 1.0), (1, 1.0), (2, 1.0), (3, -3.0)]];
        let eqs = forceq_int_rows(&rows, &[0.0], &[0.0], &lo, &up, &is_int, &[]);
        assert_eq!(eqs, vec![(vec![(0, 1.0), (3, -1.0)], 0.0), (vec![(1, 1.0), (3, -1.0)], 0.0), (vec![(2, 1.0), (3, -1.0)], 0.0)]);
        let rows = vec![vec![(0, 1.0), (1, -1.0), (3, 2.0)]];
        let eqs = forceq_int_rows(&rows, &[1.0], &[1.0], &lo, &up, &is_int, &[]);
        assert_eq!(eqs, vec![(vec![(0, 1.0), (3, 1.0)], 1.0), (vec![(1, 1.0), (3, -1.0)], 0.0)]);
        let rows = vec![vec![(0, 1.0), (1, 1.0), (3, -1.0)]];
        assert!(forceq_int_rows(&rows, &[0.0], &[0.0], &lo, &up, &is_int, &[]).is_empty());
    }

    /// 後処理した解を境界に収める ([`postsolve_clip`]): 費用の大きい列が許容誤差の中で下限 0 を下回る (-1.2e-8) と目的値が
    /// 0.012 下がる (binkar10_1)。収めると目的値は正しい値に戻る。収めると行を許容誤差を越えて破る解は収めない
    #[test]
    fn postsolve_clip_moves_columns_into_bounds() {
        // x0 + x1 = 1、x1 は費用 1e6 の罰金の列 (下限 0)
        let p = MipProblem::from_rows(vec![0.0, 0.0], vec![1.0, f64::INFINITY], vec![1.0, 1e6], 0.0, 1.0, vec![false, false], vec![vec![(0, 1.0), (1, 1.0)]], vec![1.0], vec![1.0]);
        let mut x = vec![1.0 + 1.2e-8, -1.2e-8];
        assert!(p.is_feasible(&x, 1e-6));
        assert!(p.objective(&x) < 1.0 - 0.01);
        postsolve_clip(&p, &mut x, false);
        assert_eq!(x, vec![1.0, 0.0]);
        assert!((p.objective(&x) - 1.0).abs() < 1e-12);
        // 収めると行が 1.5e-6 破れる (許容誤差 1e-6 を越える): 収めない
        let p2 = MipProblem::from_rows(vec![0.0, 0.0], vec![2.0, f64::INFINITY], vec![1.0, 1e6], 0.0, 1.0, vec![false, false], vec![vec![(0, 1.0), (1, 1.0)]], vec![1.0], vec![1.0]);
        let mut y = vec![1.0 + 1.5e-6, -5e-7];
        assert!(p2.is_feasible(&y, 1e-6));
        assert!(!p2.is_feasible(&[1.0 + 1.5e-6, 0.0], 1e-6));
        let y0 = y.clone();
        postsolve_clip(&p2, &mut y, false);
        assert_eq!(y, y0);
    }

    /// クリーク行の拡張: `x0 + x1 <= 1` に、x0・x1 の両方と衝突する x2 (`x0 + x2 <= 1`・`x1 + x2 <= 1`) を加え、
    /// 拡張した行に含まれる 2 本の行は消す。x3 は x1 とだけ衝突するので加えない。否定の文字 (`x4 - x5 <= 0` は
    /// `x4 + (1 - x5) <= 1`) も扱う
    #[test]
    fn extend_clique_rows_adds_common_neighbors() {
        let rows = vec![vec![(0, 1.0), (1, 1.0)], vec![(0, 1.0), (2, 1.0)], vec![(1, 1.0), (2, 1.0)], vec![(1, 1.0), (3, 1.0)], vec![(4, 1.0), (5, -1.0)], vec![(4, 1.0), (6, 1.0)], vec![(5, -1.0), (6, 1.0)]];
        let m = rows.len();
        let p = MipProblem::from_rows(vec![0.0; 7], vec![1.0; 7], vec![-1.0; 7], 0.0, 1.0, vec![true; 7], rows, vec![f64::NEG_INFINITY; m], vec![1.0, 1.0, 1.0, 1.0, 0.0, 1.0, 0.0]);
        let q = extend_clique_rows(p, false);
        let has = |r: &[(usize, f64)], up: f64| (0..q.m).any(|i| q.rows[i] == r && q.row_up[i] == up);
        assert!(has(&[(0, 1.0), (1, 1.0), (2, 1.0)], 1.0));
        assert!(has(&[(1, 1.0), (3, 1.0)], 1.0));
        // x4 + (1 - x5) + x6 <= 1  <=>  x4 - x5 + x6 <= 0
        assert!(has(&[(4, 1.0), (5, -1.0), (6, 1.0)], 0.0));
        assert_eq!(q.m, 3);
        // 整数解は変わらない: 元の行を満たす点は拡張後も満たす (全列挙)
        for mask in 0u32..128 {
            let x: Vec<f64> = (0..7).map(|j| ((mask >> j) & 1) as f64).collect();
            let orig_ok = [x[0] + x[1], x[0] + x[2], x[1] + x[2], x[1] + x[3], x[4] + x[6]].iter().all(|&v| v <= 1.0) && x[4] - x[5] <= 0.0 && x[6] - x[5] <= 0.0;
            assert_eq!(orig_ok, q.is_feasible(&x, 1e-9), "{x:?}");
        }
    }

    /// `ENOMOTO_MIP_VUBAGG`: 末尾の桁だけ違う係数の行 `s x - s' y <= 0` で x = y とまとめたとき、打ち消しの残りが y を固定しない
    #[test]
    fn vub_dual_agg_drops_cancelled_coefficients() {
        let (s, t) = (0.06666666666666667, 0.06666666666666665);
        assert!(s > t);
        let p = MipProblem::from_rows(vec![0.0; 3], vec![1.0; 3], vec![-4.0, 0.0, 1.0], 0.0, 1.0, vec![true; 3], vec![vec![(0, s), (1, -t)], vec![(1, 1.0), (2, 1e-10)]], vec![f64::NEG_INFINITY; 2], vec![0.0, 1.0]);
        let pairs = vub_dual_agg_pairs(&p);
        assert_eq!(pairs, vec![(0, 1, false)]);
        let q = vub_dual_agg_problem(&p, &pairs);
        assert!(q.rows[0].is_empty());
        // まとめていない小さい係数はそのまま
        assert_eq!(q.rows[1], vec![(1, 1.0), (2, 1e-10)]);
        assert!(q.is_feasible(&[0.0, 1.0, 0.0], 1e-9));
        // 係数が全部小さい行: 打ち消しでない係数 (4e-10 - 2e-10) は落とさず、組にもしない
        let t = MipProblem::from_rows(vec![0.0; 3], vec![1.0; 3], vec![-4.0, 0.0, -1.0], 0.0, 1.0, vec![true; 3], vec![vec![(0, 4e-10), (1, -2e-10)], vec![(2, 1.0), (1, 1.0)]], vec![f64::NEG_INFINITY; 2], vec![0.0, 1.0]);
        assert!(vub_dual_agg_pairs(&t).is_empty());
        assert_eq!(vub_dual_agg_problem(&t, &pairs).rows[0].len(), 1);
    }

    /// 試作 `ENOMOTO_MIP_CLQUNIT` の `a`: 係数の大きさが (末尾の桁を除いて) 揃った行だけが ±1 になり、0-1 点の可否は変わらない
    #[test]
    fn unit_integer_rows_keeps_points() {
        let t = 1.0 / 15.0;
        let inf = f64::INFINITY;
        let old = vec![vec![(0, t), (1, -(t - 1e-17))], vec![(0, 0.3), (1, 0.3), (2, 0.3)], vec![(0, -0.7), (2, -0.7)], vec![(0, 0.3), (1, 0.3001)], vec![(0, 0.5), (2, -0.5)]];
        let (l0, u0) = (vec![-inf, -inf, -1.0, -inf, 0.0], vec![0.0, 0.7, inf, 0.3, 0.0]);
        let (mut rows, mut l, mut u) = (old.clone(), l0.clone(), u0.clone());
        assert_eq!(unit_integer_rows(&mut rows, &mut l, &mut u, &[0.0; 3], &[1.0; 3], &[true; 3]), 3);
        assert_eq!((rows[0].clone(), u[0]), (vec![(0, 1.0), (1, -1.0)], 0.0));
        assert_eq!((rows[1].clone(), u[1]), (vec![(0, 1.0), (1, 1.0), (2, 1.0)], 2.0));
        assert_eq!((rows[2].clone(), l[2]), (vec![(0, -1.0), (2, -1.0)], -1.0));
        assert_eq!((&rows[3], &rows[4]), (&old[3], &old[4]));
        for mask in 0u32..8 {
            let ok = |r: &[(usize, f64)], l: f64, u: f64| {
                let a: f64 = r.iter().map(|&(j, v)| v * ((mask >> j) & 1) as f64).sum();
                a >= l - 1e-9 && a <= u + 1e-9
            };
            for i in 0..5 {
                assert_eq!(ok(&old[i], l0[i], u0[i]), ok(&rows[i], l[i], u[i]), "行 {i} 点 {mask:b}");
            }
        }
        // 範囲が無限の列は、大きさが厳密に揃っているときだけ
        let (mut r, mut l, mut u) = (vec![vec![(0, 0.1), (1, 0.1 + 1e-16)], vec![(0, 0.1), (1, -0.1)]], vec![-inf; 2], vec![0.5; 2]);
        assert_eq!(unit_integer_rows(&mut r, &mut l, &mut u, &[0.0; 2], &[inf; 2], &[true; 2]), 1);
        assert_eq!((r[1].clone(), u[1]), (vec![(0, 1.0), (1, -1.0)], 5.0));
    }

    /// 試作 `ENOMOTO_MIP_CLQUNIT` の `b`: x0 + x1 <= 1、x <= y4 <= y3 <= y2 のとき、x の行に足す文字は番号の小さい ¬y2 でなく ¬y4
    #[test]
    fn strongest_lit_follows_the_chain() {
        let rows = vec![vec![(0, 1.0), (1, 1.0)], vec![(0, 1.0), (4, -1.0)], vec![(1, 1.0), (4, -1.0)], vec![(4, 1.0), (3, -1.0)], vec![(3, 1.0), (2, -1.0)]];
        let g = clique::CliqueGraph::build(5, &rows, &[f64::NEG_INFINITY; 5], &[1.0, 0.0, 0.0, 0.0, 0.0], &[true; 5], &[0.0; 5], &[1.0; 5]);
        let (v, mut w) = (vec![5, 7, 9], 0);
        assert_eq!(strongest_lit(&g, &v, 0, false, &mut w), 2);
        assert_eq!(strongest_lit(&g, &v, 2, false, &mut w), 2);
    }

    /// `ENOMOTO_MIP_CLQEXT_KNAP` の本体: ナップサック行から取り出すクリーク行は、元の行を満たすどの 0-1 点でも満たされる (全列挙)
    #[test]
    fn knapsack_clique_rows_are_valid() {
        // 5 x0 + 4 x1 + 4 x2 + 2 x3 + x4 <= 7 (x0..x2 がクリーク)、3 x0 - 3 x5 + 3 x6 + x3 >= -1 (<= の向きで -3 x0 + 3 x5 - 3 x6 - x3 <= 1)
        let rows = vec![vec![(0, 5.0), (1, 4.0), (2, 4.0), (3, 2.0), (4, 1.0)], vec![(0, 3.0), (3, 1.0), (5, -3.0), (6, 3.0)]];
        let (lo, up) = (vec![f64::NEG_INFINITY, -1.0], vec![7.0, f64::INFINITY]);
        let bin = vec![true; 7];
        let out = knapsack_clique_rows(&rows, &lo, &up, &bin, &[0.0; 7], &[1.0; 7]);
        assert!(out.iter().any(|(r, u)| r == &[(0, 1.0), (1, 1.0), (2, 1.0)] && *u == 1.0), "{out:?}");
        assert!(!out.is_empty());
        for mask in 0u32..128 {
            let x: Vec<f64> = (0..7).map(|j| ((mask >> j) & 1) as f64).collect();
            let act = |r: &[(usize, f64)]| r.iter().map(|&(j, a)| a * x[j]).sum::<f64>();
            let ok = (0..2).all(|i| act(&rows[i]) >= lo[i] - 1e-9 && act(&rows[i]) <= up[i] + 1e-9);
            if ok {
                for (r, u) in &out {
                    assert!(act(r) <= u + 1e-9, "{x:?} {r:?} {u}");
                }
            }
        }
    }

    /// クリーク行の拡張は、このスレッドの止めの合図 ([`presolve_stop`]) が立っていれば何も変えずに戻る
    /// (木の従のスレッドのサブ MIP の前処理が、主の止めの合図の後も回り続けないように)
    #[test]
    fn extend_clique_rows_stops_on_halt() {
        let rows = vec![vec![(0, 1.0), (1, 1.0)], vec![(0, 1.0), (2, 1.0)], vec![(1, 1.0), (2, 1.0)]];
        let m = rows.len();
        let p = MipProblem::from_rows(vec![0.0; 3], vec![1.0; 3], vec![-1.0; 3], 0.0, 1.0, vec![true; 3], rows, vec![f64::NEG_INFINITY; m], vec![1.0; m]);
        let flag = std::sync::Arc::new(std::sync::atomic::AtomicBool::new(true));
        let q = crate::cancel::with_halt(Some(flag), || extend_clique_rows(p.clone(), false));
        assert_eq!(q.rows, p.rows);
        assert_eq!(q.m, 3);
        // 合図がなければ拡張する
        assert_eq!(extend_clique_rows(p, false).m, 1);
    }

    /// 上限側と下限側 (符号の逆の倍) の行が範囲制約 1 本にまとまること
    #[test]
    fn bigm_cycle_rows_keep_every_order() {
        // 仕事 3 つ (処理時間 1〜3) を 1 台の機械に並べる。対ごとに、1 つの y の形 (0-1 と 1-2) と 2 つの y の形 (0-2) を混ぜる。
        // 足した節 (2 つ・3 つ) が、6 通りの並べ方のどれに対応する y の値も切らないこと
        let p_t = [1.0, 2.0, 3.0];
        let big = 100.0;
        // 列: s0 s1 s2 (連続)、y01 (0 が先なら 1)、y12、y02a (0 が先)、y02b (2 が先)
        let (lo, up) = (vec![0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0], vec![50.0, 50.0, 50.0, 1.0, 1.0, 1.0, 1.0]);
        let is_int = vec![false, false, false, true, true, true, true];
        let mut rows = Vec::new();
        let (mut rlo, mut rup) = (Vec::new(), Vec::new());
        // 1 つの y の形: s_i + p_i ≤ s_j + M(1 − y)、s_j + p_j ≤ s_i + M y
        for &(i, j, y) in &[(0usize, 1usize, 3usize), (1, 2, 4)] {
            rows.push(vec![(i, 1.0), (j, -1.0), (y, big)]);
            rlo.push(f64::NEG_INFINITY);
            rup.push(big - p_t[i]);
            rows.push(vec![(j, 1.0), (i, -1.0), (y, -big)]);
            rlo.push(f64::NEG_INFINITY);
            rup.push(-p_t[j]);
        }
        // 2 つの y の形 (2 本目は ≥ の向き)
        rows.push(vec![(0, 1.0), (2, -1.0), (5, big)]);
        rlo.push(f64::NEG_INFINITY);
        rup.push(big - p_t[0]);
        rows.push(vec![(0, 1.0), (2, -1.0), (6, -big)]);
        rlo.push(p_t[2] - big);
        rup.push(f64::INFINITY);
        let n = 7;
        let p = MipProblem::from_rows(lo, up, vec![0.0; n], 0.0, 1.0, is_int, rows.clone(), rlo, rup);
        let (q, n2, n3) = bigm_cycle_problem(&p, "23").expect("節が足される");
        assert!(n2 >= 1 && n3 >= 1, "2 つ {n2}、3 つ {n3}");
        for perm in [[0, 1, 2], [0, 2, 1], [1, 0, 2], [1, 2, 0], [2, 0, 1], [2, 1, 0]] {
            let pos = |k: usize| perm.iter().position(|&x| x == k).unwrap();
            let before = |a: usize, b: usize| if pos(a) < pos(b) { 1.0 } else { 0.0 };
            let x = [0.0, 0.0, 0.0, before(0, 1), before(1, 2), before(0, 2), before(2, 0)];
            for i in p.m..q.m {
                let a: f64 = q.rows[i].iter().map(|&(j, v)| v * x[j]).sum();
                assert!(a <= q.row_up[i] + 1e-9 && a >= q.row_lo[i] - 1e-9, "並べ方 {perm:?} を行 {:?} ≤ {} が切る", q.rows[i], q.row_up[i]);
            }
        }
        // 循環 0 → 1 → 2 → 0 (y01 = 1、y12 = 1、y02b = 1、y02a = 0) は 3 つの節で切られる
        let x = [0.0, 0.0, 0.0, 1.0, 1.0, 0.0, 1.0];
        assert!((p.m..q.m).any(|i| q.rows[i].iter().map(|&(j, v)| v * x[j]).sum::<f64>() > q.row_up[i] + 1e-9));
    }

    #[test]
    fn tighten_coefficients_saturates_cover_row() {
        // sum 21 y >= 2 (0-1) -> 2 y0 + 2 y1 + 2 y2 >= 2
        let mut rows = vec![vec![(0, 21.0), (1, 21.0), (2, 21.0)]];
        let (mut lo, mut up) = (vec![2.0], vec![f64::INFINITY]);
        let n = tighten_coefficients(&mut rows, &mut lo, &mut up, &[0.0; 3], &[1.0; 3], &[true; 3], false);
        assert_eq!(n, 3);
        assert_eq!(rows[0], vec![(0, 2.0), (1, 2.0), (2, 2.0)]);
        assert_eq!(lo[0], 2.0);
        // 最大公約数で割って y0 + y1 + y2 >= 1
        assert_eq!(normalize_integer_rows(&mut rows, &mut lo, &mut up, &[0.0; 3], &[1.0; 3], &[true; 3]), 1);
        assert_eq!(rows[0], vec![(0, 1.0), (1, 1.0), (2, 1.0)]);
        assert_eq!(lo[0], 1.0);
        // 3 x0 + 6 x1 <= 7 -> x0 + 2 x1 <= 2
        let mut r2 = vec![vec![(0, 3.0), (1, 6.0)]];
        let (mut l2, mut u2) = (vec![f64::NEG_INFINITY], vec![7.0]);
        assert_eq!(normalize_integer_rows(&mut r2, &mut l2, &mut u2, &[0.0; 2], &[1.0; 2], &[true; 2]), 1);
        assert_eq!(r2[0], vec![(0, 1.0), (1, 2.0)]);
        assert_eq!(u2[0], 2.0);
    }

    /// 右辺が 2^53 に近づくほど大きいと、前の段の丸めの 1 ulp (7.6e-6) が整数への丸めの余裕 1e-6 を越える。1 小さい整数に切り下げない
    /// (analysis/kumeu_cut_20261228)。小さい右辺の本物の端数は今までどおり切り下げる
    #[test]
    fn normalized_integer_row_keeps_a_large_side_off_by_one_ulp() {
        let inf = f64::INFINITY;
        let mut rows = vec![vec![(0, 647840000.0), (1, -1.0)], vec![(0, -647840000.0), (1, 1.0)], vec![(0, 1.0), (1, 1.0)]];
        let b = 64783999999.0f64;
        let (mut lo, mut up) = (vec![-inf, -b.next_down(), -inf], vec![b.next_down(), inf, 7.99]);
        normalize_integer_rows(&mut rows, &mut lo, &mut up, &[0.0; 2], &[1.0; 2], &[true, true]);
        assert_eq!((up[0], lo[1], up[2]), (b, -b, 7.0));
    }

    /// neos-3656078-kumeu の並べ替えの行: 誤差 1.76e-9 だけ緩めた `x + 1139886 z >= 1` を縮めた係数と右辺が 1e-10 食い違い、後の代入 `z = 1 - x` で
    /// `x >= 0.054` になって x = 0 の最適解を切った。`rounding` なら係数と右辺が揃い、x = 0 が残る (切のときは前の動きのまま)
    #[test]
    fn tightened_row_survives_a_later_substitution() {
        let b0 = -(1.0 - 1.762858081733043e-9);
        let (lo, up) = ([0.0; 2], [1.0; 2]);
        let d = b0 - (0.0 + -1139886.0);
        let run = |rounding| {
            let mut row = vec![(0, -1.0), (1, -1139886.0 + d)];
            let b = tightened_exactly(&mut row, &[(1, -1139886.0)], 1.0, b0, b0, &lo, &up, rounding);
            // z = 1 - x を代入した行 `(a0 - a1) x <= b - a1` の、x = 0 での破れ
            -(b - row[1].1)
        };
        assert!(run(false) > 9e-11);
        assert!(run(true) <= 0.0);
    }

    /// 許容誤差の範囲で冗長な行 (縮めた後の係数 `M - b` が許容誤差以下) は縮めない。uccase12 の再スタート後の問題の
    /// `x + y <= 1 - 1e-9` (x は 0-1、y は幅 1e-9 の連続列) を `2e-9 x + y <= 1e-9` にすると、x = 1 を厳密に切る
    #[test]
    fn tighten_coefficients_skips_rows_redundant_within_tolerance() {
        let mut rows = vec![vec![(0, 1.0), (1, 1.0)]];
        let (mut lo, mut up) = (vec![f64::NEG_INFINITY], vec![1.0 - 1e-9]);
        let n = tighten_coefficients(&mut rows, &mut lo, &mut up, &[0.0, 0.0], &[1.0, 1e-9], &[true, false], false);
        assert_eq!(n, 0);
        assert_eq!(rows[0], vec![(0, 1.0), (1, 1.0)]);
        assert_eq!(up[0], 1.0 - 1e-9);
        // `>=` の向き (符号を反転した行) も同じ
        let mut rows = vec![vec![(0, -1.0), (1, -1.0)]];
        let (mut lo, mut up) = (vec![-1.0 + 1e-9], vec![f64::INFINITY]);
        assert_eq!(tighten_coefficients(&mut rows, &mut lo, &mut up, &[0.0, 0.0], &[1.0, 1e-9], &[true, false], false), 0);
        // 越える分が許容誤差より大きければ以前どおり縮める: x + 0.25 y <= 1 (M - b = 0.25) -> 0.25 x + 0.25 y <= 0.25
        let mut rows = vec![vec![(0, 1.0), (1, 0.25)]];
        let (mut lo, mut up) = (vec![f64::NEG_INFINITY], vec![1.0]);
        assert_eq!(tighten_coefficients(&mut rows, &mut lo, &mut up, &[0.0, 0.0], &[1.0, 1.0], &[true, false], false), 1);
        assert_eq!(rows[0], vec![(0, 0.25), (1, 0.25)]);
        assert_eq!(up[0], 0.25);
    }

    /// 乱数の片側の行 (幅 1 の整数列と有界な連続列 1 本) で、係数の強化の前後で整数列の値の組ごとの
    /// 実行可能性 (連続列を最も有利な値に置いたとき) が変わらないことを総当たりで確かめる。
    #[test]
    fn tighten_coefficients_keeps_integer_feasible_set() {
        let mut seed = 99u64;
        let mut rnd = || {
            seed ^= seed << 13;
            seed ^= seed >> 7;
            seed ^= seed << 17;
            (seed >> 11) as f64 / (1u64 << 53) as f64
        };
        let mut total = 0;
        for _ in 0..3000 {
            let nb = 1 + (rnd() * 5.0) as usize;
            let n = nb + 1;
            let mut lo = vec![0.0; n];
            let mut up = vec![1.0; n];
            let mut is_int = vec![true; n];
            // 整数列の幅は 1-3 (0-1 型と一般整数)
            for j in 0..nb {
                lo[j] = (rnd() * 3.0).floor() - 1.0;
                up[j] = lo[j] + 1.0 + (rnd() * 3.0).floor();
            }
            is_int[nb] = false;
            lo[nb] = -2.0 * rnd();
            up[nb] = lo[nb] + 3.0 * rnd();
            let row: Vec<(usize, f64)> = (0..n).map(|j| (j, ((rnd() - 0.4) * 20.0).round())).filter(|&(_, a)| a != 0.0).collect();
            if row.is_empty() {
                continue;
            }
            let ge = rnd() < 0.5;
            let rhs = ((rnd() - 0.5) * 30.0).round();
            let (rl, ru) = if ge { (rhs, f64::INFINITY) } else { (f64::NEG_INFINITY, rhs) };
            let mut rows = vec![row.clone()];
            let (mut rlo, mut rup) = (vec![rl], vec![ru]);
            total += tighten_coefficients(&mut rows, &mut rlo, &mut rup, &lo, &up, &is_int, true);
            let feasible = |r: &[(usize, f64)], l: f64, u: f64, y: &[f64]| -> bool {
                // 連続列は [lo, up] の好きな値を取れる: 活動量の取りうる範囲が [l, u] と交わるか
                let mut a0 = 0.0;
                let mut ac = 0.0;
                for &(j, a) in r {
                    if j < nb {
                        a0 += a * y[j];
                    } else {
                        ac = a;
                    }
                }
                let (c1, c2) = (a0 + ac * lo[nb], a0 + ac * up[nb]);
                let (mn, mx) = (c1.min(c2), c1.max(c2));
                mx >= l - 1e-9 && mn <= u + 1e-9
            };
            // 整数列のすべての値の組 (各列 up - lo + 1 通り) を数え上げる
            let widths: Vec<usize> = (0..nb).map(|j| (up[j] - lo[j]) as usize + 1).collect();
            let combos: usize = widths.iter().product();
            for mut code in 0..combos {
                let y: Vec<f64> = (0..nb)
                    .map(|j| {
                        let v = lo[j] + (code % widths[j]) as f64;
                        code /= widths[j];
                        v
                    })
                    .collect();
                assert_eq!(feasible(&row, rl, ru, &y), feasible(&rows[0], rlo[0], rup[0], &y), "row {row:?} [{rl}, {ru}] -> {:?} [{}, {}], y {y:?}", rows[0], rlo[0], rup[0]);
            }
        }
        assert!(total > 100, "only {total} coefficients tightened");
    }

    /// 累積和の等式 `Σ_{j <= i} a x_j + y_i = b` (supportcase20 の形) は、隣の行との差へ鎖で疎化される。積もる丸めの見積もりが段ごとに倍になると
    /// 行が緩んで消える (2^60 倍) ので、元の丸めの定数倍に収まることと、疎化が見送られずに進むことを見る
    #[test]
    fn sparsify_error_does_not_grow_along_a_chain() {
        use crate::presolve::rowerr;
        for a in [3.0, 1.0 / 3.0] {
            let _scope = rowerr::Scope::enter();
            let m = 60;
            let mut rows: Vec<Vec<(usize, f64)>> = (0..m).map(|i| (0..=i).map(|j| (j, a)).chain([(m + i, 1.0)]).collect()).collect();
            let (mut lo, mut up) = (vec![7.0; m], vec![7.0; m]);
            let (n, nnz) = (2 * m, rows.iter().map(|r| r.len()).sum::<usize>());
            sparsify_rows_highs(&mut rows, &mut lo, &mut up, &vec![false; n], &vec![0.0; n], &vec![10.0; n], n, None, None);
            assert!(rows.iter().map(|r| r.len()).sum::<usize>() * 4 < nnz, "{rows:?}");
            let worst = rows.iter().map(|r| rowerr::small(r)).fold(0.0, f64::max);
            // 一番長い行の丸め (ε × 60 項 × 10 / 3 + 右辺) の数倍まで
            assert!(worst <= if a == 3.0 { 0.0 } else { 4.0 * f64::EPSILON * 210.0 }, "{a}: {worst:e}");
        }
    }

    #[test]
    fn sparsify_rows_subtracts_disjoint_equations() {
        // x0 + x1 = 1、x2 + x3 = 1 を x0 + x1 + x2 + x3 + x4 <= 3 から引くと x4 <= 1。等式の行は書き換えない
        let mut rows = vec![vec![(0, 1.0), (1, 1.0)], vec![(2, 1.0), (3, 1.0)], vec![(0, 1.0), (1, 1.0), (2, 1.0), (3, 1.0), (4, 1.0)], vec![(0, 2.0), (1, 3.0), (5, 1.0)]];
        let mut lo = vec![1.0, 1.0, f64::NEG_INFINITY, f64::NEG_INFINITY];
        let mut up = vec![1.0, 1.0, 3.0, 4.0];
        let k = sparsify_rows(&mut rows, &mut lo, &mut up, &[true; 6], 6);
        assert_eq!(rows[2], vec![(4, 1.0)]);
        assert_eq!(up[2], 1.0);
        assert_eq!(rows[0].len() + rows[1].len(), 4);
        // 2 x0 + 3 x1 + x5 <= 4: 倍率 2 で x0 を、3 で x1 を消せる (どちらも 1 列)。整数の倍率で 1 列減る
        assert_eq!(rows[3].len(), 2);
        assert_eq!(k, 2);
        // 整数の行で整数でない倍率は使わない: 2 x0 + 2 x1 + x5 <= 3 と 2 x0 + 2 x1 = 2 (倍率 1) は使い、
        // x0 + x1 + x5 <= 1 と 2 x0 + 2 x1 = 2 (倍率 1/2) は使わない
        let mut rows = vec![vec![(0, 2.0), (1, 2.0)], vec![(0, 1.0), (1, 1.0), (5, 1.0)]];
        let mut lo = vec![2.0, f64::NEG_INFINITY];
        let mut up = vec![2.0, 1.0];
        assert_eq!(sparsify_rows(&mut rows, &mut lo, &mut up, &[true; 6], 6), 0);
    }

    /// 支配による固定は最適値を変えない (小さな 0-1 問題を全部数えて比べる)
    #[test]
    fn dominated_binary_fixings_keep_optimum() {
        let mut seed = 12345u64;
        let mut rnd = |k: u64| {
            seed ^= seed << 13;
            seed ^= seed >> 7;
            seed ^= seed << 17;
            seed % k
        };
        let mut total_fixed = [0usize; 2];
        for _ in 0..2000 {
            let n = 6;
            let m = 1 + rnd(4) as usize;
            let mut rows = Vec::new();
            let (mut rlo, mut rup) = (Vec::new(), Vec::new());
            for _ in 0..m {
                let mut r: Vec<(usize, f64)> = Vec::new();
                for j in 0..n {
                    let (take, a) = (rnd(2) == 0, rnd(5) as f64 - 2.0);
                    if take && a != 0.0 {
                        r.push((j, a));
                    }
                }
                if r.len() < 2 {
                    r = vec![(0, 1.0), (1 + rnd(5) as usize, 1.0)];
                }
                let b = rnd(3) as f64;
                match rnd(3) {
                    0 => {
                        rlo.push(f64::NEG_INFINITY);
                        rup.push(b);
                    }
                    1 => {
                        rlo.push(b - 1.0);
                        rup.push(f64::INFINITY);
                    }
                    _ => {
                        rlo.push(b - 1.0);
                        rup.push(b + 1.0);
                    }
                }
                rows.push(r);
            }
            // 衝突を作るための集合詰め込み行
            rows.push(vec![(rnd(3) as usize, 1.0), (3 + rnd(3) as usize, 1.0)]);
            rlo.push(f64::NEG_INFINITY);
            rup.push(1.0);
            let cost: Vec<f64> = (0..n).map(|_| rnd(5) as f64 - 2.0).collect();
            let p = MipProblem::from_rows(vec![0.0; n], vec![1.0; n], cost, 0.0, 1.0, vec![true; n], rows, rlo, rup);
            let best = |lo: &[f64], up: &[f64]| -> f64 {
                let mut z = f64::INFINITY;
                for mask in 0..(1u32 << n) {
                    let x: Vec<f64> = (0..n).map(|j| ((mask >> j) & 1) as f64).collect();
                    if (0..n).all(|j| x[j] >= lo[j] && x[j] <= up[j]) && p.is_feasible(&x, 1e-9) {
                        z = z.min(p.objective(&x));
                    }
                }
                z
            };
            for pred in [false, true] {
                let fix = dominated_binary_fixings_with(&p, pred);
                let (mut lo, mut up) = (p.col_lo.clone(), p.col_up.clone());
                for &(j, v) in &fix {
                    lo[j] = v;
                    up[j] = v;
                }
                total_fixed[pred as usize] += fix.len();
                assert_eq!(best(&p.col_lo, &p.col_up), best(&lo, &up), "fixings {fix:?} (pred {pred}) change the optimum: rows {:?} lo {:?} up {:?} cost {:?}", p.rows, p.row_lo, p.row_up, p.cost);
            }
        }
        // 予測の境界 (pred) は固定を増やす
        assert!(total_fixed[0] > 0 && total_fixed[1] > total_fixed[0], "{total_fixed:?}");
    }

    /// 双対の推論による連続列の上限 ([`dual_bound_tightening`]) は最適解を落とさない: 0-1 列 x と罰則の連続列 w
    /// (`a x - w <= b`、費用は正) の問題で、総当たりの最適解 (w = max(0, a x - b) の最小) が締めた境界の中にある
    /// 双対の推論による境界 ([`dual_bound_tightening2`]、整数列も) は最適値を変えない: 列 4 本 (整数 0..3)、
    /// 片側・両側の行のある小さな問題で、締めた箱の総当たりの最適値が元の箱の最適値と同じ
    #[test]
    fn dual_bound_tightening2_keeps_optimum() {
        let mut seed = 4242u64;
        let mut rnd = |k: u64| {
            seed ^= seed << 13;
            seed ^= seed >> 7;
            seed ^= seed << 17;
            seed % k
        };
        let mut tightened = 0;
        for _ in 0..3000 {
            let n = 4;
            let m = 1 + rnd(3) as usize;
            let (mut rows, mut rlo, mut rup) = (Vec::new(), Vec::new(), Vec::new());
            for _ in 0..m {
                let r: Vec<(usize, f64)> = (0..n).filter_map(|j| { let a = rnd(7) as f64 - 3.0; (a != 0.0).then_some((j, a)) }).collect();
                if r.is_empty() {
                    continue;
                }
                let b = rnd(9) as f64 - 2.0;
                match rnd(3) {
                    0 => { rlo.push(f64::NEG_INFINITY); rup.push(b); }
                    1 => { rlo.push(b); rup.push(f64::INFINITY); }
                    _ => { rlo.push(b); rup.push(b + rnd(3) as f64); }
                }
                rows.push(r);
            }
            let cost: Vec<f64> = (0..n).map(|_| rnd(5) as f64 - 2.0).collect();
            let p = MipProblem::from_rows(vec![0.0; n], vec![3.0; n], cost, 0.0, 1.0, vec![true; n], rows, rlo, rup);
            let best = |lo: &[f64], up: &[f64]| -> f64 {
                let mut z = f64::INFINITY;
                for code in 0..4u32.pow(n as u32) {
                    let x: Vec<f64> = (0..n).map(|j| ((code / 4u32.pow(j as u32)) % 4) as f64).collect();
                    if (0..n).all(|j| x[j] >= lo[j] && x[j] <= up[j]) && p.is_feasible(&x, 1e-9) {
                        z = z.min(p.objective(&x));
                    }
                }
                z
            };
            let (mut lo, mut up) = (p.col_lo.clone(), p.col_up.clone());
            tightened += dual_bound_tightening2(&p.rows, &p.row_lo, &p.row_up, &p.cols, &p.cost, &p.is_int, &mut lo, &mut up);
            assert_eq!(best(&p.col_lo, &p.col_up), best(&lo, &up), "bounds {lo:?} {up:?} change the optimum: rows {:?} lo {:?} up {:?} cost {:?}", p.rows, p.row_lo, p.row_up, p.cost);
        }
        assert!(tightened > 0);
    }

    #[test]
    fn dual_bound_tightening_keeps_optimum() {
        let mut seed = 777u64;
        let mut rnd = |k: u64| {
            seed ^= seed << 13;
            seed ^= seed >> 7;
            seed ^= seed << 17;
            seed % k
        };
        let mut tightened = 0;
        for _ in 0..500 {
            let (nb, nw) = (5usize, 2usize);
            let n = nb + nw;
            let mut rows = Vec::new();
            let (mut rlo, mut rup) = (Vec::new(), Vec::new());
            for w in 0..nw {
                // 罰則の行: Σ a x - w <= b (w を増やすと楽になる)
                let mut r: Vec<(usize, f64)> = Vec::new();
                for j in 0..nb {
                    if rnd(2) == 0 {
                        let a = 1.0 + rnd(4) as f64;
                        r.push((j, a));
                    }
                }
                r.push((nb + w, -1.0));
                rows.push(r);
                rlo.push(f64::NEG_INFINITY);
                rup.push(rnd(4) as f64);
            }
            // 0-1 列だけの行 (被覆・詰め込み)
            let mut cover: std::collections::BTreeMap<usize, f64> = std::collections::BTreeMap::new();
            cover.insert(0, 1.0);
            for j in 0..nb {
                if rnd(2) == 0 {
                    cover.insert(j, 1.0);
                }
            }
            rows.push(cover.into_iter().collect());
            rlo.push(1.0);
            rup.push(f64::INFINITY);
            let cost: Vec<f64> = (0..n).map(|j| if j < nb { rnd(5) as f64 - 2.0 } else { 1.0 + rnd(3) as f64 }).collect();
            let is_int: Vec<bool> = (0..n).map(|j| j < nb).collect();
            let up0: Vec<f64> = (0..n).map(|j| if j < nb { 1.0 } else { f64::INFINITY }).collect();
            let p = MipProblem::from_rows(vec![0.0; n], up0, cost, 0.0, 1.0, is_int, rows, rlo, rup);
            let mut q = p.clone();
            tightened += dual_bound_tightening(&mut q);
            // 総当たり: x を決めると最適な w は各罰則の行の max(0, a x - b)
            let (mut zbest, mut xbest) = (f64::INFINITY, Vec::new());
            for mask in 0..(1u32 << nb) {
                let mut x: Vec<f64> = (0..nb).map(|j| ((mask >> j) & 1) as f64).collect();
                for w in 0..nw {
                    let act: f64 = p.rows[w].iter().filter(|e| e.0 < nb).map(|&(j, a)| a * x[j]).sum();
                    x.push((act - p.row_up[w]).max(0.0));
                }
                if p.is_feasible(&x, 1e-9) && p.objective(&x) < zbest {
                    zbest = p.objective(&x);
                    xbest = x;
                }
            }
            if xbest.is_empty() {
                continue;
            }
            assert!(q.is_feasible(&xbest, 1e-9) && (0..n).all(|j| xbest[j] >= q.col_lo[j] - 1e-9 && xbest[j] <= q.col_up[j] + 1e-9), "tightened bounds cut off the optimum {xbest:?}: {:?} {:?}", q.col_lo, q.col_up);
        }
        assert!(tightened > 0);
    }

    #[test]
    fn merge_parallel_rows_makes_ranged_row() {
        let mut rows = vec![vec![(0, 1.0), (1, 2.0)], vec![(0, -2.0), (1, -4.0)], vec![(0, 1.0), (1, 1.0)]];
        let mut lo = vec![f64::NEG_INFINITY, f64::NEG_INFINITY, f64::NEG_INFINITY];
        let mut up = vec![5.0, -2.0, 3.0];
        // x0 + 2 x1 <= 5 と -2 x0 - 4 x1 <= -2 (x0 + 2 x1 >= 1)
        let k = merge_parallel_rows(&mut rows, &mut lo, &mut up);
        assert_eq!(k, 1);
        assert_eq!(rows.len(), 2);
        let i = rows.iter().position(|r| r[1].1 == 2.0).unwrap();
        assert!((lo[i] - 1.0).abs() < 1e-12 && (up[i] - 5.0).abs() < 1e-12);
    }

    /// 比が大きい・小さい行でも、係数の違う行を平行とみなさないこと (mip_fuzz_bigm の種 8012 の 2 行と、最初の係数が大きい行)
    #[test]
    fn merge_parallel_rows_tells_large_and_small_ratios_apart() {
        let inf = f64::INFINITY;
        // -x0 + x1 - 9999998 y <= -3 と -x0 + x1 - 1e7 y >= -9999998 (y = 1 で x1 - x0 >= 2)
        let mut rows = vec![vec![(0, -1.0), (1, 1.0), (2, -9999998.0)], vec![(0, -1.0), (1, 1.0), (2, -1e7)]];
        let (mut lo, mut up) = (vec![-inf, -9999998.0], vec![-3.0, inf]);
        assert_eq!(merge_parallel_rows(&mut rows, &mut lo, &mut up), 0);
        // 1e7 y + x と 1e7 y + 1.000004 x
        let mut rows = vec![vec![(0, 1e7), (1, 1.0)], vec![(0, 1e7), (1, 1.000004)]];
        let (mut lo, mut up) = (vec![-inf, 0.0], vec![5.0, inf]);
        assert_eq!(merge_parallel_rows(&mut rows, &mut lo, &mut up), 0);
        // 本当に平行な行は、大きい比・小さい比でもまとめる
        for c in [1e7, 3e-7] {
            let mut rows = vec![vec![(0, 1.0), (1, c)], vec![(0, -3.0), (1, -3.0 * c)]];
            let (mut lo, mut up) = (vec![-inf, -inf], vec![5.0, 0.0]);
            assert_eq!(merge_parallel_rows(&mut rows, &mut lo, &mut up), 1);
            assert_eq!((lo[0], up[0]), (0.0, 5.0));
        }
    }

    /// 整数列の整数でない境界は問題を作るときに丸められること (伝播の走査省略やカットは整数の境界を前提にする。
    /// 丸めないと不正なカットが出て最適解を切っていた)。
    #[test]
    fn integer_bounds_are_rounded() {
        let p = MipProblem::from_rows(vec![-0.5, 0.0], vec![1.9665, 2.5], vec![1.0, 1.0], 0.0, 1.0, vec![true, false], vec![vec![(0, 1.0), (1, 1.0)]], vec![f64::NEG_INFINITY], vec![3.0]);
        assert_eq!((p.col_lo[0], p.col_up[0]), (0.0, 1.0));
        assert_eq!((p.col_lo[1], p.col_up[1]), (0.0, 2.5));
    }

    /// 幅 1e-9 の連続列とクリーク型の行 (右辺 1 - 1e-9) を持つ小さな MIP (benchmarks/equiv2_bug_20261022/fuzz_tiny.py の seed 41)。
    /// 最適値 -10.9 の解 (x4 = x5 = x8 = 1、ほかは 0) は厳密に実行可能だが、許容誤差の範囲で冗長な行の係数を縮めていた
    /// ときは前処理がこれを切り、-9.81 を最適と返していた
    #[test]
    fn tiny_range_columns_keep_exactly_feasible_optimum() {
        let inf = f64::INFINITY;
        let mut up = vec![1.0; 9];
        up.extend([1e-9, 1e-9, 1e-9, 2e-9]);
        let cost = vec![-9.96, -3.83, -3.77, -9.52, -8.63, -1.09, -3.49, -10.98, -1.18, -284.64, -296.0, -293.99, -95.67];
        let mut is_int = vec![true; 9];
        is_int.extend([false; 4]);
        let rows = vec![
            vec![(0, 1.0), (1, 1.0), (6, 1.0), (12, 1.0)],
            vec![(3, 1.0), (1, 1.0), (5, 1.0), (12, 1.0), (9, 1.0), (11, 1.0)],
            vec![(2, 1.0), (9, 1.0), (10, 1.0)],
            vec![(0, 1.0), (12, 1.0), (9, 1.0)],
            vec![(2, -1.0), (1, 1.0), (9, 1.0)],
            vec![(6, -1.0), (0, 1.0), (12, 1.0)],
            vec![(6, -1.0), (3, 1.0), (9, 1.0)],
            vec![(1, 7.0), (7, 9.0), (5, 5.0), (3, 9.0)],
        ];
        let row_lo = vec![-inf, -inf, -inf, -inf, 0.0, 0.0, 0.0, -inf];
        let row_up = vec![1.0 - 1e-9, 1.0, 1.0 - 1e-9, 1.0 - 1e-9, 0.0, 0.0, 0.0, 5.0];
        let p = MipProblem::from_rows(vec![0.0; 13], up, cost, 0.0, 1.0, is_int, rows, row_lo, row_up);
        let mut x = vec![0.0; 13];
        for j in [4, 5, 8] {
            x[j] = 1.0;
        }
        assert!(p.is_feasible(&x, 0.0));
        let r = solve_problem(&p, MipParams { rel_gap: 1e-9, ..MipParams::default() }, true);
        assert_eq!(r.status, MipStatus::Optimal);
        let z = r.objective.unwrap();
        assert!(z <= -10.9 + 1e-6, "objective {z} (expected -10.9)");
    }

    /// `ENOMOTO_MIP_LCGTCLK` (analysis/lcgtclk_20261214): 同じプロセスで 4 スレッドの求解を 2 つ同時に回しても、どちらも 1 スレッドと同じ最適値を返す
    /// (専用スレッドの区切りの状態は求解ごとの [`lcgthread::Shared`] に持つ。前の試作の静的な欄では 2 つの求解の木の手間が混ざった)
    #[test]
    fn two_concurrent_4t_solves_keep_their_own_lcg_slices() {
        // 0-1 の多次元ナップサック (列 80・行 4、係数は決まった擬似乱数。4 スレッドでは木に入り、専用スレッドが区切りを回す: `LCGTK_DIAG=2` で 2 つの求解の合計 4 区切り)。最大化 = 価値の符号を変えて最小化
        let build = |seed: u64| {
            let n = 80;
            let mut s = seed;
            let mut rnd = move |m: u64| {
                s = s.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
                ((s >> 33) % m) as f64 + 1.0
            };
            let cost: Vec<f64> = (0..n).map(|_| -rnd(50)).collect();
            let rows: Vec<Vec<(usize, f64)>> = (0..4).map(|_| (0..n).map(|j| (j, rnd(40))).collect()).collect();
            let row_up: Vec<f64> = rows.iter().map(|r| r.iter().map(|&(_, a)| a).sum::<f64>() * 0.3).map(f64::floor).collect();
            MipProblem::from_rows(vec![0.0; n], vec![1.0; n], cost, 0.0, 1.0, vec![true; n], rows, vec![f64::NEG_INFINITY; 4], row_up)
        };
        let (p1, p2) = (build(11), build(29));
        let one = |p: &MipProblem| solve_problem(p, MipParams { rel_gap: 1e-9, threads: 1, ..MipParams::default() }, true).objective.unwrap();
        let (z1, z2) = (one(&p1), one(&p2));
        let (q1, q2) = (p1.clone(), p2.clone());
        let h1 = std::thread::spawn(crate::mip::domain::own(move || solve_problem(&q1, MipParams { rel_gap: 1e-9, threads: 4, ..MipParams::default() }, true)));
        let h2 = std::thread::spawn(crate::mip::domain::own(move || solve_problem(&q2, MipParams { rel_gap: 1e-9, threads: 4, ..MipParams::default() }, true)));
        let (r1, r2) = (h1.join().unwrap(), h2.join().unwrap());
        assert_eq!(r1.status, MipStatus::Optimal);
        assert_eq!(r2.status, MipStatus::Optimal);
        assert!((r1.objective.unwrap() - z1).abs() <= 1e-6, "{:?} vs {z1}", r1.objective);
        assert!((r2.objective.unwrap() - z2).abs() <= 1e-6, "{:?} vs {z2}", r2.objective);
    }

    /// 合同式の表 ([`hnf`]) が求解をまたいで残り、行の係数が同じで等式の右辺だけ違う問題に使われて誤答した例
    /// (analysis/infeas_20261224 の「不具合 (a)」、fuzz_seq.py の種 1046。直す前は 2 つめが実行不能、正しくは -98.833333)
    #[test]
    fn congruences_do_not_leak_into_the_next_solve() {
        let inf = f64::INFINITY;
        let p = MipProblem::from_rows(
            vec![0.0; 20],
            vec![5.0, 1.0, 2.0, 2.0, 1.0, 1.0, 1.0, 1.0, 1.0, 2.0, 2.0, 1.0, 5.0, 20.0, 2.0, 20.0, 1.0, 5.0, 5.0, 1.0],
            vec![-9.0, 3.0, -4.0, 3.0, 2.0, -3.0, 4.5, 9.0, 1.0, -3.0, 1.0, -9.0, 3.5, -8.0, -4.0, 8.0, -6.0, -8.0, 1.0, -3.0],
            0.0,
            1.0,
            vec![true, true, true, true, true, true, true, true, true, false, true, true, true, true, true, true, true, true, false, true],
            vec![
                vec![(0, -25.0), (1, -5.0), (7, 40.0), (8, 20.0), (12, 10.0), (15, 56.0), (16, 5.0), (18, -9.0)],
                vec![(2, 0.0), (4, 2.0), (10, -4.0), (13, -3.0), (19, -6.0)],
                vec![(3, -60.0), (4, 35.0), (5, -39.0), (13, -20.0), (18, -40.0), (19, 26.0)],
                vec![(2, 18.0), (4, -21.0), (5, 25.0), (6, 36.0), (9, -9.0), (16, -11.0)],
                vec![(2, -6.0), (7, -7.0), (9, 24.0), (10, 16.0), (13, -22.0), (15, 4.0)],
                vec![(0, -8.0), (2, 14.0), (6, -15.0), (8, 16.0), (10, 18.0), (12, 23.0), (15, -13.0), (17, 11.0), (18, -20.0)],
            ],
            vec![56.0, -16.0, -inf, -inf, -41.0, -10.0],
            vec![56.0, -16.0, -370.0, 16.0, inf, inf],
        );
        let mut q = p.clone();
        q.row_lo[1] = -15.0;
        q.row_up[1] = -15.0;
        for threads in [1, 4] {
            for (k, (p, z)) in [(&p, -110.44444444444444), (&q, -98.83333333333333), (&p, -110.44444444444444)].into_iter().enumerate() {
                let r = solve_problem(p, MipParams { rel_gap: 1e-9, threads, ..MipParams::default() }, true);
                assert_eq!(r.status, MipStatus::Optimal, "threads {threads}, solve {k}");
                assert!((r.objective.unwrap() - z).abs() <= 1e-6, "threads {threads}, solve {k}: {:?} vs {z}", r.objective);
            }
        }
    }

    /// 前処理の LCG が最適解を見つけた後、幅の小さな連続列を等式の予算を測り誤って固定し、かけ直しの前処理が実行不能で終わって、解ごと捨てて
    /// 実行不能と答えた例 (analysis/infeas_20261224 の「不具合 (b)」、fuzz_cutinf.py の種 3213)
    #[test]
    fn presolve_does_not_discard_its_solution_as_infeasible() {
        let inf = f64::INFINITY;
        let p = MipProblem::from_rows(
            vec![0.0; 24],
            vec![20.0, 2.0, 1.0, 20.0, 1.0, 1.0, 1.0, 20.0, 1.0, 1.0, 5.0, 20.0, 1.0, 1.0, 2.0, 20.0, 2.0, 1.0, 20.0, 2.0, 1.0, 5.0, 1.0, 20.0],
            vec![3.0, 2.0, 3.0, 4.0, 0.0, 5.0, -3.0, -1.0, 9.0, -1.0, 9.0, 1.0, 0.0, 9.0, -2.0, 2.0, 9.0, -5.0, -3.0, 4.0, 9.0, 8.0, 4.0, -5.0],
            0.0,
            1.0,
            vec![true, true, true, true, true, true, true, true, true, false, false, true, false, true, true, true, false, true, true, true, true, true, true, true],
            vec![
                vec![(0, -4734.0), (6, 1.0), (19, 2.0), (20, 4.0)],
                vec![(4, 1.0), (6, 1.0), (12, 1.0), (14, 1.0), (15, 1.0), (16, 1.0), (17, 1.0)],
                vec![(8, -15.0), (13, 4.0), (17, 3.0), (19, 3.0), (23, -3.0)],
                vec![(5, 4.0), (19, 23.0), (22, 30.0)],
                vec![(1, 1.0), (2, 1.0), (3, 1.0), (11, 1.0), (12, 1.0), (14, 1.0), (18, 1.0), (20, 1.0), (22, 1.0)],
                vec![(3, 4.0), (7, 9.0), (10, -230327.0), (15, 6.0), (17, 9.0), (22, 6.0), (23, 1.0)],
                vec![(7, 31.0), (10, 10.0), (16, 34.0), (18, 15.0), (20, 4.0), (23, 19.0)],
                vec![(2, 34.0), (3, 6.0), (7, 36.0), (10, 39.0), (12, 42.0), (13, 36.0), (15, 16.0), (16, 15.0), (21, 72.0), (22, 5.0), (23, 68.0)],
                vec![(2, 13.0), (3, 60.0), (7, 4.0), (18, 8.0), (20, 54.0), (22, 31.0)],
                vec![(3, 16.0), (8, 78.0), (9, 4.0), (11, 58.0), (12, 6.0), (13, 8.0), (17, 32.0)],
                vec![(2, 25.0), (7, 18.0), (15, 76.0), (18, 29.0), (21, 16.0), (23, 38.0)],
            ],
            vec![-52067.0, 19.0, -18.0, 27.0, 21.0, -690786.0, 457.0, 1052.0, 434.0, 570.0, 1497.0],
            vec![-52067.0, inf, -18.0, 27.0, 21.0, inf, 457.0, 1052.0, 434.0, 570.0, 1497.0],
        );
        for threads in [1, 4] {
            let r = solve_problem(&p, MipParams { rel_gap: 1e-9, threads, ..MipParams::default() }, true);
            assert_eq!(r.status, MipStatus::Optimal, "threads {threads}");
            assert!((r.objective.unwrap() - 115.81632653061224).abs() <= 1e-6, "threads {threads}: {:?}", r.objective);
        }
    }

    /// すでに固定された列の項を右辺へ移した後の右辺で、等式の予算を測る (「不具合 (b)」の行): `10 x + 34 y − 47 z = −205` (z = 5 は固定済み、
    /// 実際の右辺は 30) の y を 5e-9 ずらして固定してはいけない
    #[test]
    fn tiny_width_budget_moves_fixed_columns_to_the_right_hand_side() {
        let rows = vec![vec![(0, 10.0), (1, 34.0), (2, -47.0)]];
        let (mut rl, mut ru) = (vec![-205.0], vec![-205.0]);
        let (mut lo, mut up) = (vec![0.0, 0.008503398469787772, 5.0], vec![5.0, 0.008503403537014101, 5.0]);
        assert_eq!(fix_tiny_width_columns(&rows, &mut rl, &mut ru, &mut lo, &mut up, &[false, false, true], false, "test"), 0);
        assert!(lo[1] < up[1]);
    }

    /// 実行不能な問題を「最適」と答えた例 (analysis/objint_20261112/wrong_seed14.py、analysis/wrongans_20261112.md): 2 行目と 3 行目が
    /// `x32 - x33 >= 2` と `x32 - x33 <= 6 x13 + 7.5 x12 + 7 x23 + 6 x31` (0-1 列) で、和から `0 >= 2 + ...` になる。前処理の費用 0 の
    /// スラック列の消去 ([`crate::presolve::slackcol`]) が区間の空な行の組から x33 を消して実行可能な問題に変え、前処理なしの解き直しの
    /// 側も前処理した問題の対称性の控えで点を返していた。縮めた形 (列 3 本) と元の形 (列 34 本、17 本は行にも目的にも出ない) の両方
    #[test]
    fn infeasible_seed14_is_reported_infeasible() {
        let inf = f64::INFINITY;
        let p = MipProblem::from_rows(vec![0.0, 1.0, -4.0], vec![1.0, 58.0, inf], vec![-5.0, 0.0, 0.0], 0.0, 1.0, vec![true, false, false],
            vec![vec![(1, -1.0), (2, 1.0)], vec![(1, 1.0), (2, -1.0)]], vec![0.0, 2.0], vec![inf, inf]);
        let r = solve_problem(&p, MipParams { rel_gap: 1e-9, ..MipParams::default() }, true);
        assert_eq!(r.status, MipStatus::Infeasible, "small: objective {:?}", r.objective);
        let mut lo = vec![0.0; 34];
        lo[32] = 1.0;
        lo[33] = -4.0;
        let mut up = vec![1.0; 34];
        for (j, v) in [(0, 5.0), (6, 3.0), (8, 3.0), (9, 3.0), (10, 3.0), (18, 5.0), (21, 5.0), (27, 5.0), (32, 58.0), (33, inf)] {
            up[j] = v;
        }
        let mut cost = vec![0.0; 34];
        cost[1] = -5.0;
        let mut is_int = vec![true; 34];
        is_int[32] = false;
        is_int[33] = false;
        let mut rows = vec![
            vec![(33, 1.0), (1, -6.0), (22, -4.5), (23, -9.0), (30, -5.5), (16, -2.5)],
            vec![(33, 1.0), (32, -1.0), (13, -6.0)],
            vec![(32, 1.0), (33, -1.0), (12, -7.5), (23, -7.0), (31, -6.0)],
            vec![(11, 9.0), (4, 1.0), (0, 7.0), (21, 8.0), (7, 5.0), (20, 8.0), (28, 6.0), (31, 2.0)],
        ];
        for r in rows.iter_mut() {
            r.sort_by_key(|t| t.0);
        }
        let p = MipProblem::from_rows(lo, up, cost, 0.0, 1.0, is_int, rows, vec![-0.5, 0.0, 2.0, -inf], vec![inf, inf, inf, 19.0]);
        let r = solve_problem(&p, MipParams { rel_gap: 1e-9, ..MipParams::default() }, true);
        assert_eq!(r.status, MipStatus::Infeasible, "seed14: objective {:?}", r.objective);
    }

    /// 根の緩和が非有界で終わる問題を、区別を求められていなくても実行不能と非有界に分ける (`ENOMOTO_MIP_UNB_FEAS`、
    /// analysis/cand1113_20261112/slack240.py、analysis/wrongans_20261112.md §5)。等式 `7.5 x1 - 4.5 x2 - 7.5 x4 - 7.5 x5 - x8 = 7` は
    /// 整数解がない (左辺の x8 以外は 1.5 の倍数) が、緩和は x2・x9・x11 で目的が下に伸びる。前処理 (HNF の合同式) を通さずに解く。
    /// 右辺を 6 にすると整数解 (x1 = 2、x2 = 2) があり、x11 (行に出ない、上限なし、費用 -3) で非有界
    #[test]
    fn unbounded_root_relaxation_is_split_into_infeasible_or_unbounded() {
        let inf = f64::INFINITY;
        let build = |rhs: f64| {
            let lo = vec![0.0, -5.0, 2.0, -2.0, 0.0, 0.0, 0.0, -5.0, 0.0, -3.0, -1.0, -1.0];
            let up = vec![1.0, inf, inf, 34.0, 5.0, 1.0, 15.0, 48.0, 1.0, inf, 20.0, inf];
            let cost = vec![-5.0, 0.0, -4.0, 0.0, 0.0, 8.0, 0.0, 0.0, -5.0, -6.0, 9.0, -3.0];
            let is_int = vec![true, true, true, false, true, true, true, false, true, true, true, true];
            let rows = vec![
                vec![(6, 4.5)],
                vec![(1, -7.5), (3, 1.0), (5, -2.0), (7, -3.0)],
                vec![(4, 7.5), (5, 7.5), (6, 2.0), (10, 7.5)],
                vec![(10, -1.0)],
                vec![(1, 7.5), (2, -4.5), (4, -7.5), (5, -7.5), (8, -1.0)],
                vec![(0, -1.0), (1, 3.0), (3, 2.0), (5, 7.5), (9, 4.5)],
            ];
            MipProblem::from_rows(lo, up, cost, 0.0, 1.0, is_int, rows, vec![-5.0, -inf, -2.0, 0.0, rhs, -inf], vec![3.0, -8.0, 1.0, 7.0, rhs, 6.0])
        };
        let r = solve_problem(&build(7.0), MipParams { rel_gap: 1e-9, ..MipParams::default() }, false);
        assert_eq!(r.status, MipStatus::Infeasible);
        let r = solve_problem(&build(7.0), MipParams { rel_gap: 1e-9, ..MipParams::default() }, true);
        assert_eq!(r.status, MipStatus::Infeasible);
        let r = solve_problem(&build(6.0), MipParams { rel_gap: 1e-9, ..MipParams::default() }, false);
        assert_eq!(r.status, MipStatus::Unbounded);
        // 2 x - 2 y = 1 (x、y は上限のない整数、目的 -x): 緩和は非有界、整数解はない。木の探索だけでは終わらない形なので、
        // 実行可能性の問題では HNF の合同式 (`ENOMOTO_MIP_HNFPRE=0` でも) で実行不能を示す
        let p = MipProblem::from_rows(vec![0.0, 0.0], vec![inf, inf], vec![-1.0, 0.0], 0.0, 1.0, vec![true, true], vec![vec![(0, 2.0), (1, -2.0)]], vec![1.0], vec![1.0]);
        let t = std::time::Instant::now();
        let r = solve_problem(&p, MipParams { rel_gap: 1e-9, ..MipParams::default() }, false);
        assert_eq!(r.status, MipStatus::Infeasible);
        assert!(t.elapsed().as_secs_f64() < 30.0);
    }

    /// [`refine_fixed`] の「実行不能」は、一から作った LP の射線が厳密な証明になるときだけ信じる ([`infeasible_certified`])。実行可能なら点を返す
    #[test]
    fn refine_fixed_infeasible_needs_a_proof() {
        let inf = f64::INFINITY;
        // 3 n + y <= 4、n + y >= 3、n は整数、y >= 0: n = 1 は実行不能 (y <= 1、y >= 2)、n = 0 は実行可能
        let p = MipProblem::from_rows(vec![0.0; 2], vec![5.0, 10.0], vec![0.0, 1.0], 0.0, 1.0, vec![true, false], vec![vec![(0, 3.0), (1, 1.0)], vec![(0, 1.0), (1, 1.0)]], vec![-inf, 3.0], vec![4.0, inf]);
        assert!(matches!(refine_fixed(&p, &[1.0, 1.5]), Refined::Infeasible));
        assert!(matches!(refine_fixed(&p, &[0.0, 1.5]), Refined::Feas(x) if (x[1] - 3.0).abs() < 1e-6));
        // 列の境界を固定した LP の確かめ
        let fixed = |n: f64| MipProblem::from_rows(vec![n, 0.0], vec![n, 10.0], vec![0.0, 1.0], 0.0, 1.0, vec![false; 2], p.rows.clone(), p.row_lo.clone(), p.row_up.clone());
        assert!(infeasible_certified(&fixed(1.0)).is_ok());
        assert!(matches!(infeasible_certified(&fixed(0.0)), Err(Some(x)) if (x[1] - 3.0).abs() < 1e-6));
    }

    /// 最後の研磨は、確かめを通っている点を通らない点に置き換えない。右辺 2e11 の行の破れ (計算の丸めの内) が、小さい行の 5e-6 の破れを隠していた形:
    /// 研磨の LP に渡す行の右辺だけを 5e-6 ずらし、必ず小さい行を破る点を出させる
    #[test]
    fn polish_solution_keeps_a_feasible_point() {
        let inf = f64::INFINITY;
        // 4e6 y0 = 2e11 + 1e-5 相当 (丸めの内で破れる)、y1 >= 5e4
        let p = MipProblem::from_rows(vec![0.0, 0.0, 0.0], vec![1.0, 1e6, 1e6], vec![0.0, 0.0, 1.0], 0.0, 1.0, vec![true, false, false], vec![vec![(1, 4e6)], vec![(2, 1.0)]], vec![2e11, 5e4], vec![2e11, inf]);
        let mut q = p.clone();
        q.row_lo[1] = 5e4 - 5e-6;
        let vars: Vec<VariableData> = (0..3).map(|j| VariableData { vtype: if j == 0 { VarType::Integer } else { VarType::Continuous }, lb: p.col_lo[j], ub: p.col_up[j] }).collect();
        // y0 の 1 刻みで、1 本目の行を 3e-5 破る (丸めの幅 1e-6 + 8ε·2e11 = 3.6e-4 の内)
        let mut x = vec![0.0, 5e4 + 7.3e-12, 5e4];
        assert!(max_violation(&p, &x) > 5e-6 && p.is_feasible(&x, 1e-6), "{:e}", max_violation(&p, &x));
        let z = polish_solution(&vars, &min_objective(&p.cost, 0.0), &problem_constraints(&q), &p, &mut x, true);
        assert!(p.is_feasible(&x, 1e-6) && z == 5e4, "x = {x:?}, z = {z}");
    }

    /// 幅が許容誤差以下の列の固定 ([`fix_tiny_width_columns`]): 区間の整数 (0) に固定し、整数がなければ下限。幅が許容誤差を
    /// 越える列、不等式の行の緩めの和 `Σ |a| s` が許容誤差を越える列、等式の行の破れが 1e-9 (1 + |b|) を越える列は固定しない。
    /// 不等式の行は失う余裕の分だけ緩める
    #[test]
    fn fix_tiny_width_columns_fixes_within_tolerance() {
        // 列: 0 [0, 1e-9]、1 [0.5, 0.5 + 1e-9] (整数を含まない: 下限)、2 [-1e-9, 1e-9] (0 に固定、s = 1e-9)、3 [0, 2e-6] (幅が許容誤差を越える)、
        // 4 [0, 1e-9] で係数 1e4 (緩め 1e-5)、5・6 [0, 6e-7] が同じ行 (2 本目は緩めの和が 1.2e-6 になる)、7 整数 [1, 1 - 1e-9] (交差、等式)、
        // 8 [0, 1e-8] が等式の行 (破れ 1e-8 > 1e-9)
        let inf = f64::INFINITY;
        let rows = vec![vec![(0, 1.0), (1, 1.0), (2, 1.0), (3, 1.0)], vec![(4, 1e4)], vec![(5, 1.0), (6, 1.0)], vec![(7, 1.0)], vec![(8, 1.0), (0, 1.0)]];
        let (mut rlo, mut rup) = (vec![-inf, -inf, 0.0, 1.0, 0.0], vec![2.0, 1.0, 1.0, 1.0, 0.0]);
        let mut lo = vec![0.0, 0.5, -1e-9, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0];
        let mut up = vec![1e-9, 0.5 + 1e-9, 1e-9, 2e-6, 1e-9, 6e-7, 6e-7, 1.0 - 1e-9, 1e-8];
        let is_int = vec![false, false, false, false, false, false, false, true, false];
        // サブ MIP の扱い (`submip = true`) では丸めの余裕は以前の 1e-9 (1 + |b|) のまま (外側の求解では `ENOMOTO_MIP_MEM3_TINY_MARGIN` の小さい余裕)
        let k = fix_tiny_width_columns(&rows, &mut rlo, &mut rup, &mut lo, &mut up, &is_int, true, "test");
        assert_eq!(k, 5);
        assert_eq!((lo[0], up[0]), (0.0, 0.0));
        assert_eq!((lo[1], up[1]), (0.5, 0.5));
        assert_eq!((lo[2], up[2]), (0.0, 0.0));
        assert_eq!((lo[3], up[3]), (0.0, 2e-6));
        assert_eq!((lo[4], up[4]), (0.0, 1e-9));
        assert_eq!((lo[5], up[5]), (0.0, 0.0));
        assert_eq!((lo[6], up[6]), (0.0, 6e-7));
        assert_eq!((lo[7], up[7]), (1.0, 1.0));
        assert_eq!((lo[8], up[8]), (0.0, 1e-8));
        // 不等式の行は失う余裕の分だけ緩め、等式の行はそのまま
        assert!((rup[0] - (2.0 + 3e-9 + 3e-9)).abs() < 1e-15 && rlo[0] == -inf);
        assert!((rup[2] - (1.0 + 6e-7 + 2e-9)).abs() < 1e-15 && (rlo[2] + 6e-7 + 1e-9).abs() < 1e-15);
        assert_eq!((rlo[3], rup[3]), (1.0, 1.0));
        assert_eq!((rlo[4], rup[4]), (0.0, 0.0));
    }

    /// 幅 1e-9 の連続列は MIP の前処理の入口で 0 に固定され、右辺 1 - 1e-9 の行の 0-1 列の係数に 1e-9 の大きさの値が
    /// 残らない (係数の強化が `2e-9 x + y <= 1e-9` を作らない)
    #[test]
    fn presolve_fixes_tiny_width_columns() {
        let inf = f64::INFINITY;
        // max x0 + x1 + 100 y0 + 100 y1、x0 + y0 <= 1 - 1e-9、x1 + y1 + y0 <= 1 - 1e-9、x0 + x1 <= 1.5 (x は 0-1、y は [0, 1e-9])
        let rows = vec![vec![(0, 1.0), (2, 1.0)], vec![(1, 1.0), (2, 1.0), (3, 1.0)], vec![(0, 1.0), (1, 1.0)]];
        let p = MipProblem::from_rows(vec![0.0; 4], vec![1.0, 1.0, 1e-9, 1e-9], vec![-1.0, -1.0, -100.0, -100.0], 0.0, 1.0, vec![true, true, false, false], rows, vec![-inf; 3], vec![1.0 - 1e-9, 1.0 - 1e-9, 1.5]);
        if let Some(Presolved::Reduced { prob, .. }) = presolve_mip(&p, false, false, None) {
            for j in [2, 3] {
                assert_eq!(prob.col_lo[j], prob.col_up[j], "column {j} is not fixed");
            }
            for r in &prob.rows {
                assert!(r.iter().all(|&(_, a)| a.abs() > 1e-6), "tiny coefficient left: {r:?}");
            }
        }
        let r = solve_problem(&p, MipParams { rel_gap: 1e-9, ..MipParams::default() }, true);
        assert_eq!(r.status, MipStatus::Optimal);
        assert!(r.objective.unwrap() <= -1.0 + 1e-6, "objective {:?} (expected -1)", r.objective);
    }

    /// 代入消去で生じる目的関数の定数が縮約後の offset に入ること (binkar10_1 の誤答の回帰テスト:
    /// 定数が抜けると相対ギャップの判定が誤ったスケールで働き、最適でない解で終了していた)。
    #[test]
    fn presolve_keeps_objective_constant() {
        // y + x1 + x2 = 1000 (y は連続で 1 行にしか現れないので消去される)、x1 + x2 <= 15、
        // min 1000 y + x1 + 2 x2 (y を消去すると定数 1e6 が生じる)
        let variables = vec![
            VariableData { vtype: VarType::Continuous, lb: 0.0, ub: f64::INFINITY },
            VariableData { vtype: VarType::Integer, lb: 0.0, ub: 10.0 },
            VariableData { vtype: VarType::Integer, lb: 0.0, ub: 10.0 },
        ];
        let rows = vec![vec![(0, 1.0), (1, 1.0), (2, 1.0)], vec![(1, 1.0), (2, 1.0)]];
        let p = MipProblem::from_rows(vec![0.0, 0.0, 0.0], vec![f64::INFINITY, 10.0, 10.0], vec![1000.0, 1.0, 2.0], 0.0, 1.0, vec![false, true, true], rows, vec![1000.0, f64::NEG_INFINITY], vec![1000.0, 15.0]);
        let Some(Presolved::Reduced { prob, postsolve, scaling }) = presolve_mip(&p, false, false, None) else { panic!("expected a reduced problem") };
        for (x1, x2) in [(3.0, 4.0), (10.0, 5.0), (0.0, 0.0)] {
            let mut xr: Vec<f64> = (0..prob.n).map(|j| prob.col_lo[j].max(0.0).min(prob.col_up[j])).collect();
            for (j, v) in [(1, x1), (2, x2)] {
                if prob.col_lo[j] < prob.col_up[j] {
                    xr[j] = v;
                }
            }
            let mut x = xr.clone();
            for step in postsolve.iter().rev() {
                step.apply(&mut x);
            }
            let x = crate::presolve::scaling::unscale_x(&scaling, &x);
            let (zr, z) = (prob.objective(&xr), p.objective(&x));
            assert!((zr - z).abs() <= 1e-6 * z.abs().max(1.0), "reduced objective {zr} != original {z}");
        }
    }
}

/// サブ MIP の求解の間、外側のデバッグ解 ([`solver::DEBUG_SOL`]) を退避し、終わりに戻す (診断用、`ENOMOTO_MIP_DEBUG_SOL`)
struct DebugSolScope(Option<Vec<f64>>);

impl DebugSolScope {
    fn enter() -> Self {
        Self(solver::DEBUG_SOL.with(|d| d.borrow_mut().take()))
    }
}

impl Drop for DebugSolScope {
    fn drop(&mut self) {
        if let Some(x) = self.0.take() {
            solver::DEBUG_SOL.with(|d| *d.borrow_mut() = Some(x));
        }
    }
}

/// `ENOMOTO_MIP_DOMCOL` (既定で使う): 0-1 列の支配による固定を使うか (解を失うので [`sumcut`] の子では使わない)
fn domcol_on() -> bool {
    env_def!("ENOMOTO_MIP_DOMCOL", "1").is_some() && !sumcut::lossless()
}

/// `ENOMOTO_MIP_DUALEQ` の値 (2026-11-28 から既定 `1`: 前処理の最後に双対の議論で行を等式にし、かけ直しで縮んだときだけ使う。
/// `=0`・`off` で使わない (前の既定)、`=early` は前処理の前にかける試作)。analysis/dualeq2_20261127
pub(crate) fn dualeq() -> Option<&'static str> {
    env_def!("ENOMOTO_MIP_DUALEQ", "1").filter(|_| !sumcut::lossless())
}

/// `ENOMOTO_MIP_DUALEQ_CS` の値 (2026-12-20 に既定 `1` にした (利用者の承認)、analysis/slow_coll_20261219/nsrand-ipx.md 6 節。
/// 費用のある連続の列シングルトンの行も等式にする。`=0`・`off` で前の形 (使わない)、`=n` は数えるだけ。[`dual_row_equalities`])
fn dualeq_cs() -> Option<&'static str> {
    env_def!("ENOMOTO_MIP_DUALEQ_CS", "1").filter(|_| !sumcut::lossless())
}

/// 試作 `ENOMOTO_MIP_SPARSIFY_TIE=a` を使うか ([`sparsify_rows_highs`] の同点の倍率の選び方。既定は切)
fn sparsify_tie_asc() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_SPARSIFY_TIE").is_some_and(|v| v.contains('a')))
}

/// `ENOMOTO_MIP_DETORDER` (既定 `e`、`0`・`off` で使わない。analysis/det1tfg_20261222 の 6・7 節): 順序の決まらない集まり (HashMap・HashSet。
/// 鍵のハッシュの種がプロセスごとに変わる) を回す所を、決まった順にする。文字で選ぶ。`1` は全部
/// - `e` (既定): 行の列挙 (PRBENUM、[`enumerate_rows`]) の締めを列の番号の順に当てる。並べる順が変わるだけで、前も走りごとにどれかの順を
///   引いていたので、既定にした (親 HEAD5 の判断。check_default 一致)
pub(crate) fn detorder(c: char) -> bool {
    env_def!("ENOMOTO_MIP_DETORDER", "e").is_some_and(|v| v.contains(c) || v.contains('1'))
}

thread_local! {
    /// 主の求解の前処理の始めの、このスレッドの LP 以外の手間 ([`nonlp_since_start`])
    static NONLP0: std::cell::Cell<f64> = const { std::cell::Cell::new(0.0) };
}

/// 主の求解の前処理の始めから、このスレッドが LP 以外 (前処理・伝播・ヒューリスティクスなど) に使った手間 (試作 `ENOMOTO_MIP_ROOTLP_CRASH=t`)
pub(crate) fn nonlp_since_start() -> f64 {
    crate::ticks::total() - crate::ticks::lp_work() - NONLP0.with(|c| c.get())
}

#[cfg(test)]
mod tpre_tests {
    use super::*;

    /// 確かめの LP が期限に間に合わないとき ([`origchk::polish_until`]): 元の行を絶対の許容の内で守る点の勝ちは認め、許容を越えて破る点の
    /// 勝ちは認めない (右辺の大きさに比例する許容 1e-9 |b| の内でも)。期限の前なら LP で確かめる
    #[test]
    fn false_win_after_the_deadline_needs_the_absolute_tolerance() {
        // x0 + x1 >= 1e6 (x0 は整数)、x1 の費用 1
        let p = MipProblem::from_rows(vec![0.0, 0.0], vec![10.0, 1e7], vec![0.0, 1.0], 0.0, 1.0, vec![true, false], vec![vec![(0, 1.0), (1, 1.0)]], vec![1e6], vec![f64::INFINITY]);
        let past = Some(std::time::Instant::now());
        let far = Some(std::time::Instant::now() + std::time::Duration::from_secs(60));
        let (ok, bad) = ([10.0, 999_990.0 - 5e-7], [10.0, 999_990.0 - 5e-4]);
        let u = 999_990.0;
        // 知っている解に僅かに勝つ点 (値は破った分だけ低い)
        assert!(false_win(&p, &ok, p.objective(&ok), u, 1e-8, past).is_none());
        assert!(false_win(&p, &bad, p.objective(&bad), u, 1e-8, past).is_some());
        assert!(false_win(&p, &bad, p.objective(&bad), u, 1e-8, far).is_some());
        // 本当に勝っている点は、期限の前なら破っていても LP で確かめて認める
        assert!(false_win(&p, &bad, p.objective(&bad), u + 1.0, 1e-8, far).is_none());
    }

    /// 前処理と並走する解探しが見つけた −12.999 に、元の行を破る −16.999 (研磨すると 99981) が勝たない ([`false_win`])。待ちを入れて、
    /// 解が開始解の受け取りより後に見つかる順番を作る (直す前は必ず −16.999 を返した。待ちなしでも、台が混むと起きていた)
    #[test]
    fn false_tree_value_does_not_beat_the_presolve_solution() {
        let inf = f64::INFINITY;
        let p = MipProblem::from_rows(
            vec![0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
            vec![10.0, 1.0, 1.0, 10.0, 1000.0, 1000.0, 1000000000.0],
            vec![-4.0, 3.0, 5.0, -1.0, 1e-06, 1e-06, 0.001],
            0.0,
            1.0,
            vec![true, true, true, true, false, false, false],
            vec![
                vec![(2, 2.0), (3, 3.0)],
                vec![(4, -9.025848501742369e-06), (1, -1.0), (0, -900910.0), (3, -12848.0), (5, -2.0)],
                vec![(3, 2.0), (6, 1.591202787720056e-08), (5, -217060.0), (4, -65249.0), (0, 5.0)],
                vec![(1, -1.0), (2, 3.0), (4, -1.110625977882747e-07), (3, -3.0)],
                vec![(6, 9.064540439817165e-09), (2, 4.0), (4, -3.0), (5, 3906.0)],
            ],
            vec![8.0, -4530246.0090258485, -inf, -inf, -2995.0935459560183],
            vec![8.0, inf, -65248968.40879721, -3.0001110625977883, -2995.0935459560183],
        );
        ORIG_BEST_DELAY.with(|d| d.set(std::time::Duration::from_millis(50)));
        for _ in 0..3 {
            // 番号を振らないと、元の問題での確かめ ([`origchk`]) が働かない ([`solve_mip`] と同じにする)
            let r = solve_problem(&p, MipParams { rel_gap: 1e-9, threads: 4, chain_id: origchk::new_id(), ..MipParams::default() }, true);
            assert_eq!(r.status, MipStatus::Optimal);
            let z = p.objective(&r.x.unwrap());
            assert!((z + 12.999).abs() <= 1e-5, "{z}");
        }
    }
}
