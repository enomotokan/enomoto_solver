//! 試作 `ENOMOTO_MIP_EQACT` (既定は切。利用者の方針 2027-01-02、記録は analysis/preswap_20270102): 「ちょうど 1 つ」の等式
//! `Σ_{k∈S} x_k = 1` (全部 0-1) を使った行の活動量で、列の境界を締め、0-1 列を固定する。
//!
//! - きっかけ: neos-4413714-turia。`z ≥ Σ a_k x_k`・`Σ x_k = 1` から `z ≥ min a_k` が出るが、行を 1 本ずつ見る伝播では `z ≥ 0` しか出ない。
//!   HiGHS 1.16.1 の前処理はこの下限を出す (等式の倍数を引く疎化の後の行から)。下限の値は根の LP の値と同じで LP は強くならないが、
//!   前処理の中の解探しと OBJUB のかけ直しが効くようになる。
//! - 式: 行 `a x ≤ b` (両向き) で、互いに列の重ならない組 S₁, S₂, … を選ぶと、最小の活動量は `Σ_g min_{k∈S_g} a_k + (残りの列の最小)`
//!   (行に無い列は a_k = 0)。組は、ふつうの最小 (`Σ min(a_k, 0)`) からの伸びの大きい順に、重ならないように取る。
//!   - 組に入らない列 j: `a_j x_j ≤ b − (j を除いた最小)` から境界。
//!   - 組 S の列 k: x_k = 1 なら S の寄与は a_k なので、`a_k − min_S > b − 最小` なら x_k = 0 (行に無い列も a_k = 0 で同じ)。
//! - 正しさ: 等式を満たす 0-1 の点では S のちょうど 1 本が 1 なので、どの組の寄与も min 以上。解を 1 つも失わない。
//!   CLQACT ([`super::clqact_tighten`]) は「高々 1 つ」の組しか使わないので、正の係数の組の最小は 0 のままで、この下限は出ない。
//! - 前処理の入口 (かけ直しを含む、サブ MIP は除く) で 1 回。文字: `1` = 全部、`o` = 連続列の境界は費用のある列だけ
//!   (ほかの連続列に有限の境界を足すと LP の側に害が出うるため)。
use super::problem::MipProblem;

fn val() -> &'static str {
    env_str!("ENOMOTO_MIP_EQACT").unwrap_or("")
}

/// 使うか (`ENOMOTO_MIP_EQACT` が空・`0`・`off` 以外)
pub(crate) fn on() -> bool {
    !matches!(val(), "" | "0" | "off")
}

#[derive(Default)]
struct Stat {
    groups: usize,
    rows: usize,
    bounds: usize,
    obj: usize,
    fixed: usize,
    work: u64,
}

/// 締めた問題 (何も出なければ `None`、実行不能なら `Err`)
pub(crate) fn apply(p: &MipProblem) -> Result<Option<MipProblem>, ()> {
    let t0 = std::time::Instant::now();
    let (mut lo, mut up, mut st) = (p.col_lo.clone(), p.col_up.clone(), Stat::default());
    let ok = tighten(p, &mut lo, &mut up, &mut st, val().contains('o'));
    crate::ticks::pre_add(crate::ticks::PX_HNF, st.work);
    diag_log!(
        "MIP: EQACT: groups {} rows {} bounds {} (with cost {}) fixed {} infeasible {} work {} ({:.4}s)",
        st.groups, st.rows, st.bounds, st.obj, st.fixed, !ok, st.work, t0.elapsed().as_secs_f64()
    );
    if !ok {
        return Err(());
    }
    if st.bounds + st.fixed == 0 {
        return Ok(None);
    }
    let mut q = p.clone();
    q.col_lo = lo;
    q.col_up = up;
    Ok(Some(q))
}

/// 列の境界を締める。実行不能なら偽
fn tighten(p: &MipProblem, lo: &mut [f64], up: &mut [f64], st: &mut Stat, only_cost: bool) -> bool {
    let n = p.n;
    let bin = |j: usize, lo: &[f64], up: &[f64]| p.is_int[j] && lo[j] == 0.0 && up[j] == 1.0;
    // 「ちょうど 1 つ」の等式を集める (固定した列の分は右辺へ移す)
    let mut groups: Vec<Vec<usize>> = Vec::new();
    for (i, r) in p.rows.iter().enumerate() {
        if p.row_lo[i] != p.row_up[i] || r.len() < 2 {
            continue;
        }
        st.work += r.len() as u64;
        let (mut c, mut v, mut g) = (p.row_lo[i], 0.0, Vec::new());
        let ok = r.iter().all(|&(j, a)| {
            if lo[j] == up[j] {
                c -= a * lo[j];
                return true;
            }
            if g.is_empty() {
                v = a;
            }
            g.push(j);
            a == v && bin(j, lo, up)
        });
        if ok && g.len() > 1 && (c / v - 1.0).abs() <= 1e-9 {
            groups.push(g);
        }
    }
    st.groups = groups.len();
    if groups.is_empty() {
        return true;
    }
    // 列 → 組
    let mut start = vec![0usize; n + 1];
    groups.iter().flatten().for_each(|&j| start[j + 1] += 1);
    (0..n).for_each(|j| start[j + 1] += start[j]);
    let mut of = vec![0u32; start[n]];
    let mut pos = start.clone();
    for (g, s) in groups.iter().enumerate() {
        for &j in s {
            of[pos[j]] = g as u32;
            pos[j] += 1;
        }
    }
    // 組ごとの (行に入る列の数, 係数の最小, 負の係数の和)。`seen` に今の行で触った組を積む
    let mut acc: Vec<(u32, f64, f64)> = vec![(0, f64::INFINITY, 0.0); groups.len()];
    let mut seen: Vec<u32> = Vec::new();
    let mut coef = vec![0.0f64; n]; // 今の行の、符号つきの係数
    let mut used = vec![u32::MAX; n]; // 今の行で、列を取った組
    for (i, r) in p.rows.iter().enumerate() {
        if r.iter().filter(|e| start[e.0] < start[e.0 + 1]).nth(1).is_none() {
            continue;
        }
        let mut hit = false;
        for sg in [1.0, -1.0] {
            let b = if sg > 0.0 { p.row_up[i] } else { -p.row_lo[i] };
            if !b.is_finite() || b >= 1e20 {
                continue;
            }
            // ふつうの最小の活動量 (無限の寄与は 1 本まで)
            let (mut act, mut mag, mut inf, mut infj) = (0.0, b.abs(), 0usize, usize::MAX);
            for &(j, a0) in r {
                let a = sg * a0;
                let t = if a > 0.0 { a * lo[j] } else { a * up[j] };
                if t.is_finite() && t.abs() < 1e20 {
                    act += t;
                    mag += t.abs();
                } else {
                    inf += 1;
                    infj = j;
                }
                // 組に入れた後に固定された列は、組の側では 0-1 のまま扱う (下の min は固定を見ないので弱いだけで正しい。
                // ただし 1 に固定した列は `lo` を通して活動量に入るので、その列を含む組は使わない)
                for &g in &of[start[j]..start[j + 1]] {
                    let e = &mut acc[g as usize];
                    if e.0 == 0 {
                        seen.push(g);
                    }
                    e.0 += 1;
                    e.1 = e.1.min(a);
                    // 0 に固定した列の負の係数は活動量に入っていない
                    e.2 += if up[j] == 0.0 { 0.0 } else { a.min(0.0) };
                }
                coef[j] = a;
            }
            st.work += 2 * r.len() as u64 + seen.len() as u64;
            // (伸び, 組, 組の最小)
            let mut cand: Vec<(f64, u32, f64)> = Vec::new();
            if inf <= 1 {
                for &g in &seen {
                    let (k, mn, neg) = acc[g as usize];
                    let mn = if k as usize == groups[g as usize].len() { mn } else { mn.min(0.0) };
                    if mn - neg > 1e-9 {
                        cand.push((mn - neg, g, mn));
                    }
                }
            }
            for g in seen.drain(..) {
                acc[g as usize] = (0, f64::INFINITY, 0.0);
            }
            if !cand.is_empty() {
                hit = true;
                cand.sort_by(|x, y| y.0.total_cmp(&x.0).then(x.1.cmp(&y.1)));
                let mut taken: Vec<(u32, f64)> = Vec::new();
                for &(w, g, mn) in &cand {
                    let s = &groups[g as usize];
                    st.work += s.len() as u64;
                    if s.iter().any(|&j| used[j] != u32::MAX || lo[j] == 1.0) {
                        continue;
                    }
                    s.iter().for_each(|&j| used[j] = g);
                    act += w;
                    mag += w.abs();
                    taken.push((g, mn));
                }
                let eps = 1e-9 * (1.0 + mag);
                let slack = b - act + eps; // 安全側に広げた余り
                if inf == 0 && slack < -1e-6 * (1.0 + b.abs()) {
                    return false;
                }
                // 組に入らない列の境界
                for &(j, a0) in r {
                    if taken.is_empty() || used[j] != u32::MAX || lo[j] == up[j] || (inf == 1 && j != infj) {
                        continue;
                    }
                    let a = sg * a0;
                    let own = if inf == 1 { 0.0 } else if a > 0.0 { a * lo[j] } else { a * up[j] };
                    let mut t = (slack + own) / a;
                    if t.abs() >= 1e15 || (only_cost && !p.is_int[j] && p.cost[j] == 0.0) {
                        continue;
                    }
                    let better = if a > 0.0 {
                        if p.is_int[j] {
                            t = super::problem::int_up(t);
                        }
                        t < up[j] - if p.is_int[j] { 0.5 } else { 1e-6 * (1.0 + t.abs()) }
                    } else {
                        if p.is_int[j] {
                            t = super::problem::int_lo(t);
                        }
                        t > lo[j] + if p.is_int[j] { 0.5 } else { 1e-6 * (1.0 + t.abs()) }
                    };
                    if !better {
                        continue;
                    }
                    if a > 0.0 {
                        up[j] = t;
                    } else {
                        lo[j] = t;
                    }
                    if lo[j] > up[j] {
                        if lo[j] - up[j] > 1e-6 * (1.0 + lo[j].abs()) {
                            return false;
                        }
                        // 誤差の幅の食い違いは 1 点にする
                        let v = 0.5 * (lo[j] + up[j]);
                        (lo[j], up[j]) = (v, v);
                    }
                    st.bounds += 1;
                    st.obj += (p.cost[j] != 0.0) as usize;
                }
                // 組の列の固定 (余りは上の締めの前の境界で測ったものなので、行の中で古くなっても弱いだけ)
                if inf == 0 {
                    for &(g, mn) in &taken {
                        for &k in &groups[g as usize] {
                            if up[k] == 1.0 && lo[k] == 0.0 && coef[k] - mn > slack + 1e-6 * (1.0 + b.abs()) {
                                up[k] = 0.0;
                                st.fixed += 1;
                            }
                        }
                    }
                }
                for &(g, _) in &taken {
                    groups[g as usize].iter().for_each(|&j| used[j] = u32::MAX);
                }
            }
            r.iter().for_each(|e| coef[e.0] = 0.0);
        }
        st.rows += hit as usize;
    }
    true
}

#[cfg(test)]
mod tests {
    use super::*;
    const INF: f64 = f64::INFINITY;

    struct Rng(u64);
    impl Rng {
        fn n(&mut self, k: u64) -> usize {
            self.0 = self.0.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            ((self.0 >> 33) % k) as usize
        }
    }

    fn prob(rows: Vec<Vec<(usize, f64)>>, rl: Vec<f64>, ru: Vec<f64>, lo: Vec<f64>, up: Vec<f64>, int: Vec<bool>) -> MipProblem {
        let n = lo.len();
        MipProblem::from_rows(lo, up, vec![1.0; n], 0.0, 1.0, int, rows, rl, ru)
    }

    /// turia の形: z >= 3 x1 + 5 x2 + 4 x3、Σ x = 1 から z >= 3
    #[test]
    fn minimax_bound() {
        let p = prob(vec![vec![(0, 1.0), (1, -3.0), (2, -5.0), (3, -4.0)], vec![(1, 1.0), (2, 1.0), (3, 1.0)]], vec![0.0, 1.0], vec![INF, 1.0], vec![0.0; 4], vec![INF, 1.0, 1.0, 1.0], vec![false, true, true, true]);
        let (mut lo, mut up) = (p.col_lo.clone(), p.col_up.clone());
        assert!(tighten(&p, &mut lo, &mut up, &mut Stat::default(), false));
        assert!((lo[0] - 3.0).abs() < 1e-6 && up[0] == INF, "{lo:?} {up:?}");
    }

    /// 乱数の小さい問題 (整数の列だけ、範囲 0..=3 まで) の全部の点で: 実行可能な点を 1 つも失わない、実行不能と言うのは本当に解がないときだけ
    #[test]
    fn brute_force() {
        let mut g = Rng(20270102);
        let (mut hit, mut fix, mut inf) = (0, 0, 0);
        for it in 0..6000 {
            let (nb, ng) = (3 + g.n(5), g.n(3));
            let n = nb + ng;
            let up: Vec<f64> = (0..n).map(|j| if j < nb { 1.0 } else { 1.0 + g.n(3) as f64 }).collect();
            let (mut rows, mut rl, mut ru) = (Vec::new(), Vec::new(), Vec::new());
            for _ in 0..1 + g.n(3) {
                let s: Vec<(usize, f64)> = (0..nb).filter(|_| g.n(2) == 0).map(|j| (j, 1.0)).collect();
                if s.len() > 1 {
                    let c = [1.0, 2.0, -1.0][g.n(3)];
                    rows.push(s.into_iter().map(|(j, _)| (j, c)).collect());
                    rl.push(c);
                    ru.push(c);
                }
            }
            for _ in 0..1 + g.n(3) {
                let r: Vec<(usize, f64)> = (0..n).map(|j| (j, if g.n(4) > 0 { g.n(11) as f64 - 5.0 } else { 0.0 })).filter(|e| e.1 != 0.0).collect();
                if r.is_empty() {
                    continue;
                }
                let b = g.n(15) as f64 - 7.0;
                let k = g.n(3);
                rl.push(if k == 0 { -INF } else { b });
                ru.push(if k == 1 { INF } else { b + if k == 2 { g.n(4) as f64 } else { 0.0 } });
                rows.push(r);
            }
            let p = prob(rows, rl, ru, vec![0.0; n], up.clone(), vec![true; n]);
            let (mut lo, mut hi, mut st) = (p.col_lo.clone(), p.col_up.clone(), Stat::default());
            let ok = tighten(&p, &mut lo, &mut hi, &mut st, false);
            hit += (st.bounds > 0) as usize;
            fix += (st.fixed > 0) as usize;
            inf += !ok as usize;
            let mut x = vec![0.0; n];
            loop {
                if p.is_feasible(&x, 1e-9) {
                    assert!(ok && (0..n).all(|j| x[j] >= lo[j] && x[j] <= hi[j]), "{it}: {x:?} を失う (ok {ok}) {lo:?} {hi:?} {:?}", p.rows);
                }
                let Some(j) = (0..n).find(|&j| x[j] < up[j]) else { break };
                x[j] += 1.0;
                x[..j].fill(0.0);
            }
        }
        assert!(hit > 300 && fix > 300 && inf > 50, "当たりが少ない: {hit} {fix} {inf}");
    }
}
