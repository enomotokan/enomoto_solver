//! 分解できた基底の控え (`ENOMOTO_MIP_BASIS_BACK`、既定で使う、`=0` で使わない。analysis/singback_20261225)。
//!
//! 根のカットのループでは、数値的に特異に近い基底で周を終えると、効いていないカットを外した後の最初の分解が特異になり、暖かい基底を
//! 受け取れずに全スラック基底から解き直していた (irish-electricity 1 スレッド: 22 周目の LP が 300 秒・17.9 万反復で 5 回とも時間の上限に
//! 当たり、カットを外した後の解き直しも 139 秒、木に入れない)。HiGHS の backtracking basis と同じ考えで、一から分解できた求解の
//! 出発の基底を控えておき、特異で受け取れなかったときだけ、新しい控えから順に今の行に合わせて試す。どれも使えなければ全スラック基底。
//!
//! 行は番号の代わりに通し番号で控えるので、間に行を足しても外しても対応が取れる。控えの後に足した行のスラックは基底に入れ、外した行の
//! スラックは基底から除く。外した行がその基底で効いていた (スラックが非基底) ときは基底の列が余るので、外した行も含む元の基底を
//! 分解し、そのスラックと入れ替える列を軸の大きさで選んで外す (列を理由なく外すと、それだけで特異になりうる)。

use crate::simplex::lu as sparse_lu;
use std::sync::atomic::{AtomicU64, Ordering};

/// 覚えておく控えの数: 直前に分解できた基底と、その 1 つ前
const KEEP: usize = 2;

/// [特異で受け取れなかった回数, 直前の控えで続けた回数, その前の控えで続けた回数, 全スラック基底に落ちた回数] (全スレッド)
static STATS: [AtomicU64; 4] = [const { AtomicU64::new(0) }; 4];

pub(crate) fn on() -> bool {
    env_def!("ENOMOTO_MIP_BASIS_BACK", "1").is_some_and(|v| v != "0")
}

pub(crate) fn stats() -> [u64; 4] {
    std::array::from_fn(|k| STATS[k].load(Ordering::Relaxed))
}

/// 検査 `ENOMOTO_T_MIP_BASIS_BACK_TEST` の求解の番号 (スレッドごと)
pub(super) fn test_tick() -> u64 {
    thread_local! { static N: std::cell::Cell<u64> = const { std::cell::Cell::new(0) }; }
    N.with(|c| c.replace(c.get() + 1))
}

/// 結果を数える: `k` 番目の控え (0 が直前) で続けたか、`None` で全スラック基底
pub(super) fn count(k: Option<usize>) {
    STATS[0].fetch_add(1, Ordering::Relaxed);
    STATS[k.map_or(3, |k| 1 + k.min(1))].fetch_add(1, Ordering::Relaxed);
}

/// 控え 1 つ。`vars` は構造列 `j < n` か、行の通し番号 `id` のスラック `n + id`
#[derive(Clone)]
struct Kept {
    vars: Vec<usize>,
    /// 控えたときの次の通し番号 (これ以上の番号の行は、控えの後に足した行)
    next: usize,
    /// 控えの後に外した行のうち、この基底で効いていたもの (スラックが非基底) の中身
    gone: Vec<Vec<(usize, f64)>>,
}

/// 行の通し番号と控え (新しい順)
#[derive(Clone)]
pub(super) struct Back {
    ids: Vec<usize>,
    next: usize,
    kept: std::collections::VecDeque<Kept>,
}

impl Back {
    pub(super) fn new(m: usize) -> Self {
        Back { ids: (0..m).collect(), next: m, kept: Default::default() }
    }

    pub(super) fn add_rows(&mut self, k: usize) {
        self.ids.extend(self.next..self.next + k);
        self.next += k;
    }

    /// 行 `remove` を外す直前に呼ぶ (`rows` は外す前の行)
    pub(super) fn delete_rows(&mut self, n: usize, remove: &[bool], rows: &[Vec<(usize, f64)>]) {
        if self.ids.len() != remove.len() {
            // 行の対応が取れない (呼ばれない道で行が変わった): 控えを捨てて付け直す
            *self = Back::new(remove.iter().filter(|&&r| !r).count());
            return;
        }
        let mut basic = vec![false; self.next];
        for b in self.kept.iter_mut() {
            basic.fill(false);
            for &v in &b.vars {
                if v >= n {
                    basic[v - n] = true;
                }
            }
            for (i, &id) in self.ids.iter().enumerate() {
                if remove[i] && id < b.next && !basic[id] {
                    b.gone.push(rows[i].clone());
                }
            }
        }
        let mut i = 0;
        self.ids.retain(|_| {
            i += 1;
            !remove[i - 1]
        });
    }

    /// 分解できた基底 `basis` を控える
    pub(super) fn remember(&mut self, n: usize, basis: &[usize]) {
        if basis.len() != self.ids.len() {
            return;
        }
        let vars: Vec<usize> = basis.iter().map(|&v| if v < n { v } else { n + self.ids[v - n] }).collect();
        if self.kept.front().is_some_and(|b| b.next == self.next && b.gone.is_empty() && b.vars == vars) {
            return;
        }
        self.kept.truncate(KEEP - 1);
        self.kept.push_front(Kept { vars, next: self.next, gone: Vec::new() });
    }

    pub(super) fn len(&self) -> usize {
        self.kept.len()
    }

    /// `k` 番目に新しい控えを、今の行 `rows` の基底 (長さ m) に直す。合わせられなければ `None`
    pub(super) fn basis(&self, k: usize, n: usize, rows: &[Vec<(usize, f64)>]) -> Option<Vec<usize>> {
        let (b, m) = (self.kept.get(k)?, rows.len());
        if self.ids.len() != m {
            return None;
        }
        let mut index = vec![usize::MAX; self.next];
        for (i, &id) in self.ids.iter().enumerate() {
            index[id] = i;
        }
        let mut out: Vec<usize> = Vec::with_capacity(m + b.gone.len());
        for &v in &b.vars {
            if v < n {
                out.push(v);
            } else if index[v - n] != usize::MAX {
                out.push(n + index[v - n]);
            }
        }
        out.extend((0..m).filter(|&i| self.ids[i] >= b.next).map(|i| n + i));
        let extra = b.gone.len();
        if out.len() != m + extra {
            return None;
        }
        if extra > 0 {
            let drop = surplus(n, rows, &b.gone, &out)?;
            let mut p = 0;
            out.retain(|_| {
                p += 1;
                !drop[p - 1]
            });
        }
        Some(out)
    }
}

/// `ENOMOTO_MIP_POLISH_KEEP` (src/mip/mod.rs の `polish_keep_basis`): 行 `rows` + 外す行からなる LP の正則な基底から、外す行を除いた基底を作る。
/// `cols` は外す行のスラックを除いた基底の列 (構造列 `j < n`、行 `n + i`)、`gone` は外す行のうちスラックが非基底 (効いている) もの。
/// スラックが基底にいる外す行は、その行と列を一緒に除くだけなので正則のまま。効いている行の分だけ列が余るので [`surplus`] で外す。
/// 列の数が合わない・外せないときは `None`
pub(crate) fn drop_rows(n: usize, rows: &[Vec<(usize, f64)>], gone: &[Vec<(usize, f64)>], mut cols: Vec<usize>) -> Option<Vec<usize>> {
    if cols.len() != rows.len() + gone.len() || cols.iter().any(|&v| v >= n + rows.len()) {
        return None;
    }
    if !gone.is_empty() {
        let drop = surplus(n, rows, gone, &cols)?;
        let mut p = 0;
        cols.retain(|_| {
            p += 1;
            !drop[p - 1]
        });
    }
    Some(cols)
}

/// `rows` と外した行 `gone` を合わせた (m + k) 次の基底 `cols` から、`gone` の各行のスラックと入れ替えて外す k 列の印。
/// 入れ替えの軸は B^-1 e の絶対値が最大の位置 (0 でなければ入れ替えた後も正則)。元の基底が特異なら `None`
fn surplus(n: usize, rows: &[Vec<(usize, f64)>], gone: &[Vec<(usize, f64)>], cols: &[usize]) -> Option<Vec<bool>> {
    let (m, mk) = (rows.len(), cols.len());
    let mut pos = vec![usize::MAX; n + m];
    for (p, &v) in cols.iter().enumerate() {
        pos[v] = p;
    }
    let mat: Vec<Vec<(usize, f64)>> = (0..mk)
        .map(|i| {
            let r = if i < m { &rows[i] } else { &gone[i - m] };
            let mut e: Vec<(usize, f64)> = r.iter().filter(|&&(j, v)| pos[j] != usize::MAX && v != 0.0).map(|&(j, v)| (pos[j], v)).collect();
            if i < m && pos[n + i] != usize::MAX {
                e.push((pos[n + i], 1.0));
            }
            e.sort_unstable_by_key(|&(p, _)| p);
            e
        })
        .collect();
    let lu = sparse_lu::factorize_reusing(mk, &mat, None)?;
    let mut scratch = vec![0.0; mk];
    let mut w: Vec<Vec<f64>> = Vec::with_capacity(gone.len());
    for i in m..mk {
        // 外す行の数の 2 乗で増えるので、期限・止めの合図を見る (`None` なら基底を渡さない)
        if crate::cancel::deadline_passed() || crate::cancel::halted() {
            return None;
        }
        let (mut e, mut x) = (vec![0.0; mk], vec![0.0; mk]);
        e[i] = 1.0;
        lu.solve_into(&e, &mut scratch, &mut x);
        w.push(x);
    }
    let mut drop = vec![false; mk];
    for t in 0..w.len() {
        if crate::cancel::deadline_passed() || crate::cancel::halted() {
            return None;
        }
        let (done, rest) = w.split_at_mut(t + 1);
        let a = &done[t];
        let p = (0..mk).filter(|&p| !drop[p] && a[p].is_finite()).max_by(|&p, &q| a[p].abs().total_cmp(&a[q].abs()).then(q.cmp(&p)))?;
        if a[p] == 0.0 {
            return None;
        }
        drop[p] = true;
        for x in rest {
            // 積形の更新: 位置 p がこの行のスラックになった基底での値に直す
            let f = x[p] / a[p];
            if f != 0.0 {
                for q in 0..mk {
                    x[q] -= f * a[q];
                }
                x[p] = f;
            }
        }
    }
    Some(drop)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn det(mut a: Vec<Vec<f64>>) -> f64 {
        let (n, mut d) = (a.len(), 1.0);
        for k in 0..n {
            let p = (k..n).max_by(|&i, &j| a[i][k].abs().total_cmp(&a[j][k].abs())).unwrap();
            if a[p][k].abs() < 1e-12 {
                return 0.0;
            }
            if p != k {
                a.swap(p, k);
                d = -d;
            }
            d *= a[k][k];
            for i in k + 1..n {
                let f = a[i][k] / a[k][k];
                for j in k..n {
                    a[i][j] -= f * a[k][j];
                }
            }
        }
        d
    }

    fn dense(n: usize, rows: &[Vec<(usize, f64)>], b: &[usize]) -> Vec<Vec<f64>> {
        rows.iter()
            .enumerate()
            .map(|(i, r)| b.iter().map(|&v| if v < n { r.iter().filter(|e| e.0 == v).map(|e| e.1).sum() } else { (v - n == i) as u8 as f64 }).collect())
            .collect()
    }

    /// 正則な基底から行を除いた基底 ([`drop_rows`]) は正則で、列が残る行の数だけある
    #[test]
    fn dropped_rows_leave_a_regular_basis() {
        let mut s = 777u64;
        let mut rnd = |k: usize| {
            s = s.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (s >> 33) as usize % k
        };
        let mut tight = 0;
        for _ in 0..400 {
            let (n, m, k) = (4 + rnd(5), 2 + rnd(4), 1 + rnd(3));
            let rows: Vec<Vec<(usize, f64)>> = (0..m + k).map(|_| (0..n).filter_map(|j| (rnd(3) > 0).then(|| (j, rnd(9) as f64 - 4.0))).filter(|e| e.1 != 0.0).collect()).collect();
            let mut b: Vec<usize> = (n..n + m + k).collect();
            for _ in 0..12 {
                let (p, v) = (rnd(m + k), rnd(n));
                if !b.contains(&v) {
                    let o = std::mem::replace(&mut b[p], v);
                    if det(dense(n, &rows, &b)).abs() < 1e-6 {
                        b[p] = o;
                    }
                }
            }
            let gone: Vec<Vec<(usize, f64)>> = (m..m + k).filter(|&i| !b.contains(&(n + i))).map(|i| rows[i].clone()).collect();
            tight += !gone.is_empty() as usize;
            let c = drop_rows(n, &rows[..m], &gone, b.iter().copied().filter(|&v| v < n + m).collect()).expect("行を除けない");
            assert_eq!(c.len(), m);
            assert!(det(dense(n, &rows[..m], &c)).abs() > 1e-9);
        }
        assert!(tight > 100, "効いている行を除く形を十分に試していない: {tight}");
    }

    /// 行の追加・削除を重ねても、控えを今の行に合わせた基底は正則で、列が行の数だけある
    #[test]
    fn kept_basis_stays_regular() {
        let mut s = 12345u64;
        let mut rnd = |k: usize| {
            s = s.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            (s >> 33) as usize % k
        };
        let (mut tight, mut done) = (0, 0);
        for _ in 0..400 {
            let n = 4 + rnd(5);
            let mut row = |rnd: &mut dyn FnMut(usize) -> usize| -> Vec<(usize, f64)> { (0..n).filter_map(|j| (rnd(3) > 0).then(|| (j, rnd(9) as f64 - 4.0))).filter(|e| e.1 != 0.0).collect() };
            let mut rows: Vec<Vec<(usize, f64)>> = (0..3 + rnd(5)).map(|_| row(&mut rnd)).collect();
            let m = rows.len();
            // 正則な基底をでたらめに作る: 全スラックから、入れ替えても正則なものだけ採る
            let mut b: Vec<usize> = (n..n + m).collect();
            for _ in 0..12 {
                let (p, v) = (rnd(m), rnd(n));
                if !b.contains(&v) {
                    let o = std::mem::replace(&mut b[p], v);
                    if det(dense(n, &rows, &b)).abs() < 1e-6 {
                        b[p] = o;
                    }
                }
            }
            let mut back = Back::new(m);
            back.remember(n, &b);
            for _ in 0..3 {
                let add = rnd(3);
                for _ in 0..add {
                    rows.push(row(&mut rnd));
                }
                back.add_rows(add);
                let remove: Vec<bool> = (0..rows.len()).map(|_| rnd(4) == 0).collect();
                back.delete_rows(n, &remove, &rows);
                let mut i = 0;
                rows.retain(|_| {
                    i += 1;
                    !remove[i - 1]
                });
            }
            tight += !back.kept[0].gone.is_empty() as usize;
            if rows.is_empty() {
                continue;
            }
            let c = back.basis(0, n, &rows).expect("控えを合わせられない");
            assert_eq!(c.len(), rows.len());
            assert!(det(dense(n, &rows, &c)).abs() > 1e-9);
            done += 1;
        }
        assert!(tight > 50 && done > 300, "効いていた行を外す形を十分に試していない: {tight} {done}");
    }
}
