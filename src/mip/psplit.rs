//! 試作 `ENOMOTO_MIP_PSPLIT` (既定は切、記録は analysis/reform_20261229/3_psplit): 大 M で切り替える「どれか 1 つの条件を守る」離接を、列の組に分けた
//! 凸包 (P-split、arXiv 2202.05198 の考え方) で強くする。列は増やさず、拡張した空間の双対から元の列だけのカットを作る。
//!
//! - 離接 ([`detect`]): ちょうど 1 つが 1 になる 0-1 の式 z_k (`y` と `1 − y`、`Σ z = 1` の列、`Σ z ≤ 1` の列と `1 − Σ z`)。z_k = 1 を代入した行の
//!   残りが箱で冗長でなければ場合 k の条件 `a x ≤ b_k` とし、同じ列でつながる条件を 1 つの塊にする。2 行以上・2 つ以上の場合にまたがる塊だけを使う。
//! - カット: どんな λ でも `λx ≤ Σ_k h_k z_k` (h_k は場合 k の条件と箱の上の λx の上からの押さえ)。z_k = 1 の解は場合 k の条件を満たすので正しい。
//!   h_k は μ ≥ 0 の弱双対 `Σ μ_r b_rk + Σ_j max_箱 (λ_j − Σ μ_r a_rj) x_j` で押さえるので、分離の LP の誤差は正しさに入らない。
//! - λ の選び方 ([`Disj::separate`]): 今の点を場合ごとの写しの和に分ける小さい LP (はみ出しの和を最小にする) の双対。列を P 組に分け、行の部分和ごとに
//!   写しを 1 本持つ。P = 1 は締めた大 M と同じ、P = 列の数で凸包。
//!
//! 値の文字: `1` (P を 2 から始め、切れない離接だけ倍にする)、`2`・`4`・`8` (P を固定)、`n` (凸包)。`b` は 0-1 列だけの塊も使う。`t` は木の中でも分ける。

use super::cuts::RawCut;
use super::lp::{LpStatus, SolveLimits};
use super::problem::MipProblem;
use crate::fixhash::HashMap;
use crate::simplex::mip_lp::TwoStageLp;

const INF: f64 = f64::INFINITY;

pub(crate) fn has(c: char) -> bool {
    env_str!("ENOMOTO_MIP_PSPLIT").is_some_and(|v| v != "0" && v != "off" && v.contains(c))
}

pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_PSPLIT").is_some_and(|v| v != "0" && v != "off")
}

/// 1 つの塊。場合 0..g.len() は `z = 列`、`rest` なら最後に `1 − Σ g` の場合が付く
#[derive(Clone)]
pub(crate) struct Disj {
    g: Vec<usize>,
    rest: bool,
    /// 条件に出る列
    cols: Vec<usize>,
    /// 条件の左辺 (列は `cols` の番号)
    rows: Vec<Vec<(usize, f64)>>,
    /// 条件のある場合: (場合の番号, [(行, 右辺)])
    cases: Vec<(usize, Vec<(usize, f64)>)>,
    /// 条件のない場合
    free: Vec<usize>,
    /// 組の数 (0 は列の数)
    parts: usize,
    /// 続けて切れなかった回数と、次に試す回
    miss: u32,
    next: u32,
}

/// 分離器の状態 (問題ごとに 1 つ)
#[derive(Clone)]
pub(crate) struct State {
    pub ds: Vec<Disj>,
    call: u32,
    /// 分離の回数・解いた LP・カット・秒
    pub stat: (u32, u64, u64, f64),
}

fn find(p: &mut [u32], mut a: usize) -> usize {
    while p[a] as usize != a {
        p[a] = p[p[a] as usize];
        a = p[a] as usize;
    }
    a
}

/// 離接を探す
pub(crate) fn detect(p: &MipProblem) -> State {
    let bin = |j: usize| p.is_int[j] && p.col_lo[j] == 0.0 && p.col_up[j] == 1.0;
    let fixed = |j: usize| p.col_lo[j] == p.col_up[j];
    let all = has('b');
    // 行の側ごと (0: ≤ row_up、1: ≥ row_lo を符号を変えたもの) の最大の活動量 (有限の分, 無限の項の数)。0-1 でない列があるか
    let mut act = vec![[(0.0f64, 0u32); 2]; p.m];
    let mut mixed = vec![false; p.m];
    let top = |j: usize, a: f64| if a > 0.0 { a * p.col_up[j] } else { a * p.col_lo[j] };
    for i in 0..p.m {
        for &(j, a) in p.rows[i].iter() {
            mixed[i] |= !bin(j) && !fixed(j);
            for (s, t) in [top(j, a), top(j, -a)].into_iter().enumerate() {
                if t.is_finite() { act[i][s].0 += t } else { act[i][s].1 += 1 }
            }
        }
    }
    // 組 (行, 列, 等式か)
    let mut groups: Vec<(usize, Vec<usize>, bool)> = Vec::new();
    let mut in_eq = vec![false; p.n];
    for i in 0..p.m {
        let (r, u) = (&p.rows[i], p.row_up[i]);
        if r.len() >= 2 && u > 0.0 && u.is_finite() && r.iter().all(|&(j, a)| a == u && bin(j)) {
            let eq = p.row_lo[i] == u;
            r.iter().for_each(|&(j, _)| in_eq[j] |= eq);
            groups.push((i, r.iter().map(|e| e.0).collect(), eq));
        }
    }
    groups.extend((0..p.n).filter(|&j| bin(j) && !in_eq[j]).map(|j| (usize::MAX, vec![j], false)));
    let mut out = Vec::new();
    let mut pos = vec![u32::MAX; p.n];
    let mut par: Vec<u32> = (0..p.n as u32).collect();
    for (own, g, eq) in groups {
        let nk = g.len() + usize::from(!eq);
        // 触る行: 行 → 組の列の (場合, 係数)
        let mut hit: std::collections::BTreeMap<usize, Vec<(usize, f64)>> = Default::default();
        for (k, &j) in g.iter().enumerate() {
            for &(i, a) in p.cols[j].iter().filter(|e| e.0 != own && (all || mixed[e.0])) {
                hit.entry(i).or_default().push((k, a));
            }
        }
        // 残りの最大の活動量で冗長でない場合を選ぶ。行を開くのは、2 つ以上の場合に条件があるときだけ
        let mut cand: Vec<(usize, f64, Vec<(usize, f64)>)> = Vec::new();
        let mut kset = std::collections::BTreeSet::new();
        for (&i, zs) in &hit {
            if p.rows[i].len() == zs.len() {
                continue;
            }
            for (s, sg, b) in [(0, 1.0, p.row_up[i]), (1, -1.0, -p.row_lo[i])] {
                if !b.is_finite() {
                    continue;
                }
                let hi = if act[i][s].1 > 0 { INF } else { act[i][s].0 - zs.iter().map(|e| (sg * e.1).max(0.0)).sum::<f64>() };
                let mut rhs = vec![b; nk];
                zs.iter().for_each(|&(k, a)| rhs[k] -= sg * a);
                let cs: Vec<(usize, f64)> = rhs.iter().copied().enumerate().filter(|&(_, r)| hi > r + 1e-6 * (1.0 + r.abs())).collect();
                if cs.is_empty() || (cs.len() == nk && cs.iter().all(|c| c.1 == cs[0].1)) {
                    continue;
                }
                kset.extend(cs.iter().map(|c| c.0));
                cand.push((i, sg, cs));
            }
        }
        if cand.len() < 2 || kset.len() < 2 {
            continue;
        }
        g.iter().enumerate().for_each(|(k, &j)| pos[j] = k as u32);
        let rows: Vec<Vec<(usize, f64)>> = cand.iter().map(|c| p.rows[c.0].iter().filter(|e| pos[e.0] == u32::MAX).map(|&(j, a)| (j, c.1 * a)).collect()).collect();
        g.iter().for_each(|&j| pos[j] = u32::MAX);
        for r in &rows {
            let a = find(&mut par, r[0].0);
            for e in &r[1..] {
                let b = find(&mut par, e.0);
                par[b] = a as u32;
            }
        }
        let mut comp: std::collections::BTreeMap<usize, Vec<usize>> = Default::default();
        for (q, r) in rows.iter().enumerate() {
            comp.entry(find(&mut par, r[0].0)).or_default().push(q);
        }
        for qs in comp.values() {
            let mut cases: std::collections::BTreeMap<usize, Vec<(usize, f64)>> = Default::default();
            let mut ix: HashMap<usize, usize> = HashMap::default();
            let mut cols = Vec::new();
            // 列が出る行の数と、場合の番号 (2 つ以上なら usize::MAX)
            let mut seen: Vec<(u32, usize)> = Vec::new();
            let mut rs = Vec::new();
            for (t, &q) in qs.iter().enumerate() {
                let kc = if cand[q].2.len() == 1 { cand[q].2[0].0 } else { usize::MAX };
                rs.push(rows[q].iter().map(|&(j, a)| {
                    let v = *ix.entry(j).or_insert_with(|| { cols.push(j); seen.push((0, kc)); cols.len() - 1 });
                    seen[v].0 += 1;
                    if seen[v].1 != kc { seen[v].1 = usize::MAX }
                    (v, a)
                }).collect::<Vec<_>>());
                for &(k, b) in &cand[q].2 {
                    cases.entry(k).or_default().push((t, b));
                }
            }
            if qs.len() < 2 || cases.len() < 2 || !seen.iter().zip(&cols).any(|(s, &j)| s.0 > 1 && s.1 == usize::MAX && (all || !bin(j))) {
                continue;
            }
            let free = (0..nk).filter(|k| !cases.contains_key(k)).collect();
            let parts = if has('n') { 0 } else if has('4') { 4 } else if has('8') { 8 } else { 2 };
            out.push(Disj { g: g.clone(), rest: !eq, cols, rows: rs, cases: cases.into_iter().collect(), free, parts, miss: 0, next: 0 });
        }
        for r in &rows {
            r.iter().for_each(|e| par[e.0] = e.0 as u32);
        }
    }
    State { ds: out, call: 0, stat: (0, 0, 0, 0.0) }
}

/// `max { c x : a x ≤ b (μ), 箱 }` の弱双対 `μ b + Σ_j max_箱 (c_j − μ a_j) x_j` を最小にする μ ≥ 0。`a` は (列, 係数)。箱が無限の列は、残りがその側で
/// 0 以下でなければ押さえられないので、μ の範囲にする。範囲が空なら `None`
fn best_mu(c: &[f64], a: &[(usize, f64)], b: f64, lo: &[f64], up: &[f64]) -> Option<f64> {
    let (mut dl, mut du) = (0.0f64, INF);
    for &(j, v) in a {
        // c − μ v ≤ 0 (上が無限)、≥ 0 (下が無限)
        let t = c[j] / v;
        if up[j] == INF { if v > 0.0 { dl = dl.max(t) } else { du = du.min(t) } }
        if lo[j] == -INF { if v > 0.0 { du = du.min(t) } else { dl = dl.max(t) } }
    }
    if dl > du {
        return None;
    }
    let mut slope = b;
    let mut bp: Vec<(f64, f64)> = Vec::new();
    for &(j, v) in a {
        let t = c[j] / v;
        // μ が dl を少し越えたときの残りの符号
        let r = if t > dl { v > 0.0 } else { v < 0.0 };
        let x = if r { up[j] } else { lo[j] };
        slope -= v * x;
        if t > dl {
            bp.push((t, (v * (up[j] - lo[j])).abs()));
        }
    }
    if slope.is_nan() || slope >= 0.0 {
        return Some(dl);
    }
    bp.sort_unstable_by(|p, q| p.0.total_cmp(&q.0));
    for (t, d) in bp {
        slope += d;
        if t >= du || slope >= 0.0 {
            return Some(t.min(du));
        }
    }
    // 傾きが負のまま: 条件と箱が両立しない (どんな値でも押さえになる)。範囲の終わりで止める
    Some(if du.is_finite() { du } else { dl })
}

impl Disj {
    /// 場合 `k` の z の値
    fn z(&self, k: usize, x: &[f64]) -> f64 {
        if k < self.g.len() { x[self.g[k]] } else { 1.0 - self.g.iter().map(|&j| x[j]).sum::<f64>() }
    }

    /// 場合の条件 `cs` と箱の上の `c x` の、上からの押さえ。μ は座標ごとに最小にする (始めは `mu`)
    fn support(&self, c: &[f64], cs: &[(usize, f64)], mu: &mut [f64], lo: &[f64], up: &[f64]) -> f64 {
        let mut r: Vec<f64> = c.to_vec();
        for (m, &(q, _)) in mu.iter().zip(cs) {
            self.rows[q].iter().for_each(|&(j, a)| r[j] -= m * a);
        }
        let val = |mu: &[f64]| -> f64 {
            // 丸めの誤差を溜めないように、最初から作り直して押さえる
            let mut r: Vec<f64> = c.to_vec();
            let (mut s, mut e) = (0.0f64, 0.0f64);
            for (m, &(q, b)) in mu.iter().zip(cs).filter(|t| *t.0 > 0.0) {
                self.rows[q].iter().for_each(|&(j, a)| r[j] = (-m).mul_add(a, r[j]));
                s += m * b;
                e += (m * b).abs();
            }
            for (j, &v) in r.iter().enumerate().filter(|t| *t.1 != 0.0) {
                let t = v * if v > 0.0 { up[j] } else { lo[j] };
                s += t;
                e += t.abs();
            }
            if e.is_finite() { s + 1e-12 * e } else { INF }
        };
        let mut best = val(mu);
        for _ in 0..if cs.len() > 1 { 2 * cs.len() } else { 1 } {
            let mut moved = false;
            for t in 0..cs.len() {
                let (q, b) = cs[t];
                let old = mu[t];
                self.rows[q].iter().for_each(|&(j, a)| r[j] += old * a);
                let new = best_mu(&r, &self.rows[q], b, lo, up).unwrap_or(old);
                mu[t] = new;
                let v = if new == old { best } else { val(mu) };
                if v < best {
                    moved |= v < best - 1e-9 * (1.0 + best.abs()) || best == INF;
                    best = v;
                } else {
                    mu[t] = old;
                }
                self.rows[q].iter().for_each(|&(j, a)| r[j] -= mu[t] * a);
            }
            if !moved {
                break;
            }
        }
        best
    }

    /// 点 `x` を切るカットを 1 本作る。`parts` は組の数。返り値の 2 つ目は組の数がもう列の数に届いているか
    fn separate(&self, parts: usize, glo: &[f64], gup: &[f64], x: &[f64], lps: &mut u64) -> Option<RawCut> {
        let nc = self.cols.len();
        let p = if parts == 0 { nc } else { parts.min(nc) };
        let zc: Vec<f64> = self.cases.iter().map(|c| self.z(c.0, x).max(0.0)).collect();
        let zf: f64 = self.free.iter().map(|&k| self.z(k, x).max(0.0)).sum();
        let tot = zf + zc.iter().sum::<f64>();
        // 1 つの場合が 1 なら、点はその場合の条件を満たしている (元の行が LP にある)
        if tot <= 0.0 || zc.iter().fold(zf, |m, &v| m.max(v)) >= tot - 1e-6 {
            return None;
        }
        let lo: Vec<f64> = self.cols.iter().map(|&j| glo[j]).collect();
        let up: Vec<f64> = self.cols.iter().map(|&j| gup[j]).collect();
        // 部分和 (行の組ごと。比例するものは 1 つにまとめる)
        let mut dirs: Vec<Vec<(usize, f64)>> = Vec::new();
        let mut key: HashMap<Vec<(usize, u64)>, usize> = HashMap::default();
        let mut use_: Vec<Vec<(usize, f64)>> = Vec::with_capacity(self.rows.len());
        for r in &self.rows {
            let mut by: Vec<(usize, usize, f64)> = r.iter().map(|&(j, a)| (j * p / nc, j, a)).collect();
            by.sort_unstable_by_key(|e| (e.0, e.1));
            let mut u = Vec::new();
            for g in by.chunk_by(|a, b| a.0 == b.0) {
                let s = g[0].2;
                let d: Vec<(usize, f64)> = g.iter().map(|e| (e.1, e.2 / s)).collect();
                let k: Vec<(usize, u64)> = d.iter().map(|e| (e.0, e.1.to_bits())).collect();
                let e = *key.entry(k).or_insert_with(|| { dirs.push(d); dirs.len() - 1 });
                u.push((e, s));
            }
            use_.push(u);
        }
        // 分ける LP: 写し w (部分和 e・場合 c)、はみ出し s±。Σ_c w + s⁺ − s⁻ = α_e(x*)、場合の条件 Σ w ≤ b z*、最小化 Σ (s⁺ + s⁻) / 幅
        let ne = dirs.len();
        let (mut cl, mut cu, mut cc) = (Vec::new(), Vec::new(), Vec::new());
        let mut rows: Vec<Vec<(usize, f64)>> = vec![Vec::new(); ne];
        let (mut rl, mut ru) = (Vec::new(), Vec::new());
        let mut wide = Vec::new();
        let mut left = Vec::new();
        for (e, d) in dirs.iter().enumerate() {
            let (mut l, mut u, mut v) = (0.0, 0.0, 0.0);
            for &(j, a) in d {
                l += a * if a > 0.0 { lo[j] } else { up[j] };
                u += a * if a > 0.0 { up[j] } else { lo[j] };
                v += a * x[self.cols[j]];
            }
            wide.push((l, u));
            left.push(zf + zc.iter().sum::<f64>());
            let w = if (u - l).is_finite() { (u - l).max(1e-9) } else { 1.0 + v.abs() };
            for s in [1.0, -1.0] {
                rows[e].push((cl.len(), s));
                cl.push(0.0);
                cu.push(INF);
                cc.push(1.0 / w);
            }
            rl.push(v);
            ru.push(v);
        }
        let bnd = |b: f64, z: f64| if b.is_finite() { b * z } else { b };
        for (c, cs) in self.cases.iter().enumerate() {
            let mut at: HashMap<usize, usize> = HashMap::default();
            for &(q, b) in &cs.1 {
                let mut r = Vec::new();
                for &(e, s) in &use_[q] {
                    let v = *at.entry(e).or_insert_with(|| {
                        rows[e].push((cl.len(), 1.0));
                        cl.push(bnd(wide[e].0, zc[c]));
                        cu.push(bnd(wide[e].1, zc[c]));
                        cc.push(0.0);
                        left[e] -= zc[c];
                        cl.len() - 1
                    });
                    r.push((v, s));
                }
                r.sort_unstable_by_key(|e| e.0);
                rows.push(r);
                rl.push(-INF);
                ru.push(b * zc[c]);
            }
        }
        for e in 0..ne {
            let z = left[e].max(0.0);
            rows[e].push((cl.len(), 1.0));
            cl.push(bnd(wide[e].0, z));
            cu.push(bnd(wide[e].1, z));
            cc.push(0.0);
        }
        *lps += 1;
        let mut lp = TwoStageLp::new(&cl, &cu, &cc, &rows, &rl, &ru);
        if lp.solve(&SolveLimits::default()) != LpStatus::Optimal || lp.objective() <= 1e-6 {
            return None;
        }
        let y = lp.row_duals();
        // λ を列の上に戻し、2 の冪の刻みに丸める (箱が無限の列で、残りがちょうど 0 になるように)
        let snap = |v: f64, g: f64| (v / g).round() * g;
        let mx = y[..ne].iter().fold(0.0f64, |m, v| m.max(v.abs()));
        if !(mx > 0.0 && mx.is_finite()) {
            return None;
        }
        let g = 2f64.powi(mx.log2().floor() as i32 - 24);
        let mut lam = vec![0.0; nc];
        for (d, &v) in dirs.iter().zip(&y[..ne]) {
            d.iter().for_each(|&(j, a)| lam[j] += snap(v, g) * a);
        }
        // 場合ごとの押さえ
        let nk = self.g.len() + usize::from(self.rest);
        let mut h = vec![INF; nk];
        let mut q = ne;
        for cs in &self.cases {
            let mut mu: Vec<f64> = (0..cs.1.len()).map(|t| snap((-y[q + t]).max(0.0), g)).collect();
            q += cs.1.len();
            h[cs.0] = self.support(&lam, &cs.1, &mut mu, &lo, &up);
        }
        if !self.free.is_empty() {
            let v = self.support(&lam, &[], &mut [], &lo, &up);
            self.free.iter().for_each(|&k| h[k] = v);
        }
        if h.iter().any(|v| !v.is_finite()) {
            return None;
        }
        // λx ≤ Σ h_k z_k。`1 − Σ g` の場合の h は定数と列の係数に分ける
        let h0 = if self.rest { h[self.g.len()] } else { h.iter().copied().sum::<f64>() / nk as f64 };
        let mut coefs: Vec<(usize, f64)> = self.cols.iter().zip(&lam).map(|(&j, &v)| (j, v)).collect();
        // Σ g = 1 の組では Σ h_k z_k = h0 + Σ (h_k − h0) z_k と書いて係数を小さくする
        coefs.extend(self.g.iter().zip(&h).map(|(&j, &v)| (j, h0 - v)));
        coefs.retain(|e| e.1 != 0.0);
        coefs.sort_unstable_by_key(|e| e.0);
        let a: f64 = coefs.iter().map(|&(j, v)| v * x[j]).sum();
        let nrm = coefs.iter().map(|e| e.1 * e.1).sum::<f64>().sqrt();
        (a > h0 + 1e-6 * (nrm + h0.abs())).then_some(RawCut { coefs, rhs: h0, kind: 0 })
    }
}

/// 今の点を切るカットを集める
pub(crate) fn cuts(st: &mut State, lo: &[f64], up: &[f64], x: &[f64], deadline: Option<std::time::Instant>) -> Vec<RawCut> {
    let t = std::time::Instant::now();
    let grow = has('1');
    let mut out = Vec::new();
    st.call += 1;
    st.stat.0 += 1;
    for d in st.ds.iter_mut() {
        if d.next > st.call {
            continue;
        }
        if deadline.is_some_and(|e| std::time::Instant::now() >= e) {
            break;
        }
        let mut c = d.separate(d.parts, lo, up, x, &mut st.stat.1);
        while c.is_none() && grow && d.parts != 0 && d.parts < d.cols.len() {
            d.parts *= 2;
            c = d.separate(d.parts, lo, up, x, &mut st.stat.1);
        }
        match c {
            Some(c) => {
                d.miss = 0;
                out.push(c);
            }
            // 切れなかった離接は、続けて切れなかった回数だけ間を空ける
            None => {
                d.miss += 1;
                d.next = st.call + d.miss;
            }
        }
    }
    st.stat.2 += out.len() as u64;
    st.stat.3 += t.elapsed().as_secs_f64();
    out
}
