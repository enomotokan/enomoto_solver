//! 試作 `ENOMOTO_MIP_LCGTHREAD` (既定は切。親の依頼、利用者の承認。analysis/lcgthread_20261206):
//! 複数スレッドの求解で、LCG の探索役 ([`super::lcg::Engine`]) を 1 本の専用のスレッドで止めずに回し続ける (段 1)。
//!
//! - 今の既定は 0 番のスレッドが木の仕事の合間に取り分 (LCGBANK) で LCG を回す。これを入れると、木のスレッドを 1 本減らし
//!   (使うコアの数は同じ)、根の始めから木の終わりまで専用のスレッドが LCG を回す。0 番のスレッドの取り分の LCG は回さない。
//! - 受け渡しは今の既定と同じ向き: LCG の学んだ節・見つけた解・閉じたことを木へ (0 番のスレッドが取り込む。長さ 1 の節は大域の境界になり、
//!   ほかのスレッドへは今の共有の道で伝わる)。木から LCG へは打ち切り値と好む値 (phase、暫定解) だけ。cbp (木の節・双対証明) は入れない。
//! - 受け渡しの区切りは手間で決める: LCG 側は再スタート 1 回ごと (Luby の 1 区切り) に出し入れし、木の側は 0 番のスレッドのノードの区切り
//!   (と根の段の決まった所) で取り込む。壁時計では区切らない。ただし今の複数スレッドの木そのものが決定的でない (錠と目安で受け渡す) ので、
//!   全体が同じ道筋になるわけではない。
//! - LCG が閉じたら、0 番のスレッドが `root_dead` を立て、CLOSESTOP の形で全スレッドを止める。
//! - 葉 (整数列が全部決まった定義域) の確かめは、このスレッドが自分の LP (問題の行だけ) で連続列を解く (今の既定の
//!   [`super::solver`] の `resolve_continuous` と同じく、実行可能なら解、そうでなければ確かめられない)。
//! - 探索役は外から渡せる ([`spawn`] の `eng`)。後で前処理から回し続ける形 (融合の段 2) とつなぐため。
use super::conflict_pool::Lit;
use super::domain::{Domain, FEASTOL};
use super::lcg::{Engine, Host, Leaf, Params};
use super::lp::{LpStatus, SolveLimits};
use super::logic::LogicView;
use super::problem::MipProblem;
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Instant;

/// 試作を使うか (`ENOMOTO_MIP_LCGTHREAD` が `0`・`off` 以外で立っている)
pub(crate) fn on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_LCGTHREAD").is_some_and(|v| !matches!(v, "" | "0" | "off")))
}

/// 専用のスレッドと木の間の受け渡し箱
#[derive(Default)]
pub(crate) struct Shared {
    /// 木の側が立てる: 止める
    pub stop: AtomicBool,
    /// LCG が閉じた (打ち切り値より良い解がない、または実行不能)
    pub closed: AtomicBool,
    /// 木の側が書く打ち切り値 (定数項を除いた目的の上界、f64 のビット)
    limit: AtomicU64,
    /// 木の側が書く好む値 (通し番号, 値)
    phase: Mutex<(u64, Vec<f64>)>,
    /// LCG から木へ: 学んだ節と見つけた最良の解
    out: Mutex<Outbox>,
    /// 診断: [LCG の秒 (µs), 衝突, 再スタート, 区切りの数, 学んだ節, 解, 閉じた時刻 (求解の始めからの ms、閉じなければ 0),
    /// 確かめられない葉, 葉の LP の数, 葉の LP の秒 (µs), 木が取り込んだ節, 木が取り込んだ解, 使った手間 (ticks)]
    pub stats: [AtomicU64; 13],
}

#[derive(Default)]
struct Outbox {
    clauses: Vec<Vec<Lit>>,
    sol: Option<(f64, Vec<f64>)>,
}

impl Shared {
    pub(crate) fn new(limit: f64) -> Self {
        let s = Self::default();
        s.limit.store(limit.to_bits(), Ordering::Relaxed);
        s
    }
    /// 木の側: 打ち切り値を書く (良くなったときだけ)
    pub(crate) fn post_limit(&self, v: f64) {
        let _ = self.limit.fetch_update(Ordering::Relaxed, Ordering::Relaxed, |b| (v < f64::from_bits(b)).then_some(v.to_bits()));
    }
    fn limit(&self) -> f64 {
        f64::from_bits(self.limit.load(Ordering::Relaxed))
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
}

/// 専用のスレッドの手綱 (落とすと止めて待つ)
pub(crate) struct Handle {
    pub sh: Arc<Shared>,
    th: Option<std::thread::JoinHandle<()>>,
}

/// 診断の行 (`LCGTHREAD: {...}`、標準エラー)。止めて待った後に 1 回出す (再スタートがあれば求解ごとに出る。最後の行が最後の求解)
fn report(sh: &Shared) {
    let s = |i| sh.stat(i);
    eprintln!(
        "LCGTHREAD: {{\"lcg_secs\": {:.3}, \"conflicts\": {}, \"restarts\": {}, \"rounds\": {}, \"learned\": {}, \"solutions\": {}, \"closed_at\": {}, \"unknown_leaves\": {}, \"leaf_lps\": {}, \"leaf_lp_secs\": {:.3}, \"tree_clauses\": {}, \"tree_sols\": {}, \"ticks\": {}}}",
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
        s(12)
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
            let lp = self.lp.get_or_insert_with(|| crate::simplex::mip_lp::TwoStageLp::new(&p.col_lo, &p.col_up, &p.cost, &p.rows, &p.row_lo, &p.row_up));
            for j in 0..p.n {
                let (lo, up) = if p.is_int[j] { (d.lo[j], d.lo[j]) } else { (p.col_lo[j], p.col_up[j]) };
                lp.set_col_bounds(j, lo, up);
            }
            let t = Instant::now();
            let st = lp.solve(&SolveLimits { deadline: self.deadline, ..Default::default() });
            self.sh.stats[8].fetch_add(1, Ordering::Relaxed);
            self.sh.stats[9].fetch_add(t.elapsed().as_micros() as u64, Ordering::Relaxed);
            if st == LpStatus::Optimal {
                let y = lp.col_values();
                for j in 0..p.n {
                    if !p.is_int[j] {
                        x[j] = y[j];
                    }
                }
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

/// 専用のスレッドを起こす。`eng` は始めの探索役 (根の定義域から作ったもの、または外から渡すもの)。`start` は求解の始め (閉じた時刻の診断用)
#[allow(clippy::too_many_arguments)]
pub(crate) fn spawn(
    p: Arc<MipProblem>,
    mut eng: Engine,
    mut logic: Option<LogicView>,
    max_len: usize,
    limit: f64,
    deadline: Option<Instant>,
    start: Instant,
) -> Handle {
    let sh = Arc::new(Shared::new(limit));
    let sh2 = sh.clone();
    let th = std::thread::Builder::new()
        .name("lcg".into())
        .spawn(move || {
            let p = &*p;
            let sh = &*sh2;
            let obj: Vec<(usize, f64)> = (0..p.n).filter(|&j| p.cost[j] != 0.0).map(|j| (j, p.cost[j])).collect();
            let mut h = H { p, sh, lp: None, best: f64::INFINITY, deadline, x0: Vec::new() };
            let mut seen = 0u64;
            // 1 区切りの手間の上限 (再スタートが来ない問題でも受け渡しが止まらないように。試しの値)
            let round_ticks = tunable!("ENOMOTO_T_MIP_LCGTHREAD_TICKS", 1e8, f64);
            while !sh.stop.load(Ordering::Relaxed) && deadline.is_none_or(|d| Instant::now() < d) {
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
                let (_, out) = eng.solve_under(
                    p,
                    logic.as_mut(),
                    &Params { budget_ticks: round_ticks, deadline, max_len, obj: &obj, phase: Vec::new(), stop: Some(&sh.stop), max_restarts: 1 },
                    &mut h,
                    &[],
                );
                let st = &sh.stats;
                st[0].fetch_add(t.elapsed().as_micros() as u64, Ordering::Relaxed);
                st[1].fetch_add(out.conflicts, Ordering::Relaxed);
                st[2].fetch_add(out.restarts, Ordering::Relaxed);
                st[3].fetch_add(1, Ordering::Relaxed);
                st[12].fetch_add((crate::ticks::total() - k0).max(0.0) as u64, Ordering::Relaxed);
                st[4].fetch_add((out.learned.len() + out.learned_img.len()) as u64, Ordering::Relaxed);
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
            }
        })
        .expect("LCG のスレッドを起こせない");
    Handle { sh, th: Some(th) }
}
