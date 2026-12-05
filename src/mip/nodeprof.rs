//! 診断 `ENOMOTO_MIP_NODEPROF` (既定オフ、解き方は変えない。analysis/effaudit_20261204/tree.md): 外側の求解 (サブ MIP の中でない) の
//! 木の区間計時と回数。
//!
//! [`super::solver`] の区間の印 (`xp` の `m_*`・`p_*`・`r_*`・`nl_*`) を、外側の求解のスレッドで、サブ MIP の外にいるときだけ別の表に貯める。
//! `ENOMOTO_MIP_XPROF` は LP の中の印やサブ MIP の中の印も同じ表に足すので、外側の区間がそれらの分で欠ける (サブ MIP の木の時間が
//! `p_scan` などに入る)。ここでは印と印の間の時間を、その間に呼んだ LP・サブ MIP の分も含めて後の印の区間に入れる。
//! 回数 ([`count`]) は、数えたい所で `(呼んだ回数, 量の和)` を足す。最初の印までの時間 (根) は数えない。
//! 一番外の求解の終わりに [`report`] で出す (1 スレッドの木を見る用。木を分け合う従のスレッドの分は入らない)。

use std::cell::RefCell;
use std::time::Instant;

/// 診断が有効か
pub(crate) fn on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| std::env::var_os("ENOMOTO_MIP_NODEPROF").is_some())
}

struct Acc {
    last: Option<Instant>,
    /// (区間, ナノ秒, 回数)
    time: Vec<(&'static str, u128, u64)>,
    /// (名前, 呼んだ回数, 量の和)
    cnt: Vec<(&'static str, u64, u64)>,
}

thread_local! {
    static ACC: RefCell<Acc> = const { RefCell::new(Acc { last: None, time: Vec::new(), cnt: Vec::new() }) };
}

fn active() -> bool {
    on() && !super::solver::in_submip_thread()
}

/// 前の印からここまでの時間を区間 `label` に足す
pub(crate) fn mark(label: &'static str) {
    if !active() {
        return;
    }
    ACC.with(|a| {
        let mut a = a.borrow_mut();
        let now = Instant::now();
        if let Some(t) = a.last {
            let ns = now.duration_since(t).as_nanos();
            match a.time.iter_mut().find(|e| e.0 == label) {
                Some(e) => {
                    e.1 += ns;
                    e.2 += 1;
                }
                None => a.time.push((label, ns, 1)),
            }
        }
        a.last = Some(now);
    });
}

/// 回数 `name` に 1 回と量 `v` を足す
pub(crate) fn count(name: &'static str, v: u64) {
    if !active() {
        return;
    }
    ACC.with(|a| {
        let mut a = a.borrow_mut();
        match a.cnt.iter_mut().find(|e| e.0 == name) {
            Some(e) => {
                e.1 += 1;
                e.2 += v;
            }
            None => a.cnt.push((name, 1, v)),
        }
    });
}

/// 貯めた値を出して消す (一番外の求解の終わりに呼ぶ)
pub(crate) fn report() {
    if !on() {
        return;
    }
    ACC.with(|a| {
        let mut a = a.borrow_mut();
        for (l, ns, c) in a.time.drain(..) {
            eprintln!("NODEPROF time {l:12} {:12.1} ms {c:10}", ns as f64 / 1e6);
        }
        for (l, c, v) in a.cnt.drain(..) {
            eprintln!("NODEPROF count {l:12} {c:12} {v:14}");
        }
        a.last = None;
    });
}
