//! 試作 `ENOMOTO_MIP_SUBGATE` (既定は切、analysis/dynparam_20261223/submipgate.md): 外側の根の「サブ MIP にするかの門」
//! (RINS の `S4_RINSRATE` 0.5・根の被約費用の `RRC_MIN_RATE` 0.3・LP face の `LPFACE_RATE` 0.3) を、同じ外側の求解でこれまでに
//! 解いたサブ MIP の結果で上書きする。門の値はそのまま「証拠がないときの既定」として残す。
//!
//! 証拠は、外側の求解の根の段 (ノード 1 まで) で主のスレッドが解いたサブ MIP の 1 本ごとの
//! (自由な列の数 = 大きさ, 手間の期限, 使った手間, 解を受け入れたか, 解き終えたか (最適・実行不能), 上限で止まって解が 1 つもないか)。
//! 種類 (RENS・RINS・被約費用・LP face など) はまとめる。大きさは固定の後に自由な列 (整数・連続とも) の数で、固定率 (整数列だけで数える)
//! より部分問題の重さに近い (dano3_3 は固定率 0.32 でも 13873 列のうち 13785 列が自由)。
//!
//! 規則は「大きいサブ MIP ほど解きにくい」という向きだけを使う (新しい閾値・係数は置かない):
//! - `u` (門の下でも回す): 門で飛ばすはずのサブ MIP (大きさ s) は、これまでに大きさ s 以上のサブ MIP が解を受け入れたか、
//!   今の手間の期限の中で解き終えていれば回す。
//! - `k` (門の上でも飛ばす): 門を通るはずのサブ MIP (大きさ s) は、これまでに大きさ s 以下のサブ MIP が、今以上の手間の期限を持ちながら
//!   上限 (手間・ノード) で止まり解を 1 つも出していなければ飛ばす。
//! - どちらの証拠もなければ (または両方あれば) 門の既定のまま。
//!
//! 避けたい失敗 (SUBMIPBANK・TREERENS):
//! - 小さいサブ MIP の成果で大きいサブ MIP を回す: `u` は「s 以上」の成果だけを見る (SUBMIPBANK の nursesched は、小さい ALNS-CP の成果で
//!   大きい RINS を回していた)。
//! - 成果がまれで学べない: 解の受け入れ (まれ) だけでなく、毎回観測できる「解き終えたか・上限で止まったか」を証拠にする。
//!   証拠がなければ既定の門に戻るので、学べない間に悪くはならない。
//!
//! 並列の根 (4 スレッドの根のサブ MIP を別スレッドで解く形) では、門を判断する時点で前のサブ MIP の結果がまだ戻っていないことが多く、
//! 証拠は主のスレッドで解いたものだけを数える。
//!
//! 文字: `u`・`k`。値 `1` は `uk`。

use std::sync::Mutex;

/// 1 本のサブ MIP の記録
#[derive(Clone, Copy)]
struct Rec {
    size: usize,
    budget: f64,
    work: f64,
    acc: bool,
    finished: bool,
    limit_nosol: bool,
}

static RECS: Mutex<Vec<Rec>> = Mutex::new(Vec::new());

/// `ENOMOTO_MIP_SUBGATE` に文字 `c` が入っているか
pub(crate) fn on(c: char) -> bool {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| match env_str!("ENOMOTO_MIP_SUBGATE") {
        Some("1") => "uk".to_string(),
        Some(v) => v.to_string(),
        None => String::new(),
    })
    .contains(c)
}

/// 何か付いているか
pub(crate) fn any() -> bool {
    on('u') || on('k')
}

/// 外側の求解の始めに記録を消す
pub(crate) fn reset() {
    if let Ok(mut r) = RECS.lock() {
        r.clear();
    }
}

/// サブ MIP 1 本の結果を記録する (外側の根の段で主のスレッドが解いたもの)。`budget`・`work` は手間の秒 ([`super::cap_clock`] の単位)
pub(crate) fn note(size: usize, budget: f64, work: f64, status: super::solver::MipStatus, has_x: bool, acc: bool) {
    use super::solver::MipStatus as S;
    let rec = Rec {
        size,
        budget,
        work,
        acc,
        finished: matches!(status, S::Optimal | S::Infeasible),
        limit_nosol: matches!(status, S::TimeLimit | S::NodeLimit) && !has_x,
    };
    if let Ok(mut r) = RECS.lock() {
        r.push(rec);
    }
}

/// 門の判断の上書き。`below` は既定の門で飛ばすはずか。`Some(true)` = 回す、`Some(false)` = 飛ばす、`None` = 既定のまま。
/// 返す文字列はログ用の理由
pub(crate) fn decide(size: usize, budget: f64, below: bool) -> (Option<bool>, String) {
    let Ok(r) = RECS.lock() else { return (None, String::new()) };
    if below && on('u') {
        if let Some(e) = r.iter().find(|e| e.size >= size && (e.acc || (e.finished && e.work <= budget))) {
            return (Some(true), format!("a sub-MIP with {} free columns {} ({:.2}s of work)", e.size, if e.acc { "found a solution" } else { "finished" }, e.work));
        }
    }
    if !below && on('k') {
        if let Some(e) = r.iter().find(|e| e.size <= size && e.limit_nosol && e.budget >= budget) {
            return (Some(false), format!("a sub-MIP with {} free columns stopped at a limit without a solution (budget {:.2}s, used {:.2}s)", e.size, e.budget, e.work));
        }
    }
    (None, String::new())
}
