//! 控えの漏れの回帰試験 (analysis/leakaudit_20261228、HEAD5 の依頼 2。各入口 100 組、数秒): 同じ列で行・目的だけ違う小問題を同じスレッドで続けて解いても、
//! 前の問題の控え (thread_local・求解ごとの欄) が次の問題の答えを変えないこと。総当たりの最適値と比べる。
//! 入口は 3 つ: 価格付けと同じ入れ子の求解 ([`super::solver::solve_exact_isolated`])、サブ MIP の形の [`super::solve_problem`]、
//! 一番外の [`super::solve_mip`] と同じ既定の params の [`super::solve_problem`]。

use super::problem::MipProblem;
use super::solver::{MipParams, MipStatus};

const INF: f64 = f64::INFINITY;

/// 小さな乱数 (xorshift)
struct Rng(u64);
impl Rng {
    fn next(&mut self) -> u64 {
        self.0 ^= self.0 << 13;
        self.0 ^= self.0 >> 7;
        self.0 ^= self.0 << 17;
        self.0
    }
    fn below(&mut self, k: u64) -> u64 {
        self.next() % k
    }
}

/// 列 `n` 本 (0-1 列) の上に、行 `m` 本と目的を作る。行は 2〜3 列の詰め込み (Σ x ≤ 1。プロービングが衝突の組を見つけ、固定はしない形) と
/// 係数つきのナップサック (Σ a x ≤ b) を混ぜる。目的は最小化で、費用は負 (多く立てるほど良い)
fn make(r: &mut Rng, n: usize, m: usize) -> MipProblem {
    let mut rows = Vec::new();
    let (mut lo, mut up) = (Vec::new(), Vec::new());
    for _ in 0..m {
        if r.below(3) < 2 {
            let k = 2 + r.below(2) as usize;
            let mut cols: Vec<usize> = Vec::new();
            while cols.len() < k {
                let j = r.below(n as u64) as usize;
                if !cols.contains(&j) {
                    cols.push(j);
                }
            }
            cols.sort();
            rows.push(cols.iter().map(|&j| (j, 1.0)).collect::<Vec<_>>());
            lo.push(-INF);
            up.push(1.0);
        } else {
            let mut row: Vec<(usize, f64)> = Vec::new();
            for j in 0..n {
                if r.below(2) == 0 {
                    row.push((j, 1.0 + r.below(5) as f64));
                }
            }
            if row.is_empty() {
                row.push((r.below(n as u64) as usize, 1.0));
            }
            let s: f64 = row.iter().map(|e| e.1).sum();
            lo.push(-INF);
            up.push((s / 2.0).floor().max(1.0));
            rows.push(row);
        }
    }
    let cost: Vec<f64> = (0..n).map(|_| -(1.0 + r.below(9) as f64)).collect();
    MipProblem::from_rows(vec![0.0; n], vec![1.0; n], cost, 0.0, 1.0, vec![true; n], rows, lo, up)
}

/// 総当たりの最適値 (実行可能な点がなければ +inf)
fn brute(p: &MipProblem) -> f64 {
    let n = p.n;
    let mut best = INF;
    for s in 0u32..(1u32 << n) {
        let x: Vec<f64> = (0..n).map(|j| ((s >> j) & 1) as f64).collect();
        if p.is_feasible(&x, 1e-9) {
            best = best.min((0..n).map(|j| p.cost[j] * x[j]).sum::<f64>());
        }
    }
    best
}

/// 入口 `entry` で 1 問を解く
fn solve_on(entry: u8, q: &MipProblem) -> super::solver::MipResult {
    match entry {
        0 => super::solver::solve_exact_isolated(q, MipParams { rel_gap: 0.0, ..MipParams::submip_base(60.0, u64::MAX, 1) }, true),
        1 => super::solve_problem(q, MipParams { rel_gap: 0.0, ..MipParams::submip_base(60.0, u64::MAX, 1) }, true),
        _ => super::solve_problem(q, MipParams { time_limit: 60.0, ..MipParams::default() }, true),
    }
}

/// 1 つの入口で、組 (A, B) を同じスレッドで A → B の順に解き、B の答えを総当たりと比べる。食い違った組の数を返す
fn run(entry: u8, pairs: usize, seed: u64) -> usize {
    let mut r = Rng(seed);
    let mut bad = 0;
    for t in 0..pairs {
        let n = 10 + r.below(5) as usize;
        let ma = 4 + r.below(8) as usize;
        let a = make(&mut r, n, ma);
        let mb = 4 + r.below(8) as usize;
        let b = make(&mut r, n, mb);
        let solve = |q: &MipProblem| solve_on(entry, q);
        let _ = solve(&a);
        let rb = solve(&b);
        let want = brute(&b);
        let got = match rb.status {
            MipStatus::Optimal => rb.objective.unwrap_or(INF),
            MipStatus::Infeasible => INF,
            _ => continue,
        };
        let same = (want.is_infinite() && got.is_infinite()) || (want - got).abs() <= 1e-6 * want.abs().max(1.0);
        if !same {
            // 新しいスレッドで B だけを解いた値 (控えの漏れなら正しく出る。出なければ漏れ以外の誤り)
            let bb = b.clone();
            let fresh = std::thread::spawn(move || {
                let r = solve_on(entry, &bb);
                if r.status == MipStatus::Optimal { r.objective.unwrap_or(INF) } else { INF }
            })
            .join()
            .unwrap();
            bad += 1;
            eprintln!("LEAKTEST entry {entry} pair {t}: got {got} want {want} fresh {fresh}");
        }
    }
    bad
}

/// 価格付けと同じ入れ子の求解の入口 (`solve_exact_isolated`): 先端の誤答 (PRB_LAST が行を見ずに前の問題の衝突の組を渡す) の形
#[test]
fn isolated_solves_do_not_leak_into_the_next_problem() {
    assert_eq!(run(0, 100, 0x9e3779b97f4a7c15), 0);
}

/// サブ MIP の形 (`submip` が真) で `solve_problem` を続けて呼ぶ
#[test]
fn submip_solves_do_not_leak_into_the_next_problem() {
    assert_eq!(run(1, 100, 0x2545f4914f6cdd1d), 0);
}

/// 既定の params (一番外と同じ) で `solve_problem` を続けて呼ぶ (主の始めの片付けが効くこと)
#[test]
fn outer_solves_do_not_leak_into_the_next_problem() {
    assert_eq!(run(2, 100, 0x5851f42d4c957f2d), 0);
}
