//! 試作 `ENOMOTO_MIP_DFPROBE` (既定は切、`1` で入。HEAD5 の依頼 2026-12-28、設計は analysis/lbgap3_20261228 の 5.2・5.5 節):
//! probing の部分問題の中の双対の固定から、0-1 列の同値 (y = x か y = 1 − x) を見つけて等式の行として足す。
//!
//! 考えは HiGHS v1.16.1 (MIT) の規則 20 (Dual-fixing probing、`highs/mip/HighsDomain.cpp` の `DualFixProbingPropagation`、
//! `highs/mip/HighsImplications.cpp` の `computeImplications`) と同じ。コードは写していない。
//!
//! - 0-1 列 x ごとに x = 0・x = 1 を置き、行の活動の幅で伝播する。同値は 2 つの列の probing の含意を組み合わせて決める ([`run`])。
//! - 伝播の後、片側が箱の中でいつも満たされる (冗長になった) 行の側を数え、その側が列に掛けていたロックを外す。
//!   費用が正で下げる向きのロックが全部外れた列は下限に、費用が負で上げる向きのロックが全部外れた列は上限に固定する
//!   (費用 0 の列は、下げる向きが外れていれば下限に、でなければ上げる向きが外れていれば上限に)。固定したらまた伝播し、繰り返す。
//!   部分問題 (x を置いた箱) に実行可能な解があれば、その最適な解の 1 つはこの固定を満たす (固定する向きに列を動かしても、
//!   その向きを妨げる行の側は箱の中でいつも満たされ、費用は増えない)。
//! - x = 0 と x = 1 の両方で 0-1 列 y の値が決まり、y が x と同じ (逆) なら、元の問題の最適な解の 1 つで y = x (y = 1 − x)。
//!   これは実行可能な解を減らす双対の縮小で、最適値は変わらない。
//! - 同値は 1 対ずつ確定させる: 1 対を見つけたら行を足し、ロックの数を足した行で数え直してから次の列を調べる
//!   (古い情報から 2 対を同時に当てない。双対の縮小どうしを重ねて最適な解を全部消さないため)。
//! - 前処理の最後 (構造の作成・対称性の探索の前) に 1 回だけ。サブ MIP・再スタートの後の求解では使わない。
//! - 手間の上限: 行の要素を見た回数の合計が `ENOMOTO_T_MIP_DFPROBE_WORK` (既定 5000) × (非零の数 + 列) を越えたら止める。
//! - 診断 `ENOMOTO_MIP_DFPROBE_CHECK=最適値`: 同値を 1 対足すたびに、足す前の問題と足した後の問題を小さな全列挙で解き比べる
//!   ([`check_small`]、0-1 列が 20 本以下で連続列のない問題だけ)。食い違えば `MIP: DFPROBE CHECK: MISMATCH` を出す。

use super::problem::MipProblem;

/// 札が入っているか
pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_DFPROBE").is_some_and(|v| v != "0" && v != "off")
}

const TOL: f64 = 1e-9;

struct Dom {
    lo: Vec<f64>,
    up: Vec<f64>,
    /// 変えた列と前の値 (戻すため)
    trail: Vec<(usize, f64, f64)>,
}

impl Dom {
    fn set(&mut self, j: usize, lo: f64, up: f64) {
        self.trail.push((j, self.lo[j], self.up[j]));
        self.lo[j] = lo;
        self.up[j] = up;
    }
    fn undo(&mut self, mark: usize) {
        while self.trail.len() > mark {
            let (j, l, u) = self.trail.pop().unwrap();
            self.lo[j] = l;
            self.up[j] = u;
        }
    }
}

/// 行の活動の幅: (下側の有限の和, 下側の無限の数, 上側の有限の和, 上側の無限の数)
fn act(row: &[(usize, f64)], d: &Dom) -> (f64, usize, f64, usize) {
    let (mut mn, mut mni, mut mx, mut mxi) = (0.0, 0usize, 0.0, 0usize);
    for &(j, a) in row {
        let (l, u) = (d.lo[j], d.up[j]);
        let (lo_c, hi_c) = if a > 0.0 { (a * l, a * u) } else { (a * u, a * l) };
        if lo_c.is_finite() { mn += lo_c } else { mni += 1 }
        if hi_c.is_finite() { mx += hi_c } else { mxi += 1 }
    }
    (mn, mni, mx, mxi)
}

/// 行の側が箱の中でいつも満たされるか: (下限の側, 上限の側)
fn redundant(p: &MipProblem, i: usize, d: &Dom) -> (bool, bool) {
    let (mn, mni, mx, mxi) = act(&p.rows[i], d);
    let (l, u) = (p.row_lo[i], p.row_up[i]);
    let lr = l == f64::NEG_INFINITY || (mni == 0 && mn >= l - TOL * (1.0 + l.abs()));
    let ur = u == f64::INFINITY || (mxi == 0 && mx <= u + TOL * (1.0 + u.abs()));
    (lr, ur)
}

/// 行の幅で伝播する。実行不能なら false。`work` に見た要素の数を足す
fn propagate(p: &MipProblem, d: &mut Dom, queue: &mut Vec<usize>, inq: &mut [bool], work: &mut u64) -> bool {
    while let Some(i) = queue.pop() {
        inq[i] = false;
        let row = &p.rows[i];
        *work += 2 * row.len() as u64;
        let (mn, mni, mx, mxi) = act(row, d);
        let (l, u) = (p.row_lo[i], p.row_up[i]);
        if (mni == 0 && mn > u + 1e-6 * (1.0 + u.abs())) || (mxi == 0 && mx < l - 1e-6 * (1.0 + l.abs())) {
            return false;
        }
        for &(j, a) in row {
            let (lj, uj) = (d.lo[j], d.up[j]);
            let (lo_c, hi_c) = if a > 0.0 { (a * lj, a * uj) } else { (a * uj, a * lj) };
            let (mut nl, mut nu) = (lj, uj);
            // 上限の側: a x_j ≤ u − (ほかの列の下側の和)
            if u.is_finite() && (mni == 0 || (mni == 1 && !lo_c.is_finite())) {
                let rest = if lo_c.is_finite() { mn - lo_c } else { mn };
                let b = (u - rest) / a;
                if a > 0.0 { nu = nu.min(b) } else { nl = nl.max(b) }
            }
            // 下限の側: a x_j ≥ l − (ほかの列の上側の和)
            if l.is_finite() && (mxi == 0 || (mxi == 1 && !hi_c.is_finite())) {
                let rest = if hi_c.is_finite() { mx - hi_c } else { mx };
                let b = (l - rest) / a;
                if a > 0.0 { nl = nl.max(b) } else { nu = nu.min(b) }
            }
            if p.is_int[j] {
                nl = (nl - 1e-6).ceil();
                nu = (nu + 1e-6).floor();
            }
            let tighter_l = nl > lj + 1e-7 * (1.0 + lj.abs());
            let tighter_u = nu < uj - 1e-7 * (1.0 + uj.abs());
            if tighter_l || tighter_u {
                let (nl, nu) = (if tighter_l { nl } else { lj }, if tighter_u { nu } else { uj });
                if nl > nu + 1e-6 * (1.0 + nu.abs()) {
                    return false;
                }
                let nu = nu.max(nl);
                d.set(j, nl, nu);
                for &(k, _) in &p.cols[j] {
                    if !inq[k] {
                        inq[k] = true;
                        queue.push(k);
                    }
                }
            }
        }
    }
    true
}

/// 列のロック: (下げる向き, 上げる向き)。冗長でない行の側だけを数える
fn locks_of(p: &MipProblem, d: &Dom, j: usize, red: &[(bool, bool)]) -> (u32, u32) {
    let _ = d;
    let (mut dn, mut upk) = (0u32, 0u32);
    for &(i, a) in &p.cols[j] {
        let (lr, ur) = red[i];
        // 上限の側: a > 0 なら上げると破れうる
        if !ur {
            if a > 0.0 { upk += 1 } else { dn += 1 }
        }
        if !lr {
            if a > 0.0 { dn += 1 } else { upk += 1 }
        }
    }
    (dn, upk)
}

/// x を v に置いた部分問題で、伝播と双対の固定を繰り返し、決まった 0-1 列の値を返す (実行不能なら None)
fn probe(p: &MipProblem, d: &mut Dom, red0: &[(bool, bool)], lk0: &[(u32, u32)], x: usize, v: f64, work: &mut u64) -> Option<Vec<(usize, f64)>> {
    let mark = d.trail.len();
    // 冗長の印・ロックの写しの手間も数える
    *work += (p.m + p.n) as u64;
    let mut inq = vec![false; p.m];
    let mut queue: Vec<usize> = Vec::new();
    d.set(x, v, v);
    for &(k, _) in &p.cols[x] {
        if !inq[k] {
            inq[k] = true;
            queue.push(k);
        }
    }
    let mut red = red0.to_vec();
    let mut lk: Vec<(u32, u32)> = Vec::new();
    let mut touched_cols: Vec<usize> = Vec::new();
    let mut ok = true;
    for _ in 0..50 {
        if !propagate(p, d, &mut queue, &mut inq, work) {
            ok = false;
            break;
        }
        // 冗長になった行の側を数え、その側のロックを外す
        if lk.is_empty() {
            lk = lk0.to_vec();
        }
        let mut rows: Vec<usize> = Vec::new();
        let mut seen = crate::fixhash::HashSet::default();
        for &(j, _, _) in &d.trail[mark..] {
            for &(i, _) in &p.cols[j] {
                if seen.insert(i) {
                    rows.push(i);
                }
            }
        }
        for i in rows {
            let (lr, ur) = redundant(p, i, d);
            *work += p.rows[i].len() as u64;
            let (lr0, ur0) = red[i];
            if (lr && !lr0) || (ur && !ur0) {
                for &(j, a) in p.rows[i].iter() {
                    if ur && !ur0 {
                        if a > 0.0 { lk[j].1 = lk[j].1.saturating_sub(1) } else { lk[j].0 = lk[j].0.saturating_sub(1) }
                    }
                    if lr && !lr0 {
                        if a > 0.0 { lk[j].0 = lk[j].0.saturating_sub(1) } else { lk[j].1 = lk[j].1.saturating_sub(1) }
                    }
                    touched_cols.push(j);
                }
                red[i] = (lr || lr0, ur || ur0);
            }
        }
        // ロックの外れた列を費用の向きに固定する
        let mut fixed_any = false;
        touched_cols.sort_unstable();
        touched_cols.dedup();
        for &j in &touched_cols {
            if d.lo[j] == d.up[j] {
                continue;
            }
            let c = p.cost[j];
            let to_lo = c >= 0.0 && lk[j].0 == 0 && d.lo[j].is_finite();
            let to_up = !to_lo && c <= 0.0 && lk[j].1 == 0 && d.up[j].is_finite();
            if to_lo || to_up {
                let b = if to_lo { d.lo[j] } else { d.up[j] };
                d.set(j, b, b);
                for &(k, _) in &p.cols[j] {
                    if !inq[k] {
                        inq[k] = true;
                        queue.push(k);
                    }
                }
                fixed_any = true;
            }
        }
        touched_cols.clear();
        if !fixed_any {
            break;
        }
    }
    let out = ok.then(|| {
        let mut v: Vec<(usize, f64)> = Vec::new();
        let mut seen = crate::fixhash::HashSet::default();
        for &(j, _, _) in &d.trail[mark..] {
            if j != x && seen.insert(j) && is_bin(p, j) && d.lo[j] == d.up[j] {
                v.push((j, d.lo[j]));
            }
        }
        v.sort_unstable_by_key(|t| t.0);
        v
    });
    d.undo(mark);
    out
}

fn is_bin(p: &MipProblem, j: usize) -> bool {
    p.is_int[j] && p.col_lo[j] == 0.0 && p.col_up[j] == 1.0
}

/// 本体: 見つけた同値の行を `p` に足し、足した数を返す。
///
/// 含意は probing ごとに「x = v の分岐の中に、y = w の最適な解がある」の形 (`imp[(x, v)]`)。対 (x, y) が y = x になるのは、
/// 食い違う 2 つの場合 (x, y) = (0, 1)・(1, 0) のそれぞれで、どちらかの分岐の含意が値をそろえるとき:
/// (0, 1) は imp[(x, 0)] が y = 0 か imp[(y, 1)] が x = 1、(1, 0) は imp[(x, 1)] が y = 1 か imp[(y, 0)] が x = 0。
/// 最適な解がどちらの場合にあっても、同じ分岐の中で値のそろった最適な解に移れる。y = 1 − x も同じ形。
/// 含意はすべて今の問題の状態で作ったものだけを使い、1 対足したら表を捨てて次の列から数え直す (古い情報で 2 対を当てない)。
/// 対が見つかった周回の後は、前の列を新しい状態で調べ直すため、もう 1 周する (`ENOMOTO_T_MIP_DFPROBE_PASSES`、既定 100 周まで)。
pub(crate) fn run(p: &mut MipProblem, verbose: bool) -> usize {
    use crate::fixhash::HashMap;
    let t0 = std::time::Instant::now();
    let check = env_str!("ENOMOTO_MIP_DFPROBE_CHECK").is_some();
    let budget = (tunable!("ENOMOTO_T_MIP_DFPROBE_WORK", 5000.0, f64) * (p.nnz + p.n) as f64) as u64;
    let max_pass = tunable!("ENOMOTO_T_MIP_DFPROBE_PASSES", 100usize, usize);
    let mut work = 0u64;
    let mut d = Dom { lo: p.col_lo.clone(), up: p.col_up.clone(), trail: Vec::new() };
    let bins: Vec<usize> = (0..p.n).filter(|&j| is_bin(p, j)).collect();
    let mut red: Vec<(bool, bool)> = (0..p.m).map(|i| redundant(p, i, &d)).collect();
    let mut lk: Vec<(u32, u32)> = (0..p.n).map(|j| locks_of(p, &d, j, &red)).collect();
    let mut done = vec![false; p.n];
    let (mut added, mut probed, mut stopped, mut passes) = (0usize, 0usize, false, 0usize);
    // (列, 値) -> その分岐で決まった 0-1 列の値
    let mut imp: HashMap<(usize, u8), HashMap<usize, f64>> = HashMap::default();
    // 列 -> その列の値を決めた probing の (列, 値)
    let mut rev: HashMap<usize, Vec<(usize, u8)>> = HashMap::default();
    'outer: while passes < max_pass {
        passes += 1;
        imp.clear();
        rev.clear();
        let mut any = false;
        for &x in &bins {
            if done[x] {
                continue;
            }
            if work > budget {
                stopped = true;
                break 'outer;
            }
            probed += 1;
            let (Some(a0), Some(a1)) = (probe(p, &mut d, &red, &lk, x, 0.0, &mut work), probe(p, &mut d, &red, &lk, x, 1.0, &mut work)) else {
                continue;
            };
            for (v, a) in [(0u8, a0), (1u8, a1)] {
                for &(y, _) in &a {
                    rev.entry(y).or_default().push((x, v));
                }
                imp.insert((x, v), a.into_iter().collect());
            }
            let get = |a: usize, va: u8, b: usize| imp.get(&(a, va)).and_then(|m| m.get(&b)).copied();
            // 候補: x の分岐で値の決まった列と、x の値を決めた probing の列
            let mut cand: Vec<usize> = imp[&(x, 0)].keys().chain(imp[&(x, 1)].keys()).copied().collect();
            cand.extend(rev.get(&x).map(|v| v.iter().map(|t| t.0).collect::<Vec<_>>()).unwrap_or_default());
            cand.sort_unstable();
            cand.dedup();
            let mut found = None;
            for y in cand {
                if y == x || done[y] || !is_bin(p, y) {
                    continue;
                }
                let same = (get(x, 0, y) == Some(0.0) || get(y, 1, x) == Some(1.0)) && (get(x, 1, y) == Some(1.0) || get(y, 0, x) == Some(0.0));
                let neg = (get(x, 0, y) == Some(1.0) || get(y, 0, x) == Some(1.0)) && (get(x, 1, y) == Some(0.0) || get(y, 1, x) == Some(0.0));
                if same || neg {
                    found = Some((y, neg && !same));
                    break;
                }
            }
            let Some((y, neg)) = found else { continue };
            // y − x = 0 か y + x = 1 (列の順に並べる)
            let (a, b) = (x.min(y), x.max(y));
            let (row, rhs) = if neg { (vec![(a, 1.0), (b, 1.0)], 1.0) } else { (vec![(a, -1.0), (b, 1.0)], 0.0) };
            let before = check.then(|| p.clone());
            let ri = p.m;
            for &(j, c) in &row {
                p.cols[j].push((ri, c));
            }
            p.nnz += row.len();
            p.rows.push(row);
            p.row_lo.push(rhs);
            p.row_up.push(rhs);
            p.m += 1;
            added += 1;
            any = true;
            // 残す側は番号の小さい方、もう一方は以後調べない
            done[b] = true;
            // 足した行でロックと冗長の印を数え直し、含意の表を捨てる (次の列は新しい問題の状態で調べる)
            red.push(redundant(p, ri, &d));
            for j in [x, y] {
                lk[j] = locks_of(p, &d, j, &red);
            }
            imp.clear();
            rev.clear();
            if let Some(bp) = before {
                check_small(&bp, p, verbose);
            }
        }
        if !any {
            break;
        }
    }
    if verbose {
        eprintln!(
            "MIP: DFPROBE: probed {probed} times ({} binaries, {passes} passes), added {added} equivalence rows{} (work {:.3e} of {:.3e}, {:.2}s)",
            bins.len(),
            if stopped { ", stopped by the work limit" } else { "" },
            work as f64,
            budget as f64,
            t0.elapsed().as_secs_f64()
        );
    }
    added
}

/// 診断 `ENOMOTO_MIP_DFPROBE_CHECK`: 0-1 列が 20 本以下で連続列のない問題なら、全列挙で最適値を比べる
fn check_small(before: &MipProblem, after: &MipProblem, verbose: bool) {
    fn best(p: &MipProblem) -> Option<f64> {
        if p.n > 20 || (0..p.n).any(|j| !p.is_int[j] || p.col_lo[j] < 0.0 || p.col_up[j] > 1.0) {
            return None;
        }
        let mut b = f64::INFINITY;
        for mask in 0u32..(1u32 << p.n) {
            let x: Vec<f64> = (0..p.n).map(|j| if (mask >> j) & 1 == 1 { 1.0 } else { 0.0 }).collect();
            if (0..p.n).any(|j| x[j] < p.col_lo[j] || x[j] > p.col_up[j]) {
                continue;
            }
            if p.is_feasible(&x, 1e-9) {
                b = b.min((0..p.n).map(|j| p.cost[j] * x[j]).sum::<f64>());
            }
        }
        Some(b)
    }
    if let (Some(a), Some(b)) = (best(before), best(after)) {
        let same = (a == f64::INFINITY && b == f64::INFINITY) || (a - b).abs() <= 1e-6 * (1.0 + a.abs());
        if !same || verbose {
            eprintln!("MIP: DFPROBE CHECK: {} before {a} after {b}", if same { "ok" } else { "MISMATCH" });
        }
    }
}
