//! 静的なオービトープの行の順 (辞書順の向き) を、入力の並びでなく問題の中身で選ぶ試作 `ENOMOTO_MIP_ORBDIR` (既定は切。analysis/perm_orbdir_20261227)。
//!
//! 静的なオービトープ (`ENOMOTO_MIP_ORBPP` の `cond`) は、行を列番号の順に並べて根で `x_{i,c} = 0` (c > i) を固定する。どの行を先に置くかで
//! 固定できる列の数が変わる (graph20-20-1rand は ×1 が 870 列、行と列を並べ替えると 762・773 列)。
//! 値の文字:
//! - `g`: 行を 1 つずつ、次に置いたときの固定 (`x_{i,c} = 0`・行の伝播・オービトープの固定) が一番多いものを貪欲に選ぶ。
//! - `s`: 数えずに、列の非零の数・目的の係数・色の細分化の値の順 (同点の崩し方は `g` も同じ)。
//! - `a`: 固定が既定の順より増えなくても採る (診断用)。
//!
//! 正しさ: 列の入れ替えは全体の対称性なので、行をどの順で並べても「その順の辞書式で列を並べた解」が必ず 1 つはある。順は、このオービトープを使った
//! 固定を 1 つも入れていない写しの上で 1 度だけ決め、以後は `Orbitope::vars` の並びとして根の固定・木の固定・解の並べ替えの全部が同じ順を使う。
//! 貪欲に選ぶ途中の固定は、選んだ行を先頭に置いた順でだけ正しいので、選んだ行の後ろに残りを足すだけで、前の行は入れ替えない。
use super::domain::{self, Domain};
use super::problem::MipProblem;
use super::symmetry::{self, mix, Orbitope};

fn has(c: char) -> bool {
    env_str!("ENOMOTO_MIP_ORBDIR").is_some_and(|v| v != "0" && v != "off" && v.contains(c))
}

pub(super) fn on() -> bool {
    has('g') || has('s')
}

pub(super) fn always() -> bool {
    has('a')
}

/// 数えの控え。捨てるときに [`Self::restore`] で戻すと、試しの手間を数えなかったことになる (道筋が既定と同じになる)
pub(super) struct Meter(crate::ticks::Snap, [u64; 4]);

impl Meter {
    pub(super) fn new() -> Self {
        Meter(crate::ticks::snap(), domain::work_counters())
    }
    pub(super) fn restore(&self) {
        crate::ticks::restore(&self.0);
        domain::set_work_counters(self.1);
    }
}

/// 列の色 (並びによらない値): 目的・境界・整数性から始めて、行と列を交互に塗り直す。回数は色の種類が増えなくなるまで
fn colors(p: &MipProblem) -> Vec<u64> {
    let b = |v: f64| if v == 0.0 { 0 } else { v.to_bits() };
    let mut col: Vec<u64> = (0..p.n).map(|j| mix(mix(mix(b(p.cost[j]), b(p.col_lo[j])), b(p.col_up[j])), p.is_int[j] as u64)).collect();
    let mut row: Vec<u64> = (0..p.m).map(|i| mix(b(p.row_lo[i]), b(p.row_up[i]))).collect();
    let fold = |h: u64, buf: &mut Vec<u64>| {
        buf.sort_unstable();
        buf.iter().fold(h, |h, &v| mix(h, v))
    };
    let mut buf: Vec<u64> = Vec::new();
    let mut prev = 0;
    loop {
        for i in 0..p.m {
            buf.clear();
            buf.extend(p.rows[i].iter().map(|&(j, a)| mix(col[j], b(a))));
            row[i] = fold(row[i], &mut buf);
        }
        for j in 0..p.n {
            buf.clear();
            buf.extend(p.cols[j].iter().map(|&(i, a)| mix(row[i], b(a))));
            col[j] = fold(col[j], &mut buf);
        }
        let mut all = col.clone();
        all.sort_unstable();
        all.dedup();
        if all.len() <= prev {
            return col;
        }
        prev = all.len();
    }
}

/// `dom` で、静的なオービトープ `o` の固定と行の伝播を変わらなくなるまで繰り返す。矛盾すれば偽。`work` に見たオービトープの成分の数を足す
fn close(p: &MipProblem, dom: &mut Domain, o: &Orbitope, work: &mut u64) -> bool {
    loop {
        *work += (o.vars.len() * o.vars[0].len()) as u64;
        if dom.infeasible || !dom.propagate(p) {
            return false;
        }
        let Some(mut f) = symmetry::orbitopal_fixing(o, &dom.lo, &dom.up) else { return false };
        f.retain(|&(j, v)| dom.lo[j] != v || dom.up[j] != v);
        if f.is_empty() {
            return true;
        }
        for (j, v) in f {
            dom.tighten_lower(p, j, v);
            dom.tighten_upper(p, j, v);
        }
    }
}

/// 記録の `pos` 番目から後に新しく固定された整数列の数
fn fixed_since(p: &MipProblem, dom: &Domain, pos: usize) -> usize {
    let mut c: Vec<usize> = dom.changed_since(pos).filter(|&j| p.is_int[j] && dom.lo[j] == dom.up[j]).collect();
    c.sort_unstable();
    c.dedup();
    c.len()
}

/// 静的にするオービトープ `o` (行は全部パッキング) の行の順。`dom` は、ほかのオービトープの固定だけが入った定義域で、選んだ順の固定を足して返す。
/// 選ぶのは `x_{i,c} = 0` (c > i) が出る先頭の「列の数 - 1」行だけ (supportcase18 の 1100×9 で全部の行を選ぶと 30 秒かかった)。残りと、
/// 手間 (走査した行の長さ + オービトープの成分の数) が `cap` を越えた後は、同点の崩し方の順。
/// どの位置でも候補の固定の数に差が付かなければ、数えは何も教えていないので `None` (今の順のまま。misc07 は全部同点で、同点の崩し方の順に替えると
/// 1T で 1.5〜1.9 倍遅くなる並びがあった)
fn order(p: &MipProblem, dom: &mut Domain, o: &Orbitope, color: &[u64], greedy: bool, cap: u64) -> Option<Vec<usize>> {
    let (r, s) = (o.vars.len(), o.vars[0].len());
    let mut left: Vec<usize> = (0..r).collect();
    left.sort_by(|&a, &b| {
        let (x, y) = (o.vars[a][0], o.vars[b][0]);
        p.cols[y].len().cmp(&p.cols[x].len()).then(p.cost[y].abs().total_cmp(&p.cost[x].abs())).then(color[x].cmp(&color[y]))
    });
    if !greedy {
        return Some(left);
    }
    let mut decided = false;
    let mut ord: Vec<usize> = Vec::with_capacity(r);
    // 位置 i に行 k を置いたときの固定。矛盾すれば偽
    let mut work = 0u64;
    let place = |dom: &mut Domain, ord: &[usize], k: usize, work: &mut u64| -> bool {
        for &j in o.vars[k].iter().skip(ord.len() + 1) {
            dom.tighten_upper(p, j, 0.0);
        }
        let mut rows = ord.to_vec();
        rows.push(k);
        close(p, dom, &o.sub_rows(&rows), work)
    };
    while ord.len() + 1 < s && !left.is_empty() && dom.debug_work() + work < cap && !super::presolve_late() {
        let mut best: Option<(usize, usize)> = None;
        for (t, &k) in left.iter().enumerate() {
            let pos = dom.stack_len();
            let ok = place(dom, &ord, k, &mut work);
            let n = if ok { fixed_since(p, dom, pos) } else { usize::MAX };
            dom.backtrack_to(p, pos);
            decided |= best.is_some_and(|b| n != b.0);
            if best.is_none_or(|b| n > b.0) {
                best = Some((n, t));
            }
            if dom.debug_work() + work >= cap {
                break;
            }
        }
        let k = left.remove(best.unwrap().1);
        let ok = place(dom, &ord, k, &mut work);
        ord.push(k);
        // 矛盾 (問題が実行不能)
        if !ok {
            break;
        }
    }
    ord.extend(left);
    decided.then_some(ord)
}

/// `q0` (静的な固定を入れる前の問題) の上で、`orbs` のうち `pick` の付いたもの (まだ静的でなく、行は全部パッキング) の行を並べ直す。順が 1 つでも変われば真
pub(super) fn reorder(q0: &MipProblem, orbs: &mut [Orbitope], pick: &[bool], cap: u64, verbose: bool) -> bool {
    let color = colors(q0);
    let mut dom = Domain::new(q0);
    let end = dom.debug_work() + cap;
    let mut changed = false;
    for (o, _) in orbs.iter_mut().zip(pick).filter(|(_, &b)| b) {
        if dom.infeasible || !dom.propagate(q0) {
            break;
        }
        let pos = dom.stack_len();
        let Some(ord) = order(q0, &mut dom, o, &color, has('g'), end) else {
            // 使わない順の固定は、次のオービトープの数えに残さない
            dom.backtrack_to(q0, pos);
            if verbose {
                eprintln!("MIP: symmetry: ORBDIR: {}x{}: the counts do not tell the rows apart, the order is kept", o.vars.len(), o.vars[0].len());
            }
            continue;
        };
        if verbose {
            eprintln!("MIP: symmetry: ORBDIR: {}x{} row order {:?}", o.vars.len(), o.vars[0].len(), &ord[..ord.len().min(40)]);
        }
        if ord.iter().enumerate().any(|(i, &k)| i != k) {
            let swaps = std::mem::take(&mut o.swaps);
            *o = o.sub_rows(&ord);
            o.swaps = swaps;
            changed = true;
        }
    }
    changed
}

#[cfg(test)]
mod tests {
    use super::*;

    fn orb(r: usize, s: usize) -> Orbitope {
        Orbitope {
            vars: (0..r).map(|i| (0..s).map(|c| i * s + c).collect()).collect(),
            packing: true,
            row_packing: vec![true; r],
            swaps: Vec::new(),
            local: false,
            static_pp: true,
            hidden: Default::default(),
        }
    }

    /// 0-1 列 3×3、行ごとに和 1、行 0 と行 2 は同じ列で同時に 1 にできない。行 1 は列の非零が多いので同点の崩し方では先頭だが、固定を数えると
    /// 行 0・行 2 が先 (x_{0,0} = 1 → x_{2,0} = 0 → x_{2,1} = 1)
    #[test]
    fn greedy_puts_the_conflicting_rows_first() {
        let v = |i: usize, c: usize| 3 * i + c;
        let mut rows: Vec<Vec<(usize, f64)>> = (0..3).map(|i| (0..3).map(|c| (v(i, c), 1.0)).collect()).collect();
        rows.extend((0..3).map(|c| vec![(v(0, c), 1.0), (v(2, c), 1.0)]));
        rows.extend((0..3).map(|_| (0..3).map(|c| (v(1, c), 1.0)).collect::<Vec<_>>()));
        let mut lo = vec![1.0; 3];
        lo.extend([f64::NEG_INFINITY; 6]);
        let mut up = vec![1.0; 6];
        up.extend([5.0; 3]);
        let p = MipProblem::from_rows(vec![0.0; 9], vec![1.0; 9], vec![0.0; 9], 0.0, 1.0, vec![true; 9], rows, lo, up);
        let color = colors(&p);
        assert_eq!((color[v(0, 0)], color[v(1, 0)] == color[v(0, 0)]), (color[v(2, 1)], false));
        let mut dom = Domain::new(&p);
        assert_eq!(order(&p, &mut dom, &orb(3, 3), &color, false, u64::MAX).unwrap()[0], 1);
        let mut ord = order(&p, &mut dom, &orb(3, 3), &color, true, u64::MAX).unwrap();
        assert_eq!((dom.lo[v(ord[0], 0)], dom.lo[v(ord[1], 1)]), (1.0, 1.0));
        assert_eq!(ord.pop(), Some(1));
        ord.sort_unstable();
        assert_eq!(ord, [0, 2]);
    }

    /// 行どうしの結びつきがなければ、どの行を置いても固定の数は同じなので、順を変えない
    #[test]
    fn ties_everywhere_keep_the_order() {
        let mut rows: Vec<Vec<(usize, f64)>> = (0..4).map(|i| (0..3).map(|c| (3 * i + c, 1.0)).collect()).collect();
        rows.push((0..3).map(|c| (9 + c, 1.0)).collect());
        let p = MipProblem::from_rows(vec![0.0; 12], vec![1.0; 12], vec![0.0; 12], 0.0, 1.0, vec![true; 12], rows, vec![f64::NEG_INFINITY; 5], vec![1.0, 1.0, 1.0, 1.0, 5.0]);
        let mut dom = Domain::new(&p);
        assert_eq!(order(&p, &mut dom, &orb(4, 3), &colors(&p), true, u64::MAX), None);
    }
}
