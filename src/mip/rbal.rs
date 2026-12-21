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
//! - `c` (②): 根のカットのラウンドごとの「下界の伸び ÷ 手間」を、累計の伸び ÷ 累計の手間 (根の LP の手間を含む) と比べる。平均以上の
//!   ラウンドは停滞と数えない。平均を下回るラウンドが続き、その手間の和が、それまでに投じた手間の合計 (根の LP とカットの累計) を
//!   越えたら止める (損益分岐)。累計は再スタートの後のループにも引き継ぐ。
//!   (最初の版は「直前の平均以上のラウンドの手間」を越えたら止めていたが、逓減するカットを数ラウンドで切り、h80x6320d の根の界が
//!   6302 → 5946 と弱くなり 32 → 187 秒になった。analysis/roottime_20261221 の 6 節)
//!   下界がまだ一度も伸びていない間は何もしない (今までの止め方に任せる)。固定が進んだときの再スタートの判断は今のまま。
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
    /// `c`: カットの累計の伸びと手間
    static CUT_G: Cell<f64> = const { Cell::new(0.0) };
    static CUT_W: Cell<f64> = const { Cell::new(0.0) };
}

/// 外側の求解の始め (再スタートの前) で累計を 0 に戻す
pub(crate) fn reset() {
    BOUND_W.with(|c| c.set(0.0));
    // 最初の根の段は、このスレッドの始め (前処理を含む) から数える (根の LP の軽い問題で枠が小さくなりすぎた。h80x6320d・exp-1-500-5-5)
    BOUND_T0.with(|c| c.set(0.0));
    HEUR_W.with(|c| c.set(0.0));
    CUT_G.with(|c| c.set(0.0));
    CUT_W.with(|c| c.set(0.0));
}

/// `h`: 根の LP を始める所で呼ぶ (界の手間の測り始め)
pub(crate) fn bound_start() {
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
    /// 下界がまだ伸びていない: 今までの判定に任せる
    Undecided,
    /// このラウンドは平均以上: 停滞と数えない
    Good,
    /// 平均を下回ったが、損益分岐にはまだ届かない: 今までの判定に任せる
    Below,
    /// 損益分岐を越えた: ループを止める
    Stop,
}

/// `c` の判定の状態 (根のカットのループ 1 回分)
pub(crate) struct CutBal {
    t_last: f64,
    /// 平均を下回ったラウンドが始まる前に投じた手間の合計 (根の LP を含む累計)
    invested: f64,
    /// 直前の平均以上のラウンドの手間 (まだなければ NaN)
    good_w: f64,
    /// 平均を下回ったラウンドが続いた手間の和
    streak_w: f64,
    /// ログ用: (このラウンドの伸び ÷ 手間, 平均, 平均を下回った手間の和, それまでに投じた手間)
    pub(crate) last: (f64, f64, f64, f64),
}

impl CutBal {
    /// ループの始め (根の LP の後) で作る。`root_lp_w` はこの段の根の LP の手間 (平均の分母に足す。伸びの起点は根の LP の値)
    pub(crate) fn new(root_lp_w: f64) -> Self {
        CUT_W.with(|c| c.set(c.get() + root_lp_w.max(0.0)));
        CutBal { t_last: crate::ticks::total(), invested: 0.0, good_w: f64::NAN, streak_w: 0.0, last: (f64::NAN, f64::NAN, 0.0, f64::NAN) }
    }

    /// 1 ラウンドの後に呼ぶ: このラウンドの下界の伸び (最小化形、負なら 0)
    pub(crate) fn record(&mut self, gain: f64, tiny: f64) -> Cut {
        let t = crate::ticks::total();
        let w = (t - self.t_last).max(1.0);
        self.t_last = t;
        let g = gain.max(0.0);
        let (gs, ws) = (CUT_G.with(|c| c.get()), CUT_W.with(|c| c.get()));
        CUT_G.with(|c| c.set(gs + g));
        CUT_W.with(|c| c.set(ws + w));
        let avg = if ws > 0.0 { gs / ws } else { 0.0 };
        let rate = g / w;
        let good = g > tiny && rate >= avg;
        self.last = (rate, avg, self.streak_w, self.good_w);
        if gs + g <= tiny {
            return Cut::Undecided;
        }
        if good {
            self.good_w = w;
            self.streak_w = 0.0;
            return Cut::Good;
        }
        if self.streak_w == 0.0 {
            self.invested = ws;
        }
        self.streak_w += w;
        self.last.2 = self.streak_w;
        self.last.3 = self.invested;
        // 損益分岐: 平均を下回るラウンドに、それまでに投じた手間 (根の LP とカットの累計) と同じだけ払ったら止める
        if self.good_w.is_finite() && self.streak_w > self.invested {
            Cut::Stop
        } else {
            Cut::Below
        }
    }
}
