//! 試作 `ENOMOTO_MIP_CORE` (既定オフ、analysis/core_20261202 の 3.5 節の段 1): core の役。
//! CP-SAT の core の作業者 (optimization.cc の一般のループ) と同じく、目的の項を仮定として置いて LCG の探索役 ([`super::lcg::Engine`]、
//! 段 0 の `solve_under`) で探し、仮定の部分集合 (core) から下界を上げる。
//!
//! - **項:** 目的の整数列の項 cⱼxⱼ ごとに、向き σ (c > 0 なら +1、c < 0 なら −1)、仮定の値 a (c > 0 なら下限、c < 0 なら上限)、
//!   重み w = |c| を持つ。仮定は `σ x ≤ σ a` (違反 v = σ (x − a) ≥ 0 が 0)。
//! - **不変式:** 打ち切り値より良い (目的値 ≤ U の) 解 x では、`目的値 ≥ LB + Σ_t w_t v_t` (各 v_t ≥ 0 は大域の境界で成り立つ)。
//!   始めは LB = 定数項 + Σ c × (向きの側の境界) (連続列の項も境界で数える)。
//! - **core:** 仮定の部分集合 K が同時に成り立たない ⇒ K の少なくとも 1 項で v_t ≥ 1 (整数列)。w = K の重みの最小として、
//!   新しい整数列 s = Σ_{t∈K} v_t (行 `Σ σ_t x_t − s = Σ σ_t a_t`、s ≥ 1) を足し、LB += w、K の各項の重みから w を引き、
//!   s を重み w・仮定の値 1 の新しい項にする (OLL、WPM1 の分け)。不変式は保たれる。
//! - **WCE:** 1 巡の中では、見つけた core の項を仮定から外して続けて探し (互いに素な core)、巡の終わりにまとめて列と行を足す
//!   ([`super::lcg::Engine::rebuild`] を巡ごとに 1 回)。
//! - **層分け (DESCENT):** 重みが閾値 τ 以上の項だけを仮定にする。τ は最大の重みから始め、core の出ない巡 (仮定を満たす解が出た) の
//!   後に「今の τ より小さい重みのうち最大」に下げる。最小の重みまで下げて解が出たら、役は終わる。
//! - **下界の正しさ:** core が打ち切り値 U (定数項を除いた目的の上界) に頼ったなら、下界は「目的値 ≤ U の解について」だけ言える。
//!   そこで示す下界は `min(LB, U + 定数項)` (頼った U の最小。打ち切り値は締まるだけ)。s ≥ 1 も同じ U に頼るので、以後の core もこの最小に含める。
//!   core が空 (仮定なしで閉じた) なら、U 未満の解は無い。
//! - 新しい閾値は無い。連続列の葉の確かめは木の求解 (`Host::leaf`) に任せる (hybrid の README 4.1 節の約束)。
use super::conflict_pool::Lit;
use super::domain::Domain;
use super::lcg::{Engine, Host, Params, Under};
use super::problem::MipProblem;

/// 既定オフ。`ENOMOTO_MIP_CORE=1` で `ENOMOTO_MIP_HYBRID` の `t` の腕に core の役を足す (`0`・`off` は足さない)
pub(crate) fn core_on() -> bool {
    env_str!("ENOMOTO_MIP_CORE").is_some_and(|v| v != "0" && v != "off")
}

/// `ENOMOTO_MIP_CORE` の値の文字: `r` = 目的を根の LP の双対で付け直す (被約費用の目的。analysis/core_20261202 の 3.3 節の段 4)
pub(crate) fn core_has(c: char) -> bool {
    env_str!("ENOMOTO_MIP_CORE").is_some_and(|v| v.contains(c))
}

/// 項 (目的の整数列の項か、OLL の新しい列)
#[derive(Clone, Debug)]
struct Term {
    col: usize,
    /// 向き σ が +1 (仮定は上限 `x ≤ a`) か
    up: bool,
    a: f64,
    w: f64,
}

impl Term {
    fn lit(&self) -> Lit {
        (self.col, self.up, self.a)
    }
    /// 違反 v の上限 (列の境界から。無限もある)
    fn vmax(&self, q: &MipProblem) -> f64 {
        if self.up {
            q.col_up[self.col] - self.a
        } else {
            self.a - q.col_lo[self.col]
        }
    }
}

/// 1 回の呼び出しの結果
#[derive(Debug, Default, Clone, Copy)]
pub(crate) struct Pull {
    /// 示した下界 (定数項込み、打ち切り値に頼った分は抑えた値) が上がったか
    pub(crate) raised: bool,
    /// この呼び出しで見つけた core の数
    pub(crate) cores: u64,
    /// 巡の終わりに足し直した回数と、その手間
    pub(crate) rebuilds: u64,
    pub(crate) rebuild_ticks: f64,
    /// 探索役の衝突・決定・見つけた解の数 (この呼び出しの分)
    pub(crate) conflicts: u64,
    pub(crate) decisions: u64,
    pub(crate) sats: u64,
    /// 最後に置いた仮定の数
    pub(crate) n_assum: usize,
}

pub(crate) struct CoreRole {
    /// 足した列と行を含む問題 (元の問題の列の後ろに OLL の新しい列)
    q: MipProblem,
    /// 元の問題の列の数
    n0: usize,
    eng: Engine,
    terms: Vec<Term>,
    /// 不変式の LB (定数項込み)
    lb: f64,
    /// core が頼った打ち切り値の最小 (定数項込み。頼っていなければ +inf)
    dep: f64,
    /// 層分けの閾値
    tau: f64,
    /// 今の巡で見つけた core (項の番号, 重みの最小)
    round: Vec<(Vec<usize>, f64)>,
    in_core: Vec<bool>,
    /// 終わった (最後の層で解が出た、仮定なしで閉じた)
    done: bool,
    /// 通算: core の数、巡の数、作り直しの数
    pub(crate) n_cores: u64,
    pub(crate) n_rounds: u64,
    /// 示した下界 (定数項込み)
    shown: f64,
}

impl CoreRole {
    /// 目的の整数列の項が 2 つ以上あり、目的のどの項も向きの側の境界が有限なときだけ作る。`dom` は根の定義域 (伝播済み)
    pub(crate) fn new(p: &MipProblem, dom: &Domain, phase: Vec<f64>) -> Option<Self> {
        Self::new_with(p, dom, phase, &p.cost, p.offset, 0.0, 2)
    }

    /// 目的の代わりに、`目的値 ≥ base + Σ_j obj_j x_j` が (定義域の中の) 全ての解で成り立つ係数 `obj` で作る。
    /// 係数の絶対値が `tiny` 以下の項は仮定にせず、境界の値で LB に数えるだけにする (`ENOMOTO_MIP_CORE=r` の被約費用の目的で、
    /// LP の数値誤差ほどの係数を層分けの層にしないため)。仮定にする項が `min_terms` 未満なら作らない
    pub(crate) fn new_with(p: &MipProblem, dom: &Domain, phase: Vec<f64>, obj: &[f64], base: f64, tiny: f64, min_terms: usize) -> Option<Self> {
        let mut lb = base;
        let mut terms = Vec::new();
        for j in 0..p.n {
            let c = obj[j];
            if c == 0.0 {
                continue;
            }
            let b = if c > 0.0 { dom.lo[j] } else { dom.up[j] };
            if !b.is_finite() {
                return None;
            }
            lb += c * b;
            if p.is_int[j] && dom.lo[j] < dom.up[j] && c.abs() > tiny {
                terms.push(Term { col: j, up: c > 0.0, a: b, w: c.abs() });
            }
        }
        if terms.len() < min_terms.max(1) || !lb.is_finite() {
            return None;
        }
        let tau = terms.iter().map(|t| t.w).fold(0.0, f64::max);
        let eng = Engine::new(p, dom, phase, true);
        let q = p.clone();
        let nt = terms.len();
        Some(CoreRole { q, n0: p.n, eng, terms, lb, dep: f64::INFINITY, tau, round: Vec::new(), in_core: vec![false; nt], done: false, n_cores: 0, n_rounds: 0, shown: f64::NEG_INFINITY })
    }

    /// 打ち切り値 U (定数項込み) に頼った印を付ける (作るときに使った LP の行に、打ち切り値に頼るカットがありうるとき)
    pub(crate) fn depend_on(&mut self, u: f64) {
        self.dep = self.dep.min(u);
    }

    /// 始めの LB (定数項込み。作った直後なら LP の下界に当たる)
    pub(crate) fn lb(&self) -> f64 {
        self.lb
    }

    /// 事前の割合: 目的の係数の絶対値のうち整数列の項の割合 (hybrid の p0 と同じ考え。項が 2 つ未満なら作らないので 0 は来ない)
    pub(crate) fn int_share(p: &MipProblem) -> f64 {
        let (ci, ca) = (0..p.n).fold((0.0, 0.0), |(ci, ca), j| {
            let a = p.cost[j].abs();
            if p.is_int[j] {
                (ci + a, ca + a)
            } else {
                (ci, ca + a)
            }
        });
        if ca > 0.0 {
            ci / ca
        } else {
            0.0
        }
    }

    pub(crate) fn done(&self) -> bool {
        self.done
    }

    /// 示せる下界 (定数項込み): `min(LB, 頼った打ち切り値の最小)`
    pub(crate) fn bound(&self) -> f64 {
        self.lb.min(self.dep)
    }

    /// 元の問題の列の数
    pub(crate) fn n0(&self) -> usize {
        self.n0
    }

    fn assumptions(&self) -> Vec<Lit> {
        self.terms.iter().enumerate().filter(|&(i, t)| t.w >= self.tau && !self.in_core[i]).map(|(_, t)| t.lit()).collect()
    }

    /// core (仮定の文字) を項の番号に戻して記録する。戻り値は記録したか (空の core は「閉じた」)
    fn on_core(&mut self, core: &[Lit], cutoff: Option<f64>) {
        if let Some(u) = cutoff {
            self.dep = self.dep.min(u + self.q.offset);
        }
        if core.is_empty() {
            // 仮定なしで閉じた: 打ち切り値より良い解はない (下界は頼った打ち切り値。頼っていなければ実行不能 = +inf)
            self.lb = f64::INFINITY;
            self.done = true;
            return;
        }
        let mut ks: Vec<usize> = Vec::new();
        for l in core {
            // 仮定の文字は (列, 向き, 値) が項と一致する。今の巡の仮定にあるものだけ
            if let Some(i) = self.terms.iter().enumerate().position(|(i, t)| !self.in_core[i] && t.w >= self.tau && t.lit() == *l) {
                if !ks.contains(&i) {
                    ks.push(i);
                }
            }
        }
        if ks.is_empty() {
            // 仮定に無い文字だけの core (起こらないはず): 何も言えないので捨てる
            return;
        }
        let w = ks.iter().map(|&i| self.terms[i].w).fold(f64::INFINITY, f64::min);
        for &i in &ks {
            self.in_core[i] = true;
        }
        self.lb += w;
        self.n_cores += 1;
        self.round.push((ks, w));
    }

    /// 巡の終わり: 今の巡の core ごとに新しい列と行を足し、重みを付け直して、探索役を作り直す。戻り値は作り直しの手間
    fn end_round(&mut self) -> f64 {
        self.n_rounds += 1;
        if self.round.is_empty() {
            self.in_core.iter_mut().for_each(|b| *b = false);
            return 0.0;
        }
        let q = &self.q;
        let (mut lo, mut up, mut cost, mut is_int) = (q.col_lo.clone(), q.col_up.clone(), q.cost.clone(), q.is_int.clone());
        let (mut rows, mut rlo, mut rup) = (q.rows.clone(), q.row_lo.clone(), q.row_up.clone());
        let mut new_terms = Vec::new();
        for (ks, w) in std::mem::take(&mut self.round) {
            let s = lo.len();
            let vmax: f64 = ks.iter().map(|&i| self.terms[i].vmax(q)).sum();
            lo.push(1.0);
            up.push(if vmax.is_finite() { vmax.max(1.0) } else { f64::INFINITY });
            cost.push(0.0);
            is_int.push(true);
            let mut row: Vec<(usize, f64)> = ks.iter().map(|&i| (self.terms[i].col, if self.terms[i].up { 1.0 } else { -1.0 })).collect();
            let rhs: f64 = ks.iter().map(|&i| if self.terms[i].up { self.terms[i].a } else { -self.terms[i].a }).sum();
            row.push((s, -1.0));
            row.sort_by_key(|e| e.0);
            rows.push(row);
            rlo.push(rhs);
            rup.push(rhs);
            for &i in &ks {
                self.terms[i].w -= w;
            }
            new_terms.push(Term { col: s, up: true, a: 1.0, w });
        }
        // 重みが 0 になった項を外す (重みの最小の項はちょうど 0 になる。浮動小数の引き算の残りは元の重みに比べて小さいものも外す)
        let wmax = self.terms.iter().map(|t| t.w).chain(new_terms.iter().map(|t| t.w)).fold(0.0, f64::max);
        self.terms.retain(|t| t.w > 1e-12 * wmax.max(1.0));
        self.terms.extend(new_terms);
        self.in_core = vec![false; self.terms.len()];
        self.q = MipProblem::from_rows(lo, up, cost, q.offset, q.sense_sign, is_int, rows, rlo, rup);
        self.eng.rebuild(&self.q)
    }

    /// 層を下げる: 今の τ より小さい重みのうち最大。無ければ役を終える
    fn lower_tau(&mut self) {
        let next = self.terms.iter().map(|t| t.w).filter(|&w| w < self.tau).fold(f64::NEG_INFINITY, f64::max);
        if next.is_finite() {
            self.tau = next;
        } else {
            self.done = true;
        }
    }

    /// 締め (hardening、CP-SAT の `PropagateObjectiveBounds` と同じ考え): 打ち切り値 U (定数項込み) より良い解では
    /// `w_t v_t ≤ U − LB` なので、各項の違反を `v_t ≤ ⌊(U − LB) / w_t⌋` に締める (列の境界を締めて探索役を作り直す)。
    /// 締めた境界は U に頼るので、頼った打ち切り値の最小に U を入れる。戻り値は作り直したなら (その手間)
    fn harden(&mut self, u: f64) -> Option<f64> {
        if !u.is_finite() || !self.lb.is_finite() || u < self.lb {
            return None;
        }
        let slack = u - self.lb;
        let mut lo = self.q.col_lo.clone();
        let mut up = self.q.col_up.clone();
        let mut changed = false;
        for t in &self.terms {
            // 割り算の丸めで締めすぎないよう、相対 1e-9 の余裕を足してから切り捨てる (整数列なので境界は整数)
            let k = (slack / t.w * (1.0 + 1e-9) + 1e-9).floor().max(0.0);
            if t.up {
                let b = t.a + k;
                if b < up[t.col] {
                    up[t.col] = b;
                    changed = true;
                }
            } else {
                let b = t.a - k;
                if b > lo[t.col] {
                    lo[t.col] = b;
                    changed = true;
                }
            }
        }
        if !changed {
            return None;
        }
        self.dep = self.dep.min(u);
        let q = &self.q;
        self.q = MipProblem::from_rows(lo, up, q.cost.clone(), q.offset, q.sense_sign, q.is_int.clone(), q.rows.clone(), q.row_lo.clone(), q.row_up.clone());
        Some(self.eng.rebuild(&self.q))
    }

    /// 予算 (壁時計の期限 `deadline`) の分だけ core のループを回す。見つけた解は `host.on_solution` に (足した列を含む長さで) 渡る。
    /// `obj` は元の問題の目的の項
    pub(crate) fn pull(&mut self, host: &mut dyn Host, deadline: std::time::Instant, max_len: usize, obj: &[(usize, f64)]) -> Pull {
        let mut out = Pull::default();
        let before = self.bound();
        // 締め: 巡の途中でなければ (巡の途中で作り直すと、見つけた core の仮定の段が崩れる)、今の打ち切り値で項の違反を締める
        let mut last_hard = (f64::NAN, f64::NAN);
        while !self.done && std::time::Instant::now() < deadline {
            let u = host.limit() + self.q.offset;
            if self.round.is_empty() && (u, self.lb) != last_hard {
                last_hard = (u, self.lb);
                if let Some(tk) = self.harden(u) {
                    out.rebuild_ticks += tk;
                    out.rebuilds += 1;
                    continue;
                }
            }
            if self.eng.closed() {
                // 探索役が閉じた (作り直しの伝播で矛盾した): 打ち切り値より良い解はない。ただし tainted な探索役 (ノードの中だけで正しい節を
                // 持つ) の「閉じた」はそれに頼りうるので使わず、この回を終える (`untaint` と同じ守り。守らないと、締まらない解の葉の後で
                // 下界を ∞ にした: random_bound_never_exceeds_optimum)
                if !(super::lcgprimal::taint_guard() && self.eng.is_tainted()) {
                    self.on_core(&[], None);
                }
                break;
            }
            // 層の閾値は、まだ違反できる (締めで値の決まっていない) 項の重みの最大を越えない。決まった項の仮定はいつも成り立ち、
            // その層は「打ち切り値より良い解を探す」だけになる (comp07-2idx で、締めで決まった重み 60 の層に 4.7 秒使った)
            if self.round.is_empty() {
                let free = self.terms.iter().filter(|t| t.vmax(&self.q) >= 1.0).map(|t| t.w).fold(f64::NEG_INFINITY, f64::max);
                if free.is_finite() && self.tau > free {
                    self.tau = free;
                }
            }
            let assum = self.assumptions();
            if assum.is_empty() {
                // 今の層の仮定が全部 core に入った: 巡を終えて足し直す
                if self.round.is_empty() {
                    self.lower_tau();
                    continue;
                }
                out.rebuild_ticks += self.end_round();
                out.rebuilds += 1;
                continue;
            }
            let prm = Params { budget_ticks: f64::INFINITY, deadline: Some(deadline), max_len, obj, phase: Vec::new(), stop: None, max_restarts: u64::MAX };
            out.n_assum = assum.len();
            let (u, eo) = self.eng.solve_under(&self.q, None, &prm, host, &assum);
            // tainted な探索役の核は、ノードの中だけで正しい節に頼りうるので使わない ([`super::lcgprimal::untaint`])
            let u = super::lcgprimal::untaint(u, super::lcgprimal::taint_guard() && self.eng.is_tainted());
            out.conflicts += eo.conflicts;
            out.decisions += eo.decisions;
            if matches!(u, Under::Sat(_)) {
                out.sats += 1;
            }
            match u {
                // `Cube` は試作 `LCGNODE` の形だけで返る (ここでは cube の戻し方を選ばない)
                Under::Budget | Under::Cube(_) => break,
                Under::Unsat { core, cutoff } => {
                    self.on_core(&core, cutoff);
                    out.cores += 1;
                }
                Under::Sat(_) => {
                    // 今の仮定は満たせる: core のあった巡なら足し直して同じ層を続け、なければ層を下げる
                    if self.round.is_empty() {
                        self.end_round();
                        self.lower_tau();
                    } else {
                        out.rebuild_ticks += self.end_round();
                        out.rebuilds += 1;
                    }
                }
            }
        }
        let b = self.bound();
        out.raised = b > before;
        if b > self.shown {
            self.shown = b;
        }
        out
    }

    /// 要約 (診断の表示用)
    pub(crate) fn summary(&self) -> String {
        format!(
            "cores {} rounds {} terms {} columns {} (+{}) tau {:.4e} lb {:.10e} cutoff dep {:.10e} done {}",
            self.n_cores,
            self.n_rounds,
            self.terms.len(),
            self.q.n,
            self.q.n - self.n0,
            self.tau,
            self.lb,
            self.dep,
            self.done
        )
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use super::super::lcg::Leaf;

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

    fn run(p: &MipProblem) -> (CoreRole, f64) {
        let mut dom = Domain::new(p);
        assert!(dom.propagate(p));
        let mut r = CoreRole::new(p, &dom, p.col_lo.clone()).expect("core role");
        let obj: Vec<(usize, f64)> = (0..p.n).filter(|&j| p.cost[j] != 0.0).map(|j| (j, p.cost[j])).collect();
        let mut h = H { p, best: f64::INFINITY };
        let dl = std::time::Instant::now() + std::time::Duration::from_secs(20);
        while !r.done() && std::time::Instant::now() < dl {
            r.pull(&mut h, dl, 100, &obj);
        }
        (r, h.best)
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
        let (r, best) = run(&p);
        assert!(r.done());
        // 下界は最適値 2 を越えない。役は最適値まで上げて解を見つけるか、打ち切り値で閉じる
        assert!(r.bound() <= 2.0 + 1e-9, "{}", r.summary());
        assert_eq!(best, 2.0, "{}", r.summary());
        assert!(r.bound() >= 2.0 - 1e-9 || r.bound() >= best - 0.5 - 1e-9, "{}", r.summary());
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
        let (r, best) = run(&p);
        assert!(r.done(), "{}", r.summary());
        assert_eq!(best, 1.0, "{}", r.summary());
        assert!(r.bound() <= 1.0 + 1e-9, "{}", r.summary());
    }

    /// 一般の整数列: min x + y、x + y ≥ 5、0 ≤ x, y ≤ 10。最適は 5 (core が 5 回重なって新しい列の値が上がる)
    #[test]
    fn general_integer_stacked_cores() {
        let p = MipProblem::from_rows(vec![0.0; 2], vec![10.0; 2], vec![1.0, 1.0], 0.0, 1.0, vec![true; 2], vec![vec![(0, 1.0), (1, 1.0)]], vec![5.0], vec![f64::INFINITY]);
        let (r, best) = run(&p);
        assert!(r.done(), "{}", r.summary());
        assert_eq!(best, 5.0, "{}", r.summary());
        assert!(r.bound() <= 5.0 + 1e-9, "{}", r.summary());
    }

    /// 乱数の小さな 0-1 問題 (被覆の行と詰め込みの行、重みは 1〜4、c < 0 の項も混ぜる) で、示した下界が全探索の最適値を越えないこと、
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
        for _case in 0..200 {
            let n = 3 + rnd(6) as usize;
            let m = 1 + rnd(5) as usize;
            let cost: Vec<f64> = (0..n).map(|_| (1 + rnd(4)) as f64 * if rnd(5) == 0 { -1.0 } else { 1.0 }).collect();
            let (mut rows, mut lo, mut up) = (Vec::new(), Vec::new(), Vec::new());
            for _ in 0..m {
                let row: Vec<(usize, f64)> = (0..n).filter(|_| rnd(2) == 0).map(|j| (j, 1.0)).collect();
                if row.is_empty() {
                    continue;
                }
                let k = row.len() as f64;
                if rnd(2) == 0 {
                    lo.push((1 + rnd(2)) as f64);
                    up.push(f64::INFINITY);
                } else {
                    lo.push(f64::NEG_INFINITY);
                    up.push((k - 1.0).max(1.0));
                }
                rows.push(row);
            }
            let p = MipProblem::from_rows(vec![0.0; n], vec![1.0; n], cost.clone(), 0.0, 1.0, vec![true; n], rows.clone(), lo.clone(), up.clone());
            // 全探索
            let mut opt = f64::INFINITY;
            for mask in 0..(1u32 << n) {
                let x: Vec<f64> = (0..n).map(|j| ((mask >> j) & 1) as f64).collect();
                let ok = rows.iter().enumerate().all(|(r, row)| {
                    let a: f64 = row.iter().map(|&(j, c)| c * x[j]).sum();
                    a >= lo[r] - 1e-9 && a <= up[r] + 1e-9
                });
                if ok {
                    opt = opt.min((0..n).map(|j| cost[j] * x[j]).sum());
                }
            }
            let mut dom = Domain::new(&p);
            if !dom.propagate(&p) {
                assert!(opt.is_infinite());
                continue;
            }
            let Some(mut r) = CoreRole::new(&p, &dom, vec![0.0; n]) else { continue };
            let obj: Vec<(usize, f64)> = (0..n).filter(|&j| cost[j] != 0.0).map(|j| (j, cost[j])).collect();
            let mut h = H { p: &p, best: f64::INFINITY };
            let dl = std::time::Instant::now() + std::time::Duration::from_secs(10);
            while !r.done() && std::time::Instant::now() < dl {
                r.pull(&mut h, dl, 100, &obj);
            }
            assert!(r.bound() <= opt + 1e-9, "bound {} > opt {opt}: {}", r.bound(), r.summary());
            if r.done() {
                assert_eq!(h.best, opt, "{}", r.summary());
            }
        }
    }
}
