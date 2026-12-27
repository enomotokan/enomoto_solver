//! 根のカットのループの乱択丸めを、行・列の並びに頼らない形にする試作 (既定は切。analysis/perm_rcmulti_20261227、利用者の承認 2026-12-27)。
//!
//! 今の乱択丸め ([`Solver::randomized_rounding`]) は、整数に近い順 (同点は列の番号の順) に固定し、しきい値の乱数も列の並びの順に配る。
//! LP の値が 0 の列が先に全部 0 に固まるので、当たるのは LP の頂点の台に整数解が入っているときだけで、どの頂点に落ちるか (並び) で決まる。
//!
//! 列の並びに頼らない部品:
//! - 列の中身の指紋 ([`col_keys`]): 目的・境界・係数と、行の中身 (長さ・両側・係数) から作る。和で混ぜるので、並べ替えても同じ値になる
//! - 乱数は (指紋, 種, 何回目の試しか) から作る
//!
//! 固定の順 (`Kind`): `Now` 今の形、`Tie` 今の形で同点と乱数だけ中身から、`Race` LP の値に比例した確率の順に台の列を先に固定し、
//! 残りは被約費用の大きい順に下限へ落とす (同点は中身から)。`Rand` は `Race` の切り上げを端数の確率にしたもの。
//!
//! 診断 `ENOMOTO_MIP_RRPERM_DIAG=<試しの数>`: ラウンドごとにそれぞれの順をその回数試して数える (解は採らず、衝突も学ばない)。

use super::lp::LpStatus;
use super::lp_api::MipLp;
use super::problem::MipProblem;
use super::solver::Solver;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub(crate) enum Kind {
    Now,
    Tie,
    Race,
    Rand,
}

fn mix(mut z: u64) -> u64 {
    z = z.wrapping_add(0x9E37_79B9_7F4A_7C15);
    z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
    z ^ (z >> 31)
}

fn bits(v: f64) -> u64 {
    // -0.0 と 0.0 は同じにする
    mix((v + 0.0).to_bits())
}

/// 列の中身の指紋 (行・列の並びによらない)
pub(crate) fn col_keys(p: &MipProblem) -> Vec<u64> {
    let mut k: Vec<u64> = (0..p.n)
        .map(|j| mix(bits(p.cost[j]) ^ mix(bits(p.col_lo[j]) ^ mix(bits(p.col_up[j]) ^ p.is_int[j] as u64))))
        .collect();
    // 2 回混ぜる: 1 回目は隣の行の中身、2 回目はその行の隣の列まで
    for _ in 0..2 {
        let mut add = vec![0u64; p.n];
        for (i, r) in p.rows.iter().enumerate() {
            let h = r.iter().fold(0u64, |s, &(j, a)| s.wrapping_add(mix(bits(a) ^ k[j])));
            let h = mix(h ^ mix(bits(p.row_lo[i]) ^ mix(bits(p.row_up[i]) ^ r.len() as u64)));
            for &(j, a) in r {
                add[j] = add[j].wrapping_add(mix(h ^ bits(a)));
            }
        }
        for j in 0..p.n {
            k[j] = mix(k[j] ^ add[j]);
        }
    }
    k
}

/// 指紋と塩から作る (0, 1) の乱数
fn unit(key: u64, salt: u64) -> f64 {
    ((mix(key ^ mix(salt)) >> 11) as f64 + 0.5) / (1u64 << 53) as f64
}

impl<'a, L: MipLp> Solver<'a, L> {
    /// `t` 回目の試しの (目標, 固定の順)。`x`・`d` は LP の解と被約費用
    pub(super) fn rrperm_plan(&mut self, kind: Kind, x: &[f64], d: &[f64], keys: &[u64], salt: u64, t: usize) -> (Vec<f64>, Vec<usize>) {
        let p = self.p;
        let mut order: Vec<usize> = (0..p.n).filter(|&j| p.is_int[j]).collect();
        let mut target = x.to_vec();
        let dist = |j: usize| (x[j] - x[j].round()).abs();
        let s = salt ^ (t as u64).wrapping_mul(0xD6E8_FEB8_6659_FD93);
        match kind {
            Kind::Now => {
                order.sort_by(|&a, &b| dist(a).total_cmp(&dist(b)));
                for &j in &order {
                    let th = if t == 0 { 0.5 } else { 0.1 + 0.8 * self.rand() };
                    target[j] = (x[j] + 1.0 - th).floor();
                }
            }
            Kind::Tie => {
                order.sort_by(|&a, &b| dist(a).total_cmp(&dist(b)).then(keys[a].cmp(&keys[b])));
                for &j in &order {
                    let th = if t == 0 { 0.5 } else { 0.1 + 0.8 * unit(keys[j], s) };
                    target[j] = (x[j] + 1.0 - th).floor();
                }
            }
            Kind::Race | Kind::Rand => {
                // 下限から離れた列 (台) を、指数の競走 −ln u / (x − 下限) の小さい順 (1 番目が j になる確率は離れに比例) に先に固定する。
                // 下限にいる列は、|被約費用| の大きい順に下限へ (後に残った安い列が、行の伝播で持ち上がる)
                let w = |j: usize| x[j] - self.dom.lo[j];
                let at_lo = |j: usize| w(j) <= 1e-6;
                let key: Vec<f64> = (0..p.n).map(|j| if at_lo(j) { -d[j].abs() } else { -unit(keys[j], s).ln() / w(j).min(1.0) }).collect();
                order.sort_unstable_by(|&a, &b| at_lo(a).cmp(&at_lo(b)).then(key[a].total_cmp(&key[b])).then(keys[a].cmp(&keys[b])));
                for &j in &order {
                    // `Race` は切り上げ、`Rand` は端数の確率で切り上げ
                    target[j] = if at_lo(j) { self.dom.lo[j] } else if kind == Kind::Race { (x[j] - 1e-6).ceil() } else { (x[j] + 1e-9 + (1.0 - 2e-9) * unit(keys[j], !s)).floor() };
                }
            }
        }
        (target, order)
    }

    /// 診断用: 丸めて伝播し、解になれば目的値を返す ([`Solver::fix_and_propagate`] と同じ手順で、解を採らず衝突も学ばない)
    fn rrperm_eval(&mut self, target: &[f64], order: &[usize]) -> Option<f64> {
        let p = self.p;
        let pos = self.dom.stack_len();
        let mut ok = true;
        for &j in order {
            if self.dom.is_fixed(j) {
                continue;
            }
            let v = target[j].round().clamp(self.dom.lo[j], self.dom.up[j]);
            ok = false;
            for v in [v, if target[j] > v { v + 1.0 } else { v - 1.0 }, v + 1.0] {
                if v < self.dom.lo[j] || v > self.dom.up[j] {
                    continue;
                }
                let before = self.dom.stack_len();
                self.dom.tighten_lower(p, j, v);
                self.dom.tighten_upper(p, j, v);
                if self.dom.propagate(p) {
                    ok = true;
                    break;
                }
                self.dom.backtrack_to(p, before);
            }
            if !ok {
                break;
            }
        }
        let mut z = None;
        if ok {
            if p.is_int.iter().all(|&b| b) {
                let x = self.dom.lo.clone();
                z = p.is_feasible(&x, 1e-6).then(|| p.objective(&x));
            } else {
                let saved = self.lp.save_state();
                for j in 0..p.n {
                    self.lp.set_col_bounds(j, self.dom.lo[j], self.dom.up[j]);
                }
                if self.lp.solve(&self.limits_k(10000, 2)) == LpStatus::Optimal {
                    let x = self.lp.col_values();
                    z = p.is_feasible(&x, 1e-6).then(|| p.objective(&x));
                }
                self.lp.restore_state(&saved);
            }
        }
        self.dom.backtrack_to(p, pos);
        z
    }

    /// 今の LP の被約費用だけで、打ち切り値 `u` なら固定できる自由な整数列の数
    fn rrperm_nfix(&self, u: f64, d: &[f64]) -> usize {
        let gap = u - (self.lp.objective() + self.p.offset);
        (0..self.p.n)
            .filter(|&j| self.p.is_int[j] && self.dom.lo[j] < self.dom.up[j] && d[j].abs() > 1e-7 && gap / d[j].abs() < self.dom.up[j] - self.dom.lo[j] && gap / d[j].abs() < 1.0 - 1e-6)
            .count()
    }

    pub(super) fn rrperm_diag(&mut self, round: usize) {
        let Some(k) = env_str!("ENOMOTO_MIP_RRPERM_DIAG").and_then(|v| v.parse::<usize>().ok()) else { return };
        let x = self.lp.col_values();
        if self.fractional(&x).is_empty() {
            return;
        }
        let d = self.lp.reduced_costs();
        let t0 = std::time::Instant::now();
        let keys = col_keys(self.p);
        let t_key = t0.elapsed().as_secs_f64();
        let u = self.prune_limit();
        let free = (0..self.p.n).filter(|&j| self.p.is_int[j] && self.dom.lo[j] < self.dom.up[j]).count();
        let nsup = (0..self.p.n).filter(|&j| self.p.is_int[j] && x[j] - self.dom.lo[j] > 1e-6 && self.dom.up[j] - x[j] > 1e-6).count();
        for kind in [Kind::Now, Kind::Tie, Kind::Race, Kind::Rand] {
            let keep = self.rng;
            self.rng = (self.rng ^ 0x9E37_79B9_7F4A_7C15) | 1;
            let (tk, t1) = (crate::ticks::total() as f64, std::time::Instant::now());
            let (mut n, mut z) = (0usize, Vec::new());
            while n < k && t1.elapsed().as_secs_f64() < 2.0 {
                let (target, order) = self.rrperm_plan(kind, &x, &d, &keys, self.params.seed ^ mix(round as u64), n);
                z.extend(self.rrperm_eval(&target, &order));
                n += 1;
            }
            self.rng = keep;
            z.sort_by(f64::total_cmp);
            let q = |f: f64| z.get((f * z.len() as f64) as usize).copied().unwrap_or(f64::NAN);
            let better = z.iter().filter(|&&v| v <= u).count();
            eprintln!(
                "RRPERM {{\"round\":{round},\"kind\":\"{kind:?}\",\"n\":{n},\"hit\":{},\"better\":{better},\"best\":{:?},\"med\":{:?},\"lp\":{:.6},\"u\":{:?},\"free\":{free},\"support\":{nsup},\"fix_now\":{},\"fix_best\":{},\"ms\":{:.3},\"mticks\":{:.4},\"key_ms\":{:.1}}}",
                z.len(),
                q(0.0),
                q(0.5),
                self.lp.objective() + self.p.offset,
                u,
                if u.is_finite() { self.rrperm_nfix(u, &d) } else { 0 },
                z.first().map_or(0, |&v| self.rrperm_nfix(v, &d)),
                1e3 * t1.elapsed().as_secs_f64() / n.max(1) as f64,
                1e-6 * (crate::ticks::total() as f64 - tk) / n.max(1) as f64,
                1e3 * t_key
            );
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn unit_is_open_interval_and_salted() {
        let v: Vec<f64> = (0..1000).map(|s| unit(7, s)).collect();
        assert!(v.iter().all(|&u| u > 0.0 && u < 1.0));
        let m = v.iter().sum::<f64>() / 1000.0;
        assert!((m - 0.5).abs() < 0.05);
        assert_ne!(unit(7, 1), unit(8, 1));
    }
}
