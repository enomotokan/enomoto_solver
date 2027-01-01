//! 試作 `ENOMOTO_MIP_BRROW` (既定は切、analysis/brrow_20270101、利用者の案): 左辺が小数の行で分ける分枝。
//!
//! 整数列だけ・係数を誤差なしで整数に直せる行 `i` の左辺を、係数の最大公約数の刻み `g` で割った `t = a x / g` は、整数解ではいつも整数。
//! 今の LP 解で `t` が小数なら `t <= ⌊t⌋` と `t >= ⌈t⌉` で分けられる。分枝の変数として論理変数の番号 `n + i` を使い、列の候補と同じ点数・
//! 同じ強分枝の枠で競わせる。行は足さず、行の上下限を節の中だけ変える (LP: [`crate::simplex::mip_lp::TwoStageLp::set_row_units`]、
//! 定義域: [`super::domain::Domain::set_row_units`])。`b` は観測のない候補の初めの予測を罰金 (双対単体法 1 歩分の伸び) にする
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

/// 数え: [候補に行があった分枝の選び, 行で分けた節, 強分枝で片側が閉じて締めた行, 強分枝で測った行, 候補の行の延べ, 罰金を出した候補, その μ 秒]
static STATS: [AtomicU64; 7] = [const { AtomicU64::new(0) }; 7];

pub(crate) fn count(k: usize, v: u64) {
    if v != 0 {
        STATS[k].fetch_add(v, Relaxed);
    }
}

pub(crate) fn report(nodes: u64) {
    let g = |k: usize| STATS[k].load(Relaxed);
    eprintln!("BRROW: nodes {nodes} selections_with_rows {} branched_on_rows {} row_sides_closed {} rows_strong_branched {} row_candidates {} penalties {} penalty_secs {:.2}", g(0), g(1), g(2), g(3), g(4), g(5), g(6) as f64 * 1e-6);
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

    /// 候補のうち片側でも観測がないものについて、双対単体法 1 歩分の伸びを単位あたりで [下, 上] に出す (罰金。Driebeek 1966・Tomlin 1971、
    /// 並べ方としての当たりは analysis/treecnt_20270101 の 1.3 節)。基底にある `x_k` の単体表の行 `x_k + Σ ᾱ_j x_j = β` で、動ける非基底の
    /// 変数の比 |d_j| / |ᾱ_j| の最小が 1 単位動かす費用。BTRAN は候補ごとに 1 回。動かせる変数がない側 (子は実行不能) は打ち切り値までの隙間
    pub(super) fn brrow_penalties(&mut self, cands: &[(usize, f64, f64)], node_obj: f64) -> crate::fixhash::HashMap<usize, [f64; 2]> {
        use crate::mip::lp::VarStatus;
        let mut out = crate::fixhash::HashMap::default();
        let (n, m) = (self.p.n, self.lp.num_rows());
        let mut want: crate::fixhash::HashMap<usize, f64> = crate::fixhash::HashMap::default();
        for c in cands {
            if self.pc.side_observations(c.0, false) == 0 || self.pc.side_observations(c.0, true) == 0 {
                want.insert(c.0, self.bfr(c.0, c.1));
            }
        }
        if want.is_empty() {
            return out;
        }
        let t0 = std::time::Instant::now();
        let gap = self.prune_limit() - node_obj;
        let gap = if gap.is_finite() && gap > 0.0 { gap } else { 1e20 };
        let pos: Vec<(usize, usize)> = (0..m).map(|s| (s, self.lp.basic_var(s))).filter(|e| want.contains_key(&e.1)).collect();
        let basis = self.lp.basis_ref().into_owned();
        let d = self.lp.reduced_costs_ref().into_owned();
        let y = self.lp.row_duals();
        let mut alpha = vec![0.0f64; n];
        let mut touched: Vec<usize> = Vec::new();
        let eps = 1e-9;
        for (s, k) in pos {
            let w = self.lp.basis_inverse_row_sparse(s);
            // [下, 上] の向きに動かすときの比の最小
            let mut th = [f64::INFINITY; 2];
            let mut look = |st: VarStatus, a: f64, d: f64| {
                // x_k を σ の向きに動かすには Σ ᾱ_j Δx_j = -σ。下限の変数は増える向き (ᾱ の符号が -σ)、上限の変数は減る向きにだけ動ける
                let side = match st {
                    VarStatus::Lower => usize::from(a < 0.0),
                    VarStatus::Upper => usize::from(a > 0.0),
                    VarStatus::Zero => {
                        th = [0.0; 2];
                        return;
                    }
                    _ => return,
                };
                let r = if st == VarStatus::Lower { d.max(0.0) } else { (-d).max(0.0) } / a.abs();
                th[side] = th[side].min(r);
            };
            let mut work = w.len() as u64;
            for &(i, wi) in &w {
                let r = self.lp.row_ref(i);
                work += r.len() as u64;
                for &(j, a) in r {
                    if alpha[j] == 0.0 {
                        touched.push(j);
                    }
                    alpha[j] += wi * a;
                    if alpha[j] == 0.0 {
                        alpha[j] = 1e-300;
                    }
                }
                let (l, u) = self.lp.row_bounds_node(i);
                if l < u && wi.abs() > eps {
                    look(basis.row[i], -wi, y[i]);
                }
            }
            for &j in &touched {
                let a = std::mem::take(&mut alpha[j]);
                if a.abs() > eps && j != k {
                    let (l, u) = self.lp.col_bounds(j);
                    if l < u {
                        look(basis.col[j], a, d[j]);
                    }
                }
            }
            touched.clear();
            crate::ticks::add(crate::ticks::HEUR, work);
            // 行は刻みの単位に直す
            let g = if k < n { 1.0 } else { self.brrow.as_ref().map_or(1.0, |u| u.g[k - n]) };
            let f = want[&k];
            let unit = |t: f64, dist: f64| (t * g).min(gap / dist.max(1e-6));
            out.insert(k, [unit(th[0], f), unit(th[1], 1.0 - f)]);
        }
        count(5, out.len() as u64);
        count(6, t0.elapsed().as_micros() as u64);
        out
    }

    /// 罰金で予測した候補の点数。観測のある側は擬似費用のまま、ない側は罰金 × (今までの実際の伸び ÷ 罰金)
    pub(super) fn brrow_score(&self, j: usize, frac: f64, u: [f64; 2]) -> f64 {
        let r = if self.brrow_cal[0] > 0.0 && self.brrow_cal[1] > 0.0 { self.brrow_cal[0] / self.brrow_cal[1] } else { 1.0 };
        let cd = if self.pc.side_observations(j, false) > 0 { self.pc.cost_down(j) } else { r * u[0] };
        let cu = if self.pc.side_observations(j, true) > 0 { self.pc.cost_up(j) } else { r * u[1] };
        self.pc.hybrid_score_unit(j, frac, (cd, cu))
    }

    /// 強分枝で測った伸びで、罰金の目盛りを合わせる (どちらも打ち切り値までの隙間で頭打ちにして足す)
    pub(super) fn brrow_calibrate(&mut self, frac: f64, u: [f64; 2], gains: [f64; 2], node_obj: f64) {
        let gap = (self.prune_limit() - node_obj).max(0.0);
        for (p, g) in [(u[0] * frac, gains[0]), (u[1] * (1.0 - frac), gains[1])] {
            let (p, g) = (p.min(gap), g.max(0.0).min(gap));
            if p.is_finite() && g.is_finite() && p < 1e19 {
                self.brrow_cal[0] += g;
                self.brrow_cal[1] += p;
            }
        }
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
