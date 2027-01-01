//! 試作 `ENOMOTO_MIP_ROOTALNS` (既定では使わない、analysis/primal20_20261229 の 13 節): 2 スレッド以上の外側の根で、FJ・Local-MIP のスレッドが終わって
//! 空いた 1 本に、今の ALNS-CP ([`super::alns_cp`]) を木の始まりまで回させる。
//!
//! - 根が長い問題では、根の LP の後から木の始まりまでの 1〜3 分に大近傍探索が回らず、空いたコアがあった (同 9 節)。
//! - 手伝いは根の写しの求解 ([`super::solver::Solver::ralns_poll`] が起こす)。空き ([`Shared::room`]) がなければ打ち切りの確かめ
//!   ([`crate::cancel::is_cancelled`]) の所で休み、戻れば続ける。1 回の上限は手間で数えるので、休んだ時間は入らない。
//! - 難しさ d・UCB の記録は木と同じ入れ物なので、木の ALNS はそこから続ける。
//! - 止めの合図は再スタートの判定の前に出し、主は待たない。合図は [`super::zeroside::set_stop_flag`] の旗を使う (部分問題の木・LP・FJ・LCG の
//!   どの段も見ている)。1 スレッド・サブ MIP の中では何もしない。

use std::cell::{Cell, RefCell};
use std::sync::atomic::{AtomicBool, AtomicU64, AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Instant;

pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_ROOTALNS").is_some_and(|v| v != "0" && v != "off")
}

/// 主と手伝いが分け合う状態
pub(crate) struct Shared {
    pub stop: Arc<AtomicBool>,
    /// 止めの合図を出した時刻 (遅れの記録用)
    pub stop_at: Mutex<Option<Instant>>,
    /// 主の暫定解 (番号は渡すたびに増える)
    inc: Mutex<(u64, Option<Arc<Vec<f64>>>)>,
    /// 主の今の LP 解 (rins の近傍が使う)
    pub x: Mutex<Option<Arc<Vec<f64>>>>,
    /// 手伝いの見つけた一番良い解 (主がまだ受け取っていないもの)
    pub out: Mutex<Option<Vec<f64>>>,
    /// 1 回の手間の上限 (秒)
    pub cap: f64,
    pub verbose: bool,
    threads: usize,
    /// 解いている根の部分問題の数 ([`SubLive`])
    sub_live: Arc<AtomicUsize>,
    /// 並列の区間に数えられたまま仕事を終えたスレッド (解発見スレッド・ROOTLPP の手伝い。区間は根の終わりまで下りない)
    held_done: [Arc<AtomicBool>; 2],
    /// 前処理から続く FJ・Local-MIP の連鎖
    chain: Option<Arc<super::prechain::Shared>>,
    /// 連鎖のほかの補助のスレッド (LCG と連鎖でない FJ) の数。主が見るたびに書く
    pub other: AtomicUsize,
    /// [回した回数, 良くした回数, 休んだ ms]
    pub stat: [AtomicU64; 3],
}

impl Shared {
    #[allow(clippy::too_many_arguments)]
    pub(crate) fn new(threads: usize, sub_live: Arc<AtomicUsize>, held_done: [Arc<AtomicBool>; 2], chain: Option<Arc<super::prechain::Shared>>, other: usize, cap: f64, verbose: bool) -> Self {
        Shared {
            stop: Arc::new(AtomicBool::new(false)),
            stop_at: Mutex::new(None),
            inc: Mutex::new((0, None)),
            x: Mutex::new(None),
            out: Mutex::new(None),
            cap,
            verbose,
            threads,
            sub_live,
            held_done,
            chain,
            other: AtomicUsize::new(other),
            stat: Default::default(),
        }
    }

    /// 手伝いの 1 本を回せる空きがあるか: 主・並列の区間・部分問題・連鎖・ほかの補助の本数の和がスレッドの数より少ない
    pub(crate) fn room(&self) -> bool {
        let chain = self.chain.as_ref().map_or(0, |c| c.live());
        let done = self.held_done.iter().filter(|d| d.load(Ordering::Relaxed)).count();
        1 + super::fj::par_extra_others().saturating_sub(done) + self.sub_live.load(Ordering::Relaxed) + chain + self.other.load(Ordering::Relaxed) < self.threads
    }

    pub(crate) fn stopped(&self) -> bool {
        self.stop.load(Ordering::Relaxed)
    }

    pub(crate) fn halt(&self) {
        if !self.stop.swap(true, Ordering::Relaxed) {
            *self.stop_at.lock().unwrap() = Some(Instant::now());
        }
    }

    /// 手伝い: 空きができるまで休む (止めの合図なら戻る)
    pub(crate) fn hold(&self) {
        if self.stopped() || self.room() {
            return;
        }
        let t = Instant::now();
        while !self.stopped() && !self.room() {
            std::thread::sleep(std::time::Duration::from_millis(1));
        }
        self.stat[2].fetch_add(t.elapsed().as_millis() as u64, Ordering::Relaxed);
    }

    pub(crate) fn offer_inc(&self, x: &[f64]) {
        let mut g = self.inc.lock().unwrap();
        g.0 += 1;
        g.1 = Some(Arc::new(x.to_vec()));
    }

    /// 手伝い: 前に見た番号 `ser` より新しい主の暫定解
    pub(crate) fn take_inc(&self, ser: &mut u64) -> Option<Arc<Vec<f64>>> {
        let g = self.inc.lock().unwrap();
        if g.0 == *ser {
            return None;
        }
        *ser = g.0;
        g.1.clone()
    }
}

thread_local! {
    /// 手伝いのスレッドの分け合う状態
    pub(crate) static SH: RefCell<Option<Arc<Shared>>> = const { RefCell::new(None) };
    /// 手伝いのスレッドか (止めの合図で切れた 1 回を ALNS の記録に数えないため)
    static HELPER: Cell<bool> = const { Cell::new(false) };
    /// このスレッドが数えに入っている根の部分問題の数の入れ物 ([`SubLive`])
    static LIVE: RefCell<Option<Arc<AtomicUsize>>> = const { RefCell::new(None) };
}

pub(crate) fn install(sh: Arc<Shared>) {
    HELPER.with(|h| h.set(true));
    SH.with(|s| *s.borrow_mut() = Some(sh));
}

/// 手伝いで、止めの合図が来ているか
pub(crate) fn cut() -> bool {
    HELPER.with(|h| h.get()) && super::zeroside::stopped()
}

/// 落とすと旗を立てる見張り (スレッドの終わりの印)
pub(crate) struct DoneFlag(Arc<AtomicBool>);

impl DoneFlag {
    pub(crate) fn new(f: &Arc<AtomicBool>) -> Self {
        f.store(false, Ordering::Relaxed);
        DoneFlag(f.clone())
    }
}

impl Drop for DoneFlag {
    fn drop(&mut self) {
        self.0.store(true, Ordering::Relaxed);
    }
}

/// 別スレッドの根の部分問題 1 本の数え (作ると 1 足し、落とすと引く)
pub(crate) struct SubLive(Arc<AtomicUsize>);

impl SubLive {
    pub(crate) fn new(c: &Arc<AtomicUsize>) -> Self {
        c.fetch_add(1, Ordering::Relaxed);
        SubLive(c.clone())
    }
    /// 部分問題のスレッドの中で呼ぶ (一時停止の間は数えから外すため、[`while_paused`])
    pub(crate) fn enter(&self) {
        LIVE.with(|l| *l.borrow_mut() = Some(self.0.clone()));
    }
}

impl Drop for SubLive {
    fn drop(&mut self) {
        self.0.fetch_sub(1, Ordering::Relaxed);
    }
}

/// 根の部分問題の一時停止の待ち `f` の間、解いている数から外す (数えていないスレッドではそのまま)
pub(crate) fn while_paused<R>(f: impl FnOnce() -> R) -> R {
    let c = LIVE.with(|l| l.borrow().clone());
    if let Some(c) = &c {
        c.fetch_sub(1, Ordering::Relaxed);
    }
    let r = f();
    if let Some(c) = &c {
        c.fetch_add(1, Ordering::Relaxed);
    }
    r
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 空きの数え: 主と手伝いのほかの本数の和がスレッドの数に届くまで回せ、一時停止した部分問題は数えない
    #[test]
    fn room_counts_live_subproblems() {
        let live = Arc::new(AtomicUsize::new(0));
        let sh = Shared::new(4, live.clone(), Default::default(), None, 1, 5.0, false);
        // 主 1 + LCG 1 + 部分問題 1 = 3 < 4、2 本なら 4
        let a = SubLive::new(&live);
        assert_eq!(live.load(Ordering::Relaxed), 1);
        let b = SubLive::new(&live);
        assert!(!sh.room());
        b.enter();
        assert_eq!(while_paused(|| live.load(Ordering::Relaxed)), 1);
        drop((a, b));
        assert_eq!(live.load(Ordering::Relaxed), 0);
        LIVE.with(|l| *l.borrow_mut() = None);
    }

    /// 暫定解は新しい番号のときだけ渡り、止めの合図で休みから戻る
    #[test]
    fn incumbent_serial_and_stop() {
        let sh = Shared::new(1, Arc::new(AtomicUsize::new(0)), Default::default(), None, 0, 5.0, false);
        let mut ser = 0;
        assert!(sh.take_inc(&mut ser).is_none());
        sh.offer_inc(&[1.0]);
        assert_eq!(sh.take_inc(&mut ser).unwrap()[0], 1.0);
        assert!(sh.take_inc(&mut ser).is_none());
        assert!(!sh.room());
        sh.halt();
        sh.hold();
        assert!(sh.stopped() && sh.stop_at.lock().unwrap().is_some());
    }
}
