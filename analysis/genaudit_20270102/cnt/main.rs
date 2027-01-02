//! 今の条件と緩めた条件の当たりを、前処理後の MPS (ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3) の上で数える。
//! rustc -O main.rs -o cnt; cnt <mps> [<変更の書き出し先>]  → 1 行の JSON。変更 (境界・行) は LP で確かめるために書き出す。
use std::collections::{HashMap, HashSet};
use std::io::Write;
const INF: f64 = f64::INFINITY;
#[derive(Default, Clone)]
struct P { n: usize, m: usize, rows: Vec<Vec<(usize, f64)>>, cols: Vec<Vec<(usize, f64)>>, rl: Vec<f64>, ru: Vec<f64>, lo: Vec<f64>, up: Vec<f64>, c: Vec<f64>, int: Vec<bool> }
impl P {
    fn bin(&self, j: usize) -> bool { self.int[j] && self.lo[j] == 0.0 && self.up[j] == 1.0 }
    fn free(&self, j: usize) -> bool { self.lo[j] < self.up[j] }
}
fn read(f: &str) -> P {
    let s = std::fs::read_to_string(f).unwrap();
    let mut p = P::default();
    let (mut sec, mut int) = ("", false);
    let (mut rn, mut cn): (HashMap<&str, usize>, HashMap<&str, usize>) = Default::default();
    let mut ty: Vec<u8> = vec![];
    let mut obj = "";
    for l in s.lines() {
        if l.starts_with('*') || l.is_empty() { continue }
        if !l.starts_with(' ') { sec = l.split_whitespace().next().unwrap_or(""); continue }
        let t: Vec<&str> = l.split_whitespace().collect();
        match sec {
            "ROWS" => if t[0] == "N" { if obj.is_empty() { obj = t[1] } } else {
                rn.insert(t[1], p.m); p.m += 1; ty.push(t[0].as_bytes()[0]); p.rows.push(vec![]);
                p.rl.push(if t[0] == "L" { -INF } else { 0.0 }); p.ru.push(if t[0] == "G" { INF } else { 0.0 });
            },
            "COLUMNS" => {
                if t.len() >= 3 && t[1] == "'MARKER'" { int = t[2] == "'INTORG'"; continue }
                let j = *cn.entry(t[0]).or_insert_with(|| { p.n += 1; p.cols.push(vec![]); p.lo.push(0.0); p.up.push(if int { 1.0 } else { INF }); p.c.push(0.0); p.int.push(int); p.n - 1 });
                for q in t[1..].chunks(2) { let v: f64 = q[1].parse().unwrap(); if q[0] == obj { p.c[j] = v } else if v != 0.0 { let i = rn[q[0]]; p.rows[i].push((j, v)); p.cols[j].push((i, v)) } }
            }
            "RHS" => for q in t[1..].chunks(2) { if q[0] != obj { let (i, v) = (rn[q[0]], q[1].parse::<f64>().unwrap()); if ty[i] != b'L' { p.rl[i] = v } if ty[i] != b'G' { p.ru[i] = v } } },
            "RANGES" => for q in t[1..].chunks(2) { let (i, v) = (rn[q[0]], q[1].parse::<f64>().unwrap()); match ty[i] { b'L' => p.rl[i] = p.ru[i] - v.abs(), b'G' => p.ru[i] = p.rl[i] + v.abs(), _ => if v > 0.0 { p.ru[i] += v } else { p.rl[i] += v } } },
            "BOUNDS" => { let j = cn[t[2]]; let v = t.get(3).and_then(|x| x.parse::<f64>().ok()).unwrap_or(0.0); let v = if v.abs() >= 1e20 { v.signum() * INF } else { v };
                match t[0] { "UP" => p.up[j] = v, "LO" => p.lo[j] = v, "FX" => { p.lo[j] = v; p.up[j] = v } "FR" => { p.lo[j] = -INF; p.up[j] = INF } "MI" => p.lo[j] = -INF, "PL" => p.up[j] = INF, "BV" => { p.lo[j] = 0.0; p.up[j] = 1.0; p.int[j] = true } "LI" => { p.lo[j] = v; p.int[j] = true } "UI" => { p.up[j] = v; p.int[j] = true } _ => {} } }
            _ => {}
        }
    }
    p
}
/// 行の活動の (最小の有限の和, 無限の数, 最大の有限の和, 無限の数)
fn acts(p: &P, lo: &[f64], up: &[f64]) -> Vec<(f64, u32, f64, u32)> {
    p.rows.iter().map(|r| { let mut s = (0.0, 0, 0.0, 0); for &(j, a) in r { let (x, y) = if a > 0.0 { (a * lo[j], a * up[j]) } else { (a * up[j], a * lo[j]) };
        if x.is_finite() { s.0 += x } else { s.1 += 1 } if y.is_finite() { s.2 += y } else { s.3 += 1 } } s }).collect()
}
fn eps(v: f64) -> f64 { 1e-9 * (1.0 + v.abs()) }

/// VUBAGG: 今の条件 (右辺 0・0-1 だけ・錠 1 本) の組の数
fn vubagg_cur(p: &P) -> usize {
    let mut k = vec![0; p.n]; for (i, r) in p.rows.iter().enumerate() { for &(j, a) in r { if (a > 0.0 && p.ru[i].is_finite()) || (a < 0.0 && p.rl[i].is_finite()) { k[j] += 1 } } }
    let mut c = 0;
    for (i, r) in p.rows.iter().enumerate() {
        let s = if p.ru[i] == 0.0 && p.rl[i] == -INF { 1.0 } else if p.rl[i] == 0.0 && p.ru[i] == INF { -1.0 } else { continue };
        let neg: Vec<_> = r.iter().filter(|e| s * e.1 < 0.0).collect(); if r.len() < 2 || neg.len() != 1 || !p.bin(neg[0].0) { continue }
        if !r.iter().all(|e| s * e.1 < 0.0 || p.bin(e.0)) { continue }
        let t: f64 = r.iter().filter(|e| s * e.1 > 0.0).map(|e| s * e.1).sum(); if t > -s * neg[0].1 + 1e-9 { continue }
        c += r.iter().filter(|e| s * e.1 > 0.0 && p.c[e.0] <= 0.0 && k[e.0] == 1).count();
    } c
}
/// 緩めた形: x_j を目的の悪くならない向きに動かす錠の行の全部について、y = 0・y = 1 のそれぞれで「いつも動かせる端」と「動かせる限り」が同じ → x_j = v0 + (v1 − v0) y。
/// 返すのは (y で決まる列の数, うち 0-1 でない列, y によらず決まる列, 錠が 2 本以上の列)
fn dualagg(p: &P, out: &mut dyn Write) -> [usize; 5] {
    let act = acts(p, &p.lo, &p.up); let mut r = [0usize; 5]; let mut used = vec![false; p.n]; let mut isy = vec![false; p.n];
    for j in 0..p.n {
        if !p.free(j) || p.cols[j].is_empty() || used[j] || isy[j] { continue }
        'dir: for d in [1.0, -1.0] {
            if d * p.c[j] > 0.0 { continue }
            let end = if d > 0.0 { p.up[j] } else { p.lo[j] };
            let mut locks = vec![]; for &(i, a) in &p.cols[j] { let s = a * d; if s > 0.0 && p.ru[i].is_finite() { locks.push((i, a, 1.0)) } if s < 0.0 && p.rl[i].is_finite() { locks.push((i, a, -1.0)) } }
            if locks.is_empty() || locks.iter().any(|l| p.rl[l.0] == p.ru[l.0]) { continue }
            // 候補の y: 一番短い錠の行の 0-1 列
            let (i0, ..) = *locks.iter().min_by_key(|l| p.rows[l.0].len()).unwrap();
            let t = |v: f64| v * d; // 向きをそろえた値 (大きいほど良い)
            // 行 (i, a, s) で、y = v のとき: (いつも動かせる端, 動かせる限り)
            let lim = |i: usize, a: f64, s: f64, y: Option<(usize, f64)>| -> (f64, f64) {
                let (b, mn, mni, mx, mxi) = if s > 0.0 { let q = act[i]; (p.ru[i], q.0, q.1, q.2, q.3) } else { let q = act[i]; (-p.rl[i], -q.2, q.3, -q.0, q.1) };
                let (mut mn, mut mx, mut mni, mut mxi) = (mn, mx, mni, mxi);
                let mut del = |k: usize, c: f64| { let (x, z) = if c > 0.0 { (c * p.lo[k], c * p.up[k]) } else { (c * p.up[k], c * p.lo[k]) }; if x.is_finite() { mn -= x } else { mni -= 1 } if z.is_finite() { mx -= z } else { mxi -= 1 } };
                del(j, s * a); let mut add = 0.0;
                if let Some((y, v)) = y { if let Some(e) = p.rows[i].iter().find(|e| e.0 == y) { del(y, s * e.1); add = s * e.1 * v } }
                let w = (a * s).abs();
                (if mxi > 0 { -INF } else { (b - mx - add) / w }, if mni > 0 { INF } else { (b - mn - add) / w })
            };
            // w·(d x_j) ≤ … なので、向きをそろえた x の端は上の値そのもの
            let val = |y: Option<(usize, f64)>| -> Option<f64> {
                let (mut g, mut h) = (t(end), t(end)); for &(i, a, s) in &locks { let (x, z) = lim(i, a, s, y); g = g.min(x); h = h.min(z) }
                if p.int[j] { g = (g + 1e-9).floor(); h = (h + 1e-9).floor() }
                if !g.is_finite() || !h.is_finite() || (h - g).abs() > eps(g) { None } else { Some(g * d) }
            };
            let other = if d > 0.0 { p.lo[j] } else { p.up[j] };
            if let Some(v) = val(None) { if d * (v - other) >= -1e-9 { r[2] += 1; used[j] = true; writeln!(out, "B {j} {v:e} {v:e}").ok(); break 'dir } }
            for &(y, _) in &p.rows[i0] {
                if y == j || !p.bin(y) || used[y] { continue }
                if let (Some(a), Some(b)) = (val(Some((y, 0.0))), val(Some((y, 1.0)))) {
                    // 反対の端より悪ければ y が決まる (ここでは数えない)
                    if d * (a - other) < -1e-9 || d * (b - other) < -1e-9 { continue }
                    used[j] = true; isy[y] = true; r[0] += 1; if !p.bin(j) { r[1] += 1 } if locks.len() > 1 { r[3] += 1 } if p.c[j] != 0.0 { r[4] += 1 }
                    writeln!(out, "R {a:e} {a:e} {j} 1 {y} {:e}", a - b).ok(); break 'dir
                }
            }
        }
    } r
}
/// IBAGG: 今の条件の組の数と、緩めた形 (行の中の 1 本の 0-1 列の文字 × 0-1 でない列、ほかの列は最小の活動) の組。LP で使うため L 行に書く
fn ibagg(p: &P, out: &mut dyn Write) -> [usize; 3] {
    let act = acts(p, &p.lo, &p.up); let mut r = [0usize; 3];
    // 列の一番きつい上下 (行から)
    let (mut lo, mut up) = (p.lo.clone(), p.up.clone());
    for (i, row) in p.rows.iter().enumerate() { let q = act[i]; for sg in [1.0, -1.0] { let (b, mn, ni) = if sg > 0.0 { (p.ru[i], q.0, q.1) } else { (-p.rl[i], -q.2, q.3) }; if !b.is_finite() || ni > 1 { continue }
        for &(j, a) in row { let a = sg * a; let own = if a > 0.0 { a * p.lo[j] } else { a * p.up[j] }; if ni > u32::from(!own.is_finite()) { continue } let v = (b - if own.is_finite() { mn - own } else { mn }) / a; if a > 0.0 { if v < up[j] { up[j] = v } } else if v > lo[j] { lo[j] = v } } } }
    for (i, row) in p.rows.iter().enumerate() {
        if row.len() < 2 { continue } let q = act[i];
        let nb = row.iter().filter(|e| p.bin(e.0)).count(); let pure = nb == 1 && row.iter().all(|e| p.bin(e.0) || !p.int[e.0]);
        for sg in [1.0, -1.0] {
            let (b, mn, ni) = if sg > 0.0 { (p.ru[i], q.0, q.1) } else { (-p.rl[i], -q.2, q.3) }; if !b.is_finite() || ni > 1 { continue }
            if nb == 0 || nb == row.len() || nb * (row.len() - nb) > 100 * row.len() { continue }
            let cur = pure && row.iter().all(|&(j, a)| if p.bin(j) { sg * a < 0.0 } else { sg * a > 0.0 && p.lo[j].is_finite() });
            for &(k, a) in row { if p.bin(k) || !p.free(k) { continue } let a = sg * a; let own = if a > 0.0 { a * p.lo[k] } else { a * p.up[k] }; if ni > u32::from(!own.is_finite()) { continue }
                let rest = if own.is_finite() { mn - own } else { mn };
                for &(y, ay) in row { if !p.bin(y) { continue } let ay = sg * ay; let base = rest - ay.min(0.0);
                    // y = 0・1 での a x_k ≤ b − base − ay y
                    let (v0, v1) = ((b - base) / a, (b - base - ay) / a);
                    let (w0, w1) = if a > 0.0 { (v0.min(up[k]), v1.min(up[k])) } else { (v0.max(lo[k]), v1.max(lo[k])) };
                    if !w0.is_finite() || !w1.is_finite() || (w0 - w1).abs() <= eps(w0) { continue }
                    let tight = (w0 - v0).abs() > eps(v0) || (w1 - v1).abs() > eps(v1) || row.len() > 2; if !tight { continue }
                    if cur { r[0] += 1 } else { r[1] += 1; if p.int[k] { r[2] += 1 } }
                    if r[0] + r[1] <= 3_000_000 { // x_k − (w1 − w0) y ≤ (≥) w0
                        if a > 0.0 { writeln!(out, "{} -inf {w0:e} {k} 1 {y} {:e}", if cur { "L" } else { "M" }, w0 - w1).ok(); } else { writeln!(out, "{} {w0:e} inf {k} 1 {y} {:e}", if cur { "L" } else { "M" }, w0 - w1).ok(); } }
                } }
        }
    } r
}
/// 伝播 (行の活動量)。矛盾なら偽
struct D<'a> { p: &'a P, lo: Vec<f64>, up: Vec<f64>, trail: Vec<(usize, f64, f64)>, work: u64 }
impl<'a> D<'a> {
    fn new(p: &'a P) -> Self { D { p, lo: p.lo.clone(), up: p.up.clone(), trail: vec![], work: 0 } }
    fn set(&mut self, j: usize, l: f64, u: f64) { self.trail.push((j, self.lo[j], self.up[j])); self.lo[j] = l; self.up[j] = u }
    fn undo(&mut self, k: usize) { while self.trail.len() > k { let (j, l, u) = self.trail.pop().unwrap(); self.lo[j] = l; self.up[j] = u } }
    fn prop(&mut self, seed: &[usize], lim: u64) -> bool {
        let mut q: std::collections::VecDeque<usize> = Default::default(); let mut inq: HashSet<usize> = Default::default();
        for &j in seed { for &(i, _) in &self.p.cols[j] { if inq.insert(i) { q.push_back(i) } } }
        let w0 = self.work;
        while let Some(i) = q.pop_front() { inq.remove(&i); if self.work - w0 > lim { return true }
            let r = &self.p.rows[i]; self.work += r.len() as u64;
            for sg in [1.0, -1.0] { let b = if sg > 0.0 { self.p.ru[i] } else { -self.p.rl[i] }; if !b.is_finite() { continue }
                let (mut mn, mut ni) = (0.0, 0); for &(j, a) in r { let a = sg * a; let v = if a > 0.0 { a * self.lo[j] } else { a * self.up[j] }; if v.is_finite() { mn += v } else { ni += 1 } }
                if ni == 0 && mn > b + 1e-6 * (1.0 + b.abs()) { return false } if ni > 1 { continue }
                for &(j, a) in r { let a = sg * a; let own = if a > 0.0 { a * self.lo[j] } else { a * self.up[j] }; if ni == 1 && own.is_finite() { continue }
                    let rest = if own.is_finite() { mn - own } else { mn }; let mut v = (b - rest) / a; let (l, u) = (self.lo[j], self.up[j]);
                    if self.p.int[j] { v = if a > 0.0 { (v + 1e-6).floor() } else { (v - 1e-6).ceil() } } else { v += if a > 0.0 { eps(v) } else { -eps(v) } }
                    let gain = if a > 0.0 { u - v } else { v - l }; let w = (u - l).min(1e6);
                    if gain > if self.p.int[j] { 0.5 } else { 1e-3 * w.max(1e-3) } { let (nl, nu) = if a > 0.0 { (l, v) } else { (v, u) }; if nl > nu + 1e-6 * (1.0 + nl.abs()) { return false }
                        let (nl, nu) = if nl > nu { (nu, nu) } else { (nl, nu) }; self.set(j, nl, nu); for &(k, _) in &self.p.cols[j] { if inq.insert(k) { q.push_back(k) } } } } }
        } true
    }
}
/// INTPROBE を連続列へ: 費用のある 0-1 でない列を目的に良い側の端の近くに置いて伝播、矛盾する限り幅を倍に。(整数の締め, 連続の締め, 締めの費用の合計)
fn costprobe(p: &P, out: &mut dyn Write) -> (usize, usize, f64) {
    let mut d = D::new(p); let (mut ni, mut nc, mut g) = (0, 0, 0.0); let nnz: u64 = p.rows.iter().map(|r| r.len() as u64).sum(); let cap = 200 * nnz + 1_000_000;
    let mut cand: Vec<usize> = (0..p.n).filter(|&j| p.c[j] != 0.0 && !p.bin(j) && p.free(j)).collect(); cand.sort_by(|&a, &b| (p.c[b].abs()).total_cmp(&p.c[a].abs()));
    for j in cand { if d.work > cap { break } let low = p.c[j] > 0.0; let (l, u) = (d.lo[j], d.up[j]); let e = if low { l } else { u }; if !e.is_finite() || l >= u { continue }
        let bad = |d: &mut D, t: f64| { let k = d.trail.len(); if low { d.set(j, l, (l + t).min(u)) } else { d.set(j, (u - t).max(l), u) } let ok = d.prop(&[j], 20 * nnz + 1000); d.undo(k); !ok };
        let unit = if p.int[j] { 1.0 } else { ((u - l).min(1e6) * 1e-4).max(1e-4) };
        let t0 = if p.int[j] { 0.0 } else { unit }; if !bad(&mut d, t0) { continue }
        let (mut a, mut w) = (t0, unit); let mut b = INF; while a + w < u - l { if bad(&mut d, a + w) { a += w; w *= 2.0 } else { b = a + w; break } if d.work > cap { break } }
        if b.is_finite() { while b - a > if p.int[j] { 1.0 } else { 1e-3 * a.max(unit) } { let m = if p.int[j] { ((a + b) / 2.0).floor() } else { (a + b) / 2.0 }; if bad(&mut d, m) { a = m } else { b = m } if d.work > cap { break } } }
        let st = if p.int[j] { a + 1.0 } else { a }; if st <= 0.0 || st > u - l { continue } if p.int[j] { ni += 1 } else { nc += 1 } g += p.c[j].abs() * st;
        if low { d.set(j, l + st, u) } else { d.set(j, l, u - st) } writeln!(out, "C {j} {:e} {:e}", d.lo[j], d.up[j]).ok(); if !d.prop(&[j], 20 * nnz + 1000) { break }
    } (ni, nc, g)
}
/// 行の列挙: 今の条件 (自由な列がみな 0-1 で 2〜8 本) / (あ) 小さい整数を含む (組の数 256 以下) / (い) ほかに連続・広い列もある行の 0-1 の部分。(行の数, 固定・締めの数) ×3
fn enumrows(p: &P) -> [usize; 6] {
    let mut r = [0usize; 6]; let mut d = D::new(p); let nnz: u64 = p.rows.iter().map(|r| r.len() as u64).sum(); let mut spent = [0u64; 3];
    for i in 0..p.m { let f: Vec<usize> = p.rows[i].iter().map(|e| e.0).filter(|&j| p.free(j)).collect(); if f.len() < 2 { continue }
        let sm: Vec<usize> = f.iter().copied().filter(|&j| p.int[j] && p.up[j] - p.lo[j] <= 255.0).collect(); let b: Vec<usize> = f.iter().copied().filter(|&j| p.bin(j)).collect();
        let (k, v) = if b.len() == f.len() { (0, b) } else if sm.len() == f.len() { (1, sm) } else { (2, b) }; if v.is_empty() { continue }
        let prod: f64 = v.iter().map(|&j| p.up[j] - p.lo[j] + 1.0).product(); if prod > 256.0 { continue } if spent[k] > 100 * nnz + 300_000 { continue }
        r[2 * k] += 1; let w0 = d.work; let t0 = d.trail.len(); let (lo0, up0) = (d.lo.clone(), d.up.clone()); if (lo0.len() as u64) > 50_000 { continue }
        let mut hull: Option<HashMap<usize, (f64, f64)>> = None; let mut any = false; let mut x: Vec<f64> = v.iter().map(|&j| lo0[j]).collect(); 
        loop { let k0 = d.trail.len(); let mut ok = true; for (t, &j) in v.iter().enumerate() { if x[t] < d.lo[j] - 1e-9 || x[t] > d.up[j] + 1e-9 { ok = false; break } d.set(j, x[t], x[t]); if !d.prop(&[j], 2000) { ok = false; break } }
            if ok { any = true; let ch: HashSet<usize> = d.trail[k0..].iter().map(|e| e.0).collect(); let now: HashMap<usize, (f64, f64)> = ch.iter().map(|&j| (j, (d.lo[j], d.up[j]))).collect();
                hull = Some(match hull { None => now, Some(h) => h.into_iter().filter_map(|(j, (l, u))| now.get(&j).map(|&(a, b)| (j, (l.min(a), u.max(b))))).collect() }); }
            d.undo(k0); let mut t = 0; while t < v.len() { x[t] += 1.0; if x[t] <= up0[v[t]] { break } x[t] = lo0[v[t]]; t += 1 } if t == v.len() { break } if d.work - w0 > 20 * nnz + 100_000 { hull = None; break } }
        d.undo(t0); spent[k] += d.work - w0; if !any { continue }
        if let Some(h) = hull { for (j, (l, u)) in h { if p.int[j] && (l > lo0[j] + 0.5 || u < up0[j] - 0.5) { r[2 * k + 1] += 1; d.set(j, l.max(d.lo[j]), u.min(d.up[j])) } } }
    } r
}
/// 連続 (key = 0) か 0-1 でない列 (key = 1) の部分が同じ行の組で、範囲の交わらない文字の対。(組, 対, 表 (1 本の行) にない対)
fn pairrow(p: &P, all: bool) -> [usize; 3] {
    let c = |j: usize| p.free(j) && if all { !p.bin(j) } else { !p.int[j] }; let mut g: HashMap<Vec<(usize, u64)>, Vec<(usize, f64)>> = HashMap::new();
    for (i, r) in p.rows.iter().enumerate() { let Some(f) = r.iter().find(|e| c(e.0)) else { continue }; if !r.iter().any(|e| p.free(e.0) && !c(e.0)) { continue }
        let mut k: Vec<(usize, u64)> = r.iter().filter(|e| c(e.0)).map(|e| (e.0, ((e.1 / f.1) as f32).to_bits() as u64)).collect(); k.sort_unstable(); g.entry(k).or_default().push((i, 1.0 / f.1)) }
    // 文字 → 1 本の行でのクリークの番号
    let mut of: HashMap<u32, HashSet<u32>> = HashMap::new(); let mut nq = 0; let act = acts(p, &p.lo, &p.up);
    if g.values().any(|v| v.len() > 1) { for (i, r) in p.rows.iter().enumerate() { for sg in [1.0, -1.0] { let q = act[i]; let (b, mn, ni) = if sg > 0.0 { (p.ru[i], q.0, q.1) } else { (-p.rl[i], -q.2, q.3) }; if !b.is_finite() || ni > 0 { continue } let s = b - mn;
        let v: Vec<u32> = r.iter().filter(|e| p.bin(e.0) && e.1.abs() > s / 2.0 + 1e-9).map(|e| 2 * e.0 as u32 + u32::from(sg * e.1 < 0.0)).collect(); if v.len() > 1 { for l in v { of.entry(l).or_default().insert(nq); } nq += 1 } } } }
    let mut out = [0usize; 3];
    for v in g.values().filter(|v| v.len() > 1) { let mut iv: HashMap<u32, (f64, f64)> = HashMap::new(); let (mut la, mut ua) = (-INF, INF);
        for &(i, s) in v { let (mut mn, mut mx) = (0.0, 0.0); for &(j, a) in &p.rows[i] { if !c(j) { let (x, y) = (a * s * p.lo[j], a * s * p.up[j]); mn += x.min(y); mx += x.max(y) } } if !mn.is_finite() || !mx.is_finite() { continue }
            let (mut l, mut u) = (p.rl[i] * s, p.ru[i] * s); if s < 0.0 { std::mem::swap(&mut l, &mut u) } la = la.max(l - mx); ua = ua.min(u - mn);
            for &(j, a) in &p.rows[i] { if !p.bin(j) { continue } let a = a * s; for z in [1.0, 0.0] { let (n0, x0) = (mn - a.min(0.0) + a * z, mx - a.max(0.0) + a * z); let e = iv.entry(2 * j as u32 + u32::from(z == 0.0)).or_insert((-INF, INF)); e.0 = e.0.max(l - x0); e.1 = e.1.min(u - n0) } } }
        let mut w: Vec<(u32, f64, f64)> = iv.into_iter().map(|(k, (a, b))| (k, a.max(la), b.min(ua))).collect(); w.sort_by(|a, b| b.1.total_cmp(&a.1)); let mut o = w.clone(); o.sort_by(|a, b| a.2.total_cmp(&b.2)); let mut hit = false;
        'a: for x in &w { for y in &o { if x.1 <= y.2 + 1e-5 * (1.0 + x.1.abs()) { break } if x.0 / 2 == y.0 / 2 { continue } hit = true; out[1] += 1; if !matches!((of.get(&x.0), of.get(&y.0)), (Some(a), Some(b)) if a.iter().any(|q| b.contains(q))) { out[2] += 1 } if out[1] > 2_000_000 { break 'a } } }
        if hit { out[0] += 1 } } out
}
/// 平行な行: 列シングルトンを除くと平行になる行の組 (今の条件は全体が平行)。(消せる見込みの行)
fn par_single(p: &P) -> [usize; 2] {
    let mut r = [0; 2]; for (t, skip) in [(0, false), (1, true)] { let mut g: HashMap<Vec<(usize, u64)>, usize> = HashMap::new();
        for row in &p.rows { let mut v: Vec<(usize, f64)> = row.iter().filter(|e| p.free(e.0) && !(skip && p.cols[e.0].len() == 1)).copied().collect(); if v.len() < 2 { continue } v.sort_by_key(|e| e.0); let a = v[0].1; *g.entry(v.iter().map(|e| (e.0, ((e.1 / a) as f32).to_bits() as u64)).collect()).or_default() += 1 }
        r[t] = g.values().map(|c| c - 1).sum() } r
}
/// 等式の行で、自由な連続列の数ごと: [整数だけ, 連続 1 本, 連続 2 本以上], 整数だけの行のうち係数がそろわない物
fn eqrows(p: &P) -> [usize; 4] { let mut r = [0; 4]; for (i, row) in p.rows.iter().enumerate() { if p.rl[i] != p.ru[i] { continue } let k = row.iter().filter(|e| p.free(e.0) && !p.int[e.0]).count(); r[k.min(2)] += 1; if k == 0 { let a = row[0].1.abs(); if row.iter().any(|e| e.1.abs() != a) { r[3] += 1 } } } r }
/// 順番の式の候補: 0-1 でない 2 列 (逆符号) + 0-1 の行。[係数の絶対値が同じ, 違う, 0〜1 の連続列も文字とみなすと増える行]
fn mtz(p: &P) -> [usize; 3] { let mut r = [0; 3]; for row in &p.rows { let nb: Vec<f64> = row.iter().filter(|e| p.free(e.0) && !p.bin(e.0)).map(|e| e.1).collect(); let k = row.iter().filter(|e| p.bin(e.0)).count();
    if nb.len() == 2 && k > 0 && nb[0] * nb[1] < 0.0 { if nb[0].abs() == nb[1].abs() { r[0] += 1 } else { r[1] += 1 } } else { let nc: Vec<f64> = row.iter().filter(|e| p.free(e.0) && !(p.lo[e.0] == 0.0 && p.up[e.0] == 1.0)).map(|e| e.1).collect(); if nc.len() == 2 && nc[0] * nc[1] < 0.0 && nc[0].abs() == nc[1].abs() && row.len() > 2 { r[2] += 1 } } } r }
/// 目的: [費用のある列, うち 0-1 でない, 費用のある連続]
fn objs(p: &P) -> [usize; 3] { let c: Vec<usize> = (0..p.n).filter(|&j| p.c[j] != 0.0 && p.free(j)).collect(); [c.len(), c.iter().filter(|&&j| !p.bin(j)).count(), c.iter().filter(|&&j| !p.int[j]).count()] }
fn main() {
    let a: Vec<String> = std::env::args().collect(); let p = read(&a[1]); let t = std::time::Instant::now();
    let mut o: Box<dyn Write> = match a.get(2) { Some(f) => Box::new(std::io::BufWriter::new(std::fs::File::create(f).unwrap())), None => Box::new(std::io::sink()) };
    let nnz: usize = p.rows.iter().map(|r| r.len()).sum(); let ni = (0..p.n).filter(|&j| p.int[j] && p.free(j)).count(); let gi = (0..p.n).filter(|&j| p.int[j] && p.free(j) && !p.bin(j)).count();
    let mut s = vec![]; macro_rules! go { ($n:expr, $e:expr) => {{ let t1 = std::time::Instant::now(); let v = $e; s.push(format!("\"{}\": {:?}, \"{}_s\": {:.2}", $n, v, $n, t1.elapsed().as_secs_f64())) }} }
    go!("vubagg", vubagg_cur(&p)); go!("dualagg", dualagg(&p, &mut o)); go!("ibagg", ibagg(&p, &mut o)); go!("cost", { let c = costprobe(&p, &mut o); [c.0 as f64, c.1 as f64, c.2] }); go!("enum", enumrows(&p));
    go!("pair", pairrow(&p, false)); go!("pairall", pairrow(&p, true)); go!("par", par_single(&p)); go!("eq", eqrows(&p)); go!("mtz", mtz(&p)); go!("obj", objs(&p));
    let name = std::path::Path::new(&a[1]).file_stem().unwrap().to_string_lossy().to_string();
    println!("{{\"p\": \"{name}\", \"m\": {}, \"n\": {}, \"nnz\": {nnz}, \"nint\": {ni}, \"ngen\": {gi}, {}, \"sec\": {:.2}}}", p.m, p.n, s.join(", "), t.elapsed().as_secs_f64());
}
