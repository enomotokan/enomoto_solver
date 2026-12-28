//! 診断 `ENOMOTO_MIP_LPCONF` (既定は切、analysis/lpconf_20261228、HEAD5 の依頼): 根のカットを出し切った後の LP の解 x* を狙って矛盾を作り、カットになるかを数える。
//!
//! 0-1 の文字の組が同時には成り立たないとき、行 Σ(文字の値) ≤ k − 1 は、不足 (1 − 文字の値) の合計が 1 未満のときだけ x* に破られる。
//! そこで不足の小さい文字だけを真と仮定して伝播し、矛盾を仮定の文字だけに縮める。数えて 1 行 (`LPCONF {...}`) 出したら、そこでプログラムを終える
//! (下界の伸びを写しの LP で測るだけで、木は解かない)。根のループが再スタートの準備で抜けたときは数えずに続ける。
use super::domain::Domain;
use super::lp::{LpStatus, SolveLimits};
use super::lp_api::MipLp;
use super::solver::Solver;
use super::MipProblem;
use crate::fixhash::{HashMap, HashSet};
use std::time::{Duration, Instant};

/// 診断を使うか
pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_LPCONF").is_some_and(|v| v != "0" && v != "off")
}

/// 0-1 の文字 (列, x = 1 か)
type Lit = (u32, bool);

/// 縮めた矛盾 1 つ
struct Cut {
    lits: Vec<Lit>,
    /// 1 本の行だけで破れるか
    single: bool,
    /// 理由に使った行の数
    nrows: usize,
    /// 不足の合計
    short: f64,
}

/// 取り方の数え
#[derive(Default)]
struct Stat {
    seeds: u64,
    /// 種ごとに仮定できた小数の文字の数 (種を含む) の分布 [1, 2, 3, 4-5, 6-10, 11-]
    depth: [u64; 6],
    /// 取れた矛盾 (重複込み) と、不足の合計が 1 以上で捨てたもの
    conf: u64,
    weak: u64,
    /// 順ごとの、新しく取れた破る式 [1 本の行, 2 本以上]
    by_ord: [[u64; 2]; 3],
    /// 縮めで抜けた文字の数の和
    dropped: u64,
    timeout: bool,
}

struct Sep<'p> {
    p: &'p MipProblem,
    /// 仮定を積む定義域と、縮めに使う定義域 (どちらも根の伝播の後)
    dom: Domain,
    dmin: Domain,
    is01: Vec<bool>,
    dead: Instant,
}

fn short(x: &[f64], l: Lit) -> f64 {
    let v = x[l.0 as usize].clamp(0.0, 1.0);
    if l.1 { 1.0 - v } else { v }
}

/// 文字の今の状態: 真 `Some(true)`・偽 `Some(false)`・決まっていない `None`
fn state(d: &Domain, l: Lit) -> Option<bool> {
    let j = l.0 as usize;
    if d.lo[j] > 0.5 {
        Some(l.1)
    } else if d.up[j] < 0.5 {
        Some(!l.1)
    } else {
        None
    }
}

fn put(d: &mut Domain, p: &MipProblem, l: Lit) {
    if l.1 {
        d.tighten_lower(p, l.0 as usize, 1.0);
    } else {
        d.tighten_upper(p, l.0 as usize, 0.0);
    }
}

impl<'p> Sep<'p> {
    /// 根の伝播で矛盾したら `None`
    fn new(p: &'p MipProblem, dead: Instant) -> Option<Self> {
        let mut dom = Domain::new(p);
        if !dom.propagate(p) {
            return None;
        }
        dom.commit_root();
        let is01 = (0..p.n).map(|j| p.is_int[j] && dom.lo[j] == 0.0 && dom.up[j] == 1.0).collect();
        Some(Sep { p, dmin: dom.clone(), dom, is01, dead })
    }

    /// `lits` だけを仮定して矛盾するか。するなら理由の文字と行
    fn refute(&mut self, lits: &[Lit]) -> Option<(Vec<Lit>, Vec<usize>)> {
        let p = self.p;
        for &l in lits {
            put(&mut self.dmin, p, l);
            if self.dmin.infeasible {
                break;
            }
        }
        let r = if !self.dmin.infeasible && self.dmin.propagate(p) { None } else { self.dmin.explain_decisions(p, None).map(|(c, r)| (lits_of(&c), r)) };
        self.dmin.backtrack_to(p, 0);
        r
    }

    /// 縮める: 理由の文字だけにし、不足の大きい文字から 1 つずつ抜いてみる
    fn shrink(&mut self, lits: Vec<Lit>, x: &[f64], st: &mut Stat) -> Option<Cut> {
        let n0 = lits.len();
        let (mut cur, mut rows) = self.refute(&lits)?;
        cur.sort_by(|a, b| short(x, *b).total_cmp(&short(x, *a)).then(a.cmp(b)));
        let mut k = 0;
        while k < cur.len() && cur.len() > 1 {
            if Instant::now() > self.dead {
                st.timeout = true;
                break;
            }
            let l = cur[k];
            let rest: Vec<Lit> = cur.iter().copied().filter(|&t| t != l).collect();
            match self.refute(&rest) {
                Some((c, r)) => {
                    let keep: HashSet<Lit> = c.into_iter().collect();
                    // 前の側 (抜けないと分かった文字) の数を数え直す
                    k = cur[..k].iter().filter(|t| keep.contains(t)).count();
                    cur.retain(|t| keep.contains(t));
                    rows = r;
                }
                None => k += 1,
            }
        }
        st.dropped += (n0 - cur.len()) as u64;
        cur.sort_unstable();
        let s: f64 = cur.iter().map(|&l| short(x, l)).sum();
        let single = self.single(&cur);
        Some(Cut { single, nrows: rows.len(), short: s, lits: cur })
    }

    /// 文字だけで (ほかの列は根の境界のまま) どれか 1 本の行が破れるか
    fn single(&self, lits: &[Lit]) -> bool {
        let p = self.p;
        let fix: HashMap<usize, f64> = lits.iter().map(|&(j, v)| (j as usize, if v { 1.0 } else { 0.0 })).collect();
        let mut seen: HashSet<usize> = HashSet::default();
        for &(j, _) in lits {
            for &(i, _) in p.cols[j as usize].iter() {
                let i = i as usize;
                if !seen.insert(i) {
                    continue;
                }
                let (mut mn, mut mx) = (0.0f64, 0.0f64);
                for &(k, a) in p.rows[i].iter() {
                    let (l, u) = fix.get(&k).map_or((self.dmin.lo[k], self.dmin.up[k]), |&v| (v, v));
                    let (c, d) = if a > 0.0 { (a * l, a * u) } else { (a * u, a * l) };
                    mn += c;
                    mx += d;
                }
                if mn > p.row_up[i] + 1e-6 * (1.0 + p.row_up[i].abs()) || mx < p.row_lo[i] - 1e-6 * (1.0 + p.row_lo[i].abs()) {
                    return true;
                }
            }
        }
        false
    }

    /// 仮定 `l` を積んで伝播する。矛盾すれば理由の文字を `out` に入れ、戻して偽を返す
    fn push(&mut self, l: Lit, out: &mut Vec<Vec<Lit>>) -> bool {
        let p = self.p;
        let pos = self.dom.stack_len();
        put(&mut self.dom, p, l);
        if !self.dom.infeasible && self.dom.propagate(p) {
            return true;
        }
        if let Some((c, _)) = self.dom.explain_decisions(p, None) {
            out.push(lits_of(&c));
        }
        self.dom.backtrack_to(p, pos);
        false
    }

    /// 伝播で決まった小数の列から矛盾を取る (`seen` は決まったのを見た列)
    fn implied(&mut self, frac: &[usize], seen: &mut HashSet<usize>, own: &HashSet<Lit>, out: &mut Vec<Vec<Lit>>) {
        for &j in frac {
            let Some(v) = state(&self.dom, (j as u32, true)) else { continue };
            if own.contains(&(j as u32, v)) || !seen.insert(j) {
                continue;
            }
            // x_j = v が決まった: 理由の文字と x_j = 1 − v は同時に成り立たない
            if let Some((c, _)) = self.dom.explain_decisions(self.p, Some((j, !v))) {
                let mut c = lits_of(&c);
                c.push((j as u32, !v));
                out.push(c);
            }
        }
    }

    /// x を狙って矛盾を集める
    fn run(&mut self, x: &[f64], st: &mut Stat) -> Vec<Cut> {
        let p = self.p;
        let mut cuts: Vec<Cut> = Vec::new();
        let mut keys: HashSet<Vec<Lit>> = HashSet::default();
        let mut raw: HashSet<Vec<Lit>> = HashSet::default();
        let mut zero: Vec<Lit> = Vec::new();
        let mut frac: Vec<usize> = Vec::new();
        for j in 0..p.n {
            if !self.is01[j] {
                continue;
            }
            let v = x[j].clamp(0.0, 1.0);
            if v.min(1.0 - v) <= 1e-9 {
                zero.push((j as u32, v > 0.5));
            } else {
                frac.push(j);
            }
        }
        let mut take = |me: &mut Self, got: &mut Vec<Vec<Lit>>, ord: usize, st: &mut Stat| {
            for mut c in got.drain(..) {
                st.conf += 1;
                c.sort_unstable();
                c.dedup();
                if c.iter().map(|&l| short(x, l)).sum::<f64>() >= 1.0 - 1e-6 {
                    st.weak += 1;
                    continue;
                }
                if !raw.insert(c.clone()) {
                    continue;
                }
                if let Some(k) = me.shrink(c, x, st) {
                    if keys.insert(k.lits.clone()) {
                        st.by_ord[ord][usize::from(!k.single)] += 1;
                        cuts.push(k);
                    }
                }
            }
        };
        let mut got: Vec<Vec<Lit>> = Vec::new();
        // 不足 0 の文字: まとめて置く。矛盾したら 1 つずつ置き直す
        for &l in &zero {
            if self.dom.infeasible {
                break;
            }
            put(&mut self.dom, p, l);
        }
        if self.dom.infeasible || !self.dom.propagate(p) {
            if let Some((c, _)) = self.dom.explain_decisions(p, None) {
                got.push(lits_of(&c));
            }
            self.dom.backtrack_to(p, 0);
            for &l in &zero {
                if Instant::now() > self.dead {
                    st.timeout = true;
                    break;
                }
                if state(&self.dom, l).is_none() {
                    self.push(l, &mut got);
                }
            }
        }
        let own0: HashSet<Lit> = HashSet::default();
        let mut seen0: HashSet<usize> = HashSet::default();
        self.implied(&frac, &mut seen0, &own0, &mut got);
        take(self, &mut got, 0, st);
        let base = self.dom.stack_len();
        // 小数の文字の並び
        let free: Vec<usize> = frac.iter().copied().filter(|&j| state(&self.dom, (j as u32, true)).is_none()).collect();
        let lits: Vec<Lit> = free.iter().flat_map(|&j| [(j as u32, false), (j as u32, true)]).collect();
        let cmax = free.iter().map(|&j| p.cost[j].abs()).fold(0.0f64, f64::max).max(1e-300);
        let mut by_s = lits.clone();
        by_s.sort_by(|a, b| short(x, *a).total_cmp(&short(x, *b)).then(a.cmp(b)));
        let mut by_c = lits.clone();
        let kc = |l: Lit| short(x, l) * (1.0 - 0.5 * p.cost[l.0 as usize].abs() / cmax);
        by_c.sort_by(|a, b| kc(*a).total_cmp(&kc(*b)).then(a.cmp(b)));
        for &seed in &by_s {
            for ord in 0..3 {
                if Instant::now() > self.dead {
                    st.timeout = true;
                    self.dom.backtrack_to(p, 0);
                    return cuts;
                }
                let near: Vec<Lit>;
                let list: &[Lit] = match ord {
                    0 => &by_s,
                    1 => &by_c,
                    _ => {
                        let mut nb: HashSet<usize> = HashSet::default();
                        for &(i, _) in p.cols[seed.0 as usize].iter() {
                            nb.extend(p.rows[i as usize].iter().map(|t| t.0));
                        }
                        let (a, b): (Vec<Lit>, Vec<Lit>) = by_s.iter().partition(|l| nb.contains(&(l.0 as usize)));
                        near = a.into_iter().chain(b).collect();
                        &near
                    }
                };
                st.seeds += 1;
                let mut own: HashSet<Lit> = HashSet::default();
                let mut seen: HashSet<usize> = HashSet::default();
                let mut total = short(x, seed);
                let mut depth = 0usize;
                if self.push(seed, &mut got) {
                    own.insert(seed);
                    depth = 1;
                    self.implied(&free, &mut seen, &own, &mut got);
                    for &l in list {
                        let s = short(x, l);
                        if total + s >= 1.0 - 1e-6 {
                            if ord == 0 {
                                break;
                            }
                            continue;
                        }
                        if state(&self.dom, l).is_some() {
                            continue;
                        }
                        if self.push(l, &mut got) {
                            own.insert(l);
                            total += s;
                            depth += 1;
                            self.implied(&free, &mut seen, &own, &mut got);
                        }
                    }
                }
                let b = match depth {
                    0 | 1 => 0,
                    2 => 1,
                    3 => 2,
                    4..=5 => 3,
                    6..=10 => 4,
                    _ => 5,
                };
                st.depth[b] += 1;
                self.dom.backtrack_to(p, base);
                take(self, &mut got, ord, st);
            }
        }
        self.dom.backtrack_to(p, 0);
        cuts
    }
}

fn lits_of(c: &[(usize, bool, f64)]) -> Vec<Lit> {
    c.iter().map(|&(j, upper, _)| (j as u32, !upper)).collect()
}

fn row_of(c: &[Lit]) -> (Vec<(usize, f64)>, f64) {
    let n1 = c.iter().filter(|l| l.1).count() as f64;
    (c.iter().map(|&(j, v)| (j as usize, if v { 1.0 } else { -1.0 })).collect(), n1 - 1.0)
}

/// 効きの順に、選んだものとの平行度 0.9 以下のものを選ぶ
fn choose(cuts: Vec<&Cut>) -> Vec<&Cut> {
    let mut v = cuts;
    let eff = |c: &Cut| (1.0 - c.short) / (c.lits.len() as f64).sqrt();
    v.sort_by(|a, b| eff(b).total_cmp(&eff(a)).then(a.lits.cmp(&b.lits)));
    let mut idx: HashMap<u32, Vec<(usize, bool)>> = HashMap::default();
    let mut out: Vec<&Cut> = Vec::new();
    for c in v {
        let mut dot: HashMap<usize, f64> = HashMap::default();
        for &(j, s) in &c.lits {
            for &(k, t) in idx.get(&j).map_or(&[][..], |e| &e[..]) {
                *dot.entry(k).or_insert(0.0) += if s == t { 1.0 } else { -1.0 };
            }
        }
        if dot.iter().any(|(&k, &d)| d.abs() > 0.9 * ((c.lits.len() * out[k].lits.len()) as f64).sqrt()) {
            continue;
        }
        for &(j, s) in &c.lits {
            idx.entry(j).or_default().push((out.len(), s));
        }
        out.push(c);
    }
    out
}

fn stat_json(s: &Stat, cuts: &[Cut]) -> String {
    let mut s1 = [0u64; 2];
    let (mut len, mut viol, mut ratio, mut two, mut rows) = ([0f64; 2], [0f64; 2], [0f64; 2], [0u64; 2], [0u64; 4]);
    let mut lens = [0u64; 5];
    for c in cuts {
        let k = usize::from(!c.single);
        s1[k] += 1;
        len[k] += c.lits.len() as f64;
        viol[k] += 1.0 - c.short;
        ratio[k] += (1.0 - c.short) / c.lits.len() as f64;
        two[k] += u64::from(c.lits.len() == 2);
        if !c.single {
            rows[c.nrows.clamp(1, 4) - 1] += 1;
            lens[match c.lits.len() { 0..=2 => 0, 3..=5 => 1, 6..=10 => 2, 11..=30 => 3, _ => 4 }] += 1;
        }
    }
    let m = |v: [f64; 2]| format!("[{:.4}, {:.4}]", v[0] / s1[0].max(1) as f64, v[1] / s1[1].max(1) as f64);
    format!(
        "\"seeds\": {}, \"depth\": {:?}, \"conf\": {}, \"weak\": {}, \"by_ord\": {:?}, \"dropped\": {}, \"timeout\": {}, \"cuts\": {:?}, \"len\": {}, \"viol\": {}, \"viol_per_len\": {}, \"len2\": {:?}, \"m_rows\": {:?}, \"m_lens\": {:?}",
        s.seeds, s.depth, s.conf, s.weak, s.by_ord, s.dropped, s.timeout, s1, m(len), m(viol), m(ratio), two, rows, lens
    )
}

impl<'a, L: MipLp> Solver<'a, L> {
    /// 根のカットのループの後に呼ぶ ([`on`] のときだけ)。`stop` は抜けた理由、`loop_tk` はループの手間、`rounds` は周の数、`obj` は周ごとの目的値
    pub(super) fn lpconf_run(&mut self, stop: &str, loop_tk: f64, loop_secs: f64, rounds: usize, obj: &[f64]) {
        if self.params.submip || stop == "early_restart" {
            return;
        }
        let p = self.p;
        let x0 = self.lp.col_values();
        let z0 = self.lp.objective();
        // 根の大域の境界と、LP に残っているカットの行を足した問題
        let (mut lo, mut up) = (self.dom.global_lo.clone(), self.dom.global_up.clone());
        for j in 0..p.n {
            let (l, u) = self.lp.col_bounds(j);
            lo[j] = lo[j].max(l);
            up[j] = up[j].min(u);
        }
        let mk = |cut: Option<f64>, me: &Self| {
            let (mut rows, mut rlo, mut rup) = (p.rows.clone(), p.row_lo.clone(), p.row_up.clone());
            for i in p.m..me.lp.num_rows() {
                let (l, u) = me.lp.row_bounds(i);
                rows.push(me.lp.row(i).into_iter().filter(|t| t.0 < p.n).collect());
                rlo.push(l);
                rup.push(u);
            }
            if let Some(c) = cut {
                rows.push((0..p.n).filter(|&j| p.cost[j] != 0.0).map(|j| (j, p.cost[j])).collect());
                rlo.push(f64::NEG_INFINITY);
                rup.push(c);
            }
            MipProblem::from_rows(lo.clone(), up.clone(), p.cost.clone(), p.offset, p.sense_sign, p.is_int.clone(), rows, rlo, rup)
        };
        let nb = (0..p.n).filter(|&j| p.is_int[j] && lo[j] == 0.0 && up[j] == 1.0).count();
        let nf = (0..p.n).filter(|&j| p.is_int[j] && lo[j] == 0.0 && up[j] == 1.0 && x0[j].min(1.0 - x0[j]) > 1e-9).count();
        let last = if obj.len() > 1 { obj[obj.len() - 1] - obj[obj.len() - 2] } else { 0.0 };
        let sg = p.sense_sign;
        let pl = self.prune_limit();
        eprintln!(
            "LPCONF {{\"arm\": \"root\", \"stop\": \"{stop}\", \"sign\": {sg}, \"z\": {:.12e}, \"first\": {:.12e}, \"last_gain\": {last:.6e}, \"rounds\": {rounds}, \"loop_tk\": {loop_tk:.4e}, \"loop_secs\": {loop_secs:.3}, \"limit\": \"{:e}\", \"n\": {}, \"m\": {}, \"cut_rows\": {}, \"bin\": {nb}, \"frac\": {nf}}}",
            sg * (z0 + p.offset),
            sg * (obj.first().copied().unwrap_or(z0) + p.offset),
            pl,
            p.n,
            p.m,
            self.lp.num_rows() - p.m
        );
        for arm in ["M", "S", "A", "O"] {
            if arm == "O" && !pl.is_finite() {
                continue;
            }
            let t0 = Instant::now();
            let q = mk((arm == "O").then(|| pl - p.offset), self);
            let dead = t0 + Duration::from_secs(60);
            let Some(mut sep) = Sep::new(&q, dead) else {
                eprintln!("LPCONF {{\"arm\": \"{arm}\", \"closed\": true}}");
                continue;
            };
            let mut lp = self.lp.clone();
            let mut x = x0.clone();
            let mut zs: Vec<f64> = Vec::new();
            let mut added: Vec<usize> = Vec::new();
            let (mut head, mut sep_tk, mut sep_s) = (String::new(), 0.0, 0.0);
            let mut why = "rounds";
            for r in 0..10 {
                let mut st = Stat::default();
                let (k0, t1) = (crate::ticks::total(), Instant::now());
                let cuts = sep.run(&x, &mut st);
                if r == 0 {
                    sep_tk = crate::ticks::total() - k0;
                    sep_s = t1.elapsed().as_secs_f64();
                    head = stat_json(&st, &cuts);
                }
                let ch = choose(cuts.iter().filter(|c| arm == "A" || c.single == (arm == "S")).collect());
                if ch.is_empty() {
                    why = if st.timeout { "time" } else { "none" };
                    break;
                }
                added.push(ch.len());
                let rows: Vec<_> = ch.iter().map(|c| { let (a, b) = row_of(&c.lits); (a, f64::NEG_INFINITY, b) }).collect();
                lp.add_rows(&rows);
                let s = lp.solve(&SolveLimits { deadline: Some(Instant::now() + Duration::from_secs(60)), ..Default::default() });
                if s != LpStatus::Optimal {
                    why = if s == LpStatus::Infeasible { "infeasible" } else { "lp" };
                    break;
                }
                zs.push(sg * (lp.objective() + p.offset));
                x = lp.col_values();
                if Instant::now() > dead {
                    why = "time";
                    break;
                }
            }
            eprintln!(
                "LPCONF {{\"arm\": \"{arm}\", \"z\": {zs:?}, \"added\": {added:?}, \"end\": \"{why}\", \"sep_tk\": {sep_tk:.4e}, \"sep_secs\": {sep_s:.3}, \"secs\": {:.2}, {head}}}",
                t0.elapsed().as_secs_f64()
            );
        }
        eprintln!("LPCONF {{\"arm\": \"end\"}}");
        // ログの受け手が読み終わる前に終わると最後の行が欠ける (gt2・pk1・swath1 で起きた) ので、少し待つ
        std::thread::sleep(Duration::from_secs(1));
        std::process::exit(0);
    }
}
