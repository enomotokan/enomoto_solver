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
//! - 前処理の中、最初の PRELCG の回の後 (`src/mip/mod.rs` の `presolve_mip_depth`)。足したら前処理をかけ直し、2 列の等式の置き換えで
//!   同値の列を消す。かけ直しの中では回さない。サブ MIP では使わない。再スタートの後の前処理でも回る (その時点の問題で正しい対だけを足す)。
//! - 続けるか (既定): 前処理のほかの仕事の手間の 1/2 までを倍々の窓に分け、窓に 1 対もなければやめる ([`Windows`])。
//!   試す順は、当たりの出た列の種類から ([`Order`])。この求解の前の呼び出しで 0 対なら回さない。手間は `ticks` の `PROP` に足す。
//! - 札に `f` を付けると、前の固定の上限: 行の要素・列の要素を見た回数の合計が `ENOMOTO_T_MIP_DFPROBE_WORK` (既定 200) × (非零の数 + 列) を
//!   `ENOMOTO_T_MIP_DFPROBE_WORKMIN` (既定 2e7)・`ENOMOTO_T_MIP_DFPROBE_WORKMAX` (既定 3e8) の間に収めた値を越えたら、probing の途中でも止める。上限の
//!   `ENOMOTO_T_MIP_DFPROBE_BARREN` (既定 0.1) の割合を使って 1 対もなければやめる。前処理の期限 ([`super::presolve_stop`]) でも止める。
//! - 連続列の境界は幅の 3 割以上締まるときだけ受け入れる (HiGHS の HighsDomain::adjustedUb / adjustedLb と同じ規則。札に `c` で前の形)。
//! - 行の活動は差分で直す ([`Dom::set`])。見送りの目安にだけ使い、行を締める・冗長と見る判断はその場で数え直す。
//! - 診断 `ENOMOTO_MIP_DFPROBE_CHECK=最適値`: 同値を 1 対足すたびに、足す前の問題と足した後の問題を小さな全列挙で解き比べる
//!   ([`check_small`]、0-1 列が 20 本以下で連続列のない問題だけ)。食い違えば `MIP: DFPROBE CHECK: MISMATCH` を出す。

use super::problem::MipProblem;

/// 札が入っているか
pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_DFPROBE").is_some_and(|v| v != "0" && v != "off")
}

thread_local! {
    /// この求解の前の呼び出しで足した対の数 ([`run`]、求解の始めに [`reset`] で消す)
    static LAST_ADDED: std::cell::Cell<Option<usize>> = const { std::cell::Cell::new(None) };
    /// 同値の行を足した後の前処理のかけ直しの中か (かけ直しの中では回さない)
    static IN_REDO: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// 求解の始め (`solve_problem_inner` の前処理の前) に、前の呼び出しの記録を消す
/// 連続列の締めを前の形 (わずかでも受け入れる) にする (札に `c`)
fn cont_all() -> bool {
    thread_local!(static C: bool = env_str!("ENOMOTO_MIP_DFPROBE").is_some_and(|v| v.contains('c')));
    C.with(|c| *c)
}

pub(crate) fn reset() {
    LAST_ADDED.with(|c| c.set(None));
}

/// 前処理のかけ直しの中か
pub(crate) fn in_redo() -> bool {
    IN_REDO.with(|c| c.get())
}

/// かけ直しの間だけ印を立てる
pub(crate) struct RedoGuard;
impl RedoGuard {
    pub(crate) fn new() -> Self {
        IN_REDO.with(|c| c.set(true));
        RedoGuard
    }
}
impl Drop for RedoGuard {
    fn drop(&mut self) {
        IN_REDO.with(|c| c.set(false));
    }
}

const TOL: f64 = 1e-9;

struct Dom {
    lo: Vec<f64>,
    up: Vec<f64>,
    /// 変えた列と前の値 (戻すため)
    trail: Vec<(usize, f64, f64)>,
    /// 行の活動の幅の差分更新: (下側の有限の和, 下側の無限の数, 上側の有限の和, 上側の無限の数)。
    /// 足し引きの誤差が残るので、行を締める判断・冗長の判断はその場で数え直した値で行い、ここは見送りの目安にだけ使う
    acts: Vec<(f64, u32, f64, u32)>,
    /// 変えた行の活動と前の値 (戻すときは差分でなく前の値に戻すので、誤差は 1 回の probing の中にしか溜まらない)
    atrail: Vec<(usize, (f64, u32, f64, u32))>,
}

/// 列 j が [l, u] にあるときの、係数 a の項の (下側, 上側)
fn contrib(a: f64, l: f64, u: f64) -> (f64, f64) {
    if a > 0.0 { (a * l, a * u) } else { (a * u, a * l) }
}

impl Dom {
    fn new(p: &MipProblem) -> Self {
        let mut d = Dom { lo: p.col_lo.clone(), up: p.col_up.clone(), trail: Vec::new(), acts: Vec::new(), atrail: Vec::new() };
        d.acts = (0..p.m).map(|i| act(&p.rows[i], &d)).map(|(a, b, c, e)| (a, b as u32, c, e as u32)).collect();
        d
    }
    /// 行を足したとき (根の箱で、軌跡が空のとき)
    fn push_row(&mut self, row: &[(usize, f64)]) {
        let (a, b, c, e) = act(row, self);
        self.acts.push((a, b as u32, c, e as u32));
    }
    /// 列 j の箱を [lo, up] にし、j の行の活動を差分で直す。`work` に列の長さを足す
    fn set(&mut self, p: &MipProblem, j: usize, lo: f64, up: f64, work: &mut u64) {
        let (ol, ou) = (self.lo[j], self.up[j]);
        self.trail.push((j, ol, ou));
        self.lo[j] = lo;
        self.up[j] = up;
        *work += 1 + p.cols[j].len() as u64;
        for &(i, a) in &p.cols[j] {
            let e = self.acts[i];
            self.atrail.push((i, e));
            let (o_lo, o_hi) = contrib(a, ol, ou);
            let (n_lo, n_hi) = contrib(a, lo, up);
            let (mut mn, mut mni, mut mx, mut mxi) = e;
            if o_lo.is_finite() { mn -= o_lo } else { mni -= 1 }
            if n_lo.is_finite() { mn += n_lo } else { mni += 1 }
            if o_hi.is_finite() { mx -= o_hi } else { mxi -= 1 }
            if n_hi.is_finite() { mx += n_hi } else { mxi += 1 }
            self.acts[i] = (mn, mni, mx, mxi);
        }
    }
    fn undo(&mut self, mark: usize, amark: usize) {
        while self.trail.len() > mark {
            let (j, l, u) = self.trail.pop().unwrap();
            self.lo[j] = l;
            self.up[j] = u;
        }
        while self.atrail.len() > amark {
            let (i, e) = self.atrail.pop().unwrap();
            self.acts[i] = e;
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

/// 行の側が箱の中でいつも満たされるか: (下限の側, 上限の側)。その場で数え直す
fn redundant(p: &MipProblem, i: usize, d: &Dom) -> (bool, bool) {
    let (mn, mni, mx, mxi) = act(&p.rows[i], d);
    let (lr, ur) = redundant_of(p, i, (mn, mni as u32, mx, mxi as u32), TOL);
    // 大きい右辺の行では、相対の許容が解の受け取りの幅を越える ([`super::rowdrop_tol`])
    let (l, u) = (p.row_lo[i], p.row_up[i]);
    let ok = |b: f64, a: f64, short: f64| b.is_infinite() || short <= 0.0 || {
        let mag: f64 = p.rows[i].iter().map(|&(j, c)| (c * d.lo[j]).abs().max((c * d.up[j]).abs())).filter(|v| v.is_finite()).sum();
        short <= super::rowdrop_tol(p, i, TOL * (1.0 + b.abs() + a.abs()), b.abs() + mag)
    };
    (lr && ok(l, mn, l - mn), ur && ok(u, mx, mx - u))
}

/// 活動の幅から冗長の判断 (`tol` は相対の遊び。差分の活動での目安には大きめの遊びを渡す)
fn redundant_of(p: &MipProblem, i: usize, (mn, mni, mx, mxi): (f64, u32, f64, u32), tol: f64) -> (bool, bool) {
    let (l, u) = (p.row_lo[i], p.row_up[i]);
    let lr = l == f64::NEG_INFINITY || (mni == 0 && mn >= l - tol * (1.0 + l.abs() + mn.abs()));
    let ur = u == f64::INFINITY || (mxi == 0 && mx <= u + tol * (1.0 + u.abs() + mx.abs()));
    (lr, ur)
}

/// 行の幅で伝播する。実行不能か、手間が `limit` を越えたら false。`work` に見た要素の数を足す
/// `span[i]`: 行 i の列ごとの |係数| × (上限 − 下限) の最大 (最初の箱で数える。箱は縮むだけなので上からの見積り)。
/// 行の余裕 (上限 − 下側の和、下側の和の上 − 下限) がこれ以上なら、その側ではどの列の境界も締まらない
fn spans(p: &MipProblem) -> Vec<f64> {
    (0..p.m).map(|i| p.rows[i].iter().map(|&(j, a)| a.abs() * (p.col_up[j] - p.col_lo[j])).fold(0.0f64, f64::max)).collect()
}

fn propagate(p: &MipProblem, d: &mut Dom, span: &[f64], queue: &mut Vec<usize>, inq: &mut [bool], work: &mut u64, limit: u64) -> bool {
    while let Some(i) = queue.pop() {
        inq[i] = false;
        // 手間の上限を越えたら途中でやめる (呼び手は work で見分ける)
        if *work > limit {
            for k in queue.drain(..) {
                inq[k] = false;
            }
            return false;
        }
        *work += 1;
        let (l, u) = (p.row_lo[i], p.row_up[i]);
        // 差分の活動で、どちらの側でも締まる見込みがなければ要素を見ない (余裕に誤差の分の遊びを持たせる)
        let slack = |mn: f64, mni: u32, mx: f64, mxi: u32| {
            let up_slack = if u.is_finite() && mni == 0 { u - mn } else if u.is_finite() && mni == 1 { 0.0 } else { f64::INFINITY };
            let lo_slack = if l.is_finite() && mxi == 0 { mx - l } else if l.is_finite() && mxi == 1 { 0.0 } else { f64::INFINITY };
            (up_slack, lo_slack)
        };
        {
            let (mn, mni, mx, mxi) = d.acts[i];
            let (us, ls) = slack(mn, mni, mx, mxi);
            let pad = 1e-6 * (1.0 + span[i]) + 1e-9 * (mn.abs() + mx.abs());
            if us >= span[i] + pad && ls >= span[i] + pad {
                continue;
            }
        }
        let row = &p.rows[i];
        *work += row.len() as u64;
        let (mn, mni, mx, mxi) = act(row, d);
        if (mni == 0 && mn > u + 1e-6 * (1.0 + u.abs())) || (mxi == 0 && mx < l - 1e-6 * (1.0 + l.abs())) {
            return false;
        }
        let (up_slack, lo_slack) = slack(mn, mni as u32, mx, mxi as u32);
        if up_slack >= span[i] && lo_slack >= span[i] {
            continue;
        }
        *work += row.len() as u64;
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
            let (tighter_l, tighter_u) = if p.is_int[j] || cont_all() {
                (nl > lj + 1e-7 * (1.0 + lj.abs()), nu < uj - 1e-7 * (1.0 + uj.abs()))
            } else {
                // 連続列は幅の 3 割以上締まるときだけ受け入れる (もとの側が無限なら受け入れる)。わずかな締めの行き来で
                // 伝播が長引くのを防ぐ (HiGHS (MIT) の HighsDomain::adjustedUb / adjustedLb と同じ規則)
                let acc = |old: f64, new: f64, other: f64| {
                    let imp = (new - old).abs();
                    !old.is_finite() || (imp > 1e-3 && imp / if other.is_finite() { (old - other).abs() } else { old.abs().max(new.abs()) } >= 0.3)
                };
                (nl > lj && acc(lj, nl, uj), nu < uj && acc(uj, nu, lj))
            };
            if tighter_l || tighter_u {
                let (nl, nu) = (if tighter_l { nl } else { lj }, if tighter_u { nu } else { uj });
                if nl > nu + 1e-6 * (1.0 + nu.abs()) {
                    return false;
                }
                let nu = nu.max(nl);
                d.set(p, j, nl, nu, work);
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

/// probing の作業用 (行の待ち行列の印と、冗長の印・ロックの上書き。毎回の写しを避ける)
struct Scratch {
    inq: Vec<bool>,
    red: crate::fixhash::HashMap<usize, (bool, bool)>,
    lk: crate::fixhash::HashMap<usize, (u32, u32)>,
}

/// x を v に置いた部分問題で、伝播と双対の固定を繰り返す。実行不能なら None、
/// 実行可能なら (決まった 0-1 列の値, 双対の固定で動かした列) を返す
fn probe(p: &MipProblem, d: &mut Dom, sc: &mut Scratch, span: &[f64], red0: &[(bool, bool)], lk0: &[(u32, u32)], x: usize, v: f64, work: &mut u64, limit: u64) -> Option<(Vec<(usize, f64)>, Vec<usize>)> {
    let mark = d.trail.len();
    let amark = d.atrail.len();
    *work += 1 + p.cols[x].len() as u64;
    sc.red.clear();
    sc.lk.clear();
    let mut queue: Vec<usize> = Vec::new();
    d.set(p, x, v, v, work);
    for &(k, _) in &p.cols[x] {
        if !sc.inq[k] {
            sc.inq[k] = true;
            queue.push(k);
        }
    }
    let mut touched_cols: Vec<usize> = Vec::new();
    let mut moved: Vec<usize> = Vec::new();
    let mut ok = true;
    let mut seen_upto = mark;
    for _ in 0..50 {
        if !propagate(p, d, span, &mut queue, &mut sc.inq, work, limit) {
            for i in queue.drain(..) {
                sc.inq[i] = false;
            }
            ok = false;
            break;
        }
        // 新しく変わった列の行で、冗長になった側を数え、その側のロックを外す
        let mut rows: Vec<usize> = Vec::new();
        for &(j, _, _) in &d.trail[seen_upto..] {
            *work += 1 + p.cols[j].len() as u64;
            for &(i, _) in &p.cols[j] {
                rows.push(i);
            }
        }
        seen_upto = d.trail.len();
        rows.sort_unstable();
        rows.dedup();
        *work += rows.len() as u64;
        for i in rows {
            let (lr0, ur0) = *sc.red.get(&i).unwrap_or(&red0[i]);
            if lr0 && ur0 {
                continue;
            }
            // 差分の活動で新しく冗長になりそうな行だけ、数え直して確かめる
            let (lq, uq) = redundant_of(p, i, d.acts[i], 1e-6);
            if !((lq && !lr0) || (uq && !ur0)) {
                continue;
            }
            let (lr, ur) = redundant(p, i, d);
            *work += p.rows[i].len() as u64;
            if (lr && !lr0) || (ur && !ur0) {
                for &(j, a) in p.rows[i].iter() {
                    let e = sc.lk.entry(j).or_insert(lk0[j]);
                    if ur && !ur0 {
                        if a > 0.0 { e.1 = e.1.saturating_sub(1) } else { e.0 = e.0.saturating_sub(1) }
                    }
                    if lr && !lr0 {
                        if a > 0.0 { e.0 = e.0.saturating_sub(1) } else { e.1 = e.1.saturating_sub(1) }
                    }
                    touched_cols.push(j);
                }
                *work += p.rows[i].len() as u64;
                sc.red.insert(i, (lr || lr0, ur || ur0));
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
            let l = sc.lk[&j];
            let to_lo = c >= 0.0 && l.0 == 0 && d.lo[j].is_finite();
            let to_up = !to_lo && c <= 0.0 && l.1 == 0 && d.up[j].is_finite();
            if to_lo || to_up {
                let b = if to_lo { d.lo[j] } else { d.up[j] };
                d.set(p, j, b, b, work);
                moved.push(j);
                for &(k, _) in &p.cols[j] {
                    if !sc.inq[k] {
                        sc.inq[k] = true;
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
        *work += (d.trail.len() - mark) as u64;
        for &(j, _, _) in &d.trail[mark..] {
            if j != x && seen.insert(j) && is_bin(p, j) && d.lo[j] == d.up[j] {
                v.push((j, d.lo[j]));
            }
        }
        v.sort_unstable_by_key(|t| t.0);
        (v, moved)
    });
    d.undo(mark, amark);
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
/// 含意はすべて今の問題の状態で正しいものだけを使う (古い情報で 2 対を当てない)。1 対 (x, y) を足したら、x か y を双対の固定で
/// 動かした probing の含意を捨てる。それ以外の含意は、新しい問題でもそのまま正しい: 新しい問題の最適値は前と同じなので、分岐の中の
/// 新しい問題の最適な解は前の問題でも最適で、その probing が動かすのは x・y 以外の列だけだから、動かした解も足した行を満たし、
/// 費用は増えない。伝播で決まった値は行が増えても正しい。足した行で変わるロックは x・y の分だけで、ほかの列の固定の判断は変わらない。
/// 捨てた含意の列は次の周回で調べ直す (`ENOMOTO_T_MIP_DFPROBE_PASSES`、既定 100 周まで)。
pub(crate) fn run(p: &mut MipProblem, verbose: bool) -> usize {
    use crate::fixhash::HashMap;
    // この求解の前の呼び出し (前処理の中の後の段・再スタートの後の前処理) で 1 対もなければ回さない (伸びている間だけ続ける)
    if LAST_ADDED.with(|c| c.get()) == Some(0) {
        if verbose {
            eprintln!("MIP: DFPROBE: skipped (no pairs in the previous call)");
        }
        return 0;
    }
    let t0 = std::time::Instant::now();
    let check = env_str!("ENOMOTO_MIP_DFPROBE_CHECK").is_some();
    // 手間の上限: 規模に比例 (`ENOMOTO_T_MIP_DFPROBE_WORK` × (非零 + 列)) を下限 `..._WORKMIN` と上限 `..._WORKMAX` の間に収める。
    // 上限の `ENOMOTO_T_MIP_DFPROBE_BARREN` の割合を使っても 1 対も見つからなければやめる (働かない問題で払う手間を抑える)
    let budget = ((tunable!("ENOMOTO_T_MIP_DFPROBE_WORK", 200.0, f64) * (p.nnz + p.n) as f64)
        .max(tunable!("ENOMOTO_T_MIP_DFPROBE_WORKMIN", 2e7, f64))
        .min(tunable!("ENOMOTO_T_MIP_DFPROBE_WORKMAX", 3e8, f64))) as u64;
    let barren = (tunable!("ENOMOTO_T_MIP_DFPROBE_BARREN", 0.1, f64) * budget as f64) as u64;
    let max_pass = tunable!("ENOMOTO_T_MIP_DFPROBE_PASSES", 100usize, usize);
    // 既定 (札に `f` がない): 窓ごとに成果 ÷ 手間を見て続けるか決める ([`Windows`])。`f` は上の固定の上限 (前の形)
    let fixed = env_str!("ENOMOTO_MIP_DFPROBE").is_some_and(|v| v.contains('f'));
    let trace = env_str!("ENOMOTO_MIP_DFPROBE").is_some_and(|v| v.contains('t'));
    let mut win = Windows::new(p, fixed, budget);
    let mut work = 0u64;
    let mut ticked = 0u64;
    let mut d = Dom::new(p);
    work += p.nnz as u64;
    let bins: Vec<usize> = (0..p.n).filter(|&j| is_bin(p, j)).collect();
    // 試す順: 列の種類 (列の長さ, 費用の符号) ごとに、当たり (同値を見つけた probing) の割合の高い種類から
    let mut order = Order::new(p, &bins);
    let mut red: Vec<(bool, bool)> = (0..p.m).map(|i| redundant(p, i, &d)).collect();
    let mut lk: Vec<(u32, u32)> = (0..p.n).map(|j| locks_of(p, &d, j, &red)).collect();
    let mut done = vec![false; p.n];
    let (mut added, mut probed, mut stopped, mut passes) = (0usize, 0usize, false, 0usize);
    // (列, 値) -> (その分岐で決まった 0-1 列の値, 双対の固定で動かした列)
    let mut imp: HashMap<(usize, u8), (HashMap<usize, f64>, Vec<usize>)> = HashMap::default();
    // 列 -> その列の値を決めた probing の (列, 値) (捨てた含意を指すこともある。引くときに imp で確かめる)
    let mut rev: HashMap<usize, Vec<(usize, u8)>> = HashMap::default();
    let mut span = spans(p);
    let mut sc = Scratch { inq: vec![false; p.m], red: HashMap::default(), lk: HashMap::default() };
    // 支度 (活動・ロック・冗長の印) の手間は窓に数えない (窓は probing の手間)
    win.begin(work);
    'outer: while passes < max_pass {
        passes += 1;
        let mut any = false;
        order.start_pass();
        while let Some((x, cls)) = order.next(&mut work) {
            if done[x] {
                continue;
            }
            if !(imp.contains_key(&(x, 0)) && imp.contains_key(&(x, 1))) {
                // 窓の終わりなら続けるかを決める。probing が窓の終わりで途中でやめたら、続けるときは同じ列を試し直す
                let (r0, r1) = loop {
                    crate::ticks::add(crate::ticks::PROP, work - ticked);
                    ticked = work;
                    if (fixed && added == 0 && work > barren) || (probed % 32 == 0 && super::presolve_stop()) || !win.go_on(work) {
                        stopped = true;
                        break 'outer;
                    }
                    let lim = win.limit();
                    probed += 1;
                    let r0 = probe(p, &mut d, &mut sc, &span, &red, &lk, x, 0.0, &mut work, lim);
                    let r1 = probe(p, &mut d, &mut sc, &span, &red, &lk, x, 1.0, &mut work, lim);
                    if work <= lim {
                        break (r0, r1);
                    }
                    // 途中でやめた probing の結果は使わない
                    probed -= 1;
                };
                order.probed(cls);
                let (Some(a0), Some(a1)) = (r0, r1) else { continue };
                for (v, (a, mv)) in [(0u8, a0), (1u8, a1)] {
                    for &(y, _) in &a {
                        rev.entry(y).or_default().push((x, v));
                    }
                    imp.insert((x, v), (a.into_iter().collect(), mv));
                }
            }
            let get = |a: usize, va: u8, b: usize| imp.get(&(a, va)).and_then(|m| m.0.get(&b)).copied();
            // 候補: x の分岐で値の決まった列と、x の値を決めた probing の列
            let mut cand: Vec<usize> = imp[&(x, 0)].0.keys().chain(imp[&(x, 1)].0.keys()).copied().collect();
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
            sc.inq.push(false);
            span.push(2.0);
            added += 1;
            win.gain += 1;
            if trace {
                // 当たりの位置 (続け方を決める材料、札に `t`)
                eprintln!("MIP: DFPROBE T: pair {added} at probe {probed} work {work} class {cls} secs {:.3}", t0.elapsed().as_secs_f64());
            }
            order.hit(cls);
            any = true;
            // 残す側は番号の小さい方、もう一方は以後調べない
            done[b] = true;
            // 足した行でロックと冗長の印を数え直し、x か y を動かした probing の含意を捨てる
            d.push_row(&p.rows[ri]);
            red.push(redundant(p, ri, &d));
            for j in [x, y] {
                lk[j] = locks_of(p, &d, j, &red);
            }
            imp.retain(|_, e| !e.1.contains(&x) && !e.1.contains(&y));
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
            "MIP: DFPROBE: probed {probed} times ({} binaries, {passes} passes), added {added} equivalence rows{} (work {:.3e} of {:.3e}, {:.2}s); {}",
            bins.len(),
            if stopped { ", stopped by the work limit" } else { "" },
            work as f64,
            win.limit() as f64,
            t0.elapsed().as_secs_f64(),
            win.describe(),
        );
    }
    crate::ticks::add(crate::ticks::PROP, work - ticked);
    LAST_ADDED.with(|c| c.set(Some(added)));
    added
}

/// 続けるかの判断 (既定)。前処理のほかの段と同じ物差しに乗せる: 手間は見た要素の数 × 伝播の手間の重み (`ticks` の `PROP`、
/// この手間は `ticks` にも足す)、比べる相手は前処理のほかの仕事の (成果, ticks) ([`super::prelcg::other_eff`])。
/// - 使ってよい手間の全体は、それまでの前処理のほかの仕事の ticks の 1/2 (PRELCG の `B` の最初の取り分と同じ)。
/// - それを倍々の窓 (1/8, 1/4, 1/2 の残り) に分け、窓を使い切ったとき、その窓で 1 対もなければやめる (伸びている間だけ続ける)。
///   成果 ÷ 手間を前処理のほかの仕事の平均と比べる形は、どの問題でも DFPROBE の方が 1〜2 桁低く、最初の窓で必ずやめていた
///   (analysis/lbgap3_20261228 の README 5.11)。当たりの位置を見ると、対の出る問題は最初の 1/8 の中で出始める
/// - 全体の下限は手間 `ENOMOTO_T_MIP_DFPROBE_FLOOR` (既定 1e7、1 秒の 1/10 ほど)、下限で決まるときは窓 1 つ (前処理のほかの仕事が
///   小さい問題で、最初の対まで届かずに終わらないように。mod011 は 96 本中 49 本目の probing (手間 3.6e5) で最初の対が出る)。
///   下限を規模 (非零 + 列) に比べると大きな問題で下限が効いてしまう (100 × で supportcase19 が 5 秒、README 5.11)。
struct Windows {
    fixed: bool,
    budget: u64,
    /// 手間 1 つの ticks
    wt: f64,
    /// 前処理のほかの仕事の (成果, ticks)
    other: Option<(f64, f64)>,
    /// 使ってよい手間の全体
    total: u64,
    start: u64,
    len: u64,
    /// この窓で足した対の数
    gain: usize,
    windows: usize,
    /// 最後に閉じた窓の (対, 手間)
    last: Option<(usize, u64)>,
}

impl Windows {
    fn new(p: &MipProblem, fixed: bool, budget: u64) -> Self {
        let wt = crate::ticks::weights()[crate::ticks::PROP];
        let other = super::prelcg::other_eff(p);
        let floor = tunable!("ENOMOTO_T_MIP_DFPROBE_FLOOR", 1e7, f64);
        // 全体の上限の割合 `ENOMOTO_T_MIP_DFPROBE_SHARE` (既定 0.5)。最初の窓は割合によらず 0.5 / 8 (上限をゆるめた腕の比べのため)
        let o = other.map_or(0.0, |o| o.1) / wt;
        let half = 0.5 * o;
        let total = (tunable!("ENOMOTO_T_MIP_DFPROBE_SHARE", 0.5, f64) * o).max(floor) as u64;
        // 下限で決まる (前処理のほかの仕事が小さい) ときは窓 1 つ
        let len = if fixed { budget } else if half < floor { floor as u64 } else { (half / 8.0) as u64 };
        Windows { fixed, budget, wt, other, total, start: 0, len, gain: 0, windows: 1, last: None }
    }
    /// 前処理のほかの仕事の成果 ÷ ticks
    fn e_ref(&self) -> f64 {
        self.other.filter(|o| o.1 > 0.0).map_or(0.0, |o| o.0 / o.1)
    }
    /// probing を始める (窓と全体を、ここまでの手間の後に置く)
    fn begin(&mut self, work: u64) {
        if !self.fixed {
            self.start = work;
            self.total = self.total.saturating_add(work);
        }
    }
    /// 今の窓の終わり (この手間を越えたら probing を途中でやめる)
    fn limit(&self) -> u64 {
        if self.fixed { self.budget } else { self.start.saturating_add(self.len).min(self.total) }
    }
    /// 続けるか。窓を使い切っていれば、続けるときは次の窓を開ける
    fn go_on(&mut self, work: u64) -> bool {
        if work < self.limit() {
            return true;
        }
        if self.fixed {
            return false;
        }
        let used = work - self.start;
        self.last = Some((self.gain, used));
        if self.gain == 0 || work >= self.total {
            return false;
        }
        self.start = work;
        self.len = self.len.saturating_mul(2);
        self.gain = 0;
        self.windows += 1;
        true
    }
    fn describe(&self) -> String {
        if self.fixed {
            return "fixed limit".to_string();
        }
        let (g, u) = self.last.unwrap_or((self.gain, 0));
        format!(
            "windows {}, last closed window {} pairs in {:.3e} ticks, other presolve {} ({:.3e} per tick)",
            self.windows,
            g,
            u as f64 * self.wt,
            self.other.map_or("unknown".to_string(), |o| format!("gain {:.1} in {:.3e} ticks", o.0, o.1)),
            self.e_ref()
        )
    }
}

/// 試す順 (既定): 0-1 列を種類 (列の長さ, 費用の符号) に分け、当たり (その列の probing で同値を見つけた) の割合
/// (当たり + 1/2) / (probing + 1) の高い種類の列から試す (同じなら番号の小さい種類、種類の中は列の番号の順)。
/// 当たりの出ない種類は試すほど後ろに回る。周回ごとに全部の列を 1 度ずつ出す
struct Order {
    classes: Vec<Vec<usize>>,
    /// 種類ごとの (probing, 当たり)
    stat: Vec<(u64, u64)>,
    pos: Vec<usize>,
    heap: std::collections::BinaryHeap<Score>,
}

#[derive(PartialEq, Eq)]
struct Score {
    hits: u64,
    probes: u64,
    cls: usize,
}

impl Ord for Score {
    fn cmp(&self, o: &Self) -> std::cmp::Ordering {
        // (2 当たり + 1) / (probing + 1) を掛け算で比べる。同じなら番号の小さい種類を先に
        let a = (2 * self.hits + 1) as u128 * (o.probes + 1) as u128;
        let b = (2 * o.hits + 1) as u128 * (self.probes + 1) as u128;
        a.cmp(&b).then(o.cls.cmp(&self.cls))
    }
}
impl PartialOrd for Score {
    fn partial_cmp(&self, o: &Self) -> Option<std::cmp::Ordering> {
        Some(self.cmp(o))
    }
}

impl Order {
    fn new(p: &MipProblem, bins: &[usize]) -> Self {
        let mut idx: crate::fixhash::HashMap<(usize, i8), usize> = crate::fixhash::HashMap::default();
        let mut classes: Vec<Vec<usize>> = Vec::new();
        for &j in bins {
            let c = p.cost[j];
            let key = (p.cols[j].len(), if c > 0.0 { 1 } else if c < 0.0 { -1 } else { 0 });
            let k = *idx.entry(key).or_insert_with(|| {
                classes.push(Vec::new());
                classes.len() - 1
            });
            classes[k].push(j);
        }
        let n = classes.len();
        Order { classes, stat: vec![(0, 0); n], pos: vec![0; n], heap: std::collections::BinaryHeap::new() }
    }
    fn start_pass(&mut self) {
        self.pos.iter_mut().for_each(|p| *p = 0);
        self.heap = (0..self.classes.len()).map(|c| Score { hits: self.stat[c].1, probes: self.stat[c].0, cls: c }).collect();
    }
    /// 次の列と種類
    fn next(&mut self, work: &mut u64) -> Option<(usize, usize)> {
        // 値の古い札 (後で種類の値が変わった) は捨てる。種類ごとに今の値の札がちょうど 1 枚ある
        let c = loop {
            let top = self.heap.pop()?;
            *work += 1 + self.heap.len().max(1).ilog2() as u64;
            let c = top.cls;
            if (top.probes, top.hits) == self.stat[c] && self.pos[c] < self.classes[c].len() {
                break c;
            }
        };
        let x = self.classes[c][self.pos[c]];
        self.pos[c] += 1;
        if self.pos[c] < self.classes[c].len() {
            self.heap.push(Score { hits: self.stat[c].1, probes: self.stat[c].0, cls: c });
        }
        Some((x, c))
    }
    /// 種類 c の列を probing した (次に出すときの順に効かせるため、山の中の種類の値を直す)
    fn probed(&mut self, c: usize) {
        self.stat[c].0 += 1;
        self.refresh(c);
    }
    fn hit(&mut self, c: usize) {
        self.stat[c].1 += 1;
        self.refresh(c);
    }
    fn refresh(&mut self, c: usize) {
        // 今の値の札を足す (前の札は next で捨てる)
        if self.pos[c] < self.classes[c].len() {
            self.heap.push(Score { hits: self.stat[c].1, probes: self.stat[c].0, cls: c });
        }
    }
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
