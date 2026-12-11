//! `ENOMOTO_MIP_RLPPU=<文字>` (HEAD5 の 2026-12-10 の依頼・利用者の承認。**未設定は `a` で既定で使う** (2026-12-11、利用者の判断
//! 「中立なら入れる」、analysis/rootlpp_20261209 10 節)。`0`・`off`・空で切る (前の形)): 根の後の LP プロービング
//! (`ENOMOTO_MIP_ROOTLPP`、[`super::solver::Solver::lp_probe_cutoff`] の `ROOTLPP`・`ROOTLPP t`) の各回の直前に、その時点の最新の
//! 暫定値 U (刈りの上限 [`super::solver::Solver::prune_limit`]。4T の手伝いの写しでは共有の最良値を含む) で、目的の行 `c x <= U - 定数項` の
//! 大域の伝播と被約費用の固定が届いているかを確かめ、届いていなければ当てる。
//! - `c`: 数えるだけ (道筋を変えない)。各回の直前に、写した定義域で目的の行を伝播して固定される整数列の数と、今の LP の被約費用で
//!   固定できる整数列の数を数える。
//! - `a`: 当てる。目的の行の大域の伝播 ([`super::solver::Solver::global_obj_prop_ex`]、連続の目的の列は締めない)、根の LP の被約費用の
//!   固定を今の U でかけ直す ([`super::solver::Solver::root_redcost_fixing`])、今の LP (カット込み、大域の境界の下で解いた LP) の
//!   被約費用の固定。締めはどれも `tighten_global_k1` を通るので知識の倉庫の札は Below(今の刈りの上限)。
//!
//! 正しさ: どの固定も「目的値が U より良い解」でだけ成り立つ (Below(U))。木の刈りの上限は U 以下からしか下がらず、4T の手伝いの写しが
//! 主に渡す固定も、主が取り込む時点の刈りの上限は手伝いがその固定に使った U 以下 (共有の最良値は単調に下がり、主の刈りの上限は
//! 共有の最良値を含む) なので、取り込んだ所で成り立つ。
use std::sync::OnceLock;

pub(crate) fn has(c: char) -> bool {
    static V: OnceLock<Option<String>> = OnceLock::new();
    V.get_or_init(|| match env_str!("ENOMOTO_MIP_RLPPU") {
        Some(v) if v.is_empty() || v == "0" || v == "off" => None,
        Some(v) => Some(v.to_string()),
        None => Some("a".to_string()),
    })
    .as_ref()
    .is_some_and(|v| v.contains(c))
}

pub(crate) fn on() -> bool {
    has('c') || has('a')
}
