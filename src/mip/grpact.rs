//! 試作 `ENOMOTO_MIP_GRPACT` (既定は切。利用者の方針 2027-01-02、記録は analysis/grpact_20270102): 行の活動量の最小・最大を、列を 1 本ずつでなく
//! 「選びの組」(ちょうど 1 つ・高々 1 つの 0-1 の文字) ごとに見積もり、境界・行・係数を締める。EQACT ([`super::eqact`]、ちょうど 1 つの等式だけ) と
//! CLQACT ([`super::clqact_tighten`]、高々 1 つだけ・衝突の辺の表) を 1 つにまとめたもの。2 つの今の動きは変えない。
//!
//! - **組の元** ([`Srcs`]): 行の片側 `Σ w_l l ≤ s` (l は文字、w > 0、s は余り) では、`w_u + w_v > s` の 2 文字は同時に真になれない。
//!   行ごとに (文字, 重み) と s だけを持ち、辺は展開しない (長い行でも非零の数に比例)。行の自由な列が全部 0-1 で、どの 2 つも同時に真になれず、
//!   全部偽だと逆の側を破るなら「ちょうど 1 つ」。
//! - **分け方** ([`Ctx::part`]): 行 `a x ≤ b` の最小の活動量を下げる文字 (a < 0 なら x、a > 0 なら 1 − x) を、重みの大きい順に組に入れる。組の寄与は
//!   重みの和でなく最大の 1 つ。「ちょうど 1 つ」の組の列が全部、正の係数で行に入るなら、寄与は 0 でなく係数の最小。
//!   例: `z ≥ 3 x1 + 5 x2 + 4 x3`・`x1 + x2 + x3 = 1` → `z ≥ 3`。`x1 + x2 ≤ 1` だけなら `z ≤ 3 x1 + 5 x2` → `z ≤ 5` (列ごとなら 8)。
//! - **使い道** (値の文字。`1` は `brc`):
//!   - `b`: 境界の締めと 0-1 の固定。締めた後、変わった列の行だけを見直す (見直しの手間は最初の 1 回の手間まで)。
//!   - `r`: 組で見て必ず成り立つ行を消す。LP を弱めないよう、`Σ_組 l ≤ 1` が LP でも成り立つ元 (`w ≥ s`) の組だけで言えるときに限る。
//!   - `c`: 片側の行の係数の締め ([`coef`])。
//!   - `m`: `b` の中で「組のどれか 1 つは真」と分かり、その組が「高々 1 つ」の行 1 本の中にあるとき、その行を等式にする ([`Work::tie`])。
//!     例: `5 x1 + 3 x2 + y ≥ 2`・`x1 + x2 ≤ 1`・`y ≤ 1` → `x1 + x2 = 1`。
//!   - `l`: 説明つきの伝播子 ([`State`]) を LCG の探索役に載せる (前処理・手伝いのスレッド・根と木の LCG)。`t`: 同じものを木の探索に載せる。
//!   - `n`: `b` で連続列の境界を書かない (LP の問題を変えず、`l`・`t` の伝播にだけ任せる)。
//!   - `e`: 前処理の入口 (かけ直しを含む) だけ、`p`: 最初の前処理の後だけで回す (どちらもなければ両方)。
//!   - `o`: 連続列の境界は費用のある列だけ。
//! - **正しさ**: 実行可能な点の集合 F を一歩ごとに変えない。組はどれも F の全部の点で成り立つので、`b` は F を変えない。`r`・`c` は、その行自身と
//!   消した行から出た組を使わない (残る行だけで組が言えるので、消しても・締めても F は同じ)。係数を締めた行は、締める前に出していた
//!   2 文字の衝突をそのまま出す ([`coef`] の注) ので、組の元を作り直さなくてよい。
use super::domain::act_fin;
use super::problem::{int_lo, int_up, MipProblem};
use crate::presolve::rowerr;

pub(crate) fn val() -> &'static str {
    match env_str!("ENOMOTO_MIP_GRPACT").unwrap_or("") {
        "0" | "off" => "",
        "1" => "brc",
        v => v,
    }
}

/// 前処理の入口 (`post` が偽)・最初の前処理の後 (真) で回すか
pub(crate) fn on(post: bool) -> bool {
    let v = val();
    v.contains(['b', 'r', 'c']) && !v.contains(if post { 'e' } else { 'p' })
}

#[derive(Default, Debug)]
pub(crate) struct Stat {
    pub srcs: usize,
    pub exact: usize,
    pub rows: usize,
    pub cont: usize,
    pub int: usize,
    pub obj: usize,
    pub fixed: usize,
    pub must: usize,
    pub ties: usize,
    pub gone: usize,
    pub coefs: usize,
    pub coef_rows: usize,
    pub work: u64,
}

impl Stat {
    pub(crate) fn any(&self) -> bool {
        self.cont + self.int + self.fixed + self.ties + self.gone + self.coefs > 0
    }
}

#[derive(Clone, Copy)]
struct Src {
    row: u32,
    /// 余り (文字が全部偽のときの右辺までの残り)
    s: f64,
    exact: bool,
    /// `Σ l ≤ 1` が LP でも成り立つ
    lp: bool,
    /// 行の向き (`sg * a x ≤ b` の形)
    sg: f64,
    /// 全部偽でなければちょうど同じ活動量になる (0-1 の自由な列だけで、重みがそろい、どの 2 つも衝突): 等式にできる形 ([`Work::tie`])
    uni: bool,
    a: u32,
    b: u32,
}

/// 組の元の表
struct Srcs {
    v: Vec<Src>,
    /// 元ごとの (文字, 重み)
    lit: Vec<(u32, f64)>,
    /// 文字 → (元, 重み)
    at: Vec<u32>,
    of: Vec<(u32, f64)>,
}

impl Srcs {
    fn new(p: &MipProblem, lo: &[f64], up: &[f64], work: &mut u64) -> Self {
        let (mut v, mut lit): (Vec<Src>, Vec<(u32, f64)>) = (Vec::new(), Vec::new());
        for (i, r) in p.rows.iter().enumerate() {
            *work += r.len() as u64;
            let err = rowerr::logic(r);
            for (sg, b, b2) in [(1.0, p.row_up[i], -p.row_lo[i]), (-1.0, -p.row_lo[i], p.row_up[i])] {
                if !b.is_finite() {
                    continue;
                }
                let (a0, mut act, mut mag, mut pure, mut w1, mut w2, mut wm) = (lit.len(), 0.0, b.abs(), true, 0.0f64, 0.0f64, f64::INFINITY);
                let mut ok = true;
                for &(j, c) in r {
                    let c = sg * c;
                    let t = if c > 0.0 { c * lo[j] } else { c * up[j] };
                    if !act_fin(t) {
                        ok = false;
                        break;
                    }
                    act += t;
                    mag += t.abs();
                    if lo[j] == up[j] || c == 0.0 {
                        continue;
                    }
                    if p.is_int[j] && lo[j] == 0.0 && up[j] == 1.0 {
                        let w = c.abs();
                        lit.push((2 * j as u32 + (c < 0.0) as u32, w));
                        if w > w1 {
                            (w1, w2) = (w, w1);
                        } else {
                            w2 = w2.max(w);
                        }
                        wm = wm.min(w);
                    } else {
                        pure = false;
                    }
                }
                let tol = err + 1e-9 * (1.0 + mag);
                let s = b - act + tol;
                // 一番重い 2 つでも破らなければ組はない
                if !ok || lit.len() < a0 + 2 || w1 + w2 <= s {
                    lit.truncate(a0);
                    continue;
                }
                let n0 = lit.len() - a0;
                // 一番重い文字とも衝突しない文字は要らない
                let mut k = a0;
                for q in a0..lit.len() {
                    if lit[q].1 + w1 > s {
                        lit[k] = lit[q];
                        k += 1;
                    }
                }
                lit.truncate(k);
                // どの 2 つも衝突: 軽い 2 つの和でも越える (重みは全部 wm 以上なので、2 wm > s で足りる)
                let all = k - a0 == n0 && 2.0 * wm > s;
                let exact = all && pure && b2.is_finite() && -act > b2 + tol;
                v.push(Src { row: i as u32, s, exact, lp: all && wm >= s - 2.0 * tol, sg, uni: all && pure && !exact && w1 == wm, a: a0 as u32, b: k as u32 });
            }
        }
        let mut at = vec![0u32; 2 * p.n + 1];
        lit.iter().for_each(|l| at[l.0 as usize + 1] += 1);
        (0..2 * p.n).for_each(|l| at[l + 1] += at[l]);
        let (mut of, mut pos) = (vec![(0u32, 0.0f64); lit.len()], at.clone());
        for (k, s) in v.iter().enumerate() {
            for &(l, w) in &lit[s.a as usize..s.b as usize] {
                of[pos[l as usize] as usize] = (k as u32, w);
                pos[l as usize] += 1;
            }
        }
        *work += 2 * lit.len() as u64;
        Srcs { v, lit, at, of }
    }

    fn of(&self, l: u32) -> &[(u32, f64)] {
        &self.of[self.at[l as usize] as usize..self.at[l as usize + 1] as usize]
    }
}

/// 行の中の 1 つの組: (文字, 真にしたときの寄与の変化) と、もとにした元 (1 つの元だけから出た組のとき)
struct Grp {
    lits: Vec<(u32, f64)>,
    exact: bool,
    src: Option<u32>,
}

impl Grp {
    /// 寄与の (最小, 最小の文字の位置, 最小の文字を偽にしたときの最小)。高々 1 つの組では「全部偽」の 0 も入る
    fn mins(&self) -> (f64, usize, f64) {
        let z = if self.exact { f64::INFINITY } else { 0.0 };
        let (mut m, mut k, mut m2) = (z, usize::MAX, z);
        for (q, &(_, d)) in self.lits.iter().enumerate() {
            if d < m {
                (m2, m, k) = (m, d, q);
            } else {
                m2 = m2.min(d);
            }
        }
        (m, k, m2)
    }
}

/// どの元を使うか
#[derive(Clone, Copy, PartialEq)]
enum Use {
    /// 全部 (境界の締め)
    All,
    /// 消した行の元を除く (係数の締め)
    Kept,
    /// そのうち LP でも成り立つ元だけ (行を消す)
    Lp,
}

struct Ctx<'a> {
    s: &'a Srcs,
    dead: Vec<bool>,
    /// 元ごとの、今の行の文字 (行の中の番号, 元での重み)
    bk: Vec<Vec<(u32, f64)>>,
    seen: Vec<u32>,
    /// 「ちょうど 1 つ」の元ごとの、行に正の寄与で入る文字の (数, 最小)
    ex: Vec<(u32, f64)>,
    seenx: Vec<u32>,
    /// 列 → 今の行で組に入ったか (行ごとの世代印)
    used: Vec<u32>,
    gen: u32,
    mark: Vec<u32>,
    mgen: u32,
}

impl<'a> Ctx<'a> {
    fn new(s: &'a Srcs, n: usize, m: usize) -> Self {
        let k = s.v.len();
        Ctx { s, dead: vec![false; m], bk: vec![Vec::new(); k], seen: Vec::new(), ex: vec![(0, f64::INFINITY); k], seenx: Vec::new(), used: vec![0; n], gen: 0, mark: Vec::new(), mgen: 0 }
    }

    /// 行 i の `sg * a x` の最小の活動量のための分け方。戻り値は (列ごとの最小からの伸び, 2 つ以上の文字の組と「ちょうど 1 つ」の組)。
    /// 組に入った列は `used[j] == gen`
    fn part(&mut self, p: &MipProblem, i: usize, sg: f64, lo: &[f64], up: &[f64], u: Use, work: &mut u64) -> (f64, Vec<Grp>) {
        self.gen += 1;
        let (gen, sr) = (self.gen, self.s);
        let ok = |dead: &[bool], k: u32| {
            let s = &sr.v[k as usize];
            s.row as usize != i && (u == Use::All || !dead[s.row as usize]) && (u != Use::Lp || s.lp)
        };
        let mut l: Vec<(u32, f64)> = Vec::new(); // (寄与を下げる文字, 重み)
        let w0 = *work;
        for &(j, a) in &p.rows[i] {
            if !(p.is_int[j] && lo[j] == 0.0 && up[j] == 1.0) || a == 0.0 {
                continue;
            }
            let (r, w) = (2 * j as u32 + (sg * a > 0.0) as u32, a.abs());
            for &(k, sw) in sr.of(r) {
                if ok(&self.dead, k) {
                    if self.bk[k as usize].is_empty() {
                        self.seen.push(k);
                    }
                    self.bk[k as usize].push((l.len() as u32, sw));
                }
            }
            for &(k, _) in sr.of(r ^ 1) {
                if sr.v[k as usize].exact && ok(&self.dead, k) {
                    let e = &mut self.ex[k as usize];
                    if e.0 == 0 {
                        self.seenx.push(k);
                    }
                    *e = (e.0 + 1, e.1.min(w));
                }
            }
            *work += 1 + (sr.of(r).len() + sr.of(r ^ 1).len()) as u64;
            l.push((r, w));
        }
        let (mut gain, mut out) = (0.0, Vec::new());
        // 全部の文字が正の寄与で入る「ちょうど 1 つ」の組 (伸びの大きい順)
        let mut cx: Vec<(f64, u32)> = Vec::new();
        for k in self.seenx.drain(..) {
            let (c, m) = std::mem::replace(&mut self.ex[k as usize], (0, f64::INFINITY));
            if c == sr.v[k as usize].b - sr.v[k as usize].a {
                cx.push((m, k));
            }
        }
        cx.sort_by(|x, y| y.0.total_cmp(&x.0).then(x.1.cmp(&y.1)));
        for (m, k) in cx {
            let s = &sr.v[k as usize];
            let ls = &sr.lit[s.a as usize..s.b as usize];
            *work += ls.len() as u64;
            if ls.iter().any(|t| self.used[t.0 as usize / 2] == gen) {
                continue;
            }
            // 行の係数は後で引くので、ここでは印だけ
            ls.iter().for_each(|t| self.used[t.0 as usize / 2] = gen);
            gain += m;
            out.push(Grp { lits: ls.iter().map(|t| (t.0, 0.0)).collect(), exact: true, src: Some(k) });
        }
        if !out.is_empty() {
            // 寄与 (正) を行から写す
            let mut pos: crate::fixhash::HashMap<u32, f64> = crate::fixhash::HashMap::default();
            l.iter().filter(|t| self.used[t.0 as usize / 2] == gen).for_each(|t| {
                pos.insert(t.0 ^ 1, t.1);
            });
            out.iter_mut().flat_map(|g| g.lits.iter_mut()).for_each(|t| t.1 = pos[&t.0]);
        }
        if self.seen.iter().any(|&k| self.bk[k as usize].len() > 1) {
            for &k in &self.seen {
                if !sr.v[k as usize].lp {
                    self.bk[k as usize].sort_by(|x, y| y.1.total_cmp(&x.1).then(x.0.cmp(&y.0)));
                }
                *work += self.bk[k as usize].len() as u64;
            }
            let mut ord: Vec<u32> = (0..l.len() as u32).filter(|&q| self.used[l[q as usize].0 as usize / 2] != gen).collect();
            ord.sort_by(|&x, &y| l[y as usize].1.total_cmp(&l[x as usize].1).then(x.cmp(&y)));
            self.mark.resize(self.mark.len().max(l.len()), 0);
            let (mut best, mut cur): (Vec<u32>, Vec<u32>) = (Vec::new(), Vec::new());
            // 広げる手間は、行を読んだ手間と同じだけまで
            let mut ext = *work - w0;
            for &q in &ord {
                let r = l[q as usize].0;
                if self.used[r as usize / 2] == gen {
                    continue;
                }
                // 1 つの元から、q を含む組 (どの 2 つも衝突) を取る。伸びの一番大きい元を使う
                let (mut bg, mut bs) = (0.0, u32::MAX);
                best.clear();
                for &(k, sw) in sr.of(r) {
                    let b = &self.bk[k as usize];
                    if b.len() < 2 {
                        continue;
                    }
                    *work += b.len() as u64;
                    let (s, mut wm, mut g) = (sr.v[k as usize].s, sw, 0.0);
                    cur.clear();
                    for &(t, tw) in b {
                        if t == q || self.used[l[t as usize].0 as usize / 2] == gen {
                            continue;
                        }
                        if tw + wm <= s {
                            // 重みの降順なので、q が一番軽いうちは後も入らない
                            if !sr.v[k as usize].lp && wm >= tw {
                                break;
                            }
                            continue;
                        }
                        wm = wm.min(tw);
                        g += l[t as usize].1;
                        cur.push(t);
                    }
                    if g > bg {
                        (bg, bs) = (g, k);
                        std::mem::swap(&mut best, &mut cur);
                    }
                }
                if best.is_empty() {
                    continue;
                }
                best.push(q);
                // ほかの元の文字で広げる: q と衝突し、組の全部と (元は別々でよい) 衝突するもの
                // (別々の元を継いだ組の `Σ l ≤ 1` は LP では成り立たないので、行を消すときは使わない)
                let mut one = true;
                self.mgen += 1;
                best.iter().for_each(|&t| self.mark[t as usize] = self.mgen);
                let mut c: Vec<u32> = Vec::new();
                for &(k, sw) in sr.of(r) {
                    if u != Use::Lp && k != bs && self.bk[k as usize].len() > 1 {
                        for &(t, tw) in &self.bk[k as usize] {
                            if self.mark[t as usize] != self.mgen && self.used[l[t as usize].0 as usize / 2] != gen && tw + sw > sr.v[k as usize].s {
                                self.mark[t as usize] = self.mgen;
                                c.push(t);
                            }
                        }
                    }
                }
                c.sort_by(|&x, &y| l[y as usize].1.total_cmp(&l[x as usize].1).then(x.cmp(&y)));
                for t in c {
                    let rt = l[t as usize].0;
                    let cost = sr.of(rt).iter().map(|e| self.bk[e.0 as usize].len() as u64).sum::<u64>() + best.len() as u64;
                    if cost > ext {
                        break;
                    }
                    ext -= cost;
                    *work += cost;
                    self.mgen += 1;
                    for &(k, tw) in sr.of(rt) {
                        for &(v, vw) in &self.bk[k as usize] {
                            if vw + tw > sr.v[k as usize].s {
                                self.mark[v as usize] = self.mgen;
                            }
                        }
                    }
                    if best.iter().all(|&v| self.mark[v as usize] == self.mgen) {
                        best.push(t);
                        bg += l[t as usize].1;
                        one = false;
                    }
                }
                gain += bg; // q が一番重いので、消える分は q 以外の重みの和
                best.iter().for_each(|&t| self.used[l[t as usize].0 as usize / 2] = gen);
                out.push(Grp { lits: best.iter().map(|&t| (l[t as usize].0, -l[t as usize].1)).collect(), exact: false, src: one.then_some(bs) });
            }
        }
        for k in self.seen.drain(..) {
            self.bk[k as usize].clear();
        }
        (gain, out)
    }
}

/// 列ごとの最小の活動量: (和, 大きさの和, 無限の寄与の数, 無限の列)
fn minact(r: &[(usize, f64)], sg: f64, lo: &[f64], up: &[f64]) -> (f64, f64, usize, usize) {
    let (mut act, mut mag, mut inf, mut infj) = (0.0, 0.0, 0, usize::MAX);
    for &(j, a0) in r {
        let a = sg * a0;
        let t = if a > 0.0 { a * lo[j] } else { a * up[j] };
        if act_fin(t) {
            act += t;
            mag += t.abs();
        } else {
            inf += 1;
            infj = j;
        }
    }
    (act, mag, inf, infj)
}

/// 組で見た `sg * a x` の最小の活動量 (列 `skip` を除く) の項。積の丸めの分も項にするので、[`super::exact_sum`] で足せば許容の要らない値になる
fn act_terms(r: &[(usize, f64)], sg: f64, lo: &[f64], up: &[f64], skip: usize, gs: &[Grp]) -> Vec<f64> {
    let inq: crate::fixhash::HashSet<usize> = gs.iter().flat_map(|g| g.lits.iter().map(|t| t.0 as usize / 2)).collect();
    let mut v = Vec::with_capacity(r.len() + gs.len());
    for &(j, a) in r.iter().filter(|t| t.0 != skip && !inq.contains(&t.0)) {
        let (a, b) = (sg * a, if sg * a > 0.0 { lo[j] } else { up[j] });
        let t = a * b;
        v.extend([t, a.mul_add(b, -t)]);
    }
    for g in gs {
        v.push(g.mins().0);
        // 1 − x の文字が偽なら x = 1 で、その係数 (= −寄与) が残る
        v.extend(g.lits.iter().filter(|t| t.0 & 1 == 1).map(|t| -t.1));
    }
    v
}

/// 締めの途中の問題
struct Work<'a> {
    p: &'a mut MipProblem,
    st: Stat,
    touched: Vec<usize>,
    only_cost: bool,
    /// 組を使わない (数えの土台: 列ごとの活動量だけの締めを先に止まるまで回す)
    plain: bool,
    /// `m`: 等式にする
    ties: bool,
    /// `n`: 連続列の境界は書かない (値も使わない)
    nocont: bool,
}

impl Work<'_> {
    fn set_up(&mut self, j: usize, v: f64) -> bool {
        self.p.col_up[j] = v;
        self.touched.push(j);
        self.fit(j, true)
    }
    fn set_lo(&mut self, j: usize, v: f64) -> bool {
        self.p.col_lo[j] = v;
        self.touched.push(j);
        self.fit(j, false)
    }
    fn fit(&mut self, j: usize, hi: bool) -> bool {
        let (l, u) = (self.p.col_lo[j], self.p.col_up[j]);
        if l > u {
            if l - u > 1e-6 * (1.0 + l.abs()) || self.p.is_int[j] {
                return false;
            }
            // 誤差の幅の食い違いは、元からあった側の値の 1 点にする (間の値は行のどの計算からも出ない半端な値になる)
            (self.p.col_lo[j], self.p.col_up[j]) = if hi { (l, l) } else { (u, u) };
        }
        true
    }
    /// 文字を偽 (`t` が偽) か真にする。すでに決まっていれば何もしない
    fn put(&mut self, l: u32, t: bool) -> bool {
        let j = l as usize / 2;
        if self.p.col_lo[j] == self.p.col_up[j] {
            return (self.p.col_lo[j] > 0.5) == ((l & 1 == 0) == t);
        }
        self.st.fixed += 1;
        if (l & 1 == 0) == t { self.set_lo(j, 1.0) } else { self.set_up(j, 0.0) }
    }

    /// 元 `k` の行 (「高々 1 つ」) を等式にする: 行の自由な列は全部この元の文字で、重みがそろうので、どれか 1 つが真なら活動量はいつも同じ値。
    /// 「どれか 1 つは真」はほかの行から出た (F の全部の点で成り立つ) ので、F は変わらない
    fn tie(&mut self, cx: &Ctx, k: u32) {
        let s = &cx.s.v[k as usize];
        let i = s.row as usize;
        if !s.uni || cx.dead[i] || self.p.row_lo[i] == self.p.row_up[i] || rowerr::logic(&self.p.rows[i]) > 0.0 {
            return;
        }
        let ls = &cx.s.lit[s.a as usize..s.b as usize];
        self.st.work += 2 * ls.len() as u64;
        // 表を作った後に決まった列があれば、次に作り直したときに見る
        if ls.iter().any(|t| self.p.col_lo[t.0 as usize / 2] == self.p.col_up[t.0 as usize / 2]) {
            return;
        }
        // 全部偽の活動量 (行の向き) + 重み
        let mut t = act_terms(&self.p.rows[i], s.sg, &self.p.col_lo, &self.p.col_up, usize::MAX, &[]);
        t.push(ls[0].1);
        let v = s.sg * super::exact_sum(t.into_iter());
        if v >= self.p.row_lo[i] - 1e-9 * (1.0 + v.abs()) && v <= self.p.row_up[i] + 1e-9 * (1.0 + v.abs()) {
            (self.p.row_lo[i], self.p.row_up[i]) = (v, v);
            self.st.ties += 1;
        }
    }

    /// 行 i の境界の締め (両向き)。実行不能なら偽
    fn bounds(&mut self, cx: &mut Ctx, i: usize) -> bool {
        let err = rowerr::logic(&self.p.rows[i]);
        for sg in [1.0, -1.0] {
            let b = if sg > 0.0 { self.p.row_up[i] } else { -self.p.row_lo[i] };
            if !b.is_finite() || b >= 1e20 {
                continue;
            }
            self.st.work += self.p.rows[i].len() as u64;
            let (act, mag, inf, infj) = minact(&self.p.rows[i], sg, &self.p.col_lo, &self.p.col_up);
            if inf > 1 {
                continue;
            }
            let (gain, gs) = if self.plain {
                cx.gen += 1;
                (0.0, Vec::new())
            } else {
                cx.part(self.p, i, sg, &self.p.col_lo, &self.p.col_up, Use::All, &mut self.st.work)
            };
            if !self.plain && gain <= 1e-9 {
                continue;
            }
            self.st.rows += 1;
            let mag = mag + b.abs() + gain;
            let slack = b - act - gain + 1e-9 * (1.0 + mag) + err; // 安全側に広げた余り
            let tol = 1e-6 * (1.0 + b.abs());
            if inf == 0 && slack < -tol {
                return false;
            }
            // 組に入らない列 (境界は行の初めのもの)
            for q in 0..self.p.rows[i].len() {
                let (j, a0) = self.p.rows[i][q];
                let (l, u) = (self.p.col_lo[j], self.p.col_up[j]);
                if cx.used[j] == cx.gen || l == u || a0 == 0.0 || (inf == 1 && j != infj) {
                    continue;
                }
                let (a, int) = (sg * a0, self.p.is_int[j]);
                let own = if inf == 1 { 0.0 } else if a > 0.0 { a * l } else { a * u };
                let t = (slack + own) / a;
                if t.abs() >= 1e15 || (self.only_cost && !int && self.p.cost[j] == 0.0) {
                    continue;
                }
                let d = if int { 0.5 } else { 1e-6 * (1.0 + t.abs()) };
                let mut t = if !int { t } else if a > 0.0 { int_up(t) } else { int_lo(t) };
                if !(if a > 0.0 { t < u - d } else { t > l + d }) {
                    continue;
                }
                if !int {
                    if self.nocont {
                        continue;
                    }
                    // 締めるかは広げた余りで決め、書く値は行の計算のまま (許容を引いた −0.0000264 のような値は LP と分枝を乱す。
                    // analysis/genaudit_20270102 3.3 節)。桁落ちした行の誤差の分だけは緩める
                    let mut v = act_terms(&self.p.rows[i], sg, &self.p.col_lo, &self.p.col_up, j, &gs);
                    self.st.work += v.len() as u64;
                    v.iter_mut().for_each(|x| *x = -*x);
                    v.extend([b, err]);
                    t = super::exact_sum(v.into_iter()) / a;
                }
                if int && l == 0.0 && u == 1.0 {
                    self.st.fixed += 1;
                } else if int {
                    self.st.int += 1;
                } else {
                    self.st.cont += 1;
                }
                self.st.obj += (self.p.cost[j] != 0.0) as usize;
                if !(if a > 0.0 { self.set_up(j, t) } else { self.set_lo(j, t) }) {
                    return false;
                }
            }
            if inf == 1 {
                continue;
            }
            // 組の文字: 真にすると余りを越えるものは偽、偽にすると越えるものは真
            for g in &gs {
                let (m, k, m2) = g.mins();
                for (q, &(l, d)) in g.lits.iter().enumerate() {
                    if q != k && d - m > slack + tol && !self.put(l, false) {
                        return false;
                    }
                }
                if k != usize::MAX && m2 - m > slack + tol && !self.put(g.lits[k].0, true) {
                    return false;
                }
                // 全部偽にはできない: 組のどれか 1 つは真なので、組の全部と衝突する文字は偽
                if !g.exact && -m > slack + tol {
                    self.st.must += 1;
                    if let Some(s) = g.src {
                        let s = &cx.s.v[s as usize];
                        let ls = &cx.s.lit[s.a as usize..s.b as usize];
                        self.st.work += ls.len() as u64;
                        cx.mgen += 1;
                        let (mut wm, mut inq) = (f64::INFINITY, crate::fixhash::HashSet::default());
                        g.lits.iter().for_each(|t| {
                            inq.insert(t.0);
                        });
                        ls.iter().filter(|t| inq.contains(&t.0)).for_each(|t| wm = wm.min(t.1));
                        for &(l, w) in ls {
                            if !inq.contains(&l) && w + wm > s.s && !self.put(l, false) {
                                return false;
                            }
                        }
                        if self.ties {
                            self.tie(cx, g.src.unwrap());
                        }
                    }
                }
            }
        }
        true
    }

    /// 行 i が組で見て必ず成り立つか。成り立てば消した印を付ける
    fn gone(&mut self, cx: &mut Ctx, i: usize) {
        let err = rowerr::logic(&self.p.rows[i]);
        let mut helped = false;
        for sg in [1.0, -1.0] {
            let b = if sg > 0.0 { self.p.row_up[i] } else { -self.p.row_lo[i] };
            if b == f64::INFINITY {
                continue;
            }
            // 最大の活動量 = −(向きを変えた行の最小)
            self.st.work += self.p.rows[i].len() as u64;
            let (act, mag, inf, _) = minact(&self.p.rows[i], -sg, &self.p.col_lo, &self.p.col_up);
            // 許容は行を消す前の形 ([`super::drop_redundant_rows`]) と同じ大きさ
            let tol = (1e-9 * (1.0 + b.abs()) - err).max(0.0);
            if inf > 0 || !b.is_finite() {
                return;
            }
            let _ = mag;
            if -act <= b + tol {
                continue;
            }
            if self.plain {
                return;
            }
            let (gain, _) = cx.part(self.p, i, -sg, &self.p.col_lo, &self.p.col_up, Use::Lp, &mut self.st.work);
            if -(act + gain) > b + tol {
                return;
            }
            helped = true;
        }
        if helped || self.plain {
            cx.dead[i] = true;
            self.st.gone += 1;
        }
    }

    /// 片側の行 `a x ≤ b` の係数の締め。M = 組で見た最大の活動量、e = M − b > 0。組ごとに寄与の最大 v₁ (文字 l) と、l を偽にしたときの最大 v₂ を取ると、
    /// l を偽にしたときの行の最大は M − v₁ + v₂。これが b より d = v₁ − v₂ − e だけ小さければ、l の寄与と右辺を d だけ減らせる:
    /// l が真なら元の行と同じ式、偽なら右辺 b − d = 最大なので必ず成り立つ (元の行も成り立つ)。減らした後も M − b は同じで、ほかの組の v₁ − v₂ も
    /// 変わらないので、1 つの分け方について各組 1 回で終わる。例: `3x1 + 2x2 + 2x3 ≤ 4`・`x2 + x3 ≤ 1` → M = 5、e = 1 → `x1 + 2x2 + 2x3 ≤ 2`。
    ///
    /// 行の出す衝突は減らない: 元の表の重み w・余り s で、l の重みと s が同じ d だけ減る (l が `1 − x` の形でも同じ) ので、l を含む組は同じ、
    /// 含まない組は増えるだけ。「ちょうど 1 つ」の組で l の寄与が負なら、逆の文字の重みが d 増え、s は同じ。
    fn coef(&mut self, cx: &mut Ctx, i: usize) {
        let (rl, ru) = (self.p.row_lo[i], self.p.row_up[i]);
        let sg = match (rl.is_finite(), ru.is_finite()) {
            (false, true) => 1.0,
            (true, false) => -1.0,
            _ => return,
        };
        let b = if sg > 0.0 { ru } else { -rl };
        self.st.work += self.p.rows[i].len() as u64;
        let (act, _, inf, _) = minact(&self.p.rows[i], -sg, &self.p.col_lo, &self.p.col_up);
        let tol = 1e-9 * (1.0 + b.abs());
        if inf > 0 || -act <= b + tol || rowerr::logic(&self.p.rows[i]) > 0.0 {
            return;
        }
        let (gain, mut gs) = if self.plain {
            cx.gen += 1;
            (0.0, Vec::new())
        } else {
            cx.part(self.p, i, -sg, &self.p.col_lo, &self.p.col_up, Use::Kept, &mut self.st.work)
        };
        if !self.plain && gain <= 1e-9 {
            return;
        }
        if -(act + gain) - b <= tol {
            return; // 必ず成り立つ (LP では言えないかもしれないので消さない)
        }
        let mut t = act_terms(&self.p.rows[i], -sg, &self.p.col_lo, &self.p.col_up, usize::MAX, &gs);
        t.push(b);
        let e = -super::exact_sum(t.into_iter());
        // 1 文字の組
        let (lo, up) = (&self.p.col_lo, &self.p.col_up);
        for &(j, a) in &self.p.rows[i] {
            if self.p.is_int[j] && lo[j] == 0.0 && up[j] == 1.0 && cx.used[j] != cx.gen && a != 0.0 {
                let r = 2 * j as u32 + (-sg * a > 0.0) as u32;
                gs.push(Grp { lits: vec![(r, -a.abs())], exact: false, src: None });
            }
        }
        let (mut dsum, mut ch) = (0.0, Vec::new());
        for g in &gs {
            let (m, k, m2) = g.mins();
            // 最大の側: v₁ = −m、v₂ = −m2 (向きを変えた行の最小なので符号が逆)
            let d = m2 - m - e;
            if k == usize::MAX || !d.is_finite() || d <= 1e-6 * (1.0 + b.abs()) {
                continue;
            }
            let l = g.lits[k].0;
            // 行 `sg a x ≤ b`: x の文字なら係数と右辺を d 減らす。1 − x の文字なら係数を d 増やし、右辺は同じ
            ch.push((l as usize / 2, if l & 1 == 0 { -d } else { d }));
            if l & 1 == 0 {
                dsum += d;
            }
        }
        if ch.is_empty() {
            return;
        }
        self.st.coef_rows += 1;
        self.st.coefs += ch.len();
        let p = &mut *self.p;
        let mut z = false;
        for (j, d) in ch {
            let e = p.rows[i].iter_mut().find(|t| t.0 == j).unwrap();
            e.1 += sg * d;
            if e.1.abs() < 1e-9 {
                e.1 = 0.0;
                z = true;
            }
            let v = e.1;
            if let Some(c) = p.cols[j].iter_mut().find(|t| t.0 == i) {
                c.1 = v;
            }
            p.cols[j].retain(|t| t.1 != 0.0);
        }
        if z {
            let k = p.rows[i].len();
            p.rows[i].retain(|t| t.1 != 0.0);
            p.nnz -= k - p.rows[i].len();
        }
        if sg > 0.0 {
            p.row_up[i] = b - dsum;
        } else {
            p.row_lo[i] = -(b - dsum);
        }
    }
}

/// `what` の文字の使い道で `p` を締める。`plain` なら組を使わない (数えの土台)。戻り値は (数え, 残す行の印)。実行不能なら `None`
fn run(p: &mut MipProblem, what: &str, plain: bool) -> (Stat, Option<Vec<bool>>) {
    let mut st = Stat::default();
    let sr = if plain { Srcs { v: Vec::new(), lit: Vec::new(), at: vec![0; 2 * p.n + 1], of: Vec::new() } } else { Srcs::new(p, &p.col_lo, &p.col_up, &mut st.work) };
    (st.srcs, st.exact) = (sr.v.len(), sr.v.iter().filter(|s| s.exact).count());
    let (n, m) = (p.n, p.m);
    if sr.v.is_empty() && !plain {
        return (st, Some(vec![true; m]));
    }
    let mut cx = Ctx::new(&sr, n, m);
    let mut w = Work { p, st, touched: Vec::new(), only_cost: what.contains('o'), plain, ties: what.contains('m'), nocont: what.contains('n') };
    if what.contains('b') {
        let mut q: Vec<usize> = (0..m).collect();
        let (w0, mut first) = (w.st.work, 0);
        let mut mark = vec![false; m];
        while !q.is_empty() {
            for &i in &q {
                if !w.bounds(&mut cx, i) {
                    return (w.st, None);
                }
                // 見直しは、最初の 1 回の手間と同じだけまで
                if first > 0 && w.st.work - w0 > 2 * first {
                    break;
                }
            }
            if first == 0 {
                first = w.st.work - w0;
            } else if w.st.work - w0 > 2 * first {
                break;
            }
            q.clear();
            for j in std::mem::take(&mut w.touched) {
                for &(i, _) in &w.p.cols[j] {
                    if !std::mem::replace(&mut mark[i], true) {
                        q.push(i);
                    }
                }
            }
            q.sort_unstable();
            q.iter().for_each(|&i| mark[i] = false);
        }
    }
    for i in 0..m {
        if what.contains('r') {
            w.gone(&mut cx, i);
        }
        if what.contains('c') && !cx.dead[i] {
            w.coef(&mut cx, i);
        }
    }
    (w.st, Some(cx.dead.iter().map(|d| !d).collect()))
}

/// 伝播子の 1 つの組: 文字と寄与 (行に無い列は 0)。`lo` は寄与の最小 (高々 1 つなら 0 も入る)
struct PGrp {
    exact: bool,
    lits: Vec<(u32, f64)>,
    lo: f64,
}

/// 伝播子の行の片側 `sg * a x ≤ b`
struct PRow {
    row: u32,
    sg: f64,
    gs: Vec<PGrp>,
    rest: Vec<(u32, f64)>,
    /// 列ごとの余りがこれを越えるうちは、組で見ても何も出ない
    cap: f64,
    len: u64,
}

pub(crate) struct Data {
    rows: Vec<PRow>,
    /// 列 → 行
    of: super::listmap::ListMap,
}

static CACHE: crate::solve_id::Slots<Option<(super::solvestate::RowsKey, std::sync::Arc<Data>)>> = crate::solve_id::Slots::new(|| None);

/// 求解の始めに作り置きを捨てる ([`super::solvestate`])
pub(crate) fn clear() -> bool {
    CACHE.lock().unwrap().take().is_some()
}

/// 問題 `p` の伝播子の行 (同じ問題なら作り置き)
fn data(p: &MipProblem) -> std::sync::Arc<Data> {
    if let Some((k, d)) = CACHE.lock().unwrap().as_ref() {
        if k.is(p) {
            return d.clone();
        }
    }
    let d = std::sync::Arc::new(Data::new(p));
    *CACHE.lock().unwrap() = Some((super::solvestate::RowsKey::of(p), d.clone()));
    d
}

impl Data {
    fn new(p: &MipProblem) -> Data {
        let (lo, up, mut w) = (&p.col_lo[..], &p.col_up[..], 0u64);
        let sr = Srcs::new(p, lo, up, &mut w);
        let mut cx = Ctx::new(&sr, p.n, p.m);
        let mut rows: Vec<PRow> = Vec::new();
        // 行に無い列を組に足す分は、全部で問題の非零の数まで
        let mut room = p.nnz;
        let mut cnt: crate::fixhash::HashMap<u32, (u32, f64)> = Default::default();
        for i in 0..p.m {
            for sg in [1.0, -1.0] {
                let b = if sg > 0.0 { p.row_up[i] } else { -p.row_lo[i] };
                if !b.is_finite() || sr.v.is_empty() {
                    continue;
                }
                let r = &p.rows[i];
                let (mx, _, inf, _) = minact(r, -sg, lo, up);
                if inf == 0 && -mx <= b {
                    continue; // いつも成り立つ
                }
                let (gain, gs) = cx.part(p, i, sg, lo, up, Use::All, &mut w);
                // 「ちょうど 1 つ」の元のうち、行の列を 2 つ以上含むもの (文字が決まっていくと、残りの文字の寄与の最小が上がる)
                cnt.clear();
                let free = |j: usize| p.is_int[j] && lo[j] == 0.0 && up[j] == 1.0;
                let mut cf: crate::fixhash::HashMap<u32, f64> = Default::default();
                for &(j, a) in r.iter().filter(|t| free(t.0)) {
                    for l in [2 * j as u32, 2 * j as u32 + 1] {
                        w += sr.of(l).len() as u64;
                        for &(k, _) in sr.of(l).iter().filter(|e| sr.v[e.0 as usize].exact && sr.v[e.0 as usize].row as usize != i) {
                            let e = cnt.entry(k).or_insert((0, 0.0));
                            *e = (e.0 + 1, e.1 + a.abs());
                        }
                    }
                    cf.insert(j as u32, sg * a);
                }
                cnt.retain(|_, e| e.0 > 1);
                if gain <= 1e-9 && cnt.is_empty() {
                    continue;
                }
                // 列 → 組 (行の列は元の組の番号、足した列は u32::MAX)
                let mut own: crate::fixhash::HashMap<u32, u32> = Default::default();
                let mut out: Vec<PGrp> = Vec::new();
                for g in gs {
                    g.lits.iter().for_each(|t| {
                        own.insert(t.0 / 2, out.len() as u32);
                    });
                    out.push(PGrp { exact: g.exact, lits: g.lits, lo: 0.0 });
                }
                let mut ord: Vec<(f64, u32)> = cnt.iter().map(|(&k, e)| (e.1, k)).collect();
                ord.sort_by(|x, y| y.0.total_cmp(&x.0).then(x.1.cmp(&y.1)));
                for (_, k) in ord {
                    let s = &sr.v[k as usize];
                    let ls = &sr.lit[s.a as usize..s.b as usize];
                    w += ls.len() as u64;
                    let add = ls.iter().filter(|t| !cf.contains_key(&(t.0 / 2))).count();
                    // まだ組に入っていない文字だけの元か、「高々 1 つ」の 1 組を丸ごと含む元
                    let gs: Vec<u32> = ls.iter().filter_map(|t| own.get(&(t.0 / 2)).copied()).collect();
                    let g = gs.first().copied();
                    let fits = g.is_none_or(|g| g != u32::MAX && !out[g as usize].exact && gs.iter().all(|&h| h == g) && gs.len() == out[g as usize].lits.len());
                    if add > room || !fits {
                        continue;
                    }
                    room -= add;
                    let q = g.map_or(out.len(), |g| g as usize);
                    let lits = ls
                        .iter()
                        .map(|t| {
                            let c = cf.get(&(t.0 / 2)).copied();
                            own.insert(t.0 / 2, if c.is_some() { q as u32 } else { u32::MAX });
                            (t.0, c.map_or(0.0, |a| if t.0 & 1 == 0 { a } else { -a }))
                        })
                        .collect();
                    let n = PGrp { exact: true, lits, lo: 0.0 };
                    if q == out.len() { out.push(n) } else { out[q] = n }
                }
                if out.is_empty() {
                    continue;
                }
                let (mut pot, mut big) = (0.0, 0.0f64);
                for g in &mut out {
                    g.lo = g.lits.iter().fold(if g.exact { f64::INFINITY } else { 0.0 }, |m, t| m.min(t.1));
                    pot += g.lits.iter().map(|t| t.1.abs()).sum::<f64>();
                    big = g.lits.iter().fold(big, |m, t| m.max(t.1 - g.lo));
                }
                let rest: Vec<(u32, f64)> = r.iter().filter(|t| !own.contains_key(&(t.0 as u32))).map(|&(j, a)| (j as u32, sg * a)).collect();
                big = rest.iter().fold(big, |m, t| m.max(t.1.abs() * (up[t.0 as usize] - lo[t.0 as usize])));
                let cap = (pot + big) * (1.0 + 1e-9) + 1e-6 * (1.0 + b.abs());
                let len = rest.len() as u64 + out.iter().map(|g| g.lits.len() as u64).sum::<u64>();
                rows.push(PRow { row: i as u32, sg, gs: out, rest, cap, len });
            }
        }
        let mut of = super::listmap::ListMap::new(p.n);
        for (k, r) in rows.iter().enumerate() {
            r.rest.iter().map(|t| t.0).chain(r.gs.iter().flat_map(|g| g.lits.iter().map(|t| t.0 / 2))).for_each(|j| of.push(j as usize, k as u32));
        }
        crate::ticks::add(crate::ticks::PROP, w);
        Data { rows, of }
    }
}

/// 説明つきの伝播子 (利用者の提案、2027-01-02)。行 `a x ≤ b` に、組ごとに μ 倍した `Σ l ≤ 1` (高々 1 つなら μ ≤ 0) か `Σ l = 1` を引いた行
/// `a x − Σ_g μ_g (Σ_g l − 1) ≤ b` は、どの μ でも大域的に正しい。今の境界での組の寄与の最小 m を μ にすると、この行の列ごとの最小が組で見た最小に
/// 等しい。締めも矛盾も説明もこの 1 本を [`super::domain::Domain::tighten_le_row`] で伝播して出すので、ここの検出は「どの行を作るか」を選ぶだけ。
///
/// 説明に入る文字は、寄与が m より小さいので偽でないと困る文字だけ。例: `z ≥ 3 x1 + 5 x2 + 8 x3`・`x1 + x2 + x3 = 1` で x1 = 0 → μ = 5 の行は
/// `z ≥ 5 − 2 x1 + 3 x3`、理由は x1 = 0 だけ。真に決まった文字があれば μ = 寄与の最小で、理由はその文字だけになる。
///
/// 前処理の締め ([`Work::bounds`]) は、この伝播を問題の境界で 1 回かけたものと同じ (試験 `same_as_presolve`)。
pub(crate) struct State {
    data: std::sync::Arc<Data>,
    pend: Vec<u32>,
    mark: Vec<bool>,
    /// 行ごとの (手間, 出した数, 最後に見た回)
    rs: Vec<(u64, u64, u64)>,
    call: u64,
    /// ふつうの伝播の (手間, 締めた数)
    pub(crate) base: (u64, u64),
    /// (見た行, 作った行, 締めた数, 矛盾, 手間)
    pub(crate) stat: [u64; 5],
    /// [`TOTAL`] に足し終えた `stat`
    told: [u64; 5],
    /// 試験: 手間で休ませない
    pub(crate) free: bool,
}

impl Clone for State {
    fn clone(&self) -> Self {
        State { data: self.data.clone(), pend: self.pend.clone(), mark: self.mark.clone(), rs: self.rs.clone(), told: self.stat, ..*self }
    }
}

impl Drop for State {
    fn drop(&mut self) {
        for (t, (a, b)) in TOTAL.iter().zip(self.stat.iter().zip(&self.told)) {
            t.fetch_add(a - b, std::sync::atomic::Ordering::Relaxed);
        }
    }
}

/// 全部の伝播子の数えの合計 (診断): [`State::stat`] と、載せた回数、行の数
pub(crate) static TOTAL: [std::sync::atomic::AtomicU64; 7] = [const { std::sync::atomic::AtomicU64::new(0) }; 7];

pub(crate) fn report() {
    if val().contains(['l', 't']) {
        let v: Vec<u64> = TOTAL.iter().map(|a| a.swap(0, std::sync::atomic::Ordering::Relaxed)).collect();
        eprintln!("MIP: GRPACT prop: seen {} made {} tightened {} conflicts {} work {} attached {} rows {}", v[0], v[1], v[2], v[3], v[4], v[5], v[6]);
    }
}

impl State {
    /// 行がなければ `None`
    pub(crate) fn new(p: &MipProblem) -> Option<State> {
        let data = data(p);
        let add = |k: usize, v: u64| TOTAL[k].fetch_add(v, std::sync::atomic::Ordering::Relaxed);
        add(5, 1);
        add(6, data.rows.len() as u64);
        if data.rows.is_empty() {
            return None;
        }
        let rs = vec![(0, 0, 0); data.rows.len()];
        let mut s = State { data, pend: Vec::new(), mark: vec![false; p.n], rs, call: 0, base: (0, 0), stat: [0; 5], told: [0; 5], free: false };
        // 始めは全部の行を見る
        (0..p.n).for_each(|j| s.note(j));
        Some(s)
    }

    #[inline]
    pub(crate) fn note(&mut self, j: usize) {
        if j < self.mark.len() && !self.mark[j] && !self.data.of.get(j).is_empty() {
            self.mark[j] = true;
            self.pend.push(j as u32);
        }
    }

    pub(crate) fn idle(&self) -> bool {
        self.pend.is_empty()
    }

    /// 見る行の番号を取り出す (待ちは空にする)。1 行の手間の累計が「(出した数 + 1) × ふつうの伝播が 1 つ締めるのに使っている手間」を越えた行は休む。
    /// 休んだ行しか残っていなくても列の行の並びを見て回る手間はかかるので、全体でも同じ線で休む
    pub(crate) fn take(&mut self) -> Vec<u32> {
        let price = self.base.0 as f64 / self.base.1.max(1) as f64;
        let rest = !self.free && self.stat[4] as f64 > (self.stat[2] + self.stat[3] + self.rs.len() as u64) as f64 * price + self.base.0 as f64;
        self.call += 1;
        let mut v = Vec::new();
        for j in self.pend.drain(..) {
            self.mark[j as usize] = false;
            if rest {
                continue;
            }
            for &k in self.data.of.get(j as usize) {
                self.stat[4] += 1;
                let r = &mut self.rs[k as usize];
                if std::mem::replace(&mut r.2, self.call) != self.call && (self.free || r.0 as f64 <= (r.1 + 1) as f64 * price) {
                    v.push(k);
                }
            }
        }
        v
    }

    /// 行 `k` の (問題の行, 向き, 列ごとの余りの上限)
    pub(crate) fn head(&self, k: u32) -> (usize, f64, f64) {
        let r = &self.data.rows[k as usize];
        (r.row as usize, r.sg, r.cap)
    }

    /// 行 `k` が `n` 個出した
    pub(crate) fn found(&mut self, k: u32, n: usize, conflict: bool) {
        self.rs[k as usize].1 += n as u64 + conflict as u64;
        self.stat[2] += n as u64;
        self.stat[3] += conflict as u64;
    }

    /// 行 `k` (右辺 `b`) を今の境界で見て、何か出るなら伝播する行を作る。`frac` は連続列の締めの幅の割合
    pub(crate) fn row(&mut self, p: &MipProblem, k: u32, b: f64, frac: f64, lo: &[f64], up: &[f64]) -> Option<(Vec<(usize, f64)>, f64)> {
        let data = self.data.clone();
        let r = &data.rows[k as usize];
        self.rs[k as usize].0 += r.len;
        self.stat[0] += 1;
        self.stat[4] += r.len;
        let (mut act, mut ninf, mut infj) = (0.0, 0, u32::MAX);
        for &(j, a) in &r.rest {
            let t = if a > 0.0 { a * lo[j as usize] } else { a * up[j as usize] };
            if act_fin(t) {
                act += t;
            } else {
                ninf += 1;
                infj = j;
            }
        }
        if ninf > 1 {
            return None;
        }
        // 文字が (真, 偽) になれるか
        let can = |l: u32| {
            let j = l as usize / 2;
            let (one, zero) = (up[j] > 0.5, lo[j] < 0.5);
            if l & 1 == 0 { (one, zero) } else { (zero, one) }
        };
        let mut mu: Vec<f64> = Vec::with_capacity(r.gs.len());
        let mut better = false;
        for g in &r.gs {
            let (mut m, mut base, mut fixed, mut plain) = (if g.exact { f64::INFINITY } else { 0.0 }, 0.0, None, 0.0);
            for &(l, d) in &g.lits {
                // 1 − x の文字が偽なら x = 1 で −d
                base += if l & 1 == 1 { -d } else { 0.0 };
                match can(l) {
                    (true, false) => fixed = Some(d),
                    (true, true) => {
                        m = m.min(d);
                        plain += d.min(0.0);
                    }
                    _ => {}
                }
            }
            if m == f64::INFINITY && fixed.is_none() {
                return None; // 「ちょうど 1 つ」の全部が偽: 組の行そのものが破れている
            }
            let v = fixed.unwrap_or(m);
            act += base + v;
            // 列ごとの最小より強いか
            better |= fixed.is_none() && v > plain + 1e-9 * (1.0 + plain.abs());
            mu.push(if fixed.is_some() { g.lo } else { m });
        }
        // どの組も列ごとの最小と同じなら、ふつうの行の伝播で足りる
        if !better {
            return None;
        }
        let gap = b - act;
        let tol = 1e-6 * (1.0 + b.abs());
        let hit = (ninf == 0 && gap < -tol)
            || r.rest.iter().any(|&(j, a)| {
                let (j, inf) = (j as usize, ninf == 1);
                let (l, u) = (lo[j], up[j]);
                if l == u || (inf && j != infj as usize) {
                    return false;
                }
                // 境界 `side` が `v` まで動く
                let own = if inf { 0.0 } else if a > 0.0 { a * l } else { a * u };
                let (v, side) = ((gap + own) / a, if a > 0.0 { u } else { l });
                if p.is_int[j] {
                    return if a > 0.0 { int_up(v) < u - 0.5 } else { int_lo(v) > l + 0.5 };
                }
                let step = if side.is_infinite() { 0.0 } else if (u - l).is_finite() { (frac * (u - l)).max(1e-6 * (1.0 + side.abs().min(1e6))) } else { 1e-3 * (1.0 + side.abs()) };
                v.abs() < 1e15 && if a > 0.0 { v < u - step } else { v > l + step }
            })
            || (ninf == 0 && r.gs.iter().zip(&mu).any(|(g, &m)| g.lits.iter().any(|&(l, d)| d - m > gap + tol && can(l) == (true, true))));
        if !hit {
            return None;
        }
        self.stat[1] += 1;
        let (mut out, mut rhs, mut mag): (Vec<(usize, f64)>, _, _) = (Vec::with_capacity(r.len as usize), vec![b], b.abs());
        out.extend(r.rest.iter().map(|&(j, a)| (j as usize, a)));
        for (g, &m) in r.gs.iter().zip(&mu) {
            let neg = g.lits.iter().filter(|t| t.0 & 1 == 1).count();
            rhs.push(m * (neg as f64 - 1.0));
            mag += m.abs() * neg.max(1) as f64;
            out.extend(g.lits.iter().filter(|t| t.1 != m).map(|&(l, d)| (l as usize / 2, if l & 1 == 0 { d - m } else { m - d })));
            mag += g.lits.len() as f64 * m.abs();
        }
        Some((out, super::exact_sum(rhs.into_iter()) + 4.0 * f64::EPSILON * mag))
    }
}

/// 前処理の中で使う。締めた問題 (何も出なければ `None`、実行不能なら `Err`)
pub(crate) fn apply(p: &MipProblem, post: bool) -> Result<Option<MipProblem>, ()> {
    let t0 = std::time::Instant::now();
    let mut q = p.clone();
    let (st, keep) = run(&mut q, val(), false);
    crate::ticks::pre_add(crate::ticks::PX_HNF, st.work);
    diag_log!("MIP: GRPACT {}: {st:?} infeasible {} ({:.4}s)", if post { "post" } else { "entry" }, keep.is_none(), t0.elapsed().as_secs_f64());
    // 診断 `ENOMOTO_MIP_DIAG_GRPACT=sol:ファイル`: 列の順の値の点 (公開の解) を、締める前と後の問題が破る量。列の数が合うときだけ
    if let Some(x) = env_str!("ENOMOTO_MIP_DIAG_GRPACT").and_then(|v| v.strip_prefix("sol:").map(str::to_string)).and_then(|f| std::fs::read_to_string(f).ok()) {
        let x: Vec<f64> = x.lines().filter_map(|l| l.trim().parse().ok()).collect();
        let viol = |p: &MipProblem| {
            let b = (0..p.n).map(|j| (p.col_lo[j] - x[j]).max(x[j] - p.col_up[j])).fold(0.0, f64::max);
            (0..p.m).fold(b, |v, i| {
                let (a, m) = p.rows[i].iter().fold((0.0, 1.0f64), |t, &(j, a)| (t.0 + a * x[j], t.1.max((a * x[j]).abs())));
                v.max((p.row_lo[i] - a).max(a - p.row_up[i]) / m)
            })
        };
        if x.len() == p.n {
            eprintln!("GRPACT-SOL {} before {:.3e} after {:.3e} infeasible {}", if post { "post" } else { "entry" }, viol(p), viol(&q), keep.is_none());
        }
    }
    let Some(keep) = keep else { return Err(()) };
    if !st.any() {
        return Ok(None);
    }
    Ok(Some(if st.gone > 0 { super::keep_rows(q, &keep) } else { q }))
}

/// 診断 `ENOMOTO_MIP_DIAG_GRPACT`: 前処理の後の問題で、列ごとの活動量の締めを止まるまで回した後に、組で新しく締まる分を数えて 1 行出す
pub(crate) fn census(p: &MipProblem) {
    let mut q = p.clone();
    let (a, _) = run(&mut q, "b", true);
    let base = q.clone();
    let mut out = format!("GRPACT-CENSUS {{\"m\":{},\"n\":{},\"nnz\":{},\"plain\":{}", p.m, p.n, p.nnz, a.cont + a.int + a.fixed);
    for what in ["b", "r", "c", "bm", "bmrc"] {
        let mut q = base.clone();
        if what.contains('c') {
            // 列ごとの活動量で締まる係数は先に済ませる
            run(&mut q, "c", true);
        }
        let t0 = std::time::Instant::now();
        let (s, k) = run(&mut q, what, false);
        out += &format!(
            ",\"{what}\":{{\"srcs\":{},\"exact\":{},\"rows\":{},\"cont\":{},\"int\":{},\"obj\":{},\"fixed\":{},\"must\":{},\"ties\":{},\"gone\":{},\"coefs\":{},\"coef_rows\":{},\"inf\":{},\"work\":{},\"s\":{:.4}}}",
            s.srcs, s.exact, s.rows, s.cont, s.int, s.obj, s.fixed, s.must, s.ties, s.gone, s.coefs, s.coef_rows, k.is_none(), s.work, t0.elapsed().as_secs_f64()
        );
    }
    eprintln!("{out}}}");
}

#[cfg(test)]
mod tests {
    use super::super::domain::{ConflictSrc, ConflictStart, Domain};
    use super::*;
    const INF: f64 = f64::INFINITY;

    struct Rng(u64);
    impl Rng {
        fn n(&mut self, k: u64) -> usize {
            self.0 = self.0.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            ((self.0 >> 33) % k) as usize
        }
    }

    type Row = (Vec<(usize, f64)>, f64, f64);
    fn prob(r: Vec<Row>, up: Vec<f64>, int: Vec<bool>) -> MipProblem {
        let n = up.len();
        let (mut a, mut l, mut u) = (Vec::new(), Vec::new(), Vec::new());
        r.into_iter().for_each(|(x, y, z)| {
            a.push(x);
            l.push(y);
            u.push(z);
        });
        MipProblem::from_rows(vec![0.0; n], up, vec![1.0; n], 0.0, 1.0, int, a, l, u)
    }

    /// turia の形 (下限)・高々 1 つの上限・係数の締め・LP でも余分な行
    #[test]
    fn examples() {
        let one = |k: &[usize]| k.iter().map(|&j| (j, 1.0)).collect::<Vec<_>>();
        let z = vec![(0, 1.0), (1, -3.0), (2, -5.0), (3, -4.0)];
        let mut p = prob(vec![(z.clone(), 0.0, INF), (one(&[1, 2, 3]), 1.0, 1.0)], vec![INF, 1.0, 1.0, 1.0], vec![false, true, true, true]);
        assert!(run(&mut p, "b", false).1.is_some());
        assert!((p.col_lo[0] - 3.0).abs() < 1e-6, "{:?}", p.col_lo);
        let mut p = prob(vec![(z, -INF, 0.0), (one(&[1, 2, 3]), -INF, 1.0)], vec![INF, 1.0, 1.0, 1.0], vec![false, true, true, true]);
        run(&mut p, "b", false);
        assert!((p.col_up[0] - 5.0).abs() < 1e-6, "{:?}", p.col_up);
        let mut p = prob(vec![(vec![(0, 3.0), (1, 2.0), (2, 2.0)], -INF, 4.0), (one(&[1, 2]), -INF, 1.0)], vec![1.0; 3], vec![true; 3]);
        run(&mut p, "c", false);
        assert!(p.rows[0] == vec![(0, 1.0), (1, 2.0), (2, 2.0)] && p.row_up[0] == 2.0, "{:?}", p.rows);
        let mut p = prob(vec![(one(&[0, 1, 2, 3]), -INF, 2.0), (one(&[0, 1]), -INF, 1.0), (one(&[2, 3]), -INF, 1.0)], vec![1.0; 4], vec![true; 4]);
        assert_eq!(run(&mut p, "r", false).1.unwrap(), [false, true, true]);
        // 5 x0 + 3 x1 + y >= 2、x0 + x1 <= 1 → x0 + x1 = 1
        let mut p = prob(vec![(vec![(0, 5.0), (1, 3.0), (2, 1.0)], 2.0, INF), (one(&[0, 1]), -INF, 1.0)], vec![1.0; 3], vec![true; 3]);
        run(&mut p, "bm", false);
        assert_eq!((p.row_lo[1], p.row_up[1]), (1.0, 1.0));
        // 3 本の対から出るクリークの行は、整数では余分でも LP では余分でないので残す
        let mut p = prob(vec![(one(&[0, 1, 2]), -INF, 1.0), (one(&[0, 1]), -INF, 1.0), (one(&[1, 2]), -INF, 1.0), (one(&[0, 2]), -INF, 1.0)], vec![1.0; 3], vec![true; 3]);
        assert!(run(&mut p, "r", false).1.unwrap()[0]);
    }

    /// 伝播子の小さい例: a = (3, 5, 8)・x1 = 0 なら z ≥ 5、理由は x1 = 0 だけ。書く値に許容は混ざらない
    #[test]
    fn learns_short_reason() {
        let one = |k: &[usize]| k.iter().map(|&j| (j, 1.0)).collect::<Vec<_>>();
        // z ≥ 3 x1 + 5 x2 + 8 x3、z + 2 y ≤ 5.5 (y は 0-1)
        let p = prob(vec![(vec![(0, 1.0), (1, -3.0), (2, -5.0), (3, -8.0)], 0.0, INF), (one(&[1, 2, 3]), 1.0, 1.0), (vec![(0, 1.0), (4, 2.0)], -INF, 6.5)], vec![INF, 1.0, 1.0, 1.0, 1.0], vec![false, true, true, true, true]);
        let mut d = Domain::new(&p);
        d.grp_attach(&p, true);
        d.grp_mut().unwrap().free = true;
        assert!(d.propagate(&p));
        assert!((d.lo[0] - 3.0).abs() < 1e-9 && d.up[3] == 0.0);
        d.commit_root();
        d.tighten_upper(&p, 1, 0.0);
        assert!(d.propagate(&p));
        assert!((d.lo[0] - 5.0).abs() < 1e-6 && d.up[4] == 0.0, "{:?} {:?}", d.lo, d.up);
        // 上限が緩ければ、作る行は −z − 2 x1 + 3 x3 ≤ −5 (偽でないと困るのは x1 だけ)
        let p = prob(vec![(vec![(0, 1.0), (1, -3.0), (2, -5.0), (3, -8.0)], 0.0, INF), (one(&[1, 2, 3]), 1.0, 1.0)], vec![INF, 1.0, 1.0, 1.0], vec![false, true, true, true]);
        let mut d = Domain::new(&p);
        d.grp_attach(&p, true);
        d.grp_mut().unwrap().free = true;
        assert!(d.propagate(&p));
        d.commit_root();
        d.tighten_upper(&p, 1, 0.0);
        assert!(d.propagate(&p));
        let (row, b) = d.cyc_row(0).unwrap();
        assert!(row == &[(0, -1.0), (1, -2.0), (3, 3.0)] && (b + 5.0).abs() < 1e-12, "{row:?} {b}");
        // z の下限が組からしか出ない形: z ≥ 3 x1 + 5 x2 + 8 x3 と z ≤ 4 + 4 w で、w = 0・x1 = 0 の衝突の節は 2 文字
        let p = prob(vec![(vec![(0, 1.0), (1, -5.0), (2, -6.0), (3, -3.0)], 0.0, INF), (one(&[1, 2, 3]), 1.0, 1.0), (vec![(0, 1.0), (4, -4.0)], -INF, 4.0)], vec![INF, 1.0, 1.0, 1.0, 1.0], vec![false, true, true, true, true]);
        let mut d = Domain::new(&p);
        d.grp_attach(&p, true);
        d.grp_mut().unwrap().free = true;
        assert!(d.propagate(&p));
        d.commit_root();
        d.tighten_upper(&p, 3, 0.0);
        assert!(d.propagate(&p));
        assert!(d.lo[0] >= 5.0 - 1e-6 && d.lo[4] == 1.0, "{:?}", d.lo);
    }

    /// 前処理の締め 1 回と、伝播子を問題の境界で回したもの・EQACT が同じ境界を出す (別々の書き方の突き合わせ)
    #[test]
    fn same_as_presolve() {
        let mut g = Rng(77);
        let (mut n, mut ne) = (0, 0);
        for it in 0..3000 {
            let k = 2 + g.n(4);
            let w = 1 + g.n(3);
            // z_w ≥ Σ a x (組が 1 つ)、上限側の行も混ぜる
            let mut rows = vec![((0..k).map(|j| (j, 1.0)).collect::<Vec<_>>(), if g.n(4) > 0 { 1.0 } else { -INF }, 1.0)];
            for z in 0..w {
                let mut r: Vec<(usize, f64)> = (0..k).map(|j| (j, -(1.0 + g.n(9) as f64) * 0.1)).collect();
                r.push((k + z, 1.0));
                rows.push(if g.n(2) == 0 { (r, 0.0, INF) } else { (r, -INF, 0.3) });
            }
            let mut up = vec![1.0; k];
            up.extend(vec![20.0; w]);
            let mut int = vec![true; k];
            int.extend(vec![false; w]);
            let p = prob(rows, up, int);
            let mut q = p.clone();
            assert!(run(&mut q, "b", false).1.is_some());
            let mut d = Domain::new(&p);
            d.grp_attach(&p, true);
            if let Some(g) = d.grp_mut() {
                g.free = true;
            }
            // 連続列の締めの幅の線 (既定は幅の 3 割) を外して比べる
            d.cont_frac = Some(0.0);
            assert!(d.propagate(&p));
            for j in k..k + w {
                // 行ごとの伝播だけで出る分は前処理の側では別の所が出すので、弱い方がないことと、組で出た分が同じことを見る
                let (a, b) = ((q.col_lo[j], q.col_up[j]), (d.lo[j], d.up[j]));
                if a != (p.col_lo[j], p.col_up[j]) {
                    assert!((a.0 - b.0).abs() < 1e-9 && (a.1 - b.1).abs() < 1e-9, "{it}: 前処理 {a:?} 伝播子 {b:?} {:?}", p.rows);
                    n += 1;
                    // 0.1 の倍数の行から出る値は 0.1 の倍数のまま
                    for v in [a.0, a.1] {
                        assert!((v * 10.0 - (v * 10.0).round()).abs() < 1e-12, "{it}: 半端な値 {v}");
                    }
                }
            }
            if let Ok(Some(e)) = super::super::eqact::apply(&p) {
                for j in k..k + w {
                    assert!((e.col_lo[j] - q.col_lo[j]).abs() < 1e-6, "{it}: EQACT {} 部品 {} {:?}", e.col_lo[j], q.col_lo[j], p.rows);
                    ne += 1;
                }
            }
        }
        assert!(n > 1000 && ne > 1000, "{n} {ne}");
    }

    /// 乱数の小さい問題の全部の整数点で、締める前と後の実行可能な点の集合がちょうど同じ (使い道ごとと、全部)。実行不能と言うのは解がないときだけ
    #[test]
    fn brute_force() {
        let mut g = Rng(20270102);
        let mut hit = [0usize; 11];
        for it in 0..12000 {
            let (nb, ng) = (3 + g.n(5), g.n(3));
            let n = nb + ng;
            let up: Vec<f64> = (0..n).map(|j| if j < nb { 1.0 } else { 1.0 + g.n(3) as f64 }).collect();
            let mut rows: Vec<Row> = Vec::new();
            // 組の行: 補の文字・倍率・重みのちがう行も混ぜる
            for _ in 0..1 + g.n(4) {
                let (c, eq, neg) = ([1.0, 2.0, -1.0][g.n(3)], g.n(2) == 0, g.n(3) == 0);
                let (mut r, mut b) = (Vec::new(), 1.0);
                for j in 0..nb {
                    if g.n(2) == 0 {
                        let s = neg && g.n(3) == 0;
                        r.push((j, if s { -c } else { c }));
                        b -= s as usize as f64;
                    }
                }
                if r.len() > 1 {
                    rows.push((r, if eq || c < 0.0 { c * b } else { -INF }, if eq || c > 0.0 { c * b } else { INF }));
                }
            }
            for _ in 0..1 + g.n(4) {
                let r: Vec<(usize, f64)> = (0..n).map(|j| (j, if g.n(4) > 0 { g.n(11) as f64 - if it % 2 == 0 { 5.0 } else { 0.0 } } else { 0.0 })).filter(|e| e.1 != 0.0).collect();
                if r.len() > 1 {
                    let (b, k) = (g.n(15) as f64 - if it % 2 == 0 { 7.0 } else { 0.0 }, g.n(4));
                    rows.push((r, if k != 0 { -INF } else { b }, if k == 0 { b + 3.0 } else { b }));
                    if k == 1 {
                        let e = rows.last_mut().unwrap();
                        (e.1, e.2) = (b, INF);
                    }
                }
            }
            let p = prob(rows, up.clone(), vec![true; n]);
            for (wi, what) in ["b", "r", "c", "bmrc"].into_iter().enumerate() {
                let mut q = p.clone();
                let (st, keep) = run(&mut q, what, false);
                let ok = keep.is_some();
                let q = keep.map(|k| super::super::keep_rows(q, &k));
                hit[wi] += st.any() as usize;
                hit[4] += !ok as usize;
                hit[5] += st.must;
                hit[6] += st.exact;
                hit[7] += st.ties;
                // 伝播子: 乱数で一部の列を決めた局所の境界で、残る実行可能な点を失わない。矛盾の節・説明も、実行可能な点を切らない
                if what == "b" {
                    let (mut l, mut u) = (p.col_lo.clone(), p.col_up.clone());
                    for j in 0..n {
                        if g.n(3) == 0 {
                            let v = g.n(up[j] as u64 + 1) as f64;
                            (l[j], u[j]) = (v, v);
                        }
                    }
                    let mut d = Domain::new(&p);
                    d.grp_attach(&p, true);
                    if let Some(g) = d.grp_mut() {
                        g.free = true;
                    }
                    let mut ok = d.propagate(&p);
                    for j in 0..n {
                        if ok && l[j] == u[j] {
                            d.tighten_lower(&p, j, l[j]);
                            if !d.infeasible {
                                d.tighten_upper(&p, j, u[j]);
                            }
                            ok = !d.infeasible && d.propagate(&p);
                        }
                    }
                    if let Some(g) = d.grp_mut() {
                        hit[9] += g.stat[2] as usize;
                    }
                    let mut cl = Vec::new();
                    if let Some(src) = d.conflict.filter(|_| !ok) {
                        hit[8] += matches!(src, ConflictSrc::Cyc(_)) as usize;
                        cl = d.analyze_multi(&p, ConflictStart::Src(src), 1000, true);
                        hit[10] += cl.len();
                    }
                    let mut x = vec![0.0; n];
                    loop {
                        if p.is_feasible(&x, 1e-9) {
                            if (0..n).all(|j| x[j] >= l[j] && x[j] <= u[j]) {
                                assert!(ok && (0..n).all(|j| x[j] >= d.lo[j] && x[j] <= d.up[j]), "{it} 伝播子: {x:?} を失う {ok} {:?} {:?} {l:?} {u:?} {:?} {:?} {:?}", d.lo, d.up, p.rows, p.row_lo, p.row_up);
                            }
                            for c in &cl {
                                assert!(c.iter().any(|&(j, hi, v)| if hi { x[j] > v } else { x[j] < v }), "{it} 伝播子の節 {c:?} が {x:?} を切る {:?} {:?} {:?}", p.rows, p.row_lo, p.row_up);
                            }
                        }
                        let Some(j) = (0..n).find(|&j| x[j] < up[j]) else { break };
                        x[j] += 1.0;
                        x[..j].fill(0.0);
                    }
                }
                let mut x = vec![0.0; n];
                loop {
                    let (a, b) = (p.is_feasible(&x, 1e-9), q.as_ref().is_some_and(|q| q.is_feasible(&x, 1e-9)));
                    assert!(a == b, "{it} {what}: {x:?} 前 {a} 後 {b}\n{:?} {:?} {:?}\n{:?}", p.rows, p.row_lo, p.row_up, q.map(|q| (q.rows, q.row_lo, q.row_up, q.col_lo, q.col_up)));
                    let Some(j) = (0..n).find(|&j| x[j] < up[j]) else { break };
                    x[j] += 1.0;
                    x[..j].fill(0.0);
                }
            }
        }
        assert!(hit.iter().all(|&h| h > 200), "当たりが少ない: {hit:?}");
    }
}
