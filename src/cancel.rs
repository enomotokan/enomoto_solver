//! 求解の途中打ち切り (同時実行の負けた側を止める) のためのトークン。
//!
//! `RootSolver::Auto` は前処理後の大きな問題を傾き・切片双対二段解法と内点法 + クロスオーバーで同時に解き、
//! 先に結論を出した側を採用する (`simplex::race`)。負けた側を止めるため、各解法の反復ループは
//! [`is_cancelled`] を確かめ、真なら結論なしで戻る (`None` / `NotSolved`)。
//!
//! トークンはスレッドローカルに置く ([`with_token`])。求解の関数の引数 (`LpOptions` など) を変えずに
//! 済み、トークンを持たないスレッド (通常の求解) では常に偽。rayon で作業を別スレッドに分ける箇所
//! (連結成分の並列求解) は [`current`] で取り出したトークンを各タスクで [`with_token`] し直す。
//!
//! LP の制限時間 (`Model.solve(time_limit=...)`) は、トークンとは別にスレッドローカルの期限 ([`with_deadline`]) で
//! 持つ。同時実行はトークンを自分のものに置き換えるので、期限はトークンに載せず、別スレッドに仕事を渡す箇所
//! (同時実行、連結成分の並列求解) で [`deadline`] を取り出して渡し直す。期限を過ぎると [`is_cancelled`] が真になり、
//! 各解法は打ち切りと同じく結論なしで戻る。

use std::cell::{Cell, RefCell};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;
use std::time::Instant;

thread_local! {
    static TOKEN: RefCell<Option<Arc<AtomicBool>>> = const { RefCell::new(None) };
    static DEADLINE: Cell<Option<Instant>> = const { Cell::new(None) };
    static HALT: RefCell<Option<Arc<AtomicBool>>> = const { RefCell::new(None) };
    static HALT_CANCELS: Cell<bool> = const { Cell::new(false) };
    /// 合間の呼び口 ([`with_yield`]、試作 `ENOMOTO_MIP_HYBRID` の `p`): [`is_cancelled`] のたびに呼ぶ (呼び口の中では呼ばない)
    static YIELD: RefCell<Option<Box<dyn FnMut()>>> = const { RefCell::new(None) };
    static YIELD_ON: Cell<bool> = const { Cell::new(false) };
    /// [`with_iter_race`]: 反復の数で勝ち手を決める 2 本の組と、このスレッドの側・始めの反復の手間
    static ITER_RACE: RefCell<Option<(Arc<IterRace>, usize, u64)>> = const { RefCell::new(None) };
    /// [`with_lp_work_cap`]: このスレッドの LP の手間 ([`crate::ticks::lp_work`]) の上限 (値) と、着いたか
    static LP_CAP: Cell<(f64, bool)> = const { Cell::new((f64::INFINITY, false)) };
    /// [`with_meter`]: 手間の計りと、このスレッドの始めの時計。上限があるときだけ `METER_CAP` に止まる時計の値を置く
    static METER: RefCell<Option<Arc<Meter>>> = const { RefCell::new(None) };
    static METER_CAP: Cell<f64> = const { Cell::new(f64::INFINITY) };
}

/// 根の LP の同時実行で、尺度なし (側 0) と尺度つきの写し (側 1) の二段解法を反復の数 (このスレッドの LP の反復の手間
/// [`crate::ticks::LPIT`]) で比べる組 (試作 `ENOMOTO_MIP_ROOTLP_SCALE_RACE`)。少ない反復で結論を出した側が勝ち (同じなら側 0)。
/// 各側は [`is_cancelled`] の中で自分の反復の数を書き、相手が結論を出した反復の数を越えたら止まる。勝ち手は反復の数だけで決まり、
/// 時刻の前後によらない
pub struct IterRace {
    /// 結論を出した反復の数 (出していなければ `u64::MAX`)
    pub done: [std::sync::atomic::AtomicU64; 2],
    /// 相手の反復の数を越えて止まったか
    pub stopped: [AtomicBool; 2],
    /// バトンの形 ([`IterRace::new_baton`]、1 スレッドの順の求解 G5SEQ 用): 同時に動くのは 1 本だけで、反復の数で交代する。
    /// 側 0 は反復の数が `head` に着くまで 1 本で進み、その後は相手より先に出たら譲る (側 1 は追いついたら譲る)
    baton: Option<Baton>,
}

struct Baton {
    head: u64,
    prog: [std::sync::atomic::AtomicU64; 2],
    alive: [AtomicBool; 2],
    turn: std::sync::Mutex<usize>,
    cv: std::sync::Condvar,
    /// 側 0 が一度でも番を譲ったか (譲らずに終われば、側 1 は解かない)
    passed: AtomicBool,
    /// 試作 `ENOMOTO_MIP_G5SEQ_SCALE_CAP` (既定オフ、`=1` で使う。analysis/deep_chromatic_20261203 の 3 節): 両方の側を `head` (G5SEQ の上限) で止める。
    /// 2026-12-04 に candp2 で既定にしたが、2026-12-05 に既定から外した (利用者の判断、analysis/regress_20261205/triptim1.md): triptim1 の 1 スレッドが
    /// 230 秒 → 時間切れ (内点法の頂点の端数 599 本対、上限なしの尺度つきの写しの 2 本)
    /// (どちらも結論を出せなければ内点法に切り替える、尺度の比べのない G5SEQ と同じ形)。今は側 0 に上限がなく、chromaticindex512-7 の
    /// 1 スレッドでは尺度つきの写しが行き詰まった (13888 反復で Error) 後、尺度なしが 45617 反復 (128 秒) まで続いていた
    cap_after_fail: bool,
    /// `ENOMOTO_MIP_G5SEQ_SCALE_CAP=f` (試作、既定では使わない。analysis/regress_20261205/triptim1.md): 上限 `head` を、相手の側が結論なしで
    /// 終わった (Error など) 後だけ掛ける (今の版の chromaticindex512-7 では尺度つきの写しが早く行き詰まらないので、`0` と同じ道になる)。今の `1` は失敗がなくても両方を `head` で止め、triptim1 の 1 スレッドでは尺度なしが 151170 反復・
    /// 206 秒で解いていた根の LP (端数 2 本の頂点) が 22912 反復で止められ、内点法 + クロスオーバーの端数 599 本の頂点に移って 600 秒で解けなくなった
    cap_only_after_fail: bool,
    /// 試作 `ENOMOTO_MIP_G5SEQ_CONT`: 上限 `head` に着いたら止めずに、この組の側 1 に入り (尺度なしと尺度つきの比べの続き全体で側 1)、
    /// 門を開けて内点法 + クロスオーバー (側 0) と手間で交互に進む
    cont: Option<Arc<WorkRace>>,
    /// `ENOMOTO_MIP_G5SEQ_LEAD` (既定で入。2026-12-27 に既定化、analysis/seqlead_20261226。`0`・`off` で前の形): 上限の後は側 1 (尺度つきの写し) を先に進める。側 0 は基底ごと待たせ、
    /// 側 1 の手間が「側 0 が使った手間 + 側 0 の残りの見込み」を越えたら側 0 に戻す。残りの見込みは分からないので使った手間と同じとする
    /// (つまり側 0 の 2 倍まで)。側 0 は側 1 に追いつくまで進んでまた譲る。側 1 が勝つときの側 0 の手間は交互の形を越えない。
    /// 先に結論を出した側を採る (側 1 が先なら、手間の少ない側 0 にその先を続けさせない)
    lead: bool,
}

impl IterRace {
    pub fn new() -> Arc<IterRace> {
        Arc::new(IterRace { done: [std::sync::atomic::AtomicU64::new(u64::MAX), std::sync::atomic::AtomicU64::new(u64::MAX)], stopped: [AtomicBool::new(false), AtomicBool::new(false)], baton: None })
    }

    /// バトンの形。始めは側 0 の番
    pub fn new_baton(head: u64) -> Arc<IterRace> {
        Self::new_baton_cont(head, None)
    }

    /// [`Self::new_baton`] に、上限の後の交互の組 (`ENOMOTO_MIP_G5SEQ_CONT`) を付けた形
    pub fn new_baton_cont(head: u64, cont: Option<Arc<WorkRace>>) -> Arc<IterRace> {
        let b = Baton {
            head,
            prog: [std::sync::atomic::AtomicU64::new(0), std::sync::atomic::AtomicU64::new(0)],
            alive: [AtomicBool::new(true), AtomicBool::new(true)],
            turn: std::sync::Mutex::new(0),
            cv: std::sync::Condvar::new(),
            passed: AtomicBool::new(false),
            cap_after_fail: env_str!("ENOMOTO_MIP_G5SEQ_SCALE_CAP").is_some_and(|v| v != "0" && v != "off"),
            cap_only_after_fail: env_str!("ENOMOTO_MIP_G5SEQ_SCALE_CAP") == Some("f"),
            cont,
            lead: env_str!("ENOMOTO_MIP_G5SEQ_LEAD").is_none_or(|v| v != "0" && v != "off"),
        };
        Arc::new(IterRace { done: [std::sync::atomic::AtomicU64::new(u64::MAX), std::sync::atomic::AtomicU64::new(u64::MAX)], stopped: [AtomicBool::new(false), AtomicBool::new(false)], baton: Some(b) })
    }

    fn over(&self, side: usize, it: u64) -> bool {
        if let Some(b) = &self.baton {
            b.prog[side].store(it, Ordering::Release);
            let o = 1 - side;
            let other_runs = b.alive[o].load(Ordering::Acquire) && self.done[o].load(Ordering::Acquire) == u64::MAX;
            let ahead = if side == 0 { it > b.head.max(b.prog[1].load(Ordering::Acquire)) } else { it >= b.prog[0].load(Ordering::Acquire).saturating_mul(if b.lead { 2 } else { 1 }) };
            if other_runs && ahead {
                if side == 0 {
                    b.passed.store(true, Ordering::Release);
                }
                self.pass_to(o);
                self.wait_turn(side);
            }
            // `ENOMOTO_MIP_G5SEQ_SCALE_CAP`: どちらの側も `head` (G5SEQ の上限) を越えたら止める (番を渡すのはその前)。両方とも結論を出せなければ
            // 呼び出し側 ([`crate::simplex::mip_lp`] の `seq_scale_race`) が内点法 + クロスオーバーに切り替える
            // `f`: 相手の側が結論なしで終わった後だけ (相手がまだ動いているか、結論を出したときは掛けない)
            let other_failed = !b.alive[o].load(Ordering::Acquire) && self.done[o].load(Ordering::Acquire) == u64::MAX;
            // (交互の組は `G5SEQ_CONT` のときだけある。前の形 (`=1`) は上限 `G5SEQ_SCALE_CAP` が立っているときだけ組を作る。`q` は上限によらず作る)
            if let Some(w) = b.cont.as_ref().filter(|w| it > b.head || w.alt.is_some()) {
                // `ENOMOTO_MIP_G5SEQ_CONT`: 止めずに交互の組の側 1 に入り、内点法の門を開ける (`t` の門は [`WorkRace::over`] が手間で開ける)
                join_work_race(w, 1);
                if w.alt.is_none() {
                    w.open();
                }
            } else if b.cap_after_fail && it > b.head && (!b.cap_only_after_fail || other_failed) {
                self.stopped[side].store(true, Ordering::Release);
                return true;
            }
        }
        let o = self.done[1 - side].load(Ordering::Acquire);
        let first_wins = self.baton.as_ref().is_some_and(|b| b.lead) && o != u64::MAX;
        let stop = first_wins || if side == 0 { it > o } else { it >= o };
        if stop {
            self.stopped[side].store(true, Ordering::Release);
        }
        stop
    }

    fn pass_to(&self, side: usize) {
        if let Some(b) = &self.baton {
            *b.turn.lock().unwrap() = side;
            b.cv.notify_all();
        }
    }

    /// バトンの形で、自分の番が来るか、相手が終わる (止まった・結論を出した) まで待つ
    pub fn wait_turn(&self, side: usize) {
        if let Some(b) = &self.baton {
            let o = 1 - side;
            let mut t = b.turn.lock().unwrap();
            while *t != side && b.alive[o].load(Ordering::Acquire) && self.done[o].load(Ordering::Acquire) == u64::MAX && !deadline_passed() {
                t = b.cv.wait_timeout(t, std::time::Duration::from_millis(50)).unwrap().0;
            }
        }
    }

    /// バトンの形で、側 0 が一度でも番を譲ったか (側 1 が解くか)
    pub fn baton_passed(&self) -> bool {
        self.baton.as_ref().is_some_and(|b| b.passed.load(Ordering::Acquire))
    }

    /// バトンの形で、側 0 を解かずに番を譲った印を付けて終える (診断・fuzz 用、側 1 だけが解く)
    pub fn skip_side0(&self) {
        if let Some(b) = &self.baton {
            b.passed.store(true, Ordering::Release);
        }
        self.finish(0);
    }

    /// 側 `side` の求解が終わった (以後は待たない)。相手に番を渡す
    pub fn finish(&self, side: usize) {
        if let Some(b) = &self.baton {
            b.alive[side].store(false, Ordering::Release);
            self.pass_to(1 - side);
        }
    }

}

/// 試作 `ENOMOTO_MIP_G5SEQ_CONT` ([`crate::simplex::mip_lp`] の `solve_seq_ipm_ext`): 2 つの求解 (側 0・側 1、別々のスレッド) を、手間
/// ([`crate::ticks::total_with_ipm`]、決定的) で交互に進め、先に結論を出した側を採る。遅れている側だけが進み、相手の手間を越えたら番を渡す
/// (時刻に依らない)。結論を出した側は [`WorkRace::finish`] で印を付け、相手は次の [`is_cancelled`] で止まる
pub struct WorkRace {
    /// 側ごとの手間の合計 (側に入ったスレッドが自分の手間の増えを足す。1 つの側に複数のスレッドが入れる)
    prog: [AtomicU64; 2],
    alive: [AtomicBool; 2],
    won: [AtomicBool; 2],
    turn: std::sync::Mutex<usize>,
    cv: std::sync::Condvar,
    /// 門: 立つまで側 0 は始めない ([`WorkRace::open`]。G5SEQ の上限に着いたとき)
    gate: AtomicBool,
    /// 試作 `ENOMOTO_MIP_G5SEQ_CONT` の `q` ([`WorkRace::set_grace`]): 相手が結論を出した後も、相手が使ったのと同じ手間だけ続けてよい
    grace: AtomicBool,
    /// `grace` のとき、側ごとの手間の上限 (相手が結論を出した時点の自分の手間 + 相手の手間。それまでは `u64::MAX`)
    limit: [AtomicU64; 2],
    /// [`WorkRace::set_grace_self`]
    grace_self: AtomicBool,
    /// 試作 `ENOMOTO_MIP_G5SEQ_CONT` の `t` ([`WorkRace::new_alt`]): 時計を [`crate::ticks::alt_clock`] にし、門を反復の数でなく側 1 の手間で開け、
    /// 相手の `alt` 倍の手間で番を渡す ([`AltRace`] と同じ規則)
    alt: Option<f64>,
    /// `alt` のとき、側 1 がここまで使うまでは側 0 に番を渡さない (始めは門の値、その後は [`alt_reserve`])
    need: AtomicU64,
}

impl WorkRace {
    /// 始めは側 `first` の番
    pub fn new(first: usize) -> Arc<WorkRace> {
        Arc::new(Self::with(first, None, 0))
    }
    /// 手間で門を開ける形 (`ENOMOTO_MIP_G5SEQ_CONT` の `t`)。側 1 の手間が `gate` に着いたら側 0 を始める
    pub fn new_alt(ratio: f64, gate: u64) -> Arc<WorkRace> {
        Arc::new(Self::with(1, Some(ratio), gate))
    }
    fn with(first: usize, alt: Option<f64>, need: u64) -> WorkRace {
        WorkRace {
            alt,
            need: AtomicU64::new(need),
            prog: [AtomicU64::new(0), AtomicU64::new(0)],
            alive: [AtomicBool::new(true), AtomicBool::new(true)],
            won: [AtomicBool::new(false), AtomicBool::new(false)],
            turn: std::sync::Mutex::new(first),
            cv: std::sync::Condvar::new(),
            gate: AtomicBool::new(false),
            grace: AtomicBool::new(false),
            limit: [AtomicU64::new(u64::MAX), AtomicU64::new(u64::MAX)],
            grace_self: AtomicBool::new(false),
        }
    }
    /// このスレッドの、この組の時計
    fn clock(&self) -> f64 {
        if self.alt.is_some() { crate::ticks::alt_clock() } else { crate::ticks::total_with_ipm() }
    }
    /// 側ごとの手間 (内点法側, 二段解法側。診断)
    pub fn work(&self) -> [u64; 2] {
        [self.prog[0].load(Ordering::Acquire), self.prog[1].load(Ordering::Acquire)]
    }
    /// 試作 `ENOMOTO_MIP_G5SEQ_CONT` の `q`: 先に結論を出した側があっても、負けた側を止めず、勝った側が使ったのと同じ手間だけ
    /// 続けさせる (交互に進めるのと同じ手間の等分で、新しい値は要らない)。負けた側もその間に結論を出せば、持ち主が両方の結果を比べる
    pub fn set_grace(&self) {
        self.grace.store(true, Ordering::Release);
    }
    /// 試作 `ENOMOTO_MIP_G5SEQ_CONT` の `w` (`q` と使う): 猶予を「勝った側の手間」ではなく「負けた側がそれまでに使った手間」だけにする
    /// (負けた側の手間が倍になるまで)
    pub fn set_grace_self(&self) {
        self.grace.store(true, Ordering::Release);
        self.grace_self.store(true, Ordering::Release);
    }
    /// 門を開ける (側 0 が始められる)
    pub fn open(&self) {
        if !self.gate.swap(true, Ordering::AcqRel) {
            let _g = self.turn.lock().unwrap();
            self.cv.notify_all();
        }
    }
    /// 門が開くか、側 1 が終わるまで待つ。開いたなら真
    pub fn wait_gate(&self) -> bool {
        let mut t = self.turn.lock().unwrap();
        while !self.gate.load(Ordering::Acquire) && self.alive[1].load(Ordering::Acquire) && !deadline_passed() {
            t = self.cv.wait_timeout(t, std::time::Duration::from_millis(50)).unwrap().0;
        }
        drop(t);
        self.gate.load(Ordering::Acquire)
    }
    /// 側 `side` が結論を出したか
    pub fn won(&self, side: usize) -> bool {
        self.won[side].load(Ordering::Acquire)
    }
    fn wait_turn(&self, side: usize) {
        let o = 1 - side;
        let mut t = self.turn.lock().unwrap();
        while *t != side && self.alive[o].load(Ordering::Acquire) && !self.won[o].load(Ordering::Acquire) && !deadline_passed() {
            t = self.cv.wait_timeout(t, std::time::Duration::from_millis(50)).unwrap().0;
        }
    }
    fn pass_to(&self, side: usize) {
        *self.turn.lock().unwrap() = side;
        self.cv.notify_all();
    }
    /// 側 `side` の手間が `w`。相手が結論を出していれば止める (真)。相手がまだ動いていて、こちらが相手の手間を越えたら番を渡して待つ
    fn over(&self, side: usize, dw: u64) -> bool {
        let o = 1 - side;
        let w = self.prog[side].fetch_add(dw, Ordering::AcqRel) + dw;
        // 相手が結論を出していれば止める。`grace` (`q`) なら猶予の上限までは続ける (待っている間に相手が勝ったときも同じ。
        // 前は待ちから戻ったところで猶予を見ずに止めていたので、そのとき待っていたスレッドだけが `Error` で止まっていた)
        // `t` (`alt`) では、二段解法 (側 1) が勝ったら内点法 (側 0) はすぐ止める: 二段解法が先なら内点法の頂点は使わないので、猶予は無駄になる
        // (`q` だけの形では rail01 の終わりの 12.5 秒がこの待ち)
        let stop_now = |me: &Self| {
            me.won[o].load(Ordering::Acquire) && (!me.grace.load(Ordering::Acquire) || (side == 0 && me.alt.is_some()) || w > me.limit[side].load(Ordering::Acquire))
        };
        if self.won[o].load(Ordering::Acquire) {
            return stop_now(self);
        }
        let lim = self.prog[o].load(Ordering::Acquire);
        let lim = match self.alt {
            Some(k) if side == 1 => ((k * lim as f64) as u64).max(self.need.load(Ordering::Acquire)),
            Some(k) => (k * lim as f64) as u64,
            None => lim,
        };
        if self.alive[o].load(Ordering::Acquire) && w > lim {
            if self.alt.is_some() && side == 1 {
                self.open();
            }
            self.pass_to(o);
            self.wait_turn(side);
        }
        stop_now(self)
    }
    /// 側 `side` が終わった (`concluded` なら結論を出した)。相手に番を渡す
    pub fn finish(&self, side: usize, concluded: bool) {
        if concluded && !self.won[1 - side].load(Ordering::Acquire) {
            if self.grace.load(Ordering::Acquire) {
                let o = 1 - side;
                let add = if self.grace_self.load(Ordering::Acquire) { self.prog[o].load(Ordering::Acquire) } else { self.prog[side].load(Ordering::Acquire) };
                let lim = self.prog[o].load(Ordering::Acquire).saturating_add(add);
                self.limit[o].store(lim, Ordering::Release);
            }
            self.won[side].store(true, Ordering::Release);
        }
        self.alive[side].store(false, Ordering::Release);
        self.pass_to(1 - side);
    }
}

thread_local! {
    /// (組, 側, このスレッドの最後に数えた手間)
    static WORK_RACE: std::cell::RefCell<Option<(Arc<WorkRace>, usize, f64)>> = const { std::cell::RefCell::new(None) };
}

/// `f` を組 `r` の側 `side` として、このスレッドで解く (始める前に番を待つ)。終わったら `concluded(&結果)` で結論の印を付けて番を渡す
pub fn with_work_race<R>(r: Arc<WorkRace>, side: usize, f: impl FnOnce() -> R, concluded: impl FnOnce(&R) -> bool) -> R {
    r.wait_turn(side);
    let prev = WORK_RACE.with(|t| t.borrow_mut().replace((r.clone(), side, r.clock())));
    // `t`: 双対の押し出しの壁時計の上限を外す ([`alt_on`])
    let on = ALT_ON.with(|o| o.replace(o.get() || r.alt.is_some()));
    let out = f();
    ALT_ON.with(|o| o.set(on));
    WORK_RACE.with(|t| *t.borrow_mut() = prev);
    r.finish(side, concluded(&out));
    out
}

/// このスレッドを組 `r` の側 `side` に入れる (すでに入っていれば何もしない)。抜けるのは [`leave_work_race`]。終わりの印は持ち主が
/// [`WorkRace::finish`] で付ける (1 つの側に複数のスレッドが入るとき)
pub fn join_work_race(r: &Arc<WorkRace>, side: usize) {
    WORK_RACE.with(|t| {
        let mut g = t.borrow_mut();
        if g.is_none() {
            if r.alt.is_some() {
                crate::ticks::set_alt_shadow(true);
            }
            *g = Some((r.clone(), side, r.clock()));
        }
    });
}

/// [`join_work_race`] で入った組から抜ける
pub fn leave_work_race() {
    crate::ticks::set_alt_shadow(false);
    WORK_RACE.with(|t| *t.borrow_mut() = None);
}

#[inline]
fn work_race_over() -> bool {
    WORK_RACE.with(|t| {
        let mut g = t.borrow_mut();
        let Some((r, side, last)) = g.as_mut() else { return false };
        let now = r.clock();
        let dw = (now - *last).max(0.0) as u64;
        *last = now;
        let (r, side) = (r.clone(), *side);
        drop(g);
        r.over(side, dw)
    })
}

/// `ENOMOTO_LP_ALT1T` (`simplex::race::solve_alternate`): 1 スレッドの LP で、内点法 + クロスオーバー (側 0) と二段解法 (側 1) を、手間
/// ([`crate::ticks::alt_clock`]、決定的) で交互に進める組。同時に動くのは片方だけで、時刻に依らない。[`WorkRace`] との違い:
/// - 側 0 のスレッドは、側 1 の手間が `gate` に着くまで作らない (着かない小さい LP は、二段解法だけのときと同じ道筋・同じ費用)
/// - 側 0 は KKT 系の記号分解が済んで手間の見込みが出たら [`alt_reserve`] で申し出て、側 1 の手間がその見込みに着くまで待つ
/// - 番を渡すのは相手の `ratio` 倍の手間になったとき (倍々なので、切り替えの数は手間の対数)
pub struct AltRace {
    prog: [AtomicU64; 2],
    /// 側 1 がここまで使うまでは側 0 に番を渡さない ([`alt_reserve`])
    need: AtomicU64,
    alive: [AtomicBool; 2],
    won: [AtomicBool; 2],
    turn: std::sync::Mutex<usize>,
    cv: std::sync::Condvar,
    ratio: f64,
    /// 番を渡した数 (診断)
    pub switches: AtomicU64,
    /// 番を持っていた時間 (内点法側, 二段解法側。ナノ秒、診断だけで道筋には使わない) と、今の番の始まり
    pub nanos: [AtomicU64; 2],
    since: std::sync::Mutex<Instant>,
}

impl AltRace {
    pub fn new(ratio: f64) -> Arc<AltRace> {
        Arc::new(AltRace {
            prog: [AtomicU64::new(0), AtomicU64::new(0)],
            need: AtomicU64::new(0),
            alive: [AtomicBool::new(false), AtomicBool::new(true)],
            won: [AtomicBool::new(false), AtomicBool::new(false)],
            turn: std::sync::Mutex::new(1),
            cv: std::sync::Condvar::new(),
            ratio,
            switches: AtomicU64::new(0),
            nanos: [AtomicU64::new(0), AtomicU64::new(0)],
            since: std::sync::Mutex::new(Instant::now()),
        })
    }
    /// 側ごとの手間 (内点法側, 二段解法側)
    pub fn work(&self) -> [u64; 2] {
        [self.prog[0].load(Ordering::Acquire), self.prog[1].load(Ordering::Acquire)]
    }
    fn wait_turn(&self, side: usize) {
        let o = 1 - side;
        let mut t = self.turn.lock().unwrap();
        while *t != side && self.alive[o].load(Ordering::Acquire) && !self.won[o].load(Ordering::Acquire) && !deadline_passed() {
            t = self.cv.wait_timeout(t, std::time::Duration::from_millis(50)).unwrap().0;
        }
    }
    fn pass_to(&self, side: usize) {
        self.switches.fetch_add(1, Ordering::Relaxed);
        let mut t = self.turn.lock().unwrap();
        let now = Instant::now();
        let from = std::mem::replace(&mut *self.since.lock().unwrap(), now);
        self.nanos[*t].fetch_add(now.saturating_duration_since(from).as_nanos() as u64, Ordering::Relaxed);
        *t = side;
        drop(t);
        self.cv.notify_all();
    }
    /// 側 `side` が終わった (`concluded` なら結論を出した)。相手に番を渡す
    pub fn finish(&self, side: usize, concluded: bool) {
        if concluded && !self.won[1 - side].load(Ordering::Acquire) {
            self.won[side].store(true, Ordering::Release);
        }
        self.alive[side].store(false, Ordering::Release);
        self.pass_to(1 - side);
    }
}

struct AltSide {
    r: Arc<AltRace>,
    side: usize,
    last: f64,
    /// 側 1 だけ: (側 0 を始める手間, 側 0 のスレッドを作る口)
    start: Option<(u64, Box<dyn FnOnce()>)>,
}

thread_local! {
    static ALT: RefCell<Option<AltSide>> = const { RefCell::new(None) };
    static ALT_ON: Cell<bool> = const { Cell::new(false) };
}

/// `f` を組 `r` の側 `side` として、このスレッドで解く (側 0 は番を待ってから始める)。`start` は側 1 の手間が `.0` に着いたときに 1 度だけ呼ぶ
pub fn with_alt<R>(r: &Arc<AltRace>, side: usize, start: Option<(u64, Box<dyn FnOnce()>)>, f: impl FnOnce() -> R, concluded: impl FnOnce(&R) -> bool) -> R {
    if side == 0 {
        r.wait_turn(0);
    }
    let prev = ALT.with(|t| t.borrow_mut().replace(AltSide { r: r.clone(), side, last: crate::ticks::alt_clock(), start }));
    let on = ALT_ON.with(|o| o.replace(true));
    let tk = crate::ticks::set_alt_ticks(true);
    // 途中で panic しても、相手が待ち続けないように終わりの印を付ける
    struct End<'a>(&'a AltRace, usize, bool, Option<AltSide>, bool, bool);
    impl Drop for End<'_> {
        fn drop(&mut self) {
            ALT_ON.with(|o| o.set(self.2));
            crate::ticks::set_alt_ticks(self.5);
            ALT.with(|t| *t.borrow_mut() = self.3.take());
            self.0.finish(self.1, self.4);
        }
    }
    let mut end = End(r, side, on, prev, false, tk);
    let out = f();
    end.4 = concluded(&out);
    drop(end);
    out
}

/// 途中で止められない仕事 (種類 `k` の量 `n`、[`crate::ticks::ipmc`]) を始める前に、数えて、その分まで側 1 が進むのを待つ
pub fn alt_chunk(k: usize, n: f64) {
    alt_reserve(crate::ticks::ic_weights()[k] * n);
    crate::ticks::ipmc(k, n);
}

/// 内点法側 (側 0) が、これからの手間の見込み `work` を申し出る: 側 1 の手間が、ここまでの内点法側の手間 + `work` に着くまで番を渡して待つ
pub fn alt_reserve(work: f64) {
    if !ALT_ON.with(|o| o.get()) {
        return;
    }
    if let Some(r) = WORK_RACE.with(|t| t.borrow().as_ref().filter(|a| a.1 == 0 && a.0.alt.is_some()).map(|a| a.0.clone())) {
        work_race_over();
        let need = r.prog[0].load(Ordering::Acquire) + work.max(0.0) as u64;
        r.need.store(need, Ordering::Release);
        if r.alive[1].load(Ordering::Acquire) && !r.won[1].load(Ordering::Acquire) && r.prog[1].load(Ordering::Acquire) < need {
            r.pass_to(1);
            r.wait_turn(0);
        }
        return;
    }
    let Some(r) = ALT.with(|t| t.borrow().as_ref().filter(|a| a.side == 0).map(|a| a.r.clone())) else { return };
    alt_step();
    let need = r.prog[0].load(Ordering::Acquire) + work.max(0.0) as u64;
    r.need.store(need, Ordering::Release);
    if r.alive[1].load(Ordering::Acquire) && !r.won[1].load(Ordering::Acquire) && r.prog[1].load(Ordering::Acquire) < need {
        r.pass_to(1);
        r.wait_turn(0);
    }
}

/// このスレッドが 1 スレッドの交互の片側か
pub fn alt_on() -> bool {
    ALT_ON.with(|o| o.get())
}

#[inline]
fn alt_over() -> bool {
    ALT_ON.with(|o| o.get()) && alt_step()
}

fn alt_step() -> bool {
    let (r, side, w, start) = {
        let now = crate::ticks::alt_clock();
        let Some((r, side, dw, start)) = ALT.with(|t| {
            let mut g = t.borrow_mut();
            let a = g.as_mut()?;
            let dw = (now - a.last).max(0.0) as u64;
            a.last = now;
            let w = a.r.prog[a.side].load(Ordering::Acquire) + dw;
            let go = a.start.as_ref().is_some_and(|(gate, _)| w >= *gate);
            Some((a.r.clone(), a.side, dw, if go { a.start.take() } else { None }))
        }) else {
            return false;
        };
        let w = r.prog[side].fetch_add(dw, Ordering::AcqRel) + dw;
        (r, side, w, start)
    };
    let o = 1 - side;
    if let Some((_, f)) = start {
        r.alive[0].store(true, Ordering::Release);
        r.pass_to(0);
        f();
        r.wait_turn(side);
    } else if !r.won[o].load(Ordering::Acquire) && r.alive[o].load(Ordering::Acquire) {
        let mut lim = r.ratio * r.prog[o].load(Ordering::Acquire) as f64;
        if side == 1 {
            lim = lim.max(r.need.load(Ordering::Acquire) as f64);
        }
        if w as f64 > lim {
            r.pass_to(o);
            r.wait_turn(side);
        }
    }
    r.won[o].load(Ordering::Acquire)
}

/// `f` を、このスレッドの LP の手間が今から `cap` 増えたら止める形 ([`is_cancelled`]) で解く。返すのは `f` の結果と、上限に着いて止めたか。
/// 手間は決定的な時計なので、止まる所は時刻によらない (試作 `ENOMOTO_MIP_ROOTLP_CRASH=t`)
pub fn with_lp_work_cap<R>(cap: f64, f: impl FnOnce() -> R) -> (R, bool) {
    let prev = LP_CAP.with(|c| c.replace((crate::ticks::lp_work() + cap, false)));
    let out = f();
    (out, LP_CAP.with(|c| c.replace(prev)).1)
}

#[inline]
fn lp_cap_over() -> bool {
    LP_CAP.with(|c| {
        let (cap, hit) = c.get();
        if !hit && cap.is_finite() && crate::ticks::lp_work() >= cap {
            c.set((cap, true));
        }
        c.get().1
    })
}

/// 1 回の求解の手間 (決定的な時計 [`crate::ticks::alt_clock`]) の計りと上限。同時実行では側ごとのスレッドが自分の手間を測り、
/// いちばん多く使ったスレッドの手間を残す。上限も側ごとに効く (締めた解き直し [`crate::simplex::lpcheck`])
pub struct Meter {
    cap: f64,
    used: AtomicU64,
}

impl Meter {
    pub fn new(cap: f64) -> Arc<Meter> {
        Arc::new(Meter { cap, used: AtomicU64::new(0) })
    }
    /// 終わったスレッドの中で、いちばん多く使った手間
    pub fn used(&self) -> f64 {
        self.used.load(Ordering::Acquire) as f64
    }
}

/// 今のスレッドの計り (同時実行のスレッドへ渡す)
pub fn meter() -> Option<Arc<Meter>> {
    METER.with(|m| m.borrow().clone())
}

/// `f` の間、このスレッドの手間を `m` で測り、上限に着いたら止める ([`is_cancelled`])。`None` なら何もしない
pub fn with_meter<R>(m: Option<Arc<Meter>>, f: impl FnOnce() -> R) -> R {
    let Some(m) = m else { return f() };
    let t0 = crate::ticks::alt_clock();
    let prev = METER.with(|c| c.borrow_mut().replace(m.clone()));
    let prev_cap = METER_CAP.with(|c| c.replace(t0 + m.cap));
    let out = f();
    METER_CAP.with(|c| c.set(prev_cap));
    METER.with(|c| *c.borrow_mut() = prev);
    m.used.fetch_max((crate::ticks::alt_clock() - t0).max(0.0) as u64, Ordering::AcqRel);
    out
}

#[inline]
fn meter_over() -> bool {
    METER_CAP.with(|c| c.get().is_finite() && crate::ticks::alt_clock() >= c.get())
}

/// このスレッドの反復の手間の数え (始めからの差)
fn lpit() -> u64 {
    crate::ticks::raw_one(crate::ticks::LPIT)
}

/// `f` を組 `r` の側 `side` として解く。返すのは `f` の結果と、その間の反復の数。`concluded(&結果)` が真で、相手に止められていなければ、
/// 結論を出した反復の数 (`done`) を番を渡す前に書く。前は呼び手が戻った後に書いていて、番を受けた相手がそれより先に次の確認をすると、
/// 余分に反復していた (1 スレッドの G5SEQ で根の LP の反復と手間が走るたびに変わり、mas76 の木が 80439 と 111117 ノードに割れていた。
/// analysis/memtree_20261224 の 5.12 節)
pub fn with_iter_race<R>(r: Arc<IterRace>, side: usize, f: impl FnOnce() -> R, concluded: impl FnOnce(&R) -> bool) -> (R, u64) {
    let base = lpit();
    let prev = ITER_RACE.with(|t| std::mem::replace(&mut *t.borrow_mut(), Some((r.clone(), side, base))));
    let out = f();
    ITER_RACE.with(|t| *t.borrow_mut() = prev);
    let its = lpit().wrapping_sub(base);
    if concluded(&out) && !r.stopped[side].load(Ordering::Acquire) {
        r.done[side].store(its, Ordering::Release);
    }
    r.finish(side);
    (out, its)
}

#[inline]
fn iter_race_over() -> bool {
    ITER_RACE.with(|t| t.borrow().as_ref().is_some_and(|(r, side, base)| r.over(*side, lpit().wrapping_sub(*base))))
}

/// 試作 `ENOMOTO_MIP_SUBMIP_HALT` (analysis/timedep_20261114.md の 9 節): 別スレッドに仕事を渡す箇所で、止める合図 ([`with_halt`]) と
/// それを [`is_cancelled`] に含めるか ([`set_halt_cancels`]) を引き継ぐ。2 つ目は試作 `ENOMOTO_LU_TINY_ROOT` の印 ([`Inherit::run`] だけが引き継ぐ)。既定 (環境変数なし) では何も引き継がない。
#[derive(Clone, Default)]
pub struct Inherit(Option<(Arc<AtomicBool>, bool)>, bool, u64);

///
/// **cand1118 (2026-11-16、analysis/treeclose_20261114.md 9.51 節) で既定にした: 値 `1`。`0`・`off` で 0.1.7 までの動き (使わない)。** (`ENOMOTO_MIP_SUBMIP_HALT`)
fn inherit_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| std::env::var("ENOMOTO_MIP_SUBMIP_HALT").map_or(true, |v| !v.is_empty() && v != "0" && v != "off"))
}

/// `ENOMOTO_MIP_SUBMIP_HALT` のときだけ、このスレッドの止める合図 ([`halted`]) を返す (既定では常に偽。期限しか見ない計算に足す確認)。
#[inline]
pub fn halt_requested() -> bool {
    inherit_on() && halted()
}

/// 今のスレッドの止める合図を取り出す (別スレッドで [`Inherit::run`] する)。
pub fn inherit() -> Inherit {
    let tr = crate::simplex::lu::tiny_root();
    // 求解の番号 ([`crate::solve_id`]) も写す
    let id = crate::solve_id::own();
    if !inherit_on() {
        return Inherit(None, tr, id);
    }
    Inherit(HALT.with(|h| h.borrow().clone()).map(|a| (a, HALT_CANCELS.with(|c| c.get()))), tr, id)
}

impl Inherit {
    /// 取り出した止める合図をこのスレッドに置いて `f` を実行し、元に戻す。
    pub fn run<R>(self, f: impl FnOnce() -> R) -> R {
        let _tr = crate::simplex::lu::TinyRoot::put(self.1);
        let id = self.2;
        let f = || crate::solve_id::with(id, f);
        match self.0 {
            None => f(),
            Some((a, c)) => {
                let prev = HALT_CANCELS.with(|h| h.replace(c));
                let r = with_halt(Some(a), f);
                HALT_CANCELS.with(|h| h.set(prev));
                r
            }
        }
    }
    /// 取り出した止める合図をこのスレッドに置いたままにする (戻さない。終わりまでこの仕事だけをするスレッドの頭で使う)。
    pub fn install(self) {
        crate::solve_id::install(self.2);
        if let Some((a, c)) = self.0 {
            HALT.with(|h| *h.borrow_mut() = Some(a));
            HALT_CANCELS.with(|h| h.set(c));
        }
    }
    /// 止める合図 (なければ `None`)。
    pub fn flag(&self) -> Option<Arc<AtomicBool>> {
        self.0.as_ref().map(|(a, _)| a.clone())
    }
}

/// メモリの見張り (`ENOMOTO_MIP_MEMCAP`) が、使えるメモリを使い切る前に求解を終わらせる合図。どのスレッドの計算も「期限に達した」と
/// 同じに扱い ([`halted`]・[`deadline_passed`])、外側の求解は暫定解と下界を持って返る (analysis/memtree_20261224 の 5.18 節)
static MEM_HALT: AtomicBool = AtomicBool::new(false);

/// [`MEM_HALT`] が立っているか
#[inline]
pub fn mem_halted() -> bool {
    MEM_HALT.load(Ordering::Relaxed)
}

/// [`MEM_HALT`] を置く (見張りが立て、外側の求解の始めと終わりに戻す)
pub fn set_mem_halt(v: bool) {
    MEM_HALT.store(v, Ordering::Relaxed);
}

/// このスレッドの「止める合図」が立ったか ([`with_halt`])。MIP の LP の反復の確認 (`slope_intercept_dual::ext_check`) が
/// 期限に達したのと同じに扱う (状態は `TimeLimit`)。トークン ([`is_cancelled`]) と違い、同時実行の負けの扱いにはならない。
#[inline]
pub fn halted() -> bool {
    mem_halted() || crate::mip::zeroside::stopped() || HALT.with(|h| h.borrow().as_ref().is_some_and(|a| a.load(Ordering::Relaxed)))
}

/// `flag` をこのスレッドの止める合図にして `f` を実行し、元に戻す (木の探索の従のスレッドが主の止める合図を LP にも伝えるのに使う)。
pub fn with_halt<R>(flag: Option<Arc<AtomicBool>>, f: impl FnOnce() -> R) -> R {
    let prev = HALT.with(|h| std::mem::replace(&mut *h.borrow_mut(), flag));
    let r = f();
    HALT.with(|h| *h.borrow_mut() = prev);
    r
}

/// `flag` をこのスレッドの止める合図に置いたままにし、内点法・クロスオーバーなども止める合図で止まるようにする ([`set_halt_cancels`])。
/// 戻さないので、終わりまでその仕事だけをするスレッドの頭で使う (LCG の専用のスレッド、`ENOMOTO_MIP_LCGHALT`)
pub fn install_halt(flag: Arc<AtomicBool>) {
    HALT.with(|h| *h.borrow_mut() = Some(flag));
    HALT_CANCELS.with(|h| h.set(true));
}

/// このスレッドの求解が打ち切りを求められているか (トークンが立った、または期限を過ぎた)。
#[inline]
pub fn is_cancelled() -> bool {
    if YIELD_ON.with(|y| y.get()) {
        run_yield();
    }
    // 試作 `ENOMOTO_MIP_SUMCUT` ([`crate::mip::sumcut`]) の子: 許された手間で待つ
    if crate::mip::sumcut::lossless() && crate::mip::sumcut::pause() {
        return true;
    }
    // `ENOMOTO_MIP_ZEROSIDE` ([`crate::mip::zeroside`]): 同じ形の番の受け渡し
    if crate::mip::zeroside::turn_on() {
        crate::mip::zeroside::turn();
    } else if crate::mip::zeroside::child_on() && crate::mip::zeroside::pause() {
        return true;
    }
    TOKEN.with(|t| t.borrow().as_ref().is_some_and(|a| a.load(Ordering::Relaxed))) || deadline_passed() || (HALT_CANCELS.with(|h| h.get()) && halted()) || lp_cap_over() || meter_over() || iter_race_over() || work_race_over() || alt_over()
}

/// 合間の呼び口を止めておく見張り ([`suspend_yield`])
pub struct YieldSuspend(bool);

/// このスレッドの合間の呼び口を、見張りを捨てるまで止める (入れ子のサブ MIP の求解の中では呼ばない: サブ MIP の時間の上限を
/// 副の流れが食わないように)
pub fn suspend_yield() -> YieldSuspend {
    YieldSuspend(YIELD_ON.with(|y| y.replace(false)))
}

impl Drop for YieldSuspend {
    fn drop(&mut self) {
        let prev = self.0;
        YIELD_ON.with(|y| y.set(prev));
    }
}

/// 合間の呼び口があれば呼ぶ ([`is_cancelled`] を通らない所 (前処理の止める合図の確かめ) から)
#[inline]
pub fn poll_yield() {
    if YIELD_ON.with(|y| y.get()) {
        run_yield();
    }
}

#[cold]
fn run_yield() {
    // 呼び口の中で is_cancelled が呼ばれても入れ子にしない
    YIELD_ON.with(|y| y.set(false));
    let h = YIELD.with(|y| y.borrow_mut().take());
    if let Some(mut h) = h {
        h();
        YIELD.with(|y| *y.borrow_mut() = Some(h));
        YIELD_ON.with(|y| y.set(true));
    }
}

/// `hook` をこのスレッドの合間の呼び口にして `f` を実行し、元に戻す (試作 `ENOMOTO_MIP_HYBRID` の `p`: 1 スレッドの根の LP の反復の合間に
/// 局所探索を時分けで回す)。呼び口は [`is_cancelled`] のたびに呼ばれるので、軽く判定して多くは何もせず戻ること
pub fn with_yield<R>(hook: Box<dyn FnMut()>, f: impl FnOnce() -> R) -> R {
    let prev = YIELD.with(|y| y.borrow_mut().replace(hook));
    let prev_on = YIELD_ON.with(|y| y.replace(true));
    let r = f();
    YIELD.with(|y| *y.borrow_mut() = prev);
    YIELD_ON.with(|y| y.set(prev_on));
    r
}

/// このスレッドで、止める合図 ([`halted`]) を [`is_cancelled`] にも含めるか (既定は含めない)。トークンや期限しか見ない計算
/// (内点法・クロスオーバー・根の LP の救済) も止める合図で止まる。別スレッドのサブ MIP (`ENOMOTO_MIP_SUBMIP_HALT`) が自分のスレッドで立てる。
pub fn set_halt_cancels(on: bool) {
    HALT_CANCELS.with(|h| h.set(on));
}

/// このスレッドの期限 (なければ `None`)。
pub fn deadline() -> Option<Instant> {
    DEADLINE.with(|d| d.get())
}

/// このスレッドの期限を過ぎたか。
#[inline]
pub fn deadline_passed() -> bool {
    mem_halted() || deadline().is_some_and(|d| Instant::now() >= d)
}

/// `deadline` (今の期限より早ければ) をこのスレッドの期限にして `f` を実行し、元に戻す。
pub fn with_deadline<R>(deadline: Option<Instant>, f: impl FnOnce() -> R) -> R {
    let prev = DEADLINE.with(|d| d.get());
    let new = match (prev, deadline) {
        (Some(a), Some(b)) => Some(a.min(b)),
        (a, b) => a.or(b),
    };
    DEADLINE.with(|d| d.set(new));
    let r = f();
    DEADLINE.with(|d| d.set(prev));
    r
}

/// このスレッドのトークン (なければ `None`)。
pub fn current() -> Option<Arc<AtomicBool>> {
    TOKEN.with(|t| t.borrow().clone())
}

/// `token` をこのスレッドのトークンにして `f` を実行し、元に戻す。
pub fn with_token<R>(token: Option<Arc<AtomicBool>>, f: impl FnOnce() -> R) -> R {
    let prev = TOKEN.with(|t| std::mem::replace(&mut *t.borrow_mut(), token));
    let r = f();
    TOKEN.with(|t| *t.borrow_mut() = prev);
    r
}

// ---- 同時実行で二段解法から内点法へ渡す、元の問題の最適値の下界 ----
//
// 二段解法は段階 B (双対実行可能) の間、今の基底の双対 `y` から元の問題の最適値の厳密な下界
// `L(y) = b·y + Σ_j min_{l_j <= x_j <= u_j} (c - A^T y)_j x_j` を計算して共有の値に書き (大きくなったときだけ)、
// 内点法は自分の主目的値とこの下界の差 (真の双対ギャップの上界) でクロスオーバーに渡す時期を決める。
// 値は `f64` のビットで持つ (`-inf` は未設定)。どの問題の下界か (列数・行数) を一緒に持ち、別の形の問題
// (連結成分ごと、双対化した問題など) を解いている間は書かない。

use std::sync::atomic::AtomicU64;

/// 共有の下界と、その対象の問題の (列数, 行数)。
#[derive(Clone)]
pub struct SharedBound {
    pub value: Arc<AtomicU64>,
    pub n_total: usize,
    pub n_rows: usize,
}

impl SharedBound {
    pub fn new(n_total: usize, n_rows: usize) -> Self {
        SharedBound { value: Arc::new(AtomicU64::new(f64::NEG_INFINITY.to_bits())), n_total, n_rows }
    }

    /// 今の下界 (未設定なら `-inf`)。
    pub fn get(&self) -> f64 {
        f64::from_bits(self.value.load(Ordering::Relaxed))
    }

    /// `v` が今の下界より大きければ書く。
    pub fn raise(&self, v: f64) {
        if !v.is_finite() {
            return;
        }
        let mut cur = self.value.load(Ordering::Relaxed);
        while v > f64::from_bits(cur) {
            match self.value.compare_exchange_weak(cur, v.to_bits(), Ordering::Relaxed, Ordering::Relaxed) {
                Ok(_) => break,
                Err(c) => cur = c,
            }
        }
    }
}

thread_local! {
    static BOUND: RefCell<Option<SharedBound>> = const { RefCell::new(None) };
}

/// このスレッドの共有の下界 (なければ `None`)。
pub fn bound() -> Option<SharedBound> {
    BOUND.with(|b| b.borrow().clone())
}

/// `bound` をこのスレッドの共有の下界にして `f` を実行し、元に戻す。
pub fn with_bound<R>(bound: Option<SharedBound>, f: impl FnOnce() -> R) -> R {
    let prev = BOUND.with(|b| std::mem::replace(&mut *b.borrow_mut(), bound));
    let r = f();
    BOUND.with(|b| *b.borrow_mut() = prev);
    r
}

/// 秒 `secs` の `Duration`。[0, 1e6] 秒に押さえる (負・NaN は 0、無限・大きすぎる値は 1e6 秒)。
/// `Duration::from_secs_f64` は負・NaN・無限・大きすぎる値で落ちるので、時間の上限から期限を作るときはこれを使う
pub fn secs(secs: f64) -> std::time::Duration {
    std::time::Duration::from_secs_f64(if secs > 0.0 { secs.min(1e6) } else { 0.0 })
}

#[cfg(test)]
mod tests {
    use super::*;

    /// バトンの組で側 1 が先に結論を出したとき、側 0 が止まる反復の数が毎回同じ (番を渡す前に結論の印を書く)
    #[test]
    fn baton_race_stops_the_loser_at_the_same_iteration() {
        for _ in 0..2000 {
            let r = IterRace::new_baton(10);
            let r1 = r.clone();
            let h = std::thread::spawn(move || {
                r1.wait_turn(1);
                with_iter_race(
                    r1.clone(),
                    1,
                    || {
                        for _ in 0..5 {
                            crate::ticks::add(crate::ticks::LPIT, 1);
                            assert!(!is_cancelled());
                        }
                    },
                    |_| true,
                )
                .1
            });
            let run = || {
                let mut k = 0u64;
                while k < 100_000 && !is_cancelled() {
                    crate::ticks::add(crate::ticks::LPIT, 1);
                    k += 1;
                }
                k
            };
            let (k, _) = with_iter_race(r.clone(), 0, run, |_| false);
            assert_eq!(h.join().unwrap(), 5);
            assert_eq!(k, 11);
        }
    }
}
