//! 診断 `ENOMOTO_MIP_ENUMREL=<文字>` (既定は切で、付けなければ道筋は変わらない。analysis/enumrel_20261229、HEAD5 の依頼 2026-12-29):
//! 前処理の行の列挙 ([`super::enumerate_rows`]) で、等式や固定にできずに捨てている関係を数える。どれも写しの定義域で数えるので、問題と探索は変えない。
//!
//! - `e` 前処理の列挙のたびに、同じ行を写しで列挙し直して、関係の数と列挙そのものの内訳 (矛盾・節の長さ・別の回し方の手間) を出す
//! - `w` `e` に加えて、9〜20 本の行へ広げた時の固定・同値・組を数える
//! - `W` 木に入る前の問題で、9〜20 本の行も同じように数える
//! - `r` 外側の最初の求解の木に入る前の問題で列挙し、関係を集める。`x` そこでプロセスを終える
//! - `t` 集めた関係で、木の途中のノードの定義域の写しを伝播し、追加の固定と矛盾を数える
//!
//! 関係の種類:
//! - A 行の列の文字 l が真の解の全部で共通に締まる、行の外の列の境界 (l ⇒ x_k ≤ v)
//! - B 解の集合のアフィン包から出る 3 列以上の等式 (行の中だけの `Bi` と、行の外の列を行の列の一次式で書く `Bo`)
//! - C どの解にも現れない、3 個以上の文字の極小の組
//! - P 同じく 2 個の文字の組のうち、普通の伝播で出ないもの。D は問題の衝突の組 (`conflict_edges`) の全部
use super::domain::{self, ConflictSrc, Domain};
use super::problem::MipProblem;
use crate::fixhash::{HashMap, HashSet, U64Map};
use std::time::Instant;

pub(crate) fn has(c: char) -> bool {
    env_str!("ENOMOTO_MIP_ENUMREL").is_some_and(|v| v != "0" && v != "off" && v.contains(c))
}

/// 1 か所の数え上げに使う時間の上限 (秒)。診断だけの値
fn secs_cap() -> f64 {
    tunable!("ENOMOTO_T_MIP_ENUMREL_SECS", 60.0, f64)
}

thread_local! {
    /// 対称性の行を足す前の行の数 (前処理が置く。その後の行が対称性の行)
    pub(crate) static SYM_FROM: std::cell::Cell<usize> = const { std::cell::Cell::new(usize::MAX) };
    static TREE: std::cell::RefCell<Option<Tree>> = const { std::cell::RefCell::new(None) };
}

/// 手間の数を控え、戻るときに元に戻す (診断の仕事を時計に入れない)
struct Quiet([u64; 4], [u64; crate::ticks::NK]);
impl Quiet {
    fn new() -> Self {
        Quiet(domain::work_counters(), crate::ticks::raw_parts())
    }
}
impl Drop for Quiet {
    fn drop(&mut self) {
        domain::set_work_counters(self.0);
        crate::ticks::raw_restore(self.1);
    }
}

/// 伝播の手間 (列挙の上限 [`super::lcg::ProbeCap`] と同じ重み)
fn work(w: &[f64; 3]) -> f64 {
    let c = domain::work_counters();
    w[0] * c[2] as f64 + w[1] * c[0] as f64 + w[2] * c[1] as f64
}

/// 文字 (`2j` は x_j = 1、`2j + 1` は x_j = 0) を真にする
fn set_lit(p: &MipProblem, d: &mut Domain, l: u32) {
    let j = (l / 2) as usize;
    if l % 2 == 0 {
        d.tighten_lower(p, j, 1.0);
    } else {
        d.tighten_upper(p, j, 0.0);
    }
}
fn is_true(d: &Domain, l: u32) -> bool {
    let j = (l / 2) as usize;
    if l % 2 == 0 { d.lo[j] >= 0.5 } else { d.up[j] <= 0.5 }
}
fn better(upper: bool, v: f64, old: f64) -> bool {
    if upper { v < old - 1e-6 * (1.0 + v.abs()) } else { v > old + 1e-6 * (1.0 + v.abs()) }
}

/// 列挙の 1 つの葉: 行の列の値 (ビット) と、行の始めからの境界の変化
struct Leaf {
    mask: u32,
    ch: U64Map<f64>,
}
fn changes(d: &Domain, pos: usize) -> U64Map<f64> {
    let mut m: U64Map<f64> = U64Map::default();
    for (k, up, v) in d.changes_since(pos) {
        let e = m.entry(2 * k as u64 + up as u64).or_insert(v);
        *e = if up { e.min(v) } else { e.max(v) };
    }
    m
}

/// 学んだ節 (同時に全部は真にならない文字の組)
#[derive(Default)]
struct Clauses {
    cl: Vec<Vec<u32>>,
    by_col: HashMap<u32, Vec<u32>>,
    seen: HashSet<Vec<u32>>,
}
impl Clauses {
    fn add(&mut self, mut c: Vec<u32>) {
        c.sort_unstable();
        if c.is_empty() || !self.seen.insert(c.clone()) {
            return;
        }
        for &l in &c {
            self.by_col.entry(l / 2).or_default().push(self.cl.len() as u32);
        }
        self.cl.push(c);
    }
}

#[derive(Default, Clone, Copy)]
struct Cnt {
    props: u64,
    confl: u64,
    leaves: u64,
    work: f64,
    confl_work: f64,
}
impl std::ops::AddAssign for Cnt {
    fn add_assign(&mut self, o: Cnt) {
        self.props += o.props;
        self.confl += o.confl;
        self.leaves += o.leaves;
        self.work += o.work;
        self.confl_work += o.confl_work;
    }
}

/// 列挙の 1 回し (今の `rec` と同じ順の深さ優先。枝の順・節の伝播・衝突の説明を選べる)
struct Walk<'a> {
    p: &'a MipProblem,
    /// 枝の順 (列)
    ord: &'a [usize],
    /// 葉の値のビットの位置 (列の番号の順)
    vars: &'a [usize],
    w: [f64; 3],
    pos0: usize,
    keep: bool,
    leaves: Vec<Leaf>,
    c: Cnt,
    /// 決定の記録の位置と文字
    dec: Vec<(usize, u32)>,
    /// 節で決まった変更の記録の位置 → 節の番号
    by_clause: HashMap<usize, u32>,
    clauses: Option<&'a mut Clauses>,
    /// 衝突の (決定の数, 説明の文字)
    confl: Option<Vec<(Vec<u32>, Option<Vec<u32>>)>>,
    adj: Option<std::sync::Arc<super::listmap::ListMap>>,
    stop: u64,
}

impl Walk<'_> {
    /// 伝播。節があれば、変わった列に触れる節も変化がなくなるまで当てる。矛盾した節を返す
    fn prop(&mut self, d: &mut Domain) -> Result<(), Option<u32>> {
        self.c.props += 1;
        let mut from = self.dec.last().map_or(self.pos0, |x| x.0);
        loop {
            if !d.propagate(self.p) {
                return Err(None);
            }
            let Some(cs) = self.clauses.as_deref() else { return Ok(()) };
            let end = d.stack_len();
            if from == end {
                return Ok(());
            }
            let cols: Vec<usize> = d.changed_since(from).collect();
            from = end;
            for j in cols {
                for &i in cs.by_col.get(&(j as u32)).into_iter().flatten() {
                    let c = &cs.cl[i as usize];
                    let mut open = None;
                    let mut n = 0;
                    for &l in c {
                        if !is_true(d, l) {
                            n += 1;
                            open = Some(l);
                        }
                    }
                    if n == 0 {
                        return Err(Some(i));
                    }
                    if n == 1 && !is_true(d, open.unwrap() ^ 1) {
                        self.by_clause.insert(d.stack_len(), i);
                        set_lit(self.p, d, open.unwrap() ^ 1);
                    }
                }
            }
        }
    }

    /// 今の矛盾を決定の文字だけに戻す。引けない理由があれば `None`
    fn explain(&self, d: &Domain, cl: Option<u32>) -> Option<Vec<u32>> {
        let end = d.stack_len();
        let mut hist: U64Map<Vec<usize>> = U64Map::default();
        for k in self.pos0..end {
            let (j, up, _, _) = d.trail_entry(k);
            hist.entry(2 * j as u64 + up as u64).or_default().push(k);
        }
        let before = |j: usize, up: bool, b: usize| -> Option<usize> {
            let v = hist.get(&(2 * j as u64 + up as u64))?;
            let i = v.partition_point(|&k| k < b);
            (i > 0).then(|| v[i - 1])
        };
        let mut set = std::collections::BTreeSet::new();
        let row = |i: usize, min_side: bool, b: usize, skip: usize, set: &mut std::collections::BTreeSet<usize>| {
            for &(j, a) in &self.p.rows[i] {
                if j != skip {
                    set.extend(before(j, if min_side { a < 0.0 } else { a > 0.0 }, b));
                }
            }
        };
        let lits = |c: &[u32], b: usize, skip: usize, set: &mut std::collections::BTreeSet<usize>| {
            for &l in c {
                if (l / 2) as usize != skip {
                    set.extend(before((l / 2) as usize, l % 2 == 1, b));
                }
            }
        };
        match (cl, d.conflict) {
            (Some(i), _) => lits(&self.clauses.as_deref()?.cl[i as usize], end, usize::MAX, &mut set),
            (None, Some(ConflictSrc::Row(i, m))) => row(i, m, end, usize::MAX, &mut set),
            (None, Some(ConflictSrc::Col(j))) => {
                set.extend(before(j, false, end));
                set.extend(before(j, true, end));
            }
            _ => return None,
        }
        let mut out = Vec::new();
        while let Some(k) = set.pop_last() {
            if let Some(&(_, l)) = self.dec.iter().find(|x| x.0 == k) {
                out.push(l);
                continue;
            }
            let (j, up, _, r) = d.trail_entry(k);
            if let Some(&i) = self.by_clause.get(&k) {
                lits(&self.clauses.as_deref()?.cl[i as usize], k, j, &mut set);
            } else if r >= 0 {
                let a = self.p.rows[r as usize].iter().find(|t| t.0 == j)?.1;
                row(r as usize, (a > 0.0) == up, k, j, &mut set);
            } else if r == domain::IMPL_REASON {
                // 締めた側で偽になった文字と同時に真にならない文字のうち、前に真になったもの (行の始めから真なら説明はいらない)
                let bad = 2 * j as u32 + u32::from(!up);
                let mut best: Option<Option<usize>> = None;
                for &m in self.adj.as_ref()?.get(bad as usize) {
                    let (mj, mu) = ((m / 2) as usize, m % 2 == 1);
                    let t = before(mj, mu, k);
                    let holds = t.is_some() || (is_true(d, m) && before(mj, mu, end).is_none());
                    if holds && best.is_none_or(|b| t < b) {
                        best = Some(t);
                    }
                }
                set.extend(best?);
            } else {
                return None;
            }
        }
        out.sort_unstable();
        Some(out)
    }

    /// 下に解がなく、理由が引けたら、その理由 (決定の文字) を返す (節の腕だけ。ほかの腕では使わない)
    fn rec(&mut self, d: &mut Domain, idx: usize) -> Option<Vec<u32>> {
        if self.c.props >= self.stop {
            return None;
        }
        let Some(i) = (idx..self.ord.len()).find(|&i| d.lo[self.ord[i]] != d.up[self.ord[i]]) else {
            self.c.leaves += 1;
            if self.keep {
                let mask = self.vars.iter().enumerate().fold(0u32, |m, (t, &j)| m | (u32::from(d.lo[j] >= 0.5) << t));
                self.leaves.push(Leaf { mask, ch: changes(d, self.pos0) });
            }
            return None;
        };
        let j = self.ord[i] as u32;
        let mut why: [Option<Vec<u32>>; 2] = [None, None];
        for (q, l) in [2 * j + 1, 2 * j].into_iter().enumerate() {
            let pos = d.stack_len();
            self.dec.push((pos, l));
            let w0 = work(&self.w);
            set_lit(self.p, d, l);
            let r = self.prop(d);
            let dw = work(&self.w) - w0;
            self.c.work += dw;
            match r {
                Ok(()) => why[q] = self.rec(d, i + 1),
                Err(cl) => {
                    self.c.confl += 1;
                    self.c.confl_work += dw;
                    if self.confl.is_some() || self.clauses.is_some() {
                        why[q] = self.explain(d, cl);
                        if let Some(v) = &mut self.confl {
                            v.push((self.dec.iter().map(|x| x.1).collect(), why[q].clone()));
                        }
                    }
                }
            }
            self.dec.pop();
            d.backtrack_to(self.p, pos);
            self.by_clause.retain(|&k, _| k < pos);
            if let Some(cs) = self.clauses.as_deref_mut() {
                if let Some(e) = &why[q] {
                    cs.add(e.clone());
                    if !e.contains(&l) {
                        // この枝によらない矛盾: もう片方も解がない
                        return why[q].take();
                    }
                }
            }
        }
        let [Some(a), Some(b)] = why else { return None };
        let mut e: Vec<u32> = a.into_iter().chain(b).filter(|x| x / 2 != j).collect();
        e.sort_unstable();
        e.dedup();
        if let Some(cs) = self.clauses.as_deref_mut() {
            cs.add(e.clone());
        }
        Some(e)
    }
}

fn walk<'a>(p: &'a MipProblem, ord: &'a [usize], vars: &'a [usize], w: [f64; 3], d: &Domain) -> Walk<'a> {
    Walk { p, ord, vars, w, pos0: d.stack_len(), keep: false, leaves: Vec::new(), c: Cnt::default(), dec: Vec::new(), by_clause: HashMap::default(), clauses: None, confl: None, adj: None, stop: u64::MAX }
}

/// 解の全部で共通の境界のうち、今より締まるもの
fn common(d: &Domain, lv: &[Leaf]) -> Vec<(usize, bool, f64)> {
    let Some(f) = lv.first() else { return Vec::new() };
    let mut out: Vec<(usize, bool, f64)> = Vec::new();
    for (&key, &v) in &f.ch {
        let (k, up) = ((key >> 1) as usize, key & 1 == 1);
        let mut v = v;
        if lv[1..].iter().all(|l| l.ch.get(&key).map(|&c| v = if up { v.max(c) } else { v.min(c) }).is_some()) && ((up && v < d.up[k] - 1e-9 * (1.0 + v.abs())) || (!up && v > d.lo[k] + 1e-9 * (1.0 + v.abs()))) {
            out.push((k, up, v));
        }
    }
    out.sort_unstable_by_key(|x| (x.0, x.1));
    out
}

const M61: u64 = (1 << 61) - 1;
fn mul(a: u64, b: u64) -> u64 {
    (a as u128 * b as u128 % M61 as u128) as u64
}
fn inv(a: u64) -> u64 {
    let (mut r, mut b, mut e) = (1u64, a, M61 - 2);
    while e > 0 {
        if e & 1 == 1 {
            r = mul(r, b);
        }
        b = mul(b, b);
        e >>= 1;
    }
    r
}
/// 係数を整数倍して整数にし、2^61 − 1 を法とした値にする。整数にならなければ `None`
fn to_field(r: &[(usize, f64)]) -> Option<Vec<(u32, u64)>> {
    let m = r.iter().map(|x| x.1.abs()).fold(f64::INFINITY, f64::min);
    let ok = |s: f64| r.iter().all(|x| (x.1 * s - (x.1 * s).round()).abs() <= 1e-9 * (1.0 + (x.1 * s).abs()).min(1e3) && (x.1 * s).abs() < 1e15);
    let s = [1.0, 1.0 / m].into_iter().chain((2..=60).map(|k| k as f64)).chain((2..=60).map(|k| k as f64 / m)).chain((2..=9).map(|k| 10f64.powi(k))).find(|&s| ok(s))?;
    let mut v: Vec<(u32, u64)> = r
        .iter()
        .map(|&(j, a)| {
            let q = (a * s).round() as i64;
            (j as u32, if q >= 0 { q as u64 % M61 } else { M61 - (q.unsigned_abs() % M61) })
        })
        .filter(|x| x.1 != 0 && x.1 != M61)
        .collect();
    v.sort_unstable();
    Some(v)
}

/// 行の集まりの張る空間 (法 2^61 − 1 の消去)
#[derive(Default)]
struct Span {
    /// 列 → (消去の番号, 行。軸の係数は 1)
    piv: HashMap<u32, usize>,
    rows: Vec<(u32, Vec<(u32, u64)>)>,
    work: u64,
    /// 手間の上限で行を入れ切れなかった・整数にできない行があった
    partial: bool,
}
impl Span {
    /// 軸の列を消した残り
    fn reduce(&mut self, v: &[(u32, u64)]) -> Vec<(u32, u64)> {
        let mut m: std::collections::BTreeMap<u32, u64> = v.iter().copied().collect();
        // 後の軸の行は前の軸の列を含まないので、消去の番号の順に消せば戻らない
        let mut q: std::collections::BTreeSet<usize> = m.keys().filter_map(|c| self.piv.get(c).copied()).collect();
        while let Some(i) = q.pop_first() {
            let (c, r) = &self.rows[i];
            let Some(&a) = m.get(c) else { continue };
            self.work += r.len() as u64;
            for &(j, b) in r {
                let t = mul(a, b);
                let e = m.entry(j).or_insert(0);
                *e = (*e + M61 - t) % M61;
                if *e == 0 {
                    m.remove(&j);
                } else if let Some(&k) = self.piv.get(&j) {
                    q.insert(k);
                }
            }
        }
        m.into_iter().collect()
    }
    /// 独立なら入れて真
    fn insert(&mut self, v: &[(u32, u64)], weight: impl Fn(u32) -> usize) -> bool {
        let r = self.reduce(v);
        let Some(&(c, a)) = r.iter().min_by_key(|x| (weight(x.0), x.0)) else { return false };
        let ia = inv(a);
        self.piv.insert(c, self.rows.len());
        self.rows.push((c, r.into_iter().map(|(j, b)| (j, mul(b, ia))).collect()));
        true
    }
    fn of_equalities(p: &MipProblem, d: &Domain) -> Span {
        let mut s = Span::default();
        let mut eq: Vec<Vec<(usize, f64)>> = (0..p.m).filter(|&i| p.row_lo[i] == p.row_up[i]).map(|i| p.rows[i].iter().copied().filter(|&(j, a)| a != 0.0 && d.lo[j] < d.up[j]).collect()).filter(|r: &Vec<_>| !r.is_empty()).collect();
        eq.sort_by_key(|r| r.len());
        for r in eq {
            if s.work > 200_000_000 {
                s.partial = true;
                break;
            }
            match to_field(&r) {
                Some(v) => {
                    s.insert(&v, |c| p.cols[c as usize].len());
                }
                None => s.partial = true,
            }
        }
        s
    }
}
/// 残りの行の小さい集まりの階数の増え
#[derive(Default)]
struct Local(Span);
impl Local {
    fn add(&mut self, v: &[(u32, u64)]) -> bool {
        self.0.insert(v, |_| 0)
    }
}

/// 種類 (`Rel` の札)
pub(crate) const A: u8 = 0;
pub(crate) const BI: u8 = 1;
pub(crate) const BO: u8 = 2;
pub(crate) const C: u8 = 3;
pub(crate) const P: u8 = 4;
pub(crate) const D: u8 = 5;
/// A のうち、文字と境界の否定を両方真にして伝播しても矛盾しないもの (残りは、外の列を試すプロービングでも出る)
pub(crate) const AS: u8 = 6;
const NKIND: usize = 7;

pub(crate) enum Rel {
    /// 文字 ⇒ 境界 (列, 上限か, 値)
    Imp(u32, u32, bool, f64),
    /// 同時に全部は真にならない文字
    Nog(Vec<u32>),
    /// 一次式 = 右辺
    Eq(Vec<(u32, f64)>, f64),
}

/// 1 か所 (前処理の 1 回・木の前) の数え
#[derive(Default)]
struct Stat {
    rows: u64,
    enumc: Cnt,
    enum_secs: f64,
    tight: u64,
    equiv: u64,
    /// A: 整数列の (候補・新しい・新しくて固定・新しい 2 列の組を足しても新しい)、連続列の (候補・新しい・幅の 30% 以上)、出た行の数
    /// 最後は、整数列の新しいもののうち [`AS`]
    a: [u64; 8],
    a_rows: u64,
    /// B: 行の中 (3 列以上の等式の数・新しい・判定できない)、行の外 (2 列以上の一次式・新しい・1 列の式・新しい・判定できない)
    bi: [u64; 3],
    bo: [u64; 5],
    bi_rows: u64,
    bo_cols: HashSet<u32>,
    /// C: 極小の組・行 1 本で分かる・伝播で分かる・新しい
    c: [u64; 4],
    c_rows: u64,
    /// 組: 全部・行 1 本で分かる・片方を真にすれば出る・両方を真にすれば矛盾・新しい・片向きしか出ない・含意の表にもうある
    pr: [u64; 7],
    p_rows: u64,
    /// 取り出しの伝播の数 (A の文字ごと・C と組の確かめ) と手間、秒 (A・B・C)
    xprops: [u64; 2],
    xwork: [f64; 2],
    xsecs: [f64; 3],
    pair_ops: u64,
    /// 今の `edges` の作りと同じ仕事の秒
    pair_secs: f64,
}

/// 1 行の関係を数え、新しいものを `out` に足す。`d` は行の共通の締めを当てた後の点
fn relations(p: &MipProblem, d: &mut Domain, row: usize, vars: &[usize], lv: &[Leaf], span: &mut Span, w: &[f64; 3], st: &mut Stat, out: &mut Vec<(u8, Rel)>) {
    let pos = d.stack_len();
    let fv: Vec<(usize, usize)> = vars.iter().enumerate().filter(|&(_, &j)| d.lo[j] < d.up[j]).map(|(t, &j)| (t, j)).collect();
    let nv = fv.len();
    // 残った列だけのビットに直した解
    let mut masks: Vec<u32> = lv.iter().map(|l| fv.iter().enumerate().fold(0u32, |m, (s, &(t, _))| m | (((l.mask >> t) & 1) << s))).collect();
    masks.sort_unstable();
    masks.dedup();
    let lit = |s: usize, v: u32| 2 * fv[s].1 as u32 + 1 - v;
    // 今の作りと同じ組の数え (秒を測る)
    let t0 = Instant::now();
    let mut ed: Vec<(usize, u32, usize, u32)> = Vec::new();
    for a in 0..nv {
        for b in a + 1..nv {
            for (va, vb) in [(1, 1), (1, 0), (0, 1), (0, 0)] {
                st.pair_ops += lv.len() as u64;
                if !lv.iter().any(|l| (l.mask >> fv[a].0) & 1 == va && (l.mask >> fv[b].0) & 1 == vb) {
                    ed.push((a, va, b, vb));
                }
            }
        }
    }
    st.pair_secs += t0.elapsed().as_secs_f64();
    // 文字ごとに、真にして普通の伝播をした結果
    let t0 = Instant::now();
    let w0 = work(w);
    let mut clo: Vec<U64Map<f64>> = Vec::with_capacity(2 * nv);
    for s in 0..nv {
        for v in [0, 1] {
            set_lit(p, d, lit(s, v));
            st.xprops[0] += 1;
            let ok = d.propagate(p);
            clo.push(if ok { changes(d, pos) } else { U64Map::default() });
            d.backtrack_to(p, pos);
        }
    }
    st.xwork[0] += work(w) - w0;
    let derives = |clo: &[U64Map<f64>], s: usize, v: u32, t: usize, x: u32| {
        // (s = v) ⇒ (t = x)
        let k = fv[t].1 as u64;
        clo[2 * s + v as usize].get(&(2 * k + u64::from(x == 0))).is_some_and(|&b| if x == 0 { b <= 0.5 } else { b >= 0.5 })
    };
    // 行 1 本の活動量だけで、文字を全部真にできないと分かるか
    let row_only = |d: &Domain, ls: &[(usize, u32)]| {
        let (mut mn, mut mx) = (0.0, 0.0);
        for &(j, a) in &p.rows[row] {
            let (l, u) = match ls.iter().find(|x| fv[x.0].1 == j) {
                Some(&(_, v)) => (v as f64, v as f64),
                None => (d.lo[j], d.up[j]),
            };
            mn += if a > 0.0 { a * l } else { a * u };
            mx += if a > 0.0 { a * u } else { a * l };
        }
        mn > p.row_up[row] + 1e-6 * (1.0 + mn.abs()) || mx < p.row_lo[row] - 1e-6 * (1.0 + mx.abs())
    };
    let mut both = |d: &mut Domain, st: &mut Stat, ls: &[(usize, u32)]| {
        let w0 = work(w);
        for &(s, v) in ls {
            set_lit(p, d, lit(s, v));
        }
        st.xprops[1] += 1;
        let bad = d.infeasible || !d.propagate(p);
        d.backtrack_to(p, pos);
        st.xwork[1] += work(w) - w0;
        bad
    };
    // 組
    let adj = d.implications_snapshot();
    let mut newp: Vec<(usize, u32, usize, u32)> = Vec::new();
    for &(a, va, b, vb) in &ed {
        st.pr[0] += 1;
        if adj.as_ref().is_some_and(|m| m.get(lit(a, va) as usize).contains(&lit(b, vb))) {
            st.pr[6] += 1;
        }
        let (x, y) = (derives(&clo, a, va, b, 1 - vb), derives(&clo, b, vb, a, 1 - va));
        if row_only(d, &[(a, va), (b, vb)]) {
            st.pr[1] += 1;
        } else if x || y {
            st.pr[2] += 1;
            if x != y {
                st.pr[5] += 1;
                out.push((P, Rel::Nog(vec![lit(a, va), lit(b, vb)])));
            }
        } else {
            st.pr[if both(d, st, &[(a, va), (b, vb)]) { 3 } else { 4 }] += 1;
            newp.push((a, va, b, vb));
            out.push((P, Rel::Nog(vec![lit(a, va), lit(b, vb)])));
        }
    }
    st.p_rows += u64::from(!newp.is_empty());
    // A
    let mut any = false;
    for s in 0..nv {
        for v in [0u32, 1] {
            let sub: Vec<&Leaf> = lv.iter().filter(|l| (l.mask >> fv[s].0) & 1 == v).collect();
            let Some(f) = sub.first() else { continue };
            let mut cand: Vec<(usize, bool, f64)> = Vec::new();
            for (&key, &v0) in &f.ch {
                let (k, up) = ((key >> 1) as usize, key & 1 == 1);
                if vars.contains(&k) || d.lo[k] == d.up[k] {
                    continue;
                }
                let mut b = v0;
                if sub[1..].iter().all(|l| l.ch.get(&key).map(|&c| b = if up { b.max(c) } else { b.min(c) }).is_some()) && better(up, b, if up { d.up[k] } else { d.lo[k] }) {
                    cand.push((k, up, b));
                }
            }
            cand.sort_unstable_by_key(|x| (x.0, x.1));
            let cl = &clo[2 * s + v as usize];
            let ci: Vec<(usize, bool, f64)> = cand.iter().copied().filter(|&(k, up, b)| better(up, b, cl.get(&(2 * k as u64 + up as u64)).copied().unwrap_or(if up { d.up[k] } else { d.lo[k] }))).collect();
            // この行の新しい 2 列の組も足して伝播した結果 (A が組だけで出るかを見る)
            let more: Vec<(usize, u32)> = newp.iter().filter_map(|&(a, va, b, vb)| if (a, va) == (s, v) { Some((b, 1 - vb)) } else if (b, vb) == (s, v) { Some((a, 1 - va)) } else { None }).collect();
            let cl2 = (!ci.is_empty() && !more.is_empty()).then(|| {
                set_lit(p, d, lit(s, v));
                for &(t, x) in &more {
                    set_lit(p, d, lit(t, x));
                }
                let _ = !d.infeasible && d.propagate(p);
                let m = changes(d, pos);
                d.backtrack_to(p, pos);
                m
            });
            for &(k, _, _) in &cand {
                st.a[if p.is_int[k] { 0 } else { 4 }] += 1;
            }
            for &(k, up, b) in &ci {
                let old = if up { d.up[k] } else { d.lo[k] };
                if p.is_int[k] {
                    st.a[1] += 1;
                    any = true;
                    st.a[2] += u64::from(if up { b <= d.lo[k] } else { b >= d.up[k] });
                    st.a[3] += u64::from(cl2.as_ref().is_none_or(|m| better(up, b, m.get(&(2 * k as u64 + up as u64)).copied().unwrap_or(old))));
                } else {
                    st.a[5] += 1;
                    let base = cl.get(&(2 * k as u64 + up as u64)).copied().unwrap_or(old);
                    st.a[6] += u64::from(!((base - b).abs() < 0.3 * (d.up[k] - d.lo[k])));
                }
                let mut kind = A;
                if p.is_int[k] {
                    set_lit(p, d, lit(s, v));
                    if up { d.tighten_lower(p, k, b + 1.0) } else { d.tighten_upper(p, k, b - 1.0) };
                    if !d.infeasible && d.propagate(p) {
                        st.a[7] += 1;
                        kind = AS;
                    }
                    d.backtrack_to(p, pos);
                }
                out.push((kind, Rel::Imp(lit(s, v), k as u32, up, b)));
            }
        }
    }
    st.a_rows += u64::from(any);
    st.xsecs[0] += t0.elapsed().as_secs_f64();
    // C: 3 個以上の極小の組 (3 進の番号の表で、部分の組がもう外れているかを見る)
    let t0 = Instant::now();
    if nv >= 3 && nv <= 8 {
        let p3: Vec<usize> = (0..nv).map(|s| 3usize.pow(s as u32)).collect();
        let mut ex = vec![false; 3usize.pow(nv as u32)];
        let code = |care: u32, val: u32| (0..nv).map(|s| if (care >> s) & 1 == 0 { 0 } else { p3[s] * (1 + ((val >> s) & 1) as usize) }).sum::<usize>();
        let mut cares: Vec<u32> = (1..1u32 << nv).collect();
        cares.sort_by_key(|c| c.count_ones());
        let mut any = false;
        for care in cares {
            let mut val = care;
            loop {
                let sub = (0..nv).filter(|&s| (care >> s) & 1 == 1 && care.count_ones() > 1).any(|s| ex[code(care & !(1 << s), val & !(1 << s))]);
                if sub {
                    ex[code(care, val)] = true;
                } else if !masks.iter().any(|m| m & care == val) {
                    ex[code(care, val)] = true;
                    if care.count_ones() >= 3 {
                        st.c[0] += 1;
                        let ls: Vec<(usize, u32)> = (0..nv).filter(|&s| (care >> s) & 1 == 1).map(|s| (s, (val >> s) & 1)).collect();
                        if row_only(d, &ls) {
                            st.c[1] += 1;
                        } else if both(d, st, &ls) {
                            st.c[2] += 1;
                        } else {
                            st.c[3] += 1;
                            any = true;
                            out.push((C, Rel::Nog(ls.iter().map(|&(s, v)| lit(s, v)).collect())));
                        }
                    }
                }
                if val == 0 {
                    break;
                }
                val = (val - 1) & care;
            }
        }
        st.c_rows += u64::from(any);
    }
    st.xsecs[2] += t0.elapsed().as_secs_f64();
    // B: 行は解、列は (定数 1, 行の列)
    let t0 = Instant::now();
    if nv >= 2 && !masks.is_empty() {
        let mut m: Vec<Vec<f64>> = masks.iter().map(|&x| std::iter::once(1.0).chain((0..nv).map(|s| ((x >> s) & 1) as f64)).collect()).collect();
        let pv = rref(&mut m, nv + 1);
        // アフィン包の等式: 軸でない列 f ごとに x_f = Σ R[p][f] x_p
        let mut eqs: Vec<(Vec<(usize, f64)>, f64)> = Vec::new();
        for f in (1..=nv).filter(|f| !pv.contains(f)) {
            let mut r = vec![(fv[f - 1].1, 1.0)];
            let mut rhs = 0.0;
            for (i, &c) in pv.iter().enumerate() {
                if c == 0 {
                    rhs = m[i][f];
                } else if m[i][f].abs() > 1e-9 {
                    r.push((fv[c - 1].1, -m[i][f]));
                }
            }
            eqs.push((r, rhs));
        }
        let mut loc = Local::default();
        // 2 列の等式の空間 = 同じか逆の列のまとまり。軸の選び方によらないように、まとまりの代表との差を先に入れる
        let col = |s: usize| masks.iter().map(|&x| (x >> s) & 1).collect::<Vec<u32>>();
        let cols: Vec<Vec<u32>> = (0..nv).map(col).collect();
        let mut n2 = 0;
        for t in 1..nv {
            if let Some((s, sg)) = (0..t).find_map(|s| if cols[s] == cols[t] { Some((s, -1.0)) } else if cols[s].iter().zip(&cols[t]).all(|(a, b)| a != b) { Some((s, 1.0)) } else { None }) {
                n2 += 1;
                let v = to_field(&[(fv[s].1, sg), (fv[t].1, 1.0)]).unwrap();
                let r = span.reduce(&v);
                loc.add(&r);
            }
        }
        let n3 = eqs.len() - n2;
        if n3 > 0 {
            st.bi[0] += n3 as u64;
            let mut fresh = 0;
            for (e, rhs) in &eqs {
                match to_field(e) {
                    Some(v) => {
                        let r = span.reduce(&v);
                        if loc.add(&r) && e.len() >= 3 {
                            fresh += 1;
                            out.push((BI, Rel::Eq(e.iter().map(|&(j, a)| (j as u32, a)).collect(), *rhs)));
                        }
                    }
                    None => st.bi[2] += 1,
                }
            }
            if span.partial {
                st.bi[2] += fresh;
            } else {
                st.bi[1] += fresh;
                st.bi_rows += u64::from(fresh > 0);
            }
        }
        // 行の外の列: どの解でも固定され、値が解によって違い、行の列の一次式で書けるもの
        if lv.len() >= 2 {
            let fin = |l: &Leaf, k: usize| {
                let lo = l.ch.get(&(2 * k as u64)).copied().unwrap_or(d.lo[k]).max(d.lo[k]);
                let up = l.ch.get(&(2 * k as u64 + 1)).copied().unwrap_or(d.up[k]).min(d.up[k]);
                (lo.is_finite() && up - lo <= 1e-9 * (1.0 + lo.abs())).then_some(lo)
            };
            let mut ks: Vec<usize> = lv[0].ch.keys().map(|k| (k >> 1) as usize).filter(|&k| d.lo[k] < d.up[k] && !vars.contains(&k)).collect();
            ks.sort_unstable();
            ks.dedup();
            let base: Vec<Vec<f64>> = lv.iter().map(|l| std::iter::once(1.0).chain(fv.iter().map(|&(t, _)| ((l.mask >> t) & 1) as f64)).collect()).collect();
            let mut memo: HashMap<Vec<u64>, Option<Vec<f64>>> = HashMap::default();
            for k in ks {
                let Some(u) = lv.iter().map(|l| fin(l, k)).collect::<Option<Vec<f64>>>() else { continue };
                if u.iter().all(|x| (x - u[0]).abs() <= 1e-9 * (1.0 + u[0].abs())) {
                    continue;
                }
                let cf = memo
                    .entry(u.iter().map(|x| x.to_bits()).collect())
                    .or_insert_with(|| {
                        let mut m: Vec<Vec<f64>> = base.iter().zip(&u).map(|(b, &x)| b.iter().copied().chain([x]).collect()).collect();
                        let pv = rref(&mut m, nv + 1);
                        let sc = 1.0 + u.iter().fold(0.0f64, |a, x| a.max(x.abs()));
                        if m[pv.len()..].iter().any(|r| r[nv + 1].abs() > 1e-7 * sc) {
                            return None;
                        }
                        let mut c = vec![0.0; nv + 1];
                        for (i, &q) in pv.iter().enumerate() {
                            c[q] = m[i][nv + 1];
                        }
                        Some(c)
                    })
                    .clone();
                let Some(c) = cf else { continue };
                let mut e = vec![(k, 1.0)];
                e.extend((0..nv).filter(|&s| c[s + 1].abs() > 1e-9).map(|s| (fv[s].1, -c[s + 1])));
                let q = if e.len() >= 3 { 0 } else { 2 };
                st.bo[q] += 1;
                match to_field(&e) {
                    Some(v) if !span.partial => {
                        let r = span.reduce(&v);
                        // 行の中の等式と合わせても新しいか (前の外の列の式は入れない)
                        if !loc.0.reduce(&r).is_empty() {
                            st.bo[q + 1] += 1;
                            st.bo_cols.insert(k as u32);
                            out.push((BO, Rel::Eq(e.iter().map(|&(j, a)| (j as u32, a)).collect(), c[0])));
                        }
                    }
                    _ => st.bo[4] += 1,
                }
            }
        }
    }
    st.xsecs[1] += t0.elapsed().as_secs_f64();
}

/// 左の `nc` 列を軸にした既約の行階段形。軸の列を行の順に返す
fn rref(m: &mut [Vec<f64>], nc: usize) -> Vec<usize> {
    let mut pv = Vec::new();
    for c in 0..nc {
        let r = pv.len();
        if r == m.len() {
            break;
        }
        let Some(b) = (r..m.len()).max_by(|&a, &b| m[a][c].abs().total_cmp(&m[b][c].abs())).filter(|&b| m[b][c].abs() > 1e-7) else { continue };
        m.swap(r, b);
        let a = m[r][c];
        for x in m[r].iter_mut() {
            *x /= a;
        }
        let top = m[r].clone();
        for (i, row) in m.iter_mut().enumerate() {
            let f = row[c];
            if i != r && f != 0.0 {
                for (x, t) in row.iter_mut().zip(&top) {
                    *x -= f * t;
                }
            }
        }
        pv.push(c);
    }
    pv
}

/// 仮定つきで 1 つずつ確かめる形 (SAT の backbone の求め方) の結果
#[derive(Default, Clone, Copy)]
struct Bb {
    /// 段ごとの伝播の数 (共通の境界・同値・残りの組)
    props: [u64; 3],
    work: [f64; 3],
    fixed: u64,
    tight: u64,
    equiv: u64,
    pairs: u64,
    /// 組のうち、両方を真にして伝播するだけでは矛盾しないもの
    newp: u64,
    capped: u64,
    /// 締め・同値のうち、否定を入れて伝播するだけ (1 列・2 列の探り) では出ず、場合分けが要ったもの
    split: [u64; 2],
}

/// 解を 1 つ見つける (仮定は定義域に入れてある)。見つけたら `on` を呼ぶ
fn find(p: &MipProblem, d: &mut Domain, vars: &[usize], want: &[u32], c: &mut u64, stop: u64, on: &mut dyn FnMut(&Domain)) -> bool {
    if *c >= stop {
        return false;
    }
    let Some(i) = vars.iter().position(|&j| d.lo[j] != d.up[j]) else {
        on(d);
        return true;
    };
    let j = vars[i] as u32;
    let first = if want.contains(&(2 * j)) { [2 * j, 2 * j + 1] } else { [2 * j + 1, 2 * j] };
    for l in first {
        let pos = d.stack_len();
        set_lit(p, d, l);
        *c += 1;
        let ok = d.propagate(p) && find(p, d, &vars[i + 1..], want, c, stop, on);
        d.backtrack_to(p, pos);
        if ok {
            return true;
        }
    }
    false
}

/// 行 1 本を backbone の形で調べる。締め (整数列) は `d` に当てる。解がなければ偽
fn backbone(p: &MipProblem, d: &mut Domain, vars: &[usize], w: &[f64; 3], stop: u64, r: &mut Bb) -> bool {
    let n = vars.len();
    let pos0 = d.stack_len();
    let mut c = 0u64;
    let mut wk = work(w);
    let mut cand: std::collections::BTreeMap<u64, f64> = Default::default();
    let mut seen = vec![[false; 4]; n * n];
    let mut sols: Vec<u64> = Vec::new();
    fn see(d: &Domain, vars: &[usize], pos0: usize, first: bool, cand: &mut std::collections::BTreeMap<u64, f64>, seen: &mut [[bool; 4]], sols: &mut Vec<u64>) {
        if first {
            cand.extend(changes(d, pos0));
        } else {
            cand.retain(|&key, v| {
                let k = (key >> 1) as usize;
                if key & 1 == 1 { *v = v.max(d.up[k]) } else { *v = v.min(d.lo[k]) }
                true
            });
        }
        let n = vars.len();
        let b: Vec<usize> = vars.iter().map(|&j| usize::from(d.lo[j] >= 0.5)).collect();
        for a in 0..n {
            for e in a + 1..n {
                seen[a * n + e][2 * b[a] + b[e]] = true;
            }
        }
        sols.push(b.iter().enumerate().fold(0u64, |m, (t, &x)| m | ((x as u64) << t)));
    }
    if !find(p, d, vars, &[], &mut c, stop, &mut |d| see(d, vars, pos0, true, &mut cand, &mut seen, &mut sols)) {
        r.capped += u64::from(c >= stop);
        return c >= stop;
    }
    let base: HashMap<u64, f64> = cand.keys().map(|&k| (k, if k & 1 == 1 { d.up[(k >> 1) as usize] } else { d.lo[(k >> 1) as usize] })).collect();
    let mut ok: Vec<(u64, f64)> = Vec::new();
    loop {
        cand.retain(|k, v| p.is_int[(k >> 1) as usize] && better(k & 1 == 1, *v, base[k]));
        let Some((&key, &v)) = cand.iter().next() else { break };
        let (k, up) = ((key >> 1) as usize, key & 1 == 1);
        let pos = d.stack_len();
        if up { d.tighten_lower(p, k, v + 1.0) } else { d.tighten_upper(p, k, v - 1.0) };
        c += 1;
        let mut hit = false;
        let open = d.propagate(p);
        if open {
            hit = find(p, d, vars, &[], &mut c, stop, &mut |d| see(d, vars, pos0, false, &mut cand, &mut seen, &mut sols));
        }
        d.backtrack_to(p, pos);
        if c >= stop {
            break;
        }
        if !hit {
            ok.push((key, v));
            r.split[0] += u64::from(open);
            cand.remove(&key);
        }
    }
    r.props[0] += c;
    r.work[0] += work(w) - wk;
    if c >= stop {
        r.capped += 1;
        return true;
    }
    r.tight += ok.len() as u64;
    for &(key, v) in &ok {
        let k = (key >> 1) as usize;
        if key & 1 == 1 { d.tighten_upper(p, k, v) } else { d.tighten_lower(p, k, v) };
    }
    if !ok.is_empty() {
        if !d.propagate(p) {
            return false;
        }
        r.fixed += ok.iter().map(|x| x.0 >> 1).collect::<std::collections::BTreeSet<_>>().iter().filter(|&&k| d.lo[k as usize] == d.up[k as usize]).count() as u64;
    }
    // 同値の候補 (両方とも片側の 2 組が見えていないもの) を先に、次に残りの組
    let mut closed: HashSet<(usize, usize, usize)> = HashSet::default();
    for stage in [1usize, 2] {
        wk = work(w);
        let c0 = c;
        for a in 0..n {
            for b in a + 1..n {
                if d.lo[vars[a]] == d.up[vars[a]] || d.lo[vars[b]] == d.up[vars[b]] {
                    continue;
                }
                let t: &[&[usize]] = if stage == 1 { &[&[1, 2], &[0, 3]] } else { &[&[0], &[1], &[2], &[3]] };
                for q in t {
                    if q.iter().any(|&x| seen[a * n + b][x]) || (stage == 2 && closed.contains(&(a, b, q[0]))) {
                        continue;
                    }
                    let (mut all, mut sp) = (true, false);
                    for &x in *q {
                        if closed.contains(&(a, b, x)) {
                            continue;
                        }
                        let pos = d.stack_len();
                        let (la, lb) = (2 * vars[a] as u32 + u32::from(x & 2 == 0), 2 * vars[b] as u32 + u32::from(x & 1 == 0));
                        set_lit(p, d, la);
                        set_lit(p, d, lb);
                        c += 1;
                        let pr = !d.infeasible && d.propagate(p);
                        let hit = pr && find(p, d, vars, &[], &mut c, stop, &mut |d| see(d, vars, pos0, false, &mut cand, &mut seen, &mut sols));
                        d.backtrack_to(p, pos);
                        if c >= stop {
                            r.capped += 1;
                            r.props[stage] += c - c0;
                            r.work[stage] += work(w) - wk;
                            return true;
                        }
                        if hit {
                            all = false;
                            break;
                        }
                        closed.insert((a, b, x));
                        r.pairs += 1;
                        r.newp += u64::from(pr);
                        sp |= pr;
                    }
                    if stage == 1 && all {
                        r.equiv += 1;
                        r.split[1] += u64::from(sp);
                    }
                }
            }
        }
        r.props[stage] += c - c0;
        r.work[stage] += work(w) - wk;
    }
    true
}

/// 列挙の候補の行 (固定されていない列がすべて 0-1 で `lo..=hi` 本) を、今の選び方 (列の行の数の平均の大きい順、重なりが 5 割を越える後ろを外す) で選ぶ
fn select(p: &MipProblem, d: &Domain, lo: usize, hi: usize) -> Vec<(usize, Vec<usize>)> {
    let bin = |j: usize| p.is_int[j] && d.lo[j] == 0.0 && d.up[j] == 1.0;
    let mut rows: Vec<(f64, usize, Vec<usize>)> = Vec::new();
    for i in 0..p.m {
        let mut v = Vec::new();
        if p.rows[i].iter().all(|&(j, _)| {
            d.lo[j] == d.up[j] || {
                v.push(j);
                v.len() <= hi && bin(j)
            }
        }) && v.len() >= lo
        {
            v.sort_unstable();
            rows.push((v.iter().map(|&j| p.cols[j].len() as f64).sum::<f64>() / v.len() as f64, i, v));
        }
    }
    rows.sort_by(|a, b| b.0.total_cmp(&a.0).then(a.1.cmp(&b.1)));
    let mut by: Vec<Vec<u32>> = vec![Vec::new(); p.n];
    for (t, r) in rows.iter().enumerate() {
        r.2.iter().for_each(|&j| by[j].push(t as u32));
    }
    let mut gone = vec![false; rows.len()];
    let mut ov: HashMap<u32, usize> = HashMap::default();
    let mut out = Vec::new();
    for t in 0..rows.len() {
        if gone[t] {
            continue;
        }
        ov.clear();
        for &j in &rows[t].2 {
            let l = &by[j];
            for &b in &l[l.partition_point(|&b| b as usize <= t)..] {
                *ov.entry(b).or_default() += 1;
            }
        }
        for (&b, &k) in &ov {
            if 100 * k / rows[t].2.len().min(rows[b as usize].2.len()) > 50 {
                gone[b as usize] = true;
            }
        }
        out.push((rows[t].1, rows[t].2.clone()));
    }
    out
}

fn ju(v: &[u64]) -> String {
    format!("{v:?}")
}
fn jf(v: &[f64]) -> String {
    format!("[{}]", v.iter().map(|x| format!("{x:.4e}")).collect::<Vec<_>>().join(","))
}
fn jc(c: &Cnt) -> String {
    format!("[{},{},{},{:.4e},{:.4e}]", c.props, c.confl, c.leaves, c.work, c.confl_work)
}
fn js(s: &Stat) -> String {
    format!(
        "\"rows\":{},\"enum\":{},\"enum_secs\":{:.4},\"tight\":{},\"equiv\":{},\"A\":{},\"A_rows\":{},\"Bi\":{},\"Bi_rows\":{},\"Bo\":{},\"Bo_cols\":{},\"C\":{},\"C_rows\":{},\"P\":{},\"P_rows\":{},\"xprops\":{},\"xwork\":{},\"xsecs\":{},\"pair_ops\":{},\"pair_secs\":{:.5}",
        s.rows, jc(&s.enumc), s.enum_secs, s.tight, s.equiv, ju(&s.a), s.a_rows, ju(&s.bi), s.bi_rows, ju(&s.bo), s.bo_cols.len(), ju(&s.c), s.c_rows, ju(&s.pr), s.p_rows, ju(&s.xprops), jf(&s.xwork), jf(&s.xsecs), s.pair_ops, s.pair_secs
    )
}

/// 1 行を列挙して関係を数え、共通の締めを `d` に当てる。解がなければ偽
fn one(p: &MipProblem, d: &mut Domain, row: usize, vars: &[usize], w: &[f64; 3], span: &mut Span, st: &mut Stat, out: &mut Vec<(u8, Rel)>) -> Option<Vec<Leaf>> {
    let t0 = Instant::now();
    let mut wk = walk(p, vars, vars, *w, d);
    wk.keep = true;
    wk.rec(d, 0);
    st.enumc += wk.c;
    let lv = wk.leaves;
    st.enum_secs += t0.elapsed().as_secs_f64();
    st.rows += 1;
    if lv.is_empty() {
        return None;
    }
    let tight = common(d, &lv);
    st.tight += tight.len() as u64;
    for &(k, up, v) in &tight {
        if up { d.tighten_upper(p, k, v) } else { d.tighten_lower(p, k, v) };
    }
    if !tight.is_empty() && !d.propagate(p) {
        return None;
    }
    for a in 0..vars.len() {
        for b in a + 1..vars.len() {
            if d.lo[vars[a]] < d.up[vars[a]] && d.lo[vars[b]] < d.up[vars[b]] {
                let q = |s: &Leaf| ((s.mask >> a) ^ (s.mask >> b)) & 1;
                st.equiv += u64::from(lv.iter().all(|s| q(s) == q(&lv[0])));
            }
        }
    }
    relations(p, d, row, vars, &lv, span, w, st, out);
    Some(lv)
}

/// `e`: 前処理の列挙 (`keep` の前から回った行だけ) を写しでやり直して数える。`d` は列挙の始めの定義域の写し
pub(crate) fn presolve_diag(p: &MipProblem, d: &mut Domain, keep: &[(usize, Vec<usize>)], w: [f64; 3], n_conf: usize) {
    let _q = Quiet::new();
    let t0 = Instant::now();
    d.bimpl_reason = true;
    let mut span = Span::of_equalities(p, d);
    let span_secs = t0.elapsed().as_secs_f64();
    let d00 = has('w').then(|| d.clone());
    let mut st = Stat::default();
    let mut out: Vec<(u8, Rel)> = Vec::new();
    // E4: 学んだ節を枝の途中にも使う形、E6: 係数の大きい順、E3: 1 つずつ確かめる形
    let (mut e4, mut e6) = (Cnt::default(), Cnt::default());
    let mut cls = Clauses::default();
    let mut bb = Bb::default();
    let (mut diff6, mut bb_miss) = (0u64, 0u64);
    // E2: 衝突の数・引けた数・決定より短い・行 1 本で分かる・決定の数の和・長さの和・消して短くした長さの和 (引けたもの)
    let mut e2 = [0u64; 7];
    let mut len_h = [0u64; 9];
    // 節 → (初めの行, 別の行でも出たか, 延べ回数, 決定より短い形で出たか)
    let mut uniq: HashMap<Vec<u32>, (usize, bool, u32, bool)> = HashMap::default();
    let mut by_col: HashMap<usize, Vec<u32>> = HashMap::default();
    for (t, (_, v)) in keep.iter().enumerate() {
        v.iter().for_each(|&j| by_col.entry(j).or_default().push(t as u32));
    }
    let mut done = 0;
    let mut e2_secs = 0.0;
    for (i, v0) in keep {
        if t0.elapsed().as_secs_f64() > secs_cap() {
            break;
        }
        done += 1;
        let vars: Vec<usize> = v0.iter().copied().filter(|&j| d.lo[j] < d.up[j]).collect();
        if vars.len() < 2 {
            continue;
        }
        let mut cf: Vec<(f64, usize)> = p.rows[*i].iter().filter(|x| vars.contains(&x.0)).map(|x| (x.1.abs(), x.0)).collect();
        cf.sort_by(|a, b| b.0.total_cmp(&a.0).then(a.1.cmp(&b.1)));
        let ord: Vec<usize> = cf.iter().map(|x| x.1).collect();
        let mut wk = walk(p, &ord, &vars, w, d);
        wk.keep = true;
        wk.rec(d, 0);
        e6 += wk.c;
        let mut l6: Vec<u32> = wk.leaves.iter().map(|l| l.mask).collect();
        l6.sort_unstable();
        let t6 = common(d, &wk.leaves);
        let ti = t6.iter().filter(|x| p.is_int[x.0]).count() as u64;
        let mut wk = walk(p, &vars, &vars, w, d);
        wk.adj = d.implications_snapshot();
        wk.clauses = Some(&mut cls);
        wk.rec(d, 0);
        e4 += wk.c;
        // E2
        let te = Instant::now();
        let mut wk = walk(p, &vars, &vars, w, d);
        wk.adj = d.implications_snapshot();
        wk.confl = Some(Vec::new());
        wk.rec(d, 0);
        let pos = d.stack_len();
        for (dec, e) in wk.confl.unwrap_or_default() {
            e2[0] += 1;
            let Some(e) = e else { continue };
            e2[1] += 1;
            e2[2] += u64::from(e.len() < dec.len());
            e2[4] += dec.len() as u64;
            e2[5] += e.len() as u64;
            len_h[e.len().min(8)] += 1;
            let row = &p.rows[*i];
            let act = |hi: bool| row.iter().map(|&(j, a)| { let (l, u) = if e.contains(&(2 * j as u32)) { (1.0, 1.0) } else if e.contains(&(2 * j as u32 + 1)) { (0.0, 0.0) } else { (d.lo[j], d.up[j]) }; if (a > 0.0) == hi { a * u } else { a * l } }).sum::<f64>();
            let own = act(false) > p.row_up[*i] + 1e-6 || act(true) < p.row_lo[*i] - 1e-6;
            e2[3] += u64::from(own);
            // 1 つずつ外して、残りだけで矛盾するなら外す
            let mut m = e.clone();
            let mut q = 0;
            while m.len() > 1 && q < m.len() {
                let x = m.remove(q);
                m.iter().for_each(|&l| set_lit(p, d, l));
                let bad = d.infeasible || !d.propagate(p);
                d.backtrack_to(p, pos);
                if !bad {
                    m.insert(q, x);
                    q += 1;
                }
            }
            e2[6] += m.len() as u64;
            if !own {
                let u = uniq.entry(e.clone()).or_insert((*i, false, 0, false));
                u.1 |= u.0 != *i;
                u.2 += 1;
                u.3 |= e.len() < dec.len();
            }
        }
        e2_secs += te.elapsed().as_secs_f64();
        let (t3, e3) = (bb.tight, bb.equiv);
        // 締めは戻す (次の `one` が同じ点から始める)
        let pos = d.stack_len();
        backbone(p, d, &vars, &w, u64::MAX, &mut bb);
        d.backtrack_to(p, pos);
        let (tt, te) = (st.tight, st.equiv);
        let Some(lv) = one(p, d, *i, &vars, &w, &mut span, &mut st, &mut out) else { break };
        // 枝の順だけで、解と締めが変わらないか
        let mut l0: Vec<u32> = lv.iter().map(|l| l.mask).collect();
        l0.sort_unstable();
        diff6 += u64::from(l0 != l6 || t6.len() as u64 != st.tight - tt);
        bb_miss += u64::from(bb.tight - t3 < ti || bb.equiv - e3 < st.equiv - te);
    }
    // 節の使い回し: 別の行の列に全部入る・2 列以上かかる、片側が伝播で出ない向き
    let (mut sub, mut two, mut dirs, mut miss, mut any_miss, mut short_use) = (0u64, 0u64, 0u64, 0u64, 0u64, 0u64);
    let mut keys: Vec<(&Vec<u32>, &(usize, bool, u32, bool))> = uniq.iter().collect();
    keys.sort();
    let pos = d.stack_len();
    let mut tested = 0u64;
    for (c, u) in &keys {
        let mut cnt: HashMap<u32, usize> = HashMap::default();
        for l in c.iter() {
            for &t in by_col.get(&((l / 2) as usize)).into_iter().flatten() {
                *cnt.entry(t).or_default() += 1;
            }
        }
        let other = |k: usize| cnt.iter().any(|(&t, &n)| n >= k && keep[t as usize].0 != u.0);
        let s = other(c.len());
        sub += u64::from(s);
        two += u64::from(c.len() >= 2 && other(2));
        short_use += u64::from(u.3 && (s || u.1));
        if t0.elapsed().as_secs_f64() > 1.5 * secs_cap() {
            continue;
        }
        tested += 1;
        let mut am = false;
        for q in 0..c.len() {
            c.iter().enumerate().filter(|x| x.0 != q).for_each(|(_, &l)| set_lit(p, d, l));
            dirs += 1;
            let ok = !d.infeasible && d.propagate(p) && !is_true(d, c[q] ^ 1);
            miss += u64::from(ok);
            am |= ok;
            d.backtrack_to(p, pos);
        }
        any_miss += u64::from(am);
    }
    // 9〜20 本の行
    let wide = d00.map_or(String::new(), |d| wide_rows(p, d, &w));
    eprintln!(
        "ENUMREL: {{\"at\":\"pre\",\"sub\":{},\"n\":{},\"m\":{},\"keep\":{},\"done\":{done},\"conf\":{n_conf},\"span\":[{},{},{:.3}],{},\"E4\":{},\"E4_cls\":{},\"E6\":{},\"E6_diff\":{diff6},\"E3\":{},\"E3_less\":{bb_miss},\"E2\":{},\"E2_len\":{},\"E2_secs\":{e2_secs:.3},\"uniq\":[{},{},{sub},{two},{},{short_use}],\"unit\":[{tested},{any_miss},{dirs},{miss}],\"secs\":{:.3}{wide}}}",
        super::heuristics::SUBMIP_DEPTH.with(|d| d.get()),
        p.n,
        p.m,
        keep.len(),
        span.rows.len(),
        span.partial,
        span_secs,
        js(&st),
        jc(&e4),
        cls.cl.len(),
        jc(&e6),
        jb(&bb),
        ju(&e2),
        ju(&len_h),
        keys.len(),
        keys.iter().filter(|k| k.1.1).count(),
        keys.iter().filter(|k| k.1.3).count(),
        t0.elapsed().as_secs_f64()
    );
}
/// 9〜20 本の行を backbone の形で調べ、固定・同値・組を数える
fn wide_rows(p: &MipProblem, mut d: Domain, w: &[f64; 3]) -> String {
    let tw = Instant::now();
    let rows = select(p, &d, 9, 20);
    let mut b = Bb::default();
    let mut n = 0;
    for (_, v0) in &rows {
        if tw.elapsed().as_secs_f64() > secs_cap() {
            break;
        }
        n += 1;
        let vars: Vec<usize> = v0.iter().copied().filter(|&j| d.lo[j] < d.up[j]).collect();
        if vars.len() >= 2 && !backbone(p, &mut d, &vars, w, 4096, &mut b) {
            break;
        }
    }
    format!(",\"wide\":{{\"cand\":{},\"rows\":{n},\"secs\":{:.3},\"bb\":{}}}", rows.len(), tw.elapsed().as_secs_f64(), jb(&b))
}
fn jb(b: &Bb) -> String {
    format!("[{},{},{},{},{},{},{},{},{}]", ju(&b.props), jf(&b.work), b.fixed, b.tight, b.equiv, b.pairs, b.newp, b.capped, ju(&b.split))
}

/// 木で使う関係の集まり
struct Tree {
    rel: Vec<(u8, Rel)>,
    by_col: Vec<Vec<u32>>,
    fired: Vec<bool>,
    /// 使う種類 (今の腕)
    arm: u32,
    mark: Vec<u32>,
    gen: u32,
    t0: Instant,
    secs: f64,
    seen: u64,
    nodes: u64,
    /// 標本のノードの、固定されていない整数列の数の和、伝播だけで固定された数、途中で空になった数
    free: u64,
    base: [u64; 2],
    /// 腕ごとの (追加の固定, 矛盾のノード, 追加の固定か矛盾のあるノード)、秒
    arms: [[u64; 3]; ARMS.len()],
    asecs: [f64; ARMS.len()],
    inc: f64,
    inc_n: u64,
    bad: [u64; NKIND],
}
const ARMS: [(&str, u32); 9] = [("A", 1 << A | 1 << AS), ("As", 1 << AS), ("Bi", 1 << BI), ("Bo", 1 << BO), ("C", 1 << C), ("P", 1 << P), ("ABCP", 31 | 1 << AS), ("D", 1 << D), ("all", 127)];

impl Tree {
    fn new(n: usize, rel: Vec<(u8, Rel)>) -> Tree {
        let mut by_col: Vec<Vec<u32>> = vec![Vec::new(); n];
        for (i, (_, r)) in rel.iter().enumerate() {
            let mut add = |j: u32| by_col[j as usize].push(i as u32);
            match r {
                Rel::Imp(l, k, _, _) => {
                    add(l / 2);
                    add(*k);
                }
                Rel::Nog(c) => c.iter().for_each(|l| add(l / 2)),
                Rel::Eq(e, _) => e.iter().for_each(|x| add(x.0)),
            }
        }
        let k = rel.len();
        Tree { rel, by_col, fired: vec![false; k], arm: 0, mark: vec![0; k], gen: 0, t0: Instant::now(), secs: 0.0, seen: 0, nodes: 0, free: 0, base: [0; 2], arms: Default::default(), asecs: Default::default(), inc: f64::NAN, inc_n: 0, bad: [0; NKIND] }
    }

    /// 関係 1 本を当てる。何か締めたら真
    fn eval(&self, p: &MipProblem, d: &mut Domain, i: usize) -> bool {
        let s0 = d.stack_len();
        match &self.rel[i].1 {
            &Rel::Imp(l, k, up, v) => {
                let k = k as usize;
                if is_true(d, l) {
                    if up { d.tighten_upper(p, k, v) } else { d.tighten_lower(p, k, v) };
                } else if !is_true(d, l ^ 1) && (if up { d.lo[k] > v + 1e-6 * (1.0 + v.abs()) } else { d.up[k] < v - 1e-6 * (1.0 + v.abs()) }) {
                    set_lit(p, d, l ^ 1);
                }
            }
            Rel::Nog(c) => {
                let mut open = None;
                for &l in c {
                    if is_true(d, l) {
                        continue;
                    }
                    if open.is_some() || is_true(d, l ^ 1) {
                        return false;
                    }
                    open = Some(l);
                }
                set_lit(p, d, open.unwrap_or(c[0]) ^ 1);
            }
            Rel::Eq(e, rhs) => {
                for sg in [1.0, -1.0] {
                    let mut mn = 0.0;
                    let mut inf = 0;
                    for &(j, a) in e {
                        let (j, a) = (j as usize, a * sg);
                        let t = a * if a > 0.0 { d.lo[j] } else { d.up[j] };
                        if t.is_finite() { mn += t } else { inf += 1 }
                    }
                    if inf > 0 {
                        continue;
                    }
                    let gap = rhs * sg - mn;
                    for &(j, a) in e {
                        let (j, a) = (j as usize, a * sg);
                        if a.abs() * (d.up[j] - d.lo[j]) > gap + 1e-6 * (1.0 + rhs.abs()) && !d.infeasible {
                            let b = (if a > 0.0 { d.lo[j] } else { d.up[j] }) + gap / a;
                            // 整数列は丸める
                            if a > 0.0 {
                                let b = if p.is_int[j] { (b + 1e-6).floor() } else { b };
                                if better(true, b, d.up[j]) { d.tighten_upper(p, j, b); }
                            } else {
                                let b = if p.is_int[j] { (b - 1e-6).ceil() } else { b };
                                if better(false, b, d.lo[j]) { d.tighten_lower(p, j, b); }
                            }
                        }
                    }
                }
            }
        }
        d.stack_len() > s0 || d.infeasible
    }

    /// 今の腕の関係と行の伝播を、変化がなくなるまで回す。矛盾なら偽
    /// `pos` は、この腕の始めの記録の位置
    fn run(&mut self, p: &MipProblem, d: &mut Domain, pos: usize) -> bool {
        for i in 0..self.rel.len() {
            if self.arm >> self.rel[i].0 & 1 == 1 && self.eval(p, d, i) {
                self.fired[i] = true;
                if d.infeasible {
                    return false;
                }
            }
        }
        // 一回りの間の変化から続ける
        let mut from = pos;
        loop {
            if !d.propagate(p) {
                return false;
            }
            let end = d.stack_len();
            if from == end {
                return true;
            }
            let cols: Vec<usize> = d.changed_since(from).collect();
            from = end;
            self.gen += 1;
            for j in cols {
                for q in 0..self.by_col[j].len() {
                    let i = self.by_col[j][q] as usize;
                    if self.mark[i] == self.gen || self.arm >> self.rel[i].0 & 1 == 0 {
                        continue;
                    }
                    self.mark[i] = self.gen;
                    if self.eval(p, d, i) {
                        self.fired[i] = true;
                        if d.infeasible {
                            return false;
                        }
                    }
                }
            }
        }
    }

    fn holds(&self, i: usize, x: &[f64]) -> bool {
        let t = |l: u32| (x[(l / 2) as usize] - f64::from(l % 2 == 0)).abs() <= 1e-5;
        match &self.rel[i].1 {
            &Rel::Imp(l, k, up, v) => !t(l) || if up { x[k as usize] <= v + 1e-5 * (1.0 + v.abs()) } else { x[k as usize] >= v - 1e-5 * (1.0 + v.abs()) },
            Rel::Nog(c) => !c.iter().all(|&l| t(l)),
            Rel::Eq(e, rhs) => {
                let (mut s, mut m) = (0.0, rhs.abs());
                for &(j, a) in e {
                    s += a * x[j as usize];
                    m += (a * x[j as usize]).abs();
                }
                (s - rhs).abs() <= 1e-5 * (1.0 + m)
            }
        }
    }

    fn check(&mut self, inc: Option<&(f64, Vec<f64>)>) {
        let Some((v, x)) = inc else { return };
        if *v == self.inc || x.len() != self.by_col.len() {
            return;
        }
        self.inc = *v;
        self.inc_n += 1;
        for i in 0..self.rel.len() {
            if !self.holds(i, x) {
                self.bad[self.rel[i].0 as usize] += 1;
            }
        }
    }
}

/// 追加で固定された整数列の数
fn new_fixed(p: &MipProblem, d: &Domain, pos: usize) -> u64 {
    let mut c: Vec<usize> = d.changed_since(pos).filter(|&j| p.is_int[j] && d.lo[j] == d.up[j]).collect();
    c.sort_unstable();
    c.dedup();
    c.len() as u64
}

/// `r`: 木に入る前の問題で列挙し、関係を集めて数える。`cutoff` は始めの打ち切り値
pub(crate) fn root(p: &MipProblem, cutoff: f64) {
    let _q = Quiet::new();
    let t0 = Instant::now();
    let w = [1.0, 1.0, 1.0];
    let mut d = Domain::new(p);
    let snap0 = d.implications_snapshot().is_some();
    if !d.propagate(p) {
        eprintln!("ENUMREL: {{\"at\":\"root\",\"infeasible\":true}}");
        return;
    }
    let mut span = Span::of_equalities(p, &d);
    let base_fixed = (0..p.n).filter(|&j| p.is_int[j] && d.lo[j] == d.up[j]).count();
    let free = (0..p.n).filter(|&j| p.is_int[j] && d.lo[j] < d.up[j]).count();
    // 探索役 (LCG) と同じ知識: 衝突の組と片側の含意
    super::lcg::add_engine_knowledge(p, &mut d);
    let ok0 = d.propagate(p);
    let know_fixed = (0..p.n).filter(|&j| p.is_int[j] && d.lo[j] == d.up[j]).count() - base_fixed;
    let wide = if has('W') && ok0 { wide_rows(p, d.clone(), &w) } else { String::new() };
    let keep = select(p, &d, 2, 8);
    let ts = t0.elapsed().as_secs_f64();
    let mut st = Stat::default();
    let mut out: Vec<(u8, Rel)> = Vec::new();
    let mut done = 0;
    let mut dead = !ok0;
    let mut fixv = 0;
    for (i, v0) in &keep {
        if dead || t0.elapsed().as_secs_f64() > secs_cap() + ts || out.len() > 20_000_000 {
            break;
        }
        done += 1;
        let vars: Vec<usize> = v0.iter().copied().filter(|&j| d.lo[j] < d.up[j]).collect();
        if vars.len() >= 2 {
            dead = one(p, &mut d, *i, &vars, &w, &mut span, &mut st, &mut out).is_none();
        }
        if done % 64 == 0 || done == keep.len() {
            fixv = (0..p.n).filter(|&j| p.is_int[j] && d.lo[j] == d.up[j]).count() - base_fixed - know_fixed;
        }
    }
    let ncf = p.conflict_edges.len();
    eprintln!(
        "ENUMREL: {{\"at\":\"root\",\"n\":{},\"m\":{},\"nnz\":{},\"free\":{free},\"symrows\":{},\"cutoff\":{},\"tree_impl\":{snap0},\"edges\":{ncf},\"implied\":{},\"know_fixed\":{know_fixed},\"enum_fixed\":{fixv},\"keep\":{},\"done\":{done},\"dead\":{dead},\"span\":[{},{}],{},\"secs\":{:.3}{wide}}}",
        p.n,
        p.m,
        p.nnz,
        p.m.saturating_sub(SYM_FROM.with(|c| c.get())),
        cutoff.is_finite(),
        p.implied_bounds.len(),
        keep.len(),
        span.rows.len(),
        span.partial,
        js(&st),
        t0.elapsed().as_secs_f64()
    );
    if !has('t') {
        return;
    }
    let bin = |j: u32| p.is_int[j as usize] && p.col_lo[j as usize] >= 0.0 && p.col_up[j as usize] <= 1.0 && p.col_lo[j as usize] < p.col_up[j as usize];
    out.extend(p.conflict_edges.iter().filter(|e| e.0 / 2 != e.1 / 2 && bin(e.0 / 2) && bin(e.1 / 2)).map(|&(a, b)| (D, Rel::Nog(vec![a, b]))));
    let mut t = Tree::new(p.n, out);
    // 根の固定: 関係を全部入れて変化がなくなるまで
    let mut d = Domain::new(p);
    d.propagate(p);
    let mut rf = Vec::new();
    for &(name, m) in &ARMS {
        let pos = d.stack_len();
        t.arm = m;
        let ok = t.run(p, &mut d, pos);
        rf.push(format!("\"{name}\":{}", if ok { new_fixed(p, &d, pos) as i64 } else { -1 }));
        d.backtrack_to(p, pos);
    }
    eprintln!("ENUMREL: {{\"at\":\"rootfix\",\"rel\":{},{}}}", t.rel.len(), rf.join(","));
    t.fired.fill(false);
    t.t0 = Instant::now();
    TREE.with(|c| *c.borrow_mut() = Some(t));
}

/// `t`: ノードの伝播の後の定義域の写しで、関係を足した伝播を試す。診断の秒が木の秒の 1/4 を越えないように標本を取る
pub(crate) fn node(p: &MipProblem, dom: &Domain, inc: Option<&(f64, Vec<f64>)>) {
    TREE.with(|c| {
        let mut c = c.borrow_mut();
        let Some(t) = c.as_mut().filter(|t| t.by_col.len() == p.n) else { return };
        t.seen += 1;
        t.check(inc);
        if t.secs > 0.25 * t.t0.elapsed().as_secs_f64() {
            return;
        }
        let _q = Quiet::new();
        let t0 = Instant::now();
        let mut d = dom.clone();
        let p0 = d.stack_len();
        t.nodes += 1;
        t.free += (0..p.n).filter(|&j| p.is_int[j] && d.lo[j] < d.up[j]).count() as u64;
        if d.infeasible || !d.propagate(p) {
            t.base[1] += 1;
        } else {
            t.base[0] += new_fixed(p, &d, p0);
            let pos = d.stack_len();
            for (q, &(_, m)) in ARMS.iter().enumerate() {
                let ta = Instant::now();
                t.arm = m;
                let ok = t.run(p, &mut d, pos);
                let f = if ok { new_fixed(p, &d, pos) } else { 0 };
                t.arms[q][0] += f;
                t.arms[q][1] += u64::from(!ok);
                t.arms[q][2] += u64::from(!ok || f > 0);
                d.backtrack_to(p, pos);
                t.asecs[q] += ta.elapsed().as_secs_f64();
            }
        }
        t.secs += t0.elapsed().as_secs_f64();
        if t.nodes.is_power_of_two() {
            t.report("tree");
        }
    });
}

/// 木の求解を抜けるときに、残っていれば出す
pub(crate) struct Guard;
impl Drop for Guard {
    fn drop(&mut self) {
        finish(None);
    }
}

/// 木の終わり (最後の暫定解も確かめて出す)
pub(crate) fn finish(inc: Option<&(f64, Vec<f64>)>) {
    TREE.with(|c| {
        if let Some(mut t) = c.borrow_mut().take() {
            t.check(inc);
            t.report("end");
        }
    });
}

impl Tree {
    fn report(&self, at: &str) {
        let mut cnt = [[0u64; 2]; NKIND];
        for (i, (k, _)) in self.rel.iter().enumerate() {
            cnt[*k as usize][0] += 1;
            cnt[*k as usize][1] += u64::from(self.fired[i]);
        }
        let a: Vec<String> = ARMS.iter().enumerate().map(|(q, a)| format!("\"{}\":[{},{},{},{:.3}]", a.0, self.arms[q][0], self.arms[q][1], self.arms[q][2], self.asecs[q])).collect();
        eprintln!(
            "ENUMREL: {{\"at\":\"{at}\",\"seen\":{},\"nodes\":{},\"free\":{},\"base\":{},{},\"rel_fired\":{:?},\"inc\":{},\"inc_bad\":{},\"secs\":[{:.2},{:.2}]}}",
            self.seen,
            self.nodes,
            self.free,
            ju(&self.base),
            a.join(","),
            cnt,
            self.inc_n,
            ju(&self.bad),
            self.secs,
            self.t0.elapsed().as_secs_f64()
        );
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    struct Rng(u64);
    impl Rng {
        fn below(&mut self, k: u64) -> u64 {
            self.0 ^= self.0 << 13;
            self.0 ^= self.0 >> 7;
            self.0 ^= self.0 << 17;
            self.0 % k
        }
        fn pick(&mut self, v: &[f64]) -> f64 {
            v[self.below(v.len() as u64) as usize]
        }
    }

    /// 乱数の小さい問題と、その実行可能な点の全部 (連続列は 0.5 刻みの格子)
    fn random(rng: &mut Rng) -> (MipProblem, Vec<Vec<f64>>) {
        let nb = 4 + rng.below(5) as usize;
        let n = nb + rng.below(3) as usize;
        let (mut lo, mut up, mut int) = (vec![0.0; nb], vec![1.0; nb], vec![true; nb]);
        for _ in nb..n {
            let i = rng.below(2) == 0;
            lo.push(rng.pick(&[-1.0, 0.0]));
            up.push(rng.pick(&[1.0, 2.0]));
            int.push(i);
        }
        let (mut rows, mut rl, mut ru) = (vec![], vec![], vec![]);
        for _ in 0..3 + rng.below(6) {
            let k = (2 + rng.below(5) as usize).min(n);
            let mut js: Vec<usize> = (0..n).collect();
            for a in 0..k {
                let b = a + rng.below((n - a) as u64) as usize;
                js.swap(a, b);
            }
            js.truncate(k);
            js.sort_unstable();
            rows.push(js.into_iter().map(|j| (j, rng.pick(&[-3.0, -2.0, -1.0, -1.0, 1.0, 1.0, 2.0, 3.0]))).collect::<Vec<_>>());
            let b = rng.pick(&[-1.0, 0.0, 0.0, 1.0, 1.0, 2.0, 3.0]);
            let (l, u) = match rng.below(5) {
                0 | 1 => (b, b),
                2 => (b - 1.0, b),
                3 => (b, f64::INFINITY),
                _ => (f64::NEG_INFINITY, b),
            };
            rl.push(l);
            ru.push(u);
        }
        let mut pts = Vec::new();
        let mut x = lo.clone();
        'o: loop {
            if rows.iter().zip(rl.iter().zip(&ru)).all(|(r, (l, u))| {
                let s: f64 = r.iter().map(|&(j, a)| a * x[j]).sum();
                s >= l - 1e-9 && s <= u + 1e-9
            }) {
                pts.push(x.clone());
            }
            for j in 0..n {
                x[j] += if int[j] { 1.0 } else { 0.5 };
                if x[j] <= up[j] {
                    continue 'o;
                }
                x[j] = lo[j];
            }
            break;
        }
        // 行の外にもなる列の 1 本を、ときどき上下限のないものにする (点は格子の中だけを見る)。
        // 2 本以上だと `x <= y - 1, y <= x - 1` のような行で境界が限りなく動き、手間の上限のない `Tree::run` が止まらない
        if nb < n && rng.below(2) == 0 {
            let j = nb + rng.below((n - nb) as u64) as usize;
            let k = rng.below(3);
            if k != 0 {
                lo[j] = f64::NEG_INFINITY;
            }
            if k != 1 {
                up[j] = f64::INFINITY;
            }
        }
        let c = vec![0.0; n];
        (MipProblem::from_rows(lo, up, c, 0.0, 1.0, int, rows, rl, ru), pts)
    }

    /// 見つけた関係・学んだ節・1 つずつ確かめる形の結果が、どの実行可能な点でも成り立つ
    #[test]
    fn relations_hold_at_every_feasible_point() {
        let mut rng = Rng(0x9e37_79b9_7f4a_7c15);
        let mut cnt = [0usize; NKIND];
        let (mut npts, mut ncl, mut nbb, mut neq6, mut ndiff) = (0usize, 0usize, 0usize, 0usize, 0usize);
        for case in 0..150_000 {
            let (p, pts) = random(&mut rng);
            let mut d = Domain::new(&p);
            if !d.propagate(&p) {
                assert!(pts.is_empty());
                continue;
            }
            npts += pts.len();
            d.bimpl_reason = true;
            let inside = |d: &Domain, x: &[f64]| (0..p.n).all(|j| x[j] >= d.lo[j] - 1e-9 && x[j] <= d.up[j] + 1e-9);
            let mut span = Span::of_equalities(&p, &d);
            let mut st = Stat::default();
            let mut out = Vec::new();
            let mut cls = Clauses::default();
            let w = [1.0; 3];
            let mut alive = true;
            for (i, v0) in select(&p, &d, 2, 8) {
                let vars: Vec<usize> = v0.iter().copied().filter(|&j| d.lo[j] < d.up[j]).collect();
                if vars.len() < 2 {
                    continue;
                }
                let pos = d.stack_len();
                let mut wk = walk(&p, &vars, &vars, w, &d);
                wk.keep = true;
                wk.adj = d.implications_snapshot();
                wk.clauses = Some(&mut cls);
                wk.rec(&mut d, 0);
                let l4: HashSet<u32> = wk.leaves.iter().map(|l| l.mask).collect();
                for x in &pts {
                    let m = vars.iter().enumerate().fold(0u32, |m, (t, &j)| m | (u32::from(x[j] > 0.5) << t));
                    assert!(l4.contains(&m), "case {case}: 節を使う列挙が実行可能な点を落とした");
                }
                let rev: Vec<usize> = vars.iter().rev().copied().collect();
                let mut wk = walk(&p, &rev, &vars, w, &d);
                wk.keep = true;
                wk.rec(&mut d, 0);
                let l6: HashSet<u32> = wk.leaves.iter().map(|l| l.mask).collect();
                // 連続列は幅の 3 割以上の締めしか採らないので、連続列のある問題では枝の順で葉 (実行可能とは限らない) が変わりうる
                if !l4.is_subset(&l6) {
                    assert!(p.is_int.iter().any(|&b| !b), "case {case}: 整数列だけの問題で、枝の順で葉が変わった");
                    ndiff += 1;
                }
                let mut bb = Bb::default();
                assert!(backbone(&p, &mut d, &vars, &w, u64::MAX, &mut bb) || pts.is_empty());
                assert!(pts.iter().all(|x| inside(&d, x)), "case {case}: 1 つずつ確かめる形の締めが実行可能な点を切った");
                nbb += bb.tight as usize;
                d.backtrack_to(&p, pos);
                let (a0, e0) = (st.pr[0], st.equiv);
                let Some(lv) = one(&p, &mut d, i, &vars, &w, &mut span, &mut st, &mut out) else {
                    assert!(pts.is_empty());
                    alive = false;
                    break;
                };
                neq6 += usize::from(lv.len() == l6.len());
                assert!(bb.pairs >= st.pr[0] - a0 && bb.equiv >= st.equiv - e0 || bb.fixed > 0, "case {case}: {} {} / {} {}", bb.pairs, st.pr[0] - a0, bb.equiv, st.equiv - e0);
                assert!(pts.iter().all(|x| inside(&d, x)));
                // 普通の伝播が使う含意の表の代わりに、組を入れて後の行でも含意の理由を通す
                let e: Vec<(u32, u32)> = out.iter().filter_map(|(k, r)| match r { Rel::Nog(c) if *k == P => Some((c[0], c[1])), _ => None }).collect();
                if !e.is_empty() && rng.below(2) == 0 {
                    d.add_implications(p.n, &e);
                }
            }
            if !alive {
                continue;
            }
            for c in &cls.cl {
                ncl += 1;
                assert!(!pts.iter().any(|x| c.iter().all(|&l| (x[(l / 2) as usize] > 0.5) == (l % 2 == 0))), "case {case}: 学んだ節が実行可能な点を切った {c:?}");
            }
            out.iter().for_each(|r| cnt[r.0 as usize] += 1);
            assert!(out.iter().all(|r| match &r.1 { Rel::Imp(_, _, _, v) => v.is_finite(), Rel::Eq(e, v) => v.is_finite() && e.iter().all(|x| x.1.is_finite()), Rel::Nog(_) => true }), "case {case}: 有限でない係数の関係");
            let mut t = Tree::new(p.n, out);
            for x in &pts {
                for i in 0..t.rel.len() {
                    assert!(t.holds(i, x), "case {case}: 種類 {} の関係が実行可能な点を切った", t.rel[i].0);
                }
            }
            // 関係の伝播も実行可能な点を切らない (文字を 1 つ決めた所から)
            let mut d = Domain::new(&p);
            assert!(d.propagate(&p));
            for j in 0..4u32 {
                for l in [2 * j, 2 * j + 1] {
                    let pos0 = d.stack_len();
                    if is_true(&d, l ^ 1) {
                        continue;
                    }
                    set_lit(&p, &mut d, l);
                    let ok = d.propagate(&p);
                    let pos = d.stack_len();
                    for m in [1, 2, 4, 8, 16, 64, 127] {
                        t.arm = m;
                        let r = ok && t.run(&p, &mut d, pos);
                        for x in pts.iter().filter(|x| (x[j as usize] > 0.5) == (l % 2 == 0)) {
                            assert!(r && inside(&d, x), "case {case}: 関係の伝播が実行可能な点を切った");
                        }
                        d.backtrack_to(&p, pos);
                    }
                    d.backtrack_to(&p, pos0);
                }
            }
        }
        println!("関係 {cnt:?} 点 {npts} 節 {ncl} 締め {nbb} 枝の順で葉の数が同じ {neq6} 違う {ndiff}");
        assert!(cnt[..5].iter().all(|&c| c > 50));
    }

    /// 一次従属の見分け: 行の一次結合は独立でなく、1 つ係数を変えたものは独立
    #[test]
    fn span_finds_dependence() {
        let mut rng = Rng(77);
        for _ in 0..2000 {
            let n = 6 + rng.below(6) as usize;
            let rows: Vec<Vec<f64>> = (0..3 + rng.below(3)).map(|_| (0..n).map(|_| rng.pick(&[0.0, 0.0, 1.0, -1.0, 2.5, 0.1])).collect()).collect();
            let sp = |r: &[f64]| r.iter().copied().enumerate().filter(|x| x.1 != 0.0).collect::<Vec<_>>();
            let mut s = Span::default();
            for r in &rows {
                if r.iter().any(|&x| x != 0.0) {
                    s.insert(&to_field(&sp(r)).unwrap(), |c| c as usize % 3);
                }
            }
            let mut v = vec![0.0; n];
            for r in &rows {
                let a = rng.pick(&[0.0, 1.0, -2.0, 3.0]);
                v.iter_mut().zip(r).for_each(|(x, y)| *x += a * y);
            }
            if let Some(q) = to_field(&sp(&v).into_iter().map(|(j, a)| (j, (a * 10.0).round() / 10.0)).collect::<Vec<_>>()).filter(|q| !q.is_empty()) {
                assert!(s.reduce(&q).is_empty());
            }
            // f64 の階数と比べる
            let e: Vec<f64> = (0..n).map(|_| rng.pick(&[0.0, 1.0, -1.0])).collect();
            if e.iter().all(|&x| x == 0.0) {
                continue;
            }
            let mut m = rows.clone();
            let k0 = rref(&mut m, n).len();
            let mut m = rows.clone();
            m.push(e.clone());
            let k1 = rref(&mut m, n).len();
            assert_eq!(k1 > k0, !s.reduce(&to_field(&sp(&e)).unwrap()).is_empty());
        }
    }
}
