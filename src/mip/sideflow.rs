//! 試作 `ENOMOTO_MIP_HYBRID` の `e` (既定では使わない、analysis/hybrid_20261202 17 節): 副の流れ。前処理の始めから、元の問題で FJ + Local-MIP
//! (T1PRIMAL の補助のスレッドと同じ混ぜる形) を回し、前処理の終わりに元の問題の空間の解を開始解の経路 (`RESTART_SOL` と同じ扱い、
//! 前処理の後の問題で実行可能なら暫定解、だめなら TPRE の FJ で直す) に渡す。
//! - 2 スレッド以上: 別スレッドで前処理と同時に回し、前処理の終わりで止める。
//! - 1 スレッド: 前処理の止める合図の確かめ (`presolve_stop`) と LP の反復の合間 (`is_cancelled`) の呼び口 ([`crate::cancel::with_yield`]) で、
//!   主の流れ (前処理) と副の流れの 2 本の腕を Thompson 抽出 ([`super::hybrid::Thompson`]) で時分けする (決定的)。
//!
//! Gm3w の LCG 段 3 の「副の流れ」(analysis/lcg_20261202/README.md 5 節) の先取りで、後で LCG の役 (`lcg::Engine`) をここに足す。
//! 共通の軽い前処理の切れ目はまだないので、副の流れは元の問題のまま始める。

use super::hybrid::{Thompson, ARM_LS};
use super::problem::MipProblem;
use super::solver::MipParams;
use super::t1primal::{spawn_mix, Msg, Reply};
use std::cell::RefCell;
use std::rc::Rc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{mpsc, Arc};
use std::time::Instant;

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
}

pub(super) struct SideFlow {
    st: Rc<RefCell<St>>,
    stop: Arc<AtomicBool>,
    handle: Option<std::thread::JoinHandle<()>>,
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
        let (tx, rx, stop, handle) = spawn_mix(q, p.col_lo.clone(), p.col_up.clone(), seed);
        let mt = super::solver::mip_threads() > 1;
        let t0 = Instant::now();
        if mt {
            // 同時に回す: 止める合図 (前処理の終わり) か時間の上限まで
            let secs = if params.time_limit.is_finite() { params.time_limit } else { 1e9 };
            let _ = tx.send(Msg::Slice(secs, None, false));
        }
        let st = St { tx, rx, ts: Thompson::new(seed, None, f64::NEG_INFINITY), sols: Vec::new(), slices: 0, secs: 0.0, rec0: super::premarg::count(), pre_z0: f64::INFINITY };
        Some(SideFlow { st: Rc::new(RefCell::new(st)), stop, handle: Some(handle), t0, mt, time_limit: params.time_limit, verbose: params.verbose })
    }

    /// 1 スレッドで時分けするか
    pub(super) fn time_shared(&self) -> bool {
        !self.mt
    }

    /// 1 スレッドの呼び口: 主の流れの窓が直前の副の流れの 1 回以上になったら Thompson 抽出で選び、副の流れなら窓と同じ長さだけ回す
    /// (最初の 1 回は FJ の 1 回か Local-MIP の 1 切れ)
    pub(super) fn hook(&self, p: Arc<MipProblem>) -> Box<dyn FnMut()> {
        let st = self.st.clone();
        let (t0, tl) = (self.t0, self.time_limit);
        Box::new(move || {
            let now = t0.elapsed().as_secs_f64();
            let left = if tl.is_finite() { (tl - now).max(0.0) } else { f64::INFINITY };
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
            let pre_z = [super::VBCLQ_E_SOL.with(|v| v.borrow().as_ref().filter(|x| x.len() == p.n).map(|x| p.objective(x))), super::FEAS_FJ_SOL.with(|v| v.borrow().as_ref().filter(|x| x.len() == p.n).map(|x| p.objective(x)))]
                .into_iter()
                .flatten()
                .fold(f64::INFINITY, f64::min);
            let hit = (tk > 0.0 && gain > 0.0 && super::premarg::marginal().is_none_or(|m| gain / tk >= m)) || pre_z < s.pre_z0;
            s.pre_z0 = s.pre_z0.min(pre_z);
            let Some((_, w)) = s.ts.decide_hit(now, hit, None, f64::NEG_INFINITY, &[ARM_LS]) else {
                s.rec0 = super::premarg::count();
                return;
            };
            s.rec0 = super::premarg::count();
            // 副の流れの最初の 1 回は FJ の 1 回か Local-MIP の 1 切れ (腕の自然な単位)
            let first = s.ts.arms[ARM_LS].n == 0.0;
            let secs = if first { 0.5 * left } else { w.min(0.5 * left) };
            if secs <= 0.0 || secs.is_nan() {
                return;
            }
            if s.tx.send(Msg::Slice(secs, None, first)).is_err() {
                return;
            }
            let Ok(r) = s.rx.recv() else { return };
            let hit = !r.sols.is_empty();
            s.sols.extend(r.sols);
            s.slices += 1;
            s.secs += r.used;
            s.ts.after(ARM_LS, r.used, hit, t0.elapsed().as_secs_f64(), None, f64::NEG_INFINITY);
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
