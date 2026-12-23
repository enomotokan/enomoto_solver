//! 診断 `ENOMOTO_MIP_SBLPP_DIAG=1` (既定は切、analysis/sblpp_20261223): 強分枝の両側の子から出る固定・締めのうち、両方の子に共通するもの
//! (境界の和集合: 下限は小さい方、上限は大きい方) を 3 つの腕で数え、`solve_mip` の終わりに 1 行 (`SBLPP {...}`) 出す。
//! - R: 子の LP の被約費用だけ (ノードの被約費用の固定 [`super::solver`] の `local_redcost_fixing` と同じ式・許容:
//!   下限にいる非基底の整数列で d > 1e-7 なら上限を floor(lo + gap / d + FEASTOL) に、上限にいて d < -1e-7 なら下限を ceil(up - gap / (-d) - FEASTOL) に)。
//! - P: 分枝の境界だけから伝播 (`Domain::propagate`、`SB_PROBEBD` の伝播の形。目的の行・文字の伝播は掛けない)。
//! - RP: 分枝の境界と R の締めを出発点に伝播。
//!
//! 道筋は変えない: 伝播は強分枝のノードごとに写した定義域の上で掛け、本物の定義域・LP には触れない。伝播で増えた手間の数え
//! ([`crate::ticks::raw`]) は差を戻す。子の LP は今のまま解き、子の値 (分枝の点数) は変えない。時間は壁時計で測るが判断には使わない。
//! 主の木だけ、子の LP が最適まで解けた (`Optimal`) 子だけを使う (反復の上限で止まった子は値も双対も最後のものでないので使わない)。

use super::domain::{Domain, FEASTOL};
use super::lp::{Basis, VarStatus};
use super::problem::MipProblem;
use std::cell::RefCell;
use crate::fixhash::HashMap;
use std::sync::atomic::{AtomicU64, Ordering::Relaxed};

/// 数えるか
pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_SBLPP_DIAG").is_some_and(|v| !v.is_empty() && v != "0")
}

type Bd = Vec<(usize, f64, f64)>;

/// 被約費用で締まる整数列の境界 (列, 新しい下限, 新しい上限)。`lo`・`up` は今の LP の列の境界、`gap` = 打ち切り値 − LP の値 (定数項込み)
/// 反復の上限で止まった子 (`ENOMOTO_MIP_SBCAPLB` の安全な下界つき) の被約費用の締め。止めた時点の行の乗数 y の被約費用 `d` (y から作り直したもの)
/// と、その y のラグランジュの下界 `z` からの `gap = 打ち切り値 - z` を使う。どの y でも `c·x >= z + Σ_j |d_j| (x_j と d_j の向きの境界の距離)` なので、
/// 基底の状態によらず、`d_j > 0` なら下の境界から、`d_j < 0` なら上の境界から締まる (最適の子の [`rc_bounds`] と同じ丸め)
pub(crate) fn rc_bounds_lag(is_int: &[bool], lo: &dyn Fn(usize) -> f64, up: &dyn Fn(usize) -> f64, d: &[f64], gap: f64) -> Bd {
    let mut out = Vec::new();
    if !(gap.is_finite() && gap >= 0.0) || d.len() < is_int.len() {
        return out;
    }
    for j in 0..is_int.len() {
        if !is_int[j] {
            continue;
        }
        let (l, u) = (lo(j), up(j));
        if l >= u {
            continue;
        }
        if d[j] > 1e-7 && l.is_finite() {
            let v = (l + gap / d[j] + FEASTOL).floor();
            if v < u {
                out.push((j, l, v.max(l)));
            }
        } else if d[j] < -1e-7 && u.is_finite() {
            let v = (u - gap / (-d[j]) - FEASTOL).ceil();
            if v > l {
                out.push((j, v.min(u), u));
            }
        }
    }
    out
}

pub(crate) fn rc_bounds(is_int: &[bool], lo: &dyn Fn(usize) -> f64, up: &dyn Fn(usize) -> f64, b: &Basis, d: &[f64], gap: f64) -> Bd {
    let mut out = Vec::new();
    if !(gap.is_finite() && gap >= 0.0) {
        return out;
    }
    for j in 0..is_int.len() {
        if !is_int[j] {
            continue;
        }
        let (l, u) = (lo(j), up(j));
        if l >= u {
            continue;
        }
        match b.col[j] {
            VarStatus::Lower if d[j] > 1e-7 => {
                let v = (l + gap / d[j] + FEASTOL).floor();
                if v < u {
                    out.push((j, l, v.max(l)));
                }
            }
            VarStatus::Upper if d[j] < -1e-7 => {
                let v = (u - gap / (-d[j]) - FEASTOL).ceil();
                if v > l {
                    out.push((j, v.min(u), u));
                }
            }
            _ => {}
        }
    }
    out
}

const ARMS: [&str; 3] = ["R", "P", "RP"];
/// 数え (腕ごと): 0 両側が最適まで解けた候補, 1 片側の子が伝播で閉じた (もう片方への固定になる), 2 両側とも閉じた (ノードを刈れる),
/// 3 共通の締めのある候補, 4 共通の締め (列の数), 5 うち 0-1 列の固定, 6 うち一般整数の締め, 7 うち R・P のどちらの共通の締めより強い (RP で初めて出る、RP だけ),
/// 8 うち選んだ列の両方の子でも同じかそれより強く締まる (後で出る、選ばなかった候補だけ), 9 うちノードの LP 解を切る
const NK: usize = 10;
const KEYS: [&str; NK] = ["cands_both", "closed_one", "closed_both", "cands_with_common", "common", "fix01", "general", "new_in_rp", "later_in_chosen", "cuts_lp_x"];
/// [根, 木] × [選んだ列, 選ばなかった候補, 分枝せずに終わったノードの候補] × 腕 × 数え
static C: [AtomicU64; 2 * 3 * 3 * NK] = [const { AtomicU64::new(0) }; 2 * 3 * 3 * NK];
/// [根, 木] × [強分枝のノード, 積み上げで締まった列, 積み上げで刈れたノード, 積み上げの元の共通の締めの合計]
static N: [AtomicU64; 8] = [const { AtomicU64::new(0) }; 8];
/// [根, 木] × [子の LP の秒, R の秒, 伝播 (P・RP・積み上げ) の秒, 定義域の写しの秒] (ns)
static T: [AtomicU64; 8] = [const { AtomicU64::new(0) }; 8];

fn add(root: bool, cls: usize, arm: usize, k: usize, v: u64) {
    C[(((!root) as usize * 3 + cls) * 3 + arm) * NK + k].fetch_add(v, Relaxed);
}

/// 時間を足す (`k`: 0 子の LP、1 R)
pub(crate) fn add_time(root: bool, k: usize, ns: u64) {
    T[(!root) as usize * 4 + k].fetch_add(ns, Relaxed);
}

#[derive(Default)]
struct Side {
    r: Bd,
    /// 伝播で閉じたら None
    p: Option<Bd>,
    rp: Option<Bd>,
}

struct Node {
    root: bool,
    lo: Vec<f64>,
    up: Vec<f64>,
    x: Vec<f64>,
    is01: Vec<bool>,
    dom: Domain,
    /// 候補の列 → [下の子, 上の子] (最適まで解けた子だけ Some)
    sides: HashMap<usize, [Option<Side>; 2]>,
    order: Vec<usize>,
}

thread_local! {
    static NODE: RefCell<Option<Node>> = const { RefCell::new(None) };
}

/// 手間の数えを `f` の前の値に戻す (診断の伝播を手間に数えない)
pub(crate) fn no_ticks<R>(f: impl FnOnce() -> R) -> R {
    let r0 = crate::ticks::raw();
    let r = f();
    let r1 = crate::ticks::raw();
    let d: [u64; crate::ticks::NK] = std::array::from_fn(|k| r0[k].wrapping_sub(r1[k]));
    crate::ticks::add_raw(&d);
    r
}

/// 強分枝のノードの始め (LP はノードの LP、`dom` はノードの定義域)。前のノードの残り (分枝せずに終わった) を数えてから始める
pub(crate) fn begin(p: &MipProblem, root: bool, dom: &Domain, x: Vec<f64>) {
    flush_pending(p);
    let is_int = &p.is_int;
    let t0 = std::time::Instant::now();
    let d2 = dom.clone();
    T[(!root) as usize * 4 + 3].fetch_add(t0.elapsed().as_nanos() as u64, Relaxed);
    let (lo, up) = (dom.lo.clone(), dom.up.clone());
    let is01 = (0..lo.len()).map(|k| is_int[k] && lo[k] == 0.0 && up[k] == 1.0).collect();
    N[(!root) as usize * 4].fetch_add(1, Relaxed);
    NODE.with(|n| *n.borrow_mut() = Some(Node { root, lo, up, x, is01, dom: d2, sides: HashMap::default(), order: Vec::new() }));
}

/// 写しの定義域で `pos` から後に締まった整数列 (`j` を除く、ノードの境界より締まったもの)
fn changed(nd: &Node, p: &MipProblem, pos: usize, j: usize) -> Bd {
    let mut seen: Vec<usize> = nd.dom.changes_since(pos).map(|(c, _, _)| c).filter(|&c| c != j && p.is_int[c]).collect();
    seen.sort_unstable();
    seen.dedup();
    seen.into_iter().filter(|&c| nd.dom.lo[c] > nd.lo[c] || nd.dom.up[c] < nd.up[c]).map(|c| (c, nd.dom.lo[c], nd.dom.up[c])).collect()
}

/// 写しの定義域に `j` の分枝の境界と `extra` を置いて伝播する。閉じたら None
fn probe(nd: &mut Node, p: &MipProblem, j: usize, jlo: f64, jup: f64, extra: &Bd) -> Option<Bd> {
    let pos = nd.dom.stack_len();
    nd.dom.tighten_lower(p, j, jlo);
    nd.dom.tighten_upper(p, j, jup);
    for &(k, l, u) in extra {
        nd.dom.tighten_lower(p, k, l);
        nd.dom.tighten_upper(p, k, u);
    }
    let ok = !nd.dom.infeasible && nd.dom.propagate(p);
    let r = ok.then(|| changed(nd, p, pos, j));
    nd.dom.backtrack_to(p, pos);
    r
}

/// 候補 `j` の子 (`side` 0 = 下、1 = 上) を置く。`jlo`・`jup` はその子の `j` の境界、`r` は子の被約費用の締め
pub(crate) fn child(p: &MipProblem, j: usize, side: usize, jlo: f64, jup: f64, r: Bd) {
    NODE.with(|n| {
        let mut g = n.borrow_mut();
        let Some(nd) = g.as_mut() else { return };
        let t0 = std::time::Instant::now();
        let (pp, rp) = no_ticks(|| (probe(nd, p, j, jlo, jup, &Vec::new()), probe(nd, p, j, jlo, jup, &r)));
        T[(!nd.root) as usize * 4 + 2].fetch_add(t0.elapsed().as_nanos() as u64, Relaxed);
        if !nd.sides.contains_key(&j) {
            nd.order.push(j);
        }
        nd.sides.entry(j).or_insert([None, None])[side] = Some(Side { r, p: pp, rp });
    });
}

fn arm_of(s: &Side, a: usize) -> Option<&Bd> {
    match a {
        0 => Some(&s.r),
        1 => s.p.as_ref(),
        _ => s.rp.as_ref(),
    }
}

fn to_map(v: &Bd) -> HashMap<usize, (f64, f64)> {
    v.iter().map(|&(k, l, u)| (k, (l, u))).collect()
}

/// 両側の共通の締め (どちらの側の締めにも出る列だけ、境界の和集合がノードの境界より締まるもの)
fn common(nd: &Node, a: &Bd, b: &Bd) -> Bd {
    let mb = to_map(b);
    let mut out: Bd = a
        .iter()
        .filter_map(|&(k, la, ua)| {
            let &(lb, ub) = mb.get(&k)?;
            let (l, u) = (la.min(lb), ua.max(ub));
            (l > nd.lo[k] || u < nd.up[k]).then_some((k, l, u))
        })
        .collect();
    out.sort_unstable_by_key(|e| e.0);
    out
}

fn classify(nd: &mut Node, p: &MipProblem, chosen: Option<usize>, unbranched: bool) {
    let root = nd.root;
    let cls_of = |j: usize| if unbranched { 2 } else if Some(j) == chosen { 0 } else { 1 };
    // 選んだ列の両方の子の腕ごとの締め (後で出るかの見比べ用)
    let ch: Option<[Option<(HashMap<usize, (f64, f64)>, HashMap<usize, (f64, f64)>)>; 3]> = chosen.and_then(|c| nd.sides.get(&c)).and_then(|s| {
        let (a, b) = (s[0].as_ref()?, s[1].as_ref()?);
        Some(std::array::from_fn(|arm| Some((to_map(arm_of(a, arm)?), to_map(arm_of(b, arm)?)))))
    });
    // 積み上げ用: 全候補の RP の共通の締めと、伝播で片側が閉じた候補の固定
    let mut acc: Bd = Vec::new();
    for &j in &nd.order {
        let s = &nd.sides[&j];
        let (Some(a), Some(b)) = (s[0].as_ref(), s[1].as_ref()) else { continue };
        let cls = cls_of(j);
        let mut com_rp_parts: [Option<HashMap<usize, (f64, f64)>>; 2] = [None, None];
        for arm in 0..3 {
            add(root, cls, arm, 0, 1);
            let (ca, cb) = (arm_of(a, arm), arm_of(b, arm));
            match (ca, cb) {
                (None, None) => {
                    add(root, cls, arm, 2, 1);
                    continue;
                }
                (None, Some(_)) | (Some(_), None) => {
                    add(root, cls, arm, 1, 1);
                    continue;
                }
                _ => {}
            }
            let com = common(nd, ca.unwrap(), cb.unwrap());
            if arm < 2 {
                com_rp_parts[arm] = Some(to_map(&com));
            }
            if arm == 2 {
                acc.extend(com.iter().copied());
            }
            if com.is_empty() {
                continue;
            }
            add(root, cls, arm, 3, 1);
            for &(k, l, u) in &com {
                add(root, cls, arm, 4, 1);
                if nd.is01[k] && l == u {
                    add(root, cls, arm, 5, 1);
                } else if !nd.is01[k] {
                    add(root, cls, arm, 6, 1);
                }
                if arm == 2 {
                    let weaker = |m: &Option<HashMap<usize, (f64, f64)>>| m.as_ref().and_then(|m| m.get(&k)).is_some_and(|&(pl, pu)| pl >= l && pu <= u);
                    if !weaker(&com_rp_parts[0]) && !weaker(&com_rp_parts[1]) {
                        add(root, cls, arm, 7, 1);
                    }
                }
                if cls == 1 {
                    if let Some((ma, mb)) = ch.as_ref().and_then(|c| c[arm].as_ref()) {
                        let within = |m: &HashMap<usize, (f64, f64)>| m.get(&k).is_some_and(|&(cl, cu)| cl >= l && cu <= u);
                        if within(ma) && within(mb) {
                            add(root, cls, arm, 8, 1);
                        }
                    }
                }
                if nd.x[k] < l - FEASTOL || nd.x[k] > u + FEASTOL {
                    add(root, cls, arm, 9, 1);
                }
            }
        }
    }
    // 積み上げ: 全候補の RP の共通の締めを写しの定義域にまとめて置き、伝播する (候補を順に回してノードに入れた場合の上の見積もり)
    if !acc.is_empty() {
        let r = (!root) as usize * 4;
        N[r + 3].fetch_add(acc.len() as u64, Relaxed);
        let t0 = std::time::Instant::now();
        let res = no_ticks(|| {
            let pos = nd.dom.stack_len();
            for &(k, l, u) in &acc {
                nd.dom.tighten_lower(p, k, l);
                nd.dom.tighten_upper(p, k, u);
            }
            let ok = !nd.dom.infeasible && nd.dom.propagate(p);
            let c = if ok { changed(nd, p, pos, usize::MAX).len() } else { 0 };
            nd.dom.backtrack_to(p, pos);
            (ok, c)
        });
        T[r + 2].fetch_add(t0.elapsed().as_nanos() as u64, Relaxed);
        if res.0 {
            N[r + 1].fetch_add(res.1 as u64, Relaxed);
        } else {
            N[r + 2].fetch_add(1, Relaxed);
        }
    }
}

/// 強分枝のノードの終わり (分枝する列 `chosen` が決まった)
pub(crate) fn finish(p: &MipProblem, chosen: Option<usize>) {
    NODE.with(|n| {
        if let Some(mut nd) = n.borrow_mut().take() {
            classify(&mut nd, p, chosen, false);
        }
    });
}

/// 分枝せずに終わった (刈り・解き直し) ノードの候補を数える (同じ求解の次の強分枝の始めで呼ぶ)
fn flush_pending(p: &MipProblem) {
    NODE.with(|n| {
        if let Some(mut nd) = n.borrow_mut().take() {
            classify(&mut nd, p, None, true);
        }
    });
}

/// `solve_mip` の終わりの 1 行 (切なら None)。出した後は 0 に戻す
pub(crate) fn line() -> Option<String> {
    if !on() {
        return None;
    }
    // 残り (分枝せずに終わった最後のノード) は捨てる (数えるのは次の強分枝の始め)
    NODE.with(|n| n.borrow_mut().take());
    let mut parts = Vec::new();
    for (ri, r) in ["root", "tree"].iter().enumerate() {
        for (ci, c) in ["chosen", "other", "unbranched"].iter().enumerate() {
            for (ai, a) in ARMS.iter().enumerate() {
                let body: Vec<String> = KEYS.iter().enumerate().map(|(k, nm)| format!("\"{nm}\":{}", C[((ri * 3 + ci) * 3 + ai) * NK + k].swap(0, Relaxed))).collect();
                parts.push(format!("\"{r}_{c}_{a}\":{{{}}}", body.join(",")));
            }
        }
        let n = |k: usize| N[ri * 4 + k].swap(0, Relaxed);
        let t = |k: usize| T[ri * 4 + k].swap(0, Relaxed) as f64 / 1e6;
        parts.push(format!(
            "\"{r}_sb_nodes\":{},\"{r}_acc_tight\":{},\"{r}_acc_pruned\":{},\"{r}_acc_in\":{},\"{r}_lp_ms\":{:.1},\"{r}_r_ms\":{:.1},\"{r}_prop_ms\":{:.1},\"{r}_clone_ms\":{:.1}",
            n(0), n(1), n(2), n(3), t(0), t(1), t(2), t(3)
        ));
    }
    Some(format!("SBLPP {{{}}}", parts.join(",")))
}

/// 試作 `ENOMOTO_MIP_SBLPP=1` (既定は切、analysis/sblpp_20261223 の 4 節): 強分枝で両側が最適まで解けた候補ごとに、子の被約費用の締め → 伝播 (RP) の
/// 共通の締めをノードの定義域に置く (順に積み上げ、次の候補の子にも効く)。伝播で片側の子が閉じたら分けた列をもう片方に固定し、両側とも閉じたら刈る。
/// 候補を回し終えたら、ノードの LP 解が新しい境界から外れたときだけ解き直す。子の LP・点数は変えない
pub(crate) fn proto_on() -> bool {
    env_str!("ENOMOTO_MIP_SBLPP").is_some_and(|v| !v.is_empty() && v != "0")
}

/// 試作の数え: [候補 (やり直しも数える), 共通の締めを置いた候補, 置いた境界, 片側が閉じて分けた列を締めた, 両側が閉じて刈った, 解き直し (LP 解が外れた),
/// 置いた強分枝のノード, 前の固定で固定されて飛ばした候補, やり直しの周, やり直しで置いた境界, ノード全体の伝播で矛盾して刈った, ノード全体の伝播で増えた境界]
static P: [AtomicU64; 20] = [const { AtomicU64::new(0) }; 20];

thread_local! {
    /// 試作の数え: 根のノードの共通の締めで新たに固定された整数列 (この求解の間、根が何度来ても足していく)
    /// (問題の番地, 列の集まり)。再スタートで問題が替わったら空にする (列の番号が変わる)
    static ROOTFIX: RefCell<(usize, crate::fixhash::HashSet<usize>)> = RefCell::new((0, crate::fixhash::HashSet::default()));
}

/// [`ROOTFIX`] に `cols` を足し、そのうちまだ大域で固定されていない (`open`) 列の数を返す
pub(crate) fn root_fix_add(p: &MipProblem, cols: &[usize], open: &dyn Fn(usize) -> bool) -> usize {
    ROOTFIX.with(|s| {
        let mut g = s.borrow_mut();
        let addr = p as *const MipProblem as usize;
        if g.0 != addr {
            *g = (addr, crate::fixhash::HashSet::default());
        }
        let s = &mut g.1;
        s.extend(cols.iter().copied());
        s.iter().filter(|&&c| open(c)).count()
    })
}

pub(crate) fn proto_max(k: usize, v: u64) {
    P[k].fetch_max(v, Relaxed);
}

/// 試作の文字: `n` = 数えるだけで何も置かない (経路が既定と同じかの確かめ用)、`1` = 候補を 1 周だけ、`2` = 1 周の後、取っておいた子の締めで前の候補を固定が増えなくなるまでやり直す
pub(crate) fn proto_mode() -> char {
    env_str!("ENOMOTO_MIP_SBLPP").and_then(|v| v.chars().next()).unwrap_or('1')
}

pub(crate) fn proto_add(k: usize, v: u64) {
    P[k].fetch_add(v, Relaxed);
}

/// 子の RP (試作では強分枝のノードの定義域の写しに掛ける): 定義域 `dom` に `j` の分枝の境界と `r` を置いて伝播し、`pos` から後に締まった整数列 (`j` を除く) を返して戻す。閉じたら None
pub(crate) fn rp_side(dom: &mut Domain, p: &MipProblem, j: usize, jlo: f64, jup: f64, r: &Bd) -> Option<Bd> {
    let (lo0, up0) = (dom.lo.clone(), dom.up.clone());
    let pos = dom.stack_len();
    dom.tighten_lower(p, j, jlo);
    dom.tighten_upper(p, j, jup);
    for &(k, l, u) in r {
        dom.tighten_lower(p, k, l);
        dom.tighten_upper(p, k, u);
    }
    let ok = !dom.infeasible && dom.propagate(p);
    let out = ok.then(|| {
        let mut cs: Vec<usize> = dom.changes_since(pos).map(|(c, _, _)| c).filter(|&c| c != j && p.is_int[c]).collect();
        cs.sort_unstable();
        cs.dedup();
        cs.into_iter().filter(|&c| dom.lo[c] > lo0[c] || dom.up[c] < up0[c]).map(|c| (c, dom.lo[c], dom.up[c])).collect()
    });
    dom.backtrack_to(p, pos);
    out
}

/// 両側の共通の締め (どちらの側にも出る列だけ、境界の和集合が `lo`・`up` より締まるもの)
pub(crate) fn hull(a: &Bd, b: &Bd, lo: &[f64], up: &[f64]) -> Bd {
    let mb = to_map(b);
    let mut out: Bd = a
        .iter()
        .filter_map(|&(k, la, ua)| {
            let &(lb, ub) = mb.get(&k)?;
            let (l, u) = (la.min(lb), ua.max(ub));
            (l > lo[k] || u < up[k]).then_some((k, l, u))
        })
        .collect();
    out.sort_unstable_by_key(|e| e.0);
    out
}

/// 試作の `solve_mip` の終わりの 1 行 (切なら None)
pub(crate) fn proto_line() -> Option<String> {
    if !proto_on() {
        return None;
    }
    let k = ["cands", "cands_placed", "bounds_placed", "fixed_by_closed_side", "pruned_both_closed", "resolves", "sb_nodes_placed", "skipped_fixed", "redo_passes", "redo_placed", "pruned_by_node_prop", "node_prop_bounds", "ns_child_lp", "ns_rc", "ns_rp_side", "ns_node_prop", "ns_clone", "iterlim_children", "root_fixed_int", "root_restart_flip"];
    let body: Vec<String> = k.iter().enumerate().map(|(i, n)| format!("\"{n}\":{}", P[i].swap(0, Relaxed))).collect();
    Some(format!("SBLPP_PROTO {{{}}}", body.join(",")))
}
