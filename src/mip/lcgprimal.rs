//! 試作 `ENOMOTO_MIP_LCGPRIMAL` の腕 2・3 (既定は切、analysis/lcgprimal_20261211): 暫定解がまだない間、FJ の割り当てを LCG に仮定として
//! 与えて直していく形 ([`Ar`])。腕 1 (`p`、target phase) は [`super::lcg::Engine::set_primal`]。
//!
//! 1 回 ([`Ar::step`]) の流れ:
//! 1. FJ (FJ2、[`super::fj::fj2_search_from`]) を今の境界で回す。解が出ればそれを返す (呼ぶ側が元の問題で確かめて暫定解にする)。
//!    出なければ違反の行の数が最も少なかった点 x を取る ([`super::fj::FJ_LEAST`])。
//! 2. x で違反している行 (問題の行、許容 1e-6 の相対) に現れる列を除き、残りの整数列から仮定を作る:
//!    - 腕 2 (`b`): 残りの整数列の全部を x の値に。
//!    - 腕 3 (`c`): RINS・RENS をまねる。LP 解 (根の LP) があれば、x の値と LP 解の値が一致する列 (RINS 型) を先に、LP 解で整数になって
//!      いる列 (RENS 型、値は LP 解) を後に。LP 解がなければ、境界を変えてから出た FJ の点の全部で値が一致する列 (crossover 型)。
//! 3. 仮定を LCG に与えて解く ([`super::lcg::Engine::solve_under`] を呼ぶ側の口で)。手間の上限は、この回の FJ が使った手間。
//!    - 仮定を全部満たす解が出ればそれを返す。
//!    - 矛盾したら、矛盾の核 (矛盾に関わった仮定) の列の仮定を外し、残りで解き直す (手間の残りの間)。核が空で打ち切り値に頼らなければ、
//!      問題は実行不能 (呼ぶ側が閉じる)。
//!    - 学んだ節は、仮定を決定として置いた解析なので仮定に頼らず (仮定の否定を文字に含む)、打ち切り値がない間は大域的に正しい
//!      (呼ぶ側が今の LCG の節と同じ道で木に渡す)。
//! 4. 腕 3: 仮定を全部置いて伝播した境界 ([`super::lcg::Engine::take_under_bounds`]) で FJ の境界を締め、次の回の FJ は x から始める
//!    (縮んだ問題を FJ にもう一度解かせる)。違反の行の数が前の回より減らなければ、境界を問題の始めに戻し、crossover の点を捨てる。
//!
//! 新しい閾値・回数は置かない。仮定の順は型の順 (RINS → RENS) と列の番号の順。
use super::conflict_pool::Lit;
use super::lcg::Under;
use super::problem::MipProblem;

/// 仮定つきの LCG の答えを、探索役が「ノードの中だけで正しい節」を持つ (tainted: 確かめられない葉の枝を諦めた) なら、矛盾 (核) を
/// 予算切れに変える。final conflict の解析はその節に頼りうるので、核は正しい節にならず、核が空でも閉じたとは言えない (今の LCG の探索も
/// tainted のときは閉じず、学んだ節を外に出さない)。fuzz_objint の種 827 (腕 4、1T) で、核を木に渡して最適解を切った
pub(crate) fn untaint(u: Under, tainted: bool) -> Under {
    if tainted && matches!(u, Under::Unsat { .. }) {
        Under::Budget
    } else {
        u
    }
}

/// tainted な探索役の「閉じた」を捨てる守り (正しさの直し、2026-12-12。既定で入)。`ENOMOTO_MIP_TAINTGUARD=0`・`off` で前の形 (守らない。
/// 直す前と後の時間を同じ版で比べるための診断の口)
pub(crate) fn taint_guard() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| !matches!(env_str!("ENOMOTO_MIP_TAINTGUARD"), Some("0") | Some("off")))
}

/// 1 回の結果
pub(crate) enum Step {
    /// 解 (元の問題の列の値)
    Sol(Vec<f64>),
    /// 仮定なしで矛盾した (打ち切り値に頼らない): 問題は実行不能
    Infeasible,
    /// どちらでもない
    Nothing,
}

/// 仮定つきの LCG の 1 回の答え (呼ぶ側の口が返す): (結果, 仮定を全部置いて伝播した境界の締め (列, 下限, 上限))
pub(crate) type UnderRes = (Under, Option<Vec<(usize, f64, f64)>>);

/// 腕 2・3 の状態 (呼び出しをまたいで持つ)
pub(crate) struct Ar {
    /// 腕 3 か (偽なら腕 2)
    arm3: bool,
    /// FJ の今の境界 (腕 3 で締める)。始めは問題の境界
    lo: Vec<f64>,
    up: Vec<f64>,
    lo0: Vec<f64>,
    up0: Vec<f64>,
    /// 次の FJ の始点 (腕 3)
    x: Option<Vec<f64>>,
    /// crossover 型: 境界を変えてから出た FJ の点
    hist: Vec<Vec<f64>>,
    /// 前の回の違反の行の数
    prev_viol: usize,
    seed: u64,
    /// 満たした行の割合の最大 (1 − 違反の行の数 / 行の数。解が出たら 1)。回と LCG の探索の取り分を比べる成果 ([`Pick`])
    pub best_frac: f64,
    /// 統計: [回, FJ の解, 仮定の LCG の解, 核で外した回, 外した仮定の数, 仮定の数の和, RINS 型, RENS 型, crossover 型, 全部 (腕 2),
    /// 境界を締めた回, 境界を戻した回, 実行不能, 違反の行の数の最小]
    pub st: [u64; 14],
}

impl Ar {
    pub(crate) fn new(p: &MipProblem, lo: &[f64], up: &[f64], arm3: bool, seed: u64) -> Self {
        let _ = p;
        let mut st = [0u64; 14];
        st[13] = u64::MAX;
        Ar { arm3, lo: lo.to_vec(), up: up.to_vec(), lo0: lo.to_vec(), up0: up.to_vec(), x: None, hist: Vec::new(), prev_viol: usize::MAX, seed, best_frac: 0.0, st }
    }

    /// 1 回回す。`fj_secs` は FJ の秒の上限、`lp` は LP 解 (あれば)、`stop` は止める合図。`lcg` は仮定 (文字の並び) と手間の予算を受けて
    /// 仮定つきの LCG を回す口 (呼ぶ側の探索役・木への節の受け渡し)
    pub(crate) fn step(
        &mut self,
        p: &MipProblem,
        fj_secs: f64,
        lp: Option<&[f64]>,
        stop: Option<&std::sync::atomic::AtomicBool>,
        lcg: &mut dyn FnMut(&[Lit], f64) -> UnderRes,
    ) -> Step {
        self.st[0] += 1;
        let n = p.n;
        // 1. FJ
        let t0 = crate::ticks::total();
        let start: Option<Vec<f64>> = self.x.as_ref().map(|x| (0..n).map(|j| x[j].clamp(self.lo[j], self.up[j])).collect());
        super::fj::FJ_KEEP_LEAST.with(|c| c.set(true));
        let r = super::fj::fj2_search_from(p, &self.lo, &self.up, start.as_deref(), fj_secs, self.seed, stop);
        super::fj::FJ_KEEP_LEAST.with(|c| c.set(false));
        self.seed = self.seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
        let fj_ticks = (crate::ticks::total() - t0).max(1.0);
        let diag = env_str!("ENOMOTO_MIP_LCGPRIMAL_DIAG").is_some();
        let w0 = std::time::Instant::now();
        if diag {
            eprintln!("LCGPRIMAL_DIAG: FJ {:.3e} ticks (cap {fj_secs:.2}s), found {}", fj_ticks, r.is_some());
        }
        if let Some(x) = r {
            self.st[1] += 1;
            self.best_frac = 1.0;
            return Step::Sol(x);
        }
        let Some(x) = super::fj::FJ_LEAST.with(|c| c.borrow_mut().take()) else {
            return Step::Nothing;
        };
        // 2. 違反の行の列を除く
        let mut bad = vec![false; n];
        let mut nviol = 0usize;
        for i in 0..p.m {
            let a: f64 = p.rows[i].iter().map(|&(j, v)| v * x[j]).sum();
            let tol = 1e-6 * (1.0 + a.abs());
            if a < p.row_lo[i] - tol || a > p.row_up[i] + tol {
                nviol += 1;
                for &(j, _) in &p.rows[i] {
                    bad[j] = true;
                }
            }
        }
        self.st[13] = self.st[13].min(nviol as u64);
        if p.m > 0 {
            self.best_frac = self.best_frac.max(1.0 - nviol as f64 / p.m as f64);
        }
        // 腕 3: 違反が前の回より減らなければ境界を始めに戻す
        if self.arm3 && nviol >= self.prev_viol && self.lo != self.lo0 {
            self.lo = self.lo0.clone();
            self.up = self.up0.clone();
            self.hist.clear();
            self.st[11] += 1;
        }
        self.prev_viol = nviol;
        // `n` (HEAD5 の案): 仮定を違反の行の近く (違反の行の列と行を共にする列、違反の行の列そのものは除く) に絞る (数万を数百に)
        let near: Option<Vec<bool>> = super::lcgprimal('n').then(|| {
            let mut nr = vec![false; n];
            for k in 0..n {
                if bad[k] {
                    for &(r, _) in &p.cols[k] {
                        for &(j, _) in &p.rows[r] {
                            nr[j] = true;
                        }
                    }
                }
            }
            nr
        });
        let free = |j: usize| p.is_int[j] && !bad[j] && self.lo0[j] < self.up0[j] && near.as_ref().is_none_or(|nr| nr[j]);
        // 仮定の列と値 (型ごとに)
        let mut ass: Vec<(usize, f64)> = Vec::new();
        if !self.arm3 {
            for j in 0..n {
                if free(j) {
                    ass.push((j, x[j].round()));
                }
            }
            self.st[9] += ass.len() as u64;
        } else if let Some(lp) = lp.filter(|l| l.len() == n) {
            let integral = |v: f64| (v - v.round()).abs() <= 1e-6;
            let mut rens: Vec<(usize, f64)> = Vec::new();
            for j in 0..n {
                if !free(j) || !integral(lp[j]) {
                    continue;
                }
                if (x[j] - lp[j]).abs() <= 1e-6 {
                    ass.push((j, lp[j].round()));
                } else {
                    rens.push((j, lp[j].round()));
                }
            }
            self.st[6] += ass.len() as u64;
            self.st[7] += rens.len() as u64;
            ass.extend(rens);
        } else {
            self.hist.push(x.clone());
            for j in 0..n {
                if free(j) && self.hist.iter().all(|h| (h[j] - x[j]).abs() <= 1e-6) {
                    ass.push((j, x[j].round()));
                }
            }
            self.st[8] += ass.len() as u64;
        }
        self.x = Some(x);
        // 3. 仮定つきの LCG (核の列を外して解き直す)
        let mut lits: Vec<Lit> = Vec::new();
        let mut col_of: Vec<usize> = Vec::new();
        for &(j, v) in &ass {
            let v = v.clamp(self.lo0[j], self.up0[j]);
            if v < self.up0[j] {
                lits.push((j, true, v));
                col_of.push(j);
            }
            if v > self.lo0[j] {
                lits.push((j, false, v));
                col_of.push(j);
            }
        }
        self.st[5] += ass.len() as u64;
        let t1 = crate::ticks::total();
        let mut bounds: Option<Vec<(usize, f64, f64)>> = None;
        loop {
            let left = fj_ticks - (crate::ticks::total() - t1);
            if left <= 0.0 || stop.is_some_and(|s| s.load(std::sync::atomic::Ordering::Relaxed)) {
                break;
            }
            let (u, b) = lcg(&lits, left);
            if diag {
                eprintln!("LCGPRIMAL_DIAG: LCG under {} assumptions: {:?} ({:.2}s since FJ)", lits.len(), match &u { Under::Sat(_) => "sat".to_string(), Under::Unsat { core, .. } => format!("core {}", core.len()), Under::Budget => "budget".to_string(), Under::Cube(_) => "cube".to_string() }, w0.elapsed().as_secs_f64());
            }
            if b.is_some() {
                bounds = b;
            }
            match u {
                Under::Sat(sol) => {
                    self.st[2] += 1;
                    self.best_frac = 1.0;
                    return Step::Sol(sol[..n.min(sol.len())].to_vec());
                }
                Under::Unsat { core, cutoff } => {
                    if core.is_empty() {
                        if cutoff.is_none() {
                            self.st[12] += 1;
                            return Step::Infeasible;
                        }
                        break;
                    }
                    // 核の列の仮定を外す
                    let drop: std::collections::HashSet<usize> = core.iter().map(|&(j, _, _)| j).collect();
                    let before = lits.len();
                    let keep: Vec<bool> = col_of.iter().map(|j| !drop.contains(j)).collect();
                    lits = lits.iter().zip(keep.iter()).filter(|(_, &k)| k).map(|(l, _)| *l).collect();
                    col_of = col_of.iter().zip(keep.iter()).filter(|(_, &k)| k).map(|(j, _)| *j).collect();
                    self.st[3] += 1;
                    self.st[4] += (before - lits.len()) as u64;
                    if lits.len() == before {
                        break;
                    }
                }
                _ => break,
            }
        }
        // 4. 腕 3: 仮定の下で伝播した境界で FJ の境界を締める
        if self.arm3 {
            if let Some(b) = bounds {
                let mut any = false;
                for (j, l, u) in b {
                    if j < n && l <= u {
                        let (nl, nu) = (self.lo[j].max(l), self.up[j].min(u));
                        if nl <= nu && (nl > self.lo[j] || nu < self.up[j]) {
                            self.lo[j] = nl;
                            self.up[j] = nu;
                            any = true;
                        }
                    }
                }
                if any {
                    self.st[10] += 1;
                    self.hist.clear();
                }
            }
        }
        Step::Nothing
    }

    /// 統計の 1 行 (診断)
    pub(crate) fn line(&self) -> String {
        let s = &self.st;
        format!(
            "rounds {}, FJ solutions {}, LCG solutions under assumptions {}, cores {} (assumptions dropped {}), assumptions {} (RINS {}, RENS {}, crossover {}, all {}), FJ bounds tightened {} reset {}, infeasible {}, least violated rows {}",
            s[0], s[1], s[2], s[3], s[4], s[5], s[6], s[7], s[8], s[9], s[10], s[11], s[12], if s[13] == u64::MAX { -1 } else { s[13] as i64 }
        )
    }
}

/// 暫定解がない間の LCG の 2 つの使い方 (0 = 今の LCG の探索 (腕 1 の形)、1 = [`Ar`] の回) を、成果 ÷ 秒で選ぶ (LCGBANK の効率の比べと
/// 同じ形)。成果はどちらも「解までの近さ」の伸び (0〜1、解で 1): 探索は矛盾なく決めきれた整数列の割合の最大
/// ([`super::lcg::Engine::primal_frac`])、回は満たした行の割合の最大 ([`Ar::best_frac`])。
/// - まだ試していない腕を先に試す。
/// - 両方に成果があれば効率 (成果 / 秒) の高い方。
/// - 成果 0 の腕は、もう一方の腕の秒が、その腕を最後に試したときのもう一方の秒の 2 倍に届いたら試し直す (待つ長さを倍々にする。LCGTHREAD の試し直しと同じ形)
#[derive(Default)]
pub(crate) struct Pick {
    g: [f64; 2],
    t: [f64; 2],
    /// 腕ごとの、最後に試したときのもう一方の秒
    at: [f64; 2],
    /// 選んだ回数 [探索, 回]
    pub n: [u64; 2],
}

impl Pick {
    pub(crate) fn choose(&self) -> usize {
        for k in 0..2 {
            if self.t[k] <= 0.0 {
                return k;
            }
        }
        let e = [self.g[0] / self.t[0], self.g[1] / self.t[1]];
        for k in 0..2 {
            let o = 1 - k;
            if e[k] <= 0.0 && self.t[o] >= 2.0 * self.at[k].max(f64::MIN_POSITIVE) {
                return k;
            }
        }
        if e[0] <= 0.0 && e[1] <= 0.0 {
            // どちらも成果がない: 秒の少ない方 (交互に近い)
            return usize::from(self.t[1] < self.t[0]);
        }
        usize::from(e[1] > e[0])
    }

    pub(crate) fn note(&mut self, k: usize, gain: f64, secs: f64) {
        self.g[k] += gain.max(0.0);
        self.t[k] += secs.max(1e-9);
        self.at[k] = self.t[1 - k];
        self.n[k] += 1;
    }

    pub(crate) fn line(&self) -> String {
        format!("pick search {} ({:.3} gain / {:.2}s), rounds {} ({:.3} gain / {:.2}s)", self.n[0], self.g[0], self.t[0], self.n[1], self.g[1], self.t[1])
    }
}

/// 暫定解の改善の相対の量 |z − z'| / max(|z|, |z'|) (良くなっていなければ 0、1 まで。目的値は定数項を除く)。腕 4 の成果と、
/// 腕 4 と今の LCG の探索を比べる成果 ([`Pick`]) に使う
pub(crate) fn rel_imp(z: f64, z_new: f64) -> f64 {
    if !(z_new < z) || !z.is_finite() || !z_new.is_finite() {
        return 0.0;
    }
    ((z - z_new) / z.abs().max(z_new.abs()).max(f64::MIN_POSITIVE)).min(1.0)
}

/// 腕 4 (`r`、RUINLM、HEAD5 の依頼・利用者の承認) の 1 回の結果
pub(crate) enum RStep {
    /// 暫定解より良い解 (この問題の列の値)
    Sol(Vec<f64>),
    /// 仮定なしで矛盾した: 今の打ち切り値より良い解はない (呼ぶ側が閉じる)
    Closed,
    /// どちらでもない
    Nothing,
}

/// 壊し方 (乱数・行の塊・目的への寄与)
/// 壊し方 3・4 は印 `a` のとき (BLOCKLNS の塊の軸 A・B、Gzxc の案。[`super::blocklns::Blocks::grow`])
const RKINDS: usize = 5;
const RKIND_NAMES: [&str; RKINDS] = ["random", "block", "objective", "axisA", "axisB"];
/// 直し方 (Local-MIP の後に LCG、Local-MIP だけ、LCG だけ)。3・4 は印 `g` のとき (伝播 → 締めた範囲で Local-MIP・FJ、
/// [`super::proprepair::repair`]、13 節)
pub(crate) const RMODES: usize = 5;
const RMODE_NAMES: [&str; RMODES] = ["LM+LCG", "LM", "LCG", "P>LM", "P>FJ"];

/// 腕ごとの Thompson の統計 (成果の和 (0〜1 に収めた回ごとの成果)、回数、手間の和)
#[derive(Clone, Copy, Default)]
struct RArm {
    s: super::hybrid::ArmStats,
    ticks: f64,
}

/// 成果 ÷ 手間の Thompson 抽出: 腕ごとに θ ~ Beta(成果の和 + 1, 回数 − 成果の和 + 1) を引き、θ ÷ (1 回の手間の平均) の最大を選ぶ。
/// まだ引いていない腕は先に (番号の順に) 引く。手間の平均は、全部の腕の 1 回の平均を 1 回分の事前に入れてならす (定数なし)
fn rpick(arms: &[RArm], ok: &[bool], rng: &mut u64) -> usize {
    for (k, a) in arms.iter().enumerate() {
        if ok[k] && a.s.n == 0.0 {
            return k;
        }
    }
    let (tn, tt) = arms.iter().zip(ok).filter(|(_, &o)| o).fold((0.0, 0.0), |(n, t), (a, _)| (n + a.s.n, t + a.ticks));
    let mean = if tn > 0.0 { tt / tn } else { 1.0 };
    let mut best = (usize::MAX, f64::NEG_INFINITY);
    for (k, a) in arms.iter().enumerate() {
        if !ok[k] {
            continue;
        }
        let th = super::hybrid::beta_draw(&a.s, rng);
        let per = (a.ticks + mean) / (a.s.n + 1.0);
        let sc = th / per.max(f64::MIN_POSITIVE);
        if sc > best.1 {
            best = (k, sc);
        }
    }
    if best.0 == usize::MAX {
        0
    } else {
        best.0
    }
}

/// 腕 4 (`r`): 暫定解を壊して直す (Hexaly の ruin-and-recreate をまねる)。1 回 ([`Ruin::step`]) の流れ:
/// 1. 壊す: 暫定解 x* の整数列の一部 D を自由にする。壊し方は乱数 (動ける整数列から一様)・行の塊 (乱数の行から行と列を交互に幅優先で
///    たどる。ALNS-CP の `graph_cst` と同じたどり方)・目的への寄与 (c_j × (x*_j − 境界の良い側) に比例して引く。目的が 0 なら使わない)。
///    壊す数は |D| = ⌈動ける整数列の数 / 2^k⌉ (k = 1, …, ⌈log2 動ける整数列の数⌉。刻みは列の数から決まる)。
/// 2. 直す (Local-MIP): D 以外の整数列を x* に固め、x* から目的の行を暫定解より刻み 1 つ良い値に締めて Local-MIP を回す
///    ([`super::localmip::LocalMip::seed_outside`])。解が出れば返す。
/// 3. 直せなければ (LCG): D 以外の整数列を x* の値に置く仮定で、打ち切り値 (暫定解) の下の LCG を解く。仮定を全部満たす解は暫定解より良い。
///    矛盾すれば核 (仮定の部分集合) は「この近傍に良い解がない」の証明で、学んだ節と一緒に出どころ「heur」の Below(U) の節として木に渡す
///    (呼ぶ側)。核が空なら、打ち切り値より良い解はない (閉じた)。
/// 壊し方・壊す数・直し方 (2 と 3 の両方、Local-MIP だけ、LCG だけ) は、それぞれ成果 ÷ 手間の Thompson 抽出 ([`rpick`]) で選ぶ。
/// 両方のときの手間の分け方は半分ずつ (2 つの役に同じ取り分)。成果は暫定解の改善の相対の量 (|z − z'| / max(|z|, |z'|)) と、
/// 新しく出した節の重みの和 ((1/2)^長さ、同じ節は 1 度だけ) の和 (1 回で 1 まで)
pub(crate) struct Ruin {
    rng: u64,
    kind: [RArm; RKINDS],
    amount: Vec<RArm>,
    mode: [RArm; RMODES],
    seen: std::collections::HashSet<u64>,
    /// 統計: [回, Local-MIP の解, LCG の解, 核 (近傍に良い解なし), 予算切れ, 閉じた, 出した節, 壊した列の数の和, 仮定の数の和,
    /// 伝播 (印 `g`) の回, 伝播の後の解, 伝播で締まった自由な列の数の和]
    pub st: [u64; 12],
    /// 印 `a`: 塊 (問題の大きさ (列, 行) ごとに 1 回作る。塊がなければ `None`)
    blocks: Option<((usize, usize), Option<super::blocklns::Blocks>)>,
    /// 印 `o` (研磨、利用者の案): 研磨の腕 (成果は研磨での改善の相対の量) と、回の全体 (研磨するかの比べの相手)
    polish: RArm,
    round: RArm,
    /// 研磨の統計: [研磨した回, 良くなった回, 秒 × 1e6]、改善の相対の量の和
    pub pst: [u64; 3],
    pub pgain: f64,
    /// 統計: 壊し方ごとの回・解
    pub kst: [[u64; 2]; RKINDS],
    /// 統計: 直し方ごとの回・解
    pub mst: [[u64; 2]; RMODES],
    /// 壁時計の安全網 (呼ぶ側が回ごとに置く。求解の期限・呼び出しの 10 倍の網の早い方)。Local-MIP の直しは手間の予算で止めるが、
    /// Local-MIP の手間の数えは実時間より遅い問題がある (brazil3 1T の GAPALLOC=b で時間の上限 300 秒を 25 秒越えた)
    pub wall_end: Option<std::time::Instant>,
    /// 直し方の許し (`None` は今の形: Local-MIP・LCG・両方、印 `g` なら伝播の 2 つも)。FJLCG の推論だけの形 (`i`・`j`) は伝播の 2 つ
    /// (P→LM・P→FJ) だけを許す (LCG の探索・葉の LP を回さない)
    pub mode_mask: Option<[bool; RMODES]>,
}

impl Ruin {
    pub(crate) fn new(seed: u64) -> Self {
        Ruin { rng: seed | 1, kind: [RArm::default(); RKINDS], amount: Vec::new(), mode: [RArm::default(); RMODES], seen: Default::default(), st: [0; 12], blocks: None, polish: RArm::default(), round: RArm::default(), pst: [0; 3], pgain: 0.0, kst: [[0; 2]; RKINDS], mst: [[0; 2]; RMODES], wall_end: None, mode_mask: None }
    }

    fn next(&mut self) -> u64 {
        self.rng ^= self.rng << 13;
        self.rng ^= self.rng >> 7;
        self.rng ^= self.rng << 17;
        self.rng
    }

    fn below(&mut self, k: usize) -> usize {
        (self.next() % k.max(1) as u64) as usize
    }

    /// 節の重み ((1/2)^長さ、同じ節は 1 度だけ)。呼ぶ側が、この回に出した節と、今の LCG の探索の区切りで学んだ節の成果に使う (同じ物差し)
    pub(crate) fn clause_gain(&mut self, c: &[Lit]) -> f64 {
        use std::hash::{Hash, Hasher};
        let mut ks: Vec<(usize, bool, u64)> = c.iter().map(|&(j, u, v)| (j, u, v.to_bits())).collect();
        ks.sort_unstable();
        let mut hs = std::collections::hash_map::DefaultHasher::new();
        ks.hash(&mut hs);
        if !self.seen.insert(hs.finish()) || c.is_empty() {
            return 0.0;
        }
        crate::mip::half_pow(c.len().min(2000) as i32)
    }

    /// 1 回回す。`x` は暫定解 (この問題の列の値)、`z` はその目的値 (定数項を含む)、`work` は手間の予算 (1e9 = 1 秒)。`lcg` は仮定と手間の
    /// 予算と「伝播だけか」(印 `g` の直し方、[`super::proprepair::propagate`]) を受けて打ち切り値の下の仮定つきの LCG を回す口。`out_cl` には核 (近傍に良い解がない証明、Below(U) の節) を足す。
    /// 戻り値は (結果, この回の成果 (0〜1、節の分は呼ぶ側が学んだ節を足す前の核の分))
    pub(crate) fn step(
        &mut self,
        p: &MipProblem,
        lo: &[f64],
        up: &[f64],
        x: &[f64],
        z: f64,
        work: f64,
        stop: Option<&std::sync::atomic::AtomicBool>,
        lcg: &mut dyn FnMut(&[Lit], f64, bool) -> UnderRes,
        out_cl: &mut Vec<Vec<Lit>>,
    ) -> (RStep, f64) {
        let n = p.n;
        if x.len() != n || !z.is_finite() {
            return (RStep::Nothing, 0.0);
        }
        let t0 = crate::ticks::total();
        self.st[0] += 1;
        let free: Vec<usize> = (0..n).filter(|&j| p.is_int[j] && lo[j] < up[j]).collect();
        if free.is_empty() {
            return (RStep::Nothing, 0.0);
        }
        let nb = free.len();
        let levels = (usize::BITS - (nb - 1).leading_zeros()).max(1) as usize;
        if self.amount.len() != levels {
            self.amount = vec![RArm::default(); levels];
        }
        // 目的への寄与 (境界の良い側からの離れ × |c|)
        let contrib: Vec<f64> = free
            .iter()
            .map(|&j| {
                let c = p.cost[j];
                let d = if c > 0.0 { x[j] - lo[j] } else if c < 0.0 { up[j] - x[j] } else { 0.0 };
                if d.is_finite() { (c.abs() * d).max(0.0) } else { 0.0 }
            })
            .collect();
        let csum: f64 = contrib.iter().sum();
        // 印 `a`: 塊を (問題ごとに 1 回) 作る
        if super::lcgprimal('a') && self.blocks.as_ref().is_none_or(|(k, _)| *k != (p.n, p.m)) {
            let b = super::blocklns::Blocks::detect(p, lo, up);
            let ok = b.axis_ok(0) || b.axis_ok(1);
            self.blocks = Some(((p.n, p.m), ok.then_some(b)));
        }
        let bl = self.blocks.as_ref().and_then(|(_, b)| b.as_ref()).filter(|_| super::lcgprimal('a'));
        let kind_ok = [true, p.m > 0, csum > 0.0, bl.is_some_and(|b| b.axis_ok(0)), bl.is_some_and(|b| b.axis_ok(1))];
        let mut rng = self.rng;
        let kind = rpick(&self.kind, &kind_ok, &mut rng);
        let lv = rpick(&self.amount, &vec![true; levels], &mut rng);
        let g_on = super::lcgprimal('g');
        let mode_ok = self.mode_mask.unwrap_or([true, true, true, g_on, g_on]);
        let mode = rpick(&self.mode, &mode_ok, &mut rng);
        self.rng = rng;
        let want = nb.div_ceil(1usize << (lv + 1).min(63));
        let want = want.max(1);
        // 1. 壊す列
        let mut broken = vec![false; n];
        let mut nbroken = 0usize;
        match kind {
            0 => {
                // 乱数 (部分的な Fisher-Yates)
                let mut ord = free.clone();
                for i in 0..want.min(nb) {
                    let k = i + self.below(nb - i);
                    ord.swap(i, k);
                    broken[ord[i]] = true;
                    nbroken += 1;
                }
            }
            1 => {
                // 行の塊: 乱数の行から幅優先 (行 → 列 → 行)
                let mut seen_r = vec![false; p.m];
                let mut q: std::collections::VecDeque<usize> = std::collections::VecDeque::new();
                while nbroken < want {
                    if q.is_empty() {
                        let r0 = self.below(p.m);
                        let r = (0..p.m).map(|d| (r0 + d) % p.m).find(|&r| !seen_r[r]);
                        let Some(r) = r else { break };
                        seen_r[r] = true;
                        q.push_back(r);
                    }
                    let Some(r) = q.pop_front() else { break };
                    for &(j, _) in &p.rows[r] {
                        if nbroken >= want {
                            break;
                        }
                        if p.is_int[j] && lo[j] < up[j] && !broken[j] {
                            broken[j] = true;
                            nbroken += 1;
                        }
                        for &(r2, _) in &p.cols[j] {
                            if !seen_r[r2] {
                                seen_r[r2] = true;
                                q.push_back(r2);
                            }
                        }
                    }
                }
            }
            3 | 4 => {
                // 印 `a`: BLOCKLNS の塊の軸 A (事象の塊) か B (資源の成分) で、乱数の塊から隣へ広げる
                let blocks = self.blocks.take();
                if let Some((_, Some(b))) = blocks.as_ref() {
                    let fr = |j: usize| p.is_int[j] && lo[j] < up[j];
                    let mut rnd = |k: usize| self.below(k);
                    for j in b.grow(kind - 3, want, &fr, &mut rnd) {
                        if !broken[j] {
                            broken[j] = true;
                            nbroken += 1;
                        }
                    }
                }
                self.blocks = blocks;
            }
            _ => {
                // 目的への寄与に比例して (重複なし) 引く
                let mut w = contrib.clone();
                let mut tot = csum;
                while nbroken < want && tot > 0.0 {
                    let r = (self.next() >> 11) as f64 / (1u64 << 53) as f64 * tot;
                    let mut acc = 0.0;
                    let mut pick = None;
                    for (i, &wi) in w.iter().enumerate() {
                        acc += wi;
                        if wi > 0.0 && acc >= r {
                            pick = Some(i);
                            break;
                        }
                    }
                    let i = pick.unwrap_or_else(|| w.iter().rposition(|&v| v > 0.0).unwrap_or(0));
                    if w[i] <= 0.0 {
                        break;
                    }
                    tot -= w[i];
                    w[i] = 0.0;
                    broken[free[i]] = true;
                    nbroken += 1;
                }
            }
        }
        self.st[7] += nbroken as u64;
        let lm_on = mode <= 1;
        let lcg_on = mode == 0 || mode == 2;
        let lm_work = if lcg_on { work / 2.0 } else { work };
        let mut res = RStep::Nothing;
        let mut z_new = z;
        // 2. Local-MIP (壊していない整数列を固める)
        if lm_on && nbroken > 0 {
            let mut l2 = lo.to_vec();
            let mut u2 = up.to_vec();
            for &j in &free {
                if !broken[j] {
                    let v = x[j].round().clamp(lo[j], up[j]);
                    l2[j] = v;
                    u2[j] = v;
                }
            }
            if let Some(mut lm) = super::localmip::LocalMip::new(p, &l2, &u2, self.next(), true) {
                if lm.seed_outside(x, z) {
                    match self.wall_end {
                        Some(t) => lm.run_work_until(lm_work, t, stop, &|_| {}),
                        None => lm.run_work(lm_work, stop, &|_| {}),
                    }
                    if let Some(y) = lm.res.best.clone() {
                        let zy = p.objective(&y);
                        if p.is_feasible(&y, 1e-6) && zy < z - 1e-9 * z.abs().max(1.0) {
                            self.st[1] += 1;
                            self.mst[mode][1] += 1;
                            self.kst[kind][1] += 1;
                            z_new = zy;
                            res = RStep::Sol(y);
                        }
                    }
                }
            }
        }
        // 3. LCG (壊していない整数列を x* の値に置く仮定、打ち切り値の下)
        let mut cgain = 0.0;
        if lcg_on && matches!(res, RStep::Nothing) && !stop.is_some_and(|s| s.load(std::sync::atomic::Ordering::Relaxed)) {
            let mut lits: Vec<Lit> = Vec::new();
            for &j in &free {
                if broken[j] {
                    continue;
                }
                let v = x[j].round().clamp(lo[j], up[j]);
                if v < up[j] {
                    lits.push((j, true, v));
                }
                if v > lo[j] {
                    lits.push((j, false, v));
                }
            }
            self.st[8] += lits.len() as u64;
            let left = (work - (crate::ticks::total() - t0)).max(work / 2.0);
            let (u, _) = lcg(&lits, left, false);
            if env_str!("ENOMOTO_MIP_LCGPRIMAL_DIAG").is_some() {
                let r = match &u {
                    Under::Sat(_) => "sat".to_string(),
                    Under::Unsat { core, cutoff } => format!("core {} (cutoff {:?}): {:?}", core.len(), cutoff, &core[..core.len().min(8)]),
                    Under::Budget => "budget".to_string(),
                    Under::Cube(_) => "cube".to_string(),
                };
                eprintln!("RUINLM_DIAG: z {z} kind {kind} level {lv} mode {mode} broken {nbroken} of {nb}, {} assumptions: {r}", lits.len());
            }
            match u {
                Under::Sat(sol) => {
                    let y = sol[..n.min(sol.len())].to_vec();
                    self.st[2] += 1;
                    self.mst[mode][1] += 1;
                    self.kst[kind][1] += 1;
                    z_new = p.objective(&y);
                    res = RStep::Sol(y);
                }
                Under::Unsat { core, .. } => {
                    if core.is_empty() {
                        self.st[5] += 1;
                        res = RStep::Closed;
                    } else {
                        self.st[3] += 1;
                        cgain += self.clause_gain(&core);
                        self.st[6] += 1;
                        out_cl.push(core);
                    }
                }
                _ => self.st[4] += 1,
            }
        }
        // 印 `g` (13 節): 壊していない整数列を x* に固める仮定で伝播だけを回し、矛盾すれば核 (近傍に良い解がない証明)、
        // 矛盾しなければ締まった範囲で Local-MIP (3) か FJ (4) を回す ([`super::proprepair::repair`])
        if mode >= 3 && nbroken > 0 && !stop.is_some_and(|s| s.load(std::sync::atomic::Ordering::Relaxed)) {
            let fix: Vec<(usize, f64, f64)> = free.iter().filter(|&&j| !broken[j]).map(|&j| (j, x[j], x[j])).collect();
            let fr: Vec<usize> = (0..n).filter(|&j| broken[j] || (!p.is_int[j] && lo[j] < up[j])).collect();
            let ask = super::proprepair::Ask { lo, up, fix: &fix, free: &fr, u: z, start: x };
            let fill = if mode == 3 { super::proprepair::Fill::Lm } else { super::proprepair::Fill::Fj };
            let seed = self.next();
            let o = super::proprepair::repair(p, &ask, fill, work, seed, stop, lcg);
            self.st[9] += 1;
            self.st[8] += fix.len() as u64;
            self.st[11] += o.tightened as u64;
            match o.prop {
                super::proprepair::Prop::Core(core) => {
                    self.st[3] += 1;
                    cgain += self.clause_gain(&core);
                    self.st[6] += 1;
                    out_cl.push(core);
                }
                super::proprepair::Prop::Closed => {
                    self.st[5] += 1;
                    res = RStep::Closed;
                }
                super::proprepair::Prop::Budget => self.st[4] += 1,
                _ => {}
            }
            if env_str!("ENOMOTO_MIP_LCGPRIMAL_DIAG").is_some() {
                eprintln!("RUINLM_DIAG: z {z} kind {kind} level {lv} mode {mode} broken {nbroken} of {nb}, {} fixed, tightened {}, sol {}", fix.len(), o.tightened, o.sol.is_some());
            }
            if let Some(y) = o.sol {
                self.st[10] += 1;
                self.mst[mode][1] += 1;
                self.kst[kind][1] += 1;
                z_new = p.objective(&y);
                res = RStep::Sol(y);
            }
        }
        // 印 `o` (研磨、利用者の案): 直した解の整数列を固め、連続列の LP を元の目的で解く ([`super::polish_in_problem`])。連続列が
        // なければ回さない。研磨するかは、研磨の成果 ÷ 手間 (θ ~ Beta) と回の全体の成果 ÷ 手間を比べて決める (まだ研磨していなければ研磨する)
        if super::lcgprimal('o') && p.is_int.iter().any(|&b| !b) {
            if let RStep::Sol(y) = &mut res {
                let mut rng = self.rng;
                let go = self.polish.s.n == 0.0 || {
                    let tp = super::hybrid::beta_draw(&self.polish.s, &mut rng) / (self.polish.ticks / self.polish.s.n).max(1.0);
                    let tr = super::hybrid::beta_draw(&self.round.s, &mut rng) / (self.round.ticks / self.round.s.n.max(1.0)).max(1.0);
                    tp >= tr
                };
                self.rng = rng;
                if go {
                    let (w0, k0) = (std::time::Instant::now(), crate::ticks::total());
                    let mut y2 = y.clone();
                    let zy = p.objective(y);
                    let mut g = 0.0;
                    if let Some(zn) = super::polish_in_problem(p, &mut y2, zy) {
                        if zn < zy - 1e-9 * zy.abs().max(1.0) && p.is_feasible(&y2, 1e-6) {
                            g = rel_imp(zy - p.offset, zn - p.offset);
                            *y = y2;
                            z_new = zn;
                            self.pst[1] += 1;
                        }
                    }
                    self.pst[0] += 1;
                    self.pst[2] += (w0.elapsed().as_secs_f64() * 1e6) as u64;
                    self.pgain += g;
                    self.polish.s.n += 1.0;
                    self.polish.s.hits += g.min(1.0);
                    self.polish.ticks += (crate::ticks::total() - k0).max(1.0);
                }
            }
        }
        self.mst[mode][0] += 1;
        self.kst[kind][0] += 1;
        let imp = rel_imp(z - p.offset, z_new - p.offset);
        let gain = (imp + cgain).min(1.0) + if matches!(res, RStep::Closed) { 1.0 } else { 0.0 };
        let r = gain.min(1.0);
        let tk = (crate::ticks::total() - t0).max(1.0);
        for a in [&mut self.kind[kind], &mut self.amount[lv], &mut self.mode[mode], &mut self.round] {
            a.s.n += 1.0;
            a.s.hits += r;
            a.ticks += tk;
        }
        (res, gain.min(1.0))
    }

    /// 統計の 1 行 (診断)
    pub(crate) fn line(&self) -> String {
        let s = &self.st;
        let ks: Vec<String> = (0..RKINDS).map(|k| format!("{} {}/{}", RKIND_NAMES[k], self.kst[k][1], self.kst[k][0])).collect();
        let ms: Vec<String> = (0..RMODES).map(|k| format!("{} {}/{}", RMODE_NAMES[k], self.mst[k][1], self.mst[k][0])).collect();
        let am: Vec<String> = self.amount.iter().enumerate().filter(|(_, a)| a.s.n > 0.0).map(|(k, a)| format!("1/2^{}: {}", k + 1, a.s.n as u64)).collect();
        format!(
            "rounds {}, LM solutions {}, LCG solutions {}, cores {}, budget {}, closed {}, clauses {}, broken cols {}, assumptions {}, prop rounds {} (solutions {}, tightened cols {}); kinds (sol/rounds) {}; modes {}; amounts {}; polish {} (improved {}, rel gain {:.3e}, {:.3}s)",
            s[0], s[1], s[2], s[3], s[4], s[5], s[6], s[7], s[8], s[9], s[10], s[11], ks.join(", "), ms.join(", "), am.join(", "), self.pst[0], self.pst[1], self.pgain, self.pst[2] as f64 * 1e-6
        )
    }
}
