//! 診断 `ENOMOTO_MIP_TABSTR_DUMP=接頭辞` (既定は切、analysis/cutcount_20261230/tab): 外側の根のカットのループの各ラウンドで、選ぶ前の
//! 候補と、その候補を作った LP (カットの行を含む)・基底・大域の境界を覚えておき、次の 2 つだけをファイルに書く。動きは変えない。
//!
//! - `<接頭辞>_a.bin`: 最初のループの最初のラウンド (根の LP の直後)
//! - `<接頭辞>_b<再開の回数>.bin`: ループの最後のラウンド (同じ番号なら後のもので上書き)
//!
//! 形 (リトルエンディアン): 見出し u64 × 8 (印 0x54414253、n、m、元の行の数、行列の非零、候補の数、候補の非零、基底の長さ)、
//! f64 × 3 (目的の定数、向き、LP の目的の値 (定数なし))、列の下限・上限・費用・x (f64 × n)、整数の印・カットで整数とみなす印 (u8 × n)、
//! 行の下限・上限 (f64 × m)、行の始まり (u64 × (m + 1))、列番号 (u32)、係数 (f64)、基底の番号 (u32、論理変数は n + 行)、
//! 候補の出どころ (u8)・右辺 (f64)・始まり (u64)・列番号 (u32)・係数 (f64)。

use super::lp_api::MipLp;
use super::problem::MipProblem;
use std::cell::RefCell;

thread_local! {
    static LAST: RefCell<Option<Vec<u8>>> = const { RefCell::new(None) };
}

fn val() -> Option<&'static str> {
    env_str!("ENOMOTO_MIP_TABSTR_DUMP").filter(|v| !v.is_empty())
}

pub(crate) fn on() -> bool {
    val().is_some()
}

/// 1 ラウンド分を覚える。`first` (ループの最初のラウンド) なら問題を `_pre<再開の回数>.mps` に、再開の前なら `_a.bin` も書く
pub(crate) fn note<L: MipLp>(restarts: usize, first: bool, p: &MipProblem, lp: &L, x: &[f64], cut_int: &[bool], cands: &[(u8, f64, Vec<(usize, f64)>)]) {
    let Some(prefix) = val() else { return };
    let (n, m) = (p.n, lp.num_rows());
    let basis = lp.basis_cols().unwrap_or_default();
    let nnz: usize = (0..m).map(|i| lp.row_ref(i).len()).sum();
    let cnz: usize = cands.iter().map(|c| c.2.len()).sum();
    let mut o: Vec<u8> = Vec::with_capacity(128 + 42 * n + 28 * m + 12 * (nnz + cnz) + 17 * cands.len());
    for v in [0x5441_4253usize, n, m, p.m, nnz, cands.len(), cnz, basis.len()] {
        o.extend((v as u64).to_le_bytes());
    }
    let f = |o: &mut Vec<u8>, it: &mut dyn Iterator<Item = f64>| it.for_each(|v| o.extend(v.to_le_bytes()));
    let u = |o: &mut Vec<u8>, it: &mut dyn Iterator<Item = usize>| it.for_each(|v| o.extend((v as u32).to_le_bytes()));
    let starts = |o: &mut Vec<u8>, it: &mut dyn Iterator<Item = usize>| {
        let mut s = 0u64;
        o.extend(s.to_le_bytes());
        for l in it {
            s += l as u64;
            o.extend(s.to_le_bytes());
        }
    };
    f(&mut o, &mut [p.offset, p.sense_sign, lp.objective()].into_iter());
    f(&mut o, &mut (0..n).map(|j| lp.col_bounds(j).0));
    f(&mut o, &mut (0..n).map(|j| lp.col_bounds(j).1));
    f(&mut o, &mut lp.costs().into_iter().take(n));
    f(&mut o, &mut x.iter().copied().take(n));
    o.extend(p.is_int.iter().map(|&b| b as u8));
    o.extend((0..n).map(|j| cut_int.get(j).copied().unwrap_or(p.is_int[j]) as u8));
    f(&mut o, &mut (0..m).map(|i| lp.row_bounds(i).0));
    f(&mut o, &mut (0..m).map(|i| lp.row_bounds(i).1));
    starts(&mut o, &mut (0..m).map(|i| lp.row_ref(i).len()));
    u(&mut o, &mut (0..m).flat_map(|i| lp.row_ref(i).iter().map(|t| t.0)));
    f(&mut o, &mut (0..m).flat_map(|i| lp.row_ref(i).iter().map(|t| t.1)));
    u(&mut o, &mut basis.into_iter());
    o.extend(cands.iter().map(|c| c.0));
    f(&mut o, &mut cands.iter().map(|c| c.1));
    starts(&mut o, &mut cands.iter().map(|c| c.2.len()));
    u(&mut o, &mut cands.iter().flat_map(|c| c.2.iter().map(|t| t.0)));
    f(&mut o, &mut cands.iter().flat_map(|c| c.2.iter().map(|t| t.1)));
    if first {
        if restarts == 0 {
            let _ = std::fs::write(format!("{prefix}_a.bin"), &o);
        }
        let _ = p.write_mps(&format!("{prefix}_pre{restarts}.mps"));
    }
    LAST.with(|l| *l.borrow_mut() = Some(o));
}

/// ループの終わり: 覚えた最後のラウンドを書く
pub(crate) fn end(restarts: usize) {
    let Some(prefix) = val() else { return };
    if let Some(o) = LAST.with(|l| l.borrow_mut().take()) {
        let _ = std::fs::write(format!("{prefix}_b{restarts}.bin"), o);
    }
}
