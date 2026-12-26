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
    /// 期限・手間の上限で D を見終わらなかった
    pub capped: bool,
    /// 使った手間 (診断用の手間の単位)
    pub work: f64,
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

/// 試作 `ENOMOTO_MIP_CLQROWSEP` (既定は切。analysis/clqrowsep_20261226): 行から始める分離 ([`separate_rows`]) を根のカットの候補に足す
/// ([`super::separation`] の `clqrow_separate`)
pub(crate) fn rowsep_on() -> bool {
    env_str!("ENOMOTO_MIP_CLQROWSEP").is_some_and(|v| v != "0")
}

/// 行 (表のクリーク・2 文字の組・`extra` = LP に入っているクリークのカット) から始めて破れるクリークを探す。破れの大きい順に返す。
/// 手間 (診断用の手間の単位 [`crate::ticks::diag_add`]) が `budget` に達したら止める。`diag` は数え (診断) の形: D ごとに伸ばす行を `PER_D` までにする
pub(crate) fn separate_rows(g: &CliqueGraph, extra: &[Vec<u32>], x: &[f64], deadline: Option<std::time::Instant>, budget: f64, diag: bool) -> (Vec<RawCut>, RowStats) {
    let nl = 2 * x.len();
    let v: Vec<f64> = (0..nl as u32).map(|l| val(x, l)).collect();
    let pos = |l: u32| v[l as usize] > 1e-9;
    let mut st = RowStats { pair_max: f64::NEG_INFINITY, ..Default::default() };
    let mut used = 2 * nl as u64;
    // 値が正の文字だけをたどって、表のクリークごとに値が正の文字を集める (数十行 x 数千列の行を全部は読まない)
    let ps: Vec<u32> = (0..nl as u32).filter(|&l| pos(l)).collect();
    let mut row_pos: Vec<Vec<u32>> = vec![Vec::new(); g.long_rows().len()];
    for &l in &ps {
        used += g.rows_of(l).len() as u64;
        for &r in g.rows_of(l) {
            row_pos[r as usize].push(l);
        }
    }
    // 張り付いたクリーク: (値が正の文字、もとの全部の文字)
    let mut ts: Vec<(Vec<u32>, &[u32])> = Vec::new();
    let mut seen: HashSet<Vec<u32>> = HashSet::default();
    let sum = |s: &[u32]| s.iter().map(|&l| v[l as usize]).sum::<f64>();
    for (r, s) in row_pos.iter().enumerate() {
        if sum(s) >= 1.0 - 1e-6 && seen.insert(s.clone()) {
            ts.push((s.clone(), &g.long_rows()[r]));
        }
    }
    for c in extra {
        used += c.len() as u64;
        let mut s: Vec<u32> = c.iter().copied().filter(|&l| pos(l)).collect();
        s.sort_unstable();
        if sum(&s) >= 1.0 - 1e-6 && seen.insert(s.clone()) {
            ts.push((s, c));
        }
    }
    for &a in &ps {
        used += g.pairs_of(a).len() as u64;
        for &b in g.pairs_of(a).iter().filter(|&&b| b > a && v[a as usize] + v[b as usize] >= 1.0 - 1e-6 && pos(b)) {
            if seen.insert(vec![a, b]) {
                ts.push((vec![a, b], &[]));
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
    let mut acc = vec![0.0f64; ts.len()];
    let mut cnt = vec![0u32; ts.len()];
    let mut nb = vec![false; nl];
    let mut out: Vec<(f64, RawCut)> = Vec::new();
    let mut seen: HashSet<Vec<u32>> = HashSet::default();
    let mut mk = super::clique::CrowMark::default();
    // 1 つ足した時点の破れは x(D) 以下なので、値の大きい D から
    let mut ds: Vec<u32> = ps.iter().copied().filter(|&d| v[d as usize] > VIOL && v[d as usize] < 1.0 - 1e-6).collect();
    ds.sort_by(|&a, &b| v[b as usize].total_cmp(&v[a as usize]).then(a.cmp(&b)));
    for d in ds {
        if (used + mk.work) as f64 >= budget || deadline.is_some_and(|t| std::time::Instant::now() >= t) {
            st.capped = true;
            break;
        }
        // 値が正の隣
        let mut near: Vec<u32> = g.pairs_of(d).iter().copied().filter(|&l| pos(l)).collect();
        used += g.pairs_of(d).len() as u64;
        for &r in g.rows_of(d) {
            used += row_pos[r as usize].len() as u64;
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
            used += at[l as usize].len() as u64;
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
            let w = v[d as usize] + acc[t as usize] - sum(s);
            if w > VIOL && s.binary_search(&d).is_err() {
                st.pairs += 1;
                st.pairs_nodrop += (cnt[t as usize] as usize == s.len()) as usize;
                st.pair_max = st.pair_max.max(w);
                c.push((w, t));
            }
            acc[t as usize] = 0.0;
            cnt[t as usize] = 0;
        }
        c.sort_by(|a, b| b.0.total_cmp(&a.0).then(a.1.cmp(&b.1)));
        if diag {
            st.skipped += c.len().saturating_sub(PER_D);
            c.truncate(PER_D);
        }
        near.sort_by(|&a, &b| v[b as usize].total_cmp(&v[a as usize]).then(a.cmp(&b)));
        for (_, t) in c {
            let (s, full) = &ts[t as usize];
            let mut q: Vec<u32> = std::iter::once(d).chain(s.iter().copied().filter(|&l| nb[l as usize])).collect();
            for &l in &near {
                if !q.contains(&l) && q.iter().all(|&a| g.adjacent_rows(a, l)) {
                    q.push(l);
                }
            }
            used += (near.len() * q.len()) as u64;
            let mut key = q.clone();
            key.sort_unstable();
            if !seen.insert(key) {
                continue;
            }
            // T の値 0 の文字のうち全員と隣接するもの (T の中どうしは隣接しているので、q の T の外の文字とだけ合わせる)
            let mut zero: Vec<u32> = full.iter().copied().filter(|&l| !pos(l)).collect();
            zero.sort_unstable();
            used += full.len() as u64;
            for &a in q.iter().filter(|&&a| s.binary_search(&a).is_err()) {
                if zero.is_empty() {
                    break;
                }
                g.retain_adjacent_rows(a, &mut zero, &mut mk);
            }
            let w: f64 = sum(&q) - 1.0;
            q.extend(zero);
            let neg = q.iter().filter(|&&l| l % 2 == 1).count() as f64;
            let mut coefs: Vec<(usize, f64)> = q.iter().map(|&l| ((l / 2) as usize, if l % 2 == 0 { 1.0 } else { -1.0 })).collect();
            coefs.sort_by_key(|t| t.0);
            out.push((w, RawCut { coefs, rhs: 1.0 - neg, kind: 0 }));
        }
        for &l in &near {
            nb[l as usize] = false;
        }
    }
    st.work = (used + mk.work) as f64;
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
        let (c, st) = separate_rows(&g, &[], &x, None, f64::INFINITY, false);
        assert!(st.tight >= 1 && (st.pair_max - 0.4).abs() < 1e-9, "{} {}", st.tight, st.pair_max);
        assert_eq!(c[0].coefs.to_vec(), vec![(0, 1.0), (1, 1.0), (3, 1.0)]);
        assert!((viol(&c[0], &x) - 0.4).abs() < 1e-9);
        // 手間の上限が 0 なら何も作らない
        assert!(separate_rows(&g, &[], &x, None, 0.0, false).0.is_empty());
        // 含まれる・含まれない
        let s = support(&c[0], &x);
        assert_eq!(covered(&[s.clone(), vec![0, 4]], &[s], 8), vec![true, false]);
    }

    /// 乱数の集合詰め込み (否定の文字も) で、作ったカットがどの 0-1 の実行可能解も切らず、LP 解を切る
    #[test]
    fn cuts_are_valid() {
        let mut r = 0x9e3779b97f4a7c15u64;
        let mut rnd = |k: u64| {
            r ^= r << 13;
            r ^= r >> 7;
            r ^= r << 17;
            r % k
        };
        let mut made = 0;
        for _ in 0..400 {
            let n = 9usize;
            let mut rows: Vec<Vec<(usize, f64)>> = Vec::new();
            let mut up = Vec::new();
            for _ in 0..8 + rnd(8) {
                let mut row: Vec<(usize, f64)> = Vec::new();
                for j in 0..n {
                    if rnd(3) == 0 {
                        row.push((j, if rnd(6) == 0 { -1.0 } else { 1.0 }));
                    }
                }
                if row.len() >= 2 {
                    up.push(1.0 - row.iter().filter(|t| t.1 < 0.0).count() as f64);
                    rows.push(row);
                }
            }
            let m = rows.len();
            let g = CliqueGraph::build(n, &rows, &vec![f64::NEG_INFINITY; m], &up, &vec![true; n], &vec![0.0; n], &vec![1.0; n]);
            let x: Vec<f64> = (0..n).map(|_| [0.0, 0.25, 0.5, 0.5, 0.75, 1.0][rnd(6) as usize]).collect();
            for c in separate_rows(&g, &[], &x, None, f64::INFINITY, false).0 {
                made += 1;
                assert!(viol(&c, &x) > VIOL);
                for b in 0..1u32 << n {
                    let y: Vec<f64> = (0..n).map(|j| (b >> j & 1) as f64).collect();
                    let ok = rows.iter().zip(&up).all(|(r, u)| r.iter().map(|&(j, a)| a * y[j]).sum::<f64>() <= u + 1e-9);
                    assert!(!ok || viol(&c, &y) <= 1e-9, "{rows:?} {:?} {}", c.coefs, c.rhs);
                }
            }
        }
        assert!(made > 200, "{made}");
    }
}
