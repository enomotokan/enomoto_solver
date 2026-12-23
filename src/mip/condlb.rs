//! 試作 `ENOMOTO_MIP_REGPROBE` の `l` (既定は切、analysis/regprobe_20261208 の追加その 3): 条件つきの下界の溜め。
//!
//! 「条件 cond (境界の文字の「かつ」) の下では目的値 ≥ bound」の知識を溜め、暫定解が良くなって刈りの上限 `lim` が bound 以下になったら、
//! cond の否定を取り出す (cond の下に上限より良い解はない)。LP は解き直さない (根の被約費用の固定を暫定解の更新ごとにかけ直すのと同じ形)。
//! - 長さ 1 の条件 → 反対側の大域の境界 (固定)。長さ 2 以上 → 節 (成り立たない文字の組) を木の衝突の溜めに入れる (全スレッドと LCG に渡る)。
//! - 知識の印 ([`super::knowscope`]): 下界を導いたときの刈りの上限 `u0` (定数項を含む。導くのに打ち切り値に頼った可能性があるので、
//!   安全側でその時点の上限) を持ち、否定の印は Below(min(bound + 定数項, u0))。
//! - 条件の整理: 大域で成り立つ文字は落とし、大域で成り立たない文字を含む知識は捨てる (その条件の下に解はない)。
//! - 溜めは下界の大きい順のヒープ (上限なし)。長さ 1 の条件は文字ごとに最大の下界だけを持つ。
//! - 出どころごとに数える: 溜めた数・そのうち u0 が有限の数・取り出した数 (長さ 1・2・3 以上)・手間 (ticks)。後で効いた回数は
//!   木の衝突の溜めの数え (KNOWSCOPE の `cond_lb`) に任せる。
//! - 再スタートでは捨てる (Solver を作り直す。固定は大域の境界として前処理に入る)。
use super::conflict_pool::Lit;
use std::collections::BinaryHeap;
use crate::fixhash::HashMap;

/// 出どころ
#[derive(Clone, Copy, Debug)]
pub(crate) enum Src {
    /// GAP1 の LP プロービングの生き残った子 (`u`)
    Gap1 = 0,
    /// 領域の組の LP (`c`)
    Region,
    /// 根の強分枝の生き残った子
    Strong,
}
pub(crate) const NSRC: usize = 3;
pub(crate) const SRC_NAMES: [&str; NSRC] = ["gap1", "region", "strong"];

/// 溜めの 1 件 (下界は定数項なし)
#[derive(Clone, Debug)]
pub(crate) struct Item {
    pub cond: Vec<Lit>,
    pub bound: f64,
    pub u0: f64,
    pub src: Src,
}

struct Key(f64, usize);
impl PartialEq for Key {
    fn eq(&self, o: &Self) -> bool {
        self.0.total_cmp(&o.0).is_eq() && self.1 == o.1
    }
}
impl Eq for Key {}
impl PartialOrd for Key {
    fn partial_cmp(&self, o: &Self) -> Option<std::cmp::Ordering> {
        Some(self.cmp(o))
    }
}
impl Ord for Key {
    fn cmp(&self, o: &Self) -> std::cmp::Ordering {
        self.0.total_cmp(&o.0).then(o.1.cmp(&self.1))
    }
}

/// 溜め
#[derive(Default)]
pub(crate) struct CondLb {
    items: Vec<Option<Item>>,
    heap: BinaryHeap<Key>,
    /// 長さ 1 の条件: 文字 → 置いた番号 (文字ごとに最大の下界だけ)
    single: HashMap<(usize, bool, u64), usize>,
    /// 出どころごと [溜めた, u0 が有限, 取り出した長さ 1, 長さ 2, 長さ 3 以上, 手間 (ticks の整数)]
    pub st: [[u64; 6]; NSRC],
}

/// 切り替え (`ENOMOTO_MIP_REGPROBE` の `l`)
pub(crate) fn on() -> bool {
    super::regprobe::has('l')
}

impl CondLb {
    pub(crate) fn len(&self) -> usize {
        self.heap.len()
    }

    /// 長さ 1 の条件 `l` の下界 (定数項なし。なければ `None`)。領域が `l` を含意するなら、その領域の下界にも使える
    /// (HEAD5 の依頼 (d)、[`super::regprobe::Stage::other`])
    pub(crate) fn single_bound(&self, l: &Lit) -> Option<f64> {
        let k = *self.single.get(&(l.0, l.1, l.2.to_bits()))?;
        self.items.get(k).and_then(|o| o.as_ref()).map(|it| it.bound)
    }

    /// 手間を数える
    pub(crate) fn note_ticks(&mut self, src: Src, ticks: f64) {
        self.st[src as usize][5] += ticks.max(0.0) as u64;
        super::regprobe::st_add(super::regprobe::L0 + 6 * src as usize + 5, ticks.max(0.0) as u64);
    }

    /// 溜める。条件は呼び手が大域の境界で整理しておく (空の条件は入れない)
    pub(crate) fn push(&mut self, mut it: Item) {
        if it.cond.is_empty() || !it.bound.is_finite() {
            return;
        }
        it.cond.sort_by(|a, b| a.0.cmp(&b.0).then(a.1.cmp(&b.1)).then(a.2.total_cmp(&b.2)));
        let s = it.src as usize;
        if it.cond.len() == 1 {
            let l = it.cond[0];
            let key = (l.0, l.1, l.2.to_bits());
            if let Some(&k) = self.single.get(&key) {
                if let Some(old) = self.items[k].as_mut() {
                    if old.bound >= it.bound {
                        return;
                    }
                    // 古い方を消して置き直す (ヒープの古い鍵は取り出しで読み飛ばす)
                    self.items[k] = None;
                }
            }
            self.single.insert(key, self.items.len());
        }
        self.st[s][0] += 1;
        self.st[s][1] += u64::from(it.u0.is_finite());
        super::regprobe::st_add(super::regprobe::L0 + 6 * s, 1);
        super::regprobe::st_add(super::regprobe::L0 + 6 * s + 1, u64::from(it.u0.is_finite()));
        self.heap.push(Key(it.bound, self.items.len()));
        self.items.push(Some(it));
    }

    /// 刈りの上限 `lim` (定数項なし) 以上の下界の知識を全部取り出す
    pub(crate) fn take_dead(&mut self, lim: f64) -> Vec<Item> {
        let mut out = Vec::new();
        while let Some(top) = self.heap.peek() {
            if !(top.0 >= lim) {
                break;
            }
            let k = self.heap.pop().unwrap().1;
            if let Some(it) = self.items[k].take() {
                if it.cond.len() == 1 {
                    let l = it.cond[0];
                    self.single.remove(&(l.0, l.1, l.2.to_bits()));
                }
                let s = it.src as usize;
                self.st[s][2 + it.cond.len().min(3) - 1] += 1;
                super::regprobe::st_add(super::regprobe::L0 + 6 * s + 2 + it.cond.len().min(3) - 1, 1);
                out.push(it);
            }
        }
        out
    }
}

/// 条件を大域の境界 `glo`・`gup` で整理する: 大域で成り立つ文字を落とし、成り立たない文字があれば `None` (その条件の下に解はない)
pub(crate) fn simplify(cond: &[Lit], glo: &[f64], gup: &[f64]) -> Option<Vec<Lit>> {
    let mut out = Vec::with_capacity(cond.len());
    for &(j, is_up, v) in cond {
        if is_up {
            // x_j ≤ v
            if gup[j] <= v {
                continue;
            }
            if glo[j] > v {
                return None;
            }
        } else {
            if glo[j] >= v {
                continue;
            }
            if gup[j] < v {
                return None;
            }
        }
        out.push((j, is_up, v));
    }
    Some(out)
}

/// 証明の行 `Σ a x ≤ rhs` (定義域 `lo`・`up` で破れている) から節 (成り立たない文字の組) を作る。連続列は大域の境界 `glo`・`gup` で
/// 最小活動量に入れ (無限なら作らない)、整数列は定義域の文字から始め、大域の境界に戻しても最小活動量が右辺を誤差の見積もりを越えて
/// 超えたままのものを、外す幅の小さい順に落とす ([`super::lcgthread`] の `proof_nogood` と同じ作り。大域の境界を引数にした版)。
/// 全部落ちたら空の節 (大域で破れている) を返す
pub(crate) fn proof_nogood(is_int: &[bool], coefs: &[(usize, f64)], rhs: f64, lo: &[f64], up: &[f64], glo: &[f64], gup: &[f64]) -> Option<Vec<Lit>> {
    let mut minact = 0.0f64;
    let mut err = 0.0f64;
    let mut cand: Vec<(f64, Lit)> = Vec::new();
    for &(j, a) in coefs {
        let (b, g) = if a > 0.0 { (lo[j], glo[j]) } else { (up[j], gup[j]) };
        if is_int[j] {
            if !b.is_finite() {
                return None;
            }
            minact += a * b;
            err += a.abs() * (1.0 + b.abs());
            let gain = a * b - a * g;
            if gain > 0.0 {
                cand.push((gain, (j, a < 0.0, b)));
            }
        } else {
            if !g.is_finite() {
                return None;
            }
            minact += a * g;
            err += a.abs() * (1.0 + g.abs());
        }
    }
    let tol = 1e-9 * (err + rhs.abs());
    let mut slack = minact - rhs - tol;
    if !(slack > 0.0 && slack.is_finite()) {
        return None;
    }
    cand.sort_by(|x, y| x.0.total_cmp(&y.0).then(x.1 .0.cmp(&y.1 .0)));
    let mut c: Vec<Lit> = Vec::new();
    for (gain, l) in cand {
        if gain.is_finite() && gain < slack {
            slack -= gain;
        } else {
            c.push(l);
        }
    }
    Some(c)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn condlb_take_and_single_max() {
        let mut s = CondLb::default();
        s.push(Item { cond: vec![(0, true, 0.0)], bound: 5.0, u0: 10.0, src: Src::Gap1 });
        s.push(Item { cond: vec![(0, true, 0.0)], bound: 7.0, u0: 10.0, src: Src::Gap1 });
        s.push(Item { cond: vec![(0, true, 0.0)], bound: 6.0, u0: 10.0, src: Src::Gap1 });
        s.push(Item { cond: vec![(1, false, 1.0), (2, true, 0.0)], bound: 4.0, u0: f64::INFINITY, src: Src::Region });
        assert_eq!(s.take_dead(8.0).len(), 0);
        let t = s.take_dead(6.5);
        assert_eq!(t.len(), 1);
        assert_eq!(t[0].bound, 7.0);
        let t = s.take_dead(1.0);
        assert_eq!(t.len(), 1);
        assert_eq!(t[0].cond.len(), 2);
        assert_eq!(s.st[0][0], 2);
        assert_eq!(s.st[1][1], 0);
    }

    #[test]
    fn condlb_nogood_drops_global_literals() {
        // x0 + x1 + x2 ≤ 1 の破れ: 定義域 x0 = x1 = 1 (x2 は大域の 0..1)。大域 0..1 のとき、節は x0 ≥ 1 ∧ x1 ≥ 1
        let is_int = [true, true, true];
        let c = proof_nogood(&is_int, &[(0, 1.0), (1, 1.0), (2, 1.0)], 1.0, &[1.0, 1.0, 0.0], &[1.0, 1.0, 1.0], &[0.0; 3], &[1.0; 3]).unwrap();
        assert_eq!(c.len(), 2);
        // x0 が大域で 1 なら、x0 の文字は落ちる
        let c = proof_nogood(&is_int, &[(0, 1.0), (1, 1.0), (2, 1.0)], 1.0, &[1.0, 1.0, 0.0], &[1.0, 1.0, 1.0], &[1.0, 0.0, 0.0], &[1.0; 3]).unwrap();
        assert_eq!(c, vec![(1, false, 1.0)]);
        assert_eq!(simplify(&[(0, false, 1.0), (1, true, 0.0)], &[1.0, 0.0], &[1.0, 1.0]), Some(vec![(1, true, 0.0)]));
        assert_eq!(simplify(&[(0, true, 0.0)], &[1.0], &[1.0]), None);
    }
}
