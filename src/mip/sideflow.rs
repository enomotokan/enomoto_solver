//! 試作 `ENOMOTO_MIP_HYBRID` の `e` (既定では使わない、analysis/hybrid_20261202 17 節): 副の流れ。前処理の始めから、元の問題で FJ + Local-MIP
//! (T1PRIMAL の補助のスレッドと同じ混ぜる形) を回し、前処理の終わりに元の問題の空間の解を開始解の経路 (`RESTART_SOL` と同じ扱い、
//! 前処理の後の問題で実行可能なら暫定解、だめなら TPRE の FJ で直す) に渡す。
//! - 2 スレッド以上: 別スレッドで前処理と同時に回し、前処理の終わりで止める。
//! - 1 スレッド: 前処理の止める合図の確かめ (`presolve_stop`) と LP の反復の合間 (`is_cancelled`) の呼び口 ([`crate::cancel::with_yield`]) で、
//!   主の流れ (前処理) と副の流れの 2 本の腕を Thompson 抽出 ([`super::hybrid::Thompson`]) で時分けする (決定的)。
//!
//! Gm3w の LCG 段 3 の「副の流れ」(analysis/lcg_20261202/README.md 5 節) の先取り。
//! 共通の軽い前処理の切れ目はまだないので、副の流れは元の問題のまま始める。
//! - `g` もあれば LCG の探索役 ([`super::lcg::Engine`]、元の問題の定義域から) も副の流れに入れる。2 スレッド以上は FJ + Local-MIP と別の
//!   スレッドで前処理の終わりまで、1 スレッドは同じ Thompson 抽出の 3 本目の腕 ([`ARM_LCG`])。LP を持たないので、連続列のある葉は
//!   確かめられない (その問題では閉じず、解も整数列だけで決まる葉からしか出ない)。閉じたら (打ち切りより良い解がない) 記録だけする

use super::domain::Domain;
use super::hybrid::{Thompson, ARM_LCG, ARM_LS};
use super::lcg::{Engine, Host, Leaf};
use super::logic::LogicView;
use super::problem::MipProblem;
use super::solver::MipParams;
use super::t1primal::{spawn_mix, Msg, Reply};
use std::cell::RefCell;
use std::rc::Rc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{mpsc, Arc};
use std::time::Instant;

/// 副の流れの LCG の探索役の求解側 (元の問題 `p`。LP なし)
struct SideHost<'p> {
    p: &'p MipProblem,
    /// 見つけた一番良い解の目的値 (`p.objective`、定数項込み)
    best: f64,
    sols: Vec<Vec<f64>>,
}

impl Host for SideHost<'_> {
    fn limit(&self) -> f64 {
        if self.best.is_finite() {
            super::solver::prune_limit_of(Some(self.best), f64::INFINITY, self.p.objective_step(), None, self.p.offset, 0.0, 0.0, f64::INFINITY) - self.p.offset
        } else {
            f64::INFINITY
        }
    }
    fn on_solution(&mut self, x: &[f64]) {
        if self.p.is_feasible(x, 1e-6) {
            self.best = self.best.min(self.p.objective(x));
            self.sols.push(x.to_vec());
        }
    }
    fn leaf(&mut self, _: &Domain) -> Leaf {
        Leaf::Unknown
    }
}

/// 副の流れの LCG の探索役 (定義域・論理の制約の見方・目的の列・学ぶ節の長さの上限を持つ)
struct SideLcg {
    eng: Engine,
    logic: LogicView,
    obj: Vec<(usize, f64)>,
    max_len: usize,
    best: f64,
    sols: Vec<Vec<f64>>,
    closed: bool,
    calls: u32,
    secs: f64,
    /// 期限を見る間隔の最大の秒
    max_step: f64,
}

impl SideLcg {
    fn new(p: &MipProblem) -> Option<SideLcg> {
        let mut d = Domain::new(p);
        if !d.propagate(p) {
            return None;
        }
        let logic = LogicView::build(p, &d.lo, &d.up);
        let phase: Vec<f64> = (0..p.n).map(|j| if d.lo[j].is_finite() { d.lo[j] } else if d.up[j].is_finite() { d.up[j] } else { 0.0 }).collect();
        let eng = Engine::new(p, &d, phase, true);
        let obj: Vec<(usize, f64)> = (0..p.n).filter(|&j| p.cost[j] != 0.0).map(|j| (j, p.cost[j])).collect();
        Some(SideLcg { eng, logic, obj, max_len: super::solver::conflict_max_len_of(p.nint), best: f64::INFINITY, sols: Vec::new(), closed: false, calls: 0, secs: 0.0, max_step: 0.0 })
    }

    /// `secs` 秒 (か `stop` の合図) まで続きから回す。戻り値は (使った秒, 当たり = 解が良くなったか閉じたか)
    fn run(&mut self, p: &MipProblem, secs: f64, stop: Option<&AtomicBool>, max_restarts: u64) -> (f64, bool) {
        let t0 = Instant::now();
        let deadline = Some(t0 + std::time::Duration::from_secs_f64(secs.clamp(0.0, 1e9)));
        let mut h = SideHost { p, best: self.best, sols: Vec::new() };
        let prm = super::lcg::Params { budget_ticks: f64::INFINITY, deadline, max_len: self.max_len, obj: &self.obj, phase: Vec::new(), stop, max_restarts };
        let out = self.eng.run(p, Some(&mut self.logic), &prm, &mut h);
        let hit = h.best < self.best || out.end == super::lcg::End::Closed;
        self.best = h.best;
        self.sols.extend(h.sols);
        self.closed |= out.end == super::lcg::End::Closed;
        self.calls += 1;
        self.max_step = self.max_step.max(out.max_step);
        let used = t0.elapsed().as_secs_f64();
        self.secs += used;
        (used, hit)
    }
}

struct St {
    tx: mpsc::Sender<Msg>,
    rx: mpsc::Receiver<Reply>,
    ts: Thompson,
    sols: Vec<Vec<f64>>,
    slices: u32,
    secs: f64,
    /// 窓の始めの前処理の記録の番号 ([`super::premarg::count`])
    rec0: usize,
    /// 窓の始めの、前処理の中で見つかった解 (VB01 など) の一番良い値
    pre_z0: f64,
    /// 副の流れのそれまでの最良の値 (副の流れの腕の当たりの比べ先)
    side_best: f64,
    /// 1 スレッドの LCG の探索役 (`g`)
    lcg: Option<SideLcg>,
}

pub(super) struct SideFlow {
    st: Rc<RefCell<St>>,
    stop: Arc<AtomicBool>,
    handle: Option<std::thread::JoinHandle<()>>,
    /// 2 スレッド以上の LCG の探索役のスレッド (`g`)
    lcg_handle: Option<std::thread::JoinHandle<Option<SideLcg>>>,
    /// 元の問題 (1 スレッドの LCG の探索役が使う)
    q: Arc<MipProblem>,
    t0: Instant,
    mt: bool,
    time_limit: f64,
    verbose: bool,
}

impl SideFlow {
    /// 副の流れを始める (外側の最初の求解の前処理の前で呼ぶ)
    pub(super) fn start(p: &MipProblem, params: &MipParams) -> Option<SideFlow> {
        if p.n == 0 {
            return None;
        }
        let q = Arc::new(p.clone());
        let seed = params.seed ^ 0x51DE_F10A_5EED_0001;
        let (tx, rx, stop, handle) = spawn_mix(q.clone(), p.col_lo.clone(), p.col_up.clone(), seed);
        let mt = super::solver::mip_threads() > 1;
        let t0 = Instant::now();
        if mt {
            // 同時に回す: 止める合図 (前処理の終わり) か時間の上限まで
            let secs = if params.time_limit.is_finite() { params.time_limit } else { 1e9 };
            let _ = tx.send(Msg::Slice(secs, None, false));
        }
        let use_lcg = super::hybrid::has('g') && p.nint > 0;
        let mut lcg = None;
        let mut lcg_handle = None;
        if use_lcg {
            if mt {
                let (q, stop2, tl) = (q.clone(), stop.clone(), params.time_limit);
                lcg_handle = Some(std::thread::spawn(move || {
                    let mut l = SideLcg::new(&q)?;
                    l.run(&q, if tl.is_finite() { tl } else { 1e9 }, Some(&stop2), u64::MAX);
                    Some(l)
                }));
            } else {
                lcg = SideLcg::new(p);
            }
        }
        let st = St { tx, rx, ts: Thompson::new(seed, None, f64::NEG_INFINITY), sols: Vec::new(), slices: 0, secs: 0.0, rec0: super::premarg::count(), pre_z0: f64::INFINITY, side_best: f64::INFINITY, lcg };
        Some(SideFlow { st: Rc::new(RefCell::new(st)), stop, handle: Some(handle), lcg_handle, q, t0, mt, time_limit: params.time_limit, verbose: params.verbose })
    }

    /// 1 スレッドで時分けするか
    pub(super) fn time_shared(&self) -> bool {
        !self.mt
    }

    /// 1 スレッドの呼び口: 主の流れの窓が直前の副の流れの 1 回以上になったら Thompson 抽出で選び、副の流れなら窓と同じ長さだけ回す
    /// (最初の 1 回は FJ の 1 回か Local-MIP の 1 切れ)
    pub(super) fn hook(&self) -> Box<dyn FnMut()> {
        let st = self.st.clone();
        let q = self.q.clone();
        let p = q.clone();
        let (t0, tl) = (self.t0, self.time_limit);
        // 主の流れの窓は主のスレッドの手間 ([`crate::ticks::total`] × 1e-9 秒) で数える (決定的。前処理の期限は壁時計のまま)
        let tk0 = crate::ticks::total();
        let clock = move || (crate::ticks::total() - tk0) * 1e-9;
        Box::new(move || {
            let now = clock();
            let wall = t0.elapsed().as_secs_f64();
            let left = if tl.is_finite() { (tl - wall).max(0.0) } else { f64::INFINITY };
            let mut s = st.borrow_mut();
            // 主の流れ (前処理) の窓: 窓の間に終わった前処理の段の効率 (外した非零 ÷ 手間、[`super::premarg`]) が、前処理の限界の効率
            // (それまでの成果を出した段の効率の最小) 以上なら当たり。窓の間に終わった段がなければ、まだ選ばない (前処理を続ける)。
            // 新しい定数は置かない
            if now - s.ts.last_pick < s.ts.len {
                return;
            }
            let (tk, gain, k) = super::premarg::since(s.rec0);
            if k == 0 {
                return;
            }
            // 窓の間に、前処理の中で解が出た・良くなった (VB01 など、[`super::VBCLQ_E_SOL`]・[`super::FEAS_FJ_SOL`]) も当たり
            // (VB01 の値は VB01 が前処理の途中の問題で測ったもの [`super::VBCLQ_E_Z`]。点を元の問題の目的で測り直すと合わない)
            let pre_z = [super::VBCLQ_E_SOL.with(|v| v.borrow().as_ref().is_some_and(|x| x.len() == p.n)).then(|| super::VBCLQ_E_Z.with(|c| c.get())), super::FEAS_FJ_SOL.with(|v| v.borrow().as_ref().filter(|x| x.len() == p.n).map(|x| p.objective(x)))]
                .into_iter()
                .flatten()
                .fold(f64::INFINITY, f64::min);
            let hit = (tk > 0.0 && gain > 0.0 && super::premarg::marginal().is_none_or(|m| gain / tk >= m)) || pre_z < s.pre_z0;
            s.pre_z0 = s.pre_z0.min(pre_z);
            // 腕: 局所探索と (`g` で閉じていなければ) LCG の探索役
            let avail: &[usize] = if s.lcg.as_ref().is_some_and(|l| !l.closed) { &[ARM_LS, ARM_LCG] } else { &[ARM_LS] };
            let Some((arm, w)) = s.ts.decide_hit(now, hit, None, f64::NEG_INFINITY, avail) else {
                s.rec0 = super::premarg::count();
                return;
            };
            s.rec0 = super::premarg::count();
            // 副の流れの最初の 1 回は FJ の 1 回か Local-MIP の 1 切れ (腕の自然な単位)。LCG の探索役は最初の 1 回だけ次の再スタートまで (下)
            let first = arm == ARM_LS && s.ts.arms[ARM_LS].n == 0.0;
            let secs = if first { 0.5 * left } else { w.min(0.5 * left) };
            if secs <= 0.0 || secs.is_nan() {
                return;
            }
            // 役の 1 回の後、次の窓の長さは今の窓の長さ `w` (主の流れの手間で決まる、決定的)。役が実際に使った壁時計の秒は数えない
            if arm == ARM_LCG {
                // 最初の 1 回は探索の自然な単位 (Luby の 1 区切り = 次の再スタートまで)、2 回目からは窓の秒 (木の側と同じ)
                let mr = if s.ts.arms[ARM_LCG].n == 0.0 { 1 } else { u64::MAX };
                let (_used, hit) = s.lcg.as_mut().unwrap().run(&q, secs, None, mr);
                s.ts.after(ARM_LCG, w, hit, clock(), None, f64::NEG_INFINITY);
                return;
            }
            if s.tx.send(Msg::Slice(secs, None, first)).is_err() {
                return;
            }
            let Ok(r) = s.rx.recv() else { return };
            // 副の流れの当たり: 前処理の中の解 (VB01 など) と、副の流れのそれまでの最良より良い解が出た
            let z = r.sols.iter().filter(|x| x.len() == q.n).map(|x| q.objective(x)).fold(f64::INFINITY, f64::min);
            let hit = z < s.side_best.min(s.pre_z0);
            s.side_best = s.side_best.min(z);
            s.sols.extend(r.sols);
            s.slices += 1;
            s.secs += r.used;
            s.ts.after(ARM_LS, w, hit, clock(), None, f64::NEG_INFINITY);
        })
    }

    /// 副の流れを止め、見つけた解のうち元の問題 `p` で実行可能な一番良いもの (元の空間) を返す
    pub(super) fn finish(mut self, p: &MipProblem) -> Option<Vec<f64>> {
        self.stop.store(true, Ordering::Relaxed);
        let mut s = Rc::try_unwrap(std::mem::replace(&mut self.st, Rc::new(RefCell::new(St {
            tx: mpsc::channel().0,
            rx: mpsc::channel().1,
            ts: Thompson::new(0, None, f64::NEG_INFINITY),
            sols: Vec::new(),
            slices: 0,
            secs: 0.0,
            rec0: 0,
            pre_z0: f64::INFINITY,
            side_best: f64::INFINITY,
            lcg: None,
        }))))
        .ok()
        .expect("side flow still shared")
        .into_inner();
        if self.mt {
            if let Ok(r) = s.rx.recv() {
                s.slices += 1;
                s.secs += r.used;
                s.sols.extend(r.sols);
            }
        }
        let _ = s.tx.send(Msg::Quit);
        if let Some(h) = self.handle.take() {
            let _ = h.join();
        }
        let lcg = match self.lcg_handle.take() {
            Some(h) => h.join().ok().flatten(),
            None => s.lcg.take(),
        };
        if let Some(l) = &lcg {
            if self.verbose {
                eprintln!(
                    "MIP: HYBRID e (side flow): LCG {} calls {:.2}s, {} solutions, best {:?}, closed {}, longest step {:.3}s",
                    l.calls,
                    l.secs,
                    l.sols.len(),
                    l.best.is_finite().then(|| p.sense_sign * l.best),
                    l.closed,
                    l.max_step
                );
            }
        }
        if let Some(l) = lcg {
            s.sols.extend(l.sols);
        }
        let n = s.sols.len();
        let best = s.sols.into_iter().filter(|x| x.len() == p.n && p.is_feasible(x, 1e-6)).min_by(|a, b| p.objective(a).total_cmp(&p.objective(b)));
        if self.verbose {
            eprintln!(
                "MIP: HYBRID e (side flow): {} for {:.2}s in {} slices, {n} solutions, best {:?}, main windows {}/{} ({:.2}s)",
                if self.mt { "in parallel" } else { "time-shared" },
                s.secs,
                s.slices,
                best.as_ref().map(|x| p.sense_sign * p.objective(x)),
                s.ts.arms[0].hits,
                s.ts.arms[0].n,
                self.t0.elapsed().as_secs_f64()
            );
        }
        best
    }
}
