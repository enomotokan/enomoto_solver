//! 試作 `ENOMOTO_MIP_BALCUT` (既定は切。HEAD5 経由の利用者の承認、証明は analysis/facetlab_20261229 の 3 節、記録は analysis/balcut_20261229):
//! つり合いの等式と「同時に使えない組」からのカットを、根で分離する。
//!
//! 等式を下限からの量 x' = x − lo (≥ 0) で `Σ_P a x' = Σ_N b y' + d` (a, b > 0) と書く。P の列 i について、x_i > lo_i なら y_j = lo_j と分かって
//! いる j を除いた残りを N(i) とすると
//!   `a_i x'_i ≤ Σ_{j ∈ N(i)} b_j y'_j + max(d, 0)`。
//! x'_i = 0 なら右辺が 0 以上で成り立ち、x'_i > 0 なら `a_i x'_i ≤ Σ_P a x' = Σ_{N(i)} b y' + d`。等式の向きを逆にしたものも別に使う。
//!
//! - 組の見つけ方: 先に衝突グラフ (行のクリークと `conflict_edges`)。それで破れない列だけ、x_i を下限から離して伝播する (1 列 1 回、結果は使い回す)。
//! - 伝播は破れうる量の大きい列から。`credit` (根の LP の手間) を 1 口とし、1 口の間に破れた式が 1 本も増えなければ、その後は伝播しない。
//! - 値: `1` = 根のカットのループの中の分離、`f` = 普通のカットのループの前の、この式だけの段 ([`super::separation`] の `form_stage`)。
//!   `f1` で両方。`ENOMOTO_MIP_FORMSTAGE` の段には、どの値でも (`f` だけでも) 入る。
use super::clique::CliqueGraph;
use super::domain::Domain;
use super::problem::MipProblem;
use super::solvestate::RowsKey;

pub(crate) type Row = (Vec<(usize, f64)>, f64);

fn val() -> Option<&'static str> {
    env_str!("ENOMOTO_MIP_BALCUT").filter(|v| *v != "0" && *v != "off")
}

pub(crate) fn on() -> bool {
    val().is_some()
}

pub(crate) fn has(c: char) -> bool {
    val().is_some_and(|v| v.contains(c))
}

/// x_j > lo_j のときに下限に決まる列 (昇順)。`Dead` は x_j > lo_j が不可能
enum Zero {
    Unknown,
    Dead,
    List(Box<[u32]>),
}

struct Side {
    row: u32,
    /// 行の符号を裏返して使うか
    neg: bool,
    /// max(d, 0)
    d: f64,
}

pub(crate) struct Data {
    dom: Domain,
    lo: Vec<f64>,
    up: Vec<f64>,
    sides: Vec<Side>,
    zero: Vec<Zero>,
    /// まだ伝播してよいか
    open: bool,
    /// 今の口で使った手間と、見つけた破れた式の数
    seg: (f64, usize),
    /// [伝播した列, 表だけで破れた式, 伝播して破れた式]
    pub(crate) stat: [usize; 3],
}

thread_local! {
    /// 問題の中身 ([`RowsKey`]) ごとに 1 回だけ作る
    static DATA: std::cell::RefCell<Option<(RowsKey, Data)>> = const { std::cell::RefCell::new(None) };
}

/// 求解の終わりに作り置きを消す ([`super::solvestate`])
pub(crate) fn clear() -> bool {
    DATA.with(|c| c.borrow_mut().take()).is_some()
}

impl Data {
    fn new(p: &MipProblem) -> Data {
        let mut dom = Domain::new(p);
        dom.add_implications(p.n, &p.conflict_edges);
        dom.queue_fixed_binaries(p);
        let ok = dom.propagate(p);
        dom.commit_root();
        let (lo, up) = (dom.lo.clone(), dom.up.clone());
        let mut sides = Vec::new();
        if ok {
            for i in 0..p.m {
                let (r, b) = (&p.rows[i], p.row_up[i]);
                if r.len() < 3 || !b.is_finite() || p.row_lo[i] != b || !r.iter().any(|e| e.1 > 0.0) || !r.iter().any(|e| e.1 < 0.0) || r.iter().any(|e| !lo[e.0].is_finite()) {
                    continue;
                }
                let d = r.iter().fold(b, |s, &(j, c)| s - c * lo[j]);
                sides.push(Side { row: i as u32, neg: false, d: d.max(0.0) });
                sides.push(Side { row: i as u32, neg: true, d: (-d).max(0.0) });
            }
        }
        crate::ticks::add(crate::ticks::SEP, p.nnz as u64);
        Data { dom, lo, up, sides, zero: (0..p.n).map(|_| Zero::Unknown).collect(), open: true, seg: (0.0, 0), stat: [0; 3] }
    }

    /// x_j を下限から離して伝播し、下限に決まる列を控える。`stop` で途中で止めたら、そこまでに決まった分だけを使う (正しさは変わらない)
    fn probe(&mut self, p: &MipProblem, j: usize, stop: &mut dyn FnMut() -> bool) {
        let pos = self.dom.stack_len();
        let mut ok = true;
        if p.is_int[j] {
            self.dom.tighten_lower(p, j, self.lo[j] + 1.0);
            ok = self.dom.propagate_stop(p, stop) != Some(false);
        } else {
            // 連続列は「下限より上」としか言えない: x_j と 0-1 の列 z だけの行で、z を片側に置くと x_j が下限に決まるなら、z はもう片側
            for &(i, a) in &p.cols[j] {
                let r = &p.rows[i];
                if r.len() != 2 {
                    continue;
                }
                let (z, b) = if r[0].0 == j { r[1] } else { r[0] };
                if !p.is_int[z] || self.lo[z] != 0.0 || self.up[z] != 1.0 {
                    continue;
                }
                let side = if a > 0.0 { p.row_up[i] } else { p.row_lo[i] };
                if let Some(s) = [0.0, 1.0].into_iter().find(|s| side.is_finite() && (side - b * s) / a <= self.lo[j] + 1e-9) {
                    if s == 0.0 {
                        self.dom.tighten_lower(p, z, 1.0);
                    } else {
                        self.dom.tighten_upper(p, z, 0.0);
                    }
                    ok = self.dom.propagate_stop(p, stop) != Some(false);
                    if !ok {
                        break;
                    }
                }
            }
        }
        self.zero[j] = if ok {
            let mut v: Vec<u32> = self.dom.changes_since(pos).filter(|&(k, upper, _)| upper && k != j && self.up[k] > self.lo[k] + 1e-9 && self.dom.up[k] <= self.lo[k] + 1e-9).map(|(k, _, _)| k as u32).collect();
            v.sort_unstable();
            v.dedup();
            Zero::List(v.into())
        } else {
            Zero::Dead
        };
        self.dom.backtrack_to(p, pos);
    }

    /// 側 `s` の N の列と係数 b > 0。点 `x` での寄与 b y' の大きい順
    fn neg_of(&self, p: &MipProblem, x: &[f64], s: &Side) -> Vec<(usize, f64)> {
        let sg = if s.neg { -1.0 } else { 1.0 };
        let w = |e: &(usize, f64)| e.1 * (x[e.0] - self.lo[e.0]).max(0.0);
        let mut v: Vec<(usize, f64)> = p.rows[s.row as usize].iter().filter(|e| sg * e.1 < 0.0).map(|&(j, c)| (j, -sg * c)).collect();
        v.sort_by(|a, b| w(b).total_cmp(&w(a)).then(a.0.cmp(&b.0)));
        v
    }

    /// 列 `i` を選んだカット。破れていなければ `None`
    fn cut(&self, p: &MipProblem, x: &[f64], g: Option<&CliqueGraph>, s: &Side, i: usize, ai: f64, neg: &[(usize, f64)], work: &mut u64) -> Option<Row> {
        let v = ai * (x[i] - self.lo[i]) - s.d;
        let tol = 1e-6 * ai.max(s.d);
        let known: &[u32] = if let Zero::List(l) = &self.zero[i] { l } else { &[] };
        let bin = |j: usize| p.is_int[j] && p.col_lo[j] == 0.0 && p.col_up[j] == 1.0 && self.lo[j] == 0.0 && self.up[j] == 1.0;
        let g = g.filter(|_| bin(i));
        let off = |j: usize| known.binary_search(&(j as u32)).is_ok() || g.is_some_and(|g| bin(j) && g.adjacent_rows(2 * i as u32, 2 * j as u32));
        // `neg` は寄与 b y' の大きい順。両立する列だけで埋まったらそこで終わり
        let mut left = v;
        for &(j, b) in neg {
            let w = b * (x[j] - self.lo[j]).max(0.0);
            *work += 1;
            if w <= 0.0 {
                break;
            }
            if !off(j) {
                left -= w;
                if left <= tol {
                    return None;
                }
            }
        }
        if left <= tol {
            return None;
        }
        let mut c = vec![(i, ai)];
        let mut rhs = s.d + ai * self.lo[i];
        *work += neg.len() as u64;
        for &(j, b) in neg {
            if self.up[j] <= self.lo[j] {
                continue;
            }
            if off(j) {
                // 落とす項の係数が大きすぎると、許容の分だけ下限から離れた値が効く (ほかの候補と同じ幅 1e6)
                if b > 1e6 * ai {
                    return None;
                }
            } else {
                c.push((j, -b));
                rhs -= b * self.lo[j];
            }
        }
        c.sort_unstable_by_key(|e| e.0);
        // 右辺に残る列がないカットは x_i の上限そのもの (行のカットにはしない)
        (c.len() > 1).then_some((c, rhs))
    }

    fn separate(&mut self, p: &MipProblem, x: &[f64], g: Option<&CliqueGraph>, credit: f64, stop: &mut dyn FnMut() -> bool) -> Vec<Row> {
        let mut out: Vec<Row> = Vec::new();
        // 列 → (側, 破れうる量 ÷ 係数)
        let mut todo: Vec<(f64, usize, Vec<u32>)> = Vec::new();
        let mut at: crate::fixhash::HashMap<usize, usize> = Default::default();
        let mut work = 0u64;
        for (q, s) in self.sides.iter().enumerate() {
            let sg = if s.neg { -1.0 } else { 1.0 };
            let r = &p.rows[s.row as usize];
            work += r.len() as u64;
            let act: Vec<(usize, f64)> = r.iter().filter(|&&(j, c)| sg * c > 0.0 && self.up[j] > self.lo[j] && sg * c * (x[j] - self.lo[j]) > s.d + 1e-6 * (sg * c).max(s.d)).map(|&(j, c)| (j, sg * c)).collect();
            if act.is_empty() {
                continue;
            }
            let neg = self.neg_of(p, x, s);
            work += r.len() as u64;
            for (i, a) in act {
                if matches!(self.zero[i], Zero::Dead) {
                    continue;
                }
                if let Some(c) = self.cut(p, x, g, s, i, a, &neg, &mut work) {
                    out.push(c);
                } else if self.open && matches!(self.zero[i], Zero::Unknown) {
                    let v = x[i] - self.lo[i] - s.d / a;
                    let k = *at.entry(i).or_insert_with(|| {
                        todo.push((0.0, i, Vec::new()));
                        todo.len() - 1
                    });
                    todo[k].0 = todo[k].0.max(v);
                    todo[k].2.push(q as u32);
                }
            }
        }
        crate::ticks::add(crate::ticks::SEP, work);
        self.stat[1] += out.len();
        todo.sort_by(|a, b| b.0.total_cmp(&a.0).then(a.1.cmp(&b.1)));
        for (_, i, qs) in todo {
            if stop() {
                break;
            }
            let k0 = crate::ticks::total();
            self.probe(p, i, stop);
            self.stat[0] += 1;
            let mut work = 0u64;
            if matches!(&self.zero[i], Zero::List(l) if !l.is_empty()) {
                for q in qs {
                    let s = &self.sides[q as usize];
                    let a = p.rows[s.row as usize].iter().find(|e| e.0 == i).unwrap().1.abs();
                    let neg = self.neg_of(p, x, s);
                    work += 2 * p.rows[s.row as usize].len() as u64;
                    if let Some(c) = self.cut(p, x, g, s, i, a, &neg, &mut work) {
                        out.push(c);
                        self.stat[2] += 1;
                        self.seg.1 += 1;
                    }
                }
            }
            crate::ticks::add(crate::ticks::SEP, work);
            self.seg.0 += crate::ticks::total() - k0;
            if self.seg.0 >= credit {
                if self.seg.1 == 0 {
                    self.open = false;
                    break;
                }
                self.seg = (0.0, 0);
            }
        }
        out
    }
}

fn with<R>(p: &MipProblem, f: impl FnOnce(&mut Data) -> R) -> R {
    DATA.with(|c| {
        let mut c = c.borrow_mut();
        if c.as_ref().is_none_or(|(k, _)| !k.is(p)) {
            *c = Some((RowsKey::of(p), Data::new(p)));
        }
        f(&mut c.as_mut().unwrap().1)
    })
}

/// 使える等式があるか (なければ何も作らない)
pub(crate) fn applies(p: &MipProblem) -> bool {
    with(p, |d| !d.sides.is_empty())
}

/// 点 `x` が破るカット。`credit` は伝播の 1 口の手間 (根の LP の手間)。`p` の行・境界と `g` だけから出るので大域に成り立つ
pub(crate) fn separate(p: &MipProblem, x: &[f64], g: Option<&CliqueGraph>, credit: f64, verbose: bool, stop: &mut dyn FnMut() -> bool) -> Vec<Row> {
    if x.len() < p.n {
        return Vec::new();
    }
    with(p, |d| {
        let (t, k) = (std::time::Instant::now(), crate::ticks::total());
        let r = d.separate(p, x, g, credit, stop);
        if verbose {
            eprintln!(
                "MIP: BALCUT: {} cuts ({} sides; so far {} columns probed, {} cuts from tables, {} after probing, probing {}), work {:.3e} (root LP {:.3e}), {:.3}s",
                r.len(), d.sides.len(), d.stat[0], d.stat[1], d.stat[2], if d.open { "open" } else { "closed" }, crate::ticks::total() - k, credit, t.elapsed().as_secs_f64()
            );
        }
        r
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    const INF: f64 = f64::INFINITY;

    struct Rng(u64);
    impl Rng {
        fn n(&mut self, k: u64) -> u64 {
            self.0 = self.0.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (self.0 >> 33) % k
        }
        fn f(&mut self) -> f64 {
            self.n(1 << 20) as f64 / f64::from(1 << 20)
        }
    }

    /// つり合いの等式 1 本に、組の行・変数の上限の行・小さいナップサックを足した問題。連続列は半分の問題で最大 2 本
    fn random(g: &mut Rng) -> MipProblem {
        let n = 5 + g.n(3) as usize;
        let nc = if g.n(2) == 0 { g.n(3) as usize } else { 0 };
        let (mut lo, mut up) = (Vec::new(), Vec::new());
        for j in 0..n {
            let l = if g.n(3) == 0 { g.n(4) as f64 - 2.0 } else { 0.0 };
            // 連続列は 0-1 でない幅も混ぜる
            lo.push(l);
            up.push(l + if g.n(4) == 0 || j < nc { 1.0 + g.n(3) as f64 } else { 1.0 });
        }
        let is_int: Vec<bool> = (0..n).map(|j| j >= nc).collect();
        let (mut rows, mut rl, mut ru): (Vec<Vec<(usize, f64)>>, Vec<f64>, Vec<f64>) = (Vec::new(), Vec::new(), Vec::new());
        let mut r: Vec<(usize, f64)> = (0..n).map(|j| (j, g.n(6).min(1) as f64 * (1 + g.n(3)) as f64 * if g.n(2) == 0 { 1.0 } else { -1.0 })).collect();
        r.retain(|e| e.1 != 0.0);
        if g.n(2) == 0 {
            r.iter_mut().for_each(|e| e.1 = e.1.signum());
        }
        if r.is_empty() {
            r.push((n - 1, 1.0));
        }
        let b = r.iter().map(|e| e.1 * lo[e.0]).sum::<f64>() + g.n(4) as f64 - 1.0;
        rows.push(r);
        rl.push(b);
        ru.push(b);
        for _ in 0..2 + g.n(5) {
            let (a, c) = (g.n(n as u64) as usize, g.n(n as u64) as usize);
            if a == c {
                continue;
            }
            let (a, c) = (a.min(c), a.max(c));
            // 下限からの量で a' + c' ≤ 1 など
            let (p, q) = ((1 + g.n(2)) as f64, (1 + g.n(2)) as f64);
            let (s, base) = match g.n(4) {
                0 => (-1.0, 0.0),
                _ => (1.0, p.max(q)),
            };
            rows.push(vec![(a, p), (c, s * q)]);
            rl.push(-INF);
            ru.push(p * lo[a] + s * q * lo[c] + base);
        }
        MipProblem::from_rows(lo, up, vec![0.0; n], 0.0, 1.0, is_int, rows, rl, ru)
    }

    /// 整数列の割り当て全部で、行を満たす点がカットを破らない。連続列 (最大 2 本) は、行と境界の交点を全部調べる
    #[test]
    fn balcut_keeps_all_solutions() {
        let mut g = Rng(20261229);
        let (mut total, mut cont, mut tab, mut checked) = (0usize, 0usize, 0usize, 0usize);
        for t in 0..6000 {
            let p = random(&mut g);
            let mut d = Data::new(&p);
            let bin: Vec<bool> = (0..p.n).map(|j| p.is_int[j] && p.col_lo[j] == 0.0 && p.col_up[j] == 1.0).collect();
            let gr = CliqueGraph::build(p.n, &p.rows, &p.row_lo, &p.row_up, &bin, &p.col_lo, &p.col_up);
            let mut all: Vec<Row> = Vec::new();
            for _ in 0..8 {
                let x: Vec<f64> = (0..p.n).map(|j| p.col_lo[j] + (p.col_up[j] - p.col_lo[j]) * if g.n(3) == 0 { 0.0 } else { g.f() }).collect();
                all.extend(d.separate(&p, &x, (t % 2 == 0).then_some(&gr), if t % 3 == 0 { 0.0 } else { INF }, &mut || false));
            }
            if all.is_empty() {
                continue;
            }
            total += all.len();
            tab += d.stat[1];
            let nc = p.is_int.iter().take_while(|b| !**b).count();
            cont += usize::from(nc > 0) * all.len();
            let mut x = p.col_lo.clone();
            loop {
                // 連続列の候補の点: 行の等号・境界の 2 本ずつの交点 (1 本なら 1 本ずつ)
                let mut lines: Vec<(f64, f64, f64)> = Vec::new();
                for k in 0..nc {
                    let e = |v| if k == 0 { (1.0, 0.0, v) } else { (0.0, 1.0, v) };
                    lines.push(e(p.col_lo[k]));
                    lines.push(e(p.col_up[k]));
                }
                for (i, r) in p.rows.iter().enumerate() {
                    let c = |k: usize| if k < nc { r.iter().find(|e| e.0 == k).map_or(0.0, |e| e.1) } else { 0.0 };
                    let fix: f64 = r.iter().filter(|e| e.0 >= nc).map(|e| e.1 * x[e.0]).sum();
                    for b in [p.row_lo[i], p.row_up[i]] {
                        if b.is_finite() && (c(0) != 0.0 || c(1) != 0.0) {
                            lines.push((c(0), c(1), b - fix));
                        }
                    }
                }
                let mut pts: Vec<[f64; 2]> = Vec::new();
                match nc {
                    0 => pts.push([0.0; 2]),
                    1 => pts.extend(lines.iter().map(|l| [l.2 / l.0, 0.0])),
                    _ => {
                        for (a, l) in lines.iter().enumerate() {
                            for q in &lines[..a] {
                                let det = l.0 * q.1 - l.1 * q.0;
                                if det.abs() > 1e-9 {
                                    pts.push([(l.2 * q.1 - l.1 * q.2) / det, (l.0 * q.2 - l.2 * q.0) / det]);
                                }
                            }
                        }
                    }
                }
                for q in pts {
                    x[..nc].copy_from_slice(&q[..nc]);
                    let act = |r: &[(usize, f64)]| r.iter().map(|&(j, a)| a * x[j]).sum::<f64>();
                    if (0..nc).all(|k| x[k] >= p.col_lo[k] - 1e-9 && x[k] <= p.col_up[k] + 1e-9) && p.rows.iter().enumerate().all(|(i, r)| act(r) >= p.row_lo[i] - 1e-9 && act(r) <= p.row_up[i] + 1e-9) {
                        checked += 1;
                        for (c, b) in &all {
                            assert!(act(c) <= b + 1e-7, "{c:?} <= {b} cuts {x:?}; rows {:?} {:?} {:?} lo {:?} up {:?}", p.rows, p.row_lo, p.row_up, p.col_lo, p.col_up);
                        }
                    }
                }
                let mut j = nc;
                while j < p.n && x[j] == p.col_up[j] {
                    x[j] = p.col_lo[j];
                    j += 1;
                }
                if j == p.n {
                    break;
                }
                x[j] += 1.0;
            }
        }
        assert!(total > 3000 && cont > 500 && tab > 500 && checked > 3000, "{total} {cont} {tab} {checked}");
    }

    /// 配車の形: 節点に入る 2 本と出る 2 本、入り 1 と出 1 は同時に使えない。x1 ≤ y2 が出る
    #[test]
    fn balcut_finds_incompatible_pair() {
        let rows = vec![vec![(0, 1.0), (1, 1.0), (2, -1.0), (3, -1.0)], vec![(0, 1.0), (2, 1.0)]];
        let p = MipProblem::from_rows(vec![0.0; 4], vec![1.0; 4], vec![0.0; 4], 0.0, 1.0, vec![true; 4], rows, vec![0.0, -INF], vec![0.0, 1.0]);
        let r = Data::new(&p).separate(&p, &[0.5, 0.0, 0.5, 0.0], None, INF, &mut || false);
        assert!(r.contains(&(vec![(0, 1.0), (3, -1.0)], 0.0)) && r.contains(&(vec![(1, -1.0), (2, 1.0)], 0.0)), "{r:?}");
    }
}
