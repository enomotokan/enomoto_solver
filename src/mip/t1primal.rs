//! 試作 `ENOMOTO_MIP_T1PRIMAL` (既定では使わない、analysis/t1primal_20261126、gap240 の型 1): 1 スレッドの解探しの手間の配分。
//!
//! 4 スレッドでは FJ のスレッドが根の間ずっと FJ + Local-MIP の組 ([`super::heuristics::fj_lmip_mix`]) を回し、30n20b8・CMS750_4 の
//! 最初の解・最適解はそこから出る (30n20b8 は 4.2 秒で 302)。1 スレッドではこの組が回らず、最初の解は木から 400 秒台に出る。
//! 取り下げた T1MIX (根で 1 回だけ回す) は、易しい問題にも根までの時間ぶんを足して P の 1 スレッドで +6.5% だった
//! (analysis/t1gap_20261121 6 節)。
//!
//! ここでは、4 スレッドの FJ のスレッド (CPU の取り分 [`role_frac`]) を 1 スレッドで時分けして真似る:
//! - 補助のスレッドを 1 本作り、FJ と Local-MIP の状態をその中に持つ (止めた所から続ける)。主はそのスレッドに「s 秒回せ」と
//!   頼んで待つので、同時に動く CPU は常に 1 本。
//! - 取り分 s = [`role_frac`] × σ(logit h + logit f + logit g)。入力は 3 つの割合 (どれも 0〜1) で、新しい閾値は置かない:
//!   - h: 当たった率 (改善した回 + 1) / (回した回 + 2)。外れが続くと下がる。
//!   - f: 経過時間のうち、最後に暫定解が良くなってから (なければ始めから) の割合。改善が止まっているほど上がる。
//!   - g: 暫定解と下界の相対ギャップ (暫定解がなければ 1)。ギャップが小さい (証明だけの) 問題では下がる。
//!   - f と g は h と同じ回数 n (回した回) で (x·n + 1)/(n + 2) にならす。初めの版は g = 1 (markshare_4_0: 暫定解が最適で下界 0)
//!     や f = 1 (暫定解なし) で logit が +∞ になり、外れが続いても取り分が上限に張り付いた (P 1 スレッド +0.6%、README 3 節)。
//!     ならすと、外れが続けば logit h の下がりが f・g の上がりと打ち消し合い、取り分が下がる。
//! - 3 版目: 要る側 (f・g) は平均して h と重みをそろえ (σ(logit h + (logit f + logit g)/2))、取り分に (n + 1)/(n + 2) を掛けて
//!   事前を 0 寄りにする (n = 0 で取り分 0.0625、回すほど外れる)。短い問題で事前の 0.125 がそのまま効く損を減らす。
//! - 5 版目: 取り分 s = [`role_frac`] × h × (f + g)/2 (当たる見込み × 要る度合い)。3・4 版目の σ(logit h + (logit f + logit g)/2) は、
//!   外れが続いても要る側 (暫定解が最適で g = 1 の markshare_4_0、暫定解なしの f = g = 1) の logit が同じ log(n + 1) で上がって
//!   打ち消し合い、取り分が 0.125 へ上がっていった (README 9 節)。積なら外れが続くと h とともに 1/(n + 2) で下がる。
//!   再スタートの後の solver には回した回数・当たった回数を引き継ぎ ([`CARRY`])、前処理で開始解が落ちても打ち切り値を暫定解の
//!   目的値として f・g を測る (mzzv42z は再スタートの後に「暫定解なし」と見て当たりなしで 10 回回していた)。
//! - 主は、経過時間 × s から使った秒を引いた「貯え」が [`slice_min`] 秒 (Local-MIP の 1 切れ) 以上たまったときだけ、
//!   根の終わりと木のノード (潜りの外) でその貯えの分だけ回す。易しい問題では貯えがたまる前に終わる。
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::mpsc;
use std::sync::Arc;
use std::time::{Duration, Instant};

use super::adapt::laplace;
use super::lp_api::MipLp;
use super::problem::MipProblem;
use super::solver::Solver;

/// `ENOMOTO_MIP_T1PRIMAL` が付いているか (`0` は使わない)。
pub(super) fn enabled() -> bool {
    env_str!("ENOMOTO_MIP_T1PRIMAL").is_some_and(|v| v != "0")
}

/// 取り分の上限: 4 スレッドのヒューリスティクス役の割合 (`ENOMOTO_T_MIP_HEUR_ROLE_FRAC`、既定 0.25) と同じ数。
fn role_frac() -> f64 {
    tunable!("ENOMOTO_T_MIP_HEUR_ROLE_FRAC", 0.25, f64)
}

/// 1 回に回す最短の秒: Local-MIP の 1 切れ (`ENOMOTO_T_MIP_FJ_MIX_SLICE`、既定 0.2 秒、[`super::heuristics::fj_lmip_mix`] と同じ)。
fn slice_min() -> f64 {
    tunable!("ENOMOTO_T_MIP_FJ_MIX_SLICE", 0.2, f64).max(0.01)
}

thread_local! {
    /// 再スタートの前の solver の (回した回数, 当たった回数)。再スタートの後の [`Solver::t1primal_start`] が取り出す (5 版目)。
    static CARRY: std::cell::Cell<Option<(u32, u32)>> = const { std::cell::Cell::new(None) };
}

pub(super) enum Msg {
    /// この秒数だけ回して、良くなった解を返す。2 つ目は、前回から変わった木の暫定解 (試作 `ENOMOTO_MIP_HYBRID` の `l` だけ)。
    /// Local-MIP はそこから探し直し、それより良い解だけを返す
    /// 3 つ目が真なら、FJ の 1 回か Local-MIP の 1 切れを回したところで返す (試作 `HYBRID` の `p` の最初の 1 回、腕の自然な単位)
    Slice(f64, Option<Vec<f64>>, bool),
    Quit,
}

pub(super) struct Reply {
    pub(super) sols: Vec<Vec<f64>>,
    pub(super) used: f64,
    fj_runs: u64,
    lm_slices: u64,
}

/// 補助のスレッドの中の FJ + Local-MIP の状態 (止めた所から続ける)。中身は [`super::heuristics::fj_lmip_mix`] の繰り返しと同じ。
struct Mix<'p> {
    p: &'p MipProblem,
    lo: Vec<f64>,
    up: Vec<f64>,
    seed: u64,
    lm: Option<super::localmip::LocalMip<'p>>,
    t_fj: f64,
    t_lm: f64,
    leader: u8,
    best: Option<f64>,
    k: u64,
    /// 直前の FJ の 1 回が使った秒 (`MIXSLICE`)
    last_fj: Option<f64>,
}

impl<'p> Mix<'p> {
    /// 木の暫定解を受け取る (`HYBRID` の `l`): Local-MIP の出発点にし、これより良い解だけを返すようにする
    fn take_incumbent(&mut self, x: &[f64]) {
        let z = self.p.objective(x);
        if self.best.is_some_and(|bz| !super::solver::better_obj(z, bz, bz)) {
            return;
        }
        self.best = Some(z);
        if let Some(l) = self.lm.as_mut() {
            l.inject(x);
        }
    }

    fn run(&mut self, secs: f64, stop: &AtomicBool, one: bool) -> Reply {
        // `MIXSLICE`: Local-MIP の 1 切れを直前の FJ の 1 回が使った秒にする (前の切れ端の FJ の秒を引き継ぐ)
        let slice = if super::heuristics::mixslice_on() { self.last_fj.unwrap_or_else(slice_min) } else { slice_min() };
        let lead = tunable!("ENOMOTO_T_MIP_FJ_MIX_LEAD", 0.75, f64).clamp(0.0, 1.0);
        // 時計: 壁時計。補助のスレッドの時計が手間 ([`crate::ticks::vclock`]、試作 `HYBRID` の `k`) なら、このスレッドの手間 (× 1e-9 秒)
        let (t0, tk0, vc) = (Instant::now(), crate::ticks::total(), crate::ticks::vclock());
        let now = || if vc { (crate::ticks::total() - tk0) * 1e-9 } else { t0.elapsed().as_secs_f64() };
        let mut sols = Vec::new();
        let (mut fj_runs, mut lm_slices) = (0u64, 0u64);
        super::fj::SKIP_REPAIR_ON_STOP.with(|c| c.set(true));
        while now() < secs && !stop.load(Ordering::Relaxed) {
            let lm_share = match self.leader {
                0 => 0.5,
                2 => lead,
                _ => 1.0 - lead,
            };
            let use_lm = self.lm.as_ref().is_some_and(|l| !l.done) && self.t_lm < lm_share * (self.t_fj + self.t_lm) - 1e-9;
            let t = now();
            let left = (secs - t).max(0.0);
            let got = if use_lm {
                let l = self.lm.as_mut().unwrap();
                let before = l.best_obj();
                if vc {
                    l.run_secs(slice.min(left), Some(stop), &|_| {});
                } else {
                    l.run(Instant::now() + Duration::from_secs_f64(slice.min(left)), Some(stop), &|_| {});
                }
                self.t_lm += now() - t;
                lm_slices += 1;
                if l.best_obj() < before { l.res.best.clone() } else { None }
            } else {
                // 試作 `ENOMOTO_MIP_LSBOOST` の `x` (NuPBO の「時間いっぱい回す」の取り入れ、analysis/pbls_20261202 の 7 節の 3): 0-1 だけの問題では、
                // FJ2 を全体の手間の上限で止めず、改善が続く限りこの腕の秒 (Thompson の取り分) まで回す。決め打ちの長さは置かない
                let nocap = super::lsboost('x') && (0..self.p.n).all(|j| self.p.is_int[j] && self.lo[j] >= 0.0 && self.up[j] <= 1.0);
                super::fj::NO_TOTAL_CAP.with(|c| c.set(nocap));
                let r = super::fj::fj2_search(self.p, &self.lo, &self.up, left, self.seed.wrapping_add(self.k.wrapping_mul(0x9E37_79B9_7F4A_7C15)), Some(stop));
                super::fj::NO_TOTAL_CAP.with(|c| c.set(false));
                self.k += 1;
                self.t_fj += now() - t;
                self.last_fj = Some(now() - t);
                fj_runs += 1;
                r
            };
            if let Some(x) = got {
                let z = self.p.objective(&x);
                if self.best.is_none_or(|bz| super::solver::better_obj(z, bz, bz)) {
                    self.leader = if use_lm { 2 } else { 1 };
                    if !use_lm {
                        if let Some(l) = self.lm.as_mut() {
                            l.inject(&x);
                        }
                    }
                    self.best = Some(z);
                    sols.push(x);
                }
            }
            if self.lm.as_ref().is_none_or(|l| l.done) && secs - now() < 1e-3 {
                break;
            }
            if one {
                break;
            }
        }
        super::fj::SKIP_REPAIR_ON_STOP.with(|c| c.set(false));
        Reply { sols, used: now(), fj_runs, lm_slices }
    }
}

/// 主の側の状態 ([`Solver`] の `t1p`)。落とすと補助のスレッドを止めて待つ。
pub(super) struct T1Primal {
    tx: mpsc::Sender<Msg>,
    rx: mpsc::Receiver<Reply>,
    stop: Arc<AtomicBool>,
    handle: Option<std::thread::JoinHandle<()>>,
    /// 回した秒の和
    spent: f64,
    slices: u32,
    hits: u32,
    /// 最後に見た暫定解の値と、それが良くなった時刻 (求解の始めからの秒)
    last_z: Option<f64>,
    last_imp: f64,
    fj_runs: u64,
    lm_slices: u64,
    /// 試作 `ENOMOTO_MIP_HYBRID` の `l`: 整数の部分の割合 p0 ([`super::hybrid::p0`]、h の事前)。`None` なら T1PRIMAL の h
    p0: Option<f64>,
    /// `HYBRID` の `l`: 最後に補助のスレッドへ渡した木の暫定解の値
    sent_z: Option<f64>,
    /// 直前の切れ端が実際に使った秒 (`MIXSLICE`: 次の切れ端は貯えがこれ以上たまってから回す)
    last_used: f64,
}

/// T1PRIMAL か、試作 `ENOMOTO_MIP_HYBRID` の `l` か
pub(super) fn any_on() -> bool {
    enabled() || super::hybrid::has('l')
}

impl Drop for T1Primal {
    fn drop(&mut self) {
        self.stop.store(true, Ordering::Relaxed);
        let _ = self.tx.send(Msg::Quit);
        if let Some(h) = self.handle.take() {
            let _ = h.join();
        }
    }
}

/// 補助のスレッドを立てる (FJ + Local-MIP の混ぜる形 [`Mix`] を `Msg::Slice` ごとに回す)。T1PRIMAL と、試作 `HYBRID` の `e` の副の流れ
/// ([`super::sideflow`]) が使う。返り値は (送り口, 受け口, 止める合図, スレッド)
pub(super) fn spawn_mix(q: Arc<MipProblem>, lo: Vec<f64>, up: Vec<f64>, seed: u64) -> (mpsc::Sender<Msg>, mpsc::Receiver<Reply>, Arc<AtomicBool>, std::thread::JoinHandle<()>) {
    let (tx, rx_in) = mpsc::channel::<Msg>();
    let (tx_out, rx) = mpsc::channel::<Reply>();
    let stop = Arc::new(AtomicBool::new(false));
    let st = stop.clone();
    let handle = std::thread::Builder::new()
        .name("t1primal".into())
        .stack_size(64 << 20)
        .spawn(crate::mip::domain::own(move || {
            // 試作 `ENOMOTO_MIP_HYBRID` の `k`: このスレッドの時計を手間にする (FJ・Local-MIP の止まる点と、切れ端の長さを手間で数える。
            // 1 スレッドの副の流れは主が返事を待つ間だけ回るので、止まる点が決まれば全体が決定的になる)
            if super::hybrid::has('k') {
                crate::ticks::set_vclock(true);
            }
            let p: &MipProblem = &q;
            let lm = super::localmip::LocalMip::new(p, &lo, &up, seed ^ 0x6A09_E667_F3BC_C909, true);
            let mut mix = Mix { p, lo: lo.clone(), up: up.clone(), seed, lm, t_fj: 0.0, t_lm: 0.0, leader: 0, best: None, k: 0, last_fj: None };
            while let Ok(Msg::Slice(secs, inc, one)) = rx_in.recv() {
                if let Some(x) = inc {
                    mix.take_incumbent(&x);
                }
                let r = mix.run(secs, &st, one);
                if tx_out.send(r).is_err() {
                    break;
                }
            }
        }))
        .expect("failed to spawn the T1PRIMAL thread");
    (tx, rx, stop, handle)
}

impl<'a, L: MipLp> Solver<'a, L> {
    /// 補助のスレッドを立てる (根のカットのループの後、1 スレッド・外側の求解・最初の走りだけ)。
    pub(super) fn t1primal_start(&mut self) {
        if self.t1p.is_some() {
            return;
        }
        let (q, lo, up) = match &self.orig {
            Some(o) => ((**o).clone(), o.col_lo.clone(), o.col_up.clone()),
            None => (self.p.clone(), self.dom.lo.clone(), self.dom.up.clone()),
        };
        let q = Arc::new(q);
        let seed = self.rng ^ 0x9E37_79B9_7F4A_7C15;
        let (tx, rx, stop, handle) = spawn_mix(q, lo, up, seed);
        let now = self.start.elapsed().as_secs_f64();
        // 再スタートの後は前の回数を引き継ぐ (外側の最初の求解では前の求解の残りを捨てる)
        let (slices, hits) = if self.params.restarts > 0 { CARRY.with(|c| c.take()).unwrap_or((0, 0)) } else { CARRY.with(|c| c.set(None)); (0, 0) };
        let has_ref = self.t1primal_ref_z().is_some();
        let p0 = (super::hybrid::has('l') || super::hybrid::has('r')).then(|| super::hybrid::p0(self.p));
        self.t1p = Some(Box::new(T1Primal {
            tx,
            rx,
            stop,
            handle: Some(handle),
            spent: 0.0,
            slices,
            hits,
            last_z: self.incumbent.as_ref().map(|(z, _)| *z),
            last_imp: if has_ref { now } else { 0.0 },
            fj_runs: 0,
            lm_slices: 0,
            p0,
            sent_z: None,
            last_used: 0.0,
        }));
    }

    /// 試作 `ENOMOTO_MIP_HYBRID` の `p` (README 16 節): 1 スレッドの根の LP (`f`) の反復の合間 ([`crate::cancel::with_yield`]) に、局所探索の腕を
    /// Thompson 抽出 ([`super::hybrid::Thompson`]、根の LP を木の腕とみなす) で時分けで回す。最初の 1 回は FJ の 1 回か Local-MIP の 1 切れ
    /// (腕の自然な単位)、その後は窓と同じ長さ。出た解は LP の後で暫定解に試す。Thompson の状態はそのまま木の `t` に引き継ぐ
    pub(super) fn with_root_lp_ls<R>(&mut self, f: impl FnOnce(&mut Self) -> R) -> R {
        use super::hybrid::{Thompson, ARM_LS};
        use std::cell::RefCell;
        use std::rc::Rc;
        self.t1primal_start();
        let Some(t) = self.t1p.take() else { return f(self) };
        let t = Rc::new(RefCell::new(t));
        let sols: Rc<RefCell<Vec<Vec<f64>>>> = Rc::default();
        let ts = Rc::new(RefCell::new(self.hy_ts.take().unwrap_or_else(|| Thompson::new(self.rng, None, f64::NEG_INFINITY))));
        let (t2, sols2, ts2) = (t.clone(), sols.clone(), ts.clone());
        let (start, deadline) = (self.start, self.deadline);
        let hook = Box::new(move || {
            let now = start.elapsed().as_secs_f64();
            let left = deadline.map_or(f64::INFINITY, |d| d.saturating_duration_since(Instant::now()).as_secs_f64());
            let mut ts = ts2.borrow_mut();
            let first = ts.arms[ARM_LS].n == 0.0;
            let secs = if first {
                0.5 * left
            } else {
                match ts.decide(now, None, f64::NEG_INFINITY, &[ARM_LS]) {
                    Some((_, w)) => w.min(0.5 * left),
                    None => return,
                }
            };
            if secs <= 0.0 {
                return;
            }
            let mut t = t2.borrow_mut();
            if t.tx.send(Msg::Slice(secs, None, first)).is_err() {
                return;
            }
            let Ok(r) = t.rx.recv() else { return };
            t.spent += r.used;
            t.last_used = r.used;
            t.slices += 1;
            t.fj_runs += r.fj_runs;
            t.lm_slices += r.lm_slices;
            let hit = !r.sols.is_empty();
            sols2.borrow_mut().extend(r.sols);
            ts.after(ARM_LS, r.used, hit, start.elapsed().as_secs_f64(), None, f64::NEG_INFINITY);
        });
        let r = crate::cancel::with_yield(hook, || f(self));
        self.t1p = Some(Rc::try_unwrap(t).ok().expect("T1PRIMAL handle still shared").into_inner());
        let ts = Rc::try_unwrap(ts).ok().expect("Thompson state still shared").into_inner();
        let sols = Rc::try_unwrap(sols).ok().expect("solutions still shared").into_inner();
        let n = sols.len();
        let z0 = self.incumbent.as_ref().map(|(z, _)| *z);
        let mut acc = false;
        for x in sols.into_iter().rev() {
            self.heur_label = "T1PRIMAL";
            let ok = self.try_incumbent(x);
            self.heur_label = "";
            if ok {
                acc = true;
                break;
            }
        }
        if self.params.verbose {
            let a = &ts.arms;
            eprintln!(
                "MIP: HYBRID p (root LP): LS {}/{} hits, {:.2}s; root LP windows {}/{} ({:.2}s); {n} solutions, accepted {acc}, incumbent {z0:?} -> {:?} ({:.2}s)",
                a[ARM_LS].hits, a[ARM_LS].n, ts.secs[ARM_LS], a[0].hits, a[0].n, ts.secs[0], self.incumbent.as_ref().map(|(z, _)| *z), self.start.elapsed().as_secs_f64()
            );
        }
        // 木の `t` に引き継ぐ (窓は今から数える)
        let mut ts = ts;
        ts.last_pick = self.start.elapsed().as_secs_f64();
        ts.z0 = self.incumbent.as_ref().map(|(z, _)| *z);
        self.hy_ts = Some(ts);
        r
    }

    /// 再スタートのとき、回した回数・当たった回数を次の solver に渡す (5 版目)。
    pub(super) fn t1primal_carry(&self) {
        if let Some(t) = self.t1p.as_ref() {
            CARRY.with(|c| c.set(Some((t.slices, t.hits))));
        }
    }

    /// f・g を測る暫定解の目的値: 暫定解、なければ打ち切り値 (再スタートの前処理で開始解が落ちた後も、前の暫定解は打ち切り値に残る)。
    fn t1primal_ref_z(&self) -> Option<f64> {
        self.incumbent.as_ref().map(|(z, _)| *z).or(Some(self.params.cutoff).filter(|c| c.is_finite()))
    }

    /// 取り分 s (上の説明) と、その入力 (h, f, g)。
    fn t1primal_share(&self, now: f64) -> (f64, f64, f64, f64) {
        let Some(t) = self.t1p.as_ref() else { return (0.0, 0.0, 0.0, 0.0) };
        // h・f・g は同じ回数 n (切れ端の数) でラプラスの式 (x·n+1)/(n+2) にならす (共通の関数 super::adapt)。
        let n = t.slices as f64;
        // `HYBRID` の `l`: 事前の平均を p0 にする (p0 = 1/2 なら同じ式)
        let h = super::hybrid::hit_rate(t.hits as f64, n, t.p0.unwrap_or(0.5));
        let f = laplace(if now > 0.0 { (now - t.last_imp) / now } else { 1.0 }, n);
        let g = laplace(self.t1primal_ref_z().map_or(1.0, |z| self.gap_frac_at(z)), n);
        // 当たる見込み (h) × 要る度合い (f・g の平均)。n = 0 で 0.25 × 1/2 × 1/2 = 0.0625 (3・4 版目の初めと同じ)。
        // logit の和では外れの証拠と要る側の証拠が同じ速さで強まって打ち消し合い、取り分が下がらなかった (5 版目、README 9 節)。
        let s = role_frac() * h * 0.5 * (f + g);
        (s, h, f, g)
    }

    /// 貯えがたまっていれば補助のスレッドを回し、出た解を暫定解に試す。根の終わり (`at_root`) と木のノードで呼ぶ。
    pub(super) fn t1primal_tick(&mut self, at_root: bool) {
        let now = self.start.elapsed().as_secs_f64();
        let z = self.incumbent.as_ref().map(|(z, _)| *z);
        {
            let Some(t) = self.t1p.as_mut() else { return };
            if z != t.last_z {
                t.last_z = z;
                t.last_imp = now;
            }
        }
        let (s, h, f, g) = self.t1primal_share(now);
        let t = self.t1p.as_ref().unwrap();
        // 貯えは求解の始めから数える。始めた時刻から数えると、根の終わりに貯えがなく、木では新しい潜りの頭でしか
        // 呼ばれないので、長く潜る 30n20b8 の最初の切れ端が 57 秒まで遅れた (3 版目の試し、README 8 節)。
        let bank = s * now - t.spent;
        // `MIXSLICE`: 最短の秒をやめ、直前の切れ端が使った秒だけ貯えがたまってから回す ([`super::hybrid::Bank::due`] と同じ形)
        let min = if super::heuristics::mixslice_on() { t.last_used } else { slice_min() };
        if bank <= 0.0 || bank < min {
            return;
        }
        let secs = bank.min(0.5 * self.secs_left());
        if secs <= 0.0 || secs < min {
            return;
        }
        self.t1primal_run(secs, at_root, (bank, s, h, f, g), false);
    }

    /// 補助のスレッドを `secs` 秒回し、出た解を暫定解に試す。返り値は (使った秒, 暫定解が良くなったか)。補助のスレッドがなければ None。
    /// `info` は記録用の (貯え, 取り分, h, f, g) (試作 `HYBRID` の `t` から呼ぶときは貯えの代わりに選んだ窓の秒)
    /// `one`: 切れ端を補助のスレッドの自然な単位 (FJ の 1 回か Local-MIP の 1 切れ) で返す (`secs` は上限。試作 `HYBRID` の `u`)
    pub(super) fn t1primal_run(&mut self, secs: f64, at_root: bool, info: (f64, f64, f64, f64, f64), one: bool) -> Option<(f64, bool)> {
        let (bank, s, h, f, g) = info;
        self.t1p.as_ref()?;
        // `HYBRID` の `l`: 木の暫定解が前回渡したものから変わっていれば渡す
        let inc = match (self.t1p.as_ref().unwrap().p0, self.incumbent.as_ref()) {
            (Some(_), Some((z, x))) if self.t1p.as_ref().unwrap().sent_z != Some(*z) => Some((*z, x.clone())),
            _ => None,
        };
        let t = self.t1p.as_mut().unwrap();
        if let Some((z, _)) = &inc {
            t.sent_z = Some(*z);
        }
        if t.tx.send(Msg::Slice(secs, inc.map(|(_, x)| x), one)).is_err() {
            return None;
        }
        // 返事を待つ間も、木の止める合図 (主が従を止める `pool` の `stop`・`halt`) と期限を見る。立ったら補助のスレッドの止める合図を
        // 立てて、切れ端を打ち切らせる (以後の切れ端もすぐ返る。求解の終わりなので構わない)。従の期限は主の 2 秒後で、切れ端は従の
        // 残り時間の半分までとれるため、見ないと主が従を待って時間の上限を越えていた (neos-662469 の 4T で 0.2〜1.1 秒、README 25 節)。
        // 待ちの刻み (10 ミリ秒) は合図に気づくまでの遅れだけで、判定には使わない
        let r = loop {
            match self.t1p.as_ref().unwrap().rx.recv_timeout(Duration::from_millis(10)) {
                Ok(r) => break r,
                Err(mpsc::RecvTimeoutError::Timeout) => {
                    let halted = self.pool.as_ref().is_some_and(|p| p.stop_requested()) || self.time_up();
                    if halted {
                        self.t1p.as_ref().unwrap().stop.store(true, Ordering::Relaxed);
                    }
                }
                Err(mpsc::RecvTimeoutError::Disconnected) => return None,
            }
        };
        let t = self.t1p.as_mut().unwrap();
        let used = r.used;
        t.spent += r.used;
        t.last_used = r.used;
        t.slices += 1;
        t.fj_runs += r.fj_runs;
        t.lm_slices += r.lm_slices;
        let n = r.sols.len();
        let z0 = self.incumbent.as_ref().map(|(z, _)| *z);
        let mut acc = false;
        for x in r.sols.into_iter().rev() {
            self.heur_label = "T1PRIMAL";
            let ok = self.try_incumbent(x);
            self.heur_label = "";
            if ok {
                acc = true;
                break;
            }
        }
        let t = self.t1p.as_mut().unwrap();
        if acc {
            t.hits += 1;
        }
        if self.params.verbose {
            eprintln!(
                "MIP: T1PRIMAL{}{}: ran {:.2}s (bank {bank:.2}s, share {s:.3}: h {h:.3} f {f:.3} g {g:.3}), {n} improving, accepted {acc}, incumbent {z0:?} -> {:?}, slices {} hits {} spent {:.2}s, FJ runs {} Local-MIP slices {} ({:.2}s)",
                if t.p0.is_some() { " (hybrid l)" } else { "" },
                if at_root { " (root)" } else { "" },
                r.used,
                self.incumbent.as_ref().map(|(z, _)| *z),
                t.slices,
                t.hits,
                t.spent,
                t.fj_runs,
                t.lm_slices,
                self.start.elapsed().as_secs_f64()
            );
        }
        if acc {
            t.last_z = self.incumbent.as_ref().map(|(z, _)| *z);
            t.last_imp = self.start.elapsed().as_secs_f64();
        }
        Some((used, acc))
    }
}
