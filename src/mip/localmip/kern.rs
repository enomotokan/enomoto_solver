//! 診断 (既定は切。analysis/kerncnt_20261231、利用者の案 2026-12-31): 整数列だけの等式 `A x = b` の整数の核の短いベクトル `d` (`A d = 0`) を作る。
//! `H`: Hermite 標準形の核の基底 ([`super::super::hnf::kernel`]) を 2 本ずつの引き算と LLL で短くしたもの。`L`: 列 1 本から近い列を足して最初に従属になった所の 1 本。

use super::super::problem::MipProblem;
use super::ChainView;
use crate::fixhash::HashSet;
use std::collections::BTreeMap;

pub(crate) struct Kern {
    pub vec: Vec<Vec<(u32, f64)>>,
    /// 列 → その列を持つベクトル
    pub of: Vec<Vec<u32>>,
    /// 数の JSON (中身だけ)
    pub stat: String,
}

type V = Vec<(usize, i128)>;

fn dot(a: &V, b: &V) -> f64 {
    let (mut i, mut k, mut s) = (0, 0, 0.0);
    while i < a.len() && k < b.len() {
        match a[i].0.cmp(&b[k].0) {
            std::cmp::Ordering::Less => i += 1,
            std::cmp::Ordering::Greater => k += 1,
            _ => {
                s += a[i].1 as f64 * b[k].1 as f64;
                i += 1;
                k += 1;
            }
        }
    }
    s
}

/// `a - q b`。溢れたら `None`
fn sub(a: &V, q: i128, b: &V) -> Option<V> {
    let mut o = Vec::with_capacity(a.len() + b.len());
    let (mut i, mut k) = (0, 0);
    while i < a.len() || k < b.len() {
        if k >= b.len() || (i < a.len() && a[i].0 < b[k].0) {
            o.push(a[i]);
            i += 1;
        } else if i >= a.len() || b[k].0 < a[i].0 {
            o.push((b[k].0, q.checked_mul(b[k].1)?.checked_neg()?));
            k += 1;
        } else {
            let v = a[i].1.checked_sub(q.checked_mul(b[k].1)?)?;
            if v != 0 {
                o.push((a[i].0, v));
            }
            i += 1;
            k += 1;
        }
    }
    Some(o)
}

/// 2 本ずつの引き算: 短くなる限り `v <- v - round(<v,w>/<w,w>) w`。列を共有する相手だけ見る。`work` が尽きるまで
fn pair_reduce(vs: &mut [V], n: usize, work: &mut i64) {
    let mut of: Vec<Vec<u32>> = vec![Vec::new(); n];
    for (i, v) in vs.iter().enumerate() {
        for t in v {
            of[t.0].push(i as u32);
        }
    }
    let mut nn: Vec<f64> = vs.iter().map(|v| dot(v, v)).collect();
    let mut ord: Vec<usize> = (0..vs.len()).collect();
    let mut go = true;
    while go && *work > 0 {
        go = false;
        ord.sort_by(|&a, &b| nn[b].total_cmp(&nn[a]).then(a.cmp(&b)));
        for &i in &ord {
            let mut seen: HashSet<u32> = HashSet::default();
            let ws: Vec<u32> = vs[i].iter().flat_map(|t| of[t.0].iter().copied()).filter(|&w| w as usize != i && seen.insert(w)).collect();
            for w in ws {
                if *work <= 0 {
                    return;
                }
                let w = w as usize;
                *work -= (vs[i].len() + vs[w].len()) as i64;
                let q = (dot(&vs[i], &vs[w]) / nn[w]).round();
                if q == 0.0 || q.abs() > 1e18 || nn[w] > nn[i] {
                    continue;
                }
                if let Some(v) = sub(&vs[i], q as i128, &vs[w]) {
                    let m = dot(&v, &v);
                    if m < nn[i] - 0.5 && !v.is_empty() {
                        for t in &v {
                            of[t.0].push(i as u32);
                        }
                        vs[i] = v;
                        nn[i] = m;
                        go = true;
                    }
                }
            }
        }
        for o in of.iter_mut() {
            o.sort_unstable();
            o.dedup();
        }
    }
}

/// 浮動小数の直交化による LLL (δ = 0.99)。整数の側は厳密。`work` が尽きるか溢れたら途中で返す (基底であることは変わらない)
fn lll(vs: &mut [V], work: &mut i64) {
    let d = vs.len();
    let (mut mu, mut bb) = (vec![vec![0.0f64; d]; d], vec![0.0f64; d]);
    let gs = |k: usize, vs: &[V], mu: &mut Vec<Vec<f64>>, bb: &mut Vec<f64>, work: &mut i64| {
        let mut r = vec![0.0; k + 1];
        for j in 0..=k {
            *work -= (vs[k].len() + vs[j].len() + j) as i64;
            r[j] = dot(&vs[k], &vs[j]) - (0..j).map(|i| mu[j][i] * r[i]).sum::<f64>();
            if j < k {
                mu[k][j] = if bb[j] > 0.0 { r[j] / bb[j] } else { 0.0 };
            }
        }
        bb[k] = r[k].max(0.0);
    };
    if d < 2 {
        return;
    }
    gs(0, vs, &mut mu, &mut bb, work);
    let mut k = 1;
    while k < d && *work > 0 {
        gs(k, vs, &mut mu, &mut bb, work);
        for j in (0..k).rev() {
            let q = mu[k][j].round();
            if q != 0.0 && q.abs() < 1e15 {
                let Some(v) = sub(&vs[k], q as i128, &vs[j]) else { return };
                *work -= (vs[k].len() + vs[j].len()) as i64;
                vs[k] = v;
                for i in 0..j {
                    mu[k][i] -= q * mu[j][i];
                }
                mu[k][j] -= q;
            }
        }
        gs(k, vs, &mut mu, &mut bb, work);
        if bb[k] >= (0.99 - mu[k][k - 1] * mu[k][k - 1]) * bb[k - 1] {
            k += 1;
        } else {
            vs.swap(k, k - 1);
            gs(k - 1, vs, &mut mu, &mut bb, work);
            k = (k - 1).max(1);
        }
    }
}

fn gcd(a: i128, b: i128) -> i128 {
    if b == 0 { a.abs() } else { gcd(b, a % b) }
}

/// 列 `j0` を含む局所の核の 1 本: 触れた等式の列を、新しく触れる等式の少ない順に足し、行の消去で最初に従属になった所。`j0` を含まないものは採らない
fn local(j0: usize, rows: &[V], cols: &[V], work: &mut i64) -> Option<V> {
    // 軸の行 → (列の A の部分, 元の列の組み合わせ)
    let mut piv: BTreeMap<usize, (V, V)> = BTreeMap::new();
    let mut inrow: HashSet<usize> = HashSet::default();
    let mut had: HashSet<usize> = std::iter::once(j0).collect();
    let mut heap: std::collections::BinaryHeap<std::cmp::Reverse<(usize, usize, usize)>> = Default::default();
    let mut tick = 0;
    heap.push(std::cmp::Reverse((0, 0, j0)));
    while let Some(std::cmp::Reverse((key, _, j))) = heap.pop() {
        if *work <= 0 {
            return None;
        }
        let new = cols[j].iter().filter(|t| !inrow.contains(&t.0)).count();
        if new < key && j != j0 {
            tick += 1;
            heap.push(std::cmp::Reverse((new, tick, j)));
            continue;
        }
        let (mut a, mut u): (V, V) = (cols[j].clone(), vec![(j, 1)]);
        loop {
            let Some((r, h)) = a.iter().find(|t| piv.contains_key(&t.0)).copied() else { break };
            let (pa, pu) = &piv[&r];
            let ph = pa.iter().find(|t| t.0 == r).unwrap().1;
            let g = gcd(h, ph);
            let (m, q) = (ph / g, h / g);
            let sc = |v: &V| v.iter().map(|&(k, c)| c.checked_mul(m).map(|c| (k, c))).collect::<Option<V>>();
            *work -= (a.len() + u.len() + pa.len() + pu.len()) as i64;
            a = sub(&sc(&a)?, q, pa)?;
            u = sub(&sc(&u)?, q, pu)?;
            let g = a.iter().chain(&u).fold(0, |g, t| gcd(g, t.1));
            if g > 1 {
                a.iter_mut().chain(u.iter_mut()).for_each(|t| t.1 /= g);
            }
            if u.iter().any(|t| t.1.abs() > 1 << 40) || *work <= 0 {
                return None;
            }
        }
        if a.is_empty() {
            let g = u.iter().fold(0, |g, t| gcd(g, t.1));
            u.iter_mut().for_each(|t| t.1 /= g.max(1));
            if u.iter().any(|t| t.0 == j0) {
                return Some(u);
            }
            continue;
        }
        // 軸の行は、先に触れた行を優先 (どれでもよい)。ほかの軸の列に残った同じ行は、上の消去が順に消す
        let r = a[0].0;
        piv.insert(r, (a, u));
        for t in &cols[j] {
            if inrow.insert(t.0) {
                *work -= rows[t.0].len() as i64;
                for e in &rows[t.0] {
                    if had.insert(e.0) {
                        tick += 1;
                        heap.push(std::cmp::Reverse((cols[e.0].iter().filter(|t| !inrow.contains(&t.0)).count(), tick, e.0)));
                    }
                }
            }
        }
    }
    None
}

impl Kern {
    pub fn new(p: &MipProblem, _seed: u64) -> Self {
        let t = std::time::Instant::now();
        // 手間の枠: 診断なので、数秒で終わる大きさの固定の数
        let (rows, mut hv, gave) = super::super::hnf::kernel(p, 400_000_000);
        let t1 = t.elapsed().as_secs_f64();
        hv.iter_mut().for_each(|v| v.sort_unstable());
        let raw = Self::shape(&hv);
        let hraw = hv.clone();
        let mut work = 1_000_000_000i64;
        pair_reduce(&mut hv, p.n, &mut work);
        // 短くすると密になることがある (traininstance2) ので、短くする前のものも使う
        // LLL は成分をまたいでも正しいが、小さいときだけ (直交化が本数の 2 乗)
        let est = (hv.len() as i64).pow(2) * (hv.iter().map(|v| v.len()).sum::<usize>() as i64 / hv.len().max(1) as i64 + 1);
        let did = est < 100_000_000;
        if did {
            let mut w = 3_000_000_000i64;
            lll(&mut hv, &mut w);
            pair_reduce(&mut hv, p.n, &mut work);
        }
        let t2 = t.elapsed().as_secs_f64();
        let mut cols: Vec<V> = vec![Vec::new(); p.n];
        for (i, r) in rows.iter().enumerate() {
            for &(j, a) in r {
                cols[j].push((i, a));
            }
        }
        let mut lv: Vec<V> = Vec::new();
        let mut work = 300_000_000i64;
        let act: Vec<usize> = (0..p.n).filter(|&j| !cols[j].is_empty()).collect();
        let mut fail = 0usize;
        for (q, &j) in act.iter().enumerate() {
            // 1 列に、残りの枠の等分の 50 倍まで
            let share = (work / (act.len() - q) as i64).saturating_mul(50).min(work);
            let mut w = share;
            match local(j, &rows, &cols, &mut w) {
                Some(mut v) => {
                    v.sort_unstable();
                    lv.push(v);
                }
                None => fail += 1,
            }
            work -= share - w;
            if work <= 0 {
                break;
            }
        }
        let t3 = t.elapsed().as_secs_f64();
        // 「ちょうど 1 つ」の行: 0-1 列だけで係数がそろい、右辺がその係数 (裏返しは数えない)
        let one: Vec<bool> = {
            let mut o = Vec::new();
            for r in &rows {
                o.push(r.iter().all(|t| t.1 == r[0].1 && p.col_lo[t.0] == 0.0 && p.col_up[t.0] == 1.0));
            }
            o
        };
        let over = |vs: &[V]| vs.iter().filter(|v| v.iter().all(|t| cols[t.0].iter().all(|e| one[e.0]))).count();
        let cd = |vs: &[V]| vs.iter().filter(|v| v.iter().map(|t| t.1 as f64 * p.cost[t.0]).sum::<f64>().abs() > 1e-9).count();
        let js = |nm: &str, vs: &[V]| format!("\"{nm}\":{{{},\"cd\":{},\"one\":{},\"swap\":{}}}", Self::shape(vs), cd(vs), over(vs), vs.iter().filter(|v| v.len() == 2 && v[0].1 == -v[1].1).count());
        let stat = format!(
            "\"rows\":{},\"onerows\":{},\"cols\":{},\"gave\":{gave},\"raw\":{{{raw}}},\"lll\":{did},{},{},\"lfail\":{fail},\"secs\":[{t1:.3},{:.3},{:.3}]",
            rows.len(), one.iter().filter(|b| **b).count(), act.len(), js("H", &hv), js("L", &lv), t2 - t1, t3 - t2
        );
        let mut seen: HashSet<V> = HashSet::default();
        let mut vec: Vec<Vec<(u32, f64)>> = Vec::new();
        for mut v in hv.into_iter().chain(hraw).chain(lv) {
            if v.is_empty() || v.iter().any(|t| t.1.unsigned_abs() > 1 << 50) {
                continue;
            }
            if v[0].1 < 0 {
                v.iter_mut().for_each(|t| t.1 = -t.1);
            }
            if seen.insert(v.clone()) {
                // 等式を守ることを確かめる
                let mut s: BTreeMap<usize, i128> = BTreeMap::new();
                for t in &v {
                    for e in &cols[t.0] {
                        *s.entry(e.0).or_insert(0) += e.1 * t.1;
                    }
                }
                assert!(s.values().all(|z| *z == 0), "核でないベクトル");
                vec.push(v.iter().map(|t| (t.0 as u32, t.1 as f64)).collect());
            }
        }
        let mut of = vec![Vec::new(); p.n];
        for (i, v) in vec.iter().enumerate() {
            for t in v {
                of[t.0 as usize].push(i as u32);
            }
        }
        Kern { stat: format!("{stat},\"uniq\":{}", vec.len()), vec, of }
    }

    fn shape(vs: &[V]) -> String {
        let mut l: Vec<usize> = vs.iter().map(|v| v.len()).collect();
        l.sort_unstable();
        let mut c: Vec<f64> = vs.iter().map(|v| v.iter().map(|t| t.1.unsigned_abs()).max().unwrap_or(0) as f64).collect();
        c.sort_by(f64::total_cmp);
        let q = |n: usize, f: f64| ((n as f64 - 1.0) * f).max(0.0) as usize;
        format!("\"k\":{},\"nz50\":{},\"nz90\":{},\"mx50\":{:.0},\"mx90\":{:.0}", vs.len(), l.get(q(l.len(), 0.5)).unwrap_or(&0), l.get(q(l.len(), 0.9)).unwrap_or(&0), c.get(q(c.len(), 0.5)).unwrap_or(&0.0), c.get(q(c.len(), 0.9)).unwrap_or(&0.0))
    }

    /// 行 `i` の係数とベクトルの内積
    pub(super) fn row_dot<W: ChainView + ?Sized>(&self, s: &W, i: usize, d: &[(u32, f64)], w: &mut dyn FnMut(usize)) -> f64 {
        let mut g = 0.0;
        for &(j, c) in d {
            w(s.prob().cols[j as usize].len());
            s.for_col(j as usize, &mut |r, a| {
                if r == i {
                    g += a * c;
                }
            });
        }
        g
    }

    /// 終わりの解 `x` に `±t d` を 1 本足すだけで、実行可能なまま目的が良くなるか (全部の `d`)
    pub fn direct(&self, p: &MipProblem, x: &[f64]) -> String {
        let act: Vec<f64> = p.rows.iter().map(|r| r.iter().map(|&(j, a)| a * x[j]).sum()).collect();
        let (mut can, mut good, mut best) = (0usize, 0usize, 0.0f64);
        for d in &self.vec {
            let cd: f64 = d.iter().map(|&(j, c)| p.cost[j as usize] * c).sum();
            let mut dl: BTreeMap<usize, f64> = BTreeMap::new();
            for &(j, c) in d {
                for &(r, a) in &p.cols[j as usize] {
                    *dl.entry(r).or_insert(0.0) += a * c;
                }
            }
            for sg in [1.0, -1.0] {
                let ok = |t: f64| {
                    d.iter().all(|&(j, c)| { let v = x[j as usize] + sg * t * c; v >= p.col_lo[j as usize] - 1e-9 && v <= p.col_up[j as usize] + 1e-9 })
                        && dl.iter().all(|(&r, &g)| { let v = act[r] + sg * t * g; v >= p.row_lo[r] - 1e-7 && v <= p.row_up[r] + 1e-7 })
                };
                if !ok(1.0) {
                    continue;
                }
                can += 1;
                if sg * cd < -1e-9 {
                    good += 1;
                    let mut t = 1.0;
                    while t < 1e6 && ok(2.0 * t) {
                        t *= 2.0;
                    }
                    best = best.min(sg * cd * t);
                }
            }
        }
        format!("\"can\":{can},\"good\":{good},\"best\":{best:.6e}")
    }
}
