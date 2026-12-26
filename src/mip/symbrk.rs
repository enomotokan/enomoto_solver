//! 診断 `ENOMOTO_MIP_SYMBRK_DIAG` (既定は切。解き方は変えない。記録は analysis/acfix_20261226): 再スタートの直前に、その段で増えた整数列の
//! 大域の固定を出どころ (締めた関数の場所) 別に数え、対称性の生成元の軌道で広げたら固定が何列増え、生成元が何個残るかを机上で数える。
//!
//! - 広げてよい根拠: 段の始めの問題 p (対称性の行・再スタートで渡したカットの行も含む) で生成元 g が成り立ち、固定 f が p の行・境界・目的と
//!   打ち切り値だけから出たなら、g(f) も同じに出る (g は p を p に写し、目的も変えない)。p の行に対称性の行があっても、g が p で成り立つ限り同じ。
//! - 広げてはいけない固定: p の行に出ない対称性の処理 (木の軌道固定・オービトープの伝播) に頼ったもの。木に入った後 (ノード数 > 0) の固定は
//!   頼ったかを区別できないので、全部こちらに数える。伝播で決まった固定 (締めた記録のない列) は、その段にこちらの固定が 1 つでもあれば
//!   こちらに数える。他スレッドから届いた固定 (`shared`) も出どころが分からないのでこちらに数える。
//! - 前処理の支配・双対の固定は段の始めの問題 p に入っているので、p で成り立つ生成元には影響しない。
use super::problem::MipProblem;
use std::cell::RefCell;

pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_SYMBRK_DIAG").is_some()
}

struct Rec {
    j: usize,
    upper: bool,
    v: f64,
    at: String,
    unsafe_: bool,
}

thread_local! {
    static LOG: RefCell<Vec<Rec>> = const { RefCell::new(Vec::new()) };
}

/// 大域の締めを 1 つ記録する (`tree` は木に入った後か)
pub(crate) fn note(j: usize, upper: bool, v: f64, at: &std::panic::Location, tree: bool, shared: bool) {
    let f = at.file().rsplit('/').next().unwrap_or("");
    let at = format!("{}{f}:{}", if shared { "shared " } else if tree { "tree " } else { "" }, at.line());
    LOG.with(|l| l.borrow_mut().push(Rec { j, upper, v, at, unsafe_: tree || shared }));
}

fn find(p: &mut [usize], mut x: usize) -> usize {
    while p[x] != x {
        p[x] = p[p[x]];
        x = p[x];
    }
    x
}

/// 再スタートで渡す境界 `lo`・`up` と段の始めの問題 `p` を比べて数える。`sym` は [対称性の行に使った生成元の数, オービトープの数]
pub(crate) fn dump(p: &MipProblem, lo: &[f64], up: &[f64], gens: &[Vec<usize>], sym: [usize; 2], restart: usize, nodes: usize) {
    let t = std::time::Instant::now();
    let n = p.n;
    let held = super::symmetry::verify_generators(p, gens);
    let fixed: Vec<bool> = (0..n).map(|j| p.is_int[j] && p.col_lo[j] < p.col_up[j] && lo[j] == up[j]).collect();
    let (mut src, mut any_unsafe): (Vec<Option<(String, bool)>>, bool) = (vec![None; n], false);
    LOG.with(|l| {
        for r in l.borrow().iter() {
            // 最終の境界を最初に決めた締め
            if fixed[r.j] && src[r.j].is_none() && (if r.upper { r.v < up[r.j] + 0.5 && up[r.j] < p.col_up[r.j] } else { r.v > lo[r.j] - 0.5 && lo[r.j] > p.col_lo[r.j] }) {
                src[r.j] = Some((r.at.clone(), r.unsafe_));
            }
            any_unsafe |= r.unsafe_;
        }
    });
    let label = |j: usize| -> (String, bool) { src[j].clone().unwrap_or_else(|| ("propagation".into(), any_unsafe)) };
    let mut moved = vec![false; n];
    let mut par: Vec<usize> = (0..n).collect();
    for g in &held {
        for j in 0..n {
            if g[j] != j {
                moved[j] = true;
                let (a, b) = (find(&mut par, j), find(&mut par, g[j]));
                par[a] = b;
            }
        }
    }
    // 軌道ごとの、まだ固定していない整数列の数
    let mut open = vec![0usize; n];
    let mut pp = par.clone();
    for j in (0..n).filter(|&j| moved[j] && p.is_int[j] && lo[j] < up[j]) {
        open[find(&mut pp, j)] += 1;
    }
    let mut seen: std::collections::BTreeSet<(String, usize)> = std::collections::BTreeSet::new();
    // 出どころ別: [固定した列, うち生成元が動かす列, その軌道でまだ固定していない列 (広げると増える数。同じ軌道は出どころごとに 1 回)]
    let mut by: std::collections::BTreeMap<(bool, String), [usize; 3]> = std::collections::BTreeMap::new();
    for j in (0..n).filter(|&j| fixed[j]) {
        let (s, u) = label(j);
        let r = find(&mut pp, j);
        let ext = if moved[j] && seen.insert((s.clone(), r)) { open[r] } else { 0 };
        let e = by.entry((u, s)).or_default();
        e[2] += ext;
        e[0] += 1;
        e[1] += usize::from(moved[j]);
    }
    let count = |l: &[f64], u: &[f64]| (0..n).filter(|&j| p.is_int[j] && p.col_lo[j] < p.col_up[j] && l[j] == u[j]).count();
    // 生成元が残るか (境界だけの確かめ。行は p のまま)
    let keep = |l: &[f64], u: &[f64]| held.iter().filter(|g| (0..n).all(|j| l[j] == l[g[j]] && u[j] == u[g[j]])).count();
    // 軌道で閉じる: `all` が偽なら、広げてよい固定だけを広げる。(下限, 上限, 上下が越えた列の数)
    let close = |all: bool| -> (Vec<f64>, Vec<f64>, usize) {
        let (mut ol, mut ou) = (vec![f64::NEG_INFINITY; n], vec![f64::INFINITY; n]);
        let mut pp = par.clone();
        for j in (0..n).filter(|&j| moved[j] && fixed[j] && (all || !label(j).1)) {
            let r = find(&mut pp, j);
            ol[r] = ol[r].max(lo[j]);
            ou[r] = ou[r].min(up[j]);
        }
        let (mut l2, mut u2, mut clash) = (lo.to_vec(), up.to_vec(), 0);
        for j in (0..n).filter(|&j| moved[j]) {
            let r = find(&mut pp, j);
            let (a, b) = (l2[j].max(ol[r]), u2[j].min(ou[r]));
            if a > b {
                clash += 1;
            } else {
                (l2[j], u2[j]) = (a, b);
            }
        }
        (l2, u2, clash)
    };
    let (s, a) = (close(false), close(true));
    eprintln!(
        "MIP: SYMBRK restart {restart} (nodes {nodes}): generators {} (hold at the start of the stage {}), generators of symmetry rows {}, orbitopes {}, moved columns {}; fixed integer columns {} (moved {}); generators left {}; extended (safe sources) +{} columns, clash {}, generators left {}; extended (all sources) +{} columns, clash {}, generators left {} ({:.3}s)",
        gens.len(),
        held.len(),
        sym[0],
        sym[1],
        moved.iter().filter(|&&m| m).count(),
        fixed.iter().filter(|&&f| f).count(),
        (0..n).filter(|&j| fixed[j] && moved[j]).count(),
        keep(lo, up),
        count(&s.0, &s.1) - count(lo, up),
        s.2,
        keep(&s.0, &s.1),
        count(&a.0, &a.1) - count(lo, up),
        a.2,
        keep(&a.0, &a.1),
        t.elapsed().as_secs_f64()
    );
    for ((u, k), c) in &by {
        eprintln!("MIP: SYMBRK   source {k}: {} columns (moved {}, unfixed in their orbits {}) {}", c[0], c[1], c[2], if *u { "unsafe" } else { "safe" });
    }
    // 崩れた生成元ごとに、境界が像と食い違う列の数と、その固定の出どころ
    for (k, g) in held.iter().enumerate() {
        let mut c: std::collections::BTreeMap<String, usize> = std::collections::BTreeMap::new();
        let (mut bad, mut ex) = (0, Vec::new());
        for j in (0..n).filter(|&j| g[j] != j && (lo[j] != lo[g[j]] || up[j] != up[g[j]])) {
            bad += 1;
            for q in [j, g[j]] {
                if fixed[q] {
                    *c.entry(label(q).0).or_default() += 1;
                }
            }
            if ex.len() < 3 {
                ex.push((j, lo[j], up[j], g[j], lo[g[j]], up[g[j]]));
            }
        }
        if bad > 0 {
            eprintln!("MIP: SYMBRK   generator {k} broken at {bad} of {} moved columns, sources {c:?}, examples (column, bounds, image, bounds) {ex:?}", (0..n).filter(|&j| g[j] != j).count());
        }
    }
    LOG.with(|l| l.borrow_mut().clear());
}

/// 再スタートで渡す問題 `q` で成り立つ生成元の数を、そのまま・段の始めの問題 `p` にない行 (カットなど) を除いた形・`p` の行と `q` の境界の形で数える
pub(crate) fn passed(p: &MipProblem, q: &MipProblem, gens: &[Vec<usize>]) {
    let v = |rows: Vec<Vec<(usize, f64)>>, a: Vec<f64>, b: Vec<f64>| {
        let r = MipProblem::from_rows(q.col_lo.clone(), q.col_up.clone(), q.cost.clone(), q.offset, q.sense_sign, q.is_int.clone(), rows, a, b);
        super::symmetry::verify_generators(&r, gens).len()
    };
    let m0 = p.m.min(q.m);
    let all = super::symmetry::verify_generators(q, gens).len();
    let head = v((0..m0).map(|i| q.rows[i].clone()).collect(), q.row_lo[..m0].to_vec(), q.row_up[..m0].to_vec());
    let rows = v((0..p.m).map(|i| p.rows[i].clone()).collect(), p.row_lo.clone(), p.row_up.clone());
    eprintln!("MIP: SYMBRK passed problem: rows {} -> {}; generators {}: hold {all}, without the added rows {head}, with the rows of the stage {rows}", p.m, q.m, gens.len());
}
