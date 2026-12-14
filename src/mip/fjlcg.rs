//! `ENOMOTO_MIP_FJLCG` (**未設定は `c` で既定で使う** (2026-12-13 から、HEAD5 経由の利用者の判断、analysis/lcgprimal_20261211 の 16 節)。
//! `0`・`off` で切 (前の形)、空は既定と同じ。値を渡すとその文字だけになるので、`l`・`r`・`p` に `c` を残すには `cl` のように `c` も書く。
//! `l`・`r`・`p` は試作で既定に含めない。analysis/fjlcgmix_20261212。HEAD5 経由の利用者の承認): FJ・Local-MIP のスレッド (4T の PRECHAIN の連鎖
//! [`super::prechain`] の worker) の時間を、FJ・Local-MIP・「解探し向きの LCG」(・塊の大近傍探索 BLOCKLNS) の腕で、成果 ÷ 秒の Thompson 抽出で
//! 分け合う。
//!
//! きっかけ: chromaticindex1024-7 では前処理の LCG が FJ・Local-MIP より先に解を見つけてそのまま閉じた (制約がきつく、実行可能な点を見つける
//! のが難しい 0-1 の問題では LCG がヒューリスティクスとして強い)。利用者の案は「0-1 の問題では FJ・Local-MIP のスレッドの代わりに LCG を回す」で、
//! 決め打ちの判定 (0-1 かどうか) をせず成果で配る形にした。
//!
//! - 値の文字 `l`: LCG の腕を足し、腕の選びを Thompson 抽出にする ([`Alloc`])。
//! - 値の文字 `r` (analysis/rrcpolish_20261213): 根の被約費用のサブ MIP が出した解を、[`PLcg`] と Local-MIP で磨く
//!   ([`super::solver::Solver::rrc_polish`] は heuristics.rs)。巡で良くなる間だけ続ける。
//! - 値の文字 `p` (polish all、同じ記録): 出どころを問わず新しい暫定解を、同じ磨きの巡で磨く ([`super::solver::Solver::fjlcg_polish_due`])。
//!   予算は成果で伸び縮みする。
//! - 値の文字 `t` (analysis/rrcpolish_20261213 の 7 節): `p` と同じ口で、新しい暫定解ごとに磨く・磨かずに続けるを成果 ÷ 手間の
//!   Thompson 抽出で選ぶ ([`PolishSel`])。`p` と一緒に書かなくてよい。
//! - 値の文字 `u` (7 節の続き): `t` の始め方を「観測のない腕を先に 1 回ずつ試す」にする (最初の暫定解では磨き、その後は Thompson)。
//!   `t` は続ける腕の観測がないうちは磨かないので、`p` の得の大半を出す最初の磨きを必ず飛ばしていた。
//! - 値の文字 `i` (analysis/rrcpolish_20261213 の 9 節、HEAD5 経由の利用者の案): 連続列のある問題では、LCG の腕から探索をやめて推論だけに
//!   する ([`PLcg::infer`])。スレッドの最良の解の周りの近傍 (RUINLM の壊し方) の固定を LCG の探索役に仮定として置き、学んだ節つきの伝播
//!   だけで範囲を締め ([`super::proprepair::repair`] の P→LM・P→FJ)、矛盾した近傍は捨てて核を学んだ節に足す。葉の LP を解かない。全部が
//!   整数の問題 (連続列なし) は今の探索のまま。`j` は全部の問題で推論だけ (参考)。
//! - 値の文字 `v`: `u` に加えて、選びの統計を再スタートで消さず後の solver に引き継ぐ ([`PolishSel::for_solver`]・[`PolishSel::carry`])。
//! - 値の文字 `c` (chain、**既定** (2026-12-13 から。根拠: 4T の時間比 fc/def が P58 で 1.027 (10 秒以上の 18 問で 0.980)、
//!   lcgproof で 0.933、gap の 10 問で trento1 が最適まで解ける (既定は時間切れ)、1T は動きを変えない。誤答・時間越え 0)。
//!   analysis/lcgprimal_20261211 の 16 節。HEAD5 経由の利用者の指示): PRECHAIN の FJ・Local-MIP のスレッド
//!   ([`super::prechain`] の worker) で暫定解が出たら、そのスレッドを FJLCG に移す。腕の配分を `l` の形にし、そのスレッドの最良の解
//!   (ほかのスレッド・主の解の受け取りを含む) を `p` と同じ磨きの巡 (解探し向きの LCG → Local-MIP) で磨く。巡で良くなる間だけ続け、
//!   もっと良い解が来たら次の巡はそこから。良くならなかった解には印 ([`sol_hash`]) を付けて磨き直さない。探索役はスレッドの中で別に持つ
//!   (前処理の LCG の探索役は前処理と木の LCG に持ち越すので共有しない。学んだ節はその探索役の中だけで使う)。根に入ってスレッドが
//!   1 本に減った後 (`ENOMOTO_T_MIP_PRECHAIN_ROOT_KEEP`) も同じ worker で続く。主のスレッドの `p` とは、PRECHAIN が前処理と根、`p` が根の後と木。
//! - LCG の腕 ([`PLcg`]): 専用の LCG のスレッドとは別の探索役 (探す問題 `sp` の定義域から作る)。暫定解がない間は LCGPRIMAL の腕 1 の
//!   target phase ([`super::lcg::Engine::set_primal`])、phase の初めは目的の良い側の境界 (目的が 0 の列は種で上下を選ぶ)。暫定解ができたら
//!   phase をそのスレッドの最良の解に置く (暫定解の周り)。1 回は再スタート 1 回 (自然な単位) で、手間の予算は FJ の 1 切れと同じ秒。
//!   連続列の残る葉は LP で確かめる ([`super::lcgthread::solve_leaf`])。閉じたら (打ち切りより良い解がない・実行不能) 腕を止める。
//! - 成果: そのスレッドの最良の解の改善の相対の量 ([`super::lcgprimal::rel_imp`]、最初の解は 1) と、LCG が閉じたこと (1)。1 切れで 1 まで。
//! - 選び: 腕ごとに θ ~ Beta(成果の和 + 1, 回数 − 成果の和 + 1) を引き、θ ÷ (1 回の秒の平均) の最大。まだ回していない腕を先に。
//! - 割り引き (analysis/lcgprimal_20261211 の 11 節の 1・4): 新しい暫定解 (どのスレッド・主のものも) が来たら、見込みを戻す (統計を事前に戻す)。
//!   閾値・率は置かない。
use super::domain::Domain;
use super::lcg::{Engine, Host, Leaf};
use super::logic::LogicView;
use super::problem::MipProblem;
use std::sync::atomic::AtomicBool;
use std::time::{Duration, Instant};

/// `ENOMOTO_MIP_FJLCG` が文字 `c` を含むか (未設定・空は既定の `c` (2026-12-13 から)、`0`・`off` で空)
pub(crate) fn has(c: char) -> bool {
    static V: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    V.get_or_init(|| match env_str!("ENOMOTO_MIP_FJLCG") {
        Some("0") | Some("off") => String::new(),
        Some(v) if !v.is_empty() => v.to_string(),
        _ => "c".to_string(),
    })
    .contains(c)
}

/// 解の印 (値のビットの FNV-1a。試作 `p` の「磨き終えた解」を覚えるのに使う)
pub(crate) fn sol_hash(x: &[f64]) -> u64 {
    let mut h = 0xcbf2_9ce4_8422_2325u64;
    for v in x {
        h ^= v.to_bits();
        h = h.wrapping_mul(0x0100_0000_01b3);
    }
    h
}

/// 腕の番号
pub(crate) const A_FJ: usize = 0;
pub(crate) const A_LM: usize = 1;
pub(crate) const A_LCG: usize = 2;
pub(crate) const A_BLK: usize = 3;
pub(crate) const NARM: usize = 4;
pub(crate) const ARM_NAMES: [&str; NARM] = ["FJ", "Local-MIP", "LCG", "BLOCKLNS"];

/// 腕の配分 (成果 ÷ 秒の Thompson 抽出)
#[derive(Default)]
pub(crate) struct Alloc {
    st: [super::hybrid::ArmStats; NARM],
    secs: [f64; NARM],
    rng: u64,
    /// 通しの記録: 腕ごとの [回, 良くした回]、秒、成果の和、見込みを戻した回
    pub n: [[u64; 2]; NARM],
    pub tsecs: [f64; NARM],
    pub tgain: [f64; NARM],
    pub resets: u64,
}

impl Alloc {
    pub(crate) fn new(seed: u64) -> Self {
        Alloc { rng: seed | 1, ..Default::default() }
    }

    /// 使える腕 (`ok`) から 1 つ選ぶ
    pub(crate) fn pick(&mut self, ok: &[bool; NARM]) -> usize {
        for k in 0..NARM {
            if ok[k] && self.st[k].n == 0.0 {
                return k;
            }
        }
        let mut best = (A_FJ, f64::NEG_INFINITY);
        for k in 0..NARM {
            if !ok[k] {
                continue;
            }
            let th = super::hybrid::beta_draw(&self.st[k], &mut self.rng);
            let per = (self.secs[k] / self.st[k].n).max(1e-9);
            let sc = th / per;
            if sc > best.1 {
                best = (k, sc);
            }
        }
        best.0
    }

    /// 腕 `k` の 1 切れの成果 `r` (0〜1) と秒
    pub(crate) fn note(&mut self, k: usize, r: f64, secs: f64) {
        let r = r.clamp(0.0, 1.0);
        self.st[k].n += 1.0;
        self.st[k].hits += r;
        self.secs[k] += secs.max(1e-9);
        self.n[k][0] += 1;
        self.n[k][1] += u64::from(r > 0.0);
        self.tsecs[k] += secs;
        self.tgain[k] += r;
    }

    /// 新しい暫定解が来た: 見込みを戻す
    pub(crate) fn reset(&mut self) {
        self.st = Default::default();
        self.secs = [0.0; NARM];
        self.resets += 1;
    }

    pub(crate) fn line(&self) -> String {
        let s: Vec<String> = (0..NARM)
            .filter(|&k| self.n[k][0] > 0)
            .map(|k| format!("{} {}/{} gain {:.3} in {:.2}s", ARM_NAMES[k], self.n[k][1], self.n[k][0], self.tgain[k], self.tsecs[k]))
            .collect();
        format!("{}; resets {}", s.join(", "), self.resets)
    }
}

/// 試作 `t` の腕: 磨く ([`super::solver::Solver::fjlcg_polish_due`] の磨きの巡)
pub(crate) const S_POLISH: usize = 0;
/// 試作 `t` の腕: 磨かずに続ける (既定の `c` の形のまま、木・根のヒューリスティクス・ほかのスレッドに任せる)
pub(crate) const S_REST: usize = 1;

/// 試作 `t` (analysis/rrcpolish_20261213 の 7 節、HEAD5 経由の利用者の依頼): 新しい暫定解が出るたびに、磨く (`p` の磨きの巡) か、
/// 磨かずに続けるかを Thompson 抽出で選ぶ。成果は「改善の相対の量 ([`super::lcgprimal::rel_imp`]) ÷ 手間 (主のスレッドの ticks)」。
/// - 磨く腕: 1 回 = 1 回の磨き。成果は磨きの巡で自分 (LCG・Local-MIP) が見つけた改善だけ (多スレッドで途中に受け取った他の出どころの
///   改善は含めない)。手間はその磨きの ticks。
/// - 続ける腕: 1 回 = 前の選びの終わりから次の選びまでの間 (どちらを選んだ後でも、磨いていない間は全部この腕の観測)。成果はその間の
///   暫定解の改善、手間はその間の ticks。次の選びは新しい暫定解が出たときなので、最後の (改善のない) 間は数えない。
/// - 選び: 腕ごとに率 (成果 ÷ ticks) を λ ~ Gamma(成果の和 + ḡ, ticks の和 + t̄) から引き、大きい方 (同じなら続ける)。事前 (ḡ, t̄) は
///   両腕を合わせた 1 回あたりの成果と ticks の平均 (観測 1 回ぶん。まだ選んでいない腕の見込みは全体の平均の率)。続ける腕の観測が
///   まだない最初の選びは続ける (`u`・`v` では観測のない磨く腕を先に試す)。閾値・率・回数の上限は置かない。
///   (初めの形の Beta(成果 + 1, 回数 − 成果 + 1) ÷ 1 回の手間は、成果 (相対の改善) が小さく 1 回の手間が腕で大きく違うとき、安い腕
///   (磨き) を成果 0 でも選び続けた。milo・mas74 で 4〜6 回続けて磨いて改善 0)
#[derive(Clone)]
pub(crate) struct PolishSel {
    g: [f64; 2],
    tk: [f64; 2],
    rng: u64,
    /// 続ける腕の今の間の始め (暫定解の目的値, ticks)
    mark: Option<(f64, f64)>,
    /// 通しの記録: 腕ごとの [回, 良くした回]
    pub n: [[u64; 2]; 2],
}

/// Gamma(k, 1) (k > 0。k < 1 は Gamma(k + 1)·U^(1/k)、Marsaglia–Tsang)
pub(crate) fn gamma_any(k: f64, s: &mut u64) -> f64 {
    let unif = |s: &mut u64| ((super::hybrid::next_u64(s) >> 11) as f64 + 0.5) / (1u64 << 53) as f64;
    if k < 1.0 {
        let u = unif(s);
        return gamma_any(k + 1.0, s) * u.powf(1.0 / k);
    }
    let d = k - 1.0 / 3.0;
    let c = 1.0 / (9.0 * d).sqrt();
    loop {
        let (u1, u2) = (unif(s), unif(s));
        let x = (-2.0 * u1.ln()).sqrt() * (std::f64::consts::TAU * u2).cos();
        let v = 1.0 + c * x;
        if v <= 0.0 {
            continue;
        }
        let v = v * v * v;
        let u = unif(s);
        if u.ln() < 0.5 * x * x + d - d * v + d * v.ln() {
            return d * v;
        }
    }
}

thread_local! {
    /// `v`: 再スタートの後の solver に引き継ぐ選びの統計 ([`PolishSel::carry`] で置き、[`PolishSel::for_solver`] で受け取る)
    static SEL_CARRY: std::cell::RefCell<Option<PolishSel>> = const { std::cell::RefCell::new(None) };
}

/// 磨く・続けるを選ぶ形か (`t`・`u`・`v` のどれか)
pub(crate) fn polish_select() -> bool {
    has('t') || has('u') || has('v')
}

impl PolishSel {
    pub(crate) fn new(seed: u64) -> Self {
        PolishSel { g: [0.0; 2], tk: [0.0; 2], rng: seed | 1, mark: None, n: [[0; 2]; 2] }
    }

    /// solver を作るときの選び: `v` で再スタートの後 (`restarts > 0`) なら前の solver の統計を引き継ぐ (続ける腕の途中の間は捨てる:
    /// 前処理で目的値の定数が変わりうるので)。最初の solver では残りを消す。サブ MIP は触らない (磨かない)。
    pub(crate) fn for_solver(seed: u64, restarts: u32, submip: bool) -> Self {
        if submip {
            return Self::new(seed);
        }
        let c = SEL_CARRY.with(|c| c.borrow_mut().take());
        match c {
            Some(mut s) if restarts > 0 && has('v') => {
                s.mark = None;
                s
            }
            _ => Self::new(seed),
        }
    }

    /// `v`: 再スタートの前に、今の統計を後の solver に渡す
    pub(crate) fn carry(&self) {
        if has('v') {
            SEL_CARRY.with(|c| *c.borrow_mut() = Some(self.clone()));
        }
    }

    /// 腕 `k` の 1 回の成果 `r` (0〜1) と手間 (ticks)
    pub(crate) fn note(&mut self, k: usize, r: f64, tk: f64) {
        let r = r.clamp(0.0, 1.0);
        self.g[k] += r;
        self.tk[k] += tk.max(1.0);
        self.n[k][0] += 1;
        self.n[k][1] += u64::from(r > 0.0);
    }

    /// 選びの点 (暫定解の目的値 `z`、今の ticks `now`): 続ける腕の今の間を閉じてから、磨くか (`true`) を選ぶ
    pub(crate) fn pick(&mut self, z: f64, now: f64) -> bool {
        if let Some((z0, t0)) = self.mark.take() {
            self.note(S_REST, super::lcgprimal::rel_imp(z0, z), now - t0);
        }
        // `u`・`v`: 観測のない腕を先に (磨くが先。続ける腕は磨きの後の間で観測が付く)
        if (has('u') || has('v')) && self.n[S_POLISH][0] == 0 {
            return true;
        }
        if self.n[S_REST][0] == 0 {
            return false;
        }
        let nn = (self.n[0][0] + self.n[1][0]) as f64;
        let (g0, t0) = ((self.g[0] + self.g[1]) / nn, (self.tk[0] + self.tk[1]) / nn);
        if !(g0 > 0.0) {
            return false;
        }
        let lam = |s: &mut Self, k: usize| gamma_any(s.g[k] + g0, &mut s.rng) / (s.tk[k] + t0);
        let lp = lam(self, S_POLISH);
        let lr = lam(self, S_REST);
        lp > lr
    }

    /// 続ける腕の新しい間を始める (選びの後・磨きの後)
    pub(crate) fn start(&mut self, z: f64, now: f64) {
        self.mark = Some((z, now));
    }

    pub(crate) fn line(&self) -> String {
        let f = |k: usize| format!("{}/{} gain {:.4} ticks {:.3e}", self.n[k][1], self.n[k][0], self.g[k], self.tk[k]);
        format!("polish {}; rest {}", f(S_POLISH), f(S_REST))
    }
}

/// 解探し向きの LCG の求解側 (探す問題 `p`。葉の連続列は LP で確かめる)
struct PHost<'a> {
    p: &'a MipProblem,
    /// 見つけた一番良い解の目的値 (`p.objective`、定数項込み)
    best: f64,
    sols: Vec<Vec<f64>>,
    lp: &'a mut Option<crate::simplex::mip_lp::TwoStageLp>,
    x0: &'a [f64],
    deadline: Option<Instant>,
}

impl Host for PHost<'_> {
    fn limit(&self) -> f64 {
        if self.best.is_finite() {
            super::solver::prune_limit_of(Some(self.best), f64::INFINITY, self.p.objective_step(), None, self.p.offset, 0.0, 0.0, f64::INFINITY) - self.p.offset
        } else {
            f64::INFINITY
        }
    }
    fn on_solution(&mut self, x: &[f64]) {
        if self.p.is_feasible(x, 1e-6) {
            let z = self.p.objective(x);
            if z < self.best {
                self.best = z;
                self.sols.push(x.to_vec());
            }
        }
    }
    fn leaf(&mut self, d: &Domain) -> Leaf {
        let limit = self.limit();
        match super::lcgthread::solve_leaf(self.lp, self.p, &d.lo, &d.up, self.x0, limit, self.deadline, None, false) {
            super::lcgthread::LeafLp::Feas(x) => Leaf::Feasible(x),
            super::lcgthread::LeafLp::Inf(r) => Leaf::Infeasible(r.map(|(c, rhs, tol)| (c, rhs + tol))),
            super::lcgthread::LeafLp::Unk => Leaf::Unknown,
        }
    }
}

/// `i`・`j`: 問題 `p` で LCG の腕を推論だけにするか (`i` は連続列があるとき、`j` はいつも)
pub(crate) fn lcg_infer(p: &MipProblem) -> bool {
    has('j') || (has('i') && p.is_int.iter().any(|&b| !b))
}

/// 解探し向きの LCG の探索役
pub(crate) struct PLcg {
    eng: Engine,
    logic: LogicView,
    obj: Vec<(usize, f64)>,
    max_len: usize,
    lp: Option<crate::simplex::mip_lp::TwoStageLp>,
    x0: Vec<f64>,
    /// 置いた phase の目的値 (同じ解で置き直さない)
    phase_z: f64,
    /// 閉じた (打ち切りより良い解がない、暫定解がなければ実行不能)
    pub closed: bool,
    pub calls: u64,
    pub sols: u64,
    /// `i`・`j`: 捨てた近傍 (核) の数
    pub cores: u64,
}

impl PLcg {
    /// 問題 `p` の境界 `lo`・`up` から作る。伝播で矛盾すれば `None`
    pub(crate) fn new(p: &MipProblem, lo: &[f64], up: &[f64], seed: u64) -> Option<PLcg> {
        let mut d = Domain::new(p);
        for j in 0..p.n {
            d.lo[j] = d.lo[j].max(lo[j]);
            d.up[j] = d.up[j].min(up[j]);
            if d.lo[j] > d.up[j] {
                return None;
            }
        }
        if !d.propagate(p) {
            return None;
        }
        let logic = LogicView::build(p, &d.lo, &d.up);
        // phase: 目的の良い側の境界。目的が 0 の列は種で上下を選ぶ (スレッドごとに違う出発点)
        let mut s = seed | 1;
        let phase: Vec<f64> = (0..p.n)
            .map(|j| {
                let (l, u) = (d.lo[j], d.up[j]);
                let up_side = if p.cost[j] < 0.0 {
                    true
                } else if p.cost[j] > 0.0 {
                    false
                } else {
                    s ^= s << 13;
                    s ^= s >> 7;
                    s ^= s << 17;
                    s & 1 == 1
                };
                let v = if up_side { u } else { l };
                if v.is_finite() {
                    v
                } else if l.is_finite() {
                    l
                } else if u.is_finite() {
                    u
                } else {
                    0.0
                }
            })
            .collect();
        let mut eng = Engine::new(p, &d, phase.clone(), true);
        eng.set_primal(p, true, Some(&phase));
        let obj: Vec<(usize, f64)> = (0..p.n).filter(|&j| p.cost[j] != 0.0).map(|j| (j, p.cost[j])).collect();
        Some(PLcg { eng, logic, obj, max_len: super::solver::conflict_max_len_of(p.nint), lp: None, x0: phase, phase_z: f64::INFINITY, closed: false, calls: 0, sols: 0, cores: 0 })
    }

    /// 仮定 `assum` の下で LCG を回す (`prop` なら伝播だけ: 自由な決定の前で止め、葉の LP を解かない)。打ち切り値は `u`
    /// (定数項込み)。RUINLM の口 (solver.rs の `lcg_engine_run_under` を使う手順) と同じ: assume_only → solve_under → untaint →
    /// 戻す → 締めた境界
    pub(crate) fn under(&mut self, p: &MipProblem, assum: &[super::conflict_pool::Lit], work: f64, prop: bool, u: f64, t_end: Instant, stop: Option<&AtomicBool>) -> super::lcgprimal::UnderRes {
        self.eng.set_assume_only(prop);
        let deadline = Some(t_end.min(Instant::now() + Duration::from_secs_f64((10.0 * work * 1e-9).clamp(0.0, 1e9))));
        let mut h = PHost { p, best: u, sols: Vec::new(), lp: &mut self.lp, x0: &self.x0, deadline };
        let prm = super::lcg::Params { budget_ticks: work.clamp(1.0, 1e18), deadline, max_len: self.max_len, obj: &self.obj, phase: Vec::new(), stop, max_restarts: 1 };
        let (r, _) = self.eng.solve_under(p, Some(&mut self.logic), &prm, &mut h, assum);
        let r = super::lcgprimal::untaint(r, self.eng.is_tainted());
        self.eng.set_assume_only(false);
        (r, self.eng.take_under_bounds())
    }

    /// `i`・`j` の腕の 1 回: スレッドの最良の解 `best` の周りの近傍を壊して、伝播だけで締めてから Local-MIP か FJ で直す
    /// ([`super::lcgprimal::Ruin::step`] の P→LM・P→FJ だけ)。矛盾した近傍の核は打ち切り値 (最良の解) の下で正しい節なので、探索役に足す
    /// (最良の解は良くなるだけなので、後でも正しい)。核なしの矛盾は、最良の解より良い解がない (閉じた)
    pub(crate) fn infer(&mut self, p: &MipProblem, ruin: &mut super::lcgprimal::Ruin, lo: &[f64], up: &[f64], secs: f64, t_end: Instant, stop: Option<&AtomicBool>, best: (f64, &[f64])) -> Option<Vec<f64>> {
        if self.closed {
            return None;
        }
        let (z, x) = best;
        let mut cl = Vec::new();
        ruin.wall_end = Some(t_end.min(Instant::now() + Duration::from_secs_f64((10.0 * secs).clamp(0.0, 1e9))));
        let (r, _) = {
            let mut lcg = |a: &[super::conflict_pool::Lit], w: f64, prop: bool| self.under(p, a, w, prop, z, t_end, stop);
            ruin.step(p, lo, up, x, z, secs.clamp(0.0, 1e9) * 1e9, stop, &mut lcg, &mut cl)
        };
        self.calls += 1;
        self.cores += cl.len() as u64;
        if !cl.is_empty() {
            self.eng.add_learned(p, &cl);
        }
        match r {
            super::lcgprimal::RStep::Sol(y) => {
                self.sols += 1;
                Some(y)
            }
            super::lcgprimal::RStep::Closed => {
                self.closed = true;
                None
            }
            super::lcgprimal::RStep::Nothing => None,
        }
    }

    /// 1 回 (再スタート 1 回、手間の予算 `secs` × 1e9、壁時計は `t_end` と予算の 10 倍の秒まで) 回す。`best` はスレッドの最良の解
    /// (目的値は定数項込み)。暫定解のうち一番良いものを返す
    pub(crate) fn run(&mut self, p: &MipProblem, secs: f64, t_end: Instant, stop: Option<&AtomicBool>, best: Option<(f64, &[f64])>) -> Option<Vec<f64>> {
        if self.closed {
            return None;
        }
        let bz = best.map_or(f64::INFINITY, |b| b.0);
        // 暫定解の周り: 最良の解が変わったら phase をそれに置き、target phase の形を外す
        if let Some((z, x)) = best {
            if z < self.phase_z && x.len() == p.n {
                self.eng.set_primal(p, false, None);
                self.eng.set_phase(p, x);
                self.x0 = x.to_vec();
                self.phase_z = z;
            }
        }
        let deadline = Some(t_end.min(Instant::now() + Duration::from_secs_f64((10.0 * secs).clamp(0.0, 1e9))));
        let mut h = PHost { p, best: bz, sols: Vec::new(), lp: &mut self.lp, x0: &self.x0, deadline };
        let prm = super::lcg::Params { budget_ticks: secs.clamp(0.0, 1e9) * 1e9, deadline, max_len: self.max_len, obj: &self.obj, phase: Vec::new(), stop, max_restarts: 1 };
        let out = self.eng.run(p, Some(&mut self.logic), &prm, &mut h);
        self.calls += 1;
        // 閉じたのは、確かめられない葉で諦めた枝がない (tainted でない) ときだけ
        if out.end == super::lcg::End::Closed && !self.eng.is_tainted() && out.unknown_leaves == 0 {
            self.closed = true;
        }
        let r = h.sols.pop();
        self.sols += u64::from(r.is_some());
        r
    }
}
