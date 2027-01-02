//! 手 `l` の一般形: 一本の線につながった等式の行の流れを、「入り口 p が需要 u をまかなう割合」の列に置き換えて消す
//! (規則と証明は analysis/formup_a_20270102 の 9.2d 節 `chain_fl.py`、広げた点は analysis/formsrc_20270102 の 6.07 節)。
//!
//! 連続列だけ・下限 0 の等式の行を、2 つの行に逆の符号で出る列 (つなぎ) で結び、枝分かれのない線になる所を読む。行の倍率をそろえ、線の 1 行だけに
//! 出る列は正の係数なら入り口、負なら出口、右辺は正なら需要、負なら決まった量の入り口とする。線の上の非負の流れは、入り口から需要・出口への道と、
//! 隣りあう点の行き帰りの輪に分かれるので、割合 g(p,u) ∈ [0,1]・出口へ行く量 f(p,o) ≥ 0・輪の量 r ≥ 0 を列にし、元の列をその和に代入する
//! (容量・品種をまたぐ行・費用にもそのまま代入できる)。入り口の可変上限 `z ≤ M·文字` から `g ≤ 文字`、つなぎの可変上限から
//! 「そのつなぎをまたぐ g の和 ≤ 文字」が言える (流れが 0 でなければ文字は 1)。
//! 代入した元の列は行のない列として残し、返す前に値を戻す ([`Flow::back`])。
use super::super::problem::MipProblem;
use super::Edit;
use crate::fixhash::HashMap;
use crate::presolve::rowerr;

/// 文字 (列, 1 − 列か)
type Lit = (usize, bool);
/// (列, 流れ 1 あたりの列の値の逆数)
type Arc = Option<(usize, f64)>;

/// 見つけた線: 行の並びと倍率
pub(super) struct Found {
    lines: Vec<(Vec<usize>, Vec<f64>)>,
    /// 列ごとの可変上限 `列 ≤ M·文字`: (M, 文字, 行)
    vub: HashMap<usize, Vec<(f64, Lit, usize)>>,
}

/// 入り口: 列 (決まった量の入り口なら無し)、点、列の係数、決まった量
struct Src {
    col: Option<usize>,
    at: usize,
    c: f64,
    amt: f64,
}

const NONE: usize = usize::MAX;

struct Line {
    d: Vec<f64>,
    src: Vec<Src>,
    /// 出口 (列, 点, 係数)
    out: Vec<(usize, usize, f64)>,
    /// 点 q → q+1 のつなぎと、q+1 → q のつなぎ
    arc: [Vec<Arc>; 2],
    /// 割合の列 [入り口][点]、出口へ行く量の列 [入り口][出口]、輪の列 (なければ [`NONE`])
    g: Vec<Vec<usize>>,
    f: Vec<Vec<usize>>,
    r: Vec<usize>,
    /// 累積の列と、その和の元の列 (作った順)
    cum: Vec<(usize, Vec<usize>)>,
}

/// 代入した列の式と、線の流れ
#[derive(Default)]
pub(crate) struct Flow {
    lines: Vec<Line>,
    sub: Vec<(usize, Vec<(usize, f64)>)>,
    /// 足す列 (下限, 上限, 費用)。番号は `at` から
    pub(super) new: Vec<(f64, f64, f64)>,
    at: usize,
}

impl Flow {
    /// 代入した元の列
    pub(super) fn gone(&self) -> impl Iterator<Item = usize> + '_ {
        self.sub.iter().map(|t| t.0)
    }

    /// 置き換えた問題の点から、元の列の値を戻す
    pub(super) fn back(&self, x: &mut [f64]) {
        for (j, e) in &self.sub {
            x[*j] = e.iter().map(|&(k, a)| a * x[k]).sum();
        }
    }

    /// 元の問題の点に、足す列の値を付ける
    pub(super) fn forward(&self, x: &mut Vec<f64>) {
        x.resize(self.at + self.new.len(), 0.0);
        for l in &self.lines {
            l.forward(x);
        }
    }
}

impl Line {
    fn forward(&self, x: &mut [f64]) {
        let n = self.d.len();
        let val = |a: &Arc, x: &[f64]| a.map_or(0.0, |(j, c)| (x[j] * c).max(0.0));
        let mut fl = [0, 1].map(|s| self.arc[s].iter().map(|a| val(a, x)).collect::<Vec<f64>>());
        for q in 0..n - 1 {
            let t = fl[0][q].min(fl[1][q]);
            fl[0][q] -= t;
            fl[1][q] -= t;
            if self.r[q] != NONE {
                x[self.r[q]] = t;
            }
        }
        let mut pool: Vec<Vec<(usize, f64)>> = vec![Vec::new(); n];
        for (a, s) in self.src.iter().enumerate() {
            pool[s.at].push((a, s.col.map_or(s.amt, |j| (x[j] * s.c).max(0.0))));
        }
        // 輪を除いた流れは、入る枝の元が全部済んだ点から順に配れる
        let mut wait: Vec<usize> = (0..n).map(|t| usize::from(t > 0 && fl[0][t - 1] > 0.0) + usize::from(t + 1 < n && fl[1][t] > 0.0)).collect();
        let mut st: Vec<usize> = (0..n).filter(|&t| wait[t] == 0).collect();
        while let Some(t) = st.pop() {
            let mut have = std::mem::take(&mut pool[t]);
            let mut take = |mut q: f64, put: &mut dyn FnMut(usize, f64)| {
                while q > 0.0 {
                    let Some(l) = have.last_mut() else { break };
                    let v = l.1.min(q);
                    put(l.0, v);
                    l.1 -= v;
                    q -= v;
                    if l.1 <= 0.0 {
                        have.pop();
                    }
                }
            };
            if self.d[t] > 0.0 {
                take(self.d[t], &mut |a, v| {
                    if self.g[a][t] != NONE {
                        x[self.g[a][t]] += v / self.d[t];
                    }
                });
            }
            for (b, o) in self.out.iter().enumerate().filter(|o| o.1.1 == t) {
                let q = x[o.0] * o.2;
                take(q, &mut |a, v| {
                    if self.f[a][b] != NONE {
                        x[self.f[a][b]] += v;
                    }
                });
            }
            for (s, q, to) in [(0, t, t + 1), (1, t.wrapping_sub(1), t.wrapping_sub(1))] {
                if q < n - 1 && fl[s][q] > 0.0 {
                    take(fl[s][q], &mut |a, v| pool[to].push((a, v)));
                    wait[to] -= 1;
                    if wait[to] == 0 {
                        st.push(to);
                    }
                }
            }
        }
        for (k, of) in &self.cum {
            x[*k] = of.iter().map(|&j| x[j]).sum();
        }
    }
}

/// 線を探す (問題を数回なめるだけ)。見るのは初めの `n0` 列だけの行。強まりようのない線 (可変上限の付いた入り口もつなぎもない) は出さない
pub(super) fn find(p: &MipProblem, n0: usize) -> Option<Found> {
    let bal: Vec<bool> = (0..p.m)
        .map(|i| p.row_lo[i] == p.row_up[i] && p.rows[i].len() > 1 && p.rows[i].iter().all(|t| t.0 < n0 && !p.is_int[t.0] && p.col_lo[t.0] == 0.0) && rowerr::logic(&p.rows[i]) == 0.0)
        .collect();
    // つなぎの候補で隣り合う行 (高々 2 つ。3 つ目が出たら線ではない)
    let mut nb: Vec<Vec<usize>> = vec![Vec::new(); p.m];
    for j in (0..n0).filter(|&j| !p.is_int[j]) {
        let mut r = p.cols[j].iter().filter(|t| bal[t.0]);
        if let (Some(a), Some(b), None) = (r.next(), r.next(), r.next()) {
            if a.1 * b.1 < 0.0 {
                for (u, v) in [(a.0, b.0), (b.0, a.0)] {
                    if nb[u].len() < 3 && !nb[u].contains(&v) {
                        nb[u].push(v);
                    }
                }
            }
        }
    }
    let mut seen = vec![false; p.m];
    let mut lines = Vec::new();
    for s in 0..p.m {
        if seen[s] || nb[s].len() != 1 {
            continue;
        }
        let (mut v, mut prev, mut next) = (vec![s], s, nb[s][0]);
        let ok = loop {
            v.push(next);
            match nb[next].len() {
                1 => break true,
                2 => (prev, next) = (next, if nb[next][0] == prev { nb[next][1] } else { nb[next][0] }),
                _ => break false,
            }
        };
        v.iter().for_each(|&i| seen[i] = true);
        if let Some(w) = ok.then(|| scale(p, &v, &bal)).flatten() {
            lines.push((v, w));
        }
    }
    if lines.is_empty() {
        return None;
    }
    let mut vub: HashMap<usize, Vec<(f64, Lit, usize)>> = HashMap::default();
    for i in (0..p.m).filter(|&i| p.rows[i].len() == 2) {
        if let Some((j, m, l)) = vub_of(p, i) {
            vub.entry(j).or_default().push((m, l, i));
        }
    }
    lines.retain(|(v, w)| {
        // 可変上限が効くのは、需要をまかなう入り口とつなぎ
        // (つなぎも、入る側の行では正の係数を持つ)
        v.iter().zip(w).any(|(&i, &w)| p.rows[i].iter().any(|&(j, a)| a * w > 0.0 && vub.contains_key(&j)))
    });
    (!lines.is_empty()).then_some(Found { lines, vub })
}

/// 行 `i` (2 列) が `連続列 ≤ M·文字` (M > 0) なら (列, M, 文字)
fn vub_of(p: &MipProblem, i: usize) -> Option<(usize, f64, Lit)> {
    let r = &p.rows[i];
    let (y, x) = if p.is_int[r[0].0] { (r[0], r[1]) } else { (r[1], r[0]) };
    if !p.is_int[y.0] || p.is_int[x.0] || p.col_lo[y.0] != 0.0 || p.col_up[y.0] != 1.0 || rowerr::logic(r) != 0.0 {
        return None;
    }
    let (b, other, s) = if x.1 > 0.0 { (p.row_up[i], p.row_lo[i], 1.0) } else { (-p.row_lo[i], -p.row_up[i], -1.0) };
    if !b.is_finite() || other.is_finite() {
        return None;
    }
    let (at0, at1) = (b / x.1.abs(), (b - s * y.1) / x.1.abs());
    if at0 == 0.0 && at1 > 0.0 {
        Some((x.0, at1, (y.0, false)))
    } else if at1 == 0.0 && at0 > 0.0 {
        Some((x.0, at0, (y.0, true)))
    } else {
        None
    }
}

/// 行の倍率。線の中の列がどれも「1 行だけ」か「隣りあう 2 行に、そろえた係数が +a と −a」でなければ流れではない (`None`)。同じ向きのつなぎは 1 本まで。
/// 向きは、需要 (正の右辺) の和が決まった量の入り口の和以上になる方
fn scale(p: &MipProblem, v: &[usize], bal: &[bool]) -> Option<Vec<f64>> {
    let pos: HashMap<usize, usize> = v.iter().enumerate().map(|(k, &i)| (i, k)).collect();
    let mut w = vec![1.0; v.len()];
    for k in 1..v.len() {
        let (a, b) = p.rows[v[k]].iter().find_map(|&(j, b)| {
            let a = p.cols[j].iter().find(|t| t.0 == v[k - 1])?.1;
            (a * b < 0.0 && p.cols[j].iter().filter(|t| bal[t.0]).count() == 2).then_some((a, b))
        })?;
        w[k] = -w[k - 1] * a / b;
        if !w[k].is_finite() || w[k] <= 0.0 {
            return None;
        }
    }
    let mut used = vec![[false; 2]; v.len()];
    for (k, &i) in v.iter().enumerate() {
        for &(j, a) in &p.rows[i] {
            let g = a * w[k];
            let mut o = p.cols[j].iter().filter_map(|t| pos.get(&t.0).filter(|&&q| q != k).map(|&q| (q, t.1 * w[q])));
            let Some((q, h)) = o.next() else { continue };
            if o.next().is_some() || q.abs_diff(k) != 1 || (g + h).abs() > 1e-12 * g.abs() {
                return None;
            }
            if q > k && std::mem::replace(&mut used[k][usize::from(g > 0.0)], true) {
                return None;
            }
        }
    }
    let t: f64 = v.iter().zip(&w).map(|(&i, w)| p.row_up[i] * w).sum();
    if t < 0.0 {
        w.iter_mut().for_each(|w| *w = -*w);
    }
    v.iter().zip(&w).any(|(&i, w)| p.row_up[i] * w > 0.0).then_some(w)
}

/// 式を列の順に並べ、同じ列をまとめる (打ち消した項は落とす)
fn tidy(mut e: Vec<(usize, f64)>) -> Vec<(usize, f64)> {
    e.sort_by_key(|t| t.0);
    let mut o: Vec<(usize, f64, f64)> = Vec::with_capacity(e.len());
    for (j, a) in e {
        match o.last_mut() {
            Some(l) if l.0 == j => (l.1, l.2) = (l.1 + a, l.2.max(a.abs())),
            _ => o.push((j, a, a.abs())),
        }
    }
    o.into_iter().filter(|t| t.1.abs() > 1e-13 * t.2).map(|t| (t.0, t.1)).collect()
}

/// 置き換えを組み立てる。作った非零の数が `cap` を越えたら諦める
pub(super) fn build(p: &MipProblem, fd: Found, cap: usize) -> Option<Edit> {
    let Found { lines, vub } = fd;
    let mut e = Edit { dead: vec![false; p.m], ..Default::default() };
    let mut fl = Flow { at: p.n, ..Default::default() };
    let mut sub: HashMap<usize, Vec<(usize, f64)>> = HashMap::default();
    // 締めた行の下での、代入した列の一番大きい値 (言えなければ無限)
    let mut imp: HashMap<usize, f64> = HashMap::default();
    let mut nz = 0usize;
    for (v, _) in &lines {
        v.iter().for_each(|&i| e.dead[i] = true);
    }
    for (v, w) in &lines {
        let n = v.len();
        let pos: HashMap<usize, usize> = v.iter().enumerate().map(|(k, &i)| (i, k)).collect();
        let b: Vec<f64> = v.iter().zip(w).map(|(&i, w)| p.row_up[i] * w).collect();
        let mut l = Line { d: b.iter().map(|b| b.max(0.0)).collect(), src: Vec::new(), out: Vec::new(), arc: [vec![None; n - 1], vec![None; n - 1]], g: Vec::new(), f: Vec::new(), r: vec![NONE; n - 1], cum: Vec::new() };
        for k in 0..n {
            for &(j, a) in &p.rows[v[k]] {
                let g = a * w[k];
                match p.cols[j].iter().find_map(|t| pos.get(&t.0).filter(|&&q| q != k)) {
                    Some(&q) if q > k => l.arc[usize::from(g > 0.0)][k] = Some((j, g.abs())),
                    Some(_) => {}
                    None if g > 0.0 => l.src.push(Src { col: Some(j), at: k, c: g, amt: 0.0 }),
                    None => l.out.push((j, k, -g)),
                }
            }
            if b[k] < 0.0 {
                l.src.push(Src { col: None, at: k, c: 1.0, amt: -b[k] });
            }
        }
        // 元の列の式 (線の中の全部の列)
        let mut ex: HashMap<usize, Vec<(usize, f64)>> = HashMap::default();
        l.src.iter().filter_map(|s| s.col).chain(l.out.iter().map(|o| o.0)).chain(l.arc.iter().flatten().flatten().map(|a| a.0)).for_each(|j| {
            ex.insert(j, Vec::new());
        });
        let mut add = |lo: f64, up: f64| {
            fl.new.push((lo, up, 0.0));
            fl.at + fl.new.len() - 1
        };
        let mut need: Vec<Vec<(usize, f64)>> = vec![Vec::new(); n];
        let mut outs_at: Vec<Vec<usize>> = vec![Vec::new(); n];
        l.out.iter().enumerate().for_each(|(b, o)| outs_at[o.1].push(b));
        for s in &l.src {
            nz += n + l.out.len();
            if nz > cap {
                return None;
            }
            let (mut g, mut f, mut own) = (vec![NONE; n], vec![NONE; l.out.len()], Vec::new());
            // 点 t から、つなぎのある限り先へ・手前へ
            for dir in [0, 1] {
                let mut u = s.at;
                let mut way: Vec<(usize, f64)> = Vec::new();
                loop {
                    if dir == 0 || u != s.at {
                        let mut put = |k: usize, q: f64| {
                            own.push((k, q));
                            way.iter().for_each(|&(j, c)| ex.get_mut(&j).unwrap().push((k, q / c)));
                            nz += way.len() + 2;
                        };
                        if l.d[u] > 0.0 {
                            g[u] = add(0.0, 1.0);
                            put(g[u], l.d[u]);
                            need[u].push((g[u], 1.0));
                        }
                        for &b in &outs_at[u] {
                            f[b] = add(0.0, f64::INFINITY);
                            put(f[b], 1.0);
                        }
                    }
                    let (q, to) = if dir == 0 { (u, u + 1) } else { (u.wrapping_sub(1), u.wrapping_sub(1)) };
                    let Some(&Some(a)) = l.arc[dir].get(q) else { break };
                    way.push(a);
                    u = to;
                    if nz > cap {
                        return None;
                    }
                }
            }
            for (b, o) in l.out.iter().enumerate().filter(|t| f[t.0] != NONE) {
                ex.get_mut(&o.0).unwrap().push((f[b], 1.0 / o.2));
            }
            match s.col {
                Some(j) => ex.get_mut(&j).unwrap().extend(own.into_iter().map(|(k, q)| (k, q / s.c))),
                None => e.add.push((tidy(own), s.amt, s.amt)),
            }
            l.g.push(g);
            l.f.push(f);
        }
        for (u, r) in need.into_iter().enumerate().filter(|t| l.d[t.0] > 0.0) {
            debug_assert!(r.iter().all(|t| t.1 == 1.0), "{u}");
            e.add.push((r, 1.0, 1.0));
        }
        // 行き帰りの輪: 減らしても費用も線の外の行も悪くならないなら要らない
        let down = |j: usize| p.cols[j].iter().all(|&(i, a)| pos.contains_key(&i) || (if a > 0.0 { p.row_lo[i] } else { -p.row_up[i] }) == f64::NEG_INFINITY);
        for q in 0..n - 1 {
            if let (Some(a), Some(b)) = (l.arc[0][q], l.arc[1][q]) {
                if p.cost[a.0] / a.1 + p.cost[b.0] / b.1 < 0.0 || !down(a.0) || !down(b.0) {
                    l.r[q] = add(0.0, f64::INFINITY);
                    for (j, c) in [a, b] {
                        ex.get_mut(&j).unwrap().push((l.r[q], 1.0 / c));
                    }
                }
            }
        }
        // 締める行。係数は min(1, M ÷ その需要の全部をまかなう列の値)
        let coef = |m: f64, full: f64| (m / full).min(1.0);
        let tie = |mut r: Vec<(usize, f64)>, (y, neg): Lit, k: f64| {
            r.push((y, if neg { k } else { -k }));
            (tidy(r), f64::NEG_INFINITY, if neg { k } else { 0.0 })
        };
        for (s, g) in l.src.iter().zip(&l.g) {
            for &(m, y, _) in s.col.and_then(|j| vub.get(&j)).into_iter().flatten() {
                for u in (0..n).filter(|&u| g[u] != NONE) {
                    e.add.push(tie(vec![(g[u], 1.0)], y, coef(m, l.d[u] / s.c)));
                }
            }
        }
        for dir in [0, 1] {
            for u in (0..n).filter(|&u| l.d[u] > 0.0) {
                // u から遠いつなぎほど、またぐ入り口は減る。遠い方から、入り口の組を足しながら累積の列にする
                let qs: Vec<usize> = if dir == 0 { (0..u).collect() } else { (u..n - 1).rev().collect() };
                let mut part: Vec<usize> = Vec::new();
                for q in qs {
                    let t = if dir == 0 { q } else { q + 1 };
                    part.extend(l.src.iter().zip(&l.g).filter(|(s, g)| s.at == t && g[u] != NONE).map(|(_, g)| g[u]));
                    let Some((j, c)) = l.arc[dir][q] else { continue };
                    let Some(vs) = vub.get(&j).filter(|_| !part.is_empty()) else { continue };
                    if part.len() > 1 {
                        let k = add(0.0, 1.0);
                        let of = std::mem::replace(&mut part, vec![k]);
                        let mut r: Vec<(usize, f64)> = of.iter().map(|&k| (k, 1.0)).collect();
                        r.push((k, -1.0));
                        nz += r.len();
                        e.add.push((tidy(r), 0.0, 0.0));
                        l.cum.push((k, of));
                    }
                    for &(m, y, _) in vs {
                        e.add.push(tie(vec![(part[0], 1.0)], y, coef(m, l.d[u] / c)));
                    }
                }
            }
        }
        // 締めた行 (g の和 ≤ 1) の下での一番大きい値。輪や出口へ行く量の列が入れば言えない
        let mut top: HashMap<usize, usize> = HashMap::default();
        l.g.iter().for_each(|g| g.iter().enumerate().filter(|t| *t.1 != NONE).for_each(|(u, &k)| {
            top.insert(k, u);
        }));
        for (j, x) in ex {
            let mut by = vec![0.0f64; n];
            let all = x.iter().all(|(k, a)| top.get(k).map(|&u| by[u] = a.max(by[u])).is_some());
            let t = if all { by.iter().sum() } else { f64::INFINITY };
            let x = tidy(x);
            match sub.get(&j) {
                // 2 本の線に出る列: 2 つの式は等しい
                Some(y) => {
                    imp.entry(j).and_modify(|z| *z = z.min(t));
                    nz += x.len() + y.len();
                    e.add.push((tidy(x.into_iter().chain(y.iter().map(|&(k, a)| (k, -a))).collect()), 0.0, 0.0));
                }
                None => {
                    imp.insert(j, t);
                    sub.insert(j, x);
                }
            }
        }
        fl.lines.push(l);
    }
    let le = |t: f64, m: f64| t <= m * (1.0 + 1e-12);
    let mut cols: Vec<usize> = sub.keys().copied().collect();
    cols.sort_unstable();
    let mut touched: Vec<usize> = Vec::new();
    for &j in &cols {
        if p.col_up[j].is_finite() && !le(imp[&j], p.col_up[j]) {
            nz += sub[&j].len();
            e.add.push((sub[&j].clone(), f64::NEG_INFINITY, p.col_up[j]));
        }
        for &(k, a) in &sub[&j] {
            fl.new[k - p.n].2 += a * p.cost[j];
        }
        // 締めた行から必ず成り立つ可変上限の行は外す
        vub.get(&j).into_iter().flatten().filter(|t| le(imp[&j], t.0)).for_each(|t| e.dead[t.2] = true);
        touched.extend(p.cols[j].iter().map(|t| t.0));
    }
    touched.sort_unstable();
    touched.dedup();
    for i in touched {
        if std::mem::replace(&mut e.dead[i], true) {
            continue;
        }
        let mut r = Vec::new();
        for &(j, a) in &p.rows[i] {
            match sub.get(&j) {
                Some(x) => r.extend(x.iter().map(|&(k, b)| (k, a * b))),
                None => r.push((j, a)),
            }
        }
        nz += r.len();
        if nz > cap {
            return None;
        }
        e.add.push((tidy(r), p.row_lo[i], p.row_up[i]));
    }
    fl.sub = cols.into_iter().map(|j| (j, sub.remove(&j).unwrap())).collect();
    e.flow = fl;
    (nz <= cap).then_some(e)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::mip::lp::{LpStatus, SolveLimits};

    fn lp(p: &MipProblem) -> Option<(f64, Vec<f64>)> {
        let mut a = crate::simplex::mip_lp::TwoStageLp::new(&p.col_lo, &p.col_up, &p.cost, &p.rows, &p.row_lo, &p.row_up);
        (a.solve(&SolveLimits::default()) == LpStatus::Optimal).then(|| (a.objective(), a.col_values()))
    }

    fn worst(p: &MipProblem, x: &[f64]) -> f64 {
        let r = (0..p.m).map(|i| {
            let t: f64 = p.rows[i].iter().map(|&(j, a)| a * x[j]).sum();
            (p.row_lo[i] - t).max(t - p.row_up[i])
        });
        r.chain((0..p.n).map(|j| (p.col_lo[j] - x[j]).max(x[j] - p.col_up[j]))).fold(0.0, f64::max)
    }

    /// 乱数の線 1〜2 本 (容量・出口・決まった量の入り口・同じ符号で 2 行に出る列・2 本の線に出る列・ほかの行つき) で、文字の値を全部試し、
    /// 前後の LP の最適値が同じこと、両向きの写しが行を破らず費用を変えないこと、根の LP が下がらないことを見る
    #[test]
    fn keeps_every_optimum() {
        let mut s = 5u64;
        let mut rnd = |k: u64| {
            s = s.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (s >> 33) % k
        };
        let (mut hit, mut pts, mut dead, mut up, mut both, mut fixed) = (0, 0, 0, 0, 0, 0);
        for it in 0..600 {
            let (mut lo, mut hi, mut cost, mut int) = (Vec::new(), Vec::new(), Vec::new(), Vec::new());
            let mut rows: Vec<(Vec<(usize, f64)>, f64, f64)> = Vec::new();
            let mut flows: Vec<usize> = Vec::new();
            let two = rnd(3) == 0;
            for line in 0..1 + usize::from(two) {
                let n = 2 + rnd(3) as usize;
                let mut d: Vec<f64> = (0..n).map(|_| rnd(6) as f64).collect();
                d[rnd(n as u64) as usize] += 1.0;
                let tot: f64 = d.iter().sum();
                if rnd(3) == 0 {
                    d[rnd(n as u64) as usize] = -(1.0 + rnd(3) as f64);
                }
                let at = rows.len();
                d.iter().for_each(|&d| rows.push((Vec::new(), d, d)));
                let mut col = |ends: &[(usize, f64)], c: f64, u: f64, lit: bool, rows: &mut Vec<(Vec<(usize, f64)>, f64, f64)>, r: &mut dyn FnMut(u64) -> u64| {
                    let g = [1.0, 1.0, 2.0, 0.5][r(4) as usize];
                    let j = lo.len();
                    (lo.push(0.0), hi.push(u), cost.push(c), int.push(false));
                    ends.iter().for_each(|&(i, a)| rows[at + i].0.push((j, a * g)));
                    if lit {
                        let m = if r(2) == 0 { (tot + 3.0) / g } else { 1.0 + r(6) as f64 };
                        let neg = r(4) == 0;
                        (lo.push(0.0), hi.push(1.0), cost.push(r(8) as f64), int.push(true));
                        rows.push(if neg { (vec![(j, 1.0), (j + 1, m)], f64::NEG_INFINITY, m) } else { (vec![(j, -1.0), (j + 1, m)], 0.0, f64::INFINITY) });
                    }
                    j
                };
                let cap = |r: &mut dyn FnMut(u64) -> u64| if r(3) == 0 { 2.0 + r(9) as f64 } else { 40.0 };
                let old = flows.clone();
                for t in 0..n {
                    for _ in 0..[1, 1, 1, 0, 2][rnd(5) as usize] {
                        let (c, u, l) = (rnd(6) as f64 - 1.0, cap(&mut rnd), rnd(3) > 0);
                        flows.push(col(&[(t, 1.0)], c, u, l, &mut rows, &mut rnd));
                    }
                    if rnd(4) == 0 {
                        let (c, u) = (rnd(6) as f64 - 3.0, cap(&mut rnd));
                        flows.push(col(&[(t, -1.0)], c, u, false, &mut rows, &mut rnd));
                    }
                    if t + 1 < n {
                        let (c, u, l) = (rnd(4) as f64, cap(&mut rnd), rnd(3) == 0);
                        flows.push(col(&[(t, -1.0), (t + 1, 1.0)], c, u, l, &mut rows, &mut rnd));
                        if rnd(2) == 0 {
                            let (c, u, l) = (rnd(5) as f64 - 2.0, cap(&mut rnd), rnd(3) == 0);
                            flows.push(col(&[(t, 1.0), (t + 1, -1.0)], c, u, l, &mut rows, &mut rnd));
                        }
                    }
                }
                if rnd(8) == 0 {
                    // 流れでない列: 2 行に同じ符号、または隣でない行
                    let (b, g) = (1 + rnd(n as u64 - 1) as usize, [1.0, -1.0][rnd(2) as usize]);
                    col(&[(0, 1.0), (b, g)], 1.0, 9.0, false, &mut rows, &mut rnd);
                }
                if line == 1 && rnd(3) > 0 {
                    // 2 本の線に出る列
                    let j = old[rnd(old.len() as u64) as usize];
                    rows[at + rnd(n as u64) as usize].0.push((j, [1.0, -1.0][rnd(2) as usize]));
                    both += 1;
                }
            }
            if rnd(2) == 0 {
                let r: Vec<(usize, f64)> = flows.iter().map(|&j| (j, [1.0, 1.0, -1.0, 0.0, 0.0, 0.0][rnd(6) as usize])).filter(|t| t.1 != 0.0).collect();
                rows.push(if rnd(3) == 0 { (r, -2.0, f64::INFINITY) } else { (r, f64::NEG_INFINITY, 6.0 + rnd(20) as f64) });
            }
            let lits: Vec<usize> = (0..lo.len()).filter(|&j| int[j]).collect();
            if lits.len() > 8 {
                continue;
            }
            for r in rows.iter_mut() {
                let m = [1.0, -1.0, 2.0][rnd(3) as usize];
                r.0.iter_mut().for_each(|t| t.1 *= m);
                r.0.sort_by_key(|t| t.0);
                (r.1, r.2) = if m > 0.0 { (r.1 * m, r.2 * m) } else { (r.2 * m, r.1 * m) };
            }
            let p = MipProblem::from_rows(lo, hi, cost, 0.0, 1.0, int, rows.iter().map(|r| r.0.clone()).collect::<Vec<_>>(), rows.iter().map(|r| r.1).collect(), rows.iter().map(|r| r.2).collect());
            let Some(e) = find(&p, p.n).and_then(|f| build(&p, f, usize::MAX)) else { continue };
            hit += 1;
            fixed += usize::from(e.flow.lines.iter().any(|l| l.src.iter().any(|s| s.col.is_none())));
            let (q, fm) = super::super::rebuild(&p, e);
            if let (Some(a), Some(b)) = (lp(&p), lp(&q)) {
                assert!(b.0 > a.0 - 1e-6, "{it}: root LP {} -> {}", a.0, b.0);
                up += usize::from(b.0 > a.0 + 1e-6);
            }
            for code in 0..1usize << lits.len() {
                let (mut a, mut b) = (p.clone(), q.clone());
                for (k, &j) in lits.iter().enumerate() {
                    let v = (code >> k & 1) as f64;
                    (a.col_lo[j], a.col_up[j], b.col_lo[j], b.col_up[j]) = (v, v, v, v);
                }
                match (lp(&a), lp(&b)) {
                    (Some((za, mut xa)), Some((zb, mut xb))) => {
                        assert!((za - zb).abs() < 1e-5, "{it} {code:b}: {za} {zb}");
                        fm.flow.back(&mut xb);
                        assert!(worst(&a, &xb[..p.n]) < 1e-6 && (p.objective(&xb[..p.n]) - zb).abs() < 1e-5, "{it} {code:b} back {}", worst(&a, &xb[..p.n]));
                        fm.flow.forward(&mut xa);
                        assert!(worst(&b, &xa) < 1e-6 && q.objective(&xa) < za + 1e-5, "{it} {code:b} forward {}", worst(&b, &xa));
                        pts += 1;
                    }
                    (None, None) => dead += 1,
                    (x, y) => panic!("{it} {code:b}: {:?} {:?}", x.map(|t| t.0), y.map(|t| t.0)),
                }
            }
        }
        assert!(hit > 150 && pts > 400 && dead > 40 && up > 40 && both > 20 && fixed > 12, "{hit} {pts} {dead} {up} {both} {fixed}");
    }
}
