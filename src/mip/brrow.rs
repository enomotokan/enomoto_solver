//! 試作 `ENOMOTO_MIP_BRROW` (既定は切、analysis/brrow_20270101、利用者の案): 左辺が小数の行で分ける分枝。
//!
//! 整数列だけ・係数を誤差なしで整数に直せる行 `i` の左辺を、係数の最大公約数の刻み `g` で割った `t = a x / g` は、整数解ではいつも整数。
//! 今の LP 解で `t` が小数なら `t <= ⌊t⌋` と `t >= ⌈t⌉` で分けられる。分枝の変数として論理変数の番号 `n + i` を使い、列の候補と同じ点数・
//! 同じ強分枝の枠で競わせる。行は足さず、行の上下限を節の中だけ変える (LP: [`crate::simplex::mip_lp::TwoStageLp::set_row_units`]、
//! 定義域: [`super::domain::Domain::set_row_units`])。
//!
//! 値の文字: `1` (ほかの文字だけでもよい) で使う。`f` は候補があれば必ず行で分ける (fuzz 用)。`p` は節だけの行の上下限が LP にある間も、
//! 大域の行の上下限だけから作る証明を許す (証明の右辺は [`super::lp_api::MipLp::row_bounds`] = 大域の値から計算するので正しい)
use super::lp_api::MipLp;
use super::domain::FEASTOL;
use super::problem::MipProblem;
use super::solver::Solver;
use std::sync::atomic::{AtomicU64, Ordering::Relaxed};
use std::sync::Arc;

/// 使うか
pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_BRROW").is_some_and(|v| !matches!(v, "" | "0" | "off"))
}

pub(crate) fn has(c: char) -> bool {
    env_str!("ENOMOTO_MIP_BRROW").is_some_and(|v| v.contains(c))
}

/// 数え: [候補に行があった分枝の選び, 行で分けた節, 強分枝で片側が閉じて締めた行, 強分枝で測った行, 候補の行の延べ]
static STATS: [AtomicU64; 5] = [const { AtomicU64::new(0) }; 5];

pub(crate) fn count(k: usize, v: u64) {
    if v != 0 {
        STATS[k].fetch_add(v, Relaxed);
    }
}

pub(crate) fn report(nodes: u64) {
    let g = |k: usize| STATS[k].load(Relaxed);
    eprintln!("BRROW: nodes {nodes} selections_with_rows {} branched_on_rows {} row_sides_closed {} rows_strong_branched {} row_candidates {}", g(0), g(1), g(2), g(3), g(4));
}

/// 分けられる行の表
pub(crate) struct Units {
    /// 行ごとの左辺の刻み (分けない行は 0)
    pub g: Arc<Vec<f64>>,
    /// 分けられる行と、左辺を整数とみなす許容 (列の許容 `FEASTOL` × 係数の絶対値の和 ÷ 刻み)
    rows: Vec<(usize, f64)>,
}

/// 係数を誤差なしで整数に直した (2 の冪を掛けて整数になる) ときの最大公約数を、元の尺度に戻した値。直せなければ `None`
fn unit(row: &[(usize, f64)]) -> Option<f64> {
    // 倍精度の数は必ず 2 の冪倍で整数になる。整数の大きさが 2^53 を越えるものだけ外す (左辺の和が正確に表せない)
    let mut e = 0i32;
    for &(_, a) in row {
        if !a.is_finite() || a == 0.0 {
            return None;
        }
        while (a * 2f64.powi(e)).fract() != 0.0 {
            e += 1;
            if e > 52 {
                return None;
            }
        }
    }
    let s = 2f64.powi(e);
    let (mut g, mut sum) = (0u64, 0.0f64);
    for &(_, a) in row {
        let v = (a * s).abs();
        sum += v;
        if sum > 2f64.powi(53) {
            return None;
        }
        let (mut x, mut y) = (v as u64, g);
        while y != 0 {
            (x, y) = (y, x % y);
        }
        g = x;
    }
    (g > 0).then(|| g as f64 / s)
}

impl Units {
    fn new(p: &MipProblem) -> Option<Units> {
        let mut g = vec![0.0; p.m];
        let mut rows = Vec::new();
        for i in 0..p.m {
            let r = &p.rows[i];
            // 1 列の行は列の分枝と同じ、左辺の値が決まっている行は小数にならない、両側とも無限の行は LP にない
            if r.len() < 2 || p.row_lo[i] == p.row_up[i] || !(p.row_lo[i].is_finite() || p.row_up[i].is_finite()) || !r.iter().all(|&(j, _)| p.is_int[j]) {
                continue;
            }
            let Some(u) = unit(r) else { continue };
            let tol = FEASTOL * r.iter().map(|&(_, a)| a.abs() / u).sum::<f64>();
            if tol < 0.5 {
                g[i] = u;
                rows.push((i, tol));
            }
        }
        (!rows.is_empty()).then(|| Units { g: Arc::new(g), rows })
    }
}

impl<L: MipLp> Solver<'_, L> {
    /// 求解の始めに 1 回: 行の刻みの表を作り、LP・定義域・擬似費用に行の置き場を用意する。サブ MIP では使わない
    pub(super) fn brrow_init(&mut self) {
        if !on() || self.params.submip {
            return;
        }
        let Some(u) = Units::new(self.p) else { return };
        self.dom.set_row_units(u.g.clone());
        self.lp.set_row_units(u.g.clone());
        self.pc.set_rows(self.p.m);
        if self.params.verbose && self.snap.is_none() {
            eprintln!("MIP: BRROW: {} of {} rows can be branched on", u.rows.len(), self.p.m);
        }
        self.brrow = Some(Arc::new(u));
    }

    /// 今の LP 解で左辺が小数の行の (列 `n + i`, 左辺 ÷ 刻み)。両側の子が行の今の上下限の中に値を持つものだけ
    /// (片側が空なら、分枝でなく行の締めにあたる)
    pub(super) fn brrow_cands(&mut self) -> Vec<(usize, f64)> {
        let Some(u) = self.brrow.clone() else { return Vec::new() };
        let p = self.p;
        // LP を作り直した後でも刻みを必ず持たせる (共有の表を指すだけ)
        self.lp.set_row_units(u.g.clone());
        let act = self.lp.row_activities();
        crate::ticks::add(crate::ticks::HEUR, u.rows.len() as u64);
        let mut out = Vec::new();
        for &(i, tol) in &u.rows {
            let g = u.g[i];
            let t = act[i] / g;
            if (t - t.round()).abs() <= tol {
                continue;
            }
            let (dn, up) = (t.floor(), t.ceil());
            let (l, h) = self.dom.bounds_of(p.n + i);
            // LP の行が外されている (両側とも無限) か、境界が問題の行と違うなら使わない
            if dn < l || up > h || dn * g < p.row_lo[i] || up * g > p.row_up[i] || self.lp.row_bounds(i) != (p.row_lo[i], p.row_up[i]) {
                continue;
            }
            out.push((p.n + i, t));
        }
        count(0, !out.is_empty() as u64);
        count(4, out.len() as u64);
        out
    }

    /// 点 `x` での列 `j` の値。`j >= n` なら行の左辺 ÷ 刻み
    pub(super) fn brrow_val(&self, x: &[f64], j: usize) -> f64 {
        if j < self.p.n {
            return x[j];
        }
        let i = j - self.p.n;
        let g = self.brrow.as_ref().map_or(1.0, |u| u.g[i]);
        self.p.rows[i].iter().map(|&(k, a)| a * x[k]).sum::<f64>() / g
    }

    /// 今の LP 解での列 `j` の値 ([`Self::brrow_val`] と同じ)
    pub(super) fn brrow_lp_val(&self, j: usize) -> f64 {
        if j < self.p.n {
            return self.lp.col_value(j);
        }
        let i = j - self.p.n;
        let g = self.brrow.as_ref().map_or(1.0, |u| u.g[i]);
        self.p.rows[i].iter().map(|&(k, a)| a * self.lp.col_value(k)).sum::<f64>() / g
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn units_are_exact() {
        assert_eq!(unit(&[(0, 6.0), (1, -9.0), (2, 15.0)]), Some(3.0));
        assert_eq!(unit(&[(0, 0.5), (1, 1.25)]), Some(0.25));
        assert_eq!(unit(&[(0, 1.0), (1, 1.0)]), Some(1.0));
        // 0.1 は 2 の冪倍では整数の範囲に収まらない
        assert_eq!(unit(&[(0, 0.1), (1, 0.2)]), None);
    }
}
