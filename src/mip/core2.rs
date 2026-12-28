//! 試作 `ENOMOTO_MIP_CORE2` (既定オフ、analysis/core2_20261228): 目的の項を「下限のまま」と仮定して LCG の探索役で探し、矛盾した仮定の
//! 部分集合 (core) から下界を上げる役の作り直し。前の試作 [`super::corerole`] (analysis/core_20261202) から変えた所:
//!
//! - **目的の展開** ([`expand`]): 目的が 1 本の変数 (か連続列) にまとまっていれば、その列 z を定義の行から展開した多項の目的を、この役の中だけで
//!   持つ (元の問題は書き換えない)。z を目的から消してよいのは、費用 c の向きに z を押し返す側の行があるとき: 行 `lo ≤ Σ aᵢxᵢ + a z ≤ up` で
//!   c/a > 0 なら `c z ≥ (c/a)(lo − Σ aᵢxᵢ)` (下限の側)、c/a < 0 なら `c z ≥ (c/a)(up − Σ aᵢxᵢ)` (上限の側) が全ての実行可能解で成り立つ。
//!   どちらも「目的値 ≥ 展開した式」なので、展開した式の下界は元の目的の下界である (等式なら同じ値)。効く側の行が 1 本だけの列と、
//!   等式の行のある列だけを展開する (効く側が 2 本以上の min-max は、1 本で置き換えると弱くなる)。
//! - **長さ 1 の core**: 新しい列を作らず、項の下限そのものを上げる (大域の境界の締め)。一般整数の項は幅を倍々にして上げる ([`Core2::lift`])。
//!   新しい列 (core の違反の和) もすぐ同じ手で上げる (CP-SAT の cover の最適化に当たる)。
//! - **目的の行**: `Σ w_t v_t ≤ U − LB` (v_t = 項の違反) を伝播の行に置く。LB が上がるほど強くなり、隙間より重い項の固定 (hardening) を含む。
//!   列の境界は締めないので、作り直しは要らない。
//! - **core の縮め**: 仮定の順を逆にして解き直す (小さくなる間)。
//! - **層分け**: 1 つの層で行き詰まったら (区切りの衝突の数で) 次の層へ下り、一番下まで行き詰まったら区切りを倍にして上から見直す。
//! - 根の LP を使わない。複数スレッドでは専用のスレッド ([`spawn`]) で根の LP を待たずに回す。
//!
//! **下界の正しさ**: 不変式は「打ち切り値 U 以下の目的値の解では 目的値 ≥ LB + Σ w_t v_t、v_t ≥ 0」。探索役が打ち切り値に頼るので、示す下界は
//! `min(LB, 頼った U の最小)` ([`Core2::bound`])。tainted な探索役の核・「閉じた」は使わない ([`super::lcgprimal::untaint`])。丸めの余裕は、使った
//! 数の絶対値の和 × [`EPS`] を LB から引き、目的の行の右辺に足す。
use super::conflict_pool::Lit;
use super::domain::Domain;
use super::lcg::{Engine, Host, Params, Under};
use super::problem::MipProblem;
use std::time::Instant;

/// 浮動小数の余裕 (使った数の絶対値の和に掛ける相対の誤差)。双対証明の許容 (`ENOMOTO_T_MIP_PROOF_NUM_TOL`) と同じ値
const EPS: f64 = 1e-9;

/// 値の文字: `1` = 使う (複数スレッドは専用のスレッド、1 スレッドは手間の時計で木と分け合う)、`s` = 前処理の後にこの役だけを回す (診断)
fn val() -> &'static str {
    env_str!("ENOMOTO_MIP_CORE2").filter(|v| !matches!(*v, "" | "0" | "off")).unwrap_or("")
}

pub(crate) fn on() -> bool {
    !val().is_empty()
}

pub(crate) fn has(c: char) -> bool {
    val().contains(c)
}

/// 展開した目的: 目的値 ≥ `base` + Σ `c`ⱼ xⱼ (`exact` なら全ての実行可能解で等しい)
pub(crate) struct Obj {
    pub c: Vec<f64>,
    pub base: f64,
    pub exact: bool,
    /// 展開した列の数と、足した数の絶対値の和 (丸めの余裕)
    pub n_exp: usize,
    pub mag: f64,
}

/// 目的を展開する (上の注の条件)。展開するのは、整数列の項が 2 つ未満の間はどの項も、2 つ以上になったら連続列の項だけ。
/// 展開で向きの側の境界が無限の項ができるなら、その列は展開しない。同じ列は 1 回だけ展開する (輪を作らない)
pub(crate) fn expand(p: &MipProblem, lo: &[f64], up: &[f64]) -> Obj {
    let mut o = Obj { c: p.cost.clone(), base: p.offset, exact: true, n_exp: 0, mag: p.offset.abs() };
    let mut tried = vec![false; p.n];
    let mut queue: Vec<usize> = (0..p.n).filter(|&j| o.c[j] != 0.0).collect();
    let nint = |o: &Obj, q: &[usize]| q.iter().filter(|&&j| o.c[j] != 0.0 && p.is_int[j] && lo[j] < up[j]).count();
    while let Some(k) = {
        let few = nint(&o, &queue) < 2;
        queue.iter().position(|&j| !tried[j] && o.c[j] != 0.0 && lo[j] < up[j] && (few || !p.is_int[j]))
    } {
        let z = queue[k];
        tried[z] = true;
        let cz = o.c[z];
        // 効く側の行: 等式を優先し、なければ効く側が 1 本だけのとき
        let mut side: Option<(usize, f64, bool)> = None;
        let mut n_side = 0usize;
        for &(i, a) in &p.cols[z] {
            if a == 0.0 {
                continue;
            }
            let b = if cz / a > 0.0 { p.row_lo[i] } else { p.row_up[i] };
            if !b.is_finite() {
                continue;
            }
            let eq = p.row_lo[i] == p.row_up[i];
            n_side += 1;
            let better = side.is_none_or(|(i0, _, e0)| (eq && !e0) || (eq == e0 && p.rows[i].len() > p.rows[i0].len()));
            if better {
                side = Some((i, b, eq));
            }
        }
        let Some((i, b, eq)) = side.filter(|s| s.2 || n_side == 1) else { continue };
        let az = p.rows[i].iter().find(|e| e.0 == z).map_or(0.0, |e| e.1);
        let r = cz / az;
        // 係数の打ち消しの残りは 0 にする (元の 2 つの大きさに比べて丸めの程度なら。落とした分は下で余裕に数える)
        let new: Vec<(usize, f64)> = p.rows[i].iter().filter(|e| e.0 != z).map(|&(j, a)| (j, o.c[j] - r * a)).collect();
        if new.iter().any(|&(j, c)| c != 0.0 && !(if c > 0.0 { lo[j] } else { up[j] }).is_finite()) {
            continue;
        }
        for (j, c) in new {
            let old = o.c[j].abs().max((c - o.c[j]).abs());
            o.mag += old * (1.0 + lo[j].abs().max(up[j].abs()).min(1e15));
            if o.c[j] == 0.0 && !queue.contains(&j) {
                queue.push(j);
            }
            o.c[j] = if c.abs() <= 1e-12 * old { 0.0 } else { c };
        }
        o.c[z] = 0.0;
        o.base += r * b;
        o.mag += (r * b).abs();
        o.exact &= eq;
        o.n_exp += 1;
    }
    o
}

/// 項 (目的の整数列の項か、core の違反の和の新しい列)
#[derive(Clone, Debug)]
struct Term {
    col: usize,
    /// 向き: 真なら仮定は `x ≤ a` (重みは x が大きいほど損)、偽なら `x ≥ a`
    up: bool,
    a: f64,
    w: f64,
}

impl Term {
    fn lit(&self) -> Lit {
        (self.col, self.up, self.a)
    }
    /// 違反が `k` 以下という仮定
    fn lit_k(&self, k: f64) -> Lit {
        (self.col, self.up, if self.up { self.a + k } else { self.a - k })
    }
}

#[derive(Debug, Default, Clone, Copy)]
pub(crate) struct Stats {
    pub calls: u64,
    pub units: u64,
    pub cores: u64,
    pub core_len: u64,
    pub lifts: u64,
    pub sats: u64,
    pub budgets: u64,
    pub conflicts: u64,
    pub rebuilds: u64,
}

pub(crate) struct Core2 {
    q: MipProblem,
    n0: usize,
    eng: Engine,
    terms: Vec<Term>,
    /// 不変式の LB (定数項込み、余裕を引く前)
    lb: f64,
    /// 頼った打ち切り値の最小 (定数項込み)
    dep: f64,
    /// 丸めの余裕に使う、足した数の絶対値の和
    mag: f64,
    exact: bool,
    tau: f64,
    /// 今の巡で見つけた core: (列, 向き) の並び、核を取ったときの Σ σa、重みの最小 w。重みは核を取った時点で引いてあるので、後で項の下限が
    /// 上がっても二重に数えない (新しい列 s = Σσx − Σσa は核を取ったときの下限から測る)
    round: Vec<(Vec<(usize, f64)>, f64, f64)>,
    /// 探索役の根の境界の写し
    glo: Vec<f64>,
    gup: Vec<f64>,
    in_core: Vec<bool>,
    done: bool,
    /// 1 回の区切り (再スタートの数)。一番下の層まで行き詰まるたびに倍にする
    span: u64,
    /// 最後に置いた目的の行の (U, LB)
    row_at: (f64, f64),
    /// 前に解が出たときの打ち切り値 (同じ値のまま解が続けば、受け手が解を断っている)
    sat_at: f64,
    pub st: Stats,
}

/// 1 回の [`Core2::step`] の後の様子
#[derive(Debug, Clone, Copy, PartialEq)]
pub(crate) enum Step {
    /// 続けられる
    More,
    /// 手間の予算・期限・合図で止まった
    Stopped,
    /// 終わった (打ち切り値より良い解はないか、これ以上できない)
    Done,
}

/// 止める条件 (手間の予算は、この呼び出しの始めの [`crate::ticks::total`] から)
pub(crate) struct Limits<'a> {
    pub ticks: f64,
    pub deadline: Option<Instant>,
    pub stop: Option<&'a std::sync::atomic::AtomicBool>,
    pub max_len: usize,
}

impl Core2 {
    /// `dom` は根の定義域 (伝播済み)。展開しても仮定にする項が 2 つ未満なら作らない (CP-SAT と同じ条件)
    pub(crate) fn new(p: &MipProblem, dom: &Domain, mut phase: Vec<f64>) -> Option<Self> {
        let o = expand(p, &dom.lo, &dom.up);
        let (mut lb, mut mag, mut exact) = (o.base, o.mag, o.exact);
        let mut terms = Vec::new();
        for j in 0..p.n {
            let c = o.c[j];
            if c == 0.0 {
                continue;
            }
            let b = if c > 0.0 { dom.lo[j] } else { dom.up[j] };
            if !b.is_finite() {
                return None;
            }
            lb += c * b;
            mag += (c * b).abs();
            if dom.lo[j] < dom.up[j] {
                if p.is_int[j] {
                    terms.push(Term { col: j, up: c > 0.0, a: b, w: c.abs() });
                    if j < phase.len() {
                        phase[j] = b;
                    }
                } else {
                    // 仮定にしない連続列の項: 境界で LB に数えるだけなので、目的の行は元の目的より弱い
                    exact = false;
                }
            }
        }
        if terms.len() < 2 || !lb.is_finite() {
            return None;
        }
        let eng = Engine::new(p, dom, phase, true);
        let nt = terms.len();
        let mut r = Core2 {
            q: p.clone(),
            n0: p.n,
            eng,
            terms,
            lb,
            dep: f64::INFINITY,
            mag,
            exact,
            tau: 0.0,
            round: Vec::new(),
            glo: dom.lo.clone(),
            gup: dom.up.clone(),
            in_core: vec![false; nt],
            done: false,
            span: 1,
            row_at: (f64::NAN, f64::NAN),
            sat_at: f64::NAN,
            st: Stats::default(),
        };
        r.top_tau();
        Some(r)
    }

    pub(crate) fn n0(&self) -> usize {
        self.n0
    }

    /// 示せる下界 (定数項込み): 丸めの余裕を引いた LB と、頼った打ち切り値の小さい方
    pub(crate) fn bound(&self) -> f64 {
        (self.lb - EPS * self.mag).min(self.dep)
    }

    pub(crate) fn upper(&self, host: &dyn Host) -> f64 {
        host.limit() + self.q.offset
    }

    /// 暫定解の値を好む値にする (目的の項は仮定の値を好むまま)
    pub(crate) fn set_phase(&mut self, x: &[f64]) {
        let q = &self.q;
        self.eng.set_phase(q, x);
    }

    /// 目的の行 `Σ w σ x ≤ U − LB + Σ w σ a` を置き直す (U か LB が変わったとき)
    fn put_row(&mut self, u: f64) {
        if !u.is_finite() || self.row_at == (u, self.lb) {
            return;
        }
        self.row_at = (u, self.lb);
        let mut rhs = u - self.lb;
        let mut row: Vec<(usize, f64)> = Vec::with_capacity(self.terms.len());
        let mut mag = self.mag + u.abs();
        for t in &self.terms {
            let c = if t.up { t.w } else { -t.w };
            row.push((t.col, c));
            rhs += c * t.a;
            mag += (c * t.a).abs();
        }
        row.sort_by_key(|e| e.0);
        self.eng.set_rows(&self.q, vec![(row, rhs + EPS * mag, false)]);
    }

    /// 仮定 `assum` で 1 回解く。tainted な探索役の核は捨てる。打ち切り値に頼った分を `dep` に入れる
    fn solve(&mut self, host: &mut dyn Host, obj: &[(usize, f64)], assum: &[Lit], restarts: u64, ticks: f64, lim: &Limits) -> Under {
        let u = self.upper(host);
        self.put_row(u);
        // 置いた行が元の目的の制約と (許容の中で) 同じなら、元の目的の行を二重に見ない
        let obj: &[(usize, f64)] = if self.exact && EPS * self.mag <= 1e-6 { &[] } else { obj };
        let prm = Params { budget_ticks: ticks, deadline: lim.deadline, max_len: lim.max_len, obj, phase: Vec::new(), stop: lim.stop, max_restarts: restarts };
        let (r, eo) = self.eng.solve_under(&self.q, None, &prm, host, assum);
        self.st.calls += 1;
        self.st.conflicts += eo.conflicts;
        let r = super::lcgprimal::untaint(r, super::lcgprimal::taint_guard() && self.eng.is_tainted());
        if let Under::Unsat { cutoff, .. } = &r {
            // 行も学んだ節も、これまでに使った打ち切り値 (締まるだけ) に頼りうる
            if u.is_finite() || cutoff.is_some() {
                self.dep = self.dep.min(u).min(cutoff.map_or(f64::INFINITY, |c| c + self.q.offset));
            }
        }
        r
    }

    /// 仮定なしで閉じた: 打ち切り値より良い解はない
    fn close(&mut self) {
        self.lb = f64::INFINITY;
        self.done = true;
    }

    /// 項の下限 (仮定の値) を大域の境界に合わせて上げ、増えた分を LB に足す
    fn pull_bounds(&mut self) {
        (self.glo, self.gup) = self.eng.root_bounds();
        for t in &mut self.terms {
            let v = if t.up { self.glo[t.col] - t.a } else { t.a - self.gup[t.col] };
            if v > 0.0 {
                self.lb += t.w * v;
                self.mag += t.w * v;
                t.a = if t.up { self.glo[t.col] } else { self.gup[t.col] };
            }
        }
    }

    /// 項 `i` の違反が `k` 以下になれないと示した: 大域の境界を締め、伝播で締まったほかの項も取り込む
    fn raise(&mut self, i: usize, k: f64) {
        let (j, up, v) = self.terms[i].lit_k(k);
        self.st.units += 1;
        let l = if up { (j, false, v + 1.0) } else { (j, true, v - 1.0) };
        if self.eng.tighten_root(&self.q, &[l]) {
            self.pull_bounds();
        } else if !(super::lcgprimal::taint_guard() && self.eng.is_tainted()) {
            self.close();
        }
    }

    /// 項 `i` の下限を、「違反 ≤ k」の仮定を倍々の k で試して上げる。1 回の試しの手間は `t` まで。上がらなくなったら幅を半分にし、0 で終わる
    fn lift(&mut self, host: &mut dyn Host, obj: &[(usize, f64)], i: usize, t: f64, lim: &Limits, used: &dyn Fn() -> f64) {
        let mut k = 1.0f64;
        let mut grow = true;
        while !self.done && k >= 1.0 && used() < lim.ticks {
            let tm = &self.terms[i];
            let (l, h) = (self.glo[tm.col], self.gup[tm.col]);
            let room = if tm.up { h - tm.a } else { tm.a - l };
            if room <= 0.0 {
                return;
            }
            // 違反 ≤ k − 1 (k = 1 なら今の下限のまま)。幅を越える試しは何も言わないので幅まで
            let kk = k.min(room);
            let a = self.terms[i].lit_k(kk - 1.0);
            self.st.lifts += 1;
            match self.solve(host, obj, &[a], u64::MAX, t.min(lim.ticks - used()).max(0.0), lim) {
                Under::Unsat { core, .. } if core.is_empty() => self.close(),
                Under::Unsat { .. } => {
                    self.raise(i, kk - 1.0);
                    k = if grow { k * 2.0 } else { (k / 2.0).floor() };
                }
                r => {
                    if matches!(r, Under::Sat(_)) {
                        self.st.sats += 1;
                    }
                    grow = false;
                    k = (k / 2.0).floor();
                }
            }
        }
    }

    /// 核の文字を今の巡の仮定の項に戻す
    fn core_terms(&self, core: &[Lit]) -> Vec<usize> {
        let mut m: crate::fixhash::HashMap<(usize, bool, u64), usize> = Default::default();
        for (i, t) in self.terms.iter().enumerate() {
            if !self.in_core[i] {
                let l = t.lit();
                m.insert((l.0, l.1, l.2.to_bits()), i);
            }
        }
        let mut v: Vec<usize> = core.iter().filter_map(|l| m.get(&(l.0, l.1, l.2.to_bits())).copied()).collect();
        v.sort_unstable();
        v.dedup();
        v
    }

    /// 巡の終わり: core ごとに新しい列 s (違反の和、s ≥ 1) と行を足し、重みを付け直す。新しい項の番号の始めを返す
    fn end_round(&mut self) -> usize {
        self.in_core.iter_mut().for_each(|b| *b = false);
        if self.round.is_empty() {
            return self.terms.len();
        }
        let q = &mut self.q;
        // 根の境界 (打ち切り値に頼る。`dep` に入れてある) を問題の境界にして、列と行を後ろに足す (行・列の表は写さずに足す)
        (q.col_lo, q.col_up) = self.eng.root_bounds();
        let mut new_terms = Vec::new();
        for (mut row, rhs, w) in std::mem::take(&mut self.round) {
            let (s, i) = (q.n, q.m);
            // s = Σσx − rhs の上限
            let hi: f64 = row.iter().map(|&(j, c)| if c > 0.0 { q.col_up[j] } else { -q.col_lo[j] }).sum::<f64>() - rhs;
            q.col_lo.push(1.0);
            q.col_up.push(hi.max(1.0));
            q.cost.push(0.0);
            q.is_int.push(true);
            row.push((s, -1.0));
            row.sort_by_key(|e| e.0);
            q.cols.push(Vec::new());
            for &(j, c) in &row {
                q.cols[j].push((i, c));
            }
            q.nnz += row.len();
            q.rows.push(row);
            q.row_lo.push(rhs);
            q.row_up.push(rhs);
            (q.n, q.m, q.nint) = (q.n + 1, q.m + 1, q.nint + 1);
            new_terms.push(Term { col: s, up: true, a: 1.0, w });
        }
        // 列の数・行で決まる覚え書きは捨てる
        q.pre = None;
        q.col_tags = None;
        let wmax = self.terms.iter().chain(&new_terms).map(|t| t.w).fold(0.0, f64::max);
        // 重みの引き算の残り (元の重みの丸めの程度) は 0 とみなして項を外す (違反は 0 以上なので下界は正しいまま。目的の行も弱くなるだけ)
        self.terms.retain(|t| t.w > 1e-12 * wmax.max(1.0));
        let first = self.terms.len();
        self.terms.extend(new_terms);
        self.in_core = vec![false; self.terms.len()];
        self.st.rebuilds += 1;
        self.row_at = (f64::NAN, f64::NAN);
        if !self.eng.extend(&self.q) {
            if !(super::lcgprimal::taint_guard() && self.eng.is_tainted()) {
                self.close();
            }
        } else {
            self.pull_bounds();
        }
        first
    }

    fn free(&self, t: &Term) -> bool {
        self.glo[t.col] < self.gup[t.col]
    }

    /// 重み `a` の層: `a` 以下で `a` の半分より大きい重みをまとめ、その最小を閾値にする (重みの種類が多い問題で 1 種ずつ下りない)
    fn set_layer(&mut self, a: f64) {
        self.tau = self.terms.iter().filter(|t| t.w <= a && t.w > a / 2.0 && self.free(t)).map(|t| t.w).fold(a, f64::min);
    }

    /// 次の層へ下りる。無ければ偽
    fn lower_tau(&mut self) -> bool {
        let a = self.terms.iter().filter(|t| t.w < self.tau && t.w > 0.0 && self.free(t)).map(|t| t.w).fold(f64::NEG_INFINITY, f64::max);
        if a.is_finite() {
            self.set_layer(a);
        }
        a.is_finite()
    }

    fn top_tau(&mut self) {
        let m = self.terms.iter().filter(|t| self.free(t)).map(|t| t.w).fold(0.0, f64::max);
        self.set_layer(m);
    }

    /// core を 1 本取るか、層を 1 つ動かす。`obj` は元の問題の目的の項
    pub(crate) fn step(&mut self, host: &mut dyn Host, obj: &[(usize, f64)], lim: &Limits) -> Step {
        if self.done {
            return Step::Done;
        }
        let t0 = crate::ticks::total();
        let used = move || crate::ticks::total() - t0;
        if self.eng.closed() {
            if !(super::lcgprimal::taint_guard() && self.eng.is_tainted()) {
                let u = self.upper(host);
                self.dep = self.dep.min(u);
                self.close();
            }
            self.done = true;
            return Step::Done;
        }
        if self.eng.is_tainted() {
            // 確かめられない葉を諦めた節に頼る探索役の核は使えない: 溜めを空にして、外した葉も探す範囲に戻す
            self.eng.reset_pool(&self.q, &[]);
            self.row_at = (f64::NAN, f64::NAN);
        }
        let mut assum: Vec<(f64, Lit)> = (0..self.terms.len()).filter(|&i| !self.in_core[i] && self.terms[i].w >= self.tau && self.free(&self.terms[i])).map(|i| (self.terms[i].w, self.terms[i].lit())).collect();
        if assum.is_empty() {
            if !self.round.is_empty() {
                self.finish_round(host, obj, lim, &used);
            } else if !self.lower_tau() {
                // 仮定にする項がない: 残るのは打ち切り値より良い解の探索だけで、下界の役の仕事は終わり
                self.top_tau();
                if self.tau <= 0.0 {
                    self.done = true;
                    return Step::Done;
                }
            }
            return Step::More;
        }
        // 重い項から置く (後の方の項ほど核に入りにくい)
        assum.sort_by(|a, b| b.0.total_cmp(&a.0));
        let assum: Vec<Lit> = assum.into_iter().map(|e| e.1).collect();
        let r = self.solve(host, obj, &assum, self.span, lim.ticks, lim);
        let cost = used();
        match r {
            Under::Unsat { core, .. } if core.is_empty() => self.close(),
            Under::Unsat { mut core, .. } => {
                // 縮め: 順を逆にして解き直す。見つけるのに使った手間まで、小さくなる間
                while core.len() > 1 && used() < 2.0 * cost {
                    let rev: Vec<Lit> = core.iter().rev().copied().collect();
                    match self.solve(host, obj, &rev, u64::MAX, (2.0 * cost - used()).min(lim.ticks - used()).max(0.0), lim) {
                        Under::Unsat { core: c, .. } if c.is_empty() => {
                            self.close();
                            return Step::Done;
                        }
                        Under::Unsat { core: c, .. } if c.len() < core.len() => core = c,
                        _ => break,
                    }
                }
                let ks = self.core_terms(&core);
                match ks.len() {
                    0 => {}
                    1 => {
                        self.raise(ks[0], 0.0);
                        if !self.done {
                            self.lift(host, obj, ks[0], cost, lim, &used);
                        }
                    }
                    n => {
                        let w = ks.iter().map(|&i| self.terms[i].w).fold(f64::INFINITY, f64::min);
                        let sg = |t: &Term| if t.up { 1.0 } else { -1.0 };
                        let row: Vec<(usize, f64)> = ks.iter().map(|&i| (self.terms[i].col, sg(&self.terms[i]))).collect();
                        let rhs: f64 = ks.iter().map(|&i| sg(&self.terms[i]) * self.terms[i].a).sum();
                        for &i in &ks {
                            self.in_core[i] = true;
                            self.terms[i].w -= w;
                        }
                        self.lb += w;
                        self.mag += w * (n + 1) as f64;
                        self.st.cores += 1;
                        self.st.core_len += n as u64;
                        self.round.push((row, rhs, w));
                    }
                }
            }
            Under::Sat(_) => {
                self.st.sats += 1;
                let u = self.upper(host);
                if !self.round.is_empty() {
                    self.finish_round(host, obj, lim, &used);
                } else if !self.lower_tau() {
                    // 一番下の層で解が出た。打ち切り値が締まったなら同じ仮定で続ける (次は矛盾して核が出るか、閉じる)。締まらないなら終わり
                    if self.sat_at == u {
                        self.done = true;
                        return Step::Done;
                    }
                    self.sat_at = u;
                }
            }
            Under::Budget | Under::Cube(_) => {
                self.st.budgets += 1;
                if used() >= lim.ticks || lim.deadline.is_some_and(|d| Instant::now() >= d) || lim.stop.is_some_and(|s| s.load(std::sync::atomic::Ordering::Relaxed)) {
                    return Step::Stopped;
                }
                if !self.round.is_empty() {
                    self.finish_round(host, obj, lim, &used);
                } else if !self.lower_tau() {
                    self.span = self.span.saturating_mul(2);
                    self.top_tau();
                }
            }
        }
        if self.done {
            Step::Done
        } else {
            Step::More
        }
    }

    /// 巡を終え、新しい列の下限を上げる (試しの手間は、その巡の後の 1 回の伝播に見合う分 = 作り直しの手間まで)
    fn finish_round(&mut self, host: &mut dyn Host, obj: &[(usize, f64)], lim: &Limits, used: &dyn Fn() -> f64) {
        let k0 = crate::ticks::total();
        let first = self.end_round();
        let t = crate::ticks::total() - k0;
        for i in first..self.terms.len() {
            if self.done || used() >= lim.ticks {
                break;
            }
            self.lift(host, obj, i, t, lim, used);
        }
        // 重みの分けで上の層に項が残りうる
        if !self.done {
            let m = self.terms.iter().filter(|t| self.free(t)).map(|t| t.w).fold(0.0, f64::max);
            self.tau = self.tau.min(m);
        }
    }

    pub(crate) fn line(&self) -> String {
        let s = &self.st;
        format!(
            "bound {:.10e} (lb {:.10e} dep {:.6e}) terms {} tau {:.4e} span {} calls {} units {} cores {} (avg len {:.1}) lifts {} sats {} budgets {} conflicts {} rebuilds {} columns +{} tainted {} done {}",
            self.bound(),
            self.lb,
            self.dep,
            self.terms.len(),
            self.tau,
            self.span,
            s.calls,
            s.units,
            s.cores,
            s.core_len as f64 / s.cores.max(1) as f64,
            s.lifts,
            s.sats,
            s.budgets,
            s.conflicts,
            s.rebuilds,
            self.q.n - self.n0,
            self.eng.is_tainted(),
            self.done
        )
    }
}

/// 下界の記録 (時計, 下界)。時計はどちらも同じ物差し (複数スレッドは秒、1 スレッドは手間)
#[derive(Default)]
struct Hist(Vec<(f64, f64)>);

impl Hist {
    fn note(&mut self, t: f64, v: f64) {
        if self.0.last().is_none_or(|e| v > e.1) {
            self.0.push((t, v));
        }
    }
    /// 時計 `t` での値
    fn at(&self, t: f64) -> f64 {
        let k = self.0.partition_point(|e| e.0 <= t);
        if k > 0 { self.0[k - 1].1 } else { f64::NEG_INFINITY }
    }
    /// `now` から `h` 先の見込み: 今までの後ろ半分の伸びが続くとした値と、その伸び (1 単位あたり)
    fn forecast(&self, now: f64, h: f64) -> (f64, f64) {
        let v = self.at(now);
        // 値のない間 (根の LP の前の木など) は、最初の値からの伸び
        let (t0, v0) = match self.0.iter().find(|e| e.1.is_finite()) {
            Some(&e) if e.0 > now / 2.0 => e,
            _ => (now / 2.0, self.at(now / 2.0)),
        };
        let r = if now > t0 && v.is_finite() && v0.is_finite() { (v - v0) / (now - t0) } else { 0.0 };
        (v + r * h, r)
    }
}

/// core の役を続けるかの決め (決め打ちの値は置かない): 下界の伸び ÷ 手間を木と比べる。どちらも「使った時計の後ろ半分の伸びが、これまでの経過と
/// 同じ長さ (残りが短ければ残り) 続く」とした下界の見込みを出し、core の見込みが木 (LCG の節の効きを含む全体の下界) を越えるなら続ける。
/// 越えなければ休み、経過が倍になったら 1 回だけ試し直す
#[derive(Default)]
pub(crate) struct Alloc {
    core: Hist,
    tree: Hist,
    /// core の役が使った時計
    pub used: f64,
    /// 休んでいるなら、試し直す経過
    rest: Option<f64>,
    pub rests: u64,
}

impl Alloc {
    pub(crate) fn note_tree(&mut self, elapsed: f64, lb: f64) {
        self.tree.note(elapsed, lb);
    }

    /// 今、役を回すか
    pub(crate) fn want(&self, elapsed: f64) -> bool {
        self.rest.is_none_or(|r| elapsed >= r)
    }

    /// 1 回回した後: 使った時計 `dt`・示した下界 `lb` を記し、続けるかを決める。`cap` は打ち切り値 (これ以上の下界は同じ)、`left` は残り
    pub(crate) fn after(&mut self, dt: f64, lb: f64, elapsed: f64, left: f64, cap: f64) {
        self.used += dt;
        self.core.note(self.used, lb);
        let h = elapsed.min(left).max(0.0);
        let (fc, rc) = self.core.forecast(self.used, h);
        let (ft, rt) = self.tree.forecast(elapsed, h);
        let (vc, vt) = (self.core.at(self.used), self.tree.at(elapsed));
        let go = if fc >= cap && ft >= cap {
            // どちらも閉じる見込み: 早く着く方
            (cap - vc) / rc.max(f64::MIN_POSITIVE) <= (cap - vt) / rt.max(f64::MIN_POSITIVE)
        } else {
            fc > ft
        };
        self.rest = if go { None } else { Some(2.0 * elapsed) };
        self.rests += !go as u64;
    }
}

use super::lcg::Leaf;
use super::lcgthread::{self, LeafLp};
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::{Arc, Mutex};

/// 専用のスレッドと主の間の受け渡し箱 (値は定数項を除いた目的の空間の打ち切り値と、定数項込みの下界)
pub(crate) struct Share {
    stop: AtomicBool,
    halt: Arc<AtomicBool>,
    limit: AtomicU64,
    /// 示した下界 (定数項込み)
    lb: AtomicU64,
    /// 主が書く全体の下界 (定数項込み)
    tree_lb: AtomicU64,
    sol: Mutex<Option<(f64, Vec<f64>)>>,
    phase: Mutex<Option<Vec<f64>>>,
    /// LCG の専用スレッドの受け渡し箱 (打ち切り値を木と同じ速さで読み、木の段では枠を借りる)
    lcg: Mutex<Option<Arc<lcgthread::Shared>>>,
}

impl Share {
    pub(crate) fn lb(&self) -> f64 {
        f64::from_bits(self.lb.load(Ordering::Acquire))
    }
    pub(crate) fn post(&self, limit: f64, tree_lb: f64) {
        self.limit.store(limit.to_bits(), Ordering::Relaxed);
        self.tree_lb.store(tree_lb.to_bits(), Ordering::Relaxed);
    }
    pub(crate) fn take_sol(&self) -> Option<Vec<f64>> {
        self.sol.lock().unwrap().take().map(|e| e.1)
    }
    pub(crate) fn post_phase(&self, x: &[f64]) {
        *self.phase.lock().unwrap() = Some(x.to_vec());
    }
    pub(crate) fn set_lcg(&self, l: Option<Arc<lcgthread::Shared>>) {
        *self.lcg.lock().unwrap() = l;
    }
}

pub(crate) struct Handle {
    pub sh: Arc<Share>,
    th: Option<std::thread::JoinHandle<()>>,
    _mg: Option<crate::memguard::Token>,
}

impl Handle {
    pub(crate) fn stop_join(&mut self) {
        self.sh.stop.store(true, Ordering::Relaxed);
        self.sh.halt.store(true, Ordering::Relaxed);
        if let Some(t) = self.th.take() {
            t.thread().unpark();
            let _ = t.join();
        }
        if let Some(l) = self.sh.lcg.lock().unwrap().as_ref() {
            l.core_busy.store(false, Ordering::Release);
        }
    }
}

impl Drop for Handle {
    fn drop(&mut self) {
        self.stop_join();
    }
}

/// 専用のスレッドの探索役からの問い合わせ
struct TH<'a> {
    p: &'a MipProblem,
    sh: &'a Share,
    lcg: Option<Arc<lcgthread::Shared>>,
    own: f64,
    best: f64,
    lp: Option<crate::simplex::mip_lp::TwoStageLp>,
    x0: Vec<f64>,
    deadline: Option<Instant>,
}

impl Host for TH<'_> {
    fn limit(&self) -> f64 {
        let l = self.lcg.as_ref().map_or(f64::INFINITY, |l| l.limit());
        f64::from_bits(self.sh.limit.load(Ordering::Relaxed)).min(l).min(self.own)
    }
    fn on_solution(&mut self, x: &[f64]) {
        let x = &x[..self.p.n];
        let z = self.p.objective(x) - self.p.offset;
        if z < self.best {
            self.best = z;
            let l = self.lcg.as_ref().and_then(|l| l.rule_limit(z + self.p.offset)).unwrap_or(z);
            self.own = self.own.min(l);
            let mut g = self.sh.sol.lock().unwrap();
            if g.as_ref().is_none_or(|e| z < e.0) {
                *g = Some((z, x.to_vec()));
            }
        }
    }
    fn leaf(&mut self, d: &Domain) -> Leaf {
        let limit = self.limit();
        match lcgthread::solve_leaf(&mut self.lp, self.p, &d.lo, &d.up, &self.x0, limit, self.deadline, None, true) {
            LeafLp::Feas(mut x) => {
                // 足した列は行で決まっている (整数列は全部決まった葉)
                x.extend_from_slice(&d.lo[self.p.n..]);
                Leaf::Feasible(x)
            }
            LeafLp::Inf(r) => Leaf::Infeasible(r.map(|(c, rhs, tol)| (c, rhs + tol))),
            LeafLp::Unk => Leaf::Unknown,
        }
    }
}

/// 専用のスレッドを起こす (根の定義域 `dom` から)。写しのメモリを持てなければ起こさない
pub(crate) fn spawn(p: Arc<MipProblem>, dom: Domain, phase: Vec<f64>, max_len: usize, limit: f64, deadline: Option<Instant>, start: Instant, verbose: bool) -> Option<Handle> {
    let mg = if crate::memguard::on() {
        Some(crate::memguard::acquire(crate::memguard::Kind::Worker, crate::memguard::est_copy(p.m, p.n, p.nnz))?)
    } else {
        None
    };
    let sh = Arc::new(Share {
        stop: AtomicBool::new(false),
        halt: Default::default(),
        limit: AtomicU64::new(limit.to_bits()),
        lb: AtomicU64::new(f64::NEG_INFINITY.to_bits()),
        tree_lb: AtomicU64::new(f64::NEG_INFINITY.to_bits()),
        sol: Mutex::new(None),
        phase: Mutex::new(None),
        lcg: Mutex::new(None),
    });
    let sh2 = sh.clone();
    let th = std::thread::Builder::new()
        .name("core2".into())
        .spawn(crate::mip::domain::own(move || {
            crate::cancel::with_deadline(deadline, move || {
                crate::cancel::install_halt(sh2.halt.clone());
                run(&p, dom, phase, max_len, &sh2, deadline, start, verbose);
                if let Some(l) = sh2.lcg.lock().unwrap().as_ref() {
                    l.core_busy.store(false, Ordering::Release);
                }
            })
        }))
        .ok()?;
    Some(Handle { sh, th: Some(th), _mg: mg })
}

#[allow(clippy::too_many_arguments)]
fn run(p: &MipProblem, dom: Domain, phase: Vec<f64>, max_len: usize, sh: &Share, deadline: Option<Instant>, start: Instant, verbose: bool) {
    let Some(mut r) = Core2::new(p, &dom, phase) else {
        if verbose {
            eprintln!("MIP: CORE2: not applicable ({:.2}s)", start.elapsed().as_secs_f64());
        }
        return;
    };
    drop(dom);
    if verbose {
        eprintln!("MIP: CORE2: start ({:.2}s) {}", start.elapsed().as_secs_f64(), r.line());
    }
    let obj: Vec<(usize, f64)> = (0..p.n).filter(|&j| p.cost[j] != 0.0).map(|j| (j, p.cost[j])).collect();
    let mut h = TH { p, sh, lcg: None, own: f64::INFINITY, best: f64::INFINITY, lp: None, x0: Vec::new(), deadline };
    let mut al = Alloc::default();
    let mut shown = f64::NEG_INFINITY;
    // 1 回の手間の上限: これまでに使った手間 (最初は 1 区切り)
    let mut spent = 0.0f64;
    let mut logged = 0.0f64;
    let stopped = || sh.stop.load(Ordering::Relaxed) || deadline.is_some_and(|d| Instant::now() >= d);
    while !stopped() {
        h.lcg = sh.lcg.lock().unwrap().clone();
        let now = start.elapsed().as_secs_f64();
        al.note_tree(now, f64::from_bits(sh.tree_lb.load(Ordering::Relaxed)));
        if !al.want(now) {
            if let Some(l) = &h.lcg {
                l.core_busy.store(false, Ordering::Release);
            }
            std::thread::park_timeout(std::time::Duration::from_millis(5));
            continue;
        }
        // 木の段では LCG の枠を借りる (LCG のスレッドと入れ替わりのスレッドが休む。使うコアの数は同じ)
        if let Some(l) = h.lcg.as_ref().filter(|l| l.swing.load(Ordering::Relaxed)) {
            l.core_busy.store(true, Ordering::Release);
        }
        if let Some(x) = sh.phase.lock().unwrap().take() {
            r.set_phase(&x);
            h.x0 = x;
        }
        let (t, k0) = (Instant::now(), crate::ticks::total());
        let lim = Limits { ticks: if spent > 0.0 { spent } else { f64::INFINITY }, deadline, stop: Some(&sh.stop), max_len };
        let s = r.step(&mut h, &obj, &lim);
        spent += crate::ticks::total() - k0;
        let b = r.bound();
        if b > shown {
            shown = b;
            sh.lb.store(b.to_bits(), Ordering::Release);
        }
        let now = start.elapsed().as_secs_f64();
        let left = deadline.map_or(f64::INFINITY, |d| d.saturating_duration_since(Instant::now()).as_secs_f64());
        al.after(t.elapsed().as_secs_f64(), b, now, left, r.upper(&h));
        if verbose && now >= 1.1 * logged {
            logged = now;
            eprintln!("MIP: CORE2: {now:.2}s used {:.2}s rests {} tree {:.10e} {}", al.used, al.rests, f64::from_bits(sh.tree_lb.load(Ordering::Relaxed)), r.line());
        }
        if s == Step::Done {
            break;
        }
    }
    if verbose {
        eprintln!("MIP: CORE2: end ({:.2}s) used {:.2}s rests {} {}", start.elapsed().as_secs_f64(), al.used, al.rests, r.line());
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    struct H<'a> {
        p: &'a MipProblem,
        best: f64,
    }
    impl Host for H<'_> {
        fn limit(&self) -> f64 {
            self.best - 0.5
        }
        fn on_solution(&mut self, x: &[f64]) {
            let z = (0..self.p.n).map(|j| self.p.cost[j] * x[j]).sum::<f64>();
            self.best = self.best.min(z);
        }
        fn leaf(&mut self, _d: &Domain) -> Leaf {
            Leaf::Unknown
        }
    }

    /// 役を終わりまで回す。途中のどの時点の下界も `opt` を越えないことを確かめる
    fn drive(p: &MipProblem, opt: f64) -> Option<(Core2, f64)> {
        let mut dom = Domain::new(p);
        if !dom.propagate(p) {
            assert!(opt.is_infinite());
            return None;
        }
        let mut r = Core2::new(p, &dom, p.col_lo.clone())?;
        let obj: Vec<(usize, f64)> = (0..p.n).filter(|&j| p.cost[j] != 0.0).map(|j| (j, p.cost[j])).collect();
        let mut h = H { p, best: f64::INFINITY };
        let dl = Instant::now() + std::time::Duration::from_secs(20);
        let lim = Limits { ticks: f64::INFINITY, deadline: Some(dl), stop: None, max_len: 100 };
        while r.step(&mut h, &obj, &lim) == Step::More {
            assert!(r.bound() <= opt + 1e-6, "bound {} > opt {opt}: {}", r.bound(), r.line());
        }
        assert!(r.bound() <= opt + 1e-6, "bound {} > opt {opt}: {}", r.bound(), r.line());
        Some((r, h.best))
    }

    fn run(p: &MipProblem, opt: f64) -> (Core2, f64) {
        drive(p, opt).expect("core role")
    }

    /// 集合被覆: 3 つの要素 {0,1,2} を、集合 A={0,1}・B={1,2}・C={0,2}・D={0,1,2} (費用 1,1,1,3) で覆う。最適は 2 (A+B など)
    #[test]
    fn set_cover_bound_is_optimum() {
        // 列 0..4 = A,B,C,D。行: 要素 e は覆う集合の和 ≥ 1
        let p = MipProblem::from_rows(
            vec![0.0; 4],
            vec![1.0; 4],
            vec![1.0, 1.0, 1.0, 3.0],
            0.0,
            1.0,
            vec![true; 4],
            vec![vec![(0, 1.0), (2, 1.0), (3, 1.0)], vec![(0, 1.0), (1, 1.0), (3, 1.0)], vec![(1, 1.0), (2, 1.0), (3, 1.0)]],
            vec![1.0; 3],
            vec![f64::INFINITY; 3],
        );
        let (r, best) = run(&p, 2.0);
        assert!(r.done);
        // 下界は最適値 2 を越えない。役は最適値まで上げて解を見つけるか、打ち切り値で閉じる
        assert!(r.bound() <= 2.0 + 1e-9, "{}", r.line());
        assert_eq!(best, 2.0, "{}", r.line());
        assert!(r.bound() >= 2.0 - 1e-9 || r.bound() >= best - 0.5 - 1e-9, "{}", r.line());
    }

    /// 重みの違う項と、c < 0 の項 (最大化を最小化にした形): min 2a + 3b − c、a + b ≥ 1、c ≤ a。最適は a=1,b=0,c=1 で 1
    #[test]
    fn weighted_and_negative_terms() {
        let p = MipProblem::from_rows(
            vec![0.0; 3],
            vec![1.0; 3],
            vec![2.0, 3.0, -1.0],
            0.0,
            1.0,
            vec![true; 3],
            vec![vec![(0, 1.0), (1, 1.0)], vec![(0, -1.0), (2, 1.0)]],
            vec![1.0, f64::NEG_INFINITY],
            vec![f64::INFINITY, 0.0],
        );
        let (r, best) = run(&p, 1.0);
        assert!(r.done, "{}", r.line());
        assert_eq!(best, 1.0, "{}", r.line());
        assert!(r.bound() <= 1.0 + 1e-9, "{}", r.line());
    }

    /// 一般の整数列: min x + y、x + y ≥ 5、0 ≤ x, y ≤ 10。最適は 5 (core が 5 回重なって新しい列の値が上がる)
    #[test]
    fn general_integer_stacked_cores() {
        let p = MipProblem::from_rows(vec![0.0; 2], vec![10.0; 2], vec![1.0, 1.0], 0.0, 1.0, vec![true; 2], vec![vec![(0, 1.0), (1, 1.0)]], vec![5.0], vec![f64::INFINITY]);
        let (r, best) = run(&p, 5.0);
        assert!(r.done, "{}", r.line());
        assert_eq!(best, 5.0, "{}", r.line());
        assert!(r.bound() <= 5.0 + 1e-9, "{}", r.line());
    }

    /// 乱数の小さな問題 (0-1 と一般の整数、被覆と詰め込みの行、重みは 1〜4、c < 0 の項も混ぜる) を、目的をそのまま持つ形・1 本の列 z に
    /// 等式でまとめた形・下から押さえる不等式でまとめた形 (符号を裏返した形も) で作り、示した下界が全探索の最適値を越えないこと、
    /// 終わったなら見つけた解が最適値であることを確かめる
    #[test]
    fn random_bound_never_exceeds_optimum() {
        let mut st = 12345u64;
        let mut rnd = |k: u64| {
            st ^= st << 13;
            st ^= st >> 7;
            st ^= st << 17;
            st % k
        };
        let (mut ran, mut cores, mut proved) = (0, 0, 0);
        for case in 0..1200 {
            let n = 3 + rnd(5) as usize;
            let m = 1 + rnd(6) as usize;
            let up: Vec<f64> = (0..n).map(|_| if rnd(4) == 0 { 3.0 } else { 1.0 }).collect();
            let cost: Vec<f64> = (0..n).map(|_| (1 + rnd(4)) as f64 * if rnd(5) == 0 { -1.0 } else { 1.0 }).collect();
            let (mut rows, mut rlo, mut rup) = (Vec::new(), Vec::new(), Vec::new());
            for _ in 0..m {
                let row: Vec<(usize, f64)> = (0..n).filter_map(|j| (rnd(2) == 0).then(|| (j, if rnd(6) == 0 { 2.0 } else { 1.0 }))).collect();
                if row.is_empty() {
                    continue;
                }
                let k = row.len() as f64;
                if rnd(3) > 0 {
                    rlo.push((1 + rnd(3)) as f64);
                    rup.push(f64::INFINITY);
                } else {
                    rlo.push(f64::NEG_INFINITY);
                    rup.push((k - 1.0).max(1.0));
                }
                rows.push(row);
            }
            // 全探索
            let mut opt = f64::INFINITY;
            let mut x = vec![0.0; n];
            'all: loop {
                let ok = rows.iter().enumerate().all(|(r, row)| {
                    let a: f64 = row.iter().map(|&(j, c)| c * x[j]).sum();
                    a >= rlo[r] - 1e-9 && a <= rup[r] + 1e-9
                });
                if ok {
                    opt = opt.min((0..n).map(|j| cost[j] * x[j]).sum());
                }
                for j in 0..n {
                    if x[j] < up[j] {
                        x[j] += 1.0;
                        continue 'all;
                    }
                    x[j] = 0.0;
                }
                break;
            }
            let form = case % 4;
            let p = if form == 0 {
                MipProblem::from_rows(vec![0.0; n], up, cost, 0.0, 1.0, vec![true; n], rows, rlo, rup)
            } else {
                // 1: z − Σcx = 0、2: z − Σcx ≥ 0、3: 費用 −1 の列 y = −z で y + Σcx ≤ 0
                let s = if form == 3 { -1.0 } else { 1.0 };
                let mut row: Vec<(usize, f64)> = (0..n).map(|j| (j, -s * cost[j])).collect();
                row.push((n, 1.0));
                rows.push(row);
                rlo.push(if form == 3 { f64::NEG_INFINITY } else { 0.0 });
                rup.push(if form == 2 { f64::INFINITY } else { 0.0 });
                let (mut lo, mut u2, mut c2) = (vec![0.0; n + 1], up, vec![0.0; n + 1]);
                lo[n] = -1000.0;
                u2.push(1000.0);
                c2[n] = s;
                let p = MipProblem::from_rows(lo, u2, c2, 0.0, 1.0, vec![true; n + 1], rows, rlo, rup);
                let o = expand(&p, &p.col_lo, &p.col_up);
                assert_eq!((o.n_exp, o.exact, o.c[n]), (1, form == 1, 0.0));
                assert!((0..n).all(|j| o.c[j] == cost[j]), "{:?} {cost:?}", o.c);
                p
            };
            let Some((r, best)) = drive(&p, opt) else { continue };
            ran += 1;
            cores += r.st.cores;
            if r.done && r.exact {
                assert_eq!(best, opt, "case {case}: {}", r.line());
                proved += 1;
            }
        }
        // 空回りの試験になっていないこと
        assert!(ran > 300 && cores > 100 && proved > 100, "ran {ran} cores {cores} proved {proved}");
    }

    /// 効く側の行が 2 本ある列 (min-max) は展開しない。連続列の定義も展開する
    #[test]
    fn expand_conditions() {
        let inf = f64::INFINITY;
        // z ≥ x0 + x1、z ≥ x2 (2 本)
        let p = MipProblem::from_rows(vec![0.0; 4], vec![1.0, 1.0, 1.0, 9.0], vec![0.0, 0.0, 0.0, 1.0], 0.0, 1.0, vec![true; 4], vec![vec![(0, -1.0), (1, -1.0), (3, 1.0)], vec![(2, -1.0), (3, 1.0)]], vec![0.0; 2], vec![inf; 2]);
        assert_eq!(expand(&p, &p.col_lo, &p.col_up).n_exp, 0);
        // 連続の z = 2 x0 + 3 x1 + 1、費用 2 → 4 x0 + 6 x1 + 2
        let p = MipProblem::from_rows(vec![0.0; 3], vec![1.0, 1.0, 9.0], vec![0.0, 0.0, 2.0], 0.0, 1.0, vec![true, true, false], vec![vec![(0, -2.0), (1, -3.0), (2, 1.0)]], vec![1.0], vec![1.0]);
        let o = expand(&p, &p.col_lo, &p.col_up);
        assert_eq!((o.c, o.base, o.exact), (vec![4.0, 6.0, 0.0], 2.0, true));
    }

    /// 配分: 木の方が伸びていれば休み、経過が倍になるまで試し直さない。core だけが伸びていれば続ける
    #[test]
    fn alloc_follows_yield() {
        let mut a = Alloc::default();
        a.note_tree(1.0, 0.0);
        a.note_tree(10.0, 9.0);
        a.after(1.0, 1.0, 10.0, 1000.0, f64::INFINITY);
        assert!(!a.want(19.0) && a.want(20.0));
        let mut a = Alloc::default();
        a.note_tree(1.0, 0.0);
        for t in 1..10 {
            a.after(1.0, t as f64, t as f64, 1000.0, f64::INFINITY);
            assert!(a.want(t as f64));
        }
    }
}
