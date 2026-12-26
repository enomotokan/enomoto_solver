//! 診断 `ENOMOTO_MIP_DIAG_CLQSTR` (analysis/clqstr_20261226、HEAD5 の依頼): クリークの行を一度弱めてから強めるカットの数え。
//! LP 解 x* で和が 1 に張り付いたクリーク T と T の外の文字 D について、T から D と両立する文字を抜いて D を足した
//! クリーク {D} ∪ (T ∩ N(D)) の破れ x*(D) − Σ(抜いた文字の x*) を全部の組で調べ、正なら残りの全員と隣接する文字を値の大きい順に足す。
//! いまの貪欲な分離 ([`CliqueGraph::separate`]) が見つけるものとの違い・それぞれを足した下界を、外側の最初の根のカットのループの前後で出す。
//! LP は写しに、別のスレッドで入れる (手間の時計にも道筋にも触れない)。値に `stop` があればループの後の数えでプロセスを終える。

use super::clique::CliqueGraph;
use super::cuts::RawCut;
use crate::fixhash::HashSet;

pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_DIAG_CLQSTR").is_some_and(|v| v != "0")
}

pub(crate) fn stop() -> bool {
    env_str!("ENOMOTO_MIP_DIAG_CLQSTR").is_some_and(|v| v.contains("stop"))
}

/// 値に `long` があれば、下界の腕を 10 ラウンドでなく腕ごとに 60 秒 (か破れがなくなる) まで回す
pub(crate) fn long() -> bool {
    env_str!("ENOMOTO_MIP_DIAG_CLQSTR").is_some_and(|v| v.contains("long"))
}

/// 破れとみなす下限 (いまの分離と同じ)
const VIOL: f64 = 1e-4;
/// 1 つの文字 D から伸ばす行 T の数の上限 (破れの大きい順。診断の手間を抑えるためで、越えて捨てた数も出す)
const PER_D: usize = 50;

#[derive(Default)]
pub(crate) struct RowStats {
    /// 張り付いたクリークの数 (値が正の文字の集合で重複を除く)
    pub tight: usize,
    /// 足す文字 D の候補の数
    pub lits: usize,
    /// 1 つ足した時点で破れる (T, D) の組の数・うち 1 つも抜かない組・破れの最大
    pub pairs: usize,
    pub pairs_nodrop: usize,
    pub pair_max: f64,
    /// `PER_D` で伸ばさなかった組
    pub skipped: usize,
    /// 期限で D を見終わらなかった
    pub capped: bool,
}

/// 値が正の文字の集合 (昇順)
pub(crate) fn support(c: &RawCut, x: &[f64]) -> Vec<u32> {
    let mut v: Vec<u32> = lits_of(&c.coefs).into_iter().filter(|&l| val(x, l) > 1e-9).collect();
    v.sort_unstable();
    v
}

fn lits_of(coefs: &[(usize, f64)]) -> Vec<u32> {
    coefs.iter().map(|&(j, a)| 2 * j as u32 + (a < 0.0) as u32).collect()
}

pub(crate) fn val(x: &[f64], l: u32) -> f64 {
    let v = x[(l / 2) as usize];
    if l % 2 == 0 { v } else { 1.0 - v }
}

/// クリークのカットの破れ
pub(crate) fn viol(c: &RawCut, x: &[f64]) -> f64 {
    c.coefs.iter().map(|&(j, a)| a * x[j]).sum::<f64>() - c.rhs
}

/// `sup` の各集合が `base` のどれかに含まれるか
pub(crate) fn covered(sup: &[Vec<u32>], base: &[Vec<u32>], nl: usize) -> Vec<bool> {
    let mut at: Vec<Vec<u32>> = vec![Vec::new(); nl];
    for (i, b) in base.iter().enumerate() {
        for &l in b {
            at[l as usize].push(i as u32);
        }
    }
    sup.iter()
        .map(|s| {
            let Some(&l) = s.iter().min_by_key(|&&l| at[l as usize].len()) else { return true };
            at[l as usize].iter().any(|&i| s.iter().all(|v| base[i as usize].binary_search(v).is_ok()))
        })
        .collect()
}

/// LP の行 (足したカット) がクリーク `Σ 文字 <= 1` の形なら文字を返す
pub(crate) fn as_clique(row: &[(usize, f64)], up: f64, bin: &[bool]) -> Option<Vec<u32>> {
    let c = row.first()?.1.abs();
    if row.len() < 2 || !up.is_finite() || !row.iter().all(|&(j, a)| j < bin.len() && bin[j] && (a.abs() - c).abs() <= 1e-9 * c) {
        return None;
    }
    let neg = row.iter().filter(|t| t.1 < 0.0).count() as f64;
    ((up / c + neg - 1.0).abs() <= 1e-9).then(|| lits_of(row))
}

/// 行 (表のクリーク・2 文字の組・`extra` = LP に入っているクリークのカット) から始めて破れるクリークを探す。破れの大きい順に返す
pub(crate) fn separate_rows(g: &CliqueGraph, extra: &[Vec<u32>], x: &[f64], deadline: std::time::Instant) -> (Vec<RawCut>, RowStats) {
    let nl = 2 * x.len();
    let v: Vec<f64> = (0..nl as u32).map(|l| val(x, l)).collect();
    let pos = |l: u32| v[l as usize] > 1e-9;
    let mut st = RowStats { pair_max: f64::NEG_INFINITY, ..Default::default() };
    // 張り付いたクリーク: (値が正の文字、もとの全部の文字)
    let mut ts: Vec<(Vec<u32>, Vec<u32>)> = Vec::new();
    let mut seen: HashSet<Vec<u32>> = HashSet::default();
    {
        let mut take = |c: &[u32]| {
            let mut s: Vec<u32> = c.iter().copied().filter(|&l| pos(l)).collect();
            if s.iter().map(|&l| v[l as usize]).sum::<f64>() >= 1.0 - 1e-6 {
                s.sort_unstable();
                if seen.insert(s.clone()) {
                    ts.push((s, c.to_vec()));
                }
            }
        };
        extra.iter().chain(g.long_rows()).for_each(|c| take(c));
        for a in (0..nl as u32).filter(|&a| pos(a)) {
            for &b in g.pairs_of(a).iter().filter(|&&b| b > a && pos(b)) {
                take(&[a, b]);
            }
        }
    }
    st.tight = ts.len();
    let mut at: Vec<Vec<u32>> = vec![Vec::new(); nl];
    for (t, (s, _)) in ts.iter().enumerate() {
        for &l in s {
            at[l as usize].push(t as u32);
        }
    }
    let mut row_pos: Vec<Vec<u32>> = g.long_rows().iter().map(|c| c.iter().copied().filter(|&l| pos(l)).collect()).collect();
    row_pos.shrink_to_fit();
    let mut acc = vec![0.0f64; ts.len()];
    let mut cnt = vec![0u32; ts.len()];
    let mut nb = vec![false; nl];
    let mut out: Vec<(f64, RawCut)> = Vec::new();
    let mut seen: HashSet<Vec<u32>> = HashSet::default();
    for d in (0..nl as u32).filter(|&d| v[d as usize] > 1e-6 && v[d as usize] < 1.0 - 1e-6) {
        if std::time::Instant::now() >= deadline {
            st.capped = true;
            break;
        }
        // 値が正の隣
        let mut near: Vec<u32> = g.pairs_of(d).iter().copied().filter(|&l| pos(l)).collect();
        for &r in g.rows_of(d) {
            near.extend(row_pos[r as usize].iter().copied().filter(|&l| l / 2 != d / 2));
        }
        near.sort_unstable();
        near.dedup();
        if near.is_empty() {
            continue;
        }
        st.lits += 1;
        let mut touched: Vec<u32> = Vec::new();
        for &l in &near {
            nb[l as usize] = true;
            for &t in &at[l as usize] {
                if cnt[t as usize] == 0 {
                    touched.push(t);
                }
                acc[t as usize] += v[l as usize];
                cnt[t as usize] += 1;
            }
        }
        let mut c: Vec<(f64, u32)> = Vec::new();
        for &t in &touched {
            let s = &ts[t as usize].0;
            let w = v[d as usize] + acc[t as usize] - 1.0;
            if s.binary_search(&d).is_err() && w > VIOL {
                st.pairs += 1;
                st.pairs_nodrop += (cnt[t as usize] as usize == s.len()) as usize;
                st.pair_max = st.pair_max.max(w);
                c.push((w, t));
            }
            acc[t as usize] = 0.0;
            cnt[t as usize] = 0;
        }
        c.sort_by(|a, b| b.0.total_cmp(&a.0).then(a.1.cmp(&b.1)));
        st.skipped += c.len().saturating_sub(PER_D);
        c.truncate(PER_D);
        near.sort_by(|&a, &b| v[b as usize].total_cmp(&v[a as usize]).then(a.cmp(&b)));
        for (_, t) in c {
            let (s, full) = &ts[t as usize];
            let mut q: Vec<u32> = std::iter::once(d).chain(s.iter().copied().filter(|&l| nb[l as usize])).collect();
            for &l in &near {
                if !q.contains(&l) && q.iter().all(|&a| g.adjacent_rows(a, l)) {
                    q.push(l);
                }
            }
            let mut key = q.clone();
            key.sort_unstable();
            if !seen.insert(key) {
                continue;
            }
            let w: f64 = q.iter().map(|&l| v[l as usize]).sum::<f64>() - 1.0;
            // 値 0 の文字: まず T の残り、続けて D の隣 (いまの分離と同じく 200 個ずつ)
            let zero = full.iter().copied().chain(g.pairs_of(d).iter().copied().take(200)).chain(g.rows_of(d).iter().flat_map(|&r| g.long_rows()[r as usize].iter().copied()).take(200));
            for l in zero {
                if !pos(l) && !q.contains(&l) && q.iter().all(|&a| g.adjacent_rows(a, l)) {
                    q.push(l);
                }
            }
            let neg = q.iter().filter(|&&l| l % 2 == 1).count() as f64;
            let mut coefs: Vec<(usize, f64)> = q.iter().map(|&l| ((l / 2) as usize, if l % 2 == 0 { 1.0 } else { -1.0 })).collect();
            coefs.sort_by_key(|t| t.0);
            out.push((w, RawCut { coefs, rhs: 1.0 - neg, kind: 0 }));
        }
        for &l in &near {
            nb[l as usize] = false;
        }
    }
    out.sort_by(|a, b| b.0.total_cmp(&a.0));
    (out.into_iter().map(|t| t.1).collect(), st)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 行 A+B+C <= 1 (C = 0.1 を抜く) と D の衝突 A-D・B-D から A+B+D <= 1 を作る
    #[test]
    fn weaken_then_strengthen() {
        let rows = vec![vec![(0, 1.0), (1, 1.0), (2, 1.0)], vec![(0, 1.0), (3, 1.0)], vec![(1, 1.0), (3, 1.0)]];
        let g = CliqueGraph::build(4, &rows, &[f64::NEG_INFINITY; 3], &[1.0; 3], &[true; 4], &[0.0; 4], &[1.0; 4]);
        let x = [0.5, 0.4, 0.1, 0.5];
        let (c, st) = separate_rows(&g, &[], &x, std::time::Instant::now() + std::time::Duration::from_secs(60));
        assert!(st.tight >= 1 && (st.pair_max - 0.4).abs() < 1e-9, "{} {}", st.tight, st.pair_max);
        assert_eq!(c[0].coefs.to_vec(), vec![(0, 1.0), (1, 1.0), (3, 1.0)]);
        assert!((viol(&c[0], &x) - 0.4).abs() < 1e-9);
        // 含まれる・含まれない
        let s = support(&c[0], &x);
        assert_eq!(covered(&[s.clone(), vec![0, 4]], &[s], 8), vec![true, false]);
    }
}
