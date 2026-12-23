//! 診断 `ENOMOTO_MIP_DEBUG_ROWDEG` (道筋は変えない、analysis/rowdeg_20261223): 根のカットのループで LP にあるカットの行を、
//! 今の LP の基底と活動で 3 つに分けて、カットの族 ([`super::separation::sepprof`] の分離器) ごとに数える。
//! - 張り付き: 論理変数が非基底
//! - 緩い: 論理変数が基底で、活動 < 右辺 − 1e-6 (1 + |右辺|) (当方の `remove_inactive_cuts`・`age_cuts` が「効いていない」とみなす行)
//! - 退化: 論理変数が基底で、活動が右辺にある (上の許容の中)。当方はこれを効いているとみなして外さず、年齢も 0 に戻す。
//!   HiGHS 1.16.1 は基底の状態だけを見て、根の終わり (`removeObsoleteRows`) に外し、年齢 (`performAging`) も足す
//!
//! 行ごとの族は、根のループで足したときの番号 ([`super::separation`] の `add_cut_rows` の `next_cut_id`) で覚える。
//! ほかの経路で入った行 (再スタートの持ち込み・裏のループの写しなど) は「other」に数える。外側の主の根のループだけ (サブ MIP・裏のループは数えない)。
//! 木の中 (主のスレッドの `age_cuts`、ノード数が 2 の冪を越えるたび) では、LP のカットの行の内訳と、根の終わりに退化していた行の
//! 今の状態 (張り付き・緩い・退化・LP の外) を出す。

use super::separation::sepprof::{NSRC, SRC_NAMES};
use std::cell::RefCell;
use crate::fixhash::HashMap;

thread_local! {
    static FAM: RefCell<HashMap<u64, u8>> = RefCell::new(HashMap::default());
    /// 根のループの終わりに退化していた行の番号 (木の中でどうなるかを追う)
    static ROOT_DEG: RefCell<crate::fixhash::HashSet<u64>> = RefCell::new(crate::fixhash::HashSet::default());
    /// 木の中で数えた最後のノード数 (2 の冪ごとに出す)
    static LAST_NODE: std::cell::Cell<u64> = const { std::cell::Cell::new(0) };
}

/// 根のループの終わりに退化していた行の番号を覚える
pub(super) fn mark_root_degen(ids: Vec<u64>) {
    ROOT_DEG.with(|r| *r.borrow_mut() = ids.into_iter().collect());
    LAST_NODE.with(|c| c.set(0));
}

/// 根の終わりに退化していた行か
pub(super) fn was_root_degen(id: u64) -> bool {
    ROOT_DEG.with(|r| r.borrow().contains(&id))
}

/// 根の終わりに退化していた行の数
pub(super) fn root_degen_len() -> usize {
    ROOT_DEG.with(|r| r.borrow().len())
}

/// 木の中で、ノード数 `nodes` で数えるか (2 の冪を越えるたびに 1 回)
pub(super) fn tree_tick(nodes: u64) -> bool {
    LAST_NODE.with(|c| {
        let last = c.get();
        let next = if last == 0 { 1 } else { last * 2 };
        if nodes >= next {
            c.set(next.max(nodes.next_power_of_two()));
            true
        } else {
            false
        }
    })
}

/// 診断を使うか
pub(super) fn on() -> bool {
    env_str!("ENOMOTO_MIP_DEBUG_ROWDEG").is_some_and(|v| v != "0")
}

/// 根のループの始めに覚えを消す (再スタートの後は番号が 0 から振り直される)
pub(super) fn reset() {
    FAM.with(|f| f.borrow_mut().clear());
    ROOT_DEG.with(|r| r.borrow_mut().clear());
}

/// 足した行の族を覚える (`id0` から順に `fams` の数だけ)
pub(super) fn note_added(id0: u64, fams: &[u8]) {
    FAM.with(|f| {
        let mut f = f.borrow_mut();
        for (k, &c) in fams.iter().enumerate() {
            f.insert(id0 + k as u64, c);
        }
    });
}

/// 行の族 (覚えがなければ `NSRC` = other)
pub(super) fn family_of(id: u64) -> usize {
    FAM.with(|f| f.borrow().get(&id).map_or(NSRC, |&c| c as usize))
}

/// 数え: 族 (NSRC + 1) × 区分 (張り付き・緩い・退化) の行数と非零の数
#[derive(Default)]
pub(super) struct Count {
    pub(super) rows: [[u64; 3]; NSRC + 1],
    pub(super) nnz: [[u64; 3]; NSRC + 1],
}

impl Count {
    pub(super) fn add(&mut self, fam: usize, class: usize, nnz: usize) {
        self.rows[fam][class] += 1;
        self.nnz[fam][class] += nnz as u64;
    }

    /// 1 行の表示 (族ごとに 張り付き/緩い/退化、行数のあるものだけ。最後に合計と退化の非零)
    pub(super) fn line(&self) -> String {
        let mut s = String::new();
        let mut tot = [0u64; 3];
        let mut tnnz = [0u64; 3];
        for f in 0..=NSRC {
            let r = self.rows[f];
            for c in 0..3 {
                tot[c] += r[c];
                tnnz[c] += self.nnz[f][c];
            }
            if r.iter().sum::<u64>() > 0 {
                let name = if f < NSRC { SRC_NAMES[f] } else { "other" };
                s.push_str(&format!(" {name} {}/{}/{}", r[0], r[1], r[2]));
            }
        }
        format!("total tight/slack/degenerate {}/{}/{} (nnz {}/{}/{}) |{s}", tot[0], tot[1], tot[2], tnnz[0], tnnz[1], tnnz[2])
    }
}
