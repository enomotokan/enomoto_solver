//! 診断 `ENOMOTO_MIP_RLT_LOG=<文字>` (既定は切で、付けなければ道筋は変わらない。analysis/rltcount_20261228、HEAD5 の依頼 2026-12-28):
//! 行に隠れた積 x·y (x は 0-1) を見つけ、行に x や (1−x)・y の上下限との差を掛けて線形に戻すカット (RLT カット) を数える。
//! 考え方は Bestuzheva, Gleixner, Achterberg, "Efficient Separation of RLT Cuts for Implicit and Explicit Bilinear Products"
//! (arXiv 2211.13545v3) の 3 節・4 節。式は下の形で導き直したもので、ほかのソルバーのコードは写していない。
//!
//! - `D` 検出だけ。外側の最初の根の LP の前で数えて、プロセスを終える
//! - `1` 外側の最初の根のカットのループが終わった所で、検出・分離・下界の伸び (破れた式を足して LP を解き直す) を測り、木に入らずに終える
//! - `b` 根のカットのループの前に同じことをして、効いている行をカットとして残し、ループへ進む (ループの後で終える)
//! - `n` 分離は 1 ラウンドだけ (LP に足さない)、`f` 全項が関係で置き換わった式だけを足す、`d` 1 本の関係と上下限だけの式 (掛け算をしない) だけを足す、
//!   `a` 片側の関係しかない積だけでできた式だけを足す (`f` と一緒に使うと、全項が片側の関係で置き換わった式だけ)、
//!   `q` 衝突グラフと x·x = x だけで破れる式も探す
//!
//! ## 検出
//! x = 1 のとき `s w ≤ P(y) = p0 + p1 y`、x = 0 のとき `s w ≤ Q(y) = q0 + q1 y` (s = ±1) なら、どの整数解でも
//! `s w ≤ x P(y) + (1−x) Q(y)`、つまり `(p1−q1) x y ≥ s w − q0 − q1 y − (p0−q0) x`。p1−q1 で割れば x·y を下 (か上) から抑える一次式になる。
//! 片方は x で条件の付いたもの、もう片方は同じ組の 3 列の行・含意の境界・クリーク・条件のない 2 列の行・列の境界。
//! 元の行はそれぞれ `s w ≤ P(y) + m1 (1−x)`・`s w ≤ Q(y) + m2 x` なので、[ly, uy] のどこかで −m2 < Q−P < m1 でなければ冗長として捨てる。
use super::clique::CliqueGraph;
use super::lp::{LpStatus, SolveLimits, VarStatus};
use super::lp_api::MipLp;
use super::problem::MipProblem;
use super::solver::Solver;
use crate::fixhash::HashMap;
use std::time::{Duration, Instant};

pub(crate) fn log() -> Option<&'static str> {
    env_str!("ENOMOTO_MIP_RLT_LOG").filter(|v| *v != "0" && *v != "off")
}
pub(crate) fn has(c: char) -> bool {
    log().is_some_and(|v| v.contains(c))
}

/// 試作 `ENOMOTO_MIP_RLT=<文字>` (既定は切。HEAD5 の依頼 2026-12-29、利用者の承認): 根のカットのループの始めから、この式を分離器の 1 つとして混ぜる。
/// `1` ほかの族と同じ選びに掛ける、`o` 族の中だけで選んで全部入れる、`f` 全項が関係で置き換わる式だけ (緩い式を使わない)、`a` 片側の関係だけの式、`m` 緩い式を行ごとの 1 本に絞らない。
/// サブ MIP・面の頂点・ノードでは使わない。カットの溜めの印は Below(今の刈りの上限) ([`super::knowscope`]、溜めに入れる側で付く)
fn mode() -> Option<&'static str> {
    env_str!("ENOMOTO_MIP_RLT").filter(|v| *v != "0" && *v != "off")
}
pub(crate) fn on() -> bool {
    mode().is_some()
}
pub(crate) fn opt(c: char) -> bool {
    mode().is_some_and(|v| v.contains(c))
}

/// 関係の出どころ (x の条件の付いた側 + もう片方)
const SRC: [&str; 6] = ["rel+rel", "rel+ib", "rel+clq", "rel+row2", "rel+bnd", "ib+row2"];

/// x·y を抑える一次式 `cx x + cy y + cw w + k` (`under` なら ≤ x·y、偽なら ≥ x·y)
#[derive(Clone, Copy, Debug)]
pub(crate) struct Rel {
    x: u32,
    y: u32,
    w: u32,
    cx: f64,
    cy: f64,
    cw: f64,
    k: f64,
    under: bool,
    src: u8,
}

impl Rel {
    fn at(&self, z: &[f64]) -> f64 {
        self.cx * z[self.x as usize] + self.cy * z[self.y as usize] + self.cw * z[self.w as usize] + self.k
    }
    fn lin(&self) -> Lin {
        Lin { t: [(self.x, self.cx), (self.y, self.cy), (self.w, self.cw)], k: self.k }
    }
    fn key(&self) -> u64 {
        pair(self.x, self.y)
    }
}

fn pair(a: u32, b: u32) -> u64 {
    (u64::from(a.min(b)) << 32) | u64::from(a.max(b))
}

/// 3 項までの一次式 (使わない項は係数 0)
#[derive(Clone, Copy)]
struct Lin {
    t: [(u32, f64); 3],
    k: f64,
}

impl Lin {
    fn two(a: u32, ca: f64, b: u32, cb: f64, k: f64) -> Lin {
        Lin { t: [(a, ca), (b, cb), (a, 0.0)], k }
    }
    fn at(&self, z: &[f64]) -> f64 {
        self.t.iter().map(|&(j, c)| c * z[j as usize]).sum::<f64>() + self.k
    }
}

/// x の値の下での `s w ≤ p0 + p1 y`。`m` は元の行が x の逆の値で緩む幅 (条件のない行・列の境界は 0)
#[derive(Clone, Copy)]
struct Cond {
    p0: f64,
    p1: f64,
    m: f64,
}

/// 列 w の向き s ごとの表の鍵: (x, w, s)
type Key = (u32, u32, bool);

#[derive(Default)]
struct Entry {
    /// 3 列の行から: [x = 0, x = 1] ごとに (y, 式)
    aff: [Vec<(u32, Cond)>; 2],
    /// 含意の境界の一番締まったもの
    ib: [Option<Cond>; 2],
}

#[derive(Default, Debug, Clone)]
pub(crate) struct DetStat {
    row3: usize,
    row2: usize,
    cand: u64,
    redundant: u64,
    clique_exact: u64,
    pairs_ib_row2: u64,
    truncated: bool,
}

pub(crate) struct Prods {
    rels: Vec<Rel>,
    /// 積ごとの `rels` の範囲 (`rels` は積の鍵の順なので、積 k は `rng[k]..rng[k + 1]`)
    rng: Vec<u32>,
    /// 列 a の相手と積の番号: `adj[adj_at[a]..adj_at[a + 1]]`
    adj_at: Vec<u32>,
    adj: Vec<(u32, u32)>,
    st: DetStat,
}

const EPS: f64 = 1e-9;

/// 手間の数え ([`crate::ticks::SEP`] の重みは 1 つ約 32 ns): 触った要素の数を、並びをなめるだけのもの 1 つ約 4 ns としてそろえる
const TK_CAND: u64 = 6;
const TK_REL: u64 = 60;
fn tick(n: u64) {
    crate::ticks::add(crate::ticks::SEP, n / 8 + 1);
}

fn lit(j: u32, one: bool) -> u32 {
    2 * j + u32::from(!one)
}

/// 0-1 の列 a・b の積が衝突グラフで決まるか (4 通りの組のどれかが両立しない)
fn clique_exact(g: &CliqueGraph, a: u32, b: u32) -> bool {
    [true, false].iter().any(|&u| [true, false].iter().any(|&v| g.adjacent_rows(lit(a, u), lit(b, v))))
}

/// 固定した列を右辺へ移した行の自由な項 (4 項以上なら `None`)
fn free_terms(r: &[(usize, f64)], lo: &[f64], up: &[f64]) -> Option<(Vec<(u32, f64)>, f64)> {
    let mut t = Vec::with_capacity(3);
    let mut k = 0.0;
    for &(j, a) in r {
        if a == 0.0 {
            continue;
        }
        if lo[j] >= up[j] {
            k += a * lo[j];
        } else if t.len() == 3 {
            return None;
        } else {
            t.push((j as u32, a));
        }
    }
    Some((t, k))
}

/// 3 節の検出。`cap` は関係の数の上限 (診断のメモリの守り。越えたら `truncated`)
pub(crate) fn detect(p: &MipProblem, lo: &[f64], up: &[f64], g: &CliqueGraph, cap: usize, stop: &dyn Fn() -> bool) -> Prods {
    let n = p.n;
    let bin: Vec<bool> = (0..n).map(|j| p.is_int[j] && lo[j] == 0.0 && up[j] == 1.0).collect();
    let mut st = DetStat::default();
    let mut tab: HashMap<Key, Entry> = HashMap::default();
    // 条件のない 2 列の行: (w, s) → (y, q0, q1)
    let mut row2: HashMap<(u32, bool), Vec<(u32, Cond)>> = HashMap::default();
    let gb = |w: u32, s: bool| if s { up[w as usize] } else { -lo[w as usize] };
    let put_ib = |tab: &mut HashMap<Key, Entry>, x: u32, xi: bool, w: u32, s: bool, p0: f64, m: f64| {
        let b = gb(w, s);
        if p0 >= b - EPS * (1.0 + b.abs()) {
            return;
        }
        let m = if b.is_finite() { b - p0 } else { m };
        let e = &mut tab.entry((x, w, s)).or_default().ib[usize::from(xi)];
        if e.is_none_or(|c| p0 < c.p0) {
            *e = Some(Cond { p0, p1: 0.0, m });
        }
    };
    for i in 0..p.m {
        let Some((t, k0)) = free_terms(&p.rows[i], lo, up) else { continue };
        if t.len() < 2 {
            continue;
        }
        if t.len() == 3 {
            st.row3 += 1;
        } else {
            st.row2 += 1;
        }
        for (sg, rhs) in [(1.0, p.row_up[i]), (-1.0, -p.row_lo[i])] {
            if !rhs.is_finite() {
                continue;
            }
            let d = rhs - sg * k0;
            for (ix, &(x, ax)) in t.iter().enumerate() {
                let a = sg * ax;
                for (iw, &(w, bw)) in t.iter().enumerate() {
                    if iw == ix {
                        continue;
                    }
                    let b = sg * bw;
                    let (s, q) = (b > 0.0, b.abs());
                    if t.len() == 2 {
                        // a x + b w ≤ d
                        row2.entry((w, s)).or_default().push((x, Cond { p0: d / q, p1: -a / q, m: 0.0 }));
                        if bin[x as usize] {
                            let xi = a > 0.0;
                            put_ib(&mut tab, x, xi, w, s, (if xi { d - a } else { d }) / q, a.abs() / q);
                        }
                    } else if bin[x as usize] {
                        let (y, c) = t[3 - ix - iw];
                        let xi = a > 0.0;
                        let p0 = (if xi { d - a } else { d }) / q;
                        tab.entry((x, w, s)).or_default().aff[usize::from(xi)].push((y, Cond { p0, p1: -sg * c / q, m: a.abs() / q }));
                    }
                }
            }
        }
    }
    for &(j, v, k, isup, b) in &p.implied_bounds {
        if bin[j as usize] && j != k && lo[k as usize] < up[k as usize] {
            put_ib(&mut tab, j, v, k, isup, if isup { b } else { -b }, f64::INFINITY);
        }
    }
    let mut keys: Vec<Key> = tab.keys().copied().collect();
    keys.sort_unstable();
    tick(4 * p.nnz as u64 + 16 * keys.len() as u64);
    let mut told = 0u64;
    let mut rels: Vec<Rel> = Vec::new();
    let emit = |rels: &mut Vec<Rel>, st: &mut DetStat, x: u32, w: u32, s: bool, y: u32, p1c: Cond, p0c: Cond, src: u8| {
        // p1c: x = 1 の側 (P)、p0c: x = 0 の側 (Q)
        st.cand += 1;
        let gg = p1c.p1 - p0c.p1;
        if gg.abs() <= EPS * (1.0 + p1c.p1.abs()) {
            return;
        }
        let h = |v: f64| (p0c.p0 - p1c.p0) + (p0c.p1 - p1c.p1) * v;
        let (h1, h2) = (h(lo[y as usize]), h(up[y as usize]));
        let (hmin, hmax) = (h1.min(h2), h1.max(h2));
        let tol = 1e-7 * (1.0 + p1c.p0.abs() + p0c.p0.abs());
        if !(hmax > -p0c.m + tol && hmin < p1c.m - tol) {
            st.redundant += 1;
            return;
        }
        if bin[y as usize] && clique_exact(g, x, y) {
            st.clique_exact += 1;
            return;
        }
        let sw = if s { 1.0 } else { -1.0 };
        rels.push(Rel { x, y, w, cx: -(p1c.p0 - p0c.p0) / gg, cy: -p0c.p1 / gg, cw: sw / gg, k: -p0c.p0 / gg, under: gg > 0.0, src });
    };
    for (kk, &(x, w, s)) in keys.iter().enumerate() {
        if st.cand - told >= 4096 {
            tick(TK_CAND * (st.cand - told));
            told = st.cand;
        }
        if rels.len() > cap || (kk % 256 == 0 && stop()) {
            st.truncated = true;
            break;
        }
        let e = &tab[&(x, w, s)];
        let b = gb(w, s);
        let r2 = row2.get(&(w, s)).map_or(&[][..], |v| v);
        for xi in [false, true] {
            // `c` は x = xi の側、`o` は逆の側
            let two = |c: Cond, o: Cond| if xi { (c, o) } else { (o, c) };
            for &(y, c) in &e.aff[usize::from(xi)] {
                if xi {
                    for &(y2, o) in &e.aff[0] {
                        if y2 == y {
                            emit(&mut rels, &mut st, x, w, s, y, c, o, 0);
                        }
                    }
                }
                // 逆の側の定数の境界: 含意・クリーク・列の境界のうち一番締まったもの
                let mut o = Cond { p0: b, p1: 0.0, m: 0.0 };
                let mut src = 4;
                if let Some(q) = e.ib[usize::from(!xi)] {
                    (o, src) = (q, 1);
                }
                if bin[w as usize] {
                    // x = !xi と「s w が大きい方の値」が両立しない
                    let q0 = if s { 0.0 } else { -1.0 };
                    if q0 < o.p0 - EPS && g.adjacent_rows(lit(x, !xi), lit(w, s)) {
                        (o, src) = (Cond { p0: q0, p1: 0.0, m: 1.0 }, 2);
                    }
                }
                if o.p0.is_finite() {
                    let (a, z) = two(c, o);
                    emit(&mut rels, &mut st, x, w, s, y, a, z, src);
                }
                for &(y2, o) in r2 {
                    if y2 == y {
                        let (a, z) = two(c, o);
                        emit(&mut rels, &mut st, x, w, s, y, a, z, 3);
                    }
                }
            }
            if let Some(c) = e.ib[usize::from(xi)] {
                for &(y, o) in r2 {
                    if y != x {
                        st.pairs_ib_row2 += 1;
                        let (a, z) = two(c, o);
                        emit(&mut rels, &mut st, x, w, s, y, a, z, 5);
                    }
                }
            }
        }
    }
    tick(TK_CAND * (st.cand - told) + TK_REL * rels.len() as u64);
    // 同じ積の同じ式を落とす (x と y を入れ替えて 2 度見つかる)
    let canon = |r: &Rel| if r.x < r.y { (r.cx, r.cy) } else { (r.cy, r.cx) };
    let ord = |a: &Rel, b: &Rel| {
        let (ca, cb) = (canon(a), canon(b));
        (a.key(), a.under, a.w).cmp(&(b.key(), b.under, b.w)).then(a.cw.total_cmp(&b.cw)).then(ca.0.total_cmp(&cb.0)).then(ca.1.total_cmp(&cb.1)).then(a.k.total_cmp(&b.k)).then(a.src.cmp(&b.src))
    };
    rels.sort_unstable_by(ord);
    rels.dedup_by(|b, a| {
        let (ca, cb) = (canon(a), canon(b));
        let eq = |u: f64, v: f64| (u - v).abs() <= EPS * (1.0 + u.abs());
        a.key() == b.key() && a.under == b.under && a.w == b.w && eq(a.cw, b.cw) && eq(ca.0, cb.0) && eq(ca.1, cb.1) && eq(a.k, b.k)
    });
    let mut rng: Vec<u32> = (0..rels.len()).filter(|&i| i == 0 || rels[i].key() != rels[i - 1].key()).map(|i| i as u32).collect();
    let np = rng.len();
    rng.push(rels.len() as u32);
    let mut adj_at = vec![0u32; n + 1];
    for k in 0..np {
        let r = &rels[rng[k] as usize];
        adj_at[r.x as usize + 1] += 1;
        adj_at[r.y as usize + 1] += 1;
    }
    for j in 0..n {
        adj_at[j + 1] += adj_at[j];
    }
    let mut at = adj_at.clone();
    let mut adj = vec![(0u32, 0u32); 2 * np];
    for k in 0..np {
        let r = &rels[rng[k] as usize];
        for (a, b) in [(r.x, r.y), (r.y, r.x)] {
            adj[at[a as usize] as usize] = (b, k as u32);
            at[a as usize] += 1;
        }
    }
    Prods { rels, rng, adj_at, adj, st }
}

impl Prods {
    fn len(&self) -> usize {
        self.rng.len() - 1
    }
    /// 積 k の関係
    fn of(&self, k: usize) -> &[Rel] {
        &self.rels[self.rng[k] as usize..self.rng[k + 1] as usize]
    }
    /// 列 a との積がある相手の列と、積の番号
    fn partners(&self, a: usize) -> &[(u32, u32)] {
        &self.adj[self.adj_at[a] as usize..self.adj_at[a + 1] as usize]
    }

    #[cfg(test)]
    fn get(&self, a: u32, b: u32) -> &[Rel] {
        self.partners(a as usize).iter().find(|q| q.0 == b).map_or(&[], |q| self.of(q.1 as usize))
    }

    /// 数えの 1 行: 積の数、向きごとの積の数 (下だけ・上だけ・両方・等式)、関係の数と出どころ、3 列とも 0-1 か
    fn summary(&self, p: &MipProblem) -> String {
        let (mut nu, mut no, mut nb, mut ne) = (0, 0, 0, 0);
        let mut src = [0usize; 6];
        let mut yb = 0;
        for k in 0..self.len() {
            let v = self.of(k);
            for r in v {
                src[r.src as usize] += 1;
            }
            yb += usize::from(p.is_int[v[0].x as usize] && p.is_int[v[0].y as usize]);
            let (u, o): (Vec<&Rel>, Vec<&Rel>) = v.iter().partition(|r| r.under);
            let near = |a: f64, b: f64| (a - b).abs() <= EPS * (1.0 + a.abs());
            let cxy = |r: &Rel| if r.x < r.y { (r.cx, r.cy) } else { (r.cy, r.cx) };
            if u.iter().any(|a| o.iter().any(|b| a.w == b.w && near(a.cw, b.cw) && near(a.k, b.k) && near(cxy(a).0, cxy(b).0) && near(cxy(a).1, cxy(b).1))) {
                ne += 1;
            } else if u.is_empty() {
                no += 1;
            } else if o.is_empty() {
                nu += 1;
            } else {
                nb += 1;
            }
        }
        let s: Vec<String> = SRC.iter().zip(src).map(|(a, b)| format!("{a} {b}")).collect();
        format!(
            "products {} (eq {ne}, both {nb}, under {nu}, over {no}; int*int {yb}) relations {} [{}] cand {} redundant {} clique_exact {} ib_row2_pairs {} rows3 {} rows2 {}{}",
            self.len(), self.rels.len(), s.join(", "), self.st.cand, self.st.redundant, self.st.clique_exact, self.st.pairs_ib_row2, self.st.row3, self.st.row2,
            if self.st.truncated { " TRUNCATED" } else { "" }
        )
    }
}

/// 式の型: 掛け算をしない (1 本の関係と上下限・2 本の関係)、全項が関係・等しい置き換え、ゆるい式を混ぜたが今の解では損がない、損がある
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub(crate) enum Cls {
    Direct,
    Full,
    MixTight,
    Mix,
}

pub(crate) struct Cut {
    pub(crate) row: Vec<(usize, f64)>,
    pub(crate) rhs: f64,
    pub(crate) eff: f64,
    pub(crate) cls: Cls,
    /// 関係の項を 1 つも使わない (衝突グラフと x·x = x だけ)
    clq_only: bool,
    /// 使った関係の積に、上と下の両側の関係があるものが 1 つ以上ある (偽なら片側だけの積の関係だけでできた式)
    two: bool,
    /// 掛けた行 (関係どうしの式は `u32::MAX`)
    src: u32,
}

/// 上下限からの式 (McCormick)。`under` なら a·b の下、偽なら上の、点 `z` で一番きついもの
fn mccormick(a: u32, b: u32, lo: &[f64], up: &[f64], z: &[f64], under: bool) -> Option<Lin> {
    let (la, ua, lb, ub) = (lo[a as usize], up[a as usize], lo[b as usize], up[b as usize]);
    // (b の係数になる a の境界, a の係数になる b の境界)
    let c = if under { [(la, lb), (ua, ub)] } else { [(ua, lb), (la, ub)] };
    let mut best: Option<(f64, Lin)> = None;
    for (pa, pb) in c {
        if pa.is_finite() && pb.is_finite() {
            let l = Lin::two(b, pa, a, pb, -pa * pb);
            let v = l.at(z);
            if best.as_ref().is_none_or(|q| if under { v > q.0 } else { v < q.0 }) {
                best = Some((v, l));
            }
        }
    }
    best.map(|t| t.1)
}

pub(crate) struct SepOpt {
    pub(crate) mult: bool,
    pub(crate) direct: bool,
    pub(crate) clq: bool,
    pub(crate) only_full: bool,
    /// 両側の関係のある積を使う式を返さない
    pub(crate) one_sided: bool,
}

#[derive(Default, Debug, Clone)]
pub(crate) struct SepStat {
    /// 点で破れている関係 (x·y の値より厳しい) の積の数
    viol_prod: usize,
    mults: usize,
    evals: u64,
    /// 破れた式: 型ごと (Direct, Full, MixTight, Mix)
    n: [usize; 4],
    max_eff: [f64; 4],
    clq_only: usize,
    /// [`Cut::two`] の式: 型ごと
    n2: [usize; 4],
    max_eff2: [f64; 4],
    stopped: bool,
}

/// 作業の配列 (列ごと・行の片側 × 因子ごと)
struct Work {
    val: Vec<f64>,
    on: Vec<bool>,
    nz: Vec<usize>,
}

impl Work {
    fn add(&mut self, j: usize, a: f64) {
        if a != 0.0 {
            if !self.on[j] {
                self.on[j] = true;
                self.nz.push(j);
            }
            self.val[j] += a;
        }
    }
    fn lin(&mut self, l: &Lin, c: f64, k: &mut f64) {
        for &(j, a) in &l.t {
            self.add(j as usize, a * c);
        }
        *k += c * l.k;
    }
    /// `Σ val x + k ≤ 0` をカットにして配列を空に戻す。小さい係数は境界で緩めて消す
    fn take(&mut self, k: f64, lo: &[f64], up: &[f64], z: &[f64]) -> Option<(Vec<(usize, f64)>, f64, f64)> {
        self.nz.sort_unstable();
        let nz = std::mem::take(&mut self.nz);
        let big = nz.iter().map(|&j| self.val[j].abs()).fold(0.0, f64::max);
        let mut row = Vec::with_capacity(nz.len());
        let (mut rhs, mut ok) = (-k, big > 0.0);
        let (mut act, mut nrm, mut mag) = (0.0, 0.0, k.abs());
        for &j in &nz {
            let a = self.val[j];
            self.val[j] = 0.0;
            self.on[j] = false;
            if a.abs() <= 1e-9 * big {
                if a != 0.0 {
                    let b = if a > 0.0 { lo[j] } else { up[j] };
                    rhs -= a * b;
                    ok &= b.is_finite();
                }
                continue;
            }
            act += a * z[j];
            mag = mag.max((a * z[j]).abs());
            nrm += a * a;
            row.push((j, a));
        }
        self.nz = nz;
        self.nz.clear();
        // 丸め誤差の分だけ右辺を外側へ
        rhs += 1e-10 * (1.0 + mag);
        let eff = (act - rhs) / nrm.sqrt().max(1e-12);
        (ok && !row.is_empty() && rhs.is_finite()).then_some((row, rhs, eff))
    }
}

/// 4 節の分離: 点 `z` で破れる式。掛ける列ごとに、破れた関係の相手を含む行だけを見る (行の印づけ)
#[allow(clippy::too_many_arguments)]
pub(crate) fn separate(p: &MipProblem, lo: &[f64], up: &[f64], g: &CliqueGraph, pr: &Prods, z: &[f64], opt: &SepOpt, stop: &dyn Fn() -> bool) -> (Vec<Cut>, SepStat) {
    let n = p.n;
    let mut st = SepStat::default();
    let mut out: Vec<Cut> = Vec::new();
    let mut wk = Work { val: vec![0.0; n], on: vec![false; n], nz: Vec::new() };
    let bin = |j: usize| p.is_int[j] && lo[j] == 0.0 && up[j] == 1.0;
    let min_eff = 1e-6;
    // 積ごとに一番きつい下・上の式と、積の値からのずれ
    let mut best: Vec<[Option<(f64, u32)>; 2]> = Vec::with_capacity(pr.len());
    let mut part: Vec<Vec<(u32, f64, f64)>> = vec![Vec::new(); n];
    let note = |st: &mut SepStat, c: &Cut| {
        let i = c.cls as usize;
        st.n[i] += 1;
        st.max_eff[i] = st.max_eff[i].max(c.eff);
        st.clq_only += usize::from(c.clq_only);
        if c.two {
            st.n2[i] += 1;
            st.max_eff2[i] = st.max_eff2[i].max(c.eff);
        }
    };
    for kp in 0..pr.len() {
        let (i, v) = (pr.rng[kp], pr.of(kp));
        if kp % 65536 == 0 {
            tick(4 * 65536.min(pr.len() - kp) as u64);
        }
        if kp % 65536 == 0 && stop() {
            st.stopped = true;
            return (out, st);
        }
        let (a, b) = (v[0].x, v[0].y);
        let prod = z[a as usize] * z[b as usize];
        let mut e: [Option<(f64, u32)>; 2] = [None, None];
        for (k, r) in v.iter().enumerate() {
            let val = r.at(z);
            let s = &mut e[usize::from(!r.under)];
            if s.is_none_or(|t| if r.under { val > t.0 } else { val < t.0 }) {
                *s = Some((val, i + k as u32));
            }
        }
        let tol = 1e-9 * (1.0 + prod.abs());
        let gu = e[0].map_or(0.0, |t| (t.0 - prod).max(0.0));
        let go = e[1].map_or(0.0, |t| (prod - t.0).max(0.0));
        if gu > tol || go > tol {
            st.viol_prod += 1;
            part[a as usize].push((b, gu, go));
            part[b as usize].push((a, gu, go));
        }
        best.push(e);
        if opt.direct && (gu > tol || go > tol) {
            // 下の式 ≤ 上の式。片方は関係、もう片方は関係か上下限からの式
            let u = e[0].map(|t| pr.rels[t.1 as usize].lin());
            let o = e[1].map(|t| pr.rels[t.1 as usize].lin());
            let (mu, mo) = (mccormick(a, b, lo, up, z, true), mccormick(a, b, lo, up, z, false));
            for (l, h) in [(u, mo), (mu, o), (u, o)] {
                let (Some(l), Some(h)) = (l, h) else { continue };
                if l.at(z) - h.at(z) <= tol {
                    continue;
                }
                let mut k = 0.0;
                wk.lin(&l, 1.0, &mut k);
                wk.lin(&h, -1.0, &mut k);
                if let Some((row, rhs, eff)) = wk.take(k, lo, up, z) {
                    if eff > min_eff {
                        let c = Cut { row, rhs, eff, cls: Cls::Direct, clq_only: false, two: e[0].is_some() && e[1].is_some(), src: u32::MAX };
                        note(&mut st, &c);
                        out.push(c);
                    }
                }
            }
        }
    }
    if !opt.mult {
        return (out, st);
    }
    let act: Vec<f64> = p.rows.iter().map(|r| r.iter().map(|&(j, a)| a * z[j]).sum()).collect();
    // 衝突グラフの印: 列 → ビット (0: v z = 0、1: v z = v、2: v z = z、3: v z = v + z − 1)
    let mut mk = vec![0u8; n];
    let mut mkl: Vec<u32> = Vec::new();
    // 行 × 片側 × 因子 → 得
    let mut gain = vec![0.0f64; 4 * p.m];
    let mut touched: Vec<u32> = Vec::new();
    // 今の列 v との積の番号 + 1 (なければ 0)
    let mut pno = vec![0u32; n];
    let mut last_v = None;
    for v in 0..n {
        let frac_bin = bin(v) && z[v] > 1e-6 && z[v] < 1.0 - 1e-6;
        if part[v].is_empty() && !(opt.clq && frac_bin) {
            continue;
        }
        if stop() {
            st.stopped = true;
            break;
        }
        st.mults += 1;
        if let Some(u) = last_v.replace(v) {
            for q in pr.partners(u) {
                pno[q.0 as usize] = 0;
            }
        }
        for q in pr.partners(v) {
            pno[q.0 as usize] = q.1 + 1;
        }
        let mut work = 2 * pr.partners(v).len() as u64;
        for &j in &mkl {
            mk[j as usize] = 0;
        }
        mkl.clear();
        if bin(v) {
            for one in [true, false] {
                for l in g.neighbors_rows(lit(v as u32, one)) {
                    let bit = u8::from(!one) * 2 + u8::from(l % 2 == 1);
                    let j = l / 2;
                    if mk[j as usize] == 0 {
                        mkl.push(j);
                    }
                    mk[j as usize] |= 1 << bit;
                }
            }
        }
        let zv = z[v];
        let exact = |mk: &[u8], j: usize| -> Option<Lin> {
            let (a, b) = (v as u32, j as u32);
            if lo[j] >= up[j] {
                return Some(Lin::two(a, lo[j], a, 0.0, 0.0));
            }
            if j == v {
                return bin(v).then(|| Lin::two(a, 1.0, a, 0.0, 0.0));
            }
            match mk[j] {
                0 => None,
                m if m & 1 != 0 => Some(Lin::two(a, 0.0, a, 0.0, 0.0)),
                m if m & 2 != 0 => Some(Lin::two(a, 1.0, a, 0.0, 0.0)),
                m if m & 4 != 0 => Some(Lin::two(b, 1.0, b, 0.0, 0.0)),
                _ => Some(Lin::two(a, 1.0, b, 1.0, -1.0)),
            }
        };
        touched.clear();
        let hit = |t: usize, gu: f64, go: f64, gain: &mut [f64], touched: &mut Vec<u32>| {
            for &(r, a) in &p.cols[t] {
                for (c, sg) in [(0usize, 1.0), (1, -1.0), (2, -1.0), (3, 1.0)] {
                    // c: 片側 (c & 1、1 なら下限の側) と因子 (c & 2、立っていれば u − v)。sg は a の符号にかかる
                    let side_ok = if c & 1 == 0 { p.row_up[r].is_finite() } else { p.row_lo[r].is_finite() };
                    let f_ok = if c & 2 == 0 { lo[v].is_finite() } else { up[v].is_finite() };
                    // 等式の行に u − v を掛けたものは、v − l を掛けたものと行の定数倍だけの差なので省く
                    if !side_ok || !f_ok || (c & 2 != 0 && lo[v].is_finite() && p.row_lo[r] == p.row_up[r]) {
                        continue;
                    }
                    let q = if sg * a > 0.0 { gu } else { go } * a.abs();
                    if q > 0.0 {
                        let k = 4 * r + c;
                        if gain[k] == 0.0 {
                            touched.push(k as u32);
                        }
                        gain[k] += q;
                    }
                }
            }
        };
        for &(t, gu, go) in &part[v] {
            hit(t as usize, gu, go, &mut gain, &mut touched);
        }
        if opt.clq && frac_bin {
            for &j in mkl.iter().chain([&(v as u32)]) {
                if let Some(l) = exact(&mk, j as usize) {
                    let d = l.at(z) - z[j as usize] * zv;
                    hit(j as usize, d.max(0.0), (-d).max(0.0), &mut gain, &mut touched);
                }
            }
        }
        work += 8 * touched.len() as u64 + mkl.len() as u64 + part[v].iter().map(|q| 4 * p.cols[q.0 as usize].len() as u64).sum::<u64>();
        touched.sort_unstable();
        for &kk in &touched {
            let kk = kk as usize;
            gain[kk] = 0.0;
            let (r, c) = (kk / 4, kk % 4);
            st.evals += 1;
            // 行の片側 s a z ≤ b、因子 f = σ v + φ ≥ 0。Σ s a σ (z v) + φ s a z − b σ v − b φ ≤ 0
            let (s, b) = if c & 1 == 0 { (1.0, p.row_up[r]) } else { (-1.0, -p.row_lo[r]) };
            let (sig, phi) = if c & 2 == 0 { (1.0, -lo[v]) } else { (-1.0, up[v]) };
            let slack = b - s * act[r];
            // 破れ = Σ (置き換えの値 − 積の値) − 余裕 × 因子
            let base = -slack * (sig * zv + phi);
            // 先に破れだけを数え (式は作らない)、破れるものだけを作る
            work += p.rows[r].len() as u64;
            let mut quick = base;
            for &(j, a) in &p.rows[r] {
                if a == 0.0 || j == v {
                    if j == v && a != 0.0 {
                        // 2 乗の項は 0-1 なら v、そうでなければ下の式で数える (ここでは損がないとみなす)
                        quick += (s * a * sig * (zv - zv * zv)).max(0.0);
                    }
                    continue;
                }
                let q = s * a * sig;
                let pz = z[j] * zv;
                let d = if lo[j] >= up[j] {
                    lo[j] * zv - pz
                } else if mk[j] != 0 {
                    let m = mk[j];
                    (if m & 1 != 0 { 0.0 } else if m & 2 != 0 { zv } else if m & 4 != 0 { z[j] } else { zv + z[j] - 1.0 }) - pz
                } else {
                    let under = q > 0.0;
                    let m = if under { (lo[v] * z[j] + lo[j] * zv - lo[v] * lo[j]).max(up[v] * z[j] + up[j] * zv - up[v] * up[j]) } else { (up[v] * z[j] + lo[j] * zv - up[v] * lo[j]).min(lo[v] * z[j] + up[j] * zv - lo[v] * up[j]) };
                    let e = if pno[j] == 0 { None } else { best[pno[j] as usize - 1][usize::from(!under)] };
                    match e {
                        Some(t) if m.is_finite() => (if under { m.max(t.0) } else { m.min(t.0) }) - pz,
                        Some(t) => if under { (t.0 - pz).max(0.0) } else { (t.0 - pz).min(0.0) },
                        None if m.is_finite() => m - pz,
                        None => 0.0,
                    }
                };
                quick += q * d;
            }
            if quick <= 1e-10 {
                continue;
            }
            work += 4 * p.rows[r].len() as u64;
            let mut viol = base;
            let (mut n_loose, mut n_tight, mut n_rel, mut ok) = (0u32, 0u32, 0u32, true);
            let mut two = false;
            let mut k0 = -b * phi;
            wk.add(v, -b * sig);
            for &(j, a) in &p.rows[r] {
                if a == 0.0 {
                    continue;
                }
                let q = s * a * sig;
                wk.add(j, phi * s * a);
                let pz = z[j] * zv;
                if let Some(l) = exact(&mk, j) {
                    viol += q * (l.at(z) - pz);
                    wk.lin(&l, q, &mut k0);
                    continue;
                }
                let under = q > 0.0;
                if j == v {
                    // 0-1 でない列の 2 乗: 下は接線、上は割線
                    let l = if under { Some(Lin::two(v as u32, 2.0 * zv, v as u32, 0.0, -zv * zv)) } else if lo[v].is_finite() && up[v].is_finite() { Some(Lin::two(v as u32, lo[v] + up[v], v as u32, 0.0, -lo[v] * up[v])) } else { None };
                    let Some(l) = l else {
                        ok = false;
                        break;
                    };
                    let d = q * (l.at(z) - pz);
                    viol += d;
                    if d < -1e-9 { n_loose += 1 } else { n_tight += 1 }
                    wk.lin(&l, q, &mut k0);
                    continue;
                }
                let ent = (pno[j] > 0).then(|| &best[pno[j] as usize - 1]);
                let rel = ent.and_then(|e| e[usize::from(!under)]);
                let mc = mccormick(v as u32, j as u32, lo, up, z, under);
                let mv = mc.as_ref().map(|l| l.at(z));
                let use_rel = match (rel, mv) {
                    (Some(t), Some(m)) => if under { t.0 >= m - 1e-9 } else { t.0 <= m + 1e-9 },
                    (Some(_), None) => true,
                    _ => false,
                };
                let l = if use_rel { rel.map(|t| pr.rels[t.1 as usize].lin()) } else { mc };
                let Some(l) = l else {
                    ok = false;
                    break;
                };
                let d = q * (l.at(z) - pz);
                viol += d;
                if use_rel {
                    n_rel += 1;
                    two |= ent.is_some_and(|e| e[0].is_some() && e[1].is_some());
                } else if d < -1e-9 {
                    n_loose += 1;
                } else {
                    n_tight += 1;
                }
                wk.lin(&l, q, &mut k0);
            }
            if !ok || viol <= 1e-9 {
                for &j in &wk.nz {
                    wk.val[j] = 0.0;
                    wk.on[j] = false;
                }
                wk.nz.clear();
                continue;
            }
            let Some((row, rhs, eff)) = wk.take(k0, lo, up, z) else { continue };
            let cls = if n_loose > 0 { Cls::Mix } else if n_tight > 0 { Cls::MixTight } else { Cls::Full };
            if eff > min_eff {
                let c = Cut { row, rhs, eff, cls, clq_only: n_rel == 0, two, src: r as u32 };
                note(&mut st, &c);
                if (!opt.only_full || cls == Cls::Full) && !(opt.one_sided && two) {
                    out.push(c);
                }
            }
        }
        tick(work);
        // 診断のメモリの守り: 良いものだけ残す
        if out.len() > 400_000 {
            out.sort_by(|a, b| b.eff.total_cmp(&a.eff));
            out.truncate(100_000);
        }
    }
    (out, st)
}

/// 効き目の順に、先に採ったものと向きが近すぎない (|cos| ≤ 0.95) ものを `k` 本まで採る
fn select(mut c: Vec<Cut>, k: usize, n: usize) -> Vec<Cut> {
    c.sort_by(|a, b| b.eff.total_cmp(&a.eff).then(a.row.len().cmp(&b.row.len())));
    let mut by: Vec<Vec<(u32, f64)>> = vec![Vec::new(); n];
    let mut out: Vec<Cut> = Vec::new();
    let mut dot: Vec<f64> = Vec::new();
    for q in c {
        if out.len() >= k {
            break;
        }
        let nr = q.row.iter().map(|t| t.1 * t.1).sum::<f64>().sqrt();
        dot.clear();
        dot.resize(out.len(), 0.0);
        for &(j, a) in &q.row {
            for &(i, b) in &by[j] {
                dot[i as usize] += a / nr * b;
            }
        }
        if dot.iter().any(|d| d.abs() > 0.95) {
            continue;
        }
        for &(j, a) in &q.row {
            by[j].push((out.len() as u32, a / nr));
        }
        out.push(q);
    }
    out
}

impl<L: MipLp> Solver<'_, L> {
    /// このラウンドに RLT に使ってよい手間 (使わないなら `None`)。物差しはほかの族と同じ計測 ([`super::seplearn`]: 足した行の |双対値| × 違反で
    /// 按分した下界の伸びと、分離の手間)。
    /// - どの族もまだ下界を伸ばしていない間と、RLT の初めの 1 回: RLT の手間の累計が、この求解のほかの手間 (前処理・根の LP・ほかの分離) の累計を越えない分
    /// - 伸びが出た後: 伸び ÷ 手間が、ほかの族を合わせたものより良ければ毎ラウンド (上限なし)、悪ければその比だけ (比を貯めて 1 になったラウンドに) 動かす
    fn rlt_budget(&mut self) -> Option<f64> {
        const K: usize = super::separation::sepprof::SRC_RLT as usize;
        let t0 = if self.snap.is_some() { self.ticks0 } else { super::solve_ticks0() };
        let rest = (crate::ticks::total() - t0 - 2.0 * self.rlt_used).max(0.0);
        let st = &self.sep.sl.st[0];
        let r = st[K];
        let (mut g, mut k) = (0.0, 0.0);
        for (i, e) in st.iter().enumerate() {
            if i != K {
                g += e.gain;
                k += e.ticks;
            }
        }
        // 伸びは数値の誤差 (目的値の 1e-9 倍) 以下を 0 と見る
        let tol = 1e-9 * (self.lp.objective() + self.p.offset).abs().max(1.0);
        if r.calls == 0 || (g <= tol && r.gain <= tol) {
            return (rest > 0.0).then_some(rest);
        }
        let f = if g <= tol { 1.0 } else { ((r.gain / r.ticks.max(1.0)) / (g / k.max(1.0))).min(1.0) };
        self.rlt_credit += f;
        if self.params.verbose {
            eprintln!("MIP: RLT: gain {:.3e} work {:.3} vs others {g:.3e} {:.3}: rate ratio {f:.3e} credit {:.3}", r.gain, r.ticks * 1e-9, k * 1e-9, self.rlt_credit);
        }
        if self.rlt_credit < 1.0 {
            return None;
        }
        self.rlt_credit -= 1.0;
        Some(f64::INFINITY)
    }

    /// 試作 `ENOMOTO_MIP_RLT`: 点 `z` で破れる式を生のカットで返す (選びは呼び手)
    pub(super) fn rlt_cands(&mut self, z: &[f64], lo: &[f64], up: &[f64]) -> Vec<super::cuts::RawCut> {
        let p = self.p;
        let Some(lim) = self.rlt_budget() else { return Vec::new() };
        let g = self.clique_graph_get();
        let dl = self.deadline;
        let tk0 = crate::ticks::total();
        let stop = || crate::ticks::total() - tk0 >= lim || dl.is_some_and(|d| Instant::now() >= d) || crate::cancel::halt_requested();
        let pr = match &self.rlt_prods {
            Some(q) => q.clone(),
            None => {
                let t = Instant::now();
                let q = std::sync::Arc::new(detect(p, lo, up, &g, 30_000_000, &stop));
                if self.params.verbose {
                    eprintln!("MIP: RLT: detect {:.3}s work {:.3} of budget {:.3} {}", t.elapsed().as_secs_f64(), (crate::ticks::total() - tk0) * 1e-9, lim * 1e-9, q.summary(p));
                }
                self.rlt_prods = Some(q.clone());
                q
            }
        };
        if pr.rels.is_empty() {
            self.rlt_used += crate::ticks::total() - tk0;
            return Vec::new();
        }
        let (t, tks) = (Instant::now(), crate::ticks::total());
        let so = SepOpt { mult: true, direct: !opt('f'), clq: false, only_full: opt('f'), one_sided: opt('a') };
        let (cuts, st) = separate(p, lo, up, &g, &pr, z, &so, &stop);
        if self.params.verbose {
            eprintln!("MIP: RLT: sep {:.3}s work {:.3} viol_prod {} evals {} direct {} full {} (two-sided {}) mixtight {} mix {}", t.elapsed().as_secs_f64(), (crate::ticks::total() - tks) * 1e-9, st.viol_prod, st.evals, st.n[0], st.n[1], st.n2[1], st.n[2], st.n[3]);
        }
        // 緩い置き換え (McCormick) の混じる式は、1 つの行から一番効き目の大きい 1 本だけ (集約の族の `keep_best` と同じ考え)。行 × 列ごとに向きの違う短い式が
        // 出るので、全体の選びでは絞れない (istanbul-no-cutoff で 26 万本が LP に入り 311 本しか残らなかった、analysis/rltproto_20261229 の 5 節)。`m` で絞らない
        let mut top: Vec<Option<usize>> = vec![None; if opt('m') { 0 } else { p.m }];
        if !opt('m') {
            for (i, c) in cuts.iter().enumerate().filter(|(_, c)| matches!(c.cls, Cls::Mix | Cls::MixTight)) {
                let t = &mut top[c.src as usize];
                if t.is_none_or(|k| c.eff > cuts[k].eff) {
                    *t = Some(i);
                }
            }
        }
        let cuts = cuts.into_iter().enumerate().filter(|(i, c)| opt('m') || !matches!(c.cls, Cls::Mix | Cls::MixTight) || top[c.src as usize] == Some(*i)).map(|(_, c)| c);
        self.rlt_used += crate::ticks::total() - tk0;
        cuts.map(|c| super::cuts::RawCut { coefs: c.row, rhs: c.rhs, kind: 0 }).collect()
    }

    /// `D`: 検出だけ数えて終える
    pub(super) fn rlt_detect_only(&mut self) {
        let t = Instant::now();
        let g = self.clique_graph_get();
        let tg = t.elapsed().as_secs_f64();
        let t = Instant::now();
        let (lo, up) = (self.dom.global_lo.clone(), self.dom.global_up.clone());
        let end = t + Duration::from_secs_f64(tunable!("ENOMOTO_T_MIP_RLT_SECS", 60.0, f64));
        let pr = detect(self.p, &lo, &up, &g, 30_000_000, &|| Instant::now() > end);
        eprintln!("RLT: detect n {} m {} nnz {} time {:.3} graph {tg:.3} {}", self.p.n, self.p.m, self.p.nnz, t.elapsed().as_secs_f64(), pr.summary(self.p));
    }

    /// `keep` なら足した行のうち効いているものをカットとして残す
    pub(super) fn rlt_run(&mut self, keep: bool) {
        let p = self.p;
        let off = p.offset;
        let g = self.clique_graph_get();
        let (lo, up) = (self.dom.global_lo.clone(), self.dom.global_up.clone());
        let (t, tk) = (Instant::now(), crate::ticks::total());
        let secs = tunable!("ENOMOTO_T_MIP_RLT_SECS", 60.0, f64);
        let end = t + Duration::from_secs_f64(secs);
        let pr = detect(p, &lo, &up, &g, 30_000_000, &|| Instant::now() > end);
        let o0 = self.lp.objective();
        eprintln!(
            "RLT: detect n {} m {} nnz {} time {:.3} at {:.2} obj {:.10e} {}",
            p.n, p.m, p.nnz, t.elapsed().as_secs_f64(), self.start.elapsed().as_secs_f64(), o0 + off, pr.summary(p)
        );
        let only_d = has('d');
        let opt = SepOpt { mult: !only_d, direct: !has('f'), clq: has('q'), only_full: has('f'), one_sided: has('a') };
        let base = self.lp.num_rows();
        let rounds = tunable!("ENOMOTO_T_MIP_RLT_ROUNDS", 50, usize);
        let per = tunable!("ENOMOTO_T_MIP_RLT_ROWS", 500, usize);
        let mut hist = vec![o0];
        let (mut t_sep, mut t_lp) = (0.0, 0.0);
        for r in 0..rounds {
            let z = self.lp.col_values();
            let t1 = Instant::now();
            let (cuts, st) = separate(p, &lo, &up, &g, &pr, &z, &opt, &|| Instant::now() > end);
            let dt = t1.elapsed().as_secs_f64();
            t_sep += dt;
            // 確かめ: 今の暫定解 (この問題の実行可能解) を切る式の数 (0 のはず)
            if let Some((zi, xi)) = self.incumbent.as_ref() {
                let v = |c: &Cut| c.row.iter().map(|&(j, a)| a * xi[j]).sum::<f64>() - c.rhs;
                let bad = cuts.iter().filter(|c| v(c) > 1e-5 * (1.0 + c.rhs.abs())).count();
                let worst = cuts.iter().map(v).fold(f64::NEG_INFINITY, f64::max);
                eprintln!("RLT: check {r} incumbent {:.6e} cut off by {bad} of {} (worst {worst:.2e})", zi + off, cuts.len());
                // 暫定解より良い解だけを残す締めで、暫定解が上下限の外に出ていることがある (その式が切るのは正当)。
                // 上下限を暫定解まで広げて検出からやり直し、それでも切るかを見る
                let out = (0..p.n).filter(|&j| xi[j] < lo[j] - 1e-6 || xi[j] > up[j] + 1e-6).count();
                if bad > 0 {
                    let l2: Vec<f64> = (0..p.n).map(|j| lo[j].min(xi[j])).collect();
                    let u2: Vec<f64> = (0..p.n).map(|j| up[j].max(xi[j])).collect();
                    let pr2 = detect(p, &l2, &u2, &g, 30_000_000, &|| Instant::now() > end);
                    let (c2, _) = separate(p, &l2, &u2, &g, &pr2, &z, &opt, &|| Instant::now() > end);
                    let b2 = c2.iter().filter(|c| v(c) > 1e-5 * (1.0 + c.rhs.abs())).count();
                    eprintln!("RLT: check {r} incumbent outside bounds in {out} columns; with widened bounds cut off by {b2} of {}", c2.len());
                }
            }
            let nc = cuts.len();
            let e3 = cuts.iter().filter(|c| c.eff > 1e-3).count();
            let sel = select(cuts, per, p.n);
            let cl = |c: Cls| sel.iter().filter(|q| q.cls == c).count();
            eprintln!(
                "RLT: sep {r} time {dt:.3} viol_prod {} mults {} evals {} direct {} full {} mixtight {} mix {} clq_only {} two {}/{}/{}/{} eff2 {:.2e} {:.2e} {:.2e} {:.2e} eff {:.2e} {:.2e} {:.2e} {:.2e} cuts {nc} eff>1e-3 {e3} selected {} ({} {} {} {}){}",
                st.viol_prod, st.mults, st.evals, st.n[0], st.n[1], st.n[2], st.n[3], st.clq_only, st.n2[0], st.n2[1], st.n2[2], st.n2[3], st.max_eff2[0], st.max_eff2[1], st.max_eff2[2], st.max_eff2[3], st.max_eff[0], st.max_eff[1], st.max_eff[2], st.max_eff[3],
                sel.len(), cl(Cls::Direct), cl(Cls::Full), cl(Cls::MixTight), cl(Cls::Mix), if st.stopped { " STOPPED" } else { "" }
            );
            if sel.is_empty() || has('n') {
                break;
            }
            let m1 = self.lp.num_rows();
            if m1 > base {
                let b = self.lp.basis();
                let rm: Vec<bool> = (0..m1).map(|i| i >= base && b.row[i] == VarStatus::Basic).collect();
                if rm.iter().any(|&q| q) {
                    self.lp.delete_rows(&rm);
                }
            }
            let rows: Vec<(Vec<(usize, f64)>, f64, f64)> = sel.into_iter().map(|c| (c.row, f64::NEG_INFINITY, c.rhs)).collect();
            self.lp.add_rows(&rows);
            let t2 = Instant::now();
            let s = self.lp.solve(&SolveLimits { deadline: Some(end), ..Default::default() });
            t_lp += t2.elapsed().as_secs_f64();
            let o = self.lp.objective();
            eprintln!("RLT: round {r} {s:?} obj {:.10e} gain {:.6e} rows {} lp {:.2} at {:.2}", o + off, o - o0, self.lp.num_rows() - base, t2.elapsed().as_secs_f64(), t.elapsed().as_secs_f64());
            if s != LpStatus::Optimal {
                break;
            }
            hist.push(o);
            // 直近 5 ラウンドの伸びが、それまでの伸びの 1% 未満なら収束とみなす (診断の止め方)
            if hist.len() > 6 {
                let k = hist.len();
                if hist[k - 1] - hist[k - 6] <= 0.01 * (hist[k - 1] - o0).max(1e-9 * (1.0 + o0.abs())) {
                    break;
                }
            }
        }
        let best = hist.iter().copied().fold(o0, f64::max);
        eprintln!("RLT: end obj {:.10e} -> {:.10e} rounds {} sep {t_sep:.3} lp {t_lp:.3} total {:.3} ticks {:.3e}", o0 + off, best + off, hist.len() - 1, t.elapsed().as_secs_f64(), crate::ticks::total() - tk);
        if keep {
            let m1 = self.lp.num_rows();
            let rows: Vec<(Vec<(usize, f64)>, f64, f64)> = (base..m1).map(|i| (self.lp.row(i), self.lp.row_bounds(i).0, self.lp.row_bounds(i).1)).collect();
            let b = self.lp.basis();
            let kept: Vec<_> = rows.into_iter().enumerate().filter(|(k, _)| b.row[base + k] != VarStatus::Basic).map(|(_, r)| r).collect();
            self.lp.delete_rows(&(0..m1).map(|i| i >= base).collect::<Vec<_>>());
            self.add_cut_rows(&kept);
            let s = self.lp.solve(&SolveLimits { deadline: self.deadline, ..Default::default() });
            eprintln!("RLT: kept {} rows {s:?} obj {:.10e}", kept.len(), self.lp.objective() + off);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    struct Rng(u64);
    impl Rng {
        fn next(&mut self) -> u64 {
            self.0 ^= self.0 << 13;
            self.0 ^= self.0 >> 7;
            self.0 ^= self.0 << 17;
            self.0
        }
        fn below(&mut self, k: u64) -> u64 {
            self.next() % k
        }
        fn pick(&mut self, v: &[f64]) -> f64 {
            v[self.below(v.len() as u64) as usize]
        }
    }

    fn dot(r: &[(usize, f64)], x: &[f64]) -> f64 {
        r.iter().map(|&(j, a)| a * x[j]).sum()
    }

    /// 小さい乱数の問題の実行可能な点を全部並べ (連続列は 0.5 刻みの格子)、見つけた関係と式がどの点でも成り立つことを確かめる
    #[test]
    fn relations_and_cuts_hold_at_every_feasible_point() {
        let mut rng = Rng(0x9e37_79b9_7f4a_7c15);
        let (mut nrel, mut ncut, mut npts, mut srcs, mut cls) = (0usize, 0usize, 0usize, [0usize; 6], [0usize; 4]);
        let mut nclq = 0;
        for _ in 0..4000 {
            let n = 4 + rng.below(3) as usize;
            // 0-1 が 2 本以上、残りは 0-1・整数・連続
            let (mut lo, mut up, mut int) = (vec![], vec![], vec![]);
            for j in 0..n {
                let k = if j < 2 { 0 } else { rng.below(4) };
                let (l, u, i) = match k {
                    0 | 1 => (0.0, 1.0, true),
                    2 => (-1.0, 2.0, true),
                    _ => (rng.pick(&[-1.0, 0.0]), rng.pick(&[1.0, 2.0]), false),
                };
                lo.push(l);
                up.push(u);
                int.push(i);
            }
            let inf = f64::INFINITY;
            let (mut rows, mut rl, mut ru) = (vec![], vec![], vec![]);
            let c = [-2.0, -1.0, 1.0, 1.0, 2.0];
            for _ in 0..3 + rng.below(5) {
                let k = (2 + rng.below(3) as usize).min(n);
                let mut js: Vec<usize> = (0..n).collect();
                for a in 0..k {
                    let b = a + rng.below((n - a) as u64) as usize;
                    js.swap(a, b);
                }
                js.truncate(k);
                js.sort_unstable();
                rows.push(js.into_iter().map(|j| (j, rng.pick(&c))).collect::<Vec<_>>());
                let b = rng.pick(&[0.0, 0.0, 1.0, 1.0, 2.0, 3.0]);
                let (l, u) = match rng.below(6) {
                    0 => (b, b),
                    1 => (-b, inf),
                    2 => (-1.0, b),
                    _ => (-inf, b),
                };
                rl.push(l);
                ru.push(u);
            }
            let mut p = MipProblem::from_rows(lo.clone(), up.clone(), vec![0.0; n], 0.0, 1.0, int.clone(), rows, rl, ru);
            let mut pts: Vec<Vec<f64>> = vec![vec![]];
            for j in 0..n {
                let st = if int[j] { 1.0 } else { 0.5 };
                let k = ((up[j] - lo[j]) / st).round() as usize;
                pts = pts.into_iter().flat_map(|q| (0..=k).map(move |i| (q.clone(), i))).map(|(mut q, i)| { q.push(lo[j] + st * i as f64); q }).collect();
            }
            pts.retain(|x| (0..p.m).all(|i| { let a = dot(&p.rows[i], x); a >= p.row_lo[i] - 1e-9 && a <= p.row_up[i] + 1e-9 }));
            if pts.is_empty() {
                continue;
            }
            npts += pts.len();
            // 列挙した点で成り立つ含意を 1 つ渡す (プロービングの代わり)
            let (x, k) = (rng.below(2) as usize, 2 + rng.below((n - 2) as u64) as usize);
            let v = rng.below(2) == 1;
            let b = pts.iter().filter(|q| (q[x] > 0.5) == v).map(|q| q[k]).fold(f64::NEG_INFINITY, f64::max);
            // 格子の外の実行可能な点では破れうるので、整数列だけ
            if b.is_finite() && int.iter().all(|&i| i) {
                p.implied_bounds.push((x as u32, v, k as u32, true, b));
            }
            let binary: Vec<bool> = (0..n).map(|j| int[j] && lo[j] == 0.0 && up[j] == 1.0).collect();
            let g = CliqueGraph::build_with(n, &p.rows, &p.row_lo, &p.row_up, &binary, &lo, &up, &p.conflict_edges);
            let pr = detect(&p, &lo, &up, &g, usize::MAX, &|| false);
            for r in &pr.rels {
                nrel += 1;
                srcs[r.src as usize] += 1;
                for x in &pts {
                    let (e, q) = (r.at(x), x[r.x as usize] * x[r.y as usize]);
                    assert!(if r.under { e <= q + 1e-7 } else { e >= q - 1e-7 }, "{r:?} {x:?} {e} {q} rows {:?} {:?} {:?}", p.rows, p.row_lo, p.row_up);
                }
            }
            for _ in 0..6 {
                let mut z: Vec<f64> = (0..n).map(|j| lo[j] + (up[j] - lo[j]) * rng.below(9) as f64 / 8.0).collect();
                if rng.below(2) == 0 {
                    // 実行可能な 2 点の間 (行を満たす分数の点)
                    let (a, b) = (rng.below(pts.len() as u64) as usize, rng.below(pts.len() as u64) as usize);
                    z = (0..n).map(|j| 0.5 * (pts[a][j] + pts[b][j])).collect();
                }
                let opt = SepOpt { mult: true, direct: true, clq: rng.below(2) == 0, only_full: false, one_sided: false };
                let (cuts, _) = separate(&p, &lo, &up, &g, &pr, &z, &opt, &|| false);
                for q in &cuts {
                    ncut += 1;
                    nclq += usize::from(q.clq_only);
                    cls[q.cls as usize] += 1;
                    assert!(dot(&q.row, &z) > q.rhs);
                    for x in &pts {
                        assert!(dot(&q.row, x) <= q.rhs + 1e-7, "{:?} {:?} <= {} at {x:?} rows {:?} {:?} {:?}", q.cls, q.row, q.rhs, p.rows, p.row_lo, p.row_up);
                    }
                }
            }
        }
        eprintln!("rlt test: points {npts} relations {nrel} {srcs:?} cuts {ncut} {cls:?} clq_only {nclq}");
        assert!(srcs.iter().all(|&k| k > 50) && cls.iter().all(|&k| k > 50) && nclq > 50, "{srcs:?} {cls:?} {nclq}");
    }

    /// 論文の (4)(5) の大 M の形 w = x y (x は 0-1、y は [−1, 3]) から、等式の積が 1 つ見つかる
    #[test]
    fn big_m_product_is_found_as_an_equation() {
        let inf = f64::INFINITY;
        // w ≤ 3x、w ≥ −x、w ≤ y + (1−x)、w ≥ y − 3(1−x) (列は x, y, w)
        let rows = vec![vec![(0, -3.0), (2, 1.0)], vec![(0, -1.0), (2, -1.0)], vec![(0, 1.0), (1, -1.0), (2, 1.0)], vec![(0, 3.0), (1, 1.0), (2, -1.0)]];
        let p = MipProblem::from_rows(vec![0.0, -1.0, -1.0], vec![1.0, 3.0, 3.0], vec![0.0; 3], 0.0, 1.0, vec![true, false, false], rows, vec![-inf; 4], vec![0.0, 0.0, 1.0, 3.0]);
        let g = CliqueGraph::build_with(3, &p.rows, &p.row_lo, &p.row_up, &[true, false, false], &p.col_lo, &p.col_up, &[]);
        let pr = detect(&p, &p.col_lo, &p.col_up, &g, usize::MAX, &|| false);
        let v = pr.get(0, 1);
        for u in [true, false] {
            assert!(v.iter().any(|r| r.under == u && r.w == 2 && (r.cw - 1.0).abs() < 1e-9 && r.cx.abs() < 1e-9 && r.cy.abs() < 1e-9 && r.k.abs() < 1e-9), "{:?}", pr.rels);
        }
        assert!(pr.summary(&p).contains("eq 1"), "{}", pr.summary(&p));
    }
}
