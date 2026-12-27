//! 試作 `ENOMOTO_MIP_LINPRE` (既定オフ、2026-12-09、親の依頼・利用者の承認、analysis/linlearn_20261207 の 23 節〜):
//! 前処理の LCG ([`super::prelcg`]) の探索役が学んだ線形の行 ([`super::linlearn`]) を前処理と根に返す。
//!
//! - 返すのは、打ち切り値 (目的の上界) に頼らずに学んだ行だけ ([`super::linlearn::LinPool::feas_rows`])。
//!   前処理の LCG は、解がない間は実行可能性だけで探し、解が出ると打ち切り値で探す。打ち切り値で探す間と、溜めの節が打ち切り値に頼る間に
//!   学んだ行には印を付け、返さない (`obj_dep`。打ち切り値に頼る行は暫定解より良い解についてだけ正しく、前処理には使えない)。
//!   印のない行は、元の行と列の境界・整数性から導いた行なので、前処理の今の問題のどの整数解も満たす。
//!   再スタートの後の求解 (前の求解の節を持ち込む `Z`) では返さない。
//! - 値 (文字を含めば入る。`1` は `ab`):
//!   - `a`: 前処理の LCG の各回の終わりに、学んだ行が元の片側の不等式の行を支配する (同じ列で、その範囲の境界の箱の上で学んだ行から元の行が
//!     出る) なら、元の行を学んだ行に置き換える ([`replace`]。係数の締めと同じ働き)。置き換えたら前処理をかけ直す。
//!     学んだ行はどの整数解も満たし、元の行は学んだ行から出るので、整数解は変わらない (LP の緩和は締まる)。
//!     等式の行・両側の行は置き換えない (片側だけ締めると形が崩れる。安全な側)。
//!   - `b`: 前処理の終わり (対称性の行を足した後) に残りの行をカットの候補として預け ([`stash_cuts`])、根のカットのループの各ラウンドで、
//!     LP の解が破る行を候補に足す ([`take_cuts`])。選ぶかは既存のカット選択 (効き目・平行度) に任せ、破れの判定はカットの溜めと同じ。
//! - 支配の判定 ([`implies`]): `a' x <= b'` から `a x <= b` が出るのは、ある λ > 0 で max_{箱} (a − λ a') x <= b − λ b' のとき
//!   (a x = λ a' x + (a − λ a') x)。λ は係数の比 a_j / a'_j の中から選ぶ (左辺は λ の凸な区分線形の関数なので、折れ点で最小になる)。
//!   逆向きも出る (同じ行) なら置き換えない。
use super::problem::MipProblem;
use std::sync::atomic::{AtomicU64, Ordering};

fn mode() -> Option<&'static str> {
    env_str!("ENOMOTO_MIP_LINPRE").filter(|v| *v != "0" && *v != "off")
}

/// 切り替えが立っているか
pub(crate) fn on() -> bool {
    mode().is_some()
}

/// 値の文字 (`1` は `ab`)
pub(crate) fn has(c: char) -> bool {
    mode().is_some_and(|v| v.contains(c) || (v.contains('1') && (c == 'a' || c == 'b')))
}

/// 数え: [置き換えを調べた学んだ行, 支配した組, 同じ行で置き換えなかった組, 置き換えた行, 預けた候補, 候補に出した, 選ばれた, 前処理の回,
///        前処理の LCG の解で確かめた行, そのうち解を切った行 (捨てた)]
pub(crate) static ST: [AtomicU64; 10] = [const { AtomicU64::new(0) }; 10];

fn bump(i: usize, k: u64) {
    ST[i].fetch_add(k, Ordering::Relaxed);
}

/// 根のカットの候補 (問題の (列の数, 行の数, 非零の数), 行)
type Stash = ((usize, usize, usize), std::sync::Arc<Vec<(Vec<(usize, f64)>, f64)>>);
static CUTS: crate::solve_id::Slots<Option<Stash>> = crate::solve_id::Slots::new(|| None);

/// 求解の始めに前の求解の物を捨てる
pub(crate) fn reset() {
    *CUTS.lock().unwrap() = None;
    for a in &ST {
        a.store(0, Ordering::Relaxed);
    }
}

/// 数えを 1 行出す (計測用。切り替えが立っているときだけ。`stage` は前処理の終わり `pre` か根のカットのループの終わり `root`)
pub(crate) fn report(stage: &str) {
    if !on() {
        return;
    }
    let v: Vec<u64> = ST.iter().map(|a| a.load(Ordering::Relaxed)).collect();
    eprintln!(
        "LINPRE {stage}: rounds {} rows_checked {} dominating {} same {} replaced {} stashed {} offered {} chosen {} sol_checked {} sol_bad {}",
        v[7], v[0], v[1], v[2], v[3], v[4], v[5], v[6], v[8], v[9]
    );
}

/// 根のカットのループを抜けるときに数えを出す (候補を受け取ったループだけ)
pub(crate) struct RootReport;

impl Drop for RootReport {
    fn drop(&mut self) {
        report("root");
    }
}

/// 候補の印 (`Candidate::sub`。溜めのカットの出どころ `SRC_POOL` の中で、この試作の候補を見分ける)
pub(crate) const SUB: u8 = 200;

/// 箱 (列の境界) の上の `Σ c_j x_j` の最大 (上がない列に正の係数があれば +inf)
fn box_max(p: &MipProblem, c: &[(usize, f64)]) -> f64 {
    let mut s = 0.0;
    for &(j, a) in c {
        if a > 0.0 {
            s += a * p.col_up[j];
        } else if a < 0.0 {
            s += a * p.col_lo[j];
        }
    }
    if s.is_nan() { f64::INFINITY } else { s }
}

/// `a2 x <= b2` から (箱の上で) `a x <= b` が出るかを、λ = a_j / a2_j の候補で調べ、出るなら λ を返す。
/// `a`・`a2` は列の昇順で同じ列の並び (どちらかの係数が 0 の列があってよい)。両方が 0 でない列は同じ符号であること
/// (同じ向きに締まった行だけを見る)。許容は右辺の大きさの 1e-9 (実行可能性の許容誤差より十分小さい)
fn implies(p: &MipProblem, a: &[(usize, f64)], b: f64, a2: &[(usize, f64)], b2: f64) -> Option<f64> {
    let both: Vec<f64> = a.iter().zip(a2).filter(|(&(_, x), &(_, y))| x != 0.0 && y != 0.0).map(|(&(_, x), &(_, y))| x / y).collect();
    if both.is_empty() || both.iter().any(|l| !(l.is_finite() && *l > 0.0)) {
        return None;
    }
    let mut lams = both;
    lams.sort_by(f64::total_cmp);
    lams.dedup();
    // 区分線形の凸な関数の折れ点を全部見る。行が長いときは両端と中央だけ (調べる数を行の長さに比例させる)
    let picks: Vec<f64> = if lams.len() <= 64 { lams.clone() } else { vec![lams[0], lams[lams.len() / 2], lams[lams.len() - 1]] };
    let mut c: Vec<(usize, f64)> = Vec::with_capacity(a.len());
    for lam in picks {
        c.clear();
        c.extend(a.iter().zip(a2).map(|(&(j, x), &(_, y))| (j, x - lam * y)));
        let m = box_max(p, &c);
        if m.is_finite() && m <= b - lam * b2 + 1e-9 * (1.0 + b.abs()) {
            return Some(lam);
        }
    }
    None
}

/// `a`: 学んだ行 `rows` で、元の片側の不等式の行を支配するものに置き換える。置き換えた行の数を返す
pub(crate) fn replace(prob: &mut MipProblem, rows: &[(Vec<(usize, f64)>, f64, bool)], verbose: bool) -> usize {
    bump(7, 1);
    if rows.is_empty() {
        return 0;
    }
    // 片側の不等式の行か
    let one_sided: Vec<bool> = (0..prob.m).map(|i| prob.row_lo[i].is_finite() != prob.row_up[i].is_finite() && !prob.rows[i].is_empty()).collect();
    let mut done = vec![false; prob.m];
    let mut k = 0usize;
    for (lc, lr, _) in rows {
        let mut a2 = lc.clone();
        a2.sort_by_key(|&(j, _)| j);
        if a2.iter().any(|&(j, a)| j >= prob.n || a == 0.0 || !a.is_finite()) || !lr.is_finite() {
            continue;
        }
        bump(0, 1);
        // 学んだ行の列を全部含む元の行 (学んだ行の列のうち行の少ない列の行から探す)
        let Some(&(j0, _)) = a2.iter().min_by_key(|&&(j, _)| prob.cols[j].len()) else { continue };
        let cands: Vec<usize> = prob.cols[j0]
            .iter()
            .map(|&(i, _)| i)
            .filter(|&i| !done[i] && one_sided[i] && prob.rows[i].len() >= a2.len() && a2.iter().all(|&(j, _)| prob.rows[i].binary_search_by_key(&j, |&(c, _)| c).is_ok()))
            .collect();
        for i in cands {
            // 元の行を `a x <= b` の形に
            let up_side = prob.row_up[i].is_finite();
            let (a, b): (Vec<(usize, f64)>, f64) = if up_side {
                (prob.rows[i].clone(), prob.row_up[i])
            } else {
                (prob.rows[i].iter().map(|&(j, v)| (j, -v)).collect(), -prob.row_lo[i])
            };
            // 学んだ行を元の行の列に並べる (元の行にしかない列は 0)
            let a2f: Vec<(usize, f64)> = a.iter().map(|&(j, _)| (j, a2.binary_search_by_key(&j, |&(c, _)| c).map_or(0.0, |k| a2[k].1))).collect();
            let Some(lam) = implies(prob, &a, b, &a2f, *lr) else { continue };
            bump(1, 1);
            // 元の行から学んだ行も出るなら同じ行 (置き換えても締まらない)
            if implies(prob, &a2f, *lr, &a, b).is_some() {
                bump(2, 1);
                continue;
            }
            // 学んだ行を λ 倍して元の行の大きさにそろえて置く
            let na: Vec<(usize, f64)> = a2.iter().map(|&(j, v)| (j, lam * v)).collect();
            let nb = lam * lr;
            if up_side {
                prob.rows[i] = na;
                prob.row_up[i] = nb;
            } else {
                prob.rows[i] = na.into_iter().map(|(j, v)| (j, -v)).collect();
                prob.row_lo[i] = -nb;
            }
            done[i] = true;
            k += 1;
            break;
        }
    }
    if k > 0 {
        // 列方向の表現と数えを作り直す
        let (ce, ib, pre) = (std::mem::take(&mut prob.conflict_edges), std::mem::take(&mut prob.implied_bounds), prob.pre.take());
        let old = std::mem::replace(prob, MipProblem::from_rows(Vec::new(), Vec::new(), Vec::new(), 0.0, 1.0, Vec::new(), Vec::new(), Vec::new(), Vec::new()));
        let mut q = MipProblem::from_rows(old.col_lo, old.col_up, old.cost, old.offset, old.sense_sign, old.is_int, old.rows, old.row_lo, old.row_up);
        q.conflict_edges = ce;
        q.implied_bounds = ib;
        q.pre = pre;
        *prob = q;
        bump(3, k as u64);
    }
    if verbose {
        eprintln!("MIP: LINPRE: {} learned rows checked, {k} rows replaced by dominating learned rows", rows.len());
    }
    k
}

/// `b`: 前処理の終わりの問題 `prob` (列の番号が前処理の LCG の探索役と同じとき) にカットの候補を預ける
pub(crate) fn stash_cuts(prob: &MipProblem, rows: Vec<(Vec<(usize, f64)>, f64, bool)>) {
    let rows: Vec<(Vec<(usize, f64)>, f64)> = rows.into_iter().filter(|(c, r, _)| r.is_finite() && !c.is_empty() && c.iter().all(|&(j, a)| j < prob.n && a.is_finite())).map(|(c, r, _)| (c, r)).collect();
    bump(4, rows.len() as u64);
    *CUTS.lock().unwrap() = if rows.is_empty() { None } else { Some(((prob.n, prob.m, prob.nnz), std::sync::Arc::new(rows))) };
}

/// 根のカットのループの始めに、預けた候補を受け取る (問題の形が預けたときと同じときだけ)
pub(crate) fn take_cuts(p: &MipProblem) -> Option<std::sync::Arc<Vec<(Vec<(usize, f64)>, f64)>>> {
    let g = CUTS.lock().unwrap();
    g.as_ref().filter(|(k, _)| *k == (p.n, p.m, p.nnz)).map(|(_, r)| r.clone())
}

/// 前処理の LCG の解で確かめた行の数と、解を切った (捨てた) 行の数を数える
pub(crate) fn note_check(checked: u64, bad: u64) {
    bump(8, checked);
    bump(9, bad);
}

/// 候補に出した数・選ばれた数を数える
pub(crate) fn note(offered: usize, chosen: usize) {
    bump(5, offered as u64);
    bump(6, chosen as u64);
}

#[cfg(test)]
mod tests {
    use super::*;

    fn bin_prob(n: usize) -> MipProblem {
        MipProblem::from_rows(vec![0.0; n], vec![1.0; n], vec![0.0; n], 0.0, 1.0, vec![true; n], Vec::new(), Vec::new(), Vec::new())
    }

    #[test]
    fn coefficient_tightening_is_dominating() {
        // 3 x0 + x1 + x2 <= 3 は 2 x0 + x1 + x2 <= 2 から出る (逆は出ない)
        let p = bin_prob(3);
        let a = vec![(0, 3.0), (1, 1.0), (2, 1.0)];
        let a2 = vec![(0, 2.0), (1, 1.0), (2, 1.0)];
        assert!(implies(&p, &a, 3.0, &a2, 2.0).is_some());
        assert!(implies(&p, &a2, 2.0, &a, 3.0).is_none());
        // 倍しても同じ
        let a3: Vec<(usize, f64)> = a2.iter().map(|&(j, v)| (j, 4.0 * v)).collect();
        assert!(implies(&p, &a, 3.0, &a3, 8.0).is_some());
    }

    #[test]
    fn replace_keeps_dominated_rows_only() {
        let mut p = MipProblem::from_rows(
            vec![0.0; 3],
            vec![1.0; 3],
            vec![0.0; 3],
            0.0,
            1.0,
            vec![true; 3],
            vec![vec![(0, 3.0), (1, 1.0), (2, 1.0)], vec![(0, 1.0), (1, 1.0)]],
            vec![f64::NEG_INFINITY, 1.0],
            vec![3.0, f64::INFINITY],
        );
        // 1 本目は支配する行、2 本目 (x0 + x1 >= 1) と同じ行は置き換えない
        let rows = vec![(vec![(0, 2.0), (1, 1.0), (2, 1.0)], 2.0, true), (vec![(0, -1.0), (1, -1.0)], -1.0, true)];
        assert_eq!(replace(&mut p, &rows, false), 1);
        assert_eq!(p.rows[0], vec![(0, 2.0), (1, 1.0), (2, 1.0)]);
        assert_eq!(p.row_up[0], 2.0);
        assert_eq!(p.rows[1], vec![(0, 1.0), (1, 1.0)]);
    }
}
