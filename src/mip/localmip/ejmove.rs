//! 診断 `ENOMOTO_MIP_DEBUG_CHAINCNT=W` (既定は切。analysis/chaincnt_20261231): Local-MIP の局所最適で、今の連鎖の手 ([`super::chain_move`]) が
//! 手を返さなかったときに試す、新しい 3 つの手の数え上げ用。求解の道筋には入らない (診断の Local-MIP だけが [`Ej`] を持つ)。
//!
//! - `k`: 文字を真にするとき、クリークの表 ([`super::super::clique::CliqueGraph`]。係数が 1 でない行・裏返しの文字を含む) でぶつかる真の文字を
//!   まとめて下ろし、それで悪くなった行 (空いた「ちょうど 1 つ」の行など) を、同じくぶつかる文字ごと下ろす手で直していく
//! - `r`: 1 本の道に決めず、空いた行の集まりを状態にして、良い順に広げて閉じた輪を探す
//! - `t`: 順番の弧 (`super::super::mtz`) の点の置き場所を変え、弧の文字を付け替え、順番の変数を弧の順に計算し直してから `k` の直しにつなぐ
//!
//! 段数や候補の数の上限は新しく置かない。直しの途中で「残りの悪い行が全部直っても今までの最良を越えない」なら止め、
//! 新しい手に使った手間は、同じ Local-MIP のほかの手間を越えない (越えたら追いつくまで休む)。

use super::super::clique::CliqueGraph;
use super::super::problem::MipProblem;
use super::ChainView;
use crate::fixhash::HashMap;

/// 診断: FJ2 ([`super::super::fj`]) の中の連鎖の手の数え
#[derive(Default)]
pub(crate) struct FjDiag {
    /// 今の連鎖の手 (`chain_move`) を使う (`F1`)
    pub chain: bool,
    /// クリークをたどる手 (`F2`)
    pub ej: Option<Ej>,
    /// 手間の上限を反転の手間だけで見る (`F1x`: 連鎖の手間をただにして、道筋の変わりだけを見る)
    pub free: bool,
    pub cap: u64,
    /// 反転の手間・連鎖の手間 (終わった呼び出しの分も足す)
    pub jump: u64,
    pub ch: u64,
    /// 最初の解までの (反転の手間, 連鎖の手間)
    pub first: Option<(u64, u64)>,
    pub least: usize,
    pub tries: u64,
    pub ok: u64,
    /// 局所最適 (良い変数がない) に着いた回数
    pub locals: u64,
    /// 手の数
    pub steps: u64,
    /// `F3`: 組を 1 つの多値の列とみなす ([`Grp`])
    pub grp: Option<Grp>,
    /// `F3`: 候補を比べた回数・点数の和の最良が、直した後も最良だった回数・和は正だが直すと正でなく見送った数・付け替えの数
    pub pair: [u64; 4],
}

impl FjDiag {
    pub fn total(&self) -> u64 {
        self.jump + if self.free { 0 } else { self.ch }
    }
}

thread_local! {
    pub(crate) static FJD: std::cell::RefCell<Option<Box<FjDiag>>> = const { std::cell::RefCell::new(None) };
    /// [`super::super::fj`] の連鎖の手の見せ方 (`FjView`) が触った列の非零の数
    static KERN: std::cell::RefCell<Option<std::sync::Arc<super::kern::Kern>>> = const { std::cell::RefCell::new(None) };
    pub(crate) static VIEW_WORK: std::cell::Cell<u64> = const { std::cell::Cell::new(0) };
}

type Mv = Vec<(usize, f64)>;

/// 作っている途中の手: 列の新しい値、行の左辺の変化、点数 (重み付きの違反の減り)
#[derive(Clone, Default)]
struct Part {
    val: HashMap<usize, f64>,
    dl: HashMap<usize, f64>,
    mv: Mv,
    score: f64,
}

/// 順番の弧
pub(crate) struct Tour {
    /// 節点 → 順番の列
    pub node: Vec<usize>,
    /// (前, 後, 文字, 間隔)
    pub arcs: Vec<(u32, u32, u32, f64)>,
    pub out: Vec<Vec<u32>>,
    pub inn: Vec<Vec<u32>>,
}

pub(crate) struct Ej {
    mode: String,
    g: Option<std::sync::Arc<CliqueGraph>>,
    tour: Option<std::sync::Arc<Tour>>,
    /// 文字として扱う列 (0-1 列と、0〜1 の連続の弧の列)
    bin: std::sync::Arc<Vec<bool>>,
    /// 新しい手の探しに使った手間 (触った行と列の非零)
    pub own: std::cell::Cell<u64>,
    /// ほかの探索が使った手間 (呼ぶ側が書く)
    pub host: u64,
    /// 手間の上限 (全体)
    pub cap: u64,
    /// `k`・`r`・`t`・`v` の試した回数・当てた回数
    pub tries: [u64; 4],
    pub hits: [u64; 4],
    /// `v`: 整数の核のベクトル ([`super::kern`])
    pub kern: Option<std::sync::Arc<super::kern::Kern>>,
}

impl Ej {
    pub fn new(mode: &str, g: Option<std::sync::Arc<CliqueGraph>>, tour: Option<std::sync::Arc<Tour>>, bin: std::sync::Arc<Vec<bool>>, cap: u64) -> Self {
        Ej { mode: mode.to_string(), g, tour, bin, own: Default::default(), host: 0, cap, tries: [0; 4], hits: [0; 4], kern: None }
    }

    /// 新しい手の手間が、ほかの手間 (`host`) を越えていないか
    fn afford(&self) -> bool {
        let own = self.own.get();
        own <= self.host && own + self.host < self.cap
    }

    fn cols<V: ChainView + ?Sized>(&self, s: &V, j: usize, f: &mut dyn FnMut(usize, f64)) {
        self.own.set(self.own.get() + s.prob().cols[j].len() as u64 + 1);
        s.for_col(j, f)
    }

    fn rows(&self, k: usize) {
        self.own.set(self.own.get() + k as u64);
    }

    fn at<V: ChainView + ?Sized>(&self, s: &V, q: &Part, j: usize) -> f64 {
        q.val.get(&j).copied().unwrap_or(s.x(j))
    }

    fn lit<V: ChainView + ?Sized>(&self, s: &V, q: &Part, l: u32) -> bool {
        (self.at(s, q, l as usize / 2) > 0.5) == (l & 1 == 0)
    }

    /// 列 `j` を `v` にする手と、それでぶつかる真の文字を下ろす手。手の中でもう動かした列を戻すことになれば None
    fn with_eject<V: ChainView + ?Sized>(&self, s: &V, q: &Part, j: usize, v: f64) -> Option<Mv> {
        let mut out = vec![(j, v)];
        let Some(g) = self.g.as_ref().filter(|_| self.bin[j] && (v == 0.0 || v == 1.0)) else { return Some(out) };
        let l = 2 * j as u32 + u32::from(v == 0.0);
        let mut hit = |m: u32| -> bool {
            let k = m as usize / 2;
            if k == j || !self.lit(s, q, m) || out.iter().any(|t| t.0 == k) {
                return true;
            }
            if q.val.contains_key(&k) || !self.bin[k] {
                return false;
            }
            out.push((k, if m & 1 == 0 { 0.0 } else { 1.0 }));
            true
        };
        self.rows(g.pairs_of(l).len());
        for &m in g.pairs_of(l) {
            if !hit(m) {
                return None;
            }
        }
        for &c in g.rows_of(l) {
            let r = &g.long_rows()[c as usize];
            self.rows(r.len());
            for &m in r {
                if !hit(m) {
                    return None;
                }
            }
        }
        Some(out)
    }

    fn contrib<V: ChainView + ?Sized>(&self, s: &V, r: usize, d: f64) -> f64 {
        let (a, b) = (s.viol_at(r, s.act(r)), s.viol_at(r, s.act(r) + d));
        if s.magnitude() {
            return s.weight(r) * (a - b);
        }
        if b < a - 1e-12 {
            s.weight(r)
        } else if b > a + 1e-12 {
            -s.weight(r)
        } else {
            0.0
        }
    }

    /// `mv` を足したときの点数の変化
    fn gain<V: ChainView + ?Sized>(&self, s: &V, q: &Part, mv: &[(usize, f64)]) -> f64 {
        let mut loc: Vec<(usize, f64)> = Vec::new();
        for &(j, v) in mv {
            let d = v - self.at(s, q, j);
            self.cols(s, j, &mut |r, b| loc.push((r, b * d)));
        }
        loc.sort_unstable_by_key(|t| t.0);
        let (mut g, mut i) = (0.0, 0);
        while i < loc.len() {
            let r = loc[i].0;
            let mut d = 0.0;
            while i < loc.len() && loc[i].0 == r {
                d += loc[i].1;
                i += 1;
            }
            let d0 = q.dl.get(&r).copied().unwrap_or(0.0);
            g += self.contrib(s, r, d0 + d) - self.contrib(s, r, d0);
        }
        g
    }

    fn push<V: ChainView + ?Sized>(&self, s: &V, q: &mut Part, mv: &[(usize, f64)]) {
        q.score += self.gain(s, q, mv);
        for &(j, v) in mv {
            let d = v - self.at(s, q, j);
            self.cols(s, j, &mut |r, b| *q.dl.entry(r).or_insert(0.0) += b * d);
            q.val.insert(j, v);
            q.mv.push((j, v));
        }
    }

    /// 元の点より悪くなった行 (目的の行は除く。行の番号の順)
    fn worse<V: ChainView + ?Sized>(&self, s: &V, q: &Part) -> Vec<usize> {
        self.rows(q.dl.len());
        let mut o: Vec<usize> = q.dl.iter().filter(|&(&r, &d)| r < s.prob().m && s.viol_at(r, s.act(r) + d) > s.viol_at(r, s.act(r)) + 1e-12).map(|t| *t.0).collect();
        o.sort_unstable();
        o
    }

    /// 行 `r` を直す手の候補 (1 列の tight move と、それでぶつかる文字)
    fn fixes<V: ChainView + ?Sized>(&self, s: &mut V, q: &Part, r: usize, max: usize) -> Vec<Mv> {
        let a = s.act(r) + q.dl.get(&r).copied().unwrap_or(0.0);
        let (l, u) = (s.prob().row_lo[r], s.prob().row_up[r]);
        let t = if a > u { u - a } else { l - a };
        let len = s.prob().rows[r].len();
        self.rows(len.min(max));
        let mut out = Vec::new();
        for i in 0..len.min(max) {
            let z = if len <= max { i } else { s.below(len) };
            let (k, c) = s.prob().rows[r][z];
            if q.val.contains_key(&k) || s.lo(k) == s.up(k) {
                continue;
            }
            let mut e = t / c;
            if s.prob().is_int[k] {
                e = if e > 0.0 { (e - 1e-9).ceil() } else { (e + 1e-9).floor() };
            }
            let v = (s.x(k) + e).clamp(s.lo(k), s.up(k));
            if v.is_finite() && (v - s.x(k)).abs() > 1e-12 {
                out.extend(self.with_eject(s, q, k, v));
            }
        }
        out
    }

    /// 悪くなった行を次々に直す。点数が最良だった所までの手 (正のときだけ)
    fn repair<V: ChainView + ?Sized>(&self, s: &mut V, q: Part, max: usize) -> Option<Mv> {
        self.repair_until(s, q, max, &|| false)
    }

    fn repair_until<V: ChainView + ?Sized>(&self, s: &mut V, mut q: Part, max: usize, halt: &dyn Fn() -> bool) -> Option<Mv> {
        let mut best = (q.score, q.mv.len());
        let mut tried: Vec<usize> = Vec::new();
        while self.afford() && !halt() {
            let bad = self.worse(s, &q);
            // 残りの悪い行が全部直っても、今までの最良を越えないなら止める
            if q.score + bad.iter().map(|&r| -self.contrib(s, r, q.dl[&r])).sum::<f64>() <= best.0.max(0.0) + 1e-12 {
                break;
            }
            let key = |r: usize| (s.prob().row_lo[r] == s.prob().row_up[r], s.weight(r));
            let mut pick: Option<usize> = None;
            for &r in bad.iter().filter(|r| !tried.contains(r)) {
                if pick.is_none_or(|b| key(r) > key(b)) {
                    pick = Some(r);
                }
            }
            let Some(r) = pick else { break };
            tried.push(r);
            let mut bc: Option<(f64, Mv)> = None;
            for c in self.fixes(s, &q, r, max) {
                let g = self.gain(s, &q, &c);
                if bc.as_ref().is_none_or(|b| g > b.0) {
                    bc = Some((g, c));
                }
            }
            let Some((_, c)) = bc else { continue };
            self.push(s, &mut q, &c);
            if q.score > best.0 {
                best = (q.score, q.mv.len());
            }
        }
        q.mv.truncate(best.1);
        (best.0 > 1e-12).then_some(q.mv)
    }

    /// 違反行 `i` から始める手の候補 (点数の良い順)
    fn seeds<V: ChainView + ?Sized>(&self, s: &mut V, i: usize, max: usize) -> Vec<(f64, Mv)> {
        let len = s.row(i).len();
        self.rows(len.min(max));
        let q = Part::default();
        let mut o: Vec<(f64, Mv)> = Vec::new();
        for t in 0..len.min(max) {
            let z = if len <= max { t } else { s.below(len) };
            let (j, a) = s.row(i)[z];
            if let Some(c) = s.tight_value(i, j, a).and_then(|v| self.with_eject(s, &q, j, v)) {
                o.push((self.gain(s, &q, &c), c));
            }
        }
        o.sort_by(|a, b| b.0.total_cmp(&a.0));
        o
    }

    /// 試作 `ENOMOTO_MIP_FJ_EJECT` ([`super::super::fjeject`]) の手: `k` と同じで、`halt` が立てばそこまでで止める
    pub(crate) fn chain<V: ChainView + ?Sized>(&self, s: &mut V, i: usize, max: usize, halt: &dyn Fn() -> bool) -> Option<Mv> {
        let (_, c) = self.seeds(s, i, max).into_iter().next()?;
        let mut q = Part::default();
        self.push(s, &mut q, &c);
        self.repair_until(s, q, max, halt)
    }

    fn arm_k<V: ChainView + ?Sized>(&self, s: &mut V, i: usize, max: usize) -> Option<Mv> {
        let (_, c) = self.seeds(s, i, max).into_iter().next()?;
        let mut q = Part::default();
        self.push(s, &mut q, &c);
        self.repair(s, q, max)
    }

    /// 違反行 `i` を直す向きに核のベクトル `t d` を足す。上下限で動けなければ、止めている列を戻す 2 本目を足す。良い順の先頭を直しにつなぐ
    fn arm_v<V: ChainView + ?Sized>(&self, s: &mut V, i: usize, max: usize) -> Option<Mv> {
        let k = self.kern.clone()?;
        let len = s.row(i).len();
        let act: f64 = s.act(i);
        self.rows(len.min(max));
        // 行を直すのに要る左辺の変化 (量は違反、向きは列 1 本の手から読む)
        let mut need = 0.0;
        let mut o: Option<(f64, Mv)> = None;
        for t in 0..len.min(max) {
            let z = if len <= max { t } else { s.below(len) };
            let (j, a) = s.row(i)[z];
            if k.of[j].is_empty() {
                continue;
            }
            if let Some(v) = s.tight_value(i, j, a) {
                need = s.viol_at(i, act) * (a * (v - s.x(j))).signum();
            }
            if need == 0.0 || !act.is_finite() {
                continue;
            }
            let q = k.of[j][s.below(k.of[j].len())] as usize;
            let d = &k.vec[q];
            self.rows(d.len());
            let g: f64 = k.row_dot(s, i, d, &mut |w| self.rows(w));
            if g == 0.0 {
                continue;
            }
            let sg = if (g > 0.0) == (need > 0.0) { 1.0 } else { -1.0 };
            let want = (need / g).abs().ceil().max(1.0);
            // 上下限を守る最大の歩幅と、最初に止める列
            let room = |s: &V, d: &[(u32, f64)], sg: f64| {
                let mut r = (f64::INFINITY, usize::MAX);
                for &(j, c) in d {
                    let (j, c) = (j as usize, c * sg);
                    let w = ((if c > 0.0 { s.up(j) - s.x(j) } else { s.lo(j) - s.x(j) }) / c + 1e-9).floor();
                    if w < r.0 {
                        r = (w, j);
                    }
                }
                r
            };
            let (t0, stop) = room(s, d, sg);
            let mut put = |s: &mut V, d: &[(u32, f64)], t: f64| {
                let mv: Mv = d.iter().map(|&(j, c)| (j as usize, s.x(j as usize) + t * c)).collect();
                let g = self.gain(s, &Part::default(), &mv);
                if o.as_ref().is_none_or(|b| g > b.0) {
                    o = Some((g, mv));
                }
            };
            if t0 >= 1.0 {
                put(s, d, sg * want.min(t0));
            } else if stop != usize::MAX {
                let e = &k.vec[k.of[stop][s.below(k.of[stop].len())] as usize];
                let at = |d: &[(u32, f64)]| d.iter().find(|t| t.0 as usize == stop).map_or(0.0, |t| t.1);
                let (a, b) = (at(d) * sg, at(e));
                if b != 0.0 {
                    let se = -(a.abs() / b.abs()).ceil() * (a * b).signum();
                    let mut m: std::collections::BTreeMap<u32, f64> = d.iter().map(|&(j, c)| (j, c * sg)).collect();
                    for &(j, c) in e {
                        *m.entry(j).or_insert(0.0) += se * c;
                    }
                    self.rows(d.len() + 2 * e.len());
                    let f: Vec<(u32, f64)> = m.into_iter().filter(|t| t.1 != 0.0).collect();
                    if !f.is_empty() && room(s, &f, 1.0).0 >= 1.0 {
                        put(s, &f, 1.0);
                    }
                }
            }
        }
        let (_, mv) = o?;
        let mut q = Part::default();
        self.push(s, &mut q, &mv);
        self.repair(s, q, max)
    }

    /// 状態 = 悪くなった行の集まり。見込み (点数 + 悪い行の重み) の良い順に広げ、点数が正になったら返す
    fn arm_r<V: ChainView + ?Sized>(&self, s: &mut V, i: usize, max: usize) -> Option<Mv> {
        let mut open: Vec<(f64, Part, Vec<usize>)> = Vec::new();
        let mut seen: HashMap<Vec<usize>, f64> = HashMap::default();
        let add = |e: &Self, s: &V, base: &Part, c: &Mv, lim: usize, open: &mut Vec<(f64, Part, Vec<usize>)>, seen: &mut HashMap<Vec<usize>, f64>| -> Option<Mv> {
            let mut q = base.clone();
            e.push(s, &mut q, c);
            if q.score > 1e-12 {
                return Some(q.mv);
            }
            let bad = e.worse(s, &q);
            let pot = q.score + bad.iter().map(|&r| -e.contrib(s, r, q.dl[&r])).sum::<f64>();
            // 悪い行の数が増えない手だけ (輪・道の形)。同じ集まりには点数の良い方だけを残す
            if pot > 1e-12 && bad.len() <= lim && seen.get(&bad).is_none_or(|&v| q.score > v + 1e-12) {
                seen.insert(bad.clone(), q.score);
                open.push((pot, q, bad));
            }
            None
        };
        for (_, c) in self.seeds(s, i, max) {
            if let Some(m) = add(self, s, &Part::default(), &c, usize::MAX, &mut open, &mut seen) {
                return Some(m);
            }
        }
        while self.afford() {
            // 見込みの良い順、同じなら手の短い順
            let b = (0..open.len()).max_by(|&a, &b| open[a].0.total_cmp(&open[b].0).then(open[b].1.mv.len().cmp(&open[a].1.mv.len())).then(b.cmp(&a)))?;
            let (_, q, bad) = open.swap_remove(b);
            if seen.get(&bad).is_some_and(|&v| v > q.score + 1e-12) {
                continue;
            }
            let Some(&r) = bad.iter().max_by(|&&a, &&b| (s.prob().row_lo[a] == s.prob().row_up[a]).cmp(&(s.prob().row_lo[b] == s.prob().row_up[b])).then(s.weight(a).total_cmp(&s.weight(b))).then(b.cmp(&a))) else { continue };
            for c in self.fixes(s, &q, r, usize::MAX) {
                if let Some(m) = add(self, s, &q, &c, bad.len(), &mut open, &mut seen) {
                    return Some(m);
                }
                if !self.afford() {
                    return None;
                }
            }
        }
        None
    }

    /// 弧の付け替え: 節点 `a` を `b` のすぐ前か後ろに置く
    fn arm_t<V: ChainView + ?Sized>(&self, s: &mut V, i: usize, max: usize) -> Option<Mv> {
        let t = self.tour.clone()?;
        let n = t.node.len();
        // 違反行に出る弧の端か順番の列の節点を選ぶ。なければ無作為
        let len = s.row(i).len();
        let z = s.below(len);
        let (j0, _) = s.row(i)[z];
        self.rows(1);
        let mut a = t.node.iter().position(|&c| c == j0).or_else(|| t.arcs.iter().find(|e| e.2 as usize / 2 == j0).map(|e| e.0 as usize)).unwrap_or(usize::MAX);
        if a == usize::MAX {
            a = s.below(n);
        }
        let e0 = Part::default();
        let mut best: Option<(f64, Part)> = None;
        let nb: Vec<(u32, bool)> = t.out[a].iter().map(|&k| (k, true)).chain(t.inn[a].iter().map(|&k| (k, false))).collect();
        if nb.is_empty() {
            return None;
        }
        self.rows(nb.len());
        for z in 0..nb.len().min(max) {
            let (k, fwd) = nb[if nb.len() <= max { z } else { s.below(nb.len()) }];
            let (u, v, l, _) = t.arcs[k as usize];
            if self.lit(s, &e0, l) {
                continue;
            }
            let b = if fwd { v } else { u } as usize;
            let mut q = Part::default();
            if !self.set(s, &mut q, l) {
                continue;
            }
            self.relink(s, &t, &mut q, a, b, fwd);
            self.replan(s, &t, &mut q);
            if best.as_ref().is_none_or(|w| q.score > w.0) {
                best = Some((q.score, q));
            }
            if !self.afford() {
                break;
            }
        }
        self.repair(s, best?.1, max)
    }

    /// 文字を真にする (ぶつかる文字は下ろす)。できなければ偽
    fn set<V: ChainView + ?Sized>(&self, s: &V, q: &mut Part, l: u32) -> bool {
        let (j, v) = (l as usize / 2, f64::from(l & 1 == 0));
        if self.lit(s, q, l) {
            return true;
        }
        if q.val.contains_key(&j) || s.lo(j) > v || s.up(j) < v {
            return false;
        }
        match self.with_eject(s, q, j, v) {
            Some(c) => {
                self.push(s, q, &c);
                true
            }
            None => false,
        }
    }

    /// 弧 `u` → `v` のうち、足した点数の最も良いものを真にする (同じ対に弧が何本もある問題がある。swath1 は 20 節点に 6080 本)
    fn link<V: ChainView + ?Sized>(&self, s: &V, t: &Tour, q: &mut Part, u: usize, v: usize) -> bool {
        self.rows(t.out[u].len());
        let mut best: Option<(f64, u32)> = None;
        for &k in &t.out[u] {
            let (_, w, l, _) = t.arcs[k as usize];
            if w as usize != v {
                continue;
            }
            if self.lit(s, q, l) {
                return true;
            }
            let (j, z) = (l as usize / 2, f64::from(l & 1 == 0));
            if q.val.contains_key(&j) || s.lo(j) > z || s.up(j) < z {
                continue;
            }
            if let Some(c) = self.with_eject(s, q, j, z) {
                let g = self.gain(s, q, &c);
                if best.is_none_or(|b| g > b.0) {
                    best = Some((g, l));
                }
            }
        }
        best.is_some_and(|b| self.set(s, q, b.1))
    }

    /// 順番の列の値で `a` と `b` の間にある節点との弧の向きを、`a` の新しい場所に合わせて付け替える。
    /// 次に来るものだけを言う弧 (巡回の形) では、`a` の抜けた穴の前と後ろをつなぐ
    fn relink<V: ChainView + ?Sized>(&self, s: &V, t: &Tour, q: &mut Part, a: usize, b: usize, before: bool) {
        let e0 = Part::default();
        let pos = |c: usize| s.x(t.node[c]);
        let (pa, pb) = (pos(a), pos(b));
        // 今 (元の点で) a に入る・a から出る真の弧の端
        let prev: Vec<usize> = t.inn[a].iter().filter(|&&k| self.lit(s, &e0, t.arcs[k as usize].2)).map(|&k| t.arcs[k as usize].0 as usize).collect();
        let next: Vec<usize> = t.out[a].iter().filter(|&&k| self.lit(s, &e0, t.arcs[k as usize].2)).map(|&k| t.arcs[k as usize].1 as usize).collect();
        self.rows(t.inn[a].len() + t.out[a].len());
        for (list, out) in [(&t.out[a], true), (&t.inn[a], false)] {
            for &k in list {
                let (u, v, l, _) = t.arcs[k as usize];
                let c = if out { v } else { u } as usize;
                // a が後ろへ動いて c を越える / 前へ動いて c を越える
                let over_fwd = pos(c) > pa && (pos(c) < pb || (c == b && !before));
                let over_back = pos(c) < pa && (pos(c) > pb || (c == b && before));
                if self.lit(s, &e0, l) && ((out && over_fwd) || (!out && over_back)) && !q.val.contains_key(&(l as usize / 2)) {
                    // 逆向きの弧があれば真にし (裏返しの文字なら同じ列)、なければ下ろすだけ
                    if !(prev.len() + next.len() > 2 && self.link(s, t, q, v as usize, u as usize)) {
                        self.set(s, q, l ^ 1);
                    }
                }
            }
        }
        if prev.len() == 1 && next.len() == 1 {
            self.link(s, t, q, prev[0], next[0]);
        }
        // b の今の隣と a をつなぐ (巡回の形で、弧が 1 本ずつのとき)
        let list = if before { &t.inn[b] } else { &t.out[b] };
        self.rows(list.len());
        let nb: Vec<usize> = list.iter().filter(|&&k| self.lit(s, &e0, t.arcs[k as usize].2)).map(|&k| if before { t.arcs[k as usize].0 } else { t.arcs[k as usize].1 } as usize).filter(|&c| c != a).collect();
        if nb.len() == 1 {
            if before {
                self.link(s, t, q, nb[0], a);
            } else {
                self.link(s, t, q, a, nb[0]);
            }
        }
    }

    /// 真の弧の順に、足りない順番の列を後ろへ押す (弧を付け替えた後の節点から。境界で切る。閉路なら、列ごとに節点の数だけで止まる)
    fn replan<V: ChainView + ?Sized>(&self, s: &V, t: &Tour, q: &mut Part) {
        let n = t.node.len();
        let mut val: Vec<f64> = t.node.iter().map(|&j| self.at(s, q, j)).collect();
        let mut on = vec![true; n];
        let mut que: std::collections::VecDeque<usize> = {
            let mut o: Vec<usize> = (0..n).collect();
            o.sort_by(|&a, &b| val[a].total_cmp(&val[b]).then(a.cmp(&b)));
            o.into()
        };
        let mut cnt = vec![0usize; n];
        while let Some(u) = que.pop_front() {
            on[u] = false;
            self.rows(t.out[u].len());
            for &k in &t.out[u] {
                let (_, v, l, g) = t.arcs[k as usize];
                let v = v as usize;
                if val[v] < val[u] + g - 1e-9 && self.lit(s, q, l) && cnt[v] < n {
                    let j = t.node[v];
                    let mut z = (val[u] + g).min(s.up(j));
                    if s.prob().is_int[j] {
                        z = (z - 1e-9).ceil().min(s.up(j));
                    }
                    if z > val[v] + 1e-12 {
                        val[v] = z;
                        cnt[v] += 1;
                        if !on[v] {
                            on[v] = true;
                            que.push_back(v);
                        }
                    }
                }
            }
        }
        let mv: Mv = (0..n).filter(|&c| cnt[c] > 0 && !q.val.contains_key(&t.node[c])).map(|c| (t.node[c], val[c])).collect();
        if !mv.is_empty() && self.gain(s, q, &mv) > 0.0 {
            self.push(s, q, &mv);
        }
    }

    /// 違反行 `i` から、値の文字の順に試す。点数が正の手があれば返す
    pub(crate) fn propose<V: ChainView + ?Sized>(&mut self, s: &mut V, i: usize, max: usize) -> Option<Mv> {
        if s.row(i).is_empty() {
            return None;
        }
        for (z, c) in ['k', 'r', 't', 'v'].into_iter().enumerate() {
            if !self.mode.contains(c) || !self.afford() || (c == 't' && self.tour.is_none()) {
                continue;
            }
            self.tries[z] += 1;
            let m = match c {
                'k' => self.arm_k(s, i, max),
                'r' => self.arm_r(s, i, max),
                'v' => self.arm_v(s, i, max),
                _ => self.arm_t(s, i, max),
            };
            if m.is_some() {
                self.hits[z] += 1;
                return m;
            }
        }
        None
    }
}

/// 診断: 0-1 列を重ならない組 (元は係数のそろった「ちょうど 1 つ」・「高々 1 つ」の行) に分け、組ごとに今どれが 1 かを持つ (利用者の案 2026-12-31)。
/// `active` なら、0-1 の反転はどれも組の選択の付け替えになり、組の行はいつも満たされる。偽なら動きを変えず、組の行を破る手・直す手を数えるだけ
pub(crate) struct Grp {
    active: bool,
    /// 列 → 組 (なければ `u32::MAX`)
    pub of: Vec<u32>,
    pub mem: Vec<Vec<usize>>,
    pub exact: Vec<bool>,
    pub cur: Vec<Option<usize>>,
    pub is_row: Vec<bool>,
    /// 列を 0 にするときに代わりに 1 にする列 (最後に点数を付けたときの最良)
    partner: std::cell::RefCell<Vec<u32>>,
    rng: std::cell::Cell<u64>,
    /// 列の動き・組の行を破った動き・組の行を直した動き
    pub stat: [u64; 3],
}

impl Grp {
    /// `long`: 長い行から取る (偽なら乱数の順)
    pub(crate) fn new(p: &MipProblem, active: bool, long: bool, seed: u64) -> Self {
        let mut rows: Vec<usize> = (0..p.m)
            .filter(|&i| {
                let r = &p.rows[i];
                r.len() >= 2 && p.row_up[i] == r[0].1 && r[0].1 > 0.0 && (p.row_lo[i] == p.row_up[i] || p.row_lo[i] <= 0.0) && r.iter().all(|&(j, a)| a == r[0].1 && p.is_int[j] && p.col_lo[j] == 0.0 && (p.col_up[j] == 1.0 || p.col_up[j] == 0.0))
            })
            .collect();
        let g = Grp { active, of: vec![u32::MAX; p.n], mem: Vec::new(), exact: Vec::new(), cur: Vec::new(), is_row: vec![false; p.m], partner: std::cell::RefCell::new(vec![u32::MAX; p.n]), rng: std::cell::Cell::new(seed | 1), stat: [0; 3] };
        if long {
            rows.sort_by_key(|&i| (std::cmp::Reverse(p.rows[i].len()), i));
        } else {
            for k in (1..rows.len()).rev() {
                rows.swap(k, g.below(k + 1));
            }
        }
        let mut g = g;
        for i in rows {
            if p.rows[i].iter().any(|t| g.of[t.0] != u32::MAX) {
                continue;
            }
            let q = g.mem.len() as u32;
            p.rows[i].iter().for_each(|t| g.of[t.0] = q);
            g.mem.push(p.rows[i].iter().map(|t| t.0).collect());
            g.exact.push(p.row_lo[i] == p.row_up[i]);
            g.is_row[i] = true;
        }
        g.cur = vec![None; g.mem.len()];
        g
    }

    fn below(&self, k: usize) -> usize {
        let mut r = self.rng.get();
        r ^= r << 13;
        r ^= r >> 7;
        r ^= r << 17;
        self.rng.set(r);
        (r % k.max(1) as u64) as usize
    }

    /// 組の中で 1 にできる列を無作為に 1 つ (`except` 以外)
    fn pick(&self, up: &[f64], q: usize, except: usize) -> Option<usize> {
        let m = &self.mem[q];
        let s = self.below(m.len());
        (0..m.len()).map(|t| m[(s + t) % m.len()]).find(|&k| k != except && up[k] >= 1.0)
    }

    /// 点を組の形に合わせる
    pub(crate) fn settle(&mut self, x: &mut [f64], up: &[f64]) {
        if !self.active {
            return;
        }
        for q in 0..self.mem.len() {
            let on: Vec<usize> = self.mem[q].iter().copied().filter(|&j| x[j] > 0.5).collect();
            let c = match on.len() {
                0 if self.exact[q] => self.pick(up, q, usize::MAX),
                0 => None,
                n => Some(on[self.below(n)]),
            };
            self.mem[q].iter().for_each(|&j| x[j] = 0.0);
            if let Some(c) = c {
                x[c] = 1.0;
            }
            self.cur[q] = c;
        }
    }

    /// 組の列 `j` の反転の点数 (相手の列と一緒に)。組の外の列なら None
    pub(super) fn score(&self, s: &super::St, j: usize, d: f64) -> Option<f64> {
        let q = self.of[j];
        if !self.active || q == u32::MAX || d.abs() != 1.0 {
            return None;
        }
        let q = q as usize;
        let mut buf = Vec::new();
        if d > 0.0 {
            return self.cur[q].filter(|&k| k != j).map(|k| s.score_multi(&[(j, 1.0), (k, 0.0)], &mut buf));
        }
        if !self.exact[q] {
            return None;
        }
        // 代わりの列は、今の入れ替えの手 ([`super::swap`]) と同じ 4 本を見る
        let mut best: Option<(f64, usize)> = None;
        for _ in 0..4 {
            if let Some(k) = self.pick(&s.up, q, j) {
                let v = s.score_multi(&[(j, 0.0), (k, 1.0)], &mut buf);
                if best.is_none_or(|b| v > b.0) {
                    best = Some((v, k));
                }
            }
        }
        self.partner.borrow_mut()[j] = best.map_or(u32::MAX, |b| b.1 as u32);
        Some(best.map_or(f64::NEG_INFINITY, |b| b.0))
    }

    /// 相手の列の費用の変化
    pub(super) fn mate_cost(&self, s: &super::St, j: usize, d: f64) -> f64 {
        let q = self.of[j];
        if !self.active || q == u32::MAX {
            return 0.0;
        }
        if d > 0.0 {
            self.cur[q as usize].filter(|&k| k != j).map_or(0.0, |k| -s.p.cost[k])
        } else {
            let k = self.partner.borrow()[j];
            if self.exact[q as usize] && k != u32::MAX { s.p.cost[k as usize] } else { 0.0 }
        }
    }

    /// 列 `j` を動かした後に、組を保つために動かす列
    pub(super) fn mate(&mut self, x: &[f64], up: &[f64], j: usize) -> Option<(usize, f64)> {
        let q = self.of[j];
        if !self.active || q == u32::MAX {
            return None;
        }
        let q = q as usize;
        if x[j] > 0.5 {
            return self.cur[q].replace(j).filter(|&k| k != j).map(|k| (k, 0.0));
        }
        if self.cur[q] != Some(j) {
            return None;
        }
        self.cur[q] = None;
        if !self.exact[q] {
            return None;
        }
        let k = self.partner.borrow()[j] as usize;
        let k = if k < x.len() && k != j && up[k] >= 1.0 { Some(k) } else { self.pick(up, q, j) };
        // 代わりがなければ j に戻す
        Some((k.unwrap_or(j), 1.0))
    }

    /// 動きを数える (当てる前に呼ぶ)
    pub(super) fn note(&mut self, s: &super::St, j: usize, d: f64) {
        self.stat[0] += 1;
        let (mut br, mut fx) = (false, false);
        for &(r, b) in s.p.cols[j].iter().filter(|t| self.is_row[t.0]) {
            let (a, c) = (s.viol_at(r, s.act[r]), s.viol_at(r, s.act[r] + b * d));
            br |= c > a + 1e-12;
            fx |= c < a - 1e-12;
        }
        self.stat[1] += u64::from(br);
        self.stat[2] += u64::from(fx);
    }
}

/// 1 走の結果: (良くなった最後の解の目的値, それまでの手間, 最初に良くなるまでの手間, 使った手間, 秒, 試し・当て, 解)
struct Run {
    obj: f64,
    at: u64,
    first: u64,
    work: u64,
    secs: f64,
    tries: [u64; 4],
    hits: [u64; 4],
    viol: usize,
    x: Option<Vec<f64>>,
    gstat: [u64; 3],
}

/// 診断の本体。`q` の空間で点を集め、腕ごとに同じ手間 `w` で回して `CHAINCNT` の行 (JSON) を標準エラーに出す
pub(crate) fn count(p: &MipProblem, inc: Option<&[f64]>, w: f64, seed: u64) {
    use std::cell::RefCell;
    use std::time::{Duration, Instant};
    let w = w as u64;
    let tour = super::super::mtz::ls_tour(p).map(std::sync::Arc::new);
    let mut bin: Vec<bool> = (0..p.n).map(|j| p.is_int[j] && p.col_lo[j] == 0.0 && p.col_up[j] == 1.0).collect();
    for a in tour.iter().flat_map(|t| &t.arcs) {
        let j = a.2 as usize / 2;
        bin[j] = p.col_lo[j] == 0.0 && p.col_up[j] == 1.0;
    }
    let bin = std::sync::Arc::new(bin);
    let g = std::sync::Arc::new(CliqueGraph::build_with(p.n, &p.rows, &p.row_lo, &p.row_up, &bin, &p.col_lo, &p.col_up, &p.conflict_edges));
    let run = |x: Option<&[f64]>, infeas: bool, mode: &str, grp: Option<(bool, bool)>, cap: u64, sd: u64, sols: Option<&RefCell<Vec<Vec<f64>>>>| -> Run {
        let mut lm = super::LocalMip::new(p, &p.col_lo, &p.col_up, sd, true).expect("Local-MIP を作れない");
        lm.s.grp = grp.map(|(active, long)| Box::new(Grp::new(p, active, long, seed ^ 0x51ED)));
        if x.is_none() {
            lm.s.reset();
        }
        if let Some(x) = x {
            if infeas { lm.set_start(x); } else { lm.inject(x); }
        }
        let z0 = lm.best_obj;
        lm.ej = Some(Box::new(Ej { kern: KERN.with(|c| c.borrow().clone()), ..Ej::new(mode, Some(g.clone()), tour.clone(), bin.clone(), cap) }));
        let hist: RefCell<Vec<(u64, f64)>> = RefCell::default();
        let on = |x: &[f64]| {
            hist.borrow_mut().push((super::EJ_WORK.with(|c| c.get()), p.objective(x)));
            if let Some(v) = sols { v.borrow_mut().push(x.to_vec()); }
        };
        let t = Instant::now();
        // 壁時計は安全網だけ (連続の列の LP は手間に入らない)
        lm.run_to_net(t + Duration::from_secs(60), None, None, None, &on);
        let secs = t.elapsed().as_secs_f64();
        let h = hist.into_inner();
        let e = lm.ej.take().unwrap();
        let better: Vec<&(u64, f64)> = h.iter().filter(|t| !z0.is_finite() || t.1 - p.offset < z0 - 1e-6 * z0.abs().max(1.0)).collect();
        let last = better.iter().min_by(|a, b| a.1.total_cmp(&b.1));
        Run { obj: last.map_or(f64::NAN, |t| t.1), at: last.map_or(0, |t| t.0), first: better.first().map_or(0, |t| t.0), work: lm.s.col_work.get() + lm.s.lift_work + e.own.get(), secs, tries: e.tries, hits: e.hits, viol: lm.point().1, x: Some(lm.s.x.clone()), gstat: lm.s.grp.as_ref().map_or([0; 3], |g| g.stat) }
    };
    let num = |v: f64| if v.is_finite() { format!("{v:.10e}") } else { "null".into() };
    eprintln!("CHAINCNT {{\"kind\":\"prob\",\"n\":{},\"m\":{},\"cliques\":{},\"tour_nodes\":{},\"tour_arcs\":{}}}", p.n, p.m, g.long_rows().len(), tour.as_ref().map_or(0, |t| t.node.len()), tour.as_ref().map_or(0, |t| t.arcs.len()));
    let part = env_str!("ENOMOTO_MIP_DEBUG_CHAINCNT_PART").unwrap_or("lf");
    if part.contains('s') || part.contains('E') {
        // 整数の核のベクトル (analysis/kerncnt_20261231): `s` 構造だけ (根の前)、`E` 時間切れの終わりの解から b・b2・k・v
        let k = std::sync::Arc::new(super::kern::Kern::new(p, seed));
        eprintln!("CHAINCNT {{\"kind\":\"kern\",\"n\":{},\"nint\":{},{}}}", p.n, p.is_int.iter().filter(|b| **b).count(), k.stat);
        let Some(x) = inc.filter(|x| part.contains('E') && p.is_feasible(x, 1e-6)) else { return };
        let z = p.objective(x);
        eprintln!("CHAINCNT {{\"kind\":\"direct\",\"z0\":{},{}}}", num(z), k.direct(p, x));
        KERN.with(|c| *c.borrow_mut() = Some(k.clone()));
        for sd in 1..=5u64 {
            for (a, m, o) in [("b", "", 0), ("k", "k", 0), ("v", "v", 0), ("b2", "", 100)] {
                if a == "v" && k.vec.is_empty() {
                    continue;
                }
                let r = run(Some(x), false, m, None, w, seed ^ (sd + o).wrapping_mul(0x9E37_79B9_7F4A_7C15), None);
                eprintln!("CHAINCNT {{\"kind\":\"end300\",\"z0\":{},\"seed\":{sd},\"arm\":\"{a}\",\"obj\":{},\"at\":{},\"work\":{},\"secs\":{:.3},\"tries\":{:?},\"hits\":{:?}}}", num(z), num(r.obj), r.at, r.work, r.secs, r.tries, r.hits);
            }
        }
        return;
    }
    if part.contains('f') || part.contains('h') {
        let arms: [(&str, bool, bool, bool); 5] = [("f0", false, false, false), ("f3", false, false, false), ("f1", true, false, false), ("f1x", true, false, true), ("f2", false, true, false)];
        // `h`: 今の FJ と F3 だけ
        let arms = arms.into_iter().filter(|t| if part.contains('h') { t.0 == "f0" || t.0 == "f3" } else { t.0 != "f3" });
        let grp = |a: &str, sd: u64| (a == "f3").then(|| Grp::new(p, true, true, seed ^ sd.wrapping_mul(0x51ED)));
        for sd in 1..=5u64 {
            let sd0 = seed ^ sd.wrapping_mul(0x9E37_79B9_7F4A_7C15);
            for (a, chain, ej, free) in arms.clone().filter(|t| t.0 != "f1x" || part.contains('x')) {
                let mk = || Box::new(FjDiag { chain, ej: ej.then(|| Ej::new("k", Some(g.clone()), None, bin.clone(), u64::MAX)), free, grp: grp(a, sd), cap: w, least: usize::MAX, ..Default::default() });
                FJD.with(|c| *c.borrow_mut() = Some(mk()));
                let t = Instant::now();
                let (mut k, mut z) = (0u64, f64::INFINITY);
                while t.elapsed().as_secs_f64() < 60.0 && FJD.with(|c| c.borrow().as_ref().is_some_and(|d| d.total() < w)) {
                    if let Some(x) = super::super::fj::fj2_search(p, &p.col_lo, &p.col_up, 60.0, sd0.wrapping_add(k.wrapping_mul(0xD1B5_4A32_D192_ED03)), None) {
                        z = z.min(p.objective(&x));
                    }
                    k += 1;
                }
                let d = FJD.with(|c| c.borrow_mut().take()).unwrap();
                eprintln!("CHAINCNT {{\"kind\":\"fj\",\"seed\":{sd},\"arm\":\"{a}\",\"obj\":{},\"first\":{},\"jump\":{},\"chain\":{},\"least\":{},\"tries\":{},\"ok\":{},\"locals\":{},\"calls\":{k},\"steps\":{},\"pair\":{:?},\"secs\":{:.3}}}", num(z), d.first.map_or("null".into(), |f| format!("[{},{}]", f.0, f.1)), d.jump, d.ch, d.least, d.tries, d.ok, d.locals, d.steps, d.pair, t.elapsed().as_secs_f64());
            }
        }
        // 今の混ぜ方 (FJ と Local-MIP の交互、5 秒) に入れたとき
        for sd in 1..=3u64 {
            for (a, chain, ej, free) in arms.clone().filter(|t| t.0 != "f1x") {
                FJD.with(|c| *c.borrow_mut() = Some(Box::new(FjDiag { chain, ej: ej.then(|| Ej::new("k", Some(g.clone()), None, bin.clone(), u64::MAX)), free, grp: grp(a, sd), cap: u64::MAX, least: usize::MAX, ..Default::default() })));
                let t = Instant::now();
                let first: std::cell::Cell<f64> = std::cell::Cell::new(f64::NAN);
                let on = |_: &[f64]| if first.get().is_nan() { first.set(t.elapsed().as_secs_f64()) };
                let r = super::super::heuristics::fj_lmip_mix(p, &p.col_lo, &p.col_up, 5.0, seed ^ sd.wrapping_mul(0x9E37_79B9_7F4A_7C15), &std::sync::atomic::AtomicBool::new(false), &on);
                let d = FJD.with(|c| c.borrow_mut().take());
                eprintln!("CHAINCNT {{\"kind\":\"mix\",\"seed\":{sd},\"arm\":\"{a}\",\"obj\":{},\"first\":{},\"tries\":{},\"ok\":{},\"secs\":{:.3}}}", num(r.as_ref().map_or(f64::NAN, |x| p.objective(x))), num(first.get()), d.as_ref().map_or(0, |d| d.tries), d.as_ref().map_or(0, |d| d.ok), t.elapsed().as_secs_f64());
            }
        }
    }
    if !part.contains('l') && !part.contains('g') {
        return;
    }
    let sols: RefCell<Vec<Vec<f64>>> = RefCell::default();
    let r0 = run(None, true, "", None, 10 * w, seed, Some(&sols));
    let sols = sols.into_inner();
    let mut pts: Vec<(&str, bool, Vec<f64>)> = Vec::new();
    for (nm, k) in [("first", 0), ("mid", sols.len() / 2), ("last", sols.len().wrapping_sub(1))] {
        if k < sols.len() && !pts.iter().any(|t| t.2 == sols[k]) {
            pts.push((nm, false, sols[k].clone()));
        }
    }
    if let Some(x) = inc.filter(|x| p.is_feasible(x, 1e-6)) {
        pts.push(("final", false, x.to_vec()));
    }
    if sols.is_empty() {
        pts.push(("viol", true, r0.x.clone().unwrap()));
    }
    if part.contains('g') {
        // 組の状態を持つ形: `b` 今の形 (数えるだけ)、`gl` 長い行から取った組、`gr` 乱数の順に取った組
        let g0 = Grp::new(p, true, true, seed);
        let nz = |i: usize| p.rows[i].len();
        let all: usize = (0..p.m).map(nz).sum();
        eprintln!("CHAINCNT {{\"kind\":\"grpprob\",\"groups\":{},\"cols\":{},\"bins\":{},\"rows\":{},\"nnz\":{},\"gnnz\":{}}}", g0.mem.len(), g0.of.iter().filter(|q| **q != u32::MAX).count(), bin.iter().filter(|b| **b).count(), p.m, all, (0..p.m).filter(|&i| g0.is_row[i]).map(nz).sum::<usize>());
        let start: Vec<(&str, bool, Option<&Vec<f64>>)> = std::iter::once(("start", true, None)).chain(pts.iter().map(|t| (t.0, t.1, Some(&t.2)))).collect();
        for (nm, infeas, x) in start {
            let z = x.filter(|_| !infeas).map_or(f64::NAN, |x| p.objective(x));
            for sd in 1..=3u64 {
                for (a, active, long) in [("b", false, true), ("gl", true, true), ("gr", true, false)] {
                    let r = run(x.map(|x| x.as_slice()), infeas, "", Some((active, long)), w, seed ^ sd.wrapping_mul(0x9E37_79B9_7F4A_7C15), None);
                    eprintln!("CHAINCNT {{\"kind\":\"grp\",\"pt\":\"{nm}\",\"z0\":{},\"seed\":{sd},\"arm\":\"{a}\",\"obj\":{},\"at\":{},\"first\":{},\"work\":{},\"secs\":{:.3},\"stat\":{:?},\"viol\":{}}}", num(z), num(r.obj), r.at, r.first, r.work, r.secs, r.gstat, r.viol);
                }
            }
        }
    }
    if !part.contains('l') {
        return;
    }
    let arms: Vec<&str> = ["b", "k", "r", "t"].into_iter().filter(|&a| a != "t" || tour.is_some()).collect();
    for (nm, infeas, x) in &pts {
        let z = if *infeas { f64::NAN } else { p.objective(x) };
        for sd in 1..=3u64 {
            for &a in &arms {
                let r = run(Some(x), *infeas, if a == "b" { "" } else { a }, None, w, seed ^ sd.wrapping_mul(0x9E37_79B9_7F4A_7C15), None);
                eprintln!(
                    "CHAINCNT {{\"kind\":\"run\",\"pt\":\"{nm}\",\"z0\":{},\"seed\":{sd},\"arm\":\"{a}\",\"obj\":{},\"at\":{},\"first\":{},\"work\":{},\"secs\":{:.3},\"tries\":{:?},\"hits\":{:?},\"viol\":{}}}",
                    num(z), num(r.obj), r.at, r.first, r.work, r.secs, r.tries, r.hits, r.viol
                );
            }
        }
    }
}
