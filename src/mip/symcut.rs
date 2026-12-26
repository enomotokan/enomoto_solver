//! 試作 `ENOMOTO_MIP_SYMCUT` (既定は切、`1` で使う。analysis/memtree_20261224 の 5.28 節): 再スタートで問題の行にして渡したカットのせいで、
//! orbital fixing の生成元が確かめ直し ([`super::sym_of_reverify`]) で落ちるのを防ぐ。
//!
//! 理屈: 解いていた問題 P0 の「打ち切り値より良い実行可能解の集合」を F(P0) とする。生成元 g が F(P0) を自分に写すなら、カットの行を足し、
//! 推論で境界を締めた再スタートの問題 P でも F(P) = F(P0) なので g は F(P) を自分に写す (カットの行や境界が対称でなくてもよい)。
//! 前処理の後の問題 Q は、F(Q) = (F(P) ∩ Q の境界 ∩ 前処理が作った・変えた行) から消した列を除いたもの。よって次が全部成り立てば
//! g は F(Q) を自分に写す:
//! 1. Q の列の目的・境界・整数性が g で変わらない (支配・双対の固定で片側だけ締まった所はここで落ちる)
//! 2. P にそのままある行 (側が P と同じか緩い) 以外の、g が動かす列に触れる行 r について、g(r) も Q にある
//! 3. 前処理が消した・意味を変えた列 (後処理の段に出る列) を g が動かさない
//!
//! カットや締めが対称性を崩す推論に頼っていれば F(P) = F(P0) が言えない。そこで、外側の求解がまだ一度も木に入っていない再スタートで、オービトープも lex の行もなく、
//! 生成元が P0 で確かめられている (か、前の再スタートでこの確かめを通った) ときだけ使う ([`arm`])。
use super::problem::MipProblem;
use super::symmetry::row_hash;
use crate::fixhash::{HashMap, HashSet};
use crate::presolve::PostsolveStep;
use std::cell::RefCell;

pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_SYMCUT").is_some_and(|v| !matches!(v, "" | "0" | "off"))
}

thread_local! {
    /// 次の再スタートで使ってよい生成元 (`SYM_OF_GENS` の順の印と、列の数)
    static ARMED: RefCell<Option<(usize, Vec<bool>)>> = const { RefCell::new(None) };
    /// 前の再スタートでこの確かめを通った生成元 (今の問題の行では普通の確かめを通らない)
    static PASSED: RefCell<Vec<Vec<usize>>> = const { RefCell::new(Vec::new()) };
    /// 外側の求解の始めから一度でも木に入ったか。段ごとのノード数だけでは足りない: 木からの再スタートの次の段はノード 0 で始まるが、
    /// 木の軌道固定に頼った固定・節・カットを引き継いでいるかもしれない (Eug の指摘)
    static TREE: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// 控えを空にする (外側の最初の求解の始めと終わり)
pub(crate) fn reset() {
    ARMED.with(|a| *a.borrow_mut() = None);
    PASSED.with(|a| a.borrow_mut().clear());
    TREE.with(|t| t.set(false));
}

/// 対称性の扱いを変える試作の札 (前提を崩しうるので、入っているときは使わない)
fn other_sym_flags() -> bool {
    let set = |v: Option<&str>| v.is_some_and(|v| !matches!(v, "" | "0" | "off"));
    set(env_str!("ENOMOTO_MIP_SYMDYN")) || set(env_str!("ENOMOTO_MIP_LCGSYM")) || set(env_str!("ENOMOTO_MIP_SUBB_SYM")) || set(env_str!("ENOMOTO_MIP_ORBITOPE_REASON"))
}

/// 再スタートの直前に呼ぶ。`p` は解いていた問題、`root` は木に入る前か
pub(crate) fn arm(p: &MipProblem, root: bool) {
    ARMED.with(|a| *a.borrow_mut() = None);
    TREE.with(|t| t.set(t.get() || !root));
    let some = |t: &'static std::thread::LocalKey<RefCell<Option<std::rc::Rc<Vec<Vec<usize>>>>>>| t.with(|t| t.borrow().clone()).filter(|g| !g.is_empty());
    let orb = super::ORBITOPES.with(|t| t.borrow().as_ref().is_some_and(|o| !o.is_empty()));
    let Some(gens) = some(&super::SYM_OF_GENS) else { return };
    if !on() || TREE.with(|t| t.get()) || other_sym_flags() || orb || some(&super::SYM_LEX_GENS).is_some() || super::clrsym::applied() {
        return;
    }
    let ok: Vec<bool> = PASSED.with(|q| {
        let q = q.borrow();
        gens.iter().map(|g| q.contains(g) || !super::symmetry::verify_generators(p, std::slice::from_ref(g)).is_empty()).collect()
    });
    ARMED.with(|a| *a.borrow_mut() = Some((p.n, ok)));
}

/// 行を比べる鍵: 固定の列を除いて (`fixed` が値を返す列)、いちばん小さい番号の係数を 1 にした係数の並び。返りは (鍵, 下側, 上側)
fn key(row: &[(usize, f64)], lo: f64, up: f64, fixed: impl Fn(usize) -> Option<f64>) -> Option<(Vec<(u32, i64)>, f64, f64)> {
    let mut c = 0.0;
    let mut r: Vec<(usize, f64)> = Vec::with_capacity(row.len());
    for &(j, a) in row {
        match fixed(j) {
            Some(v) => c += a * v,
            None => r.push((j, a)),
        }
    }
    r.sort_unstable_by_key(|t| t.0);
    let s = r.first()?.1;
    let q: Option<Vec<(u32, i64)>> = r
        .iter()
        .map(|&(j, a)| {
            let v = a / s * 1e9;
            (v.abs() < 9e18).then(|| (j as u32, v.round() as i64))
        })
        .collect();
    let (l, u) = ((lo - c) / s, (up - c) / s);
    Some(if s > 0.0 { (q?, l, u) } else { (q?, u, l) })
}

/// 前処理の後の問題 `q` で使い続けてよい生成元の印 (`gens` の順)。`p` は前処理に渡した再スタートの問題、`d` は列の尺度 (空なら 1)、
/// `post` は後処理の段。使えないときは `None`。返りの 2 つ目は疑う行の数
pub(crate) fn holds(p: &MipProblem, q: &MipProblem, post: &[PostsolveStep], d: &[f64], gens: &[Vec<usize>]) -> Option<(Vec<bool>, usize)> {
    let (n, ok) = ARMED.with(|a| a.borrow_mut().take())?;
    if n != p.n || q.n != n || ok.len() != gens.len() || gens.iter().any(|g| g.len() != n) {
        return None;
    }
    let mut gone = vec![false; n];
    for s in post {
        for j in s.cols() {
            gone[j] = true;
        }
    }
    let fixed = |j: usize| (q.col_lo[j] == q.col_up[j]).then_some(q.col_lo[j]);
    let sc = |j: usize| d.get(j).copied().unwrap_or(1.0);
    // P の行 (消した列を含む行は比べられないので入れない)。同じ係数の行は、いちばんきつい側を持つ
    let mut known: HashMap<Vec<(u32, i64)>, (f64, f64)> = HashMap::default();
    let mut tmp: Vec<(usize, f64)> = Vec::new();
    for i in 0..p.m {
        if p.rows[i].iter().any(|&(j, _)| gone[j]) {
            continue;
        }
        tmp.clear();
        tmp.extend(p.rows[i].iter().map(|&(j, a)| (j, a * sc(j))));
        if let Some((k, l, u)) = key(&tmp, p.row_lo[i], p.row_up[i], fixed) {
            let e = known.entry(k).or_insert((f64::NEG_INFINITY, f64::INFINITY));
            *e = (e.0.max(l), e.1.min(u));
        }
    }
    let tol = |b: f64| 1e-9 * (1.0 + b.abs());
    let mut all: HashSet<u64> = HashSet::default();
    let mut sus: Vec<usize> = Vec::new();
    for i in 0..q.m {
        tmp.clear();
        tmp.extend_from_slice(&q.rows[i]);
        all.insert(row_hash(q.row_lo[i], q.row_up[i], &mut tmp));
        let same = match key(&q.rows[i], q.row_lo[i], q.row_up[i], fixed) {
            None => true, // 自由な列のない行は境界の確かめで足りる
            Some((k, l, u)) => known.get(&k).is_some_and(|&(kl, ku)| (l == f64::NEG_INFINITY || l <= kl + tol(l)) && (u == f64::INFINITY || u >= ku - tol(u))),
        };
        if !same {
            sus.push(i);
        }
    }
    let good = |g: &Vec<usize>| {
        (0..n).all(|j| {
            let k = g[j];
            k == j || !gone[j] && q.cost[j] == q.cost[k] && q.col_lo[j] == q.col_lo[k] && q.col_up[j] == q.col_up[k] && q.is_int[j] == q.is_int[k]
        }) && sus.iter().all(|&i| {
            if q.rows[i].iter().all(|&(j, _)| g[j] == j) {
                return true;
            }
            let mut r: Vec<(usize, f64)> = q.rows[i].iter().map(|&(j, a)| (g[j], a)).collect();
            all.contains(&row_hash(q.row_lo[i], q.row_up[i], &mut r))
        })
    };
    Some((gens.iter().zip(&ok).map(|(g, &o)| o && good(g)).collect(), sus.len()))
}

/// この確かめで残した生成元を、次の再スタートのために覚える
pub(crate) fn note(gens: Vec<Vec<usize>>) {
    PASSED.with(|q| *q.borrow_mut() = gens);
}

#[cfg(test)]
mod tests {
    use super::*;

    fn prob(up: Vec<f64>, rows: Vec<(Vec<(usize, f64)>, f64)>) -> MipProblem {
        let n = up.len();
        let (r, b): (Vec<_>, Vec<_>) = rows.into_iter().unzip();
        MipProblem::from_rows(vec![0.0; n], up, vec![-1.0; n], 0.0, 1.0, vec![true; n], r, vec![f64::NEG_INFINITY; b.len()], b)
    }

    fn check(p: &MipProblem, q: &MipProblem, post: &[PostsolveStep]) -> bool {
        ARMED.with(|a| *a.borrow_mut() = Some((p.n, vec![true])));
        holds(p, q, post, &[], &[vec![1, 0, 2]]).unwrap().0[0]
    }

    #[test]
    fn carried_cuts_do_not_drop_a_generator() {
        let base = (vec![(0, 2.0), (1, 2.0), (2, 3.0)], 4.0);
        let cut = (vec![(0, 1.0), (2, 1.0)], 1.0);
        let p = prob(vec![1.0; 3], vec![base.clone(), cut.clone()]);
        // 片側だけのカットは P にそのままあるので構わない。比例した行・緩めた行も同じ
        assert!(super::super::symmetry::verify_generators(&p, &[vec![1, 0, 2]]).is_empty());
        assert!(check(&p, &p, &[]));
        assert!(check(&p, &prob(vec![1.0; 3], vec![base.clone(), (vec![(0, 2.0), (2, 2.0)], 3.0)]), &[]));
        // 元の行がカットに支配されて消えても、集合は同じ
        assert!(check(&p, &prob(vec![1.0; 3], vec![cut.clone()]), &[]));
        // 前処理が作った片側だけの行・きつくした行・片側だけの固定は落とす
        assert!(!check(&p, &prob(vec![1.0; 3], vec![base.clone(), (vec![(0, 1.0), (1, -1.0)], 0.0)]), &[]));
        assert!(!check(&p, &prob(vec![1.0; 3], vec![base.clone(), (cut.0.clone(), 0.0)]), &[]));
        assert!(!check(&p, &prob(vec![0.0, 1.0, 1.0], vec![base.clone(), cut.clone()]), &[]));
        // 前処理が作った対称な行の組は構わない
        let pair = vec![(vec![(0, 1.0), (2, -1.0)], 0.0), (vec![(1, 1.0), (2, -1.0)], 0.0)];
        assert!(check(&p, &prob(vec![1.0; 3], [vec![base.clone(), cut], pair].concat()), &[]));
    }

    /// 一度木に入ったら、その後の段がノード 0 でも使わない
    #[test]
    fn not_armed_after_the_tree() {
        reset();
        TREE.with(|t| assert!(!t.get()));
        let p = prob(vec![1.0; 2], vec![(vec![(0, 1.0), (1, 1.0)], 1.0)]);
        arm(&p, false);
        arm(&p, true);
        TREE.with(|t| assert!(t.get()));
        reset();
        TREE.with(|t| assert!(!t.get()));
    }

    #[test]
    fn eliminated_columns_drop_the_generator() {
        use crate::presolve::parallelcols::Substitution;
        let p = prob(vec![1.0; 3], vec![(vec![(0, 2.0), (1, 2.0), (2, 3.0)], 4.0)]);
        let post = [PostsolveStep::ParallelCol(Substitution { var: 2, kept: 0, s: 1.0, var_lb: 0.0, var_ub: 1.0, kept_lb: 0.0 })];
        assert!(check(&p, &p, &[]));
        assert!(!check(&p, &p, &post));
    }
}
