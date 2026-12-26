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

/// ノードの種類別の数え (`ENOMOTO_MIP_XPROF` と `ENOMOTO_MIP_NODEPROF=k` を両方付けたとき。analysis/queuelp_20261226): LP の中の印も含めて、
/// 区間の時間をノードの種類 (潜りの子・兄弟・待ち行列・共有) ごとに分ける。サブ MIP の中の分は `sub` に入れる
/// `queue_sep` は待ち行列のノードで木の分離を始めた後の全部 (分離・解き直し・その後の処理)
const KINDS: [&str; NKIND] = ["root", "child", "sibling", "queue", "pool", "sub", "queue_sep"];
const NKIND: usize = 7;

struct KindAcc {
    cur: usize,
    n: [u64; NKIND],
    time: Vec<(usize, &'static str, u128)>,
    /// ノードの最初の LP: [回数, 反復, 分解の回数, 解き直しを含まない ns, 手間の部分ごとの数]
    lp: [[u64; 4 + crate::ticks::NK]; NKIND],
}

thread_local! {
    static KIND: RefCell<KindAcc> = const { RefCell::new(KindAcc { cur: 0, n: [0; NKIND], time: Vec::new(), lp: [[0; 4 + crate::ticks::NK]; NKIND] }) };
}

pub(crate) fn kind_on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| std::env::var("ENOMOTO_MIP_NODEPROF").is_ok_and(|v| v.contains('k')))
}

/// 今から処理するノードの種類を置く (1 = 潜りの子・2 = 兄弟・3 = 待ち行列・4 = 共有)
pub(crate) fn kind_set(k: usize) {
    if kind_on() && active() {
        KIND.with(|a| {
            let mut a = a.borrow_mut();
            a.cur = k;
            a.n[k] += 1;
        });
    }
}

/// 待ち行列のノードで木の分離を始めた (次のノードまで `queue_sep` に足す)
pub(crate) fn kind_sep() {
    if kind_on() && active() {
        crate::simplex::slope_intercept_dual::xprof("m_presep");
        KIND.with(|a| {
            let mut a = a.borrow_mut();
            if a.cur == 3 {
                a.cur = 6;
                a.n[6] += 1;
            }
        });
    }
}

/// 区間の時間を今の種類に足す
pub(crate) fn kind_add(label: &'static str, ns: u128) {
    if !kind_on() {
        return;
    }
    KIND.with(|a| {
        let mut a = a.borrow_mut();
        let k = if super::solver::in_submip_thread() { 5 } else { a.cur };
        match a.time.iter_mut().find(|e| e.0 == k && e.1 == label) {
            Some(e) => e.2 += ns,
            None => a.time.push((k, label, ns)),
        }
    });
}

/// ノードの最初の LP の反復・分解の回数・ns・手間の部分ごとの差を今の種類に足す
pub(crate) fn kind_lp(iters: u64, builds: u64, ns: u64, ticks0: &[u64; crate::ticks::NK]) {
    if !kind_on() || !active() {
        return;
    }
    let t1 = crate::ticks::raw();
    KIND.with(|a| {
        let mut a = a.borrow_mut();
        let k = a.cur;
        let e = &mut a.lp[k];
        for (x, v) in e.iter_mut().zip([1, iters, builds, ns]) {
            *x += v;
        }
        for i in 0..crate::ticks::NK {
            e[4 + i] += t1[i].wrapping_sub(ticks0[i]);
        }
    });
}

fn kind_report() {
    KIND.with(|a| {
        let mut a = a.borrow_mut();
        for (k, name) in KINDS.iter().enumerate() {
            if a.n[k] > 0 || a.lp[k][0] > 0 {
                let l = a.lp[k];
                let t: Vec<String> = (0..crate::ticks::NK).map(|i| format!("{}={}", crate::ticks::NAMES[i], l[4 + i])).collect();
                eprintln!("NODEKIND lp {name} nodes={} lps={} iters={} builds={} ns={} {}", a.n[k], l[0], l[1], l[2], l[3], t.join(" "));
            }
        }
        for (k, l, ns) in a.time.drain(..) {
            eprintln!("NODEKIND time {} {l} {:.3}", KINDS[k], ns as f64 / 1e6);
        }
        a.cur = 0;
        a.n = [0; NKIND];
        a.lp = [[0; 4 + crate::ticks::NK]; NKIND];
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
    if kind_on() {
        kind_report();
    }
}
