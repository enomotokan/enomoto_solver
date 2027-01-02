//! 試作 `ENOMOTO_MIP_DUALAGG=1` (既定は切、analysis/genaudit_20270102): 双対の集約の一般形。VUBAGG ([`super::vub_dual_agg_pairs`]) の
//! 「右辺 0・全部 0-1・錠が 1 本」を問わない形。
//!
//! 列 j の費用が、ある向き (上か下) に動かしても悪くならず、その向きの錠の行 (動かすと苦しくなる側の行) のどれについても、0-1 列 y の値 v を
//! 決めれば「ほかの列がどうであっても j を動かせる端 g_v」と「ほかの列がいちばん緩いときに動かせる端 h_v」が、行と列の境界を合わせて
//! 一致する (g_v = h_v) とき、`x_j = g_0 + (g_1 − g_0) y` の最適解がある。
//!
//! - 証明: どの実行可能解でも x_j は h_v を越えられない。x_j を g_v まで動かすと、錠の行はほかの列がどうであっても成り立ち (g の定義)、錠でない行は
//!   緩むだけで、目的は悪くならない。g_v = h_v なので、動かす向きは必ずその向き。動かした後もほかの列は同じなので、列ごとに独立に行える
//!   (g・h はほかの列の境界だけで決めるので、先に動かした列の値によらない)。y に使う列は動かさず、動かす列は y に使わない。∎
//! - y を決めなくても g = h なら、x_j はその値に固定。
//! - 式は等式の行として足し、前処理のかけ直しが代入で消す (後処理もそちら)。
//! - 小さな例: 費用 −1 の整数 x ∈ [0, 5]、上向きの錠が `x − 5 y ≤ 0` だけ → x = 5 y。
//! - 考え方は SCIP の presol_dualagg.c・HiGHS の前処理の双対の集約と同じで、コードは写していない。
use super::problem::MipProblem;

pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_DUALAGG").is_some_and(|v| v != "0")
}

thread_local! {
    /// 式を足した後のかけ直しの中か (前処理が式を消せずに残しても、かけ直しを繰り返さない)
    static NESTED: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// `f` (式を足した後の前処理のかけ直し) の間は [`run`] で何もしない
pub(crate) fn nested<R>(f: impl FnOnce() -> R) -> R {
    let old = NESTED.with(|c| c.replace(true));
    let r = f();
    NESTED.with(|c| c.set(old));
    r
}

/// 見つけた式: `x_j = v0 + (v1 − v0) y` (y がなければ `x_j = v0`)
#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) struct Agg {
    pub j: usize,
    pub y: Option<usize>,
    pub v0: f64,
    pub v1: f64,
}

/// 行の活動量: (有限な最小の和, 無限の数, 有限な最大の和, 無限の数)
type Act = (f64, usize, f64, usize);

fn activities(p: &MipProblem) -> Vec<Act> {
    p.rows
        .iter()
        .map(|r| {
            let mut t: Act = (0.0, 0, 0.0, 0);
            for &(j, a) in r {
                let (x, z) = ends(p, j, a);
                if x.is_finite() { t.0 += x } else { t.1 += 1 }
                if z.is_finite() { t.2 += z } else { t.3 += 1 }
            }
            t
        })
        .collect()
}

/// `a x_j` の最小と最大
fn ends(p: &MipProblem, j: usize, a: f64) -> (f64, f64) {
    let (x, z) = (a * p.col_lo[j], a * p.col_up[j]);
    if a > 0.0 { (x, z) } else { (z, x) }
}

/// 全部の列を 1 巡見る
pub(crate) fn find(p: &MipProblem) -> Vec<Agg> {
    let bin = |j: usize| p.is_int[j] && p.col_lo[j] == 0.0 && p.col_up[j] == 1.0;
    let act = activities(p);
    let (mut out, mut moved, mut isy) = (Vec::new(), vec![false; p.n], vec![false; p.n]);
    let mut locks: Vec<(usize, f64, f64)> = Vec::new();
    for j in 0..p.n {
        if p.col_lo[j] >= p.col_up[j] || p.cols[j].is_empty() || isy[j] {
            continue;
        }
        'dir: for d in [1.0f64, -1.0] {
            if d * p.cost[j] > 0.0 {
                continue;
            }
            locks.clear();
            let mut eq = false;
            for &(i, a) in &p.cols[j] {
                if a * d > 0.0 && p.row_up[i].is_finite() {
                    locks.push((i, a, 1.0));
                    eq |= p.row_lo[i].is_finite();
                } else if a * d < 0.0 && p.row_lo[i].is_finite() {
                    locks.push((i, a, -1.0));
                    eq |= p.row_up[i].is_finite();
                }
            }
            // 両側のある行は逆の向きの錠でもある。錠がない列は双対の固定の仕事
            if locks.is_empty() || (eq && locks.iter().any(|&(i, ..)| p.row_lo[i] == p.row_up[i])) {
                continue;
            }
            let end = if d > 0.0 { p.col_up[j] } else { p.col_lo[j] } * d;
            let other = if d > 0.0 { p.col_lo[j] } else { p.col_up[j] } * d;
            // 1 本の行からの (g, h): 向きをそろえた値 d·x_j の端
            let lim = |i: usize, a: f64, s: f64, y: Option<(f64, usize, f64)>| -> (f64, f64) {
                let q = act[i];
                let (b, mut mn, mut ni, mut mx, mut xi) = if s > 0.0 { (p.row_up[i], q.0, q.1, q.2, q.3) } else { (-p.row_lo[i], -q.2, q.3, -q.0, q.1) };
                let mut del = |k: usize, c: f64| {
                    let (x, z) = ends(p, k, c);
                    if x.is_finite() { mn -= x } else { ni -= 1 }
                    if z.is_finite() { mx -= z } else { xi -= 1 }
                };
                del(j, s * a);
                let mut add = 0.0;
                if let Some((c, k, v)) = y {
                    del(k, s * c);
                    add = s * c * v;
                }
                (if xi > 0 { f64::NEG_INFINITY } else { (b - mx - add) / a.abs() }, if ni > 0 { f64::INFINITY } else { (b - mn - add) / a.abs() })
            };
            // y を v にしたときの値 (決まらなければ None)
            let val = |y: Option<(usize, f64)>| -> Option<f64> {
                let (mut g, mut h) = (end, end);
                for &(i, a, s) in &locks {
                    let c = y.and_then(|(k, v)| p.rows[i].iter().find(|e| e.0 == k).map(|e| (e.1, k, v)));
                    let (x, z) = lim(i, a, s, c);
                    g = g.min(x);
                    h = h.min(z);
                    // もう一致しようがない
                    if g == f64::NEG_INFINITY {
                        return None;
                    }
                }
                if p.is_int[j] {
                    (g, h) = ((g + 1e-9).floor(), (h + 1e-9).floor());
                }
                (g.is_finite() && h.is_finite() && (h - g).abs() <= 1e-9 * (1.0 + g.abs()) && g >= other).then_some(g * d)
            };
            if let Some(v) = val(None) {
                moved[j] = true;
                out.push(Agg { j, y: None, v0: v, v1: v });
                break 'dir;
            }
            let i0 = locks.iter().map(|l| l.0).min_by_key(|&i| (p.rows[i].len(), i)).unwrap();
            // y の外の列の幅が残ると g ≠ h なので、y の候補は「y を除いた残りの幅」が 0 に近い列、つまり行の中でいちばん幅の大きい 0-1 列だけ。
            // 境界に当たる形 (残りの幅があっても行が効かない) もあるので、幅の大きい順に見て、1 本目が合わなければ次も見る
            let mut ys: Vec<(f64, usize)> = p.rows[i0].iter().filter(|e| e.0 != j && bin(e.0) && !moved[e.0]).map(|e| (-e.1.abs(), e.0)).collect();
            ys.sort_by(|a, b| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1)));
            for &(_, y) in ys.iter().take_while(|e| e.0 == ys[0].0) {
                if let (Some(v0), Some(v1)) = (val(Some((y, 0.0))), val(Some((y, 1.0)))) {
                    moved[j] = true;
                    isy[y] = true;
                    out.push(Agg { j, y: Some(y), v0, v1 });
                    break 'dir;
                }
            }
        }
    }
    out
}

/// 見つけた式を問題に入れる (固定は境界に、`x_j = v0 + (v1 − v0) y` は等式の行に)。入れた数
pub(crate) fn run(p: &mut MipProblem, verbose: bool) -> usize {
    if !on() || NESTED.with(|c| c.get()) {
        return 0;
    }
    let t0 = std::time::Instant::now();
    let v = find(p);
    let nf = v.iter().filter(|a| a.y.is_none() || a.v0 == a.v1).count();
    if verbose {
        eprintln!("MIP: DUALAGG: {} columns written by a binary, {nf} fixed ({:.3}s)", v.len() - nf, t0.elapsed().as_secs_f64());
    }
    if v.is_empty() {
        return 0;
    }
    let (mut rows, mut lo, mut up) = (std::mem::take(&mut p.rows), std::mem::take(&mut p.row_lo), std::mem::take(&mut p.row_up));
    for a in &v {
        match a.y {
            Some(y) if a.v0 != a.v1 => {
                let (e, f) = ((a.j, 1.0), (y, a.v0 - a.v1));
                rows.push(if a.j < y { vec![e, f] } else { vec![f, e] });
                lo.push(a.v0);
                up.push(a.v0);
            }
            _ => (p.col_lo[a.j], p.col_up[a.j]) = (a.v0, a.v0),
        }
    }
    let (ce, ib) = (std::mem::take(&mut p.conflict_edges), std::mem::take(&mut p.implied_bounds));
    *p = MipProblem::from_rows(p.col_lo.clone(), p.col_up.clone(), p.cost.clone(), p.offset, p.sense_sign, p.is_int.clone(), rows, lo, up);
    p.conflict_edges = ce;
    p.implied_bounds = ib;
    v.len()
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 一般の整数列 1 本・錠 2 本: x ≤ 5 y、2 x + y ≤ 11 (x ≤ 5 なら y = 1 でも効かない) → x = 5 y
    #[test]
    fn general_integer_two_locks() {
        let inf = f64::INFINITY;
        let p = MipProblem::from_rows(vec![0.0; 2], vec![5.0, 1.0], vec![-1.0, 3.0], 0.0, 1.0, vec![true; 2], vec![vec![(0, 1.0), (1, -5.0)], vec![(0, 2.0), (1, 1.0)]], vec![-inf; 2], vec![0.0, 11.0]);
        assert_eq!(find(&p), vec![Agg { j: 0, y: Some(1), v0: 0.0, v1: 5.0 }]);
    }

    /// 乱数の小さな問題の総当たり: 式を入れても最適値が変わらない (実行不能も保つ)
    #[test]
    fn optimum_kept_by_enumeration() {
        let mut st = 99991u64;
        let mut rnd = |k: u64| {
            st = st.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (st >> 33) % k
        };
        let (mut nagg, mut ngen) = (0usize, 0usize);
        for _ in 0..30000 {
            let n = 4usize;
            let up: Vec<f64> = (0..n).map(|_| [1.0, 1.0, 2.0, 3.0][rnd(4) as usize]).collect();
            let cost: Vec<f64> = (0..n).map(|_| rnd(7) as f64 - 3.0).collect();
            let m = 2 + rnd(2) as usize;
            let rows: Vec<Vec<(usize, f64)>> = (0..m)
                .map(|_| {
                    let (a, b) = (rnd(4) as usize, rnd(4) as usize);
                    let mut r = vec![(a, [1.0, 2.0, -1.0][rnd(3) as usize])];
                    if b != a {
                        r.push((b, rnd(7) as f64 - 4.0));
                    }
                    if rnd(4) == 0 {
                        let c = rnd(4) as usize;
                        if c != a && c != b {
                            r.push((c, rnd(3) as f64 - 1.0));
                        }
                    }
                    r.retain(|e| e.1 != 0.0);
                    r.sort_by_key(|e| e.0);
                    r
                })
                .collect();
            let (mut lo, mut u) = (vec![], vec![]);
            for _ in 0..m {
                let b = rnd(4) as f64 - 1.0;
                match rnd(5) {
                    0 | 1 => { lo.push(f64::NEG_INFINITY); u.push(b) }
                    2 | 3 => { lo.push(-b); u.push(f64::INFINITY) }
                    _ => { lo.push(b - 2.0); u.push(b) }
                }
            }
            let p = MipProblem::from_rows(vec![0.0; n], up.clone(), cost.clone(), 0.0, 1.0, vec![true; n], rows.clone(), lo.clone(), u.clone());
            let v = find(&p);
            if v.is_empty() {
                continue;
            }
            nagg += v.len();
            ngen += v.iter().filter(|a| a.y.is_some() && up[a.j] > 1.0).count();
            let (mut b0, mut b1) = (f64::INFINITY, f64::INFINITY);
            for c in 0..256usize {
                let z: Vec<f64> = (0..n).map(|j| (c >> (2 * j) & 3) as f64).collect();
                if (0..n).any(|j| z[j] > up[j]) || rows.iter().zip(lo.iter().zip(&u)).any(|(r, (l, h))| { let s: f64 = r.iter().map(|&(j, a)| a * z[j]).sum(); s < *l || s > *h }) {
                    continue;
                }
                let o: f64 = (0..n).map(|j| cost[j] * z[j]).sum();
                b0 = b0.min(o);
                if v.iter().all(|a| z[a.j] == a.v0 + a.y.map_or(0.0, |y| (a.v1 - a.v0) * z[y])) {
                    b1 = b1.min(o);
                }
            }
            assert_eq!(b0, b1, "{v:?} rows {rows:?} [{lo:?}, {u:?}] cost {cost:?} up {up:?}");
        }
        assert!(nagg > 1000 && ngen > 100, "{nagg} {ngen}");
    }
}
