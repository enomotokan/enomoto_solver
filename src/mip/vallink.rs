//! `ENOMOTO_MIP_VALLINK` (既定は `eq` = 等式 2 組だけを縮約の後で、`=0` で切。記録は analysis/bound18_20261229): 「どの値を選んだか」を 1 本の和で
//! つないでいる等式・不等式を、値ごとの行に分ける。不等式 (`l`) と 3 組以上 (`d`) は試作で、既定では入らない。
//!
//! - 組 = 同時に高々 1 つだけ 1 になる 0-1 列の集まり (`Σx = 1`・`Σx ≤ 1` の行の中の列。1 本だけの列も組)。行の中の組 g の寄与
//!   `f_g = Σ a_j x_j` は選んだ列の係数 (選ばなければ 0) なので、`P_g(v) = [f_g = v]` は x の 1 次式になる:
//!   `v ≠ 0` なら `Σ_{a_j = v} x_j`、`v = 0` なら `1 − Σ_{a_j ≠ 0} x_j`。
//! - 等式 `f_g + f_h = b`: すべての v で `P_g(v) = P_h(b − v)` (相手にない値の列は 0)。中間列 I を挟む形 (`I = f_g + c` の等式が 2 本以上) も、
//!   I を消せば同じ。元の等式は `Σ v P_g(v)` をとれば値ごとの行から出るので消す。I の定義は 1 本だけ残す (残りの前処理が I ごと代入で消す)。
//!   両辺の P の和はどちらも 1 なので、値ごとの行も 1 本 (いちばん長いもの) は余る。
//! - 不等式 `f_g + f_h ≤ b`: `f_g ≥ t` なら `f_h ≤ b − t` なので `Σ_{v ≥ t} P_g(v) ≤ Σ_{w ≤ b − t} P_h(w)`。元の行はこれらから出るので消す。
//! - 3 組以上の等式: 鍵の組 g の値 v ごとに残りの組の値の分解を並べ、`Σ_{v: どの分解でも f_h = w} P_g(v) ≤ P_h(w) ≤ Σ_{v: ある分解で f_h = w} P_g(v)`
//!   を足す (元の行は残す)。
//! - どれも 0-1 の解での「事象の包含」だけから出るので、全部の実行可能解を残す (目的も最適性も使わない)。証明は README の 2.1 節。
//! - 値は誤差なしで一致するものだけを同じとみなす。一致しないのに行の許容の範囲で近い値の対があれば、その行には何もしない
//!   (許容の中で実行可能な点を切らないため)。
//!
//! 値の文字: 場所 `s` (前処理の始め)・`e` (縮約の後、[`super::pairrow`] の前)。形 `q` (等式 2 組)・`l` (不等式 2 組)・`d` (等式 3 組以上)。
//! `k` は元の行を消さない (比べ用)。`1` は `sq`。
use super::problem::MipProblem;
use crate::fixhash::HashMap;

pub(crate) fn has(c: char) -> bool {
    env_def!("ENOMOTO_MIP_VALLINK", "eq").is_some_and(|v| v.contains(c) || (v.contains('1') && (c == 's' || c == 'q')))
}

thread_local! {
    /// 前処理の呼び出しの深さ (`s` は最初の呼び出しだけ)
    static DEPTH: std::cell::Cell<u32> = const { std::cell::Cell::new(0) };
    /// `e` の後のかけ直しの中か (元の行を残す形では同じ行にまた当てはまるので、かけ直しを繰り返さない)
    static NESTED: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

pub(crate) fn in_nested() -> bool {
    NESTED.with(|c| c.get())
}

/// `f` (書き換えた後の前処理のかけ直し) の間は `e` を回さない
pub(crate) fn nested<R>(f: impl FnOnce() -> R) -> R {
    let old = NESTED.with(|c| c.replace(true));
    let r = f();
    NESTED.with(|c| c.set(old));
    r
}

/// 前処理の呼び出しの間の印。`true` なら最初の (入れ子でない) 呼び出し
pub(crate) struct Enter(pub bool);
impl Enter {
    pub(crate) fn new() -> Self {
        Enter(DEPTH.with(|d| d.replace(d.get() + 1)) == 0)
    }
}
impl Drop for Enter {
    fn drop(&mut self) {
        DEPTH.with(|d| d.set(d.get() - 1));
    }
}

/// 行の許容 (元の問題の実行可能性の判定と同じ 1e-6)
const ROW_TOL: f64 = super::problem::INT_ROUND_TOL;

/// `a − b` (誤差なしで表せなければ 2 つ目が `false`)
fn sub(a: f64, b: f64) -> (f64, bool) {
    let s = a - b;
    let bb = a - s;
    (s, (a - (s + bb)) + (bb - b) == 0.0)
}

/// `a / k` (割り切れて誤差がなければ `Some`)
fn div(a: f64, k: f64) -> Option<f64> {
    let q = a / k;
    (q.is_finite() && q.mul_add(k, -a) == 0.0).then_some(q)
}

fn small_int(v: f64) -> bool {
    v.fract() == 0.0 && v.abs() <= 1e12
}

/// 行の中の 1 つの組: 0 でない係数の値ごとの列 (値の昇順)。`zero` は寄与 0 がありうるか
struct Grp {
    zero: bool,
    vals: Vec<(f64, Vec<usize>)>,
}

/// x の 1 次式 (列と係数、定数)
type Lin = (Vec<(usize, f64)>, f64);

impl Grp {
    fn new(zero: bool, mut c: Vec<(usize, f64)>) -> Self {
        c.sort_by(|a, b| a.1.total_cmp(&b.1).then(a.0.cmp(&b.0)));
        let mut vals: Vec<(f64, Vec<usize>)> = Vec::new();
        for (j, v) in c {
            match vals.last_mut() {
                Some(l) if l.0 == v => l.1.push(j),
                _ => vals.push((v, vec![j])),
            }
        }
        Grp { zero, vals }
    }
    /// ありうる値 (0 を含む。昇順)
    fn values(&self) -> Vec<f64> {
        let mut v: Vec<f64> = self.vals.iter().map(|x| x.0).collect();
        if self.zero {
            v.push(0.0);
            v.sort_by(f64::total_cmp);
        }
        v
    }
    /// `Σ_{v ∈ S} P(v)` に `s` をかけて `out` に足す
    fn add(&self, s: f64, inset: impl Fn(f64) -> bool, out: &mut Lin) {
        let z = self.zero && inset(0.0);
        if z {
            out.1 += s;
        }
        for (v, cs) in &self.vals {
            if inset(*v) != z {
                out.0.extend(cs.iter().map(|&j| (j, if z { -s } else { s })));
            }
        }
    }
    fn cols_of(&self, v: f64) -> &[usize] {
        self.vals.iter().find(|x| x.0 == v).map_or(&[], |x| &x.1)
    }
}

/// 足す行・消す行・0 に固定する列
#[derive(Default)]
struct Plan {
    rows: Vec<(Vec<(usize, f64)>, f64, f64)>,
    del: Vec<usize>,
    fix: Vec<usize>,
    /// 元の行を残す (文字 `k`)。余る 1 本も落とさない
    keep: bool,
}

impl Plan {
    /// `lin (≤ か =) 0` を行にする
    fn push(&mut self, mut l: Lin, eq: bool) {
        l.0.sort_by_key(|x| x.0);
        self.rows.push((l.0, if eq { -l.1 } else { f64::NEG_INFINITY }, -l.1));
    }
    /// 等式 2 組。当てはめたら `true`
    fn eq2(&mut self, g: &Grp, h: &Grp, b: f64, tol: f64) -> bool {
        if g.vals.len() < 2 && h.vals.len() < 2 {
            return false; // 値が 1 種類ずつなら元の等式と同じ
        }
        let (vg, vh) = (g.values(), h.values());
        let mut used = vec![false; vh.len()];
        let mut pair = Vec::new();
        for &v in &vg {
            let (w, exact) = sub(b, v);
            // vh は昇順。許容の範囲にある値はちょうど一致するものだけでなければならない
            let a = vh.partition_point(|&x| x < w - tol);
            let z = vh.partition_point(|&x| x <= w + tol);
            match z - a {
                0 => pair.push(None),
                1 if exact && vh[a] == w && !used[a] => {
                    used[a] = true;
                    pair.push(Some(w));
                }
                _ => return false,
            }
        }
        let mut out: Vec<Lin> = Vec::new();
        let mut lone = |q: &Grp, v: f64, rows: &mut Vec<(Vec<(usize, f64)>, f64, f64)>, fix: &mut Vec<usize>| {
            if v != 0.0 {
                fix.extend_from_slice(q.cols_of(v));
            } else {
                // 寄与 0 はありえない: Σ_{a ≠ 0} x = 1
                let mut l: Vec<(usize, f64)> = q.vals.iter().flat_map(|x| x.1.iter().map(|&j| (j, 1.0))).collect();
                l.sort_by_key(|x| x.0);
                rows.push((l, 1.0, 1.0));
            }
        };
        for (&v, w) in vg.iter().zip(&pair) {
            match w {
                None => lone(g, v, &mut self.rows, &mut self.fix),
                Some(w) => {
                    let mut l: Lin = (Vec::new(), 0.0);
                    g.add(1.0, |x| x == v, &mut l);
                    h.add(-1.0, |x| x == *w, &mut l);
                    out.push(l);
                }
            }
        }
        for (&w, u) in vh.iter().zip(&used) {
            if !u {
                lone(h, w, &mut self.rows, &mut self.fix);
            }
        }
        // 1 本は残りから出る。いちばん長い行を落とす
        if let Some(k) = (0..out.len()).max_by_key(|&k| (out[k].0.len(), std::cmp::Reverse(k))) {
            if !self.keep {
                out.remove(k);
            }
        }
        for l in out {
            self.push(l, true);
        }
        true
    }
    /// 不等式 `f_g + f_h ≤ b` (値は整数)
    fn le2(&mut self, g: &Grp, h: &Grp, b: f64) -> bool {
        let (vg, vh) = (g.values(), h.values());
        if !vg.iter().chain(&vh).all(|&v| small_int(v)) || !b.is_finite() || b.abs() > 1e12 {
            return false;
        }
        let b = (b + ROW_TOL).floor();
        let mut out: Vec<Lin> = Vec::new();
        let mut last = usize::MAX;
        for &t in &vg {
            let k = vh.partition_point(|&w| w <= b - t);
            if k == vh.len() || k == last {
                continue;
            }
            last = k;
            let mut l: Lin = (Vec::new(), 0.0);
            g.add(1.0, |x| x >= t, &mut l);
            h.add(-1.0, |x| x <= b - t, &mut l);
            out.push(l);
        }
        let same = |x: &Grp| x.vals.len() == 1;
        if out.is_empty() || (out.len() == 1 && same(g) && same(h) && g.vals[0].0.abs() == h.vals[0].0.abs()) {
            return false; // 余る行か、元の行と同じ形
        }
        for l in out {
            self.push(l, false);
        }
        true
    }
    /// 等式の 3 組以上 (値は整数)。`budget` は並べてよい分解の数の残り
    fn dec(&mut self, gs: &[Grp], b: f64, budget: &mut usize) -> bool {
        let vs: Vec<Vec<f64>> = gs.iter().map(|g| g.values()).collect();
        if !vs.iter().flatten().all(|&v| small_int(v)) || !small_int(b) || vs.iter().all(|v| v.len() <= 1) {
            return false;
        }
        let mut any = false;
        for kg in 0..gs.len() {
            let o: Vec<usize> = (0..gs.len()).filter(|&r| r != kg).collect();
            let Some(pr) = o.iter().try_fold(1usize, |a, &r| a.checked_mul(vs[r].len())).filter(|&p| p <= *budget) else { continue };
            *budget -= pr;
            // 鍵の値の番号 → 右の組ごとの、分解に出る値の番号の集まり
            let mut seen: Vec<Vec<Vec<bool>>> = vs[kg].iter().map(|_| o.iter().map(|&r| vec![false; vs[r].len()]).collect()).collect();
            let mut ix = vec![0usize; o.len()];
            loop {
                let s: f64 = o.iter().zip(&ix).map(|(&r, &i)| vs[r][i]).sum();
                if let Some(k) = vs[kg].iter().position(|&v| v == b - s) {
                    for (z, &i) in ix.iter().enumerate() {
                        seen[k][z][i] = true;
                    }
                }
                let Some(z) = (0..o.len()).find(|&z| ix[z] + 1 < vs[o[z]].len()) else { break };
                ix[z] += 1;
                ix[..z].fill(0);
            }
            for (k, &v) in vs[kg].iter().enumerate() {
                if seen[k][0].iter().all(|&s| !s) {
                    if v != 0.0 {
                        self.fix.extend_from_slice(gs[kg].cols_of(v));
                    } else {
                        let mut l: Lin = (Vec::new(), 0.0);
                        gs[kg].add(1.0, |x| x == 0.0, &mut l);
                        self.push(l, true);
                    }
                    any = true;
                }
            }
            for (z, &r) in o.iter().enumerate() {
                for (i, &w) in vs[r].iter().enumerate() {
                    let at = |v: f64| &seen[vs[kg].iter().position(|&x| x == v).unwrap()][z];
                    let some = |v: f64| at(v)[i];
                    let all = |v: f64| at(v)[i] && at(v).iter().filter(|&&s| s).count() == 1;
                    let (ns, na) = (vs[kg].iter().filter(|&&v| some(v)).count(), vs[kg].iter().filter(|&&v| all(v)).count());
                    if na > 0 || ns == 0 {
                        let mut l: Lin = (Vec::new(), 0.0);
                        gs[kg].add(1.0, all, &mut l);
                        gs[r].add(-1.0, |x| x == w, &mut l);
                        self.push(l, na == ns);
                        any = true;
                    }
                    if ns > na && ns < vs[kg].len() {
                        let mut l: Lin = (Vec::new(), 0.0);
                        gs[r].add(1.0, |x| x == w, &mut l);
                        gs[kg].add(-1.0, some, &mut l);
                        self.push(l, false);
                        any = true;
                    }
                }
            }
        }
        any
    }
}

/// 見つけた数 (ログ用)
#[derive(Default)]
struct Count {
    eq: usize,
    le: usize,
    dec: usize,
    mid: usize,
}

/// 組に分けるための表
struct Gubs<'a> {
    p: &'a MipProblem,
    gub: Vec<(usize, bool)>,
    /// 列 → 入っている GUB の番号
    mem: Vec<Vec<u32>>,
}

impl<'a> Gubs<'a> {
    fn bin(p: &MipProblem, j: usize) -> bool {
        p.is_int[j] && p.col_lo[j] >= 0.0 && p.col_up[j] <= 1.0
    }
    fn new(p: &'a MipProblem) -> Self {
        let (mut gub, mut mem) = (Vec::new(), vec![Vec::new(); p.n]);
        for (i, r) in p.rows.iter().enumerate() {
            let Some(&(_, q)) = r.first() else { continue };
            let (lo, up) = if q > 0.0 { (p.row_lo[i], p.row_up[i]) } else { (p.row_up[i], p.row_lo[i]) };
            if r.len() < 2 || up != q || r.iter().any(|&(j, v)| v != q || !Self::bin(p, j)) {
                continue;
            }
            for &(j, _) in r {
                mem[j].push(gub.len() as u32);
            }
            gub.push((r.len(), lo == q));
        }
        Gubs { p, gub, mem }
    }
    /// 0-1 列の一次式を組に分ける (いちばん多くの列を持つ GUB から取る)。`mx` 組を越えたら `None`
    fn split(&self, d: &[(usize, f64)], mx: usize) -> Option<Vec<Grp>> {
        let mut rest: Vec<(usize, f64)> = d.to_vec();
        let mut cnt: HashMap<u32, usize> = HashMap::default();
        for &(j, _) in &rest {
            for &k in &self.mem[j] {
                *cnt.entry(k).or_default() += 1;
            }
        }
        let mut out = Vec::new();
        while !rest.is_empty() {
            let best = cnt.iter().filter(|x| *x.1 >= 2).max_by_key(|x| (*x.1, std::cmp::Reverse(*x.0))).map(|x| *x.0);
            let Some(k) = best else {
                if out.len() + rest.len() > mx {
                    return None;
                }
                out.extend(rest.drain(..).map(|c| Grp::new(true, vec![c])));
                break;
            };
            if out.len() >= mx {
                return None;
            }
            let (g, r): (Vec<_>, Vec<_>) = rest.into_iter().partition(|&(j, _)| self.mem[j].contains(&k));
            for &(j, _) in &g {
                for q in &self.mem[j] {
                    *cnt.get_mut(q).unwrap() -= 1;
                }
            }
            rest = r;
            let (len, eq) = self.gub[k as usize];
            out.push(Grp::new(!(eq && g.len() == len), g));
        }
        Some(out)
    }
    fn plan(&self, on: impl Fn(char) -> bool) -> (Plan, Count) {
        let p = self.p;
        let (mut pl, mut ct) = (Plan { keep: on('k'), ..Default::default() }, Count::default());
        // 3 組以上の分解を並べる数は、問題を 1 回読む手間まで
        let mut budget = p.nnz;
        // 列 I → I の定義 (行、I = Σ a x + c の (a, c)、行の許容を I の目盛りに直したもの)
        type Def = (usize, Vec<(usize, f64)>, f64, f64);
        let mut defs: std::collections::BTreeMap<usize, Vec<Def>> = Default::default();
        for (i, r) in p.rows.iter().enumerate() {
            let (lo, up) = (p.row_lo[i], p.row_up[i]);
            if r.len() < 2 {
                continue;
            }
            let mut nb = r.iter().filter(|x| !Self::bin(p, x.0));
            match (nb.next(), nb.next()) {
                (None, _) => {
                    let flat = r.iter().all(|x| x.1.abs() == r[0].1.abs());
                    if lo == up {
                        // 係数がどれも同じ行は、2 組なら元と同じ。符号が混ざる行は、1 つの組に両方の符号が入れば分かれる
                        // (x1 + x2 − x3 − x4 = 0 で {x1, x3}・{x2, x4} が組なら x1 = x4・x3 = x2)
                        if !on('d') && r.iter().all(|x| x.1 == r[0].1) {
                            continue;
                        }
                        let Some(gs) = self.split(r, if on('d') { 24 } else { 2 }) else { continue };
                        if gs.len() == 2 && on('q') {
                            if pl.eq2(&gs[0], &gs[1], up, 2.0 * ROW_TOL) {
                                ct.eq += 1;
                                pl.del.push(i);
                            }
                        } else if gs.len() > 2 && on('d') && pl.dec(&gs, up, &mut budget) {
                            ct.dec += 1;
                        }
                    } else if on('l') && !flat && (lo == f64::NEG_INFINITY || up == f64::INFINITY) {
                        let (neg, b) = if up.is_finite() { (r.clone(), up) } else { (r.iter().map(|&(j, v)| (j, -v)).collect(), -lo) };
                        let Some(gs) = self.split(&neg, 2) else { continue };
                        if gs.len() == 2 && pl.le2(&gs[0], &gs[1], b) {
                            ct.le += 1;
                            pl.del.push(i);
                        }
                    }
                }
                (Some(&(c, k)), None) if lo == up && r.len() > 2 && on('q') => {
                    let q: Option<Vec<(usize, f64)>> = r.iter().filter(|x| x.0 != c).map(|&(j, v)| div(-v, k).map(|q| (j, q))).collect();
                    if let (Some(q), Some(b)) = (q, div(up, k)) {
                        defs.entry(c).or_default().push((i, q, b, ROW_TOL / k.abs()));
                    }
                }
                _ => {}
            }
        }
        for (_, mut z) in defs {
            if z.len() < 2 {
                continue;
            }
            z.sort_by_key(|x| (x.1.len(), x.0));
            let (_, d0, k0, t0) = &z[0];
            let Some(g0) = self.split(d0, 1) else { continue };
            let in0: crate::fixhash::HashSet<usize> = d0.iter().map(|x| x.0).collect();
            let mut any = false;
            for (i, d1, k1, t1) in &z[1..] {
                // f1 + k1 = f0 + k0 → f1 − f0 = k0 − k1
                let (b, exact) = sub(*k0, *k1);
                if !exact || d1.iter().any(|x| in0.contains(&x.0)) {
                    continue;
                }
                let Some(g1) = self.split(d1, 1) else { continue };
                let neg = Grp::new(g0[0].zero, d0.iter().map(|&(j, v)| (j, -v)).collect());
                if pl.eq2(&g1[0], &neg, b, 2.0 * (t0 + t1)) {
                    ct.eq += 1;
                    any = true;
                    pl.del.push(*i);
                }
            }
            ct.mid += any as usize;
        }
        (pl, ct)
    }
}

/// 当てはまる行を書き換えた問題 (列は同じ)。なければ `None`
pub(crate) fn run(p: &MipProblem, verbose: bool, tag: &str) -> Option<MipProblem> {
    let t0 = std::time::Instant::now();
    crate::ticks::pre_add(crate::ticks::PX_COEF, p.nnz as u64);
    let (pl, ct) = Gubs::new(p).plan(has);
    let nz: usize = pl.rows.iter().map(|r| r.0.len()).sum();
    crate::ticks::pre_add(crate::ticks::PX_COEF, nz as u64);
    if pl.rows.is_empty() && pl.fix.is_empty() {
        if verbose {
            eprintln!("MIP: presolve: VALLINK {tag}: nothing found ({:.3}s)", t0.elapsed().as_secs_f64());
        }
        return None;
    }
    let mut dead = vec![false; p.m];
    let mut dz = 0usize;
    if !pl.keep {
        for &i in &pl.del {
            dead[i] = true;
            dz += p.rows[i].len();
        }
    }
    let nd = dead.iter().filter(|&&d| d).count();
    let mut up = p.col_up.clone();
    for &j in &pl.fix {
        up[j] = 0.0;
    }
    if verbose {
        eprintln!(
            "MIP: presolve: VALLINK {tag}: linked by value {} equations ({} through a middle column), {} inequalities, {} equations of 3+ groups; rows +{} -{nd}, nonzeros +{nz} -{dz} (of {}), {} columns fixed at 0 ({:.3}s)",
            ct.eq,
            ct.mid,
            ct.le,
            ct.dec,
            pl.rows.len(),
            p.nnz,
            pl.fix.len(),
            t0.elapsed().as_secs_f64()
        );
    }
    let (mut rows, mut lo, mut hi) = (Vec::with_capacity(p.m - nd + pl.rows.len()), Vec::new(), Vec::new());
    for i in (0..p.m).filter(|&i| !dead[i]) {
        rows.push(p.rows[i].clone());
        lo.push(p.row_lo[i]);
        hi.push(p.row_up[i]);
    }
    for (r, l, u) in pl.rows {
        rows.push(r);
        lo.push(l);
        hi.push(u);
    }
    let mut q = MipProblem::from_rows(p.col_lo.clone(), up, p.cost.clone(), p.offset, p.sense_sign, p.is_int.clone(), rows, lo, hi);
    q.conflict_edges.clone_from(&p.conflict_edges);
    q.implied_bounds.clone_from(&p.implied_bounds);
    q.col_tags.clone_from(&p.col_tags);
    q.lost_int = p.lost_int;
    Some(q)
}

#[cfg(test)]
mod tests {
    use super::*;

    const INF: f64 = f64::INFINITY;

    /// `nb` 本の 0-1 列の後ろに整数列を `ni` 本置いた問題
    fn prob(nb: usize, ni: usize, rows: Vec<(Vec<(usize, f64)>, f64, f64)>) -> MipProblem {
        let n = nb + ni;
        let (mut r, mut lo, mut up) = (Vec::new(), Vec::new(), Vec::new());
        for (a, l, u) in rows {
            r.push(a);
            lo.push(l);
            up.push(u);
        }
        let col = |a: f64, b: f64| (0..n).map(|j| if j < nb { a } else { b }).collect::<Vec<f64>>();
        MipProblem::from_rows(col(0.0, -99.0), col(1.0, 99.0), vec![0.0; n], 0.0, 1.0, vec![true; n], r, lo, up)
    }

    fn ones(r: std::ops::Range<usize>) -> Vec<(usize, f64)> {
        r.map(|j| (j, 1.0)).collect()
    }

    /// 0-1 の点 `x` が計画の行と固定を満たすか
    fn ok(pl: &Plan, x: &[f64]) -> bool {
        pl.fix.iter().all(|&j| x[j] == 0.0)
            && pl.rows.iter().all(|(r, l, u)| {
                let s: f64 = r.iter().map(|&(j, v)| v * x[j]).sum();
                *l <= s && s <= *u
            })
    }

    /// 全部の 0-1 の点で、組の行を満たす点については「値ごとの行を満たす = 元の行を満たす」か
    fn same_points(nb: usize, gub: &[(std::ops::Range<usize>, bool)], pl: &Plan, orig: impl Fn(&[f64]) -> bool) {
        for m in 0..1u32 << nb {
            let x: Vec<f64> = (0..nb).map(|j| f64::from(m >> j & 1)).collect();
            if gub.iter().any(|(r, eq)| {
                let s: f64 = x[r.clone()].iter().sum();
                s > 1.0 || (*eq && s < 1.0)
            }) {
                continue;
            }
            assert_eq!(ok(pl, &x), orig(&x), "{x:?}");
        }
    }

    #[test]
    fn vallink_middle_column() {
        // Σx = 1、Σy ≤ 1、I = x1 + 2 x2 + 3 x3、2 I = 2 y4 + 4 y5 + 8 y6 (y の側は選ばなければ 0)
        let p = prob(7, 1, vec![(ones(0..4), 1.0, 1.0), (ones(4..7), -INF, 1.0), (vec![(1, 1.0), (2, 2.0), (3, 3.0), (7, -1.0)], 0.0, 0.0), (vec![(4, 2.0), (5, 4.0), (6, 8.0), (7, -2.0)], 0.0, 0.0)]);
        let (mut pl, ct) = Gubs::new(&p).plan(|c| c == 'q');
        assert_eq!((ct.eq, ct.mid, pl.del.len()), (1, 1, 1));
        // 値 3 (x3) と 4 (y6) は相手がないので 0
        pl.fix.sort_unstable();
        assert_eq!(pl.fix, vec![3, 6]);
        same_points(7, &[(0..4, true), (4..7, false)], &pl, |x| x[1] + 2.0 * x[2] + 3.0 * x[3] == x[4] + 2.0 * x[5] + 4.0 * x[6]);
    }

    #[test]
    fn vallink_direct_and_inequality() {
        let g = || vec![(ones(0..3), 1.0, 1.0), (ones(3..6), -INF, 1.0)];
        let r = vec![(0, 1.0), (1, 2.0), (2, 4.0), (3, 1.0), (4, 2.0), (5, 3.0)];
        let f = |x: &[f64]| r.iter().map(|&(j, v)| v * x[j]).sum::<f64>();
        let mut rows = g();
        rows.push((r.clone(), 4.0, 4.0));
        let p = prob(6, 0, rows);
        let gs = Gubs::new(&p).split(&r, 2).unwrap();
        let mut pl = Plan::default();
        assert!(pl.eq2(&gs[0], &gs[1], 4.0, 2.0 * ROW_TOL));
        same_points(6, &[(0..3, true), (3..6, false)], &pl, |x| f(x) == 4.0);
        let mut pl = Plan::default();
        assert!(pl.le2(&gs[0], &gs[1], 4.0));
        same_points(6, &[(0..3, true), (3..6, false)], &pl, |x| f(x) <= 4.0);
    }

    #[test]
    fn vallink_flat_row_with_both_signs() {
        // {x0, x1}・{x2, x3} が組で x0 − x1 + x2 − x3 = 0: x0 = x3、x1 = x2 に分かれる
        let r = vec![(0, 1.0), (1, -1.0), (2, 1.0), (3, -1.0)];
        let p = prob(4, 0, vec![(ones(0..2), -INF, 1.0), (ones(2..4), -INF, 1.0), (r, 0.0, 0.0)]);
        let (pl, ct) = Gubs::new(&p).plan(|c| c == 'q');
        assert_eq!((ct.eq, pl.rows.len()), (1, 2));
        same_points(4, &[(0..2, false), (2..4, false)], &pl, |x| x[0] - x[1] + x[2] - x[3] == 0.0);
        // 組の中の符号がそろっていれば元と同じなので触らない
        let r = vec![(0, 1.0), (1, 1.0), (2, -1.0), (3, -1.0)];
        let p = prob(4, 0, vec![(ones(0..2), -INF, 1.0), (ones(2..4), -INF, 1.0), (r, 0.0, 0.0)]);
        assert_eq!(Gubs::new(&p).plan(|c| c == 'q').1.eq, 0);
    }

    #[test]
    fn vallink_three_groups_keep_all_solutions() {
        let r = vec![(0, 1.0), (1, 2.0), (2, 1.0), (3, 3.0), (4, 2.0)];
        let p = prob(5, 0, vec![(ones(0..2), 1.0, 1.0), (ones(2..4), -INF, 1.0)]);
        let gs = Gubs::new(&p).split(&r, 9).unwrap();
        assert_eq!(gs.len(), 3);
        let mut pl = Plan::default();
        assert!(pl.dec(&gs, 4.0, &mut 1000));
        for m in 0..32u32 {
            let x: Vec<f64> = (0..5).map(|j| f64::from(m >> j & 1)).collect();
            if x[0] + x[1] == 1.0 && x[2] + x[3] <= 1.0 && r.iter().map(|&(j, v)| v * x[j]).sum::<f64>() == 4.0 {
                assert!(ok(&pl, &x), "{x:?}");
            }
        }
    }

    #[test]
    fn vallink_only_exact_values() {
        // 0.1 + 0.2 と 0.3 は誤差で一致しない。許容の中で近い値なので、何もしない
        let p = prob(4, 0, vec![(ones(0..2), 1.0, 1.0), (ones(2..4), 1.0, 1.0)]);
        let q = Gubs::new(&p);
        let gs = q.split(&[(0, 0.1 + 0.2), (1, 1.0), (2, -0.3), (3, -1.0)], 2).unwrap();
        assert!(!Plan::default().eq2(&gs[0], &gs[1], 0.0, 2.0 * ROW_TOL));
        // 値が離れていれば、小数でも誤差なしで一致するものは対にする
        let gs = q.split(&[(0, 0.3), (1, 1.5), (2, -0.3), (3, -1.5)], 2).unwrap();
        assert!(Plan::default().eq2(&gs[0], &gs[1], 0.0, 2.0 * ROW_TOL));
        assert_eq!(div(1.0, 3.0), None);
        assert_eq!(div(6.0, 3.0), Some(2.0));
        assert!(!sub(1.0, 1e-20).1);
    }
}
