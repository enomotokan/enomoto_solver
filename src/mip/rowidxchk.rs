//! 診断 `ENOMOTO_MIP_ROWIDX_CHECK=1` (既定は切、fuzz のときだけ使う。analysis/domcutfix_20261223 の 8 節): 前処理の最後の構造
//! ([`super::problem::PreStruct`]) が、行を消した後 (`ENOMOTO_MIP_DEPDROP=sa`・`ENOMOTO_MIP_ROWDOM` など) の問題でも正しいかを、
//! 一から作り直した値と照合する。食い違えば `ROWIDX CHECK: VIOLATED` を出して終了コード 98 で終わる。
//! - 多品種フローの網: 網が参照する行の中身 (列・係数・両辺) を、検出したときの控えと位置ごとに比べる。
//! - 変数上下限・クリーク: 行を消す前の行から作り直し、変数上下限は同じこと、クリークの辺は作り直したものに全部含まれることを見る。
use super::problem::MipProblem;

type Row = (Vec<(usize, f64)>, f64, f64);

thread_local! {
    /// 検出したときの網ごとの行の中身 ([`super::mcf::McfNetwork::row_refs`] の順)
    static BUILT: std::cell::RefCell<Vec<Vec<Row>>> = const { std::cell::RefCell::new(Vec::new()) };
}

pub(super) fn on() -> bool {
    static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *ON.get_or_init(|| env_str!("ENOMOTO_MIP_ROWIDX_CHECK").is_some_and(|v| v != "0"))
}

/// 網が参照する行の中身。番号が行の数を越えるものは消した等式 (集約の材料) から引く。引けない番号は `Err`
fn net_rows(p: &MipProblem) -> Result<Vec<Vec<Row>>, String> {
    let Some(pre) = p.mcf_pre() else { return Ok(Vec::new()) };
    pre.nets_for(p.m)
        .iter()
        .map(|g| {
            g.row_refs()
                .into_iter()
                .map(|r| match r.checked_sub(p.m) {
                    None => Ok((p.rows[r].clone(), p.row_lo[r], p.row_up[r])),
                    Some(k) => pre.aux.get(k).map(|(c, b)| (c.clone(), *b, *b)).ok_or_else(|| format!("row {r} is outside the {} rows and {} dropped equations", p.m, pre.aux.len())),
                })
                .collect()
        })
        .collect()
}

/// `now` が `was` と同じ行か。双子の列の併合 ([`super::merge_twin_classes`]) は列を行から除くので、列が減るのだけは許す
fn same_row(was: &Row, now: &Row) -> bool {
    was.1 == now.1 && was.2 == now.2 && !now.0.is_empty() && now.0.iter().all(|t| was.0.contains(t))
}

fn compare(was: &[Vec<Row>], now: &[Vec<Row>]) -> Result<usize, String> {
    if was.len() != now.len() {
        return Err(format!("{} networks at the detection, {} now", was.len(), now.len()));
    }
    let mut k = 0;
    for (g, (a, b)) in was.iter().zip(now).enumerate() {
        if a.len() != b.len() {
            return Err(format!("network {g}: {} row references at the detection, {} now", a.len(), b.len()));
        }
        for (i, (x, y)) in a.iter().zip(b).enumerate() {
            if !same_row(x, y) {
                return Err(format!("network {g}, reference {i}: the row was {x:?}, now {y:?}"));
            }
            k += 1;
        }
    }
    Ok(k)
}

fn fail(what: &str, why: &str) -> ! {
    eprintln!("ROWIDX CHECK: VIOLATED ({what}): {why}");
    std::process::exit(98)
}

/// 構造を作った直後 ([`super::build_prestruct`])
pub(super) fn note_built(p: &MipProblem) {
    if on() {
        BUILT.with(|b| *b.borrow_mut() = net_rows(p).unwrap_or_else(|e| fail("build", &e)));
    }
}

/// 行を消した後: `full` = 消す前の問題、`q` = 消した後の問題
pub(super) fn after_drop(what: &str, full: &MipProblem, q: &MipProblem) {
    let nets = compare(&net_rows(full).unwrap_or_else(|e| fail(what, &e)), &net_rows(q).unwrap_or_else(|e| fail(what, &e))).unwrap_or_else(|e| fail(what, &e));
    if what == "DEPDROP" {
        count_lost(full, q);
    }
    let Some(pre) = q.pre.as_ref() else { return };
    let mut nvb = 0;
    if let Some(vb) = pre.vb.as_ref() {
        // 対称性の行 (0-1 の組) は後から足されるので、作り直したものは前のものを含んでいればよい
        let v2 = super::cuts::VarBounds::from_rows(full.n, &full.is_int, &full.rows, &full.row_lo, &full.row_up);
        for (name, a, b) in [("vub", &vb.vub, &v2.vub), ("vlb", &vb.vlb, &v2.vlb)] {
            for j in 0..full.n {
                nvb += a[j].len();
                if let Some(t) = a[j].iter().find(|t| !b[j].contains(t)) {
                    fail(what, &format!("{name} of column {j}: {t:?} does not follow from the rows before the drop"));
                }
            }
        }
    }
    let mut nce = 0;
    if let Some(g) = pre.clique.as_ref() {
        let bin: Vec<bool> = (0..full.n).map(|j| full.is_int[j] && full.col_lo[j] >= 0.0 && full.col_up[j] <= 1.0).collect();
        let g2 = super::clique::CliqueGraph::build_with(full.n, &full.rows, &full.row_lo, &full.row_up, &bin, &full.col_lo, &full.col_up, &full.conflict_edges);
        let free = |l: u32| full.col_lo[(l / 2) as usize] < full.col_up[(l / 2) as usize];
        // 衝突の問い合わせで比べる (内側の持ち方によらない)。n^2 なので fuzz の大きさの問題だけ
        if full.n <= 400 {
            for u in 0..2 * full.n as u32 {
                for v in u + 1..2 * full.n as u32 {
                    if u / 2 != v / 2 && free(u) && free(v) && g.adjacent(u, v) {
                        nce += 1;
                        if !g2.adjacent(u, v) {
                            fail(what, &format!("clique edge {u}-{v} does not follow from the rows before the drop"));
                        }
                    }
                }
            }
        }
    }
    eprintln!("ROWIDX CHECK: {what}: {} -> {} rows, {nets} network row references, {nvb} variable bounds, {nce} clique edges agree", full.m, q.m);
}

/// 正しさでなく効き目の数え: 行ごとの確かめ ([`super::symmetry::verify_generators`]、再スタートの後に使う) に通る生成元の数を消す前と後で比べる。
/// 前処理の最後の構造が無い (対称性の処理の `orbpp_reprobe` が行を外すときに捨てた) なら、消す前と後の行から作り直した網の数と衝突の辺の数も出す
fn count_lost(full: &MipProblem, q: &MipProblem) {
    let gens = super::SYM_OF_GENS.with(|t| t.borrow().clone());
    let k = |p: &MipProblem| gens.as_ref().map_or(0, |g| super::symmetry::verify_generators(p, g).len());
    eprintln!("ROWIDX COUNT: generators {}, row-wise verified {} before the drop, {} after", gens.as_ref().map_or(0, |g| g.len()), k(full), k(q));
    if q.pre.is_none() {
        let edges = |p: &MipProblem| {
            let bin: Vec<bool> = (0..p.n).map(|j| p.is_int[j] && p.col_lo[j] >= 0.0 && p.col_up[j] <= 1.0).collect();
            super::clique::CliqueGraph::build_with(p.n, &p.rows, &p.row_lo, &p.row_up, &bin, &p.col_lo, &p.col_up, &p.conflict_edges).num_edges()
        };
        let nets = |p: &MipProblem| super::mcf::extract(p).0.len();
        eprintln!("ROWIDX COUNT: no presolve structure; rebuilt from the rows before / after the drop: {} / {} networks, {} / {} clique edges", nets(full), nets(q), edges(full), edges(q));
    }
}

/// 求解に渡る問題 `p` ([`super::solver::solve`] の始め): 網の行を検出したときの控えと比べる
pub(super) fn at_solve(p: &MipProblem) {
    if on() && p.mcf_pre().is_some() {
        let now = net_rows(p).unwrap_or_else(|e| fail("solve", &e));
        let k = BUILT.with(|b| compare(&b.borrow(), &now)).unwrap_or_else(|e| fail("solve", &e));
        eprintln!("ROWIDX CHECK: solve: {k} network row references agree with the detection");
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_shifted_row_is_caught() {
        let r = |c: &[(usize, f64)], b: f64| -> Row { (c.to_vec(), b, b) };
        let was = vec![vec![r(&[(0, 1.0), (1, -1.0)], 2.0), r(&[(1, 1.0), (2, -1.0)], 3.0)]];
        assert_eq!(compare(&was, &was), Ok(2));
        // 併合で列が減るのはよい
        assert_eq!(compare(&was, &[vec![r(&[(0, 1.0)], 2.0), was[0][1].clone()]]), Ok(2));
        // 番号がずれて別の行を指す・右辺が違う・係数が違う
        assert!(compare(&was, &[vec![was[0][1].clone(), was[0][1].clone()]]).is_err());
        assert!(compare(&was, &[vec![r(&[(0, 1.0), (1, -1.0)], 1.0), was[0][1].clone()]]).is_err());
        assert!(compare(&was, &[vec![r(&[(0, 2.0), (1, -1.0)], 2.0), was[0][1].clone()]]).is_err());
        assert!(compare(&was, &[]).is_err());
    }
}
