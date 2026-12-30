//! 試作 `ENOMOTO_MIP_TABSTAGE` (既定は切、analysis/cutcount_20261230/tabstage): 外側の主の根のカットのループが停滞で終わった直後に、
//! 単体表のカットだけの段を足す。`a` = 段 1 (停滞の後の普通のラウンドが、非零の予算・行の数の上限で捨てている単体表の行も使う)、
//! `b` = 段 1 で伸びなくなったら段 2 (同じ行に lift-and-project 型の入れ替え [`Lift`] をかけたカットも足す)。
//!
//! 続けるかは手間の持ち分で決める: 始めは、ループが最後に伸びてから止まるまでの手間。使った手間を引き、伸びをループ全体の (伸び ÷ 手間) で
//! 手間に直して足す。なくなるか、伸びなければ止める。段の全部で伸びなければ、足した行を外して LP の状態を戻す
//! ([`super::solver::Solver::tab_stage`])。手間は数えた手間だけ、分離は 1 本のスレッドで行う (スレッドの数で変わらない)。

use std::cell::Cell;

/// 段 2 も使うか
pub(crate) fn heavy() -> bool {
    val().is_some_and(|v| v.contains('b'))
}

/// 試作の中の比べ `p`: 重複だけでなく平行なもの (普段の選びの良いカットの平行度の上限 `ENOMOTO_T_CUTSEL_GOODMAXPAR` を越えるもの) も除く
pub(crate) fn parallel() -> bool {
    val().is_some_and(|v| v.contains('p'))
}

/// 1 回のループの記録 (主のスレッドだけ)
#[derive(Clone, Copy)]
pub(crate) struct Loop {
    /// 始めの手間・目的値
    pub t0: f64,
    pub o0: f64,
    /// 最後に停滞の幅より大きく伸びたラウンドの終わりの手間
    pub last: f64,
    /// 止まった理由
    pub why: &'static str,
}

thread_local! {
    static LOOP: Cell<Option<Loop>> = const { Cell::new(None) };
}

fn val() -> Option<&'static str> {
    env_str!("ENOMOTO_MIP_TABSTAGE").filter(|v| !v.is_empty() && *v != "0" && *v != "off")
}

pub(crate) fn on() -> bool {
    val().is_some()
}

/// ループの始め。`t` は作業のスレッドの分も足した手間の時計 (スレッドの数で変わらない)
pub(crate) fn begin(obj: f64, t: f64) {
    LOOP.with(|l| l.set(Some(Loop { t0: t, o0: obj, last: t, why: "none" })));
}

/// 停滞の幅より大きく伸びたラウンドの終わり
pub(crate) fn gained(t: f64) {
    LOOP.with(|l| {
        if let Some(mut s) = l.get() {
            s.last = t;
            l.set(Some(s));
        }
    });
}

pub(crate) fn stop(why: &'static str) {
    LOOP.with(|l| {
        if let Some(mut s) = l.get() {
            s.why = why;
            l.set(Some(s));
        }
    });
}

pub(crate) fn take() -> Option<Loop> {
    LOOP.with(|l| l.take())
}

/// 伸びが止まって (候補が尽きた場合を含む) 終わったか
pub(crate) fn stalled(why: &str) -> bool {
    why.contains("stall") || matches!(why, "flat_stop" | "progress_win" | "no_cands" | "no_chosen")
}

/// 段 2: 単体表の行に対する lift-and-project 型の入れ替え (Balas・Perregaard、Balas・Bonami の、元の単体表の上だけで行う考え方。式は
/// analysis/cutcount_20261230/tab/README.md で導いたもの)。
///
/// 列は z = (x, r) (r は LP の行の活動量)、式は `a_i x − r_i = 0`。基底の整数列 z_p の行 `z_p + Σ_J a_j (z_j − 境界) = 定数` を、
/// 分離 `z_p ≤ ⌊z̄_p⌋ または z_p ≥ ⌊z̄_p⌋ + 1` のまま、ほかの基底の行の倍数を足して変え、正規化した深さ
/// φ = (Σ d⁺ t̄ − f0 (1 − f̄)) / (1 + Σ |d|) を小さくする (d は境界からの距離で書いた係数、t̄ は今の点の境界からの距離、f0 は基底解での端数)。
/// 返す重み w からのカットは「w による行の和 = 0」と境界だけから作るので、入れ替えの計算の誤差は正しさに関わらない。
pub(crate) struct Lift<'a> {
    n: usize,
    rows: &'a [Vec<(usize, f64)>],
    cols: Vec<Vec<(usize, f64)>>,
    lo: &'a [f64],
    up: &'a [f64],
    z: &'a [f64],
    bs: crate::simplex::mip_lp::BasisSolver,
    basis: Vec<usize>,
    /// 非基底で固定でない
    nb: Vec<bool>,
    /// 1: 下限から、-1: 上限から、0: 境界なし
    side: Vec<i8>,
    zc: Vec<f64>,
}

type Eta = (usize, f64, Vec<(usize, f64)>);

fn shift(side: i8, lo: f64, up: f64) -> f64 {
    match side {
        1 => lo,
        -1 => up,
        _ => 0.0,
    }
}

fn tick(n: usize) {
    crate::ticks::add(crate::ticks::SEP, n as u64);
}

impl<'a> Lift<'a> {
    /// `z`・`lo`・`up` は列と行の活動量 (長さ n + 行の数)、`basis` は基底の位置ごとの番号
    pub fn new(rows: &'a [Vec<(usize, f64)>], n: usize, lo: &'a [f64], up: &'a [f64], z: &'a [f64], basis: Vec<usize>, bs: crate::simplex::mip_lp::BasisSolver) -> Self {
        let m = rows.len();
        let mut cols = vec![Vec::new(); n];
        for (i, r) in rows.iter().enumerate() {
            for &(j, a) in r {
                cols[j].push((i, a));
            }
        }
        let mut nb: Vec<bool> = vec![true; n + m];
        for &k in &basis {
            nb[k] = false;
        }
        let side: Vec<i8> = (0..n + m)
            .map(|k| {
                let (dl, du) = ((z[k] - lo[k]).abs(), (up[k] - z[k]).abs());
                if !dl.is_finite() && !du.is_finite() {
                    0
                } else if dl <= du || !du.is_finite() {
                    1
                } else {
                    -1
                }
            })
            .collect();
        let mut s = Lift { n, rows, cols, lo, up, z, bs, basis, nb, side, zc: z.to_vec() };
        let mut v = vec![0.0; m];
        for k in 0..n + m {
            if s.nb[k] {
                s.zc[k] = shift(s.side[k], lo[k], up[k]);
                s.add_col(&mut v, k, -s.zc[k]);
                s.nb[k] = lo[k] < up[k];
            }
        }
        s.bs.ftran(&mut v);
        for (i, &k) in s.basis.iter().enumerate() {
            s.zc[k] = v[i];
        }
        tick(2 * (n + m) + rows.iter().map(|r| r.len()).sum::<usize>());
        s
    }

    fn add_col(&self, v: &mut [f64], k: usize, c: f64) {
        if c == 0.0 {
        } else if k < self.n {
            for &(i, a) in &self.cols[k] {
                v[i] += c * a;
            }
        } else {
            v[k - self.n] -= c;
        }
    }

    fn ftran(&mut self, v: &mut [f64], et: &[Eta]) {
        self.bs.ftran(v);
        for (r, p, al) in et {
            let t = v[*r] / p;
            if t != 0.0 {
                for &(i, a) in al {
                    v[i] -= a * t;
                }
            }
            v[*r] = t;
        }
        tick(et.iter().map(|e| e.2.len()).sum());
    }

    fn btran_unit(&mut self, i: usize, et: &[Eta]) -> Vec<f64> {
        let mut c = vec![0.0; self.rows.len()];
        c[i] = 1.0;
        for (r, p, al) in et.iter().rev() {
            let s: f64 = al.iter().map(|&(i, a)| a * c[i]).sum();
            c[*r] = (c[*r] - s) / p;
        }
        tick(et.iter().map(|e| e.2.len()).sum());
        self.bs.btran(&mut c);
        c
    }

    /// 重み w による行の和の、非零の係数 (番号, 値)
    fn row(&self, w: &[f64], work: &mut [f64]) -> Vec<(usize, f64)> {
        let mut touched = Vec::new();
        let mut out = Vec::new();
        let mut nz = w.len();
        for (i, &wi) in w.iter().enumerate() {
            if wi != 0.0 {
                nz += self.rows[i].len();
                for &(j, a) in &self.rows[i] {
                    if work[j] == 0.0 {
                        touched.push(j);
                        work[j] = 1e-300;
                    }
                    work[j] += wi * a;
                }
                out.push((self.n + i, -wi));
            }
        }
        for j in touched {
            let v = std::mem::take(&mut work[j]);
            out.push((j, v));
        }
        out.retain(|e| e.1.abs() > 1e-11);
        tick(nz);
        out
    }

    /// 基底の位置 `p` の行から始めて、φ がよくなる間、入れ替える。`stop` は手間の期限 (このスレッドの [`crate::ticks::total`])。
    /// 1 度の入れ替えで試す行は、傾きの急な順に、その回の傾きの計算に使った手間と同じだけまで。返り値は (重み w、その基底解、入れ替えの数)。1 回も入れ替わらなければ `None`
    pub fn run(&mut self, p: usize, stop: f64) -> Option<(Vec<f64>, Vec<f64>, usize)> {
        let (n, m) = (self.n, self.rows.len());
        let (basis0, nb0, side0, zc0) = (self.basis.clone(), self.nb.clone(), self.side.clone(), self.zc.clone());
        tick(3 * (n + m));
        let mut et: Vec<Eta> = Vec::new();
        let mut work = vec![0.0; n + m];
        let mut d = vec![0.0; n + m];
        let mut w = self.btran_unit(p, &et);
        let kp = self.basis[p];
        let p0 = self.z[kp].floor();
        let fb = self.z[kp] - p0;
        let sg = |s: i8| if s < 0 { -1.0 } else { 1.0 };
        loop {
            let k0 = crate::ticks::total();
            if k0 > stop {
                break;
            }
            // d = 境界からの距離で書いた係数
            let a: Vec<(usize, f64)> = self.row(&w, &mut work).into_iter().filter(|&(k, _)| self.nb[k]).collect();
            if a.iter().any(|&(k, _)| self.side[k] == 0) {
                break;
            }
            let f0 = self.zc[kp] - p0;
            let tb = |s: &Self, k: usize| {
                let t = (s.z[k] - shift(s.side[k], s.lo[k], s.up[k])).abs();
                if t < 1e-9 { 0.0 } else { t }
            };
            let (mut num, mut den) = (-f0 * (1.0 - fb), 1.0);
            let (mut pv, mut qv) = (vec![0.0; m], vec![0.0; m]);
            let mut any = false;
            for &(k, v) in &a {
                let s = sg(self.side[k]);
                d[k] = v * s;
                den += v.abs();
                if d[k] > 0.0 {
                    let t = tb(self, k);
                    num += d[k] * t;
                    any |= t != 0.0;
                    self.add_col(&mut pv, k, s * t);
                }
                self.add_col(&mut qv, k, s * d[k].signum());
            }
            let phi = num / den;
            tick(2 * m + a.len());
            if any {
                self.ftran(&mut pv, &et);
            }
            self.ftran(&mut qv, &et);
            // 基底の行 i を g (±1) 倍して足す向きに、出る変数を境界 sd に置くときの φ の傾き
            let mut cand: Vec<(f64, usize, i8, f64)> = Vec::new();
            for i in 0..m {
                if i == p {
                    continue;
                }
                let k = self.basis[i];
                for sd in [1i8, -1] {
                    let bd = shift(sd, self.lo[k], self.up[k]);
                    if !bd.is_finite() {
                        continue;
                    }
                    let be = self.zc[k] - bd;
                    let tv = (self.z[k] - bd).abs();
                    let tv = if tv < 1e-9 { 0.0 } else { tv };
                    for g in [1.0, -1.0] {
                        let on = if sd as f64 == g { tv } else { 0.0 };
                        let sl = ((g * pv[i] + on - g * be * (1.0 - fb)) * den - num * (1.0 + g * qv[i])) / (den * den);
                        if sl < -1e-9 {
                            cand.push((sl, i, sd, g));
                        }
                    }
                }
            }
            cand.sort_by(|a, b| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1)));
            tick(4 * m);
            let k1 = crate::ticks::total();
            let mut done = false;
            for &(_, i, sd, g) in &cand {
                let now = crate::ticks::total();
                if now > stop || now - k1 > k1 - k0 {
                    break;
                }
                let wi = self.btran_unit(i, &et);
                let ai = self.row(&wi, &mut work);
                let vr = self.basis[i];
                let bd = shift(sd, self.lo[vr], self.up[vr]);
                let be = (self.zc[vr] - bd) * g;
                let tv = if sd as f64 == g { (self.z[vr] - bd).abs() } else { 0.0 };
                let (mut sn, mut sdn) = (tv - be * (1.0 - fb), 1.0);
                // 折れ点 (足す量, 列, 行 i の係数, φ の分子・分母の傾きの増え)
                let mut br: Vec<(f64, usize, f64, f64, f64)> = Vec::new();
                for &(k, v) in &ai {
                    if !self.nb[k] || k == vr || self.side[k] == 0 {
                        continue;
                    }
                    let (e, t) = (v * sg(self.side[k]) * g, tb(self, k));
                    if if d[k] != 0.0 { d[k] > 0.0 } else { e > 0.0 } {
                        sn += e * t;
                        sdn += e;
                    } else {
                        sdn -= e;
                    }
                    let b = -d[k] / e;
                    if b > 1e-12 {
                        br.push((b, k, v, e.abs() * t, 2.0 * e.abs()));
                    }
                }
                br.sort_by(|a, b| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1)));
                tick(ai.len() + br.len());
                let (mut nm, mut dm, mut at) = (num, den, 0.0);
                let mut best = (f64::INFINITY, 0usize);
                for (h, &(b, _, v, dn, dd)) in br.iter().enumerate() {
                    nm += sn * (b - at);
                    dm += sdn * (b - at);
                    (at, sn, sdn) = (b, sn + dn, sdn + dd);
                    let fg = f0 + b * be;
                    if fg > 0.005 && fg < 0.995 && v.abs() > 1e-6 && dm > 0.5 && nm / dm < best.0 {
                        best = (nm / dm, h);
                    }
                }
                if !(best.0 < phi - 1e-4 * phi.abs() - 1e-10) {
                    continue;
                }
                let (b, j, aij, _, _) = br[best.1];
                let mut al = vec![0.0; m];
                self.add_col(&mut al, j, 1.0);
                self.ftran(&mut al, &et);
                if al[i].abs() < 1e-7 || (al[i] - aij).abs() > 1e-5 * (1.0 + al[i].abs()) {
                    continue;
                }
                let th = (self.zc[vr] - bd) / al[i];
                for (r, &v) in al.iter().enumerate() {
                    self.zc[self.basis[r]] -= v * th;
                }
                self.zc[j] += th;
                self.zc[vr] = bd;
                et.push((i, al[i], al.iter().enumerate().filter(|&(r, v)| r != i && *v != 0.0).map(|(r, &v)| (r, v)).collect()));
                self.basis[i] = j;
                self.nb[j] = false;
                self.nb[vr] = self.lo[vr] < self.up[vr];
                self.side[vr] = sd;
                for (x, y) in w.iter_mut().zip(&wi) {
                    *x += g * b * y;
                }
                tick(3 * m);
                done = true;
                break;
            }
            for &(k, _) in &a {
                d[k] = 0.0;
            }
            if !done {
                break;
            }
        }
        let zc = std::mem::replace(&mut self.zc, zc0);
        (self.basis, self.nb, self.side) = (basis0, nb0, side0);
        if et.is_empty() {
            return None;
        }
        // 足し込みで残った丸めの大きさの重みは 0 とみなす (どんな重みでも式は正しい)
        let big = w.iter().fold(0.0f64, |s, v| s.max(v.abs()));
        w.iter_mut().filter(|v| v.abs() < 1e-10 * big).for_each(|v| *v = 0.0);
        Some((w, zc, et.len()))
    }
}
