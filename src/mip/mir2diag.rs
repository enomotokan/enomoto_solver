//! 診断 `ENOMOTO_MIP_DIAG_MIR2` (既定では使わない。analysis/cutcount_20261230/mir2): 今の c-MIR と同じ元の式・置き換え・δ から、
//! 2 段の MIR (Dash, Goycoolea & Günlük 2006、Optimization Online 2006/07 の式 (3) と 3.2 節の α の選び方) と、
//! 範囲を使う MIR (mingling の考え。式と証明は README の 2 節) を作る。測る側は [`super::super::separation`] の `mir2sep`。
use super::*;
use std::sync::atomic::{AtomicBool, Ordering::Relaxed};
use std::sync::Mutex;

/// 集めた元の式 `Σ a_k v_k <= rhs` と出どころ (分離器の番号、まだ決まっていなければ 255)
pub struct Base {
    pub row: Vec<(usize, f64)>,
    pub rhs: f64,
    pub src: u8,
}
/// 分離のときの変数の表の写し
pub struct Kept {
    pub lo: Vec<f64>,
    pub up: Vec<f64>,
    pub is_int: Vec<bool>,
    pub vb: Option<VarBounds>,
    pub imp: Option<Vec<bool>>,
    pub rows: Vec<Vec<(usize, f64)>>,
}
static REC: AtomicBool = AtomicBool::new(false);
static BASES: Mutex<Vec<Base>> = Mutex::new(Vec::new());
static KEPT: Mutex<Option<Kept>> = Mutex::new(None);

#[inline(always)]
pub fn recording() -> bool {
    REC.load(Relaxed)
}
pub fn start() {
    BASES.lock().unwrap().clear();
    *KEPT.lock().unwrap() = None;
    REC.store(true, Relaxed);
}
pub fn stop() -> (Vec<Base>, Option<Kept>) {
    REC.store(false, Relaxed);
    (std::mem::take(&mut *BASES.lock().unwrap()), KEPT.lock().unwrap().take())
}
pub fn record(row: &[(usize, f64)], rhs: f64) {
    BASES.lock().unwrap().push(Base { row: row.to_vec(), rhs, src: 255 });
}
/// まだ出どころの決まっていない式の出どころを `src` にする (分離器 1 つが終わるごとに呼ぶ)
pub fn tag(src: u8) {
    for b in BASES.lock().unwrap().iter_mut().rev() {
        if b.src != 255 {
            break;
        }
        b.src = src;
    }
}
pub fn keep(v: &CutVars, rows: &[Vec<(usize, f64)>]) {
    let mut k = KEPT.lock().unwrap();
    if k.is_none() {
        *k = Some(Kept { lo: v.lo.to_vec(), up: v.up.to_vec(), is_int: v.is_int.to_vec(), vb: v.vb.cloned(), imp: v.imp.map(|m| m.to_vec()), rows: rows.to_vec() });
    }
}

/// 1 段の c-MIR ([`cmir_terms_fast_ws`]) と同じ δ の候補
fn deltas(terms: &[Term], beta: f64) -> Vec<f64> {
    let mut d: Vec<f64> = Vec::new();
    for t in terms {
        if t.int && t.yv > 1e-6 && t.yv < t.yu - 1e-6 && t.a.abs() > 1e-6 {
            let a = t.a.abs();
            if !d.iter().any(|&e| (e - a).abs() <= 1e-9 * a) {
                d.push(a);
            }
        }
        if d.len() >= 8 {
            break;
        }
    }
    if d.is_empty() {
        let m = terms.iter().filter(|t| t.int).map(|t| t.a.abs()).fold(0.0, f64::max);
        if m > 0.0 {
            d.push(m);
        }
    }
    for i in 0..d.len() {
        for e in 1..=3 {
            d.push(d[i] / (1u64 << e) as f64);
        }
    }
    let mut best: Option<(f64, f64)> = None;
    for &q in &d {
        if let Some(e) = mir_efficacy(terms, beta, q) {
            if best.is_none_or(|b| e > b.1) {
                best = Some((q, e));
            }
        }
    }
    cmirdelta_extend(terms, &mut d, best.map(|b| b.0));
    d
}

/// 丸めの関数 1 つ: 整数の項の係数と、連続の項の倍率・右辺
trait Round {
    fn int(&self, at: f64) -> f64;
    fn cont(&self) -> f64;
    fn rhs(&self) -> f64;
}

/// 2 段の MIR。`Σ at y − s <= b` (δ で割った後) を `Σ (−at) y + s >= −b` とみて論文の式 (3) を当て、ρτ で割って `<=` に戻したもの
#[derive(Clone, Copy)]
struct Two {
    alpha: f64,
    rho: f64,
    tau: f64,
    rhs: f64,
}
/// 論文 3.2 節の数値の条件
const A_MIN: f64 = 5e-4;
const A_GAP: f64 = 5e-4;
const A_DIFF: f64 = 1e-3;
const T_MAX: f64 = 20.0;

impl Two {
    fn new(beta: f64, delta: f64, alpha: f64) -> Option<Two> {
        let b = beta / delta;
        let f0 = b - b.floor();
        if !f0_ok(f0, delta) || b.abs() > MAX_SCALE {
            return None;
        }
        let bh = 1.0 - f0;
        let q = bh / alpha;
        if !(alpha >= A_MIN && alpha < bh && q <= T_MAX) {
            return None;
        }
        let tau = q.ceil();
        if alpha > 1.0 / tau || alpha < bh / tau + A_GAP {
            return None;
        }
        let rho = bh - alpha * (tau - 1.0);
        (rho > 1e-9).then_some(Two { alpha, rho, tau, rhs: b.floor() })
    }
}
impl Round for Two {
    fn int(&self, at: f64) -> f64 {
        let a = -at;
        let (fl, rt) = (a.floor(), self.rho * self.tau);
        let ah = a - fl;
        let (k, l) = ((ah / self.alpha).floor(), (ah / self.alpha).ceil());
        -(fl + rt.min(k * self.rho + ah - k * self.alpha).min(l * self.rho) / rt)
    }
    fn cont(&self) -> f64 {
        1.0 / (self.rho * self.tau)
    }
    fn rhs(&self) -> f64 {
        self.rhs
    }
}

/// 範囲を使う MIR (README の 2 節)。`top` = β + C (整数のまま残した負の係数の項が最大まで働いた時の右辺)、`cap` = max(0, A⁺ − β)
/// (正の係数の項が最大の時に、この行を緩めるのに要る量)。どちらも δ で割った後
#[derive(Clone, Copy)]
struct Bnd {
    f0: f64,
    rhs: f64,
    top: f64,
    cap: f64,
}
impl Bnd {
    fn mir(&self, at: f64) -> f64 {
        at.floor() + ((at - at.floor()) - self.f0).max(0.0) / (1.0 - self.f0)
    }
}
impl Round for Bnd {
    fn int(&self, at: f64) -> f64 {
        if at > self.top {
            self.mir(self.top) + (at - self.top) / (1.0 - self.f0)
        } else if at < -self.cap {
            self.mir(-self.cap)
        } else {
            self.mir(at)
        }
    }
    fn cont(&self) -> f64 {
        1.0 / (1.0 - self.f0)
    }
    fn rhs(&self) -> f64 {
        self.rhs
    }
}

/// 効き目 (y の空間の違反 / ノルム)。`min` を超えなければ `None`。`relaxed` の項は連続として扱う
fn eff<R: Round>(terms: &[Term], delta: f64, r: &R, relaxed: &[bool], min: f64) -> Option<f64> {
    let rel = |i: usize| relaxed.get(i).copied().unwrap_or(false);
    let c = |i: usize, t: &Term| if t.int && !rel(i) { r.int(t.a / delta) } else { t.a / delta * r.cont() };
    let (mut act, mut lb) = (0.0, 0.0);
    for (i, t) in terms.iter().enumerate().filter(|(_, t)| t.yv != 0.0) {
        let v = c(i, t);
        act += v * t.yv;
        lb += v * v;
    }
    let viol = act - r.rhs();
    if viol <= 1e-6 || (min > 0.0 && viol <= min * f64::sqrt(lb) * (1.0 - 1e-9)) {
        return None;
    }
    let norm: f64 = terms.iter().enumerate().map(|(i, t)| c(i, t).powi(2)).sum();
    Some(viol / norm.sqrt()).filter(|&e| norm > 0.0 && e > min)
}

fn build<R: Round>(vars: &CutVars, terms: &[Term], delta: f64, r: &R, relaxed: &[bool]) -> Option<RawCut> {
    let mut coefs = Vec::with_capacity(terms.len());
    let mut rhs = r.rhs();
    for (i, t) in terms.iter().enumerate() {
        let c = if t.int && !relaxed.get(i).copied().unwrap_or(false) { r.int(t.a / delta) } else { t.a / delta * r.cont() };
        if c != 0.0 {
            rhs += unsubstitute(vars, t, c, &mut coefs);
        }
    }
    (!coefs.is_empty()).then_some(RawCut { coefs, rhs, kind: 0 })
}

/// 補いの向きの反転 (1 段の c-MIR と同じ順・同じ数)。`f(項, β, 今の効き目)` は反転した後の効き目 (良くならなければ `None`)
fn flips(terms: &mut [Term], beta: &mut f64, e: &mut f64, f: impl Fn(&[Term], f64, f64) -> Option<f64>) {
    let mut tried = 0;
    for i in 0..terms.len() {
        let t = terms[i];
        if !t.int || !t.yu.is_finite() || t.yv <= 1e-6 {
            continue;
        }
        tried += 1;
        if tried > 50 {
            break;
        }
        let b2 = *beta - t.a * t.yu;
        terms[i] = Term { a: -t.a, comp: !t.comp, yv: t.yu - t.yv, ..t };
        match f(terms, b2, *e + 1e-9) {
            Some(q) => (*e, *beta) = (q, b2),
            None => terms[i] = t,
        }
    }
}

/// 論文 3.2 節の α の候補: LP 値が正の整数の項ごとに、係数の小数部 (`>=` の向き) を割って使える値になる最も小さい整数 t で割ったもの
fn alphas(terms: &[Term], beta: f64, delta: f64, out: &mut Vec<Two>) {
    out.clear();
    let b = beta / delta;
    let bh = 1.0 - (b - b.floor());
    for t in terms.iter().filter(|t| t.int && t.yv > 1e-6) {
        let a = -t.a / delta;
        let ah = a - a.floor();
        // α < b̂ なので t は â/b̂ から始めれば足り、α が下限を割ったら終える (1 から順に試すと、b̂ が小さい時に 1 式で 100 万回回っていた)
        let q0 = ((ah / bh).floor().min(1e9) as usize).max(1);
        for q in q0..=((T_MAX * ah / bh).min(1e9) as usize) {
            if ah / (q as f64) < A_MIN {
                break;
            }
            if let Some(r) = Two::new(beta, delta, ah / q as f64) {
                if out.iter().all(|o| (o.alpha - r.alpha).abs() >= A_DIFF) {
                    out.push(r);
                }
                break;
            }
        }
    }
}

/// 2 段の MIR の、効き目の良い 2 本 (論文と同じ本数)
pub fn two_step(vars: &CutVars, base: &[(usize, f64)], rhs: f64) -> Vec<RawCut> {
    let Some((terms, beta)) = substitute(vars, base, rhs) else { return Vec::new() };
    let mut best: Vec<(f64, f64, f64)> = Vec::new();
    let mut al = Vec::new();
    for d in deltas(&terms, beta) {
        alphas(&terms, beta, d, &mut al);
        for r in &al {
            let min = if best.len() < 2 { -1.0 } else { best[1].0 };
            if let Some(e) = eff(&terms, d, r, &[], min) {
                best.push((e, d, r.alpha));
                best.sort_by(|a, b| b.0.total_cmp(&a.0));
                best.truncate(2);
            }
        }
    }
    let mut out = Vec::new();
    for (e, d, a) in best {
        let (mut t, mut b, mut e) = (terms.clone(), beta, e);
        flips(&mut t, &mut b, &mut e, |t, b, m| eff(t, d, &Two::new(b, d, a)?, &[], m));
        out.extend(Two::new(b, d, a).and_then(|r| build(vars, &t, d, &r, &[])));
    }
    terms_put(terms);
    out
}

/// 範囲を使う MIR の、δ 1 つでの最良 (効き目, 関数, 連続として扱う項)。1 段の MIR と同じ式にしかならなければ `None`
fn bnd_best(terms: &[Term], beta: f64, delta: f64, min: f64) -> Option<(f64, Bnd, Vec<bool>)> {
    let b = beta / delta;
    let f0 = b - b.floor();
    if !f0_ok(f0, delta) || b.abs() > MAX_SCALE {
        return None;
    }
    let act = |s: f64| terms.iter().filter(|t| t.int && t.a * s > 0.0).map(|t| t.a.abs() * t.yu).sum::<f64>() / delta;
    let (pos, neg) = (act(1.0), act(-1.0));
    let mut r = Bnd { f0, rhs: b.floor(), top: b + neg, cap: (pos - b).max(0.0) };
    let mut relaxed = vec![false; terms.len()];
    let mut best = None;
    let mut m = min;
    if r.top >= 0.0 && terms.iter().any(|t| t.int && (t.a / delta > r.top || t.a / delta < -r.cap)) {
        if let Some(e) = eff(terms, delta, &r, &relaxed, m) {
            m = e;
            best = Some((e, r, relaxed.clone()));
        }
    }
    // 大きい正の係数 (β を超えるもの、大きい順に 8 種類 = δ の候補と同じ数) ごとに、top がそれを下回るまで負の項を連続の側へ移す。
    // 移す順は、LP の点で失う違反 ÷ 下がる top の小さい順
    let mut big: Vec<f64> = terms.iter().filter(|t| t.int && t.a / delta > b.max(0.0)).map(|t| t.a / delta).collect();
    big.sort_by(|a, b| b.total_cmp(a));
    big.dedup_by(|a, b| (*a - *b).abs() <= 1e-9 * *b);
    big.truncate(8);
    if big.is_empty() {
        return best;
    }
    let mut ord: Vec<(f64, usize)> = Vec::new();
    for (i, t) in terms.iter().enumerate().filter(|(_, t)| t.int && t.a < 0.0) {
        let a = t.a / delta;
        ord.push(((r.mir(a) - a / (1.0 - f0)) * t.yv / (-a * t.yu), i));
    }
    ord.sort_by(|a, b| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1)));
    let mut k = 0;
    // 無限の範囲は引き算できないので、残りの和を後ろから作っておく
    let mut rest = vec![0.0; ord.len() + 1];
    for q in (0..ord.len()).rev() {
        let t = &terms[ord[q].1];
        rest[q] = rest[q + 1] - t.a / delta * t.yu;
    }
    for a in big {
        let k0 = k;
        while k < ord.len() && b + rest[k] >= a {
            relaxed[ord[k].1] = true;
            k += 1;
        }
        if k == k0 || b + rest[k] < 0.0 {
            continue;
        }
        r.top = b + rest[k];
        if let Some(e) = eff(terms, delta, &r, &relaxed, m) {
            m = e;
            best = Some((e, r, relaxed.clone()));
        }
    }
    best
}

/// 範囲を使う MIR の最良の 1 本
pub fn mingle(vars: &CutVars, base: &[(usize, f64)], rhs: f64) -> Vec<RawCut> {
    let Some((mut terms, mut beta)) = substitute(vars, base, rhs) else { return Vec::new() };
    let mut best: Option<(f64, f64)> = None;
    for d in deltas(&terms, beta) {
        if let Some((e, _, _)) = bnd_best(&terms, beta, d, best.map_or(-1.0, |b| b.0)) {
            best = Some((e, d));
        }
    }
    let mut out = Vec::new();
    if let Some((mut e, d)) = best {
        flips(&mut terms, &mut beta, &mut e, |t, b, m| bnd_best(t, b, d, m).map(|q| q.0));
        if let Some((_, r, rel)) = bnd_best(&terms, beta, d, -1.0) {
            out.extend(build(vars, &terms, d, &r, &rel));
        }
    }
    terms_put(terms);
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    /// 小さい乱数の行の整数点を総当たりし、作った式が 1 点も切らないことを確かめる (連続の列は、点ごとに行を満たす最小の値)
    fn run(f: fn(&CutVars, &[(usize, f64)], f64) -> Vec<RawCut>, seed0: u64) -> (usize, usize) {
        let (mut cuts, mut bad) = (0, 0);
        for seed in 0..60_000u64 {
            let mut s = (seed0 + seed).wrapping_mul(0x9E37_79B9_7F4A_7C15) | 1;
            let mut rnd = |k: u64| {
                s ^= s << 13;
                s ^= s >> 7;
                s ^= s << 17;
                (s >> 11) % k
            };
            let n = 2 + rnd(3) as usize;
            let wide = rnd(2) == 0;
            let (mut lo, mut up) = (Vec::new(), Vec::new());
            let mut base = Vec::new();
            for j in 0..n {
                let l = rnd(4) as f64 - 2.0;
                lo.push(l);
                up.push(l + 1.0 + if wide { rnd(5) as f64 } else { 0.0 });
                let a = (1 + rnd(60)) as f64 / [1.0, 7.0][rnd(2) as usize];
                base.push((j, if rnd(3) == 0 { -a } else { a }));
            }
            // 連続の列 (係数は負、下限 0・上限なし)
            lo.push(0.0);
            up.push(f64::INFINITY);
            base.push((n, -((1 + rnd(9)) as f64)));
            let is_int: Vec<bool> = (0..=n).map(|j| j < n).collect();
            let amax: f64 = (0..n).map(|j| base[j].1 * if base[j].1 > 0.0 { up[j] } else { lo[j] }).sum();
            let amin: f64 = (0..n).map(|j| base[j].1 * if base[j].1 > 0.0 { lo[j] } else { up[j] }).sum();
            let rhs = amin + (amax - amin) * rnd(100) as f64 / 100.0;
            let mut x: Vec<f64> = (0..n).map(|j| lo[j] + (up[j] - lo[j]) * rnd(101) as f64 / 100.0).collect();
            x.push(0.0);
            let act: f64 = (0..n).map(|j| base[j].1 * x[j]).sum();
            x[n] = ((act - rhs) / -base[n].1).max(0.0);
            let vars = CutVars { lo: &lo, up: &up, is_int: &is_int, x: &x, vb: None, imp: None, rc: None };
            for c in f(&vars, &base, rhs) {
                cuts += 1;
                let mut p = lo.clone();
                loop {
                    let a: f64 = (0..n).map(|j| base[j].1 * p[j]).sum();
                    p[n] = ((a - rhs) / -base[n].1).max(0.0);
                    let l: f64 = c.coefs.iter().map(|&(j, v)| v * p[j]).sum();
                    let m = c.coefs.iter().map(|t| t.1.abs()).fold(1.0, f64::max);
                    if l > c.rhs + 1e-7 * m {
                        bad += 1;
                        if bad < 4 {
                            eprintln!("seed {seed}: {base:?} <= {rhs} lo {lo:?} up {up:?} cut {:?} <= {} point {p:?}", c.coefs, c.rhs);
                        }
                        break;
                    }
                    let mut j = 0;
                    while j < n && p[j] >= up[j] {
                        p[j] = lo[j];
                        j += 1;
                    }
                    if j == n {
                        break;
                    }
                    p[j] += 1.0;
                }
            }
        }
        (cuts, bad)
    }
    #[test]
    fn mir2_two_step_valid() {
        let (c, b) = run(two_step, 1);
        eprintln!("two-step cuts {c} bad {b}");
        assert!(c > 1000 && b == 0);
    }
    #[test]
    fn mir2_bounded_valid() {
        let (c, b) = run(mingle, 7_000_000);
        eprintln!("bounded cuts {c} bad {b}");
        assert!(c > 1000 && b == 0);
    }
}
