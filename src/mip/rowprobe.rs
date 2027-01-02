//! 試作 `ENOMOTO_MIP_ROWPROBE` (既定は切、analysis/presgap_20270102 の 16 節、利用者の提案 2027-01-02): 行の試し。
//! 行の活動 `Σ a x` を 1 本の列と見て「端の値」と仮定し、LCG を手間の上限つきで回す ([`super::lcg::Engine::solve_under`])。矛盾したら行の端を締める。
//! 列の試し固定 (`prelcg` の `P`) が見るのは列 1 本の仮定だけで、数えの列 `y = Σ x` は前処理が先に代入で消すので、「Σ x = 0」は試せない
//! (neos-3216931-puriri: 行 5 本で根の LP 58940 → 60415)。
//!
//! - 仮定: 活動の端が行の活動の端 (全部の列が端の側) と一致する行だけ。文字の連言で置けるので補助の列は要らない。
//! - 矛盾の核 `C` (使った仮定だけ) から: どの実行可能解でも `C` の列の 1 本以上が端から 1 段以上動く。よって活動は端から
//!   `m = min_{j∈C} |a_j|` 以上離れる (整数列なので 1 段 = 1)。行の側を `端 + m` に締める。
//! - 核の外の列 k は、`端 + m + |a_k|` が行の反対側を越えるなら端に固定できる (`Σ_{96} x ≤ 1` で核が 40 本なら残りの 56 本が 0)。
//! - 打ち切り値・対称性を崩す行は使わない (実行可能性だけの推論)。置き場所は対称性の検出の後・崩す行を足す前で、実行可能な解の集合は変わらない。
//! - 順: 「締まれば今の LP 解が切れる」行だけを、LP 解の近さ ÷ √長さ の順と、近さ × 仮定で決まる自由な列の数の順で交互に。
//! - 手間: 1 行 `ENOMOTO_T_MIP_ROWPROBE_ROW`、全体 `ENOMOTO_T_MIP_ROWPROBE_TOTAL` (ticks、1e9 がおよそ 1 秒) まで。秒は期限だけに使う。
//!
//! 値の文字 (`1` は全部): `r` = 行、`i` = 目的に効く一般の整数列 (行 = 列 1 本の特別な場合、`ENOMOTO_MIP_INTPROBE` の LCG の形)、`c` = 目的に効く連続列。
//! 列の仮定は境界の文字 1 つ。整数列は `x ≤ ⌊LP の値⌋`、連続列は `x ≤ LP の値 + 幅` と置き (締まれば LP 解が切れる点から始める)、矛盾したら幅を倍に、外れたら 1/4 にする。
//! `k` = 根の LP の値が上がらなくても戻さない (突き合わせ用。`rick` で全部)。
//! 連続列の矛盾では端を仮定した値までしか動かさない (`x ≥ v`。その点は残す)。
use super::conflict_pool::Lit;
use super::domain::Domain;
use super::lcg::{Engine, Host, Leaf, Params, Under};
use super::lp::{LpStatus, SolveLimits};
use super::problem::MipProblem;
use std::sync::atomic::{AtomicBool, Ordering};

pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_ROWPROBE").is_some_and(|v| !v.is_empty() && v != "0" && v != "off")
}

fn has(c: char) -> bool {
    env_str!("ENOMOTO_MIP_ROWPROBE").is_some_and(|v| v == "1" || v.contains(c))
}

/// 列の仮定の値の絶対値の上限 (`intprobe` の `MAX_ABS` と同じ理由: 整数の丸めの許容が倍精度の桁に近づく)
const MAX_ABS: f64 = 1e9;

/// 葉・解に着いたら止める (仮定の下に矛盾がなさそうなので、その行は締まらない)
struct H<'a> {
    p: &'a MipProblem,
    stop: &'a AtomicBool,
    leaf: bool,
    sol: Option<Vec<f64>>,
}

impl Host for H<'_> {
    fn limit(&self) -> f64 {
        if crate::cancel::halted() || super::presolve_secs_left().is_some_and(|t| t <= 0.0) {
            self.stop.store(true, Ordering::Relaxed);
        }
        f64::INFINITY
    }
    fn on_solution(&mut self, x: &[f64]) {
        self.sol = Some(x.to_vec());
        self.stop.store(true, Ordering::Relaxed);
    }
    fn leaf(&mut self, d: &Domain) -> Leaf {
        self.leaf = true;
        self.stop.store(true, Ordering::Relaxed);
        if (0..self.p.n).all(|j| d.lo[j] >= d.up[j]) {
            let x: Vec<f64> = d.lo[..self.p.n].to_vec();
            if self.p.is_feasible(&x, 1e-6) {
                return Leaf::Feasible(x);
            }
        }
        Leaf::Unknown
    }
    /// 確かめられない葉では、探索役を汚さずにその場で止める
    fn leaf_cut(&mut self) -> bool {
        true
    }
}

/// 候補: 行 `i` (`i >= m` なら列 `i - m`) の下の端 (`up` = false) か上の端
struct Cand {
    i: usize,
    up: bool,
    /// 締まったときに LP 解が切れる量 (段の大きさで割った値、1 まで)
    d: f64,
    free: usize,
    len: usize,
}

/// 行 `i` の端の値 (活動の端が行の側と一致するか、行の側がそれより緩いとき) と最小の段。使えなければ `None`
fn end_of(p: &MipProblem, i: usize, up: bool) -> Option<(f64, f64, usize)> {
    let (mut act, mut g, mut free) = (0.0f64, f64::INFINITY, 0usize);
    for &(j, a) in &p.rows[i] {
        if p.col_lo[j] >= p.col_up[j] {
            act += a * p.col_lo[j];
            continue;
        }
        let b = if (a > 0.0) != up { p.col_lo[j] } else { p.col_up[j] };
        if !p.is_int[j] || !b.is_finite() {
            return None;
        }
        act += a * b;
        g = g.min(a.abs());
        free += 1;
    }
    let tol = 1e-6 * (1.0 + act.abs());
    let side = if up { p.row_up[i] } else { p.row_lo[i] };
    // 行の側がもう活動の端より内にあれば、全部の列を端に置く仮定は初めから矛盾で、何も足さない
    (free >= 2 && if up { side >= act - tol } else { side <= act + tol }).then_some((act, g, free))
}

/// 連続列の最初の進み幅: 範囲の 1/64 (反対の端が無限なら、値の大きさの 1/64)
fn cont_step(p: &MipProblem, j: usize, up: bool, x: f64) -> f64 {
    let w = p.col_up[j] - p.col_lo[j];
    let e = if up { p.col_up[j] } else { p.col_lo[j] };
    (if w.is_finite() { w } else { 1.0f64.max(x.abs()).max(e.abs()) }) / 64.0
}

/// 列 `j` の最初の仮定の値: LP 解がその中に入る最も狭い境界 (整数は LP の値の切り捨て・切り上げ、連続は LP の値 + 幅)。
/// 矛盾すれば LP 解が切れる。反対の端に届く・端が無限・大きすぎるなら `None`
fn first_target(p: &MipProblem, j: usize, up: bool, x: f64) -> Option<f64> {
    let (lo, hi) = (p.col_lo[j], p.col_up[j]);
    if !(if up { hi } else { lo }).is_finite() {
        return None;
    }
    let v = match (p.is_int[j], up) {
        (true, false) => (x + 1e-6).floor().max(lo),
        (true, true) => (x - 1e-6).ceil().min(hi),
        (false, false) => x.max(lo) + cont_step(p, j, up, x),
        (false, true) => x.min(hi) - cont_step(p, j, up, x),
    };
    (v.abs() <= MAX_ABS && if up { v > lo } else { v < hi }).then_some(v)
}

/// 対称性の検出の後の問題に行の試しを当てる。行の側と列の境界だけを変える
pub(crate) fn run(mut p: MipProblem, verbose: bool) -> MipProblem {
    // 費用のない問題では根の LP の値が上がらないので、締めても戻すだけになる
    if p.m == 0 || p.n == 0 || p.cost.iter().all(|&c| c == 0.0) {
        return p;
    }
    let t0 = std::time::Instant::now();
    let tk0 = crate::ticks::total();
    // 今の LP 解 (順と候補の絞りだけに使う)
    let mut lp = super::presolve_lp(&p, &p.col_lo, &p.col_up, &p.cost);
    let lim = SolveLimits { deadline: super::presolve_deadline(), ..Default::default() };
    if super::prelcg::no_race(|| lp.solve(&lim)) != LpStatus::Optimal {
        return p;
    }
    let (x, z0, it0) = (lp.col_values(), lp.objective(), lp.total_iterations());
    let old = (p.row_lo.clone(), p.row_up.clone(), p.col_lo.clone(), p.col_up.clone());
    let tk1 = crate::ticks::total();
    let mut c: Vec<Cand> = Vec::new();
    for i in 0..p.m {
        let act: f64 = p.rows[i].iter().map(|&(j, a)| a * x[j]).sum();
        for up in [false, true] {
            if let Some((e, g, free)) = end_of(&p, i, up) {
                let d = (if up { act - e + g } else { e + g - act }) / g;
                // 締めた先が行の反対側を越えるもの (端の値しか取れない行) も、矛盾すれば実行不能なので試さない
                let room = if up { p.row_lo[i] <= e - g + 1e-6 } else { p.row_up[i] >= e + g - 1e-6 };
                if d > 1e-6 && room {
                    c.push(Cand { i, up, d: d.min(1.0), free, len: p.rows[i].len() });
                }
            }
        }
    }
    let nrow = c.len();
    if !has('r') {
        c.clear();
    }
    // 列: 費用のある一般の整数列・連続列の、目的に良い側の端。順は 締まったときに目的が動く見込み (|費用| × 切れる量) の大きい順
    for j in 0..p.n {
        let (lo, hi, a) = (p.col_lo[j], p.col_up[j], p.cost[j]);
        if a == 0.0 || lo >= hi || (p.is_int[j] && lo >= 0.0 && hi <= 1.0) || !has(if p.is_int[j] { 'i' } else { 'c' }) {
            continue;
        }
        let up = a < 0.0;
        if first_target(&p, j, up, x[j]).is_some() {
            let d = if p.is_int[j] { if up { x[j] - (x[j] - 1e-6).ceil() + 1.0 } else { (x[j] + 1e-6).floor() + 1.0 - x[j] } } else { cont_step(&p, j, up, x[j]) };
            c.push(Cand { i: p.m + j, up, d: d * a.abs(), free: 1, len: 1 });
        }
    }
    let ncand = c.len();
    if ncand == 0 {
        return p;
    }
    let order = |col: bool, key: &dyn Fn(&Cand) -> f64| {
        let mut o: Vec<usize> = (0..c.len()).filter(|&k| (c[k].i >= p.m) == col).collect();
        o.sort_by(|&a, &b| key(&c[b]).total_cmp(&key(&c[a])).then(a.cmp(&b)));
        o
    };
    let (o1, o2, o3) = (order(false, &|c| c.d / (c.len as f64).sqrt()), order(false, &|c| c.d * c.free as f64), order(true, &|c| c.d));
    let mut used = vec![false; c.len()];
    let seq: Vec<usize> = (0..o1.len().max(o3.len())).flat_map(|q| [o3.get(q), o2.get(q), o1.get(q)]).flatten().copied().filter(|&k| !std::mem::replace(&mut used[k], true)).collect();

    let mut dom = Domain::new(&p);
    if !dom.propagate(&p) {
        return p;
    }
    let phase: Vec<f64> = x.clone();
    let mut eng = Engine::new(&p, &dom, phase.clone(), true);
    eng.set_cont_open(true);
    let row_cap = tunable!("ENOMOTO_T_MIP_ROWPROBE_ROW", 1e8, f64);
    let total = tunable!("ENOMOTO_T_MIP_ROWPROBE_TOTAL", 3e9, f64);
    let (mut seen, mut hit, mut fixed, mut sat, mut conf, mut core_len, mut first, mut weak, mut chit) = (0usize, 0usize, 0usize, 0usize, 0u64, 0usize, -1.0f64, 0usize, 0usize);
    let stop = AtomicBool::new(false);
    for k in seq {
        let used = crate::ticks::total() - tk1;
        if used >= total || crate::cancel::halted() || super::presolve_secs_left().is_some_and(|t| t <= 0.0) || eng.closed() || eng.is_tainted() {
            break;
        }
        let (i, up) = (c[k].i, c[k].up);
        if i >= p.m {
            let j = i - p.m;
            let Some(mut v) = first_target(&p, j, up, x[j]) else { continue };
            let s0 = if up { p.col_up[j] } else { p.col_lo[j] };
            seen += 1;
            let (mut step, mut moved, mut dirty) = (if p.is_int[j] { 1.0 } else { cont_step(&p, j, up, x[j]) }, false, false);
            // 一番細かい幅。連続は最初の幅の 1/256 (範囲の 1/16384)
            let fine = if p.is_int[j] { 1.0 } else { step / 256.0 };
            loop {
                let left = total - (crate::ticks::total() - tk1);
                if left <= 0.0 || crate::cancel::halted() {
                    break;
                }
                stop.store(false, Ordering::Relaxed);
                let prm = Params { budget_ticks: row_cap.min(left), deadline: None, max_len: p.n, obj: &[], phase: Vec::new(), stop: Some(&stop), max_restarts: u64::MAX };
                let mut h = H { p: &p, stop: &stop, leaf: false, sol: None };
                let lit: Lit = (j, !up, v);
                let (u, o) = eng.solve_under(&p, None, &prm, &mut h, &[lit]);
                conf += o.conflicts;
                sat += usize::from(h.leaf || h.sol.is_some());
                dirty = eng.is_tainted() || o.unknown_leaves > 0;
                let (core, false) = (match u {
                    Under::Unsat { core, cutoff: None } => Some(core),
                    _ => None,
                }, dirty) else { break };
                let Some(core) = core else {
                    // 締まらなかった: 手間の上限で終わったのでなければ、今の端から幅を 1/4 にして置き直す
                    if step <= fine || !(h.leaf || h.sol.is_some()) {
                        break;
                    }
                    let s = if up { p.col_up[j] } else { p.col_lo[j] };
                    step = if p.is_int[j] { (step / 4.0).floor().max(1.0) } else { step / 4.0 };
                    let base = if p.is_int[j] || moved { s } else if up { x[j].min(s) } else { x[j].max(s) };
                    v = if up { base - step } else { base + step };
                    if p.is_int[j] {
                        v = if up { v + 1.0 } else { v - 1.0 };
                    }
                    continue;
                };
                if core.is_empty() {
                    break;
                }
                // 矛盾: 仮定した値より内側へ (整数は次の整数、連続はその値まで)
                let s = match (p.is_int[j], up) {
                    (true, false) => v + 1.0,
                    (true, true) => v - 1.0,
                    _ => v,
                };
                if up {
                    p.col_up[j] = s;
                } else {
                    p.col_lo[j] = s;
                }
                eng.add_learned(&p, &[vec![lit]]);
                moved = true;
                if first < 0.0 {
                    first = t0.elapsed().as_secs_f64();
                }
                step *= 2.0;
                v = if up { s - step } else { s + step };
                if p.is_int[j] {
                    // 整数は端そのものも調べる点なので、幅 w は「端から w 個の値」
                    v = if up { v + 1.0 } else { v - 1.0 };
                }
                // 反対の端に着く仮定は何も言わないので、その手前 (整数) まで。連続は反対の端まで進んだらやめる
                if p.is_int[j] {
                    v = if up { v.max(p.col_lo[j] + 1.0) } else { v.min(p.col_up[j] - 1.0) };
                    if if up { v > p.col_up[j] } else { v < p.col_lo[j] } {
                        break;
                    }
                } else if if up { v <= p.col_lo[j] } else { v >= p.col_up[j] } {
                    break;
                }
                if v.abs() > MAX_ABS {
                    break;
                }
            }
            if moved {
                chit += 1;
                if verbose && chit <= 12 {
                    eprintln!("MIP: ROWPROBE column {j} ({}, {} side, cost {}): {s0} -> {}", if p.is_int[j] { "integer" } else { "continuous" }, if up { "upper" } else { "lower" }, p.cost[j], if up { p.col_up[j] } else { p.col_lo[j] });
                }
            }
            if dirty {
                let mut d = Domain::new(&p);
                if !d.propagate(&p) {
                    break;
                }
                eng = Engine::new(&p, &d, phase.clone(), true);
                eng.set_cont_open(true);
            }
            continue;
        }
        // 前の締めで境界・側が変わっているかもしれないので、今の問題で端を取り直す
        let Some((e, _, _)) = end_of(&p, i, up) else { continue };
        let assum: Vec<Lit> = p.rows[i].iter().filter(|&&(j, _)| p.col_lo[j] < p.col_up[j]).map(|&(j, a)| if (a > 0.0) != up { (j, true, p.col_lo[j]) } else { (j, false, p.col_up[j]) }).collect();
        seen += 1;
        stop.store(false, Ordering::Relaxed);
        let prm = Params { budget_ticks: row_cap.min(total - used), deadline: None, max_len: p.n, obj: &[], phase: Vec::new(), stop: Some(&stop), max_restarts: u64::MAX };
        let mut h = H { p: &p, stop: &stop, leaf: false, sol: None };
        let (u, o) = eng.solve_under(&p, None, &prm, &mut h, &assum);
        conf += o.conflicts;
        let (leaf, sol) = (h.leaf, h.sol.is_some());
        sat += usize::from(leaf || sol || matches!(u, Under::Sat(_)));
        let dirty = eng.is_tainted() || o.unknown_leaves > 0;
        if let (Under::Unsat { mut core, cutoff: None }, false) = (u, dirty) {
            if core.is_empty() {
                break;
            }
            // 短い核は、それだけを仮定して矛盾を確かめ直す (学んだ節が残っているのでほぼ手間は要らない)。確かめられなければ仮定の全部を核とする。
            // `solve_under` の核は、理由の付かない伝播 (`PRELCG=0` のときの含意の表) があると要る仮定を落とす (rpfuzz の種 100096)
            if core.len() < assum.len() {
                stop.store(false, Ordering::Relaxed);
                let mut h = H { p: &p, stop: &stop, leaf: false, sol: None };
                if !matches!(eng.solve_under(&p, None, &prm, &mut h, &core).0, Under::Unsat { cutoff: None, .. }) || eng.is_tainted() {
                    weak += 1;
                    core = assum.clone();
                }
            }
            // 核の列の 1 本以上が端から 1 段以上動く
            let inc: crate::fixhash::HashSet<usize> = core.iter().map(|l| l.0).collect();
            let m = p.rows[i].iter().filter(|t| inc.contains(&t.0)).map(|t| t.1.abs()).fold(f64::INFINITY, f64::min);
            if !m.is_finite() {
                break;
            }
            let mut learn: Vec<Vec<Lit>> = vec![core.clone()];
            let (s, other) = if up { (e - m, p.row_lo[i]) } else { (e + m, p.row_up[i]) };
            let tol = 1e-6 * (1.0 + s.abs());
            if if up { s < other - tol } else { s > other + tol } {
                break; // 実行不能の証明になるが、試作では本体の求解に任せる
            }
            if up {
                p.row_up[i] = p.row_up[i].min(s);
            } else {
                p.row_lo[i] = p.row_lo[i].max(s);
            }
            // 核の外の列が 1 段でも動けば行の反対側を越えるなら、端に固定
            let out: Vec<(usize, f64)> = p.rows[i].iter().filter(|t| !inc.contains(&t.0) && p.col_lo[t.0] < p.col_up[t.0]).copied().collect();
            for (j, a) in out {
                let over = if up { s - a.abs() < other - tol } else { s + a.abs() > other + tol };
                if over {
                    if (a > 0.0) != up {
                        let v = p.col_lo[j];
                        p.col_up[j] = v;
                        learn.push(vec![(j, false, v + 1.0)]);
                    } else {
                        let v = p.col_up[j];
                        p.col_lo[j] = v;
                        learn.push(vec![(j, true, v - 1.0)]);
                    }
                    fixed += 1;
                }
            }
            eng.add_learned(&p, &learn);
            hit += 1;
            core_len += core.len();
            if first < 0.0 {
                first = t0.elapsed().as_secs_f64();
            }
            if verbose && hit <= 12 {
                eprintln!("MIP: ROWPROBE row {i} ({} side, {} columns): core {} -> side {s}, conflicts {}", if up { "upper" } else { "lower" }, assum.len(), core.len(), o.conflicts);
            }
        }
        // 確かめられない葉で汚れた探索役は捨てて作り直す (学んだ節も捨てる)
        if eng.is_tainted() || dirty {
            let mut d = Domain::new(&p);
            if !d.propagate(&p) {
                break;
            }
            eng = Engine::new(&p, &d, phase.clone(), true);
            eng.set_cont_open(true);
        }
    }
    let tk2 = crate::ticks::total();
    // 締めても根の LP の値が上がらなければ、全部戻す (co-100: 当たり前の締めを 45 行に入れて LP は動かず、カットの道筋だけが変わって終わりの下界が 3〜4 割悪くなった)
    let (mut z1, mut back, mut tkl) = (z0, false, 0.0);
    if hit + chit > 0 {
        let ch: Vec<(usize, f64, f64)> = (0..p.m).filter(|&i| p.row_lo[i] != old.0[i] || p.row_up[i] != old.1[i]).map(|i| (i, p.row_lo[i], p.row_up[i])).collect();
        lp.set_row_bounds_many(&ch);
        for j in 0..p.n {
            if p.col_lo[j] != old.2[j] || p.col_up[j] != old.3[j] {
                lp.set_col_bounds(j, p.col_lo[j], p.col_up[j]);
            }
        }
        // 知りたいのは上がったかだけなので、目的値がそこを越えたら止める (最後まで解くと puriri は 150 秒かかった)。反復は初めの求解の分まで
        let cut = z0 + 1e-6 * (1.0 + z0.abs());
        let l2 = SolveLimits { cutoff: cut, iteration_limit: it0.max(1000), ..lim };
        let st = super::prelcg::no_race(|| lp.solve(&l2));
        back = !(matches!(st, LpStatus::ObjectiveBound | LpStatus::Infeasible) || st == LpStatus::Optimal && lp.objective() > cut) && !env_str!("ENOMOTO_MIP_ROWPROBE").is_some_and(|v| v.contains('k'));
        z1 = if back { z0 } else { f64::NAN };
        // 記録用: 締めた後の LP を初めから解いて値も出す
        if !back && verbose && env_str!("ENOMOTO_MIP_ROWPROBE_LP").is_some() {
            let mut lp = super::presolve_lp(&p, &p.col_lo, &p.col_up, &p.cost);
            if super::prelcg::no_race(|| lp.solve(&lim)) == LpStatus::Optimal {
                z1 = lp.objective();
            }
        }
        tkl = crate::ticks::total() - tk2;
        if back {
            (p.row_lo, p.row_up, p.col_lo, p.col_up) = old;
        }
    }
    if verbose {
        let t2 = t0.elapsed().as_secs_f64();
        eprintln!(
            "MIP: ROWPROBE: {ncand} candidates ({nrow} row sides), {seen} tried, {hit} tightened (mean core {:.1}), {chit} columns tightened, {fixed} columns fixed, {sat} reached a leaf, {weak} cores not confirmed, {conf} conflicts; LP {:.6} -> {:.6}{}; ticks LP {:.2e} probe {:.2e} ({:.2}s, first {first:.2}s), check {tkl:.2e}",
            core_len as f64 / hit.max(1) as f64,
            z0 + p.offset,
            z1 + p.offset,
            if back { " (not kept)" } else { "" },
            tk1 - tk0,
            tk2 - tk1,
            t2
        );
    }
    p
}
