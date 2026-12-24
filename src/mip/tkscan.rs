//! 診断 `ENOMOTO_MIP_TKSCAN` (既定は切、analysis/tickscan_20261224): 段ごとの正味の CPU 秒と手間 ([`crate::ticks::total`]) を数え、
//! 一番外の求解の終わりに `TKSCAN {"段": [回数, 正味の CPU 秒, 正味の手間の秒, 込みの CPU 秒, 込みの手間の秒], ...}` を 1 行出す。
//! 正味 = 中で開いた別の段の分を引いたもの。サブ MIP の中の段は名前の頭に `s:` を付ける。時計を読むだけで道筋は変えない。
//! 手間の数え漏れは「正味の CPU 秒 ÷ 手間の秒」の大きい段に出る。
//! `ENOMOTO_MIP_TICKFILL` の `p` のときは、5 つの値の後に前処理の段の数 ([`crate::ticks::px_raw`]、込み) の増えも並べる (重みの当てはめ用)。

use std::cell::RefCell;

pub(crate) fn on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_TKSCAN").is_some_and(|v| v != "0"))
}

struct Frame {
    id: u64,
    name: &'static str,
    cpu0: f64,
    tk0: f64,
    /// 中で閉じた段の (CPU 秒, 手間の秒) の和
    inner: (f64, f64),
    px0: [u64; crate::ticks::PX_N],
}

thread_local! {
    static ST: RefCell<(u64, Vec<Frame>)> = const { RefCell::new((0, Vec::new())) };
}

const NV: usize = 5 + crate::ticks::PX_N;
static TAB: std::sync::Mutex<std::collections::BTreeMap<String, [f64; NV]>> = std::sync::Mutex::new(std::collections::BTreeMap::new());

/// 段 1 つ (捨てるときに閉じる)。切なら何もしない
pub(crate) struct Span(u64);

pub(crate) fn span(name: &'static str) -> Span {
    if !on() {
        return Span(0);
    }
    ST.with(|s| {
        let mut s = s.borrow_mut();
        s.0 += 1;
        let id = s.0;
        s.1.push(Frame { id, name, cpu0: super::real_thread_cpu(), tk0: crate::ticks::total() * 1e-9, inner: (0.0, 0.0), px0: crate::ticks::px_raw() });
        Span(id)
    })
}

impl Drop for Span {
    fn drop(&mut self) {
        if self.0 == 0 {
            return;
        }
        let sub = super::heuristics::SUBMIP_DEPTH.with(|d| d.get()) > 0;
        ST.with(|s| {
            let mut s = s.borrow_mut();
            // 開いた順の逆に閉じないとき (`drop` を先に呼ぶ段) は、上に残った段の中身として閉じる
            let Some(k) = s.1.iter().rposition(|f| f.id == self.0) else { return };
            let f = s.1.remove(k);
            let (c, t) = (super::real_thread_cpu() - f.cpu0, crate::ticks::total() * 1e-9 - f.tk0);
            if k > 0 {
                let up = &mut s.1[k - 1].inner;
                up.0 += c;
                up.1 += t;
            }
            let mut tab = TAB.lock().unwrap();
            let e = tab.entry(if sub { format!("s:{}", f.name) } else { f.name.to_string() }).or_insert([0.0; NV]);
            let px = crate::ticks::px_raw();
            for (x, y) in e.iter_mut().zip([1.0, c - f.inner.0, t - f.inner.1, c, t]) {
                *x += y;
            }
            for k in 0..crate::ticks::PX_N {
                e[5 + k] += px[k].wrapping_sub(f.px0[k]) as f64;
            }
        });
    }
}

/// 一番外の求解の終わりに 1 行出して消す
pub(crate) fn report() {
    if !on() {
        return;
    }
    let mut tab = TAB.lock().unwrap();
    let pre = crate::ticks::tickfill_pre();
    let v: Vec<String> = tab
        .iter()
        .map(|(k, e)| {
            let px: String = if pre { e[5..].iter().map(|x| format!(", {x}")).collect() } else { String::new() };
            format!("\"{k}\": [{}, {:.4}, {:.4}, {:.4}, {:.4}{px}]", e[0], e[1], e[2], e[3], e[4])
        })
        .collect();
    eprintln!("TKSCAN {{{}}}", v.join(", "));
    tab.clear();
}
