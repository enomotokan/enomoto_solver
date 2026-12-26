//! 求解を回すスレッドのスタックの大きさと、残りの見張り (analysis/memtree_20261224 の 5.26 節)。
//!
//! 再スタートは求解の中から次の求解を呼ぶ入れ子で、1 段で約 205 KB (`solve_with` 135・`solve_problem` 40 など) を使う。再スタートの回数の上限は
//! 既定ではない (`noconst_pre` の `rstmax`) ので、スレッドの既定の 2 MB では再スタート 6 回とサブ MIP 2 段であふれて落ちた。
//! - 大きさは [`SOLVE_STACK`] (64 MB)。どの OS でも取るのは番地だけで、触った分しか実メモリにならない (Linux・macOS は `mmap` のスタック、Windows は
//!   Rust の標準ライブラリが `STACK_SIZE_PARAM_IS_A_RESERVATION` で予約だけにする)。作るスレッドのスタックには `ulimit -s` の上限も効かない。
//!   ただし `ulimit -v` と、Linux の `overcommit_memory=2` では番地の分も数えられるので、むやみに大きくしない。作れなければ呼び出し側の
//!   スレッドで解く (下の見張りが効く)
//! - どんな大きさでも深さに上限がなければ足りなくなるので、残りが少なければ再スタートをやめる ([`room`])。やめても今の木をそのまま続けるだけで、
//!   答えは正しい (回数の上限に達したときと同じ)

use std::cell::Cell;

pub(crate) const SOLVE_STACK: usize = 64 << 20;
/// 大きさの分からないスレッド (呼び出し側のスレッドで解くとき) に見込む大きさ。Windows の主スレッドの既定が 1 MB
const UNKNOWN: usize = 1 << 20;
/// 再スタートの先の 1 段と、その中のサブ MIP・LP などのために残す分
const RESERVE: usize = 4 << 20;

thread_local! {
    /// (スタックの始まりに近い番地, 大きさ)。大きさ 0 は未設定
    static TOP: Cell<(usize, usize)> = const { Cell::new((0, 0)) };
}

/// 今のスタックの深さの目安 (この関数の局所変数の番地)
#[inline(never)]
fn here() -> usize {
    let x = 0u8;
    std::hint::black_box(&x) as *const u8 as usize
}

/// `size` のスタックで作ったスレッドの始めに呼ぶ
pub(crate) fn enter(size: usize) {
    TOP.with(|t| t.set((here(), size)));
}

/// 求解の入口で呼ぶ。大きさの分からないスレッドなら、これまでで一番浅い所を始まりとみなす
pub(crate) fn touch() {
    let h = here();
    TOP.with(|t| {
        let (top, size) = t.get();
        if size == 0 || size == UNKNOWN && h > top {
            t.set((h, UNKNOWN));
        }
    });
}

/// もう 1 段入れ子にしてよいだけスタックが残っているか
pub(crate) fn room() -> bool {
    touch();
    let (top, size) = TOP.with(|t| t.get());
    // 試し用: 見張りの見込む大きさ (KB) を小さくする
    let size = size.min(tunable!("ENOMOTO_T_MIP_STACK_BUDGET_KB", SOLVE_STACK >> 10, usize) << 10);
    top.saturating_sub(here()) + RESERVE.min(size / 2) <= size
}

#[cfg(test)]
mod tests {
    use super::*;

    #[inline(never)]
    fn deep(k: usize) -> bool {
        let mut pad = [k as u8; 64 << 10];
        std::hint::black_box(&mut pad);
        let r = if k == 0 { room() } else { deep(k - 1) };
        r && std::hint::black_box(&pad)[0] == k as u8
    }

    #[test]
    fn room_runs_out_before_the_stack_does() {
        std::thread::Builder::new()
            .stack_size(SOLVE_STACK)
            .spawn(|| {
                // 大きさが分からなければ 1 MB とみなす
                assert!(deep(2));
                assert!(!deep(12));
                enter(SOLVE_STACK);
                assert!(deep(12));
                assert!(deep(800));
                assert!(!deep(980));
            })
            .unwrap()
            .join()
            .unwrap();
    }
}
