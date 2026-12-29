//! 試作 `ENOMOTO_MIP_FLOWSPLIT` (既定オフ、analysis/reform_20261229/1_flowsplit): 流れを行き先 (納期・品種) ごとに分けた書き換えの、元の列だけのカット。
//!
//! - 網 ([`nets`]): 行の集まりで、行を倍して、どの列も中で高々 2 回、2 回なら逆の符号で同じ大きさで出るもの。列は下限を 0 にずらす。
//!   行 i は節点で `Σ 入る流れ − Σ 出る流れ = d_i`。不等式の行は、外とつながる枝が 1 本ある等式とみなす。1 回だけ出る列は網の外とつながる枝。
//! - 切り替え ([`switches`]): `Σ_a c_a φ_a ≤ Σ_q M_q y_q + r` (y_q ≥ 0 は整数、M_q > 0、r ≥ 0)。
//! - 書き換え: d_k > 0 の節点 k ごとに、枝 a の流れのうち k に着く分 f_ak ≥ 0 と、出どころ i から出る分 g_ik ≥ 0 を足す。
//!   1. 節点ごとのつり合い (k で d_k が消える)、2. `Σ_k f_ak ≤ φ_a`、`Σ_k g_ik ≤ −d_i`、
//!   3. どの道も高々 1 本しか通らない枝の組 G (同じ節点から出る・同じ節点に入る・逆向きの対) で `Σ_{a∈G} c_a f_ak ≤ Σ_q min(M_q, D) y_q + min(r, D)`、D = d_k max c_a。
//! - 妥当性: φ ≥ 0 を道と輪に分け、k に着く道の量を f にする。1・2 は道ごとに成り立つ。3 は、左辺 ≤ Σ c φ ≤ Σ M y + r と、左辺 ≤ D (道は G を高々 1 回通る) の両方が成り立ち、
//!   y が 0 以上の整数なら min(Σ M y + r, D) ≤ Σ min(M_q, D) y_q + min(r, D) なので従う。元の列の値は変えないので、整数解を 1 つも失わない。
//! - 深さ T: 行き先から枝 T 本までだけ分け、その先の節点は自由な出どころとみなす (つり合いの行を落とすだけなので正しい)。
//! - 列は増やさない: 今の根の LP に書き換えを足した LP を、今の基底から双対単体法で解き、足した行を双対の値で網ごとに足し合わせて f・g を消す。
//!   双対がどんな値でも (途中で止めても) 正しい: 向きに合わない符号の行は 0 にし、f の係数に残った正の誤差は f_ak ≤ d_k の分を右辺から引く。
//! - 呼ぶ所: 根のカットのループの外だけ (既定は後に 1 回。`Solver::flowsplit_run`)。ループの中で足すと、目的とほぼ平行なカットのために LP の解が平らな面に乗り、ほかのカットが進まなくなる。
//! - 手間: それまでの求解の手間 × w を越えない。w は 1 から始め、深さを 1 つ終えるか手間が尽きるごとに、手間あたりの下界の伸びが根のカットのループの後半より大きければ倍にして続ける。
//!   そうでなければ、終えた深さなら w を 1 以下に戻して半分にし、途中で尽きたならそこで終わる。LP を解き終えても根の下界から少しも伸びていなければ、すぐ終わる。
//!   1 つの LP を続けるのは、速さが前の回より落ちるまで。途中の伸びは双対単体法の目的値 (最後まで解けば射影したカットで得られる下界) で見る。深さは倍々に広げ、大きさが変わらなくなったら終わる。時計は手間の数えだけなので、走るたびに同じになる。
//! - 向き: 行き先ごと (sign = 1) と出どころごと (sign = −1) を別々に進める。
//!
//! 文字: `b` = 根のカットのループの前にだけ、`c` = 前と後の両方で足し、後で伸びたらループへ戻す (なければ後にだけ)、`v` = 経過を出す、`s` = 足すカットを、今の点を切る形 ([`Sep`]) にする (前・後のどちらでも)、`a` = `c` の前の側をやめて後にだけ足し、伸びたらループへ戻す、`r` = 根のカットのループの中で、点を切る形を候補に出し、ほかのカットと同じ選びにかける ([`Sep::due`])、`p` = 根の双対を行き先の組に分けて別々のカットにする ([`split`])、`e` = 足した後の下界を出して求解を終える (測り用)。

use super::cuts::RawCut;
use super::lp::{Basis, LpStatus, SolveLimits, VarStatus};
use super::problem::MipProblem;
use crate::fixhash::{HashMap, HashSet};
use crate::simplex::mip_lp::TwoStageLp;
use crate::ticks;
use std::time::Instant;

const INF: f64 = f64::INFINITY;
const NONE: u32 = u32::MAX;

fn letters() -> &'static str {
    match env_str!("ENOMOTO_MIP_FLOWSPLIT") {
        None | Some("" | "0" | "off") => "",
        Some(v) => v,
    }
}

thread_local! {
    /// 根のカットのループの周ごとの (下界, 時計)
    static HISTORY: std::cell::RefCell<Vec<(f64, f64)>> = const { std::cell::RefCell::new(Vec::new()) };
}

pub(super) fn note(obj: f64) {
    HISTORY.with(|h| h.borrow_mut().push((obj, ticks::total())));
}

/// 控えを取り出して空にする
pub(super) fn history() -> Vec<(f64, f64)> {
    HISTORY.with(|h| h.take())
}

/// 根のカットのループの中の候補の出どころの印
pub(super) const SUB: u8 = 204;

/// 根のカットのループの中で、ほかのカットと同じ候補として出すか
pub(super) fn in_loop() -> bool {
    letters().contains('r')
}

/// 根のカットのループの前に足すか
pub(super) fn before() -> bool {
    letters().contains(['b', 'c']) && !letters().contains('a')
}

/// 根のカットのループの後に足すか
pub(super) fn after() -> bool {
    on() && !letters().contains(['b', 'r'])
}

/// 後で伸びたら、根のカットのループへ戻すか
pub(super) fn back() -> bool {
    letters().contains('c')
}

pub(super) fn measure_only() -> bool {
    letters().contains('e')
}

/// 今の点を切る向きの双対から作るか ([`Sep`])
pub(super) fn point() -> bool {
    letters().contains('s')
}

pub(super) fn on() -> bool {
    !letters().is_empty()
}

/// 枝: 列、入る節点、出る節点 (網の中の番号、`NONE` は外)、x の 1 単位の流れ
#[derive(Clone, Copy, Debug)]
struct Arc {
    j: usize,
    h: u32,
    t: u32,
    u: f64,
}

#[derive(Debug, Default)]
struct Net {
    /// 節点 (行の番号) と倍率
    nodes: Vec<(usize, f64)>,
    arcs: Vec<Arc>,
    /// 節点の需要 (入る − 出る)
    d: Vec<f64>,
    /// 不等式の行から: 外から自由に入る・外へ自由に出る
    free_in: Vec<bool>,
    free_out: Vec<bool>,
}

/// 切り替え 1 本: 列の側 (列, c > 0)、整数の側 (列, 裏返しか, M > 0)、r ≥ 0
#[derive(Debug)]
struct Switch {
    x: Vec<(usize, f64)>,
    y: Vec<(usize, bool, f64)>,
    r: f64,
}

/// 網を探す。行を 1 本ずつ種にして、枝でつながる行を足していく。3 行以上に出る列 (部品の展開) では、使った行も別の網でもう一度使う
fn nets(p: &MipProblem) -> Vec<Net> {
    // 不等式の行は、需要の形 (下限をずらした後で `Σ ± x ≥ d > 0`) だけを節点にする。容量・切り替え・詰め込みの行 (0 で満たされる側) を入れると、
    // 切り替えの行を節点に取り込んで網が重なる (節点にしないのは行を落とすだけなので正しい)
    let ok: Vec<bool> = (0..p.m)
        .map(|i| {
            let (lo, up) = (p.row_lo[i], p.row_up[i]);
            if p.rows[i].len() < 2 || p.rows[i].iter().any(|&(j, _)| !p.col_lo[j].is_finite()) {
                return false;
            }
            let s: f64 = p.rows[i].iter().map(|&(j, a)| a * p.col_lo[j]).sum();
            (lo == up && lo.is_finite()) || (lo.is_finite() && !up.is_finite() && lo - s > 0.0) || (up.is_finite() && !lo.is_finite() && up - s < 0.0)
        })
        .collect();
    let mut done = vec![false; p.m];
    let mut out = Vec::new();
    for r0 in 0..p.m {
        if !ok[r0] || done[r0] || ticks::over() {
            continue;
        }
        let mut ent: HashMap<usize, [(u32, f64); 2]> = HashMap::default();
        let mut nt = Net::default();
        let mut inn: HashSet<usize> = HashSet::default();
        let mut bad: HashSet<usize> = HashSet::default();
        let add = |i: usize, f: f64, nt: &mut Net, ent: &mut HashMap<usize, [(u32, f64); 2]>| {
            let v = nt.nodes.len() as u32;
            nt.nodes.push((i, f));
            for &(j, a) in &p.rows[i] {
                ent.entry(j).and_modify(|e| e[1] = (v, f * a)).or_insert([(v, f * a), (NONE, 0.0)]);
            }
        };
        add(r0, 1.0, &mut nt, &mut ent);
        inn.insert(r0);
        let mut q = 0;
        while q < nt.nodes.len() {
            let (i, fi) = nt.nodes[q];
            q += 1;
            for &(j, _) in &p.rows[i] {
                if ent[&j][1].0 != NONE {
                    continue;
                }
                // 足せる行のうち、倍率の符号が同じもの、番号の小さいものを先に
                let mut best: Option<(bool, usize, f64)> = None;
                for &(k, _) in &p.cols[j] {
                    if !ok[k] || inn.contains(&k) || bad.contains(&k) {
                        continue;
                    }
                    let mut f: Option<f64> = None;
                    let mut fit = true;
                    ticks::add(ticks::SEP, p.rows[k].len() as u64);
                    for &(l, a) in &p.rows[k] {
                        if let Some(e) = ent.get(&l) {
                            let g = -e[0].1 / a;
                            if e[1].0 != NONE || f.is_some_and(|f| f != g) || g * a != -e[0].1 {
                                fit = false;
                                break;
                            }
                            f = Some(g);
                        }
                    }
                    match f {
                        Some(f) if fit => {
                            let c = (f * fi < 0.0, k, f);
                            if best.is_none_or(|b| (c.0, c.1) < (b.0, b.1)) {
                                best = Some(c);
                            }
                        }
                        _ => {
                            bad.insert(k);
                        }
                    }
                }
                if let Some((_, k, f)) = best {
                    add(k, f, &mut nt, &mut ent);
                    inn.insert(k);
                }
            }
        }
        for &(i, f) in &nt.nodes {
            done[i] = true;
            let (lo, up) = (p.row_lo[i], p.row_up[i]);
            let b = if lo.is_finite() { lo } else { up };
            nt.d.push(f * (b - p.rows[i].iter().map(|&(j, a)| a * p.col_lo[j]).sum::<f64>()));
            // 行 ≥ lo: 余りは外へ出る (倍率が負なら外から入る)
            nt.free_out.push(lo != up && (lo.is_finite() == (f > 0.0)));
            nt.free_in.push(lo != up && (lo.is_finite() != (f > 0.0)));
        }
        let mut arcs: Vec<Arc> = ent
            .iter()
            .map(|(&j, e)| {
                let (mut h, mut t) = (NONE, NONE);
                for &(v, a) in e.iter().filter(|e| e.0 != NONE) {
                    if a > 0.0 { h = v } else { t = v }
                }
                Arc { j, h, t, u: e[0].1.abs() }
            })
            .collect();
        arcs.sort_unstable_by_key(|a| a.j);
        nt.arcs = arcs;
        out.push(nt);
    }
    out
}

/// 切り替えの行を集める。`x ≤ M y'` の y' が連続なら、`y' ≤ N u` の行を代入して整数列までたどる
fn switches(p: &MipProblem, inarc: &[bool]) -> Vec<Switch> {
    let mut out: Vec<Switch> = Vec::new();
    // 連続列どうしの x c ≤ M y
    let mut two: std::collections::BTreeMap<usize, Vec<(usize, f64)>> = Default::default();
    for i in 0..p.m {
        let row = &p.rows[i];
        if row.len() < 2 {
            continue;
        }
        for (s, b) in [(1.0, p.row_up[i]), (-1.0, -p.row_lo[i])] {
            if !b.is_finite() {
                continue;
            }
            let (mut r, mut x, mut y, mut pos, mut ok) = (b, Vec::new(), Vec::new(), Vec::new(), true);
            for &(j, a) in row {
                let (a, lo, up) = (s * a, p.col_lo[j], p.col_up[j]);
                if a < 0.0 {
                    if lo == 0.0 && (p.is_int[j] || row.len() == 2) {
                        y.push((j, false, -a));
                    } else if up.is_finite() {
                        r -= a * up;
                    } else {
                        ok = false;
                        break;
                    }
                } else if !lo.is_finite() {
                    ok = false;
                    break;
                } else {
                    r -= a * lo;
                    if p.is_int[j] && !inarc[j] && lo == 0.0 && up.is_finite() { pos.push((a * up, j, a)) } else { x.push((j, a)) }
                }
            }
            if !ok || !(r >= 0.0) {
                continue;
            }
            pos.sort_unstable_by(|a, b| b.0.total_cmp(&a.0).then(a.1.cmp(&b.1)));
            for (t, j, a) in pos {
                if r - t >= 0.0 {
                    r -= t;
                    y.push((j, true, a));
                }
            }
            if x.is_empty() || y.is_empty() {
                continue;
            }
            if row.len() == 2 && !p.is_int[y[0].0] {
                if r == 0.0 {
                    two.entry(x[0].0).or_default().push((y[0].0, y[0].2 / x[0].1));
                }
            } else {
                out.push(Switch { x, y, r });
            }
        }
    }
    if !two.is_empty() {
        let mut by: HashMap<usize, Vec<usize>> = HashMap::default();
        for (k, s) in out.iter().enumerate().filter(|s| s.1.x.len() == 1) {
            by.entry(s.x[0].0).or_default().push(k);
        }
        for &j0 in two.keys() {
            let mut seen: HashSet<usize> = HashSet::default();
            seen.insert(j0);
            let mut st = vec![(j0, 1.0)];
            while let Some((j, m)) = st.pop() {
                for &(y, q) in two.get(&j).map_or(&[][..], |v| v) {
                    if !seen.insert(y) {
                        continue;
                    }
                    for &k in by.get(&y).map_or(&[][..], |v| v) {
                        // x ≤ m q y、c y ≤ Σ M z + r
                        let e = m * q / out[k].x[0].1;
                        let s = Switch { x: vec![(j0, 1.0)], y: out[k].y.iter().map(|&(z, c, v)| (z, c, v * e)).collect(), r: out[k].r * e };
                        out.push(s);
                    }
                    st.push((y, m * q));
                }
            }
        }
    }
    out
}

/// 1 つの向きの網の用意
#[derive(Clone)]
struct Side {
    net: usize,
    d: Vec<f64>,
    arcs: Vec<Arc>,
    into: Vec<Vec<u32>>,
    reach: Vec<bool>,
    src: Vec<bool>,
    /// 切り替えの組: (枝, c / u)、整数の側、r
    grp: Vec<(Vec<(u32, f64)>, Vec<(usize, bool, f64)>, f64)>,
    ing: Vec<Vec<u32>>,
}

fn side(p: &MipProblem, nets: &[Net], k: usize, sw: &[Switch], sw_of: &[Vec<u32>], sign: f64) -> Side {
    let nt = &nets[k];
    let d: Vec<f64> = nt.d.iter().map(|v| sign * v).collect();
    let arcs: Vec<Arc> = nt.arcs.iter().map(|a| if sign > 0.0 { *a } else { Arc { h: a.t, t: a.h, ..*a } }).collect();
    let src: Vec<bool> = (if sign > 0.0 { &nt.free_in } else { &nt.free_out }).clone();
    let m = d.len();
    let (mut into, mut outof) = (vec![Vec::new(); m], vec![Vec::new(); m]);
    let mut at: HashMap<usize, u32> = HashMap::default();
    for (e, a) in arcs.iter().enumerate() {
        at.insert(a.j, e as u32);
        if a.h != NONE {
            into[a.h as usize].push(e as u32);
        }
        if a.t != NONE {
            outof[a.t as usize].push(e as u32);
        }
    }
    let mut reach: Vec<bool> = (0..m).map(|i| d[i] < 0.0 || src[i]).collect();
    for a in arcs.iter().filter(|a| a.t == NONE && a.h != NONE) {
        reach[a.h as usize] = true;
    }
    let mut st: Vec<usize> = (0..m).filter(|&i| reach[i]).collect();
    while let Some(i) = st.pop() {
        for &e in &outof[i] {
            let h = arcs[e as usize].h;
            if h != NONE && !reach[h as usize] {
                reach[h as usize] = true;
                st.push(h as usize);
            }
        }
    }
    let mut grp = Vec::new();
    let mut sws: Vec<u32> = arcs.iter().flat_map(|a| sw_of[a.j].iter().copied()).collect();
    sws.sort_unstable();
    sws.dedup();
    for s in sws {
        let s = &sw[s as usize];
        let mut rest: Vec<(u32, f64)> = s.x.iter().filter_map(|&(j, c)| at.get(&j).filter(|&&e| arcs[e as usize].h != NONE).map(|&e| (e, c / arcs[e as usize].u))).collect();
        ticks::add(ticks::SEP, s.x.len() as u64);
        while !rest.is_empty() {
            // どの道も高々 1 本しか通らない組で、一番大きいものから取る
            let mut cnt: std::collections::BTreeMap<(u8, u32, u32), usize> = Default::default();
            let keys = |a: &Arc| {
                let mut v = vec![(1u8, a.h, 0u32)];
                if a.t != NONE {
                    v.push((0, a.t, 0));
                    v.push((2, a.h.min(a.t), a.h.max(a.t)));
                }
                v
            };
            for &(e, _) in &rest {
                for k in keys(&arcs[e as usize]) {
                    *cnt.entry(k).or_default() += 1;
                }
            }
            let (&best, _) = cnt.iter().max_by_key(|(k, v)| (**v, std::cmp::Reverse(**k))).unwrap();
            let (g, r): (Vec<_>, Vec<_>) = rest.into_iter().partition(|&(e, _)| keys(&arcs[e as usize]).contains(&best));
            grp.push((g, s.y.clone(), s.r));
            rest = r;
        }
    }
    for (e, a) in arcs.iter().enumerate() {
        if a.h != NONE && p.is_int[a.j] && p.col_lo[a.j] == 0.0 {
            grp.push((vec![(e as u32, 1.0)], vec![(a.j, false, a.u)], 0.0));
        }
    }
    let mut ing = vec![Vec::new(); arcs.len()];
    for (q, g) in grp.iter().enumerate() {
        for &(e, _) in &g.0 {
            ing[e as usize].push(q as u32);
        }
    }
    Side { net: k, d, arcs, into, reach, src, grp, ing }
}

/// 足す行
type Row = (Vec<(usize, f64)>, f64, f64);

#[derive(Clone, Default)]
struct Block {
    rows: Vec<Row>,
    /// 網ごとの行の範囲の終わり
    ends: Vec<usize>,
    /// 足した列の上限 (妥当な値。f_ak ≤ d_k)
    ub: Vec<f64>,
    /// 行の持ち主の行き先 (`NONE` は行き先をまたぐ行)
    own: Vec<u32>,
}

impl Block {
    /// 列と行の数。深さを広げても変わらなければ分け終わり (列が増えず、つり合いの行だけ増えることもある)
    fn size(&self) -> usize {
        self.ub.len() + self.rows.len()
    }
}

impl Side {
    /// 深さ `depth` までの書き換えの列と行を足す
    fn block(&self, p: &MipProblem, depth: usize, b: &mut Block) {
        let m = self.d.len();
        let (na, row0) = (self.arcs.len(), b.rows.len());
        let mut tot: Vec<Vec<usize>> = vec![Vec::new(); na];
        let mut srct: Vec<Vec<usize>> = vec![Vec::new(); m];
        let mut dep = vec![usize::MAX; m];
        let mut fcol = vec![usize::MAX; na];
        for k in 0..m {
            let dk = self.d[k];
            if !(dk > 1e-9) || self.src[k] {
                continue;
            }
            if ticks::over() {
                break;
            }
            let (mut nodes, mut used) = (vec![k], Vec::new());
            dep[k] = 0;
            let mut q = 0;
            while q < nodes.len() {
                let i = nodes[q];
                q += 1;
                if dep[i] >= depth || self.src[i] {
                    continue;
                }
                for &e in &self.into[i] {
                    let t = self.arcs[e as usize].t;
                    if t != NONE {
                        let t = t as usize;
                        if !self.reach[t] || t == k {
                            continue;
                        }
                        if dep[t] == usize::MAX {
                            dep[t] = dep[i] + 1;
                            nodes.push(t);
                        }
                    }
                    used.push(e);
                }
            }
            for &e in &used {
                fcol[e as usize] = 0;
            }
            let mut qs: Vec<u32> = used.iter().flat_map(|&e| self.ing[e as usize].iter().copied()).collect();
            qs.sort_unstable();
            qs.dedup();
            let dmax = |g: &[(u32, f64)], fcol: &[usize]| dk * g.iter().filter(|e| fcol[e.0 as usize] != usize::MAX).fold(0.0f64, |a, e| a.max(e.1));
            qs.retain(|&q| {
                let g = &self.grp[q as usize];
                let dq = dmax(&g.0, &fcol);
                g.1.iter().any(|y| y.2 > dq * (1.0 + 1e-9))
            });
            ticks::add(ticks::SEP, (used.len() + qs.len()) as u64);
            if !qs.is_empty() {
                let mut bal: HashMap<usize, Vec<(usize, f64)>> = HashMap::default();
                let open = |i: usize| dep[i] < depth && !self.src[i];
                for &e in &used {
                    let (a, c) = (&self.arcs[e as usize], p.n + b.ub.len());
                    b.ub.push(dk);
                    fcol[e as usize] = c;
                    tot[e as usize].push(c);
                    bal.entry(a.h as usize).or_default().push((c, 1.0));
                    if a.t != NONE && open(a.t as usize) {
                        bal.entry(a.t as usize).or_default().push((c, -1.0));
                    }
                }
                for &q in &qs {
                    let (g, y, r) = &self.grp[q as usize];
                    let dq = dmax(g, &fcol);
                    let mut up = r.min(dq);
                    let mut row: Vec<(usize, f64)> = g.iter().filter(|e| fcol[e.0 as usize] != usize::MAX).map(|&(e, c)| (fcol[e as usize], c)).collect();
                    for &(j, flip, mm) in y {
                        let mm = mm.min(dq);
                        if flip {
                            row.push((j, mm));
                            up += mm * p.col_up[j];
                        } else {
                            row.push((j, -mm));
                        }
                    }
                    b.rows.push((row, -INF, up));
                }
                b.own.resize(b.rows.len(), k as u32);
                for &i in nodes.iter().filter(|&&i| open(i)) {
                    let mut row = bal.remove(&i).unwrap_or_default();
                    if self.d[i] < 0.0 {
                        let c = p.n + b.ub.len();
                        b.ub.push(dk);
                        srct[i].push(c);
                        row.push((c, 1.0));
                    }
                    let r = if i == k { dk } else { 0.0 };
                    b.rows.push((row, r, r));
                    b.own.push(k as u32);
                }
            }
            for &e in &used {
                fcol[e as usize] = usize::MAX;
            }
            for &i in &nodes {
                dep[i] = usize::MAX;
            }
        }
        for (e, l) in tot.into_iter().enumerate().filter(|e| !e.1.is_empty()) {
            let a = &self.arcs[e];
            let mut row: Vec<(usize, f64)> = l.into_iter().map(|c| (c, 1.0)).collect();
            row.push((a.j, -a.u));
            b.rows.push((row, -INF, -a.u * p.col_lo[a.j]));
        }
        for (i, l) in srct.into_iter().enumerate().filter(|e| !e.1.is_empty()) {
            b.rows.push((l.into_iter().map(|c| (c, 1.0)).collect(), -INF, -self.d[i]));
        }
        b.own.resize(b.rows.len(), NONE);
        if b.rows.len() > row0 {
            b.ends.push(b.rows.len());
        }
    }
}

/// 解きかけの LP
#[derive(Clone)]
struct Ext {
    lp: TwoStageLp,
    m0: usize,
    blk: Block,
    root: f64,
}

#[derive(Clone)]
struct Arm {
    sign: f64,
    sides: Vec<Side>,
    depth: usize,
    last: usize,
    /// 使ってよい手間 (それまでの求解の手間の何倍か)
    w: f64,
    used: f64,
    /// 今の深さに使った手間
    spent: f64,
    ext: Option<Ext>,
    done: bool,
    /// いちばん高い下界を出した双対からのカット (下界, `FlowSplit::cuts` の中の範囲)
    best: Option<(f64, std::ops::Range<usize>)>,
}

#[derive(Clone)]
pub(super) struct FlowSplit {
    /// 作ったカット (`Σ c x ≤ r`)
    pub(super) cuts: Vec<RawCut>,
    arms: Vec<Arm>,
    /// 比べる相手 (ほかのカット) の区間の始めの (下界, 時計)
    prev: (f64, f64),
}

/// 今の根の LP (行は元の行とカット)
pub(super) struct RootLp<'a> {
    pub rows: &'a [Vec<(usize, f64)>],
    pub lo: &'a [f64],
    pub up: &'a [f64],
    pub col_lo: &'a [f64],
    pub col_up: &'a [f64],
    pub basis: Basis,
    pub obj: f64,
}

impl FlowSplit {
    /// `(o0, tk0)`: 比べる相手の区間の始め (下界, 時計)
    pub(super) fn new(p: &MipProblem, o0: f64, tk0: f64) -> Self {
        let nt = nets(p);
        let mut inarc = vec![false; p.n];
        nt.iter().for_each(|n| n.arcs.iter().for_each(|a| inarc[a.j] = true));
        let sw = switches(p, &inarc);
        let mut sw_of = vec![Vec::new(); p.n];
        for (k, s) in sw.iter().enumerate() {
            s.x.iter().for_each(|&(j, _)| sw_of[j].push(k as u32));
        }
        let mut arms = Vec::new();
        for sign in [1.0, -1.0] {
            let sides: Vec<Side> = (0..nt.len()).filter(|_| !ticks::over()).map(|k| side(p, &nt, k, &sw, &sw_of, sign)).filter(|s| s.d.iter().any(|&d| d > 1e-9) && !s.grp.is_empty()).collect();
            if !sides.is_empty() {
                arms.push(Arm { sign, sides, depth: 1, last: 0, w: 1.0, used: 0.0, spent: 0.0, ext: None, done: false, best: None });
            }
        }
        if letters().contains('v') {
            eprintln!("MIP: FLOWSPLIT: {} nets ({} nodes), {} switch rows, arms {:?}", nt.len(), nt.iter().map(|n| n.nodes.len()).sum::<usize>(), sw.len(), arms.iter().map(|a| (a.sign, a.sides.len())).collect::<Vec<_>>());
        }
        FlowSplit { cuts: Vec::new(), arms, prev: (o0, tk0) }
    }

    /// 当てはまる網がない
    pub(super) fn is_empty(&self) -> bool {
        self.arms.is_empty()
    }

    /// 手間 `base` (それまでの求解の手間) の w 倍まで、伸びの速さ (伸び ÷ 手間) がほかのカットと `floor` (前の周の速さ) に負けない間だけ進めて、
    /// できたカットを `cuts` に足す。足した数を返す
    pub(super) fn step(&mut self, p: &MipProblem, r: &RootLp, base: f64, floor: f64, deadline: Option<Instant>) -> usize {
        let mut out = std::mem::take(&mut self.cuts);
        let n0 = out.len();
        let mut root = r.obj;
        // ほかのカットの、手間あたりの下界の伸び
        let rate = (r.obj - self.prev.0).max(0.0) / (ticks::total() - self.prev.1).max(1.0);
        let rate = rate.max(floor);
        let tol = 1e-9 * (1.0 + root.abs());
        for a in &mut self.arms {
            // 今の深さで、前に手間が尽きたときの値と、その回の速さ (伸び ÷ 手間)
            let (mut seen, mut last) = (root, 0.0);
            loop {
                let allow = a.w * base - a.used;
                if a.done || !(allow > 0.0) || deadline.is_some_and(|d| Instant::now() >= d) {
                    break;
                }
                // 自分の手間は `used` にだけ数え、時計は戻す (根のカットの予算を食わない)
                let (t0, snap) = (ticks::total(), ticks::snap());
                let st = ticks::with_budget(allow, || a.advance(p, r, deadline, &mut out));
                let d = ticks::total() - t0;
                ticks::restore(&snap);
                a.used += d;
                a.spent += d;
                let up = |gain: f64, spent: f64| gain > tol && gain > rate * spent;
                match st {
                    Step::Skip => {}
                    Step::Out => break,
                    // 途中で尽きた: この回の伸びが割に合い、速さが前の回より落ちていなければ続きから
                    Step::Stop(z) if up(z - seen, d) && z - seen >= last * d => {
                        a.w *= 2.0;
                        last = (z - seen) / d.max(1.0);
                        seen = z;
                    }
                    Step::Stop(_) => break,
                    // 解き終えても根から少しも伸びない
                    Step::Done(obj) if obj <= r.obj + tol => break,
                    Step::Done(obj) => {
                        // 割に合わなければ、貯めた分は捨てる
                        a.w = if up(obj - root, a.spent) { 2.0 * a.w } else { 0.5 * a.w.min(1.0) };
                        a.spent = 0.0;
                        root = root.max(obj);
                        (seen, last) = (root, 0.0);
                    }
                }
            }
        }
        let k = out.len() - n0;
        self.cuts = out;
        k
    }

    /// 使った手間 (時計は戻してあるので、別に数える)
    pub(super) fn used(&self) -> f64 {
        self.arms.iter().map(|a| a.used).sum()
    }

    /// 足すカット: 向きごとに、いちばん高い下界を出した 1 組 (浅い深さの組はそれより弱い)
    pub(super) fn chosen(&self) -> impl Iterator<Item = &RawCut> {
        self.arms.iter().filter_map(|a| a.best.as_ref()).flat_map(|(_, r)| &self.cuts[r.clone()])
    }
}

enum Step {
    /// 効く組がなく、LP を作らずに次の深さへ
    Skip,
    /// 終わり (LP を作るだけで手間が尽きた・全部分け終わった・LP が解けない)
    Out,
    /// 手間が尽きて止まった LP の、基底解の目的値 (双対単体法の進み具合。最後まで解けば届く値の見積り)
    Stop(f64),
    /// 解けた LP の値
    Done(f64),
}

/// 双対 `y` の値 `y b + Σ_j min (c_j − y A_j) x_j`。無限の境界に掛かる分は見ない (進み具合の見積りだけに使う。カットの正しさには関係しない)
fn dual_value(r: &RootLp, cost: &[f64], blk: &Block, y: &[f64]) -> f64 {
    let n = cost.len();
    let mut d = cost.to_vec();
    d.resize(n + blk.ub.len(), 0.0);
    let mut v = 0.0;
    let old = r.rows.iter().zip(r.lo.iter().zip(r.up)).map(|(a, (l, u))| (a, *l, *u));
    for ((a, l, u), &w) in old.chain(blk.rows.iter().map(|(a, l, u)| (a, *l, *u))).zip(y) {
        let b = if w > 0.0 { l } else { u };
        if w == 0.0 || !b.is_finite() {
            continue;
        }
        v += w * b;
        for &(j, c) in a {
            d[j] -= w * c;
        }
    }
    for (j, &dj) in d.iter().enumerate() {
        let b = match (dj > 0.0, j < n) {
            (true, true) => r.col_lo[j],
            (true, false) => 0.0,
            (false, true) => r.col_up[j],
            (false, false) => blk.ub[j - n],
        };
        if b.is_finite() {
            v += dj * b;
        }
    }
    v
}

impl Arm {
    /// 今の深さの LP を (続きから) 解く。解けたら次の深さへ
    fn advance(&mut self, p: &MipProblem, r: &RootLp, deadline: Option<Instant>, out: &mut Vec<RawCut>) -> Step {
        if self.ext.is_none() {
            let mut blk = Block::default();
            for s in &self.sides {
                s.block(p, self.depth, &mut blk);
            }
            if ticks::over() {
                return Step::Out;
            }
            if blk.size() == self.last {
                // 大きさが変わらない: 全部分け終わった (まだ 1 本も効く組がなければ、網の大きさまで広げてみる)
                self.done = self.last > 0 || self.sides.iter().all(|s| s.d.len() <= self.depth);
                self.depth *= 2;
                return if self.done { Step::Out } else { Step::Skip };
            }
            let k = blk.ub.len();
            let ext = |v: &[f64], x: f64| v.iter().copied().chain(std::iter::repeat_n(x, k)).collect::<Vec<f64>>();
            let mut rows: Vec<Vec<(usize, f64)>> = r.rows.to_vec();
            let (mut lo, mut up) = (r.lo.to_vec(), r.up.to_vec());
            for (v, l, u) in &mut blk.rows {
                v.sort_unstable_by_key(|e| e.0);
                rows.push(v.clone());
                lo.push(*l);
                up.push(*u);
            }
            let mut lp = TwoStageLp::new(&ext(r.col_lo, 0.0), &r.col_up.iter().chain(&blk.ub).copied().collect::<Vec<f64>>(), &ext(&p.cost, 0.0), &rows, &lo, &up);
            let mut b = r.basis.clone();
            b.col.resize(p.n + k, VarStatus::Lower);
            b.row.resize(rows.len(), VarStatus::Basic);
            lp.set_basis(&b);
            self.ext = Some(Ext { lp, m0: r.rows.len(), blk, root: r.obj });
        }
        let t0 = Instant::now();
        let e = self.ext.as_mut().unwrap();
        // 手間が尽きて止まったら、基底・重みを残して次はその続きから解く。双対と下界も受け取る (止まった双対からのカットも正しい)
        use crate::simplex::mip_lp::{safebd_pop, safebd_push, FORCE_RESUME_ONCE, STOP_Y};
        let sink = safebd_push();
        STOP_Y.with(|c| *c.borrow_mut() = Some((-INF, Vec::new(), -INF)));
        FORCE_RESUME_ONCE.with(|c| c.set(true));
        let st = e.lp.solve(&SolveLimits { deadline, ..Default::default() });
        FORCE_RESUME_ONCE.with(|c| c.set(false));
        safebd_pop(sink);
        let (_, ys, z) = STOP_Y.with(|c| c.borrow_mut().take()).unwrap_or_default();
        let (obj, y) = if st == LpStatus::Optimal {
            (e.lp.objective(), e.lp.row_duals())
        } else if ys.len() == e.m0 + e.blk.rows.len() {
            (dual_value(r, &p.cost, &e.blk, &ys), ys)
        } else {
            (-INF, ys)
        };
        let n0 = out.len();
        if y.len() == e.m0 + e.blk.rows.len() {
            let mut s = 0;
            for &t in &e.blk.ends {
                if letters().contains('p') {
                    split(&e.blk.rows[s..t], &e.blk.own[s..t], &e.blk.ub, &y[e.m0 + s..e.m0 + t], p.n, out);
                } else {
                    out.extend(project(e.blk.rows[s..t].iter().zip(y[e.m0 + s..e.m0 + t].iter().copied()), p.n, &e.blk.ub));
                }
                s = t;
            }
        }
        if out.len() > n0 && self.best.as_ref().is_none_or(|b| obj > b.0) {
            self.best = Some((obj, n0..out.len()));
        }
        if letters().contains('v') {
            eprintln!("MIP: FLOWSPLIT: sign {} depth {} cols {} rows {}: {st:?} obj {obj:.6} (root {:.6}), {} cuts, {:.2}s, work {:.3e} of {:.3e}, w {:.2}", self.sign, self.depth, e.blk.ub.len(), e.blk.rows.len(), e.root, out.len() - n0, t0.elapsed().as_secs_f64(), self.used, ticks::total(), self.w);
        }
        match st {
            LpStatus::Optimal => {
                self.last = e.blk.size();
                self.depth *= 2;
                self.ext = None;
                Step::Done(obj)
            }
            LpStatus::IterationLimit | LpStatus::TimeLimit => Step::Stop(z),
            _ => {
                self.done = true;
                self.ext = None;
                Step::Out
            }
        }
    }
}

/// 今の LP の点 x を固定した小さい LP からカットを作る (文字 `s`)。
/// 網ごとに、書き換えの行の元の列を x の値で置き、行き先 k ごとの届かない需要 u_k ≥ 0 の和を最小にする。和が正なら双対がカットになる。
/// 根の LP に重ねて解くと双対は目的に合わせて網全体をまとめ、目的とほぼ平行な 1 本になる。こちらは x を切る向きだけで決まるので、そうならない。
/// 双対は行き先の組に分ける: またぐ行 (`Σ_k f_ak ≤ φ_a`) を同時に要る行き先どうしだけをつなぎ、つながらない組は別のカットにする (和は元のカットと同じか、それより強い)
#[derive(Clone)]
pub(super) struct Sep {
    sides: Vec<SepSide>,
    pub(super) used: f64,
    /// `r`: 作ったときの時計、候補を出した周で選ばれた本数 (自分, 全部)
    start: f64,
    taken: (usize, usize),
    /// この周に候補を出したか
    pub(super) shown: bool,
}

#[derive(Clone)]
struct SepSide {
    side: Side,
    depth: usize,
    last: usize,
    lp: Option<(TwoStageLp, Block)>,
    done: bool,
}

impl Sep {
    pub(super) fn new(p: &MipProblem) -> Self {
        let fs = FlowSplit::new(p, INF, 0.0);
        let sides = fs.arms.into_iter().flat_map(|a| a.sides).map(|side| SepSide { side, depth: 1, last: 0, lp: None, done: false }).collect();
        Sep { sides, used: 0.0, start: ticks::total(), taken: (0, 0), shown: false }
    }

    pub(super) fn is_empty(&self) -> bool {
        self.sides.is_empty()
    }

    /// `r`: この周に使ってよい手間。ループ全体の手間のうち、候補を出した周の選びで採られた割合の分まで (まだ試されていなければ全体と同じまで)
    pub(super) fn due(&self) -> f64 {
        (ticks::total() - self.start) * (1 + self.taken.0) as f64 / (1 + self.taken.1) as f64 - self.used
    }

    /// `r`: 選びの結果 (自分の本数, 全部の本数)
    pub(super) fn chosen(&mut self, own: usize, all: usize) {
        if std::mem::take(&mut self.shown) {
            self.taken = (self.taken.0 + own, self.taken.1 + all);
        }
    }

    pub(super) fn taken(&self) -> (usize, usize) {
        self.taken
    }

    /// 点 x を切るカットを、手間 `allow` までで作る。破るもののない網は、破るものが出るか分け終わるまで深さを倍にする
    pub(super) fn round(&mut self, p: &MipProblem, x: &[f64], allow: f64, deadline: Option<Instant>) -> Vec<RawCut> {
        let mut out = Vec::new();
        let (t0, snap) = (ticks::total(), ticks::snap());
        ticks::with_budget(allow, || {
            for s in &mut self.sides {
                while !s.done && !ticks::over() && !s.round(p, x, deadline, &mut out) {}
            }
        });
        self.used += ticks::total() - t0;
        // ループの中では、ほかの分離と同じく時計に数える
        if !in_loop() {
            ticks::restore(&snap);
        }
        out
    }
}

impl SepSide {
    /// 今の深さで 1 回。この網をこの周で終えるなら `true`
    fn round(&mut self, p: &MipProblem, x: &[f64], deadline: Option<Instant>, out: &mut Vec<RawCut>) -> bool {
        let n = p.n;
        if self.lp.is_none() {
            let mut b = Block::default();
            self.side.block(p, self.depth, &mut b);
            if ticks::over() {
                return true;
            }
            if b.size() == self.last {
                self.done = self.last > 0 || self.side.d.len() <= self.depth;
                self.depth *= 2;
                return false;
            }
            // 列: 足した列、行き先ごとの届かない需要
            let k = b.ub.len();
            let (mut up, mut cost) = (b.ub.clone(), vec![0.0; k]);
            let rows: Vec<Vec<(usize, f64)>> = b
                .rows
                .iter()
                .map(|(r, lo, hi)| {
                    let mut v: Vec<(usize, f64)> = r.iter().filter(|e| e.0 >= n).map(|&(j, a)| (j - n, a)).collect();
                    v.sort_unstable_by_key(|e| e.0);
                    if lo == hi && *lo > 0.0 {
                        v.push((up.len(), 1.0));
                        up.push(*lo);
                        cost.push(1.0);
                    }
                    v
                })
                .collect();
            let (lo, hi): (Vec<f64>, Vec<f64>) = b.rows.iter().map(|r| (r.1, r.2)).unzip();
            self.lp = Some((TwoStageLp::new(&vec![0.0; up.len()], &up, &cost, &rows, &lo, &hi), b));
        }
        let (lp, b) = self.lp.as_mut().unwrap();
        // 1 本ずつ変えると、そのたびに標準形を作り直すので、変わる行をまとめて変える
        let ch: Vec<(usize, f64, f64)> = b
            .rows
            .iter()
            .enumerate()
            .filter(|r| r.1.1 != r.1.2)
            .map(|(i, (r, lo, hi))| (i, *lo, (hi - r.iter().filter(|e| e.0 < n).map(|&(j, a)| a * x[j]).sum::<f64>()).max(0.0)))
            .filter(|&(i, _, hi)| hi != lp.row_bounds(i).1)
            .collect();
        ticks::add(ticks::SEP, b.rows.iter().map(|r| r.0.len() as u64).sum());
        lp.set_row_bounds_many(&ch);
        let st = lp.solve(&SolveLimits { deadline, ..Default::default() });
        if st != LpStatus::Optimal {
            // 途中で尽きた (続きは次の周)。それ以外は、この網をやめる
            self.done = !matches!(st, LpStatus::IterationLimit | LpStatus::TimeLimit);
            return true;
        }
        let total: f64 = b.rows.iter().filter(|r| r.1 == r.2 && r.1 > 0.0).map(|r| r.1).sum();
        let (z, k0) = (lp.objective(), out.len());
        if z > 1e-7 * total {
            split(&b.rows, &b.own, &b.ub, &lp.row_duals(), n, out);
        }
        if letters().contains('v') {
            eprintln!("MIP: FLOWSPLIT: point: net {} depth {} cols {} rows {}: unmet {z:.6e} of {total:.6e}, {} cuts", self.side.net, self.depth, b.ub.len(), b.rows.len(), out.len() - k0);
        }
        if out.len() == k0 {
            self.last = b.size();
            self.depth *= 2;
            self.lp = None;
            return false;
        }
        true
    }
}

/// 双対 `y` を行き先の組に分け、組ごとにカットを作る。またぐ行の双対は、その組の足した列を消すのに要る最小にする
fn split(rows: &[Row], own: &[u32], ub: &[f64], y: &[f64], n: usize, out: &mut Vec<RawCut>) {
    let ymax = y.iter().fold(0.0f64, |a, v| a.max(v.abs()));
    let eps = 1e-9 * ymax;
    // 行き先の行だけでの、足した列の係数と持ち主
    let (mut need, mut who) = (vec![0.0f64; ub.len()], vec![NONE; ub.len()]);
    let mut comp: std::collections::BTreeMap<u32, u32> = Default::default();
    for (i, (r, lo, _)) in rows.iter().enumerate().filter(|(i, _)| own[*i] != NONE) {
        if y[i].abs() <= eps || (y[i] > 0.0 && !lo.is_finite()) {
            continue;
        }
        comp.insert(own[i], own[i]);
        for &(j, a) in r.iter().filter(|e| e.0 >= n) {
            need[j - n] += y[i] * a;
            who[j - n] = own[i];
        }
    }
    fn find(c: &mut std::collections::BTreeMap<u32, u32>, mut k: u32) -> u32 {
        while c[&k] != k {
            let g = c[&c[&k]];
            c.insert(k, g);
            k = g;
        }
        k
    }
    let cross: Vec<usize> = (0..rows.len()).filter(|&i| own[i] == NONE).collect();
    for &i in &cross {
        let mut f = NONE;
        for &(j, _) in rows[i].0.iter().filter(|e| e.0 >= n && need[e.0 - n] > eps) {
            let c = find(&mut comp, who[j - n]);
            if f == NONE {
                f = c;
            } else {
                comp.insert(c, f);
            }
        }
    }
    let mut part: std::collections::BTreeMap<u32, Vec<(usize, f64)>> = Default::default();
    for i in 0..rows.len() {
        if own[i] != NONE {
            if comp.contains_key(&own[i]) && y[i].abs() > eps {
                part.entry(find(&mut comp, own[i])).or_default().push((i, y[i]));
            }
        } else if let Some((w, k)) = rows[i].0.iter().filter(|e| e.0 >= n && need[e.0 - n] > eps).map(|e| (need[e.0 - n], who[e.0 - n])).max_by(|a, b| a.0.total_cmp(&b.0)) {
            // またぐ行は `Σ f ≤ ..`: 係数は 1 なので、要る最大がそのまま双対の大きさ
            part.entry(find(&mut comp, k)).or_default().push((i, -w));
        }
    }
    for (_, l) in part {
        out.extend(project(l.iter().map(|&(i, w)| (&rows[i], w)), n, ub));
    }
}

/// 足した行を双対 y で足し合わせて `Σ c x ≥ r` を作り、足した列 (番号 ≥ n、0 以上、上限 ub) を消す
fn project<'a>(rows: impl Iterator<Item = (&'a Row, f64)> + Clone, n: usize, ub: &[f64]) -> Option<RawCut> {
    let ymax = rows.clone().fold(0.0f64, |a, v| a.max(v.1.abs()));
    let mut c: std::collections::BTreeMap<usize, f64> = Default::default();
    let mut r = 0.0;
    for ((row, lo, up), w) in rows {
        let b = if w > 0.0 { *lo } else { *up };
        if w.abs() <= 1e-11 * ymax || !b.is_finite() {
            continue;
        }
        r += w * b;
        for &(j, a) in row {
            *c.entry(j).or_default() += w * a;
        }
    }
    for (&j, &v) in c.range(n..) {
        if v > 0.0 {
            r -= v * ub[j - n];
        }
    }
    let coefs: Vec<(usize, f64)> = c.range(..n).filter(|e| *e.1 != 0.0).map(|(&j, &v)| (j, -v)).collect();
    (!coefs.is_empty() && r.is_finite()).then_some(RawCut { coefs, rhs: -r, kind: 0 })
}

/// カット `Σ c x ≤ r` の係数の幅を `width` 以下にする。小さい係数は境界で吸収する (`c x ≥ min(c lo, c up)` なので右辺は緩む向きにだけ動く)。
/// その側の境界が無限なら、反対の側の境界 b から係数の大きさを許される最小 e まで上げる (c < 0 なら x ≥ b で `c x ≥ −e x + (c + e) b`、c > 0 も同様)。
/// どちらの境界も無限なら `None`
pub(super) fn absorb(raw: &RawCut, lo: &[f64], up: &[f64], width: f64) -> Option<(Vec<(usize, f64)>, f64)> {
    let cmax = raw.coefs.iter().fold(0.0f64, |m, e| m.max(e.1.abs()));
    // 丸めで幅の判定を越えないように少し大きくする
    let e = cmax / width * (1.0 + 1e-9);
    let (mut coefs, mut rhs) = (Vec::with_capacity(raw.coefs.len()), raw.rhs);
    for &(j, c) in &raw.coefs {
        if c.abs() >= e {
            coefs.push((j, c));
            continue;
        }
        let (near, far) = if c > 0.0 { (lo[j], up[j]) } else { (up[j], lo[j]) };
        if near.is_finite() {
            rhs -= c * near;
        } else {
            let v = if c > 0.0 { e } else { -e };
            coefs.push((j, v));
            rhs -= (c - v) * far;
        }
    }
    rhs.is_finite().then_some((coefs, rhs))
}

#[cfg(test)]
mod tests {
    use super::*;

    struct Rng(u64);
    impl Rng {
        fn next(&mut self, k: usize) -> usize {
            self.0 = self.0.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            ((self.0 >> 33) % k as u64) as usize
        }
        fn pick(&mut self, v: &[f64]) -> f64 {
            v[self.next(v.len())]
        }
    }

    /// 小さい網 (有向の枝・外からの枝・未納のような逆向きの枝) に、まとめた切り替え・裏返した y・整数列の和の切り替えを付けた問題。行の倍率・向きも乱す
    fn problem(g: &mut Rng) -> MipProblem {
        let nn = 2 + g.next(4);
        let (mut lo, mut up, mut cost, mut int): (Vec<f64>, Vec<f64>, Vec<f64>, Vec<bool>) = Default::default();
        let mut arcs: Vec<(usize, usize)> = Vec::new(); // nn は外
        for _ in 0..nn + g.next(5) {
            let (a, b) = (g.next(nn + 1), g.next(nn + 1));
            if a != b {
                arcs.push((a, b));
                if a < nn && b < nn && g.next(3) == 0 {
                    arcs.push((b, a));
                }
            }
        }
        arcs.push((nn, g.next(nn)));
        for _ in &arcs {
            let l = g.pick(&[0.0, 0.0, 0.0, 1.0]);
            lo.push(l);
            up.push(g.pick(&[INF, INF, 12.0]));
            cost.push(g.next(6) as f64);
            int.push(false);
        }
        let (mut rows, mut rlo, mut rup): (Vec<Vec<(usize, f64)>>, Vec<f64>, Vec<f64>) = Default::default();
        for i in 0..nn {
            let s = g.pick(&[1.0, 1.0, -1.0, 2.0, -0.5]);
            let r: Vec<(usize, f64)> = arcs.iter().enumerate().filter(|(_, a)| a.0 == i || a.1 == i).map(|(e, a)| (e, if a.1 == i { s } else { -s })).collect();
            if r.is_empty() {
                continue;
            }
            let d = s * g.pick(&[0.0, 1.0, 2.0, 5.0, -3.0]);
            let k = g.next(8);
            rows.push(r);
            rlo.push(if k == 0 { -INF } else { d });
            rup.push(if k == 1 { INF } else { d });
        }
        let mut e = 0;
        while e < arcs.len() && lo.len() < arcs.len() + 7 {
            let k = (1 + g.next(3)).min(arcs.len() - e);
            let mut r: Vec<(usize, f64)> = (e..e + k).map(|j| (j, g.pick(&[1.0, 1.0, 2.0]))).collect();
            let mut b: f64 = r.iter().map(|&(j, a)| a * lo[j]).sum::<f64>() + g.pick(&[0.0, 0.0, 0.0, 1.0]);
            for _ in 0..1 + g.next(2) {
                let m = g.pick(&[3.0, 6.0, 10.0, 25.0]);
                let u = g.pick(&[1.0, 1.0, 2.0]);
                if g.next(4) == 0 {
                    r.push((lo.len(), m));
                    b += m * u;
                } else {
                    r.push((lo.len(), -m));
                }
                lo.push(0.0);
                up.push(u);
                cost.push(g.next(12) as f64);
                int.push(true);
            }
            if g.next(2) == 0 {
                rows.push(r);
                rlo.push(-INF);
                rup.push(b);
            } else {
                rows.push(r.into_iter().map(|(j, a)| (j, -a)).collect());
                rlo.push(-b);
                rup.push(INF);
            }
            e += k + g.next(2);
        }
        MipProblem::from_rows(lo, up, cost, 0.0, 1.0, int, rows, rlo, rup)
    }

    /// 作ったカットを、整数の割り当て全部と残りの LP で確かめる: どの割り当てでも左辺の最大が右辺を越えない。深さの途中で手間が尽きて止めた双対からのカットも含む
    #[test]
    fn cuts_keep_all_integer_points() {
        // 分けた形 ([`split`]) は点を切る形の中で確かめる
        let (mut ncut, mut nviol, mut nsep, mut nfin) = (0, 0, 0, 0);
        for seed in 0..6000u64 {
            let mut g = Rng(seed * 7919 + 13);
            let p = problem(&mut g);
            let mut lp = TwoStageLp::new(&p.col_lo, &p.col_up, &p.cost, &p.rows, &p.row_lo, &p.row_up);
            if lp.solve(&SolveLimits::default()) != LpStatus::Optimal {
                continue;
            }
            let x = lp.col_values();
            let r = RootLp { rows: &p.rows, lo: &p.row_lo, up: &p.row_up, col_lo: &p.col_lo, col_up: &p.col_up, basis: lp.basis(), obj: lp.objective() };
            let mut fs = FlowSplit::new(&p, INF, 0.0);
            let mut cuts = Vec::new();
            for q in 0..12 {
                ticks::add(ticks::SEP, 1000);
                fs.step(&p, &r, (if seed % 3 == 0 { 300u64 } else { 100_000 } << (q / 3)) as f64, 0.0, None);
            }
            // 幅をきつくした形 (吸収・引き上げが多く働く) も同じ突き合わせにかける
            for w in [1e6, 3.0] {
                cuts.extend(fs.cuts.iter().filter_map(|c| absorb(c, &p.col_lo, &p.col_up, w)).map(|(coefs, rhs)| RawCut { coefs, rhs, kind: 0 }));
            }
            let whole: Vec<Row> = fs.chosen().map(|c| (c.coefs.clone(), -INF, c.rhs)).collect();
            cuts.append(&mut fs.cuts);
            // 点を切る形 (`s`): 足しては解き直す
            let (mut sep, mut xs, mut fresh) = (Sep::new(&p), x.clone(), true);
            for _ in 0..60 {
                let c = sep.round(&p, &xs, 1e12, None);
                lp.add_rows(&c.iter().map(|c| (c.coefs.clone(), -INF, c.rhs)).collect::<Vec<_>>());
                nsep += c.len();
                let fin = c.is_empty();
                cuts.extend(c);
                if fin && !fresh {
                    // 深くすると切り替えの組の枝が増えて D が大きくなり、浅いときより弱い組もある。点が動いた後に浅い深さでまた破れるものがないか、始めから見直す
                    (sep, fresh) = (Sep::new(&p), true);
                    continue;
                }
                fresh &= fin;
                if fin {
                    // 分け終わるまで切った点は、根の双対のカットを足した LP の値に届く
                    let mut q = TwoStageLp::new(&p.col_lo, &p.col_up, &p.cost, &p.rows, &p.row_lo, &p.row_up);
                    q.add_rows(&whole);
                    if sep.sides.iter().all(|s| s.done) && q.solve(&SolveLimits::default()) == LpStatus::Optimal {
                        assert!(lp.objective() >= q.objective() - 1e-5 * (1.0 + q.objective().abs()), "種 {seed}: {} < {}", lp.objective(), q.objective());
                    }
                    nfin += 1;
                    break;
                }
                if lp.solve(&SolveLimits::default()) != LpStatus::Optimal {
                    break;
                }
                xs = lp.col_values();
            }
            let ints: Vec<usize> = (0..p.n).filter(|&j| p.is_int[j]).collect();
            for c in cuts {
                ncut += 1;
                nviol += usize::from(c.coefs.iter().map(|&(j, a)| a * x[j]).sum::<f64>() > c.rhs + 1e-6);
                let mut obj = vec![0.0; p.n];
                c.coefs.iter().for_each(|&(j, a)| obj[j] = -a);
                let mut v = vec![0usize; ints.len()];
                loop {
                    let (mut lo, mut up) = (p.col_lo.clone(), p.col_up.clone());
                    for (k, &j) in ints.iter().enumerate() {
                        lo[j] = v[k] as f64;
                        up[j] = v[k] as f64;
                    }
                    let mut q = TwoStageLp::new(&lo, &up, &obj, &p.rows, &p.row_lo, &p.row_up);
                    match q.solve(&SolveLimits::default()) {
                        LpStatus::Infeasible => {}
                        LpStatus::Optimal => assert!(-q.objective() <= c.rhs + 1e-6 * (1.0 + c.rhs.abs()), "種 {seed}: カット {c:?} が整数解を切る (左辺の最大 {})", -q.objective()),
                        st => panic!("種 {seed}: {st:?} カット {c:?}"),
                    }
                    let Some(k) = (0..v.len()).find(|&k| (v[k] + 1) as f64 <= p.col_up[ints[k]]) else { break };
                    v[..k].fill(0);
                    v[k] += 1;
                }
            }
        }
        assert!(ncut > 1000 && nviol > 300 && nsep > 300 && nfin > 1000, "カット {ncut} 本、根の解を切るもの {nviol} 本、点を切る形 {nsep} 本・終わり {nfin}");
    }

    /// 需要 2・3 の 2 期、x_t ≤ 100 y_t、在庫つき: 書き換えた LP は段取り 2 回か 1 回 + 在庫の最適値になる
    #[test]
    fn lot_sizing_closes() {
        // x1 x2 s1 y1 y2
        let p = MipProblem::from_rows(
            vec![0.0; 5],
            vec![INF, INF, INF, 1.0, 1.0],
            vec![0.0, 0.0, 1.0, 10.0, 10.0],
            0.0,
            1.0,
            vec![false, false, false, true, true],
            vec![vec![(0, 1.0), (2, -1.0)], vec![(1, 1.0), (2, 1.0)], vec![(0, 1.0), (3, -100.0)], vec![(1, 1.0), (4, -100.0)]],
            vec![2.0, 3.0, -INF, -INF],
            vec![2.0, 3.0, 0.0, 0.0],
        );
        let mut lp = TwoStageLp::new(&p.col_lo, &p.col_up, &p.cost, &p.rows, &p.row_lo, &p.row_up);
        assert_eq!(lp.solve(&SolveLimits::default()), LpStatus::Optimal);
        let r = RootLp { rows: &p.rows, lo: &p.row_lo, up: &p.row_up, col_lo: &p.col_lo, col_up: &p.col_up, basis: lp.basis(), obj: lp.objective() };
        let mut fs = FlowSplit::new(&p, INF, 0.0);
        let mut rows = Vec::new();
        for _ in 0..8 {
            ticks::add(ticks::SEP, 10_000_000);
            fs.step(&p, &r, 1e8, 0.0, None);
        }
        rows.extend(fs.cuts.drain(..).map(|c| (c.coefs, -INF, c.rhs)));
        lp.add_rows(&rows);
        assert_eq!(lp.solve(&SolveLimits::default()), LpStatus::Optimal);
        assert!((lp.objective() - 13.0).abs() < 1e-6, "{}", lp.objective());
    }
}
