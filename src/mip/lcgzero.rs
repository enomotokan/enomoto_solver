//! 試作 `ENOMOTO_MIP_LCGZERO=<文字>` (既定は切、HEAD5 の 2026-12-11 の依頼 A、analysis/worse_dual_20261211): 根の周りの LCG が、成果の
//! ないまま大きい問題で時間を食うのを縮める。成果 0 の回が続く間は次の回の長さを回数で縮め (続いた回数 z で 1/2^z)、成果が出れば戻す。
//! 回数で縮めるので、LCG の手間の数えと実際の秒がずれていても効く (temuka では LCG の 1 手間あたりの秒が LP の約 12 倍、
//! analysis/worse_dual_20261211 の 6 節)。決め打ちのしきい値は置かない。
//! - `p`: 前処理の LCG ([`super::prelcg`]、既定の `!B` の回の長さ) の 2 回目からの回。成果は縮約の成果 (締めた境界・0-1 の固定・
//!   同値・新しい組・閉じた)。学んだ節だけの回は成果 0 (節は成果に数えるが、節だけでは伸ばさない)。
//! - `l`: 根の LP の合間の LCG (ROOTLCG `l`)。成果は当たり (閉じた、または解を見つけた) か、短い節 (長さ log2(列の数) 以下) を
//!   学んだこと。外れが z 回続く間は取り分を 1/2^z にする。
use std::sync::OnceLock;

pub(crate) fn has(c: char) -> bool {
    static V: OnceLock<Option<String>> = OnceLock::new();
    V.get_or_init(|| match env_str!("ENOMOTO_MIP_LCGZERO") {
        Some(v) if v.is_empty() || v == "0" || v == "off" => None,
        Some(v) => Some(v.to_string()),
        None => None,
    })
    .as_ref()
    .is_some_and(|v| v.contains(c))
}

/// 成果 0 の回が `z` 回続いたときの長さの倍率 1/2^z
pub(crate) fn shrink(z: u32) -> f64 {
    0.5f64.powi(z.min(1000) as i32)
}

/// [`shrink`] の実数の回数の形 (`l` の、学んだ節の重みで減る回数)
pub(crate) fn shrink_f(z: f64) -> f64 {
    0.5f64.powf(z.clamp(0.0, 1000.0))
}
