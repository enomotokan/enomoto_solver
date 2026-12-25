//! 試作 `ENOMOTO_MIP_SUMSIDE` (既定では使わない、analysis/sumfold_20261225、利用者の了解 2026-12-25): 「和だけ整数」で畳んだ問題 ([`super::sumfold::fold`])
//! を横で解き、その下界で大域の下界を上げる。
//!
//! 畳んだ問題は元の MIP の緩和なので、得は 2 つだけに使う: (1) 子の下界は元の下界、(2) 子が実行不能なら元も実行不能。解・カット・固定は戻さない。
//!
//! - 子は別のスレッドで解き (手間の時計・打ち切り・対称性の表などはスレッドごとなので本体と混ざらない)、`sub_outer` の形 (一番外の求解と同じ道筋で、
//!   プロセスで共有する状態は戻さない) を 1 スレッドで走らせる。再スタートはしない。
//! - 1 スレッド: 本体と子は同時に動かない。本体の打ち切りの確かめ ([`crate::cancel::is_cancelled`]) の所で、手間の時計を見て番を渡す ([`turn`]、取り分は [`Trials`])。
//!   番の始まりと終わりは両方の手間だけで決まる。本体の CPU 時間・手間の時計は子の番の間は進まない (進むのは壁時計だけ)。
//! - 2 スレッド以上: 子は止めずに 1 本で走り、本体は同じ所で成り行きを見る。
//! - 止め方 ([`decide`]): 決め打ちの割合・秒は置かず、両方の (手間, 下界) の折れ線だけで決める。
//! - 渡す下界は、LP の許容の分 (相対 1e-6) だけ下げてから `bisect_lb` に入れる。目的の刻みでの切り上げは、その後で本体がする。
//!
//! 文字: `1` 既定の形。`x` 確かめ用 (止め方を見ずに、1 スレッドでは最初の番で子を終わりまで解く。fuzz 用)。`q` 経過を出さない。
//! `a` 2 スレッド以上のとき、子に 1 本を割り当てて本体を 1 本減らす (なければ本体の本数はそのまま)。

use super::problem::MipProblem;
use super::solver::{MipParams, MipStatus};
use std::cell::{Cell, RefCell};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Condvar, Mutex};

pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_SUMSIDE").is_some_and(|v| v != "0" && v != "off")
}

fn has(c: char) -> bool {
    env_str!("ENOMOTO_MIP_SUMSIDE").is_some_and(|v| v.contains(c))
}

/// 折れ線の点: (始めからの手間, 下界)
pub(super) type Pt = (f64, f64);

#[derive(Default)]
pub(super) struct St {
    /// 子に許した手間
    pub(super) granted: f64,
    /// 子が止まった (終わった) ときの手間
    pub(super) used: f64,
    pub(super) paused: bool,
    pub(super) done: bool,
    /// 子の下界の折れ線 (上がったときだけ足す)
    pub(super) hist: Vec<Pt>,
    /// 子の結論: 実行不能
    pub(super) infeasible: bool,
    /// 子の結論: 最適に解けた
    pub(super) solved: bool,
    /// 試作 `ENOMOTO_MIP_SUMCUT` ([`super::sumcut`]): 子の一番良い回の行
    pub(super) snap: Option<super::sumcut::Snap>,
}

/// 子のスレッドの始めと終わり: 受け渡しの箱と止めの合図を置き、番が来てから `f` を動かし、終わったら知らせる
pub(super) fn run_child(sh: Arc<Share>, f: impl FnOnce()) {
    struct Done(Arc<Share>);
    impl Drop for Done {
        fn drop(&mut self) {
            CHILD_ON.with(|c| c.set(false));
            let mut g = self.0.lock();
            g.used = crate::ticks::total();
            g.done = true;
            self.0.cv.notify_all();
        }
    }
    super::solver::MIP_THREADS_SOLVE.with(|c| c.set(1));
    let _done = Done(sh.clone());
    CHILD.with(|c| *c.borrow_mut() = Some(sh.clone()));
    CHILD_ON.with(|c| c.set(true));
    crate::cancel::install_halt(sh.stop.clone());
    if !pause() {
        f();
    }
}

/// 子: 受け渡しの箱を渡す
pub(super) fn with_share(f: impl FnOnce(&Share)) {
    CHILD.with(|c| {
        if let Some(sh) = c.borrow().as_ref() {
            f(sh);
        }
    });
}

/// 本体と子が共有するもの
pub(crate) struct Share {
    st: Mutex<St>,
    pub(super) cv: Condvar,
    pub(super) stop: Arc<AtomicBool>,
}

impl Share {
    pub(super) fn new(st: St) -> Self {
        Share { st: Mutex::new(st), cv: Condvar::new(), stop: Arc::new(AtomicBool::new(false)) }
    }

    pub(super) fn lock(&self) -> std::sync::MutexGuard<'_, St> {
        self.st.lock().unwrap_or_else(|e| e.into_inner())
    }
}

/// 1 スレッドでの子の手間の取り分 ([`super::outcome_pre::share_ok`] と同じ式): 子の手間が倍になるごとに 1 回の試しと数え、その終わりに子の下界が
/// 本体より上なら当たり。取り分は当たる見込み (当たり + ½) / (試し + 1) まで (本体が主なので ½ で抑える)
#[derive(Default)]
struct Trials {
    n: u32,
    hit: u32,
    /// 前の試しの終わりの子の手間
    mark: f64,
}

impl Trials {
    /// 本体の手間 `w` に対して子に許す手間の合計
    fn allowed(&self, w: f64) -> f64 {
        let s = ((self.hit as f64 + 0.5) / (self.n as f64 + 1.0)).min(0.5);
        w * s / (1.0 - s)
    }

    /// 子が下界を 1 つでも出した後に、手間 `used` で呼ぶ
    fn note(&mut self, used: f64, above: bool) {
        if used >= 2.0 * self.mark {
            self.mark = used;
            self.n += 1;
            self.hit += above as u32;
        }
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
    hist: Vec<Pt>,
    trials: Trials,
    par: bool,
    log: bool,
    t0: std::time::Instant,
    /// 止めたとき (か終わったとき) の子の手間
    ended: bool,
}

thread_local! {
    static SIDE: RefCell<Option<Side>> = const { RefCell::new(None) };
    /// 本体のスレッドで番を見るか (打ち切りの確かめが読む)
    static TURN_ON: Cell<bool> = const { Cell::new(false) };
    /// 子のスレッドの側
    static CHILD: RefCell<Option<Arc<Share>>> = const { RefCell::new(None) };
    static CHILD_ON: Cell<bool> = const { Cell::new(false) };
    /// 子から受け取った下界 (許容の分を下げた後)
    static PROVEN: Cell<f64> = const { Cell::new(f64::NEG_INFINITY) };
    /// 子が最適まで解けたときの、下げる前の最適値 ([`solved`])
    static SOLVED: Cell<f64> = const { Cell::new(f64::NEG_INFINITY) };
}

/// LP の許容の分だけ下げる
fn safe(lb: f64) -> f64 {
    if lb.is_finite() { lb - 1e-6 * lb.abs().max(1.0) } else { lb }
}

/// 折れ線の、手間 `w` のときの下界 (まだなければ -inf)
fn at(h: &[Pt], w: f64) -> f64 {
    h.iter().rev().find(|p| p.0 <= w).map_or(f64::NEG_INFINITY, |p| p.1)
}

/// 手間の後ろ半分での伸び ÷ 手間 (半分の所で下界がまだなければ、最初の点から)
pub(super) fn rate(h: &[Pt], w: f64) -> Option<f64> {
    let first = h.first()?;
    let a = (w * 0.5).max(first.0);
    (w > a).then(|| (h[h.len() - 1].1 - at(h, a)) / (w - a))
}

/// 子を続けるか。`c`・`m` は子と本体の折れ線、`wc`・`wm` は今までの手間。
/// - 本体の下界に届いていない間: 後ろ半分の伸びのまま進むとして、本体が今までに使った手間のうちに届くなら続ける
/// - 届いた後 (並んだときも): 伸び ÷ 手間が本体を下回ったら止める。両方とも平らなら続ける (木の下界は終わりにまとめて上がることがある)
fn decide(c: &[Pt], wc: f64, m: &[Pt], wm: f64) -> bool {
    let Some(&(_, lc)) = c.last() else { return true };
    let Some(&(_, lm)) = m.last() else { return true };
    let Some(rc) = rate(c, wc) else { return true };
    // 下界の差は、渡すときに下げる分 ([`safe`]) までは丸めと見る
    let tol = 1e-6 * lm.abs().max(1.0);
    if lc + tol < lm {
        rc > 0.0 && wc + (lm - lc) / rc <= wm.max(wc)
    } else {
        rc * wc + tol >= rate(m, wm).unwrap_or(0.0) * wc
    }
}

/// 子を始める (番が来るまで動かない)。畳めなければ何もしない。返す値が落ちるときに子を止めて待つ
pub(crate) fn start(p: &MipProblem, params: &MipParams) -> Option<Guard> {
    if !on() || SIDE.with(|s| s.borrow().is_some()) || CHILD_ON.with(|c| c.get()) {
        return None;
    }
    let t0 = std::time::Instant::now();
    let log = params.verbose && !has('q');
    let r = super::sumfold::fold(p);
    let secs = t0.elapsed().as_secs_f64();
    let Some((f, q, relaxed)) = r else {
        if log {
            eprintln!("MIP: SUMSIDE: no fold ({secs:.3}s)");
        }
        return None;
    };
    if log {
        eprintln!("MIP: SUMSIDE: n {} m {} -> n {} m {}; {} integer groups with {} columns, {relaxed} relaxed ({secs:.3}s)", p.n, p.m, q.n, q.m, f.stats.int_groups, f.stats.int_grouped_cols);
    }
    drop(f);
    let par = params.threads >= 2;
    let sh = Arc::new(Share::new(St { granted: if par { f64::INFINITY } else { 0.0 }, ..Default::default() }));
    let child = MipParams {
        time_limit: (params.time_limit - secs).max(0.0),
        tl_base: f64::NAN,
        node_limit: u64::MAX,
        rel_gap: 0.0,
        abs_gap: 1e-9,
        verbose: false,
        threads: 1,
        restarts: 0,
        cutoff: f64::INFINITY,
        sub_outer: true,
        chain_id: 0,
        wall_end: None,
        ..*params
    };
    let sh2 = sh.clone();
    let h = std::thread::Builder::new()
        .name("enomoto-sumside".into())
        .stack_size(64 << 20)
        .spawn(super::domain::own(move || {
            run_child(sh2.clone(), || {
            let r = super::compsplit::solve_side(&q, child, sh2.stop.clone());
            let (st, lb) = (r.status, r.best_bound);
            if log {
                eprintln!("MIP: SUMSIDE: child {st:?} {lb:.10e}, {} nodes, work {:.3}s ({:.2}s)", r.nodes, crate::ticks::total() * 1e-9, t0.elapsed().as_secs_f64());
            }
            if sh2.stop.load(Ordering::Relaxed) && !matches!(st, MipStatus::Optimal | MipStatus::Infeasible) {
                return;
            }
            if st == MipStatus::Infeasible {
                sh2.lock().infeasible = true;
            } else if lb.is_finite() {
                push(&sh2, r.objective.map_or(lb, |z| lb.min(z)));
                sh2.lock().solved = st == MipStatus::Optimal;
            }
            })
        }))
        .ok()?;
    reset_out();
    SIDE.with(|s| *s.borrow_mut() = Some(Side { sh, handle: Some(h), base: crate::ticks::total(), next: 0.0, hist: Vec::new(), trials: Trials::default(), par, log, t0: std::time::Instant::now(), ended: false }));
    TURN_ON.with(|t| t.set(true));
    Some(Guard(None))
}

fn reset_out() {
    PROVEN.with(|c| c.set(f64::NEG_INFINITY));
    SOLVED.with(|c| c.set(f64::NEG_INFINITY));
}

/// 落ちるときに子を止め、終わるのを待つ
pub(crate) struct Guard(Option<usize>);

impl Guard {
    /// `a`: 本体のスレッド数 (子の分の 1 本を引く)。落ちるときに戻す
    pub(crate) fn main_threads(&mut self, threads: usize) -> usize {
        if threads < 2 || !has('a') {
            return threads;
        }
        self.0 = Some(super::solver::MIP_THREADS_SOLVE.with(|c| c.replace(threads - 1)));
        threads - 1
    }
}

impl Drop for Guard {
    fn drop(&mut self) {
        TURN_ON.with(|t| t.set(false));
        reset_out();
        if let Some(t) = self.0.take() {
            super::solver::MIP_THREADS_SOLVE.with(|c| c.set(t));
        }
        if let Some(mut s) = SIDE.with(|s| s.borrow_mut().take()) {
            s.end("the solve ended");
            if let Some(h) = s.handle.take() {
                let _ = h.join();
            }
        }
    }
}

impl Side {
    fn end(&mut self, why: &str) {
        if self.ended {
            return;
        }
        self.ended = true;
        let mut g = self.sh.lock();
        self.sh.stop.store(true, Ordering::Release);
        g.granted = f64::INFINITY;
        self.sh.cv.notify_all();
        if self.log {
            eprintln!(
                "MIP: SUMSIDE: stopped ({why}; trials {} hits {}): child bound {:.10e}, work {:.3}s of main {:.3}s, main bound {:.10e} ({:.2}s)",
                self.trials.n,
                self.trials.hit,
                g.hist.last().map_or(f64::NEG_INFINITY, |p| p.1),
                g.used * 1e-9,
                (crate::ticks::total() - self.base) * 1e-9,
                self.hist.last().map_or(f64::NEG_INFINITY, |p| p.1),
                self.t0.elapsed().as_secs_f64()
            );
        }
    }
}

/// 番を見る所か ([`crate::cancel::is_cancelled`] が毎回読む)
#[inline]
pub(crate) fn turn_on() -> bool {
    TURN_ON.with(|t| t.get())
}

/// 本体: 番を見る。1 スレッドなら、本体の手間まで子を進めて待つ
#[cold]
pub(crate) fn turn() {
    let now = crate::ticks::total();
    SIDE.with(|s| {
        let Ok(mut s) = s.try_borrow_mut() else { return };
        let Some(s) = s.as_mut() else { return };
        let w = now - s.base;
        if s.ended || w < s.next {
            return;
        }
        // 番の間隔 (止め方の決め打ちではなく、受け渡しの粗さ): 今までの手間の 1/16 ずつ、短くても 1e7
        s.next = w + (w / 16.0).max(1e7);
        let mut g = s.sh.lock();
        if !s.par && !g.done {
            let a = if has('x') { f64::INFINITY } else { s.trials.allowed(w) };
            if a <= g.granted {
                return;
            }
            g.granted = a;
            s.sh.cv.notify_all();
            while !(g.done || g.paused && g.used >= g.granted) {
                g = s.sh.cv.wait(g).unwrap_or_else(|e| e.into_inner());
            }
        }
        let lb = if g.infeasible { f64::INFINITY } else { g.hist.last().map_or(f64::NEG_INFINITY, |p| safe(p.1)) };
        if g.solved {
            SOLVED.with(|c| c.set(g.hist.last().map_or(f64::NEG_INFINITY, |p| p.1)));
        }
        let old = PROVEN.with(|c| c.replace(c.get().max(lb)));
        if s.log && lb > old && lb > s.hist.last().map_or(f64::NEG_INFINITY, |p| p.1) {
            eprintln!("MIP: SUMSIDE: bound {lb:.10e} above the main bound {:.10e}, child work {:.3}s ({:.2}s)", s.hist.last().map_or(f64::NEG_INFINITY, |p| p.1), g.used * 1e-9, s.t0.elapsed().as_secs_f64());
        }
        if !g.hist.is_empty() {
            s.trials.note(g.used, lb > s.hist.last().map_or(f64::NEG_INFINITY, |p| p.1));
        }
        let (done, go) = (g.done, has('x') || decide(&g.hist, g.used, &s.hist, w));
        drop(g);
        if done {
            s.end("the folded problem is solved");
        } else if !go {
            s.end("not worth the work");
        }
        if s.ended {
            TURN_ON.with(|t| t.set(false));
        }
    });
}

/// 本体: 今の下界を折れ線に足す (根の LP・カットの回・木のノードごと)
pub(crate) fn main_note(lb: f64) {
    if !turn_on() || !lb.is_finite() {
        return;
    }
    let now = crate::ticks::total();
    SIDE.with(|s| {
        if let Ok(mut s) = s.try_borrow_mut() {
            if let Some(s) = s.as_mut() {
                add(&mut s.hist, now - s.base, lb);
            }
        }
    });
}

/// 本体: 子が示した下界 (実行不能なら +inf、まだなければ -inf)
#[inline]
pub(crate) fn proven() -> f64 {
    PROVEN.with(|c| c.get())
}

/// 本体: 子が最適まで解けたときの最適値 (下げる前。なければ -inf)。暫定解が (木で刈るときと同じ基準で) これに届いていれば閉じてよい:
/// 子の木も本体の木も、同じ許容の LP の値で刈る。下界として報告する値には [`proven`] を使う
#[inline]
pub(crate) fn solved() -> f64 {
    SOLVED.with(|c| c.get())
}

pub(super) fn add(h: &mut Vec<Pt>, w: f64, lb: f64) {
    if h.last().is_none_or(|p| lb > p.1) {
        h.push((w, lb));
    }
}

fn push(sh: &Share, lb: f64) {
    let w = crate::ticks::total();
    let mut g = sh.lock();
    g.used = w;
    add(&mut g.hist, w, lb);
}

/// 子のスレッドか ([`crate::cancel::is_cancelled`] が毎回読む)
#[inline]
pub(crate) fn child_on() -> bool {
    CHILD_ON.with(|c| c.get())
}

/// 子: 今の下界を渡す (子の暫定解の値で抑えたもの)
pub(crate) fn child_note(lb: f64) {
    if child_on() && lb.is_finite() {
        CHILD.with(|c| {
            if let Some(sh) = c.borrow().as_ref() {
                push(sh, lb);
            }
        });
    }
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
        let w = crate::ticks::total();
        let mut g = sh.lock();
        g.used = w;
        if w < g.granted {
            return false;
        }
        g.paused = true;
        sh.cv.notify_all();
        while w >= g.granted && !sh.stop.load(Ordering::Relaxed) {
            g = sh.cv.wait(g).unwrap_or_else(|e| e.into_inner());
        }
        g.paused = false;
        sh.stop.load(Ordering::Relaxed)
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn stop_rules() {
        // 本体: 手間 10 で 0 → 8
        let m = [(1.0, 0.0), (10.0, 8.0)];
        // まだ点がない・伸びが分からない間は続ける
        assert!(decide(&[], 1.0, &m, 10.0));
        assert!(decide(&[(1.0, 0.0)], 1.0, &m, 10.0));
        // 伸びのままなら手間 10 までに届く / 届かない
        assert!(decide(&[(1.0, 0.0), (2.0, 2.0)], 2.0, &m, 10.0));
        assert!(!decide(&[(1.0, 0.0), (5.0, 0.5)], 5.0, &m, 10.0));
        // 止まった子
        assert!(!decide(&[(1.0, 0.0), (2.0, 2.0)], 8.0, &m, 10.0));
        // 抜いた後: 伸びている間だけ
        assert!(decide(&[(1.0, 0.0), (6.0, 9.0)], 6.0, &m, 10.0));
        assert!(!decide(&[(1.0, 0.0), (2.0, 9.0)], 8.0, &m, 10.0));
        // 並んでいて両方とも平ら
        assert!(decide(&[(1.0, 8.0)], 8.0, &[(1.0, 8.0), (9.0, 8.0 + 1e-9)], 10.0));
    }

    #[test]
    fn shares() {
        let mut t = Trials::default();
        assert_eq!(t.allowed(10.0), 10.0);
        t.note(1.0, false);
        assert!((t.allowed(9.0) - 3.0).abs() < 1e-12);
        t.note(1.5, false); // まだ倍になっていない
        assert_eq!(t.n, 1);
        t.note(2.0, true);
        assert_eq!((t.n, t.hit, t.allowed(10.0)), (2, 1, 10.0));
    }

    #[test]
    fn margin() {
        assert!(safe(46.0) < 46.0 && safe(46.0) > 45.999);
        assert!(safe(0.0) < 0.0);
        assert_eq!(safe(f64::INFINITY), f64::INFINITY);
    }
}
