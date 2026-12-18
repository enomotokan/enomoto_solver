//! 試作 `ENOMOTO_MIP_ALNS_ARMS` の文字 `z` (既定は切、analysis/structheur_20261218 の優先順 5。HEAD5 経由の利用者の依頼):
//! min-max の目的の二分を ALNS-CP の近傍 15 ([`super::alns_cp`]) として回す。
//!
//! - 型の判定 ([`detect`]): 目的に非零の係数がある列がちょうど 1 本 (z、係数は正、最小化) のとき、z が入る行の割合 s (行の数で割る)。
//!   割合は GZRx の型の判定 ([`super::structype::analyze`] の `shares.minmax`)。s が 0 か、目的の列が 2 本以上なら近傍を作らない (その求解では
//!   候補から外す)。s は ALNS-CP の腕の重み ([`super::alns_cp::AlnsCp::w`]) にする。固定の閾値は使わない。
//! - 1 回: 外す列は `random` と同じ (難しさ d の割合を乱数で)。サブ MIP の打ち切り値を暫定解ではなく目標 T = z* − f (z* − L) にする
//!   ([`Bis::target`])。目的が z の 1 列だけなので、打ち切り値 T は z ≤ T と同じ。z ≤ T の解が出れば f をそのまま (次はその解から同じ割合)、
//!   出なければ f を半分にする (z* に寄る、[`Bis::note`])。f の始めは 1/2 (二分)。L は根の下界と z の下限の大きい方。
//! - 時間は ALNS-CP の UCB の枠 (成果 ÷ 手間) の中。木の中で 1T・4T とも回る。
//! - 初めは FJLCG の腕 (PRECHAIN の FJ・Local-MIP のスレッド) として作ったが、そのスレッドは根の終わりで止まり (turia 約 20 秒)、
//!   1 回も回らなかった (analysis/structheur_20261218/minmax/README.md)。
use super::problem::MipProblem;

/// min-max の型: 目的の列 `jz` と、型の割合 `s` ([`super::structype::analyze`] の `shares.minmax`、0 より大きいとき)。
/// 列の番号は目的に非零の係数がある列がちょうど 1 本 (係数は正、最小化) のときのそれ
pub(crate) fn detect(p: &MipProblem) -> Option<(usize, f64)> {
    let mut jz = None;
    for j in 0..p.n {
        if p.cost[j] != 0.0 {
            if jz.is_some() {
                return None;
            }
            jz = Some(j);
        }
    }
    let jz = jz?;
    if !(p.cost[jz] > 0.0) {
        return None;
    }
    let s = super::structype::analyze(p).shares.minmax;
    (s > 0.0).then_some((jz, s))
}

/// 二分の状態 (スレッドの版ごと)
#[derive(Clone, Copy)]
pub(crate) struct Bis {
    /// 目標の割合 f (z* から下界までの何割を下げるか)
    f: f64,
    /// 通しの記録 [回, 当たった回]
    pub n: [u64; 2],
}

impl Bis {
    pub(crate) const fn new() -> Self {
        Bis { f: 0.5, n: [0, 0] }
    }

    /// 今の最良の値 `zs` と下界 `lo` (同じ空間) から、目標の上限 T。下げる幅がなければ `None`
    pub(crate) fn target(&self, zs: f64, lo: f64) -> Option<f64> {
        let l = if lo.is_finite() { lo } else { zs.min(0.0) };
        let t = zs - self.f * (zs - l);
        (zs - t > 1e-9 * zs.abs().max(1.0)).then_some(t)
    }

    /// 1 回の結果: z ≤ T の解が出たか
    pub(crate) fn note(&mut self, hit: bool) {
        self.n[0] += 1;
        if hit {
            self.n[1] += 1;
        } else {
            self.f *= 0.5;
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn prob(cost: Vec<f64>, rows: Vec<Vec<(usize, f64)>>) -> MipProblem {
        let n = cost.len();
        let m = rows.len();
        let mut up = vec![1.0; n];
        up[0] = f64::INFINITY;
        let mut is_int = vec![true; n];
        is_int[0] = false;
        MipProblem::from_rows(vec![0.0; n], up, cost, 0.0, 1.0, is_int, rows, vec![f64::NEG_INFINITY; m], vec![0.0; m])
    }

    #[test]
    fn detects_single_objective_column() {
        // min z、z ≥ 3 x1 と z ≥ 5 x2 (−z + 3 x1 ≤ 0 など) と x1 + x2 ≤ 1
        let p = prob(vec![1.0, 0.0, 0.0], vec![vec![(0, -1.0), (1, 3.0)], vec![(0, -1.0), (2, 5.0)], vec![(1, 1.0), (2, 1.0)]]);
        let (jz, s) = detect(&p).unwrap();
        assert_eq!(jz, 0);
        assert!(s > 0.0 && s <= 1.0);
        // 目的の列が 2 本なら型に当たらない
        let q = prob(vec![1.0, 1.0, 0.0], vec![vec![(0, -1.0), (1, 3.0)]]);
        assert!(detect(&q).is_none());
    }

    #[test]
    fn halves_on_miss() {
        let mut b = Bis::new();
        assert_eq!(b.target(100.0, 0.0), Some(50.0));
        b.note(false);
        assert_eq!(b.target(100.0, 0.0), Some(75.0));
        b.note(true);
        assert_eq!(b.target(80.0, 0.0), Some(60.0));
    }
}
