//! 手 `g`: 行の足し合わせの強化 (手 `k` と網の切り口の一般の形。設計と証明は analysis/formsrc_20270102)。
//!
//! 1. 始めの行の組と倍率を選ぶ: 1 行だけ (手 `k`)、つり合いの行を点の集まりで足したもの (網の切り口、analysis/formup_c_20270102 の SPEC_netcut.md)。
//! 2. 左辺 ≥ 右辺の向きで正の係数の残る「0-1 でない列」を、その列を整数列の容量で押さえる行 (`a f + … ≤ C + Σ u x`) を足して打ち消す。
//!    押さえる行にほかの列が混ざっていてもよい (前処理の代入で崩れた容量の行も読める)。
//! 3. 足し合わせた行を強める: 共通の CMIR ([`cuts::cmir`]) と、連続列を境界で消した `Σ w x ≥ b` の面 ([`Data::face`])。
//!
//! どの倍率でも足し合わせた行は正しいので、1・2 の選び方は効きだけに関わり、正しさは 3 の 2 つの証明で済む。
//! 係数の切り詰め `Σ min(w, b) x ≥ b` は、δ ≥ max(w, b) の MIR と同じ行 (係数 floor(−w/δ) + (frac − f0)^+ / (1 − f0) = −min(w, b) / b)。
use super::super::cuts::{self, CutVars};
use super::super::problem::MipProblem;
use super::{Budget, Row};
use crate::fixhash::{HashMap, HashSet};
use crate::presolve::rowerr;
use std::cell::Cell;

/// 点の中のつり合いの行: (品種, 行, 向き)。行 × 向き ÷ 係数の大きさ で、枝の係数が両端で ±1 にそろう
type Bal = (u32, u32, f64);

pub(super) struct Data<'a> {
    p: &'a MipProblem,
    /// 押さえる行: (行, 向き)。向き × 行 ≤ 右辺
    caps: Vec<(u32, f64)>,
    /// 列 → 押さえる行 (容量が一番小さいもの, 押さえる列が一番多いもの)
    of: Vec<(Option<u32>, Option<u32>)>,
    /// 0-1 の列 → 「高々 1 つ」の行
    one: Vec<Vec<u32>>,
    nodes: Vec<Vec<Bal>>,
    nbr: Vec<Vec<u32>>,
    /// 探し方の段 ([`Data::rows`]) と、次に見る始め方
    lv: Cell<(u8, usize)>,
    /// 時間の上限
    end: Option<std::time::Instant>,
}

/// 足し合わせの作業域。行は `Σ c x ≥ b`
struct Work {
    c: Vec<f64>,
    on: Vec<bool>,
    idx: Vec<usize>,
    b: f64,
    /// 足した量の大きさの和と、誤差なく足せたか
    mag: f64,
    exact: bool,
    terms: usize,
}

impl Work {
    fn clear(&mut self) {
        for &j in &self.idx {
            (self.c[j], self.on[j]) = (0.0, false);
        }
        self.idx.clear();
        (self.b, self.mag, self.exact, self.terms) = (0.0, 0.0, true, 0);
    }

    /// 行 i の `q` 倍を足す (q > 0 なら下限、q < 0 なら上限を使う)。その側の境界がなければ偽
    fn add(&mut self, p: &MipProblem, i: usize, q: f64, bud: &mut Budget) -> bool {
        let r = if q > 0.0 { p.row_lo[i] } else { p.row_up[i] };
        if !r.is_finite() {
            return false;
        }
        bud.spend(p.rows[i].len());
        crate::ticks::add(crate::ticks::SEP, p.rows[i].len() as u64);
        let err = rowerr::logic(&p.rows[i]);
        self.b += q * r - q.abs() * err;
        self.mag += (q * r).abs();
        self.exact &= q.fract() == 0.0 && r.fract() == 0.0 && err == 0.0;
        self.terms += p.rows[i].len();
        for &(j, a) in &p.rows[i] {
            if !self.on[j] {
                self.on[j] = true;
                self.idx.push(j);
            }
            self.c[j] += q * a;
            self.exact &= a.fract() == 0.0;
        }
        true
    }

    /// 右辺を丸めの誤差の分だけ緩めた値
    fn rhs(&self, b: f64, mag: f64, exact: bool) -> f64 {
        if exact && mag < 9e15 { b } else { b - f64::EPSILON * mag * (self.terms + 2) as f64 }
    }
}

/// 行 `Σ c x ≥ b` の破れ ÷ 係数の長さ
fn depth(r: &Row, x: &[f64]) -> f64 {
    let (a, n) = r.c.iter().fold((0.0, 0.0), |t, &(j, c)| (t.0 + c * x[j], t.1 + c * c));
    (r.b - a) / f64::sqrt(n)
}

impl<'a> Data<'a> {
    pub(super) fn new(p: &'a MipProblem, end: Option<std::time::Instant>) -> Option<Self> {
        let bin = |j: usize| p.is_int[j] && p.col_lo[j] >= 0.0 && p.col_up[j] <= 1.0;
        let flow = |j: usize| !bin(j);
        let mut caps: Vec<(u32, f64)> = Vec::new();
        let mut of: Vec<(Option<u32>, Option<u32>)> = vec![(None, None); p.n];
        let mut key = vec![(f64::INFINITY, 0usize); p.n];
        let mut is_cap = vec![false; p.m];
        for i in 0..p.m {
            for sg in [1.0, -1.0] {
                let c = if sg > 0.0 { p.row_up[i] } else { -p.row_lo[i] };
                // 押さえる列があり、整数列が容量を出す側にある
                let up = |t: &&(usize, f64)| sg * t.1 > 0.0 && flow(t.0);
                let open = |t: &(usize, f64)| sg * t.1 < 0.0 && p.is_int[t.0] && p.col_lo[t.0].is_finite();
                let k = p.rows[i].iter().filter(up).count();
                if !c.is_finite() || k == 0 || !p.rows[i].iter().any(open) {
                    continue;
                }
                is_cap[i] = true;
                // 容量の最大: ほかの列を一番緩い境界に置いたときの右辺
                let all = c - p.rows[i].iter().filter(|t| sg * t.1 < 0.0).map(|&(j, a)| sg * a * p.col_up[j]).sum::<f64>();
                let r = caps.len() as u32;
                for &(j, a) in p.rows[i].iter().filter(up) {
                    let z = all / (sg * a);
                    if of[j].0.is_none() || z < key[j].0 {
                        (of[j].0, key[j].0) = (Some(r), z);
                    }
                    if k > key[j].1 {
                        (of[j].1, key[j].1) = (Some(r), k);
                    }
                }
                caps.push((i as u32, sg));
            }
        }
        if caps.is_empty() {
            return None;
        }
        // `c Σ x + (0 以上の項) ≤ c'`、c' < 2c の行の、係数 c 以上の 0-1 の列は高々 1 つ
        let mut one: Vec<Vec<u32>> = vec![Vec::new(); p.n];
        for (i, r) in p.rows[..p.m].iter().enumerate() {
            for (sg, b) in [(1.0, p.row_up[i]), (-1.0, -p.row_lo[i])] {
                if b.is_finite() && r.iter().all(|&(j, a)| sg * a >= 0.0 && p.col_lo[j] >= 0.0) && rowerr::logic(r) == 0.0 {
                    r.iter().filter(|t| bin(t.0) && 2.0 * sg * t.1 > b).for_each(|t| one[t.0].push(i as u32));
                }
            }
        }
        let bal: Vec<bool> = (0..p.m)
            .map(|i| !is_cap[i] && p.rows[i].len() >= 2 && p.rows[i].iter().all(|&(j, a)| flow(j) && a.abs() == p.rows[i][0].1.abs()) && rowerr::logic(&p.rows[i]) == 0.0)
            .collect();
        // 枝でつながったつり合いの行の成分 = 品種。どの列も 2 行まで・逆の符号になる向きを選べない行は使わない
        let mut sign = vec![0.0f64; p.m];
        let mut comm = vec![u32::MAX; p.m];
        let mut nc = 0;
        for s in (0..p.m).filter(|&i| bal[i] && p.rows[i].iter().any(|t| of[t.0].1.is_some())) {
            if sign[s] != 0.0 {
                continue;
            }
            sign[s] = 1.0;
            comm[s] = nc;
            let mut st = vec![s];
            while let Some(i) = st.pop() {
                for &(j, a) in &p.rows[i] {
                    let near = |sign: &[f64]| p.cols[j].iter().filter(|t| t.0 != i && bal[t.0] && sign[t.0].is_finite()).map(|t| (t.0, t.1)).collect::<Vec<_>>();
                    for (k, b) in near(&sign) {
                        let want = -sign[i] * (a * b).signum();
                        if sign[k] == 0.0 && p.rows[k].iter().all(|&(f, c)| {
                            // k を入れたとき、k の列がどれも、もう向きの決まった行と逆の符号で、2 行まで
                            let mut seen = 0;
                            p.cols[f].iter().filter(|t| t.0 != k && sign[t.0].is_finite() && sign[t.0] != 0.0).all(|t| {
                                seen += 1;
                                seen < 2 && sign[t.0] * t.1.signum() == -want * c.signum()
                            })
                        }) {
                            sign[k] = want;
                            comm[k] = nc;
                            st.push(k);
                        } else if sign[k] == 0.0 {
                            sign[k] = f64::INFINITY;
                        }
                    }
                }
            }
            nc += 1;
        }
        // 点: かかる容量の行が半分以上重なる、品種の違う行のまとまり (効きのためで、正しさには関係しない)
        let mut nodes: Vec<Vec<Bal>> = Vec::new();
        let mut sets: Vec<Vec<u32>> = Vec::new();
        let mut by_cap: HashMap<u32, Vec<u32>> = HashMap::default();
        let mut node_of = vec![u32::MAX; p.m];
        for i in (0..p.m).filter(|&i| comm[i] != u32::MAX) {
            let mut c: Vec<u32> = p.rows[i].iter().filter_map(|t| of[t.0].1).collect();
            c.sort_unstable();
            c.dedup();
            let mut hits: HashMap<u32, usize> = HashMap::default();
            c.iter().filter_map(|r| by_cap.get(r)).flatten().for_each(|&v| *hits.entry(v).or_default() += 1);
            let best = hits
                .into_iter()
                .filter(|&(v, k)| 2 * k >= c.len().max(sets[v as usize].len()) && nodes[v as usize].iter().all(|b| b.0 != comm[i]))
                .max_by_key(|&(v, k)| (k, std::cmp::Reverse(v)));
            let b = (comm[i], i as u32, sign[i]);
            node_of[i] = match best {
                Some((v, _)) => {
                    nodes[v as usize].push(b);
                    v
                }
                None => {
                    let v = nodes.len() as u32;
                    c.iter().for_each(|&r| by_cap.entry(r).or_default().push(v));
                    nodes.push(vec![b]);
                    sets.push(c);
                    v
                }
            };
        }
        let nbr = nodes
            .iter()
            .enumerate()
            .map(|(v, b)| {
                let mut q: Vec<u32> = b.iter().flat_map(|t| &p.rows[t.1 as usize]).flat_map(|t| &p.cols[t.0]).map(|t| node_of[t.0]).filter(|&u| u != u32::MAX && u as usize != v).collect();
                q.sort_unstable();
                q.dedup();
                q
            })
            .collect();
        Some(Data { p, caps, of, one, nodes, nbr, lv: Cell::new((1, 0)), end })
    }

    /// 正の係数で残った 0-1 でない列を、押さえる行 (`wide` なら押さえる列の多いもの、でなければ容量の小さいもの) を足して打ち消す。
    /// 列ごとに 1 度だけなので必ず終わる。1 本も足せなければ偽
    fn cancel(&self, w: &mut Work, wide: bool, bud: &mut Budget) -> bool {
        let (p, mut at, mut any) = (self.p, 0, false);
        while at < w.idx.len() {
            let j = w.idx[at];
            at += 1;
            let Some(r) = (if wide { self.of[j].1 } else { self.of[j].0 }) else { continue };
            if w.c[j] <= 0.0 {
                continue;
            }
            let (i, sg) = self.caps[r as usize];
            let a = p.rows[i as usize].iter().find(|t| t.0 == j).unwrap().1;
            any |= w.add(p, i as usize, -w.c[j] / a, bud);
            debug_assert!(sg * a > 0.0);
            w.c[j] = 0.0;
        }
        any
    }

    /// 足し合わせた行の連続列を境界で消し、整数列を下限からのずれ y ≥ 0 で見た `Σ w y ≥ b` (負の係数の整数列も下限で消す)
    fn base(&self, k: &Work, bud: &mut Budget) -> Option<(Vec<(usize, f64)>, f64)> {
        let p = self.p;
        bud.spend(k.idx.len());
        let (mut c, mut b, mut mag, mut exact) = (Vec::new(), k.b, k.mag, k.exact);
        for &j in k.idx.iter().filter(|&&j| k.c[j] != 0.0) {
            let a = k.c[j];
            let keep = a > 0.0 && p.is_int[j] && p.col_lo[j].is_finite();
            let t = a * if keep || a < 0.0 { p.col_lo[j] } else { p.col_up[j] };
            if !t.is_finite() {
                return None;
            }
            b -= t;
            mag += t.abs();
            exact &= t.fract() == 0.0;
            if keep {
                c.push((j, a));
            }
        }
        let b = k.rhs(b, mag, exact);
        c.sort_unstable_by_key(|t| t.0);
        (b > 1e-9 * mag && !c.is_empty()).then_some((c, b))
    }

    /// 切り詰めた `Σ min(w, b) y / b` の LP 値 (点の集まりを広げる順を決める量)
    fn score(&self, c: &[(usize, f64)], b: f64, x: &[f64]) -> f64 {
        c.iter().map(|&(j, a)| a.min(b) * (x[j] - self.p.col_lo[j])).sum::<f64>() / b
    }

    /// 足し合わせた行を強めて、LP 解が一番深く破る行を返す
    fn strong(&self, k: &Work, base: Option<&(Vec<(usize, f64)>, f64)>, x: &[f64], bud: &mut Budget) -> Option<Row> {
        let p = self.p;
        let mut idx: Vec<usize> = k.idx.iter().copied().filter(|&j| k.c[j] != 0.0).collect();
        idx.sort_unstable();
        bud.spend(idx.len());
        let neg: Vec<(usize, f64)> = idx.iter().map(|&j| (j, -k.c[j])).collect();
        let vars = CutVars { lo: &p.col_lo, up: &p.col_up, is_int: &p.is_int, x, vb: None, imp: None, rc: None };
        let m = cuts::cmir(&vars, &neg, -k.rhs(k.b, k.mag, k.exact)).map(|r| {
            let mut c: Vec<(usize, f64)> = Vec::with_capacity(r.coefs.len());
            let mut q = r.coefs;
            q.sort_unstable_by_key(|t| t.0);
            for (j, a) in q {
                match c.last_mut() {
                    Some(t) if t.0 == j => t.1 -= a,
                    _ => c.push((j, -a)),
                }
            }
            c.retain(|t| t.1 != 0.0);
            Row { c, b: -r.rhs }
        });
        let f = base.and_then(|(c, b)| self.face(c, *b, x, bud));
        [m, f].into_iter().flatten().filter(|r| !r.c.is_empty()).map(|r| (depth(&r, x), r)).filter(|t| t.0 > 1e-6).max_by(|a, b| a.0.total_cmp(&b.0)).map(|t| t.1)
    }

    /// `{y ≥ 0 整数 : Σ w y ≥ b}` (高々 1 つの行で組にした 0-1 の列は組ごとに 1 つまで) の、LP 解が一番破る面 `α·y ≥ 1`。
    /// 選び方を並べず、今の α で一番安い選び方を分枝で探し、1 に届かないものだけを小さい LP に足す。終わりの分枝が証明になる
    fn face(&self, w: &[(usize, f64)], b: f64, x: &[f64], bud: &mut Budget) -> Option<Row> {
        let p = self.p;
        let y: Vec<f64> = w.iter().map(|t| (x[t.0] - p.col_lo[t.0]).max(0.0)).collect();
        let n = w.len();
        // 組: (列, 個数, 容量)
        let mut grp: Vec<Vec<(usize, f64, f64)>> = Vec::new();
        let at: HashMap<u32, Vec<usize>> = w.iter().enumerate().flat_map(|(k, t)| self.one[t.0].iter().map(move |&r| (r, k))).fold(HashMap::default(), |mut m, (r, k)| {
            m.entry(r).or_insert_with(Vec::new).push(k);
            m
        });
        let mut free = vec![true; n];
        for k in 0..n {
            if !free[k] {
                continue;
            }
            let (j, a) = w[k];
            let best = self.one[j].iter().map(|r| at[r].iter().filter(|&&q| free[q]).copied().collect::<Vec<_>>()).max_by_key(Vec::len);
            if let Some(q) = best.filter(|q| q.len() > 1) {
                q.iter().for_each(|&q| free[q] = false);
                grp.push(q.into_iter().map(|q| (q, 1.0, w[q].1)).collect());
                continue;
            }
            free[k] = false;
            let m = (p.col_up[j] - p.col_lo[j]).min((b / a).ceil());
            if !(m.is_finite() && bud.spend(m as usize)) {
                return None;
            }
            grp.push((1..=m as usize).map(|v| (k, v as f64, v as f64 * a)).collect());
        }
        // 大きい組から決めると枝が早く閉じる
        let big = |g: &[(usize, f64, f64)]| g.iter().fold(0.0f64, |m, t| m.max(t.2));
        grp.sort_by(|a, b| big(b).total_cmp(&big(a)));
        let mut rest: Vec<f64> = grp.iter().rev().scan(0.0, |s, g| { *s += big(g); Some(*s) }).collect();
        rest.reverse();
        rest.push(0.0);
        if rest[0] < b * (1.0 - 1e-9) {
            return None;
        }
        let mut lp = crate::simplex::mip_lp::TwoStageLp::new(&vec![0.0; n], &vec![1.0; n], &y, &[], &[], &[]);
        let (mut al, mut pick) = (vec![0.0; n], Vec::new());
        while cheapest(&grp, &rest, b, &al, None, &mut pick, bud)? < 1.0 - 1e-7 {
            let mut c: Vec<(usize, f64)> = pick.clone();
            c.sort_unstable_by_key(|t| t.0);
            let k0 = crate::ticks::total();
            lp.add_rows(&[(c, 1.0, f64::INFINITY)]);
            let st = lp.solve(&Default::default());
            // 小さい LP の手間も、探す手間の口座に入れる
            if st != super::super::lp::LpStatus::Optimal || !bud.spend(((crate::ticks::total() - k0) / crate::ticks::weight(crate::ticks::LU)) as usize) {
                return None;
            }
            al = lp.col_values();
            al.iter_mut().for_each(|a| *a = a.clamp(0.0, 1.0));
            // 点が増えるほど α·y は上がる。破れなくなったら面はない
            if al.iter().zip(&y).map(|(a, y)| a * y).sum::<f64>() >= 1.0 - 1e-6 {
                return None;
            }
        }
        // LP 解で 0 の列の係数は決まらないので、その列を使う一番安い選び方がちょうど 1 になるまで下げる
        for j in (0..n).filter(|&j| y[j] == 0.0) {
            if al[j] > 0.0 {
                al[j] = 0.0;
                let mut v = 0.0f64;
                for q in grp.iter().flatten().filter(|t| t.0 == j).map(|t| t.1).collect::<Vec<_>>() {
                    v = v.max((1.0 - cheapest(&grp, &rest, b, &al, Some((j, q)), &mut pick, bud)?) / q);
                }
                al[j] = v.clamp(0.0, 1.0);
            }
        }
        // 証明: 今の α で一番安い選び方の値を右辺にする
        let mut rhs = cheapest(&grp, &rest, b, &al, None, &mut pick, bud)?.min(1.0) * (1.0 - 1e-9);
        if rhs <= 0.0 {
            return None;
        }
        let c: Vec<(usize, f64)> = w.iter().zip(&al).filter(|t| *t.1 > 0.0).map(|(t, &a)| (t.0, a)).collect();
        rhs += c.iter().map(|&(j, a)| a * p.col_lo[j]).sum::<f64>();
        Some(Row { c, b: rhs })
    }

    /// 点の集まり `t` を向き `mode` (0 = 品種ごとに需要が正になる向き、1・−1 = 全部そのまま・逆) で足し、押さえる行で打ち消す
    fn cutset(&self, t: &[u32], mode: i8, k: &mut Work, bud: &mut Budget) -> bool {
        let p = self.p;
        k.clear();
        let mut rows: Vec<Bal> = t.iter().flat_map(|&v| self.nodes[v as usize].iter().copied()).collect();
        rows.sort_unstable_by_key(|b| (b.0, b.1));
        for g in rows.chunk_by(|a, b| a.0 == b.0) {
            let mul = |&(_, i, q): &Bal, s: f64| q * s / p.rows[i as usize][0].1.abs();
            let need = |s: f64| -> f64 {
                g.iter().map(|b| (mul(b, s), b.1 as usize)).map(|(q, i)| q * if q > 0.0 { p.row_lo[i] } else { p.row_up[i] }).sum()
            };
            let s = if mode == 0 { if need(1.0) > 0.0 { 1.0 } else { -1.0 } } else { f64::from(mode) };
            let d = need(s);
            if d > 0.0 && d.is_finite() {
                g.iter().for_each(|b| {
                    k.add(p, b.1 as usize, mul(b, s), bud);
                });
            }
        }
        !k.idx.is_empty() && self.cancel(k, true, bud)
    }

    fn late(&self) -> bool {
        self.end.is_some_and(|t| std::time::Instant::now() >= t) || crate::cancel::is_cancelled()
    }

    /// LP 解 `x` が破る行。手間の小さい探し方から順に使い、行が見つかればそこで返す: 段 0 は 1 行から、段 1 は点の集まりから (どちらも CMIR)、
    /// 段 2 は全部の始め方で面も探す。段 1・2 は問題の非零の数の手間から始め、見つからない間は枠を倍にして続きから探し、合わせて `cap` を使うか
    /// 1 周したら次の段へ移る (見つけるのに要った手間の 2 倍ほどで済む)
    pub(super) fn rows(&self, x: &[f64], cap: usize) -> Vec<Row> {
        // 段 0 は手間が小さいので、毎回初めに見る
        let mut out = self.search(x, &mut Budget::new(cap), 0, &mut 0, &mut usize::MAX.clone());
        let (mut lv, mut at) = self.lv.get();
        if !out.is_empty() {
            return out;
        }
        while lv < 3 && !self.late() {
            let (mut b, mut used, mut left) = (self.p.nnz.min(cap), 0, usize::MAX);
            while used <= cap && left > 0 && out.is_empty() && !self.late() {
                let mut bud = Budget::new(b);
                out = self.search(x, &mut bud, lv, &mut at, &mut left);
                used += bud.idle.max(1);
                b = b.saturating_mul(2);
            }
            if !out.is_empty() {
                break;
            }
            (lv, at) = (lv + 1, 0);
        }
        self.lv.set((lv, at));
        out
    }

    /// 次の段へ移る。もう終わりの段なら偽
    pub(super) fn deepen(&self) -> bool {
        let lv = self.lv.get().0;
        self.lv.set((lv + 1, 0));
        lv < 2
    }

    /// 段 `lv` の始め方 (1 行、点と向き) を `at` から順に、残り `left` 個まで見る
    fn search(&self, x: &[f64], bud: &mut Budget, lv: u8, at: &mut usize, left: &mut usize) -> Vec<Row> {
        let (p, deep) = (self.p, lv == 2);
        let mut k = Work { c: vec![0.0; p.n], on: vec![false; p.n], idx: Vec::new(), b: 0.0, mag: 0.0, exact: true, terms: 0 };
        let mut out: Vec<Row> = Vec::new();
        let mut seen: HashSet<Vec<(usize, u64)>> = Default::default();
        let find = |k: &Work, bud: &mut Budget| -> Option<(f64, Row)> {
            let b = if deep { self.base(k, bud) } else { None };
            self.strong(k, b.as_ref(), x, bud).map(|r| (depth(&r, x), r))
        };
        let mut put = |r: Row| {
            let s = r.c.iter().fold(0.0f64, |m, t| m.max(t.1.abs()));
            let new = seen.insert(r.c.iter().map(|&(j, a)| (j, (a / s).to_bits())).collect());
            if new {
                out.push(r);
            }
            new
        };

        // 1 行から: 手間の小さい順
        let mut ord: Vec<(usize, u32, bool)> = Vec::new();
        for (i, r) in p.rows[..p.m].iter().enumerate().filter(|_| lv != 1) {
            for neg in [false, true] {
                let (sg, b) = if neg { (-1.0, p.row_up[i]) } else { (1.0, p.row_lo[i]) };
                let hit = |t: &&(usize, f64)| sg * t.1 > 0.0 && self.of[t.0].0.is_some();
                if b.is_finite() && r.iter().any(|t| hit(&t)) {
                    ord.push((r.len() + r.iter().filter(hit).map(|t| p.rows[self.caps[self.of[t.0].0.unwrap() as usize].0 as usize].len()).sum::<usize>(), i as u32, neg));
                }
            }
        }
        ord.sort_unstable();
        const MODES: [i8; 3] = [0, 1, -1];
        let n = ord.len() + if lv == 0 { 0 } else { 3 * self.nodes.len() };
        *left = (*left).min(n);
        let mut been: HashSet<(i8, Vec<u32>)> = Default::default();
        while *left > 0 && bud.spend(1) && !self.late() {
            *left -= 1;
            let s = *at % n;
            *at = s + 1;
            if let Some(&(_, i, neg)) = ord.get(s) {
                k.clear();
                if k.add(p, i as usize, if neg { -1.0 } else { 1.0 }, bud) && self.cancel(&mut k, false, bud) {
                    if find(&k, bud).is_some_and(|r| put(r.1)) && lv == 0 {
                        bud.found();
                    }
                }
                continue;
            }
            // 道の上で一番深く破れる行を 1 本取る。1 点から始め、切り詰めた行の LP 値が一番小さくなる隣の点を足していく (全部の点の半分まで)
            let (v, m) = (((s - ord.len()) / 3) as u32, MODES[(s - ord.len()) % 3]);
            let (mut t, mut best): (Vec<u32>, Option<(f64, Row)>) = (vec![v], None);
            loop {
                if self.cutset(&t, m, &mut k, bud) {
                    if let Some(r) = find(&k, bud).filter(|r| best.as_ref().is_none_or(|b| r.0 > b.0)) {
                        best = Some(r);
                    }
                }
                if 2 * (t.len() + 1) > self.nodes.len() || !bud.spend(1) || self.late() {
                    break;
                }
                let mut q: Vec<u32> = t.iter().flat_map(|&u| self.nbr[u as usize].iter().copied()).filter(|u| t.binary_search(u).is_err()).collect();
                q.sort_unstable();
                q.dedup();
                let mut next: Option<(f64, u32)> = None;
                for u in q {
                    let mut s = t.clone();
                    s.insert(s.partition_point(|&a| a < u), u);
                    if self.cutset(&s, m, &mut k, bud) {
                        if let Some((c, b)) = self.base(&k, bud) {
                            let z = self.score(&c, b, x);
                            if next.is_none_or(|n| z < n.0) {
                                next = Some((z, u));
                            }
                        }
                    }
                }
                let Some((_, u)) = next else { break };
                t.insert(t.partition_point(|&a| a < u), u);
                // ほかの点から来て、もう通った集まりなら、その先も同じ
                if !been.insert((m, t.clone())) {
                    break;
                }
            }
            if let Some((_, r)) = best {
                put(r);
            }
        }
        out
    }
}

/// 容量の和が b 以上になる段の選び方 (組ごとに高々 1 つ) のうち、費用 `al` が一番安いもの。`must` は必ず入れる (列, 個数)。なければ無限大。
/// 手間の枠を使い切ったら `None`
fn cheapest(grp: &[Vec<(usize, f64, f64)>], rest: &[f64], b: f64, al: &[f64], must: Option<(usize, f64)>, pick: &mut Vec<(usize, f64)>, bud: &mut Budget) -> Option<f64> {
    struct S<'a> {
        grp: &'a [Vec<(usize, f64, f64)>],
        rest: &'a [f64],
        al: &'a [f64],
        must: Option<(usize, f64)>,
        cur: Vec<(usize, f64)>,
        best: f64,
        pick: &'a mut Vec<(usize, f64)>,
        seen: usize,
        cap: usize,
    }
    impl S<'_> {
        /// 残りの組 `g..` で `b` をまかなう。今の費用は `z`
        fn go(&mut self, g: usize, b: f64, z: f64) {
            self.seen += 1;
            if self.seen > self.cap || z >= self.best || b > self.rest[g] {
                return;
            }
            if b <= 0.0 && self.must.is_none() || g == self.grp.len() {
                self.best = z;
                self.pick.clone_from(&self.cur);
                return;
            }
            let grp = self.grp;
            if let Some((j, q)) = self.must.filter(|m| grp[g].iter().any(|t| t.0 == m.0)) {
                let t = *grp[g].iter().find(|t| t.0 == j && t.1 == q).unwrap();
                self.must = None;
                self.cur.push((j, q));
                self.go(g + 1, b - t.2, z + q * self.al[j]);
                self.cur.pop();
                self.must = Some((j, q));
                return;
            }
            self.go(g + 1, b, z);
            for &(j, q, w) in &grp[g] {
                self.cur.push((j, q));
                self.go(g + 1, b - w, z + q * self.al[j]);
                self.cur.pop();
            }
        }
    }
    let cap = bud.cap.saturating_sub(bud.idle);
    let mut s = S { grp, rest, al, must, cur: Vec::new(), best: f64::INFINITY, pick, seen: 0, cap };
    // 容量の和が誤差の分だけ足りない選び方も満たすとみなす (行が弱くなる側)
    s.go(0, b * (1.0 - 1e-9), 0.0);
    let (seen, best) = (s.seen, s.best);
    bud.spend(seen);
    (seen <= cap).then_some(best)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 乱数の小さい網: 行が切る整数の段の選び方では、流れの LP が実行不能
    #[test]
    fn rows_cut_only_infeasible_designs() {
        let mut s = 3u64;
        let mut rnd = |k: u64| {
            s = s.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (s >> 33) % k
        };
        let (mut made, mut cut, mut wide, mut mixed) = (0, 0, 0, 0);
        for _ in 0..400 {
            let (nv, nq) = (3 + rnd(3) as usize, 1 + rnd(2) as usize);
            let arcs: Vec<(usize, usize)> = (0..nv).flat_map(|a| (0..nv).map(move |b| (a, b))).filter(|t| t.0 < t.1).filter(|_| rnd(4) > 0).collect();
            if arcs.len() < 2 || arcs.len() > 7 {
                continue;
            }
            let both = rnd(2) == 0;
            let ne = arcs.len();
            let nf = ne * nq * (1 + usize::from(both));
            let n = nf + ne;
            let up = [1.0, 1.0, 2.0][rnd(3) as usize];
            let mut rows: Vec<(Vec<(usize, f64)>, f64, f64)> = Vec::new();
            for q in 0..nq {
                // 源 1 つ、ほかの点の需要
                let src = rnd(nv as u64) as usize;
                let d: Vec<f64> = (0..nv).map(|v| if v == src { 0.0 } else { rnd(6) as f64 }).collect();
                let (tot, scale, loose) = (d.iter().sum::<f64>(), [1.0, -1.0, 2.0][rnd(3) as usize], rnd(3) == 0);
                for v in 0..nv {
                    let mut r = Vec::new();
                    for (e, &(a, b)) in arcs.iter().enumerate() {
                        for w in 0..1 + usize::from(both) {
                            let (a, b) = if w == 0 { (a, b) } else { (b, a) };
                            let j = (q * ne + e) * (1 + usize::from(both)) + w;
                            if a == v { r.push((j, -scale)) } else if b == v { r.push((j, scale)) }
                        }
                    }
                    let b = if v == src { -tot } else { d[v] } * scale;
                    if r.len() > 1 {
                        rows.push(if loose { if scale > 0.0 { (r, b, f64::INFINITY) } else { (r, f64::NEG_INFINITY, b) } } else { (r, b, b) });
                    } else if let Some(&t) = r.first() {
                        rows.push((vec![t], if scale > 0.0 { b } else { f64::NEG_INFINITY }, if scale > 0.0 { f64::INFINITY } else { b }));
                    }
                }
            }
            for e in 0..ne {
                let mut r: Vec<(usize, f64)> = (0..nq).flat_map(|q| (0..1 + usize::from(both)).map(move |w| (q * ne + e) * (1 + usize::from(both)) + w)).map(|j| (j, 1.0)).collect();
                r.push((nf + e, -(1.0 + rnd(9) as f64)));
                rows.push((r, f64::NEG_INFINITY, if rnd(4) == 0 { 1.0 } else { 0.0 }));
            }
            if rnd(2) == 0 {
                // 代入で崩れた形: 等式のつり合いの行の ±1 倍を容量の行に足す (解の集合は同じ)
                let (m, eq) = (rows.len() - ne, rows.iter().position(|r| r.1 == r.2 && r.0.len() > 1));
                if let Some(e) = eq {
                    let (e, s, i) = (rows[e].clone(), [1.0, -1.0][rnd(2) as usize], m + rnd(ne as u64) as usize);
                    let mut c: std::collections::BTreeMap<usize, f64> = rows[i].0.iter().copied().collect();
                    e.0.iter().for_each(|&(j, a)| *c.entry(j).or_insert(0.0) += s * a);
                    rows[i] = (c.into_iter().filter(|t| t.1 != 0.0).collect(), f64::NEG_INFINITY, rows[i].2 + s * e.1);
                    mixed += 1;
                }
            }
            let p = MipProblem::from_rows(vec![0.0; n], (0..n).map(|j| if j < nf { f64::INFINITY } else { up }).collect(), vec![0.0; n], 0.0, 1.0, (0..n).map(|j| j >= nf).collect(), rows.iter().map(|r| r.0.clone()).collect::<Vec<_>>(), rows.iter().map(|r| r.1).collect(), rows.iter().map(|r| r.2).collect());
            let Some(d) = Data::new(&p, None) else { continue };
            let x: Vec<f64> = (0..n).map(|j| if j < nf { 0.0 } else { up * rnd(50) as f64 / 100.0 }).collect();
            let found = d.rows(&x, usize::MAX >> 1);
            if found.is_empty() {
                continue;
            }
            made += found.len();
            wide += found.iter().filter(|r| r.c.len() > 2).count();
            let b = up as usize + 1;
            for code in 0..b.pow(ne as u32) {
                let y: Vec<f64> = (0..ne).map(|e| (code / b.pow(e as u32) % b) as f64).collect();
                let bad = found.iter().any(|r| r.c.iter().map(|&(j, a)| a * if j < nf { 0.0 } else { y[j - nf] }).sum::<f64>() < r.b - 1e-9 * r.b.abs().max(1.0) && r.c.iter().all(|t| t.0 >= nf));
                if bad {
                    let (mut lo, mut hi) = (p.col_lo.clone(), p.col_up.clone());
                    lo[nf..].copy_from_slice(&y);
                    hi[nf..].copy_from_slice(&y);
                    let mut lp = crate::simplex::mip_lp::TwoStageLp::new(&lo, &hi, &p.cost, &p.rows, &p.row_lo, &p.row_up);
                    assert_eq!(lp.solve(&Default::default()), super::super::super::lp::LpStatus::Infeasible, "{rows:?} {y:?} {found:?}");
                    cut += 1;
                }
            }
        }
        assert!(made > 200 && cut > 1000 && wide > 100 && mixed > 50, "{made} {cut} {wide} {mixed}");
    }
}
