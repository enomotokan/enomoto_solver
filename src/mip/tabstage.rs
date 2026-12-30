//! 試作 `ENOMOTO_MIP_TABSTAGE` (既定は切、analysis/cutcount_20261230/tabstage): 外側の主の根のカットのループが停滞で終わった直後に、
//! 単体表のカットだけの段を足す。`a` = 段 1 (停滞の後の普通のラウンドが、非零の予算・行の数の上限で捨てている単体表の行も使う)。
//!
//! 続けるかは手間の持ち分で決める: 始めは、ループが最後に伸びてから止まるまでの手間。使った手間を引き、伸びをループ全体の (伸び ÷ 手間) で
//! 手間に直して足す。なくなるか、伸びなければ止める。段の全部で伸びなければ、足した行を外して LP の状態を戻す
//! ([`super::solver::Solver::tab_stage`])。手間は数えた手間だけ、分離は 1 本のスレッドで行う (スレッドの数で変わらない)。

use std::cell::Cell;

/// 1 回のループの記録 (主のスレッドだけ)
#[derive(Clone, Copy)]
pub(crate) struct Loop {
    /// 始めの手間・目的値
    pub t0: f64,
    pub o0: f64,
    /// 最後に停滞の幅より大きく伸びたラウンドの終わりの手間
    pub last: f64,
    /// 止まった理由
    pub why: &'static str,
}

thread_local! {
    static LOOP: Cell<Option<Loop>> = const { Cell::new(None) };
}

fn val() -> Option<&'static str> {
    env_str!("ENOMOTO_MIP_TABSTAGE").filter(|v| !v.is_empty() && *v != "0" && *v != "off")
}

pub(crate) fn on() -> bool {
    val().is_some()
}

/// ループの始め。`t` は作業のスレッドの分も足した手間の時計 (スレッドの数で変わらない)
pub(crate) fn begin(obj: f64, t: f64) {
    LOOP.with(|l| l.set(Some(Loop { t0: t, o0: obj, last: t, why: "none" })));
}

/// 停滞の幅より大きく伸びたラウンドの終わり
pub(crate) fn gained(t: f64) {
    LOOP.with(|l| {
        if let Some(mut s) = l.get() {
            s.last = t;
            l.set(Some(s));
        }
    });
}

pub(crate) fn stop(why: &'static str) {
    LOOP.with(|l| {
        if let Some(mut s) = l.get() {
            s.why = why;
            l.set(Some(s));
        }
    });
}

pub(crate) fn take() -> Option<Loop> {
    LOOP.with(|l| l.take())
}

/// 伸びが止まって (候補が尽きた場合を含む) 終わったか
pub(crate) fn stalled(why: &str) -> bool {
    why.contains("stall") || matches!(why, "flat_stop" | "progress_win" | "no_cands" | "no_chosen")
}
