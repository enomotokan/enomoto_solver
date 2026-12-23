//! 診断 `ENOMOTO_MIP_DYNCOUNT` の領域「分枝と伝播・LCG (stage1_FVQq_branch.md・stage1_FVQq_prop_lcg.md)」の数え (SWEEP-BRANCH が足す、analysis/dynparam_20261223/unhandled.tsv の一括のふるい)。
//! 名前を [`T`] の並びに足し、添字の定数をこのファイルに並べる (`super::dyncount_branch::T.inc_main(super::dyncount_branch::X)` のように呼ぶ)。
//! 終わりの 1 行 (`DYNCOUNT {...}`) に共通の表の後ろへ並ぶ。数えは道筋・手間の時計を変えないこと

use super::dyncount::Table;

/// この領域の数えの表 (名前を足したら型の長さも直す)
pub(crate) static T: Table<0> = Table::new([]);
