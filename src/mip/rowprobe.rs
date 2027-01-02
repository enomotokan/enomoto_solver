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
//! 連続列の矛盾では端を仮定した値までしか動かさない (`x ≥ v`。その点は残す)。書く値は、締まった点と締まらなかった点の間の簡単な有理数。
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

/// 列の仮定 1 回の答え
enum Ask {
    /// 矛盾した (その範囲に解がない)
    Empty,
    /// 矛盾しなかった。値は、その範囲で解がありうる点のうち分かっている一番端に近い所
    Open(f64),
    Stop,
}

/// `[a, b]` の中で分母が一番小さい有理数 (同じなら絶対値の小さいもの)。連分数で求める
fn simplest(a: f64, b: f64) -> f64 {
    if a <= 0.0 && b >= 0.0 {
        return 0.0;
    }
    if b < 0.0 {
        return -simplest(-b, -a);
    }
    // (h1, k1) = 今の近似、(h0, k0) = 1 つ前
    let (mut x, mut y, mut h1, mut k1, mut h0, mut k0) = (a, b, 1.0f64, 0.0f64, 0.0f64, 1.0f64);
    for _ in 0..40 {
        let c = x.ceil();
        if c <= y {
            let v = (c * h1 + h0) / (c * k1 + k0);
            return if v >= a && v <= b { v } else { a };
        }
        let q = x.floor();
        (h1, h0, k1, k0) = (q * h1 + h0, h1, q * k1 + k0, k1);
        (x, y) = (1.0 / (y - q), 1.0 / (x - q));
    }
    a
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
    let (mut seen, mut hit, mut fixed, mut sat, mut conf, mut core_len, mut first, mut weak, mut chit, mut exact) = (0usize, 0usize, 0usize, 0usize, 0u64, 0usize, -1.0f64, 0usize, 0usize, 0usize);
    let stop = AtomicBool::new(false);
    // 種類 (行・整数列・連続列) ごとの (試した数, 当たり, 手間)。手間が、それまでの求解の手間 × 当たる見込み (当たり + 1/2) ÷ (試した数 + 1) を
    // 越え、全体の上限の 1/10 も越えた種類はやめる (`intprobe` の連続列の決まりと同じ)。当たりが尽きれば見込みが下がって止まる
    let (mut last, all) = (None::<(usize, usize, f64)>, env_str!("ENOMOTO_MIP_ROWPROBE").is_some_and(|v| v.contains('k')));
    let mut cls = [(0.0f64, 0.0f64, 0.0f64); 3];
    for k in seq {
        let used = crate::ticks::total() - tk1;
        if used >= total || crate::cancel::halted() || super::presolve_secs_left().is_some_and(|t| t <= 0.0) || eng.closed() || eng.is_tainted() {
            break;
        }
        let (i, up) = (c[k].i, c[k].up);
        let q = if i < p.m { 0 } else if p.is_int[i - p.m] { 1 } else { 2 };
        if let Some((l, h, t)) = last.take() {
            let e: &mut (f64, f64, f64) = &mut cls[l];
            *e = (e.0 + 1.0, e.1 + f64::from(u8::from(hit + chit > h)), e.2 + crate::ticks::total() - t);
        }
        if !all && cls[q].2 > (total / 10.0).max(tk1 * (cls[q].1 + 0.5) / (cls[q].0 + 1.0)) {
            continue;
        }
        last = Some((q, hit + chit, crate::ticks::total()));
        if i >= p.m {
            let j = i - p.m;
            let Some(mut v) = first_target(&p, j, up, x[j]) else { continue };
            let s0 = if up { p.col_up[j] } else { p.col_lo[j] };
            seen += 1;
            let int = p.is_int[j];
            let (mut step, mut moved, mut dirty) = (if int { 1.0 } else { cont_step(&p, j, up, x[j]) }, false, false);
            // 一番細かい幅。連続は最初の幅の 1/256 (範囲の 1/16384)
            let fine = if int { 1.0 } else { step / 256.0 };
            // 仮定「x が端から v まで」を 1 回試す: 矛盾 / 矛盾しない (分かっていれば、その中の解の x の値) / 手間切れなど
            let mut ask = |eng: &mut Engine, p: &MipProblem, v: f64| -> Ask {
                let left = total - (crate::ticks::total() - tk1);
                if left <= 0.0 || crate::cancel::halted() {
                    return Ask::Stop;
                }
                stop.store(false, Ordering::Relaxed);
                let prm = Params { budget_ticks: row_cap.min(left), deadline: None, max_len: p.n, obj: &[], phase: Vec::new(), stop: Some(&stop), max_restarts: u64::MAX };
                let mut h = H { p, stop: &stop, leaf: false, sol: None };
                let lit: Lit = (j, !up, v);
                let (u, o) = eng.solve_under(p, None, &prm, &mut h, &[lit]);
                conf += o.conflicts;
                let ok = h.leaf || h.sol.is_some();
                sat += usize::from(ok);
                dirty = eng.is_tainted() || o.unknown_leaves > 0;
                match u {
                    _ if dirty => Ask::Stop,
                    Under::Unsat { core, cutoff: None } if !core.is_empty() => {
                        eng.add_learned(p, &[vec![lit]]);
                        Ask::Empty
                    }
                    _ if ok => Ask::Open(h.sol.map_or(v, |x| if up { x[j].max(v) } else { x[j].min(v) })),
                    _ => Ask::Stop,
                }
            };
            // 矛盾しなかった一番端に近い点 (本当の端はここより手前)
            let mut open = f64::INFINITY * if up { -1.0 } else { 1.0 };
            let mut late = 0;
            loop {
                let a = ask(&mut eng, &p, v);
                match a {
                    Ask::Stop if !moved || late >= 2 => break,
                    Ask::Open(_) | Ask::Stop => {
                        // 当たった後の手間切れは、幅を縮めて 2 回まで続ける
                        if let Ask::Open(y) = a {
                            open = if up { open.max(y) } else { open.min(y) };
                        } else {
                            late += 1;
                        }
                        // 今の端から幅を 1/4 にして置き直す
                        if step <= fine {
                            break;
                        }
                        let s = if up { p.col_up[j] } else { p.col_lo[j] };
                        step = if int { (step / 4.0).floor().max(1.0) } else { step / 4.0 };
                        let base = if int || moved { s } else if up { x[j].min(s) } else { x[j].max(s) };
                        v = if up { base - step } else { base + step };
                        if int {
                            v = if up { v + 1.0 } else { v - 1.0 };
                        }
                    }
                    Ask::Empty => {
                        // 仮定した値より内側へ (整数は次の整数、連続はその値まで)
                        let s = match (int, up) {
                            (true, false) => v + 1.0,
                            (true, true) => v - 1.0,
                            _ => v,
                        };
                        if up {
                            p.col_up[j] = s;
                        } else {
                            p.col_lo[j] = s;
                        }
                        moved = true;
                        if first < 0.0 {
                            first = t0.elapsed().as_secs_f64();
                        }
                        step *= 2.0;
                        v = if up { s - step } else { s + step };
                        if int {
                            // 整数は端そのものも調べる点なので、幅 w は「端から w 個の値」。反対の端に着く仮定は何も言わないので、その手前まで
                            v = if up { (v + 1.0).max(p.col_lo[j] + 1.0) } else { (v - 1.0).min(p.col_up[j] - 1.0) };
                            if if up { v > p.col_up[j] } else { v < p.col_lo[j] } {
                                break;
                            }
                        } else if if up { v <= p.col_lo[j] } else { v >= p.col_up[j] } {
                            // 反対の端まで進んだ: 端はその手前か、反対の端そのもの
                            let w = if up { p.col_lo[j] } else { p.col_up[j] };
                            open = if up { open.max(w) } else { open.min(w) };
                            v = 0.5 * (s + open);
                            step = 0.5 * (open - s).abs();
                            if step <= fine {
                                break;
                            }
                        }
                        if v.abs() > MAX_ABS {
                            break;
                        }
                    }
                }
            }
            if moved && !int {
                // 探して得た値をそのまま書くと、本当の端 (データの簡単な組み合わせ) からわずかに外れた境界が残り、後の求解が鈍る
                // (GENAUDIT: graphdraw-gemcutter は 0 と示せる所に −2.6e-5 を書くと 3 種とも解けなくなった)。
                // 締まった点と締まらなかった点の間の一番簡単な有理数 t を、すぐ内が矛盾し、すぐ外が矛盾しないと確かめて使う。
                // 書くのは証明した値だけ
                let sg = if up { -1.0 } else { 1.0 };
                let (mut lo, hi) = (sg * if up { p.col_up[j] } else { p.col_lo[j] }, sg * open);
                let mut end = None;
                let dbg = env_str!("ENOMOTO_MIP_ROWPROBE").is_some_and(|v| v.contains('d'));
                if dbg {
                    eprintln!("MIP: ROWPROBE end of {j}: between {lo} and {hi}");
                }
                if hi.is_finite() {
                    for _ in 0..8 {
                        if lo > hi {
                            break;
                        }
                        // 伝播だけで矛盾するなら、端は証明に使った行からちょうどに計算できる (許容を使わない)
                        let w = super::intprobe::end_from_rows(&p, &mut dom, j, !up, sg * lo).map(|w| sg * w).filter(|&w| w >= lo);
                        let t = w.unwrap_or_else(|| simplest(lo, hi));
                        if dbg {
                            eprintln!("MIP: ROWPROBE end of {j}: try {t} in [{lo}, {hi}] (from rows {})", w.is_some());
                        }
                        let (del, near) = (1e-6 * (1.0 + t.abs()), 1e-9 * (1.0 + t.abs()));
                        // 探索が要る矛盾は、t のすぐ内 (相対 1e-9) まで矛盾すると確かめ、確かめたその値を書く。t そのものを書くと、証明のない幅 1e-6 の
                        // 帯の最適解を捨てることがある (rpfuzz の型 4 で 600 問中 3 問)
                        let val = if w.is_some() { t } else { t - near };
                        if w.is_none() && lo < val {
                            match ask(&mut eng, &p, sg * val) {
                                Ask::Empty => lo = val,
                                _ => break,
                            }
                        }
                        if hi > t + del {
                            match ask(&mut eng, &p, sg * (t + del)) {
                                Ask::Empty => {
                                    lo = t + del;
                                    continue;
                                }
                                Ask::Open(_) => {}
                                Ask::Stop => break,
                            }
                        }
                        end = Some(val);
                        break;
                    }
                }
                exact += usize::from(end.is_some());
                // 決まらなければ、本当の端の近くを避けて、動いた量の 1/64 まで手前の簡単な値にする
                let t = sg * end.unwrap_or_else(|| simplest(lo - (lo - sg * s0) / 64.0, lo));
                if up {
                    p.col_up[j] = t.min(s0);
                } else {
                    p.col_lo[j] = t.max(s0);
                }
            }
            if moved {
                chit += 1;
                if verbose && (chit <= 12 || env_str!("ENOMOTO_MIP_ROWPROBE").is_some_and(|v| v.contains('d'))) {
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
            "MIP: ROWPROBE: {ncand} candidates ({nrow} row sides), {seen} tried, {hit} tightened (mean core {:.1}), {chit} columns tightened, {exact} exact ends, {fixed} columns fixed, {sat} reached a leaf, {weak} cores not confirmed, {conf} conflicts; LP {:.6} -> {:.6}{}; ticks LP {:.2e} probe {:.2e} ({:.2}s, first {first:.2}s), check {tkl:.2e}",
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

#[cfg(test)]
mod tests {
    #[test]
    fn simplest_rational_in_an_interval() {
        for (a, b, want) in [(0.4978, 0.5021, 0.5), (0.984375, 1.01, 1.0), (-0.1, 0.2, 0.0), (199.951, 200.3, 200.0), (1187.49, 1187.51, 1187.5), (-0.51, -0.49, -0.5), (0.33, 0.34, 1.0 / 3.0), (2.0, 2.0, 2.0)] {
            assert_eq!(super::simplest(a, b), want, "{a} {b}");
        }
        let v = super::simplest(0.123456, 0.1234561);
        assert!((0.123456..=0.1234561).contains(&v));
    }
}
