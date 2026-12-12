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
//! - `s`: 前段で解が出たらサブ MIP を解かない (既定は解く)
//! - `l`: 軽い腕 (HEAD5 経由の利用者の承認、12/12)。RINS・RENS・ALNS の呼び出しごとに、同じ固定で次の 4 つの腕から 1 つを
//!   「暫定解の改善 ÷ 手間」の Thompson 抽出 ([`super::gapalloc::ShareAlloc`]、腕の種類ごと) で選ぶ。決め打ちのしきい値は置かない。
//!   - `heavy`: 今の形 (前段の LCG → サブ MIP)
//!   - `light-fj`・`light-lm`: 固定を仮定にした LCG の伝播 → 締めた範囲で FJ か Local-MIP (LP なし、[`Light`]、
//!     Fd1i の [`super::proprepair::repair`])。暫定解から始め、打ち切り値より刻み 1 つ良い目的に締める
//!   - `chain`: 軽い腕 (FJ) で解が出たら、その解と暫定解の一致する整数列を固めた狭い近傍でサブ MIP を 1 回回す
//!   暫定解がない間は `heavy` だけ。軽い腕は配分の口 ([`super::gapalloc::Solve`]) の形で書き、EwwjY の配分に差せる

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
    has('r') || has('n') || has('a')
}

/// 呼び手の名前 (`heur_label`) から腕を決める (0 = RINS、1 = RENS、2 = ALNS)。前段を回さない腕なら `None`
pub(super) fn kind(label: &str) -> Option<usize> {
    let k = if label.contains("ALNS") {
        2
    } else if label.contains("RINS") {
        0
    } else if label.contains("RENS") {
        1
    } else {
        return None;
    };
    has(['r', 'n', 'a'][k]).then_some(k)
}

pub(super) const KINDS: [&str; 3] = ["RINS", "RENS", "ALNS"];

/// 数え (腕ごと、全スレッドの和)
pub(super) const N_STAT: usize = 22;
/// 0 呼び出し、1 仮定なし (飛ばした)、2 前段で解 (修理なし)、3 修理で救った (修理の後に解)、4 近傍が空 (core が空)、
/// 5 サブ MIP に渡した、6 修理の回数 (core を外した回)、7 外した固定の列の数、8 渡した締め (境界)、9 渡した行、
/// 10 前段の手間 (千手間 = 1e3 手間)、11 渡したサブ MIP が解を出した、12 前段の壁時計 (ミリ秒)、
/// 13 学んだ節の単位伝播で近傍に点がないと分かった (サブ MIP を解かない)、
/// 14〜17 腕 (`l`) を選んだ回数 (heavy, light-fj, light-lm, chain)、18〜21 その腕で暫定解が良くなった回数
pub(super) const STAT_NAMES: [&str; N_STAT] = [
    "calls", "no-assumption", "sat", "repaired", "empty", "passed", "repairs", "unfixed", "tightened", "rows", "kticks", "sub-found", "ms", "clause-empty",
    "pick-heavy", "pick-fj", "pick-lm", "pick-chain", "win-heavy", "win-fj", "win-lm", "win-chain",
];

/// 腕 (`l`) の名前と番号
pub(super) const ARMS: [&str; 4] = ["heavy", "light-fj", "light-lm", "chain"];
pub(super) const A_HEAVY: usize = 0;
pub(super) const A_FJ: usize = 1;
pub(super) const A_LM: usize = 2;
pub(super) const A_CHAIN: usize = 3;

static STATS: [[AtomicU64; N_STAT]; 3] = [const { [const { AtomicU64::new(0) }; N_STAT] }; 3];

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
}

/// 全スレッドの合計を標準エラーに出す (外側の求解の終わり、試作を付けた回だけ)
pub(super) fn summary() {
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
    /// 腕の選び (`l`、腕の種類 RINS・RENS・ALNS ごと)
    pub(super) alloc: [Option<super::gapalloc::ShareAlloc>; 3],
    /// 軽い腕を回した回数 (乱数の種)
    pub(super) light_n: u64,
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

/// 軽い腕: 固定を仮定にした LCG の伝播 → 締めた範囲で FJ か Local-MIP (配分の口の「解き方」、EwwjY の [`super::gapalloc::Solve`])
pub(super) struct Light(pub super::proprepair::Fill);

impl super::gapalloc::Solve for Light {
    fn name(&self) -> &'static str {
        match self.0 {
            super::proprepair::Fill::Fj => "SUBLCG-light-fj",
            super::proprepair::Fill::Lm => "SUBLCG-light-lm",
        }
    }

    fn solve(&mut self, ctx: &super::gapalloc::Ctx, lcg: &mut dyn FnMut(&[super::conflict_pool::Lit], f64, bool) -> super::lcgprimal::UnderRes) -> super::gapalloc::Res {
        let p = ctx.p;
        let Some((_, x)) = ctx.inc.filter(|(_, x)| x.len() == p.n) else { return super::gapalloc::Res::default() };
        // 固定しない列は全部 FJ・Local-MIP が動かす
        let mut fixed = vec![false; p.n];
        for &(j, _, _) in ctx.fix {
            fixed[j] = true;
        }
        let free: Vec<usize> = (0..p.n).filter(|&j| !fixed[j]).collect();
        let ask = super::proprepair::Ask { lo: ctx.lo, up: ctx.up, fix: ctx.fix, free: &free, u: ctx.u, start: x };
        let o = super::proprepair::repair(p, &ask, self.0, ctx.work, ctx.seed, ctx.stop, lcg);
        let mut r = super::gapalloc::Res { sol: o.sol, ticks: o.ticks, ..Default::default() };
        match o.prop {
            // 仮定なしで矛盾: 打ち切り値より良い解はどこにもない
            super::proprepair::Prop::Closed => r.no_better = true,
            // 核: この近傍 (の一部の固定) の中に打ち切り値より良い解はない。核そのものが「同時には成り立たない」節 (Below(U))
            super::proprepair::Prop::Core(core) => {
                r.no_better = true;
                if !core.is_empty() {
                    r.clauses = Some(super::conflict_pool::HeurClauses { cl: vec![core], lbd: Vec::new(), u: ctx.u - p.offset, who: "SUBLCG" });
                }
            }
            _ => {}
        }
        r
    }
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

/// 前段の答え ([`super::solver::Solver::sublcg_front`])
pub(super) enum Front {
    /// サブ MIP を解かずにこの答えを返す
    Done(Option<(super::solver::MipStatus, bool)>),
    /// (直した) サブ MIP を解く。前段で解が出たか
    Go(bool),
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
        if !rows.is_empty() {
            add(k, 9, rows.len() as u64);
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
        Front::Go(sat)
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

    /// 前段・軽い腕の手間の枠 ([`Local::budget`]。まだサブ MIP を測っていなければ、今のサブ MIP の時間の上限の手間と、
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

    /// 軽い腕の手間の枠: 重い腕の 1 回の手間の見込み (前段の枠 + サブ MIP 1 本の手間の平均) と同じ。同じ手間の尺度で腕を比べる
    /// (決め打ちの比を置かない。軽い腕が速く済めば、そのぶん手間あたりの成果が高く出る)
    pub(super) fn sublcg_light_work(&self) -> f64 {
        let base = self.sublcg_base();
        self.sublcg.budget(base) + self.sublcg.sub_avg(base)
    }

    /// 腕を選ぶ (`l`。暫定解がない間は `heavy` だけ)。選んだ回数を数える
    pub(super) fn sublcg_pick(&mut self, k: usize) -> usize {
        if !has('l') {
            return A_HEAVY;
        }
        let inc = self.incumbent.is_some();
        let w = super::gapalloc::gap(self.incumbent.as_ref().map(|(z, _)| *z), self.global_lower_bound());
        let seed = self.rng ^ 0x5355_424C_4347_0000 ^ k as u64;
        let a = self.sublcg.alloc[k].get_or_insert_with(|| super::gapalloc::ShareAlloc::new(ARMS.len(), seed));
        let arm = a.pick(&[true, inc, inc, inc], w);
        add(k, 14 + arm, 1);
        arm
    }

    /// 腕の 1 回の成果を記録する: 暫定解の改善の相対の量 (前 `z0`・後の暫定解) と手間
    pub(super) fn sublcg_note(&mut self, k: usize, arm: usize, z0: Option<f64>, tk: f64) {
        if !has('l') {
            return;
        }
        let z1 = self.incumbent.as_ref().map(|(z, _)| *z);
        let off = self.p.offset;
        let r = match (z0, z1) {
            (None, Some(_)) => 1.0,
            (Some(a), Some(b)) => super::lcgprimal::rel_imp(a - off, b - off),
            _ => 0.0,
        };
        if r > 0.0 {
            add(k, 18 + arm, 1);
        }
        if let Some(a) = self.sublcg.alloc[k].as_mut() {
            a.note(arm, r, tk);
        }
    }

    /// 軽い腕を 1 回回す ([`Light`])。`sub` の固定 (大域の境界より締めた列の範囲) を近傍にする。解は木の受け入れの道に渡す。
    /// 戻り値は (受け入れた解、近傍に良い解はないと示したか)
    pub(super) fn sublcg_light(&mut self, sub: &super::problem::MipProblem, fill: super::proprepair::Fill, work: f64) -> (Option<Vec<f64>>, bool) {
        use super::gapalloc::Solve;
        let p = self.p;
        let Some(x) = self.incumbent.as_ref().map(|(_, x)| x.clone()) else { return (None, false) };
        let zx = p.objective(&x);
        let (glo, gup) = (self.dom.global_lo.clone(), self.dom.global_up.clone());
        let fix: Vec<(usize, f64, f64)> =
            (0..p.n).filter(|&j| sub.col_lo[j] > glo[j] + 1e-9 || sub.col_up[j] < gup[j] - 1e-9).map(|j| (j, sub.col_lo[j], sub.col_up[j])).collect();
        let Some(mut eng) = self.sublcg_take_engine() else { return (None, false) };
        let u = self.prune_limit();
        // 手間の枠で止める。壁時計は枠の秒の 10 倍の安全網 (前段と同じ)
        let secs_cap = self.secs_left().min(work * 1e-8).max(1e-3);
        let _lx = crate::ticks::lcg_extra_guard(true);
        self.sublcg.light_n += 1;
        let seed = self.rng ^ self.sublcg.light_n.wrapping_mul(0x9E37_79B9_7F4A_7C15);
        let ctx = super::gapalloc::Ctx { p, lo: &glo, up: &gup, inc: Some((zx, &x)), fix: &fix, u, work, seed, stop: None };
        let res = Light(fill).solve(&ctx, &mut |assum: &[super::conflict_pool::Lit], bt: f64, only: bool| {
            eng.set_assume_only(only);
            self.lcg_heur_mark = true;
            let (uu, _) = self.lcg_engine_run_under(&mut eng, bt, secs_cap, u64::MAX, assum);
            let uu = super::lcgprimal::untaint(uu, super::lcgprimal::taint_guard() && eng.is_tainted());
            self.lcg_heur_mark = false;
            eng.set_assume_only(false);
            let b = eng.take_under_bounds();
            (uu, if only { b } else { None })
        });
        self.sublcg.eng = Some(eng);
        if let Some(h) = res.clauses {
            self.give_heur_clauses(h);
        }
        let sol = res.sol.filter(|y| p.is_feasible(y, 1e-6));
        if let Some(y) = sol.as_ref() {
            let _ = self.try_incumbent(y.clone());
        }
        (sol, res.no_better)
    }
}
