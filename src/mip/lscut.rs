//! 試作 `ENOMOTO_MIP_LSCUT` (既定オフ、analysis/lscut_20261204、cutsurvey_20261204 の案 4): ロットサイズの構造 (在庫の流れの鎖と段取りの VUB)
//! を前処理の後の問題から形だけで見つけ、単一品目の (l,S) 不等式を分離する。
//!
//! 検出 ([`detect`]、閾値なし):
//! - 段取り: 2 列の行 `a x + b y ≤ 0` (a > 0、b < 0、y は 0-1、x は 0-1 でない) があれば、x の段取りは y (x > 0 なら y = 1)。
//! - 在庫の列 s: 0-1 でなく、下限 ≥ 0 で、等号の行にちょうど 2 回、符号が逆の係数で現れる列 (ほかの不等号の行に出てもよい。
//!   行ごとに在庫の係数の絶対値 α で割るので、2 本の行で絶対値がそろう必要はない)。
//! - 流れの行: 等号の行で、在庫の列を 1 本か 2 本 (同じ絶対値 α) 含み、残りの列がすべて「下限 0・段取りあり」の生産の列で、
//!   生産の列の係数の符号がそろうもの。符号 σ をそろえて α で割ると `Σ c_j x_j + s_前 − s_後 = d` (c_j > 0)。
//!   在庫の列のうち σ・係数 > 0 が前の期から入る s_前、< 0 が次の期へ出る s_後。
//! - 鎖: 流れの行 A の s_後 が流れの行 B の s_前 なら A → B。各行の前・後は高々 1 本なので、鎖は道か輪 (周期の計画。neos-3627168-kasai) になる。
//!   輪では、各 l から l を含めて T 期までさかのぼる区間で作る (証明は区間の手前の在庫 ≥ 0 しか使わないので、輪のどこで切ってもよい)。
//!
//! (l,S) 不等式 (Barany・Van Roy・Wolsey、Pochet・Wolsey 2006): 鎖の期 1..T、l ≤ T、S ⊆ {(期 k ≤ l の生産の列 j)} で d_{kl} = Σ_{t=k}^{l} d_t ≥ 0 のもの:
//!   Σ_{(j,k)∈S} c_j x_j ≤ Σ_{(j,k)∈S} d_{kl} y_j + s_l      (s_l は期 l の s_後。鎖の終わりで s_後が無ければ 0)
//! 妥当性: S の中で x > 0 の最初の期を p とする (無ければ左辺 0 ≤ 右辺。s_l ≥ 0 が要る)。期 p..l の流れの行を足すと
//! Σ_{t=p}^{l} Σ_j c_j x_j = d_{pl} + s_l − s_{p−1} ≤ d_{pl} + s_l (s_{p−1} ≥ 0)。生産の列は下限 0 なので左辺 ≤ これ。
//! x_{jp} > 0 なら段取り y_j = 1 なので、d_{pl} ≤ d_{pl} y_{jp} (d_{pl} ≥ 0)。ほかの右辺の項は ≥ 0。したがって成り立つ。
//! 行と大域の境界 (下限 0、0-1) だけから出るので、木全体で成り立つ。
//!
//! 分離 ([`ls_cuts`]): 各鎖・各 l で、S = {c_j x*_j > d_{kl} y*_j かつ d_{kl} ≥ 0 の (j, k)} が最も破れる S (項ごとに独立なので貪欲で厳密)。
//! 手間は鎖の長さ T について O(T²) (× 期あたりの生産の列の数)。スレッド数に依らない。

use super::cuts::RawCut;
use super::problem::MipProblem;
use crate::fixhash::HashMap;

/// `ENOMOTO_MIP_LSCUT` が付いているか (既定オフ。`=0`・`off` で使わない)
pub(crate) fn lscut_on() -> bool {
    matches!(env_str!("ENOMOTO_MIP_LSCUT"), Some(v) if v != "0" && v != "off")
}

/// 1 つの期
#[derive(Clone, Debug)]
pub(crate) struct Period {
    /// 生産の列 (列, c_j (> 0), 段取りの 0-1 列)
    pub prod: Vec<(usize, f64, usize)>,
    /// 需要 d_t (正規化した右辺)
    pub d: f64,
    /// 次の期へ出る在庫の列 (正規化した係数は −1)
    pub s_out: Option<usize>,
}

/// 1 本の鎖 (期の順)
#[derive(Clone, Debug)]
pub(crate) struct Chain {
    pub periods: Vec<Period>,
    /// 輪 (最後の期の s_後 が最初の期の s_前。周期の計画) か
    pub cyclic: bool,
}

/// ロットサイズの鎖を探す (問題の境界 `col_lo`・`col_up` で判定する)。長さ 2 以上の鎖だけを返す
pub(crate) fn detect(p: &MipProblem) -> Vec<Chain> {
    let is_bin = |j: usize| p.is_int[j] && p.col_lo[j] == 0.0 && p.col_up[j] == 1.0;
    let is_eq = |i: usize| p.row_lo[i] == p.row_up[i] && p.row_lo[i].is_finite();
    // 段取り: 2 列の行 a x + b y ≤ 0 (有限の側ごとに ≤ の形に直す)
    let mut setup: HashMap<usize, usize> = HashMap::default();
    for i in 0..p.m {
        let r = &p.rows[i];
        if r.len() != 2 || is_eq(i) {
            continue;
        }
        for (sign, rhs) in [(1.0, p.row_up[i]), (-1.0, -p.row_lo[i])] {
            if !rhs.is_finite() || rhs != 0.0 {
                continue;
            }
            for (a, b) in [(r[0], r[1]), (r[1], r[0])] {
                let (x, ax) = (a.0, sign * a.1);
                let (y, by) = (b.0, sign * b.1);
                if ax > 0.0 && by < 0.0 && is_bin(y) && !is_bin(x) {
                    setup.entry(x).or_insert(y);
                }
            }
        }
    }
    if setup.is_empty() {
        return Vec::new();
    }
    // 列ごとの等号の行での出現
    let mut eq_occ: HashMap<usize, Vec<(usize, f64)>> = HashMap::default();
    for i in 0..p.m {
        if !is_eq(i) {
            continue;
        }
        for &(j, a) in &p.rows[i] {
            eq_occ.entry(j).or_default().push((i, a));
        }
    }
    let is_inv = |j: usize| -> bool {
        if is_bin(j) || p.col_lo[j] < 0.0 {
            return false;
        }
        match eq_occ.get(&j) {
            Some(v) if v.len() == 2 => v[0].1 * v[1].1 < 0.0,
            _ => false,
        }
    };
    // 流れの行: (s_前, s_後, 期)
    let mut flow: HashMap<usize, (Option<usize>, Option<usize>, Period)> = HashMap::default();
    for i in 0..p.m {
        if !is_eq(i) {
            continue;
        }
        let r = &p.rows[i];
        let inv: Vec<(usize, f64)> = r.iter().copied().filter(|&(j, _)| is_inv(j)).collect();
        if inv.is_empty() || inv.len() > 2 {
            continue;
        }
        let alpha = inv[0].1.abs();
        if inv.iter().any(|&(_, a)| a.abs() != alpha) {
            continue;
        }
        let others: Vec<(usize, f64)> = r.iter().copied().filter(|&(j, _)| !is_inv(j)).collect();
        if others.is_empty() || others.iter().any(|&(j, _)| p.col_lo[j] != 0.0 || !setup.contains_key(&j)) {
            continue;
        }
        let pos = others.iter().all(|&(_, a)| a > 0.0);
        let neg = others.iter().all(|&(_, a)| a < 0.0);
        if !pos && !neg {
            continue;
        }
        let sigma = if pos { 1.0 } else { -1.0 };
        let (mut s_in, mut s_out) = (None, None);
        let mut ok = true;
        for &(j, a) in &inv {
            let slot = if sigma * a > 0.0 { &mut s_in } else { &mut s_out };
            if slot.is_some() {
                ok = false;
            }
            *slot = Some(j);
        }
        if !ok {
            continue;
        }
        let prod = others.iter().map(|&(j, a)| (j, sigma * a / alpha, setup[&j])).collect();
        let d = sigma * p.row_lo[i] / alpha;
        flow.insert(i, (s_in, s_out, Period { prod, d, s_out }));
    }
    if env_str!("ENOMOTO_MIP_LSCUT_LOG").is_some() {
        let ninv = (0..p.n).filter(|&j| is_inv(j)).count();
        eprintln!("LSCUT detect: setups {} inventory columns {} flow rows {} (rows {} cols {})", setup.len(), ninv, flow.len(), p.m, p.n);
    }
    // 鎖: s_後 → それを s_前 に持つ行
    let mut by_in: HashMap<usize, usize> = HashMap::default();
    for (&i, (s_in, _, _)) in &flow {
        if let Some(s) = s_in {
            by_in.insert(*s, i);
        }
    }
    let mut has_pred: crate::fixhash::HashSet<usize> = crate::fixhash::HashSet::default();
    for (_, (_, s_out, _)) in &flow {
        if let Some(s) = s_out {
            if let Some(&b) = by_in.get(s) {
                has_pred.insert(b);
            }
        }
    }
    let mut starts: Vec<usize> = flow.keys().copied().filter(|i| !has_pred.contains(i)).collect();
    starts.sort_unstable();
    let mut out = Vec::new();
    let mut seen = crate::fixhash::HashSet::default();
    for st in starts {
        let mut periods = Vec::new();
        let mut cur = Some(st);
        while let Some(i) = cur {
            if !seen.insert(i) {
                break;
            }
            let (_, s_out, per) = &flow[&i];
            periods.push(per.clone());
            cur = s_out.and_then(|s| by_in.get(&s).copied());
        }
        if periods.len() >= 2 {
            out.push(Chain { periods, cyclic: false });
        }
    }
    // 残りは輪 (前のない行が無い成分。入り・出が高々 1 本なので、道に入る輪は無い)
    let mut rest: Vec<usize> = flow.keys().copied().filter(|i| !seen.contains(i)).collect();
    rest.sort_unstable();
    for st in rest {
        if seen.contains(&st) {
            continue;
        }
        let mut periods = Vec::new();
        let mut cur = Some(st);
        let mut closed = false;
        while let Some(i) = cur {
            if !seen.insert(i) {
                closed = i == st;
                break;
            }
            let (_, s_out, per) = &flow[&i];
            periods.push(per.clone());
            cur = s_out.and_then(|s| by_in.get(&s).copied());
        }
        if closed && periods.len() >= 2 {
            out.push(Chain { periods, cyclic: true });
        }
    }
    out
}

/// 鎖の (l,S) 不等式のうち、LP 解 `x` が破るものを返す (各 l で最も破れる S)。`lo` は大域の下限 (s_l ≥ 0 の確かめ)。
/// カットは `Σ c_j x_j − Σ d_{kl} y_j − s_l ≤ 0` の形
pub(crate) fn ls_cuts(chains: &[Chain], lo: &[f64], x: &[f64]) -> Vec<RawCut> {
    let mut out = Vec::new();
    for ch in chains {
        let t = ch.periods.len();
        for l in 0..t {
            let s_l = ch.periods[l].s_out;
            if let Some(s) = s_l {
                if lo[s] < 0.0 {
                    continue;
                }
            }
            let sv = s_l.map_or(0.0, |s| x[s]);
            // d_{kl} を k = l から遡って足す (輪なら l の前の T − 1 期まで回り込む)
            let mut dkl = 0.0;
            let mut viol = -sv;
            let mut terms: Vec<(usize, usize, f64, f64)> = Vec::new(); // (x の列, y の列, c, d_kl)
            let steps = if ch.cyclic { t } else { l + 1 };
            for back in 0..steps {
                let k = (l + t - back) % t;
                dkl += ch.periods[k].d;
                if dkl < 0.0 {
                    continue;
                }
                for &(j, c, y) in &ch.periods[k].prod {
                    let v = c * x[j] - dkl * x[y];
                    if v > 0.0 {
                        viol += v;
                        terms.push((j, y, c, dkl));
                    }
                }
            }
            let scale: f64 = 1.0 + terms.iter().map(|&(j, _, c, _)| c * x[j].abs()).sum::<f64>();
            if terms.is_empty() || viol <= 1e-6 * scale {
                continue;
            }
            let mut co: HashMap<usize, f64> = HashMap::default();
            for &(j, y, c, d) in &terms {
                *co.entry(j).or_insert(0.0) += c;
                *co.entry(y).or_insert(0.0) -= d;
            }
            if let Some(s) = s_l {
                *co.entry(s).or_insert(0.0) -= 1.0;
            }
            let mut coefs: Vec<(usize, f64)> = co.into_iter().filter(|&(_, a)| a != 0.0).collect();
            coefs.sort_unstable_by_key(|t| t.0);
            out.push(RawCut { coefs, rhs: 0.0, kind: 0 });
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 3 期・需要 (2, 3, 4) の単一品目。x_t ≤ 9 y_t、s_0 なし
    fn toy() -> MipProblem {
        // 列: x1 x2 x3 (0..3), y1 y2 y3 (3..6), s1 s2 (6..8)
        let n = 8;
        let mut rows = Vec::new();
        let (mut lo, mut up) = (Vec::new(), Vec::new());
        // 流れ: x1 − s1 = 2, x2 + s1 − s2 = 3, x3 + s2 = 4
        rows.push(vec![(0, 1.0), (6, -1.0)]);
        lo.push(2.0);
        up.push(2.0);
        rows.push(vec![(1, 1.0), (6, 1.0), (7, -1.0)]);
        lo.push(3.0);
        up.push(3.0);
        rows.push(vec![(2, 1.0), (7, 1.0)]);
        lo.push(4.0);
        up.push(4.0);
        for t in 0..3 {
            rows.push(vec![(t, 1.0), (3 + t, -9.0)]);
            lo.push(f64::NEG_INFINITY);
            up.push(0.0);
        }
        let mut cup = vec![f64::INFINITY; n];
        let mut is_int = vec![false; n];
        for t in 0..3 {
            is_int[3 + t] = true;
            cup[3 + t] = 1.0;
        }
        MipProblem::from_rows(vec![0.0; n], cup, vec![0.0; n], 0.0, 1.0, is_int, rows, lo, up)
    }

    #[test]
    fn detects_chain_and_separates() {
        let p = toy();
        let ch = detect(&p);
        assert_eq!(ch.len(), 1);
        assert!(!ch[0].cyclic);
        assert_eq!(ch[0].periods.len(), 3);
        assert_eq!(ch[0].periods.iter().map(|q| q.d).collect::<Vec<_>>(), vec![2.0, 3.0, 4.0]);
        // LP 解: y1 = 1 (x1 = 9)、在庫で残りをまかなう (s1 = 7、s2 = 4)。y1 = 9/9 なので (l,S) は破れない
        let mut x = vec![9.0, 0.0, 0.0, 1.0, 0.0, 0.0, 7.0, 4.0];
        assert!(ls_cuts(&ch, &p.col_lo, &x).is_empty());
        // 分数の LP 解: y1 = 1/9・x1 = 1 は不足なので、x1 = 2・y1 = 2/9、x2 = 3・y2 = 1/3、x3 = 4・y3 = 4/9、在庫 0
        x = vec![2.0, 3.0, 4.0, 2.0 / 9.0, 1.0 / 3.0, 4.0 / 9.0, 0.0, 0.0];
        let cs = ls_cuts(&ch, &p.col_lo, &x);
        assert!(!cs.is_empty());
        // どのカットも、整数の実行可能解 (毎期生産・y = 1、在庫 0) を切らない
        let feas = vec![2.0, 3.0, 4.0, 1.0, 1.0, 1.0, 0.0, 0.0];
        let feas2 = vec![9.0, 0.0, 0.0, 1.0, 0.0, 0.0, 7.0, 4.0];
        for c in &cs {
            for f in [&feas, &feas2] {
                let a: f64 = c.coefs.iter().map(|&(j, v)| v * f[j]).sum();
                assert!(a <= c.rhs + 1e-9, "cut {:?} <= {} cuts off {f:?}", c.coefs, c.rhs);
            }
        }
    }
}
