//! 試作 `ENOMOTO_MIP_RBAL` (既定は切、2026-12-21、analysis/roottime_20261221 の 5 節 ①・②): 根の段の手間の釣り合い。
//! 値の文字: `h` 根の発見法の枠、`c` 根のカットの止め方。`1` は両方。手間はこのスレッドの決定的な手間 ([`crate::ticks::total`])。
//! 外側の求解の主のスレッドだけで使う (サブ MIP・写しでは使わない)。累計は再スタートをまたいで引き継ぐ (外側の求解の始めで 0 に戻す)。
//!
//! - `h` (①): 根の発見法 (軽い丸めの類を除く) が使ってよい手間を、界の手間 (最初の根では求解の始めから、再スタートの後は根の LP の始めから、
//!   発見法の始めまで: 前処理・根の LP・カット) と
//!   同じだけにする。暫定解を良くした発見法の手間は払い戻す (枠から引かない)。空振りが続けば枠を使い切って止まる。
//!   HiGHS は発見法の LP 反復を全体の 5% + 1 万反復までにする (`moreHeuristicsAllowed`) が、割合を決め打ちせず、界に使った手間と
//!   同じだけ (ski-rental の釣り合い: 発見法の手間が界の手間を越えたら、その先は界の側に回す) を枠にする。
//!   `h` の間は ROOTCAP の時間の枠 (`ENOMOTO_MIP_ROOTCAP` の `h`) を置かない。
//! - `c` (②、2026-12-21 の 3 版): 根のカットのラウンドごとに、閉じたギャップの割合 (伸び ÷ ラウンドの前のギャップ。ギャップは
//!   打ち切り値 − 下界) と、手間を増やした割合 (ラウンドの手間 ÷ それまでの手間の合計。合計はこのスレッドの始めから、前処理を含む) を比べる。
//!   閉じた割合が増やした割合以上のラウンドは停滞と数えない (手間を x% 増やすならギャップを x% 以上閉じる、の釣り合い)。下回るラウンドが続き、
//!   その手間の和が続き始める前の手間の合計を越えたら止める (損益分岐)。暫定解がない間は何もしない (今までの止め方に任せる)。
//!   1・2 版の「伸び ÷ 手間をカットの累計の平均と比べる」形は、逓減するカットを数ラウンドで切り、根の界を捨てすぎた
//!   (h80x6320d: 6302 → 5946・6029、32 → 187・108 秒。mc11: 81 → 205 秒。analysis/roottime_20261221 の 6 節)
//!   4 版: 根の発見法の前に止めたときは中断とし、発見法の後に (良くなった暫定解のギャップで) カットのループをもう一度回す。
//!   カットは発見法の前に回るので、そのときの暫定解は自明な解のことが多く、ギャップが過大で早く止まっていた (h80x6320d: 暫定解 16952 対 下界 5505)
use std::cell::Cell;

/// `ENOMOTO_MIP_RBAL` に文字 `c` が入っているか (`1` は全部)
pub(crate) fn on(c: char) -> bool {
    env_str!("ENOMOTO_MIP_RBAL").is_some_and(|v| v == "1" || (v != "0" && v != "off" && v.contains(c)))
}

thread_local! {
    /// `h`: 界の手間の累計 (根の LP とカット)
    static BOUND_W: Cell<f64> = const { Cell::new(0.0) };
    /// `h`: 今の根の段の界の手間の測り始め (根の LP の始めの手間。測っていなければ NaN)
    static BOUND_T0: Cell<f64> = const { Cell::new(f64::NAN) };
    /// `h`: 発見法が使った手間の累計 (払い戻しの後)
    static HEUR_W: Cell<f64> = const { Cell::new(0.0) };
    /// `c` (4 版): この根の段で根の発見法を始めたか
    static HEUR_BEGUN: Cell<bool> = const { Cell::new(false) };
    /// `c` (4 版): この根の段で、発見法の前にカットのループを止めたか (発見法の後にもう一度回す印)
    static PAUSED: Cell<bool> = const { Cell::new(false) };
}

/// 外側の求解の始め (再スタートの前) で累計を 0 に戻す
pub(crate) fn reset() {
    // サブ MIP を解いているスレッドの中 (入れ子の深さ > 0) では外側の状態を触らない (根の発見法の中のサブ MIP・成分の求解が
    // 同じスレッドで外側の求解の形で回り、中断の印を消していた)
    if super::solver::in_submip_thread() {
        return;
    }
    BOUND_W.with(|c| c.set(0.0));
    // 最初の根の段は、このスレッドの始め (前処理を含む) から数える (根の LP の軽い問題で枠が小さくなりすぎた。h80x6320d・exp-1-500-5-5)
    BOUND_T0.with(|c| c.set(0.0));
    HEUR_W.with(|c| c.set(0.0));
}

/// 根の段 (最初の根・再スタートの後の根) の始め (根の LP の前) で呼ぶ
pub(crate) fn phase_start() {
    // サブ MIP を解いているスレッドの中 (入れ子の深さ > 0) では外側の状態を触らない (根の発見法の中のサブ MIP・成分の求解が
    // 同じスレッドで外側の求解の形で回り、中断の印を消していた)
    if super::solver::in_submip_thread() {
        return;
    }
    HEUR_BEGUN.with(|c| c.set(false));
    if PAUSED.with(|c| c.replace(false)) && env_str!("ENOMOTO_MIP_RBAL_DEBUG").is_some() {
        eprintln!("RBAL_DEBUG: phase_start cleared the pause ({:?})", std::thread::current().id());
    }
}

/// 根の発見法を始める所で呼ぶ
pub(crate) fn heur_begin() {
    // サブ MIP を解いているスレッドの中 (入れ子の深さ > 0) では外側の状態を触らない (根の発見法の中のサブ MIP・成分の求解が
    // 同じスレッドで外側の求解の形で回り、中断の印を消していた)
    if super::solver::in_submip_thread() {
        return;
    }
    HEUR_BEGUN.with(|c| c.set(true));
}

/// `c` (4 版): カットのループを止めた。発見法の前なら中断の印を立て、真を返す (発見法の後にもう一度回す)
pub(crate) fn cut_stopped() -> bool {
    if super::solver::in_submip_thread() {
        return false;
    }
    let pause = !HEUR_BEGUN.with(|c| c.get());
    if env_str!("ENOMOTO_MIP_RBAL_DEBUG").is_some() {
        eprintln!("RBAL_DEBUG: cut_stopped pause {pause} ({:?})", std::thread::current().id());
    }
    if pause {
        PAUSED.with(|c| c.set(true));
    }
    pause
}

/// `c` (4 版): 中断の印を取る (立っていれば発見法の後にカットのループをもう一度回す)
pub(crate) fn take_paused() -> bool {
    if env_str!("ENOMOTO_MIP_RBAL_DEBUG").is_some() {
        eprintln!("RBAL_DEBUG: take_paused {} ({:?})", PAUSED.with(|c| c.get()), std::thread::current().id());
    }
    PAUSED.with(|c| c.replace(false))
}

/// `h`: 根の LP を始める所で呼ぶ (界の手間の測り始め)
pub(crate) fn bound_start() {
    // サブ MIP を解いているスレッドの中 (入れ子の深さ > 0) では外側の状態を触らない (根の発見法の中のサブ MIP・成分の求解が
    // 同じスレッドで外側の求解の形で回り、中断の印を消していた)
    if super::solver::in_submip_thread() {
        return;
    }
    if BOUND_T0.with(|c| c.get()).is_nan() {
        BOUND_T0.with(|c| c.set(crate::ticks::total()));
    }
}

/// `h`: 根の発見法を始める所で呼ぶ (界の手間を足す)。今の (界の手間, 発見法の手間) を返す
pub(crate) fn bound_end() -> (f64, f64) {
    let t0 = BOUND_T0.with(|c| c.replace(f64::NAN));
    if t0.is_finite() {
        let w = (crate::ticks::total() - t0).max(0.0);
        BOUND_W.with(|c| c.set(c.get() + w));
    }
    (BOUND_W.with(|c| c.get()), HEUR_W.with(|c| c.get()))
}

/// `h`: 重い発見法をもう 1 本回してよいか (発見法の手間が界の手間を越えていない)
pub(crate) fn heur_allowed() -> bool {
    HEUR_W.with(|c| c.get()) <= BOUND_W.with(|c| c.get())
}

/// `h`: 発見法 1 本の後に呼ぶ。`w` はその手間、`improved` は暫定解を良くしたか (良くしたら払い戻す)
pub(crate) fn heur_done(w: f64, improved: bool) {
    if !improved {
        HEUR_W.with(|c| c.set(c.get() + w.max(0.0)));
    }
}

/// `h`: 今の (界の手間, 発見法の手間)
pub(crate) fn heur_state() -> (f64, f64) {
    (BOUND_W.with(|c| c.get()), HEUR_W.with(|c| c.get()))
}

/// [`CutBal::record`] の答え
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub(crate) enum Cut {
    /// 暫定解がなくギャップが測れない: 今までの判定に任せる
    Undecided,
    /// このラウンドは釣り合う: 停滞と数えない
    Good,
    /// 釣り合わないが、損益分岐にはまだ届かない: 今までの判定に任せる
    Below,
    /// 損益分岐を越えた: ループを止める
    Stop,
}

/// `c` の判定の状態 (根のカットのループ 1 回分)
pub(crate) struct CutBal {
    t_last: f64,
    /// よくないラウンドが続き始める前の手間の合計 (このスレッドの始めから)
    invested: f64,
    /// よくないラウンドが続いた手間の和
    streak_w: f64,
    /// ログ用: (閉じたギャップの割合, 手間を増やした割合, よくないラウンドの手間の和, 続き始める前の手間の合計)
    pub(crate) last: (f64, f64, f64, f64),
}

impl CutBal {
    /// ループの始め (根の LP の後) で作る
    pub(crate) fn new() -> Self {
        CutBal { t_last: crate::ticks::total(), invested: 0.0, streak_w: 0.0, last: (f64::NAN, f64::NAN, 0.0, f64::NAN) }
    }

    /// 1 ラウンドの後に呼ぶ: このラウンドの下界の伸び (最小化形、負なら 0) と、このラウンドの前のギャップ (打ち切り値 − 下界。
    /// 暫定解がなければ +inf)
    pub(crate) fn record(&mut self, gain: f64, gap: f64, tiny: f64) -> Cut {
        let t = crate::ticks::total();
        let w = (t - self.t_last).max(1.0);
        self.t_last = t;
        // このラウンドの前までの手間の合計 (このスレッドの始めから: 前処理・根の LP・それまでのカット・発見法)
        let wb = (t - w).max(1.0);
        if !(gap.is_finite() && gap > tiny) {
            return Cut::Undecided;
        }
        let g = gain.max(0.0);
        let (rg, rw) = (g / gap, w / wb);
        self.last = (rg, rw, self.streak_w, self.invested);
        // 手間を rw の割合で増やして、ギャップを rg の割合で閉じた: rg >= rw なら釣り合う (手間を x% 増やすならギャップを x% 以上閉じる)
        if g > tiny && rg >= rw {
            self.streak_w = 0.0;
            return Cut::Good;
        }
        if self.streak_w == 0.0 {
            self.invested = wb;
        }
        self.streak_w += w;
        self.last.2 = self.streak_w;
        self.last.3 = self.invested;
        // 損益分岐: よくないラウンドに、それまでの手間の合計と同じだけ払ったら止める
        if self.streak_w > self.invested {
            Cut::Stop
        } else {
            Cut::Below
        }
    }
}
