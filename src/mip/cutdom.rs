//! 診断 `ENOMOTO_MIP_DEBUG_CUTDOM=1` (既定は切、analysis/cutcount_20261230/path の 13 節): 根のカットのループで足すカットのうち、LP にある元の行・
//! 前に足したカットを支配するもの (大域の境界の箱の上で、カットからその行が出る) を、出どころの分離器ごとに数える。数えるだけで何も変えない。
//! 判定は [`super::linpre`] の `implies` と同じ: `λ > 0` があって `max_箱 (a − λ c) x <= b − λ r`
use std::cell::RefCell;

const NF: usize = 12;
/// 1 ラウンドで、列の組の違う行との比べに使う非零の数の上限 (診断の時間を抑えるだけ。超えた分は `skip` に数える)
const BUDGET: usize = 100_000_000;
#[derive(Default, Clone, Copy)]
struct Fam {
    cuts: u64,
    /// 同じ列の組: [元の行を支配するカット, 前のカットを支配するカット, 支配された元の行, 支配されたカット, 逆向きも成り立つ (同じ) 行]
    same: [u64; 5],
    /// 列の組が違う: 同じ並び (最後は逆向きも成り立つ行)
    diff: [u64; 5],
    /// 支配された元の行のうち 2 項の行、LP の点で締まっていた行
    two: u64,
    tight: u64,
}
thread_local! {
    static ST: RefCell<([Fam; NF], u64)> = const { RefCell::new(([Fam { cuts: 0, same: [0; 5], diff: [0; 5], two: 0, tight: 0 }; NF], 0)) };
}
pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_DEBUG_CUTDOM").is_some_and(|v| v != "0")
}

/// 列の昇順の 2 本の和集合の並び (列, 1 本目の係数, 2 本目の係数)
fn merge(a: &[(usize, f64)], c: &[(usize, f64)]) -> Vec<(usize, f64, f64)> {
    let (mut i, mut k) = (0, 0);
    let mut o = Vec::with_capacity(a.len() + c.len());
    while i < a.len() || k < c.len() {
        let ja = a.get(i).map_or(usize::MAX, |t| t.0);
        let jc = c.get(k).map_or(usize::MAX, |t| t.0);
        let j = ja.min(jc);
        o.push((j, if ja == j { a[i].1 } else { 0.0 }, if jc == j { c[k].1 } else { 0.0 }));
        i += usize::from(ja == j);
        k += usize::from(jc == j);
    }
    o
}

/// `c x <= r` から `a x <= b` が箱の上で出るか。`rev` なら 2 つの役を入れ替える
fn implies(t: &[(usize, f64, f64)], b: f64, r: f64, rev: bool, lo: &[f64], up: &[f64]) -> bool {
    let g = |q: &(usize, f64, f64)| if rev { (q.0, q.2, q.1) } else { *q };
    let (b, r) = if rev { (r, b) } else { (b, r) };
    let mut lam: Vec<f64> = t.iter().map(g).filter(|q| q.1 != 0.0 && q.2 != 0.0).map(|q| q.1 / q.2).filter(|l| *l > 0.0 && l.is_finite()).collect();
    lam.sort_by(f64::total_cmp);
    lam.dedup();
    if lam.len() > 64 {
        lam = vec![lam[0], lam[lam.len() / 2], lam[lam.len() - 1]];
    }
    lam.iter().any(|&l| {
        let mut m = 0.0;
        for q in t.iter().map(g) {
            let d = q.1 - l * q.2;
            m += if d > 0.0 { d * up[q.0] } else if d < 0.0 { d * lo[q.0] } else { 0.0 };
            if !(m < f64::INFINITY) {
                return false;
            }
        }
        m <= b - l * r + 1e-9 * (1.0 + b.abs())
    })
}

/// 足すカット (`fams` は出どころの番号) を、いまの LP の行 (`m0` 本までが元の行) と比べる
#[allow(clippy::too_many_arguments)]
pub(crate) fn note(round: u64, fams: &[u8], new: &[(Vec<(usize, f64)>, f64, f64)], rows: &[Vec<(usize, f64)>], bounds: &[(f64, f64)], act: &[f64], m0: usize, lo: &[f64], up: &[f64]) {
    let sorted = |r: &[(usize, f64)]| {
        let mut v: Vec<(usize, f64)> = r.iter().copied().filter(|t| t.1 != 0.0).collect();
        v.sort_by_key(|t| t.0);
        v
    };
    let rows: Vec<Vec<(usize, f64)>> = rows.iter().map(|r| sorted(r)).collect();
    let mut key: std::collections::HashMap<Vec<usize>, Vec<usize>> = Default::default();
    let mut cols: Vec<Vec<usize>> = vec![Vec::new(); lo.len()];
    for (i, r) in rows.iter().enumerate() {
        key.entry(r.iter().map(|t| t.0).collect()).or_default().push(i);
        r.iter().for_each(|t| cols[t.0].push(i));
    }
    let mut left = BUDGET;
    let mut seen = vec![usize::MAX; rows.len()];
    ST.with(|s| {
        let mut s = s.borrow_mut();
        for (k, (c, _, r)) in new.iter().enumerate() {
            let c = sorted(c);
            let f = (fams.get(k).copied().unwrap_or(0) as usize).min(NF - 1);
            s.0[f].cuts += 1;
            let same: Vec<usize> = key.get(&c.iter().map(|t| t.0).collect::<Vec<_>>()).cloned().unwrap_or_default();
            same.iter().for_each(|&i| seen[i] = k);
            let mut other = Vec::new();
            'o: for t in &c {
                for &i in &cols[t.0] {
                    if seen[i] != k {
                        seen[i] = k;
                        let w = rows[i].len() + c.len();
                        if w > left {
                            s.1 += 1;
                            break 'o;
                        }
                        left -= w;
                        other.push(i);
                    }
                }
            }
            for (d, l) in [(false, same), (true, other)] {
                let mut hit = [false; 2];
                for i in l {
                    let (bl, bu) = bounds[i];
                    if bl == bu {
                        continue; // 等式の行は 1 本の不等式からは出ない
                    }
                    let t = merge(&rows[i], &c);
                    let cut = usize::from(i >= m0);
                    // 両側の行は、片側だけでも出れば数える
                    for (b, sg) in [(bu, 1.0), (-bl, -1.0)] {
                        if !b.is_finite() {
                            continue;
                        }
                        let u: Vec<(usize, f64, f64)> = if sg > 0.0 { t.clone() } else { t.iter().map(|q| (q.0, -q.1, q.2)).collect() };
                        if !implies(&u, b, *r, false, lo, up) {
                            continue;
                        }
                        let eq = implies(&u, b, *r, true, lo, up);
                        let e = if d { &mut s.0[f].diff } else { &mut s.0[f].same };
                        if eq {
                            e[4] += 1;
                            continue;
                        }
                        e[2 + cut] += 1;
                        e[cut] += u64::from(!hit[cut]);
                        hit[cut] = true;
                        if cut == 0 {
                            s.0[f].two += u64::from(rows[i].len() == 2);
                            s.0[f].tight += u64::from((sg * act[i] - b).abs() <= 1e-6 * (1.0 + b.abs()));
                        }
                    }
                }
            }
        }
        let mut o = format!("CUTDOM round {round} m0 {m0} rows {} skip {}", rows.len(), s.1);
        for (f, v) in s.0.iter().enumerate().filter(|(_, v)| v.cuts > 0) {
            o.push_str(&format!(" | {} {} same {:?} diff {:?} two {} tight {}", super::separation::sepprof::SRC_NAMES.get(f).unwrap_or(&"?"), v.cuts, v.same, v.diff, v.two, v.tight));
        }
        eprintln!("{o}");
    });
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn dominance_on_a_box() {
        let (lo, up) = (vec![0.0; 3], vec![10.0, 1.0, 1.0]);
        // x <= 5 y は x <= 10 y を支配し、逆は成り立たない
        let t = merge(&[(0, 1.0), (1, -10.0)], &[(0, 1.0), (1, -5.0)]);
        assert!(implies(&t, 0.0, 0.0, false, &lo, &up));
        assert!(!implies(&t, 0.0, 0.0, true, &lo, &up));
        // y + z <= 1 は (y <= 1 の箱で) 列の違う x − 10 y − 0 z <= 10 とは関係しないが、x <= 5 y は x − 10 y − z <= 0 を支配する
        let t = merge(&[(0, 1.0), (1, -10.0), (2, -1.0)], &[(0, 1.0), (1, -5.0)]);
        assert!(implies(&t, 0.0, 0.0, false, &lo, &up));
        let t = merge(&[(0, 1.0), (1, -10.0)], &[(1, 1.0), (2, 1.0)]);
        assert!(!implies(&t, 0.0, 1.0, false, &lo, &up));
    }
}
