//! 試作 `ENOMOTO_MIP_LOCKFILL` (既定は切、analysis/lockfill_20261213、親 HEAD5 経由の利用者の依頼): 最初の暫定解を出す発見法として、
//! 「ロックの向きに固定して LCG で埋める」形。
//!
//! 1. ロックの数え ([`lock_lits`]): 各整数列について、上げても破らない行 (上へのロックがない) だけなら上端に、下げても破らない行
//!    (下へのロックがない) だけなら下端に置く。目的の向きは見ない。chromaticindex の c_k (x ≤ c_k の行にしか出ない) は 1 に置かれる。
//! 2. 置いた値を仮定にして、残りを LCG の探索役で目的を外した実行可能性だけ解く (打ち切り値なし。暫定解がない間に呼ぶので刈りの上限も
//!    ない)。矛盾したら、矛盾の核の列の仮定を外して解き直す (LCGPRIMAL の腕 2・3 と同じ形)。手間の予算は ticks で決める
//!    ([`budget`]、決め打ちの秒は使わない)。
//! 3. 解が出たら暫定解として渡し (探索役の `on_solution` → `try_incumbent`)、以後は今の道に戻る。
//!
//! 呼ぶ場所は前処理の後・根の LP の前 (暫定解がまだないとき、主のスレッドの最初の求解だけ。[`super::solver`] の `lockfill_run`)。
//! 仮定は決定として置くので、学んだ節は仮定に頼らない (仮定の否定を文字に含む)。打ち切り値がないので大域的に正しく、今の LCG の節と
//! 同じ道で木に渡す。
//! 値:
//! - `1` (など、`0`・`off` 以外): 入。
use super::conflict_pool::Lit;
use super::problem::MipProblem;

/// 入か
pub(crate) fn on() -> bool {
    static V: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *V.get_or_init(|| env_str!("ENOMOTO_MIP_LOCKFILL").is_some_and(|v| v != "0" && v != "off"))
}

/// 手間の予算 (ticks): ここまでの求解 (前処理を含む) の手間 × `ENOMOTO_T_MIP_LOCKFILL_FRAC` (既定 0.5)。
/// 前処理の LCG の最初の回 (それまでの手間と同じ長さ) と同じく、それまでの手間に比べた長さで決める
pub(crate) fn budget() -> f64 {
    tunable!("ENOMOTO_T_MIP_LOCKFILL_FRAC", 0.5, f64) * crate::ticks::total()
}

/// ロックの向きの仮定の数え
#[derive(Default, Debug, Clone, Copy)]
pub(crate) struct LockStats {
    /// 決まっていない整数列
    pub free_int: usize,
    /// 上へのロックがなく上端に置いた列
    pub up: usize,
    /// 下へのロックがなく下端に置いた列
    pub down: usize,
    /// どちらのロックもない列 (下端が有限なら下端、なければ上端に置いた。`down`・`up` にも数える)
    pub none: usize,
}

/// 境界 `lo`・`up` の下で、ロックの向きに置く整数列の仮定 (文字: (列, 上か, 値)。上端に置くなら `x ≥ up`、下端なら `x ≤ lo`)。
/// 連続列は置かない (葉の LP が決める)。決まった列・置く側の境界が無限の列も置かない
pub(crate) fn lock_lits(p: &MipProblem, lo: &[f64], up: &[f64]) -> (Vec<Lit>, LockStats) {
    // 列ごとの上へのロック・下へのロックの有無
    let mut lk_up = vec![false; p.n];
    let mut lk_dn = vec![false; p.n];
    for i in 0..p.m {
        let (fl, fu) = (p.row_lo[i].is_finite(), p.row_up[i].is_finite());
        for &(j, a) in &p.rows[i] {
            if a > 0.0 {
                lk_up[j] |= fu;
                lk_dn[j] |= fl;
            } else if a < 0.0 {
                lk_up[j] |= fl;
                lk_dn[j] |= fu;
            }
        }
    }
    let mut st = LockStats::default();
    let mut lits = Vec::new();
    for j in 0..p.n {
        if !p.is_int[j] || lo[j] >= up[j] {
            continue;
        }
        st.free_int += 1;
        if !lk_up[j] && !lk_dn[j] {
            st.none += 1;
        }
        if !lk_up[j] && up[j].is_finite() && (lk_dn[j] || !lo[j].is_finite()) {
            lits.push((j, false, up[j]));
            st.up += 1;
        } else if !lk_dn[j] && lo[j].is_finite() {
            lits.push((j, true, lo[j]));
            st.down += 1;
        }
    }
    (lits, st)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// x1 + x2 ≤ c (c は x ≤ c の行にしか出ない) → c は上端、x は下へのロックがないので下端
    #[test]
    fn locks_of_color_rows() {
        // 列: x1, x2, c。行: x1 + x2 - c ≤ 0
        let p = MipProblem::from_rows(vec![0.0; 3], vec![1.0; 3], vec![1.0; 3], 0.0, 1.0, vec![true; 3], vec![vec![(0, 1.0), (1, 1.0), (2, -1.0)]], vec![f64::NEG_INFINITY], vec![0.0]);
        let (l, st) = lock_lits(&p, &p.col_lo, &p.col_up);
        assert_eq!(st.free_int, 3);
        assert!(l.contains(&(2, false, 1.0)));
        assert!(l.contains(&(0, true, 0.0)) && l.contains(&(1, true, 0.0)));
    }

    /// 等式の列は両側にロックがあるので置かない
    #[test]
    fn equality_locks_both() {
        let p = MipProblem::from_rows(vec![0.0; 2], vec![1.0; 2], vec![0.0; 2], 0.0, 1.0, vec![true; 2], vec![vec![(0, 1.0), (1, 1.0)]], vec![1.0], vec![1.0]);
        let (l, st) = lock_lits(&p, &p.col_lo, &p.col_up);
        assert!(l.is_empty());
        assert_eq!(st.free_int, 2);
    }
}
