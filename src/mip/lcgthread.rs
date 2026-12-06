//! `ENOMOTO_MIP_LCGTHREAD` (既定 `efi`、`=0`・`off` で切 = 前の形。親の依頼、利用者の承認。analysis/lcgthread_20261206):
//! 複数スレッドの求解で、LCG の探索役 ([`super::lcg::Engine`]) を 1 本の専用のスレッドで回し続ける。
//!
//! 値の文字 (`1` だけなら段 1):
//! - (段 1、いつも) 今の既定は 0 番のスレッドが木の仕事の合間に取り分 (LCGBANK) で LCG を回す。これを入れると、根の始めから木の終わりまで
//!   専用のスレッドが LCG を回す。0 番のスレッドの取り分の LCG は回さない。段 1 では木のスレッドを 1 本減らす (使うコアの数は同じ)。
//! - `e` (段 2): 木のスレッドは減らさず、最後の木のスレッドを入れ替わりのスレッドにする。役 ([`Shared::role`]) が LCG の間は
//!   入れ替わりのスレッドが手元のノードを共有の待ち行列へ出してノードを取らずに待ち、木の間は LCG のスレッドが止まって入れ替わりの
//!   スレッドが木の仕事をする。どちらの役にするかは効率 (成果 / 秒) の比べで決める ([`Eff`])。決め打ちの値は置かない。
//! - `f`: 葉の LP が実行不能・打ち切り以上なら、Farkas の射線・双対値から証明の行を作って返す (試作 `LCGF` の `lcg_leaf_lp` と同じ形)。
//!   証明が作れなくても、LP が示した葉は「確かめられない」でなく閉じた葉にする (決定の否定を学ぶ。探索役は根から始めたので大域的に正しい)。
//! - `i` (`e` と使う): 根の段 (木のスレッドを起こす前) は、空きのコアがあるときだけ回る。自分以外で走っている・走るのを待っている
//!   スレッド (根の LP の取り合い・FJ / Local-MIP・カットなど) の数が使うコアの数 (スレッド数) に届いている間は休み、前の区切りの
//!   壁時計の秒だけ待って見直す。決め打ちの値は置かず、空きの有無だけで決める。木の段は `e` の役の入れ替えのまま。
//!   空きは Linux の `/proc` で数える。Linux 以外 (macOS・Windows) や `/proc` が読めないときは数えられないので「空きあり」とし、
//!   `ef` と同じ動きになる (cfg で分けず、読めなければそう扱う)。
//!
//! 受け渡し:
//! - 向きは今の既定と同じ: LCG の学んだ節・見つけた解・閉じたことを木へ (0 番のスレッドが取り込む。長さ 1 の節は大域の境界になり、
//!   ほかのスレッドへは今の共有の道で伝わる)。木から LCG へは打ち切り値と好む値 (phase、暫定解) だけ。cbp (木の節・双対証明) は入れない。
//! - 区切りは手間で決める: LCG の 1 区切りは、再スタート 1 回か、前の区切りの間に 0 番のスレッドが使った手間 (ticks) と同じ手間の早い方
//!   (最初の区切りは、起こすまでに 0 番のスレッドが使った手間)。木の側は 0 番のスレッドのノードの区切り (と根の段の決まった所) で取り込む。
//!   壁時計では区切らない。ただし今の複数スレッドの木そのものが決定的でない (錠と目安で受け渡す) ので、全体が同じ道筋になるわけではない。
//! - LCG が閉じたら、0 番のスレッドが `root_dead` を立て、CLOSESTOP の形で全スレッドを止める。
//! - 葉 (整数列が全部決まった定義域) の確かめは、このスレッドが自分の LP (問題の行だけ) で連続列を解く。
//! - 探索役は外から渡せる ([`spawn`] の `eng`)。後で前処理から回し続ける形 (融合の段 2) とつなぐため。
//! - 写しのメモリ (探索役・問題・LP) は、memguard の写し 1 つ ([`crate::memguard::est_copy`]、`MEMGUARD_PRE=m` の実測の比を掛けたもの) として
//!   取る。持てなければ専用のスレッドを起こさない (今の既定の取り分の LCG に戻る)。
use super::conflict_pool::Lit;
use super::domain::{Domain, FEASTOL};
use super::lcg::{Engine, Host, Leaf, Params};
use super::lp::{LpStatus, SolveLimits};
use super::lp_api::MipLp;
use super::logic::LogicView;
use super::problem::MipProblem;
use std::sync::atomic::{AtomicBool, AtomicU64, AtomicU8, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Instant;

/// 値 (既定 `efi`。`0`・`off` で切 = 前の形の取り分の LCG)
fn val() -> &'static str {
    env_def!("ENOMOTO_MIP_LCGTHREAD", "efi").unwrap_or("")
}

/// 使うか (既定で使う。`ENOMOTO_MIP_LCGTHREAD` が `0`・`off` なら切)
pub(crate) fn on() -> bool {
    !val().is_empty()
}

/// 値に文字 `c` があるか
pub(crate) fn has(c: char) -> bool {
    on() && val().contains(c)
}

/// 役: LCG のスレッドが回る (入れ替わりのスレッドは待つ)
pub(crate) const ROLE_LCG: u8 = 0;
/// 役: 入れ替わりのスレッドが木の仕事をする (LCG のスレッドは待つ)
pub(crate) const ROLE_TREE: u8 = 1;

/// 段 2 の成果の勘定 (成果報酬の物差しに後で乗せ替えられるよう、成果と秒を腕ごとに持つだけにする)。
/// - 成果 = 開いたノードの重み Σ 0.5^深さ (全スレッド) の減り。0 番のスレッドがノードごとに測り、その間に 0 番のスレッドで LCG の節が
///   効いた (矛盾か締めに使われた) なら LCG の成果、そうでなければ木の成果に足す (LCGBANK の `e` の (b) と同じ数え方。
///   ほかのスレッドで効いた LCG の節は見ない)。LCG が閉じたら終わり。
/// - 秒: LCG はこのスレッドが回った秒。木は木のスレッドの秒 (働いている木のスレッドの数 × 経過秒)。
/// - 効率は腕ごとに自分の成果だけでならす (LCGBANK の `o`): e = 成果 / 秒。木の効率が LCG より高ければ木へ、低ければ LCG へ。
/// - 成果 0 の腕の試し直し: 木の役にした後、暫定解が変わったか、木の役にしてからの経過秒が、木の役にした時刻 (求解の始めから) を越えたら
///   (待つ長さを倍々にする) LCG を 1 区切り試し直す。
#[derive(Default, Clone, Debug)]
pub(crate) struct Eff {
    pub p_lcg: f64,
    pub p_tree: f64,
    pub t_lcg: f64,
    pub t_tree: f64,
    /// 木の役にした時刻 (求解の始めからの秒) と、そのときの暫定解の値
    pub parked_at: f64,
    pub parked_z: Option<f64>,
    /// 0 番のスレッドの前の測り: (時刻, 開いた重み, LCG の節が効いた数)
    pub prev: Option<(f64, f64, u64)>,
    /// 役を変えた回数 [木へ, LCG へ]
    pub flips: [u64; 2],
}

impl Eff {
    /// 木の効率が LCG の効率より高いか (どちらも秒があり、木に成果があるときだけ比べる)
    fn tree_better(&self) -> bool {
        if self.t_lcg <= 0.0 || self.t_tree <= 0.0 || self.p_tree <= 0.0 {
            return false;
        }
        self.p_tree / self.t_tree > self.p_lcg / self.t_lcg
    }
}

/// 専用のスレッドと木の間の受け渡し箱
#[derive(Default)]
pub(crate) struct Shared {
    /// 木の側が立てる: 止める
    pub stop: AtomicBool,
    /// LCG が閉じた (打ち切り値より良い解がない、または実行不能)
    pub closed: AtomicBool,
    /// 段 2 の役 ([`ROLE_LCG`]・[`ROLE_TREE`])
    pub role: AtomicU8,
    /// 段 2: 入れ替わりのスレッドがいる (木のスレッドを起こした後に立つ)
    pub swing: AtomicBool,
    /// 段 2 の成果の勘定
    pub eff: Mutex<Eff>,
    /// 木の側が書く打ち切り値 (定数項を除いた目的の上界、f64 のビット)
    limit: AtomicU64,
    /// 0 番のスレッドが使った手間 (ticks、f64 のビット。取り込みのたびに書く)
    tree_ticks: AtomicU64,
    /// 木の側が書く好む値 (通し番号, 値)
    phase: Mutex<(u64, Vec<f64>)>,
    /// LCG から木へ: 学んだ節と見つけた最良の解
    out: Mutex<Outbox>,
    /// 診断: [LCG の秒 (µs), 衝突, 再スタート, 区切りの数, 学んだ節, 解, 閉じた時刻 (求解の始めからの ms、閉じなければ 0),
    /// 確かめられない葉, 葉の LP の数, 葉の LP の秒 (µs), 木が取り込んだ節, 木が取り込んだ解, 使った手間 (ticks),
    /// 葉の証明の行 (`f`), 証明の行なしで閉じた葉 (`f`)]
    /// 15: 根の段で空きのコアを待って休んだ秒 (µs、`i`)、16: 休んだ回数 (`i`)
    pub stats: [AtomicU64; 17],
}

#[derive(Default)]
struct Outbox {
    clauses: Vec<Vec<Lit>>,
    sol: Option<(f64, Vec<f64>)>,
}

impl Shared {
    pub(crate) fn new(limit: f64, ticks: f64) -> Self {
        let s = Self::default();
        s.limit.store(limit.to_bits(), Ordering::Relaxed);
        s.tree_ticks.store(ticks.to_bits(), Ordering::Relaxed);
        s
    }
    /// 木の側: 打ち切り値を書く (良くなったときだけ)
    pub(crate) fn post_limit(&self, v: f64) {
        let _ = self.limit.fetch_update(Ordering::Relaxed, Ordering::Relaxed, |b| (v < f64::from_bits(b)).then_some(v.to_bits()));
    }
    fn limit(&self) -> f64 {
        f64::from_bits(self.limit.load(Ordering::Relaxed))
    }
    /// 木の側: 0 番のスレッドが使った手間を書く
    pub(crate) fn post_ticks(&self, t: f64) {
        self.tree_ticks.store(t.to_bits(), Ordering::Relaxed);
    }
    fn tree_ticks(&self) -> f64 {
        f64::from_bits(self.tree_ticks.load(Ordering::Relaxed))
    }
    /// 木の側: 好む値を置く (暫定解が変わったとき)
    pub(crate) fn post_phase(&self, x: &[f64]) {
        let mut g = self.phase.lock().unwrap();
        g.0 += 1;
        g.1 = x.to_vec();
    }
    /// 木の側: LCG からの節と解を取り出す
    pub(crate) fn take(&self) -> (Vec<Vec<Lit>>, Option<Vec<f64>>) {
        let mut g = self.out.lock().unwrap();
        let cl = std::mem::take(&mut g.clauses);
        let x = g.sol.take().map(|(_, x)| x);
        self.stats[10].fetch_add(cl.len() as u64, Ordering::Relaxed);
        self.stats[11].fetch_add(u64::from(x.is_some()), Ordering::Relaxed);
        (cl, x)
    }
    pub(crate) fn stat(&self, i: usize) -> u64 {
        self.stats[i].load(Ordering::Relaxed)
    }
    /// 段 2: 役が LCG か (入れ替わりのスレッドが待つべきか)
    pub(crate) fn role_lcg(&self) -> bool {
        self.role.load(Ordering::Acquire) == ROLE_LCG
    }

    /// 段 2 (木の側、0 番のスレッドがノードごとに呼ぶ): 成果と木の秒を足し、木の役なら LCG に戻すかを決める。
    /// `now` は求解の始めからの秒、`w` は開いたノードの重み (全スレッド)、`cnt` は 0 番のスレッドで LCG の節が効いた数、
    /// `n_tree` は木のスレッドの数 (入れ替わりのスレッドを含む)
    pub(crate) fn account(&self, now: f64, w: f64, cnt: u64, n_tree: usize) {
        let mut e = self.eff.lock().unwrap();
        let lcg_role = self.role_lcg();
        if let Some((t0, w0, c0)) = e.prev {
            let busy = if lcg_role && self.swing.load(Ordering::Relaxed) { n_tree.saturating_sub(1) } else { n_tree };
            e.t_tree += (now - t0).max(0.0) * busy as f64;
            if w < w0 {
                if cnt > c0 {
                    e.p_lcg += w0 - w;
                } else {
                    e.p_tree += w0 - w;
                }
            }
        }
        e.prev = Some((now, w, cnt));
        // 木の役のとき: LCG の効率が高い、暫定解 (打ち切り値) が変わった、待ちが倍になったら LCG に戻す
        if !lcg_role && !self.closed.load(Ordering::Relaxed) {
            let back = !e.tree_better() || self.limit_z() != e.parked_z || now - e.parked_at >= e.parked_at;
            if back {
                e.flips[1] += 1;
                self.role.store(ROLE_LCG, Ordering::Release);
            }
        }
    }
}

/// 専用のスレッドの手綱 (落とすと止めて待つ)
pub(crate) struct Handle {
    pub sh: Arc<Shared>,
    th: Option<std::thread::JoinHandle<()>>,
    _mg: Option<crate::memguard::Token>,
}

/// 診断の行 (`LCGTHREAD: {...}`、標準エラー)。止めて待った後に 1 回出す (再スタートがあれば求解ごとに出る。最後の行が最後の求解)
fn report(sh: &Shared) {
    let s = |i| sh.stat(i);
    let e = sh.eff.lock().unwrap().clone();
    eprintln!(
        "LCGTHREAD: {{\"lcg_secs\": {:.3}, \"conflicts\": {}, \"restarts\": {}, \"rounds\": {}, \"learned\": {}, \"solutions\": {}, \"closed_at\": {}, \"unknown_leaves\": {}, \"leaf_lps\": {}, \"leaf_lp_secs\": {:.3}, \"tree_clauses\": {}, \"tree_sols\": {}, \"ticks\": {}, \"leaf_proofs\": {}, \"leaf_closed_noproof\": {}, \"p_lcg\": {:.4e}, \"p_tree\": {:.4e}, \"t_lcg\": {:.3}, \"t_tree\": {:.3}, \"to_tree\": {}, \"to_lcg\": {}, \"root_wait_secs\": {:.3}, \"root_waits\": {}}}",
        s(0) as f64 * 1e-6,
        s(1),
        s(2),
        s(3),
        s(4),
        s(5),
        if s(6) > 0 { format!("{:.3}", s(6) as f64 * 1e-3) } else { "null".into() },
        s(7),
        s(8),
        s(9) as f64 * 1e-6,
        s(10),
        s(11),
        s(12),
        s(13),
        s(14),
        e.p_lcg,
        e.p_tree,
        e.t_lcg,
        e.t_tree,
        e.flips[0],
        e.flips[1],
        s(15) as f64 * 1e-6,
        s(16)
    );
}

impl Handle {
    pub(crate) fn stop_join(&mut self) {
        self.sh.stop.store(true, Ordering::Relaxed);
        if let Some(t) = self.th.take() {
            let _ = t.join();
            report(&self.sh);
        }
    }
}

impl Drop for Handle {
    fn drop(&mut self) {
        self.stop_join();
    }
}

/// 探索役から専用のスレッドへの問い合わせ (自分の LP で葉の連続列を解く)
struct H<'a> {
    p: &'a MipProblem,
    sh: &'a Shared,
    lp: Option<crate::simplex::mip_lp::TwoStageLp>,
    best: f64,
    deadline: Option<Instant>,
    x0: Vec<f64>,
}

impl Host for H<'_> {
    fn limit(&self) -> f64 {
        self.sh.limit().min(self.best)
    }
    fn on_solution(&mut self, x: &[f64]) {
        let p = self.p;
        let z = p.objective(x) - p.offset;
        self.sh.stats[5].fetch_add(1, Ordering::Relaxed);
        if z < self.best {
            self.best = z;
            let mut g = self.sh.out.lock().unwrap();
            if g.sol.as_ref().is_none_or(|(z0, _)| z < *z0) {
                g.sol = Some((z, x.to_vec()));
            }
        }
    }
    fn leaf(&mut self, d: &Domain) -> Leaf {
        let p = self.p;
        let mut x: Vec<f64> = (0..p.n).map(|j| if p.is_int[j] { d.lo[j] } else { self.x0.get(j).copied().unwrap_or(d.lo[j]).clamp(d.lo[j], d.up[j]) }).collect();
        if !p.is_int.iter().all(|&b| b) {
            let limit = self.limit();
            let lp = self.lp.get_or_insert_with(|| crate::simplex::mip_lp::TwoStageLp::new(&p.col_lo, &p.col_up, &p.cost, &p.rows, &p.row_lo, &p.row_up));
            // `f`: 連続列も葉の定義域の範囲にする (証明の行が葉の境界で破れるように。試作 `LCGF` と同じ)。`f` なしは元の境界
            // (今の既定の `resolve_continuous` と同じ)
            let fp = has('f');
            for j in 0..p.n {
                let (lo, up) = if p.is_int[j] {
                    (d.lo[j], d.lo[j])
                } else if fp {
                    (d.lo[j], d.up[j])
                } else {
                    (p.col_lo[j], p.col_up[j])
                };
                lp.set_col_bounds(j, lo, up);
            }
            let t = Instant::now();
            let st = lp.solve(&SolveLimits { deadline: self.deadline, ..Default::default() });
            self.sh.stats[8].fetch_add(1, Ordering::Relaxed);
            self.sh.stats[9].fetch_add(t.elapsed().as_micros() as u64, Ordering::Relaxed);
            match st {
                LpStatus::Optimal => {
                    let y = lp.col_values();
                    for j in 0..p.n {
                        if !p.is_int[j] {
                            x[j] = y[j];
                        }
                    }
                    if fp && p.objective(&x) - p.offset >= limit {
                        let r = proof_row(lp, p, &lp.row_duals(), true, limit, d);
                        self.sh.stats[if r.is_some() { 13 } else { 14 }].fetch_add(1, Ordering::Relaxed);
                        return Leaf::Infeasible(r);
                    }
                }
                LpStatus::Infeasible if fp => {
                    let r = lp.farkas_ray().and_then(|y| {
                        let neg: Vec<f64> = y.iter().map(|v| -v).collect();
                        proof_row(lp, p, &y, false, limit, d).or_else(|| proof_row(lp, p, &neg, false, limit, d))
                    });
                    self.sh.stats[if r.is_some() { 13 } else { 14 }].fetch_add(1, Ordering::Relaxed);
                    return Leaf::Infeasible(r);
                }
                _ => {}
            }
        }
        if p.is_feasible(&x, FEASTOL) {
            Leaf::Feasible(x)
        } else {
            self.sh.stats[7].fetch_add(1, Ordering::Relaxed);
            Leaf::Unknown
        }
    }
}

/// LP の行の重み `y` から証明の行 `coefs x <= rhs` を作る (試作 `LCGF` の `lcg_proof_row` と同じ作り。LP は問題の行だけなので、
/// 大域の境界の代わりに問題の列の境界を使う)。`obj` なら双対証明 (`c - y A`、右辺 `limit - Σ y b`)、そうでなければ Farkas (`-y A`、右辺 `-Σ y b`)。
/// 固定された列と極小の係数は境界で右辺に移す。定義域 `d` で最小活動量が右辺を (数値誤差の見積もりを越えて) 超えていれば返す
fn proof_row(lp: &crate::simplex::mip_lp::TwoStageLp, p: &MipProblem, y: &[f64], obj: bool, limit: f64, d: &Domain) -> Option<(Vec<(usize, f64)>, f64)> {
    let nr = lp.num_rows();
    let m = y.iter().take(nr).fold(0.0f64, |m, v| m.max(v.abs()));
    if !(m > 0.0 && m.is_finite()) {
        return None;
    }
    let sc = if obj { 1.0 } else { 1.0 / m };
    let mut dv = if obj { p.cost.clone() } else { vec![0.0; p.n] };
    let (mut konst, mut num_err) = (0.0f64, 0.0f64);
    for (i, &yi0) in y.iter().enumerate().take(nr) {
        let yi = yi0 * sc;
        if yi.abs() <= 1e-12 {
            continue;
        }
        let (lo, up) = lp.row_bounds(i);
        let b = if yi > 0.0 { lo } else { up };
        if !b.is_finite() {
            continue;
        }
        konst += yi * b;
        num_err += yi.abs() * (1.0 + b.abs());
        for &(j, a) in lp.row_ref(i) {
            dv[j] -= yi * a;
        }
    }
    let dmax = dv.iter().fold(0.0f64, |m, v| m.max(v.abs()));
    if dmax <= 1e-9 {
        return None;
    }
    let mut coefs: Vec<(usize, f64)> = Vec::new();
    for (j, &dj) in dv.iter().enumerate() {
        if dj == 0.0 {
            continue;
        }
        let (gl, gu) = (p.col_lo[j], p.col_up[j]);
        if gl == gu || dj.abs() <= 1e-9 * dmax {
            let mm = if dj > 0.0 { dj * gl } else { dj * gu };
            if mm.is_finite() {
                konst += mm;
                num_err += dj.abs() * (1.0 + gl.abs().max(gu.abs()));
            } else if gl != gu {
                coefs.push((j, dj));
            }
            continue;
        }
        let b = if dj > 0.0 { d.lo[j] } else { d.up[j] };
        if b.is_finite() {
            num_err += dj.abs() * (1.0 + b.abs());
        }
        coefs.push((j, dj));
    }
    let rhs = if obj { limit - konst } else { -konst };
    let minact: f64 = coefs.iter().map(|&(j, a)| if a > 0.0 { a * d.lo[j] } else { a * d.up[j] }).sum();
    let tol = num_err * tunable!("ENOMOTO_T_MIP_PROOF_NUM_TOL", 1e-9, f64);
    (minact.is_finite() && rhs.is_finite() && minact > rhs + tol).then_some((coefs, rhs))
}

/// 専用のスレッドを起こす。`eng` は始めの探索役 (根の定義域から作ったもの、または外から渡すもの)。`start` は求解の始め (閉じた時刻・
/// 段 2 の勘定の時計)。`ticks0` は起こすまでに 0 番のスレッドが使った手間 (最初の区切りの手間)。写しのメモリを持てなければ `None`
#[allow(clippy::too_many_arguments)]
pub(crate) fn spawn(
    p: Arc<MipProblem>,
    mut eng: Engine,
    mut logic: Option<LogicView>,
    max_len: usize,
    limit: f64,
    deadline: Option<Instant>,
    start: Instant,
    ticks0: f64,
    cores: usize,
) -> Option<Handle> {
    let mg = if crate::memguard::on() {
        Some(crate::memguard::acquire(crate::memguard::Kind::Worker, crate::memguard::est_copy(p.m, p.n, p.nnz))?)
    } else {
        None
    };
    let sh = Arc::new(Shared::new(limit, ticks0));
    let sh2 = sh.clone();
    let stage2 = has('e');
    // `i`: 根の段 (木のスレッドを起こす前) は空きのコアがあるときだけ回る
    let root_idle = stage2 && has('i');
    let th = std::thread::Builder::new()
        .name("lcg".into())
        .spawn(move || {
            let p = &*p;
            let sh = &*sh2;
            let obj: Vec<(usize, f64)> = (0..p.n).filter(|&j| p.cost[j] != 0.0).map(|j| (j, p.cost[j])).collect();
            let mut h = H { p, sh, lp: None, best: f64::INFINITY, deadline, x0: Vec::new() };
            let mut seen = 0u64;
            // 1 区切りの手間: 前の区切りの間に 0 番のスレッドが使った手間 (最初は起こすまでの手間)。0 番のスレッドが取り込んでいなければ前のまま
            let mut budget = ticks0.max(f64::MIN_POSITIVE);
            let me = own_tid();
            // 根の段で空きを見直す間合い: 前の区切りの壁時計の秒 (最初は見張りと同じ 0.5 ms)
            let mut wait = std::time::Duration::from_micros(500);
            while !sh.stop.load(Ordering::Relaxed) && deadline.is_none_or(|d| Instant::now() < d) {
                // 段 2: 木の役の間は待つ
                if stage2 && !sh.role_lcg() {
                    std::thread::sleep(std::time::Duration::from_micros(500));
                    continue;
                }
                // `i`: 根の段で、ほかのスレッドがコアを全部使っている間は休む (空きの有無だけで決める)
                if root_idle && !sh.swing.load(Ordering::Relaxed) && !idle_core(me.as_deref(), cores) {
                    let t = Instant::now();
                    std::thread::sleep(wait);
                    sh.stats[15].fetch_add((t.elapsed().as_secs_f64() * 1e6) as u64, Ordering::Relaxed);
                    sh.stats[16].fetch_add(1, Ordering::Relaxed);
                    continue;
                }
                // 区切りの頭で好む値を取り込む
                {
                    let g = sh.phase.lock().unwrap();
                    if g.0 != seen {
                        seen = g.0;
                        eng.set_phase(p, &g.1);
                        h.x0 = g.1.clone();
                    }
                }
                let t = Instant::now();
                let k0 = crate::ticks::total();
                let tt0 = sh.tree_ticks();
                let (_, out) = eng.solve_under(
                    p,
                    logic.as_mut(),
                    &Params { budget_ticks: budget, deadline, max_len, obj: &obj, phase: Vec::new(), stop: Some(&sh.stop), max_restarts: 1 },
                    &mut h,
                    &[],
                );
                let dtt = sh.tree_ticks() - tt0;
                if dtt > 0.0 {
                    budget = dtt;
                }
                let secs = t.elapsed().as_secs_f64();
                wait = t.elapsed().max(std::time::Duration::from_micros(500));
                let st = &sh.stats;
                st[0].fetch_add((secs * 1e6) as u64, Ordering::Relaxed);
                st[1].fetch_add(out.conflicts, Ordering::Relaxed);
                st[2].fetch_add(out.restarts, Ordering::Relaxed);
                st[3].fetch_add(1, Ordering::Relaxed);
                st[4].fetch_add((out.learned.len() + out.learned_img.len()) as u64, Ordering::Relaxed);
                st[12].fetch_add((crate::ticks::total() - k0).max(0.0) as u64, Ordering::Relaxed);
                if !out.learned.is_empty() || !out.learned_img.is_empty() {
                    let mut g = sh.out.lock().unwrap();
                    g.clauses.extend(out.learned);
                    g.clauses.extend(out.learned_img);
                }
                if out.end == super::lcg::End::Closed {
                    st[6].store(start.elapsed().as_millis().max(1) as u64, Ordering::Relaxed);
                    sh.closed.store(true, Ordering::Release);
                    break;
                }
                // 段 2: 区切りの終わりで、木の効率が高ければ木の役にする (入れ替わりのスレッドがいるときだけ)
                let mut e = sh.eff.lock().unwrap();
                e.t_lcg += secs;
                if stage2 && sh.swing.load(Ordering::Relaxed) && e.tree_better() {
                    let now = start.elapsed().as_secs_f64();
                    e.parked_at = now;
                    e.parked_z = sh.limit_z();
                    e.flips[0] += 1;
                    sh.role.store(ROLE_TREE, Ordering::Release);
                }
            }
        })
        .expect("LCG のスレッドを起こせない");
    Some(Handle { sh, th: Some(th), _mg: mg })
}

/// このスレッドの番号 (`/proc/thread-self` の指す先の最後)。読めなければ `None`
fn own_tid() -> Option<String> {
    let l = std::fs::read_link("/proc/thread-self").ok()?;
    Some(l.file_name()?.to_string_lossy().into_owned())
}

/// `i`: 空きのコアがあるか。自分以外で走っている・走るのを待っている (状態 `R`) スレッドの数がコアの数より少なければ空きあり。
/// 読めなければ空きありとみなす (今の e と同じ動き)
fn idle_core(me: Option<&str>, cores: usize) -> bool {
    let Ok(rd) = std::fs::read_dir("/proc/self/task") else {
        return true;
    };
    let mut busy = 0usize;
    for e in rd.flatten() {
        let name = e.file_name();
        if me.is_some_and(|m| name.to_str() == Some(m)) {
            continue;
        }
        let Ok(st) = std::fs::read_to_string(e.path().join("stat")) else {
            continue;
        };
        // 形: "tid (名前) 状態 ..."。名前に括弧が入りうるので最後の ')' の後を読む
        if st.rfind(')').and_then(|k| st[k + 1..].trim_start().chars().next()) == Some('R') {
            busy += 1;
            if busy >= cores {
                return false;
            }
        }
    }
    true
}

impl Shared {
    /// 段 2 の試し直しの目安にする暫定解の値 (打ち切り値で代える。暫定解が変われば打ち切り値も変わる)
    fn limit_z(&self) -> Option<f64> {
        let v = self.limit();
        v.is_finite().then_some(v)
    }
}
