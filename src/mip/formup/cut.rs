//! 手 `c`: 網の切り口の行 (手 `k` を点の集まりへ広げたもの。材料は analysis/formup_c_20270102 の SPEC_netcut.md、証明は analysis/formsrc_20270102)。
//!
//! つり合いの行 (列が全部 0 以上の流れ、係数は ±a) を点の集まり T で品種ごとに足すと、T の中の枝は消え、`Σ v_f f ≥ d_c` が残る。負の係数の流れは
//! 0 以上なので落とす。残った流れを容量の行 `Σ a_f f ≤ C + Σ u_k x_k` ごとに `Σ v_f f ≤ t_r (C + Σ u_k x_k)`、t_r = max v_f / a_f で押さえると
//! `Σ_r t_r Σ u_k x_k ≥ b = Σ d_c − Σ_r t_r C_r`。x は 0 以上の整数なので、係数を b で切り詰めてよい (手 `k` と同じ)。
//!
//! b が 1 段の容量より大きい切り口では切り詰めが効かないので、`{x : Σ w x ≥ b}` (容量の行ごとに段は高々 1 つ) の一番破れる面も作る ([`Data::face`]):
//! α ≥ 0 で、満たす段の選び方のどれでも `α·x ≥ 1`、LP 解で `α·x*` が最小のもの。選び方は並べず、今の α で一番安い選び方を分枝で探し、
//! 1 に届かないものだけを小さい LP に足す。終わりの分枝が「どの選び方も 1 以上」の証明になる。
use super::super::problem::MipProblem;
use super::{Budget, Row};
use crate::fixhash::{HashMap, HashSet};
use crate::presolve::rowerr;

/// 容量の行 `Σ a f ≤ c + Σ u x`
struct Cap {
    c: f64,
    x: Vec<(usize, f64)>,
    flows: usize,
    /// x のうち高々 1 つだけが 1 になれる (そう言う行がある)
    one: bool,
}

/// 点の中のつり合いの行: (品種, 行, 向き)。行 × 向き ÷ 係数の大きさ で、枝の係数が両端で ±1 にそろう
type Bal = (u32, u32, f64);

pub(super) struct Data<'a> {
    p: &'a MipProblem,
    caps: Vec<Cap>,
    /// 列 → (容量の行, 係数)
    of: Vec<Option<(u32, f64)>>,
    nodes: Vec<Vec<Bal>>,
    nbr: Vec<Vec<u32>>,
}

/// 足し合わせに使う作業域
#[derive(Default)]
struct Work {
    v: HashMap<usize, f64>,
    t: HashMap<u32, f64>,
    w: HashMap<usize, f64>,
}

/// 品種の向きの決め方: 需要が正になる向き、全部そのまま、全部逆
const MODES: [i8; 3] = [0, 1, -1];

impl<'a> Data<'a> {
    pub(super) fn new(p: &'a MipProblem) -> Option<Self> {
        let bin = |j: usize| p.is_int[j] && p.col_lo[j] >= 0.0 && p.col_up[j] <= 1.0;
        let flow = |j: usize| !bin(j) && p.col_lo[j] >= 0.0;
        let (mut caps, mut of): (Vec<Cap>, Vec<Option<(u32, f64)>>) = (Vec::new(), vec![None; p.n]);
        let mut is_cap = vec![false; p.m];
        for i in 0..p.m {
            for sg in [1.0, -1.0] {
                let c = if sg > 0.0 { p.row_up[i] } else { -p.row_lo[i] };
                if !(c >= 0.0 && c.is_finite()) || rowerr::logic(&p.rows[i]) != 0.0 {
                    continue;
                }
                let (f, x): (Vec<_>, Vec<_>) = p.rows[i].iter().map(|&(j, a)| (j, sg * a)).partition(|t| t.1 > 0.0);
                if f.is_empty() || x.is_empty() || !f.iter().all(|t| flow(t.0)) || !x.iter().all(|t| p.is_int[t.0] && p.col_lo[t.0] == 0.0) {
                    continue;
                }
                is_cap[i] = true;
                let r = caps.len() as u32;
                for &(j, a) in &f {
                    if of[j].is_none_or(|(q, _)| caps[q as usize].flows < f.len()) {
                        of[j] = Some((r, a));
                    }
                }
                let x: Vec<(usize, f64)> = x.into_iter().map(|(j, a)| (j, -a)).collect();
                // `c·Σ x + (0 以上の項) ≤ c'`、c' < 2c の行
                let one = x.iter().all(|t| bin(t.0)) && p.cols[x[0].0].iter().any(|&(q, a)| {
                    let (sg, rhs) = if a > 0.0 { (1.0, p.row_up[q]) } else { (-1.0, -p.row_lo[q]) };
                    let c = a.abs();
                    rhs < 2.0 * c && rowerr::logic(&p.rows[q]) == 0.0
                        && p.rows[q].iter().all(|&(j, v)| sg * v >= 0.0 && p.col_lo[j] >= 0.0)
                        && x.iter().all(|t| p.rows[q].iter().any(|&(j, v)| j == t.0 && sg * v >= c))
                });
                caps.push(Cap { c, x, flows: f.len(), one });
                break;
            }
        }
        if caps.is_empty() {
            return None;
        }
        let bal: Vec<bool> = (0..p.m)
            .map(|i| !is_cap[i] && p.rows[i].len() >= 2 && p.rows[i].iter().all(|&(j, a)| flow(j) && a.abs() == p.rows[i][0].1.abs()) && rowerr::logic(&p.rows[i]) == 0.0)
            .collect();
        // 枝でつながったつり合いの行の成分 = 品種。どの列も 2 行まで・逆の符号になる向きを選べない行は使わない
        let mut sign = vec![0.0f64; p.m];
        let mut comm = vec![u32::MAX; p.m];
        let mut nc = 0;
        for s in (0..p.m).filter(|&i| bal[i] && p.rows[i].iter().any(|t| of[t.0].is_some())) {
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
            let mut c: Vec<u32> = p.rows[i].iter().filter_map(|t| of[t.0]).map(|t| t.0).collect();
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
        if nodes.len() < 2 {
            return None;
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
        Some(Data { p, caps, of, nodes, nbr })
    }

    /// 点の集まり `t` を向き `mode` で足した行と、`x` での左辺 ÷ 右辺。使えなければ `None`。`k.w` に切り詰める前の係数、`k.t` に使った容量の行が残る
    fn row(&self, t: &[u32], mode: i8, x: &[f64], k: &mut Work, bud: &mut Budget) -> Option<(f64, Row)> {
        let p = self.p;
        let mut rows: Vec<Bal> = t.iter().flat_map(|&v| self.nodes[v as usize].iter().copied()).collect();
        rows.sort_unstable_by_key(|b| (b.0, b.1));
        k.t.clear();
        k.w.clear();
        let (mut b, mut mag, mut exact) = (0.0f64, 0.0f64, true);
        for g in rows.chunk_by(|a, b| a.0 == b.0) {
            let need = |s: f64| -> f64 {
                g.iter().map(|&(_, i, q)| {
                    let (i, q) = (i as usize, q * s);
                    (if q > 0.0 { p.row_lo[i] } else { -p.row_up[i] }) / p.rows[i][0].1.abs()
                }).sum()
            };
            let s = match mode {
                0 if need(1.0) > 0.0 => 1.0,
                0 => -1.0,
                m => f64::from(m),
            };
            let mut d = need(s);
            if !(d > 0.0 && d.is_finite()) {
                continue;
            }
            k.v.clear();
            for &(_, i, q) in g {
                bud.spend(p.rows[i as usize].len());
                p.rows[i as usize].iter().for_each(|&(j, a)| *k.v.entry(j).or_default() += q * s * a.signum());
            }
            let mut m = g.iter().map(|t| p.row_lo[t.1 as usize].abs().min(p.row_up[t.1 as usize].abs()) / p.rows[t.1 as usize][0].1.abs()).sum::<f64>();
            exact &= d.fract() == 0.0;
            for (&j, &v) in &k.v {
                if v > 0.0 && self.of[j].is_none() {
                    d -= v * p.col_up[j];
                    m += v * p.col_up[j];
                    exact &= p.col_up[j].fract() == 0.0;
                }
            }
            if !(d > 1e-9 * m) {
                continue;
            }
            b += d;
            mag += m;
            for (&j, &v) in &k.v {
                if let (true, Some((r, a))) = (v > 0.0, self.of[j]) {
                    let e = k.t.entry(r).or_default();
                    *e = e.max(v / a);
                }
            }
        }
        for (&r, &q) in &k.t {
            let c = &self.caps[r as usize];
            b -= q * c.c;
            mag += q * c.c;
            exact &= (q * c.c).fract() == 0.0;
            for &(j, u) in &c.x {
                exact &= q.fract() == 0.0 && u.fract() == 0.0;
                *k.w.entry(j).or_default() += q * u;
            }
        }
        if !exact || mag >= 9e15 {
            b -= 1e-9 * mag;
        }
        if b <= 1e-9 * mag || k.w.len() < 2 {
            return None;
        }
        let mut c: Vec<(usize, f64)> = k.w.iter().map(|(&j, &w)| (j, w.min(b))).collect();
        c.sort_unstable_by_key(|t| t.0);
        Some((c.iter().map(|&(j, a)| a * x[j]).sum::<f64>() / b, Row { c, b }))
    }

    /// [`Self::row`] の直後の `k` から、右辺 `b` の一番破れる面 `α·x ≥ 1` を作る。`first` は初めに入れる選び方 (前の面のもの)
    fn face(&self, b: f64, x: &[f64], k: &Work, bud: &mut Budget) -> Option<(f64, Row)> {
        let p = self.p;
        // 段の組: (列, 個数, 容量)。高々 1 つの行があれば 1 組、なければ列ごとに個数を並べる
        let mut rs: Vec<u32> = k.t.keys().copied().collect();
        rs.sort_unstable();
        let mut done: HashSet<usize> = Default::default();
        let mut col: Vec<usize> = Vec::new();
        let mut grp: Vec<Vec<(usize, f64, f64)>> = Vec::new();
        for r in rs {
            let c = &self.caps[r as usize];
            let new: Vec<usize> = c.x.iter().map(|t| t.0).filter(|&j| done.insert(j)).collect();
            if c.one && new.len() == c.x.len() {
                let at = col.len();
                grp.push(new.iter().enumerate().map(|(i, j)| (at + i, 1.0, k.w[j])).collect());
                col.extend(new);
            } else {
                for j in new {
                    let (w, at) = (k.w[&j], col.len());
                    let n = p.col_up[j].min((b / w).ceil());
                    if !(bud.spend(n as usize) && n.is_finite()) {
                        return None;
                    }
                    grp.push((1..=n as usize).map(|v| (at, v as f64, v as f64 * w)).collect());
                    col.push(j);
                }
            }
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
        let y: Vec<f64> = col.iter().map(|&j| x[j].max(0.0)).collect();
        let n = col.len();
        let mut lp = crate::simplex::mip_lp::TwoStageLp::new(&vec![0.0; n], &vec![1.0; n], &y, &[], &[], &[]);
        let (mut al, mut pick) = (vec![0.0; n], Vec::new());
        loop {
            let z = cheapest(&grp, &rest, b, &al, None, &mut pick, bud)?;
            if z >= 1.0 - 1e-7 {
                break;
            }
            let mut c: Vec<(usize, f64)> = pick.clone();
            c.sort_unstable_by_key(|t| t.0);
            lp.add_rows(&[(c, 1.0, f64::INFINITY)]);
            if lp.solve(&Default::default()) != super::super::lp::LpStatus::Optimal {
                return None;
            }
            al = lp.col_values();
            al.iter_mut().for_each(|a| *a = a.clamp(0.0, 1.0));
            // 点が増えるほど α·x* は上がる。破れなくなったら面はない
            if al.iter().zip(&y).map(|(a, y)| a * y).sum::<f64>() >= 1.0 - 1e-6 {
                return None;
            }
        }
        // LP 解で 0 の列の係数は決まらないので、その列を使う一番安い選び方がちょうど 1 になるまで下げる
        for j in (0..n).filter(|&j| y[j] == 0.0) {
            if al[j] > 0.0 {
                al[j] = 0.0;
                let need = grp.iter().flatten().filter(|t| t.0 == j).map(|t| t.1).collect::<Vec<_>>();
                let mut v = 0.0f64;
                for q in need {
                    let z = cheapest(&grp, &rest, b, &al, Some((j, q)), &mut pick, bud)?;
                    v = v.max((1.0 - z) / q);
                }
                al[j] = v.clamp(0.0, 1.0);
            }
        }
        // 証明: 今の α で一番安い選び方の値を右辺にする
        let z = cheapest(&grp, &rest, b, &al, None, &mut pick, bud)?;
        let rhs = z.min(1.0) * (1.0 - 1e-9);
        let mut c: Vec<(usize, f64)> = col.iter().zip(&al).filter(|t| *t.1 > 0.0).map(|(&j, &a)| (j, a)).collect();
        c.sort_unstable_by_key(|t| t.0);
        let v = c.iter().map(|&(j, a)| a * x[j]).sum::<f64>() / rhs;
        (rhs > 0.5 && v < 1.0 - 1e-6).then_some((v, Row { c, b: rhs }))
    }

    /// LP 解 `x` が破る行: 点 1 つから始め、隣の点のうち左辺 ÷ 右辺が一番小さくなるものを足していき (全部の点の半分まで)、道の上で破れる行を全部出す
    pub(super) fn rows(&self, x: &[f64], cap: usize) -> Vec<Row> {
        let (mut out, mut bud, mut k) = (Vec::new(), Budget::new(cap), Work::default());
        let mut seen: HashSet<Vec<(usize, u64)>> = Default::default();
        let mut been: HashSet<(i8, Vec<u32>)> = Default::default();
        'start: for v in 0..self.nodes.len() as u32 {
            for m in MODES {
                let mut t = vec![v];
                loop {
                    // `t` の行と面のうち、よく破れる方を取る
                    if let Some((z, r)) = self.row(&t, m, x, &mut k, &mut bud) {
                        let (z, r) = self.face(r.b, x, &k, &mut bud).filter(|f| f.0 < z).unwrap_or((z, r));
                        if z < 1.0 - 1e-6 && seen.insert(r.c.iter().map(|&(j, a)| (j, (a / r.b).to_bits())).collect()) {
                            out.push(r);
                            bud.found();
                        }
                    }
                    if 2 * (t.len() + 1) > self.nodes.len() {
                        break;
                    }
                    if !bud.spend(1) {
                        break 'start;
                    }
                    let mut q: Vec<u32> = t.iter().flat_map(|&u| self.nbr[u as usize].iter().copied()).filter(|u| t.binary_search(u).is_err()).collect();
                    q.sort_unstable();
                    q.dedup();
                    let mut next: Option<(f64, u32)> = None;
                    for u in q {
                        let mut s = t.clone();
                        s.insert(s.partition_point(|&a| a < u), u);
                        if let Some((z, _)) = self.row(&s, m, x, &mut k, &mut bud) {
                            if next.is_none_or(|n| z < n.0) {
                                next = Some((z, u));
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
        let (mut made, mut cut, mut wide) = (0, 0, 0);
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
            let p = MipProblem::from_rows(vec![0.0; n], (0..n).map(|j| if j < nf { f64::INFINITY } else { up }).collect(), vec![0.0; n], 0.0, 1.0, (0..n).map(|j| j >= nf).collect(), rows.iter().map(|r| r.0.clone()).collect::<Vec<_>>(), rows.iter().map(|r| r.1).collect(), rows.iter().map(|r| r.2).collect());
            let Some(d) = Data::new(&p) else { continue };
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
                let bad = found.iter().any(|r| r.c.iter().map(|&(j, a)| a * y[j - nf]).sum::<f64>() < r.b * (1.0 - 1e-9));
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
        assert!(made > 200 && cut > 1000 && wide > 100, "{made} {cut} {wide}");
    }
}
