//! 診断 `ENOMOTO_MIP_SBLPP_DIAG=1` (既定は切、analysis/sblpp_20261223): 強分枝の両側の子の LP の被約費用から出る固定・締めのうち、
//! 両方の子に共通するもの (境界の和集合: 下限は小さい方、上限は大きい方) を数え、`solve_mip` の終わりに 1 行 (`SBLPP {...}`) 出す。
//! 道筋は変えない (定義域にも LP にも触れず、読んで数えるだけ。時間は壁時計で測るが、判断には使わない)。主の木だけ、
//! 子の LP が最適まで解けた (`Optimal`) 子だけを使う (反復の上限で止まった子は値も双対も最後のものでないので使わない)。
//! 固定の判定はノードの被約費用の固定 ([`super::solver`] の `local_redcost_fixing`) と同じ式・許容: 下限にいる非基底の整数列で d > 1e-7 なら
//! 上限を floor(lo + gap / d + FEASTOL) に、上限にいて d < -1e-7 なら下限を ceil(up - gap / (-d) - FEASTOL) に (gap = 打ち切り値 − 子の値)。

use super::domain::FEASTOL;
use super::lp::{Basis, VarStatus};
use std::cell::RefCell;
use std::collections::HashMap;
use std::sync::atomic::{AtomicU64, Ordering::Relaxed};

/// 数えるか
pub(crate) fn on() -> bool {
    env_str!("ENOMOTO_MIP_SBLPP_DIAG").is_some_and(|v| !v.is_empty() && v != "0")
}

/// 被約費用で締まる整数列の境界 (列, 新しい下限, 新しい上限)。`lo`・`up` は今の LP の列の境界、`gap` = 打ち切り値 − LP の値 (定数項込み)
pub(crate) fn rc_bounds(is_int: &[bool], lo: &dyn Fn(usize) -> f64, up: &dyn Fn(usize) -> f64, b: &Basis, d: &[f64], gap: f64) -> Vec<(usize, f64, f64)> {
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

/// [根, 木] × [選んだ列, 選ばなかった候補, 分枝せずに終わったノードの候補] × 数え
/// 数え: 0 両側が最適まで解けた候補, 1 共通の締めのある候補, 2 共通の締め (列の数), 3 うち 0-1 列の固定, 4 うち一般整数の締め (固定を含む),
/// 5 うちノードの被約費用でも出ない (ノードの LP の被約費用の固定より強い), 6 うち選んだ列の両方の子でも同じかそれより強く締まる (後で出る、選ばなかった候補だけ),
/// 7 うちノードの LP 解を切る (5 のうち、x がその境界の外), 8 ノードの被約費用で締まる列の数 (ノードごと、[選んだ] の欄にだけ足す), 9 強分枝をしたノード
const NK: usize = 10;
static C: [AtomicU64; 2 * 3 * NK] = [const { AtomicU64::new(0) }; 2 * 3 * NK];
/// [根, 木] × [子の LP を解いた秒 (ns), この数えの秒 (ns)]
static T: [AtomicU64; 4] = [const { AtomicU64::new(0) }; 4];

fn add(root: bool, cls: usize, k: usize, v: u64) {
    C[((!root) as usize * 3 + cls) * NK + k].fetch_add(v, Relaxed);
}

/// 子の LP の秒を足す
pub(crate) fn add_lp_time(root: bool, ns: u64) {
    T[(!root) as usize * 2].fetch_add(ns, Relaxed);
}

/// この数えの秒を足す
pub(crate) fn add_diag_time(root: bool, ns: u64) {
    T[(!root) as usize * 2 + 1].fetch_add(ns, Relaxed);
}

struct Node {
    root: bool,
    lo: Vec<f64>,
    up: Vec<f64>,
    x: Vec<f64>,
    is01: Vec<bool>,
    node_rc: HashMap<usize, (f64, f64)>,
    /// 候補の列 → [下の子, 上の子] の締め (最適まで解けた子だけ Some)
    sides: HashMap<usize, [Option<Vec<(usize, f64, f64)>>; 2]>,
}

thread_local! {
    static NODE: RefCell<Option<Node>> = const { RefCell::new(None) };
}

/// 強分枝のノードの始め (LP はノードの LP)。前のノードの残り (分枝せずに終わった) を数えてから始める
pub(crate) fn begin(root: bool, lo: &[f64], up: &[f64], is_int: &[bool], x: Vec<f64>, node_rc: Vec<(usize, f64, f64)>) {
    flush_pending();
    let is01 = (0..lo.len()).map(|k| is_int[k] && lo[k] == 0.0 && up[k] == 1.0).collect();
    add(root, 0, 9, 1);
    add(root, 0, 8, node_rc.len() as u64);
    let node_rc = node_rc.into_iter().map(|(k, l, u)| (k, (l, u))).collect();
    NODE.with(|n| *n.borrow_mut() = Some(Node { root, lo: lo.to_vec(), up: up.to_vec(), x, is01, node_rc, sides: HashMap::new() }));
}

/// 候補 `j` の子 (`side` 0 = 下、1 = 上) の締めを置く
pub(crate) fn child(j: usize, side: usize, list: Vec<(usize, f64, f64)>) {
    NODE.with(|n| {
        if let Some(nd) = n.borrow_mut().as_mut() {
            nd.sides.entry(j).or_insert([None, None])[side] = Some(list);
        }
    });
}

/// 候補 `j` の両側の共通の締め (列, 下限, 上限)。両側とも最適まで解けていなければ None。`j` 自身は数えない
fn common(nd: &Node, j: usize, s: &[Option<Vec<(usize, f64, f64)>>; 2]) -> Option<Vec<(usize, f64, f64)>> {
    let (a, b) = (s[0].as_ref()?, s[1].as_ref()?);
    let ma: HashMap<usize, (f64, f64)> = a.iter().map(|&(k, l, u)| (k, (l, u))).collect();
    let mb: HashMap<usize, (f64, f64)> = b.iter().map(|&(k, l, u)| (k, (l, u))).collect();
    let mut out = Vec::new();
    for (&k, &(la, ua)) in &ma {
        if k == j {
            continue;
        }
        let Some(&(lb, ub)) = mb.get(&k) else { continue };
        let (l, u) = (la.min(lb), ua.max(ub));
        if l > nd.lo[k] || u < nd.up[k] {
            out.push((k, l, u));
        }
    }
    out.sort_unstable_by_key(|e| e.0);
    Some(out)
}

fn classify(nd: &Node, chosen: Option<usize>, cls_of: &dyn Fn(usize) -> usize) {
    let root = nd.root;
    // 選んだ列の両方の子の締め (後で出るかの見比べ用)
    let ch = chosen.and_then(|c| nd.sides.get(&c)).and_then(|s| Some((s[0].as_ref()?, s[1].as_ref()?)));
    let ch_map = ch.map(|(a, b)| {
        let f = |v: &Vec<(usize, f64, f64)>| v.iter().map(|&(k, l, u)| (k, (l, u))).collect::<HashMap<_, _>>();
        (f(a), f(b))
    });
    for (&j, s) in &nd.sides {
        let Some(com) = common(nd, j, s) else { continue };
        let cls = cls_of(j);
        add(root, cls, 0, 1);
        if com.is_empty() {
            continue;
        }
        add(root, cls, 1, 1);
        for &(k, l, u) in &com {
            add(root, cls, 2, 1);
            if nd.is01[k] && l == u {
                add(root, cls, 3, 1);
            } else if !nd.is01[k] {
                add(root, cls, 4, 1);
            }
            let (nl, nu) = nd.node_rc.get(&k).copied().unwrap_or((nd.lo[k], nd.up[k]));
            if l > nl || u < nu {
                add(root, cls, 5, 1);
                if nd.x[k] < l - FEASTOL || nd.x[k] > u + FEASTOL {
                    add(root, cls, 7, 1);
                }
            }
            if cls == 1 {
                if let Some((ma, mb)) = &ch_map {
                    let within = |m: &HashMap<usize, (f64, f64)>| m.get(&k).is_some_and(|&(cl, cu)| cl >= l && cu <= u);
                    if within(ma) && within(mb) {
                        add(root, cls, 6, 1);
                    }
                }
            }
        }
    }
}

/// 強分枝のノードの終わり (分枝する列 `chosen` が決まった)
pub(crate) fn finish(chosen: Option<usize>) {
    NODE.with(|n| {
        if let Some(nd) = n.borrow_mut().take() {
            classify(&nd, chosen, &|j| if Some(j) == chosen { 0 } else { 1 });
        }
    });
}

/// 分枝せずに終わった (刈り・解き直し) ノードの候補を数える
fn flush_pending() {
    NODE.with(|n| {
        if let Some(nd) = n.borrow_mut().take() {
            classify(&nd, None, &|_| 2);
        }
    });
}

/// `solve_mip` の終わりの 1 行 (切なら None)。出した後は 0 に戻す
pub(crate) fn line() -> Option<String> {
    if !on() {
        return None;
    }
    flush_pending();
    let names = ["cands_both", "cands_with_common", "common", "fix01", "general", "beyond_node_rc", "later_in_chosen", "cuts_lp_x", "node_rc", "sb_nodes"];
    let mut parts = Vec::new();
    for (ri, r) in ["root", "tree"].iter().enumerate() {
        for (ci, c) in ["chosen", "other", "unbranched"].iter().enumerate() {
            let body: Vec<String> = names.iter().enumerate().map(|(k, nm)| format!("\"{nm}\":{}", C[(ri * 3 + ci) * NK + k].swap(0, Relaxed))).collect();
            parts.push(format!("\"{r}_{c}\":{{{}}}", body.join(",")));
        }
        parts.push(format!("\"{r}_lp_ms\":{:.1},\"{r}_diag_ms\":{:.1}", T[ri * 2].swap(0, Relaxed) as f64 / 1e6, T[ri * 2 + 1].swap(0, Relaxed) as f64 / 1e6));
    }
    Some(format!("SBLPP {{{}}}", parts.join(",")))
}
