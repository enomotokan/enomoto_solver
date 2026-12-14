//! 試作 `ENOMOTO_MIP_SUBLCG` (既定は切、analysis/sublcg_20261211): RINS・RENS・ALNS のサブ MIP の前段に LCG を置く。
//!
//! 今の RINS・RENS・ALNS は変数の一部を固定してサブ MIP (LP の分枝限定) で解き、実行不能・時間切れなら近傍ごと捨てる。
//! どの固定が悪かったか分からない。前段では、サブ MIP の固定 (外側の大域の境界より締めた整数列の境界) を「仮定」として
//! LCG の探索役 ([`super::lcg::Engine::solve_under`]) に与え、伝播と節の学習で残りの列を探す。
//!
//! - 解が出れば (仮定を全部満たし、打ち切り値より良い) 木の受け入れの道 ([`super::solver::Solver::try_incumbent`]) に渡す。
//!   そのあとのサブ MIP は (良くなった打ち切り値で) そのまま回す。
//! - 矛盾したら矛盾の核 (仮定の部分集合 core) の列の固定を外し、残りの仮定で探し直す (近傍を捨てずに直す)。
//!   core が空なら、仮定によらず打ち切り値より良い解はない (サブ MIP は解かない)。
//! - 予算で止まったら、直した近傍 (外した固定は大域の境界に戻す) に、学んだ節から言える締め (節の単位伝播) と
//!   0-1 列だけの節を行にしたもの ([`clause_rows`]) を持たせてサブ MIP に渡す。
//!
//! 仮定は探索役の決定として置くので、学んだ節は仮定の否定を文字に含む形 (「仮定の否定 ∨ 学んだ節」) のままで大域的に正しい
//! (Global。打ち切り値に頼るものは Below(U)、今の LCG の節と同じ扱い)。木の衝突の溜めには LCG の節として入れる
//! ([`super::solver::Solver::lcg_engine_run_under`])。
//!
//! 前段の手間の枠 (手間 = [`crate::ticks::total`]): 前段の成功 (解が出た・修理で救った・近傍が空と分かった) の事後の平均
//! (成功 + 1)/(回数 + 2) に、サブ MIP 1 本の手間の平均を掛けたもの (まだ測っていなければ、今のサブ MIP の時間の上限の手間と、
//! この求解がここまでに使った手間の小さい方)。
//! 決め打ちの比を置かず、前段の成果で次の枠が伸び縮みする。
//!
//! 文字:
//! - `1`: 全部 (`r`・`n`・`a`)
//! - `r`: RINS、`n`: RENS、`a`: ALNS (ALNS-CP を含む)
//! - `x`: 名前によらず、共通の入口 ([`super::solver::Solver::solve_submip_problem`]) を通る元の目的のサブ MIP の全部
//!   (根の locks・clique・vbounds・LP face・被約費用、旧 ALNS の腕、名前のない RENS・RINS なども。数えの腕は名前で RINS・RENS・ALNS、
//!   どれでもなければ OTHER。ヒューリスティクスごとの数えは `SUBMIP stat` の行)。一覧は analysis/sublcg4_20261213/README.md
//! - `s`: 前段で解が出たらサブ MIP を解かない (既定は解く)
//! - `p`: 推論だけの軽い形 (12/13、利用者の案、HEAD5 経由)。探索 (決定) も core による修理もしない:
//!   仮定を探索役の定義域に置き、行・木の衝突のプールの節 (木の LCG が学んだものを含む、前回から増えた分を取り込む)・論理の制約で
//!   固定点まで伝播したところで止める ([`super::lcg::Engine::set_assume_only`])。
//!   - 矛盾したら、その近傍を捨てる (サブ MIP を解かない)。core が空なら、上と同じく木を閉じる。
//!   - 矛盾しなければ、伝播で締まった境界 ([`super::lcg::Engine::take_under_bounds`]) と、探索役の節のうち締めた境界でまだ満たされていない
//!     0-1 列だけの節を行にしたもの ([`clause_rows`]) を持たせてサブ MIP に渡す。
//!   - 手間の枠は使わない (伝播の固定点で止まる。安全網はサブ MIP の時間の上限)。
//!   - 診断 `ENOMOTO_MIP_SUBLCG_CHECK=1`: 捨てた近傍もサブ MIP で解き、打ち切り値より良い解が出たら `SUBLCG_BAD` を出す (正しさの確かめ用)
//!
//! 軽い腕 (文字 `l`: LCG の伝播 → FJ・Local-MIP、つなぎ) は 12/13 に消した (analysis/sublcg3_20261212、HEAD5 経由の判断)。

use std::sync::atomic::{AtomicU64, Ordering::Relaxed};

fn value() -> &'static str {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| match env_str!("ENOMOTO_MIP_SUBLCG") {
        Some(v) if v == "1" => "rna".to_string(),
        Some(v) if v == "0" || v == "off" => String::new(),
        Some(v) => v.to_string(),
        None => String::new(),
    })
}

pub(super) fn has(c: char) -> bool {
    value().contains(c)
}

pub(super) fn on() -> bool {
    has('r') || has('n') || has('a') || has('x')
}

/// 診断 `ENOMOTO_MIP_SUBLCG_DIAG` の文字 `c` (振る舞いを変えない数え): `b` = 前段の締めを、行の伝播 (木の定義域の行・含意。サブ MIP の
/// 前処理の伝播でも出る分) でも出るものと、LCG (木のプールの節) からしか出ないものに分けて数える。`w` = 前段で締めた近傍を、締めずにも
/// もう一度解いて (締めた方の後、締める前の打ち切り値で)、ノード・LP の回数・反復・秒・解の値を並べる (道筋が変わる。比べの計測では使わない)。`v` = `w` の解く順を逆にする (締めずに解く方を先に。
/// 先に解いた方が後の方の時間・手間の枠を減らす偏りを見る)
pub(super) fn diag(c: char) -> bool {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| env_str!("ENOMOTO_MIP_SUBLCG_DIAG").map(|v| v.to_string()).unwrap_or_default()).contains(c)
}

/// ヒューリスティクス (`heur_label`) ごとのサブ MIP の数えを出すか: `ENOMOTO_MIP_SUBMIP_STAT=1`、前段を付けた回、ログを出す回
pub(super) fn sm_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_SUBMIP_STAT").is_some_and(|v| v == "1")) || on() || env_str!("ENOMOTO_MIP_LOG").is_some()
}

/// ヒューリスティクスごとのサブ MIP の数え (全スレッドの和、[`sm_add`])。外側の求解の終わりに `SUBMIP stat <名前>: ...` の 1 行ずつ出す
/// - calls: サブ MIP の入口に来た回数、par: 別スレッドで解き始めた回数 (中の数えは取れない)、found: 解を受け入れた回数
/// - nodes・lps・lpit・lp-ms・ms: このスレッドで解いたサブ MIP のノード・LP の回数・LP の反復・LP の秒 (ミリ秒)・壁時計 (ミリ秒)。入れ子のサブ MIP を含む
/// - front・front-ms: 前段を回した回数とその秒、dropped: 前段の矛盾で捨てた回数、fixed: 前段が新しく固定した列、ranged: 固定はしないが範囲を締めた列、
///   rows: 前段が足した行、also-rows・lcg-only: (診断 `b`) 締めた列のうち行の伝播でも出る分・LCG からしか出ない分
/// - w-*: (診断 `w`) 締めた近傍の 2 つの解き方の和。w-n 組の数、w-with-* は前段あり、w-without-* は前段なし。w-better-with・w-better-without は解の値が良かった方の回数
pub(super) const SM_NAMES: [&str; SM_N] = [
    "calls", "par", "found", "nodes", "lps", "lpit", "lp-ms", "ms", "front", "front-ms", "dropped", "fixed", "ranged", "rows", "also-rows", "lcg-only",
    "w-n", "w-with-nodes", "w-with-lps", "w-with-lpit", "w-with-lp-ms", "w-with-ms", "w-without-nodes", "w-without-lps", "w-without-lpit", "w-without-lp-ms",
    "w-without-ms", "w-better-with", "w-better-without"];
pub(super) const SM_N: usize = 29;
static SM: std::sync::Mutex<std::collections::BTreeMap<&'static str, [f64; SM_N]>> = std::sync::Mutex::new(std::collections::BTreeMap::new());

pub(super) fn sm_add(label: &'static str, v: &[(usize, f64)]) {
    let mut g = SM.lock().unwrap_or_else(|e| e.into_inner());
    let e = g.entry(if label.is_empty() { "(none)" } else { label }).or_insert([0.0; SM_N]);
    for &(i, x) in v {
        e[i] += x;
    }
}

/// 名前の添え字 ([`SM_NAMES`])
pub(super) fn sm(name: &str) -> usize {
    SM_NAMES.iter().position(|n| *n == name).expect("a SUBMIP stat name")
}

/// 診断 `ENOMOTO_MIP_SUBLCG_CHECK=1` (文字 `p` の捨てた近傍もサブ MIP で解いて確かめる)
pub(super) fn check() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_SUBLCG_CHECK").is_some_and(|v| v == "1"))
}

/// 呼び手の名前 (`heur_label`) から腕を引く (0 = RINS、1 = RENS、2 = ALNS)。サブ MIP の腕でなければ `None`
fn label_kind(label: &str) -> Option<usize> {
    if label.contains("ALNS") {
        Some(2)
    } else if label.contains("RINS") {
        Some(0)
    } else if label.contains("RENS") {
        Some(1)
    } else {
        None
    }
}

/// 呼び手の名前から腕を決める。前段を回さない腕なら `None`
pub(super) fn kind(label: &str) -> Option<usize> {
    if has('x') {
        return Some(label_kind(label).unwrap_or(3));
    }
    label_kind(label).filter(|&k| has(['r', 'n', 'a'][k]))
}

/// 前段を付けるかを呼び手が決める版 (Solver の `submip_front`)。
/// 環境変数が付いていればその文字に従い、付いていなければ全部 (`rna` と同じ) を前段の対象にする
/// (GAPALLOC b の下の段の腕「前段つきの大近傍探索」が、その 1 回だけ欄を立てる)
pub(super) fn kind_for(label: &str) -> Option<usize> {
    if on() { kind(label) } else { label_kind(label) }
}

pub(super) const KINDS: [&str; 4] = ["RINS", "RENS", "ALNS", "OTHER"];

/// 数え (腕ごと、全スレッドの和)
pub(super) const N_STAT: usize = 18;
/// 0 呼び出し、1 仮定なし (飛ばした)、2 前段で解 (修理なし)、3 修理で救った (修理の後に解)、4 近傍が空 (core が空)、
/// 5 サブ MIP に渡した、6 修理の回数 (core を外した回)、7 外した固定の列の数、8 渡した締め (境界)、9 渡した行、
/// 10 前段の手間 (千手間 = 1e3 手間)、11 渡したサブ MIP が解を出した、12 前段の壁時計 (ミリ秒)、
/// 13 学んだ節の単位伝播で近傍に点がないと分かった (サブ MIP を解かない)、
/// 14 (文字 `p`) 伝播の矛盾で近傍を捨てた、15 (`p`) 木のプールから取り込んだ節、16 (`p`、診断) 捨てた近傍に良い解があった、17 (`p`、診断) 捨てた近傍を確かめた
/// (文字 `p` では 8 は締めた列の数)
pub(super) const STAT_NAMES: [&str; N_STAT] = [
    "calls", "no-assumption", "sat", "repaired", "empty", "passed", "repairs", "unfixed", "tightened", "rows", "kticks", "sub-found", "ms", "clause-empty",
    "dropped", "imported", "check-bad", "checked"];

static STATS: [[AtomicU64; N_STAT]; 4] = [const { [const { AtomicU64::new(0) }; N_STAT] }; 4];

pub(super) fn add(k: usize, i: usize, v: u64) {
    STATS[k][i].fetch_add(v, Relaxed);
}

/// 外側の求解の始めに数えを空にする
pub(super) fn reset() {
    for s in STATS.iter() {
        for a in s.iter() {
            a.store(0, Relaxed);
        }
    }
    SM.lock().unwrap_or_else(|e| e.into_inner()).clear();
}

/// 全スレッドの合計を標準エラーに出す (外側の求解の終わり、試作を付けた回だけ)
pub(super) fn summary() {
    if sm_on() {
        let g = SM.lock().unwrap_or_else(|e| e.into_inner());
        for (l, v) in g.iter() {
            let body: Vec<String> = SM_NAMES.iter().zip(v.iter()).filter(|(_, x)| **x != 0.0).map(|(n, x)| format!("{n} {}", if x.fract() == 0.0 { format!("{x}") } else { format!("{x:.1}") })).collect();
            eprintln!("SUBMIP stat {l}: {}", body.join(", "));
        }
    }
    for (k, s) in STATS.iter().enumerate() {
        let v: Vec<u64> = s.iter().map(|a| a.load(Relaxed)).collect();
        if v[0] == 0 {
            continue;
        }
        let body: Vec<String> = STAT_NAMES.iter().zip(v.iter()).map(|(n, x)| format!("{n} {x}")).collect();
        eprintln!("SUBLCG summary {}: {}", KINDS[k], body.join(", "));
    }
}

/// 求解 (スレッド) ごとの前段の状態
#[derive(Default)]
pub(super) struct Local {
    /// 前段の探索役 (外側の根の定義域から作る。学んだ節・活動度を呼び出しをまたいで持ち続ける)
    pub(super) eng: Option<super::lcg::Engine>,
    /// 作れなかった (根が伝播で矛盾した)
    pub(super) dead: bool,
    /// 前段の回数と成功の数 (手間の枠の事後の平均に使う)
    pub(super) calls: f64,
    pub(super) wins: f64,
    /// 前段の後に回したサブ MIP の手間の和と本数
    pub(super) sub_ticks: f64,
    pub(super) sub_n: f64,
    /// 文字 `p`: 木の衝突のプールから取り込んだ所の通し番号、探索役の始めを置き直した時の大域の境界の印 ([`super::solver::Solver::global_sig`])
    pub(super) seq: u64,
    pub(super) sig: Option<(usize, usize, f64)>,
}

impl Local {
    /// 次の前段の手間の枠 (`base` はサブ MIP 1 本の手間の目安、まだ測っていないときに使う)
    pub(super) fn budget(&self, base: f64) -> f64 {
        (self.wins + 1.0) / (self.calls + 2.0) * self.sub_avg(base)
    }

    /// サブ MIP 1 本の手間の平均 (まだ測っていなければ `base`)
    pub(super) fn sub_avg(&self, base: f64) -> f64 {
        if self.sub_n > 0.0 {
            self.sub_ticks / self.sub_n
        } else {
            base
        }
    }
}

/// 文字 `l` (列 j、上限か、値) が境界 `lo`・`up` で成り立ち得ない
fn never(l: &(usize, bool, f64), lo: &[f64], up: &[f64]) -> bool {
    let &(j, upper, v) = l;
    if upper {
        lo[j] > v + 1e-9 * (1.0 + v.abs())
    } else {
        up[j] < v - 1e-9 * (1.0 + v.abs())
    }
}

/// 文字が境界で必ず成り立つ
fn holds(l: &(usize, bool, f64), lo: &[f64], up: &[f64]) -> bool {
    let &(j, upper, v) = l;
    if upper {
        up[j] <= v + 1e-9 * (1.0 + v.abs())
    } else {
        lo[j] >= v - 1e-9 * (1.0 + v.abs())
    }
}

/// 学んだ節 `cl` を境界 `lo`・`up` の上で単位伝播する (固定点まで)。締めた境界の本数を返す。
/// 節は衝突の溜めと同じ「同時には成り立たない文字の組」(conflict_pool.rs の頭): 文字が 1 つでも成り立ち得なければ満たされている、
/// 1 つを除いて全部成り立てば残りの否定を課す (整数列の x ≥ v の否定は x ≤ v − 1、連続列は緩めて x ≤ v)。
/// 文字が全部成り立てば `None` (その境界の中に節を満たす点はない)
pub(super) fn unit_propagate(cl: &[Vec<(usize, bool, f64)>], is_int: &[bool], lo: &mut [f64], up: &mut [f64]) -> Option<usize> {
    let mut n = 0usize;
    loop {
        let mut changed = false;
        for c in cl {
            if c.iter().any(|l| never(l, lo, up)) {
                continue;
            }
            let mut open = c.iter().filter(|l| !holds(l, lo, up));
            let Some(&(j, upper, v)) = open.next() else { return None };
            if open.next().is_some() {
                continue;
            }
            // 残りの 1 つ (x ≤ v か x ≥ v) の否定
            let step = if is_int[j] { 1.0 } else { 0.0 };
            if upper {
                let nv = if is_int[j] { (v + 1e-9).floor() + step } else { v };
                if nv > lo[j] {
                    lo[j] = nv;
                    n += 1;
                    changed = true;
                }
            } else {
                let nv = if is_int[j] { (v - 1e-9).ceil() - step } else { v };
                if nv < up[j] {
                    up[j] = nv;
                    n += 1;
                    changed = true;
                }
            }
            if lo[j] > up[j] + 1e-9 {
                return None;
            }
        }
        if !changed {
            return Some(n);
        }
    }
}

/// 境界 `lo`・`up` でまだ満たされていない (どの文字も成り立ち得る) 節のうち、文字が全部 0-1 列のものを行 Σ a x ≥ b にする
/// (「同時には成り立たない」を行にしたもの。試作 `ENOMOTO_MIP_HEURCL` の `s` と同じ形: x ≤ 0 の文字は +x_j、x ≥ 1 の文字は −x_j、
/// 右辺 1 − (x ≥ 1 の文字の数))
pub(super) fn clause_rows(cl: &[Vec<(usize, bool, f64)>], p: &super::problem::MipProblem, lo: &[f64], up: &[f64]) -> Vec<(Vec<(usize, f64)>, f64)> {
    let mut rows = Vec::new();
    'c: for c in cl {
        if c.len() < 2 || c.iter().any(|l| never(l, lo, up)) {
            continue;
        }
        let mut row: Vec<(usize, f64)> = Vec::with_capacity(c.len());
        let mut n1 = 0.0;
        for &(j, upper, v) in c {
            if !(p.is_int[j] && p.col_lo[j] >= 0.0 && p.col_up[j] <= 1.0) {
                continue 'c;
            }
            match (upper, v) {
                (true, v) if v < 1.0 => row.push((j, 1.0)),
                (false, v) if v > 0.0 => {
                    row.push((j, -1.0));
                    n1 += 1.0;
                }
                _ => continue 'c,
            }
        }
        row.sort_by_key(|e| e.0);
        if row.windows(2).any(|w| w[0].0 == w[1].0) {
            continue;
        }
        rows.push((row, 1.0 - n1));
    }
    rows
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn unit_propagate_tightens_and_detects_conflict() {
        // 節 {x0 ≥ 1, x1 ≤ 0} (同時には成り立たない)。x0 ≥ 1 なら x1 ≥ 1
        let cl = vec![vec![(0, false, 1.0), (1, true, 0.0)]];
        let is_int = [true, true];
        let (mut lo, mut up) = (vec![1.0, 0.0], vec![1.0, 1.0]);
        assert_eq!(unit_propagate(&cl, &is_int, &mut lo, &mut up), Some(1));
        assert_eq!(lo[1], 1.0);
        // さらに x1 ≤ 0 なら矛盾
        let (mut lo, mut up) = (vec![1.0, 0.0], vec![1.0, 0.0]);
        assert_eq!(unit_propagate(&cl, &is_int, &mut lo, &mut up), None);
        // x0 が決まっていなければ何もしない
        let (mut lo, mut up) = (vec![0.0, 0.0], vec![1.0, 1.0]);
        assert_eq!(unit_propagate(&cl, &is_int, &mut lo, &mut up), Some(0));
        // x0 ≤ 0 なら節は満たされている (何もしない)
        let (mut lo, mut up) = (vec![0.0, 0.0], vec![0.0, 1.0]);
        assert_eq!(unit_propagate(&cl, &is_int, &mut lo, &mut up), Some(0));
        assert_eq!(lo[1], 0.0);
    }

    #[test]
    fn clause_rows_follow_conflict_form() {
        // {x0 ≥ 1, x1 ≤ 0} → x1 − x0 ≥ 0 (x0 = 1 なら x1 = 1)
        let p = super::super::problem::MipProblem::from_rows(vec![0.0; 2], vec![1.0; 2], vec![0.0; 2], 0.0, 1.0, vec![true; 2], vec![], vec![], vec![]);
        let cl = vec![vec![(0, false, 1.0), (1, true, 0.0)]];
        let r = clause_rows(&cl, &p, &p.col_lo, &p.col_up);
        assert_eq!(r, vec![(vec![(0, -1.0), (1, 1.0)], 0.0)]);
        // x0 ≤ 0 で満たされていれば行にしない
        assert!(clause_rows(&cl, &p, &[0.0, 0.0], &[0.0, 1.0]).is_empty());
    }
}

/// サブ MIP `sub` に行 Σ a x ≥ b を足す ([`clause_rows`] の形)
fn with_rows(sub: &mut super::problem::MipProblem, rows: Vec<(Vec<(usize, f64)>, f64)>) {
    if rows.is_empty() {
        return;
    }
    let mut r = std::mem::take(&mut sub.rows);
    let mut rl = std::mem::take(&mut sub.row_lo);
    let mut ru = std::mem::take(&mut sub.row_up);
    for (row, b) in rows {
        r.push(row);
        rl.push(b);
        ru.push(f64::INFINITY);
    }
    let mut s2 = super::problem::MipProblem::from_rows(
        std::mem::take(&mut sub.col_lo),
        std::mem::take(&mut sub.col_up),
        std::mem::take(&mut sub.cost),
        sub.offset,
        sub.sense_sign,
        std::mem::take(&mut sub.is_int),
        r,
        rl,
        ru,
    );
    s2.conflict_edges = std::mem::take(&mut sub.conflict_edges);
    s2.implied_bounds = std::mem::take(&mut sub.implied_bounds);
    *sub = s2;
}

/// 前段の答え ([`super::solver::Solver::sublcg_front`])
pub(super) enum Front {
    /// サブ MIP を解かずにこの答えを返す
    Done(Option<(super::solver::MipStatus, bool)>),
    /// (直した) サブ MIP を解く。前段で解が出たか
    Go(bool),
    /// (文字 `p`) 伝播が矛盾したので近傍を捨てる (`sub` は変えていない。診断 [`check`] ならそのまま解いて確かめる)
    Drop,
}

impl<'a, L: super::lp_api::MipLp> super::solver::Solver<'a, L> {
    /// 前段の本体 (説明はこの mod の頭)。`sub` は列の並びが元の問題と同じサブ MIP (固定は境界で表す)。`k` は腕
    pub(super) fn sublcg_front(&mut self, sub: &mut super::problem::MipProblem, k: usize) -> Front {
        use super::lcg::Under;
        let p = self.p;
        add(k, 0, 1);
        if self.sublcg.dead {
            return Front::Go(false);
        }
        // 仮定: 外側の大域の境界より締めた整数列の境界
        let (glo, gup) = (&self.dom.global_lo, &self.dom.global_up);
        let mut assum: Vec<(usize, bool, f64)> = Vec::new();
        for j in 0..p.n {
            if !p.is_int[j] {
                continue;
            }
            if sub.col_lo[j] > glo[j] + 0.5 {
                assum.push((j, false, sub.col_lo[j]));
            }
            if sub.col_up[j] < gup[j] - 0.5 {
                assum.push((j, true, sub.col_up[j]));
            }
        }
        if assum.is_empty() {
            add(k, 1, 1);
            return Front::Go(false);
        }
        if has('p') {
            return self.sublcg_prop(sub, k, &assum);
        }
        let Some(mut eng) = self.sublcg_take_engine() else { return Front::Go(false) };
        // 手間の枠 (まだサブ MIP を測っていなければ、今のサブ MIP の時間の上限を手間 (1e9 手間 = 1 秒) にしたものと、
        // この求解がここまでに使った手間の小さい方。小さい問題で最初の前段が求解の全部より長くならないように)
        let budget = self.sublcg_budget();
        // 手間の枠で止める (同じ種なら道筋が時刻によらない)。壁時計の期限は枠の秒 (1e9 手間 = 1 秒) の 10 倍の安全網
        // (`ENOMOTO_MIP_DET1T` の `k` と同じ形)
        let secs_cap = self.secs_left().min(budget * 1e-8);
        // LCG のふだん数えない手間 (衝突解析・説明・節の足しなど) も手間に数える (数えないと壁時計の 1/30 ほどに見える。PRELCG の `w` と同じ)
        let _lx = crate::ticks::lcg_extra_guard(true);
        let t0 = crate::ticks::total();
        let w0 = std::time::Instant::now();
        let mut left = budget;
        let mut learned: Vec<Vec<(usize, bool, f64)>> = Vec::new();
        let mut repairs = 0u64;
        let mut unfixed: Vec<usize> = Vec::new();
        let mut sat = false;
        let mut empty = false;
        loop {
            let s0 = crate::ticks::total();
            let (u, out) = self.lcg_engine_run_under(&mut eng, left.max(0.0), secs_cap, u64::MAX, &assum);
            // 探索役が tainted (確かめられない葉をノードの中だけで正しい節で諦めた) なら、核はその節に頼りうるので使わない
            // (空の核で「近傍に良い解なし」と閉じない・核で固定を外さない。EwwjY の `lcgprimal::untaint` と同じ守り)
            let u = super::lcgprimal::untaint(u, super::lcgprimal::taint_guard() && eng.is_tainted());
            left -= crate::ticks::total() - s0;
            learned.extend(out.learned.into_iter());
            match u {
                Under::Sat(_) => {
                    sat = true;
                    break;
                }
                Under::Unsat { core, .. } => {
                    if core.is_empty() {
                        empty = true;
                        break;
                    }
                    // core の列の固定を外す (その列の仮定を全部除く)
                    repairs += 1;
                    let mut cols: Vec<usize> = core.iter().map(|l| l.0).collect();
                    cols.sort_unstable();
                    cols.dedup();
                    assum.retain(|l| cols.binary_search(&l.0).is_err());
                    unfixed.extend(cols.iter().copied());
                    if assum.is_empty() || left <= 0.0 || self.time_up() {
                        break;
                    }
                }
                Under::Budget | Under::Cube(_) => break,
            }
        }
        self.sublcg.eng = Some(eng);
        let used = crate::ticks::total() - t0;
        add(k, 10, (used * 1e-3) as u64);
        let wsecs = w0.elapsed().as_secs_f64();
        add(k, 12, (wsecs * 1e3) as u64);
        add(k, 6, repairs);
        unfixed.sort_unstable();
        unfixed.dedup();
        add(k, 7, unfixed.len() as u64);
        self.sublcg.calls += 1.0;
        if sat || empty {
            self.sublcg.wins += 1.0;
        }
        if self.params.verbose {
            eprintln!(
                "MIP:   SUBLCG ({}): {} assumptions, budget {:.2e} ticks used {:.2e} ({:.3}s), repairs {repairs} (unfixed {} columns), {}",
                self.heur_label,
                assum.len() + unfixed.len(),
                budget,
                used,
                wsecs,
                unfixed.len(),
                if sat { "solution" } else if empty { "no better solution at all" } else { "passed to the sub-MIP" }
            );
        }
        if empty {
            add(k, 4, 1);
            // 仮定によらない矛盾 (空の核) は、打ち切り値より良い解がどこにもないことの証 (tainted でない探索役の、大域的に正しい節だけによる)。
            // LCG が閉じた時と同じに木を閉じる。閉じないと、この後の前段は手間 0 で同じ答えを返し続け、手間で止まる ALNS-CP の輪が終わらなかった
            // (fuzz_objint の種 697、1T、12/13)
            self.dom.root_dead = true;
            return Front::Done(Some((super::solver::MipStatus::Infeasible, false)));
        }
        if sat {
            add(k, if repairs > 0 { 3 } else { 2 }, 1);
        }
        // 外した固定を大域の境界に戻す
        for &j in &unfixed {
            sub.col_lo[j] = self.dom.global_lo[j];
            sub.col_up[j] = self.dom.global_up[j];
        }
        if sat && has('s') {
            return Front::Done(Some((super::solver::MipStatus::Optimal, true)));
        }
        add(k, 5, 1);
        // 学んだ節から言える締めと、0-1 列だけの節の行を持たせる
        let Some(nt) = unit_propagate(&learned, &p.is_int, &mut sub.col_lo, &mut sub.col_up) else {
            add(k, 13, 1);
            // 直した近傍の中には節を満たす点がない (学んだ節は大域的に正しいので、打ち切り値より良い解はこの近傍にない)
            return Front::Done(Some((super::solver::MipStatus::Infeasible, sat)));
        };
        add(k, 8, nt as u64);
        let rows = clause_rows(&learned, p, &sub.col_lo, &sub.col_up);
        add(k, 9, rows.len() as u64);
        with_rows(sub, rows);
        Front::Go(sat)
    }

    /// 文字 `p` の前段 (推論だけ。説明はこの mod の頭)。`assum` は仮定 (空でない)
    fn sublcg_prop(&mut self, sub: &mut super::problem::MipProblem, k: usize, assum: &[(usize, bool, f64)]) -> Front {
        use super::lcg::Under;
        let p = self.p;
        let w0 = std::time::Instant::now();
        let _lx = crate::ticks::lcg_extra_guard(true);
        let t0 = crate::ticks::total();
        let Some(mut eng) = self.sublcg_take_engine() else { return Front::Go(false) };
        // 大域の境界が前に置き直したときから変わっていれば、探索役の始めを今の根の定義域にする (`LCGSHARE` の `b` と同じ形)
        let sig = self.global_sig();
        if self.sublcg.sig != Some(sig) {
            self.sublcg.sig = Some(sig);
            let mut dom = self.dom.clone();
            dom.reset_to_root(p);
            if dom.propagate(p) {
                eng.reset_domain(p, &dom);
            }
        }
        // 木の衝突のプールに前回から足された節 (木の LCG が学んだものも含む)。オービトープの理由の行を付ける試作のときは渡さない
        // (`LCGSHARE` の `c` と同じ守り)
        if !super::solver::orbitope_reason() {
            let (cl, seq) = self.lit_conflicts.since_with(self.sublcg.seq, true);
            self.sublcg.seq = seq;
            add(k, 15, eng.import_clauses(p, &cl) as u64);
        }
        // 伝播の固定点で止まる。手間・秒はサブ MIP の時間の上限を安全網にする
        let (tl, _) = self.submip_time_limit();
        let tl = tl.max(1e-3);
        eng.set_assume_only(true);
        let (u, _out) = self.lcg_engine_run_under(&mut eng, tl * 1e9, tl.min(self.secs_left()), u64::MAX, assum);
        let u = super::lcgprimal::untaint(u, super::lcgprimal::taint_guard() && eng.is_tainted());
        eng.set_assume_only(false);
        let b = eng.take_under_bounds();
        // 締めた境界でまだ満たされていない、0-1 列だけの節 (行にする候補)
        let cl = if matches!(u, Under::Budget | Under::Cube(_)) { eng.live_clauses() } else { Vec::new() };
        self.sublcg.eng = Some(eng);
        add(k, 10, ((crate::ticks::total() - t0) * 1e-3) as u64);
        let ms = w0.elapsed().as_secs_f64() * 1e3;
        add(k, 12, ms as u64);
        let lab = self.heur_label;
        sm_add(lab, &[(sm("front"), 1.0), (sm("front-ms"), ms)]);
        match u {
            Under::Unsat { core, .. } if core.is_empty() => {
                add(k, 4, 1);
                // 仮定によらない矛盾: 打ち切り値より良い解はどこにもない (上の `empty` と同じに木を閉じる)
                self.dom.root_dead = true;
                return Front::Done(Some((super::solver::MipStatus::Infeasible, false)));
            }
            Under::Unsat { .. } => {
                add(k, 14, 1);
                sm_add(lab, &[(sm("dropped"), 1.0)]);
                return Front::Drop;
            }
            Under::Sat(_) => {
                add(k, 2, 1);
                if has('s') {
                    return Front::Done(Some((super::solver::MipStatus::Optimal, true)));
                }
                add(k, 5, 1);
                return Front::Go(true);
            }
            Under::Budget | Under::Cube(_) => {}
        }
        add(k, 5, 1);
        // 診断 `b`: 同じ仮定を木の定義域 (行・含意。木のプールの節は使わない) で伝播した境界。サブ MIP の前処理の伝播でも出る分の目安
        let rp = diag('b')
            .then(|| {
                let mut d = self.dom.clone();
                d.reset_to_root(p);
                for &(j, up, v) in assum {
                    if up {
                        d.tighten_upper(p, j, v);
                    } else {
                        d.tighten_lower(p, j, v);
                    }
                }
                d.propagate(p).then_some(d)
            })
            .flatten();
        let (mut nfix, mut nrange, mut nalso) = (0u64, 0u64, 0u64);
        for (j, l, u) in b.unwrap_or_default() {
            let (l0, u0) = (sub.col_lo[j], sub.col_up[j]);
            let (l1, u1) = (l.max(l0), u.min(u0));
            if l1 <= l0 && u1 >= u0 {
                continue;
            }
            sub.col_lo[j] = l1;
            sub.col_up[j] = u1;
            if u1 - l1 <= 1e-9 && u0 - l0 > 1e-9 {
                nfix += 1;
            } else {
                nrange += 1;
            }
            if rp.as_ref().is_some_and(|d| d.lo[j] >= l1 - 1e-9 && d.up[j] <= u1 + 1e-9) {
                nalso += 1;
            }
        }
        add(k, 8, nfix + nrange);
        let rows = clause_rows(&cl, p, &sub.col_lo, &sub.col_up);
        add(k, 9, rows.len() as u64);
        let mut v = vec![(sm("fixed"), nfix as f64), (sm("ranged"), nrange as f64), (sm("rows"), rows.len() as f64)];
        if rp.is_some() {
            v.push((sm("also-rows"), nalso as f64));
            v.push((sm("lcg-only"), (nfix + nrange - nalso) as f64));
        }
        sm_add(lab, &v);
        with_rows(sub, rows);
        Front::Go(false)
    }

    /// 前段の探索役を取り出す (根の定義域から作り、持ち続ける。tainted なもの (確かめられない葉を諦めた・LCGSYM の約束が入った) は
    /// 作り直す)。作れなければ (根が伝播で矛盾) `None`。使い終わったら `self.sublcg.eng` に戻すこと
    fn sublcg_take_engine(&mut self) -> Option<super::lcg::Engine> {
        if self.sublcg.dead {
            return None;
        }
        if self.sublcg.eng.as_ref().is_some_and(|e| e.is_tainted()) {
            self.sublcg.eng = None;
        }
        if self.sublcg.eng.is_none() {
            match self.lcg_root_engine() {
                Some(e) => self.sublcg.eng = Some(e),
                None => {
                    self.sublcg.dead = true;
                    return None;
                }
            }
        }
        self.sublcg.eng.take()
    }

    /// 前段の手間の枠 ([`Local::budget`]。まだサブ MIP を測っていなければ、今のサブ MIP の時間の上限の手間と、
    /// この求解がここまでに使った手間の小さい方を目安にする)
    pub(super) fn sublcg_budget(&self) -> f64 {
        self.sublcg.budget(self.sublcg_base())
    }

    /// サブ MIP 1 本の手間の目安 (まだ測っていないときの値): 今のサブ MIP の時間の上限の手間と、この求解がここまでに使った手間の小さい方
    fn sublcg_base(&self) -> f64 {
        let (tl, _) = self.submip_time_limit();
        let spent = (crate::ticks::total() - self.ticks0).max(0.0);
        (tl.max(0.0) * 1e9).min(spent)
    }
}
