//! `ENOMOTO_MIP_RMCUT` (2026-12-24 から既定、`=0` で前の形。analysis/dynparam_20261223/remove_cuts.md の 3 節): カットの決め打ちの値を 9 個なくす束 b1。
//! P58 で既定なみ (1T 0.994・4T 0.999) で、速くするためでなく値を減らすために入れた。前の形に戻す口を残すので、元の値は呼び出しの場所に残っている。
//! - 本数の上限をなくす: `NODE_FC_PATH_STARTS` 1000・`MCF_MAX_AGGS` 400・`ROOT_CUT_HIGHS_MAX_CUTS` 1000 (元の行の数の上限は残る)・
//!   `NODE_TAB_ROWS` 50・`NODE_MAX_CUTS` 20 (LP の行の空きの上限は残る)
//! - 判定をなくす: `NODE_CUT_ADAPT_DENSITY` 10 (カットが密ならノードの分離を止める判定。`TREE_SEP_DENSITY_COLS` 0.05 も使わなくなる)・`CUT_MIN_ROUNDS` 8 (時間の上限で止めない最低のラウンド数)
//! - ほかの値にそろえる: `FC_ROW_FRAC` 0.7 → ノードの側と同じ 0.5、`NODECNT_ROOT_PATH` 5 → 1 (根で経路集約のカットを 1 本でも採れば使う)
//!
//! `CLIQUE_MAX` 100 (根の 1 ラウンドの clique カットの本数の上限) は、初めは一緒になくしたが 100 に戻した: P58 では有無で道筋が変わらず、
//! 外すと mzzv11 が種 1〜6 で 1.42 倍 [1.02, 2.02] 遅い (3.3 節)。
//! `PATH_STARTS` 1000 (経路集約の始点の行の数の上限) も戻した (2026-12-25): 行の多い app1-2 (3.4 万行) の 4T で根の 1 ラウンドの分離が約 2 秒から
//! 約 24 秒になり、600 秒を根で使い切った。
//! `PATH_AGG_MAX_ROW_LEN` 500 は、外すと roll3000 が 1.61 倍遅いので残す。

/// 上限なし。倍率を掛けても桁あふれしないよう `usize::MAX` にはしない (計測に使った値と同じ)
pub(crate) const NO_CAP: usize = 1_000_000_000;

/// 束を使うか
#[inline]
pub(crate) fn on() -> bool {
    env_def!("ENOMOTO_MIP_RMCUT", "1").is_some()
}

/// [`tunable!`] と同じだが、既定の値を束の入/切で選ぶ (名前, 前の値, なくした形の値, 型)
macro_rules! rmcut {
    ($name:literal, $old:expr, $new:expr, $t:ty) => {
        tunable!($name, if $crate::mip::rmcut::on() { $new } else { $old }, $t)
    };
}
