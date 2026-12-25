//! 診断 `ENOMOTO_MIP_TKSCAN` (既定は切、analysis/tickscan_20261224): 段ごとの正味の CPU 秒と手間 ([`crate::ticks::total`]) を数え、
//! 一番外の求解の終わりに `TKSCAN {"段": [回数, 正味の CPU 秒, 正味の手間の秒, 込みの CPU 秒, 込みの手間の秒], ...}` を 1 行出す。
//! 正味 = 中で開いた別の段の分を引いたもの。サブ MIP の中の段は名前の頭に `s:` を付ける。時計を読むだけで道筋は変えない。
//! 手間の数え漏れは「正味の CPU 秒 ÷ 手間の秒」の大きい段に出る。
//! `=2` (analysis/ticksec_20261225): LP の中の段 (`dual` 双対単体法、`primal` 主単体法、`dse` 厳密な DSE 重み、`xover` クロスオーバー、`ipm` 内点法、
//! `ipm_fac`・`ipm_sol` その分解と求解) も分け、分枝の選択 (強分枝) の中の段は名前の頭に `b:` を付け、値の最後に部分ごとの生の数 ([`crate::ticks::NAMES`] の順、
//! 正味) と内点法の手間 ([`crate::ticks::ipm_diag`]、正味)・双対の触った数 ([`crate::ticks::lp_touched`]、正味) の並びを足す。
//! `ENOMOTO_MIP_TICKFILL` の `p` のときは、5 つの値の後に前処理の段の数 ([`crate::ticks::px_raw`]、込み) の増えも並べる (重みの当てはめ用)。

use std::cell::RefCell;

pub(crate) fn on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_TKSCAN").is_some_and(|v| v != "0"))
}

/// `=2`: LP の中の段と部分ごとの生の数も
pub(crate) fn on2() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_TKSCAN") == Some("2"))
}

/// [`on2`] のときだけの段
pub(crate) fn span2(name: &'static str) -> Span {
    if on2() { span(name) } else { Span(0) }
}

const NR: usize = crate::ticks::NK + 1 + crate::ticks::LT_N;

/// このスレッドの部分ごとの生の数と内点法の手間
fn raws() -> [f64; NR] {
    let r = crate::ticks::raw();
    let lt = crate::ticks::lp_touched();
    std::array::from_fn(|k| match k.checked_sub(crate::ticks::NK) {
        None => r[k] as f64,
        Some(0) => crate::ticks::ipm_diag(),
        Some(i) => lt[i - 1] as f64,
    })
}

struct Frame {
    id: u64,
    name: &'static str,
    cpu0: f64,
    tk0: f64,
    /// 中で閉じた段の (CPU 秒, 手間の秒) の和
    inner: (f64, f64),
    px0: [u64; crate::ticks::PX_N],
    /// 開いたときの [`raws`] と、中で閉じた段の分
    r0: [f64; NR],
    rin: [f64; NR],
}

thread_local! {
    static ST: RefCell<(u64, Vec<Frame>)> = const { RefCell::new((0, Vec::new())) };
}

const NV: usize = 5 + crate::ticks::PX_N + NR;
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
        s.1.push(Frame { id, name, cpu0: super::real_thread_cpu(), tk0: crate::ticks::total() * 1e-9, inner: (0.0, 0.0), px0: crate::ticks::px_raw(), r0: raws(), rin: [0.0; NR] });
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
            let r1 = raws();
            let dr: [f64; NR] = std::array::from_fn(|i| r1[i] - f.r0[i]);
            if k > 0 {
                let up = &mut s.1[k - 1];
                up.inner.0 += c;
                up.inner.1 += t;
                for i in 0..NR {
                    up.rin[i] += dr[i];
                }
            }
            let br = if on2() && f.name != "branch" && s.1[..k].iter().any(|g| g.name == "branch") { "b:" } else { "" };
            let mut tab = TAB.lock().unwrap();
            let e = tab.entry(format!("{}{br}{}", if sub { "s:" } else { "" }, f.name)).or_insert([0.0; NV]);
            let px = crate::ticks::px_raw();
            for (x, y) in e.iter_mut().zip([1.0, c - f.inner.0, t - f.inner.1, c, t]) {
                *x += y;
            }
            for k in 0..crate::ticks::PX_N {
                e[5 + k] += px[k].wrapping_sub(f.px0[k]) as f64;
            }
            for i in 0..NR {
                e[5 + crate::ticks::PX_N + i] += dr[i] - f.rin[i];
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
            let px: String = if pre { e[5..5 + crate::ticks::PX_N].iter().map(|x| format!(", {x}")).collect() } else { String::new() };
            let rw: String = if on2() { format!(", [{}]", e[5 + crate::ticks::PX_N..].iter().map(|x| format!("{x:.0}")).collect::<Vec<_>>().join(", ")) } else { String::new() };
            format!("\"{k}\": [{}, {:.4}, {:.4}, {:.4}, {:.4}{px}{rw}]", e[0], e[1], e[2], e[3], e[4])
        })
        .collect();
    eprintln!("TKSCAN {{{}}}", v.join(", "));
    tab.clear();
}
