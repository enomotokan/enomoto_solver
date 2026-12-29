//! 試作 `ENOMOTO_MIP_CYCRULE` (既定は切。HEAD5 経由の利用者の承認、記録と証明は analysis/cycrule_20261229): 差分制約の輪の伝播。
//!
//! 行 `a u − a v + Σ c y ≤ b` を、辺 u → v (`v − u ≥ (残りの最小 − b) / a`) とみる。使える辺だけで長さの和が正の輪ができたら矛盾、
//! 道 v ⇝ u があって辺 u → v を閉じると正になるなら、その辺の決まっていない文字は偽。v の境界を 1 つずつ動かさずに気づく。
//!
//! - 輪の辺の行を 1/a 倍して足すと v が消え、文字だけの正しい行 (輪の行) になる。矛盾・固定・説明は全部この 1 本を
//!   [`super::domain::Domain::tighten_le_row`] で伝播して出す。ここの検出は「どの行を足すか」を選ぶだけなので、ここの丸めや値のずれは
//!   出し損ねになるだけで、誤りにはならない。
//! - 可能性の値 π (使っている辺の全部で π(v) ≥ π(u) + 長さ。Cotton & Maler 2006) を持ち、辺が増えたときだけ、その先の π を上げる。
//!   後戻りでは辺の長さを戻すだけ (π は辺が減っても正しい)。
//! - 文字は、輪の節点でない列の境界 (0-1 の列に限らない)。1 本の行に何個あってもよく、決まるにつれて辺が伸びる。
//! - 辺は、長さが問題の始めの境界から分かる `lb(v) − ub(u)` を越えるときだけ使う (越えない辺は何も新しく言わない)。
//!
//! 診断 `ENOMOTO_MIP_CYCRULE_DIAG`: 道筋を変えずに、輪で出るはずの矛盾・固定と、輪に沿って境界が何度も動く手間を数える。
use super::problem::MipProblem;
use super::solvestate::RowsKey;
use std::sync::atomic::{AtomicU64, Ordering::Relaxed};
use std::sync::Arc;

/// 0 切、1 伝播する、2 診断 (数えるだけ)
pub(crate) fn mode() -> u8 {
    static V: std::sync::OnceLock<u8> = std::sync::OnceLock::new();
    *V.get_or_init(|| {
        let on = |v: Option<&str>| v.is_some_and(|v| v != "0" && v != "off");
        if on(env_str!("ENOMOTO_MIP_CYCRULE_DIAG")) {
            2
        } else {
            u8::from(on(env_str!("ENOMOTO_MIP_CYCRULE")))
        }
    })
}

/// 長さは 2^-20 の刻みの整数で持つ (切り捨て)。和が正確なので、可能性の値の更新が必ず終わる
const SCALE: f64 = 1048576.0;
/// 使わない辺の長さ
const NEG: i64 = i64::MIN / 4;
/// 長さの和 (1 本の長さが 1e18 までありうるので、64 ビットでは 10 本ほどであふれる)
type Sum = i128;
/// 届かない
const FAR: Sum = Sum::MIN / 4;

fn fix(v: f64) -> i64 {
    if v < -1e12 {
        NEG
    } else {
        (v.min(1e12) * SCALE).floor() as i64
    }
}

#[derive(Debug)]
pub(crate) struct Edge {
    pub(crate) u: u32,
    pub(crate) v: u32,
    /// 行と、≤ の側か (偽なら ≥ の側の符号を変えたもの)
    pub(crate) row: u32,
    pub(crate) le: bool,
    /// u の係数 (符号をそろえた正の値)
    a: f64,
    /// 右辺 − 節点の列・固定の列の最小の寄与 (u・v を除く)
    b: f64,
    /// 長さがこれを越えたら使う
    red: i64,
    /// 文字 1 つで伸びうる長さの最大
    jump: i64,
}

/// 同じ行の同じ側から出た辺の組 (文字の並びが同じ。組の中の辺の数は行の長さ以下)
#[derive(Debug)]
struct Group {
    /// 文字の並び ([`Data::lits`]) の範囲
    lits: (u32, u32),
    /// 辺の番号の範囲
    edges: (u32, u32),
}

pub(crate) struct Data {
    /// 節点 → 列
    pub(crate) node: Vec<u32>,
    pub(crate) edges: Vec<Edge>,
    /// (列, 符号をそろえた係数)
    lits: Vec<(u32, f64)>,
    groups: Vec<Group>,
    out: Vec<Vec<u32>>,
    inn: Vec<Vec<u32>>,
    /// 列 → 文字として入る組 (辺ごとに持つと、行の長さの 2 乗になる)
    of_col: super::listmap::ListMap,
    /// 列が節点か・行が辺の行か (診断)
    pub(crate) is_node: Vec<bool>,
    pub(crate) edge_row: Vec<bool>,
    /// 強連結成分の数 (診断)
    pub(crate) comps: usize,
}

static CACHE: crate::solve_id::Slots<Option<(RowsKey, Option<Arc<Data>>)>> = crate::solve_id::Slots::new(|| None);

/// 求解の始めに作り置きを捨てる ([`super::solvestate`])
pub(crate) fn clear() -> bool {
    CACHE.lock().unwrap().take().is_some()
}

/// 問題 `p` の辺 (輪になりうるものがなければ `None`)。同じ問題なら作り置きを返す
pub(crate) fn data(p: &MipProblem) -> Option<Arc<Data>> {
    if let Some((k, d)) = CACHE.lock().unwrap().as_ref() {
        if k.is(p) {
            return d.clone();
        }
    }
    let d = detect(p).map(Arc::new);
    *CACHE.lock().unwrap() = Some((RowsKey::of(p), d.clone()));
    d
}

pub(crate) fn unit_col(p: &MipProblem, j: usize) -> bool {
    p.col_lo[j] >= 0.0 && p.col_up[j] <= 1.0
}

fn detect(p: &MipProblem) -> Option<Data> {
    let mut edges: Vec<Edge> = Vec::new();
    let mut lits: Vec<(u32, f64)> = Vec::new();
    let mut maxlen: Vec<i64> = Vec::new();
    let mut work = 0u64;
    let mut cs: Vec<(usize, f64)> = Vec::new();
    for i in 0..p.m {
        let r = &p.rows[i];
        work += r.len() as u64;
        cs.clear();
        cs.extend(r.iter().copied().filter(|e| !unit_col(p, e.0)));
        let np = cs.iter().filter(|e| e.1 > 0.0).count();
        // 対の数が行の長さ以下の行だけ (手間が非零の数に比例する。[`super::mtz`] と同じ)
        if np == 0 || np == cs.len() || np * (cs.len() - np) > r.len() {
            continue;
        }
        for (le, s, b) in [(true, 1.0, p.row_up[i]), (false, -1.0, -p.row_lo[i])] {
            if !b.is_finite() {
                continue;
            }
            // 残りの列の最大の寄与 (無限の数と有限の和)
            let mx = |j: usize, c: f64| if c > 0.0 { c * p.col_up[j] } else { c * p.col_lo[j] };
            let (mut inf, mut fin) = (0usize, 0.0f64);
            for &(j, c) in r {
                let m = mx(j, s * c);
                if m.is_finite() {
                    fin += m;
                } else {
                    inf += 1;
                }
            }
            for &(u, cu) in &cs {
                if s * cu <= 0.0 {
                    continue;
                }
                for &(v, cv) in &cs {
                    if cv != -cu {
                        continue;
                    }
                    let (mu, mv) = (mx(u, s * cu), mx(v, s * cv));
                    let a = cu.abs();
                    let left = inf - usize::from(!mu.is_finite()) - usize::from(!mv.is_finite());
                    let ml = if left > 0 { fix(f64::INFINITY) } else { fix((fin - if mu.is_finite() { mu } else { 0.0 } - if mv.is_finite() { mv } else { 0.0 } - b) / a) };
                    let red = fix(p.col_lo[v] - p.col_up[u]) + 1;
                    if ml > red {
                        edges.push(Edge { u: u as u32, v: v as u32, row: i as u32, le, a, b, red, jump: 0 });
                        maxlen.push(ml);
                    }
                }
            }
        }
    }
    // 診断では手間の時計を進めない (道筋を変えない)
    if mode() == 1 {
        crate::ticks::add(crate::ticks::PROP, work);
    }
    if edges.is_empty() {
        return None;
    }
    // 節点の番号 (列の番号から)
    let mut id = vec![u32::MAX; p.n];
    let mut node: Vec<u32> = Vec::new();
    for e in &mut edges {
        for q in [&mut e.u, &mut e.v] {
            let j = *q as usize;
            if id[j] == u32::MAX {
                id[j] = node.len() as u32;
                node.push(j as u32);
            }
            *q = id[j];
        }
    }
    // 2 点以上の強連結成分の中の辺だけ残し、最大の長さでも正の輪がない成分は捨てる
    let comp = {
        let mut adj = vec![Vec::new(); node.len()];
        edges.iter().for_each(|e| adj[e.u as usize].push(e.v));
        super::mtz::scc(&adj)
    };
    let nc = comp.iter().max().map_or(0, |&c| c as usize + 1);
    let mut by: Vec<Vec<u32>> = vec![Vec::new(); nc];
    for (k, e) in edges.iter().enumerate() {
        if comp[e.u as usize] == comp[e.v as usize] {
            by[comp[e.u as usize] as usize].push(k as u32);
        }
    }
    let mut size = vec![0u32; nc];
    comp.iter().for_each(|&c| size[c as usize] += 1);
    let mut keep = vec![false; edges.len()];
    let mut comps = 0usize;
    let mut pi: Vec<Sum> = vec![0; node.len()];
    let mut par = vec![u32::MAX; node.len()];
    for (c, ks) in by.iter().enumerate() {
        if !ks.is_empty() && positive_cycle(&edges, &maxlen, ks, size[c] as usize, &mut pi, &mut par) {
            comps += 1;
            ks.iter().for_each(|&k| keep[k as usize] = true);
        }
    }
    if comps == 0 {
        return None;
    }
    let mut k = 0;
    edges.retain(|_| {
        k += 1;
        keep[k - 1]
    });
    // 文字の並び: 輪の節点でない列は今の境界で、節点の列は問題の境界で見積もる (途中の v の境界を混ぜない)
    let mut on = vec![false; p.n];
    for e in &edges {
        on[node[e.u as usize] as usize] = true;
        on[node[e.v as usize] as usize] = true;
    }
    // 組ごとに、節点・固定の列の最小の寄与の和 (無限の数と有限の和) を 1 度だけ作り、辺ごとに u・v の分を引く
    let low = |j: usize, c: f64| if c > 0.0 { c * p.col_lo[j] } else { c * p.col_up[j] };
    let other = |j: usize| on[j] || p.col_lo[j] >= p.col_up[j];
    let mut groups: Vec<Group> = Vec::new();
    let mut last = (u32::MAX, true);
    let (mut inf, mut fin, mut jump) = (0usize, 0.0f64, 0.0f64);
    let mut kept: Vec<Edge> = Vec::with_capacity(edges.len());
    for mut e in edges {
        let s = if e.le { 1.0 } else { -1.0 };
        if last != (e.row, e.le) {
            last = (e.row, e.le);
            (inf, fin, jump) = (0, 0.0, 0.0);
            let l0 = lits.len() as u32;
            for &(j, c) in &p.rows[e.row as usize] {
                if other(j) {
                    let m = low(j, s * c);
                    if m.is_finite() {
                        fin += m;
                    } else {
                        inf += 1;
                    }
                } else {
                    lits.push((j as u32, s * c));
                    jump = jump.max(c.abs() * (p.col_up[j] - p.col_lo[j]));
                }
            }
            groups.push(Group { lits: (l0, lits.len() as u32), edges: (kept.len() as u32, kept.len() as u32) });
        }
        let (mu, mv) = (low(node[e.u as usize] as usize, e.a), low(node[e.v as usize] as usize, -e.a));
        if inf > usize::from(!mu.is_finite()) + usize::from(!mv.is_finite()) {
            continue;
        }
        e.b -= fin - if mu.is_finite() { mu } else { 0.0 } - if mv.is_finite() { mv } else { 0.0 };
        e.jump = fix(jump / e.a) + 1;
        kept.push(e);
        groups.last_mut().unwrap().edges.1 = kept.len() as u32;
    }
    let edges = kept;
    let (mut out, mut inn) = (vec![Vec::new(); node.len()], vec![Vec::new(); node.len()]);
    let mut of_col = super::listmap::ListMap::new(p.n);
    let (mut is_node, mut edge_row) = (vec![false; p.n], vec![false; p.m]);
    for (k, e) in edges.iter().enumerate() {
        out[e.u as usize].push(k as u32);
        inn[e.v as usize].push(k as u32);
        is_node[node[e.u as usize] as usize] = true;
        is_node[node[e.v as usize] as usize] = true;
        edge_row[e.row as usize] = true;
    }
    for (g, w) in groups.iter().enumerate().filter(|x| x.1.edges.0 < x.1.edges.1) {
        for &(j, _) in &lits[w.lits.0 as usize..w.lits.1 as usize] {
            of_col.push(j as usize, g as u32);
        }
    }
    Some(Data { node, edges, lits, groups, out, inn, of_col, is_node, edge_row, comps })
}

/// 辺 `ks` (1 つの強連結成分) に、長さ `len` の和が正の輪があるか (Bellman–Ford の最長路。親の輪が見えたら終わる)。
/// 前の回から変わった節点から出る辺だけを見る
fn positive_cycle(edges: &[Edge], len: &[i64], ks: &[u32], n: usize, pi: &mut [Sum], par: &mut [u32]) -> bool {
    let mut out: crate::fixhash::HashMap<u32, Vec<u32>> = Default::default();
    ks.iter().for_each(|&k| out.entry(edges[k as usize].u).or_default().push(k));
    let mut cur: Vec<u32> = Vec::new();
    ks.iter().for_each(|&k| if cur.last() != Some(&edges[k as usize].u) { cur.push(edges[k as usize].u) });
    cur.sort_unstable();
    cur.dedup();
    for round in 0..=n {
        let mut nx: Vec<u32> = Vec::new();
        for &x in &cur {
            for &k in out.get(&x).map_or(&[][..], |v| v) {
                let v = edges[k as usize].v;
                let t = pi[x as usize] + Sum::from(len[k as usize]);
                if t > pi[v as usize] {
                    pi[v as usize] = t;
                    par[v as usize] = k;
                    nx.push(v);
                }
            }
        }
        if nx.is_empty() {
            return false;
        }
        nx.sort_unstable();
        nx.dedup();
        cur = nx;
        // 親をたどって輪があるか (輪は正の輪)。2 の冪の回だけ見る
        if round & (round + 1) == 0 || round == n {
            let mut seen: crate::fixhash::HashMap<u32, u32> = Default::default();
            for &k in ks {
                let mut v = edges[k as usize].v;
                while par[v as usize] != u32::MAX && !seen.contains_key(&v) {
                    seen.insert(v, k);
                    v = edges[par[v as usize] as usize].u;
                }
                if par[v as usize] != u32::MAX && seen.get(&v) == Some(&k) {
                    // `k` から始めた道が自分に戻った
                    return true;
                }
                seen.entry(v).or_insert(u32::MAX);
            }
        }
    }
    true
}

/// 1 つの始点からの最長路 (使っている辺だけ)
#[derive(Clone, Default)]
struct Dist {
    d: Vec<Sum>,
    par: Vec<u32>,
    list: Vec<u32>,
}

impl Dist {
    fn new(n: usize) -> Self {
        Dist { d: vec![FAR; n], par: vec![u32::MAX; n], list: Vec::new() }
    }
    fn clear(&mut self) {
        for &v in &self.list {
            self.d[v as usize] = FAR;
            self.par[v as usize] = u32::MAX;
        }
        self.list.clear();
    }
}

/// [`State::next`] が返すもの: 輪の辺の番号 (足す行)
pub(crate) enum Step {
    /// 正の輪 (使っている辺だけ)
    Conflict(Vec<u32>),
    /// 閉じると正になりうる輪
    Fix(Vec<u32>),
    /// 手間が行の伝播に追いついた (続きは後で)
    Pause,
    Done,
}

#[derive(Clone)]
pub(crate) struct State {
    pub(crate) data: Arc<Data>,
    /// 辺の今の長さと、使っているか
    len: Vec<i64>,
    act: Vec<bool>,
    pi: Vec<Sum>,
    /// (記録の長さ, 辺, 前の長さ, 前に使っていたか)
    log: Vec<(u32, u32, i64, bool)>,
    /// 境界が変わって、長さを調べ直す列
    pending: Vec<u32>,
    pend_mark: Vec<bool>,
    /// 調べ直す組 (まだ見ていないもの)
    todo: Vec<u32>,
    /// 見ている途中の組 (番号, 次の辺, 文字の最小の寄与の和)
    grp: Option<(u32, u32, f64)>,
    /// 今の辺で閉じうる辺 (前から順に返す)
    cand: Vec<u32>,
    /// 今の辺 (`cand` の輪が通る辺)
    cur: u32,
    fwd: Dist,
    bwd: Dist,
    /// 手間 (読んだ項・辺の数)
    pub(crate) work: u64,
    /// これまでの行の伝播の手間。輪の手間 `work` がこれを越えたら、行の側が追いつくまで休む (合わせて 2 倍までに収まり、行の伝播を待たせない)
    pub(crate) grant: u64,
    /// 今の伝播で `grant` に足し終えた手間
    pub(crate) mark: usize,
    /// 成果 ÷ 手間 (行の伝播, 輪)。古い分は半分ずつ忘れる。成果は矛盾と、節点でない列の締め (節点の列は輪が動かさないので両方で数えない)
    gain: [f64; 2],
    cost: [f64; 2],
    /// 手間の合計がこれを越えたら、成果と手間を半分にする
    window: f64,
    /// ここまでに見た輪の手間
    seen: u64,
    /// 始めの一巡で残っている組の数 (内訳の数え)
    first: usize,
    /// 手間の内訳: 始めの一巡の長さの計算、差分の長さの計算、道の探索、輪の行作り
    pub(crate) split: [u64; 4],
    /// 輪の行 (記録の長さ, 行, 右辺)。変更の理由と矛盾の説明に使い、後戻りで捨てる
    pub(crate) rows: Vec<(u32, Arc<(Vec<(usize, f64)>, f64)>)>,
    pub(crate) sh: Option<Box<Shadow>>,
}

/// 診断の写し
#[derive(Clone, Default)]
pub(crate) struct Shadow {
    /// 輪で出るはずの締め (列, 上限か, 値)
    pub(crate) fixes: Vec<(u32, bool, f64)>,
    /// 輪で出るはずの矛盾の節の長さと、そのときの記録の長さ
    pub(crate) conf: Option<(usize, usize)>,
    /// 行ごとの、最後に走査した伝播の番号
    pub(crate) row_at: Vec<u64>,
    pub(crate) call: u64,
    pub(crate) rescan: u64,
}

impl State {
    pub(crate) fn new(p: &MipProblem, data: Arc<Data>) -> Self {
        let (n, m) = (data.node.len(), data.edges.len());
        State {
            len: vec![NEG; m],
            act: vec![false; m],
            pi: vec![0; n],
            log: Vec::new(),
            pending: Vec::new(),
            pend_mark: vec![false; p.n],
            todo: (0..data.groups.len() as u32).rev().collect(),
            grp: None,
            cand: Vec::new(),
            cur: 0,
            fwd: Dist::new(n),
            bwd: Dist::new(n),
            work: 0,
            // 診断は全部を数える
            grant: if mode() == 2 { u64::MAX / 2 } else { 0 },
            mark: 0,
            gain: [0.0; 2],
            // 始めに伝播 1 回の手間の上限の分を持たせる (0 から始めると、小さい問題で輪を見つける前に休む)
            cost: [super::domain::prop_limit(p) as f64, 0.0],
            window: 4.0 * super::domain::prop_limit(p) as f64,
            seen: 0,
            first: data.groups.len(),
            split: [0; 4],
            rows: Vec::new(),
            sh: (mode() == 2).then(|| Box::new(Shadow { row_at: vec![0; p.m], ..Default::default() })),
            data,
        }
    }

    /// 行の伝播の手間 `w` を足す
    pub(crate) fn earn(&mut self, w: u64) {
        self.cost[0] += w as f64;
        self.grant = self.grant.saturating_add(w);
    }

    /// 成果を足す (`k` は 0 行、1 輪)
    pub(crate) fn found(&mut self, k: usize, n: u64) {
        self.gain[k] += n as f64;
    }

    /// 輪が今使ってよい手間: 行の伝播の手間 × max(1, √(成果の比))。成果 ÷ 手間が行の伝播とつりあう所まで使う。
    /// 成果が出ていない間も行の伝播と同じ手間までは試すので、あとで効き始めれば戻る
    pub(crate) fn settle(&mut self) {
        if self.grant >= u64::MAX / 2 {
            return;
        }
        self.cost[1] += (self.work - self.seen) as f64;
        self.seen = self.work;
        let m = if tunable!("ENOMOTO_T_CYC_ADAPT", 1u8, u8) == 0 { 1.0 } else { ((self.gain[1] + 1.0) / (self.gain[0] + 1.0)).sqrt().max(1.0) };
        let room = self.cost[0] * m - self.cost[1];
        self.grant = if room < 0.0 { self.work - 1 } else { self.work + room as u64 };
        if self.cost[0] + self.cost[1] > self.window {
            for v in self.gain.iter_mut().chain(&mut self.cost) {
                *v *= 0.5;
            }
        }
    }

    #[inline]
    pub(crate) fn note(&mut self, j: usize) {
        if !self.pend_mark[j] && !self.data.of_col.get(j).is_empty() {
            self.pend_mark[j] = true;
            self.pending.push(j as u32);
        }
    }

    pub(crate) fn idle(&self) -> bool {
        self.pending.is_empty() && self.todo.is_empty() && self.grp.is_none() && self.cand.is_empty()
    }

    /// 記録を `pos` まで戻したとき: 辺の長さと輪の行を戻す
    pub(crate) fn backtrack(&mut self, pos: usize) {
        while let Some(&(at, e, l, a)) = self.log.last() {
            if at as usize <= pos {
                break;
            }
            self.len[e as usize] = l;
            self.act[e as usize] = a;
            self.log.pop();
        }
        while self.rows.last().is_some_and(|r| r.0 as usize >= pos) {
            self.rows.pop();
        }
        // 待ちの列・組は残す (調べ直しは今の境界から計算し直すので、いつでも正しい)。途中の組は和が古いので始めから見直す
        if let Some((g, ..)) = self.grp.take() {
            self.todo.push(g);
        }
        self.cand.clear();
    }

    pub(crate) fn commit(&mut self) {
        self.log.clear();
        self.rows.clear();
    }

    /// 次に足す輪。`at` は記録の長さ
    pub(crate) fn next(&mut self, lo: &[f64], up: &[f64], at: usize) -> Step {
        let data = self.data.clone();
        loop {
            if self.work > self.grant {
                return Step::Pause;
            }
            if let Some(f) = self.cand.pop() {
                return Step::Fix(self.cycle(&data, f));
            }
            let Some((g, e, r)) = self.grp else {
                let Some(g) = self.todo.pop() else {
                    let Some(j) = self.pending.pop() else { return Step::Done };
                    self.pend_mark[j as usize] = false;
                    self.todo.extend_from_slice(data.of_col.get(j as usize));
                    continue;
                };
                let w = &data.groups[g as usize];
                let ls = &data.lits[w.lits.0 as usize..w.lits.1 as usize];
                self.work += ls.len() as u64 + 1;
                self.split[usize::from(self.first == 0)] += ls.len() as u64 + 1;
                self.first = self.first.saturating_sub(1);
                let r = ls.iter().map(|&(j, c)| if c > 0.0 { c * lo[j as usize] } else { c * up[j as usize] }).sum();
                self.grp = Some((g, w.edges.0, r));
                continue;
            };
            if e >= data.groups[g as usize].edges.1 {
                self.grp = None;
                continue;
            }
            self.grp = Some((g, e + 1, r));
            self.work += 1;
            let ed = &data.edges[e as usize];
            let l = fix((r - ed.b) / ed.a);
            let (l0, a0) = (self.len[e as usize], self.act[e as usize]);
            if l <= l0 {
                continue;
            }
            // 根 (記録が空) の変更は戻らない
            if at > 0 {
                self.log.push((at as u32, e, l0, a0));
            }
            self.len[e as usize] = l;
            self.cur = e;
            if l > ed.red {
                if self.raise(&data, e) {
                    // 正の輪: この辺は使わないことにする (矛盾にならなかったとき、π を持てないので)
                    self.act[e as usize] = a0 && {
                        self.len[e as usize] = l0;
                        true
                    };
                    // `fwd` に v からの道が入っている
                    let mut c = vec![e];
                    let mut x = ed.u;
                    while x != ed.v {
                        let k = self.fwd.par[x as usize];
                        c.push(k);
                        x = data.edges[k as usize].u;
                    }
                    self.fwd.clear();
                    return Step::Conflict(c);
                }
                self.act[e as usize] = true;
                self.close(&data, e);
            } else if ed.jump > 1 && !data.inn[ed.u as usize].is_empty() {
                // まだ使わない辺が伸びた: この辺で閉じる輪だけ見る。道 v ⇝ u の長さは π(u) − π(v) を越えないので、それで足りなければ探さない
                let room = self.pi[ed.u as usize] - self.pi[ed.v as usize] + Sum::from(l) + Sum::from(ed.jump);
                if room <= 0 {
                    continue;
                }
                self.search(&data, ed.v, true, room);
                if self.fwd.d[ed.u as usize] > FAR && self.fwd.d[ed.u as usize] + Sum::from(l) + Sum::from(ed.jump) > 0 {
                    self.cand.push(e);
                }
            }
        }
    }

    /// 辺 `e` を使い始める (か伸びた) ときの π の更新。正の輪なら真 (π は変えず、`fwd.par` に v から u までの道を残す)
    fn raise(&mut self, data: &Data, e: u32) -> bool {
        let ed = &data.edges[e as usize];
        self.fwd.clear();
        let need = self.pi[ed.u as usize] + Sum::from(self.len[e as usize]) - self.pi[ed.v as usize];
        if need <= 0 {
            return false;
        }
        // `fwd.d` は上げる量 γ。大きい順に決める
        let mut heap = std::collections::BinaryHeap::new();
        let mut done: Vec<(u32, Sum)> = Vec::new();
        self.fwd.d[ed.v as usize] = need;
        self.fwd.list.push(ed.v);
        heap.push((need, ed.v));
        while let Some((g, x)) = heap.pop() {
            if g < self.fwd.d[x as usize] {
                continue;
            }
            if x == ed.u {
                return true;
            }
            done.push((x, g));
            self.fwd.d[x as usize] = Sum::MAX;
            for &k in &data.out[x as usize] {
                self.work += 1;
                if !self.act[k as usize] || k == e {
                    continue;
                }
                let y = data.edges[k as usize].v as usize;
                let g2 = self.pi[x as usize] + g + Sum::from(self.len[k as usize]) - self.pi[y];
                if g2 > 0 && g2 > self.fwd.d[y] {
                    if self.fwd.d[y] == FAR {
                        self.fwd.list.push(y as u32);
                    }
                    self.fwd.d[y] = g2;
                    self.fwd.par[y] = k;
                    heap.push((g2, y as u32));
                }
            }
        }
        for (x, g) in done {
            self.pi[x as usize] += g;
        }
        self.fwd.clear();
        false
    }

    /// 使っている辺だけの最長路 (`fw` なら `r` から、でなければ `r` へ)。縮めた長さ (π の差 − 道の長さ) が `room` 以上の点は、
    /// 輪を正にできないので見ない
    fn search(&mut self, data: &Data, r: u32, fw: bool, room: Sum) {
        let ds = if fw { &mut self.fwd } else { &mut self.bwd };
        ds.clear();
        let mut heap = std::collections::BinaryHeap::new();
        // 縮めた長さ (≥ 0) の小さい順
        ds.d[r as usize] = 0;
        ds.list.push(r);
        heap.push((std::cmp::Reverse(0 as Sum), r));
        let pr = self.pi[r as usize];
        while let Some((std::cmp::Reverse(q), x)) = heap.pop() {
            let real = |y: u32, q: Sum| if fw { self.pi[y as usize] - pr - q } else { pr - self.pi[y as usize] - q };
            if real(x, q) < ds.d[x as usize] {
                continue;
            }
            for &k in if fw { &data.out[x as usize] } else { &data.inn[x as usize] } {
                self.work += 1;
                if !self.act[k as usize] {
                    continue;
                }
                let e = &data.edges[k as usize];
                let y = if fw { e.v } else { e.u };
                let d = ds.d[x as usize] + Sum::from(self.len[k as usize]);
                let q = if fw { self.pi[y as usize] - pr - d } else { pr - self.pi[y as usize] - d };
                if q < room && d > ds.d[y as usize] {
                    if ds.d[y as usize] == FAR {
                        ds.list.push(y);
                    }
                    ds.d[y as usize] = d;
                    ds.par[y as usize] = k;
                    heap.push((std::cmp::Reverse(q), y));
                }
            }
        }
    }

    /// 新しく使う辺 `e` を通る道で閉じうる辺を `cand` に集める
    fn close(&mut self, data: &Data, e: u32) {
        let ed = &data.edges[e as usize];
        let le = Sum::from(self.len[e as usize]);
        // `e` の縮めた長さ (≥ 0)。辺 k: x → y が閉じうるのは、道の縮めた長さの和 + これ < 長さ + 伸び + π(x) − π(y) のときだけ
        let re = self.pi[ed.v as usize] - self.pi[ed.u as usize] - le;
        self.search(data, ed.v, true, Sum::MAX);
        let mut room: Sum = 0;
        for &x in &self.fwd.list {
            let qx = self.pi[x as usize] - self.pi[ed.v as usize] - self.fwd.d[x as usize];
            for &k in &data.out[x as usize] {
                self.work += 1;
                let f = &data.edges[k as usize];
                if f.jump > 1 && self.len[k as usize] > NEG {
                    room = room.max(Sum::from(self.len[k as usize]) + Sum::from(f.jump) + self.pi[x as usize] - self.pi[f.v as usize] - qx - re);
                }
            }
        }
        if room > 0 {
            self.search(data, ed.u, false, room);
            for i in 0..self.fwd.list.len() {
                let x = self.fwd.list[i] as usize;
                for &k in &data.out[x] {
                    self.work += 1;
                    let f = &data.edges[k as usize];
                    let b = self.bwd.d[f.v as usize];
                    if b > FAR && f.jump > 1 && self.len[k as usize] > NEG && k != e && b + le + self.fwd.d[x] + Sum::from(self.len[k as usize]) + Sum::from(f.jump) > 0 {
                        self.cand.push(k);
                    }
                }
            }
        }
        // `e` 自身の残りの文字
        if ed.jump > 1 && self.fwd.d[ed.u as usize] > FAR && self.fwd.d[ed.u as usize] + le + Sum::from(ed.jump) > 0 {
            self.cand.push(e);
        }
    }

    /// 辺 `f` と、`cur` を通る道で閉じた輪
    fn cycle(&self, data: &Data, f: u32) -> Vec<u32> {
        let e = &data.edges[self.cur as usize];
        let mut c = vec![f];
        let mut x = data.edges[f as usize].u;
        while x != e.v {
            let k = self.fwd.par[x as usize];
            c.push(k);
            x = data.edges[k as usize].u;
        }
        if f != self.cur {
            c.push(self.cur);
            let mut x = data.edges[f as usize].v;
            while x != e.u {
                let k = self.bwd.par[x as usize];
                c.push(k);
                x = data.edges[k as usize].v;
            }
        }
        c
    }

    /// 輪 `c` の行 (補題 1)。係数の比が誤差なしに表せないときは、節点の列の残りを境界の大きさで見積もって右辺を緩める
    /// (境界が無限なら使わない)。`err` は行ごとの誤差の上界
    pub(crate) fn row(&mut self, p: &MipProblem, c: &[u32], err: &dyn Fn(usize) -> f64) -> Option<(Vec<(usize, f64)>, f64)> {
        let data = self.data.clone();
        let a0 = data.edges[c[0] as usize].a;
        let mut t: Vec<(usize, f64)> = Vec::new();
        let (mut b, mut mag) = (0.0f64, 0.0f64);
        for &k in c {
            let e = &data.edges[k as usize];
            let (cu, cv) = (data.node[e.u as usize] as usize, data.node[e.v as usize] as usize);
            let w = a0 / e.a;
            let res = w.mul_add(e.a, -a0).abs();
            if res != 0.0 {
                let m: f64 = [cu, cv].iter().map(|&j| p.col_lo[j].abs().max(p.col_up[j].abs())).sum();
                if !m.is_finite() {
                    return None;
                }
                b += res * m;
            }
            let i = e.row as usize;
            let s = if e.le { w } else { -w };
            let rhs = if e.le { p.row_up[i] } else { p.row_lo[i] };
            b += s * rhs + w * err(i);
            mag += (s * rhs).abs();
            self.work += p.rows[i].len() as u64;
            t.extend(p.rows[i].iter().filter(|x| x.0 != cu && x.0 != cv).map(|&(j, a)| (j, s * a)));
        }
        t.sort_unstable_by_key(|x| x.0);
        let mut o: Vec<(usize, f64)> = Vec::with_capacity(t.len());
        for (j, a) in t {
            match o.last_mut() {
                Some(l) if l.0 == j => l.1 += a,
                _ => o.push((j, a)),
            }
        }
        o.retain(|x| x.1 != 0.0);
        Some((o, b + 4.0 * f64::EPSILON * c.len() as f64 * mag))
    }
}

/// 診断の数え [木, LCG][項目]
pub(crate) static CNT: [[AtomicU64; 24]; 2] = [const { [const { AtomicU64::new(0) }; 24] }; 2];
/// 直前の矛盾の、輪の節の長さ (診断。解析の側が読んで今の節と比べる)
thread_local! {
    pub(crate) static LAST: std::cell::Cell<usize> = const { std::cell::Cell::new(0) };
}
pub(crate) const NAMES: [&str; 24] = [
    "calls", "changes", "chg_work", "scan_work", "rep_changes", "rep_work", "rescan_work", "prop_conf", "cyc_conf", "cyc_conf_missed", "cyc_fix", "cyc_fix_missed", "conf_gap_changes", "cmp_n", "cmp_cyc_len", "cmp_clause_len",
    "cmp_half", "rule_work", "tol_reject", "row_len", "w_first", "w_len", "w_path", "w_row",
];

pub(crate) fn add(src: u8, k: usize, v: u64) {
    CNT[usize::from(src.min(1))][k].fetch_add(v, Relaxed);
}

/// 診断: 直前の伝播の矛盾に輪があれば、輪の節の長さと、解析が返した最初の節の長さ `len` (0 は返さなかった) を比べる
pub(crate) fn compare(src: u8, len: usize) {
    let n = LAST.with(|l| l.replace(0));
    if n > 0 && len > 0 {
        for (k, v) in [(13, 1), (14, n as u64), (15, len as u64), (16, u64::from(2 * n <= len))] {
            add(src, k, v);
        }
    }
}

fn log_on() -> bool {
    mode() == 2 || mode() == 1 && env_str!("ENOMOTO_MIP_CYCRULE_LOG").is_some()
}

/// 主の木の問題 (前処理の後) の辺の数の 1 行 (診断)
pub(crate) fn report_graph(p: &MipProblem) {
    if log_on() {
        let (n, e, c) = data(p).map_or((0, 0, 0), |d| (d.is_node.iter().filter(|x| **x).count(), d.edges.len(), d.comps));
        eprintln!("CYCRULE graph nodes {n} edges {e} comps {c}");
    }
}

/// 求解の終わりの 1 行ずつ (サブ MIP・前処理の分も含む)
pub(crate) fn report() {
    if log_on() {
        for (s, n) in ["tree", "lcg"].iter().enumerate() {
            let v: Vec<String> = NAMES.iter().zip(&CNT[s]).map(|(n, c)| format!("{n} {}", c.load(Relaxed))).collect();
            eprintln!("CYCRULE {n} {}", v.join(" "));
        }
    }
}

#[cfg(test)]
mod tests {
    use super::super::domain::{ConflictStart, Domain};
    use super::*;

    struct Rng(u64);
    impl Rng {
        fn n(&mut self, k: u64) -> u64 {
            self.0 = self.0.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (self.0 >> 33) % k
        }
    }

    /// 文字の割り当て `x` (列 0..nb) と v の境界 `vlo`・`vup` で、行を満たす v があるか (最長路で最小の v を作る)
    fn feasible(p: &MipProblem, nb: usize, x: &[f64], vlo: &[f64], vup: &[f64]) -> bool {
        let mut v = vlo.to_vec();
        for round in 0..=v.len() + 1 {
            let mut ch = false;
            for i in 0..p.m {
                let r = &p.rows[i];
                let act: f64 = r.iter().filter(|t| t.0 < nb).map(|&(j, a)| a * x[j]).sum();
                let nv: Vec<(usize, f64)> = r.iter().copied().filter(|t| t.0 >= nb).collect();
                if nv.is_empty() {
                    if act < p.row_lo[i] - 1e-9 || act > p.row_up[i] + 1e-9 {
                        return false;
                    }
                    continue;
                }
                // a (v_j − v_i) ≥ 右辺 の形だけ
                let (pos, neg) = if nv[0].1 > 0.0 { (nv[0], nv[1]) } else { (nv[1], nv[0]) };
                let d = (p.row_lo[i] - act) / pos.1;
                let t = v[neg.0 - nb] + d;
                if t > v[pos.0 - nb] + 1e-9 {
                    v[pos.0 - nb] = t;
                    ch = true;
                }
            }
            if !ch {
                return v.iter().zip(vup).all(|(a, b)| *a <= b + 1e-9);
            }
            if round > v.len() {
                return false;
            }
        }
        false
    }

    /// 乱数の小さい問題 (節点 2〜5、0-1 の文字 3〜8) で、決定と伝播を繰り返し、
    /// (1) 伝播と矛盾が実行可能な割り当てを 1 つも除かない、(2) 伝播が終わったとき、真の辺だけの正の輪も、閉じると正の輪になる
    /// 自由な文字も残っていない、(3) 衝突の解析が返す節がどの実行可能な割り当ても切らない、(4) 後戻りの後も同じ、を全列挙で確かめる
    #[test]
    fn cycles_against_enumeration() {
        let (mut nconf, mut ncl, mut nfix, mut npr) = (0, 0, 0, 0);
        for seed in 0..20000u64 {
            let mut g = Rng(seed * 7919 + 13);
            let n = 2 + g.n(4) as usize;
            let nb = 3 + g.n(6) as usize;
            let h = [6.0, 30.0, 1e5][g.n(3) as usize];
            let int_v = g.n(2) == 0;
            let (mut rows, mut rlo, mut rup) = (Vec::new(), Vec::new(), Vec::new());
            for _ in 0..n + g.n(3 * n as u64) as usize {
                let i = g.n(n as u64) as usize;
                let j = (i + 1 + g.n(n as u64 - 1) as usize) % n;
                let a = [1.0, 1.0, 2.0, 0.5, 3.0][g.n(5) as usize];
                let mut d = 1.0 + g.n(3) as f64 - if g.n(4) == 0 { 3.0 } else { 0.0 };
                if !int_v && g.n(2) == 0 {
                    d *= 0.37;
                }
                let k = g.n(3) as usize;
                if k == 0 {
                    d = d.min(0.0);
                }
                let m = if g.n(4) == 0 { 3.0 } else { h + 5.0 };
                let mut r = vec![(nb + j, a), (nb + i, -a)];
                for t in 0..k {
                    // y_t が真 (か偽) のときに効く
                    let y = (g.n(nb as u64) as usize + t) % nb;
                    if r.iter().any(|e| e.0 == y) {
                        continue;
                    }
                    if g.n(3) == 0 {
                        r.push((y, a * m));
                    } else {
                        r.push((y, -a * m));
                        d -= m;
                    }
                }
                r.sort_by_key(|e| e.0);
                rows.push(r);
                rlo.push(a * d);
                rup.push(f64::INFINITY);
            }
            for _ in 0..1 + g.n(3) {
                let a = g.n(nb as u64) as usize;
                let b = (a + 1 + g.n(nb as u64 - 1) as usize) % nb;
                rows.push(vec![(a.min(b), 1.0), (a.max(b), 1.0)]);
                rlo.push(if g.n(2) == 0 { 1.0 } else { f64::NEG_INFINITY });
                rup.push(if rlo.last() == Some(&1.0) { f64::INFINITY } else { 1.0 });
            }
            let mut up = vec![1.0; nb];
            up.extend(vec![h; n]);
            let mut is_int = vec![true; nb];
            is_int.extend(vec![int_v; n]);
            let p = MipProblem::from_rows(vec![0.0; nb + n], up, vec![0.0; nb + n], 0.0, 1.0, is_int, rows, rlo, rup);
            let mut d = Domain::new(&p);
            if !d.cyc_attach(&p) {
                continue;
            }
            npr += 1;
            let all: Vec<Vec<f64>> = (0..1usize << nb).map(|m| (0..nb).map(|j| (m >> j & 1) as f64).collect()).collect();
            let feas: Vec<&Vec<f64>> = all.iter().filter(|x| feasible(&p, nb, x, &vec![0.0; n], &vec![h; n])).collect();
            let data = data(&p).unwrap();
            // 行の許容 (右辺の大きさ × 1e-6) を足した行の分。輪の余りがこれ以下なら、出さないのが正しい
            let tol = 0.001 + 4e-6 * (n + 1) as f64 * (h + 8.0) * 2.0;
            let mut marks: Vec<usize> = Vec::new();
            let mut dec: Vec<(usize, f64)> = Vec::new();
            for _ in 0..20 {
                let ok = d.propagate(&p);
                let left: Vec<&&Vec<f64>> = feas.iter().filter(|x| dec.iter().all(|&(j, v)| x[j] == v)).collect();
                if !ok {
                    assert!(left.is_empty(), "seed {seed}: conflict but {} assignments remain", left.len());
                    nconf += usize::from(d.conflict.is_some_and(|c| matches!(c, super::super::domain::ConflictSrc::Cyc(_))));
                    if let Some(src) = d.conflict {
                        for c in d.analyze_multi(&p, ConflictStart::Src(src), 1000, true) {
                            ncl += 1;
                            for x in &feas {
                                if c.iter().any(|&(j, u, v)| j < nb && if u { x[j] > v } else { x[j] < v }) {
                                    continue;
                                }
                                let (mut l, mut u) = (vec![0.0; n], vec![h; n]);
                                for &(j, up, v) in c.iter().filter(|t| t.0 >= nb) {
                                    if up {
                                        u[j - nb] = f64::min(u[j - nb], v);
                                    } else {
                                        l[j - nb] = f64::max(l[j - nb], v);
                                    }
                                }
                                assert!(!feasible(&p, nb, x, &l, &u), "seed {seed}: clause {c:?} cuts {x:?}");
                            }
                        }
                    }
                    if marks.is_empty() {
                        break;
                    }
                    let k = g.n(marks.len() as u64) as usize;
                    d.backtrack_to(&p, marks[k]);
                    marks.truncate(k);
                    dec.truncate(k);
                } else {
                    for x in &left {
                        assert!((0..nb).all(|j| d.lo[j] <= x[j] && x[j] <= d.up[j]), "seed {seed}: propagation cuts {x:?}");
                    }
                    if !d.has_pending() {
                        // 長さを一から計算し、真の辺だけの最長路 (Floyd) で確かめる
                        let lits_of = |e: &Edge| {
                            let k = data.edges.iter().position(|x| std::ptr::eq(x, e)).unwrap() as u32;
                            let w = data.groups.iter().find(|w| w.edges.0 <= k && k < w.edges.1).unwrap();
                            &data.lits[w.lits.0 as usize..w.lits.1 as usize]
                        };
                        let raw = |e: &Edge, fix: Option<(usize, bool)>| -> f64 {
                            let r: f64 = lits_of(e)
                                .iter()
                                .map(|&(j, c)| {
                                    let j = j as usize;
                                    let (l, u) = match fix {
                                        Some((k, v)) if k == j => (f64::from(v), f64::from(v)),
                                        _ => (d.lo[j], d.up[j]),
                                    };
                                    (c * l).min(c * u)
                                })
                                .sum();
                            (r - e.b) / e.a
                        };
                        let m = data.node.len();
                        let mut dist = vec![vec![f64::NEG_INFINITY; m]; m];
                        for e in &data.edges {
                            let l = raw(e, None);
                            if fix(l) > e.red {
                                let t = &mut dist[e.u as usize][e.v as usize];
                                *t = t.max(l);
                            }
                        }
                        for k in 0..m {
                            for a in 0..m {
                                for b in 0..m {
                                    dist[a][b] = dist[a][b].max(dist[a][k] + dist[k][b]);
                                }
                            }
                        }
                        assert!((0..m).all(|a| dist[a][a] <= tol), "seed {seed}: a positive cycle is left (h {h}, {dist:?})");
                        for e in &data.edges {
                            for &(j, _) in lits_of(e) {
                                let j = j as usize;
                                if d.lo[j] == d.up[j] {
                                    continue;
                                }
                                for v in [false, true] {
                                    nfix += 1;
                                    let t = raw(e, Some((j, v))) + dist[e.v as usize][e.u as usize];
                                    assert!(t <= tol, "seed {seed}: x{j} = {v} closes a positive cycle ({t}, h {h})");
                                }
                            }
                        }
                    }
                    let free: Vec<usize> = (0..nb).filter(|&j| d.lo[j] < d.up[j]).collect();
                    if free.is_empty() {
                        break;
                    }
                    let j = free[g.n(free.len() as u64) as usize];
                    let v = g.n(2) as f64;
                    marks.push(d.stack_len());
                    dec.push((j, v));
                    if v == 1.0 {
                        d.tighten_lower(&p, j, 1.0);
                    } else {
                        d.tighten_upper(&p, j, 0.0);
                    }
                }
            }
        }
        assert!(npr > 1000 && nconf > 100 && ncl > 100 && nfix > 1000, "problems {npr}, cycle conflicts {nconf}, clauses {ncl}, checks {nfix}");
        eprintln!("problems {npr}, cycle conflicts {nconf}, clauses {ncl}, checks {nfix}");
    }
}
