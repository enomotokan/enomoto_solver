//! 試作 `ENOMOTO_MIP_FJLCG` の文字 `y` (既定は切、analysis/structheur_20261218 の優先順 5。HEAD5 経由の利用者の依頼):
//! min-max の目的の二分を FJLCG の腕 ([`super::fjlcg::A_MM`]) として回す。
//!
//! - 型の判定 ([`detect`]): 目的に非零の係数がある列がちょうど 1 本 (z、係数は正、最小化) のとき、z が入る行の割合 s (行の数で割る)。
//!   s が 0 (z がどの行にも入らない) か、目的の列が 2 本以上なら腕を作らない。s は腕の Thompson 抽出の点数の重みにする
//!   ([`super::fjlcg::Alloc::set_weight`])。固定の閾値は使わない。GZRx の型の割合の部品が届くまでの仮の数え方
//!   (analysis/structheur_20261218 の 2 節の「min-max: 目的が 1 列だけのとき、その列が入る行の割合」と同じ)。
//! - 1 回 ([`Bis::target`]・[`Bis::note`]): z の上限を T = z* − f (z* − L) に締めた問題を、スレッドの最良の解 (z* の解) から Local-MIP で直す
//!   (違反を減らす探索。z の行 z ≥ Σ a x が破れるので、x を動かして z ≤ T に収める)。L は z の下限 (有限のとき。無限なら 0 と z* の小さい方)。
//!   z ≤ T の解が出れば f をそのまま (次はその解の z* から同じ割合)、出なければ f を半分にする (z* に寄る)。f の始めは 1/2 (二分)。
//!   時間は FJLCG の 1 切れ (FJ と同じ秒) で、FJLCG の枠の中。腕は 4T の PRECHAIN の FJLCG のスレッドの中だけで回り、1T では回らない
//!   (FJLCG のスレッドが 1T では動かない)。
//! - turia・toguru (min-max 型、analysis/typegap_20261214 の候補 B) を狙う。目的の値を決め打って実行可能性の問題にすると、Local-MIP の
//!   目的の行 (lift の手で少しずつ締める) より大きく跳べる。
use super::problem::MipProblem;

/// 試作を使うか (`ENOMOTO_MIP_FJLCG` に `y`)
pub(crate) fn on() -> bool {
    super::fjlcg::has('y')
}

/// min-max の型: 目的の列 `jz` と、z が入る行の割合 `s` (0 より大きい)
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
    if !(p.cost[jz] > 0.0) || p.m == 0 {
        return None;
    }
    let k = p.rows.iter().filter(|r| r.iter().any(|&(j, _)| j == jz)).count();
    (k > 0).then(|| (jz, k as f64 / p.m as f64))
}

/// 二分の状態 (スレッドの版ごと)
pub(crate) struct Bis {
    pub jz: usize,
    pub s: f64,
    /// 目標の割合 f (z* から下界までの何割を下げるか)
    f: f64,
    /// 通しの記録 [回, 当たった回]
    pub n: [u64; 2],
}

impl Bis {
    pub(crate) fn new(jz: usize, s: f64) -> Self {
        Bis { jz, s, f: 0.5, n: [0, 0] }
    }

    /// 今の最良の z の値 `zs` (列の値) と z の下限 `lo` から、目標の上限 T。下げる幅がなければ `None`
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
        assert!((s - 2.0 / 3.0).abs() < 1e-12);
        // 目的の列が 2 本なら型に当たらない
        let q = prob(vec![1.0, 1.0, 0.0], vec![vec![(0, -1.0), (1, 3.0)]]);
        assert!(detect(&q).is_none());
    }

    #[test]
    fn halves_on_miss() {
        let mut b = Bis::new(0, 1.0);
        assert_eq!(b.target(100.0, 0.0), Some(50.0));
        b.note(false);
        assert_eq!(b.target(100.0, 0.0), Some(75.0));
        b.note(true);
        assert_eq!(b.target(80.0, 0.0), Some(60.0));
    }
}
