//! 試作 `ENOMOTO_MIP_DUALSTACK` (既定は切。analysis/acfix_20261226・analysis/rootfix_20261225): 根の LP の双対を何通りか作って重ね、
//! 被約費用による大域の固定を増やす。`=1` は `gia`。
//!
//! どの行の双対 `y` でも、`L(y) = Σ_i y_i × (符号に合う行の側) + Σ_j min_{境界} d_j x_j` (`d = c − A^T y`) は LP の下界なので、
//! `L(y) + |d_j| × t > U` なら整数列 `j` は (`d_j` の向きの) 境界から `t` 以上動けない。頂点の双対だけだと、退化した LP では固定できる列の
//! ほとんどが被約費用 0 で見えない。どの双対が効くかは問題ごとに違う (satellites2 は内点法、neos-873061 は退化双対、swath3 は狙った双対):
//! - (頂点) いつもの根の被約費用 (`Solver::root_redcost_fixing`)
//! - `g` 退化双対: 境界に張り付いた基底の整数列 `k` を 1 動かす LP の、双対単体法の最初の 1 歩 (境界の反転つき)。HiGHS の
//!   `computeBasicDegenerateDuals` に当たる (あちらは反転なし)。LP は解かない
//! - `i` 内点法の双対 (根の発見法 interior rounding がもともと解く費用つきの点。`ENOMOTO_MIP_FIXMORE=u` と同じ)
//! - (`c` 費用 0 の内点法の双対は `ENOMOTO_MIP_HO4_ACFIX=df` に一本化して既定にした (2026-12-29)。同じコードの道で、打ち切り値が要らないので重ねる必要もない)
//! - `a` 狙った双対: 固定にいちばん近い列を 1 動かした LP を温めて解き、その双対を全部の列に当てる
//! - `m` (`a` と組で使う。`=1` には入らない): LP の頂点が前の段と同じなら、`a` を前の段の続きとして回す ([`Memo`])。解いた列は飛ばす
//! - `x`・`X` 確かめ用: わざと `L` を打ち切り値との差の 3 割・6 割だけ高く言う (fuzz が誤りを捕まえられるかを見る)
//!
//! 覚えるのは列・向きごとに「1 動かしたときの下界 `L + |d|` がいちばん高い根拠」だけ ([`Store`]、列の数に比例)。行 (大域に正しいカット) と
//! 根の境界から作るので、後で行が消えても正しいまま。打ち切り値が変わるたびに [`Solver::dualstack_refix`] が当て直す。
//!
//! 止め方: 1 列固定すると、この後の手間の見込み W (再スタートの判定と同じ `rr2_tree_work`) が自由な整数列の数分の 1 だけ減ると見て、
//! 「次の 1 回で固定できる見込みの数 × それ」が 1 回の手間の平均を下回ったらその段をやめる。見込みの数は (これまでの固定 + 1/2) / (回数 + 1)。

use super::lp::{LpStatus, SolveLimits};
use super::lp_api::MipLp;
use super::solver::Solver;

pub(crate) fn on(c: char) -> bool {
    env_str!("ENOMOTO_MIP_DUALSTACK").is_some_and(|v| v != "0" && v != "off" && (v.contains(c) || (v == "1" && "gia".contains(c))))
}

/// どれかの段が入っているか
pub(crate) fn any() -> bool {
    env_str!("ENOMOTO_MIP_DUALSTACK").is_some_and(|v| v != "0" && v != "off")
}

/// 列・向きごとの根拠 (下界 `l` (定数項込み)、被約費用の大きさ `d`、測り始める境界 `b`)
#[derive(Clone, Copy)]
struct Ev {
    l: f64,
    d: f64,
    b: f64,
    /// 狙った双対 (`a`) が出した根拠か (`m` が引き継ぐ固定の数に、ほかの双対の分を入れないため)
    aim: bool,
}

const NONE: Ev = Ev { l: f64::NEG_INFINITY, d: 0.0, b: 0.0, aim: false };

#[derive(Default)]
pub(crate) struct Store {
    /// 下限から上へ動けない根拠・上限から下へ動けない根拠
    lo: Vec<Ev>,
    up: Vec<Ev>,
    /// 段ごとの [回数, 新しい固定] (g, i, c, a)。`c` は `HO4_ACFIX=df` に一本化したので 0 のまま
    st: [[usize; 2]; 4],
    /// 前に回したときの (打ち切り値, LP の行の数)。同じなら回さない
    last: Option<(f64, usize)>,
    /// `m`: 前に狙った LP の記録
    memo: Option<Memo>,
}

/// `m`: 同じ頂点の LP で狙った列と、そのときの本数・固定・手間、残っていた列。打ち切り値だけが変わった段は、同じ LP を解き直しても
/// 同じ双対しか出ない (覚えた根拠は [`Solver::dualstack_refix`] が新しい打ち切り値で当て直す)
struct Memo {
    m: usize,
    x: Vec<f64>,
    done: Vec<(usize, bool)>,
    open: Vec<usize>,
    tries: usize,
    hits: usize,
    spent: f64,
}

/// 安全に計算した下界と被約費用
struct Safe {
    l: f64,
    d: Vec<f64>,
    y: Vec<f64>,
}

/// `d x` の `[l, u]` での最小 (`d` = 0 なら 0)
fn term(d: f64, l: f64, u: f64) -> f64 {
    if d > 0.0 {
        d * l
    } else if d < 0.0 {
        d * u
    } else {
        0.0
    }
}

impl<'a, L: MipLp> Solver<'a, L> {
    fn ds_active(&self) -> bool {
        any() && !self.params.submip && self.snap.is_none() && self.pool_tid == 0
    }

    /// 根の境界の中で LP の境界が狭くないか (狭い列があると、示せるのは今の LP の領域の中の固定だけ)。根では分枝していないので、
    /// 今の定義域 (伝播で締めた分を含む) と比べる
    pub(super) fn lp_covers_dom(&self) -> bool {
        (0..self.p.n).all(|j| {
            let (l, u) = self.lp.col_bounds(j);
            l <= self.dom.lo[j] && u >= self.dom.up[j]
        })
    }

    /// 双対 `y` の下界を、被約費用を行列から計算し直し、符号の合わない分を境界で補って求める (数値誤差のある `y` でも正しい)。
    /// 行の無限の側に当たる `y_i` は 0 にする。無限の境界の列は、被約費用が桁落ちの大きさなら 0 とみなし、それより大きければ使わない
    fn ds_safe(&self, mut y: Vec<f64>, zero_cost: bool) -> Option<Safe> {
        let (n, m) = (self.p.n, self.lp.num_rows());
        if y.len() < m || y.iter().any(|v| !v.is_finite()) {
            return None;
        }
        let mut d = if zero_cost { vec![0.0; n] } else { self.p.cost.clone() };
        let mut mag: Vec<f64> = d.iter().map(|v| v.abs()).collect();
        let (mut l, mut abs) = (0.0f64, 0.0f64);
        for i in 0..m {
            let (rl, ru) = self.lp.row_bounds(i);
            if (y[i] > 0.0 && !rl.is_finite()) || (y[i] < 0.0 && !ru.is_finite()) {
                y[i] = 0.0;
            }
            if y[i] == 0.0 {
                continue;
            }
            let t = term(y[i], rl, ru);
            l += t;
            abs += t.abs();
            for &(j, a) in self.lp.row_ref(i) {
                d[j] -= y[i] * a;
                mag[j] += (y[i] * a).abs();
            }
        }
        for j in 0..n {
            let (cl, cu) = self.lp.col_bounds(j);
            let t = term(d[j], cl, cu);
            if t.is_finite() {
                l += t;
                abs += t.abs();
            } else if d[j].abs() <= 1e-9 * (1.0 + mag[j]) {
                d[j] = 0.0;
            } else {
                return None;
            }
        }
        // 和の丸めの余裕 ([`crate::simplex::mip_lp`] の `lagrange_std_c` と同じ大きさ)
        let l = l - 1e-9 * abs - 1e-9 * (1.0 + l.abs());
        Some(Safe { l: l + if zero_cost { 0.0 } else { self.p.offset }, d, y })
    }

    fn ds_loose(&self, l: f64) -> f64 {
        // `x` は差の 3 割、`X` は 6 割だけ高く言う
        let f = if on('X') { 0.6 } else if on('x') { 0.3 } else { return l };
        l + f * (self.prune_limit() - l).clamp(0.0, 1e30)
    }

    /// 1 本の根拠を足す。`lower`: 下限から上へ動けない側
    fn ds_put(&mut self, j: usize, lower: bool, e: Ev) {
        let v = if lower { &mut self.ds.lo[j] } else { &mut self.ds.up[j] };
        if e.l + e.d > v.l + v.d {
            *v = e;
        }
    }

    /// 双対 1 本 (下界 `l`・被約費用 `d`、LP の今の境界で測ったもの) を全部の自由な整数列に当てる
    fn ds_merge(&mut self, l: f64, d: &[f64], aim: bool) {
        let n = self.p.n;
        self.ds.lo.resize(n, NONE);
        self.ds.up.resize(n, NONE);
        let l = self.ds_loose(l);
        for j in 0..n {
            if !self.p.is_int[j] || self.dom.global_lo[j] >= self.dom.global_up[j] || d[j] == 0.0 {
                continue;
            }
            let (cl, cu) = self.lp.col_bounds(j);
            if d[j] > 0.0 && cl.is_finite() {
                self.ds_put(j, true, Ev { l, d: d[j], b: cl, aim });
            } else if d[j] < 0.0 && cu.is_finite() {
                self.ds_put(j, false, Ev { l, d: -d[j], b: cu, aim });
            }
        }
    }

    /// 打ち切り値 `lim` でもう固定できる列か
    fn ds_fixed(&self, j: usize, lim: f64) -> bool {
        self.dom.global_lo[j] >= self.dom.global_up[j]
            || [(self.ds.lo[j], true), (self.ds.up[j], false)].iter().any(|&(e, lower)| {
                let t = (lim - e.l) / e.d;
                e.d > 0.0 && if lower { (e.b + t + 1e-6).floor() <= self.dom.global_lo[j] } else { (e.b - t - 1e-6).ceil() >= self.dom.global_up[j] }
            })
    }

    /// 覚えた根拠を今の打ち切り値で当て直す ([`Solver::root_redcost_fixing`] から。新しい暫定解が入るたびに呼ばれる)
    pub(super) fn dualstack_refix(&mut self) {
        if self.ds.lo.is_empty() {
            return;
        }
        let lim = self.prune_limit();
        if !lim.is_finite() {
            return;
        }
        for j in 0..self.p.n {
            if self.dom.global_lo[j] >= self.dom.global_up[j] {
                continue;
            }
            for (e, lower) in [(self.ds.lo[j], true), (self.ds.up[j], false)] {
                let gap = lim - e.l;
                if e.d > 0.0 && gap >= 0.0 && e.l > f64::NEG_INFINITY {
                    let v = if e.l == f64::INFINITY { e.b } else if lower { e.b + gap / e.d } else { e.b - gap / e.d };
                    self.tighten_global_here(j, lower, v);
                } else if e.d > 0.0 && e.l > lim {
                    self.tighten_global_here(j, lower, e.b);
                }
            }
        }
    }

    /// 内点法の双対 (費用つき) を足す ([`Solver::fixmore_ipm_rc`] から)。`l` は定数項を除いた下界
    pub(super) fn dualstack_ipm(&mut self, l: f64, d: &[f64]) {
        if !self.ds_active() || !on('i') || d.len() != self.p.n || !l.is_finite() || !self.lp_covers_dom() {
            return;
        }
        let f0 = self.newly_fixed_ints();
        self.ds_merge(l + self.p.offset, d, false);
        self.dualstack_refix();
        self.ds.st[1][0] += 1;
        self.ds.st[1][1] += self.newly_fixed_ints() - f0;
    }

    /// 1 回で固定できる見込みの数 × 1 列の値打ち が、1 回の手間の平均以上か
    fn ds_worth(tries: usize, hits: usize, spent: f64, value: f64) -> bool {
        tries == 0 || (hits as f64 + 0.5) / (tries as f64 + 1.0) * value >= spent / tries as f64
    }

    /// 根で打ち切り値が良くなったときと、根の終わり (LP は値 `root_obj` で最適)。双対を作って重ね、固定する
    pub(super) fn dualstack_root(&mut self, root_obj: f64) {
        if !self.ds_active() || self.dom.infeasible || !self.has_cutoff_value() || !(on('g') || on('a')) {
            return;
        }
        let lim = self.prune_limit();
        let z = self.lp.objective() + self.p.offset;
        // 根の発見法が LP の費用・境界を戻していないときは使わない
        let same_lp = (z - root_obj).abs() <= 1e-6 * (1.0 + root_obj.abs());
        let key = Some((lim, self.lp.num_rows()));
        if self.ds.last == key {
            return;
        }
        self.ds.last = key;
        if !(lim.is_finite() && lim > z) || !same_lp || !self.lp_covers_dom() {
            if self.params.verbose {
                eprintln!("MIP: DUALSTACK: not used (cutoff {lim:.6e}, LP {z:.6e} root {root_obj:.6e}, LP bounds cover the domain {})", self.lp_covers_dom());
            }
            return;
        }
        let t0 = std::time::Instant::now();
        let det = super::solver::rr2_det();
        let clk = |t0: &std::time::Instant| if det { crate::ticks::total() * 1e-9 } else { t0.elapsed().as_secs_f64() };
        let f0 = self.newly_fixed_ints();
        let free = (0..self.p.n).filter(|&j| self.p.is_int[j] && self.dom.global_lo[j] < self.dom.global_up[j]).count().max(1);
        let w = self.rr2_tree_work();
        let value = w / free as f64;
        let Some(base) = self.ds_safe(self.lp.row_duals(), false) else {
            if self.params.verbose {
                eprintln!("MIP: DUALSTACK: the vertex dual has no finite bound; not used");
            }
            return;
        };
        self.ds_merge(base.l, &base.d, false);
        let mut msg = String::new();
        if on('g') {
            let c0 = clk(&t0);
            let (cand, k, h) = self.ds_degenerate(&base, lim, value, &|| clk(&t0) - c0);
            self.ds.st[0][0] += k;
            self.ds.st[0][1] += h;
            msg += &format!(" | degenerate: {k} of {cand} columns, fixed {h}, {:.3}s", clk(&t0) - c0);
        }
        if on('a') {
            let c0 = clk(&t0);
            let (k, h, it) = self.ds_aimed(&base, lim, value, &|| clk(&t0) - c0);
            self.ds.st[3][0] += k;
            self.ds.st[3][1] += h;
            msg += &format!(" | aimed: {k} LPs {it} iters, fixed {h}, {:.3}s", clk(&t0) - c0);
        }
        self.dualstack_refix();
        if self.params.verbose {
            eprintln!(
                "MIP: DUALSTACK: LP {z:.8e} safe {:.8e} cutoff {lim:.8e}, free integer columns {free}, work {w:.2}s{msg} | interior {:?} center {:?} | newly fixed {f0} -> {} ({:.3}s)",
                base.l, self.ds.st[1], self.ds.st[2], self.newly_fixed_ints(), t0.elapsed().as_secs_f64()
            );
        }
    }

    /// 退化双対: 境界に張り付いた基底の整数列 `k` ごとに、`k` を 1 動かす LP の双対単体法の最初の 1 歩 (反転つき) の双対を作る。
    /// `y' = y − σθw`・`d' = d + σθα` (`w` = B^-1 の行、`α = w^T A`、σ = +1 なら下限に張り付き)。`f(θ) = L(y') + θ` は折れ線の凹関数で、
    /// 傾きは始め 1、折れ点 (符号が変わる列・行) ごとに `|α| × 幅` だけ減る。0 を下回る手前の θ が最大。戻り値は (候補, 見た数, 固定)
    fn ds_degenerate(&mut self, base: &Safe, lim: f64, value: f64, spent: &dyn Fn() -> f64) -> (usize, usize, usize) {
        let (n, m) = (self.p.n, self.lp.num_rows());
        let x = self.lp.col_values();
        let mut cand: Vec<(usize, usize, f64)> = Vec::new();
        for s in 0..m {
            let k = self.lp.basic_var(s);
            if k >= n || !self.p.is_int[k] || self.ds_fixed(k, lim) {
                continue;
            }
            let (lo, up) = self.lp.col_bounds(k);
            if x[k] - lo <= 1e-6 {
                cand.push((s, k, 1.0));
            } else if up - x[k] <= 1e-6 {
                cand.push((s, k, -1.0));
            }
        }
        let mut alpha = vec![0.0f64; n];
        let mut touched: Vec<usize> = Vec::new();
        let mut ev: Vec<(f64, f64)> = Vec::new();
        let (mut tries, mut hits) = (0usize, 0usize);
        let eps = 1e-9;
        // 準備 (候補集め) と 1 列目 (作業域に初めて触れる分が乗る) の手間は、続けるかを決める 1 列ごとの手間に入れない。入れると 1 列だけで
        // 止まる (neos-873061: 85414 列の全部で 0.105 秒・固定 40035 本なのに、1 列で止まっていた。analysis/highsonly6_20261228 の 9 節)
        let mut c0 = 0.0;
        for &(s, k, sg) in &cand {
            if tries == 1 {
                c0 = spent();
            }
            if self.time_up() || !Self::ds_worth(tries.saturating_sub(1), hits, spent() - c0, value) {
                break;
            }
            tries += 1;
            let w = self.lp.basis_inverse_row_sparse(s);
            let mut work = w.len();
            for &(i, wi) in &w {
                let r = self.lp.row_ref(i);
                work += r.len();
                for &(j, a) in r {
                    if alpha[j] == 0.0 {
                        touched.push(j);
                    }
                    alpha[j] += wi * a;
                    if alpha[j] == 0.0 {
                        alpha[j] = 1e-300;
                    }
                }
            }
            crate::ticks::add(crate::ticks::SEP, work as u64);
            // 折れ点と始めの傾き (1 + Σ 動く向き × 今の側の境界。双対と点が合っていれば 1)
            ev.clear();
            let mut slope = 1.0f64;
            let mut push = |d: f64, g: f64, lo: f64, up: f64| {
                // 被約費用 (行なら双対) `d` が `d + θ g` に動く。今の側
                let pos = d > 0.0 || (d == 0.0 && g > 0.0);
                slope += g * if pos { lo } else { up };
                if d != 0.0 && (d > 0.0) != (g > 0.0) {
                    ev.push((d.abs() / g.abs(), g.abs() * (up - lo)));
                }
            };
            for &(i, wi) in &w {
                if wi.abs() > eps && base.y.len() > i {
                    let (rl, ru) = self.lp.row_bounds(i);
                    push(base.y[i], -sg * wi, rl, ru);
                }
            }
            for &j in &touched {
                if alpha[j].abs() > eps {
                    let (cl, cu) = self.lp.col_bounds(j);
                    push(if j == k { 0.0 } else { base.d[j] }, sg * alpha[j], cl, cu);
                }
            }
            let mut theta = 0.0f64;
            if slope.is_finite() && slope > eps {
                ev.sort_unstable_by(|a, b| a.0.total_cmp(&b.0));
                theta = f64::INFINITY;
                for &(t, dec) in &ev {
                    slope -= dec;
                    if !(slope > eps) {
                        theta = t;
                        break;
                    }
                }
            }
            // 折れ点が尽きる (k は LP の中で動けない) なら、固定に十分な大きさまで
            if theta == f64::INFINITY {
                theta = 4.0 * (lim - base.l) + 1.0;
            }
            if theta > 0.0 {
                // 選んだ θ の下界を、変わる項だけ計算し直す (符号の合わない分は境界で補う)
                let (mut l, mut abs) = (base.l, 0.0f64);
                let mut dk = 0.0;
                for &(i, wi) in &w {
                    let (rl, ru) = self.lp.row_bounds(i);
                    let (a, b) = (term(base.y[i], rl, ru), term(base.y[i] - sg * theta * wi, rl, ru));
                    l += b - a;
                    abs += a.abs() + b.abs();
                }
                for &j in &touched {
                    let (cl, cu) = self.lp.col_bounds(j);
                    let nd = base.d[j] + sg * theta * alpha[j];
                    if j == k {
                        dk = nd * sg;
                    }
                    let (a, mut b) = (term(base.d[j], cl, cu), term(nd, cl, cu));
                    if !b.is_finite() && alpha[j].abs() <= eps {
                        b = a; // 桁落ちの残り (基底の列)
                    }
                    l += b - a;
                    abs += a.abs() + b.abs();
                }
                l -= 1e-9 * abs;
                if l.is_finite() && dk > 0.0 {
                    let (cl, cu) = self.lp.col_bounds(k);
                    let l = self.ds_loose(l);
                    self.ds_put(k, sg > 0.0, Ev { l, d: dk, b: if sg > 0.0 { cl } else { cu }, aim: false });
                    hits += self.ds_fixed(k, lim) as usize;
                }
            }
            for &j in &touched {
                alpha[j] = 0.0;
            }
            touched.clear();
        }
        (cand.len(), tries, hits)
    }

    /// 狙った双対: まだ固定できない列のうち、1 動かしたときの下界がいちばん高い列を 1 動かした LP を温めて解き、その双対を全部の列に当てる。
    /// `m` なら同じ頂点の前の段の続き (固定の数には、前の段で残った列のうち、狙った双対の根拠が今の打ち切り値で固定した分を足す。頂点の双対だけで固定できる
    /// 列は数えない)。
    fn ds_aimed(&mut self, base: &Safe, lim: f64, value: f64, spent: &dyn Fn() -> f64) -> (usize, usize, u64) {
        let n = self.p.n;
        let x = self.lp.col_values();
        let st = self.lp.save_state();
        let it0 = self.lp.total_iterations();
        let mut open: Vec<usize> = (0..n).filter(|&j| self.p.is_int[j] && !self.ds_fixed(j, lim)).collect();
        let (mut tries, mut hits, mut sp0) = (0usize, 0usize, 0.0f64);
        let mut done: Vec<(usize, bool)> = Vec::new();
        let mut left: Vec<usize> = Vec::new();
        if on('m') {
            if let Some(p) = self.ds.memo.take().filter(|p| p.m == self.lp.num_rows() && p.x == x) {
                let by_base = |j: usize| base.d[j] != 0.0 && base.l + base.d[j].abs() > lim;
                let h = p.open.iter().filter(|&&j| [self.ds.lo[j], self.ds.up[j]].iter().any(|e| e.aim && e.l + e.d > lim) && !by_base(j)).count();
                (tries, hits, sp0, done) = (p.tries, p.hits + h, p.spent, p.done);
            }
        }
        let (tries0, hits0) = (tries, hits);
        while !self.time_up() && Self::ds_worth(tries, hits, sp0 + spent(), value) {
            // 境界にいる列だけ (内側にいる列は、頂点の値が打ち切り値を越えないので固定できない)
            let mut best: Option<(f64, usize, usize, bool)> = None;
            for (q, &j) in open.iter().enumerate() {
                let (cl, cu) = self.lp.col_bounds(j);
                for (lower, e, at) in [(true, self.ds.lo[j], x[j] - cl <= 1e-6), (false, self.ds.up[j], cu - x[j] <= 1e-6)] {
                    let s = if e.d > 0.0 { e.l + e.d } else { f64::NEG_INFINITY };
                    if at && best.is_none_or(|b| s > b.0) && !done.contains(&(j, lower)) {
                        best = Some((s, q, j, lower));
                    }
                }
            }
            let Some((_, q, j, lower)) = best else { break };
            open.swap_remove(q);
            tries += 1;
            if on('m') {
                done.push((j, lower));
            }
            let (cl, cu) = self.lp.col_bounds(j);
            if lower { self.lp.set_col_bounds(j, cl + 1.0, cu) } else { self.lp.set_col_bounds(j, cl, cu - 1.0) }
            let r = self.lp.solve(&SolveLimits { deadline: self.deadline, ..Default::default() });
            let (y, ray) = match r {
                LpStatus::Optimal => (Some(self.lp.row_duals()), None),
                LpStatus::Infeasible => (None, self.lp.farkas_ray()),
                _ => (None, None),
            };
            // 実行不能の証明 (費用 0 の下界 > 0) も、動かした境界で計算し直して確かめる
            let dead = ray.is_some_and(|r| {
                let neg: Vec<f64> = r.iter().map(|v| -v).collect();
                // 余裕: 行・列の境界を 1e-6 まで破る点も切らない (`HO4_ACFIX=d` と同じ)
                [r, neg].into_iter().any(|r| self.ds_safe(r, true).is_some_and(|s| s.l > 1e-6 * (s.y.iter().chain(&s.d).map(|v| v.abs()).sum::<f64>())))
            });
            self.lp.restore_state(&st);
            if dead {
                self.ds_put(j, lower, Ev { l: f64::INFINITY, d: 1.0, b: if lower { cl } else { cu }, aim: true });
            }
            if let Some(s) = y.and_then(|y| self.ds_safe(y, false)) {
                self.ds_merge(s.l, &s.d, true);
            }
            let n0 = open.len();
            let was = self.ds_fixed(j, lim) as usize;
            let o = std::mem::take(&mut open);
            open = o.into_iter().filter(|&j| !self.ds_fixed(j, lim)).collect();
            hits += n0 - open.len() + was;
            if on('m') && was == 0 {
                left.push(j);
            }
        }
        if on('m') {
            // 狙って固定できなかった列も、打ち切り値が良くなれば固定できる
            left.extend(&open);
            self.ds.memo = Some(Memo { m: self.lp.num_rows(), x, done, open: left, tries, hits, spent: sp0 + spent() });
        }
        (tries - tries0, hits - hits0, self.lp.total_iterations() - it0)
    }
}
