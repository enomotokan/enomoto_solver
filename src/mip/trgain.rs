//! 試作 `ENOMOTO_MIP_TRGAIN=<文字>` (既定は切、HEAD5 の 2026-12-11 の依頼、analysis/worse_dual_20261211 の 8 節): 木の中の再スタートの判定。
//! graphdraw-domain では、0.2.1 はノード 53600 で木の中の再スタート (新たな固定 0 本) をし、引き継いだ疑似費用で作り直した 2 本目の木が
//! 速く閉じて下界が伸びた。先端は再スタート前の木の進みが良いので、木の残りの見込みが大きい状態の連続が途切れて回数が戻り、再スタートしない。
//! - `d`: 木の残りの見込みが大きい状態が途切れたとき、連続の回数を 0 に戻さず 1 減らす (4T の `ENOMOTO_MIP_TREE_RESTART_PAR` の `d` と
//!   同じ形を 1 スレッドにも当てる)。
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
