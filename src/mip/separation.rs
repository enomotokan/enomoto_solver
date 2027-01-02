//! 根での切除平面のループ (HiGHS の `HighsSeparation` / `HighsTableauSeparator` を簡略化したもの)。
//!
//! 各ラウンドで、元の行 1 本ずつと、基底にある小数の整数変数の tableau 行 (基底逆行列の行で LP 行を
//! 集約したもの、Gomory 相当) を CMIR に通して切除平面を作り、効き目の大きい順に、ほぼ平行なものを
//! 除いて LP に加えて解き直す。目的値がほとんど動かなくなったら止める。最後に効いていない (論理変数が
//! 基底にある) カット行を LP から外す。カットは大域的な境界から作るので、木全体で有効。

use super::cuts::{cmir, extended_cover, generate_cuts, lifted_cover, lifted_flow_cover, CutVars, RawCut, VarBounds};
use super::problem::MipProblem;
use super::domain::FEASTOL;
use super::lp::{LpStatus, SolveLimits, VarStatus};
use super::solver::Solver;

/// 試作 `ENOMOTO_MIP_CUTSTOP_PERCUT` (既定は切): 根のカットのループを、ラウンドの 1 本あたりの伸びがそれまでの平均を下回ったら止める
pub(super) fn cutstop_percut_on() -> bool {
    env_str!("ENOMOTO_MIP_CUTSTOP_PERCUT").is_some_and(|v| v != "0")
}

/// 試作 `ENOMOTO_MIP_ZH_ADAPT` (既定は切): zero-half を成果 ÷ 手間で回すかどうか決める ([`Solver::zh_adapt_keep`])
pub(super) fn zh_adapt_on() -> bool {
    env_str!("ENOMOTO_MIP_ZH_ADAPT").is_some_and(|v| v != "0")
}


/// 試作 `ENOMOTO_MIP_CUTPIPE` (既定は切、analysis/cutpipe_20261213、利用者の案): 外側の根のカットのループで、カットを足した LP の
/// 解き直しを別のスレッドで行い、その間に主のスレッドで解き直す前の点 x_k の分離を先回りで回す (足したカットの行も集約に使える形)。
/// 次のラウンドでは、先回りの候補を新しい点 x_{k+1} で効き目を計り直し、違反するもの (判定は `ENOMOTO_MIP_SYMAVG` の候補と同じ式) を使う。
/// 値に `r` を含めば次のラウンドの新しい分離を飛ばして先回りの候補だけを使う (違反するものが 1 本もなければ新しく分離する)。
/// 含まなければ新しい分離の候補に足す。空いたコア ([`super::fj::free_cores`]) が無いラウンドと、直前に測った LP の秒が分離の秒より短いラウンドは今の逐次の形
/// 試作 `ENOMOTO_MIP_CUTCAP_OFF` (既定は切、analysis/cutgap_20261213 の 7・8 節): 外側の根のカットのループの、全体の時間の上限に比べた上限を外す。
/// `t`: ループの時間の上限 (`ENOMOTO_T_MIP_CUT_TIME_FRAC` × 全体) を外し、停滞・STAGEEFF・ラウンドの上限だけで止める。
/// `p`: カットの選び方の比べを、根の LP の秒が比べの予算 (全体の `ENOMOTO_T_MIP_CUTSEL_PROBE_TIME_FRAC` 倍) の半分を超えるときにも飛ばさない
/// (`CUTSEL_PROBE_FIT` の `p` を効かせない)。`1` は両方。
/// physiciansched3-3・neos-848589・sing326・thor50dday は、伸び続けているのに手間の時計の上限 (300 秒の 10%) で止まっていた
pub(super) fn cutcap_off(c: char) -> bool {
    env_str!("ENOMOTO_MIP_CUTCAP_OFF").is_some_and(|v| v == "1" || v.contains(c))
}

pub(super) fn cutpipe_mode() -> Option<char> {
    env_str!("ENOMOTO_MIP_CUTPIPE").filter(|v| *v != "0").map(|v| if v.contains('r') { 'r' } else { 'a' })
}

/// [`cutpipe_mode`] の先回りの候補を点 `x` で計り直し、違反するものだけを残す (効き目を `x` での値に置き換える)
fn cutpipe_refilter(cs: Vec<Candidate>, x: &[f64]) -> Vec<Candidate> {
    cs.into_iter()
        .filter_map(|mut c| {
            let act: f64 = c.coefs.iter().map(|(j, a)| a * x[j]).sum();
            let nrm = c.coefs.iter().map(|(_, a)| a * a).sum::<f64>().sqrt().max(1e-12);
            let eff = (act - c.rhs) / nrm;
            (eff > 1e-4 && act - c.rhs > 1e-6 * (1.0 + c.rhs.abs())).then(|| {
                c.efficacy = eff;
                c
            })
        })
        .collect()
}

/// 試作 `ENOMOTO_MIP_CUTPAR_ADAPT` (既定は切): 根のカットのループの平行度の上限を下界の伸びで決める ([`Solver::cutpar_adapt`])
pub(super) fn cutpar_adapt_on() -> bool {
    env_str!("ENOMOTO_MIP_CUTPAR_ADAPT").is_some_and(|v| v != "0")
}

/// `ENOMOTO_MIP_CUTFLAT` (2026-12-13 から既定 `af`、文字を重ねる。`=0`・`off` で全部切 (前の形)、`=a` や `=f` で片方だけ。analysis/worse_dual2_20261212 の 19・20 節):
/// 根のカットのループの止め方。既定にしたのは a と f (P58 + lcgproof の 1T 種 1・4T 種 1・2 で解けた数は同じ、時間は中立。puriri は木に入る時刻 510 → 178 秒、
/// uccase9 は根の下界 10865.7 → 10873.9。20.2・20.3 節)。b・c・d・e・g は試作のまま (d・e は早く止めすぎる、g は CUTCAP_OFF と並べて判断)。
/// `a`: 直前のラウンドで目的値が動かなかったら最少のラウンド数を待たずに止める。`b`: 1 回のカットの LP の時間の上限を、ループの上限の残り
/// (残りが無ければこのループで最適まで解けたカットの LP の最長の秒) までにする。`c`: カットの LP が時間の上限で止まってカットを外したら止める。
/// `g`: 上限を越えても、直前のラウンドの速さがループの平均以上なら上限で止めない。`e`: `d` の平均を解き始めからの平均にする。`f`: 速さが平均以上なら停滞と数えない (下回っても今の判定のまま)。
/// `d` (21 節): 停滞の判定を「このラウンドの上がり ÷ 秒」と「根の LP からの平均の上がり ÷ 秒」の比べにする (上限を越える前から効く)。
/// neos-3216931-puriri 1T は 1 ラウンド目で上限を越えた後、目的値の動かないラウンドを最少 8 ラウンドの規則で回し、うち 2 回は LP が 60 秒 x 2 で止まっていた
pub(super) fn cutflat(c: char) -> bool {
    env_def!("ENOMOTO_MIP_CUTFLAT", "af").is_some_and(|v| v.contains(c))
}

/// 試作 `ENOMOTO_MIP_CUTPROG=<文字の並び>` (既定では使わない、`1` は `p` と同じ。設計は analysis/boundgap_20261224/design_cutprog.md):
/// 外側の最初の根のカットのループで、時間の上限 (`ENOMOTO_T_MIP_CUT_TIME_FRAC`) に着いた後も、伸びている間だけ続ける。延ばす方向にだけ効き、
/// 上限に着かない求解の道筋は変えない。
/// - `p`: 直近 `ENOMOTO_T_MIP_CUTPROG_WIN` (5) ラウンドのどれかで LP の値が相対 `ENOMOTO_T_MIP_CUTPROG_EPS` (1e-4) を超えて上がっていれば続ける。
///   値は今の停滞の決まりと同じ (相対 1e-4、停滞の上限 10 で進みのないラウンドは 2 と数える = 5 ラウンド)。最後の止めは、求解の始めからの手間
///   (上限と同じ時計) が制限時間の `ENOMOTO_T_MIP_CUTPROG_HALF` (0.5) 倍に着いたとき (根と木に半分ずつ)
/// - `2`: 第 2 段階 (HiGHS の点で選ぶ追加のラウンド) では延ばさない (今の上限のまま。`p2` のように重ねる)
/// - `n`: `p` の直し (analysis/boundgap_20261224/design_cutprog.md)。伸びの割合・ラウンドの数を使わず、最後に LP の値が上がった時までのループの手間と
///   同じだけ、上がらない手間が続いたら止める ([`cutprog_n`])。`p` は伸びを |目的値| と比べるので、定数項の大きい問題 (uccase9) で伸びを見落とした。
///   手間の半分はループの始めから数え (`p` は求解の始めから数え、snp-02-004-104 で 1 ラウンドも延びなかった)、実時間の守りは次のラウンドを見込んで
///   制限時間の (1 − 根のカットの割合) に置く
/// `p` では実時間が同じ割合を越えたら止める守りがある (手間と実時間の比が大きい問題のため。働くと道筋が台の速さで変わるので `wall guard` とログに出す)
pub(super) fn cutprog(c: char) -> bool {
    env_str!("ENOMOTO_MIP_CUTPROG").is_some_and(|v| v != "0" && v != "off" && (v.contains(c) || (c == 'p' && v == "1")))
}

/// `ENOMOTO_MIP_CUTPROG` の `n`: 根のカットのループを止める理由を返す (空なら続ける)。`hist`・`t` はラウンドごとの LP の値 (最小化の向き) と時計 (先頭はループの始め)、
/// `half` は手間の上限 (秒)、`wall` は求解の始めからの実時間、`loop_wall` はループの始めからの実時間、`tl` は制限時間
fn cutprog_n(hist: &[f64], t: &[f64], now: f64, half: f64, wall: f64, loop_wall: f64, tl: f64) -> &'static str {
    let t0 = t[0];
    let (mut best, mut last) = (hist[0], t0);
    for (&z, &tz) in hist.iter().zip(t).skip(1) {
        // 数値の揺れ (LP の許容) より大きい上がりだけ数える。初めの値が有限でなければ、初めの有限の値から数える
        if z.is_finite() && (!best.is_finite() || z - best > 1e-9 * z.abs().max(1.0)) {
            (best, last) = (z, tz);
        }
    }
    let keep = tunable!("ENOMOTO_T_MIP_CUT_TIME_FRAC", 0.1, f64);
    // 次のラウンドの実時間は、直前のラウンドの手間で見込む (手間 → 実時間はこのループの比)
    let next = (now - t[t.len().saturating_sub(2)]).max(0.0) * loop_wall / (now - t0).max(1e-6);
    if now - last >= last - t0 {
        "prog_even"
    } else if now - t0 > half {
        "prog_half"
    } else if wall + next > (1.0 - keep) * tl {
        "prog_wall"
    } else {
        ""
    }
}

thread_local! {
    /// `ENOMOTO_MIP_CLIQUE_CUTS=auto` の、最初の求解 (再スタート前) の判定。再スタートの後の求解が引き継ぐ
    static CLIQUE_AUTO_FIRST: std::cell::Cell<Option<bool>> = const { std::cell::Cell::new(None) };
    /// `ENOMOTO_MIP_CLIQUE_CUTS=fallback` で clique カットを加えて回す 2 回目のループの中か (時間の上限をループの始めから数える)
    static CLIQUE_FB_SECOND: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// 試作 `ENOMOTO_T_MIP_CLIQUE_FB_MARGINAL` (analysis/rootgap_20261116 の 3 節): 外側の主の根のカットのループのラウンドごとの目的値 (fallback の判定で、
    /// 最後の k ラウンドの伸びと比べる)
    static CLQFB_HIST: std::cell::RefCell<Vec<f64>> = const { std::cell::RefCell::new(Vec::new()) };
    /// `ENOMOTO_MIP_CUT_AGG` の `e` で根のカットの時間の上限を延ばした後か (延ばした後は面の頂点での分離を止める)
    static CUT_EXTENDED: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// `ENOMOTO_MIP_CLIQUE_CUTS=sigmoid` (既定)・`sigmoid_a` の、最初の求解 (再スタート前) の割合 f。再スタートの後の求解が引き継ぐ
    static CLIQUE_SIG_FIRST: std::cell::Cell<Option<f64>> = const { std::cell::Cell::new(None) };
}

/// `ENOMOTO_MIP_CLIQUE_CUTS=sigmoid` (cand1119 で既定)・`sigmoid_a` (試作) か (analysis/rootgap_20261116/clq の README、[`Solver::clique_sig_init`])
fn clique_sig_mode() -> bool {
    matches!(clique_cuts_mode(), Some("sigmoid") | Some("sigmoid_a"))
}

/// シグモイド 1 / (1 + exp(-z))
fn sigmoid(z: f64) -> f64 {
    1.0 / (1.0 + (-z.clamp(-50.0, 50.0)).exp())
}

/// 試作 `ENOMOTO_MIP_CLQFB_CAP=文字` (SMALLFIX の C3、既定では使わない。analysis/smallfix_20261113.md): 根のカットのループの後の
/// clique fallback の試し ([`Solver::clique_fallback_trial`]) の LP に上限を置く。上限で止まったら使わない。
/// - `i`: 反復の上限を max(`ENOMOTO_T_MIP_CLQFB_CAP_MINIT` (2000), `ENOMOTO_T_MIP_CLQFB_CAP_MULT` (3) x max(ループの 1 ラウンドの平均の LP の反復, 根の LP の反復)) にする
///   (既定は 10 x 根の LP の反復 + 1 万。hypothyroid-k1 は根の LP が前処理の基底から 1 反復なので、上限はラウンドの平均から決まる)。
/// - `t`: 時間の上限を max(`ENOMOTO_T_MIP_CLQFB_CAP_MIN` (4 秒), `ENOMOTO_T_MIP_CLQFB_CAP_MULT` (3) x max(ループの 1 ラウンドの平均の LP の秒, 根の LP の秒)) にする。
/// - `s`: ループで目的値が動いたとき、試しの前に、破れる clique カットの効き目 (破れ / ノルム) の最大が `ENOMOTO_T_MIP_CLQFB_CAP_EFF` (0.2) 未満なら試さない
///   (cand1114 の根で「使う」になった drayage-25-23・drayage-100-23・neos-827175 は 0.31〜0.38、「使わない」の puriri 0.100・hypothyroid-k1 0.0086・
///   30n20b8 0.085・mzzv42z 0.088・traininstance6 0.053。ただし neos-3656078-kumeu 0.71・supportcase18 0.60 も「使わない」で、効き目だけでは分けられない)。
/// 過去のログ (2026-11-05 以降の 5297 回) で「使う」になった試しは 0.01〜3.2 秒 (neos-3656078-kumeu の 15.5 秒はラウンドの LP が 7〜26 秒)、
/// 遅い試し (puriri 8〜119 秒、hypothyroid-k1 24.7 秒、mushroom 55 秒) はどれも「使わない」だった
fn clqfb_cap() -> &'static str {
    env_str!("ENOMOTO_MIP_CLQFB_CAP").unwrap_or("")
}
use super::lp_api::MipLp;

/// `ENOMOTO_MIP_HL2_D2` = 文字 (既定 `r`、`0` か `off` で使わない。analysis/highsloss2_20261113.md の D2。`r` を既定にしたのは
/// `ENOMOTO_MIP_RESTORE_MAP=b` の既定化と一緒 (利用者の判断、analysis/nodewarm_20261129)。値を渡すと既定の `r` は置き換わる)。待ち行列のノードの保存した基底と
/// LP のカットの行が合わなくなる (取り出したときに基底を戻せず、直前のノードの基底から解き直す) のを防ぐ。
/// - `p`: [`Solver::inactive_cut_mask`] (ノードの分離の前の効いていないカットの一括削除) で、待ち行列のノードの保存した基底で効いている
///   カットを外さない (`ENOMOTO_MIP_HL2_PROTECT_INACTIVE` と同じ)
/// - `a` (D2a): `p` の対象を絞る。守るのは年齢 (効いていない回数) が `ENOMOTO_T_MIP_HL2_PROT_AGE` (30) 以下のものだけ、本数は
///   max(`ENOMOTO_T_MIP_HL2_PROT_ROWS` (0.5) × 元の行の数, 50) まで (年齢の若い順)
/// - `b` (D2b): 待ち行列から取り出したノードの保存した基底で効いていたカットが LP から消えていたら、消えた行を足し直してから
///   保存した基底をそのまま置く (消すときに守られている行の中身を取っておく、[`Solver::d2b_store_deleted`])
/// - `B` (D2b の適応版、analysis/d2adapt_20261113.md): 始めは使わず、木の探索の中で待ち行列から取ったノードの基底の不一致が重いと
///   分かった (スレッドごと) ときから `b` と同じにする ([`Solver::d2b_adapt_check`])。消した行の中身は始めから取っておく
///   (使い始めてからにすると、kasai では使い始める (46〜81 秒) 前に消えた行が多く、足し直しがほとんど失敗した)
/// - `r` (`b`・`B`・`ENOMOTO_MIP_RESTORE_MAP` の `b` と一緒に、既定): 足し直した行が効かなくなったら年齢 `ENOMOTO_T_MIP_D2B_AGE` (5) で外す
///   ([`Solver::remove_aged_cuts`])。足し直しをしないとき (`RESTORE_MAP=0` で `b` なし) は何もしない
/// 保護のデータ (ノードの効いていたカットの番号と待ち行列の参照数) はどの文字でも作る。年齢での削除が保護を守るのは
/// 従来どおり `ENOMOTO_MIP_PROTECT_QUEUE_CUTS` のときだけ
pub(super) fn hl2_d2(c: char) -> bool {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| {
        let mut s = env_def!("ENOMOTO_MIP_HL2_D2", "r").unwrap_or("").to_string();
        if env_str!("ENOMOTO_MIP_HL2_PROTECT_INACTIVE").is_some() {
            s.push('p');
        }
        // `ENOMOTO_MIP_RESTORE_MAP` の `b` (既定、[`restore_map`]): 消えたカットの足し直しは D2b の仕組みを使う
        if restore_map('b') {
            s.push('b');
        }
        s
    })
    .contains(c)
}

/// `ENOMOTO_MIP_HL2_D2` のどれかを使うか (`ENOMOTO_MIP_RESTORE_MAP` も、効いていたカットの番号を作るのでここに入れる。`r` は足し直しが
/// なければ何もしないので入れない)
pub(super) fn hl2_d2_any() -> bool {
    hl2_d2('p') || hl2_d2('a') || hl2_d2('b') || hl2_d2('B') || restore_map_on()
}

/// `ENOMOTO_MIP_RESTORE_MAP=文字` (既定 `b`、`0` か `off` で使わない。analysis/nodewarm_20261129、利用者の判断で既定に): 待ち行列から取ったノードの保存した基底を、
/// 今の LP の行へカットの番号で写す。`i`: 保存した基底で効いていた (論理変数が非基底の) カットのうち今の LP にあるものは、位置が
/// 変わっていても (外した後に分離で戻った) 保存時の状態にする。`b`: 今の LP にないものは足し直す (D2b、[`hl2_d2`] の `b`)。
/// `s` (試作): 写した基底と今の基底 (直前のノードの最適基底) のどちらから解くかを近さで選ぶ ([`Solver::restore_map_pick`])。
/// 両方から解いて比べた反復 (kasai・n5-3・qiu・timtab1) では、いつも写した基底 (`b`) を使う方が選ぶより良かった。
/// 既定の `b` + `HL2_D2` の `r` は P (58 問 × 種 3) で 1 スレッド 1.003 [0.984, 1.023] (neos-911970 が道筋の違いで 1.63 倍)、
/// 4 スレッド 0.991 [0.978, 1.004]。待ち行列のノードの最初の LP の反復は 2〜3 分の 1 になる
pub(super) fn restore_map(c: char) -> bool {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| env_def!("ENOMOTO_MIP_RESTORE_MAP", "b").unwrap_or("").to_string()).contains(c)
}

pub(super) fn restore_map_on() -> bool {
    restore_map('i') || restore_map('b') || restore_map('s')
}

/// LP に加える前のカット (構造変数の係数、右辺、効き目)。
/// lifted flow cover を使うか (`ENOMOTO_MIP_NO_FLOWCOVER` で無効)。
/// HiGHS の lifted cover を CMIR と並べて試すか (`ENOMOTO_MIP_LIFTED_COVER` で有効)。qnet1 では根の下界が
/// 15627 -> 15924 (HiGHS 16022) と上がったが、40 問では 19 -> 17 問 (sgeomean 27.91 -> 29.06) と悪化した
/// (misc07・neos5・binkar10_1・neos-860300 が遅くなった) ので既定では使わない。
/// clique カットの使い方 (`ENOMOTO_MIP_CLIQUE_CUTS`)。`fallback` は根のループを clique なしで回し、ほかのカットで伸びず
/// clique カットで伸びる問題でだけ根の続きで使う ([`Solver::clique_fallback_trial`])。`off` (か `0`) で使わない。
/// 40 問 + 16 問 (4 スレッド・60 秒、`ENOMOTO_T_MIP_CLIQUE_FB_FRAC=0.9` と組んで 2 組) で drayage-25-23 が 2 組とも解け、
/// 40 問は解けた数・不一致とも変わらない。手元 16 スレッドでも確かめて `fallback` を既定にしていた。
/// `sigmoid`・`sigmoid_a` (試作): 根の点数からシグモイドで 1 ラウンドの本数の割合を連続に決める ([`Solver::clique_sig_score`])。
///
/// **cand1119 (2026-11-17、analysis/treeclose_20261114.md 9.74 節) で既定を `sigmoid` にした (係数 `ENOMOTO_T_MIP_CLIQUE_SIG_A` = 1.8・
/// `ENOMOTO_T_MIP_CLIQUE_SIG_B` = 0.41 も既定値に)。`ENOMOTO_MIP_CLIQUE_CUTS=fallback` で以前の既定の動き (係数は `fallback` では使わない)。**
pub(super) fn clique_cuts_mode() -> Option<&'static str> {
    match env_str!("ENOMOTO_MIP_CLIQUE_CUTS") {
        Some("off") | Some("0") => None,
        Some(m) => Some(m),
        None => Some("sigmoid"),
    }
}

/// 試作 `ENOMOTO_MIP_HO5_CUTLP_GAIN` = g (既定では使わない、analysis/highs_only_20261105/G5.md): 主の根のカットのループで、カットを足した LP が
/// 1 回の LP の反復の上限 (最低 1000) の後の進みの判定 (`ENOMOTO_MIP_CUT_LP_CAP_ROBUST` の `p`) で止まったとき、
/// 出発の目的値からの伸びが g x max(|出発の目的値|, 1) 以上なら、カットを外さずに止まったところから続けて解き切る (反復の上限は
/// `ENOMOTO_T_MIP_HO5_CUTLP_GAIN_ITER_MULT` (50) x 上限と行の数の 2 倍の大きい方、時間は 1 回の LP の時間の上限の
/// `ENOMOTO_T_MIP_HO5_CUTLP_GAIN_TIME_MULT` (3) 倍)。neos-4722843-widden (11 万行) は根の LP 8220 反復で上限 1000 になり、最初のカットの LP が
/// 1250 反復で目的値を 472.9 から 9128 まで上げている途中で外され、`ENOMOTO_MIP_CUT_LP_CAP_STOP` で主のループが 0 本で止まっていた。
/// 値なし (`1` など数でない値) は g = 1
fn ho5_cutlp_gain() -> f64 {
    match env_str!("ENOMOTO_MIP_HO5_CUTLP_GAIN") {
        None => 0.0,
        Some(v) => v.parse::<f64>().ok().filter(|g| *g > 0.0).unwrap_or(1.0),
    }
}

/// `ENOMOTO_MIP_CUTSTALL_GAP` (試作、既定では使わない。analysis/cutloop_stop_20261106/B.md): 根 (サブ MIP でない。裏のカットの写しを含む) の
/// カットのループの停滞の判定を、目的値の大きさではなく **ギャップの閉じ方** でも測り、どちらの尺度でも伸びていないラウンドだけを停滞と数える。
/// - 尺度は min(カットで上げた分 (今の値 - ループの始めの値), 暫定解があれば打ち切り値との残りの差)。前者は HiGHS の `evaluateRootNode` の
///   「今までの伸びの 0.1%」と同じ尺度、後者は根のギャップが閉じかけているときに少しの伸びでも続けるため
/// - ラウンドの伸びが割合 × 尺度以下なら新しい尺度で停滞。今までの判定 (目的値の相対変化 1e-4) でも停滞のときだけ停滞と数える (今までより早く止まることはない)
/// - 裏のカットの写しの窓の判定 ([`super::solver::CutJob::record_round`]) も同じ尺度で、窓の伸びが窓のラウンド数 × 割合 × 尺度を超えていれば停滞としない
/// - ラウンドの上限に当たったとき、直近 5 ラウンドの伸びが新しい尺度で停滞でなければ (5 ラウンドの伸び > 5 × 割合 × 尺度) 25 ラウンド延ばす
///   (`ENOMOTO_T_MIP_CUTSTALL_MAX_ROUNDS`、既定 100 まで)。時間の上限 (`ENOMOTO_T_MIP_CUT_TIME_FRAC`) はそのまま効く
///
/// 値: 数 (0 < t < 1) ならその割合、ほかは 1e-3。末尾に `n` を付けるとラウンドの延長をしない (例 `1n`)。
/// unitcal_7 は目的値 1.96e7 に対し 1 ラウンドの伸びが 300〜1000 で、今までの判定では相対変化 1.5e-5〜5e-5 の「停滞」になり 17 ラウンド前後で止まる
/// `ENOMOTO_MIP_CUTSTALL_GAP` の「カットで上げた分」の基準: 外側の最初の根のカットの前の LP の値 (前処理の定数項を足した元の問題の目的値)。
/// 再スタートの後の根や裏のカットの写しも、この値からの伸びを尺度にする (再スタートの後の根の LP の値を基準にすると、伸びが小さい分だけ
/// 少しの伸びでも停滞と数えなくなる。neos-3083819-nubu で再スタートの後の根が 25 ラウンドを延長して回った)。値がなければ NaN
pub(super) static CUTSTALL_BASE: crate::solve_id::Val<u64> = crate::solve_id::Val::new(|| u64::MAX);

pub(super) fn cutstall_base() -> f64 {
    f64::from_bits(CUTSTALL_BASE.load(std::sync::atomic::Ordering::Relaxed))
}

pub(super) fn cutstall_gap() -> Option<(f64, bool)> {
    env_str!("ENOMOTO_MIP_CUTSTALL_GAP").map(|v| {
        let ext = !v.ends_with('n');
        let t = v.trim_end_matches('n').parse::<f64>().ok().filter(|t| *t > 0.0 && *t < 1.0).unwrap_or(1e-3);
        (t, ext)
    })
}

/// 試作 `ENOMOTO_MIP_CUTRND=<文字>` (課題 CUTRND、既定では使わない。analysis/cutrnd_20261112.md): 外側の主の根のカットのループ
/// (サブ MIP・裏のカットの写し・主が続けるループでない) の止め方を、固定のラウンド数でなく「伸びと時間の比」で決める。
/// - `e`: ラウンドの上限に当たったとき、(1) ループの経過 (このスレッドの CPU 時間) が `ENOMOTO_T_MIP_CUTRND_TIME_FRAC` (0.03) × 時間の上限
///   (上限なしは `ENOMOTO_T_MIP_CUTRND_TIME_INF` 秒) 未満、(2) 直近 5 ラウンドの伸びが 5 × `ENOMOTO_T_MIP_CUTRND_GAIN` (1e-3) × 尺度
///   (尺度 = min(ループで上げた分, 暫定解の打ち切り値との残りの差)) を超える、(3) 伸びと時間の比 (直近 5 ラウンドで閉じた尺度の割合 ÷
///   その 5 ラウンドに使った時間の枠に対する割合) が `ENOMOTO_T_MIP_CUTRND_RATE` (0.1) 以上、の 3 つがそろえば 25 ラウンド延ばす
///   (`ENOMOTO_T_MIP_CUTRND_MAX_ROUNDS` (200) まで)。ループ全体の平均の速さとは比べない (tr12-30 は伸びが等比で減るので、最初の
///   ラウンドの大きな伸びに引かれて平均との比はすぐ 2% を切る)
/// - `s`: ループの経過が `ENOMOTO_T_MIP_CUTRND_STOP_FRAC` (0.05) × 時間の上限を超え、伸びと時間の比 ((3) と同じ形、時間の枠は
///   この経過の上限) が `ENOMOTO_T_MIP_CUTRND_STOP_RATE` (0.25) 未満なら止める (伸びが細ったまま長く回る hypothyroid-k1 向け)
/// - `f`: 経過が `e` の時間の枠の内なら、下界も分数の列の数も動かないラウンドを停滞 1 回と数える (既定は 2 回。neos-1456979 は
///   下界が最初の数ラウンド動かず、続ければ上がる)
pub(super) fn cutrnd(c: char) -> bool {
    env_str!("ENOMOTO_MIP_CUTRND").is_some_and(|v| v.contains(c))
}

/// `ENOMOTO_MIP_HO6_STALL` (試作、既定では使わない): 根のカットのループの停滞を、カットで上げた分に対する割合で判定する
/// (根のカットのループ `root_cut_loop` の停滞の判定)。値が数なら割合、ほかの値なら 1e-3。あわせて、ラウンドの上限に当たったときの延長
/// (`ENOMOTO_MIP_CUT_ADAPT_ROUNDS` と同じ、上限 `ENOMOTO_T_MIP_CUT_ADAPT_ROUNDS_CAP`) を、直近 5 ラウンドの伸びが今までの伸びの
/// `ENOMOTO_T_MIP_HO6_STALL_EXT` (既定 0.01) 以上なら行う
/// 根のカットのループの停滞の判定 (相対変化 1e-4) の分母。既定は前処理の定数項 (offset) を除いた内部の目的値
/// (max(|obj|, |prev|, 1))。試作 `ENOMOTO_MIP_STALL_SCALE` (既定では使わない、analysis/dualeq2_20261113.md): `u` は offset を含めた
/// 目的値 (利用者の目的値) で測る、`m` は内部の値と offset 込みの値の小さい方で測る。binkar10_1 は offset が −9.986e5 で内部の値が
/// 1.005e6 (利用者の値 6.7e3) になり、1 周に 0.1% 伸びても毎回停滞と数えられて 6 周で止まる (offset の置き方で打ち切りが変わる)
/// 値に `o` を足すと外側 (サブ MIP でない) だけ、`s` を足すとサブ MIP の中だけで使う (例 `uo`)。
pub(super) fn stall_scale(obj: f64, prev: f64, off: f64, submip: bool) -> f64 {
    let internal = obj.abs().max(prev.abs()).max(1.0);
    let user = (obj + off).abs().max((prev + off).abs()).max(1.0);
    match env_str!("ENOMOTO_MIP_STALL_SCALE") {
        Some(v) if (v.contains('o') && submip) || (v.contains('s') && !submip) => internal,
        Some(v) if v.contains('u') => user,
        Some(v) if v.contains('m') => internal.min(user),
        _ => internal,
    }
}

/// 試作 `ENOMOTO_MIP_STALL_GAPSCALE` (既定は切、analysis/cutgap_20261213 の 3.2 節・6 節): 根のカットのループの停滞の判定 (目的値の相対変化
/// 1e-4 以下) の尺度を、目的値の大きさではなく残りのギャップ (打ち切り値 − 前のラウンドの目的値) で測る。残りのギャップが今の尺度
/// (max(|目的値|, 1)) より小さいときだけ効き、新しい閾値は置かない (「残りのギャップの 1e-4 以下しか閉じないラウンドを停滞と数える」)。
/// 暫定解がなければ今のまま。外側の求解だけ (サブ MIP は今のまま)。dano3_3 は |目的値| 576 に対して根のギャップ全体が 0.11 で、
/// 今の尺度の 1e-4 (0.058) はギャップの半分にあたり、伸びていても停滞と数えて 6 ラウンドで止めていた
pub(super) fn stall_gapscale() -> bool {
    env_str!("ENOMOTO_MIP_STALL_GAPSCALE").is_some_and(|v| v != "0")
}

/// `ENOMOTO_MIP_CUTSEL_HSCORE` (**2026-12-14 から既定で入 (値 `au`。同日 `a` から変更、`=a` で合併なしの a、`=0`・`off` で前の形**。利用者の決定、analysis/worse_dual2_20261212 の 27・28 節): 根のカットの選び方の採点を HiGHS の
/// `HighsCutPool::separate` と同じ 違反量 ÷ (効いている非零の本数 × 効いている係数のノルム) にする場面を広げる。今は選び方の試し
/// (`ENOMOTO_MIP_CUTSEL_PROBE`) が POOL を選んだときだけ使う。試しは根の LP が重い問題 (bab2・uccase9) で飛ばされ、固定費用のネットワーク型では
/// ガードで外される。`a` はその 2 つの場合に HiGHS の採点を使う。bab2 の表のカットは HiGHS と同じ程度に強いが非零が多く、今の採点
/// (違反量 ÷ ノルム) では 1 本も選ばれない (26.3 節)。試しとガードをやめて HiGHS の採点 1 つにする形 (`b`) は P58 + lcgproof の 1T で
/// 1.034 (10teams・neos859080 が大きく遅れる) で、消した (27 節)
pub(super) fn cutsel_hscore() -> bool {
    env_def!("ENOMOTO_MIP_CUTSEL_HSCORE", "au").is_some_and(|v| v.contains('a'))
}

/// `ENOMOTO_MIP_CUTSEL_HSCORE=au` (**2026-12-14 から既定**、利用者の決定、`=a` で合併なし、analysis/worse_dual2_20261212 の 30 節): a で HiGHS の採点に切り替わるラウンドで、
/// HiGHS の採点で選んだ列と既定の採点で選んだ列を、上位から交互に 1 本ずつ採る (同じカットと、既に採ったカットとの平行度が a の上限
/// (`ENOMOTO_T_CUTSEL_HIGHS_MAXPAR`) を超えるものは飛ばす。本数の上限は a と同じ)。a は密でも効くカットを落とし、根の LP が重く選び方の
/// 試しを飛ばす sing326・doon で根が下がった (29 節)。新しい固定の数は置かない
/// 試作 `ENOMOTO_MIP_CUTSEL_HFAM` (既定は切、analysis/worse_dual2_20261212 の 32 節): HiGHS の採点の選び方 ([`Solver::select_cuts_highs`]) で、
/// 全体の下限 (適応の係数 × これまでの最良) を通らなかったカットも、同じ族 (分離器) のそのラウンドの最良の `ENOMOTO_T_CUTSEL_HFAM_FRAC` (0.5) 倍
/// 以上なら残す。`r` は族の最良に対する比で並べ (族の間で交互)、ほかの値は全体の下限を通ったものの後ろに点数順に足す。eil33-2 は LAZYPROBE 入りで
/// 疎なクリークのカットが最良を上げ、表のカットが全部下限の下に落ちていた (31 節)。戻り値は `Some(r か)`
pub(super) fn cutsel_hfam() -> Option<bool> {
    env_str!("ENOMOTO_MIP_CUTSEL_HFAM").filter(|v| *v != "0" && *v != "off").map(|v| v.contains('r'))
}

pub(super) fn cutsel_hscore_union() -> bool {
    env_def!("ENOMOTO_MIP_CUTSEL_HSCORE", "au").is_some_and(|v| v.contains('u'))
}

/// 試作 `ENOMOTO_MIP_CUTSEL_PROBE_RESUME` (既定は切、analysis/cutgap_20261213 の 13 節、HEAD5 の依頼・利用者の方針): 根のカットの選び方の比べ
/// (`ENOMOTO_MIP_CUTSEL_PROBE`) で、勝った側の終わりの状態 (足した行・LP の基底・分離器の状態) からループを続け、比べのラウンドを
/// ループの始めでやり直さない (2026-11-18 に消した `CUTSEL_PROBE_KEEP` と同じ形。消した理由は 2026-11-02 の neos-3083819-nubu の遅れで、
/// 仕組みの欠陥ではなかった。今の先端で測り直す)。勝ち負けの判定は今のまま (手間の時計)。同点の比べ直し・POOL を先に回す形では引き継がない
pub(super) fn cutsel_probe_resume() -> bool {
    env_str!("ENOMOTO_MIP_CUTSEL_PROBE_RESUME").is_some_and(|v| v != "0" && v != "off")
}

/// 試作 `ENOMOTO_MIP_GAINSCALE` (既定は切、analysis/worse_dual2_20261212 の 25・26 節): 根のカットのループの停滞の判定 (相対変化 1e-4 以下を数える) と
/// 表のカットの非零の予算 (`ENOMOTO_MIP_TAB_NNZ_CBC`、`sep_last_gain` が `ENOMOTO_T_MIP_TAB_NNZ_GAIN` 以下でかける) の尺度を、|目的値| から
/// 根の LP からの伸びの合計 G (ループの始めの目的値からの伸び) に替える。閾値は今のまま。HiGHS の `HighsSeparation::separate` も伸びを始めからの伸びと
/// 比べて止める。germanrr (目的値 4.6e7) は 1 ラウンド 1 万近く伸びても |目的値| の 1e-4 に届かず停滞と数え、表の予算も 6 ラウンド目からかかっていた。
/// 値に `s` を含めばサブ MIP にも効かせる (なければ外側だけ)
pub(super) fn gainscale() -> Option<bool> {
    env_str!("ENOMOTO_MIP_GAINSCALE").filter(|v| *v != "0" && *v != "off").map(|v| v.contains('s'))
}

/// [`gainscale`] の尺度: 効かせる求解で G = obj − first_obj > 0 なら G、そうでなければ `None` (今の尺度)
fn gainscale_div(obj: f64, first_obj: f64, submip: bool) -> Option<f64> {
    let sub = gainscale()?;
    let g = obj - first_obj;
    (g > 0.0 && (sub || !submip)).then_some(g)
}

/// 試作 `ENOMOTO_MIP_STALL_GAIN=x[s][w]` (既定では使わない、analysis/gainstall_20261122): 根のカットのループの停滞の尺度を始めからの伸びにする閾値 x、
/// サブ MIP にも効かせるか (`s`)、窓で見る形か (`w`、外側の求解だけ。analysis/gainstall_20261122 の 3 節)
pub(super) fn stall_gain() -> Option<(f64, bool, bool)> {
    static V: std::sync::OnceLock<Option<(f64, bool, bool)>> = std::sync::OnceLock::new();
    *V.get_or_init(|| {
        env_str!("ENOMOTO_MIP_STALL_GAIN").and_then(|v| {
            let sub = v.contains('s');
            let win = v.contains('w');
            v.trim_end_matches(|c: char| c == 's' || c == 'w').parse::<f64>().ok().filter(|x| *x > 0.0).map(|x| (x, sub, win))
        })
    })
}

pub(super) fn ho6_stall_frac() -> Option<f64> {
    env_str!("ENOMOTO_MIP_HO6_STALL").map(|v| v.parse::<f64>().ok().filter(|t| *t > 0.0 && *t < 1.0).unwrap_or(1e-3))
}

fn use_lifted_cover() -> bool {
    env_str!("ENOMOTO_MIP_LIFTED_COVER").is_some()
}

fn use_flow_cover() -> bool {
    env_str!("ENOMOTO_MIP_NO_FLOWCOVER").is_none()
}

/// 旧来の生成 (CMIR・flow cover・cover を別々に作って全て候補に入れる) に戻す (`ENOMOTO_MIP_GEN_OLD`)。
/// 既定は HiGHS と同じく、集約行 1 本 (の向き 1 つ) ごとに `generate_cuts` の候補から効き目の最も大きい 1 本だけ残す。
fn gen_old() -> bool {
    env_str!("ENOMOTO_MIP_GEN_OLD").is_some()
}

/// カットの質 (Wesselmann・Suhl "Implementing cutting plane management and selection techniques" (2012) で最も良かった
/// 重み付き和): 距離 (効き目) + 0.1 × 目的関数との平行度 + 0.1 × 整数台の割合 (カットの非零のうち整数列の割合)。
/// カット選択 (`select_cuts_hybrid`) と、集約行 1 本から作った候補のうち 1 本を残すとき (`keep_best`) に使う。
fn cut_quality(c: &Candidate, p: &MipProblem, cnorm: f64) -> f64 {
    let nc = c.coefs.iter().map(|(_, v)| v * v).sum::<f64>().sqrt();
    let objpar = if cnorm > 0.0 && nc > 0.0 { c.coefs.iter().map(|(j, v)| v * p.cost[j]).sum::<f64>().abs() / (cnorm * nc) } else { 0.0 };
    let intsup = c.coefs.iter().filter(|&(j, _)| p.is_int[j]).count() as f64 / c.coefs.len().max(1) as f64;
    // 係数は `ENOMOTO_T_CUTSEL_W_OBJPAR`・`ENOMOTO_T_CUTSEL_W_INTSUP` (既定 0.1・0.1、cutcoef_20261118 の格子の計測用)
    c.efficacy + super::dyncount_cuts::val(super::dyncount_cuts::W_OBJPAR, tunable!("ENOMOTO_T_CUTSEL_W_OBJPAR", 0.1, f64)) * objpar + super::dyncount_cuts::val(super::dyncount_cuts::W_INTSUP, tunable!("ENOMOTO_T_CUTSEL_W_INTSUP", 0.1, f64)) * intsup
}

/// 試作 `ENOMOTO_MIP_GEN_TYPE` (既定では使わない、analysis/gentype_20261121): [`keep_best`] で、集約行 1 本 (の向き 1 つ) の候補から
/// 1 本だけでなく、カットの種類 ([`super::cuts::gen_kind`]: CMIR・持ち上げつきの被覆・拡張被覆・flow cover) ごとに質の最も大きい 1 本を残す
/// (最大で種類の数だけ)。残す候補はどれも [`finish_cut`] の効き目の下限 (違反 1e-6・効き目 1e-5) を通ったもので、新しい閾値は置かない。
/// 最良との差や似たカットの間引きは全体の選択 (`select_cuts_hybrid` の最良の 0.5 倍の下限・平行度) に任せる。持ち上げつきの被覆を
/// 集約行に当てるかは今までどおり `ENOMOTO_MIP_LIFTED_COVER` で決まる。`keep_best` を使う所 (元の行・経路集約・tableau 行・mcf の集約など) 全てに効く
fn gen_type() -> bool {
    env_str!("ENOMOTO_MIP_GEN_TYPE").is_some()
}

/// `ENOMOTO_MIP_GEN_TOP3` (2026-11-22 に既定化、`=0` で切る。analysis/gentop3_20261121): [`keep_best`] で、集約行 1 本 (の向き 1 つ) から作った候補を
/// 最良 1 本だけでなく、その中で最良の質の `ENOMOTO_T_CUTSEL_MIN_REL` (既定 0.5、全体の選択 `select_cuts_hybrid` の質の下限と同じ値) 倍以上の
/// ものを全部残す (最大 3 本という上限は、一度も届かないので 2026-12-24 になくした: analysis/dynparam_20261223/remove_cuts.md。倍率は `ENOMOTO_T_MIP_GEN_TOP3_REL` で GEN_TOP3 だけ変えられる)。平行度・本数は全体の選択に任せる。`ENOMOTO_MIP_GEN_TYPE` より優先。
/// `ENOMOTO_MIP_GEN_TOP3_LOG` で集約行ごとの候補の数と下限以上の数を `GENTOP3 n above` と出す (診断)
/// 試作 `ENOMOTO_MIP_AGGRSEL` ([`Solver::path_aggregation_highs`] の相手の行を SCIP の点数で選ぶ、analysis/aggrsel_20261121)
/// 試作 `ENOMOTO_MIP_VBCUT=<文字>` (既定では使わない、analysis/vubcut_20261230):
/// - `m`: c-MIR の置き換えの変数上下限の材料を増やす ([`super::cuts::VarBounds::extend_all`])。破れたものも使い、同点の選びも HiGHS に合わせる
/// - `r`: `m`・`c` を外側の根の分離だけで使う (ノードの分離では普段の表)
/// - `c`: LP の点が破っている (行から作った) 変数上下限を、2 非零の候補として足す。どれを残すかは今の選びに任せる
///
/// サブ MIP では使わない
pub(crate) fn vbcut(c: char) -> bool {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| env_str!("ENOMOTO_MIP_VBCUT").filter(|v| *v != "0" && *v != "off").unwrap_or("").to_string()).contains(c)
}

/// 試作 `ENOMOTO_MIP_VB_ROWIMPL` (既定では使わない、analysis/treebound_20261201 §7): 切除平面の変数上下限に、行 1 本ずつからの含意の
/// 変数上下限 ([`VarBounds::add_row_implied`]、HiGHS の `extractCliques` と同じ) を足す
fn vb_rowimpl() -> bool {
    env_str!("ENOMOTO_MIP_VB_ROWIMPL").is_some_and(|v| v != "0")
}

fn aggrsel() -> bool {
    env_str!("ENOMOTO_MIP_AGGRSEL").is_some()
}

/// `ENOMOTO_MIP_FACEEFF` (2026-12-03 から既定、`=0`・`off` で使わない。利用者の承認、P の candp の `pre`。analysis/longpre_20261202 4 節): 根のカットのループで、面の頂点 (最適面の別の頂点) での分離を、
/// 前のラウンドの効率で続けるか決める。効率は「選ばれたカットのうちその点だけから来た本数 ÷ その点の分離の手間」で、面の頂点の方が
/// 今の頂点より低ければ、そのループの以後のラウンドでは面の頂点の分離をしない。新しい閾値は置かない (比べ先は必ず払う今の頂点の分離)。
/// 最初のラウンドは記録がないので今までどおり回す。supportcase6 は 1 ラウンド目に今の頂点 13 秒・面の頂点 9 秒で、選ばれた 36 本のうち面の頂点から 12 本
pub(super) fn faceeff_on() -> bool {
    env_def!("ENOMOTO_MIP_FACEEFF", "1").is_some()
}

thread_local! {
    /// 根の分離の並列の部分 (表の行の集約・元の行と zerohalf と clique・経路集約) で、作業のスレッドが使った手間 ([`crate::ticks::total`]) の合計。
    /// 手間はスレッドごとに数えるので、主のスレッドの手間には載らない (載る量は仕事の割り振りで揺れる)。数えるだけで、道筋には使わない
    /// (`ENOMOTO_MIP_FACEEFF2` の `b` と `ENOMOTO_MIP_SEPCLK` が読む)
    static SEP_PAR_TICKS: std::cell::Cell<f64> = const { std::cell::Cell::new(0.0) };
}

/// `ENOMOTO_MIP_FACEEFF2=<文字の並び>` (既定 `ab`、`=0`・`off` で前の形。analysis/shiftreg_20261223 の 13・14 節、sepclk/sum_s123.txt): [`faceeff_on`] の判定を揺れにくくする。
/// 既定にしたのは 2026-12-24 (利用者の承認): SEPCLK=pct と合わせて P58 4T 種 1〜3 で (秒+10) の比 0.995 [0.976, 1.015]、解けた数 157 → 158、
/// 目的値の食い違いなし。nw04 の round 0 の 2 本対 2 本の判定が、前の形では種で off/keep と揺れたのが 3 種とも off にそろう。
/// - `a`: 面の頂点の側に「1 本少なくても勝つ」ことを求める。keep は `(nf - 1) / 面の手間 >= nc / 今の手間` のときだけ (面の頂点の分離は
///   払わなくてもよい手間なので、本数の粒 (1 本) より小さい手間の差では続けない)。どちらも 0 本なら今までと同じ keep
/// - `b`: 面の頂点・今の頂点の手間に、分離の並列の部分で作業のスレッドが使った手間 ([`SEP_PAR_TICKS`]) も足す (4T でも割り振りによらない)
fn faceeff2(ch: char) -> bool {
    env_def!("ENOMOTO_MIP_FACEEFF2", "ab").is_some_and(|v| v.contains(ch))
}

/// `ENOMOTO_MIP_SEPCLK=<文字の並び>` (既定 `pct`、`=0`・`off` で前の形。analysis/shiftreg_20261223 の 15 節。既定にした理由と数字は [`faceeff2`] と同じ、2026-12-24 利用者の承認):
/// [`faceeff_clock`] の `b` と同じく、根の分離の並列の部分で
/// 作業のスレッドが使った手間 ([`SEP_PAR_TICKS`]) も足した時計を、ほかの「成果 ÷ 手間」の判断にも使う。1T では作業のスレッドがないので値は変わらない。
/// - `p`: カットの選びの比べ (CUTSEL_PROBE) の経過・予算 (`ENOMOTO_MIP_TICKS` の `c`・`ENOMOTO_MIP_CUTSEL_PROBE_SEPW` の手間の時計)
/// - `c`: 根のカットのループの CPU の上限 (`cap_clock` が手間の秒のとき、`ENOMOTO_MIP_TICKS` の `w`)
/// - `t`: 木の深さの見積もりに渡す根のカットの手間 (`treedepth::root_cuts`)
fn sepclk(ch: char) -> bool {
    env_def!("ENOMOTO_MIP_SEPCLK", "pct").is_some_and(|v| v.contains(ch))
}

/// 根の分離の並列の部分の終わり: 作業のスレッドの手間の合計 `sum` を [`SEP_PAR_TICKS`] に足す。`ENOMOTO_MIP_TICKPAR` の `c`
/// ([`crate::ticks::tickpar`]) なら、待った長さに当たる分は主のスレッドの手間に足し、[`SEP_PAR_TICKS`] には残りだけを足す
/// (両方を足した時計 ([`probe_clock`] など) の値は変わらない)。待った長さは、割り振りが決まっていれば一番長いスレッドの手間 `longest`、
/// 早い者勝ちで取るなら平均 `sum / nth` から、その間に主のスレッドが使った手間 `main` を引いたもの
fn sep_par_done(sum: f64, nth: usize, longest: Option<f64>, main: f64) {
    let wait = (longest.unwrap_or(sum / nth.max(1) as f64) - main).max(0.0);
    crate::ticks::add_wait('c', crate::ticks::SEP, wait);
    let counted = if crate::ticks::tickpar('c') { wait } else { 0.0 };
    SEP_PAR_TICKS.with(|c| c.set(c.get() + sum - counted));
}

fn sep_par_ticks() -> f64 {
    SEP_PAR_TICKS.with(|c| c.get())
}

/// `ENOMOTO_MIP_SEPCLK` の `p` ([`sepclk`]): カットの選びの比べの手間の時計
fn probe_clock() -> f64 {
    crate::ticks::total() + if sepclk('p') { sep_par_ticks() } else { 0.0 }
}

/// `ENOMOTO_MIP_SEPCLK` の `c` ([`sepclk`]): 根のカットのループの上限の時計 ([`super::cap_clock`]、手間の秒のときだけ作業のスレッドの分を足す)
pub(super) fn cap_clock_sep() -> f64 {
    super::cap_clock() + if sepclk('c') && super::ticks_on('w') { sep_par_ticks() * 1e-9 } else { 0.0 }
}

/// `ENOMOTO_MIP_SEPCLK` の `t` ([`sepclk`]): 木の深さの見積もりに渡す根のカットの手間の時計
fn root_cuts_clock() -> f64 {
    crate::ticks::total() + if sepclk('t') { sep_par_ticks() } else { 0.0 }
}

/// [`faceeff_on`] の手間の時計: このスレッドの手間、`ENOMOTO_MIP_FACEEFF2` の `b` なら作業のスレッドの分も足す
fn faceeff_clock() -> f64 {
    crate::ticks::total() + if faceeff2('b') { SEP_PAR_TICKS.with(|c| c.get()) } else { 0.0 }
}

/// 試作 `ENOMOTO_MIP_SCIPAGG` (既定では使わない。analysis/cutgap_20261123 の 3 節): HiGHS の経路集約の移植 ([`Solver::path_aggregation_highs`]) を
/// SCIP の sepa_aggregation の止め方・選び方にする。(1) 段の上限 (6) を外し、消せる連続変数 (境界から離れたもの) が無くなるか相手の行が無くなるまで足す
/// (行は 1 本 1 度)。(2) 始点の行と相手の行を SCIP の行の点数 (`ENOMOTO_MIP_AGGRSEL` の点数に密度・すき間の項を足したもの) で選ぶ。(3) 境界から最も遠い
/// 連続変数を消す行が無ければ次に遠いものを試す。istanbul-no-cutoff では SCIP の段の上限 0・1・6 で根が 85.7・114.9・136.6 と伸びる
/// 試作 `ENOMOTO_MIP_CUTROBUST` (既定では使わない、analysis/cutrobust_20261124): 根の LP が双対退化して最適面が広いとき、
/// 候補のカットを最適面の複数の点 (今の頂点 x* と、面の頂点の分離が解いた頂点) で測って選ぶ ([`Solver::cutrobust_rescore`])。
/// 1 本のカットで LP の下界が上がるのは、そのカットが最適面を丸ごと切るとき (面の全ての点で違反するとき) だけなので、
/// 頂点 1 つでの違反ではなく、手元の面の点での違反の最小を効き目とみる。値:
/// - `m`: 手元の面の点の全部で違反する候補が 1 本でもあれば、それだけを残し、効き目をその最小にする (なければ何もしない)
/// - `a`: 効き目を手元の点での効き目の平均にする (候補は捨てない。効き目を使う選び方 (hybrid) にだけ効く)
/// - `g`: LP が双対退化している (被約費用 0 の非基底がある) ラウンドで、候補を 1 本ずつ LP (の写し) に足して解き直し、
///   下界の伸び (カット 1 本を足した LP の値 − 今の値) を測る。この値は着いた頂点・基底によらない (LP とカットだけで決まる)。
///   伸びが正の候補が 1 本でもあれば、伸びが 0 の候補 (最適面の中で頂点を移すだけのカット) を捨てる。測るのは効き目の大きい順に、
///   面の LP と同じ時間の上限 (全体の 2%、最低 1 秒) まで (測れなかった候補は捨てない)
pub(super) fn cutrobust_mode() -> Option<char> {
    env_str!("ENOMOTO_MIP_CUTROBUST").and_then(|v| v.chars().next()).filter(|c| matches!(c, 'm' | 'a' | 'g'))
}

/// 試作 `ENOMOTO_MIP_CUTVERT` (既定では使わない、analysis/cutrobust_20261124): 根のカットのループの各ラウンドで、LP が双対退化している
/// (被約費用 0 の非基底がある) とき、分離の前に最適面の上の別の頂点へ移る ([`Solver::cutvert_move`])。値:
/// - `q`: 整数列の分数の度合い Σ min(f, 1 − f) を、双対退化の非基底を入れる軸の入れ替え ([`crate::simplex::mip_lp::TwoStageLp::optface_move`]
///   の `q`) で局所最大まで増やす (増やす入れ替えがなくなったら止まる。候補は全部比べる)
pub(super) fn cutvert_mode() -> Option<char> {
    env_str!("ENOMOTO_MIP_CUTVERT").and_then(|v| v.chars().next()).filter(|c| matches!(c, 'q'))
}

/// 試作 `ENOMOTO_MIP_CAPAGG` ([`Solver::cap_aggregation`]、既定では使わない) の札: `1` = 根のカットのループの中、`f` = ループの前の段、
/// `a` = ループの後の段 (伸びたらループに戻る)、`c` = カットの行も足し合わせに使う、`d` = 根の終わりで双対値が 0 の行を LP から外す ([`Solver::capagg_thin`])、`m` = 段の手間を、伸び ÷ 手間 の平均と直前の LP の手間で抑える、`x` = 照合の負の対照
fn capagg(c: char) -> bool {
    env_str!("ENOMOTO_MIP_CAPAGG").is_some_and(|v| v.contains(c))
}

fn scipagg_on() -> bool {
    env_str!("ENOMOTO_MIP_SCIPAGG").is_some()
}

fn gen_top3() -> bool {
    env_str!("ENOMOTO_MIP_GEN_TOP3").is_none_or(|v| v != "0")
}

/// `cands[n0..]` のうち質 ([`cut_quality`]、`ENOMOTO_MIP_KEEP_BEST_EFF` なら効き目だけ) の最も大きい 1 本だけ残す
/// (`ENOMOTO_MIP_GEN_TYPE` では種類ごとに 1 本、[`gen_type`])。
/// 試作 `ENOMOTO_MIP_OBJSTEPCUT` (既定では使わない。analysis/objstepcut_20261122): 目的値に刻み g があるとき (費用のある列が全て整数か整数値に
/// 固定され、費用が g の整数倍。[`MipProblem::objective_step_bounds`])、外側の根で LP の値 z を刻みに切り上げた L = ⌈z/g⌉ g から
/// 行 Σ (c_j/g) x_j ≥ ⌈z/g⌉ (係数・右辺が整数の妥当な不等式。整数解の目的値は g の倍数で z 以上なので L 以上) を作る。
/// `a`: LP の行 (カット) として入れる (⌈z/g⌉ が前に入れた値より上がったときだけ、LP 解を切るときだけ)。
/// `b`: LP には入れず、分離の材料 (経路集約・tableau 以外の集約の相手、行の活動量を変数に持つ CutVars) にだけ足す。新しい閾値はない
pub(super) fn objstepcut_mode() -> Option<char> {
    env_str!("ENOMOTO_MIP_OBJSTEPCUT").and_then(|v| v.chars().next()).filter(|c| *c == 'a' || *c == 'b')
}

thread_local! {
    /// `ENOMOTO_MIP_OBJSTEPCUT=a`: この根のカットのループで LP に入れた右辺 ⌈z/g⌉ (ループの始めに消す)
    pub(super) static OBJSTEP_LAST: std::cell::Cell<f64> = const { std::cell::Cell::new(f64::NEG_INFINITY) };
}

/// 最適面の頂点での表の行の照合 (`tab_memo`) を計るか: 照合は診断 (`ENOMOTO_MIP_DEBUG_FACE` の数) と試作 `ENOMOTO_MIP_FACE_TAB_SKIP` にしか
/// 使わないので、`ENOMOTO_MIP_EFFFIX` の `t` ならそのどちらかのときだけ計る (候補・選び方は変わらない)
fn tab_memo_used() -> bool {
    !super::efffix('t') || env_str!("ENOMOTO_MIP_FACE_TAB_SKIP").is_some() || env_str!("ENOMOTO_MIP_DEBUG_FACE").is_some()
}

/// `cn`: 目的係数のノルム (`ENOMOTO_MIP_EFFFIX` の `k` なら求解器が 1 度だけ計った値 [`Solver::cost_norm`]。`None` なら毎回計る (前の形))
fn keep_best(cands: &mut Vec<Candidate>, n0: usize, p: &MipProblem, cn: Option<f64>) {
    if cands.len() <= n0 + 1 {
        return;
    }
    let eff_only = env_str!("ENOMOTO_MIP_KEEP_BEST_EFF").is_some();
    let cnorm = cn.unwrap_or_else(|| p.cost.iter().map(|c| c * c).sum::<f64>().sqrt());
    if super::efffix_check() && cn.is_some() {
        let o = p.cost.iter().map(|c| c * c).sum::<f64>().sqrt();
        super::efffix_report('k', o.to_bits() == cnorm.to_bits(), &|| format!("cost norm {o} vs {cnorm}"));
    }
    let q = |c: &Candidate| if eff_only { c.efficacy } else { cut_quality(c, p, cnorm) };
    if gen_top3() || env_str!("ENOMOTO_MIP_GEN_TOP3_LOG").is_some() {
        let mut sc: Vec<(f64, usize)> = (n0..cands.len()).map(|i| (q(&cands[i]), i)).collect();
        // 質の高い順、同じなら前の位置 (決定的)
        sc.sort_by(|a, b| b.0.total_cmp(&a.0).then(a.1.cmp(&b.1)));
        // `ENOMOTO_T_MIP_GEN_TOP3_REL` (GEN_TOP3 専用の倍率、analysis/gentop3_20261121 の 6 節): 未指定なら全体の選択と共用の
        // `ENOMOTO_T_CUTSEL_MIN_REL` (0.5) と同じ
        let rel = tunable!("ENOMOTO_T_MIP_GEN_TOP3_REL", f64::NAN, f64);
        let rel = if rel.is_nan() { tunable!("ENOMOTO_T_CUTSEL_MIN_REL", 0.5, f64) } else { rel };
        let lim = rel * sc[0].0;
        let above = sc.iter().take_while(|s| s.0 >= lim).count();
        if env_str!("ENOMOTO_MIP_GEN_TOP3_LOG").is_some() {
            eprintln!("GENTOP3 {} {above}", sc.len());
        }
        if gen_top3() {
            let keep: Vec<usize> = sc.iter().take(above.max(1)).map(|s| s.1).collect();
            let mut rest: Vec<Option<Candidate>> = cands.split_off(n0).into_iter().map(Some).collect();
            for i in keep {
                cands.push(rest[i - n0].take().unwrap());
            }
            return;
        }
    }
    if gen_type() {
        // 種類ごとの最良 (種類の番号, 位置, 質)。残す順は最初に現れた種類の順 (決定的)
        let mut best: Vec<(u8, usize, f64)> = Vec::new();
        for i in n0..cands.len() {
            let (k, qi) = (cands[i].kind, q(&cands[i]));
            match best.iter_mut().find(|b| b.0 == k) {
                Some(b) if qi > b.2 => {
                    b.1 = i;
                    b.2 = qi;
                }
                Some(_) => {}
                None => best.push((k, i, qi)),
            }
        }
        let mut kept: Vec<Candidate> = Vec::with_capacity(best.len());
        let mut rest = cands.split_off(n0);
        best.sort_by_key(|b| b.1);
        // 位置の大きい方から取り出す (swap_remove で動くのは後ろの要素だけなので、残りの位置は変わらない)
        for b in best.iter().rev() {
            kept.push(rest.swap_remove(b.1 - n0));
        }
        kept.reverse();
        cands.extend(kept);
        return;
    }
    let mut bi = n0;
    let mut bq = q(&cands[n0]);
    for i in n0 + 1..cands.len() {
        let qi = q(&cands[i]);
        if qi > bq {
            bi = i;
            bq = qi;
        }
    }
    cands.swap(n0, bi);
    cands.truncate(n0 + 1);
}

/// `ENOMOTO_MIP_CUTSEL_PROBE_KEEP` の比べの片側の終わりの状態 (足した行・LP の状態・分離器の状態・回ったラウンド数)
/// 試作 `ENOMOTO_MIP_OPTFACE_PARCUTS` の `k`: 勝ち残りの取り決めに、まだ届けていなければループを抜けたときの下界を届ける
struct RaceReport {
    race: Option<(std::sync::Arc<super::solver::CutRace>, usize)>,
    obj: f64,
}

impl Drop for RaceReport {
    fn drop(&mut self) {
        if let Some((r, id)) = self.race.take() {
            r.report(id, self.obj);
        }
    }
}

/// `ENOMOTO_MIP_EFFFIX` の `r` ([`Separator::probe_cut_mode_r`]): 1 ラウンドだけの比べの終わりの状態と、そのラウンドの記録
/// (伸びと手間 `h0`・足した本数 `nadd`・手間 `w`・クリークの行の数 `clq`)
pub(super) struct ProbeResume<S> {
    end: ProbeEnd<S>,
    h0: (f64, f64),
    nadd: usize,
    w: f64,
    clq: usize,
}

pub(super) struct ProbeEnd<S> {
    pub(super) rows: Vec<(Vec<(usize, f64)>, f64, f64)>,
    lp: S,
    rng: u64,
    tab: (crate::fixhash::HashMap<usize, u64>, u8, (u64, u64), u64, u64),
    face: (f64, usize, bool, f64, f64),
    sel: (f64, f64),
    iters: u64,
    rounds: usize,
    /// 1 ラウンド目の手間 ([`crate::ticks::raw`] の差。`ENOMOTO_MIP_EFFFIX` の `r` の続きで、やり直したときと同じ量を足す)
    tk0: [u64; crate::ticks::NK],
    /// 終わりの LP 解の分数の列の数 (試作 `ENOMOTO_MIP_CLIQUE_CUTS=probe` の判定に使う)
    nfrac: usize,
    /// 試作 `ENOMOTO_MIP_CUTSEL_PROBE_ALLBACK` ([`probe_allback`]): 終わりの分離の状態の全部
    all: Option<(Box<SepState>, Option<Box<SepStats>>)>,
}

/// `ENOMOTO_MIP_CUTSEL_PROBE_SEP1` (2026-12-26 から既定、`=0` で毎回分離し直す、`c` で分離し直して突き合わせる。道筋は変わらない): 比べの既定の側の 1 ラウンド目の分離の結果。
/// POOL の側の 1 ラウンド目と、比べの後の本番の 0 ラウンド目は、同じ LP の同じ点から同じ状態で分離するので、分離し直さずにこれを使う (analysis/hloss_20261226 の 9 節)
#[derive(Clone)]
pub(super) struct ProbeSep0 {
    x: Vec<f64>,
    m: usize,
    cands: (Vec<Candidate>, Vec<Candidate>),
    rng: u64,
    /// 分離の後の状態の全部 (`tls` は使わない) と、統計のうち判断に使う値 (tableau の記憶の数え・面の頂点の時間と手間・並列の分離の CPU 時間)
    sep: SepState,
    st: ((u64, u64), u64, u64, f64, usize, f64),
    face_tk: f64,
    /// 並列の部分で作業のスレッドが使った手間 ([`SEP_PAR_TICKS`])
    par_tk: f64,
    iters: u64,
    tk: [u64; crate::ticks::NK],
}

/// 比べの 1 回 ([`Solver::probe_cut_mode_r`]) の途中の状態 (始め [`Solver::probe_begin`]・LP の前 [`Solver::probe_pre`]・LP の後 [`Solver::probe_post`]・
/// 終わり [`Solver::probe_finish`] に分けた。2 つの側を 1 ラウンドずつ交互に進める形 (消した試作 `CUTSEL_PROBE_PAR`、cutgap 15 節) や、
/// 分離器の状態の作り直し (sepstate の 2c) で使う)
pub(super) struct ProbeRun<S> {
    pool: bool,
    k: usize,
    deadline: std::time::Instant,
    keep: bool,
    t0: std::time::Instant,
    obj0: f64,
    st0: S,
    m0: usize,
    keep_sel: (f64, f64),
    keep_rng: u64,
    keep_tab: (crate::fixhash::HashMap<usize, u64>, u8, (u64, u64), u64, u64),
    keep_face: (f64, usize, bool, f64, f64),
    keep_iters: u64,
    /// 試作 `ENOMOTO_MIP_CUTSEL_PROBE_ALLBACK` ([`probe_allback`]): 始めの分離の状態の全部
    keep_all: Option<(Box<SepState>, Option<Box<SepStats>>)>,
    cap: f64,
    td_c: bool,
    tk_c: bool,
    tk0: f64,
    tk_budget: f64,
    /// この側の手間の累計 (`TIMEDEP` の `c`・`CUTSEL_PROBE_WORK`、続きの 1 ラウンド目の分も含む)
    w_side: f64,
    root_it: f64,
    gain: f64,
    hist: Vec<(f64, f64)>,
    nadd_hist: Vec<usize>,
    nadd: usize,
    all_rows: Vec<(Vec<(usize, f64)>, f64, f64)>,
    fit_d: bool,
    /// 次のラウンドの番号
    r: usize,
    tk_round0: [u64; crate::ticks::NK],
    tk_a: [u64; crate::ticks::NK],
    before: f64,
    it_r0: u64,
    done: bool,
}

thread_local! {
    /// 診断 `ENOMOTO_MIP_INTVUB_CHECK` の数 (デバッグ解を切らない, 切る (デバッグ解が大域的な境界の中), 切る (境界の外))
    static INTVUB_CHECK: std::cell::RefCell<[u64; 3]> = const { std::cell::RefCell::new([0; 3]) };
}

/// 係数の並びの読み口: 組の並び `[(usize, f64)]` と [`Coefs`] の両方を受ける関数 (内積・指紋・プールに入れる所) に使う
trait CoefSeq {
    fn clen(&self) -> usize;
    fn cat(&self, k: usize) -> (usize, f64);
    fn citer(&self) -> impl Iterator<Item = (usize, f64)> + '_;
}

impl CoefSeq for [(usize, f64)] {
    #[inline]
    fn clen(&self) -> usize {
        self.len()
    }
    #[inline]
    fn cat(&self, k: usize) -> (usize, f64) {
        self[k]
    }
    #[inline]
    fn citer(&self) -> impl Iterator<Item = (usize, f64)> + '_ {
        self.iter().copied()
    }
}

impl CoefSeq for Coefs {
    #[inline]
    fn clen(&self) -> usize {
        self.len()
    }
    #[inline]
    fn cat(&self, k: usize) -> (usize, f64) {
        self.at(k)
    }
    #[inline]
    fn citer(&self) -> impl Iterator<Item = (usize, f64)> + '_ {
        self.iter()
    }
}

/// 分離の候補の係数 (列の番号と値の並び)。候補は選び方ごとに一覧ごと写す (既定の採点と HiGHS の採点の列、点を足した別枠の [`Candidate`]) ので
/// 中身は共有する。番号は 4 バイトで値と分けて持ち、番号の並びが同じ候補どうし (1 つの行の表と裏から作ったもの) は番号も共有する
/// ([`Coefs::share_index`])。rail02 4T では 1 ラウンドの候補が非零 2 億あり、16 バイトの組で 3.2 GB、写しも別に持つと 6.3 GB だった
/// (analysis/memtree_20261224)
#[derive(Clone)]
struct Coefs {
    idx: std::sync::Arc<[u32]>,
    val: std::sync::Arc<[f64]>,
}

impl PartialEq for Coefs {
    fn eq(&self, o: &Self) -> bool {
        (std::sync::Arc::ptr_eq(&self.idx, &o.idx) || self.idx == o.idx) && self.val == o.val
    }
}

impl Coefs {
    #[inline]
    fn len(&self) -> usize {
        self.idx.len()
    }
    #[inline]
    fn iter(&self) -> impl ExactSizeIterator<Item = (usize, f64)> + DoubleEndedIterator + Clone + '_ {
        self.idx.iter().zip(self.val.iter()).map(|(&j, &a)| (j as usize, a))
    }
    #[inline]
    fn at(&self, k: usize) -> (usize, f64) {
        (self.idx[k] as usize, self.val[k])
    }
    fn to_vec(&self) -> Vec<(usize, f64)> {
        self.iter().collect()
    }
    /// [`cut_fingerprint`]
    fn fingerprint(&self, rhs: f64) -> u64 {
        fingerprint_of(self, rhs)
    }
    /// [`sparse_dot`]
    fn dot(&self, o: &Coefs) -> f64 {
        dot_of(self, o)
    }
    /// [`cut_parallelism`]
    fn parallelism(&self, o: &Coefs) -> f64 {
        parallelism_of(self, o)
    }
    /// 番号の並びが `o` と同じなら、`o` の番号を指して自分の分を手放す
    fn share_index(&mut self, o: &Coefs) {
        if !std::sync::Arc::ptr_eq(&self.idx, &o.idx) && self.idx == o.idx {
            self.idx = o.idx.clone();
        }
    }
}

impl From<Vec<(usize, f64)>> for Coefs {
    fn from(v: Vec<(usize, f64)>) -> Self {
        Coefs { idx: v.iter().map(|&(j, _)| j as u32).collect(), val: v.iter().map(|&(_, a)| a).collect() }
    }
}

/// 1 つの行から作った候補 `cs` の中で、番号の並びが同じものは番号を共有する ([`Coefs::share_index`])。表と裏の候補は多くが同じ列を持つ
fn share_row_index(cs: &mut [Candidate]) {
    for i in 1..cs.len() {
        let (a, b) = cs.split_at_mut(i);
        for o in a.iter() {
            b[0].coefs.share_index(&o.coefs);
            if std::sync::Arc::ptr_eq(&b[0].coefs.idx, &o.coefs.idx) {
                break;
            }
        }
    }
}

#[derive(Clone)]
struct Candidate {
    coefs: Coefs,
    rhs: f64,
    efficacy: f64,
    /// 根の選択を通さずに LP に入れる (implied bound カット)。
    forced: bool,
    /// どの分離器から来たか (診断 `ENOMOTO_MIP_DEBUG_SEPPROF` の集計用。[`sepprof`] の `SRC_*`、面の頂点なら + `SRC_FACE`)
    src: u8,
    /// 元の行 1 本ずつの分離 (`SRC_ROWS`) の中の種類 (`ENOMOTO_MIP_SEPSTAT` の集計だけに使う、[`super::cuts::GenKind`]。
    /// 0: CMIR (と種類の分からないもの)、1: 持ち上げつきの被覆、2: 拡張被覆、3: flow cover)
    sub: u8,
    /// [`generate_cuts`] の種類 ([`super::cuts::gen_kind`]、ほかは 0)。試作 `ENOMOTO_MIP_GEN_TYPE` の [`keep_best`] で使う
    kind: u8,
}

/// 診断 (`ENOMOTO_MIP_DEBUG_SEPPROF`): 根のカットのループの 1 ラウンドの時間を段階ごとに集計する (スレッドごと)。
/// 根のループ (裏のループ・サブ MIP を除く) の終わりに、段階ごとの合計とラウンドあたりの時間、分離器ごとの候補と採った本数を出す
/// `ENOMOTO_MIP_CUTSEL_PROBE` の根の比べの結果 (0 = まだ、1 = 既定、2 = POOL)。外側の最初の根で決め、背景のカットの求解 (別のスレッド) と
/// 再スタートの後の根も同じ値を見る
pub(super) static CUT_PROBE_CHOICE: crate::solve_id::PerSolve<u8> = crate::solve_id::PerSolve::new();

/// 試作 `ENOMOTO_MIP_BIGMCYC` の `e` ([`super::bigmcyc_eff`]): 大 M の順序の節の候補の `sub` の印 (出どころは `SRC_EXTRA`)
const SUB_BIGMCYC: u8 = 201;
/// `ENOMOTO_MIP_MTZ` ([`super::mtz`]) の候補の `sub` の印
const SUB_MTZ: u8 = 202;
/// 試作 `ENOMOTO_MIP_BALCUT` ([`super::balcut`]) の候補の `sub` の印
const SUB_BALCUT: u8 = 203;

pub(super) mod sepprof {
    use std::cell::RefCell;
    pub const SRC_EXTRA: u8 = 0;
    pub const SRC_ROWS: u8 = 1;
    pub const SRC_ZH: u8 = 2;
    pub const SRC_CLIQUE: u8 = 3;
    pub const SRC_IMPLBD: u8 = 4;
    pub const SRC_PATHH: u8 = 5;
    pub const SRC_PATH: u8 = 6;
    pub const SRC_TAB: u8 = 7;
    pub const SRC_POOL: u8 = 8;
    pub const SRC_MCF: u8 = 9;
    /// 試作 `ENOMOTO_MIP_MUSHAGG` の候補 (以前は `SRC_ROWS` に数えていた。`ENOMOTO_MIP_MODKVB` も使っていたが 2026-11-18 に削除)
    pub const SRC_MODK: u8 = 10;
    /// 試作 `ENOMOTO_MIP_RLT` ([`super::super::rlt`]): 行に隠れた積からの RLT カット
    pub const SRC_RLT: u8 = 11;
    pub const NSRC: usize = 12;
    pub const SRC_FACE: u8 = 16;
    pub const SRC_NAMES: [&str; NSRC] = ["extra", "rows", "zerohalf", "clique", "implbd", "path_highs", "path", "tableau", "pool", "mcf", "modk", "rlt"];
    /// 段階 (時間)。separate() の中の段階は今の頂点 (0..) と面の頂点 (+ NSEP) を分ける
    pub const T_SETUP: usize = 0;
    pub const T_ROWS: usize = 1;
    pub const T_ZH: usize = 2;
    pub const T_CLIQUE: usize = 3;
    pub const T_IMPLBD: usize = 4;
    pub const T_PATHH: usize = 5;
    pub const T_PATH: usize = 6;
    pub const T_TABSEL: usize = 7;
    pub const T_TABAGG: usize = 8;
    pub const T_TABGEN: usize = 9;
    pub const T_MCF: usize = 10;
    pub const T_FINISH: usize = 11;
    pub const NSEP: usize = 12;
    pub const T_FACE_PREP: usize = 2 * NSEP;
    pub const T_FACE_LP: usize = 2 * NSEP + 1;
    pub const T_POOL: usize = 2 * NSEP + 2;
    pub const T_SELECT: usize = 2 * NSEP + 3;
    pub const T_ADDROWS: usize = 2 * NSEP + 4;
    pub const T_LP: usize = 2 * NSEP + 5;
    pub const T_REMOVE: usize = 2 * NSEP + 6;
    pub const T_ROUND: usize = 2 * NSEP + 7;
    pub const NT: usize = 2 * NSEP + 8;
    pub const SEP_NAMES: [&str; NSEP] = ["setup", "rows", "zerohalf", "clique", "implbd", "path_highs", "path", "tab_select", "tab_btran_agg", "tab_gen", "mcf", "finish(in)"];
    #[derive(Default)]
    pub struct Prof {
        pub t: [f64; NT],
        /// 候補と採った本数 [面か][分離器]
        pub cands: [[usize; NSRC]; 2],
        pub chosen: [[usize; NSRC]; 2],
        /// 採ったカットの非零の和 [面か][分離器] (密なカットがどこから来るか、analysis/bighighs_20261201)
        pub chosen_nnz: [[usize; NSRC]; 2],
        /// 生のカットの数 (finish_cut に渡した数) と通った数 (今の頂点・面の頂点)
        pub raw: [usize; 2],
        pub fin: [usize; 2],
        pub face_solves: usize,
        pub face_used: usize,
        pub rounds: usize,
        /// tableau 行の並列の形 (主のスレッド): BTRAN・集約・作業のスレッドへ渡す待ち・残りを受け取る待ち (秒)、行の数
        pub tab_par: [f64; 4],
        pub tab_rows: usize,
        /// 前の [`add`]・[`lap`] からの壁時計の秒と手間 ([`crate::ticks::total_quiet`] の秒) を、その段階に足したもの
        /// (段階を順に回る所の、手間の時計と壁時計のずれを段階ごとに見る。`T_ROUND`・`T_FINISH` は入れ子なので数えない)
        pub since_w: [f64; NT],
        pub since_tk: [f64; NT],
        /// 選び方 ([`super::select_cuts_hybrid_anchor`]) で落ちた理由 [分離器][質が最良の min_rel 倍未満, 平行, 本数の上限, 採った]
        /// と、質が足りずに落ちた候補の「質 ÷ 最良」の和・非零の和 (診断 `ENOMOTO_MIP_DEBUG_SEPPROF`、analysis/rootbound_20261222)
        pub rej: [[usize; 4]; NSRC],
        pub rej_rel: [f64; NSRC],
        pub rej_nnz: [usize; NSRC],
        pub chosen_eff: [f64; NSRC],
        pub rej_eff: [f64; NSRC],
    }
    thread_local! {
        pub static PROF: RefCell<Prof> = RefCell::new(Prof::default());
        /// 今 separate() が面の頂点で動いているか
        pub static AT_FACE: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    }
    pub fn on() -> bool {
        env_str!("ENOMOTO_MIP_DEBUG_SEPPROF").is_some()
    }
    pub fn add(k: usize, secs: f64) {
        PROF.with(|p| p.borrow_mut().t[k] += secs);
        if on() && k != T_ROUND && k % NSEP != T_FINISH {
            since(k);
        }
    }
    thread_local! {
        /// [`since`] が前に見た (時刻, 手間)
        static SINCE_LAST: std::cell::Cell<Option<(std::time::Instant, f64)>> = const { std::cell::Cell::new(None) };
    }
    /// 診断: 前の呼び出しからの壁時計と手間を段階 `k` に足す (振る舞いは変えない)
    fn since(k: usize) {
        let now = std::time::Instant::now();
        let tk = crate::ticks::total_quiet() * 1e-9;
        if let Some((w0, t0)) = SINCE_LAST.with(|c| c.replace(Some((now, tk)))) {
            PROF.with(|p| {
                let mut p = p.borrow_mut();
                p.since_w[k] += (now - w0).as_secs_f64();
                p.since_tk[k] += tk - t0;
            });
        }
    }
    thread_local! {
        /// [`lap`] が前に見た手間 ([`crate::ticks::total`]、`ENOMOTO_MIP_SEPSTAT` のとき)
        static LAST_TICKS: std::cell::Cell<f64> = const { std::cell::Cell::new(0.0) };
    }
    /// separate() の中の段階 `k` に、`lap` からの時間を足して `lap` を今にする
    pub fn lap(k: usize, lap: &mut std::time::Instant) {
        // `ENOMOTO_MIP_SEPSTAT` も分離器ごとの時間を数える ([`super::super::seplearn`])
        if on() || super::super::seplearn::stat_on() {
            let now = std::time::Instant::now();
            let f = if AT_FACE.with(|c| c.get()) { NSEP } else { 0 };
            add(k + f, (now - *lap).as_secs_f64());
            if on() && k == T_FINISH {
                since(k + f);
            }
            if super::super::seplearn::stat_on() {
                super::super::seplearn::add_stage_time(k, (now - *lap).as_secs_f64());
                // 決定的な手間: 前の段階の終わりからの差 (前の呼び出しの後の LP などの分は `T_SETUP` に入り、数えない)
                let t = crate::ticks::total_with_diag();
                let d = LAST_TICKS.with(|c| t - c.replace(t));
                super::super::seplearn::add_stage_ticks(k, d);
            }
            *lap = now;
        }
    }
    /// [`lap`] の、段階を持たない分離器の形: 時間と手間を分離器 `src` に直接足す ([`super::super::seplearn`] だけ)
    pub fn lap_src(src: u8, lap: &mut std::time::Instant) {
        let now = std::time::Instant::now();
        let t = crate::ticks::total_with_diag();
        let d = LAST_TICKS.with(|c| t - c.replace(t));
        super::super::seplearn::add_src(src, (now - *lap).as_secs_f64(), d);
        *lap = now;
    }
    pub fn report(tag: &str) {
        if !on() {
            return;
        }
        let p = PROF.with(|p| std::mem::take(&mut *p.borrow_mut()));
        let r = p.rounds.max(1) as f64;
        let ms = |v: f64| 1e3 * v / r;
        let mut s = format!("SEPPROF {tag} rounds {} (ms/round): round {:.1} | face prep {:.1} face LP {:.1} ({} solves, {} used) | pool {:.1} select {:.1} add_rows {:.1} LP {:.1} remove {:.1}", p.rounds, ms(p.t[T_ROUND]), ms(p.t[T_FACE_PREP]), ms(p.t[T_FACE_LP]), p.face_solves, p.face_used, ms(p.t[T_POOL]), ms(p.t[T_SELECT]), ms(p.t[T_ADDROWS]), ms(p.t[T_LP]), ms(p.t[T_REMOVE]));
        for (f, name) in [(0usize, "cur"), (1, "face")] {
            let tot: f64 = (0..NSEP - 1).map(|k| p.t[k + f * NSEP]).sum();
            s += &format!("\nSEPPROF {tag}   sep@{name} {:.1}:", ms(tot));
            for k in 0..NSEP {
                s += &format!(" {} {:.1}", SEP_NAMES[k], ms(p.t[k + f * NSEP]));
            }
            s += &format!(" | raw {} fin {}", p.raw[f], p.fin[f]);
        }
        s += &format!("\nSEPPROF {tag}   tableau (parallel form, main thread) per round: btran {:.1} aggregate {:.1} send wait {:.1} drain wait {:.1} | rows {:.0}", ms(p.tab_par[0]), ms(p.tab_par[1]), ms(p.tab_par[2]), ms(p.tab_par[3]), p.tab_rows as f64 / r);
        s += &format!("\nSEPPROF {tag}   wall / ticks since the previous stage (s in total):");
        for k in 0..NT {
            if p.since_w[k] > 0.0 {
                let name = if k < NSEP { SEP_NAMES[k].to_string() } else if k < 2 * NSEP { format!("face {}", SEP_NAMES[k - NSEP]) } else {
                    ["face prep", "face LP", "pool", "select", "add_rows", "LP", "remove", "round"][k - 2 * NSEP].to_string()
                };
                s += &format!(" {name} {:.2}/{:.2}", p.since_w[k], p.since_tk[k]);
            }
        }
        let (gc, gt) = super::super::cuts::GEN_PROF.with(|g| std::mem::take(&mut *g.borrow_mut()));
        s += &format!("\nSEPPROF {tag}   generate_cuts (this thread) per round: calls {:.0} mean nnz {:.0} substituted {:.0} raw {:.0} | subst {:.1} cmir {:.1} extcover {:.1} flowcover {:.1}", gc[0] as f64 / r, gc[1] as f64 / gc[0].max(1) as f64, gc[2] as f64 / r, gc[3] as f64 / r, ms(gt[0]), ms(gt[1]), ms(gt[2]), ms(gt[3]));
        s += &format!("\nSEPPROF {tag}   cands/chosen per round:");
        for i in 0..NSRC {
            let (c0, c1, h0, h1) = (p.cands[0][i], p.cands[1][i], p.chosen[0][i], p.chosen[1][i]);
            if c0 + c1 > 0 {
                s += &format!(
                    " {} {:.1}/{:.1} (face {:.1}/{:.1}, chosen mean nnz {:.0})",
                    SRC_NAMES[i],
                    c0 as f64 / r,
                    h0 as f64 / r,
                    c1 as f64 / r,
                    h1 as f64 / r,
                    (p.chosen_nnz[0][i] + p.chosen_nnz[1][i]) as f64 / (h0 + h1).max(1) as f64
                );
            }
        }
        s += &format!("\nSEPPROF {tag}   selection per round [below min_rel x best / parallel / count cap / chosen] (rejected for quality: mean score/best, mean nnz, mean efficacy; chosen mean efficacy):");
        for i in 0..NSRC {
            let r = p.rej[i];
            if r.iter().sum::<usize>() > 0 {
                s += &format!(
                    " {} [{:.1}/{:.1}/{:.1}/{:.1}] ({:.3}, {:.0}, {:.2e}; {:.2e})",
                    SRC_NAMES[i],
                    r[0] as f64 / p.rounds.max(1) as f64,
                    r[1] as f64 / p.rounds.max(1) as f64,
                    r[2] as f64 / p.rounds.max(1) as f64,
                    r[3] as f64 / p.rounds.max(1) as f64,
                    p.rej_rel[i] / r[0].max(1) as f64,
                    p.rej_nnz[i] as f64 / r[0].max(1) as f64,
                    p.rej_eff[i] / r[0].max(1) as f64,
                    p.chosen_eff[i] / r[3].max(1) as f64
                );
            }
        }
        eprintln!("{s}");
    }
}

/// `ENOMOTO_MIP_SEP_ADAPTIVE` (試作、既定では使わない): 分離器ごとの適応的な飛ばし (CBC の `CbcModel::serialCuts` と
/// `CbcCutAdaptiveSkipSettings` (CbcModel.hpp) の移植)。根で、3 ラウンド以上試して 3 回続けて外れた (その分離器の候補が
/// 1 本も選択に残らなかった) 分離器は 5 ラウンド飛ばし、飛ばした後にまた外れたら飛ばす長さを倍にする (最大 20)。採られたら
/// 元に戻す。tableau 行 (Gomory) の分離器には使わない (選択の質の閾値で落ちるラウンドがあっても効く。
/// analysis/cutloop_hl_20261022.md §1)。また根で 1 本も採られなかった分離器はノードの分離で使わない (`node_off`)。
/// 列が 500 本未満の問題では使わない
#[derive(Default, Clone)]
pub(super) struct SepAdapt {
    /// 分離器 ([`sepprof`] の `SRC_*`) ごとの [試したラウンド数, 続けて外れた回数, 残りの飛ばすラウンド数, 今の飛ばす長さ, 根で採られた本数の合計]
    st: [[u32; 5]; sepprof::NSRC],
    /// このラウンドに動いた分離器 (ビット)
    ran: u16,
    /// 根で一度は試して 1 本も採られなかったので、ノードの分離で使わない分離器 (ビット。根のループの終わりに決め、写しで木の
    /// 探索のスレッドへ引き継ぐ)
    pub(super) node_off: u16,
}

impl SepAdapt {
    /// ノードで使わない分離器 `node_off` (写しから引き継いだもの) だけを持つ初めの状態
    pub(super) fn with_node_off(node_off: u16) -> Self {
        SepAdapt { node_off, ..Default::default() }
    }
}

/// 段 2d-2 (analysis/sepstate_20261214 10 節): 分離の thread_local だったもののうち、1 つの Solver の求解の中で閉じていて道筋に効くもの
/// (移しても動きは変わらない。再スタートへ引き継ぐもの・サブ MIP と分け合うもの・呼び出しの間だけの引数の代わり・作業領域・診断は thread_local のまま)。
/// [`SepState`] の中に置く。試作 `ENOMOTO_MIP_CUTSEL_PROBE_ALLBACK` でも (thread_local のときと同じく) 戻さない
#[derive(Clone)]
pub(super) struct SepTls {
    /// 試作 `ENOMOTO_MIP_TIMEDEP` の `c`・`ENOMOTO_MIP_CUTSEL_PROBE_WORK`: カット選びの比べの (手間で数えるか, 使った手間, 予算)。根の LP の反復を 1 とする
    pub(super) probe_work: (bool, f64, f64),
    /// `ENOMOTO_MIP_CUTSEL_PROBE_SEPW`: カットの選びの比べの始めの手間の時計と、比べの時間の予算 (手間、[`Solver::probe_tk_over`])
    pub(super) probe_tk: (f64, f64),
    /// [`Solver::probe_cut_mode`] で、目的値が動かないラウンドでも止めずに k ラウンド回すか (試作 `ENOMOTO_MIP_CLIQUE_CUTS=probe` の比べ。
    /// neos-1456979 はクリークカットを入れても 3 ラウンド目までは目的値が 154 のままで、4 ラウンド目から伸びる)
    pub(super) probe_no_flat_stop: bool,
    /// [`Solver::probe_cut_mode`] で選んだカットのうちクリークの分離器から来た本数 (試作 `ENOMOTO_MIP_CLIQUE_CUTS=probe_s` の数え)
    pub(super) probe_clique_rows: usize,
    /// 試作 `ENOMOTO_MIP_CLQFB_CAP` 用: clique fallback の試しの前の根のカットのループの (LP の秒の合計, LP の反復の合計, ラウンド数)
    pub(super) clqfb_loop: (f64, u64, usize),
    /// `ENOMOTO_MIP_CLIQUE_CUTS=sigmoid_a` の、最初の求解の根で測った点数 s
    pub(super) clique_sig_s: f64,
    /// [`Solver::probe_cut_mode`] の最後の呼び出しのラウンドごとの足したカットの本数の累計 (添字 0: 既定、1: POOL)。
    /// 試作 `ENOMOTO_MIP_CUTSEL_PROBE_TIE_FEWER` の同点の比べに使う
    pub(super) probe_nadd_hist: [Vec<usize>; 2],
    /// `ENOMOTO_MIP_CUTSEL_PROBE_SEP1` ([`ProbeSep0`])
    pub(super) probe_sep0: Option<Box<ProbeSep0>>,
    /// `ENOMOTO_MIP_GENMEMO` ([`super::genmemo`]): 経路集約の、カットの出ない集約行の覚え (中身は速さにだけ効く)
    pub(super) genmemo: Option<Box<super::genmemo::GenMemo>>,
    /// 試作 `ENOMOTO_MIP_LOSE6_2_TIE` ([`lose6_2_tie`]): 同点の比べ直しの間だけ、比べの 1 回の LP の上限に掛ける倍率
    pub(super) lose6_2_probe_cap_mult: f64,
}

impl Default for SepTls {
    fn default() -> Self {
        SepTls {
            probe_work: (false, 0.0, f64::INFINITY),
            probe_tk: (0.0, f64::INFINITY),
            probe_no_flat_stop: false,
            probe_clique_rows: 0,
            clqfb_loop: (0.0, 0, 0),
            clique_sig_s: 0.0,
            probe_nadd_hist: [Vec::new(), Vec::new()],
            probe_sep0: None,
            genmemo: None,
            lose6_2_probe_cap_mult: 1.0,
        }
    }
}

/// 段 2c (analysis/sepstate_20261214): 分離の選び方・適応の状態 (`Solver` から移した。動きは変えない)。`Solver::sep`
#[derive(Clone)]
pub(super) struct SepState {
    /// HiGHS 式のカット選択の状態 (これまでの最良のスコア、残す下限の係数)
    pub(super) cutsel_best: f64,
    pub(super) cutsel_factor: f64,
    /// 試作 `ENOMOTO_MIP_CUTPAR_ADAPT` ([`super::separation`] の根のカットのループ): (前の選びの時の LP の値、今の平行度の上限)
    pub(super) cutpar_ad: (f64, f64),
    /// 試作 `ENOMOTO_MIP_CUTPAR_ADAPT` の `w`: (前の選びの時の手間の時計、それまでの伸びの合計、それまでの手間の合計)
    pub(super) cutpar_w: (f64, f64, f64),
    /// 試作 `ENOMOTO_MIP_ZH_ADAPT`: zero-half を止めたか ([`super::separation`] の `zh_adapt_keep`)
    pub(super) zh_adapt_off: bool,
    /// 分離器ごとの適応的な飛ばしの状態 (`ENOMOTO_MIP_SEP_ADAPTIVE`、[`super::separation::SepAdapt`])
    pub(super) sep_adapt: super::separation::SepAdapt,
    /// 分離器ごとの効き目の計測 (`ENOMOTO_MIP_SEPSTAT`、[`super::seplearn::SepLearn`])
    pub(super) sl: super::seplearn::SepLearn,
    /// `ENOMOTO_MIP_MTZ` の数え: 木のノードで足して、まだ解き直していない行の番号
    pub(super) mtz_pending: Vec<u64>,
    /// 試作 `ENOMOTO_MIP_TAB_HIGHS_SIG` (gate2、analysis/gate2_20261117/tab): 根の最初の tableau の分離で測った作業量から決めた
    /// 行の選び方。0 = まだ決めていない、1 = 既定、2 = HiGHS の選び方、3 = HiGHS の選び方で fill の予算なし (値 `n`)
    pub(super) tab_sig: u8,
    /// 最適面の頂点での分離 (`separate_face_split`) で、今の頂点の tableau 行 (基底変数ごとの、集約した行とその列の
    /// LP 値のハッシュ)。`tab_memo_mode`: 0 = 使わない、1 = 記録する、2 = 照合する。
    pub(super) tab_memo: crate::fixhash::HashMap<usize, u64>,
    pub(super) tab_memo_mode: u8,
    /// このカットのループでは面の頂点の分離をもうしない。`ENOMOTO_MIP_FACEEFF` (既定) が、面の頂点の分離の効率が今の頂点より低いと立てる (削除した試作 `ENOMOTO_MIP_FACE_ADAPT` も立てていた)
    pub(super) face_off_loop: bool,
    /// 試作 `ENOMOTO_MIP_CUTROBUST`: このラウンドの面の頂点の分離で解いた面の頂点 ([`super::separation`] の `cutrobust_rescore` で使う)
    pub(super) face_pts: Vec<Vec<f64>>,
    /// 根のカットのループの今のラウンド (`ENOMOTO_MIP_TAB_NNZ_CBC` の最初のラウンドの判定用。ループの始めに 0)
    pub(super) sep_pass: usize,
    /// 根のカットのループの直前のラウンドの目的値の相対的な伸び (`ENOMOTO_T_MIP_TAB_NNZ_GAIN` の判定用。ループの始めに無限大)
    pub(super) sep_last_gain: f64,
    /// 経路集約の始点の行の開始位置 (ラウンドごとにずらす)
    pub(super) path_offset: usize,
    /// 試作 `ENOMOTO_MIP_LASSOAGG=s` ([`super::lassoagg`]): 次の分離のラウンドで lasso の集約を足す (伸びが鈍って止める判定が出たときだけ立てる)
    pub(super) lasso_round: bool,
    /// 根のカットのループが HiGHS 流のカット管理を有効にしたか (`ENOMOTO_MIP_CUT_STRONG_AUTO`、[`Self::highs_cutmgmt`])。
    pub(super) hcm_auto: bool,
    /// 同 `r`: このスレッドの判定 (0 未定、1 使う、2 使わない)
    pub(super) nc_rdec: u8,
    /// 試作 `ENOMOTO_MIP_NODECNT` の `p`・`h` で [`Self::tree_sep_fc`] を立てたか (固定費用ネットワーク型の判定には当たらない)
    pub(super) nc_path_forced: bool,
    /// 試作 `ENOMOTO_MIP_IBYLD` ([`super::ibyld`]): 根のカットのループで族ごとに数えた成果と implbd の採り方
    pub(super) ibyld: super::ibyld::IbYield,
    /// 試作 `ENOMOTO_MIP_LPCUT` ([`super::lpcut`]): 根のカットのループ 1 回の間の手間と成果
    pub(super) lpcut: super::lpcut::State,
    /// 同 `r`: 根のカットのループで採ったカットの指紋 (係数と右辺のハッシュ) → 経路集約から来たか
    pub(super) nc_root_fp: crate::fixhash::HashMap<u64, bool>,
    /// 試作 `ENOMOTO_MIP_CONFCUT`: 分離の候補にした衝突・証明のカットの指紋 (真なら証明)
    pub(super) confcut_fp: crate::fixhash::HashMap<u64, bool>,
    /// `ENOMOTO_MIP_LOCALCUT`: このラウンドの大域の分離の候補の指紋 (局所の分離で同じものを捨てる)
    pub(super) localcut_gfp: crate::fixhash::HashSet<u64>,
    /// 試作 `ENOMOTO_MIP_LOCALCUT` ([`super::separation::localcut_on`]): 分離を局所の境界 (`dom.lo`・`dom.up`) で行う間だけ真
    pub(super) sep_local: bool,
    /// 試作 `ENOMOTO_MIP_FORMSTAGE` ([`super::formstage`]): 定式化を強めるカットの族だけを分離する間だけ真
    pub(super) form_only: bool,
    /// 試作 `ENOMOTO_MIP_TABSTAGE` ([`super::tabstage`]): 単体表の行だけを分離する間だけ、その手間の上限
    pub(super) tab_stage: Option<f64>,
    /// 同、段 2 の入れ替えも使うか
    pub(super) tab_lift: bool,
    /// 試作 `ENOMOTO_MIP_BALCUT` の `f` ([`super::balcut`]): つり合いの行のカットだけを分離する間だけ真 (`form_only` も真)
    pub(super) bal_only: bool,
    /// 試作 `ENOMOTO_MIP_CAPAGG=f`: カットのループの前の、[`Solver::cap_aggregation`] だけの段の間
    pub(super) cap_only: bool,
    /// 集約の段が足した行のカットの番号 (札 `d` と診断 `ENOMOTO_MIP_CAPAGG_DUMP` のときだけ。[`Solver::capagg_rows`])
    pub(super) cap_ids: crate::fixhash::HashSet<u64>,
    /// 同、始点の行ごとの (カットの出た回, 試した回)。次の回の試す順に使う
    pub(super) cap_hits: Vec<(u32, u32)>,
    /// 同、段の直前の LP の手間
    pub(super) cap_lp: f64,
    /// 同、後の段から根のカットのループに戻った回か (カットの選び方の比べをやり直さない)
    pub(super) form_back: bool,
    /// 試作 `ENOMOTO_MIP_MPSEP` (既定では使わない、analysis/mpsep_20261106.md): 分離する点が LP の頂点でないとき、[`Self::separate`] が
    /// LP の行の活動量の代わりに使う値 (その点での行の活動量。1 回使うと消す)
    pub(super) sep_act_override: Option<Vec<f64>>,
    /// 並列の分離で、経路集約の集約した行を集める先 (`Some` の間は [`Self::path_aggregation`] がカットを作らずにここへ入れる)。
    pub(super) path_collect: Option<Vec<Vec<(usize, f64)>>>,
    /// `g`: 0 = まだ確かめていない、1 = この解き手の問題で使える、2 = 使わない
    pub(super) dom_ready: u8,
    /// 直前のカットのラウンドの LP の時間 (秒、削除した試作 `ENOMOTO_MIP_FACE_ADAPT` で面の LP の時間の上限に使う。未知なら無限大)
    pub(super) last_cut_lp_secs: f64,
    /// 試作 `ENOMOTO_MIP_BG_CUTS_DETERM` の `c` ([`BgDeterm`]): 裏のカットが手間の上限で止まった後、主が根のカットのループを続けるときの
    /// 手間の上限 (このループの LP の反復の合計の上限) と停滞の判定 (窓のラウンド数, 相対の伸び)。`Some` の間は [`Self::root_cut_loop`] が
    /// カットの選び方の比べをせず、この手間の上限と停滞の判定で止まる
    pub(super) cut_cont: Option<(u64, usize, f64)>,
    /// 試作 `ENOMOTO_MIP_ALTROOT` の `B` ([`super::altroot`]) の根の番の止め方。`Some` の間はラウンド数・停滞・第 2 段階・時間の上限で止めず、
    /// 番の手間が上限に届くか、番の伸び ÷ 手間が直前の木の番を下回ったら止める (`cut_cont` と一緒に使う)
    pub(super) alt_turn: Option<super::solver::altroot::TurnStop>,
    /// 試作 `ENOMOTO_MIP_MC11FIX2` の `c` ([`mc11fix2`]): `cut_cont` で主が続けるループを、初めから第 2 段階 (HiGHS のスコア) で
    /// このラウンド数だけ回す (0 なら使わない)
    pub(super) cut_cont_p2: usize,
    // 段 2d-1: SepStats から移した、判断に使われている値 (統計を戻すかどうかで道筋が変わらないように)
    /// 試作 `ENOMOTO_MIP_NODECNT` の `r`: 根で採ったカットの数・そのうち経路集約のカットの数
    pub(super) nc_root_cnt: [u64; 2],
    /// ノードで加えたカットの非零の数の指数移動平均 (`ENOMOTO_T_MIP_NODE_CUT_ADAPT_DENSITY`、[`Solver::nca_dense`])。
    /// まだ測っていなければ None (最初に LP にある根のカットの行の平均で始める)
    pub(super) nca_cut_nnz: Option<f64>,
    /// D2b の適応版の計数: [待ち行列から取って基底を復元したノード, その最初の LP の反復, うち基底の数が合わなかったノード, その反復,
    /// 行の上限で足し直さなかった復元, 使い始めたときのカットの行の数, `r` で外した足し直した行]
    pub(super) d2b_adapt: [u64; 7],
    /// 試作 `ENOMOTO_MIP_DENSECUT` (analysis/densecut_20261113.md): 直前のノードの分離のラウンドで加えたカットの非零の平均
    pub(super) dcut_last_nnz: f64,
    /// 試作 `ENOMOTO_MIP_NODEROWS_ADAPT` の `3`: カットの年齢を進めた回数 (`age_cuts` の呼び出しの数)
    pub(super) nra_age_tick: u64,
    /// 試作 `ENOMOTO_MIP_CONFCUT`: このノードで衝突・証明のカットが LP に入ったか
    pub(super) confcut_node_added: bool,
    /// 段 2d-2: thread_local から移した値 ([`SepTls`])
    pub(super) tls: SepTls,
}

/// 数えの影 ([`super::dyncount_cuts`]) の前後で戻す分離の状態
struct DccSave {
    sep: SepState,
    sstat: SepStats,
    rng: u64,
    iters: u64,
    lu: [Option<u64>; 2],
    full: Option<(SepMats, crate::ticks::Snap, [u64; 10], super::cmirdelta::Spent)>,
}

/// 本物の分離 1 回の始めの記録 (`save` は影を回すラウンドだけ)
struct DccSt {
    node: bool,
    save: Option<Box<DccSave>>,
    tk0: f64,
}

/// 影の分離の結果: 本物の候補の数、影を回したか、(値, 半分 0・2 倍 1, 候補の集合が違うか, 候補, 手間の比)
struct DccRes {
    nsep: usize,
    shadow: bool,
    sh: Vec<(usize, usize, bool, Vec<Candidate>, f64)>,
}

/// 段 2b (analysis/sepstate_20261214): 分離器の材料 (最初の分離で作り、後は主に読む。`Solver` から移した。動きは変えない)。`Solver::smat`
#[derive(Clone)]
pub(super) struct SepMats {
    /// clique カット用の 2 値列の衝突グラフ (根で作る)。
    pub(super) clique_graph: Option<std::sync::Arc<super::clique::CliqueGraph>>,
    /// 診断 `ENOMOTO_MIP_DIAG_CLQTAB_USE` ([`super::clique::clqtab_use`]、[`Separator::clique_graph_use`]): `clique_graph` と表の入り切りが違う
    /// 使い道のためのグラフ (元にした `clique_graph` の Arc のアドレス, 表で持つか, グラフ)。元が作り直されたら作り直す
    pub(super) clique_graph_alt: Option<(usize, bool, std::sync::Arc<super::clique::CliqueGraph>)>,
    /// `ENOMOTO_MIP_CUT_CLIQUE_EXTEND`: 根のカットのループで LP に入れた集合詰め込みの形のカットの文字の組 (衝突グラフに足す辺。文字 -> 隣の文字)
    pub(super) cut_clique_adj: crate::fixhash::HashMap<u32, Vec<u32>>,
    /// 試作 `ENOMOTO_MIP_LCGCLQ` ([`super::lcgclq`]): 元のクリークのグラフ ∪ 大域の学んだ組 で作ったグラフと、そのときの大域の学んだ組の数
    pub(super) lcgclq_graph: Option<(std::sync::Arc<super::clique::CliqueGraph>, usize)>,
    /// カット生成に使う変数上下限 (最初の分離で作る)。
    pub(super) vbounds: Option<std::sync::Arc<super::cuts::VarBounds>>,
    /// 試作 `ENOMOTO_MIP_VBMAT` ([`super::vbmat`]): 経路の集約に渡す変数上下限の表 (最初に使うときに作る)
    pub(super) vb_mat: Option<std::sync::Arc<super::cuts::VarBounds>>,
    /// 試作 `ENOMOTO_MIP_VB_IMPL` ([`Self::separate`]): `vbounds` にプロービングの含意の変数上下限を足したもの (最初の分離で作る)
    pub(super) vbounds_impl: Option<std::sync::Arc<super::cuts::VarBounds>>,
    /// 試作 `ENOMOTO_MIP_VBCUT` ([`vbcut`]): 材料を足した表 (前処理の構造 [`super::problem::PreStruct::vbx`] と同じ実体)
    pub(super) vbounds_ext: Option<std::sync::Arc<super::cuts::VarBounds>>,
    pub(super) vbounds_impl_tree: Option<std::sync::Arc<super::cuts::VarBounds>>,
    /// 試作 `ENOMOTO_MIP_VB_IMPL` の `t`: 含意から足した変数上下限 (列, 上側か, y, d, e) と、外側の根の最後の分離の LP 解・
    /// 木で使う変数上下限 (`vbounds` + 根の LP 解で張り付いていた含意だけ)
    pub(super) vb_impl_added: Vec<(usize, bool, usize, f64, f64)>,
    pub(super) vb_impl_rootx: Option<std::sync::Arc<Vec<f64>>>,
    /// 多品種フローの網 (`ENOMOTO_MIP_SEPA_MCF`、[`super::mcf`]。最初に使うときに探す)
    pub(super) mcf_nets: Option<std::sync::Arc<Vec<super::mcf::McfNetwork>>>,
    pub(super) mcf_fc: Option<bool>,
    /// 試作 `ENOMOTO_MIP_DEPDROP` の `c` ([`DEPDROP_AUX`]): MIP の行から消した従属な等式 (行, 右辺)。LP・伝播には入れず、
    /// 多品種フローの網の検出と cut-set の集約の材料にだけ使う ([`Self::mcf_networks`])
    pub(super) depdrop_aux: Option<std::sync::Arc<Vec<(Vec<(usize, f64)>, f64)>>>,
    /// 試作 `ENOMOTO_MIP_SMS` の `q` ([`super::sms`]): 見つけた単一機械 (最初の分離で作る)
    pub(super) sms_machines: Option<Vec<super::sms::Machine>>,
    /// 試作 `ENOMOTO_MIP_PSPLIT` ([`super::psplit`]) の離接
    pub(super) psplit: Option<super::psplit::State>,
    /// 試作 `ENOMOTO_MIP_LSCUT` ([`super::lscut`]): 見つけたロットサイズの鎖 (最初の分離で作る)
    pub(super) ls_chains: Option<Vec<super::lscut::Chain>>,
    /// カット生成で整数として扱う列 (整数列と暗黙の整数列、[`MipProblem::implied_integers`])。
    pub(super) cut_int: Vec<bool>,
    /// 試作 `ENOMOTO_MIP_IMPLINT_TU2` の `a` (src/mip/implint_tu.rs): `cut_int` のうち TU2 で足した列 (集約・変数上下限の置き換えでは
    /// 連続として扱い、c-MIR で単純な境界で置き換えるときだけ整数の項にする)。使わないときは空
    pub(super) cut_imp: Vec<bool>,
    /// 目的係数のノルム √Σ c_j² (`ENOMOTO_MIP_EFFFIX` の `k`、カットの質 [`super::separation`] の `keep_best` 用。`p` は求解器の間変わらない)
    pub(super) cost_norm: f64,
    /// 分離に使う LP の行の写し (`ENOMOTO_MIP_SEP_NO_ROWCLONE`、[`super::separation::SepRowsCache`])
    pub(super) sep_rows_cache: Option<super::separation::SepRowsCache>,
    /// 根のカットのループで固定費用ネットワーク型と判定したか (`ENOMOTO_MIP_FACE_SEP_FC`、試作)
    pub(super) fc_network: bool,
    /// [`Self::tree_sep`] で、固定費用ネットワーク型ならノードの分離でも経路集約の始点を使う
    pub(super) tree_sep_fc: bool,
    /// `ENOMOTO_MIP_CLIQUE_CUTS=auto` の判定 (根で一度だけ試す。`None` は未判定)。
    pub(super) clique_auto: Option<bool>,
    /// `ENOMOTO_MIP_CLIQUE_CUTS=sigmoid` (既定)・`sigmoid_a` の割合 f (根の clique カットの 1 ラウンドの本数の上限を f x `ENOMOTO_T_MIP_CLIQUE_MAX` にする。
    /// `None` は未計算。[`Solver::clique_sig_init`])
    pub(super) clique_sig: Option<f64>,
}

// 段 2a〜2c: 分離の状態は写して別のスレッドに渡せる形に保つ (Rc などを入れるとここで止まる)
const _: fn() = || {
    fn send_clone<T: Send + Clone>() {}
    send_clone::<SepStats>();
    send_clone::<SepMats>();
    send_clone::<SepState>();
};

/// 段 2a (analysis/sepstate_20261214): 分離の手間・数え・診断 (`Solver` から移した。動きは変えない)。`Solver::sstat`
#[derive(Default, Clone)]
pub(super) struct SepStats {
    /// 根の分離を並列にしたとき、ほかのスレッドが使った CPU 時間の合計 (`ENOMOTO_MIP_SEP_COUNT_CPU` なら根のカットの時間の
    /// 上限に含める。含めないと、主の CPU 時間で測る上限の中でラウンドが増え、実時間はかえって長くなる)。
    pub(super) sep_par_cpu: f64,
    /// カットを強める求解で回したラウンド数
    pub(super) bg_cut_rounds: usize,
    /// 根の面の頂点の分離 (面の LP とその頂点での分離) に使った時間の合計と、使った面の頂点の数 (`ENOMOTO_MIP_DEBUG_FACETIME`)
    pub(super) face_secs: f64,
    pub(super) face_used: usize,
    /// `ENOMOTO_MIP_FACEEFF` (既定) ([`super::separation`] の `faceeff_on`): 面の頂点の分離 (面の LP とその頂点での分離) に使った手間 ([`crate::ticks::total`]) の合計
    pub(super) face_ticks: f64,
    /// `ENOMOTO_MIP_TAB_BUDGET`: tableau の分離の呼び出し回数と、試した行の数の累計 (HiGHS の `numTries`)
    pub(super) tab_calls: u64,
    pub(super) tab_tries: u64,
    /// 試作 `ENOMOTO_MIP_NODECNT` の数え: ノードの分離のラウンドの数・経路集約のカットを 1 本以上採ったラウンドの数・採った経路集約のカットの本数・採ったカットの本数
    /// (`g` で、ラウンドが `ENOMOTO_T_MIP_NODECNT_GATE_N` (既定 30) 回たまって経路集約を採ったラウンドの割合が
    /// `ENOMOTO_T_MIP_NODECNT_GATE` (既定 0.3) 未満なら、ノードの経路集約をやめる)
    pub(super) nc_path_stats: [u64; 4],
    /// 試作 `ENOMOTO_MIP_POOL_SEL` の数: [ラウンド, 戻したカット, 破られていたカット, (`e`) 伸びた, 伸びなかった, 外したカット]
    pub(super) poolsel_stats: [u64; 6],
    /// 診断用 `ENOMOTO_MIP_TC` の `p`: カットプールに入れたカットの (作ったときのノード数, 非零, 整数列の非零) と、伝播で締めた・刈った回数
    /// ([根で作ったカット, 木で作ったカット] x [締めた, 刈った]、効いたカットの非零の和)
    pub(super) tc_pool_born: crate::fixhash::HashMap<u64, (u64, u32, u32)>,
    pub(super) tc_pool_add: [u64; 4],
    /// `ENOMOTO_MIP_LOCALCUT` の診断: (局所の分離のラウンド, 局所の候補, 大域の候補と同じで捨てた候補, 加えた局所カット, 外した局所カット)
    pub(super) localcut_stats: [u64; 5],
    /// 木の大域の分離 ([`Solver::node_cut_round_global`]) の段ごとの数え: [呼ばれた, LP の行数の上限で飛ばした, 分離した,
    /// 候補が 0 本, 選んで 0 本, 加えた]、と出どころ (`src & 0xF`) ごとの [候補, 長さで落ちた, 選ばれた]
    pub(super) nsep_stage: [u64; 6],
    pub(super) nsep_src: [[u64; 3]; 16],
    /// 試作 `ENOMOTO_MIP_NODESEPCAP` ([`nodesepcap`]): 今のラウンドが LP の行数の上限で分離の前に抜けたか (呼び手がラウンドと数えないため)
    pub(super) nsc_capped: bool,
    /// 試作 `ENOMOTO_MIP_NODESEPCAP` の `t`: 木の LP の行数の推移。ノード数が前に控えたときの 2 倍以上になったときの
    /// (ノード数, LP の行数, ノードの LP の秒, ノードの LP の反復, ノードの分離の秒)、と見た行数の最大、腕の片づけで外した行の数
    pub(super) nsc_trace: Vec<(u64, usize, f64, u64, f64)>,
    pub(super) nsc_max_rows: usize,
    pub(super) nsc_removed: u64,
    /// `ENOMOTO_MIP_HL2_D2` の計数: [一括削除で守った, D2a の上限で外した, D2b で取っておいた行, D2b で足し直した復元, 足し直した行,
    /// 取っておいた行がなく足し直せなかった, 効いていたカットの番号と保存した基底の数が合わない, 足し直した後も基底の数が合わない]
    pub(super) d2_stats: [u64; 8],
    /// 試作 `ENOMOTO_MIP_CONFCUT` ([`confcut_has`]、analysis/confcut_20261124) の数: [分離で候補を作った回, 衝突の候補, 証明の候補,
    /// LP に入った衝突のカット, LP に入った証明のカット, 'n' のラウンド, カットが入ったノード, そのうち刈ったノード,
    /// (診断 `ENOMOTO_MIP_CONFCUT_DIAG=2`) clique の表で調べた衝突の候補, そのうち隣接する 2 リテラルを含むもの]
    /// (LP に入った数はカットの指紋 `confcut_fp` で数えるので、プールから戻ったものも含む)
    pub(super) confcut_stats: [u64; 10],
    /// 診断 `ENOMOTO_MIP_INTVUB_DUMP` を出したか
    pub(super) intvub_dumped: bool,
    /// 診断 `ENOMOTO_MIP_TREESEP_DIAG=秒` (analysis/treesep_20261107.md) と試作 `ENOMOTO_MIP_TREESEP2` の計数:
    /// [木の分離で加えた行, 外した行 (木で加えた), 外した行 (ほか), 木の分離のラウンド, 加えたラウンド, 木で加えた行の年齢で外した数]
    pub(super) tsd: [u64; 6],
    /// 診断 `ENOMOTO_MIP_TREEDEPTH_DIAG=<ファイル>` (analysis/treedepth_20261121/README.md): 木の中の分離を深さごとに見る生の記録 ([`super::treedepth`])
    pub(super) tdd: Option<Box<super::treedepth::TdDiag>>,
    /// 診断 `ENOMOTO_MIP_DENSECUT_DIAG` (analysis/densecut_20261113.md): [ノードの分離で加えた行, その非零の和,
    /// ノードの LP の数 (数えた回), 根の後に入ったカットの行の和, その非零の和, カットの行の非零の和 (全部), 伸びの比の和 (打ち切りは 1),
    /// 伸びを測った回, 密と判定されて深さの規則で始めたラウンド, 密の判定で止めた回 (始め・続き)]
    pub(super) dcd: [f64; 10],
    /// 試作 `ENOMOTO_MIP_DENSECUT` の数え: [`a` で外した行, `g` で外した行, 伸びの小さかった密なラウンド, 密なラウンド]
    pub(super) dcut_stats: [u64; 4],
    /// (照合した行の数, 同じだった行の数)
    pub(super) tab_memo_stats: (u64, u64),
    /// 試作 `ENOMOTO_MIP_GCUTTIGHT` の数え: [呼んだ回数, 見たプールのカット, 締めたプールのカット, 締めた係数 (プール), 差し替えた LP の行, 締めた係数 (LP), 効いていて飛ばした LP の行, 重複になったプールのカット]
    pub(super) gct_st: [u64; 8],
    /// 診断用 (`ENOMOTO_MIP_DEBUG_XFILE`): HiGHS の LP 解で経路集約を試したか (1 回だけ)
    pub(super) debug_x_done: bool,
}

/// 適応的な飛ばしを使う分離器 (tableau 行・一時的な行・プールは使わない)
/// 試作 `ENOMOTO_MIP_IMPLBD_RAW` (既定は切、analysis/viagg_20261226): 含意の上下限のカット `x_k + Σ d_j L_j <= 上限` のうち、仕上げ ([`finish_cut`])
/// で捨てられたものを、小さい係数の吸収をせずに入れる。x_k の係数は 1 なので、d_j が 1e4 以上だと x_k の項が最大係数の 1e-4 倍以下として
/// 境界で吸収され、カットが何も切らなくなって捨てられる (traininstance2・6 の根では、破れた候補の大半がこれで失われ、下界が 0 のまま止まる。
/// まとめた 1 本が捨てられると、それが覆った 1 本ずつのカットも入らない)。係数の幅が 1e6 を越えるもの・暫定解を切るものはここでも入れない
fn implbd_raw() -> bool {
    env_str!("ENOMOTO_MIP_IMPLBD_RAW").is_some_and(|v| v != "0" && v != "off")
}

/// `ENOMOTO_MIP_IMPLBD_CLQ` (2026-12-06 に既定で使う形に。`=0`・`off` で前の形。analysis/regress_20261205/traininstance6_fix.md・analysis/clqp_20261206): implied bound カットのうち、
/// 同じ列・同じ向きで y の文字が clique の表で互いに隣り合うものを 1 本の持ち上げたカットにまとめ、1 本ずつのカットは入れない
pub(super) fn implbd_clq_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_IMPLBD_CLQ").is_none_or(|v| v != "0" && v != "off"))
}

const SEP_ADAPT_SRCS: [u8; 7] = [sepprof::SRC_ROWS, sepprof::SRC_ZH, sepprof::SRC_CLIQUE, sepprof::SRC_IMPLBD, sepprof::SRC_PATHH, sepprof::SRC_PATH, sepprof::SRC_MCF];

/// 係数がみな整数の近く (1e-9 以内) で列もみな整数の行 (`near`) の活動量を整数の変数とみなしてよいかと、そのときの丸めた両側。
/// 係数の整数からの端数は、活動量を `端数 × 列の値` の和だけ整数からずらす。前のカットの係数が 0.99999999997 になっていると、列の値 1.3e5 の行の上限は
/// 整数より 3.7e-6 小さく、余裕 1e-6 の切り下げで 1 小さい整数に落ちて、正しい解を 0.5 破るカットができていた (乱数の種 m 10267・11204、
/// analysis/preswap_20270102 の 6 節)。ずれの合計が 1e-9 (係数の端数を見る線と同じ) を越える行 (端数のある係数の列に境界がない行も) は
/// 整数とみなさず、越えなければ余裕に足す。整数の許容 1e-6 までは通さない: カットの係数がずれを増幅する (同 6.3 節)。`ENOMOTO_T_CUT_INTROW_SNAP=0` で以前の動き
fn integral_row_sides(near: bool, row: &[(usize, f64)], l: f64, u: f64, lo: &[f64], up: &[f64]) -> (bool, f64, f64) {
    if !near {
        return (false, l, u);
    }
    if tunable!("ENOMOTO_T_CUT_INTROW_SNAP", 1usize, usize) == 0 {
        return (true, (l - FEASTOL).ceil(), (u + FEASTOL).floor());
    }
    let snap: f64 = row.iter().filter(|e| e.1 != e.1.round()).map(|&(j, a)| (a - a.round()).abs() * lo[j].abs().max(up[j].abs())).sum();
    if !(snap <= 1e-9) {
        return (false, l, u);
    }
    (true, super::problem::int_lo(l - snap), super::problem::int_up(u + snap))
}

/// `ENOMOTO_MIP_SEP_NO_ROWCLONE` (試作、既定では使わない): [`Solver::separate`] で使う LP の行の写しと、行ごとの「整数の行か」
/// (係数と列がすべて整数) を、LP の行列の識別子 ([`MipLp::matrix_key`]) が同じ間は使い回す (毎回すべての行を複製し、整数の行かを
/// 数え直していた)。整数の行かは `cut_int` にもよるので、それが同じときだけ使う
#[derive(Clone)]
pub(super) struct SepRowsCache {
    key: u64,
    rows: std::sync::Arc<Vec<Vec<(usize, f64)>>>,
    cut_int: Vec<bool>,
    integral: std::sync::Arc<Vec<bool>>,
}

impl<'a, L: MipLp> Solver<'a, L> {
    /// `ENOMOTO_MIP_EFFFIX` の `k`: [`keep_best`] に渡す目的係数のノルム (求解器を作るときに 1 度だけ計った値。切なら `None` = 毎回計る)
    pub(super) fn cost_norm_k(&self) -> Option<f64> {
        super::efffix('k').then_some(self.smat.cost_norm)
    }

    /// 診断 `ENOMOTO_MIP_FRACCUT=d` (振る舞いは変えない): 根のカットのループの 1 ラウンドの進み。`prev_rows` は前のラウンドの
    /// 終わりの LP のカットの行 (効いていないカットを外す前の写し)。今の LP 解がそれをすべて満たし目的値も変わらなければ、
    /// 前の LP の最適面の上の別の頂点に移っただけ (`face`)。目的値が変わらず前のカットの行を破るなら多面体が最適面の側で締まった
    /// (`flat_tight`)。目的値が上がれば `up`。戻り値は今の LP のカットの行の写し
    #[allow(clippy::too_many_arguments)]
    fn fraccut_diag(&self, round: usize, dobj: f64, reldiff: f64, nf0: usize, nf1: usize, fs0: f64, fs1: f64,
                    prev_rows: &[(Vec<(usize, f64)>, f64, f64)]) -> Vec<(Vec<(usize, f64)>, f64, f64)> {
        let m0 = self.p.m;
        let nr = self.lp.num_rows();
        let y = self.lp.row_duals();
        let active = (m0..nr.min(y.len())).filter(|&i| y[i].abs() > 1e-9).count();
        let x = self.lp.col_values();
        let mut nviol = 0usize;
        let mut viol = 0.0f64;
        for (r, lo, up) in prev_rows {
            let a: f64 = r.iter().map(|&(j, c)| c * x[j]).sum();
            let v = ((lo - a) / (1.0 + lo.abs())).max((a - up) / (1.0 + up.abs()));
            if v > 1e-6 {
                nviol += 1;
            }
            viol = viol.max(v);
        }
        let kind = if reldiff > 1e-4 { "up" } else if nviol == 0 { "face" } else { "flat_tight" };
        eprintln!(
            "MIP: FRACCUT round {round}: dobj {dobj:.6e} reldiff {reldiff:.3e} nfrac {nf0} -> {nf1} fsum {fs0:.4} -> {fs1:.4} active {active}/{} prev_viol {nviol}/{} maxviol {viol:.3e} {kind}",
            nr - m0,
            prev_rows.len()
        );
        (m0..nr).map(|i| { let (lo, up) = self.lp.row_bounds(i); (self.lp.row(i).to_vec(), lo, up) }).collect()
    }

    /// `ENOMOTO_MIP_SEP_ADAPTIVE` を使うか (根の外側の求解・背景のカットの求解。サブ MIP と 500 列未満の問題では使わない)
    fn sep_adapt_on(&self) -> bool {
        env_str!("ENOMOTO_MIP_SEP_ADAPTIVE").is_some() && !self.params.submip && self.p.n >= 500
    }

    /// 分離器 `src` をこの呼び出しで使うか (`ENOMOTO_MIP_SEP_ADAPTIVE`。根では飛ばしている間は使わず、ノード (`light`) では
    /// `node_off` なら使わない)。使うなら、このラウンドに動いた印を付ける
    fn sep_src_on(&mut self, src: u8, light: bool) -> bool {
        if self.sep_src_skipped(src, light) {
            return false;
        }
        // 求解の期限を過ぎたら残りの分離器を回さない (そのラウンドは切除平面のループが捨てる。期限の前は今と同じ)。分離器の 1 つの中では
        // 期限を見ないので、期限の直前に始まったラウンドの残りの分離器が期限の後も回り、上限を 0.3〜0.7 秒越えていた
        // (supportcase6 の 4T・60 秒、カットの行の平均の非零 7 万、analysis/hybrid_20261202 41 節)
        if sep_deadline(self.deadline).is_some_and(|d| std::time::Instant::now() >= d) || crate::cancel::halt_requested() {
            return false;
        }
        if !light && self.sep_adapt_on() && SEP_ADAPT_SRCS.contains(&src) {
            self.sep.sep_adapt.ran |= 1 << src;
        }
        true
    }

    /// [`Self::sep_src_on`] の判定だけ (印を付けない)。飛ばしているなら真
    fn sep_src_skipped(&self, src: u8, light: bool) -> bool {
        if !self.sep_adapt_on() || !SEP_ADAPT_SRCS.contains(&src) {
            return false;
        }
        let k = src as usize;
        if light { self.sep.sep_adapt.node_off & (1 << k) != 0 } else { self.sep.sep_adapt.st[k][2] > 0 }
    }

    /// 根のラウンドの選択の後に、分離器ごとの採られた本数 `acc` で飛ばしの状態を進める (`ENOMOTO_MIP_SEP_ADAPTIVE`)
    fn sep_adapt_update(&mut self, acc: &[usize; sepprof::NSRC], round: usize) {
        if !self.sep_adapt_on() {
            return;
        }
        let ran = std::mem::take(&mut self.sep.sep_adapt.ran);
        for &s in &SEP_ADAPT_SRCS {
            let k = s as usize;
            let e = &mut self.sep.sep_adapt.st[k];
            if ran & (1 << k) != 0 {
                e[0] += 1;
                e[4] += acc[k] as u32;
                if acc[k] > 0 {
                    e[1] = 0;
                    e[3] = 0;
                } else {
                    e[1] += 1;
                    if e[0] >= 3 && e[1] >= 3 {
                        e[3] = if e[3] == 0 { 5 } else { (2 * e[3]).min(20) };
                        e[2] = e[3];
                        if self.params.verbose {
                            eprintln!("MIP: cut round {round}: separator {} missed {} rounds in a row; skipped for {} rounds", sepprof::SRC_NAMES[k], e[1], e[3]);
                        }
                    }
                }
            } else if e[2] > 0 {
                e[2] -= 1;
            }
        }
    }

    /// 根のカットのループの終わりに、一度は試して 1 本も採られなかった分離器をノードで使わないことにする (`ENOMOTO_MIP_SEP_ADAPTIVE`)
    fn sep_adapt_finish_root(&mut self) {
        if !self.sep_adapt_on() {
            return;
        }
        let mut off = 0u16;
        for &s in &SEP_ADAPT_SRCS {
            let e = &self.sep.sep_adapt.st[s as usize];
            if e[0] > 0 && e[4] == 0 {
                off |= 1 << s;
            }
        }
        self.sep.sep_adapt.node_off = off;
        if self.params.verbose {
            let names: Vec<&str> = SEP_ADAPT_SRCS.iter().filter(|&&s| off & (1 << s) != 0).map(|&s| sepprof::SRC_NAMES[s as usize]).collect();
            let stats: Vec<String> = SEP_ADAPT_SRCS.iter().map(|&s| format!("{} {}/{}", sepprof::SRC_NAMES[s as usize], self.sep.sep_adapt.st[s as usize][4], self.sep.sep_adapt.st[s as usize][0])).collect();
            eprintln!("MIP: adaptive separators: accepted/tried rounds at the root: {}; not used at nodes: {:?}", stats.join(", "), names);
        }
    }

    /// `ENOMOTO_MIP_SEPSTAT`: 分離の後の候補を数える ([`super::seplearn`])
    fn sl_after_separate(&mut self, lists: &[&Vec<Candidate>]) {
        let srcs: Vec<Vec<(usize, usize)>> = lists.iter().map(|v| v.iter().map(|c| (super::seplearn::key(c.src, c.sub), c.coefs.len())).collect()).collect();
        self.sep.sl.after_separate(&srcs);
    }

    /// 選んだカットを LP に加える直前に、加える前の目的値と分離器ごとの違反を覚える ([`super::seplearn::SepLearn::prepare`])
    fn sl_prepare(&mut self, chosen: &[Candidate], x: &[f64]) {
        let obj0 = self.lp.objective() + self.p.offset;
        let items: Vec<(usize, f64)> = chosen
            .iter()
            .map(|c| {
                let act: f64 = c.coefs.iter().map(|(j, a)| a * x[j]).sum();
                (super::seplearn::key(c.src, c.sub), act - c.rhs)
            })
            .collect();
        for c in chosen {
            self.sep.sl.add_chosen_nnz(super::seplearn::key(c.src, c.sub), c.coefs.len());
        }
        self.sep.sl.prepare(obj0, items);
    }

    /// LP を解いた後に、加えたカットの伸びと生き残りを数える ([`super::seplearn::SepLearn::after_lp`])
    pub(super) fn sl_after_lp(&mut self, st: LpStatus) {
        let obj = (st == LpStatus::Optimal).then(|| self.lp.objective() + self.p.offset);
        let bound = matches!(st, LpStatus::Infeasible | LpStatus::ObjectiveBound);
        let lim = self.prune_limit();
        self.sync_cut_age();
        let m0 = self.p.m;
        let cut_ids = &self.cut_ids;
        let lp = &self.lp;
        let mut duals: Option<Vec<f64>> = None;
        let mut pos: Option<crate::fixhash::HashMap<u64, usize>> = None;
        let mut f = |q: &[u64]| -> Vec<Option<f64>> {
            let pos = pos.get_or_insert_with(|| cut_ids.iter().enumerate().map(|(i, &id)| (id, i)).collect());
            let y = duals.get_or_insert_with(|| lp.row_duals());
            q.iter().map(|id| pos.get(id).and_then(|&i| y.get(m0 + i)).map(|v| v.abs())).collect()
        };
        self.sep.sl.after_lp(obj, bound, lim, &mut f);
    }

    /// HiGHS のカット選択 (`HighsCutPool::separate`): スコア = 違反量 / (効いている非零の数 x 効いている列だけのノルム)
    /// (効いている = LP 解が境界から離れている列)。これまでに見た最良のスコアの `min_factor` 倍以上を残し
    /// (残りが少なすぎれば上位半分、全部残れば係数を下げる)、採ったカットとの平行度が 0.1 を超えるものは捨てる。
    /// 試作 `ENOMOTO_MIP_CUTPAR_ADAPT` ([`cutpar_adapt_on`]、既定は切。analysis/worse_dual2_20261212 の 2.1 節): 根のカットのループの HiGHS 式の選びの
    /// 平行度の上限を、前の回からの LP の値の伸びで決める。伸びていれば 1 との中点へ緩め (0.1 → 0.55 → 0.78 → …)、伸びていなければ
    /// 半分へ締める (下限は既定の値 `base`)。伸びの判定は前の回の値との差が LP の値の相対 1e-9 を越えるか (丸めの程度の伸びを伸びと数えない)。
    /// nexp-150-20-8-5 では 1 回に入るカットが候補 4000 本超のうち 35〜94 本で根の下界が 71 で止まり、決め打ちの 0.9 で 196.5 になるが根の段が 2 倍になる
    fn cutpar_adapt(&mut self, base: f64) -> f64 {
        let obj = self.lp.objective();
        let (prev, cur) = self.sep.cutpar_ad;
        let cur = if cur.is_nan() { base } else { cur };
        let tol = 1e-9 * obj.abs().max(1.0);
        // `w` (`ENOMOTO_MIP_CUTPAR_ADAPT=w`): 伸びに加えて手間で決める。前の回の伸び ÷ 手間 (前の選びからの手間の時計、分離と LP を含む) が、
        // 根のループのそれまでの伸びの合計 ÷ 手間の合計以上なら緩め、下なら締める (伸びが同じでも手間が増えれば締まる)
        let tk = crate::ticks::total();
        let (tk_prev, sg, st) = self.sep.cutpar_w;
        let w_mode = env_str!("ENOMOTO_MIP_CUTPAR_ADAPT").is_some_and(|v| v.contains('w'));
        let gain = obj - prev;
        let up = if w_mode && !tk_prev.is_nan() {
            let dt = (tk - tk_prev).max(1.0);
            let ok = gain > tol && (st <= 0.0 || gain / dt >= sg / st);
            self.sep.cutpar_w = (tk, sg + gain.max(0.0), st + dt);
            ok
        } else {
            self.sep.cutpar_w = (tk, sg, st);
            gain > tol
        };
        let next = if prev.is_nan() { cur } else if up { 0.5 * (cur + 1.0) } else { (0.5 * cur).max(base) };
        self.sep.cutpar_ad = (obj, next);
        if self.params.verbose && env_str!("ENOMOTO_MIP_CUTPAR_ADAPT_LOG").is_some() {
            eprintln!("MIP: CUTPAR_ADAPT: LP {obj:.10e} (prev {prev:.10e}) maxpar {cur:.3} -> {next:.3}");
        }
        next
    }

    /// 試作 `ENOMOTO_MIP_ZH_ADAPT` ([`zh_adapt_on`]、既定は切。analysis/worse_dual2_20261212 の 14 節): zero-half (既定で切) を根で回し、根のラウンドごとに
    /// 分離器の統計 ([`super::seplearn`]、根の累計) で、zero-half の伸び ÷ 手間が全部の分離器の伸び ÷ 手間を下回ったら、その求解の残り (根の残りと木) で止める。
    /// 2 回の呼び出しまでは見ずに回す (1 回目の伸びは LP を解いた後に付くので、少なくとも 1 回分の観測を待つ)。木 (`light`) では根で止めていなければ回す
    fn zh_adapt_keep(&mut self, light: bool) -> bool {
        if self.sep.zh_adapt_off {
            return false;
        }
        if light {
            return true;
        }
        let st = &self.sep.sl.st[0];
        let zk = super::seplearn::key(sepprof::SRC_ZH, 0);
        let z = st[zk];
        if z.calls < 2 {
            return true;
        }
        let (tg, tt) = st.iter().fold((0.0, 0.0), |(g, t), e| (g + e.gain.max(0.0), t + e.ticks));
        let zr = z.gain.max(0.0) / z.ticks.max(1.0);
        let ar = tg / tt.max(1.0);
        if z.gain <= 0.0 || zr < ar {
            self.sep.zh_adapt_off = true;
            if self.params.verbose {
                eprintln!("MIP: ZH_ADAPT: zero-half stopped after {} calls (gain {:.4e} ticks {:.3e}, rate {zr:.3e} < all {ar:.3e})", z.calls, z.gain, z.ticks);
            }
            return false;
        }
        true
    }

    /// 数えの影 ([`super::dyncount_cuts`]) の前後で戻す状態を写す。`full` なら分離の材料・手間の時計・δ の集計も (影の後に戻す用)
    fn dcc_save(&self, full: bool) -> Box<DccSave> {
        Box::new(DccSave {
            sep: self.sep.clone(),
            sstat: self.sstat.clone(),
            rng: self.rng,
            iters: self.lp.total_iterations(),
            lu: self.lp.lu_ticks(),
            full: full.then(|| (self.smat.clone(), crate::ticks::snap(), super::cmirdelta::counters().map(|c| c.load(std::sync::atomic::Ordering::Relaxed)), super::cmirdelta::spent())),
        })
    }

    fn dcc_load(&mut self, s: &DccSave) {
        self.sep = s.sep.clone();
        self.sstat = s.sstat.clone();
        self.rng = s.rng;
        self.lp.set_total_iterations(s.iters);
        self.lp.restore_lu_ticks(s.lu);
        if let Some((smat, tk, cd, sp)) = &s.full {
            super::cmirdelta::set_spent(*sp);
            self.smat = smat.clone();
            crate::ticks::restore(tk);
            for (c, &v) in super::cmirdelta::counters().iter().zip(cd) {
                c.store(v, std::sync::atomic::Ordering::Relaxed);
            }
        }
    }

    /// 本物の分離の前に呼ぶ: 数えるなら印を取り始め、影を回すラウンドなら状態を写す (1 スレッドの主の根・主の木だけ)。
    /// 影は根では初めの 8 ラウンドと 4 ラウンドに 1 回、木では初めの 40 回と 16 回に 1 回
    fn dcc_begin(&mut self, node: bool, round: usize) -> Option<DccSt> {
        use super::dyncount_cuts as d;
        if !super::dyncount::on() || self.params.submip || self.params.threads > 1 {
            return None;
        }
        let k = d::g_add(node, d::G_ROUND, 1);
        let due = if node { k < 40 || k % 16 == 0 } else { round < 8 || round % 4 == 0 };
        let save = (due && !d::over_budget(node)).then(|| self.dcc_save(false));
        d::rec_begin();
        Some(DccSt { node, save, tk0: crate::ticks::total() })
    }

    /// 本物の分離の後: 印を足し、変わりうる値だけ、写した状態から半分・2 倍で分離し直す。候補の集合が違ったもの (と質の重み) を返す
    fn dcc_sep(&mut self, st: DccSt, x: &[f64], turn: usize, base: &[&[Candidate]]) -> DccRes {
        use super::dyncount_cuts as d;
        let mut marks = d::rec_end();
        marks[if st.node { d::PATH_STARTS } else { d::NODE_FC_STARTS }] = 0;
        let nsep = base.iter().map(|b| b.len()).sum::<usize>();
        if nsep > 0 {
            marks[d::W_OBJPAR] = 7;
            marks[d::W_INTSUP] = 7;
        }
        d::add_marks(st.node, &marks);
        let mut res = DccRes { nsep, shadow: false, sh: Vec::new() };
        let Some(s0) = st.save.filter(|_| !self.time_up()) else { return res };
        res.shadow = true;
        d::g_add(st.node, d::G_SHADOW, 1);
        let work = (crate::ticks::total() - st.tk0).max(1.0);
        let s1 = self.dcc_save(true);
        let fps = |v: &mut dyn Iterator<Item = &Candidate>| -> Vec<u64> {
            let mut f: Vec<u64> = v.map(|c| c.coefs.fingerprint(c.rhs)).collect();
            f.sort_unstable();
            f
        };
        let bf = fps(&mut base.iter().flat_map(|b| b.iter()));
        let mut jobs: Vec<(usize, usize)> = (0..d::NSEP).flat_map(|k| [(k, 0), (k, 1)]).filter(|&(k, s)| marks[k] >> (s + 1) & 1 == 1).collect();
        if !jobs.is_empty() {
            let r = turn.wrapping_mul(7) % jobs.len();
            jobs.rotate_left(r);
        }
        // 値を変えない影が本物と同じになるか (影の形の確かめ)
        jobs.insert(0, (d::NK, 0));
        for (k, side) in jobs {
            if d::over_budget(st.node) {
                d::g_add(st.node, d::G_SKIP, 1);
                continue;
            }
            let t0 = std::time::Instant::now();
            self.dcc_load(&s0);
            let tk = crate::ticks::total();
            let c = d::with(k, [0.5, 2.0][side], || {
                if st.node {
                    self.separate(x, true)
                } else {
                    let (mut a, mut b) = self.separate_face_split(x, false);
                    a.append(&mut b);
                    a
                }
            });
            let w = (crate::ticks::total() - tk) / work;
            d::g_add(st.node, d::G_NS, t0.elapsed().as_nanos() as u64);
            if self.time_up() {
                break;
            }
            let same = fps(&mut c.iter()) == bf;
            if k == d::NK {
                d::g_add(st.node, if same { d::G_SAME } else { d::G_DIFF }, 1);
            } else if same && k != d::W_OBJPAR && k != d::W_INTSUP {
                d::shadow_result(st.node, k, side, false, &[], &[], w);
            } else {
                res.sh.push((k, side, !same, c, w));
            }
        }
        self.dcc_load(&s1);
        res
    }

    /// 根の選び: 本物を選んだ後、影の候補と選びだけの値について同じ式で選び直し、採ったカットを比べる
    #[allow(clippy::too_many_arguments)]
    fn dcc_select(&mut self, res: DccRes, round: usize, extras: &[Candidate], cands: Vec<Candidate>, max_cuts: usize, mc: &dyn Fn(f64) -> usize, sel: &dyn Fn(&mut Self, Vec<Candidate>, usize) -> Vec<Candidate>) -> Vec<Candidate> {
        use super::dyncount_cuts as d;
        let s0 = res.shadow.then(|| (self.dcc_save(false), cands.clone()));
        d::rec_begin();
        let chosen = sel(self, cands, max_cuts);
        let (mh, md) = (mc(0.5), mc(2.0));
        d::mark(d::HMAX_CUTS, mh < max_cuts && chosen.len() > mh, md > max_cuts && chosen.len() >= max_cuts);
        let marks = d::rec_end();
        d::add_marks(false, &marks);
        let Some((s0, base)) = s0 else { return chosen };
        let t0 = std::time::Instant::now();
        let s1 = self.dcc_save(true);
        let fp = |v: &[Candidate]| -> Vec<u64> { v.iter().map(|c| c.coefs.fingerprint(c.rhs)).collect() };
        let bf = fp(&chosen);
        let mut jobs: Vec<(usize, usize, bool, Vec<Candidate>, f64)> = Vec::new();
        for k in [d::HMAX_CUTS, d::HMAXPAR, d::FC_MIN_REL, d::FC_MAXPAR] {
            for side in 0..2 {
                if marks[k] >> (side + 1) & 1 == 1 {
                    jobs.push((k, side, false, base.clone(), 1.0));
                }
            }
        }
        for (k, side, diff, mut c, w) in res.sh {
            c.retain(|c| !c.forced);
            c.extend(extras.iter().cloned());
            jobs.push((k, side, diff, c, w));
        }
        if !jobs.is_empty() {
            let r = round.wrapping_mul(7) % jobs.len();
            jobs.rotate_left(r);
        }
        for (k, side, diff, c, w) in jobs {
            if d::over_budget(false) || t0.elapsed().as_secs_f64() > 5.0 {
                d::g_add(false, d::G_SKIP, 1);
                continue;
            }
            self.dcc_load(&s0);
            let m = [0.5, 2.0][side];
            let r = d::with(k, m, || sel(self, c, if k == d::HMAX_CUTS { mc(m) } else { max_cuts }));
            d::shadow_result(false, k, side, diff, &bf, &fp(&r), w);
        }
        self.dcc_load(&s1);
        d::g_add(false, d::G_NS, t0.elapsed().as_nanos() as u64);
        chosen
    }

    /// 根の別の点の分離 (`ENOMOTO_MIP_MPSEP`) の影: 入れ替えの数の半分・2 倍、点の数の 2 倍 (半分は 0 点 = 別枠なしとみる)
    fn dcc_mpsep(&mut self, f: &str, s0: Box<DccSave>, x: &[f64], round: usize) -> Vec<(usize, usize, Vec<Candidate>, Vec<Vec<f64>>)> {
        use super::dyncount_cuts as d;
        let mut out = vec![(d::MP_NV, 0, Vec::new(), Vec::new())];
        let s1 = self.dcc_save(true);
        for (k, side) in [(d::MP_P0, 0), (d::MP_P0, 1), (d::MP_NV, 1)] {
            if d::over_budget(false) || self.time_up() {
                d::g_add(false, d::G_SKIP, 1);
                continue;
            }
            let t0 = std::time::Instant::now();
            self.dcc_load(&s0);
            let mut c = Vec::new();
            let pts = d::with(k, [0.5, 2.0][side], || self.mpsep_extra(f, x, round, &mut c, &mut None, &mut true, &mut (0, 0, 0, 0, 0, 0.0)));
            d::g_add(false, d::G_NS, t0.elapsed().as_nanos() as u64);
            out.push((k, side, c, pts));
        }
        self.dcc_load(&s1);
        out
    }

    /// 根の別枠の選び ([`Self::root_cut_loop`] の `mp_quota` の所と同じ式) を、影の点・本数・平行度で回して比べる
    fn dcc_mp_pick(&self, sh: Vec<(usize, usize, Vec<Candidate>, Vec<Vec<f64>>)>, base: Vec<Candidate>, pool: &[Candidate], chosen: &[Candidate], x: &[f64]) {
        use super::dyncount_cuts as d;
        let p = self.p;
        let cnorm = p.cost.iter().map(|c| c * c).sum::<f64>().sqrt();
        let q = tunable!("ENOMOTO_T_MIP_MPSEP_EXTRA", 5usize, usize);
        let maxpar = tunable!("ENOMOTO_T_MIP_MPSEP_MAXPAR", 0.3, f64);
        let pick = |pool: &[Candidate], q: usize, maxpar: f64| -> Vec<u64> {
            let mut ex: Vec<(f64, &Candidate)> = pool.iter().map(|c| (cut_score(c, p, cnorm), c)).collect();
            ex.sort_by(|a, b| b.0.total_cmp(&a.0));
            let mut got: Vec<&Candidate> = Vec::new();
            for (_, c) in ex {
                if got.len() >= q {
                    break;
                }
                if !chosen.iter().chain(got.iter().copied()).any(|e| e.coefs == c.coefs && e.rhs == c.rhs || c.coefs.parallelism(&e.coefs) > maxpar) {
                    got.push(c);
                }
            }
            got.iter().map(|c| c.coefs.fingerprint(c.rhs)).collect()
        };
        let b = pick(pool, q, maxpar);
        for k in [d::MP_P0, d::MP_NV, d::MP_EXTRA, d::MP_MAXPAR] {
            d::tally(k, false, true, true);
        }
        for side in 0..2 {
            let m = [0.5, 2.0][side];
            d::shadow_result(false, d::MP_EXTRA, side, false, &b, &pick(pool, ((q as f64 * m) as usize).max(1), maxpar), 1.0);
            d::shadow_result(false, d::MP_MAXPAR, side, false, &b, &pick(pool, q, (maxpar * m).min(1.0)), 1.0);
        }
        for (k, side, mut c, pts) in sh {
            if !pts.is_empty() {
                c.extend(base.iter().cloned());
                for c in c.iter_mut() {
                    let norm = c.coefs.iter().map(|(_, a)| a * a).sum::<f64>().sqrt().max(1e-300);
                    let ev = |pt: &[f64]| (c.coefs.iter().map(|(j, a)| a * pt[j]).sum::<f64>() - c.rhs) / norm;
                    c.efficacy = pts.iter().map(|pt| ev(pt)).fold(ev(x), f64::max);
                }
                c.retain(|c| c.efficacy > 1e-6);
            }
            let r = pick(&c, q, maxpar);
            d::shadow_result(false, k, side, r != b, &b, &r, 1.0);
        }
    }

    /// 木のノードの分離の影: 分離し直した候補を、長さの上限 ([`Self::node_cut_maxlen`]) と既定の選びに通して比べる
    fn dcc_node(&mut self, st: DccSt, x: &[f64], cands: &[Candidate], max_rows: usize) {
        use super::dyncount_cuts as d;
        let maxlen = 50usize.max(self.p.n_full() / 40);
        let any = |lo: usize, hi: usize| cands.iter().any(|c| c.coefs.len() > lo && c.coefs.len() <= hi);
        if !cands.is_empty() {
            let at = |a: usize, b: usize| a.max(self.p.n / b);
            d::tally(d::MAXLEN_MIN, true, any(at(25, 40), maxlen), any(maxlen, at(100, 40)));
            // DIV は半分にすると上限が伸び、2 倍にすると縮む
            d::tally(d::MAXLEN_DIV, true, any(maxlen, at(50, 20)), any(at(50, 80), maxlen));
        }
        let n = d::g_add(true, d::G_ROUND, 0) as usize;
        let res = self.dcc_sep(st, x, n, &[cands]);
        if !res.shadow || cands.is_empty() {
            return;
        }
        let t0 = std::time::Instant::now();
        let p = self.p;
        let max_node = (max_rows - self.lp.num_rows()).min(rmcut!("ENOMOTO_T_MIP_NODE_MAX_CUTS", 20usize, crate::mip::rmcut::NO_CAP, usize));
        let tk = crate::ticks::snap();
        let run = |k: usize, m: f64, mut c: Vec<Candidate>| -> Vec<u64> {
            d::with(k, m, || {
                self.node_cut_maxlen(&mut c);
                select_cuts(c, max_node, p).iter().map(|c| c.coefs.fingerprint(c.rhs)).collect()
            })
        };
        let b = run(d::NK, 1.0, cands.to_vec());
        for k in [d::MAXLEN_MIN, d::MAXLEN_DIV] {
            for side in 0..2 {
                d::shadow_result(true, k, side, false, &b, &run(k, [0.5, 2.0][side], cands.to_vec()), 1.0);
            }
        }
        for (k, side, diff, c, w) in res.sh {
            d::shadow_result(true, k, side, diff, &b, &run(k, [0.5, 2.0][side], c), w);
        }
        crate::ticks::restore(&tk);
        d::g_add(true, d::G_NS, t0.elapsed().as_nanos() as u64);
    }

    fn select_cuts_highs(&mut self, cands: Vec<Candidate>, max_cuts: usize, x: &[f64], maxpar: f64) -> Vec<Candidate> {
        let tol = FEASTOL;
        let mut sc: Vec<(f64, Candidate)> = Vec::new();
        for c in cands {
            pick_ticks(crate::ticks::LUM, 3 * c.coefs.len());
            let act: f64 = c.coefs.iter().map(|(j, a)| a * x[j]).sum();
            let viol = act - c.rhs;
            if viol <= tol {
                continue;
            }
            let mut norm = 0.0;
            let mut nact = 0usize;
            for (j, a) in c.coefs.iter() {
                let active = if a > 0.0 { x[j] > self.dom.global_lo[j] + tol } else { x[j] < self.dom.global_up[j] - tol };
                if active {
                    norm += a * a;
                    nact += 1;
                }
            }
            if nact == 0 {
                continue;
            }
            sc.push((viol / (nact as f64 * norm.sqrt()), c));
        }
        if sc.is_empty() {
            return Vec::new();
        }
        sc.sort_by(|a, b| b.0.total_cmp(&a.0));
        self.sep.cutsel_best = self.sep.cutsel_best.max(sc[0].0);
        let min_score = self.sep.cutsel_factor * self.sep.cutsel_best;
        let mut keep = sc.partition_point(|s| s.0 >= min_score);
        let lower = sc.len() / 20;
        let upper = sc.len() - 1;
        if keep <= lower {
            keep = (sc.len() / 2).max(1);
            self.sep.cutsel_factor = sc[keep - 1].0 / self.sep.cutsel_best;
        } else if keep > upper {
            self.sep.cutsel_factor = sc[upper].0 / self.sep.cutsel_best;
        }
        let hfam = cutsel_hfam();
        if hfam.is_some() && keep < sc.len() {
            // 試作 `ENOMOTO_MIP_CUTSEL_HFAM`: 全体の下限 (cutsel_factor × cutsel_best) を通らなかったカットも、同じ族のそのラウンドの最良の
            // frac 倍以上なら残す。並べ方は `r` なら族の最良に対する比 (族の間で上位から交互になる)、ほかは全体の下限を通ったものの後ろに点数順
            let frac = tunable!("ENOMOTO_T_CUTSEL_HFAM_FRAC", 0.5, f64);
            let mut fam_best = [0.0f64; 16];
            for (v, c) in &sc {
                let f = (c.src % 16) as usize;
                fam_best[f] = fam_best[f].max(*v);
            }
            let rel = hfam == Some(true);
            let tail = sc.split_off(keep);
            let nglob = sc.len();
            sc.extend(tail.into_iter().filter(|(v, c)| *v >= frac * fam_best[(c.src % 16) as usize]));
            if env_str!("ENOMOTO_MIP_DEBUG_CUTSEL_HFAM").is_some() {
                eprintln!("CUTSEL_HFAM: glob {nglob} + fam {} (max_cuts {max_cuts})", sc.len() - nglob);
            }
            if rel {
                sc.sort_by(|a, b| (b.0 / fam_best[(b.1.src % 16) as usize]).total_cmp(&(a.0 / fam_best[(a.1.src % 16) as usize])).then(b.0.total_cmp(&a.0)));
            }
        } else {
            sc.truncate(keep);
        }
        let mut chosen: Vec<(f64, Candidate)> = Vec::new();
        for (_, c) in sc {
            if chosen.len() >= max_cuts {
                break;
            }
            let nc = c.coefs.iter().map(|(_, v)| v * v).sum::<f64>().sqrt();
            if chosen.iter().any(|(nd, d)| c.coefs.dot(&d.coefs).abs() > maxpar * nc * nd) {
                continue;
            }
            chosen.push((nc, c));
        }
        chosen.into_iter().map(|(_, c)| c).collect()
    }

    /// `ENOMOTO_MIP_CUT_CLIQUE_EXTEND` (既定 1、`0` で外す。計測 23 で既定化): 根のカットのループで LP に入れるカットのうち集合詰め込みの形
    /// (0-1 列だけ、係数の絶対値がそろい、文字の和 <= 1) のものを、衝突グラフ ([`Self::clique_graph_get`]、元の行 + プロービングの含意)
    /// と前のラウンドまでに入れた同じ形のカットの文字の組で、極大なクリークまで延ばす (前処理のクリーク行の拡張
    /// [`super::extend_clique_rows`] と同じ規則。足す文字は LP 解の値の大きい順)。physiciansched6-2 では根のカットの大半が非零 2 の
    /// 衝突のカットで、根のループは 49224 で止まるが、再スタートの前処理がそのカットの行を延ばすと (834 行に 1488 非零) 根の LP が
    /// そのまま 49324 (最適値) になる。延ばした後で同じになったカットは 1 本にする
    fn extend_clique_cuts(&mut self, chosen: &mut Vec<Candidate>, x: &[f64], round: usize) {
        let p = self.p;
        // 集合詰め込みの形のカットがなければ何もしない (衝突グラフを作らない。作ると後の clique カットの判定が使うグラフが変わり、
        // drayage-25-23 では延ばすカットが 0 本なのに再スタートが 1 回増えて 10 -> 22 秒になっていた)
        let any_sp = {
            let is_bin = |j: usize| p.is_int[j] && self.dom.global_lo[j] == 0.0 && self.dom.global_up[j] == 1.0;
            let sp_form = |c: &Candidate| {
                let s = c.coefs.iter().next().map_or(0.0, |e| e.1.abs());
                c.coefs.len() >= 2
                    && s > 0.0
                    && c.coefs.iter().all(|(j, a)| is_bin(j) && (a.abs() - s).abs() <= 1e-9 * s)
                    && ((c.rhs / s + c.coefs.iter().filter(|&(_, a)| a < 0.0).count() as f64) - 1.0).abs() <= 1e-9
            };
            chosen.iter().filter(|c| sp_form(c)).count()
        };
        let (any_sp, any_sp_n) = (any_sp > 0, any_sp);
        // `ENOMOTO_T_MIP_CUT_CLIQUE_EXTEND_MIN_FRAC` = f (既定 0.5、計測 23 で既定化): 集合詰め込みの形のカットが選んだカットの f 未満のラウンドでは延ばさない
        // (physiciansched6-2 はほぼ全部 (44/44・266/314)。drayage-25-23 は 100 本中 1〜21 本で、延ばすと再スタートの経路が変わり 10 -> 14〜22 秒)
        let min_frac = tunable!("ENOMOTO_T_MIP_CUT_CLIQUE_EXTEND_MIN_FRAC", 0.5, f64);
        if any_sp {
            let short = |f: f64| (any_sp_n as f64) < f * chosen.len() as f64;
            super::dyncount_cuts::tally(super::dyncount_cuts::CLQEXT_FRAC, false, short(0.5 * min_frac) != short(min_frac), short((2.0 * min_frac).min(1.0)) != short(min_frac));
        }
        if !any_sp || (min_frac > 0.0 && (any_sp_n as f64) < min_frac * chosen.len() as f64) {
            return;
        }
        let g = self.clique_graph_use('c');
        let is_bin = |j: usize| p.is_int[j] && self.dom.global_lo[j] == 0.0 && self.dom.global_up[j] == 1.0;
        let val = |l: u32| -> f64 {
            let j = (l / 2) as usize;
            if l % 2 == 0 { x[j] } else { 1.0 - x[j] }
        };
        let (mut ext, mut added, mut sp) = (0usize, 0usize, 0usize);
        let mut seen: crate::fixhash::HashSet<Vec<u32>> = crate::fixhash::HashSet::default();
        let mut keep = vec![true; chosen.len()];
        for (ci, c) in chosen.iter_mut().enumerate() {
            if c.coefs.len() < 2 {
                continue;
            }
            let s = c.coefs.at(0).1.abs();
            if !(s > 0.0) || !c.coefs.iter().all(|(j, a)| is_bin(j) && ((a.abs() - s).abs() <= 1e-9 * s)) {
                continue;
            }
            let nneg = c.coefs.iter().filter(|&(_, a)| a < 0.0).count() as f64;
            if ((c.rhs / s + nneg) - 1.0).abs() > 1e-9 {
                continue;
            }
            sp += 1;
            let mut lits: Vec<u32> = c.coefs.iter().map(|(j, a)| if a > 0.0 { 2 * j as u32 } else { 2 * j as u32 + 1 }).collect();
            let adj = |a: u32, b: u32| g.adjacent(a, b) || self.smat.cut_clique_adj.get(&a).is_some_and(|v| v.contains(&b));
            // 候補: 隣接の最も少ない文字の隣接 (グラフ + 前のカット)
            let &l0 = lits.iter().min_by_key(|&&l| g.neighbors(l).len() + self.smat.cut_clique_adj.get(&l).map_or(0, |v| v.len())).unwrap();
            let in_cut: crate::fixhash::HashSet<usize> = c.coefs.iter().map(|(j, _)| j).collect();
            let mut cands: Vec<u32> = g.neighbors(l0).iter().copied().chain(self.smat.cut_clique_adj.get(&l0).into_iter().flatten().copied()).filter(|&l| {
                let j = (l / 2) as usize;
                !in_cut.contains(&j) && is_bin(j)
            }).collect();
            cands.sort_unstable();
            cands.dedup();
            cands.sort_by(|&a, &b| val(b).total_cmp(&val(a)).then(a.cmp(&b)));
            let n0 = lits.len();
            for l in cands {
                if lits.iter().any(|&m| m / 2 == l / 2) {
                    continue;
                }
                if lits.iter().all(|&m| adj(m, l)) {
                    lits.push(l);
                }
            }
            let mut key = lits.clone();
            key.sort_unstable();
            if !seen.insert(key) {
                keep[ci] = false;
                continue;
            }
            // カットの組を前のカットの辺として覚える (次のラウンドから使う)
            if lits.len() > n0 {
                ext += 1;
                added += lits.len() - n0;
                let mut coefs: Vec<(usize, f64)> = Vec::with_capacity(lits.len());
                let mut rhs = 1.0;
                for &l in &lits {
                    let j = (l / 2) as usize;
                    if l % 2 == 0 {
                        coefs.push((j, 1.0));
                    } else {
                        coefs.push((j, -1.0));
                        rhs -= 1.0;
                    }
                }
                coefs.sort_unstable_by_key(|e| e.0);
                c.coefs = coefs.into();
                c.rhs = rhs;
            }
            if lits.len() <= 64 {
                for a in 0..lits.len() {
                    for b in 0..lits.len() {
                        if a != b && !g.adjacent(lits[a], lits[b]) {
                            let v = self.smat.cut_clique_adj.entry(lits[a]).or_default();
                            if !v.contains(&lits[b]) {
                                v.push(lits[b]);
                            }
                        }
                    }
                }
            }
        }
        let mut k = 0;
        chosen.retain(|_| {
            k += 1;
            keep[k - 1]
        });
        if self.params.verbose {
            eprintln!("MIP: cut round {round}: clique extension of cuts: {sp} set packing cuts, {ext} extended by {added} literals ({} literals with cut edges)", self.smat.cut_clique_adj.len());
        }
    }

    /// clique カット用の衝突グラフ (根で一度だけ作って使い回す)。
    pub(super) fn clique_graph_get(&mut self) -> std::sync::Arc<super::clique::CliqueGraph> {
        let p = self.p;
        // 試作 `ENOMOTO_MIP_DEPDROP=s`: 前処理の最後に、従属な等式を消す前の行から作ったグラフ ([`super::problem::PreStruct::clique`])
        // 試作 `ENOMOTO_MIP_LEARN2` の `t` ([`super::learn2`]): 学んだ長さ 2 の節があれば、それも辺にして作る (前処理の最後の表は使わない)
        let learned: Vec<(u32, u32)> = if super::learn2('t') && !self.params.submip && !self.learned2.is_empty() && self.smat.clique_graph.is_none() {
            let mut e = p.conflict_edges.clone();
            e.extend_from_slice(&self.learned2);
            e.sort_unstable();
            e.dedup();
            self.learned2_at_build = self.learned2.len();
            e
        } else if super::structcut('q') && !self.params.submip && self.smat.clique_graph.is_none() && !super::structcut_pairs(p).is_empty() {
            // 試作 `ENOMOTO_MIP_STRUCTCUT` の `q` ([`super::structcut`]): 大 M の順序の式の長さ 2 の節も辺にして作る
            // (前処理の最後の表は使わず、今の大域の境界で作り直すので、クリークのカットの道筋も変わる)
            let mut e = p.conflict_edges.clone();
            e.extend_from_slice(&super::structcut_pairs(p));
            e.sort_unstable();
            e.dedup();
            if self.params.verbose {
                eprintln!("MIP: STRUCTCUT q: clique graph from {} conflict pairs + {} big-M clauses", p.conflict_edges.len(), super::structcut_pairs(p).len());
            }
            e
        } else {
            Vec::new()
        };
        if self.smat.clique_graph.is_none() && learned.is_empty() {
            if let Some(g) = p.pre.as_ref().and_then(|s| s.clique.clone()) {
                self.smat.clique_graph = Some(g);
            }
        }
        if self.smat.clique_graph.is_none() {
            let binary: Vec<bool> = (0..p.n).map(|j| p.is_int[j] && self.dom.global_lo[j] >= 0.0 && self.dom.global_up[j] <= 1.0).collect();
            let g = super::clique::CliqueGraph::build_with(p.n, &p.rows, &p.row_lo, &p.row_up, &binary, &self.dom.global_lo, &self.dom.global_up, if learned.is_empty() { &p.conflict_edges } else { &learned });
            if !learned.is_empty() && self.params.verbose {
                // 学んだ節のうち、グラフに無かった辺 (列が大域で固定・0-1 でないものは build_with が飛ばす)
                let newe = self.learned2.iter().filter(|&&(a, b)| a / 2 != b / 2 && !p.conflict_edges.contains(&(a, b)) && !g0_adjacent(p, &self.dom, a, b)).count();
                eprintln!("MIP: LEARN2 t: clique graph rebuilt with {} learned 2-literal clauses ({} not implied by a single row or the probing pairs): {} edges", self.learned2.len(), newe, g.num_edges());
            }
            if self.params.verbose && !self.params.submip && learned.is_empty() {
                let g0 = super::clique::CliqueGraph::build(p.n, &p.rows, &p.row_lo, &p.row_up, &binary, &self.dom.global_lo, &self.dom.global_up);
                eprintln!("MIP: clique graph: {} edges ({} from rows, probing implications {})", g.num_edges(), g0.num_edges(), p.conflict_edges.len());
                // 診断 `ENOMOTO_MIP_DEBUG_CLQINF` (調べ C の 12 節): HiGHS のクリークの表の `processNewEdge` の規則に当たる文字の数。
                // (a) 文字 l が y と ¬y の両方と衝突 (または ¬l と衝突) → l = 0 に固定できる、(b) l と y、¬l と ¬y がどちらも衝突 → y = ¬l と代入できる
                if env_str!("ENOMOTO_MIP_DEBUG_CLQINF").is_some() {
                    let (mut ninf, mut nsub) = (0usize, 0usize);
                    for l in 0..2 * p.n as u32 {
                        let nb = g.neighbors(l);
                        if nb.binary_search(&(l ^ 1)).is_ok() || nb.iter().any(|&y| y & 1 == 0 && nb.binary_search(&(y ^ 1)).is_ok()) {
                            ninf += 1;
                        }
                        if l & 1 == 0 {
                            nsub += nb.iter().filter(|&&y| y / 2 > l / 2 && g.adjacent(l ^ 1, y ^ 1)).count();
                        }
                    }
                    eprintln!("MIP: CLQINF: literals fixable by the clique rule {ninf}, substitutable pairs {nsub} (columns {})", p.n);
                }
            }
            self.smat.clique_graph = Some(std::sync::Arc::new(g));
        }
        self.smat.clique_graph.clone().unwrap()
    }

    /// 使い道 `u` (`c`: カットのクリーク拡張、`d`: クリークのカットの分離など) のグラフ。診断 `ENOMOTO_MIP_DIAG_CLQTAB_USE`
    /// ([`super::clique::clqtab_use`]) が付いていないか、`u` の表の入り切りが元のグラフ (`b`) と同じなら [`Self::clique_graph_get`] と同じ。
    /// 違うときは、その時の大域の境界と `conflict_edges` で表の入り切りだけ変えて作ったグラフを返す (元が作り直されるまで使い回す)
    pub(super) fn clique_graph_use(&mut self, u: char) -> std::sync::Arc<super::clique::CliqueGraph> {
        let base = self.clique_graph_get();
        if !super::clique::clqtab_use_diag() {
            return base;
        }
        let tab = super::clique::clqtab_use(u);
        if tab == super::clique::clqtab_use('b') {
            return base;
        }
        let key = std::sync::Arc::as_ptr(&base) as usize;
        if let Some((k, t, g)) = &self.smat.clique_graph_alt {
            if *k == key && *t == tab {
                return g.clone();
            }
        }
        let p = self.p;
        let binary: Vec<bool> = (0..p.n).map(|j| p.is_int[j] && self.dom.global_lo[j] >= 0.0 && self.dom.global_up[j] <= 1.0).collect();
        let g = super::clique::CliqueGraph::build_with_stop_rows_tab(p.n, &p.rows, &p.row_lo, &p.row_up, &binary, &self.dom.global_lo, &self.dom.global_up, &p.conflict_edges, &|| false, super::clique::clqrow_on(), tab)
            .expect("止めの合図を見ないので作り切る");
        if self.params.verbose {
            eprintln!("MIP: DIAG_CLQTAB_USE: graph for use '{u}' rebuilt with the clique table {tab}: {} edges (base {} edges)", g.num_edges(), base.num_edges());
        }
        let g = std::sync::Arc::new(g);
        self.smat.clique_graph_alt = Some((key, tab, g.clone()));
        g
    }

    /// 試作 `ENOMOTO_MIP_LCGCLQ` ([`super::lcgclq`]): 元のクリークのグラフ ∪ 大域の学んだ長さ 2 の節 (印が無限) で LP 解 `x` を切るクリークを探し、
    /// 元のグラフにない組を含む 3 文字以上のものを返す
    pub(super) fn lcgclq_separate(&mut self, x: &[f64]) -> Vec<RawCut> {
        use std::sync::atomic::Ordering::Relaxed;
        let st = &super::lcgclq::STATS;
        let p = self.p;
        let binary: Vec<bool> = (0..p.n).map(|j| p.is_int[j] && self.dom.global_lo[j] == 0.0 && self.dom.global_up[j] == 1.0).collect();
        let free_bin = |j: usize| binary[j];
        let mut ge: Vec<(u32, u32)> = self
            .learned2
            .iter()
            .zip(&self.learned2_u)
            .filter(|&(&(a, b), &u)| u.is_infinite() && a / 2 != b / 2 && free_bin((a / 2) as usize) && free_bin((b / 2) as usize))
            .map(|(&e, _)| e)
            .collect();
        if ge.is_empty() {
            return Vec::new();
        }
        ge.sort_unstable();
        ge.dedup();
        let base = self.clique_graph_get();
        let need = match &self.smat.lcgclq_graph {
            None => true,
            Some((_, k)) => ge.len() >= 2 * (*k).max(1),
        };
        if need {
            let fresh = ge.iter().filter(|&&(a, b)| !base.adjacent(a, b)).count();
            // 元のグラフ (クリークのカットと同じもの) に組を足す (行から作り直すと、前処理の最後の表 `p.pre.clique` の辺を落とす)
            let g = base.with_extra(&ge);
            st[2].fetch_add(1, Relaxed);
            st[3].fetch_add(ge.len() as u64, Relaxed);
            st[4].fetch_add(fresh as u64, Relaxed);
            if self.params.verbose {
                eprintln!("MIP: LCGCLQ: clique graph rebuilt with {} global learned pairs ({} not in the clique graph): {} edges (clique graph {})", ge.len(), fresh, g.num_edges(), base.num_edges());
            }
            self.smat.lcgclq_graph = Some((std::sync::Arc::new(g), ge.len()));
        }
        let g = self.smat.lcgclq_graph.as_ref().unwrap().0.clone();
        let raws = g.separate(x, tunable!("ENOMOTO_T_MIP_CLIQUE_MAX", 100usize, usize));
        st[5].fetch_add(raws.len() as u64, Relaxed);
        let mut out = Vec::new();
        for raw in raws {
            // 文字に直す (係数 +1 は x_j = 1、-1 は x_j = 0)
            let lits: Vec<u32> = raw.coefs.iter().filter(|&&(j, _)| j < p.n).map(|&(j, c)| if c > 0.0 { 2 * j as u32 } else { 2 * j as u32 + 1 }).collect();
            if lits.len() < 3 {
                continue;
            }
            let new_pair = (0..lits.len()).any(|i| (i + 1..lits.len()).any(|k| !base.adjacent(lits[i], lits[k])));
            if !new_pair {
                continue;
            }
            st[6].fetch_add(1, Relaxed);
            st[7].fetch_add(lits.len() as u64, Relaxed);
            out.push(raw);
        }
        out
    }

    /// 診断 `ENOMOTO_MIP_DIAG_VIAGG` ([`super::viagg`]): 0-1 でない列の含意をクリークでまとめたときに減る行の数と、LP の写しに
    /// まとめた行・カットを足した下界を 1 行の JSON で出す。LP は写し、別のスレッドで動かす (手間の時計・道筋に触れない)
    fn viagg_diag(&mut self, at: &str) {
        use super::viagg as va;
        let had = self.smat.clique_graph.is_some();
        let g = self.clique_graph_use('d');
        if !had {
            self.smat.clique_graph = None;
        }
        let p = self.p;
        let (glo, gup) = (self.dom.global_lo.clone(), self.dom.global_up.clone());
        let bin: Vec<bool> = (0..p.n).map(|j| p.is_int[j] && glo[j] == 0.0 && gup[j] == 1.0).collect();
        let free = |j: usize| glo[j] < gup[j];
        let (st, rimp) = va::row_imps(p, &glo, &gup, &bin);
        // プロービングの含意 (相手が 0-1 でない列のもの)
        let prob: Vec<va::Imp> = p
            .implied_bounds
            .iter()
            .filter(|t| bin[t.0 as usize] && !bin[t.2 as usize] && free(t.2 as usize))
            .map(|&(y, v, k, u, b)| (k, u, 2 * y + u32::from(!v), if u { b } else { -b }))
            .collect();
        // 学んだ長さ 2 の節 (同時に成り立たない組) のうち、片方が 0-1 の文字で、もう片方が 0-1 でない列のもの。印が無限のものだけを使う
        let (mut learned, mut n_l2, mut n_mixed, mut n_below) = (Vec::<va::Imp>::new(), 0usize, 0usize, 0usize);
        for (c, u) in self.lit_conflicts.live_tagged() {
            if c.len() != 2 {
                continue;
            }
            n_l2 += 1;
            let (mut a, mut b) = (c.at(0), c.at(1));
            if !bin[a.0] {
                std::mem::swap(&mut a, &mut b);
            }
            if !bin[a.0] || bin[b.0] || !free(b.0) {
                continue;
            }
            if u != f64::INFINITY {
                n_below += 1;
                continue;
            }
            n_mixed += 1;
            let int = p.is_int[b.0];
            // b が `x <= v` なら含意は `x >= v` (整数なら floor(v) + 1)、`x >= v` なら `x <= v` (整数なら ceil(v) − 1)
            let v = match (b.1, int) {
                (true, true) => -(b.2.floor() + 1.0),
                (true, false) => -b.2,
                (false, true) => b.2.ceil() - 1.0,
                (false, false) => b.2,
            };
            learned.push((b.0 as u32, !b.1, 2 * a.0 as u32 + u32::from(a.1), v));
        }
        let gr = va::groups(&glo, &gup, &rimp, &prob, &learned);
        let offset = p.offset;
        let lp0 = self.lp.clone();
        let halt = crate::cancel::inherit().flag();
        let line = std::thread::scope(|sc| {
            sc.spawn(crate::mip::domain::own(move || {
                crate::cancel::with_halt(halt, || {
                    let secs = |t: std::time::Instant| t.elapsed().as_secs_f64();
                    let dl = |s: u64| std::time::Instant::now() + std::time::Duration::from_secs(s);
                    let x = lp0.col_values();
                    let t0 = std::time::Instant::now();
                    // 1 段目: 行の含意だけをクリークで覆う。2 段目: ほかの出どころの文字で伸ばす
                    let (mut agg, mut ext): (Vec<va::Row>, Vec<va::Row>) = (Vec::new(), Vec::new());
                    let mut cov: crate::fixhash::HashSet<(u32, bool, u32)> = Default::default();
                    let (mut n_cl, mut maxcl, mut grown, mut capped) = (0usize, 0usize, 0usize, false);
                    let (mut gk, mut gl) = ([0usize; 3], [0usize; 3]);
                    let mut keys: Vec<_> = gr.keys().copied().collect();
                    keys.sort_unstable();
                    let d = dl(120);
                    for &key in &keys {
                        let e = &gr[&key];
                        for (s, m) in [1u8, 2, 4].iter().enumerate() {
                            let k = e.ent(*m).len();
                            gk[s] += usize::from(k > 0);
                            gl[s] += k;
                        }
                        let ent = e.ent(1);
                        if ent.is_empty() {
                            continue;
                        }
                        let all = e.ent(7);
                        let (cl, c) = va::cover(&g, &ent, d);
                        capped |= c;
                        for c in cl {
                            maxcl = maxcl.max(c.len());
                            if c.len() >= 2 {
                                n_cl += 1;
                                cov.extend(c.iter().map(|t| (key.0, key.1, t.0)));
                                agg.push(va::row_of(key, e.bound, &c));
                            }
                            let w = if std::time::Instant::now() < d { va::extend(&g, &c, &all) } else { c.clone() };
                            if w != c {
                                grown += 1;
                            }
                            if w != c || c.len() >= 2 {
                                ext.push(va::row_of(key, e.bound, &w));
                            }
                        }
                    }
                    // 消せる行: 有限の側が全部まとめた行に覆われるもの
                    let mut sides: std::collections::BTreeMap<u32, bool> = Default::default();
                    for (im, _, i) in &rimp {
                        *sides.entry(*i).or_insert(true) &= cov.contains(&(im.0, im.1, im.2));
                    }
                    let gone = sides.values().filter(|&&b| b).count();
                    let t_agg = secs(t0);
                    let mut arms = String::new();
                    let solve = |lp: &mut L, rows: &[va::Row]| -> (Option<f64>, u64, f64) {
                        let r: Vec<(Vec<(usize, f64)>, f64, f64)> = rows.iter().map(|r| (r.0.clone(), f64::NEG_INFINITY, r.1)).collect();
                        lp.add_rows(&r);
                        let (i0, t) = (lp.total_iterations(), std::time::Instant::now());
                        let s = lp.solve(&SolveLimits { deadline: Some(dl(120)), ..Default::default() });
                        ((s == LpStatus::Optimal).then(|| lp.objective() + offset), (lp.total_iterations() - i0) as u64, secs(t))
                    };
                    let show = |v: Option<f64>| v.map_or("null".to_string(), |v| format!("{v:.10e}"));
                    let viol = |r: &[va::Row]| r.iter().filter(|r| r.0.iter().map(|&(j, a)| a * x[j]).sum::<f64>() - r.1 > 1e-6 * (1.0 + r.1.abs())).count();
                    for (name, r) in [("agg", &agg), ("ext", &ext)] {
                        if !r.is_empty() {
                            let (o, it, s) = solve(&mut lp0.clone(), r);
                            arms += &format!(",\"{name}\":[{},{},{},{it},{s:.3}]", r.len(), viol(r), show(o));
                        }
                    }
                    // カットの形: 出どころごとに、破れるものがなくなるまで (30 ラウンド・60 秒まで)
                    for (name, mask, merge) in [("p1", 2u8, false), ("p", 2, true), ("r", 1, true), ("rp", 3, true), ("rpl", 7, true)] {
                        let mut lp = lp0.clone();
                        let t = std::time::Instant::now();
                        let mut h = String::new();
                        for _ in 0..30 {
                            if secs(t) > 60.0 {
                                break;
                            }
                            let mut c = va::separate(&g, &gr, &lp.col_values(), mask, merge);
                            if c.is_empty() {
                                break;
                            }
                            let (n, big) = (c.len(), c.iter().filter(|c| c.2 >= 2).count());
                            c.truncate(5000);
                            let rows: Vec<va::Row> = c.into_iter().map(|c| c.1).collect();
                            let (o, it, _) = solve(&mut lp, &rows);
                            h += &format!("{}[{n},{big},{},{it}]", if h.is_empty() { "" } else { "," }, show(o));
                            if o.is_none() {
                                break;
                            }
                        }
                        arms += &format!(",\"c_{name}\":[{h}]");
                    }
                    format!(
                        "VIAGG {{\"at\":\"{at}\",\"n\":{},\"m\":{},\"lp_rows\":{},\"obj\":{:.10e},\"nonbin\":[{},{}],\"bb\":{},\"bi\":{},\"bc\":{},\"nn\":{},\"two\":{},\"prob\":{},\"prob_all\":{},\"l2\":{n_l2},\"learned\":{n_mixed},\"below\":{n_below},\"gk\":{gk:?},\"gl\":{gl:?},\"cl\":{n_cl},\"maxcl\":{maxcl},\"gone\":{gone},\"grown\":{grown},\"capped\":{capped},\"t_agg\":{t_agg:.3}{arms}}}",
                        p.n, p.m, lp0.num_rows(), lp0.objective() + offset,
                        (0..p.n).filter(|&j| p.is_int[j] && !bin[j] && free(j)).count(), (0..p.n).filter(|&j| !p.is_int[j] && free(j)).count(),
                        st.bb, st.bi, st.bc, st.nn, st.two_sided, prob.len(), p.implied_bounds.len()
                    )
                })
            }))
            .join()
            .expect("VIAGG")
        });
        eprintln!("{line}");
        if va::has(if at == "end" { "stop" } else { "start" }) {
            std::process::exit(0);
        }
    }

    /// 診断 `ENOMOTO_MIP_DIAG_CLQSTR` ([`super::clqstr`]): 今の根の LP 解で、いまの分離と行から始める形が見つける破れたクリークを数え、
    /// それぞれを足して解き直した下界を 1 行の JSON で出す。LP は写し、別のスレッドで動かす (手間の時計・道筋に触れない)
    fn clqstr_diag(&mut self, at: &str) {
        use super::clqstr as cs;
        const CAP: usize = 2000; // 1 ラウンドに LP へ入れる本数の上限 (破れの大きい順)
        let rounds = if cs::long() { usize::MAX } else { 10 };
        let had = self.smat.clique_graph.is_some();
        let g = self.clique_graph_use('d');
        if !had {
            self.smat.clique_graph = None;
        }
        let p = self.p;
        let sig = self.clique_sig_max();
        let bin: Vec<bool> = (0..p.n).map(|j| p.is_int[j] && self.dom.global_lo[j] >= 0.0 && self.dom.global_up[j] <= 1.0).collect();
        let offset = p.offset;
        let lp0 = self.lp.clone();
        let (slf_int, lo, up) = (&p.is_int, &self.dom.lo, &self.dom.up);
        let nfrac = |x: &[f64]| (0..p.n).filter(|&j| slf_int[j] && lo[j] < up[j] && (x[j] - x[j].round()).abs() > 1e-6).count();
        let halt = crate::cancel::inherit().flag();
        let line = std::thread::scope(|sc| {
            sc.spawn(crate::mip::domain::own(move || {
                crate::cancel::with_halt(halt, || {
                    let secs = |t: std::time::Instant| t.elapsed().as_secs_f64();
                    let dl = |s: u64| std::time::Instant::now() + std::time::Duration::from_secs(s);
                    // LP に入っているクリークのカットも行 T に使う
                    let cut_rows = |lp: &L| -> Vec<Vec<u32>> { (p.m..lp.num_rows()).filter_map(|i| cs::as_clique(&lp.row(i), lp.row_bounds(i).1, &bin)).collect() };
                    let x = lp0.col_values();
                    let vmax = |c: &[RawCut]| c.iter().map(|c| cs::viol(c, &x)).fold(0.0f64, f64::max);
                    let t = std::time::Instant::now();
                    let cur = g.separate(&x, 100);
                    let t_cur = secs(t);
                    let t = std::time::Instant::now();
                    let all = g.separate_from(&x, usize::MAX, usize::MAX);
                    let t_all = secs(t);
                    let t = std::time::Instant::now();
                    let (row, st) = cs::separate_rows(&g, &cut_rows(&lp0), &x, dl(120));
                    let t_row = secs(t);
                    let sup = |c: &[RawCut]| -> Vec<Vec<u32>> { c.iter().map(|c| cs::support(c, &x)).collect() };
                    let (s_cur, s_all, s_row) = (sup(&cur), sup(&all), sup(&row));
                    let new_of = |b: &[Vec<u32>]| -> (usize, f64) {
                        let k = cs::covered(&s_row, b, 2 * p.n);
                        row.iter().zip(k).filter(|t| !t.1).fold((0, 0.0f64), |a, t| (a.0 + 1, a.1.max(cs::viol(t.0, &x))))
                    };
                    let (n_all, n_cur) = (new_of(&s_all), new_of(&s_cur));
                    let lost = cs::covered(&s_all, &s_row, 2 * p.n).iter().filter(|&&b| !b).count();
                    let mut arms = String::new();
                    for (k, name) in ["cur", "all", "row", "all+row"].iter().enumerate() {
                        let mut lp = lp0.clone();
                        let mut h = String::new();
                        let t = std::time::Instant::now();
                        for _ in 0..rounds {
                            if cs::long() && secs(t) >= 60.0 {
                                break;
                            }
                            let x = lp.col_values();
                            let ts = std::time::Instant::now();
                            let mut c = match k {
                                0 => g.separate(&x, 100),
                                2 => Vec::new(),
                                _ => g.separate_from(&x, usize::MAX, usize::MAX),
                            };
                            if k >= 2 {
                                let r = cs::separate_rows(&g, &cut_rows(&lp), &x, dl(60)).0;
                                let (sr, sc) = (r.iter().map(|c| cs::support(c, &x)).collect::<Vec<_>>(), c.iter().map(|c| cs::support(c, &x)).collect::<Vec<_>>());
                                let cov = cs::covered(&sr, &sc, 2 * p.n);
                                c.extend(r.into_iter().zip(cov).filter(|t| !t.1).map(|t| t.0));
                            }
                            let found = c.len();
                            c.sort_by(|a, b| cs::viol(b, &x).total_cmp(&cs::viol(a, &x)));
                            c.truncate(CAP);
                            let t_sep = secs(ts);
                            if c.is_empty() {
                                break;
                            }
                            let rows: Vec<(Vec<(usize, f64)>, f64, f64)> = c.iter().map(|c| (c.coefs.to_vec(), f64::NEG_INFINITY, c.rhs)).collect();
                            lp.add_rows(&rows);
                            let (i0, tl) = (lp.total_iterations(), std::time::Instant::now());
                            let s = lp.solve(&SolveLimits { deadline: Some(dl(120)), ..Default::default() });
                            if !h.is_empty() {
                                h.push(',');
                            }
                            let ok = s == LpStatus::Optimal;
                            h += &format!("[{found},{},{},{},{t_sep:.3},{:.3},{}]", c.len(), if ok { format!("{:.10e}", lp.objective() + offset) } else { "null".into() }, if ok { nfrac(&lp.col_values()) } else { 0 }, secs(tl), lp.total_iterations() - i0);
                            if !ok {
                                break;
                            }
                        }
                        arms += &format!(",\"lp_{name}\":{{\"secs\":{:.3},\"rounds\":[{h}]}}", secs(t));
                    }
                    let f = |v: f64| if v.is_finite() { v } else { 0.0 };
                    format!(
                        "CLQSTR {{\"at\":\"{at}\",\"n\":{},\"m\":{},\"lp_rows\":{},\"cliques\":{},\"obj\":{:.10e},\"nfrac\":{},\"sig_max\":{},\"cur\":[{},{:.6},{t_cur:.3}],\"all\":[{},{:.6},{t_all:.3}],\"row\":[{},{:.6},{t_row:.3}],\"row_new_all\":[{},{:.6}],\"row_new_cur\":[{},{:.6}],\"all_not_in_row\":{lost},\"tight\":{},\"lits\":{},\"pairs\":{},\"pairs_nodrop\":{},\"pair_max\":{:.6},\"skipped\":{},\"capped\":{}{arms}}}",
                        p.n, p.m, lp0.num_rows(), g.long_rows().len(), lp0.objective() + offset, nfrac(&x), sig.map_or("null".into(), |v| v.to_string()),
                        cur.len(), vmax(&cur), all.len(), vmax(&all), row.len(), vmax(&row), n_all.0, n_all.1, n_cur.0, n_cur.1,
                        st.tight, st.lits, st.pairs, st.pairs_nodrop, f(st.pair_max), st.skipped, st.capped
                    )
                })
            }))
            .join()
            .expect("CLQSTR")
        });
        eprintln!("{line}");
        if at == "end" && super::clqstr::stop() {
            std::process::exit(0);
        }
    }

    /// `ENOMOTO_MIP_CLIQUE_CUTS=auto` の判定 (試作): 根の LP 解で破れる clique カットだけを LP に入れて解き直し、目的値の伸びが
    /// `ENOMOTO_T_MIP_CLIQUE_AUTO_GAIN` (既定 1e-3) x max(1, |目的値|) を超えれば使う。試した行は外し、LP の状態を戻す。
    /// drayage-25-23 では 99718.79 -> 100121.99 (4e-3、HiGHS の根の下界と同じ)。clique カットを常に使うと misc07 の根は
    /// 1535.54 -> 1536.21 しか上がらないのに木が変わって 7 秒 -> 10 秒に遅くなる
    fn clique_trial(&mut self, root_iters: u64) -> bool {
        let t0 = std::time::Instant::now();
        let Some((obj0, obj1, nfrac0, nfrac1, ncuts)) = self.clique_trial_lp(root_iters) else {
            if self.params.verbose {
                eprintln!("MIP: clique trial: no violated clique cuts; not used ({:.2}s)", t0.elapsed().as_secs_f64());
            }
            return false;
        };
        let thr = tunable!("ENOMOTO_T_MIP_CLIQUE_AUTO_GAIN", 1e-3, f64) * obj0.abs().max(1.0);
        // `ENOMOTO_T_MIP_CLIQUE_AUTO_FRAC` = r (> 0): 分数の列の数が r 倍以下に減るときも使う (目的値が既に最適値で動かない
        // drayage-100-23 でも、clique カットで LP 解が整数に近づき根の RENS が最適解を見つける)
        let frac_r = tunable!("ENOMOTO_T_MIP_CLIQUE_AUTO_FRAC", 0.0, f64);
        let on = obj1 - obj0 > thr || (frac_r > 0.0 && (nfrac1 as f64) <= frac_r * nfrac0 as f64);
        if self.params.verbose {
            eprintln!("MIP: clique trial: {ncuts} cuts, LP {obj0:.10e} -> {obj1:.10e}, fractional {nfrac0} -> {nfrac1}; {} ({:.2}s)", if on { "used" } else { "not used" }, t0.elapsed().as_secs_f64());
        }
        on
    }

    /// 今の LP 解で破れる clique カットだけを LP に入れて解き直し、(目的値, 入れた後の目的値, 分数の列の数, 入れた後の数, カットの数)
    /// を返す (破れるカットがなければ `None`)。試した行は外し、LP の状態を戻す
    fn clique_trial_lp(&mut self, root_iters: u64) -> Option<(f64, f64, usize, usize, usize)> {
        self.clique_trial_lp_cap(root_iters, None, 0.0)
    }

    /// [`Self::clique_trial_lp`] に上限 (反復, 秒) と効き目の下限をつけたもの (`ENOMOTO_MIP_CLQFB_CAP`)。効き目の下限で試さないときは
    /// 入れた後の目的値を入れる前と同じにして返す (使わない側に倒れる)
    fn clique_trial_lp_cap(&mut self, root_iters: u64, cap: Option<(u64, f64)>, min_eff: f64) -> Option<(f64, f64, usize, usize, usize)> {
        let g = self.clique_graph_use('d');
        let x = self.lp.col_values();
        let cuts = g.separate(&x, tunable!("ENOMOTO_T_MIP_CLIQUE_MAX", 100usize, usize));
        if cuts.is_empty() {
            return None;
        }
        let eff_max = cuts
            .iter()
            .map(|c| {
                let act: f64 = c.coefs.iter().map(|&(j, a)| a * x[j]).sum();
                let norm = c.coefs.iter().map(|&(_, a)| a * a).sum::<f64>().sqrt();
                if norm > 0.0 { (act - c.rhs) / norm } else { 0.0 }
            })
            .fold(0.0f64, f64::max);
        if cap.is_some() && self.params.verbose {
            eprintln!("MIP: clique fallback: {} cuts, max efficacy {eff_max:.3e}", cuts.len());
        }
        if eff_max < min_eff {
            let obj0 = self.lp.objective();
            let nf = self.fractional(&x).len();
            if self.params.verbose {
                eprintln!("MIP: clique fallback: max efficacy {eff_max:.3e} < {min_eff:.3e}; the trial skipped (ENOMOTO_MIP_CLQFB_CAP)");
            }
            return Some((obj0, obj0, nf, nf, cuts.len()));
        }
        let obj0 = self.lp.objective();
        let nfrac0 = self.fractional(&x).len();
        let saved = self.lp.save_state();
        let m0 = self.lp.num_rows();
        let rows: Vec<(Vec<(usize, f64)>, f64, f64)> = cuts.iter().map(|c| (c.coefs.to_vec(), f64::NEG_INFINITY, c.rhs)).collect();
        self.lp.add_rows(&rows);
        // `ENOMOTO_MIP_TREE3_CLIQUECAP` (試作、既定では使わない。analysis/tree_close3_20261104.md): 試しの LP に時間の上限
        // max(`ENOMOTO_T_MIP_TREE3_CLIQUECAP_MIN` (1 秒), `ENOMOTO_T_MIP_TREE3_CLIQUECAP_MULT` (2) x 根の LP の秒) を置く (超えたら使わない)。
        // neos-3216931-puriri ではこの LP 1 回が 285〜388 秒 (根の LP は 11.7 秒) かかり、伸びは 0 で使われなかった
        let deadline = if let Some((_, secs)) = cap.filter(|c| c.1.is_finite()) {
            Some(self.deadline_in(secs))
        } else if env_str!("ENOMOTO_MIP_TREE3_CLIQUECAP").is_some_and(|v| v != "0") {
            let secs = tunable!("ENOMOTO_T_MIP_TREE3_CLIQUECAP_MIN", 1.0, f64).max(tunable!("ENOMOTO_T_MIP_TREE3_CLIQUECAP_MULT", 2.0, f64) * self.root_lp_secs);
            Some(self.deadline_in(secs))
        } else {
            self.deadline
        };
        let it_lim = cap.map_or(10 * root_iters.max(100) + 10_000, |c| c.0);
        let it0 = self.lp.total_iterations();
        let st = self.lp.solve(&SolveLimits { iteration_limit: it_lim, cutoff: f64::INFINITY, deadline });
        if self.params.verbose && st != LpStatus::Optimal && (deadline != self.deadline || cap.is_some()) {
            eprintln!("MIP: clique fallback: the trial LP stopped ({st:?}, {} iters, ENOMOTO_MIP_TREE3_CLIQUECAP / CLQFB_CAP)", self.lp.total_iterations() - it0);
        } else if self.params.verbose && cap.is_some() {
            eprintln!("MIP: clique fallback: the trial LP {} iters (cap {it_lim})", self.lp.total_iterations() - it0);
        }
        let obj1 = if st == LpStatus::Optimal { self.lp.objective() } else { obj0 };
        let nfrac1 = if st == LpStatus::Optimal { self.fractional(&self.lp.col_values()).len() } else { nfrac0 };
        let mut remove = vec![false; self.lp.num_rows()];
        for r in remove.iter_mut().skip(m0) {
            *r = true;
        }
        self.lp.delete_rows(&remove);
        self.lp.restore_state(&saved);
        Some((obj0, obj1, nfrac0, nfrac1, cuts.len()))
    }

    /// 試作 `ENOMOTO_MIP_CLIQUE_CUTS=probe` の判定 (課題 CLIQFB、analysis/cliqfb_20261111.md): 根のカットのループの 0 ラウンド目の始めで、
    /// クリークカットなし・ありのそれぞれで `ENOMOTO_T_MIP_CLIQUE_PROBE_ROUNDS` (5) ラウンドずつ回し ([`Self::probe_cut_mode`]、選び方は
    /// カットの選び方の比べの結果に従う。目的値が動かないラウンドでも止めない)、下界の伸び (g0, g1) と時間 (t0, t1) を比べる。使うのは
    /// g1 - g0 > `ENOMOTO_T_MIP_CLIQUE_PROBE_GAIN` (1e-4) x max(1, |目的値|) かつ時間あたりの伸び g1 / t1 が
    /// `ENOMOTO_T_MIP_CLIQUE_PROBE_RATE` (1.0) x g0 / t0 以上のとき (時間は下限 `ENOMOTO_T_MIP_CLIQUE_PROBE_TMIN` (0.5 秒) で測る)。どちらの伸びも 1e-9 x max(1, |目的値|) 以下なら、終わりの LP 解の分数の列の数が
    /// `ENOMOTO_T_MIP_CLIQUE_PROBE_FRAC` (0.9、0 で使わない) 倍以下に減るときも使う (今の fallback の drayage-100-23 の規則と同じ考え)。
    /// 比べの時間は全体の `ENOMOTO_T_MIP_CLIQUE_PROBE_TIME_FRAC` (0.05) 倍まで。勝った側の終わりの状態 (足したカット・LP の状態) に戻し、
    /// 負けた側のカットはプールに入れる。(使うか, 勝った側で回ったラウンド数) を返し、`self.smat.clique_auto` を決める
    fn clique_probe(&mut self) -> (bool, usize) {
        let t_all = std::time::Instant::now();
        let k = tunable!("ENOMOTO_T_MIP_CLIQUE_PROBE_ROUNDS", 5usize, usize).max(1);
        let tfrac = tunable!("ENOMOTO_T_MIP_CLIQUE_PROBE_TIME_FRAC", 0.05, f64);
        let budget = if tfrac > 0.0 && self.params.frac_tl().is_finite() { tfrac * self.params.frac_tl() } else { f64::INFINITY };
        let deadline = t_all + std::time::Duration::from_secs_f64(budget.min(1e6));
        let pool = self.probe_pool_on();
        let never = |_: usize, _: f64, _: f64| false;
        let obj = self.lp.objective();
        let scale = obj.abs().max(1.0);
        let nfrac_start = self.fractional(&self.lp.col_values()).len();
        // `probe_s` (試作 `probe` の余分を減らす形): (1) 始めの LP 解で破れるクリークカットがなければ比べない (使わない)。(2) 「あり」の側を
        // 先に回し、選ばれたクリークカットが 0 本なら「なし」の側は同じ道筋になるので回さない (その終わりの状態から使わずに続ける)。
        // 58 問の根だけの回では、既定でクリークカットの破れが 0 本の 42 問でも比べを回し、nw04 5.8 秒・mzzv42z 4.7 秒を使っていた
        let skip = matches!(clique_cuts_mode(), Some("probe_s") | Some("probe_r") | Some("probe_f"));
        // `probe_r` (`probe_s` に足す形): 使わないと決めたら、どちらの側の状態も捨てて比べの前の状態のまま続け、負けた側のカットもプールに
        // 入れない (既定のループと同じ道筋にする。比べの時間は呼び出し側で時間の上限の起点をずらす)。roll3000 は `probe_s` で使わない判定なのに、
        // 比べの「なし」の側の状態とプールに入れた「あり」の側のカットで道筋が変わり、種 1〜3 とも 23〜33 秒 -> 49〜60 秒に遅くなった
        let rest = matches!(clique_cuts_mode(), Some("probe_r") | Some("probe_f"));
        // `probe_r`: 使わないと決めたら、比べの中で作った衝突グラフも捨てる (グラフは既定でもカットのクリーク拡張 `extend_clique_cuts` が
        // 初めて要るときに、その時の大域的な境界で作る。比べで早く作ると拡張が変わり道筋が変わる。neos859080 は `probe_s` で破れなしの判定なのに
        // 根の下界が 1.87 -> 2 に変わった)
        let graph_was = self.smat.clique_graph.is_some();
        if skip && self.clique_graph_use('d').separate(&self.lp.col_values(), 1).is_empty() {
            self.smat.clique_auto = Some(false);
            if rest && !graph_was {
                self.smat.clique_graph = None;
            }
            if self.params.verbose {
                eprintln!("MIP: clique probe: no violated clique cuts; not used ({:.2}s)", self.start.elapsed().as_secs_f64());
            }
            return (false, 0);
        }
        self.sep.tls.probe_no_flat_stop = true;
        // `probe` (v2、分担の計測の形) は「なし」→「あり」の順
        let first0 = if skip {
            None
        } else {
            self.smat.clique_auto = Some(false);
            Some(self.probe_cut_mode(pool, k, deadline, &never, true))
        };
        self.sep.tls.probe_clique_rows = 0;
        self.smat.clique_auto = Some(true);
        let (h1, n1, e1) = self.probe_cut_mode(pool, k, deadline, &never, true);
        let nclq = self.sep.tls.probe_clique_rows;
        if skip && nclq == 0 {
            self.sep.tls.probe_no_flat_stop = false;
            let mut nr = 0;
            if let Some(e) = e1.filter(|_| !rest) {
                nr = e.rounds;
                self.probe_restore(e);
            }
            self.smat.clique_auto = Some(false);
            if rest && !graph_was {
                self.smat.clique_graph = None;
            }
            if self.params.verbose {
                eprintln!("MIP: clique probe ({k} rounds): no clique cuts chosen in {} rounds ({n1} cuts); not used (kept {nr} rounds, probe {:.2}s, {:.2}s)", h1.len(), t_all.elapsed().as_secs_f64(), self.start.elapsed().as_secs_f64());
            }
            return (false, nr);
        }
        let (h0, n0, e0) = match first0 {
            Some(v) => v,
            None => {
                self.smat.clique_auto = Some(false);
                self.probe_cut_mode(pool, k, deadline, &never, true)
            }
        };
        self.sep.tls.probe_no_flat_stop = false;
        // `probe_f`: 両方の側がそろっている同じラウンド数の値で比べる (比べの時間の上限で片方が早く止まったとき、ラウンド数の違う伸びを比べない)
        let m = if clique_cuts_mode() == Some("probe_f") { h0.len().min(h1.len()) } else { usize::MAX };
        let at = |h: &Vec<(f64, f64)>| if m == usize::MAX { h.last().copied() } else { m.checked_sub(1).and_then(|i| h.get(i).copied()) };
        let (g0, t0) = at(&h0).unwrap_or((0.0, 0.0));
        let (g1, t1) = at(&h1).unwrap_or((0.0, 0.0));
        let f0 = e0.as_ref().map_or(nfrac_start, |e| if e.rounds > 0 { e.nfrac } else { nfrac_start });
        let f1 = e1.as_ref().map_or(nfrac_start, |e| if e.rounds > 0 { e.nfrac } else { nfrac_start });
        // 時間の下限 `ENOMOTO_T_MIP_CLIQUE_PROBE_TMIN` (0.5 秒): 比べが短い問題では時間の差は誤差なので伸びだけで比べる
        // (rococoC10-001000: なし 0.10 秒で 15.6%、あり 0.11 秒で 17.0%)
        let tmin = tunable!("ENOMOTO_T_MIP_CLIQUE_PROBE_TMIN", 0.5, f64).max(1e-3);
        let rate = |g: f64, t: f64| g.max(0.0) / t.max(tmin);
        let gain_thr = tunable!("ENOMOTO_T_MIP_CLIQUE_PROBE_GAIN", 1e-4, f64) * scale;
        let rate_r = tunable!("ENOMOTO_T_MIP_CLIQUE_PROBE_RATE", 1.0, f64);
        let frac_r = tunable!("ENOMOTO_T_MIP_CLIQUE_PROBE_FRAC", 0.9, f64);
        let by_gain = g1 - g0 > gain_thr && rate(g1, t1) >= rate_r * rate(g0, t0);
        let flat = g0 <= 1e-9 * scale && g1 <= 1e-9 * scale;
        let by_frac = frac_r > 0.0 && flat && (f1 as f64) <= frac_r * f0 as f64 && f1 < f0;
        let on = by_gain || by_frac;
        let (win, lose) = if on { (e1, e0) } else { (e0, e1) };
        let (win, lose) = if rest && !on { (None, None) } else { (win, lose) };
        if rest && !on && !graph_was {
            self.smat.clique_graph = None;
        }
        if let Some(e) = lose {
            for (c, _, r) in &e.rows {
                self.add_to_pool(c, *r);
            }
        }
        let mut nr = 0;
        if let Some(e) = win {
            nr = e.rounds;
            self.probe_restore(e);
        }
        self.smat.clique_auto = Some(on);
        if self.params.verbose {
            eprintln!(
                "MIP: clique probe ({k} rounds): without {n0} cuts gain {:.3e} ({t0:.2}s, {} rounds, fractional {f0}), with {n1} cuts ({nclq} clique) gain {:.3e} ({t1:.2}s, {} rounds, fractional {f1}) relative; {} (kept {nr} rounds, LP {:.10e}, probe {:.2}s, {:.2}s)",
                g0 / scale,
                h0.len(),
                g1 / scale,
                h1.len(),
                if on { if by_gain { "used" } else { "used (fractional)" } } else { "not used" },
                self.lp.objective(),
                t_all.elapsed().as_secs_f64(),
                self.start.elapsed().as_secs_f64()
            );
        }
        (on, nr)
    }

    /// `ENOMOTO_MIP_CLIQUE_CUTS=fallback` の判定 (試作): 根の切除平面ループを clique カットなしで回し終えた LP で、破れる clique
    /// カットだけを入れた LP の伸び g_c を測り、ループ全体の伸び g_d (clique なしのカットでの伸び) と比べる。
    /// g_c > `ENOMOTO_T_MIP_CLIQUE_FB_GAIN` (既定 1e-4) x max(1, |目的値|) かつ g_c > `ENOMOTO_T_MIP_CLIQUE_FB_RATIO` (既定 0.5) x g_d
    /// なら使う (ほかのカットで伸びない問題でだけ使う)。drayage-25-23 は g_d = 0、30n20b8 は g_d = 15 に対し g_c は 1 程度
    /// `ENOMOTO_MIP_CLIQUE_CUTS=sigmoid` (cand1119 で既定、analysis/rootgap_20261116/clq の README): 使う・使わないの 2 択でなく、根の LP 解で測る点数 s から
    /// f = 1 / (1 + exp(-a (s - b))) を求め、根の clique カットの 1 ラウンドの本数の上限を round(f x `ENOMOTO_T_MIP_CLIQUE_MAX`) にする (0 本なら使わない、
    /// ノードでは使わない)。a = `ENOMOTO_T_MIP_CLIQUE_SIG_A` (既定 1.8)、b = `ENOMOTO_T_MIP_CLIQUE_SIG_B` (既定 0.41)。s は次の 4 つの [0, 1] の量の平均:
    /// - sp: 元の行のうち集合詰め込み・分割の形 (2 値列だけ、係数がすべて同じ c、c > 0 なら上限 = c、c < 0 なら下限 = c) の行の割合
    /// - ed: 衝突グラフの辺の数 / 2 値列の数 を ln(1 + 辺/列) / ln(101) で [0, 1] に (100 で 1)
    /// - fr: LP 解で分数の 2 値列のうち、衝突グラフに辺を持つものの割合
    /// - vi: LP 解で破れる clique カットの数 (最大 100) / 100
    ///
    /// `ENOMOTO_MIP_DEBUG_CLQSIG` なら、どの設定でも根で s と 4 つの量を出す (a・b を合わせるための記録)。(s, f) を返す
    pub(super) fn clique_sig_score(&mut self) -> (f64, f64) {
        let p = self.p;
        let binary: Vec<bool> = (0..p.n).map(|j| p.is_int[j] && self.dom.global_lo[j] >= 0.0 && self.dom.global_up[j] <= 1.0).collect();
        let nbin = binary.iter().filter(|&&b| b).count();
        let mut nsp = 0usize;
        for (i, r) in p.rows.iter().enumerate() {
            if r.len() < 2 || !r.iter().all(|&(j, _)| binary[j]) {
                continue;
            }
            let c = r[0].1;
            if c == 0.0 || !r.iter().all(|&(_, a)| (a - c).abs() <= 1e-12 * c.abs()) {
                continue;
            }
            let tol = 1e-9 * c.abs().max(1.0);
            if (c > 0.0 && (p.row_up[i] - c).abs() <= tol) || (c < 0.0 && (p.row_lo[i] - c).abs() <= tol) {
                nsp += 1;
            }
        }
        let sp = nsp as f64 / p.m.max(1) as f64;
        let g = self.clique_graph_use('d');
        let ed = ((1.0 + g.num_edges() as f64 / nbin.max(1) as f64).ln() / 101f64.ln()).min(1.0);
        let x = self.lp.col_values();
        let fracs: Vec<usize> = self.fractional(&x).into_iter().map(|(j, _)| j).filter(|&j| binary[j]).collect();
        let fr = if fracs.is_empty() {
            0.0
        } else {
            fracs.iter().filter(|&&j| !g.neighbors(2 * j as u32).is_empty() || !g.neighbors(2 * j as u32 + 1).is_empty()).count() as f64 / fracs.len() as f64
        };
        let vi = g.separate(&x, 100).len().min(100) as f64 / 100.0;
        let s = (sp + ed + fr + vi) / 4.0;
        let (a, b) = (tunable!("ENOMOTO_T_MIP_CLIQUE_SIG_A", 1.8, f64), tunable!("ENOMOTO_T_MIP_CLIQUE_SIG_B", 0.41, f64));
        let f = sigmoid(a * (s - b));
        if self.params.verbose || env_str!("ENOMOTO_MIP_DEBUG_CLQSIG").is_some() {
            eprintln!("CLQSIG s {s:.4} sp {sp:.4} ed {ed:.4} fr {fr:.4} vi {vi:.4} (rows {} bin {nbin} edges {} frac {}) a {a} b {b} f {f:.4}", p.m, g.num_edges(), fracs.len());
        }
        (s, f)
    }

    /// `sigmoid`・`sigmoid_a` の f を決め、本数の上限が 1 本以上なら `clique_auto` を真にする (再スタートの後は最初の求解の f を引き継ぐ)
    fn clique_sig_init(&mut self) {
        let f = match CLIQUE_SIG_FIRST.with(|c| c.get()) {
            Some(v) if self.params.restarts > 0 => v,
            _ => {
                let (s, f) = self.clique_sig_score();
                self.sep.tls.clique_sig_s = s;
                f
            }
        };
        if self.params.restarts == 0 {
            CLIQUE_SIG_FIRST.with(|c| c.set(Some(f)));
        }
        self.clique_sig_set(f);
    }

    fn clique_sig_set(&mut self, f: f64) {
        self.smat.clique_sig = Some(f);
        self.smat.clique_auto = Some(self.clique_sig_max().is_some_and(|k| k > 0));
        if self.params.verbose {
            eprintln!("MIP: clique sigmoid: f {f:.4}, clique cuts per root round {}", self.clique_sig_max().unwrap_or(0));
        }
    }

    /// `sigmoid`・`sigmoid_a` の 1 ラウンドの clique カットの本数の上限 (それ以外は `None`)
    fn clique_sig_max(&self) -> Option<usize> {
        let f = self.smat.clique_sig.filter(|_| clique_sig_mode())?;
        Some((f * tunable!("ENOMOTO_T_MIP_CLIQUE_MAX", 100usize, usize) as f64).round() as usize)
    }

    /// 試作 `sigmoid_a` (適応): 根のループの `ENOMOTO_T_MIP_CLIQUE_SIG_ADAPT_ROUND` (3) ラウンド目の始めに、今の LP 解で破れる clique カットだけを
    /// 1 回入れた LP の伸び g_c ([`Self::clique_trial_lp_cap`]、行は外して戻す) を、直前のラウンドの伸び g_r (LP の解き直し 1 回分。どちらも
    /// LP を 1 回解く仕事なので仕事あたりの伸びの比になる) と比べ、z = a (s - b) + β ln(ρ) (s は根の始めの点数) (ρ = (g_c + ε) / (g_r + ε)、ln ρ は ±5 に切る、
    /// β = `ENOMOTO_T_MIP_CLIQUE_SIG_BETA` (1)、ε = 1e-9 x max(1, |目的値|)) で f を決め直す
    fn clique_sig_adapt(&mut self, root_iters: u64, prev_obj: f64) {
        let obj = self.lp.objective();
        let scale = obj.abs().max(1.0);
        let eps = 1e-9 * scale;
        let gr = (obj - prev_obj).max(0.0);
        let gc = match self.clique_trial_lp_cap(root_iters, None, 0.0) {
            Some((o0, o1, ..)) => (o1 - o0).max(0.0),
            None => 0.0,
        };
        let lr = ((gc + eps) / (gr + eps)).ln().clamp(-5.0, 5.0);
        let s = self.sep.tls.clique_sig_s;
        let (a, b) = (tunable!("ENOMOTO_T_MIP_CLIQUE_SIG_A", 1.8, f64), tunable!("ENOMOTO_T_MIP_CLIQUE_SIG_B", 0.41, f64));
        let f = sigmoid(a * (s - b) + tunable!("ENOMOTO_T_MIP_CLIQUE_SIG_BETA", 1.0, f64) * lr);
        if self.params.verbose || env_str!("ENOMOTO_MIP_DEBUG_CLQSIG").is_some() {
            eprintln!("CLQSIG adapt: g_c {:.3e} g_r {:.3e} relative, ln rho {lr:.3}, f {:.4} -> {f:.4}", gc / scale, gr / scale, self.smat.clique_sig.unwrap_or(0.0));
        }
        if self.params.restarts == 0 {
            CLIQUE_SIG_FIRST.with(|c| c.set(Some(f)));
        }
        self.clique_sig_set(f);
    }

    fn clique_fallback_trial(&mut self, root_iters: u64, first_obj: f64) -> bool {
        let t0 = std::time::Instant::now();
        let mode = clqfb_cap();
        let cap = if mode.is_empty() {
            None
        } else {
            let (lp_s, lp_it, nr) = self.sep.tls.clqfb_loop;
            let mult = tunable!("ENOMOTO_T_MIP_CLQFB_CAP_MULT", 3.0, f64);
            let it_ref = (lp_it as f64 / nr.max(1) as f64).max(root_iters as f64);
            let s_ref = (lp_s / nr.max(1) as f64).max(self.root_lp_secs);
            let its = if mode.contains('i') { ((mult * it_ref) as u64).max(tunable!("ENOMOTO_T_MIP_CLQFB_CAP_MINIT", 2000u64, u64)) } else { 10 * root_iters.max(100) + 10_000 };
            let secs = if mode.contains('t') { (mult * s_ref).max(tunable!("ENOMOTO_T_MIP_CLQFB_CAP_MIN", 4.0, f64)) } else { f64::INFINITY };
            if self.params.verbose {
                eprintln!("MIP: clique fallback: cap {its} iters / {secs:.2}s (loop: {nr} rounds, LP {lp_it} iters {lp_s:.2}s; root LP {root_iters} iters {:.2}s)", self.root_lp_secs);
            }
            Some((its, secs))
        };
        // `s` はループで目的値が動いたとき (g_d > 1e-9 x max(1, |目的値|)) だけ: 動かないときは分数の列の数の規則 (`ENOMOTO_T_MIP_CLIQUE_FB_FRAC`) で
        // 使う問題がある (drayage-100-23・neos-827175 は効き目 0.19〜0.38 で、目的値は動かず分数の列が減って使う)
        let gd0 = self.lp.objective() - first_obj;
        let min_eff = if mode.contains('s') && gd0 > 1e-9 * self.lp.objective().abs().max(1.0) { tunable!("ENOMOTO_T_MIP_CLQFB_CAP_EFF", 0.2, f64) } else { 0.0 };
        let Some((obj0, obj1, nfrac0, nfrac1, ncuts)) = self.clique_trial_lp_cap(root_iters, cap, min_eff) else {
            if self.params.verbose {
                eprintln!("MIP: clique fallback: no violated clique cuts; not used ({:.2}s)", t0.elapsed().as_secs_f64());
            }
            return false;
        };
        let (gc, gd) = (obj1 - obj0, obj0 - first_obj);
        let scale = obj0.abs().max(1.0);
        // 試作 `ENOMOTO_T_MIP_CLIQUE_FB_MARGINAL` = k (> 0、既定 0 = 使わない。analysis/rootgap_20261116 の 3 節): 比べる相手を、ループ全体の伸び g_d でなく
        // ループの最後の k ラウンドの伸び (限界の伸び) にし、clique カット 1 回の伸びがその `ENOMOTO_T_MIP_CLIQUE_FB_MRATIO` (1) 倍を超えたら使う。
        // ループ全体の伸びと比べると、ほかのカットでよく伸びた問題ほど使われない (mzzv11: g_c 4.6e-4・g_d 3.8e-2 で使わないが、最後の 5 ラウンドの伸びは
        // 6e-5。根で回すと根の下界 −22007 → −21887 で HiGHS (前処理の列挙・プロービングなし) の −21884 と同じ)
        let marg_k = tunable!("ENOMOTO_T_MIP_CLIQUE_FB_MARGINAL", 0usize, usize);
        let gd_cmp = if marg_k > 0 {
            let h = CLQFB_HIST.with(|h| std::mem::take(&mut *h.borrow_mut()));
            match h.len() {
                0 => gd,
                n => obj0 - if n > marg_k { h[n - 1 - marg_k] } else { first_obj },
            }
        } else {
            gd
        };
        let ratio = if marg_k > 0 { tunable!("ENOMOTO_T_MIP_CLIQUE_FB_MRATIO", 1.0, f64) } else { tunable!("ENOMOTO_T_MIP_CLIQUE_FB_RATIO", 0.5, f64) };
        let on = gc > tunable!("ENOMOTO_T_MIP_CLIQUE_FB_GAIN", 1e-4, f64) * scale && gc > ratio * gd_cmp;
        if marg_k > 0 && self.params.verbose {
            eprintln!("MIP: clique fallback (MARGINAL {marg_k}): the last {marg_k} rounds gained {:.3e} relative", gd_cmp / scale);
        }
        // `ENOMOTO_T_MIP_CLIQUE_FB_FRAC` = r (> 0、既定 0.9。0 で使わない): ほかのカットで目的値がまったく動かず (g_d <= 1e-9)、clique カットで分数の列の数が
        // r 倍以下に減るときも使う (drayage-100-23 は根の LP 値が最適値で g_c = 0。clique カットで LP 解が整数に近づき根の RENS が効く)
        let frac_r = tunable!("ENOMOTO_T_MIP_CLIQUE_FB_FRAC", 0.9, f64);
        let on = on || (frac_r > 0.0 && gd <= 1e-9 * scale && (nfrac1 as f64) <= frac_r * nfrac0 as f64);
        if self.params.verbose {
            eprintln!(
                "MIP: clique fallback: {ncuts} cuts, LP {obj0:.10e} -> {obj1:.10e} (g_c {:.3e}, g_d {:.3e} relative), fractional {nfrac0} -> {nfrac1}; {} ({:.2}s)",
                gc / scale,
                gd / scale,
                if on { "used" } else { "not used" },
                t0.elapsed().as_secs_f64()
            );
        }
        on
    }

    /// `ENOMOTO_MIP_CUT_AGG` (試作、既定では使わない): 根のカットのループで、集約した行からのカットの枠
    /// ([`pick_agg_quota`]、`ENOMOTO_T_MIP_CUTSEL_AGG_QUOTA` を指定しなければ 50) を使い、それが回るだけの予算にする:
    /// 面の頂点での分離をしない、1 回の LP の上限を全体の 5% 以上にする、伸びている間は根のカットの時間の上限を延ばす
    /// (削除した試作 `ENOMOTO_MIP_CUT_EXTEND` と同じ)、1 ラウンドの上限を 1000 本に広げない (`ENOMOTO_MIP_NO_CUT_WIDEN` と同じ)。
    /// physiciansched6-2 では HiGHS の根の下界を上げているのが一般係数の tableau・経路集約のカットで、ENOMOTO の候補にも
    /// 似たものがあるのに、元の行・zerohalf の効き目の大きい 2〜3 非零のカットに質の閾値で負けて 1 本も採られていなかった
    /// (analysis/physcmp_20261023.md)
    /// 値が `1` (など下の文字を含まない値) なら全部。文字の並びなら、その部分だけ: `q` 枠、`l` 1 回の LP の上限、`e` 延長、
    /// `w` 上限を広げない、`f` 面の頂点の分離をしない (例 `qlw`。analysis/cand9bisect_20261024.md)
    pub(super) fn cut_agg(&self) -> bool {
        // `ENOMOTO_MIP_SUBMIP_CUT_AGG` (試作、既定では使わない): サブ MIP の根のカットのループでも使う (部分は `ENOMOTO_MIP_CUT_AGG` の値から)
        (!self.params.submip && env_def!("ENOMOTO_MIP_CUT_AGG", "f").is_some())
            || (self.params.submip && (env_str!("ENOMOTO_MIP_SUBMIP_CUT_AGG").is_some() || super::submip_highs('c')))
    }

    /// [`Self::cut_agg`] の部分 `c` を使うか
    fn cut_agg_has(&self, c: char) -> bool {
        self.cut_agg()
            && match env_def!("ENOMOTO_MIP_CUT_AGG", "f") {
                Some(v) if v.chars().any(|d| "qlewf".contains(d)) => v.contains(c),
                _ => true,
            }
    }

    /// `ENOMOTO_MIP_ROOT_CUT_HIGHS` (試作、既定では使わない): 外側の根のカットのループを HiGHS の回し方に寄せる。
    /// (1) 時間の上限をループの始めから数え、`ENOMOTO_T_MIP_CUT_MIN_ROUNDS` (10) ラウンドまでは時間の上限で止めない
    /// (`ENOMOTO_MIP_CUT_CAP_FROM_LOOP` と同じ)、(2) 1 ラウンドに採るカットの上限を `ENOMOTO_T_MIP_ROOT_CUT_HIGHS_MAX_CUTS` (500)・平行度の上限を `..._MAXPAR` (0.9)、
    /// (3) 1 回の LP の時間の上限を全体の `ENOMOTO_T_MIP_ROOT_CUT_HIGHS_LP_TIME_FRAC` (0.1) 以上、上限で止まった LP は解き続ける
    /// (削除した試作 `ENOMOTO_MIP_CUT_LP_CONTINUE` と同じ)、(4) 動かないラウンドで 1 ラウンドの上限を行の数まで広げる規則を使わない。
    /// physiciansched6-2 では HiGHS の根は tableau のカットを 1 ラウンドに 45〜157 本入れて 5〜8 ラウンドで下界を 49324 にする
    /// (tableau の分離を外すと 13 ラウンドで 47960)。ENOMOTO の既定は前景のカットが時間の上限で 0 ラウンド、上限を外しても 50 本ずつで
    /// 伸びず、広げると 1000 本の LP が 1.2 秒の上限に当たって捨てられていた (analysis/highstree_phys_20261024.md)
    /// `ENOMOTO_MIP_CUTSEL_PROBE` の比べ: 既定 (`pool` = false: [`select_cuts`]、50 本) または POOL (HiGHS の点数、1000 本・平行度 0.1、
    /// 2 ラウンド目からはプールで違反しているカットも候補) の選び方で `k` ラウンド (毎ラウンド分離し直す) 回し、下界の伸び・時間・足したカットの本数を返す。終わったら足した行を外し、LP の状態 (基底・LU) と HiGHS の点数の状態を元に戻す。
    /// 戻り値の 1 つ目はラウンドごとの (そこまでの伸び, そこまでの時間)。`stop` が真を返したら (ラウンドの番号, 伸び, 時間)、または
    /// `deadline` を過ぎたら、`k` ラウンドを待たずにやめる。
    /// `keep` なら終わりの状態 ([`ProbeEnd`]) も返す (`ENOMOTO_MIP_CUTSEL_PROBE_KEEP`)。
    pub(super) fn probe_cut_mode(&mut self, pool: bool, k: usize, deadline: std::time::Instant, stop: &dyn Fn(usize, f64, f64) -> bool, keep: bool) -> (Vec<(f64, f64)>, usize, Option<ProbeEnd<L::State>>) {
        self.probe_cut_mode_r(pool, k, deadline, stop, keep, None)
    }

    /// [`Self::probe_cut_mode`] に、`ENOMOTO_MIP_EFFFIX` の `r` の続き (`resume`) を足したもの: 同じ選び方の 1 ラウンドだけの比べの終わりの状態
    /// ([`ProbeResume`]) から 2 ラウンド目を始める (1 ラウンド目をやり直さない)。1 ラウンド目の分の手間 ([`SepTls::probe_work`])・クリークの行の数・
    /// ラウンドの記録は、やり直したときと同じ量を同じ時点で足す (手間で数えるとき (`TIMEDEP` の `c`・`CUTSEL_PROBE_WORK`) だけ使う)
    pub(super) fn probe_cut_mode_r(&mut self, pool: bool, k: usize, deadline: std::time::Instant, stop: &dyn Fn(usize, f64, f64) -> bool, keep: bool, resume: Option<ProbeResume<L::State>>) -> (Vec<(f64, f64)>, usize, Option<ProbeEnd<L::State>>) {
        let mut run = self.probe_begin(pool, k, deadline, keep, resume, stop);
        while !run.done {
            let Some(lim) = self.probe_pre(&mut run, None) else {
                break;
            };
            let _tk_guard = run.tk_c.then(|| crate::ticks::budget_guard(run.cap.min(1e6) * 1e9));
            let st = self.lp.solve(&lim);
            self.probe_post(&mut run, st, stop);
        }
        self.probe_finish(run)
    }

    /// [`Self::probe_cut_mode_r`] の始め: 戻すための状態を取っておき、`resume` があればその終わりの状態から始める
    fn probe_begin(&mut self, pool: bool, k: usize, deadline: std::time::Instant, keep: bool, resume: Option<ProbeResume<L::State>>, stop: &dyn Fn(usize, f64, f64) -> bool) -> ProbeRun<L::State> {
        let t0 = std::time::Instant::now();
        let obj0 = self.lp.objective();
        let st0 = self.lp.save_state();
        let m0 = self.lp.num_rows();
        let keep_sel = (self.sep.cutsel_best, self.sep.cutsel_factor);
        // 比べの分離の副作用を残さない: 乱数・tableau の記憶と予算の数え・面の頂点の時間の勘定・並列の分離の CPU 時間・LP の反復の累計を
        // 保存して最後に戻す (noswot では比べの後の 1 ラウンド目の候補が 120 -> 118 本にずれ、既定を選んでも探索が変わっていた)
        let keep_rng = self.rng;
        let keep_tab = (self.sep.tab_memo.clone(), self.sep.tab_memo_mode, self.sstat.tab_memo_stats, self.sstat.tab_calls, self.sstat.tab_tries);
        let keep_face = (self.sstat.face_secs, self.sstat.face_used, self.sep.face_off_loop, self.sstat.sep_par_cpu, self.sep.last_cut_lp_secs);
        let keep_iters = self.lp.total_iterations();
        let keep_all = self.probe_all_save();
        let cap = if self.params.frac_tl().is_finite() { (self.cut_lp_time_frac() * self.params.frac_tl()).max(1.0) } else { f64::INFINITY };
        // 試作 `ENOMOTO_MIP_TIMEDEP` の `c`: 比べの時間を手間で数える ([`SepTls::probe_work`])。LP 1 回の時間の上限は 5 倍の安全網
        let (td_c, _, _) = self.sep.tls.probe_work;
        let cap = if td_c { 5.0 * cap } else { cap };
        // 試作 `ENOMOTO_MIP_TICKS` の `c` ([`super::ticks_on`]): 比べの経過・打ち切り・1 回の LP の上限を手間の秒 ([`crate::ticks`]) で数える
        // (秒あたりの伸びの比べが回ごとに変わっていた。neos5 では伸びが同じで default と pool の選びが回ごとに違った)
        let tk_c = !td_c && super::ticks_on('c');
        let tk0 = probe_clock();
        let tk_budget = deadline.saturating_duration_since(t0).as_secs_f64();
        // 単位は max(根の LP の反復, 行の数) (根の LP が受け継いだ基底で 1 反復のときに小さくなりすぎないように。`w` と同じ)
        let root_it = self.root_lp_iters.max(self.p.m as u64).max(1) as f64;
        // 試作 `ENOMOTO_MIP_LOSE6_2_TIE`: 同点の比べ直しでは 1 回の LP の上限も `ENOMOTO_T_MIP_LOSE6_2_TIE_BUDGET` 倍にする
        let cap = cap * self.sep.tls.lose6_2_probe_cap_mult;
        // 試作 `ENOMOTO_MIP_CUTSEL_PROBE_FIT` の `d`: 時間で数えるとき (手間で数える `TIMEDEP` の `c`・`TICKS` の `c` では使わない) だけ
        let fit_d = cutsel_probe_fit('d') && !td_c && !tk_c;
        let mut run = ProbeRun {
            pool,
            k,
            deadline,
            keep,
            t0,
            obj0,
            st0,
            m0,
            keep_sel,
            keep_rng,
            keep_tab,
            keep_face,
            keep_iters,
            keep_all,
            cap,
            td_c,
            tk_c,
            tk0,
            tk_budget,
            w_side: 0.0,
            root_it,
            gain: 0.0,
            hist: Vec::new(),
            nadd_hist: Vec::new(),
            nadd: 0,
            all_rows: Vec::new(),
            fit_d,
            r: 0,
            tk_round0: [0u64; crate::ticks::NK],
            tk_a: [0u64; crate::ticks::NK],
            before: 0.0,
            it_r0: 0,
            done: false,
        };
        if let Some(rs) = resume {
            let e = rs.end;
            self.lp.add_rows(&e.rows);
            if keep {
                run.all_rows.extend(e.rows.iter().cloned());
            }
            self.lp.restore_state(&e.lp);
            self.rng = e.rng;
            (self.sep.tab_memo, self.sep.tab_memo_mode, self.sstat.tab_memo_stats, self.sstat.tab_calls, self.sstat.tab_tries) = e.tab;
            (self.sstat.face_secs, self.sstat.face_used, self.sep.face_off_loop, self.sstat.sep_par_cpu, self.sep.last_cut_lp_secs) = e.face;
            (self.sep.cutsel_best, self.sep.cutsel_factor) = e.sel;
            self.lp.set_total_iterations(e.iters);
            self.probe_all_load(e.all);
            crate::ticks::add_raw(&e.tk0);
            run.tk_round0 = e.tk0;
            self.sep.tls.probe_clique_rows += rs.clq;
            run.w_side = rs.w;
            self.sep.tls.probe_work.1 += rs.w;
            run.nadd = rs.nadd;
            run.gain = rs.h0.0;
            run.hist.push(rs.h0);
            run.nadd_hist.push(rs.nadd);
            run.r = if stop(0, rs.h0.0, rs.h0.1) { k } else { 1 };
        }
        run.done = run.r >= k;
        run
    }

    /// 比べの 1 ラウンドの LP の前 (期限の判定・分離・選び・行を足す)。続けるなら LP の解き方を返す。やめるなら `run.done` を立てて `None`。
    /// `over` は期限の判定の値 (`None` ならここで今の手間・時計から出す。2 つの側を交互に進めるときは側ごとの値を渡す)
    fn probe_pre(&mut self, run: &mut ProbeRun<L::State>, over: Option<bool>) -> Option<SolveLimits> {
        let p = self.p;
        let r = run.r;
        if r >= run.k {
            run.done = true;
            return None;
        }
        run.tk_a = crate::ticks::raw();
        let over = over.unwrap_or_else(|| {
            if run.td_c {
                self.sep.tls.probe_work.1 >= self.sep.tls.probe_work.2 || self.probe_tk_over()
            } else if run.tk_c {
                (probe_clock() - run.tk0) * 1e-9 >= run.tk_budget
            } else {
                std::time::Instant::now() >= run.deadline
            }
        });
        // 試作 `ENOMOTO_MIP_CUTSEL_PROBE_FIT` の `d` ([`cutsel_probe_fit`]): 1 ラウンド目の前にも期限を見る
        if self.time_up() || self.lcgt_closed_hint() || ((r > 0 || run.fit_d) && over) {
            run.done = true;
            return None;
        }
        let pool = run.pool;
        let alt_has = |c: char| env_def!("ENOMOTO_MIP_CUTSEL_PROBE_ALT", "NS").is_none_or(|v| v.contains(c));
        let (cands, forced_r): (Vec<Candidate>, Vec<Candidate>) = {
            let x = self.lp.col_values();
            let (mut c, _) = if r == 0 { self.probe_separate0(&x, pool) } else { self.separate_face_split(&x, false) };
            if pool && r > 0 && alt_has('P') {
                for (eff, kk) in self.pool_violated(&x) {
                    let (cc, rr, _) = &self.cut_pool[kk];
                    c.push(Candidate { coefs: cc.to_vec().into(), rhs: *rr, efficacy: eff, forced: false, src: sepprof::SRC_POOL, sub: 0, kind: 0 });
                }
            }
            c.into_iter().partition(|c| !c.forced)
        };
        let x = self.lp.col_values();
        // `ENOMOTO_MIP_CUTSEL_PROBE_ALT`: POOL の側は挙げた部品 (S: 点数、N: 本数、P: プールから戻す) だけ使う ([`Self::pool_part`])
        let nmax = if pool && alt_has('N') { 1000usize } else { tunable!("ENOMOTO_T_MIP_ROOT_MAX_CUTS", 50usize, usize) }.min(p.m.max(50));
        // 診断 `ENOMOTO_MIP_DEBUG_CUTSEL_PROBE` の値に `c` (analysis/v031cmp_20261221/slowrest.md、HEAD5 2026-12-22): 選ぶ前の候補の出どころごとの本数と、
        // 効きの大きい順の上位 8 本 (出どころ・非零・効き) も出す (選ばれなかった強いカットが候補にあったかを見るため。道筋は変えない)
        if env_str!("ENOMOTO_MIP_DEBUG_CUTSEL_PROBE").is_some_and(|v| v.contains('c')) {
            let nm = |sr: u8| sepprof::SRC_NAMES.get((sr & !sepprof::SRC_FACE) as usize).copied().unwrap_or("?");
            let mut cnt: std::collections::BTreeMap<&str, usize> = std::collections::BTreeMap::new();
            for c in &cands {
                *cnt.entry(nm(c.src)).or_insert(0) += 1;
            }
            let mut top: Vec<&Candidate> = cands.iter().collect();
            top.sort_by(|a, b| b.efficacy.total_cmp(&a.efficacy));
            let t: Vec<String> = top.iter().take(8).map(|c| format!("{} nnz {} eff {:.3e}", nm(c.src), c.coefs.len(), c.efficacy)).collect();
            eprintln!("MIP: CUTSEL_PROBE_DIAG: pool {pool} round {r}: candidates {} by source {:?}, forced {}; top by efficacy [{}]", cands.len(), cnt, forced_r.len(), t.join("; "));
        }
        let chosen = if pool && alt_has('S') {
            self.select_cuts_highs(cands, nmax, &x, tunable!("ENOMOTO_T_CUTSEL_HIGHS_MAXPAR", 0.5, f64))
        } else {
            select_cuts(cands, nmax, p)
        };
        self.sep.tls.probe_clique_rows += chosen.iter().chain(forced_r.iter()).filter(|c| c.src & !sepprof::SRC_FACE == sepprof::SRC_CLIQUE).count();
        // 診断 `ENOMOTO_MIP_DEBUG_CUTSEL_PROBE` (analysis/lpstrong_20261218 の 10 節): 比べの各ラウンドで選んだカットの出どころ・非零・効き
        if env_str!("ENOMOTO_MIP_DEBUG_CUTSEL_PROBE").is_some() {
            let d: Vec<String> = chosen.iter().chain(forced_r.iter()).map(|c| format!("src {} nnz {} eff {:.3e}", c.src, c.coefs.len(), c.efficacy)).collect();
            eprintln!("MIP: CUTSEL_PROBE_DIAG: pool {pool} round {r}: obj {:.6e} chosen {}: [{}]", self.lp.objective(), d.len(), d.join("; "));
        }
        let rows: Vec<(Vec<(usize, f64)>, f64, f64)> = chosen.iter().chain(forced_r.iter()).map(|c| (c.coefs.to_vec(), f64::NEG_INFINITY, c.rhs)).collect();
        if rows.is_empty() {
            run.done = true;
            return None;
        }
        run.nadd += rows.len();
        run.before = self.lp.objective();
        self.lp.add_rows(&rows);
        if run.keep {
            run.all_rows.extend(rows.iter().cloned());
        }
        let cap = run.cap;
        let d = std::time::Instant::now() + std::time::Duration::from_secs_f64(cap.min(1e6) * if run.tk_c { 10.0 } else { 1.0 });
        let d = if run.fit_d { d.min(run.deadline) } else { d };
        let d = Some(self.deadline.map_or(d, |g| g.min(d)));
        run.it_r0 = self.lp.total_iterations();
        Some(SolveLimits { iteration_limit: 10 * self.avg_node_iters().max(1000) + 10_000, cutoff: f64::INFINITY, deadline: d })
    }

    /// 比べの 1 ラウンド目の分離 ([`ProbeSep0`])。既定の側は計算して残し、POOL の側は残したものを使う
    fn probe_separate0(&mut self, x: &[f64], pool: bool) -> (Vec<Candidate>, Vec<Candidate>) {
        if env_def!("ENOMOTO_MIP_CUTSEL_PROBE_SEP1", "1").is_none() {
            return self.separate_face_split(x, false);
        }
        if pool {
            return self.sep0_or_separate(x, true, "pool");
        }
        self.sep.tls.probe_sep0 = None;
        let (tk0, face0, par0) = (crate::ticks::raw(), self.sstat.face_ticks, sep_par_ticks());
        let cands = self.separate_face_split(x, false);
        let tk1 = crate::ticks::raw();
        self.sep.tls.probe_sep0 = Some(Box::new(ProbeSep0 {
            x: x.to_vec(),
            m: self.lp.num_rows(),
            cands: cands.clone(),
            rng: self.rng,
            sep: self.sep.clone(),
            st: (self.sstat.tab_memo_stats, self.sstat.tab_calls, self.sstat.tab_tries, self.sstat.face_secs, self.sstat.face_used, self.sstat.sep_par_cpu),
            face_tk: self.sstat.face_ticks - face0,
            par_tk: sep_par_ticks() - par0,
            iters: self.lp.total_iterations(),
            tk: std::array::from_fn(|k| tk1[k].wrapping_sub(tk0[k])),
        }));
        cands
    }

    /// 残した分離の結果 ([`ProbeSep0`]) が今の LP の点・行の数と同じなら、分離し直さずに使う (状態と手間の数えも、分離し直したときと同じにする)。
    /// 違うか、残していなければ分離する。`keep` なら結果を残したままにする (次の使い手がいる)
    fn sep0_or_separate(&mut self, x: &[f64], keep: bool, who: &str) -> (Vec<Candidate>, Vec<Candidate>) {
        let Some(o) = self.sep.tls.probe_sep0.take().filter(|o| o.m == self.lp.num_rows() && o.x.len() == x.len() && o.x.iter().zip(x).all(|(a, b)| a.to_bits() == b.to_bits())) else {
            return self.separate_face_split(x, false);
        };
        if env_def!("ENOMOTO_MIP_CUTSEL_PROBE_SEP1", "1").is_some_and(|v| v.contains('c')) {
            let (tk0, face0, par0) = (crate::ticks::raw(), self.sstat.face_ticks, sep_par_ticks());
            let c = self.separate_face_split(x, false);
            let tk1 = crate::ticks::raw();
            let same = |a: &[Candidate], b: &[Candidate]| {
                a.len() == b.len()
                    && a.iter().zip(b).all(|(a, b)| a.rhs.to_bits() == b.rhs.to_bits() && a.efficacy.to_bits() == b.efficacy.to_bits() && (a.src, a.sub, a.kind, a.forced) == (b.src, b.sub, b.kind, b.forced) && a.coefs.iter().eq(b.coefs.iter()))
            };
            let dtk: Vec<(usize, u64, u64)> = (0..crate::ticks::NK).map(|k| (k, o.tk[k], tk1[k].wrapping_sub(tk0[k]))).filter(|t| t.1 != t.2).collect();
            let (a, b) = (&self.sep, &o.sep);
            // 違う欄の名前 (浮動小数の NaN どうしは同じとみるため、文字にして比べる)
            let mut st: Vec<&str> = Vec::new();
            macro_rules! cmp {
                ($($f:ident),*) => { $(if format!("{:?}", a.$f) != format!("{:?}", b.$f) { st.push(stringify!($f)); })* };
            }
            cmp!(cutsel_best, cutsel_factor, cutpar_ad, cutpar_w, zh_adapt_off, tab_sig, tab_memo_mode, face_off_loop, face_pts, sep_pass, sep_last_gain, path_offset, lasso_round, hcm_auto, nc_rdec);
            cmp!(nc_path_forced, sep_local, sep_act_override, path_collect, dom_ready, last_cut_lp_secs, cut_cont, alt_turn, cut_cont_p2, nc_root_cnt, nca_cut_nnz, d2b_adapt, dcut_last_nnz, nra_age_tick, confcut_node_added);
            for (name, ok) in [("tab_memo", a.tab_memo == b.tab_memo), ("nc_root_fp", a.nc_root_fp == b.nc_root_fp), ("confcut_fp", a.confcut_fp == b.confcut_fp), ("localcut_gfp", a.localcut_gfp == b.localcut_gfp)] {
                if !ok {
                    st.push(name);
                }
            }
            eprintln!(
                "MIP: PROBE_SEP1 check ({who}): cands {}+{} same {} {}, rng {}, state diff {st:?}, stats {}, iters {}, face ticks {}, par ticks {:.0} {:.0}, ticks diff {dtk:?}",
                c.0.len(),
                c.1.len(),
                same(&c.0, &o.cands.0),
                same(&c.1, &o.cands.1),
                self.rng == o.rng,
                (self.sstat.tab_memo_stats, self.sstat.tab_calls, self.sstat.tab_tries, self.sstat.face_used) == (o.st.0, o.st.1, o.st.2, o.st.4),
                self.lp.total_iterations() == o.iters,
                self.sstat.face_ticks - face0 == o.face_tk,
                o.par_tk,
                sep_par_ticks() - par0
            );
            self.sep.tls.probe_sep0 = keep.then_some(o);
            return c;
        }
        self.rng = o.rng;
        let tls = std::mem::take(&mut self.sep.tls);
        self.sep = o.sep.clone();
        self.sep.tls = tls;
        (self.sstat.tab_memo_stats, self.sstat.tab_calls, self.sstat.tab_tries, self.sstat.face_secs, self.sstat.face_used, self.sstat.sep_par_cpu) = o.st;
        self.sstat.face_ticks += o.face_tk;
        self.lp.set_total_iterations(o.iters);
        crate::ticks::add_raw(&o.tk);
        SEP_PAR_TICKS.with(|c| c.set(c.get() + o.par_tk));
        if keep {
            let c = o.cands.clone();
            self.sep.tls.probe_sep0 = Some(o);
            return c;
        }
        o.cands
    }

    /// 比べの 1 ラウンドの LP の後 (手間の数え・伸びの記録・止めの判定)。`self.lp` はそのラウンドを解いた LP
    fn probe_post(&mut self, run: &mut ProbeRun<L::State>, st: LpStatus, stop: &dyn Fn(usize, f64, f64) -> bool) {
        let r = run.r;
        if run.td_c {
            // 手間 = LP の反復 x (今の行の数 / 比べの始めの行の数) / 根の LP の反復 + 1 ラウンドに 0.05 (分離の分)
            let w = (self.lp.total_iterations() - run.it_r0) as f64 * (self.lp.num_rows() as f64 / run.m0.max(1) as f64) / run.root_it + 0.05;
            run.w_side += w;
            self.sep.tls.probe_work.1 += w;
        }
        if st != LpStatus::Optimal {
            run.done = true;
            return;
        }
        run.gain = self.lp.objective() - run.obj0;
        if env_str!("ENOMOTO_MIP_DEBUG_CUTSEL_PROBE").is_some() {
            eprintln!("MIP: CUTSEL_PROBE_DIAG: pool {} round {r}: after LP obj {:.6e} gain {:.4e} iters {}", run.pool, self.lp.objective(), run.gain, self.lp.total_iterations() - run.it_r0);
        }
        let el = if run.td_c { run.w_side } else if run.tk_c { (probe_clock() - run.tk0) * 1e-9 } else { run.t0.elapsed().as_secs_f64() };
        run.hist.push((run.gain, el));
        run.nadd_hist.push(run.nadd);
        if r == 0 {
            let tk_b = crate::ticks::raw();
            run.tk_round0 = std::array::from_fn(|q| tk_b[q].wrapping_sub(run.tk_a[q]));
        }
        if stop(r, run.gain, el) {
            run.done = true;
            return;
        }
        if self.lp.objective() <= run.before + 1e-9 * run.before.abs().max(1.0) && r > 0 && !self.sep.tls.probe_no_flat_stop {
            run.done = true;
            return;
        }
        run.r += 1;
        run.done = run.r >= run.k;
    }

    /// 比べの終わり: (`keep` なら) 終わりの状態を取り、足した行を外して LP と分離器の状態を始めのものに戻す
    fn probe_finish(&mut self, run: ProbeRun<L::State>) -> (Vec<(f64, f64)>, usize, Option<ProbeEnd<L::State>>) {
        let ProbeRun { pool, k, keep, t0, st0, m0, keep_sel, keep_rng, keep_tab, keep_face, keep_iters, keep_all, hist, nadd_hist, nadd, mut all_rows, tk_round0, .. } = run;
        let end = keep.then(|| ProbeEnd {
            rows: std::mem::take(&mut all_rows),
            lp: self.lp.save_state(),
            rng: self.rng,
            tab: (self.sep.tab_memo.clone(), self.sep.tab_memo_mode, self.sstat.tab_memo_stats, self.sstat.tab_calls, self.sstat.tab_tries),
            face: (self.sstat.face_secs, self.sstat.face_used, self.sep.face_off_loop, self.sstat.sep_par_cpu, self.sep.last_cut_lp_secs),
            sel: (self.sep.cutsel_best, self.sep.cutsel_factor),
            iters: self.lp.total_iterations(),
            rounds: hist.len(),
            tk0: tk_round0,
            nfrac: self.fractional(&self.lp.col_values()).len(),
            all: self.probe_all_save(),
        });
        let mut remove = vec![false; self.lp.num_rows()];
        for rr in remove.iter_mut().skip(m0) {
            *rr = true;
        }
        let t_rounds = t0.elapsed().as_secs_f64();
        self.lp.delete_rows(&remove);
        self.lp.restore_state(&st0);
        // 診断 `ENOMOTO_MIP_DEBUG_CUTSEL_PROBE` (treeclose 9.64 節): 比べの 1 回の壁時計の内訳 (ラウンド、行を消して状態を戻す所)
        if env_str!("ENOMOTO_MIP_DEBUG_CUTSEL_PROBE").is_some() {
            eprintln!("MIP: CUTSEL_PROBE_DIAG: pool {pool} k {k}: rounds {} in {t_rounds:.2}s (last el {:.2}), restore {:.2}s", hist.len(), hist.last().map_or(0.0, |h| h.1), t0.elapsed().as_secs_f64() - t_rounds);
        }
        (self.sep.cutsel_best, self.sep.cutsel_factor) = keep_sel;
        self.rng = keep_rng;
        (self.sep.tab_memo, self.sep.tab_memo_mode, self.sstat.tab_memo_stats, self.sstat.tab_calls, self.sstat.tab_tries) = keep_tab;
        (self.sstat.face_secs, self.sstat.face_used, self.sep.face_off_loop, self.sstat.sep_par_cpu, self.sep.last_cut_lp_secs) = keep_face;
        self.lp.set_total_iterations(keep_iters);
        self.probe_all_load(keep_all);
        self.sep.tls.probe_nadd_hist[pool as usize] = nadd_hist;
        (hist, nadd, end)
    }

    /// `ENOMOTO_MIP_CUTSEL_PROBE_KEEP`: 比べの勝った側の終わりの状態に戻す (足した行を LP に入れ直し、LP・分離器の状態をその時のものにする)。
    /// 行は普通のカットと同じく LP の行の記録 ([`Self::add_cut_rows`]) とプールに入れる
    fn probe_restore(&mut self, e: ProbeEnd<L::State>) {
        if !e.rows.is_empty() {
            for (c, _, r) in &e.rows {
                self.add_to_pool(c, *r);
            }
            self.add_cut_rows(&e.rows);
        }
        self.lp.restore_state(&e.lp);
        self.rng = e.rng;
        (self.sep.tab_memo, self.sep.tab_memo_mode, self.sstat.tab_memo_stats, self.sstat.tab_calls, self.sstat.tab_tries) = e.tab;
        (self.sstat.face_secs, self.sstat.face_used, self.sep.face_off_loop, self.sstat.sep_par_cpu, self.sep.last_cut_lp_secs) = e.face;
        (self.sep.cutsel_best, self.sep.cutsel_factor) = e.sel;
        self.lp.set_total_iterations(e.iters);
        self.probe_all_load(e.all);
    }

    /// `ENOMOTO_MIP_CUTSEL_PROBE_SEPW`: カットの選びの比べが、始めからの手間の時計で時間の予算を越えたか
    fn probe_tk_over(&self) -> bool {
        let (t0, b) = self.sep.tls.probe_tk;
        b.is_finite() && probe_clock() - t0 >= b
    }

    /// 試作 `ENOMOTO_MIP_CUTSEL_PROBE_ALLBACK` ([`probe_allback`]): 分離の状態の全部を写す (切なら `None`)
    fn probe_all_save(&self) -> Option<(Box<SepState>, Option<Box<SepStats>>)> {
        let (s, t) = probe_allback();
        s.then(|| (Box::new(self.sep.clone()), t.then(|| Box::new(self.sstat.clone()))))
    }

    /// [`Self::probe_all_save`] で写したものに戻す (上で個別に戻したものも、写した時の値で上書きされる)
    fn probe_all_load(&mut self, all: Option<(Box<SepState>, Option<Box<SepStats>>)>) {
        if let Some((sep, st)) = all {
            // 段 2d-2 で移した `tls` は (thread_local だったときと同じく) 戻さない
            let tls = std::mem::take(&mut self.sep.tls);
            self.sep = *sep;
            self.sep.tls = tls;
            if let Some(st) = st {
                self.sstat = *st;
            }
        }
    }

    /// `ENOMOTO_MIP_CUTSEL_PROBE` (既定 `rate`、`0` で外す。計測 23 で既定化) で、根の 1 ラウンド目の比べで POOL の選び方が選ばれたか
    /// (外側の求解の中だけ。背景のカットの求解と再スタートの後の根も同じ選択に従う)。
    pub(super) fn probe_pool_on(&self) -> bool {
        !self.params.submip && env_def!("ENOMOTO_MIP_CUTSEL_PROBE", "rate").is_some() && CUT_PROBE_CHOICE.get().unwrap_or(0) == 2
    }

    /// `ENOMOTO_MIP_CUTSEL_HIGHS_GUARD` のもとで固定費用のネットワーク型か: そこでは根のカットのプールの選び直しの部品
    /// (`ENOMOTO_MIP_ROOT_CUT_HIGHS`・`ENOMOTO_MIP_CUTSEL_HIGHS`・`ENOMOTO_MIP_CUTSEL_HIGHS_POOL`・`ENOMOTO_T_MIP_ROOT_CUT_AGE`) を使わない
    /// (mc11: 根の下界 11684 -> 11500〜11644)
    pub(super) fn cutsel_guard_fc(&self) -> bool {
        self.smat.fc_network && !self.params.submip && (env_str!("ENOMOTO_MIP_CUTSEL_HIGHS_GUARD").is_some() || env_def!("ENOMOTO_MIP_CUTSEL_PROBE", "rate").is_some())
    }

    /// 試作 `ENOMOTO_MIP_CUTSEL_HSCORE` ([`cutsel_hscore`]) で、根のカットの選び方を HiGHS の採点 ([`Self::select_cuts_highs`]) にするか。外側の求解だけ。
    /// 選び方の試し (`ENOMOTO_MIP_CUTSEL_PROBE`) が決めていない (根の LP が重くて飛ばした、`CUT_PROBE_CHOICE` が 0) か、固定費用のネットワーク型の
    /// ガード ([`Self::cutsel_guard_fc`]) にかかったとき
    fn cutsel_hscore_force(&self) -> bool {
        !self.params.submip && cutsel_hscore() && (self.cutsel_guard_fc() || CUT_PROBE_CHOICE.get().unwrap_or(0) == 0)
    }

    pub(super) fn root_cut_highs(&self) -> bool {
        // `ENOMOTO_MIP_CUTSEL_HIGHS_GUARD` なら固定費用のネットワーク型では使わない (mc11: 1 ラウンド 1000 本で根のループが 1.2 -> 13 秒)
        (env_str!("ENOMOTO_MIP_ROOT_CUT_HIGHS").is_some() || self.probe_pool_on()) && !self.params.submip && !self.cutsel_guard_fc()
    }

    /// `ENOMOTO_MIP_CUTSEL_PROBE_ALT=<文字>` (既定 `NS`。計測 23 で既定化): `ENOMOTO_MIP_CUTSEL_PROBE` の 2 つ目の選び方 (POOL 一式) のうち、
    /// 文字で挙げた部品だけを使う (挙げない部品は既定のまま)。`ENOMOTO_MIP_CUTSEL_PROBE_ALT=0` なら全部 (今までの POOL 一式)。
    /// S: HiGHS の点数での選択 (平行度 0.1、[`Self::select_cuts_highs`]) / N: 1 ラウンド 1000 本 / P: プールで違反しているカットを候補に戻す /
    /// G: 効かないラウンドが 10 続いたカットだけ外す / T: 時間の上限をループの始めから数え、最低 10 ラウンド / L: 上限で止まった LP を解き続ける /
    /// F: 1 回の LP の時間の上限を全体の 10% 以上 / W: 1 ラウンドの上限を広げる規則を使わない
    pub(super) fn pool_part(&self, c: char) -> bool {
        self.probe_pool_on() && env_def!("ENOMOTO_MIP_CUTSEL_PROBE_ALT", "NS").is_none_or(|v| v.contains(c))
    }

    /// [`Self::root_cut_highs`] の部品ごとの形 (`ENOMOTO_MIP_ROOT_CUT_HIGHS` なら全部、`ENOMOTO_MIP_CUTSEL_PROBE` で POOL を選んだら [`Self::pool_part`])
    fn rch_part(&self, c: char) -> bool {
        (env_str!("ENOMOTO_MIP_ROOT_CUT_HIGHS").is_some() || self.pool_part(c)) && !self.params.submip && !self.cutsel_guard_fc()
    }

    /// 根のカットのループの 1 回の LP の時間の上限 (全体に対する割合)。
    fn cut_lp_time_frac(&self) -> f64 {
        let f = self.cut_lp_time_frac_base();
        if self.rch_part('F') { f.max(tunable!("ENOMOTO_T_MIP_ROOT_CUT_HIGHS_LP_TIME_FRAC", 0.1, f64)) } else { f }
    }

    fn cut_lp_time_frac_base(&self) -> f64 {
        if self.cut_agg_has('l') {
            let f = tunable!("ENOMOTO_T_MIP_CUT_LP_TIME_FRAC", 0.02, f64);
            f.max(tunable!("ENOMOTO_T_MIP_CUT_AGG_LP_TIME_FRAC", 0.05, f64))
        } else {
            tunable!("ENOMOTO_T_MIP_CUT_LP_TIME_FRAC", 0.02, f64)
        }
    }

    /// 根のカットのループ。試作 `ENOMOTO_MIP_PSPLIT_AT` ([`super::psplit::at`]) では、大 M の離接のカットの段をループの前・後に挟む
    /// (段の周と手間は、ループの停滞の数えにも時間の上限にも入らない)
    pub(super) fn root_cut_loop(&mut self, root_iters: u64) -> bool {
        let (f, e) = (super::psplit::at('f'), super::psplit::at('e'));
        let outer = !self.params.submip && self.snap.is_none() && self.sep.cut_cont.is_none() && !CLIQUE_FB_SECOND.with(|c| c.get());
        // 診断 `ENOMOTO_MIP_DIAG_MIR2=a` ([`mir2sep`]): 根の LP の直後で測って終える
        if outer && env_str!("ENOMOTO_MIP_DIAG_MIR2") == Some("a") {
            self.mir2_run("a");
        }
        // 試作 `ENOMOTO_MIP_BALCUT` の `f` ([`super::balcut`]): ループの前に、つり合いの行のカットだけの段
        if outer && super::balcut::has('f') && !super::formstage::at('f') && super::balcut::applies(self.p) {
            self.sep.bal_only = true;
            let r = self.form_stage("balcut");
            self.sep.bal_only = false;
            if r.is_none() {
                return false;
            }
        }
        // 試作 `ENOMOTO_MIP_CAPAGG` の `f` ([`Self::cap_aggregation`]): ループの前に、この集約だけの段 (1 回の本数の枠なし)
        if outer && capagg('f') && !super::formstage::at('f') {
            self.sep.cap_only = true;
            let r = self.form_stage("capagg");
            self.sep.cap_only = false;
            if r.is_none() {
                return false;
            }
        }
        // 試作 `ENOMOTO_MIP_FORMUP` の足すだけの手 ([`super::formup`])
        let soft = outer && super::formup::soft_on();
        if soft && !super::formup::has('2') {
            if self.formup_front().is_none() {
                return false;
            }
        } else if soft && !super::formstage::log() {
            // 札 `2`: カットのループの後の LP でも破れる行だけを足し、下界が伸びたらループをもう一度回す
            let ok = self.root_cut_loop_plain(root_iters);
            if !ok || self.early_restart || self.time_up() {
                return ok;
            }
            return match self.formup_front() {
                None => false,
                Some(0) => true,
                Some(_) => self.time_up() || self.root_cut_loop_plain(root_iters),
            };
        }
        if outer && super::formstage::log() {
            return self.root_cut_loop_form(root_iters);
        }
        if !outer || !super::psplit::on() || !(f || e) {
            let ok = if outer { self.root_cut_loop_capagg(root_iters) } else { self.root_cut_loop_plain(root_iters) };
            if outer && self.params.verbose && env_str!("ENOMOTO_MIP_PSPLIT_AT").is_some() {
                eprintln!("MIP: PSPLIT_AT: root cuts end, obj {:.10e}, work {:.4e}", self.lp.objective() + self.p.offset, crate::ticks::total());
            }
            return ok;
        }
        self.psplit_init();
        if self.lp.num_rows() == self.p.m {
            let b = self.lp.basis();
            let st = self.smat.psplit.as_mut().unwrap();
            (st.root, st.base) = (Some(b), crate::ticks::total());
        }
        let mut ok = (!f || self.psplit_stage("before").is_some()) && self.root_cut_loop_plain(root_iters);
        if ok && e && !self.early_restart && !self.time_up() {
            let g = self.psplit_stage("after");
            ok = g.is_some();
            if g == Some(true) && !self.time_up() {
                ok = self.root_cut_loop_plain(root_iters);
            }
        }
        if self.params.verbose {
            eprintln!("MIP: PSPLIT_AT: root cuts end, obj {:.10e}, work {:.4e}", self.lp.objective() + self.p.offset, crate::ticks::total());
        }
        ok
    }

    /// [`super::psplit::whole_cuts`] の手間の予算の 1 つ: 根のカットの時間の上限 ([`Self::root_cut_loop_inner`] の `cut_frac`) と同じ量を手間で
    fn psplit_cap(&self) -> f64 {
        tunable!("ENOMOTO_T_MIP_CUT_TIME_FRAC", 0.1, f64) * self.params.frac_tl() * 1e9
    }

    /// 根のカットのループ。試作 `ENOMOTO_MIP_CAPAGG` の `a` ([`Self::cap_aggregation`]、既定では使わない) なら、ループが止まった後の LP に集約の段を足し、
    /// 下界が伸びたらループに戻る。戻った周の 伸び ÷ 手間 が前の周より悪ければ終わり ([`Self::root_cut_loop_form`] の `e` と同じ規則)。
    /// 前に置く `f` は、段の後のループが早く止まって下がることがある (bienst2 の根の終わり 36 → 16)
    fn root_cut_loop_capagg(&mut self, root_iters: u64) -> bool {
        let (o0, k0) = (self.lp.objective(), crate::ticks::total());
        let mut ok = self.root_cut_loop_plain(root_iters);
        // 比べ用: 計測の札 `FORMSTAGE` が立っているときの `FORMUP` の `2` (手 `g` などをループの後に) も、同じ場所・同じ戻り方で回す
        let soft2 = super::formstage::log() && super::formup::soft_on() && super::formup::has('2');
        if !capagg('a') && !soft2 {
            return ok;
        }
        let rate = |s: &Self, o: f64, k: f64| (s.lp.objective() - o) / (crate::ticks::total() - k).max(1.0);
        let mut last = rate(self, o0, k0);
        while ok && !self.early_restart && !self.time_up() && !self.root_gap_closed() {
            let (o, k) = (self.lp.objective(), crate::ticks::total());
            let g = if soft2 {
                self.formup_front().map(|k| k > 0)
            } else {
                self.sep.cap_only = true;
                let g = self.form_stage("capagg after");
                self.sep.cap_only = false;
                g
            };
            ok = g.is_some();
            if g != Some(true) || self.time_up() {
                break;
            }
            self.sep.form_back = true;
            ok = self.root_cut_loop_plain(root_iters);
            self.sep.form_back = false;
            let r = rate(self, o, k);
            if r < last {
                break;
            }
            last = r;
        }
        if capagg('d') && ok {
            ok = self.capagg_thin();
        }
        if let Some(f) = env_str!("ENOMOTO_MIP_CAPAGG_DUMP").filter(|_| ok && !self.params.submip && self.params.restarts == 0) {
            self.capagg_dump(f);
        }
        ok
    }

    /// 集約の段が足した行のうち、今の LP にあるものの行番号
    fn capagg_rows(&self) -> Vec<usize> {
        let m = self.p.m;
        (m..self.lp.num_rows()).filter(|&i| self.sep.cap_ids.contains(&self.cut_ids[i - m])).collect()
    }

    /// 札 `d`: 集約の段が足した行のうち、根の終わりの LP で双対値が 0 のものを LP から外す。残る行の双対解はそのまま使えるので、下界は変わらない。
    /// 外した行はカットのプールにあり、木で破れれば戻る。返り値は LP を解き直せたか
    fn capagg_thin(&mut self) -> bool {
        let rows = self.capagg_rows();
        let y = self.lp.row_duals();
        let mut remove = vec![false; self.lp.num_rows()];
        let mut n = 0;
        for &i in rows.iter().filter(|&&i| y[i] == 0.0) {
            remove[i] = true;
            n += 1;
        }
        if n == 0 {
            return true;
        }
        let (o, it) = (self.lp.objective(), self.lp.total_iterations());
        self.delete_lp_rows(&remove);
        let ok = self.lp.solve(&SolveLimits { deadline: self.deadline, ..Default::default() }) == LpStatus::Optimal;
        if self.params.verbose {
            eprintln!("MIP: CAPAGG d: {n} of {} rows have zero duals and leave the LP, obj {o:.10e} -> {:.10e}, LP iters {}", rows.len(), self.lp.objective(), self.lp.total_iterations() - it);
        }
        ok
    }

    /// 診断 `ENOMOTO_MIP_CAPAGG_DUMP=<頭>` (既定は切): 根の LP の問題を `<頭>.mps` に、集約の段が足した行のうち根の終わりの LP に残っているものを
    /// `<頭>.rows` に書く (1 行 1 本、`右辺 列:係数 …`、Σ 係数·x ≤ 右辺)。行を足す場所 (カットとして・問題の行として) の比べ用
    fn capagg_dump(&self, f: &str) {
        use std::fmt::Write as _;
        let rows = self.capagg_rows();
        let mut t = String::new();
        for &i in &rows {
            let _ = write!(t, "{:e}", self.lp.row_bounds(i).1);
            for (j, a) in self.lp.row(i) {
                let _ = write!(t, " {j}:{a:e}");
            }
            t.push('\n');
        }
        super::dump_mps(self.p, &format!("{f}.mps"));
        let w = std::fs::write(format!("{f}.rows"), t);
        eprintln!("CAPAGG dump: {} rows, written {}", rows.len(), w.is_ok());
    }

    /// 試作 `ENOMOTO_MIP_FORMSTAGE` ([`super::formstage`]): 前の段 → ループ → (後の段が伸びたら) ループ …
    fn root_cut_loop_form(&mut self, root_iters: u64) -> bool {
        let (f, e) = (super::formstage::at('f'), super::formstage::at('e'));
        if super::rowdeg::on() {
            super::rowdeg::reset();
        }
        let mark = |s: &Self, what: &str| {
            if s.params.verbose {
                eprintln!(
                    "MIP: FORMSTAGE {what}: restarts {}, obj {:.10e}, work {:.4e}, LP iters {}, cut rows {} ({:.2}s)",
                    s.params.restarts, s.lp.objective() + s.p.offset, crate::ticks::total(), s.lp.total_iterations(), s.lp.num_rows() - s.p.m, s.start.elapsed().as_secs_f64()
                );
            }
        };
        mark(self, "root cuts begin");
        // 1 周の伸び ÷ 手間
        let (o0, k0) = (self.lp.objective(), crate::ticks::total());
        let rate = |s: &Self, o: f64, k: f64| (s.lp.objective() - o) / (crate::ticks::total() - k).max(1.0);
        let mut ok = (!f || self.form_stage("before").is_some()) && self.root_cut_loop_capagg(root_iters);
        mark(self, "loop end");
        let mut last = rate(self, o0, k0);
        while ok && e && !self.early_restart && !self.time_up() && !self.root_gap_closed() {
            let (o, k) = (self.lp.objective(), crate::ticks::total());
            let g = self.form_stage("after");
            ok = g.is_some();
            if g != Some(true) || self.time_up() {
                break;
            }
            self.sep.form_back = true;
            ok = self.root_cut_loop_plain(root_iters);
            self.sep.form_back = false;
            let r = rate(self, o, k);
            if self.params.verbose {
                eprintln!("MIP: FORMSTAGE back: obj {:.10e} -> {:.10e}, rate {r:.3e} vs the cycle before {last:.3e}", o + self.p.offset, self.lp.objective() + self.p.offset);
            }
            if r < last {
                break;
            }
            last = r;
        }
        mark(self, "root cuts end");
        ok
    }

    /// [`Self::root_cut_loop_form`] の段。返り値は下界が停滞の判定を越えて伸びたか (足した行を外した LP も解けなければ `None`)
    fn form_stage(&mut self, name: &str) -> Option<bool> {
        let p = self.p;
        if clique_sig_mode() && self.smat.clique_auto.is_none() {
            self.clique_sig_init();
        }
        let gained = |a: f64, b: f64| (b - a) / stall_scale(b, a, p.offset, false) > 1e-4;
        let (o0, k0, i0) = (self.lp.objective(), crate::ticks::total(), self.lp.total_iterations());
        let (mut so, mut sk) = (o0, k0);
        let (mut rounds, mut segs) = (0usize, 0usize);
        let mut fam = [0usize; sepprof::NSRC];
        let mut why = "time";
        while !self.time_up() {
            let x = self.lp.col_values();
            self.sep.form_only = true;
            let cands = self.separate(&x, false);
            self.sep.form_only = false;
            // 選び方はループの既定の選びと同じ (必ず入れる印のものは通さない)。本数の枠は置かない
            let (mut chosen, rest): (Vec<Candidate>, Vec<Candidate>) = cands.into_iter().partition(|c| c.forced);
            // [`Self::cap_aggregation`] の段は、平行なものだけ除いて全部足す (効かなければ `remove_inactive_cuts` で外れる)。点数の割合で切ると
            // nexp-150-20-8-5 で 348 本中 65 本しか入らず、60 秒で終わらなかった
            chosen.extend(if self.sep.cap_only { select_cuts_hybrid_with(rest, usize::MAX, p, 0.0, 0.9) } else { select_cuts(rest, usize::MAX, p) });
            if chosen.is_empty() {
                why = "no cuts";
                break;
            }
            if env_def!("ENOMOTO_MIP_CUT_CLIQUE_EXTEND", "1").is_some() {
                self.extend_clique_cuts(&mut chosen, &x, rounds);
            }
            for c in &chosen {
                fam[(c.src % sepprof::SRC_FACE) as usize] += 1;
            }
            if super::rowdeg::on() {
                super::rowdeg::note_added(self.next_cut_id, &chosen.iter().map(|c| super::ibyld::family(c.src)).collect::<Vec<_>>());
            }
            let rows: Vec<_> = chosen.into_iter().map(|c| (c.coefs.to_vec(), f64::NEG_INFINITY, c.rhs)).collect();
            for (c, _, r) in &rows {
                self.add_to_pool(c, *r);
            }
            let o_last = self.lp.objective();
            let m = self.lp.num_rows();
            let st0 = self.lp.save_state();
            let id0 = self.next_cut_id;
            self.add_cut_rows(&rows);
            if self.sep.cap_only && (capagg('d') || env_str!("ENOMOTO_MIP_CAPAGG_DUMP").is_some()) {
                self.sep.cap_ids.extend(id0..self.next_cut_id);
            }
            rounds += 1;
            // 1 回の LP は、そこまでの求解の手間まで
            // ([`Self::cap_aggregation`] の段だけは、双対単体法の途中の目的が伸びている間は続ける。cost266-UUE が 4 回で止まっていた)
            let (mut last, klp) = (o_last, crate::ticks::total());
            let st = loop {
                let guard = crate::ticks::budget_guard(crate::ticks::total() - self.ticks0);
                let st = self.lp.solve(&SolveLimits { deadline: self.deadline, ..Default::default() });
                drop(guard);
                let z = self.lp.objective();
                if st == LpStatus::Optimal || !self.sep.cap_only || self.time_up() || !gained(last, z) {
                    break st;
                }
                last = z;
            };
            self.sep.cap_lp = crate::ticks::total() - klp;
            if st != LpStatus::Optimal {
                let remove: Vec<bool> = (0..self.lp.num_rows()).map(|i| i >= m).collect();
                self.delete_lp_rows(&remove);
                self.lp.restore_state(&st0);
                if self.lp.solve(&SolveLimits { deadline: self.deadline, ..Default::default() }) != LpStatus::Optimal {
                    return None;
                }
                why = "LP cap";
                break;
            }
            self.remove_inactive_cuts();
            let (o, k) = (self.lp.objective(), crate::ticks::total());
            if self.sep.cap_only && env_str!("ENOMOTO_MIP_CAPAGG_LOG").is_some() {
                for (c, _, r) in rows.iter().filter(|_| env_str!("ENOMOTO_MIP_CAPAGG_LOG") == Some("2")).take(6) {
                    let v: Vec<String> = c.iter().map(|&(j, a)| format!("{a:.3}{}*{j}[{:.3}]", if p.is_int[j] { "" } else { "c" }, x[j])).collect();
                    eprintln!("CAPAGG row <= {r:.4}: {}", v.join(" "));
                }
                eprintln!("CAPAGG round {rounds}: {} rows added, {} kept, obj {:.8e}, LP iters {}, work {:.3e} ({:.2}s)", rows.len(), self.lp.num_rows() - p.m, o + p.offset, self.lp.total_iterations() - i0, k - k0, self.start.elapsed().as_secs_f64());
            }
            if k - sk >= self.root_lp_ticks {
                segs += 1;
                if !gained(so, o) {
                    why = "no gain";
                    break;
                }
                // 札 `m`: この 1 口の 伸び ÷ 手間 が、段の伸び ÷ (段の手間 + 段までの求解の手間) を下回ったら終わり。段までの手間は段を何回続けても
                // 1 度だけ払うので、平均がこれより下がる手前が一番割のよい止め時 (限界の割合 = 平均の割合)
                if self.sep.cap_only && capagg('m') && (o - so) * (k - self.ticks0) < (o - o0) * (k - sk) {
                    why = "below average";
                    break;
                }
                (so, sk) = (o, k);
            }
        }
        // 効いていない行を外した後の LP (反復 0 のはず)
        if rounds > 0 && self.lp.solve(&SolveLimits { deadline: self.deadline, ..Default::default() }) != LpStatus::Optimal {
            return None;
        }
        let o1 = self.lp.objective();
        if rounds > 0 {
            super::record_root_bound(o1 + p.offset);
            // 段の LP の値も問題全体の下界 (ループの中の回と同じ扱い)。入れないと、戻ったループが 1 本も足さないとき、根で止める計測
            // (`FORMSTAGE=x`) の下界が段の前のままになる (neos22)
            self.root_cut_lb = self.root_cut_lb.max(o1 + p.offset);
            self.sumcut_note(self.root_cut_lb);
            self.note_root_proven(o1 + p.offset);
        }
        if self.params.verbose {
            let fams: Vec<String> = fam.iter().enumerate().filter(|f| *f.1 > 0).map(|(i, n)| format!("{} {n}", sepprof::SRC_NAMES[i])).collect();
            eprintln!(
                "MIP: FORMSTAGE stage {name}: restarts {}, {rounds} rounds, {segs} portions, stop ({why}), added [{}], obj {:.10e} -> {:.10e}, work {:.3e} (root LP {:.3e}), LP iters {}, cut rows {} ({:.2}s)",
                self.params.restarts, fams.join(", "), o0 + p.offset, o1 + p.offset, crate::ticks::total() - k0, self.root_lp_ticks, self.lp.total_iterations() - i0, self.lp.num_rows() - p.m, self.start.elapsed().as_secs_f64()
            );
        }
        Some(gained(o0, o1))
    }

    /// 試作 `ENOMOTO_MIP_FORMUP` の足すだけの手 ([`super::formup::Soft`]): カットのループの前に、LP 解が破る行だけを足して解き直すのを、破れがなくなるまで回す。
    /// 1 回で下界が伸びなければ (停滞の判定はループと同じ相対 1e-4)、その回の行・LP の状態・手間の数えを足す前に戻して終える。
    /// 1 回の LP の手間はそこまでの求解の手間まで。返すのは伸びた回の数 (`None` は LP が最適に戻らなかったとき)
    fn formup_front(&mut self) -> Option<usize> {
        let p = self.p;
        let (t0, tk0, snap0) = (std::time::Instant::now(), crate::ticks::total(), crate::ticks::snap());
        let Some(soft) = super::formup::Soft::new(p, self.root_lp_ticks, self.deadline) else { return Some(0) };
        let det = t0.elapsed().as_secs_f64();
        // 伸びは下界の大きさに対する比で見る (niemur は最適値が 0.0038 なので、1 を下限にした尺度では伸びが見えない)。1e-9 は目的値の計算の誤差
        let gained = |a: f64, b: f64| {
            let m = (a + p.offset).abs().max((b + p.offset).abs());
            b - a > (1e-4 * m).max(1e-9 * m.max(1.0))
        };
        let (o0, i0) = (self.lp.objective(), self.lp.total_iterations());
        let (mut rounds, mut added, mut why) = (0usize, 0usize, "time");
        let mut tkr = tk0;
        while !self.time_up() {
            let x = self.lp.col_values();
            let mut cands: Vec<Candidate> = soft.violated(&x).into_iter().filter_map(|r| conf_candidate(r.c.into_iter().map(|(j, a)| (j, -a)).collect(), -r.b, &x)).collect();
            if soft.select() {
                cands = select_cuts(cands, usize::MAX, p);
            }
            let rows: Vec<(Vec<(usize, f64)>, f64, f64)> = cands
                .into_iter()
                .map(|c| (c.coefs.to_vec(), f64::NEG_INFINITY, c.rhs))
                .collect();
            if rows.is_empty() {
                why = "no violated row";
                break;
            }
            let (m, st0, snap, o) = (self.lp.num_rows(), self.lp.clone(), crate::ticks::snap(), self.lp.objective());
            self.add_cut_rows(&rows);
            // ここまでの仕事と同じ手間ずつ解き、終わらなくても (双対単体法の途中の) 目的が伸びている間は続ける
            let mut last = o;
            let st = loop {
                let guard = crate::ticks::budget_guard(crate::ticks::total() - self.ticks0);
                let st = self.lp.solve(&SolveLimits { deadline: self.deadline, ..Default::default() });
                drop(guard);
                let z = self.lp.objective();
                if self.params.verbose {
                    eprintln!("MIP: FORMUP front LP: {} rows added, {st:?}, obj {:.10e} -> {:.10e} ({:.3}s)", rows.len(), last + p.offset, z + p.offset, t0.elapsed().as_secs_f64());
                }
                if st == LpStatus::Optimal || self.time_up() || !gained(last, z) {
                    break st;
                }
                last = z;
            };
            if st != LpStatus::Optimal || !gained(o, self.lp.objective()) {
                why = if st != LpStatus::Optimal { "LP cap" } else { "no gain" };
                let remove: Vec<bool> = (0..self.lp.num_rows()).map(|i| i >= m).collect();
                self.delete_lp_rows(&remove);
                self.lp = st0;
                crate::ticks::restore(&snap);
                if why == "no gain" && soft.deepen() {
                    continue;
                }
                break;
            }
            for (c, _, r) in &rows {
                self.add_to_pool(c, *r);
            }
            rounds += 1;
            added += rows.len();
            // この段の手間がほかの仕事の手間を越えたら、この回の「伸び ÷ 手間」が段の初めからの平均以上の間だけ続ける
            let (z, now) = (self.lp.objective(), crate::ticks::total());
            if soft.select() && now - tk0 > tk0 - self.ticks0 && (z - o) * (now - tk0) < (z - o0) * (now - tkr) {
                why = "slow";
                break;
            }
            tkr = now;
        }
        if rounds > 0 {
            super::record_root_bound(self.lp.objective() + p.offset);
            // [`Self::form_stage`] と同じ: 足した行の LP の値も問題全体の下界
            self.root_cut_lb = self.root_cut_lb.max(self.lp.objective() + p.offset);
            self.sumcut_note(self.root_cut_lb);
            self.note_root_proven(self.root_cut_lb);
        } else {
            // 何も足さなければ、探した手間の数えも戻す (道筋を変えない)
            crate::ticks::restore(&snap0);
        }
        if self.params.verbose {
            eprintln!(
                "MIP: FORMUP front: restarts {}, {rounds} rounds, {added} rows, stop ({why}), obj {:.10e} -> {:.10e}, work {:.3e} (root LP {:.3e}), LP iters {}, detect {det:.4}s, total {:.4}s",
                self.params.restarts, o0 + p.offset, self.lp.objective() + p.offset, crate::ticks::total() - tk0, self.root_lp_ticks, self.lp.total_iterations() - i0, t0.elapsed().as_secs_f64()
            );
        }
        Some(rounds)
    }

    fn psplit_init(&mut self) {
        if self.smat.psplit.is_none() {
            let t0 = std::time::Instant::now();
            let st = super::psplit::detect(self.p);
            if self.params.verbose {
                eprintln!("MIP: PSPLIT: {} disjunctions ({:.3}s)", st.ds.len(), t0.elapsed().as_secs_f64());
            }
            self.smat.psplit = Some(st);
        }
    }

    /// 試作 `ENOMOTO_MIP_PSPLIT_TREE` ([`super::psplit::tree_every`]): 節の LP 解 `x` の所で、大域で正しい離接のカットを足す。足したら真 (呼び手が解き直す)。
    /// 足したカットはプールにも入れるので、年齢で外れた後も、破れば戻る
    pub(super) fn psplit_tree(&mut self, x: &[f64], every: Option<u64>) -> bool {
        self.psplit_init();
        let node = self.nodes;
        let st = self.smat.psplit.as_ref().unwrap();
        if st.ds.is_empty() {
            return false;
        }
        if st.tree.node != Some(node) {
            let mut t = std::mem::take(&mut self.smat.psplit.as_mut().unwrap().tree);
            let budget = t.due(every);
            if let Some(budget) = budget {
                t.since = 0;
                t.node = Some(node);
                t.start(|| {
                    let mut q = self.p.clone();
                    let mut rows = q.rows.to_vec();
                    for i in self.p.m..self.lp.num_rows() {
                        let (l, u) = self.lp.row_bounds(i);
                        rows.push(self.lp.row(i));
                        q.row_lo.push(l);
                        q.row_up.push(u);
                    }
                    q.m = rows.len();
                    q.rows = rows.into();
                    q
                });
                let redo = t.redo_root;
                let (l, u): (Vec<f64>, Vec<f64>) = if redo { (self.dom.global_lo.clone(), self.dom.global_up.clone()) } else { (0..self.p.n).map(|j| self.lp.col_bounds(j)).unzip() };
                let st = self.smat.psplit.as_ref().unwrap();
                t.solve(&st.ds, (&l, &u), &self.dom.global_lo, &self.dom.global_up, self.prune_limit() - self.p.offset, budget, redo.then_some((self.p, st.root.as_ref())), self.deadline);
                if redo {
                    // 根のカットは、この節では破れていなくてもプールに入れる (ほかの節で破れれば戻る)
                    for c in t.last().to_vec().into_iter().filter_map(|c| psplit_candidate(c, x)) {
                        let v = c.coefs.to_vec();
                        t.keys.insert(pool_key_of(&v[..], c.rhs));
                        self.add_to_pool(&v, c.rhs);
                    }
                }
                if self.params.verbose {
                    eprintln!("MIP: PSPLIT_TREE tid {} node {node}: {} extended LPs, work {:.3e} of {:.3e}, closed {}, cuts {}, rows added {}, nodes closed by the cuts {}", self.pool_tid, t.stat.0, t.stat.1, crate::ticks::total(), t.stat.2, t.stat.3, t.stat.4, t.won);
                }
            }
            self.smat.psplit.as_mut().unwrap().tree = t;
            if budget.is_none() {
                return false;
            }
        }
        let rows: Vec<_> = self.smat.psplit.as_ref().unwrap().tree.last().iter().filter(|c| c.violated(x)).filter_map(|c| psplit_candidate(c.clone(), x)).map(|c| (c.coefs.to_vec(), f64::NEG_INFINITY, c.rhs)).collect();
        if rows.is_empty() {
            return false;
        }
        for (c, _, r) in &rows {
            self.add_to_pool(c, *r);
        }
        self.add_cut_rows(&rows);
        let t = &mut self.smat.psplit.as_mut().unwrap().tree;
        t.stat.4 += rows.len() as u64;
        t.keys.extend(rows.iter().map(|(c, _, r)| pool_key_of(&c[..], *r)));
        true
    }

    /// 節の LP が閉じたとき、`ENOMOTO_MIP_PSPLIT_TREE` のカットが証明に効いていれば数える ([`super::psplit::Tree::due`])
    pub(super) fn psplit_tree_won(&mut self, st: LpStatus) {
        if self.smat.psplit.as_ref().is_none_or(|s| s.tree.keys.is_empty()) {
            return;
        }
        let y = match st {
            LpStatus::Infeasible => self.lp.farkas_ray(),
            LpStatus::ObjectiveBound => Some(self.lp.row_duals()),
            _ => None,
        };
        let Some(y) = y.filter(|y| y.len() == self.lp.num_rows()) else { return };
        let big = y.iter().fold(0.0f64, |m, v| m.max(v.abs()));
        let t = &mut self.smat.psplit.as_mut().unwrap().tree;
        let hit = (self.p.m..y.len()).any(|i| y[i].abs() > 1e-9 * big && t.keys.contains(&pool_key_of(&self.lp.row(i)[..], self.lp.row_bounds(i).1)));
        t.won += hit as u64;
    }

    /// [`Self::root_cut_loop`] の前・後の段: まだなら拡張の LP からカットを作り、今の点を切るものがなくなるまで足して解き直す。
    /// 返り値は LP の値がループの停滞の判定を越えて上がったか (LP が解けなければ `None`)。同じカットの破れが LP の許容の内側で残っても、値が上がらなければ止める
    fn psplit_stage(&mut self, name: &str) -> Option<bool> {
        let k0 = crate::ticks::total();
        let o0 = self.lp.objective();
        if !self.smat.psplit.as_ref().unwrap().done {
            let (lo, up) = (self.dom.global_lo.clone(), self.dom.global_up.clone());
            let cap = self.psplit_cap();
            let st = self.smat.psplit.as_mut().unwrap();
            let b = st.root.clone();
            super::psplit::whole_cuts(self.p, st, &lo, &up, b.as_ref(), cap, self.deadline, self.params.verbose);
        }
        let k1 = crate::ticks::total();
        let (mut rounds, mut added) = (0, 0);
        let (m0, st0) = (self.lp.num_rows(), self.lp.save_state());
        let mut last = o0;
        loop {
            let x = self.lp.col_values();
            let rows: Vec<_> = self.smat.psplit.as_ref().unwrap().kept.iter().filter(|c| c.violated(&x)).filter_map(|c| psplit_candidate(c.clone(), &x)).map(|c| (c.coefs.to_vec(), f64::NEG_INFINITY, c.rhs)).collect();
            if rows.is_empty() {
                break;
            }
            if super::cutrow::on() {
                super::cutrow::offer(self.p, rows.iter().map(|(c, _, r)| (super::cutrow::PSPLIT, c.clone(), *r)), self.prune_limit() - self.p.offset);
            }
            self.add_cut_rows(&rows);
            (rounds, added) = (rounds + 1, added + rows.len());
            if self.lp.solve(&SolveLimits { deadline: self.deadline, ..Default::default() }) != LpStatus::Optimal {
                return None;
            }
            let o = self.lp.objective();
            if rounds > 1 && o <= last + 1e-9 * last.abs().max(1.0) {
                break;
            }
            last = o;
        }
        let o1 = self.lp.objective();
        // ループの停滞の判定と同じ幅で見る (dcmulti: 相対 3e-6 の伸びでループに戻り、20 周・1.5 秒を使っていた)
        let gained = (o1 - o0) / stall_scale(o1, o0, self.p.offset, false) > 1e-4;
        if rounds > 0 && !gained && name == "after" {
            // 既存のカットで着いた下界を伸ばさないなら、足した行は残さない (pg5_34: 節の LP の反復が 2 倍になり、6 種とも負けた)
            let remove: Vec<bool> = (0..self.lp.num_rows()).map(|i| i >= m0).collect();
            self.delete_lp_rows(&remove);
            self.lp.restore_state(&st0);
            if self.lp.solve(&SolveLimits { deadline: self.deadline, ..Default::default() }) != LpStatus::Optimal {
                return None;
            }
        } else if rounds > 0 {
            super::record_root_bound(o1 + self.p.offset);
        }
        if self.params.verbose {
            eprintln!("MIP: PSPLIT_AT {name}: {rounds} rounds, {added} cuts, obj {:.10e} -> {:.10e}, work {:.3e} for the extended LP + {:.3e}", o0 + self.p.offset, o1 + self.p.offset, k1 - k0, crate::ticks::total() - k1);
        }
        Some(gained)
    }

    /// [`Self::tab_stage`] の分離: 端数の整数列の単体表の行を、行の数の上限も非零の予算もなしで [`generate_cuts`] に渡す。
    /// 行の順・集約・捨て方は [`Self::separate`] の単体表の部分と同じ (1 本のスレッド)。使った手間が `budget` を越えたら止める
    fn tab_stage_cands(&mut self, vars: &CutVars, lp_rows: &[Vec<(usize, f64)>], sglo: &[f64], sgup: &[f64], x: &[f64], budget: f64) -> Vec<Candidate> {
        let (n, mr, t0) = (self.p.n, lp_rows.len(), crate::ticks::total());
        let mut rows: Vec<(usize, f64)> = Vec::new();
        for s in 0..mr {
            let k = self.lp.basic_var(s);
            if k < n && self.smat.cut_int[k] && !self.tubr_no_gomory(k) {
                let f = x[k] - x[k].floor();
                if f > 1e-3 && f < 1.0 - 1e-3 {
                    rows.push((s, f * (1.0 - f) / self.lp.dse_weight(s).max(1e-8)));
                }
            }
        }
        rows.sort_by(|a, b| b.1.total_cmp(&a.1).then(a.0.cmp(&b.0)));
        let mut agg = vec![0.0; n];
        let mut cands: Vec<Candidate> = Vec::new();
        // 候補の非零の合計の安全網 (メモリだけのため。[`Self::separate`] の `tab_memcap` と同じ 1 億)
        let mut mem = 100_000_000i64;
        // 表示用: 重みの幅で捨てた行、作った式、仕上げを通った式
        let mut cnt = [0usize; 3];
        let mut used = 0usize;
        for &(s, _) in &rows {
            if crate::ticks::total() - t0 > budget || mem <= 0 || self.time_up() {
                break;
            }
            used += 1;
            let w = self.lp.basis_inverse_row(s);
            mem -= self.tab_stage_row(&w, vars, &[vars.x], lp_rows, sglo, sgup, x, &mut agg, &mut cands, &mut cnt) as i64;
        }
        let (k1, n1) = (crate::ticks::total(), cands.len());
        // 段 2: 同じ順に、基底の入れ替えで作った行からも作る。段 1 の行とは別に `budget` まで
        let (mut lifted, mut moved, mut piv) = (0usize, 0usize, 0usize);
        if self.sep.tab_lift {
            if let Some(bs) = self.lp.basis_solver() {
                let basis: Vec<usize> = (0..mr).map(|s| self.lp.basic_var(s)).collect();
                let mut lift = super::tabstage::Lift::new(lp_rows, n, vars.lo, vars.up, vars.x, basis, bs);
                for (i, &(s, _)) in rows.iter().enumerate() {
                    if crate::ticks::total() - k1 > budget || mem <= 0 || self.time_up() {
                        break;
                    }
                    lifted += 1;
                    // 残りの手間を残りの行で等しく分ける
                    let at = crate::ticks::total();
                    if let Some((w, zc, np)) = lift.run(s, at + (k1 + budget - at) / (rows.len() - i) as f64) {
                        (moved, piv) = (moved + 1, piv + np);
                        // 境界の側は入れ替えた後の基底解で選ぶ (今の点で選んだものとも比べ、よい方が残る)
                        mem -= self.tab_stage_row(&w, vars, &[&zc, vars.x], lp_rows, sglo, sgup, x, &mut agg, &mut cands, &mut cnt) as i64;
                    }
                }
            }
        }
        for c in &mut cands {
            c.src = sepprof::SRC_TAB;
        }
        if self.params.verbose {
            eprintln!(
                "MIP: TABSTAGE separation: {used} of {} tableau rows, {n1} candidates, work {:.3e} of {budget:.3e}; lift {lifted} rows ({moved} moved, {piv} pivots), {} candidates, work {:.3e}; rejected rows, raw, finished {cnt:?}",
                rows.len(), k1 - t0, cands.len() - n1, crate::ticks::total() - k1
            );
        }
        cands
    }

    /// [`Self::tab_stage_cands`] の 1 行: 重み `w` で LP の行を集約し、両方の向きで [`generate_cuts`] に渡す (境界の側・端数を選ぶ点は `points` のそれぞれ)。
    /// どんな `w` でも式は正しい。返り値は足した候補の非零の数
    #[allow(clippy::too_many_arguments)]
    fn tab_stage_row(&mut self, w: &[f64], vars: &CutVars, points: &[&[f64]], lp_rows: &[Vec<(usize, f64)>], sglo: &[f64], sgup: &[f64], x: &[f64], agg: &mut [f64], cands: &mut Vec<Candidate>, cnt: &mut [usize; 3]) -> usize {
        let (n, mr) = (self.p.n, lp_rows.len());
        let wmax = w.iter().fold(0.0f64, |m, v| m.max(v.abs()));
        let wmin = 1e-9 * wmax;
        // 重みの比が大きすぎる集約は数値的に危ないので使わない
        if wmax == 0.0 || tab_weight_reject(w, mr, wmax, wmin, false) || cut_rows_amplified(&w[..mr], wmin, self.p.m) {
            cnt[0] += 1;
            return 0;
        }
        // 集約: sum_i w_i (a_i x - r_i) = 0
        let (mut touched, mut nz) = (Vec::new(), 0usize);
        let (mut base, mut tiny): (Vec<(usize, f64)>, Vec<(usize, f64)>) = Default::default();
        for (i, &wi) in w[..mr].iter().enumerate().filter(|e| e.1.abs() > wmin) {
            nz += lp_rows[i].len();
            for &(j, a) in &lp_rows[i] {
                if agg[j] == 0.0 {
                    touched.push(j);
                }
                agg[j] += wi * a;
                if agg[j] == 0.0 {
                    agg[j] = 1e-300;
                }
            }
            base.push((n + i, -wi));
        }
        crate::ticks::add(crate::ticks::SEP, (mr + nz) as u64);
        for &j in &touched {
            let v: f64 = std::mem::take(&mut agg[j]);
            if v.abs() > 1e-11 {
                base.push((j, v));
            } else if v.abs() > 1e-300 {
                tiny.push((j, v));
            }
        }
        keep_tiny_terms(&mut base, &mut tiny, n, vars, |g| tab_col_mag(g, w, wmin, lp_rows));
        let neg: Vec<(usize, f64)> = base.iter().map(|&(j, a)| (j, -a)).collect();
        let n1 = cands.len();
        let cn = self.cost_norm_k();
        for b in [&base, &neg] {
            let n0 = cands.len();
            for &pt in points {
                let v = CutVars { lo: vars.lo, up: vars.up, is_int: vars.is_int, x: pt, vb: vars.vb, imp: vars.imp, rc: vars.rc };
                for raw in generate_cuts(&v, b, 0.0, false, false) {
                    cnt[1] += 1;
                    cands.extend(finish_cut(raw, n, lp_rows, &self.smat.cut_int, sglo, sgup, x, self.incumbent.as_ref().map(|(_, v)| v.as_slice())));
                }
            }
            cnt[2] += cands.len() - n0;
            keep_best(cands, n0, self.p, cn);
        }
        share_row_index(&mut cands[n1..]);
        cands[n1..].iter().map(|c| c.coefs.len()).sum()
    }

    /// 試作 `ENOMOTO_MIP_TABSTAGE` ([`super::tabstage`]): 停滞で終わったループの直後の段。`ok` はループの返り値。
    /// 1 ラウンドの中では、分離と LP のそれぞれを持ち分の残りで打ち切る (分離が使い切っても、作ったカットは 1 度試す)。
    /// 段 2 (値 `b`) は段 1 が止まった所から、持ち分を始めの値に戻して続ける (その後は段 1 に戻らない)
    fn tab_stage(&mut self, ok: bool) -> bool {
        let Some(l) = super::tabstage::take() else { return ok };
        if !ok || self.early_restart || self.time_up() || !super::tabstage::stalled(l.why) {
            if self.params.verbose {
                eprintln!("MIP: TABSTAGE: not run (loop stop {}, ok {ok}, early restart {})", l.why, self.early_restart);
            }
            return ok;
        }
        let p = self.p;
        let lim = SolveLimits { deadline: self.deadline, ..Default::default() };
        let (t0, o0, nr0) = (root_cuts_clock(), self.lp.objective(), self.lp.num_rows());
        let rate = (o0 - l.o0).max(0.0) / (t0 - l.t0).max(1.0);
        let share = t0 - l.last;
        let (mut left, mut obj) = (share, o0);
        let (mut rounds, mut added, mut o_light) = (0usize, 0usize, None);
        let mut lift = false;
        let why = loop {
            if self.time_up() {
                break "time";
            }
            if left <= 0.0 {
                if !lift && super::tabstage::heavy() {
                    (lift, left, o_light) = (true, share, Some(obj));
                    continue;
                }
                break "work";
            }
            let k0 = root_cuts_clock();
            let x = self.lp.col_values();
            (self.sep.tab_stage, self.sep.tab_lift) = (Some(left), lift);
            let cands = self.separate(&x, false);
            (self.sep.tab_stage, self.sep.tab_lift) = (None, false);
            // 普段の選び (最良の半分未満・平行なものを捨てる) は通さず、重複だけ除いて全部を LP に試す。効いていないものは後で外す
            let mut seen: crate::fixhash::HashSet<u64> = Default::default();
            let chosen: Vec<Candidate> = cands.into_iter().filter(|c| seen.insert(c.coefs.fingerprint(c.rhs))).collect();
            let chosen = if super::tabstage::parallel() { select_cuts_hybrid_with(chosen, usize::MAX, p, 0.0, tunable!("ENOMOTO_T_CUTSEL_GOODMAXPAR", 0.7, f64)) } else { chosen };
            if chosen.is_empty() {
                if !lift && super::tabstage::heavy() {
                    (lift, left, o_light) = (true, share, Some(obj));
                    continue;
                }
                break "no cuts";
            }
            let rows: Vec<_> = chosen.into_iter().map(|c| (c.coefs.to_vec(), f64::NEG_INFINITY, c.rhs)).collect();
            let (m, st) = (self.lp.num_rows(), self.lp.save_state());
            self.add_cut_rows(&rows);
            let guard = crate::ticks::budget_guard(left);
            let r = self.lp.solve(&lim);
            drop(guard);
            let o = self.lp.objective();
            if r != LpStatus::Optimal || (o - obj) / stall_scale(o, obj, p.offset, false) <= 1e-4 {
                // 伸びなかったラウンドの行は残さず、足す前の LP に戻す
                let remove: Vec<bool> = (0..self.lp.num_rows()).map(|i| i >= m).collect();
                if self.params.verbose {
                    eprintln!("MIP: TABSTAGE round (lift {lift}): {} rows, LP {r:?}, obj {:.10e} -> {:.10e}, work {:.3e} of {left:.3e}: dropped", rows.len(), obj + p.offset, o + p.offset, root_cuts_clock() - k0);
                }
                self.delete_lp_rows(&remove);
                self.lp.restore_state(&st);
                if self.lp.solve(&lim) != LpStatus::Optimal {
                    return false;
                }
                if !lift && super::tabstage::heavy() {
                    (lift, left, o_light) = (true, share, Some(obj));
                    continue;
                }
                break if r == LpStatus::Optimal { "no gain" } else { "LP not optimal" };
            }
            for (c, _, rhs) in &rows {
                self.add_to_pool(c, *rhs);
            }
            self.remove_inactive_cuts();
            rounds += 1;
            added += rows.len();
            left -= root_cuts_clock() - k0;
            left += if rate > 0.0 { (o - obj) / rate } else { share };
            obj = o;
        };
        if rounds > 0 {
            // 効いていない行を外した後の LP (反復 0 のはず)
            if self.lp.solve(&lim) != LpStatus::Optimal {
                return false;
            }
            super::record_root_bound(self.lp.objective() + p.offset);
        }
        if self.params.verbose {
            eprintln!(
                "MIP: TABSTAGE: loop stop {}, restarts {}, {rounds} rounds, stop ({why}), {added} cuts, obj {:.10e} -> {:.10e} -> {:.10e} (loop from {:.10e}), work {:.3e} (loop {:.3e}, share {share:.3e}), cut rows {} -> {}",
                l.why, self.params.restarts, o0 + p.offset, o_light.unwrap_or(obj) + p.offset, self.lp.objective() + p.offset, l.o0 + p.offset, root_cuts_clock() - t0, t0 - l.t0, nr0 - p.m, self.lp.num_rows() - p.m
            );
        }
        true
    }

    fn root_cut_loop_plain(&mut self, root_iters: u64) -> bool {
        // 試作 `ENOMOTO_MIP_SEPALLOC` の `a` ([`super::sepalloc`]): 外側の主の根のループの間だけ配り方の状態を持つ
        let alloc = super::sepalloc::on('a') && !self.params.submip && self.snap.is_none() && self.sep.cut_cont.is_none();
        if !self.params.submip {
            super::sepalloc::mark_loop_start();
        }
        if alloc {
            super::sepalloc::activate(true);
            let ok = self.root_cut_loop_tdd(root_iters);
            self.ibyld_end();
            if self.params.verbose {
                if let Some(m) = super::sepalloc::summary() {
                    eprintln!("{m}");
                }
            }
            super::sepalloc::activate(false);
            return ok;
        }
        // 診断 `ENOMOTO_MIP_DEBUG_ROWDEG` ([`super::rowdeg`]): 行の族の覚えを消す
        if super::rowdeg::on() && !self.params.submip && !super::formstage::log() {
            super::rowdeg::reset();
        }
        // 試作 `ENOMOTO_MIP_TABSTAGE` ([`super::tabstage`]): 外側の主の根のループの後に、単体表の行だけの段を足す
        let tabstage = super::tabstage::on() && !self.params.submip && self.snap.is_none() && self.sep.cut_cont.is_none() && !CLIQUE_FB_SECOND.with(|c| c.get());
        if tabstage {
            super::tabstage::begin(self.lp.objective(), root_cuts_clock());
        }
        let ok = self.root_cut_loop_tdd(root_iters);
        self.ibyld_end();
        let ok = if tabstage { self.tab_stage(ok) } else { ok };
        // 診断 `ENOMOTO_MIP_PATHCMP` ([`pathcmp`]): `b` = ループの終わりの点で 1 回だけ分離して比べる
        if ok && pathcmp::at_end() && !self.params.submip && self.snap.is_none() && self.sep.cut_cont.is_none() && !self.lp.col_values().is_empty() {
            pathcmp::arm();
            let x = self.lp.col_values();
            let _ = self.separate(&x[..self.p.n], false);
        }
        if super::tabstr::on() && !self.params.submip && self.snap.is_none() {
            super::tabstr::end(self.params.restarts as usize);
        }
        ok
    }

    /// 試作 `ENOMOTO_MIP_IBYLD` ([`super::ibyld`]): 根のカットのループの終わり (最後のラウンドの数え・表示)
    fn ibyld_end(&mut self) {
        if !super::ibyld::on() || self.params.submip {
            return;
        }
        self.ibyld_observe();
        if self.params.verbose {
            eprintln!("{}", self.sep.ibyld.summary());
        }
    }

    fn root_cut_loop_tdd(&mut self, root_iters: u64) -> bool {
        // 診断 `ENOMOTO_MIP_TREEDEPTH_DIAG`: 呼び出しごとに前後の LP の値と手間を残す ([`super::treedepth`])
        if self.sstat.tdd.is_none() {
            return self.root_cut_loop_back(root_iters);
        }
        let (o0, tk0) = (self.lp.objective() + self.p.offset, root_cuts_clock());
        let ok = self.root_cut_loop_back(root_iters);
        let o1 = self.lp.objective() + self.p.offset;
        if let Some(t) = self.sstat.tdd.as_mut() {
            t.root_cuts(o0, o1, root_cuts_clock() - tk0, ok);
        }
        ok
    }

    /// 本体の間だけ、分解できた基底の控え ([`crate::simplex::mip_lp::back`]) を持つ
    fn root_cut_loop_back(&mut self, root_iters: u64) -> bool {
        self.lp.set_basis_back(true);
        let ok = self.mtz_front() && self.root_cut_loop_inner(root_iters);
        if let Some(m) = self.sep.tls.genmemo.as_ref().filter(|_| self.params.verbose && !self.params.submip) {
            eprintln!("MIP: GENMEMO: {} of {} single-row aggregations reused as empty, {} bytes", m.stat[1], m.stat[0], m.bytes());
        }
        self.lp.set_basis_back(false);
        ok
    }

    /// `ENOMOTO_MIP_MTZ` の `f`・`F` ([`super::mtz::front`]、analysis/reform_20261229/4_mtz の 3.3): 外側の根で、普通のカットのループの前に
    /// 順番の式からのカットだけを、破れがなくなる (新しいカットが出なくなる) まで回す。途中の行は外さず、終わりに効いていないものを外す。
    /// LP が最適にならなければそのラウンドの行を外して前の状態に戻し、そこで終える。戻しても最適にならないときだけ偽を返す
    fn mtz_front(&mut self) -> bool {
        if !super::mtz::front() || self.params.submip || self.snap.is_some() || self.sep.cut_cont.is_some() {
            return true;
        }
        let (t0, o0, it0) = (std::time::Instant::now(), self.lp.objective(), self.lp.total_iterations());
        let mut seen: crate::fixhash::HashSet<u64> = Default::default();
        let (mut rounds, mut ncut, mut sep, mut why) = (0usize, 0usize, 0.0f64, "no violated cut");
        let mut ok = true;
        while !self.time_up() {
            let x = self.lp.col_values();
            let t = std::time::Instant::now();
            let cands: Vec<Candidate> = super::mtz::separate(self.p, &x, self.params.verbose)
                .into_iter()
                .filter_map(|(c, r)| conf_candidate(c, r, &x))
                .filter(|c| !seen.contains(&c.coefs.fingerprint(c.rhs)))
                .collect();
            let chosen = select_cuts(cands, usize::MAX, self.p);
            sep += t.elapsed().as_secs_f64();
            if chosen.is_empty() {
                break;
            }
            seen.extend(chosen.iter().map(|c| c.coefs.fingerprint(c.rhs)));
            let (n0, saved) = (self.lp.num_rows(), self.lp.save_state());
            let rows: Vec<(Vec<(usize, f64)>, f64, f64)> = chosen.into_iter().map(|c| (c.coefs.to_vec(), f64::NEG_INFINITY, c.rhs)).collect();
            self.add_cut_rows(&rows);
            let st = self.lp.solve(&SolveLimits { deadline: self.deadline, ..Default::default() });
            if st != LpStatus::Optimal {
                why = "LP not optimal";
                let remove: Vec<bool> = (0..self.lp.num_rows()).map(|i| i >= n0).collect();
                self.delete_lp_rows(&remove);
                self.lp.restore_state(&saved);
                ok = self.lp.solve(&SolveLimits { deadline: self.deadline, ..Default::default() }) == LpStatus::Optimal;
                break;
            }
            rounds += 1;
            ncut += rows.len();
        }
        if ok {
            let n = self.lp.num_rows();
            self.remove_inactive_cuts();
            if self.lp.num_rows() < n {
                ok = self.lp.solve(&SolveLimits { deadline: self.deadline, ..Default::default() }) == LpStatus::Optimal;
            }
        }
        if self.params.verbose {
            eprintln!(
                "MIP: MTZ front: {rounds} rounds, {ncut} cuts, obj {:.10e} -> {:.10e}, {} iters, {:.3}s (separation {sep:.3}s), {} rows left; {why}",
                o0 + self.p.offset,
                self.lp.objective() + self.p.offset,
                self.lp.total_iterations() - it0,
                t0.elapsed().as_secs_f64(),
                self.lp.num_rows() - self.p.m
            );
        }
        ok
    }

    fn root_cut_loop_inner(&mut self, root_iters: u64) -> bool {
        let _tk = crate::mip::tkscan::span("root_cuts");
        let p = self.p;
        // 固定費用のネットワーク型か (`root_cut_highs` がループの初めから使うので先に決める。下でも同じ値を入れ直す)
        self.smat.fc_network = !self.params.submip && fixed_charge_network(p);
        // 診断 (analysis/cutmix_20261111.md): 型の割合と 2 択の判定を再スタートごとに出す
        if !self.params.submip && super::cutmix::want_root() {
            super::cutmix::at_root(p, Some(&self.lp.col_values()), self.params.restarts, self.smat.fc_network, fixed_charge_network_for_nodes(p));
        }
        // `ENOMOTO_MIP_CUTSEL_PROBE`: 外側の最初の根では前の求解の選択を消す (0 ラウンド目の比べで決め直す)
        // (試作 `ENOMOTO_MIP_GAP2_PROBE1` では clique の fallback の 2 回目のループで消さない。下の `probe_pending` を参照)
        if !self.params.submip && self.snap.is_none() && self.params.restarts == 0 && self.sep.cut_cont.is_none() && env_def!("ENOMOTO_MIP_CUTSEL_PROBE", "rate").is_some()
            && !self.sep.form_back
            && !(CLIQUE_FB_SECOND.with(|c| c.get()) && env_str!("ENOMOTO_MIP_GAP2_PROBE1").is_some_and(|v| v != "0"))
        {
            CUT_PROBE_CHOICE.update(|_| 0);
        }
        let n = p.n;
        let mut stall = 0;
        let mut intobj_stall = 0usize;
        OBJSTEP_LAST.with(|c| c.set(f64::NEG_INFINITY));
        // 診断 `ENOMOTO_MIP_CUTSTOP_LOG` (振る舞いは変えない、analysis/disj_20261119.md): ループを抜けた理由 (break の直前で入れる)
        #[allow(unused_assignments)]
        let mut cutstop: &'static str = "none";
        // 試作 `ENOMOTO_MIP_CUTMARG` の記録 (前の回りの始めの (下界, 手間, 暫定解) と、それまでの (得の合計, 手間の合計))
        let mut cutmarg = CutMarg::default();
        // 整数値に固定された連続列を整数列と扱って目的値が整数刻みか (`ENOMOTO_MIP_CUT_INTOBJ_STALL` の判定に使う)
        let intobj_step = env_def!("ENOMOTO_MIP_CUT_INTOBJ_STALL", "1").is_some() && p.objective_step_bounds(Some((&self.dom.lo, &self.dom.up))).is_some();
        // 試作 `ENOMOTO_MIP_GAP2_FLAT=k` (既定では使わない。analysis/gap2_rootcost_20261109.md): 目的値が整数刻みでない問題でも、
        // `ENOMOTO_MIP_CUT_INTOBJ_STALL` と同じ「一度上がった後に k ラウンド (既定 3) まったく動かない」で根のカットのループを止める。
        // physiciansched6-2 (連続列 9 本に費用があり整数刻みと判定されない) は 4 ラウンド目で下界が最適値 49324 に届いた後、分数の列の
        // 数が減り続けるので停滞と数えられず、下界が全く動かないまま 11 ラウンド (約 4.8 秒) 回っていた
        let gap2_flat = (!intobj_step && !self.params.submip)
            .then(|| env_str!("ENOMOTO_MIP_GAP2_FLAT").filter(|v| *v != "0").map(|v| v.parse::<usize>().unwrap_or(3).max(1)))
            .flatten();
        let mut prev_obj = self.lp.objective();
        let mut prev_nfrac = self.fractional(&self.lp.col_values()).len();
        // 試作 `ENOMOTO_MIP_STALL_GAIN` の `w` (窓で見る停滞): ラウンドごとの目的値と分数の列の数 (始めの値から)
        let mut gw_obj: Vec<f64> = vec![prev_obj];
        let mut gw_nf: Vec<usize> = vec![prev_nfrac];
        // 試作 `ENOMOTO_MIP_FRACCUT` (analysis/fraccut_20261118): 非整数の度合い Σ min(f, 1−f) と前のラウンドの LP 解
        let fc_mode = fraccut_env().filter(|_| !self.params.submip);
        let mut prev_fsum = frac_sum(&self.fractional(&self.lp.col_values()));
        // 試作 `ENOMOTO_MIP_CUT_STALL_FRAC` ([`sf_stall`]): このループでのこれまでの最小の距離の総和 F (外側の求解だけ。サブ MIP は既定のまま)
        let sf_mode = cut_stall_frac().filter(|_| !self.params.submip);
        let mut sf_min = prev_fsum;
        let mut prev_rows: Vec<(Vec<(usize, f64)>, f64, f64)> = if fc_mode.is_some_and(|v| v.contains('d')) {
            (self.p.m..self.lp.num_rows()).map(|i| { let (lo, up) = self.lp.row_bounds(i); (self.lp.row(i).to_vec(), lo, up) }).collect()
        } else {
            Vec::new()
        };
        let first_obj = prev_obj;
        // 試作 `ENOMOTO_T_MIP_CLIQUE_FB_MARGINAL`: このループのラウンドの目的値だけを持つ
        CLQFB_HIST.with(|h| h.borrow_mut().clear());
        // `ENOMOTO_MIP_CUTSTALL_GAP` ([`cutstall_gap`]): 外側の根 (裏のカットの写しを含む) だけ
        let cs_gap = cutstall_gap().filter(|_| !self.params.submip);
        // 試作 `ENOMOTO_MIP_ROOTSTOP` の `r` ([`super::rootstop::RateStop`]): 外側の主の根だけ
        let mut rate_stop = (super::rootstop::on('r') && !self.params.submip && self.snap.is_none() && self.sep.cut_cont.is_none()).then(|| super::rootstop::RateStop::new(first_obj, self.params.restarts));
        // 試作 `ENOMOTO_MIP_SEPALLOC` の `s` ([`super::sepalloc::StopRule`]): 直近の根の LP 1 回分の手間の伸びの速さが全体の速さを下回ったら止める
        let mut sa_stop = (super::sepalloc::on('s') && !self.params.submip && self.snap.is_none() && self.sep.cut_cont.is_none() && rate_stop.is_none())
            .then(|| super::sepalloc::StopRule::new(first_obj, self.root_lp_ticks))
            .flatten();
        let mut sa_continue = false;
        if cs_gap.is_some() && self.params.restarts == 0 && self.snap.is_none() && self.sep.cut_cont.is_none() && first_obj.is_finite() {
            CUTSTALL_BASE.store((first_obj + p.offset).to_bits(), std::sync::atomic::Ordering::Relaxed);
        }
        let cs_first = {
            let b = cutstall_base() - p.offset;
            if cs_gap.is_some() && b.is_finite() { b.min(first_obj) } else { first_obj }
        };
        if cs_gap.is_some() && self.params.verbose && self.snap.is_none() {
            eprintln!("MIP: cut loop (ENOMOTO_MIP_CUTSTALL_GAP): base {cs_first:.10e} (LP {first_obj:.10e}, offset {:.6e}, prune limit {:.10e})", p.offset, self.prune_limit());
        }
        // 尺度 = min(カットで上げた分, 暫定解との残りの差)。どちらかの割合を超えて伸びたラウンドは停滞と数えない
        let cs_scale = |slf: &Self, obj: f64| -> f64 {
            let cut = slf.prune_limit();
            let mut s = obj - cs_first;
            if cut.is_finite() {
                s = s.min(cut - obj);
            }
            s.max(1e-9 * obj.abs().max(1.0))
        };
        if clique_cuts_mode() == Some("auto") && self.smat.clique_auto.is_none() && !self.params.submip {
            // 再スタートの後は最初の求解の判定を引き継ぐ (再スタートの根は前の根のカットを持つので、試しても伸びない)
            let on = match CLIQUE_AUTO_FIRST.with(|c| c.get()) {
                Some(v) if self.params.restarts > 0 => v,
                _ => self.clique_trial(root_iters),
            };
            if self.params.restarts == 0 {
                CLIQUE_AUTO_FIRST.with(|c| c.set(Some(on)));
            }
            self.smat.clique_auto = Some(on);
        }
        // `sigmoid` (既定)・`sigmoid_a` (試作) ([`Self::clique_sig_score`])
        if clique_sig_mode() && self.smat.clique_auto.is_none() && !self.params.submip {
            self.clique_sig_init();
        } else if env_str!("ENOMOTO_MIP_DEBUG_CLQSIG").is_some() && !self.params.submip && self.params.restarts == 0 && self.snap.is_none() && !clique_sig_mode() {
            self.clique_sig_score();
        }
        // 診断 `ENOMOTO_MIP_DIAG_CLQSTR` ([`super::clqstr`]): 外側の最初の根のループの前と後だけ
        let clqstr = super::clqstr::on() && !self.params.submip && self.params.restarts == 0 && self.snap.is_none() && self.sep.cut_cont.is_none();
        if clqstr {
            self.clqstr_diag("start");
        }
        // 診断 `ENOMOTO_MIP_DIAG_VIAGG` ([`super::viagg`]): 同じところで含意のまとめ上げを数える
        let viagg = super::viagg::on() && !self.params.submip && self.params.restarts == 0 && self.snap.is_none() && self.sep.cut_cont.is_none();
        if viagg {
            self.viagg_diag("start");
        }
        let mut clique_sig_adapt = clique_cuts_mode() == Some("sigmoid_a") && !self.params.submip && self.params.restarts == 0;
        // 試作 `ENOMOTO_MIP_PRIMAL` の `c` (C3、[`super::heuristics::primal`]): 外側の主の根のループで 1 回だけ
        let mut primal_mid = super::heuristics::primal('c') && !self.params.submip && self.params.restarts == 0 && self.snap.is_none();
        // `fallback`: ループの後で判定する ([`Self::clique_fallback_trial`])。再スタートの後は最初の求解の判定を引き継ぐ
        let mut clique_fb = clique_cuts_mode() == Some("fallback") && self.smat.clique_auto.is_none() && !self.params.submip;
        if clique_fb && self.params.restarts > 0 {
            if let Some(v) = CLIQUE_AUTO_FIRST.with(|c| c.get()) {
                self.smat.clique_auto = Some(v);
                clique_fb = false;
            }
        }
        // 試作 `probe` (課題 CLIQFB、analysis/cliqfb_20261111.md): ループの始めの比べで判定する ([`Self::clique_probe`])。再スタートの後は最初の判定を引き継ぐ
        let mut clique_probe_pending = matches!(clique_cuts_mode(), Some("probe") | Some("probe_s") | Some("probe_r") | Some("probe_f")) && self.smat.clique_auto.is_none() && !self.params.submip;
        if clique_probe_pending && self.params.restarts > 0 {
            if let Some(v) = CLIQUE_AUTO_FIRST.with(|c| c.get()) {
                self.smat.clique_auto = Some(v);
                clique_probe_pending = false;
            }
        }
        // HiGHS の停滞判定 (`ENOMOTO_MIP_CUT_STALL_HIGHS`, HighsMipSolverData::evaluateRootNode): 最初の LP 解からの
        // 移動方向の平均と今の移動の内積 (進み具合) を平滑化し、それが 1% 以上伸びず、かつ目的値の伸びが前のラウンドまでの
        // 伸びの 0.1% 以下なら停滞。3 回続けて停滞したら止める (目的値が動かなくても LP 解が動いている間は続ける)。
        // 40 問では 19 問 27.87 -> 17 問 28.49 (最大 100 ラウンドにすると 16 問 29.77): 根の下界は上がる (neos-1456979
        // 154 -> 163) が、こちらの 1 ラウンドは HiGHS の数倍重く、根に時間がかかる問題 (qnet1・10teams・misc07) が遅くなる
        let highs_stall = env_str!("ENOMOTO_MIP_CUT_STALL_HIGHS").is_some() && !self.params.submip;
        let first_x = self.lp.col_values();
        let mut avgdir = vec![0.0f64; n];
        let mut smooth = 0.0f64;
        let mut hstall = 0usize;
        let mut hrounds = 0usize;
        // 診断 `ENOMOTO_MIP_CUTSTOP_LOG` (analysis/boundgap_20261224): 上と同じ「解の動き」を、停滞の判定に使わずにログ (CUTMOVE) だけに出す。
        // 状態は判定の側と分ける: (平均の向き, ならした値, 前のラウンドの解, ラウンド数)
        let mut mv_log = (!self.params.submip && self.snap.is_none() && env_str!("ENOMOTO_MIP_CUTSTOP_LOG").is_some_and(|v| v != "0"))
            .then(|| (vec![0.0f64; n], 0.0f64, first_x.clone(), 0usize));
        // サブ MIP (RENS/RINS) では分離に時間をかけない
        // `ENOMOTO_T_MIP_SUBMIP_CUT_ROUNDS` / `..._STALL` (試作、既定 5 / 3): サブ MIP の根のカットのラウンドの上限と停滞の回数。
        // beasleyC3 の根の RENS の近傍 (最適値 763・770) は、通常の求解 (25 ラウンド) なら根の下界が 760〜762 に上がって根で
        // 解けるが、5 ラウンドのサブ MIP は 500 ノードで止まり 773〜779 だった。HiGHS のサブ MIP は通常のカットのループを回し、
        // 同じ形の近傍を 1 ノードで解く (analysis/beasleyC3_r3_20261020.md)
        let fc_sub = self.params.submip && self.params.fc_submip;
        // `ENOMOTO_MIP_SUBMIP_CUT_AGG` のサブ MIP: ラウンドの上限 `ENOMOTO_T_MIP_SUBMIP_CUT_AGG_ROUNDS` (25)、時間の上限はサブ MIP の時間の
        // `ENOMOTO_T_MIP_SUBMIP_CUT_AGG_TIME_FRAC` (0.5) 倍。physiciansched6-2 の根の RINS のサブ MIP は、HiGHS ならカットだけで下界が
        // 49324 に上がって 1 ノードで解ける (2.8 秒、分離の LP 4019 反復) が、ENOMOTO の既定 (5 ラウンド・時間の 1 割・枠なし) では
        // 49257 で止まって 20 秒でも解なし。枠・25 ラウンド・5 割では 6.4 秒・0 ノードで 49324 (analysis/physprimal_20261024.md)
        let sub_agg = self.params.submip && !fc_sub && self.cut_agg();
        // `ENOMOTO_MIP_SUBMIP_HIGHS` の `c`: 根のカットを親と同じだけ回す (ラウンドの上限 25・停滞 10 回。時間の上限は `sub_agg` と同じ
        // サブ MIP の時間の 5 割。HiGHS の `solveSubMip` はカットの設定を親から引き継ぐ)
        let sub_hc = self.params.submip && !fc_sub && super::submip_highs('c');
        // `ENOMOTO_T_MIP_SUBMIP_HC_CUT_ROUNDS` (試作、既定は `ENOMOTO_T_MIP_CUT_ROUNDS` と同じ): `sub_hc` のサブ MIP のラウンドの上限だけを
        // 外側と別にする。`ENOMOTO_T_MIP_CUT_ROUNDS=3` は外側の根 (neos-960392 で 3 ラウンド目の密なカットを入れない) と
        // サブ MIP の中 (physiciansched6-2 の根の RINS が速くなる) の両方を変えるので、その切り分け用 (analysis/neos960392_20261101.md の 3 節)
        let mut max_rounds = if sub_hc { tunable!("ENOMOTO_T_MIP_SUBMIP_HC_CUT_ROUNDS", tunable!("ENOMOTO_T_MIP_CUT_ROUNDS", 25usize, usize), usize) } else if fc_sub { tunable!("ENOMOTO_T_MIP_FC_SUBMIP_CUT_ROUNDS", 25usize, usize) } else if sub_agg { tunable!("ENOMOTO_T_MIP_SUBMIP_CUT_AGG_ROUNDS", 25usize, usize) } else if self.params.submip { tunable!("ENOMOTO_T_MIP_SUBMIP_CUT_ROUNDS", 5usize, usize) } else { tunable!("ENOMOTO_T_MIP_CUT_ROUNDS", 25usize, usize) };
        // 試作 `ENOMOTO_MIP_NESTHS` の `c` ([`super::solver::nesths`]): 打ち切り値のないサブ MIP は軽いサブ MIP と同じラウンド数まで
        if self.params.submip && self.nest_cut_ok() && self.nest_on('c') {
            max_rounds = max_rounds.min(tunable!("ENOMOTO_T_MIP_SUBMIP_CUT_ROUNDS", 5usize, usize));
        }
        // `ENOMOTO_MIP_TREEEFF` の `s` (試作): 木の中の再スタートの後の根はカットのループを短くする (カットは行として持ち込んでいる)
        if !self.params.submip && self.params.restarts > 0 && super::solver::treeeff('s') && super::solver::TREE_RESTART_CHILD.with(|c| c.get()) {
            max_rounds = max_rounds.min(tunable!("ENOMOTO_T_MIP_TREEEFF_ROUNDS", 5usize, usize));
        }
        let cut_frac = if sub_agg { tunable!("ENOMOTO_T_MIP_SUBMIP_CUT_AGG_TIME_FRAC", 0.5, f64) } else { tunable!("ENOMOTO_T_MIP_CUT_TIME_FRAC", 0.1, f64) };
        let mut time_cap = if self.params.frac_tl().is_finite() { cut_frac * self.params.frac_tl() } else { f64::INFINITY };
        // 試作 `ENOMOTO_MIP_CUTCAP_OFF` の `t` ([`cutcap_off`]): 外側の根のループ (サブ MIP でない) の時間の上限を外す
        // 試作 `ENOMOTO_MIP_SUMCUT` の子は、番を渡す側が手間で止める
        if (cutcap_off('t') || super::sumcut::lossless()) && !self.params.submip {
            time_cap = f64::INFINITY;
        }
        // 根のヒューリスティクスの間にカットを強める求解: 止めの合図まで続ける (ラウンド数・時間の上限なし)
        let job = super::solver::CUT_JOB.with(|j| j.borrow().clone()).filter(|_| self.snap.is_some());
        // 試作 `ENOMOTO_MIP_ROOTRACE` ([`super::solver::rootrace_on`]): 主のカットのループと同時に回す写しは、主の 1 ラウンド目が終わる
        // (カットの選び方の比べ `CUT_PROBE_CHOICE` が決まる) まで待ってから始める (主の進みの速さで写しの道が変わらないように)。
        // 写しのループの始めの LP の反復の合計を、手間の比べの起点として残す
        if let Some(j) = &job {
            while j.rr_wait.load(std::sync::atomic::Ordering::Acquire) && !j.rr_go.load(std::sync::atomic::Ordering::Acquire) && !j.stopped() && !self.time_up() {
                std::thread::sleep(std::time::Duration::from_millis(1));
            }
            let _ = j.loop_it0.compare_exchange(u64::MAX, self.lp.total_iterations(), std::sync::atomic::Ordering::AcqRel, std::sync::atomic::Ordering::Relaxed);
        }
        // `ENOMOTO_MIP_SYM_CUTS` ([`super::sym_cuts`]): 根のカットの像を作る生成元と、列ごとにその列を動かす生成元の番号
        let sym_gens = if !self.params.submip && self.params.restarts == 0 && self.snap.is_none() && job.is_none() {
            super::SYM_CUT_GENS.with(|t| t.borrow().clone()).filter(|g| g.iter().all(|perm| perm.len() == n))
        } else {
            None
        };
        let sym_moving: Vec<Vec<u32>> = match &sym_gens {
            Some(gens) => {
                let mut m = vec![Vec::new(); n];
                for (k, g) in gens.iter().enumerate() {
                    for j in 0..n {
                        if g[j] != j {
                            m[j].push(k as u32);
                        }
                    }
                }
                m
            }
            None => Vec::new(),
        };
        // 試作 `ENOMOTO_MIP_SYMAVG` ([`super::sym_avg`]): 群の軌道 (生成元の union-find) と大きさ、次のラウンドに入れる平均したカット
        let symavg = sym_gens.as_ref().and_then(|_| super::sym_avg());
        let (sym_orb, sym_orb_size): (Vec<u32>, Vec<u32>) = match (&sym_gens, symavg) {
            (Some(gens), Some(_)) => {
                let mut par: Vec<u32> = (0..n as u32).collect();
                fn root(par: &mut [u32], mut a: u32) -> u32 {
                    while par[a as usize] != a {
                        par[a as usize] = par[par[a as usize] as usize];
                        a = par[a as usize];
                    }
                    a
                }
                for g in gens.iter() {
                    for j in 0..n {
                        if g[j] != j {
                            let (a, b) = (root(&mut par, j as u32), root(&mut par, g[j] as u32));
                            par[a as usize] = b;
                        }
                    }
                }
                let orb: Vec<u32> = (0..n as u32).map(|j| root(&mut par, j)).collect();
                let mut size = vec![0u32; n];
                for &o in &orb {
                    size[o as usize] += 1;
                }
                (orb, size)
            }
            _ => (Vec::new(), Vec::new()),
        };
        let mut sym_orb_members: Vec<Vec<u32>> = Vec::new();
        if !sym_orb.is_empty() {
            sym_orb_members = vec![Vec::new(); n];
            for j in 0..n {
                sym_orb_members[sym_orb[j] as usize].push(j as u32);
            }
        }
        let mut avg_pending: Vec<(Vec<(usize, f64)>, f64)> = Vec::new();
        // 試作 `ENOMOTO_MIP_LINPRE` の `b` ([`super::linpre::take_cuts`]): 前処理の LCG が打ち切り値に頼らずに学んだ線形の行 (最初の求解の根だけ)
        let mut linpre_pending: Vec<(Vec<(usize, f64)>, f64)> = if super::linpre::has('b') && !self.params.submip && self.params.restarts == 0 {
            super::linpre::take_cuts(p).map(|a| (*a).clone()).unwrap_or_default()
        } else {
            Vec::new()
        };
        let _linpre_report = if linpre_pending.is_empty() { None } else { Some(super::linpre::RootReport) };
        let (mut avg_made, mut avg_added) = (0usize, 0usize);
        let sym_cap = tunable!("ENOMOTO_T_MIP_SYM_CUTS_MAX", 5000usize, usize);
        let mut sym_images = 0usize;
        // 像として新たにプールに入ったカットの番号 (候補に戻すのはこれだけ。ほかのプールのカットは今まで通り)
        let mut sym_pool: crate::fixhash::HashSet<usize> = crate::fixhash::HashSet::default();
        // 試作 `ENOMOTO_MIP_LIFTSPP=c`: 持ち上げた行 (求解の始めにプールへ入れたもの) も、像と同じく毎ラウンド LP 解が破るものを候補に足す
        sym_pool.extend(self.lift_pool.iter().copied().filter(|&k| k < self.cut_pool.len()));
        if job.is_some() {
            max_rounds = tunable!("ENOMOTO_T_MIP_BG_CUTS_MAX_ROUNDS", 1000usize, usize);
            time_cap = f64::INFINITY;
        }
        let heavy = job.as_ref().is_some_and(|j| j.heavy);
        // 止めの合図か、試作 `ENOMOTO_MIP_BG_CUTS_DETERM` で裏のカットが自分で終わると決めた ([`super::solver::CutJob::stopped`])
        let stopped = |j: &Option<std::sync::Arc<super::solver::CutJob>>| j.as_ref().is_some_and(|j| j.stopped());
        let mut total_added = 0usize;
        let mut lp_failures = 0usize;
        // `ENOMOTO_MIP_CUT_PHASE2`: 既定の選択 (`select_cuts_hybrid`: 質が最良の 50% 未満のカットは採らない) で停滞して
        // 止まるところで、HiGHS のスコア (違反量 / (効いている非零の数 x そのノルム)、疎なカットを好む。ラウンドをまたいで
        // 最良スコアを覚え、その一定割合以上を採る) に切り替えてもう一度続ける第 2 段階。neos-911970 では既定の選択は根の
        // 下界 47.26 で止まり (100 ラウンド回しても動かない)、HiGHS のスコアなら 51.8 まで上がる (HiGHS は 38 ラウンドで
        // 52.1)。最初から HiGHS のスコアを使うと misc07・mik-250・neos5 が 60 秒で解けなくなった (木が数倍になる) ので、
        // 既定の選択が止まった後にだけ使う。第 2 段階は目的値が `ENOMOTO_T_MIP_CUT_PHASE2_STALL` ラウンド続けて
        // 動かなければ止め、ラウンド数は `ENOMOTO_T_MIP_CUT_PHASE2_ROUNDS` まで (根のカットの時間上限はそのまま)。
        // 40 問 (同時に測った既定 19 問 27.81 に対し) 18 問 28.64: nw04 33 -> 21 秒、h80x6320d の上界は良くなるが、
        // neos5 が時間切れ、10teams 4.2 -> 9.1 秒、qnet1 9.4 -> 14.7 秒、misc07 13.7 -> 18.8 秒 (根の LP 解が変わって木が
        // 変わる)。neos-911970 も 60 秒では解けない (根は 52.1 になるが暫定解が悪くなる) ので既定では使わない
        let phase2_on = (heavy || env_str!("ENOMOTO_MIP_CUT_PHASE2").is_some() || (self.highs_cutmgmt() && env_str!("ENOMOTO_MIP_HCM_NO_PHASE2").is_none())) && !self.params.submip;
        let mut phase2 = false;
        // 試作 `ENOMOTO_MIP_MC11FIX2` の `c` ([`super::solver::mc11fix2`]、[`Solver::cut_cont_p2`]): 主が続けるループを初めから第 2 段階で決まったラウンド数だけ回す
        let cont_p2 = if self.sep.cut_cont.is_some() { self.sep.cut_cont_p2 } else { 0 };
        if cont_p2 > 0 {
            phase2 = true;
            max_rounds = cont_p2;
        }
        let alt_turn = self.sep.alt_turn.is_some();
        let phase2_on = phase2_on && !alt_turn;
        if alt_turn {
            max_rounds = usize::MAX / 4;
            time_cap = f64::INFINITY;
        }
        // `ENOMOTO_MIP_S4_TINYCUT` = k (試作、既定では使わない。analysis/highs_slow_20261106/S4.md): 再スタートの後の根 (主のスレッド) で、
        // 暫定解と根の LP 値の相対ギャップが `ENOMOTO_T_MIP_S4_TINYGAP_REL` (1e-5) 以下なら、主のカットのループを k ラウンド (既定 1) までにする
        // (残りは裏のカットに任せる)。neos-957323 は再スタートの後の根でカットのループが 6 ラウンド・約 9 秒回るが、目的値が動くのは
        // 1 ラウンド目だけ (-237.75707531 -> -237.75697464、その後は同じ値) で、これを 4 回の再スタートで繰り返していた
        if let Some(k) = env_str!("ENOMOTO_MIP_S4_TINYCUT").map(|v| v.parse::<usize>().unwrap_or(1)) {
            if !self.params.submip && job.is_none() && self.params.restarts >= 1 {
                if let Some((z, _)) = self.incumbent.as_ref() {
                    let lp_z = self.lp.objective() + self.p.offset;
                    let rel = (*z - lp_z).max(0.0) / z.abs().max(lp_z.abs()).max(1.0);
                    if rel <= tunable!("ENOMOTO_T_MIP_S4_TINYGAP_REL", 1e-5, f64) && max_rounds > k {
                        if self.params.verbose {
                            eprintln!("MIP: S4_TINYCUT: cut rounds {max_rounds} -> {k} (relative gap {rel:.3e})");
                        }
                        max_rounds = k;
                    }
                }
            }
        }
        // 第 2 段階の時間の上限 (第 1 段階に使った時間の `ENOMOTO_T_MIP_CUT_PHASE2_TIME_MULT` 倍。qnet1 では再スタート後の
        // 第 2 段階が 88 ラウンド回って根が 6 秒伸び、9.2 秒 -> 17.2 秒になった)
        // 上限はこのスレッドの CPU 時間で測る ([`super::cap_clock`]。求解の開始からの分は `cpu0` から)
        let t_loop0 = cap_clock_sep();
        // 試作 `ENOMOTO_MIP_CUTHARD` ([`super::solver::cuthard`]): 時計 (`cap_clock`、既定では手間) と壁時計の比を取るための、ループの始めの壁時計
        let t_loop0w = std::time::Instant::now();
        // `ENOMOTO_MIP_DET1T` の `F` ([`super::solver::det1t_cutflat`]): CUTFLAT の速さの秒を 1 スレッドで手間の秒で数える
        let cf_det = super::solver::det1t_cutflat();
        let cf_loop = super::solver::LapClock::start(cf_det);
        // 試作 `ENOMOTO_MIP_CUTLEN` (下の説明): 外側の根の主のループだけ (サブ MIP・裏のカット・続きのループでは使わない)
        let cutlen_on = env_str!("ENOMOTO_MIP_CUTLEN").is_some_and(|v| v != "0") && !self.params.submip && job.is_none() && cont_p2 == 0 && self.snap.is_none();
        let cutlen_at = tunable!("ENOMOTO_T_MIP_CUTLEN_AT", 8usize, usize);
        let cutlen_strong = cutlen_on && env_str!("ENOMOTO_MIP_CUTLEN").is_some_and(|v| v.contains('s'));
        let mut cutlen_done = false;
        let mut cutlen_c1: Option<f64> = None;
        // fallback の 2 回目のループ: 1 回目で根のカットの時間の上限 (`ENOMOTO_T_MIP_CUT_TIME_FRAC`) を使い切っていても回るよう、
        // 上限をこのループの始めから数える (drayage-25-23 では 1 回目に 6.9 秒かかり、2 回目が 1 ラウンドも回らなかった)
        // `ENOMOTO_MIP_CUT_CAP_FROM_LOOP` (既定で使う。`0` で止める。2026-11-01 に cs2 として既定化、analysis/halve_submip_20261030.md の bench12・
        // analysis/cs2_check_20261101.md): 外側の根のカットの時間の上限を、求解の開始からではなくこのループの
        // 始めから数える。また `ENOMOTO_T_MIP_CUT_MIN_ROUNDS` (既定 0。2026-12-24 までは 8、[`super::rmcut`]) ラウンドまでは時間の上限で止めない (全体の時間切れでは止める)。
        // physiciansched6-2 (60 秒) は前処理と根の LP で 6〜7 秒かかり、上限 (開始から全体の 1 割 = 6 秒) を超えていて前景のカットが
        // 0 ラウンドだった。HiGHS は根のカットを 11〜13 ラウンド回して下界を 49324 (最適値) にする (analysis/highstree_phys_20261024.md)
        let cap_from_loop = (env_def!("ENOMOTO_MIP_CUT_CAP_FROM_LOOP", "1").is_some() || self.rch_part('T')) && !self.params.submip;
        let mut min_rounds = if cap_from_loop { rmcut!("ENOMOTO_T_MIP_CUT_MIN_ROUNDS", 8usize, 0, usize) } else { 0 };
        // `ENOMOTO_MIP_CUTSEL_PROBE`: 比べを 0 ラウンド目の始めに行う (時間の上限の判定より前なので、既定では前景のカットが 0 ラウンドの
        // physiciansched6-2 でも比べる)
        let min_rounds0 = min_rounds;
        let probe_pending = !self.params.submip && self.snap.is_none() && self.params.restarts == 0 && self.sep.cut_cont.is_none() && !self.smat.fc_network && env_def!("ENOMOTO_MIP_CUTSEL_PROBE", "rate").is_some();
        // 試作 `ENOMOTO_MIP_GAP2_PROBE1` (既定では使わない。analysis/gap2_rootcost_20261109.md): clique の fallback (と zerohalf の試し) で
        // 続ける 2 回目のループでは、カットの選び方の比べをやり直さず 1 回目の選択 (`CUT_PROBE_CHOICE`) をそのまま使う。
        // neos-960392 では 2 回目の比べに 5.9 秒 (1 ラウンドの分離が 2〜3 秒) かかり、選択は 1 回目と同じ (既定) だった
        // 試作 `ENOMOTO_MIP_FORMSTAGE`: 後の段から戻った回も同じ
        let probe_pending = probe_pending && !(self.sep.form_back && CUT_PROBE_CHOICE.get().unwrap_or(0) != 0);
        let probe_pending = probe_pending && !(CLIQUE_FB_SECOND.with(|c| c.get()) && env_str!("ENOMOTO_MIP_GAP2_PROBE1").is_some_and(|v| v != "0") && CUT_PROBE_CHOICE.get().unwrap_or(0) != 0);
        // 下の 2 つの判定の根の LP の秒: 1 スレッドの手間の時計 (`ENOMOTO_MIP_DET1T` の `k`、[`super::solver::rr2_det`]) では手間の秒で数える。
        // 壁時計の秒だと、根の LP の秒が予算の半分の際にある問題で走りごとに比べるかどうかが変わった (mzzv42z 1T、RR2=me の既定化の決定性の確かめ)
        let root_lp_secs_p = if super::solver::rr2_det() { self.root_lp_ticks * 1e-9 } else { self.root_lp_secs };
        // 試作 `ENOMOTO_MIP_GAP4` の `p` (既定では使わない。analysis/gap4_rootstuck_mem_20261109.md): 根の LP の秒が比べの時間の予算
        // (全体の `ENOMOTO_T_MIP_CUTSEL_PROBE_TIME_FRAC` 倍) の `ENOMOTO_T_MIP_GAP4_PROBE_FRAC` (0.25) 倍を超えるなら比べない。
        // neos-3216931-puriri (根の LP 10 秒) では比べが 1 ラウンドの LP も終えられず予算 29.7 秒を超えて 43.5 秒使い、0 ラウンドで比べて捨てていた
        let probe_pending = probe_pending
            && !(super::solver::gap4('p')
                && self.params.frac_tl().is_finite()
                && root_lp_secs_p > tunable!("ENOMOTO_T_MIP_GAP4_PROBE_FRAC", 0.25, f64) * tunable!("ENOMOTO_T_MIP_CUTSEL_PROBE_TIME_FRAC", 0.05, f64) * self.params.frac_tl()
                && {
                    if self.params.verbose {
                        eprintln!("MIP: GAP4 p: cut selection probe skipped (root LP {:.2}s)", root_lp_secs_p);
                    }
                    true
                });
        // 試作 `ENOMOTO_MIP_CUTSEL_PROBE_FIT` の `p` ([`cutsel_probe_fit`]): 根の LP の秒が比べの予算の半分を超えるなら比べない
        let probe_pending = probe_pending
            && !(cutsel_probe_fit('p')
                && !cutcap_off('p')
                && self.params.frac_tl().is_finite()
                && root_lp_secs_p > 0.5 * tunable!("ENOMOTO_T_MIP_CUTSEL_PROBE_TIME_FRAC", 0.05, f64) * self.params.frac_tl()
                && {
                    if self.params.verbose {
                        eprintln!("MIP: CUTSEL_PROBE_FIT p: cut selection probe skipped (root LP {:.2}s > half the budget)", root_lp_secs_p);
                    }
                    true
                });
        let mut cap_base = if (CLIQUE_FB_SECOND.with(|c| c.get()) && env_str!("ENOMOTO_MIP_CLIQUE_FB_SHARED_CAP").is_none()) || cap_from_loop { t_loop0 } else { self.cpu0 };
        let mut phase2_deadline = f64::INFINITY;
        let mut round_ctr = 0usize;
        // 診断 (`ENOMOTO_MIP_DEBUG_FACETIME`): このループの分離・面の頂点の分離・LP の時間の合計
        let face0 = (self.sstat.face_secs, self.sstat.face_used);
        let (mut sep_tot, mut lp_tot, mut nrounds) = (0.0f64, 0.0f64, 0usize);
        let t_loop_wall = std::time::Instant::now();
        let prof = sepprof::on() && !self.params.submip && job.is_none();
        self.sep.face_off_loop = false;
        // 試作 `ENOMOTO_MIP_BIGMCYC` の `e` ([`super::bigmcyc_eff`]): 外側の主の根のループで、節の段の成果と手間を数える
        let bc_eff = super::bigmcyc_eff() && !self.params.submip && self.snap.is_none() && job.is_none();
        self.bigmcyc_in_root = bc_eff;
        let mut bc_cnt = (0usize, 0usize);
        self.sep.last_cut_lp_secs = f64::INFINITY;
        // 試作 `ENOMOTO_MIP_MPSEP` (既定では使わない、analysis/mpsep_20261106.md): 多点分離の設定と、in-out の内点 (ループで 1 回だけ求める)
        let mpsep = mpsep_flags(self.params.submip, job.is_some());
        let mut mp_center: Option<Vec<f64>> = None;
        let mut mp_center_tried = false;
        // 絞った形 (値に `g`・`s`・`h`): 止めたか (`g` で最適面が広くなくなったら、このループの残りでは使わない)、前のラウンドの目的値
        let mut mp_off = false;
        let mut mp_last_obj: Option<f64> = None;
        // `h`: 根の LP が重い問題 (根の LP の秒 ≥ `ENOMOTO_T_MIP_MPSEP_GATE_SECS` (0.5)、または元の行の数 ≥ `ENOMOTO_T_MIP_MPSEP_GATE_ROWS` (5000)) だけ
        if mpsep.as_ref().is_some_and(|f| f.contains('h'))
            && self.root_lp_secs < tunable!("ENOMOTO_T_MIP_MPSEP_GATE_SECS", 0.5, f64)
            && p.m < tunable!("ENOMOTO_T_MIP_MPSEP_GATE_ROWS", 5000usize, usize)
        {
            mp_off = true;
            if self.params.verbose {
                eprintln!("MIP: mpsep gate: light root LP ({:.3}s, {} rows); not used in this cut loop", self.root_lp_secs, p.m);
            }
        }
        // 計測用 `ENOMOTO_MIP_MPSEP_WIDTH_ONLY`: 外側の最初の主の根のカットのループの始めで、最適面の広さ ([`Solver::mpsep_width`]) を 1 行の JSON で出して終わる
        if env_str!("ENOMOTO_MIP_MPSEP_WIDTH_ONLY").is_some() && !self.params.submip && self.snap.is_none() && self.params.restarts == 0 && job.is_none() {
            let w = self.mpsep_width();
            eprintln!(
                "MPSEP_WIDTH {{\"width\": {w}, \"rows\": {}, \"cols\": {}, \"lp_rows\": {}, \"root_lp_secs\": {:.4}, \"nfrac\": {}}}",
                p.m,
                p.n,
                self.lp.num_rows(),
                self.root_lp_secs,
                self.fractional(&self.lp.col_values()).len()
            );
            std::process::exit(0);
        }
        // (多点分離をしたラウンド, 足した点, 足した候補, 選んだカットのうち x* を切らないもの, 選んだカット, 時間)
        let mut mp_stats = (0usize, 0usize, 0usize, 0usize, 0usize, 0.0f64);
        if prof {
            sepprof::PROF.with(|pp| *pp.borrow_mut() = Default::default());
            super::cuts::GEN_PROF.with(|g| *g.borrow_mut() = Default::default());
        }
        // 固定費用ネットワーク型 (連続変数のほぼ全てに VUB `x <= u y` の 2 非零の行があり、その行が大半) では、根のカット選択を
        // 緩める (質の閾値なし、平行度の上限 0.9)。flow cover 系のカットは同じ y の係数が支配的で互いに平行と判定されやすく、
        // 既定の選択では 1 ラウンドに数本しか入らない (sp150x300d: 候補 456 本 -> 31 本、根の下界 56.9 (HiGHS 68.7))。
        // 固定費用型 18 問 (beasleyC1-3, mc7/8/11, h50x2450, h80x6320d, sp150x300d, p200x1188c, aflow30a/40b, rout など、60 秒) で
        // SGM 29.16 -> 27.00、29.09 -> 27.49 (2 回)、解けた問題 9 -> 10。`ENOMOTO_MIP_NO_CUTSEL_FC` で無効
        let fc_net = !self.params.submip && fixed_charge_network(p);
        self.smat.fc_network = fc_net;
        // 試作 `ENOMOTO_MIP_CUTMIX=f` (analysis/cutmix_20261111.md): 緩めの重み (既定では今の 2 択で 1 か 0)
        let fc_w = super::cutmix::fc_weight(p, fc_net);
        let fc_relax = env_str!("ENOMOTO_MIP_NO_CUTSEL_FC").is_none() && fc_w > 0.0;
        // 試作 `ENOMOTO_MIP_FCMIX` ([`fcmix`]): 2 択の判定の代わりに割合の積の重みで選び方を決める (根の主の問題だけ)
        let fcmix_w = if fcmix() && !self.params.submip && env_str!("ENOMOTO_MIP_NO_CUTSEL_FC").is_none() {
            let (a, b) = fc_fracs(p);
            if self.params.verbose {
                eprintln!("MIP: FCMIX: vb row frac {a:.3}, cont col frac {b:.3}, weight {:.3}", a * b);
            }
            a * b
        } else {
            0.0
        };
        if fc_relax && self.params.verbose {
            eprintln!("MIP: fixed-charge network structure: relaxed root cut selection");
        }
        // `ENOMOTO_MIP_CUT_ADAPT_MAX` (実験的): 採ったカットが 1 ラウンドの上限に達したら、次のラウンドの上限を 2 倍にする
        // (`ENOMOTO_T_MIP_CUT_ADAPT_MAX_CAP` 本まで)。同じ形のブロックが多数ある問題 (neos-3381206-awhea: 475 個の箱) では
        // 毎ラウンド候補が数千本あり、50 本ずつでは LP が切られていない別のブロックに移るだけで下界が動かない
        let adapt_max = env_str!("ENOMOTO_MIP_CUT_ADAPT_MAX").is_some() && !self.params.submip;
        let mut adapt_max_cuts = 0usize;
        // `ENOMOTO_MIP_CUT_LP_HALVE` (試作): カットを足した LP が 1 回の LP の時間の上限に当たったら、そのラウンドのカットは今まで通り
        // 外すが、失敗と数えずに、以後のラウンドの本数の上限をそのラウンドの本数の半分にする (`ENOMOTO_T_MIP_CUT_LP_HALVE_MIN` 本 (既定 20)
        // 以下で当たったときだけ失敗と数える)。physiciansched6-2 (4 コアの機械) では、目的値が動かず 1 ラウンド 1000 本までに広げた後の
        // 247 本ほどのカットを足した LP が上限 (60 秒の 2% = 1.2 秒) に当たり、2 回続けて全部外してループが終わり、根の下界が 48724 で
        // 止まっていた (1 回の LP の上限を 6 秒にすると 5 ラウンドで 49324 に届く。analysis/hl4_20261030.md)
        let lp_halve = env_str!("ENOMOTO_MIP_CUT_LP_HALVE").is_some() && !self.params.submip;
        // `ENOMOTO_MIP_BG_CUTS_LP_WORK` = f[h] (既定 `1`、`=0` で使わない。bench18 の canddet として既定にした: analysis/canddet_default_20261102.md。analysis/bg_lp_work_20261102.md): 裏のカットの写しでは、カットの LP 1 回の
        // 上限を秒ではなく反復 (主の根の LP の反復 (`BG_ROOT_ITERS`) の f 倍、少なくとも `ENOMOTO_T_MIP_BG_CUTS_LP_WORK_MIN` (既定 2000)、
        // 最適まで解けたカットの LP の反復の最大の `ENOMOTO_T_MIP_CUT_LP_WORK_PREV` 倍) で決める。時間の上限は今の上限の
        // `ENOMOTO_T_MIP_BG_CUTS_LP_WORK_TIME_MULT` 倍 (既定 5) にして安全網としてだけ残す。写しの 1 回の LP の上限は
        // `max(0.02 x time_limit, 1.0)` 秒で、機械の速さや重みの質で当たり方が変わり、2 回当たると写しのループを抜けていた
        // (遅い機械の physiciansched6-2 で写しが 0 ラウンド、単位重みの neos-960392・neos-933966。analysis/bgx_check1_20261102.md・bgx_check2_20261102.md)。
        // 値の末尾に `h` を付ける (`h` だけなら f = 1) と、写しのカットの LP が上限 (反復・時間) に当たったとき、失敗と数えずに
        // カットを外して以後の本数の上限を半分にして続ける (`ENOMOTO_MIP_CUT_LP_HALVE` と同じ形、`ENOMOTO_T_MIP_CUT_LP_HALVE_MIN` 本以下で当たったら失敗と数える)
        let bg_work: Option<(f64, bool)> = if job.is_some() {
            env_def!("ENOMOTO_MIP_BG_CUTS_LP_WORK", "1").map(|v| {
                let h = v.ends_with('h');
                let f = v.trim_end_matches('h').parse::<f64>().ok().filter(|f| *f > 0.0).unwrap_or(1.0);
                (f, h)
            })
        } else {
            None
        };
        let bg_work_lim0 = bg_work.map_or(0u64, |(f, _)| ((f * super::solver::BG_ROOT_ITERS.with(|c| c.get()).max(100) as f64) as u64).max(tunable!("ENOMOTO_T_MIP_BG_CUTS_LP_WORK_MIN", 2000u64, u64)));
        let bg_halve = bg_work.is_some_and(|w| w.1);
        if let (Some((f, h)), true) = (bg_work, self.params.verbose) {
            eprintln!("MIP: background cut LP work cap: {bg_work_lim0} iters (f {f}, main root LP {} iters){}", super::solver::BG_ROOT_ITERS.with(|c| c.get()), if h { ", halve on cap" } else { "" });
        }
        let lp_halve_min = tunable!("ENOMOTO_T_MIP_CUT_LP_HALVE_MIN", 20usize, usize);
        let mut lp_cap_cuts = usize::MAX;
        // `ENOMOTO_T_MIP_CUT_LP_CAP_MULT` = m (> 0、試作、既定 0 で使わない): 1 回の LP の時間の上限を、このループで最適まで解けた
        // カットの LP の時間の最大の m 倍より短くしない。physiciansched6-2 (4 コアの機械) では、カット 77 本でも LP が 1〜1.5 秒かかり、
        // 上限 1.2 秒 (60 秒の 2%) に当たり続けた (根の LP 自体が 3.4 秒。上限は LP の大きさに合っていない)
        let lp_cap_mult = if self.params.submip { 0.0 } else { tunable!("ENOMOTO_T_MIP_CUT_LP_CAP_MULT", 0.0, f64) };
        let mut ok_lp_secs = 0.0f64;
        // 上限まで採っても目的値が動かないラウンドが来たら、1 ラウンドの上限を行の数 (`ENOMOTO_T_MIP_CUT_WIDE_MAX` 本まで) に
        // 広げ、ラウンドの上限を `ENOMOTO_T_MIP_CUT_WIDE_ROUNDS` 以上にし、それ以降はまったく進まないラウンドも停滞 1 回と数える
        // (`ENOMOTO_MIP_NO_CUT_WIDEN` で無効)。同じ形のブロックが多数ある問題 (neos-3381206-awhea: 容量 100 の箱 475 個) では
        // 毎ラウンド候補が数千本あり、50 本ずつ切っても LP が切られていない別の箱に移るだけで下界が 415.24 から動かず、
        // 停滞判定で 5 ラウンドで止まっていた。下界が上がっている問題では起きないので、上限を一律に広げる
        // (40 問で悪化した) のと違い他の問題は変わらない
        let mut widen_on = env_str!("ENOMOTO_MIP_NO_CUT_WIDEN").is_none() && !self.params.submip && !self.cut_agg_has('w') && !self.rch_part('W');
        let mut widened = false;
        // 試作 `ENOMOTO_MIP_ROBUST` の `s` ([`super::solver::robust`]): 停滞で止める所での延長 (残りのラウンド数・使った回数)
        let robust_ext = super::solver::robust('s') && !self.params.submip && job.is_none() && !heavy;
        let mut ext_left = 0usize;
        let mut ext_used = 0usize;
        // 試作 `ENOMOTO_MIP_LASSOAGG=s` ([`super::lassoagg`]): 外側の根で、停滞で止める判定が出たら止める代わりに lasso の集約を足したラウンドを 1 回入れる。
        // `lasso_left` はその判定を待っているラウンドの数 (0 か 1)
        let lasso_s = super::lassoagg::mode() == Some('s') && !self.params.submip && job.is_none();
        let mut lasso_left = 0usize;
        // 既定 (2026-10-30、`ENOMOTO_MIP_CUT_WIDEN_DOUBLE=0` で以前の一気に広げる形): 下の 2 倍ずつ広げる形。58 問 × 2 回 (4 スレッド・60 秒) で
        // SGM -2.0%・-4.5%、解けた数 ±0・+2 (physiciansched6-2・qiu)、解けなくなった問題なし (analysis/halve_submip_20261030.md)
        let widen_double_on = env_def!("ENOMOTO_MIP_CUT_WIDEN_DOUBLE", "1").is_some();
        // `ENOMOTO_MIP_CUT_ADAPT_ROUNDS` (実験的): ラウンドの上限に達したとき、直近 5 ラウンドの目的値の伸びがそれまでの伸びの
        // `ENOMOTO_T_MIP_CUT_ADAPT_ROUNDS_FRAC` 以上なら上限を 25 ラウンド延ばす (`ENOMOTO_T_MIP_CUT_ADAPT_ROUNDS_CAP` まで)
        let adapt_rounds = (env_str!("ENOMOTO_MIP_CUT_ADAPT_ROUNDS").is_some() || ho6_stall_frac().is_some()) && !self.params.submip;
        let adapt_frac = if ho6_stall_frac().is_some() && env_str!("ENOMOTO_MIP_CUT_ADAPT_ROUNDS").is_none() { tunable!("ENOMOTO_T_MIP_HO6_STALL_EXT", 0.01, f64) } else { tunable!("ENOMOTO_T_MIP_CUT_ADAPT_ROUNDS_FRAC", 0.05, f64) };
        let mut obj_hist: Vec<f64> = vec![prev_obj];
        // カットを加える前の根の LP の値 (`ENOMOTO_MIP_CUT_STRONG_AUTO` の判定用)
        let cut_lp0 = prev_obj;
        // 試作 `ENOMOTO_MIP_CUTSTOP_PERCUT` ([`cutstop_percut_on`]): これまでに入れたカットの本数 (外したラウンドは数えない)
        let percut = cutstop_percut_on() && job.is_none() && !self.params.submip;
        let mut percut_n = 0usize;
        // `ENOMOTO_T_MIP_CUT_PROG_WIN` = W (> 0): 直近 W ラウンドの目的値の伸びが、ループ全体の伸びの
        // `ENOMOTO_T_MIP_CUT_PROG_EPS` 倍未満なら止める (進み具合による停滞判定。伸びが続く間はラウンド数の上限まで回す)
        let prog_win = if self.params.submip { 0 } else { tunable!("ENOMOTO_T_MIP_CUT_PROG_WIN", 0usize, usize) };
        let prog_eps = tunable!("ENOMOTO_T_MIP_CUT_PROG_EPS", 0.01, f64);
        let mut obj_hist: Vec<f64> = Vec::new();
        // `ENOMOTO_MIP_CUT_STRONG_WIN5` (試作、既定では使わない): `obj_hist` は 1 ラウンドに 2 回積まれる (ラウンドの記録の後と
        // 停滞判定の後) ので、`CUT_STRONG_AUTO` の「直近 5 ラウンド」の伸びは実際には約 2.5 ラウンド分になっている。
        // これを 1 ラウンドに 1 回だけ積む `round_obj` で本当に 5 ラウンド分の伸びにする。beasleyC3 は 25 ラウンド目でも
        // 5 ラウンドで 10〜24 伸びている (閾値 4.7) のに、2.5 ラウンド分 (3.7〜9.4) では判定が回ごとに分かれ、
        // 第 2 段階に入らない回は根の下界が 706〜715 (入る回は 745) で、時間切れの回が出る (analysis/proofvar_20261023.md)
        // 値が `nofc` なら、固定費用のネットワーク (`fc_relax`、カットの選択を緩める問題) では使わない (今までの判定のまま)。
        // mc11 は WIN5 で強いカットの判定が通って第 2 段階 (0.9 -> 3.4 秒) と HiGHS 流のカット管理に入り、背景のカットの
        // 後の根の下界が 11637〜11667 -> 11626〜11639 に下がって時間切れになる (analysis/mc11bisect_20261023.md)。
        // beasleyC3 は最初の根では fc_relax にならない
        let strong_win5 = match env_def!("ENOMOTO_MIP_CUT_STRONG_WIN5", "nofc") {
            Some("nofc") => !fc_relax,
            v => v.is_some(),
        };
        let mut round_obj: Vec<f64> = Vec::new();
        // 試作 `ENOMOTO_MIP_ROOTSTOP` (既定では使わない。analysis/rootstop_20261121): 外側の主の根で、直近 5 ラウンドの下界の伸びが
        // ループ全体の伸びに占める割合が、同じ 5 ラウンドで LP の行が増えた割合 (今の行数に対して) を下回ったら止める。
        // 下界を上げる得と、LP が大きくなって以後のノードが遅くなる損を、どちらも割合で比べる (新しい閾値はない)
        let rootstop_on = env_str!("ENOMOTO_MIP_ROOTSTOP").is_some() && !self.params.submip && job.is_none();
        let mut round_rows: Vec<usize> = Vec::new();
        // 試作 `ENOMOTO_MIP_CUTRND` ([`cutrnd`]): `round_obj` と同じ時に積むループの経過 (このスレッドの CPU 時間)
        let mut round_t: Vec<f64> = Vec::new();
        let cutrnd_main = !self.params.submip && self.snap.is_none() && job.is_none() && self.sep.cut_cont.is_none();
        let cr_budget = if self.params.frac_tl().is_finite() { tunable!("ENOMOTO_T_MIP_CUTRND_TIME_FRAC", 0.03, f64) * self.params.frac_tl() } else { tunable!("ENOMOTO_T_MIP_CUTRND_TIME_INF", 30.0, f64) };
        // ループの経過・直近 5 ラウンドの伸び・その 5 ラウンドの時間・尺度 (`e`・`s` の判定に使う)。5 ラウンドに満たなければ None。
        // 尺度 = min(ループで上げた分, 打ち切り値との残りの差)
        let cr_rates = |ro: &[f64], rt: &[f64], cut: f64| -> Option<(f64, f64, f64, f64)> {
            let k = ro.len();
            (k > 5).then(|| {
                let o = ro[k - 1];
                let mut scale = o - first_obj;
                if cut.is_finite() {
                    scale = scale.min(cut - o);
                }
                (rt[k - 1] - t_loop0, o - ro[k - 6], (rt[k - 1] - rt[k - 6]).max(1e-6), scale.max(1e-9 * o.abs().max(1.0)))
            })
        };
        let extend_on = self.cut_agg_has('e') && !self.params.submip && job.is_none() && self.params.frac_tl().is_finite();
        let extend_max = tunable!("ENOMOTO_T_MIP_CUT_EXTEND_MAX", 0.3, f64) * self.params.frac_tl();
        CUT_EXTENDED.with(|c| c.set(false));
        // ラウンドごとの目的値 (`ENOMOTO_MIP_CUT_EXTEND` の判定用。最初は根の LP の値)
        let mut ext_hist: Vec<f64> = vec![first_obj];
        // 試作 `ENOMOTO_MIP_CUTFLAT` の `g`: `ext_hist` の各値を得た時刻 (cap_clock)
        let mut ext_t: Vec<f64> = vec![cap_clock_sep()];
        // 試作 `ENOMOTO_MIP_NESTHS` の `p`: カットのループに入るまでの支度 (根の LP など) の手間 (秒)
        let nest_setup = (crate::ticks::total() - self.ticks0).max(0.0) * 1e-9;
        self.sep.sep_pass = 0;
        self.sep.sep_last_gain = f64::INFINITY;
        // `ENOMOTO_MIP_CUT_FAIL_RESTORE` (試作、既定では使わない): カットを加えた LP が最適に解けなかったとき (1 回の LP の時間の上限など)、
        // カットを外した後に、加える前の LP の状態 (最適基底・その LU・DSE 重み、[`MipLp::save_state`]) を戻してから解き直す
        // (今までは基底を加える前のものに戻すだけで LU と DSE 重みを捨て、解き直しが基底の分解からになっていた)
        let fail_restore = env_str!("ENOMOTO_MIP_CUT_FAIL_RESTORE").is_some();
        // `ENOMOTO_MIP_ROOT_CUT_CUTOFF` (試作、既定では使わない): 根のカットの LP に打ち切り値 (刈り込みの上限 - 定数項) を渡し
        // (今までは +inf)、LP の下界が打ち切り値に届いたら (`ObjectiveBound`) 根を閉じたものとしてループを終える
        // ([`Solver::root_gap_closed`] で閉じられるときだけ渡す。外側の求解だけ、背景のカットの求解では使わない)。CBC も根の
        // カットの LP を打ち切り値つきで解く
        let root_cutoff = env_str!("ENOMOTO_MIP_ROOT_CUT_CUTOFF").is_some() && !self.params.submip && job.is_none() && self.snap.is_none();
        let mut closed_by_cutoff = false;
        // 際どい時間の判定に頼らない止め方の試作 (外側の根だけ、既定では使わない。analysis/neos960392_cutstop_20261101.md)。
        // neos-960392 は根の LP の値が最初から最適値で、カットは下界を動かさないのに、3 ラウンド目に入るかどうかが根のカットの
        // 時間の上限 (CPU 時間) の際で決まり、根の頂点 (根の RENS の出発点) が回ごとに変わっていた。
        // - `ENOMOTO_T_MIP_CUT_FLAT_STOP` = k (> 0): 根の LP の値から (相対 `ENOMOTO_T_MIP_CUT_FLAT_EPS`、既定 1e-9 以下しか) 動かない
        //   ラウンドが最初から k 回続いたら止める (一度動いたら数えない。LP を外したラウンドも動かないラウンドと数える。
        //   `ENOMOTO_MIP_CUT_FLAT_NO_FAIL` で数えない)。`intobj_stall` は「一度上がった後に動かない」側を受け持つ
        // - 試作 `ENOMOTO_MIP_CUT_LP_CAP_STOP` (= `flat` が 2026-11-01〜11-19 の既定 (cs2)。2026-11-19 に既定から外した: 58 問 × 3 種で外しても +0.6% [−2.0, +3.8] と
        //   差がない、analysis/audit_20261119): カットを足した LP が 1 回の LP の上限 (時間・反復) に当たって外したら、そこで止める
        //   (2 回目を待たない)。値が `flat` なら、そこまで根の LP の値から動いていないときだけ
        // - `ENOMOTO_T_MIP_CUT_WORK_CAP` = w (> 0): 根のカットの上限を時間ではなく手間 (このループの LP の反復の合計 / 根の LP の反復
        //   + ラウンドの数 x `ENOMOTO_T_MIP_CUT_WORK_ROUND` (既定 0.05)) で測り、w を超えたら止める。時間の上限は
        //   `ENOMOTO_T_MIP_CUT_WORK_TIME_MULT` 倍 (既定 2) にして安全網として残す
        // - 1 回の LP の上限を反復 (最低 1000、下の `ENOMOTO_T_MIP_CUT_LP_WORK_PREV` と `CUTLPCAP` の `c` も見る) で決める。時間の上限は
        //   `ENOMOTO_T_MIP_CUT_LP_WORK_TIME_MULT` 倍 (既定 5) にして安全網として残す
        let cs_outer = !self.params.submip && job.is_none();
        // 試作 `ENOMOTO_MIP_CUTHARD` (既定では使わない、analysis/nosol_20261205 の候補 2): 外側の根の主のループで、時間の上限を最低の回り数
        // (`ENOMOTO_T_MIP_CUT_MIN_ROUNDS`) より優先し (上限を越えたら 1 ラウンド目の後はいつでも止める)、カットを付けた LP の解き直し
        // (続き・`CUTLPCAP` の `a` の半分ずつの解き直しを含む) にも、その回りの頭で残っている上限までの時間を期限として渡す。
        // neos-5104907-jarama は 0 ラウンド目の解き直しが TimeLimit を 4 回繰り返して 350 秒、ns1644855 は上限 60 秒に対して 370 秒回り、
        // 根の解探しに着かないまま 600 秒が過ぎていた
        let cut_hard = cs_outer && self.snap.is_none() && super::solver::cuthard();
        // 試作 `ENOMOTO_MIP_CUTPROG` ([`cutprog`]): 最初の根だけ (再スタートの後の根は今の上限のまま)。ループの続き・木からの呼び直し
        // (`cut_cont`、手間の上限と窓で別に止まる) では働かせない
        let cp_on = cs_outer && self.snap.is_none() && self.params.restarts == 0 && self.sep.cut_cont.is_none() && self.params.frac_tl().is_finite() && (cutprog('p') || cutprog('n'));
        let cp_half = tunable!("ENOMOTO_T_MIP_CUTPROG_HALF", 0.5, f64) * self.params.frac_tl();
        let flat_stop = if cs_outer { tunable!("ENOMOTO_T_MIP_CUT_FLAT_STOP", 0usize, usize) } else { 0 };
        let flat_eps = tunable!("ENOMOTO_T_MIP_CUT_FLAT_EPS", 1e-9, f64);
        let flat_fail = env_str!("ENOMOTO_MIP_CUT_FLAT_NO_FAIL").is_none();
        let mut flat_rounds = 0usize;
        let mut moved = false;
        let lpcap_stop = if cs_outer { env_str!("ENOMOTO_MIP_CUT_LP_CAP_STOP").filter(|v| *v != "0") } else { None };
        let mut work_cap = if cs_outer { tunable!("ENOMOTO_T_MIP_CUT_WORK_CAP", if super::timedep('w') { 12.0 } else { 0.0 }, f64) } else { 0.0 };
        let mut work_round = tunable!("ENOMOTO_T_MIP_CUT_WORK_ROUND", 0.05, f64);
        // 試作 `ENOMOTO_MIP_BG_CUTS_DETERM` の `c`: 手間の上限は LP の反復だけで数える ([`Solver::cut_cont`])
        let mut obj_cont: Vec<f64> = Vec::new();
        // 試作 `ENOMOTO_MIP_BG_CUTS_DETERM` の裏のカットのスレッドでは、第 2 段階の時間の上限 (CPU 時間) で止めない (手間の上限で止まる)
        let determ_job = job.as_ref().is_some_and(|j| j.determ.is_some());
        // 試作 `ENOMOTO_MIP_OPTFACE_PARCUTS` の `s`: 他の写しのカットの読んだ位置と、このラウンドで受け取ったカットの印
        let mut share_cursor = 0usize;
        let mut share_keys: crate::fixhash::HashSet<Vec<(usize, u64)>> = crate::fixhash::HashSet::default();
        // `g` (利用者の案の 2 つ目): 渡すのは下界を上げたラウンドの後に LP で効いている (双対値が 0 でない) カットの行だけ、受け取るのは
        // `ENOMOTO_T_MIP_OPTFACE_SHARE_START` (既定 5) ラウンド目からで、直近 `ENOMOTO_T_MIP_OPTFACE_SHARE_STALL` (既定 2) ラウンドの伸びが相対
        // `ENOMOTO_T_MIP_OPTFACE_SHARE_EPS` (既定 1e-6) 以下 (停滞) の写しだけ、1 回に `ENOMOTO_T_MIP_OPTFACE_SHARE_MAX` (`g` では既定 5) 本まで
        let share_gated = env_str!("ENOMOTO_MIP_OPTFACE_PARCUTS").is_some_and(|v| v.contains('g'));
        let mut share_pub: crate::fixhash::HashSet<Vec<(usize, u64)>> = crate::fixhash::HashSet::default();
        let mut race_rep = RaceReport { race: job.as_ref().and_then(|j| j.race.lock().unwrap().clone()), obj: prev_obj };
        let race_rounds = tunable!("ENOMOTO_T_MIP_OPTFACE_MERGE_ROUNDS", 5usize, usize).max(1);
        // `x`: 勝った写しが次のラウンドの候補に足す、負けた写しのカット (自分の LP の解を切るもの)
        let race_x = env_str!("ENOMOTO_MIP_OPTFACE_PARCUTS").is_some_and(|v| v.contains('x'));
        // `y`: 勝った写しは、負けた写しのカットのうち自分の LP のカット (と取り込んだもの) との平行度が `ENOMOTO_T_MIP_OPTFACE_RACE_MAXPAR`
        // (既定 0.5) 以下のものを、自分の解を切るかによらず LP に直接足す (最大 `ENOMOTO_T_MIP_OPTFACE_RACE_MAX` 本)
        let race_y = env_str!("ENOMOTO_MIP_OPTFACE_PARCUTS").is_some_and(|v| v.contains('y'));
        let mut race_extra: Vec<(f64, Vec<(usize, f64)>, f64)> = Vec::new();
        let mut cont_stop = false;
        // 試作 `ENOMOTO_MIP_TIMEDEP` の `w`: 手間の単位を max(根の LP の反復, 行の数) にする (前処理の LP プロービングの基底を受け継ぐと根の LP は
        // 1 反復で終わり、単位が 1 になって 1 ラウンドで上限に当たる。hypothyroid-k1 は 4 スレッドで 106 反復の 1 ラウンドで止まり 2 種とも解けなかった)
        let wnorm = if super::timedep('w') { root_iters.max(self.p.m as u64).max(1) } else { root_iters.max(1) };
        if let Some((w, _, _)) = self.sep.cut_cont {
            work_cap = w as f64 / wnorm as f64;
            work_round = 0.0;
        }
        if work_cap > 0.0 {
            time_cap *= tunable!("ENOMOTO_T_MIP_CUT_WORK_TIME_MULT", 2.0, f64);
        }
        // `ENOMOTO_T_MIP_CUT_LP_WORK_PREV` = q (> 0、既定 5、2026-11-01 に cs2 として既定化。`0` で使わない): 1 回の LP の反復の上限を、このループで最適まで解けたカットの LP の
        // 反復の最大の q 倍より小さくしない (physiciansched6-2 は 0・1 ラウンドの LP が 900・808 反復で、2 ラウンド目の 1166 反復を
        // 上限 1000 で外していた。neos-960392 は 133・126 反復で、2 ラウンド目の密なカットの LP は 3447 反復)
        let lp_work_prev = tunable!("ENOMOTO_T_MIP_CUT_LP_WORK_PREV", 5.0, f64);
        // `ENOMOTO_MIP_CUT_LP_CAP_ROBUST` = 文字の並び [`:m` | `:b`] (既定 `p`、`=0` で使わない。bench20 で既定にした: analysis/robust_cap_default_20261103.md。analysis/robust_cap_20261102.md): 根のカットのループの
        // カットの LP 1 回の反復の上限 (上の `lim`) を、道の変化に強い形にする。上限は「このループで最適まで解けたカットの LP の反復の最大の
        // `ENOMOTO_T_MIP_CUT_LP_WORK_PREV` 倍」より小さくしないので、道が少し変わって短い LP が続いた後に長めの LP が来ると外れる
        // (mc11 で裏のカットの根の LP を厳密な DSE 重みにすると (`ENOMOTO_MIP_BG_CUTS_DSE=g`) 写しのカットの LP が 100〜240 反復で続き、
        // 32・33 ラウンド目が上限 2000 に当たって外され、写しは 32 ラウンドで止まる。analysis/bgdse_grow_20261102.md)。
        // - `s`: 問題の大きさの下限。上限を `ENOMOTO_T_MIP_CUT_LP_CAP_ROBUST_ROWS` (既定 2) x 今の LP の行の数と
        //   `ENOMOTO_T_MIP_CUT_LP_CAP_ROBUST_ROOT` (既定 2) x 根の LP の反復 (写しでは主の根の LP の反復) より小さくしない
        // - `d`: 上限に当たったら、外さずに止まったところから上限を倍にしてもう 1 回だけ続ける (外すのは 2 回目)
        // - `p`: 上限に達した後も、`ENOMOTO_T_MIP_CUT_LP_CAP_ROBUST_WIN` (既定 0.25) x 上限 (最低 50) 反復ごとに双対の目的値を見て、
        //   直近の窓の伸びが出発の目的値からの伸びの `ENOMOTO_T_MIP_CUT_LP_CAP_ROBUST_FRAC` (既定 0.01) 倍未満になるまで続ける
        //   (安全網の上限は `ENOMOTO_T_MIP_CUT_LP_CAP_ROBUST_HARD` (既定 10) x 上限)
        // 末尾の `:m` は主のカットのループだけ、`:b` は裏のカットのスレッド (写し) だけ (既定は両方)。時間の上限 (安全網) は変えない
        let robust = env_def!("ENOMOTO_MIP_CUT_LP_CAP_ROBUST", "p").filter(|_| !self.params.submip).and_then(|v| {
            let (letters, scope) = v.split_once(':').unwrap_or((v, ""));
            let on = match scope {
                "m" => job.is_none(),
                "b" => job.is_some(),
                _ => true,
            };
            on.then(|| (letters.contains('s'), letters.contains('d'), letters.contains('p')))
        });
        let (rob_s, rob_d, rob_p) = robust.unwrap_or((false, false, false));
        // 試作 `ENOMOTO_MIP_HO5_CUTLP_GAIN` (外側の主の根のカットのループだけ)
        let ho5_gain = if cs_outer { ho5_cutlp_gain() } else { 0.0 };
        if robust.is_some() && self.params.verbose {
            eprintln!("MIP: robust cut LP cap{}: size {rob_s}, double {rob_d}, progress {rob_p}", if job.is_some() { " (background)" } else { "" });
        }
        let rob_root = if job.is_some() { super::solver::BG_ROOT_ITERS.with(|c| c.get()) } else { root_iters };
        let mut ok_lp_iters = 0u64;
        // 試作 `ENOMOTO_MIP_CUTLPCAP` = 文字の並び (analysis/cutlpcap_20261107.md、既定では使わない。主の根のカットのループ (`cs_outer`) だけ):
        // - `a`: カットの LP が上限 (反復・時間・進みの判定) に当たったら、全部外す前に、そのラウンドのカットのうち効き目の大きい
        //   半分だけを残して加える前の状態から解き直す (`ENOMOTO_T_MIP_CUTLPCAP_AMIN` 本 (既定 5) 未満になるか最適になるまで繰り返す)。
        //   最適になればそのラウンドは成功として続け、以後の 1 ラウンドの本数の上限を残した本数にする
        // - `n`: 1 ラウンドに入れる本数 (選択を通さないカットも含む) を、0 ラウンド目は `ENOMOTO_T_MIP_CUTLPCAP_N0` 本 (既定 100)、
        //   以後は前に最適まで解けたラウンドの本数の `ENOMOTO_T_MIP_CUTLPCAP_NMULT` 倍 (既定 2) と N0 の大きい方までに、効き目の順に絞る
        // - `c`: 反復の上限を max(根の LP の反復, 前処理の LP の反復, 今の LP の行の数) より小さくしない
        // 値に `l` を含むか `ENOMOTO_MIP_CUTLPCAP_LOG` を置くと、ラウンドごとの上限と本数を出す (診断。動きは変えない)
        let cl = if cs_outer { env_def!("ENOMOTO_MIP_CUTLPCAP", "ac").filter(|v| *v != "0") } else { None };
        let cl_a = cl.is_some_and(|v| v.contains('a'));
        let cl_n = cl.is_some_and(|v| v.contains('n'));
        let cl_c = cl.is_some_and(|v| v.contains('c'));
        let cl_log = cs_outer && self.params.verbose && (cl.is_some_and(|v| v.contains('l')) || env_str!("ENOMOTO_MIP_CUTLPCAP_LOG").is_some());
        let mut cl_last_ok_cuts = 0usize;
        let mut loop_iters = 0u64;
        let poolback_ok = job.is_none() && !self.params.submip && self.snap.is_none() && self.pool_tid == 0;
        // 試作 `ENOMOTO_MIP_POOLBACK` の `a`: ループの LP に使った手間
        let mut loop_lp_tk = 0.0f64;
        let loop_tk0 = crate::ticks::total();
        let mut work_rounds = 0usize;
        // 試作 `ENOMOTO_MIP_TIMEDEP` の `p`: 第 2 段階の上限を手間で決める (`p2_work_cap`、時間の上限 `phase2_deadline` は 10 倍の安全網)
        let td_p = super::timedep('p');
        let mut p2_work_cap = f64::INFINITY;
        let round_w = tunable!("ENOMOTO_T_MIP_TIMEDEP_ROUND_W", 0.05, f64);
        let cut_work = |li: u64, wr: usize| li as f64 / root_iters.max(1) as f64 + round_w * wr as f64;
        // `ENOMOTO_MIP_LOSE6_3_CUTRESTART` (試作、既定では使わない): 主の根のカットのループで、`ENOMOTO_T_MIP_LOSE6_3_CUTRESTART_MIN` (既定 3)
        // ラウンド目以降、暫定解による被約費用の固定が再スタートの判定を通るなら ([`Solver::lose6_3_cut_restart_due`])、ループを抜けて
        // 根のヒューリスティクスを飛ばし早めの再スタートへ進む (HiGHS は根の分離のラウンドごとに被約費用で固定し、再スタートを判定する)。
        // 値の文字: `h` = 根のヒューリスティクスは飛ばさない、`w` = 抜けた後に裏のカットを待たない
        let l63_cut = !self.params.submip && job.is_none() && self.snap.is_none() && env_str!("ENOMOTO_MIP_LOSE6_3_CUTRESTART").is_some() && super::early_restart_on();
        // 試作 `ENOMOTO_MIP_ROOTRESTART2` の `m` ([`Solver::rr2_cut_restart_due`]): ラウンドの頭ごとに、残りのラウンドの縮む分と再スタートの手間を比べる
        let rr2_m = !self.params.submip && job.is_none() && self.snap.is_none() && super::solver::rootrestart2('m') && super::early_restart_on();
        let t_rr2 = std::time::Instant::now();
        let tk_rr2 = crate::ticks::total();
        // 試作 `ENOMOTO_MIP_LOOPCUT` ([`Solver::loopcut_due`]): 前の周の頭の (ループの手間, LP の値)
        let loopcut = rr2_m && self.sep.cut_cont.is_none() && super::solver::loopcut_mode().is_some();
        let (lc_obj0, mut lc_prev) = (self.lp.objective(), (0.0f64, self.lp.objective()));
        let l63_min = tunable!("ENOMOTO_T_MIP_LOSE6_3_CUTRESTART_MIN", 3usize, usize);
        // 試作 `ENOMOTO_MIP_CUTPIPE` ([`cutpipe_mode`]): 前のラウンドの LP の間に先回りで分離した候補 (今の頂点, 面の頂点) と、数 (使ったラウンド, 先回りの候補, 使えた候補)
        let cutpipe = cutpipe_mode().filter(|_| !self.params.submip && job.is_none());
        let mut pipe_spec: Option<(Vec<Candidate>, Vec<Candidate>)> = None;
        let mut pipe_cnt = (0usize, 0usize, 0usize);
        // 直前に測った分離の秒と LP の秒 (先回りなら別スレッドの LP の秒と先回りの分離の秒)。LP のほうが長いときだけ重ねる (分離のほうが長いと
        // 重ねても周は縮まず、写しと道筋の違いの分だけ損。analysis/cutpipe_20261213 の h80x6320d)
        let mut pipe_sl = (f64::INFINITY, 0.0f64);
        let mut pipe_r_round = false;
        // 試作 `ENOMOTO_MIP_LPCUT` ([`super::lpcut`]): 主の根のループだけ
        let lpcut_on = super::lpcut::on() && job.is_none() && !self.params.submip && self.snap.is_none();
        let (lpcut_same, lpcut_q) = (lpcut_on && (super::lpcut::has('s') || super::lpcut::has('h')), super::lpcut::has('q') || super::lpcut::has('p'));
        let mut lpcut_tk = 0.0f64;
        let mut lpcut_new: Vec<bool> = Vec::new();
        let mut max_cuts_last = usize::MAX;
        self.sep.lpcut = Default::default();
        if lpcut_on && self.params.restarts > 0 && super::lpcut::has('X') {
            self.lpcut_exit("restart");
        }
        'lpcut: loop {
        loop {
            self.poll_fj_thread();
            if self.root_gap_closed() {
                cutstop = "gap_closed";
                break;
            }
            // 試作 `ENOMOTO_MIP_OBJUB` の `c`: 解が良くなっていて縮みが見合うなら、カットのループを抜けて再スタートへ
            if !self.params.submip && job.is_none() && !self.early_restart && self.objub_restart_due() {
                self.objub_due = true;
                self.early_restart = true;
                self.er_at.get_or_insert_with(std::time::Instant::now);
                self.l63_cut_left = true;
                cutstop = "early_restart";
                break;
            }
            if rr2_m && round_ctr >= 1 && !self.early_restart && !self.rr2_m_off {
                // 残りのラウンドの見込み: ここまでの 1 ラウンドの平均の秒 × 残りのラウンドの数
                // 1 スレッドの決定的な時計 ([`super::solver::rr2_det`]) なら手間の秒
                let el = if super::solver::rr2_det() { (crate::ticks::total() - tk_rr2) * 1e-9 } else { t_rr2.elapsed().as_secs_f64() };
                let per = el / round_ctr as f64;
                let w = per * max_rounds.saturating_sub(round_ctr) as f64;
                if let Some(nw) = self.rr2_cut_restart_due(w) {
                    self.early_restart = true;
                    self.er_at.get_or_insert_with(std::time::Instant::now);
                    self.l63_cut_left = true;
                    self.rr2_m_left = true;
                    if self.params.verbose {
                        eprintln!("MIP: early restart: {nw} integer columns fixable by reduced costs at cut round {round_ctr} (newly fixed {}), leaving the cut loop (ENOMOTO_MIP_ROOTRESTART2 m, {:.2}s)", self.newly_fixed_ints(), self.start.elapsed().as_secs_f64());
                    }
                    cutstop = "early_restart";
                    break;
                }
            }
            if loopcut && round_ctr >= 1 && !self.early_restart {
                let el = if super::solver::rr2_det() { (crate::ticks::total() - tk_rr2) * 1e-9 } else { t_rr2.elapsed().as_secs_f64() };
                let (per, o) = (el / round_ctr as f64, self.lp.objective());
                // もう 1 周の得: 直前の周と同じだけ下界が伸びるとして減る木の手間 (根の速さで換算、[`Solver::rr2_tree_work`] と同じ) − その周の手間
                let avg = (o - lc_obj0) / round_ctr as f64;
                let more = if avg > 0.0 { per * ((o - lc_prev.1) / avg).max(0.0) } else { 0.0 } - (el - lc_prev.0);
                lc_prev = (el, o);
                if self.loopcut_due(el, per * max_rounds.saturating_sub(round_ctr) as f64, more, round_ctr) {
                    cutstop = "loopcut";
                    break;
                }
            }
            if l63_cut && round_ctr >= l63_min && !self.early_restart {
                if let Some(w) = self.lose6_3_cut_restart_due() {
                    // 値に `h` があれば根のヒューリスティクスは飛ばさない (その中の早めの再スタートの判定に任せる)
                    if !env_str!("ENOMOTO_MIP_LOSE6_3_CUTRESTART").is_some_and(|v| v.contains('h')) {
                        self.early_restart = true;
                        self.er_at.get_or_insert_with(std::time::Instant::now);
                    }
                    self.l63_cut_left = true;
                    if self.params.verbose {
                        eprintln!(
                            "MIP: early restart: {w} integer columns fixable by reduced costs at cut round {round_ctr} (newly fixed {}), leaving the cut loop (ENOMOTO_MIP_LOSE6_3_CUTRESTART, {:.2}s)",
                            self.newly_fixed_ints(),
                            self.start.elapsed().as_secs_f64()
                        );
                    }
                    cutstop = "early_restart";
                    break;
                }
            }
            if round_ctr >= max_rounds && cont_p2 > 0 {
                cutstop = "round_limit";
                break;
            }
            if round_ctr >= max_rounds {
                let k = obj_hist.len();
                let extend = adapt_rounds
                    && max_rounds < tunable!("ENOMOTO_T_MIP_CUT_ADAPT_ROUNDS_CAP", 100usize, usize)
                    && k > 5
                    && obj_hist[k - 1] - obj_hist[k - 6] >= adapt_frac * (obj_hist[k - 1] - obj_hist[0]).max(1e-9);
                // `ENOMOTO_MIP_CUTSTALL_GAP`: 直近 5 ラウンドの伸びが新しい尺度で停滞でなければ 25 ラウンド延ばす
                // 試作 `ENOMOTO_MIP_SEPALLOC` の `s`: 直近の判定が「続ける」ならラウンドの上限でも止めずに延ばす
                let extend = extend || sa_continue;
                let extend = extend
                    || cs_gap.is_some_and(|(t, ext)| {
                        let kr = round_obj.len();
                        ext && max_rounds < tunable!("ENOMOTO_T_MIP_CUTSTALL_MAX_ROUNDS", 100usize, usize) && kr > 5 && {
                            let o = round_obj[kr - 1];
                            o - round_obj[kr - 6] > 5.0 * t * cs_scale(self, o)
                        }
                    });
                // 試作 `ENOMOTO_MIP_CUTRND` の `e` ([`cutrnd`]): 伸びが続き、時間が枠の内なら延ばす
                let extend = extend
                    || (cutrnd_main && cutrnd('e') && !phase2 && max_rounds < tunable!("ENOMOTO_T_MIP_CUTRND_MAX_ROUNDS", 200usize, usize) && {
                        let ok = cr_rates(&round_obj, &round_t, self.prune_limit()).is_some_and(|(el, recent, t5, scale)| {
                            let ratio = (recent / scale) / (t5 / cr_budget);
                            let ok = el < cr_budget
                                && recent > 5.0 * tunable!("ENOMOTO_T_MIP_CUTRND_GAIN", 1e-3, f64) * scale
                                && ratio >= tunable!("ENOMOTO_T_MIP_CUTRND_RATE", 0.1, f64);
                            if self.params.verbose {
                                eprintln!(
                                    "MIP: cut round {round_ctr}: CUTRND e: loop {el:.2}s (budget {cr_budget:.2}s), recent gain {recent:.3e} of scale {scale:.3e} in {t5:.2}s, gain/time ratio {ratio:.3}, LP rows {} -> {}",
                                    self.lp.num_rows(),
                                    if ok { "extend" } else { "stop" }
                                );
                            }
                            ok
                        });
                        ok
                    });
                // `ENOMOTO_MIP_CUT_PHASE2_AT_CAP`: 第 1 段階がラウンドの上限に当たって止まるときは (停滞していなくても)、
                // 第 2 段階 (HiGHS のスコア) へ進む (`ENOMOTO_MIP_CUT_PHASE2` がなくても。停滞で止まるときは既定のまま止める)。
                // timtab1 は既定の選択で 25 ラウンド目まで毎回 1-3% 伸び、停滞の判定に届かないので、`ENOMOTO_MIP_CUT_PHASE2`・
                // `ENOMOTO_MIP_HIGHS_CUTMGMT` でも第 2 段階に入らない (根の下界 495790、第 2 段階に入ると 598k-602k、HiGHS 569k-610k)
                let to_phase2 = !extend && !phase2 && !self.params.submip && env_str!("ENOMOTO_MIP_CUT_PHASE2_AT_CAP").is_some();
                // `ENOMOTO_MIP_CUT_STRONG_AUTO` (既定で使う。`ENOMOTO_MIP_NO_CUT_STRONG_AUTO` で止める): 第 1 段階がラウンドの上限に当たったとき、カットが根の LP の値を大きく
                // (`ENOMOTO_T_MIP_CUT_STRONG_FRAC` (既定 0.3) × max(|LP|, |今の値|) 以上) 上げていて、直近 5 ラウンドもまだ全体の伸びの
                // `ENOMOTO_T_MIP_CUT_STRONG_RECENT` (既定 0.01) 以上伸びているなら、第 2 段階へ進み (`CUT_PHASE2_AT_CAP` と同じ)、
                // 以後 HiGHS 流のカット管理 (`ENOMOTO_MIP_HIGHS_CUTMGMT`) を有効にする (値が `cap` なら第 2 段階だけ)。
                // timtab1 は 163277 -> 495790 (25 ラウンド目まで毎回伸びる)。40 問で上限に当たるほかの問題の伸びは 1 割未満
                let strong_env = env_str!("ENOMOTO_MIP_CUT_STRONG_AUTO");
                let strong_on = strong_env.is_some() || env_str!("ENOMOTO_MIP_NO_CUT_STRONG_AUTO").is_none();
                let (hist, kh) = if strong_win5 { (&round_obj, round_obj.len()) } else { (&obj_hist, k) };
                let strong = !extend && !phase2 && !self.params.submip && kh > 5 && strong_on && {
                    // 大きさは元の問題の目的値 (前処理の定数項を足した値) で測る
                    let (z0, z1) = (cut_lp0 + p.offset, hist[kh - 1] + p.offset);
                    let gain = z1 - z0;
                    z0.is_finite()
                        && gain >= tunable!("ENOMOTO_T_MIP_CUT_STRONG_FRAC", 0.3, f64) * z0.abs().max(z1.abs()).max(1.0)
                        && hist[kh - 1] - hist[kh - 6] >= tunable!("ENOMOTO_T_MIP_CUT_STRONG_RECENT", 0.01, f64) * gain
                };
                if strong {
                    if strong_env.is_none_or(|v| v != "cap") {
                        self.sep.hcm_auto = true;
                    }
                    if self.params.verbose {
                        eprintln!("MIP: strong cuts at the round limit: LP {:.6e} -> {:.6e}, HiGHS cut management {}", cut_lp0 + p.offset, obj_hist[k - 1] + p.offset, self.sep.hcm_auto);
                    }
                }
                let to_phase2 = to_phase2 || strong;
                if to_phase2 {
                    phase2 = true;
                    stall = 0;
                    max_rounds = round_ctr + tunable!("ENOMOTO_T_MIP_CUT_PHASE2_ROUNDS", 60usize, usize);
                    let t1 = cap_clock_sep() - t_loop0;
                    phase2_deadline = t1 + (tunable!("ENOMOTO_T_MIP_CUT_PHASE2_TIME_MULT", 3.0, f64) * t1).max(0.2);
                    if td_p {
                        let w1 = cut_work(loop_iters, work_rounds);
                        p2_work_cap = w1 + (tunable!("ENOMOTO_T_MIP_CUT_PHASE2_TIME_MULT", 3.0, f64) * w1).max(tunable!("ENOMOTO_T_MIP_TIMEDEP_PHASE2_MIN", 1.0, f64));
                        phase2_deadline = t1 + 10.0 * (phase2_deadline - t1);
                        if self.params.verbose {
                            eprintln!("MIP: TIMEDEP p: phase 2 work cap {p2_work_cap:.3} (phase 1 work {w1:.3}, {loop_iters} LP iters, {work_rounds} rounds)");
                        }
                    }
                    if self.params.verbose {
                        eprintln!("MIP: cut loop phase 2 (HiGHS cut score) at the round limit {round_ctr} ({:.2}s)", self.start.elapsed().as_secs_f64());
                    }
                } else if !extend {
                    cutstop = "round_limit";
                    break;
                } else {
                    max_rounds += 25;
                    if self.params.verbose {
                        eprintln!("MIP: cut loop extended to {max_rounds} rounds");
                    }
                }
            }
            let round = round_ctr;
            round_ctr += 1;
            // 試作 `ENOMOTO_MIP_OPTFACE_PARCUTS` の `k`: `ENOMOTO_T_MIP_OPTFACE_MERGE_ROUNDS` (既定 5) ラウンドで下界を届けて全部の写しを待ち、
            // 一番高い写しだけが写し全部の分のスレッドで続ける (負けた写しはここで止まる)
            race_rep.obj = prev_obj;
            if round == race_rounds {
                if let Some((r, id)) = race_rep.race.take() {
                    // `x`・`y`: 届ける前に自分の LP のカットの行を置き場に入れる
                    if race_x || race_y {
                        let mut v = r.rows.lock().unwrap();
                        for i in self.p.m..self.lp.num_rows() {
                            let (_, u) = self.lp.row_bounds(i);
                            if u.is_finite() {
                                v.push((id, self.lp.row(i), u));
                            }
                        }
                    }
                    r.report(id, prev_obj);
                    let tw = std::time::Instant::now();
                    let w = loop {
                        let w = r.winner.load(std::sync::atomic::Ordering::SeqCst);
                        if w >= 0 || stopped(&job) || self.time_up() {
                            break w;
                        }
                        std::thread::sleep(std::time::Duration::from_millis(2));
                    };
                    if self.params.verbose {
                        eprintln!("MIP: cut round {round}: background copy {id}: obj {:.10e}, winner {w} (waited {:.3}s)", prev_obj + p.offset, tw.elapsed().as_secs_f64());
                    }
                    if w != id as isize {
                        cutstop = "race_lost";
                        break;
                    }
                    if let Some(j) = &job {
                        j.boost.store(r.total_threads, std::sync::atomic::Ordering::Relaxed);
                    }
                    // `x`: 負けた写しのカットのうち、勝った写し (自分) の今の LP の解を切るものを、効き目の大きい順に
                    // `ENOMOTO_T_MIP_OPTFACE_RACE_MAX` (既定 200) 本まで次のラウンドの候補に足す (選ぶのは既定の選び方)
                    if race_x {
                        let xw = self.lp.col_values();
                        let own: crate::fixhash::HashSet<Vec<(usize, u64)>> = (self.p.m..self.lp.num_rows()).map(|i| self.lp.row(i).iter().map(|&(j, a)| (j, a.to_bits())).collect()).collect();
                        let v = r.rows.lock().unwrap();
                        let mut seen = crate::fixhash::HashSet::default();
                        let (mut nall, mut nviol) = (0usize, 0usize);
                        for (from, c, rhs) in v.iter() {
                            if *from == id {
                                continue;
                            }
                            nall += 1;
                            let k: Vec<(usize, u64)> = c.iter().map(|&(j, a)| (j, a.to_bits())).collect();
                            if own.contains(&k) || !seen.insert(k) {
                                continue;
                            }
                            let act: f64 = c.iter().map(|&(j, a)| a * xw[j]).sum();
                            let norm = c.iter().map(|&(_, a)| a * a).sum::<f64>().sqrt();
                            let eff = (act - rhs) / norm.max(1e-300);
                            if act - rhs > 1e-6 * (1.0 + rhs.abs()) && eff >= 1e-5 {
                                nviol += 1;
                                race_extra.push((eff, c.clone(), *rhs));
                            }
                        }
                        race_extra.sort_by(|a, b| b.0.total_cmp(&a.0));
                        race_extra.truncate(tunable!("ENOMOTO_T_MIP_OPTFACE_RACE_MAX", 200usize, usize));
                        if let Some(j) = &job {
                            j.share_in.fetch_add(race_extra.len(), std::sync::atomic::Ordering::Relaxed);
                        }
                        if self.params.verbose || env_str!("ENOMOTO_MIP_OPTFACE_RACE_LOG").is_some() {
                            eprintln!("MIP: cut round {round}: background copy {id} won: {nall} cut rows of the other copies, {nviol} cut off this LP point, {} added to the candidates", race_extra.len());
                        }
                    }
                    if race_y {
                        let maxpar = tunable!("ENOMOTO_T_MIP_OPTFACE_RACE_MAXPAR", 0.5, f64);
                        let lim = tunable!("ENOMOTO_T_MIP_OPTFACE_RACE_MAX", 200usize, usize);
                        let mut have: Vec<Vec<(usize, f64)>> = (self.p.m..self.lp.num_rows()).map(|i| self.lp.row(i)).collect();
                        // `x` で候補にしたカットは除く
                        let cand_keys: crate::fixhash::HashSet<Vec<(usize, u64)>> = race_extra.iter().map(|(_, c, _)| c.iter().map(|&(j, a)| (j, a.to_bits())).collect()).collect();
                        let v = r.rows.lock().unwrap();
                        let mut add: Vec<(Vec<(usize, f64)>, f64, f64)> = Vec::new();
                        let mut nall = 0usize;
                        for (from, c, rhs) in v.iter() {
                            if *from == id || add.len() >= lim {
                                continue;
                            }
                            nall += 1;
                            let k: Vec<(usize, u64)> = c.iter().map(|&(j, a)| (j, a.to_bits())).collect();
                            if cand_keys.contains(&k) {
                                continue;
                            }
                            if have.iter().all(|h| cut_parallelism(c, h) <= maxpar) {
                                have.push(c.clone());
                                add.push((c.clone(), f64::NEG_INFINITY, *rhs));
                            }
                        }
                        drop(v);
                        let mut st_ok = true;
                        if !add.is_empty() {
                            let m_before = self.lp.num_rows();
                            for (c, _, rr) in &add {
                                self.add_to_pool(c, *rr);
                            }
                            self.add_cut_rows(&add);
                            let st = self.lp.solve(&SolveLimits { deadline: self.deadline, ..Default::default() });
                            if st != LpStatus::Optimal {
                                // 解けなければ足した行を外して解き直す
                                let mut remove = vec![false; self.lp.num_rows()];
                                for rr in remove.iter_mut().skip(m_before) {
                                    *rr = true;
                                }
                                self.delete_lp_rows(&remove);
                                let _ = self.lp.solve(&SolveLimits { deadline: self.deadline, ..Default::default() });
                                st_ok = false;
                            }
                        }
                        if self.params.verbose || env_str!("ENOMOTO_MIP_OPTFACE_RACE_LOG").is_some() {
                            eprintln!(
                                "MIP: cut round {round}: background copy {id} won: {nall} cut rows of the other copies, {} with parallelism <= {maxpar} added to the LP{}, obj {:.10e} -> {:.10e}",
                                add.len(),
                                if st_ok { "" } else { " (LP failed; removed)" },
                                prev_obj + p.offset,
                                self.lp.objective() + p.offset
                            );
                        }
                        if st_ok && !add.is_empty() {
                            if let Some(j) = &job {
                                j.share_used.fetch_add(add.len(), std::sync::atomic::Ordering::Relaxed);
                            }
                        }
                    }
                }
            }
            // 試作 `ENOMOTO_MIP_OPTFACE_PARCUTS` の `m`: 裏のカットの写しは決まったラウンド数だけ回して止まる (主がまとめて続ける)
            if let Some(cap) = job.as_ref().map(|j| j.round_cap.load(std::sync::atomic::Ordering::Relaxed)).filter(|&c| c > 0) {
                if round >= cap {
                    if self.params.verbose {
                        eprintln!("MIP: cut round {round}: background cuts: round cap {cap} reached (OPTFACE_PARCUTS m); stop");
                    }
                    cutstop = "bg_round_cap";
                    break;
                }
            }
            // `ENOMOTO_MIP_CUTSEL_PROBE` (既定 `rate`、`0` で外す。計測 23 で既定化): 外側の最初の根 (再スタートの前) の 0 ラウンド目の始め (時間の上限の判定の前)
            // で、既定の選び方 (50 本) と POOL の選び方 (HiGHS の点数、1000 本・平行度 0.1) のそれぞれで k ラウンド回して下界の伸びを比べ
            // ([`Solver::probe_cut_mode`]、終わったら LP と分離器の状態を戻す)、伸びの大きい方を以後の回し方 (時間の上限・本数・プールの戻し・
            // 年齢) ごと使う ([`Solver::probe_pool_on`])。既定を選んだら、最低のラウンド数を元に戻し、時間の上限の起点を比べにかかった時間だけ
            // 後ろにずらす (比べがなかったのと同じ判定になる)。固定費用のネットワーク型では比べない (既定のまま)。計測 15 では POOL が roll3000・
            // h80x6320d・binkar10_1・physiciansched6-2 で得、noswot・neos-960392・hypothyroid-k1・dcmulti で損で、どちらも同じ機械 4 回で再現した
            // (analysis/highstree_phys_20261024.md §9・§10)
            if round == 0 && probe_pending {
                let c0 = cap_clock_sep();
                let k = tunable!("ENOMOTO_T_MIP_CUTSEL_PROBE_ROUNDS", 6usize, usize).max(1);
                // `ENOMOTO_MIP_CUTSEL_PROBE_WORK` (下の `td_c`) が立っていて、規則を明示していなければ、伸びそのもの (同じラウンド数での伸び) で比べる。
                // nw04 の 4 本は手間の比 (`rate`) でも pool (伸び 477 対 551) を選んで根で再始動したが、伸びの比べでは default を選び根で解ける
                // (36.4 → 20.3 秒)。1 本は以前と同じ pool を選ぶ
                let rule = match env_str!("ENOMOTO_MIP_CUTSEL_PROBE") {
                    None if env_def!("ENOMOTO_MIP_CUTSEL_PROBE_WORK", "1").is_some() => "gain",
                    _ => env_def!("ENOMOTO_MIP_CUTSEL_PROBE", "rate").unwrap_or("1"),
                };
                let tol = 1e-6 * self.lp.objective().abs().max(1.0);
                // 早い打ち切り (`rate` のとき): 時間あたりの伸びの比が `ENOMOTO_T_MIP_CUTSEL_PROBE_RATIO` (3) 倍を超えるか、両方とも伸びが 0 なら
                // 決める。比べの合計時間の上限は全体の `ENOMOTO_T_MIP_CUTSEL_PROBE_TIME_FRAC` (0.05)。既定 3 (計測 23 で既定化)、0 で打ち切らない (§10 の形)
                let ratio = tunable!("ENOMOTO_T_MIP_CUTSEL_PROBE_RATIO", 3.0, f64);
                let tfrac = tunable!("ENOMOTO_T_MIP_CUTSEL_PROBE_TIME_FRAC", if ratio > 0.0 { 0.05 } else { 0.0 }, f64);
                let budget = if tfrac > 0.0 && self.params.frac_tl().is_finite() { tfrac * self.params.frac_tl() } else { f64::INFINITY };
                let t_probe0 = std::time::Instant::now();
                let deadline = t_probe0 + std::time::Duration::from_secs_f64(budget.min(1e6));
                // 試作 `ENOMOTO_MIP_TIMEDEP` の `c` (analysis/timedep_20261114.md): 伸びの速さ・合計の予算を時間でなく手間 (根の LP の反復を 1)
                // で数える。予算は `ENOMOTO_T_MIP_TIMEDEP_PROBE_WORK` (既定 5) 回分の根の LP
                // `ENOMOTO_MIP_CUTSEL_PROBE_WORK` (2026-12-04 から既定、`=0` で以前の形。analysis/speedup_20261204 の 6 節 B1・7 節): `c` と同じく手間で数える。
                // 時間で数えると、規則 `rate` (伸び ÷ 秒) と早い打ち切りが、スレッドの取り合いや機械の速さで変わる (nw04: 4 本で pool を選び、
                // 根の LP の値が 16862 → 16796 に下がって根で再始動した)。1 本の道筋も変わる (秒の代わりに手間で比べる)
                let td_c = super::timedep('c') || env_def!("ENOMOTO_MIP_CUTSEL_PROBE_WORK", "1").is_some();
                self.sep.tls.probe_work = (td_c, 0.0, tunable!("ENOMOTO_T_MIP_TIMEDEP_PROBE_WORK", 5.0, f64));
                // `ENOMOTO_MIP_CUTSEL_PROBE_SEPW` (既定、`=0`・`off` で以前の形。analysis/worse_dual2_20261212 の 5 節): 手間で数えるとき、比べの合計の時間の予算
                // (上の `budget` 秒) を手間の時計 ([`crate::ticks::total`]、分離・LP を含む。1 手間 ≒ 1 ns) でも見て、越えたら比べをやめる。
                // 比べの判断 (伸びの比べ・早い打ち切り) の手間は以前のまま (LP の反復 + 1 ラウンドに 0.05)。rail507 1T は密なカット (1 本の非零 24860) の
                // 分離が 1 ラウンド 6〜9 秒で、手間 1.1 / 予算 5 と数え、30 秒の予算を越えて 70 秒回っていた (壁時計の期限は手間で数えるときは見ない)。
                // 最初の形 (分離の手間を判断の手間に入れる) は berkel (根の LP 551 反復) で 1 ラウンドで予算が尽き、選びが pool → default に変わって
                // 根のカットの後の値が 1.799e6 → 1.677e6 に下がったのでやめた
                let sepw = td_c && budget.is_finite() && env_def!("ENOMOTO_MIP_CUTSEL_PROBE_SEPW", "1").is_some();
                self.sep.tls.probe_tk = if sepw { (probe_clock(), budget * 1e9) } else { (0.0, f64::INFINITY) };
                let probe_over = |me: &Self| if td_c { me.sep.tls.probe_work.1 >= me.sep.tls.probe_work.2 || me.probe_tk_over() } else { std::time::Instant::now() >= deadline };
                let rate = |g: f64, t: f64| g.max(0.0) / t.max(1e-3);
                let decisive = |a: (f64, f64), b: (f64, f64)| -> bool {
                    if ratio <= 0.0 {
                        return false;
                    }
                    if a.0 <= tol && b.0 <= tol {
                        return true;
                    }
                    let (ra, rb) = (rate(a.0, a.1), rate(b.0, b.1));
                    ra.max(rb) > ratio * ra.min(rb).max(1e-12)
                };
                let never = |_: usize, _: f64, _: f64| false;
                let mut early = "";
                // (勝った側の終わりの状態からループを続ける試作 `ENOMOTO_MIP_CUTSEL_PROBE_KEEP` は 2026-11-18 に削除)
                // `ENOMOTO_MIP_EFFFIX` の `r`: 1 ラウンドの比べの終わりの状態を残し、k ラウンドの比べはそこから続ける (手間で数えるときだけ)
                let reuse = td_c && ratio > 0.0 && k > 1 && super::efffix('r');
                let clq_r = |me: &Self| me.sep.tls.probe_clique_rows;
                let q0 = clq_r(self);
                // 試作 `ENOMOTO_MIP_CUTSEL_PROBE_ZEROKEEP` (既定では使わない、analysis/cutpipe_20261213 の (b) 節): 1 ラウンド目で両方の伸びが 0
                // (下の `decisive` の「両方 tol 以下」) で既定の側に決まったら、既定の側の 1 ラウンド目の終わりの状態を捨てずに、そこから周を続ける
                // (比べの後に同じラウンドをやり直さない。ns1116954 は比べの 1 ラウンドが根の LP 級で、両方の伸びが 0 だった)
                let zkeep = ratio > 0.0 && k > 1 && env_str!("ENOMOTO_MIP_CUTSEL_PROBE_ZEROKEEP").is_some_and(|v| v != "0");
                // 試作 `ENOMOTO_MIP_CUTSEL_PROBE_RESUME` ([`cutsel_probe_resume`]、既定は切): 勝った側の終わりの状態からループを続ける
                let presume = cutsel_probe_resume() && ratio > 0.0;
                // 勝った側を引き継ぐための、各側の最後の比べの終わりの状態 (既定の側, POOL の側)
                let mut fin: [Option<ProbeEnd<L::State>>; 2] = [None, None];
                let (mut hd, mut nd, ed) = self.probe_cut_mode(false, if ratio > 0.0 { 1 } else { k }, deadline, &never, reuse || zkeep || presume);
                let q1 = clq_r(self);
                let (mut hp, mut np, ep) = self.probe_cut_mode(true, if ratio > 0.0 { 1 } else { k }, deadline, &never, reuse || presume);
                let q2 = clq_r(self);
                // 1 ラウンド目の手間は記録の値そのもの (手間で数えるときの記録の 2 つ目は、そのラウンドの手間 = 0 + w。差を引き算で取るとビットがずれる)
                let mk = |e: Option<ProbeEnd<L::State>>, h: &[(f64, f64)], n: usize, q: usize| e.filter(|_| h.len() == 1).map(|end| ProbeResume { end, h0: h[0], nadd: n, w: h[0].1, clq: q });
                let mut res_d = mk(ed, &hd, nd, q1 - q0);
                let mut res_p = mk(ep, &hp, np, q2 - q1);
                // `ZEROKEEP` のためだけに残した状態は、k ラウンドの比べの続き (`EFFFIX` の `r`) には使わない (続きを使わないときの道筋を変えない)
                let mut zend: Option<ProbeEnd<L::State>> = if zkeep && !reuse { res_d.take().map(|r| r.end) } else { None };
                if ratio > 0.0 && k > 1 {
                    let first_ok = !hd.is_empty() && !hp.is_empty();
                    if first_ok && decisive(hd[0], hp[0]) {
                        early = "after round 1";
                    } else if probe_over(self) {
                        early = if td_c { "work budget" } else { "time budget" };
                    } else if first_ok && lose6_2_tie() && (hd[0].0 - hp[0].0).abs() <= tol + 1e-9 * hd[0].0.abs().max(hp[0].0.abs()) {
                        // 試作 `ENOMOTO_MIP_LOSE6_2_TIE` ([`lose6_2_tie`]): 1 ラウンド目の伸びが同じなら、両方を同じラウンド数
                        // (`ENOMOTO_T_MIP_LOSE6_2_TIE_ROUNDS`、既定 2) だけ回して比べ直す (時間の予算は比べの始めから元の
                        // `ENOMOTO_T_MIP_LOSE6_2_TIE_BUDGET` (既定 4) 倍)
                        let r2 = tunable!("ENOMOTO_T_MIP_LOSE6_2_TIE_ROUNDS", 2usize, usize).clamp(2, k);
                        let bmult = tunable!("ENOMOTO_T_MIP_LOSE6_2_TIE_BUDGET", 4.0, f64).max(1.0);
                        let dl2 = t_probe0 + std::time::Duration::from_secs_f64((bmult * budget).min(1e6));
                        self.sep.tls.lose6_2_probe_cap_mult = bmult;
                        let (hd2, nd2, _) = self.probe_cut_mode(false, r2, dl2, &never, false);
                        let (hp2, np2, _) = self.probe_cut_mode(true, r2, dl2, &never, false);
                        self.sep.tls.lose6_2_probe_cap_mult = 1.0;
                        (hd, nd, hp, np) = (hd2, nd2, hp2, np2);
                        early = if hd.len().min(hp.len()) < r2 { "tie, stopped early" } else { "tie" };
                    } else if first_ok
                        && env_def!("ENOMOTO_MIP_CUTSEL_PROBE_AFFORD", "1").is_some()
                        && (hd[0].1 + hp[0].1) * k as f64
                            > if td_c { (self.sep.tls.probe_work.2 - self.sep.tls.probe_work.1).max(0.0) } else { deadline.saturating_duration_since(std::time::Instant::now()).as_secs_f64() }
                    {
                        // `ENOMOTO_MIP_CUTSEL_PROBE_AFFORD` (treeclose 9.64 節。cand1119 (9.74 節) で既定にした、`0`・`off` で以前の動き): 1 ラウンド目の両側の時間から、k ラウンドの比べが
                        // 残りの予算に収まらないと見込めるときは、1 ラウンド目の値で決める (tbfp-network: 1 ラウンド 3〜6 秒、k ラウンドの比べに 31 秒使い、
                        // 片側が早く止まって結局 1 ラウンド目の値で比べていた)
                        early = "unaffordable";
                    } else if env_str!("ENOMOTO_MIP_CUTSEL_PROBE_POOLFIRST").is_some() {
                        // 試作 `ENOMOTO_MIP_CUTSEL_PROBE_POOLFIRST` (treeclose 9.64 節、既定では使わない): k ラウンドの比べで POOL の側を先に回し、
                        // 既定の側は POOL の側のラウンド数を超えたら (比べに使えないので) 止める。比べは両方がそろったラウンド数の値で行うので、
                        // 既定の側だけ先に k ラウンド回すと、POOL の側が早く止まったときに余りが無駄になる (tbfp-network: 既定の側 5 ラウンド 31.6 秒、
                        // POOL の側 1 ラウンドで止まり、比べは 1 ラウンド目の値)
                        let (hp2, np2, _) = self.probe_cut_mode(true, k, deadline, &never, false);
                        let hp_ref = hp2.clone();
                        let stop = move |r: usize, g: f64, t: f64| r + 1 >= hp_ref.len() || decisive((g, t), hp_ref[r]);
                        let (hd2, nd2, _) = self.probe_cut_mode(false, k, deadline, &stop, false);
                        (hd, nd, hp, np) = (hd2, nd2, hp2, np2);
                        early = if hd.len() < k { "default stopped early" } else { "full" };
                    } else {
                        // `ENOMOTO_MIP_EFFFIX_CHECK`: 続きの形と前の形 (1 ラウンド目からやり直す) の両方を回して比べ、前の形の結果を使う
                        // (手間とクリークの行の数は、両方の前の値に戻してから前の形を回す)
                        let check = reuse && super::efffix_check();
                        let mut run = |me: &mut Self, pool: bool, stop: &dyn Fn(usize, f64, f64) -> bool, rs: Option<ProbeResume<L::State>>, fin: &mut Option<ProbeEnd<L::State>>| -> (Vec<(f64, f64)>, usize) {
                            if rs.is_none() {
                                let (h, n, e) = me.probe_cut_mode(pool, k, deadline, stop, presume);
                                *fin = e;
                                return (h, n);
                            }
                            if !check {
                                let (h, n, e) = me.probe_cut_mode_r(pool, k, deadline, stop, presume, rs);
                                *fin = e;
                                return (h, n);
                            }
                            let (pw, pq) = (me.sep.tls.probe_work, clq_r(me));
                            let (hn, nn, _) = me.probe_cut_mode_r(pool, k, deadline, stop, false, rs);
                            let (pw_n, pq_n) = (me.sep.tls.probe_work, clq_r(me));
                            me.sep.tls.probe_work = pw;
                            me.sep.tls.probe_clique_rows = pq;
                            let (ho, no, _) = me.probe_cut_mode(pool, k, deadline, stop, false);
                            let same = ho.len() == hn.len()
                                && ho.iter().zip(&hn).all(|(a, b)| a.0.to_bits() == b.0.to_bits() && a.1.to_bits() == b.1.to_bits())
                                && no == nn
                                && me.sep.tls.probe_work.1.to_bits() == pw_n.1.to_bits()
                                && clq_r(me) == pq_n;
                            super::efffix_report('r', same, &|| format!("cut selection probe (pool {pool}): cuts {no} / {nn}, work {} / {}, clique rows {} / {}, rounds {:?} / {:?}", me.sep.tls.probe_work.1, pw_n.1, clq_r(me), pq_n, ho, hn));
                            (ho, no)
                        };
                        let (fd, fp) = fin.split_at_mut(1);
                        let (hd2, nd2) = run(self, false, &never, res_d.take(), &mut fd[0]);
                        let hd_ref = hd2.clone();
                        let stop = move |r: usize, g: f64, t: f64| r < hd_ref.len() && decisive(hd_ref[r], (g, t));
                        let (hp2, np2) = run(self, true, &stop, res_p.take(), &mut fp[0]);
                        (hd, nd, hp, np) = (hd2, nd2, hp2, np2);
                        early = if hp.len() < k { "pool stopped early" } else { "full" };
                    }
                }
                // `RESUME`: k ラウンドの比べを回さずに 1 ラウンド目で決まったなら、1 ラウンド目の終わりの状態を引き継ぐ。
                // 同点の比べ直し・POOL を先に回す形 (どちらも試作) で決まったときは引き継がない (終わりの状態を残していない)
                let fin_ok = presume && matches!(early, "" | "after round 1" | "work budget" | "time budget" | "unaffordable" | "pool stopped early" | "full");
                if presume && fin[0].is_none() && fin[1].is_none() {
                    fin[0] = zend.take().or_else(|| res_d.take().map(|r| r.end));
                    fin[1] = res_p.take().map(|r| r.end);
                }
                // 両方がそろっている同じラウンド数の値で比べる
                let m = hd.len().min(hp.len());
                let (d_def, t_def) = if m > 0 { hd[m - 1] } else { (0.0, 0.0) };
                let (d_pool, t_pool) = if m > 0 { hp[m - 1] } else { (0.0, 0.0) };
                let (n_def, n_pool) = (nd, np);
                // `ENOMOTO_T_MIP_CUTSEL_PROBE_MIN_GAIN` = g (既定 1e-6、計測 23 で既定化。0 で外す): POOL の伸びが g x max(1, |根の LP|) 以下なら既定を選ぶ
                // (drayage-25-23 では両方の伸びが ±1.5e-11 で、`rate` が誤差で POOL を選び 10 -> 26 秒 (ALT=NS のとき) になっていた)
                let min_gain = tunable!("ENOMOTO_T_MIP_CUTSEL_PROBE_MIN_GAIN", 1e-6, f64) * self.lp.objective().abs().max(1.0);
                // 試作 `ENOMOTO_MIP_CUTSEL_PROBE_TIE_FEWER` (既定では使わない): 比べたラウンドでの伸びが同じ (差が許容誤差以内) なら、
                // 時間あたりの伸び (`rate`) ではなく、そのラウンドまでに足したカットが少ない側を選ぶ (本数が同じなら今まで通り)。
                // 伸びが同じとき `rate` は 1 ラウンドの時間 (0.7 秒前後で 0.01〜0.05 秒の差) の揺れで決まる
                // (nw04: PARALLEL_INT の有無・種で default 4 本 / pool 1 本の同点が入れ替わり、default では根が 16852 で止まる。analysis/parint2_20261113.md)
                // 診断 `ENOMOTO_MIP_CUTSEL_PROBE_TIE_LOG`: 同点かどうかと両側の本数を (詳しい表示でなくても) 標準エラーに出す (TIE_FEWER の有無によらない)
                let tie_log = env_str!("ENOMOTO_MIP_CUTSEL_PROBE_TIE_LOG").is_some();
                let tie_counts = if m > 0 && (d_def - d_pool).abs() <= tol + 1e-9 * d_def.abs().max(d_pool.abs()) {
                    {
                        let h = &self.sep.tls.probe_nadd_hist;
                        h[0].get(m - 1).copied().zip(h[1].get(m - 1).copied())
                    }
                } else {
                    None
                };
                let tie_fewer = match tie_counts {
                    Some((a, b)) if a != b && env_str!("ENOMOTO_MIP_CUTSEL_PROBE_TIE_FEWER").is_some_and(|v| v != "0") => Some(b < a),
                    _ => None,
                };
                if let (Some(tf), true) = (tie_fewer, self.params.verbose) {
                    eprintln!("MIP: cut selection probe: tie at {m} rounds, the side with fewer cuts -> {}", if tf { "pool" } else { "default" });
                }
                let pick_pool = d_pool > min_gain
                    && tie_fewer.unwrap_or_else(|| match rule {
                        // 時間あたりの伸び
                        "rate" => d_pool / t_pool.max(1e-3) > d_def / t_def.max(1e-3) + 1e-12,
                        _ => d_pool > d_def + tol,
                    });
                if self.params.verbose && ratio > 0.0 {
                    eprintln!("MIP: cut selection probe: compared at {m} rounds ({early}), probe wall {:.2}s (budget {budget:.1}s)", t_probe0.elapsed().as_secs_f64());
                    if env_str!("ENOMOTO_MIP_DET_DIAG").is_some() {
                        eprintln!("DET_DIAG ticks after the cut selection probe: {:?}", crate::ticks::raw());
                    }
                }
                // 診断 `ENOMOTO_MIP_DEBUG_CUTSEL_FORCE=pool|default` (analysis/lpstrong_20261218 の 10 節): 比べの結果に代えて選び方を決める (切り分け用)
                let pick_pool = match env_str!("ENOMOTO_MIP_DEBUG_CUTSEL_FORCE") {
                    Some("pool") => true,
                    Some("default") => false,
                    _ => pick_pool,
                };
                CUT_PROBE_CHOICE.update(|_| if pick_pool { 2 } else { 1 });
                if super::dyncount::on() {
                    let h = |v: &[(f64, f64)]| v.iter().map(|&(g, t)| format!("[{g:.12e},{t:.6e}]")).collect::<Vec<_>>().join(",");
                    let (tk0, tkb) = self.sep.tls.probe_tk;
                    eprintln!(
                        "DYNPROBE {{\"k\":{k},\"ratio\":{ratio},\"early\":\"{early}\",\"def\":[{}],\"pool\":[{}],\"work\":{:.6e},\"budget\":{:.6e},\"tk\":{:.6e},\"tkbudget\":{:.6e},\"tol\":{tol:.6e},\"mingain\":{min_gain:.6e},\"pick\":{}}}",
                        h(&hd),
                        h(&hp),
                        self.sep.tls.probe_work.1,
                        self.sep.tls.probe_work.2,
                        crate::ticks::total() - tk0,
                        if tkb.is_finite() { tkb } else { 1e300 },
                        pick_pool as u8
                    );
                }
                if td_c && self.params.verbose {
                    eprintln!("MIP: TIMEDEP c: probe work {:.3} of budget {:.1} (root LP {} iters)", self.sep.tls.probe_work.1, self.sep.tls.probe_work.2, self.root_lp_iters);
                }
                self.sep.tls.probe_work = (false, 0.0, f64::INFINITY);
                self.sep.tls.probe_tk = (0.0, f64::INFINITY);
                if tie_log && ratio > 0.0 {
                    eprintln!("CUTSEL_TIE: tie {} rounds {m} gain {d_def:.6e} / {d_pool:.6e} cuts {:?} time {t_def:.3} / {t_pool:.3} -> {}{}", tie_counts.is_some(), tie_counts, if pick_pool { "pool" } else { "default" }, if tie_fewer.is_some() { " (fewer)" } else { "" });
                }
                if self.params.verbose {
                    eprintln!("MIP: cut selection probe ({k} rounds): default {n_def} cuts gain {d_def:.6e} ({t_def:.2}s), pool {n_pool} cuts gain {d_pool:.6e} ({t_pool:.2}s) -> {} (rule {rule}, probe {:.2}s in total, {:.2}s)", if pick_pool { "pool" } else { "default" }, t_def + t_pool, self.start.elapsed().as_secs_f64());
                }
                // 診断 `ENOMOTO_MIP_DEBUG_CUTSEL_PROBE` の値に `x` があれば、比べの判定を出したところで処理を終える (比べだけを多くの問題で集めるため)
                if env_str!("ENOMOTO_MIP_DEBUG_CUTSEL_PROBE").is_some_and(|v| v.contains('x')) {
                    eprintln!("MIP: CUTSEL_PROBE_DIAG: exit after the probe");
                    std::process::exit(0);
                }
                // `RESUME`: 勝った側の終わりの状態に戻し、そのラウンドの数だけ進める (比べのラウンドをループの始めでやり直さない)
                let mut resumed = false;
                if fin_ok {
                    if let Some(e) = fin[pick_pool as usize].take() {
                        let nr = e.rounds;
                        self.probe_restore(e);
                        round_ctr += nr;
                        resumed = true;
                        if self.params.verbose {
                            eprintln!("MIP: cut selection probe: resumed from the {} side's {nr} round(s) (CUTSEL_PROBE_RESUME)", if pick_pool { "pool" } else { "default" });
                        }
                    }
                }
                if pick_pool {
                    // 回し方も POOL に合わせる (ループの始めに決めた時間の上限の数え方・最低のラウンド数・広げる規則)
                    // (`ENOMOTO_MIP_CUTSEL_PROBE_ALT` では挙げた部品だけ)
                    if self.rch_part('T') {
                        cap_base = t_loop0;
                        min_rounds = rmcut!("ENOMOTO_T_MIP_CUT_MIN_ROUNDS", 8usize, 0, usize);
                    } else {
                        min_rounds = min_rounds0;
                        cap_base += cap_clock_sep() - c0;
                        self.psplit_cap_reset();
                    }
                    if self.rch_part('W') {
                        widen_on = false;
                    }
                } else {
                    min_rounds = min_rounds0;
                    cap_base += cap_clock_sep() - c0;
                    self.psplit_cap_reset();
                    // `ZEROKEEP`: 1 ラウンド目で両方の伸びが 0 で決まったときだけ、既定の側の 1 ラウンド目の終わりの状態から続ける
                    let zero = m == 1 && early == "after round 1" && hd[0].0 <= tol && hp[0].0 <= tol;
                    if zkeep && zero && !resumed {
                        if let Some(e) = zend.take().or_else(|| res_d.take().map(|r| r.end)) {
                            let nr = e.rounds;
                            self.probe_restore(e);
                            round_ctr += nr;
                            if self.params.verbose {
                                eprintln!("MIP: cut selection probe: both gains zero after round 1; kept the default side's {nr} round(s) (ZEROKEEP)");
                            }
                        }
                    }
                }
            }
            // 試作 `ENOMOTO_MIP_CLIQUE_CUTS=probe` (課題 CLIQFB): 0 ラウンド目の始め (カットの選び方の比べの後) に、クリークカットの
            // あり・なしで k ラウンドずつ回して比べ、勝った側の終わりの状態からループを続ける ([`Self::clique_probe`])
            if round == 0 && clique_probe_pending && job.is_none() && self.snap.is_none() && self.sep.cut_cont.is_none() && !self.time_up() {
                clique_probe_pending = false;
                let c0 = cap_clock_sep();
                self.sep.tls.probe_sep0 = None;
                let (on, nr) = self.clique_probe();
                // `probe_r` で使わない (比べの状態を捨てた) ときは、時間の上限の起点を比べにかかった時間だけ後ろにずらす (比べがなかったのと同じ判定)
                if !on && nr == 0 && matches!(clique_cuts_mode(), Some("probe_r") | Some("probe_f")) {
                    cap_base += cap_clock_sep() - c0;
                    self.psplit_cap_reset();
                }
                // `probe_f` (`probe_r` に足す形): 使わないと決めたら判定を既定の fallback に任せる (ループの後で [`Self::clique_fallback_trial`])。
                // 使わない問題の道筋は比べの時間を除いて既定と同じになる (既定の fallback の試しは衝突グラフを作って残すので、`probe_r` の
                // 「グラフを捨てる」だけでは既定と同じにならない。mas76・rout は `probe_r` の使わない判定で種 1〜3 とも遅かった)
                if !on && clique_cuts_mode() == Some("probe_f") {
                    self.smat.clique_auto = None;
                    clique_fb = true;
                } else if self.params.restarts == 0 {
                    CLIQUE_AUTO_FIRST.with(|c| c.set(Some(on)));
                }
                round_ctr += nr;
            }
            // 試作 `ENOMOTO_MIP_PSPLIT`: 拡張の LP は手間の予算を別に持つので、根のカットの時間の上限には数えない (b1c1s1 では 4 秒の上限を使い切っていた)
            if let Some(st) = self.smat.psplit.as_mut() {
                cap_base += std::mem::take(&mut st.cap_used);
            }
            let now = cap_clock_sep();
            let now = if env_str!("ENOMOTO_MIP_SEP_COUNT_CPU").is_some() { now + self.sstat.sep_par_cpu } else { now };
            // `ENOMOTO_MIP_CUT_AGG` の `e` (単独の試作 `ENOMOTO_MIP_CUT_EXTEND` は 2026-11-18 に削除): 根のカットの時間の上限に来ても、直近 3 ラウンドの目的値の伸びが
            // (3 ラウンドに満たなければ回った分) |目的値| の `ENOMOTO_T_MIP_CUT_EXTEND_MIN_GAIN` 倍 (既定 1e-3) 以上なら、上限を全体の `ENOMOTO_T_MIP_CUT_EXTEND_STEP`
            // (0.05) ずつ、合わせて `ENOMOTO_T_MIP_CUT_EXTEND_MAX` (0.3) まで延ばす。延ばした後は面の頂点での分離 (LP を 2 回解く)
            // を止める。また最初から、1 回の LP の時間の上限で止まった LP は外さずに解き続ける (削除した試作 `ENOMOTO_MIP_CUT_LP_CONTINUE` と同じ)。
            // physiciansched6-2 (同値の代入の後) では根のカットが 1 ラウンド 1〜2 秒で 48587 -> 49124 (10 ラウンド) と伸び続けるが、
            // 既定の上限 (全体の 10%) で 1〜2 ラウンドで止まっていた
            if extend_on && now - cap_base > time_cap && !self.time_up() && !phase2 && !stopped(&job) && time_cap + 1e-9 < extend_max {
                let k = ext_hist.len();
                let obj = self.lp.objective();
                // `ENOMOTO_T_MIP_CUT_EXTEND_WIN` (既定 3): 伸びを見るラウンドの数。physiciansched6-2 では 2〜3 ラウンド伸びない平らな所
                // (48633・48757) の後でまた伸びる (HiGHS も同じ) ので、3 ラウンドでは平らな所で止まる回がある
                let w = (k.saturating_sub(1)).min(tunable!("ENOMOTO_T_MIP_CUT_EXTEND_WIN", 3usize, usize).max(1));
                if w >= 1 && ext_hist[k - 1] - ext_hist[k - 1 - w] >= tunable!("ENOMOTO_T_MIP_CUT_EXTEND_MIN_GAIN", 1e-3, f64) * obj.abs().max(1.0) {
                    let step = tunable!("ENOMOTO_T_MIP_CUT_EXTEND_STEP", 0.05, f64) * self.params.frac_tl();
                    time_cap = (time_cap + step).max(0.0).min(extend_max);
                    CUT_EXTENDED.with(|c| c.set(true));
                    if self.params.verbose {
                        eprintln!("MIP: cut round {round}: still improving ({:.6e} in {w} rounds); root cut time cap extended to {time_cap:.1}s", ext_hist[k - 1] - ext_hist[k - 1 - w]);
                    }
                }
            }
            // 診断のログ (振る舞いは変えない): 根のカットの時間の上限の判定に使う時計 (このスレッドの CPU 時間) と上限。
            // neos-960392 では 2 ラウンド目の後の判定が 6.0 秒の上限の際にあり、3 ラウンド目を回すかどうかが回ごとに変わって、
            // 根の RENS の出発点の頂点 (最適値を出すか) を分けていた (analysis/neos960392_20261101.md の 1 節)
            if self.params.verbose && !self.params.submip && job.is_none() && round > 0 {
                eprintln!(
                    "MIP: cut round {round}: root cut time cap check: clock {:.3}s of cap {time_cap:.2}s (min rounds {min_rounds}){}",
                    now - cap_base,
                    if now - cap_base > time_cap && round >= min_rounds { " -> stop" } else { "" }
                );
            }
            if self.params.verbose && job.is_none() && phase2 && now - t_loop0 > phase2_deadline && !heavy && !determ_job {
                eprintln!("MIP: cut round {round}: phase 2 time cap reached ({:.3}s of {phase2_deadline:.3}s, {loop_iters} LP iters, {work_rounds} rounds) -> stop", now - t_loop0);
            }
            // 試作 `ENOMOTO_MIP_CUTMARG` (既定オフ、analysis/deep_chromatic_20261203 の 8 節、親の決めた形 C): 回りの限界の効率で止める。
            // 得は、暫定解 z があれば φ = (z − lb) / max(|z|, 1) の減り (`alns_rates` と同じ物差し、根では開いたノードの重み 1)、無ければ
            // 下界の相対の上がり Δlb / max(|lb|, 1)。手間は手間の時計 ([`crate::ticks::total`])。直前の回りの効率 (得 ÷ 手間) が、それより前の
            // 回り (根の LP の後から) の平均の効率 (得の合計 ÷ 手間の合計) 以下なら止める (得が全部 0 でも止まる)。最低の回り数は使わない
            // (時間の上限は残す)。暫定解が回りの途中で出たら、それまでの記録を捨てて物差しを φ に替える
            let min_rounds = if cutmarg_on() && job.is_none() && !self.params.submip { 0 } else { min_rounds };
            if cutmarg_on() && job.is_none() && !self.params.submip && !self.time_up() {
                let tk = crate::ticks::total();
                let lb = self.lp.objective() + self.p.offset;
                let z = self.incumbent.as_ref().map(|(z, _)| *z);
                let val = |lb: f64| match z {
                    Some(z) => -((z - lb) / z.abs().max(1.0)).max(0.0),
                    None => lb,
                };
                match cutmarg.prev {
                    Some((lb0, tk0, z0)) if z0 == z => {
                        let gain = match z {
                            Some(_) => (val(lb) - val(lb0)).max(0.0),
                            None => ((lb - lb0) / lb0.abs().max(1.0)).max(0.0),
                        };
                        let cost = (tk - tk0).max(1.0);
                        let e = gain / cost;
                        // `t` (限界値定理の形、親の直し 2026-12-03): 平均を「根の LP の後からの得の合計 ÷ 求解の始め (前処理を含む) からの手間」にする
                        // (前処理・根の LP の手間はパッチに着くまでの移動の時間。それを含めた全体の平均の率を、この回りの限界の率が下回ったら止める)。
                        // 手間の時計 ([`crate::ticks::total`]) はこのスレッドの始めからの和で、ソルバーの仕事は前処理から数える
                        let avg = if cutmarg_travel() { Some(cutmarg.sum.0 / tk0.max(1.0)) } else { (cutmarg.sum.1 > 0.0).then(|| cutmarg.sum.0 / cutmarg.sum.1) };
                        let stop = avg.is_some_and(|a| e <= a);
                        if self.params.verbose {
                            eprintln!(
                                "MIP: cut round {round}: CUTMARG gain {gain:.3e} cost {cost:.3e} efficiency {e:.3e} vs average {} ({}){}",
                                avg.map_or("-".to_string(), |a| format!("{a:.3e}")),
                                if z.is_some() { "phi" } else { "relative bound" },
                                // (`t` では平均は求解の始めからの手間で割ったもの)
                                if stop { " -> stop" } else { "" }
                            );
                        }
                        cutmarg.sum.0 += gain;
                        cutmarg.sum.1 += cost;
                        if stop {
                            cutstop = "cutmarg";
                            break;
                        }
                    }
                    _ => {
                        cutmarg.sum = (0.0, 0.0);
                    }
                }
                cutmarg.prev = Some((lb, tk, z));
            }
            // `CUTHARD`: 上限を越えたら 1 ラウンド目の後は最低の回り数を待たない
            let min_rounds = if cut_hard { min_rounds.min(1) } else { min_rounds };
            // `ENOMOTO_MIP_CUTFLAT` の `a` (既定): 上限を越えた後、直前のラウンドで目的値が動かなかったら最少のラウンド数を待たない
            let min_rounds = if cs_outer && cutflat('a') && ext_hist.len() >= 2 && now - cap_base > time_cap && round >= 1 && {
                let k = ext_hist.len();
                ext_hist[k - 1] <= ext_hist[k - 2] + 1e-9 * ext_hist[k - 1].abs().max(1.0)
            } {
                if self.params.verbose && round < min_rounds {
                    eprintln!("MIP: cut round {round}: CUTFLAT a: root cut time cap reached ({:.3}s of {time_cap:.2}s) and the last round did not move the objective -> stop", now - cap_base);
                }
                0
            } else {
                min_rounds
            };
            // 試作 `ENOMOTO_MIP_CUTFLAT` の `g` (FKBv の案 A、cutgap README 7 節): 上限を越えても、直前のラウンドの速さ (上がり ÷ 秒) が
            // ループの始めからの平均の速さ以上なら上限で止めない (延ばす方向にだけ効く。ほかの止め方はそのまま)
            let cap_hold = cs_outer && cutflat('g') && now - cap_base > time_cap && ext_hist.len() >= 2 && {
                let k = ext_hist.len();
                let tiny = 1e-9 * ext_hist[k - 1].abs().max(1.0);
                let rate = (ext_hist[k - 1] - ext_hist[k - 2]) / (ext_t[k - 1] - ext_t[k - 2]).max(1e-6);
                let avg = (ext_hist[k - 1] - ext_hist[0]) / (ext_t[k - 1] - ext_t[0]).max(1e-6);
                let hold = ext_hist[k - 1] - ext_hist[k - 2] > tiny && rate >= avg;
                if self.params.verbose {
                    eprintln!("MIP: cut round {round}: CUTFLAT g: past the root cut time cap ({:.3}s of {time_cap:.2}s), last round rate {rate:.3e}/s vs loop average {avg:.3e}/s -> {}", now - cap_base, if hold { "continue" } else { "cap" });
                }
                hold
            };
            // 試作 `ENOMOTO_MIP_CUTPROG` ([`cutprog`]): 上限を越えても、直近のラウンドで伸びていれば上限で止めない
            let cp_stop: Option<&'static str> = (cp_on && now - cap_base > time_cap).then(|| {
                if cutprog('n') {
                    return cutprog_n(&ext_hist, &ext_t, now, cp_half, self.start.elapsed().as_secs_f64(), t_loop_wall.elapsed().as_secs_f64(), self.params.frac_tl());
                }
                let k = ext_hist.len();
                let eps = tunable!("ENOMOTO_T_MIP_CUTPROG_EPS", 1e-4, f64);
                let from = k.saturating_sub(tunable!("ENOMOTO_T_MIP_CUTPROG_WIN", 5usize, usize)).max(1);
                let prog = (from..k).any(|i| ext_hist[i] - ext_hist[i - 1] > eps * ext_hist[i].abs().max(1.0));
                if !prog {
                    "prog_flat"
                } else if phase2 && cutprog('2') {
                    "prog_phase2"
                } else if now - self.cpu0 > cp_half {
                    "prog_half"
                } else if self.start.elapsed().as_secs_f64() > cp_half {
                    "prog_wall"
                } else {
                    ""
                }
            });
            if let (Some(why), true) = (cp_stop, self.params.verbose) {
                eprintln!(
                    "MIP: cut round {round}: CUTPROG: past the root cut time cap ({:.3}s of {time_cap:.2}s, {:.3}s of {cp_half:.2}s from the start) -> {}",
                    now - cap_base,
                    now - self.cpu0,
                    match why {
                        "" => "continue",
                        "prog_flat" => "cap (no recent progress)",
                        "prog_phase2" => "cap (phase 2)",
                        "prog_even" => "cap (as much work without a rise as before the last rise)",
                        "prog_half" => "cap (half of the time limit)",
                        _ => "cap (wall guard)",
                    }
                );
            }
            let cap_hold = cap_hold || cp_stop == Some("");
            // 試作 `ENOMOTO_MIP_NESTHS` の `p`: 打ち切り値のないサブ MIP は、直前のラウンドの上がり ÷ 手間が、支度の手間も含めた平均を下回ったら止める
            // (ループの中だけの平均では、最初のラウンドが大きいのでほぼ必ず 2 回で止まり、irish の根の被約費用が解を失った)
            if self.params.submip && self.nest_cut_ok() && ext_hist.len() >= 3 && self.nest_on('p') {
                let k = ext_hist.len();
                let rate = (ext_hist[k - 1] - ext_hist[k - 2]) / (ext_t[k - 1] - ext_t[k - 2]).max(1e-9);
                let avg = (ext_hist[k - 1] - ext_hist[0]) / (nest_setup + ext_t[k - 1] - ext_t[0]).max(1e-9);
                if !(rate >= avg && avg > 0.0) {
                    cutstop = "nesths_rate";
                    break;
                }
            }
            // 同じく `u`: 平均の率が最大だった所までの手間 (支度を含む) と同じだけ使っても更新がなければ止める
            if self.params.submip && self.nest_cut_ok() && ext_hist.len() >= 3 && self.nest_on('u') {
                let at = |i: usize| nest_setup + ext_t[i] - ext_t[0];
                let rate = |i: usize| (ext_hist[i] - ext_hist[0]) / at(i).max(1e-9);
                let last = ext_hist.len() - 1;
                let best = (1..=last).fold(1, |b, i| if rate(i) >= rate(b) { i } else { b });
                if !(rate(best) > 0.0) || at(last) >= 2.0 * at(best) {
                    cutstop = "nesths_twice";
                    break;
                }
            }
            if cut_hard && self.params.verbose && now - cap_base > time_cap && round >= 1 && round < min_rounds0 {
                eprintln!("MIP: cut round {round}: CUTHARD: root cut time cap reached ({:.3}s of {time_cap:.2}s) before the minimum rounds {min_rounds0} -> stop", now - cap_base);
            }
            if self.time_up() || (now - cap_base > time_cap && round >= min_rounds && !cap_hold) || (phase2 && now - t_loop0 > phase2_deadline && !heavy && !determ_job) || stopped(&job) || cont_stop {
                cutstop = if self.time_up() { "time_limit" } else if now - cap_base > time_cap && round >= min_rounds && !cap_hold { cp_stop.unwrap_or("time_cap") } else if phase2 && now - t_loop0 > phase2_deadline && !heavy && !determ_job { "phase2_time" } else { "stopped" };
                break;
            }
            if phase2 && td_p && !heavy && !determ_job && cut_work(loop_iters, work_rounds) > p2_work_cap {
                if self.params.verbose {
                    eprintln!("MIP: cut round {round}: TIMEDEP p: phase 2 work cap reached ({:.3} of {p2_work_cap:.3}) -> stop", cut_work(loop_iters, work_rounds));
                }
                cutstop = "phase2_work_cap";
                break;
            }
            // `ENOMOTO_T_MIP_CUT_WORK_CAP`: 手間の上限
            if work_cap > 0.0 && round >= min_rounds {
                let work = loop_iters as f64 / wnorm as f64 + work_round * work_rounds as f64;
                if self.params.verbose && round > 0 {
                    eprintln!("MIP: cut round {round}: root cut work cap check: work {work:.3} ({loop_iters} LP iters, {work_rounds} rounds) of cap {work_cap:.3}{}", if work > work_cap { " -> stop" } else { "" });
                }
                if work > work_cap {
                    cutstop = "work_cap";
                    break;
                }
            }
            // 試作 `ENOMOTO_MIP_CUTLEN` (既定では使わない。analysis/featconst_20261118/cutlen): 外側の根のループで、1 ラウンド目から
            // `ENOMOTO_T_MIP_CUTLEN_AT` (8) ラウンド目の始めまでの時計 (時間の上限と同じ時計、既定では手間) から r = 1 ラウンドの手間 ÷ 根の LP の手間
            // を数え (0 ラウンド目は選び方の比べなどで重いので除く)、ラウンドの上限を `LO + (HI − LO) × σ(K (ln r − ln R0))`
            // (LO 8・HI は `ENOMOTO_T_MIP_CUT_ROUNDS`・R0 `ENOMOTO_T_MIP_CUTLEN_R0` 1・K 4) まで下げる (上げはしない。本数を広げる・第 2 段階などの延長はそのまま)。
            // 1〜7 ラウンドの r は qnet1 0.45・fiber 0.7・neos17 0.75・p200x1188c 0.7 (8 ラウンドで速い)、exp-1-500-5-5 1.0・h80x6320d 1.3・
            // neos-911970 2.4・neos-3381206-awhea 2.6
            if cutlen_on && round == 1 {
                cutlen_c1 = Some(now - cap_base);
            }
            if cutlen_on && !cutlen_done && round == cutlen_at && round > 1 {
                cutlen_done = true;
                let unit = if super::ticks_on('w') { self.root_lp_ticks * 1e-9 } else { self.root_lp_secs };
                if let (Some(c1), true) = (cutlen_c1, unit > 0.0) {
                    let r = ((now - cap_base) - c1).max(0.0) / (round - 1) as f64 / unit;
                    let lo = tunable!("ENOMOTO_T_MIP_CUTLEN_LO", 8.0, f64);
                    let hi = tunable!("ENOMOTO_T_MIP_CUT_ROUNDS", 25usize, usize) as f64;
                    let s = 1.0 / (1.0 + (-tunable!("ENOMOTO_T_MIP_CUTLEN_K", 4.0, f64) * (r.max(1e-12).ln() - tunable!("ENOMOTO_T_MIP_CUTLEN_R0", 1.0, f64).ln())).exp());
                    let mut target = (lo + (hi - lo) * s).round() as usize;
                    // 値に `s` (例 `1s`): まだ強く伸びている (第 2 段階へ進む `CUT_STRONG_AUTO` と同じ判定: 根の LP からの伸びが
                    // `ENOMOTO_T_MIP_CUT_STRONG_FRAC` × |目的値| 以上、直近 5 ラウンドの伸びがその `ENOMOTO_T_MIP_CUT_STRONG_RECENT` 倍以上) なら縮めない。
                    // tr12-30 (r 0.58) は 8 ラウンド目でも 1 ラウンドに 1 割近く伸びていて、上限 10 で早く第 2 段階に入り (第 2 段階の時間の上限は
                    // 第 1 段階の 3 倍なので短い)、M の 2 種で 1.47・1.40 倍遅くなった (analysis/featconst_20261118/cutlen/README.md の (5))
                    if cutlen_strong {
                        let (hist, kh) = if strong_win5 { (&round_obj, round_obj.len()) } else { (&obj_hist, obj_hist.len()) };
                        let strong_now = kh > 5 && {
                            let (z0, z1) = (cut_lp0 + p.offset, hist[kh - 1] + p.offset);
                            let gain = z1 - z0;
                            z0.is_finite()
                                && gain >= tunable!("ENOMOTO_T_MIP_CUT_STRONG_FRAC", 0.3, f64) * z0.abs().max(z1.abs()).max(1.0)
                                && hist[kh - 1] - hist[kh - 6] >= tunable!("ENOMOTO_T_MIP_CUT_STRONG_RECENT", 0.01, f64) * gain
                        };
                        if strong_now {
                            target = target.max(hi as usize);
                        }
                    }
                    if self.params.verbose {
                        eprintln!("MIP: cut round {round}: CUTLEN: r {r:.3} (sigmoid {s:.3}) -> round limit {max_rounds} -> {}", target.min(max_rounds));
                    }
                    max_rounds = max_rounds.min(target);
                    // 上限がこのラウンドに届いていれば、このラウンドを回さずに止める (`ENOMOTO_T_MIP_CUT_ROUNDS` = LO と同じラウンド数にする)
                    if round >= max_rounds {
                        cutstop = "cutlen";
                        break;
                    }
                }
            }
            self.sstat.bg_cut_rounds = round_ctr;
            // 試作 `ENOMOTO_T_MIP_CLIQUE_FB_SECOND_ROUNDS` = r (> 0、既定 0 = 上限なし): clique の fallback で続ける 2 回目のループを r ラウンドまでにする
            // (根の時間の増えを抑える)
            let second_cap = tunable!("ENOMOTO_T_MIP_CLIQUE_FB_SECOND_ROUNDS", 0usize, usize);
            if second_cap > 0 && job.is_none() && CLIQUE_FB_SECOND.with(|c| c.get()) && round >= second_cap {
                if self.params.verbose {
                    eprintln!("MIP: cut round {round}: clique fallback second loop round cap {second_cap} -> stop");
                }
                cutstop = "clique_second_cap";
                break;
            }
            // `ENOMOTO_T_MIP_CLIQUE_FB_EARLY` = k (> 0): fallback の判定を、k ラウンド回っても目的値がまったく動かないときは
            // k ラウンド目で行い、使うならこのループの続きで clique カットを加える (drayage-25-23 では clique なしの 6 ラウンドに
            // 6.5 秒かかる)。ここで使わないと決まらなければループの後でもう一度判定する
            if clique_sig_adapt && job.is_none() && round == tunable!("ENOMOTO_T_MIP_CLIQUE_SIG_ADAPT_ROUND", 3usize, usize) {
                clique_sig_adapt = false;
                let prev = CLQFB_HIST.with(|h| {
                    let h = h.borrow();
                    if h.len() >= 2 { h[h.len() - 2] } else { first_obj }
                });
                self.clique_sig_adapt(root_iters, prev);
            }
            // 試作 `ENOMOTO_MIP_PRIMAL` の `c` (C3): 暫定解がない (FJ の質の悪い解だけか、暫定解と LP の値の差 / max(1, |暫定解|) が
            // `ENOMOTO_T_MIP_PRIMAL_MID_GAP` (0.1) を超える) まま、このループの LP の反復が根の LP の反復の `ENOMOTO_T_MIP_PRIMAL_MID_K` (5) 倍
            // (最低 `ENOMOTO_T_MIP_PRIMAL_MID_MIN_ITERS` (2000) 反復) を超えたら、今の LP 解で RENS を 1 回、主のスレッドで回す (HiGHS は根の
            // 分離のラウンドの合間に RENS を回し、neos-873061 では 40 秒・neos-3216931-puriri では 55 秒に最初の良い解を出す。当方はループの後)
            if primal_mid && job.is_none() && round >= 1 {
                let need = (tunable!("ENOMOTO_T_MIP_PRIMAL_MID_K", 5.0, f64) * root_iters as f64).max(tunable!("ENOMOTO_T_MIP_PRIMAL_MID_MIN_ITERS", 2000.0, f64));
                let obj = self.lp.objective();
                let poor = match self.incumbent.as_ref() {
                    None => true,
                    Some((z, _)) => self.fj_poor() || (z - obj) / z.abs().max(1.0) > tunable!("ENOMOTO_T_MIP_PRIMAL_MID_GAP", 0.1, f64),
                };
                if loop_iters as f64 > need && poor {
                    primal_mid = false;
                    let x = self.lp.col_values();
                    let (keep_done, keep_par) = (self.noinc_rens_done, self.parallel_submips);
                    self.parallel_submips = false;
                    let t0 = std::time::Instant::now();
                    let z0 = self.incumbent.as_ref().map(|(z, _)| *z);
                    let found = self.rens(&x);
                    (self.noinc_rens_done, self.parallel_submips) = (keep_done, keep_par);
                    if self.params.verbose {
                        eprintln!(
                            "MIP: cut round {round}: PRIMAL c: RENS in the cut loop (loop LP {loop_iters} iters > {need:.0}): found {found}, incumbent {z0:?} -> {:?} ({:.2}s)",
                            self.incumbent.as_ref().map(|(z, _)| *z),
                            t0.elapsed().as_secs_f64()
                        );
                    }
                }
            }
            let fb_early = tunable!("ENOMOTO_T_MIP_CLIQUE_FB_EARLY", 0usize, usize);
            if clique_fb && fb_early > 0 && round == fb_early && job.is_none() && self.lp.objective() - first_obj <= 1e-9 * self.lp.objective().abs().max(1.0) {
                self.sep.tls.clqfb_loop = (lp_tot, loop_iters, nrounds);
                if self.clique_fallback_trial(root_iters, first_obj) {
                    if self.params.restarts == 0 {
                        CLIQUE_AUTO_FIRST.with(|c| c.set(Some(true)));
                    }
                    self.smat.clique_auto = Some(true);
                    clique_fb = false;
                    stall = 0;
                }
            }
            // 試作 `ENOMOTO_MIP_CUTVERT` ([`cutvert_mode`]、analysis/cutrobust_20261124): 分離の前に、最適面の上で整数列の分数の度合いが
            // 増える頂点へ目的値を変えずに移る (双対退化のラウンドだけ)
            if !self.params.submip && cutvert_mode().is_some() && self.mpsep_width() > 0 && !self.time_up() {
                self.cutvert_move(round);
            }
            let x = self.lp.col_values();
            if self.fractional(&x).is_empty() {
                cutstop = "lp_integral";
                break;
            }
            // 試作 `ENOMOTO_MIP_IBYLD` ([`super::ibyld`]): 前のラウンドで足した行が今の LP で張り付いているかを数える (分離の前)
            if super::ibyld::on() && !self.params.submip {
                self.ibyld_observe();
            }
            if lpcut_on {
                lpcut_tk = crate::ticks::total() + sep_par_ticks();
            }
            let t_sep = std::time::Instant::now();
            let t_round0 = t_sep;
            let cf_round = super::solver::LapClock::start(cf_det);
            // `ENOMOTO_T_MIP_FACE_MAX_CUTS` = k (> 0): 面の頂点からのカットは別枠で最大 k 本選ぶ (今の頂点のカットとは
            // 競わせない)。0 なら同じ枠で選ぶ。40 問: 0 (既定) 19 問 27.70、10 は 17 問 28.14、25 は 17 問 27.83 (rout・neos5 が
            // 時間切れ、mik-250 47.9 -> 33-40 秒)。既定では使わない
            let face_quota = tunable!("ENOMOTO_T_MIP_FACE_MAX_CUTS", 0usize, usize);
            self.sep.sep_pass = round;
            self.sep.sep_adapt.ran = 0;
            // `ENOMOTO_MIP_SEPSTAT`: 分離器ごとの計測 ([`super::seplearn`])
            let sl_on = self.sep.sl.stat && !self.params.submip && (job.is_none() || super::rlt::on());
            if sl_on {
                self.sep.sl.begin_call(false);
            }
            if super::sepalloc::active() && !self.params.submip && job.is_none() {
                super::sepalloc::begin_round(&self.sep.sl.st[0], self.lp.objective() + p.offset, self.params.verbose);
            }
            // 試作 `ENOMOTO_MIP_HEUR1T` の `r` ([`super::solver::heur1t`]): ラウンドの初めの LP の被約費用を lurking bound としてためる
            if (super::solver::heur1t('r') || (super::solver::nesths('r') && self.incumbent.is_none())) && !self.params.submip && job.is_none() && self.snap.is_none() {
                self.heur1t_collect_lurking();
            }
            // 診断 (`ENOMOTO_MIP_CUTSTOP_LOG`、analysis/sepalloc_20261121/): ラウンドの初めの LP の値とループの手間 (同じ手間での伸びの比べ用)
            if !self.params.submip && job.is_none() && env_str!("ENOMOTO_MIP_CUTSTOP_LOG").is_some_and(|v| v != "0") {
                // (analysis/cutstop_20261122: LP の行の数と非零・全体の手間も出す。ラウンドの損の見積り用)
                let nr = self.lp.num_rows();
                let nnz: usize = (0..nr).map(|i| self.lp.row(i).len()).sum();
                eprintln!(
                    "CUTTK round {round} obj {:.10e} tk {:.0} rows {nr} nnz {nnz} total_tk {:.0} secs {:.3}",
                    self.lp.objective() + p.offset,
                    super::sepalloc::loop_ticks(),
                    crate::ticks::total_with_diag(),
                    self.start.elapsed().as_secs_f64()
                );
            }
            // 診断 (`ENOMOTO_MIP_DEBUG_SEP_AT=<接頭辞>`、analysis/slow2_20261117): 外側の最初の根の 0 ラウンド目に、ほかのソルバー (計装した HiGHS) の
            // 各ラウンドの LP 解 `<接頭辞>_r<k>.txt` (1 行 1 値、この問題と同じ列の番号) を k = 0, 1, ... の順に読み、その点で分離器を回した候補を
            // `<接頭辞>_e<k>.txt` (`ENOMOTO_MIP_DEBUG_DUMP_CANDS` と同じ形) に書く。動きは変えない (候補は捨てる)
            if round == 0 && !self.params.submip && job.is_none() && self.params.restarts == 0 {
                if let Some(pre) = env_str!("ENOMOTO_MIP_DEBUG_SEP_AT") {
                    for k in 0.. {
                        let Ok(txt) = std::fs::read_to_string(format!("{pre}_r{k}.txt")) else { break };
                        let xk: Vec<f64> = txt.lines().filter_map(|l| l.trim().parse().ok()).collect();
                        if xk.len() != x.len() {
                            eprintln!("MIP: SEP_AT: {pre}_r{k}.txt has {} values, expected {}; stop", xk.len(), x.len());
                            break;
                        }
                        let (c1, c2) = self.separate_face_split(&xk, false);
                        let out: String = c1.iter().chain(c2.iter()).map(|c| format!("{} {:.6e} {:.17e} {}\n", c.src, c.efficacy, c.rhs, c.coefs.iter().map(|(j, a)| format!("{j}:{a:.17e}")).collect::<Vec<_>>().join(" "))).collect();
                        let _ = std::fs::write(format!("{pre}_e{k}.txt"), out);
                        eprintln!("MIP: SEP_AT: point {k}: {} candidates", c1.len() + c2.len());
                    }
                }
            }
            // `ENOMOTO_MIP_FACEEFF` (既定) ([`faceeff_on`]): 今の頂点と面の頂点の分離の手間を分けて数える
            let fe = faceeff_on() && !self.params.submip && !self.sep.face_off_loop;
            let (fe_tk0, fe_face0) = (faceeff_clock(), self.sstat.face_ticks);
            // 数え `ENOMOTO_MIP_DYNCOUNT` のカットの値の部 ([`super::dyncount_cuts`]): 分離の前の状態を写しておく
            super::dyncount_cuts::tk("begin");
            // 診断 `ENOMOTO_MIP_TKSCAN` の区切り: 次の区切りで開き直す
            let mut _lap = super::tkscan::span("root_cuts/sep");
            let dcc_st = if job.is_none() && pipe_spec.is_none() { self.dcc_begin(false, round) } else { None };
            let (mut cands, mut fcands) = match pipe_spec.take() {
                Some((c1, c2)) => {
                    let n0 = c1.len() + c2.len();
                    let (c1, c2) = (cutpipe_refilter(c1, &x), cutpipe_refilter(c2, &x));
                    pipe_cnt.0 += 1;
                    pipe_cnt.1 += n0;
                    pipe_cnt.2 += c1.len() + c2.len();
                    if self.params.verbose && env_str!("ENOMOTO_MIP_CUTPIPE_LOG").is_some() {
                        eprintln!("MIP: cut round {round}: CUTPIPE: {} of {n0} look-ahead candidates violated at the new point", c1.len() + c2.len());
                    }
                    if cutpipe == Some('r') && !(c1.is_empty() && c2.is_empty()) {
                        pipe_r_round = true;
                        (c1, c2)
                    } else {
                        let (mut a, mut b) = self.separate_face_split(&x, false);
                        a.extend(c1);
                        b.extend(c2);
                        (a, b)
                    }
                }
                // 比べの直後の 0 ラウンド目は、比べの 1 ラウンド目と同じ点なので分離し直さない ([`ProbeSep0`]。`clique_probe` が動いたら上で捨てる)
                None if round == 0 => self.sep0_or_separate(&x, false, "main"),
                None => self.separate_face_split(&x, false),
            };
            super::dyncount_cuts::tk("sep");
            let fe_face_tk = self.sstat.face_ticks - fe_face0;
            let fe_cur_tk = (faceeff_clock() - fe_tk0 - fe_face_tk).max(0.0);
            let mut dcc_res = dcc_st.map(|s| self.dcc_sep(s, &x, round, &[&cands, &fcands]));
            super::dyncount_cuts::tk("sep_end");
            _lap = super::tkscan::span("root_cuts/pick");
            // 面の頂点の候補の鍵 (右辺と係数のビット列から。選ばれたカットのうち面の頂点からのものを数える)
            let fe_key = |c: &Candidate| -> u64 {
                use std::hash::{Hash, Hasher};
                let mut h = std::collections::hash_map::DefaultHasher::new();
                c.rhs.to_bits().hash(&mut h);
                for (j, a) in c.coefs.iter() {
                    j.hash(&mut h);
                    a.to_bits().hash(&mut h);
                }
                h.finish()
            };
            let fe_keys: (crate::fixhash::HashSet<u64>, crate::fixhash::HashSet<u64>) = if fe && fe_face_tk > 0.0 && !fcands.is_empty() {
                (fcands.iter().map(fe_key).collect(), cands.iter().map(fe_key).collect())
            } else {
                Default::default()
            };
            // `ENOMOTO_MIP_SEPALLOC` の `a`: 飛ばした分離器があって候補が 1 本もなければ、全部を倍率 1 で動かしてやり直す (飛ばしたせいで
            // 「候補なし」でループが止まらないように。試しの 203 問で no_cands の止まりが 9 -> 35 問に増えた)
            if cands.is_empty() && fcands.is_empty() && super::sepalloc::run_all_if_skipped() {
                (cands, fcands) = self.separate_face_split(&x, false);
            }
            if sl_on {
                self.sl_after_separate(&[&cands, &fcands]);
            }
            // 試作 `ENOMOTO_MIP_MPSEP`: 今の頂点 x* のほかの点 (最適面の上の別の頂点、x* と内点を結ぶ線分上の点) でも分離して候補に足す
            // 足した点の候補は `mp_cands` に分けておく (値に `P` を含まなければカットプールに入れない。`q` でなければ選択の前に候補に混ぜる)
            let mut mp_cands: Vec<Candidate> = Vec::new();
            // 絞った形: `g` は最適面が広い (被約費用 0 の非基底の数 ≥ 元の行の数 × `ENOMOTO_T_MIP_MPSEP_GATE_R` (0.5))
            // ラウンドだけ (広くなくなったら残りは止める)、`s` は前のラウンドで目的値が相対 `ENOMOTO_T_MIP_MPSEP_STALL_EPS` (1e-4) 以下しか上がらなかったラウンドだけ
            let mp_go = match &mpsep {
                Some(f) if !mp_off => {
                    let obj = self.lp.objective();
                    let eps = tunable!("ENOMOTO_T_MIP_MPSEP_STALL_EPS", 1e-4, f64);
                    let stalled = mp_last_obj.is_some_and(|o| obj - o <= eps * obj.abs().max(1.0));
                    if let (Some(o), true, true) = (mp_last_obj, f.contains('s'), dcc_res.is_some()) {
                        let d = (obj - o) / obj.abs().max(1.0);
                        super::dyncount_cuts::tally(super::dyncount_cuts::MP_STALL_EPS, false, stalled && d > 0.5 * eps, !stalled && d <= 2.0 * eps);
                    }
                    mp_last_obj = Some(obj);
                    let mut go = !f.contains('s') || stalled;
                    if go && f.contains('g') {
                        let w = self.mpsep_width();
                        let th = tunable!("ENOMOTO_T_MIP_MPSEP_GATE_R", 0.5, f64) * p.m as f64;
                        if dcc_res.is_some() {
                            let narrow = |r: f64| (w as f64) < r;
                            super::dyncount_cuts::tally(super::dyncount_cuts::MP_GATE_R, false, narrow(0.5 * th) != narrow(th), narrow(2.0 * th) != narrow(th));
                        }
                        if (w as f64) < th {
                            mp_off = true;
                            go = false;
                        }
                        if self.params.verbose && (mp_off || mp_stats.0 == 0) {
                            eprintln!("MIP: cut round {round}: mpsep gate: optimal face width {w} (threshold {th:.0}, {} rows) -> {}", p.m, if mp_off { "narrow; stop" } else { "wide" });
                        }
                    }
                    go
                }
                _ => false,
            };
            // 期限を過ぎていれば別の点の分離もしない (下でこのラウンドを捨てる)
            let mp_go = mp_go && !(sep_deadline(self.deadline).is_some_and(|d| std::time::Instant::now() >= d) || crate::cancel::halt_requested());
            let dcc_mp0 = (mp_go && dcc_res.as_ref().is_some_and(|r| r.shadow)).then(|| self.dcc_save(false));
            // 診断 `ENOMOTO_MIP_MPSEP_LOG` (既定は切、解き方は変えない。analysis/rootwaste_20261226 の 14 節): mpsep を回したラウンドに印を出す
            // (回す前の目的値、足した点・候補の数、mpsep の秒と手間)。そのラウンドの伸びは、続く `cut round {round}: ... obj` の行と比べて読む
            let mp_log = (mp_go && self.params.verbose && env_str!("ENOMOTO_MIP_MPSEP_LOG").is_some()).then(|| (self.lp.objective() + p.offset, mp_stats.5, crate::ticks::total()));
            let mp_pts: Vec<Vec<f64>> = match &mpsep {
                Some(f) if mp_go => self.mpsep_extra(f, &x, round, &mut mp_cands, &mut mp_center, &mut mp_center_tried, &mut mp_stats),
                _ => Vec::new(),
            };
            if let Some((o0, s0, t0)) = mp_log {
                eprintln!(
                    "MIP: cut round {round}: MPSEP_ROUND obj before {o0:.10e}, points {}, extra candidates {}, secs {:.4}, ticks {:.4e}",
                    mp_pts.len(),
                    mp_cands.len(),
                    mp_stats.5 - s0,
                    crate::ticks::total() - t0
                );
            }
            let mp_quota = mpsep.as_ref().is_some_and(|f| f.contains('q'));
            // 数えの影: 点を動かす入れ替えの数・点の数を変えて別の点の分離を回し直す (結果は下の別枠の選びで比べる)
            let dcc_mp: Vec<(usize, usize, Vec<Candidate>, Vec<Vec<f64>>)> = match (&mpsep, dcc_mp0) {
                (Some(f), Some(s0)) if mp_quota => self.dcc_mpsep(f, s0, &x, round),
                _ => Vec::new(),
            };
            if mpsep.as_ref().is_some_and(|f| f.contains('P')) {
                for c in &mp_cands {
                    self.add_cand_to_pool(&c.coefs, c.rhs);
                }
            }
            // 分離の間に求解の期限を過ぎたら、このラウンドを捨てて抜ける (ラウンドの頭の `time_up` で抜けるのと同じ状態)。
            // 裏のカットの求解のラウンド (rail507 で 1 回 3〜9 秒) の候補のプールへの追加・選択が期限の後も回り、主がその終わりを
            // 待って時間の上限を 5 秒過ぎていた (analysis/overrun_crypt_20261101.md)
            if sep_deadline(self.deadline).is_some_and(|d| std::time::Instant::now() >= d) || crate::cancel::halt_requested() {
                if self.params.verbose {
                    eprintln!("MIP: cut round {round}: the time limit passed during the separation ({:.2}s); round dropped", t_sep.elapsed().as_secs_f64());
                }
                cutstop = "sep_deadline";
                break;
            }
            // `ENOMOTO_MIP_CUTSEL_FACE_ANCHOR` (実験的): 面の頂点からのカットの効き目はその頂点で測ったもので、今の LP 解は
            // 切らないことがある。それが最良のスコアになると、質の閾値 (最良の 50%) で今の頂点を切るカットが全部落ち、
            // 選んだ面のカットを足しても LP が動かず (効いていないので外され、次のラウンドでまた選ばれる) 停滞判定で止まる
            // (roll3000: 今の解での活動量 0.068 の x818 + x831 <= 1 が効き目 0.38 で毎ラウンド 1 本だけ選ばれる)。
            // 1: 質の閾値の基準 (最良のスコア) を今の頂点の候補だけで決める。2: 加えて面の候補の効き目を今の解で測り直し、
            // 今の解を切らないものは捨てる
            let face_anchor = if self.params.submip || face_quota > 0 { 0 } else { tunable!("ENOMOTO_MIP_CUTSEL_FACE_ANCHOR", 0usize, usize) };
            if face_anchor >= 2 {
                fcands.retain_mut(|c| {
                    let act: f64 = c.coefs.iter().map(|(j, v)| v * x[j]).sum();
                    let norm = c.coefs.iter().map(|(_, v)| v * v).sum::<f64>().sqrt();
                    c.efficacy = (act - c.rhs) / norm.max(1e-300);
                    act - c.rhs > 1e-6 * (1.0 + c.rhs.abs()) && c.efficacy >= 1e-5
                });
            }
            let anchor = if face_anchor >= 1 {
                let cnorm = p.cost.iter().map(|c| c * c).sum::<f64>().sqrt();
                cands.iter().filter(|c| !c.forced).map(|c| cut_score(c, p, cnorm)).fold(None, |m: Option<f64>, v| Some(m.map_or(v, |m| m.max(v))))
            } else {
                None
            };
            let mut face_cands: Vec<Candidate> = Vec::new();
            if face_quota > 0 {
                face_cands = fcands;
            } else {
                cands.extend(fcands);
            }
            // 再スタート前のカットをプールで引き継いだとき (`ENOMOTO_MIP_RESTART_CUTS_TO_POOL`): プールで違反しているものも候補にする
            // `ENOMOTO_MIP_SYM_CUTS`: 前のラウンドのカットの像 (プールにある) で違反しているものも候補にする
            // `ENOMOTO_MIP_SYMAVG`: 前のラウンドで選んだカットの平均 (`=1` は必ず入れる、`=v` は今の解を破るときだけ候補)
            if !avg_pending.is_empty() {
                for (c, r) in std::mem::take(&mut avg_pending) {
                    let act: f64 = c.iter().map(|&(j, a)| a * x[j]).sum();
                    let nrm = c.iter().map(|&(_, a)| a * a).sum::<f64>().sqrt().max(1e-12);
                    let eff = (act - r) / nrm;
                    let forced = symavg == Some('1');
                    if forced || (eff > 1e-4 && act - r > 1e-6 * (1.0 + r.abs())) {
                        avg_added += 1;
                        cands.push(Candidate { coefs: c.into(), rhs: r, efficacy: eff, forced, src: sepprof::SRC_POOL, sub: 0, kind: 0 });
                    }
                }
            }
            // 試作 `ENOMOTO_MIP_LINPRE` の `b`: LP の解が破る学んだ行を候補に足す (破れの判定はカットの溜めと同じ。選ぶかは既存のカット選択に任せる)
            if !linpre_pending.is_empty() {
                let mut offered = 0usize;
                // 安全網: 今の暫定解 (この問題の実行可能な解) を破る行は捨てて数える (正しい行は破らない)
                if let Some((_, xi)) = self.incumbent.as_ref() {
                    let before = linpre_pending.len();
                    linpre_pending.retain(|(c, r)| c.iter().map(|&(j, a)| a * xi[j]).sum::<f64>() <= r + 1e-6 * (1.0 + r.abs()));
                    super::linpre::note_check(0, (before - linpre_pending.len()) as u64);
                }
                for (c, r) in std::mem::take(&mut linpre_pending) {
                    let act: f64 = c.iter().map(|&(j, a)| a * x[j]).sum();
                    let nrm = c.iter().map(|&(_, a)| a * a).sum::<f64>().sqrt().max(1e-12);
                    let eff = (act - r) / nrm;
                    if eff > 1e-4 && act - r > 1e-6 * (1.0 + r.abs()) {
                        offered += 1;
                        // 診断 `ENOMOTO_MIP_LINPRE_XSOL`: 既知の解 (元の列の順) で候補を確かめる
                        if let Some(f) = env_str!("ENOMOTO_MIP_LINPRE_XSOL") {
                            let xs: Vec<f64> = std::fs::read_to_string(f).unwrap_or_default().lines().filter_map(|l| l.trim().parse().ok()).collect();
                            if xs.len() == p.n {
                                let a: f64 = c.iter().map(|&(j, v)| v * xs[j]).sum();
                                let inb = c.iter().all(|&(j, _)| xs[j] >= p.col_lo[j] - 1e-6 && xs[j] <= p.col_up[j] + 1e-6);
                                eprintln!("LINPRE xsol root: candidate act at the known solution {a:.6e} rhs {r:.6e} (cut off {}), in the box {inb}, len {}", a > r + 1e-6 * (1.0 + r.abs()), c.len());
                            }
                        }
                        cands.push(Candidate { coefs: c.into(), rhs: r, efficacy: eff, forced: false, src: sepprof::SRC_POOL, sub: super::linpre::SUB, kind: 0 });
                    } else {
                        linpre_pending.push((c, r));
                    }
                }
                super::linpre::note(offered, 0);
            }
            // 試作 `ENOMOTO_MIP_LPCUT`: ここまでの分離の手間を数え、`s`・`h` なら LP の解を狙った矛盾の式を候補に足す (`q` は別の枠)
            let mut lpcut_extra: Vec<Candidate> = Vec::new();
            if lpcut_on {
                self.sep.lpcut.credit(crate::ticks::total() + sep_par_ticks() - lpcut_tk, stall > 0 || intobj_stall > 0 || cands.is_empty());
                if lpcut_same {
                    let new = self.lpcut_cands(&x).into_iter().map(|(c, r, eff)| Candidate { coefs: c.into(), rhs: r, efficacy: eff, forced: false, src: sepprof::SRC_POOL, sub: super::lpcut::SUB, kind: 0 });
                    if lpcut_q {
                        lpcut_extra.extend(new);
                    } else {
                        cands.extend(new);
                    }
                }
            }
            // 試作 `ENOMOTO_MIP_LRNCUT` ([`super::lrncut`]): 学んだ 0-1 の節で今の LP 解を切るものを候補に足す (主の根だけ)
            if super::lrncut::cut_on() && job.is_none() && !self.params.submip {
                for (c, r, eff) in self.lrncut_cands(&x) {
                    cands.push(Candidate { coefs: c.into(), rhs: r, efficacy: eff, forced: false, src: sepprof::SRC_POOL, sub: super::lrncut::SUB, kind: 0 });
                }
            }
            if !sym_pool.is_empty() {
                for (eff, k) in self.pool_violated(&x) {
                    if !sym_pool.contains(&k) {
                        continue;
                    }
                    let (c, r, _) = &self.cut_pool[k];
                    cands.push(Candidate { coefs: c.to_vec().into(), rhs: *r, efficacy: eff, forced: false, src: sepprof::SRC_POOL, sub: 0, kind: 0 });
                }
            }
            if ((self.params.restarts > 0 && env_str!("ENOMOTO_MIP_RESTART_CUTS_TO_POOL").is_some()) || ((env_str!("ENOMOTO_MIP_CUTSEL_HIGHS_POOL").is_some() || self.pool_part('P')) && !self.cutsel_guard_fc())) && round < tunable!("ENOMOTO_T_MIP_ROOT_POOL_ROUNDS", if self.pool_part('P') { 1000usize } else { 5 }, usize) && env_str!("ENOMOTO_MIP_NO_ROOT_POOL").is_none() {
                for (eff, k) in self.pool_violated(&x) {
                    let (c, r, _) = &self.cut_pool[k];
                    cands.push(Candidate { coefs: c.to_vec().into(), rhs: *r, efficacy: eff, forced: false, src: sepprof::SRC_POOL, sub: 0, kind: 0 });
                }
            }
            // 試作 `ENOMOTO_MIP_OPTFACE_PARCUTS` の `s`: 他の写し (別の頂点から始めた) が作ったカットを `ENOMOTO_T_MIP_OPTFACE_SHARE_EVERY`
            // (既定 2) ラウンドごとに読み、今の LP の点で破られているものを効き目の大きい順に `ENOMOTO_T_MIP_OPTFACE_SHARE_MAX` (既定 20) 本まで
            // 候補に足す (LP にそのまま入れず、既定の選び方 (効き目・平行度・本数の上限) に任せる)
            share_keys.clear();
            // `x`: 勝ったときに集めた負けた写しのカットを、このラウンドの候補に足す (1 回だけ)
            for (eff, c, r) in race_extra.drain(..) {
                share_keys.insert(c.iter().map(|&(j, a)| (j, a.to_bits())).collect());
                cands.push(Candidate { coefs: c.into(), rhs: r, efficacy: eff, forced: false, src: sepprof::SRC_POOL, sub: 0, kind: 0 });
            }
            if let Some((sh, id)) = job.as_ref().and_then(|j| j.share.lock().unwrap().clone()) {
                let every = tunable!("ENOMOTO_T_MIP_OPTFACE_SHARE_EVERY", 2usize, usize).max(1);
                let due = if share_gated {
                    let w = tunable!("ENOMOTO_T_MIP_OPTFACE_SHARE_STALL", 2usize, usize).max(1);
                    let eps = tunable!("ENOMOTO_T_MIP_OPTFACE_SHARE_EPS", 1e-6, f64);
                    let k = obj_hist.len();
                    round >= tunable!("ENOMOTO_T_MIP_OPTFACE_SHARE_START", 5usize, usize) && k > w && obj_hist[k - 1] - obj_hist[k - 1 - w] <= eps * obj_hist[k - 1].abs().max(1.0)
                } else {
                    round > 0 && round % every == 0
                };
                if due {
                    let lim = tunable!("ENOMOTO_T_MIP_OPTFACE_SHARE_MAX", if share_gated { 5usize } else { 20 }, usize);
                    let mut got: Vec<(f64, Vec<(usize, f64)>, f64)> = Vec::new();
                    {
                        let v = sh.cuts.lock().unwrap();
                        for (from, c, r) in v[share_cursor..].iter() {
                            if *from == id {
                                continue;
                            }
                            let act: f64 = c.iter().map(|&(j, a)| a * x[j]).sum();
                            let norm = c.iter().map(|&(_, a)| a * a).sum::<f64>().sqrt();
                            let eff = (act - r) / norm.max(1e-300);
                            if act - r > 1e-6 * (1.0 + r.abs()) && eff >= 1e-5 {
                                got.push((eff, c.clone(), *r));
                            }
                        }
                        share_cursor = v.len();
                    }
                    got.sort_by(|a, b| b.0.total_cmp(&a.0));
                    got.truncate(lim);
                    if let Some(j) = &job {
                        j.share_in.fetch_add(got.len(), std::sync::atomic::Ordering::Relaxed);
                    }
                    for (eff, c, r) in got {
                        let k: Vec<(usize, u64)> = c.iter().map(|&(j, a)| (j, a.to_bits())).collect();
                        // 受け取ったカットは送り返さない (`g`)
                        share_pub.insert(k.clone());
                        share_keys.insert(k);
                        cands.push(Candidate { coefs: c.into(), rhs: r, efficacy: eff, forced: false, src: sepprof::SRC_POOL, sub: 0, kind: 0 });
                    }
                }
            }
            // 試作 `ENOMOTO_MIP_MPSEP`: 候補の効き目を、x* だけでなく全部の点での効き目 (最大、値に `u` を含めば正の部分の和) にする。
            // x* を切る候補の最良の点数を質の閾値の基準にする (x* を切らない候補だけが採られて LP が動かなくなるのを避ける)
            let mut mp_anchor: Option<f64> = None;
            // `q`: x* での既定の選択はそのまま (候補も効き目も変えない) にし、別枠で、全部の点での効き目の順に
            // `ENOMOTO_T_MIP_MPSEP_EXTRA` (既定 10) 本まで足す候補 (足した点の候補と、x* の候補の全部。効き目は全部の点での値)
            let mut mp_extra_pool: Vec<Candidate> = Vec::new();
            let dcc_mp_base: Vec<Candidate> = if dcc_mp.is_empty() { Vec::new() } else { cands.iter().filter(|c| !c.forced).cloned().collect() };
            // (点を足さなかったラウンドでは何もしない。前の版は `q` のとき点がなくても x* の候補から別枠を足していた)
            if mp_pts.is_empty() {
                // 何もしない
            } else if mp_quota {
                mp_extra_pool = std::mem::take(&mut mp_cands);
                mp_extra_pool.extend(cands.iter().filter(|c| !c.forced).cloned());
            } else {
                cands.append(&mut mp_cands);
            }
            if !mp_pts.is_empty() && mpsep.as_ref().is_some_and(|f| !f.contains('p')) {
                let sum = mpsep.as_ref().is_some_and(|f| f.contains('u'));
                let cnorm = p.cost.iter().map(|c| c * c).sum::<f64>().sqrt();
                let target = if mp_quota { &mut mp_extra_pool } else { &mut cands };
                for c in target.iter_mut().filter(|c| !c.forced) {
                    let norm = c.coefs.iter().map(|(_, a)| a * a).sum::<f64>().sqrt().max(1e-300);
                    let ev = |pt: &[f64]| (c.coefs.iter().map(|(j, a)| a * pt[j]).sum::<f64>() - c.rhs) / norm;
                    let e0 = ev(&x);
                    let (mut emax, mut esum) = (e0, e0.max(0.0));
                    for pt in &mp_pts {
                        let e = ev(pt);
                        emax = emax.max(e);
                        esum += e.max(0.0);
                    }
                    c.efficacy = if sum { esum } else { emax };
                    if e0 > 1e-6 && !mp_quota {
                        let sc = cut_score(c, p, cnorm);
                        mp_anchor = Some(mp_anchor.map_or(sc, |m: f64| m.max(sc)));
                    }
                }
                target.retain(|c| c.forced || c.efficacy > 1e-6);
            }
            let ncands = cands.len() + face_cands.len();
            if ncands == 0 && lpcut_extra.is_empty() {
                if self.params.verbose && job.is_some() {
                    eprintln!("MIP: cut round {round}: background cuts: no candidates; stop");
                }
                cutstop = "no_cands";
                break;
            }
            let dbg_sep = env_str!("ENOMOTO_MIP_DEBUG_SEP").is_some() && !self.params.submip;
            // 試作 `ENOMOTO_MIP_POOLBACK` の `r` ([`super::poolback`]): 破られたプールのカットを必ず入れる (同じものが候補にあれば候補の側を除く)
            if poolback_ok && super::poolback::has('r') {
                let viol = self.pool_violated(&x);
                if !viol.is_empty() {
                    let keys: crate::fixhash::HashSet<u64> = viol.iter().map(|&(_, k)| self.pool_hash[k]).collect();
                    let n0 = cands.len();
                    cands.retain(|c| c.forced || !keys.contains(&pool_key_of(&c.coefs, c.rhs)));
                    if self.params.verbose {
                        eprintln!("MIP: POOLBACK r: round {round}: {} violated pool cuts put first ({} of them also candidates)", viol.len(), n0 - cands.len());
                    }
                    for (eff, k) in viol {
                        let (c, r, _) = &self.cut_pool[k];
                        cands.push(Candidate { coefs: c.to_vec().into(), rhs: *r, efficacy: eff, forced: true, src: sepprof::SRC_POOL, sub: 0, kind: 0 });
                    }
                }
            }
            let t_sel0 = std::time::Instant::now();
            if !self.params.submip {
                self.age_pool();
            }
            // 候補はすべてカットプールに入れる (選択で落ちたものも、ノードで違反すれば使う)
            // 試作 `ENOMOTO_MIP_POOL_TAB` (既定では使わない。analysis/dualeq2_20261113.md): 選択で落ちた tableau 行の候補をプールに入れない。
            // `x` = すべて、`d` = 非零が `ENOMOTO_T_MIP_POOL_TAB_MAXLEN` (100) を超えるものだけ。binkar10_1 は DUALEQ や停滞の尺度 (`u`) で
            // 根のループが長くなると、1 本 約 300 非零の tableau 行の候補 (根では 1 本も採られない) でプールが上限 (20 万非零) まで埋まり、
            // 木のノードが約 2 倍になる
            // (cand1118 で既定 `x` にした。`0`・`off` で 0.1.7 までの動き)
            let pool_tab = env_def!("ENOMOTO_MIP_POOL_TAB", "x");
            let tab_maxlen = if pool_tab.is_some_and(|v| v.contains('x')) { 0 } else if pool_tab.is_some_and(|v| v.contains('d')) { tunable!("ENOMOTO_T_MIP_POOL_TAB_MAXLEN", 100usize, usize) } else { usize::MAX };
            if !self.params.submip && env_str!("ENOMOTO_MIP_POOL_SELECTED_ONLY").is_none() {
                for c in cands.iter().chain(face_cands.iter()) {
                    if c.src % sepprof::SRC_FACE == sepprof::SRC_TAB && c.coefs.len() > tab_maxlen {
                        continue;
                    }
                    self.add_cand_to_pool(&c.coefs, c.rhs);
                }
            }
            let pool_secs = t_sel0.elapsed().as_secs_f64();
            if prof {
                sepprof::add(sepprof::T_POOL, pool_secs);
                sepprof::PROF.with(|pp| {
                    let mut pp = pp.borrow_mut();
                    for c in cands.iter().chain(face_cands.iter()) {
                        pp.cands[(c.src >= sepprof::SRC_FACE) as usize][(c.src % sepprof::SRC_FACE) as usize] += 1;
                    }
                });
            }
            let cand_nnz: usize = cands.iter().map(|c| c.coefs.len()).sum();
            // 診断 `ENOMOTO_MIP_TABSTR_DUMP` ([`super::tabstr`]): 候補とその LP を覚える
            if super::tabstr::on() && !self.params.submip && self.snap.is_none() && job.is_none() {
                let cs: Vec<(u8, f64, Vec<(usize, f64)>)> = cands.iter().chain(face_cands.iter()).map(|c| (c.src, c.rhs, c.coefs.iter().collect())).collect();
                super::tabstr::note(self.params.restarts as usize, round == 0, p, &self.lp, &x, &self.smat.cut_int, &cs);
            }
            // 診断 (`ENOMOTO_MIP_DEBUG_DUMP_CANDS=ディレクトリ`): 根のこのラウンドの候補を `<ディレクトリ>/cands_r<ラウンド>.txt` に
            // 1 行 1 本 (`分離器の番号 効き目 右辺 列:係数 ...`、`sum a x <= 右辺`) で書く。選んだものは `chosen_r<ラウンド>.txt`
            let dump_cands = env_str!("ENOMOTO_MIP_DEBUG_DUMP_CANDS").filter(|_| !self.params.submip && job.is_none());
            if let Some(dir) = &dump_cands {
                let txt: String = cands.iter().chain(face_cands.iter()).map(|c| format!("{} {:.6e} {:.17e} {}\n", c.src, c.efficacy, c.rhs, c.coefs.iter().map(|(j, a)| format!("{j}:{a:.17e}")).collect::<Vec<_>>().join(" "))).collect();
                let _ = std::fs::write(format!("{dir}/cands_r{round}.txt"), txt);
            }
            // 試作 `ENOMOTO_MIP_CUTROBUST` ([`cutrobust_mode`]、analysis/cutrobust_20261124): 候補の効き目を、今の頂点 x* だけでなく
            // 最適面の上で分離に使った頂点 (面の頂点の分離 `separate_face_split` が解いた頂点) でも測り、最適面を丸ごと切るカットを選ぶ
            if !self.params.submip {
                if let Some(mode) = cutrobust_mode() {
                    self.cutrobust_rescore(mode, &x, &mut cands, round);
                }
            }
            // 効き目の大きい順に、平行なものを除いて選ぶ
            let max_cuts = if self.rch_part('N') { rmcut!("ENOMOTO_T_MIP_ROOT_CUT_HIGHS_MAX_CUTS", if self.pool_part('N') { 1000usize } else { 500 }, crate::mip::rmcut::NO_CAP, usize) } else { tunable!("ENOMOTO_T_MIP_ROOT_MAX_CUTS", 50usize, usize) }.min(p.m.max(50));
            let max_cuts = if adapt_max_cuts > 0 { adapt_max_cuts } else { max_cuts };
            let max_cuts = max_cuts.min(lp_cap_cuts);
            max_cuts_last = max_cuts;
            if !self.params.submip {
                super::dyncount::inc(super::dyncount::ROOTCUT_ROUND);
                if cands.len() > max_cuts {
                    super::dyncount::inc(super::dyncount::ROOTCUT_OVER_MAX);
                }
            }
            // 数えの影: 分離の後で足された候補 (影の候補にも同じものを足す)
            let dcc_extras: Vec<Candidate> = dcc_res.as_ref().map_or(Vec::new(), |r| cands.iter().skip(r.nsep).filter(|c| !c.forced).cloned().collect());
            let (forced, cands): (Vec<Candidate>, Vec<Candidate>) = cands.into_iter().partition(|c| c.forced);
            // 試作 `ENOMOTO_MIP_CLQROW=2` (analysis/cutrobust_20261124): clique の候補は別に選んで足す (本数の上限は同じ)。clique のカットは非零が
            // 少なく効き目が大きく出るので、同じ枠で選ぶと非零の多い単体表のカット (nw04 では 1 本 6〜8 万) を最良の半分の閾値で押し出す
            let (clq_sep, cands): (Vec<Candidate>, Vec<Candidate>) = if !self.params.submip && env_str!("ENOMOTO_MIP_CLQROW") == Some("2") {
                cands.into_iter().partition(|c| c.src % sepprof::SRC_FACE == sepprof::SRC_CLIQUE)
            } else {
                (Vec::new(), cands)
            };
            // `ENOMOTO_T_MIP_CUTSEL_AGG_QUOTA` = q (> 0、試作): 集約した行からのカット (tableau・経路集約) を、分離器ごとに
            // 質の上位 q 本まで、全体の質の閾値 (最良の `ENOMOTO_T_CUTSEL_MIN_REL` 倍) と関係なく先に採る ([`pick_agg_quota`])
            let agg_quota = if (self.params.submip && !self.cut_agg()) || phase2 {
                0
            } else {
                let q = tunable!("ENOMOTO_T_MIP_CUTSEL_AGG_QUOTA", 0usize, usize);
                if q == 0 && (self.cut_agg_has('q') || (self.params.submip && super::submip_highs('q'))) { 50 } else { q }
            };
            let (quota_cuts, cands) = if agg_quota > 0 { pick_agg_quota(cands, agg_quota, p) } else { (Vec::new(), cands) };
            // 試作 `ENOMOTO_MIP_CUTSEL_DENS` ([`cutsel_dens`]): この選択の間だけ点数に密度の重みを入れる
            let dens_k = match cutsel_dens() {
                Some(all) if all || fc_relax => {
                    let nnz: usize = p.rows.iter().map(|r| r.len()).sum();
                    if nnz > 0 { max_cuts as f64 / nnz as f64 } else { 0.0 }
                }
                _ => 0.0,
            };
            CUTSEL_DENS_SCALE.with(|v| v.set(dens_k));
            // 選びの式 (数え `ENOMOTO_MIP_DYNCOUNT` の影が同じ式を値を変えて回し直すので、閉じた形にしてある)
            let sel = |me: &mut Self, cands: Vec<Candidate>, max_cuts: usize| -> Vec<Candidate> {
                if phase2 {
                let maxpar = tunable!("ENOMOTO_T_MIP_CUT_PHASE2_MAXPAR", crate::noconst_pre::or(crate::noconst_pre::Np::Ph2Par, 1.0001, 0.3), f64);
                me.select_cuts_highs(cands, max_cuts, &x, maxpar)
            } else if ((env_str!("ENOMOTO_MIP_CUTSEL_HIGHS").is_some() || me.pool_part('S')) && !me.cutsel_guard_fc()) || me.cutsel_hscore_force() {
                // `ENOMOTO_T_CUTSEL_HIGHS_MAXPAR` (平行度の上限): 2026-12-13 から既定は 0.5 (par05、`=0.1` で前の形)。HEAD5 の依頼・利用者の承認、
                // analysis/worse_dual2_20261212 の 18 節・22 節 (P58 + lcgproof 60 秒で中立、leo1 の根が大きく伸びる)。上の POOL の側も同じ既定
                let maxpar = super::dyncount_cuts::val(super::dyncount_cuts::HMAXPAR, tunable!("ENOMOTO_T_CUTSEL_HIGHS_MAXPAR", 0.5, f64)).min(1.0);
                super::dyncount_cuts::mark(super::dyncount_cuts::HMAXPAR, true, true);
                let maxpar = if !me.params.submip && cutpar_adapt_on() { me.cutpar_adapt(maxpar) } else { maxpar };
                // `ENOMOTO_MIP_CUTSEL_HIGHS_GUARD` (試作、既定では使わない): HiGHS の点数での選択と既定の選択 (`select_cuts`) の両方を作り、
                // 和を採る。固定費用のネットワーク型 (`fc_relax`) では HiGHS の点数を使わず、緩めた既定の選択のまま (上の条件。
                // `ENOMOTO_MIP_ROOT_CUT_HIGHS` の 1 ラウンドの本数・時間の設定もそこでは使わない、[`Solver::root_cut_highs`])。
                // 根のカットのプールの選び直し (計測 14 の POOL) では、hypothyroid-k1 で HiGHS の点数が 1 ラウンド 5 本しか採らず
                // (既定は 50 本) 根の下界が -2889.7 -> -2902.2 に下がって再スタートが起き、mc11 では固定費用型の緩めた選択を上書きして
                // 背景のカットの後の下界が 11668 -> 11500 に下がっていた (analysis/highstree_phys_20261024.md §8)
                if env_str!("ENOMOTO_MIP_CUTSEL_HIGHS_GUARD").is_some_and(|v| v != "fc") {
                    // HiGHS の点数での選択に、既定の選択の上位 `ENOMOTO_T_MIP_CUTSEL_HIGHS_GUARD_K` (20) 本を足す (同じ係数のカットは 1 本。
                    // 値が `fc` なら足さず、固定費用型で外すだけ)。hypothyroid-k1 の根の 0 ラウンド目では既定の選択が密なカット 4 本 (+9.5)、
                    // HiGHS の点数が 2 非零のカット 6 本 (+0.1) を採る。既定の選択を全部 (最大 1000 本) 足すと physiciansched6-2 で 1 ラウンド
                    // 300〜460 本になり LP が時間の上限に当たる
                    let mut hy = select_cuts(cands.clone(), tunable!("ENOMOTO_T_MIP_CUTSEL_HIGHS_GUARD_K", 20usize, usize).min(max_cuts), p);
                    let hs = me.select_cuts_highs(cands, max_cuts, &x, maxpar);
                    for c in hs {
                        if !hy.iter().any(|d| d.coefs == c.coefs && d.rhs == c.rhs) {
                            hy.push(c);
                        }
                    }
                    hy
                } else if cutsel_hscore_union()
                    && ((me.cutsel_hscore_force() && !(env_str!("ENOMOTO_MIP_CUTSEL_HIGHS").is_some() || me.pool_part('S')))
                        || (env_def!("ENOMOTO_MIP_CUTSEL_HSCORE", "au").is_some_and(|v| v.contains('p')) && me.pool_part('S') && !me.params.submip))
                {
                    // 値に `p` も含めば、選び方の試しが POOL (HiGHS の採点) を選んだときも和の形にする (eil33-2 の LAZYPROBE 入りで、POOL の HiGHS の
                    // 採点が密な表のカットを押しのけていた、30 節)
                    // 試作 `ENOMOTO_MIP_CUTSEL_HSCORE=au` ([`cutsel_hscore_union`]): 既定の採点の列と HiGHS の採点の列を交互に採る
                    let dflt = if mp_anchor.is_some() && env_str!("ENOMOTO_MIP_CUTSEL_OLD").is_none() {
                        select_cuts_hybrid_anchor(cands.clone(), max_cuts, p, tunable!("ENOMOTO_T_CUTSEL_MIN_REL", 0.5, f64), tunable!("ENOMOTO_T_CUTSEL_MAXPAR", 0.3, f64), mp_anchor)
                    } else if face_anchor >= 1 && env_str!("ENOMOTO_MIP_CUTSEL_OLD").is_none() {
                        select_cuts_hybrid_anchor(cands.clone(), max_cuts, p, tunable!("ENOMOTO_T_CUTSEL_MIN_REL", 0.5, f64), tunable!("ENOMOTO_T_CUTSEL_MAXPAR", 0.3, f64), anchor)
                    } else {
                        select_cuts(cands.clone(), max_cuts, p)
                    };
                    let hs = me.select_cuts_highs(cands, max_cuts, &x, maxpar);
                    let mut out: Vec<Candidate> = Vec::new();
                    let (mut ih, mut id) = (hs.into_iter(), dflt.into_iter());
                    let (mut hdone, mut ddone) = (false, false);
                    let mut turn_h = true;
                    while out.len() < max_cuts && !(hdone && ddone) {
                        let next = if turn_h { ih.next() } else { id.next() };
                        match next {
                            None => {
                                if turn_h { hdone = true } else { ddone = true }
                            }
                            Some(c) => {
                                if !out.iter().any(|d| (d.coefs == c.coefs && d.rhs == c.rhs) || c.coefs.parallelism(&d.coefs) > maxpar) {
                                    out.push(c);
                                }
                            }
                        }
                        turn_h = !turn_h;
                    }
                    out
                } else {
                    me.select_cuts_highs(cands, max_cuts, &x, maxpar)
                }
            } else if fcmix_w > 0.0 {
                let nnz: usize = p.rows.iter().map(|r| r.len()).sum();
                select_cuts_fcmix(cands, max_cuts, p, fcmix_w, if nnz > 0 { max_cuts as f64 / nnz as f64 } else { 0.0 })
            } else if fc_relax && fc_tabsel() {
                // 試作 `ENOMOTO_MIP_FC_TABSEL` ([`fc_tabsel`]): 緩めた選択は tableau 行以外の候補だけに使い、tableau 行のカットは既定の選択
                // (質の下限 `ENOMOTO_T_CUTSEL_MIN_REL`・平行度 `ENOMOTO_T_CUTSEL_MAXPAR`) で、質の下限の基準を全候補の最良にして選ぶ
                let (mr, mp) = if fc_w < 1.0 { super::cutmix::fc_sel_params(fc_w) } else { (tunable!("ENOMOTO_T_CUTSEL_FC_MIN_REL", 0.0, f64), tunable!("ENOMOTO_T_CUTSEL_FC_MAXPAR", 0.9, f64)) };
                let cnorm = p.cost.iter().map(|c| c * c).sum::<f64>().sqrt();
                let best = cands.iter().map(|c| cut_score(c, p, cnorm)).fold(f64::NEG_INFINITY, f64::max);
                let (tab, other): (Vec<Candidate>, Vec<Candidate>) = cands.into_iter().partition(|c| c.src % sepprof::SRC_FACE == sepprof::SRC_TAB);
                let mut ch = select_cuts_hybrid_with(other, max_cuts, p, mr, mp);
                if env_str!("ENOMOTO_MIP_DEBUG_CUTSEL").is_some() {
                    eprintln!("CUTSEL FC_TABSEL: other chosen {} of max {max_cuts}, tableau cands {}", ch.len(), tab.len());
                }
                if ch.len() < max_cuts && !tab.is_empty() {
                    let anchor = best.is_finite().then_some(best);
                    ch.extend(select_cuts_hybrid_anchor(tab, max_cuts - ch.len(), p, tunable!("ENOMOTO_T_CUTSEL_MIN_REL", 0.5, f64), tunable!("ENOMOTO_T_CUTSEL_MAXPAR", 0.3, f64), anchor));
                }
                ch
            } else if fc_relax && fc_w < 1.0 {
                let (mr, mp) = super::cutmix::fc_sel_params(fc_w);
                select_cuts_hybrid_with(cands, max_cuts, p, mr, mp)
            } else if fc_relax {
                super::dyncount_cuts::mark(super::dyncount_cuts::FC_MIN_REL, false, true);
                super::dyncount_cuts::mark(super::dyncount_cuts::FC_MAXPAR, true, true);
                // 既定の 0 は倍にできないので、影の「2 倍」は 0.25 にする
                let min_rel = super::dyncount_cuts::val(super::dyncount_cuts::FC_MIN_REL, 1.0f64);
                let min_rel = if min_rel > 1.0 { 0.25 } else { tunable!("ENOMOTO_T_CUTSEL_FC_MIN_REL", 0.0, f64) };
                select_cuts_hybrid_with(cands, max_cuts, p, min_rel, super::dyncount_cuts::val(super::dyncount_cuts::FC_MAXPAR, tunable!("ENOMOTO_T_CUTSEL_FC_MAXPAR", 0.9, f64)).min(1.0))
            } else if env_str!("ENOMOTO_MIP_ROOT_CUT_HIGHS").is_some() && me.root_cut_highs() && job.is_none() {
                // `ENOMOTO_MIP_ROOT_CUT_HIGHS`: 平行度の上限を `ENOMOTO_T_MIP_ROOT_CUT_HIGHS_MAXPAR` (0.9) に緩める。physiciansched6-2 の根の
                // 1 ラウンド目の候補 (4090 本) を同じ LP に足すと、既定の選択 (150 本・0.3) では 48583 -> 48588、500 本・0.9 なら 48774
                // (候補全部 48790)。最適面が退化していて、短いカットを少しずつ足しても LP が別の頂点に移るだけ
                select_cuts_hybrid_with(cands, max_cuts, p, tunable!("ENOMOTO_T_CUTSEL_MIN_REL", 0.5, f64), tunable!("ENOMOTO_T_MIP_ROOT_CUT_HIGHS_MAXPAR", 0.9, f64))
            } else if mp_anchor.is_some() && env_str!("ENOMOTO_MIP_CUTSEL_OLD").is_none() {
                select_cuts_hybrid_anchor(cands, max_cuts, p, tunable!("ENOMOTO_T_CUTSEL_MIN_REL", 0.5, f64), tunable!("ENOMOTO_T_CUTSEL_MAXPAR", 0.3, f64), mp_anchor)
            } else if face_anchor >= 1 && env_str!("ENOMOTO_MIP_CUTSEL_OLD").is_none() {
                select_cuts_hybrid_anchor(cands, max_cuts, p, tunable!("ENOMOTO_T_CUTSEL_MIN_REL", 0.5, f64), tunable!("ENOMOTO_T_CUTSEL_MAXPAR", 0.3, f64), anchor)
            } else {
                select_cuts(cands, max_cuts, p)
            }
            };
            let chosen = match dcc_res.take() {
                None => {
                    // 診断 (`ENOMOTO_MIP_LPCUT` の `d`): この式がなければ選ばれていた普通のカットのうち、選ばれなかった本数を数える
                    let without = (lpcut_same && super::lpcut::has('d') && cands.iter().any(|c| c.sub == super::lpcut::SUB && c.src == sepprof::SRC_POOL)).then(|| {
                        let normal: Vec<Candidate> = cands.iter().filter(|c| c.sub != super::lpcut::SUB || c.src != sepprof::SRC_POOL).cloned().collect();
                        let best = self.sep.cutsel_best;
                        let ch = sel(self, normal, max_cuts);
                        self.sep.cutsel_best = best;
                        ch
                    });
                    let ch = sel(self, cands, max_cuts);
                    if let Some(w) = without {
                        let lost = w.iter().filter(|c| !ch.iter().any(|d| d.rhs == c.rhs && d.coefs == c.coefs)).count();
                        eprintln!("LPCUT {{\"displaced\": {lost}, \"normal\": {}, \"chosen_all\": {}}}", w.len(), ch.len());
                    }
                    ch
                }
                Some(res) => {
                    // `ENOMOTO_T_MIP_ROOT_CUT_HIGHS_MAX_CUTS` を m 倍にしたときの本数の上限 (このラウンドで使っていなければ同じ)
                    let hn = self.rch_part('N') && adapt_max_cuts == 0;
                    let raw = if crate::mip::rmcut::on() { crate::mip::rmcut::NO_CAP as f64 } else if self.pool_part('N') { 1000.0 } else { 500.0 };
                    let mc = |m: f64| if hn { ((raw * m) as usize).min(p.m.max(50)).min(lp_cap_cuts) } else { max_cuts };
                    self.dcc_select(res, round, &dcc_extras, cands, max_cuts, &mc, &sel)
                }
            };
            CUTSEL_DENS_SCALE.with(|v| v.set(0.0));
            if env_str!("ENOMOTO_MIP_DEBUG_CHOSEN_TRACE").is_some() && !self.params.submip { eprintln!("CHOSEN_TRACE round {round} after_select: {}", chosen.iter().map(|c| format!("{}:{}", c.src, c.coefs.len())).collect::<Vec<_>>().join(" ")); }
            let chosen = if face_cands.is_empty() {
                chosen
            } else {
                // 面の頂点のカットは別枠で選び、今の頂点で選んだカットとほぼ平行なものは除く
                let mut chosen = chosen;
                let extra = select_cuts(std::mem::take(&mut face_cands), face_quota, p);
                for c in extra {
                    if !chosen.iter().any(|d| c.coefs.parallelism(&d.coefs) > 0.99) {
                        chosen.push(c);
                    }
                }
                chosen
            };
            let mut chosen = chosen;
            if env_str!("ENOMOTO_MIP_DEBUG_CHOSEN_TRACE").is_some() && !self.params.submip { eprintln!("CHOSEN_TRACE round {round} after_face: {}", chosen.iter().map(|c| format!("{}:{}", c.src, c.coefs.len())).collect::<Vec<_>>().join(" ")); }
            if super::linpre::on() {
                super::linpre::note(0, chosen.iter().filter(|c| c.src == sepprof::SRC_POOL && c.sub == super::linpre::SUB).count());
            }
            if super::lrncut::cut_on() && job.is_none() && !self.params.submip {
                super::lrncut::note_chosen(chosen.iter().filter(|c| c.src == sepprof::SRC_POOL && c.sub == super::lrncut::SUB).count());
                if self.params.verbose {
                    eprintln!("MIP: LRNCUT round {round}: {}", super::lrncut::stats_line());
                }
            }
            // `ENOMOTO_MIP_FACEEFF` (既定): 選ばれたカットの本数を (面の頂点だけから, それ以外) に分け、手間あたりの本数を比べる。
            // 下界の伸びは両方に共通 (このラウンドの LP で一緒に効く) なので、本数の割合で分けると効率の比べでは約せる。面の頂点の方が
            // 低ければ、このループの以後のラウンドでは面の頂点の分離をしない (今の頂点の分離は必ず払う手間なので、比べ先にする)
            if !fe_keys.0.is_empty() {
                let nf = chosen.iter().filter(|c| {
                    let k = fe_key(c);
                    fe_keys.0.contains(&k) && !fe_keys.1.contains(&k)
                }).count();
                let nc = chosen.len() - nf;
                let (ef, ec) = (nf as f64 / fe_face_tk, nc as f64 / fe_cur_tk.max(1.0));
                // `ENOMOTO_MIP_FACEEFF2` の `a` ([`faceeff2`]): 面の頂点の側は 1 本少なくても勝つときだけ keep
                let off = if faceeff2('a') && nf + nc > 0 { (nf as f64 - 1.0) / fe_face_tk < ec } else { ef < ec };
                if off {
                    self.sep.face_off_loop = true;
                }
                if self.params.verbose {
                    eprintln!(
                        "MIP: cut round {round}: FACEEFF: chosen from the face vertices {nf} ({:.3e} ticks), others {nc} ({:.3e} ticks) -> {}",
                        fe_face_tk,
                        fe_cur_tk,
                        if off { "face separation off for this loop" } else { "keep" }
                    );
                }
            }
            if !lpcut_extra.is_empty() && super::lpcut::has('p') {
                // `p`: 普通のカットは 1 本も減らさず、残りの本数の中で、選んだものとの平行度の判定だけを通す (上限は既定の選び方と同じ)
                let maxpar = tunable!("ENOMOTO_T_CUTSEL_MAXPAR", 0.3, f64);
                lpcut_extra.sort_by(|a, b| b.efficacy.total_cmp(&a.efficacy));
                for c in std::mem::take(&mut lpcut_extra) {
                    if chosen.len() >= max_cuts {
                        break;
                    }
                    if !chosen.iter().any(|d| c.coefs.parallelism(&d.coefs) > maxpar) {
                        chosen.push(c);
                    }
                }
            }
            if !lpcut_extra.is_empty() {
                let k = self.sep.lpcut.share.map_or(max_cuts, |f| ((f * max_cuts as f64) as usize).max(1));
                for c in select_cuts(lpcut_extra, k, p) {
                    if !chosen.iter().any(|d| c.coefs.parallelism(&d.coefs) > 0.99) {
                        chosen.push(c);
                    }
                }
            }
            if !clq_sep.is_empty() {
                let nclq = clq_sep.len();
                let extra = select_cuts(clq_sep, max_cuts, p);
                if self.params.verbose {
                    eprintln!("MIP: cut round {round}: CLQROW=2: {} of {nclq} clique candidates added separately", extra.len());
                }
                for c in extra {
                    if !chosen.iter().any(|d| c.coefs.parallelism(&d.coefs) > 0.99) {
                        chosen.push(c);
                    }
                }
            }
            // 試作 `ENOMOTO_MIP_ROOTCAP` の `d` ([`super::solver::rootcap`]): 根の LP が重い (根の LP の秒 (前処理の LP の最初の LP を含む) が
            // `ENOMOTO_T_MIP_ROOTCAP_DENSE_LP` (2 秒) 以上) 外側の根のカットのループ (裏のカットの写しも) では、1 ラウンドに足すカットの非零の和を
            // max(`ENOMOTO_T_MIP_ROOTCAP_DENSE_FRAC` (0.05) x 元の行列の非零, 1000) までにする (選んだ順に、最初の 1 本は必ず残す)。
            // neos-873061 はカットの行の平均非零が 2700〜4400 (元の行は 3.8) で、1 ラウンドの LP が 17〜37 秒かかっていた
            if super::solver::rootcap('d') && !self.params.submip && chosen.len() > 1 {
                let t_lp = self.root_lp_secs.max(f64::from_bits(super::solver::ROOTCAP_PROBE_SECS.load(std::sync::atomic::Ordering::Relaxed)));
                if t_lp >= tunable!("ENOMOTO_T_MIP_ROOTCAP_DENSE_LP", 2.0, f64) {
                    let cap = (tunable!("ENOMOTO_T_MIP_ROOTCAP_DENSE_FRAC", 0.05, f64) * p.nnz as f64).max(1000.0);
                    let n0 = chosen.len();
                    let nnz0: usize = chosen.iter().map(|c| c.coefs.len()).sum();
                    let mut acc = 0usize;
                    let mut k = 0usize;
                    chosen.retain(|c| {
                        let keep = k == 0 || (acc + c.coefs.len()) as f64 <= cap;
                        k += 1;
                        if keep {
                            acc += c.coefs.len();
                        }
                        keep
                    });
                    if self.params.verbose && chosen.len() < n0 {
                        eprintln!("MIP: cut round {round}: ROOTCAP d: kept {} of {n0} cuts (nonzeros {acc} of {nnz0}, cap {cap:.0}){}", chosen.len(), if job.is_some() { " (background)" } else { "" });
                    }
                }
            }
            if env_str!("ENOMOTO_MIP_DEBUG_CHOSEN_TRACE").is_some() && !self.params.submip { eprintln!("CHOSEN_TRACE round {round} before_quota_cuts: {}", chosen.iter().map(|c| format!("{}:{}", c.src, c.coefs.len())).collect::<Vec<_>>().join(" ")); }
            if !quota_cuts.is_empty() {
                if self.params.verbose && env_str!("ENOMOTO_MIP_DEBUG_AGG_QUOTA").is_some() {
                    eprintln!("MIP: cut round {round}: {} cuts by the aggregation quota, {} by the selection", quota_cuts.len(), chosen.len());
                }
                chosen.extend(quota_cuts);
            }
            // 診断 (`ENOMOTO_MIP_DEBUG_TOPCUTS` = k): 選んだカットの最初の k 本を、列の LP 値・境界・整数かと並べて表示する
            let topk = tunable!("ENOMOTO_MIP_DEBUG_TOPCUTS", 0usize, usize);
            if topk > 0 && !self.params.submip {
                for c in chosen.iter().take(topk) {
                    let terms: Vec<String> = c.coefs.iter().take(8).map(|(j, a)| format!("{a:+.3}*x{j}[{:.3} {}..{} {}]", x[j], self.dom.global_lo[j], self.dom.global_up[j], if p.is_int[j] { "I" } else { "C" })).collect();
                    eprintln!("TOPCUT round {round} eff {:.4} nnz {} <= {:.3}: {}", c.efficacy, c.coefs.len(), c.rhs, terms.join(" "));
                }
            }
            if !dcc_mp.is_empty() {
                self.dcc_mp_pick(dcc_mp, dcc_mp_base, &mp_extra_pool, &chosen, &x);
            }
            super::dyncount_cuts::tk("picked");
            _lap = super::tkscan::span("root_cuts/add");
            if mp_quota && !mp_extra_pool.is_empty() {
                // 別枠: 選んだカットと同じもの・平行度が `ENOMOTO_T_MIP_MPSEP_MAXPAR` (既定 0.3) を超えるものを除き、全部の点での効き目の順に
                let q = tunable!("ENOMOTO_T_MIP_MPSEP_EXTRA", 5usize, usize);
                let maxpar = tunable!("ENOMOTO_T_MIP_MPSEP_MAXPAR", 0.3, f64);
                let cnorm = p.cost.iter().map(|c| c * c).sum::<f64>().sqrt();
                let mut ex: Vec<(f64, Candidate)> = mp_extra_pool.drain(..).map(|c| (cut_score(&c, p, cnorm), c)).collect();
                ex.sort_by(|a, b| b.0.total_cmp(&a.0));
                let mut added = 0usize;
                for (_, c) in ex {
                    if added >= q {
                        break;
                    }
                    if chosen.iter().any(|d| d.coefs == c.coefs && d.rhs == c.rhs || c.coefs.parallelism(&d.coefs) > maxpar) {
                        continue;
                    }
                    chosen.push(c);
                    added += 1;
                }
            }
            if !mp_pts.is_empty() {
                let off = chosen.iter().filter(|c| c.coefs.iter().map(|(j, a)| a * x[j]).sum::<f64>() - c.rhs <= 1e-6 * (1.0 + c.rhs.abs())).count();
                mp_stats.3 += off;
                mp_stats.4 += chosen.len();
                if self.params.verbose && mpsep.as_ref().is_some_and(|f| f.contains('v')) {
                    eprintln!("MIP: cut round {round}: mpsep: chosen {} cuts, {off} of them do not cut x*", chosen.len());
                }
            }
            // 選択の上限まで採ったか (選択を通さないカットは数えない)
            if env_str!("ENOMOTO_MIP_DEBUG_CHOSEN_TRACE").is_some() && !self.params.submip { eprintln!("CHOSEN_TRACE round {round} before_quota_full: {}", chosen.iter().map(|c| format!("{}:{}", c.src, c.coefs.len())).collect::<Vec<_>>().join(" ")); }
            let quota_full = chosen.len() >= max_cuts && ncands >= 2 * max_cuts;
            chosen.extend(forced);
            // 試作 `ENOMOTO_MIP_NODECNT` の `r`: 根で採ったカットの指紋と出どころ (経路集約か) を覚える ([`Self::nc_root_decide`])
            if self.sep.nc_path_forced && super::solver::nodecnt('r') && !self.params.submip {
                for c in &chosen {
                    let is_path = matches!(c.src % sepprof::SRC_FACE, sepprof::SRC_PATH | sepprof::SRC_PATHH);
                    self.sep.nc_root_cnt[0] += 1;
                    self.sep.nc_root_cnt[1] += is_path as u64;
                    self.sep.nc_root_fp.insert(c.coefs.fingerprint(c.rhs), is_path);
                }
            }
            if self.sep_adapt_on() {
                let mut acc = [0usize; sepprof::NSRC];
                for c in &chosen {
                    acc[(c.src % sepprof::SRC_FACE) as usize] += 1;
                }
                self.sep_adapt_update(&acc, round);
            }
            if let Some(dir) = &dump_cands {
                let txt: String = chosen.iter().map(|c| format!("{} {:.6e} {:.17e} {}\n", c.src, c.efficacy, c.rhs, c.coefs.iter().map(|(j, a)| format!("{j}:{a:.17e}")).collect::<Vec<_>>().join(" "))).collect();
                let _ = std::fs::write(format!("{dir}/chosen_r{round}.txt"), txt);
            }
            if bc_eff {
                bc_cnt = (chosen.iter().filter(|c| c.src % sepprof::SRC_FACE == sepprof::SRC_EXTRA && c.sub == SUB_BIGMCYC).count(), chosen.len());
            }
            let sep_secs = t_sep.elapsed().as_secs_f64();
            sep_tot += sep_secs;
            if !std::mem::take(&mut pipe_r_round) {
                pipe_sl.0 = sep_secs;
            }
            nrounds += 1;
            let sel_secs = t_sel0.elapsed().as_secs_f64() - pool_secs;
            if prof {
                sepprof::add(sepprof::T_SELECT, sel_secs);
                sepprof::PROF.with(|pp| {
                    let mut pp = pp.borrow_mut();
                    pp.rounds += 1;
                    for c in &chosen {
                        pp.chosen[(c.src >= sepprof::SRC_FACE) as usize][(c.src % sepprof::SRC_FACE) as usize] += 1;
                        pp.chosen_nnz[(c.src >= sepprof::SRC_FACE) as usize][(c.src % sepprof::SRC_FACE) as usize] += c.coefs.len();
                    }
                });
            }
            if super::cmirdelta::on() && !self.params.submip {
                for c in &chosen {
                    super::cmirdelta::note_chosen(&c.coefs.to_vec(), c.rhs, c.efficacy);
                }
            }
            if sl_on && chosen.is_empty() {
                self.sep.sl.end_call_without_add();
            }
            if chosen.is_empty() {
                if self.params.verbose && job.is_some() {
                    eprintln!("MIP: cut round {round}: background cuts: no cuts chosen; stop");
                }
                cutstop = "no_chosen";
                break;
            }
            // 上限まで採ったラウンドは停滞として数えない (候補が上限を超えて残っている間は LP を締め続ける)
            let saturated = adapt_max && chosen.len() >= max_cuts;
            if saturated {
                adapt_max_cuts = (2 * max_cuts).min(tunable!("ENOMOTO_T_MIP_CUT_ADAPT_MAX_CAP", 500usize, usize)).max(max_cuts);
            }
            // 試作 `ENOMOTO_MIP_CUTLPCAP` の `n`: 1 ラウンドの本数を前のラウンドに合わせて絞る
            if cl_n {
                let n0 = tunable!("ENOMOTO_T_MIP_CUTLPCAP_N0", 100usize, usize).max(1);
                let lim_n = if cl_last_ok_cuts == 0 { n0 } else { n0.max((tunable!("ENOMOTO_T_MIP_CUTLPCAP_NMULT", 2.0, f64) * cl_last_ok_cuts as f64) as usize) };
                if chosen.len() > lim_n {
                    let before = chosen.len();
                    chosen.sort_by(|a, b| b.efficacy.partial_cmp(&a.efficacy).unwrap_or(std::cmp::Ordering::Equal));
                    chosen.truncate(lim_n);
                    if self.params.verbose {
                        eprintln!("MIP: cut round {round}: CUTLPCAP n: {before} cuts -> {lim_n} (last solved round {cl_last_ok_cuts} cuts)");
                    }
                }
            }
            if !self.params.submip && env_def!("ENOMOTO_MIP_CUT_CLIQUE_EXTEND", "1").is_some() {
                self.extend_clique_cuts(&mut chosen, &x, round);
            if env_str!("ENOMOTO_MIP_DEBUG_CHOSEN_TRACE").is_some() && !self.params.submip { eprintln!("CHOSEN_TRACE round {round} after_extend: {}", chosen.iter().map(|c| format!("{}:{}", c.src, c.coefs.len())).collect::<Vec<_>>().join(" ")); }
            }
            if sl_on {
                self.sl_prepare(&chosen, &x);
            }
            // 診断 `ENOMOTO_MIP_DEBUG_LEAFROW_CUTS` ([`super::cutrow`]): 足すカットを種類つきで置く (LCG の影の溜めが取り込む)
            if super::cutrow::on() && !self.params.submip {
                let lim = self.prune_limit() - self.p.offset;
                super::cutrow::offer(self.p, chosen.iter().map(|c| (cutrow_kind(c), c.coefs.to_vec(), c.rhs)), lim);
            }
            let row_effs: Vec<f64> = if cl_a { chosen.iter().map(|c| c.efficacy).collect() } else { Vec::new() };
            // 試作 `ENOMOTO_MIP_IBYLD` ([`super::ibyld`]): 足す行の族 (足した後に番号と合わせて覚える)
            let ib_fams: Option<Vec<u8>> = (super::ibyld::on() && !self.params.submip).then(|| chosen.iter().map(|c| super::ibyld::family(c.src)).collect());
            // 診断 `ENOMOTO_MIP_DEBUG_ROWDEG` ([`super::rowdeg`]): 足す行の族 (足した後に番号と合わせて覚える)
            // 診断 `ENOMOTO_MIP_DEBUG_CUTDOM` ([`super::cutdom`]): 足すカットの出どころ (加える直前に LP の行と比べる)
            let cd_fams: Option<Vec<u8>> = (super::cutdom::on() && !self.params.submip && job.is_none()).then(|| chosen.iter().map(|c| c.src % sepprof::SRC_FACE).collect());
            let rd_fams: Option<Vec<u8>> = (super::rowdeg::on() && !self.params.submip && job.is_none()).then(|| chosen.iter().map(|c| super::ibyld::family(c.src)).collect());
            // 数え `ENOMOTO_MIP_DYNCOUNT`: 足す tableau のカットがどの行の区切りから来たか (0 は tableau でない)
            let dc_segs: Option<Vec<u8>> =
                (super::dyncount::on() && !self.params.submip && job.is_none()).then(|| chosen.iter().map(|c| if c.src % sepprof::SRC_FACE == sepprof::SRC_TAB { c.sub } else { 0 }).collect());
            if lpcut_on {
                lpcut_new = chosen.iter().map(|c| c.src == sepprof::SRC_POOL && c.sub == super::lpcut::SUB).collect();
                self.sep.lpcut.round.3 = lpcut_new.iter().filter(|&&l| l).count();
            }
            let mut rows: Vec<(Vec<(usize, f64)>, f64, f64)> = chosen.into_iter().map(|c| (c.coefs.to_vec(), f64::NEG_INFINITY, c.rhs)).collect();
            total_added += rows.len();
            // `x` (共有の置き場がないとき): 負けた写しから足したカットのうち選ばれた数を数える
            if race_x && !share_keys.is_empty() && job.as_ref().is_some_and(|j| j.share.lock().unwrap().is_none()) {
                let used = rows.iter().filter(|(c, _, _)| share_keys.contains(&c.iter().map(|&(j, a)| (j, a.to_bits())).collect::<Vec<_>>())).count();
                if let Some(j) = &job {
                    j.share_used.fetch_add(used, std::sync::atomic::Ordering::Relaxed);
                }
            }
            // 試作 `ENOMOTO_MIP_OPTFACE_PARCUTS` の `s`: 選んだカットを他の写しに渡す (受け取ったカットのうち選ばれた数も数える)
            if let Some((sh, id)) = job.as_ref().and_then(|j| j.share.lock().unwrap().clone()) {
                let mut used = 0usize;
                let publish = !share_gated;
                let mut v = sh.cuts.lock().unwrap();
                for (c, _, r) in &rows {
                    let k: Vec<(usize, u64)> = c.iter().map(|&(j, a)| (j, a.to_bits())).collect();
                    if share_keys.contains(&k) {
                        used += 1;
                    } else if publish {
                        v.push((id, c.clone(), *r));
                    }
                }
                if let Some(j) = &job {
                    j.share_used.fetch_add(used, std::sync::atomic::Ordering::Relaxed);
                }
            }
            // カットプールに残す (ノードで違反していれば LP に戻す。候補として入れ済みなら重複は除かれる)
            if !self.params.submip {
                for (c, _, r) in &rows {
                    self.add_to_pool(c, *r);
                }
                // `ENOMOTO_MIP_SYM_CUTS`: 選んだカットを、その列を動かす生成元で写した像もプールに入れる (上限 `ENOMOTO_T_MIP_SYM_CUTS_MAX` 本)
                // `ENOMOTO_MIP_SYMAVG`: 選んだカットを群で平均した 1 本 (列 k の係数 = k の軌道の上の係数の和 / 軌道の大きさ)
                if symavg.is_some() && !sym_orb.is_empty() {
                    for (c, _, r) in &rows {
                        let mut sum: crate::fixhash::HashMap<u32, f64> = crate::fixhash::HashMap::default();
                        for &(j, a) in c {
                            *sum.entry(sym_orb[j]).or_insert(0.0) += a;
                        }
                        // 対称な列が 1 本もなければ平均は元のカットと同じ
                        if sum.keys().all(|&o| sym_orb_size[o as usize] == 1) {
                            continue;
                        }
                        let mut avg: Vec<(usize, f64)> = Vec::new();
                        for (&o, &s) in &sum {
                            if s == 0.0 {
                                continue;
                            }
                            let v = s / sym_orb_size[o as usize] as f64;
                            for &k in &sym_orb_members[o as usize] {
                                avg.push((k as usize, v));
                            }
                        }
                        if avg.is_empty() {
                            continue;
                        }
                        avg.sort_unstable_by_key(|e| e.0);
                        self.add_to_pool(&avg, *r);
                        avg_pending.push((avg, *r));
                        avg_made += 1;
                    }
                }
                if let Some(gens) = sym_gens.as_ref().filter(|_| super::sym_cuts()) {
                    let before = sym_images;
                    let mut ks: Vec<u32> = Vec::new();
                    'rows: for (c, _, r) in &rows {
                        ks.clear();
                        for &(j, _) in c {
                            ks.extend_from_slice(&sym_moving[j]);
                        }
                        ks.sort_unstable();
                        ks.dedup();
                        for &k in &ks {
                            if sym_images >= sym_cap {
                                break 'rows;
                            }
                            let g = &gens[k as usize];
                            let mut img: Vec<(usize, f64)> = c.iter().map(|&(j, a)| (g[j], a)).collect();
                            img.sort_unstable_by_key(|e| e.0);
                            let len0 = self.cut_pool.len();
                            self.add_to_pool(&img, *r);
                            if self.cut_pool.len() > len0 {
                                sym_pool.insert(len0);
                            }
                            sym_images += 1;
                        }
                    }
                    if self.params.verbose && sym_images > before {
                        eprintln!("MIP: cut round {round}: {} symmetric images of the chosen cuts put in the pool", sym_images - before);
                    }
                }
            }
            let saved_rows = self.lp.num_rows();
            let saved_state = fail_restore.then(|| self.lp.save_state());
            // 試作 `ENOMOTO_MIP_CUT_LP_CAP_ROBUST` の `d`: 外すときに戻す加える前の状態 (止まった基底を残させるので)
            // 試作 `ENOMOTO_MIP_HO4_GAIN_RESTORE` (analysis/highs_only_20261105/G4.md 10 節、既定では使わない): `ENOMOTO_MIP_HO5_CUTLP_GAIN` は
            // 続けないときも止まった LP の状態を残させる (`FORCE_RESUME_ONCE`) ので、カットを外した後の解き直しが加える前の最適基底ではなく
            // 止まった基底から始まり、根の頂点が変わる (neos-960392 で解き直し 1 -> 7208 反復、根の RENS が実行不能になり 60 秒で解けない)。
            // `d` と同じく加える前の状態を取っておき、外すときに戻す
            let ho4_gr = ho5_gain > 0.0 && env_str!("ENOMOTO_MIP_HO4_GAIN_RESTORE").is_some();
            let rob_saved = ((rob_d || ho4_gr) && !fail_restore).then(|| self.lp.save_state());
            // 試作 `ENOMOTO_MIP_CUTLPCAP` の `a`: 解き直しのために加える前の状態を取っておく
            let cl_saved = (cl_a && !fail_restore && rows.len() >= 2 * tunable!("ENOMOTO_T_MIP_CUTLPCAP_AMIN", 5usize, usize)).then(|| self.lp.save_state());
            // 試作 `ENOMOTO_MIP_CUT0_RETRY` (analysis/cutloop_stop_20261106/A.md、既定では使わない): `HO4_CUT0=moved` の改良。
            // 1 回目は既定とまったく同じに解き、進みの判定で止まったとき、次の 3 つを満たすときだけ同じカットの LP を解き直す。
            // (1) 下界がまだ根の LP の値から動いていない (`!moved`) 序盤のラウンド (`ENOMOTO_T_MIP_CUT0_RETRY_ROUNDS` 未満、既定 2)。
            // (2) 止まった LP の目的値が出発から相対 `ENOMOTO_T_MIP_CUT0_RETRY_TOL` (既定 1e-6) を超えて伸びていた (平らな窓は双対退化の
            //     途中であって「伸びない」のではない。neos-960392 は根の LP の値が最適値で伸びが -1e-10 なので外れ、既定と同じ道)。
            // (3) 解き直しの反復の上限は MULT (既定 2) x max(根の LP の反復, 前処理の LP の最初の LP の反復, 行の数) (neos-873061 は根の LP が
            //     前処理の LP の基底から 1 反復で終わり、根の LP の反復だけを基準にすると上限が最低値 1000 に張り付く)。
            // 値に `c` を含むと、解き直しが根の LP の時間を超えても終わらないとき、残りを全スラック基底から解く (neos-3216931-puriri は
            // 根の最適基底から出発すると照合の不一致による再分解が 9 反復に 1 回続き 1 反復 2〜5 ms で 2 万反復を超えても終わらず、
            // 全スラック基底からなら 0.33 ms/反復・22850 反復・7.4 秒で最適)。値に `w` を含むと、解き直しにも長い窓の進みの判定
            // (上限の半分を過ぎてから、窓は上限の 1/4、伸びが出発からの伸びの `ENOMOTO_T_MIP_CUT0_RETRY_FRAC` (既定 1e-3) 倍未満なら止める) を使う。
            // 解き直しが最適にならなければ、加える前の状態に戻してから既定どおりカットを外す
            // (`c0r_saved` は解き直しが最適にならなかったときに戻す、加える前の状態)
            let c0r = if cs_outer && !moved { env_str!("ENOMOTO_MIP_CUT0_RETRY").filter(|v| *v != "0") } else { None };
            let c0r = c0r.filter(|_| (round as usize) < tunable!("ENOMOTO_T_MIP_CUT0_RETRY_ROUNDS", 2usize, usize));
            let c0r_saved = (c0r.is_some() && !fail_restore).then(|| self.lp.save_state());
            let t_add0 = std::time::Instant::now();
            let dse_check = env_str!("ENOMOTO_MIP_DEBUG_DSE_CHECK").is_some() && !self.params.submip;
            if dse_check {
                self.lp.debug_dse_check(&format!("round {round} before add_rows"));
            }
            // 試作 `ENOMOTO_MIP_IBYLD`: 足す行の番号・族と、足す前の LP の値を覚える (行は `add_cut_rows` で `next_cut_id` から順に番号が付く)
            if let Some(f) = ib_fams {
                let obj = self.lp.objective();
                let id0 = self.next_cut_id;
                self.sep.ibyld.before_add(f, obj, id0);
            }
            if let Some(f) = dc_segs {
                super::dyncount::tab_added(round as usize, self.next_cut_id, &f);
            }
            let rd_id0 = self.next_cut_id;
            if let Some(f) = &cd_fams {
                let mr = self.lp.num_rows();
                let lr: Vec<Vec<(usize, f64)>> = (0..mr).map(|i| self.lp.row(i)).collect();
                let lb: Vec<(f64, f64)> = (0..mr).map(|i| self.lp.row_bounds(i)).collect();
                let act = self.lp.row_activities();
                super::cutdom::note(round as u64, f, &rows, &lr, &lb, &act, self.p.m, &self.dom.global_lo[..self.p.n], &self.dom.global_up[..self.p.n]);
            }
            self.add_cut_rows(&rows);
            if let Some(f) = &rd_fams {
                super::rowdeg::note_added(rd_id0, f);
            }
            if sl_on {
                self.sep.sl.bind(self.next_cut_id);
            }
            if dse_check {
                self.lp.debug_dse_check(&format!("round {round} after add_rows ({} rows)", rows.len()));
            }
            let add_secs = t_add0.elapsed().as_secs_f64();
            if prof {
                sepprof::add(sepprof::T_ADDROWS, add_secs);
            }
            let t_lp0 = std::time::Instant::now();
            let tk_lp0 = crate::ticks::total();
            let it0 = self.lp.total_iterations();
            // 1 回の LP の上限を反復で決める (時間の上限は安全網)。根の LP の反復の 0.1 倍以上という下限 (`ENOMOTO_T_MIP_CUT_LP_WORK`) は、`CUTLPCAP` の `c` の
            // 下限 (根の LP の反復以上) にいつも覆われるので 2026-12-24 になくした (analysis/dynparam_20261223/remove_cuts.md)
            let lim = if bg_work.is_some() {
                bg_work_lim0.max((lp_work_prev * ok_lp_iters as f64) as u64)
            } else if cs_outer { ((lp_work_prev * ok_lp_iters as f64) as u64).max(1000) } else { 10 * root_iters.max(100) + 10_000 };
            // 試作 `ENOMOTO_MIP_CUT_LP_CAP_ROBUST` の `s`: 問題の大きさの下限
            let lim = if rob_s {
                let a = tunable!("ENOMOTO_T_MIP_CUT_LP_CAP_ROBUST_ROWS", 2.0, f64) * self.lp.num_rows() as f64;
                let b = tunable!("ENOMOTO_T_MIP_CUT_LP_CAP_ROBUST_ROOT", 2.0, f64) * rob_root as f64;
                lim.max(a.max(b) as u64)
            } else {
                lim
            };
            // 試作 `ENOMOTO_MIP_HO4_CUT0` (analysis/highs_only_20261105/G4.md、既定では使わない): 主の根のカットのループで、下界がまだ
            // 根の LP の値から動いていない間 (多くは 0 ラウンド目) のカットの LP は、反復の上限を `ENOMOTO_T_MIP_HO4_CUT0_MULT` (既定 2)
            // x 根の LP の反復より小さくせず、進みの判定 (`p`) で打ち切らない (時間の上限は安全網として残す)。
            // neos-3216931-puriri・satellites2-60-fs・neos-873061 は 0 ラウンド目のカットの LP が進みの判定 (目的値が平らな窓) で
            // 外され、`ENOMOTO_MIP_CUT_LP_CAP_STOP` でループが止まって根の下界が根の LP のまま。HiGHS は最初の分離のラウンドに
            // 根の LP の 0.7〜1.6 倍の反復を使って下界を上げる
            let ho4_cut0 = cs_outer && !moved && env_str!("ENOMOTO_MIP_HO4_CUT0").is_some_and(|v| v != "moved");
            // `ENOMOTO_MIP_HO4_CUT0=moved` (G4.md 10 節): 1 回目は既定と同じ (上限・進みの判定・止まった状態を残さない) に解き、進みの判定で
            // 止まったときに、その LP の目的値が出発から相対 `ENOMOTO_T_MIP_HO4_CUT0_MOVED_TOL` (既定 1e-6) を超えて伸びていたときだけ、同じ
            // カットの LP を上限 `ENOMOTO_T_MIP_HO4_CUT0_MULT` x 根の LP の反復 (前処理の LP の最初の LP と大きい方) で進みの判定なしに解き直す
            // (止まった所からは続けない: 止まった状態を残すと、続けないときにも外した後の解き直しの頂点が変わるため。HO5_CUTLP_GAIN を見よ)
            let ho4m = cs_outer && !moved && env_str!("ENOMOTO_MIP_HO4_CUT0") == Some("moved");
            // 根の LP が前処理の LP の基底から数反復で終わった問題 (neos-873061 は 1 反復) では、前処理の LP の反復を基準にする
            let ho4_base = root_iters.max(super::HO4_PROBE_ITERS.with(|c| c.get())).max(100);
            let lim = if ho4_cut0 { lim.max((tunable!("ENOMOTO_T_MIP_HO4_CUT0_MULT", 2.0, f64) * ho4_base as f64) as u64) } else { lim };
            let lim = if cl_c {
                let b = (self.lp.num_rows() as u64).max(ho4_base);
                lim.max(b)
            } else {
                lim
            };
            // 試作 `ENOMOTO_MIP_CUTLPCAP` の検査用 (`ENOMOTO_T_MIP_CUTLPCAP_TESTCAP` = k > 0): 反復の上限を k にして `a` の解き直しを必ず通す (誤答の検査だけに使う)
            let lim = match tunable!("ENOMOTO_T_MIP_CUTLPCAP_TESTCAP", 0u64, u64) {
                k if k > 0 && cl.is_some() => k,
                _ => lim,
            };
            if cl_log {
                eprintln!("MIP: cut round {round}: CUTLPCAP cap {lim} cuts {} rows {} root_iters {root_iters} ok_iters {ok_lp_iters}", rows.len(), self.lp.num_rows());
            }
            if ho4_cut0 && self.params.verbose {
                eprintln!("MIP: cut round {round}: ENOMOTO_MIP_HO4_CUT0: iteration cap {lim}, no progress check");
            }
            // 1 回の LP の時間の上限 (全体の 2%、最低 1 秒): 数値的に悪条件の LP が残り時間を使い切るのを防ぐ
            let cap = if self.params.frac_tl().is_finite() { (self.cut_lp_time_frac() * self.params.frac_tl()).max(1.0) } else { f64::INFINITY };
            let cap = cap.max(lp_cap_mult * ok_lp_secs);
            let cap = if cs_outer { cap * tunable!("ENOMOTO_T_MIP_CUT_LP_WORK_TIME_MULT", 5.0, f64) } else { cap };
            // 裏のカットの写しの 1 回の LP の上限 (analysis/bgx_check1_20261102.md)。写しの `time_limit` は主の残り時間なので、
            // 上限は主 (60 秒の 2% = 1.2 秒) より短い 1.0 秒 (最低値) になる。physiciansched6-2 の遅い機械では、写しのカットの LP
            // (主と同じ頂点から 1200〜1700 反復) がこれに当たって 2 ラウンド続けてカットを全部外し、失敗 2 回でループを抜けていた
            // (ラウンドの記録 0、下界は上がらない)。
            // `ENOMOTO_MIP_BG_CUTS_LP_CAP` = m (試作、既定では使わない): 写しでは上限を主の根の LP の時間の m 倍より短くしない。
            // `ENOMOTO_T_MIP_BG_CUTS_LP_CAP_SECS` = s (診断、既定 0 で使わない): 写しの上限を s 秒にする (遅い機械の真似)
            let cap = if job.is_some() {
                let s = tunable!("ENOMOTO_T_MIP_BG_CUTS_LP_CAP_SECS", 0.0, f64);
                let m = env_str!("ENOMOTO_MIP_BG_CUTS_LP_CAP").and_then(|v| v.parse::<f64>().ok()).unwrap_or(0.0);
                let c = if s > 0.0 { s } else { cap };
                let c = c.max(m * super::solver::BG_ROOT_LP_SECS.with(|c| c.get()));
                // `ENOMOTO_MIP_BG_CUTS_LP_WORK`: 時間の上限は安全網 (上の反復の上限が本来の上限)
                if bg_work.is_some() { c * tunable!("ENOMOTO_T_MIP_BG_CUTS_LP_WORK_TIME_MULT", 5.0, f64) } else { c }
            } else {
                cap
            };
            // 試作 `ENOMOTO_MIP_S6_CUTLP_TCAP` = k (analysis/highs_slow_20261106/S6.md、既定では使わない): 主の根のカットのループ (外側の求解、
            // 裏のカットの写しでない) で、1 回のカットの LP の時間の上限を、このループで最適まで解けたカットの LP の最長の秒の k 倍
            // (最低 `ENOMOTO_T_MIP_S6_CUTLP_TCAP_MIN` 秒、既定 2) に押さえる (最適まで解けた LP がまだないうちは押さえない)。上限に当たった LP は
            // 既定と同じく外す。nexp-150-20-8-5 (600 秒) では普段のカットの LP は 1 秒未満なのに、ときどき 1 回が 4〜5 万反復・60 秒
            // (全体の 2% x 5 の安全網) に当たって外され、その 60 秒でループが根のカットの時間の上限に届いて止まっていた
            let s6_tcap = if job.is_none() && !self.params.submip && self.snap.is_none() && ok_lp_secs > 0.0 {
                env_str!("ENOMOTO_MIP_S6_CUTLP_TCAP").and_then(|v| v.parse::<f64>().ok()).filter(|k| *k > 0.0)
            } else {
                None
            };
            let cap = match s6_tcap {
                Some(k) => cap.min((k * ok_lp_secs).max(tunable!("ENOMOTO_T_MIP_S6_CUTLP_TCAP_MIN", 2.0, f64))),
                None => cap,
            };
            // 試作 `ENOMOTO_MIP_CUTFLAT` の `b`: 1 回の LP の上限を、ループの上限の残り (無ければ最適まで解けたカットの LP の最長の秒) までにする
            let cap = if cs_outer && cutflat('b') && ok_lp_secs > 0.0 {
                let rem = time_cap - (cap_clock_sep() - cap_base);
                let c2 = cap.min(rem.max(ok_lp_secs));
                if self.params.verbose && c2 < cap {
                    eprintln!("MIP: cut round {round}: CUTFLAT b: cut LP time cap {cap:.2}s -> {c2:.2}s (remaining {rem:.2}s, longest solved cut LP {ok_lp_secs:.2}s)");
                }
                c2
            } else {
                cap
            };
            if job.is_some() && self.params.verbose && round <= 1 {
                eprintln!("MIP: cut round {round}: background cut LP time cap {cap:.2}s{}", if bg_work.is_some() { format!(", iteration cap {lim}") } else { String::new() });
            }
            work_rounds += 1;
            // `CUTHARD`: この回りのカットの LP (解き直しを含む) の期限を、根のカットの時間の上限までの残りで切る。時計 (`cap_clock`) の
            // 残りを、このループで測った時計と壁時計の比で壁時計の秒に直す
            let hard_dl: Option<std::time::Instant> = if cut_hard && time_cap.is_finite() {
                let c = cap_clock_sep();
                let left = (time_cap - (c - cap_base)).max(0.0);
                let (ec, ew) = (c - t_loop0, t_loop0w.elapsed().as_secs_f64());
                let ratio = if ec > 1e-3 && ew > 1e-3 { (ew / ec).clamp(0.05, 20.0) } else { 1.0 };
                if self.params.verbose {
                    eprintln!("MIP: cut round {round}: CUTHARD: cut LP deadline in {:.2}s ({left:.2}s of the cap left on the clock, wall/clock {ratio:.3})", left * ratio);
                }
                Some(std::time::Instant::now() + crate::cancel::secs(left * ratio))
            } else {
                None
            };
            let hd = |d: Option<std::time::Instant>| match (d, hard_dl) {
                (Some(a), Some(b)) => Some(a.min(b)),
                (a, b) => a.or(b),
            };
            // `ENOMOTO_MIP_LPCAPTICK` の `c` ([`super::solver::lpcaptick`]): 上限を手間で数え、秒は番人だけにする (下の `CUTLPCAP` の `a` の解き直しも)
            // (1 スレッドのサブ MIP も同じ ([`super::solver::det1t_nonet`]): 混んだ台で supportcase42・neos-2746589-doon・satellites2-40 が割れた)
            let lp_tick = (cs_outer || (job.is_none() && super::solver::det1t_nonet())) && cap.is_finite() && hard_dl.is_none() && super::solver::lpcaptick('c');
            let lp_deadline = hd(if cap.is_finite() {
                Some(self.deadline_in(cap))
            } else {
                self.deadline
            });
            // 診断 (`ENOMOTO_MIP_DEBUG_DUMP_CUT_LP=ディレクトリ`): カットを足した LP と出発の基底を、求解の前の状態で
            // `<ディレクトリ>/cutlp_r<ラウンド>_<結果>.mps/.bas` に書き出す (analysis/lp_hang_20261021.md)
            let dump_dir = env_str!("ENOMOTO_MIP_DEBUG_DUMP_CUT_LP").filter(|_| !self.params.submip && job.is_none());
            let dump_state = dump_dir.as_ref().filter(|_| env_str!("ENOMOTO_MIP_DEBUG_CUT_LP_RESOLVE").is_some_and(|v| v.contains('v'))).map(|_| self.lp.save_state());
            let dump_basis = dump_dir.as_ref().map(|_| (self.lp.basis_cols(), self.lp.dse_weights()));
            // 書くのは求解の前の写し (先回りの分離 [`Self::cutpipe_solve`] を切らずに済み、道筋が変わらない)。`ENOMOTO_T_MIP_DEBUG_DUMP_CUT_LP_MIN` = k:
            // k 反復以上かかった LP だけを書く (既定 0 で全部)
            let dump_pre = dump_dir.as_ref().map(|_| self.lp.clone());
            // `ENOMOTO_MIP_CUT_DSE_EXACT` (試作、既定では使わない): カットを足した LP を、引き継いだ DSE 重みではなく出発の基底の
            // 厳密な重み (行ごとに BTRAN 1 回) から解く。引き継いだ重みは求解をまたいで更新を重ねるうちに厳密な値から大きく
            // 外れ (physiciansched6-2 では 1e8〜1e9 の重みが数百行)、カットを足した LP の反復が数倍〜十数倍に増えることがある
            // (analysis/lp_hang_20261021.md)
            // 試作 `ENOMOTO_MIP_BG_CUTS_DSE=x`: 裏のカットの写しの最初のカットの LP だけ同じく厳密な重みから (analysis/bgdse_20261102.md)
            let bg_dse_exact = job.is_some() && super::solver::BG_DSE_EXACT_FIRST.with(|c| c.replace(false));
            if bg_dse_exact && self.params.verbose {
                eprintln!("MIP: cut round {round}: background cut LP from the exact DSE weights");
            }
            let cut_dse_exact = (env_str!("ENOMOTO_MIP_CUT_DSE_EXACT").is_some() && !self.params.submip) || bg_dse_exact;
            // 試作 `ENOMOTO_MIP_BG_CUTS_DSE=q`・`=1q` (LP の始め)・`=qa`・`=1qa` (`ENOMOTO_T_MIP_BG_CUTS_DSE_AFTER` 反復目): 写しの最初のカットの LP の
            // 重みを `ENOMOTO_T_MIP_BG_CUTS_DSE_SAMPLE` (既定 32) 行の標本で厳密な値と比べ、判定値 (既定は 4 倍を超えてずれた行の割合) が
            // `ENOMOTO_T_MIP_BG_CUTS_DSE_DEV` (既定 0.1) を超えたときだけ全部の行を厳密に。既定の道筋には入れていない (analysis/bgdse_quality_20261102.md)
            let bg_dse_sample_mode = if job.is_some() && !cut_dse_exact { super::solver::BG_DSE_SAMPLE_FIRST.with(|c| c.replace(0)) } else { 0 };
            let bg_dse_sample = bg_dse_sample_mode > 0;
            if bg_dse_sample {
                let k = tunable!("ENOMOTO_T_MIP_BG_CUTS_DSE_SAMPLE", 32usize, usize);
                let dev = tunable!("ENOMOTO_T_MIP_BG_CUTS_DSE_DEV", 0.1, f64);
                // 判定に使う統計 (`ENOMOTO_T_MIP_BG_CUTS_DSE_STAT`): 0 = 全体の |ln| の中央値、1 = 全体のばらつき、2 = 主実行不能な行のばらつき、
                // 3 = 全体の 4 倍を超えてずれた行の割合 (既定)、4 = 主実行不能な行の同じ割合
                let stat = tunable!("ENOMOTO_T_MIP_BG_CUTS_DSE_STAT", 3u8, u8);
                crate::simplex::slope_intercept_dual::DSE_SAMPLE_RESULT.with(|c| c.set(None));
                let after = if bg_dse_sample_mode == 2 { tunable!("ENOMOTO_T_MIP_BG_CUTS_DSE_AFTER", 500usize, usize).max(1) } else { 0 };
                crate::simplex::slope_intercept_dual::DSE_SAMPLE_ONCE.with(|c| c.set(Some((k, dev, stat, after))));
            }
            if cut_dse_exact {
                crate::simplex::slope_intercept_dual::DSE_EXACT_ONCE.store(true, std::sync::atomic::Ordering::Relaxed);
            }
            // `ENOMOTO_MIP_ROOT_CUT_CUTOFF`: 打ち切り値 (根を閉じられるときだけ)
            let cut_cutoff = if root_cutoff && self.root_gap_closed_at(f64::INFINITY) { self.prune_limit() - p.offset } else { f64::INFINITY };
            // 試作 `ENOMOTO_MIP_CUT_LP_CAP_ROBUST` の `d`・`p`: `d` は止まったところから続けるので、止まった基底を残させ、外すときのために
            // 加える前の状態を取っておく。`p` は上限の後を目的値の進みで打ち切る (反復の上限は安全網)
            let prev_lp_obj = self.lp.objective();
            // 試作 `ENOMOTO_MIP_CUTLP_BG` (既定は切、analysis/tickscan_20261224 の 3 節): カットを足した LP (打ち切りの後の解き直しを含む) の双対の比の
            // テストを、木の重いノードの LP の既定 (`ENOMOTO_MIP_NODELP_BFRT_GROUP=h`) と同じ `gz` (Harris の組ごとの BFRT、組の |alpha| 最大を入れる) に
            // する。既定の比のテストは |alpha| = 5e-9 の軸を採って特異に近い基底に入り、そこを渡り歩くことがある
            // (nursesched-medium04 の 11 周目: 同じ出発の基底から既定 38654 反復、`gz` 27 反復)
            _lap = super::tkscan::span("root_cuts/lp");
            let cutlp_bg = env_str!("ENOMOTO_MIP_CUTLP_BG").is_some_and(|v| v != "0" && v != "off").then(crate::simplex::slope_intercept_dual::BfrtGroupScope::new);
            let solve_lim = if rob_p && !ho4_cut0 {
                let w = ((tunable!("ENOMOTO_T_MIP_CUT_LP_CAP_ROBUST_WIN", 0.25, f64) * lim as f64) as usize).max(50);
                let frac = tunable!("ENOMOTO_T_MIP_CUT_LP_CAP_ROBUST_FRAC", 0.01, f64);
                crate::simplex::mip_lp::PROGRESS_STOP_ONCE.with(|c| c.set(Some((lim as usize, w, frac, prev_lp_obj))));
                if super::dyncount::on() && !self.params.submip {
                    crate::simplex::slope_intercept_dual::prog_ser_begin(lim as usize / 2, w / 2);
                }
            super::dyncount_cuts::tk("lp0");
                ((tunable!("ENOMOTO_T_MIP_CUT_LP_CAP_ROBUST_HARD", 10.0, f64) * lim as f64) as u64).max(lim)
            } else {
                lim
            };
            if rob_d || ho5_gain > 0.0 {
                crate::simplex::mip_lp::FORCE_RESUME_ONCE.with(|c| c.set(true));
            }
            // 試作 `ENOMOTO_MIP_CUTPIPE` ([`cutpipe_mode`]): 空いたコアがあれば LP を別のスレッドで解き、その間に x_k を先回りで分離する
            let pipe_go = cutpipe.is_some() && super::fj::free_cores() >= 1 && !crate::ticks::has_gate() && !self.sep.tls.probe_tk.1.is_finite() && !self.time_up() && pipe_sl.1 >= pipe_sl.0;
            // 試作 `ENOMOTO_MIP_ALTROOT` の `l`: 根の番の残りの手間を、この周のカットの LP (解き直しを含む) の期限にする
            let alt_left = self.sep.alt_turn.and_then(|t| t.lp_budget(crate::ticks::total()));
            let alt_budget = alt_left.map(crate::ticks::budget_guard);
            let mut st = if pipe_go && alt_left.is_none() {
                let (st, spec, sl) = self.cutpipe_solve(&x, SolveLimits { iteration_limit: solve_lim, cutoff: cut_cutoff, deadline: lp_deadline });
                pipe_spec = Some(spec);
                pipe_sl = sl;
                st
            } else {
                let t = std::time::Instant::now();
                let tick = lp_tick;
                let st = {
                    let _budget = tick.then(|| crate::ticks::budget_guard(cap * 1e9));
                    let deadline = if tick { Some(self.deadline_in(super::solver::net_secs(10.0 * cap))) } else { lp_deadline };
                    self.lp.solve(&SolveLimits { iteration_limit: solve_lim, cutoff: cut_cutoff, deadline })
                };
                pipe_sl.1 = t.elapsed().as_secs_f64();
                st
            };
            // 試作 `ENOMOTO_MIP_HO5_CUTLP_GAIN` ([`ho5_cutlp_gain`]): 上限 (進みの判定) で止まったカットの LP が、出発の目的値から
            // 大きく伸びていたら、外さずに止まったところから続けて解き切る
            if ho5_gain > 0.0 && rob_p && matches!(st, LpStatus::IterationLimit) && !self.time_up() && !stopped(&job) {
                if let Some((it, _gain, total)) = crate::simplex::slope_intercept_dual::ext_progress_stopped() {
                    if total >= ho5_gain * prev_lp_obj.abs().max(1.0) {
                        let it1 = self.lp.total_iterations();
                        let mult = tunable!("ENOMOTO_T_MIP_HO5_CUTLP_GAIN_TIME_MULT", 3.0, f64);
                        let d = hd(if cap.is_finite() {
                            Some(self.deadline_in(mult * cap))
                        } else {
                            self.deadline
                        });
                        let lim2 = ((tunable!("ENOMOTO_T_MIP_HO5_CUTLP_GAIN_ITER_MULT", 50.0, f64) * lim as f64) as u64).max(2 * self.lp.num_rows() as u64);
                        let st0 = st;
                        st = self.lp.solve(&SolveLimits { iteration_limit: lim2, cutoff: cut_cutoff, deadline: d });
                        if self.params.verbose {
                            eprintln!(
                                "MIP: cut round {round}: HO5 cut LP gain {total:.3e} >= {ho5_gain} x |{prev_lp_obj:.6e}| at iter {it} ({st0:?}); continued (cap {lim2}): {st:?} after {} more iters, obj {:.10e}",
                                self.lp.total_iterations() - it1,
                                self.lp.objective()
                            );
                        }
                    }
                }
            }
            crate::simplex::mip_lp::FORCE_RESUME_ONCE.with(|c| c.set(false));
            crate::simplex::mip_lp::PROGRESS_STOP_ONCE.with(|c| c.set(None));
            if rob_p && !ho4_cut0 && self.params.verbose {
                if let Some((it, gain, total)) = crate::simplex::slope_intercept_dual::ext_progress_stopped() {
                    eprintln!("MIP: cut round {round}: cut LP stopped by the progress check at iter {it} (cap {lim}): window gain {gain:.3e}, gain from the start {total:.3e} ({} iters)", self.lp.total_iterations() - it0);
                } else if self.lp.total_iterations() - it0 > lim {
                    eprintln!("MIP: cut round {round}: cut LP went past the cap {lim} on progress: {st:?} after {} iters", self.lp.total_iterations() - it0);
                }
            }
            if ho4m && st == LpStatus::IterationLimit && !self.time_up() && !stopped(&job) {
                if let Some((it, _gain, total)) = crate::simplex::slope_intercept_dual::ext_progress_stopped() {
                    let thr = tunable!("ENOMOTO_T_MIP_HO4_CUT0_MOVED_TOL", 1e-6, f64) * prev_lp_obj.abs().max(1.0);
                    if total.is_finite() && total > thr {
                        let base = root_iters.max(super::HO4_PROBE_ITERS.with(|c| c.get())).max(100);
                        let lim2 = (tunable!("ENOMOTO_T_MIP_HO4_CUT0_MULT", 2.0, f64) * base as f64) as u64;
                        let it1 = self.lp.total_iterations();
                        st = self.lp.solve(&SolveLimits { iteration_limit: lim2, cutoff: cut_cutoff, deadline: lp_deadline });
                        if self.params.verbose {
                            eprintln!("MIP: cut round {round}: ENOMOTO_MIP_HO4_CUT0=moved: stopped at iter {it} after a gain of {total:.3e} from the start; re-solved with the cap {lim2}: {st:?} after {} iters", self.lp.total_iterations() - it1);
                        }
                    } else if self.params.verbose {
                        eprintln!("MIP: cut round {round}: ENOMOTO_MIP_HO4_CUT0=moved: stopped at iter {it}, gain from the start {total:.3e}; not moved, dropped as by default");
                    }
                }
            }
            let mut c0r_failed = false;
            if let (Some(mode), Some(ss)) = (c0r, c0r_saved.as_ref()) {
                if rob_p && st == LpStatus::IterationLimit && !self.time_up() && !stopped(&job) {
                    if let Some((it, _gain, total)) = crate::simplex::slope_intercept_dual::ext_progress_stopped() {
                        let thr = tunable!("ENOMOTO_T_MIP_CUT0_RETRY_TOL", 1e-6, f64) * prev_lp_obj.abs().max(1.0);
                        let it_first = self.lp.total_iterations() - it0;
                        let secs_first = t_lp0.elapsed().as_secs_f64();
                        if total.is_finite() && total > thr {
                            let base = root_iters.max(super::HO4_PROBE_ITERS.with(|c| c.get())).max(self.lp.num_rows() as u64).max(100);
                            let lim2 = (tunable!("ENOMOTO_T_MIP_CUT0_RETRY_MULT", 2.0, f64) * base as f64) as u64;
                            // `c`: 解き直しを `ENOMOTO_T_MIP_CUT0_RETRY_CHUNK` 反復 (既定は上限の 1/40、最低 500) ずつに区切り (止まった所から続ける)、
                            // 解き直しにかかった時間が根の LP の時間の `ENOMOTO_T_MIP_CUT0_RETRY_COLD` 倍 (既定 1) を超えても終わらなければ、残りを
                            // 全スラック基底から解く (全スラック基底から解く費用の目安が根の LP の時間なので、合わせて高々その 2 倍ほどで済む。
                            // 根の LP が 1000 反復未満なら見ない)
                            let root_rate = if root_iters >= 1000 && self.root_lp_secs > 0.0 { self.root_lp_secs / root_iters as f64 } else { 0.0 };
                            let rate = secs_first / it_first.max(1) as f64;
                            let chunked = mode.contains('c') && root_rate > 0.0;
                            let cold_secs = tunable!("ENOMOTO_T_MIP_CUT0_RETRY_COLD", 1.0, f64) * self.root_lp_secs;
                            let chunk = if chunked { tunable!("ENOMOTO_T_MIP_CUT0_RETRY_CHUNK", (lim2 / 40).max(500), u64) } else { lim2 };
                            if mode.contains('w') && !chunked {
                                let w = (lim2 / 4).max(50) as usize;
                                let frac = tunable!("ENOMOTO_T_MIP_CUT0_RETRY_FRAC", 1e-3, f64);
                                crate::simplex::mip_lp::PROGRESS_STOP_ONCE.with(|c| c.set(Some(((lim2 / 2) as usize, w, frac, prev_lp_obj))));
                            }
                            let it1 = self.lp.total_iterations();
                            let t1 = std::time::Instant::now();
                            let mut slow: Option<(u64, f64)> = None;
                            let mut cold_it0 = it1;
                            loop {
                                // 全スラック基底に切り替えた後は、反復の上限を切り替えたところから数え直す
                                let done = self.lp.total_iterations() - cold_it0;
                                let left = lim2.saturating_sub(done);
                                if left == 0 {
                                    break;
                                }
                                let k = if chunked && slow.is_none() { chunk.min(left) } else { left };
                                if chunked && slow.is_none() {
                                    crate::simplex::mip_lp::FORCE_RESUME_ONCE.with(|c| c.set(true));
                                }
                                let (i2, t2) = (self.lp.total_iterations(), std::time::Instant::now());
                                st = self.lp.solve(&SolveLimits { iteration_limit: k, cutoff: cut_cutoff, deadline: lp_deadline });
                                crate::simplex::mip_lp::FORCE_RESUME_ONCE.with(|c| c.set(false));
                                if !chunked || slow.is_some() || st != LpStatus::IterationLimit || self.time_up() || stopped(&job) {
                                    break;
                                }
                                let r2 = t2.elapsed().as_secs_f64() / (self.lp.total_iterations() - i2).max(1) as f64;
                                if t1.elapsed().as_secs_f64() > cold_secs {
                                    slow = Some((self.lp.total_iterations() - it1, r2));
                                    // 新しい LP と同じ出発にする: 全スラック基底を、点 x = 0 から非基底の置き場所を推す形で渡す
                                    // (`set_basis` は直前の点から推すので、温かい道の途中の点が残り、puriri では全スラック基底からでも
                                    // 30568 反復かかった。x = 0 なら 20299 反復)。止まった所の置き場所 (`resume_nb`) も消える
                                    let b = self.lp.basis();
                                    let (n, m) = (b.col.len(), b.row.len());
                                    let cols: Vec<usize> = (n..n + m).collect();
                                    self.lp.set_basis_cols(&cols, Some(&vec![0.0; n]));
                                    cold_it0 = self.lp.total_iterations();
                                }
                            }
                            crate::simplex::mip_lp::PROGRESS_STOP_ONCE.with(|c| c.set(None));
                            if self.params.verbose {
                                eprintln!(
                                    "MIP: cut round {round}: ENOMOTO_MIP_CUT0_RETRY: stopped at iter {it} after a gain of {total:.3e} from the start ({it_first} iters {secs_first:.2}s, {:.3} ms/iter vs root LP {:.3}); re-solved with the cap {lim2}{}: {st:?} after {} iters {:.2}s, obj {:.10e}",
                                    1e3 * rate,
                                    1e3 * root_rate,
                                    slow.map_or(String::new(), |(i, r)| format!(" (past {cold_secs:.2}s at {i} iters, last {:.3} ms/iter; the rest from the slack basis)", 1e3 * r)),
                                    self.lp.total_iterations() - it1,
                                    t1.elapsed().as_secs_f64(),
                                    self.lp.objective()
                                );
                            }
                            c0r_failed = st != LpStatus::Optimal;
                        } else if self.params.verbose {
                            eprintln!("MIP: cut round {round}: ENOMOTO_MIP_CUT0_RETRY: stopped at iter {it}, gain from the start {total:.3e}; not moved, dropped as by default");
                        }
                    }
                }
                let _ = ss;
            }
            // `d`: 上限 (反復・時間) に当たったら、上限を倍にして止まったところからもう 1 回だけ続ける
            if rob_d && matches!(st, LpStatus::IterationLimit | LpStatus::TimeLimit) && !self.time_up() && !stopped(&job) {
                let it1 = self.lp.total_iterations();
                let d = hd(if cap.is_finite() { Some(self.deadline_in(2.0 * cap)) } else { self.deadline });
                let st0 = st;
                st = self.lp.solve(&SolveLimits { iteration_limit: 2 * solve_lim, cutoff: cut_cutoff, deadline: d });
                if self.params.verbose {
                    eprintln!("MIP: cut round {round}: cut LP hit the cap ({st0:?}, {} iters); continued with twice the cap {}: {st:?} after {} more iters", it1 - it0, 2 * solve_lim, self.lp.total_iterations() - it1);
                }
            }
            crate::simplex::slope_intercept_dual::DSE_EXACT_ONCE.store(false, std::sync::atomic::Ordering::Relaxed);
            if bg_dse_sample {
                crate::simplex::slope_intercept_dual::DSE_SAMPLE_ONCE.with(|c| c.set(None));
                crate::simplex::slope_intercept_dual::DSE_SAMPLE_LATE.with(|c| c.set(None));
                if self.params.verbose {
                    match crate::simplex::slope_intercept_dual::DSE_SAMPLE_RESULT.with(|c| c.take()) {
                        Some(r) => eprintln!(
                            "MIP: cut round {round}: background DSE sample: {} / {} rows, median |ln(exact/cur)| {:.3}, mean ln {:.3}, max {:.3}, spread {:.3}, frac>4x {:.3}; infeasible {} / {} rows, median |ln| {:.3}, mean ln {:.3}, spread {:.3}, frac>4x {:.3}; value {:.3} at iter {} ({:.3}s); exact weights {} ({:.3}s)",
                            r.all.n, r.m, r.all.med_abs, r.all.mean, r.all.max_abs, r.all.spread, r.all.frac, r.inf.n, r.n_inf, r.inf.med_abs, r.inf.mean, r.inf.spread, r.inf.frac, r.value, r.iter, r.sample_secs,
                            match r.full { 1 => "computed", 2 => "stopped", _ => "not computed" }, r.full_secs
                        ),
                        None => eprintln!("MIP: cut round {round}: background DSE sample: not taken (LP finished before the check, {} iters, or not a warm start)", self.lp.total_iterations() - it0),
                    }
                }
            }
            if let Some(dir) = dump_dir.as_ref().filter(|_| self.lp.total_iterations() - it0 >= tunable!("ENOMOTO_T_MIP_DEBUG_DUMP_CUT_LP_MIN", 0u64, u64)) {
                let prefix = format!("{dir}/cutlp_r{round}_{st:?}");
                let (b, w) = dump_basis.as_ref().unwrap();
                let r = dump_pre.as_ref().unwrap().dump_lp(&prefix, b.as_deref(), w.as_deref());
                eprintln!("MIP: cut round {round}: LP {st:?} after {} iters ({:.3}s), written to {prefix}.mps/.bas ({r:?})", self.lp.total_iterations() - it0, t_lp0.elapsed().as_secs_f64());
                // 診断 (`ENOMOTO_MIP_DEBUG_CUT_LP_RESOLVE`): 上限で止まった LP を、同じスレッドで新しい LP として解き直す
                if (st == LpStatus::TimeLimit || (dump_state.is_some() && self.lp.total_iterations() - it0 > lim)) && env_str!("ENOMOTO_MIP_DEBUG_CUT_LP_RESOLVE").is_some() {
                    self.lp.resolve_fresh_debug(b.as_deref(), w.as_deref());
                    if let Some(s) = &dump_state {
                        self.lp.resolve_variants_debug(s);
                    }
                }
            }
            // 1 回の LP の時間の上限で止まったとき、カットを外さずに同じ上限でもう `ENOMOTO_T_MIP_CUT_LP_CONTINUE_MAX` 回 (既定 2) まで
            // 解き続ける (根のカットの時間の上限を過ぎていても。`CUT_EXTEND`・`rch` の `L` で使う。単独の試作
            // `ENOMOTO_MIP_CUT_LP_CONTINUE` は 2026-11-18 に削除)。
            // physiciansched6-2 (同値の代入の後) では 1 ラウンドに数百本のカットを入れた LP が上限 (3 秒) を少し超え、外したカットの
            // 分の反復が無駄になり、2 回で根のカットのループが止まっていた
            if st == LpStatus::TimeLimit && (extend_on || self.rch_part('L')) && !self.params.submip {
                for _ in 0..tunable!("ENOMOTO_T_MIP_CUT_LP_CONTINUE_MAX", 2usize, usize) {
                    if self.time_up() || stopped(&job) {
                        break;
                    }
                    let d = hd(Some(self.deadline_in(cap)));
                    st = self.lp.solve(&SolveLimits { iteration_limit: lim, cutoff: cut_cutoff, deadline: d });
                    if self.params.verbose {
                        eprintln!("MIP: cut round {round}: LP continued after the time limit: {st:?}");
                    }
                    if st != LpStatus::TimeLimit {
                        break;
                    }
                }
            }
            // `ENOMOTO_T_MIP_CUT_LP_RETRY` = k (> 0、試作): 1 回の LP の時間の上限で止まったら、カットを外す前に同じ基底から
            // もう k 倍の時間だけ解き続ける。mzzv42z (10460 行) に implied bound カット 300 本余りを一度に入れると LP が
            // 1700 反復ほどかかり、上限 1.2 秒 (60 秒の 2%) に当たる回と当たらない回があって、当たると全部捨てて根の下界が
            // -21534 のまま終わる (当たらなければ -21203)
            // `ENOMOTO_MIP_GR_AUTO` (試作): 一般整数の列がある問題だけ 4 倍 (G のカットを入れた LP を捨てないため)
            let mut retry = tunable!("ENOMOTO_T_MIP_CUT_LP_RETRY", 0.0, f64);
            if retry == 0.0 && st == LpStatus::TimeLimit && super::gr_auto() && super::implbd_genint_for(&p.is_int, &p.col_lo, &p.col_up) {
                retry = 4.0;
            }
            if st == LpStatus::TimeLimit && retry > 0.0 && cap.is_finite() && !self.time_up() {
                let _budget = lp_tick.then(|| crate::ticks::budget_guard(retry * cap * 1e9));
                let d = hd(Some(self.deadline_in(if lp_tick { super::solver::net_secs(10.0 * retry * cap) } else { retry * cap })));
                st = self.lp.solve(&SolveLimits { iteration_limit: lim, cutoff: cut_cutoff, deadline: d });
                if self.params.verbose {
                    eprintln!("MIP: cut round {round}: LP hit the time cap; continued for up to {:.2}s more: {st:?}", retry * cap);
                }
            }
            super::dyncount_cuts::tk("lp1");
            let dcc_lp = crate::simplex::slope_intercept_dual::prog_ser_take().map(|s| (s, st, self.lp.total_iterations() - it0, rows.len()));
            // 試作 `ENOMOTO_MIP_CUTLPCAP` の `a`: 上限に当たったら、効き目の大きい半分を残して加える前の状態から解き直す
            if let Some(ss) = cl_saved.as_ref().filter(|_| matches!(st, LpStatus::IterationLimit | LpStatus::TimeLimit)) {
                let amin = tunable!("ENOMOTO_T_MIP_CUTLPCAP_AMIN", 5usize, usize).max(1);
                let mut order: Vec<usize> = (0..rows.len()).collect();
                order.sort_by(|&i, &j| row_effs[j].partial_cmp(&row_effs[i]).unwrap_or(std::cmp::Ordering::Equal).then(i.cmp(&j)));
                let mut keep = rows.len();
                // `CUTHARD`: 期限を過ぎたら半分ずつの解き直しを続けない
                while matches!(st, LpStatus::IterationLimit | LpStatus::TimeLimit) && keep / 2 >= amin && !self.time_up() && !stopped(&job) && hard_dl.is_none_or(|h| std::time::Instant::now() < h) && !(alt_left.is_some() && crate::ticks::over()) {
                    keep /= 2;
                    let mut remove = vec![false; self.lp.num_rows()];
                    for r in remove.iter_mut().skip(saved_rows) {
                        *r = true;
                    }
                    self.delete_lp_rows(&remove);
                    if self.lp.num_rows() != saved_rows {
                        break;
                    }
                    self.lp.restore_state(ss);
                    let mut idx: Vec<usize> = order[..keep].to_vec();
                    idx.sort_unstable();
                    let sub: Vec<(Vec<(usize, f64)>, f64, f64)> = idx.iter().map(|&i| rows[i].clone()).collect();
                    self.add_cut_rows(&sub);
                    if rob_p {
                        let w = ((tunable!("ENOMOTO_T_MIP_CUT_LP_CAP_ROBUST_WIN", 0.25, f64) * lim as f64) as usize).max(50);
                        let frac = tunable!("ENOMOTO_T_MIP_CUT_LP_CAP_ROBUST_FRAC", 0.01, f64);
                        crate::simplex::mip_lp::PROGRESS_STOP_ONCE.with(|c| c.set(Some((lim as usize, w, frac, prev_lp_obj))));
                    }
                    let _budget = lp_tick.then(|| crate::ticks::budget_guard(cap * 1e9));
                    let d = hd(if cap.is_finite() {
                        Some(self.deadline_in(if lp_tick { super::solver::net_secs(10.0 * cap) } else { cap }))
                    } else {
                        self.deadline
                    });
                    let it1 = self.lp.total_iterations();
                    st = self.lp.solve(&SolveLimits { iteration_limit: solve_lim, cutoff: cut_cutoff, deadline: d });
                    crate::simplex::mip_lp::PROGRESS_STOP_ONCE.with(|c| c.set(None));
                    if self.params.verbose {
                        eprintln!(
                            "MIP: cut round {round}: CUTLPCAP a: kept {keep} of {} cuts by efficacy and re-solved: {st:?} after {} iters, obj {:.10e}",
                            rows.len(),
                            self.lp.total_iterations() - it1,
                            self.lp.objective() + p.offset
                        );
                    }
                    if st == LpStatus::Optimal {
                        rows = idx.iter().map(|&i| rows[i].clone()).collect();
                        lp_cap_cuts = lp_cap_cuts.min(keep.max(amin));
                    }
                }
            }
            if let Some((s, st1, it1, nrow)) = dcc_lp {
                // 数え: LP 1 回の記録 (上限の成分と、打ち切りの窓の半分の間隔の下界)。集計は analysis/dynparam_20261223/sweep_cuts/ana.py
                let pts: Vec<String> = s.pts.iter().map(|&(i, b)| if b.is_finite() { format!("[{i},{b:.12e}]") } else { format!("[{i},null]") }).collect();
                eprintln!(
                    "DYNLP {{\"round\":{round},\"bg\":{},\"ncut\":{nrow},\"nrows\":{},\"root\":{root_iters},\"base\":{ho4_base},\"ok\":{ok_lp_iters},\"bglim\":{bg_work_lim0},\"bgroot\":{},\"lim\":{lim},\"st1\":\"{st1:?}\",\"it1\":{it1},\"st\":\"{st:?}\",\"kept\":{},\"start\":{:.12e},\"pts\":[{}]}}",
                    job.is_some() as u8,
                    saved_rows + nrow,
                    super::solver::BG_ROOT_ITERS.with(|c| c.get()),
                    self.lp.num_rows().saturating_sub(saved_rows),
                    if s.start.is_finite() { s.start } else { 0.0 },
                    pts.join(",")
                );
            }
            let alt_over = alt_left.is_some() && crate::ticks::over();
            drop(alt_budget);
            drop(cutlp_bg);
            _lap = super::tkscan::span("root_cuts/post");
            self.sb_iters += 0;
            loop_iters += self.lp.total_iterations() - it0;
            lp_tot += t_lp0.elapsed().as_secs_f64();
            loop_lp_tk += crate::ticks::total() - tk_lp0;
            self.sep.last_cut_lp_secs = t_lp0.elapsed().as_secs_f64();
            if prof {
                sepprof::add(sepprof::T_LP, t_lp0.elapsed().as_secs_f64());
            }
            let _ = it0;
            if sl_on {
                self.sl_after_lp(st);
            }
            // `ENOMOTO_MIP_ROOT_CUT_CUTOFF`: LP の下界が打ち切り値に届いた (カットは大域的に成り立つので問題全体の下界)。根を閉じて終える
            if st == LpStatus::ObjectiveBound && cut_cutoff.is_finite() {
                self.root_cut_lb = self.root_cut_lb.max(cut_cutoff + p.offset);
                if self.root_gap_closed() {
                    if self.params.verbose {
                        eprintln!("MIP: cut round {round}: the cut LP reached the cutoff {:.10e}; root closed", cut_cutoff + p.offset);
                    }
                    closed_by_cutoff = true;
                    cutstop = "cutoff";
                    break;
                }
            }
            // `ENOMOTO_MIP_CUTINF` ([`Solver::cut_lp_proves_infeasible`]): 暫定解も打ち切り値もない間にカットの LP が実行不能なら、Farkas の射線を
            // 外向きの丸めで確かめ、証明になれば根を閉じる (問題全体が実行不能)。確かめられなければ下の今までの道 (カットを外して続ける)。
            // 複数スレッドでは、別スレッドの FJ が見つけた解を先に受け取る (解があれば証明の方が誤りなので閉じない)
            if st == LpStatus::Infeasible && cs_outer && self.snap.is_none() && super::solver::cutinf_on() {
                let lim0 = self.prune_limit();
                let r = self.cut_lp_proves_infeasible();
                if r.is_some() {
                    self.join_fj_thread();
                    if self.lcgt.is_some() {
                        self.lcgt_drain();
                    }
                }
                let ok = r.is_some() && self.incumbent.is_none() && !(self.prune_limit() < f64::INFINITY);
                if self.params.verbose && crate::diag_on() {
                    eprintln!("MIP: cut round {round}: CUTINF: the cut LP is infeasible; {} (margin {r:?}, incumbent {}, {:.2}s)", if ok { "proved, root closed" } else { "not proved" }, self.incumbent.is_some(), self.start.elapsed().as_secs_f64());
                }
                // 試作 `ENOMOTO_MIP_CUTINF_INC=1` (既定は切、analysis/opt1217_20261228): 暫定解・打ち切り値があるとき。大域の境界とカットは
                // `lim0` より良い解を残すので、実行不能の証明は「`lim0` より良い解はない」になる (暫定解が最適)。別スレッドの解を受け取って
                // 上限が `lim0` より下がったなら、証明の方が誤りなので使わない
                if r.is_some() && !ok && lim0.is_finite() && super::solver::cutinf_inc() && !(self.prune_limit() < lim0) {
                    self.root_cut_lb = self.root_cut_lb.max(lim0);
                    if self.root_gap_closed() {
                        if self.params.verbose {
                            eprintln!("MIP: cut round {round}: CUTINF_INC: no solution better than the cutoff {lim0:.10e}; root closed");
                        }
                        closed_by_cutoff = true;
                        cutstop = "cutinf_inc";
                        break;
                    }
                }
                if ok {
                    self.root_cut_infeas = true;
                    user_log!("Root cuts: the LP with the cuts is infeasible ({:.2}s)", self.start.elapsed().as_secs_f64());
                    return false;
                }
            }
            // 試験用 (`ENOMOTO_MIP_CUTFAIL_CHECK` の `t`): 最初の失敗に見せかけ、下の確かめの道を通す
            let cf_test = lp_failures == 0 && !self.params.submip && job.is_none() && self.snap.is_none() && super::solver::cutfail_test();
            let st = if cf_test { LpStatus::Error } else { st };
            if st != LpStatus::Optimal {
                // 数値的に困ったら今回のカットを外して戻す
                let mut remove = vec![false; self.lp.num_rows()];
                for r in remove.iter_mut().skip(saved_rows) {
                    *r = true;
                }
                self.delete_lp_rows(&remove);
                // `ENOMOTO_MIP_CUT_FAIL_RESTORE`: 加える前の最適基底・LU・DSE 重みを戻す (行は加える前と同じ)
                if let Some(ss) = &saved_state {
                    self.lp.restore_state(ss);
                }
                // 試作 `ENOMOTO_MIP_CUT0_RETRY`: 解き直しが最適にならなかったら、加える前の状態に戻す
                if c0r_failed {
                    if let Some(ss) = &c0r_saved {
                        if self.lp.num_rows() == saved_rows {
                            self.lp.restore_state(ss);
                        }
                    }
                }
                // 試作 `ENOMOTO_MIP_CUT_LP_CAP_ROBUST` の `d`: 止まった基底からの解き直しにせず、加える前の最適基底に戻す
                if let Some(ss) = &rob_saved {
                    if self.lp.num_rows() == saved_rows {
                        self.lp.restore_state(ss);
                    }
                }
                let it2 = self.lp.total_iterations();
                let t_re = std::time::Instant::now();
                let lp_secs_failed = t_lp0.elapsed().as_secs_f64();
                let mut st2 = self.lp.solve(&SolveLimits { deadline: self.deadline, ..Default::default() });
                if cf_test && st2 == LpStatus::Optimal {
                    st2 = LpStatus::Error;
                }
                // `ENOMOTO_MIP_CUTFAIL_CHECK` ([`super::solver::cutfail_check`]): 外す前は最適だった LP が最適にならない。根の LP と同じく確かめる
                if matches!(st2, LpStatus::Infeasible | LpStatus::Error | LpStatus::IterationLimit) && !self.params.submip && job.is_none() && self.snap.is_none() && !self.time_up() && super::solver::cutfail_check() {
                    let st_raw = st2;
                    st2 = self.root_lp_recheck(st2, "LP without the cuts");
                    if st2 == LpStatus::Infeasible {
                        // 別スレッドが見つけた解を先に受け取る (解があれば実行不能ではない)
                        self.join_fj_thread();
                        if self.lcgt.is_some() {
                            self.lcgt_drain();
                        }
                        self.root_cut_infeas = self.incumbent.is_none() && !(self.prune_limit() < f64::INFINITY);
                    }
                    if self.params.verbose {
                        eprintln!("MIP: cut round {round}: CUTFAIL_CHECK: the LP without the cuts was {st_raw:?}, checked: {st2:?} ({:.2}s)", self.start.elapsed().as_secs_f64());
                    }
                    if self.root_cut_infeas {
                        user_log!("Root cuts: the LP is infeasible after removing the cuts ({:.2}s)", self.start.elapsed().as_secs_f64());
                        return false;
                    }
                }
                if self.params.verbose && saved_state.is_some() {
                    eprintln!("MIP: cut round {round}: re-solve from the saved state: {} iters", self.lp.total_iterations() - it2);
                }
                if self.params.verbose {
                    eprintln!(
                        "MIP: cut round {round}: LP status {st:?}, removed the cuts ({st2:?}; cut LP {} iters {lp_secs_failed:.2}s, re-solve {} iters {:.2}s, {:.2}s)",
                        it2 - it0,
                        self.lp.total_iterations() - it2,
                        t_re.elapsed().as_secs_f64(),
                        self.start.elapsed().as_secs_f64()
                    );
                }
                if self.params.verbose && st == LpStatus::TimeLimit {
                    if let Some(k) = s6_tcap {
                        eprintln!("MIP: cut round {round}: ENOMOTO_MIP_S6_CUTLP_TCAP={k}: cut LP time cap {cap:.2}s (longest solved cut LP {ok_lp_secs:.2}s)");
                    }
                }
                let capped = matches!(st, LpStatus::TimeLimit | LpStatus::IterationLimit);
                // `ENOMOTO_MIP_CUT_LP_HALVE`: 時間の上限に当たっただけなら、本数を半分にして続ける
                // (`ENOMOTO_MIP_BG_CUTS_LP_WORK=..h`: 写しでは反復の上限に当たったときも)
                let halve_now = !alt_over && ((lp_halve && st == LpStatus::TimeLimit) || (bg_halve && capped));
                if halve_now && st2 == LpStatus::Optimal && rows.len() > lp_halve_min && !self.time_up() && !stopped(&job) {
                    lp_cap_cuts = (rows.len() / 2).max(lp_halve_min);
                    if self.params.verbose {
                        eprintln!("MIP: cut round {round}: the LP with {} cuts hit the time cap ({st:?}); up to {lp_cap_cuts} cuts per round from now", rows.len());
                    }
                    continue;
                }
                loop_iters += self.lp.total_iterations() - it2;
                // 試作 `ENOMOTO_MIP_ALTROOT` の `l`: LP の途中で根の番の手間を使い切った。この周のカットは外したので、前の周までの下界で番を終える
                if alt_over && capped && st2 == LpStatus::Optimal {
                    if self.params.verbose {
                        eprintln!("MIP: cut round {round}: ALTROOT root turn ends: work of the last tree turn used up inside the cut LP ({st:?})");
                    }
                    cutstop = "alt_work";
                    break;
                }
                // `ENOMOTO_MIP_CUT_LP_CAP_STOP`: 1 回の LP の上限に当たったら止める (`flat` なら根の LP の値から動いていないときだけ)
                if capped && st2 == LpStatus::Optimal && lpcap_stop.is_some_and(|v| v != "flat" || !moved) {
                    if self.params.verbose {
                        eprintln!("MIP: cut round {round}: the cut LP hit the per-LP cap ({st:?}); stop (ENOMOTO_MIP_CUT_LP_CAP_STOP)");
                    }
                    cutstop = "lp_cap_stop";
                    break;
                }
                // 試作 `ENOMOTO_MIP_CUTFLAT` の `c`: 時間の上限で止まってカットを外したら止める
                if cs_outer && cutflat('c') && st == LpStatus::TimeLimit && st2 == LpStatus::Optimal {
                    if self.params.verbose {
                        eprintln!("MIP: cut round {round}: CUTFLAT c: the cut LP hit the time cap and the cuts were removed -> stop");
                    }
                    cutstop = "cutflat_c";
                    break;
                }
                // `ENOMOTO_T_MIP_CUT_FLAT_STOP`: 外したラウンドも動かないラウンドと数える
                if flat_stop > 0 && !moved && flat_fail && st2 == LpStatus::Optimal {
                    flat_rounds += 1;
                    if flat_rounds >= flat_stop {
                        if self.params.verbose {
                            eprintln!("MIP: cut loop: LP bound unchanged from the root LP for {flat_rounds} rounds (incl. a dropped round); stop (ENOMOTO_T_MIP_CUT_FLAT_STOP)");
                        }
                        cutstop = "flat_stop";
                        break;
                    }
                }
                // 1 回の失敗ではやめない (そのラウンドのカットだけ捨てて続ける。2 回目でやめる)
                lp_failures += 1;
                if job.is_none() && !self.params.submip {
                    super::dyncount_cuts::tally(super::dyncount_cuts::LP_FAILS, false, st2 == LpStatus::Optimal && lp_failures == 1, st2 == LpStatus::Optimal && lp_failures >= 2);
                }
                let max_fail = 2;
                if st2 != LpStatus::Optimal || lp_failures >= max_fail || env_str!("ENOMOTO_MIP_CUT_LP_FAIL_STOP").is_some() {
                    self.cutstop_log("lp_fail", round_ctr, max_rounds, phase2, stall, intobj_stall, first_obj, t_loop_wall, job.is_some(), Some(st2 == LpStatus::Optimal));
                    return st2 == LpStatus::Optimal;
                }
                continue;
            }
            ok_lp_secs = ok_lp_secs.max(t_lp0.elapsed().as_secs_f64());
            ok_lp_iters = ok_lp_iters.max(self.lp.total_iterations() - it0);
            cl_last_ok_cuts = rows.len();
            let obj = self.lp.objective();
            if lpcut_on {
                self.sep.lpcut.fixed0 = self.newly_fixed_ints();
                self.lpcut_note(&rows, &lpcut_new, saved_rows, &x, obj - prev_obj, round_ctr as i64, obj);
            }
            // 試作 `ENOMOTO_MIP_CUTSTOP_PERCUT` (利用者の案、HEAD5 の依頼 2026-12-13、既定は切): 今のラウンドの 1 本あたりの伸び (今 − 前) ÷ 今回の本数 が、
            // それまでの 1 本あたりの伸び (前 − カットの前の根の LP) ÷ それまでの本数 を下回ったら、今回のカットを外してループを終える (新しい閾値なし)
            if percut && !rows.is_empty() {
                let gain_now = (obj - prev_obj) / rows.len() as f64;
                let avg = if percut_n > 0 { (prev_obj - cut_lp0) / percut_n as f64 } else { f64::NEG_INFINITY };
                if gain_now < avg {
                    let mut remove = vec![false; self.lp.num_rows()];
                    for r in remove.iter_mut().skip(saved_rows) {
                        *r = true;
                    }
                    self.delete_lp_rows(&remove);
                    if let Some(ss) = &saved_state {
                        self.lp.restore_state(ss);
                    }
                    let st2 = self.lp.solve(&SolveLimits { deadline: self.deadline, ..Default::default() });
                    if self.params.verbose {
                        eprintln!(
                            "MIP: cut round {round}: CUTSTOP_PERCUT: gain per cut {gain_now:.4e} ({} cuts) < mean {avg:.4e} ({percut_n} cuts so far); removed the round's cuts ({st2:?}, obj {:.10e}) and stop",
                            rows.len(),
                            self.lp.objective() + p.offset
                        );
                    }
                    cutstop = "percut";
                    break;
                }
                percut_n += rows.len();
            }
            if bc_eff {
                super::bigmcyc_note_round(bc_cnt.0, bc_cnt.1, obj - prev_obj, t_lp0.elapsed().as_secs_f64(), t_loop_wall.elapsed().as_secs_f64(), obj - cut_lp0, round, self.params.verbose);
                bc_cnt = (0, 0);
            }
            // 最適に解けたカットの LP の値は問題全体の下界 (根を閉じる判定 [`Solver::root_gap_closed`] に使う)
            if job.is_none() && self.snap.is_none() {
                self.root_cut_lb = self.root_cut_lb.max(obj + p.offset);
                self.sumcut_note(self.root_cut_lb);
                if super::sumcut::lossless() && !self.params.submip {
                    super::sumcut::child_rows(obj + p.offset, &self.lp.row_duals(), &self.lp.reduced_costs_ref(), |i| (self.lp.row_ref(i), self.lp.row_bounds(i).0, self.lp.row_bounds(i).1), |j| self.lp.col_bounds(j));
                }
                self.note_root_proven(obj + p.offset);
                // `ENOMOTO_MIP_TREE4_RCUNION` (試作): このラウンドの LP の被約費用を根の被約費用による固定に足す
                self.tree4_rc_add(obj + p.offset);
            }
            // 試作 `ENOMOTO_MIP_HYBRID` の `r` ([`super::hybrid`]): 根のカットのラウンドの合間にも局所探索の役を時分けで回す
            // (木に入らずに時間が尽きる問題が多いため。貯えは木の間と同じく求解の始めから数える)
            // `a`: ALNS-CP の役も同じ所で回す ([`Solver::hybrid_root_tick`])
            // 試作 `ENOMOTO_MIP_NODEROLE` の `c`: LP の潜りの役も同じ所で回す
            // 試作 `ENOMOTO_MIP_CORE` (`t` のとき): core の役も同じ所で回す
            if (super::hybrid::has('r') || super::hybrid::has('a') || super::solver::noderole('c') || (super::hybrid::has('t') && super::corerole::core_on())) && job.is_none() && self.snap.is_none() && !self.params.submip && !super::solver::proof_only() && !self.time_up() {
                let c0 = super::cap_clock();
                self.hybrid_root_tick();
                // 試作 `ENOMOTO_MIP_NODEROLE` の `c`: 合間の役に使った時間は根のカットの時間の上限に数えない (上の段の除き方と同じ)。数えると、
                // 根のカットが自分の上限で止まる問題では、合間の潜りの分だけラウンドが減る (comp07-2idx 4T 種 1 の再スタートの後の根:
                // 潜り 2 本 2.5 秒でラウンド 8 → 7、下界 5.26 → 4.47。analysis/cpsatab_20261202 の 6 節)
                if super::solver::noderole('c') {
                    cap_base += super::cap_clock() - c0;
                }
            }
            // 試作 `ENOMOTO_MIP_BLOCKLNS` ([`super::blocklns`]): 1 スレッドで暫定解がない間、カットのラウンドの合間にも貯えの分だけ塊の大近傍探索を回す
            // (木に入らずに時間が尽きる問題が多いため)。使った時間は根のカットの時間の上限に数えない (NODEROLE の `c` と同じ除き方)
            if super::blocklns::on() && self.incumbent.is_none() && job.is_none() && self.snap.is_none() && !self.params.submip && !self.time_up() {
                let c0 = super::cap_clock();
                self.blk_tick();
                cap_base += super::cap_clock() - c0;
            }
            // 試作 `ENOMOTO_MIP_SUBMIPBANK` の `r` ([`super::submipbank`]): カットのラウンドの合間に、貯えがあれば sub-MIP (RINS か RENS) を回す。
            // 使った時間は根のカットの時間の上限に数えない (NODEROLE の `c` と同じ)
            if super::submipbank::on('r') && job.is_none() && self.snap.is_none() && !self.params.submip && !super::solver::proof_only() && !self.time_up() {
                let c0 = super::cap_clock();
                self.smb_root_tick(round);
                cap_base += super::cap_clock() - c0;
            }
            // 試作 `ENOMOTO_MIP_ROOTLCG` ([`super::hybrid::rootlcg`]): カットのラウンドの合間にも全体の LCG を回す。閉じたら根を閉じる
            if job.is_none() && self.snap.is_none() && self.root_lcg_tick(&format!("cut round {round}")) {
                cutstop = "rootlcg_closed";
                closed_by_cutoff = true;
                break;
            }
            // 試作 `ENOMOTO_MIP_RCLOOP` ([`Solver::rcloop_round`]): このラウンドの LP の被約費用と打ち切り値で大域的に固定し、伝播して
            // LP を解き直す。矛盾したら打ち切り値より良い解はないので、下界を打ち切り値にして閉じる
            if job.is_none() && !self.params.submip && self.snap.is_none() && super::solver::rcloop_on() && !self.rcloop_round(obj + p.offset, round) {
                self.root_cut_lb = self.root_cut_lb.max(self.prune_limit());
                cutstop = "rcloop_infeasible";
                if self.root_gap_closed() {
                    closed_by_cutoff = true;
                }
                break;
            }
            // `ENOMOTO_MIP_CUT_WIDEN_DOUBLE` (既定): 一気に行の数 (1000 本まで) に広げるのでなく、採り切っても動かないラウンドのたびに
            // 2 倍にする (50 -> 100 -> 200 -> ... -> 1000)。physiciansched6-2 では 50 本から一気に広げたラウンドで 247〜308 本が入り、
            // LP が 1 回の時間の上限に当たって全部外されていた (`ENOMOTO_MIP_CUT_LP_HALVE` の半分化と対になる)
            let widen_now = widen_on && (!widened || widen_double_on) && quota_full && (obj - prev_obj) / stall_scale(obj, prev_obj, p.offset, self.params.submip) <= 1e-4;
            if widen_now {
                let wide_max = p.m.min(tunable!("ENOMOTO_T_MIP_CUT_WIDE_MAX", 1000usize, usize));
                if !widened {
                    max_rounds = max_rounds.max(round_ctr + tunable!("ENOMOTO_T_MIP_CUT_WIDE_ROUNDS", 100usize, usize));
                }
                widened = true;
                adapt_max_cuts = if widen_double_on { (2 * max_cuts).min(wide_max) } else { wide_max }.max(max_cuts);
                if self.params.verbose {
                    eprintln!("MIP: cut round {round}: {max_cuts} cuts did not move the objective; up to {adapt_max_cuts} cuts per round from now");
                }
            }
            // 試作 `ENOMOTO_MIP_OPTFACE_PARCUTS` の `g`: 下界を上げたラウンドの後、LP で効いているカットの行 (まだ渡していないもの) を渡す
            if share_gated && obj > prev_obj + 1e-9 * obj.abs().max(1.0) {
                if let Some((sh, id)) = job.as_ref().and_then(|j| j.share.lock().unwrap().clone()) {
                    let duals = self.lp.row_duals();
                    let mut v = sh.cuts.lock().unwrap();
                    for i in self.p.m..self.lp.num_rows().min(duals.len()) {
                        if duals[i].abs() <= 1e-9 {
                            continue;
                        }
                        let c = self.lp.row(i);
                        let (_, u) = self.lp.row_bounds(i);
                        if !u.is_finite() {
                            continue;
                        }
                        let k: Vec<(usize, u64)> = c.iter().map(|&(j, a)| (j, a.to_bits())).collect();
                        if share_keys.contains(&k) || !share_pub.insert(k) {
                            continue;
                        }
                        v.push((id, c, u));
                    }
                }
            }
            if let Some(j) = &job {
                // 試作 `ENOMOTO_MIP_ERWAIT` の `k`: このラウンドの LP (最適) のカットの行と基底を取っておく (主が途中で止めたときに使う)
                if super::solver::erwait('b') && super::solver::erwait('k') {
                    let rows: Vec<(Vec<(usize, f64)>, f64, f64)> = (p.m..self.lp.num_rows())
                        .map(|i| {
                            let (l, u) = self.lp.row_bounds(i);
                            (self.lp.row(i), l, u)
                        })
                        .collect();
                    *j.last_ok.lock().unwrap() = Some((rows, obj + p.offset, round_ctr, self.lp.basis()));
                }
                if let Some(why) = j.record_round(obj + p.offset, self.lp.col_values(), self.lp.total_iterations(), phase2_on && !phase2) {
                    if self.params.verbose {
                        eprintln!("MIP: cut round {round}: background cuts stop by themselves ({why}, {} LP iters, obj {:.10e})", self.lp.total_iterations(), obj + p.offset);
                    }
                }
            }
            // 試作 `ENOMOTO_MIP_ROOTRACE`: 主のループのラウンドごとの (LP の反復の合計, 目的値) を残し、1 ラウンド目の後で写しを始めさせる
            if let Some(h) = self.rr_hist.as_mut() {
                h.push((self.lp.total_iterations(), obj + p.offset));
            }
            if let Some(j) = self.rr_signal.take() {
                j.rr_go.store(true, std::sync::atomic::Ordering::Release);
            }
            // 試作 `ENOMOTO_MIP_BG_CUTS_DETERM` の `c` (主が裏のカットの続きを回す): 直近の窓の伸びで停滞を決める
            if let Some(t) = &self.sep.alt_turn {
                if let Some(why) = t.stop(obj + p.offset, crate::ticks::total()) {
                    if self.params.verbose {
                        eprintln!("MIP: cut round {round}: ALTROOT root turn ends: {why} (obj {:.10e})", obj + p.offset);
                    }
                    cont_stop = true;
                }
            } else if let Some((_, win, eps)) = self.sep.cut_cont {
                obj_cont.push(obj + p.offset);
                if super::solver::window_stalled(&obj_cont, win, eps) {
                    if self.params.verbose {
                        eprintln!("MIP: cut round {round}: continued background cuts stalled (obj {:.10e})", obj + p.offset);
                    }
                    cont_stop = true;
                }
            }
            if dbg_sep {
                eprintln!(
                    "SEP round {round}: cands {ncands} (nnz {cand_nnz}) pool {pool_secs:.3}s select {sel_secs:.3}s add_rows {add_secs:.3}s LP {:.3}s ({} iters, {:.1} us/iter)",
                    t_lp0.elapsed().as_secs_f64(),
                    self.lp.total_iterations() - it0,
                    1e6 * t_lp0.elapsed().as_secs_f64() / (self.lp.total_iterations() - it0).max(1) as f64
                );
            }
            if env_str!("ENOMOTO_MIP_DEBUG_FC").is_some() && !self.params.submip {
                super::cuts::FC_STATS.with(|s| eprintln!("FC stats (calls, cuts, no SNF): {:?}", s.borrow()));
            }
            if job.is_none() && !self.params.submip && (tunable!("ENOMOTO_T_MIP_CLIQUE_FB_MARGINAL", 0usize, usize) > 0 || clique_cuts_mode() == Some("sigmoid_a")) {
                CLQFB_HIST.with(|h| h.borrow_mut().push(obj));
            }
            // `ENOMOTO_MIP_PAR4ROLE` の `a`: 主の周の下界を手伝いに知らせる (下界の伸びの止まり方 m を配分に使う)
            if job.is_none() && !self.params.submip {
                self.par4_publish(obj + p.offset);
                // 診断 `ENOMOTO_MIP_LRNDIAG` ([`super::lrncut`]): 学んだ不等式がこの周の LP 解を切るかを数える (rlpp_round の sync_lp の前に読む)
                if super::lrncut::on() {
                    self.lrndiag_round(round);
                }
                // 試作 `ENOMOTO_MIP_ROOTLPP` の `t`: 並べて回す LP プロービングの固定の取り込みと、手伝いの起こし直し
                self.rlpp_round(obj + p.offset);
            }
            // 試作 `ENOMOTO_MIP_TREE0DROP`: この回の LP の後に LP にあるカットを「見た」、双対値が 0 でないものを「効いた」に入れる
            if job.is_none() && !self.params.submip && super::solver::tree0drop_on() {
                self.sync_cut_age();
                let duals = self.lp.row_duals();
                for i in p.m..self.lp.num_rows() {
                    let id = self.cut_ids[i - p.m];
                    self.root_seen_ids.insert(id);
                    if duals.get(i).is_some_and(|&y| y != 0.0) {
                        self.root_dual_ids.insert(id);
                    }
                }
            }
            if self.params.verbose {
                let cut_nnz: usize = (p.m..self.lp.num_rows()).map(|i| self.lp.row_ref(i).len()).sum();
                let ncut_rows = self.lp.num_rows() - p.m;
                eprintln!(
                    "MIP: cut round {round}: {} cuts (of {ncands}, sep {sep_secs:.2}s, LP {} iters), LP rows {} (cut rows mean nnz {:.0}), obj {:.10e} ({:.2}s)",
                    rows.len(),
                    self.lp.total_iterations() - it0,
                    self.lp.num_rows(),
                    cut_nnz as f64 / ncut_rows.max(1) as f64,
                    obj + p.offset,
                    self.start.elapsed().as_secs_f64()
                );
            }
            if env_str!("ENOMOTO_MIP_DET_DIAG").is_some() && !self.params.submip {
                eprintln!("DET_DIAG ticks after cut round {round}: {:?}", crate::ticks::raw());
            }
            // `ENOMOTO_MIP_RR_EACH_ROUND` (試作、既定では使わない): サブ MIP の中か暫定解がないときは、各ラウンドの LP 解で乱択丸め
            // ([`Self::randomized_rounding`]) を `ENOMOTO_T_MIP_RR_TRIES` 回行う (HiGHS の `rootSeparationRound` と同じ)。
            // physiciansched6-2 の根の RENS の近傍のサブ MIP は、HiGHS ならラウンドの途中の LP 解の乱択丸めで解が出るが、ENOMOTO は
            // ループの後の LP 解でしか丸めない (analysis/physhighs_20261024.md)
            if env_str!("ENOMOTO_MIP_RR_EACH_ROUND").is_some() && job.is_none() && (self.params.submip || self.incumbent.is_none()) {
                let xr = self.lp.col_values();
                if !self.fractional(&xr).is_empty() {
                    let found = self.randomized_rounding(&xr);
                    if found && self.params.verbose {
                        eprintln!("MIP: cut round {round}: randomized rounding of the round's LP solution found {:?}", self.incumbent.as_ref().map(|(z, _)| z + 0.0));
                    }
                }
            }
            // 試作 `ENOMOTO_MIP_OBJPROBE` ([`Solver::objprobe_round`]): 外側の主の根で、乱択丸め (`r`) と目的の上限つきプロービング (`p`)
            if job.is_none() && super::solver::objprobe_flags().is_some() {
                self.objprobe_round(round);
            }
            if lpcut_on {
                self.lpcut_outcome(prev_obj, obj);
            }
            // 試作 `ENOMOTO_MIP_ROOT_OBJCOL` ([`Solver::root_objcol`]): 打ち切り値から出る目的の整数列の境界を、次の回の分離に使う
            if job.is_none() && super::solver::root_objcol_on() {
                self.root_objcol(round);
            }
            // 試作 `ENOMOTO_MIP_LAZYPROBE` ([`super::lazyprobe`]): 小数の 0-1 列のうち未試行の列を探り、含意・クリーク・固定を足す
            if job.is_none() {
                self.lazyprobe_round(round);
            }
            obj_hist.push(obj);
            round_obj.push(obj);
            round_t.push(super::cap_clock());
            if rootstop_on {
                round_rows.push(self.lp.num_rows());
                let k = round_obj.len();
                if k > 5 {
                    let (g, gr) = (obj - cut_lp0, obj - round_obj[k - 6]);
                    let (r1, r0) = (round_rows[k - 1] as f64, round_rows[k - 6] as f64);
                    let dr = (r1 - r0).max(0.0) / r1.max(1.0);
                    if g > 0.0 && gr < dr * g {
                        if self.params.verbose {
                            eprintln!("MIP: cut round {round}: ROOTSTOP: recent gain {:.3} of total < LP rows growth {dr:.3} ({r0} -> {r1}); stop", gr / g);
                        }
                        cutstop = "rootstop";
                        break;
                    }
                }
            }
            // 試作 `ENOMOTO_MIP_CUTRND` の `s`: 長く回って伸びが細ったら止める
            if cutrnd_main && cutrnd('s') && self.params.frac_tl().is_finite() {
                if let Some((el, recent, t5, scale)) = cr_rates(&round_obj, &round_t, self.prune_limit()) {
                    let lim = tunable!("ENOMOTO_T_MIP_CUTRND_STOP_FRAC", 0.05, f64) * self.params.frac_tl();
                    let rho = tunable!("ENOMOTO_T_MIP_CUTRND_STOP_RATE", 0.25, f64);
                    let ratio = (recent / scale) / (t5 / lim);
                    if el > lim && ratio < rho {
                        if self.params.verbose {
                            eprintln!("MIP: cut round {round}: CUTRND s: loop {el:.2}s > {lim:.2}s, gain/time ratio {ratio:.3} (recent gain {recent:.3e} of scale {scale:.3e} in {t5:.2}s) < {rho}; stop (obj {:.10e})", obj + p.offset);
                        }
                        cutstop = "cutrnd_s";
                        break;
                    }
                }
            }
            // `ENOMOTO_T_MIP_CUT_FLAT_STOP`: 根の LP の値から動かないラウンドが最初から k 回続いたら止める
            // (`moved` は `ENOMOTO_MIP_CUT_LP_CAP_STOP=flat` も使う)
            if !moved && obj - first_obj > flat_eps * first_obj.abs().max(1.0) {
                moved = true;
            }
            if flat_stop > 0 && !moved {
                flat_rounds += 1;
                if flat_rounds >= flat_stop {
                    if self.params.verbose {
                        eprintln!("MIP: cut loop: LP bound unchanged from the root LP for {flat_rounds} rounds; stop (ENOMOTO_T_MIP_CUT_FLAT_STOP)");
                    }
                    cutstop = "flat_stop";
                    break;
                }
            }
            if prog_win > 0 && obj_hist.len() > prog_win {
                let total = obj - first_obj;
                let recent = obj - obj_hist[obj_hist.len() - 1 - prog_win];
                if total > 1e-9 * obj.abs().max(1.0) && recent < prog_eps * total {
                    if self.params.verbose {
                        eprintln!("MIP: cut loop: progress of the last {prog_win} rounds {recent:.3e} < {prog_eps} x total {total:.3e}; stop");
                    }
                    cutstop = "progress_win";
                    break;
                }
            }
            if let Some((avg, sm, px, k)) = mv_log.as_mut() {
                *k += 1;
                let xs = self.lp.col_values();
                let nrm = (0..n).map(|j| (first_x[j] - xs[j]).powi(2)).sum::<f64>().sqrt();
                let step = (0..n).map(|j| (px[j] - xs[j]).powi(2)).sum::<f64>().sqrt();
                let scale = if nrm > 0.0 { 1.0 / nrm } else { 0.0 };
                let (mut sq, mut dot) = (0.0, 0.0);
                for j in 0..n {
                    let c = first_x[j] - xs[j];
                    avg[j] = (scale * c - avg[j]) / *k as f64;
                    sq += avg[j] * avg[j];
                    dot += avg[j] * c;
                }
                let progress = if sq > 0.0 { dot / sq.sqrt() } else { 0.0 };
                let prev = *sm;
                *sm = if *k == 1 { progress } else { (2.0 / 3.0) * prev + progress / 3.0 };
                eprintln!("CUTMOVE round {round} obj {:.10e} dist {nrm:.6e} step {step:.6e} progress {progress:.6e} smooth {:.6e} prev {prev:.6e}", obj + p.offset, *sm);
                *px = xs;
            }
            if highs_stall {
                hrounds += 1;
                let xs = self.lp.col_values();
                let cur: Vec<f64> = (0..n).map(|j| first_x[j] - xs[j]).collect();
                let nrm = cur.iter().map(|v| v * v).sum::<f64>().sqrt();
                let scale = if nrm > 0.0 { 1.0 / nrm } else { 0.0 };
                let (mut sq, mut dot) = (0.0, 0.0);
                for j in 0..n {
                    avgdir[j] = (scale * cur[j] - avgdir[j]) / hrounds as f64;
                    sq += avgdir[j] * avgdir[j];
                    dot += avgdir[j] * cur[j];
                }
                let progress = if sq > 0.0 { dot / sq.sqrt() } else { 0.0 };
                if hrounds == 1 {
                    smooth = progress;
                } else {
                    let next = (2.0 / 3.0) * smooth + progress / 3.0;
                    if next < smooth * 1.01 && obj - first_obj <= (prev_obj - first_obj) * 1.001 {
                        hstall += 1;
                        if hstall >= 3 {
                            cutstop = "highs_stall";
                            break;
                        }
                    } else {
                        hstall = 0;
                    }
                    smooth = next;
                }
            } else if env_str!("ENOMOTO_MIP_STALL_OLD").is_some() {
                // 停滞判定: 改善が初回からの改善量のわずかな割合なら停滞
                let gain = obj - prev_obj;
                let scale = (obj - first_obj).abs().max(1e-6 * obj.abs().max(1.0));
                if gain <= 1e-3 * scale || gain <= 1e-9 * obj.abs().max(1.0) {
                    stall += 1;
                    if stall >= 3 {
                        cutstop = "stall_old";
                        break;
                    }
                } else {
                    stall = 0;
                }
            } else {
                // SCIP の停滞判定 (solve.c): 目的値の相対変化が 1e-4 以下で、分数の列の数も十分に減っていなければ
                // 停滞。根では 10 回分で止める (サブ MIP では 3 回)。目的値も分数の列の数もまったく減らない
                // ラウンドは 2 回分と数える (何も進まない問題で長く回さない。分数の列が減っている間は続ける)。
                let fr_now = self.fractional(&self.lp.col_values());
                let nfrac = fr_now.len();
                let fsum = frac_sum(&fr_now);
                let reldiff = (obj - prev_obj) / stall_scale(obj, prev_obj, p.offset, self.params.submip);
                // 試作 `ENOMOTO_MIP_GAINSCALE` ([`gainscale`]、既定は切): 停滞の相対変化の尺度を、根の LP からの伸びの合計 G = obj − first_obj にする
                // (閾値 1e-4 はそのまま。G ≤ 0 なら今の尺度)
                let reldiff = match gainscale_div(obj, first_obj, self.params.submip) {
                    Some(g) => (obj - prev_obj) / g,
                    None => reldiff,
                };
                // 試作 `ENOMOTO_MIP_STALL_GAPSCALE` ([`stall_gapscale`]、既定は切): 尺度を、ラウンドの始めの残りのギャップ
                // (打ち切り値 − 前のラウンドの目的値) が今の尺度より小さければそれにする (閾値 1e-4 はそのまま)
                let reldiff = if stall_gapscale() && !self.params.submip {
                    let g = self.prune_limit() - (prev_obj + p.offset);
                    let sc = stall_scale(obj, prev_obj, p.offset, false);
                    if g.is_finite() && g > 0.0 && g < sc { (obj - prev_obj) / g.max(1e-9 * obj.abs().max(1.0)) } else { reldiff }
                } else {
                    reldiff
                };
                if fc_mode.is_some_and(|v| v.contains('d')) {
                    prev_rows = self.fraccut_diag(round, obj - prev_obj, reldiff, prev_nfrac, nfrac, prev_fsum, fsum, &prev_rows);
                }
                // 'o': 非整数の列の数の減りでは停滞を打ち消さない (目的値だけで数える)。'c': 非整数の度合いが
                // `ENOMOTO_T_MIP_FRACCUT_FDROP` (既定 0.1) の割合以上減ったラウンドも停滞と数えない
                let fc_frac_ok = match fc_mode {
                    Some(v) if v.contains('o') => false,
                    Some(v) if v.contains('c') => fsum < (1.0 - tunable!("ENOMOTO_T_MIP_FRACCUT_FDROP", 0.1, f64)) * prev_fsum,
                    _ => false,
                };
                let fc_only_obj = fc_mode.is_some_and(|v| v.contains('o'));
                prev_fsum = fsum;
                // `ENOMOTO_MIP_HO6_STALL=割合` (試作、既定では使わない。`1` なら 1e-3): 根 (サブ MIP でない) の停滞の判定の
                // 「目的値の相対変化」を、目的値の大きさではなくカットで上げた分 (今の値 - カットの前の値) で測る (HiGHS の
                // 「下界の伸びが今までの伸びの 0.1% 以下」と同じ尺度)。unitcal_7 は目的値 1.96e7 に対して根のギャップが 0.35% しかなく、
                // 1 ラウンド 300〜1000 (今までの伸びの 0.3〜1%) 伸びていても相対変化 1e-4 未満で停滞と数えられ、17 ラウンド前後で止まる
                // (HiGHS は 47 ラウンド)。この割合以下の伸びのラウンドを停滞とする (分数の列の数の条件は今までどおり)
                // 試作 `ENOMOTO_MIP_STALL_GAIN=x` (既定では使わない、analysis/gainstall_20261122): 下界の伸びの尺度をループの始めからの伸び
                // G = obj − first_obj にする。G > 0 なら Δ / G を相対変化の代わりに使い、x 以下で停滞と数える。G = 0 (始めから動かない) なら今の判定のまま。
                // 外側の求解だけ (値の末尾に `s` でサブ MIP にも)。`ENOMOTO_MIP_CUTSTOP_LOG` で各ラウンドの Δ・G・Δ/G・今の相対変化を出す
                let reldiff = {
                    let gain_g = obj - first_obj;
                    let d = obj - prev_obj;
                    let sg = stall_gain();
                    if !self.params.submip && job.is_none() && env_str!("ENOMOTO_MIP_CUTSTOP_LOG").is_some_and(|v| v != "0") {
                        eprintln!("MIP: STALLGAIN round {round}: d {d:.6e} G {gain_g:.6e} d/G {:.3e} reldiff {reldiff:.3e}", if gain_g > 0.0 { d / gain_g } else { f64::NAN });
                    }
                    match sg {
                        Some((x, sub, false)) if (sub || !self.params.submip) && gain_g > 1e-9 * obj.abs().max(1.0) => {
                            if d / gain_g <= x { 0.0 } else { 1.0 }
                        }
                        _ => reldiff,
                    }
                };
                // `w`: 窓で見る停滞。直近 w ラウンドの伸びの和 / G (G = 0 なら今の尺度) が x 以下で「伸びが停滞」、分数の列の数の直近 w ラウンドの
                // 平均がその前の w ラウンドの平均の 0.9 倍未満に減っていなければ「整数度が停滞」。両方なら停滞 (Some(true))、窓が埋まるまで (2w ラウンド
                // 未満) は今の判定のまま (None)。w は裏のカットのスレッドの窓 (`ENOMOTO_T_MIP_BG_DETERM_WIN`、既定 5) と同じ値
                gw_obj.push(obj);
                gw_nf.push(nfrac);
                let win_dec: Option<bool> = match stall_gain() {
                    Some((x, _, true)) if !self.params.submip && job.is_none() => {
                        let w = tunable!("ENOMOTO_T_MIP_BG_DETERM_WIN", 5usize, usize).max(1);
                        let k = gw_nf.len() - 1;
                        if k >= 2 * w {
                            let sum_d = obj - gw_obj[k - w];
                            let gg = obj - first_obj;
                            let gain_stall = if gg > 1e-9 * obj.abs().max(1.0) { sum_d / gg <= x } else { sum_d / stall_scale(obj, gw_obj[k - w], p.offset, false) <= 1e-4 };
                            let m1 = gw_nf[k + 1 - w..=k].iter().sum::<usize>() as f64 / w as f64;
                            let m0 = gw_nf[k + 1 - 2 * w..=k - w].iter().sum::<usize>() as f64 / w as f64;
                            let frac_stall = m1 >= 0.9 * m0;
                            if env_str!("ENOMOTO_MIP_CUTSTOP_LOG").is_some_and(|v| v != "0") {
                                eprintln!("MIP: STALLWIN round {round}: sum_d {sum_d:.6e} G {gg:.6e} gain_stall {gain_stall} nfrac mean {m0:.1} -> {m1:.1} frac_stall {frac_stall}");
                            }
                            Some(gain_stall && frac_stall)
                        } else {
                            None
                        }
                    }
                    _ => None,
                };
                let reldiff = match ho6_stall_frac() {
                    Some(t) if !self.params.submip => {
                        let tot = (obj - first_obj).max(1e-9 * obj.abs().max(1.0));
                        if obj - prev_obj <= t * tot { 0.0 } else { 1.0 }
                    }
                    _ => reldiff,
                };
                // `ENOMOTO_MIP_CUTSTALL_GAP`: 今までの判定 (相対変化 1e-4) で停滞でも、ギャップの尺度で伸びていれば停滞と数えない
                let reldiff = match cs_gap {
                    Some((t, _)) if reldiff <= 1e-4 => {
                        let gain = obj - prev_obj;
                        if gain > t * cs_scale(self, obj) && gain > 1e-9 * obj.abs().max(1.0) { 1.0 } else { reldiff }
                    }
                    _ => reldiff,
                };
                // 試作 `ENOMOTO_MIP_CUTFLAT` の `d` (21 節): 停滞の判定を「上がった分 ÷ 秒」にする。このラウンドの速さ
                // (目的値の上がり ÷ このラウンドの壁時計の秒) が、根の LP からここまでの平均の速さ (ループの始めからの上がり ÷
                // (根の LP の秒 + ループの秒)) 以上なら停滞と数えず、下回れば上がっていても停滞と数える。平均の速さを最大にする
                // 止め所 (限界の速さ = 平均の速さ) で、固定のしきい値は使わない。停滞の回数の上限・他の止め方はそのまま
                // `e` (21 節の続き): 比べる平均の速さを「解き始めからの平均」(ループの始めからの上がり ÷ 解き始めからの壁時計の秒、
                // 前処理・根の LP を含む) にする。`f`: 速さが平均を下回っても、今の判定 (目的値の相対変化 1e-4) で停滞のときだけ停滞と数える
                // (今より早くは止めず、延ばす方向にだけ効く)。d は 1T の P58 で止めるのが早すぎた (README 20 節)
                let reldiff = if cs_outer && (cutflat('d') || cutflat('e') || cutflat('f')) {
                    // `DET1T` の `F` (`cf_det`): 秒をこのスレッドの手間の秒で数える (根の LP は `root_lp_ticks`、`e` の解き始めは `ticks0` から)
                    let dt = cf_round.secs().max(1e-6);
                    let tot = if cutflat('e') {
                        if cf_det { (crate::ticks::total() - self.ticks0) * 1e-9 } else { self.start.elapsed().as_secs_f64() }
                    } else {
                        cf_loop.secs() + if cf_det { self.root_lp_ticks * 1e-9 } else { self.root_lp_secs }
                    }
                    .max(1e-6);
                    let tiny = 1e-9 * obj.abs().max(1.0);
                    let (rate, avg) = ((obj - prev_obj) / dt, (obj - first_obj) / tot);
                    let fast = obj - prev_obj > tiny && rate >= avg;
                    let out = if fast { 1.0 } else if cutflat('f') { reldiff } else { 0.0 };
                    if self.params.verbose {
                        eprintln!("MIP: cut round {round}: CUTFLAT rate: rate {rate:.3e}/s ({dt:.2}s) vs average {avg:.3e}/s ({tot:.2}s) -> {} (reldiff {reldiff:.2e})", if out > 1e-4 { "progress" } else { "stall" });
                    }
                    out
                } else {
                    reldiff
                };
                let rs = rate_stop.as_mut().map(|r| r.record(obj, self.lp.total_iterations() - it0));
                let rs = rs.or_else(|| sa_stop.as_mut().map(|r| r.record(obj)));
                sa_continue = rs == Some(super::rootstop::Rate::Continue) && sa_stop.is_some();
                if rs == Some(super::rootstop::Rate::Stop) && sa_stop.is_some() {
                    if self.params.verbose {
                        let (m, a) = sa_stop.as_ref().map_or((0.0, 0.0), |r| r.last);
                        eprintln!("MIP: cut round {round}: SEPALLOC s: window rate {m:.3e} < overall rate {a:.3e}; stop (obj {:.10e})", obj + p.offset);
                    }
                    cutstop = "sepalloc_stop";
                    break;
                }
                if rs == Some(super::rootstop::Rate::Stop) {
                    if self.params.verbose {
                        let (r, r0) = rate_stop.as_ref().map_or((0.0, 0.0), |r| r.last);
                        eprintln!("MIP: cut round {round}: ROOTSTOP r: rate {r:.3e} < {} x first {r0:.3e}; stop (obj {:.10e})", tunable!("ENOMOTO_T_MIP_ROOTSTOP_RATE", 0.05, f64), obj + p.offset);
                    }
                    cutstop = "rootstop_rate";
                    break;
                }
                let reldiff = if rs == Some(super::rootstop::Rate::Continue) { 1.0 } else { reldiff };
                if super::tabstage::on() && !self.params.submip && job.is_none() && reldiff > 1e-4 {
                    super::tabstage::gained(root_cuts_clock());
                }
                // `ENOMOTO_MIP_LASSOAGG=s`: lasso の集約を足したラウンドの後。今の停滞の規則 (目的値の相対変化 1e-4 以下) で伸びていなければ止め、
                // 伸びていれば停滞を数え直して続ける
                if lasso_left > 0 {
                    lasso_left = 0;
                    if super::lassoagg::log_on() {
                        eprintln!("LASSOAGG s root round {round}: reldiff {reldiff:.3e} -> {}", if reldiff <= 1e-4 { "stop" } else { "continue" });
                    }
                    if reldiff <= 1e-4 {
                        cutstop = if phase2 { "phase2_lasso_stall" } else { "lasso_stall" };
                        break;
                    }
                    stall = 0;
                }
                if phase2 && win_dec.is_some() {
                    // `w`: 第 2 段階も窓で見る (両方停滞なら止める)
                    if win_dec == Some(true) {
                        cutstop = "phase2_stall_win";
                        break;
                    }
                    stall = 0;
                } else if phase2 {
                    // 第 2 段階: 目的値だけで停滞を数える
                    if reldiff <= 1e-4 {
                        stall += 1;
                        if stall >= tunable!("ENOMOTO_T_MIP_CUT_PHASE2_STALL", 10usize, usize) {
                            if lasso_s {
                                // `ENOMOTO_MIP_LASSOAGG=s`: 止める代わりに lasso の集約のラウンドを 1 回
                                lasso_left = 1;
                                self.sep.lasso_round = true;
                                stall = 0;
                            } else {
                                cutstop = "phase2_stall";
                                break;
                            }
                        }
                    } else {
                        stall = 0;
                    }
                } else {
                    // `ENOMOTO_MIP_CUT_STALL_ONE`: まったく進まないラウンドも 1 回分と数える (neos-1456979 では最初の
                    // 4 ラウンドは下界が動かず、続ければ上がる。HiGHS も止めずに 66 ラウンド回して 154 -> 171)
                    // `ENOMOTO_MIP_CUT_INTOBJ_STALL` (試作、既定では使わない): 目的値が整数刻みの問題で、目的値が一度上がった後に
                    // まったく動かないラウンドは、分数の列の数が減っていても停滞と数え、`ENOMOTO_T_MIP_CUT_INTOBJ_STALL` 回 (2026-11-20 から既定 5、`=3` で以前の動き。
                    // neos-3381206-awhea は外側の根で 5 巡動かずに 6 巡目で下界が跳ねる。analysis/slowm_20261119 §4・§16) で
                    // 止める。10teams は 0.5 秒 (ラウンド 0) で 917 -> 924 (最適値) になった後、分数の列の数が上下するので停滞と
                    // 数えられず、14 ラウンド (約 6 秒) 回してから根のヒューリスティクスに進んでいた。最初から動かない
                    // ラウンド (neos-1456979) は数えない。整数刻みかは整数値に固定された連続列を整数列と扱って判定する (10teams は費用のある固定の連続列
                    // 225 本のために `obj_step` が無い)
                    let intobj_flat = (intobj_step || gap2_flat.is_some())
                        && !alt_turn
                        && !self.params.submip
                        && obj - first_obj > 1e-6 * obj.abs().max(1.0)
                        && (obj - prev_obj).abs() <= 1e-9 * obj.abs().max(1.0)
                        && env_def!("ENOMOTO_MIP_CUT_INTOBJ_STALL", "1").is_some();
                    if intobj_flat {
                        intobj_stall += 1;
                        if intobj_stall >= gap2_flat.unwrap_or_else(|| tunable!("ENOMOTO_T_MIP_CUT_INTOBJ_STALL", 5usize, usize)) {
                            if self.params.verbose {
                                eprintln!("MIP: cut loop: {}, LP bound unchanged for {intobj_stall} rounds; stop", if gap2_flat.is_some() { "GAP2_FLAT" } else { "integral objective" });
                            }
                            cutstop = "intobj_stall";
                            break;
                        }
                    } else {
                        intobj_stall = 0;
                    }
                    // 試作 `ENOMOTO_MIP_GAP2_ZEROCAP=m` (既定では使わない。analysis/gap2_rootcost_20261109.md): 外側の根で、ループの始めから
                    // 目的値がまったく動かないまま、ループの経過 (壁時計) が max(m x 根の LP の秒, `ENOMOTO_T_MIP_GAP2_ZEROCAP_MIN` (1 秒)) を
                    // 超えたら止める。neos-960392 は根の LP の値 -238 が最適値で、1 ラウンドの分離が 1〜6 秒 (密なカット) のまま
                    // 下界が全く動かないラウンドを 6〜14 回 (13〜58 秒) 回していた (HiGHS は 5 秒ほどで抜ける)
                    if !self.params.submip && job.is_none() && (obj - first_obj).abs() <= 1e-9 * obj.abs().max(1.0) {
                        if let Some(m) = env_str!("ENOMOTO_MIP_GAP2_ZEROCAP").and_then(|v| v.parse::<f64>().ok()).filter(|&m| m > 0.0) {
                            let lim = (m * self.root_lp_secs).max(tunable!("ENOMOTO_T_MIP_GAP2_ZEROCAP_MIN", 1.0, f64));
                            let el = t_loop_wall.elapsed().as_secs_f64();
                            if el > lim {
                                if self.params.verbose {
                                    eprintln!("MIP: cut loop: GAP2_ZEROCAP, LP bound unchanged since the loop start for {el:.2}s (limit {lim:.2}s, root LP {:.2}s); stop", self.root_lp_secs);
                                }
                                cutstop = "zerocap";
                                break;
                            }
                        }
                    }
                    if env_str!("ENOMOTO_MIP_DEBUG_CUTEXIT").is_some_and(|v| !self.params.submip || v.contains('s')) {
                        eprintln!("MIP: CUTEXIT round {round}: job {} obj {obj:.10e} prev {prev_obj:.10e} reldiff {reldiff:.3e} nfrac {nfrac} prev {prev_nfrac} stall {stall} saturated {saturated} widen {widen_now}", job.is_some());
                    }
                    if ext_left > 0 {
                        // 延長の途中: 目的値が上がれば停滞を数え直して続け、上がらないまま使い切れば止める
                        if reldiff > 1e-4 {
                            if self.params.verbose {
                                eprintln!("MIP: cut round {round}: ROBUST s: extension {ext_used} moved the objective ({obj:.10e}); continue");
                            }
                            ext_left = 0;
                            stall = 0;
                        } else {
                            ext_left -= 1;
                            if ext_left == 0 {
                                if self.params.verbose {
                                    eprintln!("MIP: cut round {round}: ROBUST s: extension {ext_used} did not move the objective; stop");
                                }
                                cutstop = "robust_ext_stall";
                                break;
                            }
                        }
                    } else if win_dec == Some(false) {
                        // `w`: 窓で見て停滞でない
                        stall = 0;
                    } else if win_dec == Some(true) || reldiff <= 1e-4 && sf_stall(sf_mode, fsum, sf_min, stall) && (fc_only_obj || sf_mode.is_some_and(|m| m.contains('s')) || {
                        let few = |f: f64| nfrac as f64 >= (f - 0.1 * stall as f64) * prev_nfrac as f64;
                        if job.is_none() && !self.params.submip {
                            super::dyncount_cuts::tally(super::dyncount_cuts::STALL_NFRAC, false, few(0.45) != few(0.9), few(1.0) != few(0.9));
                        }
                        few(0.9)
                    }) && !fc_frac_ok && !saturated && !widen_now && !alt_turn {
                        let cr_one = cutrnd_main && cutrnd('f') && super::cap_clock() - t_loop0 < cr_budget;
                        // 試作 `ENOMOTO_MIP_CUT_STALL_FRAC` ([`sf_stall`]): +2 は「進んでいない」(`s` は F がこれまでの最小を更新しない、`c` は本数も F も)
                        let no_progress = match sf_mode {
                            Some(m) if m.contains('s') => fsum >= sf_min,
                            Some(m) if m.contains('c') => nfrac >= prev_nfrac && fsum >= sf_min,
                            _ => nfrac >= prev_nfrac,
                        };
                        stall += if no_progress && env_str!("ENOMOTO_MIP_CUT_STALL_ONE").is_none() && !widened && !cr_one { 2 } else { 1 };
                        // `w`: 窓で見て両方停滞なら、すぐに上限に届いたと扱う (第 1 段階なら第 2 段階へ、でなければ止める)
                        if win_dec == Some(true) {
                            stall = usize::MAX / 2;
                        }
                        if stall >= if fc_sub { tunable!("ENOMOTO_T_MIP_FC_SUBMIP_CUT_STALL", 10usize, usize) } else if self.params.submip && !sub_hc { tunable!("ENOMOTO_T_MIP_SUBMIP_CUT_STALL", 3usize, usize) } else if heavy {
                            super::dyncount_cuts::tally_bg(super::dyncount_cuts::BG_STALL, stall >= 10 && stall < 20, stall >= 20);
                            tunable!("ENOMOTO_T_MIP_BG_CUTS_STALL", 20usize, usize)
                        } else { tunable!("ENOMOTO_T_MIP_CUT_STALL", 10usize, usize) } {
                            if !phase2_on && robust_ext && ext_used < tunable!("ENOMOTO_T_MIP_ROBUST_EXT_MAX", 3usize, usize) {
                                ext_used += 1;
                                ext_left = tunable!("ENOMOTO_T_MIP_ROBUST_EXT_ROUNDS", 3usize, usize).max(1);
                                stall = 0;
                                if self.params.verbose {
                                    eprintln!("MIP: cut round {round}: ROBUST s: stall stop deferred, extension {ext_used} of up to {ext_left} rounds (obj {obj:.10e})");
                                }
                            } else if !phase2_on && job.is_none() && !self.params.submip && self.params.restarts > 0 && rstloop_hold(round_ctr) {
                                // 試作 `ENOMOTO_MIP_RSTLOOP` の `n` ([`rstloop_hold`]): 再スタートの後の根では、前の根が回したラウンド数に届くまで停滞で止めない
                                if self.params.verbose {
                                    eprintln!("MIP: cut round {round}: RSTLOOP n: stall stop held (round {round_ctr} of the previous root's {} rounds, obj {:.10e})", RSTLOOP_PREV_ROUNDS.with(|c| c.get()), obj + p.offset);
                                }
                            } else if !phase2_on && lasso_s {
                                // `ENOMOTO_MIP_LASSOAGG=s`: 止める代わりに lasso の集約のラウンドを 1 回
                                lasso_left = 1;
                                self.sep.lasso_round = true;
                                stall = 0;
                            } else if !phase2_on {
                                if cs_gap.is_some() && self.params.verbose {
                                    eprintln!("MIP: cut round {round}: stall stop (ENOMOTO_MIP_CUTSTALL_GAP, obj {obj:.10e})");
                                }
                                cutstop = "stall";
                                break;
                            } else {
                            // 第 2 段階へ (ラウンド数の上限を延ばす)
                            phase2 = true;
                            stall = 0;
                            max_rounds = round_ctr + tunable!("ENOMOTO_T_MIP_CUT_PHASE2_ROUNDS", 60usize, usize);
                            let t1 = super::cap_clock() - t_loop0;
                            phase2_deadline = t1 + (tunable!("ENOMOTO_T_MIP_CUT_PHASE2_TIME_MULT", 3.0, f64) * t1).max(0.2);
                            if td_p {
                                let w1 = cut_work(loop_iters, work_rounds);
                                p2_work_cap = w1 + (tunable!("ENOMOTO_T_MIP_CUT_PHASE2_TIME_MULT", 3.0, f64) * w1).max(tunable!("ENOMOTO_T_MIP_TIMEDEP_PHASE2_MIN", 1.0, f64));
                                phase2_deadline = t1 + 10.0 * (phase2_deadline - t1);
                                if self.params.verbose {
                                    eprintln!("MIP: TIMEDEP p: phase 2 work cap {p2_work_cap:.3} (phase 1 work {w1:.3}, {loop_iters} LP iters, {work_rounds} rounds)");
                                }
                            }
                            if self.params.verbose {
                                eprintln!("MIP: cut loop phase 2 (HiGHS cut score) from round {} ({:.2}s)", round + 1, self.start.elapsed().as_secs_f64());
                            }
                            }
                        }
                    } else {
                        stall = 0;
                    }
                }
                // 診断 `ENOMOTO_MIP_CUTSTOP_LOG` (analysis/fracstall_20261122): ラウンドごとの非整数の本数・距離の総和 F・これまでの最小 F・停滞の数
                if !self.params.submip && job.is_none() && env_str!("ENOMOTO_MIP_CUTSTOP_LOG").is_some_and(|v| v != "0") {
                    eprintln!("CUTFRAC round {round} obj {:.10e} nfrac {nfrac} F {fsum:.6e} Fmin {sf_min:.6e} stall {stall}", obj + p.offset);
                }
                sf_min = sf_min.min(fsum);
                prev_nfrac = nfrac;
            }
            self.sep.sep_last_gain = (obj - prev_obj) / obj.abs().max(prev_obj.abs()).max(1.0);
            // 試作 `ENOMOTO_MIP_GAINSCALE` ([`gainscale`]): 表のカットの非零の予算の伸び (閾値 `ENOMOTO_T_MIP_TAB_NNZ_GAIN`) も同じく G で割る
            if let Some(g) = gainscale_div(obj, first_obj, self.params.submip) {
                self.sep.sep_last_gain = (obj - prev_obj) / g;
            }
            // 試作 `ENOMOTO_MIP_STALL_GAIN=x` ([`stall_gain`]) のとき、表のカットの非零の予算 (`ENOMOTO_MIP_TAB_NNZ_CBC` の `ENOMOTO_T_MIP_TAB_NNZ_GAIN`) の
            // 「伸び」も同じ尺度 (始めからの伸び G に対する Δ / G) で測る。予算は Δ / G ≤ x (停滞と数えるのと同じ) のラウンドの後でかかるよう、
            // 予算の閾値 (既定 1e-4) に合わせて Δ / G を 1e-4 / x 倍した値を入れる。germanrr (目的値 4.6e7) は 1 万近い伸びでも |目的値| の
            // 1e-4 に届かず、6 ラウンド目から予算で表の行が 3〜4 本に絞られていた (analysis/worse_dual2_20261212 の 25 節)
            if let Some((x, _, _)) = stall_gain().filter(|&(_, sub, _)| sub || !self.params.submip) {
                let g = obj - first_obj;
                if g > 1e-9 * obj.abs().max(1.0) {
                    self.sep.sep_last_gain = (obj - prev_obj) / g * (1e-4 / x);
                }
            }
            prev_obj = obj;
            obj_hist.push(obj);
            ext_hist.push(obj);
            ext_t.push(cap_clock_sep()); // 先頭の値・`now` と同じ時計
            // 効いていないカットを外す (論理変数が基底にあり、行が緩んでいるもの)。`ENOMOTO_T_MIP_CUT_REMOVE_EVERY` ラウンドごと
            // `ENOMOTO_T_MIP_ROOT_CUT_AGE` > 0: HiGHS と同じく、効いていないラウンドが続いたカットだけを外す
            // (HiGHS の mip_lp_age_limit = 10)
            let root_age = if self.cutsel_guard_fc() { 0 } else { tunable!("ENOMOTO_T_MIP_ROOT_CUT_AGE", if self.pool_part('G') { 10u32 } else { 0 }, u32) };
            _lap = super::tkscan::span("root_cuts/remove");
            let t_rm0 = std::time::Instant::now();
            let rows_before = self.lp.num_rows();
            // 診断 `ENOMOTO_MIP_DEBUG_ROWDEG` ([`super::rowdeg`]): 外す前のカットの行の内訳 (張り付き・緩い・退化)
            if super::rowdeg::on() && !self.params.submip && job.is_none() {
                let c = self.rowdeg_count();
                eprintln!("ROWDEG round {round}: LP rows {} (model {}), {}", self.lp.num_rows(), p.m, c.line());
            }
            if root_age > 0 {
                self.age_cuts();
                let removed = self.remove_cuts_older_than(root_age);
                if env_str!("ENOMOTO_MIP_DEBUG_DSE_CHECK").is_some() && !self.params.submip && removed > 0 {
                    self.lp.debug_dse_check(&format!("round {round} after removing {removed} old cuts"));
                }
            } else if (round + 1) % tunable!("ENOMOTO_T_MIP_CUT_REMOVE_EVERY", 1usize, usize).max(1) == 0 {
                self.remove_inactive_cuts();
            }
            if dbg_sep {
                eprintln!("SEP round {round}: removed {} inactive cuts in {:.3}s", rows_before - self.lp.num_rows(), t_rm0.elapsed().as_secs_f64());
            }
            if prof {
                sepprof::add(sepprof::T_REMOVE, t_rm0.elapsed().as_secs_f64());
                sepprof::add(sepprof::T_ROUND, t_round0.elapsed().as_secs_f64());
            }
        }
        // 試作 `ENOMOTO_MIP_LPCUT` の `a`: 止まった後に LP の解を狙った式を足し、下界が動いたら普通のループに戻る
        if lpcut_on && super::lpcut::has('a') && matches!(cutstop, "stall" | "intobj_stall" | "no_cands" | "no_chosen" | "round_limit") && self.lpcut_after(max_cuts_last, &mut prev_obj) {
            stall = 0;
            intobj_stall = 0;
            continue 'lpcut;
        }
        break;
        }
        if super::tabstage::on() && !self.params.submip && job.is_none() {
            super::tabstage::stop(cutstop);
        }
        if bc_eff {
            self.bigmcyc_in_root = false;
            super::bigmcyc_root_end(t_loop_wall.elapsed().as_secs_f64(), (self.lp.objective() - cut_lp0).max(0.0), self.params.verbose);
        }
        // 診断 `ENOMOTO_MIP_DEBUG_CUTEXIT` (振る舞いは変えない、analysis/dualeq2_20261113.md): 根のカットのループを抜けたときの状態 (値に `s` を含めばサブ MIP も)
        if env_str!("ENOMOTO_MIP_DEBUG_CUTEXIT").is_some_and(|v| !self.params.submip || v.contains('s')) {
            eprintln!(
                "MIP: CUTEXIT: submip {} job {} rounds {round_ctr} (max {max_rounds}), stall {stall}, intobj_stall {intobj_stall}, phase2 {phase2}, nfrac {}, obj {:.10e}",
                self.params.submip,
                job.is_some(),
                self.fractional(&self.lp.col_values()).len(),
                self.lp.objective() + p.offset
            );
        }
        if prof {
            sepprof::report(&format!("restarts {}", self.params.restarts));
        }
        if job.is_none() {
            self.sep_adapt_finish_root();
            if self.sep.sl.stat && !self.params.submip && self.params.verbose {
                eprint!("{}", self.sep.sl.report(&format!("root restarts {}", self.params.restarts)));
                // 双対退化の度合い (analysis/sepeff_20261120/): 被約費用 0 の非基底 (固定でない列・行) の数 (最適面の次元の目安、[`Self::mpsep_width`])、
                // 固定でない非基底の数、整数の列のうち分数の数
                let (w, nb) = self.face_width_nb();
                let nint = (0..p.n).filter(|&j| p.is_int[j]).count();
                eprintln!(
                    "SEPEFF face restarts {} rounds {round_ctr} stall {stall} width {w} nonbasic {nb} rows {} nfrac {} nint {nint} obj {:.10e}",
                    self.params.restarts,
                    self.lp.num_rows(),
                    self.fractional(&self.lp.col_values()).len(),
                    self.lp.objective() + p.offset
                );
            }
        }
        if closed_by_cutoff {
            // `ENOMOTO_MIP_ROOT_CUT_CUTOFF`: 根を閉じた (呼び出し側が [`Solver::root_gap_closed`] で終える)。LP は最適ではないが、
            // 終わった後に LP を使わない
            user_log!("Root cuts: the cut LP reached the cutoff ({:.2}s)", self.start.elapsed().as_secs_f64());
            return true;
        }
        let loop_tk = crate::ticks::total() - loop_tk0;
        self.remove_inactive_cuts();
        if lpcut_on {
            eprintln!(
                "LPCUT {{\"end\": \"{cutstop}\", \"restarts\": {}, \"rounds\": {round_ctr}, \"first\": {:.12e}, \"obj\": {:.12e}, \"loop_secs\": {:.3}, \"loop_tk\": {loop_tk:.4e}, \"lp_tk\": {loop_lp_tk:.4e}, \"limit\": \"{:.10e}\", {}}}",
                self.params.restarts,
                cut_lp0 + p.offset,
                self.lp.objective() + p.offset,
                t_loop_wall.elapsed().as_secs_f64(),
                self.prune_limit(),
                format!("{}, {}", self.sep.lpcut.json(), self.lpcut_fix_json())
            );
            if super::lpcut::has('x') && cutstop != "early_restart" {
                std::thread::sleep(std::time::Duration::from_secs(1));
                std::process::exit(0);
            }
        }
        // 診断 `ENOMOTO_MIP_LPCONF` ([`super::lpconf`]): LP の解を狙った矛盾がカットになるかを数えて終える
        if super::lpconf::on() && job.is_none() {
            self.lpconf_run(cutstop, loop_tk, t_loop_wall.elapsed().as_secs_f64(), round_ctr, &round_obj);
        }
        // 診断 `ENOMOTO_MIP_DEBUG_ROWDEG` ([`super::rowdeg`]): 根のループの終わり (最後の片づけの後) に LP に残ったカットの行の内訳
        if super::rowdeg::on() && !self.params.submip && job.is_none() {
            let c = self.rowdeg_count();
            eprintln!("ROWDEG root end (restarts {}): LP rows {} (model {}), {}", self.params.restarts, self.lp.num_rows(), p.m, c.line());
            let ids = self.rowdeg_degen_ids();
            super::rowdeg::mark_root_degen(ids);
        }
        if mpsep.is_some() && self.params.verbose {
            eprintln!(
                "MIP: mpsep{}: {} rounds with extra points, {} points, {} extra candidates, chosen {} cuts ({} do not cut x*), {:.3}s",
                if job.is_some() { " (background cuts)" } else { "" },
                mp_stats.0,
                mp_stats.1,
                mp_stats.2,
                mp_stats.4,
                mp_stats.3,
                mp_stats.5
            );
        }
        if cutpipe.is_some() && self.params.verbose && pipe_cnt.0 > 0 {
            eprintln!("MIP: CUTPIPE: look-ahead used in {} rounds: {} of {} candidates violated at the new point", pipe_cnt.0, pipe_cnt.2, pipe_cnt.1);
        }
        if env_str!("ENOMOTO_MIP_DEBUG_FACETIME").is_some() && !self.params.submip {
            eprintln!(
                "FACETIME {}restarts {} rounds {nrounds}: sep {sep_tot:.2}s (face {:.2}s, {} vertices), LP {lp_tot:.2}s, loop {:.2}s, obj {:.10e}",
                if job.is_some() { "bg " } else { "root " },
                self.params.restarts,
                self.sstat.face_secs - face0.0,
                self.sstat.face_used - face0.1,
                t_loop_wall.elapsed().as_secs_f64(),
                self.lp.objective() + p.offset
            );
        }
        let st = self.lp.solve(&SolveLimits { deadline: self.deadline, ..Default::default() });
        if clique_fb && st == LpStatus::Optimal && job.is_none() && !self.time_up() {
            self.sep.tls.clqfb_loop = (lp_tot, loop_iters, nrounds);
            let on = self.clique_fallback_trial(root_iters, first_obj);
            if self.params.restarts == 0 {
                CLIQUE_AUTO_FIRST.with(|c| c.set(Some(on)));
            }
            self.smat.clique_auto = Some(on);
            if on {
                // clique カットを加えてループを続ける (2 回目のループは判定しない)
                self.cutstop_log(cutstop, round_ctr, max_rounds, phase2, stall, intobj_stall, first_obj, t_loop_wall, job.is_some(), Some(true));
                CLIQUE_FB_SECOND.with(|c| c.set(true));
                let ok = self.root_cut_loop(root_iters);
                CLIQUE_FB_SECOND.with(|c| c.set(false));
                return ok;
            }
        }
        // 試作 `ENOMOTO_MIP_POOLBACK` の `a` ([`super::poolback`]): LP の解が破っているプールのカットを戻して解き直す
        let st = if poolback_ok && super::poolback::has('a') && st == LpStatus::Optimal && !self.poolback_root_end(if super::poolback::has('w') { loop_tk } else { loop_lp_tk }) { LpStatus::TimeLimit } else { st };
        if clqstr && st == LpStatus::Optimal && job.is_none() {
            self.clqstr_diag("end");
        }
        if viagg && st == LpStatus::Optimal && job.is_none() {
            self.viagg_diag("end");
        }
        if !self.params.submip && st == LpStatus::Optimal && job.is_none() {
            super::record_root_bound(self.lp.objective() + p.offset);
        }
        if !self.params.submip && job.is_none() && self.snap.is_none() {
            super::phase_inc("root_end", None);
        }
        if !self.params.submip && job.is_none() && self.snap.is_none() {
            RSTLOOP_PREV_ROUNDS.with(|c| c.set(round_ctr));
        }
        self.cutstop_log(cutstop, round_ctr, max_rounds, phase2, stall, intobj_stall, first_obj, t_loop_wall, job.is_some(), Some(st == LpStatus::Optimal));
        user_log!(
            "Root cuts: objective {:.10e} -> {:.10e}, {} cuts in the LP ({:.2}s)",
            p.sense_sign * (first_obj + p.offset),
            p.sense_sign * (self.lp.objective() + p.offset),
            self.lp.num_rows() - p.m,
            self.start.elapsed().as_secs_f64()
        );
        if self.params.verbose && super::cmirdelta::on() && !self.params.submip {
            eprintln!("{}", super::cmirdelta::summary());
        }
        // `ENOMOTO_MIP_LASSOAGG=s`: ループの上限で抜けたときに立ったままの印を、木の分離に持ち越さない
        if lasso_s {
            self.sep.lasso_round = false;
        }
        if self.params.verbose && super::hnfcut::on() && !self.params.submip {
            eprintln!("MIP: root {}", super::hnfcut::stats_line());
        }
        if self.params.verbose && symavg.is_some() {
            eprintln!("MIP: SYMAVG: {avg_made} averaged cuts made, {avg_added} put as candidates (orbits of {} columns)", sym_orb_size.iter().filter(|&&k| k > 1).map(|&k| k as usize).sum::<usize>());
        }
        if self.params.verbose {
            eprintln!(
                "MIP: cut loop done: {} cuts added, {} in LP, pool {} cuts ({} nonzeros), obj {:.10e} -> {:.10e}",
                total_added,
                self.lp.num_rows() - p.m,
                self.cut_pool.len(),
                self.cut_pool_nnz,
                first_obj + p.offset,
                self.lp.objective() + p.offset
            );
        }
        self.lp_probe_diag("cut loop done");
        // 診断 `ENOMOTO_MIP_ROOTCPU_DIAG` ([`super::rootcpu`]): 根のカットのループの終わりの CPU の数え (外側の主の根だけ)
        if super::rootcpu::on() && !self.params.submip && self.snap.is_none() && self.pool_tid == 0 {
            super::rootcpu::mark(&format!("cuts restarts {}", self.params.restarts), super::outer_elapsed().unwrap_or(f64::NAN));
        }
        st == LpStatus::Optimal
    }

    /// 診断 `ENOMOTO_MIP_CUTSTOP_LOG=1` (振る舞いは変えない、analysis/disj_20261119.md): 外側の根 (サブ MIP でない) のカットのループを
    /// 抜けるたびに、抜けた理由・ラウンド数・ループの前後の LP の値・暫定解・時間・LP の小数の整数列の数を 1 行の JSON で stderr に出す。
    /// 値は内部の向き (最小化、前処理の定数項を足したもの)。`sense` を掛けると元の問題の向き
    #[allow(clippy::too_many_arguments)]
    /// 試作 `ENOMOTO_MIP_CUTPIPE` ([`cutpipe_mode`]): 今の LP (カットを足して解き直す前) を写して別のスレッドで `lim` で解き、その間に主のスレッドで
    /// 写しのほう (解き直す前の点 `x` のまま、足した行を含む) を使って `x` を分離する。解いた LP を戻し、(LP の結果, 先回りの候補) を返す。
    /// LP の求解が読むスレッドの印 (`PROGRESS_STOP_ONCE`・`FORCE_RESUME_ONCE`・`DSE_SAMPLE_ONCE`)・手間の時計 (数え・期限・vclock)・止めの旗は
    /// 別のスレッドへ写し、そのスレッドの手間の増えた分を主に足す (手間の数えは逐次と同じ量になる)
    fn cutpipe_solve(&mut self, x: &[f64], lim: SolveLimits) -> (LpStatus, (Vec<Candidate>, Vec<Candidate>), (f64, f64)) {
        let t0 = std::time::Instant::now();
        let copy = self.lp.clone();
        let mut lp = std::mem::replace(&mut self.lp, copy);
        let t_clone = t0.elapsed().as_secs_f64();
        let ps = crate::simplex::mip_lp::PROGRESS_STOP_ONCE.with(|c| c.take());
        let fr = crate::simplex::mip_lp::FORCE_RESUME_ONCE.with(|c| c.replace(false));
        let ds = crate::simplex::slope_intercept_dual::DSE_SAMPLE_ONCE.with(|c| c.take());
        let bg = crate::simplex::slope_intercept_dual::BFRT_GROUP_SCOPE.with(|c| c.get());
        let raw0 = crate::ticks::raw();
        let left = crate::ticks::left();
        let vc = crate::ticks::vclock();
        let halt = crate::cancel::inherit().flag();
        let _hold = super::fj::ParHold::enter(1);
        let (lp, st, d, spec, sl) = std::thread::scope(|sc| {
            let h = sc.spawn(crate::mip::domain::own(move || {
                crate::cancel::with_halt(halt, || {
                    crate::ticks::add_raw(&raw0);
                    crate::ticks::set_vclock(vc);
                    if left.is_finite() {
                        crate::ticks::push_budget(left);
                    }
                    crate::simplex::mip_lp::PROGRESS_STOP_ONCE.with(|c| c.set(ps));
                    crate::simplex::mip_lp::FORCE_RESUME_ONCE.with(|c| c.set(fr));
                    crate::simplex::slope_intercept_dual::DSE_SAMPLE_ONCE.with(|c| c.set(ds));
                    crate::simplex::slope_intercept_dual::BFRT_GROUP_SCOPE.with(|c| c.set(bg));
                    let t1 = std::time::Instant::now();
                    let st = lp.solve(&lim);
                    let t_lp = t1.elapsed().as_secs_f64();
                    let r1 = crate::ticks::raw();
                    let d: [u64; crate::ticks::NK] = std::array::from_fn(|k| r1[k].saturating_sub(raw0[k]));
                    (lp, st, d, t_lp)
                })
            }));
            let t1 = std::time::Instant::now();
            let spec = self.separate_face_split(x, false);
            let t_sep = t1.elapsed().as_secs_f64();
            let (lp, st, d, t_lp) = h.join().expect("CUTPIPE LP thread");
            if self.params.verbose && env_str!("ENOMOTO_MIP_CUTPIPE_LOG").is_some() {
                eprintln!("MIP: CUTPIPE: clone {t_clone:.3}s, LP {t_lp:.3}s (thread), look-ahead separation {t_sep:.3}s, total {:.3}s", t0.elapsed().as_secs_f64());
            }
            (lp, st, d, spec, (t_sep, t_lp))
        });
        self.lp = lp;
        crate::ticks::add_raw(&d);
        (st, spec, sl)
    }

    fn cutstop_log(&self, reason: &str, rounds: usize, max_rounds: usize, phase2: bool, stall: usize, intobj_stall: usize, first_obj: f64, t_loop: std::time::Instant, bg: bool, lp_ok: Option<bool>) {
        // 診断 `ENOMOTO_MIP_WORKCOUNT_DIAG` (analysis/workcount_20261125): サブ MIP を含め、根のカットのループの止まった理由を出す
        if env_str!("ENOMOTO_MIP_WORKCOUNT_DIAG").is_some() {
            eprintln!("WCDIAG cutstop{}: {reason} at round {rounds} (wall {:.3}s, deadline left {:?})", if self.params.submip { " (sub)" } else { "" }, t_loop.elapsed().as_secs_f64(), self.deadline.map(|d| d.saturating_duration_since(std::time::Instant::now()).as_secs_f64()));
        }
        if self.params.submip || env_str!("ENOMOTO_MIP_CUTSTOP_LOG").is_none_or(|v| v == "0") {
            return;
        }
        let p = self.p;
        let x = self.lp.col_values();
        let fr = self.fractional(&x);
        let fsum: f64 = fr.iter().map(|&(_, v)| { let f = v - v.floor(); f.min(1.0 - f) }).sum();
        let num = |v: f64| if v.is_finite() { format!("{v:.10e}") } else { "null".to_string() };
        eprintln!(
            "CUTSTOP {{\"reason\":\"{reason}\",\"restarts\":{},\"bg\":{bg},\"second\":{},\"rounds\":{rounds},\"max_rounds\":{max_rounds},\"phase2\":{phase2},\"stall\":{stall},\"intobj_stall\":{intobj_stall},\"obj0\":{},\"obj1\":{},\"lp_ok\":{},\"inc\":{},\"nfrac\":{},\"fsum\":{fsum:.4},\"nint\":{},\"ncuts\":{},\"t_loop\":{:.3},\"t\":{:.3},\"sense\":{},\"tk_loop\":{:.0},\"tk_lp\":{:.0}}}",
            self.params.restarts,
            CLIQUE_FB_SECOND.with(|c| c.get()),
            num(first_obj + p.offset),
            num(self.lp.objective() + p.offset),
            lp_ok.map_or("null".to_string(), |b| b.to_string()),
            self.incumbent.as_ref().map_or("null".to_string(), |(z, _)| num(*z)),
            fr.len(),
            (0..p.n).filter(|&j| p.is_int[j] && self.dom.lo[j] < self.dom.up[j]).count(),
            self.lp.num_rows() - p.m,
            t_loop.elapsed().as_secs_f64(),
            self.start.elapsed().as_secs_f64(),
            p.sense_sign,
            super::sepalloc::loop_ticks(),
            self.root_lp_ticks
        );
    }

    /// カットをプールに加える。係数と右辺が (丸めて) 同じものは加えない。プールの非零数は問題の非零数の
    /// 20 倍 (最低 20 万) までにする。
    /// 試作 `ENOMOTO_MIP_GCUTTIGHT` (既定は切、analysis/finclean_20261209): 大域の境界が締まった時点で、境界が変わった列を持つカットに
    /// [`retighten_cut`] (finish_cut と同じ係数の締め) を今の大域の境界でかけ直す。
    /// - プール: 係数・右辺・ノルム・CSR の値・重複判定のキーを直す。締めた後の形が既にあれば重複なので、キーは入れず年齢を上げて追い出しに任せる。
    ///   大域の境界は打ち切り値による固定を含みうるので、知識の印は今の刈りの上限まで (`add_to_pool` と同じ安全側)。伝播専用の行は見ない。
    /// - `lp_too` なら LP のカットの行 (片側 `<=`) も差し替える ([`MipLp::replace_rows`]、番号・基底はそのまま)。スラックが基底にある (効いていない)
    ///   行だけで、効いている行は飛ばす (基底行列が変わり双対実行可能でなくなりうるため)。待ち行列のノードの基底と食い違わないよう、根の終わりだけで使う
    pub(super) fn gcut_retighten(&mut self, lp_too: bool, site: &str) {
        let n = self.p.n;
        if self.gct_lo.len() != n {
            self.gct_lo = vec![f64::NEG_INFINITY; n];
            self.gct_up = vec![f64::INFINITY; n];
        }
        let (gl, gu) = (self.dom.global_lo.clone(), self.dom.global_up.clone());
        let chg: Vec<bool> = (0..n).map(|j| gl[j] != self.gct_lo[j] || gu[j] != self.gct_up[j]).collect();
        self.sstat.gct_st[0] += 1;
        let st0 = self.sstat.gct_st;
        if chg.iter().any(|&c| c) {
            let is_int = self.smat.cut_int.clone();
            let plim = self.prune_limit();
            let mut touched = false;
            for k in 0..self.cut_pool.len() {
                if self.pool_prop.get(k).copied().unwrap_or(false) || !self.cut_pool[k].0.iter().any(|&(j, _)| chg[j]) {
                    continue;
                }
                self.sstat.gct_st[1] += 1;
                let (mut c, mut r) = (self.cut_pool[k].0.to_vec(), self.cut_pool[k].1);
                let (nk, _) = retighten_cut(&mut c, &mut r, &is_int, &gl, &gu);
                if nk == 0 {
                    continue;
                }
                self.sstat.gct_st[2] += 1;
                self.sstat.gct_st[3] += nk as u64;
                touched = true;
                let old = self.pool_hash[k];
                if self.cut_pool_keys.get(&old) == Some(&k) {
                    self.cut_pool_keys.remove(&old);
                }
                let key = pool_key(&c, r);
                if let std::collections::hash_map::Entry::Vacant(e) = self.cut_pool_keys.entry(key) {
                    e.insert(k);
                } else {
                    self.sstat.gct_st[7] += 1;
                    self.pool_age[k] = u32::MAX / 2;
                }
                self.pool_hash[k] = key;
                let (s0, s1) = (self.pool_start[k] as usize, self.pool_start[k + 1] as usize);
                if s1 - s0 == c.len() {
                    for (t, &(_, v)) in c.iter().enumerate() {
                        self.pool_val[s0 + t] = v;
                    }
                }
                self.pool_arena[k] = u32::MAX;
                if let Some(u) = self.pool_u.get_mut(k) {
                    *u = u.min(plim);
                }
                let norm = c.iter().map(|&(_, v)| v * v).sum::<f64>().sqrt();
                self.cut_pool[k] = (c.into(), r, norm);
            }
            if touched {
                self.cpp.valid = false;
            }
            if lp_too {
                let m0 = self.p.m;
                let basis = self.lp.basis_ref().into_owned();
                let mut ch: Vec<(usize, Vec<(usize, f64)>, f64, f64)> = Vec::new();
                for i in m0..self.lp.num_rows() {
                    let (l, u) = self.lp.row_bounds(i);
                    if l != f64::NEG_INFINITY || !u.is_finite() || !self.lp.row_ref(i).iter().any(|&(j, _)| chg[j]) {
                        continue;
                    }
                    let (mut c, mut r) = (self.lp.row(i), u);
                    let (nk, _) = retighten_cut(&mut c, &mut r, &is_int, &gl, &gu);
                    if nk == 0 {
                        continue;
                    }
                    if basis.row.get(i) != Some(&super::lp::VarStatus::Basic) {
                        self.sstat.gct_st[6] += 1;
                        continue;
                    }
                    self.sstat.gct_st[4] += 1;
                    self.sstat.gct_st[5] += nk as u64;
                    if let Some(&id) = self.cut_ids.get(i - m0) {
                        let norm = c.iter().map(|&(_, v)| v * v).sum::<f64>().sqrt();
                        self.cut_norm.insert(id, norm);
                    }
                    ch.push((i, c, l, r));
                }
                if !ch.is_empty() {
                    self.lp.replace_rows(&ch);
                }
            }
        }
        self.gct_lo = gl;
        self.gct_up = gu;
        if self.params.verbose && self.sstat.gct_st[1..] != st0[1..] {
            let d: Vec<u64> = (0..8).map(|t| self.sstat.gct_st[t] - st0[t]).collect();
            eprintln!(
                "MIP: GCUTTIGHT {site}: pool cuts seen {} tightened {} (coefficients {}, duplicates {}), LP rows replaced {} (coefficients {}), tight LP rows skipped {}; totals {:?} ({:.2}s)",
                d[1], d[2], d[3], d[7], d[4], d[5], d[6], self.sstat.gct_st, self.start.elapsed().as_secs_f64()
            );
        }
    }

    pub(super) fn add_to_pool(&mut self, coefs: &[(usize, f64)], rhs: f64) {
        self.add_to_pool_inner(coefs, None, rhs);
    }

    /// [`Self::add_to_pool`] と同じだが、係数の確保を写しと共有する (木の写しから取り込むとき。道筋は同じ)。
    /// `ENOMOTO_MIP_POOLSHARE=0`・`off` で前の形 (木のスレッドごとに複製する)
    pub(super) fn add_to_pool_shared(&mut self, coefs: &super::solver::PoolCoefs, rhs: f64) {
        self.add_to_pool_inner(&coefs[..], if super::solver::pool_share_on() { Some(coefs) } else { None }, rhs);
    }

    /// [`Self::add_to_pool`] の、分離の候補の係数を受ける形
    fn add_cand_to_pool(&mut self, coefs: &Coefs, rhs: f64) {
        self.add_to_pool_inner(coefs, None, rhs);
    }

    fn add_to_pool_inner<C: CoefSeq + ?Sized>(&mut self, coefs: &C, shared: Option<&super::solver::PoolCoefs>, rhs: f64) {
        let nnz_cap = (tunable!("ENOMOTO_T_MIP_CUT_POOL_NNZ_MULT", 20usize, usize) * self.p.nnz).max(200_000);
        // 最大係数 1 に揃えて 1e-9 の格子で丸めたもののハッシュ ([`pool_key`])
        pick_ticks(crate::ticks::HEUR, coefs.clen());
        let key = pool_key_of(coefs, rhs);
        if let Some(&k) = self.cut_pool_keys.get(&key) {
            // 既にある: 使われたので年齢を戻す
            if self.tr_pool_on() {
                self.tr_pool_used(k);
            }
            self.pool_age[k] = 0;
            return;
        }
        // 試作 `ENOMOTO_MIP_G5POOL` の `d` ([`super::solver::g5pool`]): 上限を見ずに入れる経路 (`pool_nocap`、既定の双対証明の CMIR など) でも、
        // 密なカット (非零が max(2 x 行の平均の非零, 0.1 x 列) を超える。`GAP4` の `c` で伝播に使わないのと同じ基準) は上限を見る
        let mut nocap = self.pool_nocap && !(super::solver::g5pool('d') && coefs.clen() as f64 > (2.0 * self.p.nnz as f64 / self.p.m.max(1) as f64).max(0.1 * self.p.n as f64));
        // 試作 `ENOMOTO_MIP_TREEROWS` の b: 木の中では、上限を見ずに入れる経路 (伝播専用の行は除く) も上限を見て、超えたら追い出す
        let tr_b = self.tr_pool_on();
        if tr_b && nocap && self.cut_pool_nnz + coefs.clen() > nnz_cap {
            nocap = false;
            self.tr_stats[10] += 1;
        }
        if self.cut_pool_nnz + coefs.clen() > nnz_cap && !nocap {
            if env_str!("ENOMOTO_MIP_POOL_EVICT").is_none() && !tr_b {
                return;
            }
            if tr_b {
                self.tr_stats[8] += 1;
            }
            self.evict_pool(nnz_cap);
            if self.cut_pool_nnz + coefs.clen() > nnz_cap {
                return;
            }
        }
        self.cut_pool_keys.insert(key, self.cut_pool.len());
        self.pool_hash.push(key);
        self.pool_age.push(0);
        self.pool_prop.push(false);
        self.pool_arena.push(u32::MAX);
        // 知識の印 ([`super::knowscope`]): 取り込みなら元の印、自分で作ったなら今の刈りの上限 (カットは打ち切り値で締めた大域の境界の上で
        // 作りうるので、調べずに安全側で Below(今の上限)。上限がまだ無限なら Global)
        let ku = self.know_imp_u.unwrap_or_else(|| self.prune_limit());
        self.pool_u.push(ku);
        if !self.importing {
            super::knowscope::add(super::knowscope::Store::CutPool, ku, 1);
        }
        let norm = coefs.citer().map(|(_, v)| v * v).sum::<f64>().sqrt();
        self.cut_pool_nnz += coefs.clen();
        self.cut_pool.push((shared.cloned().unwrap_or_else(|| coefs.citer().collect()), rhs, norm));
        // 診断用 `ENOMOTO_MIP_TC` の `p`: 作ったときのノード数・非零・整数列の非零を覚える
        if super::solver::tc_on('p') {
            let ni = coefs.citer().filter(|&(j, _)| self.p.is_int[j]).count() as u32;
            self.sstat.tc_pool_born.insert(key, (self.nodes, coefs.clen() as u32, ni));
            let t = 2 * (self.nodes > 0) as usize;
            self.sstat.tc_pool_add[t] += 1;
            self.sstat.tc_pool_add[t + 1] += coefs.clen() as u64;
        }
        for (j, v) in coefs.citer() {
            self.pool_idx.push(j as u32);
            self.pool_val.push(v);
        }
        self.pool_start.push(self.pool_idx.len() as u32);
        // 木を分け合う: 新しいカットをほかのスレッドにも渡す (取り込み中のものは渡し返さない)
        // `ENOMOTO_MIP_PAR4` の `m` (既定、[`super::solver::par4`]): 主 (写しを持たない) の木の中のカットも流す
        let main_tree = self.snap.is_none() && self.nodes > 0 && !self.params.submip && super::solver::par4('m');
        if !self.importing && (self.snap.is_some() || main_tree) && super::solver::tree_share_cuts() {
            if let Some(pool) = &self.pool {
                // 係数の確保は、いま入れた自分の溜めの写しと共有する
                let c = if super::solver::pool_share_on() { self.cut_pool.last().unwrap().0.clone() } else { coefs.citer().collect() };
                super::solver::learned_push(pool, self.pool_tid, self.prune_limit(), super::solver::LearnedItem::Cut(c, rhs));
            }
        }
    }

    /// 試作 `ENOMOTO_MIP_ROOTSAMPLE` ([`super::solver::rootsample_on`]): 点 `x` (今の `self.lp` の LP 解) で分離を 1 回り回し、
    /// 根のカットの 1 ラウンドと同じ選び方・本数の上限 (`ENOMOTO_T_MIP_ROOT_MAX_CUTS`) で選んだカットを返す (LP にもプールにも足さない)
    pub(super) fn sample_cut_round(&mut self, x: &[f64]) -> Vec<(Vec<(usize, f64)>, f64, f64)> {
        let p = self.p;
        let cands = self.separate(x, false);
        let nmax = tunable!("ENOMOTO_T_MIP_ROOT_MAX_CUTS", 50usize, usize).min(p.m.max(50));
        select_cuts(cands, nmax, p).into_iter().map(|c| (c.coefs.to_vec(), f64::NEG_INFINITY, c.rhs)).collect()
    }

    /// 伝播専用の行 `sum coefs x <= rhs` をカットプールに印つきで入れる (試作 `ENOMOTO_MIP_DEPDROP`)。LP には戻さず
    /// ([`Self::pool_violated`] などが飛ばす)、カットプールの伝播 ([`Self::propagate_cut_pool`]) にだけ使う。ほかのスレッドには渡さず
    /// (各スレッドが始めに自分で入れる)、プールの非零の上限も見ない。同じカットがすでにあれば何もしない。
    pub(super) fn add_prop_row(&mut self, coefs: &[(usize, f64)], rhs: f64) {
        let n0 = self.cut_pool.len();
        let (imp, noc) = (self.importing, self.pool_nocap);
        self.importing = true;
        self.pool_nocap = true;
        self.add_to_pool(coefs, rhs);
        self.importing = imp;
        self.pool_nocap = noc;
        if self.cut_pool.len() > n0 {
            *self.pool_prop.last_mut().unwrap() = true;
        }
    }

    /// プールの年齢を 1 進める。
    pub(super) fn age_pool(&mut self) {
        for a in self.pool_age.iter_mut() {
            *a = a.saturating_add(1);
        }
        self.tr_rounds = self.tr_rounds.saturating_add(1);
    }

    /// プールが上限 `nnz_cap` に達したとき、年齢の大きい (長く使われていない) カットから非零数が上限の
    /// `ENOMOTO_T_MIP_POOL_EVICT_TO` 倍 (既定 0.8) になるまで捨てる (HiGHS の `HighsCutPool` の agelim に相当)。
    /// 年齢 0 (今のラウンドで加えた・使った) のカットは残す。
    fn evict_pool(&mut self, nnz_cap: usize) {
        let target = (tunable!("ENOMOTO_T_MIP_POOL_EVICT_TO", 0.8, f64) * nnz_cap as f64) as usize;
        // 試作 `ENOMOTO_MIP_PROPB` の `t`: 伝播専用の行は追い出さない (LP に入らないので年齢が戻らない)
        let tr_b = self.tr_pool_on() || super::propb::has('t');
        let mut ord: Vec<usize> = (0..self.cut_pool.len()).filter(|&k| self.pool_age[k] > 0 && !(tr_b && self.tr_pool_keep(k))).collect();
        // 年齢の大きい順、同じなら古い (番号の小さい) 順
        ord.sort_by(|&a, &b| self.pool_age[b].cmp(&self.pool_age[a]).then(a.cmp(&b)));
        let mut drop = vec![false; self.cut_pool.len()];
        let mut nnz = self.cut_pool_nnz;
        for k in ord {
            if nnz <= target {
                break;
            }
            drop[k] = true;
            nnz -= self.cut_pool[k].0.len();
        }
        if !drop.iter().any(|&d| d) {
            return;
        }
        if tr_b {
            self.tr_stats[9] += drop.iter().filter(|&&d| d).count() as u64;
        }
        self.pool_compact(&drop);
    }

    /// 印 `drop` の付いたカットをプールから外して詰め直す (順は保つ)
    fn pool_compact(&mut self, drop: &[bool]) {
        // カットの番号が変わるので、カットプールの伝播の差分評価を作り直させる
        self.cpp.valid = false;
        let old = std::mem::take(&mut self.cut_pool);
        let (hash, age) = (std::mem::take(&mut self.pool_hash), std::mem::take(&mut self.pool_age));
        let prop = std::mem::take(&mut self.pool_prop);
        let arena = std::mem::take(&mut self.pool_arena);
        let pu = std::mem::take(&mut self.pool_u);
        self.cut_pool_keys.clear();
        self.pool_idx.clear();
        self.pool_val.clear();
        self.pool_start.clear();
        self.pool_start.push(0);
        self.cut_pool_nnz = 0;
        for (k, c) in old.into_iter().enumerate() {
            if drop[k] {
                continue;
            }
            self.cut_pool_keys.insert(hash[k], self.cut_pool.len());
            self.pool_hash.push(hash[k]);
            self.pool_age.push(age[k]);
            self.pool_prop.push(prop[k]);
            self.pool_arena.push(arena[k]);
            self.pool_u.push(pu[k]);
            self.cut_pool_nnz += c.0.len();
            for &(j, v) in c.0.iter() {
                self.pool_idx.push(j as u32);
                self.pool_val.push(v);
            }
            self.pool_start.push(self.pool_idx.len() as u32);
            self.cut_pool.push(c);
        }
    }

    /// 試作 `ENOMOTO_MIP_TREEROWS` の b が今効くか (主・従の木の中。部分 MIP では使わない)
    pub(super) fn tr_pool_on(&self) -> bool {
        super::solver::treerows_has('b') && !self.params.submip && self.tr_pool_root != usize::MAX
    }

    /// 試作 `ENOMOTO_MIP_TREEROWS` の b で追い出さないカット (伝播専用の行)。根で作ったカットも年齢で追い出す
    /// (根のカットの LP の行は残るので外れない。根の始めに守ると、根のカットのループだけでプールが非零の上限に着く k16x240b では何も追い出せない)
    fn tr_pool_keep(&self, k: usize) -> bool {
        self.pool_prop[k]
    }

    /// 試作 `ENOMOTO_MIP_TREEROWS` の b: プールのカット `k` が使われた (年齢を戻す直前に呼ぶ)。使われずにいたラウンドの数の最大を更新する
    pub(super) fn tr_pool_used(&mut self, k: usize) {
        let g = self.pool_age[k];
        if g > self.tr_gmax {
            self.tr_gmax = g;
            self.tr_g_round = self.tr_rounds;
        }
    }

    /// プールから LP に戻すカット `k` について、試作 `ENOMOTO_MIP_TREEROWS` の a (外した行が戻されたか) と b (使われた) を数える
    fn tr_pool_returned(&mut self, k: usize) {
        if self.tr_pool_on() {
            self.tr_pool_used(k);
        }
        if !self.tr_removed_keys.is_empty() && self.tr_removed_keys.remove(&self.pool_hash[k]) {
            self.tr_ret[1] += 1;
            if super::solver::treerows_has('f') {
                let n = self.tr_back.entry(self.pool_hash[k]).or_insert(0);
                if *n > 0 {
                    self.tr_fstats[1] += 1;
                }
                *n += 1;
            }
        }
    }

    /// 試作 `ENOMOTO_MIP_TREEROWS` の b: 使われずに [`Solver::tr_gmax`] ラウンドを超えたカットを走査した非零を足し、それがプール全体の
    /// 非零に達したらまとめて追い出す (詰め直すと伝播の差分評価を作り直すので、少しずつは外さない)。プールから戻すラウンドごとに呼ぶ
    pub(super) fn tr_pool_age_evict(&mut self) {
        if !self.tr_pool_on() || self.tr_gmax == 0 {
            return;
        }
        // c: G は打ち切られた観測 (木に入ってからのラウンドより長い間あきは見えない) なので、G が最後に伸びてから G を超える
        // ラウンドのあいだ伸びずにいる (記録が、その記録の長さより長く破られていない) ときだけ年齢で追い出す
        if super::solver::treerows_has('c') && self.tr_rounds.saturating_sub(self.tr_g_round) <= self.tr_gmax {
            return;
        }
        let lim = self.tr_gmax;
        let n = self.cut_pool.len();
        let drop: Vec<bool> = (0..n).map(|k| self.pool_age[k] > lim && !self.tr_pool_keep(k)).collect();
        let dead: usize = (0..n).filter(|&k| drop[k]).map(|k| self.cut_pool[k].0.len()).sum();
        if dead == 0 {
            return;
        }
        self.tr_dead_work += dead as u64;
        if self.tr_dead_work < self.cut_pool_nnz as u64 {
            return;
        }
        self.tr_dead_work = 0;
        self.tr_stats[6] += 1;
        self.tr_stats[7] += drop.iter().filter(|&&d| d).count() as u64;
        self.pool_compact(&drop);
    }

    /// 試作 `ENOMOTO_MIP_TREEROWS` の a: 木のカットの行を `nnew` 本足す前に、上限 A (1 + r) (A = 今効いている木のカットの行の数、
    /// r = 外した行が後でプールから戻された割合) を超える分だけ、緩んだ (論理変数が基底にあり活動が右辺より小さい) 木のカットの行を
    /// 年齢の高い順に外す。今の LP は解いた直後であること
    pub(super) fn tr_make_room(&mut self, nnew: usize) {
        // 試作 `ENOMOTO_MIP_ROWKEEP` ([`super::solver::rowkeep`]): 上限 A (1 + r) の代わりに、行ごとの H ≥ B で外す
        if super::solver::rowkeep::on() {
            if !self.params.submip && self.ts2_id0 != u64::MAX {
                self.rk_remove(9);
            }
            return;
        }
        if !super::solver::treerows_has('a') || self.params.submip || self.ts2_id0 == u64::MAX || !self.tr_g_allows_a() {
            return;
        }
        let m0 = self.p.m;
        if self.lp.num_rows() <= m0 {
            return;
        }
        self.sync_cut_age();
        let fon = super::solver::treerows_has('f') && !self.tr_back.is_empty();
        let mut fkept = 0u64;
        let mut slack: Vec<(u32, usize)> = Vec::new();
        let (mut ntree, mut act) = (0usize, 0usize);
        {
            let b = self.lp.basis_ref();
            let a = self.lp.row_activities_ref();
            for k in 0..self.cut_ids.len() {
                let id = self.cut_ids[k];
                if id < self.ts2_id0 {
                    continue;
                }
                ntree += 1;
                let i = m0 + k;
                let (_, up) = self.lp.row_bounds(i);
                if b.row[i] == VarStatus::Basic && a[i] < up - 1e-6 * (1.0 + up.abs()) {
                    if !self.merged_cuts.contains(&id) && !self.prot_aging(id) {
                        // f: n 回戻された行は年齢 2^n - 1 まで外さない
                        if fon {
                            if let Some(&n) = self.tr_back.get(&pool_key(&self.lp.row(i), up)) {
                                if (self.cut_age[k] as u64) < (1u64 << n.min(31)) - 1 {
                                    fkept += 1;
                                    continue;
                                }
                            }
                        }
                        slack.push((self.cut_age[k], k));
                    }
                } else {
                    act += 1;
                }
            }
        }
        self.tr_fstats[0] += fkept;
        let r = (self.tr_ret[1] + 1) as f64 / (self.tr_ret[0] + 2) as f64;
        let cap = (act as f64 * (1.0 + r)).ceil() as usize;
        let st = &mut self.tr_stats;
        st[0] += 1;
        st[2] += cap as u64;
        st[3] = st[3].max(cap as u64);
        st[4] += act as u64;
        st[5] += ntree as u64;
        if ntree + nnew <= cap || slack.is_empty() {
            return;
        }
        let need = (ntree + nnew - cap).min(slack.len());
        // 年齢の高い順、同じなら古い (行の前の) 順
        slack.sort_unstable_by(|x, y| y.0.cmp(&x.0).then(x.1.cmp(&y.1)));
        let mut remove = vec![false; self.lp.num_rows()];
        for &(_, k) in &slack[..need] {
            remove[m0 + k] = true;
            let i = m0 + k;
            let (_, up) = self.lp.row_bounds(i);
            let key = pool_key(&self.lp.row(i), up);
            self.tr_removed_keys.insert(key);
        }
        self.tr_ret[0] += need as u64;
        self.tr_stats[1] += need as u64;
        self.delete_lp_rows(&remove);
        // 戻せるのはプールにあるカットだけなので、鍵の集まりがプールより大きくなったらプールにないものを捨てる
        if self.tr_removed_keys.len() > self.cut_pool.len() {
            let keys = &self.cut_pool_keys;
            self.tr_removed_keys.retain(|h| keys.contains_key(h));
        }
        if self.tr_back.len() > self.cut_pool.len() {
            let keys = &self.cut_pool_keys;
            self.tr_back.retain(|h, _| keys.contains_key(h));
        }
    }

    /// カットプールのうち LP 解 `x` が違反するカットの (効き目, 番号)。平坦な複製 (`pool_idx` など) を走査する。
    pub(super) fn pool_violated(&self, x: &[f64]) -> Vec<(f64, usize)> {
        let mut viol: Vec<(f64, usize)> = Vec::new();
        for k in 0..self.cut_pool.len() {
            if self.pool_prop[k] {
                continue;
            }
            let (s, e) = (self.pool_start[k] as usize, self.pool_start[k + 1] as usize);
            let mut act = 0.0;
            for (&v, &j) in self.pool_val[s..e].iter().zip(&self.pool_idx[s..e]) {
                act += v * x[j as usize];
            }
            let r = self.cut_pool[k].1;
            let eff = (act - r) / self.cut_pool[k].2.max(1e-12);
            if eff > 1e-4 && act - r > 1e-6 * (1.0 + r.abs()) {
                viol.push((eff, k));
            }
        }
        viol
    }

    /// 試作 `ENOMOTO_MIP_POOL_SEL` (既定では使わない、analysis/nodespeed_20261123/README.md 5 節): カットプールで LP 解 `x` が破るカットを、
    /// 本数を固定せずにノードの分離と同じ物差し ([`select_cuts`]: 質が最良の半分以上、平行度の上限、1 ラウンドの上限は
    /// `ENOMOTO_T_MIP_HCM_NODE_MAX_CUTS`) で選んで LP に加える (SCIP のプールの分離は、効き目の下限とカット選びで絞った違反カットを
    /// 毎ノード戻す)。呼び出し側は取り出したノードに限らず毎ノード呼ぶ。LP の行が増えすぎていれば先に効いていないカットを外す
    /// ([`Self::pool_cut_round`] と同じ)。加えたら真。値に `e` を含めると、戻したラウンドの解き直しで目的値が伸びなかったときは
    /// 戻したカットを外し、そのノードと子では戻さない (呼び出し側の木のループで判定する)
    pub(super) fn pool_select_round(&mut self, x: &[f64]) -> bool {
        if self.cut_pool.is_empty() {
            return false;
        }
        let viol = self.pool_violated(x);
        // 試作 `ENOMOTO_MIP_ROWKEEP`: 外した行が破られているか (戻るはずか) を数える
        self.rk_check(&viol);
        if viol.is_empty() {
            return false;
        }
        let mut by_key: crate::fixhash::HashMap<(usize, u64), Vec<usize>> = crate::fixhash::HashMap::default();
        let mut cands = Vec::with_capacity(viol.len());
        for &(eff, k) in &viol {
            let (c, r, _) = &self.cut_pool[k];
            by_key.entry((c.len(), r.to_bits())).or_default().push(k);
            cands.push(Candidate { coefs: c.to_vec().into(), rhs: *r, efficacy: eff, forced: false, src: sepprof::SRC_POOL, sub: 0, kind: 0 });
        }
        let chosen = select_cuts(cands, tunable!("ENOMOTO_T_MIP_HCM_NODE_MAX_CUTS", 100usize, usize), self.p);
        if chosen.is_empty() {
            return false;
        }
        let cap = self.p.m + (2 * self.cut_pool.len()).clamp(100, 2000);
        if self.lp.num_rows() + chosen.len() > cap {
            self.remove_inactive_cuts();
        }
        self.age_pool();
        for c in &chosen {
            if let Some(ks) = by_key.get(&(c.coefs.len(), c.rhs.to_bits())) {
                if let Some(&k) = ks.iter().find(|&&k| self.cut_pool[k].0.len() == c.coefs.len() && self.cut_pool[k].0.iter().copied().eq(c.coefs.iter())) {
                    self.tr_pool_returned(k);
                    self.pool_age[k] = 0;
                }
            }
        }
        self.sstat.poolsel_stats[0] += 1;
        self.sstat.poolsel_stats[1] += chosen.len() as u64;
        self.sstat.poolsel_stats[2] += viol.len() as u64;
        let rows: Vec<(Vec<(usize, f64)>, f64, f64)> = chosen.into_iter().map(|c| (c.coefs.to_vec(), f64::NEG_INFINITY, c.rhs)).collect();
        self.tr_make_room(rows.len());
        self.tr_pool_age_evict();
        self.add_cut_rows(&rows);
        true
    }

    /// カットプールから、LP 解 `x` が違反するカットを効き目の大きい順に最大 `max_cuts` 本 LP に加える
    /// (違反しているので今の LP にはないカット)。LP の行が増えすぎていれば先に効いていないカットを外す。加えたら真。
    pub(super) fn pool_cut_round(&mut self, x: &[f64], max_cuts: usize) -> bool {
        if self.cut_pool.is_empty() {
            return false;
        }
        let mut viol = self.pool_violated(x);
        // 試作 `ENOMOTO_MIP_ROWKEEP`: 外した行が破られているか (戻るはずか) を数える (本数で絞る前に)
        self.rk_check(&viol);
        if viol.is_empty() {
            return false;
        }
        // 診断 `ENOMOTO_MIP_DYNCOUNT` ([`super::poolcount`]): 上限で切る分を控える (道筋は変えない)
        if super::dyncount::on() && !self.params.submip && max_cuts != usize::MAX {
            super::poolcount::capture(&viol, max_cuts, |k| (&self.cut_pool[k].0[..], self.cut_pool[k].1, self.cut_pool[k].2));
        }
        // 効き目の大きい順、同じなら番号の小さい順 (全順序なので、上位 `max_cuts` 本を選んでから並べても全体を
        // 安定に並べたのと同じ結果になる)
        let ord = |a: &(f64, usize), b: &(f64, usize)| b.0.total_cmp(&a.0).then(a.1.cmp(&b.1));
        if max_cuts > 0 && viol.len() > max_cuts {
            viol.select_nth_unstable_by(max_cuts - 1, ord);
        }
        viol.truncate(max_cuts);
        viol.sort_unstable_by(ord);
        // `ENOMOTO_T_MIP_POOL_REL` = r (> 0): 効き目が最大のカットの r 倍に満たないカットは戻さない
        let rel = tunable!("ENOMOTO_T_MIP_POOL_REL", 0.0, f64);
        if rel > 0.0 {
            let top = viol[0].0;
            viol.retain(|&(e, _)| e >= rel * top);
        }
        let cap = self.p.m + (2 * self.cut_pool.len()).clamp(100, 2000);
        if self.lp.num_rows() + viol.len() > cap {
            self.remove_inactive_cuts();
        }
        let rows: Vec<(Vec<(usize, f64)>, f64, f64)> = viol.iter().map(|&(_, k)| (self.cut_pool[k].0.to_vec(), f64::NEG_INFINITY, self.cut_pool[k].1)).collect();
        self.age_pool();
        for &(_, k) in &viol {
            self.tr_pool_returned(k);
            self.pool_age[k] = 0;
        }
        self.tr_make_room(rows.len());
        self.tr_pool_age_evict();
        self.add_cut_rows(&rows);
        true
    }

    /// 試作 `ENOMOTO_MIP_NODECNT` の `r`: ノードで経路集約を使うかを根の情報で決める (決めたら以後は同じ)。主のスレッドは、根のカットの
    /// ループ (再スタートの後を含む) で採った経路集約のカットが `ENOMOTO_T_MIP_NODECNT_ROOT_PATH` (既定 1、[`super::rmcut`]) 本以上なら使う。診断に、
    /// 根で採ったカット ([`Solver::nc_root_fp`]) のうち最初に木で分離するノードの LP で効いている (双対値が 0 でない) 行と、そのうち経路集約の
    /// ものを数えて出す。決めた値は共有の待ち行列 ([`WorkPool::nc_rdec`]) に置き、
    /// 従のスレッド (根のカットのループを回さない) はそれを読む。まだ決まっていなければ使わない
    pub(super) fn nc_root_decide(&mut self) -> bool {
        use std::sync::atomic::Ordering;
        if self.sep.nc_rdec == 0 {
            if let Some(d) = self.pool.as_ref().map(|pl| pl.nc_rdec.load(Ordering::Relaxed)).filter(|&d| d != 0) {
                self.sep.nc_rdec = d;
            } else if self.sep.nc_root_cnt[0] > 0 {
                let m = self.lp.num_rows();
                let ncut = self.cut_ids.len().min(m);
                let y = self.lp.row_duals();
                let (mut tight, mut tight_path, mut matched) = (0u64, 0u64, 0u64);
                for i in (m - ncut)..m {
                    let (_, up) = self.lp.row_bounds(i);
                    let Some(&is_path) = self.sep.nc_root_fp.get(&cut_fingerprint(&self.lp.row(i), up)) else { continue };
                    matched += 1;
                    if y.get(i).is_some_and(|v| v.abs() > 1e-9) {
                        tight += 1;
                        tight_path += is_path as u64;
                    }
                }
                let share = tight_path as f64 / tight.max(1) as f64;
                // 判定は根で採った経路集約のカットの本数 (効いている行の割合は診断に出すだけ: 効く neos-1456979 で 0、効かない tr12-30 で 0.71 と分けられない)
                let on = self.sep.nc_root_cnt[1] >= rmcut!("ENOMOTO_T_MIP_NODECNT_ROOT_PATH", 5u64, 1, u64);
                self.sep.nc_rdec = if on { 1 } else { 2 };
                if let Some(pl) = &self.pool {
                    pl.nc_rdec.store(self.sep.nc_rdec, Ordering::Relaxed);
                }
                if env_str!("ENOMOTO_MIP_LOG").is_some() {
                    eprintln!(
                        "MIP: NODECNT root gate: cut rows {ncut}, matched root cuts {matched}, tight {tight}, tight path {tight_path} (share {share:.3}); root chosen {} (path {}); node path aggregation {}",
                        self.sep.nc_root_cnt[0],
                        self.sep.nc_root_cnt[1],
                        if on { "on" } else { "off" }
                    );
                }
            }
        }
        self.sep.nc_rdec == 1
    }

    /// ノードでの分離 (1 ラウンド)。カットを加えたら LP を解き直し、真を返す。LP の行数の上限を超えたら何もしない。
    pub(super) fn node_cut_round(&mut self, x: &[f64]) -> bool {
        // `ENOMOTO_MIP_LOCALCUT` の `a`・`b`: 前のラウンドの局所の分離の伸びと秒をしめる (ノードの LP を解き直した後の値で)
        self.localcut_finish();
        let g = self.node_cut_round_global(x);
        let l = match localcut_mode() {
            Some(m) if !self.params.submip => {
                if m == '1' {
                    self.local_cut_round(x)
                } else if !g && self.localcut_gate(x, m) {
                    // `a`・`b`: 大域の分離が何も加えなかったラウンドだけ、判定が通れば局所の分離を 1 ラウンドする (伸びを局所の分離に帰せるように)
                    self.localcut_begin();
                    let added = self.local_cut_round(x);
                    if !added {
                        self.localcut_finish();
                    }
                    added
                } else {
                    false
                }
            }
            _ => false,
        };
        g || l
    }

    /// `ENOMOTO_MIP_LOCALCUT` ([`localcut_on`]、既定では使わない。analysis/localcut_20261204、analysis/cutsurvey_20261204 の案 1): ノードの分離の
    /// ラウンドで、今のノードの境界 (分枝・伝播で締まった `dom.lo`・`dom.up`) を使ってもう一度分離する (元の行・tableau 行の c-MIR・被覆・
    /// 流れ被覆と経路集約。経路集約の始点は固定費用網型のノードと同じ `ENOMOTO_T_MIP_NODE_FC_PATH_STARTS`)。大域の分離の候補と同じもの
    /// (指紋が同じ) は捨て、残りを同じ選び方・同じ本数の上限 (`ENOMOTO_T_MIP_NODE_MAX_CUTS`、`NODE_CUT_MAXLEN`) で選んで LP に加える。
    /// 局所カットはプールにもスレッド間の共有にも入れず、番号を [`Solver::local_cut_ids`] に控えて、ノードの処理の終わりに外す
    /// ([`Self::remove_local_cuts`])。LP に局所カットがある間は、LP の行の重みから作る証明 (双対証明・実行不能の証明・強分枝の子の証明・
    /// LCG の葉・被約費用の説明) を作らない。新しい閾値はない
    fn local_cut_round(&mut self, x: &[f64]) -> bool {
        let p = self.p;
        let max_rows = self.node_max_rows();
        if self.lp.num_rows() >= max_rows {
            return false;
        }
        self.sstat.localcut_stats[0] += 1;
        self.sep.sep_local = true;
        let mut cands = self.separate(x, true);
        self.sep.sep_local = false;
        self.node_cut_maxlen(&mut cands);
        let n0 = cands.len();
        let gfp = std::mem::take(&mut self.sep.localcut_gfp);
        cands.retain(|c| !gfp.contains(&c.coefs.fingerprint(c.rhs)));
        self.sstat.localcut_stats[1] += n0 as u64;
        self.sstat.localcut_stats[2] += (n0 - cands.len()) as u64;
        if cands.is_empty() {
            return false;
        }
        let room = max_rows - self.lp.num_rows();
        let max_node = room.min(rmcut!("ENOMOTO_T_MIP_NODE_MAX_CUTS", 20usize, crate::mip::rmcut::NO_CAP, usize));
        let chosen = select_cuts(cands, max_node, p);
        if chosen.is_empty() {
            return false;
        }
        let rows: Vec<(Vec<(usize, f64)>, f64, f64)> = chosen.into_iter().map(|c| (c.coefs.to_vec(), f64::NEG_INFINITY, c.rhs)).collect();
        let id0 = self.next_cut_id;
        self.add_cut_rows(&rows);
        self.local_cut_ids.extend(id0..self.next_cut_id);
        self.sstat.localcut_stats[3] += rows.len() as u64;
        true
    }

    /// `ENOMOTO_MIP_LOCALCUT`: LP に残っている局所カットの行を外す (ノードの処理の終わりに呼ぶ)。外した行の中身は、待ち行列のノードの基底で
    /// 足し直す控え (`d2b_rows`) からも消す (ほかのノードに戻さない)
    pub(super) fn remove_local_cuts(&mut self) {
        if self.local_cut_ids.is_empty() {
            return;
        }
        self.sync_cut_age();
        let ids: crate::fixhash::HashSet<u64> = std::mem::take(&mut self.local_cut_ids).into_iter().collect();
        let m0 = self.p.m;
        let mut remove = vec![false; self.lp.num_rows()];
        let mut cnt = 0u64;
        for (k, id) in self.cut_ids.iter().enumerate() {
            if ids.contains(id) {
                remove[m0 + k] = true;
                cnt += 1;
            }
        }
        if cnt > 0 {
            self.delete_lp_rows(&remove);
        }
        self.d2b_rows.retain(|id, _| !ids.contains(id));
        self.sstat.localcut_stats[4] += cnt;
    }

    /// LP の行に局所カット (`ENOMOTO_MIP_LOCALCUT`) が入っているか
    pub(super) fn local_rows_in_lp(&self) -> bool {
        !self.local_cut_ids.is_empty() || (self.dom.has_node_rows() && !super::brrow::has('p'))
    }

    /// 試作 `ENOMOTO_MIP_ROWSYMH` の `g`: LP の行 `i` が支配のカットか
    pub(super) fn is_dom_row(&self, i: usize) -> bool {
        !self.dom_cut_ids.is_empty() && i >= self.p.m && self.cut_ids.get(i - self.p.m).is_some_and(|id| self.dom_cut_ids.contains(id))
    }

    /// 試作 `ENOMOTO_MIP_ROWSYMH` の `g` ([`super::rowsym::dom_cuts`]、段 3): ノードの LP 解 `x` で破れた支配の不等式 cᵀ(x − τx) ≤ 0 (τ ∈ G_row) を
    /// 大域のカットの行として LP に入れる (入れたら真。呼び手が解き直す)。主の求解の最初の木 (再スタートの前、サブ MIP でない) だけで、
    /// 最初に木の問題が G_row を検出した問題の部分であることを確かめる。行はカットのプールに入れない (スレッド間の共有・プールの伝播・
    /// 再スタートの持ち越しに乗せない)。番号を [`Solver::dom_cut_ids`] に控え、再スタートの持ち越しとサブ MIP の写しから除く。
    /// 本数は 1 ラウンド 10 本まで、LP の行の上限はノードの分離と同じ
    pub(super) fn dom_round(&mut self, x: &[f64]) -> bool {
        if self.sep.dom_ready == 0 {
            let on = super::rowsym::dom_cuts() && !self.params.submip && self.params.restarts == 0 && self.watch.is_none();
            self.sep.dom_ready = if on && super::rowsym::dom_base_ok(self.p) { 1 } else { 2 };
        }
        if self.sep.dom_ready != 1 {
            return false;
        }
        let p = self.p;
        let max_rows = self.node_max_rows();
        if self.lp.num_rows() >= max_rows {
            return false;
        }
        super::rowsym::dom_count(2, 1);
        let cuts = super::rowsym::dom_separate(x, (max_rows - self.lp.num_rows()).min(10));
        if cuts.is_empty() {
            return false;
        }
        let rows: Vec<(Vec<(usize, f64)>, f64, f64)> = cuts.into_iter().map(|(c, r)| (c, f64::NEG_INFINITY, r)).collect();
        super::rowsym::dom_count(3, rows.len() as u64);
        let id0 = self.next_cut_id;
        self.add_cut_rows(&rows);
        self.dom_cut_ids.extend(id0..self.next_cut_id);
        true
    }

    /// 試作 `ENOMOTO_MIP_NODESEPCAP` の `t`: 木の LP の行数の推移を控える (ノードの LP の後、年齢を進めるところで呼ぶ)。
    /// ノード数が前に控えたときの 2 倍以上になったときだけ控える。`lp_secs`・`lp_iters` はノードの LP の秒と反復の累計
    pub(super) fn nsc_observe(&mut self, lp_secs: f64, lp_iters: u64) {
        if !nodesepcap('t') {
            return;
        }
        let rows = self.lp.num_rows();
        self.sstat.nsc_max_rows = self.sstat.nsc_max_rows.max(rows);
        let n = self.nodes;
        if n > 0 && self.sstat.nsc_trace.last().is_none_or(|t| n >= 2 * t.0) {
            self.sstat.nsc_trace.push((n, rows, lp_secs, lp_iters, self.node_cut_secs));
        }
    }

    /// ノードの分離で LP の行を足してよい上限: 元の行 + max(2 × 元の行, `ENOMOTO_T_MIP_NODE_ROWS_MIN` (既定 500))
    /// `ENOMOTO_MIP_NODESEPCAP` の `c` (既定、[`nodesepcap`]) では上限を置かない (`usize::MAX`。LP の大きさは年齢で外すことに任せる)
    pub(super) fn node_max_rows(&self) -> usize {
        if nodesepcap('c') {
            return usize::MAX;
        }
        self.p.m + (2 * self.p.m).max(tunable!("ENOMOTO_T_MIP_NODE_ROWS_MIN", 500usize, usize))
    }

    /// `ENOMOTO_MIP_MTZ` の数え ([`super::mtz::TREE`]): 木で足した行が、解き直した後の LP で効いているか
    pub(super) fn mtz_tree_note(&mut self) {
        let ids = std::mem::take(&mut self.sep.mtz_pending);
        if ids.is_empty() {
            return;
        }
        self.sync_cut_age();
        let b = self.lp.basis_ref();
        for (k, id) in self.cut_ids.iter().enumerate().rev().take_while(|e| *e.1 >= ids[0]) {
            if ids.contains(id) {
                super::mtz::tree_add(if b.row[self.p.m + k] == VarStatus::Basic { 5 } else { 4 }, 1);
            }
        }
    }

    fn node_cut_round_global(&mut self, x: &[f64]) -> bool {
        let p = self.p;
        let max_rows = self.node_max_rows();
        self.sstat.nsep_stage[0] += 1;
        self.sstat.nsc_capped = false;
        if self.lp.num_rows() >= max_rows {
            self.sstat.nsep_stage[1] += 1;
            self.sstat.nsc_capped = true;
            return false;
        }
        self.sstat.nsep_stage[2] += 1;
        // ノードでは軽い分離 (経路集約の始点・tableau 行を減らす) で、追加するカットも少なくする
        // `ENOMOTO_MIP_NODE_FACE_SEP`: ノードでも最適面の頂点で分離する ([`Self::separate_face`])
        // 40 問: 使わない 18 問 27.20、使う 18 問 27.36 (neos5 時間切れ -> 59.7 秒、neos-860300 54.2 秒 -> 時間切れ。木での分離の
        // 時間はもともと小さく、差はほぼない)。既定では使わない
        let sl_on = self.sep.sl.stat && !self.params.submip;
        if sl_on {
            self.sep.sl.begin_call(true);
        }
        let dcc_st = if env_str!("ENOMOTO_MIP_NODE_FACE_SEP").is_none() { self.dcc_begin(true, 0) } else { None };
        let mut cands = if env_str!("ENOMOTO_MIP_NODE_FACE_SEP").is_some() { self.separate_face(x, true) } else { self.separate(x, true) };
        if let Some(s) = dcc_st {
            self.dcc_node(s, x, &cands, max_rows);
        }
        for c in &cands {
            let k = (c.src & 0xF) as usize;
            self.sstat.nsep_src[k][0] += 1;
            self.sstat.nsep_src[k][1] += 1;
        }
        self.node_cut_maxlen(&mut cands);
        // 長さで落ちた数 = 候補 − 残り
        for c in &cands {
            self.sstat.nsep_src[(c.src & 0xF) as usize][1] -= 1;
        }
        // `ENOMOTO_MIP_LOCALCUT`: 局所の分離で同じ候補を捨てるため、大域の候補の指紋を控える
        if localcut_on() && !self.params.submip {
            self.sep.localcut_gfp = cands.iter().map(|c| c.coefs.fingerprint(c.rhs)).collect();
        }
        let room = max_rows - self.lp.num_rows();
        let max_node = room.min(rmcut!("ENOMOTO_T_MIP_NODE_MAX_CUTS", 20usize, crate::mip::rmcut::NO_CAP, usize));
        if sl_on {
            self.sl_after_separate(&[&cands]);
        }
        if cands.is_empty() {
            self.sstat.nsep_stage[3] += 1;
            if sl_on {
                self.sep.sl.end_call_without_add();
            }
            return false;
        }
        // 診断 `ENOMOTO_MIP_DYNCOUNT`: 上限がなければ何本採るかを写しで選び直して数える (採る中身・手間の時計は変えない)
        let dc = (super::dyncount::on() && !self.params.submip).then(|| (cands.len(), select_cuts(cands.clone(), room, p).len()));
        let chosen = select_cuts(cands, max_node, p);
        if let Some((nc, nolim)) = dc {
            use super::dyncount as d;
            d::inc(d::NODECUT_ROUND);
            d::add(d::NODECUT_CAND_OVER, (nc > max_node) as u64);
            d::add(d::NODECUT_OVER_HALF, (chosen.len() > max_node / 2) as u64);
            d::add(d::NODECUT_AT_MAX, (chosen.len() >= max_node) as u64);
            d::add(d::NODECUT_BOUND, (nolim > chosen.len()) as u64);
            d::add(d::NODECUT_SUM, chosen.len() as u64);
            d::add(d::NODECUT_SUM_NOLIM, nolim as u64);
        }
        for c in &chosen {
            self.sstat.nsep_src[(c.src & 0xF) as usize][2] += 1;
        }
        // 試作 `ENOMOTO_MIP_NODECNT` の `p`・`h`: ノードで採った経路集約のカットを数え、`g` なら採られないときにやめる
        if self.sep.nc_path_forced && self.smat.tree_sep_fc {
            let np = chosen.iter().filter(|c| matches!(c.src & 0xF, sepprof::SRC_PATH | sepprof::SRC_PATHH)).count() as u64;
            let st = &mut self.sstat.nc_path_stats;
            st[0] += 1;
            st[1] += (np > 0) as u64;
            st[2] += np;
            st[3] += chosen.len() as u64;
            if super::solver::nodecnt('g')
                && st[0] >= tunable!("ENOMOTO_T_MIP_NODECNT_GATE_N", 30u64, u64)
                && (st[1] as f64) < tunable!("ENOMOTO_T_MIP_NODECNT_GATE", 0.3, f64) * st[0] as f64
            {
                self.smat.tree_sep_fc = false;
            }
        }
        let mtz_at: Vec<usize> = (0..chosen.len()).filter(|&k| chosen[k].src & 0xF == sepprof::SRC_EXTRA && chosen[k].sub == SUB_MTZ).collect();
        if chosen.is_empty() {
            self.sstat.nsep_stage[4] += 1;
            if sl_on {
                self.sep.sl.end_call_without_add();
            }
            return false;
        }
        self.sstat.nsep_stage[5] += 1;
        if sl_on {
            self.sl_prepare(&chosen, x);
        }
        let rows: Vec<(Vec<(usize, f64)>, f64, f64)> = chosen.into_iter().map(|c| (c.coefs.to_vec(), f64::NEG_INFINITY, c.rhs)).collect();
        // 加えるカットの非零の数の平均を効き目で続けるノードの分離の密度の判定 ([`Solver::nca_dense`]) に入れる
        let d = rows.iter().map(|r| r.0.len()).sum::<usize>() as f64 / rows.len() as f64;
        self.sep.dcut_last_nnz = d;
        if super::solver::densecut_diag() {
            self.sstat.dcd[0] += rows.len() as f64;
            self.sstat.dcd[1] += d * rows.len() as f64;
        }
        self.sep.nca_cut_nnz = Some(self.sep.nca_cut_nnz.map_or(d, |e| 0.9 * e + 0.1 * d));
        // カットはプールにも入れ (他のノードで違反すれば戻る)、このノードで効いていないカットは外してから加える
        // (HiGHS の aging と同じく LP を小さく保つ。外したカットもプールにあれば戻せる)
        if env_str!("ENOMOTO_MIP_NODE_CUTS_KEEP").is_none() {
            for (c, _, r) in &rows {
                self.add_to_pool(c, *r);
            }
            self.remove_aged_cuts();
        }
        self.tr_make_room(rows.len());
        super::mtz::tree_add(3, mtz_at.len() as u64);
        self.sep.mtz_pending = mtz_at.iter().map(|&k| self.next_cut_id + k as u64).collect();
        self.add_cut_rows(&rows);
        if sl_on {
            self.sep.sl.bind(self.next_cut_id);
        }
        true
    }

    /// HiGHS 流のカット管理 (`Solver::highs_cutmgmt`) でのノードでの分離 1 ラウンド: プールで違反しているカットと、
    /// 新しく分離したカット (軽い分離) を合わせて選び (最大 `ENOMOTO_T_MIP_HCM_NODE_MAX_CUTS` 本)、年齢の上限を超えたカットを
    /// 外してから加える。加えたら真 (呼び出し側が LP を解き直す)。LP の行数の上限を超えていれば何もしない。
    pub(super) fn hcm_node_sep_round(&mut self, x: &[f64], fresh: bool) -> bool {
        let p = self.p;
        let max_rows = self.node_max_rows();
        if self.lp.num_rows() >= max_rows {
            return false;
        }
        // `fresh` でなければプールのカットだけ (安価。年齢で外れた根のカットを戻すのが主な役目)
        crate::simplex::slope_intercept_dual::xprof("hcm_pre");
        let sl_on = self.sep.sl.stat && !self.params.submip;
        if sl_on {
            self.sep.sl.begin_call(true);
        }
        let mut cands = if fresh { self.separate(x, true) } else { Vec::new() };
        self.node_cut_maxlen(&mut cands);
        if sl_on {
            self.sl_after_separate(&[&cands]);
        }
        crate::simplex::slope_intercept_dual::xprof("hcm_sep");
        for (eff, k) in self.pool_violated(x) {
            let (c, r, _) = &self.cut_pool[k];
            cands.push(Candidate { coefs: c.to_vec().into(), rhs: *r, efficacy: eff, forced: false, src: sepprof::SRC_POOL, sub: 0, kind: 0 });
        }
        crate::simplex::slope_intercept_dual::xprof("hcm_pool");
        if cands.is_empty() {
            return false;
        }
        let room = max_rows - self.lp.num_rows();
        // 1 ラウンドの本数は根と同じ程度まで許す (HiGHS はプールの違反カットを平行度だけで絞る)。年齢で外れたカットが多い
        // ノードでは、20 本ずつでは根で効いていたカットが戻りきらず、ノードの LP が根より弱くなって木の下界が動かなかった
        let max_node = room.min(tunable!("ENOMOTO_T_MIP_HCM_NODE_MAX_CUTS", 100usize, usize));
        let chosen = select_cuts(cands, max_node, p);
        if !self.params.submip && super::dyncount::on() {
            super::dyncount::inc(super::dyncount::HCMCUT_ROUND);
            super::dyncount::add(super::dyncount::HCMCUT_AT_MAX, (chosen.len() >= max_node) as u64);
        }
        if chosen.is_empty() {
            if sl_on {
                self.sep.sl.end_call_without_add();
            }
            return false;
        }
        if sl_on {
            self.sl_prepare(&chosen, x);
        }
        let rows: Vec<(Vec<(usize, f64)>, f64, f64)> = chosen.into_iter().map(|c| (c.coefs.to_vec(), f64::NEG_INFINITY, c.rhs)).collect();
        for (c, _, r) in &rows {
            self.add_to_pool(c, *r);
        }
        self.remove_aged_cuts();
        self.add_cut_rows(&rows);
        if sl_on {
            self.sep.sl.bind(self.next_cut_id);
        }
        true
    }

    /// `ENOMOTO_MIP_NODE_CUT_MAXLEN` (試作、既定では使わない): ノードの分離で作ったカットのうち、非零の数が max(50, 列 / 40) を
    /// 超えるものを捨てる (CglGomory の `dynamicLimitInTree_`。プールから戻すカットは捨てない)。加えるカットの非零の平均
    /// (ノードの分離を続けるかの密度の判定 [`Solver::nca_dense`] が見る `nca_cut_nnz`) は残ったカットで数える
    fn node_cut_maxlen(&self, cands: &mut Vec<Candidate>) {
        if env_def!("ENOMOTO_MIP_NODE_CUT_MAXLEN", "1").is_none() {
            return;
        }
        let maxlen = self.node_maxlen();
        cands.retain(|c| c.coefs.len() <= maxlen);
    }

    /// [`Self::node_cut_maxlen`] の長さの上限
    pub(super) fn node_maxlen(&self) -> usize {
        super::dyncount_cuts::val(super::dyncount_cuts::MAXLEN_MIN, tunable!("ENOMOTO_T_MIP_NODE_CUT_MAXLEN_MIN", 50usize, usize)).max(self.p.n_full() / super::dyncount_cuts::val(super::dyncount_cuts::MAXLEN_DIV, tunable!("ENOMOTO_T_MIP_NODE_CUT_MAXLEN_DIV", 40usize, usize)).max(1))
    }

    /// 試作 `ENOMOTO_MIP_CONFCUT` の `n` ([`Solver::confcut_node_round`]): 衝突・証明のカットの候補だけで、[`Self::node_cut_round`] と同じく
    /// 長さで絞り ([`Self::node_cut_maxlen`])、[`select_cuts`] で `ENOMOTO_T_MIP_NODE_MAX_CUTS` 本まで選び、プールに入れて年齢で行を外してから加える
    pub(super) fn node_conf_round(&mut self, x: &[f64]) -> bool {
        let p = self.p;
        let max_rows = self.node_max_rows();
        if self.lp.num_rows() >= max_rows {
            return false;
        }
        let mut cands: Vec<Candidate> = Vec::new();
        for (c, r, is_proof) in self.confcut_rows(x) {
            if let Some(cand) = conf_candidate(c, r, x) {
                self.sstat.confcut_stats[if is_proof { 2 } else { 1 }] += 1;
                if self.sep.confcut_fp.len() > 200_000 {
                    self.sep.confcut_fp.clear();
                }
                self.sep.confcut_fp.insert(cand.coefs.fingerprint(cand.rhs), is_proof);
                cands.push(cand);
            }
        }
        self.node_cut_maxlen(&mut cands);
        if cands.is_empty() {
            return false;
        }
        let room = max_rows - self.lp.num_rows();
        let chosen = select_cuts(cands, room.min(rmcut!("ENOMOTO_T_MIP_NODE_MAX_CUTS", 20usize, crate::mip::rmcut::NO_CAP, usize)), p);
        if chosen.is_empty() {
            return false;
        }
        let rows: Vec<(Vec<(usize, f64)>, f64, f64)> = chosen.into_iter().map(|c| (c.coefs.to_vec(), f64::NEG_INFINITY, c.rhs)).collect();
        if env_str!("ENOMOTO_MIP_NODE_CUTS_KEEP").is_none() {
            for (c, _, r) in &rows {
                self.add_to_pool(c, *r);
            }
            self.remove_aged_cuts();
        }
        self.add_cut_rows(&rows);
        true
    }

    /// LP にカットの行を加える (年齢 0)。
    #[track_caller]
    /// 診断 `ENOMOTO_MIP_DEBUG_ROWDEG` ([`super::rowdeg`]): 今の LP のカットの行を族 × (張り付き・緩い・退化) で数える
    pub(super) fn rowdeg_count(&mut self) -> super::rowdeg::Count {
        self.sync_cut_age();
        let m0 = self.p.m;
        let mr = self.lp.num_rows();
        let b = self.lp.basis_ref();
        let act = self.lp.row_activities_ref();
        let mut c = super::rowdeg::Count::default();
        for i in m0..mr {
            let (_, up) = self.lp.row_bounds(i);
            let class = if b.row[i] != VarStatus::Basic {
                0
            } else if act[i] < up - 1e-6 * (1.0 + up.abs()) {
                1
            } else {
                2
            };
            c.add(super::rowdeg::family_of(self.cut_ids[i - m0]), class, self.lp.row_ref(i).len());
        }
        c
    }

    /// 診断 `ENOMOTO_MIP_DEBUG_ROWDEG`: 今の LP で退化している (論理変数が基底で活動が右辺にある) カットの行の番号
    fn rowdeg_degen_ids(&mut self) -> Vec<u64> {
        self.sync_cut_age();
        let m0 = self.p.m;
        let mr = self.lp.num_rows();
        let b = self.lp.basis_ref();
        let act = self.lp.row_activities_ref();
        (m0..mr)
            .filter(|&i| {
                let (_, up) = self.lp.row_bounds(i);
                b.row[i] == VarStatus::Basic && act[i] >= up - 1e-6 * (1.0 + up.abs())
            })
            .map(|i| self.cut_ids[i - m0])
            .collect()
    }

    /// 診断 `ENOMOTO_MIP_DEBUG_ROWDEG`: 木の中の行の内訳と、根の終わりに退化していた行の今の状態
    fn rowdeg_tree_report(&mut self) {
        let c = self.rowdeg_count();
        let m0 = self.p.m;
        let mr = self.lp.num_rows();
        let b = self.lp.basis_ref();
        let act = self.lp.row_activities_ref();
        let mut st = [0usize; 3];
        for i in m0..mr {
            if super::rowdeg::was_root_degen(self.cut_ids[i - m0]) {
                let (_, up) = self.lp.row_bounds(i);
                let k = if b.row[i] != VarStatus::Basic { 0 } else if act[i] < up - 1e-6 * (1.0 + up.abs()) { 1 } else { 2 };
                st[k] += 1;
            }
        }
        let n0 = super::rowdeg::root_degen_len();
        let gone = n0.saturating_sub(st.iter().sum::<usize>());
        // 元の行 (再スタートで組み込んだカットも含む) のうち等式でない行の 張り付き/緩い/退化
        let mut ms = [0usize; 4];
        for i in 0..m0.min(mr) {
            let (lo, up) = self.lp.row_bounds(i);
            if lo == up {
                ms[3] += 1;
                continue;
            }
            let at = (up.is_finite() && act[i] >= up - 1e-6 * (1.0 + up.abs())) || (lo.is_finite() && act[i] <= lo + 1e-6 * (1.0 + lo.abs()));
            let k = if b.row[i] != VarStatus::Basic { 0 } else if at { 2 } else { 1 };
            ms[k] += 1;
        }
        eprintln!(
            "ROWDEG tree node {} (restarts {}): LP rows {} (model {m0}: inequalities tight/slack/degenerate {}/{}/{}, equalities {}), {} | root-end degenerate {n0}: now tight/slack/degenerate/out {}/{}/{}/{gone}",
            self.nodes, self.params.restarts, mr, ms[0], ms[1], ms[2], ms[3], c.line(), st[0], st[1], st[2]
        );
    }

    /// 試作 `ENOMOTO_MIP_IBYLD` ([`super::ibyld`]): 前のラウンドで足した行が今の LP で張り付いているか (論理変数が非基底) を数える
    fn ibyld_observe(&mut self) {
        let m0 = self.p.m;
        let mr = self.lp.num_rows();
        let b = self.lp.basis_ref();
        let pos: crate::fixhash::HashMap<u64, usize> = self.cut_ids.iter().enumerate().map(|(k, &id)| (id, m0 + k)).collect();
        let obj = self.lp.objective();
        let tight = |id: u64| pos.get(&id).filter(|&&i| i < mr).map(|&i| b.row[i] != VarStatus::Basic);
        super::dyncount::tab_tight(obj, tight);
        let mut st = std::mem::take(&mut self.sep.ibyld);
        st.verbose = self.params.verbose;
        st.lp_rows = mr;
        st.observe(obj, tight);
        self.sep.ibyld = st;
    }

    pub(super) fn add_cut_rows(&mut self, rows: &[(Vec<(usize, f64)>, f64, f64)]) {
        if rowsrc_on() && !self.params.submip {
            rowsrc_count(std::panic::Location::caller(), true, rows.len());
        }
        self.debug_check_cut_rows(rows);
        // 診断 `ENOMOTO_MIP_DIAG_ROOTCUTS` ([`super::rootcutdiag`]): 外した根のカットが戻ったかを数える
        if super::rootcutdiag::on() && !self.params.submip && self.pool_tid == 0 {
            for (c, lo, up) in rows {
                super::rootcutdiag::added(super::rootcutdiag::fp(c, *lo, *up), self.nodes);
            }
        }
        // 試作 `ENOMOTO_MIP_ROWKEEP`: 外した行が分離でまた加わったかを数える
        if !self.params.submip && super::solver::rowkeep::on() {
            self.rk_readd(rows);
        }
        // 試作 `ENOMOTO_MIP_NODEROWS_ADAPT` の `u`: nra が外した行が戻ったかを数える
        if !self.params.submip && super::solver::nra_on() && super::solver::nra_has('u') && !super::solver::rowkeep::on() {
            self.nra_u_returned(rows);
        }
        // 試作 `ENOMOTO_MIP_CONFCUT`: 衝突・証明のカット (分離の候補にしたものの指紋) が入った数を数える
        if !self.sep.confcut_fp.is_empty() {
            for (c, _, r) in rows {
                if let Some(&is_proof) = self.sep.confcut_fp.get(&cut_fingerprint(c, *r)) {
                    self.sstat.confcut_stats[if is_proof { 4 } else { 3 }] += 1;
                    self.sep.confcut_node_added = true;
                }
            }
        }
        self.sync_cut_age();
        self.lp.add_rows(rows);
        self.cut_age.extend(std::iter::repeat_n(0, rows.len()));
        for _ in 0..rows.len() {
            self.cut_ids.push(self.next_cut_id);
            self.next_cut_id += 1;
        }
        self.row_log.push(super::solver::RowEdit::Add(rows.len()));
    }

    /// 診断用 (デバッグ解): LP に加えるカットの行がデバッグ解を切っていれば表示する ([`Self::add_cut_rows`])。
    fn debug_check_cut_rows(&self, rows: &[(Vec<(usize, f64)>, f64, f64)]) {
        // 診断用 (デバッグ解): どのスレッドでも、LP に加えるカットの行がデバッグ解を切っていれば表示する (打ち切り値より良いときだけ)
        if self.dbg_on {
            super::solver::DEBUG_SOL.with(|d| {
                if let Some(x) = d.borrow().as_ref() {
                    if self.p.objective(x) < self.prune_limit() - 1e-6 {
                        for (k, (c, lo, up)) in rows.iter().enumerate() {
                            let act: f64 = c.iter().map(|&(j, a)| a * x[j]).sum();
                            if act < lo - 1e-6 * (1.0 + lo.abs()) || act > up + 1e-6 * (1.0 + up.abs()) {
                                let terms: Vec<String> = c.iter().take(8).map(|&(j, a)| format!("{a:+.4}*x{j}[{:.4}]", x[j])).collect();
                                eprintln!("MIP_DEBUG_SOL: node {} thread {}: cut row {k} of {} added to the LP (as row {}) is violated by the debug solution: {lo} <= {act:.10e} <= {up}, len {}: {}{}", self.nodes, self.pool_tid, rows.len(), self.lp.num_rows() + k, c.len(), terms.join(" "), if c.len() > 8 { " ..." } else { "" });
                            }
                        }
                    }
                }
            });
        }
    }

    /// `ENOMOTO_MIP_HL2_D2` の `b` (D2b、[`hl2_d2`]): 消すカットの行のうち、待ち行列のノードの保存した基底で効いているもの (保護の参照のあるもの)
    /// の中身 (係数, 下限, 上限) をカットの番号で取っておく。取り出したノードの基底を置く前に足し直す ([`Solver::d2b_readd`])。
    /// 保護の参照がなくなったものは、取っておく数が LP の行の 2 倍 + 1000 を超えたときに捨てる
    pub(super) fn d2b_store_deleted(&mut self, remove: &[bool]) {
        if !(hl2_d2('b') || hl2_d2('B')) || self.params.submip {
            return;
        }
        let m0 = self.p.m;
        let mr = self.lp.num_rows().min(remove.len());
        for i in m0..mr {
            if remove[i] {
                let id = self.cut_ids[i - m0];
                if self.queue.is_protected(id) && !self.d2b_rows.contains_key(&id) {
                    let (lo, up) = self.lp.row_bounds(i);
                    self.d2b_rows.insert(id, (self.lp.row(i), lo, up));
                    self.sstat.d2_stats[2] += 1;
                }
            }
        }
        if self.d2b_rows.len() > 2 * self.lp.num_rows() + 1000 {
            let q = &self.queue;
            self.d2b_rows.retain(|id, _| q.is_protected(*id));
        }
    }

    /// LP の行を消す (カットの年齢も合わせて消す)。
    #[track_caller]
    pub(super) fn delete_lp_rows(&mut self, remove: &[bool]) {
        if rowsrc_on() && !self.params.submip {
            rowsrc_count(std::panic::Location::caller(), false, remove.iter().filter(|&&b| b).count());
        }
        // 診断 `ENOMOTO_MIP_DIAG_ROOTCUTS` ([`super::rootcutdiag`]): 外す根のカットを呼び出し元ごとに数える
        if super::rootcutdiag::on() && !self.params.submip && self.pool_tid == 0 {
            let at = std::panic::Location::caller();
            for i in self.p.m..self.lp.num_rows().min(remove.len()) {
                if remove[i] {
                    let (lo, up) = self.lp.row_bounds(i);
                    super::rootcutdiag::dropped(super::rootcutdiag::fp(&self.lp.row(i), lo, up), self.nodes, at);
                }
            }
        }
        self.sync_cut_age();
        // 試作 `ENOMOTO_MIP_ROWKEEP` (とその診断): 木の中で外すカットの行を数える
        self.rk_count_deleted(remove.iter().skip(self.p.m).filter(|&&b| b).count());
        self.rk_trace_drop(remove, std::panic::Location::caller());
        self.d2b_store_deleted(remove);
        let m0 = self.p.m;
        let mut k = m0;
        self.cut_age.retain(|_| {
            let keep = !remove[k];
            k += 1;
            keep
        });
        let mut k = m0;
        let track = !self.ts_cut_ids.is_empty();
        let mut ntree = 0u64;
        let mut nother = 0u64;
        self.cut_ids.retain(|id| {
            let keep = !remove[k];
            k += 1;
            if !keep && track {
                if self.ts_cut_ids.contains(id) { ntree += 1 } else { nother += 1 }
            }
            keep
        });
        self.sstat.tsd[1] += ntree;
        self.sstat.tsd[2] += nother;
        self.lp.delete_rows(remove);
        self.row_log.push(super::solver::RowEdit::delete(remove));
    }

    /// カットの年齢の長さを LP のカットの行の数に合わせる (足りなければ 0 で埋める)。
    #[track_caller]
    pub(super) fn sync_cut_age(&mut self) {
        let want = self.lp.num_rows().saturating_sub(self.p.m);
        self.cut_age.resize(want, 0);
        if self.cut_ids.len() > want {
            // 診断 `ENOMOTO_MIP_ROWKEEP_TRACE`: 戻した行が LP の外で消えて切り詰められたら、呼んだ場所とともに出す
            if super::solver::rowkeep::trace() {
                let mut rm = vec![false; self.p.m + self.cut_ids.len()];
                for r in rm.iter_mut().skip(self.p.m + want) {
                    *r = true;
                }
                self.rk_trace_drop(&rm, std::panic::Location::caller());
            }
            self.cut_ids.truncate(want);
        }
        while self.cut_ids.len() < want {
            self.cut_ids.push(self.next_cut_id);
            self.next_cut_id += 1;
        }
    }

    /// 年齢での削除 ([`Self::remove_aged_cuts`]) が待ち行列のノードの保護を守るか (従来の `ENOMOTO_MIP_PROTECT_QUEUE_CUTS` の条件)
    pub(super) fn prot_aging_on(&self) -> bool {
        !(env_str!("ENOMOTO_MIP_PROTECT_QUEUE_CUTS").is_none() || env_str!("ENOMOTO_MIP_NO_PROTECT_QUEUE_CUTS").is_some() || self.params.submip || (self.highs_cutmgmt() && env_str!("ENOMOTO_MIP_HCM_PROTECT").is_none()))
    }

    /// 年齢での削除で、カット `id` を守るか
    fn prot_aging(&self, id: u64) -> bool {
        self.brx.ids.contains_key(&id) || self.prot_aging_on() && self.queue.is_protected(id)
    }

    /// 今の LP の基底で効いている (論理変数が非基底の) カットの番号 (待ち行列に入れるノードに持たせ、その間は年齢で
    /// 外さない。取り出したときに保存した基底が必ず合う)。既定では使わない (`ENOMOTO_MIP_PROTECT_QUEUE_CUTS` で使う)。
    /// 以前は既定で使っていた (40 問: 19 問 27.04 -> 19 問 26.89、保護して年齢の上限を一律 30 にすると 17 問 27.55) が、待ち行列の
    /// ノードが数千あると、それぞれが入れた時点で効いていたカットの和でほぼ全てのカットが外せなくなり LP が膨らむ (pk1 は元 45 行が
    /// 約 545 行になり、ノードの LP が 2 倍遅い)。その計測は役の復帰で `idle` が下に回り待ち行列がほぼ空になる不具合のある状態で
    /// 取ったもの (analysis/pk1_variance_20261017.md)。HiGHS も保護せず、基底が行と合わなければ今の基底から解く
    pub(super) fn basis_protected_cuts(&mut self) -> Option<std::rc::Rc<Vec<u64>>> {
        // HiGHS 流のカット管理では保護しない (HiGHS と同じく、取り出したノードの基底が LP の行と合わなければ今の基底から解く。
        // 保護すると待ち行列のノードが数千あるときほぼ全てのカットが外せず、neos-911970 では LP が行数の上限 607 に張り付いた)
        // `ENOMOTO_MIP_HL2_D2` ([`hl2_d2`]): 年齢での削除で守らなくても、保護のデータ (効いていたカットの番号) は作る
        if !(self.prot_aging_on() || (hl2_d2_any() && !self.params.submip)) {
            return None;
        }
        self.sync_cut_age();
        let m0 = self.p.m;
        let mr = self.lp.num_rows();
        if mr <= m0 {
            return None;
        }
        let b = self.lp.basis_ref();
        let v: Vec<u64> = (m0..mr).filter(|&i| b.row[i] != VarStatus::Basic).map(|i| self.cut_ids[i - m0]).collect();
        if v.is_empty() { None } else { Some(std::rc::Rc::new(v)) }
    }

    /// ノードの LP の後に呼ぶ (HiGHS の LP の aging): 効いていない (論理変数が基底で行に余裕がある) カットの年齢を
    /// 1 増やし、効いているカットは 0 に戻す。
    pub(super) fn age_cuts(&mut self) {
        self.sync_cut_age();
        // 診断 `ENOMOTO_MIP_DEBUG_ROWDEG` ([`super::rowdeg`]): 木の中で、ノード数が 2 の冪を越えるたびに行の内訳を出す
        if super::rowdeg::on() && !self.params.submip && self.nodes > 1 && super::rowdeg::tree_tick(self.nodes) {
            self.rowdeg_tree_report();
        }
        // 試作 `ENOMOTO_MIP_NRA_ORDER` の `c`・`d`: 締まった回数を数える
        self.nra_tight_update();
        // 試作 `ENOMOTO_MIP_TCUTPROMO` ([`super::solver::tcutpromo`]): 張り付きを数え、張り付き続ける大域のカットの行を捨てない行に格上げする
        self.tcp_observe();
        // 試作 `ENOMOTO_MIP_ROWKEEP` ([`super::solver::rowkeep`]): 緩んでいる行の持ち続ける手間 H を積む
        self.rk_observe();
        // 試作 `ENOMOTO_MIP_NODEROWS_ADAPT` の `3`: 年齢を進めた回数 (外した行の年齢をこの差で見積もる)
        self.sep.nra_age_tick += 1;
        if self.cut_age.is_empty() {
            return;
        }
        let m0 = self.p.m;
        let b = self.lp.basis_ref();
        let act = self.lp.row_activities_ref();
        // 相対的な基準 (既定では使わない):
        // `ENOMOTO_T_MIP_CUT_SLACK_REL` = s (> 0): 余裕のあるカットのうち、正規化した余裕 (余裕 / 係数の 2 ノルム) が
        //   カットの中で最大のものの s 倍に満たないもの (ほぼ効いている) は年齢を増やさない
        // `ENOMOTO_T_MIP_CUT_DUAL_REL` = d (> 0): 効いている (論理変数が非基底の) カットのうち、|双対値| がカットの中で
        //   最大のものの d 倍に満たないもの (退化して効いているだけ) は年齢を増やす
        // 40 問 (19 問は同じ): 既定 25.28 に対し s=0.1 は 24.96 だったが、もう一度並べると 25.37 (s=0.05 25.31、
        // s=0.3 25.28)。d=0.01 は 25.35、プールの r=0.1 は 25.26。差はばらつきの範囲なので、どれも既定では使わない
        let srel = tunable!("ENOMOTO_T_MIP_CUT_SLACK_REL", 0.0, f64);
        let drel = tunable!("ENOMOTO_T_MIP_CUT_DUAL_REL", 0.0, f64);
        let ncut = self.cut_age.len();
        // 正規化した余裕 (`srel > 0` のときだけ作る)
        let mut nslack = Vec::new();
        let mut max_slack = 0.0f64;
        if srel > 0.0 {
            nslack = vec![0.0f64; ncut];
            for k in 0..ncut {
                let i = m0 + k;
                let (_, up) = self.lp.row_bounds(i);
                if b.row[i] == VarStatus::Basic && act[i] < up - 1e-6 * (1.0 + up.abs()) {
                    let id = self.cut_ids[k];
                    let norm = match self.cut_norm.get(&id) {
                        Some(&v) => v,
                        None => {
                            let v = self.lp.row_ref(i).iter().map(|&(_, a)| a * a).sum::<f64>().sqrt().max(1e-12);
                            self.cut_norm.insert(id, v);
                            v
                        }
                    };
                    nslack[k] = (up - act[i]) / norm;
                    max_slack = max_slack.max(nslack[k]);
                }
            }
            if self.cut_norm.len() > 4 * ncut + 1000 {
                let live: crate::fixhash::HashSet<u64> = self.cut_ids.iter().copied().collect();
                self.cut_norm.retain(|id, _| live.contains(id));
            }
        }
        let mut dual = Vec::new();
        let mut max_dual = 0.0f64;
        if drel > 0.0 {
            dual = self.lp.row_duals();
            for k in 0..ncut {
                if b.row[m0 + k] != VarStatus::Basic {
                    max_dual = max_dual.max(dual[m0 + k].abs());
                }
            }
        }
        // `ENOMOTO_MIP_TREESEP2` の a: 木の分離で加えたカットは HiGHS の数え方 (退化して基底にある行・双対値 0 の行も年齢を増やす)
        let ts2a = self.ts2_has('a') && self.ts2_id0 != u64::MAX;
        let y2 = if ts2a { self.lp.row_duals() } else { Vec::new() };
        for (k, age) in self.cut_age.iter_mut().enumerate() {
            let i = m0 + k;
            let (_, up) = self.lp.row_bounds(i);
            if ts2a && self.cut_ids[k] >= self.ts2_id0 {
                // HiGHS の `performAging` と同じく、双対値 0 の非基底の行は年齢をそのままにする (外すのは基底の行だけ。
                // 非基底の行を外すと基底が崩れ、大きな LP (uccase12・unitcal_7) でノードの LP の反復が 6〜7 倍になった)
                if b.row[i] == VarStatus::Basic {
                    *age = age.saturating_add(1);
                } else if y2[i].abs() > 1e-9 {
                    *age = 0;
                }
                continue;
            }
            if b.row[i] == VarStatus::Basic && act[i] < up - 1e-6 * (1.0 + up.abs()) {
                if srel > 0.0 && nslack[k] < srel * max_slack {
                    continue;
                }
                *age = age.saturating_add(1);
            } else if drel > 0.0 && b.row[i] != VarStatus::Basic && dual[i].abs() < drel * max_dual {
                *age = age.saturating_add(1);
            } else {
                *age = 0;
            }
        }
        if !self.merged_cuts.is_empty() {
            for k in 0..ncut {
                if self.merged_cuts.contains(&self.cut_ids[k]) {
                    self.cut_age[k] = 0;
                }
            }
        }
    }

    /// 年齢が上限 (`ENOMOTO_T_MIP_CUT_AGE_LIMIT`、既定 300。HiGHS の `mip_lp_age_limit` は 10 だが、10 では binkar10_1 で効くカットまで外れた) を超えたカットを LP から外す
    /// (プールにあるカットは、違反すればまた戻る)。外した数を返す。
    /// 年齢は今のノードで効いていない回数なので、待ち行列のノードで効いているカットまで外れうる。そのノードを取り出すと
    /// 保存した基底が合わず LP がほぼ解き直しになる (binkar10_1: 上限 30 で 1 ノード平均 272 反復、外さなければ 37)。
    /// 40 問: 上限 30 は 17 問 27.21、100 は 19 問 27.05、300 は 19 問 26.64 (外さないと neos5 で LP が重くなる)
    ///
    /// `ENOMOTO_T_MIP_CUT_AGE_PER_ROW` = f (> 0): 上限を f × (元の行の数) にして [`ENOMOTO_T_MIP_CUT_AGE_MIN`, 上の上限] に収める
    /// (行の少ない問題ではカットが LP を何倍にもする: markshare_4_0 は 4 行で、上限 300 だと遅くなった)。
    /// `ENOMOTO_T_MIP_CUT_ROWS_CAP` = r (> 0): カットの行が max(r × 元の行の数, 200) を超えたら、年齢の高い順に外して収める。
    pub(super) fn remove_aged_cuts(&mut self) -> usize {
        // 試作 `ENOMOTO_MIP_ROWKEEP` ([`super::solver::rowkeep`]): 年齢の上限の代わりに、行ごとの H ≥ B で外す
        let removed = if super::solver::rowkeep::on() && !self.params.submip {
            self.rk_remove(7)
        } else {
            let limit = self.aged_cut_limit();
            self.remove_cuts_older_than(limit)
        };
        self.remove_aged_cuts_rest(removed)
    }

    /// [`Self::remove_aged_cuts`] の年齢の上限 (試作 `ENOMOTO_MIP_NODEROWS_ADAPT` の `3` も同じ上限を使う)
    pub(super) fn aged_cut_limit(&self) -> u32 {
        let base = tunable!("ENOMOTO_T_MIP_CUT_AGE_LIMIT", 300u32, u32);
        // 既定は f = 0.5 (40 問: 一律 300 の 19 問 26.72 に対し 19 問 26.41。markshare_4_0 (4 行) 25 -> 14 秒、
        // neos5 (63 行) は 42 -> 48 秒。カットの行の総数で抑える形 (`ENOMOTO_T_MIP_CUT_ROWS_CAP=2`) は 26.61)
        let f = tunable!("ENOMOTO_T_MIP_CUT_AGE_PER_ROW", 0.5, f64);
        // HiGHS 流のカット管理では上限を `ENOMOTO_T_MIP_HCM_AGE_LIMIT` (HiGHS の mip_lp_age_limit は 10) にする。
        // 30 では neos-911970 の木の下界が根から動かず (潜りの間に根で効いていたカットが外れ、ノードの LP が根より弱くなる)、
        // 100 で下界 54.70 / 上界 54.76 (最適値)。mik-250 は 30 でも 100 でも 60 秒で解けない (既定は 35 秒)
        if self.highs_cutmgmt() {
            tunable!("ENOMOTO_T_MIP_HCM_AGE_LIMIT", 100u32, u32)
        } else if f > 0.0 {
            let lo = tunable!("ENOMOTO_T_MIP_CUT_AGE_MIN", 30u32, u32);
            ((f * self.p.m as f64) as u32).clamp(lo.min(base), base)
        } else {
            base
        }
    }

    /// [`Self::remove_aged_cuts`] の残り (年齢の上限で外した後の、木の分離のカット・密なカットなどの片づけ)
    fn remove_aged_cuts_rest(&mut self, mut removed: usize) -> usize {
        // `ENOMOTO_T_MIP_TREE_SEP_CUT_AGE` = a (> 0): `ENOMOTO_MIP_TREE_SEP` のラウンドで加えたカットは年齢 a で外す
        // (根のカットは上の上限のまま)。ノードで加えたカットの行が残ってノードの LP が重くなるのを抑える
        let ts_age = if self.ts2_has('a') { tunable!("ENOMOTO_T_MIP_TREESEP2_AGE", 10u32, u32) } else { tunable!("ENOMOTO_T_MIP_TREE_SEP_CUT_AGE", 0u32, u32) };
        let ts2a = self.ts2_has('a');
        if ts_age > 0 && (!self.ts_cut_ids.is_empty() || ts2a) {
            self.sync_cut_age();
            let m0 = self.p.m;
            let mut remove = vec![false; self.lp.num_rows()];
            let mut cnt = 0;
            for (k, &age) in self.cut_age.iter().enumerate() {
                let tree = if ts2a { self.cut_ids[k] >= self.ts2_id0 && self.lp.basis_ref().row[m0 + k] == VarStatus::Basic } else { self.ts_cut_ids.contains(&self.cut_ids[k]) };
                if age > ts_age && tree && !self.prot_aging(self.cut_ids[k]) {
                    remove[m0 + k] = true;
                    cnt += 1;
                }
            }
            if cnt > 0 {
                self.delete_lp_rows(&remove);
                removed += cnt;
                self.sstat.tsd[5] += cnt as u64;
            }
            if self.ts_cut_ids.len() > 4 * self.cut_ids.len() + 1000 {
                let live: crate::fixhash::HashSet<u64> = self.cut_ids.iter().copied().collect();
                self.ts_cut_ids.retain(|id| live.contains(id));
            }
        }
        // 試作 `ENOMOTO_MIP_DENSECUT` の `a`・`g` ([`super::solver::densecut_has`]): 根の後に入った密なカット・伸びの小さかった密なラウンドのカットを、
        // 基底にあれば短い年齢で外す
        let (dca, dcg) = (super::solver::densecut_has('a'), super::solver::densecut_has('g'));
        if (dca || dcg) && self.ts2_id0 != u64::MAX && !self.params.submip {
            self.sync_cut_age();
            let m0 = self.p.m;
            let thr = tunable!("ENOMOTO_T_MIP_DENSECUT_RATIO", 5.0, f64) * self.row_nnz_mean();
            let age_a = tunable!("ENOMOTO_T_MIP_DENSECUT_AGE", 10u32, u32);
            let age_g = tunable!("ENOMOTO_T_MIP_DENSECUT_WEAK_AGE", 1u32, u32);
            let mut remove = vec![false; self.lp.num_rows()];
            let (mut ca, mut cg) = (0u64, 0u64);
            {
                let b = self.lp.basis_ref();
                for k in 0..self.cut_ids.len() {
                    let id = self.cut_ids[k];
                    if id < self.ts2_id0 || b.row[m0 + k] != VarStatus::Basic || self.prot_aging(id) {
                        continue;
                    }
                    let age = self.cut_age[k];
                    if dcg && age > age_g && self.dcut_weak.contains(&id) {
                        remove[m0 + k] = true;
                        cg += 1;
                    } else if dca && age > age_a && self.lp.row_ref(m0 + k).len() as f64 > thr {
                        remove[m0 + k] = true;
                        ca += 1;
                    }
                }
            }
            if ca + cg > 0 {
                self.delete_lp_rows(&remove);
                removed += (ca + cg) as usize;
                self.sstat.dcut_stats[0] += ca;
                self.sstat.dcut_stats[1] += cg;
            }
            if self.dcut_weak.len() > 4 * self.cut_ids.len() + 1000 {
                let live: crate::fixhash::HashSet<u64> = self.cut_ids.iter().copied().collect();
                self.dcut_weak.retain(|id| live.contains(id));
            }
        }
        // `ENOMOTO_MIP_TREESEP2` の d: 木の分離で加えたカットの行が上限を超えたら、年齢の高い (今効いていない) ものから外す
        if self.ts2_has('d') && self.ts2_id0 != u64::MAX {
            self.sync_cut_age();
            let cap = self.ts2_rows_cap();
            let mut tree: Vec<(u32, usize)> = (0..self.cut_ids.len()).filter(|&k| self.cut_ids[k] >= self.ts2_id0 && !self.prot_aging(self.cut_ids[k])).map(|k| (self.cut_age[k], k)).collect();
            // 外すのは基底の (効いていない) 行だけ (上の a と同じ)
            let basic_of: crate::fixhash::HashMap<usize, bool> = { let b = self.lp.basis_ref(); tree.iter().map(|&(_, k)| (k, b.row[self.p.m + k] == VarStatus::Basic)).collect() };
            if tree.len() > cap {
                tree.sort_by(|a, b| b.cmp(a));
                let m0 = self.p.m;
                let mut remove = vec![false; self.lp.num_rows()];
                let mut cnt = 0;
                for &(_, k) in tree.iter().filter(|&&(a, k)| a > 0 && basic_of[&k]).take(tree.len() - cap) {
                    remove[m0 + k] = true;
                    cnt += 1;
                }
                if cnt > 0 {
                    self.delete_lp_rows(&remove);
                    removed += cnt;
                    self.sstat.tsd[5] += cnt as u64;
                }
            }
        }
        let r = tunable!("ENOMOTO_T_MIP_CUT_ROWS_CAP", 0.0, f64);
        if r > 0.0 {
            self.sync_cut_age();
            let cap = ((r * self.p.m as f64) as usize).max(200);
            let ncut = self.cut_age.len();
            if ncut > cap {
                // 年齢の高い順に (ncut - cap) 本外す (年齢 0 = 今効いているものは外さない)
                let mut order: Vec<(u32, usize)> = self.cut_age.iter().enumerate().filter(|&(_, &a)| a > 0).map(|(k, &a)| (a, k)).collect();
                order.sort_by(|a, b| b.cmp(a));
                let m0 = self.p.m;
                let mut remove = vec![false; self.lp.num_rows()];
                let mut cnt = 0;
                for &(_, k) in order.iter().filter(|&&(_, k)| !self.prot_aging(self.cut_ids[k])).take(ncut - cap) {
                    remove[m0 + k] = true;
                    cnt += 1;
                }
                if cnt > 0 {
                    self.delete_lp_rows(&remove);
                    removed += cnt;
                }
            }
        }
        // `ENOMOTO_MIP_HL2_D2` の `r` ([`hl2_d2`]): D2b で足し直した行は、効かなくなって (論理変数が基底) 年齢が
        // `ENOMOTO_T_MIP_D2B_AGE` (既定 5) を超えたらすぐ外す (年齢の上限まで残って LP が膨らむのを防ぐ。待ち行列のノードで効いていれば
        // 外すときにまた取っておくので、そのノードを取り出すときにまた足し直せる)
        if hl2_d2('r') && !self.d2b_readd_ids.is_empty() {
            self.sync_cut_age();
            let a = tunable!("ENOMOTO_T_MIP_D2B_AGE", 5u32, u32);
            let m0 = self.p.m;
            let mut remove = vec![false; self.lp.num_rows()];
            let mut cnt = 0;
            if super::dyncount::on() && !self.params.submip {
                let b = self.lp.basis_ref();
                let has = |lo: u32, hi: u32| self.cut_age.iter().enumerate().any(|(k, &age)| age > lo && age <= hi && b.row[m0 + k] == VarStatus::Basic && self.d2b_readd_ids.contains(&self.cut_ids[k]));
                super::dyncount_cuts::tally(super::dyncount_cuts::D2B_AGE, true, has(a / 2, a), has(a, 2 * a));
            }
            {
                let b = self.lp.basis_ref();
                for (k, &age) in self.cut_age.iter().enumerate() {
                    if age > a && b.row[m0 + k] == VarStatus::Basic && self.d2b_readd_ids.contains(&self.cut_ids[k]) {
                        remove[m0 + k] = true;
                        cnt += 1;
                    }
                }
            }
            if cnt > 0 {
                for k in 0..self.cut_ids.len() {
                    if remove[m0 + k] {
                        self.d2b_readd_ids.remove(&self.cut_ids[k]);
                    }
                }
                self.delete_lp_rows(&remove);
                removed += cnt;
                self.sep.d2b_adapt[6] += cnt as u64;
            }
            if self.d2b_readd_ids.len() > 2 * self.cut_ids.len() + 100 {
                let live: crate::fixhash::HashSet<u64> = self.cut_ids.iter().copied().collect();
                self.d2b_readd_ids.retain(|id| live.contains(id));
            }
        }
        removed
    }

    /// `ENOMOTO_MIP_TREE_SEP` のラウンドで加えたカット (番号が `id0` 以上) を覚える (`ENOMOTO_T_MIP_TREE_SEP_CUT_AGE` > 0、
    /// `ENOMOTO_MIP_TREESEP2`・`ENOMOTO_MIP_TREESEP_DIAG` のときだけ)。以前は加える前の行の数 `r0` から後ろを覚えていたが、
    /// `node_cut_round` は加える前に年齢で行を外すので、外した分だけ前の (根の) カットまで木のカットとして覚えていた
    pub(super) fn mark_tree_sep_cuts(&mut self, id0: u64) {
        if tunable!("ENOMOTO_T_MIP_TREE_SEP_CUT_AGE", 0u32, u32) == 0 && env_str!("ENOMOTO_MIP_TREESEP_DIAG").is_none() && env_str!("ENOMOTO_MIP_TREESEP2").is_none() {
            return;
        }
        self.sync_cut_age();
        for &id in self.cut_ids.iter().rev() {
            if id < id0 {
                break;
            }
            self.ts_cut_ids.insert(id);
        }
    }

    /// 年齢が `limit` を超えたカットを LP から外す。外した数を返す。
    pub(super) fn remove_cuts_older_than(&mut self, limit: u32) -> usize {
        self.sync_cut_age();
        let m0 = self.p.m;
        let old = |k: usize, age: u32| age > limit && !self.prot_aging(self.cut_ids[k]);
        // 外すカットがなければ印の配列を作らない
        if !self.cut_age.iter().enumerate().any(|(k, &age)| old(k, age)) {
            return 0;
        }
        let mut remove = vec![false; self.lp.num_rows()];
        let mut cnt = 0;
        for (k, &age) in self.cut_age.iter().enumerate() {
            if old(k, age) {
                remove[m0 + k] = true;
                cnt += 1;
            }
        }
        self.delete_lp_rows(&remove);
        cnt
    }

    /// 今の LP で効いている (双対値が 0 でない) カットを、|双対値| を重みに足して 1 本の行にまとめて加える
    /// (各カットは `a_i x <= b_i` なので、非負の重みの和 `sum w_i a_i x <= sum w_i b_i` も妥当)。今の LP の双対解は
    /// まとめた行に重み 1 を置いても実行可能なので、元のカットが年齢で外れても今の LP の目的値は保たれる
    /// (子のノードでは個々のカットより弱い)。まとめた行は年齢で外さない。加えたら真。
    pub(super) fn merge_active_cuts(&mut self) -> bool {
        let m0 = self.p.m;
        let n = self.p.n;
        let mr = self.lp.num_rows();
        if mr <= m0 {
            return false;
        }
        let y = self.lp.row_duals();
        let mut wmax = 0.0f64;
        for i in m0..mr {
            let (l, u) = self.lp.row_bounds(i);
            if l == f64::NEG_INFINITY && u.is_finite() {
                wmax = wmax.max(y[i].abs());
            }
        }
        if wmax <= 1e-12 {
            return false;
        }
        let mut dense = vec![0.0f64; n];
        let mut rhs = 0.0f64;
        let mut used = 0usize;
        for i in m0..mr {
            let (l, u) = self.lp.row_bounds(i);
            if l != f64::NEG_INFINITY || !u.is_finite() {
                continue;
            }
            let w = y[i].abs() / wmax;
            if w <= 1e-9 {
                continue;
            }
            used += 1;
            for &(j, a) in self.lp.row_ref(i) {
                dense[j] += w * a;
            }
            rhs += w * u;
        }
        if used < 2 {
            return false;
        }
        let cmax = dense.iter().fold(0.0f64, |m, v| m.max(v.abs()));
        let mut coefs: Vec<(usize, f64)> = Vec::new();
        for (j, &c) in dense.iter().enumerate() {
            if c == 0.0 {
                continue;
            }
            if c.abs() <= 1e-9 * cmax {
                // 小さい係数は大域的な境界で右辺に移す (c x_j >= min(c lo, c up))
                let m = if c > 0.0 { c * self.dom.global_lo[j] } else { c * self.dom.global_up[j] };
                if m.is_finite() {
                    rhs -= m;
                    continue;
                }
            }
            coefs.push((j, c));
        }
        let max_nnz = tunable!("ENOMOTO_T_MIP_MERGE_MAX_NNZ_FRAC", 1.0, f64);
        if coefs.is_empty() || coefs.len() as f64 > max_nnz * n as f64 {
            return false;
        }
        let nnz = coefs.len();
        self.add_cut_rows(&[(coefs, f64::NEG_INFINITY, rhs)]);
        if let Some(&id) = self.cut_ids.last() {
            self.merged_cuts.insert(id);
        }
        let st = self.lp.solve(&SolveLimits { deadline: self.deadline, ..Default::default() });
        if self.params.verbose {
            eprintln!("MIP: merged {used} active cuts into one row ({nnz} nonzeros), LP {st:?} obj {:.10e}", self.lp.objective() + self.p.offset);
        }
        true
    }

    /// 試作 `ENOMOTO_MIP_LPCUT`: LP を解いた後の、新しい行の効きの記録
    fn lpcut_note(&mut self, rows: &[(Vec<(usize, f64)>, f64, f64)], tag: &[bool], first: usize, x: &[f64], gain: f64, round: i64, obj: f64) {
        self.lpcut_rc_union();
        if rows.len() == tag.len() {
            let y = self.lp.row_duals();
            let new: Vec<(bool, f64)> = rows
                .iter()
                .zip(tag)
                .enumerate()
                .map(|(i, ((c, _, r), &l))| (l, y.get(first + i).map_or(0.0, |v| v.abs()) * (c.iter().map(|&(j, a)| a * x[j]).sum::<f64>() - r)))
                .collect();
            for ((c, _, _), &(_, v)) in rows.iter().zip(&new).filter(|(_, t)| t.0) {
                if c.iter().any(|&(j, _)| !self.p.is_int[j] || self.dom.global_up[j] - self.dom.global_lo[j] > 1.5) {
                    self.sep.lpcut.ext[6] += 1.0;
                    if v > 1e-12 {
                        self.sep.lpcut.ext[4] += 1.0;
                        self.sep.lpcut.ext[5] += v;
                    }
                }
            }
            self.sep.lpcut.note_lp(&new, gain);
        }
        let r = self.sep.lpcut.round;
        eprintln!(
            "LPCUT {{\"round\": {round}, \"obj\": {:.10e}, \"rows\": {}, \"offered\": {}, \"chosen\": {}, \"tk_n\": {:.3e}, \"tk_l\": {:.3e}, \"share\": {:.3}}}",
            obj + self.p.offset,
            rows.len(),
            r.2,
            r.3,
            r.0,
            r.1,
            self.sep.lpcut.share.unwrap_or(-1.0)
        );
    }

    /// 試作 `ENOMOTO_MIP_LPCUT`: 被約費用の固定まで済んだ周の成果 (残りのギャップを閉じた割合 + 残りの整数列を固定した割合)。
    /// 打ち切り値がない間は、伸びを目的値の大きさで割る (固定は起きない)
    fn lpcut_outcome(&mut self, z0: f64, z1: f64) {
        let gap = self.prune_limit() - self.p.offset - z0;
        let dg = (z1 - z0).max(0.0) / if gap.is_finite() && gap > 0.0 { gap } else { stall_scale(z1, z0, self.p.offset, false) };
        let nf = self.newly_fixed_ints();
        let k = nf.saturating_sub(self.sep.lpcut.fixed0);
        let left = self.p.nint.saturating_sub(self.root_fixed0 + self.sep.lpcut.fixed0).max(1);
        self.sep.lpcut.note_outcome(dg + k as f64 / left as f64);
    }

    /// 試作 `ENOMOTO_MIP_LPCUT` の `a`: 下界が動く (停滞の判定と同じ相対 1e-4) まで式を足しては解き直す。動いたら真。
    /// 式が出ない・手間を使い切った・動かない周が普通の停滞と同じ数続いたら偽
    fn lpcut_after(&mut self, max_cuts: usize, prev_obj: &mut f64) -> bool {
        let mut flat = 0usize;
        while flat < tunable!("ENOMOTO_T_MIP_CUT_STALL", 10usize, usize) && !self.time_up() {
            self.remove_inactive_cuts();
            let x = self.lp.col_values();
            self.sep.lpcut.round = (0.0, 0.0, 0, 0);
            let c: Vec<Candidate> = self
                .lpcut_cands(&x)
                .into_iter()
                .map(|(c, r, eff)| Candidate { coefs: c.into(), rhs: r, efficacy: eff, forced: false, src: sepprof::SRC_POOL, sub: super::lpcut::SUB, kind: 0 })
                .collect();
            let ch = select_cuts(c, max_cuts, self.p);
            if ch.is_empty() {
                return false;
            }
            self.sep.lpcut.round.3 = ch.len();
            let rows: Vec<(Vec<(usize, f64)>, f64, f64)> = ch.into_iter().map(|c| (c.coefs.to_vec(), f64::NEG_INFINITY, c.rhs)).collect();
            for (c, _, r) in &rows {
                self.add_to_pool(c, *r);
            }
            let (m0, save) = (self.lp.num_rows(), self.lp.save_state());
            self.add_cut_rows(&rows);
            if self.lp.solve(&SolveLimits { deadline: self.deadline, ..Default::default() }) != LpStatus::Optimal {
                let mut rm = vec![false; self.lp.num_rows()];
                rm[m0..].fill(true);
                self.delete_lp_rows(&rm);
                self.lp.restore_state(&save);
                self.lp.solve(&SolveLimits { deadline: self.deadline, ..Default::default() });
                return false;
            }
            let obj = self.lp.objective();
            self.lpcut_note(&rows, &vec![true; rows.len()], m0, &x, obj - *prev_obj, -1, obj);
            self.root_cut_lb = self.root_cut_lb.max(obj + self.p.offset);
            self.note_root_proven(obj + self.p.offset);
            // 普通の周と同じく、この LP の被約費用で固定・伝播・解き直し ([`Self::objprobe_round`] の `p`・`c`。乱択丸めは周の数の門で回らない)
            self.objprobe_round(usize::MAX);
            if self.root_gap_closed() {
                return true;
            }
            let obj = self.lp.objective();
            let up = (obj - *prev_obj) / stall_scale(obj, *prev_obj, self.p.offset, false) > 1e-4;
            // 動かない周は、普通の停滞と同じく 2 回分に数える
            flat += 2;
            if up {
                *prev_obj = obj;
                return true;
            }
        }
        false
    }


    /// LP の行のうち、元の行より後ろ (カット) で論理変数が基底にあるものを外す。
    pub(super) fn remove_inactive_cuts(&mut self) {
        if let Some(remove) = self.inactive_cut_mask() {
            self.delete_lp_rows(&remove);
        }
    }

    /// [`Self::remove_inactive_cuts`] で外す行の印 (外す行がなければ `None`)。
    fn inactive_cut_mask(&mut self) -> Option<Vec<bool>> {
        let m0 = self.p.m;
        let mr = self.lp.num_rows();
        if mr <= m0 {
            return None;
        }
        self.sync_cut_age();
        let b = self.lp.basis_ref();
        let act = self.lp.row_activities_ref();
        let mut remove = vec![false; mr];
        let mut any = false;
        // `ENOMOTO_MIP_HL2_D2` の `p`・`a`: 守った (外さなかった) 効いていないカット (年齢, 行)
        let mut kept: Vec<(u32, usize)> = Vec::new();
        for i in m0..mr {
            if b.row[i] == VarStatus::Basic {
                let (_, up) = self.lp.row_bounds(i);
                // 試作 `ENOMOTO_MIP_HL2_PROTECT_INACTIVE` (既定では使わない、analysis/highsloss2_20261113.md の D2): 待ち行列のノードの
                // 保存した基底で効いているカット (`ENOMOTO_MIP_PROTECT_QUEUE_CUTS` で付ける保護) はここでも外さない。外すと取り出したときに
                // 基底の数が合わず、木の中の分離では直前のノードの基底から解き直す (neos-3627168-kasai で 1 本約 390 反復)
                let prot = (hl2_d2('p') || hl2_d2('a')) && self.queue.is_protected(self.cut_ids[i - m0]);
                if act[i] < up - 1e-6 * (1.0 + up.abs()) && !self.merged_cuts.contains(&self.cut_ids[i - m0]) {
                    if prot {
                        kept.push((self.cut_age[i - m0], i));
                    } else {
                        remove[i] = true;
                        any = true;
                    }
                }
            }
        }
        // D2a: 年齢の上限と本数の上限 (年齢の若い順に残す) を超えた分は外す
        if hl2_d2('a') && !hl2_d2('p') && !kept.is_empty() {
            let amax = tunable!("ENOMOTO_T_MIP_HL2_PROT_AGE", 30u32, u32);
            let cap = ((tunable!("ENOMOTO_T_MIP_HL2_PROT_ROWS", 0.5, f64) * m0 as f64) as usize).max(50);
            kept.sort_unstable();
            for (r, &(age, i)) in kept.iter().enumerate() {
                if age > amax || r >= cap {
                    remove[i] = true;
                    any = true;
                    self.sstat.d2_stats[1] += 1;
                } else {
                    self.sstat.d2_stats[0] += 1;
                }
            }
        } else {
            self.sstat.d2_stats[0] += kept.len() as u64;
        }
        any.then_some(remove)
    }

    /// 試作 `ENOMOTO_MIP_CAPAGG` (既定では使わない、analysis/formgen_20270102 の G2): 行をつないで足し、残った連続列を「整数の列を含む行」
    /// (可変上限の行。整数の列も連続の列も何本でもよい) で**一度に全部**押さえてから、カットを作る。
    /// [`Self::path_aggregation_highs`] では、押さえる行 1 本ごとに 1 段を使うので、流れの行 1 本と容量の行 5 本で段の上限 (6) に着く
    /// (50v-10 では 1 点のつり合いに流れが 7〜20 本あり、流れの数だけ容量の行が要る)。また変数上下限の表は整数 1 列の行しか持たない。
    /// - 押さえ: 集約 R (`R ≤ 0` の向き) の連続列 j の係数が負なら上から、正なら下から押さえる行を 1 本選ぶ (表は始めに 1 度だけ作る)。
    ///   同じ行で押さえる列はまとめて、倍率は |c_j / a_j| の最大。押さえた後に残る損 (係数 × 境界からの距離の和) が前より増えるなら使わない。
    ///   足すのは行の余りの列を入れた等式なので、どの倍率でも正しい
    /// - 足す行: 押さえても損が残る列のうち一番大きいものを、逆の向きの行で消す。段の上限は置かず、一番良いカットが出た段の 2 倍 + 3 段まで
    ///   伸びがなければ止める
    /// - 止め方: カットの出ない始点が続いた手間が、根の LP の手間を越えたら止める
    fn cap_aggregation<F>(&mut self, vars: &CutVars, lp_rows: &[Vec<(usize, f64)>], cands: &mut Vec<Candidate>, push: &mut F)
    where
        F: FnMut(Option<RawCut>, &mut Vec<Candidate>, &Solver<L>),
    {
        let (n, m) = (self.p.n, lp_rows.len());
        let (mut rtype, mut cont, mut col_rows, subst) = pathh_row_types(vars, lp_rows, n);
        // 足す行・押さえる行は元の行だけ (札 `c` ならカットの行も使う)
        if !capagg('c') {
            rtype[self.p.m.min(m)..].fill(0);
        }
        // 押さえる列 = 固定でなく 0-1 でもない列の全部。(暗に) 整数の列も入れる (足すのは行の等式なので、列の種類に依らず正しい)。
        // LP 解で境界に乗っている列も入れる: 使っていない枝の流れ f = 0 を連続の項のまま残すと、`f ≤ Σ u x` で押さえたときより弱いカットになる
        // (nexp-150-20-8-5 の 1 回目の下界は、残すと 18 → 20。全部押さえる Python の試しでは 18 → 181)
        let (mut dist, mut added) = (vec![0.0f64; n], vec![false; n]);
        for j in 0..n {
            let w = vars.up[j] - vars.lo[j];
            if cont[j] {
                dist[j] = pathh_bound_dist(vars, j);
            } else if w > 0.0 && !(vars.is_int[j] && w < 1.5) {
                cont[j] = true;
                dist[j] = if vars.is_int[j] { (vars.x[j] - vars.lo[j]).min(vars.up[j] - vars.x[j]).max(0.0) } else { 0.0 };
                col_rows[j].clear();
            } else {
                continue;
            }
            if col_rows[j].is_empty() {
                added[j] = true;
            }
        }
        for (i, r) in lp_rows.iter().enumerate() {
            r.iter().filter(|t| added[t.0]).for_each(|&(j, a)| col_rows[j].push((i, a)));
        }
        let slack: Vec<f64> = (0..m).map(|i| (vars.x[n + i] - vars.lo[n + i]).min(vars.up[n + i] - vars.x[n + i]).max(0.0)).collect();
        let free_int = |j: usize| vars.is_int[j] && vars.lo[j] < vars.up[j];
        // 行 i の中の係数 a の列を、上から (up) / 下から押さえられるか
        let holds = |i: usize, a: f64, up: bool| match rtype[i] {
            0 => false,
            2 => true,
            t => ((t > 0) == (a > 0.0)) == up,
        };
        // 列ごとの押さえる行 [下から, 上から]: (行, 係数)。1 単位あたりの損が最小のもの
        let mut cap: Vec<[Option<(usize, f64)>; 2]> = vec![[None; 2]; n];
        let has_int: Vec<bool> = lp_rows.iter().enumerate().map(|(i, r)| rtype[i] != 0 && r.iter().any(|&(j, _)| free_int(j))).collect();
        let loss: Vec<f64> = (0..m).map(|i| if has_int[i] { slack[i] + lp_rows[i].iter().map(|&(j, a)| a.abs() * dist[j]).sum::<f64>() } else { 0.0 }).collect();
        crate::ticks::add(crate::ticks::SEP, lp_rows.iter().map(|r| r.len() as u64).sum::<u64>() * 2);
        for j in 0..n {
            for up in [false, true] {
                let mut best = f64::INFINITY;
                for &(i, a) in col_rows[j].iter().filter(|&&(i, a)| has_int[i] && a.abs() > 1e-9 && holds(i, a, up)) {
                    let c = loss[i] / a.abs() - dist[j];
                    if c < best - 1e-9 {
                        best = c;
                        cap[j][up as usize] = Some((i, a));
                    }
                }
            }
        }
        if !cap.iter().any(|c| c[0].is_some() || c[1].is_some()) {
            return;
        }
        struct Agg {
            v: Vec<f64>,
            t: Vec<usize>,
            on: Vec<bool>,
        }
        impl Agg {
            fn clear(&mut self) {
                for &k in &self.t {
                    self.v[k] = 0.0;
                    self.on[k] = false;
                }
                self.t.clear();
            }
            fn add(&mut self, k: usize, a: f64) {
                if !self.on[k] {
                    self.on[k] = true;
                    self.t.push(k);
                }
                self.v[k] += a;
            }
            fn row(&mut self, n: usize, i: usize, w: f64, r: &[(usize, f64)]) {
                r.iter().for_each(|&(j, a)| self.add(j, w * a));
                self.add(n + i, -w);
                crate::ticks::add(crate::ticks::SEP, r.len() as u64);
            }
        }
        let new = || Agg { v: vec![0.0; n + m], t: Vec::new(), on: vec![false; n + m] };
        let (mut g, mut h) = (new(), new());
        let (root, mut idle0) = (self.root_lp_ticks, crate::ticks::total());
        let log = env_str!("ENOMOTO_MIP_CAPAGG_LOG").is_some();
        // 札 `x`: 照合の負の対照 (右辺をわざと締めて誤ったカットにする)
        let bad = capagg('x');
        let (tk0, c0, mut st) = (idle0, cands.len(), [0usize; 5]);
        let mut by: Vec<(usize, f64)> = Vec::new();
        let mut use_w: std::collections::BTreeMap<usize, f64> = Default::default();
        // 押さえる対象でない (0-1 の) 自由な列を含む行か
        let has_bin: Vec<bool> = lp_rows.iter().map(|r| r.iter().any(|&(j, _)| !cont[j] && vars.lo[j] < vars.up[j])).collect();
        // 始点: 連続列の損の大きい行から (押さえる行がない行は外す)
        // 前の回に当たった割合の高いもの、0-1 の列のない行 (流れのつり合い)、余りの小さいものの順
        let mut hits = std::mem::take(&mut self.sep.cap_hits);
        hits.resize(m, (0, 0));
        let mut order: Vec<(f64, bool, f64, usize)> = (0..m)
            .filter(|&i| rtype[i] != 0 && lp_rows[i].iter().any(|&(j, _)| cont[j] && (cap[j][0].is_some() || cap[j][1].is_some())))
            .map(|i| {
                let nr = lp_rows[i].iter().map(|t| t.1 * t.1).sum::<f64>().sqrt().max(1e-9);
                (-(hits[i].0 as f64 + 1.0) / (hits[i].1 as f64 + 2.0), has_bin[i], slack[i] / nr, i)
            })
            .collect();
        order.sort_by(|a, b| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1)).then(a.2.total_cmp(&b.2)).then(a.3.cmp(&b.3)));
        for (si, &(_, _, _, start)) in order.iter().enumerate() {
            // 札 `m`: 当たりが続いていても、1 回の手間は直前の LP の手間 (根の LP の手間より小さければそちら) まで
            let now = crate::ticks::total();
            if si % 16 == 0 && self.time_up() || now - idle0 > root || capagg('m') && now - tk0 > root.max(self.sep.cap_lp) {
                st[3] = order.len() - si;
                break;
            }
            for sg in [1.0, -1.0] {
                if rtype[start] != 2 && (rtype[start] > 0) != (sg > 0.0) {
                    continue;
                }
                st[0] += 1;
                let n0 = cands.len();
                // 2 つ目の道: 今押さえに使う行だけで押さえられる行を、押さえの倍率を増やさない範囲でまとめて足す (品種をまたぐ切り口。
                // 左辺は増えず右辺だけが締まる)。足せる行がなければ 1 つ目の道と同じなのでやめる
                for bulk in [false, true] {
                g.clear();
                g.row(n, start, sg, &lp_rows[start]);
                let (mut path, mut seed) = (vec![start], 1usize);
                let (mut best, mut nb) = (0.0f64, 1usize);
                loop {
                    // 連続列がそれ 1 つの等式は代入する
                    let sub: Vec<(usize, usize, f64)> = g.t.iter().filter(|&&j| j < n && cont[j] && g.v[j].abs() > 1e-9).filter_map(|&j| subst[j].map(|(i, a)| (j, i, a))).collect();
                    for (j, i, a) in sub {
                        let w = -g.v[j] / a;
                        g.row(n, i, w, &lp_rows[i]);
                        g.v[j] = 0.0;
                    }
                    // 押さえる: 行ごとに倍率の最大
                    for rep in 0..3 {
                        by.clear();
                        for &j in g.t.iter().filter(|&&j| j < n && cont[j] && g.v[j].abs() > 1e-9) {
                            if let Some((i, a)) = cap[j][(g.v[j] < 0.0) as usize].filter(|t| !path.contains(&t.0)) {
                                by.push((i, -g.v[j] / a));
                            }
                        }
                        by.sort_by(|a, b| a.0.cmp(&b.0).then(b.1.abs().total_cmp(&a.1.abs())));
                        if !bulk || rep == 2 {
                            break;
                        }
                        use_w.clear();
                        by.iter().for_each(|&(i, w)| {
                            use_w.entry(i).or_insert(w);
                        });
                        let mut rs: Vec<usize> = use_w.keys().flat_map(|&i| lp_rows[i].iter().filter(|t| cont[t.0]).flat_map(|t| col_rows[t.0].iter().map(|r| r.0))).filter(|&r| rtype[r] != 0 && !has_bin[r]).collect();
                        crate::ticks::add(crate::ticks::SEP, rs.len() as u64);
                        rs.sort_unstable();
                        rs.dedup();
                        let n1 = path.len();
                        for r in rs {
                            if path.contains(&r) || use_w.contains_key(&r) {
                                continue;
                            }
                            crate::ticks::add(crate::ticks::SEP, lp_rows[r].len() as u64);
                            for s in [1.0f64, -1.0] {
                                if rtype[r] != 2 && (rtype[r] > 0) != (s > 0.0) {
                                    continue;
                                }
                                // s × 行 (≤ の向き): 負の係数の列はどれも今の押さえの中、ほかは下限で捨てられる。下限を入れた余り gain > 0 の分だけ右辺が締まる
                                let side = if s > 0.0 { vars.up[n + r] } else { -vars.lo[n + r] };
                                let (mut sc, mut gain) = (f64::INFINITY, -side);
                                let ok = side.is_finite()
                                    && lp_rows[r].iter().all(|&(j, a)| {
                                        let a = s * a;
                                        gain += a * vars.lo[j];
                                        if vars.lo[j] == vars.up[j] {
                                            return true;
                                        }
                                        if !vars.lo[j].is_finite() || g.v[j].abs() > 1e-9 {
                                            return false;
                                        }
                                        if a < 0.0 {
                                            let Some((i, c)) = cap[j][1] else { return false };
                                            let Some(&w) = use_w.get(&i).filter(|&&w| w * c > 0.0) else { return false };
                                            sc = sc.min(w * c / -a);
                                        }
                                        true
                                    });
                                if ok && sc.is_finite() && sc > 1e-7 && gain > 1e-9 * side.abs().max(1.0) {
                                    g.row(n, r, sc * s, &lp_rows[r]);
                                    path.push(r);
                                    break;
                                }
                            }
                        }
                        if path.len() == n1 {
                            break;
                        }
                        st[4] += path.len() - n1;
                    }
                    if bulk && path.len() == seed && seed == 1 {
                        break;
                    }
                    h.clear();
                    for &k in &g.t {
                        h.add(k, g.v[k]);
                    }
                    let mut last = usize::MAX;
                    for &(i, w) in &by {
                        if i == last {
                            continue;
                        }
                        last = i;
                        let (mut a0, mut a1) = (0.0, w.abs() * slack[i]);
                        for &(j, a) in lp_rows[i].iter().filter(|t| cont[t.0]) {
                            a0 += h.v[j].abs() * dist[j];
                            a1 += (h.v[j] + w * a).abs() * dist[j];
                        }
                        if a1 <= a0 + 1e-9 {
                            h.row(n, i, w, &lp_rows[i]);
                        }
                    }
                    let base = base_terms(&h.t, &h.v, n, f64::INFINITY, vars, |q| h.t.iter().filter(|&&k| k >= n && h.v[k] != 0.0).for_each(|&k| add_col_mag(q, h.v[k], &lp_rows[k - n])));
                    let c1 = cands.len();
                    for mut r in generate_cuts(vars, &base, 0.0, use_flow_cover(), false).into_iter().chain(super::cuts::trunc_cut(vars, &base, 0.0)) {
                        r.rhs -= if bad { 0.2 * r.rhs.abs().max(1.0) } else { 0.0 };
                        push(Some(r), cands, self);
                    }
                    st[1] += 1;
                    let e = cands[c1..].iter().map(|c| c.efficacy).fold(0.0, f64::max);
                    if e > best * 1.001 {
                        (best, nb) = (e, seed);
                    }
                    if seed > 2 * nb + 3 {
                        break;
                    }
                    // 損の一番大きい列を消す行 (余りの小さいもの、短いもの)
                    let mut ls: Vec<(f64, usize)> = h.t.iter().filter(|&&j| j < n && cont[j] && subst[j].is_none() && h.v[j].abs() > 1e-9 && g.v[j].abs() > 1e-9).map(|&j| (h.v[j].abs() * dist[j], j)).filter(|t| t.0 > 1e-7).collect();
                    ls.sort_by(|a, b| b.0.total_cmp(&a.0).then(a.1.cmp(&b.1)));
                    let mut pick: Option<(f64, usize, usize, f64)> = None;
                    for &(_, j) in &ls {
                        for &(i, a) in col_rows[j].iter().filter(|t| !path.contains(&t.0) && holds(t.0, t.1, g.v[j] < 0.0)) {
                            let w = -g.v[j] / a;
                            let c = (slack[i] * w.abs(), lp_rows[i].len(), i, w);
                            if (PATHH_FEASTOL..=1.0 / PATHH_FEASTOL).contains(&w.abs()) && pick.is_none_or(|p| (c.0, c.1, c.2) < (p.0, p.1, p.2)) {
                                pick = Some(c);
                            }
                        }
                        if pick.is_some() {
                            break;
                        }
                    }
                    let Some((_, _, i, w)) = pick else { break };
                    g.row(n, i, w, &lp_rows[i]);
                    path.push(i);
                    seed += 1;
                }
                }
                hits[start].1 += 1;
                if cands.len() > n0 {
                    hits[start].0 += 1;
                    keep_best(cands, n0, self.p, self.cost_norm_k());
                    st[2] += 1;
                    idle0 = crate::ticks::total();
                }
            }
        }
        self.sep.cap_hits = hits;
        if log {
            eprintln!("CAPAGG: rows {m} starts {} steps {} hit {} unseen {} bulk {} cuts {} ticks {:.3e} root {root:.3e}", st[0], st[1], st[2], st[3], st[4], cands.len() - c0, crate::ticks::total() - tk0);
        }
    }

    /// HiGHS の `HighsPathSeparator` (path mixing cut を除く) の移植。
    /// - 行の型: 等式 / LP で効いている側 (`<=` か `>=`) / 効いていない (使わない)
    /// - 連続変数 (境界から離れているもの) ごとに、係数の符号で「入る」行と「出る」行に分ける (`<=` の行で負なら入る、
    ///   `>=` の行で正なら入る、等式は両方)。集約に残った連続変数を消すときは、係数が負なら入る行、正なら出る行から選ぶ
    /// - 連続変数がそれ 1 つだけの等式は代入用にとっておき、始点・相手には使わない
    /// - 効いている行それぞれを始点に、最大 6 段。各段で集約行とその符号を反転したものから CMIR / flow cover を作り、
    ///   カットが出たら伸ばさない
    fn path_aggregation_highs<F>(&mut self, vars: &CutVars, lp_rows: &[Vec<(usize, f64)>], cands: &mut Vec<Candidate>, push: &mut F)
    where
        F: FnMut(Option<RawCut>, &mut Vec<Candidate>, &Solver<L>),
    {
        // 試作 `ENOMOTO_MIP_PATHTIGHT=2` ([`pathtight`]): 締まった行だけで (HiGHS と同じ形、`PATHDIAG_VAR` の 5 と同じ) 全部の出発を回し、カットが 1 本も
        // 出なかったときだけ、下の続きですき間のある行も使って回し直す
        if env_str!("ENOMOTO_MIP_PATHTIGHT") == Some("2") && pathh_slack() && PATHDIAG_VAR.with(|c| c.get()) == 0 {
            let n0 = cands.len();
            PATHDIAG_VAR.with(|c| c.set(5));
            self.path_aggregation_highs(vars, lp_rows, cands, push);
            PATHDIAG_VAR.with(|c| c.set(0));
            if cands.len() > n0 {
                return;
            }
        }
        // 試作 `ENOMOTO_MIP_SCIPAGG` ([`scipagg_on`]、既定では使わない): SCIP の sepa_aggregation の止め方にする (段の上限 6 を外す ほか、下の各所)
        let scipagg = scipagg_on();
        let max_path_len: usize = if scipagg { usize::MAX } else { super::dyncount_cuts::val(super::dyncount_cuts::PATH_LEN, tunable!("ENOMOTO_T_MIP_PATH_AGG_MAX_LEN", 6usize, usize)).max(1) };
        let n = self.p.n;
        let m = lp_rows.len();
        let feastol = PATHH_FEASTOL;
        // 列ごとに 1 度だけ計る ([`Solver::path_aggregation`] と同じ)
        let bdist: Vec<f64> = (0..n).map(|j| if vars.is_int[j] { 0.0 } else { pathh_bound_dist(vars, j) }).collect();
        let bound_dist = |j: usize| -> f64 { bdist[j] };
        let (rtype, cont, col_rows, subst) = pathh_row_types(vars, lp_rows, n);
        // 試作 `ENOMOTO_MIP_AGGRSEL` (既定では使わない。analysis/aggrsel_20261121): 消す連続変数の相手の行を、乱数の位置から最初に
        // 使えるものでなく、SCIP の sepa_aggregation.c の行の点数 (|双対値| × 分数の活動量 / 行のノルム) が最も高いものにする。
        // 分数の活動量 = Σ |a_ij| × min(f_j, 1 − f_j) (整数列)、連続列は効いている変数上界・下界の相手の整数列の分数 × 係数 (SCIP と同じ)。
        // SCIP の点数の密度・すき間の小さな項 (densityscore 1e-4・slackscore 1e-3) は入れない (新しい閾値を置かない)。同点は行の番号の小さい方
        // `ENOMOTO_MIP_SCIPAGG` でも同じ点数を使い、SCIP の点数の密度の項 (densityscore 1e-4 × (1 − 行の非零 / 列の数)) と
        // すき間の項 (slackscore 1e-3 × max(1 − 正規化したすき間, 0)) も足す (SCIP の重みのまま。双対の項は SCIP と同じく 1e-6 を下限にする)
        let rscore: Option<Vec<f64>> = (aggrsel() || scipagg).then(|| {
            let duals = self.lp.row_duals();
            let fa_nr = row_frac_activity(vars, lp_rows, n);
            (0..m)
                .map(|i| {
                    let (fa, nr) = fa_nr[i];
                    let base = duals.get(i).map_or(0.0, |d| d.abs()) * fa / nr.sqrt().max(0.1);
                    if !scipagg {
                        return base;
                    }
                    let (l, u, r) = (vars.lo[n + i], vars.up[n + i], vars.x[n + i]);
                    let slack = (if l.is_finite() { r - l } else { f64::INFINITY }).min(if u.is_finite() { u - r } else { f64::INFINITY }).max(0.0) / nr.sqrt().max(1e-9);
                    base.max(1e-6) + 1e-4 * (1.0 - lp_rows[i].len() as f64 / n.max(1) as f64) + 1e-3 * (1.0 - slack).max(0.0)
                })
                .collect()
        });
        // 連続変数ごとの入る行・出る行
        let mut in_arcs: Vec<Vec<(usize, f64)>> = vec![Vec::new(); n];
        let mut out_arcs: Vec<Vec<(usize, f64)>> = vec![Vec::new(); n];
        for j in 0..n {
            if !cont[j] || subst[j].is_some() {
                continue;
            }
            for &(i, a) in &col_rows[j] {
                match rtype[i] {
                    0 => {}
                    1 => {
                        if a < 0.0 { in_arcs[j].push((i, a)) } else { out_arcs[j].push((i, a)) }
                    }
                    -1 => {
                        if a > 0.0 { in_arcs[j].push((i, a)) } else { out_arcs[j].push((i, a)) }
                    }
                    _ => {
                        in_arcs[j].push((i, a));
                        out_arcs[j].push((i, a));
                    }
                }
            }
        }
        let mut agg = vec![0.0f64; n + m];
        let mut touched: Vec<usize> = Vec::new();
        let mut in_t = vec![false; n + m];
        let add_row = |i: usize, w: f64, agg: &mut Vec<f64>, touched: &mut Vec<usize>, in_t: &mut Vec<bool>| {
            for &(j, a) in &lp_rows[i] {
                if !in_t[j] {
                    in_t[j] = true;
                    touched.push(j);
                }
                agg[j] += w * a;
            }
            let k = n + i;
            if !in_t[k] {
                in_t[k] = true;
                touched.push(k);
            }
            agg[k] -= w;
        };
        // 診断 `ENOMOTO_MIP_GAP4_PATHDIAG` (既定では出さない): [始点, 試した向き, 生成の試み, 成功, 消す連続変数なしで止まる, 相手の行なしで止まる, 段の上限]
        // [7] = 消す連続変数なしで止まった回のうち、集約行に境界から離れた連続変数がそもそもない回 (残りは相手の行がなくて外した)。
        // [8] = 境界から離れた連続変数の数、[9] = 連続変数の数 (analysis/aggrsel_20261121)
        let pdiag = env_str!("ENOMOTO_MIP_GAP4_PATHDIAG").is_some();
        let mut pd = [0u64; 10];
        // [生のカット (generate_cuts が返した数), 仕上げを通った数]
        let mut pd_gen = [0u64; 2];
        pd[8] = cont.iter().filter(|&&c| c).count() as u64;
        pd[9] = (0..n).filter(|&j| !vars.is_int[j]).count() as u64;
        let submip = self.params.submip;
        let nfrac = (0..n).filter(|&j| vars.is_int[j] && (vars.x[j] - vars.x[j].round()).abs() > 1e-6).count();
        // ノードの深さ、局所で固定された整数列の割合 (大域で固定でない整数列のうち)
        let depth = PATHDIAG_DEPTH.with(|c| c.get());
        let (nfree, nfix) = if pdiag {
            (0..n).filter(|&j| self.p.is_int[j] && self.dom.global_lo[j] < self.dom.global_up[j]).fold((0usize, 0usize), |(a, b), j| (a + 1, b + usize::from(self.dom.lo[j] >= self.dom.up[j])))
        } else {
            (0, 0)
        };
        let fixfrac = if nfree > 0 { nfix as f64 / nfree as f64 } else { 0.0 };
        let node_no = self.nodes;
        // 行の活動量 (n + i の値) と Σ a·x の食い違いの最大と、1e-6 を超える行の数
        let (act_err, act_bad) = if pdiag {
            lp_rows.iter().enumerate().fold((0.0f64, 0usize), |(mx, nb), (i, r)| {
                let a: f64 = r.iter().map(|&(j, c)| c * vars.x[j]).sum();
                let e = (a - vars.x[n + i]).abs() / (1.0 + a.abs());
                (mx.max(e), nb + usize::from(e > 1e-6))
            })
        } else {
            (0.0, 0)
        };
        let pd_out = |pd: &[u64; 10], pg: &[u64; 2], m: usize| {
            eprintln!(
                "GAP4 PATHDIAG: light {} submip {} var {} node {} depth {} fixfrac {:.3} frac {} act_err {:.3e} act_bad {} rows {m} starts {} orientations {} attempts {} success {} stop_nocol {} stop_norow {} stop_len {} nocol_nocont {} cont_off_bound {} of {} raw {} finished {}",
                u8::from(PATHDIAG_LIGHT.with(|c| c.get())), u8::from(submip), PATHDIAG_VAR.with(|c| c.get()), node_no, depth, fixfrac, nfrac, act_err, act_bad, pd[0], pd[1], pd[2], pd[3], pd[4], pd[5], pd[6], pd[7], pd[8], pd[9], pg[0], pg[1]
            );
        };
        // `ENOMOTO_MIP_SCIPAGG`: 始点の行を点数の高い順に試す (SCIP と同じ。同点は行の番号の小さい方)
        let order: Vec<usize> = match (scipagg, rscore.as_ref()) {
            (true, Some(rs)) => {
                let mut o: Vec<usize> = (0..m).collect();
                o.sort_by(|&a, &b| rs[b].total_cmp(&rs[a]).then(a.cmp(&b)));
                o
            }
            _ => (0..m).collect(),
        };
        // 試作 `ENOMOTO_MIP_PATHMIX` (既定は切、[`super::cuts::path_mixing`]): 経路の混合カットも作る。数えは [試した経路, 破られた不等式, 仕上げを通った数]
        let pathmix = env_str!("ENOMOTO_MIP_PATHMIX").is_some_and(|v| v != "0");
        let mut pmix = [0u64; 3];
        let ptight = pathtight();
        let mut memo = if pathmix || pdiag || super::lassoagg::log_on() { None } else { self.genmemo_begin(vars, m) };
        for (si, &start) in order.iter().enumerate() {
            if si % 64 == 0 && self.time_up() {
                self.sep.tls.genmemo = memo;
                if pdiag {
                    pd_out(&pd, &pd_gen, m);
                }
                return;
            }
            let scales: [f64; 2] = match rtype[start] {
                0 => continue,
                1 | 2 => [1.0, -1.0],
                _ => [-1.0, 1.0],
            };
            pd[0] += 1;
            for &scale in &scales {
                pd[1] += 1;
                for &k in &touched {
                    agg[k] = 0.0;
                    in_t[k] = false;
                }
                touched.clear();
                add_row(start, scale, &mut agg, &mut touched, &mut in_t);
                let mut path: Vec<usize> = vec![start];
                // `ENOMOTO_MIP_PATHMIX`: 段ごとの集約行 (符号を反転したもの)。経路の混合カットに使う
                let mut agg_path: Vec<Vec<(usize, f64)>> = Vec::new();
                let mut try_neg = false;
                let mut success = false;
                let mut guard = 0;
                while path.len() < max_path_len {
                    guard += 1;
                    super::dyncount_cuts::mark(super::dyncount_cuts::PATH_LEN, path.len() >= 3, path.len() + 1 >= max_path_len);
                    // `ENOMOTO_MIP_SCIPAGG`: 行は 1 本 1 度しか足さないので、段は行の数で止まる (代入の分を足した安全網)
                    if guard > if scipagg { m + 50 } else { 50 } {
                        break;
                    }
                    let in_path = |r: usize, path: &Vec<usize>| path.contains(&r);
                    // 代入できる連続変数があれば先に代入して数え直す
                    let mut substituted = false;
                    let snapshot: Vec<(usize, f64)> = touched.iter().filter(|&&k| k < n && agg[k].abs() > 1e-9).map(|&k| (k, agg[k])).collect();
                    for &(j, v) in &snapshot {
                        if !cont[j] {
                            continue;
                        }
                        if let Some((r, a)) = subst[j] {
                            add_row(r, -v / a, &mut agg, &mut touched, &mut in_t);
                            agg[j] = 0.0;
                            substituted = true;
                        }
                    }
                    if substituted {
                        continue;
                    }
                    let plen = path.len();
                    let mut skip_col = |j: usize, arcs: &Vec<Vec<(usize, f64)>>, other: &Vec<Vec<(usize, f64)>>, try_neg: &mut bool, path: &Vec<usize>| -> bool {
                        if plen == 1 && !*try_neg {
                            if arcs[j].len() <= plen {
                                if arcs[j].iter().any(|&(r, _)| r != start) {
                                    *try_neg = true;
                                }
                            } else {
                                *try_neg = true;
                            }
                        }
                        if other[j].is_empty() {
                            return true;
                        }
                        if other[j].len() <= plen {
                            return other[j].iter().all(|&(r, _)| in_path(r, path));
                        }
                        false
                    };
                    let mut best_out: Option<(usize, f64, f64)> = None;
                    let mut best_in: Option<(usize, f64, f64)> = None;
                    for &(j, v) in &snapshot {
                        if !cont[j] {
                            continue;
                        }
                        let d = bound_dist(j);
                        if v < 0.0 {
                            if skip_col(j, &out_arcs, &in_arcs, &mut try_neg, &path) {
                                continue;
                            }
                            if best_out.is_none_or(|(_, _, bd)| d > bd) {
                                best_out = Some((j, v, d));
                            }
                        } else {
                            if skip_col(j, &in_arcs, &out_arcs, &mut try_neg, &path) {
                                continue;
                            }
                            if best_in.is_none_or(|(_, _, bd)| d > bd) {
                                best_in = Some((j, v, d));
                            }
                        }
                    }
                    // カットを作る (集約行と、その符号を反転したもの)
                    let n_before = cands.len();
                    // `ENOMOTO_MIP_GENMEMO` ([`super::genmemo`]): 始点の行 1 本だけの集約行 (代入もまだ) で、前に見てから何も変わっていず
                    // カットが出ないと分かっていれば、手間だけ足す
                    let one = path.len() == 1 && guard == 1;
                    let mut base: Vec<(usize, f64)> = Vec::new();
                    let known = memo.as_mut().filter(|_| one).and_then(|mm| mm.known(start, &lp_rows[start], n + start));
                    if let (Some(t), false) = (known, super::genmemo::check()) {
                        crate::ticks::add(crate::ticks::SEP, t);
                    } else {
                        let mut nraw = 0usize;
                        let gt0 = (one && memo.is_some()).then(crate::ticks::raw_parts);
                        base = base_terms(&touched, &agg, n, f64::INFINITY, vars, |g| touched.iter().filter(|&&k| k >= n && agg[k] != 0.0).for_each(|&k| add_col_mag(g, agg[k], &lp_rows[k - n])));
                        if super::lassoagg::log_on() {
                            super::lassoagg::note(0, base.iter().filter(|&&(k, _)| k < n && !vars.is_int[k] && bound_dist(k) > 0.0).count(), path.len());
                        }
                        let neg: Vec<(usize, f64)> = base.iter().map(|&(k, a)| (k, -a)).collect();
                        if pathmix && (!agg_path.is_empty() || best_out.is_some() || best_in.is_some()) {
                            agg_path.push(neg.clone());
                        }
                        if gen_old() {
                            push(cmir(vars, &base, 0.0), cands, self);
                            if use_lifted_cover() {
                                push(lifted_cover(vars, &base, 0.0), cands, self);
                            }
                            if use_flow_cover() {
                                push(lifted_flow_cover(vars, &base, 0.0), cands, self);
                            }
                            push(cmir(vars, &neg, 0.0), cands, self);
                            if use_lifted_cover() {
                                push(lifted_cover(vars, &neg, 0.0), cands, self);
                            }
                            if use_flow_cover() {
                                push(lifted_flow_cover(vars, &neg, 0.0), cands, self);
                            }
                        } else {
                            for b in [&base, &neg] {
                                let n0 = cands.len();
                                let rs = generate_cuts(vars, b, 0.0, use_flow_cover(), false);
                                pd_gen[0] += rs.len() as u64;
                                nraw += rs.len();
                                for r in rs {
                                    push(Some(r), cands, self);
                                }
                                pd_gen[1] += (cands.len() - n0) as u64;
                                keep_best(cands, n0, self.p, self.cost_norm_k());
                            }
                        }
                        if let (Some(mm), Some(t0)) = (memo.as_mut(), gt0) {
                            let t1 = crate::ticks::raw_parts();
                            // 分離のほかの手間が動いたら (今はない) 覚えない
                            let empty = cands.len() == n_before && nraw == 0 && (0..crate::ticks::NK).all(|k| k == crate::ticks::SEP || t0[k] == t1[k]);
                            let d = t1[crate::ticks::SEP].wrapping_sub(t0[crate::ticks::SEP]);
                            if let Some(t) = known {
                                assert!(empty && d == t, "GENMEMO check: row {start}, raw cuts {nraw}, ticks {d} (memo {t})");
                            }
                            mm.put(start, &lp_rows[start], empty.then_some(d));
                        }
                    }
                    success = cands.len() > n_before;
                    // 診断 `ENOMOTO_MIP_GAP4_PATHDIAG=2`: 等式の始点で 1 段目にカットが出なかった行を 6 本まで、列ごとに (列, 係数, LP 値, 下限, 上限, 整数か, VUB) を出す
                    if pdiag && !success && path.len() == 1 && base.len() >= 3 && env_str!("ENOMOTO_MIP_GAP4_PATHDIAG") == Some("2") && base.iter().any(|&(k, _)| k < n && !vars.is_int[k] && vars.vb.is_some_and(|vb| vb.vub[k].iter().any(|&(y, _, _)| vars.x[y] > 1e-6 && vars.x[y] < 1.0 - 1e-6))) {
                        let desc: Vec<String> = base
                            .iter()
                            .map(|&(k, a)| {
                                if k < n {
                                    let vub = vars.vb.and_then(|vb| vb.vub.get(k)).map(|v| format!("{v:?}")).unwrap_or_default();
                                    format!("({k} a={a:.4} x={:.6} [{},{}] int={} vub={vub})", vars.x[k], vars.lo[k], vars.up[k], vars.is_int[k])
                                } else {
                                    format!("(row{} a={a:.4} x={:.6} [{},{}])", k - n, vars.x[k], vars.lo[k], vars.up[k])
                                }
                            })
                            .collect();
                        eprintln!("GAP4 PATHROW start {start} scale {scale}: {}", desc.join(" "));
                    }
                    pathcmp::note(success, path.len(), &base, n_before, cands.len());
                    pd[2] += 1;
                    if success {
                        pd[3] += 1;
                    } else if best_out.is_none() && best_in.is_none() {
                        pd[4] += 1;
                        if !snapshot.iter().any(|&(j, _)| cont[j]) {
                            pd[7] += 1;
                        }
                    } else if path.len() + 1 >= max_path_len {
                        pd[6] += 1;
                    }
                    if success || (best_out.is_none() && best_in.is_none()) {
                        break;
                    }
                    // 消す連続変数と相手の行 (乱数の位置から、経路にない行で重みが範囲内のもの)
                    let find_row = |j: usize, v: f64, arcs: &Vec<(usize, f64)>, s: &mut Self, path: &Vec<usize>| -> Option<(usize, f64)> {
                        if arcs.is_empty() {
                            return None;
                        }
                        if let Some(rs) = rscore.as_ref() {
                            let mut best: Option<(usize, f64, f64)> = None;
                            for &(r, a) in arcs {
                                let w = -v / a;
                                if !in_path(r, path) && w.abs() <= 1.0 / feastol && w.abs() >= feastol && best.is_none_or(|b| rs[r] > b.2) {
                                    best = Some((r, w, rs[r]));
                                }
                            }
                            let _ = j;
                            return best.map(|b| (b.0, b.1));
                        }
                        let k0 = ((s.rand() * arcs.len() as f64) as usize).min(arcs.len() - 1);
                        // 試作 `ENOMOTO_MIP_PATHTIGHT` ([`pathtight`]): 1 周目は LP で締まった行だけ、なければ 2 周目で残り (すき間のある行) から選ぶ
                        for pass in usize::from(!ptight)..2 {
                            for t in 0..arcs.len() {
                                let (r, a) = arcs[(k0 + t) % arcs.len()];
                                if pass == 0 && !row_tight(vars, n, r) {
                                    continue;
                                }
                                let w = -v / a;
                                if !in_path(r, path) && w.abs() <= 1.0 / feastol && w.abs() >= feastol {
                                    let _ = j;
                                    return Some((r, w));
                                }
                            }
                        }
                        None
                    };
                    let mut pick = match (best_out, best_in) {
                        (Some(o), i) if i.is_none_or(|i| o.2 >= i.2 - feastol) => find_row(o.0, o.1, &in_arcs[o.0], self, &path).or_else(|| i.and_then(|i| find_row(i.0, i.1, &out_arcs[i.0], self, &path))),
                        (_, Some(i)) => find_row(i.0, i.1, &out_arcs[i.0], self, &path),
                        _ => None,
                    };
                    // `ENOMOTO_MIP_SCIPAGG`: 境界から最も遠い連続変数を消す行がなければ、次に遠いものを順に試す (SCIP の aggregateNextRow と同じ)
                    if scipagg && pick.is_none() {
                        let mut cs: Vec<(f64, usize, f64)> = snapshot.iter().filter(|&&(j, _)| cont[j] && subst[j].is_none()).map(|&(j, v)| (bound_dist(j), j, v)).filter(|t| t.0 > 0.0).collect();
                        cs.sort_by(|a, b| b.0.total_cmp(&a.0).then(a.1.cmp(&b.1)));
                        for &(_, j, v) in &cs {
                            let arcs = if v < 0.0 { &in_arcs[j] } else { &out_arcs[j] };
                            if let Some(rw) = find_row(j, v, arcs, self, &path) {
                                pick = Some(rw);
                                break;
                            }
                        }
                    }
                    let Some((r, w)) = pick else {
                        pd[5] += 1;
                        break;
                    };
                    add_row(r, w, &mut agg, &mut touched, &mut in_t);
                    path.push(r);
                }
                let _ = success;
                if agg_path.len() > 1 {
                    pmix[0] += 1;
                    if let Some(c) = super::cuts::path_mixing(vars, &agg_path) {
                        pmix[1] += 1;
                        let n0 = cands.len();
                        push(Some(c), cands, self);
                        pmix[2] += (cands.len() - n0) as u64;
                    }
                }
                if !try_neg {
                    break;
                }
            }
        }
        self.sep.tls.genmemo = memo;
        if pathmix && pdiag {
            eprintln!("PATHMIX: paths {} violated {} finished {}", pmix[0], pmix[1], pmix[2]);
        }
        if pdiag {
            pd_out(&pd, &pd_gen, m);
        }
    }

    /// 経路集約の覚え ([`super::genmemo`]) を取り出し、今の点に合わせる。使わないとき (木の中の分離など) は `None`。
    /// 呼び手は使い終わったら `self.sep.tls.genmemo` に戻す
    fn genmemo_begin(&mut self, vars: &CutVars, nrows: usize) -> Option<Box<super::genmemo::GenMemo>> {
        if gen_old() || self.params.submip || !super::genmemo::on() || PATHDIAG_LIGHT.with(|c| c.get()) {
            return None;
        }
        let mut m = self.sep.tls.genmemo.take().unwrap_or_default();
        let vb = [&self.smat.vbounds, &self.smat.vbounds_impl_tree, &self.smat.vbounds_ext, &self.smat.vb_mat].into_iter().flatten().find(|a| vars.vb.is_some_and(|v| std::ptr::eq(v, std::sync::Arc::as_ptr(a))));
        m.begin(vars, nrows, vb);
        Some(m)
    }

    /// 試作 `ENOMOTO_MIP_LASSOAGG` ([`super::lassoagg`]、既定オフ、analysis/lassoagg_20261204): 集約する行を lasso の LP で決める
    /// (Xu・Mexi・Bestuzheva 2025、arXiv:2502.01192 の式 (13) と Algorithm 3 の第 1 段)。
    /// - bad column は境界から離れた連続列 ([`pathh_bound_dist`] > 0)。重み w_j は距離そのもの (論文の式 (6)・(8))
    /// - 始点ごとに LP を作る (論文の Algorithm 3 は始点ごとに Algorithm 1 の前処理を呼ぶ)。bad column は始点の行のものから、それを含む行の
    ///   bad column へと順に広げ、50 本まで (論文 6.1 節の上限。同じ段では距離の大きい順)。`ENOMOTO_MIP_LASSOAGG=g` では始点に依らず全体で
    ///   距離の大きい順に 50 本 (最初に試した形。lotsize で根が大きく下がった、analysis/lassoagg_20261204)
    /// - 使える行は、その列を含む LP の行 (5000 本まで、論文 6.1 節。超えたら SCIP の行の点数の高い順)。有限の側ごとに 1 列 λ ≥ 0 とし、
    ///   費用は LP 解でのすき間 (論文の式 (13))
    /// - 始点は bad column を含む行を点数の高い順に、すき間の小さい側だけ。それまでの集約に使った行は始点にしない (論文 6.1 節)。
    ///   本数は経路集約と同じ `max_starts`
    /// - λ の比が 1e4 を超える集約は使わない (Marchand–Wolsey 型の経路集約と同じ数値の安全策)
    fn path_aggregation_lasso<F>(&mut self, vars: &CutVars, lp_rows: &[Vec<(usize, f64)>], cands: &mut Vec<Candidate>, push: &mut F, max_starts: usize)
    where
        F: FnMut(Option<RawCut>, &mut Vec<Candidate>, &Solver<L>),
    {
        use super::lassoagg as la;
        let n = self.p.n;
        let m = lp_rows.len();
        let log = la::log_on();
        let global = la::mode() == Some('g');
        let bdd: Vec<f64> = (0..n).map(|j| if vars.is_int[j] { 0.0 } else { pathh_bound_dist(vars, j) }).collect();
        let mut bad_all: Vec<usize> = (0..n).filter(|&j| bdd[j] > 0.0).collect();
        if bad_all.is_empty() {
            return;
        }
        bad_all.sort_by(|&a, &b| bdd[b].total_cmp(&bdd[a]).then(a.cmp(&b)));
        // 行の点数 (SCIP の sepa_aggregation.c の |双対値| × 端数の活動量 / ノルム、`ENOMOTO_MIP_AGGRSEL` と同じ)
        let duals = self.lp.row_duals();
        let fa = row_frac_activity(vars, lp_rows, n);
        let score: Vec<f64> = (0..m).map(|i| duals.get(i).map_or(0.0, |d| d.abs()) * fa[i].0 / fa[i].1.sqrt().max(0.1)).collect();
        // bad column ごとの行
        let mut col_rows: Vec<Vec<usize>> = vec![Vec::new(); n];
        for i in 0..m {
            for &(j, _) in &lp_rows[i] {
                if bdd[j] > 0.0 {
                    col_rows[j].push(i);
                }
            }
        }
        let mut order: Vec<usize> = (0..m).filter(|&i| lp_rows[i].iter().any(|&(j, _)| bdd[j] > 0.0)).collect();
        order.sort_by(|&a, &b| score[b].total_cmp(&score[a]).then(a.cmp(&b)));
        let mut jidx = vec![usize::MAX; n];
        let mut row_in = vec![false; m];
        let mut used = vec![false; m];
        let mut agg = vec![0.0f64; n + m];
        let mut touched: Vec<usize> = Vec::new();
        let mut in_t = vec![false; n + m];
        let mut starts = 0usize;
        for &i0 in &order {
            if used[i0] {
                continue;
            }
            if starts >= max_starts || self.time_up() {
                break;
            }
            // bad column の集合 J
            let mut bad: Vec<usize> = Vec::new();
            if global {
                bad.extend(bad_all.iter().take(la::MAX_BAD));
                if !lp_rows[i0].iter().any(|&(j, _)| bad.contains(&j)) {
                    continue;
                }
            } else {
                let mut layer: Vec<usize> = lp_rows[i0].iter().map(|&(j, _)| j).filter(|&j| bdd[j] > 0.0).collect();
                while !layer.is_empty() && bad.len() < la::MAX_BAD {
                    layer.sort_by(|&a, &b| bdd[b].total_cmp(&bdd[a]).then(a.cmp(&b)));
                    layer.dedup();
                    layer.truncate(la::MAX_BAD - bad.len());
                    for &j in &layer {
                        jidx[j] = 0;
                    }
                    bad.extend_from_slice(&layer);
                    let mut next: Vec<usize> = Vec::new();
                    for &j in &layer {
                        for &r in &col_rows[j] {
                            for &(k, _) in &lp_rows[r] {
                                if bdd[k] > 0.0 && jidx[k] == usize::MAX {
                                    next.push(k);
                                }
                            }
                        }
                    }
                    layer = next;
                }
            }
            starts += 1;
            for (t, &j) in bad.iter().enumerate() {
                jidx[j] = t;
            }
            // 使える行 (始点の行は必ず入れる)
            let mut rows: Vec<usize> = vec![i0];
            row_in[i0] = true;
            for &j in &bad {
                for &r in &col_rows[j] {
                    if !row_in[r] {
                        row_in[r] = true;
                        rows.push(r);
                    }
                }
            }
            for &r in &rows {
                row_in[r] = false;
            }
            rows[1..].sort_by(|&a, &b| score[b].total_cmp(&score[a]).then(a.cmp(&b)));
            rows.truncate(la::MAX_ROWS);
            // 行の側: (行, 向き ±1)、列、費用 (すき間)。向き +1 は a x ≤ 上限、−1 は a x ≥ 下限
            let mut sides: Vec<(usize, f64)> = Vec::new();
            let mut cols: Vec<Vec<(usize, f64)>> = Vec::new();
            let mut cost: Vec<f64> = Vec::new();
            let mut k0opp: (usize, Option<usize>) = (usize::MAX, None);
            for &i in &rows {
                let (l, u, r) = (vars.lo[n + i], vars.up[n + i], vars.x[n + i]);
                let mut ks: Vec<(usize, f64)> = Vec::new();
                for (sg, fin, sl) in [(1.0, u.is_finite(), u - r), (-1.0, l.is_finite(), r - l)] {
                    if !fin {
                        continue;
                    }
                    ks.push((sides.len(), sl.max(0.0)));
                    sides.push((i, sg));
                    cols.push(lp_rows[i].iter().filter(|&&(j, _)| jidx[j] != usize::MAX).map(|&(j, a)| (jidx[j], sg * a)).collect());
                    cost.push(sl.max(0.0));
                }
                if i == i0 {
                    k0opp = match ks.len() {
                        0 => (usize::MAX, None),
                        1 => (ks[0].0, None),
                        _ if ks[1].1 < ks[0].1 => (ks[1].0, Some(ks[0].0)),
                        _ => (ks[0].0, Some(ks[1].0)),
                    };
                }
            }
            for &j in &bad {
                jidx[j] = usize::MAX;
            }
            let (k0, opp) = k0opp;
            if k0 == usize::MAX {
                continue;
            }
            let w: Vec<f64> = bad.iter().map(|&j| bdd[j]).collect();
            let max_iter = 20 * (cols.len() + 2 * bad.len());
            let (lam, iters) = la::solve_lasso(bad.len(), &cols, &cost, &w, k0, opp, max_iter);
            if log {
                la::note_lp(lam.is_some(), iters);
            }
            let Some(lam) = lam else { continue };
            let sup: Vec<(usize, f64)> = lam.iter().enumerate().filter(|&(_, &v)| v > 1e-9).map(|(k, &v)| (k, v)).collect();
            let (wmin, wmax) = sup.iter().fold((f64::INFINITY, 0.0f64), |(a, b), &(_, v)| (a.min(v), b.max(v)));
            for &(k, _) in &sup {
                used[sides[k].0] = true;
            }
            if wmax / wmin > 1e4 {
                continue;
            }
            for &k in &touched {
                agg[k] = 0.0;
                in_t[k] = false;
            }
            touched.clear();
            for &(k, v) in &sup {
                let (i, sg) = sides[k];
                let wt = sg * v;
                for &(j, a) in &lp_rows[i] {
                    if !in_t[j] {
                        in_t[j] = true;
                        touched.push(j);
                    }
                    agg[j] += wt * a;
                }
                if !in_t[n + i] {
                    in_t[n + i] = true;
                    touched.push(n + i);
                }
                agg[n + i] -= wt;
            }
            let base = base_terms(&touched, &agg, n, f64::INFINITY, vars, |g| touched.iter().filter(|&&k| k >= n && agg[k] != 0.0).for_each(|&k| add_col_mag(g, agg[k], &lp_rows[k - n])));
            if log {
                la::note(2, base.iter().filter(|&&(k, _)| k < n && bdd[k] > 0.0).count(), sup.len());
            }
            let neg: Vec<(usize, f64)> = base.iter().map(|&(k, a)| (k, -a)).collect();
            for b in [&base, &neg] {
                let n0 = cands.len();
                for r in generate_cuts(vars, b, 0.0, use_flow_cover(), false) {
                    push(Some(r), cands, self);
                }
                keep_best(cands, n0, self.p, self.cost_norm_k());
            }
        }
    }

    /// 経路の集約を始点の途中でやめるか: 求解の期限と、`ENOMOTO_MIP_ZEROSIDE` の番・止めの合図
    fn path_late(&self) -> bool {
        super::zeroside::yield_now() || self.deadline.is_some_and(|d| std::time::Instant::now() >= d)
    }

    /// 経路集約: 元の行を 1 本選び、集約行に残った連続変数のうち LP 値が境界 (変数上下限を含む) から
    /// 最も離れたものを、それを含む別の元の行で打ち消す、を最大 `PATH_MAX_LEN` 段繰り返し、各段で CMIR を試す
    /// (Marchand & Wolsey の集約ヒューリスティクス)。行 i の活動量を変数 `n + i` として
    /// `sum_i w_i (a_i x - r_i) = 0` の形で集約するので、等式・不等式・範囲行を区別せずに扱える
    /// (`r_i` の置き換えは CMIR が行の上下限で行う)。
    fn path_aggregation<F>(&mut self, vars: &CutVars, lp_rows: &[Vec<(usize, f64)>], cands: &mut Vec<Candidate>, push: &mut F, max_starts: usize)
    where
        F: FnMut(Option<RawCut>, &mut Vec<Candidate>, &Solver<L>),
    {
        let path_max_len: usize = super::dyncount_cuts::val(super::dyncount_cuts::PATH_LEN, tunable!("ENOMOTO_T_MIP_PATH_AGG_MAX_LEN", 6usize, usize)).max(1);
        let max_row_len: usize = super::dyncount_cuts::val(super::dyncount_cuts::PATH_ROW_LEN, tunable!("ENOMOTO_T_MIP_PATH_AGG_MAX_ROW_LEN", 500usize, usize));
        let p = self.p;
        let n = p.n;
        // 元の行だけでなく LP に入っているカットの行も集約に使う (HiGHS と同じ)。再スタート後はカットが元の行になり
        // 経路の候補が大きく増えて根の下界が伸びたので、再スタートを待たずに使う
        let m = if env_str!("ENOMOTO_MIP_PATH_ORIG_ONLY").is_some() { p.m } else { lp_rows.len() };
        // 連続変数の LP 値の、最も近い境界 (単純な上下限・変数上下限) までの距離
        // 列ごとに 1 度だけ計る (LP の点はこの呼び出しの間変わらない。変数上下限が数千本ある列 (app1-2) では、段ごとに計り直すと分離の時間の大半を使っていた)
        let dist = |j: usize| -> f64 {
            let xj = vars.x[j];
            let mut d = (xj - vars.lo[j]).min(vars.up[j] - xj);
            if let Some(vb) = vars.vb {
                for &(y, a, e) in &vb.vub[j] {
                    d = d.min(a * vars.x[y] + e - xj);
                }
                for &(y, a, e) in &vb.vlb[j] {
                    d = d.min(xj - a * vars.x[y] - e);
                }
            }
            d.max(0.0)
        };
        let bdist: Vec<f64> = (0..n).map(|j| if vars.is_int[j] { 0.0 } else { dist(j) }).collect();
        let bound_dist = |j: usize| -> f64 { bdist[j] };
        // 列 → 元の行 (短い行だけ)
        let mut col_rows: Vec<Vec<usize>> = vec![Vec::new(); n];
        if super::dyncount_cuts::recording() {
            let has = |a: usize, b: usize| lp_rows[..m].iter().any(|r| r.len() > a && r.len() <= b);
            super::dyncount_cuts::mark(super::dyncount_cuts::PATH_ROW_LEN, has(max_row_len / 2, max_row_len), has(max_row_len, 2 * max_row_len));
        }
        for i in 0..m {
            if lp_rows[i].len() <= max_row_len {
                for &(j, _) in &lp_rows[i] {
                    if !vars.is_int[j] {
                        col_rows[j].push(i);
                    }
                }
            }
        }
        // 行が LP で効いているか (活動量が上下限に近い)
        let is_tight = |i: usize| -> bool {
            let r = vars.x[n + i];
            let (l, u) = (vars.lo[n + i], vars.up[n + i]);
            (r - l).abs() <= 1e-6 * (1.0 + l.abs()) || (u - r).abs() <= 1e-6 * (1.0 + u.abs())
        };
        // 行ごとに 1 度だけ計る (多くの行に出る連続列では、相手の行を選ぶたびに全部の行を見る)
        let tightv: Vec<bool> = (0..m).map(is_tight).collect();
        let tight = |i: usize| -> bool { tightv[i] };
        let mut agg = vec![0.0f64; n];
        let mut in_agg = vec![false; n];
        let mut touched: Vec<usize> = Vec::new();
        let mut used_row = vec![false; m];
        let mut starts = 0usize;
        // 始点の行 (既定は元の行だけ。カットの行は相手としてだけ使う)
        let m_start = if env_str!("ENOMOTO_MIP_PATH_START_CUTS").is_some() { m } else { p.m.min(m) };
        // `ENOMOTO_MIP_PATH_TIGHT_STARTS`: 始点は効いている行だけ (HiGHS)。`ENOMOTO_MIP_PATH_ROTATE`: 始点の行の順を
        // 毎回ずらす。`ENOMOTO_MIP_PATH_BOTH_SIGNS`: 始点の行を両方の向きで使う (HiGHS)。h80x6320d ではどれも根の
        // 下界を上げず (両方の向きは候補が増えすぎて LP が詰まり悪化)、既定では使わない
        let tight_only = env_str!("ENOMOTO_MIP_PATH_TIGHT_STARTS").is_some();
        let offset = if m_start > 0 && env_str!("ENOMOTO_MIP_PATH_ROTATE").is_some() { self.sep.path_offset % m_start } else { 0 };
        let both_signs = env_str!("ENOMOTO_MIP_PATH_BOTH_SIGNS").is_some();
        let stop_on_cut = env_str!("ENOMOTO_MIP_PATH_STOP_ON_CUT").is_some();
        // 試作 `ENOMOTO_MIP_PATH_FRACSTART` (既定では使わない、analysis/fracstart_20261130): 端数の活動量 ([`row_frac_activity`]) を始点に使う。
        // 行の点数 s_i = 端数の活動量 / 行のノルム。
        // - `a`: 端数の大きい変数の多い行を集めた行を 1 本作り、始点に足す (元の行の始点の後に、`max_starts` とは別に 1 本)。
        //   双対値が 0 でなく点数が正の行で s_i を標準化した z_i のシグモイド σ_i を重みにし、足す本数は Σσ_i (四捨五入) で、点数の高い順に取る。
        //   行 i の重みは 双対値_i × σ_i (最大の絶対値を 1 にそろえる)。その行から既存の経路の手順で連続変数を打ち消し、0 段目からカットを作る
        // - `b`: 始点に LP に入っているカットの行も入れ、点数の高い順に試す (点数 0 の行は番号の順で後ろ、予算は `max_starts` のまま)
        let fracstart = env_str!("ENOMOTO_MIP_PATH_FRACSTART");
        let fs_log = env_str!("ENOMOTO_MIP_PATH_FRACSTART_LOG").is_some();
        let fs_a = fracstart == Some("a");
        let fs_order: Option<Vec<usize>> = (fracstart == Some("b")).then(|| {
            let fa = row_frac_activity(vars, &lp_rows[..m], n);
            let sc: Vec<f64> = fa.iter().map(|&(f, nr)| f / nr.sqrt().max(1e-9)).collect();
            let mut o: Vec<usize> = (0..m).collect();
            o.sort_by(|&a, &b| sc[b].total_cmp(&sc[a]).then(a.cmp(&b)));
            o
        });
        let (m_start, offset) = if fs_order.is_some() { (m, 0) } else { (m_start, offset) };
        let fs_init: Option<Vec<(usize, f64)>> = if fs_a {
            let duals = self.lp.row_duals();
            let fa = row_frac_activity(vars, &lp_rows[..m], n);
            let cand: Vec<(usize, f64)> = (0..m)
                .filter(|&i| duals.get(i).is_some_and(|d| d.abs() > 1e-9) && fa[i].0 > 0.0 && lp_rows[i].len() >= 1)
                .map(|i| (i, fa[i].0 / fa[i].1.sqrt().max(1e-9)))
                .collect();
            let k = cand.len() as f64;
            let mean = cand.iter().map(|c| c.1).sum::<f64>() / k.max(1.0);
            let sd = (cand.iter().map(|c| (c.1 - mean).powi(2)).sum::<f64>() / k.max(1.0)).sqrt();
            let mut sig: Vec<(usize, f64, f64)> = cand.iter().map(|&(i, s)| (i, s, 1.0 / (1.0 + (-(if sd > 0.0 { (s - mean) / sd } else { 0.0 })).exp()))).collect();
            let take = sig.iter().map(|t| t.2).sum::<f64>().round() as usize;
            sig.sort_by(|a, b| b.1.total_cmp(&a.1).then(a.0.cmp(&b.0)));
            sig.truncate(take);
            let w: Vec<(usize, f64)> = sig.iter().map(|&(i, _, g)| (i, duals[i] * g)).collect();
            let wmax = w.iter().fold(0.0f64, |mx, t| mx.max(t.1.abs()));
            if fs_log {
                eprintln!("PATH FRACSTART a: rows {m} cand {} take {}", cand.len(), w.len());
            }
            (w.len() >= 2 && wmax > 0.0).then(|| w.iter().map(|&(i, v)| (i, v / wmax)).collect())
        } else {
            None
        };
        let n_base = m_start * if both_signs { 2 } else { 1 };
        let mut last = offset;
        for sidx in 0..n_base + fs_init.is_some() as usize {
            let extra = sidx >= n_base;
            let init: Vec<(usize, f64)> = if extra {
                if self.time_up() {
                    break;
                }
                fs_init.clone().unwrap_or_default()
            } else {
                let start = match fs_order.as_ref() {
                    Some(o) => o[sidx / if both_signs { 2 } else { 1 }],
                    None => (offset + sidx / if both_signs { 2 } else { 1 }) % m_start,
                };
                let sign = if both_signs && sidx % 2 == 1 { -1.0 } else { 1.0 };
                // 1 始点に 0.1 秒を越える問題 (app1-2) では 64 始点ごとの確かめだけだと期限を 10 秒ほど過ぎるので、期限だけは始点ごとに見る
                // (手間の上限は道筋を変えるので今までどおり 64 始点ごと)
                if self.path_late() {
                    break;
                }
                if starts >= max_starts || (sidx % 64 == 0 && self.time_up()) {
                    if fs_init.is_some() && !self.time_up() {
                        continue;
                    }
                    break;
                }
                last = start;
                let row = &lp_rows[start];
                if row.len() < 2 || row.len() > max_row_len {
                    continue;
                }
                if tight_only && !tight(start) {
                    continue;
                }
                // 境界から離れた連続変数がなければ 1 行の CMIR と同じなので飛ばす
                if !row.iter().any(|&(j, _)| !vars.is_int[j] && bound_dist(j) > 1e-6) {
                    continue;
                }
                starts += 1;
                if max_starts != usize::MAX && super::dyncount_cuts::recording() {
                    // 根か木かの区別は印を足す側で付ける
                    super::dyncount_cuts::mark(super::dyncount_cuts::PATH_STARTS, starts > max_starts / 2, starts >= max_starts);
                    super::dyncount_cuts::mark(super::dyncount_cuts::NODE_FC_STARTS, starts > max_starts / 2, starts >= max_starts);
                }
                vec![(start, sign)]
            };
            let n_extra0 = cands.len();
            for &j in &touched {
                agg[j] = 0.0;
                in_agg[j] = false;
            }
            touched.clear();
            // 重みの比の確かめ用 (始点は 1 つの重みとみる: 1 行の始点では今までと同じ)
            let mut wabs: Vec<f64> = vec![init.iter().fold(0.0f64, |mx, t| mx.max(t.1.abs()))];
            let mut weights: Vec<(usize, f64)> = init;
            for &(i, w) in &weights {
                used_row[i] = true;
                for &(j, a) in &lp_rows[i] {
                    if !in_agg[j] {
                        in_agg[j] = true;
                        touched.push(j);
                    }
                    agg[j] += w * a;
                }
            }
            for step in 0..path_max_len {
                super::dyncount_cuts::mark(super::dyncount_cuts::PATH_LEN, step >= 3, step + 1 >= path_max_len);
                if step > 0 || extra {
                    let n_before = cands.len();
                    let mut base = base_terms(&touched, &agg, n, weights.iter().fold(f64::INFINITY, |m, t| m.min(t.1.abs())), vars, |g| weights.iter().for_each(|&(i, w)| add_col_mag(g, w, &lp_rows[i])));
                    for &(i, w) in &weights {
                        base.push((n + i, -w));
                    }
                    if super::lassoagg::log_on() {
                        super::lassoagg::note(1, base.iter().filter(|&&(k, _)| k < n && !vars.is_int[k] && pathh_bound_dist(vars, k) > 0.0).count(), weights.len());
                    }
                    // 並列の分離: 集約した行を集めるだけにする (カットは呼び出し側でまとめて作る)
                    if let Some(col) = self.sep.path_collect.as_mut() {
                        col.push(base);
                    } else {
                        let neg: Vec<(usize, f64)> = base.iter().map(|&(k, a)| (k, -a)).collect();
                        if gen_old() {
                            push(cmir(vars, &base, 0.0), cands, self);
                            if use_lifted_cover() {
                                push(lifted_cover(vars, &base, 0.0), cands, self);
                            }
                            push(cmir(vars, &neg, 0.0), cands, self);
                            if use_lifted_cover() {
                                push(lifted_cover(vars, &neg, 0.0), cands, self);
                            }
                            if use_flow_cover() {
                                push(lifted_flow_cover(vars, &base, 0.0), cands, self);
                                push(lifted_flow_cover(vars, &neg, 0.0), cands, self);
                            }
                        } else {
                            for b in [&base, &neg] {
                                let n0 = cands.len();
                                for r in generate_cuts(vars, b, 0.0, use_flow_cover(), false) {
                                    push(Some(r), cands, self);
                                }
                                keep_best(cands, n0, self.p, self.cost_norm_k());
                            }
                        }
                        // HiGHS と同じく、カットが出たら経路を伸ばさない (`ENOMOTO_MIP_PATH_STOP_ON_CUT`)
                        if cands.len() > n_before && stop_on_cut {
                            break;
                        }
                    }
                }
                // 打ち消す連続変数: 境界から最も離れたもの
                let amax = touched.iter().fold(0.0f64, |mx, &j| mx.max(agg[j].abs()));
                let mut best: Option<(usize, f64)> = None;
                for &j in &touched {
                    if vars.is_int[j] || agg[j].abs() <= 1e-9 * amax.max(1.0) {
                        continue;
                    }
                    let d = bound_dist(j);
                    if d > 1e-6 && best.is_none_or(|(_, bd)| d > bd) {
                        best = Some((j, d));
                    }
                }
                let Some((j, _)) = best else { break };
                // 相手の行: 未使用で j を含むもの。効いている行を優先し、同じ組では乱数で選ぶ
                let pick = pick_partner(&mut self.rng, &col_rows[j], &tightv, &used_row, &weights);
                let Some(r) = pick else { break };
                let arj = lp_rows[r].iter().find(|&&(k, _)| k == j).map_or(0.0, |&(_, a)| a);
                if arj.abs() < 1e-9 {
                    break;
                }
                let w = -agg[j] / arj;
                // 重みの比が大きすぎる集約は数値的に危ないので止める
                let wmax = wabs.iter().fold(w.abs(), |mx, &v| mx.max(v));
                let wmin = wabs.iter().fold(w.abs(), |mn, &v| mn.min(v));
                if wmax / wmin > 1e4 {
                    break;
                }
                used_row[r] = true;
                wabs.push(w.abs());
                weights.push((r, w));
                for &(k, a) in &lp_rows[r] {
                    if !in_agg[k] {
                        in_agg[k] = true;
                        touched.push(k);
                    }
                    agg[k] += w * a;
                }
                agg[j] = 0.0;
            }
            for &(i, _) in &weights {
                used_row[i] = false;
            }
            if extra && fs_log {
                eprintln!("PATH FRACSTART a: start rows {} path {} cands {}", fs_init.as_ref().map_or(0, |v| v.len()), weights.len(), cands.len() - n_extra0);
            }
        }
        if fs_order.is_none() {
            self.sep.path_offset = last + 1;
        }
    }

    /// 試作 `ENOMOTO_MIP_MPSEP` の絞った形: 今の LP の最適面の広さの目安 = 被約費用が 0 (相対 1e-9) で固定されていない非基底の構造列と、
    /// 双対値が 0 の非基底の (等式でない) 行の数 (`TwoStageLp::optface_move` の候補の数に近い)。
    /// 試作 `ENOMOTO_MIP_FACECUT` (既定では使わない、analysis/sepeff_20261120/): 根のカットのループが終わった (停滞した) 時点で、
    /// 最適面の中の別の頂点を決まった向きで 2 つ求め、それぞれの頂点で分離した候補から選んだカットを LP とプールに足して、本来の目的で解き直す。
    /// - 最適面に留める: 被約費用が 0 でない非基底の列をその値に、双対値が 0 でない非基底の行をその活動量に固定する (写しの LP だけ)
    /// - 向き: 分数の整数の列 j を近い整数の方へ押す費用 (小数部 < 0.5 なら +1 (下げる)、それ以外は −1 (上げる)) と、その逆。乱数は使わない
    /// - 頂点の LP を主単体法で解いた後、写しの上下限・費用を元に戻して解き直し (最適面の上なので目的値は同じ)、元の上下限の基底で分離する
    ///   (固定した上下限のまま分離すると tableau 系のカットが元の問題で正しくなくなるため)
    /// - 予算: 1 回の主単体法の反復は根の LP の反復 (最低 1000) まで。選ぶ本数は根の 1 ラウンドと同じ 50 本まで
    /// 下界の伸びと手間を `SEPEFF facecut` の 1 行で出す。カットは実行可能領域で正しいものだけを足すので、答えは変わらない
    /// 閉じた (2026-11-21): 対象 50 問で伸びの中央 0、今の頂点でもう 1 回分離するだけ (`=x`) より下で、MPSEP oqmgs より良くなる見込みが薄い。
    /// 既定にはせず、スイッチは既定オフで残す (analysis/sepeff_20261120/README.md 4・6 節)
    /// 試作 `ENOMOTO_MIP_ROWSYMH` の診断 `c` ([`super::rowsym::sym_cuts`]、ROWSYMH 段 1): 根のカットのループの後で、目的で崩れる行の対称性の
    /// 不等式 cᵀ(x − τx) ≤ 0 (τ ∈ G_row) のうち根の LP 解で破れるものを数え、カットの選別にかけて足し、数周解き直したときの下界の伸びを
    /// 1 行に出す (`MIP: ROWSYMH cuts ...`)。根の LP に行を足すので、その後の道筋は変わる (数えの診断 `d` だけなら変えない)
    pub(super) fn rowsym_probe(&mut self) {
        if !super::rowsym::cut_probe() || self.params.submip || self.time_up() {
            return;
        }
        let p = self.p;
        let t0 = std::time::Instant::now();
        let obj0 = self.lp.objective() + p.offset;
        let mut obj = obj0;
        let mut first: Option<super::rowsym::CutStats> = None;
        let mut added = 0usize;
        let mut rounds = 0usize;
        for _ in 0..5 {
            if self.time_up() {
                break;
            }
            let x = self.lp.col_values();
            if x.len() != p.n {
                break;
            }
            let (cuts, st) = super::rowsym::sym_cuts(p, &x);
            let nviol = st.violated;
            if first.is_none() {
                first = Some(st);
            }
            let cands: Vec<Candidate> = cuts.into_iter().filter_map(|(c, r)| conf_candidate(c, r, &x)).collect();
            if nviol == 0 || cands.is_empty() {
                break;
            }
            let chosen = select_cuts(cands, 50, p);
            if chosen.is_empty() {
                break;
            }
            let rows: Vec<_> = chosen.iter().map(|c| (c.coefs.to_vec(), f64::NEG_INFINITY, c.rhs)).collect();
            for c in &chosen {
                self.add_cand_to_pool(&c.coefs, c.rhs);
            }
            added += rows.len();
            self.add_cut_rows(&rows);
            let st = self.lp.solve(&SolveLimits { deadline: self.deadline, ..Default::default() });
            rounds += 1;
            if st != LpStatus::Optimal {
                break;
            }
            obj = self.lp.objective() + p.offset;
        }
        let f = first.unwrap_or_default();
        let gap = self.incumbent.as_ref().map(|(z, _)| z - obj0);
        eprintln!(
            "MIP: ROWSYMH cuts: tried {} violated {} (max {:.3e} sum {:.3e} relative), transposition inequalities {}; rounds {rounds} added {added}; \
             root LP {obj0} -> {obj} (gain {:.3e}{}) ({:.3}s)",
            f.tried,
            f.violated,
            f.max_v,
            f.sum_v,
            f.transpositions,
            obj - obj0,
            gap.filter(|g| *g > 0.0).map_or(String::new(), |g| format!(", of gap {:.3}", (obj - obj0) / g)),
            t0.elapsed().as_secs_f64()
        );
    }

    pub(super) fn facecut_probe(&mut self) {
        if env_str!("ENOMOTO_MIP_FACECUT").is_none_or(|v| v == "0") || self.params.submip || self.time_up() {
            return;
        }
        let p = self.p;
        let n = p.n;
        let t0 = std::time::Instant::now();
        let tk0 = crate::ticks::total_with_diag();
        let obj0 = self.lp.objective() + p.offset;
        let x = self.lp.col_values();
        let frac = self.fractional(&x);
        let (w0, nb0) = self.face_width_nb();
        if frac.is_empty() || x.len() != n {
            if self.params.verbose {
                eprintln!("SEPEFF facecut: skipped (nfrac {}, width {w0})", frac.len());
            }
            return;
        }
        let d = self.lp.reduced_costs();
        let y = self.lp.row_duals();
        let act = self.lp.row_activities();
        let b = self.lp.basis();
        let costs0 = self.lp.costs();
        let cap = self.root_lp_iters.max(1000);
        let lim = SolveLimits { iteration_limit: cap, deadline: self.deadline, ..Default::default() };
        let mut fixed_cols: Vec<(usize, f64, f64)> = Vec::new();
        for j in 0..n.min(b.col.len()).min(d.len()) {
            let (l, u) = self.lp.col_bounds(j);
            if b.col[j] != VarStatus::Basic && l < u && d[j].abs() > 1e-9 * (1.0 + p.cost[j].abs()) {
                fixed_cols.push((j, l, u));
            }
        }
        let mut fixed_rows: Vec<(usize, f64, f64)> = Vec::new();
        for i in 0..b.row.len().min(y.len()).min(act.len()) {
            let (l, u) = self.lp.row_bounds(i);
            if b.row[i] != VarStatus::Basic && l < u && y[i].abs() > 1e-9 {
                fixed_rows.push((i, l, u));
            }
        }
        let mut cands: Vec<Candidate> = Vec::new();
        let mut info: Vec<String> = Vec::new();
        // 比べ用 `x`: 頂点を動かさず、今の頂点 x* でもう 1 回分離する (同じ選び方・同じ本数の上限で、根のループの 1 ラウンド分を足した形)
        let control = env_str!("ENOMOTO_MIP_FACECUT").is_some_and(|v| v.contains('x'));
        if control {
            let mut cv = self.separate(&x, false);
            info.push(format!("control: separated at x*, {} candidates", cv.len()));
            cands.append(&mut cv);
        }
        for dir in if control { vec![] } else { vec![1.0f64, -1.0] } {
            if self.time_up() {
                break;
            }
            let mut alt = self.lp.clone();
            for &(j, _, _) in &fixed_cols {
                alt.set_col_bounds(j, x[j], x[j]);
            }
            alt.set_row_bounds_many(&fixed_rows.iter().map(|&(i, _, _)| (i, act[i], act[i])).collect::<Vec<_>>());
            let mut w = vec![0.0; n];
            for &(j, _) in &frac {
                let f = x[j] - x[j].floor();
                w[j] = dir * if f < 0.5 { 1.0 } else { -1.0 };
            }
            alt.set_costs(&w);
            let it0 = alt.total_iterations();
            let st1 = alt.solve_primal(&lim);
            let it1 = alt.total_iterations() - it0;
            if st1 != LpStatus::Optimal {
                info.push(format!("dir {dir:+}: face LP {st1:?} ({it1} iters)"));
                continue;
            }
            for &(j, l, u) in &fixed_cols {
                alt.set_col_bounds(j, l, u);
            }
            alt.set_row_bounds_many(&fixed_rows);
            alt.set_costs(&costs0);
            let it2 = alt.total_iterations();
            let st2 = alt.solve_primal(&lim);
            let it2 = alt.total_iterations() - it2;
            let oa = alt.objective() + p.offset;
            let xa = alt.col_values();
            let moved = (0..n).filter(|&j| (xa[j] - x[j]).abs() > 1e-6 * (1.0 + x[j].abs())).count();
            let nfa = self.fractional(&xa).len();
            if st2 != LpStatus::Optimal || (oa - obj0).abs() > 1e-6 * (1.0 + obj0.abs()) || moved == 0 || xa.len() != n {
                info.push(format!("dir {dir:+}: back {st2:?} obj {oa:.10e} moved {moved} ({it1}+{it2} iters)"));
                continue;
            }
            alt.set_total_iterations(self.lp.total_iterations());
            std::mem::swap(&mut self.lp, &mut alt);
            let mut cv = self.separate(&xa, false);
            std::mem::swap(&mut self.lp, &mut alt);
            info.push(format!("dir {dir:+}: moved {moved} columns, {nfa} fractional, {} candidates ({it1}+{it2} iters)", cv.len()));
            cands.append(&mut cv);
        }
        let ncand = cands.len();
        let chosen = select_cuts(cands, tunable!("ENOMOTO_T_MIP_FACECUT_MAX", 50usize, usize), p);
        let viol_x = chosen.iter().filter(|c| c.coefs.iter().map(|(j, a)| a * x[j]).sum::<f64>() - c.rhs > 1e-6 * (1.0 + c.rhs.abs())).count();
        let mut obj1 = obj0;
        let mut st = LpStatus::Optimal;
        let it_s = self.lp.total_iterations();
        if !chosen.is_empty() && !self.time_up() {
            let rows: Vec<(Vec<(usize, f64)>, f64, f64)> = chosen.iter().map(|c| (c.coefs.to_vec(), f64::NEG_INFINITY, c.rhs)).collect();
            for c in &chosen {
                self.add_cand_to_pool(&c.coefs, c.rhs);
            }
            self.add_cut_rows(&rows);
            st = self.lp.solve(&SolveLimits { deadline: self.deadline, ..Default::default() });
            if st == LpStatus::Optimal {
                obj1 = self.lp.objective() + p.offset;
            }
        }
        if self.params.verbose {
            let gap = self.incumbent.as_ref().map(|(z, _)| z - obj0);
            eprintln!(
                "SEPEFF facecut: obj {obj0:.10e} -> {obj1:.10e} (gain {:.4e}, of gap {}), {st:?} ({} iters), width {w0} nonbasic {nb0} nfrac {}, fixed cols {} rows {}, {ncand} candidates, chosen {} ({viol_x} cut x*), ticks {:.0}, {:.3}s; {}",
                obj1 - obj0,
                gap.map_or("-".to_string(), |g| format!("{:.4}", if g > 0.0 { (obj1 - obj0) / g } else { 0.0 })),
                self.lp.total_iterations() - it_s,
                frac.len(),
                fixed_cols.len(),
                fixed_rows.len(),
                chosen.len(),
                crate::ticks::total_with_diag() - tk0,
                t0.elapsed().as_secs_f64(),
                info.join("; ")
            );
        }
    }

    /// 診断: ([`Self::mpsep_width`] と同じ数え方の被約費用 0 の非基底の数, 固定でない非基底 (列・行) の数)
    fn face_width_nb(&self) -> (usize, usize) {
        let p = self.p;
        let b = self.lp.basis();
        let mut nb = 0usize;
        for j in 0..p.n.min(b.col.len()) {
            let (l, u) = self.lp.col_bounds(j);
            if b.col[j] != VarStatus::Basic && l < u {
                nb += 1;
            }
        }
        for i in 0..b.row.len() {
            let (l, u) = self.lp.row_bounds(i);
            if b.row[i] != VarStatus::Basic && l < u {
                nb += 1;
            }
        }
        (self.mpsep_width(), nb)
    }

    /// 試作 `ENOMOTO_MIP_CUTROBUST` ([`cutrobust_mode`]): 候補 `cands` の効き目を、今の頂点 `x` と面の頂点 (`self.sep.face_pts`、
    /// このラウンドの [`Self::separate_face_split`] が解いた頂点) で測り直す。面の頂点がなければ何もしない。
    /// 点の数・ずらし方は面の頂点の分離 (`ENOMOTO_MIP_FACE_SEP`、既定 `int2`) のまま (新しい閾値は作らない)。
    /// 違反の判定は根のループの他の箇所と同じ `1e-6 (1 + |右辺|)`。
    fn cutrobust_rescore(&mut self, mode: char, x: &[f64], cands: &mut Vec<Candidate>, round: usize) {
        if mode == 'g' {
            self.cutrobust_gain(x, cands, round);
            return;
        }
        if self.sep.face_pts.is_empty() || cands.is_empty() {
            return;
        }
        let n = x.len();
        let pts: Vec<&[f64]> = std::iter::once(x).chain(self.sep.face_pts.iter().filter(|v| v.len() == n).map(|v| v.as_slice())).collect();
        if pts.len() < 2 {
            return;
        }
        let ncand = cands.len();
        // 各候補の (各点での効き目の最小, 平均, 全点で違反するか)
        let meas: Vec<(f64, f64, bool)> = cands
            .iter()
            .map(|c| {
                let norm = c.coefs.iter().map(|(_, a)| a * a).sum::<f64>().sqrt().max(1e-300);
                let tol = 1e-6 * (1.0 + c.rhs.abs());
                let (mut mn, mut sum, mut all) = (f64::INFINITY, 0.0, true);
                for pt in &pts {
                    let act: f64 = c.coefs.iter().map(|(j, a)| a * pt.get(j).copied().unwrap_or(0.0)).sum();
                    let v = act - c.rhs;
                    all &= v > tol;
                    mn = mn.min(v / norm);
                    sum += v / norm;
                }
                (mn, sum / pts.len() as f64, all)
            })
            .collect();
        let nall = meas.iter().zip(cands.iter()).filter(|(m, c)| m.2 && !c.forced).count();
        match mode {
            'm' if nall > 0 => {
                // 全点で違反する候補 (と forced) だけを残し、効き目を最小にする
                let old = std::mem::take(cands);
                for (mut c, m) in old.into_iter().zip(&meas) {
                    if m.2 {
                        if !c.forced {
                            c.efficacy = m.0;
                        }
                        cands.push(c);
                    } else if c.forced {
                        cands.push(c);
                    }
                }
            }
            'a' => {
                for (c, m) in cands.iter_mut().zip(&meas) {
                    if !c.forced {
                        c.efficacy = m.1;
                    }
                }
            }
            _ => {}
        }
        if self.params.verbose {
            eprintln!("MIP: cut round {round}: CUTROBUST {mode}: {} points, {ncand} candidates, {nall} violated at all points -> {} kept", pts.len(), cands.len());
        }
    }

    /// [`cutrobust_mode`] の `g`: 候補を 1 本ずつ LP の写しに足して解き直し、下界の伸びが 0 の候補を捨てる (伸びが正の候補があるときだけ)
    fn cutrobust_gain(&mut self, x: &[f64], cands: &mut Vec<Candidate>, round: usize) {
        let _ = x;
        if cands.is_empty() || self.mpsep_width() == 0 {
            return;
        }
        let t0 = std::time::Instant::now();
        let p = self.p;
        let cap = if self.params.frac_tl().is_finite() { (self.cut_lp_time_frac() * self.params.frac_tl()).max(1.0) } else { f64::INFINITY };
        let stop = if cap.is_finite() { Some(t0 + std::time::Duration::from_secs_f64(cap)) } else { None };
        let deadline = match (stop, self.deadline) {
            (Some(a), Some(b)) => Some(a.min(b)),
            (a, b) => a.or(b),
        };
        let z0 = self.lp.objective();
        let tol = 1e-7 * (1.0 + z0.abs());
        let mut ev = self.lp.clone();
        let st0 = ev.save_state();
        let nr = ev.num_rows();
        // 効き目の大きい順に測る
        let mut order: Vec<usize> = (0..cands.len()).filter(|&k| !cands[k].forced).collect();
        order.sort_by(|&a, &b| cands[b].efficacy.total_cmp(&cands[a].efficacy));
        // 0: 測っていない、1: 伸びが正、2: 伸びが 0
        let mut gain = vec![0u8; cands.len()];
        let (mut npos, mut nzero, mut iters) = (0usize, 0usize, 0u64);
        let mut best = 0.0f64;
        for &k in &order {
            if deadline.is_some_and(|d| std::time::Instant::now() >= d) || self.time_up() {
                break;
            }
            ev.add_rows(&[(cands[k].coefs.to_vec(), f64::NEG_INFINITY, cands[k].rhs)]);
            let it0 = ev.total_iterations();
            let st = ev.solve(&SolveLimits { iteration_limit: 10 * (p.m + p.n) as u64 + 1000, cutoff: f64::INFINITY, deadline });
            iters += ev.total_iterations() - it0;
            let z = ev.objective();
            let mut rm = vec![false; nr + 1];
            rm[nr] = true;
            ev.delete_rows(&rm);
            ev.restore_state(&st0);
            match st {
                LpStatus::Optimal if z > z0 + tol => {
                    gain[k] = 1;
                    npos += 1;
                    best = best.max(z - z0);
                }
                LpStatus::Optimal => {
                    gain[k] = 2;
                    nzero += 1;
                }
                // 実行不能 (カットだけで根を閉じる) も伸びが正とみる
                LpStatus::Infeasible => {
                    gain[k] = 1;
                    npos += 1;
                }
                _ => {}
            }
        }
        let ncand = cands.len();
        if npos > 0 && nzero > 0 {
            let mut k = 0;
            cands.retain(|_| {
                let keep = gain[k] != 2;
                k += 1;
                keep
            });
        }
        if self.params.verbose {
            eprintln!(
                "MIP: cut round {round}: CUTROBUST g: {ncand} candidates, measured {} (gain > 0: {npos}, best {best:.6e}; gain 0: {nzero}) -> {} kept ({iters} iters, {:.2}s)",
                npos + nzero,
                cands.len(),
                t0.elapsed().as_secs_f64()
            );
        }
    }

    /// [`cutvert_mode`]: 最適面の上で選んだ頂点へ移り、LP をその写しに置き換える。移動の時間の上限は `ENOMOTO_MIP_MPSEP` の
    /// 1 回の移動と同じ (根の LP の秒 × 0.25 を 0.01〜0.1 秒に収めたもの、analysis/mpsep_20261106.md で入れ替えの手間から決めた値)、
    /// 入れ替えの上限は `ENOMOTO_T_MIP_OPTFACE_PIVOTS` (1000、安全網。`q` は局所最大で止まる)
    fn cutvert_move(&mut self, round: usize) {
        let Some(mode) = cutvert_mode() else { return };
        let cap = tunable!("ENOMOTO_T_MIP_MPSEP_MOVE_SECS", (0.25 * self.root_lp_secs).clamp(0.01, 0.1), f64);
        let k = tunable!("ENOMOTO_T_MIP_OPTFACE_PIVOTS", 1000usize, usize);
        let nf0 = self.fractional(&self.lp.col_values()).len();
        let (alt, _) = self.optface_alt_ext(&format!("CUTVERT round {round}"), mode, round as u64 + 1, cap, k, self.params.verbose);
        if let Some(alt) = alt {
            if self.params.verbose {
                eprintln!("MIP: cut round {round}: CUTVERT {mode}: moved, fractional {nf0} -> {}", self.fractional(&alt.col_values()).len());
            }
            self.lp = alt;
        }
    }

    fn mpsep_width(&self) -> usize {
        let p = self.p;
        let d = self.lp.reduced_costs();
        let b = self.lp.basis();
        let y = self.lp.row_duals();
        let mut k = 0usize;
        for j in 0..p.n.min(b.col.len()) {
            if b.col[j] == VarStatus::Basic {
                continue;
            }
            let (l, u) = self.lp.col_bounds(j);
            if l < u && d[j].abs() <= 1e-9 * (1.0 + p.cost[j].abs()) {
                k += 1;
            }
        }
        for i in 0..b.row.len().min(y.len()) {
            if b.row[i] == VarStatus::Basic {
                continue;
            }
            let (l, u) = self.lp.row_bounds(i);
            if l < u && y[i].abs() <= 1e-9 {
                k += 1;
            }
        }
        k
    }

    /// 試作 `ENOMOTO_MIP_MPSEP` (既定では使わない、analysis/mpsep_20261106.md): 根のカットのループの 1 ラウンドで、今の頂点 `x` (x*) の
    /// ほかの点でも分離して `cands` に足し、足した点を返す。
    /// - 値に `o`: 最適面の上の別の最適基底 ([`Solver::optface_alt_ext`]、被約費用 0 の非基底を入れる軸の入れ替え) を
    ///   `ENOMOTO_T_MIP_MPSEP_NV` (既定 2) 個作り、それぞれの基底と頂点で分離する (tableau 系 (GMI・MIR の tableau 行) は別の基底の行、
    ///   それ以外 (cover・clique・flow cover・行の MIR) は点だけが変わる)。1 個の移動は `ENOMOTO_T_MIP_MPSEP_MOVE_SECS`
    ///   (既定は根の LP の時間の 0.25 倍を 0.01〜0.1 秒に収めたもの) まで、入れ替えは `ENOMOTO_T_MIP_MPSEP_PIVOTS` (既定 1000) 回まで。
    /// - 値に `c` (費用つき = 最適面の中心付近) か `a` (費用 0 = 実行可能領域の中心付近): ループで 1 回だけ内点法で内点 x_c を求め
    ///   (`ENOMOTO_T_MIP_MPSEP_IPM_SECS`、既定は根の LP の時間の 3 倍を 0.2 秒〜時間の上限の 3% に収めたもの)、x* と x_c を結ぶ線分上の点
    ///   x(α) = x* + α (x_c − x*) (`ENOMOTO_T_MIP_MPSEP_ALPHA`、既定 0.5) で分離する (行の活動量はその点から計算する)。
    ///   x(α) を切る候補がなければ x_c ← x(α) (Ben-Ameur・Neto の更新)。
    /// - 値に `l`: 足す点では軽い分離 (tableau 行・経路集約の始点を減らす)。
    /// - `ENOMOTO_T_MIP_MPSEP_START` (既定 0) ラウンド目から `ENOMOTO_T_MIP_MPSEP_ROUNDS` (既定 1000) ラウンドだけ。
    #[allow(clippy::too_many_arguments)]
    fn mpsep_extra(&mut self, f: &str, x: &[f64], round: usize, cands: &mut Vec<Candidate>, center: &mut Option<Vec<f64>>, center_tried: &mut bool, stats: &mut (usize, usize, usize, usize, usize, f64)) -> Vec<Vec<f64>> {
        let r0 = tunable!("ENOMOTO_T_MIP_MPSEP_START", 0usize, usize);
        let nr = tunable!("ENOMOTO_T_MIP_MPSEP_ROUNDS", 1000usize, usize);
        if round < r0 || round >= r0 + nr || self.time_up() {
            return Vec::new();
        }
        let t0 = std::time::Instant::now();
        let n = self.p.n;
        let light = f.contains('l');
        let n0 = cands.len();
        let mut pts: Vec<Vec<f64>> = Vec::new();
        let mut nmoved = 0usize;
        if f.contains('o') {
            let nv = super::dyncount_cuts::val(super::dyncount_cuts::MP_NV, tunable!("ENOMOTO_T_MIP_MPSEP_NV", 1usize, usize));
            let cap = tunable!("ENOMOTO_T_MIP_MPSEP_MOVE_SECS", (0.25 * self.root_lp_secs).clamp(0.01, 0.1), f64);
            let piv = tunable!("ENOMOTO_T_MIP_MPSEP_PIVOTS", 1000usize, usize);
            // 試作 `ENOMOTO_MIP_TIMEDEP` の `m`: 入れ替えの数で止める (時間は安全網)。今の時間の上限 (0.25 x 根の LP の秒) では、1 回の移動は
            // 10teams 20〜28、neos-960392 11〜17、neos-827175 14〜15、neos-3083819-nubu 13〜22 入れ替えで、根の LP の反復には比例しない
            // (入れ替え 1 回の重さが問題で 10〜100 倍違う)。初版の上限 max(125, 0.03 x 根の反復) は 58 問でこれらを約 2 倍遅くした
            // 試作 `ENOMOTO_MIP_TICKS` の `m` も同じ入れ替えの数の上限にする (手間の期限にした初版は、根の LP の秒から決めた上限を手間に
            // 直したため移動が長くなり、neos-960392 が 4 スレッドで根で解けなくなった: k58c で 1.9〜3.6 倍)
            // 試作 `ENOMOTO_MIP_TICKS` の `m` の別の形 (`ENOMOTO_T_MIP_TICKS_MPSEP_MOVE_FRAC` = f > 0、既定 0 = 使わない。12.11 節): 1 回の移動を、
            // 時間版と同じ式の手間の期限 clamp(f x 根の LP の手間, 1e7, 1e8) で止める (入れ替えの上限は時間版と同じ、時間は 1 秒の安全網)
            let tk_move = tunable!("ENOMOTO_T_MIP_TICKS_MPSEP_MOVE_FRAC", 0.0, f64);
            let mut tk_budget = (super::ticks_on('m') && tk_move > 0.0).then(|| (tk_move * self.root_lp_ticks).clamp(1e7, 1e8));
            let (cap, piv) = if tk_budget.is_some() {
                (tunable!("ENOMOTO_T_MIP_TIMEDEP_MPSEP_SAFE", 1.0, f64), piv)
            } else if super::timedep('m') || super::ticks_on('m') {
                let p0 = super::dyncount_cuts::val(super::dyncount_cuts::MP_P0, tunable!("ENOMOTO_T_MIP_TIMEDEP_MPSEP_P0", 8.0, f64));
                let c = tunable!("ENOMOTO_T_MIP_TIMEDEP_MPSEP_C", 0.0, f64);
                let k = p0.max(c * self.root_lp_iters as f64).ceil() as usize;
                // 1 スレッドの手間の時計 ([`super::solver::rr2_det`]) では、番人の秒と同じ量の手間で止め、壁時計はその 10 倍にする (netdiversion は
                // 入れ替えの前の用意だけで 1 秒を超え、毎回番人に当たっていた。analysis/wallclock_20261225)
                let safe = tunable!("ENOMOTO_T_MIP_TIMEDEP_MPSEP_SAFE", 1.0, f64);
                if super::solver::rr2_det() {
                    tk_budget = Some(safe * 1e9);
                }
                (if tk_budget.is_some() { super::solver::net_secs(10.0 * safe) } else { safe }, piv.min(k))
            } else {
                (cap, piv)
            };
            let mode = if f.contains('d') { 'd' } else if f.contains('r') { 'r' } else { 'f' };
            let dbg = f.contains('v') && self.params.verbose;
            for k in 0..nv {
                if self.time_up() {
                    break;
                }
                let seed = 7919 * (round as u64 + 1) + k as u64 + 1;
                let _tk_guard = tk_budget.map(crate::ticks::budget_guard);
                let (alt, _) = self.optface_alt_ext("mpsep", mode, seed, cap, piv, dbg);
                drop(_tk_guard);
                let Some(mut alt) = alt else { continue };
                let xa = alt.col_values();
                if xa.len() != n {
                    continue;
                }
                std::mem::swap(&mut self.lp, &mut alt);
                let mut cv = self.separate(&xa, light);
                std::mem::swap(&mut self.lp, &mut alt);
                cands.append(&mut cv);
                pts.push(xa);
                nmoved += 1;
            }
        }
        let mut io = false;
        if f.contains('c') || f.contains('a') {
            if center.is_none() && !*center_tried {
                *center_tried = true;
                let tl = if self.params.frac_tl().is_finite() { 0.03 * self.params.frac_tl() } else { 10.0 };
                let secs = tunable!("ENOMOTO_T_MIP_MPSEP_IPM_SECS", (3.0 * self.root_lp_secs).clamp(0.2, tl.max(0.2)), f64);
                let t1 = std::time::Instant::now();
                let dl = std::time::Instant::now() + std::time::Duration::from_secs_f64(secs);
                let dl = self.deadline.map_or(dl, |g| g.min(dl));
                let ip = self.lp.interior_point(!f.contains('c'), false, dl);
                *center = ip.map(|ip| ip.x).filter(|v| v.len() == n);
                if self.params.verbose {
                    let diff = center.as_ref().map_or(0, |c| (0..n).filter(|&j| (c[j] - x[j]).abs() > 1e-6).count());
                    let nfc = center.as_ref().map_or(0, |c| self.fractional(c).len());
                    eprintln!("MIP: mpsep: interior point ({}) {} in {:.3}s: {diff} columns differ from x*, {nfc} fractional (x*: {})", if f.contains('c') { "optimal face" } else { "analytic" }, if center.is_some() { "found" } else { "not found" }, t1.elapsed().as_secs_f64(), self.fractional(x).len());
                }
            }
            if let Some(xc) = center.clone() {
                let al = tunable!("ENOMOTO_T_MIP_MPSEP_ALPHA", 0.5, f64);
                let xm: Vec<f64> = (0..n).map(|j| x[j] + al * (xc[j] - x[j])).collect();
                let (rows, _) = self.sep_lp_rows();
                let act: Vec<f64> = rows.iter().map(|r| r.iter().map(|&(j, a)| a * xm[j]).sum()).collect();
                self.sep.sep_act_override = Some(act);
                let mut cv = self.separate(&xm, light);
                self.sep.sep_act_override = None;
                let viol = cv.iter().any(|c| c.coefs.iter().map(|(j, a)| a * xm[j]).sum::<f64>() - c.rhs > 1e-6 * (1.0 + c.rhs.abs()));
                if !viol {
                    *center = Some(xm.clone());
                }
                cands.append(&mut cv);
                pts.push(xm);
                io = true;
            }
        }
        let secs = t0.elapsed().as_secs_f64();
        if !pts.is_empty() {
            stats.0 += 1;
            stats.1 += pts.len();
            stats.2 += cands.len() - n0;
        }
        stats.5 += secs;
        if self.params.verbose && f.contains('v') {
            eprintln!("MIP: cut round {round}: mpsep: {nmoved} moved vertices, in-out {io}, +{} candidates ({:.3}s)", cands.len() - n0, secs);
        }
        pts
    }

    /// 根の分離 (退化に強い形、`ENOMOTO_MIP_FACE_SEP`)。LP が双対退化している (非基底で被約費用が 0 の列がある) と
    /// 最適解の集合 (最適面) に頂点が多く、どの頂点に着くかは DSE 重みなど解き方の履歴で変わる。カットは着いた頂点から
    /// 作るので、頂点が変わるとカットも根の下界も変わり、また 1 つの頂点だけを切っても LP は同じ目的値の別の頂点へ移るだけで
    /// 下界が動かない。そこで最適面の上で決まった頂点を選んで分離する:
    /// 被約費用が 0 でない非基底列を今の値に固定した LP (の複製) を、費用 c + ε c2 で解き直す (ε c2 は小さいので
    /// 主の目的値は変わらず、最適面の中で c2 が最小の頂点に移る)。モード:
    /// - `canon`: c2 は列ごとに決まった擬似乱数。その頂点だけで分離する (着いた頂点によらず同じ点から分離する)
    /// - `both`: c2 は同じ擬似乱数。今の頂点と面の頂点の両方で分離して候補を合わせる
    /// - `int`: c2 は分数の整数列を近い整数の側へ押す向き。両方で分離する
    /// 面の頂点の真の目的値が今の値から離れたら (ε が大きすぎた) 今の頂点だけで分離する。
    /// 既定は `int` (`off` で使わない)。40 問 (DSE 重みを全ての LP で引き継ぐ既定のもとで): 使わない 18 問 28.07、
    /// `int` 19 問 27.04 (misc07 時間切れ -> 40.9 秒、neos5 時間切れ -> 59.5 秒、mik-250 42.4 -> 16.9 秒、nw04 20.5 -> 8.7 秒、
    /// rout 57.8 秒 -> 時間切れ)、`canon` 17 問 27.66。既定は `int2` (同時に測った `int` 18 問 27.94 に対し 20 問 27.70:
    /// rout 時間切れ -> 31.2 秒、neos5 時間切れ -> 53.2 秒、misc07 39.6 -> 54.1 秒)
    fn separate_face(&mut self, x: &[f64], light: bool) -> Vec<Candidate> {
        let (mut a, mut b) = self.separate_face_split(x, light);
        a.append(&mut b);
        a
    }

    /// [`Self::separate_face`] の候補を、今の頂点からのもの と 面の頂点からのもの に分けて返す。
    fn separate_face_split(&mut self, x: &[f64], light: bool) -> (Vec<Candidate>, Vec<Candidate>) {
        // `ENOMOTO_MIP_FACEEFF` ([`faceeff_on`]、既定): 前のラウンドで面の頂点の分離の効率が今の頂点の分離より低かったら、このループではもうしない
        if faceeff_on() && self.sep.face_off_loop && !self.params.submip {
            return (self.separate(x, light), Vec::new());
        }
        if crate::simplex::slope_intercept_dual::mip_profile() == 1 {
            return (self.separate(x, light), Vec::new());
        }
        if CUT_EXTENDED.with(|c| c.get()) && !self.params.submip {
            return (self.separate(x, light), Vec::new());
        }
        // 試作 (inv/gfrsplit-20261021): `ENOMOTO_MIP_FACE_SEP_BG=off` なら背景のカットの求解 (`CUT_JOB`) だけ面の頂点の分離を止める
        // (根の手前のカット・ヒューリスティクスの経路は既定のまま)。`ENOMOTO_MIP_GR_AUTO=2` なら一般整数の列がある問題だけ止める
        // (G が働く問題。mzzv42z は G と面の分離を止めることの両方で根の RENS が崩れなくなる)
        let in_bg = self.snap.is_some() && super::solver::CUT_JOB.with(|j| j.borrow().is_some());
        if in_bg && env_str!("ENOMOTO_MIP_FACE_SEP_BG") == Some("off") {
            return (self.separate(x, light), Vec::new());
        }
        if super::gr_auto_face_off() && super::implbd_genint_for(&self.p.is_int, &self.p.col_lo, &self.p.col_up) {
            return (self.separate(x, light), Vec::new());
        }
        // `ENOMOTO_MIP_FACE_SEP_FC=off` (2026-10-21 から既定。`=on` で止めない): 固定費用ネットワーク型 (根のカット選択を緩める問題) では面の頂点の分離を止める。
        // mc11: 止めると根の手前のカットが 2.6 -> 1.1〜1.5 秒で 11069 (止めなければ 11108) に着き、背景のカットが 23 -> 50〜56
        // ラウンド回って 11455 -> 11672〜11674 (最適 11689) になり 60 秒で解ける (背景のカットだけ止めても 11549〜11604 で解けない)
        // `ENOMOTO_T_MIP_FACE_SEP_FC_MAXCOLS` (既定 5000): 列 (前処理の後) がこの数を超える問題では止めない。
        // h80x6320d (12640 列) では F で根の頂点が変わると根の RINS が 9 回中 5 回 6644.8 しか出さず (既定は 6 回とも
        // 6388〜6418)、最初の再スタートで固まる列が 4473〜5126 -> 996 本になって 2 回目の再スタートが要り 54〜60 秒かかる
        // (analysis/qf_narrow_20261021.md)。mc11 は 3034 列
        if self.smat.fc_network && env_str!("ENOMOTO_MIP_FACE_SEP_FC") != Some("on") && self.n_line() <= tunable!("ENOMOTO_T_MIP_FACE_SEP_FC_MAXCOLS", 5000usize, usize) {
            return (self.separate(x, light), Vec::new());
        }
        // `ENOMOTO_MIP_CUT_AGG` の `f` は、列が行の `ENOMOTO_T_MIP_CUT_AGG_F_MAX_COLS_PER_ROW` 倍 (既定 100) を超える問題では使わない:
        // nw04 (36 行・87482 列) は面の頂点のカットで根を 4 ラウンドで閉じ (8 秒)、止めると 8 ラウンドで 16776 止まり (22 秒)。
        // h80x6320d・drayage-100-23・10teams は止めると速くなる (analysis/cand9bisect_20261024.md)
        let agg_face_off = self.cut_agg_has('f') && (self.p.n_full() as f64) <= tunable!("ENOMOTO_T_MIP_CUT_AGG_F_MAX_COLS_PER_ROW", 100.0, f64) * self.p.m.max(1) as f64;
        if agg_face_off {
            return (self.separate(x, light), Vec::new());
        }
        let mode = match env_str!("ENOMOTO_MIP_FACE_SEP") {
            Some(m) if m == "off" => return (self.separate(x, light), Vec::new()),
            Some(m) if !self.params.submip => m,
            None if !self.params.submip => "int2",
            _ => return (self.separate(x, light), Vec::new()),
        };
        let t_prep0 = std::time::Instant::now();
        self.sep.face_pts.clear();
        let p = self.p;
        let n = p.n;
        let d = self.lp.reduced_costs();
        let b = self.lp.basis();
        let cmax = p.cost.iter().fold(0.0f64, |m, c| m.max(c.abs())).max(1.0);
        let mut face = self.lp.clone();
        let mut ndeg = 0usize;
        for j in 0..n {
            if b.col[j] == VarStatus::Basic {
                continue;
            }
            let (l, u) = face.col_bounds(j);
            if l == u {
                continue;
            }
            if d[j].abs() > 1e-7 * (1.0 + p.cost[j].abs()) {
                face.set_col_bounds(j, x[j], x[j]);
            } else {
                ndeg += 1;
            }
        }
        // `ENOMOTO_MIP_FACE_BASIS`: 双対値が 0 で非基底の行 (スラック) による退化も数え、面の LP で点が動かなくても
        // 基底が変わっていればその基底で分離する (主退化で最適基底が複数ある場合。tableau 行が変わるので別のカットが出る)
        // 40 問 (`int2` のもとで): 使わない 20 問 27.89、使う 18 問 28.07 (misc07 57.3 -> 45.6 秒だが、neos5・neos-860300 が
        // 時間切れ、nw04 10.5 -> 16.4 秒)。既定では使わない
        let face_basis = env_str!("ENOMOTO_MIP_FACE_BASIS").is_some();
        if face_basis {
            let y = self.lp.row_duals();
            for i in 0..b.row.len() {
                if b.row[i] != VarStatus::Basic && y[i].abs() <= 1e-9 {
                    ndeg += 1;
                }
            }
        }
        if ndeg == 0 {
            return (self.separate(x, light), Vec::new());
        }
        let eps = tunable!("ENOMOTO_T_MIP_FACE_EPS", 1e-5, f64) * cmax;
        let hash = |j: usize| -> f64 {
            let mut h = (j as u64).wrapping_mul(0x9E37_79B9_7F4A_7C15) ^ 0xD1B5_4A32_D192_ED03;
            h ^= h >> 31;
            h = h.wrapping_mul(0xBF58_476D_1CE4_E5B9);
            h ^= h >> 29;
            (h >> 11) as f64 / (1u64 << 53) as f64 * 2.0 - 1.0
        };
        // 副目的の向き (`int2`: 近い整数の側へ押す頂点と、遠い側へ押す頂点の 2 つ)
        let near: Vec<f64> = (0..n)
            .map(|j| {
                let f = x[j] - x[j].floor();
                if self.smat.cut_int[j] && f > 1e-6 && f < 1.0 - 1e-6 {
                    if f < 0.5 { 1.0 } else { -1.0 }
                } else {
                    0.0
                }
            })
            .collect();
        let dirs: Vec<Vec<f64>> = match mode {
            "int" => vec![near],
            "int2" => {
                let far: Vec<f64> = near.iter().map(|v| -v).collect();
                vec![near, far]
            }
            _ => vec![(0..n).map(hash).collect()],
        };
        let z0: f64 = (0..n).map(|j| p.cost[j] * x[j]).sum();
        self.sep.tab_memo.clear();
        self.sep.tab_memo_mode = 1;
        let prof = sepprof::on() && !self.params.submip;
        if prof {
            sepprof::add(sepprof::T_FACE_PREP, t_prep0.elapsed().as_secs_f64());
        }
        let cands = if mode == "canon" { Vec::new() } else { self.separate(x, light) };
        self.sep.tab_memo_mode = 2;
        let t_face0 = std::time::Instant::now();
        let tk_face0 = faceeff_clock();
        let mut fcands: Vec<Candidate> = Vec::new();
        let mut used = 0usize;
        // 面の LP 1 回の時間の上限 (カットを加えた LP と同じ、全体の 2%、最低 1 秒)。neos-3656078-kumeu・neos-933966 では
        // 根の最初のラウンドの面の LP が数値的に破綻して解き直しを繰り返し、残り時間 (50 秒以上) を使い切っていた
        let cap = if self.params.frac_tl().is_finite() { (self.cut_lp_time_frac() * self.params.frac_tl()).max(1.0) } else { f64::INFINITY };
        for c2 in &dirs {
            let t_fl0 = std::time::Instant::now();
            let mut f2 = face.clone();
            let cost2: Vec<f64> = (0..n).map(|j| p.cost[j] + eps * c2[j]).collect();
            f2.set_costs(&cost2);
            // 1 スレッドでは上限を手間で数える ([`super::solver::det1t_nonet`]、カットを加えた LP の `LPCAPTICK` と同じ)
            let face_tick = cap.is_finite() && super::solver::det1t_nonet();
            let _budget = face_tick.then(|| crate::ticks::budget_guard(cap * 1e9));
            let deadline = if cap.is_finite() && !face_tick {
                Some(self.deadline_in(cap))
            } else {
                self.deadline
            };
            let st = f2.solve(&SolveLimits { iteration_limit: if light { (p.m + n) as u64 + 100 } else { 10 * (p.m + n) as u64 + 1000 }, cutoff: f64::INFINITY, deadline });
            if prof {
                sepprof::add(sepprof::T_FACE_LP, t_fl0.elapsed().as_secs_f64());
                sepprof::PROF.with(|pp| pp.borrow_mut().face_solves += 1);
            }
            if st != LpStatus::Optimal {
                continue;
            }
            let xv = f2.col_values();
            let zv: f64 = (0..n).map(|j| p.cost[j] * xv[j]).sum();
            let moved = (0..n).filter(|&j| (xv[j] - x[j]).abs() > 1e-6).count();
            if env_str!("ENOMOTO_MIP_DEBUG_FACE").is_some() {
                eprintln!("FACE: degenerate nonbasic {ndeg}, moved {moved} cols, obj {z0:.9} -> {zv:.9}, frac {} -> {}", self.fractional(x).len(), self.fractional(&xv).len());
            }
            if zv > z0 + 1e-7 * (1.0 + z0.abs()) {
                continue;
            }
            if moved == 0 {
                // 点は同じ。基底が変わっていればその基底で分離する (`ENOMOTO_MIP_FACE_BASIS`)
                let fb = f2.basis();
                let same = fb.col.iter().zip(&b.col).all(|(u, v)| (*u == VarStatus::Basic) == (*v == VarStatus::Basic))
                    && fb.row.iter().zip(&b.row).all(|(u, v)| (*u == VarStatus::Basic) == (*v == VarStatus::Basic));
                if !face_basis || same {
                    continue;
                }
            }
            // `ENOMOTO_MIP_FACE_LIGHT`: 面の頂点では軽い分離 (経路集約の始点・tableau 行を減らす) にする
            let lt = light || env_str!("ENOMOTO_MIP_FACE_LIGHT").is_some();
            std::mem::swap(&mut self.lp, &mut f2);
            sepprof::AT_FACE.with(|c| c.set(true));
            let mut cv = self.separate(&xv, lt);
            sepprof::AT_FACE.with(|c| c.set(false));
            std::mem::swap(&mut self.lp, &mut f2);
            if prof {
                sepprof::PROF.with(|pp| pp.borrow_mut().face_used += 1);
            }
            fcands.append(&mut cv);
            used += 1;
            if cutrobust_mode().is_some() {
                self.sep.face_pts.push(xv.clone());
            }
        }
        self.sep.tab_memo_mode = 0;
        self.sstat.face_secs += t_face0.elapsed().as_secs_f64();
        self.sstat.face_ticks += faceeff_clock() - tk_face0;
        self.sstat.face_used += used;
        if env_str!("ENOMOTO_MIP_DEBUG_FACE").is_some() {
            eprintln!("FACE tab memo: checked {} rows, same as at the current vertex {}", self.sstat.tab_memo_stats.0, self.sstat.tab_memo_stats.1);
        }
        if mode == "canon" && used == 0 {
            return (self.separate(x, light), Vec::new());
        }
        (cands, fcands)
    }

    /// [`fixed_charge_network`] の判定 (`ENOMOTO_MIP_SEPA_MCF=auto` 用。問題ごとに一度だけ数える)
    fn mcf_fc_network(&mut self) -> bool {
        *self.smat.mcf_fc.get_or_insert_with(|| fixed_charge_network(self.p))
    }

    /// 多品種フローの網 ([`super::mcf::extract`]、最初に呼ばれたときに一度だけ探す)。`ENOMOTO_MIP_DEBUG_MCF` で検出の結果を出す
    pub(super) fn mcf_networks(&mut self) -> std::sync::Arc<Vec<super::mcf::McfNetwork>> {
        if let Some(nets) = &self.smat.mcf_nets {
            return nets.clone();
        }
        // 試作 `ENOMOTO_MIP_DEPDROP=s`: 前処理の最後に探した網 ([`super::solver::depdrop_struct`]。行の番号は今の問題のもの、消した等式は m 以降)
        if let Some(pre) = self.p.mcf_pre() {
            let nets = std::sync::Arc::new(pre.nets_for(self.p.m));
            self.smat.mcf_nets = Some(nets.clone());
            return nets;
        }
        let t0 = std::time::Instant::now();
        // 試作 `ENOMOTO_MIP_DEPDROP` の `c`: 消した従属な等式を行の後ろ (番号 p.m 以降) に足した問題で網を探す。網の節点の流量保存の行が
        // 1 本でも欠けると検出は 'inconsistent' で失敗する (nu25-pr12: 81 品種それぞれの 1 本、analysis/nodewarm_20261129 の 13 節)
        // 求解の期限を、網の検出の中でも見る ([`super::mcf::extract`] は期限を過ぎると網なしで抜け、fail 'deadline' を返す)
        let dl = sep_deadline(self.deadline);
        let (nets, st) = crate::cancel::with_deadline(dl, || match self.smat.depdrop_aux.as_deref() {
            Some(aux) => {
                let p = self.p;
                let aug = super::MipProblem::from_rows(
                    p.col_lo.clone(),
                    p.col_up.clone(),
                    p.cost.clone(),
                    p.offset,
                    p.sense_sign,
                    p.is_int.clone(),
                    p.rows.iter().cloned().chain(aux.iter().map(|(r, _)| r.clone())).collect::<Vec<_>>(),
                    p.row_lo.iter().copied().chain(aux.iter().map(|&(_, b)| b)).collect(),
                    p.row_up.iter().copied().chain(aux.iter().map(|&(_, b)| b)).collect(),
                );
                super::mcf::extract(&aug)
            }
            None => super::mcf::extract(self.p),
        });
        if env_str!("ENOMOTO_MIP_DEBUG_MCF").is_some() || env_str!("ENOMOTO_MIP_LOG").is_some() {
            let desc: Vec<String> = nets.iter().map(|g| format!("{}n/{}a({}uncap)/{}k{}", g.nnodes, g.narcs(), g.nuncap, g.ncom, if g.directed { "" } else { "/undir" })).collect();
            eprintln!(
                "MCF detect: rows {} cols {} | flow cands {} flow rows {} commodities {} cap cands {} arcs {} nodes {} incons {:.2} {} | fail '{}' | networks [{}] fc_network {} | repaired {} (base fail '{}') | hidden {} nets {} nodes, incons dropped {} | {:.3}s",
                self.p.m,
                self.p.n,
                st.flowcands,
                st.flowrows,
                st.commodities,
                st.capcands,
                st.arcs,
                st.nodes,
                st.inconsistencies,
                if st.directed { "directed" } else { "undirected" },
                st.fail,
                desc.join(" "),
                fixed_charge_network(self.p),
                st.repaired,
                st.base_fail,
                st.hidden,
                st.hidden_nodes,
                st.incons_dropped,
                t0.elapsed().as_secs_f64()
            );
        }
        let nets = std::sync::Arc::new(nets);
        // 期限で途中で抜けた検出は控えない (次に呼ばれたら探し直す)
        if st.fail != "deadline" {
            self.smat.mcf_nets = Some(nets.clone());
        }
        nets
    }

    /// [`Self::separate`] で使う LP の行の写しと、(`ENOMOTO_MIP_SEP_NO_ROWCLONE` なら) 行ごとの整数の行の印。既定では毎回
    /// すべての行を複製し、印は `None` (呼び出し側が数える)
    fn sep_lp_rows(&mut self) -> (std::sync::Arc<Vec<Vec<(usize, f64)>>>, Option<std::sync::Arc<Vec<bool>>>) {
        let mr = self.lp.num_rows();
        let key = if env_str!("ENOMOTO_MIP_SEP_NO_ROWCLONE").is_some() { self.lp.matrix_key() } else { None };
        let Some(key) = key else {
            return (std::sync::Arc::new((0..mr).map(|i| self.lp.row(i)).collect()), None);
        };
        if let Some(c) = &self.smat.sep_rows_cache {
            if c.key == key && c.rows.len() == mr && c.cut_int == self.smat.cut_int {
                return (c.rows.clone(), Some(c.integral.clone()));
            }
        }
        let rows: Vec<Vec<(usize, f64)>> = (0..mr).map(|i| self.lp.row(i)).collect();
        let integral: Vec<bool> = rows.iter().map(|r| r.iter().all(|&(j, a)| self.smat.cut_int[j] && (a - a.round()).abs() <= 1e-9)).collect();
        let (rows, integral) = (std::sync::Arc::new(rows), std::sync::Arc::new(integral));
        self.smat.sep_rows_cache = Some(SepRowsCache { key, rows: rows.clone(), cut_int: self.smat.cut_int.clone(), integral: integral.clone() });
        (rows, Some(integral))
    }

    /// 試作 `ENOMOTO_MIP_PSPLIT`: 比べの時間を丸ごと上限から外した所で呼ぶ (中で使った分を二重に引かない)
    fn psplit_cap_reset(&mut self) {
        if let Some(st) = self.smat.psplit.as_mut() {
            st.cap_used = 0.0;
        }
    }

    fn separate(&mut self, x: &[f64], light: bool) -> Vec<Candidate> {
        let _tk = crate::mip::tkscan::span("separate");
        PATHDIAG_LIGHT.with(|c| c.set(light));
        let mut lap = std::time::Instant::now();
        // 試作 `ENOMOTO_MIP_HNFCUT`: 合同式の表を分離の間だけ置く ([`super::hnfcut`])
        let _hnfcut = if super::hnfcut::on() { super::hnfcut::Guard::new(super::hnfcut::state_for(self.dom.cong.clone(), 'a')) } else { super::hnfcut::Guard::none() };
        // 試作 `ENOMOTO_MIP_CUTCLQ`・`ENOMOTO_MIP_GUBCOVER`: クリークのグラフ (クリークのカットと同じもの、作ってあれば) と 0-1 列の印を分離の間だけ置く
        // (グラフはクリークのカットが根で一度だけ作るものを使う。まだなければここで作る)
        let _cutclq = super::cutclq::Guard::new(if super::cutclq::table_on() {
            let g = self.clique_graph_get();
            let p = self.p;
            Some((g, std::sync::Arc::new((0..p.n).map(|j| p.is_int[j] && self.dom.global_lo[j] == 0.0 && self.dom.global_up[j] == 1.0).collect::<Vec<bool>>())))
        } else {
            None
        });
        if let (true, Some(t)) = (super::hnfcut::on() && !self.params.submip, self.dom.cong.as_deref()) {
            super::hnfcut::note_lp_point(t, x, &self.dom.global_lo, &self.dom.global_up);
        }
        let fidx = if sepprof::AT_FACE.with(|c| c.get()) { 1 } else { 0 };
        let src_off = if fidx == 1 { sepprof::SRC_FACE } else { 0 };
        let tag = |cands: &mut [Candidate], src: u8| {
            if super::cuts::mir2::recording() {
                super::cuts::mir2::tag(src);
            }
            for c in cands.iter_mut() {
                c.src = src + src_off;
            }
        };
        let p = self.p;
        let n = p.n;
        let mr = self.lp.num_rows();
        // 変数: 構造変数 0..n と、LP 行の活動量 n..n+mr
        // `ENOMOTO_MIP_SEP_NO_ROWCLONE`: 行の写しと整数の行の印を使い回す ([`SepRowsCache`])
        let (lp_rows_rc, row_integral) = self.sep_lp_rows();
        let lp_rows: &[Vec<(usize, f64)>] = &lp_rows_rc;
        // 試作 `ENOMOTO_MIP_OBJSTEPCUT` ([`objstepcut_mode`]): 外側の根 (裏のカット・サブ MIP・ノードを除く) で、目的の刻みの行 Σ k_j x_j ≥ lk
        let objstep = objstepcut_mode().filter(|_| !light && !self.params.submip && self.snap.is_none() && self.nodes <= 1).and_then(|m| self.objstep_row().map(|r| (m, r)));
        let lp_rows_ext: Vec<Vec<(usize, f64)>>;
        let lp_rows: &[Vec<(usize, f64)>] = match &objstep {
            Some(('b', (row, _, _))) => {
                lp_rows_ext = lp_rows.iter().cloned().chain(std::iter::once(row.clone())).collect();
                &lp_rows_ext
            }
            _ => lp_rows,
        };
        // 診断 `ENOMOTO_MIP_LC_DEBUG` (analysis/rootgap_20261121/wrong_roci): デバッグ解に LP の行の活動量を足して大域の置き場に置く
        if self.dbg_on && env_str!("ENOMOTO_MIP_LC_DEBUG").is_some() {
            if let Some(xd) = super::solver::DEBUG_SOL.with(|d| d.borrow().clone()) {
                let mut ext = xd.clone();
                ext.extend(lp_rows.iter().map(|r| r.iter().map(|&(j, a)| a * xd[j]).sum::<f64>()));
                if let Ok(mut g) = super::cuts::LC_DEBUG_X.lock() {
                    *g = Some(ext);
                }
            }
        }
        // 手間の単位 ([`crate::ticks`]): 分離の 1 回 = LP の行の非零 + 行 + 列
        crate::ticks::add(crate::ticks::SEP, (lp_rows.iter().map(|r| r.len()).sum::<usize>() + mr + n) as u64);
        // 試作 `ENOMOTO_MIP_MPSEP` の in-out の点 (LP の頂点でない点) では、その点での行の活動量を使う
        let act = match self.sep.sep_act_override.take() {
            Some(a) if a.len() == mr => a,
            _ => self.lp.row_activities(),
        };
        // カットは木全体で有効にするため、大域的な境界から作る (`ENOMOTO_MIP_LOCALCUT` の局所の分離 (`sep_local`) では今のノードの境界から作り、
        // そのノードだけで使う)
        let mut lo = if self.sep.sep_local { self.dom.lo.clone() } else { self.dom.global_lo.clone() };
        let mut up = if self.sep.sep_local { self.dom.up.clone() } else { self.dom.global_up.clone() };
        let mut is_int = self.smat.cut_int.clone();
        // 暗黙の整数列の境界も整数に丸める (整数列は丸め済み)
        for j in 0..n {
            if is_int[j] && !p.is_int[j] {
                lo[j] = super::problem::int_lo(lo[j]);
                up[j] = super::problem::int_up(up[j]);
            }
        }
        if !light && !self.params.submip && self.snap.is_none() && env_str!("ENOMOTO_MIP_PATHVAR").is_some() {
            PATHDIAG_ROOT_GB.with(|c| *c.borrow_mut() = Some((lo[..n].to_vec(), up[..n].to_vec())));
        }
        // 試作 `ENOMOTO_MIP_SEP_ROUND_IMPLINT=1` (既定では使わない。analysis/slowm_20261119 の 7.1 節): 分離器に渡す大域の境界も、暗黙の整数列だけ
        // 同じく丸めたものにする。正しさに要るのは `finish_cut` の係数の締めだけで、それは `ENOMOTO_MIP_TIGHTEN_INTBOUND` (既定) が受け持つ
        // (ゼロ半分は整数でない境界の列を自分で外す。ほかはどんな正しい境界でも妥当)。丸めはカットを変えるだけで、P で約 2% 遅かった
        let round_sep = env_str!("ENOMOTO_MIP_SEP_ROUND_IMPLINT").is_some_and(|v| v != "0");
        let (sglo, sgup): (Vec<f64>, Vec<f64>) = if round_sep || self.sep.sep_local { (lo.clone(), up.clone()) } else { (self.dom.global_lo.clone(), self.dom.global_up.clone()) };
        let mut xv = x.to_vec();
        for i in 0..mr {
            let (l, u) = self.lp.row_bounds(i);
            let integral = match &row_integral {
                Some(v) => v[i],
                None => lp_rows[i].iter().all(|&(j, a)| self.smat.cut_int[j] && (a - a.round()).abs() <= 1e-9),
            };
            let (integral, l, u) = integral_row_sides(integral, &lp_rows[i], l, u, &lo[..n], &up[..n]);
            lo.push(l);
            up.push(u);
            is_int.push(integral);
            xv.push(act[i]);
        }
        // `ENOMOTO_MIP_OBJSTEPCUT=b`: 足した行 (添字 mr) の活動量の変数 n + mr (整数、下限 lk・上限なし)。LP の点では下限を割る
        if let Some(('b', (_, lk, zk))) = &objstep {
            lo.push(*lk);
            up.push(f64::INFINITY);
            is_int.push(true);
            xv.push(*zk);
        }
        if self.smat.vbounds.is_none() {
            // 前処理の最後に作った変数上下限 ([`MipProblem::pre`]) があればそれを写す (無ければ (サブ MIP など) ここで作る。同じ p の行から作るので同じもの)
            let mut vbs = match p.pre.as_ref().and_then(|s| s.vb.as_ref()) {
                Some(vb) => (**vb).clone(),
                None => VarBounds::from_rows(n, &p.is_int, &p.rows, &p.row_lo, &p.row_up),
            };
            // 試作 `ENOMOTO_MIP_INTVUB`: 一般整数列と 0-1 列の変数上下限も集める (`ENOMOTO_MIP_INTVUB_IMPL` ならプロービングの含意も)
            if vb_rowimpl() {
                let added = vbs.add_row_implied(&p.is_int, &sglo[..n], &sgup[..n], &p.rows, &p.row_lo, &p.row_up);
                if self.params.verbose && !self.params.submip {
                    eprintln!("MIP: VB_ROWIMPL: {added} variable bounds from single rows (restart {})", self.params.restarts);
                }
            }
            if super::cuts::intvub_mode() > 0 || mushagg_mode().is_some() {
                let implied: &[(u32, bool, u32, bool, f64)] = if env_str!("ENOMOTO_MIP_INTVUB_IMPL").is_some() { &p.implied_bounds } else { &[] };
                vbs.add_int_vbs(&self.smat.cut_int[..n], &sglo[..n], &sgup[..n], &p.rows, &p.row_lo, &p.row_up, implied);
                if env_str!("ENOMOTO_MIP_INTVUB_LOG").is_some() && !self.params.submip {
                    let (nu, nl) = (vbs.ivub.iter().map(|v| v.len()).sum::<usize>(), vbs.ivlb.iter().map(|v| v.len()).sum::<usize>());
                    let ncol = vbs.ivub.iter().zip(&vbs.ivlb).filter(|(a, b)| !a.is_empty() || !b.is_empty()).count();
                    eprintln!("INTVUB: {nu} vub, {nl} vlb on {ncol} integer columns (implied {})", implied.len());
                }
            }
            self.smat.vbounds = Some(std::sync::Arc::new(vbs));
        }
        // 試作 `ENOMOTO_MIP_VB_IMPL` (既定では使わない、analysis/slow2_20261117): プロービングの含意 `y = v ⇒ x_k <= b` / `x_k >= b`
        // (`p.implied_bounds`、y は 0-1 列、x_k は連続列で大域的な境界が有限) を連続列の変数上下限 (VUB/VLB) にも足す (HiGHS は
        // プロービングで学んだ変数上下限 (`HighsImplications` の vubs/vlbs) を `HighsTransformedLp` の境界の置き換えに使う)。
        // 上限 U の列で y = 1 ⇒ x <= b なら x <= (b - U) y + U、y = 0 ⇒ x <= b なら x <= (U - b) y + b (下限も同じ形)。
        // unitcal_7 では同じ LP 解で作った経路のカットの LP の伸びが HiGHS の 1/2〜1/3 で、HiGHS のカットは 0-1 列が 1 本あたり 1.3〜1.6 本多い。
        // 値に `r` を含めば外側の根 (ノードの分離でなく、ノード数 1 以下) でだけ使う。`ENOMOTO_T_MIP_VB_IMPL_MINREL` = τ (既定 0) なら、
        // 締め幅 |境界 - b| が列の幅 (U - L、有限のとき) の τ 倍以上の含意だけを使う
        // `t` (analysis/vbimpl_20261122): 外側の根では全部使い、その最後の分離の LP 解を控える。木 (ノードの分離・写しから解く従) では、
        // 控えた根の LP 解で張り付いていた (余裕が経路の集約と同じ許容誤差 `PATHH_FEASTOL` (1e-6) 以内の) 含意の変数上下限だけを足す (新しい閾値なし)
        let vb_impl_mode = env_str!("ENOMOTO_MIP_VB_IMPL").filter(|v| *v != "0");
        let vb_at_root = !light && self.nodes <= 1 && self.snap.is_none();
        let use_impl = vb_impl_mode.is_some_and(|m| !m.contains('r') || vb_at_root);
        let vb_tight = vb_impl_mode.is_some_and(|m| m.contains('t'));
        if use_impl && self.smat.vbounds_impl.is_none() {
            let mut vbs: VarBounds = (**self.smat.vbounds.as_ref().unwrap()).clone();
            let cap = tunable!("ENOMOTO_T_MIP_VB_IMPL_MAX", 8usize, usize);
            let minrel = tunable!("ENOMOTO_T_MIP_VB_IMPL_MINREL", 0.0, f64);
            let (glo, gup) = (&sglo, &sgup);
            let mut added = 0usize;
            for &(y, v, k, upper, b) in &p.implied_bounds {
                let (y, k) = (y as usize, k as usize);
                if k >= n || y >= n || p.is_int[k] || !p.is_int[y] || glo[y] != 0.0 || gup[y] != 1.0 {
                    continue;
                }
                let bound = if upper { gup[k] } else { glo[k] };
                if !bound.is_finite() || (upper && b >= bound - 1e-9) || (!upper && b <= bound + 1e-9) {
                    continue;
                }
                let width = gup[k] - glo[k];
                if minrel > 0.0 && width.is_finite() && (bound - b).abs() < minrel * width {
                    continue;
                }
                let (d, e) = if v { (b - bound, bound) } else { (bound - b, b) };
                let list = if upper { &mut vbs.vub[k] } else { &mut vbs.vlb[k] };
                if list.len() < cap && !list.iter().any(|&(yy, dd, ee)| yy == y && (dd - d).abs() <= 1e-9 && (ee - e).abs() <= 1e-9) {
                    list.push((y, d, e));
                    added += 1;
                    if vb_tight {
                        self.smat.vb_impl_added.push((k, upper, y, d, e));
                    }
                }
            }
            if self.params.verbose && !self.params.submip {
                eprintln!("MIP: VB_IMPL: {added} variable bounds from {} probing implications (mode {}, min rel {minrel})", p.implied_bounds.len(), vb_impl_mode.unwrap_or(""));
            }
            self.smat.vbounds_impl = Some(std::sync::Arc::new(vbs));
        }
        let vb = if use_impl { self.smat.vbounds_impl.clone() } else { self.smat.vbounds.clone() };
        let vb = if vb_tight && use_impl {
            if vb_at_root {
                self.smat.vb_impl_rootx = Some(std::sync::Arc::new(xv[..n].to_vec()));
                vb
            } else if let Some(rx) = self.smat.vb_impl_rootx.clone().filter(|rx| rx.len() == n) {
                if self.smat.vbounds_impl_tree.is_none() {
                    let mut vbs: VarBounds = (**self.smat.vbounds.as_ref().unwrap()).clone();
                    let tol = PATHH_FEASTOL;
                    let mut kept = 0usize;
                    for &(k, upper, y, d, e) in &self.smat.vb_impl_added {
                        let slack = if upper { d * rx[y] + e - rx[k] } else { rx[k] - d * rx[y] - e };
                        if slack <= tol {
                            if upper { vbs.vub[k].push((y, d, e)) } else { vbs.vlb[k].push((y, d, e)) }
                            kept += 1;
                        }
                    }
                    if self.params.verbose && !self.params.submip && self.snap.is_none() {
                        eprintln!("MIP: VB_IMPL t: {kept} of {} implied variable bounds tight at the root LP kept for the tree", self.smat.vb_impl_added.len());
                    }
                    self.smat.vbounds_impl_tree = Some(std::sync::Arc::new(vbs));
                }
                self.smat.vbounds_impl_tree.clone()
            } else {
                // 根の LP 解がない (根の分離を経ていない) なら含意は足さない
                self.smat.vbounds.clone()
            }
        } else {
            vb
        };
        // 試作 `ENOMOTO_MIP_VBCUT` ([`vbcut`])
        let vbc_here = !self.params.submip && (!vbcut('r') || vb_at_root);
        let (vbc_m, vbc_c) = (vbc_here && vbcut('m'), vbc_here && vbcut('c'));
        if (vbc_m || vbc_c) && self.smat.vbounds_ext.is_none() {
            let base = self.smat.vbounds.as_ref().unwrap();
            let verbose = self.params.verbose && !self.params.submip;
            let make = || {
                let mut v: VarBounds = (**base).clone();
                let t = std::time::Instant::now();
                let s = v.extend_all(&p.is_int, &self.smat.cut_int[..n], &sglo[..n], &sgup[..n], &p.rows, &p.row_lo, &p.row_up, &p.implied_bounds);
                if verbose {
                    eprintln!("MIP: VBCUT: {} variable bounds from single rows, {} from probing, {} on integer columns, {} dominated ({:.3}s, restart {})", s[0], s[1], s[2], s[3], t.elapsed().as_secs_f64(), self.params.restarts);
                }
                std::sync::Arc::new(v)
            };
            self.smat.vbounds_ext = Some(match p.pre.as_ref() {
                Some(s) => s.vbx.get_or_init(make).clone(),
                None => make(),
            });
        }
        let vb = if vbc_m { self.smat.vbounds_ext.clone() } else { vb };
        let vbc_rc: Option<Vec<f64>> = vbc_m.then(|| self.lp.reduced_costs());
        // 試作 `ENOMOTO_MIP_IMPLINT_TU2` の `a` ([`Solver::cut_imp`]): TU2 で足した暗に整数の列は連続の印に戻し、`imp` で渡す
        if !self.smat.cut_imp.is_empty() {
            for j in 0..n {
                if self.smat.cut_imp[j] {
                    is_int[j] = false;
                }
            }
        }
        let cut_imp = self.smat.cut_imp.clone();
        let imp = if cut_imp.is_empty() { None } else { Some(&cut_imp[..]) };
        let vars = CutVars { lo: &lo, up: &up, is_int: &is_int, x: &xv, vb: if env_str!("ENOMOTO_MIP_NO_VB").is_some() { None } else { vb.as_deref() }, imp, rc: vbc_rc.as_deref() };
        if super::cuts::mir2::recording() {
            super::cuts::mir2::keep(&vars, &lp_rows[..mr]);
        }
        // 試作 `ENOMOTO_MIP_TABSTAGE` ([`Self::tab_stage`]): 単体表の行だけの分離
        if let Some(b) = self.sep.tab_stage {
            return self.tab_stage_cands(&vars, &lp_rows[..mr], &sglo, &sgup, x, b);
        }
        // 試作 `ENOMOTO_MIP_HNFCUT` の `l`: 論理変数 (LP の行の活動量) の合同式を表に足す ([`super::hnfcut::extend_logicals`])
        if super::hnfcut::on() {
            super::hnfcut::extend_logicals(&lp_rows[..mr], &is_int, &lo, &up, n);
        }
        // 診断用 (`ENOMOTO_MIP_DEBUG_XFILE`): HiGHS の書き出し (`HIGHS_CUT_DUMP`) の LP 解で経路集約だけを試し、カットの数と
        // 効き目を表示する (前処理なし `ENOMOTO_MIP_NO_PRESOLVE` で、列の並びを HiGHS と揃えて使う)
        if let Some(f) = env_str!("ENOMOTO_MIP_DEBUG_XFILE") {
            if !self.sstat.debug_x_done && !self.params.submip {
                self.sstat.debug_x_done = true;
                let xh: Vec<f64> = std::fs::read_to_string(&f).unwrap().lines().filter(|l| l.starts_with("C ")).map(|l| l.split_whitespace().nth(4).unwrap().parse().unwrap()).collect();
                if xh.len() == n {
                    let mut xvh = xh.clone();
                    for row in lp_rows {
                        xvh.push(row.iter().map(|&(j, a)| a * xh[j]).sum());
                    }
                    let vars_h = CutVars { lo: &lo, up: &up, is_int: &is_int, x: &xvh, vb: vb.as_deref(), imp: None, rc: None };
                    let mut ch: Vec<Candidate> = Vec::new();
                    let mut push_h = |raw: Option<RawCut>, cands: &mut Vec<Candidate>, s: &Solver<L>| {
                        if let Some(raw) = raw {
                            if let Some(c) = finish_cut(raw, n, lp_rows, &s.smat.cut_int, &sglo, &sgup, &xh, None) {
                                cands.push(c);
                            }
                        }
                    };
                    if env_str!("ENOMOTO_MIP_PATH_OLD").is_none() {
                        self.path_aggregation_highs(&vars_h, lp_rows, &mut ch, &mut push_h);
                    } else {
                        self.path_aggregation(&vars_h, lp_rows, &mut ch, &mut push_h, usize::MAX);
                    }
                    let mut e: Vec<f64> = ch.iter().map(|c| c.efficacy).collect();
                    e.sort_by(|a, b| b.total_cmp(a));
                    let mean = e.iter().sum::<f64>() / e.len().max(1) as f64;
                    eprintln!(
                        "DEBUG_XFILE path cuts {} mean eff {:.4} max {:.4} top10 {:?} >0.1: {} >0.01: {}",
                        e.len(),
                        mean,
                        e.first().copied().unwrap_or(0.0),
                        e.iter().take(10).map(|v| (v * 1e4).round() / 1e4).collect::<Vec<_>>(),
                        e.iter().filter(|&&v| v > 0.1).count(),
                        e.iter().filter(|&&v| v > 0.01).count()
                    );
                } else {
                    eprintln!("DEBUG_XFILE: {} columns in the file, {} in the problem", xh.len(), n);
                }
            }
        }
        let mut cands: Vec<Candidate> = Vec::new();
        // 診断用: finish_cut に使った時間の累計 (秒)
        let t_finish = std::cell::Cell::new(0.0f64);
        let (n_raw, n_fin) = (std::cell::Cell::new(0usize), std::cell::Cell::new(0usize));
        // 診断 (`ENOMOTO_MIP_INTVUB_CHECK` とデバッグ解 `ENOMOTO_MIP_DEBUG_SOL`): 分離の候補をすべてデバッグ解で確かめ、切るものを数えて表示する
        // (LP に入れるカットだけを打ち切り値より良いときに確かめる既存の確かめより広い。大域的な境界がデバッグ解を含まなくなった後は
        // 境界の締め付けのせいで切ることもあるので、そのときは別に数える)
        let dbg_cand_check = self.dbg_on && env_str!("ENOMOTO_MIP_INTVUB_CHECK").is_some();
        let dbg_x: Option<Vec<f64>> = if dbg_cand_check { super::solver::DEBUG_SOL.with(|d| d.borrow().clone()) } else { None };
        let dbg_in_bounds = dbg_x.as_ref().is_some_and(|xd| (0..n).all(|j| xd[j] >= self.dom.global_lo[j] - 1e-6 && xd[j] <= self.dom.global_up[j] + 1e-6));
        let mut push = |raw: Option<RawCut>, cands: &mut Vec<Candidate>, s: &Solver<L>| {
            if let Some(raw) = raw {
                let t0 = std::time::Instant::now();
                n_raw.set(n_raw.get() + 1);
                // 診断 `ENOMOTO_MIP_LC_DEBUG`: 生のカット (行の活動量の変数を含む) のデバッグ解での値を、仕上げの前に取っておく
                let raw_dbg = if env_str!("ENOMOTO_MIP_LC_DEBUG").is_some() {
                    super::cuts::LC_DEBUG_X.lock().ok().and_then(|g| g.clone()).map(|xe| (raw.coefs.iter().map(|&(j, a)| a * xe[j]).sum::<f64>(), raw.rhs, raw.coefs.clone(), raw.kind))
                } else {
                    None
                };
                let fin = finish_cut(raw, n, lp_rows, &s.smat.cut_int, &sglo, &sgup, x, s.incumbent.as_ref().map(|(_, v)| v.as_slice()));
                if let (Some((ra, rr, rc, rk)), Some(c), Some(xd)) = (raw_dbg.as_ref(), fin.as_ref(), dbg_x.as_ref()) {
                    let act: f64 = c.coefs.iter().map(|(j, a)| a * xd[j]).sum();
                    if act > c.rhs + 1e-6 * (1.0 + c.rhs.abs()) {
                        eprintln!("LC_DEBUG: finished cut (kind {rk}) violated: {act:.6e} > {:.6e} (len {}); raw {ra:.6e} <= {rr:.6e}? {} (len {})", c.rhs, c.coefs.len(), *ra <= rr + 1e-6 * (1.0 + rr.abs()), rc.len());
                        eprintln!("LC_DEBUG:   raw {:?}", rc.iter().map(|&(j, a)| (j, a, if j < n { sglo[j] } else { f64::NAN }, if j < n { sgup[j] } else { f64::NAN })).collect::<Vec<_>>());
                        eprintln!("LC_DEBUG:   finished {:?}", c.coefs.to_vec());
                        for &(j, _) in rc.iter().filter(|&&(j, _)| j >= n) {
                            let row = &lp_rows[j - n];
                            let ract: f64 = row.iter().map(|&(k, a)| a * xd[k]).sum();
                            eprintln!("LC_DEBUG:   slack {j} = LP row {} (bounds [{}, {}], debug activity {ract:.6e}): {:?}", j - n, sglo.get(j).copied().unwrap_or(f64::NAN), sgup.get(j).copied().unwrap_or(f64::NAN), row.iter().map(|&(k, a)| (k, a, xd[k])).collect::<Vec<_>>());
                        }
                    }
                }
                if let Some(mut c) = fin {
                    // 診断 `ENOMOTO_MIP_ZH_FORCEMAX` ([`super::zerohalf::zerohalf_cuts`]): 違反量が最大の zero-half のカットは選びを通さない
                    if c.kind == 250 {
                        c.forced = true;
                    }
                    if let Some(xd) = dbg_x.as_ref() {
                        let act: f64 = c.coefs.iter().map(|(j, a)| a * xd[j]).sum();
                        let viol = act - c.rhs > 1e-6 * (1.0 + c.rhs.abs());
                        let k = if !viol { 0 } else if dbg_in_bounds { 1 } else { 2 };
                        INTVUB_CHECK.with(|v| v.borrow_mut()[k] += 1);
                        if viol && dbg_in_bounds {
                            eprintln!("MIP_DEBUG_SOL: INTVUB_CHECK: candidate cut (src {}, kind {}) violated by the debug solution: {act:.10e} > {:.10e}, len {}", c.src, c.kind, c.rhs, c.coefs.len());
                        }
                    }
                    cands.push(c);
                    n_fin.set(n_fin.get() + 1);
                }
                t_finish.set(t_finish.get() + t0.elapsed().as_secs_f64());
            }
        };
        sepprof::lap(sepprof::T_SETUP, &mut lap);
        let sep_t0 = std::time::Instant::now();
        let dbg_sep = env_str!("ENOMOTO_MIP_DEBUG_SEP").is_some();
        // 一時的に加えた行 (目的関数の下界の行など、`Solver::extra_sep_rows`)
        if !self.extra_sep_rows.is_empty() {
            let extra = self.extra_sep_rows.clone();
            for (b, r) in &extra {
                let n0 = cands.len();
                for c in generate_cuts(&vars, b, *r, use_flow_cover(), true) {
                    push(Some(c), &mut cands, self);
                }
                keep_best(&mut cands, n0, self.p, self.cost_norm_k());
            }
        }
        // 試作 `ENOMOTO_MIP_CONFCUT` ([`super::solver::confcut_has`]、analysis/confcut_20261124): 今の点が破る衝突・双対証明を候補に入れる
        // (選び方・外し方はほかの候補と同じ。目的関数の下界の行と同じ「extra」に数える)
        if super::solver::confcut_has('c') || super::solver::confcut_has('p') {
            let rows = self.confcut_rows(x);
            self.sstat.confcut_stats[0] += 1;
            // 診断 `ENOMOTO_MIP_CONFCUT_DIAG=2`: 0-1 の衝突の候補のうち、2 つのリテラルが clique の表で隣接する (同時に真になれない) もの
            // (その辺だけで衝突が導けるので、衝突は辺の不等式より弱く冗長) を数える (README 5 節)
            if env_str!("ENOMOTO_MIP_CONFCUT_DIAG") == Some("2") {
                let g = self.clique_graph_get();
                for (c, _, is_proof) in &rows {
                    if *is_proof || c.len() > 200 || c.iter().any(|&(_, a)| a.abs() != 1.0) {
                        continue;
                    }
                    let lits: Vec<u32> = c.iter().map(|&(j, a)| 2 * j as u32 + u32::from(a < 0.0)).collect();
                    let red = (0..lits.len()).any(|i| (i + 1..lits.len()).any(|k| g.adjacent(lits[i], lits[k])));
                    self.sstat.confcut_stats[8] += 1;
                    self.sstat.confcut_stats[9] += red as u64;
                }
            }
            for (c, r, is_proof) in rows {
                if let Some(cand) = conf_candidate(c, r, x) {
                    self.sstat.confcut_stats[if is_proof { 2 } else { 1 }] += 1;
                    if self.sep.confcut_fp.len() > 200_000 {
                        self.sep.confcut_fp.clear();
                    }
                    self.sep.confcut_fp.insert(cand.coefs.fingerprint(cand.rhs), is_proof);
                    cands.push(cand);
                }
            }
        }
        // 試作 `ENOMOTO_MIP_BIGMCYC` の `c` ([`super::bigmcyc_sep`]、analysis/bigm_20261209 の 7 節): 大 M の順序の式から作った 2 つ・3 つの節のうち、
        // 今の点が破るものを候補に入れる (行で全部足す `2`・`3` の代わり)
        // `e` ([`super::bigmcyc_eff`]): 止めたら分離しない。分離の秒を勘定に足す (根のループの外では止めの判定も)。節の候補は `sub` に
        // [`SUB_BIGMCYC`] の印を付け、根のループで選ばれた本数を数える
        let mut nb0 = usize::MAX;
        if super::bigmcyc_sep() && !super::bigmcyc_stopped() {
            let t_b = std::time::Instant::now();
            let v = super::bigmcyc_violated(p, x);
            let nv = v.len();
            nb0 = cands.len();
            for (c, r) in v {
                if let Some(cand) = conf_candidate(c, r, x) {
                    cands.push(cand);
                }
            }
            if super::bigmcyc_eff() && !self.params.submip && self.snap.is_none() {
                super::bigmcyc_note_sep(t_b.elapsed().as_secs_f64(), nv, self.bigmcyc_in_root, self.start.elapsed().as_secs_f64(), self.params.threads, self.params.verbose);
            }
        }
        // `ENOMOTO_MIP_MTZ` ([`super::mtz`]、analysis/reform_20261229/4_mtz): 順番の式からのカット
        let nz0 = cands.len();
        if super::mtz::in_loop() && !self.params.submip && !(light && super::mtz::root_only()) {
            let t = std::time::Instant::now();
            cands.extend(super::mtz::separate(p, x, self.params.verbose).into_iter().filter_map(|(c, r)| conf_candidate(c, r, x)));
            if light {
                let n = (cands.len() - nz0) as u64;
                for (k, v) in [(0, 1), (1, (n > 0) as u64), (2, n), (6, t.elapsed().as_nanos() as u64)] {
                    super::mtz::tree_add(k, v);
                }
            }
        }
        let nz1 = cands.len();
        tag(&mut cands, sepprof::SRC_EXTRA);
        for c in cands[nz0..nz1].iter_mut() {
            c.sub = SUB_MTZ;
        }
        // 試作 `ENOMOTO_MIP_BALCUT` ([`super::balcut`]、analysis/balcut_20261229): つり合いの等式と同時に使えない組のカット。外側の根だけ
        if super::balcut::on() && !light && self.nodes == 0 && !self.params.submip && self.snap.is_none() && (self.sep.form_only || super::balcut::has('1')) && super::balcut::applies(p) {
            let g = self.clique_graph_get();
            let (d, credit) = (self.deadline, self.root_lp_ticks);
            let r = super::balcut::separate(p, x, Some(&g), credit, self.params.verbose, &mut || d.is_some_and(|d| std::time::Instant::now() >= d));
            cands.extend(r.into_iter().filter_map(|(c, r)| conf_candidate(c, r, x)).map(|mut c| {
                (c.src, c.sub) = (sepprof::SRC_EXTRA, SUB_BALCUT);
                c
            }));
        }
        if self.sep.bal_only {
            return cands;
        }
        if self.sep.cap_only {
            let mut c = Vec::new();
            self.cap_aggregation(&vars, lp_rows, &mut c, &mut push);
            tag(&mut c, sepprof::SRC_PATHH);
            return c;
        }
        if nb0 != usize::MAX {
            for c in cands[nb0..nz0].iter_mut() {
                c.sub = SUB_BIGMCYC;
            }
        }
        let mut nsrc0 = cands.len();
        // 元の行 1 本ずつ (診断用 `ENOMOTO_MIP_DEBUG_NO_ROW_CUTS`: 使わない)
        let row_cuts_m = if env_str!("ENOMOTO_MIP_DEBUG_NO_ROW_CUTS").is_some() { 0 } else { p.m };
        // `ENOMOTO_MIP_SEP_ADAPTIVE`: 飛ばしている分離器は使わない ([`SepAdapt`])
        // 試作 `ENOMOTO_MIP_FORMSTAGE` ([`super::formstage`]): 段の分離では、元の行の c-MIR・zero-half と、implied bound より後の分離器は使わない
        let row_cuts_m = if self.sep.form_only { 0 } else { row_cuts_m };
        let row_cuts_m = if row_cuts_m > 0 && !self.sep_src_on(sepprof::SRC_ROWS, light) { 0 } else { row_cuts_m };
        // 試作 `ENOMOTO_MIP_SEPALLOC` の `a` ([`super::sepalloc`]): 外側の主の根のラウンドで、zero-half・経路集約・tableau を
        // 伸びの取り分で配る (飛ばすラウンドと上限の倍率)
        let alloc = !light && !self.params.submip && super::sepalloc::active();
        let alloc_run = |src: u8| !alloc || super::sepalloc::run(src);
        let alloc_scale = |src: u8, v: usize| if alloc { (v as f64 * super::sepalloc::scale(src)).min(usize::MAX as f64 / 4.0) as usize } else { v };
        let zh_ad = zh_adapt_on() && !self.params.submip && self.zh_adapt_keep(light);
        let zh_on = (env_def!("ENOMOTO_MIP_NO_ZEROHALF", "1").is_none() || super::cutmix::zh_on() || zh_ad) && !self.sep.form_only && alloc_run(sepprof::SRC_ZH) && self.sep_src_on(sepprof::SRC_ZH, light);
        let zh_max = alloc_scale(sepprof::SRC_ZH, 100);
        // clique カットの使い方は下の説明を参照
        let clique_on = clique_cuts_mode().is_some_and(|m| {
            let probe = m == "probe" || m == "probe_s" || m == "probe_r" || m == "probe_f";
            let sig = m == "sigmoid" || m == "sigmoid_a";
            let judged = m == "auto" || m == "fallback" || probe || sig;
            !(light && (m == "root" || sig || ((m == "fallback" || probe) && env_str!("ENOMOTO_MIP_CLIQUE_FB_NODES").is_none()))) && (!judged || self.smat.clique_auto == Some(true))
        });
        let clique_on = clique_on && self.sep_src_on(sepprof::SRC_CLIQUE, light);
        // `ENOMOTO_MIP_SEP_PARALLEL` (試作、既定では使わない): 根の分離 (木を分け合う前、サブ MIP でない) で、元の行 1 本ずつ・zerohalf・
        // clique の分離を複数のスレッドで行う ([`sep_parallel_parts`])。行は連続した塊に分けて塊の順に、zerohalf・clique はそれぞれ
        // 1 つの仕事にし、結果を逐次と同じ順につなぐので候補は逐次と同じ (時間切れで止まったときだけ違う)。implied bound の分離は
        // 含意の表を 1 回なめるだけで軽いので逐次のまま。tableau 行 (`gen_cuts_parallel` と同じ形の並列) や経路集約の並列と同じく
        // スレッド数は [`Self::sep_budget_threads`]
        let par_sep = env_str!("ENOMOTO_MIP_SEP_PARALLEL").is_some()
            && self.params.threads > 1
            && !light
            && !self.params.submip
            && self.pool.is_none()
            && !gen_old()
            && env_str!("ENOMOTO_MIP_SEP_SEQ").is_none();
        let mut par_parts: Option<SepParts> = None;
        if par_sep {
            let g = if clique_on { Some(self.clique_graph_use('d')) } else { None };
            let inc = self.incumbent.as_ref().map(|(_, v)| v.as_slice());
            let parts = sep_parallel_parts(
                &SepParCtx { vars: &vars, p, lp_rows, cut_int: &self.smat.cut_int, glo: &sglo, gup: &sgup, x, inc, deadline: self.deadline, cn: self.cost_norm_k() },
                row_cuts_m,
                zh_on,
                g.as_deref(),
                sep_threads(self.sep_budget_threads()),
            );
            self.sstat.sep_par_cpu += parts.cpu;
            par_parts = Some(parts);
        }
        if let Some(pp) = par_parts.as_mut() {
            cands.append(&mut pp.rows);
            if pp.timed_out || self.time_up() {
                return cands;
            }
        }
        // 診断 (`ENOMOTO_MIP_INTVUB_DUMP=N`): 一般整数列の変数上下限を持つ列を含む行を N 本、置き換え後の項と CMIR の結果を表示する
        if let Some(nd) = env_str!("ENOMOTO_MIP_INTVUB_DUMP").and_then(|v| v.parse::<usize>().ok()) {
            if !self.params.submip && !self.sstat.intvub_dumped {
                self.sstat.intvub_dumped = true;
                let vbr = vars.vb;
                let mut cnt = 0;
                for i in 0..p.m {
                    let row = &p.rows[i];
                    if row.len() < 3 || !row.iter().any(|&(j, _)| vbr.is_some_and(|v| j < v.ivub.len() && !(v.ivub[j].is_empty() && v.ivlb[j].is_empty()))) {
                        continue;
                    }
                    let neg: Vec<(usize, f64)> = row.iter().map(|&(j, a)| (j, -a)).collect();
                    if p.row_up[i].is_finite() {
                        eprintln!("INTVUB_DUMP {i} up {}", super::cuts::intvub_debug_row(&vars, row, p.row_up[i]));
                    }
                    if p.row_lo[i].is_finite() {
                        eprintln!("INTVUB_DUMP {i} lo {}", super::cuts::intvub_debug_row(&vars, &neg, -p.row_lo[i]));
                    }
                    cnt += 1;
                    if cnt >= nd {
                        break;
                    }
                }
            }
        }
        // 診断 `ENOMOTO_MIP_SEPSTAT` (analysis/sepeff_20261120/): 元の行のカットの種類 (CMIR・被覆・flow cover) を覚える
        let gen_rec = (self.sep.sl.stat && par_parts.is_none()).then(super::cuts::GenRec::start);
        for i in 0..if par_parts.is_some() { 0 } else { row_cuts_m } {
            if i % 64 == 0 && self.time_up() {
                return cands;
            }
            let row = &p.rows[i];
            if row.len() < 2 {
                continue;
            }
            if !gen_old() {
                let neg: Vec<(usize, f64)> = row.iter().map(|&(j, a)| (j, -a)).collect();
                for (b, r) in [(row.as_slice(), p.row_up[i]), (neg.as_slice(), -p.row_lo[i])] {
                    if r.is_finite() {
                        let n0 = cands.len();
                        let gc = generate_cuts(&vars, b, r, use_flow_cover(), true);
                        let kinds = gen_rec.as_ref().map(|g| g.take_kinds()).unwrap_or_default();
                        for (q, c) in gc.into_iter().enumerate() {
                            let before = cands.len();
                            push(Some(c), &mut cands, self);
                            if cands.len() > before {
                                cands[before].sub = kinds.get(q).copied().unwrap_or(0);
                            }
                        }
                        keep_best(&mut cands, n0, self.p, self.cost_norm_k());
                    }
                }
                continue;
            }
            if p.row_up[i].is_finite() {
                if use_flow_cover() {
                    push(lifted_flow_cover(&vars, row, p.row_up[i]), &mut cands, self);
                }
                if use_lifted_cover() {
                    push(lifted_cover(&vars, row, p.row_up[i]), &mut cands, self);
                }
                let r = cmir(&vars, row, p.row_up[i]);
                push(r, &mut cands, self);
                let r = extended_cover(&vars, row, p.row_up[i]);
                push(r, &mut cands, self);
            }
            if p.row_lo[i].is_finite() {
                let neg: Vec<(usize, f64)> = row.iter().map(|&(j, a)| (j, -a)).collect();
                if use_flow_cover() {
                    push(lifted_flow_cover(&vars, &neg, -p.row_lo[i]), &mut cands, self);
                }
                if use_lifted_cover() {
                    push(lifted_cover(&vars, &neg, -p.row_lo[i]), &mut cands, self);
                }
                let r = cmir(&vars, &neg, -p.row_lo[i]);
                push(r, &mut cands, self);
                let r = extended_cover(&vars, &neg, -p.row_lo[i]);
                push(r, &mut cands, self);
            }
        }
        if dbg_cand_check {
            INTVUB_CHECK.with(|v| {
                let v = v.borrow();
                eprintln!("MIP_DEBUG_SOL: INTVUB_CHECK: candidates checked {} violated {} (debug solution within global bounds) {} (outside)", v[0] + v[1] + v[2], v[1], v[2]);
            });
        }
        if dbg_sep {
            eprintln!("SEP rows {:.3}s cands {}", sep_t0.elapsed().as_secs_f64(), cands.len());
            if super::cuts::intvub_mode() > 0 {
                let st: Vec<u64> = super::cuts::INTVUB_STATS.iter().map(|a| a.load(std::sync::atomic::Ordering::Relaxed)).collect();
                eprintln!("INTVUB stats (calls, narrow, at bound, fractional, not tight, substituted) {st:?}");
            }
        }
        // 元の行の後の分離 (tableau・経路集約も `generate_cuts` を使う) の手間を元の行の種類に数えないよう、ここで記録を止める
        drop(gen_rec);
        tag(&mut cands[nsrc0..], sepprof::SRC_ROWS);
        nsrc0 = cands.len();
        sepprof::lap(sepprof::T_ROWS, &mut lap);
        // zerohalf ({0, 1/2}-CG) カット (元の行から)
        if let Some(pp) = par_parts.as_mut() {
            cands.append(&mut pp.zh);
        } else if zh_on {
            let zhd = if super::zerohalf::zh_deadline_on() { sep_deadline(self.deadline) } else { None };
            let zh = super::zerohalf::with_zh_deadline(zhd, || {
                super::hnfcut::map_rows(&p.rows, &p.row_lo, &p.row_up, &self.smat.cut_int, &sglo, &sgup, x, |rw, rl, ru, ii, lo, up, xx| super::zerohalf::zerohalf_cuts(rw, rl, ru, ii, lo, up, xx, zh_max))
            });
            for raw in zh {
                push(Some(raw), &mut cands, self);
            }
        }
        // 試作 `ENOMOTO_MIP_SMS` の `q`・`t` ([`super::sms`]、analysis/deep_murg_20261203): 単一機械の Queyranne の不等式・推移性の 3 つ組
        if (super::sms::sms_has('q') || super::sms::sms_has('t')) && !self.params.submip {
            if self.smat.sms_machines.is_none() {
                let mc = super::sms::detect(p);
                if self.params.verbose {
                    eprintln!("MIP: SMS: {} machines ({} jobs) for the Queyranne cuts", mc.len(), mc.iter().map(|m| m.s.len()).sum::<usize>());
                }
                self.smat.sms_machines = Some(mc);
            }
            let mut cs = if super::sms::sms_has('q') { super::sms::queyranne_cuts(self.smat.sms_machines.as_ref().unwrap(), &sglo, x) } else { Vec::new() };
            if super::sms::sms_has('t') {
                cs.extend(super::sms::triangle_cuts(self.smat.sms_machines.as_ref().unwrap(), x));
            }
            for raw in cs {
                push(Some(raw), &mut cands, self);
            }
        }
        // 試作 `ENOMOTO_MIP_PSPLIT` ([`super::psplit`]、analysis/reform_20261229/3_psplit): 大 M の離接の凸包からのカット
        if super::psplit::on() && (!light || super::psplit::has('t')) && !self.params.submip {
            self.psplit_init();
            let inner = !super::psplit::at('f') && !super::psplit::at('e') && (self.sep.form_only || !super::formstage::on());
            let dl = sep_deadline(self.deadline);
            // 済むまで: 拡張の LP の双対からまとめて作り、選びを通さずに全部足す (1 本ずつでは目的が動かないことがある)
            if inner && !light && !self.smat.psplit.as_ref().unwrap().done {
                let b = (self.lp.num_rows() == p.m).then(|| self.lp.basis());
                let c0 = cap_clock_sep();
                let cap = self.psplit_cap();
                let cs = super::psplit::whole_cuts(p, self.smat.psplit.as_mut().unwrap(), &sglo, &sgup, b.as_ref(), cap, dl, self.params.verbose);
                self.smat.psplit.as_mut().unwrap().cap_used += cap_clock_sep() - c0;
                // 仕上げ (`finish_cut`) は通さない: 小さい係数の吸収が、大 M の行と同じく幅の広いカットの要の項 (目的の列) を消す
                for raw in cs {
                    if let Some(c) = psplit_candidate(raw, x) {
                        super::cutrow::mark(&c.coefs.to_vec(), c.rhs, super::cutrow::PSPLIT);
                        cands.push(c);
                    }
                }
            } else if inner && !light {
                // 済んだ後: LP から消えて、今の点を切るようになったものを出し直す
                for raw in &self.smat.psplit.as_ref().unwrap().kept {
                    if raw.violated(x) {
                        cands.extend(psplit_candidate(raw.clone(), x));
                    }
                }
            }
            if super::psplit::has('l') {
                let st = self.smat.psplit.as_mut().unwrap();
                let cs = super::psplit::cuts(st, &sglo, &sgup, x, dl);
                if self.params.verbose && !cs.is_empty() {
                    eprintln!("MIP: PSPLIT: {} cuts (calls {}, LPs {}, cuts {}, {:.3}s)", cs.len(), st.stat.0, st.stat.1, st.stat.2, st.stat.3);
                }
                for raw in cs {
                    push(Some(raw), &mut cands, self);
                }
            }
        }
        // 試作 `ENOMOTO_MIP_LSCUT` ([`super::lscut`]、analysis/lscut_20261204): ロットサイズの鎖の (l,S) 不等式 (根・木とも)
        if super::lscut::lscut_on() && !self.params.submip {
            if self.smat.ls_chains.is_none() {
                let ch = super::lscut::detect(p);
                if self.params.verbose {
                    eprintln!("MIP: LSCUT: {} chains ({} periods)", ch.len(), ch.iter().map(|c| c.periods.len()).sum::<usize>());
                }
                self.smat.ls_chains = Some(ch);
            }
            for raw in super::lscut::ls_cuts(self.smat.ls_chains.as_ref().unwrap(), &sglo, x) {
                push(Some(raw), &mut cands, self);
            }
        }
        // 試作 `ENOMOTO_MIP_SNFMODK` (既定では使わない): 余裕 0 の行の群全体からの CG カット ([`super::snfmodk::snfmodk_cg_cuts`])
        if super::snfmodk::snfmodk_has('c') && (!light || super::snfmodk::snfmodk_has('t')) && !self.params.submip {
            let t0 = std::time::Instant::now();
            let mut dl = t0 + std::time::Duration::from_secs_f64(tunable!("ENOMOTO_T_MIP_SNFMODK_TIME", 0.3f64, f64));
            if let Some(d) = sep_deadline(self.deadline) {
                dl = dl.min(d);
            }
            // 試作 `ENOMOTO_MIP_HNFCUT` の `b`: 合同式の列を写した空間で作って戻す ([`super::hnfcut::map_rows`])
            let mut side = None;
            let cs = super::hnfcut::map_rows(&p.rows, &p.row_lo, &p.row_up, &self.smat.cut_int, &sglo, &sgup, x, |rw, rl, ru, ii, lo, up, xx| {
                let (cs, gr, st) = super::snfmodk::snfmodk_cg_cuts(rw, rl, ru, ii, lo, up, xx, tunable!("ENOMOTO_T_MIP_SNFMODK_CUTS", 50usize, usize), dl);
                side = Some((gr, st));
                cs
            });
            let (gr, st) = side.expect("snfmodk");
            let c0 = cands.len();
            for raw in cs {
                push(Some(raw), &mut cands, self);
            }
            if dbg_sep || env_str!("ENOMOTO_MIP_SNFMODK_LOG").is_some() {
                eprintln!(
                    "SEP snfmodk {:.3}s rows {} cols {} rank {} unit {} core {}x{} gaveup {} divs {} elems {} cuts_p {} cuts_new {} eff_p {:.4} eff_new {:.4} cands {} single {} new_multi {} eff_new_multi {:.4}",
                    t0.elapsed().as_secs_f64(),
                    st.rows,
                    st.cols,
                    gr.rank,
                    gr.unit_piv,
                    gr.core.0,
                    gr.core.1,
                    gr.gave_up,
                    super::snfmodk::group_summary(&gr),
                    st.elems,
                    st.cuts_p,
                    st.cuts_new,
                    st.best_eff_p,
                    st.best_eff_new,
                    cands.len() - c0,
                    st.cuts_single,
                    st.cuts_new_multi,
                    st.best_eff_new_multi
                );
            }
        }
        if dbg_sep {
            eprintln!("SEP zerohalf {:.3}s cands {}", sep_t0.elapsed().as_secs_f64(), cands.len());
        }
        tag(&mut cands[nsrc0..], sepprof::SRC_ZH);
        nsrc0 = cands.len();
        sepprof::lap(sepprof::T_ZH, &mut lap);
        // clique カット (2 値列の衝突グラフ。根で一度だけ作って使い回す)。既定では使わない: 40 問で根の下界は
        // ほとんど変わらず、10teams では根の LP 解が変わって根の被約費用ヒューリスティクスが解を見つけられなくなった
        // (13 問 / 幾何平均 30.57 に悪化)。ENOMOTO_MIP_CLIQUE_CUTS=1 で使う。プロービングの含意を辺に加えても (misc07 の辺は
        // 2198 -> 4760、他の問題はほぼ増えない) 40 問で 20 問 28.11 -> 17 問 30.13 (10teams・rout・misc07 が時間切れ)
        // `ENOMOTO_MIP_CLIQUE_CUTS=root` (試作): 根の分離だけで使う (ノードの分離 `light` では使わない)。drayage-25-23 の根の
        // 下界は 1 ラウンド目で 99718.79 -> 100121.99 (HiGHS と同じ。HiGHS も clique と implied bound の分離を止めると根で動かない)
        // `ENOMOTO_MIP_CLIQUE_CUTS=auto` (試作): 根で一度だけ clique カットだけを入れた LP を解き、下界が上がる問題でだけ使う
        // ([`Self::clique_trial`])
        // `ENOMOTO_MIP_CLIQUE_CUTS=fallback` (既定、[`clique_cuts_mode`]): 根のループを clique なしで回し、ほかのカットで伸びず clique カットで伸びる問題でだけ
        // 根の続きのラウンドで使う ([`Self::clique_fallback_trial`])。ノードでは使わない (`ENOMOTO_MIP_CLIQUE_FB_NODES` で使う)
        // (判定は上の `clique_on`)
        if let Some(pp) = par_parts.as_mut() {
            if let Some(k) = self.clique_sig_max() {
                pp.clique.truncate(k);
            }
            cands.append(&mut pp.clique);
        } else if clique_on {
            let g = self.clique_graph_use('d');
            let clq_lim = super::dyncount_cuts::val(super::dyncount_cuts::CLIQUE_MAX, self.clique_sig_max().unwrap_or_else(|| tunable!("ENOMOTO_T_MIP_CLIQUE_MAX", 100usize, usize)));
            let clq_raws = g.separate(x, clq_lim);
            super::dyncount_cuts::mark(super::dyncount_cuts::CLIQUE_MAX, clq_raws.len() > clq_lim / 2, clq_raws.len() >= clq_lim);
            for raw in clq_raws {
                push(Some(raw), &mut cands, self);
            }
        }
        // 試作 `ENOMOTO_MIP_LCGCLQ` ([`super::lcgclq`]): 学んだ大域の長さ 2 の節を足したグラフで、元のグラフにない組を含む 3 文字以上の
        // クリークを候補にする (根だけ)
        if super::lcgclq::on() && !light {
            for raw in self.lcgclq_separate(x) {
                push(Some(raw), &mut cands, self);
            }
        }
        if dbg_sep {
            eprintln!("SEP clique {:.3}s cands {}", sep_t0.elapsed().as_secs_f64(), cands.len());
        }
        tag(&mut cands[nsrc0..], sepprof::SRC_CLIQUE);
        nsrc0 = cands.len();
        sepprof::lap(sepprof::T_CLIQUE, &mut lap);
        // implied bound カット (HiGHS の `HighsImplications::separateImpliedBounds`): プロービングの含意
        // `y = v ⇒ x_k <= b` から `x_k <= u_k - (u_k - b) y` (v = 1) / `x_k <= b + (u_k - b) y` (v = 0) (下限も同様)。
        // u_k は今の大域的な上限。LP 解で違反するものだけ
        // 既定では含意の相手が連続変数のものだけを使う (`ENOMOTO_MIP_IMPLBD_CONT`、施設配置の分解した不等式 `x_ij <= d_i y_j`:
        // pg は容量の行 `sum_i x_ij <= C y_j` だけでは緩和が弱く、これで 60 秒で解けない -> 25 秒)。`ENOMOTO_MIP_IMPLBD_CUTS` なら
        // 0-1 変数どうしの含意も使う (全問で使うと 40 問で eil33-2・mik-250 が遅くなり SGM +2.7%)。`ENOMOTO_MIP_NO_IMPLBD_CONT` で無効
        let ib_all = env_str!("ENOMOTO_MIP_IMPLBD_CUTS").is_some();
        // 既定 (連続変数のみ) は根だけ (`light` はノードの分離)。ノードでも作ると木の経過が変わり rout などが揺れる
        let ib_cont = !ib_all && !light && env_str!("ENOMOTO_MIP_NO_IMPLBD_CONT").is_none();
        // 含意の相手が一般整数 (0-1 でない整数) の列も使う (HiGHS の `separateImpliedBounds` と同じく 0-1 でない列全部)。
        // mzzv42z (全部整数、一般整数 235 列) は連続変数がないので一般整数を使わないと 1 本も出ないが、HiGHS の根の分離で LP に入る
        // カットの 8 割がこれで、止めると根の下界が -20829 -> -21209 に落ちる。`ENOMOTO_MIP_GR_AUTO` (既定): 一般整数の列があるときだけ
        // 根で使う ([`super::implbd_genint_for`]。全体で使う試作 `ENOMOTO_MIP_IMPLBD_GENINT` は 2026-11-18 に削除)
        let ib_gen_auto = !light && super::gr_auto() && super::implbd_genint_for(&p.is_int, &p.col_lo, &p.col_up);
        let ib_gen = !ib_all && ib_gen_auto;
        let ib_cont = ib_cont || ib_gen;
        // 試作 `ENOMOTO_MIP_VBCUT` の `c` ([`vbcut`]): LP の点が破っている変数上下限 (材料を足した表の全部) を候補にする
        if let Some(vx) = self.smat.vbounds_ext.clone().filter(|_| vbc_c) {
            let mut nnz = 0u64;
            for (l, g) in [(&vx.vub, 1.0f64), (&vx.vlb, -1.0), (&vx.ivub, 1.0), (&vx.ivlb, -1.0)] {
                for (k, q) in l.iter().enumerate() {
                    nnz += q.len() as u64;
                    for &(y, d, e) in q {
                        // g x_k - g d y <= g e
                        if g * (x[k] - d * x[y] - e) > 1e-6 * (1.0 + d * d).sqrt() * (1.0 + e.abs()) {
                            let coefs = if y < k { vec![(y, -g * d), (k, g)] } else { vec![(k, g), (y, -g * d)] };
                            push(Some(RawCut { coefs, rhs: g * e, kind: 0 }), &mut cands, self);
                        }
                    }
                }
            }
            crate::ticks::add(crate::ticks::SEP, nnz);
        }
        // 試作 `ENOMOTO_MIP_LAZYPROBE`: 根のループで得た含意も同じ形で使う
        let lzp_implied = std::mem::take(&mut self.lzp.implied);
        if (ib_all || ib_cont) && !(p.implied_bounds.is_empty() && lzp_implied.is_empty()) && self.sep_src_on(sepprof::SRC_IMPLBD, light) {
            let (glo, gup) = (&sglo, &sgup);
            let max_ib = tunable!("ENOMOTO_T_MIP_IMPLBD_MAX", 5000usize, usize);
            let mut viol: Vec<(f64, RawCut)> = Vec::new();
            // 試作 `ENOMOTO_MIP_IMPLBD_CLQ` ([`implbd_clq_on`]): 違反した 1 本ずつのカットの (列, 向き, y の文字) と、まとめ用の含意 (LP 解で文字が 0 より大きいもの)
            let clq_on = implbd_clq_on();
            let mut vkey: Vec<(usize, bool, u32)> = Vec::new();
            let mut ent: Vec<(usize, bool, u32, f64, f64, f64)> = Vec::new();
            // 診断用の手間 ([`crate::ticks::diag_add`]、既定の手間・期限には入れない): 含意の数
            crate::ticks::diag_add(p.implied_bounds.len() as u64);
            for &(y, v, k, upper, b) in p.implied_bounds.iter().chain(lzp_implied.iter()) {
                let (y, k) = (y as usize, k as usize);
                if ib_cont && p.is_int[k] && !(ib_gen && !(glo[k] >= 0.0 && gup[k] <= 1.0)) {
                    continue;
                }
                if glo[y] == gup[y] || glo[k] == gup[k] || glo[y] != 0.0 || gup[y] != 1.0 {
                    continue;
                }
                // 列を上限側にそろえる: upper なら x_k、下限なら -x_k の上限 (-l_k、含意の値は -b)
                let (sk, bound, imp) = if upper { (1.0, gup[k], b) } else { (-1.0, -glo[k], -b) };
                if !bound.is_finite() || imp >= bound - 1e-9 * (1.0 + bound.abs()) {
                    continue;
                }
                let d = bound - imp;
                // sk x_k + cy y <= rhs
                let (cy, rhs) = if v { (d, bound) } else { (-d, imp) };
                let act = sk * x[k] + cy * x[y];
                let nrm = (1.0 + cy * cy).sqrt();
                // 文字 (clique の表の番号): y = v が真
                let lit = if v { 2 * y as u32 } else { 2 * y as u32 + 1 };
                if clq_on {
                    let lval = if v { x[y] } else { 1.0 - x[y] };
                    if lval > 0.0 {
                        ent.push((k, upper, lit, d, bound, lval));
                    }
                }
                if act - rhs > 1e-6 * nrm * (1.0 + rhs.abs()) {
                    let coefs = if y < k { vec![(y, cy), (k, sk)] } else { vec![(k, sk), (y, cy)] };
                    viol.push(((act - rhs) / nrm, RawCut { coefs, rhs, kind: 0 }));
                    if clq_on {
                        vkey.push((k, upper, lit));
                    }
                }
            }
            // `ENOMOTO_MIP_IMPLBD_CLQ`: 同じ列・同じ向きの含意で、y の文字が clique の表で互いに隣り合う (同時に真にならない) ものは、
            // 1 本の持ち上げたカット `sk x_k + Σ d_j L_j <= bound` (L_j は文字の値) にまとめる。どの文字も偽なら列の境界、1 つだけ真なら
            // その含意と同じなので正しい。1 本ずつのカット `sk x_k + d_j L_j <= bound` はこの 1 本から導けるので入れない
            // (traininstance6 の根: 違反した 1484 本が一般整数の 15 列に集まり、y ごとに 1 本ずつ入って LP の行が 2346 -> 3545。analysis/regress_20261205/traininstance6.md)
            let mut merged: Vec<(f64, RawCut)> = Vec::new();
            if clq_on && !viol.is_empty() && ent.len() >= 2 {
                let g = self.clique_graph_use('d');
                let nl = (2 * p.n) as u32;
                // 列・向きごとに、文字ごとの最大の d だけ残し、d × 文字の値の大きい順に並べる
                ent.sort_by(|a, b| (a.0, a.1, a.2).cmp(&(b.0, b.1, b.2)).then(b.3.total_cmp(&a.3)));
                ent.dedup_by(|a, b| a.0 == b.0 && a.1 == b.1 && a.2 == b.2);
                let mut covered: crate::fixhash::HashSet<(usize, bool, u32)> = crate::fixhash::HashSet::default();
                let (mut ng, mut nmerged) = (0usize, 0usize);
                let mut i = 0;
                while i < ent.len() {
                    let mut e = i;
                    while e < ent.len() && ent[e].0 == ent[i].0 && ent[e].1 == ent[i].1 {
                        e += 1;
                    }
                    let mut grp: Vec<&(usize, bool, u32, f64, f64, f64)> = ent[i..e].iter().filter(|t| t.2 < nl).collect();
                    i = e;
                    if grp.len() < 2 {
                        continue;
                    }
                    grp.sort_by(|a, b| (b.3 * b.5).total_cmp(&(a.3 * a.5)));
                    let mut cl: Vec<&(usize, bool, u32, f64, f64, f64)> = Vec::new();
                    for t in grp {
                        if cl.iter().all(|c| g.adjacent(c.2, t.2)) {
                            cl.push(t);
                        }
                    }
                    if cl.len() < 2 {
                        continue;
                    }
                    ng += 1;
                    let (k, upper, bound) = (cl[0].0, cl[0].1, cl[0].4);
                    let sk = if upper { 1.0 } else { -1.0 };
                    let mut rhs = bound;
                    let mut coefs: Vec<(usize, f64)> = vec![(k, sk)];
                    let mut act = sk * x[k];
                    for c in &cl {
                        let y = (c.2 / 2) as usize;
                        if c.2 % 2 == 0 {
                            coefs.push((y, c.3));
                        } else {
                            coefs.push((y, -c.3));
                            rhs -= c.3;
                        }
                        act += c.3 * c.5;
                    }
                    let nrm = coefs.iter().map(|&(_, a)| a * a).sum::<f64>().sqrt();
                    if act - bound > 1e-6 * nrm * (1.0 + bound.abs()) {
                        coefs.sort_by_key(|&(j, _)| j);
                        merged.push(((act - bound) / nrm, RawCut { coefs, rhs, kind: 0 }));
                        nmerged += 1;
                        for c in &cl {
                            covered.insert((k, upper, c.2));
                        }
                    }
                }
                if !covered.is_empty() {
                    let before = viol.len();
                    let mut it = vkey.iter();
                    viol.retain(|_| !covered.contains(it.next().unwrap()));
                    if self.params.verbose && !light {
                        eprintln!("MIP: IMPLBD_CLQ: {before} violated implied bound cuts, {} covered by {nmerged} lifted cuts ({ng} cliques), {} kept", before - viol.len(), viol.len());
                    }
                }
            }
            viol.append(&mut merged);
            viol.sort_by(|a, b| b.0.total_cmp(&a.0));
            let n0 = cands.len();
            // 試作 `ENOMOTO_MIP_IMPLBD_RAW` (既定は切、[`implbd_raw`])
            let keep_raw = implbd_raw();
            let mut nback = 0usize;
            for (_, raw) in viol.into_iter().take(max_ib) {
                let (saved, before) = (keep_raw.then(|| raw.clone()), cands.len());
                push(Some(raw), &mut cands, self);
                if let Some(r) = saved.filter(|_| cands.len() == before) {
                    let inc = self.incumbent.as_ref().map(|(_, v)| v.as_slice());
                    if let Some(c) = conf_candidate(r.coefs, r.rhs, x).filter(|c| inc.is_none_or(|v| (cutinc_box() && inc_outside(v, &sglo, &sgup)) || c.coefs.iter().map(|(j, a)| a * v[j]).sum::<f64>() <= c.rhs + 1e-6 * (1.0 + c.rhs.abs()))) {
                        cands.push(c);
                        nback += 1;
                    }
                }
            }
            if nback > 0 && self.params.verbose && !light {
                eprintln!("MIP: IMPLBD_RAW: {nback} implied bound cuts kept without absorbing small coefficients");
            }
            // 診断 `ENOMOTO_MIP_DEBUG_IMPLBD_HSEL=1` (道筋は変えない。nodesep 5.20 節、HEAD5 の依頼): このラウンドの implbd の候補に、HiGHS 流の選び
            // ([`Self::select_cuts_highs`]、点数 = 違反 / (動いている非零 × ノルム) の最良 × 係数以上、平行度 0.1 以下) を implbd だけで当てたら何本残るか、
            // 平行度を見ない (1.0) ときは何本か、と、係数の大きさの比 (2 非零のカットの |係数| の大 / 小) の分布を出す。選びの状態は戻す
            if env_str!("ENOMOTO_MIP_DEBUG_IMPLBD_HSEL").is_some() && !self.params.submip && cands.len() > n0 {
                let saved = (self.sep.cutsel_best, self.sep.cutsel_factor);
                let ib: Vec<Candidate> = cands[n0..].to_vec();
                let n_par = self.select_cuts_highs(ib.clone(), usize::MAX, x, 0.1).len();
                self.sep.cutsel_best = saved.0;
                self.sep.cutsel_factor = saved.1;
                let n_nopar = self.select_cuts_highs(ib.clone(), usize::MAX, x, 1.0).len();
                (self.sep.cutsel_best, self.sep.cutsel_factor) = saved;
                // 新しい選びの状態 (最良 0、係数 0.9。HiGHS のプールの始めと同じ) から当てたとき
                (self.sep.cutsel_best, self.sep.cutsel_factor) = (0.0, 0.9);
                let n_fresh = self.select_cuts_highs(ib.clone(), usize::MAX, x, 0.1).len();
                (self.sep.cutsel_best, self.sep.cutsel_factor) = saved;
                let mut ratios: Vec<f64> = ib
                    .iter()
                    .map(|c| {
                        let (mx, mn) = c.coefs.iter().fold((0.0f64, f64::INFINITY), |(mx, mn), (_, a)| (mx.max(a.abs()), mn.min(a.abs())));
                        if mn > 0.0 { mx / mn } else { f64::INFINITY }
                    })
                    .collect();
                ratios.sort_by(|a, b| a.total_cmp(b));
                let q = |f: f64| ratios[((ratios.len() - 1) as f64 * f) as usize];
                let big = |t: f64| ratios.iter().filter(|&&r| r > t).count();
                eprintln!(
                    "MIP: IMPLBD_HSEL: {} implied bound candidates; HiGHS-style selection keeps {n_par} (no parallelism filter {n_nopar}, fresh selection state {n_fresh}); coefficient ratio median {:.3e} p90 {:.3e} max {:.3e}, > 1e4: {}, > 1e6: {}",
                    ib.len(), q(0.5), q(0.9), q(1.0), big(1e4), big(1e6)
                );
            }
            // 2 非零で 1 本ずつ別の (y, x) の組を締めるので、根では選択 (質の閾値・平行度) を通さずに全部入れる (HiGHS も
            // implied bound カットはプールに直接入れる)。pg: 選択を通すと根 -9027、通さなければ -8680 (HiGHS -8680) で 60 秒で解けない -> 7.9 秒
            // 試作 `ENOMOTO_MIP_IBYLD` の `h` ([`super::ibyld`]): 根では implbd の候補を HiGHS 流の選びで implbd の中だけで絞る (状態は implbd 用)
            if super::ibyld::has('h') && !light && !self.params.submip && cands.len() > n0 {
                let ib: Vec<Candidate> = cands.split_off(n0);
                // `c`: 相手が連続列のもの (非零に連続列を含む) だけを選びに掛け、他はそのまま残す
                let (sel, keep): (Vec<Candidate>, Vec<Candidate>) = if super::ibyld::has('c') {
                    ib.into_iter().partition(|c| c.coefs.iter().any(|(j, _)| !p.is_int[j]))
                } else {
                    (ib, Vec::new())
                };
                let nsel = sel.len();
                let saved = (self.sep.cutsel_best, self.sep.cutsel_factor);
                (self.sep.cutsel_best, self.sep.cutsel_factor) = self.sep.ibyld.hsel.unwrap_or((0.0, 0.9));
                let kept = self.select_cuts_highs(sel, usize::MAX, x, 0.1);
                self.sep.ibyld.hsel = Some((self.sep.cutsel_best, self.sep.cutsel_factor));
                (self.sep.cutsel_best, self.sep.cutsel_factor) = saved;
                if self.params.verbose {
                    eprintln!("MIP: IBYLD h: selected {} of {nsel} implied bound candidates ({}), kept {} others as before", kept.len(), if super::ibyld::has('c') { "continuous targets" } else { "all" }, keep.len());
                }
                cands.extend(keep);
                cands.extend(kept);
            }
            if env_str!("ENOMOTO_MIP_IMPLBD_SELECT").is_none() {
                for c in &mut cands[n0..] {
                    c.forced = true;
                }
            }
            if dbg_sep {
                eprintln!("SEP implied bounds {:.3}s cands {}", sep_t0.elapsed().as_secs_f64(), cands.len());
            }
        }
        self.lzp.implied = lzp_implied;
        // `ENOMOTO_MIP_IBAGG` ([`super::ibagg`]、既定で入る。`0`・`off` で切る): 集約した結びつき `Σ a_i x_i ≤ M y + b` を分けた `x_k ≤ b_k + (u_k − b_k) y` を、
        // 根で違反するものだけ全部足す (implied bound カットと同じく選びを通さない)。u_k は行から出る上限も使う (列の上限が無限でも作れる)
        if !light && super::ibagg::on() && self.sep_src_on(sepprof::SRC_IMPLBD, light) {
            let links = match &self.ibagg_links {
                Some(l) => l.clone(),
                None => {
                    let l = std::rc::Rc::new(super::ibagg::links(p));
                    if self.params.verbose {
                        eprintln!("MIP: IBAGG: {} links", l.len());
                    }
                    self.ibagg_links = Some(l.clone());
                    l
                }
            };
            let n0 = cands.len();
            for lk in links.iter() {
                let (y, k) = (lk.y as usize, lk.k as usize);
                if sglo[y] == sgup[y] {
                    continue;
                }
                let d = lk.u - lk.b;
                let act = x[k] - d * x[y];
                let nrm = (1.0 + d * d).sqrt();
                if act - lk.b > 1e-6 * nrm * (1.0 + lk.b.abs()) {
                    let coefs = if y < k { vec![(y, -d), (k, 1.0)] } else { vec![(k, 1.0), (y, -d)] };
                    push(Some(RawCut { coefs, rhs: lk.b, kind: 0 }), &mut cands, self);
                }
            }
            for c in &mut cands[n0..] {
                c.forced = true;
            }
        }
        tag(&mut cands[nsrc0..], sepprof::SRC_IMPLBD);
        nsrc0 = cands.len();
        sepprof::lap(sepprof::T_IMPLBD, &mut lap);
        if self.sep.form_only {
            return cands;
        }
        // 試作 `ENOMOTO_MIP_RLT` ([`super::rlt`]、既定は切): 行に隠れた積からの RLT カット。根の今の頂点だけ (面の頂点・サブ MIP・ノードでは使わない)
        if !light && fidx == 0 && !self.params.submip && super::rlt::on() && self.sep_src_on(sepprof::SRC_RLT, light) {
            let n0 = cands.len();
            for r in self.rlt_cands(x, &sglo, &sgup) {
                push(Some(r), &mut cands, self);
            }
            let raw = cands.len() - n0;
            // `o`: 族の中だけで HiGHS 流に選び (IBYLD の `h` と同じ形)、残ったものは全体の選びを通さずに入れる
            if super::rlt::opt('o') && raw > 0 {
                let v = cands.split_off(n0);
                let saved = (self.sep.cutsel_best, self.sep.cutsel_factor);
                (self.sep.cutsel_best, self.sep.cutsel_factor) = self.rlt_sel.unwrap_or((0.0, 0.9));
                let mut kept = self.select_cuts_highs(v, usize::MAX, x, tunable!("ENOMOTO_T_CUTSEL_HIGHS_MAXPAR", 0.5, f64));
                self.rlt_sel = Some((self.sep.cutsel_best, self.sep.cutsel_factor));
                (self.sep.cutsel_best, self.sep.cutsel_factor) = saved;
                for c in &mut kept {
                    c.forced = true;
                }
                cands.extend(kept);
            }
            if self.params.verbose {
                eprintln!("MIP: RLT: {raw} candidates, {} after its own selection, nonzeros {}", cands.len() - n0, cands[n0..].iter().map(|c| c.coefs.len()).sum::<usize>());
            }
        }
        tag(&mut cands[nsrc0..], sepprof::SRC_RLT);
        nsrc0 = cands.len();
        if super::rlt::on() {
            sepprof::lap_src(sepprof::SRC_RLT, &mut lap);
        }
        // 試作 `ENOMOTO_MIP_MUSHAGG` (既定では使わない): 変数上下限を持たない一般整数列を消す 2 本の行の集約 ([`mush_agg_cuts`])。根だけ
        if let Some(mode) = mushagg_mode() {
            if !light && !self.params.submip {
                let t0 = std::time::Instant::now();
                let (groups, npairs, ncols, ntight) = mush_agg_cuts(&vars, p, x, mode);
                let c0 = cands.len();
                for g in groups {
                    let n0 = cands.len();
                    for r in g {
                        push(Some(r), &mut cands, self);
                    }
                    keep_best(&mut cands, n0, self.p, self.cost_norm_k());
                }
                if dbg_sep || env_str!("ENOMOTO_MIP_MUSHAGG_LOG").is_some() {
                    eprintln!("SEP mushagg {:.3}s tight {ntight} cols {ncols} pairs {npairs} cands {}", t0.elapsed().as_secs_f64(), cands.len() - c0);
                }
            }
        }
        tag(&mut cands[nsrc0..], sepprof::SRC_MODK);
        nsrc0 = cands.len();
        if super::seplearn::stat_on() {
            let now = std::time::Instant::now();
            super::seplearn::add_src_time(sepprof::SRC_MODK, (now - lap).as_secs_f64());
            lap = now;
        }
        // 経路集約 (path aggregation、HiGHS の `HighsPathSeparator`)
        if env_str!("ENOMOTO_MIP_NO_PATH_AGG").is_none() {
            // 固定費用ネットワーク型ではノードでも経路集約の始点を使う (`ENOMOTO_T_MIP_NODE_FC_PATH_STARTS`、[`Solver::node_cuts_due`])
            let max_starts = if !light {
                super::dyncount_cuts::val(super::dyncount_cuts::PATH_STARTS, tunable!("ENOMOTO_T_MIP_PATH_STARTS", 1000usize, usize))
            } else if (self.smat.tree_sep_fc && !(self.sep.nc_path_forced && super::solver::nodecnt('r') && !self.nc_root_decide())) || self.sep.sep_local {
                // `ENOMOTO_MIP_LOCALCUT` の局所の分離でも、固定費用網型のノードと同じ始点の数で経路集約を回す
                super::dyncount_cuts::val(super::dyncount_cuts::NODE_FC_STARTS, rmcut!("ENOMOTO_T_MIP_NODE_FC_PATH_STARTS", 1000usize, crate::mip::rmcut::NO_CAP, usize))
            } else {
                tunable!("ENOMOTO_T_MIP_NODE_PATH_STARTS", 0usize, usize)
            };
            // 既定は HiGHS の経路集約の移植 (`ENOMOTO_MIP_PATH_OLD` で従来の経路集約)
            // 経路集約: 従来のもの (`ENOMOTO_MIP_PATH_OLD`)、HiGHS の移植 (`ENOMOTO_MIP_PATH_HIGHS_ONLY`)、既定は両方
            // (h80x6320d・rout は移植で根の下界が上がり、mik-250 は従来のものの方が強い)
            // 試作 `ENOMOTO_MIP_NODECNT` の `h`: 木の中の分離 (`tree_sep_fc`) でもノードで HiGHS の移植を使う
            let node_highs = light && self.smat.tree_sep_fc && super::solver::nodecnt('h') && !(self.sep.nc_path_forced && super::solver::nodecnt('r') && self.sep.nc_rdec != 1);
            let old_only = env_str!("ENOMOTO_MIP_PATH_OLD").is_some() || (light && !node_highs);
            let highs_only = env_str!("ENOMOTO_MIP_PATH_HIGHS_ONLY").is_some();
            let max_starts = alloc_scale(sepprof::SRC_PATH, max_starts);
            // 試作 `ENOMOTO_MIP_LASSOAGG` ([`Solver::path_aggregation_lasso`]、既定オフ): 根で lasso の集約を使う。`1`・`g` は根の経路集約 2 つの代わりに、`a` は足して使う。
            // `s` は伸びが鈍って止める判定が出たときだけ ([`Solver::lasso_round`] が立ったラウンドだけ、根でも木でも)、ほかの分離に足して使う
            // (木の中のそのラウンドの始点の本数は根と同じ `ENOMOTO_T_MIP_PATH_STARTS`)
            let lasso_s_round = std::mem::take(&mut self.sep.lasso_round) && super::lassoagg::mode() == Some('s');
            let lasso = if lasso_s_round {
                Some('s')
            } else if light {
                None
            } else {
                super::lassoagg::mode().filter(|&c| c != 's')
            };
            let lasso_rep = matches!(lasso, Some('1' | 'g'));
            if lasso.is_some() && (lasso_s_round || alloc_run(sepprof::SRC_PATHH) && self.sep_src_on(sepprof::SRC_PATHH, light)) {
                let st = if light { tunable!("ENOMOTO_T_MIP_PATH_STARTS", 1000usize, usize) } else { max_starts };
                self.path_aggregation_lasso(&vars, lp_rows, &mut cands, &mut push, st);
                if super::lassoagg::log_on() && lasso_s_round {
                    eprintln!("LASSOAGG s round (light {light})");
                }
            }
            if !lasso_rep && !old_only && alloc_run(sepprof::SRC_PATHH) && self.sep_src_on(sepprof::SRC_PATHH, light) {
                if !self.params.submip && super::vbmat::on(!light && self.nodes <= 1 && self.snap.is_none()) {
                    let mut t = match self.smat.vb_mat.take() {
                        Some(t) => t,
                        None => std::sync::Arc::new(super::vbmat::build(p, self.smat.vbounds.as_ref().unwrap(), &self.smat.cut_int[..n], &sglo[..n], &sgup[..n], self.params.verbose)),
                    };
                    super::vbmat::front(&mut t, vars.x, &self.lp.reduced_costs());
                    self.smat.vb_mat = Some(t.clone());
                    self.path_aggregation_highs(&CutVars { vb: Some(&t), ..vars }, lp_rows, &mut cands, &mut push);
                } else {
                    self.path_aggregation_highs(&vars, lp_rows, &mut cands, &mut push);
                }
                // 試作 `ENOMOTO_MIP_CAPAGG` ([`Self::cap_aggregation`]、既定では使わない): 根の分離でだけ回す
                if !light && !self.params.submip && capagg('1') {
                    self.cap_aggregation(&vars, lp_rows, &mut cands, &mut push);
                }
                if pathcmp::due(light, self.params.submip, self.snap.is_some(), mr == p.m) {
                    self.pathcmp_run(&vars, lp_rows, &sglo, &sgup, x);
                }
                // 診断 `ENOMOTO_MIP_PATHVAR` (analysis/nodesep_20261222 の 5 節、既定では回さない): ノードの分離で、同じ点に対して経路の集約を
                // 条件を 1 つずつ変えて回し直し、作れた段の数を `GAP4 PATHDIAG` の行 (`var` 1〜4) に出す。候補は捨てる (乱数は進む)。
                // 1 = LP の元の行だけ (カットの行を集約に使わない)、2 = 可変上下界を使わない、3 = 根の最後の分離のときの大域の上下界、4 = 今のノードの上下界、
                // 5 = すき間のある行を使わない
                if light && !self.params.submip && env_str!("ENOMOTO_MIP_PATHVAR").is_some() {
                    let mut tmp = Vec::new();
                    PATHDIAG_VAR.with(|c| c.set(1));
                    self.path_aggregation_highs(&vars, &lp_rows[..p.m.min(lp_rows.len())], &mut tmp, &mut push);
                    tmp.clear();
                    PATHDIAG_VAR.with(|c| c.set(2));
                    let v2 = CutVars { vb: None, ..vars };
                    self.path_aggregation_highs(&v2, lp_rows, &mut tmp, &mut push);
                    tmp.clear();
                    if let Some((rl, ru)) = PATHDIAG_ROOT_GB.with(|c| c.borrow().clone()) {
                        let (mut lo3, mut up3) = (lo.clone(), up.clone());
                        lo3[..n].copy_from_slice(&rl);
                        up3[..n].copy_from_slice(&ru);
                        PATHDIAG_VAR.with(|c| c.set(3));
                        let v3 = CutVars { lo: &lo3, up: &up3, ..vars };
                        self.path_aggregation_highs(&v3, lp_rows, &mut tmp, &mut push);
                        tmp.clear();
                    }
                    let (mut lo4, mut up4) = (lo.clone(), up.clone());
                    for j in 0..n {
                        lo4[j] = if is_int[j] { (self.dom.lo[j] - FEASTOL).ceil() } else { self.dom.lo[j] };
                        up4[j] = if is_int[j] { (self.dom.up[j] + FEASTOL).floor() } else { self.dom.up[j] };
                    }
                    PATHDIAG_VAR.with(|c| c.set(4));
                    let v4 = CutVars { lo: &lo4, up: &up4, ..vars };
                    self.path_aggregation_highs(&v4, lp_rows, &mut tmp, &mut push);
                    tmp.clear();
                    // 5 = すき間のある行を経路に使わない (`ENOMOTO_MIP_PATHH_SLACK=0` と同じ、HiGHS と同じ)
                    PATHDIAG_VAR.with(|c| c.set(5));
                    self.path_aggregation_highs(&vars, lp_rows, &mut tmp, &mut push);
                    PATHDIAG_VAR.with(|c| c.set(0));
                }
            }
            tag(&mut cands[nsrc0..], sepprof::SRC_PATHH);
            nsrc0 = cands.len();
            sepprof::lap(sepprof::T_PATHH, &mut lap);
            if !lasso_rep && (!highs_only || old_only) && alloc_run(sepprof::SRC_PATH) && self.sep_src_on(sepprof::SRC_PATH, light) {
                // 根で並列の分離なら、集約した行を順に集めてからカットの生成と仕上げを並列に行う (集約は逐次と同じ順で、
                // カットの有無で経路を変えないので結果は逐次と同じ。`ENOMOTO_MIP_PATH_STOP_ON_CUT` では逐次)
                let par_path = self.params.threads > 1
                    && !light
                    && !self.params.submip
                    && self.pool.is_none()
                    && !gen_old()
                    && env_str!("ENOMOTO_MIP_PATH_STOP_ON_CUT").is_none()
                    && env_str!("ENOMOTO_MIP_SEP_SEQ").is_none()
                    && env_str!("ENOMOTO_MIP_PATH_SEQ").is_none();
                if par_path {
                    self.sep.path_collect = Some(Vec::new());
                    self.path_aggregation(&vars, lp_rows, &mut cands, &mut push, max_starts);
                    let bases = self.sep.path_collect.take().unwrap_or_default();
                    let inc = self.incumbent.as_ref().map(|(_, v)| v.as_slice());
                    let (by_row, cpu) = gen_cuts_parallel(&bases, sep_threads(self.sep_budget_threads()), &vars, use_flow_cover(), n, lp_rows, &self.smat.cut_int, &sglo, &sgup, x, inc, self.p, sep_deadline(self.deadline), self.cost_norm_k());
                    self.sstat.sep_par_cpu += cpu;
                    for cs in by_row {
                        cands.extend(cs);
                    }
                } else {
                    self.path_aggregation(&vars, lp_rows, &mut cands, &mut push, max_starts);
                }
            }
        }
        if dbg_sep {
            eprintln!("SEP path {:.3}s cands {}", sep_t0.elapsed().as_secs_f64(), cands.len());
        }
        if super::lassoagg::log_on() && !light {
            super::lassoagg::report();
        }
        tag(&mut cands[nsrc0..], sepprof::SRC_PATH);
        nsrc0 = cands.len();
        sepprof::lap(sepprof::T_PATH, &mut lap);
        // 多品種フローの cut-set の集約 (SCIP の `sepa_mcf.c` の移植、[`super::mcf`])。既定は `auto` (2026-10-29、analysis/mergeall_20261028.md)。
        // `ENOMOTO_MIP_SEPA_MCF=0` (`off`) で使わない。`ENOMOTO_MIP_SEPA_MCF=1` (`root`) で根だけ、
        // `nodes` でノードの分離でも使う。`auto` (`auto-nodes`) は固定費用ネットワーク型 ([`fixed_charge_network`]) でない問題でだけ使う
        // (VUB の行が大半の 1 品種の網 mc11・n3700 系などでは、1 節点の cut-set は経路集約と flow cover のカットとほぼ同じで、
        // 根の下界は揺れの範囲でしか変わらない。analysis/mcf_cuts_20261028.md)。網は最初に呼ばれたときに元の行から一度だけ探す
        let mcf_mode = Some(env_str!("ENOMOTO_MIP_SEPA_MCF").unwrap_or("auto")).filter(|&m| m != "0" && m != "off");
        let mcf_on = mcf_mode.is_some_and(|m| !light || m.ends_with("nodes"))
            && (!mcf_mode.is_some_and(|m| m.starts_with("auto")) || !self.mcf_fc_network())
            && !self.params.submip
            && mr >= p.m;
        if mcf_on && self.sep_src_on(sepprof::SRC_MCF, light) {
            let nets = self.mcf_networks();
            if !nets.is_empty() {
                let t0 = std::time::Instant::now();
                let mut rlo = &lo[n..];
                let mut rup = &up[n..];
                let mut duals = self.lp.row_duals();
                let max_aggs = super::dyncount_cuts::val(super::dyncount_cuts::MCF_AGGS, rmcut!("ENOMOTO_T_MIP_MCF_MAX_AGGS", 400usize, crate::mip::rmcut::NO_CAP, usize));
                let single = env_str!("ENOMOTO_MIP_MCF_NO_SINGLE").is_none();
                // 試作 `ENOMOTO_MIP_DEPDROP` の `c` ([`Self::mcf_networks`]): 網の行の番号 p.m 以降は消した等式 (LP の外)。元の行の後ろに
                // それを足した写し (活動量は x から、境界は右辺、双対値は 0) で集約し、その行の活動量の変数は右辺の定数に置き換える
                let aux = self.smat.depdrop_aux.clone();
                let m0 = p.m;
                let (ext_rows, ext_act, ext_lo, ext_up);
                let (agg_rows, agg_act): (&[Vec<(usize, f64)>], &[f64]) = match aux.as_deref() {
                    Some(aux) => {
                        ext_rows = lp_rows[..m0].iter().cloned().chain(aux.iter().map(|(r, _)| r.clone())).collect::<Vec<_>>();
                        ext_act = act[..m0].iter().copied().chain(aux.iter().map(|(r, _)| r.iter().map(|&(j, a)| a * x[j]).sum::<f64>())).collect::<Vec<f64>>();
                        ext_lo = rlo[..m0].iter().copied().chain(aux.iter().map(|&(_, b)| b)).collect::<Vec<f64>>();
                        ext_up = rup[..m0].iter().copied().chain(aux.iter().map(|&(_, b)| b)).collect::<Vec<f64>>();
                        duals.truncate(m0);
                        duals.resize(m0 + aux.len(), 0.0);
                        rlo = &ext_lo;
                        rup = &ext_up;
                        (&ext_rows, &ext_act)
                    }
                    None => (&lp_rows[..mr], &act),
                };
                let aggs = super::mcf::aggregations(&nets, agg_rows, agg_act, rlo, rup, &duals, super::dyncount_cuts::val(super::dyncount_cuts::MCF_CLUSTERS, tunable!("ENOMOTO_T_MIP_MCF_CLUSTERS", 5usize, usize)), max_aggs, single);
                let mut agg = vec![0.0f64; n];
                let mut in_agg = vec![false; n];
                let mut touched: Vec<usize> = Vec::new();
                let n_start = cands.len();
                for wts in &aggs {
                    if self.time_up() {
                        break;
                    }
                    for &j in &touched {
                        agg[j] = 0.0;
                        in_agg[j] = false;
                    }
                    touched.clear();
                    for &(i, w) in wts {
                        for &(j, a) in &agg_rows[i] {
                            if !in_agg[j] {
                                in_agg[j] = true;
                                touched.push(j);
                            }
                            agg[j] += w * a;
                        }
                    }
                    touched.sort_unstable();
                    let mut base = base_terms(&touched, &agg, n, wts.iter().fold(f64::INFINITY, |m, t| m.min(t.1.abs())), &vars, |g| wts.iter().for_each(|&(i, w)| add_col_mag(g, w, &agg_rows[i])));
                    let mut slk: Vec<(usize, f64)> = wts.iter().filter(|&&(i, _)| aux.is_none() || i < m0).map(|&(i, w)| (n + i, -w)).collect();
                    slk.sort_unstable_by_key(|&(k, _)| k);
                    base.extend(slk);
                    // 消した等式の活動量は右辺 b に固定: Σ w (a x) - Σ_{LP の行} w s = Σ_{消した等式} w b
                    let rhs0: f64 = wts.iter().filter(|&&(i, _)| i >= m0 && aux.is_some()).map(|&(i, w)| w * rlo[i]).sum();
                    let n0 = cands.len();
                    for c in generate_cuts(&vars, &base, rhs0, use_flow_cover(), true) {
                        push(Some(c), &mut cands, self);
                    }
                    keep_best(&mut cands, n0, self.p, self.cost_norm_k());
                }
                super::dyncount_cuts::mark(super::dyncount_cuts::MCF_CLUSTERS, true, true);
                super::dyncount_cuts::mark(super::dyncount_cuts::MCF_AGGS, aggs.len() > max_aggs / 2, aggs.len() >= max_aggs);
                if env_str!("ENOMOTO_MIP_DEBUG_MCF").is_some() {
                    eprintln!("MCF sep: {} aggregations, {} cands, {:.3}s", aggs.len(), cands.len() - n_start, t0.elapsed().as_secs_f64());
                }
            }
        }
        tag(&mut cands[nsrc0..], sepprof::SRC_MCF);
        nsrc0 = cands.len();
        sepprof::lap(sepprof::T_MCF, &mut lap);
        // tableau 行 (診断用 `ENOMOTO_MIP_DEBUG_NO_TAB_CUTS`: 使わない)
        let mut basics: Vec<(usize, f64)> = Vec::new();
        let tab_mr = if env_str!("ENOMOTO_MIP_DEBUG_NO_TAB_CUTS").is_some() { 0 } else { mr };
        for s in 0..tab_mr {
            let k = self.lp.basic_var(s);
            if k < n && self.smat.cut_int[k] && !self.tubr_no_gomory(k) {
                let v = x[k];
                let f = v - v.floor();
                if f > 1e-3 && f < 1.0 - 1e-3 {
                    basics.push((s, f * (1.0 - f) / self.lp.dse_weight(s).max(1e-8)));
                }
            }
        }
        let nint = p.nint;
        // 根の tableau 行の数の上限: `ENOMOTO_T_MIP_TAB_ROWS_BASE` (200) + `ENOMOTO_T_MIP_TAB_ROWS_FRAC` (0.1) x min(行, 整数列)
        // (試作で変えられるようにしたもの。mzzv42z では 1200 行から候補 1295 本を作り、選択で採るのは 27 本)
        // 診断用 (`ENOMOTO_MIP_DEBUG_TAB_ROOT_OFF`、analysis/dualeq2_20261113.md): 根の (light でない) 分離で tableau 行を使わない。
        // 値に `m` を含めば主の根、`s` を含めばサブ MIP の根
        let tab_root_off = !light && env_str!("ENOMOTO_MIP_DEBUG_TAB_ROOT_OFF").is_some_and(|v| v.contains(if self.params.submip { 's' } else { 'm' }));
        let limit = if light {
            let r = super::dyncount_cuts::val(super::dyncount_cuts::NODE_TAB_ROWS, rmcut!("ENOMOTO_T_MIP_NODE_TAB_ROWS", 50usize, crate::mip::rmcut::NO_CAP, usize));
            super::dyncount_cuts::mark(super::dyncount_cuts::NODE_TAB_ROWS, basics.len() > r / 2, basics.len() > r);
            r
        } else if tab_root_off {
            0
        } else {
            tunable!("ENOMOTO_T_MIP_TAB_ROWS_BASE", 200usize, usize) + (tunable!("ENOMOTO_T_MIP_TAB_ROWS_FRAC", 0.1, f64) * (mr.min(nint + self.p.lost_int)) as f64) as usize
        };
        // 試作 `ENOMOTO_MIP_SEPALLOC` の `a`: 飛ばすラウンドは 0 行、倍率は行の数の上限に掛ける
        let limit = if !alloc_run(sepprof::SRC_TAB) { 0 } else { alloc_scale(sepprof::SRC_TAB, limit) };
        // `ENOMOTO_MIP_TAB_HIGHS_RULES`: HiGHS の HighsTableauSeparator と同じ行の選び方。`dse_weight` は 1 を返すだけなので
        // 既定のスコアは f(1-f) で、密な行 (基底逆行列の行の非零が多い) が不利にならない。HiGHS は
        // (1) 基底逆行列の行 w を先に全部計算し、スコア = f(1-f) / ||w||^2 (w_i は行 i の最大係数で拡大縮小) で並べる、
        // (2) w の最大/最小の比が 1e4 を超える行は使わない、(3) 集約で増える非零 (集約行の長さ - w の非零) の 10 倍が
        // 10000 + 列数 を超える行は使わない (fill の予算)、(4) 最初にカットが出た行のスコアを基準に、その 0.0025 倍
        // (カットが 50 本を超えたら 0.01 倍) を下回ったら止める。30n20b8 では集約行の平均非零が 4400-5000 で、200 行の
        // カット生成 + finish_cut に 1 ラウンド 0.45 秒かかっていた (HiGHS は tableau のカットを 1 本も作らず 0.002-0.012 秒)。
        // 実測 (根のループ全体の時間 / 最後の下界): neos-1456979 0.58 -> 0.38 秒 (154 のまま)、qnet1 0.54 -> 0.33 秒
        // (15654 -> 15745)、neos-911970 0.42 -> 0.28 秒 (47.26 のまま)、h80x6320d 2.00 -> 1.84 秒 (5936 -> 5926) だが、
        // 30n20b8 は 2.41 -> 2.08 秒で下界 151 -> 88.5 (fill の予算なしでも 102: 停止規則が密なカットを切り、こちらは
        // mod-k などの代わりに tableau 行の密なカットで下界を得ている)。既定では使わない
        // 試作 `ENOMOTO_MIP_GAP4` の `t` (既定では使わない。analysis/gap4mem_20261111.md): LP の元の行が `ENOMOTO_T_MIP_GAP4_TAB_M` (20000) 以上の
        // 問題でだけ HiGHS の選び方を使う。neos-873061 (9.3 万行) では既定の密な tableau カット (1 本 約 4300 非零) で 1 ラウンドの LP が重く、
        // HiGHS の選び方で根の下界が 104.7 → 109.5・111.4 に上がる。害の出た 30n20b8・roll3000・nw04 はどれも 2300 行以下
        // 試作 `ENOMOTO_MIP_TAB_HIGHS_SIG` (gate2、既定では使わない、analysis/gate2_20261117/tab/README.md): 根の最初の tableau の分離
        // (`light` でない呼び出しで、行が 1 つ以上使われたもの) は既定の選び方で行い、その作業量 W = (集約行の非零の合計) / (LP の非零 + 列) と、
        // HiGHS の fill の予算を超える行の割合 fw を測る。W ≥ `ENOMOTO_T_MIP_TAB_SIG_W` (2.5) で、連続列の割合が `ENOMOTO_T_MIP_TAB_SIG_CONT` (0.6)
        // 未満なら、以後の呼び出し (ノードを含む) で HiGHS の選び方を使う (2026-11-18 に初めのシグモイドを普通の if にし、連続列の割合を足した:
        // 連続列の多い kasai・binkar10_1・dcmulti は HiGHS の選び方で遅く、kasai は根の下界も悪い。README.md 10 節)。58 問では W が大きい問題 (qnet1 7.1・10teams 18.8・neos-911970 7.0・
        // mc11 2.6) で速く、W が小さい問題 (roll3000 1.2・nw04 0.66・mik-250 0.98・mas76 0.84) で遅かった。fw が `ENOMOTO_T_MIP_TAB_SIG_FW` (0.9) 以上なら
        // (30n20b8・nw04 のように fill の予算で tableau 行が全部外れ、その密なカットで下界を得る問題) 既定の選び方のまま (値 `n` なら HiGHS の選び方で
        // fill の予算だけ外す。根だけの試しで 30n20b8 の根の下界が 139.9 → 129.8 と悪く、既定のまま (`1`) は 139.9)
        // 値 `r` は根 (`light` でない分離) だけ HiGHS の選び方にし、ノードの分離は既定のまま (rococoC10-001000 は根のカットが既定と同じで、
        // 木のノードの分離から道筋が分かれていた。analysis/gate2_20261117/tab/README.md 10 節)
        let tab_sig_mode = env_str!("ENOMOTO_MIP_TAB_HIGHS_SIG");
        // 裏のカットの写しは主の決めた選び方を使う ([`super::solver::BG_TAB_SIG`])
        if tab_sig_mode.is_some() && self.sep.tab_sig == 0 {
            self.sep.tab_sig = super::solver::BG_TAB_SIG.with(|c| c.get());
        }
        let tab_sig_measure = tab_sig_mode.is_some() && self.sep.tab_sig == 0 && !light;
        let tab_rules = env_str!("ENOMOTO_MIP_TAB_HIGHS_RULES").is_some()
            || (super::solver::gap4('t') && p.m >= tunable!("ENOMOTO_T_MIP_GAP4_TAB_M", 20000usize, usize))
            || (tab_sig_mode.is_some() && self.sep.tab_sig >= 2 && !(light && tab_sig_mode == Some("r")));
        let tab_nofill = tab_sig_mode.is_some() && self.sep.tab_sig == 3;
        let mut w_cache: Vec<Vec<f64>> = Vec::new();
        if tab_rules {
            // 行の最大係数 (LP 行、スラック列を含まない)
            let row_max: Vec<f64> = lp_rows.iter().map(|r| r.iter().fold(0.0f64, |m, &(_, a)| m.max(a.abs()))).collect();
            let mut scored: Vec<(usize, f64, Vec<f64>)> = Vec::new();
            for &(s, _) in &basics {
                let w = self.lp.basis_inverse_row(s);
                let (mut norm2, mut wmin, mut wmax, mut cnt) = (0.0f64, f64::INFINITY, 0.0f64, 0usize);
                for i in 0..mr {
                    let sw = row_max[i] * w[i].abs();
                    if sw <= 1e-6 {
                        continue;
                    }
                    wmin = wmin.min(sw);
                    wmax = wmax.max(sw);
                    norm2 += sw * sw;
                    cnt += 1;
                }
                if cnt <= 1 || wmax / wmin > 1e4 {
                    continue;
                }
                let k = self.lp.basic_var(s);
                let f = x[k] - x[k].floor();
                scored.push((s, f * (1.0 - f) / norm2, w));
            }
            scored.sort_by(|a, b| b.1.total_cmp(&a.1));
            scored.truncate(limit);
            basics = scored.iter().map(|&(s, sc, _)| (s, sc)).collect();
            w_cache = scored.into_iter().map(|(_, _, w)| w).collect();
        } else {
            // 試作 `ENOMOTO_T_MIP_TAB_DENS_ALPHA` = α (既定 0 = 使わない。gate2 の tab の次、analysis/gate2_20261117/tab/README.md 14 節): 行の点数を
            // f(1−f) / d^α にして並べ替えだけを変える (HiGHS の fill の予算・比の上限・止め方は入れないので、密な行は後回しになるが消えない)。
            // d は `ENOMOTO_MIP_TAB_DENS` で選ぶ: `a` (既定) = 基底逆行列の行 w の非零の数、`b` = w の非零の行の長さの和 (集約行の非零の上からの見積り)、
            // `c` = HiGHS と同じ ||w||² (w_i は行 i の最大係数で拡大縮小。α = 1 で HiGHS の点数)。候補の行ごとに BTRAN を 1 回余分に解く
            let dens_alpha = tunable!("ENOMOTO_T_MIP_TAB_DENS_ALPHA", 0.0, f64);
            if dens_alpha > 0.0 && !basics.is_empty() {
                let kind = env_str!("ENOMOTO_MIP_TAB_DENS").unwrap_or("a");
                let row_max: Vec<f64> = if kind == "c" { lp_rows.iter().map(|r| r.iter().fold(0.0f64, |m, &(_, a)| m.max(a.abs()))).collect() } else { Vec::new() };
                for e in basics.iter_mut() {
                    let w = self.lp.basis_inverse_row(e.0);
                    let wmax = w.iter().fold(0.0f64, |m, v| m.max(v.abs()));
                    let keep = 1e-9 * wmax;
                    let d = match kind {
                        "b" => (0..mr).filter(|&i| w[i].abs() > keep).map(|i| lp_rows[i].len().max(1)).sum::<usize>() as f64,
                        "c" => (0..mr).map(|i| row_max[i] * w[i].abs()).filter(|&sw| sw > 1e-6).map(|sw| sw * sw).sum::<f64>(),
                        _ => (0..mr).filter(|&i| w[i].abs() > keep).count() as f64,
                    };
                    e.1 /= if kind == "c" { d.max(1e-12) } else { d.max(1.0) }.powf(dens_alpha);
                }
            }
            basics.sort_by(|a, b| b.1.total_cmp(&a.1));
        }
        // `ENOMOTO_T_MIP_TAB_NNZ_BUDGET` = B (>0 で有効): 1 ラウンドの集約の手間 (w の非零の行の長さの合計) の上限を
        // B * (列数 + LP の非零) にする。BTRAN の直後に手間が分かるので、上限を超える (密な) 行は集約せずに飛ばし、
        // 後ろの疎な行で埋める (候補は limit の 3 倍まで見て、使う行は limit まで)。既定では使わない (0):
        // 30n20b8 は w の非零が平均 5 しかなく、LP の行そのものが密 (集約行 4400-7700 非零) で、根の最初のラウンドの
        // 下界 43 -> 81 は密な行からの 1 本のカットによる。予算をかけると分離は 0.3 -> 0.1 秒/ラウンドになるが、
        // 根の下界が 151 -> 92 (B=2), 109 (B=5), 105 (B=20) に下がる。neos-911970 は B=2,5 で根のラウンドが減り
        // 木の下界 53.1 -> 51 に悪化、qnet1 は 4.5 -> 3.0 秒と速くなり、neos-1456979・h80x6320d はほぼ変わらない
        let lp_nnz: usize = lp_rows.iter().map(|r| r.len()).sum();
        let nnz_budget_mult = tunable!("ENOMOTO_T_MIP_TAB_NNZ_BUDGET", 0.0, f64);
        let nnz_budget = if nnz_budget_mult > 0.0 { nnz_budget_mult * (n + lp_nnz) as f64 } else { f64::INFINITY };
        let mut work_used = 0.0f64;
        let mut n_budget_skip = 0usize;
        // `ENOMOTO_MIP_TAB_NNZ_CBC` (既定で使う、2026-10-30、analysis/cbcimpl_20261029.md。`0` か `off` で使わない): CglGomory (CglGomory.cpp の `nReasonable`) と同じく、行をスコアの順に試し、
        // 作ったカットの非零の数の合計が予算に届いたら止める (届いた行のカットは入れる。密な行を飛ばして後ろの行で埋めることはしない)。
        // 予算は根で max(5n, nnz/8 + min(10000, nnz + 2m)) (最初のラウンドは min を取らず 10000、さらに + nnz/2)、ノード (`light`) で
        // max(2n, nnz/8 + 200) (n は列、m は LP の行、nnz は LP の非零)。`ENOMOTO_T_MIP_TAB_NNZ_BUDGET`・`ENOMOTO_MIP_TAB_HIGHS_RULES`
        // と一緒には使わない。以前の似た試み (その 2 つ) は 30n20b8 の根の下界を下げた。
        // 値が `root` なら根だけ、`node` ならノードだけに予算をかける (切り分け用)
        let tab_cbc_mode = Some(env_str!("ENOMOTO_MIP_TAB_NNZ_CBC").unwrap_or("1")).filter(|&m| m != "0" && m != "off");
        let tab_cbc_on = match tab_cbc_mode {
            None => false,
            Some("root") => !light,
            Some("node") => light,
            Some(_) => true,
        };
        let mut tab_cbc_left: Option<i64> = if tab_cbc_on && !tab_rules && !nnz_budget.is_finite() {
            let (nz, nn, mm) = (lp_nnz as i64, n as i64, mr as i64);
            Some(if light {
                (2 * nn).max(nz / 8 + 200)
            } else {
                let first = self.sep.sep_pass == 0;
                let add = if first { 10_000 } else { 10_000i64.min(nz + 2 * mm) };
                (5 * nn).max(nz / 8 + add) + if first { nz / 2 } else { 0 }
            })
        } else {
            None
        };
        // 根の予算の効きすぎ (mc11・ns1208400 で解けなくなる) を抑える (0 で無効):
        // - `ENOMOTO_T_MIP_TAB_NNZ_GAIN` = tol (既定 1e-4、2026-10-30): 根で直前のラウンドの目的値の相対的な伸びが tol を超える (最初のラウンドを含む)
        //   あいだは予算をかけない。下界が止まってから予算をかける。58 問・Mittelmann で既定 (予算なし) とほぼ同じ (SGM +1.4%・−0.2%、
        //   解けた数 ±0・+1)。予算だけ (0) では mc11・ns1208400 が解けなくなる
        // - `ENOMOTO_T_MIP_TAB_NNZ_LATE` = R (試作、既定 0): 根のループの R ラウンド目からは予算をかけない (mc11 は後半のラウンドで候補が 3〜5 割減り、下界が止まる)
        // - `ENOMOTO_T_MIP_TAB_NNZ_CUTCAP` = k (試作、既定 0): カット 1 本が予算から引く非零を 予算 / k までにする (ns1208400 は 1 本約 1500 非零で、
        //   予算で 1 ラウンド約 13 行しか使えない)
        if !light && tab_cbc_left.is_some() {
            let late = tunable!("ENOMOTO_T_MIP_TAB_NNZ_LATE", 0usize, usize);
            let gain_tol = tunable!("ENOMOTO_T_MIP_TAB_NNZ_GAIN", 1e-4, f64);
            if (late > 0 && self.sep.sep_pass >= late) || (gain_tol > 0.0 && self.sep.sep_last_gain > gain_tol) {
                tab_cbc_left = None;
            }
        }
        let tab_cut_cap: i64 = {
            let k = tunable!("ENOMOTO_T_MIP_TAB_NNZ_CUTCAP", 0.0, f64);
            match tab_cbc_left {
                Some(b) if k > 0.0 => ((b as f64 / k).ceil() as i64).max(1),
                _ => i64::MAX,
            }
        };
        let tab_cbc_init = tab_cbc_left;
        // `ENOMOTO_T_MIP_TAB_MEMCAP` (既定 1 億、2026-11-29、0 で使わない): tableau の候補の非零の合計の上限 (メモリの安全網。候補 1 本の非零は
        // 16 バイトなので 1 億で約 1.6 GB)。`ENOMOTO_MIP_TAB_NNZ_CBC` の予算 (目的値が伸びている間はかけない) とは別に、届いたらそれより後ろの行の
        // カットは入れない (予算と同じ形)。rail02 (5.5 万行・19 万列) の 4 スレッドでは、根の最初の 2 ラウンドで密な候補を 1 ラウンドに 8〜11 GB ため、
        // 機械のメモリ (約 14 GB) を越えて OOM で落ちていた (analysis/hang_20261129 の 6 節)
        let tab_memcap = tunable!("ENOMOTO_T_MIP_TAB_MEMCAP", 100_000_000i64, i64);
        let mut tab_mem_left: i64 = if tab_memcap > 0 { tab_memcap } else { i64::MAX };
        let mut tab_mem_hit = false;
        // 数え `ENOMOTO_MIP_DYNCOUNT` ([`super::dyncount::TabRows`]): 根の分離で、上限で切る前の行の数と、行の区切りごとの成果 (道筋は変えない)
        let mut dc_tab = (!light && !self.params.submip && super::dyncount::on()).then(|| super::dyncount::TabRows::new(self.sep.sep_pass, basics.len(), limit));
        if !tab_rules {
            basics.truncate(if nnz_budget.is_finite() { 3 * limit } else { limit });
        }
        // `ENOMOTO_MIP_TAB_BUDGET` (試作): HiGHS の `HighsTableauSeparator` と同じく、試す tableau 行の数の累計に上限
        // 5000 + 50 x (呼び出し回数) + (LP の反復の累計) / 10 を設け、超えたら tableau の分離をしない (1 回に試す行は
        // 残りの予算と上の limit の小さい方)。mzzv42z では毎ラウンド 1200 行を試していた (HiGHS は数ラウンドで予算を使い切る)。
        // また基底逆行列の行の非零が 1 つの行 (元の行そのもの、行ごとの分離と同じ) は飛ばす
        let tab_budget = env_str!("ENOMOTO_MIP_TAB_BUDGET").is_some() && !self.params.submip;
        if tab_budget {
            let max_tries = 5000 + 50 * self.sstat.tab_calls as i64 + (self.lp.total_iterations() / 10) as i64 - self.sstat.tab_tries as i64;
            self.sstat.tab_calls += 1;
            let keep = if max_tries <= 0 { 0 } else { (max_tries as usize).min(basics.len()) };
            basics.truncate(keep);
            self.sstat.tab_tries += basics.len().min(limit) as u64;
        }
        sepprof::lap(sepprof::T_TABSEL, &mut lap);
        let mut agg = vec![0.0; n];
        let tab_fc = use_flow_cover() && env_str!("ENOMOTO_MIP_TAB_FC").is_some();
        // 診断 (`ENOMOTO_MIP_DEBUG_SEP`): tableau 行の内訳の時間 (BTRAN, 集約, カット生成 + finish_cut) と行の非零数
        let (mut t_btran, mut t_agg, mut t_gen) = (0.0f64, 0.0f64, 0.0f64);
        let (mut n_rows_used, mut w_nnz_total, mut base_nnz_total, mut n_fill_skip) = (0usize, 0usize, 0usize, 0usize);
        let mut n_fill_would = 0usize;
        let cands_before_tab = cands.len();
        let mut best_score = -1.0f64;
        // 根の分離 (木を分け合う前、サブ MIP でない) で既定の行の選び方なら、tableau 行のカットの生成と仕上げ (分離の時間の
        // 大半: 30n20b8・blp-ar98・graph20-20-1rand で 8 割) を複数のスレッドで行う (`ENOMOTO_MIP_SEP_SEQ` で逐次)。
        // 行の選択と集約は逐次で今までと同じ順に行い、行ごとの候補 (keep_best 後) を同じ順につなぐので結果は逐次と同じ
        let par_threads = sep_threads(self.sep_budget_threads());
        let par = par_threads > 1
            && !light
            && !self.params.submip
            && self.pool.is_none()
            && !gen_old()
            && !tab_rules
            && !nnz_budget.is_finite()
            && env_str!("ENOMOTO_MIP_SEP_SEQ").is_none();
        super::hnfcut::set_kind('c');
        let hnfcut_st = super::hnfcut::snapshot();
        let cutclq_st = super::cutclq::snapshot();
        let cutclq_ref = &cutclq_st;
        if par {
            // 集約行を全部ためてからスレッドに配る形 (以前) は、密な tableau 行の問題で集約行を一度に全部持っていた
            // (rail01 の 4 スレッドで約 2.2 GB、analysis/biglp_20261121 4 節)。ここでは、この (主の) スレッドが今までと同じ順で
            // 行の BTRAN と集約を 1 行ずつ行い、番号つきで作業のスレッドに渡す (待ち行列は作業のスレッドの数の 2 倍まで)。
            // 作業のスレッドはカットを作って (番号, 候補) を返し、主は番号の順に受け取って予算を引き `cands` に足す。
            // 行の選び方・集約・カットの生成・つなぐ順は以前と同じなので、候補も以前と同じ (時間切れで止まったときだけ違う)。
            // `ENOMOTO_MIP_TAB_NNZ_CBC` の予算に届いたら、それより後ろの行のカットは以前も捨てていたので、後ろの行は作らない
            // (集約行の照合の記録・行の数の診断に関わるとき (`ENOMOTO_MIP_FACE_TAB_SKIP`・`ENOMOTO_MIP_TAB_HIGHS_SIG` の測り・
            // `ENOMOTO_MIP_DEBUG_SEP`) は以前と同じく全部作る)
            // `ENOMOTO_MIP_SEP_TAB_STREAM=0` (比べ用): 以前と同じく集約行を全部作ってから作業のスレッドに渡し、予算に届いても後ろの行を作る
            // (候補は同じ。メモリと時間だけが以前の形になる)
            let stream = env_str!("ENOMOTO_MIP_SEP_TAB_STREAM").is_none_or(|v| v != "0");
            let mut held: Vec<Vec<(usize, f64)>> = Vec::new();
            let stop_at_budget = stream && !tab_sig_measure && !dbg_sep && env_str!("ENOMOTO_MIP_FACE_TAB_SKIP").is_none();
            let t0 = std::time::Instant::now();
            // 作業のスレッドが読むものは写しにする (主は同時に `self` の LP・照合の記録を使うので、`self` を借りたままにしない)
            let cut_int_v = self.smat.cut_int.clone();
            let inc_v: Option<Vec<f64>> = self.incumbent.as_ref().map(|(_, v)| v.clone());
            let (cut_int, glo, gup) = (&cut_int_v[..], &sglo[..], &sgup[..]);
            let inc = inc_v.as_deref();
            let (pp, lp_rows_ref, vars_ref, cn_k) = (self.p, lp_rows, &vars, self.cost_norm_k());
            let hnfcut_ref = &hnfcut_st;
            let nth = par_threads.min(basics.len().min(limit).max(1));
            let deadline = sep_deadline(self.deadline);
            // `ENOMOTO_MIP_SUBMIP_HALT`: 止める合図も見る (別スレッドには引き継がれないので取り出して渡す)
            let halt_flag = crate::cancel::inherit().flag();
            let halt_ref = &halt_flag;
            let stop = std::sync::atomic::AtomicBool::new(false);
            let stop_ref = &stop;
            // `ENOMOTO_MIP_ROOTPAR_CUT` ([`rootpar_cut`]、2026-11-26 から既定): 1 行の 2 つの側 (集約行とその符号を変えた行) を別の仕事にし (`s`)、主も
            // 待つ間に仕事を取って作る (`m`)。仕事は (番号, 集約行, 側: 0・1、2 は両方) で、行の候補は側 0・1 の順につなぐ
            // (側ごとに `keep_best` するので、つないだ候補は両方を 1 つの仕事で作ったときと同じ)
            let rpc_split = rootpar_cut('s');
            let rpc_main = rootpar_cut('m');
            let (job_tx, job_rx) = std::sync::mpsc::sync_channel::<(usize, std::sync::Arc<Vec<(usize, f64)>>, u8)>(2 * nth);
            let job_rx = std::sync::Mutex::new(job_rx);
            let job_rx_ref = &job_rx;
            let (res_tx, res_rx) = std::sync::mpsc::channel::<(usize, u8, Vec<Candidate>)>();
            // 側を分けたときの、片側だけ届いた行
            let mut partial: crate::fixhash::HashMap<usize, (u8, Vec<Candidate>)> = crate::fixhash::HashMap::default();
            let mut put = |pending: &mut std::collections::BTreeMap<usize, Vec<Candidate>>, k: usize, side: u8, cs: Vec<Candidate>| {
                if side == 2 {
                    pending.insert(k, cs);
                } else if let Some((s0, c0)) = partial.remove(&k) {
                    let (mut a, b) = if s0 == 0 { (c0, cs) } else { (cs, c0) };
                    a.extend(b);
                    pending.insert(k, a);
                } else {
                    partial.insert(k, (side, cs));
                }
            };
            // 番号の順につなぐ: 届いた行の候補を `pending` に置き、`next` 番から順に足す。予算に届いたら `exhausted`
            let mut pending: std::collections::BTreeMap<usize, Vec<Candidate>> = std::collections::BTreeMap::new();
            let mut next = 0usize;
            let mut exhausted = false;
            let mut merge = |pending: &mut std::collections::BTreeMap<usize, Vec<Candidate>>, next: &mut usize, upto: usize, exhausted: &mut bool, cands: &mut Vec<Candidate>| {
                while *next < upto {
                    let Some(mut cs) = pending.remove(next) else { break };
                    *next += 1;
                    if *exhausted {
                        continue;
                    }
                    // `ENOMOTO_MIP_TAB_NNZ_CBC`: 逐次と同じく、予算に届いたらそれより後ろの行のカットは入れない
                    if let Some(left) = tab_cbc_left.as_mut() {
                        if *left <= 0 {
                            *exhausted = true;
                            continue;
                        }
                        *left -= cs.iter().map(|c| (c.coefs.len() as i64).min(tab_cut_cap)).sum::<i64>();
                    }
                    if tab_mem_left <= 0 {
                        tab_mem_hit = true;
                        *exhausted = true;
                        continue;
                    }
                    share_row_index(&mut cs);
                    tab_mem_left -= cs.iter().map(|c| c.coefs.len() as i64).sum::<i64>();
                    cands.extend(cs);
                }
            };
            // 1 つの仕事 (行 `base` の側 `side`) の候補を作る (作業のスレッドと、`ENOMOTO_MIP_ROOTPAR_CUT` の `m` では主も使う)
            let work = |base: &[(usize, f64)], side: u8| -> Vec<Candidate> {
                let mut cs: Vec<Candidate> = Vec::new();
                for sd in 0..2u8 {
                    if side != 2 && side != sd {
                        continue;
                    }
                    let neg: Vec<(usize, f64)>;
                    let b: &[(usize, f64)] = if sd == 0 {
                        base
                    } else {
                        neg = base.iter().map(|&(j, a)| (j, -a)).collect();
                        &neg
                    };
                    let n0 = cs.len();
                    for raw in generate_cuts(vars_ref, b, 0.0, tab_fc, false) {
                        if let Some(c) = finish_cut(raw, n, lp_rows_ref, cut_int, glo, gup, x, inc) {
                            cs.push(c);
                        }
                    }
                    keep_best(&mut cs, n0, pp, cn_k);
                }
                cs
            };
            let work_ref = &work;
            // 主が仕事を 1 つ取って作る (取れなければ `false`)。作業のスレッドが受け口を持って待っているときは取らない
            let late_now = || deadline.is_some_and(|d| std::time::Instant::now() >= d) || halt_flag.as_ref().is_some_and(|f| f.load(std::sync::atomic::Ordering::Relaxed));
            let mut main_take = |pending: &mut std::collections::BTreeMap<usize, Vec<Candidate>>, put: &mut dyn FnMut(&mut std::collections::BTreeMap<usize, Vec<Candidate>>, usize, u8, Vec<Candidate>)| -> bool {
                let job = match job_rx_ref.try_lock() {
                    Ok(g) => g.try_recv().ok(),
                    Err(_) => None,
                };
                let Some((k, base, side)) = job else { return false };
                let cs = if late_now() || stop_ref.load(std::sync::atomic::Ordering::Relaxed) {
                    Vec::new()
                } else {
                    let _hc = super::hnfcut::Guard::new(hnfcut_ref.clone());
                    let _cq = super::cutclq::Guard::new(cutclq_ref.clone());
                    work_ref(&base, side)
                };
                put(pending, k, side, cs);
                true
            };
            let mut nb = 0usize;
            // 試作 `ENOMOTO_MIP_PARHOLD` の `c` ([`super::fj::sep_hold`]): 根の段の主の分離の並列を区間に数える
            let _ph = super::fj::sep_hold(nth);
            // 作業のスレッドの手間 ([`crate::ticks`] はスレッドごと) を主の [`SEP_PAR_TICKS`] に足す (`ENOMOTO_MIP_FACEEFF2` の `b`・`ENOMOTO_MIP_SEPCLK`)
            let sep_wtk = std::sync::atomic::AtomicU64::new(0);
            let sep_wtk_ref = &sep_wtk;
            let sep_main0 = crate::ticks::total();
            let cpus: Vec<f64> = std::thread::scope(|sc| {
                let hs: Vec<_> = (0..nth)
                    .map(|_| {
                        let res_tx = res_tx.clone();
                        sc.spawn(crate::mip::domain::own(move || {
                            let _hc = super::hnfcut::Guard::new(hnfcut_ref.clone());
                            let _cq = super::cutclq::Guard::new(cutclq_ref.clone());
                            let c0 = super::cap_clock();
                            let sep_tk0 = crate::ticks::total();
                            loop {
                                let job = job_rx_ref.lock().unwrap().recv();
                                let Ok((k, base, side)) = job else { break };
                                // 求解の期限 ([`sep_deadline`]) を過ぎたら残りの行は作らない (逐次の形は行ごとに `time_up` を見る)
                                let late = deadline.is_some_and(|d| std::time::Instant::now() >= d) || halt_ref.as_ref().is_some_and(|f| f.load(std::sync::atomic::Ordering::Relaxed));
                                if late || stop_ref.load(std::sync::atomic::Ordering::Relaxed) {
                                    let _ = res_tx.send((k, side, Vec::new()));
                                    continue;
                                }
                                let cs = work_ref(&base, side);
                                drop(base);
                                let _ = res_tx.send((k, side, cs));
                            }
                            sep_wtk_ref.fetch_add((crate::ticks::total() - sep_tk0).max(0.0) as u64, std::sync::atomic::Ordering::Relaxed);
                            super::cap_clock() - c0
                        }))
                    })
                    .collect();
                drop(res_tx);
                for &(s, _) in basics.iter() {
                    if self.time_up() || n_rows_used >= limit {
                        break;
                    }
                    // 届いた行をつなぐ (予算に届いたら後ろの行は作らない)
                    while let Ok((k, side, cs)) = res_rx.try_recv() {
                        put(&mut pending, k, side, cs);
                    }
                    merge(&mut pending, &mut next, nb, &mut exhausted, &mut cands);
                    if exhausted && stop_at_budget {
                        stop_ref.store(true, std::sync::atomic::Ordering::Relaxed);
                        break;
                    }
                    let tp0 = sepprof::on().then(std::time::Instant::now);
                    let w = self.lp.basis_inverse_row(s);
                    let tp1 = sepprof::on().then(std::time::Instant::now);
                    let wmax = w.iter().fold(0.0f64, |m, v| m.max(v.abs()));
                    if wmax == 0.0 {
                        continue;
                    }
                    let wmin_keep = 1e-9 * wmax;
                    // 重みの比で落とす行は集約の前に分かる (下の `ok` と同じ判定)。集約 (Σ_i w_i a_i) を飛ばすだけで、結果は同じ
                    // (neos-4413714-turia では 1 ラウンドに約 500 行をここで集約してから全部落とし、1 秒かかっていた。analysis/losers_20261225/diag)
                    if tab_weight_reject(&w, mr, wmax, wmin_keep, tab_budget) {
                        continue;
                    }
                    let mut touched: Vec<usize> = Vec::new();
                    let mut base: Vec<(usize, f64)> = Vec::new();
                    let mut tiny: Vec<(usize, f64)> = Vec::new();
                    let mut wnz_min = f64::INFINITY;
                    for i in 0..mr {
                        let wi = w[i];
                        if wi.abs() <= wmin_keep {
                            continue;
                        }
                        wnz_min = wnz_min.min(wi.abs());
                        for &(j, a) in &lp_rows[i] {
                            if agg[j] == 0.0 {
                                touched.push(j);
                            }
                            agg[j] += wi * a;
                            if agg[j] == 0.0 {
                                agg[j] = 1e-300;
                            }
                        }
                        base.push((n + i, -wi));
                    }
                    let ok = wmax / wnz_min <= 1e6 && !(tab_budget && base.len() <= 1) && !cut_rows_amplified(&w[..mr], wmin_keep, self.p.m);
                    for &j in &touched {
                        let v = agg[j];
                        if v.abs() > 1e-11 && ok {
                            base.push((j, v));
                        } else if ok && v.abs() > 1e-300 {
                            tiny.push((j, v));
                        }
                        agg[j] = 0.0;
                    }
                    keep_tiny_terms(&mut base, &mut tiny, n, &vars, |g| tab_col_mag(g, &w, wmin_keep, lp_rows));
                    if !ok {
                        continue;
                    }
                    // 最適面の頂点での分離の照合 (逐次の経路と同じ。`ENOMOTO_MIP_EFFFIX` の `t` なら、照合を使う診断のときだけ)
                    if self.sep.tab_memo_mode != 0 && tab_memo_used() {
                        use std::hash::{Hash, Hasher};
                        let q = |v: f64| -> i64 { (v * 1e9).round() as i64 };
                        let mut hs = std::collections::hash_map::DefaultHasher::new();
                        for &(j, a) in &base {
                            j.hash(&mut hs);
                            q(a).hash(&mut hs);
                            q(vars.x[j]).hash(&mut hs);
                        }
                        let h = hs.finish();
                        let k = self.lp.basic_var(s);
                        if self.sep.tab_memo_mode == 1 {
                            self.sep.tab_memo.insert(k, h);
                        } else {
                            self.sstat.tab_memo_stats.0 += 1;
                            if self.sep.tab_memo.get(&k) == Some(&h) {
                                self.sstat.tab_memo_stats.1 += 1;
                                if env_str!("ENOMOTO_MIP_FACE_TAB_SKIP").is_some() {
                                    continue;
                                }
                            }
                        }
                    }
                    n_rows_used += 1;
                    base_nnz_total += base.len();
                    if (dbg_sep || tab_sig_measure) && 10 * base.iter().filter(|e| e.0 < n).count() > 10_000 + n {
                        n_fill_would += 1;
                    }
                    if !stream {
                        held.push(base);
                        nb += 1;
                        continue;
                    }
                    let tp2 = sepprof::on().then(std::time::Instant::now);
                    let base = std::sync::Arc::new(base);
                    let jobs: Vec<(usize, std::sync::Arc<Vec<(usize, f64)>>, u8)> = if rpc_split { vec![(nb, base.clone(), 0), (nb, base, 1)] } else { vec![(nb, base, 2)] };
                    let mut sent = Ok(());
                    for mut job in jobs {
                        // `m`: 待ち行列が詰まっていれば、主も仕事を取って作る
                        if rpc_main {
                            loop {
                                match job_tx.try_send(job) {
                                    Ok(()) => break,
                                    Err(std::sync::mpsc::TrySendError::Full(j)) => {
                                        job = j;
                                        if !main_take(&mut pending, &mut put) {
                                            sent = job_tx.send(job).map_err(|_| ());
                                            break;
                                        }
                                    }
                                    Err(std::sync::mpsc::TrySendError::Disconnected(_)) => {
                                        sent = Err(());
                                        break;
                                    }
                                }
                            }
                        } else {
                            sent = job_tx.send(job).map_err(|_| ());
                        }
                        if sent.is_err() {
                            break;
                        }
                    }
                    if let (Some(a), Some(b), Some(c)) = (tp0, tp1, tp2) {
                        sepprof::PROF.with(|pp| {
                            let mut pp = pp.borrow_mut();
                            pp.tab_par[0] += (b - a).as_secs_f64();
                            pp.tab_par[1] += (c - b).as_secs_f64();
                            pp.tab_par[2] += c.elapsed().as_secs_f64();
                            pp.tab_rows += 1;
                        });
                    }
                    if sent.is_err() {
                        break;
                    }
                    nb += 1;
                }
                for (k, base) in std::mem::take(&mut held).into_iter().enumerate() {
                    if job_tx.send((k, std::sync::Arc::new(base), 2)).is_err() {
                        break;
                    }
                }
                drop(job_tx);
                // `m`: 残りの仕事も主が取って作る
                if rpc_main {
                    while main_take(&mut pending, &mut put) {}
                }
                // 残りを受け取る (作業のスレッドが全部終わると送り口がすべて閉じる)
                let td0 = sepprof::on().then(std::time::Instant::now);
                for (k, side, cs) in res_rx.iter() {
                    put(&mut pending, k, side, cs);
                    merge(&mut pending, &mut next, nb, &mut exhausted, &mut cands);
                }
                if let Some(t) = td0 {
                    sepprof::PROF.with(|pp| pp.borrow_mut().tab_par[3] += t.elapsed().as_secs_f64());
                }
                hs.into_iter().map(|h| h.join().unwrap()).collect()
            });
            sep_par_done(sep_wtk.load(std::sync::atomic::Ordering::Relaxed) as f64, nth, None, crate::ticks::total() - sep_main0);
            merge(&mut pending, &mut next, nb, &mut exhausted, &mut cands);
            for cpu in cpus {
                self.sstat.sep_par_cpu += cpu;
            }
            sepprof::lap(sepprof::T_TABAGG, &mut lap);
            if dbg_sep {
                t_gen += t0.elapsed().as_secs_f64();
            }
        } else {
            for (bi, &(s, score)) in basics.iter().enumerate() {
                if self.time_up() {
                    break;
                }
                if tab_rules && best_score >= 0.0 {
                    let made = cands.len() - cands_before_tab;
                    let fac = if made >= 50 { 0.01 } else { 0.0025 };
                    if score < fac * best_score {
                        break;
                    }
                }
                if n_rows_used >= limit {
                    break;
                }
                if tab_cbc_left.is_some_and(|left| left <= 0) {
                    if let Some(d) = dc_tab.as_mut() {
                        d.budget_stop = true;
                    }
                    break;
                }
                if let Some(d) = dc_tab.as_mut() {
                    d.row_start(bi);
                }
                if tab_mem_left <= 0 {
                    tab_mem_hit = true;
                    break;
                }
                let t0 = std::time::Instant::now();
                let w = if tab_rules { std::mem::take(&mut w_cache[bi]) } else { self.lp.basis_inverse_row(s) };
                if dbg_sep {
                    t_btran += t0.elapsed().as_secs_f64();
                }
                let t0 = std::time::Instant::now();
                let wmax = w.iter().fold(0.0f64, |m, v| m.max(v.abs()));
                if wmax == 0.0 {
                    continue;
                }
                let wmin_keep = 1e-9 * wmax;
                if nnz_budget.is_finite() {
                    let work: usize = (0..mr).filter(|&i| w[i].abs() > wmin_keep).map(|i| lp_rows[i].len() + 1).sum();
                    if work_used + work as f64 > nnz_budget {
                        n_budget_skip += 1;
                        continue;
                    }
                    work_used += work as f64;
                }
                // 重みの比で落とす行は集約の前に分かる (下の `ok` と同じ判定)。集約を飛ばすだけで、結果は同じ (並列の経路の同じ所を参照)
                if tab_weight_reject(&w, mr, wmax, wmin_keep, tab_budget) {
                    if dbg_sep {
                        t_agg += t0.elapsed().as_secs_f64();
                        w_nnz_total += w.iter().filter(|v| v.abs() > wmin_keep).count();
                    }
                    continue;
                }
                // 集約: sum_i w_i (a_i x - r_i) = 0
                let mut touched: Vec<usize> = Vec::new();
                let mut base: Vec<(usize, f64)> = Vec::new();
                let mut tiny: Vec<(usize, f64)> = Vec::new();
                let mut ok = true;
                let mut wnz_min = f64::INFINITY;
                for i in 0..mr {
                    let wi = w[i];
                    if wi.abs() <= wmin_keep {
                        continue;
                    }
                    wnz_min = wnz_min.min(wi.abs());
                    for &(j, a) in &lp_rows[i] {
                        if agg[j] == 0.0 {
                            touched.push(j);
                        }
                        agg[j] += wi * a;
                        if agg[j] == 0.0 {
                            agg[j] = 1e-300;
                        }
                    }
                    base.push((n + i, -wi));
                }
                // 重みの比が大きすぎる集約は数値的に危ないので使わない
                if wmax / wnz_min > 1e6 || (tab_budget && base.len() <= 1) || cut_rows_amplified(&w[..mr], wmin_keep, self.p.m) {
                    ok = false;
                }
                for &j in &touched {
                    let v = agg[j];
                    if v.abs() > 1e-11 && ok {
                        base.push((j, v));
                    } else if ok && v.abs() > 1e-300 {
                        tiny.push((j, v));
                    }
                    agg[j] = 0.0;
                }
                keep_tiny_terms(&mut base, &mut tiny, n, &vars, |g| tab_col_mag(g, &w, wmin_keep, lp_rows));
                let w_nnz = w.iter().filter(|v| v.abs() > wmin_keep).count();
                // 診断 `ENOMOTO_MIP_DEBUG_TAB_BASIC` (振る舞いは変えない、analysis/worse_dual2_20261212 の 26 節): 集約行のうち基底の構造列
                // (単体表の行では、行の基底変数を除き係数がちょうど 0 のはずの列) の本数と係数の大きさを出す
                if env_str!("ENOMOTO_MIP_DEBUG_TAB_BASIC").is_some() && ok {
                    let k0 = self.lp.basic_var(s);
                    let mut is_basic = vec![false; n];
                    for r in 0..mr {
                        let b = self.lp.basic_var(r);
                        if b < n {
                            is_basic[b] = true;
                        }
                    }
                    let amax = base.iter().filter(|e| e.0 < n).fold(0.0f64, |m, e| m.max(e.1.abs()));
                    let (mut nb, mut bmax, mut nn) = (0usize, 0.0f64, 0usize);
                    for &(j, v) in &base {
                        if j < n {
                            nn += 1;
                            if is_basic[j] && j != k0 {
                                nb += 1;
                                bmax = bmax.max(v.abs());
                            }
                        }
                    }
                    eprintln!("TAB_BASIC: row {s} basic var {k0}: structural entries {nn}, of which basic (not the row's) {nb}, max |coef| basic {bmax:.3e} vs all {amax:.3e}");
                }
                if dbg_sep {
                    t_agg += t0.elapsed().as_secs_f64();
                    w_nnz_total += w_nnz;
                }
                if !ok {
                    continue;
                }
                // HiGHS の fill の予算: 集約で増えた非零の 10 倍が 10000 + 列数 を超える行は使わない
                // (`ENOMOTO_T_MIP_TAB_FILL_MULT` 倍に緩める。0 なら予算なし。30n20b8 では HiGHS と同じ予算だと全ての行が外れ、
                // 根の下界が 151 -> 88.5 に下がった: HiGHS は mod-k など他の分離で下界を得るが、こちらは tableau 行に頼っている)
                let n_full = self.p.n_full();
                let fill_mult = if tab_nofill { 0.0 } else { tunable!("ENOMOTO_T_MIP_TAB_FILL_MULT", 1.0, f64) };
                if tab_rules && fill_mult > 0.0 && 10.0 * base.len().saturating_sub(w_nnz) as f64 > fill_mult * (10_000 + n_full) as f64 {
                    n_fill_skip += 1;
                    continue;
                }
                // 最適面の頂点での分離: 今の頂点で同じ基底変数の行が、集約した行もその列の LP 値も同じなら、作るカットも
                // 同じなので飛ばす (`ENOMOTO_MIP_FACE_TAB_SKIP`。照合と数えるのは常に)。同じ行の割合は misc07 で 25% (1323 行中 325)、
                // 10teams ではほぼ 0 (2088 行中 2: tableau が密で、1 回のピボットでほぼ全ての行が変わる)。分離の時間はほとんど
                // 変わらないので既定では飛ばさない
                if self.sep.tab_memo_mode != 0 && tab_memo_used() {
                    use std::hash::{Hash, Hasher};
                    let q = |v: f64| -> i64 { (v * 1e9).round() as i64 };
                    let mut hs = std::collections::hash_map::DefaultHasher::new();
                    for &(j, a) in &base {
                        j.hash(&mut hs);
                        q(a).hash(&mut hs);
                        q(vars.x[j]).hash(&mut hs);
                    }
                    let h = hs.finish();
                    let k = self.lp.basic_var(s);
                    if self.sep.tab_memo_mode == 1 {
                        self.sep.tab_memo.insert(k, h);
                    } else {
                        self.sstat.tab_memo_stats.0 += 1;
                        if self.sep.tab_memo.get(&k) == Some(&h) {
                            self.sstat.tab_memo_stats.1 += 1;
                            if env_str!("ENOMOTO_MIP_FACE_TAB_SKIP").is_some() {
                                continue;
                            }
                        }
                    }
                }
                n_rows_used += 1;
                base_nnz_total += base.len();
                if (dbg_sep || tab_sig_measure) && 10 * base.iter().filter(|e| e.0 < n).count() > 10_000 + n {
                    n_fill_would += 1;
                }
                sepprof::lap(sepprof::T_TABAGG, &mut lap);
                if !gen_old() {
                    let t0 = std::time::Instant::now();
                    let n_before = cands.len();
                    let neg: Vec<(usize, f64)> = base.iter().map(|&(k, a)| (k, -a)).collect();
                    // 診断 (`ENOMOTO_MIP_INTVUB_DUMP=N` で `ENOMOTO_MIP_INTVUB_DUMP_TAB`): 最初の N 本の tableau の集約行を表示する
                    if env_str!("ENOMOTO_MIP_INTVUB_DUMP_TAB").is_some() && !self.params.submip {
                        let nd = env_str!("ENOMOTO_MIP_INTVUB_DUMP").and_then(|v| v.parse::<usize>().ok()).unwrap_or(0);
                        if n_rows_used <= nd {
                            for (si, b) in [&base, &neg].into_iter().enumerate() {
                                eprintln!("INTVUB_DUMP_TAB {n_rows_used}.{si} {}", super::cuts::intvub_debug_row(&vars, b, 0.0));
                            }
                        }
                    }
                    for b in [&base, &neg] {
                        let n0 = cands.len();
                        for c in generate_cuts(&vars, b, 0.0, tab_fc, false) {
                            push(Some(c), &mut cands, self);
                        }
                        keep_best(&mut cands, n0, self.p, self.cost_norm_k());
                    }
                    if let Some(left) = tab_cbc_left.as_mut() {
                        *left -= cands[n_before..].iter().map(|c| (c.coefs.len() as i64).min(tab_cut_cap)).sum::<i64>();
                    }
                    share_row_index(&mut cands[n_before..]);
                    tab_mem_left -= cands[n_before..].iter().map(|c| c.coefs.len() as i64).sum::<i64>();
                    if let Some(d) = dc_tab.as_mut() {
                        let sg = d.row_end(base.len(), cands.len() - n_before);
                        for c in &mut cands[n_before..] {
                            c.sub = sg;
                        }
                    }
                    if dbg_sep {
                        t_gen += t0.elapsed().as_secs_f64();
                    }
                    sepprof::lap(sepprof::T_TABGEN, &mut lap);
                    if tab_rules && best_score < 0.0 && cands.len() > n_before {
                        best_score = score;
                    }
                    continue;
                }
                let r = cmir(&vars, &base, 0.0);
                push(r, &mut cands, self);
                let neg: Vec<(usize, f64)> = base.iter().map(|&(k, a)| (k, -a)).collect();
                let r = cmir(&vars, &neg, 0.0);
                push(r, &mut cands, self);
                if use_lifted_cover() {
                    push(lifted_cover(&vars, &base, 0.0), &mut cands, self);
                    push(lifted_cover(&vars, &neg, 0.0), &mut cands, self);
                }
                if tab_fc {
                    push(lifted_flow_cover(&vars, &base, 0.0), &mut cands, self);
                    push(lifted_flow_cover(&vars, &neg, 0.0), &mut cands, self);
                }
            }
        }
        if let Some(d) = &dc_tab {
            d.emit(n_rows_used);
        }
        if tab_sig_measure && n_rows_used > 0 {
            let w = base_nnz_total as f64 / (lp_nnz + n).max(1) as f64;
            let fw = n_fill_would as f64 / n_rows_used as f64;
            let nl = self.n_line();
            // 自由な列で数えるときは連続列も自由なものだけ
            let nc = if nl == p.n { p.n - p.nint } else { (0..p.n).filter(|&j| !p.is_int[j] && p.col_lo[j] < p.col_up[j]).count() };
            let cont = nc as f64 / nl.max(1) as f64;
            let on = w >= tunable!("ENOMOTO_T_MIP_TAB_SIG_W", 2.5, f64) && cont < tunable!("ENOMOTO_T_MIP_TAB_SIG_CONT", 0.6, f64);
            self.sep.tab_sig = if !on {
                1
            } else if fw >= tunable!("ENOMOTO_T_MIP_TAB_SIG_FW", 0.9, f64) {
                if tab_sig_mode == Some("n") { 3 } else { 1 }
            } else {
                2
            };
            if env_str!("ENOMOTO_MIP_LOG").is_some() {
                eprintln!("MIP: tableau rule: W {w:.2} fw {fw:.2} cont {cont:.2} -> {} (submip {})", ["", "default", "highs", "highs-nofill"][self.sep.tab_sig as usize], self.params.submip);
            }
        }
        if tab_mem_hit && self.params.verbose && !self.params.submip {
            eprintln!("MIP: tableau cuts: candidate nonzeros reached the memory cap {tab_memcap} (ENOMOTO_T_MIP_TAB_MEMCAP); later rows skipped ({} candidates)", cands.len() - cands_before_tab);
        }
        if dbg_sep && tab_cbc_init.is_some() {
            eprintln!("SEP tableau CBC budget {:?} left {:?} light {} cands {}", tab_cbc_init, tab_cbc_left, light, cands.len() - cands_before_tab);
        }
        if dbg_sep {
            eprintln!(
                "SEP tableau {:.3}s cands {} (rows {} of {} candidates, fill-skipped {}, budget-skipped {} (work {:.0} / {:.0}), btran {:.3}s agg {:.3}s gen+finish {:.3}s (finish total this call {:.3}s), mean w nnz {:.0}, mean agg nnz {:.0}, LP rows {} nnz {}, cols {} light {} submip {} pass {} fill_would {})",
                sep_t0.elapsed().as_secs_f64(),
                cands.len(),
                n_rows_used,
                basics.len(),
                n_fill_skip,
                n_budget_skip,
                work_used,
                nnz_budget,
                t_btran,
                t_agg,
                t_gen,
                t_finish.get(),
                w_nnz_total as f64 / basics.len().max(1) as f64,
                base_nnz_total as f64 / n_rows_used.max(1) as f64,
                mr,
                lp_rows.iter().map(|r| r.len()).sum::<usize>(),
                n,
                light,
                self.params.submip,
                self.sep.sep_pass,
                n_fill_would
            );
        }
        super::hnfcut::set_kind('a');
        // 並列の経路では tableau 行の生成は 1 回にまとまる (逐次の経路では行ごとに足し済みで、ここは端数)
        sepprof::lap(sepprof::T_TABGEN, &mut lap);
        tag(&mut cands[nsrc0..], sepprof::SRC_TAB);
        // 診断 `ENOMOTO_MIP_SEP_ONLY=<族,…>` (既定は切、analysis/pathcut_20261225): 書いた族 ([`sepprof::SRC_NAMES`] の名前) のカットだけを残す
        // (族ごとの効きの比べ用。生成の手間と乱数の道筋は変わらない)
        if let Some(only) = env_str!("ENOMOTO_MIP_SEP_ONLY") {
            cands.retain(|c| only.split(',').any(|o| o == sepprof::SRC_NAMES[(c.src % sepprof::SRC_FACE) as usize]));
        }
        if sepprof::on() {
            sepprof::add(sepprof::T_FINISH + fidx * sepprof::NSEP, t_finish.get());
            sepprof::PROF.with(|pp| {
                let mut pp = pp.borrow_mut();
                pp.raw[fidx] += n_raw.get();
                pp.fin[fidx] += n_fin.get();
            });
        }
        // `ENOMOTO_MIP_OBJSTEPCUT=a`: 刻みの行をカットとして入れる (Σ (−k_j) x_j ≤ −lk の形。右辺が前に入れた値より上がり、LP 解を切るときだけ)
        if let Some(('a', (row, lk, zk))) = objstep {
            let last = OBJSTEP_LAST.with(|c| c.get());
            if lk > last && lk > zk + FEASTOL {
                let norm = row.iter().map(|&(_, a)| a * a).sum::<f64>().sqrt().max(1e-12);
                let coefs: Vec<(usize, f64)> = row.iter().map(|&(j, a)| (j, -a)).collect();
                cands.push(Candidate { coefs: coefs.into(), rhs: -lk, efficacy: (lk - zk) / norm, forced: true, src: sepprof::SRC_POOL, sub: 0, kind: 0 });
                OBJSTEP_LAST.with(|c| c.set(lk));
            }
        }
        pathcmp::finish(&cands);
        cands
    }

    /// `ENOMOTO_MIP_OBJSTEPCUT` ([`objstepcut_mode`]): 刻み g・行 Σ k_j x_j (k_j = c_j / g、費用のある列)・右辺 lk = ⌈z/g⌉・LP の値 zk = z/g。
    /// z は LP の解の目的値 (根の LP の下界)。刻みがない・k_j が整数でない・LP の値が有限でないなら None
    fn objstep_row(&self) -> Option<(Vec<(usize, f64)>, f64, f64)> {
        let p = self.p;
        let g = p.objective_step_bounds(Some((&self.dom.global_lo, &self.dom.global_up)))?;
        if !(g > 0.0) {
            return None;
        }
        let xl = self.lp.col_values();
        let mut row = Vec::new();
        let mut zk = 0.0;
        for j in 0..p.n {
            if p.cost[j] != 0.0 {
                let k = p.cost[j] / g;
                if (k - k.round()).abs() > (1e-9 * k.abs().max(1.0)).min(1e-6) {
                    return None;
                }
                row.push((j, k.round()));
                zk += k.round() * xl[j];
            }
        }
        if row.is_empty() || !zk.is_finite() {
            return None;
        }
        let lk = (zk - 1e-6 * zk.abs().max(1.0)).ceil();
        if env_str!("ENOMOTO_MIP_OBJSTEPCUT_LOG").is_some() {
            eprintln!("OBJSTEP g {g} nnz {} zk {zk:.9} lk {lk} restarts {}", row.len(), self.params.restarts);
        }
        Some((row, lk, zk))
    }
}

/// 集約行 `base` に連続列 (境界が幅を持つもの) があるか ([`generate_cuts`] が extended cover を試さない条件)
/// 試作 `ENOMOTO_MIP_MUSHAGG` の動き方 (既定では `None` = 使わない)。`cover` = [`super::cuts::vb_cover_cut`] だけ、`gen` = 集約行に
/// 一般整数列の変数上下限の置き換えを使った CMIR など([`generate_cuts`]、置き換えのモードは `ENOMOTO_MIP_MUSHAGG_IV`、既定 2) だけ、
/// ほかの値 (`1` など) は両方
pub(crate) fn mushagg_mode() -> Option<u8> {
    static M: std::sync::OnceLock<Option<u8>> = std::sync::OnceLock::new();
    *M.get_or_init(|| match env_def!("ENOMOTO_MIP_MUSHAGG", "cover") {
        None | Some("0") => None,
        Some("cover") => Some(1),
        Some("gen") => Some(2),
        Some(_) => Some(3),
    })
}

/// 試作 `ENOMOTO_MIP_MUSHAGG` (HiGHS の `HighsModkSeparator` が mushroom-best で作るカットの形を真似たもの): LP 解で等号になっている
/// 元の行 2 本を、変数上下限を持たない一般整数列 (LP 値が上下限の内側) の係数が打ち消し合う重みで足し、その列を消した行から
/// カットを作る。HiGHS は mod-k の連立 (GF(k) の消去) で「LP 値が 0 でない整数列の係数が k で割り切れる」行の組を探し、その集約行を
/// `HighsCutGeneration::generateCut` (変数上下限の置き換え + lifted cover / CMIR) に渡す。mushroom-best ではその組のほとんどが
/// 「x0 の符号が逆のデータの行 2 本 (+ LP 値が 0 でない w を消す w-z の 2 項の行)」で、できるカットは `sum_S z >= 1` の形
/// (`analysis/mushroom_cuts_20261106.md`)。ここでは mod-k を解かずに、消す列ごとに符号が逆の行の組を直接作る。
/// - 消す列: 整数 (0-1 でない)、LP 値が上下限から feastol より内側、一般整数列の変数上下限を持たない。等号の行に多く出る順に
///   `ENOMOTO_T_MIP_MUSHAGG_COLS` (既定 4) 本。
/// - 行の組: 消す列の係数が正の行と負の行 (それぞれ `ENOMOTO_T_MIP_MUSHAGG_ROWS`、既定 200 本まで) の組のうち、足した行の非零の数
///   (共通の列を引いた概算) が小さい順に全体で `ENOMOTO_T_MIP_MUSHAGG_PAIRS` (既定 3000) 組。
/// - 集約行 `row_p / |a_pj| + row_q / |a_qj|` (列 j は 0 にして除く) から、[`super::cuts::vb_cover_cut`] と (モード 2・3)
///   一般整数列の変数上下限の置き換えを強制した [`generate_cuts`] でカットを作る。組ごとに返す。
/// 返り値は (組ごとのカット, 試した組の数, 消す列の数, 等号の行の数)
#[allow(clippy::too_many_arguments)]
pub(crate) fn mush_agg_cuts(vars: &CutVars, p: &MipProblem, x: &[f64], mode: u8) -> (Vec<Vec<RawCut>>, usize, usize, usize) {
    let n = p.n;
    let Some(vb) = vars.vb else { return (Vec::new(), 0, 0, 0) };
    let ft = FEASTOL;
    let has_ivb = |j: usize| j < vb.ivub.len() && !(vb.ivub[j].is_empty() && vb.ivlb[j].is_empty());
    // 消してよい列
    let elim = |j: usize| -> bool { j < n && vars.is_int[j] && vars.up[j] - vars.lo[j] > 1.5 && x[j] - vars.lo[j] > ft && vars.up[j] - x[j] > ft && !has_ivb(j) };
    // 等号の行の向き: (行, 符号) 符号 +1 は `row <= up`、-1 は `-row <= -lo`
    let mut tight: Vec<(usize, f64)> = Vec::new();
    for i in 0..p.m {
        let r = &p.rows[i];
        if r.len() < 2 {
            continue;
        }
        let a: f64 = r.iter().map(|&(j, c)| c * x[j]).sum();
        if p.row_up[i].is_finite() && p.row_up[i] - a <= 1e-6 * (1.0 + p.row_up[i].abs()) {
            tight.push((i, 1.0));
        } else if p.row_lo[i].is_finite() && a - p.row_lo[i] <= 1e-6 * (1.0 + p.row_lo[i].abs()) {
            tight.push((i, -1.0));
        }
    }
    // 列ごとの (等号の行の番号 in tight, 向きを付けた係数)
    let mut occ: crate::fixhash::HashMap<usize, (Vec<(usize, f64)>, Vec<(usize, f64)>)> = crate::fixhash::HashMap::default();
    for (t, &(i, sg)) in tight.iter().enumerate() {
        for &(j, c) in &p.rows[i] {
            if c.abs() > 1e-9 && elim(j) {
                let e = occ.entry(j).or_default();
                if sg * c > 0.0 {
                    e.0.push((t, sg * c));
                } else {
                    e.1.push((t, sg * c));
                }
            }
        }
    }
    let mut cols: Vec<(usize, usize)> = occ.iter().filter(|(_, v)| !v.0.is_empty() && !v.1.is_empty()).map(|(&j, v)| (v.0.len().min(v.1.len()), j)).collect();
    cols.sort_by(|a, b| b.cmp(a));
    let max_cols = super::dyncount_cuts::val(super::dyncount_cuts::MUSH_COLS, tunable!("ENOMOTO_T_MIP_MUSHAGG_COLS", 4usize, usize));
    super::dyncount_cuts::mark(super::dyncount_cuts::MUSH_COLS, cols.len() > max_cols / 2, cols.len() > max_cols);
    cols.truncate(max_cols);
    let max_rows = super::dyncount_cuts::val(super::dyncount_cuts::MUSH_ROWS, tunable!("ENOMOTO_T_MIP_MUSHAGG_ROWS", 200usize, usize));
    let max_pairs = super::dyncount_cuts::val(super::dyncount_cuts::MUSH_PAIRS, tunable!("ENOMOTO_T_MIP_MUSHAGG_PAIRS", 3000usize, usize));
    // 組の候補 (非零の概算, 消す列, 正の側, 負の側)
    let mut pairs: Vec<(usize, usize, (usize, f64), (usize, f64))> = Vec::new();
    let mut mark = vec![false; n];
    for &(_, j) in &cols {
        let (pos, neg) = &occ[&j];
        let longer = pos.len().max(neg.len());
        super::dyncount_cuts::mark(super::dyncount_cuts::MUSH_ROWS, longer > max_rows / 2, longer > max_rows);
        for &pp in pos.iter().take(max_rows) {
            let rp = &p.rows[tight[pp.0].0];
            for &(k, _) in rp {
                mark[k] = true;
            }
            for &qq in neg.iter().take(max_rows) {
                let rq = &p.rows[tight[qq.0].0];
                let common = rq.iter().filter(|&&(k, _)| mark[k]).count();
                pairs.push((rp.len() + rq.len() - 2 * common, j, pp, qq));
            }
            for &(k, _) in rp {
                mark[k] = false;
            }
        }
    }
    pairs.sort_by_key(|t| t.0);
    super::dyncount_cuts::mark(super::dyncount_cuts::MUSH_PAIRS, pairs.len() > max_pairs / 2, pairs.len() > max_pairs);
    pairs.truncate(max_pairs);
    let iv = env_str!("ENOMOTO_MIP_MUSHAGG_IV").and_then(|v| v.parse::<u8>().ok()).unwrap_or(2);
    let mut out = Vec::new();
    let mut acc: Vec<f64> = vec![0.0; n];
    let mut touched: Vec<usize> = Vec::new();
    for &(_, j, (tp, ap), (tq, aq)) in &pairs {
        let (ip, sp) = tight[tp];
        let (iq, sq) = tight[tq];
        // 向きを付けた行 sp * row_ip <= rhs_p を |ap| で割る (ap は向きを付けた係数で > 0、aq < 0)
        let (wp, wq) = (sp / ap, sq / -aq);
        let rhs_p = if sp > 0.0 { p.row_up[ip] } else { p.row_lo[ip] };
        let rhs_q = if sq > 0.0 { p.row_up[iq] } else { p.row_lo[iq] };
        let mut rhs = wp * rhs_p + wq * rhs_q;
        for &(i, w) in &[(ip, wp), (iq, wq)] {
            for &(k, c) in &p.rows[i] {
                if acc[k] == 0.0 {
                    touched.push(k);
                }
                acc[k] += w * c;
                if acc[k] == 0.0 {
                    acc[k] = 1e-300;
                }
            }
        }
        let mut base: Vec<(usize, f64)> = Vec::with_capacity(touched.len());
        for &k in &touched {
            let v = acc[k];
            if k != j && v.abs() > 1e-9 {
                base.push((k, v));
            } else if k != j && v.abs() > 1e-300 && super::cuts::small_term_relax(4) {
                // 小さい項は境界で右辺に移す。境界が無限なら残す
                let mag = |w: f64, i: usize| p.rows[i].iter().filter(|t| t.0 == k).map(|t| (w * t.1).abs()).sum::<f64>();
                match super::cuts::small_term_min(v, vars.lo[k], vars.up[k], super::cuts::NOISE_REL * (mag(wp, ip) + mag(wq, iq))) {
                    Some(m) => rhs -= m,
                    None => base.push((k, v)),
                }
            }
            acc[k] = 0.0;
        }
        touched.clear();
        if base.is_empty() {
            continue;
        }
        let mut cs = Vec::new();
        if mode & 1 != 0 {
            if let Some(c) = super::cuts::vb_cover_cut(vars, &base, rhs) {
                cs.push(c);
            }
        }
        if mode & 2 != 0 {
            cs.extend(super::cuts::with_intvub_mode(iv, || generate_cuts(vars, &base, rhs, use_flow_cover(), true)));
        }
        if !cs.is_empty() {
            out.push(cs);
        }
    }
    (out, pairs.len(), cols.len(), tight.len())
}

/// [`sep_parallel_parts`] に渡す分離の入力
struct SepParCtx<'a> {
    vars: &'a CutVars<'a>,
    p: &'a MipProblem,
    lp_rows: &'a [Vec<(usize, f64)>],
    cut_int: &'a [bool],
    glo: &'a [f64],
    gup: &'a [f64],
    x: &'a [f64],
    inc: Option<&'a [f64]>,
    deadline: Option<std::time::Instant>,
    /// 目的係数のノルム ([`keep_best`] の `cn`)
    cn: Option<f64>,
}

/// [`sep_parallel_parts`] の結果 (分離器ごとの候補 (逐次と同じ順)、時間切れで止まったか、スレッドの CPU 時間の合計)
struct SepParts {
    rows: Vec<Candidate>,
    zh: Vec<Candidate>,
    clique: Vec<Candidate>,
    timed_out: bool,
    cpu: f64,
}

/// `ENOMOTO_MIP_SEP_PARALLEL`: 元の行 1 本ずつ (最初の `row_m` 行)・zerohalf
/// (`zh_on`)・clique (`clique`) の分離を `nth` 本のスレッドで行う。仕事は zerohalf・clique・行の連続した塊 (スレッド数の 8 倍まで)
/// で、空いたスレッドが次の仕事を取り、結果は仕事の順に並べるので逐次 ([`Solver::separate`]) と同じ候補になる
fn sep_parallel_parts(c: &SepParCtx, row_m: usize, zh_on: bool, clique: Option<&super::clique::CliqueGraph>, nth: usize) -> SepParts {
    use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
    let p = c.p;
    let n = p.n;
    let nchunks = if row_m == 0 { 0 } else { (8 * nth).min(row_m) };
    let chunk = if nchunks == 0 { 0 } else { row_m.div_ceil(nchunks) };
    let ntask = 2 + nchunks;
    let next = AtomicUsize::new(0);
    let timed = AtomicBool::new(false);
    let nth = nth.clamp(1, ntask);
    let hnfcut_st = super::hnfcut::snapshot();
    let cutclq_st = super::cutclq::snapshot();
    let cutclq_ref = &cutclq_st;
    // 試作 `ENOMOTO_MIP_PARHOLD` の `c` ([`super::fj::sep_hold`]): 根の段の主の分離の並列を区間に数える
    let _ph = super::fj::sep_hold(nth);
    // 作業のスレッドの手間 ([`crate::ticks`] はスレッドごと) を主の [`SEP_PAR_TICKS`] に足す (`ENOMOTO_MIP_FACEEFF2` の `b`・`ENOMOTO_MIP_SEPCLK`)
    let sep_wtk = std::sync::atomic::AtomicU64::new(0);
    let sep_wtk_ref = &sep_wtk;
    let parts: Vec<(Vec<(usize, Vec<Candidate>)>, f64)> = std::thread::scope(|sc| {
        let hs: Vec<_> = (0..nth)
            .map(|_| {
                sc.spawn(crate::mip::domain::own(|| {
                    let _hc = super::hnfcut::Guard::new(hnfcut_st.clone());
                    let _cq = super::cutclq::Guard::new(cutclq_ref.clone());
                    let c0 = super::cap_clock();
                    let sep_tk0 = crate::ticks::total();
                    let mut out: Vec<(usize, Vec<Candidate>)> = Vec::new();
                    loop {
                        let t = next.fetch_add(1, Ordering::Relaxed);
                        if t >= ntask {
                            break;
                        }
                        let mut cs: Vec<Candidate> = Vec::new();
                        let mut fin = |raw: RawCut, cs: &mut Vec<Candidate>| {
                            if let Some(cd) = finish_cut(raw, n, c.lp_rows, c.cut_int, c.glo, c.gup, c.x, c.inc) {
                                cs.push(cd);
                            }
                        };
                        match t {
                            0 => {
                                if zh_on {
                                    let zhd = if super::zerohalf::zh_deadline_on() { c.deadline } else { None };
                                    for raw in super::zerohalf::with_zh_deadline(zhd, || {
                                        super::hnfcut::map_rows(&p.rows, &p.row_lo, &p.row_up, c.cut_int, c.glo, c.gup, c.x, |rw, rl, ru, ii, lo, up, xx| super::zerohalf::zerohalf_cuts(rw, rl, ru, ii, lo, up, xx, 100))
                                    }) {
                                        fin(raw, &mut cs);
                                    }
                                }
                            }
                            1 => {
                                if let Some(g) = clique {
                                    for raw in g.separate(c.x, tunable!("ENOMOTO_T_MIP_CLIQUE_MAX", 100usize, usize)) {
                                        fin(raw, &mut cs);
                                    }
                                }
                            }
                            _ => {
                                let k = t - 2;
                                for i in k * chunk..((k + 1) * chunk).min(row_m) {
                                    if i % 64 == 0 && (timed.load(Ordering::Relaxed) || c.deadline.is_some_and(|d| std::time::Instant::now() >= d)) {
                                        timed.store(true, Ordering::Relaxed);
                                        break;
                                    }
                                    let row = &p.rows[i];
                                    if row.len() < 2 {
                                        continue;
                                    }
                                    let neg: Vec<(usize, f64)> = row.iter().map(|&(j, a)| (j, -a)).collect();
                                    for (b, r) in [(row.as_slice(), p.row_up[i]), (neg.as_slice(), -p.row_lo[i])] {
                                        if r.is_finite() {
                                            let n0 = cs.len();
                                            for raw in generate_cuts(c.vars, b, r, use_flow_cover(), true) {
                                                fin(raw, &mut cs);
                                            }
                                            keep_best(&mut cs, n0, p, c.cn);
                                        }
                                    }
                                }
                            }
                        }
                        out.push((t, cs));
                    }
                    sep_wtk_ref.fetch_add((crate::ticks::total() - sep_tk0).max(0.0) as u64, std::sync::atomic::Ordering::Relaxed);
                    (out, super::cap_clock() - c0)
                }))
            })
            .collect();
        hs.into_iter().map(|h| h.join().unwrap()).collect()
    });
    sep_par_done(sep_wtk.load(std::sync::atomic::Ordering::Relaxed) as f64, nth, None, 0.0);
    let mut by_task: Vec<Vec<Candidate>> = (0..ntask).map(|_| Vec::new()).collect();
    let mut cpu = 0.0;
    for (part, t) in parts {
        cpu += t;
        for (k, cs) in part {
            by_task[k] = cs;
        }
    }
    let mut it = by_task.into_iter();
    let zh = it.next().unwrap_or_default();
    let clique = it.next().unwrap_or_default();
    let rows: Vec<Candidate> = it.flatten().collect();
    SepParts { rows, zh, clique, timed_out: timed.load(Ordering::Relaxed), cpu }
}

/// 経路の集約 ([`Solver::path_aggregation`]) の相手の行を選ぶ。行 `rows` (番号の昇順) のうち使っていないもの (`used` が偽。使ったものは `weights` の行) に
/// 前から順に乱数を 1 つずつ引き、点 (効いていれば 2、いなければ 1) + 0.5 × 乱数 が最大のもの (同じなら前) を返す。
/// 効いている行の点は、効いていない行の点より必ず大きく、点は乱数の整数 (上の 53 ビット) について単調なので、効いている行が 1 つ見つかった後は、
/// 整数が今の最大を超えた行だけ、効いているかと点を見る。app1-1 では 1 つの連続列が何千本もの行に出て、その大半が効いているので、
/// 捨てる点の計算が命令の 33% だった (analysis/rework_20261228)
fn pick_partner(rng: &mut u64, rows: &[usize], tight: &[bool], used: &[bool], weights: &[(usize, f64)]) -> Option<usize> {
    use super::heuristics::{rng_bits, rng_next, rng_value};
    let mut x = *rng;
    let mut best: Option<(usize, f64)> = None;
    // 効いている行が見つかるまで: 全部の行に点を付ける
    let mut pos = 0;
    let mut top = None;
    while pos < rows.len() && top.is_none() {
        let i = rows[pos];
        pos += 1;
        if used[i] {
            continue;
        }
        x = rng_next(x);
        let score = if tight[i] { 2.0 } else { 1.0 } + 0.5 * rng_value(x);
        if best.is_none_or(|(_, sc)| score > sc) {
            best = Some((i, score));
        }
        if tight[i] {
            top = Some(rng_bits(x));
        }
    }
    if let (Some(mut top), Some((mut bi, mut bs))) = (top, best) {
        // 使った行は乱数を引かないので、その位置で区切る
        let mut cut: Vec<usize> = Vec::with_capacity(weights.len());
        for &(i, _) in weights {
            let q = pos + rows[pos..].partition_point(|&r| r < i);
            cut.extend((q..rows.len()).take_while(|&q| rows[q] == i));
        }
        cut.sort_unstable();
        for end in cut.into_iter().chain(std::iter::once(rows.len())) {
            // 行の番号は、超えたときだけ読む
            for q in pos..end {
                x = rng_next(x);
                let u = rng_bits(x);
                if u > top && tight[rows[q]] {
                    let i = rows[q];
                    top = u;
                    let score = 2.0 + 0.5 * rng_value(x);
                    if score > bs {
                        (bi, bs) = (i, score);
                    }
                }
            }
            pos = end + 1;
        }
        best = Some((bi, bs));
    }
    *rng = x;
    best.map(|t| t.0)
}

#[cfg(test)]
mod pick_partner_tests {
    use super::super::heuristics::{rng_next, rng_value};

    /// 全部の行に点を付ける前の形と、選ぶ行も乱数の状態も同じか
    #[test]
    fn same_as_full_scan() {
        let mut s = 0x1234_5678_9abc_def1u64;
        let mut next = |m: u64| {
            s = rng_next(s);
            (s >> 7) % m
        };
        for t in 0..4000u64 {
            let n = 1 + next(if t % 10 == 0 { 5000 } else { 40 }) as usize;
            let mut rows: Vec<usize> = (0..2 * n).filter(|_| next(2) == 0).collect();
            if t % 7 == 0 {
                // 同じ行が 2 度出る列
                rows = rows.iter().flat_map(|&i| vec![i; 1 + (i % 3 == 0) as usize]).collect();
            }
            let dens = [1, 2, 10, 300][(t % 4) as usize];
            let tight: Vec<bool> = (0..2 * n).map(|_| next(dens) == 0).collect();
            let mut used = vec![false; 2 * n];
            let mut weights: Vec<(usize, f64)> = Vec::new();
            for _ in 0..next(7) {
                let i = next(2 * n as u64) as usize;
                if !used[i] {
                    used[i] = true;
                    weights.push((i, 1.0));
                }
            }
            let r0 = next(u64::MAX) | 1;
            let (mut a, mut best) = (r0, None::<(usize, f64)>);
            for &i in rows.iter().filter(|&&i| !used[i]) {
                a = rng_next(a);
                let sc = if tight[i] { 2.0 } else { 1.0 } + 0.5 * rng_value(a);
                if best.is_none_or(|(_, b)| sc > b) {
                    best = Some((i, sc));
                }
            }
            let mut b = r0;
            let got = super::pick_partner(&mut b, &rows, &tight, &used, &weights);
            assert_eq!((got, b), (best.map(|t| t.0), a));
        }
    }
}

/// [`Solver::path_aggregation_highs`] の許容誤差
const PATHH_FEASTOL: f64 = 1e-6;

/// 行ごとの (端数の活動量, 係数の 2 乗和)。端数の活動量 = Σ |a_ij| × f_j で、f_j は整数列なら min(x_j の小数部, 1 − 小数部)、
/// 連続列なら効いている (余裕が `PATHH_FEASTOL` 以内の) 変数上界・下界の相手の整数列 y の |係数| × y の端数の和 (SCIP の sepa_aggregation.c と同じ)。
/// `ENOMOTO_MIP_AGGRSEL`・`ENOMOTO_MIP_SCIPAGG` の行の点数と `ENOMOTO_MIP_PATH_FRACSTART` の始点の順位で共通に使う
fn row_frac_activity(vars: &CutVars, lp_rows: &[Vec<(usize, f64)>], n: usize) -> Vec<(f64, f64)> {
    let feastol = PATHH_FEASTOL;
    let frac = |v: f64| {
        let f = v - v.floor();
        f.min(1.0 - f).max(0.0)
    };
    let fj: Vec<f64> = (0..n)
        .map(|j| {
            if vars.is_int[j] {
                return frac(vars.x[j]);
            }
            let mut f = 0.0;
            if let Some(vb) = vars.vb {
                for &(y, a, e) in &vb.vub[j] {
                    if (a * vars.x[y] + e - vars.x[j]).abs() <= feastol {
                        f += a.abs() * frac(vars.x[y]);
                    }
                }
                for &(y, a, e) in &vb.vlb[j] {
                    if (vars.x[j] - a * vars.x[y] - e).abs() <= feastol {
                        f += a.abs() * frac(vars.x[y]);
                    }
                }
            }
            f
        })
        .collect();
    lp_rows.iter().map(|r| r.iter().fold((0.0, 0.0), |(fa, nr), &(j, a)| (fa + (a * fj[j]).abs(), nr + a * a))).collect()
}

/// [`Solver::path_aggregation_highs`] の、列 `j` の LP 値の境界 (変数上下限を含む) からの距離 (許容誤差以下は 0)
fn pathh_bound_dist(vars: &CutVars, j: usize) -> f64 {
    let feastol = PATHH_FEASTOL;
    let xj = vars.x[j];
    let mut blo = vars.lo[j];
    let mut bup = vars.up[j];
    if let Some(vb) = vars.vb {
        for &(y, a, e) in &vb.vub[j] {
            bup = bup.min(a * vars.x[y] + e);
        }
        for &(y, a, e) in &vb.vlb[j] {
            blo = blo.max(a * vars.x[y] + e);
        }
    }
    let mut dl = xj - blo;
    let mut du = bup - xj;
    if dl <= feastol {
        dl = 0.0;
    }
    if du <= feastol {
        du = 0.0;
    }
    dl.min(du)
}

/// [`Solver::path_aggregation_highs`] の行の型 (0 使わない, 1 `<=`, -1 `>=`, 2 等式。代入用の等式は 0)、連続変数か
/// (境界から離れているもの)、連続変数ごとの行、代入用の等式 (連続変数ごとの (行, 係数))。型が 0 でない行が経路の始点になる
#[allow(clippy::type_complexity)]
/// `ENOMOTO_MIP_PATHH_SLACK` (analysis/rootbound_20261126。**2026-11-27 に既定にした: 値 `1`。`0`・`off` で前の形 (すき間のある行を使わない)**):
/// 経路集約 (path_highs) で、LP ですき間のある行も出発・相手の行に使う (SCIP の集約 cMIR と同じく、すき間は cMIR の中で連続変数として扱う)。
/// 根拠: istanbul-no-cutoff の根 71.0 → 91.9、net12 79.5 → 85.0 (1 スレッド・種 1)。P 58 問 × 種 1〜3 × 60 秒: 1 スレッド 1.003 [0.981, 1.025]・
/// 解けた 120 → 120、4 スレッド 0.997 [0.980, 1.014]・137 → 138、食い違い 0
fn pathh_slack() -> bool {
    env_def!("ENOMOTO_MIP_PATHH_SLACK", "1").is_some()
}

/// 試作 `ENOMOTO_MIP_PATHTIGHT` (既定は切、analysis/pathcut_20261225): 経路集約 ([`Solver::path_aggregation_highs`]) で消す連続列の相手の行を、
/// LP で締まった行 (等式を含む) から先に選び、使えるものがないときだけすき間のある行 ([`pathh_slack`]) から選ぶ。1 本の連続列が多くの行に入る問題
/// (neos-5107597-kakapo の先行関係の行は 1 列に約 100 本、締まっているのは数本) では、一様な乱数だとほぼ必ずすき間のある行を引き、2 行の集約が効かない
/// `2` は、分離 1 回ごとに、まず締まった行だけ (出発も) で回し、カットが出なかったときだけすき間のある行も使う
fn pathtight() -> bool {
    env_str!("ENOMOTO_MIP_PATHTIGHT").is_some_and(|v| v != "0")
}

/// 行 `r` が LP の解で締まっている (どちらかの側のすき間が許容誤差以内)
fn row_tight(vars: &CutVars, n: usize, r: usize) -> bool {
    let (l, u, a) = (vars.lo[n + r], vars.up[n + r], vars.x[n + r]);
    a - l <= PATHH_FEASTOL || u - a <= PATHH_FEASTOL
}

fn pathh_row_types(vars: &CutVars, lp_rows: &[Vec<(usize, f64)>], n: usize) -> (Vec<i8>, Vec<bool>, Vec<Vec<(usize, f64)>>, Vec<Option<(usize, f64)>>) {
    let m = lp_rows.len();
    let feastol = PATHH_FEASTOL;
    let bound_dist = |j: usize| -> f64 { pathh_bound_dist(vars, j) };
    // 行の型: 0 使わない, 1 <=, -1 >=, 2 等式
    let mut rtype = vec![0i8; m];
    // 診断 `ENOMOTO_MIP_PATHCMP` の腕 128〜130: 行の余りの境界を活動量で埋めても、行の型は元の境界で決める (HiGHS と同じ)
    let raw = pathcmp::RAWBD.with(|c| c.take());
    for i in 0..m {
        let (l, u) = raw.as_ref().map_or((vars.lo[n + i], vars.up[n + i]), |v| v[i]);
        if l == u {
            rtype[i] = 2;
            continue;
        }
        let r = vars.x[n + i];
        let ls = if l.is_finite() { r - l } else { f64::INFINITY };
        let us = if u.is_finite() { u - r } else { f64::INFINITY };
        // `ENOMOTO_MIP_PATHH_SLACK` ([`pathh_slack`]、2026-11-27 から既定): すき間のある行も、近い側の不等式として経路に使う (SCIP の sepa_aggregation と同じく、
        // すき間は cMIR の中で連続変数として扱う)。`=0` では使わない (型 0)
        // 診断 `ENOMOTO_MIP_PATHVAR` の 5: すき間のある行を使わない (HiGHS と同じ) 回し直し
        let use_slack = pathh_slack() && PATHDIAG_VAR.with(|c| c.get()) != 5;
        rtype[i] = if ls > feastol && us > feastol && !(use_slack && (ls.is_finite() || us.is_finite())) {
            0
        } else if ls < us {
            -1
        } else {
            1
        };
    }
    pathcmp::RAWBD.with(|c| c.set(raw));
    let cont: Vec<bool> = (0..n).map(|j| !vars.is_int[j] && bound_dist(j) > 0.0).collect();
    let mut num_cont = vec![0usize; m];
    let mut col_rows: Vec<Vec<(usize, f64)>> = vec![Vec::new(); n];
    for i in 0..m {
        for &(j, a) in &lp_rows[i] {
            if cont[j] {
                num_cont[i] += 1;
                col_rows[j].push((i, a));
            }
        }
    }
    // 代入用の等式 (連続変数が 1 つだけ)
    let mut subst: Vec<Option<(usize, f64)>> = vec![None; n];
    for i in 0..m {
        if rtype[i] != 2 || num_cont[i] != 1 {
            continue;
        }
        let Some(&(j, a)) = lp_rows[i].iter().find(|&&(j, _)| cont[j]) else { continue };
        if subst[j].is_some() {
            continue;
        }
        subst[j] = Some((i, a));
        rtype[i] = 0;
    }
    (rtype, cont, col_rows, subst)
}

/// 分離を期限で打ち切るときの期限 (求解の期限 `deadline` そのもの)。`ENOMOTO_MIP_NO_SEP_DEADLINE` なら `None` (切り分け用、直す前と同じ)。
/// 期限を過ぎた後だけ効くので、時間内の分離は変わらない
fn sep_deadline(deadline: Option<std::time::Instant>) -> Option<std::time::Instant> {
    if env_str!("ENOMOTO_MIP_NO_SEP_DEADLINE").is_some() {
        None
    } else {
        deadline
    }
}

/// 集約した行 `bases` ごとに (その行と符号を反転した行から) カットを作って仕上げ、行ごとに keep_best で絞った候補を
/// 行の順に返す (`nth` 本のスレッドに交互に割り当てる。結果は逐次と同じ)。2 つ目の戻り値はスレッドの CPU 時間の合計。
#[allow(clippy::too_many_arguments)]
/// 診断 ([`gen_cuts_parallel`]、デバッグ解): 仕上げたカット `c` がデバッグ解 `xd` を切るなら、元の集約行 `base` と生のカット `raw` を表示する。
/// 列 k >= n は行 k - n の活動量 (論理変数) として値を計る
#[allow(clippy::too_many_arguments)]
fn debug_check_path_cut(xd: &[f64], c: &Candidate, raw: &RawCut, base: &[(usize, f64)], vars: &CutVars, n: usize, lp_rows: &[Vec<(usize, f64)>], glo: &[f64], gup: &[f64]) {
    let act: f64 = c.coefs.iter().map(|(j, a)| a * xd[j]).sum();
    if act - c.rhs <= 1e-6 * (1.0 + c.rhs.abs()) {
        return;
    }
    let inb = (0..n).all(|j| xd[j] >= glo[j] - 1e-6 && xd[j] <= gup[j] + 1e-6);
    let val = |k: usize| if k < n { xd[k] } else { lp_rows[k - n].iter().map(|&(j, a)| a * xd[j]).sum() };
    let mut s = format!("MIP_DEBUG_SOL: PATHPAR cut (kind {}) violated by the debug solution: {act:.10e} > {:.10e} (debug in global bounds {inb}), len {}\n", raw.kind, c.rhs, c.coefs.len());
    s += &format!("  cut: {:?}\n", c.coefs.iter().map(|(j, a)| format!("{a:+.6}*x{j}[{:.4}]", xd[j])).collect::<Vec<_>>());
    s += &format!("  raw rhs {:.12e}: {:?}\n", raw.rhs, raw.coefs.iter().map(|&(k, a)| format!("{a:+.9}*v{k}")).collect::<Vec<_>>());
    s += "  base <= 0 (k a lo up int x xdbg):\n";
    for &(k, a) in base {
        s += &format!("    {k} {a:.12e} {:.9e} {:.9e} {} {:.9e} {:.9e}\n", vars.lo[k], vars.up[k], vars.is_int[k], vars.x[k], val(k));
    }
    eprint!("{s}");
}

fn gen_cuts_parallel(
    bases: &[Vec<(usize, f64)>],
    nth: usize,
    vars: &CutVars,
    flow_cover: bool,
    n: usize,
    lp_rows: &[Vec<(usize, f64)>],
    cut_int: &[bool],
    glo: &[f64],
    gup: &[f64],
    x: &[f64],
    inc: Option<&[f64]>,
    p: &MipProblem,
    deadline: Option<std::time::Instant>,
    cn: Option<f64>,
) -> (Vec<Vec<Candidate>>, f64) {
    let nb = bases.len();
    let nth = nth.min(nb.max(1));
    let hnfcut_st = super::hnfcut::snapshot();
    let cutclq_st = super::cutclq::snapshot();
    let cutclq_ref = &cutclq_st;
    let hnfcut_ref = &hnfcut_st;
    let halt_flag = crate::cancel::inherit().flag();
    let halt_ref = &halt_flag;
    // 診断 (デバッグ解 `ENOMOTO_MIP_DEBUG_SOL` と `ENOMOTO_MIP_INTVUB_CHECK`、analysis/rootgap_20261121/wrong_widden): 並列に作った経路集約の
    // カットもデバッグ解で確かめ、切るものは元の集約行 (列・係数・境界・LP 値・デバッグ解の値) と生のカットを表示する
    // (逐次の分離の `push` の確かめを通らない道)
    let dbg_x: Option<Vec<f64>> = if env_str!("ENOMOTO_MIP_INTVUB_CHECK").is_some() { super::solver::DEBUG_SOL.with(|d| d.borrow().clone()) } else { None };
    let dbg_ref = &dbg_x;
    // 試作 `ENOMOTO_MIP_PARHOLD` の `c` ([`super::fj::sep_hold`]): 根の段の主の分離の並列を区間に数える
    let _ph = super::fj::sep_hold(nth);
    // 作業のスレッドの手間 ([`crate::ticks`] はスレッドごと) を主の [`SEP_PAR_TICKS`] に足す (`ENOMOTO_MIP_FACEEFF2` の `b`・`ENOMOTO_MIP_SEPCLK`)
    let sep_wtk = std::sync::atomic::AtomicU64::new(0);
    let sep_wtk_ref = &sep_wtk;
    let sep_wmax = std::sync::atomic::AtomicU64::new(0);
    let sep_wmax_ref = &sep_wmax;
    let parts: Vec<(Vec<(usize, Vec<Candidate>)>, f64)> = std::thread::scope(|sc| {
        let hs: Vec<_> = (0..nth)
            .map(|t| {
                sc.spawn(crate::mip::domain::own(move || {
                    let _hc = super::hnfcut::Guard::new(hnfcut_ref.clone());
                    let _cq = super::cutclq::Guard::new(cutclq_ref.clone());
                    let c0 = super::cap_clock();
                    let sep_tk0 = crate::ticks::total();
                    let mut out = Vec::new();
                    let mut k = t;
                    // 求解の期限 ([`sep_deadline`]) を過ぎたら残りの行は作らない
                    while k < nb && !deadline.is_some_and(|d| std::time::Instant::now() >= d) && !halt_ref.as_ref().is_some_and(|f| f.load(std::sync::atomic::Ordering::Relaxed)) {
                        let base = &bases[k];
                        let neg: Vec<(usize, f64)> = base.iter().map(|&(j, a)| (j, -a)).collect();
                        let mut cs: Vec<Candidate> = Vec::new();
                        for b in [base, &neg] {
                            let n0 = cs.len();
                            for raw in generate_cuts(vars, b, 0.0, flow_cover, false) {
                                let raw_dbg = dbg_ref.as_ref().map(|_| raw.clone());
                                if let Some(c) = finish_cut(raw, n, lp_rows, cut_int, glo, gup, x, inc) {
                                    if let (Some(xd), Some(raw)) = (dbg_ref.as_ref(), raw_dbg) {
                                        debug_check_path_cut(xd, &c, &raw, b, vars, n, lp_rows, glo, gup);
                                    }
                                    cs.push(c);
                                }
                            }
                            keep_best(&mut cs, n0, p, cn);
                        }
                        out.push((k, cs));
                        k += nth;
                    }
                    let sep_w = (crate::ticks::total() - sep_tk0).max(0.0) as u64;
                    sep_wtk_ref.fetch_add(sep_w, std::sync::atomic::Ordering::Relaxed);
                    sep_wmax_ref.fetch_max(sep_w, std::sync::atomic::Ordering::Relaxed);
                    (out, super::cap_clock() - c0)
                }))
            })
            .collect();
        hs.into_iter().map(|h| h.join().unwrap()).collect()
    });
    sep_par_done(sep_wtk.load(std::sync::atomic::Ordering::Relaxed) as f64, nth, Some(sep_wmax.load(std::sync::atomic::Ordering::Relaxed) as f64), 0.0);
    let mut by_row: Vec<Vec<Candidate>> = (0..nb).map(|_| Vec::new()).collect();
    let mut cpu = 0.0;
    for (part, c) in parts {
        cpu += c;
        for (k, cs) in part {
            by_row[k] = cs;
        }
    }
    (by_row, cpu)
}

/// 生のカット (構造変数と行の活動量の変数) を構造変数だけの式にし、整え、検査する。
/// 試作 `ENOMOTO_MIP_GAP4` の `l`: [`finish_cut`] で長さの上限まで短くしたカットの数 (全スレッド)
/// 数え上げ (`ENOMOTO_MIP_LOG` のとき求解の終わりに表示、analysis/rootgap_20261121/wrong_widden): [`finish_cut`] の小さい係数の吸収の
/// 閾値の下限 (`ENOMOTO_MIP_CUT_SMALL_FLOOR`) が働いた回数。[0] 下限のために吸収した係数、[1] それがあったカット、
/// [2] そのために係数が全部消えて捨てたカット、[3] 下限のために閾値以下になった係数の境界が無限で捨てたカット (全スレッド)
pub(super) static SMALL_FLOOR_STATS: [std::sync::atomic::AtomicU64; 4] = [const { std::sync::atomic::AtomicU64::new(0) }; 4];

/// 数え上げ (`ENOMOTO_MIP_LOG` のとき求解の終わりに表示、analysis/rootgap_20261121/wrong_roci): [`finish_cut`] の打ち消しの確かめ
/// (`ENOMOTO_MIP_FINISH_CANCEL`) の回数。[0] 打ち消しの残りとみなした係数、[1] それがあったカット、[2] そのうち小さい係数の吸収 (下限つき) では
/// 消えない係数、[3] それがあって残りを 0 にしたカット (確かめが動きを変えたカット)、[4] そのため係数が全部消えて捨てたカット (全スレッド)
pub(super) static CANCEL_STATS: [std::sync::atomic::AtomicU64; 5] = [const { std::sync::atomic::AtomicU64::new(0) }; 5];

pub(super) static GAP4_CUT_SHORTENED: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);

/// 経路集約 ([`Solver::path_aggregation`]) の段の数の上限と、集約に使う行の非零の上限 (伝播向けの集約 [`super::propagg`] も同じ値を使う)
/// 分離の側の段の上限は診断用に `ENOMOTO_T_MIP_PATH_AGG_MAX_LEN` (既定 6) で変えられる (analysis/dynparam_20261223/ceil_cuts.md、伝播向けは変わらない)
pub(super) const PATH_AGG_MAX_LEN: usize = 6;
pub(super) const PATH_AGG_MAX_ROW_LEN: usize = 500;

thread_local! {
    /// 診断 `ENOMOTO_MIP_GAP4_PATHDIAG`: 今の分離がノードの軽い分離か ([`Solver::separate`] の `light`)
    static PATHDIAG_LIGHT: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// 診断 `ENOMOTO_MIP_PATHVAR`: 回し直しの条件 (0 = 普通)、根の最後の分離のときの大域の上下界 (構造変数)
    static PATHDIAG_VAR: std::cell::Cell<u8> = const { std::cell::Cell::new(0) };
    /// 診断 `ENOMOTO_MIP_GAP4_PATHDIAG`: 今のノードの深さ ([`pathdiag_set_depth`])
    static PATHDIAG_DEPTH: std::cell::Cell<usize> = const { std::cell::Cell::new(0) };
    static PATHDIAG_ROOT_GB: std::cell::RefCell<Option<(Vec<f64>, Vec<f64>)>> = const { std::cell::RefCell::new(None) };
}

/// 診断 `ENOMOTO_MIP_GAP4_PATHDIAG`: 処理するノードの深さを控える (分離の行に出す)
pub(super) fn pathdiag_set_depth(d: usize) {
    PATHDIAG_DEPTH.with(|c| c.set(d));
}

#[path = "mir2sep.rs"]
mod mir2sep;

fn finish_cut(
    mut raw: RawCut,
    n: usize,
    lp_rows: &[Vec<(usize, f64)>],
    is_int: &[bool],
    lo: &[f64],
    up: &[f64],
    x: &[f64],
    incumbent: Option<&[f64]>,
) -> Option<Candidate> {
    // 診断 `ENOMOTO_MIP_CLQDIAG` ([`super::cutclq::diag_on`]): クリークを使ったカットの印を外し、仕上がったカットの効きと LP の行との平行度を数える
    if super::cutclq::diag_on() {
        let marked = raw.kind & super::cutclq::CLQ_MARK != 0;
        raw.kind &= !super::cutclq::CLQ_MARK;
        super::cutclq::LAST_TIGHTENED.with(|c| c.set(false));
        let r = finish_cut_inner(raw, n, lp_rows, is_int, lo, up, x, incumbent);
        if let Some(c) = &r {
            let marked = marked || super::cutclq::LAST_TIGHTENED.with(|c| c.get());
            super::cutclq::diag_note(marked, &c.coefs.to_vec(), c.efficacy, lp_rows, n);
        }
        return r;
    }
    finish_cut_inner(raw, n, lp_rows, is_int, lo, up, x, incumbent)
}

#[allow(clippy::too_many_arguments)]
fn finish_cut_inner(
    mut raw: RawCut,
    n: usize,
    lp_rows: &[Vec<(usize, f64)>],
    is_int: &[bool],
    lo: &[f64],
    up: &[f64],
    x: &[f64],
    incumbent: Option<&[f64]>,
) -> Option<Candidate> {
    // `ENOMOTO_MIP_CMIRGEN` の診断の印 ([`super::cuts::HIGH_F0`]) を外し、行方を数える
    if raw.kind & super::cuts::HIGH_F0 != 0 {
        use std::sync::atomic::Ordering::Relaxed;
        raw.kind &= !super::cuts::HIGH_F0;
        FINISH_DYN_REJ.with(|c| c.set(false));
        let r = finish_cut_impl(raw, n, lp_rows, is_int, lo, up, x, incumbent);
        let st = &super::cuts::HF0_STATS;
        st[4].fetch_add(1, Relaxed);
        st[if r.is_some() { 5 } else if FINISH_DYN_REJ.with(|c| c.get()) { 6 } else { 7 }].fetch_add(1, Relaxed);
        if r.is_some() {
            // 通ったカットの係数の幅: [8] ≤ 1e2、[9] ≤ 1e4、[10] ≤ 1e6
            let d = FINISH_DYN.with(|c| c.get());
            st[if d <= 1e2 { 8 } else if d <= 1e4 { 9 } else { 10 }].fetch_add(1, Relaxed);
        }
        return r;
    }
    finish_cut_impl(raw, n, lp_rows, is_int, lo, up, x, incumbent)
}

/// 伝播専用の行 (試作 `ENOMOTO_MIP_PROPAGG`、[`super::propagg`]) の仕上げ: [`finish_cut`] と同じ仕上げ (打ち消しの残り・小さい係数の吸収・
/// 係数の締め付け・係数の幅・暫定解の確かめ) をかけるが、LP 解を切るかどうかは見ない。構造変数だけの行に使う (LP の行の活動量の変数は入れない)
#[allow(clippy::too_many_arguments)]
pub(super) fn finish_cut_any(raw: RawCut, n: usize, is_int: &[bool], lo: &[f64], up: &[f64], x: &[f64], incumbent: Option<&[f64]>) -> Option<(Vec<(usize, f64)>, f64)> {
    FINISH_ANY.with(|c| c.set(true));
    let r = finish_cut(raw, n, &[], is_int, lo, up, x, incumbent);
    FINISH_ANY.with(|c| c.set(false));
    r.map(|c| (c.coefs.to_vec(), c.rhs))
}

thread_local! {
    /// [`finish_cut_any`] の間だけ真 (LP 解を切るかどうかを見ない)
    static FINISH_ANY: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// [`finish_cut_impl`] が係数の幅 (1e6) で外したか (`ENOMOTO_MIP_CMIRGEN` の診断)
    static FINISH_DYN_REJ: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// [`finish_cut_impl`] の係数の幅 (最大 / 最小、同じ診断)
    static FINISH_DYN: std::cell::Cell<f64> = const { std::cell::Cell::new(0.0) };
}

/// 試作 `ENOMOTO_MIP_GCUTTIGHT` ([`Solver::gcut_retighten`]): [`finish_cut_impl`] の係数の締め付け (HiGHS の `tightenCoefficients`) と同じ式を、
/// 境界 `lo`・`up` (今の大域の境界) でカット `Σ c x <= rhs` にかけ直す。条件 (`delta > 1e-6 (1 + |rhs|)`、整数列、使う境界が整数
/// (`ENOMOTO_MIP_TIGHTEN_INTBOUND`)、`|c| > delta + 1e-9`) も同じ。新しい閾値はない。締めた係数の数と、係数の変化の絶対値の和を返す
pub(super) fn retighten_cut(coefs: &mut [(usize, f64)], rhs: &mut f64, is_int: &[bool], lo: &[f64], up: &[f64]) -> (usize, f64) {
    if env_str!("ENOMOTO_MIP_NO_CUT_TIGHTEN").is_some() {
        return (0, 0.0);
    }
    let mut maxact = 0.0;
    for &(j, c) in coefs.iter() {
        let m = if c > 0.0 { c * up[j] } else { c * lo[j] };
        if !m.is_finite() {
            return (0, 0.0);
        }
        maxact += m;
    }
    let delta = maxact - *rhs;
    if !(delta > 1e-6 * (1.0 + rhs.abs())) {
        return (0, 0.0);
    }
    let intb = env_def!("ENOMOTO_MIP_TIGHTEN_INTBOUND", "1").is_some();
    let integral = |b: f64| (b - b.round()).abs() <= 1e-9;
    let (mut k, mut dc) = (0usize, 0.0f64);
    for (j, c) in coefs.iter_mut() {
        if intb && !integral(if *c > 0.0 { up[*j] } else { lo[*j] }) {
            continue;
        }
        if is_int[*j] && c.abs() > delta + 1e-9 {
            dc += c.abs() - delta;
            k += 1;
            if *c > 0.0 {
                *rhs -= (*c - delta) * up[*j];
                *c = delta;
            } else {
                *rhs += (-*c - delta) * lo[*j];
                *c = -delta;
            }
        }
    }
    (k, dc)
}

/// [`Solver::add_to_pool`] の重複判定のキー (最大係数 1 に揃えて 1e-9 の格子で丸めたもののハッシュ)
pub(super) fn pool_key(coefs: &[(usize, f64)], rhs: f64) -> u64 {
    pool_key_of(coefs, rhs)
}

fn pool_key_of<C: CoefSeq + ?Sized>(coefs: &C, rhs: f64) -> u64 {
    use std::hash::{Hash, Hasher};
    let cmax = coefs.citer().fold(0.0f64, |m, (_, v)| m.max(v.abs())).max(1e-300);
    let mut hs = std::collections::hash_map::DefaultHasher::new();
    for (j, v) in coefs.citer() {
        j.hash(&mut hs);
        ((v / cmax) * 1e9).round().to_bits().hash(&mut hs);
    }
    ((rhs / cmax) * 1e9).round().to_bits().hash(&mut hs);
    hs.finish()
}

/// [`finish_cut_impl`] の作業域。スレッドごとに持って使い回す (analysis/copyaudit_20261213)。列ごとの表は、使った所だけを戻す
/// (分離の呼び出しごとに列数の長さの配列を 0 で作っていた)
#[derive(Default)]
struct FinishWs {
    /// 列ごとの [係数の和, 足し合わせた項の絶対値の和 (打ち消す前の大きさ)]。呼び出しの間は全部 0
    acc: Vec<[f64; 2]>,
    /// 触った列の 2 段のビットの表 (`bits` は列、`sum` は `bits` の語)。小さい順に拾えるので、触った列を並べ替えない。呼び出しの間は全部 0
    bits: Vec<u64>,
    sum: Vec<u64>,
    dense: Vec<(usize, f64)>,
    /// `dense` の要素ごとの打ち消す前の大きさ
    mag: Vec<f64>,
}

impl FinishWs {
    fn ensure(&mut self, n: usize) {
        if self.acc.len() < n {
            self.acc.resize(n, [0.0; 2]);
            self.bits.resize(n.div_ceil(64), 0);
            self.sum.resize(n.div_ceil(4096), 0);
        }
    }

    #[inline]
    fn add(&mut self, j: usize, v: f64) {
        let e = &mut self.acc[j];
        e[0] += v;
        e[1] += v.abs();
        self.bits[j >> 6] |= 1 << (j & 63);
        self.sum[j >> 12] |= 1 << ((j >> 6) & 63);
    }

    /// 触った列を小さい順に `dense`・`mag` へ移し、表を 0 に戻す
    fn drain(&mut self) {
        self.dense.clear();
        self.mag.clear();
        for (s, sw) in self.sum.iter_mut().enumerate() {
            let mut w = std::mem::take(sw);
            while w != 0 {
                let k = (s << 6) | w.trailing_zeros() as usize;
                w &= w - 1;
                let mut b = std::mem::take(&mut self.bits[k]);
                while b != 0 {
                    let j = (k << 6) | b.trailing_zeros() as usize;
                    b &= b - 1;
                    let [v, m] = std::mem::take(&mut self.acc[j]);
                    self.dense.push((j, v));
                    self.mag.push(m);
                }
            }
        }
    }
}

thread_local! {
    static FINISH_WS: std::cell::Cell<FinishWs> = std::cell::Cell::new(FinishWs::default());
}

#[allow(clippy::too_many_arguments)]
fn finish_cut_impl(
    raw: RawCut,
    n: usize,
    lp_rows: &[Vec<(usize, f64)>],
    is_int: &[bool],
    lo: &[f64],
    up: &[f64],
    x: &[f64],
    incumbent: Option<&[f64]>,
) -> Option<Candidate> {
    // 入れ子で呼ばれても取り出した側は空の作業領域になるだけ (借用の衝突はない)
    let mut ws = FINISH_WS.with(|c| c.take());
    let r = finish_cut_impl_ws(raw, n, lp_rows, is_int, lo, up, x, incumbent, &mut ws);
    FINISH_WS.with(|c| c.set(ws));
    r
}

#[allow(clippy::too_many_arguments)]
fn finish_cut_impl_ws(
    raw: RawCut,
    n: usize,
    lp_rows: &[Vec<(usize, f64)>],
    is_int: &[bool],
    lo: &[f64],
    up: &[f64],
    x: &[f64],
    incumbent: Option<&[f64]>,
    ws: &mut FinishWs,
) -> Option<Candidate> {
    let kind = raw.kind;
    // 試作 `ENOMOTO_MIP_CMIRDELTA` の診断: 新しい δ で作った CMIR か
    let cmirdelta_new = super::cmirdelta::on() && super::cmirdelta::is_new_raw(&raw.coefs, raw.rhs);
    // 構造変数ごとの係数を密な作業領域 (呼び出し側が長さ n の 0 で用意し、ここで 0 に戻す) に集める。
    // 以前は BTreeMap で、集約行の非零が数千のときは finish_cut が tableau 行のカット生成と同程度の時間を使っていた
    ws.ensure(n);
    // 試作 `ENOMOTO_MIP_FINISH_CANCEL` (analysis/rootgap_20261121/wrong_roci): 列ごとに、足し合わせる前の項の絶対値の和 (打ち消す前の大きさ) を持つ。
    // 同じ列が ± で入る (変数上下限の置き換えと行の活動量の代入) と打ち消して浮動小数の残り (1e-16 程度) だけが残り、それが最大係数として
    // 1 に引き伸ばされ、誤ったカットになっていた (rocI-4-11 の LIFTED_COVER: 実質 0 <= 0 のカットが x347 <= 0 になり最適解を切った)
    // 既定で使う前提の試作 (`ENOMOTO_MIP_FINISH_CANCEL=0` で以前の動き)。小さい係数の吸収の下限 (`ENOMOTO_MIP_CUT_SMALL_FLOOR`) は絶対値 1e-7 以下しか
    // 拾わないので、係数が大きい行 (1e3 以上) の打ち消しの残りはすり抜けうる。こちらは列ごとの打ち消す前の大きさに対する相対で見る
    let cancel = env_def!("ENOMOTO_MIP_FINISH_CANCEL", "1").is_some();
    // 試作 `ENOMOTO_MIP_SUBMIP_TICKS` の `c` (analysis/workcount_20261125): 仕上げで触った非零 (生のカットの項・代入した LP の行) を分離の手間に数える
    // (仕上げは手間を数えておらず、表の行のカットの多い根のカットのループで、手間が CPU の約半分にしか数えられていなかった)
    let mut fin_work = raw.coefs.len() as u64;
    for &(k, c) in &raw.coefs {
        if k < n {
            ws.add(k, c);
        } else {
            fin_work += lp_rows[k - n].len() as u64;
            for &(j, a) in &lp_rows[k - n] {
                ws.add(j, c * a);
            }
        }
    }
    ws.drain();
    let xmag: f64 = ws.dense.iter().zip(&ws.mag).map(|(t, m)| (m * x[t.0]).abs()).sum();
    let (dense, mag) = (&mut ws.dense, &ws.mag);
    if crate::ticks::submip_ticks('c') {
        crate::ticks::add(crate::ticks::SEP, fin_work + dense.len() as u64);
    }
    let small_rel = tunable!("ENOMOTO_T_MIP_CUT_SMALL_REL", 1e-4, f64);
    let small_floor = if env_def!("ENOMOTO_MIP_CUT_SMALL_FLOOR", "1").is_some() { tunable!("ENOMOTO_T_MIP_CUT_SMALL_FLOOR", 1e-3, f64) } else { 0.0 };
    let mut rhs0 = raw.rhs;
    if cancel && !mag.is_empty() {
        // 打ち消した後の係数が、その列の打ち消す前の大きさの 1e-9 倍以下なら打ち消しの残りとみなす (既存の「cmax の 1e-9 倍以下は捨てる」と同じ尺度)。
        // 残りがすべて下の小さい係数の吸収 (下限つき) で消えるなら何もしない (既定の動きを変えない)。消えない残りが 1 つでもあれば、残りを全部 0 にする
        let cmax0 = dense.iter().fold(0.0f64, |m, &(_, v)| m.max(v.abs()));
        let thr0 = small_rel * cmax0.max(small_floor);
        let mut resid: Vec<usize> = Vec::new();
        let mut not_floor = 0u64;
        for (t, (&(_, v), &s)) in dense.iter().zip(mag).enumerate() {
            if v != 0.0 && v.abs() <= 1e-9 * s {
                resid.push(t);
                not_floor += (v.abs() > thr0) as u64;
            }
        }
        if !resid.is_empty() {
            use std::sync::atomic::Ordering::Relaxed;
            CANCEL_STATS[0].fetch_add(resid.len() as u64, Relaxed);
            CANCEL_STATS[1].fetch_add(1, Relaxed);
            if not_floor > 0 {
                CANCEL_STATS[2].fetch_add(not_floor, Relaxed);
                CANCEL_STATS[3].fetch_add(1, Relaxed);
                // 残りを消す分だけ右辺を緩める。その側の境界が無限なら、丸めの誤差の幅のものだけ 0 とみなし、ほかは残す
                for &t in &resid {
                    let (j, v) = dense[t];
                    if super::cuts::small_term_relax(16) {
                        match super::cuts::small_term_min(v, lo[j], up[j], super::cuts::NOISE_REL * mag[t]) {
                            Some(m) => rhs0 -= m,
                            None => continue,
                        }
                    }
                    dense[t].1 = 0.0;
                }
                dense.retain(|&(_, v)| v != 0.0);
                if dense.is_empty() {
                    CANCEL_STATS[4].fetch_add(1, Relaxed);
                }
            }
        }
    }
    // 論理変数を行に戻すと、右辺も係数 × 行の境界の足し合わせになる。1e13 級の行では打ち消した後に丸めが残るので、その幅だけ緩める
    // (生のカットの側の右辺は [`super::cuts::sum_noise`] で緩めてある。analysis/widecoef_20261224 の 33 節)
    if super::cuts::rhs_noise_on(2) && raw.coefs.iter().any(|t| t.0 >= n) {
        let amax = dense.iter().fold(0.0f64, |m, t| m.max(t.1.abs()));
        // 丸めの幅が残す係数の `ENOMOTO_T_CUT_NOISE_FIN` (既定 1e-9、0 で前の 1e-7) 倍を越えるなら緩める。1e7 どうしを引いた右辺に残る 1.9e-9 を見込まないと、
        // LP の下界が大きく跳ねて最適解を失うことがある (fuzz_switch の種 64476・85703。analysis/widecoef_20261224 の 74 節)
        let e = 4.0 * f64::EPSILON * xmag;
        let r = tunable!("ENOMOTO_T_CUT_NOISE_FIN", 1e-9, f64);
        rhs0 += if r > 0.0 && e.is_finite() && e > r * amax { e } else { super::cuts::sum_noise(xmag, || amax) };
    }
    let mut rhs = rhs0;
    let cmax = dense.iter().fold(0.0f64, |m, &(_, v)| m.max(v.abs()));
    if cmax <= 0.0 || !rhs.is_finite() {
        return None;
    }
    // 小さい係数は境界で吸収して消す (HiGHS の `postprocessCut` は 100·feastol·max(cmax, 1e-3) ≈ 1e-4·cmax 以下を消す)。
    // カットは Σ c x <= rhs の向きなので、c_j x_j >= min(c_j lo_j, c_j up_j) (c_j > 0 なら下限、c_j < 0 なら上限) から
    // Σ_{k≠j} c_k x_k <= rhs - c_j x_j <= rhs - min(...) となり、右辺を緩める向きにだけ動く。
    // 閾値は `ENOMOTO_T_MIP_CUT_SMALL_REL` (既定 1e-4、1e-9 で以前と同じ)。その境界が無限のときは、以前の閾値 1e-9 以下なら
    // カットを捨て、それより大きければ係数を残す (以前より多くは捨てない)
    // 直し (analysis/rootgap_20261121/wrong_widden、2026-11-21): HiGHS の `postprocessCut` と同じく、閾値の基準の最大係数に下限
    // `ENOMOTO_T_MIP_CUT_SMALL_FLOOR` (既定 1e-3) を置く (閾値は 1e-4 × max(最大係数, 1e-3)、つまり絶対値 1e-7 以下の係数は必ず吸収する)。
    // 論理変数を元の行に展開すると係数がほぼ打ち消し合い、許容誤差の大きさ (1e-9 程度) の残りだけのカットがある。下限がないと
    // それを最大係数 1 に拡大して妥当でないカットにする (neos-4722843-widden の持ち上げつきの被覆: 展開すると係数 8e-10、右辺 8e-10 の
    // 行が x35 + x37 <= 1 になり、最適解 (x35 = x37 = 1) を切って 27308.196 を最適と返していた)。`ENOMOTO_MIP_CUT_SMALL_FLOOR=0` で以前の動き
    let small_base = cmax.max(small_floor);
    let mut coefs: Vec<(usize, f64)> = Vec::with_capacity(dense.len());
    // 下限があるために吸収した係数の数 (以前の閾値では残ったもの。数え上げ [`SMALL_FLOOR_STATS`] 用)
    let mut floor_only = 0u64;
    for &(j, c) in dense.iter() {
        if c.abs() <= small_rel * small_base {
            let by_floor = c.abs() > small_rel * cmax;
            let m = if c > 0.0 { c * lo[j] } else { c * up[j] };
            if m.is_finite() {
                rhs -= m;
                floor_only += by_floor as u64;
                continue;
            }
            // 下限で閾値が上がった分 (以前の閾値を超え、新しい閾値以下) で境界が無限なら、吸収できないので捨てる (HiGHS も捨てる)
            if by_floor {
                SMALL_FLOOR_STATS[3].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                return None;
            }
            if c.abs() <= 1e-9 * cmax {
                return None;
            }
        }
        coefs.push((j, c));
    }
    if floor_only > 0 {
        SMALL_FLOOR_STATS[0].fetch_add(floor_only, std::sync::atomic::Ordering::Relaxed);
        SMALL_FLOOR_STATS[1].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
    }
    if coefs.is_empty() {
        if floor_only > 0 {
            SMALL_FLOOR_STATS[2].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
        }
        return None;
    }
    // 係数の締め付け (HiGHS の `HighsDomain::tightenCoefficients`): 最大活動量が右辺を delta 超えるなら、
    // 係数の絶対値が delta を超える整数列の係数を delta に下げる (x がその境界から 1 以上離れれば、残りの項の
    // 最大活動量だけで成り立つので、右辺も同じだけ動かしてよい)。`ENOMOTO_MIP_NO_CUT_TIGHTEN` で無効。
    if env_str!("ENOMOTO_MIP_NO_CUT_TIGHTEN").is_none() {
        let mut maxact = 0.0;
        let mut fin = true;
        for &(j, c) in &coefs {
            let m = if c > 0.0 { c * up[j] } else { c * lo[j] };
            if !m.is_finite() {
                fin = false;
                break;
            }
            maxact += m;
        }
        let delta = maxact - rhs;
        // 診断 (デバッグ解 `ENOMOTO_MIP_DEBUG_SOL` があるとき、analysis/slowm_20261119): 締め付けの前は満たし後で破るなら列・係数・境界を出す
        let dbg_before = super::solver::DEBUG_SOL.with(|d| d.borrow().as_ref().map(|xd| (xd.clone(), coefs.clone(), rhs)));
        if fin && delta > 1e-6 * (1.0 + rhs.abs()) {
            // 直し `ENOMOTO_MIP_TIGHTEN_INTBOUND` (analysis/slowm_20261119。2026-11-19 から既定で使う、`=0` で以前の動き): 締め付けの正しさは
            // 「x_j がその境界でなければ境界から 1 以上離れる」ことに頼るので、使う境界 (c > 0 なら上限、c < 0 なら下限) が整数のときだけ締める。
            // カットの整数列 (`cut_int`) は暗黙の整数の連続列を含み、その境界は丸められていないことがある (fuzz の seed 3103: 列 7 の下限 0.532 で
            // 締めたカットが最適解を切り、−10.95 を最適と返していた。正しくは −14)
            let intb = env_def!("ENOMOTO_MIP_TIGHTEN_INTBOUND", "1").is_some();
            let integral = |b: f64| (b - b.round()).abs() <= 1e-9;
            for (j, c) in coefs.iter_mut() {
                if intb && !integral(if *c > 0.0 { up[*j] } else { lo[*j] }) {
                    continue;
                }
                if is_int[*j] && c.abs() > delta + 1e-9 {
                    if *c > 0.0 {
                        rhs -= (*c - delta) * up[*j];
                        *c = delta;
                    } else {
                        rhs += (-*c - delta) * lo[*j];
                        *c = -delta;
                    }
                }
            }
        }
        if let Some((xd, c0, r0)) = dbg_before {
            let a0: f64 = c0.iter().map(|&(j, c)| c * xd[j]).sum();
            let a1: f64 = coefs.iter().map(|&(j, c)| c * xd[j]).sum();
            if a0 <= r0 + 1e-6 * (1.0 + r0.abs()) && a1 > rhs + 1e-6 * (1.0 + rhs.abs()) {
                eprintln!("MIP_DEBUG_SOL: CUT_TIGHTEN made the cut cut off the debug solution: before {a0:.6e} <= {r0:.6e}, after {a1:.6e} > {rhs:.6e}, delta {delta:.6e}");
                for (&(j, c), &(_, c1)) in c0.iter().zip(coefs.iter()) {
                    eprintln!("MIP_DEBUG_SOL:   col {j} int {} c {c:.6e} -> {c1:.6e} lo {:.6e} up {:.6e} x_dbg {:.6e}", is_int[j], lo[j], up[j], xd[j]);
                }
            }
        }
    }
    // 試作 `ENOMOTO_MIP_CUTCLQ` (既定は切、[`super::cutclq`]): 上の 1 行の締めの後、0-1 列の係数をクリークの表で締める。締められなかったカットで
    // 表を引く手間は、仕上げたカットの手間 (生のカットの項・代入した LP の行の非零と、仕上げた係数の数) の合計まで ([`super::cutclq::tighten`])
    if super::cutclq::on() {
        let fw = fin_work + coefs.len() as u64;
        let t = super::cutclq::tighten(&mut coefs, &mut rhs, is_int, lo, up, fw);
        if t && super::cutclq::diag_on() {
            super::cutclq::LAST_TIGHTENED.with(|c| c.set(true));
        }
    }
    // 試作 `ENOMOTO_MIP_GAP4` の `l` (既定では使わない。analysis/gap4_rootstuck_mem_20261109.md): HiGHS の `HighsCutGeneration::postprocessCut`
    // と同じく、カットの非零を 100 + 0.15 × 列 までにする。超えた分は、LP の解が大域の境界にある列の項 (係数が正なら下限、負なら上限) を
    // 係数の小さい順に落とし、右辺を `c × 境界` だけ直す (落とした項は境界で下から押さえるので妥当なまま、LP の解での違反は変わらない)。
    // 落とせる項が足りなければ捨てる。neos-957323・tbfp-network の根のカットは 1 本 3.5〜4 万非零で、木の各スレッドのプール・LP が大きかった
    if super::solver::gap4('l') {
        let maxlen = 100 + (0.15 * n as f64) as usize;
        if coefs.len() > maxlen {
            let need = coefs.len() - maxlen;
            let tol = 1e-9;
            let mut cancel: Vec<usize> = (0..coefs.len())
                .filter(|&t| {
                    let (j, c) = coefs[t];
                    if c > 0.0 { lo[j].is_finite() && x[j] <= lo[j] + tol } else { up[j].is_finite() && x[j] >= up[j] - tol }
                })
                .collect();
            if cancel.len() < need {
                return None;
            }
            cancel.sort_by(|&a, &b| coefs[a].1.abs().total_cmp(&coefs[b].1.abs()));
            let mut drop = vec![false; coefs.len()];
            for &t in &cancel[..need] {
                let (j, c) = coefs[t];
                rhs -= c * if c > 0.0 { lo[j] } else { up[j] };
                drop[t] = true;
            }
            let mut k = 0;
            coefs.retain(|_| {
                k += 1;
                !drop[k - 1]
            });
            GAP4_CUT_SHORTENED.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
        }
    }
    // 係数の幅 (dynamism) が大きすぎるカットは数値的に危ないので捨てる (小さい係数を吸収した後で判定する)
    let cmax = coefs.iter().fold(0.0f64, |m, &(_, c)| m.max(c.abs()));
    let cmin = coefs.iter().fold(f64::INFINITY, |m, &(_, c)| m.min(c.abs()));
    FINISH_DYN.with(|c| c.set(cmax / cmin));
    if cmax / cmin > 1e6 {
        FINISH_DYN_REJ.with(|c| c.set(true));
        return None;
    }
    // 最大係数 1 にスケール
    let s = 1.0 / cmax;
    for c in coefs.iter_mut() {
        c.1 *= s;
    }
    rhs *= s;
    let act: f64 = coefs.iter().map(|&(j, c)| c * x[j]).sum();
    let norm: f64 = coefs.iter().map(|&(_, c)| c * c).sum::<f64>().sqrt();
    let viol = act - rhs;
    // 伝播専用の行 ([`finish_cut_any`]) は LP 解を切らなくても通す
    let any = FINISH_ANY.with(|c| c.get());
    if !any && viol <= 1e-6 * (1.0 + rhs.abs()) {
        return None;
    }
    let efficacy = viol / norm;
    if !any && efficacy < 1e-5 {
        return None;
    }
    // 安全確認: 暫定解を切るカットは (生成の誤りなので) 捨てる
    if let Some(inc) = incumbent {
        let a: f64 = coefs.iter().map(|&(j, c)| c * inc[j]).sum();
        // 試作 `ENOMOTO_MIP_CUTINC_BOX` ([`inc_outside`]): 暫定解がもう境界の外なら、切っても誤りの証拠にならないので捨てない
        if a > rhs + 1e-6 * (1.0 + rhs.abs()) {
            let out = inc_outside(inc, lo, up);
            CUTINC[out as usize].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
            if !(out && cutinc_box()) {
                if env_str!("ENOMOTO_MIP_LOG").is_some() {
                    eprintln!("MIP: warning: a generated cut cuts off the incumbent (rejected)");
                }
                return None;
            }
        }
    }
    if cmirdelta_new {
        super::cmirdelta::note_new_cand(&coefs, rhs);
    }
    // 係数の領域は吸収の前の長さで取ってあるが、下の `into` がちょうどの長さの配列に写して返すので、余りは残らない
    Some(Candidate { coefs: coefs.into(), rhs, efficacy, forced: false, src: 0, sub: 0, kind })
}

/// 暫定解を切ったカットの数 (全スレッドの合計): [暫定解が境界の中にある, 境界の外にある]
pub(super) static CUTINC: [std::sync::atomic::AtomicU64; 2] = [const { std::sync::atomic::AtomicU64::new(0) }; 2];

/// 試作 `ENOMOTO_MIP_CUTINC_BOX=1` (既定は切、analysis/opt1217_20261228): 暫定解を切るカットを捨てる安全確認 ([`finish_cut_impl`]) を、
/// 暫定解がカットを作るのに使った境界の中にあるときだけにする。打ち切り値から出た境界 (被約費用の固定・目的の伝播) は暫定解を外すことがあり、
/// その境界を使う正しいカットは暫定解を切る。前は、境界がよく締まった問題ほど効くカットを捨てていた
fn cutinc_box() -> bool {
    env_str!("ENOMOTO_MIP_CUTINC_BOX").is_some_and(|v| v != "0" && v != "off")
}

/// 暫定解 `inc` が境界 `lo..up` の外にあるか (許容の範囲を超えて外れた列が 1 つでもある)
fn inc_outside(inc: &[f64], lo: &[f64], up: &[f64]) -> bool {
    inc.iter().zip(lo.iter().zip(up)).any(|(&v, (&l, &u))| v < l - 1e-6 * (1.0 + l.abs()) || v > u + 1e-6 * (1.0 + u.abs()))
}

impl RawCut {
    /// 点 `x` が破っているか (許容 1e-6 × 係数と右辺の大きさ)
    fn violated(&self, x: &[f64]) -> bool {
        let (v, big) = self.coefs.iter().fold((-self.rhs, 1.0f64), |(v, b), &(j, a)| (v + a * x[j], b.max(a.abs())));
        v > 1e-6 * big.max(self.rhs.abs())
    }
}

/// 診断 [`super::cutrow`]: 候補の種類
fn cutrow_kind(c: &Candidate) -> u8 {
    use super::cutrow as k;
    match (c.src % sepprof::SRC_FACE, c.sub) {
        (sepprof::SRC_CLIQUE, _) => k::CLIQUE,
        (sepprof::SRC_IMPLBD, _) => k::IMPLBD,
        (sepprof::SRC_ROWS, 1 | 2) => k::COVER,
        (sepprof::SRC_ROWS, 3) => k::FLOWCOVER,
        (sepprof::SRC_ROWS, _) => k::CMIR1,
        (sepprof::SRC_ZH, _) => k::ZEROHALF,
        (sepprof::SRC_PATH | sepprof::SRC_PATHH, _) => k::PATH,
        (sepprof::SRC_MCF, _) => k::MCF,
        (sepprof::SRC_TAB, _) => k::TABLEAU,
        (sepprof::SRC_EXTRA, SUB_MTZ) => k::MTZ,
        (sepprof::SRC_EXTRA, SUB_BALCUT) => k::BALCUT,
        _ => k::OTHER,
    }
}

/// 試作 `ENOMOTO_MIP_PSPLIT` ([`super::psplit::whole_cuts`]): まとめて作ったカットを、必ず入れる候補にする。係数の幅が 1e6 を超えるものは捨てる
/// ([`conf_candidate`] と同じ)。尺度は 2 の冪で、最大と最小の係数の幾何平均を 1 に近づける (最大を 1 にすると小さい係数の列の破れが許容に埋もれる)
fn psplit_candidate(raw: RawCut, x: &[f64]) -> Option<Candidate> {
    let (lo, hi) = raw.coefs.iter().fold((f64::INFINITY, 0.0f64), |(l, h), &(_, c)| (l.min(c.abs()), h.max(c.abs())));
    if raw.coefs.is_empty() || hi / lo > 1e6 {
        return None;
    }
    let s = 2f64.powi(-(0.5 * (lo.log2() + hi.log2())).round() as i32);
    let coefs: Vec<(usize, f64)> = raw.coefs.iter().map(|&(j, c)| (j, c * s)).collect();
    let rhs = raw.rhs * s;
    let norm = coefs.iter().map(|e| e.1 * e.1).sum::<f64>().sqrt();
    let viol = coefs.iter().map(|&(j, c)| c * x[j]).sum::<f64>() - rhs;
    Some(Candidate { coefs: coefs.into(), rhs, efficacy: (viol / norm).max(1e-5), forced: true, src: 0, sub: 0, kind: 0 })
}

/// 試作 `ENOMOTO_MIP_CONFCUT`: 衝突・証明の行 `coefs x <= rhs` (係数は列の昇順) を分離の候補にする。[`finish_cut_impl`] の終わりと同じく、
/// 係数の幅が 1e6 を超えるものを捨て、最大係数 1 に揃え、破れ > 1e-6 (1 + |右辺|)・効き目 >= 1e-5 のものだけを返す
/// (暫定解を切るかの確かめはしない: 打ち切り値の証明・打ち切り値で刈ったノードの衝突は暫定解を切りうる)
fn conf_candidate(mut coefs: Vec<(usize, f64)>, mut rhs: f64, x: &[f64]) -> Option<Candidate> {
    coefs.retain(|&(_, c)| c != 0.0);
    if coefs.is_empty() {
        return None;
    }
    let cmax = coefs.iter().fold(0.0f64, |m, &(_, c)| m.max(c.abs()));
    let cmin = coefs.iter().fold(f64::INFINITY, |m, &(_, c)| m.min(c.abs()));
    if cmax / cmin > 1e6 {
        return None;
    }
    let s = 1.0 / cmax;
    for c in coefs.iter_mut() {
        c.1 *= s;
    }
    rhs *= s;
    let act: f64 = coefs.iter().map(|&(j, c)| c * x[j]).sum();
    let norm: f64 = coefs.iter().map(|&(_, c)| c * c).sum::<f64>().sqrt();
    let viol = act - rhs;
    if viol <= 1e-6 * (1.0 + rhs.abs()) {
        return None;
    }
    let efficacy = viol / norm;
    if efficacy < 1e-5 {
        return None;
    }
    Some(Candidate { coefs: coefs.into(), rhs, efficacy, forced: false, src: 0, sub: 0, kind: 0 })
}

/// 効き目の大きい順に、既に選んだものとほぼ平行 (|cos| > 0.99) なものを除いて選ぶ。
/// 試作 `ENOMOTO_MIP_MPSEP` (既定では使わない、analysis/mpsep_20261106.md) の値。サブ MIP では使わない。値に `m` を含めば主の根のループだけ、
/// `b` を含めば裏のカットの写しだけ。
fn mpsep_flags(submip: bool, in_job: bool) -> Option<String> {
    let v = env_def!("ENOMOTO_MIP_MPSEP", "oqmgs")?;
    if submip || (v.contains('m') && in_job) || (v.contains('b') && !in_job) {
        return None;
    }
    Some(v.to_string())
}

fn select_cuts(cands: Vec<Candidate>, max_cuts: usize, p: &MipProblem) -> Vec<Candidate> {
    if env_str!("ENOMOTO_MIP_CUTSEL_OLD").is_some() {
        return select_cuts_old(cands, max_cuts);
    }
    select_cuts_hybrid(cands, max_cuts, p)
}

/// 固定費用ネットワーク型か: 連続変数 1 つと整数変数 1 つからなる行 (VUB/VLB) が行の
/// `ENOMOTO_T_FC_ROW_FRAC` (0.5、[`super::rmcut`]。前の形は 0.7) 以上で、連続変数の `ENOMOTO_T_FC_COL_FRAC` (0.9) 以上がそのような行を持つ。
fn fixed_charge_network(p: &MipProblem) -> bool {
    fixed_charge_network_with(p, rmcut!("ENOMOTO_T_FC_ROW_FRAC", 0.7, 0.5, f64))
}

/// 木のノードの分離を強める固定費用ネットワーク型の判定 ([`Solver::node_cuts_due`]): [`fixed_charge_network`] と同じだが、
/// 行の割合のしきい値は `ENOMOTO_T_FC_NODE_ROW_FRAC` (0.5)。流量保存の行も数えるので、弧に対して節点の多いネットワークでは
/// VUB の行の割合が下がる (beasleyC3: 1473 行中 852 行 = 58%、連続変数は 852 本すべてが VUB を持つ)
pub(super) fn fixed_charge_network_for_nodes(p: &MipProblem) -> bool {
    fixed_charge_network_with(p, tunable!("ENOMOTO_T_FC_NODE_ROW_FRAC", 0.5, f64))
}

/// 固定費用のネットワーク型の判定の 2 つの割合 (VUB/VLB の 2 非零の行の割合、そういう行を持つ連続列の割合)。連続列がなければ (0, 0)
pub(super) fn fc_fracs(p: &MipProblem) -> (f64, f64) {
    let ncont = (0..p.n).filter(|&j| !p.is_int[j] && !p.cols[j].is_empty() && p.col_lo[j] < p.col_up[j]).count();
    if ncont == 0 || p.m == 0 {
        return (0.0, 0.0);
    }
    let mut has_vb = vec![false; p.n];
    let mut nrows = 0usize;
    for r in &p.rows {
        if r.len() != 2 {
            continue;
        }
        let (a, b) = (r[0].0, r[1].0);
        let c = match (p.is_int[a], p.is_int[b]) {
            (false, true) => a,
            (true, false) => b,
            _ => continue,
        };
        nrows += 1;
        has_vb[c] = true;
    }
    let ncol = (0..p.n).filter(|&j| has_vb[j] && !p.is_int[j] && !p.cols[j].is_empty() && p.col_lo[j] < p.col_up[j]).count();
    (nrows as f64 / p.m as f64, ncol as f64 / ncont as f64)
}

/// 試作 `ENOMOTO_MIP_FCMIX` (既定では使わない、analysis/bighighs_20261201 の C 型 §5.9): 根のカット選択を、固定費用のネットワーク型の
/// 2 択の判定 (行の割合 ≥ 0.7 かつ列の割合 ≥ 0.9) の代わりに、重み w = 行の割合 × 列の割合 ([`fc_fracs`]) で既定の値 (質の下限
/// `ENOMOTO_T_CUTSEL_MIN_REL` 0.5・平行度 `ENOMOTO_T_CUTSEL_MAXPAR` 0.3) と緩めた値 (`ENOMOTO_T_CUTSEL_FC_MIN_REL` 0・`ENOMOTO_T_CUTSEL_FC_MAXPAR` 0.9)
/// のあいだで線形に決める。さらに tableau 行のカットは、度合い d = 1 / (1 + r × (比 − 1)) (比 = そのカットの非零 / 同じラウンドの tableau 行
/// 以外の候補の非零の中央値、r = K × そのカットの非零 / 問題の行の非零の和 = 「1 ラウンド全部がこの密さなら LP の非零が何倍になるか」、
/// K は 1 ラウンドの本数の上限、比 ≤ 1 なら d = 1) で点数に d を掛け、そのカットの値を問題の値と既定の値のあいだで d で動かす
/// (ほかの候補より密で LP を太らせるほど既定の選択に近づき後回し)。値 `a`・`k` は前の版の d、`w`・`t` は切り分け用。
/// 中心や傾きの値はなく、新しい閾値はない。スレッドの数によらない
pub(crate) fn fcmix() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_FCMIX").is_some_and(|v| v != "0" && v != "off"))
}

/// [`fcmix`] の選択。`w` は問題の重み、`k` は K / 問題の行の非零の和
fn select_cuts_fcmix(cands: Vec<Candidate>, max_cuts: usize, p: &MipProblem, w: f64, k: f64) -> Vec<Candidate> {
    let (r0, p0) = (tunable!("ENOMOTO_T_CUTSEL_MIN_REL", 0.5, f64), tunable!("ENOMOTO_T_CUTSEL_MAXPAR", 0.3, f64));
    let (r1, p1) = (tunable!("ENOMOTO_T_CUTSEL_FC_MIN_REL", 0.0, f64), tunable!("ENOMOTO_T_CUTSEL_FC_MAXPAR", 0.9, f64));
    // 切り分け用の値: `w` は tableau 行の後回しなし (d = 1)、`t` は重みを 1 に固定 (今の緩めた選択) して tableau 行の後回しだけ
    let mode = env_str!("ENOMOTO_MIP_FCMIX");
    let w = if mode == Some("t") { 1.0 } else { w };
    let (rw, pw) = (r0 + (r1 - r0) * w, p0 + (p1 - p0) * w);
    let cnorm = p.cost.iter().map(|c| c * c).sum::<f64>().sqrt();
    // tableau 行のカットの度合い d。既定 (値 `1`) は (i): d = 1 / (1 + r × (比 − 1))、比 = そのカットの非零 / 同じラウンドの tableau 行以外の
    // 候補の非零の中央値、r = K × そのカットの非零 / 問題の行の非零の和 (比 ≤ 1 なら d = 1)。値 `a` なら案 (a) の d = min(1, 1 / 比)、
    // 値 `k` なら第 1 版 (d = 1 / (1 + r))
    let med = {
        let mut v: Vec<usize> = cands.iter().filter(|c| c.src % sepprof::SRC_FACE != sepprof::SRC_TAB).map(|c| c.coefs.len()).collect();
        v.sort_unstable();
        if v.is_empty() { None } else { Some(if v.len() % 2 == 1 { v[v.len() / 2] as f64 } else { 0.5 * (v[v.len() / 2 - 1] + v[v.len() / 2]) as f64 }) }
    };
    let by_k = env_str!("ENOMOTO_MIP_FCMIX") == Some("k");
    let tab_d = |nnz: usize| -> f64 {
        if mode == Some("w") {
            1.0
        } else if by_k {
            1.0 / (1.0 + k * nnz as f64)
        } else if mode == Some("a") {
            med.map_or(1.0, |m| (m / nnz.max(1) as f64).min(1.0))
        } else {
            // (i): d = 1 / (1 + r × (比 − 1))、比 = 非零 / ほかの候補の非零の中央値、r = K × 非零 / 問題の行の非零の和 (比 ≤ 1 なら 1)
            med.map_or(1.0, |m| {
                let ratio = nnz as f64 / m.max(1.0);
                if ratio <= 1.0 { 1.0 } else { 1.0 / (1.0 + k * nnz as f64 * (ratio - 1.0)) }
            })
        }
    };
    // (点数, ノルム, 質の下限の倍率, 平行度の上限, カット)
    let mut scored: Vec<(f64, f64, f64, f64, Candidate)> = cands
        .into_iter()
        .map(|c| {
            let nc = c.coefs.iter().map(|(_, v)| v * v).sum::<f64>().sqrt();
            let s = cut_score(&c, p, cnorm);
            if c.src % sepprof::SRC_FACE == sepprof::SRC_TAB {
                let d = tab_d(c.coefs.len());
                (s * d, nc, rw * d + r0 * (1.0 - d), pw * d + p0 * (1.0 - d), c)
            } else {
                (s, nc, rw, pw, c)
            }
        })
        .collect();
    scored.sort_by(|a, b| b.0.total_cmp(&a.0));
    let Some(best) = scored.first().map(|s| s.0) else { return Vec::new() };
    let (goodmaxpar, good) = (tunable!("ENOMOTO_T_CUTSEL_GOODMAXPAR", 0.7, f64), 0.9 * best);
    let mut chosen: Vec<(f64, Candidate)> = Vec::new();
    if env_str!("ENOMOTO_MIP_DEBUG_CUTSEL").is_some() {
        let tn: Vec<usize> = scored.iter().filter(|x| x.4.src % sepprof::SRC_FACE == sepprof::SRC_TAB).map(|x| x.4.coefs.len()).collect();
        eprintln!("CUTSEL FCMIX: tableau cands {} nnz mean {:.1}", tn.len(), tn.iter().sum::<usize>() as f64 / tn.len().max(1) as f64);
    }
    for (score, nc, mr, mp, c) in scored {
        if chosen.len() >= max_cuts {
            break;
        }
        if score < mr * best {
            continue;
        }
        let limit = if score >= good { goodmaxpar } else { mp };
        if !chosen.iter().any(|(nd, d)| c.coefs.dot(&d.coefs).abs() > limit * nc * nd) {
            chosen.push((nc, c));
        }
    }
    if env_str!("ENOMOTO_MIP_DEBUG_CUTSEL").is_some() {
        let nt = chosen.iter().filter(|(_, c)| c.src % sepprof::SRC_FACE == sepprof::SRC_TAB).count();
        eprintln!("CUTSEL FCMIX: w {w:.3}, best {best:.4}, non-tableau nnz median {med:?}, chosen {} (tableau {nt})", chosen.len());
    }
    chosen.into_iter().map(|(_, c)| c).collect()
}

fn fixed_charge_network_with(p: &MipProblem, row_frac: f64) -> bool {
    // 前処理で消えた列 (行に現れない、固定された) は数えない
    let ncont = (0..p.n).filter(|&j| !p.is_int[j] && !p.cols[j].is_empty() && p.col_lo[j] < p.col_up[j]).count();
    if ncont == 0 || p.m == 0 {
        return false;
    }
    let mut has_vb = vec![false; p.n];
    let mut nrows = 0usize;
    for r in &p.rows {
        if r.len() != 2 {
            continue;
        }
        let (a, b) = (r[0].0, r[1].0);
        let c = match (p.is_int[a], p.is_int[b]) {
            (false, true) => a,
            (true, false) => b,
            _ => continue,
        };
        nrows += 1;
        has_vb[c] = true;
    }
    let ncol = has_vb.iter().filter(|&&v| v).count();
    if env_str!("ENOMOTO_MIP_LOG").is_some() {
        eprintln!("MIP: fixed-charge check: vb rows {nrows} of {}, continuous with vb {ncol} of {ncont}", p.m);
    }
    let col_frac = tunable!("ENOMOTO_T_FC_COL_FRAC", 0.9, f64);
    let raw = nrows as f64 >= row_frac * p.m as f64 && ncol as f64 >= col_frac * ncont as f64;
    // 試作 `ENOMOTO_MIP_CUTMIX=h`: 再スタートでの入れ替わりにヒステリシス (analysis/cutmix_20261111.md)
    super::cutmix::fc_hyst(raw, row_frac, col_frac, nrows as f64 / p.m as f64, ncol as f64 / ncont as f64)
}

/// 試作 `ENOMOTO_MIP_NODECNT` の `r`: カットの指紋 (係数・右辺のビットのハッシュ、非零だけ)
pub(super) fn cut_fingerprint(coefs: &[(usize, f64)], rhs: f64) -> u64 {
    fingerprint_of(coefs, rhs)
}

fn fingerprint_of<C: CoefSeq + ?Sized>(coefs: &C, rhs: f64) -> u64 {
    use std::hash::{Hash, Hasher};
    let mut h = std::collections::hash_map::DefaultHasher::new();
    for (j, a) in coefs.citer() {
        if a != 0.0 {
            j.hash(&mut h);
            a.to_bits().hash(&mut h);
        }
    }
    rhs.to_bits().hash(&mut h);
    h.finish()
}

/// 疎なベクトル (列番号の昇順) の内積。
/// 2 本のカットの係数の向きの余弦 (絶対値)。
pub(super) fn cut_parallelism(a: &[(usize, f64)], b: &[(usize, f64)]) -> f64 {
    parallelism_of(a, b)
}

fn parallelism_of<C: CoefSeq + ?Sized>(a: &C, b: &C) -> f64 {
    let na = a.citer().map(|(_, v)| v * v).sum::<f64>().sqrt();
    let nb = b.citer().map(|(_, v)| v * v).sum::<f64>().sqrt();
    if na == 0.0 || nb == 0.0 {
        return 0.0;
    }
    dot_of(a, b).abs() / (na * nb)
}

fn dot_of<C: CoefSeq + ?Sized>(a: &C, b: &C) -> f64 {
    let (mut i, mut k, mut dot) = (0, 0, 0.0);
    while i < a.clen() && k < b.clen() {
        let ((x, u), (y, v)) = (a.cat(i), b.cat(k));
        if x == y {
            dot += u * v;
            i += 1;
            k += 1;
        } else if x < y {
            i += 1;
        } else {
            k += 1;
        }
    }
    pick_ticks(crate::ticks::LUM, i + k);
    dot
}

/// `ENOMOTO_MIP_TICKFILL` の `h`: カットの選抜 (点数付け・平行度の総当たり)・プールへの写しの、見た非零の数を手間に足す
#[inline]
fn pick_ticks(kind: usize, nnz: usize) {
    if crate::ticks::tickfill('h') {
        crate::ticks::add(kind, nnz as u64);
    }
}

/// SCIP の `cutsel_hybrid` に倣ったカット選択: スコア = 効き目 + 0.1 × 目的関数との平行度 + 0.1 × 整数列の割合。
/// スコアの高い順に採り、採ったカットとの平行度 (|cos|) が 0.3 を超えるものは捨てる。ただしスコアが最良の
/// 0.9 倍以上の「良い」カットは平行度 0.7 まで許す (SCIP の既定は 0.1 / 0.5 だが、こちらはカットのラウンド数が
/// 少ないので緩めにした方が良かった)。
fn select_cuts_hybrid(cands: Vec<Candidate>, max_cuts: usize, p: &MipProblem) -> Vec<Candidate> {
    select_cuts_hybrid_with(cands, max_cuts, p, tunable!("ENOMOTO_T_CUTSEL_MIN_REL", 0.5, f64), tunable!("ENOMOTO_T_CUTSEL_MAXPAR", 0.3, f64))
}

/// [`select_cuts_hybrid`] の質の閾値 (最良の何倍未満を捨てるか) と平行度の上限を指定する版。
fn select_cuts_hybrid_with(cands: Vec<Candidate>, max_cuts: usize, p: &MipProblem, min_rel: f64, maxpar: f64) -> Vec<Candidate> {
    select_cuts_hybrid_anchor(cands, max_cuts, p, min_rel, maxpar, None)
}

/// [`select_cuts_hybrid`] のスコア。
fn cut_score(c: &Candidate, p: &MipProblem, cnorm: f64) -> f64 {
    // 密なカットを避ける (`ENOMOTO_T_CUTSEL_DENSITY_EXP` = α: スコアを 非零の数^α で割る。HiGHS は効いている
    // 非零の数で割る (α = 1 相当)。密なカットは LP の反復が増え、カットの行から作る次のカットも密になる)
    let s = cut_quality(c, p, cnorm) / (c.coefs.len().max(1) as f64).powf(tunable!("ENOMOTO_T_CUTSEL_DENSITY_EXP", 0.0, f64));
    // 試作 `ENOMOTO_MIP_CUTSEL_DENS` ([`cutsel_dens`]): 1 / (1 + 1 ラウンドの本数の上限 × 非零の数 / 問題の非零の数) を掛ける
    let k = CUTSEL_DENS_SCALE.with(|v| v.get());
    if k > 0.0 { s / (1.0 + k * c.coefs.len() as f64) } else { s }
}

/// [`select_cuts_hybrid_with`] の、質の閾値の基準のスコアを `anchor` で与えられる版 (`None` なら候補の最良のスコア)。
fn select_cuts_hybrid_anchor(cands: Vec<Candidate>, max_cuts: usize, p: &MipProblem, min_rel: f64, maxpar: f64, anchor: Option<f64>) -> Vec<Candidate> {
    let cnorm = p.cost.iter().map(|c| c * c).sum::<f64>().sqrt();
    let mut scored: Vec<(f64, f64, Candidate)> = cands
        .into_iter()
        .map(|c| {
            pick_ticks(crate::ticks::LUM, 3 * c.coefs.len());
            let nc = c.coefs.iter().map(|(_, v)| v * v).sum::<f64>().sqrt();
            (cut_score(&c, p, cnorm), nc, c)
        })
        .collect();
    scored.sort_by(|a, b| b.0.total_cmp(&a.0));
    let Some(best_score) = scored.first().map(|s| s.0) else { return Vec::new() };
    let best_score = anchor.map_or(best_score, |a| a.min(best_score));
    if env_str!("ENOMOTO_MIP_DEBUG_CUTSEL").is_some() {
        let above = scored.iter().filter(|s| s.0 >= min_rel * best_score).count();
        let top: Vec<String> = scored
            .iter()
            .take(6)
            .map(|(s, nc, c)| {
                let objpar = if cnorm > 0.0 && *nc > 0.0 { c.coefs.iter().map(|(j, v)| v * p.cost[j]).sum::<f64>().abs() / (cnorm * nc) } else { 0.0 };
                format!("{s:.4}(eff {:.4} op {objpar:.2} nnz {})", c.efficacy, c.coefs.len())
            })
            .collect();
        let max_eff = scored.iter().map(|s| s.2.efficacy).fold(0.0, f64::max);
        eprintln!("CUTSEL: {} cands, {above} above {min_rel} x best, max eff {max_eff:.4}; top {}", scored.len(), top.join(" "));
    }
    // 質が最良の 0.9 倍以上の「良い」カットの平行度の上限 (`maxpar` より小さくてもそのまま使う。固定費用型の緩めた選択で
    // maxpar に合わせて 0.9 にすると sp150x300d の根の下界が 65.3 -> 58.0 に下がった)
    let (goodmaxpar, good) = (tunable!("ENOMOTO_T_CUTSEL_GOODMAXPAR", 0.7, f64), 0.9 * best_score);
    // `ENOMOTO_T_CUTSEL_MIN_REL` (既定 0.5): 質が最良の何倍未満のカットは採らない (Wesselmann・Suhl の MOPS と同じ
    // 最良の 50%)。弱いカットを LP に入れず、1 ラウンドの LP を軽くする (根の LP の反復: qnet1 1936 -> 1149、
    // h80x6320d 7202 -> 3378)。40 問 2 回: sgeomean 27.84 -> 26.72、28.10 -> 26.81 (misc07 36 -> 11 秒、mik-250 33 -> 25 秒)。
    // 0.3 は 27.13。0 なら以前と同じ (上限 50 本まで全部)
    let min_score = min_rel * best_score;
    // `ENOMOTO_T_CUTSEL_FILL_FRAC` = f (> 0): 相対閾値で採ったカットが max_cuts·f 本未満なら、閾値を下げて
    // (候補の上位半分まで) max_cuts·f 本になるまで足す (HiGHS の `HighsCutPool::separate` の「少なすぎれば上位半分」)。
    // p0201 は候補 130-480 本から 1-4 本しか採らず、25 ラウンドかけても根の下界が伸び切らなかった
    let fill = (tunable!("ENOMOTO_T_CUTSEL_FILL_FRAC", 0.0, f64) * max_cuts as f64).round() as usize;
    let half = scored.len().div_ceil(2);
    let dbg = env_str!("ENOMOTO_MIP_DEBUG_CUTSEL").is_some();
    // 診断 `ENOMOTO_MIP_DEBUG_SEPPROF`: 落ちた理由を分離器ごとに数える (選ぶ中身は変えない)
    if sepprof::on() {
        sepprof::PROF.with(|pr| {
            let mut pr = pr.borrow_mut();
            let mut nch = 0usize;
            let mut acc: Vec<(f64, usize)> = Vec::new();
            for (score, nc, c) in scored.iter() {
                let i = (c.src % sepprof::SRC_FACE) as usize;
                if i >= sepprof::NSRC {
                    continue;
                }
                if score < &min_score {
                    pr.rej[i][0] += 1;
                    pr.rej_rel[i] += score / best_score.max(1e-300);
                    pr.rej_nnz[i] += c.coefs.len();
                    pr.rej_eff[i] += c.efficacy;
                } else if nch >= max_cuts {
                    pr.rej[i][2] += 1;
                } else {
                    let limit = if *score >= good { goodmaxpar } else { maxpar };
                    if acc.iter().any(|&(nd, k)| c.coefs.dot(&scored[k].2.coefs).abs() > limit * nc * nd) {
                        pr.rej[i][1] += 1;
                    } else {
                        let k = scored.iter().position(|s| std::ptr::eq(&s.2, c)).unwrap();
                        acc.push((*nc, k));
                        nch += 1;
                        pr.rej[i][3] += 1;
                        pr.chosen_eff[i] += c.efficacy;
                    }
                }
            }
        });
    }
    let mut n_par = 0usize;
    let mut chosen: Vec<(f64, Candidate)> = Vec::new();
    let mut rest: Vec<(f64, f64, Candidate)> = Vec::new();
    for (k, (score, nc, c)) in scored.into_iter().enumerate() {
        if chosen.len() >= max_cuts {
            break;
        }
        if score < min_score {
            if fill > 0 && k < half {
                rest.push((score, nc, c));
                continue;
            }
            break;
        }
        let limit = if score >= good { goodmaxpar } else { maxpar };
        let parallel = chosen.iter().any(|(nd, d)| c.coefs.dot(&d.coefs).abs() > limit * nc * nd);
        if !parallel {
            chosen.push((nc, c));
        } else {
            n_par += 1;
        }
    }
    if dbg {
        eprintln!("CUTSEL: chosen {} (parallel rejected {n_par})", chosen.len());
    }
    if chosen.len() < fill {
        for (_, nc, c) in rest {
            if chosen.len() >= fill {
                break;
            }
            let parallel = chosen.iter().any(|(nd, d)| c.coefs.dot(&d.coefs).abs() > maxpar * nc * nd);
            if !parallel {
                chosen.push((nc, c));
            }
        }
    }
    chosen.into_iter().map(|(_, c)| c).collect()
}

/// 集約した行からのカットの枠 (`ENOMOTO_T_MIP_CUTSEL_AGG_QUOTA`、試作)。tableau・HiGHS 流の経路集約・経路集約の候補を分離器ごとに
/// [`cut_score`] の順に見て、すでに採ったものとの平行度が `ENOMOTO_T_CUTSEL_MAXPAR` (0.3) 以下なら採り、分離器ごとに `q` 本まで採る。
/// 返り値は (採ったもの、残り)。physiciansched6-2 では、元の行・zerohalf の 2〜3 非零のカット (効き目 0.5 前後、LP の値はほとんど
/// 動かない) が質の最良を決め、その 50% を下回る tableau のカット (効き目 0.1〜0.3) が 1 本も採られない。HiGHS が根の下界を上げる
/// のに使っている一般係数のカット (ENOMOTO の根の LP に 12 本足すと 48984 -> 49266) と余弦 0.8〜0.9 の候補が、その中にある
fn pick_agg_quota(cands: Vec<Candidate>, q: usize, p: &MipProblem) -> (Vec<Candidate>, Vec<Candidate>) {
    let cnorm = p.cost.iter().map(|c| c * c).sum::<f64>().sqrt();
    let maxpar = tunable!("ENOMOTO_T_CUTSEL_MAXPAR", 0.3, f64);
    let fam = |c: &Candidate| -> Option<usize> {
        match c.src % sepprof::SRC_FACE {
            sepprof::SRC_PATHH => Some(0),
            sepprof::SRC_PATH => Some(1),
            sepprof::SRC_TAB => Some(2),
            _ => None,
        }
    };
    let mut order: Vec<(f64, usize)> = cands.iter().enumerate().filter(|(_, c)| fam(c).is_some()).map(|(i, c)| (cut_score(c, p, cnorm), i)).collect();
    order.sort_by(|a, b| b.0.total_cmp(&a.0));
    let mut taken = vec![false; cands.len()];
    let mut picked: Vec<(f64, usize)> = Vec::new(); // (ノルム, 番号)
    let mut cnt = [0usize; 3];
    for (_, i) in order {
        let c = &cands[i];
        let f = fam(c).unwrap();
        if cnt[f] >= q {
            continue;
        }
        let nc = c.coefs.iter().map(|(_, v)| v * v).sum::<f64>().sqrt();
        if picked.iter().any(|&(nd, k)| c.coefs.dot(&cands[k].coefs).abs() > maxpar * nc * nd) {
            continue;
        }
        picked.push((nc, i));
        taken[i] = true;
        cnt[f] += 1;
    }
    let (mut a, mut b) = (Vec::new(), Vec::new());
    for (i, c) in cands.into_iter().enumerate() {
        if taken[i] {
            a.push(c);
        } else {
            b.push(c);
        }
    }
    (a, b)
}

fn select_cuts_old(mut cands: Vec<Candidate>, max_cuts: usize) -> Vec<Candidate> {
    cands.sort_by(|a, b| b.efficacy.total_cmp(&a.efficacy));
    let mut chosen: Vec<Candidate> = Vec::new();
    let mut norms: Vec<f64> = Vec::new();
    for c in cands {
        if chosen.len() >= max_cuts {
            break;
        }
        let nc: f64 = c.coefs.iter().map(|(_, v)| v * v).sum::<f64>().sqrt();
        let mut parallel = false;
        for (d, &nd) in chosen.iter().zip(&norms) {
            // 疎な内積 (両方とも列番号の昇順)
            let (mut i, mut k, mut dot) = (0, 0, 0.0);
            while i < c.coefs.len() && k < d.coefs.len() {
                let (a, b) = (c.coefs.at(i).0, d.coefs.at(k).0);
                if a == b {
                    dot += c.coefs.at(i).1 * d.coefs.at(k).1;
                    i += 1;
                    k += 1;
                } else if a < b {
                    i += 1;
                } else {
                    k += 1;
                }
            }
            if dot.abs() > 0.99 * nc * nd {
                parallel = true;
                break;
            }
        }
        if !parallel {
            norms.push(nc);
            chosen.push(c);
        }
    }
    chosen
}

/// 根のカットの生成を並列にするスレッドの数。`ENOMOTO_MIP_SEP_THREADS_M1` (試作) ならスレッド数 − 1 (FJ のスレッドの分を空ける。
/// 生成の間は生成のスレッドと FJ のスレッドが同時に動き、4 スレッドなら 5 本が 4 CPU を取り合う)
impl<'a, L: MipLp> Solver<'a, L> {
    /// 分離に使うスレッド数の元 (`ENOMOTO_MIP_THREAD_BUDGET` では、根 (写しでない・サブ MIP でない) では FJ のスレッドの分を 1 本引く)。
    fn sep_budget_threads(&self) -> usize {
        // 試作 `ENOMOTO_MIP_OPTFACE_PARCUTS` の `k`: 勝ち残った裏のカットの写しは、写し全部の分のスレッドで分離する
        let boost = super::solver::CUT_JOB.with(|j| j.borrow().as_ref().map_or(0, |j| j.boost.load(std::sync::atomic::Ordering::Relaxed)));
        if boost > 0 && self.snap.is_some() {
            return boost;
        }
        if super::solver::thread_budget_on() && self.snap.is_none() && !self.params.submip && self.params.threads > 1 { self.params.threads - 1 } else { self.params.threads }
    }
}

/// `ENOMOTO_MIP_ROOTPAR_CUT` (analysis/rootpar_cut_20261126/。**2026-11-26 に既定にした: 値 `1`。`0`・`off` で前の形 (使わない)**。
/// 根拠: P 58 問 × 種 1〜3 × 4 スレッド × 60 秒 (PAR4=fmr の上): 1.001 [0.991, 1.011]、解けた 138 → 137 (neos5 種 2 の境目の 1 回)、食い違い 0、
/// physiciansched6-2 0.86。候補を変えない (決定的なまま速くするだけの) 直し): 根の分離の tableau 行の並列の形
/// (`gen_cuts_parallel` と同じく主が行の BTRAN と集約を行い、作業のスレッドがカットを作る形) の詰まりを減らす。値は部品の文字 (`1` なら全部):
/// - `s`: 1 行の 2 つの側 (集約行とその符号を変えた行) を別の仕事にする (行の少ない問題で最後の数行を待つ時間を減らす。nw04)
/// - `m`: 主も、待ち行列が詰まっている間と残りを待つ間に仕事を取って作る (作業のスレッドが 1 本増えるのと同じ。physiciansched6-2)
/// どちらも候補を番号の順につなぐので、候補は既定と同じ (道筋は変わらない)。1 スレッドではこの形を通らない
pub(crate) fn rootpar_cut(c: char) -> bool {
    env_def!("ENOMOTO_MIP_ROOTPAR_CUT", "1").is_some_and(|v| v == "1" || v.contains(c))
}

fn sep_threads(threads: usize) -> usize {
    if env_str!("ENOMOTO_MIP_SEP_THREADS_M1").is_some() { threads.saturating_sub(1).max(1) } else { threads.max(1) }
}

/// 試作 `ENOMOTO_MIP_LOSE6_2_TIE` (既定では使わない。`0` でも使わない。analysis/lose6_2_20261103.md): カット選択の試し (`ENOMOTO_MIP_CUTSEL_PROBE`) で、
/// 1 ラウンド目の伸びが既定の選び方と POOL で同じ (差が許容誤差以内) なら、比べ直しを「既定 6 ラウンド・POOL は予算の残りまで」ではなく、両方を同じ
/// `ENOMOTO_T_MIP_LOSE6_2_TIE_ROUNDS` (既定 2) ラウンドだけ回す形にする。physiciansched6-2 では 1 ラウンド目の伸びが両方 4.291667 で並び、
/// 比べ直しの予算を既定の 6 ラウンドが使い切って POOL が 1 ラウンドで打ち切られ、1 ラウンドの時間の揺れで既定を選んでいた
/// (POOL は 2 ラウンドで伸び 117、既定は 4.29。analysis/phys6_20261101.md の 2 節の 4)。
pub(crate) fn lose6_2_tie() -> bool {
    env_str!("ENOMOTO_MIP_LOSE6_2_TIE").is_some_and(|v| v != "0")
}

/// `ENOMOTO_MIP_CUTSEL_PROBE_FIT` (**既定で使う** (未設定は `1`)、`=0` で切る。2026-11-21 採用、analysis/biglp_20261121 7 節・docs/improvement_history.md): カットの選び方の比べ
/// (`ENOMOTO_MIP_CUTSEL_PROBE`) を時間の予算 (全体の `ENOMOTO_T_MIP_CUTSEL_PROBE_TIME_FRAC` 倍) に収める。値は部品の文字 (`1` なら全部):
/// - `p`: 根の LP の秒が予算の半分 (片側の取り分) を超えるなら比べない。比べの 1 ラウンドは分離と、カットを足した LP の解き直しで、
///   解き直しは根の LP と同じ程度までかかりうる (rail01: 根の LP 26.7 秒、0 ラウンド目のカットの LP 約 18 秒)
/// - `d`: 比べの中の LP の期限を比べの期限で切り、2 つ目の側も 1 ラウンド目の前に期限を見る (今は 1 ラウンド目は期限を見ずに回り、
///   LP の期限は 1 回の LP の上限なので、rail01 では予算 16〜30 秒に対して 27〜53 秒使い、両側とも LP が終わらず 0 ラウンドで比べていた)
/// 試作 `ENOMOTO_MIP_FC_TABSEL` (既定では使わない、analysis/bighighs_20261201 の C 型): 固定費用のネットワーク型 (`fc_relax`) の根のカット選択で、
/// 緩めた選択 (質の下限なし・平行度 0.9) を tableau 行 (Gomory) 以外の候補だけに使う。tableau 行のカットは既定の選択と同じ質の下限
/// (全候補の最良の点数の `ENOMOTO_T_CUTSEL_MIN_REL` 倍) と平行度の上限 (`ENOMOTO_T_CUTSEL_MAXPAR`) で、残りの本数の枠の中で選ぶ。
/// 緩めた選択は flow cover 系のカット (同じ y の係数が支配的で互いに平行と判定されやすい) のためのもので、tableau 行のカットには理由がない。
/// neos-873061 (1 スレッド) では緩めた選択が平均の非零 1 万の Gomory カットを毎ラウンド 12 本ほど入れ、カットの LP が重くなって
/// 根のループの後の下界が 106.86 (153 秒)、根で tableau 行を使わないと 111.97 (106 秒、HiGHS の根 112.95)
pub(crate) fn fc_tabsel() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_FC_TABSEL").is_some_and(|v| v != "0" && v != "off"))
}

/// 試作 `ENOMOTO_MIP_CUTSEL_DENS` (既定では使わない、analysis/bighighs_20261201 の C 型 §5.7): 根と木のカット選択の点数 ([`cut_score`]) に
/// 1 / (1 + K × カットの非零の数 / 問題の行の非零の数の和) を掛ける (K は 1 ラウンドの本数の上限)。「1 ラウンドのカットが全部この密さなら
/// LP の非零が何倍になるか」で割る形で、新しい閾値はない。neos-873061 (行の非零 34 万、K = 50) では平均 1 万非零の tableau 行のカットが
/// 0.40 倍、経路集約の 3780 非零が 0.65 倍、mc11 (7 非零) は 0.95 倍前後で、疎なカットどうしの順はほとんど変わらない。
/// 値 `all`: すべての問題、`fc`: 固定費用のネットワーク型 (`fc_relax`) だけ。返り値は Some(すべてか)
pub(crate) fn cutsel_dens() -> Option<bool> {
    static V: std::sync::OnceLock<Option<bool>> = std::sync::OnceLock::new();
    *V.get_or_init(|| match env_str!("ENOMOTO_MIP_CUTSEL_DENS") {
        Some("all") => Some(true),
        Some("fc") => Some(false),
        _ => None,
    })
}

/// `ENOMOTO_MIP_CUTSEL_PROBE_ALLBACK` (2026-12-18 に `s` を既定化、`=0`・`off` で前の形。analysis/sepstate_20261214 9 節): 選び方の試し (`ENOMOTO_MIP_CUTSEL_PROBE`) の後、
/// 今まで戻していた値 (選びの値・乱数・tableau の記憶・面の頂点の勘定・LP の反復) だけでなく、分離の選び方・適応の状態 [`SepState`] の全部
/// (`sl`・`sep_adapt`・`cutpar_*`・`sep_pass`・`path_offset` など) を試しの前のものに戻す。`t` を含めば統計 [`SepStats`] も全部戻す。
/// 値は `1` か `s` (SepState、既定)、`st` (両方、試作のまま)。KEEP で勝った側に戻すときは、その側の終わりの状態の全部にする。
/// thread_local に置いた分離器の状態 (段 2d で移す予定) は戻さない
pub(crate) fn probe_allback() -> (bool, bool) {
    match env_def!("ENOMOTO_MIP_CUTSEL_PROBE_ALLBACK", "s") {
        Some(v) => (true, v.contains('t')),
        None => (false, false),
    }
}

pub(crate) fn cutsel_probe_fit(c: char) -> bool {
    env_def!("ENOMOTO_MIP_CUTSEL_PROBE_FIT", "1").is_some_and(|v| v == "1" || v.contains(c))
}

thread_local! {
    /// 試作 `ENOMOTO_MIP_CUTSEL_DENS` の重みの尺度 (K / 問題の非零の数)。0 なら使わない。カット選択の間だけ置く
    static CUTSEL_DENS_SCALE: std::cell::Cell<f64> = const { std::cell::Cell::new(0.0) };
}

/// 試作 `ENOMOTO_MIP_MUSHAGG` (x0 を消す 2 本の行の集約と変数上下限の 0-1 cover) の有効性の確かめ
#[cfg(test)]
mod mushagg_tests {
    use super::*;

    struct Rng(u64);
    impl Rng {
        fn f(&mut self) -> f64 {
            self.0 ^= self.0 << 13;
            self.0 ^= self.0 >> 7;
            self.0 ^= self.0 << 17;
            (self.0 >> 11) as f64 / (1u64 << 53) as f64
        }
        fn i(&mut self, lo: i64, hi: i64) -> i64 {
            lo + (self.f() * (hi - lo + 1) as f64).floor() as i64
        }
    }

    /// 列の値の全ての組 (整数列の上下限の中) のうち、全ての行を満たすもの
    fn feasible_points(lo: &[f64], up: &[f64], rows: &[Vec<(usize, f64)>], rlo: &[f64], rup: &[f64]) -> Vec<Vec<f64>> {
        let n = lo.len();
        let mut out = Vec::new();
        let mut q: Vec<f64> = lo.to_vec();
        loop {
            if rows.iter().zip(rlo.iter().zip(rup)).all(|(r, (&l, &u))| {
                let a: f64 = r.iter().map(|&(j, c)| c * q[j]).sum();
                a >= l - 1e-9 && a <= u + 1e-9
            }) {
                out.push(q.clone());
            }
            let mut k = 0;
            while k < n {
                if q[k] < up[k] {
                    q[k] += 1.0;
                    break;
                }
                q[k] = lo[k];
                k += 1;
            }
            if k == n {
                return out;
            }
        }
    }

    /// 乱数の小さい問題: x0 (変数上下限なし) と一般整数列 w (|w| <= d z などの 2 項の行)、0-1 列 z・y、x0 を含むデータの行。
    /// データの行は乱数の LP 点 x で等号になるように右辺を決める。[`mush_agg_cuts`] (cover と、置き換えを強制した CMIR など) と
    /// [`super::super::cuts::vb_cover_cut`] (データの行 1 本ずつ) のカットが全ての整数解で成り立つことを総当たりで確かめる
    #[test]
    fn mushagg_cuts_valid() {
        let mut rng = Rng(987654321);
        let (mut ncuts, mut ncover, mut nfeas) = (0usize, 0usize, 0usize);
        for _ in 0..3000 {
            let nw = rng.i(1, 3) as usize;
            let nz = nw;
            let ny = rng.i(0, 1) as usize;
            // 列: 0 = x0, 1..=nw = w, 次の nz = z, 最後の ny = y
            let n = 1 + nw + nz + ny;
            let mut lo = vec![0.0; n];
            let mut up = vec![1.0; n];
            let mut is_int = vec![true; n];
            lo[0] = -3.0;
            up[0] = 3.0;
            for k in 1..=nw {
                lo[k] = -(rng.i(2, 3) as f64);
                up[k] = rng.i(2, 3) as f64;
            }
            if rng.f() < 0.2 {
                // 連続列にすると集約の相手にならず、cover にも入らない
                is_int[n - 1] = ny == 0;
            }
            let mut x = vec![0.0; n];
            x[0] = rng.i(-2, 1) as f64 + 0.25 + 0.5 * rng.f();
            let mut rows: Vec<Vec<(usize, f64)>> = Vec::new();
            let (mut rlo, mut rup) = (Vec::new(), Vec::new());
            for k in 1..=nw {
                let z = nw + k;
                // w <= d z + e、-w <= d' z - e' (e, e' は 0 か 1)
                let (d, e) = (up[k] - rng.i(0, 1) as f64, rng.i(0, 1) as f64 * (rng.f() < 0.3) as i64 as f64);
                rows.push(vec![(k, 1.0), (z, -d)]);
                rlo.push(f64::NEG_INFINITY);
                rup.push(e);
                let d2 = -lo[k] - rng.i(0, 1) as f64;
                rows.push(vec![(k, -1.0), (z, -d2)]);
                rlo.push(f64::NEG_INFINITY);
                rup.push(0.0);
                // LP 点: 多くは w = 0, z = 0、ときどき小数
                if rng.f() < 0.3 {
                    x[z] = 0.2 + 0.6 * rng.f();
                    x[k] = (rng.f() * 2.0 - 1.0) * d.min(d2) * x[z];
                }
            }
            if ny > 0 {
                x[n - 1] = rng.f();
            }
            let nd = rng.i(2, 4) as usize;
            for t in 0..nd {
                let mut r = vec![(0, if t % 2 == 0 { 1.0 } else { -(rng.i(1, 2) as f64) })];
                for k in 1..=nw {
                    if rng.f() < 0.7 {
                        r.push((k, [-1.0, 1.0, 2.0, -2.0][rng.i(0, 3) as usize]));
                    }
                }
                if ny > 0 && rng.f() < 0.5 {
                    r.push((n - 1, rng.i(-2, 2) as f64));
                }
                let a: f64 = r.iter().map(|&(j, c)| c * x[j]).sum();
                // `<=` か `>=` で等号 (右辺は少し動かして整数解を減らす / 増やす)
                let sh = [0.0, -0.5, 0.5, -1.0][rng.i(0, 3) as usize];
                if rng.f() < 0.5 {
                    rows.push(r);
                    rlo.push(f64::NEG_INFINITY);
                    rup.push(a);
                } else {
                    rows.push(r);
                    rlo.push(a);
                    rup.push(f64::INFINITY);
                }
                let _ = sh;
            }
            let feas = feasible_points(&lo, &up, &rows, &rlo, &rup);
            nfeas += feas.len();
            let m = rows.len();
            let p = MipProblem::from_rows(lo.clone(), up.clone(), vec![0.0; n], 0.0, 1.0, is_int.clone(), rows.clone(), rlo.clone(), rup.clone());
            let _ = m;
            let mut vb = VarBounds::from_rows(n, &is_int, &rows, &rlo, &rup);
            vb.add_int_vbs(&is_int, &lo, &up, &rows, &rlo, &rup, &[]);
            let vars = CutVars { lo: &lo, up: &up, is_int: &is_int, x: &x, vb: Some(&vb), imp: None, rc: None };
            let (groups, _, _, _) = mush_agg_cuts(&vars, &p, &x, 3);
            let mut all: Vec<RawCut> = groups.into_iter().flatten().collect();
            let n_agg = all.len();
            for (i, r) in rows.iter().enumerate() {
                if r.len() > 2 {
                    if rup[i].is_finite() {
                        all.extend(super::super::cuts::vb_cover_cut(&vars, r, rup[i]));
                    }
                    if rlo[i].is_finite() {
                        let neg: Vec<(usize, f64)> = r.iter().map(|&(j, c)| (j, -c)).collect();
                        all.extend(super::super::cuts::vb_cover_cut(&vars, &neg, -rlo[i]));
                    }
                }
            }
            ncover += all.len() - n_agg;
            for cut in &all {
                ncuts += 1;
                for q in &feas {
                    let a: f64 = cut.coefs.iter().map(|&(k, c)| c * q[k]).sum();
                    assert!(a <= cut.rhs + 1e-7 * (1.0 + cut.rhs.abs()), "integer point {q:?} cut off by {:?} <= {} (rows {rows:?} [{rlo:?}, {rup:?}], x {x:?}, lo {lo:?} up {up:?})", cut.coefs, cut.rhs);
                }
            }
        }
        eprintln!("mushagg_cuts_valid: cuts {ncuts}, single-row covers {ncover}, feasible points {nfeas}");
        assert!(ncuts > 300 && ncover > 20 && nfeas > 1000, "cuts {ncuts}, single-row covers {ncover}, feasible points {nfeas}");
    }

    /// [`super::super::cuts::vb_cover_cut`] の小さい例: x0 を消した `w1 - w2 <= -1` (|w| <= 3 z) から `z1 + z2 >= 1`
    #[test]
    fn vb_cover_small() {
        let is_int = vec![true; 4];
        let lo = vec![-3.0, -3.0, 0.0, 0.0];
        let up = vec![3.0, 3.0, 1.0, 1.0];
        let rows = vec![vec![(0, 1.0), (2, -3.0)], vec![(0, -1.0), (2, -3.0)], vec![(1, 1.0), (3, -3.0)], vec![(1, -1.0), (3, -3.0)]];
        let rlo = vec![f64::NEG_INFINITY; 4];
        let rup = vec![0.0; 4];
        let mut vb = VarBounds::default();
        vb.add_int_vbs(&is_int, &lo, &up, &rows, &rlo, &rup, &[]);
        let x = vec![0.0, 0.0, 0.0, 0.0];
        let vars = CutVars { lo: &lo, up: &up, is_int: &is_int, x: &x, vb: Some(&vb), imp: None, rc: None };
        let c = super::super::cuts::vb_cover_cut(&vars, &[(0, 1.0), (1, -1.0)], -1.0).expect("cut");
        assert_eq!(c.coefs.to_vec(), vec![(2, -1.0), (3, -1.0)]);
        assert_eq!(c.rhs, -1.0);
        // 右辺が 0 なら (w = 0 で満たせる) カットはない
        assert!(super::super::cuts::vb_cover_cut(&vars, &[(0, 1.0), (1, -1.0)], 0.0).is_none());
    }
}

/// 試作 `ENOMOTO_MIP_FRACCUT` (analysis/fraccut_20261118、既定では使わない): 根のカットのループの、非整数の部分の扱い。
/// 値の文字: `d` 診断 (毎ラウンド Δ下界・Δ非整数の列の数・Δ非整数の度合い・効いているカットの数・前の LP 解が切られたか)、
/// `o` 非整数の列の数の減りで停滞を打ち消さない、`c` 非整数の度合い Σ min(f, 1−f) が十分減ったラウンドも停滞と数えない
pub(super) fn fraccut_env() -> Option<&'static str> {
    static V: std::sync::OnceLock<Option<String>> = std::sync::OnceLock::new();
    V.get_or_init(|| std::env::var("ENOMOTO_MIP_FRACCUT").ok().filter(|v| !v.is_empty() && v != "0")).as_deref()
}

/// 試作 `ENOMOTO_MIP_CUT_STALL_FRAC` (既定では使わない、analysis/fracstall_20261122): 根のカットのループの停滞の判定で、分数の整数列の本数の代わりに
/// LP 解の整数列の、最も近い整数からの距離の総和 F = Σ min(f, 1−f) を使う。比べる相手は直前の回でなく、このループでのこれまでの最小 F
/// (F は単調でないので、揺れを進歩と見ない)。係数 (0.9 − 0.1·stall) と +2/+1・10 はそのまま。
/// - `s`: 本数の条件を F の条件 (F ≥ (0.9 − 0.1·stall)·Fmin なら停滞) に置き換える。+2 は F が最小を更新しないとき。
/// - `c`: 本数と F の両方の条件で停滞のときだけ数える (どちらかが十分減れば数えない)。+2 は本数も F も減らないとき。
pub(super) fn cut_stall_frac() -> Option<&'static str> {
    env_str!("ENOMOTO_MIP_CUT_STALL_FRAC").filter(|v| !v.is_empty() && *v != "0")
}

/// [`cut_stall_frac`] の F の条件 (試作なしなら常に真)
fn sf_stall(mode: Option<&str>, fsum: f64, fmin: f64, stall: usize) -> bool {
    match mode {
        Some(m) if m.contains('s') || m.contains('c') => fsum >= (0.9 - 0.1 * stall as f64) * fmin,
        _ => true,
    }
}

/// 非整数の度合い Σ min(f, 1−f) (f は値の小数部)
fn frac_sum(fr: &[(usize, f64)]) -> f64 {
    fr.iter().map(|&(_, v)| { let f = v - v.floor(); f.min(1.0 - f) }).sum()
}

thread_local! {
    /// 試作 `ENOMOTO_MIP_RSTLOOP` ([`rstloop_hold`]): 外側の主の直前の根のカットのループが回したラウンド数
    static RSTLOOP_PREV_ROUNDS: std::cell::Cell<usize> = const { std::cell::Cell::new(0) };
}

/// 試作 `ENOMOTO_MIP_RSTLOOP` の `n` (既定では使わない。analysis/rootcutoff_20261121 の 7 節): 再スタートの後の根のカットのループで、
/// 前の根のループが回したラウンド数に届くまでは停滞 (`ENOMOTO_T_MIP_CUT_STALL`) で止めない。新しい閾値は置かず、前の根と同じだけは回す。
/// swath1 は再スタートの後の根が 5 ラウンド (1 ラウンドの伸びが相対 1e-4 以下のラウンドが 5 回続く) で止まり 340.58 のまま、
/// 停滞の上限を 30 にすると同じ根が 25 ラウンドで 342.90 まで上がる (SCIP 342.51)
pub(super) fn rstloop_hold(round_ctr: usize) -> bool {
    env_str!("ENOMOTO_MIP_RSTLOOP").is_some_and(|v| v.contains('n')) && round_ctr < RSTLOOP_PREV_ROUNDS.with(|c| c.get())
}

/// 診断 `ENOMOTO_MIP_ROWSRC_LOG` (記録だけ、analysis/whyoff_20261130 4 節): 主の求解 (サブ MIP でない) の LP にカットの行を加えた・消した数を、
/// [`Solver::add_cut_rows`]・[`Solver::delete_lp_rows`] を呼んだ場所 (ファイル:行) ごとに数える。経過の行に合わせて [`rowsrc_print`] で出す
pub(super) fn rowsrc_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_ROWSRC_LOG").is_some_and(|v| v != "0"))
}

thread_local! {
    /// (ファイル, 行, 加えたか) → (呼んだ回, 行の数)
    static ROWSRC: std::cell::RefCell<std::collections::BTreeMap<(&'static str, u32, bool), (u64, u64)>> = const { std::cell::RefCell::new(std::collections::BTreeMap::new()) };
}

fn rowsrc_count(loc: &'static std::panic::Location<'static>, add: bool, n: usize) {
    if n == 0 {
        return;
    }
    ROWSRC.with(|m| {
        let mut m = m.borrow_mut();
        let e = m.entry((loc.file(), loc.line(), add)).or_insert((0, 0));
        e.0 += 1;
        e.1 += n as u64;
    });
}

/// [`rowsrc_on`] の数を 1 行に出す (累計。`+` は加えた、`-` は消した、`場所:回/行`)
pub(super) fn rowsrc_print(t: f64, nodes: u64, rows: usize, restarts: u32) {
    ROWSRC.with(|m| {
        let m = m.borrow();
        let mut s = String::new();
        for (&(f, l, add), &(c, n)) in m.iter() {
            let f = f.rsplit('/').next().unwrap_or(f);
            s += &format!(" {}{}:{}:{}/{}", if add { '+' } else { '-' }, f.trim_end_matches(".rs"), l, c, n);
        }
        eprintln!("ROWSRC: t {t:.2} restarts {restarts} nodes {nodes} lp_rows {rows} |{s}");
    });
}

/// 診断 (`cargo test --release tabcmp -- --ignored --nocapture`、既定では走らない): HiGHS の単体表の分離器の書き出し
/// (`ENOMOTO_TABCMP_DUMP=ファイル`、analysis/treebound_20261201/rstcmp の HiGHS のパッチの `HIGHS_DUMP_TAB`) を読み、同じ基底の行・同じ LP の解・
/// 同じ大域の境界で当方の [`generate_cuts`] + [`finish_cut`] を通し、HiGHS のカットと切り込み (違反 / ノルム) を並べる。
/// `ENOMOTO_TABCMP_VB` = `ours` (既定: 2 変数の行から [`VarBounds::from_rows`])・`highs` (HiGHS の含意の表)・`none`
#[cfg(test)]
mod tabcmp_tests {
    use super::*;

    fn eff(c: &[(usize, f64)], rhs: f64, x: &[f64]) -> f64 {
        let (mut ax, mut nn) = (0.0, 0.0);
        for &(j, a) in c {
            ax += a * x[j];
            nn += a * a;
        }
        if nn <= 0.0 { 0.0 } else { (ax - rhs) / nn.sqrt() }
    }

    #[test]
    #[ignore]
    fn tabcmp() {
        let Ok(path) = std::env::var("ENOMOTO_TABCMP_DUMP") else { return };
        let vbmode = std::env::var("ENOMOTO_TABCMP_VB").unwrap_or_else(|_| "ours".into());
        let text = std::fs::read_to_string(&path).unwrap();
        let (mut n, mut m) = (0usize, 0usize);
        let (mut x, mut glo, mut gup, mut cint) = (Vec::new(), Vec::new(), Vec::new(), Vec::new());
        let (mut act, mut rlo, mut rup, mut rint) = (Vec::new(), Vec::new(), Vec::new(), Vec::new());
        let mut rows: Vec<Vec<(usize, f64)>> = Vec::new();
        let mut hvb = VarBounds::default();
        let mut bases: Vec<(String, Vec<(usize, f64)>)> = Vec::new();
        let mut hcuts: Vec<Option<(Vec<(usize, f64)>, f64, bool)>> = Vec::new();
        let pairs = |t: &[&str]| -> Vec<(usize, f64)> { t.chunks(2).map(|c| (c[0].parse().unwrap(), c[1].parse().unwrap())).collect() };
        for line in text.lines() {
            let t: Vec<&str> = line.split_whitespace().collect();
            match t[0] {
                "TAB" => {
                    n = t[1].parse().unwrap();
                    m = t[2].parse().unwrap();
                    rows = vec![Vec::new(); m];
                    hvb.vub = vec![Vec::new(); n];
                    hvb.vlb = vec![Vec::new(); n];
                }
                "COL" => {
                    x.push(t[2].parse::<f64>().unwrap());
                    glo.push(t[3].parse::<f64>().unwrap());
                    gup.push(t[4].parse::<f64>().unwrap());
                    cint.push(t[5] == "1");
                }
                "ROW" => {
                    act.push(t[2].parse::<f64>().unwrap());
                    rlo.push(t[3].parse::<f64>().unwrap());
                    rup.push(t[4].parse::<f64>().unwrap());
                    rint.push(t[5] == "1");
                }
                "RNZ" => {
                    let i: usize = t[1].parse().unwrap();
                    rows[i] = pairs(&t[3..]);
                }
                "VB" => {
                    let j: usize = t[1].parse().unwrap();
                    let list: Vec<(usize, f64, f64)> = t[3..].chunks(3).map(|c| (c[0].parse().unwrap(), c[1].parse().unwrap(), c[2].parse().unwrap())).collect();
                    if t[2] == "1" { hvb.vub[j] = list } else { hvb.vlb[j] = list }
                }
                "B" => bases.push((format!("{} {} {}", t[1], t[2], t[3]), pairs(&t[5..]))),
                "C" => {
                    let ok = t[1] == "1";
                    hcuts.push(ok.then(|| (pairs(&t[5..]), t[3].parse::<f64>().unwrap(), t[2] == "1")));
                }
                _ => {}
            }
        }
        // 当方の行の整数性 (separation の既定と同じ: 全部の列が整数で係数も整数)
        let our_rint: Vec<bool> = rows.iter().map(|r| r.iter().all(|&(j, a)| cint[j] && (a - a.round()).abs() <= 1e-9)).collect();
        let mism = (0..m).filter(|&i| our_rint[i] != rint[i]).count();
        let (mut lo, mut up, mut is_int, mut xv) = (glo.clone(), gup.clone(), cint.clone(), x.clone());
        for i in 0..m {
            let (l, u) = if our_rint[i] { ((rlo[i] - FEASTOL).ceil(), (rup[i] + FEASTOL).floor()) } else { (rlo[i], rup[i]) };
            lo.push(l);
            up.push(u);
            is_int.push(our_rint[i]);
            xv.push(act[i]);
        }
        let mut ovb = VarBounds::from_rows(n, &cint, &rows, &rlo, &rup);
        if vbmode == "rowimpl" {
            // HiGHS の extractCliques と同じく、元の行 (LP に入ったカットの行を除く) だけから
            let m0: usize = text.lines().next().and_then(|l| l.split_whitespace().nth(3)).and_then(|v| v.parse().ok()).unwrap_or(m);
            let added = ovb.add_row_implied(&cint, &glo, &gup, &rows[..m0], &rlo[..m0], &rup[..m0]);
            println!("TABCMP rowimpl added {added}");
        }
        let vb = match vbmode.as_str() {
            "highs" => Some(&hvb),
            "none" => None,
            _ => Some(&ovb),
        };
        let cnt = |v: &VarBounds| (v.vub.iter().map(|l| l.len()).sum::<usize>(), v.vlb.iter().map(|l| l.len()).sum::<usize>());
        if std::env::var("ENOMOTO_TABCMP_VBDIFF").is_ok() {
            // HiGHS の表にあって当方の表にない変数上下限 (同じ 0-1 列・係数・定数)
            let same = |a: &(usize, f64, f64), b: &(usize, f64, f64)| a.0 == b.0 && (a.1 - b.1).abs() <= 1e-7 * (1.0 + a.1.abs()) && (a.2 - b.2).abs() <= 1e-7 * (1.0 + a.2.abs());
            let (mut only_h, mut only_o, mut shown) = (0usize, 0usize, 0usize);
            for j in 0..n {
                for (hl, ol, nm) in [(&hvb.vub[j], &ovb.vub[j], "vub"), (&hvb.vlb[j], &ovb.vlb[j], "vlb")] {
                    for h in hl.iter() {
                        if !ol.iter().any(|o| same(h, o)) {
                            only_h += 1;
                            if shown < 30 {
                                shown += 1;
                                let rs: Vec<usize> = (0..m).filter(|&i| rows[i].iter().any(|&(c, _)| c == j) && rows[i].iter().any(|&(c, _)| c == h.0)).collect();
                                println!("TABCMP VBDIFF col {j} [{}, {}] {nm} highs {:?} ours {:?} common rows {:?}", glo[j], gup[j], h, ol, rs.iter().map(|&i| (i, rows[i].clone(), rlo[i], rup[i])).collect::<Vec<_>>());
                            }
                        }
                    }
                    only_o += ol.iter().filter(|o| !hl.iter().any(|h| same(h, o))).count();
                }
            }
            println!("TABCMP VBDIFF only highs {only_h}, only ours {only_o}");
        }
        println!("TABCMP n {n} m {m} bases {} row integrality mismatches {mism} | VB ours (vub, vlb) {:?} highs {:?} | using {vbmode}", bases.len(), cnt(&ovb), cnt(&hvb));
        let vars = CutVars { lo: &lo, up: &up, is_int: &is_int, x: &xv, vb, imp: None, rc: None };
        let (mut sum_h, mut sum_o, mut n_h, mut n_o) = (0.0, 0.0, 0usize, 0usize);
        // `ENOMOTO_TABCMP_OUT=ファイル`: 当方のカット (列の空間) を `O 番号 右辺 長さ (列 係数)*` で書く (LP での比べは rstcmp/lpcmp.py)
        let mut out = std::env::var("ENOMOTO_TABCMP_OUT").ok().map(|f| std::io::BufWriter::new(std::fs::File::create(f).unwrap()));
        for (k, (tag, base)) in bases.iter().enumerate() {
            let he = hcuts[k].as_ref().map(|(c, r, _)| (eff(c, *r, &x), c.len()));
            let mut best: Option<(f64, usize)> = None;
            let mut nraw = 0;
            for raw in generate_cuts(&vars, base, 0.0, false, false) {
                nraw += 1;
                if let Some(c) = finish_cut(raw, n, &rows, &cint, &glo, &gup, &x, None) {
                    let e = eff(&c.coefs.to_vec(), c.rhs, &x);
                    if let Some(w) = out.as_mut() {
                        use std::io::Write;
                        let mut line = format!("O {k} {:.17e} {}", c.rhs, c.coefs.len());
                        for (j, a) in c.coefs.iter() {
                            line += &format!(" {j} {a:.17e}");
                        }
                        writeln!(w, "{line}").unwrap();
                    }
                    if best.is_none_or(|b| e > b.0) {
                        best = Some((e, c.coefs.len()));
                    }
                }
            }
            if let Some((e, _)) = he {
                sum_h += e;
                n_h += 1;
            }
            if let Some((e, _)) = best {
                sum_o += e;
                n_o += 1;
            }
            println!("TABCMP base {tag} len {} | highs {:?} | ours raw {nraw} best {:?}", base.len(), he, best);
        }
        println!("TABCMP total: highs {n_h} cuts (sum eff {sum_h:.3e}), ours {n_o} cuts (sum eff {sum_o:.3e})");
    }
}

/// 試作 `ENOMOTO_MIP_CUTMARG` (既定オフ): 根のカットの回りを限界の効率で止めるか
fn cutmarg_on() -> bool {
    static F: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *F.get_or_init(|| env_str!("ENOMOTO_MIP_CUTMARG").is_some_and(|v| v != "0"))
}

/// 試作 `ENOMOTO_MIP_CUTMARG` の `t`: 比べの平均を求解の始めからの手間で割る (限界値定理の形)
fn cutmarg_travel() -> bool {
    static F: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *F.get_or_init(|| env_str!("ENOMOTO_MIP_CUTMARG").is_some_and(|v| v.contains('t')))
}

/// 試作 `ENOMOTO_MIP_CUTMARG` の記録
#[derive(Default)]
struct CutMarg {
    prev: Option<(f64, f64, Option<f64>)>,
    sum: (f64, f64),
}

/// 試作 `ENOMOTO_MIP_LOCALCUT` (既定では使わない、[`Solver::local_cut_round`])
pub(super) fn localcut_on() -> bool {
    localcut_mode().is_some()
}

/// `ENOMOTO_MIP_LOCALCUT` の形: `1` (ほかの値も) はノードの分離のたびに局所の分離もする、`a` は限界の効率で比べる
/// ([`Solver::localcut_gate`])、`b` は木の行き詰まりの割合を確率にする。`0`・`off` で使わない
/// `ENOMOTO_MIP_NODESEPCAP` (2026-12-22 に利用者の判断で既定 `c`。`0`・`off` で前の形 (上限あり)。根拠は analysis/nodesepcap_20261222/README.md:
/// pg 1T 種 1〜3 で 91/217/112 → 91/83/59 秒、上限に当たらない問題は道筋が同じ (check_default・timtab1 1T)、HiGHS 1.16.1 に上限がない。
/// 腕 `u` (上限なし + 加えないラウンドでも年齢の片づけ)・`a` (上限あり + 上限で抜けるときも年齢の片づけ) は 2026-12-23 にコードを消した
/// (analysis/cleanup_20261223)。analysis/nodesep_20261222): ノードの分離の LP の行数の上限 ([`Solver::node_max_rows`]、
/// 元の行 + max(2 × 元の行, 500)) の扱い。上限に当たると分離の前に抜け、その先の年齢の片づけにも届かない (pg は 306 回すべて)。
/// HiGHS 1.16.1 のノードの分離にはこの上限がなく、LP の大きさは年齢で外すことで保つ。文字:
/// - `c` (既定): 上限を置かないだけ。上限に当たらない問題の道筋は変わらない
///   (上限まで 20 本を切るほど近づいた問題では、1 ラウンドの本数の上限 `min(残り, 20)` が変わる分だけ違いうる)
/// - `t`: 診断。木の LP の行数の推移と分離・LP の手間を求解の終わりに 1 行出す (上限の扱いは変えない。既定 `c` に診断を足すなら `ct`、
///   `t` だけなら上限ありの前の形に診断を足したもの)
/// どれかの文字があれば、上限で抜けたラウンドは `sep rounds` などのラウンドの数えに入れない
pub(super) fn nodesepcap(c: char) -> bool {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    let v = V.get_or_init(|| match env_str!("ENOMOTO_MIP_NODESEPCAP") {
        None => "c".to_string(),
        Some(v) if v == "0" || v == "off" => String::new(),
        Some(v) => v.to_string(),
    });
    if c == '*' { !v.is_empty() } else { v.contains(c) }
}

pub(super) fn localcut_mode() -> Option<char> {
    match env_str!("ENOMOTO_MIP_LOCALCUT") {
        None => None,
        Some(v) if v == "0" || v == "off" => None,
        Some(v) if v.contains('a') => Some('a'),
        Some(v) if v.contains('b') => Some('b'),
        Some(_) => Some('1'),
    }
}

/// 試作 `ENOMOTO_MIP_LEARN2` の `t` の診断: 文字 a・b (2j が x_j = 1、2j+1 が x_j = 0) が 1 本の行だけで両立しないか
/// (どちらも真にすると、ほかの列を下限側に置いた最小の活動でも行を破る)
pub(super) fn g0_adjacent(p: &super::problem::MipProblem, dom: &super::domain::Domain, a: u32, b: u32) -> bool {
    let (ja, jb) = ((a / 2) as usize, (b / 2) as usize);
    for (i, r) in p.rows.iter().enumerate() {
        let (Some(ca), Some(cb)) = (r.iter().find(|t| t.0 == ja).map(|t| t.1), r.iter().find(|t| t.0 == jb).map(|t| t.1)) else { continue };
        for (sign, bnd) in [(1.0, p.row_up[i]), (-1.0, -p.row_lo[i])] {
            if !bnd.is_finite() {
                continue;
            }
            let mut minact = 0.0;
            for &(j, a0) in r {
                let c = sign * a0;
                minact += if c > 0.0 { c * dom.global_lo[j] } else { c * dom.global_up[j] };
            }
            let inc = |l: u32, c: f64| {
                let c = sign * c;
                let j = (l / 2) as usize;
                let to = if l & 1 == 0 { 1.0 } else { 0.0 };
                let from = if c > 0.0 { dom.global_lo[j] } else { dom.global_up[j] };
                c * (to - from)
            };
            if minact + inc(a, ca) + inc(b, cb) > bnd + 1e-9 * (1.0 + bnd.abs()) {
                return true;
            }
        }
    }
    false
}

/// 集約した行 (`Σ a_k x_k = 0`) に残す項。小さい項 ([`base_term_keep`] が偽) は、落としてもカットに効かないとき ([`keep_tiny_terms`]) だけ落とす。
/// 行の余裕 (k >= n) は 0 でなければ残す
fn base_terms(touched: &[usize], agg: &[f64], n: usize, wmin: f64, vars: &super::cuts::CutVars, mags: impl FnOnce(&mut ColMag)) -> Vec<(usize, f64)> {
    let thr = 1e-9 * base_amax(touched, agg, vars).max(1.0);
    let mut base = Vec::with_capacity(touched.len());
    let mut tiny = Vec::new();
    for &k in touched {
        let a = agg[k];
        if base_term_keep(a, k, n, vars, thr) || k >= n && a != 0.0 {
            base.push((k, a));
        } else if a.abs() > 1e-300 {
            tiny.push((k, a));
        }
    }
    if super::cuts::small_term_relax(1) {
        keep_tiny(&mut base, &mut tiny, n, wmin, vars, mags);
    }
    base
}

/// tableau の行の重み `w` が、LP に足したカットの行 (元の行 `m0` 本の後ろ) を大きく使っていて、カットの右辺の丸めが整数の丸めに効きうるか。
/// カットの右辺の丸めは、残す係数の 1e-7 倍以下なら緩めない ([`super::cuts::sum_noise`]) ので、最大係数 1 のカットの右辺は 1e-7 ほど厳しすぎることがある。
/// `Σ |w_i| 1e-7` が `ENOMOTO_T_MIP_TAB_CUT_AMP` (既定 1e-3、0 で確かめない) を超える行からはカットを作らない。
/// fuzz_switch の種 76486 (analysis/widecoef_20261224 の 73 節): 右辺が 1.5e-9 厳しいカットを 1.1e8 倍で使い、0-1 列の下限を 1 に上げていた
fn cut_rows_amplified(w: &[f64], keep: f64, m0: usize) -> bool {
    let lim = tunable!("ENOMOTO_T_MIP_TAB_CUT_AMP", 1e-3, f64);
    lim > 0.0 && w.iter().skip(m0).map(|v| v.abs()).filter(|&v| v > keep).sum::<f64>() * 1e-7 > lim
}

/// tableau の行の [`keep_tiny`]
/// tableau 行の集約 `Σ_i w_i (a_i x − r_i)` を、重みの比が大きすぎて (`wmax / 最小の重み > 1e6`、`tab_budget` なら重みが 1 本以下も) 使わないか。
/// 集約の後の判定 (`ok`) と同じ値を、集約の前に重み `w[..mr]` だけから出す (重みは `wmin_keep` を超えるものだけ数える)
fn tab_weight_reject(w: &[f64], mr: usize, wmax: f64, wmin_keep: f64, tab_budget: bool) -> bool {
    let (mut wnz_min, mut cnt) = (f64::INFINITY, 0usize);
    for &wi in &w[..mr] {
        if wi.abs() > wmin_keep {
            wnz_min = wnz_min.min(wi.abs());
            cnt += 1;
        }
    }
    wmax / wnz_min > 1e6 || (tab_budget && cnt <= 1)
}

fn keep_tiny_terms(base: &mut Vec<(usize, f64)>, tiny: &mut Vec<(usize, f64)>, n: usize, vars: &super::cuts::CutVars, mags: impl FnOnce(&mut ColMag)) {
    if super::cuts::small_term_relax(2) {
        keep_tiny(base, tiny, n, f64::INFINITY, vars, mags);
    }
}

/// 落とそうとしている小さい項 `tiny` のうち、落とすとカットが有効でなくなりうるものを `base` に戻す。戻した項は、カットの仕上げが境界で右辺を
/// 緩めて吸収する。集約した行は符号を反転して両向きに使うので、ここで右辺に移すより残す方が簡単で、カットも弱くならない。
/// カットのずれは落とす項の値の和 / δ で、δ は残す係数から選ぶ (1e-6 より大きいもの) ので、値の和が残す係数の最小の 1e-9 倍以下なら効かない。
/// 打ち消しの丸めの誤差 (打ち消す前の大きさの [`super::cuts::NOISE_REL`] 倍以下) の項は係数 0 とみなして落とす。打ち消す前の大きさは、
/// 効きうる項があるときだけ `mags` で計る
/// 「残す係数」には行の余裕と 1e-6 以下の係数も入れる ([`super::cuts::small_term_all`])。整数列の係数がカットの中で打ち消し合うと小さい係数だけが
/// 残り、仕上げが最大係数を 1 に広げるので、大きい係数だけと比べて落とした項が効いてしまう。`wmin` は、この後で足す行の余裕の |係数| の最小
fn keep_tiny(base: &mut Vec<(usize, f64)>, tiny: &mut Vec<(usize, f64)>, n: usize, wmin: f64, vars: &super::cuts::CutVars, mags: impl FnOnce(&mut ColMag)) {
    if tiny.is_empty() {
        return;
    }
    let all = super::cuts::small_term_all();
    let keep = |k: usize, a: f64| vars.lo[k] != vars.up[k] && if all { a != 0.0 } else { k < n && a.abs() > 1e-6 };
    let amin = base.iter().filter(|&&(k, a)| keep(k, a)).fold(if all { wmin } else { f64::INFINITY }, |m, &(_, a)| m.min(a.abs()));
    if amin == f64::INFINITY {
        return;
    }
    let cap = 1e-9 * amin / tiny.len() as f64;
    tiny.retain(|&(k, a)| !(a.abs() * vars.lo[k].abs().max(vars.up[k].abs()) <= cap));
    if tiny.is_empty() {
        return;
    }
    let mut mag = COL_MAG.with(|c| std::mem::take(&mut *c.borrow_mut()));
    mag.start(tiny);
    mags(&mut mag);
    base.extend(tiny.iter().filter(|&&(k, a)| a.abs() > super::cuts::NOISE_REL * mag.mag[mag.pos[k] as usize - 1]));
    mag.end(tiny);
    COL_MAG.with(|c| *c.borrow_mut() = mag);
}

/// 列 → 打ち消す前の大きさ `Σ |w_i a_ij|` (求める列だけを 0 で入れておく)。行の全部の項で引くので、ハッシュの表でなく列の番号で引く配列にして使い回す
/// (SipHash の表では air05 1T の時間の 10%。analysis/waste2_20261226 の 7 節)
#[derive(Default)]
struct ColMag {
    /// 列 → `mag` の中の位置 + 1 (求めない列は 0)。使い終わったら [`Self::end`] で 0 に戻す
    pos: Vec<u32>,
    mag: Vec<f64>,
}

thread_local! {
    static COL_MAG: std::cell::RefCell<ColMag> = std::cell::RefCell::default();
}

impl ColMag {
    /// `tiny` の列を求める列にする
    fn start(&mut self, tiny: &[(usize, f64)]) {
        self.mag.clear();
        for &(k, _) in tiny {
            if k >= self.pos.len() {
                self.pos.resize(k + 1, 0);
            }
            self.mag.push(0.0);
            self.pos[k] = self.mag.len() as u32;
        }
    }

    fn end(&mut self, tiny: &[(usize, f64)]) {
        for &(k, _) in tiny {
            self.pos[k] = 0;
        }
    }
}

fn add_col_mag(mag: &mut ColMag, w: f64, row: &[(usize, f64)]) {
    for &(j, a) in row {
        if let Some(&q) = mag.pos.get(j).filter(|&&q| q > 0) {
            mag.mag[q as usize - 1] += (w * a).abs();
        }
    }
}

/// tableau の行の [`ColMag`]
fn tab_col_mag(mag: &mut ColMag, w: &[f64], wmin: f64, lp_rows: &[Vec<(usize, f64)>]) {
    for (&wi, r) in w.iter().zip(lp_rows).filter(|(wi, _)| wi.abs() > wmin) {
        add_col_mag(mag, wi, r);
    }
}

/// [`base_term_keep`] の閾値に使う最大の |係数|。固定された列 (lo = up) は数えない: 固定の列は定数として右辺に入り、カットの大きさ (δ) を
/// 決めないので、その係数が大きいと閾値だけが大きくなり、カットの係数に比べて小さくない項を右辺を緩めずに落とす。lp_fuzz_wide mip 種 2864:
/// 0 に固定した列の係数 9.0e13 で閾値が 9.0e4 になり、値が数百の項を落として、δ = 1.05e8 のカットが最適解を 8.5e-6 切った
/// (analysis/widecoef_20261224 28 節)。`ENOMOTO_T_PATH_BASE_AMAX_FREE=0` で従来どおり固定の列も数える
fn base_amax(touched: &[usize], agg: &[f64], vars: &super::cuts::CutVars) -> f64 {
    let free = tunable!("ENOMOTO_T_PATH_BASE_AMAX_FREE", 1usize, usize) != 0;
    touched.iter().filter(|&&k| !free || vars.lo[k] != vars.up[k]).fold(0.0f64, |mx, &k| mx.max(agg[k].abs()))
}

/// 集約した基底の行 (`Σ a_k x_k - Σ w_i s_i = 0`、右辺 0 のまま CMIR などに渡す) に項 `a x_k` を残すか (HIGHSFIX、analysis/highsfix_20261211)。
/// 係数が `thr` (= 1e-9 × 最大の |係数|) を越えれば残す。越えなくても、列の取りうる値で項 `|a| max(|lo|, |up|)` が `thr` を越えるなら残す
/// (落とすと右辺を緩めずに基底が |a x| だけずれ、MIR の丸めで有効でないカットになる。HiGHS #3507 と同じ形)。残した小さい係数は
/// `finish_cut` が境界で右辺を緩めて吸収する。fuzz_smallcoef 種 218: 係数 -7496 の行の -1.1e-7 x6 (x6 の幅 1e9、項は 115) を落とし、
/// 最適解 (-59) を切って -58 を返した。行の緩み (k >= n) は呼び手が扱う。`ENOMOTO_T_PATH_BASE_TERM_RANGE=0` で従来どおり係数だけで落とす
fn base_term_keep(a: f64, k: usize, n: usize, vars: &super::cuts::CutVars, thr: f64) -> bool {
    if a.abs() > thr {
        return true;
    }
    if a == 0.0 || k >= n || tunable!("ENOMOTO_T_PATH_BASE_TERM_RANGE", 1usize, usize) == 0 {
        return false;
    }
    let m = vars.lo[k].abs().max(vars.up[k].abs());
    !(a.abs() * m <= thr)
}

#[cfg(test)]
mod base_amax_tests {
    use super::{base_amax, base_term_keep};

    /// 0 に固定した列の大きい係数は閾値を上げない: カットの係数 (1e8) に比べて小さくない項 (48 x、x <= 7) を落とさない
    #[test]
    fn fixed_column_does_not_raise_the_drop_threshold() {
        let (lo, up, x) = ([0.0; 3], [0.0, 10.0, 7.0], [0.0; 3]);
        let is_int = [true; 3];
        let vars = super::super::cuts::CutVars { lo: &lo, up: &up, is_int: &is_int, x: &x, vb: None, imp: None, rc: None };
        let agg = [9.0e13, 1.0e8, 48.0];
        let amax = base_amax(&[0, 1, 2], &agg, &vars);
        assert_eq!(amax, 1.0e8);
        assert!(base_term_keep(agg[2], 2, 3, &vars, 1e-9 * amax));
        assert!(!base_term_keep(agg[2], 2, 3, &vars, 1e-9 * agg[0]));
    }

    fn vars_of<'a>(lo: &'a [f64], up: &'a [f64], is_int: &'a [bool], x: &'a [f64]) -> super::super::cuts::CutVars<'a> {
        super::super::cuts::CutVars { lo, up, is_int, x, vb: None, imp: None, rc: None }
    }

    /// 固定でない列の係数 1e7 が閾値を 1e-2 に上げても、係数 1 の列が δ になりうる行では値 5e-3 の項を落とさない。値がほぼ 0 の項は落とす
    #[test]
    fn base_keeps_terms_that_matter_for_the_smallest_coefficient() {
        let (lo, up, x, is_int) = ([0.0; 4], [1.0, 10.0, 5.0, 1.0], [0.0; 4], [true; 4]);
        let vars = vars_of(&lo, &up, &is_int, &x);
        let b = super::base_terms(&[0, 1, 2, 3], &[1.0e7, 1.0, 1.0e-3, 1.0e-13], 4, f64::INFINITY, &vars, |_| {});
        assert_eq!(b, vec![(0, 1.0e7), (1, 1.0), (2, 1.0e-3)]);
    }

    /// tableau: 上限 1e9 の列の係数 1e-11 (値 1e-2) は残す。境界が無限の列は、打ち消しの丸めの誤差なら落とし、それより大きければ残す
    #[test]
    fn tableau_keeps_small_terms_of_wide_columns() {
        let (lo, up, x, is_int) = ([0.0; 5], [1.0, 1.0e9, 1.0, f64::INFINITY, f64::INFINITY], [0.0; 5], [false; 5]);
        let vars = vars_of(&lo, &up, &is_int, &x);
        let mut base = vec![(0, 1.0)];
        let mut tiny = vec![(1, 1.0e-11), (2, 1.0e-12), (3, 1.0e-14), (4, 1.0e-12)];
        super::keep_tiny(&mut base, &mut tiny, 5, f64::INFINITY, &vars, |g| g.mag.iter_mut().for_each(|m| *m = 1.0));
        assert_eq!(base, vec![(0, 1.0), (1, 1.0e-11), (4, 1.0e-12)]);
    }

    /// 仕上げ: 1e8 x1 - (1e8 - 0.05) x1 = 0.05 x1 (x1 >= -1000) は打ち消しの残りとみなして消すが、その最小値 -50 の分だけ右辺を緩める
    #[test]
    fn cancelled_residue_relaxes_the_rhs() {
        let (lo, up, x) = ([0.0, -1000.0], [10.0, 0.0], [9.0, 0.0]);
        let raw = super::RawCut { coefs: vec![(0, 1.0), (1, 1.0e8), (1, -(1.0e8 - 0.05))], rhs: 5.0, kind: 0 };
        for y in [[5.0, 0.0], [10.0, -100.0], [10.0, -1000.0]] {
            if let Some(c) = super::finish_cut_impl(super::RawCut { coefs: raw.coefs.clone(), rhs: raw.rhs, kind: 0 }, 2, &[], &[true, false], &lo, &up, &x, None) {
                let a = c.coefs.iter().map(|(j, v)| v * y[j]).sum::<f64>();
                assert!(a <= c.rhs + 1e-6, "{y:?}: {a} > {}", c.rhs);
            }
        }
    }
}

#[cfg(test)]
mod cutprog_tests {
    use super::cutprog_n;

    /// 目的関数の定数項を足しても止める所が変わらず、上がらない手間が続いたとき・手間の半分・実時間の守りで止まる
    #[test]
    fn stops_after_as_much_work_without_a_rise() {
        let t = [100.0, 110.0, 120.0, 130.0, 135.0];
        for shift in [0.0, -3.79e6] {
            let z = |a: [f64; 5]| a.map(|v| v + shift);
            // 最後の上がりは 20 秒の所: 40 秒まで続ける
            let h = z([0.0, 5.0, 6.0, 6.0, 6.0]);
            assert_eq!(cutprog_n(&h, &t, 135.0, 150.0, 60.0, 35.0, 300.0), "");
            assert_eq!(cutprog_n(&h, &t, 140.0, 150.0, 60.0, 40.0, 300.0), "prog_even");
            // 上がり続けていれば手間の半分まで
            let h = z([0.0, 5.0, 6.0, 7.0, 8.0]);
            assert_eq!(cutprog_n(&h, &t, 135.0, 150.0, 60.0, 35.0, 300.0), "");
            assert_eq!(cutprog_n(&h, &t, 135.0, 30.0, 60.0, 35.0, 300.0), "prog_half");
            // 次のラウンド (手間 5 秒、実時間は手間の 2 倍で 10 秒) で制限の 9 割を越えるなら止める
            assert_eq!(cutprog_n(&h, &t, 135.0, 150.0, 259.0, 70.0, 300.0), "");
            assert_eq!(cutprog_n(&h, &t, 135.0, 150.0, 261.0, 70.0, 300.0), "prog_wall");
        }
        // 一度も上がらなければ続けない
        assert_eq!(cutprog_n(&[1.0, 1.0], &[100.0, 110.0], 110.0, 150.0, 60.0, 10.0, 300.0), "prog_even");
    }
}

/// 診断 `ENOMOTO_MIP_PATHCMP` (既定では何もしない、analysis/cutcount_20261230/path): 同じ LP の点・行・境界を HiGHS の `HighsPathSeparator`
/// (手元で直した版を `ENOMOTO_MIP_PATHCMP_CMD` で呼ぶ) にも渡し、両者のカットと、条件を 1 つずつ変えた当方の経路の集約
/// ([`Solver::path_aggregation_highs`]) のカットを `ENOMOTO_MIP_PATHCMP_DIR` に書く。`a` = 根の LP の直後 (最初の分離)、`b` = 根のカットの
/// ループの終わり。候補は捨てるが手間の時計は進むので、`a` を書いた後の道筋は普段と変わる (`a` と `b` は別の回で取る)
mod pathcmp {
    use super::*;
    use std::cell::{Cell, RefCell};
    use std::fmt::Write as _;
    pub(super) struct St {
        /// カットの出た段: (段の行の数, 集約行, 候補の範囲)
        pub rec: Vec<(usize, Vec<(usize, f64)>, usize, usize)>,
        pub steps: usize,
    }
    thread_local! {
        pub(super) static REC: RefCell<Option<St>> = const { RefCell::new(None) };
        static ARMED: Cell<bool> = const { Cell::new(false) };
        pub(super) static OUT: RefCell<Option<(String, String)>> = const { RefCell::new(None) };
        /// 腕 128〜130: 埋める前の行の境界 (行の型を決めるのに使う)
        pub(super) static RAWBD: Cell<Option<Vec<(f64, f64)>>> = const { Cell::new(None) };
    }
    static SEQ: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);
    fn mode() -> Option<&'static str> {
        env_str!("ENOMOTO_MIP_PATHCMP").filter(|v| *v != "0")
    }
    pub(super) fn at_end() -> bool {
        mode() == Some("b")
    }
    pub(super) fn arm() {
        ARMED.with(|c| c.set(true));
    }
    pub(super) fn due(light: bool, submip: bool, snap: bool, no_cuts: bool) -> bool {
        if mode().is_none() || light || submip || snap {
            return false;
        }
        ARMED.with(|c| c.replace(false)) || (mode() == Some("a") && no_cuts)
    }
    #[inline]
    pub(super) fn note(success: bool, len: usize, base: &[(usize, f64)], a: usize, b: usize) {
        if mode().is_none() {
            return;
        }
        REC.with(|r| {
            if let Some(r) = r.borrow_mut().as_mut() {
                r.steps += 1;
                if success {
                    r.rec.push((len, base.to_vec(), a, b));
                }
            }
        });
    }
    pub(super) fn next_stem() -> String {
        let k = SEQ.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
        format!("{}/{}{k}", env_str!("ENOMOTO_MIP_PATHCMP_DIR").unwrap_or("."), mode().unwrap_or(""))
    }
    pub(super) fn cut_line(o: &mut String, arm: usize, seed: usize, tag: usize, step: usize, base: &[(usize, f64)], c: &Candidate) {
        let _ = write!(o, "K {arm} {seed} {tag} {step} {}", base.len());
        base.iter().for_each(|&(k, a)| {
            let _ = write!(o, " {k} {a}");
        });
        let _ = write!(o, " {} {}", c.rhs, c.coefs.len());
        c.coefs.iter().for_each(|(k, a)| {
            let _ = write!(o, " {k} {a}");
        });
        o.push('\n');
    }
    /// 分離の終わり: その点の候補の全部 (腕 99、番号の欄は出どころ) を足してファイルにする
    pub(super) fn finish(cands: &[Candidate]) {
        if mode().is_none() {
            return;
        }
        if let Some((stem, mut o)) = OUT.with(|c| c.borrow_mut().take()) {
            for c in cands {
                cut_line(&mut o, 99, 0, c.src as usize, 0, &[], c);
            }
            let _ = std::fs::write(format!("{stem}.ours"), o);
        }
    }
}

impl<L: MipLp> Solver<'_, L> {
    /// 診断 [`pathcmp`] の本体
    fn pathcmp_run(&mut self, vars: &CutVars, lp_rows: &[Vec<(usize, f64)>], glo: &[f64], gup: &[f64], x: &[f64]) {
        use std::fmt::Write as _;
        let (p, n) = (self.p, self.p.n);
        let empty = VarBounds { vub: vec![Vec::new(); n], vlb: vec![Vec::new(); n], ..Default::default() };
        let vb0 = vars.vb.unwrap_or(&empty);
        let stem = pathcmp::next_stem();
        let mut d = String::new();
        let _ = writeln!(d, "N {n} {} {} {} {} {}", lp_rows.len(), p.m, self.lp.objective(), p.offset, p.sense_sign);
        for j in 0..n {
            let _ = writeln!(d, "C {} {} {} {} {}", vars.lo[j], vars.up[j], if p.is_int[j] { 1 } else if vars.is_int[j] { 2 } else { 0 }, x[j], p.cost[j]);
        }
        for (i, r) in lp_rows.iter().enumerate() {
            let (l, u) = self.lp.row_bounds(i);
            let _ = write!(d, "R {l} {u} {} {}", vars.x[n + i], r.len());
            r.iter().for_each(|&(j, a)| {
                let _ = write!(d, " {j} {a}");
            });
            d.push('\n');
        }
        for (ub, vs) in [(1, &vb0.vub), (0, &vb0.vlb)] {
            for (c, v) in vs.iter().enumerate() {
                v.iter().for_each(|&(y, a, b)| {
                    let _ = writeln!(d, "V {ub} {c} {y} {a} {b}");
                });
            }
        }
        let (fin, fout) = (format!("{stem}.lp"), format!("{stem}.highs"));
        let _ = std::fs::write(&fin, d);
        if let Some(cmd) = env_str!("ENOMOTO_MIP_PATHCMP_CMD") {
            let st = std::process::Command::new("sh").arg("-c").arg(cmd).env("HIGHS_PATHCMP_IN", &fin).env("HIGHS_PATHCMP_OUT", &fout).status();
            eprintln!("PATHCMP {stem}: rows {} cols {n} highs {st:?}", lp_rows.len());
        }
        // HiGHS の最良の可変上下界 (腕 1) と、カットの出た集約行 (腕 1・種 0)
        let mut vbh = vb0.clone();
        let mut nvb = 0;
        let mut hb: Vec<Vec<(usize, f64)>> = Vec::new();
        let mut hiv: Vec<(bool, usize, (usize, f64, f64))> = Vec::new();
        for l in std::fs::read_to_string(&fout).unwrap_or_default().lines() {
            let w: Vec<&str> = l.split(' ').collect();
            if w[0] == "VB" && w[1] == "1" {
                let (c, t) = (w[3].parse::<usize>().unwrap(), (w[4].parse::<usize>().unwrap(), w[5].parse::<f64>().unwrap(), w[6].parse::<f64>().unwrap()));
                if vars.is_int[c] {
                    // 整数列のものは腕 118 だけが使う
                    if p.is_int[t.0] {
                        hiv.push((w[2] == "1", c, t));
                    }
                    continue;
                }
                let v = if w[2] == "1" { &mut vbh.vub[c] } else { &mut vbh.vlb[c] };
                if !v.iter().any(|o| o.0 == t.0 && (o.1 - t.1).abs() < 1e-9 && (o.2 - t.2).abs() < 1e-9) {
                    v.push(t);
                    nvb += 1;
                }
            } else if w[0] == "K" && w[1] == "1" && w[2] == "0" && w[3] == "0" {
                let k: usize = w[5].parse().unwrap();
                hb.push((0..k).map(|q| (w[6 + 2 * q].parse().unwrap(), w[7 + 2 * q].parse().unwrap())).collect());
            }
        }
        let mut vbr = vb0.clone();
        let nr = vbr.add_row_implied(&p.is_int, &glo[..n], &gup[..n], &p.rows, &p.row_lo, &p.row_up);
        let mut vbi = vbr.clone();
        let mut ni = 0;
        for &(y, v, k, upper, b) in &p.implied_bounds {
            let (y, k) = (y as usize, k as usize);
            if k >= n || y >= n || p.is_int[k] || !p.is_int[y] || glo[y] != 0.0 || gup[y] != 1.0 {
                continue;
            }
            let bound = if upper { gup[k] } else { glo[k] };
            if !bound.is_finite() || (upper && b >= bound - 1e-9) || (!upper && b <= bound + 1e-9) {
                continue;
            }
            let (a, e) = if v { (b - bound, bound) } else { (bound - b, b) };
            if upper { vbi.vub[k].push((y, a, e)) } else { vbi.vlb[k].push((y, a, e)) }
            ni += 1;
        }
        let mut o = String::new();
        let _ = writeln!(o, "I extra vb: highs {nvb} rowimpl {nr} probe {ni}");
        let (rng, light) = (self.rng, PATHDIAG_LIGHT.with(|c| c.replace(true)));
        // 腕: (番号, 締まった行だけか, 可変上下界, 同じカットなら伸ばし続けるか)
        // 118: HiGHS の可変上下界の全部 (一般の整数列も)、119: 当方だけで作れるものの全部 (117 + 一般の整数列)。どちらも整数列の置き換えは HiGHS と同じ条件 (`intvub_mode` = 1)
        let mut vbhi = vbh.clone();
        (vbhi.ivub, vbhi.ivlb) = (vec![Vec::new(); n], vec![Vec::new(); n]);
        for &(ub, c, t) in &hiv {
            if ub { vbhi.ivub[c].push(t) } else { vbhi.ivlb[c].push(t) }
        }
        let mut vbii = vbi.clone();
        vbii.add_int_vbs(&vars.is_int[..n], &glo[..n], &gup[..n], &p.rows, &p.row_lo, &p.row_up, &p.implied_bounds);
        // LP の点が破っている可変上下界を「VT 出どころ 上側か x の列 y の列 係数 定数 違反」で書く (path/vbviol.py が数える)。出どころ: 1 = 行、2 = 探りの含意、3 = 一般の整数列
        for (ub, l, rl, rl0) in [(1, &vbii.vub, Some(&vbr.vub), Some(&vb0.vub)), (0, &vbii.vlb, Some(&vbr.vlb), Some(&vb0.vlb)), (1, &vbii.ivub, None, None), (0, &vbii.ivlb, None, None)] {
            for (c, q) in l.iter().enumerate() {
                for t in q {
                    let v = (x[c] - t.1 * x[t.0] - t.2) * if ub == 1 { 1.0 } else { -1.0 };
                    if v > 1e-6 {
                        let src = match (rl, rl0) {
                            (Some(r), Some(r0)) => if r0[c].contains(t) { 0 } else if r[c].contains(t) { 1 } else { 2 },
                            _ => 3,
                        };
                        let _ = writeln!(o, "VT {src} {ub} {c} {} {} {} {v}", t.0, t.1, t.2);
                    }
                }
            }
        }
        let nii = vbii.ivub.iter().chain(&vbii.ivlb).map(|v| v.len()).sum::<usize>();
        let _ = writeln!(o, "I int vb: highs {} own {nii}", hiv.len());
        // 126 = 118、127 = 125 で、余裕が同じ変数上下限の選びを HiGHS の `getBestVub`・`getBestVlb` に合わせたもの: 最小値 (下限なら最大値) が
        // 締まっている方、それも同じなら 0-1 列の被約費用 ÷ 係数の大きい方 (下限なら小さい方)。当方は同点なら表の先頭を採るので、表を並べ替える
        let rc = self.lp.reduced_costs();
        let tie = |vb: &VarBounds| {
            let mut v = vb.clone();
            let key = |t: &(usize, f64, f64), up: bool| {
                let (m, r) = (if up { t.2.min(t.1 + t.2) } else { -t.2.max(t.1 + t.2) }, rc.get(t.0).copied().unwrap_or(0.0) / t.1);
                (m, if up { -r } else { r })
            };
            for (l, up) in [(&mut v.vub, true), (&mut v.vlb, false), (&mut v.ivub, true), (&mut v.ivlb, false)] {
                for q in l.iter_mut() {
                    q.sort_by(|a, b| {
                        let (a, b) = (key(a, up), key(b, up));
                        a.0.total_cmp(&b.0).then(a.1.total_cmp(&b.1))
                    });
                }
            }
            v
        };
        let (vbt, vbit) = (tie(&vbhi), tie(&vbii));
        // 131・132: 127 の表から、同じ (x, y) の組で y = 0 と 1 の両端とも他より緩いか同じもの (支配されるもの) を除き、131 は LP の点によらない比べ
        // (最小値の締まり) だけで並べ、132 はそれに被約費用 ÷ 係数も使う (前処理で並べるだけで足りるかの数え)
        let mut ndom = [0usize; 4];
        let mut prune = |vb: &VarBounds| {
            let mut v = vb.clone();
            for (k, (l, up)) in [(&mut v.vub, true), (&mut v.vlb, false), (&mut v.ivub, true), (&mut v.ivlb, false)].into_iter().enumerate() {
                let g = if up { 1.0 } else { -1.0 };
                for q in l.iter_mut() {
                    let mut keep: Vec<(usize, f64, f64)> = Vec::with_capacity(q.len());
                    // 相手が 0-1 列でないもの (両端が 0 と 1 でない) は除かない
                    let dom = |o: &(usize, f64, f64), t: &(usize, f64, f64)| o.0 == t.0 && glo[t.0] == 0.0 && gup[t.0] == 1.0 && g * o.2 <= g * t.2 + 1e-9 && g * (o.1 + o.2) <= g * (t.1 + t.2) + 1e-9;
                    for t in q.iter() {
                        if keep.iter().any(|o| dom(o, t)) {
                            continue;
                        }
                        keep.retain(|o| !dom(t, o));
                        keep.push(*t);
                    }
                    ndom[k / 2 * 2] += q.len();
                    ndom[k / 2 * 2 + 1] += q.len() - keep.len();
                    keep.sort_by(|a, b| {
                        let m = |t: &(usize, f64, f64)| if up { t.2.min(t.1 + t.2) } else { -t.2.max(t.1 + t.2) };
                        m(a).total_cmp(&m(b))
                    });
                    *q = keep;
                }
            }
            v
        };
        let vbs = prune(&vbii);
        let vbst = tie(&vbs);
        let _ = writeln!(o, "I vb dominated: cont {} of {} int {} of {}", ndom[1], ndom[0], ndom[3], ndom[2]);
        let mut arms: Vec<(usize, bool, &VarBounds, bool)> = vec![(131, false, &vbs, true), (132, false, &vbst, true), (128, false, vb0, false), (129, false, vb0, false), (130, false, &vbit, true), (126, false, &vbt, false), (127, false, &vbit, true), (118, false, &vbhi, false), (119, false, &vbii, false), (124, false, vb0, false), (125, false, &vbii, true), (112, false, &vbh, false), (113, true, &vbh, false), (116, false, &vbr, false), (117, false, &vbi, false), (100, false, vb0, false), (101, true, vb0, false), (102, false, &vbh, false), (103, true, &vbh, false), (104, false, vb0, true), (105, true, &vbh, true), (106, false, &vbr, false), (107, false, &vbi, false), (110, false, vb0, false)];
        // `ENOMOTO_MIP_PATHCMP_LIGHT=1`: 問題を広げて数えるときの軽い形 (判定に要る腕だけ、122 などの集約行の比べもしない)
        let small = env_str!("ENOMOTO_MIP_PATHCMP_LIGHT").is_some_and(|v| v != "0");
        if small {
            arms.retain(|a| [100, 104, 110, 112, 118, 119, 124, 125, 126, 127, 128, 129, 130, 131, 132].contains(&a.0));
            hb.clear();
        }
        let viol = |on: bool| super::cuts::VB_VIOL.store(on, std::sync::atomic::Ordering::Relaxed);
        // 128 = 100、129 = 124、130 = 127 で、行の余りの無限の側の境界を行の活動量の最小・最大で埋めたもの (HiGHS の `slackLower`・`slackUpper`)。
        // 埋めないと、一般の整数の余りに上限が無いので、混合整数の被覆を使えない
        let (mut lof, mut upf) = (vars.lo.to_vec(), vars.up.to_vec());
        for (i, r) in lp_rows.iter().enumerate() {
            let k = n + i;
            let act = |up: bool| r.iter().map(|&(j, a)| if (a > 0.0) == up { a * gup[j] } else { a * glo[j] }).sum::<f64>();
            let int = vars.is_int[k];
            if lof[k] == f64::NEG_INFINITY {
                let v = act(false);
                lof[k] = if int { (v - 1e-6).ceil() } else { v - 1e-9 * v.abs().max(1.0) };
            }
            if upf[k] == f64::INFINITY {
                let v = act(true);
                upf[k] = if int { (v + 1e-6).floor() } else { v + 1e-9 * v.abs().max(1.0) };
            }
        }
        let raw: Vec<(f64, f64)> = (0..lp_rows.len()).map(|i| (vars.lo[n + i], vars.up[n + i])).collect();
        for (arm, tight, vb, dup) in arms {
            // 112〜117: LP の点が破っている変数上下限も使う
            viol((112..=119).contains(&arm) || (125..=127).contains(&arm) || (130..=132).contains(&arm));
            // 124 = 100 + 持ち上げつきの被覆 (HiGHS の `tryGenerateCut` はいつも試す)、125 = 119 + 被覆 + 同じカットなら伸ばし続ける
            super::cuts::LCOVER_ALL.store(matches!(arm, 124 | 125 | 127 | 129 | 130 | 131 | 132), std::sync::atomic::Ordering::Relaxed);
            let mut v = CutVars { vb: Some(vb), ..*vars };
            let fill = matches!(arm, 128..=130);
            if fill {
                (v.lo, v.up) = (&lof, &upf);
            }
            pathcmp::RAWBD.with(|c| c.set(fill.then(|| raw.clone())));
            let iv = if matches!(arm, 118 | 119 | 125 | 126 | 127 | 130 | 131 | 132) { 1 } else { super::cuts::intvub_mode() };
            for seed in 0..3usize {
                self.rng = if seed == 0 { rng } else { rng ^ (0x9e37_79b9_7f4a_7c15u64.wrapping_mul(seed as u64)) | 1 };
                PATHDIAG_VAR.with(|c| c.set(if tight { 5 } else { 0 }));
                pathcmp::REC.with(|r| *r.borrow_mut() = Some(pathcmp::St { rec: Vec::new(), steps: 0 }));
                let mut seen: crate::fixhash::HashSet<u64> = Default::default();
                let (mut nraw, mut nfin, mut ndup) = (0usize, 0usize, 0usize);
                let mut push = |raw: Option<RawCut>, cs: &mut Vec<Candidate>, s: &Solver<L>| {
                    if let Some(raw) = raw {
                        nraw += 1;
                        if let Some(c) = finish_cut(raw, n, lp_rows, &s.smat.cut_int, glo, gup, x, None) {
                            nfin += 1;
                            let new = seen.insert(c.coefs.fingerprint(c.rhs));
                            ndup += usize::from(!new);
                            if new || !dup {
                                cs.push(c);
                            }
                        }
                    }
                };
                let mut cs = Vec::new();
                let t = std::time::Instant::now();
                if arm == 110 {
                    self.path_aggregation(&v, lp_rows, &mut cs, &mut push, 1000);
                } else {
                    super::cuts::with_intvub_mode(iv, || self.path_aggregation_highs(&v, lp_rows, &mut cs, &mut push));
                }
                let sec = t.elapsed().as_secs_f64();
                let rec = pathcmp::REC.with(|r| r.borrow_mut().take()).unwrap();
                let _ = writeln!(o, "S {arm} {seed} sec {sec:.3} steps {} success {} raw {nraw} finished {nfin} dup {ndup} cuts {}", rec.steps, rec.rec.len(), cs.len());
                if arm == 110 {
                    cs.iter().for_each(|c| pathcmp::cut_line(&mut o, arm, seed, 0, 0, &[], c));
                } else {
                    for (len, base, a, b) in &rec.rec {
                        cs[*a..*b].iter().for_each(|c| pathcmp::cut_line(&mut o, arm, seed, 0, *len, base, c));
                    }
                }
            }
        }
        // HiGHS がカットを作れた集約行を、当方のカット生成に渡す (120 = 当方の可変上下界、121 = HiGHS のものも)
        for (arm, vb) in [(120, vb0), (121, &vbh), (122, &vbh)] {
            viol(arm == 122);
            let v = CutVars { vb: Some(vb), ..*vars };
            let mut ok = 0;
            for b in &hb {
                let mut cs = Vec::new();
                for r in generate_cuts(&v, b, 0.0, use_flow_cover(), false) {
                    cs.extend(finish_cut(r, n, lp_rows, &self.smat.cut_int, glo, gup, x, None));
                }
                keep_best(&mut cs, 0, p, self.cost_norm_k());
                ok += usize::from(!cs.is_empty());
                cs.iter().for_each(|c| pathcmp::cut_line(&mut o, arm, 0, 0, 0, b, c));
            }
            let _ = writeln!(o, "S {arm} 0 sec 0 bases {} success {ok}", hb.len());
        }
        viol(false);
        pathcmp::RAWBD.with(|c| c.set(None));
        super::cuts::LCOVER_ALL.store(false, std::sync::atomic::Ordering::Relaxed);
        PATHDIAG_VAR.with(|c| c.set(0));
        PATHDIAG_LIGHT.with(|c| c.set(light));
        self.rng = rng;
        pathcmp::OUT.with(|c| *c.borrow_mut() = Some((stem, o)));
    }
}

#[cfg(test)]
mod integral_row_tests {
    /// 係数が 1 からわずかにずれたカットの行 (m 11204 の LP の行 12 と同じ形): 活動量の上限を、正しい整数より小さい整数に切り下げない
    #[test]
    fn near_integer_rows_do_not_lose_the_integer_activity() {
        let (lo, up) = ([0.0, -128912.0, 0.0], [1.0, -128896.0, f64::INFINITY]);
        let (a, e) = (1.0 - 2.9103830456733704e-11, 1.0);
        // 整数の点 (1, -128909): 活動量 a * 128909 + 1。上限はこの点でちょうど等号
        let u = -a * -128909.0 + e;
        for (row, l, u) in [(vec![(0, e), (1, -a)], f64::NEG_INFINITY, u), (vec![(0, -e), (1, a)], -u, f64::INFINITY)] {
            let (int, l2, u2) = super::integral_row_sides(true, &row, l, u, &lo, &up);
            let act: f64 = row.iter().map(|&(j, v): &(usize, f64)| if int { v.round() } else { v } * [1.0, -128909.0][j]).sum();
            assert!(l2 <= act && act <= u2, "{int} {l2} {act} {u2}");
        }
        // ずれが許容の内なら整数とみなして丸める。係数がちょうど整数なら列に境界がなくてもよい。端数のある係数の列に境界がなければ整数とみなさない
        assert_eq!(super::integral_row_sides(true, &[(0, 1.0 - 1e-10), (2, 2.0)], 0.5, 3.0 - 1e-10, &lo, &up), (true, 1.0, 3.0));
        assert!(!super::integral_row_sides(true, &[(2, 1.0 - 1e-10)], 0.0, 3.0, &lo, &up).0);
        assert!(!super::integral_row_sides(false, &[(0, 0.5)], 0.0, 3.0, &lo, &up).0);
    }
}
