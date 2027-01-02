//! `ENOMOTO_MIP_ZEROSIDE` (1 スレッドだけ既定で入。2026-12-27 に既定化、利用者の承認。`0`・`off` で切。analysis/zeroside_20261225): 外側の求解に暫定解がない間だけ、
//! 前処理の後の根の問題の目的を 0 にした問題を横で解き、最初の解が出たらやめて本体に渡す。
//!
//! 列は固定しない (整数の実行可能性だけを解く)。渡した解は本体の [`super::solver::Solver::try_incumbent`] が受け取り、整数を固定して元の目的の LP を
//! 1 回解いて値を良くしてから暫定解にする (目的 0 の解の値は質が悪い。germanrr では 5691 万 → 5297 万)。
//!
//! - 子は別のスレッドで解き (手間の時計・打ち切り・対称性の表などはスレッドごとなので本体と混ざらない)、`sub_outer` の形を 1 スレッドで走らせる
//!   (成分に分けた求解・サブ MIP の中では使わない)。
//! - 1 スレッド: 本体と子は同時に動かない。本体の打ち切りの確かめ ([`crate::cancel::is_cancelled`]) の所で手間の時計を見て番を渡す ([`turn`])。
//!   子に許す手間は本体が使った手間と同じだけ (解がないまま進むほど延びる)。決め打ちの秒・ノード数は置かない。止めた子は続きから動くので、延ばしても
//!   解き直しの無駄はない。番は根の LP の途中・カットの周・根の解探し・木のどこでも来る。
//! - 2 スレッド以上 (文字 `p`): 子は止めずに 1 本で走る。
//! - 本体に暫定解ができたら (どこから来ても) 子を止める。
//!
//! - 始めるのは根の解探しが一巡しても暫定解がないときだけ。根の LP の前から始めると、本体の解探しがすぐ解を見つける問題 (swath1) では手間を取り、
//!   悪い解を先に渡す問題 (dano3_3) では本体の道筋を悪くしていた。
//!
//! 文字: `1` 既定の形 (1 スレッドだけ)。`p` 2 スレッド以上でも使う。`e` 根の LP の前から始める (前の形)。`x` 確かめ用 (1 スレッドの最初の番で子を終わりまで解く。fuzz 用)。`q` 経過を出さない。`v` 子の経過も出す (本体の行と混ざる)。

use super::problem::MipProblem;
use super::solver::{MipParams, MipStatus};
use std::cell::{Cell, RefCell};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Condvar, Mutex, MutexGuard};

/// 使うか (既定で入、`0`・`off` で切)。2 スレッド以上では [`start`] が文字 `p` のときだけ始める
pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_ZEROSIDE").is_none_or(|v| v != "0" && v != "off")
}

fn has(c: char) -> bool {
    env_str!("ENOMOTO_MIP_ZEROSIDE").is_some_and(|v| v.contains(c))
}

/// 根の LP の前から始めるか (文字 `e`)
pub(super) fn early() -> bool {
    has('e')
}

#[derive(Default)]
struct St {
    /// 子に許した手間
    granted: f64,
    /// 子が止まった (終わった) ときの手間
    used: f64,
    paused: bool,
    done: bool,
    /// 子の解 (本体の問題の列の並び)
    x: Option<Vec<f64>>,
}

struct Share {
    st: Mutex<St>,
    cv: Condvar,
    stop: Arc<AtomicBool>,
}

impl Share {
    fn lock(&self) -> MutexGuard<'_, St> {
        self.st.lock().unwrap_or_else(|e| e.into_inner())
    }

    fn wait<'a>(&self, g: MutexGuard<'a, St>) -> MutexGuard<'a, St> {
        self.cv.wait(g).unwrap_or_else(|e| e.into_inner())
    }
}

/// 本体の側
struct Side {
    sh: Arc<Share>,
    handle: Option<std::thread::JoinHandle<()>>,
    /// 始めた時の本体の手間
    base: f64,
    /// 次に番を見る本体の手間 (始めからの差)
    next: f64,
    par: bool,
    log: bool,
    t0: std::time::Instant,
    /// 本体の期限。過ぎたら番を渡さず、子を止める
    wall: Option<std::time::Instant>,
}

thread_local! {
    static SIDE: RefCell<Option<Side>> = const { RefCell::new(None) };
    /// 本体のスレッドで番を見るか (打ち切りの確かめが読む)
    static TURN_ON: Cell<bool> = const { Cell::new(false) };
    /// 子がまだ動いているか、受け取っていない解がある (本体の受け取る所が読む)
    static LIVE: Cell<bool> = const { Cell::new(false) };
    /// 子のスレッドの側
    static CHILD: RefCell<Option<Arc<Share>>> = const { RefCell::new(None) };
    static CHILD_ON: Cell<bool> = const { Cell::new(false) };
    /// 子の止めの旗。子が立てるスレッドにも [`super::domain::own`] が写す (手間の番は [`CHILD`] だけが守る)
    static STOP: RefCell<Option<Arc<AtomicBool>>> = const { RefCell::new(None) };
    static STOP_ON: Cell<bool> = const { Cell::new(false) };
    /// 子の側の手間のうち、このスレッドの時計の外の分 (子が立てて待つ補助のスレッドの分、[`helper`])
    static EXTRA: Cell<f64> = const { Cell::new(0.0) };
}

/// 子の側の手間 (このスレッドの時計 + [`EXTRA`])
fn child_work() -> f64 {
    crate::ticks::total() + EXTRA.with(|e| e.get())
}

/// 子が別のスレッドを 1 本立てて終わりを待つ所 (前処理の早い FJ・Local-MIP) で、そのスレッドにも番を守らせ、手間を子の分に数えるための札。
/// 数えないと、本体を止めたまま上限 (求解の秒の上限の割合) まで続けて回る (300 秒の上限で 15 秒ほど、istanbul-no-cutoff・dws008-01)
pub(super) struct Helper {
    sh: Arc<Share>,
    base: f64,
    used: Mutex<f64>,
}

/// 子のスレッドで番を見ているときだけ札を返す
pub(super) fn helper() -> Option<Helper> {
    let sh = CHILD.with(|c| c.borrow().clone()).filter(|s| s.lock().granted.is_finite())?;
    Some(Helper { sh, base: child_work(), used: Mutex::new(0.0) })
}

impl Helper {
    /// 立てたスレッドの始めに呼ぶ
    pub(super) fn enter(&self) {
        EXTRA.with(|e| e.set(self.base - crate::ticks::total()));
        CHILD.with(|c| *c.borrow_mut() = Some(self.sh.clone()));
        CHILD_ON.with(|c| c.set(true));
    }

    /// 立てたスレッドの終わりに呼ぶ
    pub(super) fn leave(&self) {
        *self.used.lock().unwrap_or_else(|e| e.into_inner()) = child_work() - self.base;
    }

    /// 待った側が、スレッドが終わった後に呼ぶ
    pub(super) fn joined(self) {
        let u = *self.used.lock().unwrap_or_else(|e| e.into_inner());
        EXTRA.with(|e| e.set(e.get() + u));
    }
}

/// 番の間隔 (受け渡しの粗さ)。止まっている間も壁時計は進むので、間隔が長いと LP の途中で止まった側が秒の番人に当たって道筋が変わる
/// (混んだ台では短くても当たった。番人の側を `ENOMOTO_MIP_DET1T` の `N` で外してある)
const TURN: f64 = 2e7;

/// 子を始める。`lo`・`up` は今の大域の境界。目的が初めから 0 なら (本体と同じ問題なので) 何もしない。返す値が落ちるときに子を止めて待つ
pub(super) fn start(p: &MipProblem, lo: &[f64], up: &[f64], params: &MipParams, left: f64) -> Option<Guard> {
    if !on() || p.nint == 0 || p.cost.iter().all(|&c| c == 0.0) || LIVE.with(|l| l.get()) || CHILD_ON.with(|c| c.get()) || super::sumcut::lossless() {
        return None;
    }
    // 2 スレッド以上では、文字 `p` のときだけ使う (4 スレッドは得が 25 問中 2 問だけで、値・証明が悪くなる問題があった)
    if params.threads >= 2 && !has('p') {
        return None;
    }
    // 解く写しを持てなければ使わない (持った分は子が終わるときに返す)
    let mg = crate::memguard::acquire(crate::memguard::Kind::SubMipThread, crate::memguard::est_copy(p.m, p.n, p.nnz))?;
    let mut q = p.clone();
    q.cost.fill(0.0);
    q.offset = 0.0;
    q.col_lo.copy_from_slice(lo);
    q.col_up.copy_from_slice(up);
    let log = params.verbose && !has('q');
    let par = params.threads >= 2;
    let t0 = std::time::Instant::now();
    let sh = Arc::new(Share {
        st: Mutex::new(St { granted: if par { f64::INFINITY } else { 0.0 }, ..Default::default() }),
        cv: Condvar::new(),
        stop: Arc::new(AtomicBool::new(false)),
    });
    // `tl_base` (割合で決める量の基準) は外側のまま。1 スレッドでは子の時間の上限も残りの秒でなく元の上限にする: 残りの秒から決める量
    // (前処理の早い FJ・Local-MIP の手間の上限など) が走りごとに変わり、子の道筋が変わっていた (csched008)。期限では本体が子を止める
    let limit = if !par && params.tl_base.is_finite() { params.tl_base } else { left.max(0.0) };
    let child = MipParams {
        time_limit: limit,
        node_limit: u64::MAX,
        verbose: has('v'),
        threads: 1,
        restarts: 0,
        skip_heurs: 0,
        cutoff: f64::INFINITY,
        sub_outer: true,
        chain_id: 0,
        wall_end: None,
        ..*params
    };
    let sh2 = sh.clone();
    let h = std::thread::Builder::new()
        .name("enomoto-zeroside".into())
        .stack_size(64 << 20)
        .spawn(super::domain::own(move || {
            struct Done(Arc<Share>);
            impl Drop for Done {
                fn drop(&mut self) {
                    CHILD_ON.with(|c| c.set(false));
                    let mut g = self.0.lock();
                    g.used = child_work();
                    g.done = true;
                    self.0.cv.notify_all();
                }
            }
            let _mg = mg;
            super::solver::MIP_THREADS_SOLVE.with(|c| c.set(1));
            let _done = Done(sh2.clone());
            CHILD.with(|c| *c.borrow_mut() = Some(sh2.clone()));
            CHILD_ON.with(|c| c.set(true));
            set_stop_flag(Some(sh2.stop.clone()));
            crate::cancel::install_halt(sh2.stop.clone());
            if pause() {
                return;
            }
            let r = super::compsplit::solve_side(&q, child, sh2.stop.clone());
            if log {
                eprintln!("MIP: ZEROSIDE: child {:?}, solution {}, {} nodes, work {:.3}s ({:.2}s)", r.status, r.x.is_some(), r.nodes, child_work() * 1e-9, t0.elapsed().as_secs_f64());
            }
            // 実行不能の結論は使わない (本体の証明に任せる)
            if r.status != MipStatus::Infeasible {
                sh2.lock().x = r.x;
            }
        }))
        .ok()?;
    if log {
        eprintln!("MIP: ZEROSIDE: started on {} rows, {} columns (time left {left:.2}s)", p.m, p.n);
    }
    SIDE.with(|s| *s.borrow_mut() = Some(Side { sh, handle: Some(h), base: crate::ticks::total(), next: 0.0, par, log, t0, wall: left.is_finite().then(|| t0 + std::time::Duration::from_secs_f64(left.max(0.0))) }));
    LIVE.with(|l| l.set(true));
    TURN_ON.with(|t| t.set(!par));
    Some(Guard)
}

/// 落ちるときに子を止め、終わるのを待つ
pub(super) struct Guard;

impl Drop for Guard {
    fn drop(&mut self) {
        end("the solve ended");
    }
}

/// 子を止めて待つ (もう止めていれば何もしない)
pub(super) fn end(why: &str) {
    TURN_ON.with(|t| t.set(false));
    LIVE.with(|l| l.set(false));
    let Some(mut s) = SIDE.with(|s| s.borrow_mut().take()) else { return };
    {
        let mut g = s.sh.lock();
        s.sh.stop.store(true, Ordering::Release);
        g.granted = f64::INFINITY;
        s.sh.cv.notify_all();
    }
    let t_join = std::time::Instant::now();
    if let Some(h) = s.handle.take() {
        let _ = h.join();
    }
    if s.log {
        eprintln!("MIP: ZEROSIDE: ended ({why}): work {:.3}s of main {:.3}s, stopped in {:.2}s ({:.2}s)", s.sh.lock().used * 1e-9, (crate::ticks::total() - s.base) * 1e-9, t_join.elapsed().as_secs_f64(), s.t0.elapsed().as_secs_f64());
    }
}

/// 本体の受け取る所か (子がまだ動いているか、受け取っていない解がある)
#[inline]
pub(super) fn live() -> bool {
    LIVE.with(|l| l.get())
}

/// 子の解を受け取る。子が終わっていれば片付ける
pub(super) fn take() -> Option<Vec<f64>> {
    let (done, x) = SIDE.with(|s| {
        s.borrow().as_ref().map_or((false, None), |s| {
            let mut g = s.sh.lock();
            (g.done, if g.done { g.x.take() } else { None })
        })
    });
    if done {
        end(if x.is_some() { "found a solution" } else { "no solution" });
    }
    x
}

/// 番を見る所か ([`crate::cancel::is_cancelled`] が毎回読む)
#[inline]
pub(crate) fn turn_on() -> bool {
    TURN_ON.with(|t| t.get())
}

/// 本体 (1 スレッド): 本体の手間と同じところまで子を進めて待つ
#[cold]
pub(crate) fn turn() {
    let now = crate::ticks::total();
    let done = SIDE.with(|s| {
        let Ok(mut s) = s.try_borrow_mut() else { return false };
        let Some(s) = s.as_mut() else { return true };
        let w = now - s.base;
        if s.par || w < s.next {
            return false;
        }
        if s.next == 0.0 && !has('x') {
            // 始めた直後は番を渡さない (すぐ暫定解が出る問題で子を動かさない)
            s.next = w + TURN;
            return false;
        }
        s.next = w + TURN;
        let mut g = s.sh.lock();
        g.granted = if has('x') { f64::INFINITY } else { w };
        s.sh.cv.notify_all();
        while !(g.done || g.paused && g.used >= g.granted) {
            let Some(d) = s.wall else {
                g = s.sh.wait(g);
                continue;
            };
            // 本体の期限が来たら待たない (子が止めの合図を見ない長い処理の中にいると、本体まで期限を過ぎていた。app1-2)
            let now = std::time::Instant::now();
            if now >= d {
                s.sh.stop.store(true, Ordering::Release);
                g.granted = f64::INFINITY;
                s.sh.cv.notify_all();
                return true;
            }
            g = s.sh.cv.wait_timeout(g, d - now).unwrap_or_else(|e| e.into_inner()).0;
        }
        g.done
    });
    if done {
        TURN_ON.with(|t| t.set(false));
    }
}

/// 打ち切りの確かめを通らない長い処理の途中で番を守る。子が止められていれば真
#[inline]
pub(super) fn yield_now() -> bool {
    if turn_on() {
        turn();
        return false;
    }
    child_on() && pause()
}

/// 子のスレッドか ([`crate::cancel::is_cancelled`] が毎回読む)
#[inline]
pub(crate) fn child_on() -> bool {
    CHILD_ON.with(|c| c.get())
}

/// 子の求解の中で (子が立てたスレッドも)、本体の止めの合図が来ているか (番は待たない)。子が合図を見ない段 (前処理の後の準備・根の FJ・根の LP の合間の LCG)
/// が、本体を期限の後も待たせていた (supportcase22 1T 60 秒で +5.7〜9.1 秒、analysis/heurbudget_20261227 の 6 節)。
/// 止める合図 ([`crate::cancel::with_halt`]) は途中の段で別の旗に置き換わるので、ここで直に見る。合図は本体が期限に着いたか暫定解を得た後にだけ来る
#[inline]
pub(crate) fn stopped() -> bool {
    STOP_ON.with(|c| c.get()) && STOP.with(|s| s.borrow().as_ref().is_some_and(|a| a.load(Ordering::Relaxed)))
}

/// 今のスレッドの子の止めの旗 (子の求解の外では `None`)
pub(super) fn stop_flag() -> Option<Arc<AtomicBool>> {
    STOP.with(|s| s.borrow().clone())
}

/// 子の止めの旗を置き、前の旗を返す
pub(super) fn set_stop_flag(f: Option<Arc<AtomicBool>>) -> Option<Arc<AtomicBool>> {
    STOP_ON.with(|c| c.set(f.is_some()));
    STOP.with(|s| s.replace(f))
}

/// 子: 許された手間に着いていたら、次の番まで止まって待つ。止めの合図なら真
#[cold]
pub(crate) fn pause() -> bool {
    CHILD.with(|c| {
        let c = c.borrow();
        let Some(sh) = c.as_ref() else { return false };
        if sh.stop.load(Ordering::Relaxed) {
            return true;
        }
        let w = child_work();
        let mut g = sh.lock();
        g.used = w;
        if w < g.granted {
            return false;
        }
        g.paused = true;
        sh.cv.notify_all();
        while w >= g.granted && !sh.stop.load(Ordering::Relaxed) {
            g = sh.wait(g);
        }
        g.paused = false;
        sh.stop.load(Ordering::Relaxed)
    })
}
