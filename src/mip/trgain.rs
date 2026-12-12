//! 試作 `ENOMOTO_MIP_TRGAIN=<文字>` (既定は切、HEAD5 の 2026-12-11 の依頼、analysis/worse_dual_20261211 の 8 節): 木の中の再スタートの判定。
//! graphdraw-domain では、0.2.1 はノード 53600 で木の中の再スタート (新たな固定 0 本) をし、引き継いだ疑似費用で作り直した 2 本目の木が
//! 速く閉じて下界が伸びた。先端は再スタート前の木の進みが良いので、木の残りの見込みが大きい状態の連続が途切れて回数が戻り、再スタートしない。
//! - `d`: 木の残りの見込みが大きい状態が途切れたとき、連続の回数を 0 に戻さず 1 減らす (4T の `ENOMOTO_MIP_TREE_RESTART_PAR` の `d` と
//!   同じ形を 1 スレッドにも当てる)。
//! - `r`: 守り `R` の代わりの入口 (下の [`spacing`]・[`measure`])。`TREEEFF` の `f` の費用 (根のやり直し + r × 木の全体の見込み) は、
//!   疑似費用を引き継いで 2 本目の木が速くなる場合 (graphdraw-domain) に再スタートを止めてしまうので、再スタートの得を学ぶ形にする。
use std::sync::OnceLock;

pub(crate) fn has(c: char) -> bool {
    static V: OnceLock<Option<String>> = OnceLock::new();
    V.get_or_init(|| match env_str!("ENOMOTO_MIP_TRGAIN") {
        Some(v) if v.is_empty() || v == "0" || v == "off" => None,
        Some(v) => Some(v.to_string()),
        None => None,
    })
    .as_ref()
    .is_some_and(|v| v.contains(c))
}

// `r`: 守り `R` (`ENOMOTO_MIP_TREE_RESTART_GUARD`) の代わりの入口。木の秒が「根のやり直しの秒 × S」に届くまで再スタートを止める。
// S は 2 から始め、再スタートの後の木 (子の求解) の速さ (刈った重み q ÷ 木の秒) を前の木の速さと比べた重み
// w = 子 / (子 + 前) で S ← S × 2^(2(1 − w)) と学ぶ (得のある再スタートなら間を広げず、中立なら 2 倍、損なら 4 倍)。
// しきい値は置かない。1 スレッドの求解の中 (同じスレッドの子の求解) で引き継ぐ。
thread_local! {
    /// (前の木の速さ, S, 子の求解で測り終えたか)
    static ST: std::cell::Cell<(f64, f64, bool)> = const { std::cell::Cell::new((f64::NAN, 2.0, true)) };
}

/// 一番外の求解の始めに置き直す
pub(crate) fn reset() {
    ST.with(|c| c.set((f64::NAN, 2.0, true)));
}

/// 今の S
pub(crate) fn spacing() -> f64 {
    ST.with(|c| c.get().1)
}

/// 守りを通った (この後に再スタートする) ときの、前の木の速さ
pub(crate) fn on_restart(rate: f64) {
    ST.with(|c| {
        let (_, s, _) = c.get();
        c.set((rate, s, false));
    });
}

/// 子の求解の木で、最初に守りを見たときの速さで S を学ぶ。学んだら (w, 新しい S) を返す
pub(crate) fn measure(rate: f64) -> Option<(f64, f64)> {
    ST.with(|c| {
        let (p, s, done) = c.get();
        if done || !(p.is_finite() && p > 0.0) || !rate.is_finite() {
            return None;
        }
        let w = rate.max(0.0) / (rate.max(0.0) + p);
        let s2 = s * 2f64.powf(2.0 * (1.0 - w));
        c.set((p, s2, true));
        Some((w, s2))
    })
}
